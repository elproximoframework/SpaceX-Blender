"""Batched read-only Blender 5.1.2 subprocess runner with passive .blender_qa.lock handling."""

from __future__ import annotations

import ctypes
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional


DEFAULT_BLENDER_EXE = Path(r"C:\Program Files\Blender Foundation\Blender 5.1\blender.exe")
INSPECT_BLENDS_BPY = Path(__file__).resolve().parent / "inspect_blends_bpy.py"


class BlenderLockTimeoutError(RuntimeError):
    """Raised when waiting on .blender_qa.lock exceeds timeout."""


class BlenderInvocationError(RuntimeError):
    """Raised when Blender executable is missing or returns an execution error."""


def _is_pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        SYNCHRONIZE = 0x00100000
        handle = ctypes.windll.kernel32.OpenProcess(
            PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, False, int(pid)
        )
        if not handle:
            return False
        try:
            STILL_ACTIVE = 259
            exit_code = ctypes.c_ulong()
            if ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                return exit_code.value == STILL_ACTIVE
            return True
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _lock_is_active(lock_path: Path, stale_seconds: float = 300.0) -> bool:
    if not lock_path.exists():
        return False
    try:
        raw = lock_path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return lock_path.exists()

    pid: Optional[int] = None
    if raw:
        try:
            payload = json.loads(raw)
            if isinstance(payload, dict) and "pid" in payload:
                pid = int(payload["pid"])
        except (ValueError, TypeError):
            if raw.isdigit():
                pid = int(raw)

    if pid is not None:
        return _is_pid_alive(pid)

    try:
        age = time.time() - lock_path.stat().st_mtime
        return age < stale_seconds
    except OSError:
        return False


def find_qa_locks(root_dir: Path) -> List[Path]:
    return [
        root_dir / "Blender" / "starbase" / "machinery_library" / ".blender_qa.lock",
        root_dir / "Blender" / "starbase" / ".blender_qa.lock",
    ]


def wait_for_qa_lock(
    root_dir: Path,
    ignore_qa_lock: bool = False,
    timeout_s: float = 120.0,
    poll_interval_s: float = 0.5,
) -> None:
    """Passively wait until .blender_qa.lock clears without modifying or unlinking it."""
    if ignore_qa_lock:
        return
    deadline = time.monotonic() + timeout_s
    locks = find_qa_locks(root_dir)
    while True:
        active = [lp for lp in locks if _lock_is_active(lp)]
        if not active:
            return
        if time.monotonic() >= deadline:
            raise BlenderLockTimeoutError(
                f"Timed out after {timeout_s:.1f}s waiting on active QA lock(s): {[str(p) for p in active]}"
            )
        time.sleep(poll_interval_s)


def run_batched_blend_inspection(
    blender_exe: Path,
    manifest: Dict[str, Any],
    root_dir: Optional[Path] = None,
    ignore_qa_lock: bool = False,
    lock_timeout_s: float = 120.0,
    subprocess_timeout_s: int = 300,
) -> Dict[str, Any]:
    """Run inspect_blends_bpy.py in a single batched background Blender process."""
    if not blender_exe.is_file():
        raise BlenderInvocationError(f"Blender executable not found: {blender_exe}")
    if root_dir is not None:
        wait_for_qa_lock(root_dir, ignore_qa_lock=ignore_qa_lock, timeout_s=lock_timeout_s)

    with tempfile.TemporaryDirectory(prefix="mch_e2e_probe_") as tmp:
        tmp_dir = Path(tmp)
        manifest_path = tmp_dir / "probe_manifest.json"
        out_path = tmp_dir / "probe_results.json"
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

        cmd = [
            str(blender_exe),
            "--background",
            "--factory-startup",
            "--python-use-system-env",
            "--python-exit-code",
            "1",
            "--python",
            str(INSPECT_BLENDS_BPY),
            "--",
            "--manifest-json",
            str(manifest_path),
            "--out-json",
            str(out_path),
        ]
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=subprocess_timeout_s,
            env=env,
        )
        if proc.returncode != 0:
            raise BlenderInvocationError(
                f"Blender probe exited with {proc.returncode}:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
            )
        if not out_path.is_file():
            raise BlenderInvocationError(
                f"Blender probe did not emit {out_path}:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
            )
        return json.loads(out_path.read_text(encoding="utf-8"))


def run_blender_python_script(
    blender_exe: Path,
    script_path: Path,
    extra_args: Optional[List[str]] = None,
    root_dir: Optional[Path] = None,
    ignore_qa_lock: bool = False,
    lock_timeout_s: float = 120.0,
    timeout_s: int = 180,
    env_overrides: Optional[Dict[str, str]] = None,
) -> subprocess.CompletedProcess[str]:
    """Invoke a Python script inside headless Blender 5.1.2."""
    if not blender_exe.is_file():
        raise BlenderInvocationError(f"Blender executable not found: {blender_exe}")
    if root_dir is not None:
        wait_for_qa_lock(root_dir, ignore_qa_lock=ignore_qa_lock, timeout_s=lock_timeout_s)

    cmd = [
        str(blender_exe),
        "--background",
        "--factory-startup",
        "--python-use-system-env",
        "--python-exit-code",
        "1",
        "--python",
        str(script_path),
    ]
    if extra_args:
        cmd.append("--")
        cmd.extend(extra_args)

    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if env_overrides:
        env.update(env_overrides)

    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_s,
        env=env,
    )
