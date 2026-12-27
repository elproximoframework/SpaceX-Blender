# -*- coding: utf-8 -*-
"""
Fase 5 — Set 2: Logística y Rollout GSE (`starbase_rollout_gse_video.blend`)
Construye todos los activos de traslado entre Starfactory / MegaBays / Gigabay / Massey's / Pad 2:
  - Ship Transport Stand vertical detallado + Booster Transport Stand vertical sobre SPMTs reales (o módulos SPMT)
  - Rack de transporte de barriles/anillos sueltos
  - Grúa pesada sobre orugas Liebherr LR 11350 con pluma en celosía riggeada (`Rig_Liebherr_LR11350`)
  - Tramo de Highway 4 (asfalto, arcenes, señalización, postes costeros y terreno de marismas)
  - 1 captura rápida de verificación visual.
"""
import importlib.util
import math
import os
import sys
import bpy
import bmesh
from mathutils import Vector, Matrix

SHIP_SCRIPTS_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\scripts\ship_v3_modular"
OUT_BLEND        = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\video_production\starbase_rollout_gse_video.blend"
PREVIEW_DIR      = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\docs\block3\05_auditoria_blenders_existentes\capturas_fase5_sets"
os.makedirs(os.path.dirname(OUT_BLEND), exist_ok=True)
os.makedirs(PREVIEW_DIR, exist_ok=True)

spec = importlib.util.spec_from_file_location("_ship_common", os.path.join(SHIP_SCRIPTS_DIR, "02_ship_common_materials.py"))
sc = importlib.util.module_from_spec(spec)
sys.modules["_ship_common"] = sc
spec.loader.exec_module(sc)


def build_spmt_platform(name: str, loc, n_axles=12, width=2.43, mats=None, coll=None, parent=None):
    """Módulo SPMT Scheuerle detallado con plataforma azul/amarilla, Power Pack Unit (PPU) y ejes de ruedas."""
    root = sc.make_empty(name, loc, coll, parent, size=0.8)
    length = n_axles * 1.40
    # Plataforma principal
    sc.make_box(f"{name}_Deck", (0.0, 0.0, 1.32), (length, width, 0.56), mat=mats["spmt_blue"], coll=coll, parent=root)
    # Power Pack Unit (PPU) en el frente
    sc.make_box(f"{name}_PPU", (length * 0.5 + 1.15, 0.0, 1.75), (2.10, width * 0.88, 1.45), mat=mats["safety_yellow"], coll=coll, parent=root)
    # Ejes dobles con ruedas de caucho (4 ruedas por línea de eje)
    bm_w = bmesh.new()
    for ia in range(n_axles):
        ax = -length * 0.5 + 0.70 + ia * 1.40
        for wy in (-width * 0.42, -width * 0.16, width * 0.16, width * 0.42):
            M = Matrix.Translation((ax, wy, 0.48)) @ Matrix.Rotation(math.radians(90.0), 4, 'X')
            bmesh.ops.create_cone(bm_w, cap_ends=True, cap_tris=False, segments=12,
                                  radius1=0.48, radius2=0.48, depth=0.34, matrix=M)
    bmesh.ops.recalc_face_normals(bm_w, faces=bm_w.faces)
    sc.link_mesh(f"{name}_Wheels_{n_axles}Ax", bm_w, mats["tire_rubber"], coll, root, smooth=True)
    return root


def build_vertical_transport_stand(name: str, loc, is_booster: bool, mats: dict, coll, parent):
    """Transport Stand vertical de Ship o Booster montado sobre 2 SPMTs paralelos de 14 ejes."""
    root = sc.make_empty(name, loc, coll, parent, size=1.4)
    # 2 SPMTs paralelos a cada lado (Y = +-4.2 m)
    build_spmt_platform(f"{name}_SPMT_L", (0.0,  4.2, 0.0), n_axles=14, width=2.5, mats=mats, coll=coll, parent=root)
    build_spmt_platform(f"{name}_SPMT_R", (0.0, -4.2, 0.0), n_axles=14, width=2.5, mats=mats, coll=coll, parent=root)

    # Bastidor base octogonal/cuadrado sobre los SPMTs (Z = 1.60 -> 2.30 m)
    h_stand = 5.40 if is_booster else 4.20
    sc.make_box(f"{name}_LowerFrame_X1", (0.0,  4.2, 1.95), (12.8, 1.15, 0.70), mat=mats["stand_steel"], coll=coll, parent=root)
    sc.make_box(f"{name}_LowerFrame_X2", (0.0, -4.2, 1.95), (12.8, 1.15, 0.70), mat=mats["stand_steel"], coll=coll, parent=root)
    sc.make_box(f"{name}_CrossBeam_F",   ( 4.8, 0.0, 1.95), (1.15, 10.6, 0.70), mat=mats["stand_steel"], coll=coll, parent=root)
    sc.make_box(f"{name}_CrossBeam_R",   (-4.8, 0.0, 1.95), (1.15, 10.6, 0.70), mat=mats["stand_steel"], coll=coll, parent=root)

    # 8 columnas inclinadas + anillo superior de apoyo (Ø 9.0 m) con mordazas de fijación
    for k in range(8):
        ang = math.radians(22.5 + 45.0 * k)
        c, s = math.cos(ang), math.sin(ang)
        sc.make_tube(f"{name}_Leg_{k + 1}", (5.3 * c, 5.3 * s, 2.25), (4.65 * c, 4.65 * s, h_stand),
                     0.26, segs=12, mat=mats["stand_steel"], coll=coll, parent=root)
    sc.make_cyl_ring(f"{name}_TopSupportRing", h_stand, 0.58, r_out=5.15, r_in=4.35, n_seg=64,
                     mat=mats["dark_mech"], coll=coll, parent=root)
    # 20 (Booster) o 6 (Ship) puntos de anclaje en el anillo superior + plataforma de acceso + escalera
    n_clamps = 20 if is_booster else 6
    for k in range(n_clamps):
        ang = 2.0 * math.pi * k / n_clamps
        sc.make_box(f"{name}_Clamp_{k + 1}",
                    center=(4.78 * math.cos(ang), 4.78 * math.sin(ang), h_stand + 0.68),
                    dims=(0.34, 0.28, 0.42), rot_euler=(0, 0, ang),
                    mat=mats["safety_yellow"], coll=coll, parent=root)
    sc.make_cyl_ring(f"{name}_WalkwayDeck", h_stand - 0.15, 0.12, r_out=5.95, r_in=5.15, n_seg=48,
                     mat=mats["manifold_pipe"], coll=coll, parent=root)
    sc.make_tube(f"{name}_AccessStair", (5.8, -3.2, 2.20), (5.6, 1.5, h_stand), 0.14, segs=8,
                 mat=mats["safety_yellow"], coll=coll, parent=root)
    return root


def build_liebherr_lr11350(name: str, loc, mats: dict, coll, parent):
    """Grúa sobre orugas Liebherr LR 11350 (pluma celosía 108 m + contrapeso derrick) con Armature riggeada."""
    root = sc.make_empty(name, loc, coll, parent, size=2.0)

    # 2 orugas masivas (15.5 m de largo) + chasis carbody
    for sy in (-4.8, 4.8):
        sc.make_box(f"{name}_Track_{'L' if sy > 0 else 'R'}", (0.0, sy, 1.25), (15.6, 2.20, 2.40),
                    mat=mats["dark_mech"], coll=coll, parent=root)
    sc.make_box(f"{name}_Carbody", (0.0, 0.0, 2.35), (8.2, 8.6, 1.45), mat=mats["crane_yellow"], coll=coll, parent=root)

    # Superestructura giratoria (turntable)
    slew_piv = sc.make_empty(f"{name}_Slew_Pivot", (0.0, 0.0, 3.10), coll, root, size=1.5)
    sc.make_box(f"{name}_House", (-2.2, 0.0, 2.15), (12.5, 4.6, 3.60), mat=mats["crane_yellow"], coll=coll, parent=slew_piv)
    sc.make_box(f"{name}_Cab", (4.6, 2.45, 2.25), (3.1, 1.65, 2.35), mat=mats["truck_white"], coll=coll, parent=slew_piv)
    sc.make_box(f"{name}_Counterweight_Stack", (-9.4, 0.0, 3.20), (3.8, 7.6, 5.20), mat=mats["dark_mech"], coll=coll, parent=slew_piv)
    # A-frame / mástil derrick trasero
    for sy in (-1.4, 1.4):
        sc.make_tube(f"{name}_DerrickMast_{'L' if sy > 0 else 'R'}", (-1.5, sy, 3.8), (-11.0, sy * 0.5, 34.0),
                     0.32, segs=10, mat=mats["crane_yellow"], coll=coll, parent=slew_piv)

    # Pluma principal en celosía (108 m de longitud, inclinada 76 deg por defecto!)
    boom_piv = sc.make_empty(f"{name}_Boom_Pivot", (3.8, 0.0, 3.40), coll, slew_piv, size=1.4)
    boom_piv.rotation_euler = (0.0, math.radians(-14.0), 0.0)  # 76 deg sobre horizontal (eje +Z hacia arriba)
    L_boom = 108.0
    bw = 1.65
    bm_b = bmesh.new()
    # 4 cordones principales + diagonales de celosía cada 4.5 m
    corners = [(-bw, -bw), (bw, -bw), (bw, bw), (-bw, bw)]
    for cx, cy in corners:
        bmesh.ops.create_cone(bm_b, cap_ends=True, cap_tris=False, segments=8,
                              radius1=0.14, radius2=0.11, depth=L_boom,
                              matrix=Matrix.Translation((cx, cy, L_boom * 0.5)))
    n_bays = 24
    for ib in range(n_bays):
        za = L_boom * (ib / n_bays)
        zb = L_boom * ((ib + 1) / n_bays)
        for j in range(4):
            jn = (j + 1) % 4
            p0 = Vector((corners[j][0],  corners[j][1],  za))
            p1 = Vector((corners[jn][0], corners[jn][1], zb))
            dv = p1 - p0
            q = Vector((0, 0, 1)).rotation_difference(dv.normalized())
            bmesh.ops.create_cone(bm_b, cap_ends=False, cap_tris=False, segments=6,
                                  radius1=0.065, radius2=0.065, depth=dv.length,
                                  matrix=Matrix.Translation((p0 + p1) * 0.5) @ q.to_matrix().to_4x4())
    bmesh.ops.recalc_face_normals(bm_b, faces=bm_b.faces)
    sc.link_mesh(f"{name}_LatticeBoom_108m", bm_b, mats["crane_yellow"], coll, boom_piv, smooth=False)

    # Cabezal de poleas + cables + pasteca de gancho pesado (colgando en Z = 68 m)
    sc.make_box(f"{name}_BoomHead", (0.0, 0.0, L_boom + 1.2), (2.2, 2.8, 2.4), mat=mats["dark_mech"], coll=coll, parent=boom_piv)
    hook_piv = sc.make_empty(f"{name}_Hook_Pivot", (0.0, 0.0, L_boom - 28.0), coll, boom_piv, size=1.0)
    sc.make_box(f"{name}_HookBlock", (0.0, 0.0, 0.0), (1.4, 2.2, 2.4), mat=mats["safety_yellow"], coll=coll, parent=hook_piv)
    for sy in (-0.45, 0.45):
        sc.make_tube(f"{name}_HoistCable_{'L' if sy > 0 else 'R'}", (0.0, sy, L_boom), (0.0, sy, L_boom - 27.0),
                     0.04, segs=8, mat=mats["dark_mech"], coll=coll, parent=boom_piv)

    # Armature de control para animar giro (slew), elevación de pluma (luff) y gancho!
    arm_d = bpy.data.armatures.new("Rig_Liebherr_LR11350_Data")
    arm_o = bpy.data.objects.new("Rig_Liebherr_LR11350", arm_d)
    arm_o.parent = root
    coll.objects.link(arm_o)
    bpy.context.view_layer.objects.active = arm_o
    bpy.ops.object.mode_set(mode='EDIT')
    b_slew = arm_d.edit_bones.new("CTRL_Crane_Slew")
    b_slew.head, b_slew.tail = Vector((0, 0, 3.1)), Vector((0, 0, 12.0))
    b_boom = arm_d.edit_bones.new("CTRL_Crane_Boom_Luff")
    b_boom.head, b_boom.tail = Vector((3.8, 0, 3.4)), Vector((-22.0, 0, 108.0))
    b_boom.parent = b_slew
    bpy.ops.object.mode_set(mode='OBJECT')

    for piv, bname, axes in ((slew_piv, "CTRL_Crane_Slew", (False, False, True)),
                             (boom_piv, "CTRL_Crane_Boom_Luff", (False, True, False))):
        c = piv.constraints.new('COPY_ROTATION')
        c.target, c.subtarget = arm_o, bname
        c.target_space = c.owner_space = 'LOCAL'
        c.mix_mode = 'ADD'
        c.use_x, c.use_y, c.use_z = axes
    return root


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.render.engine = 'CYCLES'
    scene.view_settings.view_transform = 'AgX'

    mats = sc.build_materials()
    mats["spmt_blue"]     = sc.make_mat("GSE_SPMT_Blue",      "#1E4D8C", metallic=0.35, roughness=0.40)
    mats["crane_yellow"]  = sc.make_mat("GSE_Liebherr_Yellow","#E8A910", metallic=0.25, roughness=0.36, coat=0.20)
    mats["safety_yellow"] = sc.make_mat("GSE_Safety_Yellow",  "#E5B21A", metallic=0.15, roughness=0.38)
    mats["stand_steel"]   = sc.make_mat("GSE_Stand_Steel",    "#3A4048", metallic=0.78, roughness=0.44)
    mats["truck_white"]   = sc.make_mat("GSE_Cab_White",      "#DCE0E6", metallic=0.15, roughness=0.32)
    mats["tire_rubber"]   = sc.make_mat("GSE_Tire_Rubber",    "#141618", metallic=0.02, roughness=0.84)
    mats["asphalt"]       = sc.make_mat("ENV_Hwy4_Asphalt",   "#26282B", metallic=0.02, roughness=0.78, bump_str=0.05, bump_scale=25.0)
    mats["sand_marsh"]    = sc.make_mat("ENV_BocaChica_Sand", "#9A8E78", metallic=0.00, roughness=0.90, bump_str=0.08, bump_scale=4.0)

    gse_coll = sc.get_coll("01_ROLLOUT_GSE_ASSETS")
    env_coll = sc.get_coll("02_HIGHWAY4_ENVIRONMENT")

    # 1. Tramo Highway 4 (300 m de carretera + arcenes + líneas amarillas + entorno costero)
    sc.make_box("Hwy4_Terrain_Base", (0.0, 0.0, -0.35), (360.0, 220.0, 0.70), mat=mats["sand_marsh"], coll=env_coll)
    sc.make_box("Hwy4_Road_Asphalt", (0.0, 0.0,  0.02), (340.0,  16.5, 0.08), mat=mats["asphalt"], coll=env_coll)
    for dy in (-0.18, 0.18):
        sc.make_box(f"Hwy4_CenterLine_{'L' if dy > 0 else 'R'}", (0.0, dy, 0.07), (336.0, 0.14, 0.02),
                    mat=mats["safety_yellow"], coll=env_coll)
    for px in range(-140, 141, 28):
        sc.make_tube(f"Hwy4_PowerPole_{px}", (px, -13.5, 0.0), (px, -13.5, 11.5), 0.18, segs=10,
                     mat=mats["dark_mech"], coll=env_coll)

    # 2. Booster Transport Stand vertical sobre SPMTs (en carretera X = -22 m)
    build_vertical_transport_stand("GSE_Booster_Transport_Stand_SPMT", (-22.0, 0.0, 0.08), is_booster=True, mats=mats, coll=gse_coll, parent=None)

    # 3. Ship Transport Stand vertical sobre SPMTs (en carretera X = +8 m)
    build_vertical_transport_stand("GSE_Ship_Transport_Stand_SPMT", (8.0, 0.0, 0.08), is_booster=False, mats=mats, coll=gse_coll, parent=None)

    # 4. Rack SPMT de transporte de barril/anillo suelto (X = +36 m)
    rack = sc.make_empty("GSE_Barrel_Transport_Rack_SPMT", (36.0, 0.0, 0.08), gse_coll, size=1.0)
    build_spmt_platform("GSE_BarrelRack_SPMT", (0.0, 0.0, 0.0), n_axles=8, width=3.0, mats=mats, coll=gse_coll, parent=rack)
    sc.make_box("GSE_BarrelRack_Cradle", (0.0, 0.0, 1.75), (9.8, 9.8, 0.35), mat=mats["stand_steel"], coll=gse_coll, parent=rack)
    sc.make_cyl_ring("GSE_BarrelRack_SampleRing", 1.92, sc.RING_H * 2, mat=mats["steel_a"], coll=gse_coll, parent=rack)

    # 5. Grúa pesada Liebherr LR 11350 junto a la carretera (X = -52 m, Y = +24 m)
    build_liebherr_lr11350("GSE_Liebherr_LR11350", (-52.0, 24.0, 0.0), mats=mats, coll=gse_coll, parent=None)

    # Iluminación + Cámara rápida
    world = bpy.data.worlds.new("World")
    scene.world = world
    world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == 'BACKGROUND')
    bg.inputs["Color"].default_value = (0.35, 0.48, 0.65, 1.0)
    bg.inputs["Strength"].default_value = 1.2

    ld = bpy.data.lights.new("Sun_BocaChica", type='SUN')
    ld.energy = 4.2
    lo = bpy.data.objects.new("Sun_BocaChica", ld)
    lo.rotation_euler = (math.radians(48), math.radians(15), math.radians(-32))
    env_coll.objects.link(lo)

    cam_d = bpy.data.cameras.new("Cam_Rollout_GSE_Overview")
    cam_d.lens = 32.0
    cam_d.clip_end = 1200.0
    cam_o = bpy.data.objects.new("Cam_Rollout_GSE_Overview", cam_d)
    cam_o.location = (64.0, -56.0, 28.0)
    cam_o.rotation_euler = (Vector((-12.0, 4.0, 14.0)) - cam_o.location).to_track_quat('-Z', 'Y').to_euler()
    env_coll.objects.link(cam_o)
    scene.camera = cam_o

    all_m = [o for o in scene.objects if o.type == 'MESH']
    uv_ok = sum(1 for o in all_m if len(o.data.uv_layers) > 0)
    print(f"AUDIT ROLLOUT GSE | Meshes: {len(all_m)} | UV: {uv_ok}/{len(all_m)} ({100.0*uv_ok/max(1,len(all_m)):.1f}%)")

    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.filepath = os.path.join(PREVIEW_DIR, "02_rollout_gse_stands_spmt_crane.png")
    bpy.ops.render.render(write_still=True)

    scene.render.engine = 'CYCLES'
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    print("GUARDADO ROLLOUT GSE:", OUT_BLEND)


if __name__ == "__main__":
    main()
