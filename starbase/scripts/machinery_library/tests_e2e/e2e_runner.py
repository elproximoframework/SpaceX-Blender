#!/usr/bin/env python3
"""Standalone CLI runner for the Booster 23 & Ship 43 Machinery Library E2E Test Suite."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

TESTS_DIR = Path(__file__).resolve().parent
DEFAULT_CANONICAL_ROOT = Path(
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship"
)
DEFAULT_BLENDER_EXE = Path(r"C:\Program Files\Blender Foundation\Blender 5.1\blender.exe")
ASSET_ID_RE = re.compile(r"(MCH_\d{2}[a-z0-9_]*)")


def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Opaque-box E2E test runner for Starbase Machinery Library (MCH_01-MCH_40)."
    )
    ap.add_argument(
        "--wave",
        choices=["0", "1", "2", "3", "4", "5", "6", "all"],
        default="all",
        help="Milestone wave gate (cumulative 0..N unless --wave-exact).",
    )
    ap.add_argument(
        "--wave-exact",
        action="store_true",
        help="Run only tests belonging exactly to --wave.",
    )
    ap.add_argument(
        "--tier",
        choices=["1", "2", "3", "4", "5", "1-5", "self", "all"],
        default="all",
        help="Filter by test tier.",
    )
    ap.add_argument(
        "--asset",
        nargs="+",
        default=[],
        help="Filter asset-level tests to specific MCH_XX / full asset IDs.",
    )
    ap.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Override workspace SimuladorStarship root directory.",
    )
    ap.add_argument(
        "--mock",
        action="store_true",
        help="Run against an ephemeral isolated tmpdir mock workspace (zero production writes).",
    )
    ap.add_argument(
        "--skip-blender",
        action="store_true",
        help="Skip headless Blender subprocess probes.",
    )
    ap.add_argument(
        "--blender-exe",
        type=Path,
        default=DEFAULT_BLENDER_EXE,
        help="Path to Blender 5.1.2 executable.",
    )
    ap.add_argument(
        "--ignore-qa-lock",
        action="store_true",
        help="Bypass passive wait for .blender_qa.lock.",
    )
    ap.add_argument(
        "--lock-timeout",
        type=float,
        default=120.0,
        help="Timeout in seconds waiting for .blender_qa.lock.",
    )
    ap.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Optional output directory for e2e_summary.json and e2e_summary.md.",
    )
    verbosity = ap.add_mutually_exclusive_group()
    verbosity.add_argument("-v", "--verbose", action="store_true", help="Verbose pytest output.")
    verbosity.add_argument("-q", "--quiet", action="store_true", help="Quiet pytest output.")
    return ap


def _parse_junit_report(junit_path: Path) -> Dict[str, Any]:
    if not junit_path.is_file():
        return {"counts": {"passed": 0, "failed": 0, "skipped": 0, "error": 0}, "failures": []}
    tree = ET.parse(junit_path)
    root = tree.getroot()
    suites = root.findall("testsuite") if root.tag == "testsuites" else [root]
    total = 0
    failures_cnt = 0
    errors_cnt = 0
    skipped_cnt = 0
    failures: List[Dict[str, str]] = []

    for suite in suites:
        total += int(suite.attrib.get("tests", 0))
        failures_cnt += int(suite.attrib.get("failures", 0))
        errors_cnt += int(suite.attrib.get("errors", 0))
        skipped_cnt += int(suite.attrib.get("skipped", 0))
        for tc in suite.findall("testcase"):
            fail_node = tc.find("failure")
            err_node = tc.find("error")
            bad = fail_node if fail_node is not None else err_node
            if bad is not None:
                classname = tc.attrib.get("classname", "")
                name = tc.attrib.get("name", "")
                nodeid = f"{classname}::{name}" if classname else name
                m = ASSET_ID_RE.search(name)
                failures.append(
                    {
                        "nodeid": nodeid,
                        "asset_id": m.group(1) if m else "",
                        "message": (bad.attrib.get("message", "") or (bad.text or "")).strip()[:600],
                    }
                )

    passed_cnt = max(0, total - failures_cnt - errors_cnt - skipped_cnt)
    return {
        "counts": {
            "passed": passed_cnt,
            "failed": failures_cnt,
            "skipped": skipped_cnt,
            "error": errors_cnt,
        },
        "failures": failures,
    }


def _write_summary_files(out_dir: Path, summary: Dict[str, Any]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "e2e_summary.json"
    md_path = out_dir / "e2e_summary.md"
    json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    c = summary["counts"]
    lines = [
        "# E2E Machinery Test Summary",
        "",
        f"- **Timestamp (UTC)**: {summary['timestamp_utc']}",
        f"- **Wave**: {summary['wave']} (exact={summary['wave_exact']})",
        f"- **Tier**: {summary['tier']}",
        f"- **Root**: `{summary['root']}`",
        f"- **Exit Code**: `{summary['exit_code']}`",
        f"- **Duration**: `{summary['duration_s']}s`",
        f"- **Counts**: passed={c['passed']}, failed={c['failed']}, skipped={c['skipped']}, error={c['error']}",
        "",
    ]
    if summary["failures"]:
        lines.append("## Failures")
        for f in summary["failures"]:
            lines.append(f"- `{f['nodeid']}` ({f['asset_id'] or 'infra'}): {f['message']}")
    else:
        lines.append("## Failures\n- None")
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: Optional[List[str]] = None) -> int:
    ap = _build_parser()
    args = ap.parse_args(argv)

    if args.mock and args.root is not None:
        print("ERROR: --mock and --root cannot be combined.", file=sys.stderr)
        return 2

    if args.mock and args.tier in ("5", "1-5"):
        print(
            f"ERROR: --mock cannot be combined with --tier {args.tier} "
            "(Tier 5 is a white-box suite targeting the live codebase and 40 production assets).",
            file=sys.stderr,
        )
        return 2

    if not args.skip_blender and not args.blender_exe.is_file():
        print(f"ERROR: Blender executable not found: {args.blender_exe}", file=sys.stderr)
        return 2

    if args.out_dir is not None:
        # Ensure --out-dir is not pointing at a file
        if args.out_dir.exists() and not args.out_dir.is_dir():
            print(f"ERROR: --out-dir is not a directory: {args.out_dir}", file=sys.stderr)
            return 2

    t0 = time.monotonic()
    temp_ctx: Optional[tempfile.TemporaryDirectory[str]] = None
    try:
        if args.mock:
            # Ensure package imports resolve even if invoked directly from tests_e2e/
            parent_dir = str(TESTS_DIR.parent)
            if parent_dir not in sys.path:
                sys.path.insert(0, parent_dir)
            from tests_e2e.asset_specs import resolve_asset_filter
            from tests_e2e.fixtures.mock_workspace import build_mock_workspace

            temp_ctx = tempfile.TemporaryDirectory(prefix="mch_e2e_mock_")
            max_wave = 6 if args.wave == "all" else int(args.wave)
            blend_ids = resolve_asset_filter(args.asset) if args.asset else None
            if blend_ids is not None:
                blend_set = list(dict.fromkeys(blend_ids))
                if "MCH_08_robot_6axis_base" in blend_set and "MCH_09_eoats_welding_kit" not in blend_set:
                    blend_set.append("MCH_09_eoats_welding_kit")
                elif "MCH_09_eoats_welding_kit" in blend_set and "MCH_08_robot_6axis_base" not in blend_set:
                    blend_set.append("MCH_08_robot_6axis_base")
                blend_ids = blend_set
            root_dir = build_mock_workspace(
                Path(temp_ctx.name),
                max_wave=max_wave,
                build_blends=not args.skip_blender,
                blend_asset_ids=blend_ids,
                blender_exe=args.blender_exe,
                touch_placeholder_blends=args.skip_blender,
            )
        else:
            root_dir = (args.root or DEFAULT_CANONICAL_ROOT).resolve()
            if not root_dir.is_dir():
                print(f"ERROR: Workspace root does not exist: {root_dir}", file=sys.stderr)
                return 2

        with tempfile.TemporaryDirectory(prefix="mch_e2e_junit_") as jtmp:
            junit_xml = Path(jtmp) / "junit.xml"
            pytest_cmd = [
                sys.executable,
                "-m",
                "pytest",
                str(TESTS_DIR),
                f"--root={root_dir}",
                f"--wave={args.wave}",
                f"--tier={args.tier}",
                f"--blender-exe={args.blender_exe}",
                f"--lock-timeout={args.lock_timeout}",
                f"--junitxml={junit_xml}",
                "-o",
                f"cache_dir={Path(jtmp) / '.pytest_cache'}",
            ]
            if args.wave_exact:
                pytest_cmd.append("--wave-exact")
            if args.skip_blender:
                pytest_cmd.append("--skip-blender")
            if args.ignore_qa_lock:
                pytest_cmd.append("--ignore-qa-lock")
            for a in args.asset:
                pytest_cmd.extend(["--asset", a])
            if args.verbose:
                pytest_cmd.append("-v")
            elif args.quiet:
                pytest_cmd.append("-q")

            env = os.environ.copy()
            if args.tier == "self":
                env.pop("MCH_E2E_EXCLUDE_SELF", None)
            else:
                env["MCH_E2E_EXCLUDE_SELF"] = "1"
            # Prevent pytest from writing .pytest_cache inside workspace
            env["PYTHONDONTWRITEBYTECODE"] = "1"

            proc = subprocess.run(pytest_cmd, env=env, cwd=str(TESTS_DIR))
            rc = proc.returncode

            if rc == 3:
                exit_code = 3
            elif rc == 5:
                exit_code = 5
            elif rc in (2, 4):
                exit_code = 2
            elif rc == 0:
                exit_code = 0
            else:
                exit_code = 1

            duration_s = round(time.monotonic() - t0, 3)
            if args.out_dir is not None:
                parsed = _parse_junit_report(junit_xml)
                summary = {
                    "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "wave": args.wave,
                    "wave_exact": bool(args.wave_exact),
                    "tier": args.tier,
                    "root": str(root_dir),
                    "mock": bool(args.mock),
                    "exit_code": exit_code,
                    "duration_s": duration_s,
                    **parsed,
                }
                _write_summary_files(args.out_dir, summary)

            return exit_code
    finally:
        if temp_ctx is not None:
            temp_ctx.cleanup()


if __name__ == "__main__":
    sys.exit(main())
