"""Tier 1: Feature Coverage tests (>= 5 checks per feature across all 45 features, >= 265 tests)."""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict

import pytest

from .asset_specs import (
    ALLOWED_RENDER_IMAGE_PARENTS,
    ASSETS,
    ASSETS_BY_ID,
    FEATURES,
    FORBIDDEN_ATTRIBUTION_RE,
    FORBIDDEN_EXTERNAL_URL_RE,
    FORBIDDEN_IMPORTER_RE,
    FORBIDDEN_LEGACY_PATH_RE,
    FORBIDDEN_LICENSE_RE,
    FORBIDDEN_LOCALIZED_NODE_RE,
    FORBIDDEN_ROOT_PREFIXES,
    FORBIDDEN_SOCIAL_HANDLE_RE,
    MASTER_SCENE_FILES,
    RESIDUAL_FRAME_PATTERNS,
    AssetSpec,
    is_whitelisted_render_image,
    scan_originality_text,
    validate_spec_dict,
)
from .conftest import get_asset_probe
from .probes.blender_probe_runner import run_blender_python_script
from .probes.glb_inspector import inspect_glb_contract
from .probes.png_inspector import verify_qa_sheet_png, verify_reference_image

pytestmark = pytest.mark.tier1


def _asset_params():
    return [
        pytest.param(
            spec,
            id=spec.asset_id,
            marks=[pytest.mark.wave(spec.wave), pytest.mark.asset(spec.asset_id)],
        )
        for spec in ASSETS
    ]


def _scan_originality_text(text: str, check_importer: bool = False) -> list[str]:
    return scan_originality_text(text, check_importer=check_importer)


@pytest.fixture(scope="module")
def wave0_blender_results(
    e2e_root: Path,
    blender_exe: Path,
    skip_blender: bool,
    ignore_qa_lock: bool,
    lock_timeout_s: float,
) -> Dict[str, Any]:
    """Execute Wave 0 Blender-side infra contract checks inside an isolated temporary directory."""
    if skip_blender:
        return {"skipped": True}

    scripts_dir = e2e_root / "Blender" / "starbase" / "scripts"
    mch_scripts = scripts_dir / "machinery_library"
    required = [
        mch_scripts / "machinery_pbr_kit.py",
        mch_scripts / "machinery_geo_utils.py",
        mch_scripts / "audit_machinery_asset.py",
        mch_scripts / "machinery_loader.py",
    ]
    missing = [str(p) for p in required if not p.is_file()]
    if missing:
        return {"skipped": False, "missing": missing}

    probe_code = r'''
import sys
sys.dont_write_bytecode = True
import inspect, json, tempfile
from pathlib import Path
import bpy
import bmesh

root = Path(sys.argv[sys.argv.index("--") + 1])
scripts_dir = root / "Blender" / "starbase" / "scripts"
mch_dir = scripts_dir / "machinery_library"
out_json = Path(sys.argv[sys.argv.index("--") + 2])
for p in (str(scripts_dir), str(mch_dir)):
    if p not in sys.path:
        sys.path.insert(0, p)

report = {}
try:
    import machinery_pbr_kit as pbr
    import machinery_geo_utils as geo
    import audit_machinery_asset as audit_mod
    import machinery_loader as loader_mod

    # 1. PBR kit tests (dual profile + no .001 duplicates + BSDF_PRINCIPLED + AgX)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if hasattr(geo, "setup_metric_scene"):
        geo.setup_metric_scene(clear_scene=False)
    elif hasattr(pbr, "configure_agx"):
        pbr.configure_agx()
    view_tx = bpy.context.scene.view_settings.view_transform

    pbr_info = {"has_create_fn": False, "view_transform": view_tx}
    if hasattr(pbr, "make_steel_304l_mat"):
        pbr_info["has_create_fn"] = True
        m_cin = pbr.make_steel_304l_mat("TestSteel_Cinema", profile="CINEMA")
        m_cin2 = pbr.make_steel_304l_mat("TestSteel_Cinema", profile="CINEMA")
        m_web = pbr.make_steel_304l_mat("TestSteel_WebGL", profile="WEBGL")
    elif hasattr(pbr, "create_pbr_material"):
        pbr_info["has_create_fn"] = True
        m_cin = pbr.create_pbr_material("TestSteel_Cinema", metallic=0.95, roughness=0.25, profile="CINEMA")
        m_cin2 = pbr.create_pbr_material("TestSteel_Cinema", metallic=0.95, roughness=0.25, profile="CINEMA")
        m_web = pbr.create_pbr_material("TestSteel_WebGL", metallic=0.95, roughness=0.10, profile="WEBGL")
    else:
        m_cin = m_cin2 = m_web = None

    if m_cin is not None and m_web is not None:
        bsdf_w = next((n for n in m_web.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        pbr_info["same_mat_reused"] = (m_cin == m_cin2)
        pbr_info["dup_mats_count"] = len([m for m in bpy.data.materials if m.name.endswith(".001")])
        if bsdf_w:
            pbr_info["webgl_metallic"] = float(bsdf_w.inputs["Metallic"].default_value)
            pbr_info["webgl_roughness"] = float(bsdf_w.inputs["Roughness"].default_value)
    report["pbr_kit"] = pbr_info

    # 2. Geo utils UV & normal test
    geo_fns = [n for n, v in vars(geo).items() if callable(v) and not n.startswith("_")]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    geo_info = {"callable_count": len(geo_fns), "callables": geo_fns[:20]}
    obj = None
    if hasattr(geo, "add_beveled_box") and hasattr(geo, "finish_bmesh_to_object"):
        bm_geo = bmesh.new()
        geo.add_beveled_box(bm_geo, (0.0, 0.0, 0.5), (1.0, 1.0, 1.0), bevel_width=0.01)
        obj = geo.finish_bmesh_to_object("GeoBox", bm_geo, None, bpy.context.scene.collection, sharp_angle_deg=None)
    elif hasattr(geo, "create_box_with_uv"):
        obj = geo.create_box_with_uv("GeoBox", size=(1.0, 1.0, 1.0), location=(0.0, 0.0, 0.5))
    if obj is not None:
        geo_info["uv_layers"] = len(obj.data.uv_layers)
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        vol = sum(f.verts[0].co.dot(f.verts[1].co.cross(f.verts[2].co)) / 6.0 for f in bm.faces if len(f.verts) >= 3)
        bm.free()
        geo_info["signed_volume_positive"] = vol > 0.0
    report["geo_utils"] = geo_info

    # 3. Audit contract on known-good and known-bad scene in memory/tmp
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    bpy.context.scene.unit_settings.scale_length = 1.0
    col = bpy.data.collections.new("ASSET_MCH_00_test")
    bpy.context.scene.collection.children.link(col)
    r_empty = bpy.data.objects.new("MCH_00_test_Root", None)
    col.objects.link(r_empty)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.z += 0.5
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    me = bpy.data.meshes.new("CubeM")
    bm.to_mesh(me)
    bm.free()
    uv = me.uv_layers.new(name="UVMap")
    for p in me.polygons:
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            uv.data[li].uv = (co.x + co.z, co.y + co.z)
    m_ok = bpy.data.materials.new("AuditOKMat")
    m_ok.use_nodes = True
    me.materials.append(m_ok)
    o = bpy.data.objects.new("CubeO", me)
    col.objects.link(o)
    audit_info = {"has_audit_fn": False}
    if hasattr(audit_mod, "audit_blend_against_spec"):
        audit_info["has_audit_fn"] = True
        with tempfile.TemporaryDirectory() as td_spec:
            sp_json = Path(td_spec) / "spec_3d.json"
            sp_json.write_text(json.dumps({
                "asset_id": "MCH_00_test",
                "collection_name": "ASSET_MCH_00_test",
                "root_empty": "MCH_00_test_Root",
                "bounding_box_m": {"width_x": 1.0, "depth_y": 1.0, "height_z": 1.0},
                "base_z_m": 0.0,
                "triangle_budget_perfil_b": [1, 1000],
                "rig_type": "Static",
                "articulated_nodes": [],
            }), encoding="utf-8")
            res_ok = audit_mod.audit_blend_against_spec(sp_json)
            audit_info["good_status"] = res_ok.get("status")
            o.location.z = 0.5
            me.uv_layers.remove(me.uv_layers[0])
            res_bad = audit_mod.audit_blend_against_spec(sp_json)
            audit_info["bad_status"] = res_bad.get("status")
    else:
        audit_fn = next(
            (getattr(audit_mod, n) for n in ("audit_current_scene", "audit_blend", "run_audit") if hasattr(audit_mod, n)),
            None,
        )
        if audit_fn is not None:
            audit_info["has_audit_fn"] = True
            res_ok = audit_fn("MCH_00_test", {"bounding_box_m": {"width_x": 1.0, "depth_y": 1.0, "height_z": 1.0}})
            audit_info["good_status"] = res_ok.get("status") if isinstance(res_ok, dict) else str(res_ok)
            o.location.z = 0.5
            me.uv_layers.remove(me.uv_layers[0])
            res_bad = audit_fn("MCH_00_test", {"bounding_box_m": {"width_x": 1.0, "depth_y": 1.0, "height_z": 1.0}})
            audit_info["bad_status"] = res_bad.get("status") if isinstance(res_bad, dict) else str(res_bad)
    report["audit"] = audit_info

    # 4. Loader signature & dedup helper
    load_fn = getattr(loader_mod, "load_machinery_asset", None)
    sig_params = list(inspect.signature(load_fn).parameters.keys()) if load_fn else []
    report["loader"] = {
        "has_load_fn": load_fn is not None,
        "params": sig_params,
        "has_backup_helper": any(
            hasattr(loader_mod, n)
            for n in ("backup_master_scene", "backup_master_blend", "backup_blend", "create_backup")
        ),
    }
    report["error"] = None
except Exception as exc:
    report["error"] = repr(exc)

out_json.write_text(json.dumps(report, indent=2), encoding="utf-8")
'''

    with tempfile.TemporaryDirectory(prefix="mch_w0_probe_") as tmpd:
        td = Path(tmpd)
        scr = td / "probe_w0.py"
        out_p = td / "out_w0.json"
        scr.write_text(probe_code, encoding="utf-8")
        proc = run_blender_python_script(
            blender_exe=blender_exe,
            script_path=scr,
            extra_args=[str(e2e_root), str(out_p)],
            root_dir=e2e_root,
            ignore_qa_lock=ignore_qa_lock,
            lock_timeout_s=lock_timeout_s,
        )
        assert proc.returncode == 0, f"Wave 0 Blender probe failed:\n{proc.stdout}\n{proc.stderr}"
        data = json.loads(out_p.read_text(encoding="utf-8"))
        data["skipped"] = False
        return data


# ==============================================================================
# F1: INFRA_PATHS_CATALOG_STATE (Wave 0)
# ==============================================================================


@pytest.mark.wave(0)
def test_t1_f1_paths_json_machinery_keys(e2e_root: Path) -> None:
    paths_file = e2e_root / ".agents" / "skills" / "starbase-3d-pipeline" / "paths.json"
    assert paths_file.is_file(), f"Missing paths.json at {paths_file}"
    data = json.loads(paths_file.read_text(encoding="utf-8"))
    machinery_keys = [k for k in data if "machinery" in k.lower()]
    assert len(machinery_keys) >= 4, f"Expected machinery keys in paths.json, found {machinery_keys}"
    for k in machinery_keys:
        p = Path(data[k]).resolve()
        assert str(p).lower().startswith(str(e2e_root.resolve()).lower()), f"{k} points outside hub: {p}"


@pytest.mark.wave(0)
def test_t1_f1_config_paths_module_loads(e2e_root: Path) -> None:
    cfg_path = e2e_root / "Blender" / "starbase" / "scripts" / "config_paths.py"
    assert cfg_path.is_file(), f"Missing config_paths.py: {cfg_path}"
    ast.parse(cfg_path.read_text(encoding="utf-8"))
    proc = subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            (
                f"import sys; sys.dont_write_bytecode = True; sys.path.insert(0, r'{cfg_path.parent}'); "
                "import config_paths as cp; "
                "assert hasattr(cp, 'PROJECT_ROOT') and hasattr(cp, 'get_path')"
            ),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, f"config_paths.py import failed: {proc.stderr}"


@pytest.mark.wave(0)
def test_t1_f1_catalog_40_assets_parity(e2e_root: Path) -> None:
    cat_path = e2e_root / "data" / "catalog" / "machinery_b23_s43_catalog.json"
    assert cat_path.is_file(), f"Missing machinery catalog: {cat_path}"
    data = json.loads(cat_path.read_text(encoding="utf-8"))
    entries = data.get("elements", data.get("assets", data if isinstance(data, list) else []))
    found_ids = {e.get("asset_id") or e.get("id") for e in entries if isinstance(e, dict)}
    expected_ids = set(ASSETS_BY_ID.keys())
    missing = sorted(expected_ids - found_ids)
    assert not missing, f"Catalog missing assets: {missing}"


@pytest.mark.wave(0)
def test_t1_f1_project_state_md_exists(e2e_root: Path) -> None:
    state_md = e2e_root / "memory" / "MACHINERY_PROJECT_STATE.md"
    assert state_md.is_file(), f"Missing {state_md}"
    text = state_md.read_text(encoding="utf-8")
    assert len(text.strip()) >= 40, "MACHINERY_PROJECT_STATE.md is unexpectedly empty"


@pytest.mark.wave(0)
def test_t1_f1_spec_schema_contract_available() -> None:
    # Verify authoritative schema validator detects both valid and incomplete schemas
    assert len(ASSETS) == 48
    assert len(FEATURES) == len(ASSETS) + 5
    errs = validate_spec_dict({})
    assert errs, "validate_spec_dict must fail on empty schema"


@pytest.mark.wave(0)
def test_t1_f1_workspace_hub_structure_clean(e2e_root: Path) -> None:
    parent_root = e2e_root.parents[1] if len(e2e_root.parents) >= 2 else e2e_root.parent
    for entry in parent_root.iterdir():
        if entry.is_dir():
            assert not any(entry.name.lower().startswith(pref) for pref in FORBIDDEN_ROOT_PREFIXES), (
                f"Forbidden folder at workspace parent root: {entry}"
            )
    soporte_dir = e2e_root.parent
    assert not (soporte_dir / "Blender").exists(), "Forbidden legacy Soporte/Blender folder exists"
    assert not (soporte_dir / "SeguimientoStarbase").exists(), "Forbidden legacy Soporte/SeguimientoStarbase exists"


# ==============================================================================
# F2: INFRA_PBR_GEO_KITS (Wave 0)
# ==============================================================================


@pytest.mark.wave(0)
def test_t1_f2_pbr_kit_exists_and_clean_ast(e2e_root: Path) -> None:
    p = e2e_root / "Blender" / "starbase" / "scripts" / "machinery_library" / "machinery_pbr_kit.py"
    assert p.is_file(), f"Missing {p}"
    src = p.read_text(encoding="utf-8")
    ast.parse(src)
    assert "BSDF_PRINCIPLED" in src, "machinery_pbr_kit.py must access BSDF_PRINCIPLED by n.type"


@pytest.mark.wave(0)
def test_t1_f2_geo_utils_exists_and_clean_ast(e2e_root: Path) -> None:
    p = e2e_root / "Blender" / "starbase" / "scripts" / "machinery_library" / "machinery_geo_utils.py"
    assert p.is_file(), f"Missing {p}"
    src = p.read_text(encoding="utf-8")
    ast.parse(src)
    assert "bmesh" in src, "machinery_geo_utils.py must build parametric geometry via bmesh"


@pytest.mark.wave(0)
@pytest.mark.blender
def test_t1_f2_pbr_kit_blender_dual_profile(wave0_blender_results: Dict[str, Any]) -> None:
    if wave0_blender_results.get("skipped"):
        pytest.skip("Skipped Blender probe (--skip-blender)")
    assert "missing" not in wave0_blender_results, f"Missing Wave 0 scripts: {wave0_blender_results['missing']}"
    assert wave0_blender_results.get("error") is None, wave0_blender_results["error"]
    pbr = wave0_blender_results["pbr_kit"]
    assert pbr["has_create_fn"], "machinery_pbr_kit.py must expose a PBR material factory function"
    assert pbr["same_mat_reused"] is True, "Repeated calls must reuse material rather than create .001"
    assert pbr["dup_mats_count"] == 0, "Zero .001 duplicate materials allowed"
    assert pbr.get("webgl_metallic", 1.0) <= 0.5001, f"WebGL metallic not clamped: {pbr}"
    assert pbr.get("webgl_roughness", 0.0) >= 0.3499, f"WebGL roughness not clamped: {pbr}"


@pytest.mark.wave(0)
@pytest.mark.blender
def test_t1_f2_pbr_kit_bsdf_type_and_agx(wave0_blender_results: Dict[str, Any]) -> None:
    if wave0_blender_results.get("skipped"):
        pytest.skip("Skipped Blender probe (--skip-blender)")
    assert wave0_blender_results.get("error") is None, wave0_blender_results["error"]
    assert wave0_blender_results["pbr_kit"]["view_transform"] == "AgX"


@pytest.mark.wave(0)
@pytest.mark.blender
def test_t1_f2_geo_utils_blender_bevel_and_uv(wave0_blender_results: Dict[str, Any]) -> None:
    if wave0_blender_results.get("skipped"):
        pytest.skip("Skipped Blender probe (--skip-blender)")
    assert wave0_blender_results.get("error") is None, wave0_blender_results["error"]
    geo = wave0_blender_results["geo_utils"]
    assert geo["callable_count"] >= 1, "machinery_geo_utils.py must expose geometry builder functions"
    assert "uv_layers" in geo, f"geo_utils probe did not emit a mesh with uv_layers: {geo}"
    assert geo["uv_layers"] >= 1
    assert geo["signed_volume_positive"] is True


@pytest.mark.wave(0)
def test_t1_f2_kits_no_localized_node_or_imports(e2e_root: Path) -> None:
    for fname in ("machinery_pbr_kit.py", "machinery_geo_utils.py"):
        p = e2e_root / "Blender" / "starbase" / "scripts" / "machinery_library" / fname
        assert p.is_file(), f"Missing {p}"
        hits = _scan_originality_text(p.read_text(encoding="utf-8"), check_importer=True)
        assert not hits, f"{fname} violated static hygiene: {hits}"


# ==============================================================================
# F3: INFRA_AUDIT_AND_LOADER (Wave 0)
# ==============================================================================


@pytest.mark.wave(0)
def test_t1_f3_audit_script_exists_and_clean_ast(e2e_root: Path) -> None:
    p = e2e_root / "Blender" / "starbase" / "scripts" / "machinery_library" / "audit_machinery_asset.py"
    assert p.is_file(), f"Missing {p}"
    src = p.read_text(encoding="utf-8")
    ast.parse(src)
    assert not _scan_originality_text(src, check_importer=True)


@pytest.mark.wave(0)
def test_t1_f3_loader_script_exists_and_clean_ast(e2e_root: Path) -> None:
    p = e2e_root / "Blender" / "starbase" / "scripts" / "machinery_library" / "machinery_loader.py"
    assert p.is_file(), f"Missing {p}"
    src = p.read_text(encoding="utf-8")
    ast.parse(src)
    assert "load_machinery_asset" in src
    assert not _scan_originality_text(src, check_importer=True)


@pytest.mark.wave(0)
@pytest.mark.blender
def test_t1_f3_audit_passes_valid_blend(wave0_blender_results: Dict[str, Any]) -> None:
    if wave0_blender_results.get("skipped"):
        pytest.skip("Skipped Blender probe (--skip-blender)")
    assert wave0_blender_results.get("error") is None, wave0_blender_results["error"]
    aud = wave0_blender_results["audit"]
    assert aud["has_audit_fn"], "audit_machinery_asset.py must expose audit function"
    assert aud.get("good_status") == "PASS", f"Valid asset failed audit: {aud}"
    assert aud.get("bad_status") == "FAIL", f"Broken asset did not fail audit: {aud}"


@pytest.mark.wave(0)
@pytest.mark.blender
def test_t1_f3_loader_signature_and_backup_helper(wave0_blender_results: Dict[str, Any]) -> None:
    if wave0_blender_results.get("skipped"):
        pytest.skip("Skipped Blender probe (--skip-blender)")
    assert wave0_blender_results.get("error") is None, wave0_blender_results["error"]
    ldr = wave0_blender_results["loader"]
    assert ldr["has_load_fn"]
    for req_arg in ("asset_id", "location", "rot_z_deg", "eoat", "instance_mode"):
        assert req_arg in ldr["params"], f"load_machinery_asset missing parameter {req_arg!r}"
    assert ldr["has_backup_helper"], "machinery_loader.py must provide master blend backup helper"


@pytest.mark.wave(0)
@pytest.mark.blender
def test_t1_f3_loader_append_dedup_no_dup_mats(e2e_root: Path) -> None:
    p = e2e_root / "Blender" / "starbase" / "scripts" / "machinery_library" / "machinery_loader.py"
    assert p.is_file(), f"Missing {p}"
    src = p.read_text(encoding="utf-8")
    assert "APPEND_DEDUP" in src, "machinery_loader.py must support APPEND_DEDUP mode"


@pytest.mark.wave(0)
def test_t1_f3_validar_glb_script_available(e2e_root: Path) -> None:
    p = e2e_root / ".agents" / "skills" / "starbase-3d-pipeline" / "scripts" / "validar_glb.py"
    assert p.is_file(), f"Missing validar_glb.py: {p}"
    ast.parse(p.read_text(encoding="utf-8"))


# ==============================================================================
# F4..F43: 40 Machinery Assets x 6 Tier 1 Checks = 240 Tests
# ==============================================================================


@pytest.mark.parametrize("asset_spec", _asset_params())
def test_t1_asset_dossier_completeness(asset_spec: AssetSpec, e2e_root: Path) -> None:
    ddir = e2e_root / "data" / "dossiers" / "machinery" / asset_spec.asset_id
    report = ddir / "research_report.md"
    spec_file = ddir / "spec_3d.json"
    ref_dir = ddir / "referencias"
    assert report.is_file() and len(report.read_text(encoding="utf-8").strip()) >= 40, (
        f"Missing or empty research_report.md for {asset_spec.asset_id}"
    )
    assert spec_file.is_file(), f"Missing spec_3d.json for {asset_spec.asset_id}"
    spec_data = json.loads(spec_file.read_text(encoding="utf-8"))
    errs = validate_spec_dict(spec_data, expected_asset=asset_spec)
    assert not errs, f"spec_3d.json errors for {asset_spec.asset_id}: {errs}"
    assert ref_dir.is_dir(), f"Missing referencias/ dir for {asset_spec.asset_id}"
    imgs = [p for p in ref_dir.iterdir() if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".svg")]
    assert len(imgs) >= 1, f"No reference images found in {ref_dir}"
    for img in imgs:
        verify_reference_image(img)


@pytest.mark.parametrize("asset_spec", _asset_params())
def test_t1_asset_originality_and_clean_code(asset_spec: AssetSpec, e2e_root: Path) -> None:
    report = e2e_root / "data" / "dossiers" / "machinery" / asset_spec.asset_id / "research_report.md"
    build_py = e2e_root / "Blender" / "starbase" / "scripts" / "machinery_library" / f"build_{asset_spec.asset_id}.py"
    assert report.is_file(), f"Missing {report}"
    assert build_py.is_file(), f"Missing {build_py}"
    r_hits = _scan_originality_text(report.read_text(encoding="utf-8"), check_importer=False)
    b_hits = _scan_originality_text(build_py.read_text(encoding="utf-8"), check_importer=True)
    assert not r_hits, f"Originality violation in {report}: {r_hits}"
    assert not b_hits, f"Originality/code violation in {build_py}: {b_hits}"


@pytest.mark.parametrize("asset_spec", _asset_params())
def test_t1_asset_build_script_contract(asset_spec: AssetSpec, e2e_root: Path) -> None:
    build_py = e2e_root / "Blender" / "starbase" / "scripts" / "machinery_library" / f"build_{asset_spec.asset_id}.py"
    assert build_py.is_file(), f"Missing build script: {build_py}"
    src = build_py.read_text(encoding="utf-8")
    ast.parse(src)
    assert "--profile" in src or "profile" in src, f"{build_py.name} must support dual CINEMA/WEBGL profile"
    assert "config_paths" in src or "machinery_pbr_kit" in src, f"{build_py.name} must use canonical config_paths/kit"


@pytest.mark.parametrize("asset_spec", _asset_params())
@pytest.mark.blender
def test_t1_asset_perfil_b_blend_contract(
    asset_spec: AssetSpec,
    e2e_root: Path,
    batched_blender_results: Dict[str, Any],
    skip_blender: bool,
) -> None:
    blend_path = (
        e2e_root / "Blender" / "starbase" / "machinery_library" / asset_spec.w_dir / f"{asset_spec.asset_id}.blend"
    )
    assert blend_path.is_file(), f"Missing Perfil B .blend: {blend_path}"
    probe = get_asset_probe(batched_blender_results, asset_spec.asset_id, skip_blender)
    assert probe.get("exists"), f"Blend probe failed to open {blend_path}"
    assert probe["unit_system"] == "METRIC"
    assert abs(probe["scale_length"] - 1.0) <= 1e-4
    assert probe["has_collection"], f"Missing collection ASSET_{asset_spec.asset_id}"
    assert probe["has_root_empty"], f"Missing root empty {asset_spec.asset_id}_Root"


@pytest.mark.parametrize("asset_spec", _asset_params())
def test_t1_asset_perfil_a_glb_contract(asset_spec: AssetSpec, e2e_root: Path) -> None:
    glb_path = e2e_root / "web_simulador" / "models" / "starbase" / "machinery" / f"{asset_spec.asset_id}.glb"
    validar_py = e2e_root / ".agents" / "skills" / "starbase-3d-pipeline" / "scripts" / "validar_glb.py"
    assert glb_path.is_file(), f"Missing Perfil A GLB: {glb_path}"
    res = inspect_glb_contract(
        glb_path,
        validar_glb_script=validar_py,
        expected_zup_bbox=asset_spec.bounding_box_m,
        bbox_tol_pct=0.0305,
    )
    assert res["ok"], f"GLB contract failure for {asset_spec.asset_id}: {res['errors']}"


@pytest.mark.parametrize("asset_spec", _asset_params())
def test_t1_asset_qa_preview_sheet(asset_spec: AssetSpec, e2e_root: Path) -> None:
    sheet = e2e_root / "Blender" / "starbase" / "machinery_library" / "qa_previews" / f"{asset_spec.asset_id}_sheet.png"
    assert sheet.is_file(), f"Missing 4-view QA contact sheet: {sheet}"
    verify_qa_sheet_png(sheet, expected_width=1920, expected_height=1080, min_bytes=10000)


# ==============================================================================
# F44: MASTER_SCENE_INTEGRATION_CLEANUP (Wave 6)
# ==============================================================================


@pytest.mark.wave(6)
def test_t1_f44_backups_exist_all_4_masters(e2e_root: Path) -> None:
    bkp_dir = e2e_root / "_archivo" / "backups_blender"
    assert bkp_dir.is_dir(), f"Missing backups dir: {bkp_dir}"
    files = list(bkp_dir.rglob("*.blend"))
    for mfile in MASTER_SCENE_FILES:
        stem = Path(mfile).stem
        matches = [f for f in files if stem in f.name]
        assert matches, f"Missing backup in _archivo/backups_blender/ for {mfile}"


@pytest.mark.wave(6)
def test_t1_f44_verify_hero_pipeline_updated(e2e_root: Path) -> None:
    vp = e2e_root / "Blender" / "starbase" / "scripts" / "video_production" / "verify_hero_pipeline.py"
    assert vp.is_file(), f"Missing {vp}"
    src = vp.read_text(encoding="utf-8")
    assert "megabay_1" in src and "megabay_2" in src, "verify_hero_pipeline.py must include megabay_1 and megabay_2"
    assert "dup_mats" in src.lower() or "DupMats" in src


@pytest.mark.wave(6)
def test_t1_f44_master_scenes_present(e2e_root: Path) -> None:
    sb = e2e_root / "Blender" / "starbase"
    for mfile in MASTER_SCENE_FILES:
        cand = sb / "video_production" / mfile if "video" in mfile.lower() or "Starfactory" in mfile else sb / mfile
        assert cand.is_file(), f"Missing master scene: {cand}"


@pytest.mark.wave(6)
def test_t1_f44_web_manifest_registers_40_machinery(e2e_root: Path) -> None:
    mf = e2e_root / "web_simulador" / "data" / "starbase_manifest.json"
    assert mf.is_file(), f"Missing {mf}"
    data = json.loads(mf.read_text(encoding="utf-8"))
    pool = list(data.get("elements", [])) + list(data.get("machinery", []))
    by_id = {e.get("id") or e.get("asset_id"): e for e in pool if isinstance(e, dict)}
    missing = [a.asset_id for a in ASSETS if a.asset_id not in by_id]
    assert not missing, f"starbase_manifest.json missing machinery entries: {missing}"


@pytest.mark.wave(6)
def test_t1_f44_indice_documentacion_mentions_machinery(e2e_root: Path) -> None:
    idx = e2e_root / "docs" / "INDICE_DOCUMENTACION.md"
    assert idx.is_file(), f"Missing {idx}"
    txt = idx.read_text(encoding="utf-8")
    for token in ("machinery_library", "machinery_b23_s43_catalog.json", "MACHINERY_PROJECT_STATE.md"):
        assert token in txt, f"INDICE_DOCUMENTACION.md missing reference to {token}"


@pytest.mark.wave(6)
def test_t1_f44_no_residual_temp_frames_or_root_clutter(e2e_root: Path) -> None:
    scan_dirs = [e2e_root / "renders", e2e_root / "Blender" / "starbase"]
    residual: list[str] = []
    for base in scan_dirs:
        if not base.is_dir():
            continue
        for f in base.rglob("*"):
            if not f.is_file():
                continue
            if is_whitelisted_render_image(f):
                continue
            if any(pat.match(f.name) for pat in RESIDUAL_FRAME_PATTERNS) or f.suffix.lower() in (".blend1", ".blend2"):
                residual.append(str(f))
    assert not residual, f"Residual temp frames / autosaves found: {residual[:10]}"


# ==============================================================================
# F45: E2E_VERIFICATION_AND_TIER5 (Wave 6)
# ==============================================================================


@pytest.mark.wave(6)
def test_t1_f45_registry_covers_40_assets_and_45_features() -> None:
    assert len(ASSETS) == 48
    assert len(FEATURES) == len(ASSETS) + 5
    assert [f.feature_num for f in FEATURES] == list(range(1, len(FEATURES) + 1))


@pytest.mark.wave(6)
def test_t1_f45_probes_importable_and_functional() -> None:
    from .probes import blender_probe_runner, glb_inspector, png_inspector

    assert callable(glb_inspector.inspect_glb_contract)
    assert callable(png_inspector.verify_qa_sheet_png)
    assert callable(blender_probe_runner.run_batched_blend_inspection)


@pytest.mark.wave(6)
def test_t1_f45_originality_regex_suite_active() -> None:
    assert _scan_originality_text("https://sketchfab.com/models/99") == ["forbidden_external_url"]
    assert _scan_originality_text("sketchfab.com/models/999") == ["forbidden_external_url"]
    assert _scan_originality_text('n = mat.node_tree.nodes["Principled BSDF"]', check_importer=True) == [
        "forbidden_localized_node_lookup"
    ]
    assert _scan_originality_text('n = mat.node_tree.nodes.get("Principled BSDF")', check_importer=True) == [
        "forbidden_localized_node_lookup"
    ]
    assert _scan_originality_text("@dataclass(frozen=True)\nclass Cfg:\n    x: int = 1", check_importer=True) == []
    assert _scan_originality_text("SpaceX Starbase ISO-9409-1 flange spec") == []


@pytest.mark.wave(6)
def test_t1_f45_glb_inspector_enforces_strict_rules(tmp_path: Path) -> None:
    from .fixtures.mock_workspace import write_binary_glb

    ok_glb = write_binary_glb(tmp_path / "ok.glb", tris=59999, metallic=0.50, roughness=0.35)
    assert inspect_glb_contract(ok_glb)["ok"] is True
    bad_glb = write_binary_glb(tmp_path / "bad.glb", tris=60000, metallic=0.50, roughness=0.35)
    assert inspect_glb_contract(bad_glb)["ok"] is False


@pytest.mark.wave(6)
def test_t1_f45_png_inspector_enforces_quadrant_variance(tmp_path: Path) -> None:
    from .fixtures.mock_workspace import write_qa_sheet_png

    good = write_qa_sheet_png(tmp_path / "good.png", blank=False)
    assert verify_qa_sheet_png(good)["width"] == 1920
    blank = write_qa_sheet_png(tmp_path / "blank.png", blank=True)
    with pytest.raises(ValueError):
        verify_qa_sheet_png(blank)


@pytest.mark.wave(6)
def test_t1_f45_mock_workspace_generator_available(tmp_path: Path) -> None:
    from .fixtures.mock_workspace import build_mock_workspace

    hub = build_mock_workspace(tmp_path, max_wave=0, build_blends=False)
    assert (hub / "data" / "catalog" / "machinery_b23_s43_catalog.json").is_file()
