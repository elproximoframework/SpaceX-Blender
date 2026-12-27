#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
export_starfactory_webgl.py
===========================
Patches the 4 real SW door openings + movable CTRL_Door_*_OpenZ leaves into live
`Starfactory_SpaceX.blend` (preserving all M0.3/M0.6 MB1 edits!), saves cleanly
(`save_version = 0`), and exports Perfil A WebGL `starfactory.glb` (< 55,000 instanced_tris):
  - Excludes the 12 runtime cranes (`SF_Puente_Grua_*`, `SF_Grua_SRC_*`)
  - Simplifies WebGL LOD0 `SF_Pilar_Celosia_SRC_240/183/145` (50,580 -> ~26.9k inst_tris)
    IN MEMORY ONLY for GLB export (cinema geometry in Starfactory_SpaceX.blend stays intact!)
  - Clamps all exported materials: Metallic <= 0.50, Roughness >= 0.36, Coat/Aniso/Trans = 0.0
  - Preserves all 4 CTRL_Door_*_OpenZ nodes:
      CTRL_Door_NC_DOOR_OpenZ, CTRL_Door_DOOR_03_OpenZ,
      CTRL_Door_SH_DOOR_OpenZ, CTRL_Door_SS_DOOR_OpenZ
"""

from __future__ import annotations

import math
import os
from pathlib import Path
from typing import Dict, List, Tuple

import bmesh
import bpy
from mathutils import Matrix, Vector

SF_BLEND = Path(
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starfactory\Starfactory_SpaceX.blend"
)
OUT_GLB = Path(
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\web_simulador\models\starbase\production_site\starfactory.glb"
)

# Canonical Starfactory SW coordinates (from sf_common.py)
X_SW = -125.0
Y_SE = -72.0
Y_FM = -26.0
Y_MR = 22.0
Y_NW = 70.0
H_FRONT = 24.0
H_MID = 18.3
H_REAR = 14.5
WALL_T = 0.4


def _bm_box_minmax(bm: bmesh.types.BMesh, x0: float, x1: float, y0: float, y1: float, z0: float, z1: float) -> None:
    cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
    m = Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((abs(x1 - x0), abs(y1 - y0), abs(z1 - z0), 1.0))
    bmesh.ops.create_cube(bm, size=1.0, matrix=m)


def _bm_box_c(bm: bmesh.types.BMesh, c: Tuple[float, float, float], s: Tuple[float, float, float]) -> None:
    m = Matrix.Translation(c) @ Matrix.Diagonal((s[0], s[1], s[2], 1.0))
    bmesh.ops.create_cube(bm, size=1.0, matrix=m)


def _bm_beam(bm: bmesh.types.BMesh, p0: Tuple[float, float, float], p1: Tuple[float, float, float], t: float) -> None:
    a, b = Vector(p0), Vector(p1)
    d = b - a
    if d.length < 1e-4:
        return
    q = d.normalized().to_track_quat('X', 'Z')
    m = Matrix.Translation((a + b) * 0.5) @ q.to_matrix().to_4x4() @ Matrix.Diagonal((d.length, t, t, 1.0))
    bmesh.ops.create_cube(bm, size=1.0, matrix=m)


def _make_box_obj(name: str, x0: float, x1: float, y0: float, y1: float, z0: float, z1: float, mat, col) -> bpy.types.Object:
    bm = bmesh.new()
    _bm_box_minmax(bm, x0, x1, y0, y1, z0, z1)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if mat:
        me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return ob


def _make_plane_poly_obj(name: str, pts2d: List[Tuple[float, float]], O, U, V, mat, col, depth: float = 0.0, N=None) -> bpy.types.Object:
    bm = bmesh.new()
    Ov, Uv, Vv = Vector(O), Vector(U), Vector(V)
    verts = [bm.verts.new(Ov + Uv * u + Vv * v) for u, v in pts2d]
    face = bm.faces.new(verts)
    if depth > 0.0 and N is not None:
        ret = bmesh.ops.extrude_face_region(bm, geom=[face])
        ex_v = [g for g in ret["geom"] if isinstance(g, bmesh.types.BMVert)]
        bmesh.ops.translate(bm, verts=ex_v, vec=Vector(N) * depth)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if mat:
        me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return ob


def _make_door_ctrl(door_id: str, y0: float, y1: float, h: float, mat, col) -> bpy.types.Object:
    yc = 0.5 * (y0 + y1)
    ctrl = bpy.data.objects.new(f"CTRL_Door_{door_id}_OpenZ", None)
    ctrl.empty_display_type = 'PLAIN_AXES'
    ctrl.empty_display_size = 2.0
    ctrl.location = (X_SW - 0.125, yc, 0.0)
    ctrl["door_id"] = door_id
    ctrl["width_y_m"] = float(y1 - y0)
    ctrl["height_z_m"] = float(h)
    ctrl["range_z_m"] = [0.0, float(h)]
    col.objects.link(ctrl)
    leaf = _make_box_obj(f"SF_Porton_{door_id}", -0.125, 0.125, -0.5 * (y1 - y0), 0.5 * (y1 - y0), 0.0, h, mat, col)
    leaf.parent = ctrl
    leaf.location = (0.0, 0.0, 0.0)
    return ctrl


def patch_sw_doors_in_scene() -> None:
    col_ext = bpy.data.collections["SF_Exterior"]
    old_names = {
        "SF_SW_Frontal_Zocalo", "SF_SW_Frontal_Zocalo_A", "SF_SW_Frontal_Zocalo_B",
        "SF_SW_Frontal_Panel_Negro", "SF_SW_Frontal_Panel_Negro_W", "SF_SW_Frontal_Panel_Negro_Dintel", "SF_SW_Frontal_Panel_Negro_E",
        "SF_SW_Frontal_Ventanal",
        "SF_SW_Central_Muro", "SF_SW_Central_Muro_A", "SF_SW_Central_Muro_Dintel", "SF_SW_Central_Muro_B",
        "SF_SW_Trasera_Muro", "SF_SW_Trasera_Muro_A", "SF_SW_Trasera_Muro_Dintel_SH", "SF_SW_Trasera_Muro_B", "SF_SW_Trasera_Muro_Dintel_SS", "SF_SW_Trasera_Muro_C",
        "SF_Porton_NC_DOOR", "SF_Porton_DOOR_03", "SF_Porton_SH_DOOR", "SF_Porton_SS_DOOR",
        "CTRL_Door_NC_DOOR_OpenZ", "CTRL_Door_DOOR_03_OpenZ", "CTRL_Door_SH_DOOR_OpenZ", "CTRL_Door_SS_DOOR_OpenZ",
    }
    for nm in old_names:
        o = bpy.data.objects.get(nm)
        if o is not None:
            bpy.data.objects.remove(o, do_unlink=True)
    for me in list(bpy.data.meshes):
        if me.users == 0:
            bpy.data.meshes.remove(me)

    W = bpy.data.materials.get("SF_Panel_Blanco")
    K = bpy.data.materials.get("SF_Panel_Negro")
    PL = bpy.data.materials.get("SF_Zocalo_Blanco")
    GF = bpy.data.materials.get("SF_Vidrio_Fabrica")
    DR = bpy.data.materials.get("SF_Porton_Industrial")

    # 1. Frontal SW — NC_DOOR (11.50 x 20.50 m, Y[-38.50, -27.00], Z[0, 20.50])
    _make_box_obj("SF_SW_Frontal_Zocalo_A", X_SW, X_SW + WALL_T, Y_SE, -38.50, 0.0, 6.0, PL, col_ext)
    _make_box_obj("SF_SW_Frontal_Zocalo_B", X_SW, X_SW + WALL_T, -27.00, Y_FM, 0.0, 6.0, PL, col_ext)
    _make_plane_poly_obj(
        "SF_SW_Frontal_Panel_Negro_W",
        [(-38.50, 6.0), (-38.50, H_FRONT), (Y_SE, H_FRONT), (Y_SE, 22.5), (-62.0, 22.5)],
        (X_SW, 0, 0), (0, 1, 0), (0, 0, 1), K, col_ext, depth=WALL_T, N=(1, 0, 0)
    )
    _make_box_obj("SF_SW_Frontal_Panel_Negro_Dintel", X_SW, X_SW + WALL_T, -38.50, -27.00, 20.50, H_FRONT, K, col_ext)
    _make_box_obj("SF_SW_Frontal_Panel_Negro_E", X_SW, X_SW + WALL_T, -27.00, Y_FM, 6.0, H_FRONT, K, col_ext)
    _make_plane_poly_obj(
        "SF_SW_Frontal_Ventanal",
        [(Y_SE, 6.0), (-38.50, 6.0), (-62.0, 22.5), (Y_SE, 22.5)],
        (X_SW + 0.2, 0, 0), (0, 1, 0), (0, 0, 1), GF, col_ext
    )
    _make_door_ctrl("NC_DOOR", -38.50, -27.00, 20.50, DR, col_ext)

    # 2. Central SW — DOOR_03 (12 x 14 m, Y[-14.0, -2.0], Z[0, 14.0])
    _make_box_obj("SF_SW_Central_Muro_A", X_SW, X_SW + WALL_T, Y_FM, -14.0, 0.0, H_MID, W, col_ext)
    _make_box_obj("SF_SW_Central_Muro_Dintel", X_SW, X_SW + WALL_T, -14.0, -2.0, 14.0, H_MID, W, col_ext)
    _make_box_obj("SF_SW_Central_Muro_B", X_SW, X_SW + WALL_T, -2.0, Y_MR, 0.0, H_MID, W, col_ext)
    _make_door_ctrl("DOOR_03", -14.0, -2.0, 14.0, DR, col_ext)

    # 3. Rear SW — SH_DOOR (12 x 12 m, Y[30, 42]) & SS_DOOR (12 x 12 m, Y[54, 66])
    _make_box_obj("SF_SW_Trasera_Muro_A", X_SW, X_SW + WALL_T, Y_MR, 30.0, 0.0, H_REAR, W, col_ext)
    _make_box_obj("SF_SW_Trasera_Muro_Dintel_SH", X_SW, X_SW + WALL_T, 30.0, 42.0, 12.0, H_REAR, W, col_ext)
    _make_box_obj("SF_SW_Trasera_Muro_B", X_SW, X_SW + WALL_T, 42.0, 54.0, 0.0, H_REAR, W, col_ext)
    _make_box_obj("SF_SW_Trasera_Muro_Dintel_SS", X_SW, X_SW + WALL_T, 54.0, 66.0, 12.0, H_REAR, W, col_ext)
    _make_box_obj("SF_SW_Trasera_Muro_C", X_SW, X_SW + WALL_T, 66.0, Y_NW, 0.0, H_REAR, W, col_ext)
    _make_door_ctrl("SH_DOOR", 30.0, 42.0, 12.0, DR, col_ext)
    _make_door_ctrl("SS_DOOR", 54.0, 66.0, 12.0, DR, col_ext)


def _rebuild_lod0_lattice_mesh(me: bpy.types.Mesh, step: float = 3.2, ch: float = 0.45) -> None:
    """Rebuilds SF_Pilar_Celosia_SRC_* mesh data in-place (memory only) with coarser lattice step for WebGL LOD0."""
    zs = [v.co.z for v in me.vertices]
    if not zs:
        return
    h = max(zs)
    bm = bmesh.new()
    for s in (-1.0, 1.0):
        _bm_box_c(bm, (0.0, s * ch, h * 0.5), (0.36, 0.36, h))
    _bm_box_c(bm, (0.0, 0.0, 0.03), (0.9, 1.6, 0.06))
    z = 0.4
    k = 0
    while z + step <= h - 0.2:
        _bm_box_c(bm, (0.0, 0.0, z), (0.14, 2.0 * ch, 0.14))
        s = 1.0 if k % 2 == 0 else -1.0
        _bm_beam(bm, (0.0, -s * ch, z), (0.0, s * ch, z + step), 0.12)
        z += step
        k += 1
    _bm_box_c(bm, (0.0, 0.0, z), (0.14, 2.0 * ch, 0.14))
    _bm_box_c(bm, (0.0, 0.0, h - 0.15), (0.5, 2.0 * ch + 0.5, 0.3))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    old_mats = list(me.materials)
    bm.to_mesh(me)
    bm.free()
    me.materials.clear()
    for m in old_mats:
        me.materials.append(m)


def _clamp_materials_perfil_a(objs) -> None:
    seen = set()
    for o in objs:
        if o.type != 'MESH' or not o.data:
            continue
        for m in o.data.materials:
            if m is None or m.name in seen or not m.node_tree:
                continue
            seen.add(m.name)
            bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf is None:
                continue
            bsdf.inputs["Metallic"].default_value = min(max(float(bsdf.inputs["Metallic"].default_value), 0.0), 0.50)
            bsdf.inputs["Roughness"].default_value = max(float(bsdf.inputs["Roughness"].default_value), 0.36)
            for s in ("Coat Weight", "Anisotropic", "Transmission Weight"):
                if s in bsdf.inputs:
                    bsdf.inputs[s].default_value = 0.0


def main() -> None:
    bpy.ops.wm.open_mainfile(filepath=str(SF_BLEND))
    # 1. Patch the 4 real SW doors + CTRL_Door_*_OpenZ into Starfactory_SpaceX.blend and save!
    patch_sw_doors_in_scene()
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(SF_BLEND))
    print(f"[SF DOORS] Saved patched SW doors -> {SF_BLEND}")

    # 2. Export Perfil A WebGL starfactory.glb IN MEMORY (do NOT overwrite cinema columns/cranes in .blend!)
    export_colls = ("SF_Exterior", "SF_Cubiertas", "SF_Edificio_Oficinas", "SF_Estructura_Interior")
    export_objs = []
    for cname in export_colls:
        c = bpy.data.collections.get(cname)
        if not c:
            continue
        for o in c.all_objects:
            if o.type not in ('MESH', 'EMPTY'):
                continue
            # Exclude hidden template SRCs sitting at Z <= -500
            if o.type == 'MESH' and o.location.z <= -400.0:
                continue
            # Exclude the 12 runtime cranes (safety check if ever linked into these colls)
            if o.name.startswith(("SF_Puente_Grua_", "SF_Grua_SRC_")):
                continue
            export_objs.append(o)

    # Ensure CTRL_Door_*_OpenZ are included (they are inside SF_Exterior)
    # Simplify WebGL LOD0 lattice columns (SF_Pilar_Celosia_SRC_240/183/145) IN MEMORY ONLY
    for col_mesh_name, step in (
        ("SF_Pilar_Celosia_SRC_240", 3.3),
        ("SF_Pilar_Celosia_SRC_183", 3.3),
        ("SF_Pilar_Celosia_SRC_145", 3.3),
    ):
        me = bpy.data.meshes.get(col_mesh_name)
        if me is not None:
            before = len(me.loop_triangles) if me.loop_triangles else 0
            _rebuild_lod0_lattice_mesh(me, step=step)
            me.calc_loop_triangles()
            print(f"[LOD0] {col_mesh_name}: {before} -> {len(me.loop_triangles)} tris/inst")

    _clamp_materials_perfil_a(export_objs)

    bpy.ops.object.select_all(action='DESELECT')
    for o in export_objs:
        o.hide_viewport = False
        o.select_set(True)

    OUT_GLB.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(OUT_GLB),
        export_format='GLB',
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_materials='EXPORT',
        export_cameras=False,
        export_lights=False,
    )
    print(f"[GLB] Exported starfactory.glb -> {OUT_GLB} ({OUT_GLB.stat().st_size / 1024:.1f} KB, {len(export_objs)} objs)")


if __name__ == "__main__":
    main()
