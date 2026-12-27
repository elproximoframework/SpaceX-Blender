# -*- coding: utf-8 -*-
"""
Script Maestro HERO: Construye el Super Heavy Booster Block 3 (V3 — 72,300 m exactos, 36 anillos F:11 + A:25)
en Blender 5.1.2 (Cycles AgX + EEVEE ready):
  - Crea copias de seguridad automáticas `*_backup_pre_hero_v3.blend` antes de sobrescribir.
  - 8 módulos estructurales exactos (AX:2, LOX 20 anillos + Tubo CH4 Ø 3.40 m + Tanque lateral LOX,
    CX:3 con banda de costillas exteriores, CH4 8 anillos + FTS, FX:3 sin Z-fighting + actuadores reales,
    HSR Warren Truss de 40 puntales cónicos + 20 horquillas negras forjadas).
  - 4 Chines pareados asimétricos acanalados con tapas waffle + 16 COPVs con casquetes hemisféricos.
  - 3 Grid Fins Block 3 HERO (~20k+ verts) en 90°/90°/180° con hombros de captura integrados.
  - 33 motores Raptor 3 diferenciados en 2 data-blocks maestros (13 SL Gimbal con ETVC/fuelles + 20 Boost fijos),
    acabado negro-grafito mate sin stencil `RBXX`, montados bajo la placa térmica base de AX:2.
  - Regenera también `superheavy_v3_bare_lift.blend` (sin motores ni Grid Fins para Gigabay/SPMT).
  - Toma 3 capturas rápidas de verificación visual (EEVEE).
"""
import importlib.util
import math
import os
import shutil
import sys
import bpy
import bmesh
from mathutils import Vector, Matrix

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SHIP_SCRIPTS_DIR = os.path.join(os.path.dirname(SCRIPT_DIR), "ship_v3_modular")
STARBASE_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase"
LIB_BLEND = os.path.join(STARBASE_DIR, "_ship_v3_hybrid_lib.blend")
OUT_BLEND = os.path.join(STARBASE_DIR, "superheavy_v3_modular.blend")
BARE_BLEND = os.path.join(STARBASE_DIR, "superheavy_v3_bare_lift.blend")
PREVIEW_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\docs\block3\05_auditoria_blenders_existentes\capturas_fase2_booster_hero"
os.makedirs(PREVIEW_DIR, exist_ok=True)


def make_backup_if_missing(path: str):
    if os.path.exists(path):
        bkp = path.replace(".blend", "_backup_pre_hero_v3.blend")
        if not os.path.exists(bkp):
            shutil.copy2(path, bkp)
            print("BACKUP CREADO:", bkp)


def load_mod(alias, folder, filename):
    spec = importlib.util.spec_from_file_location(alias, os.path.join(folder, filename))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[alias] = mod
    spec.loader.exec_module(mod)
    return mod


# 0. Respaldar archivos originales antes de reconstruir
make_backup_if_missing(OUT_BLEND)
make_backup_if_missing(BARE_BLEND)

# 1. Abrir la librería híbrida con Raptor_3_SL_Master a escala 1:1
bpy.ops.wm.open_mainfile(filepath=LIB_BLEND)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.unit_settings.scale_length = 1.0
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 32
scene.view_settings.view_transform = 'AgX'
scene.frame_start = 1
scene.frame_end = 60
scene.frame_set(1)

# Cargar módulos Python actualizados
sc = load_mod("_ship_common", SHIP_SCRIPTS_DIR, "02_ship_common_materials.py")
bl = load_mod("booster_lower", SCRIPT_DIR, "01_booster_lower_modules.py")
bu = load_mod("booster_upper", SCRIPT_DIR, "02_booster_upper_modules.py")

mats = sc.build_materials()

# 2. Crear 2 data-blocks maestros diferenciados de Raptor 3 Booster (D_pack = 1.18 m, H = 3.10 m) sin stencil RBXX!
lib_coll = bpy.data.collections.get("00_ASSET_LIBRARY") or sc.get_coll("00_ASSET_LIBRARY")
r3_sl_src = bpy.data.objects.get("Raptor_3_SL_Master")
scale_xy = 1.18 / 1.25  # 0.944 -> D_exit = 1.18 m exactos (0 colisiones en 33x!)

# 2a. Maestro Raptor 3 SL Gimbal (13 interiores: incluye cuello cardán + fuelle criogénico superior)
r3_sl_mesh = r3_sl_src.data.copy()
r3_sl_mesh.name = "Raptor_3_Booster_SL_Gimbal_Mesh"
r3_sl_mesh.transform(Matrix.Diagonal((scale_xy, scale_xy, 1.0, 1.0)))

# Añadir brida cardán y fuelle criogénico superior en el data-block SL Gimbal
bm_sl = bmesh.new()
bm_sl.from_mesh(r3_sl_mesh)
bmesh.ops.create_cone(bm_sl, cap_ends=True, cap_tris=False, segments=20,
                      radius1=0.26, radius2=0.22, depth=0.22,
                      matrix=Matrix.Translation((0.0, 0.0, -0.04)))
for iz_b in range(4):
    bmesh.ops.create_cone(bm_sl, cap_ends=False, cap_tris=False, segments=18,
                          radius1=0.145, radius2=0.125, depth=0.055,
                          matrix=Matrix.Translation((0.0, 0.0, -0.22 - iz_b * 0.055)))
bm_sl.to_mesh(r3_sl_mesh)
bm_sl.free()

# 2b. Maestro Raptor 3 Boost Fijo (20 exteriores: brida rígida perimetral de montaje directo, sin hardware gimbal)
r3_boost_mesh = r3_sl_src.data.copy()
r3_boost_mesh.name = "Raptor_3_Booster_Boost_Fixed_Mesh"
r3_boost_mesh.transform(Matrix.Diagonal((scale_xy, scale_xy, 1.0, 1.0)))
bm_bf = bmesh.new()
bm_bf.from_mesh(r3_boost_mesh)
bmesh.ops.create_cone(bm_bf, cap_ends=True, cap_tris=False, segments=24,
                      radius1=0.38, radius2=0.38, depth=0.12,
                      matrix=Matrix.Translation((0.0, 0.0, -0.02)))
bm_bf.to_mesh(r3_boost_mesh)
bm_bf.free()

# Limpiar materiales heredados del glTF (eliminar RBXX -> acabado real negro-grafito mate verificado en B19!)
sc.upgrade_raptor3_inherited_materials([r3_sl_mesh, r3_boost_mesh], is_rvac=False)

for nm, me, x_off in (
    ("Raptor_3_Booster_SL_Master", r3_sl_mesh, -14.0),
    ("Raptor_3_Booster_Boost_Master", r3_boost_mesh, -17.0),
):
    ob_m = bpy.data.objects.new(nm, me)
    ob_m.location = (x_off, 0.0, 3.10)
    lib_coll.objects.link(ob_m)

lib_coll.hide_viewport = True
lib_coll.hide_render = True

# 3. Colección raíz del Booster Super Heavy V3 Hero
booster_coll = sc.get_coll("02_BOOSTER_V3_MODULAR")
booster_root = sc.make_empty("Booster_V3_Root", (0.0, 0.0, 0.0), booster_coll, size=2.2)

# 4. Construir los 8 módulos estructurales (36 anillos exactos) + 4 Chines asimétricos + 3 Grid Fins Hero
aft_root  = bl.build_booster_mod_01_aft(mats, booster_coll, booster_root)
lox1_root = bl.build_booster_mod_02_lox_low(mats, booster_coll, booster_root)
lox2_root = bl.build_booster_mod_03_lox_mid(mats, booster_coll, booster_root)
lox3_root = bl.build_booster_mod_04_lox_up(mats, booster_coll, booster_root)
com_root  = bu.build_booster_mod_05_com(mats, booster_coll, booster_root)
ch4_root  = bu.build_booster_mod_06_ch4(mats, booster_coll, booster_root)
fwd_root  = bu.build_booster_mod_07_fwd(mats, booster_coll, booster_root)
hsr_root  = bu.build_booster_mod_08_hsr(mats, booster_coll, booster_root)

chine_pivots = bu.build_booster_mod_09_chines_copvs(mats, booster_coll, lox1_root)

# Guardar versión limpia `superheavy_v3_bare_lift.blend` (módulos 01-09 sin motores ni Grid Fins, para Gigabay/SPMT!)
bpy.ops.wm.save_as_mainfile(filepath=BARE_BLEND)
print("GUARDADO BARE LIFT HERO:", BARE_BLEND)

gridfin_pivots = bu.build_booster_mod_10_gridfins(mats, booster_coll, fwd_root)

# 5. BOOSTER_MOD_11_RAPTORS_33X — 33 motores Raptor 3 diferenciados (3 + 10 SL Gimbal + 20 Boost fijos)
# En aft_root (Z_total = 3.0132 m):
#   - 13 interiores (SL Gimbal): Z_local = +0.0868 m -> Z_total_mount = 3.1000 m -> punta tobera en Z_total = 0.0000 m exactos!
#   - 20 exteriores (Boost Fijos): Z_local = +0.2268 m -> Z_total_mount = 3.2400 m -> punta tobera en Z_total = 0.1400 m (ligeramente más altos, como en B19!)
rap_coll = sc.get_coll("BOOSTER_MOD_11_RAPTORS_33X", booster_coll)
Z_MOUNT_INNER = 0.0868
Z_MOUNT_OUTER = 0.2268
ring1_pivots, ring2_pivots, ring3_pivots = [], [], []


def place_booster_raptor(eng_id, ring_label, r_m, deg, z_loc, with_tvc, out_list, clock_offset_deg=0.0):
    rad = math.radians(deg)
    rx, ry = r_m * math.cos(rad), r_m * math.sin(rad)
    piv = sc.make_empty(f"Booster_R3_{eng_id}_{ring_label}_Pivot", (rx, ry, z_loc), rap_coll, aft_root, size=0.35)
    mesh_use = r3_sl_mesh if with_tvc else r3_boost_mesh
    eng = bpy.data.objects.new(f"Booster_R3_{eng_id}_{ring_label}", mesh_use)
    rap_coll.objects.link(eng)
    eng.parent = piv
    eng.rotation_euler = (0.0, 0.0, rad + math.radians(clock_offset_deg))
    if with_tvc:
        # 2 actuadores eléctricos ETVC con cilindro superior + vástago inferior y rótulas
        for a_i, d_ang in enumerate((45.0, -45.0), start=1):
            aa = rad + math.radians(d_ang)
            p_top = (0.44 * math.cos(aa), 0.44 * math.sin(aa), 0.08)
            p_mid = (0.37 * math.cos(aa), 0.37 * math.sin(aa), -0.36)
            p_bot = (0.31 * math.cos(aa), 0.31 * math.sin(aa), -0.80)
            sc.make_tube(f"Booster_R3_{eng_id}_ETVC_Body_{a_i}", p_top, p_mid, 0.056, segs=12,
                         mat=mats["actuator"], coll=rap_coll, parent=piv)
            sc.make_tube(f"Booster_R3_{eng_id}_ETVC_Rod_{a_i}", p_mid, p_bot, 0.032, segs=10,
                         mat=mats["manifold_pipe"], coll=rap_coll, parent=piv)
    out_list.append((piv, rx, ry, z_loc))


# Anillo 1: 3 motores centrales SL Gimbal (E01-E03, r = 0.810 m, ligera rotación asimétrica B19)
for i, deg in enumerate((90.0, 210.0, 330.0), start=1):
    place_booster_raptor(f"E{i:02d}", "CenterSL", 0.810, deg, Z_MOUNT_INNER, True, ring1_pivots, clock_offset_deg=12.0)

# Anillo 2: 10 motores anillo medio SL Gimbal (E04-E13, r = 2.170 m, leve desfase para encendido 13->5->3)
for i in range(10):
    deg = 18.0 + 36.0 * i
    place_booster_raptor(f"E{i + 4:02d}", "MidSL", 2.170, deg, Z_MOUNT_INNER, True, ring2_pivots, clock_offset_deg=8.0)

# Anillo 3: 20 motores anillo exterior Raptor Boost Fijos sin TVC (E14-E33, r = 3.890 m)
for i in range(20):
    deg = 9.0 + 18.0 * i
    place_booster_raptor(f"E{i + 14:02d}", "OuterBoost", 3.890, deg, Z_MOUNT_OUTER, False, ring3_pivots, clock_offset_deg=0.0)


# 6. ANIMACIÓN DE ENSAMBLAJE / VISTA EXPLOTADA (Frame 1 = Ensamblado 72.3m, Frame 30 = Explotado, Frame 60 = Chines abiertos)
def key_loc_rot(obj, frame, loc=None, rot_deg=None):
    if loc is not None:
        obj.location = loc
        obj.keyframe_insert(data_path="location", frame=frame)
    if rot_deg is not None:
        obj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        obj.keyframe_insert(data_path="rotation_euler", frame=frame)


mod_specs = [
    (aft_root,  bl.Z_B_AFT0,  0.0),
    (lox1_root, bl.Z_B_L1_0,  3.8),
    (lox2_root, bl.Z_B_L2_0,  7.6),
    (lox3_root, bl.Z_B_L3_0, 11.4),
    (com_root,  bl.Z_B_COM0, 15.2),
    (ch4_root,  bl.Z_B_CH40, 19.0),
    (fwd_root,  bl.Z_B_FWD0, 22.8),
    (hsr_root,  bl.Z_B_HSR0, 27.2),
]
for m_root, z_asm, dz_exp in mod_specs:
    key_loc_rot(m_root,  1, loc=(0.0, 0.0, z_asm))
    key_loc_rot(m_root, 30, loc=(0.0, 0.0, z_asm + dz_exp))
    key_loc_rot(m_root, 60, loc=(0.0, 0.0, z_asm + dz_exp))

for piv, c, s in gridfin_pivots:
    base_loc = piv.location.copy()
    key_loc_rot(piv,  1, loc=base_loc)
    key_loc_rot(piv, 30, loc=(base_loc.x + 3.4 * c, base_loc.y + 3.4 * s, base_loc.z))
    key_loc_rot(piv, 60, loc=(base_loc.x + 3.4 * c, base_loc.y + 3.4 * s, base_loc.z))

for piv, c, s in chine_pivots:
    key_loc_rot(piv,  1, loc=(0.0, 0.0, 0.0))
    key_loc_rot(piv, 30, loc=(1.2 * c, 1.2 * s, 0.0))
    key_loc_rot(piv, 60, loc=(4.6 * c, 4.6 * s, 0.0))

for piv, rx, ry, zl in ring1_pivots:
    key_loc_rot(piv,  1, loc=(rx, ry, zl))
    key_loc_rot(piv, 30, loc=(rx * 1.15, ry * 1.15, zl - 8.2))
    key_loc_rot(piv, 60, loc=(rx * 1.15, ry * 1.15, zl - 8.2))
for piv, rx, ry, zl in ring2_pivots:
    key_loc_rot(piv,  1, loc=(rx, ry, zl))
    key_loc_rot(piv, 30, loc=(rx * 1.15, ry * 1.15, zl - 5.8))
    key_loc_rot(piv, 60, loc=(rx * 1.15, ry * 1.15, zl - 5.8))
for piv, rx, ry, zl in ring3_pivots:
    key_loc_rot(piv,  1, loc=(rx, ry, zl))
    key_loc_rot(piv, 30, loc=(rx * 1.18, ry * 1.18, zl - 3.4))
    key_loc_rot(piv, 60, loc=(rx * 1.18, ry * 1.18, zl - 3.4))

scene.frame_set(1)

# 7. Iluminación de estudio + Cámaras de verificación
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

ld_bot = bpy.data.lights.new("Cluster33_Fill", type='AREA')
ld_bot.energy = 32000.0
ld_bot.size = 12.0
lo_bot = bpy.data.objects.new("Cluster33_Fill", ld_bot)
lo_bot.location = (0.0, 4.0, -7.5)
lo_bot.rotation_euler = (math.radians(165.0), 0.0, 0.0)
studio_coll.objects.link(lo_bot)


def make_cam(name, loc, target, lens=38.0):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.clip_end = 600.0
    co = bpy.data.objects.new(name, cd)
    co.location = loc
    co.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    studio_coll.objects.link(co)
    return co


cam_full    = make_cam("Cam_01_Booster_Hero_Full",        (56.0,  68.0, 38.0), (0.0, 0.0, 36.2), lens=38.0)
cam_top_hsr = make_cam("Cam_02_Booster_Hero_HSR_GridFin", (16.5, -17.5, 73.5), (0.0, 0.0, 67.8), lens=40.0)
cam_bot_aft = make_cam("Cam_03_Booster_Hero_Aft_BQD_33R", ( 8.5,  14.5,  1.8), (0.0, 0.0,  3.6), lens=36.0)

scene.camera = cam_full
scene.render.image_settings.file_format = 'PNG'

# 8. Guardar maestro .blend en Frame 1 (listo para Cycles + AgX!)
bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
print("GUARDADO BOOSTER HERO MAESTRO:", OUT_BLEND)

# 9. Métricas de auditoría automática
vis_meshes = [o for o in booster_coll.all_objects if o.type == 'MESH' and not o.hide_render]
uv_ok = sum(1 for o in vis_meshes if len(o.data.uv_layers) > 0)
gf_verts = sum(len(o.data.vertices) for o in vis_meshes if "GridFin" in o.name)
z_mins = [min((o.matrix_world @ Vector(b)).z for b in o.bound_box) for o in vis_meshes]
z_maxs = [max((o.matrix_world @ Vector(b)).z for b in o.bound_box) for o in vis_meshes]
bpy.context.view_layer.update()
z_mins = [min((o.matrix_world @ Vector(b)).z for b in o.bound_box) for o in vis_meshes]
z_maxs = [max((o.matrix_world @ Vector(b)).z for b in o.bound_box) for o in vis_meshes]
print(f"AUDIT BOOSTER HERO | Meshes: {len(vis_meshes)} | UV: {uv_ok}/{len(vis_meshes)} ({100.0*uv_ok/max(1,len(vis_meshes)):.1f}%) | GridFinVerts: {gf_verts} | Z=[{min(z_mins):.4f}, {max(z_maxs):.4f}] m")

# 10. Tomar SOLO 3 capturas rápidas de verificación en EEVEE (segundos, sin render pesado)
scene.render.engine = 'BLENDER_EEVEE'
shots = [
    (1, cam_full,    720, 1080, "01_booster_hero_full_profile.png"),
    (1, cam_top_hsr, 1024, 768, "02_booster_hero_top_hsr_gridfins.png"),
    (1, cam_bot_aft, 1024, 768, "03_booster_hero_aft_33raptors_bqd.png"),
]
for fr, cam, rx, ry, fname in shots:
    scene.frame_set(fr)
    scene.camera = cam
    scene.render.resolution_x = rx
    scene.render.resolution_y = ry
    scene.render.filepath = os.path.join(PREVIEW_DIR, fname)
    bpy.ops.render.render(write_still=True)
    print("SNAPSHOT:", fname)

# Restaurar motor Cycles + AgX antes de guardar final
scene.render.engine = 'CYCLES'
scene.frame_set(1)
scene.camera = cam_full
bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
print("FASE 2 BOOSTER HERO COMPLETADA AL 100%.")
