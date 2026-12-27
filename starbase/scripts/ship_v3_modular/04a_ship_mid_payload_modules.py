# -*- coding: utf-8 -*-
"""
Módulos centrales y de carga útil HERO de Starship Upper Stage Block 3 (V3 — Ship S43 / Vuelos 15–16):
  - SHIP_MOD_04_CX (CX:3, Z = 20.1168 -> 25.6032 m):
      3 anillos uniformes (R12..R14, steel_a), cinturón de soldadura/mini-stringers del Common Dome,
      Common Dome 304L + Y-ring, 1 sumidero central SL (0,0) + 3 sumideros/downcomers RVac con camisa de vacío
      a 30° / 150° / 270° (r = 2.45 m) con bellmouths y crucetas anti-vórtice,
      doble raceway escalonado (78°/102°), puertos QD circulares laterales,
      2 parches térmicos TPS en sotavento medio y escudo térmico continuo (uv_z_offset = Z_CX0).
  - SHIP_MOD_05_FX (FX:4, Z = 25.6032 -> 32.9184 m):
      4 anillos uniformes (R15..R18, steel_a), cinturón de soldadura/mini-stringers del Forward Dome,
      slosh baffle CH4, Forward Dome 304L + Y-ring, puerto central GCH4,
      pasamuros sellados de Header Tanks (LOX (+1.15,-2.10), CH4 (-1.15,-2.10)) con collares en el domo
      llegando exactos a Z_local = 7.3152 m, terminación aerodinámica de los 2 raceways,
      2 toberas cónicas superiores RCS/ullage acampanadas (64°/116°),
      2 nostrils integrados de repostaje orbital + doubler unificado + 4 drogues IDSS + venteo CH4 + antenas planas,
      y escudo térmico continuo (uv_z_offset = Z_FX0).
  - SHIP_MOD_06_PL (PL:3, Z = 32.9184 -> 38.4048 m):
      3 anillos uniformes (R19..R21, steel_a) con recorte PEZ de esquinas redondeadas (56°..124°, Z=1.35..2.45 m)
      y normales cilíndricas limpias, soldadura R19-R20 interrumpida en la ranura PEZ,
      collar doblador redondeado PL_PEZ_Slot_Doubler con tornillería perimetral,
      puerta PEZ retráctil en 2 fases hacia el interior (PL_PEZ_Door_Pivot/Panel + rieles curvos PL_PEZ_Rail_L/R
      + carros/actuadores, max_Y_door < 4.500 m, sin logo 'X'),
      dispensador reticulado PL_PEZ_Dispenser_Root + 26 satélites Starlink V3 detallados (PL_Starlink_V3_Sat_01..26),
      bajantes continuas de Header Tanks (LOX (+1.15,-2.10), CH4 (-1.15,-2.10)) 0.0 -> 5.4864 m,
      COPVs auxiliares, 2 venteos dorsales y escudo térmico continuo (uv_z_offset = Z_PL0).
"""
import importlib.util
import math
import sys
from pathlib import Path
import bpy
import bmesh
from mathutils import Vector, Matrix

try:
    import _ship_common as sc
except ImportError:
    _COMMON_PATH = Path(__file__).resolve().parent / "02_ship_common_materials.py"
    _SPEC = importlib.util.spec_from_file_location("_ship_common", str(_COMMON_PATH))
    if _SPEC is None or _SPEC.loader is None:
        raise ImportError(f"No se pudo cargar 02_ship_common_materials.py desde {_COMMON_PATH}")
    sc = importlib.util.module_from_spec(_SPEC)
    sys.modules["_ship_common"] = sc
    _SPEC.loader.exec_module(sc)


# Orientación angular Block 3 / V3 (verificada en Imagen 2 y SCOPE M2/M3/M4):
#   RVac & 3 downcomers laterales: 30°, 150°, 270°
#   SL: 90°, 210°, 330°
RVAC_DEGS = (30.0, 150.0, 270.0)
SL_DEGS = (90.0, 210.0, 330.0)
R_RVAC_DOWNCOMER = 2.45

# Coordenadas XY unificadas de bajantes Header Tanks (FX <-> PL <-> NC)
HEADER_LOX_XY = (1.15, -2.10)
HEADER_CH4_XY = (-1.15, -2.10)


# ------------------------------------------------------------------ HELPERS INTERNOS DE GEOMETRÍA

def _make_anti_vortex_cruceta(
    name: str,
    cx: float,
    cy: float,
    z0: float,
    z1: float,
    r_inner: float,
    r_outer: float,
    thick: float,
    mat,
    coll,
    parent,
):
    """Cruceta anti-vórtice de 4 álabes radiales dentro de la boca de succión del sumidero."""
    bm = bmesh.new()
    zm = 0.5 * (z0 + z1)
    h = max(0.02, z1 - z0)
    span = max(0.03, r_outer - r_inner)
    r_mid = 0.5 * (r_inner + r_outer)
    for k in range(4):
        ang = k * (math.pi * 0.5)
        M = (
            Matrix.Translation((cx + r_mid * math.cos(ang), cy + r_mid * math.sin(ang), zm))
            @ Matrix.Rotation(ang, 4, 'Z')
            @ Matrix.Diagonal((span, thick, h, 1.0))
        )
        bmesh.ops.create_cube(bm, size=1.0, matrix=M)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return sc.link_mesh(name, bm, mat, coll, parent, smooth=False, auto_uv='BOX', uv_scale=0.5)


def _make_partial_weld_band(
    name: str,
    z: float,
    ang_start_deg: float,
    ang_end_deg: float,
    r: float = sc.R_OUT + 0.005,
    thickness: float = 0.020,
    width_r: float = 0.010,
    n_seg: int = 84,
    mat=None,
    coll=None,
    parent=None,
):
    """Cordón circunferencial de soldadura abierto (para no cruzar la ranura PEZ)."""
    bm = bmesh.new()
    za, zb = z - thickness * 0.5, z + thickness * 0.5
    ri = r - width_r
    a_start = math.radians(ang_start_deg)
    a_end = math.radians(ang_end_deg)
    for i in range(n_seg):
        a0 = a_start + (a_end - a_start) * (i / n_seg)
        a1 = a_start + (a_end - a_start) * ((i + 1) / n_seg)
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
        bm.faces.new((vi1, vi0, vi3, vi2))
        bm.faces.new((vo0, vi0, vi1, vo1))
        bm.faces.new((vo3, vo2, vi2, vi3))
        if i == 0:
            bm.faces.new((vi0, vo0, vo3, vi3))
        if i == n_seg - 1:
            bm.faces.new((vo1, vi1, vi2, vo2))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    sc.apply_cylindrical_uv(bm, radius_ref=r)
    return sc.link_mesh(name, bm, mat, coll, parent, smooth=True, auto_uv=None)


def _make_profiled_raceway(
    name: str,
    ang_deg: float,
    stations,
    mat_body,
    mat_flange,
    coll,
    parent,
    flange_zs=(),
    cap_top: bool = False,
):
    """Carenado longitudinal trapezoidal perfilado en varias estaciones (z, width, depth) + bridas."""
    rot_m = Matrix.Rotation(math.radians(ang_deg), 4, 'Z')
    bm = bmesh.new()
    rings = []
    for zv, width, depth in stations:
        hw_base = width * 0.52
        hw_top = width * 0.35
        prof = [
            (sc.R_OUT - 0.02, -hw_base),
            (sc.R_OUT + depth, -hw_top),
            (sc.R_OUT + depth,  hw_top),
            (sc.R_OUT - 0.02,  hw_base),
        ]
        rings.append([bm.verts.new(rot_m @ Vector((x, y, zv))) for x, y in prof])

    if cap_top:
        z_last, w_last, d_last = stations[-1]
        for k in range(1, 5):
            t = k / 4.0
            smooth_t = math.sin(t * math.pi * 0.5)
            z_c = z_last + 0.40 * smooth_t
            scale_xy = max(0.05, math.cos(t * math.pi * 0.5))
            hw_b = w_last * 0.52 * scale_xy
            hw_t = w_last * 0.35 * scale_xy
            d_c = max(0.004, d_last * scale_xy)
            prof = [
                (sc.R_OUT - 0.02, -hw_b),
                (sc.R_OUT + d_c, -hw_t),
                (sc.R_OUT + d_c,  hw_t),
                (sc.R_OUT - 0.02,  hw_b),
            ]
            rings.append([bm.verts.new(rot_m @ Vector((x, y, z_c))) for x, y in prof])

    for iz in range(len(rings) - 1):
        for j in range(4):
            jn = (j + 1) % 4
            bm.faces.new((rings[iz][j], rings[iz][jn], rings[iz + 1][jn], rings[iz + 1][j]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])

    # Bridas de sujeción transversales
    uv_l = bm.loops.layers.uv.verify()
    for f in bm.faces:
        f.material_index = 0
    for zf in flange_zs:
        # Interpolar ancho/profundidad en zf
        w_f, d_f = stations[0][1], stations[0][2]
        for idx in range(len(stations) - 1):
            z_a, w_a, d_a = stations[idx]
            z_b, w_b, d_b = stations[idx + 1]
            if z_a <= zf <= z_b and abs(z_b - z_a) > 1e-6:
                u = (zf - z_a) / (z_b - z_a)
                w_f = w_a + (w_b - w_a) * u
                d_f = d_a + (d_b - d_a) * u
                break
            elif zf > z_b:
                w_f, d_f = w_b, d_b
        M_fl = (
            rot_m
            @ Matrix.Translation((sc.R_OUT + d_f * 0.45, 0.0, zf))
            @ Matrix.Diagonal((d_f + 0.04, w_f * 1.12, 0.045, 1.0))
        )
        ret = bmesh.ops.create_cube(bm, size=1.0, matrix=M_fl)
        for v in ret["verts"]:
            for f in v.link_faces:
                f.material_index = 1

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    sc.apply_box_uv(bm, scale=1.0)
    mats_list = [mat_body] if mat_flange is None or mat_flange is mat_body else [mat_body, mat_flange]
    return sc.link_mesh(name, bm, mats_list, coll, parent, smooth=True, sharp_angle_deg=32.0, auto_uv=None)


def _make_curved_hull_patch(
    name: str,
    ang_start_deg: float,
    ang_end_deg: float,
    z0: float,
    z1: float,
    r_in: float,
    r_out: float,
    uv_z_offset: float,
    mat,
    coll,
    parent,
    n_arc: int = 16,
    n_z: int = 10,
    center_uv_at_windward: bool = False,
):
    """Parche o placa curva ceñida al cilindro exterior 304L con UV cilíndrico métrico."""
    bm = bmesh.new()
    a0 = math.radians(ang_start_deg)
    a1 = math.radians(ang_end_deg)
    vo_grid = []
    vi_grid = []
    for iz in range(n_z + 1):
        zv = z0 + (z1 - z0) * (iz / n_z)
        ro_row, ri_row = [], []
        for ia in range(n_arc + 1):
            ang = a0 + (a1 - a0) * (ia / n_arc)
            c, s = math.cos(ang), math.sin(ang)
            ro_row.append(bm.verts.new((r_out * c, r_out * s, zv)))
            ri_row.append(bm.verts.new((r_in * c, r_in * s, zv)))
        vo_grid.append(ro_row)
        vi_grid.append(ri_row)

    for iz in range(n_z):
        for ia in range(n_arc):
            bm.faces.new((vo_grid[iz][ia], vo_grid[iz][ia + 1], vo_grid[iz + 1][ia + 1], vo_grid[iz + 1][ia]))
            bm.faces.new((vi_grid[iz][ia + 1], vi_grid[iz][ia], vi_grid[iz + 1][ia], vi_grid[iz + 1][ia + 1]))

    for ia in range(n_arc):
        bm.faces.new((vo_grid[0][ia], vi_grid[0][ia], vi_grid[0][ia + 1], vo_grid[0][ia + 1]))
        bm.faces.new((vo_grid[-1][ia + 1], vi_grid[-1][ia + 1], vi_grid[-1][ia], vo_grid[-1][ia]))
    for iz in range(n_z):
        bm.faces.new((vo_grid[iz + 1][0], vi_grid[iz + 1][0], vi_grid[iz][0], vo_grid[iz][0]))
        bm.faces.new((vo_grid[iz][-1], vi_grid[iz][-1], vi_grid[iz + 1][-1], vo_grid[iz + 1][-1]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    sc.apply_cylindrical_uv(
        bm,
        tile_scale_u=1.0,
        tile_scale_v=1.0,
        radius_ref=r_out,
        z_offset=uv_z_offset,
        center_at_windward=center_uv_at_windward,
    )
    return sc.link_mesh(name, bm, mat, coll, parent, smooth=True, sharp_angle_deg=28.0, auto_uv=None)


def _make_side_qd_port(name: str, deg: float, z_loc: float, r_outer: float, r_inner: float, mats: dict, coll, parent):
    """Puerto circular QD lateral integrado al barril 304L."""
    rad = math.radians(deg)
    rot_m = Matrix.Rotation(rad, 4, 'Z')
    bm = bmesh.new()
    m_ring = (
        rot_m
        @ Matrix.Translation((sc.R_OUT + 0.014, 0.0, z_loc))
        @ Matrix.Rotation(math.radians(90.0), 4, 'Y')
    )
    ret_outer = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=28,
        radius1=r_outer, radius2=r_outer * 0.88, depth=0.052, matrix=m_ring,
    )
    for v in ret_outer["verts"]:
        for f in v.link_faces:
            f.material_index = 0

    m_core = (
        rot_m
        @ Matrix.Translation((sc.R_OUT + 0.022, 0.0, z_loc))
        @ Matrix.Rotation(math.radians(90.0), 4, 'Y')
    )
    ret_inner = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=24,
        radius1=r_inner, radius2=r_inner * 0.84, depth=0.048, matrix=m_core,
    )
    for v in ret_inner["verts"]:
        for f in v.link_faces:
            f.material_index = 1

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    sc.apply_box_uv(bm, scale=0.5)
    return sc.link_mesh(name, bm, [mats["sqd"], mats["dark_mech"]], coll, parent, smooth=True, sharp_angle_deg=28.0, auto_uv=None)


def _build_dorsal_transfer_nostril(name: str, deg: float, z_loc: float, mats: dict, coll, parent):
    """Boca dorsal ('nostril') de transferencia criogénica orbital Ship-to-Ship de perfil bajo."""
    rad = math.radians(deg)
    rot_m = Matrix.Rotation(rad, 4, 'Z')
    bm = bmesh.new()
    M_ring = (
        rot_m
        @ Matrix.Translation((sc.R_OUT + 0.015, 0.0, z_loc))
        @ Matrix.Rotation(math.radians(90.0), 4, 'Y')
        @ Matrix.Diagonal((1.30, 0.92, 1.0, 1.0))
    )
    ret_ring = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=28,
        radius1=0.26, radius2=0.22, depth=0.055, matrix=M_ring,
    )
    for v in ret_ring["verts"]:
        for f in v.link_faces:
            f.material_index = 0

    M_qd = (
        rot_m
        @ Matrix.Translation((sc.R_OUT + 0.025, 0.0, z_loc))
        @ Matrix.Rotation(math.radians(90.0), 4, 'Y')
        @ Matrix.Diagonal((1.22, 0.86, 1.0, 1.0))
    )
    ret_qd = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=22,
        radius1=0.14, radius2=0.11, depth=0.042, matrix=M_qd,
    )
    for v in ret_qd["verts"]:
        for f in v.link_faces:
            f.material_index = 1

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    sc.apply_box_uv(bm, scale=0.5)
    return sc.link_mesh(name, bm, [mats["sqd"], mats["dark_mech"]], coll, parent, smooth=True, sharp_angle_deg=26.0, auto_uv=None)


def _build_upper_conical_rcs_pod(name: str, deg: float, z_loc: float, side_sign: float, mats: dict, coll, parent):
    """Tobera cónica acampanada RCS/ullage superior (64° R / 116° L) orientada hacia abajo y afuera."""
    rad = math.radians(deg)
    rot_z = Matrix.Rotation(rad, 4, 'Z')
    # Vector radial hacia afuera en ángulo deg, inclinado ~40° hacia -Z y ~20° hacia afuera tangencialmente
    # En marco local del pod (X = radial afuera, Y = tangencial CCW, Z = +Z):
    # Queremos la boca apuntando hacia (-Z 40°, radial +X, tangencial -side_sign*20°)
    bm = bmesh.new()

    # 1. Silla de montaje aerodinámica pegada al casco
    saddle_m = (
        rot_z
        @ Matrix.Translation((sc.R_OUT + 0.03, 0.0, z_loc + 0.14))
        @ Matrix.Diagonal((0.18, 0.34, 0.48, 1.0))
    )
    ret_sad = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=16,
        radius1=0.50, radius2=0.22, depth=1.0, matrix=saddle_m,
    )
    for v in ret_sad["verts"]:
        for f in v.link_faces:
            f.material_index = 0

    # 2. Carenado cónico acampanado hueco
    # Dirección local de empuje de salida de la campana:
    # +X radial (0.45), tangencial outward (-side_sign * 0.28), abajo (-0.85)
    dir_local = Vector((0.46, -side_sign * 0.28, -0.84)).normalized()
    q_aim = Vector((0.0, 0.0, 1.0)).rotation_difference(dir_local)
    pod_origin = Vector((sc.R_OUT + 0.07, 0.0, z_loc + 0.05))
    pod_xform = rot_z @ Matrix.Translation(pod_origin) @ q_aim.to_matrix().to_4x4()

    n_seg = 28
    # Perfil (s_o, s_i, r_o, r_i) desde raíz cerrada hasta boca acampanada
    # s_i > s_o en la fila 0 evita bordes no-manifold de 3 caras entre f_back, f_throat y la pared interior
    prof = [
        (0.00, 0.03, 0.15, 0.045),
        (0.18, 0.18, 0.17, 0.08),
        (0.40, 0.40, 0.23, 0.16),
        (0.62, 0.62, 0.28, 0.235),
    ]
    rings_o, rings_i = [], []
    for s_o, s_i, r_o, r_i in prof:
        ro_row, ri_row = [], []
        for j in range(n_seg):
            ang = 2.0 * math.pi * j / n_seg
            ca, sa = math.cos(ang), math.sin(ang)
            ro_row.append(bm.verts.new(pod_xform @ Vector((r_o * ca, r_o * sa, s_o))))
            ri_row.append(bm.verts.new(pod_xform @ Vector((r_i * ca, r_i * sa, s_i))))
        rings_o.append(ro_row)
        rings_i.append(ri_row)

    for ir in range(len(prof) - 1):
        for j in range(n_seg):
            jn = (j + 1) % n_seg
            fo = bm.faces.new((rings_o[ir][j], rings_o[ir][jn], rings_o[ir + 1][jn], rings_o[ir + 1][j]))
            fo.material_index = 0
            fi = bm.faces.new((rings_i[ir][jn], rings_i[ir][j], rings_i[ir + 1][j], rings_i[ir + 1][jn]))
            fi.material_index = 1

    # Tapa trasera sólida de la carcasa exterior, labio de salida y fondo oscuro de garganta (100% manifold)
    f_back = bm.faces.new(rings_o[0][::-1])
    f_back.material_index = 0
    for j in range(n_seg):
        jn = (j + 1) % n_seg
        f_lip = bm.faces.new((rings_o[-1][j], rings_o[-1][jn], rings_i[-1][jn], rings_i[-1][j]))
        f_lip.material_index = 0
    f_throat = bm.faces.new(rings_i[0])
    f_throat.material_index = 1

    # Orejeta inferior de refuerzo estructural
    m_lug = rot_z @ Matrix.Translation((sc.R_OUT + 0.04, 0.0, z_loc - 0.30)) @ Matrix.Diagonal((0.10, 0.08, 0.24, 1.0))
    ret_lug = bmesh.ops.create_cube(bm, size=1.0, matrix=m_lug)
    for v in ret_lug["verts"]:
        for f in v.link_faces:
            f.material_index = 0

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    sc.apply_box_uv(bm, scale=0.5)
    return sc.link_mesh(name, bm, [mats["raceway"], mats["dark_mech"]], coll, parent, smooth=True, sharp_angle_deg=32.0, auto_uv=None)


def _rounded_rect_loop_uz(u0: float, u1: float, z0: float, z1: float, rc: float, n_u: int, n_z: int, n_c: int):
    """Devuelve lista CCW ordenada de puntos (u, z) en el perímetro de un rectángulo redondeado."""
    pts = []
    # Bottom edge: (u0+rc, z0) -> (u1-rc, z0)
    for k in range(n_u):
        pts.append((u0 + rc + (u1 - u0 - 2.0 * rc) * (k / n_u), z0))
    # BR corner: -pi/2 -> 0
    for k in range(n_c):
        a = -0.5 * math.pi + 0.5 * math.pi * (k / n_c)
        pts.append((u1 - rc + rc * math.cos(a), z0 + rc + rc * math.sin(a)))
    # Right edge: (u1, z0+rc) -> (u1, z1-rc)
    for k in range(n_z):
        pts.append((u1, z0 + rc + (z1 - z0 - 2.0 * rc) * (k / n_z)))
    # TR corner: 0 -> pi/2
    for k in range(n_c):
        a = 0.0 + 0.5 * math.pi * (k / n_c)
        pts.append((u1 - rc + rc * math.cos(a), z1 - rc + rc * math.sin(a)))
    # Top edge: (u1-rc, z1) -> (u0+rc, z1)
    for k in range(n_u):
        pts.append((u1 - rc - (u1 - u0 - 2.0 * rc) * (k / n_u), z1))
    # TL corner: pi/2 -> pi
    for k in range(n_c):
        a = 0.5 * math.pi + 0.5 * math.pi * (k / n_c)
        pts.append((u0 + rc + rc * math.cos(a), z1 - rc + rc * math.sin(a)))
    # Left edge: (u0, z1-rc) -> (u0, z0+rc)
    for k in range(n_z):
        pts.append((u0, z1 - rc - (z1 - z0 - 2.0 * rc) * (k / n_z)))
    # BL corner: pi -> 3pi/2
    for k in range(n_c):
        a = math.pi + 0.5 * math.pi * (k / n_c)
        pts.append((u0 + rc + rc * math.cos(a), z0 + rc + rc * math.sin(a)))
    return pts


def _build_pez_slot_doubler(mats: dict, coll, parent):
    """Collar doblador redondeado PL_PEZ_Slot_Doubler en el perímetro PEZ + tornillería."""
    r_in = 4.499
    r_out = 4.513
    r_ref = sc.R_OUT
    p_in = _rounded_rect_loop_uz(
        math.radians(56.4) * r_ref, math.radians(123.6) * r_ref, 1.36, 2.44, 0.23,
        n_u=24, n_z=6, n_c=8,
    )
    p_out = _rounded_rect_loop_uz(
        math.radians(54.2) * r_ref, math.radians(125.8) * r_ref, 1.21, 2.59, 0.38,
        n_u=24, n_z=6, n_c=8,
    )
    n_pts = len(p_in)
    bm = bmesh.new()
    lay_zone = bm.faces.layers.int.new("surf_zone")
    vo_out, vo_in, vi_out, vi_in = [], [], [], []
    for (ui, zi), (uo, zo) in zip(p_in, p_out):
        ai, ao = ui / r_ref, uo / r_ref
        ci, si = math.cos(ai), math.sin(ai)
        co, so = math.cos(ao), math.sin(ao)
        vo_in.append(bm.verts.new((r_out * ci, r_out * si, zi)))
        vo_out.append(bm.verts.new((r_out * co, r_out * so, zo)))
        vi_in.append(bm.verts.new((r_in * ci, r_in * si, zi)))
        vi_out.append(bm.verts.new((r_in * co, r_in * so, zo)))

    for k in range(n_pts):
        kn = (k + 1) % n_pts
        # Cara exterior (zone 1)
        fo = bm.faces.new((vo_in[k], vo_out[k], vo_out[kn], vo_in[kn]))
        fo.material_index = 0
        fo[lay_zone] = 1
        # Cara interior (zone 2)
        fi = bm.faces.new((vi_out[k], vi_in[k], vi_in[kn], vi_out[kn]))
        fi.material_index = 0
        fi[lay_zone] = 2
        # Borde interior (apertura PEZ, zone 3)
        f_ap = bm.faces.new((vi_in[k], vo_in[k], vo_in[kn], vi_in[kn]))
        f_ap.material_index = 0
        f_ap[lay_zone] = 3
        # Borde exterior (zone 3)
        f_per = bm.faces.new((vo_out[k], vi_out[k], vi_out[kn], vo_out[kn]))
        f_per.material_index = 0
        f_per[lay_zone] = 3

    # ~56 cabezas de tornillería perimetrales a lo largo de la línea media del collar
    step = max(1, n_pts // 56)
    for k in range(0, n_pts, step):
        ui, zi = p_in[k]
        uo, zo = p_out[k]
        um = 0.5 * (ui + uo)
        zm = 0.5 * (zi + zo)
        am = um / r_ref
        rot_m = Matrix.Rotation(am, 4, 'Z')
        m_bolt = (
            rot_m
            @ Matrix.Translation((r_out + 0.002, 0.0, zm))
            @ Matrix.Rotation(math.radians(90.0), 4, 'Y')
        )
        ret_b = bmesh.ops.create_cone(
            bm, cap_ends=True, cap_tris=False, segments=8,
            radius1=0.014, radius2=0.011, depth=0.008, matrix=m_bolt,
        )
        for v in ret_b["verts"]:
            for f in v.link_faces:
                f.material_index = 1
                f[lay_zone] = 4

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    sc.apply_box_uv(bm, scale=0.5)
    ob = sc.link_mesh(
        "PL_PEZ_Slot_Doubler",
        bm,
        [mats["dark_mech"], mats["stringer"]],
        coll,
        parent,
        smooth=True,
        sharp_angle_deg=None,
        auto_uv=None,
    )
    me = ob.data
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    zone_attr = me.attributes.get("surf_zone")
    if zone_attr is not None:
        zones = [zone_attr.data[p.index].value for p in me.polygons]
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
                else:
                    loop_norms[li] = pn
        me.normals_split_custom_set(loop_norms)
        me.attributes.remove(zone_attr)
        me.update()
    return ob


def _build_pez_door_panel(mats: dict, coll, pez_pivot):
    """Puerta PEZ curva de esquinas redondeadas (57°..123°, Z=1.36..2.44 m, r=4.438..4.498 m)
    con normales cilíndricas analíticas sin pinzamientos + costillas internas + orejetas laterales."""
    r_in = 4.438
    r_out = 4.498
    r_ref = sc.R_OUT
    a0 = math.radians(57.0)
    a1 = math.radians(123.0)
    u0, u1 = a0 * r_ref, a1 * r_ref
    z0, z1 = 1.36, 2.44
    rc = 0.23
    m = 6
    n_u_mid = 24
    n_z_mid = 6

    def lin(va, vb, steps):
        return [va + (vb - va) * (k / steps) for k in range(steps + 1)]

    u_L = lin(u0, u0 + rc, m)
    u_M = lin(u0 + rc, u1 - rc, n_u_mid)
    u_R = lin(u1 - rc, u1, m)
    u_all = u_L[:-1] + u_M[:-1] + u_R

    z_B = lin(z0, z0 + rc, m)
    z_M = lin(z0 + rc, z1 - rc, n_z_mid)
    z_T = lin(z1 - rc, z1, m)
    z_all = z_B[:-1] + z_M[:-1] + z_T

    iu_lrc = m
    iu_rrc = m + n_u_mid
    iu_max = iu_rrc + m
    iz_brc = m
    iz_trc = m + n_z_mid
    iz_max = iz_trc + m

    polys_2d = []
    # Celdas de rejilla dentro del rectángulo [u0..u1] x [z0..z1], saltando las 4 cajas de esquina
    for iz in range(iz_max):
        za, zb = z_all[iz], z_all[iz + 1]
        in_bot = iz < iz_brc
        in_top = iz >= iz_trc
        for iu in range(iu_max):
            ua, ub = u_all[iu], u_all[iu + 1]
            in_left = iu < iu_lrc
            in_right = iu >= iu_rrc
            if (in_bot or in_top) and (in_left or in_right):
                continue
            polys_2d.append([(ua, za), (ub, za), (ub, zb), (ua, zb)])

    # 4 cuartos de disco en las esquinas redondeadas emparejando 1-a-1 los vértices interiores
    # BL: de (u0, z0+rc) por (u0+rc, z0+rc) hasta (u0+rc, z0)
    l_bl = [(u_L[k], z0 + rc) for k in range(m + 1)] + [(u0 + rc, z_B[m - k]) for k in range(1, m + 1)]
    a_bl = [(u0 + rc + rc * math.cos(math.pi + 0.5 * math.pi * k / (2 * m)),
             z0 + rc + rc * math.sin(math.pi + 0.5 * math.pi * k / (2 * m))) for k in range(2 * m + 1)]

    # BR: de (u1-rc, z0) por (u1-rc, z0+rc) hasta (u1, z0+rc)
    l_br = [(u1 - rc, z_B[k]) for k in range(m + 1)] + [(u_R[k], z0 + rc) for k in range(1, m + 1)]
    a_br = [(u1 - rc + rc * math.cos(1.5 * math.pi + 0.5 * math.pi * k / (2 * m)),
             z0 + rc + rc * math.sin(1.5 * math.pi + 0.5 * math.pi * k / (2 * m))) for k in range(2 * m + 1)]

    # TR: de (u1, z1-rc) por (u1-rc, z1-rc) hasta (u1-rc, z1)
    l_tr = [(u_R[m - k], z1 - rc) for k in range(m + 1)] + [(u1 - rc, z_T[k]) for k in range(1, m + 1)]
    a_tr = [(u1 - rc + rc * math.cos(0.0 + 0.5 * math.pi * k / (2 * m)),
             z1 - rc + rc * math.sin(0.0 + 0.5 * math.pi * k / (2 * m))) for k in range(2 * m + 1)]

    # TL: de (u0+rc, z1) por (u0+rc, z1-rc) hasta (u0, z1-rc)
    l_tl = [(u0 + rc, z_T[m - k]) for k in range(m + 1)] + [(u_L[m - k], z1 - rc) for k in range(1, m + 1)]
    a_tl = [(u0 + rc + rc * math.cos(0.5 * math.pi + 0.5 * math.pi * k / (2 * m)),
             z1 - rc + rc * math.sin(0.5 * math.pi + 0.5 * math.pi * k / (2 * m))) for k in range(2 * m + 1)]

    for l_pts, a_pts in ((l_bl, a_bl), (l_br, a_br), (l_tr, a_tr), (l_tl, a_tl)):
        for k in range(2 * m):
            if k == 0:
                polys_2d.append([l_pts[0], a_pts[1], l_pts[1]])
            elif k == 2 * m - 1:
                polys_2d.append([l_pts[k], a_pts[k], a_pts[k + 1]])
            else:
                polys_2d.append([l_pts[k], a_pts[k], a_pts[k + 1], l_pts[k + 1]])

    bm = bmesh.new()
    lay_zone = bm.faces.layers.int.new("surf_zone")
    v_out_map, v_in_map = {}, {}
    edge_counts = {}
    clipped_polys = []

    def key2d(pt):
        return (round(pt[0], 6), round(pt[1], 6))

    # Pivote situado en (0.0, sc.R_OUT, 1.90) en espacio local PL
    z_piv = 1.90

    def get_pair(k, pt):
        if k not in v_out_map:
            ang = pt[0] / r_ref
            ca, sa = math.cos(ang), math.sin(ang)
            zv = pt[1] - z_piv
            v_out_map[k] = bm.verts.new((r_out * ca, r_out * sa - sc.R_OUT, zv))
            v_in_map[k] = bm.verts.new((r_in * ca, r_in * sa - sc.R_OUT, zv))
        return v_out_map[k], v_in_map[k]

    for poly in polys_2d:
        keys = []
        for pt in poly:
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

    for keys in clipped_polys:
        f_o = bm.faces.new([v_out_map[k] for k in keys])
        f_o[lay_zone] = 1
        f_o.material_index = 0
        f_i = bm.faces.new([v_in_map[k] for k in reversed(keys)])
        f_i[lay_zone] = 2
        f_i.material_index = 0

    for keys in clipped_polys:
        n_k = len(keys)
        for idx in range(n_k):
            ka, kb = keys[idx], keys[(idx + 1) % n_k]
            ek = (ka, kb) if ka < kb else (kb, ka)
            if edge_counts.get(ek, 0) == 1:
                f_rim = bm.faces.new((v_out_map[ka], v_in_map[ka], v_in_map[kb], v_out_map[kb]))
                f_rim[lay_zone] = 3
                f_rim.material_index = 0

    # Costillas internas de refuerzo (r = 4.405..4.438, 58°..122°, Z_PL = 1.44..2.36 m)
    def add_rib_box(bm_t, r0_rib, r1_rib, deg0, deg1, zb0, zb1, n_seg_rib=12):
        ra0, ra1 = math.radians(deg0), math.radians(deg1)
        vo_b, vo_t, vi_b, vi_t = [], [], [], []
        for s_i in range(n_seg_rib + 1):
            ang = ra0 + (ra1 - ra0) * (s_i / n_seg_rib)
            c, s = math.cos(ang), math.sin(ang)
            vo_b.append(bm_t.verts.new((r1_rib * c, r1_rib * s - sc.R_OUT, zb0 - z_piv)))
            vo_t.append(bm_t.verts.new((r1_rib * c, r1_rib * s - sc.R_OUT, zb1 - z_piv)))
            vi_b.append(bm_t.verts.new((r0_rib * c, r0_rib * s - sc.R_OUT, zb0 - z_piv)))
            vi_t.append(bm_t.verts.new((r0_rib * c, r0_rib * s - sc.R_OUT, zb1 - z_piv)))
        new_fs = []
        for s_i in range(n_seg_rib):
            new_fs.append(bm_t.faces.new((vo_b[s_i], vo_b[s_i + 1], vo_t[s_i + 1], vo_t[s_i])))
            new_fs.append(bm_t.faces.new((vi_b[s_i + 1], vi_b[s_i], vi_t[s_i], vi_t[s_i + 1])))
            new_fs.append(bm_t.faces.new((vo_b[s_i], vi_b[s_i], vi_b[s_i + 1], vo_b[s_i + 1])))
            new_fs.append(bm_t.faces.new((vo_t[s_i + 1], vi_t[s_i + 1], vi_t[s_i], vo_t[s_i])))
        new_fs.append(bm_t.faces.new((vo_t[0], vi_t[0], vi_b[0], vo_b[0])))
        new_fs.append(bm_t.faces.new((vo_b[-1], vi_b[-1], vi_t[-1], vo_t[-1])))
        for f in new_fs:
            f[lay_zone] = 4
            f.material_index = 1

    # 3 costillas horizontales internas
    for z_r in (1.50, 1.90, 2.30):
        add_rib_box(bm, 4.405, 4.438, 59.0, 121.0, z_r - 0.025, z_r + 0.025, n_seg_rib=16)
    # 5 costillas verticales internas
    for deg_r in (62.0, 76.0, 90.0, 104.0, 118.0):
        add_rib_box(bm, 4.405, 4.438, deg_r - 0.35, deg_r + 0.35, 1.46, 2.34, n_seg_rib=2)

    # 2 orejetas laterales internas de enlace hacia los vástagos telescópicos (Y_lug = 3.64 m, |X|<=2.495 -> r <= 4.430 < R_IN)
    for sx in (-1.0, 1.0):
        m_lug = Matrix.Translation((sx * 2.44, 3.64775 - sc.R_OUT, 0.0)) @ Matrix.Diagonal((0.11, 0.0245, 0.20, 1.0))
        ret_l = bmesh.ops.create_cube(bm, size=1.0, matrix=m_lug)
        for v in ret_l["verts"]:
            for f in v.link_faces:
                f[lay_zone] = 4
                f.material_index = 1
        # Brazo gusset interno conectando la orejeta con el borde interior de la puerta (58°, r~4.42 m)
        p_door = Vector((sx * 2.34, 3.74 - sc.R_OUT, 0.0))
        p_lug = Vector((sx * 2.42, 3.655 - sc.R_OUT, 0.0))
        dv_g = p_lug - p_door
        q_g = Vector((0.0, 0.0, 1.0)).rotation_difference(dv_g.normalized())
        m_gus = Matrix.Translation(0.5 * (p_door + p_lug)) @ q_g.to_matrix().to_4x4() @ Matrix.Diagonal((0.06, 0.04, dv_g.length + 0.02, 1.0))
        ret_g = bmesh.ops.create_cube(bm, size=1.0, matrix=m_gus)
        for v in ret_g["verts"]:
            for f in v.link_faces:
                f[lay_zone] = 4
                f.material_index = 1

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    # UVs cilíndricos (desplazando temporalmente +R_OUT en Y para proyectar desde eje cilindro)
    uv_l = bm.loops.layers.uv.verify()
    for f in bm.faces:
        if f[lay_zone] in (1, 2):
            for lp in f.loops:
                co = lp.vert.co
                ang = math.atan2(co.y + sc.R_OUT, co.x)
                lp[uv_l].uv = (ang * r_out, co.z + z_piv)
        else:
            sc._assign_face_box_uv(f, uv_l, scale=0.5)

    ob = sc.link_mesh(
        "PL_PEZ_Door_Panel",
        bm,
        [mats["steel_a"], mats["dark_mech"]],
        coll,
        pez_pivot,
        smooth=True,
        sharp_angle_deg=None,
        auto_uv=None,
    )
    me = ob.data
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    zone_attr = me.attributes.get("surf_zone")
    if zone_attr is not None:
        zones = [zone_attr.data[p.index].value for p in me.polygons]
        vert_z3_polys = {}
        for p in me.polygons:
            if zones[p.index] == 3:
                for vi in p.vertices:
                    vert_z3_polys.setdefault(vi, []).append(p)
        loop_norms = [None] * len(me.loops)
        for p in me.polygons:
            z_id = zones[p.index]
            pn = p.normal
            for li in p.loop_indices:
                vi = me.loops[li].vertex_index
                co = me.vertices[vi].co
                if z_id == 1:
                    v = Vector((co.x, co.y + sc.R_OUT, 0.0))
                    loop_norms[li] = v.normalized() if v.length > 1e-6 else pn
                elif z_id == 2:
                    v = Vector((-co.x, -(co.y + sc.R_OUT), 0.0))
                    loop_norms[li] = v.normalized() if v.length > 1e-6 else pn
                elif z_id == 3:
                    acc = Vector((0.0, 0.0, 0.0))
                    for np_poly in vert_z3_polys.get(vi, (p,)):
                        if pn.dot(np_poly.normal) > 0.70:
                            acc += np_poly.normal
                    loop_norms[li] = acc.normalized() if acc.length > 1e-6 else pn
                else:
                    loop_norms[li] = pn
        me.normals_split_custom_set(loop_norms)
        me.attributes.remove(zone_attr)
        me.update()
    return ob


def _build_pez_curved_rail(name: str, x_rail: float, mat, coll, parent):
    """Riel interno PL_PEZ_Rail_L/R en X = ±2.56 m (Z_PL = 1.45..4.25 m) con perfil en C
    sincronizado exactamente con la trayectoria lineal Fase 2 del carro (Y_base = 2.95 -> 2.77 m)
    y 4 ménsulas radiales ancladas al casco interior sin penetrar la pared R_IN."""
    def y_profile(z_val: float) -> float:
        y_base = 2.95
        if z_val <= 1.90:
            return y_base
        if z_val >= 3.25:
            return y_base - 0.18
        return y_base - 0.18 * ((z_val - 1.90) / 1.35)

    bm = bmesh.new()
    # Estaciones Z exactas incluyendo los quiebres en z=1.90 y z=3.25 m
    z_stations = [1.45, 1.675, 1.90]
    n_ramp = 10
    for k in range(1, n_ramp):
        z_stations.append(1.90 + 1.35 * (k / n_ramp))
    z_stations.extend([3.25, 3.50, 3.75, 4.00, 4.25])

    # Sección en C: 0.080 m en X por 0.170 m en Y (abierta hacia el centro X=0, espina sólida hacia ±X)
    # Cavidad interna: dx_inner = 0.066 m (>= 0.06 m), dy_inner = 0.134 m (>= 0.12 m)
    sign_in = -1.0 if x_rail > 0.0 else 1.0  # hacia el centro
    hx = 0.040
    hy = 0.085
    t_x = 0.014
    t_y = 0.018
    c_prof = [
        ( sign_in * hx,        -hy),
        (-sign_in * hx,        -hy),
        (-sign_in * hx,         hy),
        ( sign_in * hx,         hy),
        ( sign_in * hx,         hy - t_y),
        (-sign_in * (hx - t_x), hy - t_y),
        (-sign_in * (hx - t_x), -hy + t_y),
        ( sign_in * hx,        -hy + t_y),
    ]
    rings = []
    for zv in z_stations:
        yv = y_profile(zv)
        rings.append([bm.verts.new((x_rail + dx, yv + dy, zv)) for dx, dy in c_prof])

    n_p = len(c_prof)
    for iz in range(len(rings) - 1):
        for j in range(n_p):
            jn = (j + 1) % n_p
            bm.faces.new((rings[iz][j], rings[iz][jn], rings[iz + 1][jn], rings[iz + 1][j]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])

    # 4 ménsulas de anclaje al casco interior (evaluando R_IN en el borde exterior |X| = |x_rail| + 0.04 = 2.60 m)
    y_wall = math.sqrt(max(0.0, sc.R_IN ** 2 - (abs(x_rail) + 0.04) ** 2)) - 0.005
    for z_b in (1.65, 2.40, 3.25, 4.05):
        y_r = y_profile(z_b) + hy
        span_y = max(0.05, y_wall - y_r)
        m_br = Matrix.Translation((x_rail, 0.5 * (y_r + y_wall), z_b)) @ Matrix.Diagonal((0.08, span_y, 0.08, 1.0))
        bmesh.ops.create_cube(bm, size=1.0, matrix=m_br)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return sc.link_mesh(name, bm, mat, coll, parent, smooth=False, auto_uv='BOX', uv_scale=0.5)


def _build_pez_carriage(name: str, x_pos: float, mat, coll, parent):
    """Carro lineal guía con zapata y 4 rodillos estrictamente dentro de la cavidad del riel en C
    (holgura >= 4 mm en todo el recorrido Fase 2) más horquilla saliente por el lado abierto interior."""
    bm = bmesh.new()
    sign_in = -1.0 if x_pos > 0.0 else 1.0
    # Zapata interior centrada en x_pos (|X| in [2.536, 2.576], Y in [-0.036, +0.036], Z in [-0.110, +0.110])
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((0.040, 0.072, 0.220, 1.0)))
    # 4 rodillos guía dentro de la cavidad (max |Y| = 0.038 m -> +0.015 m rampa = 0.053 m < 0.067 m)
    for dz in (-0.085, 0.085):
        for dy in (-0.018, 0.018):
            bmesh.ops.create_cone(
                bm, cap_ends=True, cap_tris=False, segments=14,
                radius1=0.020, radius2=0.020, depth=0.046,
                matrix=Matrix.Translation((0.0, dy, dz)) @ Matrix.Rotation(math.radians(90.0), 4, 'Y'),
            )
    # Horquilla estrecha saliendo por la cara abierta interior hacia el cilindro del actuador (|X| = 2.5165..2.560)
    bmesh.ops.create_cube(
        bm, size=1.0,
        matrix=Matrix.Translation((sign_in * 0.02175, 0.0, 0.0)) @ Matrix.Diagonal((0.0435, 0.056, 0.056, 1.0)),
    )
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = sc.link_mesh(name, bm, mat, coll, parent, smooth=True, sharp_angle_deg=32.0, auto_uv='BOX', uv_scale=0.5)
    ob.location = (x_pos, 2.95, 1.90)
    return ob


def _make_segmented_omega_stringers(
    name: str,
    z_segments,
    count: int = 64,
    r_in: float = sc.R_IN,
    depth: float = 0.085,
    width: float = 0.055,
    mat=None,
    coll=None,
    parent=None,
    skip_ang_range=None,
):
    """Construye stringers internos tipo omega en múltiples tramos Z disjuntos dentro de un único BMesh
    para evitar intersecciones contra domos, Y-rings y slosh baffles."""
    bm = bmesh.new()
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
    for z0, z1 in z_segments:
        if z1 <= z0 + 1e-4:
            continue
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
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    sc.apply_cylindrical_uv(bm, radius_ref=r_in)
    return sc.link_mesh(name, bm, mat, coll, parent, smooth=False, auto_uv=None)


def _build_starlink_v3_hero_mesh(mats: dict) -> bpy.types.Mesh:
    """Data-block maestro detallado de 1 satélite Starlink V3 plegado (4.40 × 1.96 × 0.163 m):
    chasis achaflanado, 2 módulos fotovoltaicos azul oscuro con divisores plateados,
    rieles laterales blanco/plata con 3 pares de rodillos en extremos,
    2 domos inferiores de propulsor/antena y 2 sensores superiores."""
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.verify()

    def add_part(bmesh_fn, mat_idx):
        prev_faces = set(bm.faces)
        bmesh_fn()
        for f in bm.faces:
            if f not in prev_faces:
                f.material_index = mat_idx

    # 1. Chasis principal plano achaflanado (4.16 × 1.92 × 0.055 m) — slot 0 ("starlink")
    def _chassis():
        ret = bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((4.16, 1.92, 0.055, 1.0)))
        bevel_edges = list({e for v in ret["verts"] for e in v.link_edges})
        bmesh.ops.bevel(bm, geom=bevel_edges, offset=0.012, segments=1, affect='EDGES')
    add_part(_chassis, 0)

    # 2. Dos módulos de paneles solares azul oscuro plegados sobre el chasis — slot 1 ("starlink_solar")
    for sx in (-1.02, 1.02):
        add_part(
            lambda sx=sx: bmesh.ops.create_cube(
                bm, size=1.0,
                matrix=Matrix.Translation((sx, 0.0, 0.044)) @ Matrix.Diagonal((1.88, 1.74, 0.032, 1.0)),
            ),
            1,
        )

    # Divisores plateados de matriz fotovoltaica + bisagra central — slot 2 ("starlink_frame")
    add_part(
        lambda: bmesh.ops.create_cube(
            bm, size=1.0,
            matrix=Matrix.Translation((0.0, 0.0, 0.046)) @ Matrix.Diagonal((0.12, 1.80, 0.036, 1.0)),
        ),
        2,
    )
    for sx in (-1.02, 1.02):
        for sy in (-0.45, 0.0, 0.45):
            add_part(
                lambda sx=sx, sy=sy: bmesh.ops.create_cube(
                    bm, size=1.0,
                    matrix=Matrix.Translation((sx, sy, 0.062)) @ Matrix.Diagonal((1.90, 0.025, 0.008, 1.0)),
                ),
                2,
            )

    # 3. Rieles laterales blancos/plata + 3 pares de rodillos cilíndricos (max |X| = 2.235 m) — slot 2
    for sx in (-2.08, 2.08):
        add_part(
            lambda sx=sx: bmesh.ops.create_cube(
                bm, size=1.0,
                matrix=Matrix.Translation((sx, 0.0, 0.005)) @ Matrix.Diagonal((0.09, 1.96, 0.068, 1.0)),
            ),
            2,
        )
    for sx in (-2.195, 2.195):
        for sy in (-0.82, 0.0, 0.82):
            add_part(
                lambda sx=sx, sy=sy: bmesh.ops.create_cone(
                    bm, cap_ends=True, cap_tris=False, segments=12,
                    radius1=0.040, radius2=0.040, depth=0.09,
                    matrix=Matrix.Translation((sx, sy, 0.005)) @ Matrix.Rotation(math.radians(90.0), 4, 'Y'),
                ),
                2,
            )

    # 4. Dos domos inferiores prominentes de propulsor/antena (Z = -0.028..-0.095 m) — slot 2 & 3
    for sx in (-1.05, 1.05):
        add_part(
            lambda sx=sx: bmesh.ops.create_cone(
                bm, cap_ends=True, cap_tris=False, segments=20,
                radius1=0.34, radius2=0.22, depth=0.067,
                matrix=Matrix.Translation((sx, 0.10, -0.0615)),
            ),
            2,
        )
        add_part(
            lambda sx=sx: bmesh.ops.create_cone(
                bm, cap_ends=True, cap_tris=False, segments=16,
                radius1=0.14, radius2=0.10, depth=0.022,
                matrix=Matrix.Translation((sx, -0.48, -0.039)),
            ),
            3,
        )

    # 2 sensores superiores en flancos (Z max = +0.068 m) — slot 3 ("dark_mech")
    for sx in (-1.48, 1.48):
        add_part(
            lambda sx=sx: bmesh.ops.create_cube(
                bm, size=1.0,
                matrix=Matrix.Translation((sx, 0.65, 0.056)) @ Matrix.Diagonal((0.14, 0.16, 0.024, 1.0)),
            ),
            3,
        )

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    sc.apply_box_uv(bm, scale=1.0)
    me = bpy.data.meshes.new("Starlink_V3_Hero_Master_Mesh")
    bm.to_mesh(me)
    bm.free()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    for m_mat in (mats["starlink"], mats["starlink_solar"], mats["starlink_frame"], mats["dark_mech"]):
        me.materials.append(m_mat)
    return me


# ------------------------------------------------------------------ CONSTRUCTORES DE MÓDULOS M3

def build_mod_04_cx(mats: dict, parent_coll, ship_root):
    """SHIP_MOD_04_CX — Common Dome Barrel (3 anillos R12-R14, Z=20.1168->25.6032 m)."""
    coll = sc.get_coll("SHIP_MOD_04_CX", parent_coll)
    root = sc.make_empty("SHIP_MOD_04_CX_Root", (0.0, 0.0, sc.Z_CX0), coll, ship_root, size=1.2)
    h_mod = sc.Z_CX1 - sc.Z_CX0  # 5.4864 m

    # 1. Anillos uniformes en steel_a (sin contraste cebra) + costuras láser
    for i in range(3):
        zr0 = i * sc.RING_H
        r_num = i + 12
        sc.make_cyl_ring(f"CX_Ring_R{r_num:02d}", zr0, sc.RING_H, mat=mats["steel_a"], coll=coll, parent=root)
        sc.make_vertical_wave_weld(
            f"CX_WaveWeld_R{r_num:02d}", zr0, sc.RING_H, ang_deg=(15.0 + 137.5 * i) % 360.0,
            mat=mats["weld"], coll=coll, parent=root,
        )
        if i > 0:
            sc.make_weld_band(f"CX_Weld_R{r_num - 1:02d}_R{r_num:02d}", zr0, mat=mats["weld"], coll=coll, parent=root)

    # Cinturón de soldadura / mini-stringers del Common Dome (z = 0.95 m)
    sc.make_weld_band(
        "CX_CommonDome_WeldBelt_Band", 0.95, r=sc.R_OUT + 0.005,
        thickness=0.045, width_r=0.010, mat=mats["weld_band"], coll=coll, parent=root,
    )
    sc.make_stringers(
        "CX_CommonDome_MiniStringers", 0.60, 1.30, count=128,
        r_in=sc.R_OUT + 0.007, depth=0.006, width=0.018,
        mat=mats["weld"], coll=coll, parent=root,
        skip_ang_range=(math.radians(182.0), math.radians(358.0)), omega_profile=False,
    )

    # Estructura interna (tramos Z disjuntos para evitar intersección con frame inferior, Y-ring y domo)
    _make_segmented_omega_stringers(
        "CX_Internal_Stringers_64x", [(0.22, 0.83), (1.31, h_mod - 0.04)], count=64,
        depth=0.085, width=0.055, mat=mats["stringer"], coll=coll, parent=root,
    )
    sc.make_internal_frame_ring(
        "CX_Internal_Frame_Lower", 0.14, radial_depth=0.18, height=0.14,
        mat=mats["stringer"], coll=coll, parent=root,
    )

    # 2. Common Dome 304L + Y-ring + 4 sumideros/downcomers CH4 (1 central SL + 3 RVac a 30°/150°/270°)
    sc.make_dome(
        "CX_Common_Dome_304L", z_base=0.95, rise=1.75, r_outer=sc.R_IN, wall_t=0.075,
        convex_up=True, center_hole_r=0.36, n_seg=72, n_rings=16,
        mat=mats["dome"], coll=coll, parent=root,
    )
    sc.make_internal_frame_ring(
        "CX_Common_Dome_YRing", 0.95, radial_depth=0.24, height=0.22,
        mat=mats["dome"], coll=coll, parent=root,
    )

    # Sumidero central SL (0, 0, Ø 0.52 m)
    sc.make_vacuum_jacket_pipe(
        "CX_CH4_Sump_CenterSL",
        [(0.0, 0.0, 0.0), (0.0, 0.0, 2.72)],
        radius=0.26, jacket_radius=0.29, segs=24,
        bellows_fracs=(0.42,), bellows_len=0.36,
        flange_fracs=(0.016, 0.96), flange_radius=0.36,
        mat_jacket=mats["vacuum_jacket"], mat_bellows=mats["downcomer"], mat_flange=mats["thrust_puck"],
        coll=coll, parent=root,
    )
    sc.make_tube(
        "CX_CH4_Sump_Bellmouth", (0.0, 0.0, 2.62), (0.0, 0.0, 2.94),
        0.28, radius2=0.46, segs=24, mat=mats["thrust_puck"], coll=coll, parent=root,
    )
    _make_anti_vortex_cruceta(
        "CX_CH4_Sump_Cruceta", 0.0, 0.0, 2.68, 3.04, 0.05, 0.40, 0.03,
        mats["stringer"], coll, root,
    )

    # 3 sumideros/downcomers laterales RVac (r = 2.45 m, 30° / 150° / 270°, Ø 0.30 m)
    z_d = 0.95 + 1.75 * math.sqrt(max(0.0, 1.0 - (R_RVAC_DOWNCOMER / sc.R_IN) ** 2))
    for idx, deg in enumerate(RVAC_DEGS, start=1):
        rad = math.radians(deg)
        c, s = math.cos(rad), math.sin(rad)
        dx, dy = R_RVAC_DOWNCOMER * c, R_RVAC_DOWNCOMER * s
        sc.make_vacuum_jacket_pipe(
            f"CX_CH4_Downcomer_RVac_{idx}",
            [(dx, dy, 0.0), (dx, dy, z_d + 0.14)],
            radius=0.15, jacket_radius=0.175, segs=20,
            bellows_fracs=(0.45,), bellows_len=0.30,
            flange_fracs=(0.018, 0.94), flange_radius=0.22,
            mat_jacket=mats["vacuum_jacket"], mat_bellows=mats["downcomer"], mat_flange=mats["thrust_puck"],
            coll=coll, parent=root,
        )
        sc.make_tube(
            f"CX_CH4_Bellmouth_RVac_{idx}", (dx, dy, z_d + 0.04), (dx, dy, z_d + 0.24),
            0.16, radius2=0.27, segs=18, mat=mats["thrust_puck"], coll=coll, parent=root,
        )
        _make_anti_vortex_cruceta(
            f"CX_CH4_Cruceta_RVac_{idx}", dx, dy, z_d + 0.08, z_d + 0.30, 0.03, 0.23, 0.022,
            mats["stringer"], coll, root,
        )
        sc.make_tube(
            f"CX_CH4_TieStrut_RVac_{idx}",
            (dx + 0.17 * c, dy + 0.17 * s, 0.55),
            ((sc.R_IN - 0.09) * c, (sc.R_IN - 0.09) * s, 0.55),
            0.032, segs=10, mat=mats["stringer"], coll=coll, parent=root,
        )

    # 3. Doble raceway paralelo escalonado en sotavento (78° R / 102° L), estación inferior enrasada con A2 (0.26 x 0.10)
    cx_rw_stations = [
        (0.0, 0.26, 0.10),
        (2.70, 0.26, 0.10),
        (3.05, 0.24, 0.095),
        (h_mod, 0.24, 0.095),
    ]
    for lbl, deg in (("R", 78.0), ("L", 102.0)):
        _make_profiled_raceway(
            f"CX_Raceway_Leeward_{lbl}", deg, cx_rw_stations,
            mats["raceway"], mats["dark_mech"], coll, root,
            flange_zs=(0.90, 2.75, 4.55), cap_top=False,
        )

    # 4. Puertos QD circulares laterales (+X = _R, -X = _L, despejados de los parches TPS) + 2 parches TPS en sotavento medio
    _make_side_qd_port("CX_Side_QD_Port_R", 44.0, 2.20, 0.26, 0.15, mats, coll, root)
    _make_side_qd_port("CX_Side_QD_Port_L", 136.0, 2.20, 0.16, 0.09, mats, coll, root)

    _make_curved_hull_patch(
        "CX_TPS_Leeward_Patch_R", 38.0, 63.0, 2.85, 5.15,
        sc.R_OUT + 0.002, sc.R_OUT + 0.020, sc.Z_CX0,
        mats["tps_leeward_patch"], coll, root,
    )
    _make_curved_hull_patch(
        "CX_TPS_Leeward_Patch_L", 117.0, 142.0, 2.85, 5.15,
        sc.R_OUT + 0.002, sc.R_OUT + 0.020, sc.Z_CX0,
        mats["tps_leeward_patch"], coll, root,
    )

    # 5. Escudo térmico TPS en barlovento con UV continuo en Z global
    tps = sc.make_tps_cyl_shield(
        "CX_TPS_Shield", 0.000, h_mod,
        mat_tps=mats["tps"], mat_blanket=mats["blanket"],
        coll=coll, parent=root, staggered_edges=True, uv_z_offset=sc.Z_CX0,
    )
    return root, tps


def build_mod_05_fx(mats: dict, parent_coll, ship_root):
    """SHIP_MOD_05_FX — Forward Dome Barrel (4 anillos R15-R18, Z=25.6032->32.9184 m)."""
    coll = sc.get_coll("SHIP_MOD_05_FX", parent_coll)
    root = sc.make_empty("SHIP_MOD_05_FX_Root", (0.0, 0.0, sc.Z_FX0), coll, ship_root, size=1.2)
    h_mod = sc.Z_FX1 - sc.Z_FX0  # 7.3152 m

    # 1. Anillos uniformes en steel_a + costuras láser + cinturón Forward Dome
    for i in range(4):
        zr0 = i * sc.RING_H
        r_num = i + 15
        sc.make_cyl_ring(f"FX_Ring_R{r_num:02d}", zr0, sc.RING_H, mat=mats["steel_a"], coll=coll, parent=root)
        sc.make_vertical_wave_weld(
            f"FX_WaveWeld_R{r_num:02d}", zr0, sc.RING_H, ang_deg=(85.0 + 137.5 * i) % 360.0,
            mat=mats["weld"], coll=coll, parent=root,
        )
        if i > 0:
            sc.make_weld_band(f"FX_Weld_R{r_num - 1:02d}_R{r_num:02d}", zr0, mat=mats["weld"], coll=coll, parent=root)

    sc.make_weld_band(
        "FX_ForwardDome_WeldBelt_Band", 5.48, r=sc.R_OUT + 0.005,
        thickness=0.045, width_r=0.010, mat=mats["weld_band"], coll=coll, parent=root,
    )
    sc.make_stringers(
        "FX_ForwardDome_MiniStringers", 5.12, 5.84, count=128,
        r_in=sc.R_OUT + 0.007, depth=0.006, width=0.018,
        mat=mats["weld"], coll=coll, parent=root,
        skip_ang_range=(math.radians(182.0), math.radians(358.0)), omega_profile=False,
    )

    _make_segmented_omega_stringers(
        "FX_Internal_Stringers_64x", [(0.04, 2.19), (2.45, 5.36), (5.82, h_mod - 0.04)], count=64,
        depth=0.08, width=0.05, mat=mats["stringer"], coll=coll, parent=root,
    )
    sc.make_perforated_slosh_baffle(
        "FX_CH4_Slosh_Baffle", 2.40, radial_depth=0.34, height=0.08,
        mat=mats["dome"], coll=coll, parent=root,
    )

    # 2. Forward Dome 304L + Y-ring + puerto central GCH4
    sc.make_dome(
        "FX_Forward_Dome_304L", z_base=5.48, rise=1.70, r_outer=sc.R_IN, wall_t=0.07,
        convex_up=True, center_hole_r=0.32, n_seg=72, n_rings=16,
        mat=mats["dome"], coll=coll, parent=root,
    )
    sc.make_internal_frame_ring(
        "FX_Forward_Dome_YRing", 5.48, radial_depth=0.22, height=0.20,
        mat=mats["dome"], coll=coll, parent=root,
    )
    sc.make_tube(
        "FX_GCH4_Center_Port", (0.0, 0.0, 6.95), (0.0, 0.0, 7.31),
        0.28, segs=24, mat=mats["thrust_puck"], coll=coll, parent=root,
    )

    # Pasamuros sellados de Header Tanks en coordenadas exactas: LOX (+1.15,-2.10), CH4 (-1.15,-2.10)
    lox_x, lox_y = HEADER_LOX_XY
    ch4_x, ch4_y = HEADER_CH4_XY
    sc.make_vacuum_jacket_pipe(
        "FX_Header_LOX_Feedthrough",
        [(lox_x, lox_y, 6.15), (lox_x, lox_y, h_mod)],
        radius=0.14, jacket_radius=0.155, segs=20,
        bellows_fracs=(0.45,), bellows_len=0.28,
        flange_fracs=(0.04, 0.96), flange_radius=0.20,
        mat_jacket=mats["vacuum_jacket"], mat_bellows=mats["downcomer"], mat_flange=mats["thrust_puck"],
        coll=coll, parent=root,
    )
    sc.make_vacuum_jacket_pipe(
        "FX_Header_CH4_Feedthrough",
        [(ch4_x, ch4_y, 6.15), (ch4_x, ch4_y, h_mod)],
        radius=0.14, jacket_radius=0.155, segs=20,
        bellows_fracs=(0.45,), bellows_len=0.28,
        flange_fracs=(0.04, 0.96), flange_radius=0.20,
        mat_jacket=mats["vacuum_jacket"], mat_bellows=mats["copper"], mat_flange=mats["thrust_puck"],
        coll=coll, parent=root,
    )
    # Collares estancos cubriendo 100% el espesor del domo en todo el perímetro r=0.23 m
    for lbl, px, py in (("LOX", lox_x, lox_y), ("CH4", ch4_x, ch4_y)):
        sc.make_tube(
            f"FX_Header_{lbl}_DomeCollar", (px, py, 6.72), (px, py, 7.04),
            0.23, segs=20, mat=mats["thrust_puck"], coll=coll, parent=root,
        )

    # 3. Doble raceway con terminación aerodinámica superior bajo PL
    fx_rw_stations = [
        (0.0, 0.24, 0.095),
        (6.45, 0.24, 0.095),
    ]
    for lbl, deg in (("R", 78.0), ("L", 102.0)):
        _make_profiled_raceway(
            f"FX_Raceway_Leeward_{lbl}", deg, fx_rw_stations,
            mats["raceway"], mats["dark_mech"], coll, root,
            flange_zs=(1.83, 3.66, 5.48), cap_top=True,
        )

    # 2 toberas cónicas RCS/ullage superiores (64° R / 116° L, z = 6.35 m)
    _build_upper_conical_rcs_pod("FX_Upper_RCS_Pod_R", 64.0, 6.35, 1.0, mats, coll, root)
    _build_upper_conical_rcs_pod("FX_Upper_RCS_Pod_L", 116.0, 6.35, -1.0, mats, coll, root)

    # Doubler unificado dorsal entre raceways (80.5°..99.5°) + 2 nostrils integrados de transferencia orbital
    _make_curved_hull_patch(
        "FX_Unified_Vent_Doubler", 80.5, 99.5, 6.26, 6.76,
        sc.R_OUT - 0.002, sc.R_OUT + 0.015, sc.Z_FX0,
        mats["steel_a"], coll, root, n_arc=12, n_z=4,
    )
    _build_dorsal_transfer_nostril("FX_Orbital_Nostril_LOX", 85.5, 6.48, mats, coll, root)
    _build_dorsal_transfer_nostril("FX_Orbital_Nostril_CH4", 94.5, 6.48, mats, coll, root)

    # 4 drogues IDSS de acoplamiento orbital
    for idx, (deg, zd) in enumerate(((72.0, 7.02), (108.0, 7.02), (52.0, 4.75), (128.0, 4.75)), start=1):
        rad = math.radians(deg)
        sc.make_tube(
            f"FX_IDSS_Docking_Drogue_{idx}",
            ((sc.R_OUT - 0.02) * math.cos(rad), (sc.R_OUT - 0.02) * math.sin(rad), zd),
            ((sc.R_OUT + 0.08) * math.cos(rad), (sc.R_OUT + 0.08) * math.sin(rad), zd),
            0.12, radius2=0.085, segs=18, mat=mats["dark_mech"], coll=coll, parent=root,
        )

    # Venteo criogénico CH4 + 2 antenas planas Starlink en sotavento (COPV carbon)
    sc.make_tube(
        "FX_CH4_Cryo_Vent_Port", (0.0, sc.R_OUT - 0.02, 3.85), (0.0, sc.R_OUT + 0.09, 3.78),
        0.10, segs=16, mat=mats["dark_mech"], coll=coll, parent=root,
    )
    for lbl, deg in (("R", 54.0), ("L", 126.0)):
        rad = math.radians(deg)
        sc.make_box(
            f"FX_Starlink_Flat_Antenna_{lbl}",
            center=((sc.R_OUT + 0.006) * math.cos(rad), (sc.R_OUT + 0.006) * math.sin(rad), 4.40),
            dims=(0.014, 0.36, 0.24), rot_euler=(0.0, 0.0, rad),
            mat=mats["copv_carbon"], coll=coll, parent=root,
        )

    # 4. Escudo térmico TPS en barlovento con UV continuo en Z global
    tps = sc.make_tps_cyl_shield(
        "FX_TPS_Shield", 0.000, h_mod,
        mat_tps=mats["tps"], mat_blanket=mats["blanket"],
        coll=coll, parent=root, staggered_edges=True, uv_z_offset=sc.Z_FX0,
    )
    return root, tps


def build_mod_06_pl(mats: dict, parent_coll, ship_root):
    """SHIP_MOD_06_PL — Payload Bay (3 anillos R19-R21, Z=32.9184->38.4048 m)."""
    coll = sc.get_coll("SHIP_MOD_06_PL", parent_coll)
    root = sc.make_empty("SHIP_MOD_06_PL_Root", (0.0, 0.0, sc.Z_PL0), coll, ship_root, size=1.2)
    h_mod = sc.Z_PL1 - sc.Z_PL0  # 5.4864 m

    pez_ang = (math.radians(56.0), math.radians(124.0))
    pez_z = (1.35, 2.45)

    # 1. Anillos R19..R21 uniformes en steel_a con recorte PEZ de esquinas redondeadas
    for i in range(3):
        zr0 = i * sc.RING_H
        r_num = i + 19
        sc.make_cyl_ring_with_rounded_cutout(
            f"PL_Ring_R{r_num:02d}", zr0, sc.RING_H,
            mat=mats["steel_a"], coll=coll, parent=root,
            cutout_ang_range=pez_ang, cutout_z_range=pez_z,
            corner_r=0.24, n_corner_seg=12, use_cyl_split_normals=True,
        )
        # Costuras verticales colocadas fuera de la zona PEZ (56°..124°)
        sc.make_vertical_wave_weld(
            f"PL_WaveWeld_R{r_num:02d}", zr0, sc.RING_H, ang_deg=(150.0 + 137.5 * i) % 360.0,
            mat=mats["weld"], coll=coll, parent=root,
        )

    # PL_Weld_R19_R20 (z=1.8288 m) DEBE omitir [55.5°, 124.5°] para no cruzar el hueco PEZ
    _make_partial_weld_band(
        "PL_Weld_R19_R20", sc.RING_H, 124.5, 415.5,
        mat=mats["weld"], coll=coll, parent=root,
    )
    sc.make_weld_band("PL_Weld_R20_R21", 2.0 * sc.RING_H, mat=mats["weld"], coll=coll, parent=root)

    # Estructura interna despejando la ranura PEZ, marcos de cubierta y los rieles internos (X = ±2.56 m)
    _make_segmented_omega_stringers(
        "PL_Internal_Stringers", [(0.04, 0.22), (0.38, 5.14), (5.30, h_mod - 0.04)], count=64,
        depth=0.09, width=0.055, mat=mats["stringer"], coll=coll, parent=root,
        skip_ang_range=(math.radians(53.0), math.radians(127.0)),
    )
    sc.make_internal_frame_ring(
        "PL_Deck_Frame_Lower", 0.30, radial_depth=0.32, height=0.14,
        mat=mats["starlink_fr"], coll=coll, parent=root,
    )
    sc.make_internal_frame_ring(
        "PL_Deck_Frame_Upper", 5.22, radial_depth=0.32, height=0.14,
        mat=mats["starlink_fr"], coll=coll, parent=root,
    )

    # 2. Collar doblador redondeado + puerta PEZ retráctil en 2 fases + 2 rieles C internos (Y_base = 2.95 m)
    _build_pez_slot_doubler(mats, coll, root)

    pez_pivot = sc.make_empty("PL_PEZ_Door_Pivot", (0.0, sc.R_OUT, 1.90), coll, root, size=0.6)
    _build_pez_door_panel(mats, coll, pez_pivot)

    _build_pez_curved_rail("PL_PEZ_Rail_L", -2.56, mats["dark_mech"], coll, root)
    _build_pez_curved_rail("PL_PEZ_Rail_R", 2.56, mats["dark_mech"], coll, root)

    car_l = _build_pez_carriage("PL_PEZ_Carriage_L", -2.56, mats["actuator"], coll, root)
    car_r = _build_pez_carriage("PL_PEZ_Carriage_R", 2.56, mats["actuator"], coll, root)

    # Actuadores telescópicos sin desconexión en Fase 1/2:
    #   - Cilindro exterior PL_PEZ_Actuator_L/R parentado al carro (Y_PL = [2.84, 3.24] -> relativo a carro Y=2.95: [-0.11, +0.29])
    #   - Vástago PL_PEZ_Actuator_Rod_L/R parentado a PL_PEZ_Door_Pivot (Y_PL = [3.23, 3.635] -> retracta -0.38 m a [2.85, 3.255] dentro del cilindro!)
    for lbl, sx, car_ob in (("L", -1.0, car_l), ("R", 1.0, car_r)):
        sc.make_tube(
            f"PL_PEZ_Actuator_{lbl}",
            (sx * 2.488 - car_ob.location.x, 2.84 - car_ob.location.y, 0.0),
            (sx * 2.488 - car_ob.location.x, 3.24 - car_ob.location.y, 0.0),
            0.028, segs=12, mat=mats["actuator"], coll=coll, parent=car_ob,
        )
        sc.make_tube(
            f"PL_PEZ_Actuator_Rod_{lbl}",
            (sx * 2.488, 3.23 - sc.R_OUT, 0.0),
            (sx * 2.488, 3.635 - sc.R_OUT, 0.0),
            0.016, segs=12, mat=mats["manifold_pipe"], coll=coll, parent=pez_pivot,
        )

    # 3. Dispensador PEZ reticulado (PL_PEZ_Dispenser_Root) + 26 satélites Starlink V3
    pez_rack = sc.make_empty("PL_PEZ_Dispenser_Root", (0.0, 0.20, 0.52), coll, root, size=0.8)

    # 4 columnas verticales dentadas / husillos (|X|=2.30 m deja holgura limpia a los satélites |X|<=2.235 m)
    for cx, cy, tag in ((-2.30, -1.06, "BL"), (-2.30, 1.06, "FL"), (2.30, -1.06, "BR"), (2.30, 1.06, "FR")):
        sc.make_box(f"PL_PEZ_Col_{tag}", (cx, cy, 2.325), (0.08, 0.08, 4.65), mat=mats["starlink_fr"], coll=coll, parent=pez_rack)
        sc.make_tube(
            f"PL_PEZ_Leadscrew_{tag}", (cx, cy, 0.0), (cx, cy, 4.65),
            0.032, segs=12, mat=mats["manifold_pipe"], coll=coll, parent=pez_rack,
        )

    # Arriostramiento reticulado en caras laterales (L/R) y trasera (-Y); cara frontal (+Y) abierta
    bm_br = bmesh.new()
    for sx in (-2.30, 2.30):
        for iz in range(5):
            zb = 0.20 + iz * 0.90
            zt = zb + 0.90
            # Travesaño horizontal
            bmesh.ops.create_cube(
                bm_br, size=1.0,
                matrix=Matrix.Translation((sx, 0.0, zb)) @ Matrix.Diagonal((0.05, 2.12, 0.05, 1.0)),
            )
            # Diagonales en X
            for d_sign in (-1.0, 1.0):
                p_a = Vector((sx, -1.06, zb if d_sign > 0 else zt))
                p_b = Vector((sx, 1.06, zt if d_sign > 0 else zb))
                dv = p_b - p_a
                q = Vector((0.0, 0.0, 1.0)).rotation_difference(dv.normalized())
                bmesh.ops.create_cube(
                    bm_br, size=1.0,
                    matrix=Matrix.Translation(0.5 * (p_a + p_b)) @ q.to_matrix().to_4x4() @ Matrix.Diagonal((0.04, 0.04, dv.length, 1.0)),
                )
    # Cara trasera (-Y = -1.06)
    for iz in range(5):
        zb = 0.20 + iz * 0.90
        zt = zb + 0.90
        bmesh.ops.create_cube(
            bm_br, size=1.0,
            matrix=Matrix.Translation((0.0, -1.06, zb)) @ Matrix.Diagonal((4.60, 0.05, 0.05, 1.0)),
        )
        for d_sign in (-1.0, 1.0):
            p_a = Vector((-2.30, -1.06, zb if d_sign > 0 else zt))
            p_b = Vector((2.30, -1.06, zt if d_sign > 0 else zb))
            dv = p_b - p_a
            q = Vector((0.0, 0.0, 1.0)).rotation_difference(dv.normalized())
            bmesh.ops.create_cube(
                bm_br, size=1.0,
                matrix=Matrix.Translation(0.5 * (p_a + p_b)) @ q.to_matrix().to_4x4() @ Matrix.Diagonal((0.04, 0.04, dv.length, 1.0)),
            )
    bmesh.ops.recalc_face_normals(bm_br, faces=bm_br.faces)
    sc.link_mesh("PL_PEZ_Lattice_Bracing", bm_br, mats["starlink_fr"], coll, pez_rack, smooth=False, auto_uv='BOX')

    # Plataforma elevadora inferior + guías horizontales de eyección + retenedores + carro empujador
    sc.make_box("PL_PEZ_Elevator_Platform", (0.0, 0.0, 0.06), (4.64, 2.18, 0.08), mat=mats["dark_mech"], coll=coll, parent=pez_rack)
    for lbl, sx in (("L", -2.22), ("R", 2.22)):
        sc.make_box(
            f"PL_PEZ_Eject_Guide_{lbl}", (sx, 2.02, 1.24), (0.08, 1.88, 0.06),
            mat=mats["dark_mech"], coll=coll, parent=pez_rack,
        )
        # Retenedores frontales fuera de la garganta de eyección (z_rack = 1.18..1.60)
        sc.make_box(
            f"PL_PEZ_Retainer_Low_{lbl}", (sx - 0.02 * (1 if sx > 0 else -1), 1.08, 0.65), (0.05, 0.06, 0.96),
            mat=mats["starlink_frame"], coll=coll, parent=pez_rack,
        )
        sc.make_box(
            f"PL_PEZ_Retainer_High_{lbl}", (sx - 0.02 * (1 if sx > 0 else -1), 1.08, 3.05), (0.05, 0.06, 2.80),
            mat=mats["starlink_frame"], coll=coll, parent=pez_rack,
        )
    sc.make_box("PL_PEZ_Pusher_Bar", (0.0, -1.08, 1.38), (4.30, 0.08, 0.10), mat=mats["actuator"], coll=coll, parent=pez_rack)
    sc.make_tube("PL_PEZ_Pusher_Ram", (0.0, -1.25, 1.38), (0.0, -1.04, 1.38), 0.045, segs=12, mat=mats["actuator"], coll=coll, parent=pez_rack)

    # 26 satélites Starlink V3 individuales (pitch 0.168 m -> z_rack = 0.20..4.40 m)
    starlink_mesh = _build_starlink_v3_hero_mesh(mats)
    sat_coll = sc.get_coll("PL_STARLINK_V3_SATELLITES_26X", coll)
    for k in range(26):
        zk = 0.20 + k * 0.168
        sat_ob = bpy.data.objects.new(f"PL_Starlink_V3_Sat_{k + 1:02d}", starlink_mesh)
        sat_ob.location = (0.0, 0.0, zk)
        sat_ob.parent = pez_rack
        sat_coll.objects.link(sat_ob)

    # 4. Bajantes continuas Header Tanks: LOX (+1.15,-2.10) y CH4 (-1.15,-2.10) de z=0.0 a h_mod
    lox_x, lox_y = HEADER_LOX_XY
    ch4_x, ch4_y = HEADER_CH4_XY
    sc.make_vacuum_jacket_pipe(
        "PL_Header_LOX_Downcomer",
        [(lox_x, lox_y, 0.0), (lox_x, lox_y, h_mod)],
        radius=0.14, jacket_radius=0.155, segs=20,
        bellows_fracs=(0.25, 0.75), bellows_len=0.34,
        flange_fracs=(0.015, 0.50, 0.985), flange_radius=0.20,
        mat_jacket=mats["vacuum_jacket"], mat_bellows=mats["downcomer"], mat_flange=mats["thrust_puck"],
        coll=coll, parent=root,
    )
    sc.make_vacuum_jacket_pipe(
        "PL_Header_CH4_Downcomer",
        [(ch4_x, ch4_y, 0.0), (ch4_x, ch4_y, h_mod)],
        radius=0.14, jacket_radius=0.155, segs=20,
        bellows_fracs=(0.25, 0.75), bellows_len=0.34,
        flange_fracs=(0.015, 0.50, 0.985), flange_radius=0.20,
        mat_jacket=mats["vacuum_jacket"], mat_bellows=mats["copper"], mat_flange=mats["thrust_puck"],
        coll=coll, parent=root,
    )
    for lbl, px, py in (("LOX", lox_x, lox_y), ("CH4", ch4_x, ch4_y)):
        r_xy = math.hypot(px, py)
        ux, uy = px / r_xy, py / r_xy
        for idx_s, zs in enumerate((1.60, 3.80), start=1):
            sc.make_tube(
                f"PL_Header_{lbl}_Standoff_{idx_s}",
                (px + 0.16 * ux, py + 0.16 * uy, zs),
                ((sc.R_IN - 0.10) * ux, (sc.R_IN - 0.10) * uy, zs),
                0.032, segs=10, mat=mats["stringer"], coll=coll, parent=root,
            )

    # 5. COPVs auxiliares + 2 venteos dorsales en flancos + TPS barlovento (SIN logo 'X')
    for idx_c, deg_c in enumerate((195.0, 225.0, 315.0, 345.0), start=1):
        rad_c = math.radians(deg_c)
        rc_pos = 4.085
        sc.make_capsule_tank(
            f"PL_Aux_COPV_{idx_c}",
            (rc_pos * math.cos(rad_c), rc_pos * math.sin(rad_c), 1.10),
            (rc_pos * math.cos(rad_c), rc_pos * math.sin(rad_c), 3.60),
            0.18, segs=18, mat=mats["copv_carbon"], coll=coll, parent=root,
        )

    for lbl, deg_v in (("R", 53.0), ("L", 127.0)):
        rad_v = math.radians(deg_v)
        rot_v = Matrix.Rotation(rad_v, 4, 'Z')
        bm_v = bmesh.new()
        ret_bz = bmesh.ops.create_cube(
            bm_v, size=1.0,
            matrix=rot_v @ Matrix.Translation((sc.R_OUT + 0.008, 0.0, 3.15)) @ Matrix.Diagonal((0.024, 0.42, 0.46, 1.0)),
        )
        for v in ret_bz["verts"]:
            for f in v.link_faces:
                f.material_index = 0
        ret_in = bmesh.ops.create_cube(
            bm_v, size=1.0,
            matrix=rot_v @ Matrix.Translation((sc.R_OUT + 0.015, 0.0, 3.15)) @ Matrix.Diagonal((0.020, 0.34, 0.38, 1.0)),
        )
        for v in ret_in["verts"]:
            for f in v.link_faces:
                f.material_index = 1
        bmesh.ops.recalc_face_normals(bm_v, faces=bm_v.faces)
        sc.apply_box_uv(bm_v, scale=0.5)
        sc.link_mesh(
            f"PL_Leeward_Vent_{lbl}", bm_v, [mats["sqd"], mats["dark_mech"]],
            coll, root, smooth=False, auto_uv=None,
        )

    tps = sc.make_tps_cyl_shield(
        "PL_TPS_Shield", 0.000, h_mod,
        mat_tps=mats["tps"], mat_blanket=mats["blanket"],
        coll=coll, parent=root, staggered_edges=True, uv_z_offset=sc.Z_PL0,
    )
    return root, tps, pez_pivot
