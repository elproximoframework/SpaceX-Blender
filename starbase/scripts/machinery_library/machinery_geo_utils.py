#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
machinery_geo_utils.py
======================
Constructores paramétricos 100% originales en Python/BMesh para Blender 5.1.2.

Reglas cumplidas:
- Cero dependencias de modelos externos o `bpy.ops` en modo Edición de malla.
- Escala métrica 1:1 Z-up, colección `ASSET_<ID>`, nodo raíz `<ID>_Root` en `(0, 0, 0)`
  y base apoyada exactamente en `Z = 0.000 m`.
- Despliegue UV puro en BMesh (`apply_box_uv`, `apply_cylindrical_uv`, `apply_polar_uv`,
  `ensure_mesh_uvs`) garantizando cobertura >= 98% sin áreas degeneradas.
- Normales recalculadas por componente cerrado antes de dividir aristas vivas.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import math
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import bmesh
import bpy
from mathutils import Euler, Matrix, Quaternion, Vector

_UP_Z = Vector((0.0, 0.0, 1.0))
_ALT_X = Vector((1.0, 0.0, 0.0))


def _ortho_basis(axis_vec: Sequence[float]) -> Tuple[Vector, Vector, Vector]:
    """Devuelve base ortonormal derecha (u, v, w) donde w es axis_vec normalizado."""
    w = Vector(axis_vec)
    if w.length < 1e-8:
        w = Vector((0.0, 0.0, 1.0))
    else:
        w.normalize()
    ref = _ALT_X if abs(w.dot(_UP_Z)) > 0.92 else _UP_Z
    u = ref.cross(w)
    if u.length < 1e-8:
        u = Vector((0.0, 1.0, 0.0)).cross(w)
    u.normalize()
    v = w.cross(u).normalized()
    return u, v, w


def _set_faces_mat(faces: Iterable[bmesh.types.BMFace], mat_idx: int) -> List[bmesh.types.BMFace]:
    out = list(faces)
    for f in out:
        f.material_index = mat_idx
        f.smooth = True
    return out


def _recalc_part_normals(bm: bmesh.types.BMesh, faces: Sequence[bmesh.types.BMFace]) -> None:
    if faces:
        bmesh.ops.recalc_face_normals(bm, faces=list(faces))


# ==============================================================================
# ESCENA, JERARQUÍA, GROUNDING Y RIGGING
# ==============================================================================


def setup_metric_scene(clear_scene: bool = False) -> bpy.types.Scene:
    """Configura la escena en sistema métrico 1:1 (Z-up) y Color Management AgX."""
    if clear_scene:
        bpy.ops.wm.read_factory_settings(use_empty=True)

    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    if hasattr(scene.unit_settings, "length_unit"):
        scene.unit_settings.length_unit = "METERS"

    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
        scene.view_settings.exposure = 0.0
    except Exception:
        pass
    return scene


def ensure_collection(
    name: str, parent: Optional[bpy.types.Collection] = None
) -> bpy.types.Collection:
    """Crea o recupera una colección y la enlaza bajo `parent` o la escena."""
    coll = bpy.data.collections.get(name)
    if coll is None:
        coll = bpy.data.collections.new(name)
    target_parent = parent if parent is not None else bpy.context.scene.collection
    if coll.name not in target_parent.children:
        target_parent.children.link(coll)
    return coll


def create_asset_hierarchy(
    asset_id: str,
    clear_existing: bool = False,
) -> Tuple[bpy.types.Collection, bpy.types.Object]:
    """Crea colección `ASSET_<asset_id>` y Empty raíz `<asset_id>_Root` en `(0, 0, 0)`."""
    if clear_existing:
        setup_metric_scene(clear_scene=True)

    coll_name = f"ASSET_{asset_id}"
    root_name = f"{asset_id}_Root"
    coll = ensure_collection(coll_name)

    root_obj = bpy.data.objects.get(root_name)
    if root_obj is None:
        root_obj = bpy.data.objects.new(root_name, None)
        root_obj.empty_display_type = "PLAIN_AXES"
        root_obj.empty_display_size = 0.6
        coll.objects.link(root_obj)
    else:
        if root_obj.name not in coll.objects:
            coll.objects.link(root_obj)

    root_obj.location = (0.0, 0.0, 0.0)
    root_obj.rotation_euler = (0.0, 0.0, 0.0)
    root_obj.scale = (1.0, 1.0, 1.0)
    return coll, root_obj


def create_ctrl_empty(
    name: str,
    location: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    coll: Optional[bpy.types.Collection] = None,
    parent: Optional[bpy.types.Object] = None,
    display_type: str = "ARROWS",
    size: float = 0.35,
) -> bpy.types.Object:
    """Crea o actualiza un Empty controlador `CTRL_*` o socket."""
    obj = bpy.data.objects.get(name)
    if obj is None:
        obj = bpy.data.objects.new(name, None)
    obj.empty_display_type = display_type
    obj.empty_display_size = size
    target_coll = coll if coll is not None else bpy.context.scene.collection
    if obj.name not in target_coll.objects:
        target_coll.objects.link(obj)
    if parent is not None:
        obj.parent = parent
        obj.matrix_parent_inverse = Matrix.Identity(4)
    obj.location = tuple(location)
    return obj


def create_armature_rig(
    armature_name: str,
    bones_spec: List[Dict[str, object]],
    coll: bpy.types.Collection,
    parent: Optional[bpy.types.Object] = None,
    location: Tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> bpy.types.Object:
    """Construye un Armature con huesos, jerarquía y límites cinemáticos en Pose Mode."""
    arm_data = bpy.data.armatures.new(armature_name)
    arm_data.display_type = "OCTAHEDRAL"
    arm_obj = bpy.data.objects.new(armature_name, arm_data)
    coll.objects.link(arm_obj)
    if parent is not None:
        arm_obj.parent = parent
        arm_obj.matrix_parent_inverse = Matrix.Identity(4)
    arm_obj.location = tuple(location)

    view_layer = bpy.context.view_layer
    for o in view_layer.objects:
        o.select_set(False)
    arm_obj.select_set(True)
    view_layer.objects.active = arm_obj

    bpy.ops.object.mode_set(mode="EDIT")
    try:
        ebones = arm_data.edit_bones
        created: Dict[str, bpy.types.EditBone] = {}
        for spec in bones_spec:
            bname = str(spec["name"])
            eb = ebones.new(bname)
            eb.head = Vector(spec["head"])
            tail_v = Vector(spec["tail"])
            if (tail_v - eb.head).length < 1e-4:
                tail_v = eb.head + Vector((0.0, 0.0, 0.1))
            eb.tail = tail_v
            if "roll_deg" in spec and spec["roll_deg"] is not None:
                eb.roll = math.radians(float(spec["roll_deg"]))
            eb.use_deform = bool(spec.get("use_deform", True))
            created[bname] = eb

        for spec in bones_spec:
            p_name = spec.get("parent")
            if p_name and str(p_name) in created:
                eb = created[str(spec["name"])]
                eb.parent = created[str(p_name)]
                eb.use_connect = bool(spec.get("use_connect", False))
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")

    # Límites de rotación / traslación en Pose Mode
    for spec in bones_spec:
        pb = arm_obj.pose.bones.get(str(spec["name"]))
        if pb is None:
            continue
        pb.rotation_mode = "XYZ"
        rot_limits = spec.get("rot_limits_deg")
        if isinstance(rot_limits, dict):
            con = pb.constraints.new(type="LIMIT_ROTATION")
            con.owner_space = "LOCAL"
            for ax in ("x", "y", "z"):
                if ax in rot_limits and rot_limits[ax] is not None:
                    lo, hi = rot_limits[ax]
                    setattr(con, f"use_limit_{ax}", True)
                    setattr(con, f"min_{ax}", math.radians(float(lo)))
                    setattr(con, f"max_{ax}", math.radians(float(hi)))
        loc_limits = spec.get("loc_limits_m")
        if isinstance(loc_limits, dict):
            con = pb.constraints.new(type="LIMIT_LOCATION")
            con.owner_space = "LOCAL"
            for ax in ("x", "y", "z"):
                if ax in loc_limits and loc_limits[ax] is not None:
                    lo, hi = loc_limits[ax]
                    setattr(con, f"use_min_{ax}", True)
                    setattr(con, f"use_max_{ax}", True)
                    setattr(con, f"min_{ax}", float(lo))
                    setattr(con, f"max_{ax}", float(hi))

    return arm_obj


def bind_object_to_bone(
    obj: bpy.types.Object,
    armature_obj: bpy.types.Object,
    bone_name: str,
) -> None:
    """Vincula rígidamente `obj` a un hueso del Armature sin deriva de matriz inversa."""
    obj.parent = armature_obj
    obj.parent_type = "BONE"
    obj.parent_bone = bone_name
    obj.matrix_parent_inverse = Matrix.Identity(4)


def _iter_mesh_descendants(root_obj: bpy.types.Object) -> List[bpy.types.Object]:
    meshes: List[bpy.types.Object] = []
    stack = [root_obj]
    visited = set()
    while stack:
        cur = stack.pop()
        if cur.name in visited:
            continue
        visited.add(cur.name)
        if cur.type == "MESH" and not cur.hide_viewport:
            meshes.append(cur)
        stack.extend(cur.children)
    return meshes


def compute_hierarchy_bounds(root_obj: bpy.types.Object) -> Dict[str, Tuple[float, float, float]]:
    """Calcula la envolvente mundial evaluada bajo `root_obj`."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    depsgraph.update()

    meshes = _iter_mesh_descendants(root_obj)
    if not meshes:
        return {
            "min": (0.0, 0.0, 0.0),
            "max": (0.0, 0.0, 0.0),
            "size": (0.0, 0.0, 0.0),
            "center": (0.0, 0.0, 0.0),
        }

    mn = [float("inf"), float("inf"), float("inf")]
    mx = [float("-inf"), float("-inf"), float("-inf")]

    for obj in meshes:
        eval_obj = obj.evaluated_get(depsgraph)
        me = eval_obj.to_mesh()
        try:
            mw = eval_obj.matrix_world
            for v in me.vertices:
                wv = mw @ v.co
                for i in range(3):
                    if wv[i] < mn[i]:
                        mn[i] = wv[i]
                    if wv[i] > mx[i]:
                        mx[i] = wv[i]
        finally:
            eval_obj.to_mesh_clear()

    if mn[0] == float("inf"):
        return {
            "min": (0.0, 0.0, 0.0),
            "max": (0.0, 0.0, 0.0),
            "size": (0.0, 0.0, 0.0),
            "center": (0.0, 0.0, 0.0),
        }

    size = (mx[0] - mn[0], mx[1] - mn[1], mx[2] - mn[2])
    center = (0.5 * (mn[0] + mx[0]), 0.5 * (mn[1] + mx[1]), 0.5 * (mn[2] + mx[2]))
    return {
        "min": (mn[0], mn[1], mn[2]),
        "max": (mx[0], mx[1], mx[2]),
        "size": size,
        "center": center,
    }


def ground_asset_to_z0(
    root_obj: bpy.types.Object,
    tolerance: float = 1e-4,
) -> float:
    """Desplaza los hijos directos de `root_obj` manteniendo `root_obj` en `(0, 0, 0)`
    para que el `min_z` mundial quede exactamente en `0.000 m`. Devuelve el desplazamiento aplicado."""
    root_obj.location = (0.0, 0.0, 0.0)
    bpy.context.view_layer.update()
    bounds = compute_hierarchy_bounds(root_obj)
    min_z = bounds["min"][2]
    if abs(min_z) <= tolerance:
        return 0.0

    dz = -min_z
    for child in root_obj.children:
        child.location.z += dz
    bpy.context.view_layer.update()
    return dz


# ==============================================================================
# BISELES, UV EN BMESH Y FINALIZACIÓN A OBJETO
# ==============================================================================


def auto_bevel_bmesh(
    bm: bmesh.types.BMesh,
    width: float = 0.006,
    segments: int = 2,
    angle_limit_deg: float = 30.0,
    clamp_overlap: bool = True,
) -> int:
    """Bisela aristas con ángulo diedro >= angle_limit_deg usando bmesh.ops.bevel."""
    if width <= 0.0 or not bm.edges:
        return 0
    thresh = math.radians(angle_limit_deg)
    target_edges = [
        e for e in bm.edges
        if len(e.link_faces) == 2 and e.calc_face_angle(0.0) >= thresh
    ]
    if not target_edges:
        return 0
    bmesh.ops.bevel(
        bm,
        geom=target_edges,
        offset=float(width),
        offset_type="OFFSET",
        segments=max(1, int(segments)),
        profile=0.5,
        affect="EDGES",
        clamp_overlap=clamp_overlap,
    )
    return len(target_edges)


def _quad_uv_is_simple(uvs: Sequence[Sequence[float]]) -> bool:
    """Comprueba con invariancia a escala y desplazamiento al origen que un quad UV no sea bowtie."""
    if len(uvs) != 4:
        return True
    u0, v0 = float(uvs[0][0]), float(uvs[0][1])
    p1x, p1y = float(uvs[1][0]) - u0, float(uvs[1][1]) - v0
    p2x, p2y = float(uvs[2][0]) - u0, float(uvs[2][1]) - v0
    p3x, p3y = float(uvs[3][0]) - u0, float(uvs[3][1]) - v0
    c012 = p1x * p2y - p1y * p2x
    c023 = p2x * p3y - p2y * p3x
    if (c012 > 0.0 and c023 > 0.0) or (c012 < 0.0 and c023 < 0.0):
        return True
    c123 = (p2x - p1x) * (p3y - p1y) - (p2y - p1y) * (p3x - p1x)
    c130 = (p3x - p1x) * (-p1y) - (p3y - p1y) * (-p1x)
    return (c123 > 0.0 and c130 > 0.0) or (c123 < 0.0 and c130 < 0.0)


def _ensure_face_nondegenerate_uv(
    face: bmesh.types.BMFace,
    uv_layer: bmesh.types.BMLayerItem,
    scale: float,
    offset: Tuple[float, float] = (0.0, 0.0),
) -> None:
    """Proyecta sobre el plano tangente de la cara si la proyección primaria tiene área UV degenerada o sliver 1D."""
    uvs = [lp[uv_layer].uv for lp in face.loops]
    n = len(uvs)
    if not uvs or n < 3:
        return
    face_area = float(face.calc_area())
    face_perim = sum(
        (face.loops[(i + 1) % n].vert.co - face.loops[i].vert.co).length
        for i in range(n)
    )
    if face_area <= 1e-18 or face_perim <= 1e-12:
        return
    s = float(scale) if scale != 0.0 else 1.0
    du = max(p.x for p in uvs) - min(p.x for p in uvs)
    dv = max(p.y for p in uvs) - min(p.y for p in uvs)
    u0, v0 = float(uvs[0].x), float(uvs[0].y)
    uv_area2d = 0.5 * abs(
        sum(
            (float(uvs[i].x) - u0) * (float(uvs[(i + 1) % n].y) - v0)
            - (float(uvs[(i + 1) % n].x) - u0) * (float(uvs[i].y) - v0)
            for i in range(n)
        )
    )
    uv_perim = sum(
        math.hypot(
            float(uvs[(i + 1) % n].x) - float(uvs[i].x),
            float(uvs[(i + 1) % n].y) - float(uvs[i].y),
        )
        for i in range(n)
    )
    max_edge_scale = 0.0
    for i in range(n):
        p_edge_len = (face.loops[(i + 1) % n].vert.co - face.loops[i].vert.co).length
        if p_edge_len > 1e-12:
            u_edge_len = math.hypot(
                float(uvs[(i + 1) % n].x) - float(uvs[i].x),
                float(uvs[(i + 1) % n].y) - float(uvs[i].y),
            )
            edge_scale = u_edge_len / p_edge_len
            if edge_scale > max_edge_scale:
                max_edge_scale = edge_scale
    p_compact = face_area / max(1e-18, face_perim * face_perim)
    uv_compact = uv_area2d / max(1e-18, uv_perim * uv_perim)
    uv_jac_iso = (
        (uv_area2d / face_area) / max(1e-36, max_edge_scale * max_edge_scale)
        if max_edge_scale > 1e-18
        else 0.0
    )
    expected_uv_area = max(1e-18, face_area * (s * s))
    area_thresh = max(1e-18, 1e-3 * expected_uv_area, 2e-10 * face_area)
    quad_ok = _quad_uv_is_simple(uvs) if n == 4 else True
    if (
        quad_ok
        and du * dv > area_thresh
        and uv_area2d > area_thresh
        and uv_compact > 1e-3 * p_compact
        and uv_jac_iso > 1e-3
        and uv_perim > 1e-7
    ):
        return

    if face.normal.length < 1e-8:
        face.normal_update()
    best_e = Vector((0.0, 0.0, 0.0))
    for edge in face.edges:
        ev = edge.verts[1].co - edge.verts[0].co
        if ev.length > best_e.length:
            best_e = ev
    if best_e.length > 1e-8:
        t1 = best_e.normalized()
        t2 = face.normal.cross(t1)
        if t2.length < 1e-8:
            _, t2, _ = _ortho_basis(t1)
        else:
            t2.normalize()
        ox, oy = float(offset[0]), float(offset[1])
        for lp in face.loops:
            co = lp.vert.co
            lp[uv_layer].uv = (co.dot(t1) * s + ox, co.dot(t2) * s + oy)


def apply_box_uv(
    bm: bmesh.types.BMesh,
    scale: float = 1.0,
    offset: Tuple[float, float] = (0.0, 0.0),
) -> None:
    """Proyección UV triplanar por cara en BMesh puro (sin modo Edición)."""
    uv_layer = bm.loops.layers.uv.verify()
    s = float(scale) if scale != 0.0 else 1.0
    ox, oy = float(offset[0]), float(offset[1])

    for face in bm.faces:
        n = face.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in face.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                u, v = co.x, co.y
            elif ax >= ay and ax >= az:
                u, v = co.y, co.z
            else:
                u, v = co.x, co.z
            loop[uv_layer].uv = (u * s + ox, v * s + oy)

        # Garantizar área UV no degenerada si la cara es casi perpendicular al eje dominante
        _ensure_face_nondegenerate_uv(face, uv_layer, s, offset=(ox, oy))


def apply_cylindrical_uv(
    bm: bmesh.types.BMesh,
    axis: str = "Z",
    radius_ref: float = 1.0,
    scale: float = 1.0,
) -> None:
    """Proyección UV cilíndrica continua alrededor del eje especificado."""
    uv_layer = bm.loops.layers.uv.verify()
    ax = axis.upper()
    circ = 2.0 * math.pi * max(radius_ref, 0.1)
    s = float(scale) if scale != 0.0 else 1.0

    for face in bm.faces:
        # Tapas planas usan proyección planar para evitar estiramiento radial
        n = face.normal
        is_cap = (
            (ax == "Z" and abs(n.z) > 0.85)
            or (ax == "X" and abs(n.x) > 0.85)
            or (ax == "Y" and abs(n.y) > 0.85)
        )
        raw_us: List[float] = []
        raw_vs: List[float] = []
        for loop in face.loops:
            co = loop.vert.co
            if ax == "X":
                a, b, h = co.y, co.z, co.x
            elif ax == "Y":
                a, b, h = co.x, co.z, co.y
            else:
                a, b, h = co.x, co.y, co.z
            if is_cap:
                raw_us.append(a * s)
                raw_vs.append(b * s)
            else:
                ang = math.atan2(b, a)
                raw_us.append(((ang + math.pi) / (2.0 * math.pi)) * circ * s)
                raw_vs.append(h * s)

        if not is_cap and raw_us and (max(raw_us) - min(raw_us)) > 0.5 * circ * abs(s):
            # Desenvolver costura atan2 en caras que cruzan -pi/+pi
            mid = 0.5 * circ * s
            if s >= 0.0:
                raw_us = [u + circ * s if u < mid else u for u in raw_us]
            else:
                raw_us = [u + circ * s if u > mid else u for u in raw_us]

        for loop, u, v in zip(face.loops, raw_us, raw_vs):
            loop[uv_layer].uv = (u, v)

        _ensure_face_nondegenerate_uv(face, uv_layer, s)


def apply_polar_uv(bm: bmesh.types.BMesh, scale: float = 1.0) -> None:
    """Proyección UV polar XY (ideal para domos, discos y mesas rotativas)."""
    uv_layer = bm.loops.layers.uv.verify()
    s = float(scale) if scale != 0.0 else 1.0
    ox, oy = (0.5, 0.5) if abs(s) >= 1e-3 else (0.0, 0.0)
    for face in bm.faces:
        for loop in face.loops:
            co = loop.vert.co
            loop[uv_layer].uv = (co.x * s + ox, co.y * s + oy)
        _ensure_face_nondegenerate_uv(face, uv_layer, s, offset=(ox, oy))


def ensure_mesh_uvs(
    obj: bpy.types.Object,
    method: str = "BOX",
    scale: float = 1.0,
) -> float:
    """Asegura capa UV en `obj.data` y devuelve % [0..100] de caras con área UV válida."""
    if obj.type != "MESH" or obj.data is None:
        return 100.0
    mesh: bpy.types.Mesh = obj.data
    if len(mesh.polygons) == 0:
        if len(mesh.uv_layers) == 0:
            mesh.uv_layers.new(name="UVMap")
        return 100.0

    s = float(scale) if scale != 0.0 else 1.0
    s2 = s * s

    def _measure_pct() -> float:
        if len(mesh.uv_layers) == 0:
            return 0.0
        uv_layer_obj = mesh.uv_layers.active or mesh.uv_layers[0]
        uv_data = uv_layer_obj.data
        me_loops = mesh.loops
        me_verts = mesh.vertices
        valid = 0
        for poly in mesh.polygons:
            loops = poly.loop_indices
            n = len(loops)
            if n < 3:
                continue
            p_area = float(poly.area)
            verts_3d = [me_verts[me_loops[li].vertex_index].co for li in loops]
            p_perim = sum(
                (verts_3d[(i + 1) % n] - verts_3d[i]).length
                for i in range(n)
            )
            if p_area <= 1e-18 or p_perim <= 1e-12:
                continue
            uvs = [(float(uv_data[li].uv[0]), float(uv_data[li].uv[1])) for li in loops]
            u0, v0 = uvs[0]
            uv_area2d = 0.5 * abs(
                sum(
                    (uvs[i][0] - u0) * (uvs[(i + 1) % n][1] - v0)
                    - (uvs[(i + 1) % n][0] - u0) * (uvs[i][1] - v0)
                    for i in range(n)
                )
            )
            uv_perim = sum(
                math.hypot(
                    uvs[(i + 1) % n][0] - uvs[i][0],
                    uvs[(i + 1) % n][1] - uvs[i][1],
                )
                for i in range(n)
            )
            max_edge_scale = 0.0
            for i in range(n):
                p_edge_len = (verts_3d[(i + 1) % n] - verts_3d[i]).length
                if p_edge_len > 1e-12:
                    u_edge_len = math.hypot(
                        uvs[(i + 1) % n][0] - uvs[i][0],
                        uvs[(i + 1) % n][1] - uvs[i][1],
                    )
                    edge_scale = u_edge_len / p_edge_len
                    if edge_scale > max_edge_scale:
                        max_edge_scale = edge_scale
            p_compact = p_area / max(1e-18, p_perim * p_perim)
            uv_compact = uv_area2d / max(1e-18, uv_perim * uv_perim)
            uv_jac_iso = (
                (uv_area2d / p_area) / max(1e-36, max_edge_scale * max_edge_scale)
                if max_edge_scale > 1e-18
                else 0.0
            )
            area_thresh = max(1e-18, 1e-4 * p_area * s2, 1e-10 * p_area)
            quad_ok = _quad_uv_is_simple(uvs) if n == 4 else True
            if (
                quad_ok
                and uv_area2d > area_thresh
                and uv_compact > 1e-3 * p_compact
                and uv_jac_iso > 1e-3
                and uv_perim > 1e-7
            ):
                valid += 1
        return 100.0 * valid / len(mesh.polygons)

    if len(mesh.uv_layers) > 0:
        initial_pct = _measure_pct()
        if initial_pct >= 98.0:
            return initial_pct

    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        m_upper = method.upper()
        if m_upper == "CYL":
            apply_cylindrical_uv(bm, scale=scale)
        elif m_upper == "POLAR":
            apply_polar_uv(bm, scale=scale)
        else:
            apply_box_uv(bm, scale=scale)
        bm.to_mesh(mesh)
        mesh.update()
    finally:
        bm.free()

    return _measure_pct()


def finish_bmesh_to_object(
    name: str,
    bm: bmesh.types.BMesh,
    materials: Optional[Sequence[bpy.types.Material] | bpy.types.Material],
    coll: bpy.types.Collection,
    parent: Optional[bpy.types.Object] = None,
    location: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    rot_euler: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    bevel_width: float = 0.0,
    bevel_segments: int = 2,
    bevel_angle_deg: float = 32.0,
    sharp_angle_deg: Optional[float] = 35.0,
    uv_mode: str = "BOX",
    uv_scale: float = 1.0,
    smooth: bool = True,
    free_bm: bool = True,
) -> bpy.types.Object:
    """Finaliza un BMesh en un Object con materiales, normales, UVs y aristas vivas."""
    try:
        if bevel_width > 0.0:
            auto_bevel_bmesh(
                bm,
                width=bevel_width,
                segments=bevel_segments,
                angle_limit_deg=bevel_angle_deg,
            )

        bm.normal_update()
        if bm.faces:
            # Dividir en componentes conectados para recalcular normales sin romper tubos huecos
            visited = set()
            for f in bm.faces:
                if f in visited:
                    continue
                comp: List[bmesh.types.BMFace] = []
                q = [f]
                visited.add(f)
                while q:
                    cur = q.pop()
                    comp.append(cur)
                    for e in cur.edges:
                        for lf in e.link_faces:
                            if lf not in visited:
                                visited.add(lf)
                                q.append(lf)
                bmesh.ops.recalc_face_normals(bm, faces=comp)

        uv_upper = uv_mode.upper()
        if uv_upper == "BOX":
            apply_box_uv(bm, scale=uv_scale)
        elif uv_upper == "CYL":
            apply_cylindrical_uv(bm, scale=uv_scale)
        elif uv_upper == "POLAR":
            apply_polar_uv(bm, scale=uv_scale)
        elif len(bm.loops.layers.uv) == 0:
            apply_box_uv(bm, scale=uv_scale)

        if sharp_angle_deg is not None and bm.edges:
            thresh = math.radians(sharp_angle_deg)
            sharp_edges = [
                e for e in bm.edges
                if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > thresh
            ]
            if sharp_edges:
                bmesh.ops.split_edges(bm, edges=sharp_edges)

        for f in bm.faces:
            f.smooth = smooth

        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        mesh.update()

        if materials is not None:
            if isinstance(materials, bpy.types.Material):
                mesh.materials.append(materials)
            else:
                for m in materials:
                    mesh.materials.append(m)

        obj = bpy.data.objects.new(name, mesh)
        coll.objects.link(obj)
        if parent is not None:
            obj.parent = parent
            obj.matrix_parent_inverse = Matrix.Identity(4)
        obj.location = tuple(location)
        obj.rotation_euler = tuple(rot_euler)
        return obj
    finally:
        if free_bm:
            bm.free()


# ==============================================================================
# CONSTRUCTORES PARAMÉTRICOS MECÁNICOS Y ESTRUCTURALES (BMESH PURO)
# ==============================================================================


def _transform_verts(
    verts: Iterable[bmesh.types.BMVert],
    mat: Matrix,
) -> None:
    for v in verts:
        v.co = mat @ v.co


def add_beveled_box(
    bm: bmesh.types.BMesh,
    center: Tuple[float, float, float],
    dims: Tuple[float, float, float],
    rot_euler: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    bevel_width: float = 0.008,
    bevel_segments: int = 2,
    mat_idx: int = 0,
) -> List[bmesh.types.BMFace]:
    """Crea una caja maciza biselada en `center` con dimensiones `(dx, dy, dz)`."""
    dx, dy, dz = max(1e-4, dims[0]), max(1e-4, dims[1]), max(1e-4, dims[2])
    ret = bmesh.ops.create_cube(bm, size=1.0)
    verts = ret["verts"]
    scale_m = Matrix.Diagonal((dx, dy, dz, 1.0))
    _transform_verts(verts, scale_m)

    box_faces = list({f for v in verts for f in v.link_faces})
    if bevel_width > 0.0:
        max_bw = 0.35 * min(dx, dy, dz)
        bw = min(float(bevel_width), max_bw)
        box_edges = list({e for f in box_faces for e in f.edges})
        bev = bmesh.ops.bevel(
            bm,
            geom=box_edges,
            offset=bw,
            offset_type="OFFSET",
            segments=max(1, int(bevel_segments)),
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        all_verts = set(verts) | set(bev.get("verts", []))
        box_faces = list(
            {f for v in all_verts if v.is_valid for f in v.link_faces if f.is_valid}
            | {f for f in bev.get("faces", []) if f.is_valid}
        )

    rot_m = Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    trans_m = Matrix.Translation(Vector(center)) @ rot_m
    all_v = list({v for f in box_faces for v in f.verts})
    _transform_verts(all_v, trans_m)
    _recalc_part_normals(bm, box_faces)
    return _set_faces_mat(box_faces, mat_idx)


def add_cylinder_between(
    bm: bmesh.types.BMesh,
    p0: Tuple[float, float, float],
    p1: Tuple[float, float, float],
    r0: float,
    r1: Optional[float] = None,
    segs: int = 16,
    cap: bool = True,
    bevel_caps: float = 0.0,
    mat_idx: int = 0,
) -> List[bmesh.types.BMFace]:
    """Crea un cilindro o tronco de cono entre `p0` y `p1` con biselado opcional en tapas."""
    v0 = Vector(p0)
    v1 = Vector(p1)
    vec = v1 - v0
    length = vec.length
    if length < 1e-6:
        return []
    rad1 = float(r0) if r1 is None else float(r1)
    rad0 = float(r0)

    ret = bmesh.ops.create_cone(
        bm,
        cap_ends=cap,
        cap_tris=False,
        segments=max(3, int(segs)),
        radius1=max(1e-5, rad0),
        radius2=max(1e-5, rad1),
        depth=length,
    )
    verts = ret["verts"]
    faces = list({f for v in verts for f in v.link_faces})

    if cap and bevel_caps > 0.0:
        cap_edges = list({
            e for f in faces for e in f.edges
            if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > math.radians(40.0)
        })
        if cap_edges:
            bw = min(float(bevel_caps), 0.35 * min(length, max(rad0, rad1)))
            bev = bmesh.ops.bevel(
                bm,
                geom=cap_edges,
                offset=bw,
                offset_type="OFFSET",
                segments=2,
                profile=0.5,
                affect="EDGES",
                clamp_overlap=True,
            )
            all_v = set(verts) | set(bev.get("verts", []))
            faces = list(
                {f for v in all_v if v.is_valid for f in v.link_faces if f.is_valid}
                | {f for f in bev.get("faces", []) if f.is_valid}
            )

    mid = 0.5 * (v0 + v1)
    rot_q = _UP_Z.rotation_difference(vec.normalized())
    xf = Matrix.Translation(mid) @ rot_q.to_matrix().to_4x4()
    all_v = list({v for f in faces for v in f.verts})
    _transform_verts(all_v, xf)
    _recalc_part_normals(bm, faces)
    return _set_faces_mat(faces, mat_idx)


def _extrude_closed_2d_profile(
    bm: bmesh.types.BMesh,
    pts_2d: Sequence[Tuple[float, float]],
    p0: Vector,
    p1: Vector,
    roll_deg: float = 0.0,
    bevel_width: float = 0.0,
    mat_idx: int = 0,
) -> List[bmesh.types.BMFace]:
    vec = p1 - p0
    length = vec.length
    if length < 1e-6 or len(pts_2d) < 3:
        return []

    u, v, w = _ortho_basis(vec)
    if abs(roll_deg) > 1e-6:
        q_roll = Quaternion(w, math.radians(roll_deg))
        u = (q_roll @ u).normalized()
        v = (q_roll @ v).normalized()

    ring0 = [bm.verts.new(p0 + u * x + v * y) for x, y in pts_2d]
    ring1 = [bm.verts.new(p1 + u * x + v * y) for x, y in pts_2d]
    n = len(pts_2d)

    faces: List[bmesh.types.BMFace] = []
    f0 = bm.faces.new(list(reversed(ring0)))
    f1 = bm.faces.new(ring1)
    faces.extend((f0, f1))
    for i in range(n):
        j = (i + 1) % n
        faces.append(bm.faces.new((ring0[i], ring0[j], ring1[j], ring1[i])))

    if bevel_width > 0.0:
        edges = list({e for f in faces for e in f.edges})
        thresh = math.radians(35.0)
        bev_edges = [e for e in edges if len(e.link_faces) == 2 and e.calc_face_angle(0.0) >= thresh]
        if bev_edges:
            bev = bmesh.ops.bevel(
                bm,
                geom=bev_edges,
                offset=float(bevel_width),
                offset_type="OFFSET",
                segments=1,
                profile=0.5,
                affect="EDGES",
                clamp_overlap=True,
            )
            all_v = set(ring0) | set(ring1) | set(bev.get("verts", []))
            faces = list(
                {f for vt in all_v if vt.is_valid for f in vt.link_faces if f.is_valid}
                | {f for f in bev.get("faces", []) if f.is_valid}
            )

    _recalc_part_normals(bm, faces)
    return _set_faces_mat(faces, mat_idx)


def add_structural_beam(
    bm: bmesh.types.BMesh,
    p0: Tuple[float, float, float],
    p1: Tuple[float, float, float],
    profile: str = "I",
    height: float = 0.24,
    width: float = 0.14,
    web_t: float = 0.012,
    flange_t: float = 0.016,
    roll_deg: float = 0.0,
    bevel_width: float = 0.002,
    mat_idx: int = 0,
) -> List[bmesh.types.BMFace]:
    """Extruye un perfil estructural real (`I`, `H`, `C`, `U`, `L`, `RHS`) entre `p0` y `p1`."""
    v0 = Vector(p0)
    v1 = Vector(p1)
    prof = profile.upper()
    hw = 0.5 * width
    hh = 0.5 * height
    htw = 0.5 * min(web_t, width * 0.6)
    ft = min(flange_t, height * 0.35)

    if prof in ("I", "H"):
        if prof == "H" and width < height:
            hw, hh = hh, hw
        pts = [
            (-hw, -hh), (hw, -hh), (hw, -hh + ft), (htw, -hh + ft),
            (htw, hh - ft), (hw, hh - ft), (hw, hh), (-hw, hh),
            (-hw, hh - ft), (-htw, hh - ft), (-htw, -hh + ft), (-hw, -hh + ft),
        ]
        return _extrude_closed_2d_profile(bm, pts, v0, v1, roll_deg, bevel_width, mat_idx)

    if prof in ("C", "U"):
        wt = min(web_t, width * 0.45)
        pts = [
            (-hw, -hh), (hw, -hh), (hw, -hh + ft), (-hw + wt, -hh + ft),
            (-hw + wt, hh - ft), (hw, hh - ft), (hw, hh), (-hw, hh),
        ]
        return _extrude_closed_2d_profile(bm, pts, v0, v1, roll_deg, bevel_width, mat_idx)

    if prof == "L":
        wt = min(web_t, width * 0.45)
        pts = [
            (-hw, -hh), (hw, -hh), (hw, -hh + ft),
            (-hw + wt, -hh + ft), (-hw + wt, hh), (-hw, hh),
        ]
        return _extrude_closed_2d_profile(bm, pts, v0, v1, roll_deg, bevel_width, mat_idx)

    # Perfil tubular hueco RHS cerrado y estanco (4 paredes con tapas anulares)
    vec = v1 - v0
    if vec.length < 1e-6:
        return []
    u, v, w = _ortho_basis(vec)
    if abs(roll_deg) > 1e-6:
        q_roll = Quaternion(w, math.radians(roll_deg))
        u = (q_roll @ u).normalized()
        v = (q_roll @ v).normalized()

    t = min(web_t, hw * 0.45, hh * 0.45)
    outer_pts = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]
    inner_pts = [(-hw + t, -hh + t), (hw - t, -hh + t), (hw - t, hh - t), (-hw + t, hh - t)]

    o0 = [bm.verts.new(v0 + u * x + v * y) for x, y in outer_pts]
    o1 = [bm.verts.new(v1 + u * x + v * y) for x, y in outer_pts]
    i0 = [bm.verts.new(v0 + u * x + v * y) for x, y in inner_pts]
    i1 = [bm.verts.new(v1 + u * x + v * y) for x, y in inner_pts]

    faces: List[bmesh.types.BMFace] = []
    for k in range(4):
        nk = (k + 1) % 4
        # Cara exterior, interior, tapa v0, tapa v1
        faces.append(bm.faces.new((o0[k], o0[nk], o1[nk], o1[k])))
        faces.append(bm.faces.new((i0[nk], i0[k], i1[k], i1[nk])))
        faces.append(bm.faces.new((o0[nk], o0[k], i0[k], i0[nk])))
        faces.append(bm.faces.new((o1[k], o1[nk], i1[nk], i1[k])))

    if bevel_width > 0.0:
        o_set = set(o0) | set(o1)
        outer_edges = [
            e for e in {ed for f in faces for ed in f.edges}
            if e.verts[0] in o_set and e.verts[1] in o_set
        ]
        if outer_edges:
            bw = min(float(bevel_width), t * 0.35, 0.25 * vec.length)
            if bw > 1e-6:
                bev = bmesh.ops.bevel(
                    bm,
                    geom=outer_edges,
                    offset=bw,
                    offset_type="OFFSET",
                    segments=1,
                    profile=0.5,
                    affect="EDGES",
                    clamp_overlap=True,
                )
                all_v = set(o0) | set(o1) | set(i0) | set(i1) | set(bev.get("verts", []))
                faces = list(
                    {f for vt in all_v if vt.is_valid for f in vt.link_faces if f.is_valid}
                    | {f for f in bev.get("faces", []) if f.is_valid}
                )

    _recalc_part_normals(bm, faces)
    return _set_faces_mat(faces, mat_idx)


def add_hex_bolt(
    bm: bmesh.types.BMesh,
    pos: Tuple[float, float, float],
    normal: Tuple[float, float, float] = (0.0, 0.0, 1.0),
    bolt_radius: float = 0.010,
    head_height: float = 0.010,
    shank_len: float = 0.0,
    with_washer: bool = True,
    with_nut: bool = False,
    mat_idx: int = 0,
) -> List[bmesh.types.BMFace]:
    """Añade tornillo hexagonal con arandela, vástago y tuerca opcionales."""
    p = Vector(pos)
    n = Vector(normal)
    n = _UP_Z.copy() if n.length < 1e-8 else n.normalized()

    faces: List[bmesh.types.BMFace] = []
    z_cursor = 0.0
    if with_washer:
        w_h = max(0.002, head_height * 0.25)
        faces.extend(
            add_cylinder_between(
                bm,
                p + n * z_cursor,
                p + n * (z_cursor + w_h),
                r0=bolt_radius * 1.45,
                segs=12,
                bevel_caps=w_h * 0.15,
                mat_idx=mat_idx,
            )
        )
        z_cursor += w_h

    # Cabeza hexagonal (6 lados)
    faces.extend(
        add_cylinder_between(
            bm,
            p + n * z_cursor,
            p + n * (z_cursor + head_height),
            r0=bolt_radius,
            segs=6,
            bevel_caps=head_height * 0.12,
            mat_idx=mat_idx,
        )
    )

    if shank_len > 1e-4:
        faces.extend(
            add_cylinder_between(
                bm,
                p,
                p - n * shank_len,
                r0=bolt_radius * 0.56,
                segs=10,
                mat_idx=mat_idx,
            )
        )
        if with_nut:
            faces.extend(
                add_cylinder_between(
                    bm,
                    p - n * (shank_len * 0.72),
                    p - n * (shank_len * 0.72 + head_height * 0.9),
                    r0=bolt_radius * 0.96,
                    segs=6,
                    bevel_caps=head_height * 0.1,
                    mat_idx=mat_idx,
                )
            )
    return faces


def _add_hollow_ring_solid(
    bm: bmesh.types.BMesh,
    center: Vector,
    normal: Vector,
    outer_r: float,
    inner_r: float,
    thickness: float,
    segs: int,
    mat_idx: int,
) -> List[bmesh.types.BMFace]:
    u, v, w = _ortho_basis(normal)
    half_t = 0.5 * thickness
    p_bot = center - w * half_t
    p_top = center + w * half_t

    ob, ot, ib, it = [], [], [], []
    for k in range(segs):
        ang = (2.0 * math.pi * k) / segs
        ca, sa = math.cos(ang), math.sin(ang)
        d = u * ca + v * sa
        ob.append(bm.verts.new(p_bot + d * outer_r))
        ot.append(bm.verts.new(p_top + d * outer_r))
        ib.append(bm.verts.new(p_bot + d * inner_r))
        it.append(bm.verts.new(p_top + d * inner_r))

    faces: List[bmesh.types.BMFace] = []
    for k in range(segs):
        nk = (k + 1) % segs
        faces.append(bm.faces.new((ob[k], ob[nk], ot[nk], ot[k])))
        faces.append(bm.faces.new((ib[nk], ib[k], it[k], it[nk])))
        faces.append(bm.faces.new((ot[k], ot[nk], it[nk], it[k])))
        faces.append(bm.faces.new((ob[nk], ob[k], ib[k], ib[nk])))

    _recalc_part_normals(bm, faces)
    return _set_faces_mat(faces, mat_idx)


def add_flanged_bolt_ring(
    bm: bmesh.types.BMesh,
    center: Tuple[float, float, float],
    normal: Tuple[float, float, float] = (0.0, 0.0, 1.0),
    flange_od: float = 0.22,
    flange_id: float = 0.10,
    flange_thick: float = 0.020,
    pcd: float = 0.16,
    bolt_count: int = 8,
    bolt_radius: float = 0.008,
    add_nuts: bool = True,
    segs_ring: int = 32,
    mat_flange_idx: int = 0,
    mat_bolt_idx: int = 1,
) -> List[bmesh.types.BMFace]:
    """Construye una brida anular mecanizada con círculo de pernos y tuercas."""
    c = Vector(center)
    n = Vector(normal)
    n = _UP_Z.copy() if n.length < 1e-8 else n.normalized()
    u, v, w = _ortho_basis(n)

    faces: List[bmesh.types.BMFace] = []
    outer_r = 0.5 * flange_od
    inner_r = 0.5 * flange_id
    if inner_r > 1e-4 and inner_r < outer_r * 0.96:
        faces.extend(
            _add_hollow_ring_solid(
                bm, c, w, outer_r, inner_r, flange_thick, max(12, segs_ring), mat_flange_idx
            )
        )
    else:
        faces.extend(
            add_cylinder_between(
                bm,
                c - w * (0.5 * flange_thick),
                c + w * (0.5 * flange_thick),
                r0=outer_r,
                segs=max(12, segs_ring),
                bevel_caps=flange_thick * 0.12,
                mat_idx=mat_flange_idx,
            )
        )

    bolt_r = 0.5 * pcd
    top_face = c + w * (0.5 * flange_thick)
    for k in range(max(1, bolt_count)):
        ang = (2.0 * math.pi * k) / bolt_count
        pos = top_face + (u * math.cos(ang) + v * math.sin(ang)) * bolt_r
        faces.extend(
            add_hex_bolt(
                bm,
                pos,
                normal=w,
                bolt_radius=bolt_radius,
                head_height=bolt_radius * 0.95,
                shank_len=flange_thick * 1.35 if add_nuts else 0.0,
                with_washer=True,
                with_nut=add_nuts,
                mat_idx=mat_bolt_idx,
            )
        )
    return faces


def add_iso_flange_j6_marker(
    bm: bmesh.types.BMesh,
    center: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    normal: Tuple[float, float, float] = (0.0, 0.0, 1.0),
    mat_flange_idx: int = 0,
    mat_bolt_idx: int = 1,
) -> List[bmesh.types.BMFace]:
    """Brida estándar ISO-9409-1-160-4-M10 J6 (OD 200mm, PCD 160mm, 8x M10, piloto 100mm, pin +X)."""
    c = Vector(center)
    n = Vector(normal)
    n = _UP_Z.copy() if n.length < 1e-8 else n.normalized()
    u, _, w = _ortho_basis(n)

    faces = add_flanged_bolt_ring(
        bm,
        center=c - w * 0.011,
        normal=w,
        flange_od=0.200,
        flange_id=0.100,
        flange_thick=0.022,
        pcd=0.160,
        bolt_count=8,
        bolt_radius=0.0085,
        add_nuts=False,
        segs_ring=32,
        mat_flange_idx=mat_flange_idx,
        mat_bolt_idx=mat_bolt_idx,
    )
    # Pin de indexado en +X (eje u sobre PCD=160mm)
    pin_pos = c + u * 0.080
    faces.extend(
        add_cylinder_between(
            bm,
            pin_pos,
            pin_pos + w * 0.012,
            r0=0.005,
            segs=10,
            bevel_caps=0.001,
            mat_idx=mat_bolt_idx,
        )
    )
    return faces


def add_catenary_hose(
    bm: bmesh.types.BMesh,
    p0: Tuple[float, float, float],
    p1: Tuple[float, float, float],
    sag: float = 0.25,
    radius: float = 0.018,
    segs_length: int = 16,
    segs_radial: int = 10,
    tangent0: Optional[Tuple[float, float, float]] = None,
    tangent1: Optional[Tuple[float, float, float]] = None,
    add_fittings: bool = True,
    fitting_radius: Optional[float] = None,
    fitting_len: float = 0.055,
    mat_hose_idx: int = 0,
    mat_fitting_idx: int = 1,
) -> List[bmesh.types.BMFace]:
    """Barre una manguera flexible sin torsión (marco de transporte paralelo Bishop) con racores hexagonales."""
    v0 = Vector(p0)
    v1 = Vector(p1)
    chord = v1 - v0
    dist = chord.length
    if dist < 1e-5:
        return []

    n_steps = max(4, int(segs_length))
    n_rad = max(6, int(segs_radial))

    pts: List[Vector] = []
    if tangent0 is not None and tangent1 is not None:
        t0 = Vector(tangent0)
        t1 = Vector(tangent1)
        for i in range(n_steps + 1):
            t = i / n_steps
            t2 = t * t
            t3 = t2 * t
            h00 = 2 * t3 - 3 * t2 + 1
            h10 = t3 - 2 * t2 + t
            h01 = -2 * t3 + 3 * t2
            h11 = t3 - t2
            pt = v0 * h00 + t0 * h10 + v1 * h01 + t1 * h11
            pt.z -= sag * 4.0 * t * (1.0 - t)
            pts.append(pt)
    else:
        for i in range(n_steps + 1):
            t = i / n_steps
            pt = v0.lerp(v1, t)
            pt.z -= sag * 4.0 * t * (1.0 - t)
            pts.append(pt)

    # Marcos de transporte paralelo (Bishop frames) libres de torsión
    tangents: List[Vector] = []
    for i in range(len(pts)):
        if i == 0:
            tg = pts[1] - pts[0]
        elif i == len(pts) - 1:
            tg = pts[-1] - pts[-2]
        else:
            tg = pts[i + 1] - pts[i - 1]
        if tg.length < 1e-8:
            tg = chord.normalized()
        else:
            tg.normalize()
        tangents.append(tg)

    u_cur, v_cur, _ = _ortho_basis(tangents[0])
    rings: List[List[bmesh.types.BMVert]] = []
    for i, (pt, tg) in enumerate(zip(pts, tangents)):
        if i > 0:
            q = tangents[i - 1].rotation_difference(tg)
            u_cur = (q @ u_cur).normalized()
            v_cur = tg.cross(u_cur).normalized()
        ring = []
        for k in range(n_rad):
            ang = (2.0 * math.pi * k) / n_rad
            pos = pt + (u_cur * math.cos(ang) + v_cur * math.sin(ang)) * radius
            ring.append(bm.verts.new(pos))
        rings.append(ring)

    hose_faces: List[bmesh.types.BMFace] = []
    hose_faces.append(bm.faces.new(list(reversed(rings[0]))))
    hose_faces.append(bm.faces.new(rings[-1]))
    for i in range(len(rings) - 1):
        r_a = rings[i]
        r_b = rings[i + 1]
        for k in range(n_rad):
            nk = (k + 1) % n_rad
            hose_faces.append(bm.faces.new((r_a[k], r_a[nk], r_b[nk], r_b[k])))

    _recalc_part_normals(bm, hose_faces)
    out_faces = _set_faces_mat(hose_faces, mat_hose_idx)

    if add_fittings:
        fr = fitting_radius if fitting_radius is not None else radius * 1.45
        fl = min(fitting_len, dist * 0.25)
        for end_pt, tg in ((pts[0], tangents[0]), (pts[-1], -tangents[-1])):
            out_faces.extend(
                add_cylinder_between(
                    bm,
                    end_pt,
                    end_pt + tg * fl,
                    r0=fr,
                    segs=6,
                    bevel_caps=fr * 0.12,
                    mat_idx=mat_fitting_idx,
                )
            )
    return out_faces


def add_hydraulic_cylinder(
    bm: bmesh.types.BMesh,
    p_base: Tuple[float, float, float],
    p_tip: Tuple[float, float, float],
    bore_radius: float = 0.075,
    rod_radius: float = 0.042,
    barrel_ratio: float = 0.58,
    add_ports: bool = True,
    add_clevis: bool = True,
    segs: int = 18,
    mat_barrel_idx: int = 0,
    mat_rod_idx: int = 1,
    mat_collar_idx: int = 2,
    mat_brass_idx: int = 3,
) -> List[bmesh.types.BMFace]:
    """Cilindro hidráulico completo: horquillas, camisa, collarín prensaestopas, vástago cromado y puertos SAE."""
    vb = Vector(p_base)
    vt = Vector(p_tip)
    axis = vt - vb
    total_len = axis.length
    if total_len < 1e-4:
        return []
    u, _, w = _ortho_basis(axis)

    clevis_len = min(bore_radius * 1.4, total_len * 0.12) if add_clevis else 0.0
    b_start = vb + w * clevis_len
    r_end = vt - w * clevis_len
    span = max(1e-3, (r_end - b_start).length)
    barrel_len = span * max(0.25, min(0.85, barrel_ratio))
    b_end = b_start + w * barrel_len
    collar_len = min(bore_radius * 0.75, barrel_len * 0.20)

    faces: List[bmesh.types.BMFace] = []
    # Camisa principal y tapa trasera
    faces.extend(
        add_cylinder_between(
            bm,
            b_start,
            b_end,
            r0=bore_radius,
            segs=segs,
            bevel_caps=bore_radius * 0.08,
            mat_idx=mat_barrel_idx,
        )
    )
    # Collarín roscado / prensaestopas
    faces.extend(
        add_cylinder_between(
            bm,
            b_end - w * (collar_len * 0.7),
            b_end + w * (collar_len * 0.45),
            r0=bore_radius * 1.14,
            segs=segs,
            bevel_caps=collar_len * 0.12,
            mat_idx=mat_collar_idx,
        )
    )
    # Vástago cromado
    faces.extend(
        add_cylinder_between(
            bm,
            b_end,
            r_end,
            r0=rod_radius,
            segs=segs,
            bevel_caps=rod_radius * 0.08,
            mat_idx=mat_rod_idx,
        )
    )

    if add_clevis:
        for eye_center, r_eye in ((vb + w * (clevis_len * 0.55), bore_radius * 0.85),
                                  (vt - w * (clevis_len * 0.55), rod_radius * 1.45)):
            pin_half = r_eye * 0.95
            faces.extend(
                add_cylinder_between(
                    bm,
                    eye_center - u * pin_half,
                    eye_center + u * pin_half,
                    r0=r_eye * 0.72,
                    segs=14,
                    bevel_caps=r_eye * 0.08,
                    mat_idx=mat_collar_idx,
                )
            )
            # Bulón central
            faces.extend(
                add_cylinder_between(
                    bm,
                    eye_center - u * (pin_half * 1.25),
                    eye_center + u * (pin_half * 1.25),
                    r0=r_eye * 0.38,
                    segs=12,
                    mat_idx=mat_rod_idx,
                )
            )

    if add_ports:
        port_r = max(0.012, bore_radius * 0.24)
        for t_port in (0.12, 0.86):
            p_port = b_start + w * (barrel_len * t_port) + u * (bore_radius * 0.92)
            faces.extend(
                add_cylinder_between(
                    bm,
                    p_port,
                    p_port + u * (port_r * 1.8),
                    r0=port_r,
                    segs=6,
                    bevel_caps=port_r * 0.1,
                    mat_idx=mat_brass_idx,
                )
            )
    return faces


def add_drag_chain(
    bm: bmesh.types.BMesh,
    path_points: Sequence[Tuple[float, float, float]],
    width: float = 0.12,
    height: float = 0.06,
    link_pitch: float = 0.075,
    up_hint: Tuple[float, float, float] = (0.0, 0.0, 1.0),
    mat_body_idx: int = 0,
    mat_pin_idx: int = 1,
) -> List[bmesh.types.BMFace]:
    """Construye una cadena portacables articulada (eslabones, travesaños y pasadores) a lo largo de `path_points`."""
    if len(path_points) < 2:
        return []
    pts = [Vector(p) for p in path_points]
    up_v = Vector(up_hint).normalized()

    # Muestrear puntos equidistantes por longitud de arco
    samples: List[Tuple[Vector, Vector]] = []
    for i in range(len(pts) - 1):
        seg = pts[i + 1] - pts[i]
        seg_len = seg.length
        if seg_len < 1e-5:
            continue
        dir_v = seg.normalized()
        steps = max(1, int(round(seg_len / max(0.02, link_pitch))))
        for s in range(steps):
            t = (s + 0.5) / steps
            samples.append((pts[i].lerp(pts[i + 1], t), dir_v))

    faces: List[bmesh.types.BMFace] = []
    wall_t = max(0.008, width * 0.12)
    link_l = link_pitch * 0.86

    for pos, dir_v in samples:
        side = dir_v.cross(up_v)
        if side.length < 1e-6:
            side, _, _ = _ortho_basis(dir_v)
        else:
            side.normalize()
        up_ortho = side.cross(dir_v).normalized()

        rot_m = Matrix((side, dir_v, up_ortho)).transposed().to_euler("XYZ")
        rot_tuple = (rot_m.x, rot_m.y, rot_m.z)

        # Dos placas laterales + travesaño superior e inferior
        for sgn in (-1.0, 1.0):
            plate_c = pos + side * (sgn * 0.5 * (width - wall_t))
            faces.extend(
                add_beveled_box(
                    bm,
                    center=tuple(plate_c),
                    dims=(wall_t, link_l, height),
                    rot_euler=rot_tuple,
                    bevel_width=wall_t * 0.18,
                    bevel_segments=1,
                    mat_idx=mat_body_idx,
                )
            )
            # Pasador articulado
            pin_c = pos + dir_v * (0.45 * link_l) + side * (sgn * 0.5 * width)
            faces.extend(
                add_cylinder_between(
                    bm,
                    pin_c - side * (wall_t * 0.8),
                    pin_c + side * (wall_t * 0.4),
                    r0=height * 0.18,
                    segs=8,
                    mat_idx=mat_pin_idx,
                )
            )

        for sgn_z in (-1.0, 1.0):
            bar_c = pos + up_ortho * (sgn_z * 0.42 * height)
            faces.extend(
                add_beveled_box(
                    bm,
                    center=tuple(bar_c),
                    dims=(width - 1.4 * wall_t, link_l * 0.42, height * 0.16),
                    rot_euler=rot_tuple,
                    bevel_width=0.002,
                    bevel_segments=1,
                    mat_idx=mat_body_idx,
                )
            )
    return faces


def add_gear_or_sprocket(
    bm: bmesh.types.BMesh,
    center: Tuple[float, float, float],
    axis: Tuple[float, float, float] = (0.0, 0.0, 1.0),
    pitch_radius: float = 0.35,
    teeth: int = 24,
    thickness: float = 0.08,
    bore_radius: float = 0.08,
    hub_radius: float = 0.14,
    is_sprocket: bool = False,
    mat_idx: int = 0,
) -> List[bmesh.types.BMFace]:
    """Construye una corona dentada o piñón con cubo central y taladro estanco."""
    c = Vector(center)
    u, v, w = _ortho_basis(axis)
    n_teeth = max(6, int(teeth))
    tooth_h = (2.0 * math.pi * pitch_radius / n_teeth) * (0.45 if is_sprocket else 0.38)
    root_r = max(bore_radius + 0.02, pitch_radius - 0.55 * tooth_h)
    tip_r = pitch_radius + 0.45 * tooth_h

    # Cuerpo anular base entre bore_radius y root_r
    faces = _add_hollow_ring_solid(
        bm,
        c,
        w,
        outer_r=root_r,
        inner_r=max(0.01, bore_radius),
        thickness=thickness,
        segs=max(24, n_teeth * 2),
        mat_idx=mat_idx,
    )

    # Cubo central saliente
    if hub_radius > bore_radius + 0.01 and hub_radius < root_r:
        faces.extend(
            _add_hollow_ring_solid(
                bm,
                c,
                w,
                outer_r=hub_radius,
                inner_r=max(0.01, bore_radius),
                thickness=thickness * 1.45,
                segs=20,
                mat_idx=mat_idx,
            )
        )

    # Dientes radiales en perfil trapezoidal
    tooth_w_root = (2.0 * math.pi * root_r / n_teeth) * 0.46
    tooth_w_tip = tooth_w_root * (0.36 if is_sprocket else 0.56)
    half_th = 0.5 * thickness
    radial_len = tip_r - root_r * 0.96

    for k in range(n_teeth):
        ang = (2.0 * math.pi * k) / n_teeth
        rad_dir = u * math.cos(ang) + v * math.sin(ang)
        tan_dir = -u * math.sin(ang) + v * math.cos(ang)

        r0 = root_r * 0.96
        r1 = r0 + radial_len
        hw0 = 0.5 * tooth_w_root
        hw1 = 0.5 * tooth_w_tip

        pts = [
            c + rad_dir * r0 - tan_dir * hw0 - w * half_th,
            c + rad_dir * r0 + tan_dir * hw0 - w * half_th,
            c + rad_dir * r1 + tan_dir * hw1 - w * half_th,
            c + rad_dir * r1 - tan_dir * hw1 - w * half_th,
            c + rad_dir * r0 - tan_dir * hw0 + w * half_th,
            c + rad_dir * r0 + tan_dir * hw0 + w * half_th,
            c + rad_dir * r1 + tan_dir * hw1 + w * half_th,
            c + rad_dir * r1 - tan_dir * hw1 + w * half_th,
        ]
        vs = [bm.verts.new(p) for p in pts]
        t_faces = [
            bm.faces.new((vs[3], vs[2], vs[1], vs[0])),
            bm.faces.new((vs[4], vs[5], vs[6], vs[7])),
            bm.faces.new((vs[0], vs[1], vs[5], vs[4])),
            bm.faces.new((vs[1], vs[2], vs[6], vs[5])),
            bm.faces.new((vs[2], vs[3], vs[7], vs[6])),
            bm.faces.new((vs[3], vs[0], vs[4], vs[7])),
        ]
        _recalc_part_normals(bm, t_faces)
        faces.extend(_set_faces_mat(t_faces, mat_idx))

    return faces


def add_caged_ladder(
    bm: bmesh.types.BMesh,
    p_bottom: Tuple[float, float, float],
    height: float = 6.0,
    facing: Tuple[float, float, float] = (0.0, -1.0, 0.0),
    width: float = 0.48,
    rung_spacing: float = 0.30,
    cage_start_z: float = 2.20,
    cage_radius: float = 0.38,
    mat_rail_idx: int = 0,
    mat_cage_idx: int = 1,
) -> List[bmesh.types.BMFace]:
    """Escalera vertical industrial con peldaños y jaula de seguridad."""
    pb = Vector(p_bottom)
    fwd = Vector((facing[0], facing[1], 0.0))
    fwd = Vector((0.0, -1.0, 0.0)) if fwd.length < 1e-6 else fwd.normalized()
    side = _UP_Z.cross(fwd).normalized()

    faces: List[bmesh.types.BMFace] = []
    half_w = 0.5 * width
    # Largueros laterales
    for sgn in (-1.0, 1.0):
        r_bot = pb + side * (sgn * half_w)
        r_top = r_bot + _UP_Z * height
        faces.extend(
            add_structural_beam(
                bm,
                tuple(r_bot),
                tuple(r_top),
                profile="RHS",
                height=0.05,
                width=0.03,
                web_t=0.005,
                bevel_width=0.0,
                mat_idx=mat_rail_idx,
            )
        )

    # Peldaños
    n_rungs = max(2, int(height / max(0.18, rung_spacing)))
    for i in range(1, n_rungs + 1):
        z = min(height - 0.1, i * rung_spacing)
        p_l = pb + side * (-half_w) + _UP_Z * z
        p_r = pb + side * half_w + _UP_Z * z
        faces.extend(
            add_cylinder_between(
                bm, p_l, p_r, r0=0.014, segs=8, mat_idx=mat_rail_idx
            )
        )

    # Jaula de seguridad desde cage_start_z hasta height + 1.05
    if height > cage_start_z + 0.5:
        cage_top = height + 1.0
        hoop_zs: List[float] = []
        z_h = cage_start_z
        while z_h <= cage_top + 0.05:
            hoop_zs.append(min(z_h, cage_top))
            z_h += 1.05
        cage_center_offset = fwd * (cage_radius * 0.85)
        n_arc = 10
        arc_angles = [math.radians(-105.0 + (210.0 * k) / n_arc) for k in range(n_arc + 1)]

        for zh in hoop_zs:
            c_h = pb + _UP_Z * zh + cage_center_offset
            for k in range(n_arc):
                a0, a1 = arc_angles[k], arc_angles[k + 1]
                q0 = c_h + fwd * (math.cos(a0) * cage_radius) + side * (math.sin(a0) * cage_radius)
                q1 = c_h + fwd * (math.cos(a1) * cage_radius) + side * (math.sin(a1) * cage_radius)
                faces.extend(
                    add_cylinder_between(bm, q0, q1, r0=0.012, segs=6, mat_idx=mat_cage_idx)
                )

        # 5 pletinas verticales de la jaula
        for ang_deg in (-90.0, -45.0, 0.0, 45.0, 90.0):
            ang = math.radians(ang_deg)
            off = cage_center_offset + fwd * (math.cos(ang) * cage_radius) + side * (math.sin(ang) * cage_radius)
            faces.extend(
                add_cylinder_between(
                    bm,
                    pb + _UP_Z * cage_start_z + off,
                    pb + _UP_Z * cage_top + off,
                    r0=0.010,
                    segs=6,
                    mat_idx=mat_cage_idx,
                )
            )
    return faces


def add_guardrail(
    bm: bmesh.types.BMesh,
    path_points: Sequence[Tuple[float, float, float]],
    height: float = 1.10,
    post_spacing: float = 1.50,
    rail_radius: float = 0.022,
    kickplate_height: float = 0.12,
    closed_loop: bool = False,
    mat_rail_idx: int = 0,
    mat_kick_idx: int = 1,
) -> List[bmesh.types.BMFace]:
    """Barandilla reglamentaria de 1.10 m con pasamanos, barra intermedia y rodapié."""
    if len(path_points) < 2:
        return []
    pts = [Vector(p) for p in path_points]
    if closed_loop and (pts[0] - pts[-1]).length > 1e-4:
        pts.append(pts[0].copy())

    faces: List[bmesh.types.BMFace] = []
    posts: List[Vector] = []

    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        seg = b - a
        seg_len = seg.length
        if seg_len < 1e-4:
            continue
        n_div = max(1, int(math.ceil(seg_len / max(0.3, post_spacing))))
        for k in range(n_div):
            posts.append(a.lerp(b, k / n_div))
        if i == len(pts) - 2 and not closed_loop:
            posts.append(b.copy())

        # Pasamanos superior y barra intermedia
        for z_off in (height, height * 0.5):
            faces.extend(
                add_cylinder_between(
                    bm,
                    a + _UP_Z * z_off,
                    b + _UP_Z * z_off,
                    r0=rail_radius,
                    segs=10,
                    mat_idx=mat_rail_idx,
                )
            )
        # Rodapié (kickplate)
        if kickplate_height > 0.01:
            mid = 0.5 * (a + b) + _UP_Z * (0.5 * kickplate_height)
            yaw = math.atan2(seg.y, seg.x)
            faces.extend(
                add_beveled_box(
                    bm,
                    center=tuple(mid),
                    dims=(seg_len, max(0.010, rail_radius * 0.7), kickplate_height),
                    rot_euler=(0.0, 0.0, yaw),
                    bevel_width=0.002,
                    bevel_segments=1,
                    mat_idx=mat_kick_idx,
                )
            )

    for p in posts:
        faces.extend(
            add_cylinder_between(
                bm,
                p,
                p + _UP_Z * height,
                r0=rail_radius * 1.05,
                segs=10,
                bevel_caps=rail_radius * 0.1,
                mat_idx=mat_rail_idx,
            )
        )
    return faces


def add_wheel_tire_assembly(
    bm: bmesh.types.BMesh,
    center: Tuple[float, float, float],
    axis: Tuple[float, float, float] = (1.0, 0.0, 0.0),
    outer_radius: float = 0.45,
    width: float = 0.28,
    rim_radius_ratio: float = 0.56,
    tread_lugs: int = 16,
    segs: int = 24,
    mat_tire_idx: int = 0,
    mat_rim_idx: int = 1,
    mat_bolt_idx: int = 2,
) -> List[bmesh.types.BMFace]:
    """Rueda industrial con flanco biselado, tacos de rodadura, llanta rehundida y pernos."""
    c = Vector(center)
    u, v, w = _ortho_basis(axis)
    rim_r = outer_radius * rim_radius_ratio
    tire_inner_r = rim_r * 0.92

    faces: List[bmesh.types.BMFace] = []
    # Carcasa de neumático
    faces.extend(
        _add_hollow_ring_solid(
            bm,
            c,
            w,
            outer_r=outer_radius * 0.96,
            inner_r=tire_inner_r,
            thickness=width,
            segs=max(16, segs),
            mat_idx=mat_tire_idx,
        )
    )
    # Llanta de acero rehundida
    faces.extend(
        add_cylinder_between(
            bm,
            c - w * (width * 0.38),
            c + w * (width * 0.38),
            r0=rim_r,
            segs=max(16, segs),
            bevel_caps=width * 0.06,
            mat_idx=mat_rim_idx,
        )
    )
    # Cubo de eje y pernos en ambas caras
    hub_r = rim_r * 0.42
    faces.extend(
        add_cylinder_between(
            bm,
            c - w * (width * 0.46),
            c + w * (width * 0.46),
            r0=hub_r,
            segs=14,
            bevel_caps=0.008,
            mat_idx=mat_rim_idx,
        )
    )
    bolt_pcd_r = rim_r * 0.65
    for sgn in (-1.0, 1.0):
        face_pt = c + w * (sgn * width * 0.38)
        for k in range(8):
            ang = (2.0 * math.pi * k) / 8
            bpos = face_pt + (u * math.cos(ang) + v * math.sin(ang)) * bolt_pcd_r
            faces.extend(
                add_hex_bolt(
                    bm,
                    bpos,
                    normal=w * sgn,
                    bolt_radius=max(0.008, outer_radius * 0.025),
                    head_height=max(0.008, width * 0.04),
                    with_washer=False,
                    mat_idx=mat_bolt_idx,
                )
            )

    # Tacos de rodadura
    if tread_lugs > 0:
        lug_h = outer_radius * 0.045
        lug_w = (2.0 * math.pi * outer_radius / tread_lugs) * 0.45
        for k in range(tread_lugs):
            ang = (2.0 * math.pi * k) / tread_lugs
            rad = u * math.cos(ang) + v * math.sin(ang)
            tan = -u * math.sin(ang) + v * math.cos(ang)
            lug_c = c + rad * (outer_radius * 0.96 + 0.4 * lug_h)
            rot_m = Matrix((rad, tan, w)).transposed().to_euler("XYZ")
            faces.extend(
                add_beveled_box(
                    bm,
                    center=tuple(lug_c),
                    dims=(lug_h, lug_w, width * 0.88),
                    rot_euler=(rot_m.x, rot_m.y, rot_m.z),
                    bevel_width=lug_h * 0.15,
                    bevel_segments=1,
                    mat_idx=mat_tire_idx,
                )
            )
    return faces
