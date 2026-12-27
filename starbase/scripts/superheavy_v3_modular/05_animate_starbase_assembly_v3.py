# -*- coding: utf-8 -*-
"""
Animación Cinematográfica de Montaje Real Cronológico (estilo SpaceX Starbase)
de Starship & Super Heavy Block 3 (V3 — 124,405 m, 39 motores Raptor 3).

Duración: 36,0 s @ 30 fps (1.080 frames), 1920×1080 EEVEE.
  - Acto 1 (F1–F480):   Apilado real del Super Heavy V3 en X=0 (AFT → LOX → Common → Tank Mate CH4
                         → Forward → HSR Warren Truss → 4 Chines sobre 16 COPVs → 3 Grid Fins → 33 Raptor 3 en 3 coronas).
  - Acto 2 (F480–F820): Apilado real Top-Down de la Ship V3 en X=+24 m (NC+PL:3 sobre FX:4, izados sucesivos
                         sobre CX:3, A2:3, A3:4 y AX:4 → 4 Flaps → cierre secuencial de 7 TPS → 6 Raptor 3).
  - Acto 3 (F820–F1080): Izado de la Ship V3 completa, traslado sobre el Booster, acoplamiento exacto en Z=72,300 m
                         y órbita heroica final del Full Stack de 124,4 m.

Modos de ejecución (pasados tras '--'):
  --preview-only   : Guarda el .blend animado y renderiza 8 fotogramas clave de auditoría (~6 s).
  --render-frames  : Renderiza los 1.080 frames PNG a 1920×1080 listos para codificar a MP4 con ffmpeg.
"""
import math
import os
import sys
import bpy
from mathutils import Vector

FULLSTACK_BLEND = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\starship_full_stack_v3_modular.blend"
OUT_ANIM_BLEND  = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\starship_v3_animacion_montaje_real.blend"
ANIM_DIR        = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\data\dossiers\full_stack_v3_modular\animacion_montaje_real"
PREVIEW_DIR     = os.path.join(ANIM_DIR, "previews_keyframes")
FRAMES_DIR      = os.path.join(ANIM_DIR, "frames_1080p")
os.makedirs(PREVIEW_DIR, exist_ok=True)
os.makedirs(FRAMES_DIR, exist_ok=True)

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ["--preview-only"]
DO_PREVIEW = "--preview-only" in argv
DO_RENDER  = "--render-frames" in argv

# 1. Abrir el Full Stack V3 maestro
bpy.ops.wm.open_mainfile(filepath=FULLSTACK_BLEND)
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE'
scene.render.fps = 30
scene.frame_start = 1
scene.frame_end = 1080
scene.frame_set(1)

# Limpiar animaciones previas de TODOS los objetos (manteniendo exactamente sus transformaciones de Frame 1)
for obj in bpy.data.objects:
    obj.animation_data_clear()

# Garantizar que 00_ASSET_LIBRARY sigue oculta
for c in bpy.data.collections:
    if c.name.startswith("00_ASSET_LIBRARY"):
        c.hide_viewport = True
        c.hide_render = True

# ------------------------------------------------------------------ HELPERS DE ANIMACION
def set_vis_subtree(root_obj, frame_show):
    """Oculta root_obj y sus descendientes antes de frame_show y los muestra desde frame_show."""
    objs = []
    def collect(o):
        objs.append(o)
        for ch in o.children:
            # No pisar visibilidad de sub-pivotes que tienen su propio calendario (Chines, GridFins, Flaps, TPS, Raptors)
            if ch.name.endswith(("_Pivot", "_GimbalPivot", "_MountPivot", "_TPS_Shield")):
                continue
            collect(ch)
    collect(root_obj)
    for o in objs:
        if frame_show <= 1:
            o.hide_viewport = False
            o.hide_render = False
            o.keyframe_insert("hide_viewport", frame=1)
            o.keyframe_insert("hide_render", frame=1)
        else:
            o.hide_viewport = True
            o.hide_render = True
            o.keyframe_insert("hide_viewport", frame=1)
            o.keyframe_insert("hide_render", frame=1)
            o.keyframe_insert("hide_viewport", frame=frame_show - 1)
            o.keyframe_insert("hide_render", frame=frame_show - 1)
            o.hide_viewport = False
            o.hide_render = False
            o.keyframe_insert("hide_viewport", frame=frame_show)
            o.keyframe_insert("hide_render", frame=frame_show)

def set_vis_exact_subtree(root_obj, frame_show):
    """Oculta TODOS los descendientes de root_obj (incluidos hijos directos) antes de frame_show."""
    objs = []
    def collect(o):
        objs.append(o)
        for ch in o.children:
            collect(ch)
    collect(root_obj)
    for o in objs:
        if frame_show <= 1:
            o.hide_viewport = False
            o.hide_render = False
            o.keyframe_insert("hide_viewport", frame=1)
            o.keyframe_insert("hide_render", frame=1)
        else:
            o.hide_viewport = True
            o.hide_render = True
            o.keyframe_insert("hide_viewport", frame=1)
            o.keyframe_insert("hide_render", frame=1)
            o.keyframe_insert("hide_viewport", frame=frame_show - 1)
            o.keyframe_insert("hide_render", frame=frame_show - 1)
            o.hide_viewport = False
            o.hide_render = False
            o.keyframe_insert("hide_viewport", frame=frame_show)
            o.keyframe_insert("hide_render", frame=frame_show)

def key_loc(obj, frame, loc):
    obj.location = loc
    obj.keyframe_insert("location", frame=frame)

def key_rot(obj, frame, rot_deg):
    obj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
    obj.keyframe_insert("rotation_euler", frame=frame)

def slide_in(obj, f_start, f_end, start_loc, end_loc, exact_vis=False):
    if exact_vis:
        set_vis_exact_subtree(obj, f_start)
    else:
        set_vis_subtree(obj, f_start)
    key_loc(obj, f_start, start_loc)
    key_loc(obj, f_end, end_loc)

# ------------------------------------------------------------------ ACTO 1: SUPER HEAVY V3 (F1 - F480, X = 0)
b_aft  = bpy.data.objects["BOOSTER_MOD_01_AFT_Root"]
b_lox1 = bpy.data.objects["BOOSTER_MOD_02_LOX_LOW_Root"]
b_lox2 = bpy.data.objects["BOOSTER_MOD_03_LOX_MID_Root"]
b_lox3 = bpy.data.objects["BOOSTER_MOD_04_LOX_UP_Root"]
b_com  = bpy.data.objects["BOOSTER_MOD_05_COM_Root"]
b_ch4  = bpy.data.objects["BOOSTER_MOD_06_CH4_Root"]
b_fwd  = bpy.data.objects["BOOSTER_MOD_07_FWD_Root"]
b_hsr  = bpy.data.objects["BOOSTER_MOD_08_HSR_Root"]

# F1: AFT presente sobre la linea de montaje en Z = 2.100
set_vis_subtree(b_aft, 1)
key_loc(b_aft, 1, (0.0, 0.0, 2.100))

# Apilado vertical secuencial del Booster V3
slide_in(b_lox1,  16,  54, (0.0, 0.0, 17.500), (0.0, 0.0,  6.300))
slide_in(b_lox2,  52,  88, (0.0, 0.0, 29.000), (0.0, 0.0, 17.280))
slide_in(b_lox3,  86, 122, (0.0, 0.0, 41.000), (0.0, 0.0, 28.260))
slide_in(b_com,  120, 156, (0.0, 0.0, 53.000), (0.0, 0.0, 41.400))
slide_in(b_ch4,  154, 196, (0.0, 0.0, 61.000), (0.0, 0.0, 46.890))  # Tank Mate!
slide_in(b_fwd,  192, 226, (0.0, 0.0, 76.000), (0.0, 0.0, 63.360))
slide_in(b_hsr,  222, 256, (0.0, 0.0, 82.000), (0.0, 0.0, 68.850))  # Celosia Warren Truss!

# Los 4 bancos COPV (hijos de lox1) aparecen junto con lox1 y quedan visibles antes del cierre de Chines!
# Ahora animamos los 4 Chines deslizandose radialmente hacia adentro cubriendo las 16 COPVs (F260 - F302)
for idx, deg in enumerate((45.0, 135.0, 225.0, 315.0), start=1):
    ch = bpy.data.objects.get(f"Booster_Chine_0{idx}_Pivot")
    if ch:
        rad = math.radians(deg)
        c, s = math.cos(rad), math.sin(rad)
        slide_in(ch, 260 + (idx - 1) * 4, 292 + (idx - 1) * 4,
                 (6.5 * c, 6.5 * s, 0.0), (0.0, 0.0, 0.0), exact_vis=True)

# 3 Grid Fins Block 3 (0, 180, 270 deg) encajando radialmente en sus actuadores internos (F298 - F336)
for idx, deg in enumerate((0.0, 180.0, 270.0), start=1):
    gf = bpy.data.objects.get(f"Booster_GridFin_V3_0{idx}_Pivot")
    if gf:
        rad = math.radians(deg)
        c, s = math.cos(rad), math.sin(rad)
        base_loc = gf.location.copy()
        slide_in(gf, 298 + (idx - 1) * 6, 326 + (idx - 1) * 6,
                 (base_loc.x + 6.0 * c, base_loc.y + 6.0 * s, base_loc.z),
                 base_loc, exact_vis=True)

# 33 Motores Raptor 3 subiendo en 3 coronas (F338 - F478)
# Anillo 1: E01..E03 (F340 - F376)
for i in range(1, 4):
    piv = bpy.data.objects.get(f"Booster_R3_E{i:02d}_CenterSL_Pivot")
    if piv:
        bl = piv.location.copy()
        f0 = 340 + (i - 1) * 6
        slide_in(piv, f0, f0 + 24, (bl.x, bl.y, bl.z - 10.5), bl, exact_vis=True)

# Anillo 2: E04..E13 (F374 - F420, oleada circular)
for i in range(4, 14):
    piv = bpy.data.objects.get(f"Booster_R3_E{i:02d}_MidSL_Pivot")
    if piv:
        bl = piv.location.copy()
        f0 = 374 + (i - 4) * 3
        slide_in(piv, f0, f0 + 20, (bl.x, bl.y, bl.z - 10.5), bl, exact_vis=True)

# Anillo 3: E14..E33 (F416 - F476, oleada circular de los 20 Boost exteriores!)
for i in range(14, 34):
    piv = bpy.data.objects.get(f"Booster_R3_E{i:02d}_OuterBoost_Pivot")
    if piv:
        bl = piv.location.copy()
        f0 = 416 + (i - 14) * 2
        slide_in(piv, f0, f0 + 20, (bl.x, bl.y, bl.z - 10.5), bl, exact_vis=True)

# ------------------------------------------------------------------ ACTO 2: SHIP V3 TOP-DOWN REAL EN X = +24 m (F480 - F820)
ship_root = bpy.data.objects["Ship_V3_Root"]
s_ax = bpy.data.objects["SHIP_MOD_01_AX_Root"]
s_a3 = bpy.data.objects["SHIP_MOD_02_A3_Root"]
s_a2 = bpy.data.objects["SHIP_MOD_03_A2_Root"]
s_cx = bpy.data.objects["SHIP_MOD_04_CX_Root"]
s_fx = bpy.data.objects["SHIP_MOD_05_FX_Root"]
s_pl = bpy.data.objects["SHIP_MOD_06_PL_Root"]
s_nc = bpy.data.objects["SHIP_MOD_07_NC_Root"]
pez_piv = bpy.data.objects["PL_PEZ_Door_Pivot"]

# Alturas exactas de cada modulo Ship
H_AX = 7.3152
H_A3 = 7.3152
H_A2 = 5.4864
H_CX = 5.4864
H_FX = 7.3152
H_PL = 5.4864

# Posicion inicial de Ship_V3_Root en Megabay 2 contigua (X = +24.0 m, Z = 0.0 m) hasta F824
key_loc(ship_root, 1,   (24.0, 0.0, 0.0))
key_loc(ship_root, 824, (24.0, 0.0, 0.0))

# PASO 2.1 (F480 - F512): FX:4 en Z=0, bloque pre-ensamblado NC+PL:3 desciende sobre FX:4!
set_vis_subtree(s_fx, 480)
key_loc(s_fx, 480, (0.0, 0.0, 0.0))
key_loc(s_fx, 512, (0.0, 0.0, 0.0))

set_vis_subtree(s_pl, 482)
set_vis_subtree(s_nc, 482)
key_loc(s_pl, 482, (0.0, 0.0, H_FX + 6.5))
key_loc(s_pl, 510, (0.0, 0.0, H_FX))
key_loc(s_nc, 482, (0.0, 0.0, H_FX + H_PL + 6.5))
key_loc(s_nc, 510, (0.0, 0.0, H_FX + H_PL))

# Puerta PEZ empieza abierta 62 deg para lucir los 16 Starlink V3 y se cierra suavemente en F506-F524
key_rot(pez_piv, 482, (62.0, 0.0, 0.0))
key_rot(pez_piv, 506, (62.0, 0.0, 0.0))
key_rot(pez_piv, 524, ( 0.0, 0.0, 0.0))

# Helper para ejecutar cada paso de izado Top-Down (el bloque superior sube, entra el barril nuevo en Z=0, baja el bloque!)
def top_down_step(upper_mods_with_rel_z, new_mod, new_h, f_lift0, f_lift1, f_drop1):
    # upper_mods_with_rel_z: lista de (obj, z_rel_sobre_new_mod)
    # 1. Mantener en posicion previa hasta f_lift0, luego izar hasta new_h + 3.8 m en f_lift1
    for ob, z_rel in upper_mods_with_rel_z:
        z_prev = ob.location.z
        key_loc(ob, f_lift0, (0.0, 0.0, z_prev))
        key_loc(ob, f_lift1, (0.0, 0.0, z_rel + new_h + 3.8))
        key_loc(ob, f_drop1, (0.0, 0.0, z_rel + new_h))
    # 2. Nuevo barril entra deslizando lateralmente desde X=+13 m a X=0 m en Z=0 durante el izado!
    slide_in(new_mod, f_lift0 + 3, f_lift1 + 2, (13.0, 0.0, 0.0), (0.0, 0.0, 0.0))
    key_loc(new_mod, f_drop1, (0.0, 0.0, 0.0))

# PASO 2.2 (F514 - F544): Izado sobre CX:3 (Common Dome!)
top_down_step([(s_fx, 0.0), (s_pl, H_FX), (s_nc, H_FX + H_PL)], s_cx, H_CX, 514, 528, 544)

# PASO 2.3 (F546 - F576): Izado sobre A2:3 (Tanque LOX sup + Downcomer!)
top_down_step([(s_cx, 0.0), (s_fx, H_CX), (s_pl, H_CX + H_FX), (s_nc, H_CX + H_FX + H_PL)],
              s_a2, H_A2, 546, 560, 576)

# PASO 2.4 (F578 - F608): Izado sobre A3:4 (Tanque LOX inf + H-doublers!)
top_down_step([(s_a2, 0.0), (s_cx, H_A2), (s_fx, H_A2 + H_CX),
               (s_pl, H_A2 + H_CX + H_FX), (s_nc, H_A2 + H_CX + H_FX + H_PL)],
              s_a3, H_A3, 578, 592, 608)

# PASO 2.5 (F610 - F642): Izado final sobre AX:4 (Aft Skirt + Aft Dome + Thrust Puck + SQD -> cota exacta 52.105 m!)
top_down_step([(s_a3, 0.0), (s_a2, H_A3), (s_cx, H_A3 + H_A2), (s_fx, H_A3 + H_A2 + H_CX),
               (s_pl, H_A3 + H_A2 + H_CX + H_FX), (s_nc, H_A3 + H_A2 + H_CX + H_FX + H_PL)],
              s_ax, H_AX, 610, 624, 642)

# PASO 2.6 (F644 - F684): Montaje de los 4 Flaps aerodinamicos (2 Aft + 2 Forward V3 leeward)
for name, dx in (("Ship_Aft_Flap_R_Pivot", 6.0), ("Ship_Aft_Flap_L_Pivot", -6.0),
                 ("Ship_Fwd_Flap_R_Pivot", 5.5), ("Ship_Fwd_Flap_L_Pivot", -5.5)):
    piv = bpy.data.objects.get(name)
    if piv:
        bl = piv.location.copy()
        f0 = 646 if "Aft" in name else 658
        slide_in(piv, f0, f0 + 24, (bl.x + dx, bl.y, bl.z), bl, exact_vis=True)

# PASO 2.7 (F684 - F742): Cierre secuencial de los 7 escudos termicos hexagonales TPS de abajo a arriba!
tps_names = ["AX_TPS_Shield", "A3_TPS_Shield", "A2_TPS_Shield", "CX_TPS_Shield",
             "FX_TPS_Shield", "PL_TPS_Shield", "NC_TPS_Shield"]
for idx, tname in enumerate(tps_names):
    tps = bpy.data.objects.get(tname)
    if tps:
        f0 = 684 + idx * 6
        slide_in(tps, f0, f0 + 22, (0.0, -7.5, 0.0), (0.0, 0.0, 0.0), exact_vis=True)

# PASO 2.8 (F744 - F820): Instalacion de los 6 Raptor 3 de la Ship (3 SL -> 3 RVac)
for idx in range(1, 4):
    piv = bpy.data.objects.get(f"Ship_Raptor3_SL_0{idx}_GimbalPivot")
    if piv:
        bl = piv.location.copy()
        f0 = 746 + (idx - 1) * 7
        slide_in(piv, f0, f0 + 22, (bl.x, bl.y, bl.z - 8.5), bl, exact_vis=True)
for idx in range(1, 4):
    piv = bpy.data.objects.get(f"Ship_Raptor3_RVac_0{idx}_MountPivot")
    if piv:
        bl = piv.location.copy()
        f0 = 776 + (idx - 1) * 7
        slide_in(piv, f0, f0 + 22, (bl.x, bl.y, bl.z - 8.5), bl, exact_vis=True)

# ------------------------------------------------------------------ ACTO 3: FULL STACK MATE (124,4 m) + ORBITA FINAL (F824 - F1080)
key_loc(ship_root, 882, (24.0, 0.0, 81.0))     # Izado vertical limpio superando los 72.3 m del Booster
key_loc(ship_root, 922, ( 0.0, 0.0, 81.0))     # Traslado horizontal sobre la celosia Warren Truss
key_loc(ship_root, 956, ( 0.0, 0.0, 72.300))   # Descenso final y acoplamiento exacto Full Stack (124.405 m)!
key_loc(ship_root, 1080,( 0.0, 0.0, 72.300))

# ------------------------------------------------------------------ CAMARA CINEMATOGRAFICA CON TRACK-TO SUAVE
studio_coll = bpy.data.collections.get("99_STUDIO_CAMERAS_LIGHTS") or scene.collection
cam_target = bpy.data.objects.new("Anim_Cam_Target", None)
cam_target.empty_display_type = 'SPHERE'
cam_target.empty_display_size = 1.5
studio_coll.objects.link(cam_target)

cd = bpy.data.cameras.new("Cam_Anim_Master")
cd.lens = 36.0
cd.clip_end = 1000.0
cam = bpy.data.objects.new("Cam_Anim_Master", cd)
studio_coll.objects.link(cam)

trk = cam.constraints.new('TRACK_TO')
trk.target = cam_target
trk.track_axis = 'TRACK_NEGATIVE_Z'
trk.up_axis = 'UP_Y'
scene.camera = cam

# Coreografia de camara y objetivo a lo largo de los 1.080 frames (todo sin saltos bruscos)
cam_keys = [
    # Frame, Cam Location,            Target Location
    (   1, ( 26.0, -32.0,  14.0), ( 0.0,  0.0,  6.0)),   # F1: AFT + entrada LOX_LOW
    (  85, ( 42.0, -48.0,  28.0), ( 0.0,  0.0, 18.0)),   # Apilado LOX_MID/UP
    ( 155, ( 46.0, -52.0,  52.0), ( 0.0,  0.0, 44.0)),   # Common Dome + Tank Mate CH4
    ( 235, ( 32.0, -36.0,  76.0), ( 0.0,  0.0, 68.0)),   # Forward + HSR Warren Truss
    ( 272, ( 26.0, -30.0,  19.0), ( 0.0,  0.0, 15.0)),   # Cierre 4 Chines sobre 16 COPVs
    ( 312, ( 26.0, -28.0,  72.0), ( 0.0,  0.0, 66.5)),   # Encaje 3 Grid Fins Block 3
    ( 352, ( 14.0, -16.0,  -7.5), ( 0.0,  0.0,  0.5)),   # Contrapicado dramatico 33 Raptor 3 (3 -> 10 -> 20)
    ( 445, ( 17.5,  14.0,  -6.5), ( 0.0,  0.0,  0.5)),   # Barrido orbital bajo los 33 motores
    ( 482, ( 48.0,  34.0,  20.0), (24.0,  0.0, 14.0)),   # Transicion a Ship V3 (Megabay 2 en X=+24)
    ( 555, ( 56.0,  40.0,  24.0), (24.0,  0.0, 18.0)),   # Top-Down CX:3 / A2:3
    ( 635, ( 76.0,  64.0,  32.0), (24.0,  0.0, 26.0)),   # Cierre AX:4 (52.1 m completa) + 4 Flaps
    ( 692, ( 76.0, -68.0,  32.0), (24.0,  0.0, 26.0)),   # Lado barlovento (-Y): cierre secuencial de 7 TPS!
    ( 752, ( 35.0,  12.0,  -4.5), (24.0,  0.0,  1.5)),   # Contrapicado bajo Ship V3: 3 SL + 3 RVac
    ( 818, ( 38.0, -14.0,  -3.5), (24.0,  0.0,  1.8)),   # Fin instalacion 6 Raptor 3
    ( 845, (118.0,-122.0,  60.0), (12.0,  0.0, 48.0)),   # Plano general: Booster + Ship izandose
    ( 915, ( 76.0, -82.0,  86.0), ( 4.0,  0.0, 78.0)),   # Ship cruzando sobre el Booster
    ( 958, ( 34.0, -38.0,  78.0), ( 0.0,  0.0, 73.5)),   # Zoom de acoplamiento exacto sobre Warren Truss!
    (1020, (185.0,-185.0,  68.0), ( 0.0,  0.0, 62.2)),   # Pull-back heroico Full Stack 124.4 m (barlovento completo!)
    (1080, (180.0, 195.0,  68.0), ( 0.0,  0.0, 62.2)),   # Final heroico 3/4 sotavento (124.4 m entero en 16:9!)
]
for fr, cloc, tloc in cam_keys:
    key_loc(cam, fr, cloc)
    key_loc(cam_target, fr, tloc)

# Mejorar suavidad de curvas: BEZIER AUTO_CLAMPED en loc/rot, CONSTANT en hide_viewport/hide_render
for act in bpy.data.actions:
    for bag in getattr(act, "layers", []):
        for strip in bag.strips:
            for cbag in getattr(strip, "channelbags", []):
                for fc in cbag.fcurves:
                    is_vis = fc.data_path in ("hide_viewport", "hide_render")
                    for kp in fc.keyframe_points:
                        if is_vis:
                            kp.interpolation = 'CONSTANT'
                        else:
                            kp.interpolation = 'BEZIER'
                            kp.handle_left_type = 'AUTO_CLAMPED'
                            kp.handle_right_type = 'AUTO_CLAMPED'

# Luz extra enfocada en la zona de Ship V3 (X=+24 m) durante el Acto 2
ld_ship = bpy.data.lights.new("ShipBay_Fill", type='AREA')
ld_ship.energy = 24000.0
ld_ship.size = 12.0
lo_ship = bpy.data.objects.new("ShipBay_Fill", ld_ship)
lo_ship.location = (24.0, 0.0, -7.0)
lo_ship.rotation_euler = (math.radians(180.0), 0.0, 0.0)
studio_coll.objects.link(lo_ship)

# Fondo de estudio espacial elegante mas profundo
if scene.world and scene.world.use_nodes:
    bg = next((n for n in scene.world.node_tree.nodes if n.type == 'BACKGROUND'), None)
    if bg:
        bg.inputs["Color"].default_value = (0.065, 0.085, 0.120, 1.0)
        bg.inputs["Strength"].default_value = 1.05

# Configurar render 1920x1080 PNG
scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGB'
scene.render.image_settings.compression = 15

# Guardar archivo .blend de la animacion completa
scene.frame_set(1)
bpy.ops.wm.save_as_mainfile(filepath=OUT_ANIM_BLEND)
print("GUARDADO ANIMACION BLEND:", OUT_ANIM_BLEND)

if DO_PREVIEW:
    # Renderizar 8 fotogramas clave a 1280x720 para auditar los 3 actos antes del render largo
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    audit_frames = [
        ( 135, "kf01_f0135_booster_common_dome.png"),
        ( 272, "kf02_f0272_booster_chines_copvs.png"),
        ( 425, "kf03_f0425_booster_33_raptors_wave.png"),
        ( 495, "kf04_f0495_ship_topdown_nc_pl_fx.png"),
        ( 622, "kf05_f0622_ship_topdown_final_ax4.png"),
        ( 708, "kf06_f0708_ship_tps_wave.png"),
        ( 792, "kf07_f0792_ship_6_raptors.png"),
        ( 940, "kf08_f0940_fullstack_mate_interface.png"),
        (1065, "kf09_f1065_fullstack_final_hero.png"),
    ]
    for fr, fname in audit_frames:
        scene.frame_set(fr)
        scene.render.filepath = os.path.join(PREVIEW_DIR, fname)
        bpy.ops.render.render(write_still=True)
        print("PREVIEW:", fname)
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=OUT_ANIM_BLEND)

if DO_RENDER:
    scene.render.filepath = os.path.join(FRAMES_DIR, "frame_")
    bpy.ops.render.render(animation=True)
    print("ALL 1080 FRAMES RENDERED TO:", FRAMES_DIR)
