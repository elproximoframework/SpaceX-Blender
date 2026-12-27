#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_29_can_crusher_actuators_hero.py
==========================================
Constructor paramétrico 100% original (Python/BMesh) para Blender 5.1.2 del activo:
  MCH_29_can_crusher_actuators_hero — Módulo Macro de Actuadores Hidráulicos,
  Células de Carga y Galgas Extensométricas del Can Crusher #1.

Características principales:
- Envolvente métrica 1:1 Z-up: 9.60 x 9.60 x 4.50 m, base en Z = 0.000 m, origen (0, 0, 0).
- 20 actuadores hidráulicos sobre círculo de paso R = 4.75 m (paso exacto 18.0 deg),
  compatibles con espécimen Ø 9.00 m y cabezal de compresión Ø 9.80 m (Z in-situ 7.8-15.0 m).
- 20 células de carga anulares tipo pancake, anillo telemétrico R = 4.48 m, 20 cajas de
  rosetas extensométricas con conectores circulares y cableado hacia 4 armarios NEMA-4X.
- Rig `CTRL_Empty` con `CTRL_AxialPistons_Z`, `CTRL_LoadCell_Collar` y `CTRL_Manifold_Valves`.
- Perfiles duales `--profile CINEMA|WEBGL|BOTH` (por defecto `BOTH`).
"""

from __future__ import annotations

import argparse
import math
import sys
sys.dont_write_bytecode = True
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import bmesh
import bpy
from mathutils import Matrix, Vector

_HERE = Path(__file__).resolve().parent
_SCRIPTS_DIR = _HERE.parent
for _p in (str(_SCRIPTS_DIR), str(_HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import config_paths  # noqa: E402
import machinery_geo_utils as geo  # noqa: E402
import machinery_pbr_kit as pbr  # noqa: E402

ASSET_ID = "MCH_29_can_crusher_actuators_hero"
FAMILY = "W6"

ACTUATOR_COUNT = 20
ACTUATOR_STEP_DEG = 18.0
ACTUATOR_PHASE_DEG = 9.0
ACTUATOR_PCD_R = 4.75

PIVOT_AXIAL_PISTONS = (0.0, 0.0, 2.38)
PIVOT_LOADCELL_COLLAR = (0.0, 0.0, 0.57)
PIVOT_MANIFOLD_VALVE = (4.42, 0.0, 1.10)


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    args_list = list(argv)
    if "--" in args_list:
        args_list = args_list[args_list.index("--") + 1 :]
    else:
        args_list = []
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--profile",
        choices=("CINEMA", "WEBGL", "BOTH"),
        default="BOTH",
        help="Perfil de construcción/exportación (por defecto BOTH)",
    )
    return ap.parse_args(args_list)


def _shift_bmesh_to_pivot(
    bm: bmesh.types.BMesh, pivot_local_m: Tuple[float, float, float]
) -> None:
    offset = Vector(pivot_local_m)
    for v in bm.verts:
        v.co -= offset


def _add_local_ctrl(
    name: str,
    pivot_local_m: Tuple[float, float, float],
    coll: bpy.types.Collection,
    parent: bpy.types.Object,
    loc_limits: Optional[Dict[str, Tuple[float, float]]] = None,
    rot_limits_deg: Optional[Dict[str, Tuple[float, float]]] = None,
    size: float = 0.45,
) -> bpy.types.Object:
    pivot_name = f"Pivot_{name.removeprefix('CTRL_')}"
    pivot_empty = geo.create_ctrl_empty(
        pivot_name,
        location=pivot_local_m,
        coll=coll,
        parent=parent,
        display_type="PLAIN_AXES",
        size=0.18,
    )
    ctrl = geo.create_ctrl_empty(
        name,
        location=(0.0, 0.0, 0.0),
        coll=coll,
        parent=pivot_empty,
        display_type="ARROWS",
        size=size,
    )
    if loc_limits:
        con = ctrl.constraints.new(type="LIMIT_LOCATION")
        con.owner_space = "LOCAL"
        for ax in ("x", "y", "z"):
            if ax in loc_limits:
                lo, hi = loc_limits[ax]
                setattr(con, f"use_min_{ax}", True)
                setattr(con, f"use_max_{ax}", True)
                setattr(con, f"min_{ax}", float(lo))
                setattr(con, f"max_{ax}", float(hi))
    if rot_limits_deg:
        con = ctrl.constraints.new(type="LIMIT_ROTATION")
        con.owner_space = "LOCAL"
        for ax in ("x", "y", "z"):
            if ax in rot_limits_deg:
                lo, hi = rot_limits_deg[ax]
                setattr(con, f"use_limit_{ax}", True)
                setattr(con, f"min_{ax}", math.radians(float(lo)))
                setattr(con, f"max_{ax}", math.radians(float(hi)))
    return ctrl


def _add_fast_hex_bolt(
    bm: bmesh.types.BMesh,
    pos: Tuple[float, float, float],
    bolt_radius: float = 0.012,
    head_height: float = 0.012,
    with_washer: bool = False,
    mat_idx: int = 0,
) -> None:
    """Perno hexagonal estanco de bajo poligonaje (sin bmesh.ops.bevel por instancia)."""
    px, py, pz = pos
    z0 = pz
    if with_washer:
        wh = max(0.0025, head_height * 0.28)
        geo.add_cylinder_between(
            bm, (px, py, z0), (px, py, z0 + wh), r0=bolt_radius * 1.4, segs=8, bevel_caps=0.0, mat_idx=mat_idx
        )
        z0 += wh
    geo.add_cylinder_between(
        bm, (px, py, z0), (px, py, z0 + head_height), r0=bolt_radius, segs=6, bevel_caps=0.0, mat_idx=mat_idx
    )


def _add_fast_flanged_ring(
    bm: bmesh.types.BMesh,
    center: Tuple[float, float, float],
    flange_od: float,
    flange_id: float,
    flange_thick: float,
    pcd: float,
    bolt_count: int,
    bolt_radius: float,
    segs_ring: int,
    with_washer: bool,
    mat_flange_idx: int,
    mat_bolt_idx: int,
) -> None:
    c = Vector(center)
    geo._add_hollow_ring_solid(
        bm,
        center=c,
        normal=Vector((0.0, 0.0, 1.0)),
        outer_r=0.5 * flange_od,
        inner_r=0.5 * flange_id,
        thickness=flange_thick,
        segs=max(10, segs_ring),
        mat_idx=mat_flange_idx,
    )
    if bolt_count > 0:
        r_pcd = 0.5 * pcd
        z_top = c.z + 0.5 * flange_thick
        for i in range(bolt_count):
            a = (2.0 * math.pi * i) / bolt_count
            _add_fast_hex_bolt(
                bm,
                (c.x + r_pcd * math.cos(a), c.y + r_pcd * math.sin(a), z_top),
                bolt_radius=bolt_radius,
                head_height=bolt_radius * 0.95,
                with_washer=with_washer,
                mat_idx=mat_bolt_idx,
            )


def _add_annular_ring(
    bm: bmesh.types.BMesh,
    z_bot: float,
    z_top: float,
    r_in: float,
    r_out: float,
    segs: int = 48,
    mat_idx: int = 0,
) -> List[bmesh.types.BMFace]:
    thickness = z_top - z_bot
    cz = 0.5 * (z_bot + z_top)
    return geo._add_hollow_ring_solid(
        bm,
        center=Vector((0.0, 0.0, cz)),
        normal=Vector((0.0, 0.0, 1.0)),
        outer_r=r_out,
        inner_r=r_in,
        thickness=thickness,
        segs=max(12, segs),
        mat_idx=mat_idx,
    )


def _add_wedge_gusset(
    bm: bmesh.types.BMesh,
    p_inner_bot: Tuple[float, float, float],
    p_outer_bot: Tuple[float, float, float],
    p_inner_top: Tuple[float, float, float],
    thickness: float = 0.022,
    mat_idx: int = 0,
) -> List[bmesh.types.BMFace]:
    v0 = Vector(p_inner_bot)
    v1 = Vector(p_outer_bot)
    v2 = Vector(p_inner_top)
    side = (v1 - v0).cross(v2 - v0)
    if side.length < 1e-6:
        return []
    n = side.normalized() * (0.5 * thickness)
    a0, a1, a2 = bm.verts.new(v0 - n), bm.verts.new(v1 - n), bm.verts.new(v2 - n)
    b0, b1, b2 = bm.verts.new(v0 + n), bm.verts.new(v1 + n), bm.verts.new(v2 + n)
    faces = [
        bm.faces.new((a0, a2, a1)),
        bm.faces.new((b0, b1, b2)),
        bm.faces.new((a0, a1, b1, b0)),
        bm.faces.new((a1, a2, b2, b1)),
        bm.faces.new((a2, a0, b0, b2)),
    ]
    geo._recalc_part_normals(bm, faces)
    return geo._set_faces_mat(faces, mat_idx)


def _add_pipe_ring(
    bm: bmesh.types.BMesh,
    radius: float,
    z_height: float,
    pipe_r: float,
    n_arc: int = 40,
    segs_rad: int = 10,
    mat_idx: int = 0,
) -> List[bmesh.types.BMFace]:
    pts = []
    for k in range(n_arc):
        ang = (2.0 * math.pi * k) / n_arc
        pts.append(Vector((radius * math.cos(ang), radius * math.sin(ang), z_height)))

    rings: List[List[bmesh.types.BMVert]] = []
    for k in range(n_arc):
        p_prev = pts[(k - 1) % n_arc]
        p_curr = pts[k]
        p_next = pts[(k + 1) % n_arc]
        tg = (p_next - p_prev).normalized()
        rad_out = Vector((p_curr.x, p_curr.y, 0.0)).normalized()
        up = tg.cross(rad_out).normalized()
        ring = []
        for s in range(segs_rad):
            a = (2.0 * math.pi * s) / segs_rad
            pos = p_curr + (rad_out * math.cos(a) + up * math.sin(a)) * pipe_r
            ring.append(bm.verts.new(pos))
        rings.append(ring)

    faces: List[bmesh.types.BMFace] = []
    for k in range(n_arc):
        ra = rings[k]
        rb = rings[(k + 1) % n_arc]
        for s in range(segs_rad):
            ns = (s + 1) % segs_rad
            faces.append(bm.faces.new((ra[s], ra[ns], rb[ns], rb[s])))
    geo._recalc_part_normals(bm, faces)
    return geo._set_faces_mat(faces, mat_idx)


def _add_fast_catenary_hose(
    bm: bmesh.types.BMesh,
    p0: Tuple[float, float, float],
    p1: Tuple[float, float, float],
    sag: float,
    radius: float,
    segs_length: int,
    segs_radial: int,
    add_fittings: bool,
    mat_hose_idx: int,
    mat_fitting_idx: int,
) -> None:
    """Manguera catenaria sin bevel_caps en racores (ahorro de triángulos y tiempo BMesh)."""
    v0 = Vector(p0)
    v1 = Vector(p1)
    chord = v1 - v0
    dist = chord.length
    if dist < 1e-5:
        return
    n_steps = max(4, int(segs_length))
    n_rad = max(5, int(segs_radial))

    pts: List[Vector] = []
    for i in range(n_steps + 1):
        t = i / n_steps
        pt = v0.lerp(v1, t)
        pt.z -= sag * 4.0 * t * (1.0 - t)
        pts.append(pt)

    tangents: List[Vector] = []
    for i in range(len(pts)):
        if i == 0:
            tg = pts[1] - pts[0]
        elif i == len(pts) - 1:
            tg = pts[-1] - pts[-2]
        else:
            tg = pts[i + 1] - pts[i - 1]
        tangents.append(chord.normalized() if tg.length < 1e-8 else tg.normalized())

    u_cur, v_cur, _ = geo._ortho_basis(tangents[0])
    rings: List[List[bmesh.types.BMVert]] = []
    for i, (pt, tg) in enumerate(zip(pts, tangents)):
        if i > 0:
            q = tangents[i - 1].rotation_difference(tg)
            u_cur = (q @ u_cur).normalized()
            v_cur = tg.cross(u_cur).normalized()
        ring = []
        for k in range(n_rad):
            ang = (2.0 * math.pi * k) / n_rad
            ring.append(bm.verts.new(pt + (u_cur * math.cos(ang) + v_cur * math.sin(ang)) * radius))
        rings.append(ring)

    hose_faces: List[bmesh.types.BMFace] = [
        bm.faces.new(list(reversed(rings[0]))),
        bm.faces.new(rings[-1]),
    ]
    for i in range(len(rings) - 1):
        ra, rb = rings[i], rings[i + 1]
        for k in range(n_rad):
            nk = (k + 1) % n_rad
            hose_faces.append(bm.faces.new((ra[k], ra[nk], rb[nk], rb[k])))
    geo._recalc_part_normals(bm, hose_faces)
    geo._set_faces_mat(hose_faces, mat_hose_idx)

    if add_fittings:
        fr = radius * 1.45
        fl = min(0.050, dist * 0.25)
        for end_pt, tg in ((pts[0], tangents[0]), (pts[-1], -tangents[-1])):
            geo.add_cylinder_between(
                bm, end_pt, end_pt + tg * fl, r0=fr, segs=6, bevel_caps=0.0, mat_idx=mat_fitting_idx
            )


def _build_materials(prof: str) -> Tuple[List[bpy.types.Material], Dict[str, int]]:
    kit = pbr.build_machinery_materials(profile=prof)
    rig_blue = pbr.make_industrial_paint_mat(
        "MCH_Mat_SpaceX_Rig_Blue",
        hex_color="#0F3C8A",
        wear_amount=0.20,
        grime_ao_strength=0.35,
        metallic=0.24,
        rough_min=0.30,
        rough_max=0.46,
        coat_weight=0.35,
        profile=prof,
    )
    ordered = [
        ("structural_steel", kit["structural_steel"]),  # 0
        ("spacex_slate", kit["spacex_slate"]),          # 1
        ("cast_iron", kit["cast_iron"]),                # 2
        ("steel_304l", kit["steel_304l"]),              # 3
        ("chrome_rod", kit["chrome_rod"]),              # 4
        ("galvanized", kit["galvanized"]),              # 5
        ("brass", kit["brass"]),                        # 6
        ("copper", kit["copper"]),                      # 7
        ("rubber_hose", kit["rubber_hose"]),            # 8
        ("caution_yellow", kit["caution_yellow"]),      # 9
        ("jlg_orange", kit["jlg_orange"]),              # 10
        ("safety_red", kit["safety_red"]),              # 11
        ("hazard_stripes", kit["hazard_stripes"]),      # 12
        ("wll_plate", kit["wll_plate"]),                # 13
        ("safety_sign", kit["safety_sign"]),            # 14
        ("hmi_screen", kit["hmi_screen"]),              # 15
        ("led_green", kit["led_green"]),                # 16
        ("led_amber", kit["led_amber"]),                # 17
        ("led_red", kit["led_red"]),                    # 18
        ("spacex_rig_blue", rig_blue),                  # 19
    ]
    mat_list = [m for _, m in ordered]
    idx = {k: i for i, (k, _) in enumerate(ordered)}
    return mat_list, idx


def build_asset(profile: str = "CINEMA") -> Dict[str, object]:
    prof = profile.upper()
    is_cinema = prof == "CINEMA"

    geo.setup_metric_scene(clear_scene=True)
    coll, root = geo.create_asset_hierarchy(ASSET_ID, clear_existing=False)
    mat_list, mi = _build_materials(prof)

    # Controladores CTRL_Empty
    ctrl_pistons = _add_local_ctrl(
        "CTRL_AxialPistons_Z",
        PIVOT_AXIAL_PISTONS,
        coll,
        root,
        loc_limits={"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (-0.45, 0.25)},
        size=0.55,
    )
    ctrl_loadcell = _add_local_ctrl(
        "CTRL_LoadCell_Collar",
        PIVOT_LOADCELL_COLLAR,
        coll,
        ctrl_pistons,
        loc_limits={"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (-0.06, 0.06)},
        size=0.40,
    )
    ctrl_valves = _add_local_ctrl(
        "CTRL_Manifold_Valves",
        PIVOT_MANIFOLD_VALVE,
        coll,
        root,
        rot_limits_deg={"x": (0.0, 0.0), "y": (0.0, 90.0), "z": (0.0, 0.0)},
        size=0.30,
    )

    ring_segs = 48 if is_cinema else 32
    cyl_segs = 18 if is_cinema else 12
    hose_len_segs = 10 if is_cinema else 6
    hose_rad_segs = 6

    station_angles = [
        math.radians(ACTUATOR_PHASE_DEG + ACTUATOR_STEP_DEG * k)
        for k in range(ACTUATOR_COUNT)
    ]

    # ==========================================================================
    # 1. ANILLO INFERIOR DE EMPALME Y REACCIÓN (Z = 0.000..0.380 m)
    # ==========================================================================
    bm_base = bmesh.new()
    _add_annular_ring(bm_base, 0.000, 0.140, 4.300, 4.780, segs=ring_segs, mat_idx=mi["structural_steel"])
    _add_annular_ring(bm_base, 0.140, 0.230, 4.360, 4.720, segs=ring_segs, mat_idx=mi["spacex_slate"])

    for ang in station_angles:
        ca, sa = math.cos(ang), math.sin(ang)
        geo.add_beveled_box(
            bm_base,
            center=(4.62 * ca, 4.62 * sa, 0.140),
            dims=(0.36, 0.42, 0.28),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.006 if is_cinema else 0.0,
            bevel_segments=1,
            mat_idx=mi["cast_iron"],
        )
        n_b = 4 if is_cinema else 2
        bolt_offsets = [(-0.12, -0.14), (-0.12, 0.14), (0.12, -0.14), (0.12, 0.14)][:n_b]
        for bx_l, by_l in bolt_offsets:
            bx = 4.62 * ca + bx_l * ca - by_l * sa
            by = 4.62 * sa + bx_l * sa + by_l * ca
            _add_fast_hex_bolt(
                bm_base,
                (bx, by, 0.280),
                bolt_radius=0.018,
                head_height=0.018,
                with_washer=is_cinema,
                mat_idx=mi["galvanized"],
            )
        for s_off in (-0.15, 0.15):
            px_in = 4.34 * ca - s_off * sa
            py_in = 4.34 * sa + s_off * ca
            px_out = 4.54 * ca - s_off * sa
            py_out = 4.54 * sa + s_off * ca
            _add_wedge_gusset(
                bm_base,
                (px_in, py_in, 0.140),
                (px_out, py_out, 0.140),
                (px_in, py_in, 0.340),
                thickness=0.020,
                mat_idx=mi["structural_steel"],
            )

    for deg in (0.0, 90.0, 180.0, 270.0):
        ang = math.radians(deg)
        ca, sa = math.cos(ang), math.sin(ang)
        geo.add_beveled_box(
            bm_base,
            center=(4.700 * ca, 4.700 * sa, 0.190),
            dims=(0.200, 0.560, 0.380),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.008 if is_cinema else 0.004,
            bevel_segments=1,
            mat_idx=mi["hazard_stripes"],
        )
        geo.add_beveled_box(
            bm_base,
            center=(4.792 * ca + 0.16 * (-sa), 4.792 * sa + 0.16 * ca, 0.250),
            dims=(0.012, 0.220, 0.140),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.0,
            mat_idx=mi["wll_plate"],
        )
        geo.add_beveled_box(
            bm_base,
            center=(4.792 * ca - 0.16 * (-sa), 4.792 * sa - 0.16 * ca, 0.250),
            dims=(0.012, 0.200, 0.140),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.0,
            mat_idx=mi["safety_sign"],
        )

    geo.finish_bmesh_to_object(
        "MCH_29_Lower_Reaction_Ring_Anchor",
        bm_base,
        mat_list,
        coll,
        parent=root,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 2. CAMISAS HIDRÁULICAS, COLECTORES, SERVOVÁLVULAS, MANGUERAS Y ARMARIOS
    # ==========================================================================
    bm_hyd = bmesh.new()

    _add_pipe_ring(
        bm_hyd, radius=4.38, z_height=0.92, pipe_r=0.048,
        n_arc=40 if is_cinema else 24, segs_rad=8 if is_cinema else 6,
        mat_idx=mi["steel_304l"],
    )
    _add_pipe_ring(
        bm_hyd, radius=4.38, z_height=1.24, pipe_r=0.044,
        n_arc=40 if is_cinema else 24, segs_rad=8 if is_cinema else 6,
        mat_idx=mi["steel_304l"],
    )

    for k, ang in enumerate(station_angles):
        ca, sa = math.cos(ang), math.sin(ang)
        tx, ty = -sa, ca
        cx_a, cy_a = ACTUATOR_PCD_R * ca, ACTUATOR_PCD_R * sa

        for sgn in (-0.095, 0.095):
            geo.add_beveled_box(
                bm_hyd,
                center=(cx_a + sgn * tx, cy_a + sgn * ty, 0.340),
                dims=(0.24, 0.042, 0.20),
                rot_euler=(0.0, 0.0, ang),
                bevel_width=0.004 if is_cinema else 0.0,
                bevel_segments=1,
                mat_idx=mi["cast_iron"],
            )
        geo.add_cylinder_between(
            bm_hyd,
            (cx_a - 0.145 * tx, cy_a - 0.145 * ty, 0.370),
            (cx_a + 0.145 * tx, cy_a + 0.145 * ty, 0.370),
            r0=0.044,
            segs=12 if is_cinema else 8,
            bevel_caps=0.0,
            mat_idx=mi["chrome_rod"],
        )

        # Camisa hidráulica pesada (Ø 0.29 m, Z = 0.42..2.36 m)
        geo.add_cylinder_between(
            bm_hyd,
            (cx_a, cy_a, 0.420),
            (cx_a, cy_a, 2.360),
            r0=0.145,
            segs=cyl_segs,
            bevel_caps=0.008 if is_cinema else 0.0,
            mat_idx=mi["spacex_slate"],
        )
        # Collarín prensaestopas superior apernado (Ø 0.33 m, Z = 2.26..2.42 m)
        _add_fast_flanged_ring(
            bm_hyd,
            center=(cx_a, cy_a, 2.340),
            flange_od=0.330,
            flange_id=0.196,
            flange_thick=0.120,
            pcd=0.276,
            bolt_count=8 if is_cinema else 4,
            bolt_radius=0.012,
            segs_ring=cyl_segs,
            with_washer=is_cinema,
            mat_flange_idx=mi["cast_iron"],
            mat_bolt_idx=mi["galvanized"],
        )

        # 2 puertos hidráulicos SAE en latón
        p_in_bot = (cx_a - 0.145 * ca, cy_a - 0.145 * sa, 0.620)
        p_in_top = (cx_a - 0.145 * ca, cy_a - 0.145 * sa, 2.120)
        for p_port in (p_in_bot, p_in_top):
            geo.add_cylinder_between(
                bm_hyd,
                p_port,
                (p_port[0] - 0.055 * ca, p_port[1] - 0.055 * sa, p_port[2]),
                r0=0.024,
                segs=6,
                bevel_caps=0.0,
                mat_idx=mi["brass"],
            )

        # Ménsula de soporte colector y bloque de servoválvula proporcional
        geo.add_beveled_box(
            bm_hyd,
            center=(4.46 * ca, 4.46 * sa, 1.080),
            dims=(0.24, 0.16, 0.42),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.0,
            mat_idx=mi["structural_steel"],
        )
        geo.add_beveled_box(
            bm_hyd,
            center=(4.30 * ca, 4.30 * sa, 1.080),
            dims=(0.14, 0.18, 0.20),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.004 if is_cinema else 0.0,
            bevel_segments=1,
            mat_idx=mi["cast_iron"],
        )
        geo.add_cylinder_between(
            bm_hyd,
            (4.24 * ca, 4.24 * sa, 1.150),
            (4.18 * ca, 4.18 * sa, 1.150),
            r0=0.028,
            segs=8,
            bevel_caps=0.0,
            mat_idx=mi["brass"],
        )
        geo.add_cylinder_between(
            bm_hyd,
            (4.30 * ca + 0.05 * tx, 4.30 * sa + 0.05 * ty, 1.180),
            (4.30 * ca + 0.05 * tx, 4.30 * sa + 0.05 * ty, 1.240),
            r0=0.036,
            segs=10 if is_cinema else 8,
            bevel_caps=0.0,
            mat_idx=mi["brass"],
        )
        geo.add_cylinder_between(
            bm_hyd,
            (4.27 * ca + 0.05 * tx, 4.27 * sa + 0.05 * ty, 1.240),
            (4.25 * ca + 0.05 * tx, 4.25 * sa + 0.05 * ty, 1.240),
            r0=0.032,
            segs=10 if is_cinema else 8,
            bevel_caps=0.0,
            mat_idx=mi["hmi_screen"],
        )

        if k != 0:
            geo.add_cylinder_between(
                bm_hyd,
                (4.30 * ca - 0.06 * tx, 4.30 * sa - 0.06 * ty, 1.080),
                (4.30 * ca - 0.16 * tx, 4.30 * sa - 0.16 * ty, 1.160),
                r0=0.010,
                segs=6,
                bevel_caps=0.0,
                mat_idx=mi["safety_red"],
            )

        p_sv_lo = (4.30 * ca - 0.06 * tx, 4.30 * sa - 0.06 * ty, 0.980)
        p_sv_hi = (4.30 * ca + 0.06 * tx, 4.30 * sa + 0.06 * ty, 1.160)
        _add_fast_catenary_hose(
            bm_hyd,
            p_sv_lo,
            (p_in_bot[0] - 0.055 * ca, p_in_bot[1] - 0.055 * sa, p_in_bot[2]),
            sag=0.14,
            radius=0.015,
            segs_length=hose_len_segs,
            segs_radial=hose_rad_segs,
            add_fittings=True,
            mat_hose_idx=mi["rubber_hose"],
            mat_fitting_idx=mi["brass"],
        )
        _add_fast_catenary_hose(
            bm_hyd,
            p_sv_hi,
            (p_in_top[0] - 0.055 * ca, p_in_top[1] - 0.055 * sa, p_in_top[2]),
            sag=0.22,
            radius=0.015,
            segs_length=hose_len_segs,
            segs_radial=hose_rad_segs,
            add_fittings=True,
            mat_hose_idx=mi["rubber_hose"],
            mat_fitting_idx=mi["brass"],
        )

    # 4 Armarios NEMA-4X de telemetría de galgas (45, 135, 225, 315 deg)
    for deg in (45.0, 135.0, 225.0, 315.0):
        ang = math.radians(deg)
        ca, sa = math.cos(ang), math.sin(ang)
        tx, ty = -sa, ca
        cab_r = 4.36
        cx_c, cy_c = cab_r * ca, cab_r * sa
        geo.add_structural_beam(
            bm_hyd,
            (cx_c, cy_c, 0.18),
            (cx_c, cy_c, 0.72),
            profile="RHS",
            height=0.14,
            width=0.14,
            web_t=0.012,
            bevel_width=0.0,
            mat_idx=mi["structural_steel"],
        )
        geo.add_beveled_box(
            bm_hyd,
            center=(cx_c, cy_c, 1.240),
            dims=(0.36, 0.54, 0.96),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.008,
            bevel_segments=1,
            mat_idx=mi["steel_304l"],
        )
        geo.add_beveled_box(
            bm_hyd,
            center=((cab_r + 0.19) * ca, (cab_r + 0.19) * sa, 1.440),
            dims=(0.02, 0.34, 0.24),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.0,
            mat_idx=mi["hmi_screen"],
        )
        geo.add_cylinder_between(
            bm_hyd,
            ((cab_r + 0.18) * ca + 0.16 * tx, (cab_r + 0.18) * sa + 0.16 * ty, 1.14),
            ((cab_r + 0.22) * ca + 0.16 * tx, (cab_r + 0.22) * sa + 0.16 * ty, 1.14),
            r0=0.026,
            segs=8,
            bevel_caps=0.0,
            mat_idx=mi["safety_red"],
        )
        bx_l = cx_c + 0.16 * tx
        by_l = cy_c + 0.16 * ty
        geo.add_cylinder_between(bm_hyd, (bx_l, by_l, 1.72), (bx_l, by_l, 1.84), r0=0.014, segs=8, bevel_caps=0.0, mat_idx=mi["galvanized"])
        geo.add_cylinder_between(bm_hyd, (bx_l, by_l, 1.84), (bx_l, by_l, 1.90), r0=0.028, segs=10, bevel_caps=0.0, mat_idx=mi["led_green"])
        geo.add_cylinder_between(bm_hyd, (bx_l, by_l, 1.90), (bx_l, by_l, 1.96), r0=0.028, segs=10, bevel_caps=0.0, mat_idx=mi["led_amber"])
        geo.add_cylinder_between(bm_hyd, (bx_l, by_l, 1.96), (bx_l, by_l, 2.02), r0=0.028, segs=10, bevel_caps=0.0, mat_idx=mi["led_red"])

    geo.add_caged_ladder(
        bm_hyd,
        p_bottom=(0.0, -4.44, 0.0),
        height=1.50,
        facing=(0.0, -1.0, 0.0),
        width=0.44,
        rung_spacing=0.28,
        cage_start_z=3.0,
        mat_rail_idx=mi["caution_yellow"],
        mat_cage_idx=mi["caution_yellow"],
    )

    geo.finish_bmesh_to_object(
        "MCH_29_Hydraulic_Barrels_Manifolds_Hoses",
        bm_hyd,
        mat_list,
        coll,
        parent=root,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 3. PALANCA MAESTRA ARTICULADA DEL COLECTOR (`CTRL_Manifold_Valves`)
    # ==========================================================================
    bm_val = bmesh.new()
    geo.add_beveled_box(
        bm_val,
        center=(4.42, 0.0, 1.10),
        dims=(0.14, 0.14, 0.16),
        bevel_width=0.005,
        bevel_segments=1,
        mat_idx=mi["cast_iron"],
    )
    geo.add_cylinder_between(
        bm_val, (4.42, 0.0, 1.10), (4.54, 0.0, 1.10), r0=0.020, segs=10, bevel_caps=0.0, mat_idx=mi["brass"]
    )
    geo.add_cylinder_between(
        bm_val, (4.54, 0.0, 1.10), (4.54, 0.0, 1.38), r0=0.012, segs=8, bevel_caps=0.0, mat_idx=mi["safety_red"]
    )
    geo.add_cylinder_between(
        bm_val, (4.54, 0.0, 1.28), (4.54, 0.0, 1.39), r0=0.020, segs=8, bevel_caps=0.0, mat_idx=mi["rubber_hose"]
    )
    _shift_bmesh_to_pivot(bm_val, PIVOT_MANIFOLD_VALVE)
    geo.finish_bmesh_to_object(
        "MCH_29_Manifold_Valve_Levers",
        bm_val,
        mat_list,
        coll,
        parent=ctrl_valves,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 4. VÁSTAGOS CROMADOS Y CORONA SUPERIOR DE COMPRESIÓN (`CTRL_AxialPistons_Z`)
    # ==========================================================================
    bm_cap = bmesh.new()

    for ang in station_angles:
        ca, sa = math.cos(ang), math.sin(ang)
        tx, ty = -sa, ca
        cx_a, cy_a = ACTUATOR_PCD_R * ca, ACTUATOR_PCD_R * sa

        geo.add_cylinder_between(
            bm_cap,
            (cx_a, cy_a, 1.750),
            (cx_a, cy_a, 3.050),
            r0=0.095,
            segs=cyl_segs,
            bevel_caps=0.0,
            mat_idx=mi["chrome_rod"],
        )
        geo.add_cylinder_between(
            bm_cap,
            (cx_a, cy_a, 2.390),
            (cx_a, cy_a, 2.480),
            r0=0.112,
            r1=0.102,
            segs=cyl_segs,
            bevel_caps=0.0,
            mat_idx=mi["rubber_hose"],
        )
        _add_fast_flanged_ring(
            bm_cap,
            center=(cx_a, cy_a, 2.780),
            flange_od=0.310,
            flange_id=0.190,
            flange_thick=0.080,
            pcd=0.255,
            bolt_count=6 if is_cinema else 4,
            bolt_radius=0.010,
            segs_ring=cyl_segs,
            with_washer=is_cinema,
            mat_flange_idx=mi["steel_304l"],
            mat_bolt_idx=mi["galvanized"],
        )
        for sgn in (-0.085, 0.085):
            geo.add_beveled_box(
                bm_cap,
                center=(cx_a + sgn * tx, cy_a + sgn * ty, 3.170),
                dims=(0.24, 0.040, 0.24),
                rot_euler=(0.0, 0.0, ang),
                bevel_width=0.004 if is_cinema else 0.0,
                bevel_segments=1,
                mat_idx=mi["cast_iron"],
            )
        geo.add_cylinder_between(
            bm_cap,
            (cx_a - 0.135 * tx, cy_a - 0.135 * ty, 3.140),
            (cx_a + 0.135 * tx, cy_a + 0.135 * ty, 3.140),
            r0=0.040,
            segs=12 if is_cinema else 8,
            bevel_caps=0.0,
            mat_idx=mi["chrome_rod"],
        )

    _add_annular_ring(bm_cap, 3.250, 3.520, 4.200, 4.800, segs=ring_segs, mat_idx=mi["spacex_rig_blue"])
    _add_annular_ring(bm_cap, 4.180, 4.420, 4.220, 4.800, segs=ring_segs, mat_idx=mi["spacex_rig_blue"])
    _add_annular_ring(bm_cap, 4.420, 4.500, 4.260, 4.740, segs=ring_segs, mat_idx=mi["galvanized"])

    for k, ang in enumerate(station_angles):
        ang_next = station_angles[(k + 1) % ACTUATOR_COUNT]
        ang_mid = ang + math.radians(0.5 * ACTUATOR_STEP_DEG)

        p_bot = (4.50 * math.cos(ang), 4.50 * math.sin(ang), 3.50)
        p_top = (4.50 * math.cos(ang), 4.50 * math.sin(ang), 4.20)
        p_mid_top = (4.50 * math.cos(ang_mid), 4.50 * math.sin(ang_mid), 4.20)
        p_next_bot = (4.50 * math.cos(ang_next), 4.50 * math.sin(ang_next), 3.50)

        geo.add_structural_beam(
            bm_cap, p_bot, p_top, profile="H", height=0.22, width=0.22,
            web_t=0.016, flange_t=0.020, bevel_width=0.0, mat_idx=mi["spacex_slate"],
        )
        geo.add_structural_beam(
            bm_cap, p_bot, p_mid_top, profile="RHS", height=0.14, width=0.12,
            web_t=0.014, bevel_width=0.0, mat_idx=mi["spacex_rig_blue"],
        )
        geo.add_structural_beam(
            bm_cap, p_mid_top, p_next_bot, profile="RHS", height=0.14, width=0.12,
            web_t=0.014, bevel_width=0.0, mat_idx=mi["spacex_rig_blue"],
        )
        geo.add_beveled_box(
            bm_cap,
            center=(4.77 * math.cos(ang), 4.77 * math.sin(ang), 3.850),
            dims=(0.06, 0.04, 1.12),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.0,
            mat_idx=mi["spacex_slate"],
        )

    for deg in (45.0, 135.0, 225.0, 315.0):
        ang = math.radians(deg)
        geo.add_beveled_box(
            bm_cap,
            center=(4.50 * math.cos(ang), 4.50 * math.sin(ang), 4.460),
            dims=(0.24, 0.07, 0.08),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.005,
            bevel_segments=1,
            mat_idx=mi["caution_yellow"],
        )

    _shift_bmesh_to_pivot(bm_cap, PIVOT_AXIAL_PISTONS)
    geo.finish_bmesh_to_object(
        "MCH_29_AxialPistons_UpperCap_Assembly",
        bm_cap,
        mat_list,
        coll,
        parent=ctrl_pistons,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 5. CÉLULAS DE CARGA, ANILLO TELEMÉTRICO Y ROSETAS (`CTRL_LoadCell_Collar`)
    # ==========================================================================
    bm_lc = bmesh.new()
    world_pivot_lc = Vector(PIVOT_AXIAL_PISTONS) + Vector(PIVOT_LOADCELL_COLLAR)

    _add_pipe_ring(
        bm_lc, radius=4.48, z_height=2.910, pipe_r=0.026,
        n_arc=40 if is_cinema else 24, segs_rad=8 if is_cinema else 6,
        mat_idx=mi["steel_304l"],
    )

    cab_angles = [math.radians(d) for d in (45.0, 135.0, 225.0, 315.0)]

    for ang in station_angles:
        ca, sa = math.cos(ang), math.sin(ang)
        cx_a, cy_a = ACTUATOR_PCD_R * ca, ACTUATOR_PCD_R * sa

        _add_fast_flanged_ring(
            bm_lc,
            center=(cx_a, cy_a, 2.930),
            flange_od=0.320,
            flange_id=0.200,
            flange_thick=0.180,
            pcd=0.265,
            bolt_count=6 if is_cinema else 4,
            bolt_radius=0.009,
            segs_ring=cyl_segs,
            with_washer=is_cinema,
            mat_flange_idx=mi["steel_304l"],
            mat_bolt_idx=mi["galvanized"],
        )
        geo._add_hollow_ring_solid(
            bm_lc,
            center=Vector((cx_a, cy_a, 2.930)),
            normal=Vector((0.0, 0.0, 1.0)),
            outer_r=0.163,
            inner_r=0.155,
            thickness=0.075,
            segs=cyl_segs,
            mat_idx=mi["copper"],
        )

        rx_c, ry_c = 4.48 * ca, 4.48 * sa
        geo.add_beveled_box(
            bm_lc,
            center=(rx_c, ry_c, 2.910),
            dims=(0.11, 0.14, 0.10),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.004 if is_cinema else 0.0,
            bevel_segments=1,
            mat_idx=mi["jlg_orange"],
        )
        geo.add_cylinder_between(
            bm_lc,
            (rx_c + 0.055 * ca, ry_c + 0.055 * sa, 2.910),
            (rx_c + 0.085 * ca, ry_c + 0.085 * sa, 2.910),
            r0=0.016,
            segs=8,
            bevel_caps=0.0,
            mat_idx=mi["brass"],
        )
        _add_fast_catenary_hose(
            bm_lc,
            (rx_c + 0.085 * ca, ry_c + 0.085 * sa, 2.910),
            (cx_a - 0.158 * ca, cy_a - 0.158 * sa, 2.930),
            sag=0.03,
            radius=0.008,
            segs_length=6 if is_cinema else 4,
            segs_radial=6,
            add_fittings=False,
            mat_hose_idx=mi["rubber_hose"],
            mat_fitting_idx=mi["brass"],
        )

    for cab_ang in cab_angles:
        ca, sa = math.cos(cab_ang), math.sin(cab_ang)
        _add_fast_catenary_hose(
            bm_lc,
            (4.48 * ca, 4.48 * sa, 2.890),
            (4.36 * ca, 4.36 * sa, 1.720),
            sag=0.10,
            radius=0.016,
            segs_length=8 if is_cinema else 5,
            segs_radial=6,
            add_fittings=True,
            mat_hose_idx=mi["rubber_hose"],
            mat_fitting_idx=mi["brass"],
        )

    _shift_bmesh_to_pivot(bm_lc, tuple(world_pivot_lc))
    geo.finish_bmesh_to_object(
        "MCH_29_LoadCell_StrainGauge_Collar",
        bm_lc,
        mat_list,
        coll,
        parent=ctrl_loadcell,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )

    bpy.context.view_layer.update()
    shift_z = geo.ground_asset_to_z0(root)
    bpy.context.view_layer.update()
    pbr.deduplicate_materials()

    bounds = geo.compute_hierarchy_bounds(root)
    deps = bpy.context.evaluated_depsgraph_get()
    total_tris = 0
    for obj in coll.all_objects:
        if obj.type == "MESH" and not obj.hide_viewport:
            ev = obj.evaluated_get(deps)
            me = ev.to_mesh()
            me.calc_loop_triangles()
            total_tris += len(me.loop_triangles)
            ev.to_mesh_clear()

    return {
        "profile": prof,
        "coll": coll,
        "root": root,
        "tris": total_tris,
        "bounds": bounds,
        "shift_z": shift_z,
    }


def _export_glb(glb_path: Path) -> None:
    pbr.clamp_materials_for_webgl()
    for o in bpy.context.view_layer.objects:
        o.select_set(o.type in ("MESH", "EMPTY") and not o.hide_viewport)

    glb_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(glb_path),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_materials="EXPORT",
        export_cameras=False,
        export_lights=False,
    )


def main() -> int:
    args = _parse_args(sys.argv)
    blend_path = Path(config_paths.get_machinery_blend_path(ASSET_ID, FAMILY))
    glb_path = Path(config_paths.get_machinery_glb_path(ASSET_ID))

    bpy.context.preferences.filepaths.save_version = 0

    if args.profile in ("CINEMA", "BOTH"):
        res_b = build_asset(profile="CINEMA")
        blend_path.parent.mkdir(parents=True, exist_ok=True)
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
        bak = blend_path.with_suffix(".blend1")
        if bak.exists():
            bak.unlink()
        print(
            f"[PERFIL B] Guardado {blend_path} | tris={res_b['tris']} | "
            f"size={[round(v, 4) for v in res_b['bounds']['size']]} | shift_z={res_b['shift_z']:.5f}"
        )

    if args.profile in ("WEBGL", "BOTH"):
        res_a = build_asset(profile="WEBGL")
        _export_glb(glb_path)
        print(
            f"[PERFIL A] Exportado {glb_path} | tris_src={res_a['tris']} | "
            f"size={[round(v, 4) for v in res_a['bounds']['size']]}"
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())
