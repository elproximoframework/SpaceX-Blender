"""Tier 5: Adversarial deep verification across all 40 assets, core kits, loader, auditor, master scenes, and hygiene."""

from __future__ import annotations

import ast
import json
import math
import os
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

import pytest

from .asset_specs import ASSETS, MASTER_SCENE_FILES
from .probes.blender_probe_runner import run_blender_python_script, wait_for_qa_lock

pytestmark = pytest.mark.tier5

_DUP_RE = re.compile(r"^.+\.\d{3}$")
_UNSEEDED_RAND_RE = re.compile(r"\b(?:random|np\.random|numpy\.random)\.(?:random|uniform|randint|choice|gauss|randrange|shuffle)\b")
_URL_RE = re.compile(r"https?://", re.IGNORECASE)
_EXTERNAL_IMP_RE = re.compile(
    r"(?:import_scene\.|wm\.obj_import|wm\.fbx_import|blenderkit|sketchfab|cgtrader|turbosquid)",
    re.IGNORECASE,
)


def _mat4_identity() -> List[List[float]]:
    return [
        [1.0, 0.0, 0.0, 0.0],
        [0.0, 1.0, 0.0, 0.0],
        [0.0, 0.0, 1.0, 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ]


def _mat4_mul(a: List[List[float]], b: List[List[float]]) -> List[List[float]]:
    return [
        [sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)]
        for i in range(4)
    ]


def _mat4_pt(m: List[List[float]], p: Tuple[float, float, float]) -> Tuple[float, float, float]:
    return (
        m[0][0] * p[0] + m[0][1] * p[1] + m[0][2] * p[2] + m[0][3],
        m[1][0] * p[0] + m[1][1] * p[1] + m[1][2] * p[2] + m[1][3],
        m[2][0] * p[0] + m[2][1] * p[1] + m[2][2] * p[2] + m[2][3],
    )


def _node_mat(node: Dict[str, Any]) -> List[List[float]]:
    if "matrix" in node and len(node["matrix"]) == 16:
        r = node["matrix"]
        return [
            [r[0], r[4], r[8], r[12]],
            [r[1], r[5], r[9], r[13]],
            [r[2], r[6], r[10], r[14]],
            [r[3], r[7], r[11], r[15]],
        ]
    tx, ty, tz = node.get("translation", [0.0, 0.0, 0.0])
    qx, qy, qz, qw = node.get("rotation", [0.0, 0.0, 0.0, 1.0])
    sx, sy, sz = node.get("scale", [1.0, 1.0, 1.0])
    xx, yy, zz = qx * qx, qy * qy, qz * qz
    xy, xz, yz = qx * qy, qx * qz, qy * qz
    wx, wy, wz = qw * qx, qw * qy, qw * qz
    return [
        [(1.0 - 2.0 * (yy + zz)) * sx, (2.0 * (xy - wz)) * sy, (2.0 * (xz + wy)) * sz, tx],
        [(2.0 * (xy + wz)) * sx, (1.0 - 2.0 * (xx + zz)) * sy, (2.0 * (yz - wx)) * sz, ty],
        [(2.0 * (xz - wy)) * sx, (2.0 * (yz + wx)) * sy, (1.0 - 2.0 * (xx + yy)) * sz, tz],
        [0.0, 0.0, 0.0, 1.0],
    ]


def _run_inline_blender(
    code: str,
    e2e_root: Path,
    blender_exe: Path,
    skip_blender: bool,
    ignore_qa_lock: bool,
    lock_timeout_s: float,
    extra_args: List[str] | None = None,
    timeout_s: int = 300,
) -> Dict[str, Any]:
    if skip_blender:
        pytest.skip("Skipped Blender probe (--skip-blender)")
    with tempfile.TemporaryDirectory(prefix="mch_t5_") as td:
        td_p = Path(td)
        scr = td_p / "probe_t5.py"
        out_json = td_p / "out.json"
        scr.write_text(code, encoding="utf-8")
        args = [str(e2e_root), str(out_json)] + (extra_args or [])
        proc = run_blender_python_script(
            blender_exe=blender_exe,
            script_path=scr,
            extra_args=args,
            root_dir=e2e_root,
            ignore_qa_lock=ignore_qa_lock,
            lock_timeout_s=lock_timeout_s,
            timeout_s=timeout_s,
        )
        assert proc.returncode == 0, (
            f"Blender Tier 5 probe failed (RC={proc.returncode}):\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
        assert out_json.is_file(), f"Missing probe output JSON:\n{proc.stdout}\n{proc.stderr}"
        return json.loads(out_json.read_text(encoding="utf-8"))


# ==============================================================================
# 1. Deep GLB Binary, Geometry, Attributes, Extensions & Y-up Bounds (All 40)
# ==============================================================================


@pytest.mark.wave(6)
def test_t5_glb_deep_binary_normals_uvs_and_extensions_all_40(e2e_root: Path) -> None:
    glb_dir = e2e_root / "web_simulador" / "models" / "starbase" / "machinery"
    dossier_dir = e2e_root / "data" / "dossiers" / "machinery"

    for spec_meta in ASSETS:
        glb_path = glb_dir / f"{spec_meta.asset_id}.glb"
        assert glb_path.is_file(), f"Missing GLB: {glb_path}"
        raw = glb_path.read_bytes()
        assert len(raw) >= 28, f"Truncated GLB: {glb_path}"

        magic, version, total_len = struct.unpack_from("<III", raw, 0)
        assert magic == 0x46546C67, f"{spec_meta.asset_id}: bad GLB magic"
        assert version == 2, f"{spec_meta.asset_id}: unexpected glTF version {version}"
        assert total_len == len(raw), f"{spec_meta.asset_id}: GLB header total_len {total_len} != file size {len(raw)}"

        json_len, json_type = struct.unpack_from("<II", raw, 12)
        assert json_type == 0x4E4F534A, f"{spec_meta.asset_id}: first chunk is not JSON"
        json_end = 20 + json_len
        assert json_end + 8 <= len(raw), f"{spec_meta.asset_id}: missing BIN chunk"
        gltf = json.loads(raw[20:json_end].decode("utf-8"))

        bin_len, bin_type = struct.unpack_from("<II", raw, json_end)
        assert bin_type == 0x004E4942, f"{spec_meta.asset_id}: second chunk is not BIN"
        bin_start = json_end + 8
        assert bin_start + bin_len <= len(raw), f"{spec_meta.asset_id}: BIN chunk exceeds file size"
        bin_blob = raw[bin_start : bin_start + bin_len]

        materials = gltf.get("materials", [])
        assert materials, f"{spec_meta.asset_id}: GLB has empty materials"
        for m_idx, mat in enumerate(materials):
            mname = str(mat.get("name", f"mat_{m_idx}"))
            assert not _DUP_RE.match(mname), f"{spec_meta.asset_id}: .001 material in GLB: {mname}"
            pbr = mat.get("pbrMetallicRoughness", {})
            met = float(pbr.get("metallicFactor", 1.0))
            rough = float(pbr.get("roughnessFactor", 1.0))
            assert met <= 0.50 + 1e-5, f"{spec_meta.asset_id}: {mname} metallic={met} > 0.50"
            assert rough >= 0.35 - 1e-5, f"{spec_meta.asset_id}: {mname} roughness={rough} < 0.35"
            exts = mat.get("extensions", {}) or {}
            assert "KHR_materials_transmission" not in exts, f"{spec_meta.asset_id}: transmission present on {mname}"
            cc = exts.get("KHR_materials_clearcoat")
            if isinstance(cc, dict):
                assert float(cc.get("clearcoatFactor", 0.0)) <= 1e-5, f"{spec_meta.asset_id}: clearcoat > 0 on {mname}"
            aniso = exts.get("KHR_materials_anisotropy")
            if isinstance(aniso, dict):
                assert float(aniso.get("anisotropyStrength", 0.0)) <= 1e-5, f"{spec_meta.asset_id}: anisotropy > 0 on {mname}"

        meshes = gltf.get("meshes", [])
        accessors = gltf.get("accessors", [])
        buffer_views = gltf.get("bufferViews", [])
        assert meshes, f"{spec_meta.asset_id}: GLB has 0 meshes"

        tris = 0
        for mesh in meshes:
            for prim in mesh.get("primitives", []):
                mat_idx = prim.get("material")
                assert (
                    isinstance(mat_idx, int)
                    and not isinstance(mat_idx, bool)
                    and 0 <= mat_idx < len(materials)
                ), f"{spec_meta.asset_id}: primitive invalid/missing material {mat_idx!r} (len={len(materials)})"

                attrs = prim.get("attributes", {})
                assert "POSITION" in attrs, f"{spec_meta.asset_id}: primitive missing POSITION"
                assert "NORMAL" in attrs, f"{spec_meta.asset_id}: primitive missing NORMAL"
                assert "TEXCOORD_0" in attrs, f"{spec_meta.asset_id}: primitive missing TEXCOORD_0"

                pos_acc = accessors[attrs["POSITION"]]
                pos_bv = buffer_views[pos_acc["bufferView"]]
                pos_off = int(pos_bv.get("byteOffset", 0)) + int(pos_acc.get("byteOffset", 0))
                pos_stride = int(pos_bv.get("byteStride") or 12)
                v_count = int(pos_acc["count"])
                assert v_count > 0
                for vi in range(v_count):
                    vx, vy, vz = struct.unpack_from("<3f", bin_blob, pos_off + vi * pos_stride)
                    assert math.isfinite(vx) and math.isfinite(vy) and math.isfinite(vz), (
                        f"{spec_meta.asset_id}: NaN/Inf vertex at index {vi}"
                    )

                nrm_acc = accessors[attrs["NORMAL"]]
                nrm_bv = buffer_views[nrm_acc["bufferView"]]
                nrm_off = int(nrm_bv.get("byteOffset", 0)) + int(nrm_acc.get("byteOffset", 0))
                nrm_stride = int(nrm_bv.get("byteStride") or 12)
                nrm_count = int(nrm_acc["count"])
                assert nrm_count == v_count, f"{spec_meta.asset_id}: NORMAL count {nrm_count} != {v_count}"
                for vi in range(nrm_count):
                    nx, ny, nz = struct.unpack_from("<3f", bin_blob, nrm_off + vi * nrm_stride)
                    assert math.isfinite(nx) and math.isfinite(ny) and math.isfinite(nz), (
                        f"{spec_meta.asset_id}: NaN/Inf NORMAL at index {vi}"
                    )

                uv_acc = accessors[attrs["TEXCOORD_0"]]
                uv_bv = buffer_views[uv_acc["bufferView"]]
                uv_off = int(uv_bv.get("byteOffset", 0)) + int(uv_acc.get("byteOffset", 0))
                uv_ct = int(uv_acc.get("componentType", 5126))
                uv_count = int(uv_acc["count"])
                assert uv_count == v_count, f"{spec_meta.asset_id}: TEXCOORD_0 count {uv_count} != {v_count}"
                if uv_ct == 5126:
                    uv_stride = int(uv_bv.get("byteStride") or 8)
                    for vi in range(uv_count):
                        uu, vv = struct.unpack_from("<2f", bin_blob, uv_off + vi * uv_stride)
                        assert math.isfinite(uu) and math.isfinite(vv), (
                            f"{spec_meta.asset_id}: NaN/Inf TEXCOORD_0 at index {vi}"
                        )

                idx_i = prim.get("indices")
                if idx_i is not None:
                    idx_acc = accessors[idx_i]
                    idx_bv = buffer_views[idx_acc["bufferView"]]
                    idx_off = int(idx_bv.get("byteOffset", 0)) + int(idx_acc.get("byteOffset", 0))
                    ct = int(idx_acc["componentType"])
                    fmt, step = {5121: ("<B", 1), 5123: ("<H", 2), 5125: ("<I", 4)}[ct]
                    idx_cnt = int(idx_acc["count"])
                    tris += idx_cnt // 3
                    for k in range(idx_cnt):
                        (ind,) = struct.unpack_from(fmt, bin_blob, idx_off + k * step)
                        assert 0 <= ind < v_count, (
                            f"{spec_meta.asset_id}: out-of-bounds index {ind} >= {v_count}"
                        )
                else:
                    tris += v_count // 3

        assert tris < 60000, f"{spec_meta.asset_id}: GLB tris {tris} >= 60000"

        # Node-accumulated Y-up bounding box
        nodes = gltf.get("nodes", [])
        scenes = gltf.get("scenes", [])
        def_scene = gltf.get("scene", 0)
        roots = scenes[def_scene].get("nodes", []) if scenes and def_scene < len(scenes) else list(range(len(nodes)))
        mn = [float("inf")] * 3
        mx = [float("-inf")] * 3

        def _visit(ni: int, pm: List[List[float]], trail: Set[int]) -> None:
            assert ni not in trail, f"{spec_meta.asset_id}: cyclic glTF node graph at {ni}"
            ntrail = trail | {ni}
            nd = nodes[ni]
            cm = _mat4_mul(pm, _node_mat(nd))
            mi = nd.get("mesh")
            if mi is not None:
                for prim in meshes[mi].get("primitives", []):
                    pa = accessors[prim["attributes"]["POSITION"]]
                    amn, amx = pa["min"], pa["max"]
                    for cx in (amn[0], amx[0]):
                        for cy in (amn[1], amx[1]):
                            for cz in (amn[2], amx[2]):
                                px, py, pz = _mat4_pt(cm, (cx, cy, cz))
                                mn[0], mx[0] = min(mn[0], px), max(mx[0], px)
                                mn[1], mx[1] = min(mn[1], py), max(mx[1], py)
                                mn[2], mx[2] = min(mn[2], pz), max(mx[2], pz)
            for ch in nd.get("children", []):
                _visit(ch, cm, ntrail)

        for r in roots:
            _visit(r, _mat4_identity(), set())

        assert -0.05 <= mn[1] <= 0.05, f"{spec_meta.asset_id}: GLB min_y={mn[1]:.4f} outside [-0.05, +0.05]"
        spec_d = json.loads((dossier_dir / spec_meta.asset_id / "spec_3d.json").read_text(encoding="utf-8"))
        sb = spec_d["bounding_box_m"]
        act = (mx[0] - mn[0], mx[1] - mn[1], mx[2] - mn[2])
        exp = (float(sb["width_x"]), float(sb["height_z"]), float(sb["depth_y"]))
        for ax_label, a_val, e_val in zip(("X", "Y_up", "Z_depth"), act, exp):
            err_pct = 100.0 * abs(a_val - e_val) / e_val
            assert err_pct <= 3.05, (
                f"{spec_meta.asset_id}: GLB {ax_label} {a_val:.4f}m vs spec {e_val:.4f}m ({err_pct:.2f}% > 3.05%)"
            )


# ==============================================================================
# 2. Deep .blend Scales, Datablocks, Mesh Hygiene & Color Management (All 40)
# ==============================================================================


@pytest.mark.wave(6)
@pytest.mark.blender
def test_t5_blend_deep_scales_datablocks_and_zero_degenerate_faces_all_40(
    e2e_root: Path,
    blender_exe: Path,
    skip_blender: bool,
    ignore_qa_lock: bool,
    lock_timeout_s: float,
) -> None:
    code = r'''
import sys
sys.dont_write_bytecode = True
import json, re
from pathlib import Path
import bmesh, bpy

root = Path(sys.argv[sys.argv.index("--") + 1])
out_json = Path(sys.argv[sys.argv.index("--") + 2])
dup_re = re.compile(r"^.+\.\d{3}$")

cat = json.loads((root / "data" / "catalog" / "machinery_b23_s43_catalog.json").read_text(encoding="utf-8"))
entries = cat.get("assets", cat.get("elements", []))
failures = {}

for entry in entries:
    aid = entry["asset_id"]
    bp = root / entry["blend_path"]
    errs = []
    if not bp.is_file():
        failures[aid] = [f"Missing blend: {bp}"]
        continue

    bpy.ops.wm.open_mainfile(filepath=str(bp))
    sc = bpy.context.scene
    if sc.unit_settings.system != "METRIC" or abs(sc.unit_settings.scale_length - 1.0) > 1e-4:
        errs.append(f"bad_units:{sc.unit_settings.system}:{sc.unit_settings.scale_length}")
    if sc.view_settings.view_transform != "AgX" or sc.view_settings.look != "AgX - Medium High Contrast":
        errs.append(f"bad_agx:{sc.view_settings.view_transform}/{sc.view_settings.look}")

    col = bpy.data.collections.get(f"ASSET_{aid}")
    if col is None:
        errs.append(f"missing_col:ASSET_{aid}")
        col_objs = set()
    else:
        col_objs = set(col.all_objects)

    root_obj = bpy.data.objects.get(f"{aid}_Root")
    if root_obj is None:
        errs.append(f"missing_root:{aid}_Root")
    else:
        if root_obj.location.length > 1e-4:
            errs.append(f"root_loc:{tuple(root_obj.location)}")
        if any(abs(a) > 1e-4 for a in root_obj.rotation_euler):
            errs.append(f"root_rot:{tuple(root_obj.rotation_euler)}")
        if any(abs(s - 1.0) > 1e-4 for s in root_obj.scale):
            errs.append(f"root_scale:{tuple(root_obj.scale)}")

    for o in bpy.data.objects:
        if col is not None and o not in col_objs:
            errs.append(f"outside_col:{o.name}")
        if any(s < 0.0 or abs(s - 1.0) > 1e-3 for s in o.scale):
            errs.append(f"bad_scale:{o.name}:{tuple(o.scale)}")
        if o.type == "MESH":
            if o.hide_viewport or o.hide_render:
                errs.append(f"hidden_mesh:{o.name}")
            if not o.material_slots or any(sl.material is None for sl in o.material_slots):
                errs.append(f"empty_mat_slot:{o.name}")
            if o.data is not None:
                bm = bmesh.new()
                try:
                    bm.from_mesh(o.data)
                    zero_faces = sum(1 for f in bm.faces if f.calc_area() <= 1e-12)
                    loose_v = sum(1 for v in bm.verts if len(v.link_edges) == 0)
                    loose_e = sum(1 for e in bm.edges if len(e.link_faces) == 0)
                    nm_gt2 = sum(1 for e in bm.edges if len(e.link_faces) > 2)
                    if zero_faces or loose_v or loose_e or nm_gt2:
                        errs.append(
                            f"mesh_degen:{o.name}:zf={zero_faces},lv={loose_v},le={loose_e},nm={nm_gt2}"
                        )
                finally:
                    bm.free()

    for label, coll_data in (("mat", bpy.data.materials), ("img", bpy.data.images), ("ng", bpy.data.node_groups)):
        dups = [d.name for d in coll_data if dup_re.match(d.name)]
        if dups:
            errs.append(f"dup_{label}:{dups[:5]}")

    if errs:
        failures[aid] = errs

out_json.write_text(json.dumps({"checked": len(entries), "failures": failures}, indent=2), encoding="utf-8")
'''
    res = _run_inline_blender(
        code, e2e_root, blender_exe, skip_blender, ignore_qa_lock, lock_timeout_s, timeout_s=300
    )
    assert res["checked"] == len(ASSETS)
    assert not res["failures"], f"Deep .blend audit failures: {json.dumps(res['failures'], indent=2)}"


# ==============================================================================
# 3. Live Rig Articulation Moves Mesh Geometry Across All 40 .blend Files
# ==============================================================================


@pytest.mark.wave(6)
@pytest.mark.blender
def test_t5_rig_live_articulation_moves_geometry_all_40(
    e2e_root: Path,
    blender_exe: Path,
    skip_blender: bool,
    ignore_qa_lock: bool,
    lock_timeout_s: float,
) -> None:
    code = r'''
import sys
sys.dont_write_bytecode = True
import json
from pathlib import Path
import bpy

root = Path(sys.argv[sys.argv.index("--") + 1])
out_json = Path(sys.argv[sys.argv.index("--") + 2])
cat = json.loads((root / "data" / "catalog" / "machinery_b23_s43_catalog.json").read_text(encoding="utf-8"))
entries = cat.get("assets", cat.get("elements", []))


def _snapshot_verts(mesh_objs, deps):
    pts = []
    for o in mesh_objs:
        ev = o.evaluated_get(deps)
        me = ev.to_mesh()
        try:
            mw = ev.matrix_world
            pts.extend(mw @ v.co for v in me.vertices)
        finally:
            ev.to_mesh_clear()
    return pts


def _max_disp(pts0, mesh_objs, deps):
    pts1 = _snapshot_verts(mesh_objs, deps)
    if len(pts1) != len(pts0):
        return 0.0
    mx = 0.0
    for a, b in zip(pts0, pts1):
        d = (b - a).length
        if d > mx:
            mx = d
    return mx


failures = {}
checked_nodes = 0

for entry in entries:
    aid = entry["asset_id"]
    bp = root / entry["blend_path"]
    sp_path = root / "data" / "dossiers" / "machinery" / aid / "spec_3d.json"
    spec = json.loads(sp_path.read_text(encoding="utf-8"))
    bpy.ops.wm.open_mainfile(filepath=str(bp))
    sc = bpy.context.scene
    sc.frame_set(1)
    bpy.context.view_layer.update()

    col = bpy.data.collections.get(f"ASSET_{aid}")
    mesh_objs = [o for o in (col.all_objects if col else sc.objects) if o.type == "MESH" and not o.hide_render]
    deps0 = bpy.context.evaluated_depsgraph_get()
    pts0 = _snapshot_verts(mesh_objs, deps0)

    rig_type = spec.get("rig_type", "Static")
    arm_obj = bpy.data.objects.get(spec.get("armature_name") or "") if rig_type == "Armature" else None
    node_errs = []

    for node in spec.get("articulated_nodes", []):
        nname = node.get("bone_name") or node.get("node_name") if isinstance(node, dict) else str(node)
        if not nname:
            continue
        if nname == "J6_Flange":
            continue
        if aid == "MCH_09_eoats_welding_kit" and nname.startswith("MCH_09"):
            target = bpy.data.objects.get(f"{nname}_Root") or bpy.data.objects.get(nname)
        elif rig_type == "Armature" and arm_obj is not None and nname in arm_obj.pose.bones:
            target = arm_obj.pose.bones[nname]
        else:
            target = bpy.data.objects.get(nname)

        if target is None:
            node_errs.append(f"missing_node:{nname}")
            continue

        checked_nodes += 1
        orig_loc = target.location.copy()
        orig_rot = target.rotation_euler.copy()
        orig_mode = target.rotation_mode
        if orig_mode == "QUATERNION":
            target.rotation_mode = "XYZ"

        best_disp = 0.0
        # Perturb rotation along X/Y/Z in + and - directions, plus translation
        tests = []
        for ax in range(3):
            for delta in (0.35, -0.35):
                r = orig_rot.copy()
                r[ax] += delta
                tests.append((orig_loc, r))
            for delta in (0.25, -0.25):
                l = orig_loc.copy()
                l[ax] += delta
                tests.append((l, orig_rot))

        for l_try, r_try in tests:
            target.location = l_try
            target.rotation_euler = r_try
            bpy.context.view_layer.update()
            deps = bpy.context.evaluated_depsgraph_get()
            d = _max_disp(pts0, mesh_objs, deps)
            if d > best_disp:
                best_disp = d
            if best_disp > 1e-3:
                break

        target.location = orig_loc
        target.rotation_euler = orig_rot
        target.rotation_mode = orig_mode
        bpy.context.view_layer.update()

        if best_disp <= 1e-3:
            node_errs.append(f"zero_disp:{nname}:max={best_disp:.6f}")

    if node_errs:
        failures[aid] = node_errs

out_json.write_text(
    json.dumps({"checked_assets": len(entries), "checked_nodes": checked_nodes, "failures": failures}, indent=2),
    encoding="utf-8",
)
'''
    res = _run_inline_blender(
        code, e2e_root, blender_exe, skip_blender, ignore_qa_lock, lock_timeout_s, timeout_s=300
    )
    assert res["checked_assets"] == len(ASSETS)
    assert res["checked_nodes"] >= len(ASSETS)
    assert not res["failures"], f"Rig articulation failed to move geometry: {json.dumps(res['failures'], indent=2)}"


# ==============================================================================
# 4. MCH_08 <-> MCH_09 J6 Kinematics & Loader Adversarial Edge Cases
# ==============================================================================


@pytest.mark.wave(1)
@pytest.mark.blender
def test_t5_mch08_eoat_j6_kinematics_and_loader_adversarial(
    e2e_root: Path,
    blender_exe: Path,
    skip_blender: bool,
    ignore_qa_lock: bool,
    lock_timeout_s: float,
) -> None:
    code = r'''
import sys
sys.dont_write_bytecode = True
import json, math, re, warnings
from pathlib import Path
import bpy
from mathutils import Vector

root = Path(sys.argv[sys.argv.index("--") + 1])
out_json = Path(sys.argv[sys.argv.index("--") + 2])
scripts = root / "Blender" / "starbase" / "scripts"
sys.path.insert(0, str(scripts))
sys.path.insert(0, str(scripts / "machinery_library"))
import machinery_loader as loader

dup_re = re.compile(r"^.+\.\d{3}$")

# 1. Pose J5_Wrist and J6_Flange on all 4 MCH_09a..d EOATs -> verify EOAT mesh follows
kin_report = {}
for sub in ("MCH_09a_stringer_laser", "MCH_09b_dome_tig_laser", "MCH_09c_tps_stud_welder", "MCH_09d_tps_vacuum_gripper"):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    r_root, arm = loader.load_machinery_asset("MCH_08_robot_6axis_base", eoat=sub, instance_mode="APPEND_DEDUP")
    bpy.context.view_layer.update()
    eroot = bpy.data.objects.get(f"{sub}_Root") or bpy.data.objects.get(sub)
    emesh = next(o for o in bpy.data.objects if o.type == "MESH" and sub in o.name)
    pos0 = eroot.matrix_world.translation.copy()
    mpos0 = (emesh.matrix_world @ Vector(emesh.bound_box[6])).copy()

    pb5 = arm.pose.bones["J5_Wrist"]
    pb6 = arm.pose.bones["J6_Flange"]
    pb5.rotation_mode = "XYZ"
    pb6.rotation_mode = "XYZ"
    pb5.rotation_euler.z = math.radians(45.0)
    pb6.rotation_euler.y = math.radians(90.0)
    bpy.context.view_layer.update()

    pos1 = eroot.matrix_world.translation.copy()
    mpos1 = (emesh.matrix_world @ Vector(emesh.bound_box[6])).copy()
    j6_pos = arm.matrix_world @ pb6.head
    sock = bpy.data.objects.get("J6_Flange_Socket") or bpy.data.objects.get("J6_Flange")
    sock_dist = (pos1 - sock.matrix_world.translation).length if sock else (pos1 - j6_pos).length
    move_root = (pos1 - pos0).length
    move_mesh = (mpos1 - mpos0).length
    assert move_mesh > 0.05, f"{sub} mesh did not move with J5/J6 pose: {move_mesh}"
    assert sock_dist <= 0.005, f"{sub} detached from J6_Flange after pose: {sock_dist}"
    kin_report[sub] = {"move_root": round(move_root, 4), "move_mesh": round(move_mesh, 4), "sock_dist": round(sock_dist, 6)}

# 2. Double-load MCH_08 + MCH_09a/b with prefixes -> 0 .001 datablocks
bpy.ops.wm.read_factory_settings(use_empty=True)
r1, a1 = loader.load_machinery_asset("MCH_08_robot_6axis_base", location=(0, 0, 0), eoat="MCH_09a_stringer_laser", name_prefix="R1_")
r2, a2 = loader.load_machinery_asset("MCH_08_robot_6axis_base", location=(4, 0, 0), eoat="MCH_09b_dome_tig_laser", name_prefix="R2_")
assert r1.name.startswith("R1_") and r2.name.startswith("R2_")
assert a1.name.startswith("R1_") and a2.name.startswith("R2_")
for label, pool in (("materials", bpy.data.materials), ("images", bpy.data.images), ("node_groups", bpy.data.node_groups)):
    dups = [d.name for d in pool if dup_re.match(d.name)]
    assert not dups, f"Double-load leaked .001 {label}: {dups}"

# 3. COLLECTION_INSTANCE + eoat emits RuntimeWarning
bpy.ops.wm.read_factory_settings(use_empty=True)
with warnings.catch_warnings(record=True) as rec:
    warnings.simplefilter("always")
    inst, rig = loader.load_machinery_asset("MCH_08_robot_6axis_base", instance_mode="COLLECTION_INSTANCE", eoat="MCH_09a_stringer_laser")
    assert inst.instance_type == "COLLECTION" and rig is None
    assert any(issubclass(w.category, RuntimeWarning) for w in rec), "Expected RuntimeWarning on COLLECTION_INSTANCE with eoat"

# 4. Double MCH_35 name_prefix avoids <prefix>Rig_Liebherr_LR11350.001, single empty prefix preserves Rig_Liebherr_LR11350
bpy.ops.wm.read_factory_settings(use_empty=True)
loader.load_machinery_asset("MCH_35_liebherr_lr11000_hero", name_prefix="")
assert bpy.data.objects.get("Rig_Liebherr_LR11350") is not None

bpy.ops.wm.read_factory_settings(use_empty=True)
loader.load_machinery_asset("MCH_35_liebherr_lr11000_hero", location=(0, 0, 0), name_prefix="CR1_")
loader.load_machinery_asset("MCH_35_liebherr_lr11000_hero", location=(30, 0, 0), name_prefix="CR2_")
arm_names = sorted(o.name for o in bpy.data.objects if o.type == "ARMATURE")
assert not any(dup_re.match(n) for n in arm_names), f"MCH_35 double-load produced .001 armature: {arm_names}"
assert "Rig_Liebherr_LR11350" in arm_names and "CR2_Rig_Liebherr_LR11350" in arm_names, arm_names

# 5. Negative loader tests (invalid asset_id, instance_mode, unknown MCH_09* EOAT, EOAT on non-robot 0-orphan rollback)
bpy.ops.wm.read_factory_settings(use_empty=True)
try:
    loader.load_machinery_asset("MCH_99_nonexistent_asset")
    raise AssertionError("Expected FileNotFoundError for unknown asset_id")
except FileNotFoundError:
    pass

try:
    loader.load_machinery_asset("MCH_08_robot_6axis_base", instance_mode="BAD_MODE")
    raise AssertionError("Expected ValueError for invalid instance_mode")
except ValueError:
    pass

bpy.ops.wm.read_factory_settings(use_empty=True)
try:
    loader.load_machinery_asset("MCH_08_robot_6axis_base", eoat="MCH_09z_bad")
    raise AssertionError("Expected ValueError for unknown MCH_09z_bad EOAT")
except ValueError:
    pass
leftover_mch = [o.name for o in bpy.data.objects if "MCH_08" in o.name or "MCH_09" in o.name]
assert not leftover_mch, f"Orphan MCH_08/MCH_09 objects after invalid EOAT: {leftover_mch}"

bpy.ops.wm.read_factory_settings(use_empty=True)
pre_objs = set(o.name for o in bpy.data.objects)
try:
    loader.load_machinery_asset("MCH_01_coil_304l_hero", eoat="MCH_09a_stringer_laser")
    raise AssertionError("Expected RuntimeError when attaching EOAT to non-robot MCH_01")
except RuntimeError:
    pass
leaked_eoat = [o.name for o in bpy.data.objects if "MCH_09" in o.name]
assert not leaked_eoat, f"Orphan EOAT objects left on non-robot failure: {leaked_eoat}"

out_json.write_text(json.dumps({"kinematics": kin_report, "mch35_arms": arm_names}, indent=2), encoding="utf-8")
'''
    res = _run_inline_blender(
        code, e2e_root, blender_exe, skip_blender, ignore_qa_lock, lock_timeout_s, timeout_s=180
    )
    assert len(res["kinematics"]) == 4


# ==============================================================================
# 5. PBR Kit HMI Case-Insensitivity & WebGL Clamp Idempotency
# ==============================================================================


@pytest.mark.wave(0)
@pytest.mark.blender
def test_t5_pbr_kit_hmi_case_insensitivity_and_webgl_clamp(
    e2e_root: Path,
    blender_exe: Path,
    skip_blender: bool,
    ignore_qa_lock: bool,
    lock_timeout_s: float,
) -> None:
    code = r'''
import sys
sys.dont_write_bytecode = True
import json
from pathlib import Path
import bpy

root = Path(sys.argv[sys.argv.index("--") + 1])
out_json = Path(sys.argv[sys.argv.index("--") + 2])
scripts = root / "Blender" / "starbase" / "scripts"
sys.path.insert(0, str(scripts))
sys.path.insert(0, str(scripts / "machinery_library"))
import machinery_pbr_kit as pbr

bpy.ops.wm.read_factory_settings(use_empty=True)
hmi = pbr.make_emissive_hmi_mat("Test_HMI_Upper", variant="HMI", emit_hex="#FF0000", emit_strength=4.2, profile="CINEMA")
assert hmi.get("mch_base_hex") == "#FF0000", f"HMI uppercase variant failed: {hmi.get('mch_base_hex')}"
hmi_bsdf = pbr.get_principled_bsdf(hmi)
assert abs(float(hmi_bsdf.inputs["Emission Strength"].default_value) - 4.2) <= 1e-4

mats = pbr.build_machinery_materials("CINEMA")
assert len(mats) >= 30

# Custom material without mch_base_hex + Coat/Aniso/Transmission + procedural link
custom = bpy.data.materials.new("Custom_Adversarial_Mat")
custom.use_nodes = True
nt = custom.node_tree
bsdf = pbr.get_principled_bsdf(custom)
noise = nt.nodes.new("ShaderNodeTexNoise")
nt.links.new(noise.outputs["Fac"], bsdf.inputs["Roughness"])
bsdf.inputs["Metallic"].default_value = 0.96
bsdf.inputs["Roughness"].default_value = 0.12
bsdf.inputs["Coat Weight"].default_value = 0.85
bsdf.inputs["Anisotropic"].default_value = 0.70
if "Transmission Weight" in bsdf.inputs:
    val_trans = nt.nodes.new("ShaderNodeValue")
    val_trans.outputs[0].default_value = 0.85
    bsdf.inputs["Transmission Weight"].default_value = 0.0
    nt.links.new(val_trans.outputs[0], bsdf.inputs["Transmission Weight"])

pbr.clamp_materials_for_webgl()
snap1 = {}
for m in bpy.data.materials:
    b = pbr.get_principled_bsdf(m)
    met = float(b.inputs["Metallic"].default_value)
    rgh = float(b.inputs["Roughness"].default_value)
    coat = float(b.inputs["Coat Weight"].default_value)
    aniso = float(b.inputs["Anisotropic"].default_value)
    trans = float(b.inputs["Transmission Weight"].default_value) if "Transmission Weight" in b.inputs else 0.0
    assert met <= 0.50 + 1e-5, f"{m.name} metallic={met}"
    assert rgh >= 0.35 - 1e-5, f"{m.name} roughness={rgh}"
    assert coat <= 1e-5, f"{m.name} coat={coat}"
    assert aniso <= 1e-5, f"{m.name} aniso={aniso}"
    assert trans <= 1e-5, f"{m.name} trans={trans}"
    assert not b.inputs["Roughness"].is_linked, f"{m.name} Roughness still linked"
    if "Transmission Weight" in b.inputs:
        assert not b.inputs["Transmission Weight"].is_linked, f"{m.name} Transmission Weight still linked"
    snap1[m.name] = (round(met, 5), round(rgh, 5), round(coat, 5), round(aniso, 5), round(trans, 5), len(m.node_tree.links))

# Idempotency on second pass
pbr.clamp_materials_for_webgl()
for m in bpy.data.materials:
    b = pbr.get_principled_bsdf(m)
    cur = (
        round(float(b.inputs["Metallic"].default_value), 5),
        round(float(b.inputs["Roughness"].default_value), 5),
        round(float(b.inputs["Coat Weight"].default_value), 5),
        round(float(b.inputs["Anisotropic"].default_value), 5),
        round(float(b.inputs["Transmission Weight"].default_value) if "Transmission Weight" in b.inputs else 0.0, 5),
        len(m.node_tree.links),
    )
    assert cur == snap1[m.name], f"Non-idempotent clamp on {m.name}: {cur} != {snap1[m.name]}"

out_json.write_text(json.dumps({"clamped_mats": len(snap1)}, indent=2), encoding="utf-8")
'''
    res = _run_inline_blender(
        code, e2e_root, blender_exe, skip_blender, ignore_qa_lock, lock_timeout_s, timeout_s=120
    )
    assert res["clamped_mats"] >= 32


# ==============================================================================
# 6. Geo Utils Adversarial BMesh Stress & Collapsed UV Recovery
# ==============================================================================


@pytest.mark.wave(0)
@pytest.mark.blender
def test_t5_geo_utils_adversarial_bmesh_and_degenerate_uv_recovery(
    e2e_root: Path,
    blender_exe: Path,
    skip_blender: bool,
    ignore_qa_lock: bool,
    lock_timeout_s: float,
) -> None:
    code = r'''
import sys
sys.dont_write_bytecode = True
import json
from pathlib import Path
import bmesh, bpy

root = Path(sys.argv[sys.argv.index("--") + 1])
out_json = Path(sys.argv[sys.argv.index("--") + 2])
scripts = root / "Blender" / "starbase" / "scripts"
sys.path.insert(0, str(scripts))
sys.path.insert(0, str(scripts / "machinery_library"))
import machinery_geo_utils as geo
import machinery_pbr_kit as pbr
import audit_machinery_asset as aud

geo.setup_metric_scene(clear_scene=True)
col, root_o = geo.create_asset_hierarchy("T5_GEO_STRESS", clear_existing=False)
mat = pbr.make_steel_304l_mat("T5_Geo_Mat", profile="CINEMA")

bm = bmesh.new()
# Zero-length cylinder returns [] without crashing
assert geo.add_cylinder_between(bm, (0, 0, 0), (0, 0, 0), r0=0.05) == []
# Oversized bevel box
geo.add_beveled_box(bm, (0.0, 0.0, 0.25), (0.3, 0.3, 0.5), bevel_width=0.5, mat_idx=0)
# All 6 structural profiles
for idx, prof in enumerate(("I", "H", "C", "U", "L", "RHS")):
    x = 1.0 + idx * 0.5
    geo.add_structural_beam(bm, (x, 0.0, 0.0), (x, 0.0, 2.0), profile=prof, height=0.2, width=0.14, bevel_width=0.002, mat_idx=0)
# Vertical + S-curve catenary hose and vertical drag chain
geo.add_catenary_hose(bm, (4.5, 0.0, 0.2), (4.5, 0.5, 1.8), sag=0.15, tangent0=(0, 0, 1), tangent1=(0, 0, -1))
geo.add_drag_chain(bm, [(5.2, 0.0, 0.2), (5.2, 0.0, 1.2), (5.6, 0.0, 1.8)], width=0.10, height=0.05)
# Closed guardrail, tight-bore gear, short ladder, wheel/tire
geo.add_guardrail(bm, [(6.0, -0.5, 0.0), (7.0, -0.5, 0.0), (7.0, 0.5, 0.0), (6.0, 0.5, 0.0)], closed_loop=True)
geo.add_gear_or_sprocket(bm, (8.0, 0.0, 0.5), bore_radius=0.18, hub_radius=0.22, pitch_radius=0.35, teeth=18)
geo.add_caged_ladder(bm, (9.0, 0.0, 0.0), height=1.5)
geo.add_wheel_tire_assembly(bm, (10.0, 0.0, 0.45), outer_radius=0.45, width=0.25)

obj = geo.finish_bmesh_to_object("T5_Stress_Obj", bm, [mat], col, parent=root_o, uv_mode="BOX", sharp_angle_deg=35.0)
bm_chk = bmesh.new()
bm_chk.from_mesh(obj.data)
zero_faces = sum(1 for f in bm_chk.faces if f.calc_area() <= 1e-12)
bm_chk.free()
assert zero_faces == 0, f"Zero-area faces produced: {zero_faces}"
nc, inv = aud._check_mesh_normals_watertight(obj.data)
assert nc == 0 and inv == 0, f"Non-contig={nc}, inv={inv}"
pct = geo.ensure_mesh_uvs(obj, method="BOX")
assert pct >= 98.0, f"Stress mesh UV pct={pct}"

# Collapsed UV recovery test
uv_layer = obj.data.uv_layers[0].data
for i in range(len(uv_layer)):
    uv_layer[i].uv = (0.0, 0.0)
obj.data.update()
recovered_pct = geo.ensure_mesh_uvs(obj, method="BOX")
assert recovered_pct >= 98.0, f"Collapsed UV recovery failed: {recovered_pct}"

out_json.write_text(json.dumps({"stress_uv_pct": round(pct, 2), "recovered_uv_pct": round(recovered_pct, 2)}, indent=2), encoding="utf-8")
'''
    res = _run_inline_blender(
        code, e2e_root, blender_exe, skip_blender, ignore_qa_lock, lock_timeout_s, timeout_s=120
    )
    assert res["recovered_uv_pct"] >= 98.0


# ==============================================================================
# 7. Audit Script Rejects Adversarial .blend and .glb Defects
# ==============================================================================


@pytest.mark.wave(0)
@pytest.mark.blender
def test_t5_audit_rejects_adversarial_blend_and_glb_defects(
    e2e_root: Path,
    blender_exe: Path,
    skip_blender: bool,
    ignore_qa_lock: bool,
    lock_timeout_s: float,
) -> None:
    code = r'''
import sys
sys.dont_write_bytecode = True
import json, struct, tempfile
from pathlib import Path
import bmesh, bpy

root = Path(sys.argv[sys.argv.index("--") + 1])
out_json = Path(sys.argv[sys.argv.index("--") + 2])
scripts = root / "Blender" / "starbase" / "scripts"
sys.path.insert(0, str(scripts))
sys.path.insert(0, str(scripts / "machinery_library"))
import audit_machinery_asset as aud


def _setup_cube_scene(scale=(1.0, 1.0, 1.0), with_mat=True, open_inv_cyl=False, zero_uv_submesh=False,
                      zero_scale_submesh=False, zero_user_dup_mat=False):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 1.0
    col = bpy.data.collections.new("ASSET_MCH_T5")
    sc.collection.children.link(col)
    r = bpy.data.objects.new("MCH_T5_Root", None)
    col.objects.link(r)

    bm = bmesh.new()
    if open_inv_cyl:
        bmesh.ops.create_cone(bm, cap_ends=False, cap_tris=False, segments=16, radius1=0.5, radius2=0.5, depth=1.0)
        for v in bm.verts:
            v.co.z += 0.5
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    else:
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts:
            v.co.z += 0.5
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("MainM")
    bm.to_mesh(me); bm.free()
    uv = me.uv_layers.new(name="UVMap")
    for p in me.polygons:
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            uv.data[li].uv = (co.x + co.z, co.y + co.z)
    if with_mat:
        m = bpy.data.materials.new("MatOK")
        m.use_nodes = True
        me.materials.append(m)
    o = bpy.data.objects.new("MainO", me)
    o.scale = scale
    col.objects.link(o)

    if zero_uv_submesh:
        bm2 = bmesh.new()
        bmesh.ops.create_cube(bm2, size=0.1)
        for v in bm2.verts:
            v.co.z += 0.5
        me2 = bpy.data.meshes.new("BadSubM")
        bm2.to_mesh(me2); bm2.free()
        # No UV layer on small sub-mesh -> must be caught by per-mesh UV check
        if with_mat:
            me2.materials.append(me.materials[0])
        o2 = bpy.data.objects.new("BadSubO", me2)
        col.objects.link(o2)

    if zero_scale_submesh:
        bm3 = bmesh.new()
        bmesh.ops.create_cube(bm3, size=0.2)
        for v in bm3.verts:
            v.co.z += 0.5
        bmesh.ops.recalc_face_normals(bm3, faces=bm3.faces)
        me3 = bpy.data.meshes.new("ZeroScaleM")
        bm3.to_mesh(me3); bm3.free()
        uv3 = me3.uv_layers.new(name="UVMap")
        for p in me3.polygons:
            for li in p.loop_indices:
                co = me3.vertices[me3.loops[li].vertex_index].co
                uv3.data[li].uv = (co.x + co.z, co.y + co.z)
        if with_mat:
            me3.materials.append(me.materials[0])
        o3 = bpy.data.objects.new("ZeroScaleO", me3)
        o3.scale = (0.0, 1.0, 1.0)
        col.objects.link(o3)

    if zero_user_dup_mat:
        orphan = bpy.data.materials.new("MatOK.001")
        orphan.use_nodes = True


def _write_custom_glb(path: Path, *, min_y=0.0, with_norm=True, with_uv=True, mat_name="MatOK",
                      empty_mats=False, clearcoat=0.0, aniso=0.0, transmission=False,
                      cyclic=False, empty_nodes=False, omit_material=False, nan_pos=False,
                      oob_index=False, bad_total_len=False):
    pos = [(-0.5, min_y, -0.5), (0.5, min_y, -0.5), (0.5, min_y + 1.0, 0.5)]
    if nan_pos:
        pos[0] = (float("nan"), min_y, -0.5)
    nrm = [(0.0, 1.0, 0.0)] * 3
    uvs = [(0.0, 0.0), (1.0, 0.0), (0.5, 1.0)]
    idx = [0, 1, 99] if oob_index else [0, 1, 2]
    b_pos = b"".join(struct.pack("<3f", *p) for p in pos)
    b_nrm = b"".join(struct.pack("<3f", *n) for n in nrm)
    b_uv = b"".join(struct.pack("<2f", *u) for u in uvs)
    b_idx = b"".join(struct.pack("<I", i) for i in idx)
    blob = b_pos + b_nrm + b_uv + b_idx
    while len(blob) % 4 != 0:
        blob += b"\x00"

    attrs = {"POSITION": 0}
    if with_norm:
        attrs["NORMAL"] = 1
    if with_uv:
        attrs["TEXCOORD_0"] = 2

    mats = []
    if not empty_mats:
        m = {
            "name": mat_name,
            "pbrMetallicRoughness": {"metallicFactor": 0.4, "roughnessFactor": 0.45},
        }
        exts = {}
        if clearcoat > 0.0:
            exts["KHR_materials_clearcoat"] = {"clearcoatFactor": clearcoat}
        if aniso > 0.0:
            exts["KHR_materials_anisotropy"] = {"anisotropyStrength": aniso}
        if transmission:
            exts["KHR_materials_transmission"] = {"transmissionFactor": 0.6}
        if exts:
            m["extensions"] = exts
        mats.append(m)

    if empty_nodes:
        nodes = []
        scene_nodes = []
    elif cyclic:
        nodes = [{"name": "CycleRoot", "mesh": 0, "children": [0]}]
        scene_nodes = [0]
    else:
        nodes = [{"name": "Root", "mesh": 0}]
        scene_nodes = [0]

    prim_dict = {"attributes": attrs, "indices": 3}
    if mats and not omit_material:
        prim_dict["material"] = 0

    gltf = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": scene_nodes}],
        "nodes": nodes,
        "meshes": [{"primitives": [prim_dict]}],
        "materials": mats,
        "buffers": [{"byteLength": len(blob)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(b_pos)},
            {"buffer": 0, "byteOffset": len(b_pos), "byteLength": len(b_nrm)},
            {"buffer": 0, "byteOffset": len(b_pos) + len(b_nrm), "byteLength": len(b_uv)},
            {"buffer": 0, "byteOffset": len(b_pos) + len(b_nrm) + len(b_uv), "byteLength": len(b_idx)},
        ],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3", "min": [-0.5, min_y, -0.5], "max": [0.5, min_y + 1.0, 0.5]},
            {"bufferView": 1, "componentType": 5126, "count": 3, "type": "VEC3"},
            {"bufferView": 2, "componentType": 5126, "count": 3, "type": "VEC2"},
            {"bufferView": 3, "componentType": 5125, "count": 3, "type": "SCALAR"},
        ],
    }
    jb = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    while len(jb) % 4 != 0:
        jb += b" "
    tlen = 12 + 8 + len(jb) + 8 + len(blob)
    header_tlen = tlen + 16 if bad_total_len else tlen
    path.write_bytes(
        struct.pack("<III", 0x46546C67, 2, header_tlen)
        + struct.pack("<II", len(jb), 0x4E4F534A) + jb
        + struct.pack("<II", len(blob), 0x004E4942) + blob
    )


with tempfile.TemporaryDirectory() as td:
    td_p = Path(td)
    sp = td_p / "spec.json"
    sp.write_text(json.dumps({
        "asset_id": "MCH_T5",
        "collection_name": "ASSET_MCH_T5",
        "root_empty": "MCH_T5_Root",
        "bounding_box_m": {"width_x": 1.0, "depth_y": 1.0, "height_z": 1.0},
        "base_z_m": 0.0,
        "triangle_budget_perfil_b": [1, 1000],
        "rig_type": "Static",
        "articulated_nodes": [],
    }), encoding="utf-8")

    blend_cases = (
        ("neg_scale", {"scale": (-1.0, 1.0, 1.0)}),
        ("open_inv_cyl", {"open_inv_cyl": True}),
        ("zero_mats", {"with_mat": False}),
        ("zero_uv_submesh", {"zero_uv_submesh": True}),
        ("zero_scale_submesh", {"zero_scale_submesh": True}),
        ("zero_user_dup_mat", {"zero_user_dup_mat": True}),
    )
    for name, kw in blend_cases:
        _setup_cube_scene(**kw)
        rep = aud.audit_blend_against_spec(sp)
        assert rep["status"] == "FAIL", f"audit_blend_against_spec missed {name}: {rep}"

    glb_cases = (
        ("empty_mats", {"empty_mats": True}),
        ("floating_min_y", {"min_y": 5.0}),
        ("missing_normal", {"with_norm": False}),
        ("missing_uv", {"with_uv": False}),
        ("dup_mat_001", {"mat_name": "Steel.001"}),
        ("clearcoat", {"clearcoat": 0.9}),
        ("anisotropy", {"aniso": 0.5}),
        ("transmission", {"transmission": True}),
        ("cyclic_nodes", {"cyclic": True}),
        ("empty_nodes", {"empty_nodes": True}),
        ("omit_material", {"omit_material": True}),
        ("nan_pos", {"nan_pos": True}),
        ("oob_index", {"oob_index": True}),
        ("bad_total_len", {"bad_total_len": True}),
    )
    for name, kw in glb_cases:
        gp = td_p / f"{name}.glb"
        _write_custom_glb(gp, **kw)
        grep = aud.verify_glb(gp, max_tris=60000)
        assert grep["status"] == "FAIL", f"verify_glb missed {name}: {grep}"

out_json.write_text(json.dumps({"blend_cases": len(blend_cases), "glb_cases": len(glb_cases)}, indent=2), encoding="utf-8")
'''
    res = _run_inline_blender(
        code, e2e_root, blender_exe, skip_blender, ignore_qa_lock, lock_timeout_s, timeout_s=120
    )
    assert res["blend_cases"] == 6 and res["glb_cases"] == 14


# ==============================================================================
# 8. inspect_blends_bpy Off-Origin Small Closed Component Regression (Bug 1)
# ==============================================================================


@pytest.mark.wave(0)
@pytest.mark.blender
def test_t5_inspect_blends_off_origin_small_component_no_false_inverted(
    e2e_root: Path,
    blender_exe: Path,
    skip_blender: bool,
    ignore_qa_lock: bool,
    lock_timeout_s: float,
) -> None:
    code = r'''
import sys
sys.dont_write_bytecode = True
import json
from pathlib import Path
import bmesh, bpy

root = Path(sys.argv[sys.argv.index("--") + 1])
out_json = Path(sys.argv[sys.argv.index("--") + 2])
probes_dir = root / "Blender" / "starbase" / "scripts" / "machinery_library" / "tests_e2e" / "probes"
sys.path.insert(0, str(probes_dir))
import inspect_blends_bpy as ibp

bpy.ops.wm.read_factory_settings(use_empty=True)
bm = bmesh.new()
# ~5e-6 m^3 cube (side = 0.0171 m) placed at (16, 12, 15) — large enough to exceed 1e-6 threshold,
# small enough to suffer float32 cancellation if origin-anchoring is missing
bmesh.ops.create_cube(bm, size=0.0171)
for v in bm.verts:
    v.co.x += 16.0
    v.co.y += 12.0
    v.co.z += 15.0
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
me = bpy.data.meshes.new("SmallOffOrigin")
bm.to_mesh(me)
inv_out = ibp._closed_component_inverted_normals(me)
assert inv_out is False, "False-positive inverted normals on small off-origin outward mesh!"

bmesh.ops.reverse_faces(bm, faces=bm.faces)
bm.to_mesh(me)
bm.free()
inv_rev = ibp._closed_component_inverted_normals(me)
assert inv_rev is True, "Failed to detect reversed small off-origin closed mesh!"

out_json.write_text(json.dumps({"outward_inv": inv_out, "reversed_inv": inv_rev}), encoding="utf-8")
'''
    res = _run_inline_blender(
        code, e2e_root, blender_exe, skip_blender, ignore_qa_lock, lock_timeout_s, timeout_s=60
    )
    assert res["outward_inv"] is False and res["reversed_inv"] is True


# ==============================================================================
# 9. Build Scripts Determinism & Originality Across All 40 Scripts + Dossiers
# ==============================================================================


@pytest.mark.wave(6)
def test_t5_build_scripts_determinism_and_no_unseeded_randomness(e2e_root: Path) -> None:
    scripts_dir = e2e_root / "Blender" / "starbase" / "scripts" / "machinery_library"
    dossiers_dir = e2e_root / "data" / "dossiers" / "machinery"

    for spec in ASSETS:
        bscript = scripts_dir / f"build_{spec.asset_id}.py"
        assert bscript.is_file(), f"Missing build script: {bscript}"
        src = bscript.read_text(encoding="utf-8")
        ast.parse(src)
        assert not _UNSEEDED_RAND_RE.search(src), f"Unseeded randomness in {bscript.name}"
        assert not _URL_RE.search(src), f"External URL in {bscript.name}"
        assert not _EXTERNAL_IMP_RE.search(src), f"External importer/site ref in {bscript.name}"
        assert "--profile" in src and "CINEMA" in src and "WEBGL" in src, (
            f"{bscript.name} must support --profile CINEMA/WEBGL/BOTH"
        )

        rep_md = dossiers_dir / spec.asset_id / "research_report.md"
        assert rep_md.is_file(), f"Missing research_report.md: {rep_md}"
        rtxt = rep_md.read_text(encoding="utf-8")
        assert not _URL_RE.search(rtxt), f"External URL in {rep_md}"
        assert not _EXTERNAL_IMP_RE.search(rtxt), f"External creator/site ref in {rep_md}"


# ==============================================================================
# 10. register_machinery_manifest.py --dry-run Parity & Non-GPS Safety
# ==============================================================================


@pytest.mark.wave(6)
def test_t5_manifest_and_register_dry_run_parity(e2e_root: Path) -> None:
    reg_py = e2e_root / "Blender" / "starbase" / "scripts" / "machinery_library" / "register_machinery_manifest.py"
    assert reg_py.is_file(), f"Missing {reg_py}"
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [sys.executable, "-B", str(reg_py), "--dry-run"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        env=env,
    )
    assert proc.returncode == 0, f"register_machinery_manifest.py --dry-run failed:\n{proc.stdout}\n{proc.stderr}"
    summary = json.loads(proc.stdout)
    assert summary["dry_run"] is True
    assert summary["machinery_count"] == len(ASSETS)
    assert summary["slots_count"] >= 27

    mf = e2e_root / "web_simulador" / "data" / "starbase_manifest.json"
    data = json.loads(mf.read_text(encoding="utf-8"))
    for el in data.get("elements", []):
        eid = str(el.get("id") or el.get("asset_id") or "")
        assert not eid.startswith("MCH_") and el.get("category") != "machinery", (
            f"Machinery entry leaked into manifest.elements: {eid}"
        )
    machinery = data.get("machinery", [])
    assert len(machinery) == len(ASSETS)
    for item in machinery:
        assert item.get("lat") is None and item.get("lng") is None
        assert item.get("is_vehicle_or_part") is True
        assert item.get("category") == "machinery"
        assert (e2e_root / "web_simulador" / item["model_url"]).is_file()


# ==============================================================================
# 11. Master Scenes Deep Hero, Shader, UV & Legacy Blockout Absence (All 4)
# ==============================================================================


@pytest.mark.wave(6)
@pytest.mark.blender
def test_t5_master_scenes_deep_hero_shader_uv_and_no_legacy_blockouts(
    e2e_root: Path,
    blender_exe: Path,
    skip_blender: bool,
    ignore_qa_lock: bool,
    lock_timeout_s: float,
) -> None:
    code = r'''
import sys
sys.dont_write_bytecode = True
import json, re
from pathlib import Path
import bpy

root = Path(sys.argv[sys.argv.index("--") + 1])
out_json = Path(sys.argv[sys.argv.index("--") + 2])
scripts = root / "Blender" / "starbase" / "scripts"
probes_dir = scripts / "machinery_library" / "tests_e2e" / "probes"
sys.path.insert(0, str(scripts))
sys.path.insert(0, str(scripts / "machinery_library"))
sys.path.insert(0, str(probes_dir))
import inspect_blends_bpy as ibp
import machinery_pbr_kit as pbr

dup_re = re.compile(r"^.+\.\d{3}$")
starbase = root / "Blender" / "starbase"
scenes = {
    "Starfactory_Produccion_Video.blend": starbase / "video_production" / "Starfactory_Produccion_Video.blend",
    "megabay_1.blend": starbase / "megabay_1.blend",
    "megabay_2.blend": starbase / "megabay_2.blend",
    "starbase_rollout_gse_video.blend": starbase / "video_production" / "starbase_rollout_gse_video.blend",
}

report = {}
for key, spath in scenes.items():
    assert spath.is_file(), f"Missing master scene: {spath}"
    bpy.ops.wm.open_mainfile(filepath=str(spath))
    sc = bpy.context.scene
    sc.frame_set(1)
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()

    all_dups = [m.name for m in bpy.data.materials if dup_re.match(m.name)]
    assert not all_dups, f"{key}: .001 materials found (including 0-user): {all_dups}"

    vis_meshes = [o for o in sc.objects if o.type == "MESH" and not o.hide_render]
    neg_scales = [o.name for o in vis_meshes if any(s < 0.0 for s in o.scale) or float(o.matrix_world.determinant()) < -1e-9]
    assert not neg_scales, f"{key}: negative scale visible meshes: {neg_scales[:10]}"

    used_mats = set()
    for o in vis_meshes:
        for sl in o.material_slots:
            if sl.material is not None:
                used_mats.add(sl.material)
    broken = []
    for m in used_mats:
        broken.extend(pbr.validate_material_nodes(m))
    assert not broken, f"{key}: broken shader nodes: {broken[:10]}"

    arms = sorted(o.name for o in bpy.data.objects if o.type == "ARMATURE")
    if key == "Starfactory_Produccion_Video.blend":
        for cname in ("SF_MAQUINARIA_FABRICACION_VIDEO", "MB1_Interior", "MB2_Interior"):
            c = bpy.data.collections.get(cname)
            assert c is not None, f"Missing {cname}"
            cm = [o for o in c.all_objects if o.type == "MESH" and not o.hide_render]
            _, _, uv_pct, _, _ = ibp._eval_meshes_geometry(cm, deps)
            assert uv_pct >= 98.0, f"{key} {cname} uv_pct={uv_pct} < 98%"
        for rname, exp_loc in (("MB1_Root", (-186.0, 64.0, 0.0)), ("MB2_Root", (-142.0, 107.5, 0.0)), ("gigabay_Root", (-190.5, -24.5, 0.0))):
            ro = bpy.data.objects.get(rname)
            assert ro is not None and (ro.matrix_world.translation - ro.matrix_world.translation.__class__(exp_loc)).length <= 0.5
        assert any("Rig_MCH_12" in a for a in arms), f"Missing Rig_MCH_12 in Starfactory: {arms}"
        for leg in ("MB1_Robotic_Welder_Mast_L", "MB1_Robotic_Welder_Mast_R", "MB1_Crane_200t_Trolley", "MB2_Cell4_Turntable_Base", "MB2_Cell4_Turntable_Disk", "MB2_Crane_180t_Trolley"):
            assert bpy.data.objects.get(leg) is None, f"{key}: legacy blockout {leg} still present"
    elif key == "megabay_1.blend":
        for pfx in ("MB1_Welder_L_", "MB1_Welder_R_", "MB1_Crane200t_", "MB1_Crane110t_"):
            pm = [o for o in sc.objects if o.type == "MESH" and o.name.startswith(pfx)]
            assert pm, f"{key}: missing {pfx}"
        assert any("Rig_MCH_12" in a for a in arms) and any("Rig_MCH_26" in a for a in arms)
        for leg in ("MB1_Robotic_Welder_Mast_L", "MB1_Robotic_Welder_Mast_R", "MB1_Crane_200t_Trolley"):
            assert bpy.data.objects.get(leg) is None, f"{key}: legacy blockout {leg} still present"
    elif key == "megabay_2.blend":
        for pfx in ("MB2_Crane180t_", "MB2_Cell4_TT_"):
            pm = [o for o in sc.objects if o.type == "MESH" and o.name.startswith(pfx)]
            assert pm, f"{key}: missing {pfx}"
        assert any("Rig_MCH_26" in a for a in arms)
        assert bpy.data.objects.get("MB2_Crane_180t_Trolley") is None
    elif key == "starbase_rollout_gse_video.blend":
        for pfx in ("GSE_BTS_", "GSE_STS_", "GSE_RTS_"):
            pm = [o for o in sc.objects if o.type == "MESH" and o.name.startswith(pfx)]
            assert pm, f"{key}: missing {pfx}"
            bb, _, _, _, _ = ibp._eval_meshes_geometry(pm, deps)
            assert abs(bb["min_z"] - 0.06) <= 0.02, f"{key} {pfx} min_z={bb['min_z']}"
        cr_pm = [o for o in sc.objects if o.type == "MESH" and o.name.startswith("GSE_LR11000_")]
        assert cr_pm
        cr_bb, _, _, _, _ = ibp._eval_meshes_geometry(cr_pm, deps)
        assert abs(cr_bb["min_z"] - 0.0) <= 0.02, f"{key} GSE_LR11000_ min_z={cr_bb['min_z']}"
        rig_cr = bpy.data.objects.get("Rig_Liebherr_LR11350")
        assert rig_cr is not None
        loc = rig_cr.matrix_world.translation
        assert abs(loc.x - (-52.0)) <= 1.0 and abs(loc.y - 24.0) <= 1.0 and abs(loc.z) <= 0.02

    report[key] = {"used_mats": len(used_mats), "armatures": len(arms)}

out_json.write_text(json.dumps(report, indent=2), encoding="utf-8")
'''
    res = _run_inline_blender(
        code, e2e_root, blender_exe, skip_blender, ignore_qa_lock, lock_timeout_s, timeout_s=240
    )
    assert len(res) == 4


# ==============================================================================
# 12. Workspace Zero Caches / Locks & CLI Tier 5 Isolation
# ==============================================================================


@pytest.mark.wave(6)
def test_t5_workspace_zero_caches_locks_and_cli_tier5_isolation(
    e2e_root: Path,
    blender_exe: Path,
    skip_blender: bool,
    ignore_qa_lock: bool,
    lock_timeout_s: float,
) -> None:
    tests_e2e_dir = e2e_root / "Blender" / "starbase" / "scripts" / "machinery_library" / "tests_e2e"
    bad_artifacts: List[str] = []
    for item in e2e_root.rglob("*"):
        name = item.name
        if item.is_dir() and name == ".pytest_cache":
            bad_artifacts.append(str(item))
        elif item.is_file() and (
            item.suffix.lower() in (".blend1", ".blend2")
            or name == ".blender_qa.lock"
        ):
            bad_artifacts.append(str(item))
    for item in tests_e2e_dir.rglob("*"):
        if (item.is_dir() and item.name == "__pycache__") or (
            item.is_file() and item.suffix.lower() in (".pyc", ".pyo")
        ):
            bad_artifacts.append(str(item))
    assert not bad_artifacts, f"Residual cache/lock/autosave artifacts in workspace: {bad_artifacts[:15]}"

    scripts_dir = e2e_root / "Blender" / "starbase" / "scripts"
    mch_scripts_dir = scripts_dir / "machinery_library"
    core_scripts = [
        scripts_dir / "config_paths.py",
        mch_scripts_dir / "machinery_pbr_kit.py",
        mch_scripts_dir / "machinery_geo_utils.py",
        mch_scripts_dir / "audit_machinery_asset.py",
        mch_scripts_dir / "machinery_loader.py",
        mch_scripts_dir / "integrate_master_scenes.py",
        mch_scripts_dir / "register_machinery_manifest.py",
        scripts_dir / "video_production" / "verify_hero_pipeline.py",
    ]
    build_scripts = [mch_scripts_dir / f"build_{spec.asset_id}.py" for spec in ASSETS]
    local_mods = {
        "config_paths",
        "machinery_pbr_kit",
        "machinery_geo_utils",
        "audit_machinery_asset",
        "machinery_loader",
        "integrate_master_scenes",
        "register_machinery_manifest",
        "validar_glb",
    }
    for py_path in core_scripts + build_scripts:
        assert py_path.is_file(), f"Missing script: {py_path}"
        src = py_path.read_text(encoding="utf-8")
        tree = ast.parse(src)
        guard_lines = [
            node.lineno
            for node in ast.walk(tree)
            if isinstance(node, ast.Assign)
            and any(
                isinstance(t, ast.Attribute)
                and isinstance(t.value, ast.Name)
                and t.value.id == "sys"
                and t.attr == "dont_write_bytecode"
                for t in node.targets
            )
            and isinstance(node.value, ast.Constant)
            and node.value.value is True
        ]
        assert guard_lines, f"{py_path.name} missing sys.dont_write_bytecode = True"
        first_guard = min(guard_lines)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.split(".")[0] in local_mods:
                        assert node.lineno > first_guard, (
                            f"{py_path.name}: local import {alias.name} at line {node.lineno} before sys.dont_write_bytecode"
                        )
            elif isinstance(node, ast.ImportFrom) and node.module:
                if node.module.split(".")[0] in local_mods:
                    assert node.lineno > first_guard, (
                        f"{py_path.name}: local import {node.module} at line {node.lineno} before sys.dont_write_bytecode"
                    )

    runner_p = tests_e2e_dir / "probes" / "blender_probe_runner.py"
    assert runner_p.read_text(encoding="utf-8").count("--python-use-system-env") >= 2

    e2e_cli = tests_e2e_dir / "e2e_runner.py"
    assert '"5"' in e2e_cli.read_text(encoding="utf-8")

    # Verify CLI collection counts across --tier 1..5, 1-5, all, self
    expected_counts = {
        "1": 270,
        "2": 270,
        "3": 49,
        "4": 7,
        "5": 12,
        "1-5": 608,
        "all": 596,
        "self": 36,
    }
    base_env = os.environ.copy()
    base_env["PYTHONDONTWRITEBYTECODE"] = "1"
    for tier_arg, exp_cnt in expected_counts.items():
        env_c = base_env.copy()
        if tier_arg == "self":
            env_c.pop("MCH_E2E_EXCLUDE_SELF", None)
        else:
            env_c["MCH_E2E_EXCLUDE_SELF"] = "1"
        cproc = subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "pytest",
                "-p",
                "no:cacheprovider",
                str(tests_e2e_dir),
                f"--root={e2e_root}",
                "--wave=all",
                f"--tier={tier_arg}",
                "--collect-only",
                "-q",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            env=env_c,
            cwd=str(tests_e2e_dir),
        )
        assert cproc.returncode == 0, f"--tier={tier_arg} collect-only failed:\n{cproc.stdout}\n{cproc.stderr}"
        m_cnt = re.search(r"(\d+)(?:/\d+)?\s+tests?\s+collected", cproc.stdout)
        assert m_cnt, f"Could not parse collected count for --tier={tier_arg}:\n{cproc.stdout}"
        assert int(m_cnt.group(1)) == exp_cnt, (
            f"--tier={tier_arg} collected {m_cnt.group(1)} != expected {exp_cnt}\n{cproc.stdout}"
        )

    # Verify --mock + --tier 5 / --tier 1-5 explicitly rejected with exit code 2
    for bad_tier in ("5", "1-5"):
        rproc = subprocess.run(
            [sys.executable, "-B", str(e2e_cli), "--mock", "--tier", bad_tier],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            env=base_env,
        )
        assert rproc.returncode == 2, (
            f"Expected exit code 2 for --mock --tier {bad_tier}, got {rproc.returncode}:\n{rproc.stdout}\n{rproc.stderr}"
        )

    # Real Blender check confirming verify_hero_pipeline.py emits delta = 0 new .pyc files
    if not skip_blender:
        wait_for_qa_lock(e2e_root, ignore_qa_lock=ignore_qa_lock, timeout_s=lock_timeout_s)
        vp = scripts_dir / "video_production" / "verify_hero_pipeline.py"
        before_pyc = set(e2e_root.rglob("*.pyc")) | set(e2e_root.rglob("*.pyo"))
        env_no_b = os.environ.copy()
        env_no_b.pop("PYTHONDONTWRITEBYTECODE", None)
        vp_proc = subprocess.run(
            [
                str(blender_exe),
                "-b",
                "-noaudio",
                "--python-exit-code",
                "1",
                "--python",
                str(vp),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
            env=env_no_b,
        )
        assert vp_proc.returncode == 0, (
            f"verify_hero_pipeline.py failed (RC={vp_proc.returncode}):\n{vp_proc.stdout}\n{vp_proc.stderr}"
        )
        after_pyc = set(e2e_root.rglob("*.pyc")) | set(e2e_root.rglob("*.pyo"))
        delta_pyc = sorted(str(p) for p in (after_pyc - before_pyc))
        assert not delta_pyc, f"verify_hero_pipeline.py emitted new bytecode files: {delta_pyc}"
