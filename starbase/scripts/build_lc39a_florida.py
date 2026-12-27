# -*- coding: utf-8 -*-
"""
build_lc39a_florida.py
Generador arquitectónico e industrial completo del Launch Complex 39A (LC-39A),
Kennedy Space Center, Florida — Blender 5.1.2 (escala real 1:1, Z-up, 1u = 1.0 m).

Origen de coordenadas (0, 0, 0):
  - Centro del punto de lanzamiento histórico de Falcon 9 (28.608389 N, 80.604333 W)
  - Z = 0.0 m: rasante nivelada interior del complejo LC-39A
  - +X = Este, +Y = Norte, +Z = Arriba

Características principales:
  - Reutiliza íntegramente (append) la plataforma de Starship existente en
    `pad2_complex_assembly.blend` (`pad2_complex_assembly_Root`, 147.02 m, OLM +
    trinchera bicameral + Chopsticks + SQD), posicionada en (+205, +15, 0) rot_z = -50°.
  - Complejo histórico Falcon 9 / Apollo-Shuttle: meseta elevada Z=+14.6 m, rampa
    Crawlerway con doble vía TE, trinchera N-S, muro PTCR Este con pilastras,
    torre FSS negra de 106 m + pararrayos de 24.4 m, Crew Access Arm blanco cerrado
    a Z=+80 m, bastidor de lanzamiento y HIF (Horizontal Integration Facility) al Sur.
  - Hitos LC-39A: Torre de agua Sound Suppression blanca (88.4 m), esfera criogénica
    LOX Noroeste (Ø 21 m) y colección conmutable de granja de tanques Starship 2026.
  - 5 estanques de retención excavados con agua PBR reflectante (2 azules junto a
    Starship, 1 verde sur-centro, búmeran oscuro NW y estanque trinchera Norte).
  - Entorno costero de Merritt Island (32 km × 32 km): marismas, lagunas costeras,
    vegetación subtropical, carretera de playa, playa de arena y Océano Atlántico
    continuo hasta el horizonte con cielo diurno procedural de Florida.
  - Plataformas despejadas (sin vehículos) y cámaras estáticas (sin animación).
"""

import math
import os
import random
import sys
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
import env_photoreal_kit as epk

# ==============================================================================
# RUTAS DEL PROYECTO
# ==============================================================================
PAD2_BLEND_PATH = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\pad2_complex_assembly.blend"
OUTPUT_BLEND_PATH = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\florida\lc39a_florida.blend"

# Posición y orientación verificada de la plataforma de Starship en LC-39A
STARSHIP_POS = Vector((205.0, 15.0, 0.0))
STARSHIP_ROT_Z_DEG = -50.0
STARSHIP_ROT_Z = math.radians(STARSHIP_ROT_Z_DEG)

# Polígono octogonal exterior del complejo LC-39A (antihorario, metros desde Falcon 9)
LC39A_OCTAGON = [
    (-150.0, -275.0),  # SW (oeste del HIF)
    ( 160.0, -275.0),  # SE (este del HIF)
    ( 345.0, -135.0),  # ESE (rodeando estanques azules)
    ( 360.0,  170.0),  # ENE (este de Starship y canal azul)
    ( 190.0,  280.0),  # NE
    (-160.0,  280.0),  # NW-Norte
    (-325.0,  210.0),  # NW (rodeando esfera LOX en -265, +195)
    (-325.0,  -40.0),  # Oeste (rodeando estanque búmeran)
]

# Dirección perpendicular a la costa Atlántica (hacia ENE, normalizada)
COAST_NX = 0.79
COAST_NY = 0.6131  # sqrt(1 - 0.79^2)


# ==============================================================================
# UTILIDADES DE COLOR, NODOS PBR Y GEOMETRÍA BMESH
# ==============================================================================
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


def get_bsdf(mat):
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return bsdf


def make_simple_pbr(name, color_hex, metallic=0.0, roughness=0.65, noise_scale=0.0, bump_strength=0.0):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (600, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (300, 0)
    col = hex_lin(color_hex) if isinstance(color_hex, str) else color_hex
    bsdf.inputs["Base Color"].default_value = col
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    if noise_scale > 0.0 and bump_strength > 0.0:
        geo = nt.nodes.new("ShaderNodeNewGeometry"); geo.location = (-450, -140)
        nv = noise_node(nt, geo.outputs["Position"], scale=noise_scale, detail=6.0, rough=0.65, loc=(-200, -140))
        bp = nt.nodes.new("ShaderNodeBump"); bp.location = (60, -160)
        bp.inputs["Strength"].default_value = bump_strength
        bp.inputs["Distance"].default_value = 0.06
        nt.links.new(nv, bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    mat.diffuse_color = col
    return mat


def ensure_collection(name, parent=None):
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        if parent is None:
            bpy.context.scene.collection.children.link(col)
        else:
            parent.children.link(col)
    return col


def finish_mesh(name, bm, materials, col, parent=None, location=(0, 0, 0), rotation=(0, 0, 0), smooth=False):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()
    if isinstance(materials, list):
        for m in materials:
            me.materials.append(m)
    elif materials is not None:
        me.materials.append(materials)
    for p in me.polygons:
        p.use_smooth = smooth
    ob = bpy.data.objects.new(name, me)
    ob.location = location
    ob.rotation_euler = rotation
    col.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    return ob


def add_box(bm, cx, cy, cz, sx, sy, sz, rot_z=0.0, mat_idx=0):
    M = Matrix.Translation((cx, cy, cz)) @ Matrix.Rotation(rot_z, 4, 'Z') @ Matrix.Diagonal((sx, sy, sz, 1.0))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=M)
    verts = set(res["verts"])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx


def add_cylinder_between(bm, p0, p1, r0, r1=None, segs=12, mat_idx=0):
    if r1 is None:
        r1 = r0
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-4:
        return
    mid = 0.5 * (v0 + v1)
    quat = Vector((0, 0, 1)).rotation_difference(dv.normalized())
    M = Matrix.Translation(mid) @ quat.to_matrix().to_4x4()
    res = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=r0, radius2=r1, depth=length, matrix=M
    )
    verts = set(res["verts"])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx


def point_in_poly_2d(px, py, poly):
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / ((yj - yi) + 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def signed_dist_poly_2d(px, py, poly):
    """Distancia con signo al polígono: negativa dentro, positiva fuera."""
    n = len(poly)
    min_d2 = 1e18
    for i in range(n):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % n]
        abx, aby = bx - ax, by - ay
        apx, apy = px - ax, py - ay
        t = max(0.0, min(1.0, (apx * abx + apy * aby) / (abx * abx + aby * aby + 1e-12)))
        dx = px - (ax + t * abx)
        dy = py - (ay + t * aby)
        d2 = dx * dx + dy * dy
        if d2 < min_d2:
            min_d2 = d2
    d = math.sqrt(min_d2)
    return -d if point_in_poly_2d(px, py, poly) else d


def world_to_starship_local(wx, wy):
    dx = wx - STARSHIP_POS.x
    dy = wy - STARSHIP_POS.y
    c = math.cos(-STARSHIP_ROT_Z)
    s = math.sin(-STARSHIP_ROT_Z)
    return (dx * c - dy * s, dx * s + dy * c)


def is_in_starship_trench_cutout(wx, wy, margin=0.0):
    lx, ly = world_to_starship_local(wx, wy)
    return (19.0 - margin <= lx <= 44.0 + margin) and (-35.0 - margin <= ly <= 35.0 + margin)


def ensure_ccw_2d(pts):
    area2 = 0.0
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        area2 += x0 * y1 - x1 * y0
    return list(reversed(pts)) if area2 < 0.0 else list(pts)


def smooth_polygon_2d(pts, iterations=2):
    """Garantiza orientación antihoraria y suaviza esquinas mediante Chaikin."""
    cur = ensure_ccw_2d(pts)
    for _ in range(iterations):
        nxt = []
        n = len(cur)
        for i in range(n):
            ax, ay = cur[i]
            bx, by = cur[(i + 1) % n]
            nxt.append((0.75 * ax + 0.25 * bx, 0.75 * ay + 0.25 * by))
            nxt.append((0.25 * ax + 0.75 * bx, 0.25 * ay + 0.75 * by))
        cur = nxt
    return cur


# ==============================================================================
# 1. DEFINICIÓN DE POLÍGONOS DE ESTANQUES DE RETENCIÓN (SUAVIZADOS, SIN DENTADO)
# ==============================================================================
POND_EAST_BLUE = smooth_polygon_2d([
    (234.0,   42.0),
    (264.0,   48.0),
    (342.0,  -78.0),
    (330.0, -132.0),
    (268.0, -148.0),
    (262.0, -116.0),
    (298.0,  -88.0),
    (256.0,    2.0),
], iterations=2)

POND_SOUTH_BLUE = smooth_polygon_2d([
    (136.0, -104.0),
    (184.0, -102.0),
    (192.0,  -78.0),
    (246.0,  -78.0),
    (258.0,  -98.0),
    (250.0, -142.0),
    (220.0, -158.0),
    (140.0, -158.0),
    (128.0, -136.0),
], iterations=2)

POND_SOUTH_GREEN = smooth_polygon_2d([
    ( 30.0, -110.0),
    (112.0, -110.0),
    (114.0, -158.0),
    ( 28.0, -158.0),
], iterations=2)

POND_NW_BOOMERANG = smooth_polygon_2d([
    (-282.0,  118.0),
    (-254.0,  122.0),
    (-122.0,   24.0),
    (-112.0,    0.0),
    (-166.0,  -24.0),
    (-188.0,    6.0),
    (-278.0,   52.0),
], iterations=2)

POND_NORTH_TRENCH = smooth_polygon_2d([
    ( -6.0,  166.0),
    ( 42.0,  166.0),
    ( 42.0,  250.0),
    ( -6.0,  250.0),
], iterations=1)

POND_NE_BASIN = smooth_polygon_2d([
    ( 82.0,  166.0),
    (128.0,  166.0),
    (128.0,  206.0),
    ( 82.0,  206.0),
], iterations=1)

# Estanques interiores desactivados a petición del usuario (terreno interior continuo y liso)
ALL_PONDS = []


# ==============================================================================
# 2. CIELO REALISTA DE FLORIDA + SOL DIRECCIONAL
# ==============================================================================
def build_florida_sky_and_sun(scene):
    epk.configure_eevee_photoreal(scene, render_samples=48, viewport_samples=24)
    w, sun = epk.setup_photoreal_sky_and_mist(
        scene,
        world_name="LC39A_Florida_Coastal_Sky",
        hdri_key="sky_florida_partly_cloudy",
        sun_azimuth_deg=-18.0,
        sun_elev_deg=30.0,
        sun_energy=4.2,
        hdri_strength=1.08,
        hdri_rot_z_deg=142.0,
        exposure=-0.30,
        mist_start=360.0,
        mist_depth=4800.0,
        mist_strength=0.40,
        mist_color_hex="#BED4E6",
        sun_col_name="06_Cameras_Lighting",
    )
    return w, sun


# ==============================================================================
# 3. BIBLIOTECA DE MATERIALES PBR DE LC-39A FLORIDA
# ==============================================================================
def build_materials():
    mats = {}

    # 3.1 Terreno interior de obra / arena compactada / grava caliza PBR 2K de LC-39A
    mats["compound_earth"] = epk.make_pbr_triplanar_material(
        "LC39A_Compound_Earth",
        "coast_sand",
        tile_meters=14.0,
        tint_hex="#AC9A82",
        tint_strength=0.35,
        metallic=0.0,
        rough_min=0.78,
        rough_max=0.96,
        normal_strength=0.88,
        ao_dirt_strength=0.38,
        ao_distance=3.0,
        macro_variation=0.36,
        macro_scale=0.012,
    )

    # 3.2 Hormigón real PBR 2K de carreteras y pistas interiores (con desgaste y juntas sutiles)
    mats["concrete_road"] = epk.make_pbr_concrete_wharf("LC39A_Concrete_Road", tint_hex="#C0BAB0")

    # 3.3 Hormigón envejecido del talud / hardstand histórico de 39A (mismo nombre, textura PBR 2K real)
    mats["historic_berm"] = epk.make_pbr_triplanar_material(
        "LC39A_Historic_Concrete_Berm",
        "concrete_worn",
        tile_meters=10.0,
        tint_hex="#9A8E7D",
        tint_strength=0.42,
        metallic=0.0,
        rough_min=0.74,
        rough_max=0.94,
        normal_strength=0.82,
        ao_dirt_strength=0.45,
        ao_distance=3.5,
        macro_variation=0.30,
        macro_scale=0.025,
        desaturate_base=True,
    )

    # 3.4 Hormigón oscuro de trinchera / PTCR / losas blancas / grava de crawlerway (PBR 2K)
    mats["concrete_dark"] = epk.make_pbr_triplanar_material("LC39A_Concrete_Dark", "concrete_worn", tile_meters=7.0, tint_hex="#4A4946", tint_strength=0.55, rough_min=0.74, rough_max=0.94, normal_strength=0.75, desaturate_base=True)
    mats["concrete_ptcr"] = epk.make_pbr_triplanar_material("LC39A_PTCR_Concrete", "concrete_worn", tile_meters=8.0, tint_hex="#A49B8E", tint_strength=0.45, rough_min=0.72, rough_max=0.92, normal_strength=0.72, desaturate_base=True)
    mats["slab_white"]    = epk.make_pbr_concrete_wharf("LC39A_White_Staging_Slab", tint_hex="#CFCBC3")
    mats["asphalt_dark"]  = epk.make_pbr_asphalt("LC39A_Asphalt_Dark", dark=True)
    mats["crawler_gravel"]= epk.make_pbr_triplanar_material("LC39A_Crawlerway_Gravel", "gravel_trail", tile_meters=6.5, tint_hex="#9E9482", tint_strength=0.36, rough_min=0.84, rough_max=0.98, normal_strength=0.95, macro_variation=0.28, macro_scale=0.02)

    # 3.5 Torre FSS negra, Crew Access Arm, acero estructural, depósitos blancos (torres protegidas intactas)
    mats["fss_black"]     = make_simple_pbr("LC39A_FSS_Black_Cladding", "#16181C", metallic=0.32, roughness=0.46, noise_scale=2.0, bump_strength=0.15)
    mats["fss_steel"]     = make_simple_pbr("LC39A_Steel_Dark", "#252930", metallic=0.48, roughness=0.42, noise_scale=1.5, bump_strength=0.12)
    mats["rust_blast"]    = make_simple_pbr("LC39A_Blast_Wall_Rust", "#543122", metallic=0.28, roughness=0.68, noise_scale=1.2, bump_strength=0.30)
    mats["caa_white"]     = make_simple_pbr("LC39A_CAA_White_Metal", "#D4D8DE", metallic=0.38, roughness=0.35, noise_scale=0.0, bump_strength=0.0)
    mats["caa_glass"]     = epk.make_pbr_glass("LC39A_CAA_Glass", "#15222E", rough=0.06)
    mats["tower_white"]   = make_simple_pbr("LC39A_WaterTower_White", "#DCE0E4", metallic=0.12, roughness=0.42, noise_scale=0.4, bump_strength=0.08)
    mats["sphere_white"]  = epk.make_pbr_painted_steel("LC39A_LOX_Sphere_White", "#DDE2E6", metallic=0.18, rough_min=0.32, rough_max=0.52)
    mats["hif_wall"]      = epk.make_pbr_corrugated_facade("LC39A_HIF_White_Steel", "#CFD4DA", tile_m=3.4, metallic=0.22, rough_min=0.40, rough_max=0.64)
    mats["hif_door"]      = epk.make_pbr_roller_door("LC39A_HIF_Door_Grey", "#4E545E")
    mats["tank_steel"]    = epk.make_pbr_painted_steel("LC39A_Tank_White_Steel", "#D6DBE0", metallic=0.22, rough_min=0.34, rough_max=0.54)
    mats["pipe_silver"]   = epk.make_pbr_painted_steel("LC39A_Pipe_Silver", "#9CA3AC", metallic=0.58, rough_min=0.30, rough_max=0.48)
    mats["beacon_red"]    = make_simple_pbr("LC39A_Beacon_Red", "#D4261E", metallic=0.1, roughness=0.35)
    bsdf_b = get_bsdf(mats["beacon_red"])
    if "Emission Color" in bsdf_b.inputs:
        bsdf_b.inputs["Emission Color"].default_value = (1.0, 0.12, 0.08, 1.0)
        bsdf_b.inputs["Emission Strength"].default_value = 4.0

    # 3.6 Talud ribereño de estanques y 4 shaders de agua PBR fisicamente reales (Metallic=0)
    mats["pond_bank"] = epk.make_pbr_triplanar_material("LC39A_Pond_Bank_Earth", "gravel_trail", tile_meters=4.0, tint_hex="#5A4E3C", tint_strength=0.40, rough_min=0.80, rough_max=0.96, normal_strength=0.90)
    mats["pond_liner"] = epk.make_pbr_triplanar_material("LC39A_Pond_Liner_Concrete", "concrete_worn", tile_meters=5.5, tint_hex="#847E74", tint_strength=0.42, rough_min=0.72, rough_max=0.92, normal_strength=0.72, desaturate_base=True)

    mats["water_blue_deep"]  = epk.make_pbr_water("LC39A_Water_Blue_Deep",  style="florida_port", animated=False)
    mats["water_blue_light"] = epk.make_pbr_water("LC39A_Water_Blue_Light", style="florida_port", animated=False)
    mats["water_green"]      = epk.make_pbr_water("LC39A_Water_Green",      style="pond_green",   animated=False)
    mats["water_dark"]       = epk.make_pbr_water("LC39A_Water_Dark",       style="pond_deep",    animated=False)

    # 3.7 Terreno costero de Merritt Island + Playa Atlántica (32 km × 32 km)
    m_fl = bpy.data.materials.new("LC39A_Florida_Coastal_Terrain")
    m_fl.use_nodes = True
    nt = m_fl.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (1380, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (1080, 0)
    bsdf.inputs["Metallic"].default_value = 0.0
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geo = nt.nodes.new("ShaderNodeNewGeometry"); geo.location = (-1320, 0)
    P = geo.outputs["Position"]
    dot_c = nt.nodes.new("ShaderNodeVectorMath"); dot_c.operation = 'DOT_PRODUCT'; dot_c.location = (-1040, 280)
    dot_c.inputs[1].default_value = (COAST_NX, COAST_NY, 0.0)
    nt.links.new(P, dot_c.inputs[0])
    sep = nt.nodes.new("ShaderNodeSeparateXYZ"); sep.location = (-1040, 40)
    nt.links.new(P, sep.inputs["Vector"])

    n_mac = noise_node(nt, P, scale=0.0055, detail=6.0, rough=0.60, dist=0.35, loc=(-820, -120))
    n_med = noise_node(nt, P, scale=0.028,  detail=7.0, rough=0.66, dist=0.20, loc=(-820, -320))
    n_scb = noise_node(nt, P, scale=0.16,   detail=6.0, rough=0.72, loc=(-820, -520))
    n_fin = noise_node(nt, P, scale=1.10,   detail=8.0, rough=0.75, loc=(-820, -700))

    # Marismas y manglares de Merritt Island (verde oscuro subtropical + fangal costero + arena)
    col_marsh = mix_rgb(nt, ramp_fac(nt, n_mac, 0.25, 0.72, loc=(-540, -100)), "#1C2F1E", "#3B4F28", loc=(-300, -100))
    col_marsh = mix_rgb(nt, math_node(nt, 'MULTIPLY', ramp_fac(nt, n_med, 0.50, 0.78, loc=(-540, -280)), 0.55, loc=(-320, -280)),
                        col_marsh, "#5A553B", loc=(-80, -140))
    # Orillas pantanosas oscuras cerca del nivel del agua (Z < -0.15)
    mud_edge = ramp_fac(nt, sep.outputs["Z"], -0.05, -0.45, loc=(-540, 80))
    col_inland = mix_rgb(nt, math_node(nt, 'MULTIPLY', mud_edge, 0.85, loc=(-240, 80)), col_marsh, "#3E382C", loc=(180, -80))

    # Franja de dunas y playa arenosa del Atlántico (coast_u > 520 m)
    c_pert = math_node(nt, 'ADD', dot_c.outputs["Value"],
                       math_node(nt, 'MULTIPLY', math_node(nt, 'SUBTRACT', n_mac, 0.5, loc=(-720, 340)), 32.0, loc=(-520, 340)),
                       loc=(-320, 280))
    beach_mask = ramp_fac(nt, c_pert, 525.0, 565.0, loc=(-100, 280))
    sand_col = mix_rgb(nt, ramp_fac(nt, n_med, 0.30, 0.72, loc=(-100, 120)), "#C2AC88", "#A78F6B", loc=(120, 120))
    wet_shore = math_node(nt, 'MULTIPLY', beach_mask, ramp_fac(nt, sep.outputs["Z"], -0.15, -0.58, loc=(320, 400)), clamp=True, loc=(520, 360))
    sand_col = mix_rgb(nt, wet_shore, sand_col, "#6E5D46", loc=(680, 220))

    col_final = mix_rgb(nt, beach_mask, col_inland, sand_col, loc=(840, 80))
    col_final = mix_rgb(nt, math_node(nt, 'MULTIPLY', n_fin, 0.16, loc=(840, -140)), col_final, "#2A2B20", loc=(960, 40))
    nt.links.new(col_final, bsdf.inputs["Base Color"])

    rough_f = math_node(nt, 'SUBTRACT', 0.92, math_node(nt, 'MULTIPLY', wet_shore, 0.55, loc=(720, -340)), clamp=True, loc=(900, -300))
    nt.links.new(rough_f, bsdf.inputs["Roughness"])
    bp = nt.nodes.new("ShaderNodeBump"); bp.location = (880, -520)
    bp.inputs["Strength"].default_value = 0.50
    bp.inputs["Distance"].default_value = 0.16
    nt.links.new(n_fin, bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    m_fl.diffuse_color = hex_lin("#384B2C")
    mats["florida_terrain"] = m_fl

    # 3.8 Océano Atlántico y Lagunas Costeras de Merritt Island (fisicamente real, Metallic=0.0)
    mats["atlantic_ocean"] = epk.make_pbr_water(
        "LC39A_Atlantic_Ocean_Lagoons",
        style="atlantic",
        animated=False,
        coast_nx=COAST_NX,
        coast_ny=COAST_NY,
        shore_u=605.0,
    )

    mats["florida_scrub"] = make_simple_pbr("LC39A_Florida_Scrub_Foliage", "#2B4221", metallic=0.0, roughness=0.90)
    return mats


# ==============================================================================
# 4. ENTORNO COSTERO DE MERRITT ISLAND (32 KM x 32 KM + OCÉANO + PLAYA + MATAS)
# ==============================================================================
def build_florida_environment(mats):
    col = ensure_collection("00_Environment_Florida")

    def build_axis_samples(lo_dense, hi_dense, step_dense, lo_far, hi_far):
        far_neg = np.geomspace(abs(lo_far - lo_dense), step_dense * 1.4, 26)
        neg = lo_dense - far_neg
        mid = np.arange(lo_dense, hi_dense + 0.1, step_dense)
        far_pos = np.geomspace(step_dense * 1.4, abs(hi_far - hi_dense), 28)
        pos = hi_dense + far_pos
        return np.concatenate([neg, mid, pos])

    # Cuadrícula alineada al eje de la costa (U perpendicular hacia el Atlántico, V paralela)
    # -> costa, duna y playa 100% rectas y lisas hasta el horizonte a 16 km sin dientes diagonales!
    us = build_axis_samples(-580.0, 720.0, 20.0, -16000.0, 16000.0)
    vs = build_axis_samples(-620.0, 620.0, 22.0, -16000.0, 16000.0)
    nu, nv = len(us), len(vs)
    U, V = np.meshgrid(us, vs, indexing='ij')
    GX = U * COAST_NX - V * COAST_NY
    GY = U * COAST_NY + V * COAST_NX
    nx, ny = nu, nv

    # 1) Relieve base de marismas y lagunas costeras de Merritt Island (sin aliasing periódico en el horizonte!)
    dist_center = np.hypot(GX, GY)
    # Atenuamos la ondulación periódica más allá de 950 m para evitar bandas horizontales lejanas
    near_env = np.exp(-((np.maximum(0.0, dist_center - 520.0)) / 580.0) ** 2)
    lagoon_pattern = (
        0.52 * np.sin(GX / 230.0 + 0.8) * np.cos(GY / 210.0 - 0.4)
        + 0.34 * np.sin((GX - GY) / 145.0 + 0.3)
        + 0.18 * np.cos((GX + GY) / 95.0)
    ) * near_env
    # Lejos del complejo (>1 km tierra adentro), elevamos ligeramente a marisma boscosa de Merritt Island (+0.30 m)
    far_inland = (1.0 - near_env) * np.clip((480.0 - U) / 220.0, 0.0, 1.0)
    Z = -0.52 + 0.82 * lagoon_pattern + 0.82 * far_inland

    # Asegurar lagunas oscuras características al Norte, Oeste y Sureste inmediato del octógono LC-39A
    lag_se = np.exp(-(((GX - 290.0) / 170.0) ** 2 + ((GY + 360.0) / 150.0) ** 2))
    lag_w  = np.exp(-(((GX + 480.0) / 210.0) ** 2 + ((GY + 80.0) / 260.0) ** 2))
    lag_n  = np.exp(-(((GX - 40.0) / 260.0) ** 2 + ((GY - 430.0) / 130.0) ** 2))
    lag_ne = np.exp(-(((GX - 360.0) / 180.0) ** 2 + ((GY - 310.0) / 160.0) ** 2))
    Z -= 0.95 * np.maximum(np.maximum(lag_se, lag_w), np.maximum(lag_n, lag_ne))

    # 2) Barrera costera / duna de playa (U ~ 540 m) y descenso hacia el Océano Atlántico (U > 570 m)
    dune_center = 542.0 + 12.0 * np.sin(V / 220.0)
    dune_env = np.exp(-((U - dune_center) / 34.0) ** 2)
    Z = Z * (1.0 - 0.85 * dune_env) + (1.85 + 0.45 * np.sin(V / 65.0)) * dune_env

    shore_u = 602.0 + 10.0 * np.sin(V / 260.0)
    t_sea = np.clip((U - (shore_u - 42.0)) / 95.0, 0.0, 1.0)
    t_sea_s = t_sea * t_sea * (3.0 - 2.0 * t_sea)
    Z = Z * (1.0 - t_sea_s) + (-4.2) * t_sea_s

    # 3) Deprimir suavemente el terreno bajo el polígono interior de LC-39A (para que el terreno interior mande a Z=0)
    # y crear el talud perimetral del recinto octogonal
    for i in range(nx):
        for j in range(ny):
            px, py = float(GX[i, j]), float(GY[i, j])
            if -420.0 <= px <= 440.0 and -360.0 <= py <= 360.0:
                sd = signed_dist_poly_2d(px, py, LC39A_OCTAGON)
                if sd <= 0.0:
                    # Dentro del octógono: hundimos este mesh base por debajo de los estanques (-2.6 m)
                    Z[i, j] = -2.60
                elif sd < 38.0:
                    # Talud exterior de borde del octógono (baja de -0.10 a Z natural en 38 m)
                    t = sd / 38.0
                    ts = t * t * (3.0 - 2.0 * t)
                    Z[i, j] = (-0.12) * (1.0 - ts) + Z[i, j] * ts
            if is_in_starship_trench_cutout(px, py, margin=16.0):
                Z[i, j] = -6.20

    bm = bmesh.new()
    verts = [[bm.verts.new((float(GX[i, j]), float(GY[i, j]), float(Z[i, j]))) for j in range(ny)] for i in range(nx)]
    for i in range(nx - 1):
        for j in range(ny - 1):
            cx = 0.25 * (GX[i, j] + GX[i + 1, j] + GX[i + 1, j + 1] + GX[i, j + 1])
            cy = 0.25 * (GY[i, j] + GY[i + 1, j] + GY[i + 1, j + 1] + GY[i, j + 1])
            if point_in_poly_2d(cx, cy, LC39A_OCTAGON):
                continue
            f = bm.faces.new((verts[i][j], verts[i + 1][j], verts[i + 1][j + 1], verts[i][j + 1]))
            f.smooth = True
    finish_mesh("LC39A_Florida_Coastal_Terrain", bm, mats["florida_terrain"], col, smooth=True)

    # Plano de Océano Atlántico y lagunas costeras (±16 km) con hueco limpio bajo TODO el octógono LC-39A
    bm_o = bmesh.new()
    oxs = [-16000.0, -360.0, 390.0, 16000.0]
    oys = [-16000.0, -300.0, 310.0, 16000.0]
    ov = [[bm_o.verts.new((x, y, -0.62)) for y in oys] for x in oxs]
    for i in range(3):
        for j in range(3):
            if i == 1 and j == 1:
                continue
            bm_o.faces.new((ov[i][j], ov[i + 1][j], ov[i + 1][j + 1], ov[i][j + 1]))
    # Rellenar las 4 esquinas exteriores al octógono dentro de [-360,390]x[-300,310] con cuadrícula fina para rodear limpiamente el perímetro
    sub_x = np.linspace(-360.0, 390.0, 38)
    sub_y = np.linspace(-300.0, 310.0, 32)
    sv = [[bm_o.verts.new((float(x), float(y), -0.62)) for y in sub_y] for x in sub_x]
    for i in range(len(sub_x) - 1):
        for j in range(len(sub_y) - 1):
            cx = 0.5 * (sub_x[i] + sub_x[i + 1])
            cy = 0.5 * (sub_y[j] + sub_y[j + 1])
            if signed_dist_poly_2d(cx, cy, LC39A_OCTAGON) < 6.0:
                continue
            bm_o.faces.new((sv[i][j], sv[i + 1][j], sv[i + 1][j + 1], sv[i][j + 1]))
    finish_mesh("LC39A_Atlantic_Ocean_And_Lagoons", bm_o, mats["atlantic_ocean"], col, smooth=False)

    # Carretera costera paralela a la playa (Phillips Parkway / Beach Road)
    bm_br = bmesh.new()
    v_pts = np.linspace(-1800.0, 1800.0, 90)
    road_w = 11.0
    prev_l = prev_r = None
    for v_val in v_pts:
        u_mid = 515.0 + 10.0 * math.sin(v_val / 220.0)
        cx = u_mid * COAST_NX - v_val * COAST_NY
        cy = u_mid * COAST_NY + v_val * COAST_NX
        lx = cx - (road_w * 0.5) * COAST_NX
        ly = cy - (road_w * 0.5) * COAST_NY
        rx = cx + (road_w * 0.5) * COAST_NX
        ry = cy + (road_w * 0.5) * COAST_NY
        vl = bm_br.verts.new((lx, ly, 1.35))
        vr = bm_br.verts.new((rx, ry, 1.35))
        if prev_l is not None:
            bm_br.faces.new((prev_l, prev_r, vr, vl))
        prev_l, prev_r = vl, vr
    finish_mesh("LC39A_Beach_Coastal_Road", bm_br, mats["concrete_road"], col, smooth=False)

    # Vegetación subtropical real de Merritt Island (Slash Pine + Coastal Scrub + Dunas/Juncos via Geometry Nodes)
    fol_lib = epk.build_florida_foliage_library("_LIB_LC39A_Vegetation")
    rng = random.Random(39)
    pine_pts = []
    scrub_pts = []
    grass_pts = []

    def eval_coastal_z(px, py, u_val, v_val):
        dc = math.hypot(px, py)
        ne = math.exp(-((max(0.0, dc - 520.0)) / 580.0) ** 2)
        lp = (
            0.52 * math.sin(px / 230.0 + 0.8) * math.cos(py / 210.0 - 0.4)
            + 0.34 * math.sin((px - py) / 145.0 + 0.3)
            + 0.18 * math.cos((px + py) / 95.0)
        ) * ne
        fi = (1.0 - ne) * max(0.0, min(1.0, (480.0 - u_val) / 220.0))
        z_v = -0.52 + 0.82 * lp + 0.82 * fi
        lag_se = math.exp(-(((px - 290.0) / 170.0) ** 2 + ((py + 360.0) / 150.0) ** 2))
        lag_w  = math.exp(-(((px + 480.0) / 210.0) ** 2 + ((py + 80.0) / 260.0) ** 2))
        lag_n  = math.exp(-(((px - 40.0) / 260.0) ** 2 + ((py - 430.0) / 130.0) ** 2))
        lag_ne = math.exp(-(((px - 360.0) / 180.0) ** 2 + ((py - 310.0) / 160.0) ** 2))
        z_v -= 0.95 * max(lag_se, lag_w, lag_n, lag_ne)
        dune_c = 542.0 + 12.0 * math.sin(v_val / 220.0)
        dune_e = math.exp(-((u_val - dune_c) / 34.0) ** 2)
        z_v = z_v * (1.0 - 0.85 * dune_e) + (1.85 + 0.45 * math.sin(v_val / 65.0)) * dune_e
        return z_v

    for _ in range(9500):
        if len(pine_pts) + len(scrub_pts) >= 2600:
            break
        px = rng.uniform(-1250.0, 920.0)
        py = rng.uniform(-1150.0, 1080.0)
        sd_oct = signed_dist_poly_2d(px, py, LC39A_OCTAGON)
        if sd_oct < 22.0:
            continue
        u = px * COAST_NX + py * COAST_NY
        v = -px * COAST_NY + py * COAST_NX
        if u > 558.0 or (500.0 < u < 530.0):
            continue
        if py < -250.0 and abs(px - (py + 350.0) * 1.15) < 48.0:
            continue
        pz = eval_coastal_z(px, py, u, v)
        if pz < -0.35:
            continue
        if u > 460.0:
            # Franja de dunas costeras: solo matorral bajo y pasto de duna
            grass_pts.append((px, py, pz, rng.uniform(1.0, 2.1)))
        elif rng.random() < 0.36:
            pine_pts.append((px, py, pz, rng.uniform(0.75, 1.25)))
        else:
            scrub_pts.append((px, py, pz, rng.uniform(0.75, 1.35)))

    # Juncos y matorral costero denso a lo largo de la duna Atlantica y borde exterior del octogono
    for _ in range(1600):
        v_val = rng.uniform(-1400.0, 1400.0)
        u_val = rng.uniform(524.0, 566.0)
        px = u_val * COAST_NX - v_val * COAST_NY
        py = u_val * COAST_NY + v_val * COAST_NX
        if signed_dist_poly_2d(px, py, LC39A_OCTAGON) < 18.0:
            continue
        pz = eval_coastal_z(px, py, u_val, v_val)
        if pz > 0.15:
            grass_pts.append((px, py, pz, rng.uniform(1.1, 2.3)))

    epk.scatter_vegetation_geonodes("LC39A_Merritt_SlashPines_GN", pine_pts, fol_lib["pines"], col, seed=391)
    epk.scatter_vegetation_geonodes("LC39A_Merritt_CoastalScrub_GN", scrub_pts, fol_lib["scrub"], col, seed=392)
    epk.scatter_vegetation_geonodes("LC39A_Coastal_DunesGrass_GN", grass_pts, fol_lib["grass"], col, seed=393)


# ==============================================================================
# 5. TERRENO INTERIOR OCTOGONAL, CARRETERAS DE HORMIGÓN Y LOSAS DE ACOPIO
# ==============================================================================
def build_compound_ground_and_roads(mats):
    col = ensure_collection("01_LC39A_Terrain_Roads")

    # 5.1 Malla de terreno interior del octógono (resolución 4.5 m) con depresión suave bajo estanques
    # y trinchera de Starship -> CERO bordes dentados en ningún estanque ni junto al OLM!
    xs = np.arange(-336.0, 372.0, 4.5)
    ys = np.arange(-286.0, 292.0, 4.5)
    nx, ny = len(xs), len(ys)

    bm = bmesh.new()
    verts = [[None] * ny for _ in range(nx)]
    for i, x in enumerate(xs):
        fx = float(x)
        for j, y in enumerate(ys):
            fy = float(y)
            sd = signed_dist_poly_2d(fx, fy, LC39A_OCTAGON)
            z = 0.0
            if sd > 0.0:
                z = max(-1.4, -0.08 * sd)
            else:
                z = 0.025 * math.sin(fx / 38.0) * math.cos(fy / 42.0)
                if abs(fx) < 110.0 and abs(fy) < 120.0:
                    z = 0.0
            # Hundir suavemente bajo la huella de cada estanque para que la cubeta lisa mande 100%
            for _, poly, _, _, z_fl in ALL_PONDS:
                sdp = signed_dist_poly_2d(fx, fy, poly)
                if sdp < 4.0:
                    t = max(0.0, min(1.0, (4.0 - sdp) / 6.5))
                    z = min(z, z * (1.0 - t) + (z_fl - 0.35) * t)
            # Hundir limpiamente bajo el búnker y trinchera de Starship (Z = -5.6 m)
            lx, ly = world_to_starship_local(fx, fy)
            if 15.0 <= lx <= 48.0 and -38.0 <= ly <= 38.0:
                z = -6.0
            elif -30.0 <= lx <= 56.0 and -35.0 <= ly <= 35.0:
                # Ligeramente bajo Pad_Base_Slab (que está en Z = -0.02..0.0)
                z = min(z, -0.08)
            verts[i][j] = bm.verts.new((fx, fy, z))

    for i in range(nx - 1):
        for j in range(ny - 1):
            cx = 0.5 * (xs[i] + xs[i + 1])
            cy = 0.5 * (ys[j] + ys[j + 1])
            if signed_dist_poly_2d(float(cx), float(cy), LC39A_OCTAGON) > 12.0:
                continue
            # Solo omitimos caras completamente dentro de la fosa de la trinchera de Starship
            if is_in_starship_trench_cutout(float(cx), float(cy), margin=-1.0):
                continue
            f = bm.faces.new((verts[i][j], verts[i + 1][j], verts[i + 1][j + 1], verts[i][j + 1]))
            f.smooth = True

    finish_mesh("LC39A_Compound_Ground", bm, mats["compound_earth"], col, smooth=True)

    # 5.2 Red completa de carreteras de hormigón claro (Z = +0.08 m)
    def add_road_strip(bm_r, pts, width, z=0.08, closed=False, mat_idx=0):
        n = len(pts)
        seg_count = n if closed else n - 1
        left_v = []
        right_v = []
        for idx in range(n):
            p = Vector((pts[idx][0], pts[idx][1], 0.0))
            if closed:
                p_prev = Vector((pts[(idx - 1) % n][0], pts[(idx - 1) % n][1], 0.0))
                p_next = Vector((pts[(idx + 1) % n][0], pts[(idx + 1) % n][1], 0.0))
            else:
                p_prev = Vector((pts[max(0, idx - 1)][0], pts[max(0, idx - 1)][1], 0.0))
                p_next = Vector((pts[min(n - 1, idx + 1)][0], pts[min(n - 1, idx + 1)][1], 0.0))
            t1 = (p - p_prev)
            t2 = (p_next - p)
            if t1.length > 1e-4: t1.normalize()
            if t2.length > 1e-4: t2.normalize()
            tang = (t1 + t2)
            if tang.length < 1e-4:
                tang = t2 if t2.length > 1e-4 else Vector((1, 0, 0))
            else:
                tang.normalize()
            # Mitre correction
            nrm = Vector((-tang.y, tang.x, 0.0))
            half_w = width * 0.5
            if (closed or (0 < idx < n - 1)) and t1.length > 1e-4 and t2.length > 1e-4:
                n1 = Vector((-t1.y, t1.x, 0.0))
                denom = max(0.45, nrm.dot(n1))
                half_w = min(width * 0.9, (width * 0.5) / denom)
            pl = p + nrm * half_w
            pr = p - nrm * half_w
            left_v.append(bm_r.verts.new((pl.x, pl.y, z)))
            right_v.append(bm_r.verts.new((pr.x, pr.y, z)))
        for k in range(seg_count):
            k2 = (k + 1) % n
            f = bm_r.faces.new((left_v[k], right_v[k], right_v[k2], left_v[k2]))
            f.material_index = mat_idx

    bm_roads = bmesh.new()
    # Bucle perimetral octogonal (ligeramente remetido 12 m del borde)
    perim_pts = []
    cx_p = sum(p[0] for p in LC39A_OCTAGON) / len(LC39A_OCTAGON)
    cy_p = sum(p[1] for p in LC39A_OCTAGON) / len(LC39A_OCTAGON)
    for px, py in LC39A_OCTAGON:
        v = Vector((px - cx_p, py - cy_p))
        scale = (v.length - 14.0) / v.length
        perim_pts.append((cx_p + v.x * scale, cy_p + v.y * scale))
    add_road_strip(bm_roads, perim_pts, width=11.0, z=0.08, closed=True)

    # Eje Este-Oeste desde el portal PTCR Este (+55, -5) hasta el borde de la península Starship y borde Este
    add_road_strip(bm_roads, [(55.0, -5.0), (124.0, -14.0), (178.0, 26.0), (262.0, 82.0), (296.0, 82.0), (348.0, -82.0)], width=13.0, z=0.09)
    # Eje Norte-Sur central (entre estanques verde y azul sur hasta PTCR y hacia el Sur)
    add_road_strip(bm_roads, [(122.0, -262.0), (124.0, -150.0), (124.0, -14.0), (96.0, 24.0), (58.0, 128.0), (58.0, 266.0)], width=13.0, z=0.095)
    # Borde sur de los estanques (carretera frontal paralela a los estanques verde y azul sur como en el vídeo)
    add_road_strip(bm_roads, [(20.0, -172.0), (124.0, -170.0), (242.0, -168.0), (336.0, -135.0)], width=12.0, z=0.09)
    # Ramal hacia la base oeste de la rampa Falcon 9 y hacia el sur-oeste
    add_road_strip(bm_roads, [(18.0, -172.0), (18.0, -70.0), (56.0, -6.0)], width=11.0, z=0.085)
    # Ramal Noroeste hacia la esfera LOX y estanque búmeran
    add_road_strip(bm_roads, [(-45.0, 48.0), (-135.0, 132.0), (-252.0, 185.0), (-308.0, 198.0)], width=9.0, z=0.08)
    # Ramal Norte desde el oeste del pad hacia el perímetro norte
    add_road_strip(bm_roads, [(-55.0, 42.0), (-118.0, 185.0), (-152.0, 266.0)], width=8.5, z=0.08)
    # Ramal directo hacia la zona de la Granja de Tanques Starship (NE)
    add_road_strip(bm_roads, [(168.0, 74.0), (185.0, 155.0), (185.0, 266.0)], width=10.0, z=0.085)
    # Explanada de hormigón frente al portal PTCR Este
    add_box(bm_roads, 72.0, -6.0, 0.05, 42.0, 34.0, 0.10, rot_z=0.0, mat_idx=0)
    # Explanada alrededor de la base de la plataforma Starship (fuera de la trinchera)
    add_box(bm_roads, 188.0, 32.0, 0.04, 48.0, 38.0, 0.08, rot_z=STARSHIP_ROT_Z, mat_idx=0)
    finish_mesh("LC39A_Concrete_Road_Network", bm_roads, mats["concrete_road"], col, smooth=False)

    # 5.3 Dos grandes losas blancas rectangulares de acopio (muy visibles en el centro-sur del vídeo)
    bm_slabs = bmesh.new()
    add_box(bm_slabs, 56.0, -82.0, 0.14, 34.0, 24.0, 0.24, rot_z=0.0, mat_idx=0)
    add_box(bm_slabs, 94.0, -82.0, 0.14, 34.0, 24.0, 0.24, rot_z=0.0, mat_idx=0)
    # Pequeñas losas auxiliares y contenedores técnicos junto a la explanada
    add_box(bm_slabs, 74.0, -54.0, 0.12, 22.0, 12.0, 0.20, rot_z=0.0, mat_idx=0)
    finish_mesh("LC39A_White_Staging_Slabs", bm_slabs, mats["slab_white"], col, smooth=False)

    # 5.4 Aproximación exterior de la Crawlerway desde el Suroeste hasta el HIF (0, -315)
    bm_cw = bmesh.new()
    cw_pts = [(-680.0, -640.0), (-360.0, -505.0), (-120.0, -405.0), (-25.0, -365.0), (0.0, -335.0), (0.0, -275.0)]
    add_road_strip(bm_cw, cw_pts, width=40.0, z=0.06, closed=False, mat_idx=0)
    finish_mesh("LC39A_Crawlerway_Approach_SW", bm_cw, mats["crawler_gravel"], col, smooth=False)


# ==============================================================================
# 6. ESTANQUES DE RETENCIÓN EXCAVADOS CON AGUA PBR REFLECTANTE
# ==============================================================================
def build_retention_ponds(mats):
    col = ensure_collection("05_Retention_Ponds")

    water_mat_map = {
        "blue_deep":  mats["water_blue_deep"],
        "blue_light": mats["water_blue_light"],
        "green":      mats["water_green"],
        "dark":       mats["water_dark"],
    }

    for name, poly, wtype, z_water, z_floor in ALL_PONDS:
        # Calcular centroide para escalar el fondo interior (talud inclinado hacia dentro)
        cx = sum(p[0] for p in poly) / len(poly)
        cy = sum(p[1] for p in poly) / len(poly)
        n = len(poly)

        outer_pts = []
        rim_pts = []
        inner_pts = []
        for idx in range(n):
            px, py = poly[idx]
            p_prev = Vector(poly[(idx - 1) % n])
            p_next = Vector(poly[(idx + 1) % n])
            e1 = (Vector((px, py)) - p_prev)
            e2 = (p_next - Vector((px, py)))
            if e1.length > 1e-4: e1.normalize()
            if e2.length > 1e-4: e2.normalize()
            # Normal exterior de polígono antihorario: (ey, -ex)
            n1 = Vector((e1.y, -e1.x))
            n2 = Vector((e2.y, -e2.x))
            n_out = n1 + n2
            if n_out.length < 1e-4:
                n_out = n1
            else:
                n_out.normalize()
            # Collarín exterior liso de 7.5 m cubriendo completamente la transición del terreno
            outer_pts.append((px + n_out.x * 7.5, py + n_out.y * 7.5))
            rim_pts.append((px + n_out.x * 0.6, py + n_out.y * 0.6))
            inner_pts.append((px - n_out.x * 4.5, py - n_out.y * 4.5))

        # 1) Cubeta excavada + talud inclinado + coronación lisa de ribera (cero dientes de sierra!)
        bm_b = bmesh.new()
        v_out = [bm_b.verts.new((p[0], p[1], 0.04)) for p in outer_pts]
        v_rim = [bm_b.verts.new((p[0], p[1], 0.06)) for p in rim_pts]
        v_in  = [bm_b.verts.new((p[0], p[1], z_floor)) for p in inner_pts]
        for k in range(n):
            k2 = (k + 1) % n
            f1 = bm_b.faces.new((v_out[k], v_out[k2], v_rim[k2], v_rim[k]))
            f1.material_index = 1  # borde de hormigón/caliza
            f2 = bm_b.faces.new((v_rim[k], v_rim[k2], v_in[k2], v_in[k]))
            f2.material_index = 0  # talud ribereño
        # Fondo del estanque
        f_bot = bm_b.faces.new(list(reversed(v_in)))
        bmesh.ops.triangulate(bm_b, faces=[f_bot])
        for f in bm_b.faces:
            if f.material_index == 0:
                pass
        finish_mesh(name + "_Basin", bm_b, [mats["pond_bank"], mats["pond_liner"]], col, smooth=False)

        # 2) Superficie de agua PBR reflectante
        bm_w = bmesh.new()
        vw = [bm_w.verts.new((p[0], p[1], z_water)) for p in rim_pts]
        f_w = bm_w.faces.new(vw)
        bmesh.ops.triangulate(bm_w, faces=[f_w])
        finish_mesh(name + "_Water", bm_w, water_mat_map[wtype], col, smooth=False)


# ==============================================================================
# 7. COMPLEJO HISTÓRICO FALCON 9 (HARDSTAND, RAMPA, PTCR, FSS, CAA, HIF)
# ==============================================================================
def build_falcon9_historic_pad(mats):
    col = ensure_collection("02_Falcon9_Historic_Pad")
    root = bpy.data.objects.new("LC39A_Falcon9_Pad_Root", None)
    col.objects.link(root)

    H = 14.6  # Altura real de la meseta LC-39A (~48 ft)

    # 7.1 Talud elevado y meseta Hardstand (con trinchera de llamas Norte-Sur excavada)
    bm_pad = bmesh.new()

    def build_trapezoid_prism(bm, top_poly, bot_poly, z_top, z_bot, mat_top=0, mat_side=0):
        vt = [bm.verts.new((p[0], p[1], z_top)) for p in top_poly]
        vb = [bm.verts.new((p[0], p[1], z_bot)) for p in bot_poly]
        n = len(top_poly)
        ft = bm.faces.new(vt)
        ft.material_index = mat_top
        for k in range(n):
            k2 = (k + 1) % n
            fs = bm.faces.new((vb[k], vb[k2], vt[k2], vt[k]))
            fs.material_index = mat_side

    # Lóbulo Oeste de la meseta (donde se asienta la torre FSS en X=-26, Y=+8)
    west_top = [(-54.0, -52.0), (-11.0, -52.0), (-11.0,  56.0), (-48.0,  56.0), (-58.0,  22.0)]
    west_bot = [(-98.0, -80.0), (-11.0, -52.0), (-11.0,  95.0), (-82.0,  95.0), (-106.0, 26.0)]
    build_trapezoid_prism(bm_pad, west_top, west_bot, H, 0.0, mat_top=0, mat_side=0)

    # Lóbulo Este de la meseta (con cara Este hacia el muro PTCR y la pista hacia Starship)
    east_top = [( 11.0, -52.0), ( 48.0, -52.0), ( 50.0,  24.0), ( 44.0,  56.0), ( 11.0,  56.0)]
    east_bot = [( 11.0, -52.0), ( 78.0, -84.0), ( 78.0,  30.0), ( 76.0,  95.0), ( 11.0,  95.0)]
    build_trapezoid_prism(bm_pad, east_top, east_bot, H, 0.0, mat_top=0, mat_side=0)

    # Puente Sur sobre la trinchera (conecta ambos lóbulos y recibe la rampa Crawlerway)
    south_top = [(-11.0, -52.0), (11.0, -52.0), (11.0, -18.0), (-11.0, -18.0)]
    south_bot = [(-11.0, -52.0), (11.0, -52.0), (11.0, -18.0), (-11.0, -18.0)]
    build_trapezoid_prism(bm_pad, south_top, south_bot, H, 2.0, mat_top=0, mat_side=1)

    # Suelo y muros interiores de la trinchera de llamas Norte-Sur (X in [-11, +11], Y in [-18, +125])
    add_box(bm_pad, 0.0, 50.0, 0.5, 22.0, 140.0, 1.0, mat_idx=1)
    # Deflector de llamas en cuña histórico bajo el punto de lanzamiento (0, 0)
    v0 = bm_pad.verts.new((-10.5, -18.0, 1.0))
    v1 = bm_pad.verts.new(( 10.5, -18.0, 1.0))
    v2 = bm_pad.verts.new(( 10.5,  22.0, 1.0))
    v3 = bm_pad.verts.new((-10.5,  22.0, 1.0))
    v4 = bm_pad.verts.new((-10.5,  -4.0, 9.8))
    v5 = bm_pad.verts.new(( 10.5,  -4.0, 9.8))
    for face_vs in [(v0, v1, v5, v4), (v4, v5, v2, v3), (v0, v4, v3), (v1, v2, v5)]:
        f = bm_pad.faces.new(face_vs)
        f.material_index = 1

    # Rampa Crawlerway ascendiendo desde el Sur (Y=-270 Z=0.0 hasta Y=-52 Z=14.6)
    ramp_len_y0, ramp_len_y1 = -270.0, -52.0
    n_seg = 12
    for s in range(n_seg):
        t0 = s / n_seg
        t1 = (s + 1) / n_seg
        y0 = ramp_len_y0 + (ramp_len_y1 - ramp_len_y0) * t0
        y1 = ramp_len_y0 + (ramp_len_y1 - ramp_len_y0) * t1
        z0 = H * t0
        z1 = H * t1
        wt = 22.0  # semi-ancho superior de la rampa (44 m total)
        wb0 = wt + 1.85 * z0
        wb1 = wt + 1.85 * z1
        # Perfil transversal: base_W, top_W, top_E, base_E
        a0 = bm_pad.verts.new((-wb0, y0, 0.0))
        b0 = bm_pad.verts.new((-wt,  y0, z0))
        c0 = bm_pad.verts.new(( wt,  y0, z0))
        d0 = bm_pad.verts.new(( wb0, y0, 0.0))
        a1 = bm_pad.verts.new((-wb1, y1, 0.0))
        b1 = bm_pad.verts.new((-wt,  y1, z1))
        c1 = bm_pad.verts.new(( wt,  y1, z1))
        d1 = bm_pad.verts.new(( wb1, y1, 0.0))
        f_w = bm_pad.faces.new((a0, b0, b1, a1)); f_w.material_index = 0
        f_t = bm_pad.faces.new((b0, c0, c1, b1)); f_t.material_index = 0
        f_e = bm_pad.faces.new((c0, d0, d1, c1)); f_e.material_index = 0

    # Doble vía paralela del Transporter-Erector sobre la rampa Crawlerway (desde Y=-270 hasta Y=-18)
    for rail_x in (-11.0, -5.5, 5.5, 11.0):
        add_cylinder_between(bm_pad, (rail_x, -270.0, 0.15), (rail_x, -52.0, H + 0.15), 0.35, 0.35, segs=6, mat_idx=1)
        add_cylinder_between(bm_pad, (rail_x, -52.0, H + 0.15), (rail_x, -16.0, H + 0.15), 0.35, 0.35, segs=6, mat_idx=1)

    finish_mesh("LC39A_Hardstand_Berm_And_Ramp", bm_pad, [mats["historic_berm"], mats["concrete_dark"], mats["concrete_road"]], col, parent=root)

    # 7.2 Muro de contención Este / PTCR (sin caras coplanares -> cero artefactos negros en techo!)
    bm_ptcr = bmesh.new()
    # Cuerpo principal de hormigón empotrado en la cara Este (Z de 0.0 a 12.6 m)
    add_box(bm_ptcr, 50.0, -5.0, 6.3, 13.0, 42.0, 12.6, mat_idx=0)
    # Losa volada de coronación claramente separada en altura (Z de 12.65 a 14.35 m)
    add_box(bm_ptcr, 52.2, -5.0, 13.5, 13.5, 45.0, 1.7, mat_idx=0)
    # 7 pilastras verticales frontales con nichos/portones oscuros empotrados
    for k in range(7):
        py = -24.0 + k * 6.3
        add_box(bm_ptcr, 57.6, py, 6.3, 2.2, 1.4, 12.6, mat_idx=0)
        if k < 6:
            add_box(bm_ptcr, 56.6, py + 3.15, 5.8, 0.6, 4.7, 11.4, mat_idx=1)
    # Muros de aleta diagonales abriéndose hacia la explanada Este
    add_box(bm_ptcr, 62.5, -29.0, 5.0, 14.0, 2.0, 10.0, rot_z=math.radians(-28.0), mat_idx=0)
    add_box(bm_ptcr, 62.5,  19.0, 5.0, 14.0, 2.0, 10.0, rot_z=math.radians( 28.0), mat_idx=0)
    finish_mesh("LC39A_East_PTCR_Retaining_Wall", bm_ptcr, [mats["concrete_ptcr"], mats["concrete_dark"]], col, parent=root)

    # 7.3 Torre Fixed Service Structure (FSS) negra de SpaceX (106 m + pararrayos 24.4 m)
    fss_x, fss_y, fss_z = -26.0, 8.0, H
    bm_fss = bmesh.new()
    # Pedestal abierto con 4 columnas metálicas robustas (Z_rel 0 a 10 m)
    for sx in (-5.2, 5.2):
        for sy in (-5.2, 5.2):
            add_box(bm_fss, sx, sy, 5.5, 1.6, 1.6, 11.0, mat_idx=1)
    # Arriostramientos inferiores del pedestal
    for sx in (-5.2, 5.2):
        add_cylinder_between(bm_fss, (sx, -5.2, 1.0), (sx, 5.2, 10.0), 0.35, segs=6, mat_idx=1)
        add_cylinder_between(bm_fss, (sx,  5.2, 1.0), (sx, -5.2, 10.0), 0.35, segs=6, mat_idx=1)
    # Cuerpo principal revestido de paneles negros SpaceX (Z_rel 10 m a 106 m, 12.2 x 12.2 m)
    add_box(bm_fss, 0.0, 0.0, 58.0, 12.2, 12.2, 96.0, mat_idx=0)
    # Bandas horizontales de forjados y nervaduras verticales de esquina para dar escala real
    for lv_z in range(18, 105, 8):
        add_box(bm_fss, 0.0, 0.0, float(lv_z), 12.55, 12.55, 0.45, mat_idx=1)
        # Rejillas técnicas / ventanas pequeñas en caras Este y Sur
        for off in (-3.2, 0.0, 3.2):
            add_box(bm_fss, 6.22, off, lv_z + 3.0, 0.2, 1.6, 1.4, mat_idx=2)
            add_box(bm_fss, off, -6.22, lv_z + 3.0, 1.6, 0.2, 1.4, mat_idx=2)
    # Cornisa superior y caseta de maquinaria de azotea (Z_rel 106 a 109.5 m)
    add_box(bm_fss, 0.0, 0.0, 107.2, 12.6, 12.6, 2.2, mat_idx=1)
    add_box(bm_fss, -1.5, 1.0, 109.5, 6.5, 6.0, 2.8, mat_idx=0)
    # Mástil pararrayos blanco/gris de 24.4 m (Z_rel 108 a 132.4 m -> Z_world ~147 m)
    add_cylinder_between(bm_fss, (0.0, 0.0, 108.0), (0.0, 0.0, 132.4), 0.72, 0.24, segs=12, mat_idx=3)
    # Base en celosía del mástil
    for sx in (-2.2, 2.2):
        for sy in (-2.2, 2.2):
            add_cylinder_between(bm_fss, (sx, sy, 108.0), (0.0, 0.0, 114.5), 0.16, segs=6, mat_idx=1)
    # Baliza de aviación roja en la punta
    add_cylinder_between(bm_fss, (0.0, 0.0, 132.2), (0.0, 0.0, 133.2), 0.38, 0.38, segs=10, mat_idx=4)

    # Muro deflector oxidado / oscuro en la base oeste de la FSS (visible en el vídeo)
    add_box(bm_fss, -14.5, -2.0, 5.5, 1.4, 16.0, 11.0, mat_idx=5)

    finish_mesh(
        "LC39A_FSS_Tower_Black", bm_fss,
        [mats["fss_black"], mats["fss_steel"], mats["caa_glass"], mats["tower_white"], mats["beacon_red"], mats["rust_blast"]],
        col, parent=root, location=(fss_x, fss_y, fss_z)
    )

    # 7.4 Crew Access Arm (CAA) blanco/plata cerrado a Z_world = +80.0 m (Z_rel = +65.4 m)
    bm_caa = bmesh.new()
    # Bisagra de pivote en la cara Este de la FSS
    add_cylinder_between(bm_caa, (0.0, 0.0, -2.2), (0.0, 0.0, 2.2), 0.9, 0.9, segs=12, mat_idx=2)
    # Túnel aerodinámico blanco de 24.5 m extendido hacia el Este (+X)
    add_box(bm_caa, 12.2, 0.0, 0.0, 24.4, 3.1, 3.6, mat_idx=0)
    # Banda de ventanales panorámicos oscuros a ambos lados
    add_box(bm_caa, 12.4,  1.56, 0.25, 20.5, 0.12, 1.35, mat_idx=1)
    add_box(bm_caa, 12.4, -1.56, 0.25, 20.5, 0.12, 1.35, mat_idx=1)
    # Sala blanca (White Room) de acople al extremo +X
    add_box(bm_caa, 25.0, 0.0, 0.0, 2.6, 3.8, 4.1, mat_idx=0)
    add_box(bm_caa, 26.35, 0.0, 0.0, 0.3, 2.6, 2.8, mat_idx=2)
    finish_mesh(
        "LC39A_Crew_Access_Arm", bm_caa,
        [mats["caa_white"], mats["caa_glass"], mats["fss_steel"]],
        col, parent=root, location=(fss_x + 6.2, fss_y, 80.0)
    )

    # 7.5 Bastidor de lanzamiento Falcon 9 / Strongback base truss (sobre el borde de la trinchera)
    bm_f9m = bmesh.new()
    # Plataforma metálica puente sobre la trinchera en (0, 0, H)
    add_box(bm_f9m, 0.0, 0.0, 0.6, 24.0, 18.0, 1.2, mat_idx=0)
    # Hueco/marco estructural de soporte y pórtico negro de servicio lateral (visible en el vídeo junto a la FSS)
    for cx in (-11.0, -4.0, 4.0, 11.0):
        for cy in (-9.0, 9.0):
            add_box(bm_f9m, cx, cy, 8.0, 0.9, 0.9, 16.0, mat_idx=0)
    # Vigas superiores y diagonales del bastidor del Strongback / montaje
    for z_lv in (5.0, 10.5, 15.8):
        add_box(bm_f9m, 0.0, -9.0, z_lv, 22.8, 0.7, 0.7, mat_idx=0)
        add_box(bm_f9m, 0.0,  9.0, z_lv, 22.8, 0.7, 0.7, mat_idx=0)
        add_box(bm_f9m, -11.0, 0.0, z_lv, 0.7, 18.8, 0.7, mat_idx=0)
        add_box(bm_f9m,  11.0, 0.0, z_lv, 0.7, 18.8, 0.7, mat_idx=0)
    for k in range(3):
        x0 = -11.0 + k * 7.33
        x1 = x0 + 7.33
        add_cylinder_between(bm_f9m, (x0, -9.0, 1.0), (x1, -9.0, 15.5), 0.22, segs=6, mat_idx=0)
        add_cylinder_between(bm_f9m, (x0,  9.0, 1.0), (x1,  9.0, 15.5), 0.22, segs=6, mat_idx=0)
    # Base articulada del Strongback (en posición horizontal/retraída despejada)
    add_box(bm_f9m, 0.0, -24.0, 2.2, 6.5, 28.0, 3.2, mat_idx=0)
    finish_mesh("LC39A_Falcon9_Launch_Mount_Frame", bm_f9m, [mats["fss_steel"]], col, parent=root, location=(0.0, 0.0, H))

    # Socket listo para colocar un Falcon 9 / Falcon Heavy en el futuro
    sock_f9 = bpy.data.objects.new("Socket_Falcon9_Mount", None)
    sock_f9.empty_display_type = 'ARROWS'
    sock_f9.empty_display_size = 8.0
    sock_f9.location = (0.0, 0.0, H + 1.2)
    sock_f9.parent = root
    col.objects.link(sock_f9)

    # 7.6 HIF (Horizontal Integration Facility) en el arranque Sur de la rampa (0, -315, 0)
    bm_hif = bmesh.new()
    # Nave principal blanca SpaceX (36 m ancho × 76 m largo × 22 m alto)
    add_box(bm_hif, 0.0, 0.0, 11.0, 36.0, 76.0, 22.0, mat_idx=0)
    # Peto tecnico superior y pilastras estructurales cada 12 m
    add_box(bm_hif, 0.0, 0.0, 22.4, 36.8, 76.8, 1.0, mat_idx=1)
    for ry in range(-36, 37, 12):
        add_box(bm_hif, -18.18, float(ry), 11.0, 0.32, 0.38, 22.0, mat_idx=1)
        add_box(bm_hif,  18.18, float(ry), 11.0, 0.32, 0.38, 22.0, mat_idx=1)
    # Unidades HVAC detalladas en cubierta del HIF
    for hy in (-22.0, -6.0, 10.0, 24.0):
        epk.add_detailed_hvac_unit(bm_hif, -8.5, hy, 22.9, sx=3.8, sy=2.8, sz=1.3, mat_body=0, mat_dark=1)
        epk.add_detailed_hvac_unit(bm_hif,  8.5, hy, 22.9, sx=3.8, sy=2.8, sz=1.3, mat_body=0, mat_dark=1)
    # Portones gigantes de acceso de cohetes (Norte hacia la rampa y Sur) con marquesina
    add_box(bm_hif, 0.0,  38.1, 8.5, 22.0, 0.6, 17.0, mat_idx=1)
    add_box(bm_hif, 0.0, -38.1, 8.5, 22.0, 0.6, 17.0, mat_idx=1)
    add_box(bm_hif, 0.0,  38.5, 17.3, 23.0, 1.2, 0.5, mat_idx=1)
    add_box(bm_hif, 0.0, -38.5, 17.3, 23.0, 1.2, 0.5, mat_idx=1)
    # Anexo lateral de oficinas y salas de control al Oeste con ventanas
    add_box(bm_hif, -23.0, -6.0, 5.5, 10.0, 48.0, 11.0, mat_idx=0)
    add_box(bm_hif, -28.1, -6.0, 7.6, 0.2, 42.0, 2.2, mat_idx=3)
    add_box(bm_hif, -28.1, -6.0, 3.6, 0.2, 42.0, 2.2, mat_idx=3)
    # Losa de hormigón de aproximación del HIF
    add_box(bm_hif, 0.0, 0.0, 0.08, 62.0, 96.0, 0.16, mat_idx=2)
    finish_mesh(
        "LC39A_HIF_Hangar", bm_hif,
        [mats["hif_wall"], mats["hif_door"], mats["concrete_road"], mats["caa_glass"]],
        col, parent=root, location=(0.0, -315.0, 0.0)
    )

    # 7.7 Props realistas del recinto LC-39A (contenedores ISO en losas de acopio + pickups SpaceX junto al HIF)
    #     Estrictamente lejos de las torres, OLM y ruta NE del SPMT!
    col_props = ensure_collection("05_LC39A_Site_Props")
    props_root = bpy.data.objects.new("LC39A_Site_Props_Root", None)
    col_props.objects.link(props_root)

    iso_meshes = epk.build_iso_container_meshes()
    iso_spots = [
        (48.0, -78.0, "40ft", "white", 0.0),
        (48.0, -82.0, "40ft", "blue",  0.02),
        (48.0, -86.0, "40ft", "grey", -0.01),
        (86.0, -78.0, "40ft", "white", 0.01),
        (86.0, -82.0, "20ft", "grey",  0.03),
        (74.0, -54.0, "40ft", "blue",  0.0),
    ]
    for idx_i, (ix, iy, sz_k, ck, rz) in enumerate(iso_spots):
        ob_i = bpy.data.objects.new(f"LC39A_ISO_Container_{idx_i:02d}", iso_meshes[(sz_k, ck)])
        col_props.objects.link(ob_i); ob_i.parent = props_root
        ob_i.location = (ix, iy, 0.26)
        ob_i.rotation_euler = (0.0, 0.0, rz)

    fleet_meshes = epk.build_realistic_vehicle_meshes()
    rng_v = random.Random(3901)
    park_spots = [
        (-34.0, -298.0, 0.0), (-34.0, -304.0, 0.05), (-34.0, -310.0, -0.04),
        (-34.0, -316.0, 0.02), (-34.0, -322.0, -0.03), (-34.0, -328.0, 0.04),
        ( 64.0,  -92.0, 1.57), ( 70.0,  -92.0, 1.54), ( 76.0,  -92.0, 1.60),
    ]
    for idx_v, (vx, vy, vrot) in enumerate(park_spots):
        ob_v = bpy.data.objects.new(f"LC39A_Support_Vehicle_{idx_v:02d}", rng_v.choice(fleet_meshes))
        col_props.objects.link(ob_v); ob_v.parent = props_root
        ob_v.location = (vx, vy, 0.16)
        ob_v.rotation_euler = (0.0, 0.0, vrot)


# ==============================================================================
# 8. HITOS DE LC-39A: TORRE DE AGUA (88.4 m), ESFERA LOX (Ø 21 m) Y GRANJA 2026
# ==============================================================================
def build_water_and_cryo_landmarks(mats):
    col = ensure_collection("04_Water_Cryo_Landmarks")

    # 8.1 Torre de Agua Sound Suppression (88.4 m) en (+60, +145, 0)
    wt_pos = (60.0, 145.0, 0.0)
    bm_wt = bmesh.new()
    # Losa circular blanca base
    add_cylinder_between(bm_wt, (0, 0, 0.0), (0, 0, 0.35), 11.5, 11.5, segs=32, mat_idx=1)
    # Columna central vertical blanca (tubería principal de bajada)
    add_cylinder_between(bm_wt, (0, 0, 0.35), (0, 0, 74.5), 1.65, 1.55, segs=20, mat_idx=0)
    # 6 patas tubulares inclinadas esbeltas + anillos horizontales + tirantes en X
    n_legs = 6
    r_bot, r_top = 8.4, 6.2
    z_top_legs = 74.5
    tiers = [0.4, 15.0, 30.0, 45.0, 60.0, 74.5]
    leg_pts = []
    for t_z in tiers:
        frac = (t_z - 0.4) / (z_top_legs - 0.4)
        rad = r_bot + (r_top - r_bot) * frac
        ring = []
        for k in range(n_legs):
            ang = 2.0 * math.pi * k / n_legs
            ring.append((rad * math.cos(ang), rad * math.sin(ang), t_z))
        leg_pts.append(ring)

    for k in range(n_legs):
        add_cylinder_between(bm_wt, leg_pts[0][k], leg_pts[-1][k], 0.36, 0.32, segs=10, mat_idx=0)
    for ti in range(1, len(tiers)):
        for k in range(n_legs):
            k2 = (k + 1) % n_legs
            # Puntal horizontal perimetral y radial al tubo central
            add_cylinder_between(bm_wt, leg_pts[ti][k], leg_pts[ti][k2], 0.18, 0.18, segs=8, mat_idx=0)
            add_cylinder_between(bm_wt, leg_pts[ti][k], (0.0, 0.0, tiers[ti]), 0.14, 0.14, segs=6, mat_idx=0)
            # Tirantes diagonales en X entre niveles
            add_cylinder_between(bm_wt, leg_pts[ti - 1][k], leg_pts[ti][k2], 0.10, 0.10, segs=6, mat_idx=0)
            add_cylinder_between(bm_wt, leg_pts[ti - 1][k2], leg_pts[ti][k], 0.10, 0.10, segs=6, mat_idx=0)

    # Depósito superior abombado blanco (Z = 73.5 a 87.2 m, Ø 17.4 m) + pasarela perimetral
    profile = [
        (73.2, 4.4), (74.6, 7.2), (76.6, 8.7), (79.8, 8.85),
        (82.8, 8.6), (85.2, 7.1), (86.8, 4.0), (87.8, 1.6), (88.4, 0.0)
    ]
    segs = 28
    rings = []
    for pz, pr in profile:
        if pr < 0.05:
            rings.append([bm_wt.verts.new((0.0, 0.0, pz))])
        else:
            rings.append([bm_wt.verts.new((pr * math.cos(2 * math.pi * k / segs), pr * math.sin(2 * math.pi * k / segs), pz)) for k in range(segs)])
    for ri in range(len(rings) - 1):
        r0, r1 = rings[ri], rings[ri + 1]
        if len(r1) == 1:
            apex = r1[0]
            for k in range(segs):
                f = bm_wt.faces.new((r0[k], r0[(k + 1) % segs], apex))
                f.material_index = 0
        else:
            for k in range(segs):
                k2 = (k + 1) % segs
                f = bm_wt.faces.new((r0[k], r0[k2], r1[k2], r1[k]))
                f.material_index = 0
    # Cúpula superior de ventilación + pasarela perimetral
    add_cylinder_between(bm_wt, (0, 0, 87.8), (0, 0, 89.4), 1.6, 1.3, segs=16, mat_idx=0)
    finish_mesh("LC39A_Water_Tower_88m", bm_wt, [mats["tower_white"], mats["slab_white"]], col, location=wt_pos, smooth=True)

    # 8.2 Esfera Criogénica LOX Noroeste (Ø 21 m) en (-265, +195, 0)
    lox_pos = (-265.0, 195.0, 0.0)
    bm_lox = bmesh.new()
    # Losa base de hormigón
    add_box(bm_lox, 0.0, 0.0, 0.15, 34.0, 34.0, 0.30, mat_idx=2)
    # Gran esfera blanca Ø 21 m centrada en Z = 14.5 m
    res_s = bmesh.ops.create_uvsphere(bm_lox, u_segments=32, v_segments=20, radius=10.5, matrix=Matrix.Translation((0.0, 0.0, 14.5)))
    s_verts = set(res_s["verts"])
    for f in bm_lox.faces:
        if all(v in s_verts for v in f.verts):
            f.material_index = 0
    # 10 columnas soporte verticales alrededor del ecuador
    n_cols = 10
    for k in range(n_cols):
        ang = 2.0 * math.pi * k / n_cols
        px = 10.3 * math.cos(ang)
        py = 10.3 * math.sin(ang)
        add_cylinder_between(bm_lox, (px, py, 0.3), (px, py, 14.5), 0.45, 0.45, segs=10, mat_idx=0)
        ang2 = 2.0 * math.pi * ((k + 1) % n_cols) / n_cols
        px2, py2 = 10.3 * math.cos(ang2), 10.3 * math.sin(ang2)
        add_cylinder_between(bm_lox, (px, py, 1.5), (px2, py2, 10.5), 0.14, 0.14, segs=6, mat_idx=1)
    # Plataforma de acceso superior y tuberías criogénicas adyacentes
    add_cylinder_between(bm_lox, (0, 0, 24.8), (0, 0, 25.8), 2.6, 2.6, segs=16, mat_idx=1)
    add_cylinder_between(bm_lox, (10.5, 0.0, 2.2), (24.0, -8.0, 2.2), 0.45, 0.45, segs=10, mat_idx=1)
    # 3 tanques horizontales auxiliares junto a la esfera LOX (visibles en el vídeo y satélite)
    for idx in range(3):
        add_cylinder_between(bm_lox, (14.0, -18.0 - idx * 5.2, 2.4), (30.0, -18.0 - idx * 5.2, 2.4), 1.55, 1.55, segs=14, mat_idx=0)
    finish_mesh("LC39A_LOX_Sphere_NW", bm_lox, [mats["sphere_white"], mats["pipe_silver"], mats["concrete_road"]], col, location=lox_pos, smooth=True)

    # 8.3 Granja de Tanques Criogénicos y Diluvio Starship 2026 (colección conmutable!)
    col_tf = ensure_collection("04_Starship_TankFarm_GSE")
    tf_root = bpy.data.objects.new("LC39A_Starship_TankFarm_Root", None)
    col_tf.objects.link(tf_root)

    bm_tf = bmesh.new()
    # Losa principal de la granja de tanques al NNE del pad Starship (X in [145, 255], Y in [120, 215])
    add_box(bm_tf, 202.0, 165.0, 0.18, 96.0, 74.0, 0.36, mat_idx=2)
    # 6 tanques criogénicos verticales blancos (LOX / LCH4 / LN2, Ø 7.4 m × 25 m)
    for row in range(2):
        for col_i in range(3):
            tx = 166.0 + col_i * 15.0
            ty = 148.0 + row * 22.0
            add_cylinder_between(bm_tf, (tx, ty, 0.4), (tx, ty, 24.0), 3.7, 3.7, segs=20, mat_idx=0)
            # Cúpula superior semiesférica
            res_d = bmesh.ops.create_uvsphere(bm_tf, u_segments=20, v_segments=10, radius=3.7, matrix=Matrix.Translation((tx, ty, 24.0)))
            d_verts = set(res_d["verts"])
            for f in bm_tf.faces:
                if all(v in d_verts for v in f.verts):
                    f.material_index = 0
            # Anillo de conexión
            add_cylinder_between(bm_tf, (tx, ty, 3.0), (tx, ty - 6.0, 3.0), 0.35, 0.35, segs=8, mat_idx=1)
    # 4 tanques horizontales de agua de diluvio / gases de alta presión
    for k in range(4):
        hy = 136.0 + k * 12.0
        add_cylinder_between(bm_tf, (218.0, hy, 2.8), (244.0, hy, 2.8), 1.9, 1.9, segs=16, mat_idx=0)
        # Soportes de hormigón
        add_box(bm_tf, 223.0, hy, 1.0, 1.2, 3.6, 2.0, mat_idx=2)
        add_box(bm_tf, 239.0, hy, 1.0, 1.2, 3.6, 2.0, mat_idx=2)
    # Colector de tuberías criogénicas hacia la torre Starship
    add_cylinder_between(bm_tf, (182.0, 134.0, 2.6), (195.0, 44.0, 2.6), 0.55, 0.55, segs=10, mat_idx=1)
    add_cylinder_between(bm_tf, (185.0, 134.0, 2.6), (198.0, 44.0, 2.6), 0.55, 0.55, segs=10, mat_idx=1)
    # Subestación / nave de compresores y subenfriadores
    add_box(bm_tf, 230.0, 190.0, 4.5, 24.0, 14.0, 9.0, mat_idx=3)
    # Antorcha de metano (Flare Stack de 30 m) en el extremo NNE (162, 234)
    fx, fy = 162.0, 234.0
    add_box(bm_tf, fx, fy, 0.2, 8.0, 8.0, 0.4, mat_idx=2)
    add_cylinder_between(bm_tf, (fx, fy, 0.4), (fx, fy, 30.0), 0.42, 0.28, segs=10, mat_idx=1)
    for k in range(3):
        ang = 2.0 * math.pi * k / 3.0
        add_cylinder_between(bm_tf, (fx + 3.2 * math.cos(ang), fy + 3.2 * math.sin(ang), 0.4), (fx, fy, 22.0), 0.10, 0.10, segs=6, mat_idx=1)

    finish_mesh(
        "LC39A_Starship_TankFarm_2026", bm_tf,
        [mats["tank_steel"], mats["pipe_silver"], mats["concrete_road"], mats["hif_wall"]],
        col_tf, parent=tf_root, smooth=True
    )


# ==============================================================================
# 9. INTEGRACIÓN DIRECTA (APPEND) DE LA PLATAFORMA STARSHIP YA MODELADA
# ==============================================================================
def append_existing_starship_pad():
    col_starship = ensure_collection("03_Starship_Pad_LC39A")

    target_cols = [
        "pad2_complex_assembly",
        "pad2_tower_v2",
        "pad2_olm_trench",
        "pad2_chopsticks",
        "pad2_sqd_arm",
    ]
    with bpy.data.libraries.load(PAD2_BLEND_PATH, link=False) as (data_from, data_to):
        data_to.collections = [c for c in target_cols if c in data_from.collections]

    for c in data_to.collections:
        if c is not None and c.name not in col_starship.children:
            col_starship.children.link(c)

    root = bpy.data.objects.get("pad2_complex_assembly_Root")
    if root is None:
        raise RuntimeError("No se encontró 'pad2_complex_assembly_Root' tras el append desde pad2_complex_assembly.blend")

    root.location = STARSHIP_POS
    root.rotation_euler = (0.0, 0.0, STARSHIP_ROT_Z)

    # Limpiar posible desplazamiento accidental de subcolecciones duplicadas en la escena raíz
    for c in list(bpy.context.scene.collection.children):
        if c.name in target_cols:
            bpy.context.scene.collection.children.unlink(c)

    # Ajustar ligeramente la losa blanca Pad_Base_Slab para integrarse limpio con la explanada LC-39A
    slab = bpy.data.objects.get("Pad_Base_Slab")
    if slab:
        slab.location.z = -0.02

    # Posicionar los Chopsticks a altura media-baja (~44 m) como en el vídeo de referencia
    # y ajustar la correa de izado si no tiene driver automático
    chop_root = bpy.data.objects.get("pad2_chopsticks_Root")
    if chop_root:
        old_z = chop_root.location.z
        new_z = 44.0
        chop_root.location.z = new_z
        belt = bpy.data.objects.get("Tower_Hoist_Belt_Drop")
        if belt and not (belt.animation_data and belt.animation_data.drivers):
            # Escalar proporcionalmente el cable de caída desde el techo (Z=142.8) hasta la nueva Z
            old_drop = max(1.0, 142.8 - old_z)
            new_drop = max(1.0, 142.8 - new_z)
            belt.scale.z *= (new_drop / old_drop)

    return root


# ==============================================================================
# 10. CÁMARAS ESTÁTICAS (SIN ANIMACIÓN) PARA INSPECCIÓN Y CAPTURAS
# ==============================================================================
def build_static_cameras(scene):
    col = ensure_collection("06_Cameras_Lighting")

    cam_specs = [
        # Ángulo 1: Encuadre fiel al inicio del vídeo de referencia (desde SSW mirando NNE — incluye LOX, FSS, Agua, Starship completa y playa Atlántica!)
        ("Cam_01_RefVideo_AngleA", ( 55.0, -445.0, 210.0), ( 70.0,  35.0, 42.0), 30.0),
        # Ángulo 2: Encuadre fiel al final del vídeo de referencia (desde SSE mirando NNW — Starship completa + reflejo en estanque azul + FSS + LOX!)
        ("Cam_02_RefVideo_AngleB", (325.0, -405.0, 195.0), ( 85.0,  25.0, 44.0), 30.0),
        # Ángulo 3: Panorámica aérea general completa (todo el octógono LC-39A + HIF + Tank Farm + Costa Atlántica)
        ("Cam_03_Aerial_Overview", (-295.0, -510.0, 345.0), ( 85.0,  10.0, 18.0), 26.0),
        # Ángulo 4: Hero close-up de la Plataforma Starship completa (de base y trinchera a cabeza de 147 m + estanques azules)
        ("Cam_04_Starship_Hero",   (375.0, -235.0,  72.0), (205.0,   5.0, 68.0), 26.0),
        # Ángulo 5: Hero close-up del Pad Histórico Falcon 9 (rampa + PTCR + FSS completa con pararrayos + CAA + Torre de agua)
        ("Cam_05_Falcon9_Hero",    (175.0, -215.0,  86.0), (-15.0,  15.0, 68.0), 28.0),
    ]

    cams = []
    for name, eye, target, lens in cam_specs:
        cd = bpy.data.cameras.new(name + "_Data")
        cd.lens = lens
        cd.clip_start = 0.5
        cd.clip_end = 25000.0
        cam = bpy.data.objects.new(name, cd)
        col.objects.link(cam)
        cam.location = Vector(eye)
        cam.rotation_euler = (Vector(target) - Vector(eye)).to_track_quat('-Z', 'Y').to_euler()
        cams.append(cam)

    scene.camera = cams[0]
    return cams


# ==============================================================================
# 11. AUDITORÍA DETERMINISTA Y CONFIGURACIÓN DE ESCENA
# ==============================================================================
def audit_scene():
    bpy.context.view_layer.update()
    total_meshes = 0
    total_tris = 0
    for o in bpy.data.objects:
        if o.type == 'MESH':
            total_meshes += 1
            total_tris += sum(max(1, len(p.vertices) - 2) for p in o.data.polygons)

    starship_root = bpy.data.objects.get("pad2_complex_assembly_Root")
    fss = bpy.data.objects.get("LC39A_FSS_Tower_Black")
    wt = bpy.data.objects.get("LC39A_Water_Tower_88m")
    lox = bpy.data.objects.get("LC39A_LOX_Sphere_NW")

    print("=== LC-39A FLORIDA SCENE AUDIT ===")
    print(f"Total Meshes: {total_meshes} | Total Triangles: {total_tris:,}")
    print(f"Starship Pad Root: {starship_root.name if starship_root else 'MISSING'} | loc={tuple(round(v,1) for v in starship_root.location)} | rot_z={math.degrees(starship_root.rotation_euler.z):.1f} deg")
    print(f"Falcon 9 FSS:      {fss.name if fss else 'MISSING'} | loc={tuple(round(v,1) for v in fss.location)}")
    print(f"Water Tower:       {wt.name if wt else 'MISSING'} | loc={tuple(round(v,1) for v in wt.location)}")
    print(f"LOX Sphere NW:     {lox.name if lox else 'MISSING'} | loc={tuple(round(v,1) for v in lox.location)}")

    # Verificar que todos los materiales tienen BSDF_PRINCIPLED
    missing_bsdf = []
    for m in bpy.data.materials:
        if m.use_nodes and not any(n.type == 'BSDF_PRINCIPLED' for n in m.node_tree.nodes):
            missing_bsdf.append(m.name)
    print(f"Materials count: {len(bpy.data.materials)} | Non-Principled: {missing_bsdf}")


def main():
    # Partir de escena limpia vacía
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = "LC39A_Florida"
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0

    # 1. Cielo + Sol + Materiales PBR
    build_florida_sky_and_sun(scene)
    mats = build_materials()

    # 2. Entorno costero de Merritt Island + Océano Atlántico 32 km
    build_florida_environment(mats)

    # 3. Terreno octogonal, carreteras de hormigón y losas
    build_compound_ground_and_roads(mats)

    # 4. Estanques de retención interiores (omitidos si ALL_PONDS está vacío)
    if ALL_PONDS:
        build_retention_ponds(mats)

    # 5. Complejo histórico Falcon 9 (Hardstand, Rampa, PTCR, FSS, CAA, HIF)
    build_falcon9_historic_pad(mats)

    # 6. Torre de agua 88.4 m, Esfera LOX NW y Granja de Tanques Starship 2026
    build_water_and_cryo_landmarks(mats)

    # 7. Plataforma Starship existente (append directo desde pad2_complex_assembly.blend)
    append_existing_starship_pad()

    # 8. Cámaras estáticas (sin animación)
    build_static_cameras(scene)

    # Motor EEVEE 5.1 Raytracing fotorrealista por defecto (empaquetando mapas PBR 2K)
    epk.configure_eevee_photoreal(scene, render_samples=48, viewport_samples=24)
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.image_settings.file_format = 'PNG'
    epk.pack_all_external_images()

    audit_scene()

    os.makedirs(os.path.dirname(OUTPUT_BLEND_PATH), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=OUTPUT_BLEND_PATH)
    print(f"SAVED LC-39A BLEND: {OUTPUT_BLEND_PATH}", flush=True)


if __name__ == "__main__":
    main()
