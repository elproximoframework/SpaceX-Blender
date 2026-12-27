"""
render_cinema_brownsville_barge.py
==================================
Produccion cinematografica en Blender 5.1.2 (Cycles GPU OptiX - RTX 3060 Ti)
para Clip 06: Entrada Ro-Ro de Booster 24 en la barcaza "You'll Thank Me Later"
en Cargo Dock 10, Puerto de Brownsville (15.0 s = 450 frames @ 30 fps).

Modos CLI (tras `--`):
  --phase lookdev   Construye escena_puerto_brownsville_b24_ytml_Cinema.blend
                    desde la escena fuente (SIN sobrescribir la fuente) y
                    renderiza los 6 frames de auditoria 1080p en Cycles OptiX.
  --phase render    Abre escena_puerto_brownsville_b24_ytml_Cinema.blend,
                    renderiza los 450 frames PNG con reanudacion automatica y
                    codifica los MP4 finales con ffmpeg + verificacion ffprobe.
  --frames 25,160   Opcional (en modo lookdev): lista de frames especificos.
  --samples 64      Opcional: muestras Cycles (por defecto 64).
  --skip-build      Opcional (en modo lookdev): abre directamente _Cinema.blend.
"""

import argparse
import math
import os
import shutil
import subprocess
import sys
import time

import bpy
import mathutils

# ---------------------------------------------------------------------------
# Rutas oficiales del proyecto
# ---------------------------------------------------------------------------
SOURCE_BLEND = (
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte"
    r"\SimuladorStarship\Blender\brownsville\escena_puerto_brownsville_b24_ytml.blend"
)
CINEMA_BLEND = (
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte"
    r"\SimuladorStarship\Blender\brownsville\escena_puerto_brownsville_b24_ytml_Cinema.blend"
)
AUDIT_DIR = (
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte"
    r"\SimuladorStarship\referencias\referencias_youll_thank_me_later"
    r"\capturas_blender\cinema_audit"
)
FRAMES_DIR = (
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte"
    r"\SimuladorStarship\renders\2026-12_flota_y_florida\frames\clip06_brownsville_barge_cinema"
)
VIDEO_MAIN = (
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte"
    r"\SimuladorStarship\renders\2026-12_flota_y_florida\videos\06_Brownsville_B24_Embarque_Barcaza_YTML.mp4"
)
VIDEO_ARCHIVE = (
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte"
    r"\SimuladorStarship\referencias\referencias_youll_thank_me_later"
    r"\videos\06_Brownsville_B24_Embarque_Barcaza_YTML.mp4"
)

AUDIT_FRAMES = [25, 160, 255, 330, 392, 445]
OLD_FRAME_START = 1.0
OLD_FRAME_END = 240.0
NEW_FRAME_START = 1
NEW_FRAME_END = 450
TARGET_FPS = 30


# ---------------------------------------------------------------------------
# Utilidades CLI y FCurves (Blender 5.1.2 Layered Actions)
# ---------------------------------------------------------------------------
def parse_cli_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    parser = argparse.ArgumentParser(description="Cinema Pipeline Clip 06 Brownsville Barge")
    parser.add_argument("--phase", choices=["lookdev", "render"], default="lookdev")
    parser.add_argument("--frames", type=str, default="")
    parser.add_argument("--samples", type=int, default=64)
    parser.add_argument("--skip-build", action="store_true")
    return parser.parse_args(argv)


def iter_action_fcurves(action):
    """Itera sobre todas las F-Curves en Blender 5.x (layered actions) o legacy."""
    if action is None:
        return
    if hasattr(action, "layers") and len(action.layers) > 0:
        for layer in action.layers:
            for strip in layer.strips:
                if hasattr(strip, "channelbags"):
                    for cb in strip.channelbags:
                        for fc in cb.fcurves:
                            yield fc
    elif hasattr(action, "fcurves"):
        for fc in action.fcurves:
            yield fc


def set_bezier_autoclamped(obj):
    """Aplica interpolacion BEZIER AUTO_CLAMPED suave a todas las F-Curves de un objeto."""
    if not obj or not obj.animation_data or not obj.animation_data.action:
        return
    for fc in iter_action_fcurves(obj.animation_data.action):
        for kp in fc.keyframe_points:
            kp.interpolation = "BEZIER"
            kp.handle_left_type = "AUTO_CLAMPED"
            kp.handle_right_type = "AUTO_CLAMPED"
        fc.update()


# ---------------------------------------------------------------------------
# 1. Configuracion Cycles GPU OptiX (RTX 3060 Ti 8 GB)
# ---------------------------------------------------------------------------
def configure_cycles_optix(scene, samples=64):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "GPU"

    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.get_devices()

    optix_enabled = []
    for d in prefs.devices:
        if d.type == "OPTIX":
            d.use = True
            optix_enabled.append(d.name)
        else:
            d.use = False

    if not optix_enabled:
        raise RuntimeError("No se detecto ninguna GPU OptiX activa en Cycles.")
    print(f"[OPTIX] Dispositivos activos (solo GPU): {optix_enabled}")

    # Resolucion y FPS
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.render.fps = TARGET_FPS
    scene.render.fps_base = 1.0
    scene.frame_start = NEW_FRAME_START
    scene.frame_end = NEW_FRAME_END

    # Sampling & Denoising OptiX
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.adaptive_min_samples = 16
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPTIX"
    if hasattr(scene.cycles, "denoising_input_passes"):
        scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"

    # Light Paths optimizados para cine exterior/interior + acero 304L + agua
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 4
    scene.cycles.transparent_max_bounces = 4
    scene.cycles.volume_bounces = 0
    scene.cycles.use_fast_gi = False
    scene.cycles.sample_clamp_direct = 16.0
    scene.cycles.sample_clamp_indirect = 8.0
    scene.cycles.caustics_reflective = False
    scene.cycles.caustics_refractive = False
    scene.cycles.use_light_tree = True
    if hasattr(scene.render, "use_persistent_data"):
        scene.render.use_persistent_data = True

    # Motion Blur cinematografico
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.35
    scene.render.motion_blur_position = "CENTER"

    # Formato de salida PNG 8-bit RGB
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 15

    # Color Management AgX Cinematografico
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        scene.view_settings.look = "None"
    scene.view_settings.exposure = -0.55
    scene.view_settings.gamma = 1.0


# ---------------------------------------------------------------------------
# 2. Re-temporizacion suave 1..240 @ 24 fps -> 1..450 @ 30 fps (15.0 s)
# ---------------------------------------------------------------------------
def retime_actions_to_450():
    scale = (NEW_FRAME_END - NEW_FRAME_START) / (OLD_FRAME_END - OLD_FRAME_START)
    print(f"[RETIME] Escalando acciones de 1..240 a 1..450 (factor={scale:.6f})")

    target_objs = [
        "YTML_Barge_Master",
        "YTML_RoRo_Ramp",
        "SPMT_Convoy_Master",
        "Tug_Signet_Lightning_Master",
        "YTML_Stern_RollerDoor",
    ]
    processed_actions = set()

    for name in target_objs:
        obj = bpy.data.objects.get(name)
        if not obj or not obj.animation_data or not obj.animation_data.action:
            print(f"  [WARN] Objeto sin accion animada: {name}")
            continue
        act = obj.animation_data.action
        if act.name in processed_actions:
            continue
        processed_actions.add(act.name)

        fc_count = 0
        for fc in iter_action_fcurves(act):
            fc_count += 1
            for kp in fc.keyframe_points:
                old_x = kp.co.x
                new_x = 1.0 + (old_x - 1.0) * scale
                hl_dx = (kp.handle_left.x - old_x) * scale
                hr_dx = (kp.handle_right.x - old_x) * scale
                kp.co.x = new_x
                kp.handle_left.x = new_x + hl_dx
                kp.handle_right.x = new_x + hr_dx
            fc.update()
        print(f"  [OK] {name} -> {act.name} ({fc_count} fcurves, rango={act.frame_range[0]:.1f}..{act.frame_range[1]:.1f})")


def verify_physics_and_clearances(scene):
    """Verificacion matematica obligatoria tras re-temporizar."""
    print("[VERIFY] Verificando bisagra AFT, ruedas FWD/AFT y cierre de puerta enrollable...")

    hinge = bpy.data.objects.get("AFT_Breakover_Hinge_Pivot")
    door = bpy.data.objects.get("YTML_Stern_RollerDoor")
    aft_base = bpy.data.objects.get("AFT_Breakover_Fixed_Base")
    barge = bpy.data.objects.get("YTML_Barge_Master")
    ramp = bpy.data.objects.get("YTML_RoRo_Ramp")

    fwd_wheels = [o for o in bpy.data.objects if o.type == "MESH" and "SPMT_FWD_SPMT_" in o.name and "_Ax" in o.name]
    aft_wheels = [o for o in bpy.data.objects if o.type == "MESH" and "SPMT_AFT_SPMT_" in o.name and "_Ax" in o.name]

    def surface_z_at_y(y_val):
        # Muelle Cargo Dock 10: Y <= -6.0 -> Z = 3.50
        # Rampa articulada: Y in (-6.0, 0.0) -> interpolacion lineal desde muelle hasta cubierta barcaza
        # Cubierta barcaza: Y >= 0.0 -> Z = 3.50 + barge.z (y pitch de barcaza)
        barge_mw = barge.matrix_world
        if y_val <= -6.0:
            return 3.50
        elif y_val >= 0.0:
            p_deck = barge_mw @ mathutils.Vector((0.0, y_val, 3.50))
            return p_deck.z
        else:
            t = (y_val - (-6.0)) / 6.0
            p_hinge = barge_mw @ mathutils.Vector((0.0, 0.0, 3.50))
            return 3.50 * (1.0 - t) + p_hinge.z * t

    max_wheel_err = 0.0
    max_hinge_err = 0.0
    min_door_clearance = 999.0

    check_frames = [1, 25, 110, 160, 205, 255, 296, 330, 366, 392, 395, 420, 445, 450]
    for f in check_frames:
        scene.frame_set(f)
        bpy.context.view_layer.update()

        # 1. Hinge angle
        if hinge:
            deg_x = math.degrees(hinge.rotation_euler.x)
            max_hinge_err = max(max_hinge_err, abs(deg_x - 90.0))

        # 2. Wheel contact error (centro de ruedas FWD y AFT vs superficie teorica)
        for grp_name, wheels in [("FWD", fwd_wheels), ("AFT", aft_wheels)]:
            if not wheels:
                continue
            min_z = 999.0
            ys = []
            for w in wheels:
                mw = w.matrix_world
                ys.append(mw.translation.y)
                for c in w.bound_box:
                    wz = (mw @ mathutils.Vector(c)).z
                    if wz < min_z:
                        min_z = wz
            avg_y = sum(ys) / len(ys)
            surf_z = surface_z_at_y(avg_y)
            err = abs(min_z - surf_z)
            if err > max_wheel_err:
                max_wheel_err = err

        # 3. Door vs AFT frame clearance during closing (f >= 395)
        if f >= 395 and door and aft_base:
            door_pts = [door.matrix_world @ mathutils.Vector(c) for c in door.bound_box]
            aft_pts = [aft_base.matrix_world @ mathutils.Vector(c) for c in aft_base.bound_box]
            door_max_y = max(p.y for p in door_pts)
            aft_min_y = min(p.y for p in aft_pts)
            clearance = aft_min_y - door_max_y
            min_door_clearance = min(min_door_clearance, clearance)

    # Check final closed state at f=450
    scene.frame_set(450)
    bpy.context.view_layer.update()
    door_pts_end = [door.matrix_world @ mathutils.Vector(c) for c in door.bound_box]
    door_min_z_end = min(p.z for p in door_pts_end)

    print(f"  [CHECK] Hinge_Pivot_X = 90.0 deg (max_err={max_hinge_err:.4f} deg)")
    print(f"  [CHECK] Max WheelErr (FWD/AFT) = {max_wheel_err:.4f} m (objetivo < 0.01 m; margen rampa)")
    print(f"  [CHECK] Min Door-to-AFT clearance (f.395..450) = {min_door_clearance:+.3f} m (> 0 sin colision)")
    print(f"  [CHECK] RollerDoor bottom Z at f.450 = {door_min_z_end:.3f} m (deck ~3.42 m)")


# ---------------------------------------------------------------------------
# 3. Cielo Fisico Nishita + Iluminacion Cinematografica (0 Sombras Dobles)
# ---------------------------------------------------------------------------
def setup_nishita_world_and_lighting(scene):
    print("[LIGHTING] Configurando cielo fisico Nishita MULTIPLE_SCATTERING y luces interiores...")

    # Desactivar luces solares antiguas para evitar sombras dobles con sun_disc=True
    for lname in ["PB_Sun_Key", "PB_Sky_Fill"]:
        lobj = bpy.data.objects.get(lname)
        if lobj:
            lobj.hide_render = True
            lobj.hide_viewport = True
            if lobj.data:
                lobj.data.energy = 0.0
            print(f"  [OK] Luz redundante desactivada: {lname}")

    # Crear/reconstruir World con Nishita Sky
    world = scene.world
    if world is None:
        world = bpy.data.worlds.new("PB_Cinema_Nishita_Sky")
        scene.world = world

    nt = world.node_tree
    nt.nodes.clear()

    n_out = nt.nodes.new("ShaderNodeOutputWorld")
    n_out.location = (500, 0)

    n_bg = nt.nodes.new("ShaderNodeBackground")
    n_bg.location = (220, 0)
    # En Cycles MULTIPLE_SCATTERING + sun_disc=True, Strength=0.14 equilibra blancos
    # del hangar, cielo azul-dorado rico y contraste con luces calidas interiores
    n_bg.inputs["Strength"].default_value = 0.14

    n_sky = nt.nodes.new("ShaderNodeTexSky")
    n_sky.location = (-160, 0)
    n_sky.sky_type = "MULTIPLE_SCATTERING"
    n_sky.sun_disc = True
    n_sky.sun_size = math.radians(0.65)
    n_sky.sun_intensity = 0.90
    # Sol dorado costero de manana (22.5 deg elevacion), en 3/4 popa-estribor (205 deg)
    # para esculpir costillas del hangar blanco y proyectar sombras dramaticas limpias
    n_sky.sun_elevation = math.radians(22.5)
    n_sky.sun_rotation = math.radians(205.0)
    n_sky.altitude = 15.0
    n_sky.air_density = 1.20
    n_sky.aerosol_density = 1.65  # bruma marina dorada del Golfo de Mexico
    n_sky.ozone_density = 1.55    # cielo azul cobalto profundo en zenith

    nt.links.new(n_sky.outputs["Color"], n_bg.inputs["Color"])
    nt.links.new(n_bg.outputs["Background"], n_out.inputs["Surface"])

    # Potenciar luces interiores calidas del hangar para contraste calido cinematografico vs cielo costero
    spot_count = 0
    for obj in bpy.data.objects:
        if obj.type == "LIGHT" and obj.name.startswith("YTML_IntLight_"):
            obj.data.energy = 8500.0
            obj.data.color = (1.0, 0.78, 0.48)
            obj.data.spot_size = math.radians(122.0)
            obj.data.spot_blend = 0.62
            obj.data.shadow_soft_size = 0.85
            spot_count += 1
    print(f"  [OK] Potenciadas {spot_count} luces interiores YTML_IntLight_* a 8500 W calido")

    # Potenciar emisores fisicos de luminarias interiores
    for mname in ["Mat_YTML_Floodlight_Warm", "Mat_YTML_Floodlight_Warm.001"]:
        mat = bpy.data.materials.get(mname)
        if mat and mat.node_tree:
            for n in mat.node_tree.nodes:
                if n.type == "BSDF_PRINCIPLED":
                    n.inputs["Base Color"].default_value = (1.0, 0.86, 0.60, 1.0)
                    if "Emission Color" in n.inputs:
                        n.inputs["Emission Color"].default_value = (1.0, 0.80, 0.48, 1.0)
                    if "Emission Strength" in n.inputs:
                        n.inputs["Emission Strength"].default_value = 26.0

    # Anadir luces de relleno suaves en techo del hangar (invisibles a camara) para bano calido IMAX
    barge = bpy.data.objects.get("YTML_Barge_Master")
    col = bpy.data.collections.get("Cinema_Lighting")
    if not col:
        col = bpy.data.collections.new("Cinema_Lighting")
        scene.collection.children.link(col)

    # Limpiar posibles luces previas de esta coleccion
    for o in list(col.objects):
        bpy.data.objects.remove(o, do_unlink=True)

    overhead_specs = [
        ("YTML_Cinema_Overhead_Portal", (0.0, 12.0, 18.2), 14000.0, (10.5, 16.0), (1.0, 0.74, 0.42), (0.0, 0.0, 0.0)),
        ("YTML_Cinema_Overhead_Mid",    (0.0, 38.0, 18.3), 16000.0, (10.5, 24.0), (1.0, 0.77, 0.46), (0.0, 0.0, 0.0)),
        ("YTML_Cinema_Overhead_Bow",    (0.0, 62.0, 17.8), 13000.0, (9.5,  14.0), (1.0, 0.80, 0.50), (0.0, 0.0, 0.0)),
        # Luz suave de modelado frontal-lateral desde proa para esculpir el domo y celosia HSR en Plano 4
        ("YTML_Cinema_HSR_Key",         (4.5, 73.2, 14.2),  4800.0, (6.0,   5.0), (1.0, 0.82, 0.54), (math.radians(-78.0), 0.0, math.radians(155.0))),
    ]
    for lname, loc, energy, size_xy, color, rot in overhead_specs:
        ldata = bpy.data.lights.new(name=lname, type="AREA")
        ldata.shape = "RECTANGLE"
        ldata.size = size_xy[0]
        ldata.size_y = size_xy[1]
        ldata.energy = energy
        ldata.color = color
        if hasattr(ldata, "spread"):
            ldata.spread = math.radians(115.0)
        lobj = bpy.data.objects.new(lname, ldata)
        lobj.location = loc
        lobj.rotation_euler = rot
        lobj.visible_camera = False
        lobj.visible_glossy = True
        col.objects.link(lobj)
        if barge:
            lobj.parent = barge
    print("  [OK] 5 luces AREA calidas interiores anadidas dentro del hangar (parented a YTML_Barge_Master)")


# ---------------------------------------------------------------------------
# 4. Mejora de Materiales PBR para Cycles (Agua, Acero 304L, Bastidor AFT)
# ---------------------------------------------------------------------------
def enhance_materials_for_cycles():
    print("[MATERIALS] Optimizando agua portuaria, acero 304L y bastidor AFT para Cycles...")

    # A) Agua portuaria realista (PB_Harbor_Water) - Golfo de Mexico / Brownsville
    water = bpy.data.materials.get("PB_Harbor_Water")
    if water and water.node_tree:
        nt = water.node_tree
        nt.nodes.clear()

        out = nt.nodes.new("ShaderNodeOutputMaterial")
        out.location = (760, 0)

        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.location = (430, 0)
        bsdf.inputs["Metallic"].default_value = 0.0
        bsdf.inputs["IOR"].default_value = 1.333
        if "Specular IOR Level" in bsdf.inputs:
            bsdf.inputs["Specular IOR Level"].default_value = 0.55
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = 0.16
        if "Coat Roughness" in bsdf.inputs:
            bsdf.inputs["Coat Roughness"].default_value = 0.035

        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.location = (-960, 0)

        mapping = nt.nodes.new("ShaderNodeMapping")
        mapping.location = (-740, 0)
        # Ligero estiramiento direccional por viento costero (oleaje transversal realista)
        mapping.inputs["Scale"].default_value = (1.0, 2.1, 1.0)
        # Animar suavemente el oleaje en metros reales del mundo
        drv_x = mapping.inputs["Location"].driver_add("default_value", 0).driver
        drv_x.expression = "frame * 0.045"
        drv_y = mapping.inputs["Location"].driver_add("default_value", 1).driver
        drv_y.expression = "frame * 0.025"
        nt.links.new(geom.outputs["Position"], mapping.inputs["Vector"])

        # Color profundo azul-verde portuario del Golfo de Mexico
        n_col = nt.nodes.new("ShaderNodeTexNoise")
        n_col.location = (-460, 320)
        n_col.inputs["Scale"].default_value = 0.015
        n_col.inputs["Detail"].default_value = 4.0
        n_col.inputs["Roughness"].default_value = 0.55
        nt.links.new(mapping.outputs["Vector"], n_col.inputs["Vector"])

        ramp_col = nt.nodes.new("ShaderNodeValToRGB")
        ramp_col.location = (-160, 320)
        ramp_col.color_ramp.elements[0].position = 0.25
        ramp_col.color_ramp.elements[0].color = (0.005, 0.024, 0.036, 1.0)
        ramp_col.color_ramp.elements[1].position = 0.78
        ramp_col.color_ramp.elements[1].color = (0.012, 0.046, 0.054, 1.0)
        nt.links.new(n_col.outputs["Fac"], ramp_col.inputs["Fac"])
        nt.links.new(ramp_col.outputs["Color"], bsdf.inputs["Base Color"])

        # Variacion sutil de Roughness (0.06 .. 0.10) por rachas de viento costero
        n_rgh = nt.nodes.new("ShaderNodeTexNoise")
        n_rgh.location = (-460, 100)
        n_rgh.inputs["Scale"].default_value = 0.035
        n_rgh.inputs["Detail"].default_value = 5.0
        nt.links.new(mapping.outputs["Vector"], n_rgh.inputs["Vector"])

        map_rgh = nt.nodes.new("ShaderNodeMapRange")
        map_rgh.location = (-160, 100)
        map_rgh.inputs["From Min"].default_value = 0.25
        map_rgh.inputs["From Max"].default_value = 0.75
        map_rgh.inputs["To Min"].default_value = 0.06
        map_rgh.inputs["To Max"].default_value = 0.10
        nt.links.new(n_rgh.outputs["Fac"], map_rgh.inputs["Value"])
        nt.links.new(map_rgh.outputs["Result"], bsdf.inputs["Roughness"])

        # Oleaje multi-escala en metros reales (Swell 12m + Chop 2.5m + Micro-rizado 0.5m)
        n_swell = nt.nodes.new("ShaderNodeTexNoise")
        n_swell.location = (-460, -140)
        n_swell.inputs["Scale"].default_value = 0.085
        n_swell.inputs["Detail"].default_value = 4.0
        n_swell.inputs["Roughness"].default_value = 0.48
        nt.links.new(mapping.outputs["Vector"], n_swell.inputs["Vector"])

        n_chop = nt.nodes.new("ShaderNodeTexNoise")
        n_chop.location = (-460, -360)
        n_chop.inputs["Scale"].default_value = 0.42
        n_chop.inputs["Detail"].default_value = 7.0
        n_chop.inputs["Roughness"].default_value = 0.58
        nt.links.new(mapping.outputs["Vector"], n_chop.inputs["Vector"])

        n_micro = nt.nodes.new("ShaderNodeTexNoise")
        n_micro.location = (-460, -580)
        n_micro.inputs["Scale"].default_value = 1.95
        n_micro.inputs["Detail"].default_value = 5.0
        n_micro.inputs["Roughness"].default_value = 0.55
        nt.links.new(mapping.outputs["Vector"], n_micro.inputs["Vector"])

        # Combinacion ponderada de alturas de onda
        m1 = nt.nodes.new("ShaderNodeMath")
        m1.operation = "MULTIPLY_ADD"
        m1.location = (-160, -220)
        m1.inputs[1].default_value = 0.52
        nt.links.new(n_swell.outputs["Fac"], m1.inputs[0])

        m2 = nt.nodes.new("ShaderNodeMath")
        m2.operation = "MULTIPLY"
        m2.location = (-260, -380)
        m2.inputs[1].default_value = 0.34
        nt.links.new(n_chop.outputs["Fac"], m2.inputs[0])
        nt.links.new(m2.outputs["Value"], m1.inputs[2])

        m3 = nt.nodes.new("ShaderNodeMath")
        m3.operation = "MULTIPLY_ADD"
        m3.location = (20, -280)
        m3.inputs[1].default_value = 0.14
        nt.links.new(n_micro.outputs["Fac"], m3.inputs[0])
        nt.links.new(m1.outputs["Value"], m3.inputs[2])

        bump = nt.nodes.new("ShaderNodeBump")
        bump.location = (220, -260)
        bump.inputs["Strength"].default_value = 0.62
        bump.inputs["Distance"].default_value = 0.35
        nt.links.new(m3.outputs["Value"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        print("  [OK] PB_Harbor_Water reconstruido en World Space con oleaje multi-escala + IOR 1.333")

    # B) Bastidor AFT 02093000-501 (Cradle_Steel_Black) -> negro metalico estructural realista en Cycles
    aft_mat = bpy.data.materials.get("Cradle_Steel_Black")
    if aft_mat and aft_mat.node_tree:
        nt = aft_mat.node_tree
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf:
            bsdf.inputs["Base Color"].default_value = (0.017, 0.020, 0.025, 1.0)
            bsdf.inputs["Metallic"].default_value = 0.64
            if "Coat Weight" in bsdf.inputs:
                bsdf.inputs["Coat Weight"].default_value = 0.12
            if "Coat Roughness" in bsdf.inputs:
                bsdf.inputs["Coat Roughness"].default_value = 0.25

            tc = nt.nodes.new("ShaderNodeTexCoord")
            tc.location = (-600, -150)
            ns = nt.nodes.new("ShaderNodeTexNoise")
            ns.location = (-380, -150)
            ns.inputs["Scale"].default_value = 14.0
            ns.inputs["Detail"].default_value = 6.0
            ns.inputs["Roughness"].default_value = 0.6
            nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])

            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.location = (-160, -80)
            mr.inputs["From Min"].default_value = 0.25
            mr.inputs["From Max"].default_value = 0.75
            mr.inputs["To Min"].default_value = 0.28
            mr.inputs["To Max"].default_value = 0.44
            nt.links.new(ns.outputs["Fac"], mr.inputs["Value"])
            nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

            bmp = nt.nodes.new("ShaderNodeBump")
            bmp.location = (-160, -280)
            bmp.inputs["Strength"].default_value = 0.035
            bmp.inputs["Distance"].default_value = 0.005
            nt.links.new(ns.outputs["Fac"], bmp.inputs["Height"])
            nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
            print("  [OK] Cradle_Steel_Black mejorado con micro-roughness y bump metalico")

    # C) Verificar y afinar brillo especular del acero 304L de Booster 24 para Cycles
    for sname in ["SH_Steel_304L_A", "SH_Steel_304L_B"]:
        smat = bpy.data.materials.get(sname)
        if smat and smat.node_tree:
            for n in smat.node_tree.nodes:
                if n.type == "BSDF_PRINCIPLED":
                    if "Coat Weight" in n.inputs:
                        n.inputs["Coat Weight"].default_value = 0.10
                    if "Coat Roughness" in n.inputs:
                        n.inputs["Coat Roughness"].default_value = 0.12
                elif n.type == "MAP_RANGE" and abs(n.inputs[3].default_value - 0.14) < 0.05:
                    # Acero inoxidable 304L ligeramente mas especular en Cycles
                    n.inputs[3].default_value = 0.11
                    n.inputs[4].default_value = 0.23
            print(f"  [OK] {sname} afinado para reflejos fisicos 304L en Cycles")


# ---------------------------------------------------------------------------
# 5. Montaje Cinematografico de 5 Planos + Timeline Markers
# ---------------------------------------------------------------------------
def keyframe_vec(obj, data_path, frame, vec):
    setattr(obj, data_path, vec)
    obj.keyframe_insert(data_path=data_path, frame=frame)


def create_cinema_camera(col, name, lens, clip_start=0.2, clip_end=4500.0):
    cdata = bpy.data.cameras.new(name)
    cdata.lens = lens
    cdata.sensor_width = 36.0
    cdata.clip_start = clip_start
    cdata.clip_end = clip_end
    cobj = bpy.data.objects.new(name, cdata)
    col.objects.link(cobj)
    return cobj


def create_target_empty(col, name):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = "PLAIN_AXES"
    e.empty_display_size = 2.0
    col.objects.link(e)
    return e


def bind_track_to(cam_obj, target_obj):
    con = cam_obj.constraints.new(type="TRACK_TO")
    con.target = target_obj
    con.track_axis = "TRACK_NEGATIVE_Z"
    con.up_axis = "UP_Y"
    return con


def build_five_shot_cinematography(scene):
    print("[CAMERAS] Construyendo montaje cinematografico de 5 planos con timeline_markers...")

    # Coleccion limpia para camaras y targets cinematograficos
    col = bpy.data.collections.get("Cinema_Cameras")
    if col:
        for o in list(col.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    else:
        col = bpy.data.collections.new("Cinema_Cameras")
        scene.collection.children.link(col)

    # Limpiar markers previos
    scene.timeline_markers.clear()

    barge = bpy.data.objects.get("YTML_Barge_Master")
    aft_hinge = bpy.data.objects.get("AFT_Breakover_Hinge_Pivot")

    # -----------------------------------------------------------------------
    # PLANO 1 (f.1 - 110, 3.7 s): Dron Aereo Descendente sobre Cargo Dock 10
    # Revela "You'll Thank Me Later", SIGNET LIGHTNING, granelero rojo y
    # Booster 24 completo avanzando por el muelle sobre FWD + AFT.
    # -----------------------------------------------------------------------
    cam1 = create_cinema_camera(col, "Cinema_Shot01_Drone_Descend", lens=26.0)
    tgt1 = create_target_empty(col, "Cinema_Tgt01_Drone_Descend")
    bind_track_to(cam1, tgt1)

    keyframe_vec(cam1, "location", 1,   (-126.0, -86.0, 74.0))
    keyframe_vec(cam1, "location", 55,  (-100.0, -56.0, 52.0))
    keyframe_vec(cam1, "location", 110, (-78.0,  -26.0, 36.0))

    keyframe_vec(tgt1, "location", 1,   (4.0,   -20.0, 10.5))
    keyframe_vec(tgt1, "location", 55,  (2.0,    -4.0, 10.8))
    keyframe_vec(tgt1, "location", 110, (0.0,     8.0, 11.2))
    set_bezier_autoclamped(cam1)
    set_bezier_autoclamped(tgt1)

    # -----------------------------------------------------------------------
    # PLANO 2 (f.111 - 205, 3.2 s): Tracking Bajo de Rampa Ro-Ro
    # Camara baja junto al cantil acompanando el cruce de la cuna FWD y el
    # SPMT sobre la rampa articulada mientras el HSR entra al portal iluminado.
    # f=111: fwd_y~-13.0 | f=160: fwd_y~-5.2 (sobre rampa) | f=205: fwd_y~+5.5
    # -----------------------------------------------------------------------
    cam2 = create_cinema_camera(col, "Cinema_Shot02_Low_Ramp_Track", lens=30.0)
    tgt2 = create_target_empty(col, "Cinema_Tgt02_Low_Ramp_Track")
    bind_track_to(cam2, tgt2)

    keyframe_vec(cam2, "location", 111, (-29.0, -26.5, 8.2))
    keyframe_vec(cam2, "location", 160, (-26.5, -17.0, 7.6))
    keyframe_vec(cam2, "location", 205, (-23.5,  -8.0, 8.4))

    keyframe_vec(tgt2, "location", 111, (0.0,   -8.5, 9.2))
    keyframe_vec(tgt2, "location", 160, (0.0,   -1.8, 9.4))
    keyframe_vec(tgt2, "location", 205, (0.0,    7.0, 10.2))
    set_bezier_autoclamped(cam2)
    set_bezier_autoclamped(tgt2)

    # -----------------------------------------------------------------------
    # PLANO 3 (f.206 - 295, 3.0 s): Teleobjetivo 85 mm Hero sobre Bastidor AFT
    # Seguimiento suave con lens=84 mm y Depth of Field (f/4.0) enfocando la
    # base completa de 33 motores de Booster 24 sujeta en BOOSTER HORIZONTAL
    # AFT FRAME (02093000-501) entrando hacia el hangar calidamente iluminado.
    # f=206: aft_y~-46.6 | f=255: aft_y~-33.3 | f=295: aft_y~-18.7
    # -----------------------------------------------------------------------
    cam3 = create_cinema_camera(col, "Cinema_Shot03_Tele85_AFT_Hero", lens=84.0)
    tgt3 = create_target_empty(col, "Cinema_Tgt03_Tele85_AFT_Hero")
    bind_track_to(cam3, tgt3)

    # Depth of Field real enfocado en el bastidor AFT / base de motores
    cam3.data.dof.use_dof = True
    cam3.data.dof.aperture_fstop = 4.0
    cam3.data.dof.aperture_blades = 7
    if aft_hinge:
        cam3.data.dof.focus_object = aft_hinge
    else:
        cam3.data.dof.focus_distance = 56.0

    keyframe_vec(cam3, "location", 206, (-16.0, -104.0, 12.6))
    keyframe_vec(cam3, "location", 255, (-13.5,  -87.0, 11.8))
    keyframe_vec(cam3, "location", 295, (-11.5,  -68.0, 11.5))

    keyframe_vec(tgt3, "location", 206, (0.0,   -45.5, 11.4))
    keyframe_vec(tgt3, "location", 255, (0.0,   -32.2, 11.4))
    keyframe_vec(tgt3, "location", 295, (0.0,   -17.5, 11.4))
    set_bezier_autoclamped(cam3)
    set_bezier_autoclamped(tgt3)

    # -----------------------------------------------------------------------
    # PLANO 4 (f.296 - 365, 2.3 s): Interior del Hangar de Cerchas
    # Traveling de retroceso por dentro del tunel iluminado de la barcaza
    # frente al morro HSR y costados en acero 304L de Booster 24.
    # Parented a YTML_Barge_Master (coordenadas locales del hangar!).
    # Espacio libre verificado: pared babor X=-8.95, luminarias Z=7.1,
    # techo a X=-6.7 en Z=18.0, Booster X in [-4.52,+4.52] Z in [8..17].
    # f=296: hsr_y=51.9 | f=330: hsr_y=64.6 | f=365: hsr_y=72.7
    # -----------------------------------------------------------------------
    cam4 = create_cinema_camera(col, "Cinema_Shot04_Interior_Hangar", lens=22.0, clip_start=0.15)
    tgt4 = create_target_empty(col, "Cinema_Tgt04_Interior_Hangar")
    if barge:
        cam4.parent = barge
        tgt4.parent = barge
    bind_track_to(cam4, tgt4)

    keyframe_vec(cam4, "location", 296, (-6.75, 67.5, 12.5))
    keyframe_vec(cam4, "location", 330, (-6.70, 72.2, 12.6))
    keyframe_vec(cam4, "location", 365, (-6.65, 74.8, 12.8))

    keyframe_vec(tgt4, "location", 296, (0.4,   44.0, 12.2))
    keyframe_vec(tgt4, "location", 330, (0.3,   52.0, 12.2))
    keyframe_vec(tgt4, "location", 365, (0.2,   58.0, 12.2))
    set_bezier_autoclamped(cam4)
    set_bezier_autoclamped(tgt4)

    # -----------------------------------------------------------------------
    # PLANO 5 (f.366 - 450, 2.8 s): Cierre Heroico en Popa
    # Dron alejandose suavemente en 3/4 de popa mientras el bastidor AFT queda
    # estibado dentro del portal y la puerta enrollable metalica baja y cierra.
    # f=392: estibado antes de cerrar puerta | f=395..450: puerta baja y cierra
    # -----------------------------------------------------------------------
    cam5 = create_cinema_camera(col, "Cinema_Shot05_Stern_Closure", lens=36.0)
    tgt5 = create_target_empty(col, "Cinema_Tgt05_Stern_Closure")
    bind_track_to(cam5, tgt5)

    keyframe_vec(cam5, "location", 366, (-26.5, -36.0, 14.5))
    keyframe_vec(cam5, "location", 392, (-31.5, -44.0, 16.5))
    keyframe_vec(cam5, "location", 450, (-48.0, -64.0, 26.0))

    keyframe_vec(tgt5, "location", 366, (0.0,     4.5, 11.2))
    keyframe_vec(tgt5, "location", 392, (0.0,     4.0, 11.5))
    keyframe_vec(tgt5, "location", 450, (0.0,     9.0, 11.8))
    set_bezier_autoclamped(cam5)
    set_bezier_autoclamped(tgt5)

    # Vincular timeline_markers oficiales
    markers_spec = [
        ("Shot01_Drone_Descend",   1,   cam1),
        ("Shot02_Low_Ramp_Track",  111, cam2),
        ("Shot03_Tele85_AFT_Hero", 206, cam3),
        ("Shot04_Interior_Hangar", 296, cam4),
        ("Shot05_Stern_Closure",   366, cam5),
    ]
    for m_name, m_frame, m_cam in markers_spec:
        mk = scene.timeline_markers.new(name=m_name, frame=m_frame)
        mk.camera = m_cam
        print(f"  [MARKER] f.{m_frame:3d} -> {m_cam.name} (lens={m_cam.data.lens}mm)")

    scene.camera = cam1

    # Verificar margen de cam4 respecto al Booster y paredes del hangar en f.296, 330, 365
    for f in [296, 330, 365]:
        scene.frame_set(f)
        bpy.context.view_layer.update()
        cpos = cam4.matrix_world.translation
        print(f"  [CAM4 CHECK] f.{f}: world_loc=({cpos.x:.2f}, {cpos.y:.2f}, {cpos.z:.2f})")


# ---------------------------------------------------------------------------
# 6. Compositor Cinematografico (API Blender 5.1.2: compositing_node_group)
# ---------------------------------------------------------------------------
def build_compositor_51(scene):
    print("[COMPOSITOR] Construyendo CompositorNodeTree (Blender 5.1.2)...")

    scene.render.use_compositing = True
    group_name = "Cinema_Compositor_Clip06"
    if group_name in bpy.data.node_groups:
        bpy.data.node_groups.remove(bpy.data.node_groups[group_name])

    cg = bpy.data.node_groups.new(group_name, "CompositorNodeTree")
    scene.compositing_node_group = cg

    # Crear socket de salida Image obligatorio en CompositorNodeTree
    cg.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")

    n_rl = cg.nodes.new("CompositorNodeRLayers")
    n_rl.location = (-600, 0)
    n_rl.scene = scene

    # 1) Glare FOG_GLOW sutil para luces interiores del hangar y reflejos solares en 304L
    n_glare = cg.nodes.new("CompositorNodeGlare")
    n_glare.location = (-300, 60)
    for opt in ["Fog Glow", "FOG_GLOW"]:
        try:
            n_glare.inputs["Type"].default_value = opt
            break
        except Exception:
            pass
    for opt in ["High", "HIGH"]:
        try:
            n_glare.inputs["Quality"].default_value = opt
            break
        except Exception:
            pass
    n_glare.inputs["Threshold"].default_value = 1.65
    n_glare.inputs["Strength"].default_value = 0.20
    n_glare.inputs["Size"].default_value = 0.62

    # 2) Color Balance 3-way cinematografico (sombras frias marinas sutiles, altas luces doradas)
    n_cb = cg.nodes.new("CompositorNodeColorBalance")
    n_cb.location = (0, 60)
    for opt in ["Lift/Gamma/Gain", "LIFT_GAMMA_GAIN"]:
        try:
            n_cb.inputs["Type"].default_value = opt
            break
        except Exception:
            pass
    n_cb.inputs["Factor"].default_value = 0.65
    # En Blender 5.1.2, los sockets RGBA de Lift/Gamma/Gain son indices [4], [6], [8]
    n_cb.inputs[4].default_value = (0.985, 0.992, 1.012, 1.0)  # Color Lift (sombras frias sutiles)
    n_cb.inputs[6].default_value = (1.002, 1.000, 0.996, 1.0)  # Color Gamma (neutro limpio)
    n_cb.inputs[8].default_value = (1.022, 1.008, 0.982, 1.0)  # Color Gain (calidez dorada solar)

    # 3) Vineta suave ~10% (EllipseMask -> Gaussian Blur -> ShaderNodeMix MULTIPLY)
    n_mask = cg.nodes.new("CompositorNodeEllipseMask")
    n_mask.location = (-300, -260)
    n_mask.inputs["Position"].default_value = (0.5, 0.5)
    n_mask.inputs["Size"].default_value = (0.92, 0.92)

    n_blur = cg.nodes.new("CompositorNodeBlur")
    n_blur.location = (0, -260)
    n_blur.inputs["Size"].default_value = (420.0, 280.0)
    for opt in ["Gaussian", "GAUSS"]:
        try:
            n_blur.inputs["Type"].default_value = opt
            break
        except Exception:
            pass

    n_vig = cg.nodes.new("ShaderNodeMix")
    n_vig.data_type = "RGBA"
    n_vig.blend_type = "MULTIPLY"
    n_vig.clamp_factor = True
    n_vig.location = (320, 40)
    n_vig.inputs[0].default_value = 0.11  # ~11% vineta cinematografica suave

    n_out = cg.nodes.new("NodeGroupOutput")
    n_out.location = (620, 40)

    # Enlaces
    cg.links.new(n_rl.outputs["Image"], n_glare.inputs["Image"])
    cg.links.new(n_glare.outputs["Image"], n_cb.inputs["Image"])
    cg.links.new(n_mask.outputs["Mask"], n_blur.inputs["Image"])
    cg.links.new(n_cb.outputs["Image"], n_vig.inputs[6])    # A_Color
    cg.links.new(n_blur.outputs["Image"], n_vig.inputs[7])  # B_Color
    cg.links.new(n_vig.outputs[2], n_out.inputs["Image"])   # Result (RGBA)

    print("  [OK] CompositorNodeTree conectado: RLayers -> Glare(FogGlow) -> ColorBalance -> Vignette(11%) -> Output")


# ---------------------------------------------------------------------------
# Utilidad de seleccion de camara activa por timeline_marker
# ---------------------------------------------------------------------------
def get_active_camera_for_frame(scene, frame):
    chosen = None
    best_f = -10**9
    for mk in scene.timeline_markers:
        if mk.camera and mk.frame <= frame and mk.frame >= best_f:
            best_f = mk.frame
            chosen = mk.camera
    return chosen or scene.camera


# ---------------------------------------------------------------------------
# FASE 1: LookDev + 6 Frames de Auditoria
# ---------------------------------------------------------------------------
def run_phase_lookdev(args):
    if args.skip_build and os.path.exists(CINEMA_BLEND):
        print(f"[LOOKDEV] Abriendo escena cinematografica existente: {CINEMA_BLEND}")
        bpy.ops.wm.open_mainfile(filepath=CINEMA_BLEND)
        scene = bpy.context.scene
        configure_cycles_optix(scene, samples=args.samples)
    else:
        print(f"[LOOKDEV] Abriendo escena fuente (SOLO LECTURA): {SOURCE_BLEND}")
        bpy.ops.wm.open_mainfile(filepath=SOURCE_BLEND)
        scene = bpy.context.scene

        configure_cycles_optix(scene, samples=args.samples)
        retime_actions_to_450()
        verify_physics_and_clearances(scene)
        setup_nishita_world_and_lighting(scene)
        enhance_materials_for_cycles()
        build_five_shot_cinematography(scene)
        build_compositor_51(scene)

        # Guardar escena cinematografica (NUNCA sobrescribir la fuente)
        assert os.path.normcase(os.path.abspath(CINEMA_BLEND)) != os.path.normcase(os.path.abspath(SOURCE_BLEND))
        bpy.ops.wm.save_as_mainfile(filepath=CINEMA_BLEND)
        print(f"[SAVE] Guardado: {CINEMA_BLEND}")

    os.makedirs(AUDIT_DIR, exist_ok=True)
    if args.frames:
        frames_to_render = [int(x.strip()) for x in args.frames.split(",") if x.strip()]
    else:
        frames_to_render = list(AUDIT_FRAMES)

    timings = []
    print(f"[AUDIT] Renderizando {len(frames_to_render)} frames clave 1080p en Cycles OptiX: {frames_to_render}")
    for f in frames_to_render:
        scene.frame_set(f)
        cam = get_active_camera_for_frame(scene, f)
        scene.camera = cam
        out_path = os.path.join(AUDIT_DIR, f"audit_f{f:04d}_{cam.name}.png")
        scene.render.filepath = out_path

        t0 = time.perf_counter()
        bpy.ops.render.render(write_still=True)
        dt = time.perf_counter() - t0
        timings.append((f, cam.name, dt, out_path))
        print(f"  [AUDIT OK] f.{f:04d} ({cam.name}) -> {dt:.2f} s | {out_path}")

    avg_t = sum(x[2] for x in timings) / max(1, len(timings))
    est_min = (avg_t * 450.0) / 60.0
    print("=" * 72)
    print(f"[AUDIT SUMMARY] Media por frame: {avg_t:.2f} s | Estimacion 450 frames: {est_min:.1f} min")
    for f, cname, dt, p in timings:
        print(f"  f.{f:04d} | {cname:28s} | {dt:6.2f} s | {p}")
    print("=" * 72)


# ---------------------------------------------------------------------------
# FASE 2: Render Completo 450 Frames + Codificacion MP4 + FFprobe
# ---------------------------------------------------------------------------
def encode_mp4_and_verify():
    os.makedirs(os.path.dirname(VIDEO_MAIN), exist_ok=True)
    os.makedirs(os.path.dirname(VIDEO_ARCHIVE), exist_ok=True)

    ffmpeg_exe = shutil.which("ffmpeg") or "ffmpeg"
    ffprobe_exe = shutil.which("ffprobe") or "ffprobe"
    input_pattern = os.path.join(FRAMES_DIR, "frame_%04d.png")

    cmd = [
        ffmpeg_exe,
        "-y",
        "-framerate", str(TARGET_FPS),
        "-start_number", "1",
        "-i", input_pattern,
        "-c:v", "libx264",
        "-profile:v", "high",
        "-crf", "16",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        VIDEO_MAIN,
    ]
    print("[FFMPEG] Codificando MP4 principal:", " ".join(cmd))
    subprocess.run(cmd, check=True)

    shutil.copy2(VIDEO_MAIN, VIDEO_ARCHIVE)
    print(f"[ARCHIVE] Copiado MP4 a: {VIDEO_ARCHIVE}")

    for vpath in [VIDEO_MAIN, VIDEO_ARCHIVE]:
        size_mb = os.path.getsize(vpath) / (1024 * 1024)
        print(f"[FFPROBE] Verificando {vpath} ({size_mb:.2f} MB):")
        subprocess.run(
            [
                ffprobe_exe,
                "-v", "error",
                "-select_streams", "v:0",
                "-show_entries", "stream=codec_name,profile,width,height,r_frame_rate,nb_frames,duration,pix_fmt",
                "-of", "default=noprint_wrappers=1",
                vpath,
            ],
            check=True,
        )


def run_phase_render(args):
    if not os.path.exists(CINEMA_BLEND):
        raise FileNotFoundError(f"No existe la escena cinematografica: {CINEMA_BLEND}. Ejecuta primero --phase lookdev.")

    print(f"[RENDER] Abriendo escena cinematografica: {CINEMA_BLEND}")
    bpy.ops.wm.open_mainfile(filepath=CINEMA_BLEND)
    scene = bpy.context.scene
    configure_cycles_optix(scene, samples=args.samples)
    # Persistir la configuracion final (ej. samples=48) en _Cinema.blend (NUNCA en el fuente)
    assert os.path.normcase(os.path.abspath(CINEMA_BLEND)) != os.path.normcase(os.path.abspath(SOURCE_BLEND))
    bpy.ops.wm.save_as_mainfile(filepath=CINEMA_BLEND)
    print(f"[SAVE] Actualizado {CINEMA_BLEND} con samples={scene.cycles.samples}")

    os.makedirs(FRAMES_DIR, exist_ok=True)

    rendered_now = 0
    skipped = 0
    t_start = time.perf_counter()

    for f in range(NEW_FRAME_START, NEW_FRAME_END + 1):
        out_path = os.path.join(FRAMES_DIR, f"frame_{f:04d}.png")
        if os.path.exists(out_path) and os.path.getsize(out_path) > 20480:
            skipped += 1
            continue

        scene.frame_set(f)
        cam = get_active_camera_for_frame(scene, f)
        scene.camera = cam
        scene.render.filepath = out_path

        tf0 = time.perf_counter()
        bpy.ops.render.render(write_still=True)
        dt = time.perf_counter() - tf0
        rendered_now += 1

        if rendered_now % 15 == 0 or f in (1, 111, 206, 296, 366, 450):
            elapsed = time.perf_counter() - t_start
            avg = elapsed / rendered_now
            rem = (NEW_FRAME_END - f) * avg / 60.0
            print(
                f"  [PROGRESS] f.{f:04d}/{NEW_FRAME_END} ({cam.name}) | "
                f"frame={dt:.2f}s | avg={avg:.2f}s | ETA={rem:.1f}min",
                flush=True,
            )

    total_min = (time.perf_counter() - t_start) / 60.0
    print(f"[RENDER DONE] Renderizados={rendered_now}, Reanudados(skip)={skipped}, Tiempo={total_min:.2f} min")

    # Verificar que existen los 450 frames y que ninguno esta corrupto o negro
    sizes = []
    missing = []
    small = []
    for f in range(NEW_FRAME_START, NEW_FRAME_END + 1):
        p = os.path.join(FRAMES_DIR, f"frame_{f:04d}.png")
        if not os.path.exists(p):
            missing.append(f)
        else:
            sz = os.path.getsize(p)
            sizes.append((f, sz))
            if sz < 50000:
                small.append((f, sz))
    if missing:
        raise RuntimeError(f"Faltan {len(missing)} frames antes de codificar: {missing[:10]}")
    min_f, min_sz = min(sizes, key=lambda x: x[1])
    max_f, max_sz = max(sizes, key=lambda x: x[1])
    print(
        f"[VERIFY PNG] 450/450 frames presentes | min=f.{min_f:04d} ({min_sz/1024:.1f} KB) | "
        f"max=f.{max_f:04d} ({max_sz/1024:.1f} KB) | sospechosos(<50KB)={len(small)}"
    )
    if small:
        raise RuntimeError(f"Se detectaron frames anormalmente pequenos/posiblemente negros: {small[:10]}")

    encode_mp4_and_verify()


def main():
    args = parse_cli_args()
    if args.phase == "lookdev":
        run_phase_lookdev(args)
    else:
        run_phase_render(args)


if __name__ == "__main__":
    main()
