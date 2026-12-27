#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_mb1_rear_raptor_annex.py
==============================
Constructs the standalone `MB1_Rear_Raptor_Annex` (M0.3) in Blender 5.1.2:
  - Outer envelope in Starfactory world coordinates:
      X in [-250.50, -205.50] (45.0 m)
      Y in [  44.60,   83.40] (38.8 m)
      Z in [   0.00,   12.00] (12.0 m)
    Stored centered at local origin (0, 0, 0) with custom property
    `world_origin_xyz = [-228.0, 64.0, 0.0]` for Starfactory/MapLibre placement.
  - Sealed vestibule to Mega Bay 1 (world X in [-205.50, -204.40], Y in [60.50, 67.50], Z in [0.00, 6.50]),
    aligned 1:1 with `Rear_Service_Door` (4.5 x 6.0 m, world X=-204.85, Y in [61.75, 66.25], Z in [0.00, 6.00],
    MB1 local Y_loc in [-2.25, +2.25]).
  - North McGregor loading dock: 2 bays at world X in [-236.0, -220.0], Y = 83.40
    (local X in [-8.0, +8.0], Y = +19.40) with canopy, bumpers, dock levelers, and articulated roll-up doors.
  - 6 toggleable MCH_23 install-lift-cart staging slots (1 MVP + 5 optional),
    plus floor pads/anchors for 45x MCH_24 racks (West X[-246.5,-231.5] Y[48,76]),
    MCH_40 (-215, 77.5, 0), MCH_25 (-218, 64, 0), and MCH_22 (-215, 52, 0).
  - Exports Perfil A WebGL GLB (< 35,000 instanced_tris, uncompressed glTF 2.0,
    Metallic <= 0.50, Roughness >= 0.36, Coat/Aniso/Transmission = 0.0).
"""

from __future__ import annotations

import math
import os
import sys
from pathlib import Path
from typing import List, Optional, Tuple

import bmesh
import bpy
from mathutils import Matrix, Vector

WORLD_CENTER = Vector((-228.00, 64.00, 0.00))

# Local dimensions (centered at WORLD_CENTER)
HX = 22.50   # X_loc in [-22.50, +22.50] => world [-250.50, -205.50]
HY = 19.40   # Y_loc in [-19.40, +19.40] => world [  44.60,   83.40]
HZ = 12.00   # Z in [0.00, 12.00]
WALL_T = 0.40

VEST_X0 = HX          # +22.50 => world -205.50
VEST_X1 = HX + 1.10   # +23.60 => world -204.40 (flush against MB1 outer -X wall)
VEST_Y = 3.50         # Y_loc in [-3.50, +3.50] => world [60.50, 67.50]
VEST_Z = 6.50
DOOR_HY = 2.25        # Rear_Service_Door 4.5 m wide (Y_loc in [-2.25, +2.25])
DOOR_H = 6.00         # Rear_Service_Door 6.0 m tall

OUT_BLEND = Path(
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\mb1_rear_raptor_annex.blend"
)
OUT_GLB = Path(
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\web_simulador\models\starbase\production_site\mb1_rear_raptor_annex.glb"
)


# ---------------------------------------------------------------------------
# Helpers (Blender 5.1.2 compliant, Perfil A WebGL clamped)
# ---------------------------------------------------------------------------

def hex_to_linear(h: str) -> Tuple[float, float, float, float]:
    h = h.lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    def s2l(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (s2l(rgb[0]), s2l(rgb[1]), s2l(rgb[2]), 1.0)


def make_webgl_mat(
    name: str,
    color_hex: str,
    metallic: float = 0.20,
    roughness: float = 0.48,
    emit_hex: Optional[str] = None,
    emit_strength: float = 0.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = hex_to_linear(color_hex)
    bsdf.inputs["Metallic"].default_value = min(max(float(metallic), 0.0), 0.50)
    bsdf.inputs["Roughness"].default_value = max(float(roughness), 0.36)
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.0
    if "Anisotropic" in bsdf.inputs:
        bsdf.inputs["Anisotropic"].default_value = 0.0
    if "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = 0.0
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


def bm_add_beam(bm: bmesh.types.BMesh, p0: Tuple[float, float, float], p1: Tuple[float, float, float], w: float, h: float, mat_idx: int = 0) -> None:
    a, b = Vector(p0), Vector(p1)
    d = b - a
    length = d.length
    if length < 1e-4:
        return
    quat = d.normalized().to_track_quat('X', 'Z')
    m = Matrix.Translation((a + b) * 0.5) @ quat.to_matrix().to_4x4() @ Matrix.Diagonal((length, w, h, 1.0))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    vset = set(res["verts"])
    for f in bm.faces:
        if all(v in vset for v in f.verts):
            f.material_index = mat_idx


def bm_add_ring_outline(bm: bmesh.types.BMesh, cx: float, cy: float, z0: float, z1: float, r_in: float, r_out: float, segs: int = 24, mat_idx: int = 0) -> None:
    for i in range(segs):
        a0 = 2.0 * math.pi * i / segs
        a1 = 2.0 * math.pi * (i + 1) / segs
        p0 = bm.verts.new((cx + r_in * math.cos(a0), cy + r_in * math.sin(a0), z0))
        p1 = bm.verts.new((cx + r_out * math.cos(a0), cy + r_out * math.sin(a0), z0))
        p2 = bm.verts.new((cx + r_out * math.cos(a1), cy + r_out * math.sin(a1), z0))
        p3 = bm.verts.new((cx + r_in * math.cos(a1), cy + r_in * math.sin(a1), z0))
        q0 = bm.verts.new((cx + r_in * math.cos(a0), cy + r_in * math.sin(a0), z1))
        q1 = bm.verts.new((cx + r_out * math.cos(a0), cy + r_out * math.sin(a0), z1))
        q2 = bm.verts.new((cx + r_out * math.cos(a1), cy + r_out * math.sin(a1), z1))
        q3 = bm.verts.new((cx + r_in * math.cos(a1), cy + r_in * math.sin(a1), z1))
        for verts in ((q0, q1, q2, q3), (p3, p2, p1, p0), (p0, p1, q1, q0), (p2, p3, q3, q2)):
            f = bm.faces.new(verts)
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


def obj_from_bm(
    name: str,
    bm: bmesh.types.BMesh,
    col: bpy.types.Collection,
    mats: List[bpy.types.Material],
    parent: Optional[bpy.types.Object] = None,
    loc: Tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    ensure_box_uv(me, scale=0.25)
    ob = bpy.data.objects.new(name, me)
    ob.location = loc
    col.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    return ob


def make_empty(name: str, col: bpy.types.Collection, parent: Optional[bpy.types.Object] = None, loc: Tuple[float, float, float] = (0.0, 0.0, 0.0), size: float = 1.0) -> bpy.types.Object:
    em = bpy.data.objects.new(name, None)
    em.empty_display_type = 'PLAIN_AXES'
    em.empty_display_size = size
    em.location = loc
    col.objects.link(em)
    if parent is not None:
        em.parent = parent
    return em


def reset_scene() -> bpy.types.Scene:
    scene = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
    for pool in (bpy.data.meshes, bpy.data.materials, bpy.data.lights, bpy.data.cameras, bpy.data.worlds):
        for item in list(pool):
            pool.remove(item)
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0
    scene.render.engine = 'BLENDER_EEVEE'
    return scene


def world_to_local(wx: float, wy: float, wz: float = 0.0) -> Tuple[float, float, float]:
    return (wx - WORLD_CENTER.x, wy - WORLD_CENTER.y, wz - WORLD_CENTER.z)


# ---------------------------------------------------------------------------
# Builder
# ---------------------------------------------------------------------------

def build_annex() -> Tuple[bpy.types.Object, int, int]:
    scene = reset_scene()
    col_ext = bpy.data.collections.new("01_Annex_Exterior_Envelope")
    col_int = bpy.data.collections.new("02_Annex_Interior_Structure")
    col_dock = bpy.data.collections.new("03_Annex_Vestibule_And_Dock")
    col_slots = bpy.data.collections.new("04_Annex_Staging_Slots")
    col_meta = bpy.data.collections.new("05_Annex_Cameras_Lights")
    for c in (col_ext, col_int, col_dock, col_slots, col_meta):
        scene.collection.children.link(c)

    mats = {
        "ext_anthracite": make_webgl_mat("Annex_Ext_Anthracite", "#2C3138", metallic=0.38, roughness=0.48),
        "ext_trim": make_webgl_mat("Annex_Ext_Trim_Dark", "#1E2228", metallic=0.40, roughness=0.50),
        "roof": make_webgl_mat("Annex_Roof_Membrane", "#5A5F66", metallic=0.10, roughness=0.72),
        "hvac": make_webgl_mat("Annex_HVAC_Grey", "#BCC2C9", metallic=0.28, roughness=0.46),
        "int_liner": make_webgl_mat("Annex_Int_Liner_Light", "#B8C0C8", metallic=0.32, roughness=0.48),
        "steel_dark": make_webgl_mat("Annex_Steel_Dark", "#3A4048", metallic=0.46, roughness=0.46),
        "steel_white": make_webgl_mat("Annex_Steel_White", "#E2E6EB", metallic=0.22, roughness=0.42),
        "concrete": make_webgl_mat("Annex_Floor_Concrete", "#9BA2AA", metallic=0.04, roughness=0.52),
        "yellow": make_webgl_mat("Annex_Safety_Yellow", "#E5B822", metallic=0.16, roughness=0.40),
        "door_fabric": make_webgl_mat("Annex_Rollup_Door", "#525862", metallic=0.14, roughness=0.58),
        "dock_rubber": make_webgl_mat("Annex_Dock_Seal_Black", "#1A1D22", metallic=0.04, roughness=0.76),
        "rack_blue": make_webgl_mat("Annex_Rack_Frame_Blue", "#285078", metallic=0.35, roughness=0.44),
        "raptor_proxy": make_webgl_mat("Annex_Slot_Proxy_Slate", "#4A525D", metallic=0.38, roughness=0.44),
        "led": make_webgl_mat("Annex_LED_5000K", "#F4F8FF", metallic=0.0, roughness=0.38, emit_hex="#F4F8FF", emit_strength=6.0),
        "beacon": make_webgl_mat("Annex_Beacon_Red", "#FF2A1A", metallic=0.0, roughness=0.38, emit_hex="#FF2A1A", emit_strength=6.0),
        "mvp_green": make_webgl_mat("Annex_Slot_MVP_Green", "#28A860", metallic=0.10, roughness=0.44),
    }

    root = make_empty("MB1_Rear_Raptor_Annex_Root", col_ext, size=4.0)
    root["world_origin_xyz"] = [float(WORLD_CENTER.x), float(WORLD_CENTER.y), float(WORLD_CENTER.z)]
    root["footprint_world_x"] = [-250.50, -205.50]
    root["footprint_world_y"] = [44.60, 83.40]
    root["height_z"] = 12.00
    root["vestibule_world_x"] = [-205.50, -204.40]
    root["vestibule_world_y"] = [60.50, 67.50]
    root["rear_service_door_mb1_local_y"] = [-2.25, 2.25]
    root["rear_service_door_height_z"] = 6.00

    # --- 1. EXTERIOR ENVELOPE (hollow walls, openings for Vestibule +X and 2 McGregor dock bays +Y) ---
    # Dock bays in world X in [-236.0, -220.0] => local X in [-8.0, +8.0], Y = +19.40
    # Bay 1: X_loc in [-6.8, -2.0] (4.8 x 5.0 m), Bay 2: X_loc in [+2.0, +6.8] (4.8 x 5.0 m)
    bm_ext = bmesh.new()
    # West wall (-X)
    bm_add_box(bm_ext, -HX, -HX + WALL_T, -HY, HY, 0.0, HZ, 0)
    # South wall (-Y)
    bm_add_box(bm_ext, -HX, HX, -HY, -HY + WALL_T, 0.0, HZ, 0)
    # East wall (+X) carved for Rear_Service_Door (Y_loc in [-2.25, +2.25], Z in [0.0, 6.00])
    bm_add_box(bm_ext, HX - WALL_T, HX, -HY, -DOOR_HY, 0.0, HZ, 0)
    bm_add_box(bm_ext, HX - WALL_T, HX, DOOR_HY, HY, 0.0, HZ, 0)
    bm_add_box(bm_ext, HX - WALL_T, HX, -DOOR_HY, DOOR_HY, DOOR_H, HZ, 0)
    # North wall (+Y) carved for 2 McGregor loading dock bays: [-6.8, -2.0] and [+2.0, +6.8], Z in [0.0, 5.0]
    bm_add_box(bm_ext, -HX, -6.8, HY - WALL_T, HY, 0.0, HZ, 0)
    bm_add_box(bm_ext, -2.0, 2.0, HY - WALL_T, HY, 0.0, HZ, 0)
    bm_add_box(bm_ext, 6.8, HX, HY - WALL_T, HY, 0.0, HZ, 0)
    bm_add_box(bm_ext, -6.8, -2.0, HY - WALL_T, HY, 5.0, HZ, 0)
    bm_add_box(bm_ext, 2.0, 6.8, HY - WALL_T, HY, 5.0, HZ, 0)
    # Corner pilasters and plinth trim (Z=0..2.4)
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            bm_add_box(bm_ext, sx * HX - 0.35, sx * HX + 0.35, sy * HY - 0.35, sy * HY + 0.35, 0.0, HZ + 0.65, 1)
    # Plinth bands
    bm_add_box(bm_ext, -HX - 0.06, -HX, -HY, HY, 0.0, 2.2, 1)
    bm_add_box(bm_ext, -HX, HX, -HY - 0.06, -HY, 0.0, 2.2, 1)
    bm_add_box(bm_ext, -HX, -6.8, HY, HY + 0.06, 0.0, 2.2, 1)
    bm_add_box(bm_ext, -2.0, 2.0, HY, HY + 0.06, 0.0, 2.2, 1)
    bm_add_box(bm_ext, 6.8, HX, HY, HY + 0.06, 0.0, 2.2, 1)
    # Vertical rib pilasters every 7.5 m for silhouette detail (matching MB1 industrial cladding)
    for px in (-15.0, -7.5, 0.0, 7.5, 15.0):
        bm_add_box(bm_ext, px - 0.16, px + 0.16, -HY - 0.10, -HY, 0.0, HZ, 1)
        if abs(px) > 7.0 or abs(px) < 0.5:
            bm_add_box(bm_ext, px - 0.16, px + 0.16, HY, HY + 0.10, 0.0, HZ, 1)
    for py in (-12.0, -6.0, 0.0, 6.0, 12.0):
        bm_add_box(bm_ext, -HX - 0.10, -HX, py - 0.16, py + 0.16, 0.0, HZ, 1)
        if abs(py) > 3.5:
            bm_add_box(bm_ext, HX, HX + 0.10, py - 0.16, py + 0.16, 0.0, HZ, 1)
    obj_from_bm("Annex_Shell_Exterior", bm_ext, col_ext, [mats["ext_anthracite"], mats["ext_trim"]], parent=root)

    # Roof slab, membrane, parapet, 4 HVAC units, 2 exhaust stacks, 4 corner beacons
    bm_rf = bmesh.new()
    bm_add_box(bm_rf, -HX + 0.05, HX - 0.05, -HY + 0.05, HY - 0.05, HZ - 0.35, HZ, 0)
    # Parapet (0.75 m high)
    tp = 0.35
    bm_add_box(bm_rf, -HX, HX, -HY, -HY + tp, HZ, HZ + 0.75, 1)
    bm_add_box(bm_rf, -HX, HX, HY - tp, HY, HZ, HZ + 0.75, 1)
    bm_add_box(bm_rf, -HX, -HX + tp, -HY, HY, HZ, HZ + 0.75, 1)
    bm_add_box(bm_rf, HX - tp, HX, -HY, HY, HZ, HZ + 0.75, 1)
    # 4 rooftop HVAC units (clean air handling for Raptor integration bay)
    for hx_c, hy_c in ((-14.0, -10.5), (-14.0, 10.5), (12.0, -10.5), (12.0, 10.5)):
        bm_add_box(bm_rf, hx_c - 2.3, hx_c + 2.3, hy_c - 1.3, hy_c + 1.3, HZ, HZ + 1.35, 2)
        bm_add_box(bm_rf, hx_c - 1.4, hx_c - 0.4, hy_c - 0.5, hy_c + 0.5, HZ + 1.35, HZ + 1.50, 1)
        bm_add_box(bm_rf, hx_c + 0.4, hx_c + 1.4, hy_c - 0.5, hy_c + 0.5, HZ + 1.35, HZ + 1.50, 1)
    # 4 corner aviation/safety beacons
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            bm_add_box(bm_rf, sx * (HX - 0.35) - 0.14, sx * (HX - 0.35) + 0.14, sy * (HY - 0.35) - 0.14, sy * (HY - 0.35) + 0.14, HZ + 0.75, HZ + 1.15, 3)
    obj_from_bm("Annex_Roof_And_HVAC", bm_rf, col_ext, [mats["roof"], mats["ext_trim"], mats["hvac"], mats["beacon"]], parent=root)

    # --- 2. INTERIOR SLAB, LINER, PORTAL FRAMES, LED HIGH-BAY ---
    bm_fl = bmesh.new()
    # Main slab Z in [-0.30, 0.00]
    bm_add_box(bm_fl, -HX, HX, -HY, HY, -0.30, 0.00, 0)
    # Vestibule continuous concrete floor into MB1 wall
    bm_add_box(bm_fl, HX, VEST_X1, -DOOR_HY - 0.10, DOOR_HY + 0.10, -0.30, 0.00, 0)
    # Exterior North loading dock concrete apron (world Y in [83.4, 91.4])
    bm_add_box(bm_fl, -12.0, 12.0, HY, HY + 8.0, -0.30, 0.00, 0)
    # Safety yellow main transfer aisle from vestibule (X=+23.5) West to MCH_23 lane (X=-2.0) and North dock (Y=+19.4)
    for sy in (-2.25, 2.25):
        bm_add_box(bm_fl, -2.5, VEST_X1, sy - 0.08, sy + 0.08, 0.002, 0.012, 1)
    # Cross aisle connecting North dock bays to staging line
    for sx in (-8.2, 8.2):
        bm_add_box(bm_fl, sx - 0.08, sx + 0.08, -16.5, HY - 0.5, 0.002, 0.012, 1)
    # MCH_25 circular workstand floor ring at world (-218, 64) => local (+10.0, 0.0)
    m25_x, m25_y, _ = world_to_local(-218.0, 64.0, 0.0)
    bm_add_ring_outline(bm_fl, m25_x, m25_y, 0.002, 0.012, 5.65, 5.85, segs=32, mat_idx=1)
    # MCH_40 workshop pad outline at world (-215, 77.5) => local (+13.0, +13.5)
    m40_x, m40_y, _ = world_to_local(-215.0, 77.5, 0.0)
    for (a, b, c, d) in (
        (m40_x - 4.1, m40_x + 4.1, m40_y - 3.1, m40_y - 2.95),
        (m40_x - 4.1, m40_x + 4.1, m40_y + 2.95, m40_y + 3.1),
        (m40_x - 4.1, m40_x - 3.95, m40_y - 3.1, m40_y + 3.1),
        (m40_x + 3.95, m40_x + 4.1, m40_y - 3.1, m40_y + 3.1),
    ):
        bm_add_box(bm_fl, a, b, c, d, 0.002, 0.012, 1)
    # MCH_22 FTS kit pad outline at world (-215, 52.0) => local (+13.0, -12.0)
    m22_x, m22_y, _ = world_to_local(-215.0, 52.0, 0.0)
    for (a, b, c, d) in (
        (m22_x - 1.8, m22_x + 1.8, m22_y - 1.3, m22_y - 1.18),
        (m22_x - 1.8, m22_x + 1.8, m22_y + 1.18, m22_y + 1.3),
        (m22_x - 1.8, m22_x - 1.68, m22_y - 1.3, m22_y + 1.3),
        (m22_x + 1.68, m22_x + 1.8, m22_y - 1.3, m22_y + 1.3),
    ):
        bm_add_box(bm_fl, a, b, c, d, 0.002, 0.012, 1)
    # West Raptor rack zone border (world X[-246.5,-231.5], Y[48,76])
    rx0, ry0, _ = world_to_local(-247.9, 46.6)
    rx1, ry1, _ = world_to_local(-231.1, 77.4)
    for (a, b, c, d) in (
        (rx0, rx1, ry0 - 0.10, ry0 + 0.05),
        (rx0, rx1, ry1 - 0.05, ry1 + 0.10),
        (rx0 - 0.10, rx0 + 0.05, ry0, ry1),
        (rx1 - 0.05, rx1 + 0.10, ry0, ry1),
    ):
        bm_add_box(bm_fl, a, b, c, d, 0.002, 0.012, 1)
    obj_from_bm("Annex_Floor_Slab_Markings", bm_fl, col_int, [mats["concrete"], mats["yellow"]], parent=root)

    # Interior wall liner panels (thin 0.08 m light grey corrugated liner inside outer walls)
    bm_ln = bmesh.new()
    bm_add_box(bm_ln, -HX + WALL_T, -HX + WALL_T + 0.08, -HY + WALL_T, HY - WALL_T, 0.0, HZ - 0.35, 0)
    bm_add_box(bm_ln, -HX + WALL_T, HX - WALL_T, -HY + WALL_T, -HY + WALL_T + 0.08, 0.0, HZ - 0.35, 0)
    # East liner around Rear_Service_Door
    bm_add_box(bm_ln, HX - WALL_T - 0.08, HX - WALL_T, -HY + WALL_T, -DOOR_HY, 0.0, HZ - 0.35, 0)
    bm_add_box(bm_ln, HX - WALL_T - 0.08, HX - WALL_T, DOOR_HY, HY - WALL_T, 0.0, HZ - 0.35, 0)
    bm_add_box(bm_ln, HX - WALL_T - 0.08, HX - WALL_T, -DOOR_HY, DOOR_HY, DOOR_H, HZ - 0.35, 0)
    # North liner around dock bays
    bm_add_box(bm_ln, -HX + WALL_T, -6.8, HY - WALL_T - 0.08, HY - WALL_T, 0.0, HZ - 0.35, 0)
    bm_add_box(bm_ln, -2.0, 2.0, HY - WALL_T - 0.08, HY - WALL_T, 0.0, HZ - 0.35, 0)
    bm_add_box(bm_ln, 6.8, HX - WALL_T, HY - WALL_T - 0.08, HY - WALL_T, 0.0, HZ - 0.35, 0)
    bm_add_box(bm_ln, -6.8, -2.0, HY - WALL_T - 0.08, HY - WALL_T, 5.0, HZ - 0.35, 0)
    bm_add_box(bm_ln, 2.0, 6.8, HY - WALL_T - 0.08, HY - WALL_T, 5.0, HZ - 0.35, 0)
    obj_from_bm("Annex_Int_Wall_Liner", bm_ln, col_int, [mats["int_liner"]], parent=root)

    # Interior steel portal frames (columns along N/S walls + roof trusses Z=10.2..11.6 + overhead monorail runway over MCH_25)
    bm_st = bmesh.new()
    frame_xs = [-21.6, -14.4, -7.2, 0.0, 7.2, 14.4, 21.6]
    for fx in frame_xs:
        # Columns inside N/S walls (skip blocking dock bay openings [-6.8,-2.0] and [2.0,6.8])
        bm_add_box(bm_st, fx - 0.22, fx + 0.22, -HY + 0.50, -HY + 0.94, 0.0, 11.6, 0)
        if not (-6.9 <= fx <= -1.9 or 1.9 <= fx <= 6.9):
            bm_add_box(bm_st, fx - 0.22, fx + 0.22, HY - 0.94, HY - 0.50, 0.0, 11.6, 0)
        # Pratt roof truss chords
        bm_add_box(bm_st, fx - 0.16, fx + 0.16, -HY + 0.65, HY - 0.65, 10.20, 10.48, 1)
        bm_add_box(bm_st, fx - 0.16, fx + 0.16, -HY + 0.65, HY - 0.65, 11.35, 11.63, 1)
        for wy in (-15.0, -9.0, -3.0, 3.0, 9.0, 15.0):
            bm_add_box(bm_st, fx - 0.10, fx + 0.10, wy - 0.10, wy + 0.10, 10.48, 11.35, 1)
            if wy < 15.0:
                bm_add_beam(bm_st, (fx, wy, 10.35), (fx, wy + 6.0, 11.45), 0.12, 0.12, 1)
    # East wall jamb columns flanking Rear_Service_Door (Y_loc = +/- 2.60)
    for sy in (-2.60, 2.60):
        bm_add_box(bm_st, HX - 0.80, HX - 0.40, sy - 0.24, sy + 0.24, 0.0, 11.6, 0)
    bm_add_box(bm_st, HX - 0.82, HX - 0.38, -2.60, 2.60, DOOR_H, DOOR_H + 0.42, 0)
    # Longitudinal purlins
    for py in (-12.0, -6.0, 0.0, 6.0, 12.0):
        bm_add_box(bm_st, -HX + 0.6, HX - 0.6, py - 0.10, py + 0.10, 11.55, 11.70, 1)
    # 10t overhead monorail runway girders over MCH_25 & MCH_23 lane (Y_loc in [-7.5, +7.5], X_loc in [-1.0, +21.5])
    for ry in (-7.2, 7.2):
        bm_add_box(bm_st, -1.5, 21.6, ry - 0.20, ry + 0.20, 8.20, 8.75, 2)
    # Parked light hoist bridge at X_loc = +10.0 (centered over MCH_25)
    bm_add_box(bm_st, 9.65, 10.35, -7.4, 7.4, 8.75, 9.35, 1)
    bm_add_box(bm_st, 9.55, 10.45, -0.65, 0.65, 8.30, 8.85, 2)
    obj_from_bm("Annex_Struct_Portal_And_Runway", bm_st, col_int, [mats["steel_dark"], mats["steel_white"], mats["yellow"]], parent=root)

    # LED High-bay ceiling fixtures (3x4 = 12 simple housings)
    bm_led = bmesh.new()
    for lx in (-15.0, -5.0, 5.0, 15.0):
        for ly in (-12.0, 0.0, 12.0):
            bm_add_box(bm_led, lx - 0.65, lx + 0.65, ly - 0.35, ly + 0.35, 10.02, 10.18, 0)
            bm_add_box(bm_led, lx - 0.56, lx + 0.56, ly - 0.28, ly + 0.28, 9.96, 10.04, 1)
    obj_from_bm("Annex_LED_HighBay_Fixtures", bm_led, col_int, [mats["steel_dark"], mats["led"]], parent=root)

    # --- 3. SEALED VESTIBULE TO MB1 & NORTH MCGREGOR LOADING DOCK ---
    bm_vs = bmesh.new()
    # Vestibule outer box: X_loc [22.50, 23.60] (world [-205.50, -204.40]), Y_loc [-3.50, +3.50], Z [0.00, 6.50]
    # Hollow walls leaving Y_loc [-2.25, +2.25], Z [0.00, 6.00] 100% open to MB1 Rear_Service_Door!
    bm_add_box(bm_vs, VEST_X0, VEST_X1, -VEST_Y, -DOOR_HY, 0.0, VEST_Z, 0)
    bm_add_box(bm_vs, VEST_X0, VEST_X1, DOOR_HY, VEST_Y, 0.0, VEST_Z, 0)
    bm_add_box(bm_vs, VEST_X0, VEST_X1, -VEST_Y, VEST_Y, DOOR_H, VEST_Z, 0)
    # Weather seal gasket flange pressing cleanly to MB1 wall at X_loc = +23.60
    bm_add_box(bm_vs, VEST_X1 - 0.14, VEST_X1 + 0.02, -VEST_Y - 0.08, -DOOR_HY, 0.0, VEST_Z + 0.08, 1)
    bm_add_box(bm_vs, VEST_X1 - 0.14, VEST_X1 + 0.02, DOOR_HY, VEST_Y + 0.08, 0.0, VEST_Z + 0.08, 1)
    bm_add_box(bm_vs, VEST_X1 - 0.14, VEST_X1 + 0.02, -VEST_Y - 0.08, VEST_Y + 0.08, DOOR_H, VEST_Z + 0.08, 1)
    # Yellow bollard/crash guard inside vestibule edges
    for by in (-DOOR_HY - 0.15, DOOR_HY + 0.15):
        bm_add_box(bm_vs, VEST_X0 - 0.12, VEST_X0 + 0.12, by - 0.12, by + 0.12, 0.0, 1.35, 2)
    obj_from_bm("Annex_Vestibule_Sealed_MB1", bm_vs, col_dock, [mats["ext_anthracite"], mats["dock_rubber"], mats["yellow"]], parent=root)

    # Articulated vestibule fire/airlock roll-up door (default open Z = 5.90 m so pass-through is unobstructed)
    ctrl_vest = make_empty("CTRL_Annex_Vestibule_Door_OpenZ", col_dock, parent=root, loc=(VEST_X0 + 0.25, 0.0, 0.0), size=1.5)
    ctrl_vest["range_z_m"] = [0.0, 5.95]
    ctrl_vest["default_open_z_m"] = 5.90
    bm_vd = bmesh.new()
    bm_add_box(bm_vd, -0.08, 0.08, -DOOR_HY + 0.08, DOOR_HY - 0.08, 0.0, 5.90, 0)
    vd_obj = obj_from_bm("Annex_Vestibule_Door_Leaf", bm_vd, col_dock, [mats["door_fabric"]], parent=ctrl_vest, loc=(0.0, 0.0, 5.90))
    vd_obj["note"] = "Open by default so Raptor cart passes cleanly into MB1 Rear_Service_Door"

    # North McGregor Loading Dock (2 bays at X_loc in [-8.0, +8.0], Y_loc = +19.40)
    bm_dk = bmesh.new()
    # Canopy awning spanning both bays
    bm_add_box(bm_dk, -8.5, 8.5, HY, HY + 3.2, 5.50, 5.95, 0)
    for cx in (-8.2, 0.0, 8.2):
        bm_add_beam(bm_dk, (cx, HY, 6.95), (cx, HY + 2.9, 5.95), 0.14, 0.14, 0)
    for bx0, bx1 in ((-6.8, -2.0), (2.0, 6.8)):
        # Black weather dock seal frame
        bm_add_box(bm_dk, bx0 - 0.35, bx0, HY, HY + 0.48, 0.0, 5.30, 1)
        bm_add_box(bm_dk, bx1, bx1 + 0.35, HY, HY + 0.48, 0.0, 5.30, 1)
        bm_add_box(bm_dk, bx0 - 0.35, bx1 + 0.35, HY, HY + 0.48, 5.00, 5.35, 1)
        # Yellow safety bumpers and hydraulic leveler plate
        bm_add_box(bm_dk, bx0 + 0.2, bx1 - 0.2, HY - 0.2, HY + 1.6, 0.005, 0.06, 2)
        for sx in (bx0 - 0.55, bx1 + 0.55):
            bm_add_box(bm_dk, sx - 0.12, sx + 0.12, HY + 0.35, HY + 0.60, 0.0, 1.30, 3)
    obj_from_bm("Annex_North_McGregor_Dock", bm_dk, col_dock, [mats["ext_trim"], mats["dock_rubber"], mats["steel_dark"], mats["yellow"]], parent=root)

    # 2 articulated dock doors
    for idx, cx in enumerate((-4.4, 4.4), 1):
        ctrl_d = make_empty(f"CTRL_Annex_DockDoor_{idx}_OpenZ", col_dock, parent=root, loc=(cx, HY - 0.20, 0.0), size=1.2)
        ctrl_d["range_z_m"] = [0.0, 4.85]
        ctrl_d["default_open_z_m"] = 0.0
        bm_dd = bmesh.new()
        bm_add_box(bm_dd, -2.35, 2.35, -0.08, 0.08, 0.0, 4.95, 0)
        obj_from_bm(f"Annex_DockDoor_{idx}_Leaf", bm_dd, col_dock, [mats["door_fabric"]], parent=ctrl_d)

    # --- 4. 45x INSTANCED MCH_24 RACK BAYS (WEST X[-246.5,-231.5], Y[48,76]) ---
    # Shared low-poly mesh proxy (4 boxes = 48 tris per rack, true instanced mesh data!)
    bm_rk = bmesh.new()
    # Base skid + 4 uprights + cross frame representing 2.72 x 2.73 x 2.60 m Raptor transport rack
    bm_add_box(bm_rk, -1.25, 1.25, -1.25, 1.25, 0.0, 0.18, 0)
    for sx in (-1.15, 1.15):
        for sy in (-1.15, 1.15):
            bm_add_box(bm_rk, sx - 0.08, sx + 0.08, sy - 0.08, sy + 0.08, 0.18, 2.45, 0)
    bm_add_box(bm_rk, -1.20, 1.20, -1.20, 1.20, 2.32, 2.48, 0)
    bm_add_box(bm_rk, -0.92, 0.92, -0.92, 0.92, 0.18, 2.25, 1)  # Raptor shroud proxy
    bmesh.ops.recalc_face_normals(bm_rk, faces=bm_rk.faces)
    me_rack = bpy.data.meshes.new("Annex_MCH24_Rack_Proxy_Mesh")
    bm_rk.to_mesh(me_rack)
    bm_rk.free()
    me_rack.materials.append(mats["rack_blue"])
    me_rack.materials.append(mats["raptor_proxy"])
    ensure_box_uv(me_rack, scale=0.5)

    rack_xs_world = [-246.5, -243.0, -239.5, -236.0, -232.5]  # 5 cols
    rack_ys_world = [48.0, 51.5, 55.0, 58.5, 62.0, 65.5, 69.0, 72.5, 76.0]  # 9 rows => 45 racks!
    r_idx = 1
    for wx in rack_xs_world:
        for wy in rack_ys_world:
            ro = bpy.data.objects.new(f"Annex_MCH24_Rack_{r_idx:02d}", me_rack)
            ro.location = world_to_local(wx, wy, 0.0)
            ro.parent = root
            col_slots.objects.link(ro)
            r_idx += 1

    # --- 5. 6 TOGGLEABLE MCH_23 SLOTS (1 MVP + 5 OPTIONAL) + ANCHORS FOR MCH_25/22/40 ---
    mch23_slots = [
        ("Slot_MCH23_01_MVP", -226.8, 64.0, True),
        ("Slot_MCH23_02_Opt", -226.8, 59.5, False),
        ("Slot_MCH23_03_Opt", -226.8, 68.5, False),
        ("Slot_MCH23_04_Opt", -226.8, 55.0, False),
        ("Slot_MCH23_05_Opt", -226.8, 73.0, False),
        ("Slot_MCH23_06_Opt", -226.8, 50.5, False),
    ]
    for sname, wx, wy, is_mvp in mch23_slots:
        lx, ly, lz = world_to_local(wx, wy, 0.0)
        slot_em = make_empty(sname, col_slots, parent=root, loc=(lx, ly, lz), size=0.9)
        slot_em["asset_id"] = "MCH_23_raptor_install_lift_cart"
        slot_em["is_mvp"] = is_mvp
        slot_em["world_xyz"] = [wx, wy, 0.0]
        # Painted pad marker (thin quad outline, 12 tris)
        bm_pd = bmesh.new()
        bm_add_box(bm_pd, -1.45, 1.45, -0.95, 0.95, 0.004, 0.020, 0)
        pad_mat = mats["mvp_green"] if is_mvp else mats["yellow"]
        obj_from_bm(f"{sname}_Pad", bm_pd, col_slots, [pad_mat], parent=slot_em)

    for aname, aid, wx, wy in (
        ("Anchor_MCH25_Workstand", "MCH_25_megabay_engine_workstand", -218.0, 64.0),
        ("Anchor_MCH22_FTSKit", "MCH_22_fts_arming_kit", -215.0, 52.0),
        ("Anchor_MCH40_Props", "MCH_40_workshop_props_pack", -215.0, 77.5),
    ):
        aem = make_empty(aname, col_slots, parent=root, loc=world_to_local(wx, wy, 0.0), size=1.4)
        aem["asset_id"] = aid
        aem["world_xyz"] = [wx, wy, 0.0]

    # --- 6. BASIC LIGHTING & AUDIT CAMERA (excluded from GLB export) ---
    sun_d = bpy.data.lights.new("Annex_Sun", 'SUN')
    sun_d.energy = 3.2
    sun_o = bpy.data.objects.new("Annex_Sun", sun_d)
    sun_o.rotation_euler = (math.radians(52), math.radians(15), math.radians(-30))
    col_meta.objects.link(sun_o)

    cam_d = bpy.data.cameras.new("Annex_Cam_3Quarter")
    cam_d.lens = 28.0
    cam_o = bpy.data.objects.new("Annex_Cam_3Quarter", cam_d)
    cam_o.location = (42.0, 38.0, 26.0)
    cam_o.rotation_euler = (Vector((0.0, 0.0, 5.0)) - cam_o.location).to_track_quat('-Z', 'Y').to_euler()
    col_meta.objects.link(cam_o)
    scene.camera = cam_o

    # Compute true unique + instanced tris
    bpy.context.view_layer.update()
    u_tris = 0
    for me in bpy.data.meshes:
        me.calc_loop_triangles()
        u_tris += len(me.loop_triangles)
    i_tris = sum(len(o.data.loop_triangles) for o in bpy.data.objects if o.type == 'MESH' and o.data)

    # Save .blend without .blend1
    bpy.context.preferences.filepaths.save_version = 0
    OUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND))
    print(f"[ANNEX] Saved {OUT_BLEND} | unique_tris={u_tris:,} | instanced_tris={i_tris:,}")

    # Export uncompressed glTF 2.0 Perfil A GLB (MESH + EMPTY only, no cameras/lights)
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
    print(f"[ANNEX] Exported {OUT_GLB} ({OUT_GLB.stat().st_size / 1024:.1f} KB)")
    return root, u_tris, i_tris


if __name__ == "__main__":
    build_annex()
