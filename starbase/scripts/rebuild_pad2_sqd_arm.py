# -*- coding: utf-8 -*-
"""
rebuild_pad2_sqd_arm.py
Reconstrucción arquitectónica, mecánica y rigging completo del Brazo de Desconexión
Rápida de Starship (Pad2_SQD_Arm) fiel a ref_03_sqd_photo.png, ref_04_sqd_cad_hinge.png
y ref_02_full_tower_olm.png, con acoplamiento milimétrico a Starship V3 en la OLM
(Z_puerto_SQD = 89.20 m, eje vehículo (31.50, 0.00), R_fuselaje = 4.50 m -> R_latch = 4.520 m)
y pivote real en la arista exterior de la columna TRASERA-DERECHA (-7.48, -7.48, 90.40).

Compatible con Blender 5.1.2 (bmesh, normals recalc, jerarquía glTF limpia).
- PROHIBIDO RENDERIZAR.
- NO toca Chopsticks ni la nueva OLM.
- Soporta construcción standalone (pad2_sqd_arm.blend) y propagación a Pad 2 + Pad 1
  en pad2_complex_assembly.blend, con verificación BVHTree completa en 0°/-30°/-60°/-85°.
"""

import math
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler
from mathutils.bvhtree import BVHTree


# =============================================================================
# CONSTANTES GEOMÉTRICAS EXACTAS (PAD2_FRAME, en metros)
# =============================================================================
# Columna trasera-derecha Tower_Columns_4x: X in [-7.240, -5.560], Y in [-7.240, -5.560]
# Eje vertical exterior del pasador de bisagra (pines naranjas ref_04_sqd_cad_hinge.png):
HINGE_WORLD = Vector((-7.48, -7.48, 90.40))

# Vehículo Starship V3 sobre la OLM:
VEH_CENTER = Vector((31.50, 0.00))
R_SHIP = 4.500
R_DOCK = 4.520  # +2.0 cm de holgura garantizada (NUNCA penetra el cilindro Ø9.00 m)

# Cotas verticales (Z en PAD2_FRAME):
Z_WALK = 90.40        # Nivel superior de la pasarela principal
Z_TOP_CHORD = 90.05   # Eje del cordón superior del truss principal
Z_BOT_REAR = 82.85    # Eje bisagra inferior y origen cordón diagonal (strictly > 82.15 m balcón torre!)
Z_BOT_ELBOW = 87.20   # Eje cordón inferior en el codo y bajo el tramo en L
Z_HEAD_DECK = 89.55   # Nivel pasarela plataforma octogonal ensanchada del cabezal
Z_DOCK = 89.20        # Cota exacta de AX_SQD_Cryo_Port_1/2 de Starship V3

# Tramo principal paralelo a la cara -Y de la torre:
Y_INNER = -8.60       # +1.36 m fuera de la torre (-7.24) y +0.286 m fuera de Carriage_Collar_Lower (-8.314)
Y_OUTER = -11.60      # Ancho principal = 3.00 m
Y_MAIN = 0.5 * (Y_INNER + Y_OUTER)  # -10.10
HW_MAIN = 0.5 * (Y_INNER - Y_OUTER) # 1.50

# Tramo final en L (dogleg) apuntando 100% radialmente a (31.50, 0.00):
DOG_DEG = 62.0
ALPHA = math.radians(DOG_DEG)
U_DOG = Vector((math.cos(ALPHA), math.sin(ALPHA)))   # (0.46947, 0.88295) hacia el fuselaje
N_DOG = Vector((-math.sin(ALPHA), math.cos(ALPHA)))  # (-0.88295, 0.46947) lateral +w (izq/interior)

P_DOCK_2D = VEH_CENTER - U_DOG * R_DOCK              # (29.378, -3.991)
L_DOG = (P_DOCK_2D.y - Y_MAIN) / U_DOG.y             # 6.919 m
P_ELBOW_2D = P_DOCK_2D - U_DOG * L_DOG               # (26.130, -10.100)
MITER_OFF = HW_MAIN * math.tan(0.5 * ALPHA)          # 0.9013 m

# Coordenadas locales relativas a HINGE_WORLD:
def W(x, y, z):
    """Convierte coordenadas de PAD2_FRAME (mundo) a espacio local de Pad2_SQD_Arm."""
    return Vector((x - HINGE_WORLD.x, y - HINGE_WORLD.y, z - HINGE_WORLD.z))


def D(s, w, z):
    """Coordenadas locales de Pad2_SQD_Arm desde (s, w, z) del tramo dogleg."""
    p2 = P_ELBOW_2D + U_DOG * s + N_DOG * w
    return W(p2.x, p2.y, z)


def D2(s, w):
    """Coordenada 2D en PAD2_FRAME desde (s, w) del tramo dogleg."""
    return P_ELBOW_2D + U_DOG * s + N_DOG * w


def z_bottom_chord_at_x(x_world):
    """Recta única limpia del cordón inferior del tramo principal (sin quiebre en V)."""
    x0 = -7.38
    x1 = P_ELBOW_2D.x
    t = max(0.0, min(1.0, (x_world - x0) / (x1 - x0)))
    return Z_BOT_REAR + t * (Z_BOT_ELBOW - Z_BOT_REAR)


# =============================================================================
# MATERIALES PBR
# =============================================================================
def get_or_create_material(name, base_color, metallic=0.0, roughness=0.5, emission=None):
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if bsdf is None:
        nt.nodes.clear()
        out = nt.nodes.new('ShaderNodeOutputMaterial')
        bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
        nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    bsdf.inputs['Base Color'].default_value = base_color
    bsdf.inputs['Metallic'].default_value = metallic
    bsdf.inputs['Roughness'].default_value = roughness
    if emission is not None and 'Emission Color' in bsdf.inputs:
        bsdf.inputs['Emission Color'].default_value = emission
        bsdf.inputs['Emission Strength'].default_value = 1.5
    return mat


def build_materials():
    return {
        'steel_dark': get_or_create_material(
            'structural_steel_dark', (0.045, 0.047, 0.052, 1.0), metallic=0.45, roughness=0.42
        ),
        'pipe_black': get_or_create_material(
            'cryo_stainless', (0.055, 0.058, 0.064, 1.0), metallic=0.35, roughness=0.36
        ),
        'coupler_silver': get_or_create_material(
            'cryo_coupler_silver', (0.72, 0.74, 0.78, 1.0), metallic=0.82, roughness=0.28
        ),
        'railing_white': get_or_create_material(
            'sqd_railing_white', (0.89, 0.90, 0.92, 1.0), metallic=0.12, roughness=0.42
        ),
        'grating_grey': get_or_create_material(
            'steel_galvanized_grating', (0.64, 0.66, 0.69, 1.0), metallic=0.30, roughness=0.52
        ),
        'safety_yellow': get_or_create_material(
            'safety_yellow_accent', (0.90, 0.56, 0.04, 1.0), metallic=0.22, roughness=0.38
        ),
        'floodlight_cyan': get_or_create_material(
            'sqd_floodlight_cyan', (0.85, 0.96, 1.0, 1.0), metallic=0.05, roughness=0.25,
            emission=(0.65, 0.92, 1.0, 1.0)
        ),
    }


# =============================================================================
# UTILIDADES BMESH
# =============================================================================
def finalize_mesh_obj(name, bm, materials, parent, collection, location=(0, 0, 0), rotation=(0, 0, 0), smooth=False):
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    for m in materials:
        mesh.materials.append(m)

    for p in mesh.polygons:
        p.use_smooth = smooth

    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    obj.rotation_euler = rotation
    collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def _assign_mat(faces, mat_idx):
    for f in faces:
        f.material_index = mat_idx


def add_beam(bm, p0, p1, width, height=None, mat_idx=0, extend=0.0):
    """Viga prismática rectangular limpia de p0 a p1."""
    if height is None:
        height = width
    p0 = Vector(p0)
    p1 = Vector(p1)
    dv = p1 - p0
    length = dv.length
    if length < 1e-5:
        return
    u = dv / length
    if extend != 0.0:
        p0 = p0 - u * extend
        p1 = p1 + u * extend
        length += 2.0 * extend

    ref = Vector((0, 0, 1)) if abs(u.z) < 0.92 else Vector((1, 0, 0))
    v = u.cross(ref).normalized()
    w = v.cross(u).normalized()

    hw = 0.5 * width
    hh = 0.5 * height
    corners = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]

    r0 = [bm.verts.new(p0 + v * cx + w * cy) for cx, cy in corners]
    r1 = [bm.verts.new(p1 + v * cx + w * cy) for cx, cy in corners]

    faces = []
    for i in range(4):
        j = (i + 1) % 4
        faces.append(bm.faces.new((r0[i], r0[j], r1[j], r1[i])))
    faces.append(bm.faces.new((r0[3], r0[2], r0[1], r0[0])))
    faces.append(bm.faces.new((r1[0], r1[1], r1[2], r1[3])))
    _assign_mat(faces, mat_idx)


def add_cylinder_seg(bm, p0, p1, radius, segs=16, mat_idx=0, cap_start=True, cap_end=True):
    """Cilindro entre p0 y p1."""
    p0 = Vector(p0)
    p1 = Vector(p1)
    dv = p1 - p0
    length = dv.length
    if length < 1e-5:
        return
    u = dv / length
    ref = Vector((0, 0, 1)) if abs(u.z) < 0.92 else Vector((1, 0, 0))
    v = u.cross(ref).normalized()
    w = v.cross(u).normalized()

    r0, r1 = [], []
    for k in range(segs):
        ang = 2.0 * math.pi * k / segs
        off = (v * math.cos(ang) + w * math.sin(ang)) * radius
        r0.append(bm.verts.new(p0 + off))
        r1.append(bm.verts.new(p1 + off))

    faces = []
    for k in range(segs):
        kn = (k + 1) % segs
        faces.append(bm.faces.new((r0[k], r0[kn], r1[kn], r1[k])))
    if cap_start:
        faces.append(bm.faces.new(list(reversed(r0))))
    if cap_end:
        faces.append(bm.faces.new(r1))
    _assign_mat(faces, mat_idx)


def add_pipe_polyline(bm, pts, radius, segs=14, mat_idx=0, cap_ends=True):
    """Tubo continuo con codos limpios a lo largo de una polilínea 3D."""
    if len(pts) < 2:
        return
    pts = [Vector(p) for p in pts]
    rings = []
    prev_v = None
    for i, p in enumerate(pts):
        if i == 0:
            t = (pts[1] - pts[0]).normalized()
        elif i == len(pts) - 1:
            t = (pts[-1] - pts[-2]).normalized()
        else:
            t0 = (pts[i] - pts[i - 1]).normalized()
            t1 = (pts[i + 1] - pts[i]).normalized()
            t = (t0 + t1)
            t = t.normalized() if t.length > 1e-5 else t0

        if prev_v is None:
            ref = Vector((0, 0, 1)) if abs(t.z) < 0.92 else Vector((1, 0, 0))
            v = t.cross(ref).normalized()
        else:
            v = prev_v - t * prev_v.dot(t)
            if v.length < 1e-5:
                ref = Vector((0, 0, 1)) if abs(t.z) < 0.92 else Vector((1, 0, 0))
                v = t.cross(ref).normalized()
            else:
                v.normalize()
        w = t.cross(v).normalized()
        prev_v = v

        ring = []
        for k in range(segs):
            ang = 2.0 * math.pi * k / segs
            off = (v * math.cos(ang) + w * math.sin(ang)) * radius
            ring.append(bm.verts.new(p + off))
        rings.append(ring)

    faces = []
    for i in range(len(rings) - 1):
        r0 = rings[i]
        r1 = rings[i + 1]
        for k in range(segs):
            kn = (k + 1) % segs
            faces.append(bm.faces.new((r0[k], r0[kn], r1[kn], r1[k])))
    if cap_ends:
        faces.append(bm.faces.new(list(reversed(rings[0]))))
        faces.append(bm.faces.new(rings[-1]))
    _assign_mat(faces, mat_idx)


def add_extruded_poly_z(bm, pts_2d_local, z0, z1, mat_top=0, mat_side=0, mat_bot=0):
    """Extruye un polígono 2D CCW (en XY local) entre z0 y z1."""
    # Asegurar orientación CCW por área con signo
    area = 0.0
    n = len(pts_2d_local)
    for i in range(n):
        x0, y0 = pts_2d_local[i]
        x1, y1 = pts_2d_local[(i + 1) % n]
        area += x0 * y1 - x1 * y0
    if area < 0:
        pts_2d_local = list(reversed(pts_2d_local))

    vb = [bm.verts.new(Vector((x, y, z0))) for x, y in pts_2d_local]
    vt = [bm.verts.new(Vector((x, y, z1))) for x, y in pts_2d_local]

    f_bot = bm.faces.new(list(reversed(vb)))
    f_bot.material_index = mat_bot
    f_top = bm.faces.new(vt)
    f_top.material_index = mat_top
    for i in range(n):
        j = (i + 1) % n
        fs = bm.faces.new((vb[i], vb[j], vt[j], vt[i]))
        fs.material_index = mat_side


def add_quad_slab(bm, p00, p10, p11, p01, thickness, mat_top=0, mat_side=0):
    """Losa inclinada o plana definida por 4 esquinas superiores (CCW desde arriba) y espesor hacia -Z."""
    dz = Vector((0, 0, -thickness))
    vt = [bm.verts.new(Vector(p)) for p in (p00, p10, p11, p01)]
    vb = [bm.verts.new(Vector(p) + dz) for p in (p00, p10, p11, p01)]
    ft = bm.faces.new(vt)
    ft.material_index = mat_top
    fb = bm.faces.new(list(reversed(vb)))
    fb.material_index = mat_side
    for i in range(4):
        j = (i + 1) % 4
        fs = bm.faces.new((vb[i], vb[j], vt[j], vt[i]))
        fs.material_index = mat_side


def add_box_local(bm, cx, cy, cz, sx, sy, sz, mat_idx=0):
    """Caja axis-aligned en espacio local."""
    hx, hy, hz = 0.5 * sx, 0.5 * sy, 0.5 * sz
    pts = [
        (cx - hx, cy - hy, cz - hz),
        (cx + hx, cy - hy, cz - hz),
        (cx + hx, cy + hy, cz - hz),
        (cx - hx, cy + hy, cz - hz),
        (cx - hx, cy - hy, cz + hz),
        (cx + hx, cy - hy, cz + hz),
        (cx + hx, cy + hy, cz + hz),
        (cx - hx, cy + hy, cz + hz),
    ]
    v = [bm.verts.new(Vector(p)) for p in pts]
    faces = [
        bm.faces.new((v[3], v[2], v[1], v[0])),
        bm.faces.new((v[4], v[5], v[6], v[7])),
        bm.faces.new((v[0], v[1], v[5], v[4])),
        bm.faces.new((v[1], v[2], v[6], v[5])),
        bm.faces.new((v[2], v[3], v[7], v[6])),
        bm.faces.new((v[3], v[0], v[4], v[7])),
    ]
    _assign_mat(faces, mat_idx)


# =============================================================================
# CONSTRUCTORES DE CADA SUB-COMPONENTE DEL BRAZO SQD
# =============================================================================
def build_tower_hinge_mounts(prefix, mats, root_obj, col):
    """
    Horquillas fijas en la esquina trasera-derecha de la torre (-7.24, -7.24) +
    pasadores verticales naranjas en (0, 0) local = (-7.48, -7.48) mundo.
    Parented a pad2_sqd_arm_Root (ESTACIONARIO: no gira con el brazo).
    """
    bm = bmesh.new()
    # mat 0 = railing_white (clevis torre), mat 1 = safety_yellow (pines naranjas/ámbar), mat 2 = steel_dark
    for z_pin_w in (Z_TOP_CHORD, Z_BOT_REAR):
        zp = z_pin_w - HINGE_WORLD.z
        # Dos orejetas horizontales de la torre que salen desde (+0.22, +0.22) (= -7.26, -7.26, 2 cm libre de -7.24!)
        # hasta rodear el pasador en (0, 0).
        for dz_ear in (-0.28, +0.28):
            add_beam(
                bm,
                Vector((0.20, 0.20, zp + dz_ear)),
                Vector((0.0, 0.0, zp + dz_ear)),
                width=0.38,
                height=0.14,
                mat_idx=0,
                extend=0.02,
            )
            add_cylinder_seg(
                bm,
                Vector((0.0, 0.0, zp + dz_ear - 0.07)),
                Vector((0.0, 0.0, zp + dz_ear + 0.07)),
                radius=0.22,
                segs=18,
                mat_idx=0,
            )
        # Placa trasera vertical junto a la arista de la columna (strictly outside -7.24!)
        add_beam(
            bm,
            Vector((0.21, 0.21, zp - 0.36)),
            Vector((0.21, 0.21, zp + 0.36)),
            width=0.30,
            height=0.06,
            mat_idx=0,
        )
        # Pasador vertical (eje de rotación real en (0,0), con cabeza hexagonal/cilíndrica ámbar como ref_04!)
        add_cylinder_seg(
            bm,
            Vector((0.0, 0.0, zp - 0.56)),
            Vector((0.0, 0.0, zp + 0.56)),
            radius=0.125,
            segs=18,
            mat_idx=1,
        )
        # Cabeza superior e inferior destacada del pasador (estilo pines naranjas de ref_04)
        add_cylinder_seg(
            bm,
            Vector((0.0, 0.0, zp + 0.46)),
            Vector((0.0, 0.0, zp + 0.64)),
            radius=0.18,
            segs=12,
            mat_idx=1,
        )
        add_cylinder_seg(
            bm,
            Vector((0.0, 0.0, zp - 0.64)),
            Vector((0.0, 0.0, zp - 0.46)),
            radius=0.18,
            segs=12,
            mat_idx=1,
        )

    return finalize_mesh_obj(
        f"{prefix}SQD_Tower_Hinge_Mounts",
        bm,
        [mats['railing_white'], mats['safety_yellow'], mats['steel_dark']],
        root_obj,
        col,
        smooth=False,
    )


def build_hinge_brackets(prefix, mats, arm_obj, col):
    """
    Horquillas giratorias negras en la bisagra (0, 0) y bastidor trasero triangular
    en A (exactamente como ref_04_sqd_cad_hinge.png).
    """
    bm = bmesh.new()
    z_top = Z_TOP_CHORD - HINGE_WORLD.z
    z_bot = Z_BOT_REAR - HINGE_WORLD.z
    z_mid = 0.5 * (z_top + z_bot)

    # Ojos giratorios negros en torno al eje (0,0) (R=0.25 < 0.339 -> NUNCA toca la columna -7.24!)
    for zp in (z_top, z_bot):
        add_cylinder_seg(
            bm,
            Vector((0.0, 0.0, zp - 0.19)),
            Vector((0.0, 0.0, zp + 0.19)),
            radius=0.25,
            segs=18,
            mat_idx=0,
        )

    # Puntos del extremo trasero del Main Truss (X_world = -7.38 -> dx = +0.10)
    p_in_top = W(-7.38, Y_INNER, Z_TOP_CHORD)
    p_in_bot = W(-7.38, Y_INNER, Z_BOT_REAR)
    p_out_top = W(-7.38, Y_OUTER, Z_TOP_CHORD)
    p_out_bot = W(-7.38, Y_OUTER, Z_BOT_REAR)

    # Vértice trasero saliente en V (dx = -0.35 <= 0, dy = -1.60 <= 0 -> 100% libre en todo 0..-85°!)
    p_rear_apex = Vector((-0.35, -1.60, z_mid))
    p_pin_top = Vector((0.0, 0.0, z_top))
    p_pin_bot = Vector((0.0, 0.0, z_bot))

    # Brazos principales desde las bisagras superior e inferior hacia la cara interior y exterior del truss
    for a, b, w in [
        (p_pin_top, p_in_top, 0.34),
        (p_pin_bot, p_in_bot, 0.34),
        (p_pin_top, p_rear_apex, 0.30),
        (p_pin_bot, p_rear_apex, 0.30),
        (p_rear_apex, p_out_top, 0.30),
        (p_rear_apex, p_out_bot, 0.30),
        (p_rear_apex, p_in_top, 0.24),
        (p_rear_apex, p_in_bot, 0.24),
        # Columna vertical trasera en los extremos del truss y refuerzo horizontal
        (p_in_top, p_in_bot, 0.34),
        (p_out_top, p_out_bot, 0.34),
        (p_in_top, p_out_top, 0.34),
        (p_in_bot, p_out_bot, 0.34),
        # Diagonal de rigidez del bastidor trasero (cara -X)
        (p_in_bot, p_out_top, 0.26),
        (p_pin_top, p_pin_bot, 0.26),  # Mástil vertical de rigidez justo fuera del pasador? Mejor a dx=0, dy=-0.42
    ]:
        # Reemplazamos el último para no superponer el pasador naranja en (0,0)
        if a == p_pin_top and b == p_pin_bot:
            add_beam(bm, Vector((0.0, -0.45, z_top)), Vector((0.0, -0.45, z_bot)), 0.24, 0.24, mat_idx=0)
            add_beam(bm, p_pin_top, Vector((0.0, -0.45, z_top)), 0.30, 0.30, mat_idx=0)
            add_beam(bm, p_pin_bot, Vector((0.0, -0.45, z_bot)), 0.30, 0.30, mat_idx=0)
        else:
            add_beam(bm, a, b, w, w, mat_idx=0, extend=0.05)

    return finalize_mesh_obj(
        f"{prefix}SQD_Hinge_Brackets",
        bm,
        [mats['steel_dark']],
        arm_obj,
        col,
        smooth=False,
    )


def build_main_truss(prefix, mats, arm_obj, col):
    """
    Celosía principal negra en voladizo triangular LIMPIA (ref_03 y ref_04):
    - Cordón inferior en UNA SOLA RECTA ascendente desde X=-7.38 (Z=82.85) hasta el codo (Z=87.20).
    - 7 vanos limpios tipo Warren/Pratt con diagonales simples (sin doble X saturada).
    - Miter limpio en el codo (X_in = 25.23, X_out = 27.03).
    """
    bm = bmesh.new()
    x_start = -7.38
    x_in_end = P_ELBOW_2D.x - MITER_OFF   # 25.229
    x_out_end = P_ELBOW_2D.x + MITER_OFF  # 27.031

    # Estaciones X de los montantes (7 vanos limpios hasta el codo)
    n_bays = 7
    xs_in = [x_start + (x_in_end - x_start) * i / n_bays for i in range(n_bays + 1)]
    xs_out = [x_start + (x_out_end - x_start) * i / n_bays for i in range(n_bays + 1)]

    # Cordones superiores (horizontal en Z_TOP_CHORD) e inferiores (recta única ascendente)
    add_beam(bm, W(x_start, Y_INNER, Z_TOP_CHORD), W(x_in_end, Y_INNER, Z_TOP_CHORD), 0.36, 0.36, 0, extend=0.08)
    add_beam(bm, W(x_start, Y_OUTER, Z_TOP_CHORD), W(x_out_end, Y_OUTER, Z_TOP_CHORD), 0.36, 0.36, 0, extend=0.08)

    add_beam(bm, W(x_start, Y_INNER, Z_BOT_REAR), W(x_in_end, Y_INNER, Z_BOT_ELBOW), 0.38, 0.38, 0, extend=0.08)
    add_beam(bm, W(x_start, Y_OUTER, Z_BOT_REAR), W(x_out_end, Y_OUTER, Z_BOT_ELBOW), 0.38, 0.38, 0, extend=0.08)

    def z_bot_in(x):
        t = (x - x_start) / (x_in_end - x_start)
        return Z_BOT_REAR + t * (Z_BOT_ELBOW - Z_BOT_REAR)

    def z_bot_out(x):
        t = (x - x_start) / (x_out_end - x_start)
        return Z_BOT_REAR + t * (Z_BOT_ELBOW - Z_BOT_REAR)

    # Cara interior (Y_INNER) y exterior (Y_OUTER): montantes verticales + diagonal simple limpia por vano
    for i in range(n_bays):
        # Cara interior
        xi0, xi1 = xs_in[i], xs_in[i + 1]
        zbi0, zbi1 = z_bot_in(xi0), z_bot_in(xi1)
        if i > 0:
            add_beam(bm, W(xi0, Y_INNER, Z_TOP_CHORD), W(xi0, Y_INNER, zbi0), 0.28, 0.28, 0, extend=0.04)
        # Diagonal simple (Pratt/Warren limpia ascendente hacia la punta, alternando o uniforme como ref_03)
        if i % 2 == 0:
            add_beam(bm, W(xi0, Y_INNER, zbi0), W(xi1, Y_INNER, Z_TOP_CHORD), 0.26, 0.26, 0, extend=0.04)
        else:
            add_beam(bm, W(xi0, Y_INNER, Z_TOP_CHORD), W(xi1, Y_INNER, zbi1), 0.26, 0.26, 0, extend=0.04)

        # Cara exterior
        xo0, xo1 = xs_out[i], xs_out[i + 1]
        zbo0, zbo1 = z_bot_out(xo0), z_bot_out(xo1)
        if i > 0:
            add_beam(bm, W(xo0, Y_OUTER, Z_TOP_CHORD), W(xo0, Y_OUTER, zbo0), 0.28, 0.28, 0, extend=0.04)
        if i % 2 == 0:
            add_beam(bm, W(xo0, Y_OUTER, zbo0), W(xo1, Y_OUTER, Z_TOP_CHORD), 0.26, 0.26, 0, extend=0.04)
        else:
            add_beam(bm, W(xo0, Y_OUTER, Z_TOP_CHORD), W(xo1, Y_OUTER, zbo1), 0.26, 0.26, 0, extend=0.04)

        # Travesaños transversales superiores e inferiores + arriostramiento diagonal en planta inferior
        add_beam(bm, W(xi1, Y_INNER, Z_TOP_CHORD), W(xo1, Y_OUTER, Z_TOP_CHORD), 0.26, 0.26, 0)
        add_beam(bm, W(xi1, Y_INNER, zbi1), W(xo1, Y_OUTER, zbo1), 0.28, 0.28, 0)
        add_beam(bm, W(xi0, Y_INNER, zbi0), W(xo1, Y_OUTER, zbo1), 0.20, 0.20, 0)

    # Montantes finales en la línea de inglete del codo
    add_beam(bm, W(x_in_end, Y_INNER, Z_TOP_CHORD), W(x_in_end, Y_INNER, Z_BOT_ELBOW), 0.34, 0.34, 0)
    add_beam(bm, W(x_out_end, Y_OUTER, Z_TOP_CHORD), W(x_out_end, Y_OUTER, Z_BOT_ELBOW), 0.34, 0.34, 0)
    # Diagonal de refuerzo en el plano del codo
    add_beam(bm, W(x_in_end, Y_INNER, Z_BOT_ELBOW), W(x_out_end, Y_OUTER, Z_TOP_CHORD), 0.24, 0.24, 0)

    return finalize_mesh_obj(
        f"{prefix}SQD_Main_Truss",
        bm,
        [mats['steel_dark']],
        arm_obj,
        col,
        smooth=False,
    )


def build_inner_white_cage(prefix, mats, arm_obj, col):
    """
    Característica rejilla/jaula protectora vertical blanca colgada bajo la pasarela
    dentro de la celosía negra principal (claramente visible en ref_03_sqd_photo.png
    y ref_04_sqd_cad_hinge.png).
    """
    bm = bmesh.new()
    x0 = -6.40
    x1 = P_ELBOW_2D.x - MITER_OFF - 0.45  # 24.78
    y_c_in = Y_INNER - 0.32   # -8.92 (retranqueada dentro del truss negro)
    y_c_out = Y_OUTER + 0.32  # -11.28
    z_top = Z_TOP_CHORD - 0.16  # 89.89
    z_bot_base = 87.65          # Fondo de la galería blanca (strictly above bottom chord!)

    # Bastidor horizontal superior e inferior (recortado donde el cordón inferior sube cerca del codo)
    n_seg = 28
    xs = [x0 + (x1 - x0) * i / n_seg for i in range(n_seg + 1)]

    def z_cage_bot(x):
        # Siempre al menos 0.30 m por encima del cordón inferior diagonal
        return max(z_bot_base, z_bottom_chord_at_x(x) + 0.35)

    # Largueros horizontales (4 niveles en cada cara para crear la cuadrícula blanca de ref_03)
    for y_face in (y_c_in, y_c_out):
        for frac in (0.0, 0.33, 0.66, 1.0):
            for i in range(n_seg):
                xa, xb = xs[i], xs[i + 1]
                za = z_cage_bot(xa) + frac * (z_top - z_cage_bot(xa))
                zb = z_cage_bot(xb) + frac * (z_top - z_cage_bot(xb))
                add_beam(bm, W(xa, y_face, za), W(xb, y_face, zb), 0.085, 0.085, 0)

        # Montantes verticales cada ~1.1 m
        for i in range(n_seg + 1):
            x = xs[i]
            zb = z_cage_bot(x)
            w_post = 0.11 if (i % 4 == 0) else 0.07
            add_beam(bm, W(x, y_face, zb), W(x, y_face, z_top), w_post, w_post, 0)

    # Travesaños del suelo de la galería blanca (cada 2 pasos) y tapas extremas
    for i in range(0, n_seg + 1, 2):
        x = xs[i]
        zb = z_cage_bot(x)
        add_beam(bm, W(x, y_c_in, zb), W(x, y_c_out, zb), 0.09, 0.09, 0)

    # Rejilla frontal en los extremos de la jaula
    for x_end in (x0, x1):
        zb = z_cage_bot(x_end)
        for frac in (0.0, 0.5, 1.0):
            z = zb + frac * (z_top - zb)
            add_beam(bm, W(x_end, y_c_in, z), W(x_end, y_c_out, z), 0.09, 0.09, 0)

    return finalize_mesh_obj(
        f"{prefix}SQD_Inner_White_Cage",
        bm,
        [mats['railing_white']],
        arm_obj,
        col,
        smooth=False,
    )


def build_dogleg_truss(prefix, mats, arm_obj, col):
    """
    Tramo final en L (dogleg a 62°) con celosía negra ligera de diagonales simples
    y placa base oscura horizontal bajo el cabezal (ref_03 y ref_04).
    """
    bm = bmesh.new()
    s_in_0 = +MITER_OFF   # 0.901
    s_out_0 = -MITER_OFF  # -0.901
    s_end = 6.58          # Hasta el frente de la plataforma del cabezal (R = 4.86 m > 4.50 m!)

    def z_top_at_s(s):
        if s <= 3.00:
            return Z_TOP_CHORD
        elif s >= 4.45:
            return Z_HEAD_DECK - 0.35  # 89.20
        else:
            t = (s - 3.00) / (4.45 - 3.00)
            return Z_TOP_CHORD + t * ((Z_HEAD_DECK - 0.35) - Z_TOP_CHORD)

    # Cara interior (w = +HW_MAIN): 4 vanos limpios
    n_in = 4
    ss_in = [s_in_0 + (s_end - s_in_0) * i / n_in for i in range(n_in + 1)]
    for i in range(n_in):
        sa, sb = ss_in[i], ss_in[i + 1]
        za, zb = z_top_at_s(sa), z_top_at_s(sb)
        add_beam(bm, D(sa, +HW_MAIN, za), D(sb, +HW_MAIN, zb), 0.30, 0.30, 0, extend=0.05)
        add_beam(bm, D(sa, +HW_MAIN, Z_BOT_ELBOW), D(sb, +HW_MAIN, Z_BOT_ELBOW), 0.32, 0.32, 0, extend=0.05)
        add_beam(bm, D(sb, +HW_MAIN, zb), D(sb, +HW_MAIN, Z_BOT_ELBOW), 0.24, 0.24, 0)
        # Diagonal simple tipo Warren/Pratt
        add_beam(bm, D(sa, +HW_MAIN, Z_BOT_ELBOW), D(sb, +HW_MAIN, zb), 0.22, 0.22, 0)

    # Cara exterior (w = -HW_MAIN): 5 vanos limpios
    n_out = 5
    ss_out = [s_out_0 + (s_end - s_out_0) * i / n_out for i in range(n_out + 1)]
    for i in range(n_out):
        sa, sb = ss_out[i], ss_out[i + 1]
        za, zb = z_top_at_s(sa), z_top_at_s(sb)
        add_beam(bm, D(sa, -HW_MAIN, za), D(sb, -HW_MAIN, zb), 0.30, 0.30, 0, extend=0.05)
        add_beam(bm, D(sa, -HW_MAIN, Z_BOT_ELBOW), D(sb, -HW_MAIN, Z_BOT_ELBOW), 0.32, 0.32, 0, extend=0.05)
        add_beam(bm, D(sb, -HW_MAIN, zb), D(sb, -HW_MAIN, Z_BOT_ELBOW), 0.24, 0.24, 0)
        add_beam(bm, D(sa, -HW_MAIN, Z_BOT_ELBOW), D(sb, -HW_MAIN, zb), 0.22, 0.22, 0)

    # Travesaños transversales y ménsulas de apoyo de la plataforma octogonal ensanchada
    for s_cross in (1.50, 3.00, 4.45, 5.45, 6.58):
        zt = z_top_at_s(s_cross)
        add_beam(bm, D(s_cross, -HW_MAIN, Z_BOT_ELBOW), D(s_cross, +HW_MAIN, Z_BOT_ELBOW), 0.24, 0.24, 0)
        if s_cross <= 4.50:
            add_beam(bm, D(s_cross, -HW_MAIN, zt), D(s_cross, +HW_MAIN, zt), 0.22, 0.22, 0)
        else:
            # Ménsulas laterales que sostienen las alas ensanchadas (±2.30 m) sin bloquear el recorte en U!
            for side in (-1.0, +1.0):
                add_beam(bm, D(s_cross, side * HW_MAIN, Z_BOT_ELBOW), D(s_cross, side * 2.15, Z_HEAD_DECK - 0.20), 0.20, 0.20, 0)
                add_beam(bm, D(s_cross, side * 1.15, Z_HEAD_DECK - 0.22), D(s_cross, side * 2.20, Z_HEAD_DECK - 0.22), 0.20, 0.20, 0)

    # Base plana oscura característica bajo el cabezal (visible sobresaliendo debajo en ref_03 y ref_04!)
    p00 = D(0.95, -HW_MAIN - 0.12, Z_BOT_ELBOW - 0.04)
    p10 = D(6.72, -HW_MAIN - 0.12, Z_BOT_ELBOW - 0.04)
    p11 = D(6.72, +HW_MAIN + 0.12, Z_BOT_ELBOW - 0.04)
    p01 = D(0.95, +HW_MAIN + 0.12, Z_BOT_ELBOW - 0.04)
    add_quad_slab(bm, p00, p10, p11, p01, thickness=0.16, mat_top=0, mat_side=0)

    return finalize_mesh_obj(
        f"{prefix}SQD_Dogleg_Truss",
        bm,
        [mats['steel_dark']],
        arm_obj,
        col,
        smooth=False,
    )


def build_walkway_white(prefix, mats, arm_obj, col):
    """
    Pasarela blanca/galvanizada:
    1) Tramo principal recto + extensión curva trasera alrededor de los tubos criogénicos.
    2) Tramo de transición en el codo a Z = 90.40 m.
    3) Rampa/escalón descendente (Z = 90.40 -> 89.55 m) con peldaños.
    4) Plataforma octogonal/trapezoidal ensanchada con recorte en U abierto para el cabezal QD.
    """
    bm = bmesh.new()
    # mat 0 = steel_galvanized_grating (superficie superior), mat 1 = sqd_railing_white (bordes/faldón)
    thick = 0.20
    x_in_end = P_ELBOW_2D.x - MITER_OFF
    x_out_end = P_ELBOW_2D.x + MITER_OFF

    # 1) Pasarela principal + extensión trasera para el codo de 90° de las tuberías criogénicas
    # (Todo strictly en Y <= -7.55 -> dy <= -0.07 -> 0 colisiones en 0°..-85°!)
    # Tubos traseros en X = -6.88 y X = -6.12 -> quedan holgados entre X = -7.45 y X = -5.52!
    main_poly_world = [
        (-7.45, -7.55),
        (-5.52, -7.55),
        (-5.52, Y_INNER),
        (x_in_end, Y_INNER),
        (x_out_end, Y_OUTER),
        (-7.45, Y_OUTER),
    ]
    main_poly_local = [(x - HINGE_WORLD.x, y - HINGE_WORLD.y) for x, y in main_poly_world]
    add_extruded_poly_z(bm, main_poly_local, Z_WALK - thick - HINGE_WORLD.z, Z_WALK - HINGE_WORLD.z,
                        mat_top=0, mat_side=1, mat_bot=1)

    # 2) Plataforma superior de transición en el dogleg (desde el inglete hasta s = 3.00)
    trans_pts = [
        D2(+MITER_OFF, +HW_MAIN),
        D2(-MITER_OFF, -HW_MAIN),
        D2(3.00, -HW_MAIN),
        D2(3.00, +HW_MAIN),
    ]
    trans_local = [(p.x - HINGE_WORLD.x, p.y - HINGE_WORLD.y) for p in trans_pts]
    add_extruded_poly_z(bm, trans_local, Z_WALK - thick - HINGE_WORLD.z, Z_WALK - HINGE_WORLD.z,
                        mat_top=0, mat_side=1, mat_bot=1)

    # 3) Rampa / escalera descendente (s = 3.00 -> 4.45, Z = 90.40 -> 89.55)
    add_quad_slab(
        bm,
        D(3.00, -HW_MAIN, Z_WALK),
        D(4.45, -HW_MAIN, Z_HEAD_DECK),
        D(4.45, +HW_MAIN, Z_HEAD_DECK),
        D(3.00, +HW_MAIN, Z_WALK),
        thickness=thick,
        mat_top=0,
        mat_side=1,
    )
    # Peldaños discretos sobre la rampa para lectura industrial limpia
    n_steps = 5
    for k in range(n_steps):
        sa = 3.00 + (4.45 - 3.00) * (k + 0.15) / n_steps
        sb = 3.00 + (4.45 - 3.00) * (k + 0.85) / n_steps
        zk = Z_WALK + (Z_HEAD_DECK - Z_WALK) * (k + 0.5) / n_steps + 0.03
        add_beam(bm, D(sa, -HW_MAIN + 0.12, zk), D(sa, +HW_MAIN - 0.12, zk), 0.18, 0.06, mat_idx=1)

    # 4) Plataforma octogonal/trapezoidal ensanchada en la punta con RECORTE EN U abierto!
    # Dividida en 3 polígonos convexos/simples para triangulación perfecta sin errores:
    # (a) Franja trasera (s = 4.45 .. 4.95) de lado a lado
    rear_band = [
        D2(4.45, -1.50),
        D2(4.95, -2.05),
        D2(4.95, +2.05),
        D2(4.45, +1.50),
    ]
    add_extruded_poly_z(
        bm,
        [(p.x - HINGE_WORLD.x, p.y - HINGE_WORLD.y) for p in rear_band],
        Z_HEAD_DECK - thick - HINGE_WORLD.z,
        Z_HEAD_DECK - HINGE_WORLD.z,
        mat_top=0, mat_side=1, mat_bot=1,
    )
    # (b) Ala derecha/exterior (-w) y (c) Ala izquierda/interior (+w) flanqueando el recorte en U (w in [-1.08, +1.08])
    for side in (-1.0, +1.0):
        wing = [
            D2(4.95, side * 1.08),
            D2(4.95, side * 2.05),
            D2(5.25, side * 2.35),
            D2(6.05, side * 2.35),
            D2(6.68, side * 1.55),
            D2(6.68, side * 1.08),
        ]
        add_extruded_poly_z(
            bm,
            [(p.x - HINGE_WORLD.x, p.y - HINGE_WORLD.y) for p in wing],
            Z_HEAD_DECK - thick - HINGE_WORLD.z,
            Z_HEAD_DECK - HINGE_WORLD.z,
            mat_top=0, mat_side=1, mat_bot=1,
        )

    return finalize_mesh_obj(
        f"{prefix}SQD_Walkway_White",
        bm,
        [mats['grating_grey'], mats['railing_white']],
        arm_obj,
        col,
        smooth=False,
    )


def _add_railing_run(bm, pts_3d, height=1.20, post_step=1.80, mat_idx=0, kickplate=True):
    """Barandilla blanca industrial limpia a lo largo de una polilínea 3D en espacio local."""
    for i in range(len(pts_3d) - 1):
        p0 = Vector(pts_3d[i])
        p1 = Vector(pts_3d[i + 1])
        seg_len = (p1 - p0).length
        if seg_len < 1e-4:
            continue
        # Pasamanos superior e intermedio + rodapié inferior
        add_beam(bm, p0 + Vector((0, 0, height)), p1 + Vector((0, 0, height)), 0.08, 0.08, mat_idx, extend=0.03)
        add_beam(bm, p0 + Vector((0, 0, 0.52 * height)), p1 + Vector((0, 0, 0.52 * height)), 0.06, 0.06, mat_idx, extend=0.02)
        if kickplate:
            add_beam(bm, p0 + Vector((0, 0, 0.08)), p1 + Vector((0, 0, 0.08)), 0.04, 0.14, mat_idx, extend=0.02)

        n_posts = max(1, int(round(seg_len / post_step)))
        for k in range(n_posts + 1):
            if i > 0 and k == 0:
                continue
            t = k / n_posts
            pm = p0.lerp(p1, t)
            add_beam(bm, pm, pm + Vector((0, 0, height)), 0.075, 0.075, mat_idx)


def build_railings_white(prefix, mats, arm_obj, col):
    """
    Barandillas blancas completas + JAULA BLANCA ELEVADA DE TRANSICIÓN tras el codo
    + barandillas inclinadas de la rampa + perímetro de la plataforma octogonal (ref_03 y ref_04).
    """
    bm = bmesh.new()
    x_in_end = P_ELBOW_2D.x - MITER_OFF
    x_out_end = P_ELBOW_2D.x + MITER_OFF

    # 1) Barandilla lateral INTERIOR (incluye el giro trasero de 90° junto a la torre)
    in_rail = [
        W(-5.60, -7.62, Z_WALK),
        W(-5.60, Y_INNER - 0.08, Z_WALK),
        W(x_in_end, Y_INNER - 0.08, Z_WALK),
    ]
    _add_railing_run(bm, in_rail, height=1.22, post_step=1.90, mat_idx=0)

    # 2) Barandilla lateral EXTERIOR (desde el extremo trasero hasta el codo)
    out_rail = [
        W(-7.38, -7.62, Z_WALK),
        W(-7.38, Y_OUTER + 0.08, Z_WALK),
        W(x_out_end, Y_OUTER + 0.08, Z_WALK),
    ]
    _add_railing_run(bm, out_rail, height=1.22, post_step=1.90, mat_idx=0)

    # 3) JAULA BLANCA ELEVADA DE TRANSICIÓN tras el codo (s in [0.95, 3.00], Z up to 92.15 m!)
    z_cage_top = Z_WALK + 1.75  # 92.15 m
    s_c0, s_c1 = 0.95, 3.00
    w_r = HW_MAIN - 0.08  # 1.42

    # Conectar desde las esquinas del codo hasta el inicio de la jaula
    _add_railing_run(bm, [W(x_out_end, Y_OUTER + 0.08, Z_WALK), D(s_c0, -w_r, Z_WALK)], height=1.22, post_step=1.50, mat_idx=0)
    _add_railing_run(bm, [W(x_in_end, Y_INNER - 0.08, Z_WALK), D(s_c0, +w_r, Z_WALK)], height=1.22, post_step=1.50, mat_idx=0)

    # Estructura porticada elevada de la jaula blanca de transición (exactamente como ref_03 y ref_04)
    n_c_bays = 3
    sc_pts = [s_c0 + (s_c1 - s_c0) * i / n_c_bays for i in range(n_c_bays + 1)]
    for side in (-1.0, +1.0):
        # Largueros longitudinales superior, medio e inferior
        add_beam(bm, D(s_c0, side * w_r, z_cage_top), D(s_c1, side * w_r, z_cage_top), 0.11, 0.11, 0, extend=0.04)
        add_beam(bm, D(s_c0, side * w_r, Z_WALK + 1.15), D(s_c1, side * w_r, Z_WALK + 1.15), 0.08, 0.08, 0)
        add_beam(bm, D(s_c0, side * w_r, Z_WALK + 0.58), D(s_c1, side * w_r, Z_WALK + 0.58), 0.07, 0.07, 0)
        for i, sc in enumerate(sc_pts):
            add_beam(bm, D(sc, side * w_r, Z_WALK), D(sc, side * w_r, z_cage_top), 0.10, 0.10, 0)
            if i < n_c_bays:
                # Diagonal sutil lateral en la jaula
                add_beam(bm, D(sc, side * w_r, Z_WALK + 0.58), D(sc_pts[i + 1], side * w_r, z_cage_top), 0.065, 0.065, 0)

    # Techo reticulado abierto de la jaula blanca de transición (cruces superiores)
    for i, sc in enumerate(sc_pts):
        add_beam(bm, D(sc, -w_r, z_cage_top), D(sc, +w_r, z_cage_top), 0.10, 0.10, 0)
        if i < n_c_bays:
            sn = sc_pts[i + 1]
            add_beam(bm, D(sc, -w_r, z_cage_top), D(sn, +w_r, z_cage_top), 0.07, 0.07, 0)
            add_beam(bm, D(sc, +w_r, z_cage_top), D(sn, -w_r, z_cage_top), 0.07, 0.07, 0)

    # 4) Barandillas inclinadas de la rampa + perímetro de la plataforma octogonal ensanchada
    for side in (-1.0, +1.0):
        ramp_and_head_pts = [
            D(3.00, side * w_r, Z_WALK),
            D(4.45, side * w_r, Z_HEAD_DECK),
            D(5.22, side * 2.26, Z_HEAD_DECK),
            D(6.02, side * 2.26, Z_HEAD_DECK),
            D(6.60, side * 1.50, Z_HEAD_DECK),
        ]
        _add_railing_run(bm, ramp_and_head_pts, height=1.18, post_step=1.40, mat_idx=0)
        # Barandilla corta interior bordeando la U (protección contra caída al pozo del cabezal)
        u_guard = [
            D(4.95, side * 1.12, Z_HEAD_DECK),
            D(6.55, side * 1.12, Z_HEAD_DECK),
        ]
        _add_railing_run(bm, u_guard, height=0.90, post_step=1.60, mat_idx=0, kickplate=False)

    return finalize_mesh_obj(
        f"{prefix}SQD_Railings_White",
        bm,
        [mats['railing_white']],
        arm_obj,
        col,
        smooth=False,
    )


def build_cryo_pipes(prefix, mats, arm_obj, col):
    """
    Dos tuberías criogénicas negras paralelas (Ø 0.42 m) sobre la pasarela:
    - Curva concéntrica limpia de 90° en el extremo trasero hacia los colectores de la torre
      (con bridas metálicas plateadas en Y = -7.58 m -> nunca cortadas en el aire y 0 colisiones!).
    - Curva suave de 62° en el codo.
    - Descenso suave bajo la jaula de transición y rampa hasta acoplar en la trasera de Pad2_SQD_Head
      a Z = 89.20 m.
    """
    bm = bmesh.new()
    # mat 0 = pipe_black (aislamiento negro), mat 1 = coupler_silver (bridas/abrazaderas/fuelles)
    r_pipe = 0.21
    z_pipe = Z_WALK + 0.28  # 90.68 m

    # Centro de curva trasera concéntrica: C_rear = (-4.85, -8.45)
    # Pipe A (inner, w=+0.38): Y = -9.72, R_A = 1.27 m -> termina en (-6.12, -7.58)
    # Pipe B (outer, w=-0.38): Y = -10.48, R_B = 2.03 m -> termina en (-6.88, -7.58)
    # Ambos tubos quedan centrados limpiamente entre las barandillas X=-7.38 y X=-5.60!
    cx_r, cy_r = -4.85, -8.45
    pipe_specs = [
        (+0.38, Y_MAIN + 0.38, 1.27, 2.20),  # inner
        (-0.38, Y_MAIN - 0.38, 2.03, 3.00),  # outer
    ]

    for w_off, y_line, r_rear, r_elbow in pipe_specs:
        pts = []
        # 1) Tramo vertical-horizontal de salida hacia la torre en el extremo trasero (Y = -7.58 -> -8.45)
        x_end_rear = cx_r - r_rear
        pts.append(W(x_end_rear, -7.58, z_pipe))
        pts.append(W(x_end_rear, cy_r, z_pipe))

        # 2) Arco concéntrico de 90° (desde ángulo 180° hasta 270°)
        n_arc = 10
        for k in range(1, n_arc + 1):
            ang = math.pi + 0.5 * math.pi * k / n_arc
            px = cx_r + r_rear * math.cos(ang)
            py = cy_r + r_rear * math.sin(ang)
            pts.append(W(px, py, z_pipe))

        # 3) Tramo recto a lo largo de la pasarela principal hasta inicio del codo suave
        # Punto de tangencia del codo de 62°: distancia desde vértice de intersección = r_elbow * tan(ALPHA/2)
        s_corner = w_off * math.tan(0.5 * ALPHA)
        x_corner = P_ELBOW_2D.x - s_corner
        t_tan = r_elbow * math.tan(0.5 * ALPHA)
        x_tan0 = x_corner - t_tan
        pts.append(W(x_tan0, y_line, z_pipe))

        # 4) Arco suave de 62° en el codo (centro en (x_tan0, y_line + r_elbow))
        cx_e, cy_e = x_tan0, y_line + r_elbow
        n_elb = 10
        for k in range(1, n_elb + 1):
            ang = -0.5 * math.pi + ALPHA * k / n_elb
            px = cx_e + r_elbow * math.cos(ang)
            py = cy_e + r_elbow * math.sin(ang)
            pts.append(W(px, py, z_pipe))

        # 5) Descenso suave bajo la jaula de transición hacia la trasera del cabezal (s = 5.15, Z = 89.20)
        s_start_drop = s_corner + t_tan + 0.35
        s_end_drop = 4.65
        n_drop = 8
        for k in range(1, n_drop + 1):
            t = k / n_drop
            # Curva S suave (Hermite smoothstep)
            sm = t * t * (3.0 - 2.0 * t)
            s_cur = s_start_drop + t * (s_end_drop - s_start_drop)
            z_cur = z_pipe + sm * (Z_DOCK - z_pipe)
            pts.append(D(s_cur, w_off, z_cur))

        pts.append(D(5.25, w_off, Z_DOCK))

        add_pipe_polyline(bm, pts, radius=r_pipe, segs=14, mat_idx=0, cap_ends=True)

        # Brida metálica trasera mirando hacia los colectores de la torre (+Y)
        add_cylinder_seg(
            bm,
            W(x_end_rear, -7.64, z_pipe),
            W(x_end_rear, -7.54, z_pipe),
            radius=r_pipe + 0.11,
            segs=16,
            mat_idx=1,
        )
        # Collarín / fuelle metálico en la entrada del cabezal
        add_cylinder_seg(
            bm,
            D(4.85, w_off, Z_DOCK),
            D(5.15, w_off, Z_DOCK),
            radius=r_pipe + 0.06,
            segs=16,
            mat_idx=1,
        )
        # Abrazaderas / soportes cada ~5 m a lo largo del tramo principal
        for x_cl in (-2.0, 3.5, 9.0, 14.5, 20.0):
            add_cylinder_seg(
                bm,
                W(x_cl - 0.10, y_line, z_pipe),
                W(x_cl + 0.10, y_line, z_pipe),
                radius=r_pipe + 0.045,
                segs=14,
                mat_idx=1,
            )
            add_beam(bm, W(x_cl, y_line, Z_WALK), W(x_cl, y_line, z_pipe - r_pipe), 0.16, 0.16, mat_idx=1)

    return finalize_mesh_obj(
        f"{prefix}SQD_Cryo_Pipes",
        bm,
        [mats['pipe_black'], mats['coupler_silver']],
        arm_obj,
        col,
        smooth=True,
    )


def build_ejectors(prefix, mats, arm_obj, col):
    """
    Dos brazos/estabilizadores laterales inclinados en la punta de la plataforma
    (visibles en el extremo frontal de ref_04_sqd_cad_hinge.png) + actuadores plateados.
    """
    bm = bmesh.new()
    # mat 0 = steel_dark, mat 1 = coupler_silver, mat 2 = railing_white
    for side in (-1.0, +1.0):
        # Marco estabilizador en A inclinado sobre los laterales del recorte en U (ref_04)
        p_rear = D(5.65, side * 1.22, Z_HEAD_DECK)
        p_front = D(6.58, side * 1.22, Z_HEAD_DECK)
        p_apex = D(6.28, side * 1.18, Z_HEAD_DECK + 1.08)
        add_beam(bm, p_rear, p_apex, 0.13, 0.13, mat_idx=2)
        add_beam(bm, p_front, p_apex, 0.13, 0.13, mat_idx=2)
        # Cilindro eyector/amortiguador paralelo al cabezal QD (desde s=4.95 hasta s=6.62)
        add_cylinder_seg(bm, D(4.95, side * 0.92, Z_DOCK), D(6.05, side * 0.92, Z_DOCK), 0.11, segs=12, mat_idx=0)
        add_cylinder_seg(bm, D(6.05, side * 0.92, Z_DOCK), D(6.62, side * 0.92, Z_DOCK), 0.065, segs=12, mat_idx=1)
        # Zapata de apoyo en punta (strictly R >= 4.82 m)
        add_cylinder_seg(bm, D(6.60, side * 0.92, Z_DOCK), D(6.70, side * 0.92, Z_DOCK), 0.13, segs=12, mat_idx=0)

    # Barra transversal superior trasera del puente de eyectores
    add_beam(bm, D(5.00, -1.10, Z_HEAD_DECK + 0.15), D(5.00, +1.10, Z_HEAD_DECK + 0.15), 0.14, 0.14, mat_idx=0)

    return finalize_mesh_obj(
        f"{prefix}SQD_Ejectors",
        bm,
        [mats['steel_dark'], mats['coupler_silver'], mats['railing_white']],
        arm_obj,
        col,
        smooth=False,
    )


def build_sqd_head_and_latch(prefix, mats, arm_obj, col):
    """
    Cabezal retráctil Pad2_SQD_Head y placa de acoplamiento Pad2_SQD_Head_Latch:
    - Origen de Pad2_SQD_Head en s = 5.90 m, Z_world = 89.20 m (z_local = -1.20 m),
      rotado +62° en Z para que su eje local +X apunte 100% radialmente a (31.50, 0.00)!
    - Cara frontal de Pad2_SQD_Head_Latch exactamente en s = L_DOG = 6.919 m ->
      (29.378, -3.991, 89.200) -> radio R = 4.520 m (+2.0 cm de holgura respecto a Starship V3!).
    """
    s_head = 5.90
    head_origin_local = D(s_head, 0.0, Z_DOCK)  # z = -1.20 m EXACT
    dx_front = L_DOG - s_head  # 1.019 m desde origen del cabezal hasta la cara de acoplamiento R=4.520 m!

    # --- 1) Pad2_SQD_Head (carcasa blindada, colectores, focos y guiado) ---
    bm_h = bmesh.new()
    # mat 0 = steel_dark, mat 1 = pipe_black, mat 2 = safety_yellow, mat 3 = floodlight_cyan
    # Cuerpo blindado principal (x in [-0.85, +0.58], y in [-0.82, +0.82], z in [-0.66, +0.66])
    add_box_local(bm_h, -0.14, 0.0, 0.0, 1.44, 1.64, 1.32, mat_idx=0)
    # Visera / escudo térmico superior e inferior
    add_box_local(bm_h, 0.18, 0.0, +0.70, 1.10, 1.72, 0.10, mat_idx=0)
    add_box_local(bm_h, 0.18, 0.0, -0.70, 1.10, 1.72, 0.10, mat_idx=0)
    # Colectores internos LOX/CH4
    for y_p in (-0.38, +0.38):
        add_cylinder_seg(bm_h, (-0.95, y_p, 0.0), (0.62, y_p, 0.0), 0.22, segs=16, mat_idx=1)
    # Franjas amarillas de seguridad en laterales del cabezal
    for y_s in (-0.83, +0.83):
        add_box_local(bm_h, 0.15, y_s, 0.0, 0.85, 0.04, 0.22, mat_idx=2)
    # Focos LED de inspección cian en la parte superior frontal
    for y_l in (-0.52, +0.52):
        add_box_local(bm_h, 0.62, y_l, +0.52, 0.10, 0.26, 0.14, mat_idx=3)

    head_obj = finalize_mesh_obj(
        f"{prefix}Pad2_SQD_Head",
        bm_h,
        [mats['steel_dark'], mats['pipe_black'], mats['safety_yellow'], mats['floodlight_cyan']],
        arm_obj,
        col,
        location=head_origin_local,
        rotation=(0.0, 0.0, ALPHA),
        smooth=False,
    )

    # --- 2) Pad2_SQD_Head_Latch (cara de acoplamiento exacta en x = dx_front -> R = 4.520 m, Z = 89.20 m) ---
    bm_l = bmesh.new()
    # mat 0 = steel_dark, mat 1 = coupler_silver, mat 2 = safety_yellow
    # Cuello telescópico (x in [0.55, dx_front - 0.14])
    add_box_local(bm_l, 0.5 * (0.55 + dx_front - 0.14), 0.0, 0.0,
                  (dx_front - 0.14) - 0.55, 1.34, 1.04, mat_idx=0)
    # Placa frontal de acoplamiento (cara delantera exactamente en x = dx_front -> R = 4.520 m!)
    plate_thick = 0.12
    add_box_local(bm_l, dx_front - 0.5 * plate_thick - 0.02, 0.0, 0.0,
                  plate_thick, 1.24, 1.08, mat_idx=0)
    # 2 boquillas criogénicas plateadas (AX_SQD_Cryo_Port_1/2, centradas en Z = 89.20 m, y = ±0.38 m)
    # Su plano frontal queda exactamente en x = dx_front (R = 4.520 m, +2.0 cm libre del fuselaje Ø9.00 m!)
    for y_p in (-0.38, +0.38):
        add_cylinder_seg(bm_l, (dx_front - 0.26, y_p, 0.0), (dx_front, y_p, 0.0), 0.19, segs=18, mat_idx=1)
        add_cylinder_seg(bm_l, (dx_front - 0.06, y_p, 0.0), (dx_front, y_p, 0.0), 0.23, segs=18, mat_idx=1)
    # Pinzas / mordazas de enganche superior e inferior + conos de alineación amarillos
    for z_j in (-0.42, +0.42):
        add_box_local(bm_l, dx_front - 0.05, 0.0, z_j, 0.10, 0.42, 0.10, mat_idx=2)
    for y_g in (-0.52, +0.52):
        for z_g in (-0.38, +0.38):
            add_cylinder_seg(bm_l, (dx_front - 0.12, y_g, z_g), (dx_front - 0.005, y_g, z_g), 0.055, segs=10, mat_idx=2)

    latch_obj = finalize_mesh_obj(
        f"{prefix}Pad2_SQD_Head_Latch",
        bm_l,
        [mats['steel_dark'], mats['coupler_silver'], mats['safety_yellow']],
        head_obj,
        col,
        location=(0.0, 0.0, 0.0),
        rotation=(0.0, 0.0, 0.0),
        smooth=False,
    )
    return head_obj, latch_obj


# =============================================================================
# ENSAMBLADO COMPLETO + RIGGING MECÁNICO
# =============================================================================
def build_sqd_arm_assembly(collection, parent_root=None, location=(0.0, 0.0, 0.0), prefix="", root_name=None):
    """
    Construye la jerarquía completa del brazo SQD y aplica el rig mecánico:
      - {root_name} (EMPTY) en `location`
        - {prefix}SQD_Tower_Hinge_Mounts (MESH estacionario en la esquina de la torre)
        - {prefix}Pad2_SQD_Arm (EMPTY giratorio, lock loc, lock rot X/Y, LIMIT_ROTATION LOCAL Z in [-85°, 0°])
          - {prefix}SQD_Hinge_Brackets
          - {prefix}SQD_Main_Truss
          - {prefix}SQD_Inner_White_Cage
          - {prefix}SQD_Dogleg_Truss
          - {prefix}SQD_Walkway_White
          - {prefix}SQD_Railings_White
          - {prefix}SQD_Cryo_Pipes
          - {prefix}SQD_Ejectors
          - {prefix}Pad2_SQD_Head
            - {prefix}Pad2_SQD_Head_Latch
    """
    mats = build_materials()

    if root_name is None:
        root_name = f"{prefix}pad2_sqd_arm_Root"

    sqd_root = bpy.data.objects.new(root_name, None)
    sqd_root.empty_display_type = 'PLAIN_AXES'
    sqd_root.empty_display_size = 1.5
    sqd_root.location = Vector(location)
    collection.objects.link(sqd_root)
    if parent_root is not None:
        sqd_root.parent = parent_root

    # Pivote giratorio
    arm_obj = bpy.data.objects.new(f"{prefix}Pad2_SQD_Arm", None)
    arm_obj.empty_display_type = 'ARROWS'
    arm_obj.empty_display_size = 2.0
    arm_obj.location = (0.0, 0.0, 0.0)
    arm_obj.rotation_euler = (0.0, 0.0, 0.0)
    collection.objects.link(arm_obj)
    arm_obj.parent = sqd_root

    # Rig mecánico estricto: solo gira en Z local [-85°, 0°]
    arm_obj.lock_location = (True, True, True)
    arm_obj.lock_rotation = (True, True, False)
    arm_obj.lock_scale = (True, True, True)

    con = arm_obj.constraints.new(type='LIMIT_ROTATION')
    con.name = "Limit_SQD_Swing_Z"
    con.owner_space = 'LOCAL'
    con.use_transform_limit = True
    con.use_limit_x = True
    con.min_x = 0.0
    con.max_x = 0.0
    con.use_limit_y = True
    con.min_y = 0.0
    con.max_y = 0.0
    con.use_limit_z = True
    con.min_z = math.radians(-85.0)
    con.max_z = 0.0

    # Construir mallas
    build_tower_hinge_mounts(prefix, mats, sqd_root, collection)
    build_hinge_brackets(prefix, mats, arm_obj, collection)
    build_main_truss(prefix, mats, arm_obj, collection)
    build_inner_white_cage(prefix, mats, arm_obj, collection)
    build_dogleg_truss(prefix, mats, arm_obj, collection)
    build_walkway_white(prefix, mats, arm_obj, collection)
    build_railings_white(prefix, mats, arm_obj, collection)
    build_cryo_pipes(prefix, mats, arm_obj, collection)
    build_ejectors(prefix, mats, arm_obj, collection)
    build_sqd_head_and_latch(prefix, mats, arm_obj, collection)

    return sqd_root, arm_obj


def remove_hierarchy(root_obj):
    """Elimina limpiamente un árbol de objetos y sus mallas huérfanas."""
    if root_obj is None:
        return
    objs = list(root_obj.children_recursive) + [root_obj]
    meshes = []
    for o in objs:
        if o.type == 'MESH' and o.data is not None:
            meshes.append(o.data)
        bpy.data.objects.remove(o, do_unlink=True)
    for m in set(meshes):
        if m.users == 0:
            bpy.data.meshes.remove(m)


# =============================================================================
# VERIFICACIÓN BVHTREE DE COLISIONES Y GEOMETRÍA DE ACOPLAMIENTO
# =============================================================================
def _build_world_bvh(obj, z_offset=0.0):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    mat = obj.matrix_world.copy()
    if z_offset != 0.0:
        mat = Matrix.Translation((0.0, 0.0, z_offset)) @ mat
    bmesh.ops.transform(bm, matrix=mat, verts=bm.verts)
    bvh = BVHTree.FromBMesh(bm)
    bm.free()
    return bvh


def verify_sqd_bvhtree(arm_obj, sqd_root, angles_deg=(0.0, -30.0, -60.0, -85.0)):
    """
    Comprueba:
    1) En 0°, alcance exacto y holgura mínima respecto al cilindro Ø9.00 m de Starship V3
       centrado en (31.50, 0.00), y cota Z exacta del cabezal/latch (89.20 m).
    2) En angles_deg (y barrido cada 5°), 0 intersecciones BVHTree con la torre
       (Tower_Columns_4x, Tower_Lattice_Modules, Tower_Wall_Shields, Tower_Interior_Core,
       Tower_Balcony_Railings).
    3) En -85°, recorrido vertical completo de Pad2_Carriage (Z = 35..132 m) totalmente libre.
    """
    tower_names = [
        "Tower_Columns_4x",
        "Tower_Lattice_Modules",
        "Tower_Wall_Shields",
        "Tower_Interior_Core",
        "Tower_Balcony_Railings",
    ]
    tower_bvhs = {}
    for tn in tower_names:
        to = bpy.data.objects.get(tn)
        if to and to.type == 'MESH':
            tower_bvhs[tn] = _build_world_bvh(to)

    sqd_meshes = [o for o in sqd_root.children_recursive if o.type == 'MESH']
    orig_rot_z = arm_obj.rotation_euler.z

    # 1) Verificación de acoplamiento en 0°
    arm_obj.rotation_euler.z = 0.0
    bpy.context.view_layer.update()

    min_r_all = 999.0
    min_r_obj = None
    for o in sqd_meshes:
        for v in o.data.vertices:
            pw = o.matrix_world @ v.co
            r = math.hypot(pw.x - VEH_CENTER.x, pw.y - VEH_CENTER.y)
            if r < min_r_all:
                min_r_all = r
                min_r_obj = o.name

    latch = bpy.data.objects.get("Pad2_SQD_Head_Latch")
    latch_z_mid = None
    latch_min_r = 999.0
    latch_front_pt = None
    if latch:
        pts = [latch.matrix_world @ v.co for v in latch.data.vertices]
        latch_z_mid = 0.5 * (min(p.z for p in pts) + max(p.z for p in pts))
        for p in pts:
            r = math.hypot(p.x - VEH_CENTER.x, p.y - VEH_CENTER.y)
            if r < latch_min_r:
                latch_min_r = r
                latch_front_pt = p

    # 2) Pruebas BVHTree con la torre en todos los ángulos
    tower_results = {}
    for deg in angles_deg:
        arm_obj.rotation_euler.z = math.radians(deg)
        bpy.context.view_layer.update()
        hits = {}
        for o in sqd_meshes:
            sbvh = _build_world_bvh(o)
            for tn, tbvh in tower_bvhs.items():
                ov = sbvh.overlap(tbvh)
                if ov:
                    hits[f"{o.name} x {tn}"] = len(ov)
        tower_results[deg] = hits

    # 3) Prueba BVHTree del recorrido vertical de Pad2_Carriage (Z_carriage = 35..132 m) con SQD en -85°
    arm_obj.rotation_euler.z = math.radians(-85.0)
    bpy.context.view_layer.update()
    sqd_bvhs_retracted = {o.name: _build_world_bvh(o) for o in sqd_meshes}

    carriage = bpy.data.objects.get("Pad2_Carriage")
    carriage_hits = {}
    if carriage:
        car_meshes = [o for o in carriage.children_recursive if o.type == 'MESH']
        cur_car_z = carriage.matrix_world.translation.z  # 108.0
        for test_z in range(35, 133, 5):
            dz = test_z - cur_car_z
            for cm in car_meshes:
                cbvh = _build_world_bvh(cm, z_offset=dz)
                for sname, sbvh in sqd_bvhs_retracted.items():
                    ov = sbvh.overlap(cbvh)
                    if ov:
                        carriage_hits[f"Z={test_z}: {sname} x {cm.name}"] = len(ov)

    # También comprobar carriage en su posición actual (Z=108) con SQD en 0°
    arm_obj.rotation_euler.z = 0.0
    bpy.context.view_layer.update()
    carriage_0deg_hits = {}
    if carriage:
        car_meshes = [o for o in carriage.children_recursive if o.type == 'MESH']
        for o in sqd_meshes:
            sbvh = _build_world_bvh(o)
            for cm in car_meshes:
                cbvh = _build_world_bvh(cm)
                ov = sbvh.overlap(cbvh)
                if ov:
                    carriage_0deg_hits[f"{o.name} x {cm.name}"] = len(ov)

    arm_obj.rotation_euler.z = orig_rot_z
    bpy.context.view_layer.update()

    return {
        "hinge_world": tuple(round(x, 3) for x in HINGE_WORLD),
        "min_r_all": round(min_r_all, 4),
        "min_r_obj": min_r_obj,
        "latch_min_r": round(latch_min_r, 4),
        "latch_z_mid": round(latch_z_mid, 4) if latch_z_mid is not None else None,
        "latch_front_pt": tuple(round(x, 3) for x in latch_front_pt) if latch_front_pt else None,
        "tower_hits": tower_results,
        "carriage_sweep_retracted_hits": carriage_hits,
        "carriage_resting_0deg_hits": carriage_0deg_hits,
    }


# =============================================================================
# PIPELINE DE INSTALACIÓN EN pad2_complex_assembly.blend Y STANDALONE
# =============================================================================
def install_into_complex_assembly():
    """
    Sustituye pad2_sqd_arm_Root (Pad 2) Y pad1_sqd_arm_Root (Pad 1) en el archivo
    pad2_complex_assembly.blend actualmente abierto, y actualiza Socket_SQD_Hinge y
    pad1_Socket_SQD_Hinge a la nueva bisagra trasera-derecha HINGE_WORLD.
    """
    # --- PAD 2 ---
    p2_complex = bpy.data.objects.get("pad2_complex_assembly_Root")
    assert p2_complex is not None, "pad2_complex_assembly_Root no encontrado"

    old_p2 = bpy.data.objects.get("pad2_sqd_arm_Root")
    remove_hierarchy(old_p2)

    col_p2 = bpy.data.collections.get("pad2_sqd_arm")
    if col_p2 is None:
        col_p2 = bpy.data.collections.new("pad2_sqd_arm")
        bpy.context.scene.collection.children.link(col_p2)

    p2_root, p2_arm = build_sqd_arm_assembly(
        collection=col_p2,
        parent_root=p2_complex,
        location=HINGE_WORLD,
        prefix="",
        root_name="pad2_sqd_arm_Root",
    )

    sock2 = bpy.data.objects.get("Socket_SQD_Hinge")
    if sock2 is not None:
        sock2.location = HINGE_WORLD.copy()

    # --- PAD 1 ---
    p1_tower_root = bpy.data.objects.get("pad1_tower_assembly_Root")
    assert p1_tower_root is not None, "pad1_tower_assembly_Root no encontrado"

    old_p1 = bpy.data.objects.get("pad1_sqd_arm_Root")
    remove_hierarchy(old_p1)

    col_p1 = bpy.data.collections.get("pad1_sqd_arm")
    if col_p1 is None:
        col_p1 = bpy.data.collections.new("pad1_sqd_arm")
        bpy.context.scene.collection.children.link(col_p1)

    p1_root, p1_arm = build_sqd_arm_assembly(
        collection=col_p1,
        parent_root=p1_tower_root,
        location=HINGE_WORLD,
        prefix="pad1_",
        root_name="pad1_sqd_arm_Root",
    )

    sock1 = bpy.data.objects.get("pad1_Socket_SQD_Hinge")
    if sock1 is not None:
        sock1.location = HINGE_WORLD.copy()

    bpy.context.view_layer.update()
    return (p2_root, p2_arm), (p1_root, p1_arm)


def build_standalone_file(blend_path, glb_path):
    """Construye pad2_sqd_arm.blend limpio desde cero y exporta pad2_sqd_arm.glb sin descargar addons."""
    import os
    # Limpiar escena actual sin llamar a read_factory_settings (evita desconectar MCP/addons)
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
    for m in list(bpy.data.meshes):
        if m.users == 0:
            bpy.data.meshes.remove(m)
    for mat in list(bpy.data.materials):
        if mat.users == 0:
            bpy.data.materials.remove(mat)

    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0

    col = bpy.data.collections.new("pad2_sqd_arm")
    scene.collection.children.link(col)

    sqd_root, arm_obj = build_sqd_arm_assembly(
        collection=col,
        parent_root=None,
        location=(0.0, 0.0, 0.0),
        prefix="",
        root_name="pad2_sqd_arm_Root",
    )
    bpy.context.view_layer.update()

    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    os.makedirs(os.path.dirname(glb_path), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=glb_path,
        export_format='GLB',
        use_selection=False,
        export_apply=False,
        export_yup=True,
    )
    return sqd_root.name, arm_obj.name


if __name__ == "__main__":
    print("rebuild_pad2_sqd_arm.py cargado correctamente.")
