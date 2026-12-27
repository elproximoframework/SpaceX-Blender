"""Tier 4: Master scenes, backups, verify_hero_pipeline, docs, and workspace/frame hygiene."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict
from urllib.parse import unquote, urlparse

import pytest

from .asset_specs import (
    ALLOWED_RENDER_IMAGE_PARENTS,
    FORBIDDEN_ROOT_PREFIXES,
    MASTER_SCENE_FILES,
    RESIDUAL_FRAME_PATTERNS,
    STARFACTORY_STATIONS,
    is_whitelisted_render_image,
)
from .probes.blender_probe_runner import run_blender_python_script
from .probes.png_inspector import read_png_info

pytestmark = [pytest.mark.tier4, pytest.mark.wave(6)]


def test_t4_scenario1_master_blends_backups_exist(e2e_root: Path) -> None:
    bkp_dir = e2e_root / "_archivo" / "backups_blender"
    assert bkp_dir.is_dir(), f"Missing backups directory: {bkp_dir}"
    blends = list(bkp_dir.rglob("*.blend"))
    for mfile in MASTER_SCENE_FILES:
        stem = Path(mfile).stem
        matches = [f for f in blends if stem in f.name]
        assert matches, f"Missing backup .blend for {mfile} in {bkp_dir}"
        sample = matches[0]
        assert sample.stat().st_size > 64, f"Empty backup file: {sample}"
        assert sample.read_bytes()[:7] == b"BLENDER", f"Invalid Blender header in backup: {sample}"


@pytest.mark.blender
def test_t4_scenario2_verify_hero_pipeline_updated_and_passes(
    e2e_root: Path,
    blender_exe: Path,
    skip_blender: bool,
    ignore_qa_lock: bool,
    lock_timeout_s: float,
) -> None:
    vp = e2e_root / "Blender" / "starbase" / "scripts" / "video_production" / "verify_hero_pipeline.py"
    assert vp.is_file(), f"Missing verify_hero_pipeline.py: {vp}"
    src = vp.read_text(encoding="utf-8")
    assert "megabay_1.blend" in src and "megabay_2.blend" in src, (
        "verify_hero_pipeline.py must cover megabay_1.blend and megabay_2.blend"
    )
    if skip_blender:
        pytest.skip("Skipped Blender probe (--skip-blender)")

    starbase_dir = e2e_root / "Blender" / "starbase"
    proc = run_blender_python_script(
        blender_exe=blender_exe,
        script_path=vp,
        root_dir=e2e_root,
        ignore_qa_lock=ignore_qa_lock,
        lock_timeout_s=lock_timeout_s,
        env_overrides={"MOCK_STARBASE_DIR": str(starbase_dir)},
    )
    out = proc.stdout + "\n" + proc.stderr
    assert proc.returncode == 0, f"verify_hero_pipeline.py exited {proc.returncode}:\n{out}"
    assert "ALL PASS" in proc.stdout, f"Expected ALL PASS in verify_hero_pipeline output:\n{out}"
    assert "CHECK WARNINGS" not in proc.stdout
    assert "[FAIL]" not in proc.stdout and "[WARN]" not in proc.stdout
    assert "MegaBay 1" in proc.stdout or "megabay_1" in proc.stdout
    assert "MegaBay 2" in proc.stdout or "megabay_2" in proc.stdout
    dup_matches = re.findall(r"DupMats:(\d+)", proc.stdout)
    assert dup_matches, f"Expected DupMats counts in verify_hero_pipeline output:\n{out}"
    assert all(int(c) == 0 for c in dup_matches), f"Non-zero DupMats detected: {dup_matches}\n{out}"


@pytest.mark.blender
def test_t4_scenario3_starfactory_blockouts_replaced(
    batched_blender_results: Dict[str, Any],
    skip_blender: bool,
) -> None:
    if skip_blender or batched_blender_results.get("skipped"):
        pytest.skip("Skipped Blender probe (--skip-blender)")
    ms = batched_blender_results.get("master_scenes", {}).get("Starfactory_Produccion_Video.blend")
    assert ms and ms.get("exists"), "Missing Starfactory_Produccion_Video.blend"
    assert not ms["dup_materials"], f"Starfactory has duplicate materials: {ms['dup_materials'][:10]}"

    sf_col = ms["collections"].get("SF_MAQUINARIA_FABRICACION_VIDEO")
    assert sf_col is not None, "Missing collection SF_MAQUINARIA_FABRICACION_VIDEO"
    assert sf_col["tris"] > 26964, (
        f"Starfactory machinery tris ({sf_col['tris']}) did not exceed blockout baseline (26,964)"
    )
    assert sf_col["uv_pct"] >= 98.0, f"Starfactory machinery UV {sf_col['uv_pct']}% < 98%"

    roots = ms.get("roots", {})
    assert "MB1_Root" in roots, "Missing MB1_Root in Starfactory_Produccion_Video.blend"
    assert roots["MB1_Root"] == pytest.approx([-186.0, 64.0, 0.0], abs=0.5)
    assert "MB2_Root" in roots, "Missing MB2_Root in Starfactory_Produccion_Video.blend"
    assert roots["MB2_Root"] == pytest.approx([-142.0, 107.5, 0.0], abs=0.5)
    assert "gigabay_Root" in roots, "Missing gigabay_Root in Starfactory_Produccion_Video.blend"
    assert roots["gigabay_Root"] == pytest.approx([-190.5, -24.5, 0.0], abs=0.5)

    stations = ms.get("stations", {})
    for st_name, (exp_x, exp_y, _) in STARFACTORY_STATIONS.items():
        st_key = st_name[:4]
        assert st_key in stations, f"Missing station {st_key}"
        assert stations[st_key]["uv_pct"] >= 98.0


@pytest.mark.blender
def test_t4_scenario4_megabay_1_and_2_hero_replacements(
    batched_blender_results: Dict[str, Any],
    skip_blender: bool,
) -> None:
    if skip_blender or batched_blender_results.get("skipped"):
        pytest.skip("Skipped Blender probe (--skip-blender)")

    for fname, col_key in (("megabay_1.blend", "MB1_Interior"), ("megabay_2.blend", "MB2_Interior")):
        ms = batched_blender_results.get("master_scenes", {}).get(fname)
        assert ms and ms.get("exists"), f"Missing {fname}"
        assert not ms["dup_materials"], f"{fname} has duplicate materials: {ms['dup_materials']}"
        interior = ms["collections"].get(col_key)
        assert interior is not None, f"{fname} missing {col_key}"
        assert interior["tris"] >= 10000, f"{fname} {col_key} tris too low for Hero replacements: {interior['tris']}"
        assert interior["uv_pct"] >= 98.0, f"{fname} {col_key} UV {interior['uv_pct']}% < 98%"
        hp = ms.get("hero_prefixes", {})
        arms = ms.get("armatures", {})
        if fname == "megabay_1.blend":
            for pfx in ("MB1_Welder_L_", "MB1_Welder_R_", "MB1_Crane200t_", "MB1_Crane110t_"):
                assert pfx in hp and hp[pfx]["tris"] > 500, f"Missing Hero replacement {pfx} in megabay_1.blend"
            assert any("Rig_MCH_12" in a for a in arms), f"Missing Rig_MCH_12 in megabay_1.blend: {list(arms)}"
            assert any("Rig_MCH_26" in a for a in arms), f"Missing Rig_MCH_26 in megabay_1.blend: {list(arms)}"
            for bname in ("MB1_Robotic_Welder_Mast_L", "MB1_Robotic_Welder_Mast_R", "MB1_Crane_200t_Trolley"):
                assert bname not in ms.get("key_objects", {}), f"Legacy low-poly blockout remains: {bname}"
        else:
            for pfx in ("MB2_Crane180t_", "MB2_Cell4_TT_"):
                assert pfx in hp and hp[pfx]["tris"] > 500, f"Missing Hero replacement {pfx} in megabay_2.blend"
            assert any("Rig_MCH_26" in a for a in arms), f"Missing Rig_MCH_26 in megabay_2.blend: {list(arms)}"
            assert "MB2_Crane_180t_Trolley" not in ms.get("key_objects", {}), "Legacy low-poly blockout remains: MB2_Crane_180t_Trolley"


@pytest.mark.blender
def test_t4_scenario5_rollout_gse_hero_and_liebherr_rig(
    batched_blender_results: Dict[str, Any],
    skip_blender: bool,
) -> None:
    if skip_blender or batched_blender_results.get("skipped"):
        pytest.skip("Skipped Blender probe (--skip-blender)")
    ms = batched_blender_results.get("master_scenes", {}).get("starbase_rollout_gse_video.blend")
    assert ms and ms.get("exists"), "Missing starbase_rollout_gse_video.blend"
    assert not ms["dup_materials"], f"Rollout GSE has duplicate materials: {ms['dup_materials']}"
    gse = ms["collections"].get("01_ROLLOUT_GSE_ASSETS")
    assert gse is not None, "Missing 01_ROLLOUT_GSE_ASSETS collection"
    assert gse["tris"] > 16612, f"Rollout GSE tris ({gse['tris']}) did not exceed blockout baseline (16,612)"
    assert gse["uv_pct"] >= 98.0, f"Rollout GSE UV {gse['uv_pct']}% < 98%"
    assert "Rig_Liebherr_LR11350" in ms.get("armatures", {}), "Missing Rig_Liebherr_LR11350 armature"


def test_t4_scenario6_before_after_renders_and_indice_docs(e2e_root: Path) -> None:
    # 1. Before/after comparison renders
    candidates = []
    for base in (
        e2e_root / "renders",
        e2e_root / "docs" / "block3" / "05_auditoria_blenders_existentes" / "capturas_fase5_sets",
    ):
        if base.is_dir():
            for f in base.rglob("*.png"):
                if any(tok in f.name.lower() or tok in str(f.parent).lower() for tok in ("before", "after", "compar", "antes", "despues")):
                    candidates.append(f)
    assert candidates, "No before/after comparison PNG renders found"
    for cand in candidates:
        info = read_png_info(cand)
        assert info["bytes"] > 10000 and info["width"] >= 640, f"Invalid comparison PNG {cand}: {info}"

    # 2. INDICE_DOCUMENTACION.md updated and all file:/// links resolve
    idx = e2e_root / "docs" / "INDICE_DOCUMENTACION.md"
    assert idx.is_file(), f"Missing {idx}"
    txt = idx.read_text(encoding="utf-8")
    for req in ("machinery_library", "machinery_b23_s43_catalog.json", "MACHINERY_PROJECT_STATE.md"):
        assert req in txt, f"INDICE_DOCUMENTACION.md missing {req}"

    links = re.findall(r"file:///([^\s\)\]>\"'`]+)", txt)
    assert links, "Expected file:/// links in INDICE_DOCUMENTACION.md"
    broken = []
    for raw_uri in links:
        parsed = urlparse("file:///" + raw_uri)
        p_str = unquote(parsed.path)
        if os.name == "nt" and p_str.startswith("/") and len(p_str) > 2 and p_str[2] == ":":
            p_str = p_str[1:]
        target = Path(p_str)
        if not target.exists():
            broken.append(str(target))
    assert not broken, f"Broken file:/// links in INDICE_DOCUMENTACION.md: {broken}"


def test_t4_scenario7_workspace_hygiene_and_zero_residual_frames(e2e_root: Path) -> None:
    # 1. Parent root & Soporte/ hygiene
    parent_root = e2e_root.parents[1] if len(e2e_root.parents) >= 2 else e2e_root.parent
    for entry in parent_root.iterdir():
        if entry.is_dir():
            assert not any(entry.name.lower().startswith(p) for p in FORBIDDEN_ROOT_PREFIXES), (
                f"Forbidden root directory: {entry}"
            )
        elif entry.is_file():
            assert entry.suffix.lower() not in (".blend", ".glb") and not entry.name.startswith("MCH_"), (
                f"Forbidden file at parent root: {entry}"
            )
    soporte = e2e_root.parent
    assert not (soporte / "Blender").exists()
    assert not (soporte / "SeguimientoStarbase").exists()

    # 2. Zero residual numbered temp frames / .blend1 / tmp_* dirs outside whitelisted folders
    bad_files = []
    for scan_dir in (
        e2e_root / "renders",
        e2e_root / "Blender" / "starbase",
        e2e_root / "docs" / "block3" / "05_auditoria_blenders_existentes" / "capturas_fase5_sets",
    ):
        if not scan_dir.is_dir():
            continue
        for item in scan_dir.rglob("*"):
            if item.is_dir() and item.name.startswith("tmp_"):
                bad_files.append(str(item))
                continue
            if not item.is_file():
                continue
            if is_whitelisted_render_image(item):
                continue
            if item.suffix.lower() in (".blend1", ".blend2") or any(p.match(item.name) for p in RESIDUAL_FRAME_PATTERNS):
                bad_files.append(str(item))
    assert not bad_files, f"Residual temp frames/autosaves detected: {bad_files[:10]}"
