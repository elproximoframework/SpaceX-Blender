# -*- coding: utf-8 -*-
"""
Modulo SHIP_MOD_07_NC (Nosecone V3 S43, Header Tanks, Block 3 Skirt, Catch Fittings & TPS):
Construye de forma 100% nativa en bmesh (Blender 5.1.2, Cycles AgX + EEVEE):
  - Piel modular separable: NC_Cone_Course_01..06 + NC_Nose_Cap en acero 304L uniforme (steel_a),
    cordones de soldadura ojivales NC_Weld_Level_01..05, 5 marcos internos y stringers ojivales.
  - Header Tanks (NC_LOX_Header_Tank, NC_CH4_Header_Tank) con holgura >= 0.30 m dentro de la ojiva,
    faldón estructural calado Block 3 (NC_CH4_Header_Skirt) y bajantes continuas con camisa de vacío
    saliendo en Z_local=0.0 exactamente en (+1.15, -2.10) LOX y (-1.15, -2.10) CH4.
  - 2 Catch Fittings V3 (NC_V3_Catch_Pin_Hero_R/L) en Z_local=1.00 m con carenado TPS en quilla,
    bloque/pasador forjado, recorte limpio en NC_TPS_Shield y doble puerto en '8' inferior.
  - Capucha TPS hexagonal 360 deg con cota exacta de punta Z_world=52.1050 m, respiradero dorsal,
    2 parches TPS dorsales, 4 venteos oscuros, aviónica, actuadores internos y RCS de proa.
  - Gráfica exterior exclusivamente S43 en malla 3D bajo los Catch Fittings (CERO logo X).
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
    _common_path = Path(__file__).resolve().with_name("02_ship_common_materials.py")
    _spec = importlib.util.spec_from_file_location("_ship_common", str(_common_path))
    sc = importlib.util.module_from_spec(_spec)
    sys.modules["_ship_common"] = sc
    _spec.loader.exec_module(sc)


# ------------------------------------------------------------------ PERFIL DE PUNTA (COTA EXACTA 52.1050 m)
_CAP_SEAM_Z = 12.95
_TPS_R_OFFSET = 0.023
_TPS_THICK = 0.055
_BLK_R_IN = 0.008
_BLK_R_OUT_BASE = 0.022
_BLK_R_OUT_UPPER = 0.016
_CAP_TOP_Z = sc.NC_H - (_TPS_R_OFFSET + _TPS_THICK)  # 13.7002 - 0.0780 = 13.6222 m -> TPS apex = sc.NC_H exacto


def _nc_cap_radius(z_local: float) -> float:
    """Perfil ojival C1 hasta 12.95 m y casquete remapeado suavemente a [12.95, _CAP_TOP_Z]
    para que NC_TPS_Shield (+0.070 m normal/polar en ápice) alcance exactamente Z_local = sc.NC_H."""
    z = max(0.0, min(_CAP_TOP_Z, float(z_local)))
    if z <= _CAP_SEAM_Z:
        return sc.nosecone_radius(z)
    u = (z - _CAP_SEAM_Z) / max(1e-6, _CAP_TOP_Z - _CAP_SEAM_Z)
    z_orig = _CAP_SEAM_Z + u * (sc.NC_H - _CAP_SEAM_Z)
    return sc.nosecone_radius(z_orig)


def _nc_cap_slope_angle(z_local: float) -> float:
    """Pendiente local del perfil remapeado respecto al eje Z."""
    if z_local <= _CAP_SEAM_Z:
        return sc.nosecone_slope_angle(z_local)
    if z_local >= _CAP_TOP_Z - 1e-6:
        return math.pi * 0.5
    dz = 1e-4
    za = max(0.0, z_local - dz)
    zb = min(_CAP_TOP_Z, z_local + dz)
    ra = _nc_cap_radius(za)
    rb = _nc_cap_radius(zb)
    return math.atan2(max(0.0, ra - rb), max(1e-6, zb - za))


# ------------------------------------------------------------------ HELPERS LOCALES (BMESH)

def _assign_uv_and_mat(bm: bmesh.types.BMesh, faces, mat_slot: int, uv_layer, scale: float = 1.0):
    for f in faces:
        f.material_index = mat_slot
        sc._assign_face_box_uv(f, uv_layer, scale=scale)


def _add_strut(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, w_rad: float, w_tan: float,
               mat_slot: int, uv_layer):
    """Añade una barra estructural rectangular orientada entre p0 y p1."""
    dv = p1 - p0
    length = dv.length
    if length < 1e-5:
        return
    z_ax = dv / length
    r_mid = Vector((0.5 * (p0.x + p1.x), 0.5 * (p0.y + p1.y), 0.0))
    if r_mid.length > 1e-5:
        r_ax = r_mid.normalized()
    else:
        r_ax = Vector((1.0, 0.0, 0.0))
    t_ax = z_ax.cross(r_ax)
    if t_ax.length < 1e-5:
        t_ax = z_ax.cross(Vector((0.0, 1.0, 0.0)))
    t_ax.normalize()
    n_ax = t_ax.cross(z_ax).normalized()
    rot = Matrix((n_ax, t_ax, z_ax)).transposed().to_4x4()
    xform = Matrix.Translation((p0 + p1) * 0.5) @ rot @ Matrix.Diagonal((w_rad, w_tan, length, 1.0))
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=xform)
    seen = set()
    for v in ret["verts"]:
        for f in v.link_faces:
            if f not in seen:
                seen.add(f)
                f.material_index = mat_slot
                sc._assign_face_box_uv(f, uv_layer, scale=0.6)


def _build_revolved_closed_shell(name: str, profile_zr, mat, coll, parent, n_p: int = 48):
    """Construye un tanque de revolución estanco con polos cerrados (r=0) y UVs métricas limpias."""
    bm = bmesh.new()
    rows = []
    is_pole = []
    for z, r in profile_zr:
        if r <= 1e-5:
            rows.append([bm.verts.new((0.0, 0.0, z))])
            is_pole.append(True)
        else:
            row = []
            for j in range(n_p):
                ang = 2.0 * math.pi * j / n_p
                row.append(bm.verts.new((r * math.cos(ang), r * math.sin(ang), z)))
            rows.append(row)
            is_pole.append(False)

    for ir in range(len(rows) - 1):
        p0, p1 = is_pole[ir], is_pole[ir + 1]
        if p0 and p1:
            continue
        if p0:
            v_c = rows[ir][0]
            for j in range(n_p):
                jn = (j + 1) % n_p
                bm.faces.new((v_c, rows[ir + 1][jn], rows[ir + 1][j]))
        elif p1:
            v_c = rows[ir + 1][0]
            for j in range(n_p):
                jn = (j + 1) % n_p
                bm.faces.new((rows[ir][j], rows[ir][jn], v_c))
        else:
            for j in range(n_p):
                jn = (j + 1) % n_p
                bm.faces.new((rows[ir][j], rows[ir][jn], rows[ir + 1][jn], rows[ir + 1][j]))

    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    sc.apply_cylindrical_uv(bm, radius_ref=1.5)
    return sc.link_mesh(name, bm, mat, coll, parent, smooth=True, auto_uv=None)


def _build_ogive_weld_band(name: str, za: float, mat, coll, parent):
    """Cordón de soldadura circunferencial conformado a la pendiente exacta de la ojiva."""
    bm = bmesh.new()
    zb0, zb1 = za - 0.010, za + 0.010
    n_seg = sc.N_SEG
    rings_o, rings_i = [], []
    for z in (zb0, zb1):
        r_base = sc.nosecone_radius(z)
        slope = sc.nosecone_slope_angle(z)
        r_o = r_base + 0.006 * math.cos(slope)
        r_i = r_base - 0.002
        ro, ri = [], []
        for j in range(n_seg):
            ang = 2.0 * math.pi * j / n_seg
            c, s = math.cos(ang), math.sin(ang)
            ro.append(bm.verts.new((r_o * c, r_o * s, z)))
            ri.append(bm.verts.new((r_i * c, r_i * s, z)))
        rings_o.append(ro)
        rings_i.append(ri)

    for j in range(n_seg):
        jn = (j + 1) % n_seg
        bm.faces.new((rings_o[0][j], rings_o[0][jn], rings_o[1][jn], rings_o[1][j]))
        bm.faces.new((rings_i[0][jn], rings_i[0][j], rings_i[1][j], rings_i[1][jn]))
        bm.faces.new((rings_o[0][j], rings_i[0][j], rings_i[0][jn], rings_o[0][jn]))
        bm.faces.new((rings_o[1][jn], rings_i[1][jn], rings_i[1][j], rings_o[1][j]))

    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    sc.apply_cylindrical_uv(bm, radius_ref=sc.nosecone_radius(za), z_offset=sc.Z_NC0)
    return sc.link_mesh(name, bm, mat, coll, parent, smooth=True, auto_uv=None)


def _build_ogive_stringers(name: str, mat, coll, parent):
    """Stringers internos cerrados tipo perfil sombrero siguiendo la ojiva C1 (64 -> 32 -> 16),
    con holgura >= 8 mm respecto a la piel facetada y ventana +X/+Y superior libre para Rayos-X."""
    bm = bmesh.new()
    zones = [
        # (z_stations, n_total, step, depth, width, skip_xray_window)
        ([0.06, 0.58, 1.10, 1.62, 2.13], 64, 1, 0.062, 0.048, False),
        ([2.27, 2.79, 3.31, 3.83, 4.33], 64, 1, 0.062, 0.048, False),
        ([4.47, 4.99, 5.51, 6.03, 6.53], 64, 2, 0.052, 0.042, True),
        ([6.67, 7.19, 7.71, 8.23, 8.73], 64, 2, 0.052, 0.042, True),
        ([8.87, 9.37, 9.87, 10.35, 10.83], 64, 2, 0.052, 0.042, True),
        ([10.97, 11.49, 12.02, 12.55], 64, 4, 0.044, 0.036, True),
    ]
    wall_st = 0.004
    for z_list, n_tot, step, depth, width, skip_win in zones:
        hw = width * 0.5
        tw = width * 0.28
        dx_out = -0.008
        outer_prof = [
            (dx_out, -hw * 1.40),
            (dx_out, -hw),
            (-depth, -tw),
            (-depth,  tw),
            (dx_out,  hw),
            (dx_out,  hw * 1.40),
        ]
        inner_prof = [
            (dx_out - wall_st, -hw * 1.40),
            (dx_out - wall_st, -hw + 0.003),
            (-depth - wall_st, -tw + 0.002),
            (-depth - wall_st,  tw - 0.002),
            (dx_out - wall_st,  hw - 0.003),
            (dx_out - wall_st,  hw * 1.40),
        ]
        loop_prof = outer_prof + inner_prof[::-1]
        n_lp = len(loop_prof)
        for i in range(0, n_tot, step):
            ang = 2.0 * math.pi * i / n_tot
            ang_deg = math.degrees(ang)
            # Ventana Rayos-X Shot 7 (+X/+Y, ~38 deg) libre por encima de Z=4.40 m
            if skip_win and (12.0 <= ang_deg <= 82.0):
                continue
            c, s = math.cos(ang), math.sin(ang)
            rings = []
            for z in z_list:
                r_in_z = sc.nosecone_radius(z) - sc.WALL_T
                slope = sc.nosecone_slope_angle(z)
                cos_s = max(0.5, math.cos(slope))
                row = []
                for dx, dy in loop_prof:
                    rx = r_in_z + dx * cos_s
                    wx = rx * c - dy * s
                    wy = rx * s + dy * c
                    row.append(bm.verts.new((wx, wy, z)))
                rings.append(row)
            for iz in range(len(rings) - 1):
                for j in range(n_lp):
                    jn = (j + 1) % n_lp
                    bm.faces.new((rings[iz][j], rings[iz][jn], rings[iz + 1][jn], rings[iz + 1][j]))
            # Tapas estancas en los extremos inferior (0) y superior (-1) de cada stringer
            for k in range(5):
                o0, o1 = k, k + 1
                i0, i1 = n_lp - 1 - k, n_lp - 2 - k
                bm.faces.new((rings[0][o0], rings[0][i0], rings[0][i1], rings[0][o1]))
                bm.faces.new((rings[-1][o0], rings[-1][o1], rings[-1][i1], rings[-1][i0]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    sc.apply_cylindrical_uv(bm, radius_ref=sc.R_IN, z_offset=sc.Z_NC0)
    return sc.link_mesh(name, bm, mat, coll, parent, smooth=False, auto_uv=None)


def _build_ch4_block3_skirt(name: str, mat, coll, parent):
    """Faldón estructural cónico calado Block 3 (Z_local = 4.40 -> 6.95 m) con 12 vanos abiertos
    en 15° + 30°k, anillo superior, anillo intermedio, anillo base y celosías diagonales en V."""
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.verify()

    # Anillos estructurales (superior, intermedio bajo y base sobre NC_Internal_Frame_02)
    ring_specs = [
        (6.76, 6.94, 1.76, 1.92),  # Collar superior en ecuador CH4 (libre de LOX r=2.394)
        (4.82, 4.92, 3.34, 3.52),  # Anillo intermedio bajo (libre de LOX r=2.394)
        (4.40, 4.54, 3.68, 3.92),  # Anillo de apoyo sobre NC_Internal_Frame_02
    ]
    n_seg = 60
    for za, zb, ri, ro in ring_specs:
        vo_b, vo_t, vi_b, vi_t = [], [], [], []
        for j in range(n_seg):
            ang = 2.0 * math.pi * j / n_seg
            c, s = math.cos(ang), math.sin(ang)
            vo_b.append(bm.verts.new((ro * c, ro * s, za)))
            vo_t.append(bm.verts.new((ro * c, ro * s, zb)))
            vi_b.append(bm.verts.new((ri * c, ri * s, za)))
            vi_t.append(bm.verts.new((ri * c, ri * s, zb)))
        for j in range(n_seg):
            jn = (j + 1) % n_seg
            faces = [
                bm.faces.new((vo_b[j], vo_b[jn], vo_t[jn], vo_t[j])),
                bm.faces.new((vi_b[jn], vi_b[j], vi_t[j], vi_t[jn])),
                bm.faces.new((vo_b[j], vi_b[j], vi_b[jn], vo_b[jn])),
                bm.faces.new((vo_t[jn], vi_t[jn], vi_t[j], vo_t[j])),
            ]
            _assign_uv_and_mat(bm, faces, 0, uv_l, scale=0.8)

    # 12 costillas principales cónicas en 15° + 30°k (vanos [225°,255°] CH4 y [285°,315°] LOX quedan libres)
    z_bot, r_bot = 4.48, 3.80
    z_top, r_top = 6.84, 1.84
    z_mid, r_mid = 4.88, 3.46
    for k in range(12):
        a0 = math.radians(15.0 + 30.0 * k)
        a1 = math.radians(15.0 + 30.0 * ((k + 1) % 12))
        am = math.radians(15.0 + 30.0 * (k + 0.5))

        p_bot = Vector((r_bot * math.cos(a0), r_bot * math.sin(a0), z_bot))
        p_top = Vector((r_top * math.cos(a0), r_top * math.sin(a0), z_top))
        _add_strut(bm, p_bot, p_top, 0.085, 0.110, 0, uv_l)

        # Cartelas y celosías diagonales en V en los 8 vanos libres (exentos k=0,4 actuadores FwdFlap y k=7,9 downcomers)
        if k not in (0, 4, 7, 9):
            p_m0 = Vector((r_mid * math.cos(a0), r_mid * math.sin(a0), z_mid))
            p_m1 = Vector((r_mid * math.cos(a1), r_mid * math.sin(a1), z_mid))
            p_tm = Vector((r_top * math.cos(am), r_top * math.sin(am), z_top))
            _add_strut(bm, p_m0, p_tm, 0.055, 0.065, 0, uv_l)
            _add_strut(bm, p_m1, p_tm, 0.055, 0.065, 0, uv_l)

            z_g = 5.86
            r_g = r_top + (r_mid - r_top) * ((z_top - z_g) / (z_top - z_mid))
            p_g0 = Vector((r_g * math.cos(a0), r_g * math.sin(a0), z_g))
            p_g1 = Vector((r_g * math.cos(a1), r_g * math.sin(a1), z_g))
            _add_strut(bm, p_g0, p_g1, 0.050, 0.055, 0, uv_l)

    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return sc.link_mesh(name, bm, mat, coll, parent, smooth=False, auto_uv=None)


def _build_catch_fitting_v3(name: str, sx: float, mats: dict, coll, parent):
    """Construye un Catch Fitting V3 multi-material ([thrust_puck, tps, dark_mech]):
      - Carenado en quilla con recubrimiento hexagonal TPS en cara barlovento (-Y) y chaflán limpio
      - Bloque de carga inferior en acero forjado
      - Pasador / muñón cilíndrico horizontal con amortiguador de impacto
    Todo contenido en Z_local <= 1.68 m y Y in [-0.28, +0.24] m (centro Z_world ~ 39.55 m)."""
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.verify()

    # 1. Carenado en quilla multi-estación (Z_local = 0.78 -> 1.66 m)
    # Cada estación: (z, r_base_off, r_peak_off, y_min, y_max, half_y_outer)
    # off_b = +0.0028 m asegura asiento estrictamente exterior a NC_Cone_Course_01 (0 BVH)
    fair_secs = [
        (0.78, 0.0028, 0.17, -0.25, 0.22, 0.14),
        (1.06, 0.0028, 0.22, -0.27, 0.23, 0.15),
        (1.22, 0.0028, 0.23, -0.25, 0.21, 0.13),
        (1.44, 0.0028, 0.14, -0.18, 0.15, 0.08),
        (1.66, 0.0028, 0.02, -0.09, 0.08, 0.03),
    ]
    rings = []
    for z, off_b, off_p, ym0, ym1, hy_o in fair_secs:
        r_nc = sc.nosecone_radius(z)
        xb = sx * (r_nc + off_b)
        xp = sx * (r_nc + off_p)
        # 6 puntos por sección (CCW visto desde +Z cuando sx=+1):
        # 0: base windward, 1: outer windward chamfer, 2: outer leeward chamfer, 3: base leeward
        pts = [
            Vector((xb, ym0, z)),
            Vector((xp, -hy_o, z)),
            Vector((xp,  hy_o, z)),
            Vector((xb, ym1, z)),
        ]
        if sx < 0:
            pts = pts[::-1]
        rings.append([bm.verts.new(p) for p in pts])

    for ir in range(len(rings) - 1):
        for j in range(4):
            jn = (j + 1) % 4
            f = bm.faces.new((rings[ir][j], rings[ir][jn], rings[ir + 1][jn], rings[ir + 1][j]))
            # Toda la cara windward (-Y) y cara exterior del carenado inferior+superior recubiertas con TPS hexagonal (slot 1)
            if sx > 0:
                is_tps_face = (j in (0, 1))
            else:
                is_tps_face = (j in (1, 2))
            if is_tps_face:
                f.material_index = 1
                for lp in f.loops:
                    co = lp.vert.co
                    u_arc = math.atan2(co.y, co.x)
                    if u_arc < 0.0:
                        u_arc += 2.0 * math.pi
                    d_ang = (u_arc + math.pi * 0.5 + math.pi) % (2.0 * math.pi) - math.pi
                    r_xy = math.hypot(co.x, co.y)
                    r_nc_here = sc.nosecone_radius(co.z)
                    lp[uv_l].uv = (d_ang * r_nc_here + (r_xy - r_nc_here) * (1.0 if sx > 0 else -1.0), co.z + sc.Z_NC0)
            else:
                f.material_index = 0
                sc._assign_face_box_uv(f, uv_l, scale=0.6)

    f_bot = bm.faces.new(rings[0][::-1])
    _assign_uv_and_mat(bm, [f_bot], 0, uv_l, scale=0.6)
    f_top = bm.faces.new(rings[-1])
    _assign_uv_and_mat(bm, [f_top], 1, uv_l, scale=0.6)

    # 2. Bloque de carga inferior en acero forjado (Z_local = 0.62 -> 1.12 m, slot 0)
    # Cara interior adaptada a sc.nosecone_radius(z) + 0.0028 m para 0 BVH contra NC_Cone_Course_01
    z_pin = 1.00
    r_pin = sc.nosecone_radius(z_pin)
    blk_x_out = r_pin + 0.17
    blk_zs = (0.62, 0.87, 1.12)
    blk_rings = []
    for zb in blk_zs:
        xb_in = sx * (sc.nosecone_radius(zb) + 0.0028)
        xb_out = sx * blk_x_out
        pts_b = [
            Vector((xb_in, -0.21, zb)),
            Vector((xb_out, -0.21, zb)),
            Vector((xb_out,  0.19, zb)),
            Vector((xb_in,  0.19, zb)),
        ]
        if sx < 0:
            pts_b = pts_b[::-1]
        blk_rings.append([bm.verts.new(p) for p in pts_b])
    blk_faces = []
    for ir_b in range(len(blk_rings) - 1):
        for j in range(4):
            jn = (j + 1) % 4
            blk_faces.append(bm.faces.new((blk_rings[ir_b][j], blk_rings[ir_b][jn], blk_rings[ir_b + 1][jn], blk_rings[ir_b + 1][j])))
    blk_faces.append(bm.faces.new(blk_rings[0][::-1]))
    blk_faces.append(bm.faces.new(blk_rings[-1]))
    _assign_uv_and_mat(bm, blk_faces, 0, uv_l, scale=0.5)

    # Hombro inferior reforzado de asiento para chopstick/grúa (Z_local = 0.62 -> 0.70 m)
    sh_x_out = r_pin + 0.19
    sh_rings = []
    for zs in (0.62, 0.70):
        xs_in = sx * (sc.nosecone_radius(zs) + 0.0028)
        xs_out = sx * sh_x_out
        pts_s = [
            Vector((xs_in, -0.23, zs)),
            Vector((xs_out, -0.23, zs)),
            Vector((xs_out,  0.21, zs)),
            Vector((xs_in,  0.21, zs)),
        ]
        if sx < 0:
            pts_s = pts_s[::-1]
        sh_rings.append([bm.verts.new(p) for p in pts_s])
    sh_faces = []
    for j in range(4):
        jn = (j + 1) % 4
        sh_faces.append(bm.faces.new((sh_rings[0][j], sh_rings[0][jn], sh_rings[1][jn], sh_rings[1][j])))
    sh_faces.append(bm.faces.new(sh_rings[0][::-1]))
    sh_faces.append(bm.faces.new(sh_rings[-1]))
    _assign_uv_and_mat(bm, sh_faces, 0, uv_l, scale=0.5)

    # 3. Collarín térmico + pasador/muñón horizontal de captura (Z_local = 1.00 m)
    rot_x = Matrix.Rotation(math.radians(90.0 if sx > 0 else -90.0), 4, 'Y')
    ret_col = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=24,
        radius1=0.175, radius2=0.155, depth=0.09,
        matrix=Matrix.Translation((sx * (r_pin + 0.16), 0.0, z_pin)) @ rot_x
    )
    col_faces = {f for v in ret_col["verts"] for f in v.link_faces}
    _assign_uv_and_mat(bm, col_faces, 0, uv_l, scale=0.4)

    ret_pin = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=24,
        radius1=0.125, radius2=0.112, depth=0.20,
        matrix=Matrix.Translation((sx * (r_pin + 0.25), 0.0, z_pin)) @ rot_x
    )
    pin_faces = {f for v in ret_pin["verts"] for f in v.link_faces}
    _assign_uv_and_mat(bm, pin_faces, 0, uv_l, scale=0.4)

    # Tapa amortiguadora oscura en el extremo del pasador (slot 2 = dark_mech)
    ret_cap = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=20,
        radius1=0.082, radius2=0.072, depth=0.035,
        matrix=Matrix.Translation((sx * (r_pin + 0.355), 0.0, z_pin)) @ rot_x
    )
    cap_faces = {f for v in ret_cap["verts"] for f in v.link_faces}
    _assign_uv_and_mat(bm, cap_faces, 2, uv_l, scale=0.3)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return sc.link_mesh(
        name, bm, [mats["thrust_puck"], mats["tps"], mats["dark_mech"]],
        coll, parent, smooth=True, sharp_angle_deg=32.0, auto_uv=None
    )


def _build_double8_port(name: str, ang_deg: float, mats: dict, coll, parent):
    """Puerto vertical doble en '8' directamente debajo de cada Catch Fitting (Z_local ~ 0.42..0.60 m)."""
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.verify()
    z_mid = 0.51
    r_mid = sc.nosecone_radius(z_mid)
    ang = math.radians(ang_deg)
    rot_m = Matrix.Rotation(ang, 4, 'Z')

    # Bisel metálico vertical redondeado (slot 0 = sqd/thrust_puck), estrictamente fuera de NC_Cone_Course_01
    bez_x_out = r_mid + 0.022
    bez_rings = []
    for zb in (z_mid - 0.105, z_mid + 0.105):
        xb_in = sc.nosecone_radius(zb) + 0.0028
        pts_bz = [
            rot_m @ Vector((xb_in, -0.0575, zb)),
            rot_m @ Vector((bez_x_out, -0.0575, zb)),
            rot_m @ Vector((bez_x_out,  0.0575, zb)),
            rot_m @ Vector((xb_in,  0.0575, zb)),
        ]
        bez_rings.append([bm.verts.new(p) for p in pts_bz])
    bez_faces = []
    for j in range(4):
        jn = (j + 1) % 4
        bez_faces.append(bm.faces.new((bez_rings[0][j], bez_rings[0][jn], bez_rings[1][jn], bez_rings[1][j])))
    bez_faces.append(bm.faces.new(bez_rings[0][::-1]))
    bez_faces.append(bm.faces.new(bez_rings[-1]))
    _assign_uv_and_mat(bm, bez_faces, 0, uv_l, scale=0.3)

    # Dos bocas circulares apiladas en '8' (slot 1 = dark_mech)
    rot_y = Matrix.Rotation(math.radians(90.0), 4, 'Y')
    for dz in (-0.052, 0.052):
        ret_ring = bmesh.ops.create_cone(
            bm, cap_ends=True, cap_tris=False, segments=20,
            radius1=0.044, radius2=0.042, depth=0.024,
            matrix=rot_m @ Matrix.Translation((r_mid + 0.019, 0.0, z_mid + dz)) @ rot_y
        )
        _assign_uv_and_mat(bm, {f for v in ret_ring["verts"] for f in v.link_faces}, 0, uv_l, scale=0.2)

        ret_bore = bmesh.ops.create_cone(
            bm, cap_ends=True, cap_tris=False, segments=18,
            radius1=0.032, radius2=0.030, depth=0.028,
            matrix=rot_m @ Matrix.Translation((r_mid + 0.021, 0.0, z_mid + dz)) @ rot_y
        )
        _assign_uv_and_mat(bm, {f for v in ret_bore["verts"] for f in v.link_faces}, 1, uv_l, scale=0.2)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return sc.link_mesh(
        name, bm, [mats["thrust_puck"], mats["dark_mech"]],
        coll, parent, smooth=True, sharp_angle_deg=34.0, auto_uv=None
    )


def _build_ogive_tps_patch(name: str, z0: float, z1: float, ang0_deg: float, ang1_deg: float,
                           mat, coll, parent):
    """Parche rectangular de losetas TPS conformado a la curvatura de la ojiva con UV métrico."""
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.verify()
    n_z, n_a = 8, 8
    r_in_off, r_out_off = 0.003, 0.032
    zs = [z0 + (z1 - z0) * (iz / n_z) for iz in range(n_z + 1)]
    angs = [math.radians(ang0_deg + (ang1_deg - ang0_deg) * (ia / n_a)) for ia in range(n_a + 1)]

    s_vals = [0.0]
    for iz in range(1, len(zs)):
        s_vals.append(s_vals[-1] + math.hypot(zs[iz] - zs[iz - 1],
                                              sc.nosecone_radius(zs[iz]) - sc.nosecone_radius(zs[iz - 1])))

    vo, vi = [], []
    for z in zs:
        r_b = sc.nosecone_radius(z)
        alpha = sc.nosecone_slope_angle(z)
        nr, nz = math.cos(alpha), math.sin(alpha)
        ro_r, ri_r = [], []
        for ang in angs:
            c, s = math.cos(ang), math.sin(ang)
            ro_r.append(bm.verts.new(((r_b + r_out_off * nr) * c, (r_b + r_out_off * nr) * s, z + r_out_off * nz)))
            ri_r.append(bm.verts.new(((r_b + r_in_off * nr) * c, (r_b + r_in_off * nr) * s, z + r_in_off * nz)))
        vo.append(ro_r)
        vi.append(ri_r)

    ang_mid = 0.5 * (angs[0] + angs[-1])
    for iz in range(n_z):
        r_m = sc.nosecone_radius(0.5 * (zs[iz] + zs[iz + 1])) + r_out_off
        for ia in range(n_a):
            fo = bm.faces.new((vo[iz][ia], vo[iz][ia + 1], vo[iz + 1][ia + 1], vo[iz + 1][ia]))
            uvs = [
                ((angs[ia] - ang_mid) * r_m, sc.Z_NC0 + zs[0] + s_vals[iz]),
                ((angs[ia + 1] - ang_mid) * r_m, sc.Z_NC0 + zs[0] + s_vals[iz]),
                ((angs[ia + 1] - ang_mid) * r_m, sc.Z_NC0 + zs[0] + s_vals[iz + 1]),
                ((angs[ia] - ang_mid) * r_m, sc.Z_NC0 + zs[0] + s_vals[iz + 1]),
            ]
            for lp, uv in zip(fo.loops, uvs):
                lp[uv_l].uv = uv
            fi = bm.faces.new((vi[iz][ia + 1], vi[iz][ia], vi[iz + 1][ia], vi[iz + 1][ia + 1]))
            sc._assign_face_box_uv(fi, uv_l, scale=0.8)

            if iz == 0:
                fc = bm.faces.new((vo[0][ia], vi[0][ia], vi[0][ia + 1], vo[0][ia + 1]))
                sc._assign_face_box_uv(fc, uv_l, scale=0.8)
            if iz == n_z - 1:
                fc = bm.faces.new((vo[n_z][ia + 1], vi[n_z][ia + 1], vi[n_z][ia], vo[n_z][ia]))
                sc._assign_face_box_uv(fc, uv_l, scale=0.8)
            if ia == 0:
                fc = bm.faces.new((vo[iz + 1][0], vi[iz + 1][0], vi[iz][0], vo[iz][0]))
                sc._assign_face_box_uv(fc, uv_l, scale=0.8)
            if ia == n_a - 1:
                fc = bm.faces.new((vo[iz][n_a], vi[iz][n_a], vi[iz + 1][n_a], vo[iz + 1][n_a]))
                sc._assign_face_box_uv(fc, uv_l, scale=0.8)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return sc.link_mesh(name, bm, mat, coll, parent, smooth=True, sharp_angle_deg=35.0, auto_uv=None)


def _build_rounded_vent(name: str, z_c: float, ang_deg: float, width_y: float, height_z: float,
                        mats: dict, coll, parent):
    """Venteo oscuro de sotavento con marco redondeado adaptado a la inclinación local de la ojiva."""
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.verify()
    r_c = sc.nosecone_radius(z_c)
    slope = sc.nosecone_slope_angle(z_c)
    ang = math.radians(ang_deg)

    # Marco alineado a la normal exterior de la ojiva (rot_Z(ang) * rot_Y(-slope))
    rot_m = (
        Matrix.Translation((r_c * math.cos(ang), r_c * math.sin(ang), z_c))
        @ Matrix.Rotation(ang, 4, 'Z')
        @ Matrix.Rotation(-slope, 4, 'Y')
    )

    # Cuerpo principal del bisel octogonal redondeado (slot 0 = sqd) + hueco interior oscuro (slot 1 = dark_mech)
    hw, hh = width_y * 0.5, height_z * 0.5
    cham = min(hw, hh) * 0.42
    pts_outer = [
        (-hw + cham, -hh), (hw - cham, -hh), (hw, -hh + cham), (hw, hh - cham),
        (hw - cham, hh), (-hw + cham, hh), (-hw, hh - cham), (-hw, -hh + cham),
    ]
    pts_inner = [(px * 0.78, py * 0.78) for px, py in pts_outer]

    vo_b = [bm.verts.new(rot_m @ Vector((-0.015, px, py))) for px, py in pts_outer]
    vo_f = [bm.verts.new(rot_m @ Vector(( 0.016, px, py))) for px, py in pts_outer]
    vi_f = [bm.verts.new(rot_m @ Vector(( 0.016, px, py))) for px, py in pts_inner]
    vi_b = [bm.verts.new(rot_m @ Vector((-0.002, px, py))) for px, py in pts_inner]

    n_p = len(pts_outer)
    for j in range(n_p):
        jn = (j + 1) % n_p
        f_side = bm.faces.new((vo_b[j], vo_b[jn], vo_f[jn], vo_f[j]))
        f_rim = bm.faces.new((vo_f[j], vo_f[jn], vi_f[jn], vi_f[j]))
        f_well = bm.faces.new((vi_f[j], vi_f[jn], vi_b[jn], vi_b[j]))
        _assign_uv_and_mat(bm, [f_side, f_rim], 0, uv_l, scale=0.4)
        _assign_uv_and_mat(bm, [f_well], 1, uv_l, scale=0.4)

    f_back = bm.faces.new(vi_b[::-1])
    _assign_uv_and_mat(bm, [f_back], 1, uv_l, scale=0.4)
    f_outer_back = bm.faces.new(vo_b[::-1])
    _assign_uv_and_mat(bm, [f_outer_back], 0, uv_l, scale=0.4)

    # Lamas internas horizontales (slot 1 = dark_mech)
    for zl in (-hh * 0.38, 0.0, hh * 0.38):
        ret_l = bmesh.ops.create_cube(
            bm, size=1.0,
            matrix=rot_m @ Matrix.Translation((0.009, 0.0, zl)) @ Matrix.Diagonal((0.012, width_y * 0.72, 0.022, 1.0))
        )
        _assign_uv_and_mat(bm, {f for v in ret_l["verts"] for f in v.link_faces}, 1, uv_l, scale=0.3)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return sc.link_mesh(
        name, bm, [mats["sqd"], mats["dark_mech"]],
        coll, parent, smooth=False, auto_uv=None
    )


def _build_s43_decal(name: str, ang_center_deg: float, z_bot: float, z_top: float,
                     mat, coll, parent):
    """Construye la matrícula vertical 'S43' como malla 3D real conformada a la ojiva
    (NO plano en blanco), sin ningún logo X."""
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.verify()

    # Trazos vectoriales poligonales en espacio normalizado local u in [-0.5, 0.5], v in [0.0, 1.0]
    # donde +u es izquierda->derecha vista desde fuera (+ang) y +v es abajo->arriba (+Z).
    def _stroke_polyline(pts_uv, half_w: float, z_lo: float, z_hi: float, u_span_deg: float):
        # Construir polígono 2D del trazo y extruirlo radialmente sobre la ojiva
        for idx in range(len(pts_uv) - 1):
            u0, v0 = pts_uv[idx]
            u1, v1 = pts_uv[idx + 1]
            du, dv = u1 - u0, v1 - v0
            seg_len = math.hypot(du, dv)
            if seg_len < 1e-5:
                continue
            tx, ty = du / seg_len, dv / seg_len
            nx, ny = -ty, tx
            # Extensión sutil en extremos para juntas limpias sin grietas
            ext = half_w * 0.45
            p00 = (u0 - tx * ext + nx * half_w, v0 - ty * ext + ny * half_w)
            p01 = (u0 - tx * ext - nx * half_w, v0 - ty * ext - ny * half_w)
            p11 = (u1 + tx * ext - nx * half_w, v1 + ty * ext - ny * half_w)
            p10 = (u1 + tx * ext + nx * half_w, v1 + ty * ext + ny * half_w)
            quad = [p00, p01, p11, p10]

            vo, vi = [], []
            for qu, qv in quad:
                ang = math.radians(ang_center_deg + qu * u_span_deg)
                z = z_lo + qv * (z_hi - z_lo)
                r_nc = sc.nosecone_radius(z)
                c, s = math.cos(ang), math.sin(ang)
                vo.append(bm.verts.new(((r_nc + 0.008) * c, (r_nc + 0.008) * s, z)))
                vi.append(bm.verts.new(((r_nc + 0.002) * c, (r_nc + 0.002) * s, z)))

            faces = [
                bm.faces.new((vo[0], vo[1], vo[2], vo[3])),
                bm.faces.new((vi[3], vi[2], vi[1], vi[0])),
                bm.faces.new((vo[0], vi[0], vi[1], vo[1])),
                bm.faces.new((vo[1], vi[1], vi[2], vo[2])),
                bm.faces.new((vo[2], vi[2], vi[3], vo[3])),
                bm.faces.new((vo[3], vi[3], vi[0], vo[0])),
            ]
            _assign_uv_and_mat(bm, faces, 0, uv_l, scale=0.25)

    # Polilíneas estilizadas tipo stencil aeroespacial para 'S', '4', '3'
    glyph_s = [
        (0.36, 0.84), (0.24, 0.94), (-0.18, 0.94), (-0.34, 0.82), (-0.34, 0.62),
        (-0.18, 0.52), (0.18, 0.48), (0.34, 0.38), (0.34, 0.16), (0.18, 0.06),
        (-0.22, 0.06), (-0.36, 0.16),
    ]
    glyph_4_a = [(0.24, 0.04), (0.24, 0.94), (-0.34, 0.34), (0.38, 0.34)]
    glyph_3_a = [
        (-0.32, 0.84), (-0.18, 0.94), (0.18, 0.94), (0.34, 0.82), (0.34, 0.62),
        (0.16, 0.52), (-0.10, 0.52),
    ]
    glyph_3_b = [
        (-0.08, 0.52), (0.18, 0.48), (0.34, 0.36), (0.34, 0.16), (0.18, 0.06),
        (-0.18, 0.06), (-0.34, 0.16),
    ]

    total_h = z_top - z_bot
    char_h = total_h * 0.27
    gap_h = (total_h - 3.0 * char_h) * 0.5
    u_span_deg = 2.6  # ~0.20 m ancho sobre radio ~4.49 m (centrado en 18 deg -> [16.7, 19.3])

    # Top: 'S', Middle: '4', Bottom: '3' (lectura vertical de arriba hacia abajo)
    z_s0 = z_top - char_h
    z_40 = z_s0 - gap_h - char_h
    z_30 = z_bot

    _stroke_polyline(glyph_s, 0.095, z_s0, z_s0 + char_h, u_span_deg)
    _stroke_polyline(glyph_4_a, 0.095, z_40, z_40 + char_h, u_span_deg)
    _stroke_polyline(glyph_3_a, 0.095, z_30, z_30 + char_h, u_span_deg)
    _stroke_polyline(glyph_3_b, 0.095, z_30, z_30 + char_h, u_span_deg)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return sc.link_mesh(name, bm, mat, coll, parent, smooth=False, auto_uv=None)


def _build_nc_ogive_tps_and_blanket(mats: dict, coll, nc_root):
    """Construye NC_TPS_Shield y NC_TPS_Shield_Blanket de alta precisión en bmesh:
      - Empalme exacto (0.000 m salto radial) con PL_TPS_Shield (4.523..4.578 m) y
        PL_TPS_Shield_Blanket (4.508..4.522 m) en Z_local = 0.0 (Z_world = 38.4048 m).
      - Cero intersección BVH con NC_Nose_Cap, NC_Cone_Course_01..06 y entre TPS y Manta.
      - Recorte ceñido y achaflanado (~2.5-3.2 cm margen, cero dientes de sierra) alrededor
        de NC_V3_Catch_Pin_Hero_R/L y NC_Catch_Double8_Port_R/L.
      - Capucha 360 deg continua (wrap_start_z = 8.60 m -> wrap_full_z = 10.70 m) sin
        muesca en V ni costura abierta bajo NC_Tip_Vent_Cap, alcanzando exactamente Z_world = 52.1050 m.
    """
    z0, z1 = 0.0, _CAP_TOP_Z
    ang_start_deg, ang_end_deg = 182.0, 358.0
    ang_mid = 270.0
    pitch_z = 0.18 * math.sqrt(3.0)

    # 1. Rejilla Z densa con todas las costuras de curso, contorno Catch/Double-8, transición wrap_tip y casquete
    z_pts = {round(z0 + (z1 - z0) * (iz / 48.0), 6) for iz in range(49)}
    for iz_c in range(26):
        z_pts.add(round(0.34 + (1.70 - 0.34) * (iz_c / 25.0), 6))
    _z_landmarks = (
        0.0, 0.34, 0.40, 0.45, 0.64, 0.78, 1.06, 1.22, 1.44, 1.66, 1.70, 1.85,
        2.20, 4.40, 6.60, 8.30, 8.60, 8.75, 8.80,
        10.70, 10.90, _CAP_SEAM_Z, _CAP_TOP_Z,
    )
    for z_lm in _z_landmarks:
        if z0 <= z_lm <= z1:
            z_pts.add(round(z_lm, 6))
    for iw in range(1, 32):
        z_pts.add(round(8.60 + (10.70 - 8.60) * math.sin((math.pi * 0.5) * (iw / 32.0)), 6))
    for ic in range(1, 16):
        z_cap = _CAP_SEAM_Z + (_CAP_TOP_Z - _CAP_SEAM_Z) * math.sin((math.pi * 0.5) * (ic / 16.0))
        z_pts.add(round(z_cap, 6))

    _keep_z = {0.34, 0.40, 0.64, 0.78, 1.06, 1.22, 1.44, 1.66, 1.85, 8.60, 10.70, _CAP_SEAM_Z, _CAP_TOP_Z}
    z_sorted = sorted(z_pts)
    z_grid = [z_sorted[0]]
    for zv in z_sorted[1:]:
        if zv - z_grid[-1] > 1e-4 or zv in _keep_z:
            if zv - z_grid[-1] <= 1e-4:
                z_grid[-1] = zv
            else:
                z_grid.append(zv)

    # Longitud acumulada de meridiano s(z) para UV métrico 1:1
    s_grid = [0.0]
    for iz in range(1, len(z_grid)):
        dz = z_grid[iz] - z_grid[iz - 1]
        dr = _nc_cap_radius(z_grid[iz]) - _nc_cap_radius(z_grid[iz - 1])
        s_grid.append(s_grid[-1] + math.hypot(dz, dr))
    s_total = s_grid[-1]

    # 2. Rejilla angular base alrededor de [181.30, 358.70] con ángulos exactos de recorte
    n_int = 96
    a_int_pts = {round(ang_start_deg + (ang_end_deg - ang_start_deg) * (ia / n_int), 6) for ia in range(n_int + 1)}
    exact_angs = (
        182.25, 182.40, 182.55, 182.65,
        183.15, 183.30, 183.40,
        183.85, 184.00, 184.10,
        184.55, 184.70, 184.80,
        355.20, 355.30, 355.45,
        355.90, 356.00, 356.15,
        356.60, 356.70, 356.85,
        357.35, 357.45, 357.60, 357.75,
    )
    for ea in exact_angs:
        a_int_pts.add(round(ea, 6))
    a_int_sorted = sorted(a_int_pts)
    ang_base = [181.30] + a_int_sorted + [358.70]
    ia_182 = 1
    ia_358 = len(ang_base) - 2
    n_a_total = len(ang_base) - 1

    def _catch_cutout_limit(z_val: float, is_blanket: bool) -> float:
        """Contorno continuo lineal a tramos desde 270 deg abrazando Double-8 (0.38..0.64 m)
        y la quilla cónica del Catch Fitting V3 (0.78..1.66 m) con ~2.7 cm de margen limpio."""
        pts = (
            (0.34, 88.00),
            (0.40, 86.05),
            (0.64, 86.05),
            (0.78, 86.20),
            (1.06, 86.20),
            (1.22, 86.45),
            (1.44, 87.34),
            (1.66, 88.00),
        )
        lim = 88.00
        if pts[0][0] < z_val < pts[-1][0]:
            for k in range(len(pts) - 1):
                za, la = pts[k]
                zb, lb = pts[k + 1]
                if za <= z_val <= zb:
                    u = (z_val - za) / max(1e-6, zb - za)
                    lim = la + (lb - la) * u
                    break
        if is_blanket and lim < 88.00:
            recess = 0.15 * min(1.0, (88.00 - lim) / 1.0)
            lim = min(88.00, lim - recess)
        return lim

    def _span_at_z(z_val: float, w_start: float, w_full: float):
        base_half = 88.0  # [182.0, 358.0]
        if z_val <= w_start:
            return ang_mid - base_half, ang_mid + base_half
        if z_val >= w_full:
            return ang_mid - 180.0, ang_mid + 180.0
        u = (z_val - w_start) / max(1e-5, w_full - w_start)
        # Arco cuarto-elipse: tangente vertical en w_start y tangente horizontal continua en 90 deg (w_full)
        smooth_t = 1.0 - math.sqrt(max(0.0, 1.0 - u * u))
        half = base_half + (180.0 - base_half) * smooth_t
        return ang_mid - half, ang_mid + half

    def _build_shell(off_in_fn, off_out_fn, is_tps: bool):
        bm = bmesh.new()
        lay_cap = bm.faces.layers.int.new("is_cap")
        lay_s = bm.verts.layers.float.new("s_arc")
        w_start = 8.60
        w_full = 10.70

        n_cz = len(z_grid) - 1
        # Determinar máscara activa por celda [iz][ia] (sin escalón inferior bajo Catch/Double-8)
        active_rows = []
        for iz in range(n_cz):
            zm = 0.5 * (z_grid[iz] + z_grid[iz + 1])
            a0_m, a1_m = _span_at_z(zm, w_start, w_full)
            in_wrap = (zm > w_start + 1e-5)
            is_full_m = (a1_m - a0_m) >= 359.9
            stagger_on = is_tps and (1.85 <= zm < 8.30)
            tab_even = (int(math.floor(zm / pitch_z)) % 2) == 0

            row_act = []
            for ia in range(n_a_total):
                if ia == 0 or ia == n_a_total - 1:
                    row_act.append(bool(stagger_on and tab_even))
                    continue
                if in_wrap:
                    if (not is_tps) and (not is_full_m) and (ia in (ia_182, ia_358 - 1)):
                        row_act.append(False)
                    else:
                        row_act.append(True)
                    continue
                am = 0.5 * (ang_base[ia] + ang_base[ia + 1])
                if am < a0_m or am > a1_m:
                    row_act.append(False)
                else:
                    row_act.append(True)
            active_rows.append(row_act)

        # Identificar qué vértices en el borde abierto necesitan chaflán suave
        vo_rows, vi_rows = [], []
        closed_rows = []
        for iz, z_val in enumerate(z_grid):
            r_b = _nc_cap_radius(z_val)
            alpha = _nc_cap_slope_angle(z_val)
            nr, nz_vec = math.cos(alpha), math.sin(alpha)
            off_in = off_in_fn(z_val)
            off_out = off_out_fn(z_val)

            a0_d, a1_d = _span_at_z(z_val, w_start, w_full)
            is_closed = (a1_d - a0_d) >= 359.9
            closed_rows.append(is_closed)

            if r_b < 1e-4 and is_closed:
                vo_pole = bm.verts.new((0.0, 0.0, z_val + off_out))
                vi_pole = bm.verts.new((0.0, 0.0, z_val + off_in))
                vo_pole[lay_s] = s_grid[iz]
                vi_pole[lay_s] = s_grid[iz]
                vo_rows.append([vo_pole] * (n_a_total + 1))
                vi_rows.append([vi_pole] * (n_a_total + 1))
                continue

            span_deg = a1_d - a0_d
            u_close = max(0.0, min(1.0, (span_deg - 176.0) / 184.0))
            bevel_w = (1.0 - u_close) ** 2

            # Ángulos de columna en esta Z (desplazamiento suave del contorno Catch/Double-8 o envoltura de punta)
            ang_row = list(ang_base)
            if z_val > w_start + 1e-5:
                for ia in range(ia_182, ia_358 + 1):
                    frac = (ang_base[ia] - 182.0) / 176.0
                    ang_row[ia] = a0_d + (a1_d - a0_d) * frac
            else:
                cut_lim_v = _catch_cutout_limit(z_val, is_blanket=(not is_tps))
                shift = 88.0 - cut_lim_v
                if shift > 1e-5:
                    for ia in range(ia_182, ia_358 + 1):
                        ab = ang_base[ia]
                        if ab < 192.0:
                            ang_row[ia] = ab + shift * ((192.0 - ab) / 10.0)
                        elif ab > 348.0:
                            ang_row[ia] = ab - shift * ((ab - 348.0) / 10.0)

            ro_row, ri_row = [], []
            for ia in range(n_a_total + 1):
                if is_closed and ia == ia_358:
                    # Compartir exactamente el vértice en 90 deg para costura dorsal 100% continua
                    ro_row.append(ro_row[ia_182])
                    ri_row.append(ri_row[ia_182])
                    continue
                if is_closed and (ia < ia_182 or ia > ia_358):
                    ro_row.append(None)
                    ri_row.append(None)
                    continue

                a_deg = ang_row[ia]
                ang = math.radians(a_deg)
                c, s = math.cos(ang), math.sin(ang)

                eff_off_out = off_out
                if is_tps and not is_closed:
                    # Detectar si el vértice pertenece al borde lateral/contorno Catch para chaflán limpio
                    is_edge = False
                    if z_val <= w_start + 1e-5:
                        if ia == 0 or ia == n_a_total:
                            is_edge = True
                        elif ia == ia_182 or ia == ia_358:
                            # Si en el tramo adyacente no hay pestaña escalonada, este borde es expuesto
                            has_tab_below = (iz > 0 and active_rows[iz - 1][0 if ia == ia_182 else n_a_total - 1])
                            has_tab_above = (iz < n_cz and active_rows[iz][0 if ia == ia_182 else n_a_total - 1])
                            if not (has_tab_below and has_tab_above):
                                is_edge = True
                    else:
                        if ia == ia_182 or ia == ia_358:
                            is_edge = True

                    if is_edge and bevel_w > 1e-3:
                        chamfer_out = off_in + 0.018
                        eff_off_out = off_out - bevel_w * (off_out - chamfer_out)

                ri = max(0.0, r_b + off_in * nr)
                zi = z_val + off_in * nz_vec
                ro = max(0.0, r_b + eff_off_out * nr)
                zo = z_val + eff_off_out * nz_vec

                v_o = bm.verts.new((ro * c, ro * s, zo))
                v_i = bm.verts.new((ri * c, ri * s, zi))
                v_o[lay_s] = s_grid[iz]
                v_i[lay_s] = s_grid[iz]
                ro_row.append(v_o)
                ri_row.append(v_i)
            vo_rows.append(ro_row)
            vi_rows.append(ri_row)

        # Generar caras exteriores, interiores y tapas estancas
        for iz in range(n_cz):
            both_closed = closed_rows[iz] and closed_rows[iz + 1]
            is_apex_top = (vo_rows[iz + 1][ia_182] is vo_rows[iz + 1][ia_182 + 1])
            ia_lo = ia_182 if both_closed else 0
            ia_hi = ia_358 if both_closed else n_a_total
            for ia in range(ia_lo, ia_hi):
                if not active_rows[iz][ia]:
                    continue
                v_o0, v_o1 = vo_rows[iz][ia], vo_rows[iz][ia + 1]
                v_o2, v_o3 = vo_rows[iz + 1][ia + 1], vo_rows[iz + 1][ia]
                v_i0, v_i1 = vi_rows[iz][ia], vi_rows[iz][ia + 1]
                v_i2, v_i3 = vi_rows[iz + 1][ia + 1], vi_rows[iz + 1][ia]
                if None in (v_o0, v_o1, v_o2, v_o3, v_i0, v_i1, v_i2, v_i3):
                    continue

                if is_apex_top:
                    f_o = bm.faces.new((v_o0, v_o1, v_o2))
                    f_o[lay_cap] = 0
                    f_i = bm.faces.new((v_i1, v_i0, v_i2))
                    f_i[lay_cap] = 0
                elif (not both_closed) and (
                    (0.5 * (z_grid[iz] + z_grid[iz + 1]) > w_start + 1e-5)
                    or (0.33 <= 0.5 * (z_grid[iz] + z_grid[iz + 1]) <= 1.67 and (ang_base[ia] < 192.0 or ang_base[ia + 1] > 348.0))
                ):
                    # Dividir por la diagonal más corta en zonas de desplazamiento azimutal para evitar pandeo BVH
                    if (v_o0.co - v_o2.co).length_squared <= (v_o1.co - v_o3.co).length_squared:
                        for tri_o, tri_i in (
                            ((v_o0, v_o1, v_o2), (v_i1, v_i0, v_i2)),
                            ((v_o0, v_o2, v_o3), (v_i2, v_i0, v_i3)),
                        ):
                            f_o = bm.faces.new(tri_o); f_o[lay_cap] = 0
                            f_i = bm.faces.new(tri_i); f_i[lay_cap] = 0
                    else:
                        for tri_o, tri_i in (
                            ((v_o0, v_o1, v_o3), (v_i1, v_i0, v_i3)),
                            ((v_o1, v_o2, v_o3), (v_i2, v_i1, v_i3)),
                        ):
                            f_o = bm.faces.new(tri_o); f_o[lay_cap] = 0
                            f_i = bm.faces.new(tri_i); f_i[lay_cap] = 0
                else:
                    f_o = bm.faces.new((v_o0, v_o1, v_o2, v_o3))
                    f_o[lay_cap] = 0
                    f_i = bm.faces.new((v_i1, v_i0, v_i3, v_i2))
                    f_i[lay_cap] = 0

                if iz == 0 or not active_rows[iz - 1][ia]:
                    fc = bm.faces.new((v_o0, v_i0, v_i1, v_o1))
                    fc[lay_cap] = 1
                if not is_apex_top and (iz == n_cz - 1 or not active_rows[iz + 1][ia]):
                    if (v_o3.co - v_o2.co).length > 1e-4:
                        fc = bm.faces.new((v_o2, v_i2, v_i3, v_o3))
                        fc[lay_cap] = 1

                if not both_closed:
                    left_open = (ia == 0 or not active_rows[iz][ia - 1])
                    right_open = (ia == n_a_total - 1 or not active_rows[iz][ia + 1])
                    if left_open and (v_o3 is not v_o0):
                        fc = bm.faces.new((v_o3, v_i3, v_i0, v_o0))
                        fc[lay_cap] = 1
                    if right_open and (v_o1 is not v_o2):
                        fc = bm.faces.new((v_o1, v_i1, v_i2, v_o2))
                        fc[lay_cap] = 1

        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        bad_faces = [f for f in bm.faces if f.calc_area() < 1e-9]
        if bad_faces:
            bmesh.ops.delete(bm, geom=bad_faces, context='FACES')
        loose = [v for v in bm.verts if not v.link_edges]
        for v in loose:
            bm.verts.remove(v)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

        # UVs métricas 1.0 UV = 1.0 m (meridiano + proyección planar en ápice)
        uv_l = bm.loops.layers.uv.verify()
        for f in bm.faces:
            if f[lay_cap] == 1:
                sc._assign_face_box_uv(f, uv_l, scale=1.0)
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
                    lp[uv_l].uv = (s_apex * xh, (sc.Z_NC0 + s_total) + s_apex * yh)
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
                    lp[uv_l].uv = (d_ang * max(0.28, r_xy), sc.Z_NC0 + s_here)
            if sc._face_uv_area(f, uv_l) < 1e-10:
                sc._assign_face_box_uv(f, uv_l, scale=1.0)
        bm.faces.layers.int.remove(lay_cap)
        bm.verts.layers.float.remove(lay_s)
        return bm

    bm_tps = _build_shell(
        off_in_fn=lambda z: _TPS_R_OFFSET,
        off_out_fn=lambda z: _TPS_R_OFFSET + _TPS_THICK,
        is_tps=True,
    )
    ob_tps = sc.link_mesh("NC_TPS_Shield", bm_tps, mats["tps"], coll, nc_root, smooth=True, auto_uv=None)

    def _blk_out_fn(z: float) -> float:
        if z <= 0.0:
            return _BLK_R_OUT_BASE
        if z >= 0.45:
            return _BLK_R_OUT_UPPER
        u = z / 0.45
        return _BLK_R_OUT_BASE + (_BLK_R_OUT_UPPER - _BLK_R_OUT_BASE) * (u * u * (3.0 - 2.0 * u))

    bm_blk = _build_shell(
        off_in_fn=lambda z: _BLK_R_IN,
        off_out_fn=_blk_out_fn,
        is_tps=False,
    )
    sc.link_mesh("NC_TPS_Shield_Blanket", bm_blk, mats["blanket"], coll, ob_tps, smooth=True, auto_uv=None)
    return ob_tps


# ------------------------------------------------------------------ BUILDER PRINCIPAL M4

def build_mod_07_nc(mats: dict, parent_coll, ship_root):
    """SHIP_MOD_07_NC — Nosecone V3 S43 (Z = 38.4048 -> 52.1050 m, NC_H = 13.7002 m)."""
    coll = sc.get_coll("SHIP_MOD_07_NC", parent_coll)
    nc_root = sc.make_empty("SHIP_MOD_07_NC_Root", (0.0, 0.0, sc.Z_NC0), coll, ship_root, size=1.2)

    # 1. Piel modular separable: NC_Cone_Course_01..06 + NC_Nose_Cap (100% acero 304L uniforme steel_a)
    level_zs = [0.0, 2.20, 4.40, 6.60, 8.80, 10.90, _CAP_SEAM_Z, _CAP_TOP_Z]
    for lv in range(len(level_zs) - 1):
        za, zb = level_zs[lv], level_zs[lv + 1]
        is_cap = (lv == len(level_zs) - 2)
        n_sub = 16 if is_cap else 8
        bm = bmesh.new()
        rows_out, rows_in = [], []
        v_out_apex = None
        v_in_apex = None

        for s_idx in range(n_sub + 1):
            z = za + (zb - za) * (s_idx / n_sub)
            if is_cap and s_idx == n_sub:
                v_out_apex = bm.verts.new((0.0, 0.0, _CAP_TOP_Z))
                v_in_apex = bm.verts.new((0.0, 0.0, _CAP_TOP_Z - sc.WALL_T))
                break
            r_o = _nc_cap_radius(z) if is_cap else sc.nosecone_radius(z)
            if is_cap and s_idx >= 1:
                alpha = _nc_cap_slope_angle(z)
                r_i = max(0.02, r_o - sc.WALL_T * math.cos(alpha))
                z_i = max(za, z - sc.WALL_T * math.sin(alpha))
            else:
                r_i = max(0.0, r_o - sc.WALL_T)
                z_i = z

            ro_row, ri_row = [], []
            for j in range(sc.N_SEG):
                ang = 2.0 * math.pi * j / sc.N_SEG
                c, s = math.cos(ang), math.sin(ang)
                ro_row.append(bm.verts.new((r_o * c, r_o * s, z)))
                ri_row.append(bm.verts.new((r_i * c, r_i * s, z_i)))
            rows_out.append(ro_row)
            rows_in.append(ri_row)

        n_ring_steps = len(rows_out) - 1
        for s_idx in range(n_ring_steps):
            for j in range(sc.N_SEG):
                jn = (j + 1) % sc.N_SEG
                bm.faces.new((rows_out[s_idx][j], rows_out[s_idx][jn], rows_out[s_idx + 1][jn], rows_out[s_idx + 1][j]))
                bm.faces.new((rows_in[s_idx][jn], rows_in[s_idx][j], rows_in[s_idx + 1][j], rows_in[s_idx + 1][jn]))

        if is_cap:
            for j in range(sc.N_SEG):
                jn = (j + 1) % sc.N_SEG
                bm.faces.new((rows_out[-1][j], rows_out[-1][jn], v_out_apex))
                bm.faces.new((rows_in[-1][jn], rows_in[-1][j], v_in_apex))

        for j in range(sc.N_SEG):
            jn = (j + 1) % sc.N_SEG
            bm.faces.new((rows_out[0][j], rows_in[0][j], rows_in[0][jn], rows_out[0][jn]))
            if not is_cap:
                bm.faces.new((rows_out[-1][j], rows_out[-1][jn], rows_in[-1][jn], rows_in[-1][j]))

        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        if is_cap:
            sc.apply_polar_uv(bm, scale=1.0)
        else:
            sc.apply_cylindrical_uv(bm, tile_scale_u=1.0, tile_scale_v=1.0, radius_ref=sc.R_OUT, z_offset=sc.Z_NC0)
        name_lv = "NC_Nose_Cap" if is_cap else f"NC_Cone_Course_0{lv + 1}"
        sc.link_mesh(name_lv, bm, mats["steel_a"], coll, nc_root, smooth=True, sharp_angle_deg=32.0, auto_uv=None)

        if lv > 0 and not is_cap:
            _build_ogive_weld_band(f"NC_Weld_Level_0{lv}", za, mats["weld"], coll, nc_root)
            r_frame_top = sc.nosecone_radius(za + 0.07) - sc.WALL_T - 0.006
            sc.make_internal_frame_ring(
                f"NC_Internal_Frame_0{lv}", za,
                r_in=r_frame_top, radial_depth=0.16, height=0.12, n_seg=64,
                mat=mats["stringer"], coll=coll, parent=nc_root,
            )

    _build_ogive_stringers("NC_Internal_Stringers", mats["stringer"], coll, nc_root)

    # 2. Header Tanks LOX y CH4 estancos + Collar LOX + Válvulas + Faldón calado Block 3
    _build_revolved_closed_shell(
        "NC_LOX_Header_Tank",
        [
            (9.40, 0.00), (9.40, 0.16), (9.60, 0.32), (9.90, 0.58), (10.25, 0.88),
            (10.60, 1.12), (10.85, 1.25), (11.05, 1.30), (11.30, 1.27), (11.55, 1.18),
            (11.80, 1.00), (12.00, 0.78), (12.15, 0.52), (12.25, 0.24), (12.30, 0.00),
        ],
        mats["header_lox"], coll, nc_root, n_p=48,
    )

    # Collar de unión del LOX Header Tank a NC_Internal_Frame_05
    bm_col = bmesh.new()
    uv_col = bm_col.loops.layers.uv.verify()
    r_f5_in = sc.nosecone_radius(10.97) - sc.WALL_T - 0.006 - 0.16  # ~1.649 m
    for j in range(36):
        a0 = 2.0 * math.pi * j / 36
        a1 = 2.0 * math.pi * ((j + 1) % 36) / 36
        c0, s0, c1, s1 = math.cos(a0), math.sin(a0), math.cos(a1), math.sin(a1)
        ri_c, ro_c = 1.27, 1.35
        za_c, zb_c = 10.86, 10.98
        vo0, vo1 = bm_col.verts.new((ro_c * c0, ro_c * s0, za_c)), bm_col.verts.new((ro_c * c1, ro_c * s1, za_c))
        vo2, vo3 = bm_col.verts.new((ro_c * c1, ro_c * s1, zb_c)), bm_col.verts.new((ro_c * c0, ro_c * s0, zb_c))
        vi0, vi1 = bm_col.verts.new((ri_c * c0, ri_c * s0, za_c)), bm_col.verts.new((ri_c * c1, ri_c * s1, za_c))
        vi2, vi3 = bm_col.verts.new((ri_c * c1, ri_c * s1, zb_c)), bm_col.verts.new((ri_c * c0, ri_c * s0, zb_c))
        _assign_uv_and_mat(bm_col, [
            bm_col.faces.new((vo0, vo1, vo2, vo3)),
            bm_col.faces.new((vi1, vi0, vi3, vi2)),
            bm_col.faces.new((vo0, vi0, vi1, vo1)),
            bm_col.faces.new((vo3, vo2, vi2, vi3)),
        ], 0, uv_col, scale=0.6)
    for k in range(8):
        ang = math.radians(22.5 + 45.0 * k)
        _add_strut(
            bm_col,
            Vector((1.31 * math.cos(ang), 1.31 * math.sin(ang), 10.94)),
            Vector(((r_f5_in + 0.04) * math.cos(ang), (r_f5_in + 0.04) * math.sin(ang), 10.90)),
            0.055, 0.055, 0, uv_col,
        )
    bmesh.ops.remove_doubles(bm_col, verts=bm_col.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm_col, faces=bm_col.faces)
    sc.link_mesh("NC_LOX_Header_Collar", bm_col, mats["stringer"], coll, nc_root, smooth=False, auto_uv=None)

    # Válvulas y línea de presurización superior del LOX Header Tank
    bm_lv = bmesh.new()
    uv_lv = bm_lv.loops.layers.uv.verify()
    ret_l1 = bmesh.ops.create_cone(
        bm_lv, cap_ends=True, cap_tris=False, segments=20,
        radius1=0.15, radius2=0.11, depth=0.18,
        matrix=Matrix.Translation((0.0, 0.0, 12.34)),
    )
    _assign_uv_and_mat(bm_lv, {f for v in ret_l1["verts"] for f in v.link_faces}, 0, uv_lv, scale=0.3)
    ret_l2 = bmesh.ops.create_cone(
        bm_lv, cap_ends=True, cap_tris=False, segments=16,
        radius1=0.055, radius2=0.055, depth=0.40,
        matrix=Matrix.Translation((0.0, 0.0, 12.60)),
    )
    _assign_uv_and_mat(bm_lv, {f for v in ret_l2["verts"] for f in v.link_faces}, 1, uv_lv, scale=0.3)
    ret_l3 = bmesh.ops.create_cube(
        bm_lv, size=1.0,
        matrix=Matrix.Translation((0.0, 0.0, 12.46)) @ Matrix.Diagonal((0.20, 0.18, 0.10, 1.0)),
    )
    _assign_uv_and_mat(bm_lv, {f for v in ret_l3["verts"] for f in v.link_faces}, 2, uv_lv, scale=0.3)
    ret_l4 = bmesh.ops.create_cone(
        bm_lv, cap_ends=True, cap_tris=False, segments=20,
        radius1=0.17, radius2=0.19, depth=0.07,
        matrix=Matrix.Translation((0.0, 0.0, 9.385)),
    )
    _assign_uv_and_mat(bm_lv, {f for v in ret_l4["verts"] for f in v.link_faces}, 0, uv_lv, scale=0.3)
    bmesh.ops.recalc_face_normals(bm_lv, faces=bm_lv.faces)
    sc.link_mesh(
        "NC_LOX_Header_Valves", bm_lv,
        [mats["thrust_puck"], mats["manifold_pipe"], mats["dark_mech"]],
        coll, nc_root, smooth=True, sharp_angle_deg=34.0, auto_uv=None,
    )

    _build_revolved_closed_shell(
        "NC_CH4_Header_Tank",
        [
            (5.45, 0.00), (5.45, 0.16), (5.65, 0.34), (5.80, 0.68), (6.05, 1.14),
            (6.35, 1.47), (6.70, 1.69), (7.05, 1.79), (7.25, 1.80), (7.50, 1.78),
            (7.85, 1.66), (8.20, 1.42), (8.50, 1.07), (8.70, 0.69), (8.80, 0.32), (8.84, 0.00),
        ],
        mats["header_ch4"], coll, nc_root, n_p=48,
    )

    # Colector de válvulas y línea superior del CH4 Header Tank
    bm_cv = bmesh.new()
    uv_cv = bm_cv.loops.layers.uv.verify()
    ret_c1 = bmesh.ops.create_cone(
        bm_cv, cap_ends=True, cap_tris=False, segments=20,
        radius1=0.22, radius2=0.16, depth=0.12,
        matrix=Matrix.Translation((0.0, 0.0, 5.48)),
    )
    _assign_uv_and_mat(bm_cv, {f for v in ret_c1["verts"] for f in v.link_faces}, 0, uv_cv, scale=0.3)
    ret_c2 = bmesh.ops.create_cone(
        bm_cv, cap_ends=True, cap_tris=False, segments=18,
        radius1=0.14, radius2=0.10, depth=0.10,
        matrix=Matrix.Translation((0.0, 0.0, 8.84)),
    )
    _assign_uv_and_mat(bm_cv, {f for v in ret_c2["verts"] for f in v.link_faces}, 1, uv_cv, scale=0.3)
    bmesh.ops.recalc_face_normals(bm_cv, faces=bm_cv.faces)
    sc.link_mesh(
        "NC_CH4_Header_Valves", bm_cv,
        [mats["thrust_puck"], mats["dark_mech"]],
        coll, nc_root, smooth=True, sharp_angle_deg=34.0, auto_uv=None,
    )

    _build_ch4_block3_skirt("NC_CH4_Header_Skirt", mats["stringer"], coll, nc_root)

    # 3. Bajantes continuas con camisa de vacío y fuelles criogénicos (igualadas a 04a en radios/bridas/materiales):
    #    LOX -> (+1.15, -2.10, 0.0) | CH4 -> (-1.15, -2.10, 0.0)
    #    Junta de brida con holgura limpia de ~3.4 mm bajo ret_l4 (9.350 m) y ret_c1 (5.420 m),
    #    y brida única de unión A/B en z=4.00/2.50 m con junta de ~2 mm -> 0 BVH overlap
    sc.make_vacuum_jacket_pipe(
        "NC_LOX_Header_Pipe_A",
        points=[(0.0, 0.0, 9.337), (0.0, 0.0, 9.26), (0.0, 0.0, 9.18), (1.15, -2.10, 9.12), (1.15, -2.10, 4.002)],
        radius=0.14, jacket_radius=0.155, segs=24, elbow_radius=0.22, elbow_segs=8,
        bellows_fracs=(0.35, 0.78), bellows_len=0.34, bellows_waves=6, bellows_amp=0.022,
        flange_fracs=(0.0,), flange_radius=0.20,
        mat_jacket=mats["vacuum_jacket"], mat_bellows=mats["downcomer"], mat_flange=mats["thrust_puck"],
        coll=coll, parent=nc_root,
    )
    sc.make_vacuum_jacket_pipe(
        "NC_LOX_Header_Pipe_B",
        points=[(1.15, -2.10, 4.00), (1.15, -2.10, 0.00)],
        radius=0.14, jacket_radius=0.155, segs=24, elbow_radius=0.45, elbow_segs=8,
        bellows_fracs=(0.25, 0.75), bellows_len=0.34, bellows_waves=6, bellows_amp=0.022,
        flange_fracs=(0.0, 1.0), flange_radius=0.20,
        mat_jacket=mats["vacuum_jacket"], mat_bellows=mats["downcomer"], mat_flange=mats["thrust_puck"],
        coll=coll, parent=nc_root,
    )
    sc.make_vacuum_jacket_pipe(
        "NC_CH4_Header_Pipe_A",
        points=[(0.0, 0.0, 5.407), (0.0, 0.0, 5.10), (-0.75, -1.37, 4.25), (-1.15, -2.10, 3.30), (-1.15, -2.10, 2.502)],
        radius=0.14, jacket_radius=0.155, segs=24, elbow_radius=0.45, elbow_segs=8,
        bellows_fracs=(0.30, 0.78), bellows_len=0.32, bellows_waves=6, bellows_amp=0.022,
        flange_fracs=(0.0,), flange_radius=0.20,
        mat_jacket=mats["vacuum_jacket"], mat_bellows=mats["copper"], mat_flange=mats["thrust_puck"],
        coll=coll, parent=nc_root,
    )
    sc.make_vacuum_jacket_pipe(
        "NC_CH4_Header_Pipe_B",
        points=[(-1.15, -2.10, 2.50), (-1.15, -2.10, 0.00)],
        radius=0.14, jacket_radius=0.155, segs=24, elbow_radius=0.45, elbow_segs=8,
        bellows_fracs=(0.30, 0.75), bellows_len=0.32, bellows_waves=6, bellows_amp=0.022,
        flange_fracs=(0.0, 1.0), flange_radius=0.20,
        mat_jacket=mats["vacuum_jacket"], mat_bellows=mats["copper"], mat_flange=mats["thrust_puck"],
        coll=coll, parent=nc_root,
    )

    # 4. Racks de aviónica/baterías + Bahías internas de actuadores de Forward Flaps (r <= 3.18 m)
    bm_av = bmesh.new()
    for x_r in (-0.65, 0.0, 0.65):
        for iz_m in range(4):
            bmesh.ops.create_cube(
                bm_av, size=1.0,
                matrix=Matrix.Translation((x_r, 2.25, 2.45 + iz_m * 0.42)) @ Matrix.Diagonal((0.50, 0.58, 0.32, 1.0))
            )
    bmesh.ops.recalc_face_normals(bm_av, faces=bm_av.faces)
    sc.link_mesh("NC_Avionics_Battery_Racks", bm_av, mats["accent_gold"], coll, nc_root, smooth=False)

    for side, sx in (("R", 1.0), ("L", -1.0)):
        bm_fa = bmesh.new()
        # Estrictamente interno: centro X=+-2.62, Y=+1.05 -> r_center=2.82 m, r_max <= 3.14 m (<= 3.18 m)
        bmesh.ops.create_cube(
            bm_fa, size=1.0,
            matrix=Matrix.Translation((sx * 2.62, 1.05, 6.08)) @ Matrix.Diagonal((0.40, 0.42, 0.68, 1.0))
        )
        for dz_m in (-0.20, 0.20):
            bmesh.ops.create_cone(
                bm_fa, cap_ends=True, cap_tris=False, segments=16,
                radius1=0.13, radius2=0.13, depth=0.44,
                matrix=Matrix.Translation((sx * 2.58, 1.02, 6.08 + dz_m)) @ Matrix.Rotation(math.radians(90.0), 4, 'Y')
            )
        bmesh.ops.recalc_face_normals(bm_fa, faces=bm_fa.faces)
        sc.link_mesh(f"NC_FwdFlap_ActuatorAsm_{side}", bm_fa, mats["dark_mech"], coll, nc_root, smooth=True)

    # 5. 2 Catch Fittings V3 (Z_local = 1.00 m) + Puertos doble '8' inferiores
    _build_catch_fitting_v3("NC_V3_Catch_Pin_Hero_R",  1.0, mats, coll, nc_root)
    _build_catch_fitting_v3("NC_V3_Catch_Pin_Hero_L", -1.0, mats, coll, nc_root)
    _build_double8_port("NC_Catch_Double8_Port_R", 357.15, mats, coll, nc_root)
    _build_double8_port("NC_Catch_Double8_Port_L", 182.85, mats, coll, nc_root)

    # 6. Escudo térmico TPS hexagonal + capucha 360° en punta + recortes limpios Catch Fittings + Manta
    nc_tps = _build_nc_ogive_tps_and_blanket(mats, coll, nc_root)

    # 7. Respiradero dorsal de capucha, 2 parches TPS dorsales, 4 venteos oscuros, RCS y venteo Header
    z_tv = 11.75
    r_tv = sc.nosecone_radius(z_tv) + _TPS_R_OFFSET + _TPS_THICK
    sl_tv = sc.nosecone_slope_angle(z_tv)
    bm_tv = bmesh.new()
    uv_tv = bm_tv.loops.layers.uv.verify()
    rot_tv = Matrix.Translation((0.0, r_tv, z_tv)) @ Matrix.Rotation(math.pi * 0.5, 4, 'Z') @ Matrix.Rotation(-sl_tv, 4, 'Y')
    ret_tv1 = bmesh.ops.create_cube(bm_tv, size=1.0, matrix=rot_tv @ Matrix.Diagonal((0.06, 0.24, 0.28, 1.0)))
    _assign_uv_and_mat(bm_tv, {f for v in ret_tv1["verts"] for f in v.link_faces}, 0, uv_tv, scale=0.3)
    ret_tv2 = bmesh.ops.create_cube(
        bm_tv, size=1.0,
        matrix=rot_tv @ Matrix.Translation((0.024, 0.0, -0.02)) @ Matrix.Diagonal((0.03, 0.17, 0.16, 1.0)),
    )
    _assign_uv_and_mat(bm_tv, {f for v in ret_tv2["verts"] for f in v.link_faces}, 1, uv_tv, scale=0.3)
    bmesh.ops.recalc_face_normals(bm_tv, faces=bm_tv.faces)
    sc.link_mesh("NC_Tip_Vent_Cap", bm_tv, [mats["sqd"], mats["dark_mech"]], coll, nc_root, smooth=False, auto_uv=None)

    _build_ogive_tps_patch("NC_TPS_Leeward_Patch_R", 0.80, 2.10, 28.0, 44.0, mats["tps_leeward_patch"], coll, nc_root)
    _build_ogive_tps_patch("NC_TPS_Leeward_Patch_L", 0.80, 2.10, 136.0, 152.0, mats["tps_leeward_patch"], coll, nc_root)

    _build_rounded_vent("NC_Leeward_Vent_Upper_R", 9.22,  64.0, 0.30, 0.38, mats, coll, nc_root)
    _build_rounded_vent("NC_Leeward_Vent_Upper_L", 9.22, 116.0, 0.30, 0.38, mats, coll, nc_root)
    _build_rounded_vent("NC_Leeward_Vent_Mid_R",   3.15,  68.0, 0.36, 0.44, mats, coll, nc_root)
    _build_rounded_vent("NC_Leeward_Vent_Mid_L",   3.15, 112.0, 0.36, 0.44, mats, coll, nc_root)

    for lbl, deg, z_rcs in (("Fwd_R", 50.0, 8.35), ("Fwd_L", 130.0, 8.35), ("Mid_R", 48.0, 2.65), ("Mid_L", 132.0, 2.65)):
        r_s = sc.nosecone_radius(z_rcs)
        sl_s = sc.nosecone_slope_angle(z_rcs)
        rad = math.radians(deg)
        rot_m = Matrix.Translation((r_s * math.cos(rad), r_s * math.sin(rad), z_rcs)) @ Matrix.Rotation(rad, 4, 'Z') @ Matrix.Rotation(-sl_s, 4, 'Y')
        bm_r = bmesh.new()
        bmesh.ops.create_cube(bm_r, size=1.0, matrix=rot_m @ Matrix.Translation((0.012, 0.0, 0.0)) @ Matrix.Diagonal((0.055, 0.22, 0.34, 1.0)))
        for dz_n in (-0.075, 0.075):
            bmesh.ops.create_cone(
                bm_r, cap_ends=True, cap_tris=False, segments=16,
                radius1=0.042, radius2=0.022, depth=0.075,
                matrix=rot_m @ Matrix.Translation((0.042, 0.0, dz_n)) @ Matrix.Rotation(math.radians(90.0), 4, 'Y'),
            )
        bmesh.ops.recalc_face_normals(bm_r, faces=bm_r.faces)
        sc.link_mesh(f"NC_RCS_Thruster_{lbl}", bm_r, mats["dark_mech"], coll, nc_root, smooth=True)

    r_v = sc.nosecone_radius(7.40)
    sc.make_tube("NC_Header_Cryo_Vent", (0.0, r_v + 0.045, 7.40), (0.0, r_v + 0.16, 7.29),
                 0.075, segs=16, mat=mats["dark_mech"], coll=coll, parent=nc_root)

    # 8. Gráfica exterior: EXCLUSIVAMENTE matrícula S43 bajo Catch Fittings (CERO logo X)
    _build_s43_decal("NC_Decal_S43_R",  12.0, 0.16, 0.64, mats["decal_s43"], coll, nc_root)
    _build_s43_decal("NC_Decal_S43_L", 168.0, 0.16, 0.64, mats["decal_s43"], coll, nc_root)

    return nc_root, nc_tps
