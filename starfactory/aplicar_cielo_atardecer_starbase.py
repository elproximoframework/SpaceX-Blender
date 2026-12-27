#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
aplicar_cielo_atardecer_starbase.py

Aplica un cielo procedural realista de atardecer/crepúsculo en Starbase (azul crepuscular
arriba, resplandor dorado-coral en el horizonte y nubes cirroestratos iluminadas en naranja
y melocotón, replicando la fotografía de referencia entre Mega Bay 1 y Mega Bay 2) tanto en:
  1. Starfactory_SpaceX.blend
  2. Masseys_SpaceX.blend

También ajusta la luz solar principal a ángulo bajo de hora dorada (manteniendo sombras
solo en el Sol para evitar `Shadow buffer full`) y genera capturas de auditoría EEVEE,
incluyendo el mismo contrapicado entre Mega Bay 1 y Mega Bay 2 de la foto de referencia.
"""

import math
import os
import bpy
from mathutils import Vector

SF_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starfactory"
SF_BLEND = os.path.join(SF_DIR, "Starfactory_SpaceX.blend")
SF_CAP_DIR = os.path.join(SF_DIR, "capturas_flota_dic2026")

MS_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\masseys"
MS_BLEND = os.path.join(MS_DIR, "Masseys_SpaceX.blend")
MS_CAP_DIR = os.path.join(MS_DIR, "capturas_ship43_dic2026")


def hex_lin(h):
    h = h.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    def s2l(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (s2l(r), s2l(g), s2l(b), 1.0)


def build_sunset_twilight_world(world_name="Starbase_Sunset_Twilight", sun_az_deg=142.0, strength=1.15):
    """
    Construye un shader World procedural de atardecer/crepúsculo en Starbase:
      - Cénit azul crepuscular frío (#2B4C78 -> #5680B0)
      - Banda de horizonte cálida melocotón-dorado (#FFE0A8 -> #FF934F) concentrada hacia `sun_az_deg`
      - Nubes altas estiradas (cirros/altocúmulos) teñidas en naranja coral vivo (#FF7A38 / #FFB670)
        en la zona del atardecer y azul-violeta suave en la periferia.
      - Hemisferio inferior costero oscuro para reflejos realistas en acero inoxidable 304L.
    """
    w = bpy.data.worlds.get(world_name) or bpy.data.worlds.new(world_name)
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    out.location = (1350, 0)
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.location = (1100, 0)
    bg.inputs["Strength"].default_value = strength
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Dirección del rayo en mundo (Generated en World = vector dirección normalizado)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-1300, 0)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-1080, 120)
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])

    # 1. GRADIENTE BASE DEL CIELO POR ELEVACIÓN Z (suelo -> horizonte dorado -> crepúsculo azul)
    z_clamp = nt.nodes.new("ShaderNodeMapRange")
    z_clamp.location = (-840, 320)
    z_clamp.clamp = True
    z_clamp.inputs["From Min"].default_value = -0.04
    z_clamp.inputs["From Max"].default_value = 0.72
    nt.links.new(sep.outputs["Z"], z_clamp.inputs["Value"])

    ramp_sky = nt.nodes.new("ShaderNodeValToRGB")
    ramp_sky.location = (-560, 360)
    cr = ramp_sky.color_ramp
    cr.interpolation = 'B_SPLINE'
    cr.elements[0].position = 0.00; cr.elements[0].color = hex_lin("#222A36")  # suelo oscuro bajo horizonte
    cr.elements[1].position = 0.06; cr.elements[1].color = hex_lin("#F6CFA2")  # horizonte crema cálido
    e2 = cr.elements.new(0.14); e2.color = hex_lin("#E8A78B")                  # transición melocotón-rosa
    e3 = cr.elements.new(0.28); e3.color = hex_lin("#8AA4C2")                  # cielo medio azul-lavanda
    e4 = cr.elements.new(0.54); e4.color = hex_lin("#4F78A8")                  # azul crepuscular
    e5 = cr.elements.new(1.00); e5.color = hex_lin("#27466E")                  # azul cénit profundo
    nt.links.new(z_clamp.outputs["Result"], ramp_sky.inputs["Fac"])

    # 2. RESPLANDOR DIRECCIONAL DEL ATARDECER (hacia sun_az_deg, detrás de las Megabays!)
    az = math.radians(sun_az_deg)
    sun_dir = Vector((math.cos(az), math.sin(az), 0.14)).normalized()

    dot_sun = nt.nodes.new("ShaderNodeVectorMath")
    dot_sun.operation = 'DOT_PRODUCT'
    dot_sun.location = (-840, 20)
    dot_sun.inputs[1].default_value = (sun_dir.x, sun_dir.y, sun_dir.z)
    nt.links.new(tc.outputs["Generated"], dot_sun.inputs[0])

    sun_glow_fac = nt.nodes.new("ShaderNodeMapRange")
    sun_glow_fac.location = (-600, 40)
    sun_glow_fac.clamp = True
    sun_glow_fac.inputs["From Min"].default_value = 0.30
    sun_glow_fac.inputs["From Max"].default_value = 0.98
    sun_glow_fac.inputs["To Min"].default_value = 0.0
    sun_glow_fac.inputs["To Max"].default_value = 1.0
    nt.links.new(dot_sun.outputs["Value"], sun_glow_fac.inputs["Value"])

    # Limitar el resplandor cálido a elevaciones bajas-medias (z in [0, 0.48])
    z_band = nt.nodes.new("ShaderNodeMapRange")
    z_band.location = (-600, -180)
    z_band.clamp = True
    z_band.inputs["From Min"].default_value = 0.00
    z_band.inputs["From Max"].default_value = 0.45
    z_band.inputs["To Min"].default_value = 1.0
    z_band.inputs["To Max"].default_value = 0.0
    nt.links.new(sep.outputs["Z"], z_band.inputs["Value"])

    z_above = nt.nodes.new("ShaderNodeMapRange")
    z_above.location = (-600, -380)
    z_above.clamp = True
    z_above.inputs["From Min"].default_value = -0.01
    z_above.inputs["From Max"].default_value = 0.03
    nt.links.new(sep.outputs["Z"], z_above.inputs["Value"])

    glow_mask1 = nt.nodes.new("ShaderNodeMath")
    glow_mask1.operation = 'MULTIPLY'
    glow_mask1.location = (-360, -40)
    nt.links.new(sun_glow_fac.outputs["Result"], glow_mask1.inputs[0])
    nt.links.new(z_band.outputs["Result"], glow_mask1.inputs[1])

    glow_mask = nt.nodes.new("ShaderNodeMath")
    glow_mask.operation = 'MULTIPLY'
    glow_mask.location = (-160, -40)
    nt.links.new(glow_mask1.outputs["Value"], glow_mask.inputs[0])
    nt.links.new(z_above.outputs["Result"], glow_mask.inputs[1])

    # Color del resplandor dorado-naranja del horizonte
    ramp_glow = nt.nodes.new("ShaderNodeValToRGB")
    ramp_glow.location = (-160, 180)
    rg = ramp_glow.color_ramp
    rg.elements[0].position = 0.00; rg.elements[0].color = hex_lin("#F2956B")
    rg.elements[1].position = 0.55; rg.elements[1].color = hex_lin("#FFAA58")
    eg = rg.elements.new(1.00); eg.color = hex_lin("#FFE6B4")
    nt.links.new(glow_mask.outputs["Value"], ramp_glow.inputs["Fac"])

    mix_sky_glow = nt.nodes.new("ShaderNodeMix")
    mix_sky_glow.data_type = 'RGBA'
    mix_sky_glow.location = (120, 280)
    nt.links.new(glow_mask.outputs["Value"], mix_sky_glow.inputs["Factor"])
    nt.links.new(ramp_sky.outputs["Color"], mix_sky_glow.inputs["A"])
    nt.links.new(ramp_glow.outputs["Color"], mix_sky_glow.inputs["B"])

    # 3. NUBES PROCEDURALES DE ATARDECER PROYECTADAS EN PLANO CELESTE (x/(z+0.14), y/(z+0.14))
    z_denom = nt.nodes.new("ShaderNodeMath")
    z_denom.operation = 'ADD'
    z_denom.location = (-840, -560)
    z_denom.inputs[1].default_value = 0.14
    nt.links.new(sep.outputs["Z"], z_denom.inputs[0])

    z_denom_safe = nt.nodes.new("ShaderNodeMath")
    z_denom_safe.operation = 'MAXIMUM'
    z_denom_safe.location = (-660, -560)
    z_denom_safe.inputs[1].default_value = 0.08
    nt.links.new(z_denom.outputs["Value"], z_denom_safe.inputs[0])

    div_x = nt.nodes.new("ShaderNodeMath")
    div_x.operation = 'DIVIDE'
    div_x.location = (-460, -500)
    nt.links.new(sep.outputs["X"], div_x.inputs[0])
    nt.links.new(z_denom_safe.outputs["Value"], div_x.inputs[1])

    div_y = nt.nodes.new("ShaderNodeMath")
    div_y.operation = 'DIVIDE'
    div_y.location = (-460, -680)
    nt.links.new(sep.outputs["Y"], div_y.inputs[0])
    nt.links.new(z_denom_safe.outputs["Value"], div_y.inputs[1])

    comb_uv = nt.nodes.new("ShaderNodeCombineXYZ")
    comb_uv.location = (-260, -580)
    nt.links.new(div_x.outputs["Value"], comb_uv.inputs["X"])
    nt.links.new(div_y.outputs["Value"], comb_uv.inputs["Y"])

    # Estirar y rotar las nubes en diagonal para replicar los cirros alargados de la foto
    mp_cl = nt.nodes.new("ShaderNodeMapping")
    mp_cl.location = (-80, -580)
    mp_cl.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(32.0))
    mp_cl.inputs["Scale"].default_value = (0.38, 1.05, 1.0)
    mp_cl.inputs["Location"].default_value = (1.4, -0.8, 0.0)
    nt.links.new(comb_uv.outputs["Vector"], mp_cl.inputs["Vector"])

    # Nubes principales (bandas suaves con detalle fibroso)
    n_cl1 = nt.nodes.new("ShaderNodeTexNoise")
    n_cl1.location = (140, -520)
    n_cl1.inputs["Scale"].default_value = 1.65
    n_cl1.inputs["Detail"].default_value = 9.0
    n_cl1.inputs["Roughness"].default_value = 0.62
    n_cl1.inputs["Distortion"].default_value = 0.35
    nt.links.new(mp_cl.outputs["Vector"], n_cl1.inputs["Vector"])

    # Detalle de jirones/cirros finos
    n_cl2 = nt.nodes.new("ShaderNodeTexNoise")
    n_cl2.location = (140, -760)
    n_cl2.inputs["Scale"].default_value = 4.2
    n_cl2.inputs["Detail"].default_value = 7.0
    n_cl2.inputs["Roughness"].default_value = 0.68
    nt.links.new(mp_cl.outputs["Vector"], n_cl2.inputs["Vector"])

    cl_blend = nt.nodes.new("ShaderNodeMath")
    cl_blend.operation = 'MULTIPLY_ADD'
    cl_blend.location = (350, -580)
    cl_blend.inputs[1].default_value = 0.72
    nt.links.new(n_cl1.outputs["Fac"], cl_blend.inputs[0])

    cl_fine_mul = nt.nodes.new("ShaderNodeMath")
    cl_fine_mul.operation = 'MULTIPLY'
    cl_fine_mul.location = (350, -760)
    cl_fine_mul.inputs[1].default_value = 0.28
    nt.links.new(n_cl2.outputs["Fac"], cl_fine_mul.inputs[0])
    nt.links.new(cl_fine_mul.outputs["Value"], cl_blend.inputs[2])

    # Densidad de nube (recorte suave para dejar cielo azul visible entre nubes)
    cl_dens = nt.nodes.new("ShaderNodeMapRange")
    cl_dens.location = (540, -540)
    cl_dens.clamp = True
    cl_dens.inputs["From Min"].default_value = 0.43
    cl_dens.inputs["From Max"].default_value = 0.74
    cl_dens.inputs["To Min"].default_value = 0.0
    cl_dens.inputs["To Max"].default_value = 0.88
    nt.links.new(cl_blend.outputs["Value"], cl_dens.inputs["Value"])

    # Máscara vertical para que las nubes desaparezcan suavemente en el horizonte (z < 0.02)
    cl_zmask = nt.nodes.new("ShaderNodeMapRange")
    cl_zmask.location = (540, -320)
    cl_zmask.clamp = True
    cl_zmask.inputs["From Min"].default_value = 0.015
    cl_zmask.inputs["From Max"].default_value = 0.08
    nt.links.new(sep.outputs["Z"], cl_zmask.inputs["Value"])

    cl_alpha = nt.nodes.new("ShaderNodeMath")
    cl_alpha.operation = 'MULTIPLY'
    cl_alpha.location = (740, -420)
    nt.links.new(cl_dens.outputs["Result"], cl_alpha.inputs[0])
    nt.links.new(cl_zmask.outputs["Result"], cl_alpha.inputs[1])

    # Color de las nubes según proximidad al atardecer:
    # cerca del sol -> naranja coral/dorado intenso (#FF7A3A / #FFC074); lejos -> rosa-lavanda y gris azulado
    cl_sun_t = nt.nodes.new("ShaderNodeMapRange")
    cl_sun_t.location = (340, -240)
    cl_sun_t.clamp = True
    cl_sun_t.inputs["From Min"].default_value = -0.10
    cl_sun_t.inputs["From Max"].default_value = 0.92
    nt.links.new(dot_sun.outputs["Value"], cl_sun_t.inputs["Value"])

    ramp_cl_col = nt.nodes.new("ShaderNodeValToRGB")
    ramp_cl_col.location = (560, -100)
    rc = ramp_cl_col.color_ramp
    rc.interpolation = 'B_SPLINE'
    rc.elements[0].position = 0.00; rc.elements[0].color = hex_lin("#586A82")  # nube fría en sombra crepuscular
    rc.elements[1].position = 0.42; rc.elements[1].color = hex_lin("#D89990")  # rosa-salmón intermedio
    ec2 = rc.elements.new(0.72); ec2.color = hex_lin("#FF823F")                # naranja coral encendido (foto!)
    ec3 = rc.elements.new(0.95); ec3.color = hex_lin("#FFD48E")                # borde oro-crema brillante
    nt.links.new(cl_sun_t.outputs["Result"], ramp_cl_col.inputs["Fac"])

    # Mezcla final: cielo + nubes encendidas del atardecer
    mix_final = nt.nodes.new("ShaderNodeMix")
    mix_final.data_type = 'RGBA'
    mix_final.location = (900, 120)
    nt.links.new(cl_alpha.outputs["Value"], mix_final.inputs["Factor"])
    nt.links.new(mix_sky_glow.outputs["Result"], mix_final.inputs["A"])
    nt.links.new(ramp_cl_col.outputs["Color"], mix_final.inputs["B"])

    nt.links.new(mix_final.outputs["Result"], bg.inputs["Color"])
    return w


def adjust_sunset_lighting_and_cm(sun_az_deg=142.0, sun_elev_deg=11.0, sun_energy=2.2):
    scene = bpy.context.scene
    # Color management AgX con buen contraste cinematográfico
    try:
        scene.view_settings.view_transform = 'AgX'
        scene.view_settings.look = 'AgX - Medium High Contrast'
        scene.view_settings.exposure = 0.15
    except Exception:
        pass

    # Ajustar la luz solar principal a luz rasante de atardecer (única luz con sombra)
    for o in bpy.data.objects:
        if o.type == 'LIGHT':
            if o.data.type == 'SUN':
                o.data.use_shadow = True
                o.data.energy = sun_energy
                o.data.color = (1.0, 0.76, 0.52)  # luz dorada cálida de puesta de sol
                o.data.angle = math.radians(2.5)
                # Orientar el sol viniendo desde sun_az_deg a elevación sun_elev_deg
                az = math.radians(sun_az_deg)
                el = math.radians(sun_elev_deg)
                # Vector que apunta DESDE el sol hacia el origen
                d = Vector((-math.cos(el) * math.cos(az), -math.cos(el) * math.sin(az), -math.sin(el)))
                o.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
            else:
                o.data.use_shadow = False


def render_shot(filepath, cam_loc, target_loc, lens=24.0, res=(1280, 720)):
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = res[0]
    scene.render.resolution_y = res[1]
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.filepath = filepath
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 32

    cam_d = bpy.data.cameras.new("_SunsetCam")
    cam_d.lens = lens
    cam_d.clip_start = 0.2
    cam_d.clip_end = 15000.0
    cam_o = bpy.data.objects.new("_SunsetCam", cam_d)
    scene.collection.objects.link(cam_o)
    cam_o.location = Vector(cam_loc)
    cam_o.rotation_euler = (Vector(target_loc) - Vector(cam_loc)).to_track_quat('-Z', 'Y').to_euler()
    prev = scene.camera
    scene.camera = cam_o
    bpy.context.view_layer.update()
    bpy.ops.render.render(write_still=True)
    scene.camera = prev
    bpy.data.objects.remove(cam_o, do_unlink=True)
    bpy.data.cameras.remove(cam_d)
    print(f"  [RENDER OK] {filepath}")


def main():
    # 1. STARFACTORY_SPACEX.BLEND (sol hacia NW 145 deg -> exactamente entre Mega Bay 1 y Mega Bay 2!)
    print("=" * 78)
    print("APLICANDO CIELO ATARDECER STARBASE EN Starfactory_SpaceX.blend")
    print("=" * 78)
    bpy.ops.wm.open_mainfile(filepath=SF_BLEND)
    bpy.context.scene.frame_set(1)
    w_sf = build_sunset_twilight_world("Starbase_Sunset_Twilight", sun_az_deg=142.0, strength=1.15)
    bpy.context.scene.world = w_sf
    adjust_sunset_lighting_and_cm(sun_az_deg=142.0, sun_elev_deg=11.0, sun_energy=2.2)
    bpy.ops.wm.save_as_mainfile(filepath=SF_BLEND)
    print(f"[SAVED] {SF_BLEND}")

    os.makedirs(SF_CAP_DIR, exist_ok=True)
    # Contrapicado dramático desde el patio entre Mega Bay 1 y Mega Bay 2 mirando hacia el cielo atardecer (como foto!)
    render_shot(
        os.path.join(SF_CAP_DIR, "07_megabays_atardecer_contrapicado.png"),
        cam_loc=(-136.0, 42.0, 5.5),
        target_loc=(-162.0, 92.0, 44.0),
        lens=20.0,
    )
    # Vista exterior amplia Megabays + Gigabay con cielo de atardecer
    render_shot(
        os.path.join(SF_CAP_DIR, "08_campus_megabays_gigabay_atardecer.png"),
        cam_loc=(-78.0, 12.0, 26.0),
        target_loc=(-168.0, 74.0, 36.0),
        lens=22.0,
    )

    # 2. MASSEYS_SPACEX.BLEND (sol hacia W-SW 225 deg -> detrás del Static Fire Stand y Río Grande!)
    print("\n" + "=" * 78)
    print("APLICANDO CIELO ATARDECER STARBASE EN Masseys_SpaceX.blend")
    print("=" * 78)
    bpy.ops.wm.open_mainfile(filepath=MS_BLEND)
    bpy.context.scene.frame_set(1)
    w_ms = build_sunset_twilight_world("Masseys_Sunset_Twilight", sun_az_deg=218.0, strength=1.10)
    bpy.context.scene.world = w_ms
    adjust_sunset_lighting_and_cm(sun_az_deg=218.0, sun_elev_deg=11.0, sun_energy=2.2)
    bpy.ops.wm.save_as_mainfile(filepath=MS_BLEND)
    print(f"[SAVED] {MS_BLEND}")

    os.makedirs(MS_CAP_DIR, exist_ok=True)
    render_shot(
        os.path.join(MS_CAP_DIR, "04_masseys_ship43_atardecer.png"),
        cam_loc=(-22.0, -96.0, 14.0),
        target_loc=(-71.4, -138.2, 34.0),
        lens=24.0,
    )

    print("\n" + "=" * 78)
    print("CIELO DE ATARDECER APLICADO Y VERIFICADO EN AMBAS ESCENAS.")
    print("=" * 78)


if __name__ == "__main__":
    main()
