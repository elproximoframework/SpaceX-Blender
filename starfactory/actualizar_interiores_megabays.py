#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
actualizar_interiores_megabays.py

Actualiza el interior completo de Mega Bay 1 (MB1_, Bahía de Boosters) y
Mega Bay 2 (MB_, Bahía de Starships + High Bar / Observation Lounge superior)
dentro de `Starfactory_SpaceX.blend` usando Blender 5.1.2 (--background).

Características clave:
- CERO Boosters y CERO Starships (todos los puestos y mesas giratorias 100% vacíos).
- Respeta al milímetro las coordenadas actuales de `SF_MegaBay` (ya desplazadas +18 m en Y).
- Conserva intactos los exoesqueletos exteriores, ménsulas, HVAC y cerramiento acristalado
  exterior del lounge de Mega Bay 2.
- Sustituye los bloques macizos interiores por paredes perimetrales huecas con los vanos
  de ambos portones 100% perforados hacia el interior.
- Portones telescópicos verticales funcionales de 10 hojas anidadas (`MB1_Door_Ctrl` y
  `MB2_Door_Ctrl`, LIMIT_LOCATION Z en [0, 58 m], abiertos por defecto a 54 m sin atravesar techo).
- Puentes grúa articulados con cables dinámicos y ganchos amarillos (`200 t` + `110 t` en MB1,
  `180 t` en MB2).
- Materiales PBR WebGL-safe (Metallic <= 0.50, Roughness >= 0.35 en sólidos; vidrio transparente).
- CERO `Shadow buffer full` (sombras únicamente en `SF_Sol`).
- Organiza en subcolecciones `MB1_Exterior`, `MB1_Interior`, `MB2_Exterior`, `MB2_Interior`
  bajo `SF_MegaBay`.
- Exporta copias standalone centradas en `(0, 0, 0)`:
  `Soporte/SimuladorStarship/Blender/starbase/megabay_1.blend` y `megabay_2.blend`.
- Renderiza 5 capturas de auditoría EEVEE (1280x720) en `capturas_megabays_interior/`.
"""

import math
import os
import shutil
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix, Euler

# --------------------------------------------------------------------------- PATHS
SF_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starfactory"
SF_BLEND = os.path.join(SF_DIR, "Starfactory_SpaceX.blend")
SF_BACKUP = os.path.join(SF_DIR, "Starfactory_SpaceX_backup_antes_megabays_interior.blend")
CAP_DIR = os.path.join(SF_DIR, "capturas_megabays_interior")
STANDALONE_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase"
MB1_STANDALONE = os.path.join(STANDALONE_DIR, "megabay_1.blend")
MB2_STANDALONE = os.path.join(STANDALONE_DIR, "megabay_2.blend")

# Coordenadas exactas verificadas en Starfactory_SpaceX.blend (tras +18 m en Y):
# Mega Bay 1 (MB1_): WX=[-204.40, -167.60] (XC=-186.00), WY=[44.60, 83.40] (YC=64.00), door +X at XR=-170.60
MB1_CENTER = Vector((-186.00, 64.00, 0.00))
# Mega Bay 2 (MB_):  WX=[-161.40, -122.60] (XC=-142.00), WY=[89.10, 125.90] (YC=107.50), door -Y at YR=92.10
MB2_CENTER = Vector((-142.00, 107.50, 0.00))

DOOR_DEFAULT_OPEN_Z = 54.0
DOOR_MAX_OPEN_Z = 58.0


# --------------------------------------------------------------------------- UTILS
def hex_to_linear(h):
    h = h.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    def s2l(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (s2l(r), s2l(g), s2l(b), 1.0)


def get_bsdf(mat):
    for n in mat.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            return n
    return None


def make_pbr_mat(name, color_hex, metallic=0.15, roughness=0.45, emit_hex=None,
                 emit_strength=0.0, alpha=1.0, coat=0.0, bump_ribs=None):
    """Crea o actualiza un material PBR WebGL-safe (Metallic <= 0.50, Roughness >= 0.35 en sólidos)."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (-200, 0)
    out.location = (120, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Clamp WebGL-safe para superficies sólidas opacas
    metallic = min(max(metallic, 0.0), 0.50)
    roughness = max(roughness, 0.36)

    bsdf.inputs["Base Color"].default_value = hex_to_linear(color_hex)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if "Alpha" in bsdf.inputs and alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.0 if alpha >= 0.99 else 0.0
    if "Anisotropic" in bsdf.inputs:
        bsdf.inputs["Anisotropic"].default_value = 0.0
    if "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = 0.0
    if emit_hex and emit_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = hex_to_linear(emit_hex)
        bsdf.inputs["Emission Strength"].default_value = emit_strength

    if bump_ribs:
        axis, period, strength = bump_ribs
        tc = nt.nodes.new("ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        wave = nt.nodes.new("ShaderNodeTexWave")
        wave.wave_type = 'BANDS'
        wave.bands_direction = axis
        wave.wave_profile = 'SIN'
        wave.inputs["Scale"].default_value = 1.0 / max(period, 0.05)
        wave.inputs["Distortion"].default_value = 0.0
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = strength
        bump.inputs["Distance"].default_value = 0.03
        nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])
        nt.links.new(wave.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
        # keep sep clean if unused
        nt.nodes.remove(sep)

    return mat


def make_glass_mat(name, tint_hex="#A8D0E8", alpha=0.18, rough=0.06):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    bsdf.inputs["Base Color"].default_value = hex_to_linear(tint_hex)
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = rough
    transp.inputs["Color"].default_value = (0.90, 0.96, 1.0, 1.0)
    mix.inputs["Fac"].default_value = alpha
    nt.links.new(transp.outputs["BSDF"], mix.inputs[1])
    nt.links.new(bsdf.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = 'BLENDED'
    return mat


def make_mars_mural_mat(name="MB2_Mural_Mars_Astronaut"):
    """Genera una textura procedural/numpy empaquetada de un mural SpaceX de astronauta en Marte."""
    img_name = "tex_mb2_mars_astronaut_mural"
    if img_name in bpy.data.images:
        bpy.data.images.remove(bpy.data.images[img_name])

    W, H = 512, 512
    img = bpy.data.images.new(img_name, width=W, height=H, alpha=True)
    yy, xx = np.mgrid[0:H, 0:W]
    u = xx / float(W)  # 0..1 left->right
    v = yy / float(H)  # 0..1 bottom->top

    # Fondo cielo espacial oscuro arriba -> atmósfera marciana cálida -> terreno terracota abajo
    r = np.zeros((H, W), dtype=np.float32)
    g = np.zeros((H, W), dtype=np.float32)
    b = np.zeros((H, W), dtype=np.float32)

    # Gradiente cielo -> horizonte
    sky_t = np.clip((v - 0.38) / 0.62, 0.0, 1.0)
    r[:] = 0.72 * (1.0 - sky_t) + 0.08 * sky_t
    g[:] = 0.56 * (1.0 - sky_t) + 0.09 * sky_t
    b[:] = 0.44 * (1.0 - sky_t) + 0.13 * sky_t

    # Estrellas tenues en el cielo superior
    rng = np.random.default_rng(42)
    for _ in range(90):
        sx = int(rng.integers(10, W - 10))
        sy = int(rng.integers(int(H * 0.62), H - 10))
        r[sy - 1:sy + 2, sx - 1:sx + 2] = 0.95
        g[sy - 1:sy + 2, sx - 1:sx + 2] = 0.94
        b[sy - 1:sy + 2, sx - 1:sx + 2] = 0.90

    # Montañas marcianas en capas (terracota y ocre)
    ridge1 = 0.44 + 0.05 * np.sin(u * 9.0 + 0.5) + 0.025 * np.sin(u * 23.0)
    ridge2 = 0.33 + 0.04 * np.cos(u * 11.0) + 0.02 * np.sin(u * 29.0)
    m1 = v < ridge1
    m2 = v < ridge2
    r[m1] = 0.70; g[m1] = 0.34; b[m1] = 0.20
    r[m2] = 0.54; g[m2] = 0.22; b[m2] = 0.13

    # Estratos horizontales estilizados en Marte
    strata = (np.sin(v * 95.0 + np.sin(u * 14.0) * 1.5) > 0.35) & m1
    r[strata] *= 0.84; g[strata] *= 0.80; b[strata] *= 0.78

    # Silueta icónica del astronauta SpaceX en el lado izquierdo-centro (u ~ 0.34)
    # Torso blanco/gris espacial
    cx = 0.33
    torso = ((u - cx) / 0.14) ** 2 + ((v - 0.35) / 0.34) ** 2 < 1.0
    torso &= (v < 0.65)
    # Hombros anchos
    shoulders = ((u - cx) / 0.19) ** 2 + ((v - 0.57) / 0.10) ** 2 < 1.0
    # Brazo derecho extendido señalando hacia la derecha (como foto Jurvetson)
    arm_y = 0.58 + (u - 0.45) * 0.14
    arm = (u > 0.42) & (u < 0.82) & (np.abs(v - arm_y) < (0.055 - (u - 0.42) * 0.04))
    # Guante oscuro al final del brazo
    glove = (u >= 0.74) & (u < 0.85) & (np.abs(v - arm_y) < 0.045)
    # Casco blanco + visor reflectante oscuro
    helmet = ((u - cx) / 0.105) ** 2 + ((v - 0.77) / 0.12) ** 2 < 1.0
    visor = ((u - (cx + 0.02)) / 0.072) ** 2 + ((v - 0.765) / 0.075) ** 2 < 1.0
    visor_hl = ((u - (cx + 0.04)) / 0.022) ** 2 + ((v - 0.80) / 0.020) ** 2 < 1.0
    # Líneas de costura negras del traje SpaceX
    seams = torso & ((np.abs(u - cx) > 0.085) | (np.abs(v - 0.44) < 0.012) | (np.abs(v - 0.25) < 0.012))

    suit_mask = torso | shoulders | arm | helmet
    shade = 0.88 - 0.25 * np.clip((cx - u) * 3.0, -0.4, 0.8)
    r[suit_mask] = 0.88 * shade[suit_mask]
    g[suit_mask] = 0.90 * shade[suit_mask]
    b[suit_mask] = 0.94 * shade[suit_mask]

    r[seams] = 0.14; g[seams] = 0.15; b[seams] = 0.18
    r[glove] = 0.12; g[glove] = 0.14; b[glove] = 0.16
    r[visor] = 0.10; g[visor] = 0.11; b[visor] = 0.15
    r[visor_hl] = 0.85; g[visor_hl] = 0.88; b[visor_hl] = 0.95

    # Cuello oscuro + acento LED azul sutil en cuello (exacto foto Jurvetson)
    neck = (np.abs(u - cx) < 0.055) & (v > 0.63) & (v < 0.67)
    r[neck] = 0.10; g[neck] = 0.11; b[neck] = 0.16

    rgba = np.stack([r, g, b, np.ones_like(r)], axis=-1)
    img.pixels.foreach_set(rgba.ravel())
    img.pack()

    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    bsdf.inputs["Metallic"].default_value = 0.05
    bsdf.inputs["Roughness"].default_value = 0.52
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


# --------------------------------------------------------------------------- BMESH HELPERS
def bm_add_box(bm, x0, x1, y0, y1, z0, z1, mat_idx=0):
    if x1 <= x0 or y1 <= y0 or z1 <= z0:
        return
    m = Matrix.Translation(((x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5)) @ Matrix.Diagonal(
        (x1 - x0, y1 - y0, z1 - z0, 1.0)
    )
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    vs = set(res["verts"])
    for f in bm.faces:
        if f.material_index == 0 and mat_idx != 0 and all(v in vs for v in f.verts):
            f.material_index = mat_idx
        elif all(v in vs for v in f.verts):
            f.material_index = mat_idx


def bm_add_beam(bm, p0, p1, w=0.35, h=0.35, mat_idx=0):
    v0, v1 = Vector(p0), Vector(p1)
    d = v1 - v0
    L = d.length
    if L < 1e-4:
        return
    mid = (v0 + v1) * 0.5
    q = d.normalized().to_track_quat('X', 'Z')
    m = Matrix.Translation(mid) @ q.to_matrix().to_4x4() @ Matrix.Diagonal((L, w, h, 1.0))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    vs = set(res["verts"])
    for f in bm.faces:
        if all(v in vs for v in f.verts):
            f.material_index = mat_idx


def bm_add_cyl(bm, center, r, h, segs=24, axis='Z', mat_idx=0):
    rot = Matrix.Identity(4)
    if axis == 'X':
        rot = Matrix.Rotation(math.pi * 0.5, 4, 'Y')
    elif axis == 'Y':
        rot = Matrix.Rotation(math.pi * 0.5, 4, 'X')
    m = Matrix.Translation(center) @ rot
    res = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=r, radius2=r, depth=h, matrix=m
    )
    vs = set(res["verts"])
    for f in bm.faces:
        if all(v in vs for v in f.verts):
            f.material_index = mat_idx


def bm_add_ring_sector(bm, cx, cy, z0, z1, r_in, r_out, a0_deg, a1_deg, segs=24, mat_idx=0):
    """Añade un sector anular extruido (para anillos de workstand y plataformas semicirculares)."""
    pts_in = []
    pts_out = []
    for k in range(segs + 1):
        ang = math.radians(a0_deg + (a1_deg - a0_deg) * (k / float(segs)))
        ca, sa = math.cos(ang), math.sin(ang)
        pts_in.append((cx + r_in * ca, cy + r_in * sa))
        pts_out.append((cx + r_out * ca, cy + r_out * sa))

    for k in range(segs):
        p00 = bm.verts.new((pts_in[k][0], pts_in[k][1], z0))
        p10 = bm.verts.new((pts_out[k][0], pts_out[k][1], z0))
        p11 = bm.verts.new((pts_out[k + 1][0], pts_out[k + 1][1], z0))
        p01 = bm.verts.new((pts_in[k + 1][0], pts_in[k + 1][1], z0))

        q00 = bm.verts.new((pts_in[k][0], pts_in[k][1], z1))
        q10 = bm.verts.new((pts_out[k][0], pts_out[k][1], z1))
        q11 = bm.verts.new((pts_out[k + 1][0], pts_out[k + 1][1], z1))
        q01 = bm.verts.new((pts_in[k + 1][0], pts_in[k + 1][1], z1))

        faces = [
            (q00, q10, q11, q01),  # top
            (p01, p11, p10, p00),  # bottom
            (p10, p11, q11, q10),  # outer
            (p01, p00, q00, q01),  # inner
        ]
        if k == 0 and abs((a1_deg - a0_deg) % 360.0) > 1e-3:
            faces.append((p00, p10, q10, q00))
        if k == segs - 1 and abs((a1_deg - a0_deg) % 360.0) > 1e-3:
            faces.append((p11, p01, q01, q11))
        for fv in faces:
            try:
                f = bm.faces.new(fv)
                f.material_index = mat_idx
            except ValueError:
                pass


def bm_add_guardrail_path(bm, pts, z_base, height=1.15, mat_frame=0, mat_mesh=1):
    """Barandilla industrial con postes, pasamanos superior/intermedio, rodapié y paneles de malla."""
    for a, b in zip(pts[:-1], pts[1:]):
        va, vb = Vector((a[0], a[1], z_base)), Vector((b[0], b[1], z_base))
        d = vb - va
        L = d.length
        if L < 0.05:
            continue
        # Pasamanos superior, barra media y rodapié
        bm_add_beam(bm, va + Vector((0, 0, height)), vb + Vector((0, 0, height)), 0.055, 0.055, mat_frame)
        bm_add_beam(bm, va + Vector((0, 0, height * 0.52)), vb + Vector((0, 0, height * 0.52)), 0.04, 0.04, mat_frame)
        bm_add_beam(bm, va + Vector((0, 0, 0.08)), vb + Vector((0, 0, 0.08)), 0.03, 0.14, mat_frame)
        # Panel de malla delgado
        mid = (va + vb) * 0.5 + Vector((0, 0, height * 0.55))
        q = d.normalized().to_track_quat('X', 'Z')
        m = Matrix.Translation(mid) @ q.to_matrix().to_4x4() @ Matrix.Diagonal((L, 0.018, height * 0.78, 1.0))
        res = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
        vs = set(res["verts"])
        for f in bm.faces:
            if all(v in vs for v in f.verts):
                f.material_index = mat_mesh
        # Postes cada ~2.0 m
        n_posts = max(1, int(round(L / 2.0)))
        for k in range(n_posts + 1):
            p = va.lerp(vb, k / float(n_posts))
            bm_add_beam(bm, p, p + Vector((0, 0, height)), 0.055, 0.055, mat_frame)


def bm_add_zigzag_stair_tower(bm, cx, cy, sx, sy, z0, z1, step_z=3.25, mat_steel=0, mat_grating=1, mat_rail=2):
    """Construye una torre completa de escaleras metálicas industriales en zig-zag."""
    x0, x1 = cx - sx * 0.5, cx + sx * 0.5
    y0, y1 = cy - sy * 0.5, cy + sy * 0.5
    # 4 columnas esquineras
    for x in (x0, x1):
        for y in (y0, y1):
            bm_add_box(bm, x - 0.11, x + 0.11, y - 0.11, y + 0.11, z0, z1, mat_steel)

    z = z0
    flip = False
    while z < z1 - 0.5:
        zn = min(z + step_z, z1)
        # Descansillo en extremo Y
        if not flip:
            bm_add_box(bm, x0, x1, y0, y0 + 1.25, z - 0.14, z, mat_grating)
            bm_add_box(bm, x0, x1, y1 - 1.25, y1, zn - 0.14, zn, mat_grating)
            # Tramo inclinado en lado -X
            xa = x0 + 0.12
            xb = cx - 0.08
            p0 = Vector(((xa + xb) * 0.5, y0 + 1.25, z))
            p1 = Vector(((xa + xb) * 0.5, y1 - 1.25, zn))
        else:
            xa = cx + 0.08
            xb = x1 - 0.12
            p0 = Vector(((xa + xb) * 0.5, y1 - 1.25, z))
            p1 = Vector(((xa + xb) * 0.5, y0 + 1.25, zn))

        # Zancas laterales + losa de escalera
        bm_add_beam(bm, Vector((xa, p0.y, p0.z)), Vector((xa, p1.y, p1.z)), 0.08, 0.24, mat_steel)
        bm_add_beam(bm, Vector((xb, p0.y, p0.z)), Vector((xb, p1.y, p1.z)), 0.08, 0.24, mat_steel)
        bm_add_beam(bm, p0 - Vector((0, 0, 0.08)), p1 - Vector((0, 0, 0.08)), abs(xb - xa), 0.12, mat_grating)
        # Pasamanos
        bm_add_beam(bm, Vector((xa, p0.y, p0.z + 1.0)), Vector((xa, p1.y, p1.z + 1.0)), 0.045, 0.045, mat_rail)
        bm_add_beam(bm, Vector((xb, p0.y, p0.z + 1.0)), Vector((xb, p1.y, p1.z + 1.0)), 0.045, 0.045, mat_rail)

        # Vigas perimetrales cada doble nivel
        if not flip:
            bm_add_beam(bm, (x0, y0, z), (x1, y0, z), 0.12, 0.16, mat_steel)
            bm_add_beam(bm, (x0, y1, z), (x1, y1, z), 0.12, 0.16, mat_steel)
            bm_add_beam(bm, (x0, y0, z), (x0, y1, z), 0.12, 0.16, mat_steel)
            bm_add_beam(bm, (x1, y0, z), (x1, y1, z), 0.12, 0.16, mat_steel)
        z = zn
        flip = not flip


def bm_add_pratt_truss(bm, p0, p1, z_bot, z_top, bays=10, chord=0.38, web=0.22, mat_idx=0):
    """Añade una cercha metálica tipo Pratt/Warren entre p0(x,y) y p1(x,y)."""
    v0 = Vector((p0[0], p0[1], 0.0))
    v1 = Vector((p1[0], p1[1], 0.0))
    bm_add_beam(bm, v0 + Vector((0, 0, z_bot)), v1 + Vector((0, 0, z_bot)), chord, chord, mat_idx)
    bm_add_beam(bm, v0 + Vector((0, 0, z_top)), v1 + Vector((0, 0, z_top)), chord, chord, mat_idx)
    for k in range(bays + 1):
        p = v0.lerp(v1, k / float(bays))
        bm_add_beam(bm, p + Vector((0, 0, z_bot)), p + Vector((0, 0, z_top)), web, web, mat_idx)
        if k < bays:
            pn = v0.lerp(v1, (k + 1) / float(bays))
            if k < bays // 2:
                bm_add_beam(bm, p + Vector((0, 0, z_top)), pn + Vector((0, 0, z_bot)), web, web, mat_idx)
            else:
                bm_add_beam(bm, p + Vector((0, 0, z_bot)), pn + Vector((0, 0, z_top)), web, web, mat_idx)


def obj_from_bm(name, bm, col, mats, parent=None, loc=(0.0, 0.0, 0.0)):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if isinstance(mats, (list, tuple)):
        for m in mats:
            me.materials.append(m)
    elif mats is not None:
        me.materials.append(mats)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    ob.location = loc
    if parent is not None:
        ob.parent = parent
    return ob


def make_empty(name, col, parent=None, loc=(0.0, 0.0, 0.0), display_size=2.0):
    ob = bpy.data.objects.new(name, None)
    ob.empty_display_type = 'PLAIN_AXES'
    ob.empty_display_size = display_size
    col.objects.link(ob)
    ob.location = loc
    if parent is not None:
        ob.parent = parent
    return ob


def add_limit_loc(obj, min_x=None, max_x=None, min_y=None, max_y=None, min_z=None, max_z=None):
    c = obj.constraints.new('LIMIT_LOCATION')
    c.owner_space = 'LOCAL'
    c.use_transform_limit = True
    if min_x is not None:
        c.use_min_x = True; c.min_x = min_x
    if max_x is not None:
        c.use_max_x = True; c.max_x = max_x
    if min_y is not None:
        c.use_min_y = True; c.min_y = min_y
    if max_y is not None:
        c.use_max_y = True; c.max_y = max_y
    if min_z is not None:
        c.use_min_z = True; c.min_z = min_z
    if max_z is not None:
        c.use_max_z = True; c.max_z = max_z
    return c


def move_obj_to_col(obj, target_col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    target_col.objects.link(obj)


def parent_keep_world(obj, parent_obj):
    bpy.context.view_layer.update()
    mw = obj.matrix_world.copy()
    obj.parent = parent_obj
    obj.matrix_parent_inverse = parent_obj.matrix_world.inverted()
    obj.matrix_world = mw


# --------------------------------------------------------------------------- TELESCOPIC DOOR BUILDER
def build_telescopic_door(prefix, root, col_ext, door_axis, plane_coord, span_w,
                          clear_h, mats, open_z=DOOR_DEFAULT_OPEN_Z, max_z=DOOR_MAX_OPEN_Z):
    """
    Construye un portón telescópico vertical funcional de 10 hojas anidadas (mismo principio
    aritmético seguro que Gigabay: LIMIT_LOCATION Z en [0, max_z], sin atravesar jamás el dintel/techo).
    door_axis: '+X' (MB1, hojas en plano X=plane_coord, ancho en Y)
               '-Y' (MB2, hojas en plano Y=plane_coord, ancho en X)
    """
    N = 10
    z_top_closed = clear_h  # 66.40 m
    z_step = (z_top_closed - 6.64) / float(N - 1)  # 6.64 m
    leaf_h = z_step + 0.10  # 6.74 m -> ligero solape estanco al cerrar

    # Controlador principal del portón (eje Z: 0 cerrado -> max_z abierto)
    ctrl_loc = (plane_coord, 0.0, open_z) if door_axis == '+X' else (0.0, plane_coord, open_z)
    ctrl = make_empty(f"{prefix}_Door_Ctrl", col_ext, parent=root, loc=ctrl_loc, display_size=3.0)
    if door_axis == '+X':
        add_limit_loc(ctrl, min_x=plane_coord, max_x=plane_coord, min_y=0.0, max_y=0.0, min_z=0.0, max_z=max_z)
    else:
        add_limit_loc(ctrl, min_x=0.0, max_x=0.0, min_y=plane_coord, max_y=plane_coord, min_z=0.0, max_z=max_z)

    # Cajón superior telescópico en el dintel (alberga las 10 hojas replegadas)
    bm_box = bmesh.new()
    if door_axis == '+X':
        bm_add_box(bm_box, plane_coord - 0.55, plane_coord + 0.55, -span_w * 0.5 - 0.4, span_w * 0.5 + 0.4, clear_h, clear_h + 1.5, 1)
    else:
        bm_add_box(bm_box, -span_w * 0.5 - 0.4, span_w * 0.5 + 0.4, plane_coord - 0.55, plane_coord + 0.55, clear_h, clear_h + 1.5, 1)
    obj_from_bm(f"{prefix}_Door_Header_Housing", bm_box, col_ext, mats, parent=root)

    # 10 hojas anidadas escalonadas en profundidad (0 Z-fighting)
    leaves = []
    for i in range(N):
        z_closed_i = i * z_step
        factor = (N - 1 - i) / float(N - 1)  # i=0 -> 1.0, i=9 -> 0.0
        depth_off = (i - (N - 1) * 0.5) * 0.048  # escalonado +/-0.22 m dentro de las guías

        bm = bmesh.new()
        thick = 0.036
        if door_axis == '+X':
            # Hoja en origen local Z=[0, leaf_h]
            bm_add_box(bm, -thick * 0.5, thick * 0.5, -span_w * 0.5, span_w * 0.5, 0.0, leaf_h, 0)
            # Costillas horizontales de refuerzo (2 por hoja)
            for rz in (0.14, leaf_h * 0.5, leaf_h - 0.14):
                bm_add_box(bm, -thick * 0.9, thick * 0.9, -span_w * 0.5, span_w * 0.5, rz - 0.09, rz + 0.09, 1)
            # Banda inferior amarilla de seguridad en la hoja 0
            if i == 0:
                bm_add_box(bm, -thick * 0.95, thick * 0.95, -span_w * 0.5, span_w * 0.5, 0.0, 0.35, 2)
            leaf_loc = (plane_coord + depth_off, 0.0, z_closed_i + open_z * factor)
        else:
            bm_add_box(bm, -span_w * 0.5, span_w * 0.5, -thick * 0.5, thick * 0.5, 0.0, leaf_h, 0)
            for rz in (0.14, leaf_h * 0.5, leaf_h - 0.14):
                bm_add_box(bm, -span_w * 0.5, span_w * 0.5, -thick * 0.9, thick * 0.9, rz - 0.09, rz + 0.09, 1)
            if i == 0:
                bm_add_box(bm, -span_w * 0.5, span_w * 0.5, -thick * 0.95, thick * 0.95, 0.0, 0.35, 2)
            leaf_loc = (0.0, plane_coord + depth_off, z_closed_i + open_z * factor)

        leaf = obj_from_bm(f"{prefix}_Door_Leaf_{i + 1:02d}", bm, col_ext, mats, parent=root, loc=leaf_loc)

        # Driver en location.z vinculado a ctrl.location.z (LOCAL_SPACE)
        fcurve = leaf.driver_add("location", 2)
        drv = fcurve.driver
        drv.type = 'SCRIPTED'
        var = drv.variables.new()
        var.name = "dz"
        var.type = 'TRANSFORMS'
        t = var.targets[0]
        t.id = ctrl
        t.transform_type = 'LOC_Z'
        t.transform_space = 'LOCAL_SPACE'
        drv.expression = f"{z_closed_i:.4f} + dz * {factor:.6f}"
        leaves.append(leaf)

    return ctrl, leaves


# --------------------------------------------------------------------------- OVERHEAD CRANE BUILDER
def build_bridge_crane(name_prefix, root, col_int, travel_axis, bridge_pos, span_len,
                       z_rail_top, girder_sep, girder_w, girder_h, trolley_pos,
                       hook_z, capacity_label, mats, travel_bounds, trolley_bounds):
    """
    Construye un puente grúa de doble jácena articulado con trolley, cables dinámicos
    (driver de escala en Z que mantiene los cables exactamente enganchados al gancho) y
    bloque de gancho amarillo.
    travel_axis: 'X' (MB1: puente orientado en Y, viaja en X)
                 'Y' (MB2: puente orientado en X, viaja en Y)
    mats = [m_bridge_white, m_yellow, m_dark_steel, m_grating]
    """
    z_bridge = z_rail_top + 0.15
    z_trolley_rel = girder_h + 0.25

    # 1. Puente (doble jácena + testeros + pasarela amarilla)
    bm = bmesh.new()
    half_s = span_len * 0.5
    half_g = girder_sep * 0.5
    et_len = girder_sep + 2.4

    if travel_axis == 'X':
        # Jácenas paralelas a Y en X = +/- half_g
        for sx in (-half_g, half_g):
            bm_add_box(bm, sx - girder_w * 0.5, sx + girder_w * 0.5, -half_s, half_s, 0.0, girder_h, 0)
            # Raíl superior para el trolley
            bm_add_box(bm, sx - 0.10, sx + 0.10, -half_s + 0.6, half_s - 0.6, girder_h, girder_h + 0.18, 2)
        # Pasarela lateral de servicio + barandilla amarilla
        wx0 = half_g + girder_w * 0.5
        bm_add_box(bm, wx0, wx0 + 0.95, -half_s + 0.8, half_s - 0.8, girder_h - 0.12, girder_h, 3)
        bm_add_guardrail_path(bm, [(wx0 + 0.9, -half_s + 0.8), (wx0 + 0.9, half_s - 0.8)], girder_h, 1.1, 1, 2)
        # Testeros en Y = +/- half_s
        for sy in (-half_s, half_s):
            bm_add_box(bm, -et_len * 0.5, et_len * 0.5, sy - 0.42, sy + 0.42, -0.15, girder_h * 0.65, 2)
            for kx in (-et_len * 0.38, et_len * 0.38):
                bm_add_cyl(bm, (kx, sy, -0.05), 0.34, 0.26, segs=16, axis='Y', mat_idx=1)
        bridge_loc = (bridge_pos, 0.0, z_bridge)
    else:
        # Jácenas paralelas a X en Y = +/- half_g
        for sy in (-half_g, half_g):
            bm_add_box(bm, -half_s, half_s, sy - girder_w * 0.5, sy + girder_w * 0.5, 0.0, girder_h, 0)
            bm_add_box(bm, -half_s + 0.6, half_s - 0.6, sy - 0.10, sy + 0.10, girder_h, girder_h + 0.18, 2)
        wy0 = half_g + girder_w * 0.5
        bm_add_box(bm, -half_s + 0.8, half_s - 0.8, wy0, wy0 + 0.95, girder_h - 0.12, girder_h, 3)
        bm_add_guardrail_path(bm, [(-half_s + 0.8, wy0 + 0.9), (half_s - 0.8, wy0 + 0.9)], girder_h, 1.1, 1, 2)
        for sx in (-half_s, half_s):
            bm_add_box(bm, sx - 0.42, sx + 0.42, -et_len * 0.5, et_len * 0.5, -0.15, girder_h * 0.65, 2)
            for ky in (-et_len * 0.38, et_len * 0.38):
                bm_add_cyl(bm, (sx, ky, -0.05), 0.34, 0.26, segs=16, axis='X', mat_idx=1)
        bridge_loc = (0.0, bridge_pos, z_bridge)

    bridge = obj_from_bm(f"{name_prefix}_Bridge", bm, col_int, mats, parent=root, loc=bridge_loc)
    if travel_axis == 'X':
        add_limit_loc(bridge, min_x=travel_bounds[0], max_x=travel_bounds[1], min_y=0.0, max_y=0.0, min_z=z_bridge, max_z=z_bridge)
    else:
        add_limit_loc(bridge, min_x=0.0, max_x=0.0, min_y=travel_bounds[0], max_y=travel_bounds[1], min_z=z_bridge, max_z=z_bridge)

    # 2. Carro / Trolley
    bm_t = bmesh.new()
    tw = girder_sep + 0.65
    tl = 3.8
    th = 1.65
    if travel_axis == 'X':
        bm_add_box(bm_t, -tw * 0.5, tw * 0.5, -tl * 0.5, tl * 0.5, 0.0, 0.45, 2)
        bm_add_box(bm_t, -tw * 0.42, tw * 0.42, -tl * 0.42, tl * 0.42, 0.45, th, 1)
        bm_add_cyl(bm_t, (0.0, 0.0, 0.95), 0.55, tl * 0.72, segs=18, axis='Y', mat_idx=2)
        trolley_loc = (0.0, trolley_pos, z_trolley_rel)
    else:
        bm_add_box(bm_t, -tl * 0.5, tl * 0.5, -tw * 0.5, tw * 0.5, 0.0, 0.45, 2)
        bm_add_box(bm_t, -tl * 0.42, tl * 0.42, -tw * 0.42, tw * 0.42, 0.45, th, 1)
        bm_add_cyl(bm_t, (0.0, 0.0, 0.95), 0.55, tl * 0.72, segs=18, axis='X', mat_idx=2)
        trolley_loc = (trolley_pos, 0.0, z_trolley_rel)

    trolley = obj_from_bm(f"{name_prefix}_Trolley", bm_t, col_int, mats, parent=bridge, loc=trolley_loc)
    if travel_axis == 'X':
        add_limit_loc(trolley, min_x=0.0, max_x=0.0, min_y=trolley_bounds[0], max_y=trolley_bounds[1], min_z=z_trolley_rel, max_z=z_trolley_rel)
    else:
        add_limit_loc(trolley, min_x=trolley_bounds[0], max_x=trolley_bounds[1], min_y=0.0, max_y=0.0, min_z=z_trolley_rel, max_z=z_trolley_rel)

    # 3. Bloque de Gancho Amarillo (parent = trolley; Z local negativo)
    z_trolley_world = z_bridge + z_trolley_rel
    hz_default = hook_z - z_trolley_world  # negativo
    bm_h = bmesh.new()
    # Carcasa amarilla de poleas (top en Z=+1.15, bottom en Z=-0.65)
    bm_add_box(bm_h, -0.95, 0.95, -0.58, 0.58, -0.55, 1.15, 1)
    # Franjas oscuras de seguridad laterales
    bm_add_box(bm_h, -0.98, 0.98, -0.52, 0.52, -0.45, -0.15, 2)
    # Vástago y doble gancho forjado oscuro (Z = -0.55 .. -2.15)
    bm_add_cyl(bm_h, (0.0, 0.0, -0.95), 0.22, 0.85, segs=16, axis='Z', mat_idx=2)
    bm_add_box(bm_h, -0.78, 0.78, -0.22, 0.22, -1.75, -1.28, 2)
    bm_add_box(bm_h, -0.82, -0.48, -0.20, 0.20, -1.95, -1.22, 2)
    bm_add_box(bm_h, 0.48, 0.82, -0.20, 0.20, -1.95, -1.22, 2)
    hook = obj_from_bm(f"{name_prefix}_Hook", bm_h, col_int, mats, parent=trolley, loc=(0.0, 0.0, hz_default))
    add_limit_loc(hook, min_x=0.0, max_x=0.0, min_y=0.0, max_y=0.0, min_z=-(z_trolley_world - 5.0), max_z=-4.5)

    # 4. Cables dinámicos (malla de altura unitaria Z=[0, -1.0] en origen Z=+0.75 del trolley)
    #    Longitud exacta requerida = 0.75 - (hz + 1.15) = -0.40 - hz
    bm_c = bmesh.new()
    for cx in (-0.62, -0.22, 0.22, 0.62):
        for cy in (-0.34, 0.0, 0.34):
            bm_add_cyl(bm_c, (cx, cy, -0.5), 0.022, 1.0, segs=8, axis='Z', mat_idx=2)
    cables = obj_from_bm(f"{name_prefix}_Cables", bm_c, col_int, mats, parent=trolley, loc=(0.0, 0.0, 0.75))
    cables.scale = (1.0, 1.0, max(0.5, -0.40 - hz_default))

    fc = cables.driver_add("scale", 2)
    drv = fc.driver
    drv.type = 'SCRIPTED'
    v = drv.variables.new()
    v.name = "hz"
    v.type = 'TRANSFORMS'
    t = v.targets[0]
    t.id = hook
    t.transform_type = 'LOC_Z'
    t.transform_space = 'LOCAL_SPACE'
    drv.expression = "max(0.5, -0.40 - hz)"

    return bridge, trolley, hook, cables


# --------------------------------------------------------------------------- 3D SPACEX LOGO HELPER
def create_3d_text_mesh(name, text_str, size, extrude, col, mat, parent, loc, rot_euler):
    curve_data = bpy.data.curves.new(name=f"{name}_Curve", type='FONT')
    curve_data.body = text_str
    curve_data.align_x = 'CENTER'
    curve_data.align_y = 'CENTER'
    curve_data.size = size
    curve_data.space_character = 1.45
    curve_data.extrude = extrude
    curve_data.bevel_depth = 0.0       # M0.6: flatten logo (no bevel)
    curve_data.resolution_u = 2        # crisp low-poly curve subdivision (< 1,000 tris)
    obj = bpy.data.objects.new(f"{name}_FONT_TMP", curve_data)
    col.objects.link(obj)
    obj.location = loc
    obj.rotation_euler = rot_euler
    obj.parent = parent
    # Convertir a malla limpia para WebGL/EEVEE sin dependencias de fuente
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(obj.evaluated_get(deps))
    # M0.6: planar dissolve 5 deg -> reduces MB1_SpaceX_Logo_3D from 7,448 to < 1,000 tris
    bm_txt = bmesh.new()
    bm_txt.from_mesh(me)
    bmesh.ops.dissolve_limit(bm_txt, angle_limit=math.radians(5.0), use_dissolve_boundaries=False, verts=bm_txt.verts, edges=bm_txt.edges)
    bmesh.ops.triangulate(bm_txt, faces=bm_txt.faces)
    bm_txt.to_mesh(me)
    bm_txt.free()
    me.name = name
    me.materials.append(mat)
    mesh_obj = bpy.data.objects.new(name, me)
    col.objects.link(mesh_obj)
    mesh_obj.location = loc
    mesh_obj.rotation_euler = rot_euler
    mesh_obj.parent = parent
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.curves.remove(curve_data)
    return mesh_obj


# --------------------------------------------------------------------------- MEGA BAY 1 BUILDER
def build_megabay_1(mb_col, col_ext, col_int, mats):
    """
    Actualiza Mega Bay 1 (MB1_, puerta en +X):
    - Reemplaza MB1_Volumen_Principal (macizo) por paredes huecas (ext antracita + int chapa grecada clara).
    - Reemplaza MB1_Porton_Enrollable por portón telescópico de 10 hojas (`MB1_Door_Ctrl`).
    - Construye el interior completo de la Bahía de Boosters (0 vehículos!).
    """
    # Reusar o crear MB1_Root limpio (evitar MB1_Root.001 en ejecuciones idempotentes)
    old_root = bpy.data.objects.get("MB1_Root")
    if old_root is not None:
        root = old_root
        root.location = MB1_CENTER
        move_obj_to_col(root, col_ext)
    else:
        root = make_empty("MB1_Root", col_ext, loc=MB1_CENTER, display_size=4.0)

    # Reasignar objetos existentes MB1_ a col_ext y eliminar los macizos/obsoletos a reconstruir
    preserve_ext_prefixes = (
        "MB1_Machon_", "MB1_Dintel_", "MB1_Porton_Marcos_Guias",
        "MB1_Mensula_", "MB1_HVAC_", "MB1_Balizas",
        "MB1_Cubierta_Membrana", "MB1_Losa_Cubierta", "MB1_Peto",
    )
    for o in list(mb_col.all_objects):
        if not o.name.startswith("MB1_") or o == root:
            continue
        if o.name.startswith(preserve_ext_prefixes):
            move_obj_to_col(o, col_ext)
            parent_keep_world(o, root)
        else:
            bpy.data.objects.remove(o, do_unlink=True)
    # También limpiar cualquier objeto residual en col_int (MB1_Interior) o MB1_Exterior
    for c_tmp in (col_int, col_ext):
        for o in list(c_tmp.objects):
            if o == root or o.name.startswith(preserve_ext_prefixes):
                continue
            bpy.data.objects.remove(o, do_unlink=True)
    # Purge orphan meshes so rebuilt MB1_* keep clean names without .001 suffixes
    for _ in range(2):
        for me_o in list(bpy.data.meshes):
            if me_o.users == 0:
                bpy.data.meshes.remove(me_o)

    # Dimensiones locales respecto a MB1_Root (-186.0, 64.0, 0.0):
    # Outer walls: x in [-18.40, +18.40], y in [-19.40, +19.40], door recess plane x = +15.40
    # Door opening between Machones: y in [-8.00, +8.00], z in [0.00, 68.00]
    # Rear_Service_Door (-X): y in [-2.25, +2.25], z in [0.00, 6.00] (world X=-204.85, Y=[61.75, 66.25])
    # Clear inside walls: x in [-17.85, +15.35], y in [-18.85, +18.85], z in [0.00, 76.00]
    m_ext_chapa = bpy.data.materials.get("MB_Chapa_Antracita") or mats["ext_anthracite"]
    m_zoc = bpy.data.materials.get("MB_Zocalo") or mats["steel_dark"]
    m_acero = bpy.data.materials.get("MB_Acero_Grafito") or mats["steel_dark"]

    # 0a. CAPA 1 — MB1_Zocalo_Remates (reconstruido con vano Rear_Service_Door Y∈[-2.25,+2.25] en -X)
    bm_zoc = bmesh.new()
    zt, hz, z0 = 0.18, 2.6, -0.05
    wx0, wx1, wy0, wy1 = -18.40, 18.40, -19.40, 19.40
    lx, ly = wx1 - wx0, wy1 - wy0
    # -Y y +Y zócalos completos
    bm_add_box(bm_zoc, wx0 - zt, wx1 + zt, wy0 - zt, wy0, z0, z0 + hz, 0)
    bm_add_box(bm_zoc, wx0 - zt, wx1 + zt, wy1, wy1 + zt, z0, z0 + hz, 0)
    # -X zócalo partido alrededor de Rear_Service_Door Y∈[-2.25, +2.25]
    bm_add_box(bm_zoc, wx0 - zt, wx0, wy0 - zt, -2.25, z0, z0 + hz, 0)
    bm_add_box(bm_zoc, wx0 - zt, wx0, 2.25, wy1 + zt, z0, z0 + hz, 0)
    # +X zócalo flanqueando portón Megadoor Y∈[-8.0, +8.0]
    bm_add_box(bm_zoc, wx1, wx1 + zt, wy0, -8.0, z0, z0 + hz, 0)
    bm_add_box(bm_zoc, wx1, wx1 + zt, 8.0, wy1, z0, z0 + hz, 0)
    for cx, cy in ((wx0, wy0), (wx1, wy0), (wx0, wy1), (wx1, wy1)):
        bm_add_box(bm_zoc, cx - 0.35, cx + 0.35, cy - 0.35, cy + 0.35, z0, 76.0, 0)
    obj_from_bm("MB1_Zocalo_Remates", bm_zoc, col_ext, [m_zoc], parent=root)

    # 0b. CAPA 2 — MB1_Exoesqueleto (reconstruido con columna central -X partida a jambas Y_loc=±2.60 m y vano Z<=6.5 m)
    bm_exo = bmesh.new()
    w_col, w_ch, w_dg, w_ps = 1.25, 0.62, 0.28, 0.45
    exo_off, arm = 0.32, 3.6
    chords = [12.5 * k for k in range(1, 7)]
    for cx, cy in ((-19.0 + w_col / 2, -20.0 + w_col / 2), (19.0 - w_col / 2, -20.0 + w_col / 2),
                   (-19.0 + w_col / 2, 20.0 - w_col / 2), (19.0 - w_col / 2, 20.0 - w_col / 2)):
        bm_add_box(bm_exo, cx - w_col / 2, cx + w_col / 2, cy - w_col / 2, cy + w_col / 2, z0, 82.4, 0)
        bm_add_box(bm_exo, cx - (w_col + 0.6) / 2, cx + (w_col + 0.6) / 2, cy - (w_col + 0.6) / 2, cy + (w_col + 0.6) / 2, z0, z0 + 0.8, 0)

    def _face_frame(P, U, N, posts, pattern, skip=None, skip_bottom=None):
        P, U, N = Vector(P), Vector(U), Vector(N)
        off = N * exo_off
        pt = lambda u, z: P + U * u + off + Vector((0, 0, z))
        ok = lambda u0, u1: skip is None or not (u1 > skip[0] and u0 < skip[1])
        ok_b = lambda u0, u1, za: not (skip_bottom is not None and za <= skip_bottom[2] and u1 > skip_bottom[0] and u0 < skip_bottom[1])
        levels = [z0 + 2.6] + chords
        for z in chords:
            for a, b in zip(posts[:-1], posts[1:]):
                if ok(a, b):
                    bm_add_beam(bm_exo, pt(a, z), pt(b, z), w_ch, w_ch, 0)
        for u in posts[1:-1]:
            bm_add_beam(bm_exo, pt(u, z0 + 2.6), pt(u, chords[-1]), w_ps, w_ps, 0)
        for za, zb in zip(levels[:-1], levels[1:]):
            for a, b in zip(posts[:-1], posts[1:]):
                if not ok(a, b) or not ok_b(a, b, za):
                    continue
                mid = 0.5 * (a + b)
                if pattern == 'N':
                    continue
                elif pattern == 'K':
                    bm_add_beam(bm_exo, pt(a, za), pt(mid, zb), w_dg, w_dg, 0)
                    bm_add_beam(bm_exo, pt(b, za), pt(mid, zb), w_dg, w_dg, 0)
                else:
                    bm_add_beam(bm_exo, pt(a, za), pt(b, zb), w_dg, w_dg, 0)
                    bm_add_beam(bm_exo, pt(b, za), pt(a, zb), w_dg, w_dg, 0)

    posts_x = [0.0, lx * 0.25, lx * 0.5, lx * 0.75, lx]
    posts_y_std = [0.0, ly * 0.25, ly * 0.5, ly * 0.75, ly]
    u_r0, u_r1 = ly * 0.5 - 2.60, ly * 0.5 + 2.60
    rear_posts_y = [0.0, ly * 0.25, u_r0, u_r1, ly * 0.75, ly]
    u_d0, u_d1 = (-8.0 - 1.1) - wy0, (8.0 + 1.1) - wy0
    door_posts = [0.0, u_d0 * 0.5, u_d0, u_d1, u_d1 + (ly - u_d1) * 0.5, ly]
    _face_frame((wx0, wy0, 0), (1, 0, 0), (0, -1, 0), posts_x, 'K')
    _face_frame((wx0, wy1, 0), (1, 0, 0), (0, 1, 0), posts_x, 'K')
    _face_frame((wx1, wy0, 0), (0, 1, 0), (1, 0, 0), door_posts, 'N', skip=(u_d0, u_d1))
    _face_frame((wx0, wy0, 0), (0, 1, 0), (-1, 0, 0), rear_posts_y, 'X', skip_bottom=(u_r0, u_r1, 6.5))
    # Header and full-height bottom jambs around Rear_Service_Door on -X exoskeleton
    bm_add_beam(bm_exo, (wx0 - exo_off, -2.60, 6.5), (wx0 - exo_off, 2.60, 6.5), w_ch, w_ch, 0)
    bm_add_beam(bm_exo, (wx0 - exo_off, -2.60, z0), (wx0 - exo_off, -2.60, 6.5), w_ps, w_ps, 0)
    bm_add_beam(bm_exo, (wx0 - exo_off, 2.60, z0), (wx0 - exo_off, 2.60, 6.5), w_ps, w_ps, 0)
    # Cordón perimetral superior bajo el mirador/MCC (Z=75.90)
    for p0, p1 in (
        ((wx0 - exo_off, wy0 - exo_off), (wx1 + exo_off, wy0 - exo_off)),
        ((wx0 - exo_off, wy0 - exo_off), (wx0 - exo_off, wy1 + exo_off)),
        ((wx1 + exo_off, wy0 - exo_off), (wx1 + exo_off, wy1 + exo_off)),
        ((wx0 - exo_off, wy1 + exo_off), (wx1 + exo_off, wy1 + exo_off)),
    ):
        bm_add_beam(bm_exo, (p0[0], p0[1], 75.90), (p1[0], p1[1], 75.90), 0.7, 0.7, 0)
    # Barandillas de galería en las puntas de las ménsulas (±Y)
    for sy_s, yw in ((-1, wy0), (1, wy1)):
        yr = yw + sy_s * arm
        for zc in chords:
            bm_add_beam(bm_exo, (wx0 - 0.2, yr, zc), (wx1 + 0.2, yr, zc), 0.4, 0.5, 0)
            bm_add_beam(bm_exo, (wx0 - 0.2, yr, zc + 1.1), (wx1 + 0.2, yr, zc + 1.1), 0.08, 0.08, 0)
            bm_add_beam(bm_exo, (wx0, yw + sy_s * arm * 0.5, zc - 0.05), (wx1, yw + sy_s * arm * 0.5, zc - 0.05), 0.25, 0.3, 0)
    obj_from_bm("MB1_Exoesqueleto", bm_exo, col_ext, [m_acero], parent=root)

    # 0c. M0.6: MB1_Lounge_Canto_Forjado recortado (huecos ventana MCC X∈[-11,-7],Y∈[-5,5] y ascensor NW X∈[-17.70,-14.42],Y∈[-18.40,-15.20])
    #     + MB1_MCC_Glazing_Band (reemplaza MB1_Coronacion_Chapa macizo en Z∈[76.60, 81.00])
    bm_cf = bmesh.new()
    cf_x0, cf_x1, cf_y0, cf_y1 = wx0 - 0.15, wx1 + 0.15, wy0 - 0.15, wy1 + 0.15
    bm_add_box(bm_cf, cf_x0, -14.42, -15.20, cf_y1, 76.00, 76.60, 0)
    bm_add_box(bm_cf, -14.42, -11.00, cf_y0, cf_y1, 76.00, 76.60, 0)
    bm_add_box(bm_cf, -11.00, -7.00, cf_y0, -5.00, 76.00, 76.60, 0)
    bm_add_box(bm_cf, -11.00, -7.00, 5.00, cf_y1, 76.00, 76.60, 0)
    bm_add_box(bm_cf, -7.00, cf_x1, cf_y0, cf_y1, 76.00, 76.60, 0)
    obj_from_bm("MB1_Lounge_Canto_Forjado", bm_cf, col_ext, [m_zoc], parent=root)

    m_mcc_glass = make_pbr_mat("MB1_MCC_Glass_WebGL", "#223446", metallic=0.10, roughness=0.36, alpha=0.22)
    if hasattr(m_mcc_glass, "surface_render_method"):
        m_mcc_glass.surface_render_method = 'BLENDED'
    bm_gb = bmesh.new()
    bm_gm = bmesh.new()
    zg0, zg1 = 76.60, 81.00
    bm_add_box(bm_gb, wx0, wx1, wy0 - 0.04, wy0 + 0.04, zg0, zg1, 0)
    bm_add_box(bm_gb, wx0, wx1, wy1 - 0.04, wy1 + 0.04, zg0, zg1, 0)
    bm_add_box(bm_gb, wx0 - 0.04, wx0 + 0.04, wy0, wy1, zg0, zg1, 0)
    bm_add_box(bm_gb, wx1 - 0.04, wx1 + 0.04, wy0, wy1, zg0, zg1, 0)
    for k in range(9):
        xm = wx0 + lx * k / 8.0
        bm_add_box(bm_gm, xm - 0.12, xm + 0.12, wy0 - 0.12, wy0 + 0.12, zg0, zg1, 0)
        bm_add_box(bm_gm, xm - 0.12, xm + 0.12, wy1 - 0.12, wy1 + 0.12, zg0, zg1, 0)
    for k in range(9):
        ym = wy0 + ly * k / 8.0
        bm_add_box(bm_gm, wx0 - 0.12, wx0 + 0.12, ym - 0.12, ym + 0.12, zg0, zg1, 0)
        bm_add_box(bm_gm, wx1 - 0.12, wx1 + 0.12, ym - 0.12, ym + 0.12, zg0, zg1, 0)
    obj_from_bm("MB1_MCC_Glazing_Band", bm_gb, col_ext, [m_mcc_glass], parent=root)
    obj_from_bm("MB1_MCC_Glazing_Mullions", bm_gm, col_ext, [m_acero], parent=root)

    # 1. CAPA 3 — ENVOLVENTE EXTERIOR HUECA (puerta +X y Rear_Service_Door -X 100% PERFORADAS!)
    bm_ext = bmesh.new()
    # Muro trasero -X: perforado en Y∈[-2.25, +2.25], Z∈[0.00, 6.00]
    bm_add_box(bm_ext, -18.40, -18.00, -19.40, -2.25, -0.05, 76.00, 0)
    bm_add_box(bm_ext, -18.40, -18.00, 2.25, 19.40, -0.05, 76.00, 0)
    bm_add_box(bm_ext, -18.40, -18.00, -2.25, 2.25, 6.00, 76.00, 0)
    # Muro lateral -Y: x [-18.40, +15.40], y [-19.40, -19.00], z [-0.05, 76.00]
    bm_add_box(bm_ext, -18.40, 15.40, -19.40, -19.00, -0.05, 76.00, 0)
    # Muro lateral +Y: x [-18.40, +15.40], y [+19.00, +19.40], z [-0.05, 76.00]
    bm_add_box(bm_ext, -18.40, 15.40, 19.00, 19.40, -0.05, 76.00, 0)
    # Muro frontal interno +X SOLO en laterales fuera del vano y dintel superior (vano Y[-8,+8], Z[0,68] 100% LIBRE!)
    bm_add_box(bm_ext, 15.05, 15.40, -19.40, -8.00, -0.05, 76.00, 0)
    bm_add_box(bm_ext, 15.05, 15.40, 8.00, 19.40, -0.05, 76.00, 0)
    bm_add_box(bm_ext, 15.05, 15.40, -8.00, 8.00, 68.00, 76.00, 0)
    obj_from_bm("MB1_Shell_Exterior_Hueca", bm_ext, col_ext, [m_ext_chapa], parent=root)

    # 2. PORTÓN TELESCÓPICO FUNCIONAL DE 10 HOJAS (plano X = +15.50, ancho Y = 14.8 m, H = 66.4 m)
    door_mats = [mats["megadoor_fabric"], mats["steel_dark"], mats["safety_yellow"]]
    door_ctrl, _ = build_telescopic_door(
        "MB1", root, col_ext, door_axis='+X', plane_coord=15.50,
        span_w=14.80, clear_h=66.40, mats=door_mats,
        open_z=DOOR_DEFAULT_OPEN_Z, max_z=DOOR_MAX_OPEN_Z
    )

    # 3. LOSA DE HORMIGÓN INTERIOR + SEÑALIZACIÓN AMARILLA SPMT + ANILLOS DE PUESTOS VACÍOS
    bm_fl = bmesh.new()
    # Losa principal (Z = -0.30 .. +0.015 para evitar Z-fighting con SF_Explanada_SW en Z=-0.02)
    bm_add_box(bm_fl, -18.00, 18.40, -19.00, 19.00, -0.30, 0.015, 0)
    # Rejilla de drenaje lineal junto al portón
    bm_add_box(bm_fl, 14.35, 14.85, -7.8, 7.8, 0.010, 0.020, 2)
    # Juntas de dilatación en cuadrícula
    for gx in range(-16, 16, 4):
        bm_add_box(bm_fl, gx - 0.025, gx + 0.025, -18.5, 18.5, 0.012, 0.019, 2)
    for gy in range(-16, 20, 4):
        bm_add_box(bm_fl, -17.5, 15.2, gy - 0.025, gy + 0.025, 0.012, 0.019, 2)
    # Líneas amarillas del pasillo SPMT de 14 m (Y = +/- 7.0 m, desde centro hasta exterior portón)
    for sy in (-7.0, 7.0):
        bm_add_box(bm_fl, -3.2, 18.2, sy - 0.14, sy + 0.14, 0.015, 0.024, 1)
    # Línea central discontinua del carril SPMT
    for dx in range(-2, 18, 3):
        bm_add_box(bm_fl, dx, dx + 1.6, -0.09, 0.09, 0.015, 0.024, 1)
    # Franja de advertencia en el umbral del portón
    bm_add_box(bm_fl, 15.10, 15.40, -7.4, 7.4, 0.015, 0.024, 1)
    # Carril amarillo de entrada desde Rear_Service_Door (X=-18.4..-11.8, Y=±2.25)
    for sy in (-2.25, 2.25):
        bm_add_box(bm_fl, -18.40, -11.80, sy - 0.10, sy + 0.10, 0.015, 0.024, 1)
    # Anillos pintados amarillos alrededor de los 3 workstands traseros (Opción A: C en -6.40) y las 2 mesas giratorias
    for wx, wy in ((-9.4, -12.0), (-6.4, 0.0), (-9.4, 12.0)):
        bm_add_ring_sector(bm_fl, wx, wy, 0.015, 0.023, 5.45, 5.65, 0, 360, segs=36, mat_idx=1)
    for ty in (-12.6, 12.6):
        bm_add_ring_sector(bm_fl, 8.6, ty, 0.015, 0.023, 5.45, 5.65, 0, 360, segs=36, mat_idx=1)
    obj_from_bm("MB1_Int_Floor_Slab", bm_fl, col_int, [mats["mb1_concrete"], mats["safety_yellow"], mats["steel_dark"]], parent=root)

    # 4. 4 PAREDES INTERIORES SEPARADAS DE CHAPA GRECADA CLARA + CORREAS HORIZONTALES (Wall Girts)
    wall_mats = [mats["mb1_liner"], mats["steel_dark"]]
    girt_zs = [1.8 + 1.85 * k for k in range(40)]  # Z = 1.8 .. 73.95 m

    # CAPA 4 — Muro interior -X (trasero), perforado para Rear_Service_Door Y∈[-2.25,+2.25], Z∈[0.0,6.0]
    bm = bmesh.new()
    bm_add_box(bm, -17.98, -17.85, -18.95, -2.25, 0.0, 75.95, 0)
    bm_add_box(bm, -17.98, -17.85, 2.25, 18.95, 0.0, 75.95, 0)
    bm_add_box(bm, -17.98, -17.85, -2.25, 2.25, 6.00, 75.95, 0)
    for gz in girt_zs:
        if gz < 6.10:
            bm_add_box(bm, -17.85, -17.64, -18.85, -2.25, gz - 0.08, gz + 0.08, 1)
            bm_add_box(bm, -17.85, -17.64, 2.25, 18.85, gz - 0.08, gz + 0.08, 1)
        else:
            bm_add_box(bm, -17.85, -17.64, -18.85, 18.85, gz - 0.08, gz + 0.08, 1)
    obj_from_bm("MB1_Int_Wall_NegX", bm, col_int, wall_mats, parent=root)

    # Muro interior +X (con vano 100% abierto Y[-8,+8] Z[0,68])
    bm = bmesh.new()
    bm_add_box(bm, 14.92, 15.05, -18.95, -8.00, 0.0, 75.95, 0)
    bm_add_box(bm, 14.92, 15.05, 8.00, 18.95, 0.0, 75.95, 0)
    bm_add_box(bm, 14.92, 15.05, -8.00, 8.00, 68.00, 75.95, 0)
    for gz in girt_zs:
        bm_add_box(bm, 14.72, 14.92, -18.85, -8.05, gz - 0.08, gz + 0.08, 1)
        bm_add_box(bm, 14.72, 14.92, 8.05, 18.85, gz - 0.08, gz + 0.08, 1)
        if gz >= 68.4:
            bm_add_box(bm, 14.72, 14.92, -8.05, 8.05, gz - 0.08, gz + 0.08, 1)
    obj_from_bm("MB1_Int_Wall_PosX", bm, col_int, wall_mats, parent=root)

    # Muro interior -Y
    bm = bmesh.new()
    bm_add_box(bm, -17.95, 15.05, -18.98, -18.85, 0.0, 75.95, 0)
    for gz in girt_zs:
        bm_add_box(bm, -17.85, 14.95, -18.85, -18.64, gz - 0.08, gz + 0.08, 1)
    obj_from_bm("MB1_Int_Wall_NegY", bm, col_int, wall_mats, parent=root)

    # Muro interior +Y
    bm = bmesh.new()
    bm_add_box(bm, -17.95, 15.05, 18.85, 18.98, 0.0, 75.95, 0)
    for gz in girt_zs:
        bm_add_box(bm, -17.85, 14.95, 18.64, 18.85, gz - 0.08, gz + 0.08, 1)
    obj_from_bm("MB1_Int_Wall_PosY", bm, col_int, wall_mats, parent=root)

    # 5. ESTRUCTURA PRIMARIA PERIMETRAL (Mega-columnas, arriostramientos X, dintel celosía puerta +X, 7 cerchas techo)
    bm_st = bmesh.new()
    xs_col = [-17.55, -12.15, -6.75, -1.35, 4.05, 9.45, 14.65]
    ys_col = [-18.55, -13.30, -8.15, 0.0, 8.15, 13.30, 18.55]

    # Columnas en paredes -Y y +Y
    for x in xs_col:
        for y in (-18.55, 18.55):
            bm_add_box(bm_st, x - 0.38, x + 0.38, y - 0.38, y + 0.38, 0.0, 75.8, 0)
            bm_add_box(bm_st, x - 0.62, x + 0.62, y - 0.62, y + 0.62, 0.0, 0.22, 0)
    # CAPA 5 — Columnas en pared trasera -X (columna central partida a jambas Y_loc=±2.60 m + dintel Z∈[6.0,6.55])
    for y in (-13.30, -8.15, -2.60, 2.60, 8.15, 13.30):
        bm_add_box(bm_st, -17.93, -17.17, y - 0.38, y + 0.38, 0.0, 75.8, 0)
    bm_add_box(bm_st, -18.02, -17.17, -2.60, 2.60, 6.00, 6.55, 0)
    # Jamb trim framing Rear_Service_Door (Y∈[-2.25, +2.25], Z∈[0.0, 6.0])
    bm_add_box(bm_st, -18.42, -17.82, -2.42, -2.25, 0.0, 6.00, 0)
    bm_add_box(bm_st, -18.42, -17.82, 2.25, 2.42, 0.0, 6.00, 0)
    # Columnas jambas portón +X
    for y in (-13.30, -8.25, 8.25, 13.30):
        bm_add_box(bm_st, 14.27, 15.03, y - 0.42, y + 0.42, 0.0, 75.8, 0)

    # Arriostramientos diagonales X cada 12 m en paredes perimetrales
    z_tiers = [0.0, 12.0, 24.0, 36.0, 48.0, 60.0, 72.0]
    for za, zb in zip(z_tiers[:-1], z_tiers[1:]):
        for y in (-18.45, 18.45):
            for xa, xb in ((xs_col[0], xs_col[1]), (xs_col[2], xs_col[3]), (xs_col[4], xs_col[5])):
                bm_add_beam(bm_st, (xa, y, za), (xb, y, zb), 0.28, 0.28, 0)
                bm_add_beam(bm_st, (xb, y, za), (xa, y, zb), 0.28, 0.28, 0)
        for ya, yb in ((ys_col[0], ys_col[1]), (ys_col[5], ys_col[6])):
            bm_add_beam(bm_st, (-17.45, ya, za), (-17.45, yb, zb), 0.28, 0.28, 0)
            bm_add_beam(bm_st, (-17.45, yb, za), (-17.45, ya, zb), 0.28, 0.28, 0)

    # Gran viga celosía de dintel sobre el portón +X (Z = 67.6 .. 70.6 m, Y = -8.4 .. +8.4 m)
    bm_add_pratt_truss(bm_st, (14.65, -8.4), (14.65, 8.4), 67.8, 70.6, bays=8, chord=0.42, web=0.24, mat_idx=0)
    obj_from_bm("MB1_Struct_Primary_Steel", bm_st, col_int, [mats["steel_dark"]], parent=root)

    # 7 Cerchas de cubierta + techo interior grecado (Z = 72.8 .. 75.85 m)
    # M0.6: Recorte ventana inclinada MCC (X∈[-11,-7], Y∈[-5,5]) y hueco ascensor NW (X∈[-17.70,-14.42], Y∈[-18.40,-15.20])
    bm_rf = bmesh.new()
    for tx in (-16.6, -11.4, -6.2, -1.0, 4.2, 9.4, 14.2):
        y_start = -15.0 if abs(tx - (-16.6)) < 0.05 else -18.4
        bays_t = 11 if abs(tx - (-16.6)) < 0.05 else 12
        bm_add_pratt_truss(bm_rf, (tx, y_start), (tx, 18.4), 72.8, 75.6, bays=bays_t, chord=0.38, web=0.22, mat_idx=0)
    # Correas longitudinales de techo en X (recorte purlin py=-16 en Z=75.65 para ascensor NW y py∈{-4,0,4} para ventana MCC X∈[-11,-7])
    for py in range(-16, 18, 4):
        if py == -16:
            bm_add_beam(bm_rf, (-14.42, py, 75.65), (14.8, py, 75.65), 0.18, 0.22, 0)
        elif -4 <= py <= 4:
            bm_add_beam(bm_rf, (-17.5, py, 75.65), (-11.0, py, 75.65), 0.18, 0.22, 0)
            bm_add_beam(bm_rf, (-7.0, py, 75.65), (14.8, py, 75.65), 0.18, 0.22, 0)
        else:
            bm_add_beam(bm_rf, (-17.5, py, 75.65), (14.8, py, 75.65), 0.18, 0.22, 0)
    # Chapa grecada techo interior con huecos para ascensor NW y ventana inclinada MCC
    bm_add_box(bm_rf, -17.95, -14.42, -15.20, 18.95, 75.78, 75.95, 1)
    bm_add_box(bm_rf, -14.42, -11.00, -18.95, 18.95, 75.78, 75.95, 1)
    bm_add_box(bm_rf, -11.00, -7.00, -18.95, -5.00, 75.78, 75.95, 1)
    bm_add_box(bm_rf, -11.00, -7.00, 5.00, 18.95, 75.78, 75.95, 1)
    bm_add_box(bm_rf, -7.00, 15.05, -18.95, 18.95, 75.78, 75.95, 1)
    obj_from_bm("MB1_Struct_Roof_Trusses", bm_rf, col_int, [mats["steel_white"], mats["mb1_liner"]], parent=root)

    # 6. 3 WORKSTANDS DODECAGONALES ELEVADOS TRASEROS (Opción A: C en -6.40, todos a Z=+0.025 m!)
    bm_ws = bmesh.new()
    stand_positions = ((-9.40, -12.0), (-6.40, 0.0), (-9.40, 12.0))
    stand_z = 0.025
    for stand_x, sy in stand_positions:
        # Anillo dodecagonal superior (Ø_in=9.0 -> R_in=4.50, R_out=5.25, H=3.20)
        bm_add_ring_sector(bm_ws, stand_x, sy, 2.65 + stand_z, 3.22 + stand_z, 4.50, 5.25, 0, 360, segs=12, mat_idx=0)
        # Borde interior amarillo de seguridad y 12 mordazas de apoyo para aft skirt (vacías!)
        bm_add_ring_sector(bm_ws, stand_x, sy, 3.22 + stand_z, 3.30 + stand_z, 4.48, 4.66, 0, 360, segs=12, mat_idx=2)
        for k in range(12):
            ang = math.radians(k * 30.0)
            ca, sa = math.cos(ang), math.sin(ang)
            lx_p = stand_x + 4.92 * ca
            ly_p = sy + 4.92 * sa
            bm_add_box(bm_ws, lx_p - 0.18, lx_p + 0.18, ly_p - 0.18, ly_p + 0.18, stand_z, 2.75 + stand_z, 0)
            bm_add_box(bm_ws, lx_p - 0.34, lx_p + 0.34, ly_p - 0.34, ly_p + 0.34, stand_z, 0.12 + stand_z, 0)
            lx2 = stand_x + 5.35 * ca
            ly2 = sy + 5.35 * sa
            bm_add_beam(bm_ws, (lx2, ly2, 0.15 + stand_z), (lx_p, ly_p, 2.60 + stand_z), 0.14, 0.14, 0)
            cx_p = stand_x + 4.78 * ca
            cy_p = sy + 4.78 * sa
            bm_add_box(bm_ws, cx_p - 0.22, cx_p + 0.22, cy_p - 0.22, cy_p + 0.22, 3.22 + stand_z, 3.55 + stand_z, 2)

    # Entreplanta inferior de servicio Z = 3.2 m (despejada frente a Rear_Service_Door Y∈[-2.55,+2.55] y Workstand_C |Y|<5.6!)
    bm_add_box(bm_ws, -17.5, -14.6, -18.2, -2.55, 2.95, 3.22, 1)
    bm_add_box(bm_ws, -17.5, -14.6, 2.55, 18.2, 2.95, 3.22, 1)
    for fy in (-6.0, 6.0):
        bm_add_box(bm_ws, -14.6, -3.7, fy - 0.90, fy + 0.90, 2.95, 3.22, 1)
    # Franja frontal de entreplanta flanqueando Workstand_C
    bm_add_box(bm_ws, -4.3, -3.3, -18.2, -5.6, 2.95, 3.22, 1)
    bm_add_box(bm_ws, -4.3, -3.3, 5.6, 18.2, 2.95, 3.22, 1)
    for y0, y1 in ((-18.0, -11.5), (-9.5, -5.7), (5.7, 9.5), (11.5, 18.0)):
        bm_add_guardrail_path(bm_ws, [(-3.35, y0), (-3.35, y1)], 3.22, 1.12, 3, 0)
    obj_from_bm(
        "MB1_Rear_Booster_Workstands_3x", bm_ws, col_int,
        [mats["steel_workstand"], mats["deck_grating"], mats["safety_yellow"], mats["steel_white"]],
        parent=root
    )

    # 7. 2 MESAS GIRATORIAS MOTORIZADAS FRONTALES (Ø 10.2 m, VACÍAS!) + MÁSTILES DE SOLDADURA
    tt_mats = [mats["turntable_dark"], mats["steel_workstand"], mats["safety_yellow"], mats["steel_white"]]
    for tag, ty, wel_y in (("L", -12.6, -17.3), ("R", 12.6, 17.3)):
        # Base fija empotrada
        bm_b = bmesh.new()
        bm_add_cyl(bm_b, (8.6, ty, 0.10), 5.25, 0.20, segs=36, mat_idx=1)
        bm_add_ring_sector(bm_b, 8.6, ty, 0.02, 0.24, 5.12, 5.32, 0, 360, segs=36, mat_idx=2)
        # 4 motores reductores perimetrales
        for ang_d in (45, 135, 225, 315):
            a = math.radians(ang_d)
            mx, my = 8.6 + 5.45 * math.cos(a), ty + 5.45 * math.sin(a)
            bm_add_box(bm_b, mx - 0.45, mx + 0.45, my - 0.35, my + 0.35, 0.0, 0.52, 1)
        obj_from_bm(f"MB1_Turntable_Base_{tag}", bm_b, col_int, tt_mats, parent=root)

        # Disco rotativo articulable en Z (centrado en (8.6, ty, 0.0))
        bm_d = bmesh.new()
        bm_add_cyl(bm_d, (0.0, 0.0, 0.36), 5.10, 0.36, segs=36, mat_idx=0)
        bm_add_ring_sector(bm_d, 0.0, 0.0, 0.54, 0.58, 4.42, 4.62, 0, 360, segs=36, mat_idx=2)
        for k in range(8):
            a = math.radians(k * 45.0)
            ca, sa = math.cos(a), math.sin(a)
            bm_add_beam(bm_d, (0.8 * ca, 0.8 * sa, 0.55), (4.8 * ca, 4.8 * sa, 0.55), 0.12, 0.04, 1)
            # Mordaza vacía de anillo Ø9m
            bm_add_box(bm_d, 4.55 * ca - 0.25, 4.55 * ca + 0.25, 4.55 * sa - 0.25, 4.55 * sa + 0.25, 0.54, 0.86, 2)
        obj_from_bm(f"MB1_Turntable_Disk_{tag}", bm_d, col_int, tt_mats, parent=root, loc=(8.6, ty, 0.0))

        # Mástil de soldadura robótica vertical (28 m)
        bm_w = bmesh.new()
        wx = 2.8
        bm_add_box(bm_w, wx - 0.65, wx + 0.65, wel_y - 0.65, wel_y + 0.65, 0.0, 0.40, 1)
        bm_add_box(bm_w, wx - 0.48, wx + 0.48, wel_y - 0.48, wel_y + 0.48, 0.40, 28.0, 3)
        # Carro soldador con brazo articulado amarillo apuntando hacia la mesa giratoria
        dir_y = 1.0 if ty > wel_y else -1.0
        bm_add_box(bm_w, wx - 0.65, wx + 0.65, wel_y - 0.65, wel_y + 0.65, 11.2, 13.0, 2)
        bm_add_beam(bm_w, (wx, wel_y, 12.1), (wx + 2.4, wel_y + dir_y * 2.2, 12.1), 0.35, 0.35, 2)
        obj_from_bm(f"MB1_Robotic_Welder_Mast_{tag}", bm_w, col_int, tt_mats, parent=root)

    # 8. VIGA FRONTAL NEGRA CORPORATIVA "SPACEX" (Opción A: tramo central +3.20 m East -> X∈[-0.55,+0.25], Z=4.55..6.05 m)
    bm_sx = bmesh.new()
    # Alas laterales (|Y| ∈ [5.6, 17.6]) en X = [-3.75, -2.95]
    for y0_w, y1_w in ((-17.6, -5.6), (5.6, 17.6)):
        bm_add_box(bm_sx, -3.75, -2.95, y0_w, y1_w, 4.55, 6.05, 0)
        bm_add_box(bm_sx, -3.80, -2.90, y0_w, y1_w, 4.50, 4.58, 1)
        bm_add_box(bm_sx, -3.80, -2.90, y0_w, y1_w, 6.02, 6.10, 1)
    # Vigas de retorno laterales uniendo alas con tramo central adelantado (+3.20 m East)
    for ry in (-5.75, 5.75):
        bm_add_box(bm_sx, -3.75, 0.25, ry - 0.25, ry + 0.25, 4.55, 6.05, 0)
        bm_add_box(bm_sx, -3.80, 0.30, ry - 0.30, ry + 0.30, 4.50, 4.58, 1)
        bm_add_box(bm_sx, -3.80, 0.30, ry - 0.30, ry + 0.30, 6.02, 6.10, 1)
    # Tramo central adelantado +3.20 m East (Y ∈ [-5.6, +5.6], X ∈ [-0.55, +0.25])
    bm_add_box(bm_sx, -0.55, 0.25, -5.6, 5.6, 4.55, 6.05, 0)
    bm_add_box(bm_sx, -0.60, 0.30, -5.6, 5.6, 4.50, 4.58, 1)
    bm_add_box(bm_sx, -0.60, 0.30, -5.6, 5.6, 6.02, 6.10, 1)
    # 2 escaleras metálicas inclinadas de acceso flanqueando el rótulo (Y = +/- 10.5 m)
    for sy in (-10.5, 10.5):
        bm_add_beam(bm_sx, (-0.1, sy - 0.75, 0.0), (-3.3, sy - 0.75, 3.22), 0.12, 0.28, 2)
        bm_add_beam(bm_sx, (-0.1, sy + 0.75, 0.0), (-3.3, sy + 0.75, 3.22), 0.12, 0.28, 2)
        bm_add_beam(bm_sx, (-0.1, sy, -0.05), (-3.3, sy, 3.17), 1.40, 0.14, 1)
        bm_add_beam(bm_sx, (-0.1, sy - 0.75, 1.05), (-3.3, sy - 0.75, 4.25), 0.05, 0.05, 2)
        bm_add_beam(bm_sx, (-0.1, sy + 0.75, 1.05), (-3.3, sy + 0.75, 4.25), 0.05, 0.05, 2)
    obj_from_bm("MB1_SpaceX_Banner_Gantry", bm_sx, col_int, [mats["spacex_navy"], mats["deck_grating"], mats["steel_white"]], parent=root)

    # Rótulo 3D blanco "SPACEX" plano mirando hacia el portón +X (Opción A: X = +0.38 m)
    create_3d_text_mesh(
        "MB1_SpaceX_Logo_3D", "SPACEX", size=1.05, extrude=0.06,
        col=col_int, mat=mats["spacex_white_logo"], parent=root,
        loc=(0.38, 0.0, 5.28), rot_euler=(math.pi * 0.5, 0.0, math.pi * 0.5)
    )

    # 9. TORRES BLANCAS DE PLATAFORMAS MULTINIVEL (10 NIVELES Z = 6.0..60.0 m) + SEMICÍRCULOS ABIERTOS + DUCTOS AMARILLOS
    bm_pl = bmesh.new()
    levels_mb1 = [6.0 * k for k in range(1, 11)]  # 6, 12, 18, ..., 60 m
    semi_levels = {6.0, 18.0, 30.0, 42.0, 54.0, 60.0}

    # Columnas blancas verticales actualizadas (Opción A: despeja Workstand_L/C/R y Rear_Service_Door)
    tower_cols = [
        (-14.6, -17.8), (-14.6, -6.7), (-14.6, 6.7), (-14.6, 17.8),
        (-3.6, -17.8), (-3.6, -6.7), (-3.6, 6.7), (-3.6, 17.8),
        (-9.4, -17.8), (-12.6, -6.0), (-12.6, 6.0), (-9.4, 17.8),
    ]
    for cx, cy in tower_cols:
        bm_add_box(bm_pl, cx - 0.18, cx + 0.18, cy - 0.18, cy + 0.18, 0.0, 61.5, 0)

    # Columnas blancas de servicio junto a paredes laterales de mesas giratorias frontales
    for cx in (4.5, 8.6, 12.8):
        for cy in (-18.1, 18.1):
            bm_add_box(bm_pl, cx - 0.16, cx + 0.16, cy - 0.16, cy + 0.16, 0.0, 49.5, 0)

    for lz in levels_mb1:
        is_lvl1 = abs(lz - 6.0) < 0.01
        dz_b = 6.12 if is_lvl1 else lz - 0.28
        dz_m = 6.36 if is_lvl1 else lz - 0.04
        dz_t = 6.40 if is_lvl1 else lz
        # Pasarela trasera continua (nivel 1 elevado/escotado a Z∈[6.12,6.40] para librar Rear_Service_Door y MCH_25 Z_max=5.755!)
        if is_lvl1:
            bm_add_box(bm_pl, -17.6, -14.5, -18.2, -2.55, dz_b, dz_m, 0)
            bm_add_box(bm_pl, -17.6, -14.5, -18.2, -2.55, dz_m, dz_t, 1)
            bm_add_box(bm_pl, -17.6, -14.5, 2.55, 18.2, dz_b, dz_m, 0)
            bm_add_box(bm_pl, -17.6, -14.5, 2.55, 18.2, dz_m, dz_t, 1)
            bm_add_box(bm_pl, -17.6, -14.5, -2.55, 2.55, dz_b, dz_m, 0)
            bm_add_box(bm_pl, -17.6, -14.5, -2.55, 2.55, dz_m, dz_t, 1)
        else:
            bm_add_box(bm_pl, -17.6, -14.5, -18.2, 18.2, dz_b, dz_m, 0)
            bm_add_box(bm_pl, -17.6, -14.5, -18.2, 18.2, dz_m, dz_t, 1)
        # Brazos divisorios entre los 3 workstands (Y = +/- 6.0) y pasarelas exteriores (Y = +/- 17.8)
        for fy, fw in ((-17.6, 1.2), (-6.0, 1.5), (6.0, 1.5), (17.6, 1.2)):
            bm_add_box(bm_pl, -14.6, -3.5, fy - fw * 0.5, fy + fw * 0.5, dz_b, dz_m, 0)
            bm_add_box(bm_pl, -14.6, -3.5, fy - fw * 0.5, fy + fw * 0.5, dz_m, dz_t, 1)
            if abs(fy) < 10.0:
                bm_add_guardrail_path(bm_pl, [(-14.4, fy - fw * 0.48), (-3.6, fy - fw * 0.48)], dz_t, 1.12, 0, 2)
                bm_add_guardrail_path(bm_pl, [(-14.4, fy + fw * 0.48), (-3.6, fy + fw * 0.48)], dz_t, 1.12, 0, 2)
        if lz <= 48.0:
            for side in (-1, 1):
                y0, y1 = (16.9, 18.5) if side > 0 else (-18.5, -16.9)
                bm_add_box(bm_pl, 3.8, 13.8, y0, y1, dz_b if is_lvl1 else lz - 0.24, dz_t, 1)
                ry = 16.95 if side > 0 else -16.95
                bm_add_guardrail_path(bm_pl, [(3.8, ry), (13.8, ry)], dz_t, 1.12, 0, 2)

        # Plataformas abiertas en herradura trasera (Opción A: Workstand_C centrado en -6.40)
        if lz in semi_levels:
            for stand_x_i, sy in stand_positions:
                bm_add_ring_sector(bm_pl, stand_x_i, sy, dz_b if is_lvl1 else lz - 0.24, dz_m if is_lvl1 else lz - 0.03, 4.85, 6.05, 110, 250, segs=14, mat_idx=0)
                bm_add_ring_sector(bm_pl, stand_x_i, sy, dz_m if is_lvl1 else lz - 0.03, dz_t, 4.85, 6.05, 110, 250, segs=14, mat_idx=1)
                pts_arc = [
                    (stand_x_i + 4.91 * math.cos(math.radians(a)), sy + 4.91 * math.sin(math.radians(a)))
                    for a in range(110, 251, 20)
                ]
                bm_add_guardrail_path(bm_pl, pts_arc, dz_t, 1.12, 0, 2)
                for end_a in (110, 250):
                    rad = math.radians(end_a)
                    bm_add_guardrail_path(
                        bm_pl,
                        [(stand_x_i + 4.91 * math.cos(rad), sy + 4.91 * math.sin(rad)),
                         (stand_x_i + 6.00 * math.cos(rad), sy + 6.00 * math.sin(rad))],
                        dz_t, 1.12, 0, 2
                    )

    # Conductos amarillos flexibles (Opción A: (-14.10, ±6.65))
    for dy in (-6.65, 6.65):
        bm_add_cyl(bm_pl, (-14.10, dy, 32.0), 0.28, 60.0, segs=14, axis='Z', mat_idx=3)
    obj_from_bm(
        "MB1_Multilevel_White_Platforms", bm_pl, col_int,
        [mats["steel_white"], mats["deck_grating"], mats["guardrail_mesh"], mats["safety_yellow"]],
        parent=root
    )

    # 10. CARRILERAS Y 2 PUENTES GRÚA DOBLE JÁCENA BLANCOS (200 t + 110 t)
    bm_rw = bmesh.new()
    for ry in (-17.85, 17.85):
        bm_add_box(bm_rw, -17.5, 14.8, ry - 0.48, ry + 0.48, 67.1, 68.85, 0)
        bm_add_box(bm_rw, -17.5, 14.8, ry - 0.14, ry + 0.14, 68.85, 69.05, 1)
        # Pasarela amarilla de mantenimiento
        my = ry + (0.72 if ry < 0 else -0.72)
        bm_add_box(bm_rw, -17.4, 14.6, my - 0.35, my + 0.35, 68.55, 68.70, 1)
    obj_from_bm("MB1_Crane_Runway_Girders", bm_rw, col_int, [mats["steel_dark"], mats["safety_yellow"]], parent=root)

    crane_mats = [mats["steel_white"], mats["safety_yellow"], mats["steel_dark"], mats["deck_grating"]]
    # Puente Primario 200 t (X = -6.5 m, gancho en Z = 44.0 m)
    build_bridge_crane(
        "MB1_Crane_200t", root, col_int, travel_axis='X', bridge_pos=-6.5, span_len=35.6,
        z_rail_top=69.05, girder_sep=3.8, girder_w=0.90, girder_h=2.05,
        trolley_pos=0.0, hook_z=44.0, capacity_label="200T", mats=crane_mats,
        travel_bounds=(-14.0, 2.0), trolley_bounds=(-14.5, 14.5)
    )
    # Puente Auxiliar 110 t (X = +6.8 m, gancho en Z = 50.0 m)
    build_bridge_crane(
        "MB1_Crane_110t", root, col_int, travel_axis='X', bridge_pos=6.8, span_len=35.6,
        z_rail_top=69.05, girder_sep=2.8, girder_w=0.72, girder_h=1.60,
        trolley_pos=-5.5, hook_z=50.0, capacity_label="110T", mats=crane_mats,
        travel_bounds=(2.5, 12.8), trolley_bounds=(-14.5, 14.5)
    )

    # 11. NÚCLEO DE ASCENSOR NW (extendido a Z=79.10 m, remate 81.0 m, desembarco MCC 78.5 m, puerta 76.60..78.95 m) + 2 TORRES DE ESCALERAS
    bm_cor = bmesh.new()
    bm_add_box(bm_cor, -17.7, -14.5, -18.4, -15.2, 0.0, 79.10, 0)
    bm_add_box(bm_cor, -17.8, -14.4, -18.5, -15.1, 79.10, 81.00, 1)  # Cap superior ascensor
    for dz in [0.0] + levels_mb1 + [76.60]:
        bm_add_box(bm_cor, -14.52, -14.42, -17.7, -15.9, dz, dz + 2.35, 1)
    # Landing MCC (Z=78.5 m paso superior / losa acceso 76.60 m)
    bm_add_box(bm_cor, -14.50, -11.80, -18.40, -14.50, 76.48, 76.60, 2)
    bm_add_box(bm_cor, -14.50, -13.90, -17.80, -15.80, 78.48, 78.54, 1)
    # Torre escaleras 1 (trasera derecha -16.1, +16.2) y Torre 2 (media izquierda +0.6, -17.1)
    bm_add_zigzag_stair_tower(bm_cor, -16.1, 16.2, 3.0, 4.6, 0.0, 66.0, step_z=3.0, mat_steel=1, mat_grating=2, mat_rail=3)
    bm_add_zigzag_stair_tower(bm_cor, 0.6, -17.1, 3.0, 3.0, 0.0, 66.0, step_z=3.0, mat_steel=1, mat_grating=2, mat_rail=3)
    obj_from_bm(
        "MB1_Elevator_And_Stair_Towers", bm_cor, col_int,
        [mats["mb1_liner"], mats["steel_dark"], mats["deck_grating"], mats["steel_white"]],
        parent=root
    )

    # 11b. M0.6: MB1_Mission_Control_Center (Z ∈ [76.00, 81.00], 5 filas MCC_* + Podio Director + Pantalla 12x2.8 m)
    m_mcc_floor = make_pbr_mat("MB1_MCC_Floor_Dark", "#1D2128", metallic=0.10, roughness=0.52)
    m_mcc_desk = make_pbr_mat("MB1_MCC_Console_Body", "#252A33", metallic=0.28, roughness=0.44)
    m_mcc_screen = make_pbr_mat("MB1_MCC_Telemetry_Emissive", "#1A72B8", metallic=0.0, roughness=0.36, emit_hex="#3AA6FF", emit_strength=4.5)
    m_mcc_well_glass = make_pbr_mat("MB1_MCC_Well_Glass", "#26384B", metallic=0.08, roughness=0.36, alpha=0.24)
    if hasattr(m_mcc_well_glass, "surface_render_method"):
        m_mcc_well_glass.surface_render_method = 'BLENDED'

    bm_mcc = bmesh.new()
    zf = 76.60
    # Piso técnico MCC con huecos para ventana inclinada X∈[-11,-7], Y∈[-5,5] y ascensor NW X∈[-17.70,-14.42], Y∈[-18.40,-15.20]
    bm_add_box(bm_mcc, -18.20, -14.42, -15.20, 19.10, zf - 0.14, zf, 0)
    bm_add_box(bm_mcc, -14.42, -11.00, -19.10, 19.10, zf - 0.14, zf, 0)
    bm_add_box(bm_mcc, -11.00, -7.00, -19.10, -5.00, zf - 0.14, zf, 0)
    bm_add_box(bm_mcc, -11.00, -7.00, 5.00, 19.10, zf - 0.14, zf, 0)
    bm_add_box(bm_mcc, -7.00, 18.20, -19.10, 19.10, zf - 0.14, zf, 0)
    # Gradas escalonadas (5 filas mirando hacia -X / ventana de bahía y gran pantalla)
    tier_xs = [-5.2, -2.4, 0.4, 3.2, 6.0]
    for ti, tx in enumerate(tier_xs):
        zt = zf + ti * 0.34
        if ti > 0:
            bm_add_box(bm_mcc, tx - 1.35, tx + 1.45, -7.6, 7.6, zf, zt, 0)
        # Escritorio consola MCC_*
        bm_add_box(bm_mcc, tx - 0.45, tx + 0.15, -6.8, 6.8, zt, zt + 0.82, 1)
        bm_add_box(bm_mcc, tx - 0.48, tx - 0.32, -6.6, 6.6, zt + 0.82, zt + 1.18, 2)  # Tira monitores
        # 6 sillas simples por fila
        for sy_c in (-5.5, -3.3, -1.1, 1.1, 3.3, 5.5):
            bm_add_box(bm_mcc, tx + 0.45, tx + 0.90, sy_c - 0.24, sy_c + 0.24, zt + 0.38, zt + 0.46, 1)
            bm_add_box(bm_mcc, tx + 0.82, tx + 0.94, sy_c - 0.22, sy_c + 0.22, zt + 0.46, zt + 0.95, 1)
    # Marco y barandilla de ventana inclinada hacia la bahía (X∈[-11,-7], Y∈[-5,5])
    bm_add_box(bm_mcc, -11.15, -10.85, -5.15, 5.15, 75.95, zf + 0.95, 1)
    bm_add_box(bm_mcc, -7.15, -6.85, -5.15, 5.15, 75.95, zf + 0.95, 1)
    bm_add_box(bm_mcc, -11.15, -6.85, -5.15, -4.85, 75.95, zf + 0.95, 1)
    bm_add_box(bm_mcc, -11.15, -6.85, 4.85, 5.15, 75.95, zf + 0.95, 1)
    obj_from_bm("MB1_MCC_Interior_Consoles_5x", bm_mcc, col_int, [m_mcc_floor, m_mcc_desk, m_mcc_screen], parent=root)

    # Ventana inclinada acristalada hacia la bahía
    bm_wg = bmesh.new()
    v0 = bm_wg.verts.new((-10.90, -4.90, 75.96))
    v1 = bm_wg.verts.new((-10.90, 4.90, 75.96))
    v2 = bm_wg.verts.new((-7.00, 4.90, zf + 0.04))
    v3 = bm_wg.verts.new((-7.00, -4.90, zf + 0.04))
    bm_wg.faces.new((v0, v1, v2, v3))
    obj_from_bm("MB1_MCC_BayView_Window_Glass", bm_wg, col_int, [m_mcc_well_glass], parent=root)

    # Podio Flight Director elevado tras las 5 filas
    bm_fd = bmesh.new()
    bm_add_box(bm_fd, 8.2, 10.6, -2.4, 2.4, zf, zf + 1.55, 0)
    bm_add_box(bm_fd, 8.4, 9.4, -1.9, 1.9, zf + 1.55, zf + 2.42, 1)
    bm_add_box(bm_fd, 8.32, 8.48, -1.7, 1.7, zf + 2.42, zf + 2.82, 2)
    obj_from_bm("MCC_MB1_Flight_Director_Podium", bm_fd, col_int, [m_mcc_floor, m_mcc_desk, m_mcc_screen], parent=root)

    # Gran muro de pantallas emisivas 12.0 x 2.8 m
    bm_sc = bmesh.new()
    bm_add_box(bm_sc, -12.60, -12.25, -6.15, 6.15, 77.05, 80.15, 0)
    bm_add_box(bm_sc, -12.25, -12.16, -6.00, 6.00, 77.20, 80.00, 1)
    obj_from_bm("MB1_MCC_Screens_Emissive", bm_sc, col_int, [m_mcc_desk, m_mcc_screen], parent=root)

    # 12. ILUMINACIÓN LED HIGH-BAY (24 luminarias techo + tiras plataformas + luces AREA sin sombra)
    bm_led = bmesh.new()
    for lx in (-13.0, -4.5, 4.0, 11.5):
        for ly in (-15.0, -9.0, -3.0, 3.0, 9.0, 15.0):
            bm_add_box(bm_led, lx - 0.6, lx + 0.6, ly - 0.4, ly + 0.4, 72.50, 72.76, 0)
            bm_add_box(bm_led, lx - 0.52, lx + 0.52, ly - 0.32, ly + 0.32, 72.42, 72.52, 1)
    for lz in (12.0, 24.0, 36.0, 48.0, 60.0):
        for fy in (-6.0, 6.0):
            for lx in (-12.0, -6.5):
                bm_add_box(bm_led, lx - 1.0, lx + 1.0, fy - 0.09, fy + 0.09, lz - 0.34, lz - 0.28, 1)
    obj_from_bm("MB1_LED_HighBay_Fixtures", bm_led, col_int, [mats["steel_dark"], mats["led_5000k"]], parent=root)

    # Luces reales sin sombra (solo techo alto Z=74.8 m + pasillo frontal X=+12.5 m -> CERO cortes sobre Boosters!)
    for name, lx, ly, lz, rot_deg, energy, sx, sy, spec in [
        ("MB1_Light_Ceiling_Rear",  -9.0, 0.0, 74.8, (0.0,  0.0, 0.0), 16000.0, 16.0, 30.0, 0.22),
        ("MB1_Light_Ceiling_Front",  6.5, 0.0, 74.8, (0.0,  0.0, 0.0), 14000.0, 14.0, 30.0, 0.22),
        ("MB1_Light_Corridor_Low",  12.5, 0.0, 16.0, (0.0, 82.0, 0.0),  5500.0, 12.0, 14.0, 0.14),
        ("MB1_Light_Corridor_High", 12.5, 0.0, 46.0, (0.0, 82.0, 0.0),  5500.0, 12.0, 14.0, 0.14),
    ]:
        ld = bpy.data.lights.new(name, 'AREA')
        ld.shape = 'RECTANGLE'
        ld.size = sx
        ld.size_y = sy
        ld.energy = energy
        ld.color = (0.95, 0.97, 1.0)
        ld.use_shadow = False
        if hasattr(ld, "specular_factor"):
            ld.specular_factor = spec
        lo = bpy.data.objects.new(name, ld)
        col_int.objects.link(lo)
        lo.location = (lx, ly, lz)
        lo.rotation_euler = Euler(tuple(math.radians(a) for a in rot_deg), 'XYZ')
        lo.parent = root

    return root, door_ctrl


# --------------------------------------------------------------------------- MEGA BAY 2 BUILDER
def build_megabay_2(mb_col, col_ext, col_int, mats):
    """
    Actualiza Mega Bay 2 (MB_, puerta en -Y):
    - Reemplaza MB_Volumen_Principal por paredes huecas (ext antracita + int 100% BLANCO).
    - Reemplaza MB_Porton_Enrollable por portón telescópico de 10 hojas (`MB2_Door_Ctrl`).
    - Construye interior 100% blanco con 5 celdas vacías de Starship, puente grúa blanco 180 t,
      y el interior detallado del High Bar / Observation Lounge superior con suelo de cristal 6x8 m.
    """
    root = make_empty("MB2_Root", col_ext, loc=MB2_CENTER, display_size=4.0)

    # Reasignar objetos existentes MB_ (conservando exoesqueleto, ménsulas, vidrio lounge, HVAC, etc.)
    to_remove = {
        "MB_Volumen_Principal", "MB_Porton_Enrollable",
        "MB_Lounge_Canto_Forjado", "MB_Lounge_Pavimento", "MB_Lounge_Techo", "MB_Lounge_Nucleo",
        "MB_Luz_Lounge_0", "MB_Luz_Lounge_1", "MB_Luz_Lounge_2", "MB_Luz_Lounge_3",
    }
    for o in list(mb_col.all_objects):
        if not o.name.startswith("MB_") or o.name.startswith("MB1_") or o == root:
            continue
        if o.name in ("MB_Mensula_SRC", "MB_HVAC_SRC"):
            continue
        if o.name in to_remove:
            bpy.data.objects.remove(o, do_unlink=True)
            continue
        move_obj_to_col(o, col_ext)
        parent_keep_world(o, root)

    # Dimensiones locales respecto a MB2_Root (-142.0, 107.5, 0.0):
    # Outer walls: x in [-19.40, +19.40], y in [-18.40, +18.40], door recess plane y = -15.40
    # Door opening between Machones: x in [-8.00, +8.00], z in [0.00, 68.00]
    # Clear inside walls: x in [-18.85, +18.85], y in [-15.35, +17.85], z in [0.00, 76.00]
    # Glass skylight opening in High Bar floor: x in [-3.0, +3.0], y in [-7.5, +0.5] (6.0 x 8.0 m)
    m_ext_chapa = bpy.data.materials.get("MB_Chapa_Antracita") or mats["ext_anthracite"]
    m_zoc = bpy.data.materials.get("MB_Zocalo") or mats["steel_dark"]

    # 1. ENVOLVENTE EXTERIOR HUECA (puerta -Y 100% PERFORADA!)
    bm_ext = bmesh.new()
    # Muro Norte (+Y): x [-19.40, +19.40], y [+18.00, +18.40]
    bm_add_box(bm_ext, -19.40, 19.40, 18.00, 18.40, -0.05, 76.00, 0)
    # Muro Oeste (-X): x [-19.40, -19.00], y [-15.40, +18.40]
    bm_add_box(bm_ext, -19.40, -19.00, -15.40, 18.40, -0.05, 76.00, 0)
    # Muro Este (+X): x [+19.00, +19.40], y [-15.40, +18.40]
    bm_add_box(bm_ext, 19.00, 19.40, -15.40, 18.40, -0.05, 76.00, 0)
    # Muro Sur interno (-Y) SOLO fuera del vano y dintel (vano X[-8,+8], Z[0,68] 100% LIBRE!)
    bm_add_box(bm_ext, -19.40, -8.00, -15.40, -15.05, -0.05, 76.00, 0)
    bm_add_box(bm_ext, 8.00, 19.40, -15.40, -15.05, -0.05, 76.00, 0)
    bm_add_box(bm_ext, -8.00, 8.00, -15.40, -15.05, 68.00, 76.00, 0)
    obj_from_bm("MB2_Shell_Exterior_Hueca", bm_ext, col_ext, [m_ext_chapa], parent=root)

    # Canto de forjado del Lounge PERFORADO alrededor del suelo de cristal 6x8 m (Z = 76.00 .. 76.60 m)
    bm_cf = bmesh.new()
    # 4 rectángulos rodeando el vano X[-3, +3], Y[-7.5, +0.5]
    bm_add_box(bm_cf, -19.55, 19.55, -18.55, -7.50, 76.00, 76.60, 0)
    bm_add_box(bm_cf, -19.55, 19.55, 0.50, 18.55, 76.00, 76.60, 0)
    bm_add_box(bm_cf, -19.55, -3.00, -7.50, 0.50, 76.00, 76.60, 0)
    bm_add_box(bm_cf, 3.00, 19.55, -7.50, 0.50, 76.00, 76.60, 0)
    obj_from_bm("MB2_Lounge_Canto_Forjado", bm_cf, col_ext, [m_zoc], parent=root)

    # 2. PORTÓN TELESCÓPICO FUNCIONAL DE 10 HOJAS (plano Y = -15.50, ancho X = 14.8 m, H = 66.4 m)
    door_mats = [mats["megadoor_fabric"], mats["steel_dark"], mats["safety_yellow"]]
    door_ctrl, _ = build_telescopic_door(
        "MB2", root, col_ext, door_axis='-Y', plane_coord=-15.50,
        span_w=14.80, clear_h=66.40, mats=door_mats,
        open_z=DOOR_DEFAULT_OPEN_Z, max_z=DOOR_MAX_OPEN_Z
    )

    # 3. LOSA DE HORMIGÓN CLARA + PASILLO SPMT 14 m + MARCAS DE LAS 5 CELDAS VACÍAS
    bm_fl = bmesh.new()
    bm_add_box(bm_fl, -19.00, 19.00, -18.40, 18.00, -0.30, 0.015, 0)
    bm_add_box(bm_fl, -7.8, 7.8, -14.85, -14.35, 0.010, 0.020, 2)  # drenaje umbral
    for gx in range(-16, 20, 4):
        bm_add_box(bm_fl, gx - 0.02, gx + 0.02, -15.2, 17.6, 0.012, 0.019, 2)
    for gy in range(-12, 18, 4):
        bm_add_box(bm_fl, -18.6, 18.6, gy - 0.02, gy + 0.02, 0.012, 0.019, 2)
    # Líneas amarillas del pasillo SPMT de 14 m hacia el portón -Y (X = +/- 6.8 m)
    for sx in (-6.8, 6.8):
        bm_add_box(bm_fl, sx - 0.14, sx + 0.14, -18.2, 5.2, 0.015, 0.024, 1)
    for dy in range(-17, 5, 3):
        bm_add_box(bm_fl, -0.09, 0.09, dy, dy + 1.6, 0.015, 0.024, 1)
    # Círculos amarillos de los 5 puestos de Starship (vacíos!)
    cells_xy = [(-12.4, -8.5), (-12.4, 6.6), (0.0, 11.4), (12.4, 6.6), (12.4, -8.5)]
    for cx, cy in cells_xy:
        bm_add_ring_sector(bm_fl, cx, cy, 0.015, 0.023, 5.20, 5.42, 0, 360, segs=36, mat_idx=1)
    obj_from_bm("MB2_Int_Floor_Slab", bm_fl, col_int, [mats["mb2_concrete"], mats["safety_yellow"], mats["steel_dark"]], parent=root)

    # 4. 4 PAREDES INTERIORES 100% BLANCAS SEPARADAS + CORREAS HORIZONTALES BLANCAS CADA 2.0 m
    w_white = [mats["mb2_white_wall"], mats["mb2_white_steel"]]
    girt_zs = [2.0 * k for k in range(1, 38)]

    # Muro Norte (+Y)
    bm = bmesh.new()
    bm_add_box(bm, -18.95, 18.95, 17.85, 17.98, 0.0, 75.95, 0)
    for gz in girt_zs:
        bm_add_box(bm, -18.85, 18.85, 17.64, 17.85, gz - 0.08, gz + 0.08, 1)
    obj_from_bm("MB2_Int_Wall_White_N", bm, col_int, w_white, parent=root)

    # Muro Sur (-Y, con portón 100% perforado X[-8,+8], Z[0,68])
    bm = bmesh.new()
    bm_add_box(bm, -18.95, -8.00, -15.05, -14.92, 0.0, 75.95, 0)
    bm_add_box(bm, 8.00, 18.95, -15.05, -14.92, 0.0, 75.95, 0)
    bm_add_box(bm, -8.00, 8.00, -15.05, -14.92, 68.00, 75.95, 0)
    for gz in girt_zs:
        bm_add_box(bm, -18.85, -8.05, -14.92, -14.72, gz - 0.08, gz + 0.08, 1)
        bm_add_box(bm, 8.05, 18.85, -14.92, -14.72, gz - 0.08, gz + 0.08, 1)
        if gz >= 68.4:
            bm_add_box(bm, -8.05, 8.05, -14.92, -14.72, gz - 0.08, gz + 0.08, 1)
    obj_from_bm("MB2_Int_Wall_White_S", bm, col_int, w_white, parent=root)

    # Muro Oeste (-X)
    bm = bmesh.new()
    bm_add_box(bm, -18.98, -18.85, -15.05, 17.95, 0.0, 75.95, 0)
    for gz in girt_zs:
        bm_add_box(bm, -18.85, -18.64, -14.95, 17.85, gz - 0.08, gz + 0.08, 1)
    obj_from_bm("MB2_Int_Wall_White_W", bm, col_int, w_white, parent=root)

    # Muro Este (+X)
    bm = bmesh.new()
    bm_add_box(bm, 18.85, 18.98, -15.05, 17.95, 0.0, 75.95, 0)
    for gz in girt_zs:
        bm_add_box(bm, 18.64, 18.85, -14.95, 17.85, gz - 0.08, gz + 0.08, 1)
    obj_from_bm("MB2_Int_Wall_White_E", bm, col_int, w_white, parent=root)

    # 5. ESTRUCTURA PRIMARIA 100% BLANCA (24 mega-columnas + arriostramientos K/V + 7 cerchas techo con vano cristal 6x8 m)
    bm_st = bmesh.new()
    xs_mb2 = [-18.55, -13.20, -8.20, 0.0, 8.20, 13.20, 18.55]
    ys_mb2 = [-14.65, -9.20, -3.75, 1.70, 7.15, 12.60, 17.55]

    for y in ys_mb2:
        for x in (-18.55, 18.55):
            bm_add_box(bm_st, x - 0.38, x + 0.38, y - 0.38, y + 0.38, 0.0, 75.8, 0)
            bm_add_box(bm_st, x - 0.60, x + 0.60, y - 0.60, y + 0.60, 0.0, 0.22, 0)
    for x in xs_mb2[1:-1]:
        bm_add_box(bm_st, x - 0.38, x + 0.38, 17.17, 17.93, 0.0, 75.8, 0)
    for x in (-13.20, -8.25, 8.25, 13.20):
        bm_add_box(bm_st, x - 0.42, x + 0.42, -15.03, -14.27, 0.0, 75.8, 0)

    # Arriostramientos K/V blancos cada 9.5 m
    z_kv = [0.0, 9.5, 19.0, 28.5, 38.0, 47.5, 57.0, 66.5]
    for za, zb in zip(z_kv[:-1], z_kv[1:]):
        for x in (-18.45, 18.45):
            for ya, yb in ((ys_mb2[0], ys_mb2[1]), (ys_mb2[2], ys_mb2[3]), (ys_mb2[4], ys_mb2[5])):
                ym = (ya + yb) * 0.5
                bm_add_beam(bm_st, (x, ya, za), (x, ym, zb), 0.26, 0.26, 0)
                bm_add_beam(bm_st, (x, yb, za), (x, ym, zb), 0.26, 0.26, 0)
        for xa, xb in ((xs_mb2[0], xs_mb2[1]), (xs_mb2[5], xs_mb2[6])):
            xm = (xa + xb) * 0.5
            bm_add_beam(bm_st, (xa, 17.45, za), (xm, 17.45, zb), 0.26, 0.26, 0)
            bm_add_beam(bm_st, (xb, 17.45, za), (xm, 17.45, zb), 0.26, 0.26, 0)
    # Viga dintel blanca sobre portón -Y
    bm_add_pratt_truss(bm_st, (-8.4, -14.65), (8.4, -14.65), 67.8, 70.6, bays=8, chord=0.40, web=0.22, mat_idx=0)
    obj_from_bm("MB2_Struct_Primary_White", bm_st, col_int, [mats["mb2_white_steel"]], parent=root)

    # 7 Cerchas profundas blancas Pratt-Warren (Z = 72.2 .. 75.8 m) dejando LIBRE el vano cristal X[-3,+3], Y[-7.5,+0.5]!
    bm_tr = bmesh.new()
    truss_ys = [-14.5, -11.0, -7.65, 0.65, 6.2, 11.8, 17.2]
    for ty in truss_ys:
        bm_add_pratt_truss(bm_tr, (-18.4, ty), (18.4, ty), 72.2, 75.7, bays=12, chord=0.42, web=0.24, mat_idx=0)
    # Vigas longitudinales enmarcando el vano del suelo de cristal 6x8 m
    for lx in (-3.05, 3.05):
        bm_add_pratt_truss(bm_tr, (lx, -7.65), (lx, 0.65), 72.2, 75.7, bays=4, chord=0.38, web=0.20, mat_idx=0)
    # Viguetas longitudinales fuera del hueco del cristal
    for px in (-15.0, -11.0, -7.0, 7.0, 11.0, 15.0):
        bm_add_beam(bm_tr, (px, -14.8, 75.72), (px, 17.5, 75.72), 0.20, 0.24, 0)
    for px in (-1.5, 1.5):
        bm_add_beam(bm_tr, (px, -14.8, 75.72), (px, -7.65, 75.72), 0.20, 0.24, 0)
        bm_add_beam(bm_tr, (px, 0.65, 75.72), (px, 17.5, 75.72), 0.20, 0.24, 0)
    # Chapa blanca inferior del forjado técnico (4 rectángulos rodeando el vano cristal X[-3,+3] Y[-7.5,+0.5])
    bm_add_box(bm_tr, -18.9, 18.9, -15.0, -7.5, 75.82, 75.98, 1)
    bm_add_box(bm_tr, -18.9, 18.9, 0.5, 17.9, 75.82, 75.98, 1)
    bm_add_box(bm_tr, -18.9, -3.0, -7.5, 0.5, 75.82, 75.98, 1)
    bm_add_box(bm_tr, 3.0, 18.9, -7.5, 0.5, 75.82, 75.98, 1)
    obj_from_bm("MB2_Struct_Ceiling_Trusses_7x", bm_tr, col_int, [mats["mb2_white_steel"], mats["mb2_white_wall"]], parent=root)

    # 6. 5 CELDAS DE TRABAJO VACÍAS DE STARSHIP (4 esquinas + central norte con pórticos + mesa giratoria NE)
    bm_ped = bmesh.new()
    # Celdas 1 (SW), 2 (NW), 5 (SE): anillos elevados de trabajo H = 3.2 m con 6 patas radiales
    for cx, cy in ((-12.4, -8.5), (-12.4, 6.6), (12.4, -8.5)):
        bm_add_ring_sector(bm_ped, cx, cy, 2.75, 3.22, 4.30, 5.10, 0, 360, segs=24, mat_idx=0)
        bm_add_ring_sector(bm_ped, cx, cy, 3.22, 3.28, 4.30, 4.48, 0, 360, segs=24, mat_idx=2)
        for k in range(6):
            a = math.radians(k * 60.0 + 15.0)
            px, py = cx + 4.78 * math.cos(a), cy + 4.78 * math.sin(a)
            bm_add_box(bm_ped, px - 0.22, px + 0.22, py - 0.22, py + 0.22, 0.0, 2.85, 0)
            bm_add_box(bm_ped, px - 0.38, px + 0.38, py - 0.38, py + 0.38, 0.0, 0.14, 1)

    # Celda 3 (Central-Norte 0.0, +11.4): Pedestal Maestro con 8 pilares de pórtico H = 4.5 m (foto G-hPeflXIAAa0qj!)
    c3x, c3y = 0.0, 11.4
    bm_add_ring_sector(bm_ped, c3x, c3y, 4.05, 4.55, 4.30, 5.25, 0, 360, segs=24, mat_idx=0)
    bm_add_ring_sector(bm_ped, c3x, c3y, 4.55, 4.62, 4.30, 4.52, 0, 360, segs=24, mat_idx=2)
    bm_add_ring_sector(bm_ped, c3x, c3y, 2.25, 2.48, 4.80, 5.30, 0, 360, segs=24, mat_idx=0)
    for k in range(8):
        a = math.radians(k * 45.0 + 22.5)
        px, py = c3x + 4.92 * math.cos(a), c3y + 4.92 * math.sin(a)
        bm_add_box(bm_ped, px - 0.24, px + 0.24, py - 0.24, py + 0.24, 0.0, 4.15, 0)
        bm_add_box(bm_ped, px - 0.40, px + 0.40, py - 0.40, py + 0.40, 0.0, 0.16, 1)
    obj_from_bm("MB2_WorkCell_Pedestals_4x", bm_ped, col_int, [mats["mb2_white_steel"], mats["deck_grating"], mats["safety_yellow"]], parent=root)

    # Celda 4 (NE +12.4, +6.6): Mesa Giratoria Pesada Ø 10.4 m (articulable en Z, vacía!)
    tt_mats = [mats["turntable_dark"], mats["mb2_white_steel"], mats["safety_yellow"]]
    bm_ttb = bmesh.new()
    bm_add_cyl(bm_ttb, (12.4, 6.6, 0.12), 5.25, 0.24, segs=36, mat_idx=1)
    bm_add_ring_sector(bm_ttb, 12.4, 6.6, 0.02, 0.28, 5.10, 5.32, 0, 360, segs=36, mat_idx=2)
    obj_from_bm("MB2_Cell4_Turntable_Base", bm_ttb, col_int, tt_mats, parent=root)

    bm_ttd = bmesh.new()
    bm_add_cyl(bm_ttd, (0.0, 0.0, 0.42), 5.05, 0.42, segs=36, mat_idx=0)
    bm_add_ring_sector(bm_ttd, 0.0, 0.0, 0.63, 0.67, 4.40, 4.62, 0, 360, segs=36, mat_idx=2)
    for k in range(8):
        a = math.radians(k * 45.0)
        ca, sa = math.cos(a), math.sin(a)
        bm_add_box(bm_ttd, 4.52 * ca - 0.24, 4.52 * ca + 0.24, 4.52 * sa - 0.24, 4.52 * sa + 0.24, 0.63, 0.94, 2)
    obj_from_bm("MB2_Cell4_Turntable_Disk", bm_ttd, col_int, tt_mats, parent=root, loc=(12.4, 6.6, 0.0))

    # 7. 5 TORRES BLANCAS MULTINIVEL (8–9 NIVELES Z = 6.5..58.5 m) + PLATAFORMAS ABIERTAS EN U (FRENTE 100% LIBRE PARA SALIDA!)
    bm_tw = bmesh.new()
    cell_specs = [
        # (id, cx, cy, tiers, face_angle_deg_toward_corridor)
        ("Cell1_SW", -12.4, -8.5, 8, 0.0),     # frente abierto mirando a +X
        ("Cell2_NW", -12.4,  6.6, 9, 0.0),     # frente abierto mirando a +X
        ("Cell3_NC",   0.0, 11.4, 9, -90.0),   # frente abierto mirando a -Y (hacia el portón!)
        ("Cell4_NE",  12.4,  6.6, 9, 180.0),   # frente abierto mirando a -X
        ("Cell5_SE",  12.4, -8.5, 8, 180.0),   # frente abierto mirando a -X
    ]
    for cid, cx, cy, tiers, face_deg in cell_specs:
        z_top_cell = tiers * 6.5 + 1.2
        # 5 columnas blancas SOLO en el semicírculo trasero y flancos (>= +/-100°), dejando el frente 100% despejado
        for d_ang in (100, 140, 180, 220, 260):
            ang = math.radians(face_deg + d_ang)
            col_x = cx + 6.18 * math.cos(ang)
            col_y = cy + 6.18 * math.sin(ang)
            # Clamp dentro de las paredes interiores
            col_x = max(-18.2, min(18.2, col_x))
            col_y = max(-14.3, min(17.2, col_y))
            bm_add_box(bm_tw, col_x - 0.19, col_x + 0.19, col_y - 0.19, col_y + 0.19, 0.0, z_top_cell, 0)

        for t_i in range(1, tiers + 1):
            lz = t_i * 6.5
            # Plataforma abierta trasera en U (102° .. 258° = 156° detrás del eje lateral):
            # Deja 204° COMPLETAMENTE LIBRES en el frente para que la Starship entre/salga sin obstáculos!
            # R_in = 5.08 m (holgura limpia para casco R=4.5 m y flaps plegados hacia atrás).
            a_start = face_deg + 102.0
            a_end = face_deg + 258.0
            bm_add_ring_sector(bm_tw, cx, cy, lz - 0.24, lz - 0.04, 5.08, 6.20, a_start, a_end, segs=14, mat_idx=0)
            bm_add_ring_sector(bm_tw, cx, cy, lz - 0.04, lz, 5.08, 6.20, a_start, a_end, segs=14, mat_idx=1)

            # Barandilla curva interior + remates frontales en los dos extremos abiertos (102° y 258°)
            arc_pts = [
                (cx + 5.14 * math.cos(math.radians(a_start + (a_end - a_start) * k / 8.0)),
                 cy + 5.14 * math.sin(math.radians(a_start + (a_end - a_start) * k / 8.0)))
                for k in range(9)
            ]
            bm_add_guardrail_path(bm_tw, arc_pts, lz, 1.12, 0, 2)
            for end_deg in (a_start, a_end):
                rad = math.radians(end_deg)
                bm_add_guardrail_path(
                    bm_tw,
                    [(cx + 5.14 * math.cos(rad), cy + 5.14 * math.sin(rad)),
                     (cx + 6.14 * math.cos(rad), cy + 6.14 * math.sin(rad))],
                    lz, 1.12, 0, 2
                )

            # Conductos amarillos de servicio bajo niveles impares (solo en tramo trasero)
            if t_i % 2 == 1:
                bm_add_ring_sector(bm_tw, cx, cy, lz - 0.42, lz - 0.26, 5.45, 5.65, a_start + 8, a_end - 8, segs=10, mat_idx=3)

    # Pasarelas blancas perimetrales conectando las celdas con muros W, E y N en los 9 niveles
    for t_i in range(1, 10):
        lz = t_i * 6.5
        if t_i <= 8:
            bm_add_box(bm_tw, -18.5, -16.8, -14.2, 16.5, lz - 0.24, lz, 0)
            bm_add_box(bm_tw, 16.8, 18.5, -14.2, 16.5, lz - 0.24, lz, 0)
        bm_add_box(bm_tw, -17.5, 17.5, 16.3, 17.6, lz - 0.24, lz, 0)
    obj_from_bm(
        "MB2_WorkCells_White_Towers_5x", bm_tw, col_int,
        [mats["mb2_white_steel"], mats["deck_grating"], mats["guardrail_mesh"], mats["safety_yellow"]],
        parent=root
    )

    # 8. PUENTE GRÚA BLANCO DE DOBLE JÁCENA 180 t (viaja en Y, carrileras en X = +/- 17.85 m, Z = 64.5 m)
    bm_rw = bmesh.new()
    for rx in (-17.85, 17.85):
        bm_add_box(bm_rw, rx - 0.45, rx + 0.45, -14.6, 17.4, 64.2, 66.2, 0)
        bm_add_box(bm_rw, rx - 0.14, rx + 0.14, -14.6, 17.4, 66.2, 66.4, 1)
    obj_from_bm("MB2_Crane_Runway_Girders", bm_rw, col_int, [mats["mb2_white_steel"], mats["steel_dark"]], parent=root)

    crane_mats_mb2 = [mats["mb2_white_steel"], mats["safety_yellow"], mats["steel_dark"], mats["deck_grating"]]
    build_bridge_crane(
        "MB2_Crane_180t", root, col_int, travel_axis='Y', bridge_pos=-2.5, span_len=35.6,
        z_rail_top=66.40, girder_sep=3.6, girder_w=0.92, girder_h=2.10,
        trolley_pos=0.0, hook_z=42.0, capacity_label="180T", mats=crane_mats_mb2,
        travel_bounds=(-12.5, 14.5), trolley_bounds=(-14.5, 14.5)
    )

    # 9. NÚCLEO DE ASCENSOR NW (sube hasta el Lounge Z=80.9 m) + 2 TORRES DE ESCALERAS ZIG-ZAG
    bm_cor = bmesh.new()
    # Ascensor NW (-15.8, +15.2), 4.0 x 4.0 m, Z = 0..76.6 m (la cabina del lounge continúa arriba)
    bm_add_box(bm_cor, -17.8, -13.8, 13.2, 17.2, 0.0, 76.6, 0)
    for dz in [0.0] + [6.5 * k for k in range(1, 10)]:
        bm_add_box(bm_cor, -16.8, -14.8, 13.10, 13.22, dz, dz + 2.35, 1)
    # 2 torres escaleras zig-zag: Oeste medio (-17.1, -0.95) y NE (+16.4, +15.2)
    bm_add_zigzag_stair_tower(bm_cor, -17.1, -0.95, 2.8, 3.2, 0.0, 76.0, step_z=3.25, mat_steel=0, mat_grating=2, mat_rail=0)
    bm_add_zigzag_stair_tower(bm_cor, 16.4, 15.2, 3.2, 4.2, 0.0, 76.0, step_z=3.25, mat_steel=0, mat_grating=2, mat_rail=0)
    obj_from_bm("MB2_Elevator_And_Stairs", bm_cor, col_int, [mats["mb2_white_steel"], mats["steel_dark"], mats["deck_grating"]], parent=root)

    # 10. ILUMINACIÓN HIGH-BAY LED 5000K + 20 FOCOS VERTICALES EN JAMBAS DEL PORTÓN -Y
    bm_led = bmesh.new()
    for lx in (-14.5, -8.5, -3.5, 3.5, 8.5, 14.5):
        for ly in (-11.5, -4.0, 4.0, 11.5):
            if abs(lx) < 4.0 and -8.0 < ly < 1.0:
                continue  # despejar zona del suelo de cristal del lounge!
            bm_add_box(bm_led, lx - 0.55, lx + 0.55, ly - 0.38, ly + 0.38, 71.90, 72.18, 0)
            bm_add_box(bm_led, lx - 0.48, lx + 0.48, ly - 0.30, ly + 0.30, 71.82, 71.92, 1)
    # 20 focos verticales en jambas del portón -Y (10 por lado)
    for jx in (-7.95, 7.95):
        for jz in range(6, 66, 6):
            bm_add_box(bm_led, jx - 0.16, jx + 0.16, -14.85, -14.55, jz - 0.30, jz + 0.30, 1)
    obj_from_bm("MB2_LED_HighBay_And_Jambs", bm_led, col_int, [mats["steel_dark"], mats["led_5000k"]], parent=root)

    # Luces interiores blancas 5000K sin sombra (solo techo alto Z=71.2 m + portón Y=-14 m -> CERO cortes sobre Ships!)
    for name, lx, ly, lz, rot_deg, energy, sx, sy, spec in [
        ("MB2_Light_Bay_Ceil_S",  0.0,  -5.5, 71.2, ( 0.0, 0.0, 0.0), 22000.0, 28.0, 14.0, 0.20),
        ("MB2_Light_Bay_Ceil_N",  0.0,   8.5, 71.2, ( 0.0, 0.0, 0.0), 22000.0, 28.0, 14.0, 0.20),
        ("MB2_Light_Bay_Door_Lo", 0.0, -14.0, 15.0, (84.0, 0.0, 0.0),  5200.0, 12.0, 14.0, 0.10),
        ("MB2_Light_Bay_Door_Hi", 0.0, -14.0, 42.0, (84.0, 0.0, 0.0),  5200.0, 12.0, 14.0, 0.10),
    ]:
        ld = bpy.data.lights.new(name, 'AREA')
        ld.shape = 'RECTANGLE'
        ld.size = sx
        ld.size_y = sy
        ld.energy = energy
        ld.color = (0.96, 0.98, 1.0)
        ld.use_shadow = False
        if hasattr(ld, "specular_factor"):
            ld.specular_factor = spec
        lo = bpy.data.objects.new(name, ld)
        col_int.objects.link(lo)
        lo.location = (lx, ly, lz)
        lo.rotation_euler = Euler(tuple(math.radians(a) for a in rot_deg), 'XYZ')
        lo.parent = root

    # 11. HIGH BAR / OBSERVATION LOUNGE SUPERIOR (Z = 76.60 .. 81.00 m)
    # 11a. Suelo Epoxi Oscuro Reflectante con vano central 6x8 m + Suelo de Cristal Cenital mirando a la bahía
    z_lf = 76.60
    z_lc = 80.95
    bm_lg = bmesh.new()
    # 4 tramos de suelo epoxi oscuro rodeando el vano X[-3, +3], Y[-7.5, +0.5]
    bm_add_box(bm_lg, -19.25, 19.25, -18.25, -7.50, z_lf, z_lf + 0.08, 0)
    bm_add_box(bm_lg, -19.25, 19.25, 0.50, 18.25, z_lf, z_lf + 0.08, 0)
    bm_add_box(bm_lg, -19.25, -3.00, -7.50, 0.50, z_lf, z_lf + 0.08, 0)
    bm_add_box(bm_lg, 3.00, 19.25, -7.50, 0.50, z_lf, z_lf + 0.08, 0)
    # Marco metálico oscuro y retícula estructural cada 2 m del suelo de cristal
    for mx in (-3.0, -1.0, 1.0, 3.0):
        bm_add_box(bm_lg, mx - 0.07, mx + 0.07, -7.55, 0.55, z_lf - 0.14, z_lf + 0.07, 1)
    for my in (-7.5, -5.5, -3.5, -1.5, 0.5):
        bm_add_box(bm_lg, -3.05, 3.05, my - 0.07, my + 0.07, z_lf - 0.14, z_lf + 0.07, 1)
    # Tira LED cálida ámbar bordeando el suelo de cristal
    for (ax0, ax1, ay0, ay1) in [(-3.12, 3.12, -7.62, -7.50), (-3.12, 3.12, 0.50, 0.62),
                                 (-3.12, -3.00, -7.50, 0.50), (3.00, 3.12, -7.50, 0.50)]:
        bm_add_box(bm_lg, ax0, ax1, ay0, ay1, z_lf + 0.05, z_lf + 0.10, 2)
    obj_from_bm(
        "MB2_Lounge_Epoxy_Floor", bm_lg, col_int,
        [mats["lounge_epoxy"], mats["lounge_charcoal"], mats["lounge_amber_led"]],
        parent=root
    )

    # Panel transparente de cristal estructural del suelo cenital 6x8 m
    bm_gl = bmesh.new()
    bm_add_box(bm_gl, -2.96, 2.96, -7.46, 0.46, z_lf + 0.01, z_lf + 0.07, 0)
    obj_from_bm("MB2_Lounge_Glass_Floor_6x8m", bm_gl, col_int, [mats["lounge_skylight_glass"]], parent=root)

    # 11b. Núcleo de Ascensor NW en el Lounge + Mural del Astronauta en Marte + Maceteros
    bm_el = bmesh.new()
    # Bloque del núcleo NW: X[-17.8, -10.8], Y[11.4, 17.2], Z[76.68, 80.85]
    bm_add_box(bm_el, -17.8, -10.8, 11.4, 17.2, z_lf + 0.08, z_lc - 0.10, 0)
    # Hueco/puertas de ascensor en acero inoxidable mirando hacia -Y (al salón)
    bm_add_box(bm_el, -13.3, -11.4, 11.28, 11.42, z_lf + 0.08, z_lf + 2.65, 1)
    bm_add_box(bm_el, -12.37, -12.33, 11.26, 11.30, z_lf + 0.08, z_lf + 2.60, 0)  # junta central puertas
    # Indicador cálido sobre puerta ascensor
    bm_add_box(bm_el, -12.55, -12.15, 11.26, 11.34, z_lf + 2.78, z_lf + 2.94, 2)
    # 2 maceteros cilíndricos grises flanqueando el núcleo + plantas interiores
    for px in (-10.1, -18.2):
        bm_add_cyl(bm_el, (px, 11.8, z_lf + 0.48), 0.36, 0.80, segs=16, mat_idx=1)
        bm_add_cyl(bm_el, (px, 11.8, z_lf + 1.35), 0.07, 1.0, segs=8, mat_idx=0)
        bm_add_cyl(bm_el, (px, 11.8, z_lf + 1.95), 0.58, 0.95, segs=12, mat_idx=3)
    obj_from_bm(
        "MB2_Lounge_Elevator_Core_NW", bm_el, col_int,
        [mats["lounge_charcoal"], mats["mb1_liner"], mats["lounge_amber_led"], mats["lounge_plant"]],
        parent=root
    )

    # Panel del Mural Monumental del Astronauta en Marte (cara frontal -Y del núcleo, con UV limpio 0..1)
    bm_mu = bmesh.new()
    uv_layer = bm_mu.loops.layers.uv.new("UVMap")
    v0 = bm_mu.verts.new((-17.65, 11.34, z_lf + 0.08))
    v1 = bm_mu.verts.new((-13.45, 11.34, z_lf + 0.08))
    v2 = bm_mu.verts.new((-13.45, 11.34, z_lc - 0.14))
    v3 = bm_mu.verts.new((-17.65, 11.34, z_lc - 0.14))
    f = bm_mu.faces.new((v0, v1, v2, v3))
    uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    for loop, uv in zip(f.loops, uvs):
        loop[uv_layer].uv = uv
    obj_from_bm("MB2_Lounge_Mars_Astronaut_Mural", bm_mu, col_int, [mats["lounge_mural"]], parent=root)

    # 11c. Barra "High Bar" + 10 Taburetes + 4 Conjuntos Lounge + 8 Mesas Panorámicas
    bm_hb = bmesh.new()
    # Barra High Bar en zona panorámica SE (X: +4.5 .. +14.5, Y: -10.5 .. -8.2)
    bm_add_box(bm_hb, 4.5, 14.5, -10.3, -8.5, z_lf + 0.08, z_lf + 1.16, 0)
    bm_add_box(bm_hb, 4.35, 14.65, -10.45, -8.35, z_lf + 1.12, z_lf + 1.22, 1)  # encimera piedra
    # Zócalo e iluminación LED ámbar 2800K bajo la barra
    bm_add_box(bm_hb, 4.45, 14.55, -10.38, -8.42, z_lf + 0.10, z_lf + 0.24, 2)
    bm_add_box(bm_hb, 4.45, 14.55, -8.46, -8.38, z_lf + 1.02, z_lf + 1.10, 2)
    # Estantería trasera flotante retroiluminada
    bm_add_box(bm_hb, 6.0, 13.0, -12.6, -12.1, z_lf + 0.08, z_lf + 3.4, 0)
    for sz_s in (1.2, 1.9, 2.6, 3.2):
        bm_add_box(bm_hb, 6.2, 12.8, -12.12, -11.78, z_lf + sz_s, z_lf + sz_s + 0.07, 2)
    # 10 taburetes minimalistas frente a la barra (Y = -7.6)
    for k in range(10):
        sx = 5.0 + k * 1.0
        bm_add_cyl(bm_hb, (sx, -7.65, z_lf + 0.44), 0.045, 0.72, segs=10, mat_idx=0)
        bm_add_cyl(bm_hb, (sx, -7.65, z_lf + 0.10), 0.22, 0.04, segs=12, mat_idx=0)
        bm_add_cyl(bm_hb, (sx, -7.65, z_lf + 0.82), 0.21, 0.09, segs=14, mat_idx=3)

    # 4 conjuntos lounge (sofás modulares + mesa baja)
    for lx, ly, rot_y in ((-10.5, -10.0, 1), (-10.5, 3.5, -1), (10.5, 7.5, -1), (0.0, 8.8, -1)):
        # Sofá principal en L
        bm_add_box(bm_hb, lx - 2.2, lx + 2.2, ly - 0.55, ly + 0.55, z_lf + 0.12, z_lf + 0.52, 3)
        bm_add_box(bm_hb, lx - 2.2, lx + 2.2, ly + rot_y * 0.35 - 0.18, ly + rot_y * 0.35 + 0.18, z_lf + 0.52, z_lf + 0.96, 3)
        bm_add_box(bm_hb, lx - 2.2, lx - 1.2, ly - rot_y * 1.8, ly + rot_y * 0.4, z_lf + 0.12, z_lf + 0.52, 3)
        # Mesa de centro oscura
        bm_add_box(bm_hb, lx - 0.6, lx + 1.4, ly - rot_y * 1.65, ly - rot_y * 0.85, z_lf + 0.12, z_lf + 0.48, 1)

    # 8 mesas altas panorámicas junto al muro cortina 360°
    for hx, hy in ((-15.5, -14.5), (-7.5, -14.5), (0.0, -14.5), (15.5, -14.5),
                   (15.5, -2.0), (15.5, 12.5), (-15.5, -2.0), (5.0, 14.5)):
        bm_add_cyl(bm_hb, (hx, hy, z_lf + 0.58), 0.06, 1.00, segs=10, mat_idx=0)
        bm_add_cyl(bm_hb, (hx, hy, z_lf + 1.10), 0.48, 0.06, segs=18, mat_idx=1)
        bm_add_cyl(bm_hb, (hx, hy, z_lf + 0.10), 0.32, 0.04, segs=14, mat_idx=0)

    obj_from_bm(
        "MB2_Lounge_HighBar_And_Furniture", bm_hb, col_int,
        [mats["lounge_charcoal"], mats["lounge_bar_stone"], mats["lounge_amber_led"], mats["lounge_sofa"]],
        parent=root
    )

    # 11d. Techo industrial oscuro del Lounge + Viguetas + Tiras LED cálidas 2800K perimetrales y 24 focos
    bm_lc = bmesh.new()
    bm_add_box(bm_lc, -19.3, 19.3, -18.3, 18.3, z_lc - 0.08, z_lc + 0.04, 0)
    for jx in range(-16, 20, 4):
        bm_add_box(bm_lc, jx - 0.12, jx + 0.12, -18.1, 18.1, z_lc - 0.34, z_lc - 0.08, 0)
    # Perímetro continuo de luz LED cálida dorada 2800K (resplandor exterior icónico!)
    for (x0, x1, y0, y1) in [(-18.6, 18.6, -17.6, -17.35), (-18.6, 18.6, 17.35, 17.6),
                             (-18.6, -18.35, -17.6, 17.6), (18.35, 18.6, -17.6, 17.6)]:
        bm_add_box(bm_lc, x0, x1, y0, y1, z_lc - 0.38, z_lc - 0.24, 1)
    # 24 focos cálidos en retícula
    for fx in (-13.5, -7.5, -1.5, 4.5, 10.5, 15.0):
        for fy in (-12.5, -4.0, 4.0, 12.5):
            bm_add_cyl(bm_lc, (fx, fy, z_lc - 0.30), 0.18, 0.18, segs=12, mat_idx=1)
    obj_from_bm("MB2_Lounge_Ceiling_Warm_LEDs", bm_lc, col_int, [mats["lounge_charcoal"], mats["lounge_amber_led"]], parent=root)

    # 4 luces cálidas 2800K reales en el Lounge (sin sombra -> 0 Shadow buffer full!)
    for idx, (lx, ly) in enumerate([(-10.0, -9.0), (10.0, -9.0), (-8.0, 8.0), (10.0, 8.0)]):
        ld = bpy.data.lights.new(f"MB2_Light_Lounge_{idx}", 'AREA')
        ld.shape = 'SQUARE'
        ld.size = 10.0
        ld.energy = 2400.0
        ld.color = (1.0, 0.72, 0.38)
        ld.use_shadow = False
        lo = bpy.data.objects.new(f"MB2_Light_Lounge_{idx}", ld)
        col_int.objects.link(lo)
        lo.location = (lx, ly, z_lc - 0.45)
        lo.parent = root

    return root, door_ctrl


# --------------------------------------------------------------------------- STANDALONE EXPORT
def export_standalone(source_blend, bay_tag, out_path):
    """Genera una copia standalone limpia de Mega Bay 1 o Mega Bay 2 centrada exactamente en (0, 0, 0)."""
    bpy.ops.wm.open_mainfile(filepath=source_blend)
    keep_cols = {f"{bay_tag}_Exterior", f"{bay_tag}_Interior"}
    root_name = f"{bay_tag}_Root"

    # Recopilar objetos a conservar
    keep_objs = set()
    for cname in keep_cols:
        c = bpy.data.collections.get(cname)
        if c:
            keep_objs.update(c.all_objects)

    # Eliminar todos los demás objetos
    for o in list(bpy.data.objects):
        if o not in keep_objs:
            bpy.data.objects.remove(o, do_unlink=True)

    # Desvincular y limpiar colecciones sobrantes, dejar las 2 colecciones del edificio en Scene Collection
    scene_col = bpy.context.scene.collection
    for cname in keep_cols:
        c = bpy.data.collections.get(cname)
        if c:
            for parent_c in list(bpy.data.collections) + [scene_col]:
                if c.name in parent_c.children:
                    parent_c.children.unlink(c)
            scene_col.children.link(c)

    for c in list(bpy.data.collections):
        if c.name not in keep_cols:
            bpy.data.collections.remove(c)

    # Centrar exactamente en (0, 0, 0)!
    root = bpy.data.objects.get(root_name)
    if root:
        root.location = (0.0, 0.0, 0.0)

    # Añadir sol principal limpio (única luz con sombra)
    sun_d = bpy.data.lights.new("Sun_Main", 'SUN')
    sun_d.energy = 3.5
    sun_d.use_shadow = True
    sun_o = bpy.data.objects.new("Sun_Main", sun_d)
    sun_o.rotation_euler = (math.radians(48), math.radians(12), math.radians(-35))
    scene_col.objects.link(sun_o)

    # Purgar bloques huérfanos
    bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    bpy.context.view_layer.update()

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=out_path)
    print(f"[STANDALONE] Saved centered (0,0,0) -> {out_path} ({len(bpy.data.objects)} objects)")


# --------------------------------------------------------------------------- RENDER AUDIT SHOTS
def render_audit_shots():
    os.makedirs(CAP_DIR, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 32

    # Asegurar que únicamente SF_Sol tenga sombras activadas
    for o in bpy.data.objects:
        if o.type == 'LIGHT':
            o.data.use_shadow = (o.name == "SF_Sol")

    cam_d = bpy.data.cameras.new("Audit_MB_Cam")
    cam_d.clip_start = 0.2
    cam_d.clip_end = 2500.0
    cam = bpy.data.objects.new("Audit_MB_Cam", cam_d)
    scene.collection.objects.link(cam)
    scene.camera = cam

    def shoot(filename, loc, target, lens=24.0):
        cam.location = Vector(loc)
        cam_d.lens = lens
        cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = os.path.join(CAP_DIR, filename)
        bpy.ops.render.render(write_still=True)
        print(f"[RENDER] {filename} OK")

    # 1. Exterior con ambas puertas abiertas (patio entre MB1 y MB2 viendo ambos interiores iluminados + exoesqueletos y lounge)
    shoot(
        "01_megabays_exterior_puertas_abiertas.png",
        loc=(-104.0, 26.0, 42.0),
        target=(-165.0, 82.0, 42.0),
        lens=19.0
    )

    # 2. Interior Mega Bay 1 (desde la entrada viendo viga negra SPACEX completa, 3 workstands, 2 turntables, plataformas blancas y 2 puentes grúa)
    shoot(
        "02_megabay1_interior_general.png",
        loc=(-164.0, 64.0, 9.0),
        target=(-195.0, 64.0, 17.0),
        lens=14.0
    )

    # 3. Interior Mega Bay 2 (desde el vano del portón -Y viendo el interior 100% blanco, pasillo SPMT, pedestal central, 5 celdas y puente grúa 180 t)
    shoot(
        "03_megabay2_interior_general.png",
        loc=(-142.0, 84.0, 10.0),
        target=(-142.0, 118.0, 18.0),
        lens=14.0
    )

    # 4. Interior High Bar / Observation Lounge de Mega Bay 2 (viendo barra High Bar, suelo de cristal 6x8 m y mural Mars Astronaut)
    shoot(
        "04_megabay2_highbar_lounge.png",
        loc=(-129.0, 101.5, 79.2),
        target=(-148.0, 108.5, 77.2),
        lens=17.0
    )

    # 5. Vista cenital / corte (ocultando temporalmente cubiertas y techos superiores para auditar las plantas y 0 vehículos)
    hide_temp = []
    for o in bpy.data.objects:
        if any(k in o.name for k in (
            "Cubierta", "Losa_Cubierta", "Peto", "HVAC", "Balizas", "Coronacion",
            "Roof_Trusses", "Ceiling_Trusses", "Lounge_Canto_Forjado", "Lounge_Epoxy",
            "Lounge_Glass_Floor", "Lounge_Ceiling", "Lounge_HighBar", "Lounge_Elevator_Core",
            "Lounge_Mars", "Lounge_Vidrio", "Lounge_Montantes", "LED_HighBay"
        )):
            if not o.hide_render:
                o.hide_render = True
                hide_temp.append(o)

    shoot(
        "05_megabays_vista_cenital_corte.png",
        loc=(-164.0, 74.0, 165.0),
        target=(-164.0, 86.0, 10.0),
        lens=26.0
    )

    for o in hide_temp:
        o.hide_render = False

    bpy.data.objects.remove(cam, do_unlink=True)
    bpy.data.cameras.remove(cam_d)


def _clamp_materials_webgl_perfil_a(objs):
    """Garantiza Metallic <= 0.50, Roughness >= 0.36, Coat/Aniso/Trans = 0.0 en todos los materiales usados."""
    seen = set()
    for o in objs:
        if o.type != 'MESH' or not o.data:
            continue
        for m in o.data.materials:
            if m is None or m.name in seen or not m.node_tree:
                continue
            seen.add(m.name)
            bsdf = get_bsdf(m)
            if bsdf is None:
                continue
            bsdf.inputs["Metallic"].default_value = min(max(float(bsdf.inputs["Metallic"].default_value), 0.0), 0.50)
            bsdf.inputs["Roughness"].default_value = max(float(bsdf.inputs["Roughness"].default_value), 0.36)
            for sock_name in ("Coat Weight", "Anisotropic", "Transmission Weight"):
                if sock_name in bsdf.inputs:
                    bsdf.inputs[sock_name].default_value = 0.0


def export_mb1_webgl_glb(source_blend, out_glb):
    """Exporta megabay_1.glb Perfil A WebGL (arquitectura + MCC + Rear_Service_Door únicamente, sin maquinaria estática/MCH_*)."""
    bpy.ops.wm.open_mainfile(filepath=source_blend)
    root = bpy.data.objects.get("MB1_Root")
    if root is None:
        raise RuntimeError("MB1_Root not found for GLB export!")
    # Centrar en (0, 0, 0) solo en memoria para la exportación GLB
    root.location = (0.0, 0.0, 0.0)
    bpy.context.view_layer.update()

    exclude_exact = {"MB1_Rear_Booster_Workstands_3x"}
    exclude_prefixes = (
        "MB1_Turntable_", "MB1_Robotic_Welder_Mast_", "MCH_", "SF_MB1_",
        "MB1_Workstand_", "MB1_TT_", "MB1_Welder_", "MB1_Crane200t_", "MB1_Crane110t_",
        "MB1_Spreader_", "MB1_FTS_",
    )

    keep_cols = ("MB1_Exterior", "MB1_Interior")
    export_objs = []
    for cname in keep_cols:
        c = bpy.data.collections.get(cname)
        if not c:
            continue
        for o in c.all_objects:
            if o.type not in ('MESH', 'EMPTY'):
                continue
            if o.name in exclude_exact or o.name.startswith(exclude_prefixes):
                continue
            export_objs.append(o)

    # Deseleccionar todo y eliminar temporalmente los excluidos para que el padre no arrastre hijos excluidos
    export_set = set(export_objs)
    for o in list(bpy.data.objects):
        if o not in export_set:
            bpy.data.objects.remove(o, do_unlink=True)

    _clamp_materials_webgl_perfil_a(export_objs)
    bpy.ops.object.select_all(action='DESELECT')
    for o in bpy.data.objects:
        if o.type in ('MESH', 'EMPTY'):
            o.select_set(True)

    os.makedirs(os.path.dirname(out_glb), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=out_glb,
        export_format='GLB',
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_materials='EXPORT',
        export_cameras=False,
        export_lights=False,
    )
    print(f"[GLB] Exported architecture-only megabay_1.glb -> {out_glb} ({os.path.getsize(out_glb)/1024:.1f} KB)")


# --------------------------------------------------------------------------- MAIN
def main():
    import argparse
    import sys
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-backup", action="store_true", help="Explicitly restore SF_BACKUP before running (disabled by default to protect sequential M0 edits).")
    ap.add_argument("--no-backup", action="store_true", help="Skip creating SF_BACKUP.")
    ap.add_argument("--no-render", action="store_true", help="Skip EEVEE audit renders.")
    ap.add_argument("--only-mb1", action="store_true", help="Rebuild only MB1_ (keep MB2_ intact).")
    ap.add_argument("--no-standalone", action="store_true", help="Do not overwrite standalone megabay_1.blend / megabay_2.blend.")
    ap.add_argument("--export-mb1-glb", default="", help="Export clean architecture-only megabay_1.glb to this path.")
    args = ap.parse_args(argv)

    # 0. Guardia segura de backup (NUNCA sobrescribe cambios secuenciales salvo --from-backup explícito)
    if args.from_backup:
        if not os.path.exists(SF_BACKUP):
            raise FileNotFoundError(f"--from-backup requested, but missing: {SF_BACKUP}")
        shutil.copy2(SF_BACKUP, SF_BLEND)
        print(f"[RESTORE] Explicitly restored base from -> {SF_BACKUP}")
    elif not args.no_backup and not os.path.exists(SF_BACKUP):
        shutil.copy2(SF_BLEND, SF_BACKUP)
        print(f"[BACKUP] Created initial backup -> {SF_BACKUP}")
    else:
        print(f"[KEEP] Operating in-place on live -> {SF_BLEND}")

    bpy.ops.wm.open_mainfile(filepath=SF_BLEND)

    mb_col = bpy.data.collections.get("SF_MegaBay")
    if mb_col is None:
        raise RuntimeError("SF_MegaBay collection not found in Starfactory_SpaceX.blend!")

    # Crear las 4 subcolecciones limpias dentro de SF_MegaBay
    def get_subcol(parent, name):
        c = bpy.data.collections.get(name)
        if c is None:
            c = bpy.data.collections.new(name)
            parent.children.link(c)
        elif c.name not in parent.children:
            parent.children.link(c)
        return c

    col_mb1_ext = get_subcol(mb_col, "MB1_Exterior")
    col_mb1_int = get_subcol(mb_col, "MB1_Interior")
    col_mb2_ext = get_subcol(mb_col, "MB2_Exterior")
    col_mb2_int = get_subcol(mb_col, "MB2_Interior")

    # Paleta de materiales PBR WebGL-safe (Metallic <= 0.50, Roughness >= 0.36 en sólidos)
    mats = {
        "ext_anthracite": make_pbr_mat("MB_Ext_Anthracite", "#2C3138", metallic=0.38, roughness=0.48, bump_ribs=('X', 0.45, 0.30)),
        "megadoor_fabric": make_pbr_mat("MB_Megadoor_Telescopic", "#525862", metallic=0.14, roughness=0.60),
        "steel_dark": make_pbr_mat("MB_Steel_Primary_Dark", "#3A4048", metallic=0.48, roughness=0.44),
        "steel_white": make_pbr_mat("MB_Steel_Platform_White", "#E6EAEE", metallic=0.25, roughness=0.40),
        "steel_workstand": make_pbr_mat("MB_Steel_Workstand_Grey", "#5A626B", metallic=0.48, roughness=0.44),
        "turntable_dark": make_pbr_mat("MB_Turntable_Deck_Dark", "#363B42", metallic=0.46, roughness=0.46),
        "deck_grating": make_pbr_mat("MB_Deck_Steel_Grating", "#686E76", metallic=0.44, roughness=0.55),
        "guardrail_mesh": make_pbr_mat("MB_Guardrail_Wire_Mesh", "#2A2E33", metallic=0.35, roughness=0.50, alpha=0.38),
        "safety_yellow": make_pbr_mat("MB_Safety_Yellow", "#E5B822", metallic=0.18, roughness=0.38),
        "spacex_navy": make_pbr_mat("MB1_SpaceX_Banner_Navy", "#10151C", metallic=0.15, roughness=0.45),
        "spacex_white_logo": make_pbr_mat("MB1_SpaceX_Logo_White", "#F4F7FA", metallic=0.08, roughness=0.36, emit_hex="#FFFFFF", emit_strength=0.6),
        "mb1_liner": make_pbr_mat("MB1_Int_Corrugated_Liner", "#B8C0C8", metallic=0.38, roughness=0.46, bump_ribs=('Y', 0.40, 0.25)),
        "mb1_concrete": make_pbr_mat("MB1_Int_Floor_Concrete", "#9BA2AA", metallic=0.02, roughness=0.50),
        "mb2_white_wall": make_pbr_mat("MB2_Int_White_Wall", "#E8ECEF", metallic=0.14, roughness=0.48, bump_ribs=('X', 0.42, 0.20)),
        "mb2_white_steel": make_pbr_mat("MB2_Int_White_Steel", "#DCE1E6", metallic=0.22, roughness=0.42),
        "mb2_concrete": make_pbr_mat("MB2_Int_Floor_Concrete", "#A8AEB4", metallic=0.02, roughness=0.46),
        "led_5000k": make_pbr_mat("MB_LED_HighBay_5000K", "#F4F8FF", metallic=0.0, roughness=0.36, emit_hex="#F4F8FF", emit_strength=8.0),
        "lounge_epoxy": make_pbr_mat("MB2_Lounge_Epoxy_Dark", "#1A1E24", metallic=0.10, roughness=0.36),
        "lounge_charcoal": make_pbr_mat("MB2_Lounge_Charcoal", "#1D2026", metallic=0.32, roughness=0.52),
        "lounge_bar_stone": make_pbr_mat("MB2_Lounge_Bar_Stone", "#16181C", metallic=0.14, roughness=0.36),
        "lounge_sofa": make_pbr_mat("MB2_Lounge_Sofa_Cognac", "#6E442C", metallic=0.0, roughness=0.68),
        "lounge_plant": make_pbr_mat("MB2_Lounge_Plant_Green", "#2E5A36", metallic=0.0, roughness=0.65),
        "lounge_amber_led": make_pbr_mat("MB2_Lounge_Amber_2800K", "#FFB966", metallic=0.0, roughness=0.36, emit_hex="#FFB050", emit_strength=6.0),
        "lounge_skylight_glass": make_glass_mat("MB2_Lounge_Skylight_Glass", "#A0CCE4", alpha=0.18, rough=0.36),
        "lounge_mural": make_mars_mural_mat("MB2_Mural_Mars_Astronaut"),
    }

    # Construir Mega Bay 1 (y Mega Bay 2 salvo --only-mb1)
    mb1_root, mb1_door = build_megabay_1(mb_col, col_mb1_ext, col_mb1_int, mats)
    if not args.only_mb1:
        mb2_root, mb2_door = build_megabay_2(mb_col, col_mb2_ext, col_mb2_int, mats)
    else:
        mb2_door = bpy.data.objects.get("MB2_Door_Ctrl")

    # Verificar evaluación de drivers de portones y grúas
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    door_checks = [("MB1", mb1_door, "MB1_Door_Leaf_01", "MB1_Door_Leaf_10")]
    if mb2_door and not args.only_mb1:
        door_checks.append(("MB2", mb2_door, "MB2_Door_Leaf_01", "MB2_Door_Leaf_10"))
    for tag, ctrl, l0n, l9n in door_checks:
        ce = ctrl.evaluated_get(deps)
        l0 = bpy.data.objects[l0n].evaluated_get(deps)
        l9 = bpy.data.objects[l9n].evaluated_get(deps)
        print(f"[VERIFY {tag} DOOR] ctrl_z={ce.location.z:.2f}m | Leaf01_z={l0.location.z:.2f}m | Leaf10_z={l9.location.z:.2f}m (top={l9.location.z+6.74:.2f}m < 68.0m)")

    crane_list = ("MB1_Crane_200t", "MB1_Crane_110t") if args.only_mb1 else ("MB1_Crane_200t", "MB1_Crane_110t", "MB2_Crane_180t")
    for cname in crane_list:
        h = bpy.data.objects[f"{cname}_Hook"].evaluated_get(deps)
        c = bpy.data.objects[f"{cname}_Cables"].evaluated_get(deps)
        err = abs((c.matrix_world.translation.z - c.scale.z) - (h.matrix_world.translation.z + 1.15))
        print(f"[VERIFY {cname}] hook_world_z={h.matrix_world.translation.z:.2f}m | cable_len={c.scale.z:.2f}m | err={err:.4f}m")

    # Guardar Starfactory_SpaceX.blend actualizado (save_version=0 -> 0 .blend1)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=SF_BLEND)
    print(f"[SAVED] {SF_BLEND}")
    print(f"  MB1_Exterior: {len(col_mb1_ext.objects)} objs | MB1_Interior: {len(col_mb1_int.objects)} objs")
    print(f"  MB2_Exterior: {len(col_mb2_ext.objects)} objs | MB2_Interior: {len(col_mb2_int.objects)} objs")

    if not args.no_render:
        render_audit_shots()

    if not args.no_standalone:
        export_standalone(SF_BLEND, "MB1", MB1_STANDALONE)
        if not args.only_mb1:
            export_standalone(SF_BLEND, "MB2", MB2_STANDALONE)

    if args.export_mb1_glb:
        export_mb1_webgl_glb(SF_BLEND, args.export_mb1_glb)


if __name__ == "__main__":
    main()
