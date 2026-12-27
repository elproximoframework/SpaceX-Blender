# -*- coding: utf-8 -*-
r"""
04_build_starlink_v3_hero.py
============================
Script maestro constructor de `starlink_v3_hero.blend` en Blender 5.1.2 (Perfil B Cinema — Cycles + AgX).

Uso (headless):
  blender --background --python 04_build_starlink_v3_hero.py

Genera:
  - D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\starlink_v3_hero.blend
"""
from __future__ import annotations

import importlib
import math
import os
import sys
from pathlib import Path

import bpy
from mathutils import Vector

_THIS_DIR = Path(__file__).resolve().parent
_SCRIPTS_DIR = _THIS_DIR.parent
for p in (str(_THIS_DIR), str(_SCRIPTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import config_paths as cp

slv3_mat = importlib.import_module("01_slv3_materials")
slv3_geo = importlib.import_module("02_slv3_geometry")
slv3_rig = importlib.import_module("03_slv3_rig_and_anim")


def _reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0

    # Motor Cycles + AgX (Blender 5.1.2)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 96
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 4
    scene.cycles.transparent_max_bounces = 8

    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0

    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"


def _make_collection(name: str, parent=None) -> bpy.types.Collection:
    coll = bpy.data.collections.new(name)
    if parent is None:
        bpy.context.scene.collection.children.link(coll)
    else:
        parent.children.link(coll)
    return coll


def _aim_object_at(obj: bpy.types.Object, target: Vector) -> None:
    direction = target - obj.location
    rot_quat = direction.to_track_quat("-Z", "Y")
    obj.rotation_euler = rot_quat.to_euler()


def _setup_orbital_lighting_and_cameras(coll_stage: bpy.types.Collection) -> None:
    scene = bpy.context.scene

    # Fondo espacial profundo (negro puro con mínima luz ambiental de rebote)
    world = bpy.data.worlds.new("World_LEO_Space")
    world.use_nodes = True
    wnt = world.node_tree
    bg = next(n for n in wnt.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (0.0005, 0.0008, 0.0014, 1.0)
    bg.inputs["Strength"].default_value = 0.35
    scene.world = world

    # 1. Sol orbital duro (0.53° diámetro angular real!)
    sun_data = bpy.data.lights.new("Sun_Orbital_Key", type="SUN")
    sun_data.energy = 6.5
    sun_data.color = (1.0, 0.985, 0.96)
    sun_data.angle = math.radians(0.53)
    sun_obj = bpy.data.objects.new("Sun_Orbital_Key", sun_data)
    sun_obj.location = (25.0, -18.0, 22.0)
    _aim_object_at(sun_obj, Vector((0.0, 0.0, 0.0)))
    coll_stage.objects.link(sun_obj)

    # 2. Earthshine (rebote azul-blanco difuso desde nadir -Z simulando la Tierra en LEO)
    earth_data = bpy.data.lights.new("Light_Earthshine_Nadir", type="AREA")
    earth_data.shape = "RECTANGLE"
    earth_data.size = 48.0
    earth_data.size_y = 22.0
    earth_data.energy = 1400.0
    earth_data.color = (0.58, 0.78, 1.0)
    earth_obj = bpy.data.objects.new("Light_Earthshine_Nadir", earth_data)
    earth_obj.location = (0.0, 0.0, -18.0)
    _aim_object_at(earth_obj, Vector((0.0, 0.0, 0.0)))
    coll_stage.objects.link(earth_obj)

    # 3. Rim light sutil para perfilar siluetas negras CFRP en el espacio
    rim_data = bpy.data.lights.new("Light_Space_Rim", type="AREA")
    rim_data.shape = "DISK"
    rim_data.size = 12.0
    rim_data.energy = 260.0
    rim_data.color = (0.76, 0.88, 1.0)
    rim_obj = bpy.data.objects.new("Light_Space_Rim", rim_data)
    rim_obj.location = (-16.0, 14.0, 12.0)
    _aim_object_at(rim_obj, Vector((0.0, 0.0, 0.0)))
    coll_stage.objects.link(rim_obj)

    # Cámaras de producción y auditoría
    cam_specs = [
        ("Cam_Hero_Deployed_Iso",  (24.0, -20.0, 14.5),  (0.0, 0.0, 0.0), 42.0),
        ("Cam_Nadir_Bus_Detail",   ( 5.8,  -4.6, -5.2),  (0.0, 0.0, 0.0), 50.0),
        ("Cam_Mid_Accordion",      (18.0, -16.0,  9.0),  (0.0, 0.0, 1.0), 38.0),
        ("Cam_Stowed_PEZ_Close",   ( 5.4,  -4.8,  3.6),  (0.0, 0.0, 0.0), 48.0),
        ("Cam_Top_Ortho_Full",     ( 0.0,   0.0, 48.0),  (0.0, 0.0, 0.0), 40.0),
    ]
    first_cam = None
    for name, loc, tgt, lens in cam_specs:
        cdata = bpy.data.cameras.new(name + "_Data")
        cdata.lens = lens
        cdata.clip_start = 0.05
        cdata.clip_end = 1000.0
        cobj = bpy.data.objects.new(name, cdata)
        cobj.location = Vector(loc)
        _aim_object_at(cobj, Vector(tgt))
        coll_stage.objects.link(cobj)
        if first_cam is None:
            first_cam = cobj
    scene.camera = first_cam


def build_starlink_v3_hero() -> str:
    _reset_scene()

    # Colecciones canónicas del activo
    coll_root = _make_collection("STARLINK_V3_HERO")
    coll_bus = _make_collection("01_SLV3_BUS_PAYLOAD", coll_root)
    coll_wings = _make_collection("02_SLV3_SOLAR_WINGS", coll_root)
    coll_mech = _make_collection("03_SLV3_MECHANISMS_ISL_HALL", coll_root)
    coll_rig = _make_collection("04_SLV3_RIG", coll_root)
    coll_stage = _make_collection("05_ORBITAL_STAGE_CAMS")

    # 1. Materiales PBR (12 oficiales + haz láser)
    mats = slv3_mat.build_all_slv3_materials()

    # 2. Geometría 1:1 en Edit/Rest Pose (Desplegado)
    assets = {
        "bus": slv3_geo.build_bus_main_assembly(mats, coll_bus),
        "wing_L": slv3_geo.build_solar_wing_assembly("L", mats, coll_wings),
        "wing_R": slv3_geo.build_solar_wing_assembly("R", mats, coll_wings),
        "backhaul": slv3_geo.build_backhaul_dishes(mats, coll_mech),
        "isl": slv3_geo.build_isl_terminals(mats, coll_mech),
        "pez_latches": slv3_geo.build_pez_latches(mats, coll_mech),
        "thrusters": slv3_geo.build_hall_thrusters(mats, coll_mech),
        "campod": slv3_geo.build_campod_f13_14_variant(mats, coll_mech),
    }

    # 3. Armature, restricciones, drivers y animación 1..240
    slv3_rig.build_starlink_v3_rig(assets, coll_rig)

    # 4. Escenario orbital (Sol 0.53°, Earthshine, cámaras)
    _setup_orbital_lighting_and_cameras(coll_stage)

    # 5. Guardar en ubicación canónica del hub
    out_path = os.path.join(cp.STARBASE_DIR, "starlink_v3_hero.blend")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=out_path)
    print(f"[OK] Guardado activo Hero Starlink V3: {out_path}")
    return out_path


if __name__ == "__main__":
    build_starlink_v3_hero()
