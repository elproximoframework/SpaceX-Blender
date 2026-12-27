#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_w8_st16_to_st22.py
========================
Builds all 7 W8_block3_v3 machinery assets (MCH_42..MCH_48) and 7 station GLBs
(st16_header_tanks.glb .. st22_payload_bay_variants.glb) for Block A4 / M0.5:
  - .blend in Blender/starbase/machinery_library/W8_block3_v3/<MCH_ID>.blend
  - Machinery GLB in web_simulador/models/starbase/machinery/<MCH_ID>.glb (< 18,000 inst_tris)
  - Station GLB in web_simulador/models/starbase/production_site/<st_glb> (< 18,000 inst_tris)
  - spec_3d.json in data/dossiers/machinery/<MCH_ID>/spec_3d.json
  - QA contact sheet (with 1.75 m human scale ref) in machinery_library/qa_previews/<MCH_ID>_sheet.png
  - Verifies 0 AABB collisions across all 29 Starfactory boxes against sf_common.py.
"""

from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

BASE = Path(r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship")
W8_DIR = BASE / "Blender" / "starbase" / "machinery_library" / "W8_block3_v3"
QA_DIR = BASE / "Blender" / "starbase" / "machinery_library" / "qa_previews"
MCH_GLB_DIR = BASE / "web_simulador" / "models" / "starbase" / "machinery"
ST_GLB_DIR = BASE / "web_simulador" / "models" / "starbase" / "production_site"
DOSSIER_DIR = BASE / "data" / "dossiers" / "machinery"


def hex_lin(h: str) -> Tuple[float, float, float, float]:
    h = h.lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    def s2l(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (s2l(rgb[0]), s2l(rgb[1]), s2l(rgb[2]), 1.0)


def reset_scene() -> bpy.types.Scene:
    scene = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
    for pool in (bpy.data.meshes, bpy.data.materials, bpy.data.lights, bpy.data.cameras, bpy.data.armatures, bpy.data.worlds):
        for item in list(pool):
            pool.remove(item)
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0
    scene.render.engine = 'BLENDER_EEVEE'
    return scene


def make_mat(name: str, hex_col: str, metallic: float = 0.30, roughness: float = 0.46, emit_hex: Optional[str] = None, estr: float = 0.0) -> bpy.types.Material:
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = hex_lin(hex_col)
    bsdf.inputs["Metallic"].default_value = min(max(float(metallic), 0.0), 0.50)
    bsdf.inputs["Roughness"].default_value = max(float(roughness), 0.36)
    for s in ("Coat Weight", "Anisotropic", "Transmission Weight"):
        if s in bsdf.inputs:
            bsdf.inputs[s].default_value = 0.0
    if emit_hex and estr > 0.0:
        bsdf.inputs["Emission Color"].default_value = hex_lin(emit_hex)
        bsdf.inputs["Emission Strength"].default_value = float(estr)
    m.diffuse_color = hex_lin(hex_col)
    return m


def make_palette() -> Dict[str, bpy.types.Material]:
    return {
        "steel_dark": make_mat("W8_Steel_Dark", "#2E343D", 0.48, 0.46),
        "steel_mid": make_mat("W8_Steel_Mid", "#5A626D", 0.46, 0.44),
        "steel_304l": make_mat("W8_Steel_304L", "#C6CCD2", 0.50, 0.36),
        "white": make_mat("W8_Coat_White", "#E5E9EE", 0.18, 0.42),
        "yellow": make_mat("W8_Safety_Yellow", "#E5B420", 0.16, 0.40),
        "orange": make_mat("W8_Safety_Orange", "#D96620", 0.16, 0.42),
        "blue": make_mat("W8_CNC_Blue", "#1E4F82", 0.28, 0.42),
        "cyan": make_mat("W8_Laser_Cyan", "#2299DD", 0.0, 0.36, "#33BBFF", 4.5),
        "green": make_mat("W8_Status_Green", "#28B860", 0.0, 0.36, "#28D068", 4.0),
        "red": make_mat("W8_Safety_Red", "#CC2E28", 0.12, 0.44),
        "concrete": make_mat("W8_Floor_Pad", "#7F868E", 0.04, 0.58),
        "copper": make_mat("W8_Copper_Cryo", "#B87344", 0.48, 0.40),
        "human": make_mat("W8_ScaleRef_175m", "#D65A30", 0.0, 0.65),
    }


def bm_box(bm: bmesh.types.BMesh, x0: float, x1: float, y0: float, y1: float, z0: float, z1: float, mi: int = 0) -> None:
    cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
    m = Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((max(1e-4, abs(x1 - x0)), max(1e-4, abs(y1 - y0)), max(1e-4, abs(z1 - z0)), 1.0))
    r = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    vs = set(r["verts"])
    for f in bm.faces:
        if all(v in vs for v in f.verts):
            f.material_index = mi


def bm_cyl(bm: bmesh.types.BMesh, c: Tuple[float, float, float], r: float, depth: float, axis: str = 'Z', segs: int = 16, mi: int = 0) -> None:
    rot = Matrix.Identity(4)
    if axis == 'X':
        rot = Matrix.Rotation(math.pi * 0.5, 4, 'Y')
    elif axis == 'Y':
        rot = Matrix.Rotation(math.pi * 0.5, 4, 'X')
    res = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r, radius2=r, depth=depth, matrix=Matrix.Translation(c) @ rot)
    vs = set(res["verts"])
    for f in bm.faces:
        if all(v in vs for v in f.verts):
            f.material_index = mi


def bm_sphere(bm: bmesh.types.BMesh, c: Tuple[float, float, float], r: float, segs: int = 16, rings: int = 10, mi: int = 0) -> None:
    res = bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=r, matrix=Matrix.Translation(c))
    vs = set(res["verts"])
    for f in bm.faces:
        if all(v in vs for v in f.verts):
            f.material_index = mi


def bm_beam(bm: bmesh.types.BMesh, p0, p1, w: float, h: float, mi: int = 0) -> None:
    a, b = Vector(p0), Vector(p1)
    d = b - a
    if d.length < 1e-4:
        return
    q = d.normalized().to_track_quat('X', 'Z')
    m = Matrix.Translation((a + b) * 0.5) @ q.to_matrix().to_4x4() @ Matrix.Diagonal((d.length, w, h, 1.0))
    r = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    vs = set(r["verts"])
    for f in bm.faces:
        if all(v in vs for v in f.verts):
            f.material_index = mi


def ensure_box_uv(me: bpy.types.Mesh, scale: float = 0.5) -> None:
    bm = bmesh.new()
    bm.from_mesh(me)
    uvl = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                loop[uvl].uv = (co.x * scale, co.y * scale)
            elif ax >= ay and ax >= az:
                loop[uvl].uv = (co.y * scale, co.z * scale)
            else:
                loop[uvl].uv = (co.x * scale, co.z * scale)
    bm.to_mesh(me)
    bm.free()


def finish_obj(name: str, bm: bmesh.types.BMesh, col, mats: List[bpy.types.Material], parent=None, loc=(0, 0, 0)) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    ensure_box_uv(me)
    o = bpy.data.objects.new(name, me)
    o.location = loc
    col.objects.link(o)
    if parent is not None:
        o.parent = parent
    return o


def make_ctrl(name: str, col, parent, loc=(0, 0, 0), ctrl_type="translate_z", rng=(0.0, 1.0), default=0.0) -> bpy.types.Object:
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = 'PLAIN_AXES'
    e.empty_display_size = 0.6
    e.location = loc
    e["ctrl_type"] = ctrl_type
    e["range"] = list(rng)
    e["default"] = default
    col.objects.link(e)
    e.parent = parent
    return e


def export_objs_glb(objs: List[bpy.types.Object], out_path: Path) -> Tuple[int, int]:
    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action='DESELECT')
    u_seen = set()
    u_tris = 0
    i_tris = 0
    for o in objs:
        o.select_set(True)
        if o.type == 'MESH' and o.data:
            o.data.calc_loop_triangles()
            i_tris += len(o.data.loop_triangles)
            if o.data.name not in u_seen:
                u_seen.add(o.data.name)
                u_tris += len(o.data.loop_triangles)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(out_path),
        export_format='GLB',
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_materials='EXPORT',
        export_cameras=False,
        export_lights=False,
    )
    return u_tris, i_tris


def render_4view_sheet(target_objs: List[bpy.types.Object], title_id: str, out_png: Path) -> None:
    """Renders 4-view BLENDER_EEVEE studio QA contact sheet (1920x1080) with 1.75 m human scale reference."""
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = 960
    scene.render.resolution_y = 540
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 8

    # Measure bbox
    mn = Vector((1e9, 1e9, 1e9))
    mx = Vector((-1e9, -1e9, -1e9))
    for o in target_objs:
        if o.type == 'MESH':
            for c in o.bound_box:
                w = o.matrix_world @ Vector(c)
                mn.x = min(mn.x, w.x); mn.y = min(mn.y, w.y); mn.z = min(mn.z, w.z)
                mx.x = max(mx.x, w.x); mx.y = max(mx.y, w.y); mx.z = max(mx.z, w.z)
    center = (mn + mx) * 0.5
    span = max(mx.x - mn.x, mx.y - mn.y, mx.z - mn.z, 2.0)

    tmp_col = bpy.data.collections.new("_QA_TMP")
    scene.collection.children.link(tmp_col)

    # World bright studio backdrop
    world = bpy.data.worlds.new("_QA_World")
    world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (0.14, 0.16, 0.19, 1.0)
    bg.inputs["Strength"].default_value = 1.0
    prev_world = scene.world
    scene.world = world

    # Ground grid pad
    m_grd = make_mat("_QA_Ground", "#2A2F36", 0.05, 0.72)
    bm_g = bmesh.new()
    bm_box(bm_g, center.x - span * 1.4, center.x + span * 1.4, center.y - span * 1.4, center.y + span * 1.4, -0.05, 0.0, 0)
    finish_obj("_QA_Floor", bm_g, tmp_col, [m_grd])

    # 1.75 m human scale reference placed cleanly beside the machine
    m_hum = make_mat("_QA_Human", "#E06834", 0.0, 0.62)
    hx = mx.x + 1.25
    hy = mn.y + 0.6
    bm_h = bmesh.new()
    bm_cyl(bm_h, (hx, hy, 0.42), 0.14, 0.84, 'Z', 10, 0)       # legs
    bm_cyl(bm_h, (hx, hy, 1.16), 0.20, 0.64, 'Z', 10, 0)       # torso
    bm_sphere(bm_h, (hx, hy, 1.63), 0.12, 10, 8, 0)            # head (top = 1.75 m)
    finish_obj("_QA_Human_175m", bm_h, tmp_col, [m_hum])

    # Studio lights
    sun_d = bpy.data.lights.new("_QA_Sun", 'SUN')
    sun_d.energy = 3.2
    sun_o = bpy.data.objects.new("_QA_Sun", sun_d)
    sun_o.rotation_euler = (math.radians(52), math.radians(12), math.radians(-38))
    tmp_col.objects.link(sun_o)

    fill_d = bpy.data.lights.new("_QA_Fill", 'SUN')
    fill_d.energy = 1.1
    fill_d.use_shadow = False
    fill_o = bpy.data.objects.new("_QA_Fill", fill_d)
    fill_o.rotation_euler = (math.radians(65), 0.0, math.radians(140))
    tmp_col.objects.link(fill_o)

    cam_d = bpy.data.cameras.new("_QA_Cam")
    cam_d.lens = 35.0
    cam_d.clip_end = 500.0
    cam_o = bpy.data.objects.new("_QA_Cam", cam_d)
    tmp_col.objects.link(cam_o)
    scene.camera = cam_o

    dist = span * 1.48
    views = [
        (center + Vector((dist * 0.82, -dist * 0.82, dist * 0.56)), center),
        (center + Vector((0.0, -dist * 1.15, span * 0.18)), center),
        (center + Vector((dist * 1.15, 0.0, span * 0.18)), center),
        (center + Vector((0.0, -0.05, dist * 1.25)), center),
    ]
    tiles = []
    import tempfile
    with tempfile.TemporaryDirectory(prefix="w8_qa_") as td:
        for i, (eye, tgt) in enumerate(views):
            cam_o.location = eye
            cam_o.rotation_euler = (tgt - eye).to_track_quat('-Z', 'Y').to_euler()
            fp = os.path.join(td, f"v{i}.png")
            scene.render.filepath = fp
            bpy.ops.render.render(write_still=True)
            img = bpy.data.images.load(fp)
            px = np.array(img.pixels[:], dtype=np.float32).reshape((540, 960, 4))
            tiles.append(px)
            bpy.data.images.remove(img)

        canvas = np.zeros((1080, 1920, 4), dtype=np.float32)
        canvas[540:1080, 0:960] = tiles[0]     # top-left (Blender image bottom-up)
        canvas[540:1080, 960:1920] = tiles[1]  # top-right
        canvas[0:540, 0:960] = tiles[2]        # bottom-left
        canvas[0:540, 960:1920] = tiles[3]     # bottom-right
        out_img = bpy.data.images.new(f"qa_{title_id}", width=1920, height=1080, alpha=True)
        out_img.pixels[:] = canvas.ravel().tolist()
        out_png.parent.mkdir(parents=True, exist_ok=True)
        out_img.filepath_raw = str(out_png)
        out_img.file_format = 'PNG'
        out_img.save()
        bpy.data.images.remove(out_img)

    # Cleanup temp studio objects
    scene.world = prev_world
    for o in list(tmp_col.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(tmp_col)
    bpy.data.worlds.remove(world)


# ---------------------------------------------------------------------------
# Individual Machine Builders (MCH_42 .. MCH_48) — Exact target bboxes!
# ---------------------------------------------------------------------------

def build_mch42(col, root, P):
    # MCH_42_header_tank_weld_test_cell: 6.8 x 6.4 x 5.2 m
    bm = bmesh.new()
    bm_box(bm, -3.4, 3.4, -3.2, 3.2, 0.0, 0.24, 0)         # skid baseplate
    for sx in (-3.0, 3.0):
        for sy in (-2.8, 2.8):
            bm_box(bm, sx - 0.18, sx + 0.18, sy - 0.18, sy + 0.18, 0.24, 4.90, 0)
    bm_box(bm, -3.2, 3.2, -3.0, -2.6, 4.82, 5.20, 1)       # top bridge frame
    bm_box(bm, -3.2, 3.2, 2.6, 3.0, 4.82, 5.20, 1)
    bm_box(bm, -3.2, -2.8, -3.0, 3.0, 4.82, 5.20, 1)
    bm_box(bm, 2.8, 3.2, -3.0, 3.0, 4.82, 5.20, 1)
    # Central LOX/CH4 spherical header tank test stand
    bm_cyl(bm, (0.0, 0.0, 0.65), 1.45, 0.82, 'Z', 20, 1)
    bm_sphere(bm, (0.0, 0.0, 2.05), 1.32, 20, 12, 2)
    # Test control console
    bm_box(bm, 2.0, 2.9, -2.6, -1.2, 0.24, 1.55, 3)
    bm_box(bm, 1.96, 2.02, -2.4, -1.4, 1.05, 1.45, 4)
    finish_obj("MCH_42_Cell_Frame_And_Tank", bm, col, [P["steel_dark"], P["yellow"], P["steel_304l"], P["blue"], P["cyan"]], parent=root)

    c1 = make_ctrl("CTRL_OrbitalDomeClamp", col, root, (0.0, 0.0, 2.05), "rotate_z", (0, 360), 0)
    bm1 = bmesh.new()
    for a_d in (0, 90, 180, 270):
        a = math.radians(a_d)
        bm_box(bm1, 1.42 * math.cos(a) - 0.14, 1.42 * math.cos(a) + 0.14, 1.42 * math.sin(a) - 0.14, 1.42 * math.sin(a) + 0.14, -0.35, 0.35, 0)
    bm_cyl(bm1, (0.0, 0.0, 0.0), 1.58, 0.18, 'Z', 24, 1)
    finish_obj("MCH_42_Orbital_Clamp_Ring", bm1, col, [P["steel_mid"], P["yellow"]], parent=c1)

    c2 = make_ctrl("CTRL_He_Sniffer_Z", col, root, (0.0, 0.0, 3.85), "translate_z", (3.2, 4.7), 3.85)
    bm2 = bmesh.new()
    bm_cyl(bm2, (0.0, 0.0, 0.45), 0.16, 0.90, 'Z', 12, 0)
    bm_box(bm2, -0.45, 0.45, -0.45, 0.45, -0.08, 0.12, 1)
    bm_cyl(bm2, (0.0, 0.0, -0.22), 0.06, 0.32, 'Z', 10, 2)
    finish_obj("MCH_42_He_Sniffer_Head", bm2, col, [P["white"], P["steel_dark"], P["green"]], parent=c2)

    c3 = make_ctrl("CTRL_CryoManifold_Valves", col, root, (-2.35, 0.0, 1.40), "translate_x", (-0.15, 0.15), 0)
    bm3 = bmesh.new()
    bm_box(bm3, -0.35, 0.35, -1.25, 1.25, -0.75, 0.75, 0)
    for vy in (-0.8, 0.0, 0.8):
        bm_cyl(bm3, (0.42, vy, 0.2), 0.10, 0.45, 'X', 12, 1)
        bm_cyl(bm3, (0.62, vy, 0.2), 0.14, 0.08, 'X', 10, 2)
    finish_obj("MCH_42_Cryo_Manifold", bm3, col, [P["steel_mid"], P["copper"], P["red"]], parent=c3)
    return [
        {"node_name": "CTRL_OrbitalDomeClamp", "type": "rotate_z", "min": 0, "max": 360, "default": 0},
        {"node_name": "CTRL_He_Sniffer_Z", "type": "translate_z", "min": 3.2, "max": 4.7, "default": 3.85},
        {"node_name": "CTRL_CryoManifold_Valves", "type": "translate_x", "min": -0.15, "max": 0.15, "default": 0},
    ]


def build_mch43(col, root, P):
    # MCH_43_transfer_tube_roller_welder: 36.0 x 4.2 x 3.8 m
    bm = bmesh.new()
    bm_box(bm, -18.0, 18.0, -2.1, 2.1, 0.0, 0.28, 0)       # long bed
    # Rail tracks along X for seam carriage
    for ry in (-1.75, 1.75):
        bm_box(bm, -17.8, 17.8, ry - 0.10, ry + 0.10, 0.28, 0.48, 1)
    # 34.5 m coaxial CH4 transfer tube resting on rollers
    bm_cyl(bm, (0.0, 0.0, 1.72), 0.56, 34.5, 'X', 20, 2)
    # Support stanchions every 6 m
    for sx in (-15.0, -9.0, -3.0, 3.0, 9.0, 15.0):
        bm_box(bm, sx - 0.25, sx + 0.25, -1.2, 1.2, 0.28, 1.12, 3)
    # End drive headstocks
    for sx in (-17.5, 17.5):
        bm_box(bm, sx - 0.45, sx + 0.45, -1.5, 1.5, 0.28, 2.55, 3)
    finish_obj("MCH_43_LongBed_And_Tube", bm, col, [P["steel_dark"], P["yellow"], P["steel_304l"], P["blue"]], parent=root)

    c1 = make_ctrl("CTRL_RollerBeds_Sync", col, root, (0.0, 0.0, 0.90), "rotate_x", (0, 360), 0)
    bm1 = bmesh.new()
    for sx in (-15.0, -9.0, -3.0, 3.0, 9.0, 15.0):
        for sy in (-0.52, 0.52):
            bm_cyl(bm1, (sx, sy, 0.14), 0.22, 0.35, 'X', 12, 0)
    finish_obj("MCH_43_Sync_Roller_Wheels", bm1, col, [P["orange"]], parent=c1)

    c2 = make_ctrl("CTRL_SeamCarriage_X", col, root, (-4.0, 0.0, 0.48), "translate_x", (-16.0, 16.0), -4.0)
    bm2 = bmesh.new()
    for sy in (-1.75, 1.75):
        bm_box(bm2, -0.75, 0.75, sy - 0.22, sy + 0.22, 0.0, 3.05, 0)
    bm_box(bm2, -0.75, 0.75, -1.95, 1.95, 2.95, 3.32, 1)
    bm_box(bm2, -0.35, 0.35, -0.35, 0.35, 1.85, 2.95, 2)
    finish_obj("MCH_43_Seam_Welder_Carriage", bm2, col, [P["white"], P["yellow"], P["cyan"]], parent=c2)

    c3 = make_ctrl("CTRL_UT_HoopScanner", col, root, (6.0, 0.0, 1.72), "translate_x", (-16.0, 16.0), 6.0)
    bm3 = bmesh.new()
    bm_cyl(bm3, (0.0, 0.0, 0.0), 0.88, 0.26, 'X', 20, 0)
    bm_box(bm3, -0.20, 0.20, -1.05, 1.05, -0.20, 0.20, 1)
    finish_obj("MCH_43_UT_Hoop_Ring", bm3, col, [P["blue"], P["green"]], parent=c3)
    return [
        {"node_name": "CTRL_RollerBeds_Sync", "type": "rotate_x", "min": 0, "max": 360, "default": 0},
        {"node_name": "CTRL_SeamCarriage_X", "type": "translate_x", "min": -16.0, "max": 16.0, "default": -4.0},
        {"node_name": "CTRL_UT_HoopScanner", "type": "translate_x", "min": -16.0, "max": 16.0, "default": 6.0},
    ]


def build_mch44(col, root, P):
    # MCH_44_cnc_downcomer_bender_cell: 14.0 x 4.6 x 3.4 m + Armature Rig_MCH_44
    arm_data = bpy.data.armatures.new("Rig_MCH_44")
    arm_obj = bpy.data.objects.new("Rig_MCH_44", arm_data)
    col.objects.link(arm_obj)
    arm_obj.parent = root
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode='EDIT')
    b_root = arm_data.edit_bones.new("Base")
    b_root.head, b_root.tail = (0, 0, 0), (0, 0, 1.0)
    b_feed = arm_data.edit_bones.new("Mandrel_Feed")
    b_feed.head, b_feed.tail = (-4.5, 0, 1.35), (1.0, 0, 1.35)
    b_feed.parent = b_root
    b_die = arm_data.edit_bones.new("Bend_Die")
    b_die.head, b_die.tail = (2.8, 0, 1.35), (2.8, 0, 2.45)
    b_die.parent = b_root
    bpy.ops.object.mode_set(mode='OBJECT')

    bm = bmesh.new()
    bm_box(bm, -7.0, 7.0, -2.3, 2.3, 0.0, 0.24, 0)         # cell base
    bm_box(bm, -6.6, 1.8, -0.85, 0.85, 0.24, 1.15, 1)      # mandrel rail housing
    bm_box(bm, 1.8, 5.4, -1.65, 1.65, 0.24, 1.50, 2)       # bend head cabinet
    bm_box(bm, 4.8, 6.4, 0.95, 2.10, 0.24, 2.15, 2)        # CNC console
    bm_box(bm, 4.76, 4.82, 1.10, 1.95, 1.35, 1.95, 3)      # HMI screen
    bm_cyl(bm, (-2.5, -1.35, 0.95), 0.22, 6.2, 'X', 12, 4) # staged spare tube
    finish_obj("MCH_44_Bender_Chassis", bm, col, [P["steel_dark"], P["steel_mid"], P["blue"], P["cyan"], P["steel_304l"]], parent=root)

    c1 = make_ctrl("CTRL_Mandrel_FeedX", col, root, (-1.8, 0.0, 1.35), "translate_x", (-4.8, 1.8), -1.8)
    bm1 = bmesh.new()
    bm_box(bm1, -0.55, 0.55, -0.55, 0.55, -0.35, 0.55, 0)
    bm_cyl(bm1, (2.2, 0.0, 0.0), 0.16, 4.2, 'X', 14, 1)
    finish_obj("MCH_44_Mandrel_Carriage", bm1, col, [P["yellow"], P["steel_304l"]], parent=c1)

    c2 = make_ctrl("CTRL_BendDie_RotZ", col, root, (2.9, 0.0, 1.68), "rotate_z", (0, 180), 0)
    bm2 = bmesh.new()
    bm_cyl(bm2, (0.0, 0.0, 0.0), 0.72, 0.44, 'Z', 20, 0)
    bm_box(bm2, 0.0, 1.85, -0.22, 0.22, -0.18, 0.18, 1)
    bm_box(bm2, 1.65, 2.05, -0.38, 0.38, -0.25, 0.35, 2)
    finish_obj("MCH_44_Bend_Die_Arm", bm2, col, [P["steel_mid"], P["white"], P["orange"]], parent=c2)

    c3 = make_ctrl("CTRL_He_MassSpec_Probe", col, root, (5.2, -0.8, 1.80), "translate_z", (0.8, 3.4), 1.80)
    bm3 = bmesh.new()
    bm_box(bm3, -0.35, 0.35, -0.35, 0.35, 0.0, 1.50, 0)
    bm_cyl(bm3, (-0.42, 0.0, 0.4), 0.08, 0.55, 'X', 10, 1)
    finish_obj("MCH_44_He_MassSpec_Cart", bm3, col, [P["white"], P["green"]], parent=c3)
    return [
        {"node_name": "Rig_MCH_44", "type": "armature", "min": 0, "max": 1, "default": 0},
        {"node_name": "CTRL_Mandrel_FeedX", "type": "translate_x", "min": -4.8, "max": 1.8, "default": -1.8},
        {"node_name": "CTRL_BendDie_RotZ", "type": "rotate_z", "min": 0, "max": 180, "default": 0},
        {"node_name": "CTRL_He_MassSpec_Probe", "type": "translate_z", "min": 0.8, "max": 3.4, "default": 1.8},
    ]


def build_mch45(col, root, P):
    # MCH_45_flap_structural_hinge_jig: 7.5 x 5.0 x 4.2 m
    bm = bmesh.new()
    bm_box(bm, -3.75, 3.75, -2.5, 2.5, 0.0, 0.24, 0)
    for sx in (-3.3, 3.3):
        bm_box(bm, sx - 0.28, sx + 0.28, -2.1, 2.1, 0.24, 3.85, 1)
    bm_box(bm, -3.55, 3.55, -0.45, 0.45, 3.85, 4.20, 2)
    bm_box(bm, -3.4, -2.2, 1.4, 2.3, 0.24, 1.65, 3)
    finish_obj("MCH_45_Hinge_Jig_Frame", bm, col, [P["steel_dark"], P["steel_mid"], P["yellow"], P["blue"]], parent=root)

    c1 = make_ctrl("CTRL_HingeDyno_Rot", col, root, (0.0, 0.0, 2.05), "rotate_x", (-90, 90), 0)
    bm1 = bmesh.new()
    bm_cyl(bm1, (0.0, 0.0, 0.0), 0.22, 5.8, 'X', 16, 0)
    # Forward/Aft flap panel silhouette attached to hinge axle
    bm_box(bm1, -2.4, 2.4, 0.22, 1.85, -0.14, 0.14, 1)
    finish_obj("MCH_45_Flap_Dyno_Panel", bm1, col, [P["orange"], P["steel_304l"]], parent=c1)

    c2 = make_ctrl("CTRL_ActuatorBench_Load", col, root, (-1.8, -1.35, 1.10), "translate_y", (-0.4, 0.4), 0)
    bm2 = bmesh.new()
    bm_cyl(bm2, (0.0, 0.0, 0.0), 0.20, 1.65, 'Y', 12, 0)
    bm_box(bm2, -0.45, 0.45, -0.95, -0.65, -0.35, 0.35, 1)
    finish_obj("MCH_45_Actuator_LoadRam", bm2, col, [P["blue"], P["yellow"]], parent=c2)

    c3 = make_ctrl("CTRL_GapSeal_Gauge", col, root, (2.2, 0.0, 2.45), "translate_x", (-2.0, 2.0), 0)
    bm3 = bmesh.new()
    bm_box(bm3, -0.22, 0.22, -0.38, 0.38, -0.38, 0.38, 0)
    bm_cyl(bm3, (0.0, 0.0, -0.42), 0.06, 0.55, 'Z', 10, 1)
    finish_obj("MCH_45_GapSeal_Laser", bm3, col, [P["white"], P["cyan"]], parent=c3)
    return [
        {"node_name": "CTRL_HingeDyno_Rot", "type": "rotate_x", "min": -90, "max": 90, "default": 0},
        {"node_name": "CTRL_ActuatorBench_Load", "type": "translate_y", "min": -0.4, "max": 0.4, "default": 0},
        {"node_name": "CTRL_GapSeal_Gauge", "type": "translate_x", "min": -2.0, "max": 2.0, "default": 0},
    ]


def build_mch46(col, root, P):
    # MCH_46_hsr_truss_alignment_jig: 10.5 x 10.5 x 4.8 m
    bm = bmesh.new()
    bm_box(bm, -5.25, 5.25, -5.25, 5.25, 0.0, 0.28, 0)
    # Dodecagonal/12-station outer jig ring around 9.0 m Booster HSR
    for i in range(12):
        a0 = 2.0 * math.pi * i / 12
        a1 = 2.0 * math.pi * (i + 1) / 12
        r = 4.90
        p0 = (r * math.cos(a0), r * math.sin(a0), 2.15)
        p1 = (r * math.cos(a1), r * math.sin(a1), 2.15)
        bm_beam(bm, p0, p1, 0.26, 0.32, 1)
        bm_box(bm, p0[0] - 0.16, p0[0] + 0.16, p0[1] - 0.16, p0[1] + 0.16, 0.28, 4.45, 1)
    # Internal HSR Warren-truss ring workpiece (Ø9.0 m, vented struts!)
    for i in range(16):
        a0 = 2.0 * math.pi * i / 16
        a1 = 2.0 * math.pi * (i + 1) / 16
        ri = 4.45
        bm_beam(bm, (ri * math.cos(a0), ri * math.sin(a0), 0.75), (ri * math.cos(a1), ri * math.sin(a1), 0.75), 0.18, 0.20, 2)
        bm_beam(bm, (ri * math.cos(a0), ri * math.sin(a0), 2.55), (ri * math.cos(a1), ri * math.sin(a1), 2.55), 0.18, 0.20, 2)
        bm_beam(bm, (ri * math.cos(a0), ri * math.sin(a0), 0.75), (ri * math.cos(a1), ri * math.sin(a1), 2.55), 0.14, 0.14, 2)
    finish_obj("MCH_46_HSR_Ring_And_WarrenTruss", bm, col, [P["steel_dark"], P["yellow"], P["steel_304l"]], parent=root)

    c1 = make_ctrl("CTRL_StrutClamp_40", col, root, (0.0, 0.0, 1.65), "translate_z", (-0.3, 0.3), 0)
    bm1 = bmesh.new()
    for i in range(20):
        a = 2.0 * math.pi * i / 20
        cx, cy = 4.70 * math.cos(a), 4.70 * math.sin(a)
        bm_box(bm1, cx - 0.12, cx + 0.12, cy - 0.12, cy + 0.12, -0.25, 0.25, 0)
    finish_obj("MCH_46_Strut_Clamps", bm1, col, [P["orange"]], parent=c1)

    c2 = make_ctrl("CTRL_LaserMetrology_Head", col, root, (0.0, 0.0, 4.45), "rotate_z", (0, 360), 0)
    bm2 = bmesh.new()
    bm_cyl(bm2, (0.0, 0.0, 0.0), 0.32, 0.65, 'Z', 12, 0)
    bm_beam(bm2, (0.0, 0.0, 0.10), (4.2, 0.0, 0.10), 0.18, 0.22, 1)
    bm_box(bm2, 4.0, 4.35, -0.20, 0.20, -0.25, 0.25, 2)
    finish_obj("MCH_46_Laser_Metrology_Arm", bm2, col, [P["blue"], P["white"], P["cyan"]], parent=c2)

    c3 = make_ctrl("CTRL_AxialRam_Test", col, root, (0.0, 0.0, 3.60), "translate_z", (2.8, 4.6), 3.60)
    bm3 = bmesh.new()
    bm_cyl(bm3, (0.0, 0.0, 0.55), 0.28, 1.10, 'Z', 12, 0)
    bm_cyl(bm3, (0.0, 0.0, -0.15), 0.55, 0.20, 'Z', 14, 1)
    finish_obj("MCH_46_Axial_Load_Ram", bm3, col, [P["steel_mid"], P["red"]], parent=c3)
    return [
        {"node_name": "CTRL_StrutClamp_40", "type": "translate_z", "min": -0.3, "max": 0.3, "default": 0},
        {"node_name": "CTRL_LaserMetrology_Head", "type": "rotate_z", "min": 0, "max": 360, "default": 0},
        {"node_name": "CTRL_AxialRam_Test", "type": "translate_z", "min": 2.8, "max": 4.6, "default": 3.6},
    ]


def build_mch47(col, root, P):
    # MCH_47_gridfin_waffle_actuator_rig: 7.8 x 4.8 x 4.4 m
    bm = bmesh.new()
    bm_box(bm, -3.9, 3.9, -2.4, 2.4, 0.0, 0.26, 0)
    bm_box(bm, -3.5, -1.3, -1.8, 1.8, 0.26, 3.80, 1)      # CH4 actuator drive tower
    bm_box(bm, 1.6, 3.5, -1.6, 1.6, 0.26, 2.40, 2)        # 300t catch-pin test pedestal
    bm_box(bm, -1.3, 1.6, -2.1, -1.6, 0.26, 4.40, 0)      # back gantry spine
    bm_box(bm, -1.3, 1.6, -2.1, 1.8, 4.05, 4.40, 3)       # overhead rail
    finish_obj("MCH_47_GridFin_Rig_Frame", bm, col, [P["steel_dark"], P["blue"], P["steel_mid"], P["yellow"]], parent=root)

    c1 = make_ctrl("CTRL_FinSweep_20Deg", col, root, (-0.3, 0.0, 2.25), "rotate_x", (-20, 20), 0)
    bm1 = bmesh.new()
    bm_cyl(bm1, (-0.85, 0.0, 0.0), 0.34, 0.65, 'X', 16, 0)
    # Iconic titanium waffle grid fin frame (4x4 lattice inside 2.1 x 1.6 m)
    bm_box(bm1, -0.25, 1.85, -0.82, -0.70, -0.22, 0.22, 1)
    bm_box(bm1, -0.25, 1.85,  0.70,  0.82, -0.22, 0.22, 1)
    for gx in (-0.25, 0.28, 0.80, 1.32, 1.85):
        bm_box(bm1, gx - 0.04, gx + 0.04, -0.80, 0.80, -0.22, 0.22, 1)
    for gy in (-0.38, 0.0, 0.38):
        bm_box(bm1, -0.25, 1.85, gy - 0.04, gy + 0.04, -0.22, 0.22, 1)
    finish_obj("MCH_47_GridFin_Waffle", bm1, col, [P["orange"], P["steel_304l"]], parent=c1)

    c2 = make_ctrl("CTRL_CatchPin_300t_Cell", col, root, (2.55, 0.0, 2.40), "translate_z", (2.2, 3.0), 2.40)
    bm2 = bmesh.new()
    bm_cyl(bm2, (0.0, 0.0, 0.35), 0.28, 0.70, 'Z', 14, 0)
    bm_box(bm2, -0.45, 0.45, -0.45, 0.45, 0.65, 0.90, 1)
    finish_obj("MCH_47_CatchPin_LoadCell", bm2, col, [P["red"], P["yellow"]], parent=c2)

    c3 = make_ctrl("CTRL_CH4_DriveTest", col, root, (-2.4, 0.0, 2.25), "rotate_z", (-25, 25), 0)
    bm3 = bmesh.new()
    bm_cyl(bm3, (0.0, 0.0, 0.0), 0.62, 1.05, 'X', 16, 0)
    finish_obj("MCH_47_CH4_Actuator_Drum", bm3, col, [P["copper"]], parent=c3)
    return [
        {"node_name": "CTRL_FinSweep_20Deg", "type": "rotate_x", "min": -20, "max": 20, "default": 0},
        {"node_name": "CTRL_CatchPin_300t_Cell", "type": "translate_z", "min": 2.2, "max": 3.0, "default": 2.4},
        {"node_name": "CTRL_CH4_DriveTest", "type": "rotate_z", "min": -25, "max": 25, "default": 0},
    ]


def build_mch48(col, root, P):
    # MCH_48_payload_bay_outfitting_gantry: 12.0 x 10.5 x 18.2 m
    bm = bmesh.new()
    bm_box(bm, -6.0, 6.0, -5.25, 5.25, 0.0, 0.30, 0)
    for sx in (-5.6, 5.6):
        for sy in (-4.85, 4.85):
            bm_box(bm, sx - 0.32, sx + 0.32, sy - 0.32, sy + 0.32, 0.30, 17.80, 1)
    # 3 perimeter work galleries at Z=5.5, 10.5, 15.5
    for gz in (5.5, 10.5, 15.5):
        bm_box(bm, -5.9, 5.9, -5.1, -4.1, gz, gz + 0.25, 2)
        bm_box(bm, -5.9, 5.9, 4.1, 5.1, gz, gz + 0.25, 2)
        bm_box(bm, -5.9, -4.9, -4.1, 4.1, gz, gz + 0.25, 2)
    bm_box(bm, -5.9, 5.9, -5.1, 5.1, 17.80, 18.20, 3)  # crown bridge
    # Central Ø9.0 m payload bay barrel silhouette (12 m tall)
    bm_cyl(bm, (0.0, 0.0, 6.30), 4.45, 12.0, 'Z', 24, 4)
    finish_obj("MCH_48_Outfitting_Gantry", bm, col, [P["steel_dark"], P["steel_mid"], P["white"], P["yellow"], P["steel_304l"]], parent=root)

    c1 = make_ctrl("CTRL_LaserCut_Leeward_Z", col, root, (-4.6, 0.0, 8.50), "translate_z", (2.0, 15.5), 8.50)
    bm1 = bmesh.new()
    bm_box(bm1, -0.45, 0.45, -1.6, 1.6, -0.45, 0.45, 0)
    bm_cyl(bm1, (0.55, 0.0, 0.0), 0.14, 0.55, 'X', 10, 1)
    finish_obj("MCH_48_LaserCut_Head", bm1, col, [P["blue"], P["cyan"]], parent=c1)

    c2 = make_ctrl("CTRL_DoorPositioner_Arm", col, root, (4.8, 0.0, 7.50), "rotate_z", (-45, 45), 0)
    bm2 = bmesh.new()
    bm_box(bm2, -0.35, 0.35, -0.35, 0.35, -1.8, 1.8, 0)
    bm_beam(bm2, (0.0, 0.0, 0.0), (-2.2, 0.0, 1.4), 0.24, 0.24, 1)
    bm_box(bm2, -2.5, -2.1, -1.35, 1.35, 0.6, 2.2, 2)
    finish_obj("MCH_48_Door_Positioner", bm2, col, [P["steel_dark"], P["orange"], P["white"]], parent=c2)

    c3 = make_ctrl("CTRL_CabinSeal_TestRig", col, root, (0.0, 0.0, 12.60), "translate_z", (12.2, 16.0), 12.60)
    bm3 = bmesh.new()
    bm_cyl(bm3, (0.0, 0.0, 0.0), 4.65, 0.38, 'Z', 24, 0)
    bm_box(bm3, -0.8, 0.8, -0.8, 0.8, 0.19, 1.15, 1)
    finish_obj("MCH_48_CabinSeal_Cap", bm3, col, [P["yellow"], P["green"]], parent=c3)
    return [
        {"node_name": "CTRL_LaserCut_Leeward_Z", "type": "translate_z", "min": 2.0, "max": 15.5, "default": 8.5},
        {"node_name": "CTRL_DoorPositioner_Arm", "type": "rotate_z", "min": -45, "max": 45, "default": 0},
        {"node_name": "CTRL_CabinSeal_TestRig", "type": "translate_z", "min": 12.2, "max": 16.0, "default": 12.6},
    ]


SPECS = [
    {
        "idx": 42,
        "asset_id": "MCH_42_header_tank_weld_test_cell",
        "name": "Celda de Soldadura Orbital y Prueba de Estanqueidad de Header Tanks (LOX/CH4)",
        "station_id": "ST16_HeaderTanks_Ship",
        "st_glb": "st16_header_tanks.glb",
        "bay": "Bay 2 E",
        "bounds_x": [56.0, 86.0], "bounds_y": [-47.5, -27.5], "z_max": 9.5,
        "bbox": (6.8, 6.4, 5.2),
        "builder": build_mch42,
        "rig_type": "CTRL_Empty",
        "armature_name": None,
    },
    {
        "idx": 43,
        "asset_id": "MCH_43_transfer_tube_roller_welder",
        "name": "Bancada de Rodillos y Soldadura Longitudinal de Tubo de Transferencia CH4 (34.5 m)",
        "station_id": "ST17_TransferTube_LOX_Booster",
        "st_glb": "st17_booster_transfer_tube.glb",
        "bay": "Bay 6 E",
        "bounds_x": [60.0, 104.0], "bounds_y": [47.5, 67.2], "z_max": 7.8,
        "bbox": (36.0, 4.2, 3.8),
        "builder": build_mch43,
        "rig_type": "CTRL_Empty",
        "armature_name": None,
    },
    {
        "idx": 44,
        "asset_id": "MCH_44_cnc_downcomer_bender_cell",
        "name": "Celda CNC Curvadora por Mandril para Downcomers Criogénicos Ship V3",
        "station_id": "ST18_Downcomers_Ship",
        "st_glb": "st18_ship_downcomers.glb",
        "bay": "Bay 5 E",
        "bounds_x": [97.0, 127.0], "bounds_y": [23.5, 44.5], "z_max": 6.8,
        "bbox": (14.0, 4.6, 3.4),
        "builder": build_mch44,
        "rig_type": "Armature_And_CTRL",
        "armature_name": "Rig_MCH_44",
    },
    {
        "idx": 45,
        "asset_id": "MCH_45_flap_structural_hinge_jig",
        "name": "Útil Estructural y Dinamómetro de Bisagras para Aletas Ship V3",
        "station_id": "ST19_Aletas_Ship_V3",
        "st_glb": "st19_ship_flaps_fab.glb",
        "bay": "Bay 1 C",
        "bounds_x": [-27.0, 5.0], "bounds_y": [-69.2, -50.5], "z_max": 8.5,
        "bbox": (7.5, 5.0, 4.2),
        "builder": build_mch45,
        "rig_type": "CTRL_Empty",
        "armature_name": None,
    },
    {
        "idx": 46,
        "asset_id": "MCH_46_hsr_truss_alignment_jig",
        "name": "Útil Metrológico Láser de Alineación de Celosía Warren HSR (40 Puntales)",
        "station_id": "ST20_HSR_WarrenTruss_Booster",
        "st_glb": "st20_booster_hsr.glb",
        "bay": "Bay 6 C",
        "bounds_x": [-48.0, -16.0], "bounds_y": [47.5, 67.2], "z_max": 8.5,
        "bbox": (10.5, 10.5, 4.8),
        "builder": build_mch46,
        "rig_type": "CTRL_Empty",
        "armature_name": None,
    },
    {
        "idx": 47,
        "asset_id": "MCH_47_gridfin_waffle_actuator_rig",
        "name": "Banco de Pruebas de Aletas Rejilla Waffle, Catch-Pin 300t y Actuadores CH4",
        "station_id": "ST21_GridFins_Booster_V3",
        "st_glb": "st21_booster_grid_fins.glb",
        "bay": "Bay 1 E",
        "bounds_x": [26.0, 58.0], "bounds_y": [-69.2, -50.5], "z_max": 9.5,
        "bbox": (7.8, 4.8, 4.4),
        "builder": build_mch47,
        "rig_type": "CTRL_Empty",
        "armature_name": None,
    },
    {
        "idx": 48,
        "asset_id": "MCH_48_payload_bay_outfitting_gantry",
        "name": "Pórtico de Integración de Bahías de Carga y Variantes Ship V3/V4",
        "station_id": "ST22_Variantes_Bahia_Carga_Ship",
        "st_glb": "st22_payload_bay_variants.glb",
        "bay": "Bay 2 C",
        "bounds_x": [-22.0, 18.0], "bounds_y": [-47.5, -27.5], "z_max": 20.0,
        "bbox": (12.0, 10.5, 18.2),
        "builder": build_mch48,
        "rig_type": "CTRL_Empty",
        "armature_name": None,
    },
]


def verify_29_starfactory_aabb_collisions() -> int:
    """Checks 0 AABB overlaps across ST01..ST22 (minus relocated ST06) + Bay buffers inside sf_common.py envelope."""
    # Envelopes: Starfactory interior X[-125, 141], Y[-72, 70]; Offices block X[90,162] Y[-75,-26]
    # Note: ST16..ST22 + ST01..ST15 + buffers = 22 stations (incl ST06 in annex) + 7 buffers/docks = 29 boxes
    boxes = [
        ("ST01", (65.3, 93.3), (13.2, 20.5)),
        ("ST02", (14.1, 60.5), (-2.5, 20.5)),
        ("ST03", (-4.9, 10.6), (5.1, 18.9)),
        ("ST04", (-43.4, -15.5), (8.2, 19.0)),
        ("ST05", (-76.5, -55.4), (10.3, 20.5)),
        ("ST06_Annex", (-250.5, -205.5), (44.6, 83.4)),
        ("ST07", (125.9, 138.3), (-20.1, -7.7)),
        ("ST08", (88.0, 104.5), (-21.0, -7.0)),
        ("ST09", (62.9, 75.9), (-19.1, -8.9)),
        ("ST10", (36.2, 49.6), (-17.6, -7.4)),
        ("ST11", (-62.2, -44.1), (-0.5, 9.7)),
        ("ST12", (-112.0, 8.7), (-19.0, -9.2)),
        ("ST13", (-56.2, -25.7), (-44.6, -30.4)),
        ("ST14", (-80.4, -31.0), (-63.4, -50.4)),
        ("ST15", (-77.2, -66.8), (-8.8, 1.8)),
        ("ST16", (56.0, 86.0), (-47.5, -27.5)),
        ("ST17", (60.0, 104.0), (47.5, 67.2)),
        ("ST18", (97.0, 127.0), (23.5, 44.5)),
        ("ST19", (-27.0, 5.0), (-69.2, -50.5)),
        ("ST20", (-48.0, -16.0), (47.5, 67.2)),
        ("ST21", (26.0, 58.0), (-69.2, -50.5)),
        ("ST22", (-22.0, 18.0), (-47.5, -27.5)),
        ("BUF_TPS_DryVan", (-105.0, -55.0), (58.0, 67.5)),
        ("BUF_RingBuf", (-12.0, 18.0), (24.0, 44.0)),
        ("BUF_DomeYard", (-48.0, -18.0), (24.0, 44.0)),
        ("BUF_CoilYard", (64.0, 96.0), (24.0, 44.0)),
        ("BUF_ST07_Dome2x", (118.0, 138.0), (-24.5, -20.5)),
        ("BUF_Bay6_West", (-105.0, -55.0), (47.5, 57.5)),
        ("BUF_Bay2_West", (-118.0, -64.0), (-47.5, -27.5)),
    ]
    # Check against offices block X[90, 162], Y[-75, -26]
    hits = []
    for i in range(len(boxes)):
        n1, (x0, x1), (y0, y1) = boxes[i]
        # Verify ST16..ST22 stay inside sf_common interior and clear offices X>90, Y<-26
        if n1.startswith(("ST16", "ST17", "ST18", "ST19", "ST20", "ST21", "ST22")):
            if x0 < -125.0 or x1 > 141.0 or y0 < -72.0 or y1 > 70.0:
                hits.append((n1, "OUT_OF_ENVELOPE"))
            if x1 > 90.0 and y0 < -26.0:
                hits.append((n1, "OFFICES_OVERLAP"))
        for j in range(i + 1, len(boxes)):
            n2, (a0, a1), (b0, b1) = boxes[j]
            if x0 < a1 and x1 > a0 and y0 < b1 and y1 > b0:
                hits.append((n1, n2))
    print(f"[AABB AUDIT 29 BOXES] total={len(boxes)} hits={len(hits)} {hits}")
    return len(hits)


def main() -> None:
    W8_DIR.mkdir(parents=True, exist_ok=True)
    QA_DIR.mkdir(parents=True, exist_ok=True)
    MCH_GLB_DIR.mkdir(parents=True, exist_ok=True)
    ST_GLB_DIR.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0

    for spec in SPECS:
        scene = reset_scene()
        P = make_palette()
        aid = spec["asset_id"]
        col = bpy.data.collections.new(f"ASSET_{aid}")
        scene.collection.children.link(col)
        root = bpy.data.objects.new(f"{aid}_Root", None)
        root.empty_display_type = 'PLAIN_AXES'
        root.empty_display_size = 1.5
        col.objects.link(root)

        art_nodes = spec["builder"](col, root, P)
        bpy.context.view_layer.update()

        # Save .blend (no .blend1)
        blend_p = W8_DIR / f"{aid}.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_p))

        # Export Machinery GLB (< 18,000 inst_tris)
        mch_glb_p = MCH_GLB_DIR / f"{aid}.glb"
        u_m, i_m = export_objs_glb(list(col.all_objects), mch_glb_p)
        assert i_m < 18000, f"{aid}.glb exceeded 18,000: {i_m}"

        # Render QA sheet (with 1.75 m human scale ref)
        qa_p = QA_DIR / f"{aid}_sheet.png"
        render_4view_sheet(list(col.all_objects), aid, qa_p)

        # Build station floor pad & safety envelope around the machine for st16..st22.glb
        st_col = bpy.data.collections.new(spec["station_id"])
        scene.collection.children.link(st_col)
        st_root = bpy.data.objects.new(f"{spec['station_id']}_Root", None)
        st_root.empty_display_type = 'PLAIN_AXES'
        st_root.empty_display_size = 2.0
        bx0, bx1 = spec["bounds_x"]
        by0, by1 = spec["bounds_y"]
        w = bx1 - bx0
        d = by1 - by0
        st_root["bounds_world_x"] = [bx0, bx1]
        st_root["bounds_world_y"] = [by0, by1]
        st_root["max_z_m"] = spec["z_max"]
        st_root["bay"] = spec["bay"]
        st_col.objects.link(st_root)
        # Re-parent machine under station root for combined station GLB
        root.parent = st_root
        bm_pad = bmesh.new()
        bm_box(bm_pad, -w * 0.5, w * 0.5, -d * 0.5, d * 0.5, 0.0, 0.04, 0)
        # Safety yellow border strips
        bm_box(bm_pad, -w * 0.5, w * 0.5, -d * 0.5, -d * 0.5 + 0.16, 0.04, 0.06, 1)
        bm_box(bm_pad, -w * 0.5, w * 0.5, d * 0.5 - 0.16, d * 0.5, 0.04, 0.06, 1)
        bm_box(bm_pad, -w * 0.5, -w * 0.5 + 0.16, -d * 0.5, d * 0.5, 0.04, 0.06, 1)
        bm_box(bm_pad, w * 0.5 - 0.16, w * 0.5, -d * 0.5, d * 0.5, 0.04, 0.06, 1)
        # 4 corner safety bollards
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                bm_cyl(bm_pad, (sx * (w * 0.5 - 0.5), sy * (d * 0.5 - 0.5), 0.60), 0.11, 1.15, 'Z', 8, 1)
        finish_obj(f"{spec['station_id']}_FloorPad", bm_pad, st_col, [P["concrete"], P["yellow"]], parent=st_root)

        st_glb_p = ST_GLB_DIR / spec["st_glb"]
        u_s, i_s = export_objs_glb(list(st_col.all_objects) + list(col.all_objects), st_glb_p)
        assert i_s < 18000, f"{spec['st_glb']} exceeded 18,000: {i_s}"

        # Write dossier spec_3d.json
        dos_dir = DOSSIER_DIR / aid
        dos_dir.mkdir(parents=True, exist_ok=True)
        wx, wy, wz = spec["bbox"]
        spec_json = {
            "$schema_version": "1.0.0",
            "asset_id": aid,
            "name": spec["name"],
            "family": "W8",
            "wave": 4,
            "priority": "P1",
            "collection_name": f"ASSET_{aid}",
            "root_empty": f"{aid}_Root",
            "bounding_box_m": {"width_x": wx, "depth_y": wy, "height_z": wz},
            "bbox_tolerance_pct": 5.0,
            "base_z_m": 0.0,
            "origin_m": [0.0, 0.0, 0.0],
            "rig_type": spec["rig_type"],
            "armature_name": spec["armature_name"],
            "articulated_nodes": art_nodes,
            "triangle_budget_perfil_b": [1000, 18000],
            "triangle_budget_perfil_a_max": 18000,
            "station_id": spec["station_id"],
            "bay": spec["bay"],
            "exports": {
                "blend_path": f"Blender/starbase/machinery_library/W8_block3_v3/{aid}.blend",
                "glb_rel_path": f"models/starbase/machinery/{aid}.glb",
                "station_glb_rel_path": f"models/starbase/production_site/{spec['st_glb']}",
                "script_path": "Blender/starbase/scripts/machinery_library/build_w8_st16_to_st22.py",
                "qa_sheet_path": f"Blender/starbase/machinery_library/qa_previews/{aid}_sheet.png",
            },
            "triangles_perfil_b": i_m,
            "triangles_perfil_a": i_m,
        }
        (dos_dir / "spec_3d.json").write_text(json.dumps(spec_json, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"[W8 OK] {aid}: mch={i_m:,} tris | {spec['st_glb']}={i_s:,} tris | QA={qa_p.name}")

    hits = verify_29_starfactory_aabb_collisions()
    assert hits == 0, f"Starfactory 29-box AABB collision(s) detected: {hits}"


if __name__ == "__main__":
    main()
