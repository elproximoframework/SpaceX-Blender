#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
actualizar_acero_inoxidable_304l.py  (PARTE 1)

Reemplaza el acabado "blanco/mate" (Metallic ~0.50, albedo ~0.60) por un material
procedural realista de acero inoxidable 304L laminado en frío (Metallic 0.92-0.95,
albedo acero plata-grafito realista 0.30-0.44, rugosidad cepillada 0.18-0.33 con
micro-relieve sutil de chapa y cordones de soldadura oscurecidos) en los archivos
fuente de Starship y Super Heavy:
  1. ship_v3_modular.blend
  2. superheavy_v3_modular.blend
  3. superheavy_v3_bare_lift.blend
  4. gigabay.blend (actualiza también los materiales de Ship 40 y Booster 24)

Crea copias de seguridad `*_backup_antes_acero304l.blend` (si no existen) y
genera 3 renders de auditoría EEVEE para verificar el nuevo acero inoxidable.
"""

import math
import os
import re
import shutil
import bpy
from mathutils import Vector

STARBASE_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase"
CAP_DIR = os.path.join(STARBASE_DIR, "capturas_acero_304l")
os.makedirs(CAP_DIR, exist_ok=True)

TARGETS = [
    os.path.join(STARBASE_DIR, "ship_v3_modular.blend"),
    os.path.join(STARBASE_DIR, "superheavy_v3_modular.blend"),
    os.path.join(STARBASE_DIR, "superheavy_v3_bare_lift.blend"),
    os.path.join(STARBASE_DIR, "gigabay.blend"),
]

DOWNSTREAM_TARGETS = [
    os.path.join(STARBASE_DIR, "starship_v3_animacion_montaje_real.blend"),
    os.path.join(STARBASE_DIR, "starbase_production_line_nov2026.blend"),
]


def base_mat_name(name):
    return re.sub(r"\.\d{3}$", "", name)


def build_stainless_304l_shader(mat, col_dark, col_light, metallic=0.94,
                                rgh_min=0.18, rgh_max=0.30, bump_strength=0.025,
                                aniso=0.35, noise_scale=3.5):
    """Construye un shader PBR procedural realista de acero inoxidable 304L laminado en frío."""
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (650, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (320, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Coordenadas de objeto estiradas en Z para grano de laminación circunferencial realista
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-780, 0)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-580, 0)
    mp.inputs["Scale"].default_value = (1.6, 1.6, 12.0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    # Ruido macro (variación tonal de chapa / oil-canning sutil)
    n_macro = nt.nodes.new("ShaderNodeTexNoise")
    n_macro.location = (-360, 180)
    n_macro.inputs["Scale"].default_value = noise_scale
    n_macro.inputs["Detail"].default_value = 6.0
    n_macro.inputs["Roughness"].default_value = 0.55
    nt.links.new(mp.outputs["Vector"], n_macro.inputs["Vector"])

    # Mezcla de Base Color acero inoxidable (sin pasarse a blanco!)
    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = 'RGBA'
    mix_col.location = (20, 220)
    mix_col.inputs["A"].default_value = (*col_dark, 1.0)
    mix_col.inputs["B"].default_value = (*col_light, 1.0)
    nt.links.new(n_macro.outputs["Fac"], mix_col.inputs["Factor"])
    nt.links.new(mix_col.outputs["Result"], bsdf.inputs["Base Color"])

    # Ruido fino para variación de rugosidad metálica cepillada
    n_fine = nt.nodes.new("ShaderNodeTexNoise")
    n_fine.location = (-360, -80)
    n_fine.inputs["Scale"].default_value = noise_scale * 7.5
    n_fine.inputs["Detail"].default_value = 8.0
    n_fine.inputs["Roughness"].default_value = 0.62
    nt.links.new(mp.outputs["Vector"], n_fine.inputs["Vector"])

    mr_rgh = nt.nodes.new("ShaderNodeMapRange")
    mr_rgh.location = (20, -40)
    mr_rgh.inputs["From Min"].default_value = 0.25
    mr_rgh.inputs["From Max"].default_value = 0.78
    mr_rgh.inputs["To Min"].default_value = rgh_min
    mr_rgh.inputs["To Max"].default_value = rgh_max
    nt.links.new(n_fine.outputs["Fac"], mr_rgh.inputs["Value"])
    nt.links.new(mr_rgh.outputs["Result"], bsdf.inputs["Roughness"])

    # Micro-relieve muy sutil de chapa laminada en frío
    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (60, -260)
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.008
    nt.links.new(n_macro.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    # Parámetros metálicos reales
    bsdf.inputs["Metallic"].default_value = metallic
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.65
    if "Anisotropic" in bsdf.inputs:
        bsdf.inputs["Anisotropic"].default_value = aniso
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.08
        bsdf.inputs["Coat Roughness"].default_value = 0.16

    # Color de viewport (Solid mode) también en gris acero metálico, nunca blanco
    mat.diffuse_color = (*col_light, 1.0)
    mat.metallic = metallic
    mat.roughness = (rgh_min + rgh_max) * 0.5


def build_simple_metal_shader(mat, col_rgb, metallic=0.88, roughness=0.34):
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (300, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (0, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = (*col_rgb, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    mat.diffuse_color = (*col_rgb, 1.0)
    mat.metallic = metallic
    mat.roughness = roughness


def upgrade_stainless_materials_in_current_file():
    """Actualiza todos los materiales de acero inoxidable de Ship y Booster en la escena abierta."""
    updated = []
    # Identificar qué materiales `Material.007/008/461/506` pertenecen a flaps/puerta PEZ (acero leeward)
    flap_steel_mats = set()
    for obj in bpy.data.objects:
        if obj.type == 'MESH' and any(k in obj.name for k in ("Flap", "Cargo_Door", "PEZ_Door")):
            for slot in obj.material_slots:
                if slot.material and slot.material.name.startswith("Material"):
                    # Solo los materiales claros de acero (no los oscuros/losetas térmicas)
                    bsdf = next((n for n in slot.material.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
                    if bsdf and not bsdf.inputs["Base Color"].is_linked:
                        c = bsdf.inputs["Base Color"].default_value
                        lum = 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
                        if lum > 0.28:
                            flap_steel_mats.add(slot.material)

    for mat in bpy.data.materials:
        bn = base_mat_name(mat.name)
        if bn == "SH_Steel_304L_A":
            build_stainless_304l_shader(
                mat,
                col_dark=(0.16, 0.175, 0.20),
                col_light=(0.25, 0.27, 0.305),
                metallic=0.96, rgh_min=0.13, rgh_max=0.23,
                bump_strength=0.028, aniso=0.45, noise_scale=3.2,
            )
            updated.append(mat.name)
        elif bn == "SH_Steel_304L_B":
            build_stainless_304l_shader(
                mat,
                col_dark=(0.12, 0.135, 0.16),
                col_light=(0.20, 0.22, 0.255),
                metallic=0.95, rgh_min=0.17, rgh_max=0.28,
                bump_strength=0.032, aniso=0.42, noise_scale=3.6,
            )
            updated.append(mat.name)
        elif bn == "SH_Dome_304L":
            build_stainless_304l_shader(
                mat,
                col_dark=(0.14, 0.155, 0.18),
                col_light=(0.22, 0.24, 0.275),
                metallic=0.94, rgh_min=0.16, rgh_max=0.26,
                bump_strength=0.022, aniso=0.30, noise_scale=4.0,
            )
            updated.append(mat.name)
        elif bn == "SH_Raceway_Steel":
            build_stainless_304l_shader(
                mat,
                col_dark=(0.10, 0.115, 0.135),
                col_light=(0.17, 0.19, 0.22),
                metallic=0.94, rgh_min=0.20, rgh_max=0.32,
                bump_strength=0.025, aniso=0.35, noise_scale=4.5,
            )
            updated.append(mat.name)
        elif bn == "SH_Stringer_304L":
            build_simple_metal_shader(mat, (0.14, 0.155, 0.18), metallic=0.90, roughness=0.30)
            updated.append(mat.name)
        elif bn == "SH_Weld_Seam":
            build_simple_metal_shader(mat, (0.06, 0.068, 0.08), metallic=0.86, roughness=0.42)
            updated.append(mat.name)
        elif bn == "SH_Thrust_Puck":
            build_simple_metal_shader(mat, (0.07, 0.08, 0.095), metallic=0.90, roughness=0.32)
            updated.append(mat.name)
        elif bn == "SH_Downcomer_Cryo":
            build_simple_metal_shader(mat, (0.24, 0.26, 0.295), metallic=0.92, roughness=0.22)
            updated.append(mat.name)
        elif bn == "SH_Header_LOX":
            build_simple_metal_shader(mat, (0.22, 0.245, 0.285), metallic=0.92, roughness=0.22)
            updated.append(mat.name)
        elif bn == "SH_TPS_Hex_Tiles":
            # Negro carbono profundo satinado (sin velo blanco de clearcoat)
            nt = mat.node_tree
            bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
            if bsdf:
                bsdf.inputs["Metallic"].default_value = 0.05
                bsdf.inputs["Roughness"].default_value = 0.42
                if "Specular IOR Level" in bsdf.inputs:
                    bsdf.inputs["Specular IOR Level"].default_value = 0.38
                if "Coat Weight" in bsdf.inputs:
                    bsdf.inputs["Coat Weight"].default_value = 0.0
            for n in nt.nodes:
                if n.type == 'HUE_SAT':
                    n.inputs["Value"].default_value = 0.14
            updated.append(mat.name)
        elif mat in flap_steel_mats or bn in ("Material.007", "Material.008", "Material.461"):
            build_stainless_304l_shader(
                mat,
                col_dark=(0.14, 0.155, 0.18),
                col_light=(0.23, 0.25, 0.285),
                metallic=0.95, rgh_min=0.15, rgh_max=0.26,
                bump_strength=0.025, aniso=0.38, noise_scale=4.0,
            )
            updated.append(f"{mat.name}(flap_steel)")

    return updated


def setup_studio_env_for_audit():
    """Configura un entorno cielo/horizonte limpio temporal solo para las capturas de auditoría."""
    scene = bpy.context.scene
    w = scene.world
    if w is None:
        w = bpy.data.worlds.new("_AuditWorld")
        scene.world = w
    nt = w.node_tree
    # Si el world es plano gris sin cielo, añadir un sky temporal para reflejos metálicos realistas
    has_sky = any(n.type == 'TEX_SKY' for n in nt.nodes)
    if not has_sky:
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputWorld")
        bg = nt.nodes.new("ShaderNodeBackground")
        sky = nt.nodes.new("ShaderNodeTexSky")
        sky.sky_type = 'MULTIPLE_SCATTERING'
        sky.sun_elevation = math.radians(28.0)
        sky.sun_rotation = math.radians(40.0)
        bg.inputs["Strength"].default_value = 0.65
        nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def render_audit(filepath, cam_loc, target_loc, lens=38.0):
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.filepath = filepath
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 32

    cam_d = bpy.data.cameras.new("_AuditSteelCam")
    cam_d.lens = lens
    cam_d.clip_end = 2000.0
    cam_o = bpy.data.objects.new("_AuditSteelCam", cam_d)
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


def deduplicate_dot_materials():
    remapped = 0
    for ob in bpy.data.objects:
        if ob.type != 'MESH' or not ob.data:
            continue
        for idx, mat in enumerate(ob.data.materials):
            if mat is None:
                continue
            m = re.match(r"^(.+)\.\d{3}$", mat.name)
            if m:
                base = bpy.data.materials.get(m.group(1))
                if base is not None:
                    ob.data.materials[idx] = base
                    remapped += 1
    removed = 0
    for mat in list(bpy.data.materials):
        if re.match(r"^.+\.\d{3}$", mat.name) and mat.users == 0:
            bpy.data.materials.remove(mat)
            removed += 1
    return remapped, removed


def main():
    import sys
    downstream_only = "--downstream-only" in sys.argv
    run_list = DOWNSTREAM_TARGETS if downstream_only else (TARGETS + DOWNSTREAM_TARGETS)
    print("=" * 78)
    print(f"ACTUALIZANDO ACERO INOXIDABLE 304L ({len(run_list)} archivos | downstream_only={downstream_only})")
    print("=" * 78)

    for path in run_list:
        if not os.path.isfile(path):
            print(f"[SKIP] No existe: {path}")
            continue
        bak = path.replace(".blend", "_backup_antes_acero304l.blend")
        if not os.path.exists(bak):
            shutil.copy2(path, bak)
            print(f"\n[BACKUP] {bak}")
        else:
            print(f"\n[BACKUP] Conservado: {bak}")

        bpy.ops.wm.open_mainfile(filepath=path)
        bpy.context.scene.frame_set(1)
        remapped, removed = deduplicate_dot_materials()
        upd = upgrade_stainless_materials_in_current_file()
        print(f"[UPDATED] {os.path.basename(path)} -> {len(upd)} mats, dedup={remapped}/{removed}")
        bpy.ops.wm.save_as_mainfile(filepath=path)
        print(f"[SAVED]   {path}")

        # Renders de auditoría para Ship y Booster (sin alterar el world guardado)
        bn = os.path.basename(path)
        if bn == "ship_v3_modular.blend":
            setup_studio_env_for_audit()
            render_audit(
                os.path.join(CAP_DIR, "01_ship_v3_acero_304l_leeward.png"),
                cam_loc=(32.0, 48.0, 28.0),
                target_loc=(0.0, 0.0, 26.0),
                lens=38.0,
            )
            render_audit(
                os.path.join(CAP_DIR, "02_ship_v3_acero_304l_windward_tps.png"),
                cam_loc=(30.0, -48.0, 28.0),
                target_loc=(0.0, 0.0, 26.0),
                lens=38.0,
            )
        elif bn == "superheavy_v3_modular.blend":
            setup_studio_env_for_audit()
            render_audit(
                os.path.join(CAP_DIR, "03_superheavy_v3_acero_304l.png"),
                cam_loc=(44.0, -58.0, 38.0),
                target_loc=(0.0, 0.0, 36.0),
                lens=36.0,
            )

    print("\n" + "=" * 78)
    print("PARTE 1 COMPLETADA.")
    print("=" * 78)


if __name__ == "__main__":
    main()
