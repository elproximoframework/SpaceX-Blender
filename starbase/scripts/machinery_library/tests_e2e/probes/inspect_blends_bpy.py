"""Read-only Blender 5.1.2 (Python 3.13) inspector for machinery .blend assets and master scenes.

NEVER calls bpy.ops.render.render() and NEVER modifies or saves any .blend file.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import bmesh
import bpy
from mathutils import Vector

DUP_MAT_RE = re.compile(r"^.+\.\d{3}$")


def _parse_args(argv: List[str]) -> Dict[str, str]:
    if "--" in argv:
        args = argv[argv.index("--") + 1 :]
    else:
        args = []
    out: Dict[str, str] = {}
    i = 0
    while i < len(args):
        key = args[i]
        if key.startswith("--") and i + 1 < len(args):
            out[key[2:]] = args[i + 1]
            i += 2
        else:
            i += 1
    return out


def _closed_component_inverted_normals(
    me: bpy.types.Mesh, world_matrix: Optional[Any] = None
) -> bool:
    """Return True if object has negative-scale mirror, non-contiguous manifold edges,
    closed manifold component with negative signed volume, or inverted open cylindrical shell.
    """
    if world_matrix is not None and float(world_matrix.determinant()) < -1e-9:
        return True
    if len(me.polygons) < 4:
        return False
    bm = bmesh.new()
    try:
        bm.from_mesh(me)
        if not bm.faces:
            return False
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        bm.edges.ensure_lookup_table()
        bm.faces.ensure_lookup_table()

        if any(e.is_manifold and not e.is_contiguous for e in bm.edges):
            return True

        bmesh.ops.triangulate(bm, faces=list(bm.faces))
        bm.edges.ensure_lookup_table()
        bm.faces.ensure_lookup_table()

        visited = set()
        for start_face in bm.faces:
            if start_face.index in visited:
                continue
            comp_faces = []
            stack = [start_face]
            visited.add(start_face.index)
            while stack:
                f = stack.pop()
                comp_faces.append(f)
                for e in f.edges:
                    for lf in e.link_faces:
                        if lf.index not in visited:
                            visited.add(lf.index)
                            stack.append(lf)

            comp_edges = {e for f in comp_faces for e in f.edges}
            if not comp_edges:
                continue
            is_closed = all(len(e.link_faces) == 2 for e in comp_edges)
            if is_closed:
                origin = comp_faces[0].verts[0].co
                ox, oy, oz = float(origin.x), float(origin.y), float(origin.z)
                signed_vol = 0.0
                for f in comp_faces:
                    verts = f.verts
                    if len(verts) < 3:
                        continue
                    p0 = verts[0].co
                    x0, y0, z0 = float(p0.x) - ox, float(p0.y) - oy, float(p0.z) - oz
                    for k in range(1, len(verts) - 1):
                        p1 = verts[k].co
                        p2 = verts[k + 1].co
                        x1, y1, z1 = float(p1.x) - ox, float(p1.y) - oy, float(p1.z) - oz
                        x2, y2, z2 = float(p2.x) - ox, float(p2.y) - oy, float(p2.z) - oz
                        cx = y1 * z2 - z1 * y2
                        cy = z1 * x2 - x1 * z2
                        cz = x1 * y2 - y1 * x2
                        signed_vol += (x0 * cx + y0 * cy + z0 * cz) / 6.0
                if signed_vol < -1e-6:
                    return True
            elif len(comp_faces) >= 8:
                # Open curved shell check (e.g. open cylinder/tube) without false-flagging flat sheets
                total_area = 0.0
                weighted_centroid = Vector((0.0, 0.0, 0.0))
                weighted_normal = Vector((0.0, 0.0, 0.0))
                for f in comp_faces:
                    area = float(f.calc_area())
                    if area <= 1e-12:
                        continue
                    f.normal_update()
                    total_area += area
                    weighted_centroid += f.calc_center_median() * area
                    weighted_normal += f.normal * area
                if total_area > 1e-6 and (weighted_normal.length / total_area) < 0.25:
                    centroid = weighted_centroid / total_area
                    radial_score = 0.0
                    neg_area = 0.0
                    for f in comp_faces:
                        area = float(f.calc_area())
                        if area <= 1e-12:
                            continue
                        dot_val = (f.calc_center_median() - centroid).dot(f.normal)
                        radial_score += area * dot_val
                        if dot_val < 0.0:
                            neg_area += area
                    if (neg_area / total_area) > 0.85 and radial_score < -1e-4 * total_area:
                        return True
        return False
    finally:
        bm.free()


def _eval_mesh_uv_stats(me: bpy.types.Mesh) -> Tuple[int, int]:
    """Return (total_polys, valid_2d_uv_polys) using scale-invariant shoelace area & compactness."""
    n_polys = len(me.polygons)
    if n_polys == 0:
        return (0, 0)
    if len(me.uv_layers) == 0:
        return (n_polys, 0)

    uv_layer_obj = me.uv_layers.active or me.uv_layers[0]
    uv_data = uv_layer_obj.data
    me_loops = me.loops
    me_verts = me.vertices
    valid_polys = 0

    for poly in me.polygons:
        loops = poly.loop_indices
        n_lp = len(loops)
        if n_lp < 3:
            continue
        p_area = float(poly.area)
        verts_3d = [me_verts[me_loops[li].vertex_index].co for li in loops]
        p_perim = sum((verts_3d[(i + 1) % n_lp] - verts_3d[i]).length for i in range(n_lp))
        if p_area <= 1e-18 or p_perim <= 1e-12:
            continue

        uvs = [(float(uv_data[li].uv[0]), float(uv_data[li].uv[1])) for li in loops]
        u0, v0 = uvs[0]
        uv_area2d = 0.5 * abs(
            sum(
                (uvs[i][0] - u0) * (uvs[(i + 1) % n_lp][1] - v0)
                - (uvs[(i + 1) % n_lp][0] - u0) * (uvs[i][1] - v0)
                for i in range(n_lp)
            )
        )
        uv_perim = sum(
            math.hypot(uvs[(i + 1) % n_lp][0] - uvs[i][0], uvs[(i + 1) % n_lp][1] - uvs[i][1])
            for i in range(n_lp)
        )
        p_compact = p_area / max(1e-18, p_perim * p_perim)
        uv_compact = uv_area2d / max(1e-18, uv_perim * uv_perim)
        if (
            uv_compact > 1e-3 * p_compact
            and uv_area2d > max(1e-18, 1e-10 * p_area)
            and uv_perim > 1e-7
        ):
            valid_polys += 1

    return (n_polys, valid_polys)


def _inspect_shader_materials(mesh_objs: List[bpy.types.Object]) -> Tuple[List[str], List[Dict[str, str]]]:
    used_mats = []
    seen = set()
    broken_nodes: List[Dict[str, str]] = []

    for obj in mesh_objs:
        if not obj.material_slots or obj.data is None or len(obj.data.materials) == 0:
            broken_nodes.append(
                {"material": f"<none:{obj.name}>", "reason": f"visible mesh {obj.name!r} has zero material slots"}
            )
            continue
        for idx, slot in enumerate(obj.material_slots):
            mat = slot.material
            if mat is None:
                broken_nodes.append(
                    {
                        "material": f"<empty_slot:{obj.name}[{idx}]>",
                        "reason": f"visible mesh {obj.name!r} has None material slot[{idx}]",
                    }
                )
                continue
            if mat.name not in seen:
                seen.add(mat.name)
                used_mats.append(mat)

    dup_mats = sorted(
        m.name for m in bpy.data.materials if DUP_MAT_RE.match(m.name) and m.users > 0
    )

    for mat in used_mats:
        if not mat.use_nodes or mat.node_tree is None:
            broken_nodes.append({"material": mat.name, "reason": "use_nodes disabled or missing node_tree"})
            continue
        nodes = mat.node_tree.nodes
        outputs = [n for n in nodes if n.type == "OUTPUT_MATERIAL"]
        if not outputs:
            broken_nodes.append({"material": mat.name, "reason": "missing OUTPUT_MATERIAL node"})
            continue
        has_linked_surface = False
        for out_n in outputs:
            surf_in = out_n.inputs.get("Surface")
            if surf_in and surf_in.is_linked:
                has_linked_surface = True
        if not has_linked_surface:
            broken_nodes.append({"material": mat.name, "reason": "OUTPUT_MATERIAL Surface input is unlinked"})

        principled_nodes = [n for n in nodes if n.type == "BSDF_PRINCIPLED"]
        if not principled_nodes:
            broken_nodes.append({"material": mat.name, "reason": "missing BSDF_PRINCIPLED shader node"})
        else:
            for pn in principled_nodes:
                bsdf_out = pn.outputs.get("BSDF")
                if not bsdf_out or not bsdf_out.is_linked:
                    broken_nodes.append({"material": mat.name, "reason": f"BSDF_PRINCIPLED {pn.name!r} output unlinked"})

        for n in nodes:
            if n.type == "TEX_IMAGE" and n.image is None:
                broken_nodes.append({"material": mat.name, "reason": f"TEX_IMAGE {n.name!r} has no image"})

    return dup_mats, broken_nodes


def _eval_meshes_geometry(
    mesh_objs: List[bpy.types.Object], depsgraph: bpy.types.Depsgraph
) -> Tuple[Dict[str, float], int, float, List[str], List[str]]:
    """Single evaluated-depsgraph pass returning (bbox, total_tris, uv_pct, uv_missing, inverted_meshes)."""
    mins = [float("inf"), float("inf"), float("inf")]
    maxs = [float("-inf"), float("-inf"), float("-inf")]
    total_tris = 0
    total_polys = 0
    valid_uv_polys = 0
    uv_ok_meshes = 0
    uv_missing: List[str] = []
    inverted_meshes: List[str] = []

    for obj in mesh_objs:
        eval_obj = obj.evaluated_get(depsgraph)
        me = eval_obj.to_mesh()
        if me is None:
            uv_missing.append(obj.name)
            continue
        try:
            for poly in me.polygons:
                n_v = len(poly.vertices)
                if n_v >= 3:
                    total_tris += n_v - 2
            mw = eval_obj.matrix_world
            if len(me.vertices) > 0:
                for v in me.vertices:
                    wco = mw @ v.co
                    for i in range(3):
                        if wco[i] < mins[i]:
                            mins[i] = wco[i]
                        if wco[i] > maxs[i]:
                            maxs[i] = wco[i]

            obj_polys, obj_valid_uv = _eval_mesh_uv_stats(me)
            total_polys += obj_polys
            valid_uv_polys += obj_valid_uv
            has_uv_layer = len(me.uv_layers) > 0
            obj_uv_ok = has_uv_layer and (obj_polys == 0 or (obj_valid_uv / obj_polys) >= 0.98)
            if obj_uv_ok:
                uv_ok_meshes += 1
            else:
                uv_missing.append(obj.name)

            if _closed_component_inverted_normals(me, world_matrix=mw):
                inverted_meshes.append(obj.name)
        finally:
            eval_obj.to_mesh_clear()

    if mins[0] == float("inf"):
        bbox = {
            "min_x": 0.0,
            "max_x": 0.0,
            "min_y": 0.0,
            "max_y": 0.0,
            "min_z": 0.0,
            "max_z": 0.0,
            "width_x": 0.0,
            "depth_y": 0.0,
            "height_z": 0.0,
        }
    else:
        bbox = {
            "min_x": round(mins[0], 5),
            "max_x": round(maxs[0], 5),
            "min_y": round(mins[1], 5),
            "max_y": round(maxs[1], 5),
            "min_z": round(mins[2], 5),
            "max_z": round(maxs[2], 5),
            "width_x": round(maxs[0] - mins[0], 5),
            "depth_y": round(maxs[1] - mins[1], 5),
            "height_z": round(maxs[2] - mins[2], 5),
        }

    if not mesh_objs:
        uv_pct = 0.0
    else:
        uv_mesh_pct = 100.0 * uv_ok_meshes / len(mesh_objs)
        uv_poly_pct = 100.0 * valid_uv_polys / max(1, total_polys) if total_polys > 0 else uv_mesh_pct
        uv_pct = round(min(uv_mesh_pct, uv_poly_pct), 2)

    return bbox, total_tris, uv_pct, uv_missing, inverted_meshes


def _extract_mch28_piston_radii(
    col_objs: List[bpy.types.Object],
    mesh_objs: List[bpy.types.Object],
    depsgraph: bpy.types.Depsgraph,
) -> List[float]:
    """Detect MCH_28 13 pistons across 13 objects, 26 barrel+rod objects, Armature bones, or merged BMesh."""
    # 1. Named piston/actuator objects deduplicated by quantized (x, y)
    named_xy: Dict[Tuple[float, float], float] = {}
    for o in col_objs:
        lname = o.name.lower()
        if "piston" in lname or "actuator" in lname:
            loc = o.matrix_world.translation
            r = math.hypot(loc.x, loc.y)
            if 0.30 <= r <= 3.00:
                named_xy[(round(loc.x, 2), round(loc.y, 2))] = round(r, 4)
    if len(named_xy) == 13:
        return sorted(named_xy.values())

    # 2. Armature bones matching piston/actuator or located on the 0.81 / 2.17 crowns
    bone_xy: Dict[Tuple[float, float], float] = {}
    for arm in [o for o in col_objs if o.type == "ARMATURE" and o.data]:
        for pb in arm.pose.bones:
            loc = arm.matrix_world @ pb.head
            r = math.hypot(loc.x, loc.y)
            lname = pb.name.lower()
            if (0.30 <= r <= 3.00) and (
                "piston" in lname or "actuator" in lname or "cyl" in lname
                or abs(r - 0.81) <= 0.15 or abs(r - 2.17) <= 0.15
            ):
                bone_xy[(round(loc.x, 2), round(loc.y, 2))] = round(r, 4)
    if len(bone_xy) == 13:
        return sorted(bone_xy.values())

    # 3. Merged BMesh connected components (barrel/rod islands inside meshes)
    bmesh_xy: Dict[Tuple[float, float], float] = {}
    for obj in mesh_objs:
        eval_obj = obj.evaluated_get(depsgraph)
        me = eval_obj.to_mesh()
        if me is None:
            continue
        bm = bmesh.new()
        try:
            bm.from_mesh(me)
            if not bm.faces:
                continue
            bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
            bm.faces.ensure_lookup_table()
            mw = eval_obj.matrix_world
            visited = set()
            for start_f in bm.faces:
                if start_f.index in visited:
                    continue
                comp = []
                stack = [start_f]
                visited.add(start_f.index)
                while stack:
                    f = stack.pop()
                    comp.append(f)
                    for e in f.edges:
                        for lf in e.link_faces:
                            if lf.index not in visited:
                                visited.add(lf.index)
                                stack.append(lf)
                verts = {v for f in comp for v in f.verts}
                if not verts:
                    continue
                wpts = [mw @ v.co for v in verts]
                xs = [p.x for p in wpts]
                ys = [p.y for p in wpts]
                zs = [p.z for p in wpts]
                dx, dy, dz = max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)
                if 0.05 <= dx <= 0.80 and 0.05 <= dy <= 0.80 and dz >= 0.35:
                    cx = 0.5 * (min(xs) + max(xs))
                    cy = 0.5 * (min(ys) + max(ys))
                    r = math.hypot(cx, cy)
                    if abs(r - 0.81) <= 0.20 or abs(r - 2.17) <= 0.20:
                        bmesh_xy[(round(cx, 2), round(cy, 2))] = round(r, 4)
        finally:
            bm.free()
            eval_obj.to_mesh_clear()

    if len(bmesh_xy) == 13:
        return sorted(bmesh_xy.values())

    best = max((named_xy, bone_xy, bmesh_xy), key=len)
    return sorted(best.values())


def inspect_asset_blend(entry: Dict[str, Any]) -> Dict[str, Any]:
    asset_id = entry["asset_id"]
    blend_path = Path(entry["blend_path"])
    if not blend_path.is_file():
        return {"asset_id": asset_id, "exists": False, "blend_path": str(blend_path)}

    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    scene = bpy.context.scene
    scene.frame_set(1)
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()

    expected_col = entry.get("expected_collection", f"ASSET_{asset_id}")
    expected_root = entry.get("expected_root", f"{asset_id}_Root")
    col = bpy.data.collections.get(expected_col)
    root_obj = bpy.data.objects.get(expected_root)

    if col is not None:
        col_objs = list(col.all_objects)
    else:
        col_objs = list(scene.objects)

    mesh_objs = [o for o in col_objs if o.type == "MESH" and not o.hide_render]
    if col is None and not mesh_objs:
        mesh_objs = [o for o in scene.objects if o.type == "MESH" and not o.hide_render]

    bbox, total_tris, uv_pct, uv_missing, inverted_meshes = _eval_meshes_geometry(mesh_objs, depsgraph)
    uv_ok_meshes = len(mesh_objs) - len(uv_missing)
    dup_mats, broken_nodes = _inspect_shader_materials(mesh_objs)

    armatures = []
    all_bone_names: List[str] = []
    for o in col_objs:
        if o.type == "ARMATURE" and o.data:
            bnames = [b.name for b in o.data.bones]
            armatures.append({"name": o.name, "bones": bnames})
            all_bone_names.extend(bnames)

    ctrl_objs = [o.name for o in col_objs if o.name.startswith("CTRL_") or o.name.startswith("MCH_09")]
    col_names = [c.name for c in bpy.data.collections]
    rig_nodes_found = sorted(set(all_bone_names + [o.name for o in col_objs] + col_names))

    # Specialized mechanical inspection hooks for Tier 3 contracts
    extra: Dict[str, Any] = {}
    if asset_id.startswith("MCH_08"):
        sock = bpy.data.objects.get("J6_Flange_Socket") or bpy.data.objects.get("J6_Flange")
        if sock is not None and sock.type == "EMPTY":
            z_axis = (sock.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
            extra["j6_flange"] = {
                "found": True,
                "object": sock.name,
                "world_pos": [round(v, 5) for v in sock.matrix_world.translation],
                "z_axis": [round(v, 5) for v in z_axis],
            }
        else:
            for arm in [o for o in col_objs if o.type == "ARMATURE" and o.data]:
                pose_bone = arm.pose.bones.get("J6_Flange")
                if pose_bone is not None:
                    bone_dir = (arm.matrix_world.to_3x3() @ (pose_bone.tail - pose_bone.head)).normalized()
                    wpos = arm.matrix_world @ pose_bone.head
                    extra["j6_flange"] = {
                        "found": True,
                        "armature": arm.name,
                        "world_pos": [round(v, 5) for v in wpos],
                        "z_axis": [round(v, 5) for v in bone_dir],
                    }
                    break
            if "j6_flange" not in extra:
                extra["j6_flange"] = {"found": False}

    if asset_id.startswith("MCH_09"):
        sub_reports = {}
        for sub_name in (
            "MCH_09a_stringer_laser",
            "MCH_09b_dome_tig_laser",
            "MCH_09c_tps_stud_welder",
            "MCH_09d_tps_vacuum_gripper",
        ):
            sub_col = bpy.data.collections.get(f"ASSET_{sub_name}") or bpy.data.collections.get(sub_name)
            sub_obj = bpy.data.objects.get(f"{sub_name}_Root") or bpy.data.objects.get(sub_name)
            sub_meshes = (
                [o for o in sub_col.all_objects if o.type == "MESH"]
                if sub_col
                else [o for o in col_objs if o.type == "MESH" and sub_name in o.name]
            )
            if sub_meshes:
                sbbox, stris, _, _, _ = _eval_meshes_geometry(sub_meshes, depsgraph)
            else:
                sbbox, stris = ({}, 0)
            sub_reports[sub_name] = {
                "found": (sub_col is not None) or (sub_obj is not None) or bool(sub_meshes),
                "root_loc": [round(v, 5) for v in sub_obj.matrix_world.translation] if sub_obj else None,
                "tris": stris,
                "bbox": sbbox,
            }
        extra["eoat_subs"] = sub_reports

    if asset_id.startswith("MCH_28"):
        radii = _extract_mch28_piston_radii(col_objs, mesh_objs, depsgraph)
        extra["piston_count_objs"] = len(radii)
        extra["piston_radii"] = radii

    return {
        "asset_id": asset_id,
        "exists": True,
        "blend_path": str(blend_path),
        "unit_system": scene.unit_settings.system,
        "scale_length": round(float(scene.unit_settings.scale_length), 5),
        "view_transform": scene.view_settings.view_transform,
        "has_collection": col is not None,
        "has_root_empty": root_obj is not None,
        "root_location": [round(float(v), 5) for v in root_obj.matrix_world.translation] if root_obj else None,
        "world_bbox": bbox,
        "evaluated_tris": total_tris,
        "mesh_count": len(mesh_objs),
        "uv_ok_meshes": uv_ok_meshes,
        "uv_coverage_pct": uv_pct,
        "uv_missing_meshes": uv_missing,
        "dup_materials": dup_mats,
        "broken_shader_nodes": broken_nodes,
        "inverted_normal_meshes": inverted_meshes,
        "armatures": armatures,
        "ctrl_objects": ctrl_objs,
        "rig_nodes_found": rig_nodes_found,
        "extra": extra,
    }


def inspect_master_scene(entry: Dict[str, Any]) -> Dict[str, Any]:
    key = entry["scene_key"]
    blend_path = Path(entry["blend_path"])
    if not blend_path.is_file():
        return {"scene_key": key, "exists": False, "blend_path": str(blend_path)}

    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    scene = bpy.context.scene
    scene.frame_set(1)
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()

    dup_mats = sorted(
        m.name for m in bpy.data.materials if DUP_MAT_RE.match(m.name) and m.users > 0
    )
    armatures = {
        o.name: [b.name for b in o.data.bones]
        for o in bpy.data.objects
        if o.type == "ARMATURE" and o.data
    }

    collections_info: Dict[str, Any] = {}
    for col_name in (
        "SF_MAQUINARIA_FABRICACION_VIDEO",
        "MB1_Interior",
        "MB2_Interior",
        "01_ROLLOUT_GSE_ASSETS",
        "02_HIGHWAY4_ENVIRONMENT",
    ):
        c = bpy.data.collections.get(col_name)
        if c is not None:
            meshes = [o for o in c.all_objects if o.type == "MESH" and not o.hide_render]
            bbox, tris, uv_pct, _, _ = _eval_meshes_geometry(meshes, depsgraph)
            collections_info[col_name] = {
                "object_count": len(c.all_objects),
                "mesh_count": len(meshes),
                "tris": tris,
                "uv_pct": uv_pct,
                "bbox": bbox,
                "object_names": [o.name for o in c.all_objects[:200]],
            }

    asset_collections = [c.name for c in bpy.data.collections if c.name.startswith("ASSET_MCH_")]

    roots = {}
    for rname in ("MB1_Root", "MB2_Root", "gigabay_Root", "SF_Machinery_Root"):
        robj = bpy.data.objects.get(rname)
        if robj is not None:
            roots[rname] = [round(float(v), 4) for v in robj.matrix_world.translation]

    stations = {}
    for st_prefix in ("ST01", "ST02", "ST03", "ST04", "ST05", "ST06"):
        st_col = next((c for c in bpy.data.collections if c.name.startswith(st_prefix)), None)
        if st_col is not None:
            st_meshes = [o for o in st_col.all_objects if o.type == "MESH"]
        else:
            st_meshes = [o for o in scene.objects if o.type == "MESH" and o.name.startswith(st_prefix)]
        if st_meshes:
            sbbox, stris, suv_pct, _, _ = _eval_meshes_geometry(st_meshes, depsgraph)
            stations[st_prefix] = {
                "mesh_count": len(st_meshes),
                "tris": stris,
                "uv_pct": suv_pct,
                "bbox": sbbox,
            }

    gse_objects = {}
    for gname in (
        "Hwy4_Road_Asphalt",
        "Hwy4_Terrain_Base",
        "GSE_Liebherr_LR11350",
        "Rig_Liebherr_LR11350",
        "GSE_Booster_Transport_Stand_SPMT",
        "GSE_Ship_Transport_Stand_SPMT",
        "GSE_Barrel_Transport_Rack_SPMT",
        "MB1_Robotic_Welder_Mast_L",
        "MB1_Robotic_Welder_Mast_R",
        "MB1_Crane_200t_Trolley",
        "MB2_Crane_180t_Trolley",
    ):
        gobj = bpy.data.objects.get(gname)
        if gobj is not None:
            info: Dict[str, Any] = {
                "type": gobj.type,
                "location": [round(float(v), 4) for v in gobj.matrix_world.translation],
            }
            if gobj.type == "MESH":
                gbbox, gtris, _, _, _ = _eval_meshes_geometry([gobj], depsgraph)
                info["tris"] = gtris
                info["bbox"] = gbbox
            gse_objects[gname] = info

    hero_prefixes: Dict[str, Any] = {}
    for pfx in (
        "MB1_Welder_L_",
        "MB1_Welder_R_",
        "MB1_Crane200t_",
        "MB1_Crane110t_",
        "MB2_Crane180t_",
        "MB2_Cell4_TT_",
        "GSE_BTS_",
        "GSE_STS_",
        "GSE_RTS_",
        "GSE_LR11000_",
    ):
        pmeshes = [o for o in scene.objects if o.type == "MESH" and not o.hide_render and o.name.startswith(pfx)]
        if pmeshes:
            pbbox, ptris, puv, _, _ = _eval_meshes_geometry(pmeshes, depsgraph)
            hero_prefixes[pfx] = {
                "mesh_count": len(pmeshes),
                "tris": ptris,
                "uv_pct": puv,
                "min_z": pbbox["min_z"],
                "max_z": pbbox["max_z"],
                "bbox": pbbox,
            }

    return {
        "scene_key": key,
        "exists": True,
        "blend_path": str(blend_path),
        "total_objects": len(bpy.data.objects),
        "dup_materials": dup_mats,
        "armatures": armatures,
        "collections": collections_info,
        "asset_collections": asset_collections,
        "roots": roots,
        "stations": stations,
        "key_objects": gse_objects,
        "hero_prefixes": hero_prefixes,
    }


def main() -> None:
    args = _parse_args(sys.argv)
    manifest_path = Path(args["manifest-json"])
    out_path = Path(args["out-json"])
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))

    results: Dict[str, Any] = {"assets": {}, "master_scenes": {}}
    for entry in manifest.get("assets", []):
        res = inspect_asset_blend(entry)
        results["assets"][entry["asset_id"]] = res

    for entry in manifest.get("master_scenes", []):
        res = inspect_master_scene(entry)
        results["master_scenes"][entry["scene_key"]] = res

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
