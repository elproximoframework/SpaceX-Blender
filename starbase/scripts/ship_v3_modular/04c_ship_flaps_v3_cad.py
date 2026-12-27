# -*- coding: utf-8 -*-
"""
Módulo CAD nativo — Flaps V3 (SHIP_MOD_08_FLAPS) para Starship Upper Stage Block 3 (S43 / Vuelos 15–16).
Compatible con Blender 5.1.2 (Cycles AgX y BLENDER_EEVEE), cero dependencias de glTF o `_ship_v3_hybrid_lib.blend`.

Construye mediante bmesh puro:
  - 2x Forward Flaps V3 (`Ship_Fwd_Flap_R/L_Pivot` -> `Ship_Fwd_Flap_R/L` + `GapSeal` + `Hinge_Actuators`)
    en eje inclinado +-16.79 deg, desplazados a sotavento (+Y), 0 colisiones BVH en 0°->65°,
    actuadores dual-strut expuestos y bisagras en sotavento.
  - 2x Aft Flaps V3 (`Ship_Aft_Flap_R/L_Pivot` -> `Ship_Aft_Flap_R/L` + `Clevis_Hinges` + `Aerocover` + `GapSeal`)
    con 4 pares de bisagras clevis carenadas, aerocovers con hombro TPS superior y sellos térmicos.
  - UV métrico isométrico exacto (1.0 UV = 1.0 m) en barlovento TPS, envoltura perimetral TPS y sotavento 304L,
    100% cobertura UV y 0 materiales `.001`.

Contrato de entrada:
    build_ship_flaps_v3(mats: dict, parent_coll, nc_root, ax_root) -> dict
"""
import importlib.util
import math
import os
import re
import sys
from pathlib import Path

import bpy
import bmesh
from mathutils import Matrix, Vector


def _load_ship_common():
    mod = sys.modules.get("_ship_common")
    if mod is not None:
        return mod
    mod_path = Path(__file__).resolve().with_name("02_ship_common_materials.py")
    spec = importlib.util.spec_from_file_location("_ship_common", str(mod_path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["_ship_common"] = mod
    spec.loader.exec_module(mod)
    return mod


sc = _load_ship_common()


# ------------------------------------------------------------------ CONSTANTES DE DISEÑO V3

FWD_PIVOT_WORLD_X = 3.365
FWD_PIVOT_WORLD_Y = 1.118
FWD_PIVOT_WORLD_Z = 44.968
FWD_AXIS_R = Vector((-0.2889, 0.0007, 0.9574)).normalized()
FWD_AXIS_L = Vector((+0.2889, 0.0007, 0.9574)).normalized()
FWD_HINGE_S = (-2.35, -0.10, 2.35)

AFT_PIVOT_WORLD_X = 4.720
AFT_PIVOT_WORLD_Y = 0.040
AFT_PIVOT_WORLD_Z = 6.000
AFT_AXIS = Vector((0.0, 0.0, 1.0))
AFT_HINGE_Z_WORLD = (1.15, 4.10, 7.05, 10.00)


# ------------------------------------------------------------------ HELPERS UV / NORMALES / SOLIDOS

def _orthonormal_plane_basis(plane_normal: Vector, ref_up: Vector = Vector((0.0, 0.0, 1.0))):
    """Devuelve base ortonormal (e_u, e_v) contenida en el plano con normal unitaria `plane_normal`."""
    n = plane_normal.normalized()
    proj = ref_up - ref_up.dot(n) * n
    if proj.length < 1e-6:
        proj = Vector((1.0, 0.0, 0.0)) - Vector((1.0, 0.0, 0.0)).dot(n) * n
    e_v = proj.normalized()
    e_u = e_v.cross(n).normalized()
    return e_u, e_v


def _apply_custom_zone_normals(ob, plane_n_wind: Vector, plane_n_leew: Vector):
    """Aplica normales split personalizadas Blender 5.1.2 según capa `surf_zone`
    (1: barlovento plano, 2: sotavento plano, 3: envoltura curva suave, 4: plano por cara)."""
    me = ob.data
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    zone_attr = me.attributes.get("surf_zone")
    if zone_attr is None:
        me.update()
        return

    zones = [zone_attr.data[p.index].value for p in me.polygons]
    z1_verts = set()
    vert_z3_polys = {}
    for p in me.polygons:
        zp = zones[p.index]
        if zp == 1:
            z1_verts.update(p.vertices)
        if zp in (1, 3):
            for vi in p.vertices:
                vert_z3_polys.setdefault(vi, []).append(p)

    loop_norms = [None] * len(me.loops)
    for p in me.polygons:
        z_id = zones[p.index]
        pn = Vector(p.normal)
        for li in p.loop_indices:
            if z_id == 1:
                loop_norms[li] = plane_n_wind
            elif z_id == 2:
                loop_norms[li] = plane_n_leew
            elif z_id == 3:
                vi = me.loops[li].vertex_index
                if vi in z1_verts:
                    # En la costura k=0 compartida con zone 1, igualar exactamente a plane_n_wind (< 1 deg)
                    loop_norms[li] = plane_n_wind
                else:
                    acc = Vector((0.0, 0.0, 0.0))
                    for np_poly in vert_z3_polys.get(vi, (p,)):
                        nz = zones[np_poly.index]
                        if nz == 3:
                            acc += Vector(np_poly.normal) * max(1e-4, np_poly.area)
                    loop_norms[li] = acc.normalized() if acc.length > 1e-6 else pn
            else:
                loop_norms[li] = pn

    me.normals_split_custom_set(loop_norms)
    me.attributes.remove(zone_attr)
    me.update()


def _ensure_100pct_uvs(bm: bmesh.types.BMesh, scale: float = 1.0):
    uv_layer = bm.loops.layers.uv.verify()
    bm.normal_update()
    for f in bm.faces:
        if sc._face_uv_area(f, uv_layer) < 1e-10:
            sc._assign_face_box_uv(f, uv_layer, scale=scale)


def _add_prism_box(bm: bmesh.types.BMesh, center: Vector, size: Vector, mat_idx: int,
                   rot_euler=(0.0, 0.0, 0.0), lay_zone=None, zone_id: int = 4):
    M = (Matrix.Translation(center)
         @ Matrix.Rotation(rot_euler[2], 4, 'Z')
         @ Matrix.Rotation(rot_euler[1], 4, 'Y')
         @ Matrix.Rotation(rot_euler[0], 4, 'X')
         @ Matrix.Diagonal((size.x, size.y, size.z, 1.0)))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=M)
    verts = set(res["verts"])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx
            if lay_zone is not None:
                f[lay_zone] = zone_id


def _add_cyl_segment(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, r1: float, r2: float,
                     segs: int, mat_idx: int, cap_ends: bool = True, lay_zone=None, zone_id: int = 3):
    v0, v1 = Vector(p0), Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-5:
        return
    mid = (v0 + v1) * 0.5
    q = Vector((0.0, 0.0, 1.0)).rotation_difference(dv.normalized())
    M = Matrix.Translation(mid) @ q.to_matrix().to_4x4()
    res = bmesh.ops.create_cone(
        bm,
        cap_ends=cap_ends,
        cap_tris=False,
        segments=max(8, int(segs)),
        radius1=r1,
        radius2=r2,
        depth=length,
        matrix=M,
    )
    verts = set(res["verts"])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx
            if lay_zone is not None:
                if abs(f.normal.dot(dv.normalized())) > 0.90:
                    f[lay_zone] = 4
                else:
                    f[lay_zone] = zone_id


def _assign_box_uv_by_zone(bm: bmesh.types.BMesh, scale: float = 1.0):
    uv_layer = bm.loops.layers.uv.verify()
    bm.normal_update()
    for f in bm.faces:
        sc._assign_face_box_uv(f, uv_layer, scale=scale)


# ------------------------------------------------------------------ CONSTRUCTOR DE PALA DE FLAP V3

def _round_corners_2d(pts_2d: list, corner_specs: dict) -> list:
    """Suaviza vértices de esquina específicos de un polígono 2D abierto `(x, z)` mediante arcos circulares/chaflán.
    `corner_specs`: dict {idx: (radius_m, n_subdivs)}."""
    n = len(pts_2d)
    out = []
    for i in range(n):
        p = Vector((pts_2d[i][0], pts_2d[i][1]))
        if i in corner_specs and 0 < i < n - 1:
            rad, n_sub = corner_specs[i]
            p_prev = Vector((pts_2d[i - 1][0], pts_2d[i - 1][1]))
            p_next = Vector((pts_2d[i + 1][0], pts_2d[i + 1][1]))
            d1 = (p_prev - p)
            d2 = (p_next - p)
            l1, l2 = d1.length, d2.length
            if l1 > 1e-4 and l2 > 1e-4:
                u1, u2 = d1 / l1, d2 / l2
                trim = min(rad, l1 * 0.42, l2 * 0.42)
                a_pt = p + u1 * trim
                b_pt = p + u2 * trim
                for k in range(n_sub + 1):
                    t = k / n_sub
                    # Curva Bézier cuadrática C1 con punto de control en esquina
                    q = (1.0 - t) ** 2 * a_pt + 2.0 * (1.0 - t) * t * p + t ** 2 * b_pt
                    out.append((q.x, q.y))
                continue
        out.append((p.x, p.y))
    return out


def _subdivide_polyline_2d(pts: list, max_step: float = 0.55) -> list:
    """Subdivide segmentos largos manteniendo las esquinas exactas."""
    out = []
    for i in range(len(pts) - 1):
        ax, az = pts[i]
        bx, bz = pts[i + 1]
        dist = math.hypot(bx - ax, bz - az)
        n_div = max(1, int(math.ceil(dist / max_step)))
        for k in range(n_div):
            t = k / n_div
            out.append((ax + (bx - ax) * t, az + (bz - az) * t))
    out.append(pts[-1])
    return out


def _compute_2d_inward_normals(pts: list, is_ccw: bool = True) -> list:
    """Normales unitarias hacia el interior del polígono (apuntando hacia la raíz/centro) en cada estación."""
    n = len(pts)
    norms = []
    for i in range(n):
        if i == 0:
            t = Vector((pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]))
        elif i == n - 1:
            t = Vector((pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1]))
        else:
            t1 = Vector((pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]))
            t2 = Vector((pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]))
            t = (t1.normalized() if t1.length > 1e-6 else Vector((0, 0))) + (
                t2.normalized() if t2.length > 1e-6 else Vector((0, 0))
            )
        if t.length < 1e-6:
            t = Vector((1.0, 0.0))
        t.normalize()
        # Si recorremos en sentido horario desde arriba-raíz -> borde ataque -> punta -> borde salida -> abajo-raíz:
        # CCW: izquierda de t es interior; CW: derecha de t es interior
        n_in = Vector((-t.y, t.x)) if is_ccw else Vector((t.y, -t.x))
        norms.append(n_in.normalized())
    return norms


def _build_flap_blade_mesh(
    name: str,
    side: str,
    outer_pts_2d: list,
    edge_kind: list,
    ht_fn,
    yc_fn,
    clevis_zs: tuple,
    clevis_x_range: tuple,
    clevis_y_range: tuple,
    clevis_half_h: float,
    mats: dict,
    coll,
    parent_piv,
    wrap_inset_le: float = 0.145,
    wrap_inset_tip: float = 0.115,
    n_arc_wrap: int = 6,
):
    """Construye la pala CAD V3 con:
      - Cara de barlovento plana exacta en TPS hexagonal (1.0 UV = 1.0 m)
      - Cara de sotavento plana exacta en acero 304L (1.0 UV = 1.0 m)
      - Envoltura curva continua TPS alrededor de borde de ataque, punta y borde inferior
        con desenrollado métrico exacto (u_seam + sigma * n_out_2d) sin costuras partidas
      - Lengüetas clevis lado-flap dentro del radio de bisagra (d_perp <= 0.35 m)
      - Normales split personalizadas Blender 5.1.2 (cero facetado / cero bowing especular).
    """
    sx = 1.0 if side == "R" else -1.0
    n_pts = len(outer_pts_2d)

    # Verificar orientación en plano (x_abs, z): si va de top-root -> LE -> tip -> TE -> bot-root,
    # va en sentido horario (CW) -> interior está a la izquierda? No:
    # Top-root (0.22, +3) -> tip (3.3, -2) -> bot-root (0.22, -3) tiene area signada negativa (CW).
    # En CW, el interior (hacia x_root) queda a la DERECHA de t: (t.y, -t.x)?
    # Comprobemos: t = (0, -1) en punta -> (t.y, -t.x) = (-1, 0) apunta hacia -x (interior!). Correcto!
    signed_area = 0.0
    for i in range(n_pts):
        ax, az = outer_pts_2d[i]
        bx, bz = outer_pts_2d[(i + 1) % n_pts]
        signed_area += ax * bz - bx * az
    is_ccw = signed_area > 0.0
    in_norms = _compute_2d_inward_normals(outer_pts_2d, is_ccw=is_ccw)

    # Calcular geometría de estaciones en sección transversal (en +X canónico primero, luego reflejamos si L)
    # Capas por estación:
    #   k = 0: límite en cara barlovento plana (`steel_inset` respecto a outer) -> transición TPS plano a TPS curvo
    #   k = 1..n_arc_wrap-1: arco elíptico alrededor del borde exterior (outer_pts_2d[i] en k_mid)
    #   k = n_arc_wrap: borde de terminación de TPS en cara sotavento (`steel_inset` en cara sotavento)
    #   Nota: en estaciones extremas (i=0 raíz sup, i=n_pts-1 raíz inf), se mantiene el inset suave.
    bm = bmesh.new()
    lay_zone = bm.faces.layers.int.new("surf_zone")
    uv_layer = bm.loops.layers.uv.verify()

    # Índices de materiales: 0 = tps, 1 = steel_a, 2 = dark_mech
    mat_list = [mats["tps"], mats["steel_a"], mats["dark_mech"]]

    # Calcular las curvas interiores (borde de la placa plana 304L en sotavento y límite plano en barlovento)
    # Suavizar el cambio entre `wrap_inset_le` y `wrap_inset_tip` para evitar escalones en las esquinas
    raw_insets = [wrap_inset_le if edge_kind[i] == "LE" else wrap_inset_tip for i in range(n_pts)]
    inset_vals = []
    for i in range(n_pts):
        w_sum, v_sum = 0.0, 0.0
        for j in range(max(0, i - 2), min(n_pts, i + 3)):
            w = 1.0 / (1.0 + abs(j - i))
            w_sum += w
            v_sum += w * raw_insets[j]
        inset_vals.append(v_sum / w_sum)

    inner_pts_2d = []
    for i in range(n_pts):
        ox, oz = outer_pts_2d[i]
        nx_in, nz_in = in_norms[i]
        ins = inset_vals[i]
        # Mantener extremos en x_root sin rebasar la raíz
        ix = ox + nx_in * ins
        iz = oz + nz_in * ins
        if i == 0 or i == n_pts - 1:
            ix = ox
            iz = oz + (-ins if i == 0 else ins)
        else:
            ix = max(outer_pts_2d[0][0] + 0.02, ix)
        inner_pts_2d.append((ix, iz))

    # Puntos exactos sobre los planos de barlovento y sotavento (en coordenadas locales de R; se multiplica X por sx)
    def _pt_wind(x_a, z_v):
        return Vector((sx * x_a, yc_fn(x_a, z_v) - ht_fn(x_a, z_v), z_v))

    def _pt_leew(x_a, z_v):
        return Vector((sx * x_a, yc_fn(x_a, z_v) + ht_fn(x_a, z_v), z_v))

    # Construir matriz de vértices del ribete curvo [i][k], k = 0..n_arc_wrap
    # k = 0 en plano barlovento (inner_pts_2d[i])
    # k = n_arc_wrap en plano sotavento (inner_pts_2d[i])
    # k intermedios forman una semi-elipse tangente desde inner hasta outer en Y = yc
    wrap_rings = []
    wrap_sigma = []
    for i in range(n_pts):
        ox, oz = outer_pts_2d[i]
        ix, iz = inner_pts_2d[i]
        ht_out = ht_fn(ox, oz)
        yc_out = yc_fn(ox, oz)
        ht_in = ht_fn(ix, iz)
        yc_in = yc_fn(ix, iz)

        row_verts = []
        row_pts = []
        for k in range(n_arc_wrap + 1):
            phi = -math.pi * 0.5 + math.pi * (k / n_arc_wrap)
            # cos(phi) in [0..1..0], sin(phi) in [-1..0..+1]
            c_phi = math.cos(phi)
            s_phi = math.sin(phi)
            # Para k=0 -> exacto en plano barlovento en inner; k=n_arc_wrap -> exacto en plano sotavento en inner
            if k == 0:
                p = Vector((sx * ix, yc_in - ht_in, iz))
            elif k == n_arc_wrap:
                p = Vector((sx * ix, yc_in + ht_in, iz))
            else:
                px = ix + (ox - ix) * c_phi
                pz = iz + (oz - iz) * c_phi
                ht_here = ht_in * (1.0 - c_phi) + ht_out * c_phi
                yc_here = yc_in * (1.0 - c_phi) + yc_out * c_phi
                py = yc_here + ht_here * s_phi
                p = Vector((sx * px, py, pz))
            row_pts.append(p)
            row_verts.append(bm.verts.new(p))

        # Longitud de arco acumulada desde k=0 (seam en barlovento) en metros
        sigs = [0.0]
        for k in range(1, n_arc_wrap + 1):
            sigs.append(sigs[-1] + (row_pts[k] - row_pts[k - 1]).length)
        wrap_rings.append(row_verts)
        wrap_sigma.append(sigs)

    # Calcular normales analíticas exactas de los planos barlovento y sotavento
    p_w0 = _pt_wind(outer_pts_2d[0][0], outer_pts_2d[0][1])
    p_w1 = _pt_wind(outer_pts_2d[n_pts // 2][0], outer_pts_2d[n_pts // 2][1])
    p_w2 = _pt_wind(outer_pts_2d[-1][0], outer_pts_2d[-1][1])
    n_wind = (p_w1 - p_w0).cross(p_w2 - p_w0)
    if n_wind.y > 0.0:
        n_wind = -n_wind
    n_wind.normalize()

    p_l0 = _pt_leew(outer_pts_2d[0][0], outer_pts_2d[0][1])
    p_l1 = _pt_leew(outer_pts_2d[n_pts // 2][0], outer_pts_2d[n_pts // 2][1])
    p_l2 = _pt_leew(outer_pts_2d[-1][0], outer_pts_2d[-1][1])
    n_leew = (p_l1 - p_l0).cross(p_l2 - p_l0)
    if n_leew.y < 0.0:
        n_leew = -n_leew
    n_leew.normalize()

    eu_w, ev_w = _orthonormal_plane_basis(n_wind)
    eu_l, ev_l = _orthonormal_plane_basis(n_leew)

    # Centro de referencia en plano barlovento (para orientar normal saliente 2D en las tiras de envoltura)
    pts_w_in_2d = [Vector((wrap_rings[i][0].co.dot(eu_w), wrap_rings[i][0].co.dot(ev_w))) for i in range(n_pts)]
    center_w_2d = sum(pts_w_in_2d, Vector((0.0, 0.0))) / max(1, n_pts)

    # Desenrollado isométrico local de tira por incremento de arco (ds_t, ds_n) desde k=0 (costura exacta con zone 1)
    k_mid = n_arc_wrap // 2
    wrap_uv_grid = [[pts_w_in_2d[i].copy()] for i in range(n_pts)]
    for i in range(n_pts):
        i_prev = max(0, i - 1)
        i_next = min(n_pts - 1, i + 1)
        t_2d = pts_w_in_2d[i_next] - pts_w_in_2d[i_prev]
        if t_2d.length < 1e-6:
            t_2d = Vector((1.0, 0.0))
        t_2d.normalize()
        cand_a = Vector((-t_2d.y, t_2d.x))
        cand_b = Vector((t_2d.y, -t_2d.x))
        p_out_2d = Vector((_pt_wind(outer_pts_2d[i][0], outer_pts_2d[i][1]).dot(eu_w),
                           _pt_wind(outer_pts_2d[i][0], outer_pts_2d[i][1]).dot(ev_w)))
        ref_dir = p_out_2d - pts_w_in_2d[i]
        if ref_dir.length < 1e-6:
            ref_dir = pts_w_in_2d[i] - center_w_2d
        # n_out_2d debe ser ortogonal a t_2d para que (t_2d, n_out_2d) sea base ortonormal isométrica
        n_out_2d = (cand_a if cand_a.dot(ref_dir) >= cand_b.dot(ref_dir) else cand_b).normalized()

        for k in range(n_arc_wrap):
            dp = wrap_rings[i][k + 1].co - wrap_rings[i][k].co
            t_3d_k = wrap_rings[i_next][k].co - wrap_rings[i_prev][k].co
            if t_3d_k.length < 1e-6:
                t_3d_k = Vector((0.0, 0.0, -1.0))
            t_3d_k.normalize()
            ds_t = dp.dot(t_3d_k)
            ds_n = (dp - ds_t * t_3d_k).length
            sign_n = 1.0 if k < k_mid else -1.0
            wrap_uv_grid[i].append(wrap_uv_grid[i][k] + ds_t * t_2d + (sign_n * ds_n) * n_out_2d)

    # 1) Caras de la envoltura perimetral TPS (i = 0..n_pts-2, k = 0..n_arc_wrap-1)
    for i in range(n_pts - 1):
        for k in range(n_arc_wrap):
            v00 = wrap_rings[i][k]
            v10 = wrap_rings[i + 1][k]
            v11 = wrap_rings[i + 1][k + 1]
            v01 = wrap_rings[i][k + 1]
            # Orientación según lado R/L para normal saliente
            verts_f = (v00, v10, v11, v01) if side == "R" else (v10, v00, v01, v11)
            f = bm.faces.new(verts_f)
            f.material_index = 0  # mats["tps"]
            f[lay_zone] = 3
            uv_map = {
                v00: wrap_uv_grid[i][k],
                v10: wrap_uv_grid[i + 1][k],
                v11: wrap_uv_grid[i + 1][k + 1],
                v01: wrap_uv_grid[i][k + 1],
            }
            for lp in f.loops:
                lp[uv_layer].uv = uv_map[lp.vert]

    # 2) Cara plana interior de barlovento (TPS, zone 1) y cara plana interior de sotavento (304L, zone 2)
    x_root = outer_pts_2d[0][0]
    z_root_top = inner_pts_2d[0][1]
    z_root_bot = inner_pts_2d[-1][1]
    n_root_segs = max(6, n_pts // 3)
    root_w_verts = [wrap_rings[-1][0]]
    root_l_verts = [wrap_rings[-1][-1]]
    root_pts_2d = [(x_root, z_root_bot)]
    for ir in range(1, n_root_segs):
        t = ir / n_root_segs
        zr = z_root_bot + (z_root_top - z_root_bot) * t
        root_pts_2d.append((x_root, zr))
        root_w_verts.append(bm.verts.new(_pt_wind(x_root, zr)))
        root_l_verts.append(bm.verts.new(_pt_leew(x_root, zr)))
    root_w_verts.append(wrap_rings[0][0])
    root_l_verts.append(wrap_rings[0][-1])
    root_pts_2d.append((x_root, z_root_top))

    # Tapa plana de raíz (x = x_root) cerrando la piel barlovento->sotavento y las 2 esquinas TPS de raíz (0 y -1)
    # 2a) Tapas finales de la envoltura TPS en i=0 (arriba-raíz) e i=n_pts-1 (abajo-raíz)
    v_mid_top = None
    v_mid_bot = None
    for idx_end, is_top in ((0, True), (n_pts - 1, False)):
        ring_end = wrap_rings[idx_end]
        ix_e, iz_e = inner_pts_2d[idx_end]
        v_mid = bm.verts.new(Vector((sx * ix_e, yc_fn(ix_e, iz_e), iz_e)))
        if is_top:
            v_mid_top = v_mid
        else:
            v_mid_bot = v_mid
        for k in range(n_arc_wrap):
            va, vb = ring_end[k], ring_end[k + 1]
            if is_top:
                fc = bm.faces.new((va, vb, v_mid) if side == "R" else (vb, va, v_mid))
            else:
                fc = bm.faces.new((vb, va, v_mid) if side == "R" else (va, vb, v_mid))
            fc.material_index = 2  # dark_mech en junta raíz
            fc[lay_zone] = 4
            sc._assign_face_box_uv(fc, uv_layer, scale=1.0)

    # 2b) Cara vertical de raíz entre root_w_verts y root_l_verts (cerrando x = x_root sin T-junctions)
    n_rw = len(root_w_verts) - 1
    for ir in range(n_rw):
        vw0, vw1 = root_w_verts[ir], root_w_verts[ir + 1]
        vl0, vl1 = root_l_verts[ir], root_l_verts[ir + 1]
        if ir == 0:
            # Conectar borde inferior (vw0 -> vl0) pasando por v_mid_bot para eliminar T-junction
            tri_list = (
                (vw0, vw1, v_mid_bot),
                (vw1, vl1, v_mid_bot),
                (vl1, vl0, v_mid_bot),
            )
            for t_verts in tri_list:
                fr = bm.faces.new(t_verts if side == "R" else t_verts[::-1])
                fr.material_index = 2
                fr[lay_zone] = 4
                sc._assign_face_box_uv(fr, uv_layer, scale=1.0)
        elif ir == n_rw - 1:
            # Conectar borde superior (vw1 -> vl1) pasando por v_mid_top para eliminar T-junction
            tri_list = (
                (vw0, vw1, v_mid_top),
                (vw0, v_mid_top, vl0),
                (v_mid_top, vl1, vl0),
            )
            for t_verts in tri_list:
                fr = bm.faces.new(t_verts if side == "R" else t_verts[::-1])
                fr.material_index = 2
                fr[lay_zone] = 4
                sc._assign_face_box_uv(fr, uv_layer, scale=1.0)
        else:
            verts_r = (vw0, vw1, vl1, vl0) if side == "R" else (vw1, vw0, vl0, vl1)
            fr = bm.faces.new(verts_r)
            fr.material_index = 2  # mats["dark_mech"]
            fr[lay_zone] = 4
            sc._assign_face_box_uv(fr, uv_layer, scale=1.0)

    # 2c) Relleno estanco de la cara barlovento (zone 1, TPS) y cara sotavento (zone 2, Steel 304L)
    # Bucle cerrado del contorno interior: wrap_rings[0..n_pts-1] seguido de root_verts[1..-2]
    poly_w = [wrap_rings[i][0] for i in range(n_pts)] + root_w_verts[1:-1]
    poly_l = [wrap_rings[i][-1] for i in range(n_pts)] + root_l_verts[1:-1]

    # Triangulación segura del polígono 2D proyectado usando mathutils.geometry.tessellate_polygon
    from mathutils.geometry import tessellate_polygon
    poly_2d_loop = [Vector((v.co.x * sx, v.co.z)) for v in poly_w]
    tris = tessellate_polygon([poly_2d_loop])

    for i0, i1, i2 in tris:
        # Barlovento (mirando hacia -Y)
        va, vb, vc = poly_w[i0], poly_w[i1], poly_w[i2]
        # Asegurar normal hacia -Y
        n_test = (vb.co - va.co).cross(vc.co - va.co)
        fw = bm.faces.new((va, vb, vc) if n_test.y <= 0.0 else (va, vc, vb))
        fw.material_index = 0  # mats["tps"]
        fw[lay_zone] = 1
        for lp in fw.loops:
            lp[uv_layer].uv = (lp.vert.co.dot(eu_w), lp.vert.co.dot(ev_w))

        # Sotavento (mirando hacia +Y)
        la, lb, lc = poly_l[i0], poly_l[i1], poly_l[i2]
        n_test_l = (lb.co - la.co).cross(lc.co - la.co)
        fl = bm.faces.new((la, lb, lc) if n_test_l.y >= 0.0 else (la, lc, lb))
        fl.material_index = 1  # mats["steel_a"]
        fl[lay_zone] = 2
        for lp in fl.loops:
            lp[uv_layer].uv = (lp.vert.co.dot(eu_l), lp.vert.co.dot(ev_l))

    # 3) Lengüetas clevis lado-flap (dentro de d_perp <= 0.35 m para encajar con bisagras de casco)
    cx0, cx1 = clevis_x_range
    cy0, cy1 = clevis_y_range
    c_mid_x = 0.5 * (cx0 + cx1)
    c_mid_y = 0.5 * (cy0 + cy1)
    c_sx = abs(cx1 - cx0)
    c_sy = abs(cy1 - cy0)
    for zh in clevis_zs:
        _add_prism_box(
            bm,
            Vector((sx * c_mid_x, c_mid_y, zh)),
            Vector((c_sx, c_sy, clevis_half_h * 2.0)),
            mat_idx=2,  # mats["dark_mech"]
            lay_zone=lay_zone,
            zone_id=4,
        )
        # Pasador/casquillo de unión en la raíz de la lengüeta
        _add_cyl_segment(
            bm,
            Vector((sx * (cx0 + 0.015), c_mid_y, zh - clevis_half_h * 1.15)),
            Vector((sx * (cx0 + 0.015), c_mid_y, zh + clevis_half_h * 1.15)),
            r1=0.038,
            r2=0.038,
            segs=12,
            mat_idx=2,
            lay_zone=lay_zone,
            zone_id=4,
        )

    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    _ensure_100pct_uvs(bm, scale=1.0)

    ob = sc.link_mesh(name, bm, mat_list, coll, parent_piv, smooth=True, sharp_angle_deg=None, auto_uv=None)
    _apply_custom_zone_normals(ob, n_wind, n_leew)
    return ob


# ------------------------------------------------------------------ FORWARD FLAPS V3

def _build_forward_flaps_v3(mats: dict, flaps_coll, nc_root):
    pivots = {}

    # Planforma V3 fiel a Imágenes 1 & 4 (en espacio local del pivote inclinado +-16.79 deg):
    # - Raíz en x_abs = 0.27 m (holgura >= 0.03 m a 65 deg y 0 colisiones en 67 deg / d_perp > 0.0)
    # - Borde de ataque inclinado de (0.27, +3.05) hasta hombro exterior (3.25, -2.10)
    # - Punta exterior casi vertical en mundo: (3.25, -2.10) -> (2.92, -3.98) con esquinas redondeadas
    # - Borde inferior casi horizontal en mundo: (2.92, -3.98) -> (0.27, -3.05)
    raw_fwd = [
        (0.27, +3.05),   # 0: raíz superior (borde ataque)
        (3.25, -2.10),   # 1: esquina hombro superior exterior
        (2.92, -3.98),   # 2: esquina inferior exterior
        (0.27, -3.05),   # 3: raíz inferior (borde salida)
    ]
    rounded_fwd = _round_corners_2d(raw_fwd, {1: (0.48, 6), 2: (0.48, 6)})
    # Etiquetar tipo de borde antes de subdividir:
    sub_pts = _subdivide_polyline_2d(rounded_fwd, max_step=0.55)
    kinds = []
    for x_p, z_p in sub_pts:
        # Borde inferior recto (x < 2.25) es TE; esquinas y resto son LE/Tip para evitar saltos en esquina 2
        z_te_line = -3.05 + (-3.98 - (-3.05)) * ((x_p - 0.27) / max(1e-4, 2.92 - 0.27))
        if z_p <= z_te_line + 0.12 and x_p < 2.25:
            kinds.append("TE")
        else:
            kinds.append("LE")

    def _fwd_ht(x_a, z_v):
        # Plano lineal exacto (27 cm raíz -> ~8.5 cm punta) para garantizar 0 alabeo y UV 1:1 exacto
        return 0.135 - 0.0295 * (x_a - 0.22) + 0.0020 * z_v

    def _fwd_yc(x_a, z_v):
        # Ligero desplazamiento -1 cm para holgura >= 0.03 m en sotavento a 65-67 deg contra NC_Weld_Level_03
        return -0.010

    for side, sx, axis_world in (("R", 1.0, FWD_AXIS_R), ("L", -1.0, FWD_AXIS_L)):
        p_world = Vector((sx * FWD_PIVOT_WORLD_X, FWD_PIVOT_WORLD_Y, FWD_PIVOT_WORLD_Z))
        z_ax = axis_world.normalized()
        y_ref = Vector((0.0, 1.0, 0.0))
        x_ax = y_ref.cross(z_ax).normalized()
        y_ax = z_ax.cross(x_ax).normalized()
        rot_mat = Matrix((
            (x_ax.x, y_ax.x, z_ax.x, 0.0),
            (x_ax.y, y_ax.y, z_ax.y, 0.0),
            (x_ax.z, y_ax.z, z_ax.z, 0.0),
            (0.0,    0.0,    0.0,    1.0),
        ))
        piv_local = p_world - nc_root.location
        piv = sc.make_empty(f"Ship_Fwd_Flap_{side}_Pivot", piv_local, flaps_coll, nc_root, size=0.8)
        piv.rotation_euler = rot_mat.to_euler()
        pivots[f"fwd_{side.lower()}_piv"] = piv

        # 1. Pala Forward Flap V3
        _build_flap_blade_mesh(
            name=f"Ship_Fwd_Flap_{side}",
            side=side,
            outer_pts_2d=sub_pts,
            edge_kind=kinds,
            ht_fn=_fwd_ht,
            yc_fn=_fwd_yc,
            clevis_zs=FWD_HINGE_S,
            clevis_x_range=(0.175, 0.305),
            clevis_y_range=(-0.02, 0.06),
            clevis_half_h=0.085,
            mats=mats,
            coll=flaps_coll,
            parent_piv=piv,
            wrap_inset_le=0.105,
            wrap_inset_tip=0.095,
            n_arc_wrap=6,
        )

        # 2. Sello térmico de brecha en perfil D/creciente exterior (r_min >= 0.210 m, x_loc >= 0.188 m)
        # Mantiene 0 colisiones con casco M4 y Hinge_Actuators en 0->67 deg (strict d_perp > 0.0 m)
        bm_gs = bmesh.new()
        gs_profile = [
            (0.268, -0.125),
            (0.210, -0.118),
            (0.190, -0.096),
            (0.202, -0.062),
            (0.212, -0.022),
            (0.214, +0.018),
            (0.268, +0.025),
            (0.268, -0.050),
        ]
        gs_z_secs = [-2.96, -2.04, -1.96, -1.04, -0.96, -0.04, 0.04, 0.96, 1.04, 1.96, 2.04, 2.96]
        gs_rings = []
        for zg in gs_z_secs:
            is_rib = abs(abs(zg) - 2.0) < 0.05 or abs(abs(zg) - 1.0) < 0.05 or abs(zg) < 0.05
            bulge = 0.002 if is_rib else 0.0
            pts_g = [
                Vector((sx * (px - bulge if px < 0.26 else px), py + (bulge if py > 0 else -bulge), zg))
                for px, py in gs_profile
            ]
            ordered_g = pts_g if sx > 0 else pts_g[::-1]
            gs_rings.append([bm_gs.verts.new(p) for p in ordered_g])
        n_gp = len(gs_profile)
        for iz in range(len(gs_rings) - 1):
            for j in range(n_gp):
                jn = (j + 1) % n_gp
                bm_gs.faces.new((gs_rings[iz][j], gs_rings[iz][jn], gs_rings[iz + 1][jn], gs_rings[iz + 1][j]))
        bm_gs.faces.new(gs_rings[0][::-1])
        bm_gs.faces.new(gs_rings[-1])
        bmesh.ops.recalc_face_normals(bm_gs, faces=bm_gs.faces)
        sc.apply_box_uv(bm_gs, scale=1.0)
        sc.link_mesh(f"Ship_Fwd_Flap_{side}_GapSeal", bm_gs, mats["dark_mech"], flaps_coll, piv, smooth=True, auto_uv=None)

        # 3. Bisagras expuestas y actuadores dual-strut en sotavento (parentado a nc_root, r_max <= 0.204 m < 0.210 m)
        bm_ha = bmesh.new()
        # Slots: 0 = dark_mech, 1 = actuator, 2 = manifold_pipe (pasadores/vástagos metálicos)
        ha_mats = [mats["dark_mech"], mats["actuator"], mats["manifold_pipe"]]
        piv_to_nc = Matrix.Translation(piv_local) @ rot_mat

        def _p_nc(xl, yl, zl):
            return piv_to_nc @ Vector((sx * xl, yl, zl))

        # 3 ménsulas de bisagra en s = -2.35, -0.10, +2.35
        for s_h in FWD_HINGE_S:
            p_axis = _p_nc(0.11, 0.03, s_h)
            z_nc_here = max(0.2, min(sc.NC_H - 0.2, p_axis.z))
            r_hull_here = sc.nosecone_radius(z_nc_here)
            ang_hull = math.atan2(p_axis.y, p_axis.x)
            # Anclaje dentro de la pared de la ojiva (r - 0.10 m) hasta la horquilla de bisagra
            p_wall = Vector(((r_hull_here - 0.10) * math.cos(ang_hull),
                             (r_hull_here - 0.10) * math.sin(ang_hull),
                             p_axis.z))
            # Brazo estructural de bisagra (2 placas paralelas + tambor)
            for ds in (-0.115, +0.115):
                p_a = _p_nc(0.12, 0.025, s_h + ds)
                p_b = p_wall + Vector((0.0, 0.0, ds * 0.9))
                _add_cyl_segment(bm_ha, p_b, p_a, 0.052, 0.042, 10, mat_idx=0)
            # Pasador metálico brillante de bisagra
            _add_cyl_segment(
                bm_ha,
                _p_nc(0.12, 0.025, s_h - 0.16),
                _p_nc(0.12, 0.025, s_h + 0.16),
                0.038,
                0.038,
                14,
                mat_idx=2,
            )
            # Collarín de sujeción en raíz de ménsula
            _add_cyl_segment(
                bm_ha,
                _p_nc(0.03, 0.09, s_h - 0.08),
                _p_nc(0.03, 0.09, s_h + 0.08),
                0.058,
                0.058,
                12,
                mat_idx=0,
            )

        # Espina dorsal gemela de tubos de par a lo largo del eje de bisagra en sotavento (Imágenes 1 y 4)
        for dy_t in (0.105, 0.165):
            _add_cyl_segment(
                bm_ha,
                _p_nc(0.02, dy_t, -2.42),
                _p_nc(0.02, dy_t, +2.42),
                0.030,
                0.030,
                10,
                mat_idx=0,
            )
            # Anillos abrazadera metálicos en las 3 estaciones
            for s_h in FWD_HINGE_S:
                _add_cyl_segment(
                    bm_ha,
                    _p_nc(0.02, dy_t, s_h - 0.05),
                    _p_nc(0.02, dy_t, s_h + 0.05),
                    0.038,
                    0.038,
                    10,
                    mat_idx=2,
                )

        # Conjunto actuador inferior dual-strut (doble puntal inclinado como en Imagen 4)
        z_base_lo = 3.78
        r_base_lo = sc.nosecone_radius(z_base_lo)
        for i_st, ang_deg_off in enumerate((-3.2, +3.2)):
            ang_st = math.radians((17.5 + ang_deg_off) if side == "R" else (162.5 - ang_deg_off))
            p_base = Vector(((r_base_lo - 0.04) * math.cos(ang_st),
                             (r_base_lo - 0.04) * math.sin(ang_st),
                             z_base_lo))
            p_hinge_lo = _p_nc(0.04, 0.09 + 0.02 * i_st, -2.35)
            p_mid = p_base.lerp(p_hinge_lo, 0.56)
            _add_cyl_segment(bm_ha, p_base, p_base.lerp(p_hinge_lo, 0.16), 0.090, 0.078, 12, mat_idx=0)
            _add_cyl_segment(bm_ha, p_base.lerp(p_hinge_lo, 0.14), p_mid, 0.064, 0.058, 12, mat_idx=1)
            _add_cyl_segment(bm_ha, p_mid, p_hinge_lo, 0.034, 0.034, 10, mat_idx=2)

        # Actuador superior en cabeza de bisagra (s = +2.35) anclado a pared superior del nosecone
        z_base_hi = 9.48
        r_base_hi = sc.nosecone_radius(z_base_hi)
        ang_hi = math.radians(24.0 if side == "R" else 156.0)
        p_base_hi = Vector(((r_base_hi - 0.05) * math.cos(ang_hi),
                            (r_base_hi - 0.05) * math.sin(ang_hi),
                            z_base_hi))
        p_hinge_hi = _p_nc(0.04, 0.10, +2.35)
        p_mid_hi = p_base_hi.lerp(p_hinge_hi, 0.52)
        _add_cyl_segment(bm_ha, p_base_hi, p_mid_hi, 0.062, 0.055, 12, mat_idx=1)
        _add_cyl_segment(bm_ha, p_mid_hi, p_hinge_hi, 0.032, 0.032, 10, mat_idx=2)

        bmesh.ops.recalc_face_normals(bm_ha, faces=bm_ha.faces)
        sc.apply_box_uv(bm_ha, scale=1.0)
        sc.link_mesh(
            f"Ship_Fwd_Flap_{side}_Hinge_Actuators",
            bm_ha,
            ha_mats,
            flaps_coll,
            nc_root,
            smooth=True,
            sharp_angle_deg=34.0,
            auto_uv=None,
        )

    return pivots


# ------------------------------------------------------------------ AFT FLAPS V3

def _build_aft_flaps_v3(mats: dict, flaps_coll, ax_root):
    pivots = {}

    # Planforma trapezoidal en cuña Vuelos 15–16 (Z_world = 0.12..11.95 m, Z_local = -5.88..+5.95 m):
    # Borde superior barre desde raíz (0.18, +5.95) hasta hombro exterior (3.32, -0.35),
    # punta vertical hasta (3.32, -5.50), chaflán inferior hasta (2.40, -5.86) y raíz (0.18, -5.88).
    raw_aft = [
        (0.18, +5.95),   # 0: raíz superior
        (3.32, -0.35),   # 1: hombro superior exterior
        (3.32, -5.45),   # 2: esquina inferior exterior
        (2.40, -5.86),   # 3: quiebre chaflán inferior (Imagen 2)
        (0.18, -5.88),   # 4: raíz inferior
    ]
    rounded_aft = _round_corners_2d(raw_aft, {1: (0.50, 5), 2: (0.45, 5), 3: (0.45, 4)})
    sub_pts_aft = _subdivide_polyline_2d(rounded_aft, max_step=0.65)
    kinds_aft = []
    for x_p, z_p in sub_pts_aft:
        if z_p <= -5.58 and x_p < 3.15:
            kinds_aft.append("TE")
        else:
            kinds_aft.append("LE")

    def _aft_ht(x_a, z_v):
        # Plano lineal exacto (48 cm raíz -> ~10.7 cm punta)
        return 0.240 - 0.0580 * (x_a - 0.18) + 0.0015 * z_v

    def _aft_yc(x_a, z_v):
        return -0.020 * (1.0 - (x_a - 0.18) / 3.14)

    aft_hinge_zs_local = tuple(zw - AFT_PIVOT_WORLD_Z for zw in AFT_HINGE_Z_WORLD)

    for side, sx in (("R", 1.0), ("L", -1.0)):
        p_world = Vector((sx * AFT_PIVOT_WORLD_X, AFT_PIVOT_WORLD_Y, AFT_PIVOT_WORLD_Z))
        piv_local = p_world - ax_root.location
        piv = sc.make_empty(f"Ship_Aft_Flap_{side}_Pivot", piv_local, flaps_coll, ax_root, size=0.8)
        piv.rotation_euler = (0.0, 0.0, 0.0)
        pivots[f"aft_{side.lower()}_piv"] = piv

        # 1. Pala Aft Flap V3
        _build_flap_blade_mesh(
            name=f"Ship_Aft_Flap_{side}",
            side=side,
            outer_pts_2d=sub_pts_aft,
            edge_kind=kinds_aft,
            ht_fn=_aft_ht,
            yc_fn=_aft_yc,
            clevis_zs=aft_hinge_zs_local,
            clevis_x_range=(0.04, 0.22),
            clevis_y_range=(-0.03, 0.12),
            clevis_half_h=0.085,
            mats=mats,
            coll=flaps_coll,
            parent_piv=piv,
            wrap_inset_le=0.130,
            wrap_inset_tip=0.110,
            n_arc_wrap=6,
        )

        # 2. 4 pares de bisagras clevis carenadas (`Ship_AftFlap_Clevis_Hinges_R/L`, parent = ax_root)
        bm_ch = bmesh.new()
        ch_mats = [mats["manifold_pipe"], mats["dark_mech"], mats["steel_b"]]
        for z_h in AFT_HINGE_Z_WORLD:
            # Par de placas clevis horizontales brillantes (Imagen 4: `=`)
            for dz_p in (-0.115, +0.115):
                _add_prism_box(
                    bm_ch,
                    Vector((sx * 4.61, AFT_PIVOT_WORLD_Y + 0.06, z_h + dz_p)),
                    Vector((0.36, 0.11, 0.052)),
                    mat_idx=0,  # manifold_pipe (metálico mecanizado sin costuras láser)
                )
            # Nudillo mecánico oscuro y pasador vertical de bisagra en (sx*4.72, 0.04, z_h)
            _add_cyl_segment(
                bm_ch,
                Vector((sx * AFT_PIVOT_WORLD_X, AFT_PIVOT_WORLD_Y, z_h - 0.15)),
                Vector((sx * AFT_PIVOT_WORLD_X, AFT_PIVOT_WORLD_Y, z_h + 0.15)),
                0.062,
                0.062,
                14,
                mat_idx=1,  # dark_mech
            )
            # Carenado cónico en sotavento que abraza el acoplamiento al casco
            _add_prism_box(
                bm_ch,
                Vector((sx * 4.53, AFT_PIVOT_WORLD_Y + 0.13, z_h)),
                Vector((0.18, 0.14, 0.34)),
                mat_idx=2,  # steel_b
            )
        bmesh.ops.recalc_face_normals(bm_ch, faces=bm_ch.faces)
        sc.apply_box_uv(bm_ch, scale=1.0)
        sc.link_mesh(
            f"Ship_AftFlap_Clevis_Hinges_{side}",
            bm_ch,
            ch_mats,
            flaps_coll,
            ax_root,
            smooth=True,
            sharp_angle_deg=32.0,
            auto_uv=None,
        )

        # 3. Aerocover asimétrico en gota con hombro superior TPS (`Ship_AftFlap_Aerocover_R/L`, parent = ax_root)
        # Perfil ajustado: dp_windward = 0.16 m (|X| = 4.66), dp_leeward = 0.06 m (|X| = 4.56) -> 0 colisiones en 0°->65°
        # UV métrico (s_arc, s_z) (1.0 UV = 1.0 m) en TODAS las caras TPS y 304L, con cierre superior continuo sin saltos
        bm_ac = bmesh.new()
        ac_uv = bm_ac.loops.layers.uv.verify()
        ac_mats = [mats["steel_b"], mats["tps"]]  # 0 = steel_b, 1 = tps
        z_secs = [
            (0.05,   0.04,   0.04,   0.20),
            (0.95,   0.16,   0.06,   0.28),
            (10.55,  0.16,   0.06,   0.28),
            (11.35,  0.12,   0.05,   0.25),
            (12.15,  0.03,   0.03,   0.18),
            (12.60, -0.055, -0.055,  0.20),
        ]
        rings = []
        canon_pts_list = []
        for zs, dp_w, dp_l, hy in z_secs:
            # 5 puntos canónicos (0: raíz barlovento .. 2: nariz .. 4: raíz sotavento)
            pts_sec = [
                Vector((sx * (sc.R_OUT - 0.06), -hy,         zs)),  # 0: raíz barlovento
                Vector((sx * (sc.R_OUT + dp_w), -hy * 0.55,  zs)),  # 1: nariz barlovento
                Vector((sx * (sc.R_OUT + dp_w),  0.00,       zs)),  # 2: centro
                Vector((sx * (sc.R_OUT + dp_l), +hy * 0.55,  zs)),  # 3: hombro sotavento
                Vector((sx * (sc.R_OUT - 0.06), +hy,         zs)),  # 4: raíz sotavento
            ]
            canon_pts_list.append(pts_sec)
            ordered = pts_sec if sx > 0 else pts_sec[::-1]
            rings.append([bm_ac.verts.new(p) for p in ordered])

        # Calcular coordenadas UV métricas continuas (s_arc, s_z) por anillo y columna canónica
        ring_s_arc = []
        for ir, pts_c in enumerate(canon_pts_list):
            s_raw = [0.0]
            for j in range(4):
                s_raw.append(s_raw[-1] + (pts_c[j + 1] - pts_c[j]).length)
            s_center = s_raw[2]
            ring_s_arc.append([s - s_center for s in s_raw])

        s_z_ring = [0.0]
        for ir in range(len(canon_pts_list) - 1):
            dz_avg = sum((canon_pts_list[ir + 1][j] - canon_pts_list[ir][j]).length for j in range(5)) / 5.0
            s_z_ring.append(s_z_ring[-1] + dz_avg)

        uv_by_vert = {}
        n_rings_ac = len(rings)
        for ir in range(n_rings_ac):
            for jc in range(5):
                v_idx = jc if sx > 0 else (4 - jc)
                v_bm = rings[ir][v_idx]
                if ir == n_rings_ac - 1:
                    # Anillo superior: igualar exactamente a proyección XY isométrica de f_top (0.0 gap)
                    p = v_bm.co
                    uv_by_vert[v_bm] = Vector((p.y, s_z_ring[-1] + (abs(p.x) - (sc.R_OUT - 0.06))))
                else:
                    uv_by_vert[v_bm] = Vector((ring_s_arc[ir][jc], s_z_ring[ir]))

        for ir in range(n_rings_ac - 1):
            zm = 0.5 * (z_secs[ir][0] + z_secs[ir + 1][0])
            n_r = len(rings[ir])
            for j in range(n_r):
                jn = (j + 1) % n_r
                f = bm_ac.faces.new((rings[ir][j], rings[ir][jn], rings[ir + 1][jn], rings[ir + 1][j]))
                if j == n_r - 1:
                    # Cara interior trasera plana en x = sx*(R_OUT - 0.06) (acero 304L)
                    f.material_index = 0
                    for lp in f.loops:
                        lp[ac_uv].uv = (lp.vert.co.y, lp.vert.co.z)
                else:
                    # Hombro superior (Z >= 10.55 m) y caras barlovento (-Y) en TPS (Imagen 4)
                    y_mid = sum(v.co.y for v in f.verts) / 4.0
                    if zm >= 10.55 or y_mid < -0.10:
                        f.material_index = 1  # mats["tps"]
                    else:
                        f.material_index = 0  # mats["steel_b"]
                    for lp in f.loops:
                        lp[ac_uv].uv = uv_by_vert[lp.vert]

        f_bot = bm_ac.faces.new(rings[0][::-1])
        f_bot.material_index = 0
        for lp in f_bot.loops:
            lp[ac_uv].uv = (lp.vert.co.x, lp.vert.co.y)

        f_top = bm_ac.faces.new(rings[-1])
        f_top.material_index = 1
        for lp in f_top.loops:
            lp[ac_uv].uv = uv_by_vert[lp.vert]

        bmesh.ops.recalc_face_normals(bm_ac, faces=bm_ac.faces)

        sc.link_mesh(
            f"Ship_AftFlap_Aerocover_{side}",
            bm_ac,
            ac_mats,
            flaps_coll,
            ax_root,
            smooth=True,
            sharp_angle_deg=26.0,
            auto_uv=None,
        )

        # 4. Sello térmico de brecha vertical estriado (`Ship_AftFlap_GapSeal_R/L`, parent = ax_root)
        bm_ags = bmesh.new()
        _add_cyl_segment(
            bm_ags,
            Vector((sx * 4.68, -0.04, 0.22)),
            Vector((sx * 4.68, -0.04, 11.88)),
            0.108,
            0.108,
            14,
            mat_idx=0,
        )
        # Costillas transversales del sello térmico visibles entre bisagras (Imagen 4)
        for z_rib in range(1, 23):
            zr = 0.45 + z_rib * 0.50
            if any(abs(zr - zh) < 0.22 for zh in AFT_HINGE_Z_WORLD):
                continue
            _add_cyl_segment(
                bm_ags,
                Vector((sx * 4.68, -0.04, zr - 0.025)),
                Vector((sx * 4.68, -0.04, zr + 0.025)),
                0.120,
                0.120,
                14,
                mat_idx=0,
            )
        bmesh.ops.recalc_face_normals(bm_ags, faces=bm_ags.faces)
        sc.apply_box_uv(bm_ags, scale=1.0)
        sc.link_mesh(
            f"Ship_AftFlap_GapSeal_{side}",
            bm_ags,
            mats["dark_mech"],
            flaps_coll,
            ax_root,
            smooth=True,
            sharp_angle_deg=34.0,
            auto_uv=None,
        )

    return pivots


# ------------------------------------------------------------------ ENTRY POINT CANÓNICO

def build_ship_flaps_v3(mats: dict, parent_coll, nc_root, ax_root) -> dict:
    """Construye los 4 Flaps V3 CAD nativos + herrajes en la colección `SHIP_MOD_08_FLAPS`.

    Returns:
        {"fwd_r_piv": ..., "fwd_l_piv": ..., "aft_r_piv": ..., "aft_l_piv": ...}
    """
    flaps_coll = sc.get_coll("SHIP_MOD_08_FLAPS", parent_coll)
    pivots = {}
    pivots.update(_build_forward_flaps_v3(mats, flaps_coll, nc_root))
    pivots.update(_build_aft_flaps_v3(mats, flaps_coll, ax_root))
    return pivots


# ------------------------------------------------------------------ SELF-TEST STANDALONE (BLENDER 5.1.2)

def _run_standalone_self_test():
    from mathutils.bvhtree import BVHTree

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.view_settings.view_transform = 'AgX'

    mats = sc.build_materials()
    ship_coll = sc.get_coll("01_SHIP_V3_MODULAR")
    ship_root = sc.make_empty("Ship_V3_Root", (0.0, 0.0, 0.0), ship_coll, size=2.0)
    ax_root = sc.make_empty("SHIP_MOD_01_AX_Root", (0.0, 0.0, sc.Z_AX0), ship_coll, ship_root)
    nc_root = sc.make_empty("SHIP_MOD_07_NC_Root", (0.0, 0.0, sc.Z_NC0), ship_coll, ship_root)

    # Construir casco de referencia completo para barrido BVH real (ojiva C1 + TPS + Catch + RCS + AX/A3 + TPS)
    hull_coll = sc.get_coll("90_HULL_REF_BVH", ship_coll)
    hull_objs = []

    # Cilindro AX..PL (Z=0..38.4048 m) + TPS cilíndrico + H-Doublers + Aft/Fwd RCS
    hull_objs.append(sc.make_cyl_ring("AX_Ring_R01_04", 0.0, sc.Z_PL1, r_out=sc.R_OUT, r_in=sc.R_IN, n_seg=sc.N_SEG, mat=mats["steel_b"], coll=hull_coll, parent=ax_root))
    hull_objs.append(sc.make_tps_cyl_shield(
        "AX_TPS_Shield", 0.0, sc.Z_PL1, r_base=sc.R_OUT + 0.008, thick=0.055,
        ang_start_deg=182.0, ang_end_deg=358.0, n_arc=48,
        mat_tps=mats["tps"], mat_blanket=None, coll=hull_coll, parent=ax_root, staggered_edges=True,
    ))
    for side_s, sx_s in (("R", 1.0), ("L", -1.0)):
        bm_hd = bmesh.new()
        for iseg in range(8):
            a0 = math.radians(-8.5 + 17.0 * iseg / 8.0) + (0.0 if sx_s > 0 else math.pi)
            a1 = math.radians(-8.5 + 17.0 * (iseg + 1) / 8.0) + (0.0 if sx_s > 0 else math.pi)
            r0h, r1h = sc.R_OUT, 4.532
            v0 = bm_hd.verts.new((r1h * math.cos(a0), r1h * math.sin(a0), 7.9152))
            v1 = bm_hd.verts.new((r1h * math.cos(a1), r1h * math.sin(a1), 7.9152))
            v2 = bm_hd.verts.new((r1h * math.cos(a1), r1h * math.sin(a1), 12.3152))
            v3 = bm_hd.verts.new((r1h * math.cos(a0), r1h * math.sin(a0), 12.3152))
            bm_hd.faces.new((v0, v1, v2, v3))
        bmesh.ops.recalc_face_normals(bm_hd, faces=bm_hd.faces)
        hull_objs.append(sc.link_mesh(f"A3_AftFlap_HDoubler_{side_s}", bm_hd, mats["steel_b"], hull_coll, ax_root))

    # Ojiva C1 NC + TPS con capucha envolvente + Catch Fittings V3 + NC_RCS
    bm_nc = bmesh.new()
    n_zn, n_an = 28, 64
    nc_rings = []
    for iz in range(n_zn + 1):
        zl = sc.NC_H * (iz / n_zn)
        rl = sc.nosecone_radius(zl)
        row = []
        for ia in range(n_an):
            ang = 2.0 * math.pi * ia / n_an
            row.append(bm_nc.verts.new((rl * math.cos(ang), rl * math.sin(ang), zl)))
        nc_rings.append(row)
    for iz in range(n_zn):
        for ia in range(n_an):
            inext = (ia + 1) % n_an
            bm_nc.faces.new((nc_rings[iz][ia], nc_rings[iz][inext], nc_rings[iz + 1][inext], nc_rings[iz + 1][ia]))
    bmesh.ops.remove_doubles(bm_nc, verts=bm_nc.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm_nc, faces=bm_nc.faces)
    sc.apply_cylindrical_uv(bm_nc, radius_ref=sc.R_OUT, z_offset=sc.Z_NC0, center_at_windward=True)
    hull_objs.append(sc.link_mesh("NC_Cone_Course_01", bm_nc, mats["steel_a"], hull_coll, nc_root, auto_uv=None))
    hull_objs.append(sc.make_tps_cone_shield(
        "NC_TPS_Shield", z0=0.0, z1=sc.NC_H, r_offset=0.015, thick=0.055,
        ang_start_deg=182.0, ang_end_deg=358.0, n_z=32, n_arc=48,
        mat_tps=mats["tps"], mat_blanket=None, coll=hull_coll, parent=nc_root, wrap_tip=True,
    ))
    for side_c, sx_c in (("R", 1.0), ("L", -1.0)):
        hull_objs.append(sc.make_box(
            f"NC_V3_Catch_Pin_Hero_{side_c}",
            (sx_c * 4.60, 0.14, 1.00),
            (0.70, 0.60, 1.35),
            mat=mats["dark_mech"],
            coll=hull_coll,
            parent=nc_root,
        ))
        # Forward RCS pods (52°/128° at Z_local=9.10 y 64°/116° at Z_local=2.85)
        for ang_rcs, z_rcs in ((52.0 if sx_c > 0 else 128.0, 9.10), (64.0 if sx_c > 0 else 116.0, 2.85)):
            ar = math.radians(ang_rcs)
            rr = sc.nosecone_radius(z_rcs)
            hull_objs.append(sc.make_box(
                f"NC_RCS_{side_c}_{int(z_rcs)}",
                (rr * math.cos(ar), rr * math.sin(ar), z_rcs),
                (0.45, 0.45, 0.55),
                mat=mats["dark_mech"],
                coll=hull_coll,
                parent=nc_root,
            ))

    # Construir Flaps V3
    pivs = build_ship_flaps_v3(mats, ship_coll, nc_root, ax_root)
    assert set(pivs.keys()) == {"fwd_r_piv", "fwd_l_piv", "aft_r_piv", "aft_l_piv"}

    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()

    # 1. Verificar padres y tilt +-16.79 deg
    assert pivs["fwd_r_piv"].parent == nc_root and pivs["fwd_l_piv"].parent == nc_root
    assert pivs["aft_r_piv"].parent == ax_root and pivs["aft_l_piv"].parent == ax_root
    tilts = []
    xs = []
    for k in ("fwd_r_piv", "fwd_l_piv"):
        z_ax = (pivs[k].matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
        tilts.append(math.degrees(math.acos(max(-1.0, min(1.0, z_ax.z)))))
        xs.append(z_ax.x)
    assert all(16.29 <= t <= 17.29 for t in tilts) and xs[0] * xs[1] < 0.0, f"Bad Fwd tilts: {tilts}, {xs}"

    # 2. Verificar 0 materiales .001, 100% UVs, manifoldness en palas, costura normales, Jacobiano UV SVD completo, Z_min, tris
    dup_mats = [m.name for m in bpy.data.materials if re.match(r"^.+\.\d{3}$", m.name)]
    assert not dup_mats, f"Duplicate materials found: {dup_mats}"

    def _tri_svd(p0, p1, p2, u0, u1, u2):
        dp1 = p1 - p0
        dp2 = p2 - p0
        n = dp1.cross(dp2)
        if n.length < 1e-12:
            return 0.0, 0.0, 1.0
        e1 = dp1.normalized()
        e2 = n.normalized().cross(e1).normalized()
        x1, x2, y2 = dp1.dot(e1), dp2.dot(e1), dp2.dot(e2)
        du1, du2 = u1 - u0, u2 - u0
        det_uv = du1.x * du2.y - du2.x * du1.y
        if abs(det_uv) < 1e-12:
            return 999.0, 0.0, 1.0
        inv_det = 1.0 / det_uv
        a = (x1 * du2.y - x2 * du1.y) * inv_det
        b = (-x1 * du2.x + x2 * du1.x) * inv_det
        c = (-y2 * du1.y) * inv_det
        d = (y2 * du1.x) * inv_det
        E, G, F = a * a + c * c, b * b + d * d, a * b + c * d
        disc = math.sqrt(max(0.0, (E - G) ** 2 + 4.0 * F * F))
        s1 = math.sqrt(max(0.0, 0.5 * (E + G + disc)))
        s2 = math.sqrt(max(0.0, 0.5 * (E + G - disc)))
        cos_sh = abs(F) / math.sqrt(max(1e-16, E * G))
        return s1, s2, cos_sh

    flaps_coll = bpy.data.collections["SHIP_MOD_08_FLAPS"]
    total_tris = 0
    z_min_world = 999.0
    max_s1, min_s2, max_cos = 1.0, 1.0, 0.0
    svd_tris = 0
    max_tps_uv_gap = 0.0
    max_seam_disc_deg = 0.0

    blade_names = {"Ship_Fwd_Flap_R", "Ship_Fwd_Flap_L", "Ship_Aft_Flap_R", "Ship_Aft_Flap_L"}
    aero_names = {"Ship_AftFlap_Aerocover_R", "Ship_AftFlap_Aerocover_L"}
    metric_mats = {mats["tps"], mats["steel_a"], mats["steel_b"]}

    for ob in flaps_coll.all_objects:
        if ob.type != 'MESH':
            continue
        me = ob.data
        tris = sum(max(1, len(p.vertices) - 2) for p in me.polygons)
        total_tris += tris
        assert len(me.uv_layers) > 0, f"Missing UV layer on {ob.name}"
        bm_chk = bmesh.new()
        bm_chk.from_mesh(me)
        uv_l = bm_chk.loops.layers.uv.active
        for v in bm_chk.verts:
            pw = ob.matrix_world @ v.co
            z_min_world = min(z_min_world, pw.z)

        if ob.name in blade_names:
            nm_bound = sum(1 for e in bm_chk.edges if len(e.link_faces) == 1)
            nm_multi = sum(1 for e in bm_chk.edges if len(e.link_faces) > 2)
            assert nm_bound == 0 and nm_multi == 0, f"Non-manifold on {ob.name}: bound={nm_bound}, multi={nm_multi}"

            # Verificar continuidad de normales split en costura barlovento (TPS)
            tps_idx = ob.data.materials[:].index(mats["tps"]) if mats["tps"] in ob.data.materials[:] else -1
            if tps_idx >= 0:
                vert_tps_loops = {}
                for p in me.polygons:
                    if p.material_index == tps_idx:
                        pn = Vector(p.normal)
                        for li in p.loop_indices:
                            vi = me.loops[li].vertex_index
                            ln = Vector(me.loops[li].normal)
                            vert_tps_loops.setdefault(vi, []).append((pn, ln))
                for items in vert_tps_loops.values():
                    for ia in range(len(items)):
                        for ib in range(ia + 1, len(items)):
                            pn1, ln1 = items[ia]
                            pn2, ln2 = items[ib]
                            if pn1.dot(pn2) > 0.62:
                                disc_deg = math.degrees(math.acos(max(-1.0, min(1.0, ln1.dot(ln2)))))
                                max_seam_disc_deg = max(max_seam_disc_deg, disc_deg)

        # Verificar brecha espacial UV en TPS y Jacobiano SVD en todos los triángulos métricos
        tps_pos_uvs = {}
        for f in bm_chk.faces:
            area_uv = sc._face_uv_area(f, uv_l)
            assert area_uv >= 1e-10, f"Zero UV area on {ob.name}"
            mat_ob = ob.data.materials[f.material_index] if ob.data.materials else None
            if ob.name in (blade_names | aero_names) and mat_ob == mats["tps"]:
                for lp in f.loops:
                    key = (round(lp.vert.co.x, 5), round(lp.vert.co.y, 5), round(lp.vert.co.z, 5))
                    tps_pos_uvs.setdefault(key, []).append(lp[uv_l].uv.copy())
            if ob.name in (blade_names | aero_names) and mat_ob in metric_mats and f.calc_area() > 1e-5:
                lps = f.loops
                for k in range(1, len(lps) - 1):
                    s1, s2, cos_sh = _tri_svd(
                        lps[0].vert.co, lps[k].vert.co, lps[k + 1].vert.co,
                        lps[0][uv_l].uv, lps[k][uv_l].uv, lps[k + 1][uv_l].uv,
                    )
                    max_s1 = max(max_s1, s1)
                    min_s2 = min(min_s2, s2)
                    max_cos = max(max_cos, cos_sh)
                    svd_tris += 1
                    assert 0.85 <= s2 and s1 <= 1.15 and cos_sh <= 0.15, (
                        f"SVD UV fail on {ob.name} ({mat_ob.name}): s1={s1:.4f}, s2={s2:.4f}, cos={cos_sh:.4f}"
                    )
        for ulist in tps_pos_uvs.values():
            u0 = ulist[0]
            for uo in ulist[1:]:
                max_tps_uv_gap = max(max_tps_uv_gap, (uo - u0).length)
        bm_chk.free()

    assert z_min_world >= 0.05, f"Aft flap Z_min too low: {z_min_world}"
    assert max_seam_disc_deg < 1.0, f"TPS seam normal discontinuity too high: {max_seam_disc_deg:.3f} deg"
    assert max_tps_uv_gap < 1e-4, f"TPS spatial UV gap too high: {max_tps_uv_gap:.6f}"

    # 3. Barrido BVH 0° -> 65°/67° en los 4 flaps y GapSeal contra casco + TPS + Catch + Aerocover + Actuadores
    def _bvh_from(obs, dg):
        bm_b = bmesh.new()
        for o in obs:
            ev = o.evaluated_get(dg)
            me_e = ev.to_mesh()
            bm_t = bmesh.new()
            bm_t.from_mesh(me_e)
            bm_t.transform(ev.matrix_world)
            me_t = bpy.data.meshes.new("_tmp_b")
            bm_t.to_mesh(me_t)
            bm_t.free()
            bm_b.from_mesh(me_t)
            bpy.data.meshes.remove(me_t)
            ev.to_mesh_clear()
        tree = BVHTree.FromBMesh(bm_b)
        bm_b.free()
        return tree

    def _ov_excl(flap_ob, piv_ob, bvh_target, dg, excl_r=0.35):
        bm_f = bmesh.new()
        ev = flap_ob.evaluated_get(dg)
        me_e = ev.to_mesh()
        bm_f.from_mesh(me_e)
        bm_f.transform(ev.matrix_world)
        ev.to_mesh_clear()
        if excl_r > 0.0:
            p0 = piv_ob.matrix_world.translation
            u_ax = (piv_ob.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
            del_f = [f for f in bm_f.faces
                     if ((f.calc_center_median() - p0) - (f.calc_center_median() - p0).dot(u_ax) * u_ax).length <= excl_r]
            if del_f:
                bmesh.ops.delete(bm_f, geom=del_f, context='FACES')
        tree_f = BVHTree.FromBMesh(bm_f)
        bm_f.free()
        return len(tree_f.overlap(bvh_target))

    bvh_hull = _bvh_from(hull_objs, deps)
    static_hw = [
        o for o in flaps_coll.all_objects
        if o.type == 'MESH' and any(k in o.name for k in ("Aerocover", "Clevis_Hinges", "Hinge_Actuators"))
    ]
    bvh_hull_plus_hw = _bvh_from(hull_objs + static_hw, deps)

    flap_specs = [
        ("Ship_Fwd_Flap_R_Pivot", "Ship_Fwd_Flap_R", +1.0),
        ("Ship_Fwd_Flap_L_Pivot", "Ship_Fwd_Flap_L", -1.0),
        ("Ship_Aft_Flap_R_Pivot", "Ship_Aft_Flap_R", +1.0),
        ("Ship_Aft_Flap_L_Pivot", "Ship_Aft_Flap_L", -1.0),
    ]
    sweep_res = {}
    for pn, fn, sign in flap_specs:
        piv_ob = bpy.data.objects[pn]
        flp_ob = bpy.data.objects[fn]
        gs_ob = bpy.data.objects.get(f"{fn}_GapSeal")
        orig_basis = piv_ob.matrix_basis.copy()
        max_hull_035 = 0
        max_hw_035 = 0
        max_hull_000 = 0
        max_gs_000 = 0
        for deg in (0.0, 15.0, 30.0, 45.0, 60.0, 65.0, 67.0):
            piv_ob.matrix_basis = orig_basis @ Matrix.Rotation(sign * math.radians(deg), 4, 'Z')
            bpy.context.view_layer.update()
            dg = bpy.context.evaluated_depsgraph_get()
            max_hull_035 = max(max_hull_035, _ov_excl(flp_ob, piv_ob, bvh_hull, dg, 0.35))
            max_hw_035 = max(max_hw_035, _ov_excl(flp_ob, piv_ob, bvh_hull_plus_hw, dg, 0.35))
            if deg <= 65.0:
                max_hull_000 = max(max_hull_000, _ov_excl(flp_ob, piv_ob, bvh_hull, dg, 0.0))
            if gs_ob is not None:
                max_gs_000 = max(max_gs_000, _ov_excl(gs_ob, piv_ob, bvh_hull_plus_hw, dg, 0.0))
        piv_ob.matrix_basis = orig_basis
        bpy.context.view_layer.update()
        sweep_res[fn] = (max_hull_035, max_hw_035, max_hull_000, max_gs_000)
        assert max_hull_035 == 0 and max_hw_035 == 0, f"BVH 0.35 collision on {fn}: hull={max_hull_035}, hw={max_hw_035}"
        assert max_hull_000 == 0, f"BVH 0.0 hull collision on {fn}: {max_hull_000}"
        assert max_gs_000 == 0, f"BVH 0.0 GapSeal collision on {fn}: {max_gs_000}"

    print(
        f"[SELF-TEST PASS] Fwd_tilts={[round(t, 2) for t in tilts]} deg, "
        f"Total_Tris={total_tris}, Z_min={z_min_world:.4f} m, "
        f"SVD_UV=({min_s2:.4f}..{max_s1:.4f}, cos<={max_cos:.4f}, {svd_tris} tris), "
        f"TPS_UV_Gap={max_tps_uv_gap:.6f}, Seam_Norm_Disc={max_seam_disc_deg:.3f} deg, "
        f"DupMats=0, BVH_Sweep_0_67={sweep_res}"
    )

    # 4. Renders opcionales de prueba Cycles AgX si SHIP_FLAPS_RENDER_DIR está definido
    render_dir = os.environ.get("SHIP_FLAPS_RENDER_DIR")
    if render_dir:
        os.makedirs(render_dir, exist_ok=True)
        world = bpy.data.worlds.new("ProbeWorld")
        scene.world = world
        if not world.use_nodes:
            world.use_nodes = True
        bg = next(n for n in world.node_tree.nodes if n.type == 'BACKGROUND')
        bg.inputs["Color"].default_value = (0.35, 0.42, 0.52, 1.0)
        bg.inputs["Strength"].default_value = 1.6

        sun_data = bpy.data.lights.new("ProbeSun", type='SUN')
        sun_data.energy = 3.2
        sun_ob = bpy.data.objects.new("ProbeSun", sun_data)
        scene.collection.objects.link(sun_ob)
        sun_ob.rotation_euler = (math.radians(52), math.radians(15), math.radians(38))

        sun_fill = bpy.data.lights.new("ProbeFill", type='SUN')
        sun_fill.energy = 1.4
        sun_fill_ob = bpy.data.objects.new("ProbeFill", sun_fill)
        scene.collection.objects.link(sun_fill_ob)
        sun_fill_ob.rotation_euler = (math.radians(65), 0.0, math.radians(-145))

        scene.render.resolution_x = 960
        scene.render.resolution_y = 1280
        scene.cycles.samples = 48
        scene.cycles.use_denoising = True

        cam_data = bpy.data.cameras.new("ProbeCam")
        cam_data.lens = 45.0
        cam_ob = bpy.data.objects.new("ProbeCam", cam_data)
        scene.collection.objects.link(cam_ob)
        scene.camera = cam_ob

        def _render_view(fname, eye, target, lens=45.0):
            cam_data.lens = lens
            cam_ob.location = Vector(eye)
            direction = Vector(target) - Vector(eye)
            cam_ob.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
            scene.render.filepath = os.path.join(render_dir, fname)
            bpy.ops.render.render(write_still=True)

        _render_view("01_probe_leeward_full.png", (0.0, 56.0, 26.0), (0.0, 0.0, 25.5), lens=48.0)
        _render_view("02_probe_windward_fwd_closeup.png", (8.5, -14.0, 44.5), (3.0, 0.0, 44.5), lens=50.0)
        _render_view("03_probe_leeward_aft_closeup.png", (9.5, 13.0, 6.2), (3.2, 0.0, 6.0), lens=45.0)
        _render_view("04_probe_leeward_fwd_closeup.png", (8.5, 13.5, 44.8), (2.8, 0.8, 44.8), lens=50.0)


if __name__ == "__main__":
    _run_standalone_self_test()
