# -*- coding: utf-8 -*-
"""
build_roberts_road_florida.py
Generador arquitectónico e industrial completo del Área de Construcción y
Operaciones de SpaceX en Roberts Road (Kennedy Space Center, Florida)
en Blender 5.1.2 (escala física real 1:1, Z-up, 1 u = 1.0 m).

Sistema de coordenadas:
  - Origen (0, 0, 0): eje del vial interno Este-Oeste entre el sector Norte
    (Gigabay) y el sector Sur (HangarX / Estanques / Nave Negra-Blanca).
  - +X = Este (hacia la vía de servicio Este y autovía Kennedy Pkwy / SR 3)
  - +Y = Norte (hacia la Gigabay y gran explanada norte)
  - -Y = Sur (hacia HangarX, estanques centrales, nave negra-blanca y Roberts Rd)
  - +Z = Arriba (Z = 0.0 m = rasante nivelada del campus)

Características principales:
  - Reutiliza íntegramente por append las 6 colecciones arquitectónicas puras
    de `gigabay.blend` (`01_Exterior_Envelope` a `06_Cores_Stairs_And_Lighting`
    bajo `gigabay_Root`, 115 × 95 × 116 m), sin vehículos/SPMTs de Starbase Texas.
  - Planta maestra 2026 basada en las dos referencias aéreas de Roberts Road
    (`images (24).jpg` y `Gh7ih3IWMAETlRp.webp`):
      * Gigabay Florida (+112.5, +99.5, 0) + gran explanada norte + parking NE
      * HangarX blanco original (3 cuerpos) + aparcamiento norte HangarX
      * Gran nave negra-y-blanca con cuerpo Sur elevado blanco, rejilla 4×9 de
        unidades HVAC en cubierta y anexo de oficinas acristalado SW (2 plantas)
      * 4 estanques de retención excavados (2 centrales + 2 canales occidentales)
        con agua PBR reflectante
      * Franja central: depósito vertical blanco (Ø 14 m), 2 naves/carpas blancas
        rectangulares, estructura metálica de ampliación en construcción, talleres
        auxiliares y aparcamiento central
      * Red viaria completa (Kennedy Pkwy / SR 3 de 4 carriles, vía de servicio
        Este, Roberts Road al Sur y vial interno E-O con curva SW)
      * Entorno subtropical de Merritt Island (16 km × 16 km) con bosque denso NW,
        vegetación 3D instanciada y cielo diurno procedural de Florida
      * Colecciones conmutables en 1 clic: grúas de obra (`07_Construction_Cranes_Yard`)
        y coches/contenedores/props (`08_Vehicles_Parking_Props`).
"""

import math
import os
import random
import shutil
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
GIGABAY_BLEND_PATH = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\gigabay.blend"
OUTPUT_BLEND_MAIN = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\florida\roberts_road_florida.blend"
OUTPUT_BLEND_COPY = None  # Ruta canónica única en SimuladorStarship\Blender\florida\roberts_road_florida.blend

# Posición verificada de la Gigabay en Roberts Road (115 m E-O x 95 m N-S x 116 m H)
GIGABAY_POS = Vector((112.5, 99.5, 0.0))
GIGABAY_ROT_Z = 0.0  # -Y (2 megaportones) hacia el Sur (vial interno y losa)

# Polígono unificado del campus nivelado (antihorario, metros)
# Engloba el sector Sur (HangarX + Estanques Centrales + Nave Negra-Blanca)
# y el sector Norte (Gigabay + Explanada Norte + Parking NE), dejando el bosque NW intacto.
CAMPUS_POLY = [
    (-172.0, -368.0),  # SW (junto al canal SW y Roberts Rd)
    ( 198.0, -368.0),  # SE (esquina Roberts Rd con vía servicio Este)
    ( 198.0,  428.0),  # NE (extremo norte del parking NE de obra)
    ( -18.0,  428.0),  # NW-Norte (borde oeste de la explanada norte)
    ( -18.0,    6.0),  # Esquina interior bosque NW con vial interno E-O
    ( -94.0,    6.0),  # Curva NW del vial interno
    (-144.0,  -66.0),  # Talud diagonal bordeando bosque NW
    (-172.0, -124.0),  # Enlace oeste hacia la nave negra-blanca
]

# Definición de los 4 estanques de retención (rectángulos suavizados)
def make_rect_poly(x0, y0, x1, y1, chamfer=4.5):
    c = min(chamfer, 0.25 * (x1 - x0), 0.25 * (y1 - y0))
    return [
        (x0 + c, y0),
        (x1 - c, y0),
        (x1, y0 + c),
        (x1, y1 - c),
        (x1 - c, y1),
        (x0 + c, y1),
        (x0, y1 - c),
        (x0, y0 + c),
    ]


PONDS = [
    # (nombre, polígono, water_mat_key, z_water, z_floor)
    ("Pond_Central_North", make_rect_poly(  24.0, -120.0,   66.0,  -24.0, 5.0), "water_pond_deep", -0.65, -2.35),
    ("Pond_Central_South", make_rect_poly(  24.0, -326.0,   66.0, -142.0, 5.0), "water_pond_deep", -0.65, -2.35),
    ("Pond_West_SW",       make_rect_poly(-216.0, -360.0, -174.0, -144.0, 4.5), "water_canal_teal", -0.65, -2.40),
    ("Pond_West_NW",       make_rect_poly(-216.0, -122.0, -174.0,  260.0, 4.5), "water_canal_teal", -0.65, -2.40),
]


# ==============================================================================
# UTILIDADES DE COLOR, NODOS PBR (BLENDER 5.1.2) Y GEOMETRÍA BMESH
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


def make_simple_pbr(name, color_hex, metallic=0.0, roughness=0.65, noise_scale=0.0, bump_strength=0.0, coat=0.0):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (600, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (300, 0)
    col = hex_lin(color_hex) if isinstance(color_hex, str) else color_hex
    bsdf.inputs["Base Color"].default_value = col
    bsdf.inputs["Metallic"].default_value = min(float(metallic), 0.50)
    bsdf.inputs["Roughness"].default_value = float(roughness)
    if coat > 0.0 and "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = 0.08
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


def add_road_strip(bm_r, pts, width, z=0.07, closed=False, mat_idx=0):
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
        tang = t1 + t2
        if tang.length < 1e-4:
            tang = t2 if t2.length > 1e-4 else Vector((1, 0, 0))
        else:
            tang.normalize()
        nrm = Vector((-tang.y, tang.x, 0.0))
        half_w = width * 0.5
        if (closed or (0 < idx < n - 1)) and t1.length > 1e-4 and t2.length > 1e-4:
            n1 = Vector((-t1.y, t1.x, 0.0))
            denom = max(0.45, nrm.dot(n1))
            half_w = min(width * 0.85, (width * 0.5) / denom)
        pl = p + nrm * half_w
        pr = p - nrm * half_w
        left_v.append(bm_r.verts.new((pl.x, pl.y, z)))
        right_v.append(bm_r.verts.new((pr.x, pr.y, z)))
    for k in range(seg_count):
        k2 = (k + 1) % n
        f = bm_r.faces.new((left_v[k], right_v[k], right_v[k2], left_v[k2]))
        f.material_index = mat_idx


# ==============================================================================
# 1. CIELO DIURNO DE FLORIDA + SOL DIRECCIONAL
# ==============================================================================
def build_florida_sky_and_sun(scene):
    epk.configure_eevee_photoreal(scene, render_samples=48, viewport_samples=24)
    w, sun = epk.setup_photoreal_sky_and_mist(
        scene,
        world_name="RobertsRoad_Florida_Sky",
        hdri_key="sky_florida_partly_cloudy",
        sun_azimuth_deg=-125.0,
        sun_elev_deg=36.0,
        sun_energy=4.3,
        hdri_strength=1.08,
        hdri_rot_z_deg=35.0,
        exposure=-0.28,
        mist_start=320.0,
        mist_depth=4200.0,
        mist_strength=0.38,
        mist_color_hex="#BED5E7",
        sun_col_name="06_Cameras_Lighting",
    )
    return w, sun


# ==============================================================================
# 2. BIBLIOTECA DE MATERIALES PBR (BLENDER 5.1.2)
# ==============================================================================
def build_materials():
    mats = {}

    # 2.1 Terreno interior de obra: arena caliza clara + grava compactada PBR 2K
    mats["limestone_sand"] = epk.make_pbr_triplanar_material(
        "RR_Florida_Limestone_Sand",
        "coast_sand",
        tile_meters=14.0,
        tint_hex="#CFC5B2",
        tint_strength=0.38,
        metallic=0.0,
        rough_min=0.78,
        rough_max=0.96,
        normal_strength=0.88,
        ao_dirt_strength=0.38,
        ao_distance=2.8,
        macro_variation=0.34,
        macro_scale=0.014,
    )

    # 2.2 Terreno subtropical exterior de Merritt Island (verde sotobosque real + normal 2K)
    mats["florida_ground"] = epk.make_pbr_florida_flatwoods("RR_Florida_Flatwoods_Ground")

    # 2.3 Hormigon claro de losas + asfalto PBR 2K de carreteras y parkings
    mats["concrete_apron"]  = epk.make_pbr_concrete_wharf("RR_Concrete_Apron", tint_hex="#C3BFB6")
    mats["asphalt_road"]    = epk.make_pbr_asphalt("RR_Asphalt_Road", dark=False)
    mats["asphalt_parking"] = epk.make_pbr_asphalt("RR_Asphalt_Parking", dark=True)
    mats["road_stripe_white"]  = make_simple_pbr("RR_Road_Stripe_White", "#DCDFE2", metallic=0.0, roughness=0.72)
    mats["road_stripe_yellow"] = make_simple_pbr("RR_Road_Stripe_Yellow", "#C89824", metallic=0.0, roughness=0.70)
    mats["grass_verge"]     = epk.make_pbr_florida_flatwoods("RR_Grass_Verge")
    mats["pond_bank_earth"] = epk.make_pbr_triplanar_material("RR_Pond_Bank_Earth", "gravel_trail", tile_meters=3.8, tint_hex="#5A533E", tint_strength=0.40, rough_min=0.82, rough_max=0.96, normal_strength=0.90)

    # 2.4 Agua PBR fisicamente real (Metallic=0, IOR=1.333)
    mats["water_pond_deep"]  = epk.make_pbr_water("RR_Water_Pond_Deep",  style="pond_deep",    animated=False)
    mats["water_canal_teal"] = epk.make_pbr_water("RR_Water_Canal_Teal", style="florida_port", animated=False)

    # 2.5 Materiales arquitectonicos PBR 2K de edificios SpaceX (chapa corrugada, portones con lamas, vidrio Fresnel)
    mats["hx_wall_white"]    = epk.make_pbr_corrugated_facade("RR_HangarX_Wall_White",   "#D6DBE0", tile_m=3.4, metallic=0.18, rough_min=0.40, rough_max=0.64)
    mats["hx_roof_grey"]     = epk.make_pbr_corrugated_facade("RR_HangarX_Roof_Grey",    "#BCC2C8", tile_m=4.2, metallic=0.24, rough_min=0.46, rough_max=0.72)
    mats["hx_trim_dark"]     = epk.make_pbr_painted_steel("RR_HangarX_Trim_Dark",        "#3E444C", metallic=0.40, rough_min=0.38, rough_max=0.60)
    mats["hx_door_grey"]     = epk.make_pbr_roller_door("RR_HangarX_Door_Grey",          "#4E545E")

    mats["bh_wall_black"]    = epk.make_pbr_corrugated_facade("RR_BlackHangar_Cladding", "#16191E", tile_m=3.2, metallic=0.22, rough_min=0.40, rough_max=0.64)
    mats["bh_wall_white"]    = epk.make_pbr_corrugated_facade("RR_BlackHangar_WhiteBay", "#E0E4E8", tile_m=3.2, metallic=0.16, rough_min=0.38, rough_max=0.60)
    mats["bh_roof_tpo"]      = epk.make_pbr_triplanar_material("RR_BlackHangar_Roof_TPO", "concrete_clean", tile_meters=9.5, tint_hex="#D6DBE0", tint_strength=0.62, rough_min=0.58, rough_max=0.84, desaturate_base=True)
    mats["bh_hvac_silver"]   = epk.make_pbr_painted_steel("RR_HVAC_Unit_Metal",          "#B4BCC4", metallic=0.46, rough_min=0.34, rough_max=0.54)
    mats["bh_glass_dark"]    = epk.make_pbr_glass("RR_Office_Curtain_Glass",             "#101D2A", rough=0.05)

    mats["tent_white_fabric"]= epk.make_pbr_triplanar_material("RR_Tent_White_Fabric", "concrete_clean", tile_meters=4.5, tint_hex="#E2E6EA", tint_strength=0.72, rough_min=0.52, rough_max=0.78, normal_strength=0.35, desaturate_base=True)
    mats["steel_frame_grey"] = epk.make_pbr_painted_steel("RR_Steel_Frame_Grey",         "#484F58", metallic=0.52, rough_min=0.38, rough_max=0.60)
    mats["tank_white"]       = epk.make_pbr_painted_steel("RR_Tank_White_Steel",         "#DCE0E6", metallic=0.18, rough_min=0.34, rough_max=0.54)
    mats["pipe_silver"]      = epk.make_pbr_painted_steel("RR_Pipe_Silver",              "#9BA2AB", metallic=0.56, rough_min=0.30, rough_max=0.48)

    # 2.6 Gruas de obra, contenedores, arboles y vehiculos (compatibilidad de claves)
    mats["crane_red"]        = epk.make_pbr_painted_steel("RR_Crane_Red_Orange",    "#A4301C", metallic=0.28, rough_min=0.38, rough_max=0.60)
    mats["crane_yellow"]     = epk.make_pbr_painted_steel("RR_Crane_Safety_Yellow", "#C9921A", metallic=0.24, rough_min=0.40, rough_max=0.62)
    mats["crane_dark"]       = epk.make_pbr_painted_steel("RR_Crane_Track_Dark",    "#22252A", metallic=0.46, rough_min=0.42, rough_max=0.66)

    mats["foliage_pine_dark"]= make_simple_pbr("RR_Foliage_Pine_Dark",    "#22361C", metallic=0.0, roughness=0.88)
    mats["foliage_scrub_mid"]= make_simple_pbr("RR_Foliage_Scrub_Mid",    "#3A4E27", metallic=0.0, roughness=0.90)
    mats["foliage_olive"]    = make_simple_pbr("RR_Foliage_Olive_Warm",   "#536034", metallic=0.0, roughness=0.90)
    mats["tree_trunk"]       = make_simple_pbr("RR_Tree_Trunk_Bark",      "#4B3E31", metallic=0.0, roughness=0.92)

    car_colors = [
        ("car_white",  "#DFE3E8"),
        ("car_silver", "#9EA5AE"),
        ("car_grey",   "#555B63"),
        ("car_black",  "#181B20"),
        ("car_blue",   "#1E3E66"),
        ("car_red",    "#8E2222"),
        ("car_tan",    "#9E907C"),
    ]
    for k, hx in car_colors:
        mats[k] = epk.make_pbr_car_paint("RR_" + k, hx)
    mats["car_glass"] = epk.make_pbr_glass("RR_Car_Glass", "#101820", rough=0.05)
    mats["cont_blue"] = epk.make_pbr_corrugated_facade("RR_Container_Blue",  "#224262", tile_m=2.4)
    mats["cont_rust"] = epk.make_pbr_corrugated_facade("RR_Container_Rust",  "#763B26", tile_m=2.4)
    mats["cont_grey"] = epk.make_pbr_corrugated_facade("RR_Container_Grey",  "#626870", tile_m=2.4)
    mats["cont_white"]= epk.make_pbr_corrugated_facade("RR_Container_White", "#CFD4DA", tile_m=2.4)

    return mats


# ==============================================================================
# 3. ENTORNO SUBTROPICAL DE FLORIDA (16 KM × 16 KM) + BOSQUE 3D INSTANCIADO
# ==============================================================================
def build_florida_environment(mats):
    col = ensure_collection("00_Environment_Florida")

    def build_axis(lo_dense, hi_dense, step_dense, lo_far, hi_far):
        far_neg = np.geomspace(abs(lo_far - lo_dense), step_dense * 1.5, 22)
        neg = lo_dense - far_neg
        mid = np.arange(lo_dense, hi_dense + 0.1, step_dense)
        far_pos = np.geomspace(step_dense * 1.5, abs(hi_far - hi_dense), 22)
        pos = hi_dense + far_pos
        return np.concatenate([neg, mid, pos])

    xs = build_axis(-420.0, 480.0, 20.0, -8000.0, 8000.0)
    ys = build_axis(-520.0, 560.0, 20.0, -8000.0, 8000.0)
    nx, ny = len(xs), len(ys)
    GX, GY = np.meshgrid(xs, ys, indexing='ij')

    # Relieve suave plano de Merritt Island (Z entre +0.10 y +0.80 m fuera del campus)
    dist_c = np.hypot(GX, GY)
    near_env = np.exp(-((np.maximum(0.0, dist_c - 650.0)) / 900.0) ** 2)
    Z = 0.25 + 0.35 * (
        0.55 * np.sin(GX / 220.0 + 0.5) * np.cos(GY / 240.0 - 0.3)
        + 0.30 * np.sin((GX - GY) / 150.0)
    ) * near_env

    # Deprimir bajo el campus, bajo SR 3, bajo Roberts Rd y bajo los 4 estanques
    for i in range(nx):
        for j in range(ny):
            px, py = float(GX[i, j]), float(GY[i, j])
            if -260.0 <= px <= 240.0 and -410.0 <= py <= 470.0:
                sd = signed_dist_poly_2d(px, py, CAMPUS_POLY)
                if sd <= 0.0:
                    Z[i, j] = -2.80
                elif sd < 24.0:
                    t = sd / 24.0
                    ts = t * t * (3.0 - 2.0 * t)
                    Z[i, j] = (-0.15) * (1.0 - ts) + Z[i, j] * ts
            # Aplanar suavemente bajo las carreteras principales (SR 3 y Roberts Rd)
            if 295.0 <= px <= 375.0:
                Z[i, j] = -0.04
            if abs(py - (-368.0)) < 22.0:
                Z[i, j] = min(Z[i, j], -0.04)
            # Deprimir limpiamente bajo los 2 canales occidentales (fuera de CAMPUS_POLY)
            for _, poly, _, _, z_fl in PONDS:
                sdp = signed_dist_poly_2d(px, py, poly)
                if sdp < 6.0:
                    t = max(0.0, min(1.0, (6.0 - sdp) / 8.0))
                    Z[i, j] = min(Z[i, j], Z[i, j] * (1.0 - t) + (z_fl - 0.45) * t)

    bm = bmesh.new()
    verts = [[bm.verts.new((float(GX[i, j]), float(GY[i, j]), float(Z[i, j]))) for j in range(ny)] for i in range(nx)]
    for i in range(nx - 1):
        for j in range(ny - 1):
            cx = 0.25 * (GX[i, j] + GX[i + 1, j] + GX[i + 1, j + 1] + GX[i, j + 1])
            cy = 0.25 * (GY[i, j] + GY[i + 1, j] + GY[i + 1, j + 1] + GY[i, j + 1])
            if point_in_poly_2d(float(cx), float(cy), CAMPUS_POLY):
                continue
            f = bm.faces.new((verts[i][j], verts[i + 1][j], verts[i + 1][j + 1], verts[i][j + 1]))
            f.smooth = True
    finish_mesh("Florida_Merritt_Island_Terrain", bm, mats["florida_ground"], col, smooth=True)

    # Vegetacion 3D real de Merritt Island via Geometry Nodes (Slash Pine + Live Oak + Sabal Palms + Juncos!)
    fol_lib = epk.build_florida_foliage_library("_LIB_RR_Florida_Vegetation")
    rng = random.Random(2026)
    pine_pts = []
    scrub_pts = []
    palm_pts = []
    grass_pts = []

    def is_valid_tree_spot(px, py):
        if signed_dist_poly_2d(px, py, CAMPUS_POLY) < 7.0:
            return False
        for _, poly, _, _, _ in PONDS:
            if signed_dist_poly_2d(px, py, poly) < 7.5:
                return False
        if 304.0 <= px <= 364.0:
            return False
        if 188.0 <= px <= 210.0 and -520.0 <= py <= 680.0:
            return False
        if abs(py - (-368.0)) < 16.0:
            return False
        return True

    def add_tree_pt(px, py, scale_mul=1.0):
        if rng.random() < 0.46:
            pine_pts.append((px, py, 0.25, rng.uniform(0.80, 1.25) * scale_mul))
        else:
            scrub_pts.append((px, py, 0.25, rng.uniform(0.85, 1.38) * scale_mul))

    # 1) Bosque denso NW (entre canal NW y Gigabay)
    for _ in range(1150):
        px = rng.uniform(-168.0, -24.0)
        py = rng.uniform(-110.0, 445.0)
        if is_valid_tree_spot(px, py):
            add_tree_pt(px, py, scale_mul=0.98)

    # 2) Franja arbolada entre via de servicio Este y SR 3 + horizonte Este
    for _ in range(2800):
        px = rng.uniform(212.0, 1080.0)
        py = rng.uniform(-860.0, 920.0)
        if is_valid_tree_spot(px, py):
            add_tree_pt(px, py, scale_mul=1.18 if px > 420.0 else 1.0)

    # 3) Bosque Sur y Oeste
    for _ in range(2600):
        if rng.random() < 0.5:
            px = rng.uniform(-860.0, 560.0)
            py = rng.uniform(-960.0, -384.0)
        else:
            px = rng.uniform(-860.0, -224.0)
            py = rng.uniform(-620.0, 840.0)
        if is_valid_tree_spot(px, py):
            add_tree_pt(px, py, scale_mul=1.15)

    # 4) Bosque Norte mas alla de la explanada norte
    for _ in range(1350):
        px = rng.uniform(-520.0, 720.0)
        py = rng.uniform(438.0, 1020.0)
        if is_valid_tree_spot(px, py):
            add_tree_pt(px, py, scale_mul=1.20)

    # 5) Palmeras Sabal ornamentales en isletas del parking HangarX y borde sur (despejando corredor Gigabay X=124..158)
    for (tx, ty) in [
        (80.0, -14.0), (104.0, -14.0), (118.0, -14.0), (166.0, -14.0), (184.0, -14.0),
        (190.0, -55.0), (190.0, -90.0), (186.0, -330.0), (186.0, -352.0),
        (76.0, -342.0), (76.0, -356.0), (-20.0, -354.0), (-45.0, -354.0),
    ]:
        palm_pts.append((tx, ty, 0.05, rng.uniform(0.82, 1.08)))

    # 6) Juncos y matorral bajo bordeando los 4 estanques/canales (rompe el borde poligonal plano!)
    for _, poly, _, _, _ in PONDS:
        n_p = len(poly)
        for idx_p in range(n_p):
            p0 = Vector(poly[idx_p])
            p1 = Vector(poly[(idx_p + 1) % n_p])
            seg_len = (p1 - p0).length
            n_st = max(4, int(seg_len / 3.8))
            for k in range(n_st):
                t = (k + rng.uniform(0.1, 0.9)) / n_st
                pt = p0.lerp(p1, t)
                grass_pts.append((pt.x + rng.uniform(-1.2, 1.2), pt.y + rng.uniform(-1.2, 1.2), 0.04, rng.uniform(0.85, 1.55)))

    epk.scatter_vegetation_geonodes("Florida_Forest_SlashPines_GN", pine_pts,  fol_lib["pines"], col, seed=201)
    epk.scatter_vegetation_geonodes("Florida_Forest_LiveOak_GN",    scrub_pts, fol_lib["scrub"], col, seed=202)
    epk.scatter_vegetation_geonodes("Florida_Campus_SabalPalms_GN", palm_pts,  fol_lib["palms"], col, seed=203)
    epk.scatter_vegetation_geonodes("Florida_Pond_Reeds_GN",        grass_pts, fol_lib["grass"], col, seed=204)


# ==============================================================================
# 4. TERRENO INTERIOR, ESTANQUES EXCAVADOS, CARRETERAS, LOSAS Y APARCAMIENTOS
# ==============================================================================
def build_terrain_roads_and_ponds(mats):
    col = ensure_collection("01_Terrain_Roads_Ponds")

    # 4.1 Malla del campus nivelado (resolución 4.0 m) con depresión limpia bajo estanques centrales
    xs = np.arange(-180.0, 206.0, 4.0)
    ys = np.arange(-376.0, 436.0, 4.0)
    nx, ny = len(xs), len(ys)

    bm = bmesh.new()
    verts = [[None] * ny for _ in range(nx)]
    for i, x in enumerate(xs):
        fx = float(x)
        for j, y in enumerate(ys):
            fy = float(y)
            sd = signed_dist_poly_2d(fx, fy, CAMPUS_POLY)
            z = 0.0 if sd <= 0.0 else max(-1.2, -0.10 * sd)
            for _, poly, _, _, z_fl in PONDS:
                sdp = signed_dist_poly_2d(fx, fy, poly)
                if sdp < 4.5:
                    t = max(0.0, min(1.0, (4.5 - sdp) / 6.5))
                    z = min(z, z * (1.0 - t) + (z_fl - 0.35) * t)
            verts[i][j] = bm.verts.new((fx, fy, z))

    for i in range(nx - 1):
        for j in range(ny - 1):
            cx = 0.5 * (xs[i] + xs[i + 1])
            cy = 0.5 * (ys[j] + ys[j + 1])
            if signed_dist_poly_2d(float(cx), float(cy), CAMPUS_POLY) > 2.2:
                continue
            f = bm.faces.new((verts[i][j], verts[i + 1][j], verts[i + 1][j + 1], verts[i][j + 1]))
            f.smooth = True
    finish_mesh("RR_Campus_Limestone_Ground", bm, mats["limestone_sand"], col, smooth=True)

    # 4.2 Cuatro Estanques de Retención Excavados con Taludes y Agua PBR
    for name, poly, wkey, z_water, z_floor in PONDS:
        cx = sum(p[0] for p in poly) / len(poly)
        cy = sum(p[1] for p in poly) / len(poly)
        n = len(poly)

        outer_pts, rim_pts, inner_pts = [], [], []
        for idx in range(n):
            px, py = poly[idx]
            p_prev = Vector(poly[(idx - 1) % n])
            p_next = Vector(poly[(idx + 1) % n])
            e1 = Vector((px, py)) - p_prev
            e2 = p_next - Vector((px, py))
            if e1.length > 1e-4: e1.normalize()
            if e2.length > 1e-4: e2.normalize()
            n1 = Vector((e1.y, -e1.x))
            n2 = Vector((e2.y, -e2.x))
            nout = n1 + n2
            if nout.length < 1e-4:
                nout = Vector((px - cx, py - cy)).normalized()
            else:
                nout.normalize()
            # Asegurar que nout apunta hacia fuera del estanque
            if nout.dot(Vector((px - cx, py - cy))) < 0:
                nout = -nout
            outer_pts.append((px + nout.x * 4.0, py + nout.y * 4.0))
            rim_pts.append((px, py))
            inner_pts.append((px - nout.x * 4.2, py - nout.y * 4.2))

        bm_b = bmesh.new()
        v_out = [bm_b.verts.new((p[0], p[1], 0.03)) for p in outer_pts]
        v_rim = [bm_b.verts.new((p[0], p[1], 0.01)) for p in rim_pts]
        v_inn = [bm_b.verts.new((p[0], p[1], z_floor)) for p in inner_pts]
        for k in range(n):
            k2 = (k + 1) % n
            f1 = bm_b.faces.new((v_out[k], v_out[k2], v_rim[k2], v_rim[k]))
            f1.material_index = 0  # borde verde
            f2 = bm_b.faces.new((v_rim[k], v_rim[k2], v_inn[k2], v_inn[k]))
            f2.material_index = 1  # talud tierra
        f_bot = bm_b.faces.new(v_inn)
        f_bot.material_index = 1
        finish_mesh(name + "_Basin", bm_b, [mats["grass_verge"], mats["pond_bank_earth"]], col, smooth=False)

        # Lámina de agua subdividida ligeramente
        bm_w = bmesh.new()
        w_pts = []
        for idx in range(n):
            rx, ry = rim_pts[idx]
            ix, iy = inner_pts[idx]
            t = abs(z_water) / max(0.2, abs(z_floor))
            wx = rx + (ix - rx) * (t * 0.68)
            wy = ry + (iy - ry) * (t * 0.68)
            w_pts.append(bm_w.verts.new((wx, wy, z_water)))
        bm_w.faces.new(w_pts)
        finish_mesh(name + "_Water", bm_w, mats[wkey], col, smooth=False)

    # 4.3 Losas de Hormigón de Operaciones (Z = +0.04 m)
    bm_slabs = bmesh.new()
    # Losa principal Gigabay + turnaround frontal Sur
    add_box(bm_slabs, 112.5,  90.0, 0.02, 152.0, 158.0, 0.08, mat_idx=0)
    # Losa HangarX + patio técnico Oeste y Sur
    add_box(bm_slabs, 134.0, -234.0, 0.02, 118.0, 224.0, 0.08, mat_idx=0)
    # Losa Gran Nave Negra-Blanca + delantal Oeste/Sur
    add_box(bm_slabs, -114.0, -250.0, 0.02,  92.0, 206.0, 0.08, mat_idx=0)
    # Losa naves blancas centrales y ampliación estructural
    add_box(bm_slabs,   -2.0, -244.0, 0.02,  42.0, 178.0, 0.08, mat_idx=0)
    # Paso/calzada entre los 2 estanques centrales
    add_box(bm_slabs,   45.0, -131.0, 0.02,  48.0,  16.0, 0.08, mat_idx=0)
    finish_mesh("RR_Concrete_Operational_Aprons", bm_slabs, mats["concrete_apron"], col, smooth=False)

    # 4.4 Red Viaria Completa (Asfalto en Z = +0.08 m + señalización vial en Z = +0.105 m)
    bm_roads = bmesh.new()
    bm_lines = bmesh.new()

    def add_dashed_centerline(pts, z=0.105, dash=5.0, gap=6.0, w=0.22, mat_idx=1):
        for i in range(len(pts) - 1):
            p0 = Vector((pts[i][0], pts[i][1], 0.0))
            p1 = Vector((pts[i + 1][0], pts[i + 1][1], 0.0))
            dv = p1 - p0
            L = dv.length
            if L < 1.0:
                continue
            d = dv / L
            ang = math.atan2(d.y, d.x)
            s = 2.0
            while s + dash < L - 2.0:
                mid = p0 + d * (s + dash * 0.5)
                add_box(bm_lines, mid.x, mid.y, z, dash, w, 0.02, rot_z=ang, mat_idx=mat_idx)
                s += dash + gap

    # A) Kennedy Parkway North (SR 3) — 4 carriles con mediana verde (X = +320 y +348)
    sr3_w = [(320.0, -1800.0), (320.0, 1800.0)]
    sr3_e = [(348.0, -1800.0), (348.0, 1800.0)]
    add_road_strip(bm_roads, sr3_w, width=10.5, z=0.08)
    add_road_strip(bm_roads, sr3_e, width=10.5, z=0.08)
    add_dashed_centerline([(320.0, -850.0), (320.0, 850.0)], dash=6.0, gap=9.0, w=0.22, mat_idx=0)
    add_dashed_centerline([(348.0, -850.0), (348.0, 850.0)], dash=6.0, gap=9.0, w=0.22, mat_idx=0)
    # Arcenes claros y mediana verde SR 3
    add_box(bm_roads, 334.0, 0.0, 0.03, 17.5, 3600.0, 0.06, mat_idx=1)

    # B) Vía de servicio Este (paralela a SR 3 junto a HangarX y Gigabay)
    east_rd = [(198.0, -520.0), (198.0, 680.0)]
    add_road_strip(bm_roads, east_rd, width=11.0, z=0.085)
    add_dashed_centerline([(198.0, -450.0), (198.0, 560.0)], mat_idx=1)

    # C) Roberts Road (eje Sur principal E-O conectando a SR 3)
    roberts_rd = [(-780.0, -368.0), (198.0, -368.0), (348.0, -368.0)]
    add_road_strip(bm_roads, roberts_rd, width=12.0, z=0.09)
    add_dashed_centerline([(-520.0, -368.0), (312.0, -368.0)], mat_idx=1)

    # D) Vial interno E-O (separa Gigabay del sector Sur) + curva SW hacia la nave negra-blanca
    spine_rd = [
        ( 198.0,    0.0),
        ( -92.0,    0.0),
        (-116.0,  -24.0),
        (-146.0,  -72.0),
        (-166.0, -120.0),
        (-166.0, -368.0),
    ]
    add_road_strip(bm_roads, spine_rd, width=11.5, z=0.092)
    add_dashed_centerline(spine_rd, mat_idx=1)

    # E) Ramales internos a parkings y al patio central
    add_road_strip(bm_roads, [(130.0, -18.0), (130.0, 0.0)], width=10.0, z=0.088)
    add_road_strip(bm_roads, [(198.0, 360.0), (180.0, 360.0)], width=10.0, z=0.088)
    add_road_strip(bm_roads, [(-42.0, -368.0), (-42.0, -315.0)], width=9.0, z=0.088)
    add_road_strip(bm_roads, [(198.0, -116.0), (176.0, -116.0)], width=9.0, z=0.088)
    # Pista perimetral interna en la explanada Norte (conectando parking NE con el área de la Gigabay)
    add_road_strip(bm_roads, [(188.0, 168.0), (188.0, 310.0)], width=8.5, z=0.085)
    add_road_strip(bm_roads, [(88.0, 312.0), (16.0, 312.0), (16.0, 166.0)], width=8.0, z=0.075)

    finish_mesh("RR_Asphalt_Road_Network", bm_roads, [mats["asphalt_road"], mats["grass_verge"]], col, smooth=False)

    # 4.5 Tres Grandes Aparcamientos Asfaltados + Bandas Secundarias + Plazas Pintadas
    bm_park = bmesh.new()
    parking_specs = [
        # (cx, cy, sx, sy, n_rows_x, n_rows_y, horizontal_aisles)
        (130.0,  -65.0, 94.0, 90.0, 6, 18, True),   # Parking Norte HangarX
        (-42.0, -282.0, 56.0, 76.0, 4, 14, True),   # Parking Central (Este nave negra-blanca)
        (136.0,  360.0, 94.0, 98.0, 6, 20, True),   # Parking Norte-Este (junto a explanada norte)
        (165.0, -339.0, 50.0, 24.0, 2, 10, True),   # Parking SE HangarX
        (-114.0, -350.0, 68.0, 14.0, 1, 14, True),  # Banda aparcamiento Sur nave negra-blanca
    ]

    for cx, cy, sx, sy, n_blocks, n_stalls, _ in parking_specs:
        add_box(bm_park, cx, cy, 0.045, sx, sy, 0.07, mat_idx=0)
        # Pintar líneas de pasillos y plazas en blanco (Z = 0.095)
        y_start = cy - sy * 0.44
        y_step = (sy * 0.88) / max(1, n_blocks)
        for bi in range(n_blocks):
            by = y_start + (bi + 0.5) * y_step
            # Línea longitudinal central del doble peine
            add_box(bm_lines, cx, by, 0.095, sx * 0.86, 0.16, 0.015, mat_idx=0)
            # Rayas transversales de plazas
            x_start = cx - sx * 0.42
            x_step = (sx * 0.84) / max(1, n_stalls)
            for si in range(n_stalls + 1):
                lx = x_start + si * x_step
                add_box(bm_lines, lx, by, 0.095, 0.14, min(9.5, y_step * 0.62), 0.015, mat_idx=0)

    finish_mesh("RR_Asphalt_Parking_Lots", bm_park, mats["asphalt_parking"], col, smooth=False)
    finish_mesh("RR_Road_And_Parking_Markings", bm_lines, [mats["road_stripe_white"], mats["road_stripe_yellow"]], col, smooth=False)


# ==============================================================================
# 5. INTEGRACIÓN EXACTA (APPEND) DE LA GIGABAY YA MODELADA (gigabay.blend)
# ==============================================================================
def append_existing_gigabay():
    col_gb = ensure_collection("02_Gigabay_Florida")

    # Solo las 6 colecciones arquitectónicas puras de la Gigabay (sin vehículos de Starbase ni luces/cámaras viejas)
    arch_cols = [
        "01_Exterior_Envelope",
        "02_Interior_Shell_And_Glazing",
        "03_Primary_Steel_Structure",
        "04_Work_Cells_24x",
        "05_Overhead_Cranes_400t",
        "06_Cores_Stairs_And_Lighting",
    ]
    before_objs = set(bpy.data.objects)
    before_cols = set(bpy.data.collections)

    with bpy.data.libraries.load(GIGABAY_BLEND_PATH, link=False) as (df, dt):
        dt.collections = [c for c in arch_cols if c in df.collections]

    appended_cols = [c for c in dt.collections if c is not None]
    for c in appended_cols:
        if c.name not in col_gb.children:
            col_gb.children.link(c)

    # Recopilar todos los objetos que legítimamente pertenecen al árbol de esas 6 colecciones
    allowed_objs = set()
    def collect_tree_objs(c):
        for o in c.objects:
            allowed_objs.add(o)
        for sc in c.children:
            collect_tree_objs(sc)
    for c in appended_cols:
        collect_tree_objs(c)

    # Encontrar gigabay_Root (puede haberse importado como padre implícito de los objetos de las colecciones)
    gb_root = bpy.data.objects.get("gigabay_Root")
    if gb_root is None:
        gb_root = bpy.data.objects.new("gigabay_Root", None)
        gb_root.empty_display_type = 'PLAIN_AXES'
        gb_root.empty_display_size = 6.0
    if gb_root.name not in col_gb.objects:
        col_gb.objects.link(gb_root)
    allowed_objs.add(gb_root)

    # Eliminar cualquier objeto arrastrado por dependencias que NO forme parte de la arquitectura pura
    # (ej. vehículos Booster/Ship, SPMT cradles, adaptador de izado, luces/cámaras de Starbase)
    forbidden_prefixes = (
        "SHIP_", "Ship_", "BARE_", "Booster_", "SPMT_", "Crane_Spreader_",
        "Crane_Booster_", "AFT_", "Cradle_", "Cam_", "Light_", "Key_Sun_",
        "Raptor_", "HSR_",
    )
    new_objs = set(bpy.data.objects) - before_objs
    removed_count = 0
    for o in list(new_objs):
        if (o not in allowed_objs) or o.name.startswith(forbidden_prefixes):
            bpy.data.objects.remove(o, do_unlink=True)
            removed_count += 1

    # Eliminar subcolecciones ajenas que pudieran haberse arrastrado
    allowed_col_set = set()
    def collect_cols(c):
        allowed_col_set.add(c)
        for sc in c.children:
            collect_cols(sc)
    collect_cols(col_gb)
    for c in list(set(bpy.data.collections) - before_cols):
        if c not in allowed_col_set:
            bpy.data.collections.remove(c)

    # Desvincular de la colección raíz de la escena si alguna subcolección quedó duplicada
    for c in list(bpy.context.scene.collection.children):
        if c.name in arch_cols:
            bpy.context.scene.collection.children.unlink(c)
    if gb_root.name in bpy.context.scene.collection.objects:
        bpy.context.scene.collection.objects.unlink(gb_root)

    # Posicionar Gigabay en su ubicación real de Roberts Road
    gb_root.location = GIGABAY_POS
    gb_root.rotation_euler = (0.0, 0.0, GIGABAY_ROT_Z)

    # Ajustar los 2 megaportones frontales (-Y, mirando al Sur) en posición operativa limpia
    door_w = bpy.data.objects.get("Gigabay_Door_W")
    door_e = bpy.data.objects.get("Gigabay_Door_E")
    if door_w:
        door_w.location.z = 18.0  # parcialmente abierto mostrando profundidad interior
    if door_e:
        door_e.location.z = 0.0   # cerrado

    # Reubicar el puente grúa Este si estaba desplazado por el rigging de Starbase
    bridge_e = bpy.data.objects.get("Crane_Bridge_400t_E")
    if bridge_e:
        bridge_e.location.y = 12.0

    print(f"[GIGABAY APPEND] Linked {len(appended_cols)} arch collections | Pruned {removed_count} non-Florida objects | Root={tuple(gb_root.location)}")
    return gb_root


# ==============================================================================
# 6. COMPLEJO HANGARX ORIGINAL (BLANCO, 3 CUERPOS + PATIO TÉCNICO)
# ==============================================================================
def build_hangarx_complex(mats):
    col = ensure_collection("03_HangarX_Complex")
    root = bpy.data.objects.new("HangarX_Complex_Root", None)
    col.objects.link(root)

    bm = bmesh.new()
    # Materiales: [0: hx_wall_white, 1: hx_roof_grey, 2: hx_trim_dark, 3: hx_door_grey, 4: bh_hvac_silver, 5: bh_glass_dark]

    def add_industrial_building(cx, cy, sx, sy, h, ridge_h=1.4, roof_axis='Y'):
        # Cuerpo principal de muros blancos
        add_box(bm, cx, cy, h * 0.5, sx, sy, h, mat_idx=0)
        # Peto superior oscuro
        add_box(bm, cx, cy, h + 0.30, sx + 0.35, sy + 0.35, 0.60, mat_idx=2)
        # Cubierta metálica ligeramente inclinada a dos aguas
        if roof_axis == 'Y':
            # Caballete a lo largo de Y
            x0, x1 = cx - sx * 0.5, cx + sx * 0.5
            y0, y1 = cy - sy * 0.5, cy + sy * 0.5
            z_eave = h + 0.10
            z_top = h + 0.10 + ridge_h
            v00 = bm.verts.new((x0, y0, z_eave))
            v10 = bm.verts.new((cx, y0, z_top))
            v20 = bm.verts.new((x1, y0, z_eave))
            v01 = bm.verts.new((x0, y1, z_eave))
            v11 = bm.verts.new((cx, y1, z_top))
            v21 = bm.verts.new((x1, y1, z_eave))
            for verts_f in ((v00, v10, v11, v01), (v10, v20, v21, v11), (v00, v20, v10), (v21, v01, v11)):
                f = bm.faces.new(verts_f)
                f.material_index = 1
        else:
            x0, x1 = cx - sx * 0.5, cx + sx * 0.5
            y0, y1 = cy - sy * 0.5, cy + sy * 0.5
            z_eave = h + 0.10
            z_top = h + 0.10 + ridge_h
            v00 = bm.verts.new((x0, y0, z_eave))
            v01 = bm.verts.new((x0, cy, z_top))
            v02 = bm.verts.new((x0, y1, z_eave))
            v10 = bm.verts.new((x1, y0, z_eave))
            v11 = bm.verts.new((x1, cy, z_top))
            v12 = bm.verts.new((x1, y1, z_eave))
            for verts_f in ((v00, v10, v11, v01), (v01, v11, v12, v02), (v00, v01, v02), (v12, v11, v10)):
                f = bm.faces.new(verts_f)
                f.material_index = 1

        # Nervaduras estructurales de fachada cada ~12 m
        n_ribs_y = max(2, int(sy / 12.0))
        for k in range(n_ribs_y + 1):
            ry = (cy - sy * 0.48) + k * (sy * 0.96 / n_ribs_y)
            add_box(bm, cx - sx * 0.5 - 0.10, ry, h * 0.5, 0.22, 0.32, h, mat_idx=2)
            add_box(bm, cx + sx * 0.5 + 0.10, ry, h * 0.5, 0.22, 0.32, h, mat_idx=2)

    # 1) Espina principal Este de HangarX (50 × 190 × 15.5 m)
    add_industrial_building(157.0, -220.0, 50.0, 190.0, 15.5, ridge_h=1.8, roof_axis='Y')
    # Respiraderos/unidades HVAC en cubierta principal
    for ry in range(-300, -135, 22):
        add_box(bm, 146.0, float(ry), 16.9, 3.4, 2.4, 1.3, mat_idx=4)
        add_box(bm, 168.0, float(ry), 16.9, 3.4, 2.4, 1.3, mat_idx=4)
    # Portones grandes en fachadas Sur y Norte de HangarX
    add_box(bm, 157.0, -315.2, 5.5, 22.0, 0.4, 11.0, mat_idx=3)
    add_box(bm, 157.0, -124.8, 5.0, 18.0, 0.4, 10.0, mat_idx=3)
    # Ventanas de oficinas en fachada Este/Norte
    add_box(bm, 182.2, -148.0, 8.2, 0.25, 36.0, 2.4, mat_idx=5)
    add_box(bm, 182.2, -148.0, 4.0, 0.25, 36.0, 2.4, mat_idx=5)

    # 2) Ala Noroeste Blanca (proyectada hacia el paso de estanques: 52 × 52 × 12.2 m)
    add_industrial_building(108.0, -154.0, 52.0, 52.0, 12.2, ridge_h=1.2, roof_axis='X')
    add_box(bm, 81.8, -154.0, 4.5, 0.4, 14.0, 9.0, mat_idx=3)
    add_box(bm, 108.0, -127.8, 4.5, 12.0, 0.4, 9.0, mat_idx=3)

    # 3) Ala Suroeste Blanca (42 × 80 × 13.0 m)
    add_industrial_building(113.0, -252.0, 42.0, 80.0, 13.0, ridge_h=1.2, roof_axis='Y')
    for dy in (-276.0, -254.0, -232.0):
        add_box(bm, 91.8, dy, 4.2, 0.4, 8.5, 8.4, mat_idx=3)
    # Pequeño anexo frontal SW de HangarX
    add_industrial_building(104.0, -304.0, 24.0, 22.0, 9.2, ridge_h=0.6, roof_axis='X')

    # 4) Patio técnico entre alas NW y SW (chillers, generadores, tanques auxiliares)
    for k in range(4):
        add_box(bm, 98.0 + k * 8.0, -196.0, 2.2, 5.2, 9.5, 4.4, mat_idx=4)
    add_cylinder_between(bm, (86.0, -198.0, 0.1), (86.0, -198.0, 7.5), 2.2, 2.2, segs=16, mat_idx=0)
    add_cylinder_between(bm, (86.0, -191.0, 0.1), (86.0, -191.0, 7.5), 2.2, 2.2, segs=16, mat_idx=0)

    # 5) Garita / caseta de seguridad en acceso Norte del parking HangarX
    add_box(bm, 112.0, -14.0, 2.2, 9.0, 5.5, 4.4, mat_idx=0)
    add_box(bm, 112.0, -14.0, 4.5, 11.0, 7.5, 0.35, mat_idx=2)

    finish_mesh(
        "HangarX_Main_Buildings", bm,
        [mats["hx_wall_white"], mats["hx_roof_grey"], mats["hx_trim_dark"],
         mats["hx_door_grey"], mats["bh_hvac_silver"], mats["bh_glass_dark"]],
        col, parent=root, smooth=False
    )


# ==============================================================================
# 7. GRAN NAVE NEGRA Y BLANCA DE FABRICACIÓN + CUBO DE OFICINAS SW
# ==============================================================================
def build_south_manufacturing_hangar(mats):
    col = ensure_collection("04_South_Manufacturing_Hangar")
    root = bpy.data.objects.new("South_Manufacturing_Hangar_Root", None)
    col.objects.link(root)

    bm = bmesh.new()
    # Materiales: [0: bh_wall_black, 1: bh_wall_white, 2: bh_roof_tpo, 3: hx_door_grey, 4: bh_hvac_silver, 5: bh_glass_dark, 6: hx_trim_dark]

    # 7.1 Cuerpo principal Norte-Centro (72 m E-O × 138 m N-S × 17.5 m alto) — Muros NEGRO MATE + Techo BLANCO TPO
    cx, cy = -114.0, -229.0
    sx, sy, h1 = 72.0, 138.0, 17.5
    add_box(bm, cx, cy, h1 * 0.5, sx, sy, h1, mat_idx=0)
    # Membrana blanca TPO de cubierta ligeramente remetida dentro del peto negro
    add_box(bm, cx, cy, h1 + 0.12, sx - 1.2, sy - 1.2, 0.24, mat_idx=2)
    # Peto perimetral negro
    add_box(bm, cx, cy + sy * 0.5 - 0.3, h1 + 0.55, sx, 0.6, 1.1, mat_idx=0)
    add_box(bm, cx - sx * 0.5 + 0.3, cy, h1 + 0.55, 0.6, sy, 1.1, mat_idx=0)
    add_box(bm, cx + sx * 0.5 - 0.3, cy, h1 + 0.55, 0.6, sy, 1.1, mat_idx=0)

    # 7.2 Bloque Sur Elevado (High-Bay: 72 m E-O × 37 m N-S × 23.5 m alto) — Zócalo negro + Muros superiores BLANCOS!
    cy2, sy2, h2 = -316.5, 37.0, 23.5
    h_skirt = 6.2
    # Zócalo inferior negro mate (rodeando el arranque y las esquinas como en Gh7ih3IWMAETlRp.webp)
    add_box(bm, cx, cy2, h_skirt * 0.5, sx, sy2, h_skirt, mat_idx=0)
    # Cuerpo superior blanco brillante (fachadas Sur, Este y Oeste elevadas)
    add_box(bm, cx, cy2, h_skirt + (h2 - h_skirt) * 0.5, sx, sy2, h2 - h_skirt, mat_idx=1)
    # Fachada Oeste del bloque Sur en negro mate (fiel a la transición lateral visible en Gh7ih3IWMAETlRp.webp!)
    add_box(bm, cx - sx * 0.5 - 0.08, cy2, h2 * 0.5, 0.25, sy2, h2, mat_idx=0)
    # Cubierta blanca TPO del bloque elevado + peto
    add_box(bm, cx, cy2, h2 + 0.12, sx - 1.2, sy2 - 1.2, 0.24, mat_idx=2)
    add_box(bm, cx, cy2 - sy2 * 0.5 + 0.3, h2 + 0.50, sx, 0.6, 1.0, mat_idx=1)
    add_box(bm, cx, cy2 + sy2 * 0.5 - 0.3, h2 + 0.50, sx, 0.6, 1.0, mat_idx=1)
    add_box(bm, cx + sx * 0.5 - 0.3, cy2, h2 + 0.50, 0.6, sy2, 1.0, mat_idx=1)
    add_box(bm, cx - sx * 0.5 + 0.3, cy2, h2 + 0.50, 0.6, sy2, 1.0, mat_idx=0)

    # 7.3 Rejilla característica de unidades HVAC detalladas con ventiladores en cubierta blanca
    for ix in range(4):
        ux = (cx - 25.0) + ix * 16.5
        for iy in range(8):
            uy = -290.0 + iy * 17.5
            epk.add_detailed_hvac_unit(bm, ux, uy, h1 + 0.24, sx=3.6, sy=2.4, sz=1.15, mat_body=4, mat_dark=6)
        for iy2 in range(2):
            uy2 = -326.0 + iy2 * 18.0
            epk.add_detailed_hvac_unit(bm, ux, uy2, h2 + 0.24, sx=3.6, sy=2.4, sz=1.15, mat_body=4, mat_dark=6)

    # 7.4 Portones enrollables y puertas técnicas en fachada Oeste (X = -150) y Norte (Y = -160)
    for dy in (-272.0, -242.0, -206.0, -178.0):
        add_box(bm, cx - sx * 0.5 - 0.15, dy, 5.2, 0.35, 11.5, 10.4, mat_idx=3)
    # Portón gigante doble en fachada Norte
    add_box(bm, cx - 14.0, -159.8, 6.0, 14.0, 0.35, 12.0, mat_idx=3)
    add_box(bm, cx + 14.0, -159.8, 6.0, 14.0, 0.35, 12.0, mat_idx=3)
    # Portones en fachada Este hacia el aparcamiento central
    for dy in (-276.0, -220.0, -184.0):
        add_box(bm, cx + sx * 0.5 + 0.15, dy, 4.5, 0.35, 9.0, 9.0, mat_idx=3)

    # 7.5 Cubo Anexo de Oficinas y Control acristalado de 2 plantas (Esquina Suroeste, muy visible en ambas fotos!)
    ox, oy = -154.5, -317.0
    osx, osy, oh = 12.5, 25.0, 9.6
    # Estructura base negra + forjados
    add_box(bm, ox, oy, oh * 0.5, osx, osy, oh, mat_idx=0)
    # Grandes muros cortina de vidrio oscuro en plantas 1 y 2 (caras Oeste, Sur y Norte)
    for zl in (2.6, 7.0):
        add_box(bm, ox - osx * 0.5 - 0.08, oy, zl, 0.22, osy - 2.2, 3.1, mat_idx=5)
        add_box(bm, ox, oy - osy * 0.5 - 0.08, zl, osx - 2.0, 0.22, 3.1, mat_idx=5)
        add_box(bm, ox, oy + osy * 0.5 + 0.08, zl, osx - 2.0, 0.22, 3.1, mat_idx=5)
    # Cubierta clara del anexo con unidades de A/C
    add_box(bm, ox, oy, oh + 0.15, osx - 0.8, osy - 0.8, 0.30, mat_idx=2)
    add_box(bm, ox, oy - 5.0, oh + 0.80, 3.2, 2.2, 1.1, mat_idx=4)
    add_box(bm, ox, oy + 5.0, oh + 0.80, 3.2, 2.2, 1.1, mat_idx=4)

    finish_mesh(
        "South_Manufacturing_Hangar_BlackWhite", bm,
        [mats["bh_wall_black"], mats["bh_wall_white"], mats["bh_roof_tpo"],
         mats["hx_door_grey"], mats["bh_hvac_silver"], mats["bh_glass_dark"], mats["hx_trim_dark"]],
        col, parent=root, smooth=False
    )


# ==============================================================================
# 8. FRANJA CENTRAL: DEPÓSITO BLANCO, 2 NAVES BLANCAS, ESTRUCTURA OBRA Y TALLERES
# ==============================================================================
def build_central_tents_and_expansion(mats):
    col = ensure_collection("05_Central_Tents_And_Expansion")
    root = bpy.data.objects.new("Central_Strip_Root", None)
    col.objects.link(root)

    # 8.1 Depósito cilíndrico vertical blanco (Ø 14 m × 15.5 m) en (-12, -24) — visible en AMBAS fotos!
    bm_t = bmesh.new()
    tx, ty = -12.0, -24.0
    add_cylinder_between(bm_t, (tx, ty, 0.0), (tx, ty, 0.45), 8.2, 8.2, segs=28, mat_idx=2)
    add_cylinder_between(bm_t, (tx, ty, 0.45), (tx, ty, 14.5), 7.0, 7.0, segs=28, mat_idx=0)
    # Cúpula ligeramente abombada + barandilla superior + tubería vertical
    add_cylinder_between(bm_t, (tx, ty, 14.5), (tx, ty, 15.8), 7.0, 1.8, segs=28, mat_idx=0)
    add_cylinder_between(bm_t, (tx + 7.2, ty, 0.4), (tx + 7.2, ty, 14.8), 0.22, 0.22, segs=8, mat_idx=1)
    add_box(bm_t, tx + 9.5, ty - 2.0, 1.4, 3.8, 5.5, 2.8, mat_idx=1)  # skid de bombeo
    finish_mesh("Central_White_Vertical_Tank", bm_t, [mats["tank_white"], mats["pipe_silver"], mats["concrete_apron"]], col, parent=root, smooth=True)

    # 8.2 Dos Naves/Carpas Blancas Rectangulares (sector Sur-Central, fiel a images (24).jpg)
    bm_h = bmesh.new()
    for idx, cy in enumerate((-308.0, -266.0)):
        cx, sx, sy, h = -2.0, 32.0, 30.0, 13.5
        add_box(bm_h, cx, cy, h * 0.5, sx, sy, h, mat_idx=0)
        # Techo ligeramente abombado/a dos aguas blanco brillante
        x0, x1 = cx - sx * 0.5, cx + sx * 0.5
        y0, y1 = cy - sy * 0.5, cy + sy * 0.5
        v00 = bm_h.verts.new((x0, y0, h)); v10 = bm_h.verts.new((cx, y0, h + 2.2)); v20 = bm_h.verts.new((x1, y0, h))
        v01 = bm_h.verts.new((x0, y1, h)); v11 = bm_h.verts.new((cx, y1, h + 2.2)); v21 = bm_h.verts.new((x1, y1, h))
        for vf in ((v00, v10, v11, v01), (v10, v20, v21, v11), (v00, v20, v10), (v21, v01, v11)):
            f = bm_h.faces.new(vf)
            f.material_index = 0
        # Portón industrial oscuro en fachada Oeste
        add_box(bm_h, x0 - 0.12, cy, 4.5, 0.3, 12.0, 9.0, mat_idx=1)
        # Costillas estructurales exteriores
        for k in range(5):
            ry = y0 + 2.0 + k * ((sy - 4.0) / 4.0)
            add_box(bm_h, x0 - 0.12, ry, h * 0.5, 0.25, 0.25, h, mat_idx=2)
            add_box(bm_h, x1 + 0.12, ry, h * 0.5, 0.25, 0.25, h, mat_idx=2)

    # 8.3 Pequeño taller metálico al Norte de la nave negra-blanca (visible en images (24).jpg)
    add_box(bm_h, -114.0, -126.0, 4.5, 34.0, 28.0, 9.0, mat_idx=3)
    add_box(bm_h, -114.0, -126.0, 9.2, 34.6, 28.6, 0.4, mat_idx=2)
    add_box(bm_h, -131.1, -126.0, 3.2, 0.3, 10.0, 6.4, mat_idx=1)

    # 8.4 Dos pequeñas carpas arqueadas blancas de trabajo en la campa central
    for cy_t in (-112.0, -90.0):
        cx_t, sx_t, sy_t = -56.0, 18.0, 11.0
        n_arc = 10
        rings = []
        for x_side in (cx_t - sx_t * 0.5, cx_t + sx_t * 0.5):
            ring = []
            for k in range(n_arc + 1):
                ang = math.pi * k / n_arc
                py = cy_t - (sy_t * 0.5) * math.cos(ang)
                pz = 1.6 + (sy_t * 0.42) * math.sin(ang)
                ring.append(bm_h.verts.new((x_side, py, pz)))
            rings.append(ring)
        for k in range(n_arc):
            f = bm_h.faces.new((rings[0][k], rings[1][k], rings[1][k + 1], rings[0][k + 1]))
            f.material_index = 0
        # Muros bajos laterales
        add_box(bm_h, cx_t, cy_t - sy_t * 0.5, 0.8, sx_t, 0.3, 1.6, mat_idx=0)
        add_box(bm_h, cx_t, cy_t + sy_t * 0.5, 0.8, sx_t, 0.3, 1.6, mat_idx=0)

    finish_mesh(
        "Central_White_Hangars_And_Sheds", bm_h,
        [mats["tent_white_fabric"], mats["hx_door_grey"], mats["hx_trim_dark"], mats["hx_roof_grey"]],
        col, parent=root, smooth=False
    )

    # 8.5 Estructura Metálica Abierta en Construcción (junto al estanque sur, X in [-18, +14], Y in [-242, -166])
    bm_sf = bmesh.new()
    x_cols = [-17.5, -6.5, 4.5, 13.5]
    y_cols = [-240.0 + k * 12.0 for k in range(7)]  # -240 .. -168 (72 m)
    h_sf = 15.2

    # Columnas verticales de acero + placas base
    for gx in x_cols:
        for gy in y_cols:
            add_box(bm_sf, gx, gy, h_sf * 0.5, 0.55, 0.55, h_sf, mat_idx=0)
            add_box(bm_sf, gx, gy, 0.25, 1.4, 1.4, 0.50, mat_idx=2)

    # Cerchas de cubierta transversales (E-O) en cada pórtico
    for gy in y_cols:
        add_box(bm_sf, -2.0, gy, h_sf - 0.3, 31.5, 0.40, 0.45, mat_idx=0)
        add_box(bm_sf, -2.0, gy, h_sf - 2.1, 31.5, 0.35, 0.40, mat_idx=0)
        # Diagonales de celosía de cubierta
        for k in range(6):
            xa = -17.5 + k * 5.16
            xb = xa + 5.16
            if k % 2 == 0:
                add_cylinder_between(bm_sf, (xa, gy, h_sf - 2.1), (xb, gy, h_sf - 0.3), 0.14, segs=6, mat_idx=0)
            else:
                add_cylinder_between(bm_sf, (xa, gy, h_sf - 0.3), (xb, gy, h_sf - 2.1), 0.14, segs=6, mat_idx=0)

    # Correas longitudinales (N-S) y arriostramientos en X en laterales
    for gx in x_cols:
        add_box(bm_sf, gx, -204.0, h_sf - 0.3, 0.35, 72.5, 0.40, mat_idx=0)
        add_box(bm_sf, gx, -204.0, h_sf * 0.5, 0.30, 72.5, 0.35, mat_idx=0)
    for gx in (x_cols[0], x_cols[-1]):
        for k in (0, 2, 4, 5):
            y0, y1 = y_cols[k], y_cols[k + 1]
            add_cylinder_between(bm_sf, (gx, y0, 0.5), (gx, y1, h_sf - 0.5), 0.14, segs=6, mat_idx=0)
            add_cylinder_between(bm_sf, (gx, y1, 0.5), (gx, y0, h_sf - 0.5), 0.14, segs=6, mat_idx=0)

    # Correas intermedias de cubierta
    for rx in (-12.0, -1.0, 9.0):
        add_box(bm_sf, rx, -204.0, h_sf + 0.05, 0.22, 72.0, 0.25, mat_idx=0)
    # Paño parcial de cubierta metálica ya instalado en el extremo Sur
    add_box(bm_sf, -2.0, -231.0, h_sf + 0.22, 31.5, 18.0, 0.15, mat_idx=1)

    finish_mesh(
        "Central_Steel_Frame_Under_Construction", bm_sf,
        [mats["steel_frame_grey"], mats["hx_roof_grey"], mats["concrete_apron"]],
        col, parent=root, smooth=False
    )


# ==============================================================================
# 9. GRÚAS DE CONSTRUCCIÓN Y ACOPIOS DE OBRA (COLECCIÓN CONMUTABLE 07)
# ==============================================================================
def build_construction_cranes_and_yard(mats):
    col = ensure_collection("07_Construction_Cranes_Yard")
    root = bpy.data.objects.new("Construction_Cranes_Root", None)
    col.objects.link(root)

    # Grua gigante crawler roja con Superlift al Norte-Oeste de la Gigabay (estilo Liebherr LR 11000)
    epk.build_photoreal_crawler_crane(
        "Crane_Mega_Crawler_North_Gigabay",
        col, root,
        loc=(98.0, 174.0, 0.0), yaw_deg=165.0,
        boom_len=126.0, boom_elev_deg=79.0,
        jib_len=50.0, jib_elev_deg=40.0,
        scale=1.0, has_superlift=True, color_hex="#A4301C",
    )

    # Grua auxiliar crawler en la explanada Oeste de la Gigabay (despejada de la fachada)
    epk.build_photoreal_crawler_crane(
        "Crane_Aux_Crawler_West_Gigabay",
        col, root,
        loc=(16.0, 96.0, 0.0), yaw_deg=-52.0,
        boom_len=62.0, boom_elev_deg=60.0,
        jib_len=0.0, scale=0.68, has_superlift=False, color_hex="#A4301C",
    )

    # Acopios de obra, pilas de acero y casetas portátiles en explanada Norte y campa central
    bm_y = bmesh.new()
    rng = random.Random(77)
    # Casetas de obra en la explanada norte
    for k in range(5):
        add_box(bm_y, 20.0 + k * 14.0, 224.0, 1.6, 11.0, 4.2, 3.2, mat_idx=0)
    # Pilas de perfiles metálicos / prefabricados en la explanada norte
    for px, py in [
        (30.0, 265.0), (55.0, 265.0), (80.0, 265.0), (110.0, 265.0),
        (25.0, 310.0), (52.0, 315.0), (22.0, 355.0), (52.0, 355.0),
        (150.0, 220.0), (165.0, 255.0),
    ]:
        add_box(bm_y, px, py, 1.1, rng.uniform(8.0, 16.0), rng.uniform(4.5, 9.0), rng.uniform(1.4, 2.8),
                rot_z=rng.uniform(-0.08, 0.08), mat_idx=rng.choice([1, 2, 3]))
    # Acopios en la campa central (entre depósito blanco y talleres)
    for px, py in [
        (-42.0, -45.0), (-26.0, -58.0), (-58.0, -64.0), (-36.0, -82.0),
        (-20.0, -108.0), (-42.0, -135.0), (-78.0, -78.0), (-82.0, -112.0),
    ]:
        add_box(bm_y, px, py, 1.0, rng.uniform(6.0, 12.0), rng.uniform(3.5, 6.5), rng.uniform(1.2, 2.4),
                rot_z=rng.uniform(-0.12, 0.12), mat_idx=rng.choice([0, 1, 2, 3]))

    finish_mesh(
        "Yard_Construction_Laydown_Stacks", bm_y,
        [mats["cont_white"], mats["steel_frame_grey"], mats["cont_rust"], mats["concrete_apron"]],
        col, parent=root, smooth=False
    )


# ==============================================================================
# 10. COCHES EN APARCAMIENTOS, CONTENEDORES Y REMOLQUES (COLECCIÓN CONMUTABLE 08)
# ==============================================================================
def build_vehicles_and_parking_props(mats):
    col = ensure_collection("08_Vehicles_Parking_Props")
    root = bpy.data.objects.new("Vehicles_Props_Root", None)
    col.objects.link(root)

    # Flota variada de 20 combinaciones realistas (Sedan, SUV, Pickup F-150, Furgoneta, Cybertruck)
    car_meshes = epk.build_realistic_vehicle_meshes()

    rng = random.Random(101)
    car_count = 0

    def populate_lot(cx, cy, sx, sy, n_blocks, n_stalls, fill_prob=0.68):
        nonlocal car_count
        y_start = cy - sy * 0.44
        y_step = (sy * 0.88) / max(1, n_blocks)
        x_start = cx - sx * 0.42
        x_step = (sx * 0.84) / max(1, n_stalls)
        for bi in range(n_blocks):
            by = y_start + (bi + 0.5) * y_step
            for side in (-1.0, 1.0):
                if n_blocks == 1 and side < 0:
                    continue
                cy_slot = by + side * min(2.6, y_step * 0.22)
                for si in range(n_stalls):
                    if rng.random() > fill_prob:
                        continue
                    cx_slot = x_start + (si + 0.5) * x_step + rng.uniform(-0.18, 0.18)
                    me = rng.choice(car_meshes)
                    ob = bpy.data.objects.new(f"Car_{car_count:04d}", me)
                    ob.location = (cx_slot, cy_slot + rng.uniform(-0.22, 0.22), 0.08)
                    # En env_photoreal_kit los vehiculos miran a +Y; alternar de frente/reversa para naturalidad
                    base_yaw = 0.0 if (side > 0) else math.pi
                    if rng.random() < 0.35:
                        base_yaw += math.pi
                    ob.rotation_euler = (0.0, 0.0, base_yaw + rng.uniform(-0.07, 0.07))
                    ob.parent = root
                    col.objects.link(ob)
                    car_count += 1

    # Poblar los 5 aparcamientos fielmente a la densidad de las fotos aéreas
    populate_lot(130.0,  -65.0, 94.0, 90.0, 6, 18, fill_prob=0.72)  # HangarX Norte
    populate_lot(-42.0, -282.0, 56.0, 76.0, 4, 14, fill_prob=0.62)  # Central
    populate_lot(136.0,  360.0, 94.0, 98.0, 6, 20, fill_prob=0.65)  # Norte-Este Gigabay
    populate_lot(165.0, -339.0, 50.0, 24.0, 2, 10, fill_prob=0.55)  # SE HangarX
    populate_lot(-114.0, -350.0, 68.0, 14.0, 1, 14, fill_prob=0.60) # Sur nave negra-blanca

    # Contenedores ISO 40ft corrugados 3D instanciados en patios de carga
    iso_meshes = epk.build_iso_container_meshes()
    iso_colors = ["white", "blue", "grey", "rust"]
    cont_spots = [
        (-52.0, -148.0, 0.0), (-52.0, -152.0, 0.0), (-52.0, -156.0, 0.0),
        (-36.0, -152.0, 0.0), (-36.0, -156.0, 0.0),
        (-66.0, -210.0, 90.0), (-62.0, -210.0, 90.0), (-58.0, -210.0, 90.0),
        ( 84.0, -236.0, 0.0), ( 84.0, -242.0, 0.0), ( 84.0, -264.0, 0.0),
        ( 78.0, -304.0, 0.0), ( 78.0, -310.0, 0.0),
        (-155.0, -220.0, 90.0), (-155.0, -248.0, 90.0), (-155.0, -276.0, 90.0),
        (  8.0,  188.0, 0.0), (  8.0,  192.0, 0.0), (  8.0,  196.0, 0.0),
    ]
    for idx_c, (cx, cy, deg) in enumerate(cont_spots):
        ck = rng.choice(iso_colors)
        ob_c = bpy.data.objects.new(f"RR_ISO_Container_{idx_c:02d}", iso_meshes[("40ft", ck)])
        col.objects.link(ob_c); ob_c.parent = root
        ob_c.location = (cx, cy, 0.08)
        ob_c.rotation_euler = (0.0, 0.0, math.radians(deg) + rng.uniform(-0.03, 0.03))

    # Farolas de iluminación de aparcamientos
    bm_cont = bmesh.new()
    for lx, ly in [
        (98.0, -40.0), (130.0, -40.0), (162.0, -40.0),
        (98.0, -90.0), (130.0, -90.0), (162.0, -90.0),
        (-56.0, -262.0), (-28.0, -262.0), (-56.0, -302.0), (-28.0, -302.0),
        (106.0, 336.0), (136.0, 336.0), (166.0, 336.0),
        (106.0, 384.0), (136.0, 384.0), (166.0, 384.0),
    ]:
        add_cylinder_between(bm_cont, (lx, ly, 0.05), (lx, ly, 11.5), 0.16, 0.10, segs=8, mat_idx=2)
        add_box(bm_cont, lx, ly, 11.6, 1.8, 0.48, 0.24, mat_idx=0)

    finish_mesh(
        "Campus_Parking_Light_Poles", bm_cont,
        [mats["cont_white"], mats["cont_blue"], mats["cont_grey"], mats["cont_rust"]],
        col, parent=root, smooth=False
    )
    print(f"[VEHICLES] Instanced {car_count} realistic parking vehicles + {len(cont_spots)} ISO containers")


# ==============================================================================
# 11. CÁMARAS ESTÁTICAS (REPLICANDO LAS 2 FOTOS DE REFERENCIA + HERO VIEWS)
# ==============================================================================
def build_static_cameras(scene):
    col = ensure_collection("06_Cameras_Lighting")

    cam_specs = [
        # 1) Réplica fiel de Gh7ih3IWMAETlRp.webp (desde SW mirando NE: nave negra-blanca completa + anexo SW y canal SW abajo,
        #    HangarX a la derecha, estanques al centro, Gigabay arriba-izquierda, SR 3 arriba-derecha)
        ("Cam_01_Ref_NSF_SW_Oblique",       (-395.0, -565.0, 240.0), ( 22.0, -130.0, 22.0), 30.0),
        # 2) Réplica fiel de images (24).jpg (desde el Oeste mirando al Este: canales abajo, nave negra-blanca completa
        #    abajo-derecha, HangarX arriba-derecha, Gigabay + grúas + explanada norte + parking NE a la izquierda, SR 3 arriba)
        ("Cam_02_Ref_Gallagher_West_Aerial", (-595.0,  -30.0, 258.0), ( 70.0,  -30.0, 18.0), 26.0),
        # 3) Plano Hero 3/4 de la Gigabay de Florida y su losa de salida
        ("Cam_03_Gigabay_Florida_Hero",     ( -85.0, -115.0,  96.0), (112.5,   99.5, 52.0), 28.0),
        # 4) Vista cenital completa de planta (desde Roberts Rd Sur hasta Parking Norte-Este)
        ("Cam_04_Campus_TopDown",           (  25.0,   10.0, 1520.0), ( 25.0,   10.0,  0.0), 38.0),
        # 5) Plano aéreo medio centrado en Nave Negra-Blanca, Estanques Centrales y HangarX
        ("Cam_05_South_Hangars_Hero",       (-255.0, -450.0, 122.0), ( 15.0, -220.0, 16.0), 30.0),
    ]

    cams = []
    for name, eye, target, lens in cam_specs:
        cd = bpy.data.cameras.new(name + "_Data")
        cd.lens = lens
        cd.clip_start = 0.5
        cd.clip_end = 20000.0
        cam = bpy.data.objects.new(name, cd)
        col.objects.link(cam)
        cam.location = Vector(eye)
        cam.rotation_euler = (Vector(target) - Vector(eye)).to_track_quat('-Z', 'Y').to_euler()
        cams.append(cam)

    scene.camera = cams[1]  # Por defecto la gran panorámica oeste-este estilo 2026
    return cams


# ==============================================================================
# 12. AUDITORÍA DETERMINISTA Y ENSAMBLAJE PRINCIPAL
# ==============================================================================
def audit_scene():
    bpy.context.view_layer.update()
    total_meshes = 0
    total_tris = 0
    for o in bpy.data.objects:
        if o.type == 'MESH' and o.data:
            total_meshes += 1
            total_tris += sum(max(1, len(p.vertices) - 2) for p in o.data.polygons)

    gb_root = bpy.data.objects.get("gigabay_Root")
    hx = bpy.data.objects.get("HangarX_Main_Buildings")
    bh = bpy.data.objects.get("South_Manufacturing_Hangar_BlackWhite")

    missing_bsdf = []
    for m in bpy.data.materials:
        if m.use_nodes and not any(n.type == 'BSDF_PRINCIPLED' for n in m.node_tree.nodes):
            missing_bsdf.append(m.name)

    print("=== ROBERTS ROAD FLORIDA SCENE AUDIT ===")
    print(f"Total Objects: {len(bpy.data.objects)} | Meshes: {total_meshes} | Instanced Triangles: {total_tris:,}")
    print(f"Gigabay Root:     {gb_root.name if gb_root else 'MISSING'} | loc={tuple(round(v, 1) for v in gb_root.location) if gb_root else None}")
    print(f"HangarX:          {hx.name if hx else 'MISSING'}")
    print(f"Black/White Bldg: {bh.name if bh else 'MISSING'}")
    print(f"Materials:        {len(bpy.data.materials)} | Non-Principled: {missing_bsdf}")
    print(f"Top Collections:  {[c.name for c in bpy.context.scene.collection.children]}")


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = "Roberts_Road_Florida"
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0

    # 1. Cielo + Sol + Materiales PBR
    build_florida_sky_and_sun(scene)
    mats = build_materials()

    # 2. Entorno subtropical de Merritt Island + Bosque 3D instanciado
    build_florida_environment(mats)

    # 3. Terreno nivelado del campus, 4 estanques excavados, carreteras y parkings
    build_terrain_roads_and_ponds(mats)

    # 4. Gigabay Florida (append exacto de las 6 colecciones arquitectónicas de gigabay.blend)
    append_existing_gigabay()

    # 5. Complejo HangarX original (blanco, 3 cuerpos + patio técnico)
    build_hangarx_complex(mats)

    # 6. Gran Nave Negra-y-Blanca de fabricación + cubo acristalado SW
    build_south_manufacturing_hangar(mats)

    # 7. Franja central: depósito blanco, 2 naves blancas, estructura metálica en obra y talleres
    build_central_tents_and_expansion(mats)

    # 8. Grúas de construcción y acopios (conmutable)
    build_construction_cranes_and_yard(mats)

    # 9. Coches en aparcamientos, contenedores y farolas (conmutable)
    build_vehicles_and_parking_props(mats)

    # 10. Cámaras estáticas
    build_static_cameras(scene)

    # Configuracion de render EEVEE 5.1 Raytracing fotorrealista por defecto + empaquetado PBR
    epk.configure_eevee_photoreal(scene, render_samples=48, viewport_samples=24)
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.image_settings.file_format = 'PNG'
    epk.pack_all_external_images()

    # Purga limpia de posibles datablocks huérfanos tras la importación de Gigabay
    for pool in (bpy.data.meshes, bpy.data.materials, bpy.data.lights, bpy.data.cameras):
        for item in list(pool):
            if item.users == 0:
                pool.remove(item)

    audit_scene()

    os.makedirs(os.path.dirname(OUTPUT_BLEND_MAIN), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=OUTPUT_BLEND_MAIN)
    print(f"SAVED MAIN BLEND: {OUTPUT_BLEND_MAIN}", flush=True)

    if OUTPUT_BLEND_COPY and os.path.normcase(os.path.abspath(OUTPUT_BLEND_COPY)) != os.path.normcase(os.path.abspath(OUTPUT_BLEND_MAIN)):
        os.makedirs(os.path.dirname(OUTPUT_BLEND_COPY), exist_ok=True)
        shutil.copy2(OUTPUT_BLEND_MAIN, OUTPUT_BLEND_COPY)
        print(f"SAVED COPY BLEND: {OUTPUT_BLEND_COPY}", flush=True)


if __name__ == "__main__":
    main()
