#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
env_photoreal_kit.py
====================
Libreria compartida de fotorrealismo para EEVEE (Blender 5.1 Raytracing) y Cycles:
  - Carga de mapas PBR 2K (CC0 PolyHaven) con proyeccion triplanar BOX anti-tiling
  - Cielo HDRI Pure Sky sincronizado con luz solar unica + Perspectiva Aerea (Mist Pass)
  - Materiales PBR fisicamente correctos: agua (Metallic=0), hormigon industrial sin
    cuadricula artificial, asfalto desgastado, terrenos costeros/calizos, fachadas
    corrugadas con Ambient Occlusion en zocalos, vidrios arquitectonicos y pintura auto.
  - Generadores de activos 3D instanciables:
      * Arboles reales de Florida (Slash Pine, Live Oak/Scrub, Sabal Palm, Saw Palmetto/Juncos)
      * Distribucion masiva eficiente via Geometry Nodes (Instance on Points / Poisson)
      * Flota de 6 vehiculos realistas (Sedan, SUV, Pickup F-150, Van, Cybertruck Pro, Semitrailer)
      * Grua movil telescopica Liebherr LTM y Grua crawler de celosia Liebherr LR/Manitowoc
      * Contenedores ISO corrugados 3D, cargas con lonas plegadas, barreras New Jersey reales,
        torres de iluminacion, unidades HVAC y detalles de fachada.
"""

import json
import math
import os
import random
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler

TEX_ROOT = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\textures_pbr"
MANIFEST_PATH = os.path.join(TEX_ROOT, "pbr_manifest.json")

_MANIFEST_CACHE = None


def load_manifest():
    global _MANIFEST_CACHE
    if _MANIFEST_CACHE is None:
        if os.path.exists(MANIFEST_PATH):
            with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
                _MANIFEST_CACHE = json.load(f)
        else:
            _MANIFEST_CACHE = {"textures": {}, "hdris": {}, "foliage": {}}
    return _MANIFEST_CACHE


def hex_lin(h):
    h = h.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    def s2l(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (s2l(r), s2l(g), s2l(b), 1.0)


def load_img(path, colorspace="sRGB"):
    if not path or not os.path.exists(path):
        return None
    norm_p = os.path.abspath(path)
    for img in bpy.data.images:
        if img.filepath and os.path.abspath(bpy.path.abspath(img.filepath)) == norm_p:
            try:
                img.colorspace_settings.name = colorspace
            except Exception:
                pass
            return img
    img = bpy.data.images.load(norm_p, check_existing=True)
    try:
        img.colorspace_settings.name = colorspace
    except Exception:
        pass
    return img


def ensure_collection(name, parent=None):
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        if parent is None:
            bpy.context.scene.collection.children.link(col)
        else:
            parent.children.link(col)
    return col


def pack_all_external_images():
    """Empaqueta las texturas descargadas dentro del .blend para portabilidad 100%."""
    for img in bpy.data.images:
        if img.source == "FILE" and not img.packed_file:
            try:
                img.pack()
            except Exception:
                pass


# ==============================================================================
# 1. CONFIGURACION EEVEE 5.1 RAYTRACING + CIELO HDRI + PERSPECTIVA AEREA (MIST)
# ==============================================================================
def configure_eevee_photoreal(scene, render_samples=48, viewport_samples=24):
    """Configura Blender 5.1 EEVEE con Raytracing GI/Reflejos, sombras nitidas y AgX."""
    scene.render.engine = "BLENDER_EEVEE"
    eevee = scene.eevee
    if hasattr(eevee, "taa_render_samples"):
        eevee.taa_render_samples = render_samples
    if hasattr(eevee, "taa_samples"):
        eevee.taa_samples = viewport_samples
    if hasattr(eevee, "use_raytracing"):
        eevee.use_raytracing = True
    if hasattr(eevee, "ray_tracing_method"):
        try:
            eevee.ray_tracing_method = "SCREEN"
        except Exception:
            pass
    if hasattr(eevee, "ray_tracing_options"):
        rto = eevee.ray_tracing_options
        if hasattr(rto, "resolution_scale"):
            try:
                rto.resolution_scale = "2"
            except Exception:
                pass
        if hasattr(rto, "trace_max_roughness"):
            rto.trace_max_roughness = 0.65
        if hasattr(rto, "use_denoise"):
            rto.use_denoise = True
    if hasattr(eevee, "use_shadows"):
        eevee.use_shadows = True
    if hasattr(eevee, "shadow_ray_count"):
        eevee.shadow_ray_count = 2
    if hasattr(eevee, "shadow_step_count"):
        eevee.shadow_step_count = 8
    if hasattr(eevee, "shadow_resolution_scale"):
        eevee.shadow_resolution_scale = 1.0
    if hasattr(eevee, "use_shadow_jitter_viewport"):
        eevee.use_shadow_jitter_viewport = True
    if hasattr(eevee, "gtao_distance"):
        eevee.gtao_distance = 1.8

    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass


def setup_photoreal_sky_and_mist(
    scene,
    world_name="Photoreal_Coastal_World",
    hdri_key="sky_florida_partly_cloudy",
    sun_azimuth_deg=-125.0,
    sun_elev_deg=34.0,
    sun_energy=4.2,
    hdri_strength=1.05,
    hdri_rot_z_deg=0.0,
    exposure=-0.35,
    mist_start=260.0,
    mist_depth=3600.0,
    mist_strength=0.40,
    mist_color_hex="#BCD3E6",
    sun_col_name=None,
):
    """
    Cielo HDRI 2K Pure Sky real (nubes fotograficas en reflejos de agua/acero/cristal)
    + Sol direccional unico sincronizado + Perspectiva Aerea via Mist Pass en Compositor.
    """
    manifest = load_manifest()
    hdri_path = manifest.get("hdris", {}).get(hdri_key)

    w = bpy.data.worlds.get(world_name) or bpy.data.worlds.new(world_name)
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld"); out.location = (860, 0)
    bg = nt.nodes.new("ShaderNodeBackground"); bg.location = (560, 120)
    bg.inputs["Strength"].default_value = hdri_strength

    # Para rayos de camara usamos el HDRI limpio; para luz difusa modulamos suavemente
    if hdri_path and os.path.exists(hdri_path):
        tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (-560, 120)
        mp = nt.nodes.new("ShaderNodeMapping"); mp.location = (-340, 120)
        mp.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(hdri_rot_z_deg))
        nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])

        env = nt.nodes.new("ShaderNodeTexEnvironment"); env.location = (-80, 120)
        env.image = load_img(hdri_path, colorspace="Linear Rec.709" if hdri_path.endswith(".exr") else "sRGB")
        nt.links.new(mp.outputs["Vector"], env.inputs["Vector"])

        # Ligera correccion de saturacion/brillo atmosferico
        hsv = nt.nodes.new("ShaderNodeHueSaturation"); hsv.location = (240, 120)
        hsv.inputs["Saturation"].default_value = 0.94
        hsv.inputs["Value"].default_value = 0.95
        nt.links.new(env.outputs["Color"], hsv.inputs["Color"])
        nt.links.new(hsv.outputs["Color"], bg.inputs["Color"])
    else:
        sky = nt.nodes.new("ShaderNodeTexSky"); sky.location = (180, 120)
        sky.sky_type = "NISHITA"
        sky.sun_disc = False
        sky.sun_elevation = math.radians(sun_elev_deg)
        sky.sun_rotation = math.radians(sun_azimuth_deg)
        sky.air_density = 1.25
        sky.dust_density = 1.35
        sky.ozone_density = 1.2
        nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
        bg.inputs["Strength"].default_value = 0.28

    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    scene.world = w

    # Luz solar unica (eliminar luces SUN duplicadas para evitar sombras dobles)
    for o in list(bpy.data.objects):
        if o.type == "LIGHT" and o.data and o.data.type == "SUN":
            bpy.data.objects.remove(o, do_unlink=True)

    az = math.radians(sun_azimuth_deg)
    el = math.radians(sun_elev_deg)
    sun_dir = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))).normalized()

    ld = bpy.data.lights.new("Photoreal_Sun_Data", type="SUN")
    ld.energy = sun_energy
    ld.angle = math.radians(0.65)
    ld.color = (1.0, 0.955, 0.895)
    sun = bpy.data.objects.new("Photoreal_Sun", ld)
    target_col = ensure_collection(sun_col_name) if sun_col_name else scene.collection
    target_col.objects.link(sun)
    sun.rotation_euler = (-sun_dir).to_track_quat("-Z", "Y").to_euler()

    scene.view_settings.exposure = exposure

    # Configurar Mist Pass (Perspectiva Aerea Costera en Compositor, compatible EEVEE + Cycles)
    try:
        scene.view_layers[0].use_pass_mist = True
        w.mist_settings.start = mist_start
        w.mist_settings.depth = mist_depth
        w.mist_settings.falloff = "QUADRATIC"
        _setup_mist_compositor(scene, mist_strength=mist_strength, mist_color_hex=mist_color_hex)
    except Exception as ex:
        print(f"[WARN] Mist compositor setup skipped: {ex}")

    return w, sun


def _setup_mist_compositor(scene, mist_strength=0.38, mist_color_hex="#BCD3E6"):
    """Monta un compositor limpio Blender 5.1 para anadir perspectiva aerea sutil."""
    # Blender 5.1 usa scene.compositing_node_group o scene.use_nodes/node_tree
    if hasattr(scene, "use_nodes"):
        scene.use_nodes = True
    nt = getattr(scene, "node_tree", None)
    if nt is None and hasattr(scene, "compositing_node_group"):
        ng = scene.compositing_node_group
        if ng is None:
            ng = bpy.data.node_groups.new("Photoreal_Aerial_Mist", "CompositorNodeTree")
            scene.compositing_node_group = ng
        nt = ng
    if nt is None:
        return

    nt.nodes.clear()
    # Asegurar salida del grupo si es CompositorNodeTree 5.1
    if hasattr(nt, "interface"):
        has_img_out = any(
            getattr(item, "in_out", None) == "OUTPUT" and getattr(item, "socket_type", "") == "NodeSocketColor"
            for item in nt.interface.items_tree
        )
        if not has_img_out:
            nt.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")

    rl = nt.nodes.new("CompositorNodeRLayers"); rl.location = (-500, 0)

    # Limitar la neblina al cielo (no doblar el cielo: Mist < 0.995) y suavizar fuerza
    mul = nt.nodes.new("ShaderNodeMath") if "CompositorNodeMath" not in dir(bpy.types) else nt.nodes.new("CompositorNodeMath")
    mul.operation = "MULTIPLY"
    mul.location = (-200, -180)
    mul.inputs[1].default_value = float(mist_strength)

    # Evitar tintar el cielo infinito (donde Mist == 1.0): usar mascara (1 - step(0.995, Mist))
    lt = nt.nodes.new("ShaderNodeMath") if "CompositorNodeMath" not in dir(bpy.types) else nt.nodes.new("CompositorNodeMath")
    lt.operation = "LESS_THAN"
    lt.location = (-200, -340)
    lt.inputs[1].default_value = 0.992

    mul_mask = nt.nodes.new("ShaderNodeMath") if "CompositorNodeMath" not in dir(bpy.types) else nt.nodes.new("CompositorNodeMath")
    mul_mask.operation = "MULTIPLY"
    mul_mask.location = (20, -220)

    mist_out = rl.outputs.get("Mist")
    img_out = rl.outputs.get("Image")
    if mist_out is None or img_out is None:
        return

    nt.links.new(mist_out, mul.inputs[0])
    nt.links.new(mist_out, lt.inputs[0])
    nt.links.new(mul.outputs[0], mul_mask.inputs[0])
    nt.links.new(lt.outputs[0], mul_mask.inputs[1])

    # Nodo Mix RGBA
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.clamp_factor = True
    mix.location = (260, 40)
    mix.inputs[7].default_value = hex_lin(mist_color_hex)
    nt.links.new(mul_mask.outputs[0], mix.inputs["Factor"])
    nt.links.new(img_out, mix.inputs[6])

    # Conectar a Composite o Group Output (Blender 5.1)
    comp = None
    try:
        comp = nt.nodes.new("CompositorNodeComposite")
    except Exception:
        comp = nt.nodes.new("NodeGroupOutput")
    comp.location = (540, 40)
    nt.links.new(mix.outputs[2], comp.inputs[0])


# ==============================================================================
# 2. CONSTRUCTORES DE NODOS Y SHADERS PBR 2K (TRIPLANAR ANTI-TILING + AO)
# ==============================================================================
def _mix_rgba(nt, fac, a, b, blend="MIX", loc=(0, 0)):
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = "RGBA"
    n.blend_type = blend
    n.clamp_factor = True
    n.location = loc
    if isinstance(fac, (int, float)):
        n.inputs["Factor"].default_value = float(fac)
    else:
        nt.links.new(fac, n.inputs["Factor"])
    if isinstance(a, str):
        n.inputs[6].default_value = hex_lin(a)
    elif isinstance(a, tuple):
        n.inputs[6].default_value = a
    else:
        nt.links.new(a, n.inputs[6])
    if isinstance(b, str):
        n.inputs[7].default_value = hex_lin(b)
    elif isinstance(b, tuple):
        n.inputs[7].default_value = b
    else:
        nt.links.new(b, n.inputs[7])
    return n.outputs[2]


def _noise(nt, vec, scale, detail=6.0, rough=0.6, dist=0.0, loc=(0, 0)):
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.location = loc
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough
    if dist > 0.0:
        n.inputs["Distortion"].default_value = dist
    nt.links.new(vec, n.inputs["Vector"])
    return n.outputs["Fac"]


def _map_range(nt, val, fmin, fmax, tmin=0.0, tmax=1.0, loc=(0, 0)):
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.clamp = True
    mr.location = loc
    mr.inputs["From Min"].default_value = fmin
    mr.inputs["From Max"].default_value = fmax
    mr.inputs["To Min"].default_value = tmin
    mr.inputs["To Max"].default_value = tmax
    nt.links.new(val, mr.inputs["Value"])
    return mr.outputs["Result"]


def _math(nt, op, a, b=None, clamp=False, loc=(0, 0)):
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


def _box_tex_sample(nt, vec, img, scale_xyz=(0.25, 0.25, 0.25), rot_z=0.0, blend=0.25, loc=(0, 0)):
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (loc[0] - 200, loc[1])
    mp.inputs["Scale"].default_value = scale_xyz
    if rot_z != 0.0:
        mp.inputs["Rotation"].default_value = (0.0, 0.0, rot_z)
    nt.links.new(vec, mp.inputs["Vector"])

    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.location = loc
    tex.image = img
    tex.projection = "BOX"
    tex.projection_blend = blend
    nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
    return tex


def make_pbr_triplanar_material(
    name,
    tex_key,
    tile_meters=4.0,
    tint_hex=None,
    tint_strength=0.35,
    metallic=0.0,
    rough_min=0.45,
    rough_max=0.90,
    normal_strength=0.75,
    ao_dirt_strength=0.32,
    ao_distance=2.2,
    macro_variation=0.26,
    macro_scale=0.025,
    use_world_pos=True,
    desaturate_base=False,
):
    """
    Crea un material PBR 2K fotorrealista usando proyeccion BOX triplanar + doble escala
    rotada anti-tiling + ensuciamiento por Ambient Occlusion + variacion macro de desgaste.
    """
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (1380, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (1080, 0)
    bsdf.inputs["Metallic"].default_value = float(metallic)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    if use_world_pos:
        coord = nt.nodes.new("ShaderNodeNewGeometry"); coord.location = (-1320, 0)
        vec = coord.outputs["Position"]
    else:
        coord = nt.nodes.new("ShaderNodeTexCoord"); coord.location = (-1320, 0)
        vec = coord.outputs["Object"]

    manifest = load_manifest().get("textures", {}).get(tex_key, {})
    img_diff = load_img(manifest.get("diffuse"), "sRGB")
    img_rough = load_img(manifest.get("rough"), "Non-Color")
    img_nor = load_img(manifest.get("nor_gl"), "Non-Color")

    sc = 1.0 / max(0.1, float(tile_meters))
    # Mascara macro anti-tiling (mezcla 2 escalas/rotaciones distintas para eliminar repeticion!)
    n_break = _noise(nt, vec, scale=macro_scale * 2.2, detail=4.0, rough=0.55, loc=(-980, 420))
    break_fac = _map_range(nt, n_break, 0.35, 0.65, loc=(-720, 420))

    if img_diff is not None:
        t1 = _box_tex_sample(nt, vec, img_diff, (sc, sc, sc), rot_z=0.0, loc=(-560, 220))
        t2 = _box_tex_sample(nt, vec, img_diff, (sc * 0.57, sc * 0.57, sc * 0.57), rot_z=0.68, loc=(-560, -40))
        col = _mix_rgba(nt, break_fac, t1.outputs["Color"], t2.outputs["Color"], loc=(-220, 180))
        if desaturate_base and tint_hex:
            # Extraer detalle luminoso real 2K sin arrastrar tintes marrones/oxido de la foto base
            bw = nt.nodes.new("ShaderNodeRGBToBW"); bw.location = (-80, 180)
            nt.links.new(col, bw.inputs["Color"])
            lum_r = _map_range(nt, bw.outputs["Val"], 0.05, 0.95, 0.72, 1.12, loc=(80, 180))
            lum_rgb = _mix_rgba(nt, lum_r, "#000000", "#FFFFFF", loc=(200, 220))
            col = _mix_rgba(nt, 1.0, hex_lin(tint_hex), lum_rgb, blend="MULTIPLY", loc=(340, 180))
        elif tint_hex:
            col = _mix_rgba(nt, tint_strength, col, tint_hex, blend="MIX", loc=(20, 180))
    else:
        col = hex_lin(tint_hex or "#888888")

    # Variacion macro de desgaste / humedad / polvo (contraste visible tambien desde dron!)
    if macro_variation > 0.0:
        n_mac = _noise(nt, vec, scale=macro_scale, detail=6.0, rough=0.64, dist=0.30, loc=(-560, -340))
        mac_f = _map_range(nt, n_mac, 0.24, 0.76, 0.0, 1.0, loc=(-240, -340))
        lo_val = max(0.35, 1.0 - macro_variation * 1.45)
        hi_val = min(1.25, 1.0 + macro_variation * 0.45)
        c_lo = (lo_val, lo_val * 0.98, lo_val * 0.95, 1.0)
        c_hi = (hi_val, hi_val, hi_val * 0.99, 1.0)
        col_mac = _mix_rgba(nt, 0.85, col, _mix_rgba(nt, mac_f, c_lo, c_hi, loc=(-20, -340)), blend="MULTIPLY", loc=(480, 140))
        col = col_mac

    # Ambient Occlusion en shader (contacto realista en esquinas, bordes y bases)
    if ao_dirt_strength > 0.0:
        ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao.samples = 8
        ao.location = (220, 380)
        ao.inputs["Distance"].default_value = ao_distance
        ao_col = _map_range(nt, ao.outputs["AO"], 0.15, 0.95, 1.0 - ao_dirt_strength, 1.0, loc=(460, 380))
        ao_rgb = _mix_rgba(nt, ao_col, "#2A2622", "#FFFFFF", loc=(660, 340))
        col = _mix_rgba(nt, 0.85, col, ao_rgb, blend="MULTIPLY", loc=(820, 160))

    if isinstance(col, tuple):
        bsdf.inputs["Base Color"].default_value = col
    else:
        nt.links.new(col, bsdf.inputs["Base Color"])

    # Roughness map 2K remapeado
    if img_rough is not None:
        tr1 = _box_tex_sample(nt, vec, img_rough, (sc, sc, sc), rot_z=0.0, loc=(-560, -560))
        tr2 = _box_tex_sample(nt, vec, img_rough, (sc * 0.57, sc * 0.57, sc * 0.57), rot_z=0.68, loc=(-560, -820))
        r_mix = _mix_rgba(nt, break_fac, tr1.outputs["Color"], tr2.outputs["Color"], loc=(-220, -640))
        r_out = _map_range(nt, r_mix, 0.0, 1.0, rough_min, rough_max, loc=(460, -320))
        nt.links.new(r_out, bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = 0.5 * (rough_min + rough_max)

    # Normal map 2K + micro-bump sutil
    if img_nor is not None and normal_strength > 0.0:
        tn = _box_tex_sample(nt, vec, img_nor, (sc, sc, sc), rot_z=0.0, loc=(-240, -960))
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (480, -620)
        nmap.inputs["Strength"].default_value = normal_strength
        nt.links.new(tn.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    if tint_hex:
        m.diffuse_color = hex_lin(tint_hex)
    return m


def make_pbr_concrete_wharf(name="PR_Concrete_Wharf", tint_hex="#B8B3AA", wet_edge_z=None):
    """Hormigon portuario realista con variacion macro de rodadura/manchas, juntas irregulares, humedad y AO."""
    m = make_pbr_triplanar_material(
        name,
        "concrete_worn",
        tile_meters=14.0,
        tint_hex=tint_hex,
        tint_strength=0.25,
        metallic=0.0,
        rough_min=0.58,
        rough_max=0.94,
        normal_strength=0.85,
        ao_dirt_strength=0.45,
        ao_distance=3.2,
        macro_variation=0.34,
        macro_scale=0.015,
        desaturate_base=True,
    )
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    geo = next((n for n in nt.nodes if n.type == "NEW_GEOMETRY"), None) or nt.nodes.new("ShaderNodeNewGeometry")

    # Juntas de dilatacion realistas (sutiles y con desgaste variable por ruido, no papel milimetrado)
    brick = nt.nodes.new("ShaderNodeTexBrick"); brick.location = (180, -820)
    brick.offset = 0.0
    brick.inputs["Scale"].default_value = 0.075
    brick.inputs["Mortar Size"].default_value = 0.0028
    brick.inputs["Mortar Smooth"].default_value = 0.40
    brick.inputs["Color1"].default_value = (1.0, 1.0, 1.0, 1.0)
    brick.inputs["Color2"].default_value = (0.90, 0.89, 0.87, 1.0)
    brick.inputs["Mortar"].default_value = (0.42, 0.40, 0.37, 1.0)
    nt.links.new(geo.outputs["Position"], brick.inputs["Vector"])

    # Parches medios de suciedad/goma/aceite de puerto
    n_stain = _noise(nt, geo.outputs["Position"], scale=0.055, detail=7.0, rough=0.68, dist=0.35, loc=(180, -1040))
    stain_f = _map_range(nt, n_stain, 0.48, 0.80, 0.0, 0.32, loc=(440, -1040))

    bc_in = bsdf.inputs["Base Color"]
    if bc_in.is_linked:
        prev_sock = bc_in.links[0].from_socket
        nt.links.remove(bc_in.links[0])
        mixed = _mix_rgba(nt, 0.45, prev_sock, brick.outputs["Color"], blend="MULTIPLY", loc=(860, 120))
        mixed = _mix_rgba(nt, stain_f, mixed, "#5E5B55", blend="MIX", loc=(940, 180))
        if wet_edge_z is not None:
            sep = nt.nodes.new("ShaderNodeSeparateXYZ"); sep.location = (560, 520)
            nt.links.new(geo.outputs["Position"], sep.inputs["Vector"])
            wet = _map_range(nt, sep.outputs["Z"], wet_edge_z + 1.5, wet_edge_z - 0.1, 0.0, 0.60, loc=(740, 520))
            mixed = _mix_rgba(nt, wet, mixed, "#32332E", blend="MIX", loc=(1000, 260))
        nt.links.new(mixed, bc_in)
    return m


def make_pbr_asphalt(name="PR_Asphalt_Road", dark=False):
    return make_pbr_triplanar_material(
        name,
        "asphalt_aerial",
        tile_meters=7.0,
        tint_hex="#2E3136" if dark else "#45494F",
        tint_strength=0.38,
        metallic=0.0,
        rough_min=0.52,
        rough_max=0.90,
        normal_strength=0.68,
        ao_dirt_strength=0.32,
        ao_distance=2.0,
        macro_variation=0.22,
        macro_scale=0.024,
    )


def make_pbr_water(
    name="PR_Water",
    style="florida_port",
    animated=True,
    coast_nx=None,
    coast_ny=None,
    shore_u=605.0,
):
    """
    Agua fisicamente realista (Metallic=0.0, IOR=1.333, Fresnel real, oleaje direccional
    multiescala + rafagas de viento en Roughness + espuma costera opcional en Atlantico).
    """
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (1320, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (980, 0)
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["IOR"].default_value = 1.333
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.55
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.35
        bsdf.inputs["Coat Roughness"].default_value = 0.03
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geo = nt.nodes.new("ShaderNodeNewGeometry"); geo.location = (-1220, 0)
    P = geo.outputs["Position"]

    mp = nt.nodes.new("ShaderNodeMapping"); mp.location = (-980, -80)
    mp.inputs["Scale"].default_value = (1.0, 1.9, 1.0)
    if animated:
        dx = mp.inputs["Location"].driver_add("default_value", 0).driver
        dx.expression = "frame * 0.028"
        dy = mp.inputs["Location"].driver_add("default_value", 1).driver
        dy.expression = "frame * 0.018"
    nt.links.new(P, mp.inputs["Vector"])

    # Paletas opticas reales (desaturadas, con oleaje direccional bien marcado para romper reflejo espejo)
    palettes = {
        "florida_port": ("#0A2632", "#17424F", 0.045, 0.14, 0.32),
        "brownsville":  ("#0C242B", "#1B3D43", 0.050, 0.15, 0.34),
        "atlantic":     ("#071E2E", "#14424A", 0.055, 0.17, 0.38),
        "pond_deep":    ("#0B1D24", "#152D30", 0.035, 0.11, 0.16),
        "pond_green":   ("#14261D", "#223928", 0.045, 0.13, 0.16),
    }
    c_deep, c_shal, r_lo, r_hi, bump_str = palettes.get(style, palettes["florida_port"])

    # 3 escalas de oleaje (Swell + Chop + Rizado capilar)
    w_swell = _noise(nt, mp.outputs["Vector"], scale=0.055, detail=5.0, rough=0.55, dist=0.30, loc=(-680, -80))
    w_chop  = _noise(nt, mp.outputs["Vector"], scale=0.22,  detail=7.0, rough=0.62, dist=0.22, loc=(-680, -280))
    w_rip   = _noise(nt, mp.outputs["Vector"], scale=0.95,  detail=8.0, rough=0.68, loc=(-680, -480))
    w_wind  = _noise(nt, P, scale=0.012, detail=4.0, rough=0.55, loc=(-680, 180))

    h1 = _math(nt, "ADD", _math(nt, "MULTIPLY", w_swell, 0.45, loc=(-400, -100)),
               _math(nt, "MULTIPLY", w_chop, 0.35, loc=(-400, -260)), loc=(-200, -180))
    h_tot = _math(nt, "ADD", h1, _math(nt, "MULTIPLY", w_rip, 0.20, loc=(-400, -440)), loc=(0, -240))

    bp = nt.nodes.new("ShaderNodeBump"); bp.location = (640, -340)
    bp.inputs["Strength"].default_value = bump_str
    bp.inputs["Distance"].default_value = 0.14
    nt.links.new(h_tot, bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])

    # Color base con variacion de profundidad/turbidez
    col_w = _mix_rgba(nt, _map_range(nt, w_wind, 0.25, 0.78, loc=(-380, 180)), c_deep, c_shal, loc=(-60, 180))
    rough_w = _map_range(nt, w_wind, 0.20, 0.82, r_lo, r_hi, loc=(420, -60))

    # Espuma costera organica en Atlantico (LC-39A)
    if style == "atlantic" and coast_nx is not None and coast_ny is not None:
        dot_c = nt.nodes.new("ShaderNodeVectorMath"); dot_c.operation = "DOT_PRODUCT"; dot_c.location = (-680, 440)
        dot_c.inputs[1].default_value = (coast_nx, coast_ny, 0.0)
        nt.links.new(P, dot_c.inputs[0])

        is_ocean = _map_range(nt, dot_c.outputs["Value"], shore_u - 70.0, shore_u - 5.0, loc=(-380, 440))
        deep_f = _map_range(nt, dot_c.outputs["Value"], shore_u, shore_u + 1100.0, loc=(-380, 580))
        atl_col = _mix_rgba(nt, deep_f, "#1A4D53", "#071E2E", loc=(-80, 520))
        col_w = _mix_rgba(nt, is_ocean, "#0F1E20", atl_col, loc=(180, 400))

        # Rompiente de espuma en 2 bandas organicas
        c_pert = _math(nt, "ADD", dot_c.outputs["Value"],
                       _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", w_swell, 0.5, loc=(-420, 320)), 22.0, loc=(-220, 320)),
                       loc=(-40, 320))
        f_lo = _map_range(nt, c_pert, shore_u - 12.0, shore_u + 6.0, loc=(160, 240))
        f_hi = _map_range(nt, c_pert, shore_u + 38.0, shore_u + 8.0, loc=(160, 80))
        f_band = _math(nt, "MULTIPLY", f_lo, f_hi, clamp=True, loc=(360, 180))
        f_tex = _map_range(nt, w_chop, 0.36, 0.72, loc=(160, -80))
        foam = _math(nt, "MULTIPLY", f_band, f_tex, clamp=True, loc=(540, 140))

        col_w = _mix_rgba(nt, _math(nt, "MULTIPLY", foam, 0.82, loc=(680, 220)), col_w, "#D5DFE5", loc=(780, 180))
        rough_w = _math(nt, "ADD", rough_w, _math(nt, "MULTIPLY", foam, 0.65, loc=(620, -140)), clamp=True, loc=(780, -120))

    nt.links.new(col_w, bsdf.inputs["Base Color"])
    nt.links.new(rough_w, bsdf.inputs["Roughness"])
    m.diffuse_color = hex_lin(c_shal)
    return m


def make_pbr_corrugated_facade(name, hex_col, tile_m=3.2, metallic=0.22, rough_min=0.38, rough_max=0.64, ao_dist=3.5):
    return make_pbr_triplanar_material(
        name,
        "metal_corrugated",
        tile_meters=tile_m,
        tint_hex=hex_col,
        tint_strength=0.90,
        metallic=metallic,
        rough_min=rough_min,
        rough_max=rough_max,
        normal_strength=0.68,
        ao_dirt_strength=0.40,
        ao_distance=ao_dist,
        macro_variation=0.14,
        macro_scale=0.04,
        desaturate_base=True,
    )


def make_pbr_roller_door(name="PR_Industrial_RollerDoor", hex_col="#4C525C"):
    return make_pbr_triplanar_material(
        name,
        "metal_shutter",
        tile_meters=2.6,
        tint_hex=hex_col,
        tint_strength=0.88,
        metallic=0.35,
        rough_min=0.38,
        rough_max=0.62,
        normal_strength=0.78,
        ao_dirt_strength=0.42,
        ao_distance=2.2,
        macro_variation=0.12,
        macro_scale=0.08,
        desaturate_base=True,
    )


def make_pbr_painted_steel(name, hex_col, metallic=0.32, rough_min=0.32, rough_max=0.58, ao_strength=0.42):
    return make_pbr_triplanar_material(
        name,
        "metal_plate",
        tile_meters=2.5,
        tint_hex=hex_col,
        tint_strength=0.90,
        metallic=metallic,
        rough_min=rough_min,
        rough_max=rough_max,
        normal_strength=0.38,
        ao_dirt_strength=ao_strength,
        ao_distance=1.6,
        macro_variation=0.14,
        macro_scale=0.09,
        use_world_pos=False,
        desaturate_base=True,
    )


def make_pbr_glass(name="PR_Architectural_Glass", tint_hex="#101D28", rough=0.05):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (640, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (340, 0)
    bsdf.inputs["Base Color"].default_value = hex_lin(tint_hex)
    bsdf.inputs["Metallic"].default_value = 0.08
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["IOR"].default_value = 1.52
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.85
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.90
        bsdf.inputs["Coat Roughness"].default_value = 0.02
    # Sutil ondulacion de vidrio templado arquitectonico para reflejos reales
    geo = nt.nodes.new("ShaderNodeNewGeometry"); geo.location = (-360, -160)
    n = _noise(nt, geo.outputs["Position"], scale=0.42, detail=2.0, rough=0.4, loc=(-120, -160))
    bp = nt.nodes.new("ShaderNodeBump"); bp.location = (120, -180)
    bp.inputs["Strength"].default_value = 0.03
    bp.inputs["Distance"].default_value = 0.02
    nt.links.new(n, bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    m.diffuse_color = hex_lin(tint_hex)
    return m


def make_pbr_car_paint(name, hex_col, metallic=0.45, roughness=0.22):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (640, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (340, 0)
    bsdf.inputs["Base Color"].default_value = hex_lin(hex_col)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 1.0
        bsdf.inputs["Coat Roughness"].default_value = 0.035
    # Variacion leve de brillo/tono entre instancias del mismo color
    oi = nt.nodes.new("ShaderNodeObjectInfo"); oi.location = (-260, 120)
    hsv = nt.nodes.new("ShaderNodeHueSaturation"); hsv.location = (40, 120)
    hsv.inputs["Color"].default_value = hex_lin(hex_col)
    val_r = _map_range(nt, oi.outputs["Random"], 0.0, 1.0, 0.88, 1.12, loc=(-60, -20))
    nt.links.new(val_r, hsv.inputs["Value"])
    nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    m.diffuse_color = hex_lin(hex_col)
    return m


def make_pbr_foliage_card_material(name, foliage_key, tint_a="#2A421E", tint_b="#4D5F30", subsurface=0.22):
    """Material de tarjeta foliar HD con canal alfa (EEVEE dithered/hashed + Cycles), SSS y variacion por arbol."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    if hasattr(m, "surface_render_method"):
        try:
            m.surface_render_method = "DITHERED"
        except Exception:
            pass
    if hasattr(m, "use_backface_culling"):
        m.use_backface_culling = False

    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (960, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (620, 0)
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.62
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.25
    if "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = subsurface
    if "Subsurface Scale" in bsdf.inputs:
        bsdf.inputs["Subsurface Scale"].default_value = 0.05
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    finfo = load_manifest().get("foliage", {}).get(foliage_key, {})
    img_c = load_img(finfo.get("diffuse"), "sRGB")
    img_n = load_img(finfo.get("nor_gl"), "Non-Color")

    tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (-740, 0)
    oi = nt.nodes.new("ShaderNodeObjectInfo"); oi.location = (-500, 320)

    if img_c is not None:
        tex_c = nt.nodes.new("ShaderNodeTexImage"); tex_c.location = (-440, 80)
        tex_c.image = img_c
        nt.links.new(tc.outputs["UV"], tex_c.inputs["Vector"])

        # Tinte sutil por instancia para que ningun arbol sea identico al vecino
        var_tint = _mix_rgba(nt, oi.outputs["Random"], tint_a, tint_b, loc=(-120, 260))
        col_mix = _mix_rgba(nt, 0.34, tex_c.outputs["Color"], var_tint, blend="MIX", loc=(220, 140))
        nt.links.new(col_mix, bsdf.inputs["Base Color"])

        # Alfa recortado limpio (sin halo)
        a_step = _map_range(nt, tex_c.outputs["Alpha"], 0.32, 0.48, 0.0, 1.0, loc=(220, -120))
        nt.links.new(a_step, bsdf.inputs["Alpha"])
    else:
        bsdf.inputs["Base Color"].default_value = hex_lin(tint_a)

    if img_n is not None:
        tex_n = nt.nodes.new("ShaderNodeTexImage"); tex_n.location = (-440, -280)
        tex_n.image = img_n
        nt.links.new(tc.outputs["UV"], tex_n.inputs["Vector"])
        nmap = nt.nodes.new("ShaderNodeNormalMap"); nmap.location = (220, -320)
        nmap.inputs["Strength"].default_value = 0.65
        nt.links.new(tex_n.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    m.diffuse_color = hex_lin(tint_a)
    return m


def make_pbr_bark(name="PR_Pine_Bark", tint_hex="#5A4A3B"):
    return make_pbr_triplanar_material(
        name,
        "pine_bark",
        tile_meters=1.6,
        tint_hex=tint_hex,
        tint_strength=0.25,
        metallic=0.0,
        rough_min=0.78,
        rough_max=0.96,
        normal_strength=0.95,
        ao_dirt_strength=0.35,
        ao_distance=1.2,
        macro_variation=0.18,
        macro_scale=0.15,
        use_world_pos=False,
    )


def make_pbr_florida_flatwoods(name="PR_Florida_Flatwoods"):
    """Suelo real de bosque subtropical de Merritt Island (verde sotobosque + pinocha + claros calizos + normal 2K)."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (1380, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (1080, 0)
    bsdf.inputs["Metallic"].default_value = 0.0
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geo = nt.nodes.new("ShaderNodeNewGeometry"); geo.location = (-1280, 0)
    P = geo.outputs["Position"]

    man = load_manifest().get("textures", {})
    img_grass = load_img(man.get("grass_ground", {}).get("diffuse"), "sRGB")
    img_grass_n = load_img(man.get("grass_ground", {}).get("nor_gl"), "Non-Color")
    img_sand_n = load_img(man.get("coast_sand", {}).get("nor_gl"), "Non-Color")

    n_mac = _noise(nt, P, scale=0.006, detail=7.0, rough=0.62, dist=0.40, loc=(-940, 320))
    n_med = _noise(nt, P, scale=0.028, detail=8.0, rough=0.68, dist=0.25, loc=(-940, 80))
    n_fin = _noise(nt, P, scale=0.22,  detail=8.0, rough=0.72, loc=(-940, -140))

    # Paleta fiel a fotos satelitales reales de Merritt Island / Cabo Canaveral (verde oscuro subtropical!)
    c_base = _mix_rgba(nt, _map_range(nt, n_mac, 0.24, 0.72, loc=(-620, 320)), "#192A16", "#314522", loc=(-360, 260))
    c_mid  = _mix_rgba(nt, _map_range(nt, n_med, 0.42, 0.76, 0.0, 0.65, loc=(-620, 80)), c_base, "#48522B", loc=(-80, 200))
    c_sand = _mix_rgba(nt, _map_range(nt, n_mac, 0.70, 0.86, 0.0, 0.42, loc=(-360, -40)), c_mid, "#6E674D", loc=(220, 160))
    c_fin  = _mix_rgba(nt, _map_range(nt, n_fin, 0.35, 0.75, 0.0, 0.35, loc=(-120, -180)), c_sand, "#142112", loc=(480, 140))

    if img_grass and img_grass_n:
        # Modula el detalle micro-fotogrametrico real (sin teñir de marron!)
        tg1 = _box_tex_sample(nt, P, img_grass, (0.08, 0.08, 0.08), rot_z=0.0, loc=(-560, -420))
        bw = nt.nodes.new("ShaderNodeRGBToBW"); bw.location = (-220, -420)
        nt.links.new(tg1.outputs["Color"], bw.inputs["Color"])
        lum = _map_range(nt, bw.outputs["Val"], 0.05, 0.90, 0.68, 1.24, loc=(40, -420))
        lum_rgb = _mix_rgba(nt, lum, "#000000", "#FFFFFF", loc=(280, -420))
        col_out = _mix_rgba(nt, 0.85, c_fin, lum_rgb, blend="MULTIPLY", loc=(760, 140))
        nt.links.new(col_out, bsdf.inputs["Base Color"])

        tgn = _box_tex_sample(nt, P, img_grass_n, (0.09, 0.09, 0.09), loc=(-200, -680))
        if img_sand_n:
            tsn = _box_tex_sample(nt, P, img_sand_n, (0.06, 0.06, 0.06), rot_z=0.5, loc=(-200, -900))
            nmix = _mix_rgba(nt, 0.35, tgn.outputs["Color"], tsn.outputs["Color"], loc=(220, -720))
        else:
            nmix = tgn.outputs["Color"]
        nmap = nt.nodes.new("ShaderNodeNormalMap"); nmap.location = (580, -560)
        nmap.inputs["Strength"].default_value = 0.85
        nt.links.new(nmix, nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    else:
        nt.links.new(c_fin, bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.92
    m.diffuse_color = hex_lin("#2A3D1E")
    return m


# ==============================================================================
# 3. CONSTRUCTORES DE VEGETACION 3D REAL + GEOMETRY NODES (ADIOS HUEVOS VERDES!)
# ==============================================================================
def _add_uv_curved_card(bm, uv_layer, center, forward, up, width, length, bend=0.18, v_fold=0.12, mat_idx=0):
    """Anade una tarjeta foliar 3x2 curvada y plegada en V con UVs [0..1] exactas."""
    fwd = forward.normalized()
    right = fwd.cross(up)
    if right.length < 1e-4:
        right = Vector((1, 0, 0))
    else:
        right.normalize()
    up_n = right.cross(fwd).normalized()

    # 3 segmentos a lo largo (u=0..1), 3 puntos a lo ancho (l, m, r) para pliegue en V natural
    rows = []
    for iu in range(4):
        t = iu / 3.0
        # Arco suave hacia arriba y caida hacia la punta
        z_arc = math.sin(t * math.pi) * bend * length - (t * t) * (bend * 0.55) * length
        p_mid = center + fwd * (t * length) + up_n * z_arc
        # Ancho ligeramente ahusado en punta
        w_t = width * (0.85 + 0.25 * math.sin(t * math.pi)) * 0.5
        v_l = bm.verts.new(p_mid - right * w_t - up_n * (v_fold * width))
        v_m = bm.verts.new(p_mid)
        v_r = bm.verts.new(p_mid + right * w_t - up_n * (v_fold * width))
        rows.append((v_l, v_m, v_r, t))

    for iu in range(3):
        l0, m0, r0, t0 = rows[iu]
        l1, m1, r1, t1 = rows[iu + 1]
        for quad, u_coords in [
            ((l0, m0, m1, l1), ((0.0, 1.0 - t0), (0.5, 1.0 - t0), (0.5, 1.0 - t1), (0.0, 1.0 - t1))),
            ((m0, r0, r1, m1), ((0.5, 1.0 - t0), (1.0, 1.0 - t0), (1.0, 1.0 - t1), (0.5, 1.0 - t1))),
        ]:
            f = bm.faces.new(quad)
            f.material_index = mat_idx
            f.smooth = True
            for loop, uv in zip(f.loops, u_coords):
                loop[uv_layer].uv = uv


def _add_tapered_trunk(bm, pts, radii, segs=7, mat_idx=0):
    """Genera un tronco/rama segmentado con curvatura organica."""
    rings = []
    for idx, (pt, rad) in enumerate(zip(pts, radii)):
        if idx == 0:
            tang = (pts[1] - pts[0]).normalized()
        elif idx == len(pts) - 1:
            tang = (pts[-1] - pts[-2]).normalized()
        else:
            tang = (pts[idx + 1] - pts[idx - 1]).normalized()
        ref = Vector((1, 0, 0)) if abs(tang.x) < 0.8 else Vector((0, 1, 0))
        u = tang.cross(ref).normalized()
        v = tang.cross(u).normalized()
        ring = []
        for k in range(segs):
            a = k * math.tau / segs
            p = pt + (u * math.cos(a) + v * math.sin(a)) * rad
            ring.append(bm.verts.new(p))
        rings.append(ring)
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(segs):
            k2 = (k + 1) % segs
            f = bm.faces.new((r0[k], r0[k2], r1[k2], r1[k]))
            f.material_index = mat_idx
            f.smooth = True


def build_florida_foliage_library(col_lib_name="_LIB_Photoreal_Vegetation"):
    """
    Crea una coleccion oculta con modelos botanicos reales instanciables (sin icospheres!):
      - 3 variantes de Slash Pine (Pinus elliottii, 10-15 m)
      - 3 variantes de Live Oak / Coastal Scrub (4-8 m)
      - 2 variantes de Sabal Palm de Florida (9-12 m, 20 frondas pinnadas reales)
      - 2 variantes de Saw Palmetto / Marsh Grass (1.0-2.2 m)
    Devuelve diccionario con las subcolecciones listas para Geometry Nodes o instanciacion.
    """
    col_root = ensure_collection(col_lib_name)
    col_root.hide_viewport = True
    col_root.hide_render = True

    mat_bark = make_pbr_bark("PR_Pine_Bark", "#57483A")
    mat_palm_bark = make_pbr_bark("PR_Sabal_Bark", "#6A5C4D")
    mat_pine = make_pbr_foliage_card_material("PR_Foliage_SlashPine", "pine_branch", "#263D1C", "#3F5428", subsurface=0.20)
    mat_oak  = make_pbr_foliage_card_material("PR_Foliage_LiveOak",   "oak_scrub",   "#2C4220", "#556131", subsurface=0.24)
    mat_palm = make_pbr_foliage_card_material("PR_Foliage_SabalPalm", "sabal_frond", "#335423", "#4F6B2E", subsurface=0.28)
    mat_mars = make_pbr_foliage_card_material("PR_Foliage_MarshGrass","marsh_grass", "#425828", "#746D3D", subsurface=0.25)

    def _finish_tree(name, bm, mats, subcol):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new(name + "_Mesh")
        bm.to_mesh(me)
        bm.free()
        for mt in mats:
            me.materials.append(mt)
        ob = bpy.data.objects.new(name, me)
        subcol.objects.link(ob)
        return ob

    # --- A) SLASH PINE (3 variantes) ---
    col_pines = ensure_collection(col_lib_name + "_Pines", parent=col_root)
    if len(col_pines.objects) == 0:
        for v_idx in range(3):
            rng = random.Random(1000 + v_idx * 37)
            bm = bmesh.new()
            uv = bm.loops.layers.uv.new("UVMap")
            h = rng.uniform(11.5, 15.0)
            lean_x, lean_y = rng.uniform(-0.7, 0.7), rng.uniform(-0.7, 0.7)
            pts = [
                Vector((0, 0, -0.3)),
                Vector((lean_x * 0.25, lean_y * 0.25, h * 0.30)),
                Vector((lean_x * 0.65, lean_y * 0.65, h * 0.65)),
                Vector((lean_x, lean_y, h * 0.96)),
            ]
            rads = [0.34, 0.25, 0.16, 0.06]
            _add_tapered_trunk(bm, pts, rads, segs=7, mat_idx=0)
            # 7 pisos frondosos de ramas y tarjetas foliares en la mitad superior (copa tupida de Slash Pine)
            for tier in range(7):
                tz = 0.42 + tier * 0.086
                base_c = pts[0].lerp(pts[-1], tz)
                n_br = 7 if tier < 5 else 5
                r_tier = (4.6 - tier * 0.42) * rng.uniform(0.92, 1.14)
                for bi in range(n_br):
                    ang = (bi + tier * 0.45) * (math.tau / n_br) + rng.uniform(-0.28, 0.28)
                    pitch = rng.uniform(-0.14, 0.28) + tier * 0.07
                    fwd = Vector((math.cos(ang), math.sin(ang), pitch)).normalized()
                    end_b = base_c + fwd * (r_tier * 0.62)
                    _add_tapered_trunk(bm, [base_c, end_b], [0.09, 0.03], segs=4, mat_idx=0)
                    _add_uv_curved_card(bm, uv, base_c + fwd * (r_tier * 0.14), fwd, Vector((0, 0, 1)),
                                        width=r_tier * 1.18, length=r_tier * 1.15, bend=0.14, v_fold=0.16, mat_idx=1)
                    side_up = Vector((-math.sin(ang) * 0.55, math.cos(ang) * 0.55, 0.82)).normalized()
                    _add_uv_curved_card(bm, uv, base_c + fwd * (r_tier * 0.28), fwd, side_up,
                                        width=r_tier * 1.02, length=r_tier * 1.00, bend=0.10, v_fold=0.14, mat_idx=1)
            # Penacho apical frondoso
            top_p = pts[-1]
            for ai in range(5):
                ang = ai * (math.tau / 5.0) + 0.3
                fwd = Vector((math.cos(ang) * 0.55, math.sin(ang) * 0.55, 0.83)).normalized()
                _add_uv_curved_card(bm, uv, top_p - Vector((0, 0, 0.8)), fwd, Vector((0, 0, 1)),
                                    width=2.9, length=3.1, bend=0.12, v_fold=0.15, mat_idx=1)
            _finish_tree(f"Asset_SlashPine_{v_idx:02d}", bm, [mat_bark, mat_pine], col_pines)

    # --- B) LIVE OAK / COASTAL SCRUB (3 variantes) ---
    col_scrub = ensure_collection(col_lib_name + "_Scrub", parent=col_root)
    if len(col_scrub.objects) == 0:
        for v_idx in range(3):
            rng = random.Random(2000 + v_idx * 41)
            bm = bmesh.new()
            uv = bm.loops.layers.uv.new("UVMap")
            h = rng.uniform(5.8, 9.2)
            r_can = rng.uniform(4.2, 6.2)
            # Tronco bifurcado
            _add_tapered_trunk(bm, [Vector((0, 0, -0.3)), Vector((0.1, -0.1, h * 0.36))], [0.34, 0.22], segs=6, mat_idx=0)
            fork = Vector((0.1, -0.1, h * 0.36))
            for bi in range(4):
                ang = bi * (math.tau / 4.0) + rng.uniform(-0.3, 0.3)
                b_end = fork + Vector((math.cos(ang) * r_can * 0.52, math.sin(ang) * r_can * 0.52, h * 0.38))
                _add_tapered_trunk(bm, [fork, b_end], [0.16, 0.05], segs=5, mat_idx=0)
            # 30 tarjetas foliares radiales en copa ancha densa e irregular
            for ci in range(30):
                ang = rng.uniform(0.0, math.tau)
                elev = rng.uniform(-0.18, 0.76)
                dist = rng.uniform(0.10, 0.65) * r_can
                orig = Vector((math.cos(ang) * dist * 0.45, math.sin(ang) * dist * 0.45, h * rng.uniform(0.28, 0.80)))
                fwd = Vector((math.cos(ang) * math.cos(elev), math.sin(ang) * math.cos(elev), math.sin(elev))).normalized()
                up_v = Vector((rng.uniform(-0.4, 0.4), rng.uniform(-0.4, 0.4), 1.0)).normalized()
                _add_uv_curved_card(bm, uv, orig, fwd, up_v,
                                    width=rng.uniform(3.0, 4.8), length=rng.uniform(3.2, 4.8),
                                    bend=0.18, v_fold=0.18, mat_idx=1)
            _finish_tree(f"Asset_LiveOakScrub_{v_idx:02d}", bm, [mat_bark, mat_oak], col_scrub)

    # --- C) SABAL PALM DE FLORIDA (2 variantes, 20 frondas pinnadas reales!) ---
    col_palms = ensure_collection(col_lib_name + "_Palms", parent=col_root)
    if len(col_palms.objects) == 0:
        for v_idx in range(2):
            rng = random.Random(3000 + v_idx * 53)
            bm = bmesh.new()
            uv = bm.loops.layers.uv.new("UVMap")
            h = rng.uniform(9.2, 11.4)
            lean_ang = rng.uniform(0.0, math.tau)
            lean_r = rng.uniform(0.75, 1.45)
            pts = []
            rads = []
            for s in range(7):
                t = s / 6.0
                # Curva elegante en S suave
                bow = math.sin(t * math.pi * 0.85) * lean_r
                pts.append(Vector((math.cos(lean_ang) * bow, math.sin(lean_ang) * bow, -0.25 + t * (h + 0.25))))
                rads.append(0.30 - 0.10 * t + (0.04 if s == 0 else 0.0))
            _add_tapered_trunk(bm, pts, rads, segs=9, mat_idx=0)
            crown = pts[-1]
            # 3 niveles de frondas arqueadas (20 frondas reales con 44 pares de foliolos en textura alfa)
            tiers = [
                (7, -0.35, 3.4, 1.45, 0.34),  # inferiores colgantes
                (8,  0.18, 3.2, 1.40, 0.28),  # medias arqueadas
                (5,  0.65, 2.5, 1.15, 0.22),  # superiores erectas
            ]
            for n_f, elev, flen, fw, bend in tiers:
                for fi in range(n_f):
                    ang = (fi + elev * 2.1) * (math.tau / n_f) + rng.uniform(-0.18, 0.18)
                    fwd = Vector((math.cos(ang) * math.cos(elev), math.sin(ang) * math.cos(elev), math.sin(elev))).normalized()
                    _add_uv_curved_card(bm, uv, crown - Vector((0, 0, 0.18)), fwd, Vector((0, 0, 1)),
                                        width=fw, length=flen * rng.uniform(0.90, 1.10),
                                        bend=bend, v_fold=0.18, mat_idx=1)
            _finish_tree(f"Asset_SabalPalm_{v_idx:02d}", bm, [mat_palm_bark, mat_palm], col_palms)

    # --- D) SAW PALMETTO / MARSH GRASS / DUNES (2 variantes) ---
    col_grass = ensure_collection(col_lib_name + "_MarshGrass", parent=col_root)
    if len(col_grass.objects) == 0:
        for v_idx in range(2):
            rng = random.Random(4000 + v_idx * 29)
            bm = bmesh.new()
            uv = bm.loops.layers.uv.new("UVMap")
            for k in range(8):
                ang = k * (math.tau / 8.0) + rng.uniform(-0.2, 0.2)
                ox, oy = math.cos(ang) * rng.uniform(0.0, 0.45), math.sin(ang) * rng.uniform(0.0, 0.45)
                fwd = Vector((math.cos(ang), math.sin(ang), rng.uniform(0.25, 0.75))).normalized()
                _add_uv_curved_card(bm, uv, Vector((ox, oy, -0.05)), fwd, Vector((0, 0, 1)),
                                    width=rng.uniform(1.4, 2.2), length=rng.uniform(1.4, 2.3),
                                    bend=0.22, v_fold=0.14, mat_idx=0)
            _finish_tree(f"Asset_MarshGrass_{v_idx:02d}", bm, [mat_mars], col_grass)

    return {
        "root": col_root,
        "pines": col_pines,
        "scrub": col_scrub,
        "palms": col_palms,
        "grass": col_grass,
    }


def scatter_vegetation_geonodes(
    name,
    points_xyz_scale,
    source_collection,
    target_col,
    parent=None,
    seed=42,
):
    """
    Crea un mesh de puntos (1 vertice por instancia) con un atributo 'inst_scale' y un
    modificador Geometry Nodes `Instance on Points` sobre `source_collection` (Pick Instance=True).
    Coste en VRAM: practicamente 0 aunque haya 8.000 arboles!
    """
    if not points_xyz_scale:
        return None

    me = bpy.data.meshes.new(name + "_PointsMesh")
    verts = [(float(x), float(y), float(z)) for (x, y, z, _) in points_xyz_scale]
    me.from_pydata(verts, [], [])
    me.update()

    # Guardar escala por punto en atributo FLOAT 'inst_scale'
    attr = me.attributes.new("inst_scale", "FLOAT", "POINT")
    attr.data.foreach_set("value", [float(s) for (_, _, _, s) in points_xyz_scale])

    ob = bpy.data.objects.new(name, me)
    target_col.objects.link(ob)
    if parent is not None:
        ob.parent = parent

    mod = ob.modifiers.new("GN_Scatter_Foliage", "NODES")
    ng = bpy.data.node_groups.new(name + "_GN", "GeometryNodeTree")
    mod.node_group = ng

    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")

    n_in = ng.nodes.new("NodeGroupInput"); n_in.location = (-680, 0)
    n_out = ng.nodes.new("NodeGroupOutput"); n_out.location = (540, 0)

    m2p = ng.nodes.new("GeometryNodeMeshToPoints"); m2p.location = (-440, 60)
    ng.links.new(n_in.outputs["Geometry"], m2p.inputs["Mesh"])

    ci = ng.nodes.new("GeometryNodeCollectionInfo"); ci.location = (-440, -160)
    ci.inputs["Collection"].default_value = source_collection
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = True

    # Rotacion Z aleatoria + leve inclinacion organica X/Y
    rv_rot = ng.nodes.new("FunctionNodeRandomValue"); rv_rot.data_type = "FLOAT_VECTOR"; rv_rot.location = (-440, -380)
    rv_rot.inputs["Min"].default_value = (-0.06, -0.06, 0.0)
    rv_rot.inputs["Max"].default_value = (0.06, 0.06, math.tau)
    rv_rot.inputs["Seed"].default_value = seed

    # Escala desde atributo inst_scale * leve jitter aleatorio
    na = ng.nodes.new("GeometryNodeInputNamedAttribute"); na.data_type = "FLOAT"; na.location = (-440, -580)
    na.inputs["Name"].default_value = "inst_scale"

    rv_sc = ng.nodes.new("FunctionNodeRandomValue"); rv_sc.data_type = "FLOAT"; rv_sc.location = (-440, -720)
    rv_sc.inputs["Min"].default_value = 0.85
    rv_sc.inputs["Max"].default_value = 1.18
    rv_sc.inputs["Seed"].default_value = seed + 7

    mul_s = ng.nodes.new("ShaderNodeMath"); mul_s.operation = "MULTIPLY"; mul_s.location = (-200, -620)
    ng.links.new(na.outputs["Attribute"], mul_s.inputs[0])
    ng.links.new(rv_sc.outputs["Value"], mul_s.inputs[1])

    comb_s = ng.nodes.new("ShaderNodeCombineXYZ"); comb_s.location = (0, -620)
    ng.links.new(mul_s.outputs[0], comb_s.inputs["X"])
    ng.links.new(mul_s.outputs[0], comb_s.inputs["Y"])
    ng.links.new(mul_s.outputs[0], comb_s.inputs["Z"])

    iop = ng.nodes.new("GeometryNodeInstanceOnPoints"); iop.location = (220, 0)
    iop.inputs["Pick Instance"].default_value = True
    ng.links.new(m2p.outputs["Points"], iop.inputs["Points"])
    ng.links.new(ci.outputs["Instances"], iop.inputs["Instance"])
    ng.links.new(rv_rot.outputs["Value"], iop.inputs["Rotation"])
    ng.links.new(comb_s.outputs["Vector"], iop.inputs["Scale"])

    ng.links.new(iop.outputs["Instances"], n_out.inputs["Geometry"])
    return ob


# ==============================================================================
# 4. FLOTA DE VEHICULOS REALISTAS (6 MODELOS ESCULPIDOS + NEUMATICOS CON LLANTA)
# ==============================================================================
def _add_extruded_profile_x(bm, profile_yz, x_half_bot, x_half_top, mat_idx=0):
    """Extruye un perfil 2D (y, z) a lo largo de X con estrechamiento superior (tumblehome realista)."""
    z_min = min(z for _, z in profile_yz)
    z_max = max(z for _, z in profile_yz)
    dz = max(1e-4, z_max - z_min)
    vs_l, vs_r = [], []
    for (y, z) in profile_yz:
        t = (z - z_min) / dz
        xh = x_half_bot + (x_half_top - x_half_bot) * (t * t)
        vs_l.append(bm.verts.new((-xh, y, z)))
        vs_r.append(bm.verts.new((xh, y, z)))
    n = len(profile_yz)
    f_l = bm.faces.new(list(reversed(vs_l))); f_l.material_index = mat_idx
    f_r = bm.faces.new(vs_r); f_r.material_index = mat_idx
    for i in range(n):
        j = (i + 1) % n
        f = bm.faces.new((vs_l[i], vs_r[i], vs_r[j], vs_l[j]))
        f.material_index = mat_idx


def _add_wheel_assembly(bm, x_pos, y_pos, radius, width, mat_tire, mat_rim):
    """Neumatico cilíndrico suavizado + llanta de aleacion remetida."""
    M_t = Matrix.Translation((x_pos, y_pos, radius)) @ Matrix.Rotation(math.pi * 0.5, 4, "Y")
    ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=16, radius1=radius, radius2=radius, depth=width, matrix=M_t)
    vset = set(ret["verts"])
    for f in {f for v in vset for f in v.link_faces}:
        if all(v in vset for v in f.verts):
            f.material_index = mat_tire
            f.smooth = True
    # Llanta metalica ligeramente saliente por la cara exterior
    x_rim = x_pos + (0.025 if x_pos > 0 else -0.025)
    M_r = Matrix.Translation((x_rim, y_pos, radius)) @ Matrix.Rotation(math.pi * 0.5, 4, "Y")
    ret_r = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=12, radius1=radius * 0.60, radius2=radius * 0.60, depth=width * 0.88, matrix=M_r)
    vset_r = set(ret_r["verts"])
    for f in {f for v in vset_r for f in v.link_faces}:
        if all(v in vset_r for v in f.verts):
            f.material_index = mat_rim
            f.smooth = True


def _add_box_mat(bm, cx, cy, cz, sx, sy, sz, mat_idx=0, rot_euler=(0.0, 0.0, 0.0)):
    M = (
        Matrix.Translation((cx, cy, cz))
        @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
        @ Matrix.Diagonal((sx, sy, sz, 1.0))
    )
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=M)
    vset = set(ret["verts"])
    for f in {f for v in vset for f in v.link_faces}:
        if all(v in vset for v in f.verts):
            f.material_index = mat_idx


def build_realistic_vehicle_meshes():
    """
    Genera una flota variada de mallas compartidas realistas (escala 1:1, eje delantero +Y):
      - Sedan, SUV, Pickup F-150/F-250, Furgoneta de servicio SpaceX, Cybertruck refinado
      en 7 colores automotrices PBR reales con Clearcoat 1.0, cristales Fresnel, faros,
      retrovisores, parachoques negro mate y ruedas con llanta metalica.
    """
    mat_glass  = make_pbr_glass("PR_Car_Glass", "#0E161E", rough=0.04)
    mat_tire   = make_pbr_painted_steel("PR_Car_Tire", "#181A1D", metallic=0.0, rough_min=0.78, rough_max=0.92, ao_strength=0.30)
    mat_rim    = make_pbr_painted_steel("PR_Car_AlloyRim", "#A8B0B8", metallic=0.82, rough_min=0.22, rough_max=0.35, ao_strength=0.25)
    mat_trim   = make_pbr_painted_steel("PR_Car_BlackTrim", "#1D2024", metallic=0.08, rough_min=0.52, rough_max=0.70, ao_strength=0.30)
    mat_hl     = bpy.data.materials.get("PR_Car_Headlight") or bpy.data.materials.new("PR_Car_Headlight")
    mat_hl.use_nodes = True
    bsdf_hl = next(n for n in mat_hl.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf_hl.inputs["Base Color"].default_value = hex_lin("#EEF2F6")
    bsdf_hl.inputs["Roughness"].default_value = 0.08
    if "Coat Weight" in bsdf_hl.inputs:
        bsdf_hl.inputs["Coat Weight"].default_value = 1.0

    mat_tl = bpy.data.materials.get("PR_Car_Taillight") or bpy.data.materials.new("PR_Car_Taillight")
    mat_tl.use_nodes = True
    bsdf_tl = next(n for n in mat_tl.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf_tl.inputs["Base Color"].default_value = hex_lin("#8E1515")
    bsdf_tl.inputs["Roughness"].default_value = 0.12
    if "Coat Weight" in bsdf_tl.inputs:
        bsdf_tl.inputs["Coat Weight"].default_value = 1.0

    # Slots: [0:body, 1:glass, 2:tire, 3:rim, 4:trim, 5:headlight, 6:taillight]
    def _build_body(kind):
        bm = bmesh.new()
        if kind == "sedan":
            # Perfil sedan (4.65 x 1.84 x 1.44 m)
            prof_body = [(-2.30, 0.34), (-2.26, 0.94), (-1.70, 0.98), (1.35, 0.94), (2.25, 0.80), (2.32, 0.50), (2.26, 0.30), (-2.25, 0.30)]
            prof_cab  = [(-1.58, 0.94), (-0.98, 1.43), (0.35, 1.44), (1.28, 0.92)]
            _add_extruded_profile_x(bm, prof_body, 0.91, 0.86, 0)
            _add_extruded_profile_x(bm, prof_cab,  0.80, 0.67, 1)
            # Techo pintado + pilares
            _add_box_mat(bm, 0.0, -0.32, 1.43, 1.32, 1.34, 0.05, 0)
            # Parachoques, parrilla, faros, retrovisores
            _add_box_mat(bm, 0.0,  2.30, 0.42, 1.78, 0.12, 0.24, 4)
            _add_box_mat(bm, 0.0, -2.30, 0.42, 1.76, 0.12, 0.24, 4)
            _add_box_mat(bm, 0.0,  2.27, 0.68, 1.02, 0.08, 0.20, 4)
            for sx in (-0.68, 0.68):
                _add_box_mat(bm, sx,  2.26, 0.72, 0.34, 0.10, 0.14, 5)
                _add_box_mat(bm, sx, -2.26, 0.78, 0.38, 0.10, 0.14, 6)
                _add_box_mat(bm, sx * 1.32, 0.62, 1.06, 0.22, 0.12, 0.11, 0)
            w_rad, wy_f, wy_r, wx = 0.34, 1.42, -1.40, 0.86
        elif kind == "suv":
            # SUV moderno (4.78 x 1.94 x 1.72 m)
            prof_body = [(-2.36, 0.40), (-2.34, 1.06), (1.32, 1.06), (2.34, 0.94), (2.38, 0.56), (2.32, 0.36), (-2.30, 0.36)]
            prof_cab  = [(-2.12, 1.04), (-1.90, 1.70), (0.48, 1.72), (1.28, 1.04)]
            _add_extruded_profile_x(bm, prof_body, 0.96, 0.92, 0)
            _add_extruded_profile_x(bm, prof_cab,  0.86, 0.74, 1)
            _add_box_mat(bm, 0.0, -0.72, 1.71, 1.46, 2.34, 0.06, 0)
            _add_box_mat(bm, 0.0,  2.36, 0.48, 1.88, 0.14, 0.28, 4)
            _add_box_mat(bm, 0.0, -2.35, 0.48, 1.86, 0.14, 0.28, 4)
            _add_box_mat(bm, 0.0,  2.34, 0.80, 1.12, 0.10, 0.28, 4)
            for sx in (-0.74, 0.74):
                _add_box_mat(bm, sx,  2.33, 0.86, 0.36, 0.10, 0.16, 5)
                _add_box_mat(bm, sx, -2.33, 0.92, 0.38, 0.10, 0.20, 6)
                _add_box_mat(bm, sx * 1.32, 0.66, 1.18, 0.24, 0.14, 0.13, 0)
            w_rad, wy_f, wy_r, wx = 0.39, 1.48, -1.46, 0.91
        elif kind == "pickup":
            # Ford F-150 / F-250 (5.65 x 2.04 x 1.92 m, tipica flota SpaceX KSC!)
            prof_body = [(-2.80, 0.48), (-2.78, 1.24), (1.42, 1.24), (2.78, 1.16), (2.82, 0.64), (2.76, 0.42), (-2.74, 0.42)]
            prof_cab  = [(-0.62, 1.22), (-0.54, 1.90), (0.86, 1.90), (1.44, 1.22)]
            _add_extruded_profile_x(bm, prof_body, 1.01, 0.97, 0)
            _add_extruded_profile_x(bm, prof_cab,  0.91, 0.80, 1)
            _add_box_mat(bm, 0.0, 0.16, 1.90, 1.58, 1.42, 0.06, 0)
            # Caja trasera rebajada (bed liner oscuro)
            _add_box_mat(bm, 0.0, -1.72, 1.25, 1.72, 2.02, 0.06, 4)
            _add_box_mat(bm, 0.0,  2.80, 0.56, 1.98, 0.16, 0.30, 4)
            _add_box_mat(bm, 0.0, -2.80, 0.56, 1.96, 0.16, 0.28, 4)
            _add_box_mat(bm, 0.0,  2.79, 0.96, 1.24, 0.10, 0.38, 4)
            for sx in (-0.80, 0.80):
                _add_box_mat(bm, sx,  2.77, 0.98, 0.32, 0.10, 0.26, 5)
                _add_box_mat(bm, sx, -2.77, 0.98, 0.24, 0.10, 0.34, 6)
                _add_box_mat(bm, sx * 1.34, 1.02, 1.38, 0.28, 0.16, 0.18, 4)
            w_rad, wy_f, wy_r, wx = 0.43, 1.78, -1.76, 0.96
        elif kind == "van":
            # Furgoneta comercial blanca (5.45 x 2.04 x 2.38 m)
            prof_body = [(-2.72, 0.40), (-2.70, 2.32), (1.28, 2.32), (2.06, 1.44), (2.70, 1.22), (2.72, 0.52), (-2.68, 0.38)]
            _add_extruded_profile_x(bm, prof_body, 1.01, 0.90, 0)
            # Parabrisas + ventanas cabina
            _add_box_mat(bm, 0.0, 1.66, 1.84, 1.76, 0.86, 0.08, 1, rot_euler=(math.radians(-42.0), 0.0, 0.0))
            _add_box_mat(bm, 0.0, 1.46, 1.72, 1.94, 0.92, 0.58, 1)
            _add_box_mat(bm, 0.0,  2.71, 0.52, 1.96, 0.16, 0.30, 4)
            _add_box_mat(bm, 0.0, -2.71, 0.50, 1.96, 0.16, 0.28, 4)
            for sx in (-0.78, 0.78):
                _add_box_mat(bm, sx,  2.69, 0.94, 0.34, 0.10, 0.22, 5)
                _add_box_mat(bm, sx, -2.69, 1.02, 0.22, 0.10, 0.42, 6)
            w_rad, wy_f, wy_r, wx = 0.38, 1.72, -1.68, 0.95
        else:
            # Cybertruck Pro (5.68 x 2.04 x 1.80 m)
            prof = [(-2.82, 0.50), (-2.74, 1.32), (-0.36, 1.80), (1.68, 1.24), (2.84, 0.96), (2.82, 0.50)]
            _add_extruded_profile_x(bm, prof, 1.00, 0.90, 0)
            _add_box_mat(bm, 0.0,  0.66, 1.52, 1.72, 1.92, 0.06, 1, rot_euler=(math.radians(-15.5), 0.0, 0.0))
            _add_box_mat(bm, 0.0,  0.04, 1.34, 1.92, 2.08, 0.36, 1)
            _add_box_mat(bm, 0.0,  2.82, 0.56, 1.98, 0.14, 0.26, 4)
            _add_box_mat(bm, 0.0, -2.82, 0.56, 1.98, 0.14, 0.26, 4)
            _add_box_mat(bm, 0.0,  2.83, 0.93, 1.82, 0.06, 0.07, 5)
            _add_box_mat(bm, 0.0, -2.81, 1.26, 1.80, 0.06, 0.07, 6)
            w_rad, wy_f, wy_r, wx = 0.44, 1.82, -1.78, 0.94

        # 4 ruedas con llanta metalica
        for sx in (-wx, wx):
            _add_wheel_assembly(bm, sx, wy_f, w_rad, 0.26, 2, 3)
            _add_wheel_assembly(bm, sx, wy_r, w_rad, 0.26, 2, 3)

        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        return bm

    paint_specs = [
        ("white",  "#DCE0E6", 0.22, 0.24),
        ("silver", "#9EA6B0", 0.62, 0.22),
        ("grey",   "#4D535B", 0.52, 0.24),
        ("black",  "#14171B", 0.42, 0.20),
        ("navy",   "#1C324E", 0.52, 0.22),
        ("red",    "#7A1E1E", 0.48, 0.22),
        ("sand",   "#8E8372", 0.35, 0.26),
    ]
    paints = {k: make_pbr_car_paint(f"PR_CarPaint_{k}", hx, met, rgh) for k, hx, met, rgh in paint_specs}

    fleet = []
    # Crear combinaciones realistas (mas blancos/grises/negros/pickups como en KSC/SpaceX)
    combos = [
        ("sedan",  "white"), ("sedan",  "silver"), ("sedan",  "grey"), ("sedan",  "black"), ("sedan", "navy"), ("sedan", "red"),
        ("suv",    "white"), ("suv",    "silver"), ("suv",    "grey"), ("suv",    "black"), ("suv",   "navy"), ("suv",   "sand"),
        ("pickup", "white"), ("pickup", "white"),  ("pickup", "grey"), ("pickup", "black"), ("pickup","silver"),
        ("van",    "white"), ("van",    "silver"),
        ("cyber",  "silver"),
    ]
    base_bms = {k: _build_body(k) for k in ("sedan", "suv", "pickup", "van", "cyber")}
    for kind, pkey in combos:
        me_name = f"PR_Vehicle_{kind}_{pkey}"
        me = bpy.data.meshes.get(me_name)
        if me is None:
            me = bpy.data.meshes.new(me_name)
            base_bms[kind].to_mesh(me)
            for mt in (paints[pkey], mat_glass, mat_tire, mat_rim, mat_trim, mat_hl, mat_tl):
                me.materials.append(mt)
        fleet.append(me)
    for bm in base_bms.values():
        bm.free()
    return fleet


def build_photoreal_cybertruck(name, col, parent, loc, rot_z, steel=True, has_camera_rig=False):
    """Tesla Cybertruck de escolta detallado (acero inoxidable cepillado o negro mate)."""
    bm = bmesh.new()
    prof = [(-2.82, 0.50), (-2.74, 1.32), (-0.36, 1.80), (1.68, 1.24), (2.84, 0.96), (2.82, 0.50)]
    _add_extruded_profile_x(bm, prof, 1.00, 0.90, 0)
    # Parabrisas, cristales laterales, pilares, parachoques, barras LED
    _add_box_mat(bm, 0.0,  0.66, 1.52, 1.72, 1.92, 0.06, 1, rot_euler=(math.radians(-15.5), 0.0, 0.0))
    _add_box_mat(bm, 0.0,  0.04, 1.34, 1.92, 2.08, 0.36, 1)
    _add_box_mat(bm, 0.0,  2.82, 0.56, 1.98, 0.15, 0.28, 4)
    _add_box_mat(bm, 0.0, -2.82, 0.56, 1.98, 0.15, 0.28, 4)
    # Pasos de rueda trapezoidales negros
    for sx in (-0.98, 0.98):
        for wy in (-1.78, 1.82):
            _add_box_mat(bm, sx, wy, 0.88, 0.12, 1.02, 0.10, 4)
    _add_box_mat(bm, 0.0,  2.84, 0.93, 1.82, 0.06, 0.07, 5)
    _add_box_mat(bm, 0.0, -2.82, 1.26, 1.80, 0.06, 0.07, 6)
    for sx in (-0.94, 0.94):
        _add_wheel_assembly(bm, sx,  1.82, 0.44, 0.30, 2, 3)
        _add_wheel_assembly(bm, sx, -1.78, 0.44, 0.30, 2, 3)
    if has_camera_rig:
        _add_box_mat(bm, 0.0, -1.60, 1.62, 0.90, 0.72, 0.48, 4)
        _add_box_mat(bm, 0.0, -1.60, 2.18, 0.22, 0.22, 0.72, 4)
        _add_box_mat(bm, 0.0, -1.60, 2.58, 0.96, 0.40, 0.38, 2)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()

    mat_body = (
        make_pbr_painted_steel("PR_Cyber_Steel", "#B8BEC6", metallic=0.88, rough_min=0.22, rough_max=0.34, ao_strength=0.25)
        if steel else
        make_pbr_painted_steel("PR_Cyber_MatteBlack", "#16181C", metallic=0.18, rough_min=0.45, rough_max=0.60, ao_strength=0.25)
    )
    mat_glass = make_pbr_glass("PR_Car_Glass", "#0E161E", rough=0.04)
    mat_tire  = make_pbr_painted_steel("PR_Car_Tire", "#181A1D", metallic=0.0, rough_min=0.78, rough_max=0.92, ao_strength=0.30)
    mat_rim   = make_pbr_painted_steel("PR_Car_AlloyRim", "#34383E", metallic=0.65, rough_min=0.30, rough_max=0.45, ao_strength=0.25)
    mat_trim  = make_pbr_painted_steel("PR_Car_BlackTrim", "#1D2024", metallic=0.08, rough_min=0.52, rough_max=0.70, ao_strength=0.30)
    mat_hl    = bpy.data.materials.get("PR_Car_Headlight") or make_pbr_car_paint("PR_Car_Headlight", "#EEF2F6", 0.0, 0.1)
    mat_tl    = bpy.data.materials.get("PR_Car_Taillight") or make_pbr_car_paint("PR_Car_Taillight", "#961616", 0.0, 0.15)
    for mt in (mat_body, mat_glass, mat_tire, mat_rim, mat_trim, mat_hl, mat_tl):
        me.materials.append(mt)

    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    ob.parent = parent
    ob.location = loc
    ob.rotation_euler = (0.0, 0.0, rot_z)
    return ob


# ==============================================================================
# 5. GRUAS FOTORREALISTAS (MOVIL LIEBHERR LTM + CRAWLER CELOSIA LIEBHERR LR)
# ==============================================================================
def _add_cyl_between(bm, p0, p1, r0, r1=None, segs=10, mat_idx=0):
    if r1 is None:
        r1 = r0
    v0, v1 = Vector(p0), Vector(p1)
    dv = v1 - v0
    L = dv.length
    if L < 1e-5:
        return
    q = dv.normalized().to_track_quat("Z", "Y")
    M = Matrix.Translation((v0 + v1) * 0.5) @ q.to_matrix().to_4x4()
    ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r0, radius2=r1, depth=L, matrix=M)
    vset = set(ret["verts"])
    for f in {f for v in vset for f in v.link_faces}:
        if all(v in vset for v in f.verts):
            f.material_index = mat_idx
            f.smooth = True


def build_photoreal_mobile_crane(name, col, parent, loc, rot_z_deg=25.0):
    """
    Grua movil telescopica SpaceX estilo Liebherr LTM 1250 (6 ejes, cabina acristalada,
    estabilizadores con placas de reparto, contrapesos apilados, cilindro hidraulico,
    4 tramos telescopicos con collarines, poleas, 4 ramales de cable y pasteca/gancho).
    """
    bm = bmesh.new()
    # Slots: [0:white, 1:dark_steel, 2:blue_accent, 3:yellow_safety, 4:glass, 5:rubber, 6:chrome_hyd]
    # Bastidor principal 6 ejes + cubierta antideslizante
    _add_box_mat(bm, 0.0, -0.3, 1.32, 2.95, 14.8, 0.85, 1)
    _add_box_mat(bm, 0.0, -0.3, 1.82, 3.05, 14.6, 0.16, 0)
    # Cabina de conduccion delantera (baja, ancha, panoramica)
    _add_box_mat(bm, 0.0, 6.25, 2.30, 2.85, 2.45, 1.65, 0)
    _add_box_mat(bm, 0.0, 7.46, 2.52, 2.60, 0.14, 0.96, 4)
    _add_box_mat(bm, 0.0, 6.35, 2.52, 2.92, 1.45, 0.88, 4)
    _add_box_mat(bm, 0.0, 7.50, 1.68, 2.88, 0.18, 0.34, 1)  # parachoques
    # 6 ejes (12 neumaticos grandes todoterreno + guardabarros)
    for wy in (-6.0, -4.2, -2.4, 0.8, 2.6, 4.4):
        for sx in (-1.45, 1.45):
            _add_wheel_assembly(bm, sx, wy, 0.72, 0.46, 5, 1)
        _add_box_mat(bm, 0.0, wy, 1.54, 3.18, 1.56, 0.10, 1)

    # 4 estabilizadores hidraulicos desplegados con placas de reparto de madera/acero
    for sy in (-5.2, 3.6):
        _add_box_mat(bm, 0.0, sy, 1.10, 8.6, 0.56, 0.48, 3)
        _add_box_mat(bm, 0.0, sy, 1.10, 4.4, 0.66, 0.58, 1)
        for sx in (-4.15, 4.15):
            _add_cyl_between(bm, (sx, sy, 1.25), (sx, sy, 0.32), 0.24, 0.22, segs=10, mat_idx=1)
            _add_cyl_between(bm, (sx, sy, 0.32), (sx, sy, 0.16), 0.16, 0.16, segs=10, mat_idx=6)
            _add_box_mat(bm, sx, sy, 0.08, 1.45, 1.45, 0.16, 1)

    # Corona de giro + superestructura giratoria + cabina de operador acristalada
    _add_cyl_between(bm, (0, -1.4, 1.85), (0, -1.4, 2.35), 1.38, 1.38, segs=18, mat_idx=1)
    _add_box_mat(bm, 0.0, -2.4, 3.15, 2.90, 6.4, 1.65, 0)
    _add_box_mat(bm, 0.0, -2.4, 3.62, 2.94, 6.2, 0.28, 2)  # franja azul SpaceX
    # Cabina de gruista a la izquierda (+X) con cristales inclinados
    _add_box_mat(bm, 1.88, -0.4, 3.25, 1.18, 2.65, 1.85, 0)
    _add_box_mat(bm, 1.88,  0.94, 3.40, 1.02, 0.12, 1.35, 4)
    _add_box_mat(bm, 2.48, -0.2, 3.40, 0.10, 2.10, 1.22, 4)
    # Contrapesos modulares apilados en la trasera
    for ci in range(4):
        _add_box_mat(bm, 0.0, -6.15, 2.38 + ci * 0.42, 3.20, 1.45, 0.36, 1 if ci % 2 == 0 else 0)
    _add_box_mat(bm, 0.0, -6.92, 3.00, 3.10, 0.10, 0.28, 3)

    # Pluma telescopica de 4 tramos con collarines + cilindro hidraulico cromado
    p_base = Vector((0.0, -4.4, 3.85))
    b_dir  = Vector((0.0, 0.56, 0.828)).normalized()
    b_up   = Vector((0.0, -0.828, 0.56)).normalized()
    el_rot = (-math.atan2(b_dir.y, b_dir.z), 0.0, 0.0)
    segments = [
        (0.0, 14.0, 1.18, 1.38, 0),
        (13.8, 22.0, 0.96, 1.14, 0),
        (21.8, 28.5, 0.78, 0.94, 0),
        (28.3, 33.5, 0.62, 0.76, 2),
    ]
    for s0, s1, wx, wz, midx in segments:
        mid = p_base + b_dir * ((s0 + s1) * 0.5)
        _add_box_mat(bm, mid.x, mid.y, mid.z, wx, wz, s1 - s0, midx, rot_euler=el_rot)
        # Collarin de union entre tramos
        col_p = p_base + b_dir * s1
        _add_box_mat(bm, col_p.x, col_p.y, col_p.z, wx + 0.14, wz + 0.14, 0.42, 1, rot_euler=el_rot)

    # Cilindro hidraulico principal de elevacion (camisa negra + vastago cromado)
    cyl_a = Vector((0.0, -0.8, 2.95))
    cyl_b = p_base + b_dir * 9.5 - b_up * 0.65
    cyl_m = cyl_a.lerp(cyl_b, 0.56)
    _add_cyl_between(bm, cyl_a, cyl_m, 0.26, 0.26, segs=12, mat_idx=1)
    _add_cyl_between(bm, cyl_m, cyl_b, 0.17, 0.17, segs=12, mat_idx=6)

    # Cabeza de poleas + 4 ramales de cable + pasteca y gancho industrial
    tip = p_base + b_dir * 33.8
    _add_box_mat(bm, tip.x, tip.y, tip.z, 0.88, 1.15, 0.95, 1, rot_euler=el_rot)
    hook_z = 12.8
    for dx in (-0.22, -0.08, 0.08, 0.22):
        _add_cyl_between(bm, (tip.x + dx, tip.y + 0.4, tip.z - 0.2), (tip.x + dx * 0.8, tip.y + 0.4, hook_z + 1.1), 0.025, 0.025, segs=6, mat_idx=1)
    # Pasteca amarillo/negro + gancho forjado
    _add_box_mat(bm, tip.x, tip.y + 0.4, hook_z + 0.55, 0.56, 0.78, 1.15, 3)
    _add_box_mat(bm, tip.x, tip.y + 0.4, hook_z + 0.55, 0.60, 0.82, 0.28, 1)
    _add_cyl_between(bm, (tip.x, tip.y + 0.4, hook_z), (tip.x, tip.y + 0.4, hook_z - 0.65), 0.10, 0.10, segs=8, mat_idx=1)
    _add_cyl_between(bm, (tip.x, tip.y + 0.4, hook_z - 0.65), (tip.x, tip.y + 0.78, hook_z - 1.05), 0.09, 0.07, segs=8, mat_idx=1)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()

    mats = [
        make_pbr_painted_steel("PR_Crane_White",      "#DCE0E6", metallic=0.22, rough_min=0.32, rough_max=0.52),
        make_pbr_painted_steel("PR_Crane_DarkSteel",  "#22262C", metallic=0.52, rough_min=0.40, rough_max=0.64),
        make_pbr_painted_steel("PR_Crane_SpaceXBlue", "#1C4366", metallic=0.28, rough_min=0.34, rough_max=0.52),
        make_pbr_painted_steel("PR_Crane_Yellow",     "#C9921A", metallic=0.22, rough_min=0.38, rough_max=0.58),
        make_pbr_glass("PR_Crane_Glass", "#101D26", rough=0.05),
        make_pbr_painted_steel("PR_Car_Tire",         "#181A1D", metallic=0.0,  rough_min=0.78, rough_max=0.92),
        make_pbr_painted_steel("PR_Chrome_Hyd",       "#CFD5DC", metallic=0.94, rough_min=0.08, rough_max=0.16),
    ]
    for mt in mats:
        me.materials.append(mt)

    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    ob.parent = parent
    ob.location = loc
    ob.rotation_euler = (0.0, 0.0, math.radians(rot_z_deg))
    return ob


def build_photoreal_crawler_crane(
    name,
    col,
    parent,
    loc,
    yaw_deg=0.0,
    boom_len=65.0,
    boom_elev_deg=68.0,
    jib_len=0.0,
    jib_elev_deg=32.0,
    scale=1.0,
    has_superlift=False,
    color_hex="#A4301C",
):
    """
    Grua crawler de celosia fotorrealista (estilo Liebherr LR / Manitowoc):
    tren de orugas con zapatas y rodillos, pasarelas con barandillas, casa de maquinas con
    rejillas y cabina panoramica acristalada, tambores, mastil derrick, celosia detallada,
    tirantes multiples, poleas y pasteca con 4 ramales de cable.
    """
    bm = bmesh.new()
    s = float(scale)
    # Slots: [0:crane_red, 1:dark_steel, 2:yellow_trim, 3:glass, 4:white_cab, 5:cable_steel]

    # 1) Orugas pesadas detalladas (viga lateral + ruedas motrices/tensoras + zapatas)
    track_L = 11.5 * s
    for sx in (-3.9 * s, 3.9 * s):
        _add_box_mat(bm, sx, 0.0, 1.05 * s, 1.85 * s, track_L, 1.65 * s, 1)
        _add_cyl_between(bm, (sx - 0.98 * s, -track_L * 0.5, 1.05 * s), (sx + 0.98 * s, -track_L * 0.5, 1.05 * s), 0.92 * s, segs=14, mat_idx=1)
        _add_cyl_between(bm, (sx - 0.98 * s,  track_L * 0.5, 1.05 * s), (sx + 0.98 * s,  track_L * 0.5, 1.05 * s), 0.92 * s, segs=14, mat_idx=1)
        # Costillas de zapatas a lo largo de la cadena superior e inferior
        n_pads = 14
        for ip in range(n_pads):
            py = -track_L * 0.46 + ip * (track_L * 0.92 / (n_pads - 1))
            _add_box_mat(bm, sx, py, 1.92 * s, 2.02 * s, 0.32 * s, 0.12 * s, 1)
            _add_box_mat(bm, sx, py, 0.08 * s, 2.02 * s, 0.32 * s, 0.14 * s, 1)

    # Chasis central en X + lastre central + corona de giro
    _add_box_mat(bm, 0.0, 0.0, 1.45 * s, 6.8 * s, 5.2 * s, 1.25 * s, 1)
    _add_cyl_between(bm, (0, 0, 2.05 * s), (0, 0, 2.75 * s), 2.55 * s, 2.55 * s, segs=20, mat_idx=1)

    # 2) Casa de maquinas + pasarelas + barandillas amarillas + cabina acristalada
    _add_box_mat(bm, 0.0, -1.6 * s, 4.45 * s, 4.8 * s, 10.6 * s, 3.10 * s, 0)
    # Rejillas de refrigeracion y paneles laterales
    for ry in (-4.8 * s, -2.4 * s, 0.0):
        _add_box_mat(bm, -2.45 * s, ry, 4.65 * s, 0.14 * s, 1.75 * s, 1.45 * s, 1)
        _add_box_mat(bm,  2.45 * s, ry, 4.65 * s, 0.14 * s, 1.75 * s, 1.45 * s, 1)
    # Pasarelas y barandillas de seguridad
    for sx in (-2.85 * s, 2.85 * s):
        _add_box_mat(bm, sx, -1.6 * s, 2.95 * s, 0.72 * s, 9.6 * s, 0.12 * s, 1)
        _add_box_mat(bm, sx + (0.32 * s if sx > 0 else -0.32 * s), -1.6 * s, 3.95 * s, 0.08 * s, 9.6 * s, 0.08 * s, 2)
    # Cabina panoramica blanca/gris con cristales amplios a estribor
    _add_box_mat(bm, 3.15 * s, 2.6 * s, 4.45 * s, 1.85 * s, 3.35 * s, 2.55 * s, 4)
    _add_box_mat(bm, 3.15 * s, 4.30 * s, 4.65 * s, 1.62 * s, 0.12 * s, 1.75 * s, 3)
    _add_box_mat(bm, 4.10 * s, 2.8 * s, 4.65 * s, 0.10 * s, 2.65 * s, 1.55 * s, 3)
    # Tambores de cabrestante visibles en el frente superior
    _add_cyl_between(bm, (-1.6 * s, 0.6 * s, 6.25 * s), (1.6 * s, 0.6 * s, 6.25 * s), 0.72 * s, segs=14, mat_idx=1)

    # Contrapesos traseros apilados (placas oscuras + banda amarilla)
    for ci in range(6):
        _add_box_mat(bm, 0.0, -7.8 * s, (2.6 + ci * 0.56) * s, 5.8 * s, 2.3 * s, 0.48 * s, 1 if ci % 2 == 0 else 0)
    _add_box_mat(bm, 0.0, -9.0 * s, 3.2 * s, 5.6 * s, 0.10 * s, 0.36 * s, 2)

    # 3) Mastil A-frame + Mastil Derrick trasero
    a_top = Vector((0.0, -3.2 * s, 12.2 * s))
    _add_cyl_between(bm, (-1.8 * s, -4.8 * s, 5.8 * s), a_top + Vector((-0.9 * s, 0, 0)), 0.22 * s, 0.18 * s, segs=8, mat_idx=0)
    _add_cyl_between(bm, ( 1.8 * s, -4.8 * s, 5.8 * s), a_top + Vector(( 0.9 * s, 0, 0)), 0.22 * s, 0.18 * s, segs=8, mat_idx=0)
    _add_cyl_between(bm, a_top + Vector((-1.1 * s, 0, 0)), a_top + Vector((1.1 * s, 0, 0)), 0.24 * s, segs=8, mat_idx=1)

    d_len = (34.0 if has_superlift else 16.0) * s
    d_top = Vector((0.0, -6.5 * s if has_superlift else -4.0 * s, 5.8 * s + d_len))
    for sx in (-1.3 * s, 1.3 * s):
        _add_cyl_between(bm, (sx, -3.5 * s, 5.8 * s), d_top + Vector((sx * 0.45, 0, 0)), 0.24 * s, 0.16 * s, segs=7, mat_idx=0)
    # Carro de contrapeso suspendido Superlift (para la mega-grua de Roberts Road)
    if has_superlift:
        tray_y = -15.5 * s
        _add_box_mat(bm, 0.0, tray_y, 1.35 * s, 7.6 * s, 5.6 * s, 0.70 * s, 1)
        for sx in (-2.4 * s, 0.0, 2.4 * s):
            for ci in range(5):
                _add_box_mat(bm, sx, tray_y, (2.0 + ci * 0.62) * s, 2.1 * s, 4.8 * s, 0.54 * s, 1 if ci % 2 == 0 else 4)
        for sx in (-0.6 * s, 0.6 * s):
            _add_cyl_between(bm, (sx, tray_y, 5.2 * s), d_top + Vector((sx, 0, 0)), 0.09 * s, segs=6, mat_idx=5)

    # 4) Pluma principal de celosia (4 cordones + diagonales + travesanos + cabeza de poleas)
    base_pt = Vector((0.0, 2.6 * s, 5.2 * s))
    el = math.radians(boom_elev_deg)
    b_dir = Vector((0.0, math.cos(el), math.sin(el)))
    b_up  = Vector((0.0, -math.sin(el), math.cos(el)))
    b_rt  = Vector((1.0, 0.0, 0.0))

    tip_pt = base_pt + b_dir * boom_len
    hw_b = 1.45 * s
    hw_t = 0.95 * s
    n_bays = max(12, int(boom_len / (4.2 * s)))
    prev_ring = None
    for k in range(n_bays + 1):
        t = k / n_bays
        c = base_pt + b_dir * (boom_len * t)
        hw = hw_b * (1.0 - t) + hw_t * t
        ring = [c - b_rt * hw - b_up * hw, c + b_rt * hw - b_up * hw, c + b_rt * hw + b_up * hw, c - b_rt * hw + b_up * hw]
        if prev_ring is not None:
            for ci in range(4):
                ci2 = (ci + 1) % 4
                _add_cyl_between(bm, prev_ring[ci], ring[ci], 0.13 * s, segs=6, mat_idx=0)
                _add_cyl_between(bm, ring[ci], ring[ci2], 0.075 * s, segs=5, mat_idx=0)
                _add_cyl_between(bm, prev_ring[ci], ring[ci2], 0.07 * s, segs=5, mat_idx=0)
        prev_ring = ring

    # Tirantes dobles (pendants) desde derrick hasta punta de pluma
    for sx in (-0.65 * s, 0.65 * s):
        _add_cyl_between(bm, d_top + Vector((sx * 0.7, 0, 0)), tip_pt + b_rt * sx, 0.065 * s, segs=6, mat_idx=5)

    # Cabeza de poleas en punta
    _add_box_mat(bm, tip_pt.x, tip_pt.y, tip_pt.z, 1.4 * s, 1.5 * s, 1.2 * s, 1)

    # 5) Plumin abatible opcional + cables y pasteca/gancho
    hook_anchor = tip_pt
    if jib_len > 1.0:
        jel = math.radians(jib_elev_deg)
        j_dir = Vector((0.0, math.cos(jel), math.sin(jel)))
        j_up  = Vector((0.0, -math.sin(jel), math.cos(jel)))
        j_tip = tip_pt + j_dir * jib_len
        n_jb = max(7, int(jib_len / (4.0 * s)))
        j_prev = None
        for k in range(n_jb + 1):
            t = k / n_jb
            c = tip_pt + j_dir * (jib_len * t)
            hw = (0.95 * (1.0 - t) + 0.58 * t) * s
            ring = [c - b_rt * hw - j_up * hw, c + b_rt * hw - j_up * hw, c + b_rt * hw + j_up * hw, c - b_rt * hw + j_up * hw]
            if j_prev is not None:
                for ci in range(4):
                    ci2 = (ci + 1) % 4
                    _add_cyl_between(bm, j_prev[ci], ring[ci], 0.10 * s, segs=5, mat_idx=0)
                    _add_cyl_between(bm, j_prev[ci], ring[ci2], 0.06 * s, segs=4, mat_idx=0)
            j_prev = ring
        # Mastil strut del plumin + tirantes
        strut_top = tip_pt + (b_up + j_up).normalized() * (12.0 * s)
        _add_cyl_between(bm, tip_pt, strut_top, 0.14 * s, segs=6, mat_idx=0)
        _add_cyl_between(bm, strut_top, j_tip, 0.055 * s, segs=5, mat_idx=5)
        hook_anchor = j_tip

    hook_z = max(8.0 * s, hook_anchor.z - min(42.0 * s, hook_anchor.z * 0.42))
    for dx in (-0.18 * s, 0.18 * s):
        _add_cyl_between(bm, (hook_anchor.x + dx, hook_anchor.y, hook_anchor.z), (hook_anchor.x + dx, hook_anchor.y, hook_z + 1.2 * s), 0.04 * s, segs=5, mat_idx=5)
    _add_box_mat(bm, hook_anchor.x, hook_anchor.y, hook_z + 0.6 * s, 0.95 * s, 1.15 * s, 1.55 * s, 2)
    _add_box_mat(bm, hook_anchor.x, hook_anchor.y, hook_z + 0.6 * s, 1.00 * s, 1.20 * s, 0.34 * s, 1)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()

    mats = [
        make_pbr_painted_steel(f"PR_Crawler_Red_{color_hex}", color_hex, metallic=0.28, rough_min=0.38, rough_max=0.60),
        make_pbr_painted_steel("PR_Crane_DarkSteel", "#22262C", metallic=0.52, rough_min=0.40, rough_max=0.64),
        make_pbr_painted_steel("PR_Crane_Yellow",    "#C9921A", metallic=0.22, rough_min=0.38, rough_max=0.58),
        make_pbr_glass("PR_Crane_Glass", "#101D26", rough=0.05),
        make_pbr_painted_steel("PR_Crane_White",     "#DCE0E6", metallic=0.22, rough_min=0.32, rough_max=0.52),
        make_pbr_painted_steel("PR_Wire_Cable",      "#3B4046", metallic=0.72, rough_min=0.36, rough_max=0.54),
    ]
    for mt in mats:
        me.materials.append(mt)

    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    ob.parent = parent
    ob.location = loc
    ob.rotation_euler = (0.0, 0.0, math.radians(yaw_deg))
    return ob


# ==============================================================================
# 6. PROPS INDUSTRIALES REALISTAS (CONTENEDORES ISO 3D, JERSEY, HVAC, FAROLAS)
# ==============================================================================
def build_iso_container_meshes():
    """Crea mallas instanciables de contenedores ISO 40ft (12.2m) y 20ft (6.1m) con paredes corrugadas 3D."""
    palette = {
        "white": "#CFD4DA",
        "blue":  "#203F60",
        "grey":  "#5A6069",
        "rust":  "#783C28",
        "green": "#2B4A38",
    }
    mat_dark = make_pbr_painted_steel("PR_ISO_Hardware", "#24282E", metallic=0.55, rough_min=0.42, rough_max=0.65)
    meshes = {}
    for size_name, L in (("40ft", 12.19), ("20ft", 6.06)):
        W, H = 2.44, 2.59
        bm = bmesh.new()
        # Cuerpo principal + bastidor superior/inferior + 4 postes esquineros con corner castings
        _add_box_mat(bm, 0.0, 0.0, H * 0.5, L - 0.16, W - 0.12, H - 0.18, 0)
        for sx in (-L * 0.5 + 0.09, L * 0.5 - 0.09):
            for sy in (-W * 0.5 + 0.09, W * 0.5 - 0.09):
                _add_box_mat(bm, sx, sy, H * 0.5, 0.18, 0.18, H, 0)
                _add_box_mat(bm, sx, sy, 0.10, 0.22, 0.22, 0.20, 1)
                _add_box_mat(bm, sx, sy, H - 0.10, 0.22, 0.22, 0.20, 1)
        # Largueros superior e inferior
        for sy in (-W * 0.5 + 0.08, W * 0.5 - 0.08):
            _add_box_mat(bm, 0.0, sy, 0.10, L, 0.16, 0.20, 0)
            _add_box_mat(bm, 0.0, sy, H - 0.09, L, 0.16, 0.18, 0)
        # Nervaduras corrugadas 3D en ambos costados (visibles en silueta y sombras!)
        n_ribs = int(L / 0.42)
        for ir in range(1, n_ribs):
            rx = -L * 0.5 + 0.22 + ir * ((L - 0.44) / n_ribs)
            _add_box_mat(bm, rx, -W * 0.5 + 0.04, H * 0.5, 0.14, 0.08, H - 0.36, 0)
            _add_box_mat(bm, rx,  W * 0.5 - 0.04, H * 0.5, 0.14, 0.08, H - 0.36, 0)
        # 4 barras verticales de cierre en la puerta (+X)
        for dy in (-0.82, -0.32, 0.32, 0.82):
            _add_cyl_between(bm, (L * 0.5 + 0.02, dy, 0.24), (L * 0.5 + 0.02, dy, H - 0.24), 0.028, segs=6, mat_idx=1)

        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        for ckey, hx in palette.items():
            mat_c = make_pbr_corrugated_facade(f"PR_ISO_{ckey}", hx, tile_m=2.2, metallic=0.28, rough_min=0.44, rough_max=0.72, ao_dist=1.8)
            me_name = f"PR_ISOContainer_{size_name}_{ckey}"
            me = bpy.data.meshes.get(me_name)
            if me is None:
                me = bpy.data.meshes.new(me_name)
                bm.to_mesh(me)
                me.materials.append(mat_c)
                me.materials.append(mat_dark)
            meshes[(size_name, ckey)] = me
        bm.free()
    return meshes


def add_jersey_barrier_mesh(bm, cx, cy, z0, length=5.4, rot_z=0.0, mat_concrete_idx=0, mat_stripe_idx=1):
    """Barrera New Jersey real con perfil trapezoidal escalonado (base 0.66m -> corona 0.20m)."""
    prof_xz = [
        (-0.33, 0.0), (0.33, 0.0),
        (0.31, 0.16), (0.16, 0.38),
        (0.10, 0.96), (-0.10, 0.96),
        (-0.16, 0.38), (-0.31, 0.16),
    ]
    M = Matrix.Translation((cx, cy, z0)) @ Matrix.Rotation(rot_z, 4, "Z")
    hy = length * 0.5
    v0 = [bm.verts.new(M @ Vector((px, -hy, pz))) for (px, pz) in prof_xz]
    v1 = [bm.verts.new(M @ Vector((px,  hy, pz))) for (px, pz) in prof_xz]
    n = len(prof_xz)
    f0 = bm.faces.new(list(reversed(v0))); f0.material_index = mat_concrete_idx
    f1 = bm.faces.new(v1); f1.material_index = mat_concrete_idx
    for i in range(n):
        j = (i + 1) % n
        f = bm.faces.new((v0[i], v0[j], v1[j], v1[i]))
        f.material_index = mat_concrete_idx
    # Reflector superior amarillo discreto en extremos y centro
    for dy in (-hy + 0.45, 0.0, hy - 0.45):
        p = M @ Vector((0.0, dy, 0.985))
        _add_box_mat(bm, p.x, p.y, p.z, 0.14, 0.32, 0.05, mat_stripe_idx, rot_euler=(0.0, 0.0, rot_z))


def add_detailed_hvac_unit(bm, cx, cy, z0, sx=3.4, sy=2.3, sz=1.25, mat_body=0, mat_dark=1):
    """Unidad HVAC industrial de cubierta con zocalo, 2 rejillas de ventilador oscuras y conducto."""
    _add_box_mat(bm, cx, cy, z0 + 0.15, sx + 0.25, sy + 0.25, 0.30, mat_dark)
    _add_box_mat(bm, cx, cy, z0 + 0.30 + sz * 0.5, sx, sy, sz, mat_body)
    # 2 ventiladores circulares hundidos en la tapa superior
    for dx in (-sx * 0.24, sx * 0.24):
        _add_cyl_between(bm, (cx + dx, cy, z0 + 0.30 + sz), (cx + dx, cy, z0 + 0.30 + sz + 0.14), min(sx, sy) * 0.28, segs=12, mat_idx=mat_dark)
    # Rejilla lateral de admision
    _add_box_mat(bm, cx + sx * 0.51, cy, z0 + 0.30 + sz * 0.5, 0.06, sy * 0.72, sz * 0.62, mat_dark)


def add_detailed_floodlight_tower(bm, lx, ly, z0, height=26.5, mat_galv=0, mat_dark=1, mat_yellow=2, mat_emit=3):
    """Torre de iluminacion portuaria troncoconica con base protectora, plataforma y 8 proyectores LED."""
    _add_cyl_between(bm, (lx, ly, z0), (lx, ly, z0 + 1.15), 0.52, 0.46, segs=12, mat_idx=mat_yellow)
    _add_cyl_between(bm, (lx, ly, z0 + 1.15), (lx, ly, z0 + height), 0.30, 0.14, segs=12, mat_idx=mat_galv)
    # Plataforma de mantenimiento + cruceta + 8 focos LED individuales
    zt = z0 + height
    _add_box_mat(bm, lx, ly, zt - 0.8, 1.35, 1.15, 0.12, mat_dark)
    _add_box_mat(bm, lx, ly, zt + 0.25, 3.8, 0.24, 0.28, mat_dark)
    _add_box_mat(bm, lx, ly, zt + 0.95, 3.4, 0.22, 0.24, mat_dark)
    for row_z in (zt + 0.25, zt + 0.95):
        for fx in (-1.35, -0.45, 0.45, 1.35):
            _add_box_mat(bm, lx + fx, ly - 0.18, row_z, 0.56, 0.28, 0.38, mat_dark)
            _add_box_mat(bm, lx + fx, ly - 0.33, row_z, 0.46, 0.05, 0.28, mat_emit)
