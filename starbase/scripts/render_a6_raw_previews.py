#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_a6_raw_previews.py
=========================
Renders clean BLENDER_EEVEE preview PNGs (640x360) into
`juego_starfactory_web/.cache/raw_previews/` matching Track C catalog
`shop_card.preview_images[]` stems 1:1:
  - stations/st01.png .. stations/st22.png
  - facilities/<id>.png (active TX facilities)
  - variants/<id>.png (all 10 variants)
Never modifies source .blend or .glb files!
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import List, Optional, Tuple

import bmesh
import bpy
from mathutils import Matrix, Vector

BASE = Path(r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship")
RAW_DIR = BASE / "juego_starfactory_web" / ".cache" / "raw_previews"
MODELS = BASE / "web_simulador" / "models" / "starbase"
SF_VIDEO = BASE / "Blender" / "starbase" / "video_production" / "Starfactory_Produccion_Video.blend"
SF_SPACEX = BASE / "Blender" / "starfactory" / "Starfactory_SpaceX.blend"
GIGA_BLEND = BASE / "Blender" / "starbase" / "gigabay.blend"


def _setup_eevee(scene, w=640, h=360):
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = w
    scene.render.resolution_y = h
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 4


def _clear_scene(scene):
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
    for pool in (bpy.data.meshes, bpy.data.materials, bpy.data.lights, bpy.data.cameras, bpy.data.worlds):
        for x in list(pool):
            pool.remove(x)
    _setup_eevee(scene)
    w = bpy.data.worlds.new("_PV_World")
    w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (0.12, 0.16, 0.22, 1.0)
    bg.inputs["Strength"].default_value = 1.0
    scene.world = w
    sd = bpy.data.lights.new("_PV_Sun", 'SUN')
    sd.energy = 3.2
    so = bpy.data.objects.new("_PV_Sun", sd)
    so.rotation_euler = (math.radians(52), math.radians(12), math.radians(-38))
    scene.collection.objects.link(so)
    fd = bpy.data.lights.new("_PV_Fill", 'SUN')
    fd.energy = 1.1
    fd.use_shadow = False
    fo = bpy.data.objects.new("_PV_Fill", fd)
    fo.rotation_euler = (math.radians(65), 0.0, math.radians(140))
    scene.collection.objects.link(fo)


def _snap_bbox(scene, objs: List[bpy.types.Object], out_png: Path, angle_xy=(0.82, -0.82, 0.48), lens=32.0):
    meshes = [o for o in objs if o.type == 'MESH' and not o.hide_render]
    if not meshes:
        return False
    mn = Vector((1e9, 1e9, 1e9))
    mx = Vector((-1e9, -1e9, -1e9))
    for o in meshes:
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            mn.x = min(mn.x, w.x); mn.y = min(mn.y, w.y); mn.z = min(mn.z, w.z)
            mx.x = max(mx.x, w.x); mx.y = max(mx.y, w.y); mx.z = max(mx.z, w.z)
    ctr = (mn + mx) * 0.5
    span = max(mx.x - mn.x, mx.y - mn.y, mx.z - mn.z, 2.0)
    dist = span * 1.45
    eye = ctr + Vector(angle_xy) * dist
    cd = bpy.data.cameras.get("_PV_Cam") or bpy.data.cameras.new("_PV_Cam")
    cd.lens = lens
    cd.clip_start = 0.2
    cd.clip_end = 4000.0
    co = bpy.data.objects.get("_PV_Cam") or bpy.data.objects.new("_PV_Cam", cd)
    if co.name not in scene.collection.objects:
        scene.collection.objects.link(co)
    co.location = eye
    co.rotation_euler = (ctr - eye).to_track_quat('-Z', 'Y').to_euler()
    scene.camera = co
    out_png.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(out_png)
    bpy.ops.render.render(write_still=True)
    return True


def _render_glb(glb_path: Path, out_png: Path, angle_xy=(0.82, -0.82, 0.45), lens=32.0):
    if not glb_path.is_file():
        print(f"[SKIP] Missing GLB {glb_path.name}")
        return
    scene = bpy.context.scene
    _clear_scene(scene)
    bpy.ops.import_scene.gltf(filepath=str(glb_path))
    objs = [o for o in bpy.data.objects if o.type == 'MESH']
    ok = _snap_bbox(scene, objs, out_png, angle_xy=angle_xy, lens=lens)
    if ok:
        print(f"[PV] {out_png.relative_to(RAW_DIR)}")


def main() -> None:
    st_dir = RAW_DIR / "stations"
    fac_dir = RAW_DIR / "facilities"
    var_dir = RAW_DIR / "variants"
    st_dir.mkdir(parents=True, exist_ok=True)
    fac_dir.mkdir(parents=True, exist_ok=True)
    var_dir.mkdir(parents=True, exist_ok=True)

    # --- 1. ST01..ST15 from Starfactory_Produccion_Video.blend (isolated lighting + bbox framing) ---
    bpy.ops.wm.open_mainfile(filepath=str(SF_VIDEO))
    scene = bpy.context.scene
    _setup_eevee(scene)
    # Use single shadowless sun to avoid Shadow buffer full in massive 95MB master scene!
    for o in bpy.data.objects:
        if o.type == 'LIGHT' and o.data:
            o.data.use_shadow = False
    sf_sun_d = bpy.data.lights.new("_PV_ST_Sun", 'SUN')
    sf_sun_d.energy = 3.0
    sf_sun_d.use_shadow = False
    sf_sun = bpy.data.objects.new("_PV_ST_Sun", sf_sun_d)
    sf_sun.rotation_euler = (math.radians(52), 0.0, math.radians(-35))
    scene.collection.objects.link(sf_sun)

    st_map = {
        "st01": "ST01_Bobinas_Acero_304L",
        "st02": "ST02_Linea_Rolado_Anillos_V16",
        "st03": "ST03_Apilado_Barril4X_Elevador_V16",
        "st04": "ST04_Prensa_Hidraulica_Domos_V16",
        "st05": "ST05_Celda_Robotica_TPS",
        "st07": "ST07_Soldadura_Orbital_Domo_V16",
        "st08": "ST08_Union_Domo_Barril_Sleeving_V16",
        "st09": "ST09_Soldadura_Pines_TPS_MCH41_V16",
        "st10": "ST10_Carga_Base_Ruedas_MCH34_V16",
        "st11": "ST11_Convoy_Remolcador_MCH34_V16",
        "st12": "ST12_Revista_12_Secciones_Fase1_V16",
        "st13": "ST13_Nave_Ojivas_Union_NC_PL3_V16",
        "st14": "ST14_Integracion_Aletas_Delanteras_V16",
        "st15": "ST15_Ensamblaje_Ojiva_MCH16",
    }
    # Isolate each station collection cleanly so no building shell or neighboring bay occludes it
    all_meshes_sf = [o for o in bpy.data.objects if o.type == 'MESH']
    orig_hide = {o: o.hide_render for o in all_meshes_sf}
    for stem, col_nm in st_map.items():
        cc = bpy.data.collections.get(col_nm)
        if cc:
            target = {o for o in cc.all_objects if o.type == 'MESH'}
            for o in all_meshes_sf:
                o.hide_render = (o not in target)
            ok = _snap_bbox(scene, list(target), st_dir / f"{stem}.png", angle_xy=(0.75, -0.85, 0.45), lens=32.0)
            if ok:
                print(f"[PV] stations/{stem}.png")
    for o, hv in orig_hide.items():
        o.hide_render = hv

    # --- 2. ST06 from mb1_rear_raptor_annex.glb, ST16..ST22 from station GLBs ---
    _render_glb(MODELS / "production_site" / "mb1_rear_raptor_annex.glb", st_dir / "st06.png")
    for stem, fn in (
        ("st16", "st16_header_tanks.glb"),
        ("st17", "st17_booster_transfer_tube.glb"),
        ("st18", "st18_ship_downcomers.glb"),
        ("st19", "st19_ship_flaps_fab.glb"),
        ("st20", "st20_booster_hsr.glb"),
        ("st21", "st21_booster_grid_fins.glb"),
        ("st22", "st22_payload_bay_variants.glb"),
    ):
        _render_glb(MODELS / "production_site" / fn, st_dir / f"{stem}.png")

    # --- 3. Key TX Facilities from GLBs (1:1 stems from facilities.json) ---
    fac_glbs = [
        ("starfactory", MODELS / "production_site" / "starfactory.glb"),
        ("megabay_1", MODELS / "production_site" / "megabay_1.glb"),
        ("mb1_rear_raptor_annex", MODELS / "production_site" / "mb1_rear_raptor_annex.glb"),
        ("megabay_2", MODELS / "production_site" / "megabay_2.glb"),
        ("gigabay", MODELS / "production_site" / "gigabay_lod0_webgl.glb"),
        ("sanchez_site", MODELS / "sanchez_site" / "sanchez_site_ring_yard.glb"),
        ("pad1_modular", MODELS / "launch_site" / "pad1_olm_v2_trench.glb"),
        ("pad2_complex_assembly", MODELS / "launch_site" / "pad2_complex_assembly.glb"),
        ("launch_site_tank_farms", MODELS / "launch_site" / "launch_site_tank_farms.glb"),
        ("masseys_test_complex", MODELS / "masseys_site" / "masseys_test_complex.glb"),
        ("masseys_can_crusher_1", MODELS / "masseys_site" / "masseys_can_crusher_1.glb"),
        ("masseys_supercrusher_2", MODELS / "masseys_site" / "masseys_supercrusher_2.glb"),
        ("masseys_east_expansion", MODELS / "masseys_site" / "masseys_east_expansion.glb"),
        ("SPMT_C1_BOOSTER", MODELS / "machinery" / "MCH_33_spmt_bts_night_kit.glb"),
        ("SPMT_C2_SHIP", MODELS / "machinery" / "MCH_34_ring_barrel_transfer_cart.glb"),
        ("TUG_ELECTRICO_HERO", MODELS / "machinery" / "MCH_39_flatbed_coil_truck.glb"),
    ]
    for fid, gp in fac_glbs:
        _render_glb(gp, fac_dir / f"{fid}.png", angle_xy=(0.82, -0.82, 0.42))

    # --- 3b. Interior MCC facility previews directly from live .blend ---
    bpy.ops.wm.open_mainfile(filepath=str(SF_SPACEX))
    scene = bpy.context.scene
    _setup_eevee(scene)
    for o in bpy.data.objects:
        if o.type == 'LIGHT' and o.data:
            o.data.use_shadow = False
    mb1_mcc = [bpy.data.objects[n] for n in ("MB1_MCC_Interior_Consoles_5x", "MCC_MB1_Flight_Director_Podium", "MB1_MCC_Screens_Emissive") if bpy.data.objects.get(n)]
    if mb1_mcc:
        tset = set(mb1_mcc)
        for o in bpy.data.objects:
            if o.type == 'MESH':
                o.hide_render = (o not in tset)
        _snap_bbox(scene, mb1_mcc, fac_dir / "MB1_Mission_Control_Center.png", angle_xy=(0.95, 0.40, 0.35), lens=26.0)
        print("[PV] facilities/MB1_Mission_Control_Center.png")

    bpy.ops.wm.open_mainfile(filepath=str(GIGA_BLEND))
    scene = bpy.context.scene
    _setup_eevee(scene)
    for o in bpy.data.objects:
        if o.type == 'LIGHT' and o.data:
            o.data.use_shadow = False
    c11 = bpy.data.collections.get("11_Gigabay_Mission_Control_Center")
    if c11:
        tset = {o for o in c11.all_objects if o.type == 'MESH'}
        for o in bpy.data.objects:
            if o.type == 'MESH':
                o.hide_render = (o not in tset)
        _snap_bbox(scene, list(tset), fac_dir / "Gigabay_Mission_Control_Center.png", angle_xy=(0.65, -0.75, 0.30), lens=26.0)
        print("[PV] facilities/Gigabay_Mission_Control_Center.png")

    # --- 4. Variants (1:1 stems from starship_variants.json) ---
    var_glbs = [
        ("VAR-V3-PEZ", MODELS / "vehicles" / "ship_v3_full.glb"),
        ("VAR-V3-CHOMP", MODELS / "vehicles" / "ship_v3_full.glb"),
        ("VAR-TANKER", MODELS / "vehicles" / "ship_v3_full.glb"),
        ("VAR-DEPOT", MODELS / "vehicles" / "booster_v3_full.glb"),
        ("VAR-ORBITAL-LAB", MODELS / "vehicles" / "ship_v3_full.glb"),
        ("VAR-HLS-LUNAR", MODELS / "vehicles" / "starship_hls_mockup.glb"),
        ("VAR-V4-HEAVY", MODELS / "vehicles" / "booster_v3_full.glb"),
        ("VAR-MARS-EXP", MODELS / "vehicles" / "ship_v3_full.glb"),
        ("VAR-E2E-CARGO", MODELS / "vehicles" / "ship_v3_full.glb"),
        ("VAR-E2E-PAX", MODELS / "vehicles" / "starship_hls_mockup.glb"),
    ]
    for idx, (vid, gp) in enumerate(var_glbs):
        ang = (0.85 if idx % 2 == 0 else -0.85, 0.78, 0.24 + 0.04 * (idx % 3))
        _render_glb(gp, var_dir / f"{vid}.png", angle_xy=ang, lens=22.0)

    print("[A6 PREVIEWS DONE]")


if __name__ == "__main__":
    main()
