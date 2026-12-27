"""Pure-Python + optional batched-Blender synthetic workspace generator for isolated tmp_path E2E tests."""

from __future__ import annotations

import json
import math
import os
import struct
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw

from ..asset_specs import (
    ASSETS,
    ASSETS_BY_ID,
    FAMILY_DIRS,
    MASTER_SCENE_FILES,
    MCH_09_SUB_ROOTS,
    STARFACTORY_STATIONS,
    AssetSpec,
)
from ..probes.blender_probe_runner import DEFAULT_BLENDER_EXE


def write_binary_glb(
    path: Path,
    bbox_yup: Tuple[float, float, float] = (2.0, 2.0, 2.0),
    tris: int = 120,
    metallic: Optional[float] = 0.40,
    roughness: Optional[float] = 0.45,
    min_y: float = 0.0,
    omit_pbr: bool = False,
) -> Path:
    """Create a minimal, strictly valid glTF 2.0 binary (.glb) from scratch in pure Python."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tris = max(2, int(tris))
    wx, hy, dz = bbox_yup
    hx = wx / 2.0
    hz = dz / 2.0
    y0 = min_y
    y1 = min_y + hy

    # 8 vertices of a box; indices repeat triangles to reach exact `tris` count cleanly
    positions = [
        (-hx, y0, -hz),
        (hx, y0, -hz),
        (hx, y1, -hz),
        (-hx, y1, -hz),
        (-hx, y0, hz),
        (hx, y0, hz),
        (hx, y1, hz),
        (-hx, y1, hz),
    ]
    base_tris = [
        (0, 1, 2), (0, 2, 3),
        (4, 6, 5), (4, 7, 6),
        (0, 4, 5), (0, 5, 1),
        (1, 5, 6), (1, 6, 2),
        (2, 6, 7), (2, 7, 3),
        (3, 7, 4), (3, 4, 0),
    ]
    indices: List[int] = []
    for t in range(tris):
        indices.extend(base_tris[t % len(base_tris)])

    pos_bytes = b"".join(struct.pack("<3f", *v) for v in positions)
    idx_bytes = b"".join(struct.pack("<I", i) for i in indices)
    bin_blob = pos_bytes + idx_bytes
    while len(bin_blob) % 4 != 0:
        bin_blob += b"\x00"

    pbr_dict: Dict[str, Any] = {"baseColorFactor": [0.7, 0.72, 0.75, 1.0]}
    if metallic is not None:
        pbr_dict["metallicFactor"] = metallic
    if roughness is not None:
        pbr_dict["roughnessFactor"] = roughness

    mat_dict: Dict[str, Any] = {"name": "MCH_Steel_WebGL"}
    if not omit_pbr:
        mat_dict["pbrMetallicRoughness"] = pbr_dict

    gltf: Dict[str, Any] = {
        "asset": {"version": "2.0", "generator": "tests_e2e_mock_glb"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"name": "MockRoot", "mesh": 0}],
        "meshes": [
            {
                "name": "MockMesh",
                "primitives": [
                    {
                        "attributes": {"POSITION": 0},
                        "indices": 1,
                        "material": 0,
                    }
                ],
            }
        ],
        "materials": [mat_dict],
        "buffers": [{"byteLength": len(bin_blob)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(pos_bytes), "target": 34962},
            {"buffer": 0, "byteOffset": len(pos_bytes), "byteLength": len(idx_bytes), "target": 34963},
        ],
        "accessors": [
            {
                "bufferView": 0,
                "componentType": 5126,
                "count": len(positions),
                "type": "VEC3",
                "min": [-hx, y0, -hz],
                "max": [hx, y1, hz],
            },
            {
                "bufferView": 1,
                "componentType": 5125,
                "count": len(indices),
                "type": "SCALAR",
            },
        ],
    }

    json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    while len(json_bytes) % 4 != 0:
        json_bytes += b" "

    total_len = 12 + 8 + len(json_bytes) + 8 + len(bin_blob)
    header = struct.pack("<III", 0x46546C67, 2, total_len)
    json_chunk = struct.pack("<II", len(json_bytes), 0x4E4F534A) + json_bytes
    bin_chunk = struct.pack("<II", len(bin_blob), 0x004E4942) + bin_blob
    path.write_bytes(header + json_chunk + bin_chunk)
    return path


def write_qa_sheet_png(
    path: Path,
    width: int = 1920,
    height: int = 1080,
    blank: bool = False,
    label: str = "QA",
) -> Path:
    """Create a 1920x1080 4-quadrant contact sheet PNG (or blank PNG for negative tests)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", (width, height), (0, 0, 0) if blank else (24, 28, 34))
    if not blank:
        draw = ImageDraw.Draw(im)
        hw, hh = width // 2, height // 2
        # Distinct shaded geometry shapes in each quadrant so stddev > 10 everywhere
        quads = [
            ((0, 0, hw, hh), (210, 220, 232), (45, 95, 165)),
            ((hw, 0, width, hh), (38, 44, 52), (220, 145, 45)),
            ((0, hh, hw, height), (200, 208, 218), (60, 140, 100)),
            ((hw, hh, width, height), (20, 24, 30), (195, 75, 65)),
        ]
        for (x0, y0, x1, y1), bg, fg in quads:
            draw.rectangle([x0 + 8, y0 + 8, x1 - 8, y1 - 8], fill=bg, outline=(120, 128, 140), width=3)
            cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
            draw.rectangle([cx - 180, cy - 110, cx + 180, cy + 110], fill=fg, outline=(255, 255, 255), width=4)
            draw.ellipse([cx - 90, cy - 90, cx + 90, cy + 90], fill=(240, 244, 248))
            draw.text((x0 + 24, y0 + 24), f"{label}", fill=(12, 14, 18))
    im.save(path, format="PNG", compress_level=1)
    return path


def write_reference_png(path: Path) -> Path:
    """Create a valid >5KB reference PNG image."""
    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", (640, 360), (40, 52, 70))
    draw = ImageDraw.Draw(im)
    for i in range(0, 640, 20):
        draw.line([(i, 0), (640 - i, 360)], fill=((i * 3) % 255, (i * 7) % 255, 180), width=3)
    draw.rectangle([120, 80, 520, 280], outline=(230, 230, 230), width=4)
    im.save(path, format="PNG", compress_level=1)
    return path


def make_spec_3d_dict(spec: AssetSpec) -> Dict[str, Any]:
    wx, dy, hz = spec.bounding_box_m
    return {
        "asset_id": spec.asset_id,
        "name": spec.name,
        "family": spec.family,
        "wave": spec.wave,
        "priority": spec.priority,
        "collection_name": f"ASSET_{spec.asset_id}",
        "root_empty": f"{spec.asset_id}_Root",
        "bounding_box_m": {"width_x": wx, "depth_y": dy, "height_z": hz},
        "base_z_m": 0.0,
        "origin_m": [0.0, 0.0, 0.0],
        "rig_type": spec.rig_type,
        "armature_name": spec.armature_name,
        "reused_legacy_highpoly": spec.legacy_highpoly_allowed,
        "articulated_nodes": [
            {
                "node_name": node,
                **({"bone_name": node} if spec.rig_type == "Armature" else {}),
                "axis": "Z",
                "pivot_local": [0.0, 0.0, 0.0],
                "limits": [-180.0, 180.0],
                "rest_pose": 0.0,
            }
            for node in spec.articulated_nodes
        ],
        "triangle_budget_perfil_b": list(spec.tri_budget_b),
        "triangle_budget_perfil_a_max": spec.tri_max_a,
        "parts_breakdown": [
            {"part": "PrimaryFrame", "material": "MCH_PaintedSteel", "est_tris": spec.tri_budget_b[0]},
        ],
        "materials": ["MCH_PaintedSteel", "MCH_304L_Brushed"],
        "exports": {
            "blend_path": f"Blender/starbase/machinery_library/{spec.w_dir}/{spec.asset_id}.blend",
            "glb_rel_path": f"models/starbase/machinery/{spec.asset_id}.glb",
            "qa_sheet_path": f"Blender/starbase/machinery_library/qa_previews/{spec.asset_id}_sheet.png",
        },
        "reference_images": [f"referencias/ref_01.png"],
        "mechanical_contracts": _spec_contracts_for(spec),
    }


def _spec_contracts_for(spec: AssetSpec) -> Dict[str, Any]:
    aid = spec.asset_id
    if aid == "MCH_01_coil_304l_hero":
        return {"coil_outer_diameter_m": 1.85, "coil_width_m": 1.83, "coil_inner_bore_m": 0.62}
    if aid == "MCH_02_chook_coil_lifter":
        return {"prong_usable_length_m": 2.05, "prong_cross_section_m": 0.42, "throat_vertical_gap_m": 0.78}
    if aid == "MCH_03_uncoiler_decoiler":
        return {"mandrel_collapsed_od_m": 0.56, "mandrel_expanded_od_m": 0.64, "drum_length_m": 1.92}
    if aid in ("MCH_04_multiroll_leveler", "MCH_05_fiber_laser_cutter", "MCH_06_plate_roll_bender", "MCH_07_seam_welder_planisher"):
        return {"sheet_pass_width_m": 2.10, "ring_diameter_capacity_m": 9.00}
    if aid == "MCH_08_robot_6axis_base":
        return {"j6_flange_iso": "ISO-9409-1-160-4-M10", "flange_od_mm": 200.0, "pcd_mm": 160.0, "tool_axis": "+Z", "index_pin": "+X"}
    if aid == "MCH_09_eoats_welding_kit":
        return {"flange_od_mm": 200.0, "mating_face_z_m": 0.0, "tool_axis": "+Z", "sub_eoats": list(MCH_09_SUB_ROOTS)}
    if aid == "MCH_10_ring_rounding_spider":
        return {"collapsed_od_m": 7.20, "expanded_od_m": 9.00}
    if aid == "MCH_11_turntable_welding_pro":
        return {"table_diameter_m": 10.20, "radial_clamps": 16, "drives": 4}
    if aid == "MCH_12_circumferential_welder_mast":
        return {"column_height_m": 28.00, "boom_reach_m": 7.50}
    if aid == "MCH_21_starlink_pez_loader":
        return {"starlink_v3_capacity": 26}
    if aid == "MCH_23_raptor_install_lift_cart":
        return {"cradle_od_m": 2.35, "min_z_m": 1.20, "max_z_m": 4.80}
    if aid == "MCH_24_raptor_transport_rack":
        return {"internal_clear_span_m": 2.42, "raptor_od_m": 2.35}
    if aid == "MCH_25_megabay_engine_workstand":
        return {"ring_od_m": 9.00, "under_skirt_clearance_m": 4.70}
    if aid == "MCH_28_cryo_thrust_simulator":
        return {"piston_count": 13, "thrust_puck_od_m": 5.80, "inner_crown_r_m": 0.81, "inner_count": 3, "mid_crown_r_m": 2.17, "mid_count": 10}
    if aid == "MCH_30_catch_interface_steelwool_hero":
        return {"catch_pin_diameter_mm": 85.0, "steel_wool_mesh": True, "pyron_variant": True}
    if aid == "MCH_31_olm_clamps_bqd_macro":
        return {"clamp_count": 20, "clamp_step_deg": 18.0, "ring_od_m": 9.00, "coupler": "BQD/SQD"}
    if aid == "MCH_32_ship_combined_stand":
        return {"clamp_count": 6, "clamp_step_deg": 60.0, "sp_m": 6.500, "rocket_z_on_spmt_m": 3.20, "parked_clearance_m": 1.55}
    if aid == "MCH_33_spmt_bts_night_kit":
        return {"clamp_count": 20, "sp_m": 7.000, "rocket_z_on_spmt_m": 4.00, "spmt_config": "C1"}
    if aid == "MCH_34_ring_barrel_transfer_cart":
        return {"ring_od_m": 9.00, "sp_m": 2.430, "spmt_config": "C3"}
    if aid == "MCH_38_forklift_coil_ram":
        return {"coil_ram_length_m": 2.00, "coil_ram_od_m": 0.42}
    if aid == "MCH_39_flatbed_coil_truck":
        return {"trailer_deck_width_m": 2.55, "trailer_deck_length_m": 14.50}
    return {}


_MOCK_VALIDAR_GLB_PY = '''#!/usr/bin/env python3
"""Minimal glTF 2.0 GLB validator compatible with validar_glb.py CLI."""
import argparse, json, struct, sys
from pathlib import Path

def inspect_glb(glb_path: Path, max_triangles: int = 250000) -> dict:
    data = glb_path.read_bytes()
    magic, version, _ = struct.unpack_from("<III", data, 0)
    if magic != 0x46546C67:
        raise ValueError("Invalid GLB magic")
    clen, ctype = struct.unpack_from("<II", data, 12)
    if ctype != 0x4E4F534A:
        raise ValueError("First chunk not JSON")
    gltf = json.loads(data[20:20+clen].decode("utf-8"))
    meshes = gltf.get("meshes", [])
    accs = gltf.get("accessors", [])
    verts = 0
    tris = 0
    mins = [float("inf")] * 3
    maxs = [float("-inf")] * 3
    for m in meshes:
        for p in m.get("primitives", []):
            pi = p.get("attributes", {}).get("POSITION")
            if pi is not None:
                a = accs[pi]
                verts += a.get("count", 0)
                if "min" in a and "max" in a:
                    for i in range(3):
                        mins[i] = min(mins[i], a["min"][i])
                        maxs[i] = max(maxs[i], a["max"][i])
            ii = p.get("indices")
            if ii is not None:
                tris += accs[ii].get("count", 0) // 3
    if not meshes or verts == 0:
        raise ValueError("Empty GLB")
    bbox = [round(maxs[i] - mins[i], 3) if mins[0] != float("inf") else 0.0 for i in range(3)]
    return {
        "status": "OK" if tris <= max_triangles else "WARN_HIGH_POLY",
        "file": str(glb_path),
        "gltf_version": version,
        "meshes_count": len(meshes),
        "materials_count": len(gltf.get("materials", [])),
        "vertices": verts,
        "triangles": tris,
        "local_Upload_bbox_m": bbox,
    }

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--glb", required=True)
    ap.add_argument("--max-tris", type=int, default=250000)
    args = ap.parse_args()
    try:
        print(json.dumps(inspect_glb(Path(args.glb), args.max_tris), indent=2))
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
'''


_MOCK_CONFIG_PATHS_PY = '''"""Canonical workspace paths loader."""
from __future__ import annotations
import json
import os
from pathlib import Path
from typing import Dict

def _locate_paths_json() -> Path:
    return Path(__file__).resolve().parents[3] / ".agents" / "skills" / "starbase-3d-pipeline" / "paths.json"

PATHS_JSON_FILE: Path = _locate_paths_json()
PATHS: Dict[str, str] = json.loads(PATHS_JSON_FILE.read_text(encoding="utf-8"))

def get_path(key: str, *parts: str) -> str:
    base = PATHS[key]
    return os.path.join(base, *parts) if parts else base

def get_path_obj(key: str, *parts: str) -> Path:
    return Path(get_path(key, *parts))

PROJECT_ROOT = PATHS["project_root"]
BLENDER_SAVES_DIR = PATHS["blender_saves_dir"]
MACHINERY_LIB_DIR = PATHS["machinery_lib_dir"]
MACHINERY_SCRIPTS_DIR = PATHS["machinery_scripts_dir"]
MACHINERY_CATALOG_JSON = PATHS["machinery_catalog_json"]
MACHINERY_DOSSIERS_DIR = PATHS["machinery_dossiers_dir"]
MACHINERY_STATE_MD = PATHS["machinery_state_md"]
MACHINERY_QA_PREVIEWS_DIR = PATHS["machinery_qa_previews_dir"]
MACHINERY_WEB_MODELS_DIR = PATHS["machinery_web_models_dir"]
MANIFEST_JSON = PATHS["manifest_json"]
DOCS_DIR = PATHS["docs_dir"]
RENDERS_DIR = PATHS["renders_dir"]
ARCHIVO_DIR = PATHS["archivo_dir"]
'''


_MOCK_PBR_KIT_PY = '''"""Dual-profile PBR material kit for Blender 5.1.2 (Perfil B Cinema & Perfil A WebGL)."""
from __future__ import annotations
import bpy

def configure_agx(scene=None):
    sc = scene or bpy.context.scene
    sc.view_settings.view_transform = "AgX"

def get_principled_bsdf(mat):
    return next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")

def create_pbr_material(name: str, base_color=(0.5, 0.52, 0.55, 1.0), metallic=0.95, roughness=0.30, profile="CINEMA"):
    existing = bpy.data.materials.get(name)
    if existing is not None:
        mat = existing
    else:
        mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bsdf = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
    out = next((n for n in nodes if n.type == "OUTPUT_MATERIAL"), None)
    if bsdf is None:
        bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    if out is None:
        out = nodes.new("ShaderNodeOutputMaterial")
    if not bsdf.outputs["BSDF"].is_linked:
        links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    if profile.upper() == "WEBGL":
        metallic = min(float(metallic), 0.50)
        roughness = max(float(roughness), 0.35)
    bsdf.inputs["Base Color"].default_value = base_color
    bsdf.inputs["Metallic"].default_value = float(metallic)
    bsdf.inputs["Roughness"].default_value = float(roughness)
    return mat
'''


_MOCK_GEO_UTILS_PY = '''"""Original BMesh parametric geometry helpers with UV projection."""
from __future__ import annotations
import bpy
import bmesh

def create_box_with_uv(name: str, size=(1.0, 1.0, 1.0), location=(0.0, 0.0, 0.5), collection=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    sx, sy, sz = size
    for v in bm.verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(sx, sy, sz) * 0.02, segments=1, affect="EDGES")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    uv = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        n = poly.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for li in poly.loop_indices:
            vco = me.vertices[me.loops[li].vertex_index].co
            if az >= ax and az >= ay:
                uv.data[li].uv = (vco.x, vco.y)
            elif ax >= ay and ax >= az:
                uv.data[li].uv = (vco.y, vco.z)
            else:
                uv.data[li].uv = (vco.x, vco.z)
    obj = bpy.data.objects.new(name, me)
    obj.location = location
    target = collection or bpy.context.scene.collection
    target.objects.link(obj)
    return obj
'''


_MOCK_AUDIT_PY = '''"""Machinery asset auditor for Perfil B (.blend) and Perfil A (.glb)."""
from __future__ import annotations
import json, re, sys
from pathlib import Path
import bpy
import bmesh
from mathutils import Vector

DUP_RE = re.compile(r"^.+\\.\\d{3}$")

def audit_current_scene(asset_id: str, spec: dict) -> dict:
    scene = bpy.context.scene
    col = bpy.data.collections.get(f"ASSET_{asset_id}")
    root = bpy.data.objects.get(f"{asset_id}_Root")
    errors = []
    if col is None:
        errors.append("missing_collection")
    if root is None:
        errors.append("missing_root")
    meshes = [o for o in (col.all_objects if col else scene.objects) if o.type == "MESH"]
    if not meshes:
        errors.append("no_meshes")
    uv_ok = sum(1 for o in meshes if o.data and len(o.data.uv_layers) > 0)
    uv_pct = 100.0 * uv_ok / max(1, len(meshes))
    if uv_pct < 98.0:
        errors.append(f"uv_below_98:{uv_pct:.1f}")
    dups = [m.name for m in bpy.data.materials if DUP_RE.match(m.name) and m.users > 0]
    if dups:
        errors.append(f"dup_mats:{len(dups)}")
    for o in meshes:
        for slot in o.material_slots:
            m = slot.material
            if m and m.use_nodes:
                outs = [n for n in m.node_tree.nodes if n.type == "OUTPUT_MATERIAL"]
                if not outs or not outs[0].inputs["Surface"].is_linked:
                    errors.append(f"unlinked_shader:{m.name}")
        bm = bmesh.new()
        bm.from_mesh(o.data)
        vol = sum(f.verts[0].co.dot(f.verts[1].co.cross(f.verts[2].co)) / 6.0 for f in bm.faces if len(f.verts) >= 3)
        bm.free()
        if vol < -1e-6:
            errors.append(f"inverted_normals:{o.name}")
    if meshes:
        min_z = min((o.matrix_world @ Vector(b)).z for o in meshes for b in o.bound_box)
        if abs(min_z) > 0.02:
            errors.append(f"base_z_nonzero:{min_z:.3f}")
    return {"status": "PASS" if not errors else "FAIL", "errors": errors, "uv_pct": uv_pct}

if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    opts = {argv[i][2:]: argv[i+1] for i in range(0, len(argv) - 1, 2) if argv[i].startswith("--")}
    if "blend" in opts:
        bpy.ops.wm.open_mainfile(filepath=opts["blend"])
    spec = json.loads(Path(opts["spec"]).read_text(encoding="utf-8")) if "spec" in opts else {}
    res = audit_current_scene(opts.get("asset-id", ""), spec)
    print(json.dumps(res))
    if res["status"] != "PASS":
        sys.exit(1)
'''


_MOCK_LOADER_PY = '''"""Clean machinery loader with APPEND_DEDUP, J6 EOAT mounting, and backup support."""
from __future__ import annotations
import math, re, shutil
from pathlib import Path
import bpy
import config_paths

DUP_RE = re.compile(r"^(.+)\\.(\\d{3})$")

def backup_master_blend(blend_path: Path) -> Path:
    bdir = Path(config_paths.ARCHIVO_DIR) / "backups_blender"
    bdir.mkdir(parents=True, exist_ok=True)
    dst = bdir / f"{blend_path.stem}_backup{blend_path.suffix}"
    shutil.copy2(blend_path, dst)
    return dst

def _dedup_materials():
    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        for slot in obj.material_slots:
            mat = slot.material
            if not mat:
                continue
            m = DUP_RE.match(mat.name)
            if m:
                base = bpy.data.materials.get(m.group(1))
                if base is not None:
                    slot.material = base
    for mat in list(bpy.data.materials):
        if DUP_RE.match(mat.name) and mat.users == 0:
            bpy.data.materials.remove(mat)

def load_machinery_asset(asset_id, location=(0, 0, 0), rot_z_deg=0.0, parent=None, target_collection=None, eoat=None, instance_mode="APPEND_DEDUP"):
    catalog = json_load_catalog()
    entry = catalog[asset_id]
    blend_path = Path(config_paths.PROJECT_ROOT) / entry["blend_path"]
    col_name = f"ASSET_{asset_id}"
    with bpy.data.libraries.load(str(blend_path), link=False) as (data_from, data_to):
        if col_name in data_from.collections:
            data_to.collections = [col_name]
    col = data_to.collections[0]
    tcol = target_collection or bpy.context.scene.collection
    tcol.children.link(col)
    root = next((o for o in col.all_objects if o.name.startswith(f"{asset_id}_Root")), None)
    if root:
        root.location = location
        root.rotation_euler = (0.0, 0.0, math.radians(rot_z_deg))
        if parent is not None:
            root.parent = parent
    if instance_mode == "APPEND_DEDUP":
        _dedup_materials()
    if eoat and asset_id == "MCH_08_robot_6axis_base":
        arm = next((o for o in col.all_objects if o.type == "ARMATURE"), None)
        eoat_entry = catalog["MCH_09_eoats_welding_kit"]
        eblend = Path(config_paths.PROJECT_ROOT) / eoat_entry["blend_path"]
        with bpy.data.libraries.load(str(eblend), link=False) as (df, dt):
            if eoat in df.collections:
                dt.collections = [eoat]
        ecol = dt.collections[0]
        col.children.link(ecol)
        eroot = next((o for o in ecol.all_objects if o.name.startswith(eoat)), None)
        if arm and eroot and "J6_Flange" in arm.pose.bones:
            pb = arm.pose.bones["J6_Flange"]
            eroot.parent = arm
            eroot.parent_type = "BONE"
            eroot.parent_bone = "J6_Flange"
            eroot.matrix_world = arm.matrix_world @ pb.matrix
    return col

def json_load_catalog():
    import json
    data = json.loads(Path(config_paths.MACHINERY_CATALOG_JSON).read_text(encoding="utf-8"))
    return {e["asset_id"]: e for e in data.get("assets", data.get("elements", []))}
'''


_MOCK_VERIFY_HERO_PY = '''"""Updated master scene pipeline verifier checking MB1/MB2 and DupMats == 0."""
import os, re, sys
from pathlib import Path
import bpy
from mathutils import Vector

STARBASE = Path(os.environ.get("MOCK_STARBASE_DIR", str(Path(__file__).resolve().parents[2])))
VID = STARBASE / "video_production"

CHECKS = [
    ("Starfactory 6 Estaciones", VID / "Starfactory_Produccion_Video.blend"),
    ("Rollout GSE + Liebherr", VID / "starbase_rollout_gse_video.blend"),
    ("MegaBay 1 Hero", STARBASE / "megabay_1.blend"),
    ("MegaBay 2 Hero", STARBASE / "megabay_2.blend"),
]

all_ok = True
for label, p in CHECKS:
    if not p.is_file():
        print(f"[FAIL] {label}: missing {p}")
        all_ok = False
        continue
    bpy.ops.wm.open_mainfile(filepath=str(p))
    vis = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.hide_render]
    uv_ok = sum(1 for o in vis if o.data and len(o.data.uv_layers) > 0)
    uv_pct = 100.0 * uv_ok / max(1, len(vis))
    dup_mats = [m.name for m in bpy.data.materials if re.match(r"^.+\\.\\d{3}$", m.name) and m.users > 0]
    status = "PASS" if (uv_pct >= 98.0 and len(dup_mats) == 0) else "FAIL"
    if status != "PASS":
        all_ok = False
    print(f"[{status}] {label:<26} | UV:{uv_pct:5.1f}% | DupMats:{len(dup_mats)}")

print("RESULTADO GLOBAL:", "ALL PASS" if all_ok else "CHECK WARNINGS")
if not all_ok:
    sys.exit(1)
'''


_BATCHED_MOCK_BLENDS_BPY = '''"""Batched Blender builder generating minimal valid .blend assets & master scenes for mock self-tests."""
import sys
sys.dont_write_bytecode = True
import json, math
from pathlib import Path
import bpy
import bmesh

def _make_grid_mesh(name: str, width_x: float, depth_y: float, height_z: float, target_tris: int, min_z: float = 0.0, uv: bool = True, invert: bool = False):
    bm = bmesh.new()
    # Solidified grid produces ~4 * n * n triangles (top + bottom + side rim)
    n = max(4, int(math.ceil(math.sqrt(max(16, target_tris) / 4.0))))
    bmesh.ops.create_grid(bm, x_segments=n, y_segments=n, size=0.5)
    bmesh.ops.solidify(bm, geom=list(bm.faces), thickness=1.0)
    # Normalize to exact [0..width_x], [0..depth_y], [min_z..min_z+height_z]
    xs = [v.co.x for v in bm.verts]
    ys = [v.co.y for v in bm.verts]
    zs = [v.co.z for v in bm.verts]
    lx, ux = min(xs), max(xs)
    ly, uy = min(ys), max(ys)
    lz, uz = min(zs), max(zs)
    for v in bm.verts:
        nx = (v.co.x - lx) / max(1e-6, ux - lx) - 0.5
        ny = (v.co.y - ly) / max(1e-6, uy - ly) - 0.5
        nz = (v.co.z - lz) / max(1e-6, uz - lz)
        v.co.x = nx * width_x
        v.co.y = ny * depth_y
        v.co.z = min_z + nz * height_z
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if invert:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if uv:
        uv_layer = me.uv_layers.new(name="UVMap")
        for poly in me.polygons:
            n = poly.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for li in poly.loop_indices:
                co = me.vertices[me.loops[li].vertex_index].co
                if az >= ax and az >= ay:
                    uv_layer.data[li].uv = (co.x, co.y)
                elif ax >= ay and ax >= az:
                    uv_layer.data[li].uv = (co.y, co.z)
                else:
                    uv_layer.data[li].uv = (co.x, co.z)
    return me

def _make_mat(name: str, unlinked: bool = False):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    out = next(n for n in nodes if n.type == "OUTPUT_MATERIAL")
    if unlinked:
        for lk in list(links):
            links.remove(lk)
    else:
        if not bsdf.outputs["BSDF"].is_linked:
            links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat

def build_asset(entry: dict):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene.view_settings.view_transform = "AgX"

    aid = entry["asset_id"]
    col = bpy.data.collections.new(f"ASSET_{aid}")
    scene.collection.children.link(col)
    root = bpy.data.objects.new(f"{aid}_Root", None)
    root.empty_display_type = "PLAIN_AXES"
    col.objects.link(root)

    wx, dy, hz = entry["bbox"]
    base_tris = 4000 if aid == "MCH_09_eoats_welding_kit" else entry["tris"]
    me = _make_grid_mesh(f"{aid}_Body", wx, dy, hz, base_tris)
    mat = _make_mat(f"Mat_{aid}")
    me.materials.append(mat)
    body = bpy.data.objects.new(f"{aid}_Body", me)
    body.parent = root
    col.objects.link(body)

    if entry["rig_type"] == "Armature":
        arm_data = bpy.data.armatures.new(entry["armature_name"])
        arm_obj = bpy.data.objects.new(entry["armature_name"], arm_data)
        arm_obj.parent = root
        col.objects.link(arm_obj)
        bpy.context.view_layer.objects.active = arm_obj
        bpy.ops.object.mode_set(mode="EDIT")
        for idx, bname in enumerate(entry["nodes"]):
            eb = arm_data.edit_bones.new(bname)
            if bname == "J6_Flange":
                eb.head = (0.0, 0.0, 1.8)
                eb.tail = (0.0, 0.0, 2.0)
            else:
                eb.head = (0.0, 0.0, idx * 0.2)
                eb.tail = (0.0, 0.0, idx * 0.2 + 0.2)
        bpy.ops.object.mode_set(mode="OBJECT")
    else:
        for nname in entry["nodes"]:
            ctrl = bpy.data.objects.new(nname, None)
            ctrl.parent = root
            col.objects.link(ctrl)

    # Special structures for pairwise Tier 3 contracts
    if aid == "MCH_09_eoats_welding_kit":
        for idx, sub_name in enumerate(entry["nodes"]):
            scol = bpy.data.collections.new(sub_name)
            col.children.link(scol)
            sroot = bpy.data.objects.new(sub_name, None)
            scol.objects.link(sroot)
            sme = _make_grid_mesh(f"{sub_name}_Mesh", 0.4, 0.4, 0.8, 8200, min_z=0.0)
            sme.materials.append(mat)
            sobj = bpy.data.objects.new(f"{sub_name}_Body", sme)
            sobj.parent = sroot
            scol.objects.link(sobj)

    if aid == "MCH_28_cryo_thrust_simulator":
        for i in range(3):
            ang = 2 * math.pi * i / 3.0
            po = bpy.data.objects.new(f"MCH_28_Piston_Center_{i}", None)
            po.location = (0.81 * math.cos(ang), 0.81 * math.sin(ang), 1.0)
            po.parent = root
            col.objects.link(po)
        for i in range(10):
            ang = 2 * math.pi * i / 10.0
            po = bpy.data.objects.new(f"MCH_28_Piston_Mid_{i}", None)
            po.location = (2.17 * math.cos(ang), 2.17 * math.sin(ang), 1.0)
            po.parent = root
            col.objects.link(po)

    out_path = Path(entry["blend_path"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out_path))

def build_master_scene(entry: dict):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    key = entry["scene_key"]
    mat = _make_mat(f"MasterMat_{key}")

    if key == "Starfactory_Produccion_Video.blend":
        sf_col = bpy.data.collections.new("SF_MAQUINARIA_FABRICACION_VIDEO")
        scene.collection.children.link(sf_col)
        sf_root = bpy.data.objects.new("SF_Machinery_Root", None)
        sf_col.objects.link(sf_root)
        stations = {
            "ST01_Bobinas_Acero_304L": 82.0,
            "ST02_Linea_Rolado_Soldadura_Anillos": 44.0,
            "ST03_Celda_Robots_Stringers": 6.0,
            "ST04_Prensa_Hidraulica_Domos": -32.0,
            "ST05_Celda_Robotica_TPS": -68.0,
            "ST06_Integracion_Raptor3": -100.0,
        }
        for sname, sx in stations.items():
            scol = bpy.data.collections.new(sname)
            sf_col.children.link(scol)
            me = _make_grid_mesh(f"{sname}_Hero", 4.0, 4.0, 3.0, 9000, min_z=0.0)
            me.materials.append(mat)
            obj = bpy.data.objects.new(f"{sname}_HeroObj", me)
            obj.location = (sx, 22.0, 0.0)
            scol.objects.link(obj)
        for rname, loc in [("MB1_Root", (-186.0, 64.0, 0.0)), ("MB2_Root", (-142.0, 107.5, 0.0)), ("gigabay_Root", (-190.5, -24.5, 0.0))]:
            ro = bpy.data.objects.new(rname, None)
            ro.location = loc
            scene.collection.objects.link(ro)
        for mcol in ("MB1_Interior", "MB2_Interior", "ASSET_MCH_12_circumferential_welder_mast"):
            c = bpy.data.collections.new(mcol)
            scene.collection.children.link(c)
            me = _make_grid_mesh(f"{mcol}_Hero", 4.0, 4.0, 28.0 if "12" in mcol else 5.0, 9000)
            me.materials.append(mat)
            o = bpy.data.objects.new(f"{mcol}_Obj", me)
            c.objects.link(o)
    elif key in ("megabay_1.blend", "megabay_2.blend"):
        prefix = "MB1" if "1" in key else "MB2"
        ro = bpy.data.objects.new(f"{prefix}_Root", None)
        scene.collection.objects.link(ro)
        icol = bpy.data.collections.new(f"{prefix}_Interior")
        scene.collection.children.link(icol)
        if prefix == "MB1":
            specs = [
                ("ASSET_MCH_11_turntable_welding_pro", "MB1_TT_", 5.0, 5.0, 3.0),
                ("ASSET_MCH_12_welder_l", "MB1_Welder_L_", 4.0, 4.0, 28.0),
                ("ASSET_MCH_12_welder_r", "MB1_Welder_R_", 4.0, 4.0, 28.0),
                ("ASSET_MCH_26_crane_200t", "MB1_Crane200t_", 4.0, 4.0, 3.0),
                ("ASSET_MCH_26_crane_110t", "MB1_Crane110t_", 4.0, 4.0, 3.0),
            ]
            arm_names = ("MB1_Welder_L_Rig_MCH_12", "MB1_Crane200t_Rig_MCH_26")
        else:
            specs = [
                ("ASSET_MCH_11_turntable_welding_pro", "MB2_Cell4_TT_", 5.0, 5.0, 3.0),
                ("ASSET_MCH_26_bridge_crane_trolley_hero", "MB2_Crane180t_", 4.0, 4.0, 3.0),
            ]
            arm_names = ("MB2_Crane180t_Rig_MCH_26",)
        for col_name, obj_pfx, wx, dy, hz in specs:
            ac = bpy.data.collections.new(col_name)
            icol.children.link(ac)
            me = _make_grid_mesh(f"{obj_pfx}Body", wx, dy, hz, 9000)
            me.materials.append(mat)
            o = bpy.data.objects.new(f"{obj_pfx}Body", me)
            ac.objects.link(o)
        for arm_name in arm_names:
            ad = bpy.data.armatures.new(arm_name)
            ao = bpy.data.objects.new(arm_name, ad)
            icol.objects.link(ao)
            bpy.context.view_layer.objects.active = ao
            bpy.ops.object.mode_set(mode="EDIT")
            eb = ad.edit_bones.new("CTRL_Root")
            eb.head = (0, 0, 0)
            eb.tail = (0, 0, 1)
            bpy.ops.object.mode_set(mode="OBJECT")
    elif key == "starbase_rollout_gse_video.blend":
        c1 = bpy.data.collections.new("01_ROLLOUT_GSE_ASSETS")
        c2 = bpy.data.collections.new("02_HIGHWAY4_ENVIRONMENT")
        scene.collection.children.link(c1)
        scene.collection.children.link(c2)
        hwy_me = _make_grid_mesh("Hwy4_Road_Asphalt", 120.0, 12.0, 0.08, 200, min_z=-0.02)
        hwy_me.materials.append(mat)
        hwy = bpy.data.objects.new("Hwy4_Road_Asphalt", hwy_me)
        c2.objects.link(hwy)
        ter_me = _make_grid_mesh("Hwy4_Terrain_Base", 200.0, 100.0, 0.10, 200, min_z=-0.10)
        ter_me.materials.append(mat)
        ter = bpy.data.objects.new("Hwy4_Terrain_Base", ter_me)
        c2.objects.link(ter)
        for name, x in [("GSE_BTS_Body", -22.0), ("GSE_STS_Body", 8.0), ("GSE_RTS_Body", 36.0)]:
            me = _make_grid_mesh(name, 9.5, 9.5, 4.0, 9000, min_z=0.0)
            me.materials.append(mat)
            o = bpy.data.objects.new(name, me)
            o.location = (x, 0.0, 0.06)
            c1.objects.link(o)
        cr_me = _make_grid_mesh("GSE_LR11000_Body", 12.0, 10.0, 40.0, 12000, min_z=0.0)
        cr_me.materials.append(mat)
        cr = bpy.data.objects.new("GSE_LR11000_Body", cr_me)
        cr.location = (-52.0, 24.0, 0.0)
        c1.objects.link(cr)
        arm_d = bpy.data.armatures.new("Rig_Liebherr_LR11350")
        arm_o = bpy.data.objects.new("Rig_Liebherr_LR11350", arm_d)
        arm_o.location = (-52.0, 24.0, 0.0)
        c1.objects.link(arm_o)
        bpy.context.view_layer.objects.active = arm_o
        bpy.ops.object.mode_set(mode="EDIT")
        for bn in ("CTRL_Crane_Slew", "CTRL_Crane_Boom_Luff", "CTRL_Crane_Jib_Luff", "CTRL_Crane_Derrick_Luff", "CTRL_Crane_Hook_Z"):
            eb = arm_d.edit_bones.new(bn)
            eb.head = (0, 0, 0)
            eb.tail = (0, 0, 2)
        bpy.ops.object.mode_set(mode="OBJECT")

    out_path = Path(entry["blend_path"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out_path))

if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:]
    cfg = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    for a in cfg.get("assets", []):
        build_asset(a)
    for m in cfg.get("master_scenes", []):
        build_master_scene(m)
'''


def _build_script_source(spec: AssetSpec) -> str:
    return f'''#!/usr/bin/env python3
"""Deterministic Cinema Hero + WebGL builder for {spec.asset_id}."""
from __future__ import annotations
import argparse
import sys
from pathlib import Path
import bpy
import config_paths
import machinery_pbr_kit
import machinery_geo_utils

ASSET_ID = "{spec.asset_id}"

def build(profile: str = "BOTH"):
    machinery_pbr_kit.configure_agx()
    mat = machinery_pbr_kit.create_pbr_material(
        "MCH_Steel_Primary", metallic=0.95 if profile != "WEBGL" else 0.45, roughness=0.36, profile=profile
    )
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    assert bsdf is not None
    return mat

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", choices=["CINEMA", "WEBGL", "BOTH"], default="BOTH")
    args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    build(args.profile)

if __name__ == "__main__":
    main()
'''


def build_mock_workspace(
    base_tmp_dir: Path,
    max_wave: int = 6,
    build_blends: bool = False,
    blend_asset_ids: Optional[Sequence[str]] = None,
    blender_exe: Path = DEFAULT_BLENDER_EXE,
    touch_placeholder_blends: bool = False,
) -> Path:
    """
    Create a self-contained valid mock workspace in `base_tmp_dir/Noticias/SpaceX/Soporte/SimuladorStarship`.
    Returns the `SimuladorStarship` hub Path.
    """
    spacex_root = base_tmp_dir / "Noticias" / "SpaceX"
    soporte_root = spacex_root / "Soporte"
    hub = soporte_root / "SimuladorStarship"
    hub.mkdir(parents=True, exist_ok=True)

    # 1. .agents/skills/starbase-3d-pipeline/paths.json + validar_glb.py
    skill_dir = hub / ".agents" / "skills" / "starbase-3d-pipeline"
    (skill_dir / "scripts").mkdir(parents=True, exist_ok=True)
    (skill_dir / "scripts" / "validar_glb.py").write_text(_MOCK_VALIDAR_GLB_PY, encoding="utf-8")

    paths_dict = {
        "project_root": str(hub),
        "spacex_episodes_root": str(spacex_root),
        "soporte_root": str(soporte_root),
        "blender_root": str(hub / "Blender"),
        "blender_saves_dir": str(hub / "Blender" / "starbase"),
        "blender_starfactory_dir": str(hub / "Blender" / "starfactory"),
        "blender_masseys_dir": str(hub / "Blender" / "masseys"),
        "blender_florida_dir": str(hub / "Blender" / "florida"),
        "blender_brownsville_dir": str(hub / "Blender" / "brownsville"),
        "simulator_app_dir": str(hub / "web_simulador"),
        "models_root": str(hub / "web_simulador" / "models"),
        "starbase_models_dir": str(hub / "web_simulador" / "models" / "starbase"),
        "manifest_json": str(hub / "web_simulador" / "data" / "starbase_manifest.json"),
        "episode_positions_json": str(hub / "web_simulador" / "data" / "episode_positions.json"),
        "catalog_json": str(hub / "data" / "catalog" / "starbase_elements_catalog.json"),
        "dossiers_dir": str(hub / "data" / "dossiers"),
        "referencias_dir": str(hub / "referencias"),
        "renders_dir": str(hub / "renders"),
        "docs_dir": str(hub / "docs"),
        "docs_block3_dir": str(hub / "docs" / "block3"),
        "seguimiento_dir": str(hub / "seguimiento"),
        "archivo_dir": str(hub / "_archivo"),
        "archived_demo_maplibre_dir": str(hub / "_archivo" / "00_demo_maplibre"),
        "state_json": str(hub / "memory" / "STARBASE_STATE.json"),
        "tweets_db": str(soporte_root / "tweets.db"),
        "twitter_videos_repo": str(hub / "_archivo" / "twitter_repo"),
        "machinery_lib_dir": str(hub / "Blender" / "starbase" / "machinery_library"),
        "machinery_scripts_dir": str(hub / "Blender" / "starbase" / "scripts" / "machinery_library"),
        "machinery_catalog_json": str(hub / "data" / "catalog" / "machinery_b23_s43_catalog.json"),
        "machinery_dossiers_dir": str(hub / "data" / "dossiers" / "machinery"),
        "machinery_state_md": str(hub / "memory" / "MACHINERY_PROJECT_STATE.md"),
        "machinery_qa_previews_dir": str(hub / "Blender" / "starbase" / "machinery_library" / "qa_previews"),
        "machinery_web_models_dir": str(hub / "web_simulador" / "models" / "starbase" / "machinery"),
    }
    (skill_dir / "paths.json").write_text(json.dumps(paths_dict, indent=2), encoding="utf-8")

    # 2. Wave 0 scripts & state
    scripts_dir = hub / "Blender" / "starbase" / "scripts"
    mch_scripts = scripts_dir / "machinery_library"
    mch_scripts.mkdir(parents=True, exist_ok=True)
    (scripts_dir / "config_paths.py").write_text(_MOCK_CONFIG_PATHS_PY, encoding="utf-8")
    (mch_scripts / "machinery_pbr_kit.py").write_text(_MOCK_PBR_KIT_PY, encoding="utf-8")
    (mch_scripts / "machinery_geo_utils.py").write_text(_MOCK_GEO_UTILS_PY, encoding="utf-8")
    (mch_scripts / "audit_machinery_asset.py").write_text(_MOCK_AUDIT_PY, encoding="utf-8")
    (mch_scripts / "machinery_loader.py").write_text(_MOCK_LOADER_PY, encoding="utf-8")

    (hub / "data" / "catalog").mkdir(parents=True, exist_ok=True)
    (hub / "memory").mkdir(parents=True, exist_ok=True)

    catalog_elements = []
    for spec in ASSETS:
        integrated = spec.wave <= max_wave
        catalog_elements.append(
            {
                "asset_id": spec.asset_id,
                "name": spec.name,
                "family": spec.family,
                "w_dir": spec.w_dir,
                "wave": spec.wave,
                "priority": spec.priority,
                "status": "integrated" if integrated else "planned",
                "blend_path": f"Blender/starbase/machinery_library/{spec.w_dir}/{spec.asset_id}.blend",
                "glb_rel_path": f"models/starbase/machinery/{spec.asset_id}.glb",
                "spec_path": f"data/dossiers/machinery/{spec.asset_id}/spec_3d.json",
            }
        )
    (hub / "data" / "catalog" / "machinery_b23_s43_catalog.json").write_text(
        json.dumps({"version": "1.0", "total_assets": len(ASSETS), "assets": catalog_elements}, indent=2),
        encoding="utf-8",
    )
    (hub / "memory" / "MACHINERY_PROJECT_STATE.md").write_text(
        "# MACHINERY PROJECT STATE\n\n- Wave 0: COMPLETE\n"
        + "\n".join(f"- {a.asset_id}: {'DONE' if a.wave <= max_wave else 'PLANNED'}" for a in ASSETS)
        + "\n",
        encoding="utf-8",
    )

    # 3. Assets for waves 1..min(max_wave, 5)
    blend_manifest_assets: List[Dict[str, Any]] = []
    target_blend_set = set(blend_asset_ids) if blend_asset_ids is not None else None

    for spec in ASSETS:
        if spec.wave > max_wave:
            continue
        dossier_dir = hub / "data" / "dossiers" / "machinery" / spec.asset_id
        (dossier_dir / "referencias").mkdir(parents=True, exist_ok=True)
        (dossier_dir / "research_report.md").write_text(
            f"# {spec.name} ({spec.asset_id})\n\n"
            f"Original engineering specification for SpaceX Starbase Booster 23 and Ship 43 manufacturing.\n"
            f"Nominal dimensions (X/Y/Z): {spec.bounding_box_m} m. Standards: ISO-9409-1, AISC structural profiles.\n",
            encoding="utf-8",
        )
        (dossier_dir / "spec_3d.json").write_text(
            json.dumps(make_spec_3d_dict(spec), indent=2), encoding="utf-8"
        )
        write_reference_png(dossier_dir / "referencias" / "ref_01.png")

        (mch_scripts / f"build_{spec.asset_id}.py").write_text(
            _build_script_source(spec), encoding="utf-8"
        )

        wx, dy, hz = spec.bounding_box_m
        write_binary_glb(
            hub / "web_simulador" / "models" / "starbase" / "machinery" / f"{spec.asset_id}.glb",
            bbox_yup=(wx, hz, dy),
            tris=240,
            metallic=0.42,
            roughness=0.45,
            min_y=0.0,
        )
        write_qa_sheet_png(
            hub / "Blender" / "starbase" / "machinery_library" / "qa_previews" / f"{spec.asset_id}_sheet.png",
            label=spec.short_id,
        )

        if build_blends and (target_blend_set is None or spec.asset_id in target_blend_set):
            blend_manifest_assets.append(
                {
                    "asset_id": spec.asset_id,
                    "blend_path": str(hub / "Blender" / "starbase" / "machinery_library" / spec.w_dir / f"{spec.asset_id}.blend"),
                    "bbox": list(spec.bounding_box_m),
                    "tris": spec.tri_budget_b[0] + 500,
                    "rig_type": spec.rig_type,
                    "armature_name": spec.armature_name,
                    "nodes": list(spec.articulated_nodes),
                }
            )
        elif touch_placeholder_blends:
            bp = hub / "Blender" / "starbase" / "machinery_library" / spec.w_dir / f"{spec.asset_id}.blend"
            bp.parent.mkdir(parents=True, exist_ok=True)
            bp.write_bytes(b"BLENDER-v512MOCK" + b"\x00" * 64)

    # 4. Wave 6 Master Scenes, Backups, Web Manifest, Docs, Comparisons
    blend_manifest_masters: List[Dict[str, Any]] = []
    if max_wave >= 6:
        bkp_dir = hub / "_archivo" / "backups_blender"
        bkp_dir.mkdir(parents=True, exist_ok=True)
        for mfile in MASTER_SCENE_FILES:
            stem = Path(mfile).stem
            # Valid Blender binary header signature
            (bkp_dir / f"{stem}_pre_mch.blend").write_bytes(b"BLENDER-v512MOCK_BACKUP" + b"\x00" * 128)

        vid_dir = hub / "Blender" / "starbase" / "video_production"
        vid_dir.mkdir(parents=True, exist_ok=True)
        vid_scripts_dir = hub / "Blender" / "starbase" / "scripts" / "video_production"
        vid_scripts_dir.mkdir(parents=True, exist_ok=True)
        (vid_scripts_dir / "verify_hero_pipeline.py").write_text(_MOCK_VERIFY_HERO_PY, encoding="utf-8")

        comp_dir = hub / "renders" / "2026-12_flota_y_florida" / "comparisons"
        write_qa_sheet_png(comp_dir / "before_after_starfactory.png", label="BEFORE_AFTER")

        # Valid whitelisted audit keyframes
        ak_dir = hub / "renders" / "2026-12_flota_y_florida" / "audit_keyframes"
        write_reference_png(ak_dir / "audit_f0005.png")

        docs_dir = hub / "docs"
        docs_dir.mkdir(parents=True, exist_ok=True)
        tracked_links = [
            hub / "Blender" / "starbase" / "machinery_library",
            hub / "Blender" / "starbase" / "scripts" / "machinery_library",
            hub / "data" / "catalog" / "machinery_b23_s43_catalog.json",
            hub / "data" / "dossiers" / "machinery",
            hub / "memory" / "MACHINERY_PROJECT_STATE.md",
            hub / "web_simulador" / "models" / "starbase" / "machinery",
        ]
        for lp in tracked_links:
            lp.mkdir(parents=True, exist_ok=True) if not lp.suffix else lp.parent.mkdir(parents=True, exist_ok=True)

        doc_lines = ["# Indice de Documentacion\n"]
        for lp in tracked_links:
            doc_lines.append(f"- [{lp.name}]({lp.as_uri()})")
        (docs_dir / "INDICE_DOCUMENTACION.md").write_text("\n".join(doc_lines) + "\n", encoding="utf-8")

        # Web manifest with 27 slots + existing facility + 40 safe machinery entries
        manifest_dir = hub / "web_simulador" / "data"
        manifest_dir.mkdir(parents=True, exist_ok=True)
        slots = [{"id": f"slot_{i:02d}", "lat": 25.997 + i * 0.0001, "lng": -97.155} for i in range(27)]
        elements: List[Dict[str, Any]] = [
            {
                "id": "megabay_1",
                "name": "MegaBay 1",
                "zone": "production_site",
                "category": "buildings",
                "lat": 25.987,
                "lng": -97.186,
                "alt_m": 0.0,
                "heading_deg": 0.0,
                "scale": 1.0,
                "model_url": "models/starbase/production_site/megabay_1.glb",
                "is_vehicle_or_part": False,
                "dimensions_m": {"width_x": 45.0, "depth_y": 45.0, "height_z": 80.0},
                "articulated_nodes": [],
                "glb_exists": True,
                "status": "integrated",
            }
        ]
        machinery_entries: List[Dict[str, Any]] = []
        for spec in ASSETS:
            wx, dy, hz = spec.bounding_box_m
            machinery_entries.append(
                {
                    "id": spec.asset_id,
                    "asset_id": spec.asset_id,
                    "name": spec.name,
                    "zone": "machinery_library",
                    "category": "machinery",
                    "lat": None,
                    "lng": None,
                    "alt_m": 0.0,
                    "heading_deg": 0.0,
                    "scale": 1.0,
                    "model_url": f"models/starbase/machinery/{spec.asset_id}.glb",
                    "is_vehicle_or_part": True,
                    "dimensions_m": {"width_x": wx, "depth_y": dy, "height_z": hz},
                    "articulated_nodes": list(spec.articulated_nodes),
                    "glb_exists": True,
                    "status": "integrated",
                }
            )
        (manifest_dir / "starbase_manifest.json").write_text(
            json.dumps(
                {
                    "version": "1.0.0",
                    "updated_at": "2026-12-12T20:00:00",
                    "slots": slots,
                    "vehicle_models": {},
                    "elements": elements,
                    "machinery": machinery_entries,
                },
                indent=2,
            ),
            encoding="utf-8",
        )

        if build_blends:
            blend_manifest_masters = [
                {"scene_key": "Starfactory_Produccion_Video.blend", "blend_path": str(vid_dir / "Starfactory_Produccion_Video.blend")},
                {"scene_key": "megabay_1.blend", "blend_path": str(hub / "Blender" / "starbase" / "megabay_1.blend")},
                {"scene_key": "megabay_2.blend", "blend_path": str(hub / "Blender" / "starbase" / "megabay_2.blend")},
                {"scene_key": "starbase_rollout_gse_video.blend", "blend_path": str(vid_dir / "starbase_rollout_gse_video.blend")},
            ]
        elif touch_placeholder_blends:
            for mfile in MASTER_SCENE_FILES:
                cand = vid_dir / mfile if "video" in mfile.lower() or "Starfactory" in mfile else hub / "Blender" / "starbase" / mfile
                cand.parent.mkdir(parents=True, exist_ok=True)
                cand.write_bytes(b"BLENDER-v512MOCK" + b"\x00" * 64)

    if build_blends and (blend_manifest_assets or blend_manifest_masters):
        if not blender_exe.is_file():
            raise FileNotFoundError(f"Blender executable required for mock .blend build: {blender_exe}")
        with tempfile.TemporaryDirectory(prefix="mch_mock_bld_") as tmpd:
            td = Path(tmpd)
            cfg_p = td / "cfg.json"
            scr_p = td / "build_mock.py"
            cfg_p.write_text(
                json.dumps({"assets": blend_manifest_assets, "master_scenes": blend_manifest_masters}),
                encoding="utf-8",
            )
            scr_p.write_text(_BATCHED_MOCK_BLENDS_BPY, encoding="utf-8")
            proc = subprocess.run(
                [
                    str(blender_exe),
                    "--background",
                    "--factory-startup",
                    "--python-exit-code",
                    "1",
                    "--python",
                    str(scr_p),
                    "--",
                    str(cfg_p),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=180,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"Mock .blend builder failed:\n{proc.stdout}\n{proc.stderr}")

    return hub


def inject_failure(
    hub: Path,
    kind: str,
    asset_id: str = "MCH_08_robot_6axis_base",
    blender_exe: Path = DEFAULT_BLENDER_EXE,
) -> Path:
    """Inject a single intentional defect into an isolated mock workspace for negative E2E verification."""
    spec = ASSETS_BY_ID[asset_id]
    if kind == "copyright_leak":
        p = hub / "data" / "dossiers" / "machinery" / asset_id / "research_report.md"
        p.write_text(
            p.read_text(encoding="utf-8") + "\nReference model: https://sketchfab.com/models/12345 (CC-BY-NC)\n",
            encoding="utf-8",
        )
        return p

    if kind == "localized_node":
        p = hub / "Blender" / "starbase" / "scripts" / "machinery_library" / f"build_{asset_id}.py"
        p.write_text(
            p.read_text(encoding="utf-8") + '\nbsdf = mat.node_tree.nodes["Principled BSDF"]\n',
            encoding="utf-8",
        )
        return p

    if kind == "localized_node_get":
        p = hub / "Blender" / "starbase" / "scripts" / "machinery_library" / f"build_{asset_id}.py"
        p.write_text(
            p.read_text(encoding="utf-8") + '\nbsdf = mat.node_tree.nodes.get("Principled BSDF")\n',
            encoding="utf-8",
        )
        return p

    if kind == "bare_url":
        p = hub / "data" / "dossiers" / "machinery" / asset_id / "research_report.md"
        p.write_text(
            p.read_text(encoding="utf-8") + "\nReference: sketchfab.com/models/999\n",
            encoding="utf-8",
        )
        return p

    if kind == "glb_high_metallic":
        p = hub / "web_simulador" / "models" / "starbase" / "machinery" / f"{asset_id}.glb"
        wx, dy, hz = spec.bounding_box_m
        return write_binary_glb(p, bbox_yup=(wx, hz, dy), tris=240, metallic=0.51, roughness=0.45)

    if kind == "glb_plus4pct":
        p = hub / "web_simulador" / "models" / "starbase" / "machinery" / f"{asset_id}.glb"
        wx, dy, hz = spec.bounding_box_m
        return write_binary_glb(p, bbox_yup=(wx * 1.04, hz * 1.04, dy * 1.04), tris=240, metallic=0.40, roughness=0.45)

    if kind == "glb_zup_swap":
        p = hub / "web_simulador" / "models" / "starbase" / "machinery" / f"{asset_id}.glb"
        wx, dy, hz = spec.bounding_box_m
        return write_binary_glb(p, bbox_yup=(wx, dy, hz), tris=240, metallic=0.40, roughness=0.45)

    if kind == "glb_low_roughness":
        p = hub / "web_simulador" / "models" / "starbase" / "machinery" / f"{asset_id}.glb"
        wx, dy, hz = spec.bounding_box_m
        return write_binary_glb(p, bbox_yup=(wx, hz, dy), tris=240, metallic=0.40, roughness=0.34)

    if kind == "glb_60000_tris":
        p = hub / "web_simulador" / "models" / "starbase" / "machinery" / f"{asset_id}.glb"
        wx, dy, hz = spec.bounding_box_m
        return write_binary_glb(p, bbox_yup=(wx, hz, dy), tris=60000, metallic=0.40, roughness=0.45)

    if kind == "glb_missing_metallic":
        p = hub / "web_simulador" / "models" / "starbase" / "machinery" / f"{asset_id}.glb"
        wx, dy, hz = spec.bounding_box_m
        return write_binary_glb(p, bbox_yup=(wx, hz, dy), tris=240, metallic=None, roughness=0.45)

    if kind == "png_blank":
        p = hub / "Blender" / "starbase" / "machinery_library" / "qa_previews" / f"{asset_id}_sheet.png"
        return write_qa_sheet_png(p, blank=True)

    if kind == "png_bad_dims":
        p = hub / "Blender" / "starbase" / "machinery_library" / "qa_previews" / f"{asset_id}_sheet.png"
        return write_qa_sheet_png(p, width=1919, height=1080, blank=False)

    if kind == "manifest_unsafe_gps":
        p = hub / "web_simulador" / "data" / "starbase_manifest.json"
        data = json.loads(p.read_text(encoding="utf-8"))
        wx, dy, hz = spec.bounding_box_m
        data.setdefault("elements", []).append(
            {
                "id": asset_id,
                "asset_id": asset_id,
                "name": spec.name,
                "zone": "production_site",
                "category": "machinery",
                "lat": 25.997,
                "lng": -97.155,
                "alt_m": 0.0,
                "heading_deg": 0.0,
                "scale": 1.0,
                "model_url": f"models/starbase/machinery/{asset_id}.glb",
                "is_vehicle_or_part": False,
                "dimensions_m": {"width_x": wx, "depth_y": dy, "height_z": hz},
                "articulated_nodes": list(spec.articulated_nodes),
                "glb_exists": True,
                "status": "integrated",
            }
        )
        p.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return p

    if kind == "residual_frame":
        p = hub / "renders" / "2026-12_flota_y_florida" / "0001.png"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
        return p

    if kind == "residual_frame_in_audit_keyframes":
        p = hub / "renders" / "2026-12_flota_y_florida" / "audit_keyframes" / "0001.png"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
        return p

    if kind == "forbidden_root_folder":
        p = hub.parents[1] / "referencias_forbidden"
        p.mkdir(parents=True, exist_ok=True)
        return p

    if kind == "eoat_z_misaligned":
        blend_p = hub / "Blender" / "starbase" / "machinery_library" / spec.w_dir / f"{asset_id}.blend"
        if not blend_p.is_file():
            raise FileNotFoundError(f"Missing blend for {kind}: {blend_p}")
        expr = (
            f"import sys; sys.dont_write_bytecode = True; import bpy; bpy.ops.wm.open_mainfile(filepath=r'{blend_p}'); "
            "o = bpy.data.objects.get('MCH_09a_stringer_laser_Root') or bpy.data.objects.get('MCH_09a_stringer_laser'); "
            "o.location.z = 0.25 if o else 0.0; "
            f"bpy.ops.wm.save_as_mainfile(filepath=r'{blend_p}')"
        )
        proc = subprocess.run(
            [str(blender_exe), "--background", "--factory-startup", "--python-exit-code", "1", "--python-expr", expr],
            capture_output=True, text=True, timeout=60,
        )
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr)
        return blend_p

    if kind in (
        "blend_z_nonzero",
        "blend_no_uv",
        "blend_zero_uv",
        "blend_dup_mat",
        "blend_unlinked_shader",
        "blend_zero_materials",
        "blend_inverted_normals",
        "blend_negative_scale",
        "blend_inverted_split_edges",
    ):
        blend_p = hub / "Blender" / "starbase" / "machinery_library" / spec.w_dir / f"{asset_id}.blend"
        if not blend_p.is_file():
            raise FileNotFoundError(f"Missing blend for {kind}: {blend_p}")
        mutations = {
            "blend_z_nonzero": (
                "for o in bpy.data.objects:\n"
                "  if o.type == 'MESH': o.location.z += 0.35\n"
            ),
            "blend_no_uv": (
                "for o in bpy.data.objects:\n"
                "  if o.type == 'MESH':\n"
                "    while o.data.uv_layers: o.data.uv_layers.remove(o.data.uv_layers[0])\n"
            ),
            "blend_zero_uv": (
                "for o in bpy.data.objects:\n"
                "  if o.type == 'MESH' and o.data.uv_layers:\n"
                "    uvd = o.data.uv_layers.active.data\n"
                "    for i in range(len(uvd)): uvd[i].uv = (0.0, 0.0)\n"
            ),
            "blend_dup_mat": (
                "m0 = bpy.data.materials[0]\n"
                "mdup = m0.copy(); mdup.name = m0.name + '.001'\n"
                "for o in bpy.data.objects:\n"
                "  if o.type == 'MESH' and o.material_slots: o.material_slots[0].material = mdup\n"
            ),
            "blend_unlinked_shader": (
                "for m in bpy.data.materials:\n"
                "  if m.use_nodes:\n"
                "    for l in list(m.node_tree.links): m.node_tree.links.remove(l)\n"
            ),
            "blend_zero_materials": (
                "for o in bpy.data.objects:\n"
                "  if o.type == 'MESH': o.data.materials.clear()\n"
            ),
            "blend_inverted_normals": (
                "import bmesh\n"
                "for o in bpy.data.objects:\n"
                "  if o.type == 'MESH':\n"
                "    bm = bmesh.new(); bm.from_mesh(o.data)\n"
                "    bmesh.ops.reverse_faces(bm, faces=bm.faces)\n"
                "    bm.to_mesh(o.data); bm.free()\n"
            ),
            "blend_negative_scale": (
                "for o in bpy.data.objects:\n"
                "  if o.type == 'MESH': o.scale = (-1.0, 1.0, 1.0)\n"
            ),
            "blend_inverted_split_edges": (
                "import bmesh\n"
                "for o in bpy.data.objects:\n"
                "  if o.type == 'MESH':\n"
                "    bm = bmesh.new(); bm.from_mesh(o.data)\n"
                "    bmesh.ops.reverse_faces(bm, faces=bm.faces)\n"
                "    bmesh.ops.split_edges(bm, edges=list(bm.edges))\n"
                "    bm.to_mesh(o.data); bm.free()\n"
            ),
        }[kind]
        script = (
            f"import sys; sys.dont_write_bytecode = True\nimport bpy\nbpy.ops.wm.open_mainfile(filepath=r'{blend_p}')\n"
            + mutations
            + f"bpy.ops.wm.save_as_mainfile(filepath=r'{blend_p}')\n"
        )
        proc = subprocess.run(
            [str(blender_exe), "--background", "--factory-startup", "--python-exit-code", "1", "--python-expr", script],
            capture_output=True, text=True, timeout=60,
        )
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr)
        return blend_p

    raise ValueError(f"Unknown failure injection kind: {kind}")
