# -*- coding: utf-8 -*-
"""
Animación de Travelling 3D Cercano recorriendo uno a uno los 22 vehículos de la
Línea de Producción de Starbase (21 Nov 2026: Booster 22–26 y Ship 40, 42–57).

Duración: 36,0 s @ 30 fps (1.080 frames), 1920×1080 EEVEE.
Alinea Boosters (izquierda) y Ships (derecha) en una gran avenida continua en Y = 0
para un travelling 100% limpio sin solapamientos ni obstrucciones.

Modos (tras '--'):
  --preview-only  : Guarda starbase_production_line_tour_nov2026.blend y renderiza 6 keyframes.
  --render-frames : Renderiza los 1.080 frames PNG a 1920×1080 para codificar a MP4 con ffmpeg.
"""
import math
import os
import sys
import bpy
from mathutils import Vector

SRC_PROD_BLEND = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\starbase_production_line_nov2026.blend"
OUT_TOUR_BLEND = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\starbase_production_line_tour_nov2026.blend"
TOUR_DIR       = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\data\dossiers\production_line_nov2026\animacion_tour"
PREVIEW_DIR    = os.path.join(TOUR_DIR, "previews_keyframes")
FRAMES_DIR     = os.path.join(TOUR_DIR, "frames_1080p")
os.makedirs(PREVIEW_DIR, exist_ok=True)
os.makedirs(FRAMES_DIR, exist_ok=True)

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ["--preview-only"]
DO_PREVIEW = "--preview-only" in argv
DO_RENDER  = "--render-frames" in argv

# 1. Abrir la linea de produccion ya construida (22 vehiculos instanciados)
bpy.ops.wm.open_mainfile(filepath=SRC_PROD_BLEND)
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE'
scene.eevee.taa_render_samples = 16
if hasattr(scene.eevee, "use_raytracing"):
    scene.eevee.use_raytracing = False
scene.render.fps = 30
scene.frame_start = 1
scene.frame_end = 900
scene.frame_set(1)

# 2. Trasladar toda la fila de 5 Boosters + su pedestal + sus etiquetas desde Y=+85 m a la avenida continua Y=0, X_offset=-244 m
#    Boosters originales estaban en X = [-52, -26, 0, +26, +52], Y = +85
#    Tras el desplazamiento (-244, -85, 0): quedan en X = [-296, -270, -244, -218, -192], Y = 0!
#    (Separacion limpia de 44 m entre Booster 26 en X=-192 y Ship 40 en X=-148!)
SHIFT_B = Vector((-244.0, -85.0, 0.0))

for bid in ("Booster_22", "Booster_23", "Booster_24", "Booster_25", "Booster_26"):
    root = bpy.data.objects.get(f"{bid}__Booster_V3_Root")
    if root:
        root.location += SHIFT_B
    for suffix in ("Title", "Loc", "Badge"):
        lbl = bpy.data.objects.get(f"Lbl_{bid}_{suffix}")
        if lbl:
            lbl.location += SHIFT_B

for extra in ("Pedestal_Bar_Boosters", "Header_Booster_Line"):
    ob = bpy.data.objects.get(extra)
    if ob:
        ob.location += SHIFT_B

# Centrar ligeramente los titulos y añadir un titulo maestro alto para el plano final
# (Booster header en X=-244, Z=83; Ship header en X=0, Z=62)

# 3. Configurar camara cinematografica de travelling con Track-To suave
studio_coll = bpy.data.collections.get("99_STUDIO_CAMERAS_LIGHTS") or scene.collection

cam_tgt = bpy.data.objects.new("Tour_Cam_Target", None)
cam_tgt.empty_display_type = 'SPHERE'
cam_tgt.empty_display_size = 1.5
studio_coll.objects.link(cam_tgt)

cd = bpy.data.cameras.new("Cam_Production_Tour")
cd.lens = 28.0
cd.clip_end = 2500.0
cam = bpy.data.objects.new("Cam_Production_Tour", cd)
studio_coll.objects.link(cam)

trk = cam.constraints.new('TRACK_TO')
trk.target = cam_tgt
trk.track_axis = 'TRACK_NEGATIVE_Z'
trk.up_axis = 'UP_Y'
scene.camera = cam

def key_cam(fr, cloc, tloc):
    cam.location = cloc
    cam.keyframe_insert("location", frame=fr)
    cam_tgt.location = tloc
    cam_tgt.keyframe_insert("location", frame=fr)

# Posiciones X exactas de referencia:
#   Boosters: B22=-296, B23=-270, B24=-244, B25=-218, B26=-192  (altura 72.3 m + labels -> centro Z=34 m; a lens=28mm, dist=114m -> H_vis=82.5m)
#   Ships:    S40=-148, S42=-129.5, S43=-111, S44=-92.5, S45=-74, S46=-55.5, S47=-37, S48=-18.5,
#             S49=0, S50=+18.5, S51=+37, S52=+55.5, S53=+74, S54=+92.5, S55=+111, S56=+129.5, S57=+148
#             (altura 52.1 m + labels -> centro Z=24 m; a lens=28mm, dist=84m -> H_vis=60.7m!)

cam_path = [
    # --- APERTURA Y RECORRIDO CERCANO POR LOS 5 BOOSTERS (F1 - F320) ---
    # Distancia Y=-128 m (lens 28 mm -> H_vis = 92.6 m) encuadra los 72.3 m del Booster + las 3 lineas de etiqueta 3D!
    (  1, (-338.0, -145.0,  42.0), (-290.0, 0.0, 32.0)),  # Entrada 3/4 elegante hacia Booster 22
    ( 40, (-312.0,  -95.0,  14.0), (-296.0, 0.0, 16.0)),  # B22 primer plano bajo: 33 Raptor 3 reales + etiqueta B22!
    ( 90, (-310.0, -128.0,  33.0), (-294.0, 0.0, 31.0)),  # B22 completo + etiqueta (Gulf of Mexico)
    (140, (-284.0, -128.0,  33.0), (-270.0, 0.0, 31.0)),  # B23 (Mega Bay 1 · 1x Cryo, motores fantasma)
    (190, (-258.0, -128.0,  33.0), (-244.0, 0.0, 31.0)),  # B24 (Mega Bay 1 · Stacked)
    (240, (-232.0, -122.0,  32.0), (-218.0, 0.0, 30.0)),  # B25 pausa destacada: LOX+Common real vs fantasma + etiqueta!
    (280, (-228.0, -124.0,  32.0), (-216.0, 0.0, 30.0)),  # Pausa suave apreciando B25
    (320, (-206.0, -128.0,  33.0), (-192.0, 0.0, 31.0)),  # B26 (Planned · Not stacked, silueta fantasma)

    # --- TRANSICION SUAVE A LA LINEA DE 17 STARSHIPS (F320 - F365) ---
    # Distancia Y=-102 m (lens 28 mm -> H_vis = 73.7 m) encuadra los 52.1 m de la Ship + las 3 lineas de etiqueta 3D!
    (365, (-162.0, -102.0,  24.0), (-148.0, 0.0, 21.0)),  # Llegada a Ship 40 (Giga Bay · 6 Raptor 3)

    # --- RECORRIDO CERCANO UNO A UNO POR LA FLOTA ACTIVA DE SHIPS (F365 - F720) ---
    (405, (-144.0, -102.0,  24.0), (-129.5, 0.0, 21.0)),  # Ship 42 (Mega Bay 2 · 3x Cryo · 2x SF · 1x Flight)
    (442, (-125.0, -102.0,  24.0), (-111.0, 0.0, 21.0)),  # Ship 43 (Mega Bay 2 · 2x Cryo)
    (480, (-106.0, -102.0,  24.0), ( -92.5, 0.0, 21.0)),  # Ship 44 (Massey's · 2x Cryo)
    (518, ( -88.0, -102.0,  24.0), ( -74.0, 0.0, 21.0)),  # Ship 45 (Mega Bay 2 · Stacked)
    (562, ( -68.0,  -96.0,  23.0), ( -55.5, 0.0, 20.5)),  # Ship 46 pausa destacada: Top-Down NC+PL+FX + etiqueta!
    (596, ( -64.0,  -98.0,  23.0), ( -53.0, 0.0, 20.5)),  # Pausa suave en Ship 46
    (635, ( -50.0, -100.0,  24.0), ( -37.0, 0.0, 21.0)),  # Ship 47 (Starfactory · Nosecone)
    (670, ( -22.0, -100.0,  24.0), ( -10.0, 0.0, 21.0)),  # Ship 48 y Ship 49 (Starfactory · Nosecones)
    (715, (  14.0,  -98.0,  24.0), (  26.0, 0.0, 21.0)),  # Ship 50 y Ship 51 (Starfactory · Nosecone Tips metalicos!)

    # --- BARRIDO ACELERADO POR LA FLOTA FUTURA S52 - S57 (F715 - F810) ---
    (765, (  74.0, -108.0,  26.0), (  86.0, 0.0, 22.0)),  # Barrido fluido S52..S55
    (810, ( 146.0, -114.0,  28.0), ( 142.0, 0.0, 22.0)),  # Llegada a Ship 57

    # --- CIERRE PANORAMICO HEROICO DE LOS 22 VEHICULOS (F810 - F900) ---
    (860, (  15.0, -310.0,  96.0), ( -65.0, 0.0, 28.0)),  # Retirada aerea abriendo toda la avenida
    (900, ( -74.0, -415.0, 108.0), ( -74.0, 0.0, 30.0)),  # Plano maestro final: B22..B26 + S40..S57 completos!
]

for fr, cloc, tloc in cam_path:
    key_cam(fr, cloc, tloc)

# Curvas suaves BEZIER AUTO_CLAMPED en la camara y el target
for act in bpy.data.actions:
    for bag in getattr(act, "layers", []):
        for strip in bag.strips:
            for cbag in getattr(strip, "channelbags", []):
                for fc in cbag.fcurves:
                    for kp in fc.keyframe_points:
                        kp.interpolation = 'BEZIER'
                        kp.handle_left_type = 'AUTO_CLAMPED'
                        kp.handle_right_type = 'AUTO_CLAMPED'

# Configuracion de render 1920x1080
scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGB'
scene.render.image_settings.compression = 15

# Guardar archivo .blend del tour
scene.frame_set(1)
bpy.ops.wm.save_as_mainfile(filepath=OUT_TOUR_BLEND)
print("GUARDADO TOUR BLEND:", OUT_TOUR_BLEND)

if DO_PREVIEW:
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    audit = [
        (260, "kf02_f0260_booster25_lox_common.png"),
        (580, "kf04_f0580_ship46_topdown.png"),
        (715, "kf05_f0715_ship50_51_tips.png"),
    ]
    for fr, fname in audit:
        scene.frame_set(fr)
        scene.render.filepath = os.path.join(PREVIEW_DIR, fname)
        bpy.ops.render.render(write_still=True)
        print("PREVIEW:", fname)
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=OUT_TOUR_BLEND)

if DO_RENDER:
    scene.render.filepath = os.path.join(FRAMES_DIR, "frame_")
    bpy.ops.render.render(animation=True)
    print("ALL 1080 TOUR FRAMES RENDERED TO:", FRAMES_DIR)
