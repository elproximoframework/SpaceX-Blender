#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_06_plate_roll_bender.py
=================================
Generador parametrico 100% original en Python/BMesh para Blender 5.1.2:
  MCH_06_plate_roll_bender — Roladora industrial CNC de 4 rodillos doble pinza
  para conformado de anillos 304L Ø 9.00 m x 1.83 m (W1_bobinas_rolado).

Envolvente exacta: 5.50 m (X) x 3.50 m (Y) x 3.00 m (Z), base en Z = 0.000 m,
origen (0, 0, 0), rig CTRL_Empty (CTRL_TopRoll_Rot, CTRL_SideRoll_L,
CTRL_SideRoll_R, CTRL_DropEnd_Latch, CTRL_RingGuide_Arm).
Soporta --profile CINEMA|WEBGL|BOTH.
"""

from __future__ import annotations

import argparse
import math
import sys
sys.dont_write_bytecode = True
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import bmesh
import bpy
from mathutils import Vector

_THIS_DIR = str(Path(__file__).resolve().parent)
_SCRIPTS_DIR = str(Path(__file__).resolve().parents[1])
for _p in (_SCRIPTS_DIR, _THIS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import config_paths  # noqa: E402
import machinery_geo_utils as geo  # noqa: E402
import machinery_pbr_kit as pbr  # noqa: E402

ASSET_ID = "MCH_06_plate_roll_bender"
FAMILY = "W1"


@dataclass(frozen=True)
class LODParams:
    profile: str
    roll_segs: int
    cyl_segs: int
    gearbox_segs: int
    motor_segs: int
    small_cyl_segs: int
    hose_len_segs: int
    hose_rad_segs: int
    bevel_segs: int
    bolt_ring_count: int
    arc_segs: int
    plate_y_segs: int
    gear_teeth: int
    drag_pitch: float


def _get_lod(profile: str) -> LODParams:
    if profile.upper() == "WEBGL":
        return LODParams(
            profile="WEBGL",
            roll_segs=24,
            cyl_segs=10,
            gearbox_segs=16,
            motor_segs=14,
            small_cyl_segs=6,
            hose_len_segs=8,
            hose_rad_segs=6,
            bevel_segs=1,
            bolt_ring_count=6,
            arc_segs=16,
            plate_y_segs=4,
            gear_teeth=16,
            drag_pitch=0.18,
        )
    return LODParams(
        profile="CINEMA",
        roll_segs=44,
        cyl_segs=18,
        gearbox_segs=32,
        motor_segs=24,
        small_cyl_segs=10,
        hose_len_segs=14,
        hose_rad_segs=8,
        bevel_segs=2,
        bolt_ring_count=12,
        arc_segs=28,
        plate_y_segs=8,
        gear_teeth=24,
        drag_pitch=0.10,
    )


def _offset_bm(bm: bmesh.types.BMesh, offset: Tuple[float, float, float]) -> None:
    ox, oy, oz = offset
    if abs(ox) < 1e-9 and abs(oy) < 1e-9 and abs(oz) < 1e-9:
        return
    for v in bm.verts:
        v.co.x += ox
        v.co.y += oy
        v.co.z += oz


def _add_limit_loc_fixed(
    obj: bpy.types.Object,
    pivot: Tuple[float, float, float],
) -> None:
    px, py, pz = pivot
    con = obj.constraints.new(type="LIMIT_LOCATION")
    con.owner_space = "LOCAL"
    con.use_min_x = con.use_max_x = True
    con.use_min_y = con.use_max_y = True
    con.use_min_z = con.use_max_z = True
    con.min_x = con.max_x = float(px)
    con.min_y = con.max_y = float(py)
    con.min_z = con.max_z = float(pz)


def _add_limit_rot_axis(
    obj: bpy.types.Object,
    axis: str,
    deg_min: float,
    deg_max: float,
) -> None:
    con = obj.constraints.new(type="LIMIT_ROTATION")
    con.owner_space = "LOCAL"
    con.use_limit_x = True
    con.use_limit_y = True
    con.use_limit_z = True
    con.min_x = con.max_x = 0.0
    con.min_y = con.max_y = 0.0
    con.min_z = con.max_z = 0.0
    ax = axis.upper()
    if ax == "X":
        con.min_x = math.radians(deg_min)
        con.max_x = math.radians(deg_max)
    elif ax == "Y":
        con.min_y = math.radians(deg_min)
        con.max_y = math.radians(deg_max)
    else:
        con.min_z = math.radians(deg_min)
        con.max_z = math.radians(deg_max)


def _add_limit_loc_box(
    obj: bpy.types.Object,
    x_range: Tuple[float, float],
    y_range: Tuple[float, float],
    z_range: Tuple[float, float],
) -> None:
    con = obj.constraints.new(type="LIMIT_LOCATION")
    con.owner_space = "LOCAL"
    con.use_min_x = con.use_max_x = True
    con.use_min_y = con.use_max_y = True
    con.use_min_z = con.use_max_z = True
    con.min_x, con.max_x = float(x_range[0]), float(x_range[1])
    con.min_y, con.max_y = float(y_range[0]), float(y_range[1])
    con.min_z, con.max_z = float(z_range[0]), float(z_range[1])


def _add_crowned_roll(
    bm: bmesh.types.BMesh,
    x: float,
    z: float,
    y_span: Tuple[float, float],
    r_center: float,
    r_end: float,
    segs: int,
    mat_idx: int,
    ring_count: int = 7,
) -> List[bmesh.types.BMFace]:
    """Construye un rodillo forjado bombeado (crowned) estanco alineado al eje Y."""
    y0, y1 = y_span
    ymid = 0.5 * (y0 + y1)
    half_len = 0.5 * (y1 - y0)
    rings: List[List[bmesh.types.BMVert]] = []
    for ir in range(ring_count + 1):
        t = ir / ring_count
        y = y0 + (y1 - y0) * t
        yn = abs(y - ymid) / max(1e-6, half_len)
        rad = r_end + (r_center - r_end) * max(0.0, 1.0 - yn * yn)
        ring: List[bmesh.types.BMVert] = []
        for k in range(segs):
            ang = (2.0 * math.pi * k) / segs
            ring.append(bm.verts.new((x + rad * math.cos(ang), y, z + rad * math.sin(ang))))
        rings.append(ring)

    faces: List[bmesh.types.BMFace] = []
    faces.append(bm.faces.new(rings[0]))
    faces.append(bm.faces.new(list(reversed(rings[-1]))))
    for ir in range(ring_count):
        ra, rb = rings[ir], rings[ir + 1]
        for k in range(segs):
            nk = (k + 1) % segs
            faces.append(bm.faces.new((ra[nk], ra[k], rb[k], rb[nk])))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True
    return faces


def _add_watertight_304l_arc_plate(
    bm: bmesh.types.BMesh,
    y_span: Tuple[float, float],
    x_infeed: float,
    pass_z: float,
    arc_radius: float,
    arc_deg: float,
    thickness: float,
    arc_segs: int,
    y_segs: int,
    mat_idx: int,
) -> List[bmesh.types.BMFace]:
    """
    Construye la chapa 304L continua (entrada plana en +X a Z=pass_z -> arco R=4.500 m en -X)
    como un sólido estanco cerrado con espesor uniforme.
    """
    y0, y1 = y_span
    arc_center_z = pass_z + arc_radius
    flat_segs = max(4, arc_segs // 3)
    profile_pts: List[Tuple[float, float, float, float]] = []  # (xb, zb, xt, zt)

    # Tramo curvo (-X): de theta=arc_deg hasta 0 (llegada tangente en X=0, Z=pass_z)
    for i in range(arc_segs):
        th = math.radians(arc_deg * (1.0 - i / arc_segs))
        sx, cz = math.sin(th), math.cos(th)
        xb = -arc_radius * sx
        zb = arc_center_z - arc_radius * cz
        # Espesor hacia abajo/fuera del arco (normal hacia fuera del centro del anillo)
        xt = -(arc_radius + thickness) * sx
        zt = arc_center_z - (arc_radius + thickness) * cz
        profile_pts.append((xb, zb, xt, zt))

    # Tramo plano (+X): desde X=0 hasta x_infeed
    for i in range(flat_segs + 1):
        t = i / flat_segs
        x = x_infeed * t
        profile_pts.append((x, pass_z, x, pass_z - thickness))

    n_u = len(profile_pts) - 1
    top_grid: List[List[bmesh.types.BMVert]] = []
    bot_grid: List[List[bmesh.types.BMVert]] = []
    for xb, zb, xt, zt in profile_pts:
        row_t: List[bmesh.types.BMVert] = []
        row_b: List[bmesh.types.BMVert] = []
        for iy in range(y_segs + 1):
            y = y0 + (y1 - y0) * (iy / y_segs)
            row_t.append(bm.verts.new((xb, y, zb)))
            row_b.append(bm.verts.new((xt, y, zt)))
        top_grid.append(row_t)
        bot_grid.append(row_b)

    faces: List[bmesh.types.BMFace] = []
    for iu in range(n_u):
        for iy in range(y_segs):
            faces.append(
                bm.faces.new(
                    (top_grid[iu][iy], top_grid[iu + 1][iy], top_grid[iu + 1][iy + 1], top_grid[iu][iy + 1])
                )
            )
            faces.append(
                bm.faces.new(
                    (bot_grid[iu][iy + 1], bot_grid[iu + 1][iy + 1], bot_grid[iu + 1][iy], bot_grid[iu][iy])
                )
            )

    # Bordes laterales (-Y, +Y) y extremos (-X, +X)
    for iu in range(n_u):
        faces.append(bm.faces.new((bot_grid[iu][0], bot_grid[iu + 1][0], top_grid[iu + 1][0], top_grid[iu][0])))
        faces.append(bm.faces.new((top_grid[iu][y_segs], top_grid[iu + 1][y_segs], bot_grid[iu + 1][y_segs], bot_grid[iu][y_segs])))
    for iy in range(y_segs):
        faces.append(bm.faces.new((top_grid[0][iy], top_grid[0][iy + 1], bot_grid[0][iy + 1], bot_grid[0][iy])))
        faces.append(bm.faces.new((bot_grid[n_u][iy], bot_grid[n_u][iy + 1], top_grid[n_u][iy + 1], top_grid[n_u][iy])))

    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True
    return faces


def _add_stack_light(
    bm: bmesh.types.BMesh,
    base_pos: Tuple[float, float, float],
    mi: Dict[str, int],
    segs: int,
) -> None:
    """Baliza LED tri-color con separadores oscuros de 4 mm para evitar caras no-manifold."""
    bx, by, bz = base_pos
    geo.add_cylinder_between(
        bm, (bx, by, bz), (bx, by, bz + 0.06),
        r0=0.022, segs=segs, bevel_caps=0.002, mat_idx=mi["cast_iron"],
    )
    z_cur = bz + 0.064
    for col_key in ("led_green", "led_amber", "led_red"):
        geo.add_cylinder_between(
            bm, (bx, by, z_cur), (bx, by, z_cur + 0.044),
            r0=0.032, segs=segs, bevel_caps=0.003, mat_idx=mi[col_key],
        )
        geo.add_cylinder_between(
            bm, (bx, by, z_cur + 0.048), (bx, by, z_cur + 0.056),
            r0=0.030, segs=segs, mat_idx=mi["cast_iron"],
        )
        z_cur += 0.060


def _build_materials(profile: str) -> Tuple[List[bpy.types.Material], Dict[str, int]]:
    mats_dict = pbr.build_machinery_materials(profile=profile)
    machine_blue = pbr.make_industrial_paint_mat(
        "MCH_Mat_Machine_Blue",
        hex_color="#1C4B78",
        wear_amount=0.22,
        grime_ao_strength=0.35,
        metallic=0.20,
        rough_min=0.32,
        rough_max=0.48,
        coat_weight=0.35,
        profile=profile,
    )
    ordered: List[Tuple[str, bpy.types.Material]] = [
        ("machine_blue", machine_blue),                      # 0
        ("spacex_slate", mats_dict["spacex_slate"]),         # 1
        ("caution_yellow", mats_dict["caution_yellow"]),     # 2
        ("chrome_rod", mats_dict["chrome_rod"]),             # 3
        ("structural_steel", mats_dict["structural_steel"]), # 4
        ("cast_iron", mats_dict["cast_iron"]),               # 5
        ("steel_304l", mats_dict["steel_304l"]),             # 6
        ("brass", mats_dict["brass"]),                       # 7
        ("rubber_hose", mats_dict["rubber_hose"]),           # 8
        ("galvanized", mats_dict["galvanized"]),             # 9
        ("foam_dark", mats_dict["foam_dark"]),               # 10
        ("hazard_stripes", mats_dict["hazard_stripes"]),     # 11
        ("safety_sign", mats_dict["safety_sign"]),           # 12
        ("wll_plate", mats_dict["wll_plate"]),               # 13
        ("hmi_screen", mats_dict["hmi_screen"]),             # 14
        ("led_green", mats_dict["led_green"]),               # 15
        ("led_amber", mats_dict["led_amber"]),               # 16
        ("led_red", mats_dict["led_red"]),                   # 17
        ("safety_red", mats_dict["safety_red"]),             # 18
    ]
    mat_list = [m for _, m in ordered]
    idx_map = {k: i for i, (k, _) in enumerate(ordered)}
    return mat_list, idx_map


def build_mch06(profile: str = "CINEMA") -> bpy.types.Object:
    lod = _get_lod(profile)
    geo.setup_metric_scene(clear_scene=True)
    coll, root = geo.create_asset_hierarchy(ASSET_ID, clear_existing=False)
    mat_list, mi = _build_materials(lod.profile)

    # ==========================================================================
    # 1. BANCADA BASE, MESA DE ENTRADA (+X) Y BASTIDOR DE SALIDA (-X)
    # ==========================================================================
    bm_base = bmesh.new()

    # 10 zapatas de anclaje en Z = 0.000..0.045 con 40 pernos M36
    pad_xs = (-2.45, -1.15, 0.0, 1.15, 2.45)
    for px in pad_xs:
        for py in (-1.38, 1.38):
            geo.add_beveled_box(
                bm_base, (px, py, 0.0225), (0.34, 0.34, 0.045),
                bevel_width=0.005, bevel_segments=1, mat_idx=mi["cast_iron"],
            )
            for bx in (-0.11, 0.11):
                for by in (-0.11, 0.11):
                    geo.add_hex_bolt(
                        bm_base, (px + bx, py + by, 0.045), normal=(0, 0, 1),
                        bolt_radius=0.018, head_height=0.018, with_washer=True, mat_idx=mi["galvanized"],
                    )

    # Patines longitudinales continuos en perfil I (X = -2.68..+2.68, Z = 0.045..0.285)
    for py in (-1.34, 1.34):
        geo.add_structural_beam(
            bm_base, (-2.68, py, 0.165), (2.68, py, 0.165),
            profile="I", height=0.24, width=0.20, web_t=0.016, flange_t=0.022,
            bevel_width=0.002, mat_idx=mi["spacex_slate"],
        )
    # Travesaños I transversales
    for px in (-2.55, -1.65, -1.05, 0.0, 1.05, 1.85, 2.55):
        geo.add_structural_beam(
            bm_base, (px, -1.24, 0.165), (px, 1.24, 0.165),
            profile="I", height=0.22, width=0.14, web_t=0.012, flange_t=0.018,
            bevel_width=0.002, mat_idx=mi["spacex_slate"],
        )

    # Bancada cajón principal central (X in [-1.12, +1.12], Y in [-1.52, +1.52], Z in [0.06, 0.48])
    geo.add_beveled_box(
        bm_base, (0.0, 0.0, 0.27), (2.24, 2.98, 0.42),
        bevel_width=0.012, bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_slate"],
    )
    # Nervaduras laterales de la bancada
    for rx in (-0.95, -0.45, 0.0, 0.45, 0.95):
        for ry in (-1.53, 1.53):
            geo.add_beveled_box(
                bm_base, (rx, ry, 0.27), (0.06, 0.08, 0.36),
                bevel_width=0.004, bevel_segments=1, mat_idx=mi["structural_steel"],
            )

    # Parachoques frontales de seguridad con franjas (definen X = -2.750 y +2.750)
    for sx_sign, x_bump in ((-1.0, -2.71), (1.0, 2.71)):
        geo.add_beveled_box(
            bm_base, (x_bump, 0.0, 0.18), (0.08, 2.76, 0.18),
            bevel_width=0.006, bevel_segments=1, mat_idx=mi["hazard_stripes"],
        )
        # Soportes de parachoques al patín
        for py in (-1.34, 1.34):
            geo.add_beveled_box(
                bm_base, (x_bump - sx_sign * 0.06, py, 0.18), (0.14, 0.16, 0.16),
                bevel_width=0.004, bevel_segments=1, mat_idx=mi["cast_iron"],
            )

    # Mesa motorizada de escuadrado e entrada (+X: X = +1.12..+2.68)
    for py in (-1.02, 1.02):
        geo.add_structural_beam(
            bm_base, (1.08, py, 1.06), (2.66, py, 1.06),
            profile="C", height=0.18, width=0.10, web_t=0.012, flange_t=0.016,
            bevel_width=0.002, mat_idx=mi["machine_blue"],
        )
        # Patas RHS verticales desde zapata en suelo (Z=0.000..0.040) hasta la mesa (Z=0.98)
        for lx in (1.35, 2.00, 2.58):
            geo.add_structural_beam(
                bm_base, (lx, py, 0.036), (lx, py, 0.98),
                profile="RHS", height=0.11, width=0.11, web_t=0.010,
                bevel_width=0.002, mat_idx=mi["spacex_slate"],
            )
            geo.add_beveled_box(
                bm_base, (lx, py, 0.020), (0.20, 0.20, 0.04),
                bevel_width=0.003, bevel_segments=1, mat_idx=mi["cast_iron"],
            )
    # 6 rodillos transportadores de entrada (top tangent Z = 1.200 -> 10mm bajo pass_line Z=1.21)
    for ir in range(6):
        rx = 1.18 + ir * 0.28
        geo.add_cylinder_between(
            bm_base, (rx, -0.96, 1.14), (rx, 0.96, 1.14),
            r0=0.055, segs=lod.cyl_segs, bevel_caps=0.004, mat_idx=mi["galvanized"],
        )
        geo.add_cylinder_between(
            bm_base, (rx, -1.03, 1.14), (rx, 1.03, 1.14),
            r0=0.025, segs=lod.small_cyl_segs, mat_idx=mi["chrome_rod"],
        )
        for ry in (-1.02, 1.02):
            geo.add_beveled_box(
                bm_base, (rx, ry, 1.16), (0.09, 0.06, 0.09),
                bevel_width=0.003, bevel_segments=1, mat_idx=mi["cast_iron"],
            )
    # Guías laterales de escuadrado (Y = ±0.935) + actuadores neumáticos laterales + soportes a canal C
    for sy in (-0.94, 0.94):
        sgn_y = 1.0 if sy > 0 else -1.0
        geo.add_beveled_box(
            bm_base, (1.88, sy, 1.24), (1.50, 0.04, 0.14),
            bevel_width=0.004, bevel_segments=1, mat_idx=mi["caution_yellow"],
        )
        for gx in (1.45, 2.30):
            geo.add_beveled_box(
                bm_base, (gx, sgn_y * 1.02, 1.195), (0.08, 0.08, 0.11),
                bevel_width=0.003, bevel_segments=1, mat_idx=mi["cast_iron"],
            )
            geo.add_cylinder_between(
                bm_base, (gx, sy, 1.24), (gx, sy + sgn_y * 0.14, 1.24),
                r0=0.032, segs=lod.small_cyl_segs, mat_idx=mi["chrome_rod"],
            )

    # Cuna baja de salida (-X)
    for py in (-0.98, 0.98):
        geo.add_structural_beam(
            bm_base, (-2.64, py, 0.42), (-1.10, py, 0.42),
            profile="C", height=0.16, width=0.09, web_t=0.010, flange_t=0.014,
            bevel_width=0.002, mat_idx=mi["spacex_slate"],
        )
        for lx in (-2.52, -1.65):
            geo.add_structural_beam(
                bm_base, (lx, py, 0.24), (lx, py, 0.42),
                profile="RHS", height=0.10, width=0.10, web_t=0.008, mat_idx=mi["cast_iron"],
            )

    geo.finish_bmesh_to_object(
        "MCH_06_BaseBed_InfeedOutfeed_Table", bm_base, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 2. CASTILLETES LATERALES, REDUCTORES, HPU, CONSOLA CNC Y SEGURIDAD
    # ==========================================================================
    bm_hou = bmesh.new()

    # Twin heavy welded housings at Y = ±1.24 (Y in [-1.42..-1.08] and [+1.08..+1.42])
    for sy in (-1.24, 1.24):
        # Cuerpo principal castillete
        geo.add_beveled_box(
            bm_hou, (0.0, sy, 1.32), (1.96, 0.30, 1.72),
            bevel_width=0.016, bevel_segments=lod.bevel_segs, mat_idx=mi["machine_blue"],
        )
        # Puente superior con aristas reforzadas
        geo.add_beveled_box(
            bm_hou, (0.0, sy, 2.08), (1.68, 0.34, 0.24),
            bevel_width=0.012, bevel_segments=1, mat_idx=mi["machine_blue"],
        )
        # Cartelas verticales y guías inclinadas a 22 deg
        for gx in (-0.82, 0.0, 0.82):
            geo.add_beveled_box(
                bm_hou, (gx, sy + (0.16 if sy > 0 else -0.16), 1.25), (0.14, 0.06, 1.52),
                bevel_width=0.005, bevel_segments=1, mat_idx=mi["spacex_slate"],
            )
        for sgn_x in (-1.0, 1.0):
            geo.add_beveled_box(
                bm_hou, (sgn_x * 0.68, sy, 0.95), (0.34, 0.34, 0.14),
                rot_euler=(0.0, math.radians(-sgn_x * 22.0), 0.0),
                bevel_width=0.006, bevel_segments=1, mat_idx=mi["structural_steel"],
            )
        # Tapas de registro atornilladas en cara exterior
        face_y = sy + (0.155 if sy > 0 else -0.155)
        norm_y = (0.0, 1.0 if sy > 0 else -1.0, 0.0)
        geo.add_beveled_box(
            bm_hou, (0.0, face_y, 1.38), (0.64, 0.02, 0.68),
            bevel_width=0.003, bevel_segments=1, mat_idx=mi["cast_iron"],
        )
        for bx in (-0.26, 0.26):
            for bz in (1.10, 1.66):
                geo.add_hex_bolt(
                    bm_hou, (bx, face_y + (0.012 if sy > 0 else -0.012), bz),
                    normal=norm_y, bolt_radius=0.012, head_height=0.012, mat_idx=mi["galvanized"],
                )
        # Orejetas de izado superiores
        for lx in (-0.64, 0.64):
            geo.add_beveled_box(
                bm_hou, (lx, sy, 2.26), (0.16, 0.06, 0.14),
                bevel_width=0.005, bevel_segments=1, mat_idx=mi["caution_yellow"],
            )
            geo.add_cylinder_between(
                bm_hou, (lx, sy - 0.04, 2.28), (lx, sy + 0.04, 2.28),
                r0=0.025, segs=lod.small_cyl_segs, mat_idx=mi["cast_iron"],
            )

    # Vigas puente superiores entre castilletes (-X y +X)
    for tx in (-0.86, 0.86):
        geo.add_structural_beam(
            bm_hou, (tx, -1.16, 2.08), (tx, 1.16, 2.08),
            profile="H", height=0.22, width=0.18, web_t=0.014, flange_t=0.020,
            bevel_width=0.002, mat_idx=mi["machine_blue"],
        )

    # -Y Reductores planetarios dobles + motores hidráulicos radiales + carcasa encoder (Y <= -1.750)
    for rx, rz, r_gear in ((0.0, 1.49, 0.26), (0.0, 0.935, 0.24)):
        geo.add_cylinder_between(
            bm_hou, (rx, -1.36, rz), (rx, -1.58, rz),
            r0=r_gear, segs=lod.gearbox_segs, bevel_caps=0.008, mat_idx=mi["cast_iron"],
        )
        geo.add_flanged_bolt_ring(
            bm_hou, (rx, -1.48, rz), normal=(0, -1, 0),
            flange_od=r_gear * 2.2, flange_id=r_gear * 1.4, flange_thick=0.035,
            pcd=r_gear * 1.85, bolt_count=lod.bolt_ring_count, bolt_radius=0.011,
            add_nuts=False, segs_ring=lod.gearbox_segs,
            mat_flange_idx=mi["structural_steel"], mat_bolt_idx=mi["galvanized"],
        )
        # Motor hidráulico radial (extremo en Y = -1.745, dentro de -1.750; alta teselacion macro)
        geo.add_cylinder_between(
            bm_hou, (rx, -1.58, rz), (rx, -1.735, rz),
            r0=0.135, segs=lod.motor_segs, bevel_caps=0.006, mat_idx=mi["machine_blue"],
        )
        geo.add_gear_or_sprocket(
            bm_hou, (rx, -1.43, rz), axis=(0, 1, 0),
            pitch_radius=r_gear * 0.95, teeth=lod.gear_teeth, thickness=0.05,
            bore_radius=0.08, hub_radius=0.12, mat_idx=mi["structural_steel"],
        )
    # Cobertor de transmisión y encoder en -Y (sin solape con reductores planetarios)
    geo.add_beveled_box(
        bm_hou, (0.38, -1.48, 1.22), (0.14, 0.22, 0.54),
        bevel_width=0.008, bevel_segments=1, mat_idx=mi["caution_yellow"],
    )
    geo.add_cylinder_between(
        bm_hou, (0.38, -1.59, 1.42), (0.38, -1.65, 1.42),
        r0=0.045, segs=lod.motor_segs, bevel_caps=0.004, mat_idx=mi["cast_iron"],
    )

    # HPU Skid en -Y / -X (X in [-2.55, -1.35], Y in [-1.72, -1.12]) + patas/estabilizadores RHS al patín I
    for lx in (-2.42, -1.48):
        geo.add_structural_beam(
            bm_hou, (lx, -1.68, 0.32), (lx, -1.24, 0.32),
            profile="RHS", height=0.08, width=0.10, web_t=0.008, mat_idx=mi["spacex_slate"],
        )
        geo.add_structural_beam(
            bm_hou, (lx, -1.34, 0.20), (lx, -1.60, 0.44),
            profile="RHS", height=0.06, width=0.06, web_t=0.006, mat_idx=mi["cast_iron"],
        )
        for ly in (-1.62, -1.26):
            geo.add_structural_beam(
                bm_hou, (lx, ly, 0.34), (lx, ly, 0.52),
                profile="RHS", height=0.09, width=0.09, web_t=0.008, mat_idx=mi["cast_iron"],
            )
    geo.add_beveled_box(
        bm_hou, (-1.95, -1.42, 0.56), (1.16, 0.58, 0.10),
        bevel_width=0.006, bevel_segments=1, mat_idx=mi["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_hou, (-2.05, -1.42, 0.94), (0.82, 0.52, 0.66),
        bevel_width=0.010, bevel_segments=lod.bevel_segs, mat_idx=mi["machine_blue"],
    )
    # Tapa atornillada superior HPU + mirilla de nivel de aceite
    geo.add_beveled_box(
        bm_hou, (-2.05, -1.42, 1.28), (0.76, 0.46, 0.03),
        bevel_width=0.004, bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    geo.add_beveled_box(
        bm_hou, (-2.05, -1.685, 0.94), (0.04, 0.02, 0.34),
        bevel_width=0.002, bevel_segments=1, mat_idx=mi["galvanized"],
    )
    # Motobomba eléctrica sobre HPU
    geo.add_cylinder_between(
        bm_hou, (-2.38, -1.42, 1.42), (-1.92, -1.42, 1.42),
        r0=0.13, segs=lod.cyl_segs, bevel_caps=0.006, mat_idx=mi["structural_steel"],
    )
    # 2 acumuladores hidroneumáticos rojos + bloque distribuidor con manómetros
    for ax in (-1.56, -1.42):
        geo.add_cylinder_between(
            bm_hou, (ax, -1.48, 0.61), (ax, -1.48, 1.44),
            r0=0.068, segs=lod.cyl_segs, bevel_caps=0.015, mat_idx=mi["safety_red"],
        )
    geo.add_beveled_box(
        bm_hou, (-1.52, -1.28, 1.05), (0.28, 0.22, 0.22),
        bevel_width=0.005, bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    for gx in (-1.58, -1.46):
        geo.add_cylinder_between(
            bm_hou, (gx, -1.39, 1.18), (gx, -1.44, 1.24),
            r0=0.038, segs=lod.small_cyl_segs, bevel_caps=0.003, mat_idx=mi["brass"],
        )
    # Mangueras hidráulicas en catenaria de HPU hacia castillete -Y
    for hz, hy in ((1.02, -1.28), (1.08, -1.24), (1.14, -1.20)):
        geo.add_catenary_hose(
            bm_hou, (-1.38, hy, hz), (-0.75, -1.32, hz + 0.16),
            sag=0.14, radius=0.018, segs_length=lod.hose_len_segs, segs_radial=lod.hose_rad_segs,
            mat_hose_idx=mi["rubber_hose"], mat_fitting_idx=mi["brass"],
        )

    # Armario eléctrico NEMA (X=+0.95, Y=-1.46, Z=0.48..1.88)
    geo.add_beveled_box(
        bm_hou, (0.95, -1.46, 1.18), (0.64, 0.44, 1.40),
        bevel_width=0.008, bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_hou, (0.95, -1.685, 1.18), (0.58, 0.02, 1.28),
        bevel_width=0.003, bevel_segments=1, mat_idx=mi["machine_blue"],
    )
    # Rejillas de ventilación + prensaestopas inferiores de latón
    for vz in (0.68, 0.76, 0.84):
        geo.add_beveled_box(
            bm_hou, (0.95, -1.698, vz), (0.36, 0.015, 0.03),
            bevel_width=0.002, bevel_segments=1, mat_idx=mi["cast_iron"],
        )
    for gx in (0.76, 0.88, 1.00, 1.12):
        geo.add_cylinder_between(
            bm_hou, (gx, -1.52, 0.48), (gx, -1.52, 0.41),
            r0=0.018, segs=6, mat_idx=mi["brass"],
        )

    # Pedestal operador CNC / HMI (X=+1.82, Y=-1.46) con puntal vertical + placa base anclada en Z=0 y brazo al patín I
    geo.add_beveled_box(
        bm_hou, (1.82, -1.46, 0.0225), (0.36, 0.36, 0.045),
        bevel_width=0.004, bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    for bx in (-0.12, 0.12):
        for by in (-0.12, 0.12):
            geo.add_hex_bolt(
                bm_hou, (1.82 + bx, -1.46 + by, 0.045), normal=(0, 0, 1),
                bolt_radius=0.014, head_height=0.014, with_washer=True, mat_idx=mi["galvanized"],
            )
    geo.add_structural_beam(
        bm_hou, (1.82, -1.46, 0.04), (1.82, -1.46, 0.49),
        profile="RHS", height=0.12, width=0.12, web_t=0.010, mat_idx=mi["spacex_slate"],
    )
    geo.add_structural_beam(
        bm_hou, (1.82, -1.46, 0.20), (1.82, -1.30, 0.20),
        profile="RHS", height=0.09, width=0.09, web_t=0.008, mat_idx=mi["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_hou, (1.82, -1.46, 0.52), (0.48, 0.48, 0.08),
        bevel_width=0.005, bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    geo.add_cylinder_between(
        bm_hou, (1.82, -1.46, 0.56), (1.82, -1.46, 1.18),
        r0=0.065, segs=lod.cyl_segs, mat_idx=mi["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_hou, (1.82, -1.46, 1.28), (0.56, 0.42, 0.24),
        rot_euler=(math.radians(22.0), 0.0, 0.0),
        bevel_width=0.008, bevel_segments=1, mat_idx=mi["machine_blue"],
    )
    geo.add_beveled_box(
        bm_hou, (1.82, -1.50, 1.38), (0.42, 0.26, 0.025),
        rot_euler=(math.radians(22.0), 0.0, 0.0),
        bevel_width=0.003, bevel_segments=1, mat_idx=mi["hmi_screen"],
    )
    # Joysticks + seta E-Stop roja en pedestal
    for jx in (1.64, 2.00):
        geo.add_cylinder_between(
            bm_hou, (jx, -1.58, 1.30), (jx, -1.62, 1.40),
            r0=0.012, segs=8, mat_idx=mi["cast_iron"],
        )
        geo.add_cylinder_between(
            bm_hou, (jx, -1.62, 1.40), (jx, -1.63, 1.44),
            r0=0.022, segs=10, mat_idx=mi["caution_yellow"],
        )
    geo.add_cylinder_between(
        bm_hou, (1.82, -1.63, 1.29), (1.82, -1.66, 1.34),
        r0=0.028, segs=12, bevel_caps=0.004, mat_idx=mi["safety_red"],
    )
    _add_stack_light(bm_hou, (2.05, -1.32, 1.36), mi, lod.small_cyl_segs)

    # 2 Cadenas portacables + postes de cortina fotoeléctrica + placas WLL / advertencia
    geo.add_drag_chain(
        bm_hou,
        [(0.88, -1.32, 0.52), (0.88, -1.32, 1.15), (0.45, -1.32, 1.25)],
        width=0.11, height=0.055, link_pitch=lod.drag_pitch,
        up_hint=(0.0, -1.0, 0.0), mat_body_idx=mi["cast_iron"], mat_pin_idx=mi["galvanized"],
    )
    geo.add_drag_chain(
        bm_hou,
        [(0.95, -1.18, 0.50), (1.42, -1.18, 0.50), (1.65, -1.38, 0.50)],
        width=0.09, height=0.045, link_pitch=lod.drag_pitch,
        up_hint=(0.0, 0.0, 1.0), mat_body_idx=mi["cast_iron"], mat_pin_idx=mi["galvanized"],
    )
    # Postes de cortina óptica en entrada (+X) con ménsulas RHS atornilladas a viga I X=2.55 y parachoques X=2.71
    for ly in (-1.12, 1.12):
        geo.add_structural_beam(
            bm_hou, (2.48, ly, 0.19), (2.70, ly, 0.19),
            profile="RHS", height=0.06, width=0.12, web_t=0.007, mat_idx=mi["spacex_slate"],
        )
        geo.add_beveled_box(
            bm_hou, (2.61, ly, 0.14), (0.10, 0.06, 0.16),
            bevel_width=0.003, bevel_segments=1, mat_idx=mi["cast_iron"],
        )
        geo.add_beveled_box(
            bm_hou, (2.66, ly, 1.02), (0.07, 0.07, 1.56),
            bevel_width=0.004, bevel_segments=1, mat_idx=mi["caution_yellow"],
        )
        geo.add_beveled_box(
            bm_hou, (2.66, ly, 0.24), (0.14, 0.14, 0.04),
            bevel_width=0.003, bevel_segments=1, mat_idx=mi["cast_iron"],
        )
    # Placas WLL y advertencia en castillete frontal -Y
    geo.add_beveled_box(
        bm_hou, (-0.55, -1.40, 1.88), (0.36, 0.015, 0.22),
        bevel_width=0.002, bevel_segments=1, mat_idx=mi["safety_sign"],
    )
    geo.add_beveled_box(
        bm_hou, (0.55, -1.40, 1.88), (0.32, 0.015, 0.20),
        bevel_width=0.002, bevel_segments=1, mat_idx=mi["wll_plate"],
    )

    geo.finish_bmesh_to_object(
        "MCH_06_Housings_Gearboxes_HPU_Safety", bm_hou, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 3. RODILLO INFERIOR DE PINZA, CAMISAS FIJAS Y CHAPA ACTIVA 304L (R=4.50 m)
    # ==========================================================================
    bm_low = bmesh.new()

    # Rodillo inferior de pinza (Ø 0.53 m, eje X=0.000, Z=0.935 -> tope Z=1.200 bajo chapa 1.201)
    _add_crowned_roll(
        bm_low, x=0.0, z=0.935, y_span=(-1.08, 1.08),
        r_center=0.265, r_end=0.263, segs=lod.roll_segs, mat_idx=mi["chrome_rod"],
    )
    geo.add_cylinder_between(
        bm_low, (0.0, -1.42, 0.935), (0.0, 1.42, 0.935),
        r0=0.14, segs=lod.cyl_segs, mat_idx=mi["structural_steel"],
    )
    for cy in (-1.24, 1.24):
        geo.add_beveled_box(
            bm_low, (0.0, cy, 0.935), (0.38, 0.28, 0.36),
            bevel_width=0.008, bevel_segments=1, mat_idx=mi["cast_iron"],
        )
        # Cilindro vertical inferior de pinza
        geo.add_hydraulic_cylinder(
            bm_low, (0.0, cy, 0.36), (0.0, cy, 0.79),
            bore_radius=0.11, rod_radius=0.065, barrel_ratio=0.58,
            add_ports=True, add_clevis=False, segs=lod.cyl_segs,
            mat_barrel_idx=mi["machine_blue"], mat_rod_idx=mi["chrome_rod"],
            mat_collar_idx=mi["cast_iron"], mat_brass_idx=mi["brass"],
        )

    # 4 camisas hidráulicas inclinadas fijas (22 deg) para rodillos laterales
    ang22 = math.radians(22.0)
    for sx in (-1.0, 1.0):
        rx = sx * 0.580
        rz = 1.005 if sx < 0 else 0.960
        dx_dir = sx * math.sin(ang22)
        dz_dir = -math.cos(ang22)
        for cy in (-1.24, 1.24):
            p_tip = (rx + dx_dir * 0.14, cy, rz + dz_dir * 0.14)
            p_base = (rx + dx_dir * 0.62, cy, rz + dz_dir * 0.62)
            geo.add_cylinder_between(
                bm_low, p_base, p_tip,
                r0=0.105, segs=lod.cyl_segs, bevel_caps=0.006, mat_idx=mi["machine_blue"],
            )
            geo.add_cylinder_between(
                bm_low, p_tip, (p_tip[0] - dx_dir * 0.04, cy, p_tip[2] - dz_dir * 0.04),
                r0=0.118, segs=lod.cyl_segs, mat_idx=mi["cast_iron"],
            )

    # Camisa fija del cilindro abatible Drop-End (+Y)
    geo.add_cylinder_between(
        bm_low, (0.0, 1.56, 0.38), (0.0, 1.68, 0.82),
        r0=0.075, segs=lod.cyl_segs, bevel_caps=0.005, mat_idx=mi["machine_blue"],
    )

    # Chapa activa AISI 304L (1.830 m de ancho, pass_z=1.209 -> 1 mm libre de rodillo superior/inferior, R=4.500 m)
    _add_watertight_304l_arc_plate(
        bm_low,
        y_span=(-0.915, 0.915),
        x_infeed=2.62,
        pass_z=1.209,
        arc_radius=4.500,
        arc_deg=36.0,
        thickness=0.008,
        arc_segs=lod.arc_segs,
        y_segs=lod.plate_y_segs,
        mat_idx=mi["steel_304l"],
    )

    geo.finish_bmesh_to_object(
        "MCH_06_LowerPinch_Cylinders_Sheet304L", bm_low, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 4. CTRL_TopRoll_Rot (Rodillo superior Ø 0.56 m + brida spline)
    # ==========================================================================
    top_pivot = (0.0, 0.0, 1.490)
    ctrl_top = geo.create_ctrl_empty(
        "CTRL_TopRoll_Rot", location=top_pivot, coll=coll, parent=root,
        display_type="ARROWS", size=0.40,
    )
    _add_limit_loc_fixed(ctrl_top, top_pivot)
    _add_limit_rot_axis(ctrl_top, "Y", -360.0, 360.0)

    bm_top = bmesh.new()
    _add_crowned_roll(
        bm_top, x=0.0, z=1.490, y_span=(-1.08, 1.08),
        r_center=0.280, r_end=0.278, segs=lod.roll_segs, mat_idx=mi["chrome_rod"],
    )
    geo.add_cylinder_between(
        bm_top, (0.0, -1.42, 1.490), (0.0, 1.42, 1.490),
        r0=0.150, segs=lod.cyl_segs, bevel_caps=0.006, mat_idx=mi["structural_steel"],
    )
    for fy in (-1.09, 1.09):
        geo.add_flanged_bolt_ring(
            bm_top, (0.0, fy, 1.490), normal=(0, -1 if fy < 0 else 1, 0),
            flange_od=0.48, flange_id=0.30, flange_thick=0.025,
            pcd=0.40, bolt_count=lod.bolt_ring_count, bolt_radius=0.010,
            add_nuts=False, segs_ring=lod.cyl_segs,
            mat_flange_idx=mi["structural_steel"], mat_bolt_idx=mi["galvanized"],
        )
    _offset_bm(bm_top, (-top_pivot[0], -top_pivot[1], -top_pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_06_TopRoll_Mesh", bm_top, mat_list, coll, parent=ctrl_top,
        uv_mode="CYL", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 5 & 6. CTRL_SideRoll_L y CTRL_SideRoll_R (Rodillos laterales Ø 0.46 m)
    # ==========================================================================
    side_specs = (
        ("CTRL_SideRoll_L", "MCH_06_SideRoll_L_Mesh", (-0.580, 0.0, 1.005), (-0.72, -0.44), (0.945, 1.145)),
        ("CTRL_SideRoll_R", "MCH_06_SideRoll_R_Mesh", (0.580, 0.0, 0.960), (0.44, 0.72), (0.900, 1.120)),
    )
    for ctrl_name, mesh_name, piv, xr, zr in side_specs:
        px, py, pz = piv
        ctrl_s = geo.create_ctrl_empty(
            ctrl_name, location=piv, coll=coll, parent=root,
            display_type="ARROWS", size=0.35,
        )
        _add_limit_loc_box(ctrl_s, xr, (0.0, 0.0), zr)

        bm_s = bmesh.new()
        _add_crowned_roll(
            bm_s, x=px, z=pz, y_span=(-1.08, 1.08),
            r_center=0.230, r_end=0.228, segs=lod.roll_segs, mat_idx=mi["chrome_rod"],
        )
        geo.add_cylinder_between(
            bm_s, (px, -1.36, pz), (px, 1.36, pz),
            r0=0.120, segs=lod.cyl_segs, mat_idx=mi["structural_steel"],
        )
        sx = -1.0 if px < 0 else 1.0
        dx_dir = sx * math.sin(ang22)
        dz_dir = -math.cos(ang22)
        for cy in (-1.24, 1.24):
            # Chumacera corredera en fundición + patines de bronce + vástago cromado Ø 0.16 m
            geo.add_beveled_box(
                bm_s, (px, cy, pz), (0.34, 0.24, 0.32),
                rot_euler=(0.0, math.radians(-sx * 22.0), 0.0),
                bevel_width=0.008, bevel_segments=1, mat_idx=mi["cast_iron"],
            )
            for sgn_shoe in (-1.0, 1.0):
                geo.add_beveled_box(
                    bm_s, (px + sgn_shoe * 0.175, cy, pz), (0.025, 0.22, 0.26),
                    rot_euler=(0.0, math.radians(-sx * 22.0), 0.0),
                    bevel_width=0.003, bevel_segments=1, mat_idx=mi["brass"],
                )
            geo.add_cylinder_between(
                bm_s, (px, cy, pz), (px + dx_dir * 0.34, cy, pz + dz_dir * 0.34),
                r0=0.080, segs=lod.cyl_segs, mat_idx=mi["chrome_rod"],
            )
        _offset_bm(bm_s, (-px, -py, -pz))
        geo.finish_bmesh_to_object(
            mesh_name, bm_s, mat_list, coll, parent=ctrl_s,
            uv_mode="CYL", uv_scale=0.5, sharp_angle_deg=35.0,
        )

    # ==========================================================================
    # 7. CTRL_DropEnd_Latch (Yugo abatible +Y dentro de Y <= +1.750)
    # ==========================================================================
    de_pivot = (0.0, 1.460, 0.720)
    ctrl_de = geo.create_ctrl_empty(
        "CTRL_DropEnd_Latch", location=de_pivot, coll=coll, parent=root,
        display_type="ARROWS", size=0.35,
    )
    _add_limit_loc_fixed(ctrl_de, de_pivot)
    _add_limit_rot_axis(ctrl_de, "X", -75.0, 0.0)

    bm_de = bmesh.new()
    # Brazos laterales del yugo abatible (Y in [1.14, 1.745])
    geo.add_beveled_box(
        bm_de, (0.0, 1.46, 1.24), (0.56, 0.36, 1.08),
        bevel_width=0.012, bevel_segments=lod.bevel_segs, mat_idx=mi["caution_yellow"],
    )
    # Cabeza rodamiento esférico superior en eje del rodillo superior (Z=1.49)
    geo.add_beveled_box(
        bm_de, (0.0, 1.38, 1.49), (0.64, 0.44, 0.44),
        bevel_width=0.010, bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    geo.add_flanged_bolt_ring(
        bm_de, (0.0, 1.61, 1.49), normal=(0, 1, 0),
        flange_od=0.40, flange_id=0.16, flange_thick=0.03,
        pcd=0.32, bolt_count=lod.bolt_ring_count, bolt_radius=0.011,
        add_nuts=False, segs_ring=lod.cyl_segs,
        mat_flange_idx=mi["structural_steel"], mat_bolt_idx=mi["galvanized"],
    )
    # Tope de seguridad en +Y=1.748 (dentro de +1.750) + cuña de bloqueo + pasador bisagra
    geo.add_beveled_box(
        bm_de, (0.0, 1.69, 1.05), (0.48, 0.11, 0.16),
        bevel_width=0.005, bevel_segments=1, mat_idx=mi["hazard_stripes"],
    )
    geo.add_cylinder_between(
        bm_de, (-0.34, 1.46, 0.72), (0.34, 1.46, 0.72),
        r0=0.048, segs=lod.cyl_segs, bevel_caps=0.005, mat_idx=mi["chrome_rod"],
    )
    geo.add_cylinder_between(
        bm_de, (0.0, 1.68, 0.78), (0.0, 1.62, 1.10),
        r0=0.042, segs=lod.small_cyl_segs, mat_idx=mi["chrome_rod"],
    )
    _offset_bm(bm_de, (-de_pivot[0], -de_pivot[1], -de_pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_06_DropEnd_Latch_Mesh", bm_de, mat_list, coll, parent=ctrl_de,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 8. PÓRTICO GUÍA ESTÁTICO + CTRL_RingGuide_Arm (Z_max = 3.000 m exacto)
    # ==========================================================================
    bm_mast = bmesh.new()
    # Dos columnas H-beam en X=-1.65, Y=±1.20 desde Z=0.28 hasta Z=2.84
    for my in (-1.20, 1.20):
        geo.add_structural_beam(
            bm_mast, (-1.65, my, 0.28), (-1.65, my, 2.84),
            profile="H", height=0.22, width=0.20, web_t=0.014, flange_t=0.020,
            bevel_width=0.002, mat_idx=mi["spacex_slate"],
        )
        geo.add_beveled_box(
            bm_mast, (-1.65, my, 0.30), (0.34, 0.34, 0.05),
            bevel_width=0.004, bevel_segments=1, mat_idx=mi["cast_iron"],
        )
        # Tornapuntas inclinada hacia bancada central
        geo.add_structural_beam(
            bm_mast, (-1.10, my, 0.48), (-1.62, my, 1.45),
            profile="RHS", height=0.12, width=0.12, web_t=0.010, mat_idx=mi["spacex_slate"],
        )
        # Camisa fija del cilindro de elevación del brazo guía
        geo.add_cylinder_between(
            bm_mast, (-1.65, my * 0.72, 1.85), (-1.92, my * 0.62, 2.38),
            r0=0.068, segs=lod.cyl_segs, bevel_caps=0.005, mat_idx=mi["machine_blue"],
        )
    # Travesaño superior del pórtico (Z = 2.74..2.94) + collar y baliza coronando en Z = 3.000
    geo.add_structural_beam(
        bm_mast, (-1.65, -1.26, 2.84), (-1.65, 1.26, 2.84),
        profile="H", height=0.20, width=0.20, web_t=0.014, flange_t=0.020,
        bevel_width=0.002, mat_idx=mi["machine_blue"],
    )
    geo.add_beveled_box(
        bm_mast, (-1.65, 0.0, 2.945), (0.28, 0.28, 0.030),
        bevel_width=0.004, bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    geo.add_beveled_box(
        bm_mast, (-1.65, 0.0, 2.978), (0.24, 0.24, 0.044),
        bevel_width=0.004, bevel_segments=1, mat_idx=mi["caution_yellow"],
    )
    geo.finish_bmesh_to_object(
        "MCH_06_RingGuide_Mast_Static", bm_mast, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    arm_pivot = (-1.650, 0.0, 2.750)
    ctrl_arm = geo.create_ctrl_empty(
        "CTRL_RingGuide_Arm", location=arm_pivot, coll=coll, parent=root,
        display_type="ARROWS", size=0.40,
    )
    _add_limit_loc_fixed(ctrl_arm, arm_pivot)
    _add_limit_rot_axis(ctrl_arm, "Y", -25.0, 35.0)

    bm_arm = bmesh.new()
    # Doble brazo en viga cajón RHS desde (-1.65, ±0.65, 2.75) hasta (-2.48, ±0.65, 2.18)
    for ay in (-0.65, 0.65):
        geo.add_structural_beam(
            bm_arm, (-1.65, ay, 2.75), (-2.48, ay, 2.18),
            profile="RHS", height=0.16, width=0.12, web_t=0.012,
            bevel_width=0.003, mat_idx=mi["caution_yellow"],
        )
        # Articulación en mástil y vástago de elevación
        geo.add_cylinder_between(
            bm_arm, (-1.65, ay - 0.14, 2.75), (-1.65, ay + 0.14, 2.75),
            r0=0.055, segs=lod.cyl_segs, bevel_caps=0.004, mat_idx=mi["cast_iron"],
        )
        geo.add_cylinder_between(
            bm_arm, (-1.85, ay * 1.15, 2.25), (-2.12, ay, 2.42),
            r0=0.042, segs=lod.small_cyl_segs, mat_idx=mi["chrome_rod"],
        )
    # Traviesa superior y 6 rodillos anti-marca desplazados por la normal de R=4.500 m (>= 5 mm de holgura)
    geo.add_structural_beam(
        bm_arm, (-2.48, -0.99, 2.18), (-2.48, 0.99, 2.18),
        profile="RHS", height=0.13, width=0.13, web_t=0.010, mat_idx=mi["spacex_slate"],
    )
    for ry in (-0.72, -0.44, -0.16, 0.16, 0.44, 0.72):
        geo.add_cylinder_between(
            bm_arm, (-2.477, ry - 0.09, 2.044), (-2.477, ry + 0.09, 2.044),
            r0=0.070, segs=lod.cyl_segs, bevel_caps=0.005, mat_idx=mi["foam_dark"],
        )
        geo.add_cylinder_between(
            bm_arm, (-2.477, ry - 0.11, 2.044), (-2.477, ry + 0.11, 2.044),
            r0=0.024, segs=lod.small_cyl_segs, mat_idx=mi["galvanized"],
        )
        geo.add_beveled_box(
            bm_arm, (-2.477, ry, 2.115), (0.08, 0.22, 0.065),
            bevel_width=0.003, bevel_segments=1, mat_idx=mi["cast_iron"],
        )
    # Rodillos laterales de guiado de bordes de chapa (|Y_inner| = 0.924 m > 0.915 m) con soportes a traviesa
    for ey in (-0.960, 0.960):
        geo.add_beveled_box(
            bm_arm, (-2.44, ey, 2.16), (0.10, 0.07, 0.06),
            bevel_width=0.003, bevel_segments=1, mat_idx=mi["cast_iron"],
        )
        geo.add_cylinder_between(
            bm_arm, (-2.40, ey, 1.98), (-2.40, ey, 2.16),
            r0=0.036, segs=lod.small_cyl_segs, bevel_caps=0.003, mat_idx=mi["foam_dark"],
        )

    _offset_bm(bm_arm, (-arm_pivot[0], -arm_pivot[1], -arm_pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_06_RingGuide_Arm_Mesh", bm_arm, mat_list, coll, parent=ctrl_arm,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    geo.ground_asset_to_z0(root, tolerance=1e-4)
    pbr.deduplicate_materials()

    bounds = geo.compute_hierarchy_bounds(root)
    total_tris = sum(
        len(o.data.polygons)
        for o in coll.all_objects
        if o.type == "MESH" and not o.hide_viewport
    )
    print(
        f"[{ASSET_ID}] profile={lod.profile} bounds={bounds['size']} "
        f"min_z={bounds['min'][2]:.4f} polys={total_tris}"
    )
    return root


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--profile",
        choices=["CINEMA", "WEBGL", "BOTH"],
        default="BOTH",
        help="Perfil de salida (CINEMA .blend, WEBGL .glb o BOTH)",
    )
    return ap.parse_args(list(argv))


def main() -> int:
    args = _parse_args(sys.argv[1:])
    prof = args.profile.upper()

    if prof in ("CINEMA", "BOTH"):
        build_mch06("CINEMA")
        blend_out = Path(config_paths.get_machinery_blend_path(ASSET_ID, FAMILY))
        blend_out.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_out))
        print(f"[{ASSET_ID}] Saved Perfil B .blend -> {blend_out}")

    if prof in ("WEBGL", "BOTH"):
        build_mch06("WEBGL")
        pbr.clamp_materials_for_webgl()
        pbr.deduplicate_materials()
        bpy.ops.object.select_all(action="DESELECT")
        coll = bpy.data.collections.get(f"ASSET_{ASSET_ID}")
        if coll is not None:
            for obj in coll.all_objects:
                if obj.type in ("MESH", "EMPTY"):
                    obj.select_set(True)
        glb_out = Path(config_paths.get_machinery_glb_path(ASSET_ID))
        glb_out.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.export_scene.gltf(
            filepath=str(glb_out),
            export_format="GLB",
            use_selection=True,
            export_yup=True,
            export_apply=True,
            export_materials="EXPORT",
            export_cameras=False,
            export_lights=False,
        )
        print(f"[{ASSET_ID}] Exported Perfil A .glb -> {glb_out}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
