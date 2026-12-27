# -*- coding: utf-8 -*-
"""
Script Maestro Full Stack HERO: Une superheavy_v3_modular.blend (Z = 0.000 -> 72.300 m)
y ship_v3_modular.blend (Z = 72.300 -> 124.405 m) en `starship_full_stack_v3_modular.blend`:
  - Backup seguro en `_archivo/backups_blender/sueltos/starship_full_stack_v3_modular_backup_pre_hero_v3.blend`.
  - Deduplicación total de materiales (.001..512 -> material maestro único, sin huérfanos).
  - Actualización in-place de shaders M1–M5 vía `02_ship_common_materials.py::build_materials()`.
  - Rigs de vuelo unificados (`Rig_SuperHeavy_V3` + `Rig_Starship_V3` en `09_FLIGHT_RIG`).
  - Sincronización de Timeline (Frame 1 = Full Stack 124.405 m ensamblado, Frame 30/60 = Explotado).
  - Listo para Cycles + AgX.
"""
import importlib.util
import os
import re
import shutil
import sys
from pathlib import Path
import bpy
from mathutils import Vector

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SCRIPTS_STARBASE_DIR = str(Path(SCRIPT_DIR).resolve().parent)
if SCRIPTS_STARBASE_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_STARBASE_DIR)
import config_paths as cp

STARBASE_DIR = cp.STARBASE_DIR
BACKUP_DIR = os.path.join(cp.BACKUPS_BLENDER_DIR, "sueltos")
BOOSTER_BLEND = os.path.join(STARBASE_DIR, "superheavy_v3_modular.blend")
SHIP_BLEND    = os.path.join(STARBASE_DIR, "ship_v3_modular.blend")
OUT_BLEND     = os.path.join(STARBASE_DIR, "starship_full_stack_v3_modular.blend")

Z_STACK_INTERFACE = 72.300  # Cota exacta del borde superior del Hot-Staging Ring V3


def load_mod(alias, mod_path):
    spec = importlib.util.spec_from_file_location(alias, mod_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[alias] = mod
    spec.loader.exec_module(mod)
    return mod


def make_backup_if_missing(path: str):
    if os.path.exists(path):
        os.makedirs(BACKUP_DIR, exist_ok=True)
        bkp = os.path.join(BACKUP_DIR, "starship_full_stack_v3_modular_backup_pre_hero_v3.blend")
        if not os.path.exists(bkp):
            shutil.copy2(path, bkp)
            print("BACKUP CREADO:", bkp)


def deduplicate_materials():
    """Unifica todos los materiales duplicados `.NNN` al material base único (creando/renombrando base si no existe)."""
    remapped = 0
    for me in bpy.data.meshes:
        for idx, mat in enumerate(me.materials):
            if mat is None:
                continue
            m = re.match(r"^(.+)\.\d{3}$", mat.name)
            if m:
                base_name = m.group(1)
                base = bpy.data.materials.get(base_name)
                if base is None:
                    mat.name = base_name
                elif base is not mat:
                    me.materials[idx] = base
                    remapped += 1

    # Eliminar materiales huérfanos con sufijo numérico
    removed = 0
    for mat in list(bpy.data.materials):
        if re.match(r"^.+\.\d{3}$", mat.name):
            mat.use_fake_user = False
            if mat.users == 0:
                bpy.data.materials.remove(mat)
                removed += 1
    return remapped, removed


make_backup_if_missing(OUT_BLEND)

# 1. Abrir Super Heavy V3 Hero como base
bpy.ops.wm.open_mainfile(filepath=BOOSTER_BLEND)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.unit_settings.scale_length = 1.0
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.view_settings.view_transform = 'AgX'
try:
    scene.view_settings.look = 'AgX - Medium High Contrast'
except Exception:
    pass
scene.frame_start = 1
scene.frame_end = 60
scene.frame_set(1)

# 2. Importar (append) la colección completa 01_SHIP_V3_MODULAR desde ship_v3_modular.blend Hero
with bpy.data.libraries.load(SHIP_BLEND, link=False) as (data_from, data_to):
    if "01_SHIP_V3_MODULAR" in data_from.collections:
        data_to.collections = ["01_SHIP_V3_MODULAR"]

ship_coll = bpy.data.collections.get("01_SHIP_V3_MODULAR")
if ship_coll is None:
    raise RuntimeError("No se pudo importar 01_SHIP_V3_MODULAR desde ship_v3_modular.blend")
if ship_coll.name not in scene.collection.children:
    scene.collection.children.link(ship_coll)

# 3. Deduplicar materiales (.001..512 -> base único) y refrescar shaders Cinema M1-M5
remapped, removed = deduplicate_materials()

sc = load_mod(
    "_ship_common",
    os.path.join(SCRIPTS_STARBASE_DIR, "ship_v3_modular", "02_ship_common_materials.py"),
)
sc.build_materials()

# 4. Crear Empty raíz maestro del Full Stack y posicionar Ship_V3_Root exactamente en Z = 72.300 m
stack_coll = bpy.data.collections.get("03_FULL_STACK_CONTROL") or bpy.data.collections.new("03_FULL_STACK_CONTROL")
if stack_coll.name not in scene.collection.children:
    scene.collection.children.link(stack_coll)

stack_root = bpy.data.objects.get("Starship_FullStack_V3_Root")
if stack_root is None:
    stack_root = bpy.data.objects.new("Starship_FullStack_V3_Root", None)
    stack_root.empty_display_type = 'PLAIN_AXES'
    stack_root.empty_display_size = 3.0
    stack_coll.objects.link(stack_root)

booster_root = bpy.data.objects.get("Booster_V3_Root")
ship_root    = bpy.data.objects.get("Ship_V3_Root")

if booster_root:
    booster_root.parent = stack_root
    booster_root.location = (0.0, 0.0, 0.0)

if ship_root:
    ship_root.parent = stack_root
    ship_root.location = (0.0, 0.0, Z_STACK_INTERFACE)
    ship_root.keyframe_insert(data_path="location", frame=1)
    ship_root.location = (0.0, 0.0, Z_STACK_INTERFACE + 38.0)
    ship_root.keyframe_insert(data_path="location", frame=30)
    ship_root.location = (0.0, 0.0, Z_STACK_INTERFACE + 38.0)
    ship_root.keyframe_insert(data_path="location", frame=60)

# 5. Construir/actualizar ambos Rigs de vuelo en 09_FLIGHT_RIG
rig_mod = load_mod("flight_rig_v3", os.path.join(SCRIPT_DIR, "05_build_flight_rig_v3.py"))
rig_coll = bpy.data.collections.get("09_FLIGHT_RIG") or bpy.data.collections.new("09_FLIGHT_RIG")
if rig_coll.name not in scene.collection.children:
    scene.collection.children.link(rig_coll)

rig_mod.build_booster_rig(scene, booster_root, rig_coll)
rig_mod.build_ship_rig(scene, ship_root, rig_coll, wire_steel_drivers=False)

# 6. Cámaras dedicadas para el Full Stack de 124.405 m
studio_coll = bpy.data.collections.get("99_STUDIO_CAMERAS_LIGHTS") or scene.collection


def make_cam(name, loc, target, lens=36.0):
    existing = bpy.data.objects.get(name)
    if existing is not None:
        return existing
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.clip_end = 900.0
    co = bpy.data.objects.new(name, cd)
    co.location = loc
    co.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    studio_coll.objects.link(co)
    return co


cam_fs_lee  = make_cam("Cam_FS_01_Assembled_Leeward",  (96.0,  124.0, 64.0), (0.0, 0.0, 62.2), lens=38.0)
cam_fs_wind = make_cam("Cam_FS_02_Assembled_Windward", (96.0, -124.0, 64.0), (0.0, 0.0, 62.2), lens=38.0)
cam_fs_hsr  = make_cam("Cam_FS_03_HotStage_Interface", (22.0,  -24.0, 74.0), (0.0, 0.0, 71.5), lens=38.0)

scene.render.engine = 'CYCLES'
scene.view_settings.view_transform = 'AgX'
scene.frame_set(1)
scene.camera = cam_fs_lee
bpy.context.view_layer.update()

# Auditoría automática del Full Stack
lib_coll = bpy.data.collections.get("00_ASSET_LIBRARY")
lib_objs = set(lib_coll.all_objects) if lib_coll else set()
master_names = {"Raptor_3_SL_Master", "Raptor_3_RVac_Master", "Raptor_3_Booster_SL_Master", "Raptor_3_Booster_Boost_Master"}
vis_meshes = [
    o for o in scene.objects
    if o.type == 'MESH' and not o.hide_render and o not in lib_objs and o.name not in master_names
]
uv_ok = sum(1 for o in vis_meshes if len(o.data.uv_layers) > 0)
dup_mats = [m.name for m in bpy.data.materials if re.match(r"^.+\.\d{3}$", m.name)]
if dup_mats:
    raise RuntimeError(f"Materiales duplicados .NNN detectados en Full Stack: {dup_mats}")
z_mins = [min((o.matrix_world @ Vector(b)).z for b in o.bound_box) for o in vis_meshes]
z_maxs = [max((o.matrix_world @ Vector(b)).z for b in o.bound_box) for o in vis_meshes]

bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
print(f"AUDIT FULL STACK HERO | Meshes: {len(vis_meshes)} | UV: {uv_ok}/{len(vis_meshes)} ({100.0*uv_ok/max(1,len(vis_meshes)):.1f}%) | RemappedMats: {remapped} | RemovedDup: {removed} | DupMats: {len(dup_mats)} | Z=[{min(z_mins):.4f}, {max(z_maxs):.4f}] m")
print("GUARDADO FULL STACK HERO:", OUT_BLEND)
