#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Generador procedural paramétrico de alta fidelidad para la Gigabay de Starbase (ELEMENT_ID = gigabay)
en Blender 5.1.2 — Enfoque prioritario en arquitectura interior industrial + envolvente exterior separable.

RESTRICCIÓN EXPLÍCITA:
  - CERO Boosters y CERO Ships (instalación arquitectónica y mecánica pura, despejada para inspección).
  - Escala física real 1:1 (1 unidad = 1,0 m), Z-up, suelo en Z = 0.0, raíz gigabay_Root en (0, 0, 0).
  - Materiales PBR WebGL-safe: Metallic <= 0.50, Roughness >= 0.35.
  - Acceso a Principled BSDF exclusivamente por n.type == "BSDF_PRINCIPLED".

Rutas de salida:
  - .blend: D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/Blender/starbase/gigabay.blend
  - .glb:   D:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/web_simulador/models/starbase/production_site/gigabay.glb
"""

import math
import os
import bpy
import bmesh
from mathutils import Matrix, Vector

# ==============================================================================
# 1. PARÁMETROS ARQUITECTÓNICOS VERIFICADOS (SI - METROS)
# ==============================================================================

WIDTH_X = 115.0        # X in [-57.5, +57.5]
DEPTH_Y = 95.0         # Y in [-47.5, +47.5]
HEIGHT_Z = 116.0       # Z in [0.0, 116.0] (hasta cornisa)
HALF_X = WIDTH_X * 0.5
HALF_Y = DEPTH_Y * 0.5

PLATFORM_LEVELS_Z = [7.5, 14.5, 21.5, 28.5, 35.5, 42.5, 49.5, 56.5, 63.5, 70.5, 77.5, 84.5]
CELL_Y_CENTERS = [-36.25, -21.75, -7.25, 7.25, 21.75, 36.25]
GRID_X = [-56.1, -37.0, -19.0, 19.0, 37.0, 56.1]
GRID_Y = [-43.5, -29.0, -14.5, 0.0, 14.5, 29.0, 43.5]

RETRACTED_DEMO_CELLS = {"W2", "CW4", "CE2", "E5"}

BLEND_OUT = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\gigabay.blend"
GLB_OUT = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\web_simulador\models\starbase\production_site\gigabay.glb"
PREVIEW_OUT = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\data\dossiers\gigabay\render_preview.png"


# ==============================================================================
# 2. UTILIDADES DE ESCENA, COLECCIONES Y MATERIALES PBR (BLENDER 5.1.2)
# ==============================================================================

def reset_scene():
    """Limpia completamente la escena y datablocks sin descargar addons activos (seguro para MCP)."""
    scene = bpy.context.scene
    # Eliminar todos los objetos
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    # Eliminar subcolecciones
    for col in list(bpy.data.collections):
        bpy.data.collections.remove(col)
    # Purgar datablocks huérfanos (mallas, materiales, luces, cámaras, mundos, curvas)
    for pool in (
        bpy.data.meshes,
        bpy.data.materials,
        bpy.data.lights,
        bpy.data.cameras,
        bpy.data.worlds,
        bpy.data.curves,
    ):
        for item in list(pool):
            pool.remove(item)
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    # Color management cinematográfico industrial
    try:
        scene.view_settings.view_transform = 'AgX'
        scene.view_settings.look = 'AgX - Punchy'
    except Exception:
        scene.view_settings.view_transform = 'Standard'
    scene.view_settings.exposure = -0.15
    # EEVEE soft shadows / AO si está disponible
    if hasattr(scene.eevee, "use_gtao"):
        scene.eevee.use_gtao = True
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 48
    return scene


def get_or_create_collection(name, parent=None):
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    col = bpy.data.collections.new(name)
    if parent is None:
        bpy.context.scene.collection.children.link(col)
    else:
        parent.children.link(col)
    return col


def make_material(
    name,
    base_color,
    metallic=0.0,
    roughness=0.5,
    alpha=1.0,
    emission=None,
    emission_strength=0.0,
    dithered_alpha=True,
):
    """Crea material Principled BSDF cumpliendo Metallic <= 0.50 y Roughness >= 0.35."""
    metallic = min(float(metallic), 0.50)
    roughness = max(float(roughness), 0.35)

    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")

    bsdf.inputs["Base Color"].default_value = (
        base_color[0], base_color[1], base_color[2], 1.0
    )
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness

    if alpha < 0.999 and "Alpha" in bsdf.inputs:
        bsdf.inputs["Alpha"].default_value = alpha
        if hasattr(mat, "surface_render_method"):
            mat.surface_render_method = 'DITHERED' if dithered_alpha else 'BLENDED'

    if emission is not None and emission_strength > 0.0:
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (
                emission[0], emission[1], emission[2], 1.0
            )
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = float(emission_strength)

    return mat


def create_materials():
    mats = {}
    mats["ext_cladding_matte_black"] = make_material(
        "ext_cladding_matte_black", [0.055, 0.060, 0.068], metallic=0.18, roughness=0.48
    )
    mats["ext_door_anthracite"] = make_material(
        "ext_door_anthracite", [0.110, 0.122, 0.140], metallic=0.25, roughness=0.55
    )
    mats["ext_roof_membrane_grey"] = make_material(
        "ext_roof_membrane_grey", [0.680, 0.710, 0.745], metallic=0.05, roughness=0.78
    )
    mats["int_wall_white_insulated"] = make_material(
        "int_wall_white_insulated", [0.890, 0.895, 0.865], metallic=0.05, roughness=0.62
    )
    mats["int_wall_seam_grey"] = make_material(
        "int_wall_seam_grey", [0.620, 0.635, 0.640], metallic=0.15, roughness=0.60
    )
    mats["int_floor_polished_concrete"] = make_material(
        "int_floor_polished_concrete", [0.380, 0.400, 0.420], metallic=0.08, roughness=0.38
    )
    mats["steel_primary_dark_grey"] = make_material(
        "steel_primary_dark_grey", [0.145, 0.160, 0.178], metallic=0.48, roughness=0.46
    )
    mats["steel_workcell_white"] = make_material(
        "steel_workcell_white", [0.800, 0.820, 0.840], metallic=0.30, roughness=0.44
    )
    mats["steel_deck_galvanized"] = make_material(
        "steel_deck_galvanized", [0.520, 0.545, 0.575], metallic=0.48, roughness=0.45
    )
    mats["steel_grating_dark"] = make_material(
        "steel_grating_dark", [0.250, 0.272, 0.298], metallic=0.45, roughness=0.55
    )
    mats["guardrail_wire_mesh"] = make_material(
        "guardrail_wire_mesh", [0.110, 0.125, 0.140], metallic=0.40, roughness=0.50,
        alpha=0.40, dithered_alpha=True
    )
    mats["crane_structure_white"] = make_material(
        "crane_structure_white", [0.865, 0.880, 0.900], metallic=0.38, roughness=0.38
    )
    mats["crane_hook_forged_steel"] = make_material(
        "crane_hook_forged_steel", [0.150, 0.165, 0.185], metallic=0.50, roughness=0.38
    )
    mats["safety_yellow"] = make_material(
        "safety_yellow", [0.898, 0.690, 0.110], metallic=0.15, roughness=0.42
    )
    mats["elevator_core_cladding"] = make_material(
        "elevator_core_cladding", [0.700, 0.720, 0.740], metallic=0.22, roughness=0.58
    )
    mats["polycarbonate_cyan_lightband"] = make_material(
        "polycarbonate_cyan_lightband",
        [0.160, 0.620, 0.880],
        metallic=0.0,
        roughness=0.35,
        alpha=0.82,
        emission=[0.14, 0.68, 0.98],
        emission_strength=3.2,
        dithered_alpha=True,
    )
    mats["led_highbay_emissive"] = make_material(
        "led_highbay_emissive",
        [0.960, 0.975, 1.000],
        metallic=0.0,
        roughness=0.35,
        emission=[0.96, 0.98, 1.00],
        emission_strength=11.0,
    )
    mats["aviation_beacon_red"] = make_material(
        "aviation_beacon_red",
        [1.000, 0.100, 0.100],
        metallic=0.0,
        roughness=0.35,
        emission=[1.00, 0.08, 0.08],
        emission_strength=14.0,
    )
    return mats


# ==============================================================================
# 3. PRIMITIVAS BMESH DE ALTA EFICIENCIA
# ==============================================================================

def bm_add_box(bm, center, size, mat_idx=0, rot_euler=None):
    """Añade un prisma centrado en `center` con dimensiones `(sx, sy, sz)`."""
    mat = Matrix.Translation(Vector(center))
    if rot_euler is not None:
        mat = mat @ rot_euler.to_matrix().to_4x4()
    mat = mat @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
    verts = set(ret["verts"])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx
    return ret["verts"]


def bm_add_box_minmax(bm, x0, x1, y0, y1, z0, z1, mat_idx=0):
    if x1 <= x0 or y1 <= y0 or z1 <= z0:
        return
    cx = 0.5 * (x0 + x1)
    cy = 0.5 * (y0 + y1)
    cz = 0.5 * (z0 + z1)
    bm_add_box(bm, (cx, cy, cz), (x1 - x0, y1 - y0, z1 - z0), mat_idx=mat_idx)


def bm_add_beam(bm, p1, p2, width, depth=None, mat_idx=0):
    """Añade una barra/viga rectangular entre los puntos 3D p1 y p2."""
    if depth is None:
        depth = width
    v1 = Vector(p1)
    v2 = Vector(p2)
    diff = v2 - v1
    length = diff.length
    if length < 1e-4:
        return
    mid = 0.5 * (v1 + v2)
    z_axis = diff.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(z_axis.z) < 0.95 else Vector((1.0, 0.0, 0.0))
    x_axis = ref.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()
    rot_m = Matrix((
        (x_axis.x, y_axis.x, z_axis.x, 0.0),
        (x_axis.y, y_axis.y, z_axis.y, 0.0),
        (x_axis.z, y_axis.z, z_axis.z, 0.0),
        (0.0,      0.0,      0.0,      1.0),
    ))
    mat = Matrix.Translation(mid) @ rot_m @ Matrix.Diagonal((width, depth, length, 1.0))
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
    verts = set(ret["verts"])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx


def bm_add_cylinder(bm, center, radius, height, segments=16, mat_idx=0, axis='Z'):
    mat = Matrix.Translation(Vector(center))
    if axis == 'X':
        mat = mat @ Matrix.Rotation(math.pi * 0.5, 4, 'Y')
    elif axis == 'Y':
        mat = mat @ Matrix.Rotation(math.pi * 0.5, 4, 'X')
    ret = bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segments,
        radius1=radius,
        radius2=radius,
        depth=height,
        matrix=mat,
    )
    verts = set(ret["verts"])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx


def bm_add_arc_slab(bm, cx, cy, z0, z1, r_in, r_out, ang_start, ang_end, segments=12, mat_idx=0):
    """Añade un sector anular extruido en Z entre ang_start y ang_end (radianes)."""
    angles = [ang_start + (ang_end - ang_start) * i / segments for i in range(segments + 1)]
    ring_bot_in = []
    ring_bot_out = []
    ring_top_in = []
    ring_top_out = []
    for a in angles:
        ca, sa = math.cos(a), math.sin(a)
        ring_bot_in.append(bm.verts.new((cx + r_in * ca, cy + r_in * sa, z0)))
        ring_bot_out.append(bm.verts.new((cx + r_out * ca, cy + r_out * sa, z0)))
        ring_top_in.append(bm.verts.new((cx + r_in * ca, cy + r_in * sa, z1)))
        ring_top_out.append(bm.verts.new((cx + r_out * ca, cy + r_out * sa, z1)))

    faces = []
    for i in range(segments):
        # Top
        faces.append(bm.faces.new((ring_top_in[i], ring_top_out[i], ring_top_out[i + 1], ring_top_in[i + 1])))
        # Bottom
        faces.append(bm.faces.new((ring_bot_in[i + 1], ring_bot_out[i + 1], ring_bot_out[i], ring_bot_in[i])))
        # Outer wall
        faces.append(bm.faces.new((ring_bot_out[i], ring_bot_out[i + 1], ring_top_out[i + 1], ring_top_out[i])))
        # Inner wall
        faces.append(bm.faces.new((ring_bot_in[i + 1], ring_bot_in[i], ring_top_in[i], ring_top_in[i + 1])))

    # End caps (only if not full 2*pi circle)
    if abs((ang_end - ang_start) - 2.0 * math.pi) > 1e-3:
        faces.append(bm.faces.new((ring_bot_in[0], ring_bot_out[0], ring_top_out[0], ring_top_in[0])))
        faces.append(bm.faces.new((ring_bot_out[-1], ring_bot_in[-1], ring_top_in[-1], ring_top_out[-1])))

    for f in faces:
        f.material_index = mat_idx


def bm_add_h_column(bm, x, y, z0, z1, size_xy=1.10, flange_t=0.18, web_t=0.20, mat_idx=0):
    """Añade una columna perfil H (ala ancha) vertical en (x, y) de z0 a z1."""
    hs = size_xy * 0.5
    # Ala -Y y +Y
    bm_add_box_minmax(bm, x - hs, x + hs, y - hs, y - hs + flange_t, z0, z1, mat_idx)
    bm_add_box_minmax(bm, x - hs, x + hs, y + hs - flange_t, y + hs, z0, z1, mat_idx)
    # Alma central
    bm_add_box_minmax(bm, x - web_t * 0.5, x + web_t * 0.5, y - hs + flange_t, y + hs - flange_t, z0, z1, mat_idx)


def finalize_mesh_obj(name, bm, mat_list, collection, parent=None, location=(0.0, 0.0, 0.0)):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for m in mat_list:
        mesh.materials.append(m)
    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


# ==============================================================================
# 4. COLECCIÓN 01: ENVOLVENTE EXTERIOR (OCULTABLE EN 1 CLIC)
# ==============================================================================

def build_exterior_envelope(root, col, mats):
    # --- 4.1 Fachada Frontal Sur (-Y = -47.5 m) con 2 grandes portones + ranura superior ---
    bm = bmesh.new()
    m_list = [mats["ext_cladding_matte_black"], mats["steel_primary_dark_grey"]]
    y0, y1 = -47.5, -46.9

    # Machones verticales de Z=0 a Z=98: [-57.5,-37], [-19,+19] (perforado MCC Z∈[86,92], |X|<=18), [+37,+57.5]
    bm_add_box_minmax(bm, -57.5, -37.0, y0, y1, 0.0, 98.0, 0)
    bm_add_box_minmax(bm, -19.0,  19.0, y0, y1, 0.0, 86.0, 0)
    bm_add_box_minmax(bm, -19.0, -18.0, y0, y1, 86.0, 92.0, 0)
    bm_add_box_minmax(bm,  18.0,  19.0, y0, y1, 86.0, 92.0, 0)
    bm_add_box_minmax(bm, -19.0,  19.0, y0, y1, 92.0, 98.0, 0)
    bm_add_box_minmax(bm,  37.0,  57.5, y0, y1, 0.0, 98.0, 0)
    # Dinteles sobre portones (Z=88..98)
    bm_add_box_minmax(bm, -37.0, -19.0, y0, y1, 88.0, 98.0, 0)
    bm_add_box_minmax(bm,  19.0,  37.0, y0, y1, 88.0, 98.0, 0)
    # Pilares de esquina junto a ranura superior (Z=98..106)
    bm_add_box_minmax(bm, -57.5, -56.0, y0, y1, 98.0, 106.0, 0)
    bm_add_box_minmax(bm,  56.0,  57.5, y0, y1, 98.0, 106.0, 0)
    # Franja superior de coronación (Z=106..116)
    bm_add_box_minmax(bm, -57.5,  57.5, y0, y1, 106.0, 116.0, 0)
    # Marcos y guías laterales metálicas de los 2 portones gigantes
    for dx in (-37.0, -19.0, 19.0, 37.0):
        bm_add_box_minmax(bm, dx - 0.35, dx + 0.35, y0 - 0.12, y1 + 0.25, 0.0, 88.5, 1)
    for cx in (-28.0, 28.0):
        bm_add_box_minmax(bm, cx - 9.35, cx + 9.35, y0 - 0.12, y1 + 0.25, 87.6, 88.5, 1)
    # Sutiles juntas horizontales arquitectónicas exteriores
    for z_seam in range(12, 96, 12):
        for xa, xb in ((-57.5, -37.0), (-19.0, 19.0), (37.0, 57.5)):
            bm_add_box_minmax(bm, xa, xb, y0 - 0.04, y0, z_seam - 0.08, z_seam + 0.08, 1)
    finalize_mesh_obj("Ext_Facade_South_Main", bm, m_list, col, parent=root)

    # --- 4.2 Fachada Trasera Norte (+Y = +47.5 m) ---
    bm = bmesh.new()
    m_list = [mats["ext_cladding_matte_black"], mats["ext_door_anthracite"], mats["steel_primary_dark_grey"]]
    y0, y1 = 46.9, 47.5
    # Tramos de Z=0..26 alrededor de los 2 portones logísticos [-35,-21] y [21,35]
    bm_add_box_minmax(bm, -57.5, -35.0, y0, y1, 0.0, 26.0, 0)
    bm_add_box_minmax(bm, -21.0,  21.0, y0, y1, 0.0, 26.0, 0)
    bm_add_box_minmax(bm,  35.0,  57.5, y0, y1, 0.0, 26.0, 0)
    # Hojas cerradas de portones logísticos traseros (retranqueadas ligeramente)
    for cx in (-28.0, 28.0):
        bm_add_box_minmax(bm, cx - 7.0, cx + 7.0, y0 + 0.05, y1 - 0.12, 0.0, 26.0, 1)
        for zr in range(4, 26, 4):
            bm_add_box_minmax(bm, cx - 7.0, cx + 7.0, y1 - 0.14, y1 - 0.02, zr - 0.10, zr + 0.10, 2)
    # Cuerpo principal Z=26..98
    bm_add_box_minmax(bm, -57.5, 57.5, y0, y1, 26.0, 98.0, 0)
    # Esquinas ranura Z=98..106 + coronación Z=106..116
    bm_add_box_minmax(bm, -57.5, -56.0, y0, y1, 98.0, 106.0, 0)
    bm_add_box_minmax(bm,  56.0,  57.5, y0, y1, 98.0, 106.0, 0)
    bm_add_box_minmax(bm, -57.5,  57.5, y0, y1, 106.0, 116.0, 0)
    finalize_mesh_obj("Ext_Facade_North_Rear", bm, m_list, col, parent=root)

    # --- 4.3 Fachada Lateral Oeste (-X = -57.5 m, hacia Parking Garage) ---
    bm = bmesh.new()
    m_list = [mats["ext_cladding_matte_black"], mats["steel_primary_dark_grey"]]
    x0, x1 = -57.5, -56.9
    bm_add_box_minmax(bm, x0, x1, -46.9, 46.9, 0.0, 98.0, 0)
    bm_add_box_minmax(bm, x0, x1, -46.9, -46.0, 98.0, 106.0, 0)
    bm_add_box_minmax(bm, x0, x1,  46.0,  46.9, 98.0, 106.0, 0)
    bm_add_box_minmax(bm, x0, x1, -46.9, 46.9, 106.0, 116.0, 0)
    for z_seam in range(12, 96, 12):
        bm_add_box_minmax(bm, x0 - 0.04, x0, -47.0, 47.0, z_seam - 0.08, z_seam + 0.08, 1)
    finalize_mesh_obj("Ext_Facade_West_Parking", bm, m_list, col, parent=root)

    # --- 4.4 Fachada Lateral Este (+X = +57.5 m, hacia Starfactory) ---
    bm = bmesh.new()
    m_list = [mats["ext_cladding_matte_black"], mats["ext_door_anthracite"], mats["steel_primary_dark_grey"]]
    x0, x1 = 56.9, 57.5
    # Portón conexión Starfactory Y in [-0.75, 15.25], Z in [0, 22]
    bm_add_box_minmax(bm, x0, x1, -46.9, -0.75, 0.0, 22.0, 0)
    bm_add_box_minmax(bm, x0, x1, 15.25,  46.9, 0.0, 22.0, 0)
    bm_add_box_minmax(bm, x0 + 0.05, x1 - 0.12, -0.75, 15.25, 0.0, 22.0, 1)
    bm_add_box_minmax(bm, x0, x1, -46.9, 46.9, 22.0, 98.0, 0)
    bm_add_box_minmax(bm, x0, x1, -46.9, -46.0, 98.0, 106.0, 0)
    bm_add_box_minmax(bm, x0, x1,  46.0,  46.9, 98.0, 106.0, 0)
    bm_add_box_minmax(bm, x0, x1, -46.9, 46.9, 106.0, 116.0, 0)
    for z_seam in range(12, 96, 12):
        bm_add_box_minmax(bm, x1, x1 + 0.04, -47.0, 47.0, z_seam - 0.08, z_seam + 0.08, 2)
    finalize_mesh_obj("Ext_Facade_East_Starfactory", bm, m_list, col, parent=root)

    # --- 4.5 Cubierta Plana Exterior, Peto, Lucernarios/Extractores, HVAC y Balizas ---
    bm = bmesh.new()
    m_list = [
        mats["ext_roof_membrane_grey"],
        mats["ext_cladding_matte_black"],
        mats["steel_primary_dark_grey"],
        mats["aviation_beacon_red"],
    ]
    # Losa membrana cubierta
    bm_add_box_minmax(bm, -56.9, 56.9, -46.9, 46.9, 115.6, 116.0, 0)
    # Peto perimetral negro
    bm_add_box_minmax(bm, -57.5,  57.5, -47.5, -46.7, 115.8, 117.2, 1)
    bm_add_box_minmax(bm, -57.5,  57.5,  46.7,  47.5, 115.8, 117.2, 1)
    bm_add_box_minmax(bm, -57.5, -56.7, -46.7,  46.7, 115.8, 117.2, 1)
    bm_add_box_minmax(bm,  56.7,  57.5, -46.7,  46.7, 115.8, 117.2, 1)
    # 2 baterías centrales de extractores/lucernarios (fiel a yt_aMT5ist9H6s.jpg)
    for cy in (-8.5, 8.5):
        bm_add_box(bm, (0.0, cy, 116.6), (34.0, 9.5, 1.2), 2)
        for lx in range(-14, 15, 4):
            bm_add_box(bm, (lx, cy, 117.28), (2.6, 7.6, 0.22), 0)
    # 4 bloques técnicos de esquina + unidades HVAC
    for cx in (-36.0, 36.0):
        for cy in (-30.0, 30.0):
            bm_add_box(bm, (cx, cy, 116.25), (14.5, 11.5, 0.5), 2)
            bm_add_box(bm, (cx - 2.4, cy, 117.45), (5.5, 8.2, 2.2), 0)
            bm_add_box(bm, (cx + 3.2, cy, 117.30), (4.2, 7.4, 1.9), 0)
            bm_add_box(bm, (cx - 2.4, cy, 118.58), (4.4, 6.8, 0.16), 2)
    # 4 balizas aeronáuticas rojas en esquinas
    for cx in (-56.8, 56.8):
        for cy in (-46.8, 46.8):
            bm_add_cylinder(bm, (cx, cy, 117.65), 0.08, 0.9, segments=8, mat_idx=2)
            bm_add_cylinder(bm, (cx, cy, 118.25), 0.35, 0.45, segments=12, mat_idx=3)
    finalize_mesh_obj("Ext_Roof_Membrane_Parapet_HVAC", bm, m_list, col, parent=root)

    # --- 4.6 Dos Megaportones Telescópicos Verticales Articulados (11 hojas anidadas, 0..80 m) ---
    # Al mover el controlador `Gigabay_Door_W` o `Gigabay_Door_E` en Z (entre 0 m cerrado y 80 m abierto),
    # las 11 hojas telescópicas (8 m c/u) se pliegan limpiamente dentro del dintel (Z = 80..88 m)
    # sin sobresalir nunca por encima de Z = 88 m ni tapar la franja superior de policarbonato.
    def make_telescopic_leaf_mesh(name, leaf_h=8.15):
        bm_d = bmesh.new()
        m_d = [mats["ext_door_anthracite"], mats["steel_primary_dark_grey"]]
        # Panel principal sólido (17.9 m ancho x 0.036 m grosor x 8.15 m alto para solape estanco)
        bm_add_box_minmax(bm_d, -8.95, 8.95, -0.018, 0.018, 0.0, leaf_h, 0)
        # Costillas horizontales cortaviento superior, media e inferior
        for zr in (0.14, leaf_h * 0.5, leaf_h - 0.14):
            bm_add_box_minmax(bm_d, -8.95, 8.95, -0.022, 0.022, zr - 0.10, zr + 0.10, 1)
        bmesh.ops.recalc_face_normals(bm_d, faces=bm_d.faces)
        mesh_d = bpy.data.meshes.new(name)
        bm_d.to_mesh(mesh_d)
        bm_d.free()
        for m in m_d:
            mesh_d.materials.append(m)
        return mesh_d

    leaf_mesh = make_telescopic_leaf_mesh("Gigabay_Door_Leaf_8m_Mesh", 8.15)

    def make_bottom_handle_mesh(name):
        bm_b = bmesh.new()
        m_b = [mats["steel_primary_dark_grey"], mats["safety_yellow"]]
        # Viga inferior reforzada de la puerta (sirve de tirador seleccionable en Blender)
        bm_add_box_minmax(bm_b, -8.98, 8.98, -0.34, 0.34, 0.0, 0.42, 0)
        bm_add_box_minmax(bm_b, -8.95, 8.95, -0.36, -0.30, 0.04, 0.24, 1)
        bm_add_box_minmax(bm_b, -8.95, 8.95,  0.30,  0.36, 0.04, 0.24, 1)
        bmesh.ops.recalc_face_normals(bm_b, faces=bm_b.faces)
        mesh_b = bpy.data.meshes.new(name)
        bm_b.to_mesh(mesh_b)
        bm_b.free()
        for m in m_b:
            mesh_b.materials.append(m)
        return mesh_b

    handle_mesh = make_bottom_handle_mesh("Gigabay_Door_BottomBar_Mesh")

    def spawn_telescopic_door(name, center_x, init_open_z):
        # Controlador principal seleccionable: solo se mueve en Z entre 0.0 y 80.0 m
        ctrl = bpy.data.objects.new(name, handle_mesh)
        ctrl.location = (center_x, -47.05, init_open_z)
        ctrl.parent = root
        ctrl.lock_location = (True, True, False)
        ctrl.lock_rotation = (True, True, True)
        ctrl.lock_scale = (True, True, True)
        c = ctrl.constraints.new(type='LIMIT_LOCATION')
        c.owner_space = 'LOCAL'
        c.use_transform_limit = True
        c.use_min_x = c.use_max_x = True
        c.use_min_y = c.use_max_y = True
        c.use_min_z = c.use_max_z = True
        c.min_x = c.max_x = center_x
        c.min_y = c.max_y = -47.05
        c.min_z, c.max_z = 0.0, 80.0
        col.objects.link(ctrl)

        n_leaves = 11
        for k in range(n_leaves):
            leaf = bpy.data.objects.new(f"{name}_Leaf_{k + 1:02d}", leaf_mesh)
            # Ligero escalonado en Y (4.6 cm por hoja) dentro del marco de 60 cm -> cero Z-fighting
            y_off = -47.28 + k * 0.046
            z_init = k * 8.0 + init_open_z * (1.0 - k / 10.0)
            leaf.location = (center_x, y_off, z_init)
            leaf.parent = root
            leaf.lock_location = (True, True, True)
            leaf.lock_rotation = (True, True, True)
            leaf.lock_scale = (True, True, True)
            col.objects.link(leaf)

            # Driver aritmético puro (sin avisos de seguridad): Z_k = k*8.0 + dz*(1 - k/10)
            fc = leaf.driver_add("location", 2)
            drv = fc.driver
            drv.type = 'SCRIPTED'
            factor = round(1.0 - k / 10.0, 4)
            drv.expression = f"{k * 8.0:.1f} + dz * {factor:.4f}"
            var = drv.variables.new()
            var.name = "dz"
            var.type = 'TRANSFORMS'
            tgt = var.targets[0]
            tgt.id = ctrl
            tgt.transform_type = 'LOC_Z'
            tgt.transform_space = 'LOCAL_SPACE'
        return ctrl

    spawn_telescopic_door("Gigabay_Door_W", -28.0, 0.0)
    spawn_telescopic_door("Gigabay_Door_E",  28.0, 78.0)


# ==============================================================================
# 5. COLECCIÓN 02: CASCARA INTERIOR (SUELO, PAREDES BLANCAS N/S/E/W, FRANJA CIAN)
# ==============================================================================

def build_interior_shell_and_glazing(root, col, mats):
    # --- 5.1 Losa de Hormigón Pulido + Señalización de Corredores ---
    bm = bmesh.new()
    m_list = [mats["int_floor_polished_concrete"], mats["safety_yellow"], mats["steel_primary_dark_grey"]]
    # Losa principal (cota superior exacta Z = 0.0)
    bm_add_box_minmax(bm, -57.2, 57.2, -47.2, 47.2, -0.50, 0.0, 0)
    # Franjas amarillas longitudinales delimitando Corredor W y Corredor E
    for sx in (-36.6, -19.4, 19.4, 36.6):
        bm_add_box_minmax(bm, sx - 0.14, sx + 0.14, -46.5, 46.5, 0.0, 0.008, 1)
    # Líneas centrales sutiles de guía de transporte en ambos corredores
    for cx in (-28.0, 28.0):
        for seg_y in range(-42, 43, 6):
            bm_add_box_minmax(bm, cx - 0.08, cx + 0.08, seg_y - 1.4, seg_y + 1.4, 0.0, 0.008, 1)
    # Juntas de dilatación transversales / longitudinales oscuras sobre el pavimento
    for jy in GRID_Y:
        bm_add_box_minmax(bm, -56.0, 56.0, jy - 0.03, jy + 0.03, 0.0, 0.004, 2)
    for jx in (-46.5, -28.0, -9.5, 0.0, 9.5, 28.0, 46.5):
        bm_add_box_minmax(bm, jx - 0.025, jx + 0.025, -46.5, 46.5, 0.0, 0.004, 2)
    finalize_mesh_obj("Int_Floor_Slab_Main", bm, m_list, col, parent=root)

    # --- 5.2 Paredes Interiores de Paneles Aislantes Blancos (4 objetos independientes W/E/N/S) ---
    wall_mats = [mats["int_wall_white_insulated"], mats["int_wall_seam_grey"]]

    def build_white_wall_x(name, x_face, normal_sign):
        bm_w = bmesh.new()
        t = 0.22
        x0 = x_face - t if normal_sign > 0 else x_face
        x1 = x_face if normal_sign > 0 else x_face + t
        bm_add_box_minmax(bm_w, x0, x1, -46.6, 46.6, 0.0, 96.0, 0)
        # Juntas horizontales de paneles sándwich cada 2.4 m (ritmo nítido fiel a Gigabay1/2)
        rx0 = x_face if normal_sign > 0 else x_face - 0.04
        rx1 = x_face + 0.04 if normal_sign > 0 else x_face
        for z_rib in [i * 2.4 for i in range(1, 40)]:
            bm_add_box_minmax(bm_w, rx0, rx1, -46.5, 46.5, z_rib - 0.03, z_rib + 0.03, 1)
        # Correas horizontales vistas cada 7.0 m
        gx0 = x_face if normal_sign > 0 else x_face - 0.16
        gx1 = x_face + 0.16 if normal_sign > 0 else x_face
        for z_girt in PLATFORM_LEVELS_Z + [91.5]:
            bm_add_box_minmax(bm_w, gx0, gx1, -46.5, 46.5, z_girt - 0.12, z_girt + 0.12, 1)
        finalize_mesh_obj(name, bm_w, wall_mats, col, parent=root)

    build_white_wall_x("Int_Wall_White_W", -56.55, +1)
    build_white_wall_x("Int_Wall_White_E", +56.55, -1)

    # Pared Interior Norte (+Y = +46.55 m)
    bm_n = bmesh.new()
    bm_add_box_minmax(bm_n, -56.6, 56.6, 46.55, 46.77, 0.0, 96.0, 0)
    for z_rib in [i * 2.4 for i in range(1, 40)]:
        bm_add_box_minmax(bm_n, -56.5, 56.5, 46.51, 46.55, z_rib - 0.03, z_rib + 0.03, 1)
    for z_girt in PLATFORM_LEVELS_Z + [91.5]:
        bm_add_box_minmax(bm_n, -56.5, 56.5, 46.39, 46.55, z_girt - 0.12, z_girt + 0.12, 1)
    finalize_mesh_obj("Int_Wall_White_N", bm_n, wall_mats, col, parent=root)

    # Pared Interior Sur (-Y = -46.55 m) respetando huecos de los 2 portones gigantes y MCC (|X|<=18.5, Z∈[86,92])
    bm_s = bmesh.new()
    for xa, xb in ((-56.6, -37.0), (-19.0, 19.0), (37.0, 56.6)):
        if xa == -19.0:
            bm_add_box_minmax(bm_s, xa, xb, -46.77, -46.55, 0.0, 86.0, 0)
            bm_add_box_minmax(bm_s, -19.0, -18.5, -46.77, -46.55, 86.0, 92.0, 0)
            bm_add_box_minmax(bm_s,  18.5,  19.0, -46.77, -46.55, 86.0, 92.0, 0)
            bm_add_box_minmax(bm_s, xa, xb, -46.77, -46.55, 92.0, 96.0, 0)
            for z_rib in [i * 2.4 for i in range(1, 40)]:
                if 86.0 <= z_rib <= 92.0:
                    continue
                bm_add_box_minmax(bm_s, xa + 0.1, xb - 0.1, -46.55, -46.51, z_rib - 0.03, z_rib + 0.03, 1)
            for z_girt in PLATFORM_LEVELS_Z + [91.5]:
                if 86.0 <= z_girt <= 92.0:
                    continue
                bm_add_box_minmax(bm_s, xa + 0.1, xb - 0.1, -46.55, -46.39, z_girt - 0.12, z_girt + 0.12, 1)
        else:
            bm_add_box_minmax(bm_s, xa, xb, -46.77, -46.55, 0.0, 96.0, 0)
            for z_rib in [i * 2.4 for i in range(1, 40)]:
                bm_add_box_minmax(bm_s, xa + 0.1, xb - 0.1, -46.55, -46.51, z_rib - 0.03, z_rib + 0.03, 1)
            for z_girt in PLATFORM_LEVELS_Z + [91.5]:
                bm_add_box_minmax(bm_s, xa + 0.1, xb - 0.1, -46.55, -46.39, z_girt - 0.12, z_girt + 0.12, 1)
    finalize_mesh_obj("Int_Wall_White_S", bm_s, wall_mats, col, parent=root)

    # --- 5.3 Franja Superior Translúcida de Policarbonato Azul/Cian (Z = 96.0 -> 106.5 m) ---
    bm = bmesh.new()
    m_list = [mats["polycarbonate_cyan_lightband"], mats["steel_primary_dark_grey"]]
    z_bot, z_top = 96.0, 106.5

    # Paneles translúcidos perimetrales W, E, N, S
    bm_add_box_minmax(bm, -56.75, -56.55, -46.6, 46.6, z_bot, z_top, 0)
    bm_add_box_minmax(bm,  56.55,  56.75, -46.6, 46.6, z_bot, z_top, 0)
    bm_add_box_minmax(bm, -56.6,   56.6,   46.55, 46.75, z_bot, z_top, 0)
    bm_add_box_minmax(bm, -56.6,   56.6,  -46.75, -46.55, z_bot, z_top, 0)
    # Montantes de lucernario sobre los dinteles de ambos portones (Z = 88.0 -> 96.0 m)
    for xa, xb in ((-37.0, -19.0), (19.0, 37.0)):
        bm_add_box_minmax(bm, xa, xb, -46.72, -46.54, 88.0, 96.0, 0)

    # Travesaños horizontales oscuros
    for zm in (96.0, 99.5, 103.0, 106.5):
        bm_add_box_minmax(bm, -56.8, -56.45, -46.6, 46.6, zm - 0.12, zm + 0.12, 1)
        bm_add_box_minmax(bm,  56.45,  56.8, -46.6, 46.6, zm - 0.12, zm + 0.12, 1)
        bm_add_box_minmax(bm, -56.6,  56.6,   46.45, 46.8, zm - 0.12, zm + 0.12, 1)
        bm_add_box_minmax(bm, -56.6,  56.6,  -46.8, -46.45, zm - 0.12, zm + 0.12, 1)

    # Montantes verticales cada 3.5 m
    for ym in [y for y in range(-45, 46, 3)]:
        bm_add_box_minmax(bm, -56.8, -56.45, ym - 0.08, ym + 0.08, z_bot, z_top, 1)
        bm_add_box_minmax(bm,  56.45,  56.8, ym - 0.08, ym + 0.08, z_bot, z_top, 1)
    for xm in [x for x in range(-54, 55, 3)]:
        bm_add_box_minmax(bm, xm - 0.08, xm + 0.08,  46.45,  46.8, z_bot, z_top, 1)
        z_start = 88.0 if (-37.0 <= xm <= -19.0 or 19.0 <= xm <= 37.0) else z_bot
        bm_add_box_minmax(bm, xm - 0.08, xm + 0.08, -46.8, -46.45, z_start, z_top, 1)

    finalize_mesh_obj("Int_Upper_Polycarbonate_Lightband", bm, m_list, col, parent=root)


# ==============================================================================
# 6. COLECCIÓN 03: ESTRUCTURA METÁLICA PRIMARIA (COLUMNAS BLANCAS, CRUCES, CERCHAS)
# ==============================================================================

def build_primary_steel_structure(root, col, mats):
    # --- 6.1 Columnas Primarias en Acero Blanco + Placas Base (SIN vigas negras en corredores) ---
    bm = bmesh.new()
    m_list = [mats["steel_workcell_white"], mats["steel_deck_galvanized"]]

    # En las fotos reales (Gigabay1/2/3), la estructura metálica interior es BLANCA y los
    # frentes de las celdas hacia el corredor quedan 100% despejados (sin vigas horizontales
    # atravesando el frente de las celdas por debajo de la viga carrilera a Z = 91.5 m).
    for gx in GRID_X:
        is_perimeter = gx in (-56.1, 56.1)
        col_sz = 0.95 if is_perimeter else 0.68
        for gy in GRID_Y:
            bm_add_h_column(bm, gx, gy, 0.22, 107.0, size_xy=col_sz, flange_t=0.14, web_t=0.16, mat_idx=0)
            # Placa base atornillada sobre Z = 0.0
            bm_add_box_minmax(bm, gx - 0.65, gx + 0.65, gy - 0.65, gy + 0.65, 0.0, 0.22, 1)
            # Ménsulas blancas para vigas carrileras en los bordes de corredores (Z = 91.5..92.8)
            if not is_perimeter:
                bm_add_box_minmax(bm, gx - 0.72, gx + 0.72, gy - 0.48, gy + 0.48, 91.5, 92.8, 0)

    # Vigas longitudinales SOLO en perímetro exterior W/E (junto a paneles blancos) y en cotas altas
    # (Z = 91.5 m bajo carrileras y Z = 106.5 m en cubierta). NINGUNA viga horizontal bloqueando
    # los frentes de las celdas a lo largo de los corredores.
    perim_tie_levels = [7.5, 21.5, 35.5, 49.5, 63.5, 77.5, 91.5, 106.5]
    for gx in (-56.1, 56.1):
        for zt in perim_tie_levels:
            bm_add_box_minmax(bm, gx - 0.24, gx + 0.24, -43.5, 43.5, zt - 0.38, zt + 0.12, 0)

    # En los bordes de corredor solo se colocan vigas longitudinales en la coronación superior
    for gx in (-37.0, -19.0, 19.0, 37.0):
        for zt in (91.5, 106.5):
            bm_add_box_minmax(bm, gx - 0.26, gx + 0.26, -43.5, 43.5, zt - 0.42, zt + 0.14, 0)

    # Vigas transversales en fachadas N/S (acero blanco; M0.6: eleva tramo Y=-43.5 |X|<=18.5 en zt=91.5 a Z=[92.20,92.70])
    for zt in perim_tie_levels:
        if zt >= 88.0:
            bm_add_box_minmax(bm, -56.1, 56.1, 43.25, 43.75, zt - 0.38, zt + 0.12, 0)
            if abs(zt - 91.5) < 0.05:
                bm_add_box_minmax(bm, -56.1, -18.5, -43.75, -43.25, zt - 0.38, zt + 0.12, 0)
                bm_add_box_minmax(bm, -18.5,  18.5, -43.75, -43.25, 92.20, 92.70, 0)
                bm_add_box_minmax(bm,  18.5,  56.1, -43.75, -43.25, zt - 0.38, zt + 0.12, 0)
            else:
                bm_add_box_minmax(bm, -56.1, 56.1, -43.75, -43.25, zt - 0.38, zt + 0.12, 0)
        else:
            for xa, xb in ((-56.1, -37.0), (-19.0, 19.0), (37.0, 56.1)):
                bm_add_box_minmax(bm, xa, xb,  43.25,  43.75, zt - 0.38, zt + 0.12, 0)
                bm_add_box_minmax(bm, xa, xb, -43.75, -43.25, zt - 0.38, zt + 0.12, 0)

    finalize_mesh_obj("Struct_Primary_Columns_White_42x", bm, m_list, col, parent=root)

    # --- 6.2 Arriostramientos Diagonales Perimetrales y de Cubierta (en acero blanco) ---
    bm = bmesh.new()
    m_list = [mats["steel_workcell_white"]]
    bracing_z = [0.5, 14.5, 28.5, 42.5, 56.5, 70.5, 84.5, 94.0]

    # Arriostramientos en paredes laterales Oeste y Este (bays alternos)
    for gx in (-56.1, 56.1):
        for i in range(len(GRID_Y) - 1):
            if i in (0, 2, 3, 5):  # Deja huecos limpios donde están escaleras/ascensores
                y0, y1 = GRID_Y[i], GRID_Y[i + 1]
                ym = 0.5 * (y0 + y1)
                for k in range(len(bracing_z) - 1):
                    za, zb = bracing_z[k], bracing_z[k + 1]
                    if k % 2 == 0:
                        bm_add_beam(bm, (gx, y0, za), (gx, ym, zb), 0.34, 0.34, 0)
                        bm_add_beam(bm, (gx, y1, za), (gx, ym, zb), 0.34, 0.34, 0)
                    else:
                        bm_add_beam(bm, (gx, y0, za), (gx, y1, zb), 0.30, 0.30, 0)
                        bm_add_beam(bm, (gx, y1, za), (gx, y0, zb), 0.30, 0.30, 0)

    # Rigidez superior bajo las vigas carrileras (Z = 84.5 -> 92.5, acero blanco)
    for gx in (-37.0, -19.0, 19.0, 37.0):
        for i in range(len(GRID_Y) - 1):
            y0, y1 = GRID_Y[i], GRID_Y[i + 1]
            ym = 0.5 * (y0 + y1)
            bm_add_beam(bm, (gx, y0, 84.5), (gx, ym, 92.5), 0.30, 0.30, 0)
            bm_add_beam(bm, (gx, y1, 84.5), (gx, ym, 92.5), 0.30, 0.30, 0)

    # Arriostramientos en pórticos frontales/traseros (fuera de los corredores de 18 m y despejando MCC gy=-43.5 |X|<=18.5 nivel superior)
    for gy in (-43.5, 43.5):
        for xa, xb in ((-56.1, -37.0), (-19.0, 0.0), (0.0, 19.0), (37.0, 56.1)):
            xm = 0.5 * (xa + xb)
            for k in range(len(bracing_z) - 1):
                za, zb = bracing_z[k], bracing_z[k + 1]
                if gy == -43.5 and k == len(bracing_z) - 2 and xa >= -19.05 and xb <= 19.05:
                    continue
                bm_add_beam(bm, (xa, gy, za), (xm, gy, zb), 0.32, 0.32, 0)
                bm_add_beam(bm, (xb, gy, za), (xm, gy, zb), 0.32, 0.32, 0)

    finalize_mesh_obj("Struct_Perimeter_And_Corridor_Bracing", bm, m_list, col, parent=root)

    # --- 6.3 9 Cerchas Espaciales Metálicas de Cubierta (Pratt-Warren, canto 7.8 m) ---
    bm = bmesh.new()
    m_list = [mats["steel_workcell_white"]]
    truss_ys = [-43.5, -32.6, -21.75, -10.9, 0.0, 10.9, 21.75, 32.6, 43.5]
    z_bot, z_top = 106.5, 114.3
    x_min, x_max = -56.2, 56.2
    n_panels = 16
    dx = (x_max - x_min) / n_panels

    for ty in truss_ys:
        # Cordón inferior y superior
        bm_add_box_minmax(bm, x_min, x_max, ty - 0.35, ty + 0.35, z_bot - 0.35, z_bot + 0.35, 0)
        bm_add_box_minmax(bm, x_min, x_max, ty - 0.35, ty + 0.35, z_top - 0.35, z_top + 0.35, 0)
        # Montantes verticales y diagonales Warren
        for i in range(n_panels + 1):
            xp = x_min + i * dx
            bm_add_box_minmax(bm, xp - 0.20, xp + 0.20, ty - 0.20, ty + 0.20, z_bot, z_top, 0)
            if i < n_panels:
                xn = xp + dx
                if i % 2 == 0:
                    bm_add_beam(bm, (xp, ty, z_bot), (xn, ty, z_top), 0.36, 0.36, 0)
                else:
                    bm_add_beam(bm, (xp, ty, z_top), (xn, ty, z_bot), 0.36, 0.36, 0)

    # Correas longitudinales secundarias (purlins) a nivel de cubierta y cordón inferior
    for i in range(1, n_panels):
        xp = x_min + i * dx
        bm_add_box_minmax(bm, xp - 0.16, xp + 0.16, -45.5, 45.5, z_top - 0.28, z_top + 0.10, 0)
        if i % 2 == 0:
            bm_add_box_minmax(bm, xp - 0.14, xp + 0.14, -43.5, 43.5, z_bot - 0.18, z_bot + 0.18, 0)

    finalize_mesh_obj("Struct_Roof_Trusses_9x", bm, m_list, col, parent=root)

    # --- 6.4 Techo Interior Continuo de Chapa Metálica Grecada ---
    bm = bmesh.new()
    m_list = [mats["steel_deck_galvanized"], mats["steel_primary_dark_grey"]]
    # Plancha base techo
    bm_add_box_minmax(bm, -56.9, 56.9, -46.9, 46.9, 114.65, 114.95, 0)
    # Nervios longitudinales visibles desde abajo (fiel a gigabay3.jpg)
    for rx in [x * 2.0 for x in range(-28, 29)]:
        bm_add_box_minmax(bm, rx - 0.18, rx + 0.18, -46.5, 46.5, 114.42, 114.66, 0)
    finalize_mesh_obj("Struct_Interior_Roof_Deck", bm, m_list, col, parent=root)


# ==============================================================================
# 7. COLECCIÓN 04: 24 CELDAS DE TRABAJO VERTICALES (INSTANCIADAS, CERO VEHÍCULOS)
# ==============================================================================

def create_workcell_templates(mats):
    """
    Construye la malla maestra compartida para las 24 celdas de trabajo ABIERTAS
    (fiel a Gigabay1.jpg y gigabay3.jpg: bahías rectangulares en U con plataformas
    laterales y traseras en los 12 niveles, frente 100% abierto hacia el corredor,
    sin anillos circulares cerrados bloqueando la entrada de las celdas vacías).

    Coordenadas locales de celda:
      +X_local apunta hacia el CORREDOR (borde corredor en x = +9.5).
      Eje del futuro vehículo (vacío): (vx = +1.0, vy = 0.0).
      Módulo Y: [-7.25, +7.25].
      Zona posterior libre para espina/pasillo técnico: x < -5.8.
    """
    vx, vy = 1.0, 0.0

    # --- 7.1 Malla Estática de Celda Rectangular Abierta ---
    bm = bmesh.new()
    m_static = [
        mats["steel_workcell_white"],      # 0
        mats["steel_deck_galvanized"],     # 1
        mats["steel_grating_dark"],        # 2
        mats["guardrail_wire_mesh"],       # 3
        mats["steel_primary_dark_grey"],   # 4
        mats["safety_yellow"],             # 5
        mats["led_highbay_emissive"],      # 6
    ]

    # A) Anillo base / pedestal de suelo VACÍO a cota de suelo (Z = 0.0..0.38 m)
    bm_add_arc_slab(bm, vx, vy, 0.0, 0.38, 4.35, 5.15, 0.0, 2.0 * math.pi, segments=24, mat_idx=4)
    for k in range(12):
        ang = k * (2.0 * math.pi / 12.0)
        px = vx + 4.75 * math.cos(ang)
        py = vy + 4.75 * math.sin(ang)
        bm_add_box(bm, (px, py, 0.42), (0.45, 0.45, 0.08), mat_idx=0)
    # Círculo de señalización amarillo de seguridad en el suelo (R = 5.45..5.68)
    bm_add_arc_slab(bm, vx, vy, 0.0, 0.010, 5.45, 5.68, 0.0, 2.0 * math.pi, segments=24, mat_idx=5)

    # B) Subestructura de Columnas Blancas de Celda (Z = 0.0 -> 85.5 m)
    col_coords = [
        (-5.7, -6.9), (-5.7, 6.9),
        (-0.5, -6.9), (-0.5, 6.9),
        ( 4.5, -6.9), ( 4.5, 6.9),
        ( 8.9, -6.9), ( 8.9, 6.9),
    ]
    for cx, cy in col_coords:
        bm_add_box_minmax(bm, cx - 0.25, cx + 0.25, cy - 0.25, cy + 0.25, 0.0, 85.5, 0)

    # C) Arriostramientos diagonales blancos en los laterales y fondo de celda (no bloquean corredor)
    for k in range(len(PLATFORM_LEVELS_Z) - 1):
        za = PLATFORM_LEVELS_Z[k]
        zb = PLATFORM_LEVELS_Z[k + 1]
        if k % 2 == 0:
            for sy in (-6.9, 6.9):
                bm_add_beam(bm, (-5.7, sy, za), (-0.5, sy, zb), 0.22, 0.22, 0)
                bm_add_beam(bm, (-0.5, sy, za), (-5.7, sy, zb), 0.22, 0.22, 0)
            bm_add_beam(bm, (-5.7, -6.9, za), (-5.7, 0.0, zb), 0.24, 0.24, 0)
            bm_add_beam(bm, (-5.7,  6.9, za), (-5.7, 0.0, zb), 0.24, 0.24, 0)

    # D) 12 Niveles de Plataformas Rectangulares Abiertas en U + Vigas Blancas + Chapa Grecada + Barandillas
    for idx_lv, zl in enumerate(PLATFORM_LEVELS_Z):
        # Vigas blancas perimetrales del nivel (canto 0.55 m bajo el forjado)
        bm_add_box_minmax(bm, -5.8,  9.0, -7.05, -6.70, zl - 0.68, zl - 0.16, 0)
        bm_add_box_minmax(bm, -5.8,  9.0,  6.70,  7.05, zl - 0.68, zl - 0.16, 0)
        bm_add_box_minmax(bm, -5.9, -5.5, -7.05,  7.05, zl - 0.68, zl - 0.16, 0)
        # Viga blanca transversal borde interior galería trasera (x = -3.75)
        bm_add_box_minmax(bm, -3.92, -3.62, -4.95, 4.95, zl - 0.56, zl - 0.16, 0)
        # Viguetas transversales bajo alas laterales
        for bx in (-3.6, 1.0, 4.5, 8.85):
            bm_add_box_minmax(bm, bx - 0.15, bx + 0.15, -6.8, -4.85, zl - 0.52, zl - 0.16, 0)
            bm_add_box_minmax(bm, bx - 0.15, bx + 0.15,  4.85,  6.8, zl - 0.52, zl - 0.16, 0)
        # Frentes de corredor (viga blanca continua solo en alas laterales, dejando paso al hueco)
        bm_add_box_minmax(bm, 8.70, 9.05, -7.05, -4.85, zl - 0.65, zl - 0.15, 0)
        bm_add_box_minmax(bm, 8.70, 9.05,  4.85,  7.05, zl - 0.65, zl - 0.15, 0)

        # Forjado compuesto: cara inferior chapa grecada galvanizada + cara superior rejilla oscura
        # 1) Galería trasera rectangular (x in [-5.8, -3.75], y in [-7.0, +7.0])
        bm_add_box_minmax(bm, -5.8, -3.75, -7.0, 7.0, zl - 0.24, zl - 0.08, 1)
        bm_add_box_minmax(bm, -5.8, -3.75, -7.0, 7.0, zl - 0.08, zl,        2)
        # 2) Dos alas laterales de servicio rodeando el hueco abierto rectangular (x in [-3.75, +9.0])
        for y0, y1 in ((-7.0, -4.85), (4.85, 7.0)):
            bm_add_box_minmax(bm, -3.75, 9.0, y0, y1, zl - 0.24, zl - 0.08, 1)
            bm_add_box_minmax(bm, -3.75, 9.0, y0, y1, zl - 0.08, zl,        2)

        # Barandillas industriales (malla oscura semi-transparente + pasamanos + rodapié)
        # a) Borde frontal hacia el corredor en ambas alas laterales
        for y0, y1 in ((-7.0, -4.85), (4.85, 7.0)):
            bm_add_box_minmax(bm, 8.92, 9.00, y0, y1, zl, zl + 0.16, 4)         # Rodapié
            bm_add_box_minmax(bm, 8.93, 8.99, y0, y1, zl + 0.16, zl + 1.12, 3)  # Malla
            bm_add_box_minmax(bm, 8.91, 9.01, y0, y1, zl + 1.10, zl + 1.17, 4)  # Pasamanos
        # b) Bordes interiores de las alas laterales mirando al pozo rectangular abierto
        for sy in (-4.88, 4.88):
            bm_add_box_minmax(bm, -3.75, 8.95, sy - 0.04, sy + 0.04, zl, zl + 0.15, 4)
            bm_add_box_minmax(bm, -3.75, 8.95, sy - 0.03, sy + 0.03, zl + 0.15, zl + 1.12, 3)
            bm_add_box_minmax(bm, -3.75, 8.95, sy - 0.05, sy + 0.05, zl + 1.10, zl + 1.17, 4)
            for px in (-3.75, -0.4, 2.7, 5.8, 8.9):
                bm_add_box_minmax(bm, px - 0.04, px + 0.04, sy - 0.05, sy + 0.05, zl, zl + 1.15, 4)
        # c) Barandilla recta en el borde de la galería trasera (x = -3.75, y in [-4.88, +4.88])
        bm_add_box_minmax(bm, -3.79, -3.71, -4.88, 4.88, zl, zl + 0.15, 4)
        bm_add_box_minmax(bm, -3.78, -3.72, -4.88, 4.88, zl + 0.15, zl + 1.12, 3)
        bm_add_box_minmax(bm, -3.80, -3.70, -4.88, 4.88, zl + 1.10, zl + 1.17, 4)
        for py in (-2.4, 0.0, 2.4):
            bm_add_box_minmax(bm, -3.80, -3.70, py - 0.04, py + 0.04, zl, zl + 1.15, 4)

        # Tiras LED lineales estancas bajo el borde frontal cada 2 niveles
        if idx_lv % 2 == 0:
            for ly in (-5.9, 5.9):
                bm_add_box_minmax(bm, 7.2, 8.4, ly - 0.10, ly + 0.10, zl - 0.34, zl - 0.25, 6)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    static_mesh = bpy.data.meshes.new("WorkCell_Static_Mesh")
    bm.to_mesh(static_mesh)
    bm.free()
    for m in m_static:
        static_mesh.materials.append(m)

    return static_mesh


def build_work_cells_24x(root, col, mats):
    static_mesh = create_workcell_templates(mats)

    rows_cfg = [
        ("Row_W_6x",  "W",  -46.5, 0.0),
        ("Row_CW_6x", "CW",  -9.5, math.pi),
        ("Row_CE_6x", "CE",   9.5, 0.0),
        ("Row_E_6x",  "E",   46.5, math.pi),
    ]

    for sub_name, prefix, rx, rot_z in rows_cfg:
        sub_col = get_or_create_collection(sub_name, parent=col)
        for j, ry in enumerate(CELL_Y_CENTERS, start=1):
            cell_id = f"{prefix}{j}"
            obj = bpy.data.objects.new(f"WorkCell_{cell_id}", static_mesh)
            obj.location = (rx, ry, 0.0)
            obj.rotation_euler = (0.0, 0.0, rot_z)
            obj.parent = root
            sub_col.objects.link(obj)


# ==============================================================================
# 8. COLECCIÓN 05: PUENTES GRÚA DE 400 TONELADAS (DOBLE JÁCENA + GANCHO BLANCO)
# ==============================================================================

def build_overhead_cranes_400t(root, col, mats):
    # --- 8.1 4 Vigas Carrileras Pesadas + Raíles + Pasarela de Mantenimiento (Z = 94.0 m) ---
    bm = bmesh.new()
    m_list = [mats["steel_workcell_white"], mats["crane_hook_forged_steel"], mats["safety_yellow"]]
    for rx in (-37.0, -19.0, 19.0, 37.0):
        # Viga cajón carrilera (93 m de largo, Z = 92.8 -> 95.2)
        bm_add_box_minmax(bm, rx - 0.55, rx + 0.55, -46.5, 46.5, 92.8, 95.2, 0)
        # Carril superior mecanizado (Z = 95.2 -> 95.45)
        bm_add_box_minmax(bm, rx - 0.11, rx + 0.11, -46.5, 46.5, 95.2, 95.45, 1)
        # Pasarela lateral de inspección en las carrileras exteriores
        if rx in (-37.0, 37.0):
            s = -1.0 if rx < 0 else 1.0
            px0 = min(rx + s * 0.55, rx + s * 1.55)
            px1 = max(rx + s * 0.55, rx + s * 1.55)
            bm_add_box_minmax(bm, px0, px1, -45.5, 45.5, 94.8, 95.0, 0)
            bx = rx + s * 1.52
            bm_add_box_minmax(bm, bx - 0.04, bx + 0.04, -45.5, 45.5, 96.0, 96.08, 2)
    finalize_mesh_obj("Crane_Runway_Girders_4x", bm, m_list, col, parent=root)

    # --- 8.2 Malla Maestra del Puente Grúa de Doble Jácena (400 t) ---
    # Origen en (corridor_center_x, y_pos, rail_top_z = 95.45)
    bm = bmesh.new()
    m_bridge = [mats["crane_structure_white"], mats["safety_yellow"], mats["crane_hook_forged_steel"], mats["steel_grating_dark"]]
    # 2 Jácenas principales tipo cajón (18.8 m luz, separadas 4.4 m en Y)
    for dy in (-2.2, 2.2):
        bm_add_box_minmax(bm, -9.4, 9.4, dy - 0.62, dy + 0.62, 0.20, 3.00, 0)
        # Raíl del trolley sobre cada jácena
        bm_add_box_minmax(bm, -8.5, 8.5, dy - 0.10, dy + 0.10, 3.00, 3.16, 2)
        # Pasarela superior de servicio + barandilla amarilla
        s = -1.0 if dy < 0 else 1.0
        wy0 = min(dy + s * 0.62, dy + s * 1.45)
        wy1 = max(dy + s * 0.62, dy + s * 1.45)
        bm_add_box_minmax(bm, -8.4, 8.4, wy0, wy1, 2.88, 3.00, 3)
        ry = dy + s * 1.42
        bm_add_box_minmax(bm, -8.4, 8.4, ry - 0.04, ry + 0.04, 4.05, 4.13, 1)
        bm_add_box_minmax(bm, -8.4, 8.4, ry - 0.03, ry + 0.03, 3.55, 3.61, 1)
        for px in range(-8, 9, 2):
            bm_add_box_minmax(bm, px - 0.04, px + 0.04, ry - 0.04, ry + 0.04, 3.00, 4.10, 1)
    # Testeros extremos (end-trucks) + 8 ruedas de acero + topes amarillos
    for sx in (-9.0, 9.0):
        bm_add_box_minmax(bm, sx - 0.60, sx + 0.60, -4.1, 4.1, 0.25, 1.85, 0)
        bm_add_box_minmax(bm, sx - 0.64, sx + 0.64, -4.25, -3.95, 0.35, 1.75, 1)
        bm_add_box_minmax(bm, sx - 0.64, sx + 0.64,  3.95,  4.25, 0.35, 1.75, 1)
        for wy in (-3.3, -1.6, 1.6, 3.3):
            bm_add_cylinder(bm, (sx, wy, 0.42), 0.42, 0.35, segments=12, mat_idx=2, axis='X')

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bridge_mesh = bpy.data.meshes.new("Crane_Bridge_400t_Mesh")
    bm.to_mesh(bridge_mesh)
    bm.free()
    for m in m_bridge:
        bridge_mesh.materials.append(m)

    # --- 8.3 Malla Maestra del Trolley / Carro Polipasto de 400 t ---
    bm = bmesh.new()
    m_trolley = [mats["crane_structure_white"], mats["steel_primary_dark_grey"], mats["crane_hook_forged_steel"], mats["safety_yellow"]]
    # Bastidor principal del carro (apoya sobre los raíles en Z_local = 0.0)
    bm_add_box_minmax(bm, -2.6, 2.6, -2.7, 2.7, 0.15, 0.95, 1)
    # 4 ruedas de trolley
    for tx in (-2.0, 2.0):
        for ty in (-2.2, 2.2):
            bm_add_cylinder(bm, (tx, ty, 0.25), 0.25, 0.26, segments=10, mat_idx=2, axis='Y')
    # 2 grandes tambores acanalados de cable (Ø 1.5 m)
    for ty in (-1.1, 1.1):
        bm_add_cylinder(bm, (0.0, ty, 1.85), 0.78, 3.6, segments=16, mat_idx=2, axis='X')
    # Motores eléctricos, reductoras y armario de control
    bm_add_box_minmax(bm, -2.5, -1.8, -2.3, 2.3, 0.95, 2.75, 0)
    bm_add_box_minmax(bm,  1.8,  2.5, -2.3, 2.3, 0.95, 2.75, 0)
    bm_add_box_minmax(bm, -1.6,  1.6, -2.6, -1.9, 0.95, 3.10, 0)
    bm_add_box_minmax(bm, -2.65, 2.65, -2.75, 2.75, 0.18, 0.45, 3)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    trolley_mesh = bpy.data.meshes.new("Crane_Trolley_400t_Mesh")
    bm.to_mesh(trolley_mesh)
    bm.free()
    for m in m_trolley:
        trolley_mesh.materials.append(m)

    # --- 8.4 Bloque de Gancho Cuádruple BLANCO (separado de cables) + Malla Unitaria de 16 Cables ---
    # Fiel a gigabay3.jpg: carcasa blanca masiva, poleas visibles y gancho doble forjado oscuro.
    # Los 16 cables se modelan como malla independiente (Z_local de 0.0 a -1.0) escalada dinámicamente
    # por un Driver ligado a la altura del gancho para que se estiren/recojan automáticamente.
    bm_h = bmesh.new()
    m_hook = [mats["crane_structure_white"], mats["crane_hook_forged_steel"], mats["steel_primary_dark_grey"]]
    # Origen en el centro del bloque de gancho (Z_local = 0.0; tope poleas en Z_local = +1.45)
    bm_add_box_minmax(bm_h, -1.65, -0.45, -1.05, 1.05, -0.50, 1.55, 0)
    bm_add_box_minmax(bm_h,  0.45,  1.65, -1.05, 1.05, -0.50, 1.55, 0)
    bm_add_box_minmax(bm_h, -0.55,  0.55, -0.80, 0.80, -0.80, 1.25, 0)
    for hx in (-1.05, 1.05):
        bm_add_cylinder(bm_h, (hx, 0.0, 1.40), 0.72, 1.20, segments=14, mat_idx=0, axis='X')
        bm_add_cylinder(bm_h, (hx, 0.0, 1.40), 0.25, 1.45, segments=10, mat_idx=1, axis='X')
    bm_add_box_minmax(bm_h, -1.25, 1.25, -0.45, 0.45, -1.15, -0.65, 2)
    bm_add_cylinder(bm_h, (0.0, 0.0, -1.55), 0.26, 0.85, segments=10, mat_idx=1)
    # Gancho doble tipo ramshorn (cuerno de carnero de 400 t) en acero forjado oscuro
    bm_add_box_minmax(bm_h, -0.40, 0.40, -0.25, 0.25, -2.55, -1.85, 1)
    bm_add_beam(bm_h, (-0.30, 0.0, -2.45), (-1.25, 0.0, -2.20), 0.36, 0.34, 1)
    bm_add_beam(bm_h, (-1.25, 0.0, -2.20), (-1.45, 0.0, -1.65), 0.28, 0.28, 1)
    bm_add_beam(bm_h, ( 0.30, 0.0, -2.45), ( 1.25, 0.0, -2.20), 0.36, 0.34, 1)
    bm_add_beam(bm_h, ( 1.25, 0.0, -2.20), ( 1.45, 0.0, -1.65), 0.28, 0.28, 1)

    bmesh.ops.recalc_face_normals(bm_h, faces=bm_h.faces)
    hook_mesh = bpy.data.meshes.new("Crane_Hook_400t_Mesh")
    bm_h.to_mesh(hook_mesh)
    bm_h.free()
    for m in m_hook:
        hook_mesh.materials.append(m)

    # Malla unitaria de los 16 cables (Z_local de 0.0 en tambor hasta -1.0 hacia abajo)
    bm_c = bmesh.new()
    for cx in (-1.35, -0.75, 0.75, 1.35):
        for cy in (-0.60, -0.20, 0.20, 0.60):
            bm_add_cylinder(bm_c, (cx, cy, -0.5), 0.032, 1.0, segments=6, mat_idx=0)
    bmesh.ops.recalc_face_normals(bm_c, faces=bm_c.faces)
    cables_mesh = bpy.data.meshes.new("Crane_Cables_400t_Unit_Mesh")
    bm_c.to_mesh(cables_mesh)
    bm_c.free()
    cables_mesh.materials.append(mats["crane_hook_forged_steel"])

    def add_limit_loc(obj, xmin, xmax, ymin, ymax, zmin, zmax):
        c = obj.constraints.new(type='LIMIT_LOCATION')
        c.owner_space = 'LOCAL'
        c.use_transform_limit = True
        c.use_min_x = c.use_max_x = True
        c.use_min_y = c.use_max_y = True
        c.use_min_z = c.use_max_z = True
        c.min_x, c.max_x = xmin, xmax
        c.min_y, c.max_y = ymin, ymax
        c.min_z, c.max_z = zmin, zmax
        return c

    def spawn_rigged_crane(suffix, corridor_x, init_y, init_hook_world_z):
        # 1) Puente Grúa (se desplaza libremente en Y a lo largo del corredor: -41.5 .. +41.5 m)
        bridge = bpy.data.objects.new(f"Crane_Bridge_400t_{suffix}", bridge_mesh)
        bridge.location = (corridor_x, init_y, 95.45)
        bridge.parent = root
        bridge.lock_location = (True, False, True)
        bridge.lock_rotation = (True, True, True)
        bridge.lock_scale = (True, True, True)
        add_limit_loc(bridge, corridor_x, corridor_x, -41.5, 41.5, 95.45, 95.45)
        col.objects.link(bridge)

        # 2) Trolley / Carro (se desplaza en X transversal sobre el puente: -6.0 .. +6.0 m)
        trolley = bpy.data.objects.new(f"Crane_Trolley_400t_{suffix}", trolley_mesh)
        trolley.location = (0.0, 0.0, 3.16)
        trolley.parent = bridge
        trolley.lock_location = (False, True, True)
        trolley.lock_rotation = (True, True, True)
        trolley.lock_scale = (True, True, True)
        add_limit_loc(trolley, -6.0, 6.0, 0.0, 0.0, 3.16, 3.16)
        col.objects.link(trolley)

        # 3) Bloque de Gancho (sube y baja en Z local: -95.0 .. -5.5 m => Z_world 3.6 .. 93.1 m)
        hook_z_local = init_hook_world_z - (95.45 + 3.16)
        hook = bpy.data.objects.new(f"Crane_Hook_400t_{suffix}", hook_mesh)
        hook.location = (0.0, 0.0, hook_z_local)
        hook.parent = trolley
        hook.lock_location = (True, True, False)
        hook.lock_rotation = (True, True, True)
        hook.lock_scale = (True, True, True)
        add_limit_loc(hook, 0.0, 0.0, 0.0, 0.0, -95.0, -5.5)
        col.objects.link(hook)

        # 4) 16 Cables Dinámicos (anclados al tambor en Z_local=1.85, escalados en Z con Driver)
        cables = bpy.data.objects.new(f"Crane_Cables_400t_{suffix}", cables_mesh)
        cables.location = (0.0, 0.0, 1.85)
        cables.scale = (1.0, 1.0, 0.40 - hook_z_local)
        cables.parent = trolley
        cables.lock_location = (True, True, True)
        cables.lock_rotation = (True, True, True)
        cables.lock_scale = (True, True, False)
        col.objects.link(cables)

        # Driver puro aritmético (seguro sin requerir Auto-Run Python Scripts):
        # Distancia tambor (+1.85) -> tope poleas gancho (hz + 1.45) = 0.40 - hz
        fcurve = cables.driver_add("scale", 2)
        drv = fcurve.driver
        drv.type = 'SCRIPTED'
        drv.expression = "0.40 - hz"
        var = drv.variables.new()
        var.name = "hz"
        var.type = 'TRANSFORMS'
        tgt = var.targets[0]
        tgt.id = hook
        tgt.transform_type = 'LOC_Z'
        tgt.transform_space = 'LOCAL_SPACE'

    # Instanciar ambas grúas articuladas con topes y cables dinámicos
    spawn_rigged_crane("W", -28.0, -10.0, 62.0)
    spawn_rigged_crane("E",  28.0,  14.0, 76.0)


# ==============================================================================
# 9. COLECCIÓN 06: NÚCLEOS DE ASCENSORES, ESCALERAS ZIG-ZAG Y LUMINARIAS LED
# ==============================================================================

def build_cores_stairs_and_lighting(root, col, mats):
    # --- 9.1 4 Núcleos Sellados de Ascensores + Puertas en los 13 Niveles ---
    bm = bmesh.new()
    m_list = [mats["elevator_core_cladding"], mats["steel_primary_dark_grey"], mats["steel_grating_dark"]]
    elev_specs = [
        (  0.0, -29.0, 5.2, 5.2, "both_x"),
        (  0.0,  29.0, 5.2, 5.2, "both_x"),
        (-54.1,   0.0, 3.8, 5.2, "pos_x"),
        ( 54.1,   0.0, 3.8, 5.2, "neg_x"),
    ]
    door_levels = [0.0] + PLATFORM_LEVELS_Z

    for ex, ey, sx, sy, door_side in elev_specs:
        hx, hy = sx * 0.5, sy * 0.5
        # Caja sellada principal (Z = 0 -> 92 m) + cuarto de máquinas (Z = 92 -> 96 m)
        bm_add_box_minmax(bm, ex - hx, ex + hx, ey - hy, ey + hy, 0.0, 92.0, 0)
        bm_add_box_minmax(bm, ex - hx - 0.15, ex + hx + 0.15, ey - hy - 0.15, ey + hy + 0.15, 92.0, 96.0, 1)
        # Bastidores verticales de esquina
        for dx in (-hx, hx):
            for dy in (-hy, hy):
                bm_add_box_minmax(bm, ex + dx - 0.16, ex + dx + 0.16, ey + dy - 0.16, ey + dy + 0.16, 0.0, 92.2, 1)
        # Franjas horizontales de planta + puertas metálicas dobles en cada nivel
        for zl in door_levels:
            bm_add_box_minmax(bm, ex - hx - 0.06, ex + hx + 0.06, ey - hy - 0.06, ey + hy + 0.06, zl - 0.14, zl + 0.08, 1)
            sides = (-1, 1) if door_side == "both_x" else ((1,) if door_side == "pos_x" else (-1,))
            for s in sides:
                dx_door = ex + s * (hx + 0.03)
                bm_add_box_minmax(bm, dx_door - 0.05, dx_door + 0.05, ey - 1.25, ey + 1.25, zl, zl + 2.80, 1)
                # Pasarela puente conectando la puerta del ascensor con las celdas adyacentes
                if zl > 0.1:
                    if door_side == "both_x":
                        bx0 = min(ex + s * hx, s * 3.7)
                        bx1 = max(ex + s * hx, s * 3.7)
                    elif door_side == "pos_x":
                        bx0, bx1 = -52.25, -51.80
                    else:
                        bx0, bx1 = 51.80, 52.25
                    bm_add_box_minmax(bm, bx0, bx1, ey - 2.2, ey + 2.2, zl - 0.18, zl, 2)
        # M0.6: South core (0, -29) -> -Y door at Z=86.0 m + sealed 3.0 x 0.44 m vestibule to Y=-32.20
        if abs(ex) < 0.1 and abs(ey - (-29.0)) < 0.1:
            # -Y door leaf frame at Z=86.0..88.8 m
            bm_add_box_minmax(bm, -1.25, 1.25, -31.68, -31.58, 86.0, 88.8, 1)
            # Sealed vestibule walls X∈[-1.5,+1.5], Y∈[-32.20,-31.76] (0.44 m deep), Z∈[86.0,89.0]
            bm_add_box_minmax(bm, -1.50, -1.32, -32.20, -31.76, 86.0, 89.0, 0)
            bm_add_box_minmax(bm,  1.32,  1.50, -32.20, -31.76, 86.0, 89.0, 0)
            bm_add_box_minmax(bm, -1.50,  1.50, -32.20, -31.76, 88.82, 89.0, 0)
            bm_add_box_minmax(bm, -1.50,  1.50, -32.20, -31.76, 85.85, 86.0, 2)

    finalize_mesh_obj("Elevator_Cores_Sealed_4x", bm, m_list, col, parent=root)

    # --- 9.2 4 Torres de Escaleras Metálicas en Zig-Zag (Z = 0.0 -> 84.5 m) ---
    bm = bmesh.new()
    m_list = [mats["steel_primary_dark_grey"], mats["steel_grating_dark"], mats["guardrail_wire_mesh"]]
    stair_specs = [
        (  0.0, -14.5, 4.0, 7.2),
        (  0.0,  14.5, 4.0, 7.2),
        (-54.1, -29.0, 3.6, 7.2),
        ( 54.1,  29.0, 3.6, 7.2),
    ]
    all_levels = [0.0] + PLATFORM_LEVELS_Z

    for sx_c, sy_c, tw, tl in stair_specs:
        hw, hl = tw * 0.5, tl * 0.5
        # 4 pilares metálicos verticales de la torre
        for dx in (-hw, hw):
            for dy in (-hl, hl):
                bm_add_box_minmax(bm, sx_c + dx - 0.14, sx_c + dx + 0.14, sy_c + dy - 0.14, sy_c + dy + 0.14, 0.0, 85.8, 0)

        for idx in range(len(all_levels) - 1):
            z0 = all_levels[idx]
            z1 = all_levels[idx + 1]
            zm = 0.5 * (z0 + z1)

            # Descansillo principal en z1 (extremo -Y de la torre)
            bm_add_box_minmax(bm, sx_c - hw, sx_c + hw, sy_c - hl, sy_c - hl + 1.8, z1 - 0.16, z1, 1)
            # Descansillo intermedio en zm (extremo +Y de la torre)
            bm_add_box_minmax(bm, sx_c - hw, sx_c + hw, sy_c + hl - 1.8, sy_c + hl, zm - 0.16, zm, 1)

            # Tramo 1 (subida de z0 a zm por mitad -X)
            bm_add_beam(bm, (sx_c - hw * 0.5, sy_c - hl + 1.8, z0), (sx_c - hw * 0.5, sy_c + hl - 1.8, zm), hw * 0.88, 0.24, 1)
            # Zancas oscuras tramo 1
            bm_add_beam(bm, (sx_c - hw + 0.08, sy_c - hl + 1.8, z0), (sx_c - hw + 0.08, sy_c + hl - 1.8, zm), 0.12, 0.34, 0)
            bm_add_beam(bm, (sx_c - 0.08,      sy_c - hl + 1.8, z0), (sx_c - 0.08,      sy_c + hl - 1.8, zm), 0.12, 0.34, 0)

            # Tramo 2 (subida de zm a z1 por mitad +X)
            bm_add_beam(bm, (sx_c + hw * 0.5, sy_c + hl - 1.8, zm), (sx_c + hw * 0.5, sy_c - hl + 1.8, z1), hw * 0.88, 0.24, 1)
            # Zancas oscuras tramo 2
            bm_add_beam(bm, (sx_c + 0.08,      sy_c + hl - 1.8, zm), (sx_c + 0.08,      sy_c - hl + 1.8, z1), 0.12, 0.34, 0)
            bm_add_beam(bm, (sx_c + hw - 0.08, sy_c + hl - 1.8, zm), (sx_c + hw - 0.08, sy_c - hl + 1.8, z1), 0.12, 0.34, 0)

            # Barandillas de malla en ambos descansillos
            bm_add_box_minmax(bm, sx_c - hw, sx_c + hw, sy_c - hl - 0.04, sy_c - hl + 0.04, z1, z1 + 1.12, 2)
            bm_add_box_minmax(bm, sx_c - hw, sx_c + hw, sy_c + hl - 0.04, sy_c + hl + 0.04, zm, zm + 1.12, 2)

            # Pasarela de conexión hacia las celdas en z1
            if abs(sx_c) < 1.0:
                bm_add_box_minmax(bm, -3.7, -hw, sy_c - hl, sy_c - hl + 1.8, z1 - 0.16, z1, 1)
                bm_add_box_minmax(bm,  hw,  3.7, sy_c - hl, sy_c - hl + 1.8, z1 - 0.16, z1, 1)
            elif sx_c < 0:
                bm_add_box_minmax(bm, -52.3, -51.8, sy_c - hl, sy_c - hl + 1.8, z1 - 0.16, z1, 1)
            else:
                bm_add_box_minmax(bm, 51.8, 52.3, sy_c - hl, sy_c - hl + 1.8, z1 - 0.16, z1, 1)

    finalize_mesh_obj("Stair_Towers_Multilevel_4x", bm, m_list, col, parent=root)

    # --- 9.3 Matriz de 64 Luminarias LED High-Bay de Techo (Z = 105.6 m) ---
    bm = bmesh.new()
    m_list = [mats["steel_primary_dark_grey"], mats["led_highbay_emissive"]]
    led_xs = [-46.5, -32.5, -23.5, -9.5, 9.5, 23.5, 32.5, 46.5]
    led_ys = [-38.5, -27.5, -16.5, -5.5, 5.5, 16.5, 27.5, 38.5]
    for lx in led_xs:
        for ly in led_ys:
            # Carcasa aluminio gris oscuro + soportes a la cercha
            bm_add_box_minmax(bm, lx - 0.75, lx + 0.75, ly - 0.48, ly + 0.48, 105.65, 105.95, 0)
            bm_add_box_minmax(bm, lx - 0.08, lx + 0.08, ly - 0.08, ly + 0.08, 105.95, 106.50, 0)
            # Difusor emisivo 5000K mirando hacia abajo
            bm_add_box_minmax(bm, lx - 0.68, lx + 0.68, ly - 0.42, ly + 0.42, 105.55, 105.66, 1)

    finalize_mesh_obj("Interior_LED_HighBay_Grid", bm, m_list, col, parent=root)


# ==============================================================================
# 9B. COLECCIÓN 11: GIGABAY MISSION CONTROL CENTER (M0.6, Z∈[86,92], <= 9,000 tris)
# ==============================================================================

def build_gigabay_mission_control_center(root, col, mats):
    """Construye el MCC de Gigabay en X∈[-18,18], Y∈[-46.2,-32.2], Z∈[86,92] con 10 consolas dobles + podio."""
    # Materiales WebGL-safe dedicados (reutilizados si ya existen)
    def _mcc_mat(name, col_rgba, metal=0.15, rough=0.44, emit=None, estr=0.0, alpha=1.0):
        m = bpy.data.materials.get(name)
        if m is not None:
            return m
        return make_material(name, col_rgba, metallic=metal, roughness=max(rough, 0.36), alpha=alpha, emission=emit, emission_strength=estr)

    m_floor = _mcc_mat("GB_MCC_Floor_Dark", (0.10, 0.11, 0.13, 1.0), metal=0.08, rough=0.52)
    m_wall = _mcc_mat("GB_MCC_Shell_Dark", (0.14, 0.16, 0.19, 1.0), metal=0.25, rough=0.48)
    m_desk = _mcc_mat("GB_MCC_Console_Body", (0.18, 0.20, 0.24, 1.0), metal=0.30, rough=0.44)
    m_screen = _mcc_mat("GB_MCC_Telemetry_Emissive", (0.12, 0.45, 0.78, 1.0), metal=0.0, rough=0.36, emit=(0.18, 0.62, 1.0, 1.0), estr=4.2)
    m_glass = _mcc_mat("GB_MCC_Glass_Window", (0.16, 0.26, 0.36, 1.0), metal=0.08, rough=0.36, alpha=0.24)
    m_trim = _mcc_mat("GB_MCC_Trim_Steel", (0.34, 0.37, 0.41, 1.0), metal=0.42, rough=0.44)

    # 1. Envolvente arquitectónica del MCC (losa Z=86.0, techo Z=92.0, muros W/E, fachada bay-view +Y y cristal sur -Y)
    bm_sh = bmesh.new()
    # Floor & ceiling
    bm_add_box_minmax(bm_sh, -18.0, 18.0, -46.2, -32.2, 85.75, 86.00, 0)
    bm_add_box_minmax(bm_sh, -18.0, 18.0, -46.2, -32.2, 92.00, 92.20, 0)
    # Side walls W/E
    bm_add_box_minmax(bm_sh, -18.0, -17.65, -46.2, -32.2, 86.0, 92.0, 1)
    bm_add_box_minmax(bm_sh,  17.65,  18.0, -46.2, -32.2, 86.0, 92.0, 1)
    # North (+Y=-32.2) parapet & door opening X∈[-1.5,+1.5] Z∈[86.0,88.8] to South core vestibule
    bm_add_box_minmax(bm_sh, -18.0, -1.5, -32.55, -32.20, 86.0, 87.05, 1)
    bm_add_box_minmax(bm_sh,   1.5, 18.0, -32.55, -32.20, 86.0, 87.05, 1)
    bm_add_box_minmax(bm_sh, -18.0, 18.0, -32.55, -32.20, 91.20, 92.0, 1)
    bm_add_box_minmax(bm_sh, -1.5, 1.5, -32.55, -32.20, 88.80, 91.20, 1)
    # Mullions on North bay-view window & South exterior facade window
    for mx in (-18.0, -12.0, -6.0, -1.5, 1.5, 6.0, 12.0, 18.0):
        bm_add_box_minmax(bm_sh, mx - 0.12, mx + 0.12, -32.55, -32.18, 87.05, 91.20, 2)
        bm_add_box_minmax(bm_sh, mx - 0.12, mx + 0.12, -46.22, -45.95, 86.00, 92.00, 2)
    # Stepped rear tier riser for row 2 consoles (Z=86.0 -> 86.45)
    bm_add_box_minmax(bm_sh, -16.8, 16.8, -45.8, -39.5, 86.0, 86.45, 0)
    # Overhead telemetry display frames (flanking vestibule so North sightline into bay stays open)
    bm_add_box_minmax(bm_sh, -16.0, -2.5, -33.2, -32.9, 89.2, 91.4, 2)
    bm_add_box_minmax(bm_sh,   2.5, 16.0, -33.2, -32.9, 89.2, 91.4, 2)
    # Glazing panels (North bay-view + South exterior panoramic window)
    bm_add_box_minmax(bm_sh, -17.6, -1.5, -32.42, -32.34, 87.05, 91.20, 3)
    bm_add_box_minmax(bm_sh,   1.5, 17.6, -32.42, -32.34, 87.05, 91.20, 3)
    bm_add_box_minmax(bm_sh, -17.6, 17.6, -46.12, -46.04, 86.00, 92.00, 3)
    # Emissive telemetry screens on overhead bays
    bm_add_box_minmax(bm_sh, -15.8, -2.7, -33.28, -33.20, 89.35, 91.25, 4)
    bm_add_box_minmax(bm_sh,   2.7, 15.8, -33.28, -33.20, 89.35, 91.25, 4)
    finalize_mesh_obj("GB_MCC_Envelope_And_Screens", bm_sh, [m_floor, m_wall, m_trim, m_glass, m_screen], col, parent=root)

    # 2. 10 Consolas dobles (2 filas x 5 mirando hacia +Y / interior Gigabay)
    bm_cn = bmesh.new()
    console_xs = (-13.0, -6.5, 0.0, 6.5, 13.0)
    rows = (
        (-36.2, 86.00, "R1"),
        (-40.8, 86.45, "R2"),
    )
    for ry, rz, rtag in rows:
        for cx in console_xs:
            # Main dual desk body (4.8 x 1.0 x 0.82 m)
            bm_add_box_minmax(bm_cn, cx - 2.40, cx + 2.40, ry - 0.50, ry + 0.50, rz, rz + 0.82, 0)
            # Center modesty divider
            bm_add_box_minmax(bm_cn, cx - 0.06, cx + 0.06, ry - 0.52, ry + 0.52, rz, rz + 1.02, 1)
            # Dual emissive monitor arrays
            bm_add_box_minmax(bm_cn, cx - 2.20, cx - 0.20, ry + 0.28, ry + 0.44, rz + 0.82, rz + 1.24, 2)
            bm_add_box_minmax(bm_cn, cx + 0.20, cx + 2.20, ry + 0.28, ry + 0.44, rz + 0.82, rz + 1.24, 2)
            # 2 simplified operator seats per dual console
            for ox in (-1.20, 1.20):
                bm_add_box_minmax(bm_cn, cx + ox - 0.26, cx + ox + 0.26, ry - 1.15, ry - 0.68, rz + 0.38, rz + 0.46, 0)
                bm_add_box_minmax(bm_cn, cx + ox - 0.24, cx + ox + 0.24, ry - 1.22, ry - 1.10, rz + 0.46, rz + 0.96, 0)
                bm_add_box_minmax(bm_cn, cx + ox - 0.14, cx + ox + 0.14, ry - 1.02, ry - 0.82, rz, rz + 0.38, 1)
    finalize_mesh_obj("GB_MCC_Dual_Consoles_10x", bm_cn, [m_desk, m_trim, m_screen], col, parent=root)

    # 3. Podio Flight Director (`MCC_FLIGHT_DIRECTOR`)
    bm_fd = bmesh.new()
    fz = 86.45
    # Raised platform dais + curved command desk + 3 monitors + seat
    bm_add_box_minmax(bm_fd, -3.2, 3.2, -45.2, -42.4, fz, fz + 0.55, 1)
    bm_add_box_minmax(bm_fd, -2.5, 2.5, -43.7, -42.7, fz + 0.55, fz + 1.42, 0)
    bm_add_box_minmax(bm_fd, -2.3, -0.9, -42.85, -42.70, fz + 1.42, fz + 1.88, 2)
    bm_add_box_minmax(bm_fd, -0.7,  0.7, -42.85, -42.70, fz + 1.42, fz + 1.94, 2)
    bm_add_box_minmax(bm_fd,  0.9,  2.3, -42.85, -42.70, fz + 1.42, fz + 1.88, 2)
    bm_add_box_minmax(bm_fd, -0.32, 0.32, -44.55, -44.00, fz + 0.95, fz + 1.04, 0)
    bm_add_box_minmax(bm_fd, -0.30, 0.30, -44.65, -44.50, fz + 1.04, fz + 1.62, 0)
    bm_add_box_minmax(bm_fd, -0.16, 0.16, -44.40, -44.15, fz + 0.55, fz + 0.95, 1)
    finalize_mesh_obj("MCC_FLIGHT_DIRECTOR", bm_fd, [m_desk, m_trim, m_screen], col, parent=root)

    mcc_tris = 0
    for o in col.all_objects:
        if o.type == 'MESH' and o.data:
            o.data.calc_loop_triangles()
            mcc_tris += len(o.data.loop_triangles)
    print(f"[GIGABAY MCC] Built 11_Gigabay_Mission_Control_Center: {mcc_tris:,} tris (cap <= 9,000)")
    return mcc_tris


# ==============================================================================
# 10. COLECCIÓN 07: CÁMARAS E ILUMINACIÓN ESCÉNICA INTERIOR/EXTERIOR
# ==============================================================================

def create_camera(name, loc, target, lens_mm, col):
    cam_data = bpy.data.cameras.new(name)
    cam_data.lens = lens_mm
    cam_data.clip_start = 0.2
    cam_data.clip_end = 1200.0
    cam_obj = bpy.data.objects.new(name, cam_data)
    cam_obj.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    cam_obj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    col.objects.link(cam_obj)
    return cam_obj


def create_area_light(name, loc, target, energy, color, size_x, size_y, col):
    ldata = bpy.data.lights.new(name, type='AREA')
    ldata.energy = energy
    ldata.color = color
    ldata.shape = 'RECTANGLE'
    ldata.size = size_x
    ldata.size_y = size_y
    if hasattr(ldata, "use_shadow"):
        ldata.use_shadow = True
    lobj = bpy.data.objects.new(name, ldata)
    lobj.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    lobj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    col.objects.link(lobj)
    return lobj


def build_cameras_and_lights(scene, col):
    # Mundo limpio diurno azul-gris equilibrado
    world = bpy.data.worlds.new("Gigabay_World")
    world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (0.28, 0.46, 0.68, 1.0)
    bg.inputs["Strength"].default_value = 0.65
    scene.world = world

    # Sol exterior (ilumina fachada Sur/Oeste y entra por el Portón Oeste abierto a Z=26 m)
    sun_data = bpy.data.lights.new("Key_Sun_Starbase", type='SUN')
    sun_data.energy = 3.6
    sun_data.color = (1.0, 0.96, 0.89)
    sun_data.angle = math.radians(1.5)
    sun_obj = bpy.data.objects.new("Key_Sun_Starbase", sun_data)
    sun_obj.location = (-80.0, -120.0, 140.0)
    sun_obj.rotation_euler = (Vector((0, 0, 20)) - sun_obj.location).to_track_quat('-Z', 'Y').to_euler()
    col.objects.link(sun_obj)

    # Luces High-Bay blancas neutras (4700K) calibradas para alto contraste industrial (sin quemar blancos)
    for cx in (-28.0, 28.0):
        for ly in (-28.0, 0.0, 28.0):
            create_area_light(
                f"Light_HighBay_{int(cx)}_{int(ly)}",
                (cx, ly, 92.0), (cx, ly, 0.0),
                energy=24000.0, color=(1.0, 0.96, 0.90),
                size_x=10.0, size_y=16.0, col=col
            )
            # Relleno cálido industrial medio-bajo (revela textura de hormigón y plantas 1..6)
            create_area_light(
                f"Light_MidBay_{int(cx)}_{int(ly)}",
                (cx, ly, 24.0), (cx, ly, 0.0),
                energy=6500.0, color=(1.0, 0.92, 0.80),
                size_x=8.0, size_y=12.0, col=col
            )

    # Luces ambientales azul-cian saturadas en la franja superior de policarbonato (Z = 100 m)
    cyan_col = (0.14, 0.72, 1.0)
    create_area_light("Light_Cyan_North", (0.0,  43.0, 101.0), (0.0,  0.0, 72.0), 42000.0, cyan_col, 88.0, 8.0, col)
    create_area_light("Light_Cyan_South", (0.0, -43.0, 101.0), (0.0,  0.0, 72.0), 32000.0, cyan_col, 88.0, 8.0, col)
    create_area_light("Light_Cyan_West",  (-52.0, 0.0, 101.0), (0.0,  0.0, 72.0), 36000.0, cyan_col, 78.0, 8.0, col)
    create_area_light("Light_Cyan_East",  ( 52.0, 0.0, 101.0), (0.0,  0.0, 72.0), 36000.0, cyan_col, 78.0, 8.0, col)

    # 4 Cámaras curadas replicando las 3 fotos interiores reales + exterior 3/4
    cam1 = create_camera(
        "Cam_01_Interior_Corridor_Elevated",
        loc=(-28.0, -40.5, 25.0),
        target=(-28.0, 26.0, 34.0),
        lens_mm=19.0,
        col=col,
    )
    cam2 = create_camera(
        "Cam_02_Interior_Ground_Floor",
        loc=(-28.5, -39.5, 2.2),
        target=(-30.5, 24.0, 24.0),
        lens_mm=18.0,
        col=col,
    )
    cam3 = create_camera(
        "Cam_03_Interior_Upward_Cranes_Roof",
        loc=(-28.0, -24.5, 10.0),
        target=(-28.0, -5.0, 92.0),
        lens_mm=18.0,
        col=col,
    )
    cam4 = create_camera(
        "Cam_04_Exterior_3Quarter",
        loc=(-195.0, -185.0, 72.0),
        target=(0.0, 0.0, 56.0),
        lens_mm=30.0,
        col=col,
    )
    scene.camera = cam1
    return cam1, cam2, cam3, cam4


# ==============================================================================
# 11. ENSAMBLAJE PRINCIPAL + GUARDADO + EXPORTACIÓN GLB
# ==============================================================================

def build_gigabay():
    scene = reset_scene()
    mats = create_materials()

    # Colecciones oficiales del dossier
    col_01 = get_or_create_collection("01_Exterior_Envelope")
    col_02 = get_or_create_collection("02_Interior_Shell_And_Glazing")
    col_03 = get_or_create_collection("03_Primary_Steel_Structure")
    col_04 = get_or_create_collection("04_Work_Cells_24x")
    col_05 = get_or_create_collection("05_Overhead_Cranes_400t")
    col_06 = get_or_create_collection("06_Cores_Stairs_And_Lighting")
    col_07 = get_or_create_collection("07_Cameras_Lights")
    col_11 = get_or_create_collection("11_Gigabay_Mission_Control_Center")

    # Nodo raíz en (0, 0, 0)
    root = bpy.data.objects.new("gigabay_Root", None)
    root.empty_display_type = 'PLAIN_AXES'
    root.empty_display_size = 5.0
    root.location = (0.0, 0.0, 0.0)
    scene.collection.objects.link(root)

    # Construir los 6 subsistemas arquitectónicos/mecánicos + MCC + cámaras/luces
    build_exterior_envelope(root, col_01, mats)
    build_interior_shell_and_glazing(root, col_02, mats)
    build_primary_steel_structure(root, col_03, mats)
    build_work_cells_24x(root, col_04, mats)
    build_overhead_cranes_400t(root, col_05, mats)
    build_cores_stairs_and_lighting(root, col_06, mats)
    build_gigabay_mission_control_center(root, col_11, mats)
    build_cameras_and_lights(scene, col_07)

    # Métricas de geometría
    unique_tris = 0
    for m in bpy.data.meshes:
        m.calc_loop_triangles()
        unique_tris += len(m.loop_triangles)
    instanced_tris = 0
    for o in bpy.data.objects:
        if o.type == 'MESH' and o.data:
            instanced_tris += len(o.data.loop_triangles)

    print(f"[GIGABAY] Build complete!")
    print(f"  Objects: {len(bpy.data.objects)} | Unique Meshes: {len(bpy.data.meshes)} | Materials: {len(bpy.data.materials)}")
    print(f"  Unique Mesh Triangles (GLB): {unique_tris:,} | Total Rendered Triangles (24 instanced cells): {instanced_tris:,}")

    # Guardar .blend limpio (sin sobrescribir starbase_production_line_nov2026.blend, sin .blend1)
    bpy.context.preferences.filepaths.save_version = 0
    os.makedirs(os.path.dirname(BLEND_OUT), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_OUT)
    print(f"[GIGABAY] Saved .blend -> {BLEND_OUT}")
    return unique_tris, instanced_tris


def patch_existing_gigabay_mcc():
    """Parchea el gigabay.blend existente añadiendo 11_Gigabay_Mission_Control_Center y los vanos/vigas M0.6
    sin perder los vehículos Hero, SPMTs ni spreader adapter ya integrados."""
    bpy.ops.wm.open_mainfile(filepath=BLEND_OUT)
    root = bpy.data.objects.get("gigabay_Root")
    if root is None:
        raise RuntimeError("gigabay_Root not found in live gigabay.blend!")

    # Reemplazar solo los objetos modificados por M0.6 (manteniendo materiales existentes)
    col_01 = bpy.data.collections["01_Exterior_Envelope"]
    col_02 = bpy.data.collections["02_Interior_Shell_And_Glazing"]
    col_03 = bpy.data.collections["03_Primary_Steel_Structure"]
    col_06 = bpy.data.collections["06_Cores_Stairs_And_Lighting"]

    # Mapear materiales existentes por nombre (sin resetear escena)
    mats = {m.name: m for m in bpy.data.materials}
    fallback_mats = create_materials() if "ext_cladding_matte_black" not in mats else mats
    for k, v in fallback_mats.items():
        if k not in mats:
            mats[k] = v

    def _replace_obj_in_col(name, col):
        old = bpy.data.objects.get(name)
        if old is not None:
            bpy.data.objects.remove(old, do_unlink=True)

    # Reconstruir temporalmente solo los objetos modificados usando colecciones temporales
    tmp_col = bpy.data.collections.new("_TMP_M06_PATCH")
    bpy.context.scene.collection.children.link(tmp_col)
    build_exterior_envelope(root, tmp_col, mats)
    build_interior_shell_and_glazing(root, tmp_col, mats)
    build_primary_steel_structure(root, tmp_col, mats)
    build_cores_stairs_and_lighting(root, tmp_col, mats)

    replace_targets = {
        "Ext_Facade_South_Main": col_01,
        "Int_Wall_White_S": col_02,
        "Int_Upper_Polycarbonate_Lightband": col_02,
        "Struct_Primary_Columns_White_42x": col_03,
        "Struct_Perimeter_And_Corridor_Bracing": col_03,
        "Elevator_Cores_Sealed_4x": col_06,
    }
    for o in list(tmp_col.objects):
        # finalize_mesh_obj añade .001 si el nombre ya existía!
        base_nm = o.name.split(".")[0] if "." in o.name and o.name.split(".")[0] in replace_targets else o.name
        if base_nm in replace_targets:
            _replace_obj_in_col(base_nm, replace_targets[base_nm])
            tmp_col.objects.unlink(o)
            replace_targets[base_nm].objects.link(o)
            o.name = base_nm
            if o.data:
                o.data.name = base_nm
        else:
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(tmp_col)

    # Reconstruir colección 11_Gigabay_Mission_Control_Center
    old_c11 = bpy.data.collections.get("11_Gigabay_Mission_Control_Center")
    if old_c11 is not None:
        for o in list(old_c11.all_objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(old_c11)
    col_11 = get_or_create_collection("11_Gigabay_Mission_Control_Center")
    mcc_tris = build_gigabay_mission_control_center(root, col_11, mats)

    # Purgar huérfanos y verificar presupuesto Hero Gigabay (01..06 + Row_* + 11 <= 240,000)
    bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    hero_cols = (
        "01_Exterior_Envelope", "02_Interior_Shell_And_Glazing", "03_Primary_Steel_Structure",
        "05_Overhead_Cranes_400t", "06_Cores_Stairs_And_Lighting",
        "Row_CE_6x", "Row_CW_6x", "Row_E_6x", "Row_W_6x",
        "11_Gigabay_Mission_Control_Center",
    )
    hero_tris = 0
    for cn in hero_cols:
        cc = bpy.data.collections.get(cn)
        if cc:
            for o in cc.objects:
                if o.type == 'MESH' and o.data:
                    o.data.calc_loop_triangles()
                    hero_tris += len(o.data.loop_triangles)
    print(f"[GIGABAY PATCH] MCC tris={mcc_tris:,} (<=9,000) | Hero Gigabay (arch+24cells+MCC) inst_tris={hero_tris:,} (<=240,000)")
    assert mcc_tris <= 9000, f"MCC exceeded 9,000 tris: {mcc_tris}"
    assert hero_tris <= 240000, f"Hero Gigabay exceeded 240,000 tris: {hero_tris}"

    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_OUT)
    print(f"[GIGABAY PATCH] Saved -> {BLEND_OUT}")


def export_gigabay_glb():
    """Exporta solo los objetos geométricos (excluyendo cámaras y luces) a glTF binario (.glb)."""
    os.makedirs(os.path.dirname(GLB_OUT), exist_ok=True)
    bpy.ops.object.select_all(action='DESELECT')
    for obj in bpy.data.objects:
        if obj.type in ('MESH', 'EMPTY'):
            obj.select_set(True)

    bpy.ops.export_scene.gltf(
        filepath=GLB_OUT,
        export_format='GLB',
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_materials='EXPORT',
        export_cameras=False,
        export_lights=False,
    )
    size_kb = os.path.getsize(GLB_OUT) / 1024.0
    print(f"[GIGABAY] Exported .glb -> {GLB_OUT} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    import sys
    if "--patch-existing" in sys.argv:
        patch_existing_gigabay_mcc()
    else:
        build_gigabay()
