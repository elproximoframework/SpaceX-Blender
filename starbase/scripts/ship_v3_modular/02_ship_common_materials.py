# -*- coding: utf-8 -*-
"""
Utilidades geométricas y librería de materiales PBR Cinema 4K (Cycles AgX + EEVEE)
para Starship Upper Stage y Super Heavy Booster Block 3 (V3).
Compatible con Blender 5.1.2 (acceso a Principled BSDF por n.type == 'BSDF_PRINCIPLED').

Sistema de coordenadas canónico:
  - 1 unidad = 1,0 metro físico (Z-up)
  - Z = 0,000 m: borde inferior de referencia del vehículo
  - -Y (270 deg): Barlovento (Windward / Escudo Térmico TPS en Ship)
  - +Y ( 90 deg): Sotavento (Leeward / Acero 304L, SQD, BQD, Puerta PEZ, Raceways)
  - +X (  0 deg) / -X (180 deg): Flaps / Grid Fins de captura
"""
import math
import sys
from pathlib import Path
import bpy
import bmesh
from mathutils import Vector, Matrix

_SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))
import config_paths as cp

BLENDER_ROOT = cp.BLENDER_ROOT
STARBASE_DIR = cp.STARBASE_DIR
ARCHIVO_DIR = cp.ARCHIVO_DIR
DOSSIERS_DIR = cp.DOSSIERS_DIR

# ------------------------------------------------------------------ CONSTANTES CANONICAS V3
R_OUT = 4.500           # Radio exterior 9,00 m diámetro
WALL_T = 0.065          # Espesor visual sólido de pared en 3D (real 4 mm; 6,5 cm permite cortes limpios sin z-fighting)
R_IN = R_OUT - WALL_T   # 4,435 m radio interior
RING_H = 1.8288         # Altura exacta de 1 anillo 304L (6,00 ft)
N_SEG = 96              # Segmentos circunferenciales suaves para cilindro 9 m

# Cotas Z acumuladas de los 7 módulos de Ship V3 (21 anillos = 38.4048 m + Nosecone 13.7002 m = 52.105 m)
Z_AX0, Z_AX1 = 0.0000, 4 * RING_H       # 0.0000 -> 7.3152 m (AX:4)
Z_A30, Z_A31 = Z_AX1,  8 * RING_H       # 7.3152 -> 14.6304 m (A3:4)
Z_A20, Z_A21 = Z_A31, 11 * RING_H       # 14.6304 -> 20.1168 m (A2:3)
Z_CX0, Z_CX1 = Z_A21, 14 * RING_H       # 20.1168 -> 25.6032 m (CX:3)
Z_FX0, Z_FX1 = Z_CX1, 18 * RING_H       # 25.6032 -> 32.9184 m (FX:4)
Z_PL0, Z_PL1 = Z_FX1, 21 * RING_H       # 32.9184 -> 38.4048 m (PL:3)
Z_NC0, Z_NC1 = Z_PL1, 52.1050           # 38.4048 -> 52.1050 m (NC, h = 13.7002 m)
NC_H = Z_NC1 - Z_NC0                    # 13.7002 m


_NC_CAP_R = 0.50                                                        # Radio del casquete esférico de punta (m)
_NC_CAP_ZC = NC_H - _NC_CAP_R                                           # Centro Z del casquete (13.2002 m)
_NC_OGIVE_RHO = (R_OUT ** 2 - _NC_CAP_R ** 2 + _NC_CAP_ZC ** 2) / (2.0 * (R_OUT - _NC_CAP_R))
_NC_JOIN_Z = _NC_CAP_ZC * _NC_OGIVE_RHO / (_NC_OGIVE_RHO - _NC_CAP_R)   # Cota Z de tangencia C1 (~13.4777 m)


def nosecone_radius(z_local: float) -> float:
    """Perfil ojival circular tangente C1 continuo del Nosecone V3 (z_local en [0, NC_H]),
    con r(0)=R_OUT, r'(0)=0 y transición tangente exacta a un casquete esférico de radio 0.50 m."""
    z = max(0.0, min(NC_H, float(z_local)))
    if z <= _NC_JOIN_Z:
        return max(0.0, (R_OUT - _NC_OGIVE_RHO) + math.sqrt(max(0.0, _NC_OGIVE_RHO ** 2 - z ** 2)))
    dz = z - _NC_CAP_ZC
    return math.sqrt(max(0.0, _NC_CAP_R ** 2 - dz * dz))


def nosecone_slope_angle(z_local: float) -> float:
    """Ángulo de inclinación local (radianes respecto a la vertical Z) de la ojiva C1 en z_local."""
    z = max(0.0, min(NC_H, float(z_local)))
    if z <= 0.0:
        return 0.0
    if z >= NC_H:
        return math.pi * 0.5
    if z <= _NC_JOIN_Z:
        return math.atan2(z, math.sqrt(max(1e-12, _NC_OGIVE_RHO ** 2 - z ** 2)))
    dz = z - _NC_CAP_ZC
    return math.atan2(dz, math.sqrt(max(1e-12, _NC_CAP_R ** 2 - dz * dz)))


def get_coll(name: str, parent=None):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        (parent or bpy.context.scene.collection).children.link(c)
    return c


def make_empty(name: str, location=(0, 0, 0), coll=None, parent=None, size=0.8):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = 'PLAIN_AXES'
    e.empty_display_size = size
    e.location = location
    (coll or bpy.context.scene.collection).objects.link(e)
    if parent:
        e.parent = parent
    return e


def _hex_to_rgb(h: str):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def _srgb_to_lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_lin(h: str):
    r, g, b = _hex_to_rgb(h)
    return (_srgb_to_lin(r), _srgb_to_lin(g), _srgb_to_lin(b), 1.0)


# ------------------------------------------------------------------ NODE TREE HELPERS (BLENDER 5.1.2)

def _get_or_new_mat(name: str):
    m = bpy.data.materials.get(name)
    if m is None:
        m = bpy.data.materials.new(name)
    if not m.use_nodes:
        m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1180, 0)
    nt.nodes.new("ShaderNodeBsdfPrincipled").location = (840, 0)
    bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m, nt, bsdf, out


def _mix_in(mx, name: str):
    return next(s for s in mx.inputs if s.name == name and s.enabled)


def _mix_out(mx):
    return next(s for s in mx.outputs if s.enabled)


# ------------------------------------------------------------------ UV HELPERS (100% COBERTURA)

def _face_uv_area(f, uv_layer) -> float:
    loops = f.loops
    if len(loops) < 3:
        return 0.0
    area = 0.0
    u0 = loops[0][uv_layer].uv
    for i in range(1, len(loops) - 1):
        u1 = loops[i][uv_layer].uv - u0
        u2 = loops[i + 1][uv_layer].uv - u0
        area += abs(u1.x * u2.y - u1.y * u2.x)
    return 0.5 * area


def _assign_face_box_uv(f, uv_layer, scale: float = 1.0):
    if f.normal.length < 1e-6:
        f.normal_update()
    nx, ny, nz = abs(f.normal.x), abs(f.normal.y), abs(f.normal.z)
    for loop in f.loops:
        co = loop.vert.co
        if nz >= nx and nz >= ny:
            u, v = co.x, co.y
        elif nx >= ny and nx >= nz:
            u, v = co.y, co.z
        else:
            u, v = co.x, co.z
        loop[uv_layer].uv = (u / scale, v / scale)


def apply_cylindrical_uv(
    bm: bmesh.types.BMesh,
    tile_scale_u=1.0,
    tile_scale_v=1.0,
    radius_ref=R_OUT,
    z_offset: float = 0.0,
    center_at_windward: bool = False,
):
    """Asigna coordenadas UV cilíndricas métricas sin costuras partidas por cara.
    Si center_at_windward=True, centra u=0 en -Y (270 deg) con descosido por cara en +Y."""
    uv_layer = bm.loops.layers.uv.verify()
    bm.normal_update()
    circ = 2.0 * math.pi * radius_ref
    for f in bm.faces:
        angs = []
        for loop in f.loops:
            v = loop.vert.co
            if center_at_windward:
                d_ang = (math.atan2(v.y, v.x) + math.pi * 0.5 + math.pi) % (2.0 * math.pi) - math.pi
                angs.append(d_ang)
            else:
                ang = math.atan2(v.y, v.x)
                if ang < 0.0:
                    ang += 2.0 * math.pi
                angs.append(ang)
        if angs and (max(angs) - min(angs) > math.pi):
            if center_at_windward:
                angs = [a + 2.0 * math.pi if a < 0.0 else a for a in angs]
            else:
                angs = [a + 2.0 * math.pi if a < math.pi else a for a in angs]
        for loop, ang in zip(f.loops, angs):
            if center_at_windward:
                arc_m = ang * radius_ref
            else:
                arc_m = (ang / (2.0 * math.pi)) * circ
            loop[uv_layer].uv = (arc_m / tile_scale_u, (loop.vert.co.z + z_offset) / tile_scale_v)
        if _face_uv_area(f, uv_layer) < 1e-10:
            _assign_face_box_uv(f, uv_layer, scale=max(1e-4, float(tile_scale_u)))


def apply_polar_uv(bm: bmesh.types.BMesh, scale=1.0):
    """Asigna UVs polares/planares XY en metros (ideal para domos y tapas)."""
    uv_layer = bm.loops.layers.uv.verify()
    bm.normal_update()
    for f in bm.faces:
        for loop in f.loops:
            v = loop.vert.co
            loop[uv_layer].uv = (v.x / scale, v.y / scale)
        if _face_uv_area(f, uv_layer) < 1e-10:
            _assign_face_box_uv(f, uv_layer, scale=max(1e-4, float(scale)))


def apply_box_uv(bm: bmesh.types.BMesh, scale=1.0):
    """Asigna proyección UV triplanar cúbica en metros para cualquier pieza mecánica/estructural."""
    uv_layer = bm.loops.layers.uv.verify()
    bm.normal_update()
    for f in bm.faces:
        _assign_face_box_uv(f, uv_layer, scale=scale)


# ------------------------------------------------------------------ SHADERS PBR CINEMA 4K (CYCLES AgX + EEVEE)

def make_mat(name: str, color_hex: str, metallic=0.45, roughness=0.35, coat=0.0,
             emit_hex=None, emit_str=0.0, aniso=0.0, bump_str=0.0, bump_scale=12.0):
    """Material PBR limpio compatible con Cycles AgX y EEVEE."""
    m, nt, bsdf, out = _get_or_new_mat(name)
    out.location = (520, 0)
    bsdf.location = (220, 0)

    col = hex_lin(color_hex)
    bsdf.inputs["Base Color"].default_value = col
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat
    if "Anisotropic" in bsdf.inputs and aniso > 0.0:
        bsdf.inputs["Anisotropic"].default_value = aniso
        if "Tangent" in bsdf.inputs:
            tan = nt.nodes.new("ShaderNodeTangent")
            tan.location = (-20, 120)
            tan.direction_type = 'RADIAL'
            tan.axis = 'Z'
            nt.links.new(tan.outputs["Tangent"], bsdf.inputs["Tangent"])
    if emit_hex and "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = hex_lin(emit_hex)
        bsdf.inputs["Emission Strength"].default_value = emit_str

    if bump_str > 0.0:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        tc.location = (-460, -180)
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.location = (-240, -180)
        noise.inputs["Scale"].default_value = bump_scale
        noise.inputs["Detail"].default_value = 6.0
        noise.inputs["Roughness"].default_value = 0.58
        nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
        bump = nt.nodes.new("ShaderNodeBump")
        bump.location = (-20, -180)
        bump.inputs["Strength"].default_value = bump_str
        bump.inputs["Distance"].default_value = 0.008
        nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    m.diffuse_color = col
    m.metallic = metallic
    m.roughness = roughness
    return m


def build_steel_304l_hero_mat(
    name: str,
    col_dark=(0.47, 0.49, 0.52),
    col_light=(0.50, 0.52, 0.55),
    metallic=0.96,
    rgh_min=0.15,
    rgh_max=0.24,
    bump_strength=0.022,
    aniso=0.55,
    noise_scale=3.2,
    enable_frost_soot=True,
    enable_weld_stitches: bool = False,
):
    """Shader PBR Cinema 4K de acero inoxidable AISI 304L laminado en frío:
      - Brillo uniforme sin efecto cebra artificial (ΔValue <= 0.04 entre bobinas A/B)
      - Oil-canning orgánico de chapa + grano fino circunferencial + anisotropía radial
      - Opcionalmente puntadas verticales de soldadura láser cada ~0.4418 m (UV métrico)
      - Controles animables integrados: nodo `Cryo_Frost` (0..1) y `Reentry_Soot` (0..1)
    """
    m, nt, bsdf, out = _get_or_new_mat(name)
    out.location = (1380, 0)
    bsdf.location = (1040, 0)

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-1220, 120)

    # 1. Macro oil-canning orgánico (sin bandas horizontales artificiales)
    mp_oil = nt.nodes.new("ShaderNodeMapping")
    mp_oil.location = (-960, 260)
    mp_oil.inputs["Scale"].default_value = (1.0, 1.0, 2.2)
    nt.links.new(tc.outputs["Object"], mp_oil.inputs["Vector"])

    n_macro = nt.nodes.new("ShaderNodeTexNoise")
    n_macro.location = (-720, 260)
    n_macro.inputs["Scale"].default_value = max(0.8, noise_scale * 0.56)
    n_macro.inputs["Detail"].default_value = 3.0
    n_macro.inputs["Roughness"].default_value = 0.45
    nt.links.new(mp_oil.outputs["Vector"], n_macro.inputs["Vector"])

    # 2. Grano fino circunferencial de laminado en frío 304L
    mp_grain = nt.nodes.new("ShaderNodeMapping")
    mp_grain.location = (-960, -40)
    mp_grain.inputs["Scale"].default_value = (1.0, 1.0, 18.0)
    nt.links.new(tc.outputs["Object"], mp_grain.inputs["Vector"])

    n_fine = nt.nodes.new("ShaderNodeTexNoise")
    n_fine.location = (-720, -40)
    n_fine.inputs["Scale"].default_value = noise_scale * 8.5
    n_fine.inputs["Detail"].default_value = 8.0
    n_fine.inputs["Roughness"].default_value = 0.65
    nt.links.new(mp_grain.outputs["Vector"], n_fine.inputs["Vector"])

    # Variación aleatoria muy sutil por anillo/objeto (<= 0.10 para eliminar efecto cebra)
    obj_info = nt.nodes.new("ShaderNodeObjectInfo")
    obj_info.location = (-720, 480)
    math_mix = nt.nodes.new("ShaderNodeMath")
    math_mix.operation = 'MULTIPLY_ADD'
    math_mix.location = (-460, 380)
    math_mix.inputs[1].default_value = 0.08
    nt.links.new(obj_info.outputs["Random"], math_mix.inputs[0])
    nt.links.new(n_macro.outputs["Fac"], math_mix.inputs[2])

    mr_col = nt.nodes.new("ShaderNodeMapRange")
    mr_col.location = (-240, 360)
    mr_col.clamp = True
    mr_col.inputs["From Min"].default_value = 0.15
    mr_col.inputs["From Max"].default_value = 0.95
    mr_col.inputs["To Min"].default_value = 0.0
    mr_col.inputs["To Max"].default_value = 1.0
    nt.links.new(math_mix.outputs[0], mr_col.inputs["Value"])

    mix_steel = nt.nodes.new("ShaderNodeMix")
    mix_steel.data_type = 'RGBA'
    mix_steel.location = (-20, 340)
    _mix_in(mix_steel, "A").default_value = (*col_dark, 1.0)
    _mix_in(mix_steel, "B").default_value = (*col_light, 1.0)
    nt.links.new(mr_col.outputs["Result"], _mix_in(mix_steel, "Factor"))

    # Rugosidad cepillada base (To Min ~0.14-0.16 preservado para render_cinema_brownsville_barge.py)
    mr_rgh = nt.nodes.new("ShaderNodeMapRange")
    mr_rgh.location = (-240, -40)
    mr_rgh.clamp = True
    mr_rgh.inputs["From Min"].default_value = 0.25
    mr_rgh.inputs["From Max"].default_value = 0.78
    mr_rgh.inputs[3].default_value = rgh_min
    mr_rgh.inputs[4].default_value = rgh_max
    nt.links.new(n_fine.outputs["Fac"], mr_rgh.inputs["Value"])

    # Altura de bump base (oil-canning + micro-grano)
    m_h_base = nt.nodes.new("ShaderNodeMath")
    m_h_base.operation = 'MULTIPLY_ADD'
    m_h_base.location = (-240, -280)
    m_h_base.inputs[1].default_value = 0.22
    nt.links.new(n_fine.outputs["Fac"], m_h_base.inputs[0])
    nt.links.new(n_macro.outputs["Fac"], m_h_base.inputs[2])

    steel_col_out = _mix_out(mix_steel)
    steel_rgh_out = mr_rgh.outputs["Result"]
    steel_bump_out = m_h_base.outputs[0]

    # 3. Puntadas verticales de soldadura láser (64 stringers -> paso ~0.4418 m, paso Z ~0.09 m)
    if enable_weld_stitches:
        sep_uv = nt.nodes.new("ShaderNodeSeparateXYZ")
        sep_uv.location = (-960, -440)
        nt.links.new(tc.outputs["UV"], sep_uv.inputs["Vector"])

        stringer_pitch = 2.0 * math.pi * R_OUT / 64.0  # 0.441786 m
        m_u_freq = nt.nodes.new("ShaderNodeMath")
        m_u_freq.operation = 'MULTIPLY'
        m_u_freq.location = (-740, -400)
        m_u_freq.inputs[1].default_value = 2.0 * math.pi / stringer_pitch
        nt.links.new(sep_uv.outputs["X"], m_u_freq.inputs[0])

        m_u_cos = nt.nodes.new("ShaderNodeMath")
        m_u_cos.operation = 'COSINE'
        m_u_cos.location = (-560, -400)
        nt.links.new(m_u_freq.outputs[0], m_u_cos.inputs[0])

        mr_u_line = nt.nodes.new("ShaderNodeMapRange")
        mr_u_line.location = (-380, -400)
        mr_u_line.clamp = True
        mr_u_line.inputs["From Min"].default_value = 0.985
        mr_u_line.inputs["From Max"].default_value = 0.998
        mr_u_line.inputs["To Min"].default_value = 0.0
        mr_u_line.inputs["To Max"].default_value = 1.0
        nt.links.new(m_u_cos.outputs[0], mr_u_line.inputs["Value"])

        m_v_freq = nt.nodes.new("ShaderNodeMath")
        m_v_freq.operation = 'MULTIPLY'
        m_v_freq.location = (-740, -560)
        m_v_freq.inputs[1].default_value = 2.0 * math.pi / 0.09
        nt.links.new(sep_uv.outputs["Y"], m_v_freq.inputs[0])

        m_v_cos = nt.nodes.new("ShaderNodeMath")
        m_v_cos.operation = 'COSINE'
        m_v_cos.location = (-560, -560)
        nt.links.new(m_v_freq.outputs[0], m_v_cos.inputs[0])

        mr_v_dash = nt.nodes.new("ShaderNodeMapRange")
        mr_v_dash.location = (-380, -560)
        mr_v_dash.clamp = True
        mr_v_dash.inputs["From Min"].default_value = 0.55
        mr_v_dash.inputs["From Max"].default_value = 0.88
        mr_v_dash.inputs["To Min"].default_value = 0.0
        mr_v_dash.inputs["To Max"].default_value = 1.0
        nt.links.new(m_v_cos.outputs[0], mr_v_dash.inputs["Value"])

        m_stitch = nt.nodes.new("ShaderNodeMath")
        m_stitch.operation = 'MULTIPLY'
        m_stitch.location = (-180, -480)
        nt.links.new(mr_u_line.outputs["Result"], m_stitch.inputs[0])
        nt.links.new(mr_v_dash.outputs["Result"], m_stitch.inputs[1])

        m_stitch_col_fac = nt.nodes.new("ShaderNodeMath")
        m_stitch_col_fac.operation = 'MULTIPLY'
        m_stitch_col_fac.location = (0, -440)
        m_stitch_col_fac.inputs[1].default_value = 0.30
        nt.links.new(m_stitch.outputs[0], m_stitch_col_fac.inputs[0])

        mix_stitch_col = nt.nodes.new("ShaderNodeMix")
        mix_stitch_col.data_type = 'RGBA'
        mix_stitch_col.location = (180, 320)
        _mix_in(mix_stitch_col, "B").default_value = (0.31, 0.29, 0.27, 1.0)
        nt.links.new(m_stitch_col_fac.outputs[0], _mix_in(mix_stitch_col, "Factor"))
        nt.links.new(steel_col_out, _mix_in(mix_stitch_col, "A"))
        steel_col_out = _mix_out(mix_stitch_col)

        m_stitch_rgh = nt.nodes.new("ShaderNodeMath")
        m_stitch_rgh.operation = 'MULTIPLY_ADD'
        m_stitch_rgh.location = (40, -100)
        m_stitch_rgh.inputs[1].default_value = 0.08
        nt.links.new(m_stitch.outputs[0], m_stitch_rgh.inputs[0])
        nt.links.new(steel_rgh_out, m_stitch_rgh.inputs[2])
        steel_rgh_out = m_stitch_rgh.outputs[0]

        m_stitch_bmp = nt.nodes.new("ShaderNodeMath")
        m_stitch_bmp.operation = 'MULTIPLY_ADD'
        m_stitch_bmp.location = (40, -300)
        m_stitch_bmp.inputs[1].default_value = -0.15
        nt.links.new(m_stitch.outputs[0], m_stitch_bmp.inputs[0])
        nt.links.new(steel_bump_out, m_stitch_bmp.inputs[2])
        steel_bump_out = m_stitch_bmp.outputs[0]

    # Bump final
    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (740, -280)
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.008
    nt.links.new(steel_bump_out, bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    # Tangente radial en Z para anisotropía circunferencial realista
    if "Tangent" in bsdf.inputs:
        tan = nt.nodes.new("ShaderNodeTangent")
        tan.location = (740, -440)
        tan.direction_type = 'RADIAL'
        tan.axis = 'Z'
        nt.links.new(tan.outputs["Tangent"], bsdf.inputs["Tangent"])

    if enable_frost_soot:
        val_soot = nt.nodes.new("ShaderNodeValue")
        val_soot.name = "Reentry_Soot"
        val_soot.label = "Reentry_Soot (0..1)"
        val_soot.location = (380, 120)
        val_soot.outputs[0].default_value = 0.0

        val_frost = nt.nodes.new("ShaderNodeValue")
        val_frost.name = "Cryo_Frost"
        val_frost.label = "Cryo_Frost (0..1)"
        val_frost.location = (380, -160)
        val_frost.outputs[0].default_value = 0.0

        mix_soot_col = nt.nodes.new("ShaderNodeMix")
        mix_soot_col.data_type = 'RGBA'
        mix_soot_col.location = (580, 260)
        _mix_in(mix_soot_col, "B").default_value = (0.025, 0.024, 0.026, 1.0)
        nt.links.new(val_soot.outputs[0], _mix_in(mix_soot_col, "Factor"))
        nt.links.new(steel_col_out, _mix_in(mix_soot_col, "A"))

        mix_frost_col = nt.nodes.new("ShaderNodeMix")
        mix_frost_col.data_type = 'RGBA'
        mix_frost_col.location = (780, 240)
        _mix_in(mix_frost_col, "B").default_value = (0.85, 0.90, 0.95, 1.0)
        nt.links.new(val_frost.outputs[0], _mix_in(mix_frost_col, "Factor"))
        nt.links.new(_mix_out(mix_soot_col), _mix_in(mix_frost_col, "A"))
        nt.links.new(_mix_out(mix_frost_col), bsdf.inputs["Base Color"])

        mix_met_soot = nt.nodes.new("ShaderNodeMix")
        mix_met_soot.data_type = 'FLOAT'
        mix_met_soot.location = (580, 80)
        _mix_in(mix_met_soot, "A").default_value = metallic
        _mix_in(mix_met_soot, "B").default_value = 0.25
        nt.links.new(val_soot.outputs[0], _mix_in(mix_met_soot, "Factor"))

        mix_met_frost = nt.nodes.new("ShaderNodeMix")
        mix_met_frost.data_type = 'FLOAT'
        mix_met_frost.location = (780, 80)
        _mix_in(mix_met_frost, "B").default_value = 0.0
        nt.links.new(val_frost.outputs[0], _mix_in(mix_met_frost, "Factor"))
        nt.links.new(_mix_out(mix_met_soot), _mix_in(mix_met_frost, "A"))
        nt.links.new(_mix_out(mix_met_frost), bsdf.inputs["Metallic"])

        mix_rgh_soot = nt.nodes.new("ShaderNodeMix")
        mix_rgh_soot.data_type = 'FLOAT'
        mix_rgh_soot.location = (580, -60)
        _mix_in(mix_rgh_soot, "B").default_value = 0.74
        nt.links.new(val_soot.outputs[0], _mix_in(mix_rgh_soot, "Factor"))
        nt.links.new(steel_rgh_out, _mix_in(mix_rgh_soot, "A"))

        mix_rgh_frost = nt.nodes.new("ShaderNodeMix")
        mix_rgh_frost.data_type = 'FLOAT'
        mix_rgh_frost.location = (780, -60)
        _mix_in(mix_rgh_frost, "B").default_value = 0.78
        nt.links.new(val_frost.outputs[0], _mix_in(mix_rgh_frost, "Factor"))
        nt.links.new(_mix_out(mix_rgh_soot), _mix_in(mix_rgh_frost, "A"))
        nt.links.new(_mix_out(mix_rgh_frost), bsdf.inputs["Roughness"])
    else:
        nt.links.new(steel_col_out, bsdf.inputs["Base Color"])
        bsdf.inputs["Metallic"].default_value = metallic
        nt.links.new(steel_rgh_out, bsdf.inputs["Roughness"])

    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.65
    if "Anisotropic" in bsdf.inputs:
        bsdf.inputs["Anisotropic"].default_value = aniso
    if "Anisotropic Rotation" in bsdf.inputs:
        bsdf.inputs["Anisotropic Rotation"].default_value = 0.0
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.06
        bsdf.inputs["Coat Roughness"].default_value = 0.16

    m.diffuse_color = (*col_light, 1.0)
    m.metallic = metallic
    m.roughness = (rgh_min + rgh_max) * 0.5
    return m


def _build_hex_tps_mat(
    name: str = "SH_TPS_Hex_Tiles",
    tile_width: float = 0.18,
    col_a=(0.007, 0.008, 0.011, 1.0),
    col_b=(0.019, 0.021, 0.026, 1.0),
    col_joint=(0.11, 0.12, 0.14, 1.0),
    bump_str: float = 0.45,
    enable_reentry_glow: bool = True,
):
    """Shader TPS hexagonal matemático real mediante doble rejilla escalonada (0.5, 0.5)
    con relación de aspecto 1:sqrt(3) en UV métrico (1.0 UV = 1.0 m, loseta ~0.18 m).
    Calcula distancia exacta perpendicular a las 6 aristas (juntas crunch-wrap gris claro),
    ID único por loseta vía ShaderNodeTexWhiteNoise 2D y relieve biselado + micrograno cerámico.
    """
    m, nt, bsdf, out = _get_or_new_mat(name)
    out.location = (1520, 0)
    bsdf.location = (1180, 0)

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-1600, 120)

    sep_uv = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_uv.location = (-1400, 120)
    nt.links.new(tc.outputs["UV"], sep_uv.inputs["Vector"])

    comb_uv = nt.nodes.new("ShaderNodeCombineXYZ")
    comb_uv.location = (-1220, 120)
    nt.links.new(sep_uv.outputs["X"], comb_uv.inputs["X"])
    nt.links.new(sep_uv.outputs["Y"], comb_uv.inputs["Y"])
    comb_uv.inputs["Z"].default_value = 0.0

    # Escala a unidades de ancho de loseta (p = uv / tile_width)
    vm_scale = nt.nodes.new("ShaderNodeVectorMath")
    vm_scale.operation = 'SCALE'
    vm_scale.location = (-1040, 120)
    vm_scale.inputs[3].default_value = 1.0 / float(tile_width)
    nt.links.new(comb_uv.outputs["Vector"], vm_scale.inputs[0])

    sqrt3 = math.sqrt(3.0)
    aspect_vec = (1.0, sqrt3, 1.0)
    aspect_xy = (1.0, sqrt3, 0.0)

    # Rejilla A: qA = p / (1, sqrt(3), 1), idA = floor(qA), cenA = (qA - idA) - (0.5, 0.5, 0)
    vm_qA = nt.nodes.new("ShaderNodeVectorMath")
    vm_qA.operation = 'DIVIDE'
    vm_qA.location = (-860, 220)
    vm_qA.inputs[1].default_value = aspect_vec
    nt.links.new(vm_scale.outputs[0], vm_qA.inputs[0])

    vm_idA = nt.nodes.new("ShaderNodeVectorMath")
    vm_idA.operation = 'FLOOR'
    vm_idA.location = (-680, 320)
    nt.links.new(vm_qA.outputs[0], vm_idA.inputs[0])

    vm_fracA = nt.nodes.new("ShaderNodeVectorMath")
    vm_fracA.operation = 'SUBTRACT'
    vm_fracA.location = (-500, 240)
    nt.links.new(vm_qA.outputs[0], vm_fracA.inputs[0])
    nt.links.new(vm_idA.outputs[0], vm_fracA.inputs[1])

    vm_cenA = nt.nodes.new("ShaderNodeVectorMath")
    vm_cenA.operation = 'SUBTRACT'
    vm_cenA.location = (-320, 240)
    vm_cenA.inputs[1].default_value = (0.5, 0.5, 0.0)
    nt.links.new(vm_fracA.outputs[0], vm_cenA.inputs[0])

    vm_a = nt.nodes.new("ShaderNodeVectorMath")
    vm_a.operation = 'MULTIPLY'
    vm_a.location = (-140, 240)
    vm_a.inputs[1].default_value = aspect_xy
    nt.links.new(vm_cenA.outputs[0], vm_a.inputs[0])

    # Rejilla B escalonada (0.5, 0.5): qB = qA - (0.5, 0.5, 0)
    vm_qB = nt.nodes.new("ShaderNodeVectorMath")
    vm_qB.operation = 'SUBTRACT'
    vm_qB.location = (-860, -80)
    vm_qB.inputs[1].default_value = (0.5, 0.5, 0.0)
    nt.links.new(vm_qA.outputs[0], vm_qB.inputs[0])

    vm_idB = nt.nodes.new("ShaderNodeVectorMath")
    vm_idB.operation = 'FLOOR'
    vm_idB.location = (-680, -180)
    nt.links.new(vm_qB.outputs[0], vm_idB.inputs[0])

    vm_fracB = nt.nodes.new("ShaderNodeVectorMath")
    vm_fracB.operation = 'SUBTRACT'
    vm_fracB.location = (-500, -80)
    nt.links.new(vm_qB.outputs[0], vm_fracB.inputs[0])
    nt.links.new(vm_idB.outputs[0], vm_fracB.inputs[1])

    vm_cenB = nt.nodes.new("ShaderNodeVectorMath")
    vm_cenB.operation = 'SUBTRACT'
    vm_cenB.location = (-320, -80)
    vm_cenB.inputs[1].default_value = (0.5, 0.5, 0.0)
    nt.links.new(vm_fracB.outputs[0], vm_cenB.inputs[0])

    vm_b = nt.nodes.new("ShaderNodeVectorMath")
    vm_b.operation = 'MULTIPLY'
    vm_b.location = (-140, -80)
    vm_b.inputs[1].default_value = aspect_xy
    nt.links.new(vm_cenB.outputs[0], vm_b.inputs[0])

    # Centro hexagonal más cercano (useB = lenB < lenA)
    vm_lenA = nt.nodes.new("ShaderNodeVectorMath")
    vm_lenA.operation = 'LENGTH'
    vm_lenA.location = (40, 140)
    nt.links.new(vm_a.outputs[0], vm_lenA.inputs[0])

    vm_lenB = nt.nodes.new("ShaderNodeVectorMath")
    vm_lenB.operation = 'LENGTH'
    vm_lenB.location = (40, -20)
    nt.links.new(vm_b.outputs[0], vm_lenB.inputs[0])

    m_useB = nt.nodes.new("ShaderNodeMath")
    m_useB.operation = 'LESS_THAN'
    m_useB.location = (220, 60)
    nt.links.new(vm_lenB.outputs[1], m_useB.inputs[0])
    nt.links.new(vm_lenA.outputs[1], m_useB.inputs[1])

    mix_gv = nt.nodes.new("ShaderNodeMix")
    mix_gv.data_type = 'VECTOR'
    mix_gv.location = (400, 120)
    nt.links.new(m_useB.outputs[0], _mix_in(mix_gv, "Factor"))
    nt.links.new(vm_a.outputs[0], _mix_in(mix_gv, "A"))
    nt.links.new(vm_b.outputs[0], _mix_in(mix_gv, "B"))

    # ID único de loseta (cA = idA + (0.5, 0.5), cB = idB + (1.0, 1.0))
    vm_cA = nt.nodes.new("ShaderNodeVectorMath")
    vm_cA.operation = 'ADD'
    vm_cA.location = (-320, 400)
    vm_cA.inputs[1].default_value = (0.5, 0.5, 0.0)
    nt.links.new(vm_idA.outputs[0], vm_cA.inputs[0])

    vm_cB = nt.nodes.new("ShaderNodeVectorMath")
    vm_cB.operation = 'ADD'
    vm_cB.location = (-320, -240)
    vm_cB.inputs[1].default_value = (1.0, 1.0, 0.0)
    nt.links.new(vm_idB.outputs[0], vm_cB.inputs[0])

    mix_id = nt.nodes.new("ShaderNodeMix")
    mix_id.data_type = 'VECTOR'
    mix_id.location = (400, 340)
    nt.links.new(m_useB.outputs[0], _mix_in(mix_id, "Factor"))
    nt.links.new(vm_cA.outputs[0], _mix_in(mix_id, "A"))
    nt.links.new(vm_cB.outputs[0], _mix_in(mix_id, "B"))

    # Distancia perpendicular exacta a las 6 aristas del hexágono:
    # edge_dist = 0.5 - max(|gv.x|, dot(|gv|, (0.5, sqrt(3)/2, 0)))
    vm_abs = nt.nodes.new("ShaderNodeVectorMath")
    vm_abs.operation = 'ABSOLUTE'
    vm_abs.location = (560, 120)
    nt.links.new(_mix_out(mix_gv), vm_abs.inputs[0])

    sep_abs = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_abs.location = (720, 180)
    nt.links.new(vm_abs.outputs[0], sep_abs.inputs["Vector"])

    vm_dot = nt.nodes.new("ShaderNodeVectorMath")
    vm_dot.operation = 'DOT_PRODUCT'
    vm_dot.location = (720, 20)
    vm_dot.inputs[1].default_value = (0.5, 0.5 * sqrt3, 0.0)
    nt.links.new(vm_abs.outputs[0], vm_dot.inputs[0])

    m_hex_r = nt.nodes.new("ShaderNodeMath")
    m_hex_r.operation = 'MAXIMUM'
    m_hex_r.location = (880, 100)
    nt.links.new(sep_abs.outputs["X"], m_hex_r.inputs[0])
    nt.links.new(vm_dot.outputs[1], m_hex_r.inputs[1])

    m_edge_dist = nt.nodes.new("ShaderNodeMath")
    m_edge_dist.operation = 'SUBTRACT'
    m_edge_dist.location = (880, -60)
    m_edge_dist.inputs[0].default_value = 0.5
    nt.links.new(m_hex_r.outputs[0], m_edge_dist.inputs[1])

    # Junta crunch-wrap (~4 mm) y perfil biselado de loseta
    mr_joint = nt.nodes.new("ShaderNodeMapRange")
    mr_joint.location = (560, -140)
    mr_joint.clamp = True
    mr_joint.inputs["From Min"].default_value = 0.011
    mr_joint.inputs["From Max"].default_value = 0.022
    mr_joint.inputs["To Min"].default_value = 0.0
    mr_joint.inputs["To Max"].default_value = 1.0
    nt.links.new(m_edge_dist.outputs[0], mr_joint.inputs["Value"])

    mr_bevel = nt.nodes.new("ShaderNodeMapRange")
    mr_bevel.location = (560, -320)
    mr_bevel.clamp = True
    mr_bevel.inputs["From Min"].default_value = 0.010
    mr_bevel.inputs["From Max"].default_value = 0.052
    mr_bevel.inputs["To Min"].default_value = 0.0
    mr_bevel.inputs["To Max"].default_value = 1.0
    nt.links.new(m_edge_dist.outputs[0], mr_bevel.inputs["Value"])

    # Micro-variación aleatoria por loseta (ShaderNodeTexWhiteNoise 2D sobre tile_id)
    wn_tile = nt.nodes.new("ShaderNodeTexWhiteNoise")
    wn_tile.noise_dimensions = '2D'
    wn_tile.location = (580, 340)
    nt.links.new(_mix_out(mix_id), wn_tile.inputs["Vector"])

    mix_tile_col = nt.nodes.new("ShaderNodeMix")
    mix_tile_col.data_type = 'RGBA'
    mix_tile_col.location = (780, 340)
    _mix_in(mix_tile_col, "A").default_value = col_a
    _mix_in(mix_tile_col, "B").default_value = col_b
    nt.links.new(wn_tile.outputs["Value"], _mix_in(mix_tile_col, "Factor"))

    mix_joint_col = nt.nodes.new("ShaderNodeMix")
    mix_joint_col.data_type = 'RGBA'
    mix_joint_col.location = (980, 280)
    _mix_in(mix_joint_col, "A").default_value = col_joint
    nt.links.new(mr_joint.outputs["Result"], _mix_in(mix_joint_col, "Factor"))
    nt.links.new(_mix_out(mix_tile_col), _mix_in(mix_joint_col, "B"))
    nt.links.new(_mix_out(mix_joint_col), bsdf.inputs["Base Color"])

    # Rugosidad por loseta (0.50..0.72) y junta más mate (0.86)
    mr_tile_rgh = nt.nodes.new("ShaderNodeMapRange")
    mr_tile_rgh.location = (780, 140)
    mr_tile_rgh.clamp = True
    mr_tile_rgh.inputs["From Min"].default_value = 0.0
    mr_tile_rgh.inputs["From Max"].default_value = 1.0
    mr_tile_rgh.inputs["To Min"].default_value = 0.50
    mr_tile_rgh.inputs["To Max"].default_value = 0.72
    nt.links.new(wn_tile.outputs["Value"], mr_tile_rgh.inputs["Value"])

    mix_rgh = nt.nodes.new("ShaderNodeMix")
    mix_rgh.data_type = 'FLOAT'
    mix_rgh.location = (980, 60)
    _mix_in(mix_rgh, "A").default_value = 0.86
    nt.links.new(mr_joint.outputs["Result"], _mix_in(mix_rgh, "Factor"))
    nt.links.new(mr_tile_rgh.outputs["Result"], _mix_in(mix_rgh, "B"))
    nt.links.new(_mix_out(mix_rgh), bsdf.inputs["Roughness"])

    # Micrograno cerámico + relieve biselado
    n_grain = nt.nodes.new("ShaderNodeTexNoise")
    n_grain.location = (560, -500)
    n_grain.inputs["Scale"].default_value = 180.0
    n_grain.inputs["Detail"].default_value = 6.0
    n_grain.inputs["Roughness"].default_value = 0.65
    nt.links.new(tc.outputs["UV"], n_grain.inputs["Vector"])

    m_h_sum = nt.nodes.new("ShaderNodeMath")
    m_h_sum.operation = 'MULTIPLY_ADD'
    m_h_sum.location = (780, -380)
    m_h_sum.inputs[1].default_value = 0.05
    nt.links.new(n_grain.outputs["Fac"], m_h_sum.inputs[0])
    nt.links.new(mr_bevel.outputs["Result"], m_h_sum.inputs[2])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (980, -300)
    bump.inputs["Strength"].default_value = bump_str
    bump.inputs["Distance"].default_value = 0.012
    nt.links.new(m_h_sum.outputs[0], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Metallic"].default_value = 0.04
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.42

    if enable_reentry_glow:
        val_glow = nt.nodes.new("ShaderNodeValue")
        val_glow.name = "Reentry_Glow"
        val_glow.label = "Reentry_Glow (0..1)"
        val_glow.location = (980, -480)
        val_glow.outputs[0].default_value = 0.0
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (1.0, 0.22, 0.03, 1.0)
            nt.links.new(val_glow.outputs[0], bsdf.inputs["Emission Strength"])

    m.diffuse_color = (0.04, 0.042, 0.05, 1.0)
    m.metallic = 0.04
    m.roughness = 0.62
    return m


def make_tps_hex_mat(name="SH_TPS_Hex_Tiles", tile_width: float = 0.18, enable_reentry_glow: bool = True):
    """Shader PBR procedural hexagonal real para las losetas cerámicas TPS Block 3 (~0.18 m)."""
    return _build_hex_tps_mat(
        name=name,
        tile_width=tile_width,
        enable_reentry_glow=enable_reentry_glow,
    )


def _build_rvac_regen_bronze_mat(name: str = "SH_RVac_Regen_Bronze"):
    """Campana regenerativa Raptor 3 Vacuum (bronce/oro térmico anodizado con gradiente axial)."""
    m, nt, bsdf, out = _get_or_new_mat(name)
    out.location = (920, 0)
    bsdf.location = (580, 0)

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-560, 120)

    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-360, 180)
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])

    mr_grad = nt.nodes.new("ShaderNodeMapRange")
    mr_grad.location = (-160, 180)
    mr_grad.clamp = True
    mr_grad.inputs["From Min"].default_value = 0.10
    mr_grad.inputs["From Max"].default_value = 0.85
    nt.links.new(sep.outputs["Z"], mr_grad.inputs["Value"])

    # Parte superior (Z cercano a garganta, Generated Z alto) -> bronce ahumado; baja -> dorado bronce cálido
    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = 'RGBA'
    mix_col.location = (180, 180)
    _mix_in(mix_col, "A").default_value = (0.48, 0.33, 0.14, 1.0)
    _mix_in(mix_col, "B").default_value = (0.14, 0.10, 0.07, 1.0)
    nt.links.new(mr_grad.outputs["Result"], _mix_in(mix_col, "Factor"))
    nt.links.new(_mix_out(mix_col), bsdf.inputs["Base Color"])

    n_rgh = nt.nodes.new("ShaderNodeTexNoise")
    n_rgh.location = (-360, -80)
    n_rgh.inputs["Scale"].default_value = 32.0
    n_rgh.inputs["Detail"].default_value = 6.0
    nt.links.new(tc.outputs["Object"], n_rgh.inputs["Vector"])

    mr_rgh = nt.nodes.new("ShaderNodeMapRange")
    mr_rgh.location = (-100, -40)
    mr_rgh.clamp = True
    mr_rgh.inputs["From Min"].default_value = 0.25
    mr_rgh.inputs["From Max"].default_value = 0.75
    mr_rgh.inputs["To Min"].default_value = 0.24
    mr_rgh.inputs["To Max"].default_value = 0.36
    nt.links.new(n_rgh.outputs["Fac"], mr_rgh.inputs["Value"])
    nt.links.new(mr_rgh.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (220, -200)
    bump.inputs["Strength"].default_value = 0.025
    bump.inputs["Distance"].default_value = 0.006
    nt.links.new(n_rgh.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Metallic"].default_value = 0.94
    if "Anisotropic" in bsdf.inputs:
        bsdf.inputs["Anisotropic"].default_value = 0.65
    if "Tangent" in bsdf.inputs:
        tan = nt.nodes.new("ShaderNodeTangent")
        tan.location = (220, -380)
        tan.direction_type = 'RADIAL'
        tan.axis = 'Z'
        nt.links.new(tan.outputs["Tangent"], bsdf.inputs["Tangent"])

    m.diffuse_color = (0.48, 0.33, 0.14, 1.0)
    m.metallic = 0.94
    m.roughness = 0.30
    return m


def _build_starlink_solar_mat(name: str = "SH_Starlink_Solar_Array"):
    """Panel fotovoltaico Starlink V3 (silicio azul oscuro + rejilla metálica plateada + barniz)."""
    m, nt, bsdf, out = _get_or_new_mat(name)
    out.location = (820, 0)
    bsdf.location = (500, 0)

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-520, 120)

    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.location = (-240, 140)
    brick.offset = 0.0
    brick.inputs["Color1"].default_value = hex_lin("#0E224A")
    brick.inputs["Color2"].default_value = hex_lin("#112958")
    brick.inputs["Mortar"].default_value = hex_lin("#7A8699")
    brick.inputs["Scale"].default_value = 18.0
    brick.inputs["Mortar Size"].default_value = 0.035
    brick.inputs["Mortar Smooth"].default_value = 0.1
    brick.inputs["Row Height"].default_value = 0.25
    brick.inputs["Brick Width"].default_value = 0.50
    nt.links.new(tc.outputs["UV"], brick.inputs["Vector"])

    nt.links.new(brick.outputs["Color"], bsdf.inputs["Base Color"])

    mix_met = nt.nodes.new("ShaderNodeMix")
    mix_met.data_type = 'FLOAT'
    mix_met.location = (120, 20)
    _mix_in(mix_met, "A").default_value = 0.25
    _mix_in(mix_met, "B").default_value = 0.85
    nt.links.new(brick.outputs["Fac"], _mix_in(mix_met, "Factor"))
    nt.links.new(_mix_out(mix_met), bsdf.inputs["Metallic"])

    bsdf.inputs["Roughness"].default_value = 0.20
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.65
        bsdf.inputs["Coat Roughness"].default_value = 0.08

    m.diffuse_color = hex_lin("#0E224A")
    m.metallic = 0.30
    m.roughness = 0.20
    return m


def upgrade_raptor3_inherited_materials(target_mesh_list=None, is_rvac=False):
    """Limpia los materiales heredados del glTF (`Material.202..512`, eliminando el stencil `RBXX`)
    y aplica el acabado real de Raptor 3 verificado en Booster 19:
      - SL / Boost: aleación Inconel/CuCrNb negro-grafito mate muy limpio (#2A2C30, Met 0.82, Rgh 0.50)
      - RVac: campana regenerativa plateada/metal oscuro con tintado térmico
    """
    mats_r3 = {
        "bell_sl":    make_mat("R3_Nozzle_Graphite_Matte", "#2A2C30", metallic=0.82, roughness=0.50, bump_str=0.015, bump_scale=28.0),
        "bell_in":    make_mat("R3_Nozzle_Inner_Carbon",   "#1B1C1E", metallic=0.60, roughness=0.72),
        "powerhead":  make_mat("R3_Powerhead_Alloy",       "#3C3F44", metallic=0.85, roughness=0.42, bump_str=0.018, bump_scale=22.0),
        "pipe_dark":  make_mat("R3_Pipe_DarkInconel",      "#232529", metallic=0.88, roughness=0.38),
        "flange":     make_mat("R3_Machined_Flange",       "#787E86", metallic=0.92, roughness=0.30),
        "rvac_bell":  make_mat("R3_RVac_Regen_Bell",       "#8A8E94", metallic=0.92, roughness=0.32, aniso=0.55, bump_str=0.025, bump_scale=45.0),
    }

    if not target_mesh_list:
        return mats_r3

    for me in target_mesh_list:
        if me is None or not hasattr(me, "materials"):
            continue
        for idx, mat in enumerate(list(me.materials)):
            if mat is None or any(mat is m for m in mats_r3.values()):
                continue
            mname = mat.name
            has_rbxx = False
            if mat.use_nodes and mat.node_tree:
                for n in mat.node_tree.nodes:
                    if n.type == 'TEX_IMAGE' and n.image is not None:
                        has_rbxx = True
                        break
            if is_rvac and (mname.endswith("512") or mname == "Material"):
                me.materials[idx] = mats_r3["rvac_bell"]
            elif has_rbxx or mname.endswith(("498", "499", "202")):
                me.materials[idx] = mats_r3["bell_sl"]
            elif mname.endswith(("504", "053")):
                me.materials[idx] = mats_r3["powerhead"]
            elif mname.endswith(("506", "204")):
                me.materials[idx] = mats_r3["flange"]
            elif mname.endswith("511"):
                me.materials[idx] = mats_r3["pipe_dark"]
            else:
                me.materials[idx] = mats_r3["powerhead"]
    return mats_r3


def build_materials() -> dict:
    """Crea la paleta PBR Cinema 4K (compatible con Cycles AgX y EEVEE) preservando
    100% las 30 claves legacy + weld_band + los 7 nuevos materiales específicos V3/S43."""
    return {
        "steel_a":          build_steel_304l_hero_mat("SH_Steel_304L_A",
                                                      col_dark=(0.47, 0.49, 0.52), col_light=(0.50, 0.52, 0.55),
                                                      metallic=0.96, rgh_min=0.15, rgh_max=0.24,
                                                      bump_strength=0.022, aniso=0.55, noise_scale=3.2,
                                                      enable_frost_soot=True, enable_weld_stitches=True),
        "steel_b":          build_steel_304l_hero_mat("SH_Steel_304L_B",
                                                      col_dark=(0.45, 0.47, 0.50), col_light=(0.48, 0.50, 0.53),
                                                      metallic=0.952, rgh_min=0.16, rgh_max=0.25,
                                                      bump_strength=0.024, aniso=0.52, noise_scale=3.5,
                                                      enable_frost_soot=True, enable_weld_stitches=True),
        "steel_in":         build_steel_304l_hero_mat("SH_Steel_304L_Inner",
                                                      col_dark=(0.24, 0.26, 0.29), col_light=(0.34, 0.37, 0.40),
                                                      metallic=0.90, rgh_min=0.28, rgh_max=0.40,
                                                      bump_strength=0.018, aniso=0.30, noise_scale=4.0,
                                                      enable_frost_soot=False, enable_weld_stitches=False),
        "weld":             make_mat("SH_Weld_Seam",         "#8A887E", metallic=0.90, roughness=0.38, bump_str=0.04, bump_scale=32.0),
        "weld_band":        build_steel_304l_hero_mat("SH_Steel_304L_WeldBand",
                                                      col_dark=(0.36, 0.35, 0.33), col_light=(0.43, 0.42, 0.40),
                                                      metallic=0.952, rgh_min=0.26, rgh_max=0.36,
                                                      bump_strength=0.032, aniso=0.35, noise_scale=4.2,
                                                      enable_frost_soot=True, enable_weld_stitches=False),
        "stringer":         make_mat("SH_Stringer_304L",     "#8A929B", metallic=0.88, roughness=0.36),
        "dome":             build_steel_304l_hero_mat("SH_Dome_304L",
                                                      col_dark=(0.38, 0.40, 0.43), col_light=(0.44, 0.46, 0.49),
                                                      metallic=0.94, rgh_min=0.18, rgh_max=0.28,
                                                      bump_strength=0.018, aniso=0.40, noise_scale=2.8,
                                                      enable_frost_soot=False, enable_weld_stitches=False),
        "thrust_puck":      make_mat("SH_Thrust_Puck",       "#585E66", metallic=0.90, roughness=0.34, bump_str=0.015, bump_scale=20.0),
        "downcomer":        make_mat("SH_Downcomer_Cryo",    "#C8D0D8", metallic=0.88, roughness=0.30),
        "header_lox":       make_mat("SH_Header_LOX",        "#BAC8D4", metallic=0.90, roughness=0.28),
        "header_ch4":       make_mat("SH_Header_CH4",        "#C2B49A", metallic=0.88, roughness=0.32),
        "tps":              make_tps_hex_mat("SH_TPS_Hex_Tiles", tile_width=0.18, enable_reentry_glow=True),
        "blanket":          make_mat("SH_TPS_White_Blanket", "#E4E6EA", metallic=0.02, roughness=0.86, bump_str=0.02, bump_scale=60.0),
        "dark_mech":        make_mat("SH_Dark_Mechanism",    "#262A30", metallic=0.78, roughness=0.44),
        "raceway":          build_steel_304l_hero_mat("SH_Raceway_Steel",
                                                      col_dark=(0.32, 0.34, 0.37), col_light=(0.40, 0.42, 0.46),
                                                      metallic=0.93, rgh_min=0.22, rgh_max=0.34,
                                                      bump_strength=0.020, aniso=0.35, noise_scale=4.5,
                                                      enable_frost_soot=False, enable_weld_stitches=False),
        "sqd":              make_mat("SH_SQD_Panel",         "#343A42", metallic=0.82, roughness=0.40),
        "copper":           make_mat("SH_Cryo_Pipe_Copper",  "#B67B52", metallic=0.92, roughness=0.28),
        "starlink":         make_mat("SH_Starlink_V3_Sat",   "#263344", metallic=0.60, roughness=0.32),
        "starlink_fr":      make_mat("SH_PEZ_Rack_Frame",    "#4A5058", metallic=0.80, roughness=0.42),
        "actuator":         make_mat("SH_TVC_Actuator",      "#3A424D", metallic=0.86, roughness=0.32),
        "accent_gold":      make_mat("SH_MLI_Foil_Gold",     "#C59B38", metallic=0.92, roughness=0.26, bump_str=0.03, bump_scale=40.0),
        # Materiales Block 3 (verificados con fotos B18-B24 / Ship 39-43)
        "hsr_fork":         make_mat("SH_HSR_Forged_Fork",   "#1E2023", metallic=0.78, roughness=0.44, bump_str=0.015, bump_scale=25.0),
        "dome_thermal":     make_mat("SH_Dome_Thermal_Coat", "#5B5F64", metallic=0.42, roughness=0.62, bump_str=0.025, bump_scale=18.0),
        "gridfin_hero":     make_mat("SH_GridFin_V3_Steel",  "#23262A", metallic=0.74, roughness=0.50, bump_str=0.020, bump_scale=22.0),
        "chine_waffle":     make_mat("SH_Chine_Waffle_Cap",  "#8D8475", metallic=0.88, roughness=0.36, bump_str=0.025, bump_scale=30.0),
        "base_tile_shield": make_mat("SH_Aft_Metal_Tiles",   "#6D6B68", metallic=0.85, roughness=0.46, bump_str=0.030, bump_scale=35.0),
        "copv_carbon":      make_mat("SH_COPV_CarbonFiber",  "#181A1E", metallic=0.18, roughness=0.34, coat=0.25, bump_str=0.012, bump_scale=90.0),
        "manifold_pipe":    make_mat("SH_Aft_Manifold_Pipe", "#94999E", metallic=0.95, roughness=0.28, aniso=0.45),
        "olm_bracket":      make_mat("SH_OLM_Lattice_Steel", "#757A80", metallic=0.92, roughness=0.36),
        "raptor3_graphite": make_mat("R3_Nozzle_Graphite_Matte", "#2A2C30", metallic=0.82, roughness=0.50, bump_str=0.015, bump_scale=28.0),
        "red_cover":        make_mat("SH_RemoveBeforeFlight", "#B82520", metallic=0.08, roughness=0.42),
        # 7 nuevos materiales Cinema V3 / S43 (sin logo X)
        "raptor_rvac_bronze": _build_rvac_regen_bronze_mat("SH_RVac_Regen_Bronze"),
        "raptor_inconel":     make_mat("SH_Raptor3_Inconel_Dark", "#26282C", metallic=0.86, roughness=0.45, bump_str=0.018, bump_scale=28.0),
        "vacuum_jacket":      make_mat("SH_Vacuum_Jacket_Cryo",   "#BAC4CE", metallic=0.92, roughness=0.30, aniso=0.45, bump_str=0.012, bump_scale=18.0),
        "starlink_solar":     _build_starlink_solar_mat("SH_Starlink_Solar_Array"),
        "starlink_frame":     make_mat("SH_Starlink_Frame_White", "#DCE0E6", metallic=0.18, roughness=0.36, bump_str=0.010, bump_scale=20.0),
        "tps_leeward_patch":  _build_hex_tps_mat("SH_TPS_Leeward_Patch", tile_width=0.18, enable_reentry_glow=False),
        "decal_s43":          make_mat("SH_Decal_S43_White",      "#EAECEF", metallic=0.04, roughness=0.44, coat=0.05, bump_str=0.008, bump_scale=30.0),
    }


# ------------------------------------------------------------------ HELPERS GEOMETRICOS (CON UV AUTOMATICO)

def link_mesh(name: str, bm: bmesh.types.BMesh, mat, coll, parent=None, smooth=True,
              sharp_angle_deg=32.0, auto_uv='BOX', uv_scale=1.0):
    me = bpy.data.meshes.new(f"{name}_Mesh")
    bm.normal_update()
    if not bm.loops.layers.uv:
        if auto_uv == 'CYL':
            apply_cylindrical_uv(bm, tile_scale_u=uv_scale, tile_scale_v=uv_scale)
        elif auto_uv == 'POLAR':
            apply_polar_uv(bm, scale=uv_scale)
        elif auto_uv == 'BOX':
            apply_box_uv(bm, scale=uv_scale)
    if smooth and sharp_angle_deg is not None:
        thresh = math.radians(sharp_angle_deg)
        sharp_edges = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > thresh]
        if sharp_edges:
            bmesh.ops.split_edges(bm, edges=sharp_edges)
            bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    if smooth:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    ob = bpy.data.objects.new(name, me)
    if mat is not None:
        if isinstance(mat, (list, tuple)):
            for m_item in mat:
                if m_item is not None:
                    ob.data.materials.append(m_item)
        else:
            ob.data.materials.append(mat)
    (coll or bpy.context.scene.collection).objects.link(ob)
    if parent is not None:
        ob.parent = parent
    return ob


def make_cyl_ring(name: str, z0: float, h: float, r_out=R_OUT, r_in=R_IN, n_seg=N_SEG,
                  mat=None, coll=None, parent=None,
                  cutout_ang_range=None, cutout_z_range=None):
    """Crea un anillo cilíndrico hueco con espesor real, UV cilíndrico métrico limpio y recorte opcional."""
    bm = bmesh.new()
    z_levels = [z0, z0 + h]
    if cutout_z_range:
        cz0, cz1 = cutout_z_range
        if z0 < cz0 < z0 + h:
            z_levels.append(cz0)
        if z0 < cz1 < z0 + h:
            z_levels.append(cz1)
        z_levels = sorted(set(z_levels))

    for iz in range(len(z_levels) - 1):
        za, zb = z_levels[iz], z_levels[iz + 1]
        in_cut_z = False
        if cutout_z_range:
            zm = 0.5 * (za + zb)
            in_cut_z = (cutout_z_range[0] <= zm <= cutout_z_range[1])

        for i in range(n_seg):
            a0 = 2.0 * math.pi * i / n_seg
            a1 = 2.0 * math.pi * ((i + 1) % n_seg) / n_seg
            am = 2.0 * math.pi * (i + 0.5) / n_seg
            if in_cut_z and cutout_ang_range:
                if cutout_ang_range[0] <= am <= cutout_ang_range[1]:
                    continue

            c0, s0 = math.cos(a0), math.sin(a0)
            c1, s1 = math.cos(a1), math.sin(a1)
            vo0 = bm.verts.new((r_out * c0, r_out * s0, za))
            vo1 = bm.verts.new((r_out * c1, r_out * s1, za))
            vo2 = bm.verts.new((r_out * c1, r_out * s1, zb))
            vo3 = bm.verts.new((r_out * c0, r_out * s0, zb))

            vi0 = bm.verts.new((r_in * c0, r_in * s0, za))
            vi1 = bm.verts.new((r_in * c1, r_in * s1, za))
            vi2 = bm.verts.new((r_in * c1, r_in * s1, zb))
            vi3 = bm.verts.new((r_in * c0, r_in * s0, zb))

            bm.faces.new((vo0, vo1, vo2, vo3))
            bm.faces.new((vi1, vi0, vi3, vi2))
            bm.faces.new((vo0, vi0, vi1, vo1))
            bm.faces.new((vo3, vo2, vi2, vi3))
            if in_cut_z and cutout_ang_range:
                a_prev = 2.0 * math.pi * ((i - 0.5) % n_seg) / n_seg
                a_next = 2.0 * math.pi * ((i + 1.5) % n_seg) / n_seg
                if cutout_ang_range[0] <= a_prev <= cutout_ang_range[1]:
                    bm.faces.new((vi0, vo0, vo3, vi3))
                if cutout_ang_range[0] <= a_next <= cutout_ang_range[1]:
                    bm.faces.new((vo1, vi1, vi2, vo2))

    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    apply_cylindrical_uv(bm, tile_scale_u=1.0, tile_scale_v=1.0, radius_ref=r_out)

    if cutout_z_range:
        cut_edges = [
            e for e in bm.edges if len(e.link_faces) == 2 and (
                (abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-3 and
                 (abs(e.verts[0].co.z - cutout_z_range[0]) < 1e-3 or abs(e.verts[0].co.z - cutout_z_range[1]) < 1e-3))
                or e.calc_face_angle(0.0) > math.radians(28.0)
            )
        ]
        if cut_edges:
            bmesh.ops.split_edges(bm, edges=cut_edges)
    return link_mesh(name, bm, mat, coll, parent, smooth=True, sharp_angle_deg=28.0, auto_uv=None)


def _sutherland_hodgman_clip_z(poly, z_min: float, z_max: float):
    """Recorta un polígono 2D (u, z) al intervalo z in [z_min, z_max]."""
    def clip_edge(pts, is_inside, intersect_fn):
        if not pts:
            return []
        out = []
        prev = pts[-1]
        prev_in = is_inside(prev)
        for curr in pts:
            curr_in = is_inside(curr)
            if curr_in:
                if not prev_in:
                    out.append(intersect_fn(prev, curr))
                out.append(curr)
            elif prev_in:
                out.append(intersect_fn(prev, curr))
            prev = curr
            prev_in = curr_in
        return out

    def hit_z(p0, p1, z_target):
        dz = p1[1] - p0[1]
        if abs(dz) < 1e-12:
            return (p0[0], z_target)
        t = (z_target - p0[1]) / dz
        return (p0[0] + t * (p1[0] - p0[0]), z_target)

    res = clip_edge(poly, lambda p: p[1] >= z_min - 1e-7, lambda a, b: hit_z(a, b, z_min))
    res = clip_edge(res, lambda p: p[1] <= z_max + 1e-7, lambda a, b: hit_z(a, b, z_max))

    # Deduplicar vértices consecutivos idénticos
    cleaned = []
    for p in res:
        if not cleaned or (abs(p[0] - cleaned[-1][0]) > 1e-7 or abs(p[1] - cleaned[-1][1]) > 1e-7):
            cleaned.append(p)
    if len(cleaned) >= 2 and abs(cleaned[0][0] - cleaned[-1][0]) <= 1e-7 and abs(cleaned[0][1] - cleaned[-1][1]) <= 1e-7:
        cleaned.pop()
    return cleaned if len(cleaned) >= 3 else []


def make_cyl_ring_with_rounded_cutout(
    name: str,
    z0: float,
    h: float,
    r_out: float = R_OUT,
    r_in: float = R_IN,
    n_seg: int = N_SEG,
    mat=None,
    coll=None,
    parent=None,
    cutout_ang_range=None,
    cutout_z_range=None,
    corner_r: float = 0.22,
    n_corner_seg: int = 8,
    use_cyl_split_normals: bool = True,
    corner_radius: float = None,
):
    """Crea un anillo cilíndrico manifold con recorte de esquinas redondeadas (PEZ/SQD) en (u, z),
    recortado exactamente a [z0, z0 + h] y normales analíticas cilíndricas personalizadas en Blender 5.1.2
    (sin pinzamientos especulares alrededor de las esquinas redondeadas)."""
    if corner_radius is not None:
        corner_r = corner_radius

    bm = bmesh.new()
    lay_zone = bm.faces.layers.int.new("surf_zone")

    has_cut = (
        cutout_ang_range is not None
        and cutout_z_range is not None
        and cutout_z_range[1] > z0 + 1e-5
        and cutout_z_range[0] < z0 + h - 1e-5
        and cutout_ang_range[1] > cutout_ang_range[0] + 1e-5
    )

    if not has_cut:
        for i in range(n_seg):
            a0 = 2.0 * math.pi * i / n_seg
            a1 = 2.0 * math.pi * ((i + 1) % n_seg) / n_seg
            c0, s0 = math.cos(a0), math.sin(a0)
            c1, s1 = math.cos(a1), math.sin(a1)
            vo0 = bm.verts.new((r_out * c0, r_out * s0, z0))
            vo1 = bm.verts.new((r_out * c1, r_out * s1, z0))
            vo2 = bm.verts.new((r_out * c1, r_out * s1, z0 + h))
            vo3 = bm.verts.new((r_out * c0, r_out * s0, z0 + h))
            vi0 = bm.verts.new((r_in * c0, r_in * s0, z0))
            vi1 = bm.verts.new((r_in * c1, r_in * s1, z0))
            vi2 = bm.verts.new((r_in * c1, r_in * s1, z0 + h))
            vi3 = bm.verts.new((r_in * c0, r_in * s0, z0 + h))
            f_o = bm.faces.new((vo0, vo1, vo2, vo3)); f_o[lay_zone] = 1
            f_i = bm.faces.new((vi1, vi0, vi3, vi2)); f_i[lay_zone] = 2
            f_b = bm.faces.new((vo0, vi0, vi1, vo1)); f_b[lay_zone] = 3
            f_t = bm.faces.new((vo3, vo2, vi2, vi3)); f_t[lay_zone] = 4
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        apply_cylindrical_uv(bm, tile_scale_u=1.0, tile_scale_v=1.0, radius_ref=r_out)
    else:
        a0, a1 = cutout_ang_range
        circ = 2.0 * math.pi * r_out
        u_min = a0 * r_out
        u_max = a1 * r_out
        u_end = u_min + circ
        cz0, cz1 = cutout_z_range
        rc = min(max(0.0, corner_r), 0.45 * (u_max - u_min), 0.45 * (cz1 - cz0))
        m = max(2, int(n_corner_seg) // 2)

        def lin_vals(va, vb, steps):
            return [va + (vb - va) * (k / steps) for k in range(steps + 1)]

        # Estaciones U sobre [u_min, u_end]
        du_seg = circ / n_seg
        n_mid = max(4, int(round((u_max - u_min - 2.0 * rc) / du_seg)))
        n_out = max(12, int(round((u_end - u_max) / du_seg)))

        u_bands = []
        if rc > 1e-5:
            u_L = lin_vals(u_min, u_min + rc, m)
            u_M = lin_vals(u_min + rc, u_max - rc, n_mid)
            u_R = lin_vals(u_max - rc, u_max, m)
        else:
            u_L = [u_min]
            u_M = lin_vals(u_min, u_max, n_mid)
            u_R = [u_max]
        u_O = lin_vals(u_max, u_end, n_out)

        u_all = u_L[:-1] + u_M[:-1] + u_R[:-1] + u_O
        i_u_min = 0
        i_u_lrc = len(u_L) - 1
        i_u_rrc = i_u_lrc + len(u_M) - 1
        i_u_max = i_u_rrc + len(u_R) - 1

        # Estaciones Z sobre [min(z0, cz0), max(z0 + h, cz1)]
        z_dom_min = min(z0, cz0)
        z_dom_max = max(z0 + h, cz1)
        z_all = []
        if z_dom_min < cz0 - 1e-6:
            z_all.extend([z_dom_min])
        i_z_cz0 = len(z_all)
        if rc > 1e-5:
            z_B = lin_vals(cz0, cz0 + rc, m)
            n_zmid = max(2, int(round((cz1 - cz0 - 2.0 * rc) / 0.25)))
            z_M = lin_vals(cz0 + rc, cz1 - rc, n_zmid)
            z_T = lin_vals(cz1 - rc, cz1, m)
        else:
            z_B = [cz0]
            n_zmid = max(2, int(round((cz1 - cz0) / 0.25)))
            z_M = lin_vals(cz0, cz1, n_zmid)
            z_T = [cz1]
        z_all.extend(z_B[:-1] + z_M[:-1] + z_T)
        i_z_brc = i_z_cz0 + len(z_B) - 1
        i_z_trc = i_z_brc + len(z_M) - 1
        i_z_cz1 = i_z_trc + len(z_T) - 1
        if z_dom_max > cz1 + 1e-6:
            z_all.append(z_dom_max)

        polys_2d = []
        # Celdas de rejilla sólida fuera del rectángulo del recorte [i_u_min..i_u_max] x [i_z_cz0..i_z_cz1]
        for iz in range(len(z_all) - 1):
            za, zb = z_all[iz], z_all[iz + 1]
            in_z_cut = (i_z_cz0 <= iz < i_z_cz1)
            for iu in range(len(u_all) - 1):
                ua, ub = u_all[iu], u_all[iu + 1]
                in_u_cut = (i_u_min <= iu < i_u_max)
                if in_z_cut and in_u_cut:
                    continue
                polys_2d.append([(ua, za), (ub, za), (ub, zb), (ua, zb)])

        # 4 esquinas redondeadas dentro de las 4 cajas [u_min..u_min+rc] x [cz0..cz0+rc], etc.
        if rc > 1e-5:
            # BL: outer L CCW from (u_min, cz0+rc) -> (u_min, cz0) -> (u_min+rc, cz0)
            l_bl = ([(u_min, z_B[m - k]) for k in range(m)]
                    + [(u_L[k], cz0) for k in range(m + 1)])
            a_bl = [(u_min + rc + rc * math.cos(math.pi + 0.5 * math.pi * k / (2 * m)),
                     cz0 + rc + rc * math.sin(math.pi + 0.5 * math.pi * k / (2 * m)))
                    for k in range(2 * m + 1)]

            # BR: outer L CCW from (u_max-rc, cz0) -> (u_max, cz0) -> (u_max, cz0+rc)
            l_br = ([(u_R[k], cz0) for k in range(m)]
                    + [(u_max, z_B[k]) for k in range(m + 1)])
            a_br = [(u_max - rc + rc * math.cos(1.5 * math.pi + 0.5 * math.pi * k / (2 * m)),
                     cz0 + rc + rc * math.sin(1.5 * math.pi + 0.5 * math.pi * k / (2 * m)))
                    for k in range(2 * m + 1)]

            # TR: outer L CCW from (u_max, cz1-rc) -> (u_max, cz1) -> (u_max-rc, cz1)
            l_tr = ([(u_max, z_T[k]) for k in range(m)]
                    + [(u_R[m - k], cz1) for k in range(m + 1)])
            a_tr = [(u_max - rc + rc * math.cos(0.0 + 0.5 * math.pi * k / (2 * m)),
                     cz1 - rc + rc * math.sin(0.0 + 0.5 * math.pi * k / (2 * m)))
                    for k in range(2 * m + 1)]

            # TL: outer L CCW from (u_min+rc, cz1) -> (u_min, cz1) -> (u_min, cz1-rc)
            l_tl = ([(u_L[m - k], cz1) for k in range(m)]
                    + [(u_min, z_T[m - k]) for k in range(m + 1)])
            a_tl = [(u_min + rc + rc * math.cos(0.5 * math.pi + 0.5 * math.pi * k / (2 * m)),
                     cz1 - rc + rc * math.sin(0.5 * math.pi + 0.5 * math.pi * k / (2 * m)))
                    for k in range(2 * m + 1)]

            for l_pts, a_pts in ((l_bl, a_bl), (l_br, a_br), (l_tr, a_tr), (l_tl, a_tl)):
                for k in range(2 * m):
                    if k == 0:
                        polys_2d.append([l_pts[0], l_pts[1], a_pts[1]])
                    elif k == 2 * m - 1:
                        polys_2d.append([l_pts[k], l_pts[k + 1], a_pts[k]])
                    else:
                        polys_2d.append([l_pts[k], l_pts[k + 1], a_pts[k + 1], a_pts[k]])

        # Recortar en Z al intervalo [z0, z0 + h] y deduplicar clave 2D en el cilindro cerrado
        def key2d(pt):
            u_w = pt[0]
            if abs(u_w - u_end) < 1e-5:
                u_w = u_min
            return (round(u_w, 6), round(pt[1], 6))

        clipped_polys = []
        vert_coords = {}
        v_out_map = {}
        v_in_map = {}

        def get_pair(k, pt):
            if k not in v_out_map:
                ang = pt[0] / r_out
                ca, sa = math.cos(ang), math.sin(ang)
                z_val = pt[1]
                v_out_map[k] = bm.verts.new((r_out * ca, r_out * sa, z_val))
                v_in_map[k] = bm.verts.new((r_in * ca, r_in * sa, z_val))
                vert_coords[k] = (pt[0], z_val)
            return v_out_map[k], v_in_map[k]

        edge_counts = {}
        for poly in polys_2d:
            cp_poly = _sutherland_hodgman_clip_z(poly, z0, z0 + h)
            if not cp_poly:
                continue
            keys = []
            for pt in cp_poly:
                k = key2d(pt)
                if not keys or keys[-1] != k:
                    keys.append(k)
                    get_pair(k, pt)
            if len(keys) >= 2 and keys[0] == keys[-1]:
                keys.pop()
            if len(keys) < 3:
                continue
            clipped_polys.append(keys)
            n_k = len(keys)
            for idx in range(n_k):
                ka, kb = keys[idx], keys[(idx + 1) % n_k]
                ek = (ka, kb) if ka < kb else (kb, ka)
                edge_counts[ek] = edge_counts.get(ek, 0) + 1

        # Caras exteriores (zone 1) e interiores (zone 2)
        for keys in clipped_polys:
            f_o = bm.faces.new([v_out_map[k] for k in keys])
            f_o[lay_zone] = 1
            f_i = bm.faces.new([v_in_map[k] for k in reversed(keys)])
            f_i[lay_zone] = 2

        # Tapas inferior (zone 3), superior (zone 4) y paredes del recorte redondeado (zone 5)
        for keys in clipped_polys:
            n_k = len(keys)
            for idx in range(n_k):
                ka, kb = keys[idx], keys[(idx + 1) % n_k]
                ek = (ka, kb) if ka < kb else (kb, ka)
                if edge_counts.get(ek, 0) == 1:
                    f_cap = bm.faces.new((v_out_map[ka], v_in_map[ka], v_in_map[kb], v_out_map[kb]))
                    za, zb = vert_coords[ka][1], vert_coords[kb][1]
                    if abs(za - z0) < 1e-4 and abs(zb - z0) < 1e-4:
                        f_cap[lay_zone] = 3
                    elif abs(za - (z0 + h)) < 1e-4 and abs(zb - (z0 + h)) < 1e-4:
                        f_cap[lay_zone] = 4
                    else:
                        f_cap[lay_zone] = 5

        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        apply_cylindrical_uv(bm, tile_scale_u=1.0, tile_scale_v=1.0, radius_ref=r_out)
        uv_layer = bm.loops.layers.uv.verify()
        for f in bm.faces:
            if f[lay_zone] in (3, 4, 5):
                _assign_face_box_uv(f, uv_layer, scale=1.0)

    if use_cyl_split_normals:
        ob = link_mesh(name, bm, mat, coll, parent, smooth=True, sharp_angle_deg=None, auto_uv=None)
        me = ob.data
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        zone_attr = me.attributes.get("surf_zone")
        if zone_attr is not None:
            zones = [zone_attr.data[p.index].value for p in me.polygons]
            # Mapa rápido vértice -> polígonos zone 5 para suavizar únicamente las esquinas redondeadas
            vert_z5_polys = {}
            for p in me.polygons:
                if zones[p.index] == 5:
                    for vi in p.vertices:
                        vert_z5_polys.setdefault(vi, []).append(p)

            loop_norms = [None] * len(me.loops)
            for p in me.polygons:
                z_id = zones[p.index]
                pn = p.normal
                for li in p.loop_indices:
                    vi = me.loops[li].vertex_index
                    co = me.vertices[vi].co
                    if z_id == 1:
                        v = Vector((co.x, co.y, 0.0))
                        loop_norms[li] = v.normalized() if v.length > 1e-6 else pn
                    elif z_id == 2:
                        v = Vector((-co.x, -co.y, 0.0))
                        loop_norms[li] = v.normalized() if v.length > 1e-6 else pn
                    elif z_id == 3:
                        loop_norms[li] = Vector((0.0, 0.0, -1.0))
                    elif z_id == 4:
                        loop_norms[li] = Vector((0.0, 0.0, 1.0))
                    else:
                        acc = Vector((0.0, 0.0, 0.0))
                        for np_poly in vert_z5_polys.get(vi, (p,)):
                            if pn.dot(np_poly.normal) > 0.70:
                                acc += np_poly.normal
                        loop_norms[li] = acc.normalized() if acc.length > 1e-6 else pn
            me.normals_split_custom_set(loop_norms)
            me.attributes.remove(zone_attr)
            me.update()
        return ob

    return link_mesh(name, bm, mat, coll, parent, smooth=True, sharp_angle_deg=28.0, auto_uv=None)


def make_weld_band(name: str, z: float, r=R_OUT + 0.005, thickness=0.020, width_r=0.010,
                   n_seg=N_SEG, mat=None, coll=None, parent=None):
    """Anillo sutil de cordón de soldadura circunferencial entre anillos 304L."""
    bm = bmesh.new()
    za, zb = z - thickness * 0.5, z + thickness * 0.5
    ri = r - width_r
    for i in range(n_seg):
        a0 = 2.0 * math.pi * i / n_seg
        a1 = 2.0 * math.pi * ((i + 1) % n_seg) / n_seg
        c0, s0 = math.cos(a0), math.sin(a0)
        c1, s1 = math.cos(a1), math.sin(a1)
        vo0 = bm.verts.new((r * c0, r * s0, za))
        vo1 = bm.verts.new((r * c1, r * s1, za))
        vo2 = bm.verts.new((r * c1, r * s1, zb))
        vo3 = bm.verts.new((r * c0, r * s0, zb))
        vi0 = bm.verts.new((ri * c0, ri * s0, za))
        vi1 = bm.verts.new((ri * c1, ri * s1, za))
        vi2 = bm.verts.new((ri * c1, ri * s1, zb))
        vi3 = bm.verts.new((ri * c0, ri * s0, zb))
        bm.faces.new((vo0, vo1, vo2, vo3))
        bm.faces.new((vo0, vi0, vi1, vo1))
        bm.faces.new((vo3, vo2, vi2, vi3))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    apply_cylindrical_uv(bm, radius_ref=r)
    return link_mesh(name, bm, mat, coll, parent, smooth=True, auto_uv=None)


def make_vertical_wave_weld(name: str, z0: float, h: float, ang_deg: float, r=R_OUT + 0.005,
                            mat=None, coll=None, parent=None):
    """Costura vertical láser (wave-weld) escalonada por anillo en la piel exterior 304L."""
    bm = bmesh.new()
    ang = math.radians(ang_deg)
    c, s = math.cos(ang), math.sin(ang)
    n_steps = 12
    tx, ty = -s, c
    w_half = 0.028
    for i in range(n_steps):
        za = z0 + h * (i / n_steps)
        zb = z0 + h * ((i + 1) / n_steps)
        zig_a = 0.012 * (1 if i % 2 == 0 else -1)
        zig_b = 0.012 * (1 if (i + 1) % 2 == 0 else -1)
        pa0 = Vector((r * c + (zig_a - w_half) * tx, r * s + (zig_a - w_half) * ty, za))
        pa1 = Vector((r * c + (zig_a + w_half) * tx, r * s + (zig_a + w_half) * ty, za))
        pb1 = Vector((r * c + (zig_b + w_half) * tx, r * s + (zig_b + w_half) * ty, zb))
        pb0 = Vector((r * c + (zig_b - w_half) * tx, r * s + (zig_b - w_half) * ty, zb))
        v0, v1, v2, v3 = bm.verts.new(pa0), bm.verts.new(pa1), bm.verts.new(pb1), bm.verts.new(pb0)
        bm.faces.new((v0, v1, v2, v3))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    apply_cylindrical_uv(bm, radius_ref=r)
    return link_mesh(name, bm, mat, coll, parent, smooth=False, auto_uv=None)


def make_stringers(name: str, z0: float, z1: float, count=64, r_in=R_IN, depth=0.09, width=0.06,
                   mat=None, coll=None, parent=None, skip_ang_range=None, omega_profile=True):
    """Crea N stringers longitudinales internos tipo perfil omega/sombrero real (o prisma ligero)."""
    bm = bmesh.new()
    h = z1 - z0
    if omega_profile:
        hw = width * 0.5
        tw = width * 0.28
        prof = [
            (0.002, -hw * 1.45),
            (0.002, -hw),
            (-depth, -tw),
            (-depth,  tw),
            (0.002,  hw),
            (0.002,  hw * 1.45),
        ]
        for i in range(count):
            ang = 2.0 * math.pi * i / count
            if skip_ang_range and (skip_ang_range[0] <= ang <= skip_ang_range[1]):
                continue
            c, s = math.cos(ang), math.sin(ang)
            v_bot = []
            v_top = []
            for dx, dy in prof:
                rx = r_in + dx
                wx = rx * c - dy * s
                wy = rx * s + dy * c
                v_bot.append(bm.verts.new((wx, wy, z0)))
                v_top.append(bm.verts.new((wx, wy, z1)))
            for j in range(len(prof) - 1):
                bm.faces.new((v_bot[j], v_bot[j + 1], v_top[j + 1], v_top[j]))
    else:
        r_mid = r_in - depth * 0.5
        zm = 0.5 * (z0 + z1)
        for i in range(count):
            ang = 2.0 * math.pi * i / count
            if skip_ang_range and (skip_ang_range[0] <= ang <= skip_ang_range[1]):
                continue
            M = (Matrix.Translation((r_mid * math.cos(ang), r_mid * math.sin(ang), zm))
                 @ Matrix.Rotation(ang, 4, 'Z')
                 @ Matrix.Diagonal((depth, width, h, 1.0)))
            bmesh.ops.create_cube(bm, size=1.0, matrix=M)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    apply_cylindrical_uv(bm, radius_ref=r_in)
    return link_mesh(name, bm, mat, coll, parent, smooth=False, auto_uv=None)


def make_internal_frame_ring(name: str, z: float, r_in=R_IN, radial_depth=0.22, height=0.14,
                             n_seg=64, mat=None, coll=None, parent=None):
    """Anillo estructural interno (anillo de compresión o Y-ring)."""
    return make_cyl_ring(name, z - height * 0.5, height, r_out=r_in, r_in=r_in - radial_depth,
                         n_seg=n_seg, mat=mat, coll=coll, parent=parent)


def make_perforated_slosh_baffle(name: str, z: float, r_in=R_IN, radial_depth=0.40, height=0.07,
                                 n_seg=64, n_brackets=16, mat=None, coll=None, parent=None):
    """Slosh baffle anti-oleaje con anillo aligerado segmentado y cartelas radiales de refuerzo."""
    bm = bmesh.new()
    z0, z1 = z - height * 0.5, z + height * 0.5
    r_mid = r_in - radial_depth * 0.55
    r_inner = r_in - radial_depth
    for i in range(n_seg):
        a0 = 2.0 * math.pi * i / n_seg
        a1 = 2.0 * math.pi * ((i + 1) % n_seg) / n_seg
        c0, s0, c1, s1 = math.cos(a0), math.sin(a0), math.cos(a1), math.sin(a1)
        for ra, rb in ((r_in, r_mid),):
            vo0, vo1 = bm.verts.new((ra * c0, ra * s0, z0)), bm.verts.new((ra * c1, ra * s1, z0))
            vo2, vo3 = bm.verts.new((ra * c1, ra * s1, z1)), bm.verts.new((ra * c0, ra * s0, z1))
            vi0, vi1 = bm.verts.new((rb * c0, rb * s0, z0)), bm.verts.new((rb * c1, rb * s1, z0))
            vi2, vi3 = bm.verts.new((rb * c1, rb * s1, z1)), bm.verts.new((rb * c0, rb * s0, z1))
            bm.faces.new((vo0, vi0, vi1, vo1))
            bm.faces.new((vo3, vo2, vi2, vi3))
            bm.faces.new((vi1, vi0, vi3, vi2))
        if (i % 2) == 0:
            vo0, vo1 = bm.verts.new((r_mid * c0, r_mid * s0, z0)), bm.verts.new((r_mid * c1, r_mid * s1, z0))
            vo2, vo3 = bm.verts.new((r_mid * c1, r_mid * s1, z1)), bm.verts.new((r_mid * c0, r_mid * s0, z1))
            vi0, vi1 = bm.verts.new((r_inner * c0, r_inner * s0, z0)), bm.verts.new((r_inner * c1, r_inner * s1, z0))
            vi2, vi3 = bm.verts.new((r_inner * c1, r_inner * s1, z1)), bm.verts.new((r_inner * c0, r_inner * s0, z1))
            bm.faces.new((vo0, vi0, vi1, vo1))
            bm.faces.new((vo3, vo2, vi2, vi3))
            bm.faces.new((vi1, vi0, vi3, vi2))
            bm.faces.new((vo0, vo3, vi3, vi0))
            bm.faces.new((vo1, vi1, vi2, vo2))

    for k in range(n_brackets):
        ang = 2.0 * math.pi * k / n_brackets
        M = (Matrix.Translation(((r_in - radial_depth * 0.45) * math.cos(ang),
                                 (r_in - radial_depth * 0.45) * math.sin(ang),
                                 z - height * 1.4))
             @ Matrix.Rotation(ang, 4, 'Z')
             @ Matrix.Diagonal((radial_depth * 0.85, 0.035, height * 2.1, 1.0)))
        bmesh.ops.create_cube(bm, size=1.0, matrix=M)

    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    apply_polar_uv(bm, scale=2.0)
    return link_mesh(name, bm, mat, coll, parent, smooth=False, auto_uv=None)


def make_dome(name: str, z_base: float, rise: float, r_outer=R_IN, wall_t=0.06,
              convex_up=True, center_hole_r=0.0, n_seg=72, n_rings=16,
              mat=None, coll=None, parent=None):
    """Domo elipsoidal aplanado (Block 3) con espesor real de pared, UV polar limpio y orificio central opcional."""
    bm = bmesh.new()
    sign = 1.0 if convex_up else -1.0

    rings_out = []
    rings_in = []
    for ir in range(n_rings + 1):
        t = ir / n_rings
        r_curr = r_outer * math.cos(t * math.pi * 0.5)
        if r_curr < center_hole_r:
            r_curr = center_hole_r
        s_arg = max(0.0, 1.0 - (r_curr / r_outer) ** 2)
        z_off = sign * rise * math.sqrt(s_arg)
        z_in_off = z_off - sign * wall_t

        ro_row = []
        ri_row = []
        for iseg in range(n_seg):
            ang = 2.0 * math.pi * iseg / n_seg
            c, s = math.cos(ang), math.sin(ang)
            ro_row.append(bm.verts.new((r_curr * c, r_curr * s, z_base + z_off)))
            ri_row.append(bm.verts.new((max(center_hole_r, r_curr - 0.015) * c,
                                        max(center_hole_r, r_curr - 0.015) * s,
                                        z_base + z_in_off)))
        rings_out.append(ro_row)
        rings_in.append(ri_row)
        if r_curr <= center_hole_r + 1e-4 and ir < n_rings:
            break

    n_actual = len(rings_out)
    for ir in range(n_actual - 1):
        for iseg in range(n_seg):
            jn = (iseg + 1) % n_seg
            a, b, c, d = rings_out[ir][iseg], rings_out[ir][jn], rings_out[ir + 1][jn], rings_out[ir + 1][iseg]
            if a != d and b != c:
                bm.faces.new((a, b, c, d))
            ai, bi, ci, di = rings_in[ir][iseg], rings_in[ir][jn], rings_in[ir + 1][jn], rings_in[ir + 1][iseg]
            if ai != di and bi != ci:
                bm.faces.new((bi, ai, di, ci))

    for iseg in range(n_seg):
        jn = (iseg + 1) % n_seg
        bm.faces.new((rings_out[0][iseg], rings_in[0][iseg], rings_in[0][jn], rings_out[0][jn]))
        if center_hole_r > 0.01:
            bm.faces.new((rings_out[-1][iseg], rings_out[-1][jn], rings_in[-1][jn], rings_in[-1][iseg]))

    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    apply_polar_uv(bm, scale=2.0)
    return link_mesh(name, bm, mat, coll, parent, smooth=True, auto_uv=None)


def make_capsule_tank(name: str, p0, p1, radius, segs=20, cap_rings=5,
                      mat=None, coll=None, parent=None):
    """Botella de presión / COPV con casquetes hemisféricos reales y cuello/válvula superior."""
    v0, v1 = Vector(p0), Vector(p1)
    dv = v1 - v0
    total_len = dv.length
    if total_len < radius * 2.1:
        return make_tube(name, p0, p1, radius, segs=segs, mat=mat, coll=coll, parent=parent)

    cyl_len = total_len - 2.0 * radius
    mid = (v0 + v1) * 0.5
    q = Vector((0, 0, 1)).rotation_difference(dv.normalized())
    xform = Matrix.Translation(mid) @ q.to_matrix().to_4x4()

    bm = bmesh.new()
    z_prof = []
    for i in range(cap_rings):
        phi = -math.pi * 0.5 + (math.pi * 0.5) * (i / cap_rings)
        z_prof.append((-cyl_len * 0.5 + radius * math.sin(phi), max(0.002, radius * math.cos(phi))))
    z_prof.append((-cyl_len * 0.5, radius))
    z_prof.append(( cyl_len * 0.5, radius))
    for i in range(1, cap_rings + 1):
        phi = (math.pi * 0.5) * (i / cap_rings)
        z_prof.append((cyl_len * 0.5 + radius * math.sin(phi), max(0.002, radius * math.cos(phi))))

    rings = []
    for zl, rl in z_prof:
        row = []
        for s in range(segs):
            ang = 2.0 * math.pi * s / segs
            p_world = xform @ Vector((rl * math.cos(ang), rl * math.sin(ang), zl))
            row.append(bm.verts.new(p_world))
        rings.append(row)

    for ir in range(len(rings) - 1):
        for s in range(segs):
            sn = (s + 1) % segs
            bm.faces.new((rings[ir][s], rings[ir][sn], rings[ir + 1][sn], rings[ir + 1][s]))

    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=12,
        radius1=radius * 0.24, radius2=radius * 0.18, depth=radius * 0.45,
        matrix=xform @ Matrix.Translation((0.0, 0.0, total_len * 0.5 + radius * 0.18))
    )
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return link_mesh(name, bm, mat, coll, parent, smooth=True, auto_uv='BOX', uv_scale=0.5)


def _parse_cutout_rects(cutout_rects, ang_mid_deg: float = 270.0):
    """Normaliza rectángulos de recorte a [(a0_deg, a1_deg, cz0, cz1), ...] dentro de
    [ang_mid_deg - 180, ang_mid_deg + 180], dividiendo los que cruzan la costura +-180 deg."""
    if not cutout_rects:
        return []
    dom_lo = ang_mid_deg - 180.0
    dom_hi = ang_mid_deg + 180.0
    out = []
    for item in cutout_rects:
        if isinstance(item, dict):
            ar = item.get("ang") or item.get("ang_deg")
            zr = item.get("z")
            a0, a1 = float(ar[0]), float(ar[1])
            cz0, cz1 = float(zr[0]), float(zr[1])
        elif len(item) == 2:
            (a0, a1), (cz0, cz1) = item
        else:
            a0, a1, cz0, cz1 = item
        a0, a1 = float(a0), float(a1)
        cz0, cz1 = float(cz0), float(cz1)
        if a1 < a0:
            a0, a1 = a1, a0
        if cz1 < cz0:
            cz0, cz1 = cz1, cz0
        if a1 - a0 >= 360.0 - 1e-6:
            out.append((dom_lo, dom_hi, cz0, cz1))
            continue
        while a0 >= dom_hi - 1e-9:
            a0 -= 360.0
            a1 -= 360.0
        while a0 < dom_lo - 1e-9:
            a0 += 360.0
            a1 += 360.0
        if a1 <= dom_hi + 1e-9:
            out.append((a0, min(dom_hi, a1), cz0, cz1))
        else:
            out.append((a0, dom_hi, cz0, cz1))
            if a1 - 360.0 > dom_lo + 1e-9:
                out.append((dom_lo, min(dom_hi, a1 - 360.0), cz0, cz1))
    return out


def _in_cutout_rect(am: float, zm: float, cuts: list, ang_mid_deg: float) -> bool:
    """Evalúa si (am, zm) cae dentro de algún rectángulo normalizado modulo 360 grados."""
    if not cuts:
        return False
    dom_lo = ang_mid_deg - 180.0
    am_n = dom_lo + ((am - dom_lo) % 360.0)
    for ca0, ca1, cz0, cz1 in cuts:
        if (ca0 <= am_n <= ca1 or ca0 <= am <= ca1) and cz0 <= zm <= cz1:
            return True
    return False


def _build_grid_shell_with_cutouts(
    bm: bmesh.types.BMesh,
    ang_grid: list,
    z_grid: list,
    r0_fn,
    r1_fn,
    z0_fn=None,
    z1_fn=None,
    active_fn=None,
    is_closed_ring: bool = False,
):
    """Construye una lámina doble estanca (outer + inner + tapas en cada borde de máscara)
    sobre una rejilla (z_grid x ang_grid) sin T-junctions, sin grietas ni vértices sueltos."""
    lay_cap = bm.faces.layers.int.verify()
    nz = len(z_grid)
    na = len(ang_grid)

    vo = [[None] * na for _ in range(nz)]
    vi = [[None] * na for _ in range(nz)]
    for iz, z in enumerate(z_grid):
        for ia, a_deg in enumerate(ang_grid):
            ang = math.radians(a_deg)
            c, s = math.cos(ang), math.sin(ang)
            r0 = r0_fn(iz, ia, z, a_deg)
            r1 = r1_fn(iz, ia, z, a_deg)
            zz0 = z0_fn(iz, ia, z, a_deg) if z0_fn else z
            zz1 = z1_fn(iz, ia, z, a_deg) if z1_fn else z
            vo[iz][ia] = bm.verts.new((r1 * c, r1 * s, zz1))
            vi[iz][ia] = bm.verts.new((r0 * c, r0 * s, zz0))

    n_cz = nz - 1
    n_ca = na - 1
    active = [[True] * n_ca for _ in range(n_cz)]
    if active_fn is not None:
        for iz in range(n_cz):
            for ia in range(n_ca):
                active[iz][ia] = bool(active_fn(iz, ia))

    for iz in range(n_cz):
        for ia in range(n_ca):
            if not active[iz][ia]:
                continue
            f_o = bm.faces.new((vo[iz][ia], vo[iz][ia + 1], vo[iz + 1][ia + 1], vo[iz + 1][ia]))
            f_o[lay_cap] = 0
            f_i = bm.faces.new((vi[iz][ia + 1], vi[iz][ia], vi[iz + 1][ia], vi[iz + 1][ia + 1]))
            f_i[lay_cap] = 0

            # Tapas estancas en cualquier arista límite de la máscara activa
            if iz == 0 or not active[iz - 1][ia]:
                fc = bm.faces.new((vo[iz][ia], vi[iz][ia], vi[iz][ia + 1], vo[iz][ia + 1]))
                fc[lay_cap] = 1
            if iz == n_cz - 1 or not active[iz + 1][ia]:
                fc = bm.faces.new((vo[iz + 1][ia + 1], vi[iz + 1][ia + 1], vi[iz + 1][ia], vo[iz + 1][ia]))
                fc[lay_cap] = 1
            left_open = (not active[iz][(ia - 1) % n_ca]) if is_closed_ring else (ia == 0 or not active[iz][ia - 1])
            right_open = (not active[iz][(ia + 1) % n_ca]) if is_closed_ring else (ia == n_ca - 1 or not active[iz][ia + 1])
            if left_open:
                fc = bm.faces.new((vo[iz + 1][ia], vi[iz + 1][ia], vi[iz][ia], vo[iz][ia]))
                fc[lay_cap] = 1
            if right_open:
                fc = bm.faces.new((vo[iz][ia + 1], vi[iz][ia + 1], vi[iz + 1][ia + 1], vo[iz + 1][ia + 1]))
                fc[lay_cap] = 1

    loose = [v for v in bm.verts if not v.link_edges]
    for v in loose:
        bm.verts.remove(v)


def make_tps_cyl_shield(
    name: str,
    z0: float,
    z1: float,
    r_base=R_OUT + 0.008,
    thick=0.055,
    ang_start_deg=182.0,
    ang_end_deg=358.0,
    n_arc=48,
    mat_tps=None,
    mat_blanket=None,
    coll=None,
    parent=None,
    staggered_edges=False,
    cutout_rects=None,
    step_bevel: float = 0.0,
    uv_z_offset: float = 0.0,
):
    """Escudo térmico TPS modular cilíndrico en barlovento (-Y, ~180 deg) con rejilla estanca
    (sin grietas en staggered_edges), recortes opcionales, chaflán lateral y UV métrico continuo."""
    bm = bmesh.new()
    lay_cap = bm.faces.layers.int.new("is_cap")
    r0 = r_base + 0.015
    r1 = r0 + thick
    is_closed = (ang_end_deg - ang_start_deg) >= 359.9
    ang_mid = 0.5 * (ang_start_deg + ang_end_deg)
    cuts = _parse_cutout_rects(cutout_rects, ang_mid_deg=ang_mid)

    # Rejilla Z compartida (paso ~0.3118 m = 0.18*sqrt(3) en modo escalonado o con recortes)
    pitch_z = 0.18 * math.sqrt(3.0)
    n_z = max(2, int(round((z1 - z0) / pitch_z))) if (staggered_edges or cuts) else 1
    z_pts = {round(z0 + (z1 - z0) * (iz / n_z), 6) for iz in range(n_z + 1)}
    for _, _, cz0, cz1 in cuts:
        if z0 + 1e-5 < cz0 < z1 - 1e-5:
            z_pts.add(round(cz0, 6))
        if z0 + 1e-5 < cz1 < z1 - 1e-5:
            z_pts.add(round(cz1, 6))
    z_grid = sorted(z_pts)

    # Rejilla angular compartida (con bandas escalonadas en flancos +-X si staggered_edges=True y abierto)
    flank_deg = 0.70 if (staggered_edges and not is_closed) else 0.0
    a_min = ang_start_deg - flank_deg
    a_max = ang_end_deg + flank_deg
    a_pts = {round(ang_start_deg + (ang_end_deg - ang_start_deg) * (ia / n_arc), 6) for ia in range(n_arc + 1)}
    if staggered_edges and not is_closed:
        a_pts.add(round(a_min, 6))
        a_pts.add(round(a_max, 6))
    if step_bevel > 0.0 and not is_closed:
        bev_deg = math.degrees(step_bevel / max(1.0, r1))
        a_pts.add(round(ang_start_deg + bev_deg, 6))
        a_pts.add(round(ang_end_deg - bev_deg, 6))
    for ca0, ca1, _, _ in cuts:
        if a_min + 1e-4 < ca0 < a_max - 1e-4:
            a_pts.add(round(ca0, 6))
        if a_min + 1e-4 < ca1 < a_max - 1e-4:
            a_pts.add(round(ca1, 6))
    ang_grid = sorted(a_pts)

    def _in_cut(am, zm):
        return _in_cutout_rect(am, zm, cuts, ang_mid)

    def _tps_active(iz, ia):
        zm = 0.5 * (z_grid[iz] + z_grid[iz + 1])
        am = 0.5 * (ang_grid[ia] + ang_grid[ia + 1])
        if _in_cut(am, zm):
            return False
        if staggered_edges and not is_closed:
            if am < ang_start_deg or am > ang_end_deg:
                return (iz % 2) == 0
        return True

    def _r1_tps(iz, ia, z, a_deg):
        if step_bevel > 0.0 and not is_closed and (a_deg <= ang_start_deg + 1e-4 or a_deg >= ang_end_deg - 1e-4):
            return r0 + 0.012
        return r1

    _build_grid_shell_with_cutouts(
        bm, ang_grid, z_grid,
        r0_fn=lambda iz, ia, z, a: r0,
        r1_fn=_r1_tps,
        active_fn=_tps_active,
        is_closed_ring=is_closed,
    )
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    apply_cylindrical_uv(
        bm, tile_scale_u=1.0, tile_scale_v=1.0,
        radius_ref=r1, z_offset=uv_z_offset, center_at_windward=True,
    )
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        if f[lay_cap] == 1:
            _assign_face_box_uv(f, uv_layer, scale=1.0)
    bm.faces.layers.int.remove(lay_cap)
    ob_tps = link_mesh(name, bm, mat_tps, coll, parent, smooth=True, auto_uv=None)

    if mat_blanket is not None:
        bm_b = bmesh.new()
        lay_cap_b = bm_b.faces.layers.int.new("is_cap")
        rb0 = r_base
        rb1 = r_base + 0.014
        zb0 = z0 + 0.005
        zb1 = z1 - 0.005
        z_pts_b = {round(zb0, 6), round(zb1, 6)}
        for _, _, cz0, cz1 in cuts:
            if zb0 + 1e-5 < cz0 < zb1 - 1e-5:
                z_pts_b.add(round(cz0, 6))
            if zb0 + 1e-5 < cz1 < zb1 - 1e-5:
                z_pts_b.add(round(cz1, 6))
        z_grid_b = sorted(z_pts_b)

        a_pts_b = {round(ang_start_deg + (ang_end_deg - ang_start_deg) * (ia / n_arc), 6) for ia in range(n_arc + 1)}
        for ca0, ca1, _, _ in cuts:
            if ang_start_deg + 1e-4 < ca0 < ang_end_deg - 1e-4:
                a_pts_b.add(round(ca0, 6))
            if ang_start_deg + 1e-4 < ca1 < ang_end_deg - 1e-4:
                a_pts_b.add(round(ca1, 6))
        ang_grid_b = sorted(a_pts_b)

        _build_grid_shell_with_cutouts(
            bm_b, ang_grid_b, z_grid_b,
            r0_fn=lambda iz, ia, z, a: rb0,
            r1_fn=lambda iz, ia, z, a: rb1,
            active_fn=lambda iz, ia: not _in_cut(
                0.5 * (ang_grid_b[ia] + ang_grid_b[ia + 1]),
                0.5 * (z_grid_b[iz] + z_grid_b[iz + 1]),
            ),
            is_closed_ring=is_closed,
        )
        bmesh.ops.remove_doubles(bm_b, verts=bm_b.verts, dist=1e-4)
        bmesh.ops.recalc_face_normals(bm_b, faces=bm_b.faces)
        apply_cylindrical_uv(
            bm_b, tile_scale_u=1.0, tile_scale_v=1.0,
            radius_ref=rb1, z_offset=uv_z_offset, center_at_windward=True,
        )
        uv_b = bm_b.loops.layers.uv.verify()
        for f in bm_b.faces:
            if f[lay_cap_b] == 1:
                _assign_face_box_uv(f, uv_b, scale=1.0)
        bm_b.faces.layers.int.remove(lay_cap_b)
        link_mesh(f"{name}_Blanket", bm_b, mat_blanket, coll, ob_tps, smooth=True, auto_uv=None)
    return ob_tps


def make_tps_cone_shield(
    name: str,
    z0: float = 0.0,
    z1: float = NC_H,
    r_offset: float = 0.015,
    thick: float = 0.055,
    ang_start_deg: float = 182.0,
    ang_end_deg: float = 358.0,
    n_z: int = 36,
    n_arc: int = 56,
    mat_tps=None,
    mat_blanket=None,
    coll=None,
    parent=None,
    staggered_edges: bool = True,
    step_bevel: float = 0.020,
    cutout_rects=None,
    wrap_tip: bool = True,
    wrap_start_z: float = 8.2,
    wrap_full_z: float = 11.4,
    uv_z_offset: float = Z_NC0,
    radius_fn=None,
    r_func=None,
):
    """Escudo térmico TPS cónico/ojival para el Nosecone V3 con offset normal real,
    capucha envolvente de 360 grados hacia la punta, recortes limpios para Catch Fittings,
    UV métrico por longitud de arco meridiana (con proyección azimutal en la punta)
    y manta ablativa blanca subyacente."""
    r_fn = radius_fn or r_func or nosecone_radius

    def _slope_angle(z_val: float) -> float:
        if r_fn is nosecone_radius:
            return nosecone_slope_angle(z_val)
        dz = 1e-3
        za = max(z0, z_val - dz)
        zb = min(z1, z_val + dz)
        ra = r_fn(za)
        rb = r_fn(zb)
        return math.atan2(max(0.0, ra - rb), max(1e-6, zb - za))

    ang_mid = 0.5 * (ang_start_deg + ang_end_deg)
    cuts = _parse_cutout_rects(cutout_rects, ang_mid_deg=ang_mid)

    z_pts = {round(z0 + (z1 - z0) * (iz / max(4, n_z)), 6) for iz in range(max(4, n_z) + 1)}
    # Refinar el casquete esférico superior (z >= NC_H - 0.52) para una punta C1 suavemente redondeada
    z_cap_start = max(z0, min(z1, NC_H - 0.52))
    if z1 > z_cap_start + 0.05:
        for ic in range(0, 9):
            ang_c = (math.pi * 0.5) * (ic / 9.0)
            z_cap = round(z_cap_start + (z1 - z_cap_start) * math.sin(ang_c), 6)
            if all(abs(z_cap - z_ex) > 1e-3 for z_ex in z_pts):
                z_pts.add(z_cap)
    for _, _, cz0, cz1 in cuts:
        if z0 + 1e-5 < cz0 < z1 - 1e-5:
            z_pts.add(round(cz0, 6))
        if z0 + 1e-5 < cz1 < z1 - 1e-5:
            z_pts.add(round(cz1, 6))
    z_grid = sorted(z_pts)

    # Longitud acumulada de meridiano s(z) para UV 1:1 sin compresión en la punta
    s_grid = [0.0]
    for iz in range(1, len(z_grid)):
        dz = z_grid[iz] - z_grid[iz - 1]
        dr = r_fn(z_grid[iz]) - r_fn(z_grid[iz - 1])
        s_grid.append(s_grid[-1] + math.hypot(dz, dr))
    s_total = s_grid[-1]

    def _span_at_z(z_val: float):
        base_half = 0.5 * (ang_end_deg - ang_start_deg)
        if not wrap_tip or z_val <= wrap_start_z:
            return ang_mid - base_half, ang_mid + base_half
        if z_val >= wrap_full_z:
            return ang_mid - 180.0, ang_mid + 180.0
        u = (z_val - wrap_start_z) / max(1e-5, wrap_full_z - wrap_start_z)
        smooth_t = u * u * (3.0 - 2.0 * u)
        half = base_half + (180.0 - base_half) * smooth_t
        return ang_mid - half, ang_mid + half

    def _in_cut(am, zm):
        return _in_cutout_rect(am, zm, cuts, ang_mid)

    def _build_cone_shell(bm_target: bmesh.types.BMesh, off_in: float, off_out: float, is_tps: bool):
        lay_cap = bm_target.faces.layers.int.new("is_cap")
        lay_s = bm_target.verts.layers.float.new("s_arc")
        n_a = max(16, int(n_arc))
        vo_rows, vi_rows = [], []
        active_rows = []
        closed_rows = []

        for iz, z_val in enumerate(z_grid):
            r_b = r_fn(z_val)
            alpha = _slope_angle(z_val)
            nr, nz_vec = math.cos(alpha), math.sin(alpha)
            a0_d, a1_d = _span_at_z(z_val)
            if is_tps and staggered_edges and (a1_d - a0_d) < 359.0:
                stag = 0.45 if (iz % 2 == 0) else -0.45
                a0_d = max(ang_mid - 180.0, a0_d + stag)
                a1_d = min(ang_mid + 180.0, a1_d - stag)

            is_closed = (a1_d - a0_d) >= 359.9
            closed_rows.append(is_closed)

            if r_b < 1e-4 and is_closed:
                vo_pole = bm_target.verts.new((0.0, 0.0, z_val + off_out))
                vi_pole = bm_target.verts.new((0.0, 0.0, z_val + off_in))
                vo_pole[lay_s] = s_grid[iz]
                vi_pole[lay_s] = s_grid[iz]
                vo_rows.append([vo_pole] * (n_a + 1))
                vi_rows.append([vi_pole] * (n_a + 1))
                continue

            ro_row, ri_row = [], []
            for ia in range(n_a + 1):
                a_deg = a0_d + (a1_d - a0_d) * (ia / n_a)
                ang = math.radians(a_deg)
                c, s = math.cos(ang), math.sin(ang)

                # Chaflán suave en el flanco cuando no está cerrado 360°
                eff_off_out = off_out
                if is_tps and step_bevel > 0.0 and not is_closed and (ia == 0 or ia == n_a):
                    eff_off_out = off_in + 0.012

                ri = max(0.0, r_b + off_in * nr)
                zi = z_val + off_in * nz_vec
                ro = max(0.0, r_b + eff_off_out * nr)
                zo = z_val + eff_off_out * nz_vec

                v_o = bm_target.verts.new((ro * c, ro * s, zo))
                v_i = bm_target.verts.new((ri * c, ri * s, zi))
                v_o[lay_s] = s_grid[iz]
                v_i[lay_s] = s_grid[iz]
                ro_row.append(v_o)
                ri_row.append(v_i)
            vo_rows.append(ro_row)
            vi_rows.append(ri_row)

        n_cz = len(z_grid) - 1
        for iz in range(n_cz):
            zm = 0.5 * (z_grid[iz] + z_grid[iz + 1])
            a0_m, a1_m = _span_at_z(zm)
            row_act = []
            for ia in range(n_a):
                am = a0_m + (a1_m - a0_m) * ((ia + 0.5) / n_a)
                row_act.append(not _in_cut(am, zm))
            active_rows.append(row_act)

        for iz in range(n_cz):
            both_closed = closed_rows[iz] and closed_rows[iz + 1]
            is_apex_top = (vo_rows[iz + 1][0] is vo_rows[iz + 1][1])
            for ia in range(n_a):
                if not active_rows[iz][ia]:
                    continue
                v_o0, v_o1 = vo_rows[iz][ia], vo_rows[iz][ia + 1]
                v_o2, v_o3 = vo_rows[iz + 1][ia + 1], vo_rows[iz + 1][ia]
                v_i0, v_i1 = vi_rows[iz][ia], vi_rows[iz][ia + 1]
                v_i2, v_i3 = vi_rows[iz + 1][ia + 1], vi_rows[iz + 1][ia]

                if is_apex_top:
                    f_o = bm_target.faces.new((v_o0, v_o1, v_o2))
                    f_o[lay_cap] = 0
                    f_i = bm_target.faces.new((v_i1, v_i0, v_i2))
                    f_i[lay_cap] = 0
                else:
                    f_o = bm_target.faces.new((v_o0, v_o1, v_o2, v_o3))
                    f_o[lay_cap] = 0
                    f_i = bm_target.faces.new((v_i1, v_i0, v_i3, v_i2))
                    f_i[lay_cap] = 0

                if iz == 0 or not active_rows[iz - 1][ia]:
                    fc = bm_target.faces.new((v_o0, v_i0, v_i1, v_o1))
                    fc[lay_cap] = 1
                if not is_apex_top and (iz == n_cz - 1 or not active_rows[iz + 1][ia]):
                    if (v_o3.co - v_o2.co).length > 1e-4:
                        fc = bm_target.faces.new((v_o2, v_i2, v_i3, v_o3))
                        fc[lay_cap] = 1
                left_open = (not active_rows[iz][(ia - 1) % n_a]) if both_closed else (ia == 0 or not active_rows[iz][ia - 1])
                right_open = (not active_rows[iz][(ia + 1) % n_a]) if both_closed else (ia == n_a - 1 or not active_rows[iz][ia + 1])
                if left_open:
                    fc = bm_target.faces.new((v_o3, v_i3, v_i0, v_o0))
                    fc[lay_cap] = 1
                if right_open:
                    fc = bm_target.faces.new((v_o1, v_i1, v_i2, v_o2))
                    fc[lay_cap] = 1

        bmesh.ops.remove_doubles(bm_target, verts=bm_target.verts, dist=1e-4)
        bad_faces = [f for f in bm_target.faces if f.calc_area() < 1e-9]
        if bad_faces:
            bmesh.ops.delete(bm_target, geom=bad_faces, context='FACES')
        loose = [v for v in bm_target.verts if not v.link_edges]
        for v in loose:
            bm_target.verts.remove(v)
        bmesh.ops.recalc_face_normals(bm_target, faces=bm_target.faces)

        # UV métrico por meridiano + proyección azimutal en casquete de punta (0% pinzamiento polar)
        uv_l = bm_target.loops.layers.uv.verify()
        for f in bm_target.faces:
            if f[lay_cap] == 1:
                _assign_face_box_uv(f, uv_l, scale=1.0)
                continue
            r_avg = sum(math.hypot(v.co.x, v.co.y) for v in f.verts) / max(1, len(f.verts))
            if r_avg <= 0.45:
                for lp in f.loops:
                    co = lp.vert.co
                    r_xy = math.hypot(co.x, co.y)
                    s_here = lp.vert[lay_s]
                    s_apex = max(0.0, s_total - s_here)
                    if r_xy > 1e-5:
                        xh, yh = co.x / r_xy, co.y / r_xy
                    else:
                        xh, yh = 0.0, 0.0
                    lp[uv_l].uv = (s_apex * xh, (uv_z_offset + s_total) + s_apex * yh)
            else:
                d_angs = []
                for lp in f.loops:
                    co = lp.vert.co
                    d_ang = (math.atan2(co.y, co.x) + math.pi * 0.5 + math.pi) % (2.0 * math.pi) - math.pi
                    d_angs.append(d_ang)
                if max(d_angs) - min(d_angs) > math.pi:
                    d_angs = [a + 2.0 * math.pi if a < 0.0 else a for a in d_angs]
                for lp, d_ang in zip(f.loops, d_angs):
                    co = lp.vert.co
                    r_xy = math.hypot(co.x, co.y)
                    s_here = lp.vert[lay_s]
                    lp[uv_l].uv = (d_ang * max(0.28, r_xy), uv_z_offset + s_here)
            if _face_uv_area(f, uv_l) < 1e-10:
                _assign_face_box_uv(f, uv_l, scale=1.0)
        bm_target.faces.layers.int.remove(lay_cap)
        bm_target.verts.layers.float.remove(lay_s)

    bm_tps = bmesh.new()
    _build_cone_shell(bm_tps, r_offset, r_offset + thick, is_tps=True)
    ob_tps = link_mesh(name, bm_tps, mat_tps, coll, parent, smooth=True, auto_uv=None)

    if mat_blanket is not None:
        bm_blk = bmesh.new()
        _build_cone_shell(bm_blk, 0.002, max(0.006, r_offset - 0.001), is_tps=False)
        link_mesh(f"{name}_Blanket", bm_blk, mat_blanket, coll, ob_tps, smooth=True, auto_uv=None)
    return ob_tps


def make_bell_corrugated(
    name: str,
    z_top: float = 0.0,
    z_bot: float = -2.85,
    r_top: float = 0.24,
    r_exit: float = 1.15,
    wall_t: float = 0.032,
    n_axial: int = 28,
    n_corrugations: int = 84,
    segs_per_corr: int = 4,
    corrugation_depth: float = 0.009,
    stiffener_fracs: tuple = (0.35, 0.58, 0.78, 0.94),
    stiffener_radial: float = 0.035,
    stiffener_height: float = 0.055,
    profile_rz=None,
    mat_outer=None,
    mat_inner=None,
    mat_stiffener=None,
    coll=None,
    parent=None,
):
    """Campana corrugada regenerativa de Raptor 3 Vacuum (Ø 2.30 m por defecto)
    con contorno parabólico Rao, canales longitudinales, aros rigidizadores achaflanados
    y UVs 100% completos."""
    bm = bmesh.new()
    n_seg = max(24, int(n_corrugations) * max(2, int(segs_per_corr)))

    # Mapeo de slots de material deduplicados
    mat_list = []
    def _slot_idx(m):
        if m is None:
            return 0
        for idx, ex in enumerate(mat_list):
            if ex is m:
                return idx
        mat_list.append(m)
        return len(mat_list) - 1

    slot_outer = _slot_idx(mat_outer)
    slot_inner = _slot_idx(mat_inner if mat_inner is not None else mat_outer)
    slot_stiff = _slot_idx(mat_stiffener if mat_stiffener is not None else mat_outer) if stiffener_fracs else slot_outer

    def _sample_profile(t: float):
        t = max(0.0, min(1.0, t))
        if profile_rz:
            pts = list(profile_rz)
            ft = t * (len(pts) - 1)
            i0 = min(len(pts) - 2, int(ft))
            frac = ft - i0
            z_a, r_a = pts[i0]
            z_b, r_b = pts[i0 + 1]
            return z_a + (z_b - z_a) * frac, r_a + (r_b - r_a) * frac
        z_v = z_top + (z_bot - z_top) * t
        r_v = r_top + (r_exit - r_top) * (1.0 - (1.0 - t) ** 1.65)
        return z_v, r_v

    def _corr_env(t: float) -> float:
        if t < 0.05 or t > 0.999:
            return 0.0
        if t < 0.14:
            u = (t - 0.05) / 0.09
            return u * u * (3.0 - 2.0 * u)
        if t > 0.95:
            u = (1.0 - t) / 0.05
            return u * u * (3.0 - 2.0 * u)
        return 1.0

    ts = [i / max(4, n_axial) for i in range(max(4, n_axial) + 1)]
    zr_pts = [_sample_profile(t) for t in ts]
    s_vals = [0.0]
    for i in range(1, len(zr_pts)):
        s_vals.append(s_vals[-1] + math.hypot(zr_pts[i][0] - zr_pts[i - 1][0], zr_pts[i][1] - zr_pts[i - 1][1]))

    rings_o, rings_i = [], []
    for it, (t, (zv, rv)) in enumerate(zip(ts, zr_pts)):
        env = _corr_env(t)
        ro_row, ri_row = [], []
        ri_base = max(0.05, rv - wall_t)
        for ia in range(n_seg):
            ang = 2.0 * math.pi * ia / n_seg
            c, s = math.cos(ang), math.sin(ang)
            dr_corr = corrugation_depth * env * 0.5 * (1.0 - math.cos(n_corrugations * ang))
            ro = rv + dr_corr
            ro_row.append(bm.verts.new((ro * c, ro * s, zv)))
            ri_row.append(bm.verts.new((ri_base * c, ri_base * s, zv)))
        rings_o.append(ro_row)
        rings_i.append(ri_row)

    uv_l = bm.loops.layers.uv.verify()
    for it in range(len(ts) - 1):
        r_m = 0.5 * (zr_pts[it][1] + zr_pts[it + 1][1])
        sa, sb = s_vals[it], s_vals[it + 1]
        for ia in range(n_seg):
            jn = (ia + 1) % n_seg
            a0 = 2.0 * math.pi * ia / n_seg
            a1 = 2.0 * math.pi * (ia + 1) / n_seg

            fo = bm.faces.new((rings_o[it][ia], rings_o[it + 1][ia], rings_o[it + 1][jn], rings_o[it][jn]))
            fo.material_index = slot_outer
            fo.loops[0][uv_l].uv = (a0 * r_m, sa)
            fo.loops[1][uv_l].uv = (a0 * r_m, sb)
            fo.loops[2][uv_l].uv = (a1 * r_m, sb)
            fo.loops[3][uv_l].uv = (a1 * r_m, sa)

            fi = bm.faces.new((rings_i[it][jn], rings_i[it + 1][jn], rings_i[it + 1][ia], rings_i[it][ia]))
            fi.material_index = slot_inner
            fi.loops[0][uv_l].uv = (a1 * r_m, sa)
            fi.loops[1][uv_l].uv = (a1 * r_m, sb)
            fi.loops[2][uv_l].uv = (a0 * r_m, sb)
            fi.loops[3][uv_l].uv = (a0 * r_m, sa)

    # Tapas superior e inferior de la pared de la campana
    for ia in range(n_seg):
        jn = (ia + 1) % n_seg
        ft = bm.faces.new((rings_o[0][ia], rings_o[0][jn], rings_i[0][jn], rings_i[0][ia]))
        ft.material_index = slot_outer
        _assign_face_box_uv(ft, uv_l, scale=1.0)
        fb = bm.faces.new((rings_o[-1][jn], rings_o[-1][ia], rings_i[-1][ia], rings_i[-1][jn]))
        fb.material_index = slot_outer
        _assign_face_box_uv(fb, uv_l, scale=1.0)

    # Aros rigidizadores externos achaflanados
    n_stiff_seg = max(64, min(144, n_seg // 2))
    hh = stiffener_height * 0.5
    bev = stiffener_height * 0.28
    for frac in (stiffener_fracs or ()):
        zc, rc = _sample_profile(float(frac))
        r_si = max(0.06, rc - 0.004)
        r_so = rc + corrugation_depth + stiffener_radial
        r_sb = r_so - bev * 0.7
        prof = [
            (r_si, zc - hh),
            (r_sb, zc - hh),
            (r_so, zc - hh + bev),
            (r_so, zc + hh - bev),
            (r_sb, zc + hh),
            (r_si, zc + hh),
        ]
        s_rings = []
        for rp, zp in prof:
            row = []
            for ia in range(n_stiff_seg):
                ang = 2.0 * math.pi * ia / n_stiff_seg
                row.append(bm.verts.new((rp * math.cos(ang), rp * math.sin(ang), zp)))
            s_rings.append(row)
        for ip in range(len(prof)):
            ipn = (ip + 1) % len(prof)
            for ia in range(n_stiff_seg):
                jn = (ia + 1) % n_stiff_seg
                fs = bm.faces.new((s_rings[ip][ia], s_rings[ip][jn], s_rings[ipn][jn], s_rings[ipn][ia]))
                fs.material_index = slot_stiff
                _assign_face_box_uv(fs, uv_l, scale=1.0)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return link_mesh(name, bm, mat_list if mat_list else None, coll, parent, smooth=True, sharp_angle_deg=36.0, auto_uv=None)


def make_vacuum_jacket_pipe(
    name: str,
    points,
    radius: float = 0.15,
    jacket_radius: float = None,
    segs: int = 24,
    elbow_radius: float = 0.45,
    elbow_segs: int = 8,
    bellows_fracs: tuple = (0.20, 0.80),
    bellows_len: float = 0.36,
    bellows_waves: int = 6,
    bellows_amp: float = 0.022,
    flange_fracs: tuple = (0.0, 1.0),
    flange_radius: float = None,
    flange_thick: float = 0.055,
    flange_bolts: int = 12,
    mat_jacket=None,
    mat_bellows=None,
    mat_flange=None,
    coll=None,
    parent=None,
):
    """Tubería criogénica con camisa de vacío (downcomers CH4 y líneas de Header Tanks)
    usando marco paralelo de Bishop, codos redondeados, fuelles criogénicos y bridas apernadas."""
    pts_in = [Vector(p) for p in points]
    if len(pts_in) < 2:
        return None

    r_j = radius if jacket_radius is None else float(jacket_radius)
    r_fl = (1.28 * r_j) if flange_radius is None else float(flange_radius)

    # 1. Suavizar esquinas interiores de la polilínea con codos circulares
    filleted = [pts_in[0]]
    for idx in range(1, len(pts_in) - 1):
        p_prev, p_curr, p_next = pts_in[idx - 1], pts_in[idx], pts_in[idx + 1]
        v_in = p_curr - p_prev
        v_out = p_next - p_curr
        l_in, l_out = v_in.length, v_out.length
        if l_in < 1e-5 or l_out < 1e-5:
            continue
        t_in = v_in / l_in
        t_out = v_out / l_out
        dot_t = max(-0.9999, min(0.9999, t_in.dot(t_out)))
        if dot_t > 0.9995:
            filleted.append(p_curr)
            continue
        ang = math.acos(dot_t)
        tan_half = math.tan(ang * 0.5)
        max_trim = 0.42 * min(l_in, l_out)
        r_eff = min(elbow_radius, max_trim / max(1e-5, tan_half))
        trim = r_eff * tan_half
        p_start = p_curr - t_in * trim
        p_end = p_curr + t_out * trim
        n_arc = max(2, int(elbow_segs))
        # Bisectriz y centro del arco circular
        bis = (t_out - t_in)
        if bis.length < 1e-6:
            filleted.append(p_curr)
            continue
        bis.normalize()
        dist_center = r_eff / max(1e-5, math.cos(ang * 0.5))
        center = p_curr + bis * dist_center
        v_a = p_start - center
        v_b = p_end - center
        q_rot = v_a.rotation_difference(v_b)
        axis_q, angle_q = q_rot.to_axis_angle()
        for k in range(n_arc + 1):
            frac = k / n_arc
            rot_m = Matrix.Rotation(angle_q * frac, 3, axis_q)
            filleted.append(center + rot_m @ v_a)
    filleted.append(pts_in[-1])

    # Deduplicar vértices muy próximos y calcular longitud acumulada
    clean_pts = [filleted[0]]
    for p in filleted[1:]:
        if (p - clean_pts[-1]).length > 1e-4:
            clean_pts.append(p)
    if len(clean_pts) < 2:
        return None

    cum_s = [0.0]
    for i in range(1, len(clean_pts)):
        cum_s.append(cum_s[-1] + (clean_pts[i] - clean_pts[i - 1]).length)
    s_total = cum_s[-1]

    def _sample_pos_s(s_val: float) -> Vector:
        s_val = max(0.0, min(s_total, s_val))
        for i in range(len(cum_s) - 1):
            if cum_s[i] <= s_val <= cum_s[i + 1]:
                ds = max(1e-9, cum_s[i + 1] - cum_s[i])
                return clean_pts[i].lerp(clean_pts[i + 1], (s_val - cum_s[i]) / ds)
        return clean_pts[-1].copy()

    # Definir zonas de fuelles criogénicos
    bellows_zones = []
    if bellows_fracs and s_total > bellows_len * 1.1:
        for bf in bellows_fracs:
            sc_b = max(bellows_len * 0.55, min(s_total - bellows_len * 0.55, float(bf) * s_total))
            bellows_zones.append((sc_b - bellows_len * 0.5, sc_b + bellows_len * 0.5))

    s_stations = set(round(s, 6) for s in cum_s)
    n_bsteps = max(8, 4 * int(bellows_waves))
    for sb0, sb1 in bellows_zones:
        for k in range(n_bsteps + 1):
            s_stations.add(round(sb0 + (sb1 - sb0) * (k / n_bsteps), 6))
    s_sorted = sorted(s_stations)

    pos_list = [_sample_pos_s(s) for s in s_sorted]

    # 2. Marco paralelo de Bishop (T, N, B)
    tangents = []
    for i in range(len(pos_list)):
        if i == 0:
            t_vec = (pos_list[1] - pos_list[0]).normalized()
        elif i == len(pos_list) - 1:
            t_vec = (pos_list[-1] - pos_list[-2]).normalized()
        else:
            t_vec = (pos_list[i + 1] - pos_list[i - 1])
            t_vec = t_vec.normalized() if t_vec.length > 1e-7 else tangents[-1]
        tangents.append(t_vec)

    t0 = tangents[0]
    ref = Vector((1.0, 0.0, 0.0)) if abs(t0.x) < 0.85 else Vector((0.0, 1.0, 0.0))
    n_curr = (ref - t0 * ref.dot(t0)).normalized()
    frames = []
    for i, t_vec in enumerate(tangents):
        if i > 0:
            q = tangents[i - 1].rotation_difference(t_vec)
            n_curr = (q @ n_curr).normalized()
        b_curr = t_vec.cross(n_curr).normalized()
        frames.append((pos_list[i], t_vec, n_curr, b_curr))

    # Mapeo de slots de material
    mat_list = []
    def _slot(m):
        if m is None:
            return 0
        for idx, ex in enumerate(mat_list):
            if ex is m:
                return idx
        mat_list.append(m)
        return len(mat_list) - 1

    slot_j = _slot(mat_jacket)
    slot_b = _slot(mat_bellows if mat_bellows is not None else mat_jacket)
    slot_f = _slot(mat_flange if mat_flange is not None else mat_jacket)

    def _bellows_info(s_val: float):
        for sb0, sb1 in bellows_zones:
            if sb0 <= s_val <= sb1:
                u = (s_val - sb0) / max(1e-6, sb1 - sb0)
                amp = bellows_amp * 0.5 * (1.0 - math.cos(2.0 * math.pi * bellows_waves * u))
                return True, r_j + amp
        return False, r_j

    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.verify()
    rings = []
    in_bellows_station = []
    for s_val, (p_c, t_v, n_v, b_v) in zip(s_sorted, frames):
        is_b, r_here = _bellows_info(s_val)
        in_bellows_station.append(is_b)
        row = []
        for ia in range(segs):
            ang = 2.0 * math.pi * ia / segs
            offset = (n_v * math.cos(ang) + b_v * math.sin(ang)) * r_here
            row.append(bm.verts.new(p_c + offset))
        rings.append(row)

    for i in range(len(rings) - 1):
        sa, sb = s_sorted[i], s_sorted[i + 1]
        sm = 0.5 * (sa + sb)
        is_b, _ = _bellows_info(sm)
        sl_idx = slot_b if is_b else slot_j
        for ia in range(segs):
            jn = (ia + 1) % segs
            a0 = 2.0 * math.pi * ia / segs
            a1 = 2.0 * math.pi * (ia + 1) / segs
            f = bm.faces.new((rings[i][ia], rings[i][jn], rings[i + 1][jn], rings[i + 1][ia]))
            f.material_index = sl_idx
            f.loops[0][uv_l].uv = (a0 * r_j, sa)
            f.loops[1][uv_l].uv = (a1 * r_j, sa)
            f.loops[2][uv_l].uv = (a1 * r_j, sb)
            f.loops[3][uv_l].uv = (a0 * r_j, sb)

    # Tapas extremas cerradas
    f_start = bm.faces.new(rings[0][::-1])
    f_start.material_index = slot_f
    _assign_face_box_uv(f_start, uv_l, scale=1.0)
    f_end = bm.faces.new(rings[-1])
    f_end.material_index = slot_f
    _assign_face_box_uv(f_end, uv_l, scale=1.0)

    # Bridas apernadas en flange_fracs
    def _sample_frame(s_val: float):
        s_val = max(0.0, min(s_total, s_val))
        for i in range(len(s_sorted) - 1):
            if s_sorted[i] <= s_val <= s_sorted[i + 1]:
                ds = max(1e-9, s_sorted[i + 1] - s_sorted[i])
                t = (s_val - s_sorted[i]) / ds
                p = frames[i][0].lerp(frames[i + 1][0], t)
                tv = frames[i][1].lerp(frames[i + 1][1], t).normalized()
                nv = frames[i][2].lerp(frames[i + 1][2], t).normalized()
                bv = tv.cross(nv).normalized()
                return p, tv, nv, bv
        return frames[-1]

    for ff in (flange_fracs or ()):
        s_fl = max(flange_thick * 0.5, min(s_total - flange_thick * 0.5, float(ff) * s_total))
        pf, tf, nf, bf = _sample_frame(s_fl)
        rot_m = Matrix((nf, bf, tf)).transposed().to_4x4()
        xform = Matrix.Translation(pf) @ rot_m
        ret = bmesh.ops.create_cone(
            bm, cap_ends=True, cap_tris=False, segments=max(16, segs),
            radius1=r_fl, radius2=r_fl, depth=flange_thick, matrix=xform,
        )
        for v in ret["verts"]:
            for f in v.link_faces:
                f.material_index = slot_f
                _assign_face_box_uv(f, uv_l, scale=1.0)

        if flange_bolts > 0:
            r_bolt_ring = r_j + 0.55 * (r_fl - r_j)
            r_bolt = min(0.016, 0.22 * (r_fl - r_j))
            for ib in range(flange_bolts):
                ba = 2.0 * math.pi * ib / flange_bolts
                b_local = Vector((r_bolt_ring * math.cos(ba), r_bolt_ring * math.sin(ba), 0.0))
                b_ret = bmesh.ops.create_cone(
                    bm, cap_ends=True, cap_tris=False, segments=6,
                    radius1=r_bolt, radius2=r_bolt, depth=flange_thick * 1.35,
                    matrix=Matrix.Translation(xform @ b_local) @ rot_m,
                )
                for v in b_ret["verts"]:
                    for f in v.link_faces:
                        f.material_index = slot_f
                        _assign_face_box_uv(f, uv_l, scale=1.0)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return link_mesh(name, bm, mat_list if mat_list else None, coll, parent, smooth=True, sharp_angle_deg=34.0, auto_uv=None)


def make_box(name: str, center, dims, rot_euler=(0, 0, 0), mat=None, coll=None, parent=None):
    bm = bmesh.new()
    M = (Matrix.Translation(center)
         @ Matrix.Rotation(rot_euler[2], 4, 'Z')
         @ Matrix.Rotation(rot_euler[1], 4, 'Y')
         @ Matrix.Rotation(rot_euler[0], 4, 'X')
         @ Matrix.Diagonal((dims[0], dims[1], dims[2], 1.0)))
    bmesh.ops.create_cube(bm, size=1.0, matrix=M)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return link_mesh(name, bm, mat, coll, parent, smooth=False, auto_uv='BOX', uv_scale=1.0)


def make_tube(name: str, p0, p1, radius, segs=24, mat=None, coll=None, parent=None, cap=True, radius2=None):
    """Crea un cilindro/cono recto entre dos puntos 3D p0 y p1 con UVs automáticas."""
    v0, v1 = Vector(p0), Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-5:
        return None
    r2 = radius if radius2 is None else radius2
    mid = (v0 + v1) * 0.5
    q = Vector((0, 0, 1)).rotation_difference(dv.normalized())
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm, cap_ends=cap, cap_tris=False, segments=segs,
        radius1=radius, radius2=r2, depth=length,
        matrix=Matrix.Translation(mid) @ q.to_matrix().to_4x4()
    )
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return link_mesh(name, bm, mat, coll, parent, smooth=True, auto_uv='BOX', uv_scale=1.0)


def make_raceway_segment(name: str, z0: float, z1: float, ang_deg=90.0, width=0.38, depth=0.14,
                         mat=None, coll=None, parent=None):
    """Tramo de carenado longitudinal trapezoidal aerodinámico (raceway) con bridas y UVs."""
    ang = math.radians(ang_deg)
    rot_m = Matrix.Rotation(ang, 4, 'Z')
    bm = bmesh.new()
    hw_base = width * 0.52
    hw_top = width * 0.36
    prof = [
        (R_OUT - 0.02, -hw_base),
        (R_OUT + depth, -hw_top),
        (R_OUT + depth,  hw_top),
        (R_OUT - 0.02,  hw_base),
    ]
    v_bot = [bm.verts.new(rot_m @ Vector((x, y, z0))) for x, y in prof]
    v_top = [bm.verts.new(rot_m @ Vector((x, y, z1))) for x, y in prof]
    for j in range(4):
        jn = (j + 1) % 4
        bm.faces.new((v_bot[j], v_bot[jn], v_top[jn], v_top[j]))
    bm.faces.new(v_bot[::-1])
    bm.faces.new(v_top)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return link_mesh(name, bm, mat, coll, parent, smooth=False, auto_uv='BOX', uv_scale=1.0)
