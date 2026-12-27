#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
export_a5_tx_glbs.py
====================
Block A5 / M0.2 exporter (Blender 5.1.2, Perfil A WebGL uncompressed glTF 2.0):
  1. Renders QA contact sheet (with 1.75 m scale ref) for MCH_41_tps_pin_welding_station.
  2. Exports 12 active TX GLBs:
     - vehicles/booster_v3_full.glb (< 60k, decimates/culls internal 33x Raptor detail in WebGL copy)
     - vehicle_parts/part_booster_hotstage_ring.glb (< 30k)
     - vehicle_parts/part_booster_grid_fins.glb (< 30k)
     - vehicle_parts/part_booster_aft_thrust_puck.glb (< 30k)
     - vehicles/starship_hls_mockup.glb (< 60k, reusing poblar_flota_starbase_dic2026.py geometry)
     - sanchez_site/sanchez_site_ring_yard.glb (<= 32.5k)
     - sanchez_site/sanchez_olm_assembly.glb (< 60k)
     - vehicle_parts/part_olm_top_deck_section.glb (< 30k)
     - launch_site/pad1_olm_v2_trench.glb (<= 57k)
     - launch_site/pad1_tower_v2_modular.glb (<= 78k)
     - launch_site/pad1_chopsticks.glb (<= 30k, prefix="pad1_")
     - launch_site/pad1_sqd_arm.glb (<= 16k, prefix="pad1_")
  Never modifies source .blend files! All PBR clamped: Metallic<=0.50, Roughness>=0.36, Coat/Aniso/Trans=0.0.
"""

from __future__ import annotations

import math
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import bmesh
import bpy
from mathutils import Matrix, Vector

BASE = Path(r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship")
BLEND_DIR = BASE / "Blender" / "starbase"
MODELS_DIR = BASE / "web_simulador" / "models" / "starbase"
QA_DIR = BLEND_DIR / "machinery_library" / "qa_previews"

sys.path.insert(0, str(BLEND_DIR / "scripts" / "machinery_library"))
import build_w8_st16_to_st22 as w8  # reuse clean helpers & 4-view QA renderer


def clamp_all_used_materials_perfil_a(objs: List[bpy.types.Object]) -> None:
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
            # Rebuild clean Perfil A BSDF scalars to prevent Blender 5.1 glTF exporter from emitting
            # empty KHR_materials_clearcoat / KHR_materials_anisotropy / KHR_materials_transmission extensions!
            bc = tuple(bsdf.inputs["Base Color"].default_value)
            met = min(max(float(bsdf.inputs["Metallic"].default_value), 0.0), 0.50)
            rgh = max(float(bsdf.inputs["Roughness"].default_value), 0.36)
            alp = float(bsdf.inputs["Alpha"].default_value) if "Alpha" in bsdf.inputs else 1.0
            emc = tuple(bsdf.inputs["Emission Color"].default_value) if "Emission Color" in bsdf.inputs else (0.0, 0.0, 0.0, 1.0)
            ems = float(bsdf.inputs["Emission Strength"].default_value) if "Emission Strength" in bsdf.inputs else 0.0
            bc_tex = None
            if bsdf.inputs["Base Color"].is_linked and bsdf.inputs["Base Color"].links[0].from_node.type == 'TEX_IMAGE':
                bc_tex = bsdf.inputs["Base Color"].links[0].from_node.image
            nt = m.node_tree
            nt.nodes.clear()
            out_n = nt.nodes.new("ShaderNodeOutputMaterial")
            nb = nt.nodes.new("ShaderNodeBsdfPrincipled")
            nt.links.new(nb.outputs["BSDF"], out_n.inputs["Surface"])
            if bc_tex is not None:
                tn = nt.nodes.new("ShaderNodeTexImage")
                tn.image = bc_tex
                nt.links.new(tn.outputs["Color"], nb.inputs["Base Color"])
            else:
                nb.inputs["Base Color"].default_value = bc
            nb.inputs["Metallic"].default_value = met
            nb.inputs["Roughness"].default_value = rgh
            if "Alpha" in nb.inputs:
                nb.inputs["Alpha"].default_value = alp
            if "Emission Color" in nb.inputs and ems > 0.0:
                nb.inputs["Emission Color"].default_value = emc
                nb.inputs["Emission Strength"].default_value = ems


def count_tris_instanced(objs: List[bpy.types.Object]) -> Tuple[int, int]:
    u_seen = set()
    u = 0
    inst = 0
    for o in objs:
        if o.type == 'MESH' and o.data:
            o.data.calc_loop_triangles()
            inst += len(o.data.loop_triangles)
            if o.data.name not in u_seen:
                u_seen.add(o.data.name)
                u += len(o.data.loop_triangles)
    return u, inst


def decimate_objects_to_budget(objs: List[bpy.types.Object], max_inst_tris: int) -> None:
    """Applies DECIMATE modifier in-memory (applied at export via export_apply=True) until inst_tris <= max_inst_tris."""
    _, cur = count_tris_instanced(objs)
    if cur <= max_inst_tris:
        return
    # Make meshes single-user for decimation only if needed? Wait: preserving shared meshes speeds up decimation!
    ratio = max(0.08, min(0.92, (max_inst_tris * 0.88) / max(1, cur)))
    seen_me = set()
    for o in objs:
        if o.type != 'MESH' or not o.data:
            continue
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        if t < 80 or o.data.name in seen_me:
            continue
        seen_me.add(o.data.name)
        mod = o.modifiers.new(name="_WebGLDec", type='DECIMATE')
        mod.ratio = ratio
        bpy.context.view_layer.update()
        deps = bpy.context.evaluated_depsgraph_get()
        ev = o.evaluated_get(deps)
        new_me = bpy.data.meshes.new_from_object(ev)
        old_me = o.data
        old_name = old_me.name
        # Remap ALL objects sharing old_me to new_me so instanced ratio scales accurately!
        for other in bpy.data.objects:
            if other.type == 'MESH' and other.data == old_me:
                other.data = new_me
        o.modifiers.remove(mod)
        new_me.name = old_name
    # Second pass if still slightly above target
    _, cur2 = count_tris_instanced(objs)
    if cur2 > max_inst_tris:
        r2 = max(0.10, (max_inst_tris * 0.85) / max(1, cur2))
        seen_me.clear()
        for o in objs:
            if o.type != 'MESH' or not o.data or o.data.name in seen_me:
                continue
            o.data.calc_loop_triangles()
            if len(o.data.loop_triangles) < 40:
                continue
            seen_me.add(o.data.name)
            mod = o.modifiers.new(name="_WebGLDec2", type='DECIMATE')
            mod.ratio = r2
            bpy.context.view_layer.update()
            ev = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
            new_me = bpy.data.meshes.new_from_object(ev)
            old_me = o.data
            old_name = old_me.name
            for other in bpy.data.objects:
                if other.type == 'MESH' and other.data == old_me:
                    other.data = new_me
            o.modifiers.remove(mod)
            new_me.name = old_name


def center_objects_z0(objs: List[bpy.types.Object]) -> None:
    """Centers top-level object(s) in XY and grounds min Z to 0.0 (for vehicle_parts)."""
    bpy.context.view_layer.update()
    mn = Vector((1e9, 1e9, 1e9))
    mx = Vector((-1e9, -1e9, -1e9))
    for o in objs:
        if o.type == 'MESH':
            for c in o.bound_box:
                w = o.matrix_world @ Vector(c)
                mn.x = min(mn.x, w.x); mn.y = min(mn.y, w.y); mn.z = min(mn.z, w.z)
                mx.x = max(mx.x, w.x); mx.y = max(mx.y, w.y); mx.z = max(mx.z, w.z)
    if mn.x > 1e8:
        return
    shift = Vector((-0.5 * (mn.x + mx.x), -0.5 * (mn.y + mx.y), -mn.z))
    obj_set = set(objs)
    for o in objs:
        if o.parent is None or o.parent not in obj_set:
            mw = o.matrix_world.copy()
            o.matrix_world = Matrix.Translation(shift) @ mw
    bpy.context.view_layer.update()


def do_export(objs: List[bpy.types.Object], out_glb: Path, max_tris: int) -> None:
    # Delete non-exported objects so parent links stay clean and hidden refs aren't pulled in
    keep_set = set(objs)
    for o in list(bpy.data.objects):
        if o not in keep_set:
            bpy.data.objects.remove(o, do_unlink=True)
    # Remove any armature modifiers if exporting static mesh? Keep empties/armatures only if in keep_set
    clamp_all_used_materials_perfil_a(objs)
    decimate_objects_to_budget(objs, max_tris)
    bpy.context.view_layer.update()
    u, i = count_tris_instanced([o for o in bpy.data.objects if o.type == 'MESH'])
    bpy.ops.object.select_all(action='DESELECT')
    for o in bpy.data.objects:
        if o.type in ('MESH', 'EMPTY', 'ARMATURE'):
            o.hide_viewport = False
            o.select_set(True)
    out_glb.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(out_glb),
        export_format='GLB',
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_materials='EXPORT',
        export_cameras=False,
        export_lights=False,
    )
    print(f"[A5 EXPORT] {out_glb.relative_to(MODELS_DIR)} | unique={u:,} inst={i:,} (<={max_tris:,}) | {out_glb.stat().st_size/1024:.1f} KB")
    assert i <= max_tris, f"{out_glb.name} exceeded {max_tris}: {i}"


# ---------------------------------------------------------------------------
# 1. MCH_41 QA Sheet
# ---------------------------------------------------------------------------
def render_mch41_qa() -> None:
    m41_blend = BLEND_DIR / "machinery_library" / "W4_tps_flaps_payload" / "MCH_41_tps_pin_welding_station.blend"
    bpy.ops.wm.open_mainfile(filepath=str(m41_blend))
    col = bpy.data.collections.get("ASSET_MCH_41_tps_pin_welding_station")
    objs = list(col.all_objects) if col else [o for o in bpy.data.objects if o.type == 'MESH']
    out_png = QA_DIR / "MCH_41_tps_pin_welding_station_sheet.png"
    w8.render_4view_sheet(objs, "MCH_41_tps_pin_welding_station", out_png)
    print(f"[A5 QA] Saved {out_png} ({out_png.stat().st_size/1024:.1f} KB)")


# ---------------------------------------------------------------------------
# 2. Booster V3 Full + 3 Parts (from superheavy_v3_modular.blend)
# ---------------------------------------------------------------------------
def export_booster_assets() -> None:
    src = str(BLEND_DIR / "superheavy_v3_modular.blend")

    # 2a. booster_v3_full.glb (< 60k) — cull internal heavy pipe/baffle details + decimate 33x Raptors in WebGL copy
    bpy.ops.wm.open_mainfile(filepath=src)
    bcol = bpy.data.collections["02_BOOSTER_V3_MODULAR"]
    keep = []
    for o in bcol.all_objects:
        if o.type not in ('MESH', 'EMPTY'):
            continue
        # Cull hidden internal clutter in WebGL exterior full model to preserve sharp hull silhouette under 60k
        if any(k in o.name for k in ("Baffle", "Slosh", "TransferTube_Strut", "TransferTube_HoopRings", "External_Manifold", "LOX_Landing_Bracket")):
            continue
        keep.append(o)
    # Also aggressively decimate the 33x Raptor cluster mesh ONLY so hull/gridfins/HSR stay super crisp!
    rcol = bpy.data.collections.get("BOOSTER_MOD_11_RAPTORS_33X")
    if rcol:
        r_meshes = [o for o in rcol.all_objects if o.type == 'MESH']
        decimate_objects_to_budget(r_meshes, 12000)
    do_export(keep, MODELS_DIR / "vehicles" / "booster_v3_full.glb", 59000)

    # 2b. part_booster_hotstage_ring.glb (< 30k)
    bpy.ops.wm.open_mainfile(filepath=src)
    hsr = bpy.data.collections["BOOSTER_MOD_08_HSR"]
    objs = [o for o in hsr.all_objects if o.type in ('MESH', 'EMPTY')]
    center_objects_z0(objs)
    do_export(objs, MODELS_DIR / "vehicle_parts" / "part_booster_hotstage_ring.glb", 29500)

    # 2c. part_booster_grid_fins.glb (< 30k)
    bpy.ops.wm.open_mainfile(filepath=src)
    gf = bpy.data.collections["BOOSTER_MOD_10_GRIDFINS"]
    objs = [o for o in gf.all_objects if o.type in ('MESH', 'EMPTY')]
    center_objects_z0(objs)
    do_export(objs, MODELS_DIR / "vehicle_parts" / "part_booster_grid_fins.glb", 29500)

    # 2d. part_booster_aft_thrust_puck.glb (< 30k)
    bpy.ops.wm.open_mainfile(filepath=src)
    aft = bpy.data.collections["BOOSTER_MOD_01_AFT"]
    objs = [o for o in aft.all_objects if o.type in ('MESH', 'EMPTY')]
    center_objects_z0(objs)
    do_export(objs, MODELS_DIR / "vehicle_parts" / "part_booster_aft_thrust_puck.glb", 29500)


# ---------------------------------------------------------------------------
# 3. Starship HLS Mockup (reusing poblar_flota_starbase_dic2026.py:376-439 geometry)
# ---------------------------------------------------------------------------
def export_hls_mockup() -> None:
    scene = w8.reset_scene()
    col = bpy.data.collections.new("Starship_HLS_Mockup")
    scene.collection.children.link(col)
    mats = {
        "hls_white": w8.make_mat("HLS_Thermal_White", "#EFF2F5", 0.08, 0.42),
        "hls_window": w8.make_mat("HLS_FlightDeck_Window", "#18222C", 0.14, 0.36),
        "steel_dark": w8.make_mat("HLS_Steel_Dark", "#343A42", 0.46, 0.46),
        "hls_solar": w8.make_mat("HLS_Solar_Band", "#183B66", 0.32, 0.38),
        "safety_yellow": w8.make_mat("HLS_Safety_Yellow", "#E5B420", 0.16, 0.40),
    }

    root = bpy.data.objects.new("Starship_HLS_Cabin_1_Root", None)
    root.empty_display_type = 'PLAIN_AXES'
    root.empty_display_size = 3.0
    col.objects.link(root)

    # 1. Pedestal H=1.20 m
    bm_st = bmesh.new()
    for i in range(36):
        a0 = 2.0 * math.pi * i / 36
        a1 = 2.0 * math.pi * (i + 1) / 36
        w8.bm_beam(bm_st, (4.65 * math.cos(a0), 4.65 * math.sin(a0), 1.12), (4.65 * math.cos(a1), 4.65 * math.sin(a1), 1.12), 0.28, 0.16, 0)
    for k in range(8):
        a = math.radians(k * 45.0)
        ca, sa = math.cos(a), math.sin(a)
        px, py = 4.65 * ca, 4.65 * sa
        w8.bm_box(bm_st, px - 0.18, px + 0.18, py - 0.18, py + 0.18, 0.0, 1.05, 0)
        w8.bm_box(bm_st, 4.80 * ca - 0.14, 4.80 * ca + 0.14, 4.80 * sa - 0.14, 4.80 * sa + 0.14, 1.20, 1.50, 1)
    w8.finish_obj("HLS_Cabin_1_Stand", bm_st, col, [mats["steel_dark"], mats["safety_yellow"]], parent=root)

    # 2. Hull, solar band, EVA airlock, nose cone, NDS docking ring, 5 flight deck windows, 3-level scaffold
    bm = bmesh.new()
    z0 = 1.26
    w8.bm_cyl(bm, (0.0, 0.0, z0 + 5.0), 4.50, 10.0, 'Z', 40, 0)
    for zr in (z0 + 0.12, z0 + 3.4, z0 + 6.8, z0 + 10.0):
        w8.bm_cyl(bm, (0.0, 0.0, zr), 4.58, 0.18, 'Z', 40, 2)
    w8.bm_cyl(bm, (0.0, 0.0, z0 + 2.05), 4.55, 2.30, 'Z', 40, 3)
    w8.bm_box(bm, -1.35, 1.35, -4.72, -4.35, z0 + 1.2, z0 + 4.4, 2)
    w8.bm_box(bm, -0.95, 0.95, -4.78, -4.68, z0 + 1.5, z0 + 4.1, 0)
    # Conical upper flight deck (R 4.50 -> 2.80)
    res_c = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=40, radius1=4.50, radius2=2.80, depth=4.80,
        matrix=Matrix.Translation((0.0, 0.0, z0 + 12.4))
    )
    vs_c = set(res_c["verts"])
    for f in bm.faces:
        if all(v in vs_c for v in f.verts):
            f.material_index = 0
    w8.bm_cyl(bm, (0.0, 0.0, z0 + 15.2), 1.45, 0.85, 'Z', 24, 2)
    for ang_deg in (-130, -110, -90, -70, -50):
        a = math.radians(ang_deg)
        wx, wy = 4.25 * math.cos(a), 4.25 * math.sin(a)
        m_win = Matrix.Translation((wx, wy, z0 + 11.45)) @ Matrix.Rotation(a + math.pi * 0.5, 4, 'Z') @ Matrix.Rotation(math.radians(-18.0), 4, 'X') @ Matrix.Diagonal((1.25, 0.25, 1.05, 1.0))
        rw = bmesh.ops.create_cube(bm, size=1.0, matrix=m_win)
        vw = set(rw["verts"])
        for f in bm.faces:
            if all(v in vw for v in f.verts):
                f.material_index = 1
    for sx in (5.2, 7.6):
        for sy in (-3.2, 3.2):
            w8.bm_box(bm, sx - 0.12, sx + 0.12, sy - 0.12, sy + 0.12, 0.0, 12.5, 2)
    for lz in (3.8, 7.8, 11.8):
        w8.bm_box(bm, 4.8, 7.8, -3.4, 3.4, lz - 0.18, lz, 2)
        w8.bm_box(bm, 7.72, 7.82, -3.4, 3.4, lz, lz + 1.05, 4)
        w8.bm_box(bm, 4.8, 7.8, -3.42, -3.32, lz, lz + 1.05, 4)
        w8.bm_box(bm, 4.8, 7.8, 3.32, 3.42, lz, lz + 1.05, 4)
    w8.finish_obj("Starship_HLS_Cabin_1_Mockup", bm, col, [mats["hls_white"], mats["hls_window"], mats["steel_dark"], mats["hls_solar"], mats["safety_yellow"]], parent=root)

    do_export(list(col.all_objects), MODELS_DIR / "vehicles" / "starship_hls_mockup.glb", 59000)


# ---------------------------------------------------------------------------
# 4. Sanchez Site (ring yard + OLM assembly) & part_olm_top_deck_section
# ---------------------------------------------------------------------------
def _add_olm_top_deck_bm(bm: bmesh.types.BMesh, cx: float, cy: float, z0: float, m_steel: int, m_dark: int, m_yel: int) -> None:
    """Builds a modular OLM v2 top deck quadrant/ring section (Ø14.0 m x 4.5 m)."""
    r_in, r_out = 4.65, 7.0
    n_seg = 24
    for i in range(n_seg):
        a0 = 2.0 * math.pi * i / n_seg
        a1 = 2.0 * math.pi * (i + 1) / n_seg
        am = 0.5 * (a0 + a1)
        p0 = ((r_in + r_out) * 0.5 * math.cos(a0) + cx, (r_in + r_out) * 0.5 * math.sin(a0) + cy, z0 + 2.25)
        p1 = ((r_in + r_out) * 0.5 * math.cos(a1) + cx, (r_in + r_out) * 0.5 * math.sin(a1) + cy, z0 + 2.25)
        w8.bm_beam(bm, p0, p1, r_out - r_in, 4.50, m_steel)
        if i % 2 == 0:
            hx, hy = cx + (r_in - 0.15) * math.cos(am), cy + (r_in - 0.15) * math.sin(am)
            w8.bm_box(bm, hx - 0.35, hx + 0.35, hy - 0.35, hy + 0.35, z0 + 3.2, z0 + 4.45, m_yel)
    # 6 heavy bottom anchor gussets
    for k in range(6):
        a = 2.0 * math.pi * k / 6
        gx, gy = cx + r_out * math.cos(a), cy + r_out * math.sin(a)
        w8.bm_box(bm, gx - 0.65, gx + 0.65, gy - 0.65, gy + 0.65, z0, z0 + 1.2, m_dark)


def export_sanchez_and_olm_part() -> None:
    # 4a. part_olm_top_deck_section.glb (< 30k)
    w8.reset_scene()
    P = w8.make_palette()
    col = bpy.data.collections.new("part_olm_top_deck_section")
    bpy.context.scene.collection.children.link(col)
    root = bpy.data.objects.new("part_olm_top_deck_section_Root", None)
    col.objects.link(root)
    bm = bmesh.new()
    _add_olm_top_deck_bm(bm, 0.0, 0.0, 0.0, 0, 1, 2)
    w8.finish_obj("OLM_Top_Deck_Ring_Assembly", bm, col, [P["steel_mid"], P["steel_dark"], P["yellow"]], parent=root)
    do_export(list(col.all_objects), MODELS_DIR / "vehicle_parts" / "part_olm_top_deck_section.glb", 29500)

    # 4b. sanchez_site_ring_yard.glb (<= 32.5k) — 180 x 140 m ring yard concrete pad + 6 staged 9m rings + work tents + gantry rails
    w8.reset_scene()
    P = w8.make_palette()
    col = bpy.data.collections.new("sanchez_site_ring_yard")
    bpy.context.scene.collection.children.link(col)
    root = bpy.data.objects.new("sanchez_site_ring_yard_Root", None)
    col.objects.link(root)
    bm = bmesh.new()
    w8.bm_box(bm, -90.0, 90.0, -70.0, 70.0, 0.0, 0.12, 0)         # concrete yard slab
    # Yellow SPMT haul road lines
    for ry in (-8.0, 8.0):
        w8.bm_box(bm, -86.0, 86.0, ry - 0.18, ry + 0.18, 0.12, 0.18, 1)
    # 6 staged 9 m stainless steel barrel rings on ring stands
    for rx, ry, rh in ((-52, -32, 3.66), (-36, -32, 5.49), (-20, -32, 7.32), (-52, 32, 3.66), (-36, 32, 3.66), (-20, 32, 5.49)):
        w8.bm_cyl(bm, (rx, ry, 0.12 + 0.35), 4.75, 0.70, 'Z', 24, 2)
        w8.bm_cyl(bm, (rx, ry, 0.82 + rh * 0.5), 4.50, rh, 'Z', 24, 3)
    # 2 open high-bay work canopies (shelter tents)
    for tx, ty in ((24.0, -34.0), (24.0, 34.0)):
        for sx in (-16.0, 16.0):
            for sy in (-10.0, 10.0):
                w8.bm_box(bm, tx + sx - 0.35, tx + sx + 0.35, ty + sy - 0.35, ty + sy + 0.35, 0.12, 22.0, 2)
        w8.bm_box(bm, tx - 17.0, tx + 17.0, ty - 11.0, ty + 11.0, 22.0, 23.6, 4)
    # Crawler crane staging pad East + perimeter light towers
    w8.bm_box(bm, 54.0, 82.0, -24.0, 24.0, 0.12, 0.32, 2)
    for lx in (-82.0, 0.0, 82.0):
        for ly in (-62.0, 62.0):
            w8.bm_box(bm, lx - 0.28, lx + 0.28, ly - 0.28, ly + 0.28, 0.12, 18.0, 2)
            w8.bm_box(bm, lx - 0.85, lx + 0.85, ly - 0.45, ly + 0.45, 18.0, 18.6, 5)
    w8.finish_obj("Sanchez_Ring_Yard_Assembly", bm, col, [P["concrete"], P["yellow"], P["steel_dark"], P["steel_304l"], P["white"], P["cyan"]], parent=root)
    do_export(list(col.all_objects), MODELS_DIR / "sanchez_site" / "sanchez_site_ring_yard.glb", 32500)

    # 4c. sanchez_olm_assembly.glb (< 60k) — heavy pre-assembly yard (55 x 48 x 18 m) with OLM top deck + flame deflector frame + SQD jig
    w8.reset_scene()
    P = w8.make_palette()
    col = bpy.data.collections.new("sanchez_olm_assembly")
    bpy.context.scene.collection.children.link(col)
    root = bpy.data.objects.new("sanchez_olm_assembly_Root", None)
    col.objects.link(root)
    bm = bmesh.new()
    w8.bm_box(bm, -27.5, 27.5, -24.0, 24.0, 0.0, 0.18, 0)
    # OLM Top Deck on heavy assembly crib stands
    _add_olm_top_deck_bm(bm, -10.5, 0.0, 1.80, 1, 2, 3)
    for k in range(6):
        a = 2.0 * math.pi * k / 6
        px, py = -10.5 + 7.0 * math.cos(a), 7.0 * math.sin(a)
        w8.bm_box(bm, px - 0.9, px + 0.9, py - 0.9, py + 0.9, 0.18, 1.80, 2)
    # Flame deflector steel pyramid module East
    w8.bm_box(bm, 6.0, 22.0, -9.0, 9.0, 0.18, 2.20, 2)
    w8.bm_beam(bm, (6.5, 0.0, 2.20), (14.0, 0.0, 9.80), 14.0, 0.95, 1)
    w8.bm_beam(bm, (21.5, 0.0, 2.20), (14.0, 0.0, 9.80), 14.0, 0.95, 1)
    # SQD arm housing fabrication frame North
    w8.bm_box(bm, -6.0, 18.0, 12.0, 20.5, 0.18, 1.60, 2)
    w8.bm_box(bm, -4.5, 16.5, 13.5, 19.0, 1.60, 6.80, 4)
    # Heavy gantry portal frame spanning OLM pad
    for sx in (-24.5, 24.5):
        for sy in (-16.0, 16.0):
            w8.bm_box(bm, sx - 0.5, sx + 0.5, sy - 0.5, sy + 0.5, 0.18, 17.2, 3)
    w8.bm_box(bm, -25.0, 25.0, -16.6, -15.4, 17.2, 18.0, 3)
    w8.bm_box(bm, -25.0, 25.0,  15.4,  16.6, 17.2, 18.0, 3)
    w8.finish_obj("Sanchez_OLM_PreAssembly_Site", bm, col, [P["concrete"], P["steel_mid"], P["steel_dark"], P["yellow"], P["white"]], parent=root)
    do_export(list(col.all_objects), MODELS_DIR / "sanchez_site" / "sanchez_olm_assembly.glb", 59000)


# ---------------------------------------------------------------------------
# 5. Pad 1 Modular (adapted cleanly from Pad 2 .blend files with pad1_ prefix!)
# ---------------------------------------------------------------------------
def _rename_prefix_pad1(objs: List[bpy.types.Object]) -> None:
    for o in objs:
        nm = o.name
        if nm.startswith("Pad2_"):
            o.name = "pad1_" + nm[5:]
        elif nm.startswith("pad2_"):
            o.name = "pad1_" + nm[5:]
        elif nm.startswith("PAD2_"):
            o.name = "pad1_" + nm[5:]
        elif nm.startswith(("SQD_", "Chopsticks_", "Tower_")):
            o.name = "pad1_" + nm
        if o.data and o.data.users == 1:
            dm = o.data.name
            if dm.startswith("Pad2_"):
                o.data.name = "pad1_" + dm[5:]
            elif dm.startswith("pad2_"):
                o.data.name = "pad1_" + dm[5:]


def export_pad1_modular() -> None:
    jobs = [
        ("pad2_olm_trench.blend", "launch_site/pad1_olm_v2_trench.glb", 57000),
        ("pad2_tower_v2.blend", "launch_site/pad1_tower_v2_modular.glb", 78000),
        ("pad2_chopsticks.blend", "launch_site/pad1_chopsticks.glb", 30000),
        ("pad2_sqd_arm.blend", "launch_site/pad1_sqd_arm.glb", 16000),
    ]
    for blend_nm, out_rel, cap in jobs:
        bpy.ops.wm.open_mainfile(filepath=str(BLEND_DIR / blend_nm))
        objs = [o for o in bpy.data.objects if o.type in ('MESH', 'EMPTY', 'ARMATURE')]
        _rename_prefix_pad1(objs)
        do_export(objs, MODELS_DIR / out_rel, cap)


def main() -> None:
    bpy.context.preferences.filepaths.save_version = 0
    render_mch41_qa()
    export_booster_assets()
    export_hls_mockup()
    export_sanchez_and_olm_part()
    export_pad1_modular()
    print("[A5 DONE] All 12 active TX GLBs + MCH_41 QA sheet generated cleanly!")


if __name__ == "__main__":
    main()
