#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_ext_tps_bakery_dryvan.py
==============================
Constructs `ext_tps_bakery_dryvan.glb` (M0.4) — Bay 5 North TPS Bakery Dry-Van & Forklift Dock Zone:
  - `dock_apron_parent`: X in [-105.0, -55.0], Y in [58.0, 67.5], Z in [0.0, 0.08]
  - Dry-van (53-ft TPS thermal tile delivery trailer + dock seal + landing gear + wheels):
      strictly inside X in [-102.0, -83.0], Y in [58.5, 67.0], Z in [0.0, 4.11]
  - `ST05_Dock_ForkliftZone`: X in [-82.0, -55.0], Y in [58.0, 67.5], Z in [0.0, 4.50]
  - Preserves the 11.20 m clear corridor Y in [46.8, 58.0] (ZERO geometry below Y = 58.0).
  - Perfil A WebGL GLB (< 8,000 instanced_tris, uncompressed glTF 2.0,
    Metallic <= 0.50, Roughness >= 0.36, Coat/Aniso/Transmission = 0.0).
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import List, Optional, Tuple

import bmesh
import bpy
from mathutils import Matrix, Vector

OUT_BLEND = Path(
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\ext_tps_bakery_dryvan.blend"
)
OUT_GLB = Path(
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\web_simulador\models\starbase\production_site\ext_tps_bakery_dryvan.glb"
)


def hex_to_linear(h: str) -> Tuple[float, float, float, float]:
    h = h.lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    def s2l(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (s2l(rgb[0]), s2l(rgb[1]), s2l(rgb[2]), 1.0)


def make_webgl_mat(name: str, color_hex: str, metallic: float = 0.15, roughness: float = 0.48, emit_hex: Optional[str] = None, emit_strength: float = 0.0) -> bpy.types.Material:
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = hex_to_linear(color_hex)
    bsdf.inputs["Metallic"].default_value = min(max(float(metallic), 0.0), 0.50)
    bsdf.inputs["Roughness"].default_value = max(float(roughness), 0.36)
    for s in ("Coat Weight", "Anisotropic", "Transmission Weight"):
        if s in bsdf.inputs:
            bsdf.inputs[s].default_value = 0.0
    if emit_hex and emit_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = hex_to_linear(emit_hex)
        bsdf.inputs["Emission Strength"].default_value = float(emit_strength)
    mat.diffuse_color = hex_to_linear(color_hex)
    return mat


def bm_add_box(bm: bmesh.types.BMesh, x0: float, x1: float, y0: float, y1: float, z0: float, z1: float, mat_idx: int = 0) -> None:
    cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
    sx, sy, sz = max(1e-4, abs(x1 - x0)), max(1e-4, abs(y1 - y0)), max(1e-4, abs(z1 - z0))
    m = Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((sx, sy, sz, 1.0))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    vset = set(res["verts"])
    for f in bm.faces:
        if all(v in vset for v in f.verts):
            f.material_index = mat_idx


def bm_add_cyl(bm: bmesh.types.BMesh, center: Tuple[float, float, float], r: float, depth: float, axis: str = 'Y', segs: int = 12, mat_idx: int = 0) -> None:
    rot = Matrix.Identity(4)
    if axis == 'X':
        rot = Matrix.Rotation(math.pi * 0.5, 4, 'Y')
    elif axis == 'Y':
        rot = Matrix.Rotation(math.pi * 0.5, 4, 'X')
    m = Matrix.Translation(center) @ rot
    res = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r, radius2=r, depth=depth, matrix=m)
    vset = set(res["verts"])
    for f in bm.faces:
        if all(v in vset for v in f.verts):
            f.material_index = mat_idx


def ensure_box_uv(me: bpy.types.Mesh, scale: float = 0.25) -> None:
    bm = bmesh.new()
    bm.from_mesh(me)
    uv_layer = bm.loops.layers.uv.verify()
    for face in bm.faces:
        n = face.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in face.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                uv = (co.x * scale, co.y * scale)
            elif ax >= ay and ax >= az:
                uv = (co.y * scale, co.z * scale)
            else:
                uv = (co.x * scale, co.z * scale)
            loop[uv_layer].uv = uv
    bm.to_mesh(me)
    bm.free()


def obj_from_bm(name: str, bm: bmesh.types.BMesh, col: bpy.types.Collection, mats: List[bpy.types.Material], parent: Optional[bpy.types.Object] = None) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    ensure_box_uv(me)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    return ob


def build_dryvan() -> Tuple[int, int]:
    scene = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
    for pool in (bpy.data.meshes, bpy.data.materials, bpy.data.lights, bpy.data.cameras):
        for item in list(pool):
            pool.remove(item)
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0
    scene.render.engine = 'BLENDER_EEVEE'

    col = bpy.data.collections.new("EXT_TPS_Bakery_DryVan")
    scene.collection.children.link(col)

    mats = {
        "apron": make_webgl_mat("DV_Apron_Concrete", "#8C9299", metallic=0.04, roughness=0.56),
        "yellow": make_webgl_mat("DV_Safety_Yellow", "#E5B822", metallic=0.14, roughness=0.40),
        "trailer_white": make_webgl_mat("DV_Trailer_White", "#ECEFF2", metallic=0.20, roughness=0.42),
        "steel_dark": make_webgl_mat("DV_Chassis_Steel", "#2C3138", metallic=0.46, roughness=0.46),
        "rubber": make_webgl_mat("DV_Tire_Rubber", "#1A1C20", metallic=0.04, roughness=0.76),
        "alu": make_webgl_mat("DV_Aluminum_Trim", "#B8C0C8", metallic=0.48, roughness=0.38),
        "crate": make_webgl_mat("DV_TPS_Tile_Crate", "#38424F", metallic=0.18, roughness=0.52),
        "orange": make_webgl_mat("DV_Forklift_Orange", "#D9661E", metallic=0.18, roughness=0.42),
        "led": make_webgl_mat("DV_Safety_Beacon", "#FFAA22", metallic=0.0, roughness=0.36, emit_hex="#FFAA22", emit_strength=4.5),
    }

    # 1. dock_apron_parent: X in [-105, -55], Y in [58.0, 67.5] (keeps Y in [46.8, 58.0] 11.20 m corridor clear!)
    apron_parent = bpy.data.objects.new("dock_apron_parent", None)
    apron_parent.empty_display_type = 'PLAIN_AXES'
    apron_parent.empty_display_size = 3.0
    col.objects.link(apron_parent)

    bm_ap = bmesh.new()
    bm_add_box(bm_ap, -105.0, -55.0, 58.0, 67.5, 0.0, 0.06, 0)
    # Yellow perimeter line along south edge Y=58.0 (marking edge of 11.20 m corridor)
    bm_add_box(bm_ap, -105.0, -55.0, 58.02, 58.20, 0.06, 0.08, 1)
    bm_add_box(bm_ap, -105.0, -55.0, 67.32, 67.50, 0.06, 0.08, 1)
    # Divider between dry-van bay (X=-102..-83) and forklift zone (X=-82..-55)
    bm_add_box(bm_ap, -82.65, -82.35, 58.20, 67.32, 0.06, 0.08, 1)
    # Wheel guide rails for dry-van backing into dock
    for wy in (59.10, 66.40):
        bm_add_box(bm_ap, -103.0, -83.0, wy - 0.08, wy + 0.08, 0.06, 0.22, 1)
    obj_from_bm("TPS_Dock_Apron_Slab", bm_ap, col, [mats["apron"], mats["yellow"]], parent=apron_parent)

    # 2. Dry-van 53-ft trailer + twin dock seal inside X in [-102.0, -83.0], Y in [58.5, 67.0], Z in [0.0, 4.11]
    bm_dv = bmesh.new()
    # Two parallel 53-ft dry-van staging bays (North trailer Y=[63.2, 65.8], South trailer Y=[59.7, 62.3])
    # Wait: trailer width 2.60 m, length 16.15 m (X=[-101.65, -85.50]) + dock seal/bumper to X=-83.0 => Z_max = 4.11 m exact!
    for yc in (61.0, 64.5):
        y0, y1 = yc - 1.30, yc + 1.30
        # Cargo box (bottom Z=1.18, roof Z=4.11 exact)
        bm_add_box(bm_dv, -101.65, -85.50, y0, y1, 1.18, 4.11, 0)
        # Aluminum side rail & rear frame
        bm_add_box(bm_dv, -101.70, -85.45, y0 - 0.03, y1 + 0.03, 1.12, 1.24, 3)
        bm_add_box(bm_dv, -101.70, -85.45, y0 - 0.03, y1 + 0.03, 3.98, 4.11, 3)
        # Steel chassis rails under box
        bm_add_box(bm_dv, -101.40, -85.70, yc - 0.55, yc + 0.55, 0.90, 1.18, 1)
        # Rear dock roll-up face / apron bumper connecting to X=-83.0
        bm_add_box(bm_dv, -85.50, -84.90, y0, y1, 1.18, 4.05, 3)
        bm_add_box(bm_dv, -84.90, -83.10, yc - 1.25, yc + 1.25, 0.06, 1.18, 1)  # dock ramp bridge
        bm_add_box(bm_dv, -83.30, -83.00, y0 - 0.12, y1 + 0.12, 1.05, 4.10, 2)  # black dock weather seal
        # Front landing gear legs (X=-99.2)
        for sy in (-0.85, 0.85):
            bm_add_box(bm_dv, -99.32, -99.08, yc + sy - 0.08, yc + sy + 0.08, 0.06, 0.95, 1)
            bm_add_box(bm_dv, -99.45, -98.95, yc + sy - 0.18, yc + sy + 0.18, 0.06, 0.12, 1)
        # Tandem rear bogie wheels (2 axles at X=-88.2 and -86.8, radius=0.52 -> Z_bottom=0.06)
        for ax in (-88.20, -86.80):
            for wy in (y0 + 0.18, y1 - 0.18):
                bm_add_cyl(bm_dv, (ax, wy, 0.58), 0.52, 0.30, axis='Y', segs=12, mat_idx=2)
                bm_add_cyl(bm_dv, (ax, wy + (-0.16 if wy < yc else 0.16), 0.58), 0.24, 0.06, axis='Y', segs=10, mat_idx=3)
        # Side safety reflectors & rear marker strip
        bm_add_box(bm_dv, -101.60, -85.55, y0 - 0.04, y0 - 0.01, 1.24, 1.32, 4)
        bm_add_box(bm_dv, -101.60, -85.55, y1 + 0.01, y1 + 0.04, 1.24, 1.32, 4)
        # Roof front climate/HVAC nosebox (flush below 4.11 m!)
        bm_add_box(bm_dv, -102.00, -101.65, yc - 0.90, yc + 0.90, 2.20, 3.85, 3)
    obj_from_bm("TPS_Bakery_DryVan_Units", bm_dv, col, [mats["trailer_white"], mats["steel_dark"], mats["rubber"], mats["alu"], mats["yellow"]], parent=apron_parent)

    # 3. ST05_Dock_ForkliftZone: X in [-82.0, -55.0], Y in [58.0, 67.5], Z in [0.0, 4.50]
    fk_zone = bpy.data.objects.new("ST05_Dock_ForkliftZone", None)
    fk_zone.empty_display_type = 'PLAIN_AXES'
    fk_zone.empty_display_size = 2.0
    col.objects.link(fk_zone)
    fk_zone.parent = apron_parent

    bm_fk = bmesh.new()
    # Overhead clearance portal gantry at X=-81.5..-55.5, Y=58.3..67.2, Z_max=4.48 (<=4.50!)
    for px in (-81.5, -68.5, -55.5):
        for py in (58.4, 67.1):
            bm_add_box(bm_fk, px - 0.14, px + 0.14, py - 0.14, py + 0.14, 0.06, 4.46, 1)
            bm_add_box(bm_fk, px - 0.24, px + 0.24, py - 0.24, py + 0.24, 0.06, 0.95, 0)  # yellow guard base
    bm_add_box(bm_fk, -81.7, -55.3, 58.3, 58.5, 4.18, 4.48, 0)
    bm_add_box(bm_fk, -81.7, -55.3, 67.0, 67.2, 4.18, 4.48, 0)
    # 6 TPS tile crate staging pallets inside forklift zone (leaving drive aisle Y=[58.6, 62.6])
    for cx in (-78.0, -74.0, -70.0, -64.0, -60.0, -57.0):
        bm_add_box(bm_fk, cx - 1.0, cx + 1.0, 63.8, 66.2, 0.06, 0.22, 0)
        bm_add_box(bm_fk, cx - 0.9, cx + 0.9, 64.0, 66.0, 0.22, 1.85, 2)
    # Electric warehouse forklift proxy parked at (-71.5, 60.8) facing West toward dry-van
    fx, fy = -71.5, 60.8
    bm_add_box(bm_fk, fx - 0.95, fx + 0.95, fy - 0.62, fy + 0.62, 0.28, 1.15, 3)  # chassis
    bm_add_box(bm_fk, fx + 0.45, fx + 1.05, fy - 0.58, fy + 0.58, 0.28, 1.05, 1)  # counterweight
    for sy in (-0.54, 0.54):
        bm_add_box(bm_fk, fx - 0.62, fx + 0.58, fy + sy - 0.04, fy + sy + 0.04, 1.15, 2.18, 1)  # rollcage posts
        bm_add_box(bm_fk, fx - 1.08, fx - 0.95, fy + sy * 0.72 - 0.07, fy + sy * 0.72 + 0.07, 0.20, 2.85, 1)  # mast
        bm_add_box(bm_fk, fx - 2.15, fx - 1.05, fy + sy * 0.48 - 0.06, fy + sy * 0.48 + 0.06, 0.14, 0.20, 1)  # forks
    bm_add_box(bm_fk, fx - 0.66, fx + 0.62, fy - 0.58, fy + 0.58, 2.15, 2.24, 1)  # overhead guard
    bm_add_box(bm_fk, fx + 0.30, fx + 0.52, fy - 0.11, fy + 0.11, 2.24, 2.42, 4)  # amber safety beacon
    for wx, wr in ((fx - 0.65, 0.30), (fx + 0.68, 0.24)):
        for wy in (fy - 0.64, fy + 0.64):
            bm_add_cyl(bm_fk, (wx, wy, wr + 0.06), wr, 0.20, axis='Y', segs=10, mat_idx=5)
    # Protective corner bollards along Y=58.4
    for bx in (-81.5, -75.0, -68.5, -62.0, -55.5):
        bm_add_cyl(bm_fk, (bx, 58.25, 0.66), 0.10, 1.20, axis='Z', segs=8, mat_idx=0)
    obj_from_bm("ST05_Dock_ForkliftZone_Equipment", bm_fk, col, [mats["yellow"], mats["steel_dark"], mats["crate"], mats["orange"], mats["led"], mats["rubber"]], parent=fk_zone)

    # Verify strict corridor Y >= 58.0 and dry-van Z <= 4.11 and forklift zone Z <= 4.50
    bpy.context.view_layer.update()
    u_tris = 0
    for me in bpy.data.meshes:
        me.calc_loop_triangles()
        u_tris += len(me.loop_triangles)
    i_tris = sum(len(o.data.loop_triangles) for o in bpy.data.objects if o.type == 'MESH' and o.data)

    for o in bpy.data.objects:
        if o.type == 'MESH':
            ws = [o.matrix_world @ Vector(c) for c in o.bound_box]
            mn_y = min(v.y for v in ws)
            mx_z = max(v.z for v in ws)
            assert mn_y >= 57.99, f"{o.name} invades Y<58.0 corridor: {mn_y:.3f}"
            if "DryVan" in o.name:
                assert mx_z <= 4.115, f"{o.name} exceeds 4.11m: {mx_z:.3f}"
            if "ForkliftZone" in o.name:
                assert mx_z <= 4.505, f"{o.name} exceeds 4.50m: {mx_z:.3f}"

    bpy.context.preferences.filepaths.save_version = 0
    OUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND))

    bpy.ops.object.select_all(action='DESELECT')
    for o in bpy.data.objects:
        if o.type in ('MESH', 'EMPTY'):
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
    print(f"[DRYVAN] unique_tris={u_tris:,} | instanced_tris={i_tris:,} (<8,000) | size={OUT_GLB.stat().st_size/1024:.1f} KB")
    return u_tris, i_tris


if __name__ == "__main__":
    build_dryvan()
