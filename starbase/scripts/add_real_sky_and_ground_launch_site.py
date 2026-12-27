# -*- coding: utf-8 -*-
"""
add_real_sky_and_ground_launch_site.py  (v2 — Photorealistic Exposure, Clouds, 16 km Horizon & Rich Coastal PBR)

Añade un cielo fotorrealista con nubes costeras iluminadas por el sol y un suelo costero
real de Boca Chica / Starbase (marismas y salares costeros con vegetación halófila, lagunas
someras, dunas de arena con matorral costero, playa de Boca Chica, océano del Golfo de México
continuo hasta el horizonte a 16 km y hormigón/caliche PBR en la explanada) a `pad2_complex_assembly.blend`.
"""

import math
import os
import random
import shutil
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix

BLEND_PATH  = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\pad2_complex_assembly.blend"
BACKUP_PATH = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\pad2_complex_assembly_backup_pre_sky_ground.blend"
OUT_DIR     = r"C:\Users\Francisco\.gemini\antigravity\brain\5cf6aa84-830b-41ed-bbdb-81b4e90b1972\capturas_launch_site_entorno"
DOSSIER_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\data\dossiers\pad2_assembly\capturas_cielo_suelo_real"

os.makedirs(OUT_DIR, exist_ok=True)
os.makedirs(DOSSIER_DIR, exist_ok=True)

# Vectores geográficos exactos en PAD2_FRAME (verificados sobre LS_Root rot_z = +105 deg)
EAST_X,  EAST_Y  = -0.258819045,  0.965925826
NORTH_X, NORTH_Y = -0.965925826, -0.258819045


def hex_lin(h):
    h = h.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    def s2l(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (s2l(r), s2l(g), s2l(b), 1.0)


def mix_rgb(nt, fac, col_a, col_b, loc=(0, 0)):
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = 'RGBA'
    n.clamp_factor = True
    n.location = loc
    if isinstance(fac, (int, float)):
        n.inputs["Factor"].default_value = float(fac)
    else:
        nt.links.new(fac, n.inputs["Factor"])
    if isinstance(col_a, str):
        n.inputs[6].default_value = hex_lin(col_a)
    elif isinstance(col_a, tuple):
        n.inputs[6].default_value = col_a
    else:
        nt.links.new(col_a, n.inputs[6])
    if isinstance(col_b, str):
        n.inputs[7].default_value = hex_lin(col_b)
    elif isinstance(col_b, tuple):
        n.inputs[7].default_value = col_b
    else:
        nt.links.new(col_b, n.inputs[7])
    return n.outputs[2]


def noise_node(nt, vec, scale, detail=6.0, rough=0.6, dist=0.0, loc=(0, 0)):
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.location = loc
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough
    if dist > 0.0:
        n.inputs["Distortion"].default_value = dist
    nt.links.new(vec, n.inputs["Vector"])
    return n.outputs["Fac"]


def ramp_fac(nt, fac, lo, hi, loc=(0, 0)):
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.clamp = True
    mr.location = loc
    mr.inputs["From Min"].default_value = lo
    mr.inputs["From Max"].default_value = hi
    mr.inputs["To Min"].default_value = 0.0
    mr.inputs["To Max"].default_value = 1.0
    nt.links.new(fac, mr.inputs["Value"])
    return mr.outputs["Result"]


def math_node(nt, op, a, b=None, clamp=False, loc=(0, 0)):
    m = nt.nodes.new("ShaderNodeMath")
    m.operation = op
    m.use_clamp = clamp
    m.location = loc
    if isinstance(a, (int, float)):
        m.inputs[0].default_value = float(a)
    else:
        nt.links.new(a, m.inputs[0])
    if b is not None:
        if isinstance(b, (int, float)):
            m.inputs[1].default_value = float(b)
        else:
            nt.links.new(b, m.inputs[1])
    return m.outputs["Value"]


# ==============================================================================
# 1. CIELO REAL DE BOCA CHICA / STARBASE (AZUL PROFUNDO + NUBES SOLARES REALES)
# ==============================================================================

def build_real_coastal_sky(scene):
    """
    Cielo diurno realista de la costa de Texas (Boca Chica):
      - Gradiente atmosférico calibrado (azul cobalto profundo en cenit, celeste vivo en altura media,
        bruma marina cálida suave en el horizonte, sin quemar blancos ni perder contraste).
      - Nubes cúmulos y cirroestratos en 2 capas proyectadas sobre el domo del cielo con
        iluminación solar direccional (crestas blanco-doradas, bases azul-gris suave).
      - Sol direccional único LS_Sun sincronizado para sombras limpias y nítidas.
    """
    w = bpy.data.worlds.get("Starbase_LaunchSite_RealSky") or bpy.data.worlds.new("Starbase_LaunchSite_RealSky")
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    out.location = (1350, 0)
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.location = (1100, 0)
    bg.inputs["Strength"].default_value = 1.05
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-1450, 0)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-1220, 120)
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])

    # 1) Gradiente base del cielo costero (Z in [-0.03, 0.85])
    z_sky = ramp_fac(nt, sep.outputs["Z"], -0.02, 0.78, loc=(-960, 320))
    ramp_sky = nt.nodes.new("ShaderNodeValToRGB")
    ramp_sky.location = (-680, 360)
    cr = ramp_sky.color_ramp
    cr.interpolation = 'B_SPLINE'
    cr.elements[0].position = 0.00; cr.elements[0].color = hex_lin("#2A4B60")  # bajo horizonte (reflejo marino)
    cr.elements[1].position = 0.04; cr.elements[1].color = hex_lin("#CBE0EC")  # bruma marina del horizonte
    e2 = cr.elements.new(0.14); e2.color = hex_lin("#85B8DE")                  # celeste costero bajo
    e3 = cr.elements.new(0.38); e3.color = hex_lin("#3E7EC2")                  # azul Texas medio
    e4 = cr.elements.new(0.72); e4.color = hex_lin("#1D559E")                  # azul profundo
    e5 = cr.elements.new(1.00); e5.color = hex_lin("#103A7A")                  # cénit cobalto
    nt.links.new(z_sky, ramp_sky.inputs["Fac"])

    # Halo solar atmosférico sutil en dirección del sol (azimut 132 deg, elev 30 deg)
    az = math.radians(132.0)
    el = math.radians(30.0)
    sun_dir = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))).normalized()
    dot_sun = nt.nodes.new("ShaderNodeVectorMath")
    dot_sun.operation = 'DOT_PRODUCT'
    dot_sun.location = (-960, 80)
    dot_sun.inputs[1].default_value = (sun_dir.x, sun_dir.y, sun_dir.z)
    nt.links.new(tc.outputs["Generated"], dot_sun.inputs[0])

    sun_glow = math_node(nt, 'POWER', ramp_fac(nt, dot_sun.outputs["Value"], 0.60, 1.0, loc=(-720, 80)), 3.0, clamp=True, loc=(-500, 80))
    sky_with_glow = mix_rgb(nt, math_node(nt, 'MULTIPLY', sun_glow, 0.55, loc=(-280, 160)),
                            ramp_sky.outputs["Color"], (2.2, 2.05, 1.75, 1.0), loc=(-60, 260))

    # 2) Proyección en cúpula para nubes realistas: (x/(z+0.13), y/(z+0.13))
    z_safe = math_node(nt, 'MAXIMUM', sep.outputs["Z"], 0.025, loc=(-980, -240))
    z_div  = math_node(nt, 'ADD', z_safe, 0.13, loc=(-800, -240))
    ux = math_node(nt, 'DIVIDE', sep.outputs["X"], z_div, loc=(-600, -140))
    uy = math_node(nt, 'DIVIDE', sep.outputs["Y"], z_div, loc=(-600, -280))
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    comb.location = (-400, -200)
    nt.links.new(ux, comb.inputs["X"])
    nt.links.new(uy, comb.inputs["Y"])
    comb.inputs["Z"].default_value = 0.0

    # Capa 1: cúmulos algodonosos del Golfo
    n_cum = noise_node(nt, comb.outputs["Vector"], scale=0.45, detail=8.0, rough=0.60, dist=0.25, loc=(-180, -100))
    cum_density = ramp_fac(nt, n_cum, 0.49, 0.72, loc=(40, -100))

    # Capa 2: cirros altos estirados por el viento
    mp_cir = nt.nodes.new("ShaderNodeMapping")
    mp_cir.location = (-180, -340)
    mp_cir.inputs["Scale"].default_value = (0.32, 1.35, 1.0)
    mp_cir.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(24.0))
    nt.links.new(comb.outputs["Vector"], mp_cir.inputs["Vector"])
    n_cir = noise_node(nt, mp_cir.outputs["Vector"], scale=0.72, detail=6.0, rough=0.54, dist=0.55, loc=(40, -340))
    cir_density = math_node(nt, 'MULTIPLY', ramp_fac(nt, n_cir, 0.54, 0.78, loc=(240, -340)), 0.42, loc=(420, -340))

    cloud_raw = math_node(nt, 'MAXIMUM', cum_density, cir_density, clamp=True, loc=(440, -140))

    # Desvanecimiento suave al horizonte marino (z in [0.015, 0.18])
    horiz_fade = ramp_fac(nt, sep.outputs["Z"], 0.015, 0.18, loc=(240, -500))
    cloud_fac = math_node(nt, 'MULTIPLY', cloud_raw, horiz_fade, clamp=True, loc=(640, -200))
    cloud_fac = math_node(nt, 'MULTIPLY', cloud_fac, 0.90, clamp=True, loc=(760, -200))

    # Sombreado interno de las nubes (base gris-azulada -> cresta blanco-crema luminosa)
    cloud_shade = ramp_fac(nt, n_cum, 0.48, 0.76, loc=(240, 40))
    cloud_col = mix_rgb(nt, cloud_shade, hex_lin("#8EA2B8"), (1.45, 1.42, 1.36, 1.0), loc=(500, 60))

    final_sky = mix_rgb(nt, cloud_fac, sky_with_glow, cloud_col, loc=(880, 120))
    nt.links.new(final_sky, bg.inputs["Color"])
    scene.world = w

    # Luz solar principal calibrada (tarde clara de Boca Chica, sombras nítidas y contraste rico)
    sun = bpy.data.objects.get("LS_Sun")
    if sun is None:
        ld = bpy.data.lights.new("LS_Sun", type='SUN')
        sun = bpy.data.objects.new("LS_Sun", ld)
        scene.collection.objects.link(sun)
    sun.data.energy = 3.8
    sun.data.angle = math.radians(1.0)
    sun.data.color = (1.0, 0.95, 0.88)
    # Vector dirección hacia el sol: elev=30° -> rot_x=60° desde cenit
    sun.rotation_euler = (math.radians(60.0), 0.0, math.radians(-132.0))

    scene.view_settings.view_transform = 'AgX'
    try:
        scene.view_settings.look = 'AgX - Medium High Contrast'
    except Exception:
        pass
    scene.view_settings.exposure = -0.35
    return w


# ==============================================================================
# 2. MATERIALES PBR REALISTAS (MARISMAS, SALARES, DUNAS, GOLFO Y HORMIGÓN)
# ==============================================================================

def build_coastal_terrain_material():
    m = bpy.data.materials.get("LS_Real_BocaChica_Terrain") or bpy.data.materials.new("LS_Real_BocaChica_Terrain")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (1380, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (1080, 0)
    bsdf.inputs["Metallic"].default_value = 0.0
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geo = nt.nodes.new("ShaderNodeNewGeometry"); geo.location = (-1300, 0)
    P = geo.outputs["Position"]

    dot_e = nt.nodes.new("ShaderNodeVectorMath")
    dot_e.operation = 'DOT_PRODUCT'
    dot_e.location = (-1040, 260)
    dot_e.inputs[1].default_value = (EAST_X, EAST_Y, 0.0)
    nt.links.new(P, dot_e.inputs[0])

    sep = nt.nodes.new("ShaderNodeSeparateXYZ"); sep.location = (-1040, 40)
    nt.links.new(P, sep.inputs["Vector"])

    # Ruidos multi-escala (macro parches 110m, medio 22m, matorral 4m, grano 0.5m)
    n_macro = noise_node(nt, P, scale=0.007, detail=6.0, rough=0.60, dist=0.35, loc=(-820, -120))
    n_med   = noise_node(nt, P, scale=0.038, detail=7.0, rough=0.66, dist=0.20, loc=(-820, -320))
    n_scrub = noise_node(nt, P, scale=0.18,  detail=6.0, rough=0.72, loc=(-820, -520))
    n_fine  = noise_node(nt, P, scale=1.40,  detail=8.0, rough=0.75, loc=(-820, -700))

    # 1) Salares y fangales costeros de Boca Chica (tonos naturales ricos, nada lavados!)
    col_mud = mix_rgb(nt, ramp_fac(nt, n_macro, 0.30, 0.68, loc=(-540, -100)), "#5C503E", "#9C8B6E", loc=(-300, -100))
    col_mud = mix_rgb(nt, math_node(nt, 'MULTIPLY', ramp_fac(nt, n_med, 0.52, 0.78, loc=(-540, -280)), 0.55, loc=(-320, -280)),
                      col_mud, "#B8A88C", loc=(-80, -140))

    # Vegetación halófila / marisma verde oliva-oscura y paja costera (bien visible!)
    z_dry = ramp_fac(nt, sep.outputs["Z"], -0.34, -0.14, loc=(-540, 60))
    veg_big = ramp_fac(nt, n_macro, 0.36, 0.58, loc=(-540, -440))
    veg_det = ramp_fac(nt, n_med, 0.34, 0.62, loc=(-540, -600))
    veg_mask = math_node(nt, 'MULTIPLY', math_node(nt, 'MULTIPLY', veg_big, veg_det, loc=(-320, -500)), z_dry, clamp=True, loc=(-120, -460))
    veg_col = mix_rgb(nt, ramp_fac(nt, n_scrub, 0.32, 0.68, loc=(-320, -680)), "#2A3A1E", "#5A6234", loc=(-80, -640))

    col_inland = mix_rgb(nt, math_node(nt, 'MULTIPLY', veg_mask, 0.88, loc=(120, -360)), col_mud, veg_col, loc=(320, -220))

    # 2) Franja de dunas y playa de Boca Chica (E > 500 m)
    e_pert = math_node(nt, 'ADD', dot_e.outputs["Value"],
                       math_node(nt, 'MULTIPLY', math_node(nt, 'SUBTRACT', n_macro, 0.5, loc=(-720, 340)), 65.0, loc=(-520, 340)),
                       loc=(-320, 280))
    beach_mask = ramp_fac(nt, e_pert, 495.0, 575.0, loc=(-100, 280))
    sand_col = mix_rgb(nt, ramp_fac(nt, n_med, 0.30, 0.72, loc=(-100, 120)), "#B59E7A", "#9B835E", loc=(120, 120))
    # Vegetación de duna en crestas (Z > 0.6 m)
    dune_veg_m = math_node(nt, 'MULTIPLY',
                           math_node(nt, 'MULTIPLY', beach_mask, ramp_fac(nt, sep.outputs["Z"], 0.45, 1.35, loc=(120, 360)), loc=(280, 320)),
                           ramp_fac(nt, n_scrub, 0.48, 0.70, loc=(120, -760)), clamp=True, loc=(440, 260))
    sand_col = mix_rgb(nt, math_node(nt, 'MULTIPLY', dune_veg_m, 0.72, loc=(560, 260)), sand_col, "#3D4E2A", loc=(640, 140))

    # Arena mojada oscura en la orilla del Golfo (Z < -0.10 en playa)
    wet_shore = math_node(nt, 'MULTIPLY', beach_mask, ramp_fac(nt, sep.outputs["Z"], -0.05, -0.38, loc=(320, 440)), clamp=True, loc=(520, 400))
    sand_col = mix_rgb(nt, wet_shore, sand_col, "#5C4D39", loc=(740, 220))

    col_final = mix_rgb(nt, beach_mask, col_inland, sand_col, loc=(840, 80))
    col_final = mix_rgb(nt, math_node(nt, 'MULTIPLY', n_fine, 0.18, loc=(840, -140)), col_final, "#3A3226", loc=(960, 40))
    nt.links.new(col_final, bsdf.inputs["Base Color"])

    # Rugosidad (húmeda en charcas/orilla, mate en arena y matorral)
    wet_mud = ramp_fac(nt, sep.outputs["Z"], -0.28, -0.44, loc=(340, -520))
    wet_any = math_node(nt, 'MAXIMUM', wet_shore, wet_mud, clamp=True, loc=(580, -420))
    rough = math_node(nt, 'SUBTRACT', 0.93, math_node(nt, 'MULTIPLY', wet_any, 0.58, loc=(740, -400)), clamp=True, loc=(900, -340))
    nt.links.new(rough, bsdf.inputs["Roughness"])

    bp = nt.nodes.new("ShaderNodeBump"); bp.location = (880, -540)
    bp.inputs["Strength"].default_value = 0.55
    bp.inputs["Distance"].default_value = 0.14
    nt.links.new(n_fine, bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])

    m.diffuse_color = hex_lin("#8A7B62")
    return m


def build_gulf_ocean_material():
    """Océano del Golfo de México con agua rica turquesa-marino profundo, oleaje y espuma en la orilla."""
    m = bpy.data.materials.get("LS_Real_Gulf_Ocean") or bpy.data.materials.new("LS_Real_Gulf_Ocean")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (1150, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (840, 0)
    bsdf.inputs["Metallic"].default_value = 0.04
    bsdf.inputs["IOR"].default_value = 1.333
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geo = nt.nodes.new("ShaderNodeNewGeometry"); geo.location = (-1040, 0)
    P = geo.outputs["Position"]

    dot_e = nt.nodes.new("ShaderNodeVectorMath")
    dot_e.operation = 'DOT_PRODUCT'
    dot_e.location = (-780, 240)
    dot_e.inputs[1].default_value = (EAST_X, EAST_Y, 0.0)
    nt.links.new(P, dot_e.inputs[0])

    n_wave1 = noise_node(nt, P, scale=0.045, detail=6.0, rough=0.58, dist=0.45, loc=(-780, -80))
    n_wave2 = noise_node(nt, P, scale=0.35,  detail=7.0, rough=0.64, dist=0.22, loc=(-780, -280))

    # Color rico del Golfo: turquesa costero (#1F5E63) -> azul marino profundo (#0A2B42)
    shallow_to_deep = ramp_fac(nt, dot_e.outputs["Value"], 665.0, 1450.0, loc=(-460, 260))
    gulf_col = mix_rgb(nt, shallow_to_deep, "#1D5A60", "#0A2B42", loc=(-200, 220))
    is_ocean = ramp_fac(nt, dot_e.outputs["Value"], 460.0, 625.0, loc=(-460, 80))
    water_col = mix_rgb(nt, is_ocean, "#2C423B", gulf_col, loc=(60, 180))

    # Banda de espuma rompiente en orilla (E in [655, 705])
    e_foam = math_node(nt, 'ADD', dot_e.outputs["Value"],
                       math_node(nt, 'MULTIPLY', math_node(nt, 'SUBTRACT', n_wave1, 0.5, loc=(-460, -100)), 24.0, loc=(-280, -100)),
                       loc=(-100, -40))
    foam_lo = ramp_fac(nt, e_foam, 648.0, 670.0, loc=(100, -40))
    foam_hi = ramp_fac(nt, e_foam, 706.0, 674.0, loc=(100, -200))
    foam_band = math_node(nt, 'MULTIPLY', foam_lo, foam_hi, clamp=True, loc=(300, -100))
    foam_tex = ramp_fac(nt, n_wave2, 0.42, 0.72, loc=(100, -340))
    foam_fac = math_node(nt, 'MULTIPLY', foam_band, foam_tex, clamp=True, loc=(460, -140))

    final_col = mix_rgb(nt, math_node(nt, 'MULTIPLY', foam_fac, 0.88, loc=(560, -60)), water_col, "#DCE6EC", loc=(640, 100))
    nt.links.new(final_col, bsdf.inputs["Base Color"])

    rough_val = math_node(nt, 'ADD', 0.16, math_node(nt, 'MULTIPLY', foam_fac, 0.62, loc=(460, -300)), clamp=True, loc=(640, -240))
    nt.links.new(rough_val, bsdf.inputs["Roughness"])

    wave_h = math_node(nt, 'ADD', math_node(nt, 'MULTIPLY', n_wave1, 0.65, loc=(-280, -340)),
                       math_node(nt, 'MULTIPLY', n_wave2, 0.35, loc=(-280, -460)), loc=(-60, -400))
    bp = nt.nodes.new("ShaderNodeBump"); bp.location = (580, -440)
    bp.inputs["Strength"].default_value = 0.28
    bp.inputs["Distance"].default_value = 0.18
    nt.links.new(wave_h, bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])

    m.diffuse_color = hex_lin("#123F54")
    return m


def upgrade_apron_and_concrete_materials():
    """Enriquece LS_apron, Mat_Pad_Base_White y LS_water con tonos realistas calibrados a sol real."""
    m_ap = bpy.data.materials.get("LS_apron")
    if m_ap:
        m_ap.use_nodes = True
        nt = m_ap.node_tree; nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (920, 0)
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (640, 0)
        bsdf.inputs["Metallic"].default_value = 0.0
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

        geo = nt.nodes.new("ShaderNodeNewGeometry"); geo.location = (-600, 0)
        P = geo.outputs["Position"]
        n1 = noise_node(nt, P, scale=0.016, detail=5.0, rough=0.58, loc=(-320, 120))
        n2 = noise_node(nt, P, scale=0.12,  detail=7.0, rough=0.66, loc=(-320, -80))
        n3 = noise_node(nt, P, scale=2.0,   detail=8.0, rough=0.75, loc=(-320, -280))

        # Caliche / hormigón industrial de Starbase en tono real medio-claro (sin quemarse al sol)
        col = mix_rgb(nt, ramp_fac(nt, n1, 0.32, 0.68, loc=(-80, 140)), "#969085", "#7C756A", loc=(140, 140))
        col = mix_rgb(nt, math_node(nt, 'MULTIPLY', ramp_fac(nt, n2, 0.48, 0.78, loc=(-80, -60)), 0.50, loc=(120, -60)),
                      col, "#625C52", loc=(340, 80))
        nt.links.new(col, bsdf.inputs["Base Color"])

        rough = math_node(nt, 'ADD', 0.80, math_node(nt, 'MULTIPLY', n2, 0.14, loc=(140, -220)), clamp=True, loc=(360, -200))
        nt.links.new(rough, bsdf.inputs["Roughness"])

        bp = nt.nodes.new("ShaderNodeBump"); bp.location = (380, -380)
        bp.inputs["Strength"].default_value = 0.34
        bp.inputs["Distance"].default_value = 0.05
        nt.links.new(n3, bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])

    m_pb = bpy.data.materials.get("Mat_Pad_Base_White")
    if m_pb:
        m_pb.use_nodes = True
        nt = m_pb.node_tree; nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (800, 0)
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (520, 0)
        bsdf.inputs["Metallic"].default_value = 0.0
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

        geo = nt.nodes.new("ShaderNodeNewGeometry"); geo.location = (-500, 0)
        P = geo.outputs["Position"]
        n1 = noise_node(nt, P, scale=0.04, detail=5.0, rough=0.58, loc=(-240, 100))
        n2 = noise_node(nt, P, scale=1.8,  detail=7.0, rough=0.72, loc=(-240, -140))
        col = mix_rgb(nt, ramp_fac(nt, n1, 0.35, 0.70, loc=(20, 100)), "#B0ACA4", "#949088", loc=(260, 100))
        nt.links.new(col, bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.85

        bp = nt.nodes.new("ShaderNodeBump"); bp.location = (260, -160)
        bp.inputs["Strength"].default_value = 0.24
        bp.inputs["Distance"].default_value = 0.03
        nt.links.new(n2, bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])

    m_w = bpy.data.materials.get("LS_water")
    if m_w:
        m_w.use_nodes = True
        nt = m_w.node_tree; nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (700, 0)
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (420, 0)
        bsdf.inputs["Base Color"].default_value = hex_lin("#1C3E44")
        bsdf.inputs["Metallic"].default_value = 0.04
        bsdf.inputs["Roughness"].default_value = 0.14
        bsdf.inputs["IOR"].default_value = 1.333
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        geo = nt.nodes.new("ShaderNodeNewGeometry"); geo.location = (-360, -120)
        nw = noise_node(nt, geo.outputs["Position"], scale=0.9, detail=6.0, rough=0.58, loc=(-120, -120))
        bp = nt.nodes.new("ShaderNodeBump"); bp.location = (160, -160)
        bp.inputs["Strength"].default_value = 0.16
        bp.inputs["Distance"].default_value = 0.04
        nt.links.new(nw, bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])


# ==============================================================================
# 3. TERRENO COSTERO ESCULPIDO 32 KM x 32 KM + OCÉANO HASTA EL HORIZONTE + MATORRAL
# ==============================================================================

def build_real_coastal_ground(scene):
    old_col = bpy.data.collections.get("00_Starbase_Real_Environment")
    if old_col:
        for o in list(old_col.all_objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(old_col)

    col = bpy.data.collections.new("00_Starbase_Real_Environment")
    scene.collection.children.link(col)

    old_marsh = bpy.data.objects.get("LS_Ground_Marsh")
    if old_marsh:
        old_marsh.hide_viewport = True
        old_marsh.hide_render = True

    mat_terrain = build_coastal_terrain_material()
    mat_ocean   = build_gulf_ocean_material()

    # Rango hasta ±16.000 m (16 km!) para horizonte continuo sin corte visible
    def build_axis_samples(lo_dense, hi_dense, step_dense, lo_far, hi_far):
        far_neg = np.geomspace(abs(lo_far - lo_dense), step_dense * 1.4, 28)
        neg = lo_dense - far_neg
        mid = np.arange(lo_dense, hi_dense + 0.1, step_dense)
        far_pos = np.geomspace(step_dense * 1.4, abs(hi_far - hi_dense), 30)
        pos = hi_dense + far_pos
        return np.concatenate([neg, mid, pos])

    xs = build_axis_samples(-450.0, 450.0, 18.0, -16000.0, 16000.0)
    ys = build_axis_samples(-450.0, 820.0, 18.0, -16000.0, 16000.0)
    nx, ny = len(xs), len(ys)
    GX, GY = np.meshgrid(xs, ys, indexing='ij')

    E = GX * EAST_X + GY * EAST_Y
    N = GX * NORTH_X + GY * NORTH_Y

    # 1) Relieve base suave de salares y marismas
    undul = (
        0.15 * np.sin(GX / 68.0 + 0.4) * np.cos(GY / 55.0 - 0.3)
        + 0.08 * np.sin((GX + GY) / 31.0)
        + 0.05 * np.cos((GX - GY) / 19.0)
    )
    Z = -0.22 + undul

    # 2) Dunas costeras de Boca Chica (E in [545, 635] m) -> altura +1.6 a +3.0 m
    dune_center = 585.0 + 18.0 * np.sin(N / 190.0) + 9.0 * np.cos(N / 75.0)
    dune_env = np.exp(-((E - dune_center) / 36.0) ** 2)
    dune_ripples = 1.85 + 0.85 * np.sin(N / 42.0 + 0.6) * np.cos(E / 24.0) + 0.38 * np.sin(N / 17.0)
    Z += dune_env * dune_ripples

    # 3) Pendiente de playa hacia el Golfo de México (E > 615 m)
    shore_e = 655.0 + 16.0 * np.sin(N / 220.0) + 7.0 * np.cos(N / 85.0)
    t_beach = np.clip((E - (shore_e - 45.0)) / 130.0, 0.0, 1.0)
    t_beach_s = t_beach * t_beach * (3.0 - 2.0 * t_beach)
    Z = Z * (1.0 - t_beach_s) + (-4.5) * t_beach_s

    # 4) Lagunas costeras someras / canales de South Bay (lejos del complejo)
    lagoon_n = np.clip((N - 310.0) / 180.0, 0.0, 1.0) * np.clip((470.0 - E) / 120.0, 0.0, 1.0)
    lagoon_w = np.clip((-340.0 - E) / 200.0, 0.0, 1.0)
    lagoon_noise = 0.5 + 0.5 * np.sin(E / 155.0 + 1.1) * np.cos(N / 140.0 - 0.5)
    lagoon_fac = np.maximum(lagoon_n, lagoon_w) * np.clip((lagoon_noise - 0.42) / 0.28, 0.0, 1.0)
    Z = Z - 0.68 * lagoon_fac

    # 5) Aplanar bajo el Launch Site (X[-258, 118], Y[-132, 518]) para cero solape con hormigón
    dx_pad = np.maximum(0.0, np.maximum(-258.0 - GX, GX - 118.0))
    dy_pad = np.maximum(0.0, np.maximum(-132.0 - GY, GY - 518.0))
    dist_pad = np.hypot(dx_pad, dy_pad)
    flat_mask = 1.0 - np.clip(dist_pad / 48.0, 0.0, 1.0)
    flat_mask = flat_mask * flat_mask * (3.0 - 2.0 * flat_mask)
    Z = Z * (1.0 - flat_mask) + (-0.22) * flat_mask

    # 6) Depresión de seguridad bajo la trinchera de Pad 2
    in_trench = (GX >= 16.0) & (GX <= 47.0) & (GY >= -40.0) & (GY <= 40.0)
    Z = np.where(in_trench, -5.80, Z)

    bm = bmesh.new()
    verts = [[bm.verts.new((float(GX[i, j]), float(GY[i, j]), float(Z[i, j]))) for j in range(ny)] for i in range(nx)]
    for i in range(nx - 1):
        for j in range(ny - 1):
            cx = 0.25 * (GX[i, j] + GX[i + 1, j] + GX[i + 1, j + 1] + GX[i, j + 1])
            cy = 0.25 * (GY[i, j] + GY[i + 1, j] + GY[i + 1, j + 1] + GY[i, j + 1])
            if 20.0 <= cx <= 43.0 and -36.0 <= cy <= 36.0:
                continue
            f = bm.faces.new((verts[i][j], verts[i + 1][j], verts[i + 1][j + 1], verts[i][j + 1]))
            f.smooth = True

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me_t = bpy.data.meshes.new("LS_Real_Coastal_Terrain_Mesh")
    bm.to_mesh(me_t); bm.free()
    me_t.materials.append(mat_terrain)
    ob_t = bpy.data.objects.new("LS_Real_Coastal_Terrain", me_t)
    col.objects.link(ob_t)

    # Plano oceánico hasta ±16 km (con hueco limpio bajo la trinchera de Pad 2)
    bm_o = bmesh.new()
    oxs = [-16000.0, 16.0, 47.0, 16000.0]
    oys = [-16000.0, -40.0, 40.0, 16000.0]
    ov = [[bm_o.verts.new((x, y, -0.44)) for y in oys] for x in oxs]
    for i in range(3):
        for j in range(3):
            if i == 1 and j == 1:
                continue
            bm_o.faces.new((ov[i][j], ov[i + 1][j], ov[i + 1][j + 1], ov[i][j + 1]))
    bmesh.ops.recalc_face_normals(bm_o, faces=bm_o.faces)
    me_o = bpy.data.meshes.new("LS_Real_Gulf_Ocean_Mesh")
    bm_o.to_mesh(me_o); bm_o.free()
    me_o.materials.append(mat_ocean)
    ob_o = bpy.data.objects.new("LS_Real_Gulf_Ocean", me_o)
    col.objects.link(ob_o)

    # Vegetación baja de dunas y marisma (una sola malla ligera con ~280 matas naturales fuera del perímetro)
    m_bush = bpy.data.materials.get("LS_Real_Coastal_Scrub") or bpy.data.materials.new("LS_Real_Coastal_Scrub")
    m_bush.use_nodes = True
    bsdf_b = next(n for n in m_bush.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf_b.inputs["Base Color"].default_value = hex_lin("#3A4C28")
    bsdf_b.inputs["Roughness"].default_value = 0.92
    bsdf_b.inputs["Metallic"].default_value = 0.0

    rng = random.Random(42)
    bm_b = bmesh.new()
    placed = 0
    for _ in range(900):
        if placed >= 260:
            break
        px = rng.uniform(-520.0, 420.0)
        py = rng.uniform(-380.0, 740.0)
        # Fuera de todo el complejo Launch Site + margen 25 m
        if -285.0 <= px <= 145.0 and -155.0 <= py <= 540.0:
            continue
        pe = px * EAST_X + py * EAST_Y
        pn = px * NORTH_X + py * NORTH_Y
        # Concentrar en dunas (E in [530, 625]) y parches de marisma seca (E < 460)
        if pe > 625.0:
            continue
        if 460.0 < pe < 530.0:
            continue
        # Evaluar Z aproximada en (px, py)
        dc = 585.0 + 18.0 * math.sin(pn / 190.0) + 9.0 * math.cos(pn / 75.0)
        de = math.exp(-((pe - dc) / 36.0) ** 2)
        pz = -0.22 + de * (1.85 + 0.85 * math.sin(pn / 42.0 + 0.6) * math.cos(pe / 24.0))
        if pz < -0.28:
            continue
        rad = rng.uniform(1.1, 2.8)
        h = rad * rng.uniform(0.45, 0.72)
        M = Matrix.Translation((px, py, pz + h * 0.35)) @ Matrix.Diagonal((rad, rad * rng.uniform(0.75, 1.25), h, 1.0))
        bmesh.ops.create_icosphere(bm_b, subdivisions=1, radius=1.0, matrix=M)
        placed += 1
    bmesh.ops.recalc_face_normals(bm_b, faces=bm_b.faces)
    me_b = bpy.data.meshes.new("LS_Real_Coastal_Scrub_Mesh")
    bm_b.to_mesh(me_b); bm_b.free()
    me_b.materials.append(m_bush)
    ob_b = bpy.data.objects.new("LS_Real_Coastal_Scrub", me_b)
    col.objects.link(ob_b)

    print(f"TERRAIN v2 BUILT: {len(me_t.vertices)} verts (32 km x 32 km + Gulf Ocean + {placed} scrub tufts)", flush=True)
    return ob_t, ob_o, ob_b


def main():
    if not os.path.exists(BACKUP_PATH):
        shutil.copy2(BLEND_PATH, BACKUP_PATH)
        print("BACKUP CREATED:", BACKUP_PATH, flush=True)

    bpy.ops.wm.open_mainfile(filepath=BLEND_PATH)
    scene = bpy.context.scene

    build_real_coastal_sky(scene)
    upgrade_apron_and_concrete_materials()
    build_real_coastal_ground(scene)

    for c in bpy.data.cameras:
        c.clip_end = max(c.clip_end, 25000.0)

    bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH)
    print("SAVED UPDATED BLEND:", BLEND_PATH, flush=True)

    # 3 fotos de verificación SOLO CPU (4 hilos, 0% GPU)
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.render.threads_mode = 'FIXED'
    scene.render.threads = 4
    scene.cycles.samples = 24
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.03
    scene.cycles.use_denoising = True
    try:
        scene.cycles.denoiser = 'OPENIMAGEDENOISE'
    except Exception:
        pass
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'

    def snap_cam(name, eye, target, lens, fname):
        cd = bpy.data.cameras.new(name)
        cd.lens = lens
        cd.clip_start = 0.5
        cd.clip_end = 25000.0
        cam = bpy.data.objects.new(name, cd)
        scene.collection.objects.link(cam)
        cam.location = Vector(eye)
        cam.rotation_euler = (Vector(target) - Vector(eye)).to_track_quat('-Z', 'Y').to_euler()
        scene.camera = cam
        p = os.path.join(OUT_DIR, fname)
        scene.render.filepath = p
        bpy.ops.render.render(write_still=True)
        shutil.copy2(p, os.path.join(DOSSIER_DIR, fname))
        print("SAVED_SHOT:", p, flush=True)
        bpy.data.objects.remove(cam, do_unlink=True)
        bpy.data.cameras.remove(cd)

    snap_cam("TmpCam1", eye=(195.0, -210.0, 92.0),  target=(0.0, 120.0, 42.0),  lens=26.0, fname="01_launch_site_gulf_sky_overview.png")
    snap_cam("TmpCam2", eye=(125.0, -110.0, 22.0),  target=(15.0, 0.0, 58.0),   lens=26.0, fname="02_pad2_low_angle_real_sky.png")
    snap_cam("TmpCam3", eye=(-360.0, -290.0, 220.0), target=(-20.0, 180.0, 18.0), lens=28.0, fname="03_launch_site_coastal_aerial.png")


if __name__ == "__main__":
    main()
