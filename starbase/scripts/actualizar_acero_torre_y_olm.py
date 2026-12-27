#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
actualizar_acero_torre_y_olm.py
===============================
Reemplaza los materiales blancos/mate de la Torre de Lanzamiento (`pad2_tower_v2`)
y la Base / Plataforma Orbital OLM (`pad2_olm_trench`) por shaders PBR procedurales
realistas de acero estructural, acero inoxidable industrial cepillado y chapas
blindadas soldadas, calibrados contra las fotos reales del proyecto:
  - starshipgazer_pad2_olm_side_4k.jpg
  - starshipgazer_f12_b19_on_pad2_olm.jpg
  - tw_booster22_pad2_install.jpg
  - nsf_pad2_tower_side_full_launchsite.jpg
  - referencias_lc39a_florida/ref_frame_02.png

Propaga los nuevos materiales a los 9 archivos `.blend` activos del workspace
creando backups reversibles en `_backup_antes_acero_torre/`, y genera capturas
comparativas de verificacion (torre, OLM, complejo Pad 2 y LC-39A Florida con
Booster + hoja de contacto 7x3 actualizada de LC-39A).
"""

import math
import os
import re
import shutil
import bpy
import numpy as np
from mathutils import Vector

BLENDER_ROOT = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender"
STARBASE_DIR = os.path.join(BLENDER_ROOT, "starbase")
BACKUP_ROOT = os.path.join(STARBASE_DIR, "_backup_antes_acero_torre")

CAP_DIR = (
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship"
    r"\referencias\referencias_acero_torre_olm\capturas_verificacion"
)
LC39A_CAP_DIR = (
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship"
    r"\referencias\referencias_lc39a_booster_stacking\capturas_simulacion"
)

ACTIVE_TARGETS = [
    os.path.join(STARBASE_DIR, "pad2_tower_v2.blend"),
    os.path.join(STARBASE_DIR, "pad2_olm_trench.blend"),
    os.path.join(STARBASE_DIR, "pad2_complex_assembly.blend"),
    os.path.join(BLENDER_ROOT, "florida", "lc39a_florida.blend"),
    os.path.join(BLENDER_ROOT, "florida", "lc39a_florida_booster_stacking.blend"),
    os.path.join(STARBASE_DIR, "pad2_animacion_10s.blend"),
    os.path.join(STARBASE_DIR, "pad2_booster_chopsticks_test.blend"),
    os.path.join(STARBASE_DIR, "pad2_fullstack_sqd_test.blend"),
    os.path.join(STARBASE_DIR, "video_production", "pad2_hero_video.blend"),
]


def base_mat_name(name):
    return re.sub(r"\.\d{3}$", "", name)


# ==============================================================================
# 1. CONSTRUCTORES DE SHADERS PBR PROCEDURALES DE ACERO (BLENDER 5.1.2)
# ==============================================================================
def build_structural_steel_shader(
    mat,
    col_dark,
    col_light,
    metallic=0.84,
    rgh_min=0.34,
    rgh_max=0.46,
    bump_strength=0.035,
    aniso=0.18,
    scale_xyz=(0.35, 0.35, 0.35),
    noise_scale=2.2,
    add_plate_seams=False,
    seam_scale=0.18,
    coat=0.05,
):
    """Shader PBR procedural de acero estructural / blindado con desgaste y micro-relieve."""
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (820, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (480, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-920, 0)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-720, 0)
    mp.inputs["Scale"].default_value = scale_xyz
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    # Ruido macro de acero laminado / curtido ambiental
    n_macro = nt.nodes.new("ShaderNodeTexNoise")
    n_macro.location = (-460, 220)
    n_macro.inputs["Scale"].default_value = noise_scale
    n_macro.inputs["Detail"].default_value = 6.0
    n_macro.inputs["Roughness"].default_value = 0.58
    nt.links.new(mp.outputs["Vector"], n_macro.inputs["Vector"])

    # Ruido fino para variacion de rugosidad metalica
    n_fine = nt.nodes.new("ShaderNodeTexNoise")
    n_fine.location = (-460, -80)
    n_fine.inputs["Scale"].default_value = noise_scale * 6.5
    n_fine.inputs["Detail"].default_value = 8.0
    n_fine.inputs["Roughness"].default_value = 0.64
    nt.links.new(mp.outputs["Vector"], n_fine.inputs["Vector"])

    # Base Color metalico (oscuro -> medio, nunca blanco)
    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = "RGBA"
    mix_col.location = (-80, 240)
    mix_col.inputs[6].default_value = (*col_dark, 1.0)
    mix_col.inputs[7].default_value = (*col_light, 1.0)
    nt.links.new(n_macro.outputs["Fac"], mix_col.inputs["Factor"])

    color_out = mix_col.outputs[2]
    height_out = n_macro.outputs["Fac"]

    # Opcional: juntas sutiles de placas soldadas (ideal para Pedestal y Búnker Piramidal OLM!)
    if add_plate_seams:
        brick = nt.nodes.new("ShaderNodeTexBrick")
        brick.location = (-460, -340)
        brick.offset = 0.5
        brick.inputs["Scale"].default_value = seam_scale
        brick.inputs["Mortar Size"].default_value = 0.012
        brick.inputs["Mortar Smooth"].default_value = 0.25
        brick.inputs["Color1"].default_value = (1.0, 1.0, 1.0, 1.0)
        brick.inputs["Color2"].default_value = (0.90, 0.90, 0.90, 1.0)
        brick.inputs["Mortar"].default_value = (0.42, 0.42, 0.42, 1.0)
        nt.links.new(tc.outputs["Object"], brick.inputs["Vector"])

        mul_seam = nt.nodes.new("ShaderNodeMix")
        mul_seam.data_type = "RGBA"
        mul_seam.blend_type = "MULTIPLY"
        mul_seam.location = (180, 220)
        mul_seam.inputs["Factor"].default_value = 0.48
        nt.links.new(color_out, mul_seam.inputs[6])
        nt.links.new(brick.outputs["Color"], mul_seam.inputs[7])
        color_out = mul_seam.outputs[2]

        mix_h = nt.nodes.new("ShaderNodeMix")
        mix_h.data_type = "FLOAT"
        mix_h.location = (-80, -280)
        mix_h.inputs["Factor"].default_value = 0.45
        nt.links.new(n_macro.outputs["Fac"], mix_h.inputs[2])
        nt.links.new(brick.outputs["Fac"], mix_h.inputs[3])
        height_out = mix_h.outputs[0]

    nt.links.new(color_out, bsdf.inputs["Base Color"])

    mr_rgh = nt.nodes.new("ShaderNodeMapRange")
    mr_rgh.location = (120, -40)
    mr_rgh.clamp = True
    mr_rgh.inputs["From Min"].default_value = 0.25
    mr_rgh.inputs["From Max"].default_value = 0.78
    mr_rgh.inputs["To Min"].default_value = rgh_min
    mr_rgh.inputs["To Max"].default_value = rgh_max
    nt.links.new(n_fine.outputs["Fac"], mr_rgh.inputs["Value"])
    nt.links.new(mr_rgh.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (180, -240)
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.015
    nt.links.new(height_out, bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Metallic"].default_value = metallic
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.62
    if "Anisotropic" in bsdf.inputs:
        bsdf.inputs["Anisotropic"].default_value = aniso
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = 0.22

    # Viewport Solid / Material preview en tono acero real (nunca blanco)
    mid_rgb = tuple(0.5 * (a + b) for a, b in zip(col_dark, col_light))
    mat.diffuse_color = (*mid_rgb, 1.0)
    mat.metallic = metallic
    mat.roughness = 0.5 * (rgh_min + rgh_max)


def build_weathered_concrete_shader(mat, col_dark, col_light, roughness=0.80, bump_strength=0.08):
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value = 0.45
    ns.inputs["Detail"].default_value = 7.0
    ns.inputs["Roughness"].default_value = 0.65
    nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])

    mix_c = nt.nodes.new("ShaderNodeMix")
    mix_c.data_type = "RGBA"
    mix_c.inputs[6].default_value = (*col_dark, 1.0)
    mix_c.inputs[7].default_value = (*col_light, 1.0)
    nt.links.new(ns.outputs["Fac"], mix_c.inputs["Factor"])
    nt.links.new(mix_c.outputs[2], bsdf.inputs["Base Color"])

    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.inputs["Strength"].default_value = bump_strength
    bmp.inputs["Distance"].default_value = 0.03
    nt.links.new(ns.outputs["Fac"], bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Metallic"].default_value = 0.05
    bsdf.inputs["Roughness"].default_value = roughness
    mid = tuple(0.5 * (a + b) for a, b in zip(col_dark, col_light))
    mat.diffuse_color = (*mid, 1.0)
    mat.metallic = 0.05
    mat.roughness = roughness


# ==============================================================================
# 2. TABLA DE RECETAS METALICAS CALIBRADAS CONTRA FOTOS REALES
# ==============================================================================
def upgrade_tower_and_olm_materials_in_open_file():
    updated = []
    for mat in bpy.data.materials:
        bn = base_mat_name(mat.name)

        # 1) Estructura principal y celosia de la Torre (Columnas 4x, Lattice, Top Head)
        #    Acero estructural industrial gris-metal medio (ref NSF 1, 2, 3: nitido frente a Chopsticks oscuros)
        if bn == "Mat_Tower_Steel_Light":
            build_structural_steel_shader(
                mat,
                col_dark=(0.255, 0.262, 0.270),
                col_light=(0.360, 0.368, 0.378),
                metallic=0.78,
                rgh_min=0.30,
                rgh_max=0.42,
                bump_strength=0.032,
                aniso=0.24,
                scale_xyz=(0.25, 0.25, 0.25),
                noise_scale=1.8,
            )
            updated.append(mat.name)

        # 2) Escudos blindados laterales de la Torre y tuberias verticales
        #    Acero inoxidable industrial cepillado vertical (reflejos metalicos nitidos como en NSF Foto 2)
        elif bn == "Mat_Shield_Panel_Grey":
            build_structural_steel_shader(
                mat,
                col_dark=(0.340, 0.346, 0.354),
                col_light=(0.465, 0.472, 0.482),
                metallic=0.88,
                rgh_min=0.22,
                rgh_max=0.34,
                bump_strength=0.035,
                aniso=0.42,
                scale_xyz=(0.55, 0.55, 0.14),  # grano cepillado vertical
                noise_scale=2.4,
                add_plate_seams=True,
                seam_scale=0.14,
            )
            updated.append(mat.name)

        # 3) Faldones de cabeza superior de la Torre
        elif bn == "Mat_Head_Skirt_Grey":
            build_structural_steel_shader(
                mat,
                col_dark=(0.215, 0.222, 0.230),
                col_light=(0.310, 0.318, 0.328),
                metallic=0.78,
                rgh_min=0.32,
                rgh_max=0.44,
                bump_strength=0.035,
            )
            updated.append(mat.name)

        # 4) Pedestal base de la Torre (chapas de acero grueso curtidas calido-metal medio, ref NSF Fotos 1 y 3)
        elif bn == "Mat_Pedestal_Concrete":
            build_structural_steel_shader(
                mat,
                col_dark=(0.215, 0.205, 0.192),
                col_light=(0.320, 0.306, 0.288),
                metallic=0.58,
                rgh_min=0.38,
                rgh_max=0.52,
                bump_strength=0.055,
                scale_xyz=(0.22, 0.22, 0.22),
                noise_scale=1.6,
                add_plate_seams=True,
                seam_scale=0.22,
            )
            updated.append(mat.name)

        # 5) Bunker piramidal OLM y muros de ala (acero blindado curtido calido-metal medio con reticulas, ref NSF 1-3)
        elif bn == "Mat_OLM_Bunker_Grey":
            build_structural_steel_shader(
                mat,
                col_dark=(0.220, 0.210, 0.198),
                col_light=(0.325, 0.312, 0.294),
                metallic=0.60,
                rgh_min=0.38,
                rgh_max=0.52,
                bump_strength=0.058,
                aniso=0.18,
                scale_xyz=(0.20, 0.20, 0.20),
                noise_scale=1.5,
                add_plate_seams=True,
                seam_scale=0.20,
            )
            updated.append(mat.name)

        # 6) Zonas oscuras/fogueadas interiores del bunker OLM (profundas pero legibles)
        elif bn == "Mat_OLM_Bunker_Dark":
            build_structural_steel_shader(
                mat,
                col_dark=(0.125, 0.122, 0.118),
                col_light=(0.195, 0.192, 0.186),
                metallic=0.64,
                rgh_min=0.42,
                rgh_max=0.56,
                bump_strength=0.055,
            )
            updated.append(mat.name)

        # 7) Cubierta superior de acero de la OLM (acero pesado cepillado neutro)
        elif bn == "Mat_OLM_Deck_Silver":
            build_structural_steel_shader(
                mat,
                col_dark=(0.260, 0.262, 0.264),
                col_light=(0.365, 0.368, 0.372),
                metallic=0.82,
                rgh_min=0.28,
                rgh_max=0.40,
                bump_strength=0.036,
                aniso=0.28,
                scale_xyz=(0.30, 0.30, 0.30),
                noise_scale=2.2,
                add_plate_seams=True,
                seam_scale=0.25,
            )
            updated.append(mat.name)

        # 8) Anillo de abrazaderas de la OLM (acero mecanizado medio)
        elif bn == "Mat_Clamp_Silver":
            build_structural_steel_shader(
                mat,
                col_dark=(0.280, 0.286, 0.294),
                col_light=(0.385, 0.394, 0.404),
                metallic=0.84,
                rgh_min=0.26,
                rgh_max=0.38,
                bump_strength=0.025,
                aniso=0.25,
            )
            updated.append(mat.name)

        # 9) Blindaje BQD sobre la OLM (acero gris-celeste satinado medio-claro, ref NSF Fotos 1, 2 y 3)
        elif bn == "Mat_BQD_Armor_Light":
            build_structural_steel_shader(
                mat,
                col_dark=(0.330, 0.345, 0.360),
                col_light=(0.440, 0.456, 0.474),
                metallic=0.58,
                rgh_min=0.34,
                rgh_max=0.44,
                bump_strength=0.032,
            )
            updated.append(mat.name)

        elif bn == "Mat_BQD_Visor_Mid":
            build_structural_steel_shader(
                mat,
                col_dark=(0.175, 0.184, 0.194),
                col_light=(0.260, 0.272, 0.285),
                metallic=0.72,
                rgh_min=0.34,
                rgh_max=0.46,
                bump_strength=0.03,
            )
            updated.append(mat.name)

        # 10) Barandillas de la Torre (acero galvanizado medio)
        elif bn == "Mat_Railing_White":
            build_structural_steel_shader(
                mat,
                col_dark=(0.295, 0.305, 0.316),
                col_light=(0.390, 0.402, 0.415),
                metallic=0.72,
                rgh_min=0.32,
                rgh_max=0.42,
                bump_strength=0.02,
            )
            updated.append(mat.name)

        # 11) Solera de trinchera y losa base (hormigon industrial calido realista)
        elif bn == "Mat_Trench_Floor_Concrete":
            build_weathered_concrete_shader(
                mat,
                col_dark=(0.165, 0.162, 0.158),
                col_light=(0.245, 0.242, 0.236),
                roughness=0.82,
                bump_strength=0.09,
            )
            updated.append(mat.name)

        elif bn == "Mat_Pad_Base_White":
            build_weathered_concrete_shader(
                mat,
                col_dark=(0.230, 0.226, 0.220),
                col_light=(0.325, 0.320, 0.312),
                roughness=0.86,
                bump_strength=0.065,
            )
            updated.append(mat.name)

    return updated


# ==============================================================================
# 3. ILUMINACION DE REBOTE (LIGHT PATH WORLD) Y UTILIDADES DE CAPTURA EEVEE
# ==============================================================================
def upgrade_scene_lighting_bounce(scene):
    """Inyecta rebote difuso calido (Is Diffuse Ray) conservando intacto el cielo para camara y reflejos especulares (oceano/Booster/acero)."""
    w = scene.world
    if w is not None:
        w.use_nodes = True
        nt = w.node_tree
        out = next((n for n in nt.nodes if n.type == "OUTPUT_WORLD"), None)
        if out is not None and out.inputs["Surface"].is_linked:
            # Recuperar el socket original del cielo si ya existia una version previa de _BounceMixShader
            existing_mix = nt.nodes.get("_BounceMixShader")
            if existing_mix is not None:
                orig_socket = None
                for idx in (1, 2):
                    inp = existing_mix.inputs[idx]
                    if inp.is_linked and inp.links[0].from_node.name != "_BounceBG":
                        orig_socket = inp.links[0].from_socket
                        break
                for n in list(nt.nodes):
                    if n.name.startswith("_Bounce"):
                        nt.nodes.remove(n)
                if orig_socket is not None:
                    nt.links.new(orig_socket, out.inputs["Surface"])

            if out.inputs["Surface"].is_linked:
                orig_socket = out.inputs["Surface"].links[0].from_socket
                nt.links.remove(out.inputs["Surface"].links[0])

                lp = nt.nodes.new("ShaderNodeLightPath")
                lp.name = "_BounceLightPath"
                lp.location = (220, 320)

                tc = nt.nodes.new("ShaderNodeTexCoord")
                tc.name = "_BounceTexCoord"
                tc.location = (-560, -260)

                sep = nt.nodes.new("ShaderNodeSeparateXYZ")
                sep.name = "_BounceSepXYZ"
                sep.location = (-360, -260)

                mr = nt.nodes.new("ShaderNodeMapRange")
                mr.name = "_BounceMapRange"
                mr.location = (-160, -260)
                mr.clamp = True
                mr.inputs["From Min"].default_value = -0.35
                mr.inputs["From Max"].default_value = 0.75
                mr.inputs["To Min"].default_value = 0.0
                mr.inputs["To Max"].default_value = 1.0

                ramp = nt.nodes.new("ShaderNodeValToRGB")
                ramp.name = "_BounceRamp"
                ramp.location = (40, -260)
                cr = ramp.color_ramp
                cr.elements[0].position = 0.0
                cr.elements[0].color = (0.30, 0.28, 0.24, 1.0)   # rebote calido de suelo/arena
                cr.elements[1].position = 1.0
                cr.elements[1].color = (0.36, 0.46, 0.62, 1.0)   # cielo difuso equilibrado
                e_mid = cr.elements.new(0.36)
                e_mid.color = (0.56, 0.60, 0.65, 1.0)            # horizonte costero natural

                bg_b = nt.nodes.new("ShaderNodeBackground")
                bg_b.name = "_BounceBG"
                bg_b.location = (320, -220)
                bg_b.inputs["Strength"].default_value = 0.78

                mix_s = nt.nodes.new("ShaderNodeMixShader")
                mix_s.name = "_BounceMixShader"
                mix_s.location = (560, 80)

                nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
                nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
                nt.links.new(mr.outputs["Result"], ramp.inputs["Fac"])
                nt.links.new(ramp.outputs["Color"], bg_b.inputs["Color"])
                # Fac = Is Diffuse Ray:
                #   0 -> orig_socket (Camara + Reflejos Glossy de oceano, Booster y acero!)
                #   1 -> bg_b (Luz difusa ambiental en sombras, nunca negro/azul aplastado!)
                nt.links.new(lp.outputs["Is Diffuse Ray"], mix_s.inputs["Fac"])
                nt.links.new(orig_socket, mix_s.inputs[1])
                nt.links.new(bg_b.outputs["Background"], mix_s.inputs[2])
                nt.links.new(mix_s.outputs["Shader"], out.inputs["Surface"])

    # Color Management natural equilibrado
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = -0.10


def ensure_daylight_for_preview(scene, add_ground=False):
    """Anade sol, cielo costero calibrado con rebote Light Path y suelo neutro en memoria para assets sueltos."""
    has_sun = any(o.type == "LIGHT" and o.data.type == "SUN" for o in bpy.data.objects)
    if not has_sun:
        sd = bpy.data.lights.new("_TmpPreviewSun", type="SUN")
        sd.energy = 3.4
        sd.color = (1.0, 0.96, 0.90)
        sd.angle = math.radians(1.5)
        so = bpy.data.objects.new("_TmpPreviewSun", sd)
        scene.collection.objects.link(so)
        so.rotation_euler = (math.radians(52.0), math.radians(14.0), math.radians(-132.0))

    if scene.world is None:
        w = bpy.data.worlds.new("_TmpPreviewWorld")
        scene.world = w
    w = scene.world
    w.use_nodes = True
    nt = w.node_tree
    if not any(n.type in ("TEX_SKY", "VALTORGB") for n in nt.nodes):
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputWorld")
        bg = nt.nodes.new("ShaderNodeBackground")
        bg.inputs["Strength"].default_value = 0.24
        sky = nt.nodes.new("ShaderNodeTexSky")
        try:
            sky.sky_type = "NISHITA"
        except Exception:
            if hasattr(sky, "sky_type"):
                sky.sky_type = "MULTIPLE_SCATTERING"
            bg.inputs["Strength"].default_value = 0.16
        if hasattr(sky, "sun_disc"):
            sky.sun_disc = False
        if hasattr(sky, "sun_elevation"):
            sky.sun_elevation = math.radians(32.0)
        if hasattr(sky, "sun_rotation"):
            sky.sun_rotation = math.radians(135.0)
        if hasattr(sky, "air_density"):
            sky.air_density = 1.15
        if hasattr(sky, "dust_density"):
            sky.dust_density = 0.85
        nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    upgrade_scene_lighting_bounce(scene)

    if add_ground:
        bpy.ops.mesh.primitive_plane_add(size=1200.0, location=(0.0, 0.0, -0.05))
        gnd = bpy.context.active_object
        gnd.name = "_TmpPreviewGround"
        gmat = bpy.data.materials.new("_TmpPreviewGroundMat")
        build_weathered_concrete_shader(
            gmat,
            col_dark=(0.24, 0.236, 0.228),
            col_light=(0.33, 0.325, 0.314),
            roughness=0.88,
            bump_strength=0.04,
        )
        gnd.data.materials.append(gmat)


def setup_eevee_fast(scene, w=1280, h=720):
    scene.render.engine = "BLENDER_EEVEE"
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 16
    scene.render.resolution_x = w
    scene.render.resolution_y = h
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = -0.10


def render_aimed_shot(scene, loc, target, lens, out_path, frame=1):
    # Desvincular temporalmente timeline_markers
    saved = [(mk, mk.camera) for mk in scene.timeline_markers]
    for mk, _ in saved:
        mk.camera = None

    cd = bpy.data.cameras.new("_TmpCam")
    cd.lens = float(lens)
    cd.clip_start = 0.2
    cd.clip_end = 15000.0
    co = bpy.data.objects.new("_TmpCam", cd)
    scene.collection.objects.link(co)
    co.location = Vector(loc)
    co.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()

    scene.frame_set(frame)
    scene.camera = co
    bpy.context.view_layer.update()
    scene.render.filepath = out_path
    bpy.ops.render.render(write_still=True)

    bpy.data.objects.remove(co, do_unlink=True)
    bpy.data.cameras.remove(cd)
    for mk, cam in saved:
        mk.camera = cam
    print(f"  [PHOTO OK] {out_path}", flush=True)


def build_contact_sheet_7x3(image_paths, out_path):
    if not image_paths:
        return
    cols, rows = 7, 3
    imgs = []
    w0, h0 = None, None
    for p in image_paths[:cols * rows]:
        im = bpy.data.images.load(p, check_existing=False)
        w, h = im.size[0], im.size[1]
        arr = np.array(im.pixels[:], dtype=np.float32).reshape((h, w, 4))
        bpy.data.images.remove(im)
        arr_small = arr[::2, ::2, :]
        if w0 is None:
            h0, w0 = arr_small.shape[0], arr_small.shape[1]
        imgs.append(arr_small)

    pad = 8
    W = cols * w0 + (cols + 1) * pad
    H = rows * h0 + (rows + 1) * pad
    canvas = np.zeros((H, W, 4), dtype=np.float32)
    canvas[:, :, 0:3] = 0.06
    canvas[:, :, 3] = 1.0

    for idx, arr in enumerate(imgs):
        r = idx // cols
        c = idx % cols
        y_top = H - pad - r * (h0 + pad)
        y_bot = y_top - h0
        x_left = pad + c * (w0 + pad)
        x_right = x_left + w0
        canvas[y_bot:y_top, x_left:x_right, :] = arr

    out_img = bpy.data.images.new("_TmpCS", width=W, height=H, alpha=False)
    out_img.pixels.foreach_set(canvas.ravel())
    out_img.filepath_raw = out_path
    out_img.file_format = "PNG"
    out_img.save()
    bpy.data.images.remove(out_img)
    print(f"  [CONTACT SHEET OK] {out_path} ({W}x{H})", flush=True)


# ==============================================================================
# 4. PROCESAMIENTO DE LOS 9 .BLEND ACTIVOS Y FOTOS DE VERIFICACION
# ==============================================================================
def main():
    os.makedirs(BACKUP_ROOT, exist_ok=True)
    os.makedirs(CAP_DIR, exist_ok=True)

    print("\n" + "=" * 90)
    print("ACTUALIZACION DE MATERIALES METALICOS (ACERO ESTRUCTURAL) — TORRE Y BASE OLM")
    print("=" * 90)

    summary = []
    for path in ACTIVE_TARGETS:
        if not os.path.exists(path):
            print(f"[SKIP] No encontrado: {path}")
            continue

        # 1) Backup seguro (solo si no existe ya un backup previo)
        rel_name = os.path.basename(path)
        bak_path = os.path.join(BACKUP_ROOT, rel_name)
        if not os.path.exists(bak_path):
            shutil.copy2(path, bak_path)

        # 2) Abrir, actualizar materiales (+ iluminacion de rebote en escenas completas), verificar y guardar
        bpy.ops.wm.open_mainfile(filepath=path)
        updated = upgrade_tower_and_olm_materials_in_open_file()
        if rel_name not in ("pad2_tower_v2.blend", "pad2_olm_trench.blend"):
            upgrade_scene_lighting_bounce(bpy.context.scene)
        non_bsdf = [
            m.name for m in bpy.data.materials
            if m.use_nodes and not any(n.type == "BSDF_PRINCIPLED" for n in m.node_tree.nodes)
        ]
        bpy.ops.wm.save_as_mainfile(filepath=path)
        summary.append((rel_name, len(updated), len(non_bsdf)))
        print(f"[UPDATED] {rel_name:42s} | Mats={len(updated):2d} | NonBSDF={len(non_bsdf)} | {updated[:4]}...", flush=True)

        # 3) Capturas de auditoria visual (en memoria despues de guardar!)
        scene = bpy.context.scene
        if rel_name == "pad2_tower_v2.blend":
            ensure_daylight_for_preview(scene, add_ground=True)
            setup_eevee_fast(scene)
            render_aimed_shot(scene, (150.0, -145.0, 68.0), (0.0, 0.0, 72.0), 22.0, os.path.join(CAP_DIR, "01_torre_completa_acero.png"))
            render_aimed_shot(scene, (42.0, -38.0, 26.0), (0.0, 0.0, 22.0), 30.0, os.path.join(CAP_DIR, "01b_torre_detalle_pedestal_escudos.png"))

        elif rel_name == "pad2_olm_trench.blend":
            ensure_daylight_for_preview(scene, add_ground=True)
            setup_eevee_fast(scene)
            render_aimed_shot(scene, (48.0, -44.0, 24.0), (0.0, 0.0, 10.0), 30.0, os.path.join(CAP_DIR, "02_olm_base_acero.png"))

        elif rel_name == "pad2_complex_assembly.blend":
            ensure_daylight_for_preview(scene, add_ground=False)
            setup_eevee_fast(scene)
            render_aimed_shot(scene, (158.0, -142.0, 72.0), (15.0, 0.0, 60.0), 23.0, os.path.join(CAP_DIR, "03_pad2_complejo_acero.png"))

        elif rel_name == "lc39a_florida_booster_stacking.blend":
            setup_eevee_fast(scene)
            pad_root = bpy.data.objects["pad2_complex_assembly_Root"]
            # Fotos heroicas en espacio mundo via pad_root.matrix_world
            mw = pad_root.matrix_world
            render_aimed_shot(
                scene,
                mw @ Vector((145.0, -120.0, 88.0)),
                mw @ Vector((18.0, 0.0, 44.0)),
                24.0,
                os.path.join(CAP_DIR, "04_lc39a_florida_torre_olm_acero.png"),
                frame=600,
            )
            render_aimed_shot(
                scene,
                mw @ Vector((56.0, -26.0, 22.0)),
                mw @ Vector((31.5, 0.0, 17.5)),
                34.0,
                os.path.join(CAP_DIR, "05_lc39a_florida_olm_booster_detalle.png"),
                frame=546,
            )
            render_aimed_shot(
                scene,
                mw @ Vector((22.0, 62.0, 77.0)),
                mw @ Vector((8.9, 31.3, 67.5)),
                28.0,
                os.path.join(CAP_DIR, "06_lc39a_florida_torre_chopsticks_detalle.png"),
                frame=238,
            )

            # Regenerar tambien la hoja de contacto 7x3 + capturas de LC-39A con el nuevo acero!
            os.makedirs(LC39A_CAP_DIR, exist_ok=True)
            markers = sorted(scene.timeline_markers, key=lambda m: m.frame)
            sec_frames = [1] + [s * 30 for s in range(1, 21)]
            sec_paths = []
            for s_idx, fr in enumerate(sec_frames):
                chosen = markers[0].camera
                for mk in markers:
                    if fr >= mk.frame and mk.camera is not None:
                        chosen = mk.camera
                scene.frame_set(fr)
                scene.camera = chosen
                bpy.context.view_layer.update()
                fp = os.path.join(LC39A_CAP_DIR, f"sec_{s_idx:02d}_f{fr:03d}.png")
                scene.render.filepath = fp
                bpy.ops.render.render(write_still=True)
                sec_paths.append(fp)
            cs_out = os.path.join(LC39A_CAP_DIR, "contact_sheet_lc39a_20s_7x3.png")
            build_contact_sheet_7x3(sec_paths, cs_out)
            shutil.copy2(cs_out, os.path.join(CAP_DIR, "07_lc39a_simulacion_acero_7x3.png"))

    print("\n=== RESUMEN FINAL ACTUALIZACION ACERO TORRE Y OLM ===")
    for nm, cnt, nb in summary:
        print(f"  {nm:42s} -> {cnt:2d} materiales acero actualizados (NonBSDF={nb})")
    print(f"Total archivos actualizados: {len(summary)} / {len(ACTIVE_TARGETS)}")
    print(f"Backups guardados en: {BACKUP_ROOT}")
    print(f"Fotos de verificacion en: {CAP_DIR}")
    print("=" * 90 + "\n")


if __name__ == "__main__":
    main()
