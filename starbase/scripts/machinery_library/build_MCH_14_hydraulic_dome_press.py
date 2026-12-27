#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_14_hydraulic_dome_press.py
====================================
Generador paramétrico 100% original en Python/BMesh para Blender 5.1.2:
  MCH_14_hydraulic_dome_press — Prensa hidráulica gigante de 4 columnas
  para embutición profunda de gajos de domo 304L (W3_domos_prensas).

Envolvente exacta: 6.60 m (X) x 5.40 m (Y) x 8.75 m (Z), base en Z = 0.000 m,
origen (0, 0, 0), rig CTRL_Empty (CTRL_HydraulicRam_Z, CTRL_AuxCylinders_Z,
CTRL_SafetyGate). Soporta --profile CINEMA|WEBGL|BOTH.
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

ASSET_ID = "MCH_14_hydraulic_dome_press"
FAMILY = "W3"


@dataclass(frozen=True)
class LODParams:
    profile: str
    col_segs: int
    cyl_segs: int
    small_cyl_segs: int
    hose_len_segs: int
    hose_rad_segs: int
    bevel_segs: int
    bolt_ring_count: int
    die_nx: int
    die_ny: int
    drag_pitch: float


def _get_lod(profile: str) -> LODParams:
    if profile.upper() == "WEBGL":
        return LODParams(
            profile="WEBGL",
            col_segs=12,
            cyl_segs=10,
            small_cyl_segs=6,
            hose_len_segs=8,
            hose_rad_segs=5,
            bevel_segs=1,
            bolt_ring_count=4,
            die_nx=10,
            die_ny=6,
            drag_pitch=0.30,
        )
    return LODParams(
        profile="CINEMA",
        col_segs=24,
        cyl_segs=16,
        small_cyl_segs=10,
        hose_len_segs=12,
        hose_rad_segs=7,
        bevel_segs=1,
        bolt_ring_count=8,
        die_nx=18,
        die_ny=12,
        drag_pitch=0.19,
    )


def _offset_bm(bm: bmesh.types.BMesh, offset: Tuple[float, float, float]) -> None:
    ox, oy, oz = offset
    if abs(ox) < 1e-9 and abs(oy) < 1e-9 and abs(oz) < 1e-9:
        return
    for v in bm.verts:
        v.co.x += ox
        v.co.y += oy
        v.co.z += oz


def _add_limit_loc_z(
    obj: bpy.types.Object,
    pivot: Tuple[float, float, float],
    dz_min: float,
    dz_max: float,
) -> None:
    px, py, pz = pivot
    con = obj.constraints.new(type="LIMIT_LOCATION")
    con.owner_space = "LOCAL"
    con.use_min_x = True
    con.use_max_x = True
    con.min_x = float(px)
    con.max_x = float(px)
    con.use_min_y = True
    con.use_max_y = True
    con.min_y = float(py)
    con.max_y = float(py)
    con.use_min_z = True
    con.use_max_z = True
    con.min_z = float(pz + dz_min)
    con.max_z = float(pz + dz_max)


def _dome_gore_surface_z(x: float, y: float, r_dom: float = 4.45, rise: float = 1.80) -> float:
    """Perfil elipsoidal cóncavo/convexo suave para troquel de gajo de domo."""
    r2 = (x * x + y * y) / (r_dom * r_dom)
    val = max(0.0, 1.0 - min(0.92, r2))
    return rise * (1.0 - math.sqrt(val))


def _add_watertight_curved_slab(
    bm: bmesh.types.BMesh,
    x_span: Tuple[float, float],
    y_span: Tuple[float, float],
    nx: int,
    ny: int,
    z_bot_fn,
    z_top_fn,
    mat_idx: int,
) -> List[bmesh.types.BMFace]:
    """Construye un sólido curvo cerrado estanco entre z_bot_fn(x,y) y z_top_fn(x,y)."""
    x0, x1 = x_span
    y0, y1 = y_span
    top_grid: List[List[bmesh.types.BMVert]] = []
    bot_grid: List[List[bmesh.types.BMVert]] = []

    for ix in range(nx + 1):
        tx = ix / nx
        x = x0 + (x1 - x0) * tx
        row_t: List[bmesh.types.BMVert] = []
        row_b: List[bmesh.types.BMVert] = []
        for iy in range(ny + 1):
            ty = iy / ny
            y = y0 + (y1 - y0) * ty
            zb = float(z_bot_fn(x, y))
            zt = float(z_top_fn(x, y))
            if zt <= zb + 0.004:
                zt = zb + 0.004
            row_b.append(bm.verts.new((x, y, zb)))
            row_t.append(bm.verts.new((x, y, zt)))
        bot_grid.append(row_b)
        top_grid.append(row_t)

    faces: List[bmesh.types.BMFace] = []
    for ix in range(nx):
        for iy in range(ny):
            faces.append(
                bm.faces.new(
                    (
                        top_grid[ix][iy],
                        top_grid[ix + 1][iy],
                        top_grid[ix + 1][iy + 1],
                        top_grid[ix][iy + 1],
                    )
                )
            )
            faces.append(
                bm.faces.new(
                    (
                        bot_grid[ix][iy + 1],
                        bot_grid[ix + 1][iy + 1],
                        bot_grid[ix + 1][iy],
                        bot_grid[ix][iy],
                    )
                )
            )

    # Paredes laterales cerradas
    for ix in range(nx):
        faces.append(
            bm.faces.new(
                (bot_grid[ix][0], bot_grid[ix + 1][0], top_grid[ix + 1][0], top_grid[ix][0])
            )
        )
        faces.append(
            bm.faces.new(
                (top_grid[ix][ny], top_grid[ix + 1][ny], bot_grid[ix + 1][ny], bot_grid[ix][ny])
            )
        )
    for iy in range(ny):
        faces.append(
            bm.faces.new(
                (top_grid[0][iy], top_grid[0][iy + 1], bot_grid[0][iy + 1], bot_grid[0][iy])
            )
        )
        faces.append(
            bm.faces.new(
                (bot_grid[nx][iy], bot_grid[nx][iy + 1], top_grid[nx][iy + 1], top_grid[nx][iy])
            )
        )

    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True
    return faces


def _build_materials(profile: str) -> Tuple[List[bpy.types.Material], Dict[str, int]]:
    mats_dict = pbr.build_machinery_materials(profile=profile)
    press_blue = pbr.make_industrial_paint_mat(
        "MCH_Mat_Press_Blue",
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
        ("press_blue", press_blue),                       # 0
        ("caution_yellow", mats_dict["caution_yellow"]),  # 1
        ("chrome_rod", mats_dict["chrome_rod"]),          # 2
        ("structural_steel", mats_dict["structural_steel"]),  # 3
        ("cast_iron", mats_dict["cast_iron"]),            # 4
        ("steel_304l", mats_dict["steel_304l"]),          # 5
        ("brass", mats_dict["brass"]),                    # 6
        ("rubber_hose", mats_dict["rubber_hose"]),        # 7
        ("galvanized", mats_dict["galvanized"]),          # 8
        ("steel_mesh_woven", mats_dict["steel_mesh_woven"]),  # 9
        ("hazard_stripes", mats_dict["hazard_stripes"]),  # 10
        ("safety_sign", mats_dict["safety_sign"]),        # 11
        ("wll_plate", mats_dict["wll_plate"]),            # 12
        ("hmi_screen", mats_dict["hmi_screen"]),          # 13
        ("led_green", mats_dict["led_green"]),            # 14
        ("led_amber", mats_dict["led_amber"]),            # 15
        ("safety_red", mats_dict["safety_red"]),          # 16
    ]
    mat_list = [m for _, m in ordered]
    idx_map = {k: i for i, (k, _) in enumerate(ordered)}
    return mat_list, idx_map


def build_mch14(profile: str = "CINEMA") -> bpy.types.Object:
    lod = _get_lod(profile)
    geo.setup_metric_scene(clear_scene=True)
    coll, root = geo.create_asset_hierarchy(ASSET_ID, clear_existing=False)
    mat_list, mi = _build_materials(lod.profile)

    col_xy = ((2.45, 1.85), (-2.45, 1.85), (-2.45, -1.85), (2.45, -1.85))
    aux_xy = ((1.65, 1.15), (-1.65, 1.15), (-1.65, -1.15), (1.65, -1.15))

    # ==========================================================================
    # 1. BANCADA INFERIOR, BOLSTER, COJÍN HIDRÁULICO Y TROQUEL HEMBRA + GAJO 304L
    # ==========================================================================
    bm_bed = bmesh.new()

    # 8 zapatas de anclaje en Z = 0.000..0.10 m dentro de [-3.30, +3.30] x [-2.70, +2.70]
    pad_coords = [
        (-3.05, -2.44), (-1.20, -2.44), (1.20, -2.44), (3.05, -2.44),
        (-3.05, 2.44), (-1.20, 2.44), (1.20, 2.44), (3.05, 2.44),
    ]
    for px, py in pad_coords:
        geo.add_beveled_box(
            bm_bed, (px, py, 0.05), (0.50, 0.50, 0.10), bevel_width=0.01,
            bevel_segments=lod.bevel_segs, mat_idx=mi["cast_iron"],
        )
        for bx in (-0.17, 0.17):
            for by in (-0.17, 0.17):
                geo.add_hex_bolt(
                    bm_bed, (px + bx, py + by, 0.10), normal=(0, 0, 1),
                    bolt_radius=0.028, head_height=0.032, with_washer=False, mat_idx=mi["galvanized"],
                )

    # Plinto de bancada inferior con nicho de escalera en flanco -X (Y in [-1.08, 0.00])
    geo.add_beveled_box(
        bm_bed, (0.14, 0.0, 0.15), (5.52, 4.60, 0.14), bevel_width=0.012,
        bevel_segments=lod.bevel_segs, mat_idx=mi["cast_iron"],
    )
    geo.add_beveled_box(
        bm_bed, (-2.76, -1.69, 0.15), (0.28, 1.22, 0.14), bevel_width=0.01,
        bevel_segments=lod.bevel_segs, mat_idx=mi["cast_iron"],
    )
    geo.add_beveled_box(
        bm_bed, (-2.76, 1.15, 0.15), (0.28, 2.30, 0.14), bevel_width=0.01,
        bevel_segments=lod.bevel_segs, mat_idx=mi["cast_iron"],
    )
    # Bastidor lateral -X partido en dos alas (dejando libre Y in [-1.08, 0.00] para la escalera)
    geo.add_beveled_box(
        bm_bed, (-1.86, 0.0, 0.70), (1.52, 4.56, 0.96), bevel_width=0.016,
        bevel_segments=lod.bevel_segs, mat_idx=mi["press_blue"],
    )
    geo.add_beveled_box(
        bm_bed, (-2.76, -1.68, 0.70), (0.28, 1.20, 0.96), bevel_width=0.014,
        bevel_segments=lod.bevel_segs, mat_idx=mi["press_blue"],
    )
    geo.add_beveled_box(
        bm_bed, (-2.76, 1.14, 0.70), (0.28, 2.28, 0.96), bevel_width=0.014,
        bevel_segments=lod.bevel_segs, mat_idx=mi["press_blue"],
    )
    # Bastidor lateral +X completo y frente/fondo
    geo.add_beveled_box(
        bm_bed, (2.00, 0.0, 0.70), (1.80, 4.56, 0.96), bevel_width=0.016,
        bevel_segments=lod.bevel_segs, mat_idx=mi["press_blue"],
    )
    for sy in (-1.75, 1.75):
        geo.add_beveled_box(
            bm_bed, (0.0, sy, 0.70), (2.22, 1.06, 0.96), bevel_width=0.016,
            bevel_segments=lod.bevel_segs, mat_idx=mi["press_blue"],
        )

    # Nervaduras exteriores en perfil I alrededor de la bancada (Z = 0.22..1.16)
    for rx in (-2.55, -1.65, -0.82, 0.0, 0.82, 1.65, 2.55):
        for sy in (-2.30, 2.30):
            geo.add_structural_beam(
                bm_bed, (rx, sy, 0.22), (rx, sy, 1.16), profile="I",
                height=0.18, width=0.12, bevel_width=0.002, mat_idx=mi["press_blue"],
            )
    for ry in (-1.65, -0.55, 0.55, 1.65):
        geo.add_structural_beam(
            bm_bed, (2.92, ry, 0.22), (2.92, ry, 1.16), profile="I",
            height=0.18, width=0.12, roll_deg=90.0, bevel_width=0.002, mat_idx=mi["press_blue"],
        )
    for ry in (-1.65, 0.55, 1.65):
        geo.add_structural_beam(
            bm_bed, (-2.92, ry, 0.22), (-2.92, ry, 1.16), profile="I",
            height=0.18, width=0.12, roll_deg=90.0, bevel_width=0.002, mat_idx=mi["press_blue"],
        )

    # Tapas de registro laterales apernadas (evitando nicho de escalera en -X)
    hatch_specs = [
        (-2.91, -1.68), (-2.91, 1.14),
        (2.91, -1.10), (2.91, 1.10),
    ]
    for sx, ry in hatch_specs:
        geo.add_beveled_box(
            bm_bed, (sx, ry, 0.68), (0.04, 0.72, 0.52), bevel_width=0.006,
            bevel_segments=1, mat_idx=mi["cast_iron"],
        )
        if lod.profile == "CINEMA":
            sgn = -1.0 if sx < 0 else 1.0
            for bz in (-0.20, 0.20):
                for by in (-0.28, 0.0, 0.28):
                    geo.add_hex_bolt(
                        bm_bed, (sx + sgn * 0.02, ry + by, 0.68 + bz), normal=(sgn, 0, 0),
                        bolt_radius=0.014, head_height=0.015, with_washer=False, mat_idx=mi["galvanized"],
                    )

    # Banco de cojín hidráulico inferior (4 cilindros + placa + 16 pines de transferencia)
    geo.add_beveled_box(
        bm_bed, (0.0, 0.0, 0.96), (1.90, 1.70, 0.14), bevel_width=0.01,
        bevel_segments=1, mat_idx=mi["structural_steel"],
    )
    for cx in (-0.58, 0.58):
        for cy in (-0.48, 0.48):
            geo.add_hydraulic_cylinder(
                bm_bed, (cx, cy, 0.24), (cx, cy, 0.94),
                bore_radius=0.20, rod_radius=0.12, barrel_ratio=0.65,
                add_ports=True, add_clevis=False, segs=lod.cyl_segs,
                mat_barrel_idx=mi["cast_iron"], mat_rod_idx=mi["chrome_rod"],
                mat_collar_idx=mi["structural_steel"], mat_brass_idx=mi["brass"],
            )
    for px in (-1.05, -0.35, 0.35, 1.05):
        for py in (-0.75, -0.25, 0.25, 0.75):
            geo.add_cylinder_between(
                bm_bed, (px, py, 1.02), (px, py, 1.48),
                r0=0.028, segs=lod.small_cyl_segs, mat_idx=mi["chrome_rod"],
            )

    # Bolster mecanizado (Z = 1.18..1.40) con listones en T
    geo.add_beveled_box(
        bm_bed, (0.0, 0.0, 1.29), (4.60, 3.60, 0.22), bevel_width=0.012,
        bevel_segments=lod.bevel_segs, mat_idx=mi["structural_steel"],
    )
    for ty in (-1.50, -1.00, -0.50, 0.0, 0.50, 1.00, 1.50):
        geo.add_beveled_box(
            bm_bed, (0.0, ty, 1.41), (4.40, 0.08, 0.025), bevel_width=0.004,
            bevel_segments=1, mat_idx=mi["cast_iron"],
        )

    # Anillo pisador (blankholder) y matriz hembra cóncava maciza estanca (Z = 1.42..2.02)
    geo.add_beveled_box(
        bm_bed, (0.0, 0.0, 1.48), (3.45, 2.50, 0.14), bevel_width=0.01,
        bevel_segments=lod.bevel_segs, mat_idx=mi["cast_iron"],
    )
    # 4 postes guía de troquel en esquinas del bolster
    for gx in (-1.85, 1.85):
        for gy in (-1.35, 1.35):
            geo.add_cylinder_between(
                bm_bed, (gx, gy, 1.40), (gx, gy, 2.38),
                r0=0.075, segs=lod.cyl_segs, bevel_caps=0.008, mat_idx=mi["chrome_rod"],
            )

    _add_watertight_curved_slab(
        bm_bed,
        x_span=(-1.55, 1.55),
        y_span=(-1.10, 1.10),
        nx=lod.die_nx,
        ny=lod.die_ny,
        z_bot_fn=lambda x, y: 1.54,
        z_top_fn=lambda x, y: 1.72 + _dome_gore_surface_z(x, y, r_dom=4.20, rise=1.45),
        mat_idx=mi["cast_iron"],
    )

    # Chapa gajo de domo 304L conformada (sólido cerrado estanco sobre la matriz)
    _add_watertight_curved_slab(
        bm_bed,
        x_span=(-1.32, 1.32),
        y_span=(-0.92, 0.92),
        nx=lod.die_nx,
        ny=lod.die_ny,
        z_bot_fn=lambda x, y: 1.735 + _dome_gore_surface_z(x, y, r_dom=4.20, rise=1.45),
        z_top_fn=lambda x, y: 1.758 + _dome_gore_surface_z(x, y, r_dom=4.20, rise=1.45),
        mat_idx=mi["steel_304l"],
    )

    # Postes fijos de cortina fotoeléctrica de seguridad (Z = 0.00..2.45) en frente y fondo
    for lx in (-2.18, 2.18):
        for ly in (-2.58, 2.58):
            geo.add_beveled_box(
                bm_bed, (lx, ly, 0.03), (0.24, 0.24, 0.06), bevel_width=0.005,
                bevel_segments=1, mat_idx=mi["cast_iron"],
            )
            geo.add_beveled_box(
                bm_bed, (lx, ly, 1.24), (0.12, 0.12, 2.36), bevel_width=0.008,
                bevel_segments=1, mat_idx=mi["caution_yellow"],
            )
            geo.add_beveled_box(
                bm_bed, (lx, ly + (0.065 if ly < 0 else -0.065), 1.32), (0.05, 0.02, 2.00),
                bevel_width=0.003, bevel_segments=1, mat_idx=mi["cast_iron"],
            )

    # Guías verticales en perfil C para puertas deslizantes hasta la corona (Z = 1.18..6.58 m)
    for gx, roll_ang in ((-1.965, 90.0), (1.965, -90.0)):
        for gy in (-2.38, 2.38):
            geo.add_structural_beam(
                bm_bed, (gx, gy, 1.18), (gx, gy, 6.58), profile="C",
                height=0.13, width=0.10, web_t=0.012, flange_t=0.012,
                roll_deg=roll_ang, bevel_width=0.002, mat_idx=mi["structural_steel"],
            )
            # Escuadra inferior a la bancada (Z = 1.18..1.28)
            geo.add_beveled_box(
                bm_bed, (gx, gy + (0.06 if gy < 0 else -0.06), 1.22), (0.12, 0.14, 0.10),
                bevel_width=0.004, bevel_segments=1, mat_idx=mi["cast_iron"],
            )

    geo.finish_bmesh_to_object(
        "MCH_14_BaseBed_Bolster_Die", bm_bed, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 2. 4 COLUMNAS TIRANTES CROMADAS, TUERCAS PARTIDAS Y FUELLES
    # ==========================================================================
    bm_cols = bmesh.new()
    for cx, cy in col_xy:
        # Columna principal cromada (Z = 1.18..8.12)
        geo.add_cylinder_between(
            bm_cols, (cx, cy, 1.18), (cx, cy, 8.12),
            r0=0.32, segs=lod.col_segs, bevel_caps=0.012, mat_idx=mi["chrome_rod"],
        )
        # Tuercas partidas de precarga inferior (Z=1.25) y superior (Z=7.80)
        for nz in (1.26, 7.78):
            geo.add_flanged_bolt_ring(
                bm_cols, (cx, cy, nz), normal=(0, 0, 1),
                flange_od=0.90, flange_id=0.64, flange_thick=0.18,
                pcd=0.77, bolt_count=lod.bolt_ring_count if lod.profile == "CINEMA" else 4, bolt_radius=0.024,
                add_nuts=False, segs_ring=lod.col_segs,
                mat_flange_idx=mi["structural_steel"], mat_bolt_idx=mi["galvanized"],
            )
        # Fuelles protectores inferiores (3 anillos apilados)
        for k in range(3):
            bz0 = 1.38 + k * 0.11
            geo.add_cylinder_between(
                bm_cols, (cx, cy, bz0), (cx, cy, bz0 + 0.105),
                r0=0.37, r1=0.34, segs=lod.cyl_segs, mat_idx=mi["rubber_hose"],
            )

    geo.finish_bmesh_to_object(
        "MCH_14_TieColumns_And_LockNuts", bm_cols, mat_list, coll, parent=root,
        uv_mode="CYL", uv_scale=0.5, sharp_angle_deg=38.0,
    )

    # ==========================================================================
    # 3. CORONA SUPERIOR, CILINDRO MAESTRO, HPU EN CUBIERTA, BARANDILLA Y ESCALERA
    # ==========================================================================
    bm_crown = bmesh.new()

    # Cajón principal de la corona (Z = 6.58..7.63 m) con nicho en flanco -X (Y in [-1.08, 0.00])
    geo.add_beveled_box(
        bm_crown, (0.33, 0.0, 7.105), (5.90, 5.36, 1.05), bevel_width=0.018,
        bevel_segments=lod.bevel_segs, mat_idx=mi["press_blue"],
    )
    geo.add_beveled_box(
        bm_crown, (-2.95, -1.88, 7.105), (0.658, 1.60, 1.05), bevel_width=0.016,
        bevel_segments=lod.bevel_segs, mat_idx=mi["press_blue"],
    )
    geo.add_beveled_box(
        bm_crown, (-2.95, 1.34, 7.105), (0.658, 2.68, 1.05), bevel_width=0.016,
        bevel_segments=lod.bevel_segs, mat_idx=mi["press_blue"],
    )
    # Cartelas verticales en perfil I que alcanzan exactamente +-3.30 x +-2.70 (6.60 x 5.40 m)
    for rx in (-2.75, -1.65, -0.55, 0.55, 1.65, 2.75):
        for sy in (-2.61, 2.61):
            geo.add_structural_beam(
                bm_crown, (rx, sy, 6.58), (rx, sy, 7.63), profile="I",
                height=0.18, width=0.14, bevel_width=0.002, mat_idx=mi["press_blue"],
            )
    for ry in (-1.95, -0.65, 0.65, 1.95):
        geo.add_structural_beam(
            bm_crown, (3.21, ry, 6.58), (3.21, ry, 7.63), profile="I",
            height=0.18, width=0.14, roll_deg=90.0, bevel_width=0.002, mat_idx=mi["press_blue"],
        )
    for ry in (-1.95, -1.28, 0.22, 1.95):
        geo.add_structural_beam(
            bm_crown, (-3.21, ry, 6.58), (-3.21, ry, 7.63), profile="I",
            height=0.18, width=0.14, roll_deg=90.0, bevel_width=0.002, mat_idx=mi["press_blue"],
        )

    # 4 orejetas de izado en corona
    for lx in (-2.95, 2.95):
        for ly in (-2.35, 2.35):
            geo.add_beveled_box(
                bm_crown, (lx, ly, 7.72), (0.14, 0.24, 0.18), bevel_width=0.008,
                bevel_segments=1, mat_idx=mi["structural_steel"],
            )

    # Cilindro maestro central (Z = 6.45..8.72 m)
    geo.add_cylinder_between(
        bm_crown, (0.0, 0.0, 6.45), (0.0, 0.0, 8.54),
        r0=0.72, segs=lod.col_segs, bevel_caps=0.015, mat_idx=mi["press_blue"],
    )
    geo.add_flanged_bolt_ring(
        bm_crown, (0.0, 0.0, 8.58), normal=(0, 0, 1),
        flange_od=1.68, flange_id=0.40, flange_thick=0.11,
        pcd=1.46, bolt_count=12 if lod.profile == "CINEMA" else 8,
        bolt_radius=0.028, add_nuts=False, segs_ring=lod.col_segs,
        mat_flange_idx=mi["cast_iron"], mat_bolt_idx=mi["galvanized"],
    )
    geo.add_beveled_box(
        bm_crown, (0.0, 0.0, 8.68), (0.52, 0.44, 0.10), bevel_width=0.008,
        bevel_segments=1, mat_idx=mi["structural_steel"],
    )

    # 4 camisas fijas de cilindros auxiliares alargadas dentro de corona (Z = 5.12..7.55)
    # Garantiza >= 0.48 m de solape con vástago en carrera máxima -1.35 m
    for ax, ay in aux_xy:
        geo.add_cylinder_between(
            bm_crown, (ax, ay, 5.18), (ax, ay, 7.55),
            r0=0.175, segs=lod.cyl_segs, bevel_caps=0.008, mat_idx=mi["press_blue"],
        )
        geo.add_cylinder_between(
            bm_crown, (ax, ay, 5.12), (ax, ay, 5.22),
            r0=0.205, segs=lod.cyl_segs, bevel_caps=0.006, mat_idx=mi["structural_steel"],
        )
        # Puertos SAE en latón
        geo.add_cylinder_between(
            bm_crown, (ax, ay, 6.32), (ax + (0.24 if ax > 0 else -0.24), ay, 6.32),
            r0=0.035, segs=6, mat_idx=mi["brass"],
        )

    # Skid HPU compacto en cubierta superior derecha (Z = 7.63..8.72, X in [1.05..2.92])
    # Depósito hidráulico
    geo.add_beveled_box(
        bm_crown, (2.15, 0.70, 8.05), (1.35, 1.75, 0.80), bevel_width=0.015,
        bevel_segments=lod.bevel_segs, mat_idx=mi["structural_steel"],
    )
    # Mirilla y filtros de retorno
    geo.add_beveled_box(
        bm_crown, (1.46, 0.70, 8.05), (0.04, 0.12, 0.46), bevel_width=0.003,
        bevel_segments=1, mat_idx=mi["hmi_screen"],
    )
    geo.add_cylinder_between(
        bm_crown, (1.85, 1.25, 8.45), (1.85, 1.25, 8.68),
        r0=0.10, segs=lod.small_cyl_segs, mat_idx=mi["cast_iron"],
    )
    # 2 motobombas eléctricas de pistones axiales
    for my in (-0.65, -1.35):
        geo.add_cylinder_between(
            bm_crown, (1.55, my, 7.90), (2.35, my, 7.90),
            r0=0.21, segs=lod.cyl_segs, bevel_caps=0.01, mat_idx=mi["press_blue"],
        )
        geo.add_cylinder_between(
            bm_crown, (2.35, my, 7.90), (2.72, my, 7.90),
            r0=0.15, segs=lod.small_cyl_segs, bevel_caps=0.008, mat_idx=mi["cast_iron"],
        )
    # 4 acumuladores hidroneumáticos rojos (Z = 7.65..8.70)
    for idx_a, ay_acc in enumerate((-1.80, -1.42, -1.04, -0.66)):
        geo.add_cylinder_between(
            bm_crown, (2.82, ay_acc, 7.66), (2.82, ay_acc, 8.66),
            r0=0.135, segs=lod.cyl_segs, bevel_caps=0.025, mat_idx=mi["safety_red"],
        )
        geo.add_cylinder_between(
            bm_crown, (2.82, ay_acc, 8.66), (2.82, ay_acc, 8.71),
            r0=0.04, segs=6, mat_idx=mi["brass"],
        )
    # Bloque distribuidor lógico + tuberías y mangueras en catenaria en corona
    geo.add_beveled_box(
        bm_crown, (1.35, -0.55, 7.88), (0.55, 0.72, 0.44), bevel_width=0.008,
        bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    for hy in (-0.75, -0.35):
        geo.add_catenary_hose(
            bm_crown, (1.10, hy, 7.95), (0.68, hy * 0.4, 8.38),
            sag=0.16, radius=0.028, segs_length=lod.hose_len_segs, segs_radial=lod.hose_rad_segs,
            mat_hose_idx=mi["rubber_hose"], mat_fitting_idx=mi["brass"],
        )
    # Bajantes hidráulicos por columna (+X, +Y) hasta bancada
    for px in (2.82, 2.94):
        geo.add_cylinder_between(
            bm_crown, (px, 1.55, 0.85), (px, 1.55, 7.85),
            r0=0.032, segs=lod.small_cyl_segs, mat_idx=mi["galvanized"],
        )
    geo.add_catenary_hose(
        bm_crown, (2.82, 1.55, 0.85), (1.05, 0.55, 0.65),
        sag=0.18, radius=0.026, segs_length=lod.hose_len_segs, segs_radial=lod.hose_rad_segs,
        mat_hose_idx=mi["rubber_hose"], mat_fitting_idx=mi["brass"],
    )

    # Pasarela de servicio en Z = 7.628 m + Barandilla OSHA 1.10 m -> Z_max = 8.750 m exacto!
    # Rodea el nicho de escalera en (-2.66, -0.86..-0.22) con acceso despejado
    guard_pts = [
        (-2.66, -0.22, 7.628),
        (-2.66, -0.04, 7.628),
        (-3.22, -0.04, 7.628),
        (-3.22, 2.62, 7.628),
        (3.22, 2.62, 7.628),
        (3.22, -2.62, 7.628),
        (-3.22, -2.62, 7.628),
        (-3.22, -1.04, 7.628),
        (-2.66, -1.04, 7.628),
        (-2.66, -0.86, 7.628),
    ]
    geo.add_guardrail(
        bm_crown, guard_pts, height=1.10, post_spacing=1.35, rail_radius=0.022,
        kickplate_height=0.12, closed_loop=False,
        mat_rail_idx=mi["caution_yellow"], mat_kick_idx=mi["hazard_stripes"],
    )
    # Plataforma puente de desembarco superior y barra de puerta abatible (Z = 7.628 m)
    geo.add_beveled_box(
        bm_crown, (-2.687, -0.54, 7.594), (0.134, 0.56, 0.068), bevel_width=0.004,
        bevel_segments=1, mat_idx=mi["structural_steel"],
    )
    geo.add_cylinder_between(
        bm_crown, (-2.66, -0.85, 8.70), (-2.66, -0.23, 8.70),
        r0=0.018, segs=8, mat_idx=mi["caution_yellow"],
    )

    # Escalera vertical enjaulada en nicho -X (X = -2.78, Y = -0.54, jaula X >= -3.273 m)
    geo.add_caged_ladder(
        bm_crown, p_bottom=(-2.78, -0.54, 0.0), height=7.628,
        facing=(-1.0, 0.0, 0.0), width=0.44,
        rung_spacing=0.30 if lod.profile == "CINEMA" else 0.45,
        cage_start_z=2.20, cage_radius=0.26,
        mat_rail_idx=mi["caution_yellow"], mat_cage_idx=mi["caution_yellow"],
    )
    # Soportes de anclaje entre escalera y pared del nicho (X = -2.62..-2.75)
    for sz_br in (0.68, 7.10):
        for sy_br in (-0.76, -0.32):
            geo.add_beveled_box(
                bm_crown, (-2.685, sy_br, sz_br), (0.13, 0.05, 0.06), bevel_width=0.003,
                bevel_segments=1, mat_idx=mi["structural_steel"],
            )

    # Consola HMI bimanual de operador en (+2.85, -2.28, 0.00) dentro de [-3.30,+3.30]x[-2.70,+2.70]
    geo.add_beveled_box(
        bm_crown, (2.85, -2.28, 0.04), (0.48, 0.42, 0.08), bevel_width=0.008,
        bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    geo.add_cylinder_between(
        bm_crown, (2.85, -2.28, 0.08), (2.85, -2.28, 1.05),
        r0=0.055, segs=lod.small_cyl_segs, mat_idx=mi["structural_steel"],
    )
    geo.add_beveled_box(
        bm_crown, (2.85, -2.28, 1.12), (0.66, 0.36, 0.16), rot_euler=(0.35, 0.0, 0.0),
        bevel_width=0.01, bevel_segments=1, mat_idx=mi["press_blue"],
    )
    # 2 pulsadores bimanuales + seta E-Stop + pantalla HMI
    for bx in (2.63, 3.07):
        geo.add_cylinder_between(
            bm_crown, (bx, -2.35, 1.18), (bx, -2.38, 1.24),
            r0=0.032, segs=10, mat_idx=mi["caution_yellow"],
        )
    geo.add_cylinder_between(
        bm_crown, (2.85, -2.36, 1.18), (2.85, -2.39, 1.25),
        r0=0.030, segs=10, mat_idx=mi["safety_red"],
    )
    geo.add_beveled_box(
        bm_crown, (2.85, -2.18, 1.38), (0.42, 0.10, 0.28), rot_euler=(0.28, 0.0, 0.0),
        bevel_width=0.006, bevel_segments=1, mat_idx=mi["structural_steel"],
    )
    geo.add_beveled_box(
        bm_crown, (2.85, -2.23, 1.38), (0.34, 0.02, 0.21), rot_euler=(0.28, 0.0, 0.0),
        bevel_width=0.002, bevel_segments=1, mat_idx=mi["hmi_screen"],
    )
    # Baliza luminosa tricolor sobre consola (collar separador 4 mm -> 0 aristas no-manifold)
    geo.add_cylinder_between(
        bm_crown, (3.08, -2.14, 1.20), (3.08, -2.14, 1.735),
        r0=0.014, segs=8, mat_idx=mi["chrome_rod"],
    )
    geo.add_cylinder_between(
        bm_crown, (3.08, -2.14, 1.580), (3.08, -2.14, 1.656),
        r0=0.032, segs=10, mat_idx=mi["led_green"],
    )
    geo.add_cylinder_between(
        bm_crown, (3.08, -2.14, 1.658), (3.08, -2.14, 1.662),
        r0=0.033, segs=10, mat_idx=mi["cast_iron"],
    )
    geo.add_cylinder_between(
        bm_crown, (3.08, -2.14, 1.664), (3.08, -2.14, 1.742),
        r0=0.032, segs=10, mat_idx=mi["led_amber"],
    )

    # Placas WLL y advertencia en frente de corona y bancada
    geo.add_beveled_box(
        bm_crown, (0.0, -2.69, 7.12), (1.35, 0.02, 0.42), bevel_width=0.004,
        bevel_segments=1, mat_idx=mi["wll_plate"],
    )
    geo.add_beveled_box(
        bm_crown, (-1.45, -2.69, 7.12), (0.58, 0.02, 0.36), bevel_width=0.004,
        bevel_segments=1, mat_idx=mi["safety_sign"],
    )

    geo.finish_bmesh_to_object(
        "MCH_14_CrownHead_HPU_Ladder_HMI", bm_crown, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 4. CTRL_HydraulicRam_Z (Carro móvil, guías, vástago maestro, macho y drag chain)
    # ==========================================================================
    ram_pivot = (0.0, 0.0, 4.40)
    ctrl_ram = geo.create_ctrl_empty(
        "CTRL_HydraulicRam_Z", location=ram_pivot, coll=coll, parent=root,
        display_type="ARROWS", size=0.55,
    )
    _add_limit_loc_z(ctrl_ram, ram_pivot, -1.35, 0.0)

    bm_ram = bmesh.new()
    # Cuerpo cajón amarillo del carro móvil (Z_world = 3.87..4.93)
    geo.add_beveled_box(
        bm_ram, (0.0, 0.0, 4.40), (4.56, 3.76, 1.06), bevel_width=0.02,
        bevel_segments=lod.bevel_segs, mat_idx=mi["caution_yellow"],
    )
    # 4 extensiones esquineras y casquillos de bronce en columnas
    for cx, cy in col_xy:
        geo.add_beveled_box(
            bm_ram, (cx * 0.90, cy * 0.90, 4.40), (0.98, 0.98, 1.02), bevel_width=0.015,
            bevel_segments=lod.bevel_segs, mat_idx=mi["caution_yellow"],
        )
        for gz in (3.85, 4.95):
            geo.add_flanged_bolt_ring(
                bm_ram, (cx, cy, gz), normal=(0, 0, 1),
                flange_od=0.86, flange_id=0.65, flange_thick=0.11,
                pcd=0.76, bolt_count=6 if lod.profile == "CINEMA" else 4, bolt_radius=0.018,
                add_nuts=False, segs_ring=lod.cyl_segs,
                mat_flange_idx=mi["brass"], mat_bolt_idx=mi["galvanized"],
            )

    # Vástago cromado largo del cilindro maestro (Z_world = 4.93..8.15 -> >=0.35 m dentro en -1.35 m)
    geo.add_cylinder_between(
        bm_ram, (0.0, 0.0, 4.93), (0.0, 0.0, 8.15),
        r0=0.44, segs=lod.col_segs, bevel_caps=0.01, mat_idx=mi["chrome_rod"],
    )
    geo.add_flanged_bolt_ring(
        bm_ram, (0.0, 0.0, 4.97), normal=(0, 0, 1),
        flange_od=1.18, flange_id=0.88, flange_thick=0.09,
        pcd=1.03, bolt_count=lod.bolt_ring_count, bolt_radius=0.022,
        add_nuts=False, segs_ring=lod.cyl_segs,
        mat_flange_idx=mi["structural_steel"], mat_bolt_idx=mi["galvanized"],
    )

    # Placa porta-punzón y macho convexo curvo 2:1 estanco (Z_world = 3.22..3.87)
    geo.add_beveled_box(
        bm_ram, (0.0, 0.0, 3.80), (3.45, 2.50, 0.14), bevel_width=0.01,
        bevel_segments=1, mat_idx=mi["structural_steel"],
    )
    _add_watertight_curved_slab(
        bm_ram,
        x_span=(-1.42, 1.42),
        y_span=(-1.00, 1.00),
        nx=lod.die_nx,
        ny=lod.die_ny,
        z_bot_fn=lambda x, y: 3.16 + _dome_gore_surface_z(x, y, r_dom=4.20, rise=1.45),
        z_top_fn=lambda x, y: 3.74,
        mat_idx=mi["cast_iron"],
    )

    # Cadena portacables articulada (Drag Chain) en lateral +X
    geo.add_drag_chain(
        bm_ram,
        [(2.30, 1.25, 4.40), (2.78, 1.25, 4.40), (2.92, 1.25, 5.15), (2.92, 1.25, 6.50)],
        width=0.16, height=0.075, link_pitch=lod.drag_pitch,
        up_hint=(-1.0, 0.0, 0.0), mat_body_idx=mi["cast_iron"], mat_pin_idx=mi["galvanized"],
    )

    # Franjas de peligro en frente y trasera del carro móvil
    for sy in (-1.89, 1.89):
        geo.add_beveled_box(
            bm_ram, (0.0, sy, 3.98), (4.20, 0.02, 0.18), bevel_width=0.003,
            bevel_segments=1, mat_idx=mi["hazard_stripes"],
        )

    _offset_bm(bm_ram, (-ram_pivot[0], -ram_pivot[1], -ram_pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_14_Ram_Slide_MaleDie", bm_ram, mat_list, coll, parent=ctrl_ram,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 5. CTRL_AuxCylinders_Z (4 vástagos rápidos cromados + bridas clevis)
    # ==========================================================================
    aux_pivot = (0.0, 0.0, 4.40)
    ctrl_aux = geo.create_ctrl_empty(
        "CTRL_AuxCylinders_Z", location=aux_pivot, coll=coll, parent=root,
        display_type="ARROWS", size=0.45,
    )
    _add_limit_loc_z(ctrl_aux, aux_pivot, -1.35, 0.0)

    bm_aux = bmesh.new()
    for ax, ay in aux_xy:
        geo.add_cylinder_between(
            bm_aux, (ax, ay, 4.93), (ax, ay, 6.95),
            r0=0.105, segs=lod.cyl_segs, bevel_caps=0.008, mat_idx=mi["chrome_rod"],
        )
        geo.add_flanged_bolt_ring(
            bm_aux, (ax, ay, 4.96), normal=(0, 0, 1),
            flange_od=0.34, flange_id=0.21, flange_thick=0.06,
            pcd=0.28, bolt_count=4, bolt_radius=0.014,
            add_nuts=False, segs_ring=lod.small_cyl_segs,
            mat_flange_idx=mi["structural_steel"], mat_bolt_idx=mi["galvanized"],
        )

    _offset_bm(bm_aux, (-aux_pivot[0], -aux_pivot[1], -aux_pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_14_AuxCylinder_Rods", bm_aux, mat_list, coll, parent=ctrl_aux,
        uv_mode="CYL", uv_scale=0.5, sharp_angle_deg=38.0,
    )

    # ==========================================================================
    # 6. CTRL_SafetyGate (Puertas deslizantes frontal y trasera con malla y franjas)
    # ==========================================================================
    gate_pivot = (0.0, 0.0, 1.35)
    ctrl_gate = geo.create_ctrl_empty(
        "CTRL_SafetyGate", location=gate_pivot, coll=coll, parent=root,
        display_type="ARROWS", size=0.45,
    )
    _add_limit_loc_z(ctrl_gate, gate_pivot, 0.0, 2.20)

    bm_gate = bmesh.new()
    for sy in (-2.38, 2.38):
        # Bastidor de puerta (Z_world = 1.42..3.32)
        geo.add_beveled_box(
            bm_gate, (0.0, sy, 1.50), (3.85, 0.08, 0.16), bevel_width=0.006,
            bevel_segments=1, mat_idx=mi["hazard_stripes"],
        )
        geo.add_beveled_box(
            bm_gate, (0.0, sy, 3.28), (3.85, 0.08, 0.12), bevel_width=0.006,
            bevel_segments=1, mat_idx=mi["caution_yellow"],
        )
        for sx in (-1.88, 0.0, 1.88):
            geo.add_beveled_box(
                bm_gate, (sx, sy, 2.39), (0.08, 0.08, 1.72), bevel_width=0.006,
                bevel_segments=1, mat_idx=mi["caution_yellow"],
            )
        # Paneles de malla metálica tejida + barrotes verticales
        for px in (-0.94, 0.94):
            geo.add_beveled_box(
                bm_gate, (px, sy, 2.39), (1.76, 0.02, 1.56), bevel_width=0.002,
                bevel_segments=1, mat_idx=mi["steel_mesh_woven"],
            )

    _offset_bm(bm_gate, (-gate_pivot[0], -gate_pivot[1], -gate_pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_14_SafetyGates", bm_gate, mat_list, coll, parent=ctrl_gate,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # Asegurar Z = 0.000 m, deduplicar materiales y validar límites
    geo.ground_asset_to_z0(root, tolerance=1e-4)
    pbr.deduplicate_materials()

    bounds = geo.compute_hierarchy_bounds(root)
    print(
        f"[{ASSET_ID}] profile={lod.profile} bounds={bounds['size']} "
        f"min_z={bounds['min'][2]:.4f}"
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
        build_mch14("CINEMA")
        blend_out = Path(config_paths.get_machinery_blend_path(ASSET_ID, FAMILY))
        blend_out.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_out))
        print(f"[{ASSET_ID}] Saved Perfil B .blend -> {blend_out}")

    if prof in ("WEBGL", "BOTH"):
        build_mch14("WEBGL")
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
        )
        print(f"[{ASSET_ID}] Exported Perfil A .glb -> {glb_out}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
