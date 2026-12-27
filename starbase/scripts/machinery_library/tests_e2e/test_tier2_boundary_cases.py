"""Tier 2: Boundary & Corner Case tests (>= 5 checks per feature across all 45 features, >= 265 tests)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict

import pytest

from .asset_specs import (
    ALLOWED_RENDER_IMAGE_PARENTS,
    ASSETS,
    ASSETS_BY_ID,
    FORBIDDEN_ATTRIBUTION_RE,
    FORBIDDEN_EXTERNAL_URL_RE,
    FORBIDDEN_LICENSE_RE,
    FORBIDDEN_LOCALIZED_NODE_RE,
    FORBIDDEN_SOCIAL_HANDLE_RE,
    MASTER_SCENE_FILES,
    RESIDUAL_FRAME_PATTERNS,
    STARFACTORY_STATIONS,
    AssetSpec,
    is_whitelisted_render_image,
    validate_spec_dict,
)
from .conftest import get_asset_probe
from .fixtures.mock_workspace import make_spec_3d_dict, write_binary_glb, write_qa_sheet_png
from .probes.blender_probe_runner import (
    BlenderLockTimeoutError,
    run_blender_python_script,
    wait_for_qa_lock,
)
from .probes.glb_inspector import inspect_glb_contract
from .probes.png_inspector import verify_qa_sheet_png

pytestmark = pytest.mark.tier2


def _asset_params():
    return [
        pytest.param(
            spec,
            id=spec.asset_id,
            marks=[pytest.mark.wave(spec.wave), pytest.mark.asset(spec.asset_id)],
        )
        for spec in ASSETS
    ]


# ==============================================================================
# F1: INFRA_PATHS_CATALOG_STATE Boundary Tests (Wave 0)
# ==============================================================================


@pytest.mark.wave(0)
def test_t2_f1_all_paths_json_entries_within_hub_or_allowed(e2e_root: Path) -> None:
    paths_file = e2e_root / ".agents" / "skills" / "starbase-3d-pipeline" / "paths.json"
    data = json.loads(paths_file.read_text(encoding="utf-8"))
    hub_str = str(e2e_root.resolve()).lower()
    for key, val in data.items():
        if "machinery" in key.lower():
            resolved = str(Path(val).resolve()).lower()
            assert resolved.startswith(hub_str), f"{key} escapes hub root: {val}"


@pytest.mark.wave(0)
def test_t2_f1_catalog_no_duplicate_ids_and_valid_waves(e2e_root: Path) -> None:
    cat_path = e2e_root / "data" / "catalog" / "machinery_b23_s43_catalog.json"
    data = json.loads(cat_path.read_text(encoding="utf-8"))
    entries = data.get("elements", data.get("assets", data if isinstance(data, list) else []))
    ids = [e.get("asset_id") or e.get("id") for e in entries if isinstance(e, dict)]
    assert len(ids) == len(set(ids)), "Duplicate asset IDs in machinery catalog"
    for e in entries:
        aid = e.get("asset_id") or e.get("id")
        if aid in ASSETS_BY_ID:
            if "wave" in e:
                assert int(e["wave"]) == ASSETS_BY_ID[aid].wave
            if "family" in e:
                assert e["family"] == ASSETS_BY_ID[aid].family


@pytest.mark.wave(0)
def test_t2_f1_catalog_paths_match_canonical_layout(e2e_root: Path) -> None:
    cat_path = e2e_root / "data" / "catalog" / "machinery_b23_s43_catalog.json"
    data = json.loads(cat_path.read_text(encoding="utf-8"))
    entries = data.get("elements", data.get("assets", data if isinstance(data, list) else []))
    for e in entries:
        aid = e.get("asset_id") or e.get("id")
        if aid in ASSETS_BY_ID and "blend_path" in e:
            spec = ASSETS_BY_ID[aid]
            assert spec.w_dir in e["blend_path"], f"Catalog blend_path wrong family dir for {aid}: {e['blend_path']}"


@pytest.mark.wave(0)
def test_t2_f1_spec_schema_rejects_bad_origin_and_base_z() -> None:
    sample = make_spec_3d_dict(ASSETS[0])
    sample["base_z_m"] = 0.05
    sample["origin_m"] = [0.1, 0.0, 0.0]
    errs = validate_spec_dict(sample, expected_asset=ASSETS[0])
    assert any("base_z_m" in e for e in errs)
    assert any("origin_m" in e for e in errs)


@pytest.mark.wave(0)
def test_t2_f1_spec_schema_rejects_over_60k_webgl_budget() -> None:
    sample = make_spec_3d_dict(ASSETS[0])
    sample["triangle_budget_perfil_a_max"] = 60001
    errs = validate_spec_dict(sample, expected_asset=ASSETS[0])
    assert any("triangle_budget_perfil_a_max" in e for e in errs)


@pytest.mark.wave(0)
def test_t2_f1_state_md_tracks_wave_milestones(e2e_root: Path) -> None:
    txt = (e2e_root / "memory" / "MACHINERY_PROJECT_STATE.md").read_text(encoding="utf-8")
    assert "Wave 0" in txt or "M1" in txt


# ==============================================================================
# F2: INFRA_PBR_GEO_KITS Boundary Tests (Wave 0)
# ==============================================================================


@pytest.mark.wave(0)
def test_t2_f2_pbr_kit_webgl_metallic_boundary_050_vs_051(tmp_path: Path) -> None:
    g_ok = write_binary_glb(tmp_path / "m050.glb", tris=100, metallic=0.50, roughness=0.35)
    g_bad = write_binary_glb(tmp_path / "m051.glb", tris=100, metallic=0.51, roughness=0.35)
    assert inspect_glb_contract(g_ok)["ok"] is True
    assert inspect_glb_contract(g_bad)["ok"] is False


@pytest.mark.wave(0)
def test_t2_f2_pbr_kit_webgl_roughness_boundary_035_vs_034(tmp_path: Path) -> None:
    g_ok = write_binary_glb(tmp_path / "r035.glb", tris=100, metallic=0.50, roughness=0.35)
    g_bad = write_binary_glb(tmp_path / "r034.glb", tris=100, metallic=0.50, roughness=0.34)
    assert inspect_glb_contract(g_ok)["ok"] is True
    assert inspect_glb_contract(g_bad)["ok"] is False


@pytest.mark.wave(0)
@pytest.mark.blender
def test_t2_f2_pbr_kit_repeated_calls_zero_dot001(
    e2e_root: Path,
    blender_exe: Path,
    skip_blender: bool,
    ignore_qa_lock: bool,
    lock_timeout_s: float,
) -> None:
    if skip_blender:
        pytest.skip("Skipped Blender probe (--skip-blender)")
    mch_dir = e2e_root / "Blender" / "starbase" / "scripts" / "machinery_library"
    pbr_py = mch_dir / "machinery_pbr_kit.py"
    assert pbr_py.is_file()
    code = r'''
import sys
sys.dont_write_bytecode = True
import re
from pathlib import Path
import bpy
mch_dir = Path(sys.argv[sys.argv.index("--") + 1])
sys.path.insert(0, str(mch_dir))
import machinery_pbr_kit as pbr
bpy.ops.wm.read_factory_settings(use_empty=True)
if hasattr(pbr, "make_steel_304l_mat"):
    for _ in range(5):
        pbr.make_steel_304l_mat("RepeatedSteel", profile="CINEMA")
else:
    fn = next(getattr(pbr, n) for n in ("create_pbr_material", "make_pbr_material") if hasattr(pbr, n))
    for _ in range(5):
        fn("RepeatedSteel", metallic=0.95, roughness=0.30, profile="CINEMA")
dups = [m.name for m in bpy.data.materials if re.match(r"^.+\.\d{3}$", m.name)]
assert not dups, f"Duplicate materials generated: {dups}"
'''
    with tempfile.TemporaryDirectory() as td:
        sp = Path(td) / "t_pbr.py"
        sp.write_text(code, encoding="utf-8")
        proc = run_blender_python_script(
            blender_exe, sp, extra_args=[str(mch_dir)], root_dir=e2e_root, ignore_qa_lock=ignore_qa_lock, lock_timeout_s=lock_timeout_s
        )
        assert proc.returncode == 0, f"{proc.stdout}\n{proc.stderr}"


@pytest.mark.wave(0)
def test_t2_f2_pbr_kit_no_localized_bsdf_names_anywhere(e2e_root: Path) -> None:
    pbr_py = e2e_root / "Blender" / "starbase" / "scripts" / "machinery_library" / "machinery_pbr_kit.py"
    src = pbr_py.read_text(encoding="utf-8")
    assert not FORBIDDEN_LOCALIZED_NODE_RE.search(src)


@pytest.mark.wave(0)
@pytest.mark.blender
def test_t2_f2_geo_utils_uv_coverage_and_positive_volume(
    e2e_root: Path,
    blender_exe: Path,
    skip_blender: bool,
    ignore_qa_lock: bool,
    lock_timeout_s: float,
) -> None:
    if skip_blender:
        pytest.skip("Skipped Blender probe (--skip-blender)")
    mch_dir = e2e_root / "Blender" / "starbase" / "scripts" / "machinery_library"
    geo_py = mch_dir / "machinery_geo_utils.py"
    assert geo_py.is_file()
    code = r'''
import sys
sys.dont_write_bytecode = True
from pathlib import Path
import bpy, bmesh
mch_dir = Path(sys.argv[sys.argv.index("--") + 1])
sys.path.insert(0, str(mch_dir))
import machinery_geo_utils as geo
bpy.ops.wm.read_factory_settings(use_empty=True)
if hasattr(geo, "add_beveled_box") and hasattr(geo, "finish_bmesh_to_object"):
    bm_in = bmesh.new()
    geo.add_beveled_box(bm_in, (0.0, 0.0, 0.5), (2.0, 1.0, 1.0), bevel_width=0.01)
    obj = geo.finish_bmesh_to_object(
        "BoxCheck", bm_in, None, bpy.context.scene.collection, uv_mode="BOX", sharp_angle_deg=35.0
    )
    if hasattr(geo, "ensure_mesh_uvs"):
        uv_pct = geo.ensure_mesh_uvs(obj, method="BOX", scale=1.0)
        assert uv_pct >= 98.0, f"Expected >=98% UV coverage, got {uv_pct}"
elif hasattr(geo, "create_box_with_uv"):
    obj = geo.create_box_with_uv("BoxCheck", size=(2.0, 1.0, 1.0), location=(0.0, 0.0, 0.5))
else:
    raise AssertionError("machinery_geo_utils.py exports no supported box/UV builder API")

assert len(obj.data.uv_layers) > 0, "Expected at least one UV layer"
uv_data = (obj.data.uv_layers.active or obj.data.uv_layers[0]).data
valid_uv = 0
for poly in obj.data.polygons:
    loops = poly.loop_indices
    if len(loops) < 3:
        continue
    uvs = [(float(uv_data[li].uv[0]), float(uv_data[li].uv[1])) for li in loops]
    u0, v0 = uvs[0]
    area2d = 0.5 * abs(
        sum(
            (uvs[i][0] - u0) * (uvs[(i + 1) % len(loops)][1] - v0)
            - (uvs[(i + 1) % len(loops)][0] - u0) * (uvs[i][1] - v0)
            for i in range(len(loops))
        )
    )
    if area2d > 1e-12:
        valid_uv += 1
assert valid_uv == len(obj.data.polygons), f"Degenerate UVs: {valid_uv}/{len(obj.data.polygons)}"

bm = bmesh.new()
bm.from_mesh(obj.data)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
bmesh.ops.triangulate(bm, faces=list(bm.faces))
vol = sum(f.verts[0].co.dot(f.verts[1].co.cross(f.verts[2].co)) / 6.0 for f in bm.faces if len(f.verts) >= 3)
bm.free()
assert vol > 0.0, f"Expected outward normals (positive signed vol), got {vol}"
'''
    with tempfile.TemporaryDirectory() as td:
        sp = Path(td) / "t_geo.py"
        sp.write_text(code, encoding="utf-8")
        proc = run_blender_python_script(
            blender_exe, sp, extra_args=[str(mch_dir)], root_dir=e2e_root, ignore_qa_lock=ignore_qa_lock, lock_timeout_s=lock_timeout_s
        )
        assert proc.returncode == 0, f"{proc.stdout}\n{proc.stderr}"


@pytest.mark.wave(0)
def test_t2_f2_geo_utils_zero_forbidden_external_imports(e2e_root: Path) -> None:
    geo_py = e2e_root / "Blender" / "starbase" / "scripts" / "machinery_library" / "machinery_geo_utils.py"
    src = geo_py.read_text(encoding="utf-8")
    assert not FORBIDDEN_EXTERNAL_URL_RE.search(src)


# ==============================================================================
# F3: INFRA_AUDIT_AND_LOADER Boundary Tests (Wave 0)
# ==============================================================================


@pytest.mark.wave(0)
def test_t2_f3_glb_boundary_59999_pass_vs_60000_fail(e2e_root: Path, tmp_path: Path) -> None:
    validar_py = e2e_root / ".agents" / "skills" / "starbase-3d-pipeline" / "scripts" / "validar_glb.py"
    g_ok = write_binary_glb(tmp_path / "t59999.glb", tris=59999, metallic=0.45, roughness=0.40)
    g_fail = write_binary_glb(tmp_path / "t60000.glb", tris=60000, metallic=0.45, roughness=0.40)
    res_ok = inspect_glb_contract(g_ok, validar_glb_script=validar_py)
    res_fail = inspect_glb_contract(g_fail, validar_glb_script=validar_py)
    assert res_ok["ok"] is True, res_ok["errors"]
    assert res_fail["ok"] is False


@pytest.mark.wave(0)
def test_t2_f3_png_boundary_1920x1080_vs_1919x1080_and_small_bytes(tmp_path: Path) -> None:
    p_ok = write_qa_sheet_png(tmp_path / "ok.png", width=1920, height=1080, blank=False)
    p_bad_dim = write_qa_sheet_png(tmp_path / "bad_dim.png", width=1919, height=1080, blank=False)
    assert verify_qa_sheet_png(p_ok)["width"] == 1920
    with pytest.raises(ValueError):
        verify_qa_sheet_png(p_bad_dim)
    tiny = tmp_path / "tiny.png"
    tiny.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100)
    with pytest.raises(ValueError):
        verify_qa_sheet_png(tiny)


@pytest.mark.wave(0)
@pytest.mark.blender
def test_t2_f3_audit_rejects_broken_blend_variants_in_tmp(
    e2e_root: Path,
    blender_exe: Path,
    skip_blender: bool,
    ignore_qa_lock: bool,
    lock_timeout_s: float,
) -> None:
    if skip_blender:
        pytest.skip("Skipped Blender probe (--skip-blender)")
    mch_dir = e2e_root / "Blender" / "starbase" / "scripts" / "machinery_library"
    assert (mch_dir / "audit_machinery_asset.py").is_file()
    code = r'''
import sys
sys.dont_write_bytecode = True
import json, tempfile
from pathlib import Path
import bpy, bmesh
mch_dir = Path(sys.argv[sys.argv.index("--") + 1])
sys.path.insert(0, str(mch_dir))
import audit_machinery_asset as aud

def make_scene(z_offset=0.0, with_uv=True, dup_mat=False, unlinked=False, invert=False):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    bpy.context.scene.unit_settings.scale_length = 1.0
    col = bpy.data.collections.new("ASSET_MCH_99_test")
    bpy.context.scene.collection.children.link(col)
    col.objects.link(bpy.data.objects.new("MCH_99_test_Root", None))
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.z += 0.5 + z_offset
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    if invert:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    me = bpy.data.meshes.new("M")
    bm.to_mesh(me); bm.free()
    if with_uv:
        uv = me.uv_layers.new(name="UVMap")
        for p in me.polygons:
            for li in p.loop_indices:
                co = me.vertices[me.loops[li].vertex_index].co
                uv.data[li].uv = (co.x + co.z, co.y + co.z)
    m = bpy.data.materials.new("MatBase.001" if dup_mat else "MatBase")
    m.use_nodes = True
    if unlinked:
        for l in list(m.node_tree.links):
            m.node_tree.links.remove(l)
    me.materials.append(m)
    col.objects.link(bpy.data.objects.new("Obj", me))

if hasattr(aud, "audit_blend_against_spec"):
    with tempfile.TemporaryDirectory() as td_sp:
        sp = Path(td_sp) / "spec_3d.json"
        sp.write_text(json.dumps({
            "asset_id": "MCH_99_test",
            "collection_name": "ASSET_MCH_99_test",
            "root_empty": "MCH_99_test_Root",
            "bounding_box_m": {"width_x": 1.0, "depth_y": 1.0, "height_z": 1.0},
            "base_z_m": 0.0,
            "triangle_budget_perfil_b": [1, 1000],
            "rig_type": "Static",
            "articulated_nodes": [],
        }), encoding="utf-8")
        make_scene()
        res0 = aud.audit_blend_against_spec(sp)
        assert res0["status"] == "PASS", res0
        for kwargs in (
            {"z_offset": 0.2},
            {"with_uv": False},
            {"dup_mat": True},
            {"unlinked": True},
            {"invert": True},
        ):
            make_scene(**kwargs)
            assert aud.audit_blend_against_spec(sp)["status"] == "FAIL", f"Failed to reject {kwargs}"
else:
    fn = next(getattr(aud, n) for n in ("audit_current_scene", "audit_blend", "run_audit") if hasattr(aud, n))
    spec = {"bounding_box_m": {"width_x": 1.0, "depth_y": 1.0, "height_z": 1.0}}
    make_scene()
    assert fn("MCH_99_test", spec)["status"] == "PASS"
    for kwargs in (
        {"z_offset": 0.2},
        {"with_uv": False},
        {"dup_mat": True},
        {"unlinked": True},
        {"invert": True},
    ):
        make_scene(**kwargs)
        assert fn("MCH_99_test", spec)["status"] == "FAIL", f"Failed to reject {kwargs}"
'''
    with tempfile.TemporaryDirectory() as td:
        sp = Path(td) / "t_aud.py"
        sp.write_text(code, encoding="utf-8")
        proc = run_blender_python_script(
            blender_exe, sp, extra_args=[str(mch_dir)], root_dir=e2e_root, ignore_qa_lock=ignore_qa_lock, lock_timeout_s=lock_timeout_s
        )
        assert proc.returncode == 0, f"{proc.stdout}\n{proc.stderr}"


@pytest.mark.wave(0)
def test_t2_f3_qa_lock_wait_and_timeout_in_isolated_tmp(tmp_path: Path) -> None:
    lock_dir = tmp_path / "Blender" / "starbase" / "machinery_library"
    lock_dir.mkdir(parents=True, exist_ok=True)
    lock_file = lock_dir / ".blender_qa.lock"
    lock_file.write_text(json.dumps({"pid": 99999999, "ts": time.time()}), encoding="utf-8")
    # Dead PID lock should be treated as stale and NOT block
    wait_for_qa_lock(tmp_path, ignore_qa_lock=False, timeout_s=0.3, poll_interval_s=0.05)

    # Empty active lock (fresh mtime) should block and raise BlenderLockTimeoutError
    lock_file.write_text("", encoding="utf-8")
    with pytest.raises(BlenderLockTimeoutError):
        wait_for_qa_lock(tmp_path, ignore_qa_lock=False, timeout_s=0.15, poll_interval_s=0.05)
    # Bypass flag skips lock wait
    wait_for_qa_lock(tmp_path, ignore_qa_lock=True, timeout_s=0.05)


@pytest.mark.wave(0)
@pytest.mark.blender
def test_t2_f3_loader_append_dedup_double_load_zero_dups(
    e2e_root: Path,
    blender_exe: Path,
    skip_blender: bool,
    ignore_qa_lock: bool,
    lock_timeout_s: float,
) -> None:
    if skip_blender:
        pytest.skip("Skipped Blender probe (--skip-blender)")
    mch_dir = e2e_root / "Blender" / "starbase" / "scripts" / "machinery_library"
    assert (mch_dir / "machinery_loader.py").is_file()
    code = r'''
import sys
sys.dont_write_bytecode = True
import inspect, re, tempfile
from pathlib import Path
import bpy, bmesh
mch_dir = Path(sys.argv[sys.argv.index("--") + 1])
sys.path.insert(0, str(mch_dir.parent))
sys.path.insert(0, str(mch_dir))
import machinery_loader as loader
bpy.ops.wm.read_factory_settings(use_empty=True)
m1 = bpy.data.materials.new("SharedSteel")
m2 = bpy.data.materials.new("SharedSteel.001")
me = bpy.data.meshes.new("M")
me.materials.append(m2)
obj = bpy.data.objects.new("O", me)
bpy.context.scene.collection.objects.link(obj)
if hasattr(loader, "_deduplicate_datablocks"):
    loader._deduplicate_datablocks([obj], {"SharedSteel": m1}, {}, {})
elif hasattr(loader, "_dedup_materials"):
    loader._dedup_materials()
else:
    raise AssertionError("machinery_loader.py exports neither _deduplicate_datablocks nor _dedup_materials")
dups = [m.name for m in bpy.data.materials if re.match(r"^.+\.\d{3}$", m.name) and m.users > 0]
assert not dups, f"Material deduplication left duplicates: {dups}"

if hasattr(loader, "load_machinery_asset") and "blend_override" in inspect.signature(loader.load_machinery_asset).parameters:
    with tempfile.TemporaryDirectory() as td_b:
        bfile = Path(td_b) / "_DoubleLoad_Asset.blend"
        bpy.ops.wm.read_factory_settings(use_empty=True)
        col = bpy.data.collections.new("ASSET__TEST_DBL")
        bpy.context.scene.collection.children.link(col)
        col.objects.link(bpy.data.objects.new("_TEST_DBL_Root", None))
        mat = bpy.data.materials.new("DBL_Shared_Mat")
        mat.use_nodes = True
        bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
        me_a = bpy.data.meshes.new("DBL_Mesh"); bm.to_mesh(me_a); bm.free()
        me_a.materials.append(mat)
        col.objects.link(bpy.data.objects.new("DBL_Obj", me_a))
        bpy.ops.wm.save_as_mainfile(filepath=str(bfile))

        bpy.ops.wm.read_factory_settings(use_empty=True)
        loader.load_machinery_asset("_TEST_DBL", location=(0, 0, 0), instance_mode="APPEND_DEDUP", blend_override=str(bfile))
        loader.load_machinery_asset("_TEST_DBL", location=(3, 0, 0), instance_mode="APPEND_DEDUP", name_prefix="B_", blend_override=str(bfile))
        dups2 = [m.name for m in bpy.data.materials if re.match(r"^.+\.\d{3}$", m.name) and m.users > 0]
        assert not dups2, f"Double APPEND_DEDUP created duplicate materials: {dups2}"
'''
    with tempfile.TemporaryDirectory() as td:
        sp = Path(td) / "t_dedup.py"
        sp.write_text(code, encoding="utf-8")
        proc = run_blender_python_script(
            blender_exe, sp, extra_args=[str(mch_dir)], root_dir=e2e_root, ignore_qa_lock=ignore_qa_lock, lock_timeout_s=lock_timeout_s
        )
        assert proc.returncode == 0, f"{proc.stdout}\n{proc.stderr}"


@pytest.mark.wave(0)
def test_t2_f3_validar_glb_rejects_empty_or_corrupt_glb(e2e_root: Path, tmp_path: Path) -> None:
    validar_py = e2e_root / ".agents" / "skills" / "starbase-3d-pipeline" / "scripts" / "validar_glb.py"
    corrupt = tmp_path / "corrupt.glb"
    corrupt.write_bytes(b"NOT_A_GLB_FILE")
    proc = subprocess.run(
        [sys.executable, "-B", str(validar_py), "--glb", str(corrupt), "--max-tris", "60000"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode != 0


# ==============================================================================
# F4..F43: 40 Machinery Assets x 6 Boundary Tests = 240 Tests
# ==============================================================================


@pytest.mark.parametrize("asset_spec", _asset_params())
@pytest.mark.blender
def test_t2_asset_bbox_within_3pct_spec(
    asset_spec: AssetSpec,
    e2e_root: Path,
    batched_blender_results: Dict[str, Any],
    skip_blender: bool,
) -> None:
    probe = get_asset_probe(batched_blender_results, asset_spec.asset_id, skip_blender)
    assert probe.get("exists"), f"Missing .blend for {asset_spec.asset_id}"
    spec_file = e2e_root / "data" / "dossiers" / "machinery" / asset_spec.asset_id / "spec_3d.json"
    spec_bbox = json.loads(spec_file.read_text(encoding="utf-8"))["bounding_box_m"]
    wb = probe["world_bbox"]
    for axis in ("width_x", "depth_y", "height_z"):
        expected = float(spec_bbox[axis])
        actual = float(wb[axis])
        rel_err = abs(actual - expected) / max(1e-6, expected)
        assert rel_err <= 0.0305, (
            f"{asset_spec.asset_id} {axis}={actual:.4f}m outside ±3% of spec {expected:.4f}m ({rel_err*100:.2f}%)"
        )


@pytest.mark.parametrize("asset_spec", _asset_params())
@pytest.mark.blender
def test_t2_asset_base_z_zero_and_root_origin(
    asset_spec: AssetSpec,
    batched_blender_results: Dict[str, Any],
    skip_blender: bool,
) -> None:
    probe = get_asset_probe(batched_blender_results, asset_spec.asset_id, skip_blender)
    assert probe.get("exists"), f"Missing .blend for {asset_spec.asset_id}"
    min_z = float(probe["world_bbox"]["min_z"])
    assert -0.015 <= min_z <= 0.015, f"{asset_spec.asset_id} base min_z={min_z:.4f}m != 0.00m"
    rloc = probe.get("root_location")
    assert rloc is not None, f"Missing {asset_spec.asset_id}_Root"
    assert all(abs(c) <= 0.005 for c in rloc), f"{asset_spec.asset_id}_Root origin {rloc} != (0,0,0)"


@pytest.mark.parametrize("asset_spec", _asset_params())
@pytest.mark.blender
def test_t2_asset_uv_98pct_and_zero_inverted_normals(
    asset_spec: AssetSpec,
    batched_blender_results: Dict[str, Any],
    skip_blender: bool,
) -> None:
    probe = get_asset_probe(batched_blender_results, asset_spec.asset_id, skip_blender)
    assert probe.get("exists"), f"Missing .blend for {asset_spec.asset_id}"
    assert probe["mesh_count"] >= 1
    assert probe["uv_coverage_pct"] >= 98.0, (
        f"{asset_spec.asset_id} UV coverage {probe['uv_coverage_pct']}% < 98% (missing={probe['uv_missing_meshes']})"
    )
    assert not probe["inverted_normal_meshes"], (
        f"{asset_spec.asset_id} has inverted exterior normals: {probe['inverted_normal_meshes']}"
    )


@pytest.mark.parametrize("asset_spec", _asset_params())
@pytest.mark.blender
def test_t2_asset_zero_dup_mats_no_broken_nodes_agx(
    asset_spec: AssetSpec,
    batched_blender_results: Dict[str, Any],
    skip_blender: bool,
) -> None:
    probe = get_asset_probe(batched_blender_results, asset_spec.asset_id, skip_blender)
    assert probe.get("exists"), f"Missing .blend for {asset_spec.asset_id}"
    assert not probe["dup_materials"], f"{asset_spec.asset_id} duplicate .001 materials: {probe['dup_materials']}"
    assert not probe["broken_shader_nodes"], f"{asset_spec.asset_id} broken shaders: {probe['broken_shader_nodes']}"
    assert probe["view_transform"] == "AgX", f"{asset_spec.asset_id} view_transform={probe['view_transform']} != AgX"


@pytest.mark.parametrize("asset_spec", _asset_params())
@pytest.mark.blender
def test_t2_asset_dual_tri_budgets_and_yup_glb(
    asset_spec: AssetSpec,
    e2e_root: Path,
    batched_blender_results: Dict[str, Any],
    skip_blender: bool,
) -> None:
    probe = get_asset_probe(batched_blender_results, asset_spec.asset_id, skip_blender)
    assert probe.get("exists"), f"Missing .blend for {asset_spec.asset_id}"
    tris_b = int(probe["evaluated_tris"])
    spec_data = json.loads(
        (e2e_root / "data" / "dossiers" / "machinery" / asset_spec.asset_id / "spec_3d.json").read_text(encoding="utf-8")
    )
    b_lo, b_hi = asset_spec.tri_budget_b
    spec_tb = spec_data.get("triangle_budget_perfil_b", [b_lo, b_hi])
    if asset_spec.legacy_highpoly_allowed and spec_data.get("reused_legacy_highpoly"):
        assert tris_b >= 8000, f"{asset_spec.asset_id} Perfil B tris {tris_b} < 8000"
    elif asset_spec.legacy_highpoly_allowed:
        hi_bound = max(b_hi, int(spec_tb[1]))
        assert 8000 <= tris_b <= hi_bound, f"{asset_spec.asset_id} Perfil B tris {tris_b} outside [8000, {hi_bound}]"
    else:
        assert b_lo <= tris_b <= b_hi, f"{asset_spec.asset_id} Perfil B tris {tris_b} outside [{b_lo}, {b_hi}]"

    glb_path = e2e_root / "web_simulador" / "models" / "starbase" / "machinery" / f"{asset_spec.asset_id}.glb"
    res = inspect_glb_contract(glb_path, expected_zup_bbox=asset_spec.bounding_box_m, bbox_tol_pct=0.0305)
    assert res["ok"], f"{asset_spec.asset_id} Perfil A GLB failed: {res['errors']}"


@pytest.mark.parametrize("asset_spec", _asset_params())
@pytest.mark.blender
def test_t2_asset_rig_type_and_articulated_nodes(
    asset_spec: AssetSpec,
    batched_blender_results: Dict[str, Any],
    skip_blender: bool,
) -> None:
    probe = get_asset_probe(batched_blender_results, asset_spec.asset_id, skip_blender)
    assert probe.get("exists"), f"Missing .blend for {asset_spec.asset_id}"
    if asset_spec.rig_type == "Armature":
        assert probe["armatures"], f"{asset_spec.asset_id} requires an Armature rig"
        if asset_spec.armature_name:
            arm_names = {a["name"] for a in probe["armatures"]}
            assert asset_spec.armature_name in arm_names, (
                f"{asset_spec.asset_id} expected Armature {asset_spec.armature_name!r}, found {arm_names}"
            )
    else:
        assert probe["ctrl_objects"], f"{asset_spec.asset_id} requires CTRL_* / sub-root rig empties"

    found_nodes = set(probe.get("rig_nodes_found", []))
    missing = [
        n
        for n in asset_spec.articulated_nodes
        if not (n in found_nodes or f"ASSET_{n}" in found_nodes or f"{n}_Root" in found_nodes)
    ]
    assert not missing, f"{asset_spec.asset_id} missing articulated nodes: {missing}"


# ==============================================================================
# F44: MASTER_SCENE_INTEGRATION_CLEANUP Boundary Tests (Wave 6)
# ==============================================================================


@pytest.mark.wave(6)
def test_t2_f44_backups_valid_blender_magic_and_size(e2e_root: Path) -> None:
    bkp_dir = e2e_root / "_archivo" / "backups_blender"
    all_blends = list(bkp_dir.rglob("*.blend"))
    for mfile in MASTER_SCENE_FILES:
        stem = Path(mfile).stem
        cand = [f for f in all_blends if stem in f.name]
        assert cand, f"Missing backup for {mfile}"
        head = cand[0].read_bytes()[:7]
        assert head == b"BLENDER", f"Backup {cand[0]} lacks BLENDER magic header (got {head!r})"


@pytest.mark.wave(6)
def test_t2_f44_verify_hero_pipeline_enforces_dupmats_zero(e2e_root: Path) -> None:
    vp = e2e_root / "Blender" / "starbase" / "scripts" / "video_production" / "verify_hero_pipeline.py"
    src = vp.read_text(encoding="utf-8")
    assert "sys.exit(1)" in src or "raise SystemExit" in src, "verify_hero_pipeline.py must exit non-zero on failure"
    assert "len(dup_mats) == 0" in src or "dup_mats" in src


@pytest.mark.wave(6)
@pytest.mark.blender
def test_t2_f44_starfactory_station_coordinates_boundary(
    batched_blender_results: Dict[str, Any],
    skip_blender: bool,
) -> None:
    if skip_blender or batched_blender_results.get("skipped"):
        pytest.skip("Skipped Blender probe (--skip-blender)")
    ms = batched_blender_results.get("master_scenes", {}).get("Starfactory_Produccion_Video.blend")
    assert ms and ms.get("exists"), "Missing Starfactory_Produccion_Video.blend"
    stations = ms.get("stations", {})
    for st_name, (exp_x, exp_y, _) in STARFACTORY_STATIONS.items():
        st_key = st_name[:4]
        assert st_key in stations, f"Missing station {st_key} in Starfactory_Produccion_Video.blend"
        sb = stations[st_key]["bbox"]
        cx = 0.5 * (sb["min_x"] + sb["max_x"])
        cy = 0.5 * (sb["min_y"] + sb["max_y"])
        assert abs(cx - exp_x) <= 6.0, f"{st_key} X center {cx:.2f}m far from {exp_x}"
        assert abs(cy - exp_y) <= 6.0, f"{st_key} Y center {cy:.2f}m far from {exp_y}"


@pytest.mark.wave(6)
@pytest.mark.blender
def test_t2_f44_rollout_hwy4_z_clearance_boundary(
    batched_blender_results: Dict[str, Any],
    skip_blender: bool,
) -> None:
    if skip_blender or batched_blender_results.get("skipped"):
        pytest.skip("Skipped Blender probe (--skip-blender)")
    ms = batched_blender_results.get("master_scenes", {}).get("starbase_rollout_gse_video.blend")
    assert ms and ms.get("exists"), "Missing starbase_rollout_gse_video.blend"
    objs = ms.get("key_objects", {})
    assert "Hwy4_Road_Asphalt" in objs, "Missing Hwy4_Road_Asphalt in starbase_rollout_gse_video.blend"
    assert abs(objs["Hwy4_Road_Asphalt"]["bbox"]["max_z"] - 0.06) <= 0.03
    assert "Rig_Liebherr_LR11350" in objs, "Missing Rig_Liebherr_LR11350 in starbase_rollout_gse_video.blend"
    loc = objs["Rig_Liebherr_LR11350"]["location"]
    assert abs(loc[0] - (-52.0)) <= 2.0 and abs(loc[1] - 24.0) <= 2.0 and abs(loc[2]) <= 0.05
    hp = ms.get("hero_prefixes", {})
    for pfx in ("GSE_BTS_", "GSE_STS_", "GSE_RTS_"):
        assert pfx in hp, f"Missing Hero rollout prefix {pfx} in starbase_rollout_gse_video.blend"
        assert abs(float(hp[pfx]["min_z"]) - 0.06) <= 0.03, (
            f"{pfx} min_z={hp[pfx]['min_z']} != ~0.06m Highway 4 asphalt height"
        )


@pytest.mark.wave(6)
def test_t2_f44_web_manifest_no_outdoor_gps_dumping(e2e_root: Path) -> None:
    mf = e2e_root / "web_simulador" / "data" / "starbase_manifest.json"
    data = json.loads(mf.read_text(encoding="utf-8"))
    unsafe = []
    for el in data.get("elements", []):
        eid = el.get("id") or el.get("asset_id") or ""
        if eid.startswith("MCH_"):
            coords = el.get("coordinates") if isinstance(el.get("coordinates"), dict) else {}
            lat = el.get("lat") if el.get("lat") is not None else coords.get("lat")
            lng = el.get("lng")
            if lng is None:
                lng = el.get("lon")
            if lng is None:
                lng = coords.get("lng") if coords.get("lng") is not None else coords.get("lon")
            has_gps = lat is not None and lng is not None
            is_skipped = bool(el.get("is_vehicle_or_part")) or el.get("category") in (
                "vehicles",
                "vehicle_parts",
                "vehicle_full",
                "vehicle_part",
            )
            if has_gps and not is_skipped:
                unsafe.append(eid)
    assert not unsafe, f"Machinery entries would trigger outdoor buildStaticInfrastructure() GPS dump: {unsafe}"


@pytest.mark.wave(6)
def test_t2_f44_whitelist_vs_residual_frame_regex_boundary() -> None:
    # Whitelisted audit naming must NOT trigger residual frame detection
    assert not any(p.match("audit_f0005.png") for p in RESIDUAL_FRAME_PATTERNS)
    assert not any(p.match("MCH_08_robot_6axis_base_sheet.png") for p in RESIDUAL_FRAME_PATTERNS)
    assert is_whitelisted_render_image(Path("renders/clip/audit_keyframes/audit_f0005.png")) is True
    # Numbered render frames MUST trigger residual frame detection even inside audit_keyframes/
    assert any(p.match("0001.png") for p in RESIDUAL_FRAME_PATTERNS)
    assert any(p.match("frame_0012.exr") for p in RESIDUAL_FRAME_PATTERNS)
    assert is_whitelisted_render_image(Path("renders/clip/audit_keyframes/0001.png")) is False
    assert "audit_keyframes" in ALLOWED_RENDER_IMAGE_PARENTS


# ==============================================================================
# F45: E2E_VERIFICATION_AND_TIER5 Boundary Tests (Wave 6)
# ==============================================================================


@pytest.mark.wave(6)
def test_t2_f45_originality_regex_positive_vs_negative_boundaries() -> None:
    # Allowed technical references must pass cleanly
    clean = "SpaceX Starbase Booster 23 & Ship 43; ISO-9409-1; created by SpaceX Starbase engineering."
    assert not FORBIDDEN_EXTERNAL_URL_RE.search(clean)
    assert not FORBIDDEN_LICENSE_RE.search(clean)
    assert not FORBIDDEN_ATTRIBUTION_RE.search(clean)
    assert not FORBIDDEN_SOCIAL_HANDLE_RE.search(clean)
    # Disallowed patterns must fail
    assert FORBIDDEN_EXTERNAL_URL_RE.search("sketchfab.com/models/999")
    assert FORBIDDEN_SOCIAL_HANDLE_RE.search("modeled with @user123")
    assert not FORBIDDEN_SOCIAL_HANDLE_RE.search("@dataclass\n@staticmethod\n@property")
    assert FORBIDDEN_LICENSE_RE.search("Licensed under CC0 1.0")
    assert FORBIDDEN_ATTRIBUTION_RE.search("adapted from external asset")


@pytest.mark.wave(6)
def test_t2_f45_localized_shader_regex_boundaries() -> None:
    assert FORBIDDEN_LOCALIZED_NODE_RE.search('mat.node_tree.nodes["BSDF Principista"]')
    assert FORBIDDEN_LOCALIZED_NODE_RE.search("mat.node_tree.nodes['Principled BSDF']")
    assert FORBIDDEN_LOCALIZED_NODE_RE.search('mat.node_tree.nodes.get("Principled BSDF")')
    assert FORBIDDEN_LOCALIZED_NODE_RE.search("mat.node_tree.nodes.get('Material Output', None)")
    assert not FORBIDDEN_LOCALIZED_NODE_RE.search("next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')")


@pytest.mark.wave(6)
def test_t2_f45_glb_omitted_metallic_defaults_to_1_fail(tmp_path: Path) -> None:
    bad = write_binary_glb(tmp_path / "omitted_met.glb", tris=100, metallic=None, roughness=0.45)
    res = inspect_glb_contract(bad)
    assert res["ok"] is False
    assert any("1.0000" in e or "metallicFactor" in e for e in res["errors"])


@pytest.mark.wave(6)
def test_t2_f45_png_solid_black_1920x1080_rejected(tmp_path: Path) -> None:
    blank = write_qa_sheet_png(tmp_path / "solid_black.png", width=1920, height=1080, blank=True)
    with pytest.raises(ValueError, match="blank/uniform"):
        verify_qa_sheet_png(blank, min_bytes=100)


@pytest.mark.wave(6)
def test_t2_f45_runner_no_summary_files_without_outdir(tmp_path: Path) -> None:
    from .fixtures.mock_workspace import build_mock_workspace

    hub = build_mock_workspace(tmp_path / "w", max_wave=0, build_blends=False)
    runner = Path(__file__).resolve().parent / "e2e_runner.py"
    proc = subprocess.run(
        [sys.executable, "-B", str(runner), "--root", str(hub), "--wave", "0", "--tier", "1", "--skip-blender", "-q"],
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert not (hub / "e2e_summary.json").exists()
    assert not (hub / "e2e_summary.md").exists()


@pytest.mark.wave(6)
def test_t2_f45_runner_exit_codes_2_and_5(tmp_path: Path) -> None:
    from .fixtures.mock_workspace import build_mock_workspace

    runner = Path(__file__).resolve().parent / "e2e_runner.py"
    proc2 = subprocess.run(
        [sys.executable, "-B", str(runner), "--root", str(tmp_path / "nonexistent_hub")],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc2.returncode == 2

    hub = build_mock_workspace(tmp_path / "w5", max_wave=0, build_blends=False)
    proc5 = subprocess.run(
        [
            sys.executable,
            "-B",
            str(runner),
            "--root",
            str(hub),
            "--wave",
            "0",
            "--asset",
            "MCH_99_DOES_NOT_EXIST",
            "--skip-blender",
            "-q",
        ],
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert proc5.returncode == 5
