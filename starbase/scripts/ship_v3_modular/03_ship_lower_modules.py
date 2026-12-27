# -*- coding: utf-8 -*-
"""
Módulos inferiores HERO de Starship Upper Stage Block 3 (V3 — 52,105 m):
  - SHIP_MOD_01_AX (AX:4, Z =  0.0000 ->  7.3152 m): Aft Skirt (72 stringers + 3 anillos compresión + 10 ranuras),
    Aft Dome 304L + escudo térmico base_tile_shield, Thrust Puck con 12 nervaduras, spider mounts RVac (30/150/270),
    bridas SL (90/210/330), SQD empotrado con bordes redondeados (4 cryo + 2 aux + 2 rieles + puerta curva abatible),
    4 downcomers CH4 con camisa de vacío, raceways con deflectores inferiores, panel servicio 2 puertos, pods RCS popa y TPS.
  - SHIP_MOD_02_A3 (A3:4, Z =  7.3152 -> 14.6304 m): Tanque LOX inf, 4 downcomers CH4 con camisa de vacío y fuelles,
    Slosh baffles perforados con pasos estancos y tirantes, H-doublers curvos Aft Flaps, puerto QD lateral,
    2 parches térmicos inferiores en sotavento (tps_leeward_patch), raceways, línea LOX header + GOX y TPS continuo.
  - SHIP_MOD_03_A2 (A2:3, Z = 14.6304 -> 20.1168 m): Tanque LOX sup, 4 downcomers CH4 con camisa de vacío y fuelles,
    Slosh baffle perforado con paso estanco y tirantes, doble raceway escalonado a CX, línea LOX header + GOX y TPS continuo.
"""
import importlib.util
import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

if "_ship_common" in sys.modules:
    sc = sys.modules["_ship_common"]
else:
    _common_path = os.path.join(SCRIPT_DIR, "02_ship_common_materials.py")
    _spec = importlib.util.spec_from_file_location("_ship_common", _common_path)
    sc = importlib.util.module_from_spec(_spec)
    sys.modules["_ship_common"] = sc
    _spec.loader.exec_module(sc)

# Orientación Block 3 (Vuelos 15-16): 3 RVac a 30/150/270 deg y 3 SL a 90/210/330 deg
RVAC_DEGS = (30.0, 150.0, 270.0)
SL_DEGS = (90.0, 210.0, 330.0)
R_RVAC_DOWNCOMER = 2.45
LOX_HEADER_XY = (1.15, -2.10)


# ------------------------------------------------------------------ HELPERS DE TUBERÍA Y ESTRUCTURA

def _add_baffle_collars_and_struts(prefix: str, baffle_idx: int, z_baffle: float, mats: dict, coll, parent,
                                   baffle_radial_depth: float = 0.38):
    """Añade manguitos de paso estanco, tirantes radiales y soporte clip de la línea GOX en cada slosh baffle."""
    sc.make_tube(
        f"{prefix}_Baffle{baffle_idx}_Center_Collar",
        (0.0, 0.0, z_baffle - 0.08),
        (0.0, 0.0, z_baffle + 0.08),
        0.32, segs=24, mat=mats["thrust_puck"], coll=coll, parent=parent,
    )
    for idx, deg in enumerate(RVAC_DEGS, start=1):
        rad = math.radians(deg)
        c, s = math.cos(rad), math.sin(rad)
        rx, ry = R_RVAC_DOWNCOMER * c, R_RVAC_DOWNCOMER * s
        sc.make_tube(
            f"{prefix}_Baffle{baffle_idx}_RVac_Collar_{idx}",
            (rx, ry, z_baffle - 0.08),
            (rx, ry, z_baffle + 0.08),
            0.21, segs=20, mat=mats["thrust_puck"], coll=coll, parent=parent,
        )
        sc.make_tube(
            f"{prefix}_Baffle{baffle_idx}_Link_{idx}",
            (0.31 * c, 0.31 * s, z_baffle),
            ((R_RVAC_DOWNCOMER - 0.19) * c, (R_RVAC_DOWNCOMER - 0.19) * s, z_baffle),
            0.045, segs=10, mat=mats["stringer"], coll=coll, parent=parent,
        )
        sc.make_tube(
            f"{prefix}_Baffle{baffle_idx}_WallStrut_{idx}",
            ((R_RVAC_DOWNCOMER + 0.19) * c, (R_RVAC_DOWNCOMER + 0.19) * s, z_baffle),
            ((sc.R_IN - 0.34) * c, (sc.R_IN - 0.34) * s, z_baffle),
            0.045, segs=10, mat=mats["stringer"], coll=coll, parent=parent,
        )
    # Clip radial que vincula la línea GOX (y = R_IN - 0.48, r = 0.07) con el borde interior del slosh baffle sin intersectar
    y_gox_outer = (sc.R_IN - 0.48) + 0.0725
    y_baffle_in = (sc.R_IN - baffle_radial_depth) - 0.004
    if y_baffle_in > y_gox_outer + 0.004:
        sc.make_box(
            f"{prefix}_Baffle{baffle_idx}_GOX_Clip",
            center=(0.0, 0.5 * (y_gox_outer + y_baffle_in), z_baffle),
            dims=(0.085, y_baffle_in - y_gox_outer, 0.055),
            mat=mats["stringer"], coll=coll, parent=parent,
        )


def _add_radial_flange_to_obj(ob, center, normal_vec, radius: float, thick: float, n_bolts: int, mat):
    """Añade una brida apernada orientada exactamente según normal_vec al mesh de ob (sin sobresalir)."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    uv_l = bm.loops.layers.uv.verify()

    slot_idx = len(ob.data.materials)
    for idx, m in enumerate(ob.data.materials):
        if m is mat:
            slot_idx = idx
            break
    if slot_idx == len(ob.data.materials):
        ob.data.materials.append(mat)

    n_v = Vector(normal_vec).normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(n_v.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    u_v = ref.cross(n_v).normalized()
    v_v = n_v.cross(u_v).normalized()
    rot_m = Matrix((u_v, v_v, n_v)).transposed().to_4x4()
    xform = Matrix.Translation(Vector(center)) @ rot_m

    new_verts = set()
    ret = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=22,
        radius1=radius, radius2=radius, depth=thick, matrix=xform,
    )
    new_verts.update(ret["verts"])

    r_bolt_ring = 0.15 + 0.55 * (radius - 0.15)
    r_bolt = min(0.015, 0.22 * (radius - 0.15))
    for ib in range(n_bolts):
        ba = 2.0 * math.pi * ib / n_bolts
        b_local = Vector((r_bolt_ring * math.cos(ba), r_bolt_ring * math.sin(ba), 0.0))
        b_ret = bmesh.ops.create_cone(
            bm, cap_ends=True, cap_tris=False, segments=6,
            radius1=r_bolt, radius2=r_bolt, depth=thick * 1.10,
            matrix=Matrix.Translation(xform @ b_local) @ rot_m,
        )
        new_verts.update(b_ret["verts"])

    new_faces = list({f for v in new_verts for f in v.link_faces})
    for f in new_faces:
        f.material_index = slot_idx
        f.smooth = True
        sc._assign_face_box_uv(f, uv_l, scale=1.0)

    bmesh.ops.recalc_face_normals(bm, faces=new_faces)
    bm.normal_update()
    thresh = math.radians(34.0)
    new_edges = list({e for f in new_faces for e in f.edges})
    sharp_edges = [e for e in new_edges if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > thresh]
    if sharp_edges:
        bmesh.ops.split_edges(bm, edges=sharp_edges)
        bm.normal_update()

    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()


def _add_four_ch4_downcomers(
    prefix: str, z0: float, z1: float, mats: dict, coll, parent,
    bellows_fracs=(0.20, 0.80), baffle_z_list=(), is_ax: bool = False,
    baffle_radial_depth: float = 0.38,
):
    """Construye los 4 downcomers criogénicos CH4 con camisa de vacío, fuelles y bridas."""
    if is_ax:
        # 1. Downcomer central SL (Ø 0.52 m, r = 0.26 m) desde el colector sobre Thrust Puck
        sc.make_vacuum_jacket_pipe(
            f"{prefix}_Downcomer_CenterSL",
            [(0.0, 0.0, 5.20), (0.0, 0.0, z1)],
            radius=0.26, segs=28,
            bellows_fracs=(0.50,), bellows_len=0.34, bellows_waves=6, bellows_amp=0.022,
            flange_fracs=(0.0, 0.978), flange_thick=0.06, flange_bolts=16,
            mat_jacket=mats["vacuum_jacket"], mat_bellows=mats["manifold_pipe"],
            mat_flange=mats["thrust_puck"], coll=coll, parent=parent,
        )
        # 2. 3 downcomers laterales RVac (Ø 0.30 m, r = 0.15 m) con codo estrictamente radial (error XY = 0.0°)
        for idx, deg in enumerate(RVAC_DEGS, start=1):
            rad = math.radians(deg)
            c, s = math.cos(rad), math.sin(rad)
            pts = [
                (2.536 * c, 2.536 * s, 4.72),
                (2.415 * c, 2.415 * s, 4.72),
                (R_RVAC_DOWNCOMER * c, R_RVAC_DOWNCOMER * s, 5.45),
                (R_RVAC_DOWNCOMER * c, R_RVAC_DOWNCOMER * s, z1),
            ]
            ob_dc = sc.make_vacuum_jacket_pipe(
                f"{prefix}_Downcomer_RVac_{idx}",
                pts,
                radius=0.15, segs=22, elbow_radius=0.22, elbow_segs=8,
                bellows_fracs=(0.65,), bellows_len=0.34, bellows_waves=6, bellows_amp=0.020,
                flange_fracs=(0.980,), flange_thick=0.055, flange_bolts=12,
                mat_jacket=mats["vacuum_jacket"], mat_bellows=mats["manifold_pipe"],
                mat_flange=mats["thrust_puck"], coll=coll, parent=parent,
            )
            _add_radial_flange_to_obj(
                ob_dc, (2.518 * c, 2.518 * s, 4.72), (c, s, 0.0),
                radius=0.165, thick=0.036, n_bolts=12, mat=mats["thrust_puck"],
            )
    else:
        f_inset = max(0.008, 0.055 / max(1.0, z1 - z0))
        sc.make_vacuum_jacket_pipe(
            f"{prefix}_Downcomer_CenterSL",
            [(0.0, 0.0, z0), (0.0, 0.0, z1)],
            radius=0.26, segs=28,
            bellows_fracs=bellows_fracs, bellows_len=0.36, bellows_waves=6, bellows_amp=0.022,
            flange_fracs=(f_inset, 1.0 - f_inset), flange_thick=0.06, flange_bolts=16,
            mat_jacket=mats["vacuum_jacket"], mat_bellows=mats["manifold_pipe"],
            mat_flange=mats["thrust_puck"], coll=coll, parent=parent,
        )
        for idx, deg in enumerate(RVAC_DEGS, start=1):
            rad = math.radians(deg)
            dx, dy = R_RVAC_DOWNCOMER * math.cos(rad), R_RVAC_DOWNCOMER * math.sin(rad)
            sc.make_vacuum_jacket_pipe(
                f"{prefix}_Downcomer_RVac_{idx}",
                [(dx, dy, z0), (dx, dy, z1)],
                radius=0.15, segs=22,
                bellows_fracs=bellows_fracs, bellows_len=0.36, bellows_waves=6, bellows_amp=0.020,
                flange_fracs=(f_inset, 1.0 - f_inset), flange_thick=0.055, flange_bolts=12,
                mat_jacket=mats["vacuum_jacket"], mat_bellows=mats["manifold_pipe"],
                mat_flange=mats["thrust_puck"], coll=coll, parent=parent,
            )

    for b_idx, zb in enumerate(baffle_z_list, start=1):
        _add_baffle_collars_and_struts(
            prefix, b_idx, zb, mats, coll, parent, baffle_radial_depth=baffle_radial_depth
        )


def _make_curved_h_doubler(name: str, side_sign: float, z_center: float, h_total: float,
                           mat, coll, parent):
    """Placa dobladora estructural curva en forma de 'H' ceñida al cilindro R_OUT para bisagras de Aft Flaps."""
    bm = bmesh.new()
    base_ang = 0.0 if side_sign > 0 else math.pi
    r0 = sc.R_OUT - 0.005
    r1 = sc.R_OUT + 0.032

    def add_arc_patch(a_deg0, a_deg1, za, zb, n_a=10):
        aa = base_ang + math.radians(a_deg0)
        ab = base_ang + math.radians(a_deg1)
        for i in range(n_a):
            t0 = aa + (ab - aa) * (i / n_a)
            t1 = aa + (ab - aa) * ((i + 1) / n_a)
            c0, s0, c1, s1 = math.cos(t0), math.sin(t0), math.cos(t1), math.sin(t1)
            vo0, vo1 = bm.verts.new((r1 * c0, r1 * s0, za)), bm.verts.new((r1 * c1, r1 * s1, za))
            vo2, vo3 = bm.verts.new((r1 * c1, r1 * s1, zb)), bm.verts.new((r1 * c0, r1 * s0, zb))
            vi0, vi1 = bm.verts.new((r0 * c0, r0 * s0, za)), bm.verts.new((r0 * c1, r0 * s1, za))
            vi2, vi3 = bm.verts.new((r0 * c1, r0 * s1, zb)), bm.verts.new((r0 * c0, r0 * s0, zb))
            bm.faces.new((vo0, vo1, vo2, vo3))
            bm.faces.new((vo0, vi0, vi1, vo1))
            bm.faces.new((vo3, vo2, vi2, vi3))
            if i == 0:
                bm.faces.new((vi0, vo0, vo3, vi3))
            if i == n_a - 1:
                bm.faces.new((vo1, vi1, vi2, vo2))

    z0, z1 = z_center - h_total * 0.5, z_center + h_total * 0.5
    add_arc_patch(-8.5, -3.5, z0, z1, n_a=6)
    add_arc_patch(3.5, 8.5, z0, z1, n_a=6)
    add_arc_patch(-3.6, 3.6, z_center - 0.55, z_center + 0.55, n_a=6)

    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    sc.apply_cylindrical_uv(bm, radius_ref=r1)
    return sc.link_mesh(name, bm, mat, coll, parent, smooth=True, sharp_angle_deg=26.0, auto_uv=None)


def _make_curved_sqd_door(name: str, piv_z: float, z_bot: float, z_top: float,
                          ang_start_deg: float, ang_end_deg: float, mat, coll, parent,
                          corner_r: float = 0.130, y_piv: float = None):
    """Compuerta SQD curva con esquinas redondeadas enrasada al radio R_OUT (en coords locales del pivote)."""
    bm = bmesh.new()
    r_in_d = sc.R_OUT - 0.015
    r_out_d = sc.R_OUT + 0.010
    if y_piv is None:
        y_piv = sc.R_OUT + 0.016
    u_0 = math.radians(ang_start_deg) * sc.R_OUT
    u_1 = math.radians(ang_end_deg) * sc.R_OUT
    rc = min(corner_r, 0.45 * (u_1 - u_0), 0.45 * (z_top - z_bot))

    n_corner = 8
    n_z_mid = 8
    n_u = 16

    z_vals = []
    for k in range(n_corner):
        phi = 0.5 * math.pi * (k / n_corner)
        z_vals.append(z_bot + rc * (1.0 - math.cos(phi)))
    for k in range(n_z_mid):
        z_vals.append((z_bot + rc) + ((z_top - rc) - (z_bot + rc)) * (k / n_z_mid))
    for k in range(n_corner + 1):
        phi = 0.5 * math.pi * (k / n_corner)
        z_vals.append((z_top - rc) + rc * math.sin(phi))

    grid_o, grid_i = [], []
    for z_w in z_vals:
        if z_w < z_bot + rc - 1e-7:
            dz = (z_bot + rc) - z_w
            du_in = rc - math.sqrt(max(0.0, rc * rc - dz * dz))
        elif z_w > z_top - rc + 1e-7:
            dz = z_w - (z_top - rc)
            du_in = rc - math.sqrt(max(0.0, rc * rc - dz * dz))
        else:
            du_in = 0.0
        ua = u_0 + du_in
        ub = u_1 - du_in
        zl = z_w - piv_z
        row_o, row_i = [], []
        for iu in range(n_u + 1):
            u_val = ua + (ub - ua) * (iu / n_u)
            ang = u_val / sc.R_OUT
            c, s = math.cos(ang), math.sin(ang)
            row_o.append(bm.verts.new((r_out_d * c, r_out_d * s - y_piv, zl)))
            row_i.append(bm.verts.new((r_in_d * c, r_in_d * s - y_piv, zl)))
        grid_o.append(row_o)
        grid_i.append(row_i)

    nz_r = len(z_vals) - 1
    for iz in range(nz_r):
        for iu in range(n_u):
            bm.faces.new((grid_o[iz][iu], grid_o[iz][iu + 1], grid_o[iz + 1][iu + 1], grid_o[iz + 1][iu]))
            bm.faces.new((grid_i[iz][iu + 1], grid_i[iz][iu], grid_i[iz + 1][iu], grid_i[iz + 1][iu + 1]))
    for iu in range(n_u):
        bm.faces.new((grid_o[0][iu], grid_i[0][iu], grid_i[0][iu + 1], grid_o[0][iu + 1]))
        bm.faces.new((grid_o[-1][iu + 1], grid_i[-1][iu + 1], grid_i[-1][iu], grid_o[-1][iu]))
    for iz in range(nz_r):
        bm.faces.new((grid_i[iz][0], grid_o[iz][0], grid_o[iz + 1][0], grid_i[iz + 1][0]))
        bm.faces.new((grid_o[iz][-1], grid_i[iz][-1], grid_i[iz + 1][-1], grid_o[iz + 1][-1]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    sc.apply_box_uv(bm, scale=1.0)
    return sc.link_mesh(name, bm, mat, coll, parent, smooth=True, sharp_angle_deg=26.0, auto_uv=None)


def _add_aft_rcs_pod(name: str, deg: float, z_loc: float, mats: dict, coll, parent):
    """Pod prominente de toberas RCS/ullage de popa con transición suave entre carenado y tobera oscura."""
    rad = math.radians(deg)
    axis_m = (Matrix.Rotation(rad, 4, 'Z')
              @ Matrix.Translation((sc.R_OUT + 0.135, 0.0, z_loc))
              @ Matrix.Rotation(math.radians(-16.0), 4, 'Y'))
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.verify()
    n_seg = 24

    # 1. Carenado aerodinámico continuo en acero 304L (slot 0), perfil sin escalón hacia s = -0.14
    fair_prof = [
        (0.015,  0.46),
        (0.115,  0.28),
        (0.175,  0.08),
        (0.198, -0.10),
        (0.204, -0.15),
        (0.178, -0.15),
        (0.160,  0.04),
        (0.015,  0.40),
    ]
    fair_rings = []
    for rp, sp in fair_prof:
        row = []
        for ia in range(n_seg):
            ang = 2.0 * math.pi * ia / n_seg
            row.append(bm.verts.new(axis_m @ Vector((rp * math.cos(ang), rp * math.sin(ang), sp))))
        fair_rings.append(row)
    for ip in range(len(fair_prof)):
        ipn = (ip + 1) % len(fair_prof)
        for ia in range(n_seg):
            jn = (ia + 1) % n_seg
            f = bm.faces.new((fair_rings[ip][ia], fair_rings[ip][jn], fair_rings[ipn][jn], fair_rings[ipn][ia]))
            f.material_index = 0

    # 2. Tobera oscura continua emergiendo al mismo radio desde el carenado (slot 1, boca despejada de R_OUT)
    noz_prof = [
        (0.178, -0.12),
        (0.190, -0.15),
        (0.198, -0.26),
        (0.205, -0.37),
        (0.184, -0.37),
        (0.164, -0.26),
        (0.116, -0.16),
        (0.002, -0.13),
    ]
    noz_rings = []
    for rp, sp in noz_prof:
        row = []
        for ia in range(n_seg):
            ang = 2.0 * math.pi * ia / n_seg
            row.append(bm.verts.new(axis_m @ Vector((rp * math.cos(ang), rp * math.sin(ang), sp))))
        noz_rings.append(row)
    for ip in range(len(noz_prof)):
        ipn = (ip + 1) % len(noz_prof)
        for ia in range(n_seg):
            jn = (ia + 1) % n_seg
            f = bm.faces.new((noz_rings[ip][ia], noz_rings[ip][jn], noz_rings[ipn][jn], noz_rings[ipn][ia]))
            f.material_index = 1

    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        sc._assign_face_box_uv(f, uv_l, scale=1.0)
    return sc.link_mesh(
        name, bm, [mats["steel_a"], mats["dark_mech"]], coll, parent,
        smooth=True, sharp_angle_deg=32.0, auto_uv=None,
    )


def _add_raceway_with_deflector(prefix: str, lbl: str, deg: float, z0: float, z1: float,
                                width: float, depth: float, mats: dict, coll, parent,
                                with_deflector: bool = False,
                                step_z: float = None, width_top: float = None, depth_top: float = None):
    """Raceway aerodinámico trapezoidal en sotavento con bridas, deflector inferior opcional o escalón a CX."""
    ang = math.radians(deg)
    rot_m = Matrix.Rotation(ang, 4, 'Z')
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.verify()

    def _add_trap(za, zb, wa, da, wb=None, db=None, mat_idx=0):
        wb = wa if wb is None else wb
        db = da if db is None else db
        pa = [(sc.R_OUT - 0.02, -wa * 0.52), (sc.R_OUT + da, -wa * 0.36),
              (sc.R_OUT + da,  wa * 0.36), (sc.R_OUT - 0.02,  wa * 0.52)]
        pb = [(sc.R_OUT - 0.02, -wb * 0.52), (sc.R_OUT + db, -wb * 0.36),
              (sc.R_OUT + db,  wb * 0.36), (sc.R_OUT - 0.02,  wb * 0.52)]
        va = [bm.verts.new(rot_m @ Vector((x, y, za))) for x, y in pa]
        vb = [bm.verts.new(rot_m @ Vector((x, y, zb))) for x, y in pb]
        faces = []
        for j in range(4):
            jn = (j + 1) % 4
            faces.append(bm.faces.new((va[j], va[jn], vb[jn], vb[j])))
        faces.append(bm.faces.new(va[::-1]))
        faces.append(bm.faces.new(vb))
        for f in faces:
            f.material_index = mat_idx

    if with_deflector:
        # Guía inferior estrecha (z0 .. 3.80 m) + campana deflectora inferior (3.80 .. 4.60 m) + cuerpo superior
        _add_trap(z0, 3.80, width * 0.42, depth * 0.55, width * 0.55, depth * 0.72, mat_idx=0)
        _add_trap(3.80, 4.60, width * 1.48, depth * 1.75, width, depth, mat_idx=0)
        # Boca oscura del deflector empotrada bajo la campana orientada hacia abajo (-Z)
        ret_m = bmesh.ops.create_cone(
            bm, cap_ends=True, cap_tris=False, segments=16,
            radius1=width * 0.34, radius2=width * 0.22, depth=0.14,
            matrix=rot_m @ Matrix.Translation((sc.R_OUT + depth * 0.58, 0.0, 3.84)),
        )
        for v in ret_m["verts"]:
            for f in v.link_faces:
                f.material_index = 2
        _add_trap(4.60, z1, width, depth, mat_idx=0)
    elif step_z is not None and width_top is not None and depth_top is not None:
        _add_trap(z0, step_z, width, depth, mat_idx=0)
        _add_trap(step_z, z1, width_top, depth_top, mat_idx=0)
        # Collar de transición en step_z
        _add_trap(step_z - 0.06, step_z + 0.06, width * 1.12, depth + 0.025, mat_idx=1)
    else:
        _add_trap(z0, z1, width, depth, mat_idx=0)

    # Brida superior de empalme modular
    w_collar = (width_top if width_top is not None else width) * 1.10
    d_collar = (depth_top if depth_top is not None else depth) + 0.018
    _add_trap(z1 - 0.08, z1 - 0.01, w_collar, d_collar, mat_idx=1)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        sc._assign_face_box_uv(f, uv_l, scale=1.0)
    return sc.link_mesh(
        f"{prefix}_Raceway_Leeward_{lbl}", bm,
        [mats["raceway"], mats["thrust_puck"], mats["dark_mech"]],
        coll, parent, smooth=False, auto_uv=None,
    )


def _add_leeward_tps_patch(name: str, ang_deg0: float, ang_deg1: float, z0: float, z1: float,
                           z_uv_offset: float, mat, coll, parent):
    """Parche rectangular de losetas TPS hexagonales en sotavento con borde biselado y UV métrico."""
    bm = bmesh.new()
    r0 = sc.R_OUT + 0.002
    r1 = sc.R_OUT + 0.032
    r_bev = sc.R_OUT + 0.014
    n_arc = 18
    n_z = 8
    bev_deg = 0.65
    bev_z = 0.055

    a_pts = [ang_deg0, ang_deg0 + bev_deg]
    for i in range(1, n_arc):
        a_pts.append((ang_deg0 + bev_deg) + ((ang_deg1 - bev_deg) - (ang_deg0 + bev_deg)) * (i / n_arc))
    a_pts.extend([ang_deg1 - bev_deg, ang_deg1])

    z_pts = [z0, z0 + bev_z]
    for iz in range(1, n_z):
        z_pts.append((z0 + bev_z) + ((z1 - bev_z) - (z0 + bev_z)) * (iz / n_z))
    z_pts.extend([z1 - bev_z, z1])

    na = len(a_pts)
    nz = len(z_pts)
    vo_grid, vi_grid = [], []
    for iz, zv in enumerate(z_pts):
        row_o, row_i = [], []
        is_z_edge = (iz == 0 or iz == nz - 1)
        for ia, ad in enumerate(a_pts):
            is_a_edge = (ia == 0 or ia == na - 1)
            ang = math.radians(ad)
            c, s = math.cos(ang), math.sin(ang)
            ro = r_bev if (is_z_edge or is_a_edge) else r1
            row_o.append(bm.verts.new((ro * c, ro * s, zv)))
            row_i.append(bm.verts.new((r0 * c, r0 * s, zv)))
        vo_grid.append(row_o)
        vi_grid.append(row_i)

    for iz in range(nz - 1):
        for ia in range(na - 1):
            bm.faces.new((vo_grid[iz][ia], vo_grid[iz][ia + 1], vo_grid[iz + 1][ia + 1], vo_grid[iz + 1][ia]))
            bm.faces.new((vi_grid[iz][ia + 1], vi_grid[iz][ia], vi_grid[iz + 1][ia], vi_grid[iz + 1][ia + 1]))
    for ia in range(na - 1):
        bm.faces.new((vo_grid[0][ia], vi_grid[0][ia], vi_grid[0][ia + 1], vo_grid[0][ia + 1]))
        bm.faces.new((vo_grid[-1][ia + 1], vi_grid[-1][ia + 1], vi_grid[-1][ia], vo_grid[-1][ia]))
    for iz in range(nz - 1):
        bm.faces.new((vi_grid[iz][0], vo_grid[iz][0], vo_grid[iz + 1][0], vi_grid[iz + 1][0]))
        bm.faces.new((vo_grid[iz][-1], vi_grid[iz][-1], vi_grid[iz + 1][-1], vo_grid[iz + 1][-1]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    sc.apply_cylindrical_uv(bm, tile_scale_u=1.0, tile_scale_v=1.0, radius_ref=r1,
                            z_offset=z_uv_offset, center_at_windward=False)
    return sc.link_mesh(name, bm, mat, coll, parent, smooth=True, sharp_angle_deg=32.0, auto_uv=None)


def _add_engine_bay_thermal_shield(name: str, mats: dict, coll, parent):
    """Escudo térmico de losetas metálicas en la cara inferior del Aft Dome (excluyendo centro SL y aberturas RVac)."""
    bm = bmesh.new()
    z_base = 6.95
    rise = 1.75
    r_outer = sc.R_IN - 0.14
    r_inner = 1.58
    n_seg = 64
    n_r = 8
    thick = 0.025
    offset_z = -0.095

    rvac_centers = [(2.950 * math.cos(math.radians(d)), 2.950 * math.sin(math.radians(d))) for d in RVAC_DEGS]
    r_hole = 0.46

    def _in_hole(x, y):
        return any(math.hypot(x - hx, y - hy) < r_hole for hx, hy in rvac_centers)

    # Malla radial-polar de celdas activas
    v_top, v_bot = {}, {}
    active_cells = []
    for ir in range(n_r):
        ra = r_inner + (r_outer - r_inner) * (ir / n_r)
        rb = r_inner + (r_outer - r_inner) * ((ir + 1) / n_r)
        rm = 0.5 * (ra + rb)
        for ia in range(n_seg):
            am = 2.0 * math.pi * (ia + 0.5) / n_seg
            xm, ym = rm * math.cos(am), rm * math.sin(am)
            if _in_hole(xm, ym):
                continue
            active_cells.append((ir, ia))

    def _get_pair(ir, ia):
        ia_w = ia % n_seg
        key = (ir, ia_w)
        if key not in v_top:
            rv = r_inner + (r_outer - r_inner) * (ir / n_r)
            ang = 2.0 * math.pi * ia_w / n_seg
            s_arg = max(0.0, 1.0 - (rv / sc.R_IN) ** 2)
            zv = z_base - rise * math.sqrt(s_arg) + offset_z
            x, y = rv * math.cos(ang), rv * math.sin(ang)
            v_top[key] = bm.verts.new((x, y, zv))
            v_bot[key] = bm.verts.new((x, y, zv - thick))
        return v_top[key], v_bot[key]

    cell_set = set(active_cells)
    for ir, ia in active_cells:
        ia_n = (ia + 1) % n_seg
        t00, b00 = _get_pair(ir, ia)
        t01, b01 = _get_pair(ir, ia_n)
        t11, b11 = _get_pair(ir + 1, ia_n)
        t10, b10 = _get_pair(ir + 1, ia)
        bm.faces.new((t00, t01, t11, t10))
        bm.faces.new((b01, b00, b10, b11))
        if (ir - 1, ia) not in cell_set:
            bm.faces.new((t00, b00, b01, t01))
        if (ir + 1, ia) not in cell_set:
            bm.faces.new((t11, b11, b10, t10))
        if (ir, (ia - 1) % n_seg) not in cell_set:
            bm.faces.new((t10, b10, b00, t00))
        if (ir, ia_n) not in cell_set:
            bm.faces.new((t01, b01, b11, t11))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    sc.apply_polar_uv(bm, scale=1.5)
    return sc.link_mesh(name, bm, mats["base_tile_shield"], coll, parent, smooth=True, sharp_angle_deg=34.0, auto_uv=None)


# ------------------------------------------------------------------ BUILDERS MODULARES PÚBLICOS

def build_mod_01_ax(mats: dict, parent_coll, ship_root):
    """SHIP_MOD_01_AX (Z = 0.0000 -> 7.3152 m): Aft Skirt, Aft Dome, Thrust Puck 12 nervaduras,
    spider mounts RVac (30/150/270), SL (90/210/330), SQD empotrado + compuerta curva,
    4 downcomers CH4, raceways con deflectores inferiores, pods RCS popa y TPS continuo."""
    coll = sc.get_coll("SHIP_MOD_01_AX", parent_coll)
    root = sc.make_empty("SHIP_MOD_01_AX_Root", (0.0, 0.0, sc.Z_AX0), coll, ship_root, size=1.2)
    h_mod = sc.Z_AX1 - sc.Z_AX0  # 7.3152 m

    # Recorte redondeado en R02 para SQD empotrado (+Y = 90 deg, Z_local = 1.90 -> 3.05 m)
    sqd_ang = (math.radians(83.5), math.radians(96.5))
    sqd_z = (1.90, 3.05)

    # 1. 4 anillos 304L uniformes (steel_a sin banda cebra) + soldaduras + cinturón mini-stringers
    for i in range(4):
        zr0 = i * sc.RING_H
        if i == 1:
            sc.make_cyl_ring_with_rounded_cutout(
                "AX_Ring_R02", zr0, sc.RING_H,
                mat=mats["steel_a"], coll=coll, parent=root,
                cutout_ang_range=sqd_ang, cutout_z_range=sqd_z,
                corner_r=0.14, n_corner_seg=8, use_cyl_split_normals=True,
            )
        else:
            sc.make_cyl_ring(
                f"AX_Ring_R0{i + 1}", zr0, sc.RING_H,
                mat=mats["steel_a"], coll=coll, parent=root,
            )
        sc.make_vertical_wave_weld(
            f"AX_WaveWeld_R0{i + 1}", zr0, sc.RING_H,
            ang_deg=(30.0 + 137.5 * i) % 360.0, mat=mats["weld"], coll=coll, parent=root,
        )
        if i > 0:
            sc.make_weld_band(f"AX_Weld_R0{i}_R0{i + 1}", zr0, mat=mats["weld"], coll=coll, parent=root)

    # Cinturón fino de soldadura / mini-stringers en R03-R04 (Z_local = 4.82..5.18 m) + cinturón Aft Dome (6.95 m)
    bm_ms = bmesh.new()
    for k in range(160):
        ad = 360.0 * k / 160.0
        if (74.0 <= ad <= 106.0) or (180.0 <= ad <= 360.0):
            continue
        ang = math.radians(ad)
        M_ms = (Matrix.Translation(((sc.R_OUT + 0.002) * math.cos(ang), (sc.R_OUT + 0.002) * math.sin(ang), 5.00))
                @ Matrix.Rotation(ang, 4, 'Z')
                @ Matrix.Diagonal((0.006, 0.016, 0.36, 1.0)))
        bmesh.ops.create_cube(bm_ms, size=1.0, matrix=M_ms)
    bmesh.ops.recalc_face_normals(bm_ms, faces=bm_ms.faces)
    sc.apply_cylindrical_uv(bm_ms, radius_ref=sc.R_OUT)
    sc.link_mesh("AX_MiniStringer_WeldBelt", bm_ms, mats["weld_band"], coll, root, smooth=False, auto_uv=None)
    sc.make_weld_band("AX_Weld_AftDome_Belt", 6.95, r=sc.R_OUT + 0.006, thickness=0.055, width_r=0.012,
                      mat=mats["weld_band"], coll=coll, parent=root)

    # 2. Labio inferior HSR + 6 puntos de sujeción (todos con z_min >= 0.000 m)
    sc.make_cyl_ring("AX_HSR_Bottom_Rim", 0.0, 0.18, r_out=sc.R_OUT + 0.02, r_in=sc.R_IN - 0.18,
                     n_seg=sc.N_SEG, mat=mats["thrust_puck"], coll=coll, parent=root)
    for k in range(6):
        ang = math.radians(30.0 + 60.0 * k)
        r_hook = sc.R_IN - 0.14
        sc.make_box(
            f"AX_HSR_Clamp_Lug_{k + 1}",
            center=(r_hook * math.cos(ang), r_hook * math.sin(ang), 0.22),
            dims=(0.30, 0.36, 0.42), rot_euler=(0.0, 0.0, ang),
            mat=mats["dark_mech"], coll=coll, parent=root,
        )

    # 3. 72 stringers internos omega + 3 anillos de compresión + 10 ranuras de ventilación en faldón
    sc.make_stringers("AX_Internal_Stringers_72x", 0.18, h_mod - 0.04, count=72,
                      depth=0.11, width=0.065, mat=mats["stringer"], coll=coll, parent=root,
                      skip_ang_range=sqd_ang, omega_profile=True)
    for idx, zc in enumerate((1.35, 3.25, 4.95), start=1):
        sc.make_internal_frame_ring(f"AX_Compression_Ring_{idx}", zc, radial_depth=0.26, height=0.16,
                                    mat=mats["stringer"], coll=coll, parent=root)

    vent_degs = (22.0, 32.0, 42.0, 52.0, 70.0, 110.0, 128.0, 138.0, 148.0, 158.0)
    for v_idx, vdeg in enumerate(vent_degs, start=1):
        vang = math.radians(vdeg)
        rot_v = Matrix.Rotation(vang, 4, 'Z')
        bm_v = bmesh.new()
        uv_v = bm_v.loops.layers.uv.verify()
        ret_fr = bmesh.ops.create_cube(
            bm_v, size=1.0,
            matrix=rot_v @ Matrix.Translation((sc.R_OUT + 0.002, 0.0, 1.125)) @ Matrix.Diagonal((0.036, 0.16, 0.45, 1.0)),
        )
        for v in ret_fr["verts"]:
            for f in v.link_faces:
                f.material_index = 0
        ret_sl = bmesh.ops.create_cube(
            bm_v, size=1.0,
            matrix=rot_v @ Matrix.Translation((sc.R_OUT + 0.012, 0.0, 1.125)) @ Matrix.Diagonal((0.024, 0.10, 0.37, 1.0)),
        )
        for v in ret_sl["verts"]:
            for f in v.link_faces:
                f.material_index = 1
        bmesh.ops.recalc_face_normals(bm_v, faces=bm_v.faces)
        for f in bm_v.faces:
            sc._assign_face_box_uv(f, uv_v, scale=1.0)
        sc.link_mesh(f"AX_Skirt_VentSlot_{v_idx:02d}", bm_v, [mats["steel_a"], mats["dark_mech"]],
                     coll, root, smooth=False, auto_uv=None)

    # 4. Aft Dome + Escudo térmico inferior + Thrust Puck con 12 nervaduras (z_bot >= 4.78 m) + Spider Mounts RVac
    sc.make_dome("AX_Aft_Dome_304L", z_base=6.95, rise=1.75, r_outer=sc.R_IN, wall_t=0.075,
                 convex_up=False, center_hole_r=1.55, n_seg=72, n_rings=16,
                 mat=mats["dome"], coll=coll, parent=root)
    sc.make_internal_frame_ring("AX_Aft_Dome_YRing", 6.95, radial_depth=0.22, height=0.22,
                                mat=mats["dome"], coll=coll, parent=root)
    _add_engine_bay_thermal_shield("AX_EngineBay_Thermal_Shield", mats, coll, root)

    bm_tp = bmesh.new()
    bmesh.ops.create_cone(
        bm_tp, cap_ends=True, cap_tris=False, segments=56,
        radius1=1.48, radius2=1.78, depth=0.55,
        matrix=Matrix.Translation((0.0, 0.0, 5.225)),
    )
    # 12 nervaduras radiales estructurales sobre Z >= 4.95 m (despejando gimbal +-15/+/-15 deg y ETVC_Body)
    for k in range(12):
        ang = math.radians(30.0 * k)
        M_rib = (Matrix.Translation((1.665 * math.cos(ang), 1.665 * math.sin(ang), 5.10))
                 @ Matrix.Rotation(ang, 4, 'Z')
                 @ Matrix.Diagonal((1.37, 0.068, 0.30, 1.0)))
        bmesh.ops.create_cube(bm_tp, size=1.0, matrix=M_rib)
    bmesh.ops.recalc_face_normals(bm_tp, faces=bm_tp.faces)
    sc.apply_polar_uv(bm_tp, scale=1.5)
    sc.link_mesh("AX_Thrust_Puck_Core", bm_tp, mats["thrust_puck"], coll, root, smooth=True, auto_uv=None)

    # 3 bridas/zócalos gimbal SL (90/210/330 deg, Z_MOUNT_SL = 4.65 m): cono socket despejado para +-15/+-15 deg
    for k, deg in enumerate(SL_DEGS, start=1):
        rad = math.radians(deg)
        x, y = 0.850 * math.cos(rad), 0.850 * math.sin(rad)
        bm_slb = bmesh.new()
        bmesh.ops.create_cone(
            bm_slb, cap_ends=True, cap_tris=False, segments=24,
            radius1=0.045, radius2=0.240, depth=0.090,
            matrix=Matrix.Translation((x, y, 4.720)),
        )
        bmesh.ops.create_cone(
            bm_slb, cap_ends=True, cap_tris=False, segments=24,
            radius1=0.240, radius2=0.240, depth=0.455,
            matrix=Matrix.Translation((x, y, 4.9925)),
        )
        bmesh.ops.recalc_face_normals(bm_slb, faces=bm_slb.faces)
        sc.apply_box_uv(bm_slb, scale=1.0)
        sc.link_mesh(f"AX_SL_Mount_Boss_{k}", bm_slb, mats["dark_mech"], coll, root, smooth=True, auto_uv=None)

    # 3 monturas caladas tipo spider RVac (30/150/270 deg, Z_MOUNT_VAC = 4.90 m)
    for k, deg in enumerate(RVAC_DEGS, start=1):
        rad = math.radians(deg)
        c, s = math.cos(rad), math.sin(rad)
        mx, my = 2.950 * c, 2.950 * s
        sc.make_tube(f"AX_RVac_Mount_Collar_{k}", (mx, my, 4.91), (mx, my, 5.30), 0.30, segs=24,
                     mat=mats["thrust_puck"], coll=coll, parent=root)

        # Spider mount abierto con aro exterior + 6 cartelas radiales
        bm_sp = bmesh.new()
        r_sp_in, r_sp_out = 0.31, 0.44
        n_sp = 24
        z_sp0, z_sp1 = 4.95, 5.26
        for ia in range(n_sp):
            a0 = 2.0 * math.pi * ia / n_sp
            a1 = 2.0 * math.pi * ((ia + 1) % n_sp) / n_sp
            c0, s0, c1, s1 = math.cos(a0), math.sin(a0), math.cos(a1), math.sin(a1)
            vo0 = bm_sp.verts.new((mx + r_sp_out * c0, my + r_sp_out * s0, z_sp0))
            vo1 = bm_sp.verts.new((mx + r_sp_out * c1, my + r_sp_out * s1, z_sp0))
            vo2 = bm_sp.verts.new((mx + r_sp_out * c1, my + r_sp_out * s1, z_sp1))
            vo3 = bm_sp.verts.new((mx + r_sp_out * c0, my + r_sp_out * s0, z_sp1))
            vi0 = bm_sp.verts.new((mx + r_sp_in * c0, my + r_sp_in * s0, z_sp0))
            vi1 = bm_sp.verts.new((mx + r_sp_in * c1, my + r_sp_in * s1, z_sp0))
            vi2 = bm_sp.verts.new((mx + r_sp_in * c1, my + r_sp_in * s1, z_sp1))
            vi3 = bm_sp.verts.new((mx + r_sp_in * c0, my + r_sp_in * s0, z_sp1))
            bm_sp.faces.new((vo0, vo1, vo2, vo3))
            bm_sp.faces.new((vi1, vi0, vi3, vi2))
            bm_sp.faces.new((vo0, vi0, vi1, vo1))
            bm_sp.faces.new((vo3, vo2, vi2, vi3))
        for ig in range(6):
            ga = rad + math.radians(60.0 * ig)
            M_gus = (Matrix.Translation((mx + 0.50 * math.cos(ga), my + 0.50 * math.sin(ga), 5.14))
                     @ Matrix.Rotation(ga, 4, 'Z')
                     @ Matrix.Diagonal((0.30, 0.055, 0.24, 1.0)))
            bmesh.ops.create_cube(bm_sp, size=1.0, matrix=M_gus)
        bmesh.ops.remove_doubles(bm_sp, verts=bm_sp.verts, dist=1e-4)
        bmesh.ops.recalc_face_normals(bm_sp, faces=bm_sp.faces)
        sc.apply_box_uv(bm_sp, scale=1.0)
        sc.link_mesh(f"AX_RVac_Spider_Mount_{k}", bm_sp, mats["thrust_puck"], coll, root, smooth=True, auto_uv=None)

        for d_ang in (-14.0, 14.0):
            wa = math.radians(deg + d_ang)
            wx, wy = (sc.R_IN - 0.12) * math.cos(wa), (sc.R_IN - 0.12) * math.sin(wa)
            sc.make_tube(f"AX_RVac_WallStrut_{k}_{int(d_ang)}", (mx, my, 5.14), (wx, wy, 6.25), 0.085, segs=12,
                         mat=mats["thrust_puck"], coll=coll, parent=root)
        px, py = 1.50 * c, 1.50 * s
        sc.make_tube(f"AX_RVac_CoreStrut_{k}", (mx, my, 5.12), (px, py, 5.16), 0.095, segs=12,
                     mat=mats["thrust_puck"], coll=coll, parent=root)
        sc.make_vacuum_jacket_pipe(
            f"AX_RVac_LOX_Feed_{k}",
            [(mx, my, 4.904), (mx, my, 5.12), (mx * 0.94, my * 0.94, 5.90)],
            radius=0.12, segs=16, elbow_radius=0.35, elbow_segs=6,
            bellows_fracs=(), flange_fracs=(),
            mat_jacket=mats["downcomer"], mat_bellows=mats["downcomer"],
            mat_flange=mats["downcomer"], coll=coll, parent=root,
        )

    # 5. 4 downcomers CH4 con camisa de vacío + tubería LOX Header (+1.15, -2.10) + línea GOX
    _add_four_ch4_downcomers("AX", 4.72, h_mod, mats, coll, root, is_ax=True)
    sc.make_vacuum_jacket_pipe(
        "AX_LOX_Header_Pipe",
        [(LOX_HEADER_XY[0], LOX_HEADER_XY[1], 5.30), (LOX_HEADER_XY[0], LOX_HEADER_XY[1], h_mod)],
        radius=0.14, segs=20, bellows_fracs=(0.50,), bellows_len=0.34, bellows_waves=6, bellows_amp=0.018,
        flange_fracs=(0.0, 0.977), flange_thick=0.05, flange_bolts=12,
        mat_jacket=mats["header_lox"], mat_bellows=mats["manifold_pipe"],
        mat_flange=mats["thrust_puck"], coll=coll, parent=root,
    )
    sc.make_tube("AX_Internal_GOX_Press_Line", (0.0, sc.R_IN - 0.48, 6.32), (0.0, sc.R_IN - 0.48, h_mod),
                 0.07, segs=12, mat=mats["copper"], coll=coll, parent=root)

    # 6. Panel SQD empotrado en R02 (4 cryo + 2 aux + 2 rieles guía + compuerta curva abatible +85°)
    sc.make_box("AX_SQD_Cavity_Backwall", (0.0, sc.R_IN - 0.36, 2.475), (1.06, 0.06, 1.18),
                mat=mats["sqd"], coll=coll, parent=root)
    for sx in (-0.52, 0.52):
        sc.make_box(f"AX_SQD_Cavity_Side_{'R' if sx > 0 else 'L'}", (sx, sc.R_IN - 0.215, 2.475), (0.05, 0.34, 1.18),
                    mat=mats["sqd"], coll=coll, parent=root)
    for sz in (1.90, 3.05):
        sc.make_box(f"AX_SQD_Cavity_Horiz_{int(sz * 10)}", (0.0, sc.R_IN - 0.215, sz), (1.06, 0.34, 0.05),
                    mat=mats["sqd"], coll=coll, parent=root)
    # 2 rieles guía verticales internos
    for lbl_r, rx in (("L", -0.43), ("R", 0.43)):
        sc.make_box(f"AX_SQD_GuideRail_{lbl_r}", (rx, sc.R_IN - 0.18, 2.475), (0.05, 0.22, 1.08),
                    mat=mats["thrust_puck"], coll=coll, parent=root)
    # 4 puertos criogénicos (2x2) + 2 puertos auxiliares
    cryo_idx = 1
    for dz in (2.74, 2.40):
        for dx in (-0.23, 0.23):
            sc.make_tube(f"AX_SQD_Cryo_Port_{cryo_idx}", (dx, sc.R_IN - 0.34, dz), (dx, sc.R_OUT - 0.04, dz),
                         0.095, segs=20, mat=mats["manifold_pipe"], coll=coll, parent=root)
            cryo_idx += 1
    for j, dx in enumerate((-0.20, 0.20), start=1):
        sc.make_tube(f"AX_SQD_Aux_Port_{j}", (dx, sc.R_IN - 0.34, 2.12), (dx, sc.R_OUT - 0.08, 2.12),
                     0.048, segs=14, mat=mats["copper"], coll=coll, parent=root)

    sqd_piv = sc.make_empty("AX_SQD_Cover_Pivot", (0.0, sc.R_OUT + 0.016, 3.060), coll, root, size=0.45)
    _make_curved_sqd_door("AX_SQD_Cover_Door", 3.060, 1.910, 3.040, 83.75, 96.25, mats["steel_a"], coll, sqd_piv,
                          corner_r=0.130, y_piv=sc.R_OUT + 0.016)

    # 7. Doble raceway sotavento (78°/102°) con deflectores inferiores + panel servicio 2 puertos + 2 pods RCS popa
    for lbl, deg in (("R", 78.0), ("L", 102.0)):
        _add_raceway_with_deflector("AX", lbl, deg, 2.05, h_mod, 0.32, 0.125, mats, coll, root, with_deflector=True)

    # Panel de servicio rectangular empotrado con 2 puertos redondos entre los deflectores (90°, Z = 4.05..4.65 m)
    bm_spn = bmesh.new()
    uv_spn = bm_spn.loops.layers.uv.verify()
    ret_bx = bmesh.ops.create_cube(
        bm_spn, size=1.0,
        matrix=Matrix.Translation((0.0, sc.R_OUT + 0.004, 4.35)) @ Matrix.Diagonal((0.68, 0.04, 0.56, 1.0)),
    )
    for v in ret_bx["verts"]:
        for f in v.link_faces:
            f.material_index = 0
    for px_p in (-0.17, 0.17):
        ret_pt = bmesh.ops.create_cone(
            bm_spn, cap_ends=True, cap_tris=False, segments=18,
            radius1=0.095, radius2=0.095, depth=0.055,
            matrix=Matrix.Translation((px_p, sc.R_OUT + 0.020, 4.35)) @ Matrix.Rotation(math.radians(90.0), 4, 'X'),
        )
        for v in ret_pt["verts"]:
            for f in v.link_faces:
                f.material_index = 1
    bmesh.ops.recalc_face_normals(bm_spn, faces=bm_spn.faces)
    for f in bm_spn.faces:
        sc._assign_face_box_uv(f, uv_spn, scale=1.0)
    sc.link_mesh("AX_Service_Panel_Lower", bm_spn, [mats["sqd"], mats["manifold_pipe"]], coll, root, smooth=True, auto_uv=None)

    _add_aft_rcs_pod("AX_Aft_RCS_Pod_R", 60.0, 4.30, mats, coll, root)
    _add_aft_rcs_pod("AX_Aft_RCS_Pod_L", 120.0, 4.30, mats, coll, root)

    # 8. Escudo térmico TPS continuo con bordes escalonados y chaflán lateral
    tps = sc.make_tps_cyl_shield(
        "AX_TPS_Shield", 0.000, h_mod,
        mat_tps=mats["tps"], mat_blanket=mats["blanket"],
        coll=coll, parent=root, staggered_edges=True, step_bevel=0.020, uv_z_offset=sc.Z_AX0,
    )
    return root, tps, sqd_piv


def build_mod_02_a3(mats: dict, parent_coll, ship_root):
    """SHIP_MOD_02_A3 (Z = 7.3152 -> 14.6304 m): Anillos R05-R08 (steel_a), 4 downcomers CH4 con camisa de vacío
    y fuelles, Slosh baffles 1/2 con pasos estancos, H-doublers Aft Flaps, QD lateral, 2 parches TPS sotavento y TPS."""
    coll = sc.get_coll("SHIP_MOD_02_A3", parent_coll)
    root = sc.make_empty("SHIP_MOD_02_A3_Root", (0.0, 0.0, sc.Z_A30), coll, ship_root, size=1.2)
    h_mod = sc.Z_A31 - sc.Z_A30  # 7.3152 m

    for i in range(4):
        zr0 = i * sc.RING_H
        sc.make_cyl_ring(f"A3_Ring_R0{i + 5}", zr0, sc.RING_H, mat=mats["steel_a"], coll=coll, parent=root)
        sc.make_vertical_wave_weld(f"A3_WaveWeld_R0{i + 5}", zr0, sc.RING_H,
                                   ang_deg=(65.0 + 137.5 * i) % 360.0, mat=mats["weld"], coll=coll, parent=root)
        if i > 0:
            sc.make_weld_band(f"A3_Weld_R0{i + 4}_R0{i + 5}", zr0, mat=mats["weld"], coll=coll, parent=root)

    sc.make_stringers("A3_Internal_Stringers_64x", 0.04, h_mod - 0.04, count=64,
                      depth=0.09, width=0.055, mat=mats["stringer"], coll=coll, parent=root, omega_profile=True)
    sc.make_perforated_slosh_baffle("A3_LOX_Slosh_Baffle_1", 2.15, radial_depth=0.38, height=0.08,
                                    mat=mats["dome"], coll=coll, parent=root)
    sc.make_perforated_slosh_baffle("A3_LOX_Slosh_Baffle_2", 5.25, radial_depth=0.38, height=0.08,
                                    mat=mats["dome"], coll=coll, parent=root)

    # 4 downcomers con fuelles despejados de los planos de slosh baffles (2.15 y 5.25 m)
    _add_four_ch4_downcomers(
        "A3", 0.0, h_mod, mats, coll, root,
        bellows_fracs=(0.14, 0.50, 0.86), baffle_z_list=(2.15, 5.25), is_ax=False,
        baffle_radial_depth=0.38,
    )

    # H-doublers curvos de Aft Flaps
    _make_curved_h_doubler("A3_AftFlap_HDoubler_R",  1.0, 2.80, 4.40, mats["steel_a"], coll, root)
    _make_curved_h_doubler("A3_AftFlap_HDoubler_L", -1.0, 2.80, 4.40, mats["steel_a"], coll, root)

    # Doble raceway paralelo + puerto QD circular anillado (44°, Z_local=2.13 m) + venteo LOX enrasado + LOX Header + GOX
    for lbl, deg in (("R", 78.0), ("L", 102.0)):
        _add_raceway_with_deflector("A3", lbl, deg, 0.0, h_mod, 0.32, 0.125, mats, coll, root)

    qd_rad = math.radians(44.0)
    qd_rot = Matrix.Rotation(qd_rad, 4, 'Z')
    bm_qd = bmesh.new()
    uv_qd = bm_qd.loops.layers.uv.verify()
    qd_m = qd_rot @ Matrix.Translation((sc.R_OUT + 0.015, 0.0, 2.13)) @ Matrix.Rotation(math.radians(90.0), 4, 'Y')
    for r_c, d_c, m_i in ((0.28, 0.045, 0), (0.19, 0.060, 1), (0.09, 0.075, 2)):
        ret_q = bmesh.ops.create_cone(bm_qd, cap_ends=True, cap_tris=False, segments=24,
                                      radius1=r_c, radius2=r_c * 0.92, depth=d_c, matrix=qd_m)
        for v in ret_q["verts"]:
            for f in v.link_faces:
                f.material_index = m_i
    bmesh.ops.recalc_face_normals(bm_qd, faces=bm_qd.faces)
    for f in bm_qd.faces:
        sc._assign_face_box_uv(f, uv_qd, scale=1.0)
    sc.link_mesh("A3_Side_QD_Port_R", bm_qd, [mats["thrust_puck"], mats["dark_mech"], mats["manifold_pipe"]],
                 coll, root, smooth=True, sharp_angle_deg=30.0, auto_uv=None)

    # Venteo LOX ovalado de bajo perfil (<= 0.020 m de relieve sobre R_OUT)
    bm_vt = bmesh.new()
    uv_vt = bm_vt.loops.layers.uv.verify()
    vt_fr = bmesh.ops.create_cone(
        bm_vt, cap_ends=True, cap_tris=False, segments=24,
        radius1=0.145, radius2=0.132, depth=0.032,
        matrix=Matrix.Translation((0.0, sc.R_OUT - 0.002, 5.72))
        @ Matrix.Diagonal((1.35, 1.0, 0.72, 1.0))
        @ Matrix.Rotation(math.radians(90.0), 4, 'X'),
    )
    for v in vt_fr["verts"]:
        for f in v.link_faces:
            f.material_index = 0
    vt_in = bmesh.ops.create_cone(
        bm_vt, cap_ends=True, cap_tris=False, segments=20,
        radius1=0.105, radius2=0.105, depth=0.034,
        matrix=Matrix.Translation((0.0, sc.R_OUT + 0.000, 5.72))
        @ Matrix.Diagonal((1.35, 1.0, 0.68, 1.0))
        @ Matrix.Rotation(math.radians(90.0), 4, 'X'),
    )
    for v in vt_in["verts"]:
        for f in v.link_faces:
            f.material_index = 1
    bmesh.ops.recalc_face_normals(bm_vt, faces=bm_vt.faces)
    for f in bm_vt.faces:
        sc._assign_face_box_uv(f, uv_vt, scale=1.0)
    sc.link_mesh("A3_LOX_Cryo_Vent_Port", bm_vt, [mats["steel_a"], mats["dark_mech"]],
                 coll, root, smooth=True, sharp_angle_deg=30.0, auto_uv=None)

    sc.make_vacuum_jacket_pipe(
        "A3_LOX_Header_Pipe",
        [(LOX_HEADER_XY[0], LOX_HEADER_XY[1], 0.0), (LOX_HEADER_XY[0], LOX_HEADER_XY[1], h_mod)],
        radius=0.14, segs=20, bellows_fracs=(0.14, 0.86), bellows_len=0.36, bellows_waves=6, bellows_amp=0.018,
        flange_fracs=(0.008, 0.992), flange_thick=0.055, flange_bolts=12,
        mat_jacket=mats["header_lox"], mat_bellows=mats["manifold_pipe"],
        mat_flange=mats["thrust_puck"], coll=coll, parent=root,
    )
    sc.make_tube("A3_Internal_GOX_Press_Line", (0.0, sc.R_IN - 0.48, 0.0), (0.0, sc.R_IN - 0.48, h_mod),
                 0.07, segs=12, mat=mats["copper"], coll=coll, parent=root)

    # 2 parches TPS inferiores en sotavento (Z_world = 11.415..14.315 m)
    _add_leeward_tps_patch("A3_TPS_Leeward_Patch_R", 22.0, 58.0, 4.10, 7.00, sc.Z_A30, mats["tps_leeward_patch"], coll, root)
    _add_leeward_tps_patch("A3_TPS_Leeward_Patch_L", 122.0, 158.0, 4.10, 7.00, sc.Z_A30, mats["tps_leeward_patch"], coll, root)

    tps = sc.make_tps_cyl_shield(
        "A3_TPS_Shield", 0.000, h_mod,
        mat_tps=mats["tps"], mat_blanket=mats["blanket"],
        coll=coll, parent=root, staggered_edges=True, step_bevel=0.020, uv_z_offset=sc.Z_A30,
    )
    return root, tps


def build_mod_03_a2(mats: dict, parent_coll, ship_root):
    """SHIP_MOD_03_A2 (Z = 14.6304 -> 20.1168 m): Anillos R09-R11 (steel_a), 4 downcomers CH4 con camisa de vacío
    y fuelles, Slosh baffle superior con paso estanco, raceways escalonados a CX, LOX Header + GOX y TPS continuo."""
    coll = sc.get_coll("SHIP_MOD_03_A2", parent_coll)
    root = sc.make_empty("SHIP_MOD_03_A2_Root", (0.0, 0.0, sc.Z_A20), coll, ship_root, size=1.2)
    h_mod = sc.Z_A21 - sc.Z_A20  # 5.4864 m

    for i in range(3):
        zr0 = i * sc.RING_H
        r_num = i + 9
        sc.make_cyl_ring(f"A2_Ring_R{r_num:02d}", zr0, sc.RING_H, mat=mats["steel_a"], coll=coll, parent=root)
        sc.make_vertical_wave_weld(f"A2_WaveWeld_R{r_num:02d}", zr0, sc.RING_H,
                                   ang_deg=(120.0 + 137.5 * i) % 360.0, mat=mats["weld"], coll=coll, parent=root)
        if i > 0:
            sc.make_weld_band(f"A2_Weld_R{r_num - 1:02d}_R{r_num:02d}", zr0, mat=mats["weld"], coll=coll, parent=root)

    sc.make_stringers("A2_Internal_Stringers_64x", 0.04, h_mod - 0.04, count=64,
                      depth=0.085, width=0.055, mat=mats["stringer"], coll=coll, parent=root, omega_profile=True)
    sc.make_perforated_slosh_baffle("A2_LOX_Slosh_Baffle_Upper", 2.75, radial_depth=0.35, height=0.08,
                                    mat=mats["dome"], coll=coll, parent=root)

    _add_four_ch4_downcomers(
        "A2", 0.0, h_mod, mats, coll, root,
        bellows_fracs=(0.20, 0.80), baffle_z_list=(2.75,), is_ax=False,
        baffle_radial_depth=0.35,
    )

    for lbl, deg in (("R", 78.0), ("L", 102.0)):
        _add_raceway_with_deflector(
            "A2", lbl, deg, 0.0, h_mod, 0.32, 0.125, mats, coll, root,
            step_z=4.90, width_top=0.26, depth_top=0.10,
        )

    sc.make_vacuum_jacket_pipe(
        "A2_LOX_Header_Pipe",
        [(LOX_HEADER_XY[0], LOX_HEADER_XY[1], 0.0), (LOX_HEADER_XY[0], LOX_HEADER_XY[1], h_mod)],
        radius=0.14, segs=20, bellows_fracs=(0.20, 0.80), bellows_len=0.36, bellows_waves=6, bellows_amp=0.018,
        flange_fracs=(0.010, 0.990), flange_thick=0.055, flange_bolts=12,
        mat_jacket=mats["header_lox"], mat_bellows=mats["manifold_pipe"],
        mat_flange=mats["thrust_puck"], coll=coll, parent=root,
    )
    sc.make_tube("A2_Internal_GOX_Press_Line", (0.0, sc.R_IN - 0.48, 0.0), (0.0, sc.R_IN - 0.48, h_mod),
                 0.07, segs=12, mat=mats["copper"], coll=coll, parent=root)

    tps = sc.make_tps_cyl_shield(
        "A2_TPS_Shield", 0.000, h_mod,
        mat_tps=mats["tps"], mat_blanket=mats["blanket"],
        coll=coll, parent=root, staggered_edges=True, step_bevel=0.020, uv_z_offset=sc.Z_A20,
    )
    return root, tps
