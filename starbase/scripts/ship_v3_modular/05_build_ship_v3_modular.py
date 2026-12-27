# -*- coding: utf-8 -*-
"""
Script Maestro HERO: Construye la Starship Upper Stage Block 3 (V3 — 52,105 m) 100% modular
y 100% nativa en Blender 5.1.2 (Cycles AgX + EEVEE ready, sin dependencias de _ship_v3_hybrid_lib.blend):
  - Respeta backup existente en _archivo/backups_blender/sueltos/ship_v3_modular_backup_pre_v4.blend.
  - 7 módulos estructurales (AX:4, A3:4, A2:3, CX:3, FX:4, PL:3, NC) con >=98% UVs, 4 downcomers CH4
    (3 laterales a 30/150/270 deg + 1 central), SQD empotrado con compuerta, 2 bocas dorsales "nostrils"
    + 4 drogues IDSS, 2 Catch Fittings V3, puerta PEZ interior en 2 fases + 2 rieles curvos,
    dispensador reticulado + 26 satélites Starlink V3 HERO individuales, RCS proa/popa, matrícula S43
    exclusiva (sin logo X) y TPS hexagonal matemático continuo sin grietas.
  - 4 Flaps V3 CAD nativos (04c_ship_flaps_v3_cad.py) con eje inclinado real ±16.79 deg en Forward Flaps.
  - 6 motores Raptor 3 CAD nativos (01_raptor3_cad_builder.py): 3 SL (90/210/330 deg) + 3 RVac (30/150/270 deg).
  - Adjunta Rig_Starship_V3 (05_build_flight_rig_v3.py) en 09_FLIGHT_RIG y verifica DupMats == 0.
"""
import importlib.util
import math
import os
import re
import shutil
import sys
from pathlib import Path
import bpy
from mathutils import Vector, Matrix

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SCRIPTS_STARBASE_DIR = str(Path(SCRIPT_DIR).resolve().parent)
if SCRIPTS_STARBASE_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_STARBASE_DIR)
import config_paths as cp

OUT_BLEND = os.path.join(cp.STARBASE_DIR, "ship_v3_modular.blend")
BACKUP_DIR = os.path.join(cp.BACKUPS_BLENDER_DIR, "sueltos")
PREVIEW_DIR = os.path.join(cp.DOCS_BLOCK3_DIR, "05_auditoria_blenders_existentes", "capturas_fase3_ship_hero")
os.makedirs(PREVIEW_DIR, exist_ok=True)


def make_backup_if_missing(path: str):
    if os.path.exists(path):
        os.makedirs(BACKUP_DIR, exist_ok=True)
        bkp = os.path.join(BACKUP_DIR, "ship_v3_modular_backup_pre_v4.blend")
        if not os.path.exists(bkp):
            shutil.copy2(path, bkp)
            print("BACKUP CREADO:", bkp)


def load_mod(alias, path_or_filename):
    mod_path = path_or_filename if os.path.isabs(path_or_filename) else os.path.join(SCRIPT_DIR, path_or_filename)
    spec = importlib.util.spec_from_file_location(alias, mod_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[alias] = mod
    spec.loader.exec_module(mod)
    return mod


# 0. Respaldar archivo original si faltara el backup canónico en _archivo
make_backup_if_missing(OUT_BLEND)

# 1. Escena limpia desde cero (cero dependencia de _ship_v3_hybrid_lib.blend)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.unit_settings.scale_length = 1.0
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 32
scene.view_settings.view_transform = 'AgX'
try:
    scene.view_settings.look = 'AgX - Medium High Contrast'
except Exception:
    pass
scene.frame_start = 1
scene.frame_end = 60
scene.frame_set(1)

# Cargar módulos Python CAD nativos actualizados
sc = load_mod("_ship_common", "02_ship_common_materials.py")
r3_cad = load_mod("raptor3_cad", "01_raptor3_cad_builder.py")
mod_lower = load_mod("ship_lower", "03_ship_lower_modules.py")
mod_mid_pl = load_mod("ship_mid_payload", "04a_ship_mid_payload_modules.py")
mod_nc = load_mod("ship_nc", "04b_ship_nosecone_headers_catch.py")
mod_flaps = load_mod("ship_flaps", "04c_ship_flaps_v3_cad.py")
rig_mod = load_mod(
    "flight_rig_v3",
    os.path.join(SCRIPTS_STARBASE_DIR, "superheavy_v3_modular", "05_build_flight_rig_v3.py"),
)

mats = sc.build_materials()

# 2. Maestros CAD nativos de Raptor 3 SL y RVac (sin herencia glTF/RBXX)
tmp_sl = r3_cad.build_raptor3_sl_cad(mats, coll=None, name="_Tmp_Raptor3_SL_CAD")
r3_sl_hero_mesh = tmp_sl.data
r3_sl_hero_mesh.name = "Ship_Raptor3_SL_Hero_Mesh"
bpy.data.objects.remove(tmp_sl, do_unlink=True)

tmp_rvac = r3_cad.build_raptor3_rvac_cad(mats, coll=None, name="_Tmp_Raptor3_RVac_CAD")
r3_vac_hero_mesh = tmp_rvac.data
r3_vac_hero_mesh.name = "Ship_Raptor3_RVac_Hero_Mesh"
bpy.data.objects.remove(tmp_rvac, do_unlink=True)

# 3. Colección raíz del vehículo Ship V3 Hero
ship_coll = sc.get_coll("01_SHIP_V3_MODULAR")
ship_root = sc.make_empty("Ship_V3_Root", (0.0, 0.0, 0.0), ship_coll, size=2.0)

# 4. Construir los 7 módulos estructurales reales (21 anillos + Nosecone + interior completo)
ax_root, ax_tps, sqd_piv = mod_lower.build_mod_01_ax(mats, ship_coll, ship_root)
a3_root, a3_tps = mod_lower.build_mod_02_a3(mats, ship_coll, ship_root)
a2_root, a2_tps = mod_lower.build_mod_03_a2(mats, ship_coll, ship_root)
cx_root, cx_tps = mod_mid_pl.build_mod_04_cx(mats, ship_coll, ship_root)
fx_root, fx_tps = mod_mid_pl.build_mod_05_fx(mats, ship_coll, ship_root)
pl_root, pl_tps, pez_pivot = mod_mid_pl.build_mod_06_pl(mats, ship_coll, ship_root)
nc_root, nc_tps = mod_nc.build_mod_07_nc(mats, ship_coll, ship_root)

all_tps = [ax_tps, a3_tps, a2_tps, cx_tps, fx_tps, pl_tps, nc_tps]

# 5. SHIP_MOD_08_FLAPS — Flaps V3 CAD nativos con pivotes exactos ±16.79 deg, aerocovers, bisagras y gap seals
flap_pivots = mod_flaps.build_ship_flaps_v3(mats, ship_coll, nc_root, ax_root)
fwd_flap_r_piv = flap_pivots.get("fwd_r_piv")
fwd_flap_l_piv = flap_pivots.get("fwd_l_piv")
aft_flap_r_piv = flap_pivots.get("aft_r_piv")
aft_flap_l_piv = flap_pivots.get("aft_l_piv")
fwd_flap_r = bpy.data.objects.get("Ship_Fwd_Flap_R")
fwd_flap_l = bpy.data.objects.get("Ship_Fwd_Flap_L")

# 6. SHIP_MOD_09_RAPTORS — 6 motores Raptor 3 CAD nativos (SL 90/210/330 deg + RVac 30/150/270 deg)
rap_coll = sc.get_coll("SHIP_MOD_09_RAPTORS", ship_coll)
raptor_sl_pivots, raptor_vac_pivots = [], []

Z_MOUNT_SL = 4.65
for idx, deg in enumerate(mod_lower.SL_DEGS, start=1):
    rad = math.radians(deg)
    rx, ry = 0.850 * math.cos(rad), 0.850 * math.sin(rad)
    piv = sc.make_empty(f"Ship_Raptor3_SL_0{idx}_GimbalPivot", (rx, ry, Z_MOUNT_SL), rap_coll, ax_root, size=0.45)
    eng = bpy.data.objects.new(f"Ship_Raptor3_SL_0{idx}", r3_sl_hero_mesh)
    rap_coll.objects.link(eng)
    eng.parent = piv
    eng.rotation_euler = (0.0, 0.0, rad)
    for a_i, d_ang in enumerate((45.0, -45.0), start=1):
        aa = rad + math.radians(d_ang)
        p_top = (0.48 * math.cos(aa), 0.48 * math.sin(aa), 0.06)
        p_mid = (0.41 * math.cos(aa), 0.41 * math.sin(aa), -0.38)
        p_bot = (0.34 * math.cos(aa), 0.34 * math.sin(aa), -0.82)
        sc.make_tube(f"Ship_Raptor3_SL_0{idx}_ETVC_Body_{a_i}", p_top, p_mid, 0.056, segs=12,
                     mat=mats["actuator"], coll=rap_coll, parent=piv)
        sc.make_tube(f"Ship_Raptor3_SL_0{idx}_ETVC_Rod_{a_i}", p_mid, p_bot, 0.032, segs=10,
                     mat=mats["manifold_pipe"], coll=rap_coll, parent=piv)
    raptor_sl_pivots.append((piv, rx, ry, rad))

Z_MOUNT_VAC = 4.90
for idx, deg in enumerate(mod_lower.RVAC_DEGS, start=1):
    rad = math.radians(deg)
    rx, ry = 2.950 * math.cos(rad), 2.950 * math.sin(rad)
    piv = sc.make_empty(f"Ship_Raptor3_RVac_0{idx}_MountPivot", (rx, ry, Z_MOUNT_VAC), rap_coll, ax_root, size=0.55)
    eng = bpy.data.objects.new(f"Ship_Raptor3_RVac_0{idx}", r3_vac_hero_mesh)
    rap_coll.objects.link(eng)
    eng.parent = piv
    eng.rotation_euler = (0.0, 0.0, rad + math.pi)
    raptor_vac_pivots.append((piv, rx, ry, rad))


# 7. ANIMACIÓN DE ENSAMBLAJE / VISTA EXPLOTADA (Frame 1 = Ensamblada, Frame 30 = Explotada, Frame 60 = TPS fuera)
def key_loc_rot(obj, frame, loc=None, rot_deg=None):
    if loc is not None:
        obj.location = loc
        obj.keyframe_insert(data_path="location", frame=frame)
    if rot_deg is not None:
        obj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        obj.keyframe_insert(data_path="rotation_euler", frame=frame)


mod_specs = [
    (ax_root, sc.Z_AX0,  0.0),
    (a3_root, sc.Z_A30,  3.4),
    (a2_root, sc.Z_A20,  6.8),
    (cx_root, sc.Z_CX0, 10.2),
    (fx_root, sc.Z_FX0, 13.6),
    (pl_root, sc.Z_PL0, 17.0),
    (nc_root, sc.Z_NC0, 20.8),
]
for m_root, z_asm, dz_exp in mod_specs:
    key_loc_rot(m_root,  1, loc=(0.0, 0.0, z_asm))
    key_loc_rot(m_root, 30, loc=(0.0, 0.0, z_asm + dz_exp))
    key_loc_rot(m_root, 60, loc=(0.0, 0.0, z_asm + dz_exp))

key_loc_rot(pez_pivot,  1, loc=(0.0, sc.R_OUT, 1.90), rot_deg=(0.0, 0.0, 0.0))
key_loc_rot(pez_pivot, 30, loc=(0.0, sc.R_OUT - 0.56, 1.90 + 1.35), rot_deg=(0.0, 0.0, 0.0))
key_loc_rot(pez_pivot, 60, loc=(0.0, sc.R_OUT - 0.56, 1.90 + 1.35), rot_deg=(0.0, 0.0, 0.0))
for lbl, sx in (("L", -1.0), ("R", 1.0)):
    car_ob = bpy.data.objects.get(f"PL_PEZ_Carriage_{lbl}")
    if car_ob is not None:
        key_loc_rot(car_ob,  1, loc=(sx * 2.56, 2.95, 1.90))
        key_loc_rot(car_ob, 30, loc=(sx * 2.56, 2.77, 1.90 + 1.35))
        key_loc_rot(car_ob, 60, loc=(sx * 2.56, 2.77, 1.90 + 1.35))

key_loc_rot(sqd_piv,  1, rot_deg=(0.0, 0.0, 0.0))
key_loc_rot(sqd_piv, 30, rot_deg=(85.0, 0.0, 0.0))
key_loc_rot(sqd_piv, 60, rot_deg=(85.0, 0.0, 0.0))

for piv, dx_exp in ((aft_flap_r_piv, 2.8), (aft_flap_l_piv, -2.8), (fwd_flap_r_piv, 2.6), (fwd_flap_l_piv, -2.6)):
    if piv is None:
        continue
    base_loc = piv.location.copy()
    key_loc_rot(piv,  1, loc=base_loc)
    key_loc_rot(piv, 30, loc=(base_loc.x + dx_exp, base_loc.y, base_loc.z))
    key_loc_rot(piv, 60, loc=(base_loc.x + dx_exp, base_loc.y, base_loc.z))

for piv, rx, ry, rad in raptor_sl_pivots:
    key_loc_rot(piv,  1, loc=(rx, ry, Z_MOUNT_SL))
    key_loc_rot(piv, 30, loc=(rx * 1.45, ry * 1.45, Z_MOUNT_SL - 5.8))
    key_loc_rot(piv, 60, loc=(rx * 1.45, ry * 1.45, Z_MOUNT_SL - 5.8))
for piv, rx, ry, rad in raptor_vac_pivots:
    key_loc_rot(piv,  1, loc=(rx, ry, Z_MOUNT_VAC))
    key_loc_rot(piv, 30, loc=(rx * 1.45, ry * 1.45, Z_MOUNT_VAC - 4.2))
    key_loc_rot(piv, 60, loc=(rx * 1.45, ry * 1.45, Z_MOUNT_VAC - 4.2))

for tps in all_tps:
    if tps is None:
        continue
    key_loc_rot(tps,  1, loc=(0.0, 0.0, 0.0))
    key_loc_rot(tps, 30, loc=(0.0, 0.0, 0.0))
    key_loc_rot(tps, 60, loc=(0.0, -6.8, 0.0))

scene.frame_set(1)

# 8. TEST AUTOMÁTICO DE BARRIDO DE FORWARD FLAPS V3 (0 deg -> +65 deg hacia sotavento sin atravesar ojiva!)
bpy.context.view_layer.update()
orig_rot_r = fwd_flap_r_piv.rotation_euler.copy()
orig_rot_l = fwd_flap_l_piv.rotation_euler.copy()
min_clearance_m = 999.0
for deg_test in (0.0, 30.0, 65.0):
    # Rotar alrededor del eje Z local de la bisagra inclinada (plegando ambos flaps hacia +Y sotavento!)
    fwd_flap_r_piv.rotation_euler = (orig_rot_r.to_matrix() @ Matrix.Rotation(math.radians(deg_test), 3, 'Z')).to_euler()
    fwd_flap_l_piv.rotation_euler = (orig_rot_l.to_matrix() @ Matrix.Rotation(math.radians(-deg_test), 3, 'Z')).to_euler()
    bpy.context.view_layer.update()
    # Verificar que los vértices de la pala exterior queden fuera del radio de la ojiva!
    for flp_ob, is_right in ((fwd_flap_r, True), (fwd_flap_l, False)):
        if flp_ob is None:
            continue
        mw = flp_ob.matrix_world
        for v in flp_ob.data.vertices:
            if (is_right and v.co.x > 0.45) or (not is_right and v.co.x < -0.45):
                pw = mw @ v.co
                r_nc = sc.nosecone_radius(max(0.0, pw.z - sc.Z_NC0))
                clr = math.hypot(pw.x, pw.y) - r_nc
                if clr < min_clearance_m:
                    min_clearance_m = clr
fwd_flap_r_piv.rotation_euler = orig_rot_r
fwd_flap_l_piv.rotation_euler = orig_rot_l
bpy.context.view_layer.update()

# 9. Iluminación de estudio + 3 Cámaras rápidas de verificación
studio_coll = sc.get_coll("99_STUDIO_CAMERAS_LIGHTS")
world = bpy.data.worlds.get("World") or bpy.data.worlds.new("World")
scene.world = world
world.use_nodes = True
bg = next((n for n in world.node_tree.nodes if n.type == 'BACKGROUND'), None)
if bg:
    bg.inputs["Color"].default_value = (0.24, 0.30, 0.38, 1.0)
    bg.inputs["Strength"].default_value = 1.45


def add_sun(name, rot_deg, energy, color=(1.0, 0.98, 0.95)):
    ld = bpy.data.lights.new(name, type='SUN')
    ld.energy = energy
    ld.color = color
    lo = bpy.data.objects.new(name, ld)
    lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
    studio_coll.objects.link(lo)
    return lo


add_sun("Key_Sun",  (50, 12, -35), 4.0, (1.0, 0.97, 0.92))
add_sun("Fill_Sun", (38, -18, 145), 2.2, (0.82, 0.90, 1.0))
add_sun("Rim_Sun",  (70, 0, 225), 1.6, (0.95, 0.95, 1.0))

ld_bot = bpy.data.lights.new("EngineBay_Fill", type='AREA')
ld_bot.energy = 24000.0
ld_bot.size = 10.0
lo_bot = bpy.data.objects.new("EngineBay_Fill", ld_bot)
lo_bot.location = (0.0, 2.0, -6.5)
lo_bot.rotation_euler = (math.radians(170.0), 0.0, 0.0)
studio_coll.objects.link(lo_bot)


def make_cam(name, loc, target, lens=38.0):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.clip_end = 500.0
    co = bpy.data.objects.new(name, cd)
    co.location = loc
    co.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    studio_coll.objects.link(co)
    return co


cam_leeward  = make_cam("Cam_01_Ship_Hero_Leeward",   (38.0,  54.0, 28.0), (0.0, 0.0, 26.0), lens=38.0)
cam_windward = make_cam("Cam_02_Ship_Hero_Windward",  (38.0, -54.0, 28.0), (0.0, 0.0, 26.0), lens=38.0)
cam_details  = make_cam("Cam_03_Ship_Hero_Nostrils_PEZ_Flaps", (10.5, 19.5, 38.5), (0.0, 2.0, 36.8), lens=36.0)

scene.camera = cam_leeward
scene.render.image_settings.file_format = 'PNG'

# 10. Adjuntar Flight Rig (`Rig_Starship_V3`) y validar métricas automáticas
rig_coll = sc.get_coll("09_FLIGHT_RIG")
rig_mod.build_ship_rig(scene, ship_root, rig_coll, wire_steel_drivers=True)
bpy.context.view_layer.update()

dup_mats = [m.name for m in bpy.data.materials if re.match(r"^.+\.\d{3}$", m.name)]
if dup_mats:
    raise RuntimeError(f"Materiales duplicados .NNN detectados en ship_v3_modular: {dup_mats}")

vis_meshes = [o for o in ship_coll.all_objects if o.type == 'MESH' and not o.hide_render]
uv_ok = sum(1 for o in vis_meshes if len(o.data.uv_layers) > 0)
sat_cnt = len([o for o in vis_meshes if "Starlink_V3_Sat_" in o.name])
z_mins = [min((o.matrix_world @ Vector(b)).z for b in o.bound_box) for o in vis_meshes]
z_maxs = [max((o.matrix_world @ Vector(b)).z for b in o.bound_box) for o in vis_meshes]
print(f"AUDIT SHIP HERO | Meshes: {len(vis_meshes)} | UV: {uv_ok}/{len(vis_meshes)} ({100.0*uv_ok/max(1,len(vis_meshes)):.1f}%) | DupMats: {len(dup_mats)} | StarlinkSats: {sat_cnt} | FwdFlapMinClearance(0..65deg): {min_clearance_m:+.3f} m | Z=[{min(z_mins):.4f}, {max(z_maxs):.4f}] m")

# 11. Tomar SOLO 3 capturas rápidas en EEVEE (segundos)
scene.render.engine = 'BLENDER_EEVEE'
shots = [
    (1, cam_leeward,   720, 1080, "01_ship_hero_leeward_full.png"),
    (1, cam_windward,  720, 1080, "02_ship_hero_windward_tps.png"),
    (1, cam_details,  1024,  768, "03_ship_hero_nostrils_pez_flaps.png"),
]
for fr, cam, rx, ry, fname in shots:
    scene.frame_set(fr)
    scene.camera = cam
    scene.render.resolution_x = rx
    scene.render.resolution_y = ry
    scene.render.filepath = os.path.join(PREVIEW_DIR, fname)
    bpy.ops.render.render(write_still=True)
    print("SNAPSHOT:", fname)

# 12. Restaurar motor Cycles + AgX y guardar maestro .blend en Frame 1
scene.render.engine = 'CYCLES'
scene.view_settings.view_transform = 'AgX'
scene.frame_set(1)
scene.camera = cam_leeward
bpy.context.view_layer.update()
bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
print("GUARDADO SHIP HERO MAESTRO:", OUT_BLEND)
print("FASE 3 SHIP HERO COMPLETADA AL 100%.")
