#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_07_seam_welder_planisher.py
=====================================
Generador parametrico 100% original en Python/BMesh para Blender 5.1.2:
  MCH_07_seam_welder_planisher — Torre vertical de soldadura longitudinal
  laser, rodillo laminador en frio (planisher) y escaner NDT Phased-Array UT
  para anillos 304L Ø 9.00 m x 1.83 m (W1_bobinas_rolado).

Envolvente exacta: 3.20 m (X) x 2.40 m (Y) x 5.60 m (Z), base en Z = 0.000 m,
origen (0, 0, 0), rig CTRL_Empty (CTRL_WeldCarriage_Z, CTRL_Planisher_Roller,
CTRL_NDT_UT_Scanner, CTRL_ClampingFingers).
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

ASSET_ID = "MCH_07_seam_welder_planisher"
FAMILY = "W1"


@dataclass(frozen=True)
class LODParams:
    profile: str
    cyl_segs: int
    small_cyl_segs: int
    hose_len_segs: int
    hose_rad_segs: int
    bevel_segs: int
    bolt_ring_count: int
    fingers_per_bank: int
    drag_pitch: float


def _get_lod(profile: str) -> LODParams:
    if profile.upper() == "WEBGL":
        return LODParams(
            profile="WEBGL",
            cyl_segs=10,
            small_cyl_segs=6,
            hose_len_segs=8,
            hose_rad_segs=6,
            bevel_segs=1,
            bolt_ring_count=6,
            fingers_per_bank=12,
            drag_pitch=0.22,
        )
    return LODParams(
        profile="CINEMA",
        cyl_segs=20,
        small_cyl_segs=10,
        hose_len_segs=12,
        hose_rad_segs=8,
        bevel_segs=2,
        bolt_ring_count=10,
        fingers_per_bank=14,
        drag_pitch=0.11,
    )


def _offset_bm(bm: bmesh.types.BMesh, offset: Tuple[float, float, float]) -> None:
    ox, oy, oz = offset
    if abs(ox) < 1e-9 and abs(oy) < 1e-9 and abs(oz) < 1e-9:
        return
    for v in bm.verts:
        v.co.x += ox
        v.co.y += oy
        v.co.z += oz


def _add_limit_loc_axis(
    obj: bpy.types.Object,
    pivot: Tuple[float, float, float],
    axis: str,
    d_min: float,
    d_max: float,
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
    ax = axis.upper()
    if ax == "X":
        con.min_x = float(px + d_min)
        con.max_x = float(px + d_max)
    elif ax == "Y":
        con.min_y = float(py + d_min)
        con.max_y = float(py + d_max)
    else:
        con.min_z = float(pz + d_min)
        con.max_z = float(pz + d_max)


def _add_stack_light(
    bm: bmesh.types.BMesh,
    base_pos: Tuple[float, float, float],
    mi: Dict[str, int],
    segs: int,
    top_cap_to_z: Optional[float] = None,
) -> None:
    """Baliza LED tri-color con separadores oscuros de 4 mm para evitar caras no-manifold."""
    bx, by, bz = base_pos
    geo.add_cylinder_between(
        bm, (bx, by, bz), (bx, by, bz + 0.08),
        r0=0.022, segs=segs, bevel_caps=0.002, mat_idx=mi["cast_iron"],
    )
    z_cur = bz + 0.084
    for col_key in ("led_green", "led_amber", "led_red"):
        geo.add_cylinder_between(
            bm, (bx, by, z_cur), (bx, by, z_cur + 0.068),
            r0=0.038, segs=segs, bevel_caps=0.003, mat_idx=mi[col_key],
        )
        geo.add_cylinder_between(
            bm, (bx, by, z_cur + 0.072), (bx, by, z_cur + 0.080),
            r0=0.036, segs=segs, mat_idx=mi["cast_iron"],
        )
        z_cur += 0.084
    if top_cap_to_z is not None and top_cap_to_z > z_cur + 0.005:
        geo.add_cylinder_between(
            bm, (bx, by, z_cur), (bx, by, top_cap_to_z),
            r0=0.034, segs=segs, bevel_caps=0.004, mat_idx=mi["cast_iron"],
        )


def _add_crowned_roller_x(
    bm: bmesh.types.BMesh,
    center: Tuple[float, float, float],
    radius: float,
    width_y: float,
    segs: int,
    mat_idx: int,
) -> None:
    """Rodillo planisher bombeado estanco con eje paralelo a Y."""
    cx, cy, cz = center
    half_w = 0.5 * width_y
    n_rings = 5
    rings: List[List[bmesh.types.BMVert]] = []
    for ir in range(n_rings + 1):
        t = ir / n_rings
        y = cy - half_w + width_y * t
        yn = abs(y - cy) / max(1e-6, half_w)
        rad = radius * (1.0 - 0.03 * yn * yn)
        ring: List[bmesh.types.BMVert] = []
        for k in range(segs):
            ang = (2.0 * math.pi * k) / segs
            ring.append(bm.verts.new((cx + rad * math.cos(ang), y, cz + rad * math.sin(ang))))
        rings.append(ring)

    faces: List[bmesh.types.BMFace] = [
        bm.faces.new(rings[0]),
        bm.faces.new(list(reversed(rings[-1]))),
    ]
    for ir in range(n_rings):
        ra, rb = rings[ir], rings[ir + 1]
        for k in range(segs):
            nk = (k + 1) % segs
            faces.append(bm.faces.new((ra[nk], ra[k], rb[k], rb[nk])))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True


def _build_materials(profile: str) -> Tuple[List[bpy.types.Material], Dict[str, int]]:
    mats_dict = pbr.build_machinery_materials(profile=profile)
    ordered: List[Tuple[str, bpy.types.Material]] = [
        ("spacex_white", mats_dict["spacex_white"]),         # 0
        ("spacex_slate", mats_dict["spacex_slate"]),         # 1
        ("miller_blue", mats_dict["miller_blue"]),           # 2
        ("caution_yellow", mats_dict["caution_yellow"]),     # 3
        ("copper", mats_dict["copper"]),                     # 4
        ("brass", mats_dict["brass"]),                       # 5
        ("chrome_rod", mats_dict["chrome_rod"]),             # 6
        ("structural_steel", mats_dict["structural_steel"]), # 7
        ("cast_iron", mats_dict["cast_iron"]),               # 8
        ("galvanized", mats_dict["galvanized"]),             # 9
        ("steel_304l", mats_dict["steel_304l"]),             # 10
        ("rubber_hose", mats_dict["rubber_hose"]),           # 11
        ("cab_glass", mats_dict["cab_glass"]),               # 12
        ("hazard_stripes", mats_dict["hazard_stripes"]),     # 13
        ("safety_sign", mats_dict["safety_sign"]),           # 14
        ("wll_plate", mats_dict["wll_plate"]),               # 15
        ("hmi_screen", mats_dict["hmi_screen"]),             # 16
        ("led_green", mats_dict["led_green"]),               # 17
        ("led_amber", mats_dict["led_amber"]),               # 18
        ("led_red", mats_dict["led_red"]),                   # 19
        ("safety_red", mats_dict["safety_red"]),             # 20
    ]
    mat_list = [m for _, m in ordered]
    idx_map = {k: i for i, (k, _) in enumerate(ordered)}
    return mat_list, idx_map


def build_mch07(profile: str = "CINEMA") -> bpy.types.Object:
    lod = _get_lod(profile)
    geo.setup_metric_scene(clear_scene=True)
    coll, root = geo.create_asset_hierarchy(ASSET_ID, clear_existing=False)
    mat_list, mi = _build_materials(lod.profile)

    # ==========================================================================
    # 1. BASE SKID, ZAPATAS NIVELADORAS Y TOPES PERIMETRALES (3.20 x 2.40 m)
    # ==========================================================================
    bm_base = bmesh.new()

    # 8 zapatas niveladoras de fundición (0.26 x 0.26 x 0.05 m, Z = 0.000..0.050) + 32 pernos M30
    pad_coords = [
        (-1.42, -1.02), (-0.48, -1.02), (0.48, -1.02), (1.42, -1.02),
        (-1.42, 1.02), (-0.48, 1.02), (0.48, 1.02), (1.42, 1.02),
    ]
    for px, py in pad_coords:
        geo.add_beveled_box(
            bm_base, (px, py, 0.025), (0.26, 0.26, 0.050),
            bevel_width=0.005, bevel_segments=1, mat_idx=mi["cast_iron"],
        )
        geo.add_cylinder_between(
            bm_base, (px, py, 0.050), (px, py, 0.090),
            r0=0.036, segs=lod.small_cyl_segs, mat_idx=mi["galvanized"],
        )
        for bx in (-0.085, 0.085):
            for by in (-0.085, 0.085):
                geo.add_hex_bolt(
                    bm_base, (px + bx, py + by, 0.050), normal=(0, 0, 1),
                    bolt_radius=0.015, head_height=0.015, with_washer=True, mat_idx=mi["galvanized"],
                )

    # Chasis perimetral en perfil I (Z = 0.05..0.28 m)
    for sy in (-1.04, 1.04):
        geo.add_structural_beam(
            bm_base, (-1.54, sy, 0.165), (1.54, sy, 0.165),
            profile="I", height=0.23, width=0.16, web_t=0.014, flange_t=0.020,
            bevel_width=0.002, mat_idx=mi["structural_steel"],
        )
    for sx in (-1.48, -0.52, 0.05, 0.52, 1.48):
        geo.add_structural_beam(
            bm_base, (sx, -0.96, 0.165), (sx, 0.96, 0.165),
            profile="I", height=0.21, width=0.14, web_t=0.012, flange_t=0.018,
            bevel_width=0.002, mat_idx=mi["structural_steel"],
        )
    # Cubierta superior de acero de 20 mm (Z = 0.28..0.30)
    geo.add_beveled_box(
        bm_base, (0.0, 0.0, 0.290), (3.12, 2.26, 0.020),
        bevel_width=0.004, bevel_segments=1, mat_idx=mi["spacex_slate"],
    )
    # Defensas perimetrales con franjas de peligro definiendo X = ±1.600 y Y = ±1.200
    for sx in (-1.56, 1.56):
        geo.add_beveled_box(
            bm_base, (sx, 0.0, 0.19), (0.08, 2.34, 0.16),
            bevel_width=0.005, bevel_segments=1, mat_idx=mi["hazard_stripes"],
        )
    for sy in (-1.16, 1.16):
        geo.add_beveled_box(
            bm_base, (0.0, sy, 0.19), (3.04, 0.08, 0.16),
            bevel_width=0.005, bevel_segments=1, mat_idx=mi["hazard_stripes"],
        )

    geo.finish_bmesh_to_object(
        "MCH_07_Base_Skid_Anchors", bm_base, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 2. COLUMNA CAJÓN VERTICAL, HUSILLO Z, ESCALERA ENJAULADA Y CORONA (5.60 m)
    # ==========================================================================
    bm_col = bmesh.new()

    # Torre cajón soldada (X in [-0.40, +0.50], Y in [-0.46, +0.46], Z = 0.30..5.25)
    geo.add_beveled_box(
        bm_col, (0.05, 0.0, 2.775), (0.90, 0.92, 4.95),
        bevel_width=0.016, bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_white"],
    )
    # 8 cartelas estructurales en base de columna
    for gx, gy in ((-0.46, -0.34), (-0.46, 0.34), (0.56, -0.34), (0.56, 0.34)):
        geo.add_beveled_box(
            bm_col, (gx, gy, 0.56), (0.14, 0.04, 0.52),
            bevel_width=0.004, bevel_segments=1, mat_idx=mi["spacex_slate"],
        )
    for gx, gy in ((-0.26, -0.52), (0.36, -0.52), (-0.26, 0.52), (0.36, 0.52)):
        geo.add_beveled_box(
            bm_col, (gx, gy, 0.56), (0.04, 0.14, 0.52),
            bevel_width=0.004, bevel_segments=1, mat_idx=mi["spacex_slate"],
        )
    # 3 collares abridados de empalme con pernos (Z = 1.80, 3.30, 4.70)
    for cz in (1.80, 3.30, 4.70):
        geo.add_beveled_box(
            bm_col, (0.05, 0.0, cz), (0.96, 0.98, 0.09),
            bevel_width=0.006, bevel_segments=1, mat_idx=mi["spacex_slate"],
        )
        for bx in (-0.36, 0.05, 0.46):
            for by in (-0.495, 0.495):
                geo.add_hex_bolt(
                    bm_col, (bx, by, cz), normal=(0, -1 if by < 0 else 1, 0),
                    bolt_radius=0.012, head_height=0.012, mat_idx=mi["galvanized"],
                )
    # Registros de inspección en cara -X de columna
    for hz in (1.15, 2.55, 3.95):
        geo.add_beveled_box(
            bm_col, (-0.405, 0.0, hz), (0.02, 0.46, 0.58),
            bevel_width=0.003, bevel_segments=1, mat_idx=mi["cast_iron"],
        )

    # Doble raíl lineal rectificado (Y = ±0.30, Z = 0.45..5.05) + husillo central a bolas (X=+0.55)
    for ry in (-0.30, 0.30):
        geo.add_beveled_box(
            bm_col, (0.525, ry, 2.75), (0.055, 0.065, 4.60),
            bevel_width=0.003, bevel_segments=1, mat_idx=mi["chrome_rod"],
        )
        geo.add_beveled_box(
            bm_col, (0.495, ry, 2.75), (0.02, 0.11, 4.64),
            bevel_width=0.002, bevel_segments=1, mat_idx=mi["cast_iron"],
        )
    geo.add_cylinder_between(
        bm_col, (0.56, 0.0, 0.48), (0.56, 0.0, 5.02),
        r0=0.038, segs=lod.cyl_segs, mat_idx=mi["chrome_rod"],
    )
    # Cojinete inferior y soporte superior de husillo + servomotor planetario corona (Z=5.05..5.44)
    geo.add_beveled_box(
        bm_col, (0.56, 0.0, 0.46), (0.14, 0.22, 0.10),
        bevel_width=0.004, bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    geo.add_beveled_box(
        bm_col, (0.54, 0.0, 5.06), (0.22, 0.28, 0.14),
        bevel_width=0.006, bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    geo.add_cylinder_between(
        bm_col, (0.54, 0.0, 5.13), (0.54, 0.0, 5.44),
        r0=0.115, segs=lod.cyl_segs, bevel_caps=0.008, mat_idx=mi["miller_blue"],
    )
    geo.add_beveled_box(
        bm_col, (0.40, 0.0, 5.34), (0.14, 0.14, 0.16),
        bevel_width=0.004, bevel_segments=1, mat_idx=mi["cast_iron"],
    )

    # Escalera enjaulada OSHA en -Y (p_bottom=(0.05,-0.48,0.30), height=3.95 -> cage_top=5.25, Y>=-1.16)
    geo.add_caged_ladder(
        bm_col,
        p_bottom=(0.05, -0.48, 0.30),
        height=3.95,
        facing=(0.0, -1.0, 0.0),
        width=0.46,
        rung_spacing=0.30,
        cage_start_z=2.20,
        cage_radius=0.36,
        mat_rail_idx=mi["caution_yellow"],
        mat_cage_idx=mi["galvanized"],
    )
    # Plataforma superior de mantenimiento en Z = 4.20 m + barandilla 1.10 m (con paso de escalera)
    geo.add_beveled_box(
        bm_col, (0.02, -0.67, 4.18), (0.88, 0.44, 0.06),
        bevel_width=0.005, bevel_segments=1, mat_idx=mi["spacex_slate"],
    )
    geo.add_guardrail(
        bm_col,
        [(0.32, -0.87, 4.21), (0.44, -0.87, 4.21), (0.44, -0.47, 4.21)],
        height=1.10, post_spacing=0.45, rail_radius=0.018, kickplate_height=0.10,
        mat_rail_idx=mi["caution_yellow"], mat_kick_idx=mi["hazard_stripes"],
    )
    geo.add_guardrail(
        bm_col,
        [(-0.40, -0.47, 4.21), (-0.40, -0.87, 4.21), (-0.22, -0.87, 4.21)],
        height=1.10, post_spacing=0.45, rail_radius=0.018, kickplate_height=0.10,
        mat_rail_idx=mi["caution_yellow"], mat_kick_idx=mi["hazard_stripes"],
    )

    # 2 orejetas superiores de izado + grilletes + mástil baliza coronando en Z = 5.600 m exacto
    for ly in (-0.30, 0.30):
        geo.add_beveled_box(
            bm_col, (-0.18, ly, 5.34), (0.20, 0.06, 0.18),
            bevel_width=0.006, bevel_segments=1, mat_idx=mi["caution_yellow"],
        )
        geo.add_cylinder_between(
            bm_col, (-0.18, ly - 0.05, 5.36), (-0.18, ly + 0.05, 5.36),
            r0=0.028, segs=lod.small_cyl_segs, mat_idx=mi["cast_iron"],
        )
    # Baliza LED superior (base Z=5.25, tope Z=5.600 m exacto)
    _add_stack_light(bm_col, (0.05, 0.25, 5.25), mi, lod.small_cyl_segs, top_cap_to_z=5.600)

    # Canaleta guía estática para cadena portacables en flanco +Y (Y in [0.38, 0.47], X in [0.54, 0.58])
    geo.add_beveled_box(
        bm_col, (0.56, 0.425, 2.55), (0.04, 0.09, 4.10),
        bevel_width=0.003, bevel_segments=1, mat_idx=mi["spacex_slate"],
    )

    geo.finish_bmesh_to_object(
        "MCH_07_Column_Drive_Ladder", bm_col, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 3. MANDRIL VERTICAL EN C Y BARRA CHILL-BAR DE COBRE (2.30 m >= 1.83 m)
    #    Chill-bar en cara -X (X=1.44..1.49), espina de acero detrás (+X, X=1.49..1.60)
    # ==========================================================================
    bm_man = bmesh.new()

    # Brazo superior en voladizo reforzado (X = +0.50..+1.60, Z = 2.75..3.18)
    geo.add_beveled_box(
        bm_man, (1.05, 0.0, 2.965), (1.10, 0.42, 0.36),
        bevel_width=0.012, bevel_segments=lod.bevel_segs, mat_idx=mi["structural_steel"],
    )
    # Bridas superior e inferior + cartelas laterales + placa abridada a torre con 8 pernos
    for fz in (2.77, 3.16):
        geo.add_beveled_box(
            bm_man, (1.06, 0.0, fz), (1.08, 0.48, 0.04),
            bevel_width=0.004, bevel_segments=1, mat_idx=mi["spacex_slate"],
        )
    for ry in (-0.23, 0.23):
        for rx in (0.72, 1.02, 1.32, 1.54):
            geo.add_beveled_box(
                bm_man, (rx, ry, 2.965), (0.04, 0.04, 0.34),
                bevel_width=0.003, bevel_segments=1, mat_idx=mi["spacex_slate"],
            )
    geo.add_beveled_box(
        bm_man, (0.52, 0.0, 2.965), (0.05, 0.58, 0.52),
        bevel_width=0.004, bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    for bz in (2.78, 3.15):
        for by in (-0.24, 0.24):
            geo.add_hex_bolt(
                bm_man, (0.55, by, bz), normal=(1, 0, 0),
                bolt_radius=0.014, head_height=0.014, mat_idx=mi["galvanized"],
            )
    # Cartelas superiores de refuerzo en garganta (Z = 3.18..3.34, sin invadir Z < 2.705)
    for gy in (-0.18, 0.18):
        geo.add_beveled_box(
            bm_man, (0.66, gy, 3.26), (0.28, 0.06, 0.16),
            bevel_width=0.005, bevel_segments=1, mat_idx=mi["spacex_slate"],
        )
    # Sillín clevis inferior abisagrado (X = 0.82..1.60, Z = 0.295..0.385)
    geo.add_beveled_box(
        bm_man, (1.21, 0.0, 0.34), (0.78, 0.32, 0.09),
        bevel_width=0.005, bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    geo.add_cylinder_between(
        bm_man, (1.545, -0.18, 0.34), (1.545, 0.18, 0.34),
        r0=0.032, segs=lod.small_cyl_segs, mat_idx=mi["chrome_rod"],
    )
    # Espina vertical del mandril detrás del chill-bar (X = +1.49..+1.60, Z = 0.36..2.76)
    geo.add_beveled_box(
        bm_man, (1.545, 0.0, 1.56), (0.11, 0.22, 2.40),
        bevel_width=0.006, bevel_segments=1, mat_idx=mi["structural_steel"],
    )
    # Inserto chill-bar de cobre conductivo en cara -X (X = +1.44..+1.49, Z = 0.38..2.68 = 2.30 m)
    for cy in (-0.048, 0.048):
        geo.add_beveled_box(
            bm_man, (1.465, cy, 1.53), (0.05, 0.072, 2.30),
            bevel_width=0.004, bevel_segments=1, mat_idx=mi["copper"],
        )
    # Ranura frontal de purga de argón + colectores de latón traseros (sin sobresalir < X=1.44)
    geo.add_beveled_box(
        bm_man, (1.4775, 0.0, 1.53), (0.025, 0.024, 2.30),
        bevel_width=0.002, bevel_segments=1, mat_idx=mi["brass"],
    )
    for mz in (0.42, 2.64):
        geo.add_beveled_box(
            bm_man, (1.545, 0.0, mz), (0.11, 0.26, 0.05),
            bevel_width=0.003, bevel_segments=1, mat_idx=mi["brass"],
        )
    # Bridas de apriete laterales a lo largo de la espina
    for kz in (0.65, 1.15, 1.65, 2.15, 2.55):
        for ky in (-0.115, 0.115):
            geo.add_hex_bolt(
                bm_man, (1.515, ky, kz), normal=(0, -1 if ky < 0 else 1, 0),
                bolt_radius=0.010, head_height=0.010, mat_idx=mi["galvanized"],
            )

    geo.finish_bmesh_to_object(
        "MCH_07_Mandrel_Backing_Bar", bm_man, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 4. CTRL_ClampingFingers (corredor central libre |Y| >= 0.105 m -> 210 mm)
    # ==========================================================================
    clamp_pivot = (1.220, 0.0, 1.500)
    ctrl_clamps = geo.create_ctrl_empty(
        "CTRL_ClampingFingers", location=clamp_pivot, coll=coll, parent=root,
        display_type="ARROWS", size=0.35,
    )
    _add_limit_loc_axis(ctrl_clamps, clamp_pivot, "X", -0.10, 0.01)

    bm_cl = bmesh.new()
    # Vigas colectoras RHS gemelas (Y = ±0.26 m, |Y| in [0.22, 0.30], Z = 0.42..2.66 m)
    for sy in (-0.26, 0.26):
        geo.add_structural_beam(
            bm_cl, (1.18, sy, 0.42), (1.18, sy, 2.66),
            profile="RHS", height=0.08, width=0.08, web_t=0.008, mat_idx=mi["caution_yellow"],
        )
        geo.add_beveled_box(
            bm_cl, (1.10, sy, 0.45), (0.14, 0.08, 0.06),
            bevel_width=0.003, bevel_segments=1, mat_idx=mi["structural_steel"],
        )
    # Puente superior de unión de ambos bancos en Z = 2.66 m (sobre zona útil Z <= 2.62)
    geo.add_beveled_box(
        bm_cl, (1.14, 0.0, 2.66), (0.06, 0.60, 0.06),
        bevel_width=0.003, bevel_segments=1, mat_idx=mi["structural_steel"],
    )
    # Dedos articulados a lo largo de Z = 0.48..2.50 m (zapatas en |Y|=0.105..0.165, X<=1.4385)
    nf = lod.fingers_per_bank
    for i in range(nf):
        fz = 0.48 + i * (2.02 / max(1, nf - 1))
        for sgn_y in (-1.0, 1.0):
            fy = sgn_y * 0.26
            # Brazo balancín de acero (|Y| in [0.11, 0.26]) + pasador de pivote
            geo.add_beveled_box(
                bm_cl, (1.29, sgn_y * 0.20, fz), (0.24, 0.045, 0.048),
                rot_euler=(0.0, 0.0, math.radians(-sgn_y * 22.0)),
                bevel_width=0.003, bevel_segments=1, mat_idx=mi["caution_yellow"],
            )
            geo.add_cylinder_between(
                bm_cl, (1.20, fy - 0.035, fz), (1.20, fy + 0.035, fz),
                r0=0.012, segs=lod.small_cyl_segs, mat_idx=mi["chrome_rod"],
            )
            # Zapata de cobre de apriete en punta (X=1.3935..1.4385, |Y|=0.105..0.165)
            geo.add_beveled_box(
                bm_cl, (1.416, sgn_y * 0.135, fz), (0.045, 0.060, 0.050),
                bevel_width=0.003, bevel_segments=1, mat_idx=mi["copper"],
            )
            # Cilindro neumático/hidráulico compacto en cara interior + racor de latón
            geo.add_cylinder_between(
                bm_cl, (1.14, fy, fz), (1.28, sgn_y * 0.21, fz),
                r0=0.020, segs=lod.small_cyl_segs, mat_idx=mi["cast_iron"],
            )
            geo.add_cylinder_between(
                bm_cl, (1.14, fy, fz), (1.11, fy, fz),
                r0=0.009, segs=6, mat_idx=mi["brass"],
            )

    _offset_bm(bm_cl, (-clamp_pivot[0], -clamp_pivot[1], -clamp_pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_07_ClampingFingers_Bank", bm_cl, mat_list, coll, parent=ctrl_clamps,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 5. CTRL_WeldCarriage_Z (Z_rest=1.35 m, todo el herramental |Y| <= 0.095 m)
    # ==========================================================================
    weld_pivot = (0.800, 0.0, 1.350)
    ctrl_weld = geo.create_ctrl_empty(
        "CTRL_WeldCarriage_Z", location=weld_pivot, coll=coll, parent=root,
        display_type="ARROWS", size=0.40,
    )
    _add_limit_loc_axis(ctrl_weld, weld_pivot, "Z", -0.35, 0.78)

    bm_wc = bmesh.new()
    # Placa carro deslizante sobre raíles Y = ±0.30 + 4 patines lineales + tuerca husillo
    geo.add_beveled_box(
        bm_wc, (0.64, 0.0, 1.28), (0.14, 0.72, 0.70),
        bevel_width=0.008, bevel_segments=lod.bevel_segs, mat_idx=mi["miller_blue"],
    )
    for sy in (-0.30, 0.30):
        for sz in (1.02, 1.54):
            geo.add_beveled_box(
                bm_wc, (0.555, sy, sz), (0.07, 0.09, 0.14),
                bevel_width=0.004, bevel_segments=1, mat_idx=mi["cast_iron"],
            )
    geo.add_cylinder_between(
        bm_wc, (0.56, 0.0, 1.18), (0.56, 0.0, 1.38),
        r0=0.068, segs=lod.cyl_segs, mat_idx=mi["brass"],
    )
    # Carro transversal fino dentro de |Y| <= 0.090 m (X = +0.71..+1.16)
    geo.add_beveled_box(
        bm_wc, (0.94, 0.0, 1.35), (0.46, 0.18, 0.22),
        bevel_width=0.008, bevel_segments=1, mat_idx=mi["spacex_slate"],
    )
    # Cabezal óptico de soldadura láser refrigerado por agua (apuntando a +X, X_max=1.43 < 1.44)
    geo.add_cylinder_between(
        bm_wc, (1.16, 0.0, 1.35), (1.36, 0.0, 1.35),
        r0=0.068, segs=lod.cyl_segs, bevel_caps=0.005, mat_idx=mi["miller_blue"],
    )
    geo.add_cylinder_between(
        bm_wc, (1.36, 0.0, 1.35), (1.43, 0.0, 1.35),
        r0=0.040, r1=0.016, segs=lod.cyl_segs, bevel_caps=0.003, mat_idx=mi["copper"],
    )
    for py in (-0.055, 0.055):
        geo.add_cylinder_between(
            bm_wc, (1.24, py, 1.35), (1.24, py * 1.55, 1.35),
            r0=0.012, segs=6, mat_idx=mi["brass"],
        )
    geo.add_beveled_box(
        bm_wc, (1.26, -0.072, 1.35), (0.14, 0.008, 0.08),
        bevel_width=0.001, bevel_segments=1, mat_idx=mi["safety_sign"],
    )

    # Sensor óptico de seguimiento de costura (0.16 m sobre el cabezal láser, |Y| <= 0.050)
    geo.add_beveled_box(
        bm_wc, (1.24, 0.0, 1.51), (0.16, 0.10, 0.09),
        rot_euler=(0.0, math.radians(18.0), 0.0),
        bevel_width=0.004, bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    geo.add_cylinder_between(
        bm_wc, (1.31, 0.0, 1.49), (1.36, 0.0, 1.47),
        r0=0.026, segs=lod.small_cyl_segs, mat_idx=mi["cab_glass"],
    )

    # Campana de extracción de humos + conducto flexible dentro del corredor |Y| <= 0.095 m
    geo.add_cylinder_between(
        bm_wc, (1.22, -0.055, 1.45), (1.37, -0.045, 1.40),
        r0=0.032, r1=0.042, segs=lod.cyl_segs, bevel_caps=0.003, mat_idx=mi["galvanized"],
    )
    geo.add_catenary_hose(
        bm_wc, (1.22, -0.055, 1.45), (0.74, -0.065, 1.54),
        sag=0.04, radius=0.025, segs_length=lod.hose_len_segs, segs_radial=lod.hose_rad_segs,
        mat_hose_idx=mi["rubber_hose"], mat_fitting_idx=mi["galvanized"],
    )

    # Bracket fijo + camisa del cilindro hidráulico del Planisher (Z = 0.87) + manómetro
    geo.add_beveled_box(
        bm_wc, (0.88, 0.0, 0.89), (0.44, 0.17, 0.20),
        bevel_width=0.006, bevel_segments=1, mat_idx=mi["spacex_slate"],
    )
    geo.add_cylinder_between(
        bm_wc, (0.86, 0.0, 0.87), (1.12, 0.0, 0.87),
        r0=0.070, segs=lod.cyl_segs, bevel_caps=0.005, mat_idx=mi["miller_blue"],
    )
    geo.add_cylinder_between(
        bm_wc, (0.98, -0.070, 0.94), (0.98, -0.088, 0.97),
        r0=0.022, segs=lod.small_cyl_segs, mat_idx=mi["brass"],
    )

    # Cadena portacables móvil en flanco +Y (Y=0.42, Z_rest in [0.97, 1.67]) + manguera trasera
    geo.add_drag_chain(
        bm_wc,
        [(0.64, 0.42, 1.38), (0.64, 0.42, 1.02), (0.56, 0.42, 1.62)],
        width=0.10, height=0.050, link_pitch=lod.drag_pitch,
        up_hint=(1.0, 0.0, 0.0), mat_body_idx=mi["cast_iron"], mat_pin_idx=mi["galvanized"],
    )
    geo.add_catenary_hose(
        bm_wc, (0.72, 0.24, 1.36), (0.88, 0.05, 1.35),
        sag=0.06, radius=0.015, segs_length=lod.hose_len_segs, segs_radial=lod.hose_rad_segs,
        mat_hose_idx=mi["rubber_hose"], mat_fitting_idx=mi["brass"],
    )

    _offset_bm(bm_wc, (-weld_pivot[0], -weld_pivot[1], -weld_pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_07_WeldCarriage_Head_DragChain", bm_wc, mat_list, coll, parent=ctrl_weld,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 6. CTRL_Planisher_Roller (Hijo de CTRL_WeldCarriage_Z, -0.48 m en Z -> Z_rest=0.87)
    # ==========================================================================
    plan_local_pivot = (0.415, 0.0, -0.480)  # Mundo en reposo: (1.215, 0.0, 0.870)
    ctrl_plan = geo.create_ctrl_empty(
        "CTRL_Planisher_Roller", location=plan_local_pivot, coll=coll, parent=ctrl_weld,
        display_type="ARROWS", size=0.28,
    )
    _add_limit_loc_axis(ctrl_plan, plan_local_pivot, "X", -0.08, 0.004)

    bm_pl = bmesh.new()
    # Vástago cromado desde cilindro hasta horquilla (|Y| <= 0.092 m <= 0.095 m)
    geo.add_cylinder_between(
        bm_pl, (-0.16, 0.0, 0.0), (0.02, 0.0, 0.0),
        r0=0.042, segs=lod.cyl_segs, mat_idx=mi["chrome_rod"],
    )
    # Horquilla pesada en fundición (C-yoke, |Y| <= 0.088 m)
    geo.add_beveled_box(
        bm_pl, (0.03, 0.0, 0.0), (0.08, 0.17, 0.15),
        bevel_width=0.005, bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    for py in (-0.072, 0.072):
        geo.add_beveled_box(
            bm_pl, (0.11, py, 0.0), (0.14, 0.032, 0.13),
            bevel_width=0.004, bevel_segments=1, mat_idx=mi["cast_iron"],
        )
    # Eje templado y rodillo planisher bombeado Ø 0.22 m (r=0.11, extremo +X en 0.22 -> mundo 1.435 < 1.440)
    geo.add_cylinder_between(
        bm_pl, (0.11, -0.092, 0.0), (0.11, 0.092, 0.0),
        r0=0.030, segs=lod.cyl_segs, mat_idx=mi["chrome_rod"],
    )
    _add_crowned_roller_x(
        bm_pl, (0.11, 0.0, 0.0), radius=0.110, width_y=0.105,
        segs=lod.cyl_segs, mat_idx=mi["structural_steel"],
    )
    geo.finish_bmesh_to_object(
        "MCH_07_Planisher_Roller_Yoke", bm_pl, mat_list, coll, parent=ctrl_plan,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 7. RAÍL ESTÁTICO UT (Y=+0.56) + CTRL_NDT_UT_Scanner (Z_rest=2.55 m)
    # ==========================================================================
    bm_ut_rail = bmesh.new()
    geo.add_beveled_box(
        bm_ut_rail, (0.92, 0.56, 2.51), (0.07, 0.07, 4.18),
        bevel_width=0.003, bevel_segments=1, mat_idx=mi["structural_steel"],
    )
    for bz in (0.48, 1.55, 2.75, 4.45):
        geo.add_beveled_box(
            bm_ut_rail, (0.71, 0.56, bz), (0.42, 0.08, 0.08),
            bevel_width=0.003, bevel_segments=1, mat_idx=mi["spacex_slate"],
        )
        geo.add_beveled_box(
            bm_ut_rail, (0.46, 0.51, bz), (0.08, 0.14, 0.08),
            bevel_width=0.003, bevel_segments=1, mat_idx=mi["spacex_slate"],
        )
    geo.finish_bmesh_to_object(
        "MCH_07_NDT_StaticRail", bm_ut_rail, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    ut_pivot = (1.180, 0.420, 2.550)
    ctrl_ut = geo.create_ctrl_empty(
        "CTRL_NDT_UT_Scanner", location=ut_pivot, coll=coll, parent=root,
        display_type="ARROWS", size=0.32,
    )
    _add_limit_loc_axis(ctrl_ut, ut_pivot, "Z", -2.00, 0.00)

    bm_ut = bmesh.new()
    # Carro lineal en rail (0.92, 0.56, 2.55)
    geo.add_beveled_box(
        bm_ut, (0.92, 0.56, 2.55), (0.12, 0.13, 0.24),
        bevel_width=0.005, bevel_segments=1, mat_idx=mi["spacex_slate"],
    )
    # Brazo longitudinal exterior (|Y| > 0.30 m) hasta X=1.35 antes de entrar al corredor en ventana Z=2.55
    geo.add_structural_beam(
        bm_ut, (0.94, 0.52, 2.55), (1.35, 0.36, 2.55),
        profile="RHS", height=0.055, width=0.055, web_t=0.006, mat_idx=mi["caution_yellow"],
    )
    geo.add_structural_beam(
        bm_ut, (1.35, 0.38, 2.55), (1.35, 0.04, 2.55),
        profile="RHS", height=0.045, width=0.045, web_t=0.005, mat_idx=mi["caution_yellow"],
    )
    # Zapata transductora Phased-Array UT de 64 elementos + rueda encoder (|Y| <= 0.080, X_max=1.439 < 1.440)
    geo.add_beveled_box(
        bm_ut, (1.39, 0.04, 2.55), (0.09, 0.08, 0.14),
        bevel_width=0.004, bevel_segments=1, mat_idx=mi["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_ut, (1.436, 0.04, 2.55), (0.006, 0.06, 0.11),
        bevel_width=0.002, bevel_segments=1, mat_idx=mi["caution_yellow"],
    )
    geo.add_cylinder_between(
        bm_ut, (1.39, 0.04, 2.64), (1.39, 0.08, 2.64),
        r0=0.025, segs=lod.small_cyl_segs, mat_idx=mi["cast_iron"],
    )
    # Bloque de acoplante acústico exterior (|Y|>0.30) y tubos gemelos guiados por el brazo (Z=2.575)
    geo.add_beveled_box(
        bm_ut, (1.20, 0.44, 2.61), (0.10, 0.08, 0.07),
        bevel_width=0.003, bevel_segments=1, mat_idx=mi["brass"],
    )
    for dy in (-0.014, 0.014):
        geo.add_catenary_hose(
            bm_ut, (1.22, 0.44 + dy, 2.61), (1.35, 0.36 + dy, 2.575),
            sag=0.015, radius=0.007, segs_length=lod.hose_len_segs, segs_radial=6,
            mat_hose_idx=mi["rubber_hose"], mat_fitting_idx=mi["brass"],
        )
        geo.add_catenary_hose(
            bm_ut, (1.35, 0.36 + dy, 2.575), (1.38, 0.06 + dy, 2.575),
            sag=0.008, radius=0.007, segs_length=lod.hose_len_segs, segs_radial=6,
            mat_hose_idx=mi["rubber_hose"], mat_fitting_idx=mi["brass"],
        )

    _offset_bm(bm_ut, (-ut_pivot[0], -ut_pivot[1], -ut_pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_07_NDT_UT_Scanner", bm_ut, mat_list, coll, parent=ctrl_ut,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 8. CHILLER / ARMARIO NEMA, DEVANADORA DE HILO Y BATERÍA GAS Ar/He
    # ==========================================================================
    bm_cab = bmesh.new()

    # Armario NEMA y Chiller láser (X in [-1.50, -0.58], Y in [-0.95, +0.18], Z = 0.30..2.22)
    geo.add_beveled_box(
        bm_cab, (-1.04, -0.385, 1.26), (0.92, 1.13, 1.92),
        bevel_width=0.012, bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_white"],
    )
    # Puerta frontal azul + bisagras + cerradura
    geo.add_beveled_box(
        bm_cab, (-1.04, -0.955, 1.26), (0.78, 0.02, 1.72),
        bevel_width=0.004, bevel_segments=1, mat_idx=mi["miller_blue"],
    )
    # Rejillas chiller en cara -X
    for vz in (0.62, 0.72, 0.82, 0.92, 1.02):
        geo.add_beveled_box(
            bm_cab, (-1.505, -0.385, vz), (0.02, 0.74, 0.045),
            bevel_width=0.002, bevel_segments=1, mat_idx=mi["cast_iron"],
        )
    # Mirilla de nivel refrigerante + conectores rápidos
    geo.add_beveled_box(
        bm_cab, (-1.505, -0.78, 1.48), (0.02, 0.05, 0.36),
        bevel_width=0.002, bevel_segments=1, mat_idx=mi["galvanized"],
    )
    # Consola HMI empotrada inclinada en cara -Y
    geo.add_beveled_box(
        bm_cab, (-0.98, -0.98, 1.52), (0.48, 0.08, 0.34),
        rot_euler=(math.radians(-16.0), 0.0, 0.0),
        bevel_width=0.005, bevel_segments=1, mat_idx=mi["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_cab, (-0.98, -1.02, 1.53), (0.38, 0.02, 0.24),
        rot_euler=(math.radians(-16.0), 0.0, 0.0),
        bevel_width=0.002, bevel_segments=1, mat_idx=mi["hmi_screen"],
    )
    # Seccionador rotativo + seta E-Stop roja
    geo.add_beveled_box(
        bm_cab, (-1.32, -0.97, 1.44), (0.10, 0.03, 0.10),
        bevel_width=0.002, bevel_segments=1, mat_idx=mi["caution_yellow"],
    )
    geo.add_cylinder_between(
        bm_cab, (-1.32, -0.98, 1.44), (-1.32, -1.03, 1.44),
        r0=0.028, segs=12, bevel_caps=0.004, mat_idx=mi["safety_red"],
    )
    geo.add_beveled_box(
        bm_cab, (-0.68, -0.97, 1.44), (0.10, 0.03, 0.10),
        bevel_width=0.002, bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    # 6 prensaestopas inferiores de latón
    for ig in range(6):
        gy = -0.82 + ig * 0.16
        geo.add_cylinder_between(
            bm_cab, (-0.58, gy, 0.44), (-0.50, gy, 0.44),
            r0=0.018, segs=6, mat_idx=mi["brass"],
        )
    # Placas WLL y advertencia en puerta -Y
    geo.add_beveled_box(
        bm_cab, (-1.18, -0.97, 1.92), (0.28, 0.015, 0.18),
        bevel_width=0.002, bevel_segments=1, mat_idx=mi["safety_sign"],
    )
    geo.add_beveled_box(
        bm_cab, (-0.82, -0.97, 1.92), (0.26, 0.015, 0.16),
        bevel_width=0.002, bevel_segments=1, mat_idx=mi["wll_plate"],
    )
    # Baliza LED tri-color sobre armario (Z = 2.22..2.58, separadores 4 mm)
    _add_stack_light(bm_cab, (-1.36, -0.82, 2.22), mi, lod.small_cyl_segs, top_cap_to_z=2.58)

    # Estante estructural en voladizo RHS + puntales verticales acartelados para devanadora (Z=0.30..1.25)
    geo.add_beveled_box(
        bm_cab, (-0.76, 0.51, 1.225), (0.50, 0.50, 0.05),
        bevel_width=0.005, bevel_segments=1, mat_idx=mi["spacex_slate"],
    )
    for sx in (-0.94, -0.58):
        # Vigas horizontales RHS soldadas al armario NEMA (Y=0.16..0.74, Z=1.16)
        geo.add_structural_beam(
            bm_cab, (sx, 0.16, 1.16), (sx, 0.74, 1.16),
            profile="RHS", height=0.08, width=0.08, web_t=0.008, mat_idx=mi["spacex_slate"],
        )
        # Puntal vertical RHS apoyado en la bancada base (Z=0.30..1.16, X >= -0.975, >= 100 mm de botella)
        geo.add_structural_beam(
            bm_cab, (sx, 0.68, 0.30), (sx, 0.68, 1.16),
            profile="RHS", height=0.07, width=0.07, web_t=0.007, mat_idx=mi["spacex_slate"],
        )
        geo.add_beveled_box(
            bm_cab, (sx, 0.68, 0.32), (0.14, 0.14, 0.04),
            bevel_width=0.003, bevel_segments=1, mat_idx=mi["cast_iron"],
        )
        # Cartela diagonal atornillada desde armario NEMA al estante
        geo.add_structural_beam(
            bm_cab, (sx, 0.18, 0.76), (sx, 0.58, 1.16),
            profile="RHS", height=0.06, width=0.06, web_t=0.006, mat_idx=mi["structural_steel"],
        )

    # Devanadora de hilo apoyada sólidamente sobre el estante (X in [-0.99, -0.53], Y in [+0.28, +0.74], Z = 1.25..1.88)
    geo.add_beveled_box(
        bm_cab, (-0.76, 0.51, 1.565), (0.46, 0.46, 0.63),
        bevel_width=0.010, bevel_segments=1, mat_idx=mi["miller_blue"],
    )
    # Bobina Ø 0.28 m de hilo 304L + 4 rodillos tractores + funda guía
    geo.add_cylinder_between(
        bm_cab, (-0.79, 0.36, 1.58), (-0.79, 0.66, 1.58),
        r0=0.14, segs=lod.cyl_segs, bevel_caps=0.005, mat_idx=mi["steel_304l"],
    )
    for rx_w, rz_w in ((-0.62, 1.52), (-0.62, 1.62), (-0.56, 1.52), (-0.56, 1.62)):
        geo.add_cylinder_between(
            bm_cab, (rx_w, 0.45, rz_w), (rx_w, 0.53, rz_w),
            r0=0.022, segs=lod.small_cyl_segs, mat_idx=mi["brass"],
        )
    geo.add_catenary_hose(
        bm_cab, (-0.53, 0.50, 1.56), (-0.36, 0.46, 2.55),
        sag=0.12, radius=0.016, segs_length=lod.hose_len_segs, segs_radial=6,
        mat_hose_idx=mi["rubber_hose"], mat_fitting_idx=mi["brass"],
    )

    # Batería de gas Ar/He (X in [-1.46, -0.62], Y in [+0.32, +1.02], Z = 0.30..1.92)
    geo.add_beveled_box(
        bm_cab, (-1.04, 0.67, 0.36), (0.84, 0.68, 0.12),
        bevel_width=0.006, bevel_segments=1, mat_idx=mi["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_cab, (-1.42, 0.67, 0.88), (0.06, 0.66, 0.96),
        bevel_width=0.004, bevel_segments=1, mat_idx=mi["caution_yellow"],
    )
    # 2 botellas de alta presión (Ø 0.24 m x 1.48 m, X in [-1.34, -1.10] -> >= 60 mm de devanadora)
    for gy in (0.50, 0.84):
        geo.add_cylinder_between(
            bm_cab, (-1.22, gy, 0.42), (-1.22, gy, 1.72),
            r0=0.12, segs=lod.cyl_segs, bevel_caps=0.020, mat_idx=mi["structural_steel"],
        )
        geo.add_cylinder_between(
            bm_cab, (-1.22, gy, 1.72), (-1.22, gy, 1.84),
            r0=0.042, r1=0.024, segs=lod.small_cyl_segs, mat_idx=mi["brass"],
        )
        geo.add_cylinder_between(
            bm_cab, (-1.22, gy, 1.84), (-1.22, gy, 1.92),
            r0=0.022, segs=lod.small_cyl_segs, mat_idx=mi["brass"],
        )
        # Caudalímetro y manómetros dobles
        geo.add_cylinder_between(
            bm_cab, (-1.18, gy + 0.04, 1.84), (-1.12, gy + 0.08, 1.88),
            r0=0.026, segs=lod.small_cyl_segs, mat_idx=mi["brass"],
        )
        geo.add_catenary_hose(
            bm_cab, (-1.18, gy, 1.82), (-1.16, 0.18, 1.84),
            sag=0.08, radius=0.012, segs_length=lod.hose_len_segs, segs_radial=6,
            mat_hose_idx=mi["rubber_hose"], mat_fitting_idx=mi["brass"],
        )

    geo.finish_bmesh_to_object(
        "MCH_07_Cabinet_Gas_WireFeeder", bm_cab, mat_list, coll, parent=root,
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
        build_mch07("CINEMA")
        blend_out = Path(config_paths.get_machinery_blend_path(ASSET_ID, FAMILY))
        blend_out.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_out))
        print(f"[{ASSET_ID}] Saved Perfil B .blend -> {blend_out}")

    if prof in ("WEBGL", "BOTH"):
        build_mch07("WEBGL")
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
