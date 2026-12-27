#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_05_fiber_laser_cutter.py
==================================
Generador paramétrico 100% original en Python/BMesh para Blender 5.1.2:
  MCH_05_fiber_laser_cutter — Pórtico CNC de corte por láser de fibra (clase
  20 kW, mesa de lamas dentadas de 5.20 x 2.05 m para lámina 304L de 1.83 m,
  patín de fuente láser, chiller de doble circuito, consola HMI y cadenas
  portacables) para la familia W1_bobinas_rolado.

Envolvente exacta: 7.50 m (X) x 3.60 m (Y) x 2.80 m (Z), base en Z = 0.000 m,
origen (0, 0, 0), rig CTRL_Empty (CTRL_Gantry_X, CTRL_Carriage_Y,
CTRL_LaserHead_Z, CTRL_DragChain_Flex). Soporta --profile CINEMA|WEBGL|BOTH.
"""

from __future__ import annotations

import argparse
import math
import sys
sys.dont_write_bytecode = True
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import bmesh
import bpy

_THIS_DIR = str(Path(__file__).resolve().parent)
_SCRIPTS_DIR = str(Path(__file__).resolve().parents[1])
for _p in (_SCRIPTS_DIR, _THIS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import config_paths  # noqa: E402
import machinery_geo_utils as geo  # noqa: E402
import machinery_pbr_kit as pbr  # noqa: E402

ASSET_ID = "MCH_05_fiber_laser_cutter"
FAMILY = "W1"


@dataclass(frozen=True)
class LODParams:
    profile: str
    slat_count: int
    slat_teeth: int
    rack_teeth: int
    bellows_pleats_l: int
    bellows_pleats_r: int
    drag_pitch_x: float
    drag_pitch_y: float
    cyl_segs: int
    small_cyl_segs: int
    hose_len_segs: int
    hose_rad_segs: int
    bevel_segs: int
    pinion_teeth: int
    louver_count: int
    bolt_detail: bool


def _get_lod(profile: str) -> LODParams:
    if profile.upper() == "WEBGL":
        return LODParams(
            profile="WEBGL",
            slat_count=20,
            slat_teeth=12,
            rack_teeth=38,
            bellows_pleats_l=12,
            bellows_pleats_r=8,
            drag_pitch_x=0.16,
            drag_pitch_y=0.14,
            cyl_segs=10,
            small_cyl_segs=6,
            hose_len_segs=8,
            hose_rad_segs=5,
            bevel_segs=1,
            pinion_teeth=10,
            louver_count=6,
            bolt_detail=False,
        )
    return LODParams(
        profile="CINEMA",
        slat_count=36,
        slat_teeth=18,
        rack_teeth=96,
        bellows_pleats_l=24,
        bellows_pleats_r=14,
        drag_pitch_x=0.085,
        drag_pitch_y=0.075,
        cyl_segs=20,
        small_cyl_segs=10,
        hose_len_segs=14,
        hose_rad_segs=8,
        bevel_segs=2,
        pinion_teeth=16,
        louver_count=10,
        bolt_detail=True,
    )


def _offset_bm(bm: bmesh.types.BMesh, offset: Tuple[float, float, float]) -> None:
    ox, oy, oz = offset
    if abs(ox) < 1e-9 and abs(oy) < 1e-9 and abs(oz) < 1e-9:
        return
    for v in bm.verts:
        v.co.x += ox
        v.co.y += oy
        v.co.z += oz


def _add_limit_loc(
    obj: bpy.types.Object,
    pivot: Tuple[float, float, float],
    dx: Tuple[float, float] = (0.0, 0.0),
    dy: Tuple[float, float] = (0.0, 0.0),
    dz: Tuple[float, float] = (0.0, 0.0),
) -> None:
    px, py, pz = pivot
    con = obj.constraints.new(type="LIMIT_LOCATION")
    con.owner_space = "LOCAL"
    con.use_min_x = True
    con.use_max_x = True
    con.min_x = float(px + dx[0])
    con.max_x = float(px + dx[1])
    con.use_min_y = True
    con.use_max_y = True
    con.min_y = float(py + dy[0])
    con.max_y = float(py + dy[1])
    con.use_min_z = True
    con.use_max_z = True
    con.min_z = float(pz + dz[0])
    con.max_z = float(pz + dz[1])


def _add_serrated_slat_bar(
    bm: bmesh.types.BMesh,
    x_pos: float,
    y_span: Tuple[float, float],
    z_bot: float,
    z_valley: float,
    z_peak: float,
    thickness: float,
    n_teeth: int,
    mat_idx: int,
) -> None:
    """Construye una lama dentada cerrada en diente de sierra (100% quad-safe estanco)."""
    y0, y1 = y_span
    hx = 0.5 * thickness
    n_pts = 2 * n_teeth + 1
    front_b: List[bmesh.types.BMVert] = []
    front_t: List[bmesh.types.BMVert] = []
    back_b: List[bmesh.types.BMVert] = []
    back_t: List[bmesh.types.BMVert] = []

    for i in range(n_pts):
        y = y0 + (y1 - y0) * (i / (n_pts - 1))
        zt = z_peak if (i % 2 == 1) else z_valley
        front_b.append(bm.verts.new((x_pos - hx, y, z_bot)))
        front_t.append(bm.verts.new((x_pos - hx, y, zt)))
        back_b.append(bm.verts.new((x_pos + hx, y, z_bot)))
        back_t.append(bm.verts.new((x_pos + hx, y, zt)))

    faces: List[bmesh.types.BMFace] = []
    for i in range(n_pts - 1):
        faces.append(bm.faces.new((front_b[i], front_b[i + 1], front_t[i + 1], front_t[i])))
        faces.append(bm.faces.new((back_t[i], back_t[i + 1], back_b[i + 1], back_b[i])))
        faces.append(bm.faces.new((front_t[i], front_t[i + 1], back_t[i + 1], back_t[i])))
        faces.append(bm.faces.new((back_b[i], back_b[i + 1], front_b[i + 1], front_b[i])))

    faces.append(bm.faces.new((back_b[0], front_b[0], front_t[0], back_t[0])))
    faces.append(bm.faces.new((front_b[-1], back_b[-1], back_t[-1], front_t[-1])))

    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = False


def _add_toothed_rack_bar(
    bm: bmesh.types.BMesh,
    x_span: Tuple[float, float],
    y_center: float,
    z_base: float,
    bar_w: float,
    bar_h: float,
    tooth_h: float,
    n_teeth: int,
    mat_idx: int,
) -> None:
    """Construye una cremallera dentada cerrada estanca a lo largo de X."""
    x0, x1 = x_span
    geo.add_beveled_box(
        bm, (0.5 * (x0 + x1), y_center, z_base + 0.5 * bar_h),
        (x1 - x0, bar_w, bar_h), bevel_width=0.002, bevel_segments=1, mat_idx=mat_idx,
    )
    pitch = (x1 - x0) / max(1, n_teeth)
    tw = pitch * 0.45
    for k in range(n_teeth):
        tx = x0 + (k + 0.5) * pitch
        geo.add_beveled_box(
            bm, (tx, y_center, z_base + bar_h + 0.5 * tooth_h),
            (tw, bar_w * 0.92, tooth_h), bevel_width=0.001, bevel_segments=1, mat_idx=mat_idx,
        )


def _add_pleated_bellows_section(
    bm: bmesh.types.BMesh,
    x_span: Tuple[float, float],
    y_center: float,
    z_bot: float,
    width_y: float,
    height_z: float,
    n_pleats: int,
    mat_idx: int,
) -> None:
    """Construye una sección cerrada de fuelle protector de guías lineales en X."""
    x0, x1 = x_span
    hy = 0.5 * width_y
    n_pts = 2 * n_pleats + 1
    l_bot: List[bmesh.types.BMVert] = []
    l_top: List[bmesh.types.BMVert] = []
    r_bot: List[bmesh.types.BMVert] = []
    r_top: List[bmesh.types.BMVert] = []

    for i in range(n_pts):
        x = x0 + (x1 - x0) * (i / (n_pts - 1))
        zt = z_bot + (height_z if (i % 2 == 1) else height_z * 0.62)
        l_bot.append(bm.verts.new((x, y_center - hy, z_bot)))
        l_top.append(bm.verts.new((x, y_center - hy, zt)))
        r_bot.append(bm.verts.new((x, y_center + hy, z_bot)))
        r_top.append(bm.verts.new((x, y_center + hy, zt)))

    faces: List[bmesh.types.BMFace] = []
    for i in range(n_pts - 1):
        faces.append(bm.faces.new((l_bot[i], l_bot[i + 1], l_top[i + 1], l_top[i])))
        faces.append(bm.faces.new((r_top[i], r_top[i + 1], r_bot[i + 1], r_bot[i])))
        faces.append(bm.faces.new((l_top[i], l_top[i + 1], r_top[i + 1], r_top[i])))
        faces.append(bm.faces.new((r_bot[i], r_bot[i + 1], l_bot[i + 1], l_bot[i])))

    faces.append(bm.faces.new((r_bot[0], l_bot[0], l_top[0], r_top[0])))
    faces.append(bm.faces.new((l_bot[-1], r_bot[-1], r_top[-1], l_top[-1])))

    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = False


def _build_materials(profile: str) -> Tuple[List[bpy.types.Material], Dict[str, int]]:
    mats_dict = pbr.build_machinery_materials(profile=profile)
    shield_glass = pbr.make_industrial_glass_mat(
        "MCH_Mat_Laser_Shield_Glass",
        tint_hex="#0C2E1A",
        roughness=0.06,
        profile=profile,
    )
    ordered: List[Tuple[str, bpy.types.Material]] = [
        ("spacex_slate", mats_dict["spacex_slate"]),         # 0
        ("spacex_white", mats_dict["spacex_white"]),         # 1
        ("structural_steel", mats_dict["structural_steel"]), # 2
        ("cast_iron", mats_dict["cast_iron"]),               # 3
        ("chrome_rod", mats_dict["chrome_rod"]),             # 4
        ("galvanized", mats_dict["galvanized"]),             # 5
        ("steel_304l", mats_dict["steel_304l"]),             # 6
        ("copper", mats_dict["copper"]),                     # 7
        ("brass", mats_dict["brass"]),                       # 8
        ("miller_blue", mats_dict["miller_blue"]),           # 9
        ("caution_yellow", mats_dict["caution_yellow"]),     # 10
        ("rubber_hose", mats_dict["rubber_hose"]),           # 11
        ("hazard_stripes", mats_dict["hazard_stripes"]),     # 12
        ("safety_sign", mats_dict["safety_sign"]),           # 13
        ("wll_plate", mats_dict["wll_plate"]),               # 14
        ("hmi_screen", mats_dict["hmi_screen"]),             # 15
        ("led_green", mats_dict["led_green"]),               # 16
        ("led_amber", mats_dict["led_amber"]),               # 17
        ("safety_red", mats_dict["safety_red"]),             # 18
        ("shield_glass", shield_glass),                      # 19
    ]
    mat_list = [m for _, m in ordered]
    idx_map = {k: i for i, (k, _) in enumerate(ordered)}
    return mat_list, idx_map


def build_mch05(profile: str = "CINEMA") -> bpy.types.Object:
    lod = _get_lod(profile)
    geo.setup_metric_scene(clear_scene=True)
    coll, root = geo.create_asset_hierarchy(ASSET_ID, clear_existing=False)
    mat_list, mi = _build_materials(lod.profile)

    # ==========================================================================
    # 1. BANCADA PRINCIPAL, PLÉNUM HUMOS, CAJONES ESCORIA, GUÍAS Y BOLARDOS
    # ==========================================================================
    bm_bed = bmesh.new()

    # 10 zapatas niveladoras con pernos M20 en Z = 0.000..0.14 m
    for px in (-3.55, -2.15, -0.75, 0.65, 1.85):
        for py in (-1.24, 1.24):
            geo.add_cylinder_between(
                bm_bed, (px, py, 0.0), (px, py, 0.045),
                r0=0.12, segs=lod.small_cyl_segs, bevel_caps=0.004, mat_idx=mi["cast_iron"],
            )
            geo.add_cylinder_between(
                bm_bed, (px, py, 0.045), (px, py, 0.14),
                r0=0.025, segs=lod.small_cyl_segs, mat_idx=mi["chrome_rod"],
            )
            if lod.bolt_detail:
                for ba in (0.78, 2.36, 3.93, 5.50):
                    geo.add_hex_bolt(
                        bm_bed, (px + 0.08 * math.cos(ba), py + 0.08 * math.sin(ba), 0.045),
                        normal=(0.0, 0.0, 1.0), bolt_radius=0.011, head_height=0.012,
                        with_washer=False, mat_idx=mi["galvanized"],
                    )

    # Bastidor cajón lateral y testeros de la mesa de corte (X in [-3.72, +2.02], Y in [-1.32, +1.32])
    # Lado +Y cerrado; lado -Y con viga superior (Z=0.44..0.90) y columnas entre los 5 cajones de escoria
    geo.add_beveled_box(
        bm_bed, (-0.85, 1.18, 0.51), (5.74, 0.28, 0.78), bevel_width=0.014,
        bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_bed, (-0.85, -1.18, 0.67), (5.74, 0.28, 0.46), bevel_width=0.014,
        bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_slate"],
    )
    for col_x in (-3.58, -2.50, -1.40, -0.30, 0.80, 1.88):
        geo.add_beveled_box(
            bm_bed, (col_x, -1.18, 0.28), (0.20, 0.28, 0.34), bevel_width=0.008,
            bevel_segments=1, mat_idx=mi["spacex_slate"],
        )
    for sy in (-1.18, 1.18):
        # Rigidizadores en perfil I en 6 estaciones
        for rx in (-3.45, -2.35, -1.25, -0.15, 0.95, 1.85):
            y_rib = sy + (0.155 if sy > 0 else -0.155)
            geo.add_structural_beam(
                bm_bed, (rx, y_rib, 0.14), (rx, y_rib, 0.88),
                profile="I", height=0.11, width=0.08, bevel_width=0.002,
                mat_idx=mi["spacex_slate"],
            )
    # Cabeceros de mesa (-X alcanza X_min = -3.750 m con paragolpes)
    geo.add_beveled_box(
        bm_bed, (-3.58, 0.0, 0.51), (0.28, 2.08, 0.78), bevel_width=0.012,
        bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_bed, (1.88, 0.0, 0.51), (0.28, 2.08, 0.78), bevel_width=0.012,
        bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_bed, (-3.735, 0.0, 0.82), (0.03, 2.64, 0.14), bevel_width=0.003,
        bevel_segments=1, mat_idx=mi["hazard_stripes"],
    )
    # Fondo inferior de cavidad y soportes laterales para lamas
    geo.add_beveled_box(
        bm_bed, (-0.85, 0.0, 0.70), (5.20, 2.12, 0.08), bevel_width=0.006,
        bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    for sy in (-1.01, 1.01):
        geo.add_beveled_box(
            bm_bed, (-0.85, sy, 0.76), (5.20, 0.06, 0.06), bevel_width=0.003,
            bevel_segments=1, mat_idx=mi["structural_steel"],
        )

    # 5 tolvas de extracción zonificada + 5 cajones de escoria en -Y + colector principal en +Y
    hopper_xs = (-3.05, -1.95, -0.85, 0.25, 1.35)
    for hx in hopper_xs:
        # Tolva cónica bajo mesa
        geo.add_cylinder_between(
            bm_bed, (hx, 0.0, 0.22), (hx, 0.0, 0.66),
            r0=0.22, r1=0.45, segs=4, bevel_caps=0.005, mat_idx=mi["cast_iron"],
        )
        # Cajón de escoria extraíble visible en lado operador (-Y, frente en Y = -1.33)
        geo.add_beveled_box(
            bm_bed, (hx, -1.13, 0.27), (0.84, 0.40, 0.25), bevel_width=0.008,
            bevel_segments=1, mat_idx=mi["structural_steel"],
        )
        geo.add_beveled_box(
            bm_bed, (hx, -1.33, 0.27), (0.86, 0.03, 0.26), bevel_width=0.005,
            bevel_segments=1, mat_idx=mi["cast_iron"],
        )
        # Asa cromada y pestillo amarillo de cajón sobresaliendo frente a -Y
        geo.add_cylinder_between(
            bm_bed, (hx - 0.18, -1.365, 0.27), (hx + 0.18, -1.365, 0.27),
            r0=0.012, segs=8, mat_idx=mi["chrome_rod"],
        )
        for sx_h in (hx - 0.18, hx + 0.18):
            geo.add_cylinder_between(
                bm_bed, (sx_h, -1.345, 0.27), (sx_h, -1.365, 0.27),
                r0=0.010, segs=6, mat_idx=mi["chrome_rod"],
            )
        geo.add_beveled_box(
            bm_bed, (hx, -1.35, 0.35), (0.14, 0.025, 0.035), bevel_width=0.002,
            bevel_segments=1, mat_idx=mi["caution_yellow"],
        )
        # Derivación en T hacia colector +Y y actuador neumático de compuerta
        geo.add_cylinder_between(
            bm_bed, (hx, 0.25, 0.42), (hx, 1.54, 0.42),
            r0=0.08, segs=lod.small_cyl_segs, mat_idx=mi["galvanized"],
        )
        geo.add_cylinder_between(
            bm_bed, (hx, 1.36, 0.52), (hx, 1.36, 0.68),
            r0=0.032, segs=8, mat_idx=mi["miller_blue"],
        )

    # Colector principal galvanizado de extracción de humos en +Y (Ø 0.32 m)
    geo.add_cylinder_between(
        bm_bed, (-3.45, 1.54, 0.42), (1.96, 1.54, 0.42),
        r0=0.16, segs=lod.cyl_segs, bevel_caps=0.008, mat_idx=mi["galvanized"],
    )
    geo.add_flanged_bolt_ring(
        bm_bed, (1.98, 1.54, 0.42), normal=(1.0, 0.0, 0.0),
        flange_od=0.46, flange_id=0.30, flange_thick=0.04,
        pcd=0.38, bolt_count=8 if lod.profile == "CINEMA" else 4,
        bolt_radius=0.012, add_nuts=False, segs_ring=lod.cyl_segs,
        mat_flange_idx=mi["cast_iron"], mat_bolt_idx=mi["galvanized"],
    )

    # Guías lineales X rectificadas + cremalleras dentadas en Y = +-1.18 m (Z = 0.90..1.00)
    for sy in (-1.18, 1.18):
        geo.add_beveled_box(
            bm_bed, (-0.85, sy, 0.91), (5.60, 0.14, 0.035), bevel_width=0.004,
            bevel_segments=1, mat_idx=mi["cast_iron"],
        )
        geo.add_beveled_box(
            bm_bed, (-0.85, sy, 0.948), (5.50, 0.044, 0.040), bevel_width=0.004,
            bevel_segments=1, mat_idx=mi["chrome_rod"],
        )
        y_rack = sy + (0.08 if sy > 0 else -0.08)
        _add_toothed_rack_bar(
            bm_bed, (-3.50, 1.80), y_rack, 0.90,
            bar_w=0.036, bar_h=0.025, tooth_h=0.016,
            n_teeth=lod.rack_teeth, mat_idx=mi["structural_steel"],
        )
        # Topes de goma en extremos de guías
        for ex in (-3.62, 1.92):
            geo.add_beveled_box(
                bm_bed, (ex, sy, 0.95), (0.06, 0.08, 0.06), bevel_width=0.004,
                bevel_segments=1, mat_idx=mi["rubber_hose"],
            )
        # Canales estáticos protectores de guías lineales a ambos flancos (sin interferir con testeros Z>=0.98)
        y_in = sy + (-0.105 if sy > 0 else 0.105)
        y_out = sy + (0.115 if sy > 0 else -0.115)
        geo.add_beveled_box(
            bm_bed, (-0.85, y_in, 0.938), (5.34, 0.024, 0.072), bevel_width=0.003,
            bevel_segments=1, mat_idx=mi["spacex_slate"],
        )
        geo.add_beveled_box(
            bm_bed, (-0.85, y_out, 0.935), (5.34, 0.020, 0.066), bevel_width=0.003,
            bevel_segments=1, mat_idx=mi["spacex_slate"],
        )
        for gx_br in (-3.40, -2.55, -1.70, -0.85, 0.00, 0.85, 1.70):
            geo.add_beveled_box(
                bm_bed, (gx_br, y_in, 0.922), (0.06, 0.036, 0.035), bevel_width=0.002,
                bevel_segments=1, mat_idx=mi["cast_iron"],
            )

    # Bandeja lateral +Y para cadena portacables X (Y = +1.32, Z = 0.92..0.96) + tramo estático de fibra
    geo.add_beveled_box(
        bm_bed, (-0.85, 1.32, 0.94), (5.30, 0.18, 0.04), bevel_width=0.004,
        bevel_segments=1, mat_idx=mi["structural_steel"],
    )
    geo.add_cylinder_between(
        bm_bed, (-1.90, 1.32, 0.965), (2.08, 1.32, 0.965),
        r0=0.013, segs=lod.hose_rad_segs, mat_idx=mi["caution_yellow"],
    )

    # 4 bolardos esquineros de cortina fotoeléctrica alcanzando exactamente X=+-3.750, Y=+-1.800
    for bx in (-3.69, 3.69):
        for by in (-1.74, 1.74):
            geo.add_beveled_box(
                bm_bed, (bx, by, 0.02), (0.12, 0.12, 0.04), bevel_width=0.004,
                bevel_segments=1, mat_idx=mi["cast_iron"],
            )
            geo.add_beveled_box(
                bm_bed, (bx, by, 0.12), (0.09, 0.09, 0.16), bevel_width=0.003,
                bevel_segments=1, mat_idx=mi["hazard_stripes"],
            )
            geo.add_beveled_box(
                bm_bed, (bx, by, 0.90), (0.08, 0.08, 1.40), bevel_width=0.005,
                bevel_segments=1, mat_idx=mi["caution_yellow"],
            )
            in_y = 0.042 if by < 0 else -0.042
            geo.add_beveled_box(
                bm_bed, (bx, by + in_y, 0.90), (0.04, 0.015, 1.28), bevel_width=0.002,
                bevel_segments=1, mat_idx=mi["cast_iron"],
            )
            geo.add_cylinder_between(
                bm_bed, (bx, by, 1.60), (bx, by, 1.65),
                r0=0.032, segs=8, mat_idx=mi["led_green"],
            )

    # Placas WLL y advertencia en flanco -Y de bancada
    geo.add_beveled_box(
        bm_bed, (-1.85, -1.33, 0.64), (0.85, 0.02, 0.24), bevel_width=0.003,
        bevel_segments=1, mat_idx=mi["wll_plate"],
    )
    geo.add_beveled_box(
        bm_bed, (0.35, -1.33, 0.64), (0.42, 0.02, 0.26), bevel_width=0.003,
        bevel_segments=1, mat_idx=mi["safety_sign"],
    )

    geo.finish_bmesh_to_object(
        "MCH_05_BedFrame_Plenum_Rails", bm_bed, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 2. LAMAS DENTADAS, CHAPA 304L DE 1.83 m CON CORTES Y MORDAZAS NEUMÁTICAS
    # ==========================================================================
    bm_slats = bmesh.new()

    # Lamas dentadas sacrificiales (cobre anti-salpicaduras + acero alterno)
    x_slat0, x_slat1 = -3.40, 1.70
    for k in range(lod.slat_count):
        sx = x_slat0 + (x_slat1 - x_slat0) * (k / max(1, lod.slat_count - 1))
        m_slat = mi["copper"] if (k % 2 == 0) else mi["structural_steel"]
        _add_serrated_slat_bar(
            bm_slats, sx, y_span=(-1.01, 1.01),
            z_bot=0.78, z_valley=0.920, z_peak=0.955,
            thickness=0.006, n_teeth=lod.slat_teeth, mat_idx=m_slat,
        )

    # Chapa 304L de 1.830 m de ancho (Y in [-0.915, +0.915], Z = 0.955..0.963 m)
    # Sección principal izquierda intacta
    geo.add_beveled_box(
        bm_slats, (-1.95, 0.0, 0.959), (2.40, 1.83, 0.008), bevel_width=0.001,
        bevel_segments=1, mat_idx=mi["steel_304l"],
    )
    # Marco de chapa alrededor de 2 bahías de corte (X in [-0.75, +1.10])
    geo.add_beveled_box(
        bm_slats, (0.175, -0.715, 0.959), (1.85, 0.40, 0.008), bevel_width=0.001,
        bevel_segments=1, mat_idx=mi["steel_304l"],
    )
    geo.add_beveled_box(
        bm_slats, (0.175, 0.715, 0.959), (1.85, 0.40, 0.008), bevel_width=0.001,
        bevel_segments=1, mat_idx=mi["steel_304l"],
    )
    geo.add_beveled_box(
        bm_slats, (-0.12, 0.0, 0.959), (0.20, 1.03, 0.008), bevel_width=0.001,
        bevel_segments=1, mat_idx=mi["steel_304l"],
    )
    geo.add_beveled_box(
        bm_slats, (0.88, 0.0, 0.959), (0.44, 1.03, 0.008), bevel_width=0.001,
        bevel_segments=1, mat_idx=mi["steel_304l"],
    )
    # Pieza recortada inclinada levemente en bahía izquierda (X ~ -0.48, max Z < 0.971 m)
    geo.add_beveled_box(
        bm_slats, (-0.48, 0.0, 0.961), (0.46, 0.62, 0.008), rot_euler=(0.0, 0.012, 0.03),
        bevel_width=0.001, bevel_segments=1, mat_idx=mi["steel_304l"],
    )
    # Contorno en corte activo bajo la boquilla (X = +0.07, Y = 0.0) con kerf ámbar incandescente
    geo.add_beveled_box(
        bm_slats, (0.28, 0.0, 0.959), (0.42, 0.64, 0.008), bevel_width=0.001,
        bevel_segments=1, mat_idx=mi["steel_304l"],
    )
    geo.add_beveled_box(
        bm_slats, (0.07, 0.0, 0.960), (0.010, 0.64, 0.009), bevel_width=0.001,
        bevel_segments=1, mat_idx=mi["led_amber"],
    )

    # 4 mordazas neumáticas laterales de bajo perfil y 6 bloques de bolas transferidoras
    for cx in (-2.90, -1.60, -0.30, 0.90):
        # Cuerpo actuador fuera de zona boquilla (Y <= -1.035, Z_top <= 0.968 < 0.971, sin tocar canal -1.063 ni viga 0.900)
        geo.add_beveled_box(
            bm_slats, (cx, -1.0485, 0.935), (0.12, 0.027, 0.066), bevel_width=0.003,
            bevel_segments=1, mat_idx=mi["caution_yellow"],
        )
        # Brida/dedo cromado de bajo perfil sujetando chapa 0.963 m con Z_top = 0.969 m < 0.971 m
        geo.add_beveled_box(
            bm_slats, (cx, -0.962, 0.963), (0.08, 0.155, 0.012), bevel_width=0.002,
            bevel_segments=1, mat_idx=mi["chrome_rod"],
        )
        geo.add_cylinder_between(
            bm_slats, (cx - 0.06, -1.0485, 0.935), (cx - 0.085, -1.0485, 0.935),
            r0=0.010, segs=6, mat_idx=mi["brass"],
        )
    for bx in (-3.32, 1.62):
        for by in (-0.65, 0.0, 0.65):
            geo.add_beveled_box(
                bm_slats, (bx, by, 0.93), (0.10, 0.10, 0.04), bevel_width=0.003,
                bevel_segments=1, mat_idx=mi["cast_iron"],
            )

    geo.finish_bmesh_to_object(
        "MCH_05_Slats_Sheet304L_Clamps", bm_slats, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 3. PATÍN AUXILIAR: FUENTE LÁSER 20 kW, CHILLER Y CONSOLA CNC HMI
    # ==========================================================================
    bm_aux = bmesh.new()

    # Patín base soldado sobre 6 zapatas en Z = 0.000 m (X in [+2.06, +3.750])
    geo.add_beveled_box(
        bm_aux, (2.90, 0.0, 0.07), (1.66, 3.44, 0.08), bevel_width=0.008,
        bevel_segments=lod.bevel_segs, mat_idx=mi["structural_steel"],
    )
    geo.add_beveled_box(
        bm_aux, (3.735, 0.0, 0.07), (0.03, 3.44, 0.08), bevel_width=0.003,
        bevel_segments=1, mat_idx=mi["hazard_stripes"],
    )
    for px in (2.20, 3.60):
        for py in (-1.52, 0.0, 1.52):
            geo.add_cylinder_between(
                bm_aux, (px, py, 0.0), (px, py, 0.032),
                r0=0.10, segs=lod.small_cyl_segs, mat_idx=mi["cast_iron"],
            )

    # Armario fuente láser de fibra (X in [+2.36, +3.58], Y in [+0.24, +1.58], Z = 0.11..2.28)
    geo.add_beveled_box(
        bm_aux, (2.97, 0.91, 1.195), (1.22, 1.34, 2.17), bevel_width=0.015,
        bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_white"],
    )
    # Zócalo y cantoneras oscuras
    geo.add_beveled_box(
        bm_aux, (2.97, 0.91, 0.16), (1.24, 1.36, 0.10), bevel_width=0.006,
        bevel_segments=1, mat_idx=mi["spacex_slate"],
    )
    # Bahía frontal (-X) con 6 módulos rack de fibra multikW + manillas + LEDs
    geo.add_beveled_box(
        bm_aux, (2.355, 0.91, 1.24), (0.03, 1.06, 1.72), bevel_width=0.005,
        bevel_segments=1, mat_idx=mi["spacex_slate"],
    )
    for km in range(6):
        mz = 0.52 + km * 0.27
        geo.add_beveled_box(
            bm_aux, (2.335, 0.91, mz), (0.035, 0.96, 0.22), bevel_width=0.004,
            bevel_segments=1, mat_idx=mi["cast_iron"],
        )
        for hy_off in (-0.40, 0.40):
            geo.add_cylinder_between(
                bm_aux, (2.315, 0.91 + hy_off, mz - 0.06), (2.315, 0.91 + hy_off, mz + 0.06),
                r0=0.010, segs=8, mat_idx=mi["galvanized"],
            )
        geo.add_cylinder_between(
            bm_aux, (2.312, 0.56, mz + 0.05), (2.318, 0.56, mz + 0.05),
            r0=0.014, segs=8, mat_idx=mi["led_green"] if km < 5 else mi["led_amber"],
        )
    # Seccionador rotativo HV y etiqueta Clase 4 en lateral -Y de fuente
    geo.add_beveled_box(
        bm_aux, (2.75, 0.23, 1.48), (0.16, 0.03, 0.16), bevel_width=0.004,
        bevel_segments=1, mat_idx=mi["caution_yellow"],
    )
    geo.add_cylinder_between(
        bm_aux, (2.75, 0.21, 1.48), (2.75, 0.17, 1.48),
        r0=0.035, segs=8, mat_idx=mi["safety_red"],
    )
    geo.add_beveled_box(
        bm_aux, (3.18, 0.23, 1.48), (0.34, 0.02, 0.24), bevel_width=0.003,
        bevel_segments=1, mat_idx=mi["safety_sign"],
    )

    # Puertas de servicio en cara +X de la fuente láser y del chiller (visibles en vista 3/4 +X,-Y)
    for dy_door in (0.58, 1.24):
        geo.add_beveled_box(
            bm_aux, (3.585, dy_door, 1.18), (0.025, 0.56, 1.72), bevel_width=0.004,
            bevel_segments=1, mat_idx=mi["spacex_slate"],
        )
        geo.add_beveled_box(
            bm_aux, (3.60, dy_door - 0.18, 1.18), (0.025, 0.04, 0.16), bevel_width=0.003,
            bevel_segments=1, mat_idx=mi["chrome_rod"],
        )
    geo.add_beveled_box(
        bm_aux, (3.585, 0.91, 2.08), (0.02, 0.90, 0.14), bevel_width=0.003,
        bevel_segments=1, mat_idx=mi["wll_plate"],
    )
    # Panel lateral +X del chiller con rejillas y placa
    for kl in range(lod.louver_count):
        lz = 0.56 + kl * (1.10 / max(1, lod.louver_count - 1))
        geo.add_beveled_box(
            bm_aux, (3.625, -0.70, lz), (0.03, 0.94, 0.04), rot_euler=(0.0, -0.40, 0.0),
            bevel_width=0.002, bevel_segments=1, mat_idx=mi["cast_iron"],
        )
    geo.add_beveled_box(
        bm_aux, (3.625, -0.70, 1.80), (0.02, 0.42, 0.22), bevel_width=0.003,
        bevel_segments=1, mat_idx=mi["safety_sign"],
    )

    # Caja combinadora superior + mástil sobre patín auxiliar (X=+2.14) + puente aéreo + conductos estáticos
    geo.add_beveled_box(
        bm_aux, (2.82, 1.18, 2.36), (0.56, 0.46, 0.16), bevel_width=0.008,
        bevel_segments=1, mat_idx=mi["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_aux, (2.37, 1.30, 2.48), (0.60, 0.16, 0.08), bevel_width=0.006,
        bevel_segments=1, mat_idx=mi["structural_steel"],
    )
    geo.add_beveled_box(
        bm_aux, (2.14, 1.30, 1.295), (0.12, 0.12, 2.37), bevel_width=0.006,
        bevel_segments=1, mat_idx=mi["structural_steel"],
    )
    # Conductos estáticos de fibra óptica blindada: combinadora -> mástil -> entrada bandeja X
    geo.add_catenary_hose(
        bm_aux, (2.60, 1.28, 2.42), (2.14, 1.30, 2.48),
        sag=0.04, radius=0.014, segs_length=lod.hose_len_segs, segs_radial=lod.hose_rad_segs,
        mat_hose_idx=mi["caution_yellow"], mat_fitting_idx=mi["brass"],
    )
    geo.add_cylinder_between(
        bm_aux, (2.14, 1.30, 0.98), (2.14, 1.30, 2.48),
        r0=0.015, segs=lod.hose_rad_segs, mat_idx=mi["caution_yellow"],
    )
    geo.add_catenary_hose(
        bm_aux, (2.14, 1.30, 0.98), (2.08, 1.32, 0.965),
        sag=0.005, radius=0.014, segs_length=lod.hose_len_segs, segs_radial=lod.hose_rad_segs,
        mat_hose_idx=mi["caution_yellow"], mat_fitting_idx=mi["brass"],
    )
    # Baliza tricolor coronando Z = 2.800 m exacto (separadores 4 mm -> 0 no-manifold)
    geo.add_cylinder_between(
        bm_aux, (2.95, 0.90, 2.28), (2.95, 0.90, 2.52),
        r0=0.018, segs=8, mat_idx=mi["chrome_rod"],
    )
    geo.add_cylinder_between(
        bm_aux, (2.95, 0.90, 2.524), (2.95, 0.90, 2.612),
        r0=0.042, segs=lod.small_cyl_segs, mat_idx=mi["led_green"],
    )
    geo.add_cylinder_between(
        bm_aux, (2.95, 0.90, 2.616), (2.95, 0.90, 2.620),
        r0=0.044, segs=lod.small_cyl_segs, mat_idx=mi["cast_iron"],
    )
    geo.add_cylinder_between(
        bm_aux, (2.95, 0.90, 2.624), (2.95, 0.90, 2.710),
        r0=0.042, segs=lod.small_cyl_segs, mat_idx=mi["led_amber"],
    )
    geo.add_cylinder_between(
        bm_aux, (2.95, 0.90, 2.714), (2.95, 0.90, 2.718),
        r0=0.044, segs=lod.small_cyl_segs, mat_idx=mi["cast_iron"],
    )
    geo.add_cylinder_between(
        bm_aux, (2.95, 0.90, 2.722), (2.95, 0.90, 2.800),
        r0=0.042, segs=lod.small_cyl_segs, mat_idx=mi["safety_red"],
    )

    # Chiller industrial de doble circuito (X in [+2.36, +3.62], Y in [-1.34, -0.06], Z = 0.11..2.02)
    geo.add_beveled_box(
        bm_aux, (2.99, -0.70, 1.065), (1.26, 1.28, 1.91), bevel_width=0.014,
        bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_white"],
    )
    geo.add_beveled_box(
        bm_aux, (2.99, -0.70, 0.16), (1.28, 1.30, 0.10), bevel_width=0.006,
        bevel_segments=1, mat_idx=mi["spacex_slate"],
    )
    # Rejillas de ventilación inclinadas en -Y del chiller
    for kl in range(lod.louver_count):
        lz = 0.56 + kl * (1.10 / max(1, lod.louver_count - 1))
        geo.add_beveled_box(
            bm_aux, (2.99, -1.35, lz), (0.94, 0.03, 0.04), rot_euler=(0.40, 0.0, 0.0),
            bevel_width=0.002, bevel_segments=1, mat_idx=mi["cast_iron"],
        )
    # 2 ventiladores condensadores superiores con rejilla de seguridad
    for fx in (2.70, 3.30):
        geo.add_cylinder_between(
            bm_aux, (fx, -0.70, 2.02), (fx, -0.70, 2.13),
            r0=0.25, segs=lod.cyl_segs, bevel_caps=0.008, mat_idx=mi["spacex_slate"],
        )
        geo.add_cylinder_between(
            bm_aux, (fx, -0.70, 2.09), (fx, -0.70, 2.15),
            r0=0.08, segs=lod.small_cyl_segs, mat_idx=mi["cast_iron"],
        )
        geo.add_cylinder_between(
            bm_aux, (fx, -0.70, 2.14), (fx, -0.70, 2.145),
            r0=0.24, segs=lod.cyl_segs, mat_idx=mi["galvanized"],
        )
    # Colector de agua desionizada, manómetros y termostato en frente -X del chiller
    geo.add_beveled_box(
        bm_aux, (2.34, -0.70, 1.05), (0.06, 0.56, 0.36), bevel_width=0.006,
        bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    for cy_v in (-0.86, -0.54):
        geo.add_cylinder_between(
            bm_aux, (2.31, cy_v, 1.05), (2.25, cy_v, 1.05),
            r0=0.025, segs=8, mat_idx=mi["brass"],
        )
    geo.add_beveled_box(
        bm_aux, (2.35, -0.70, 1.48), (0.04, 0.28, 0.16), bevel_width=0.003,
        bevel_segments=1, mat_idx=mi["hmi_screen"],
    )
    # Mangueras de interconexión chiller <-> fuente láser
    for hy_off, m_h in ((0.0, mi["miller_blue"]), (0.14, mi["rubber_hose"])):
        geo.add_catenary_hose(
            bm_aux, (2.95, -0.06, 0.85 + hy_off), (2.95, 0.24, 0.85 + hy_off),
            sag=0.08, radius=0.020, segs_length=lod.hose_len_segs, segs_radial=lod.hose_rad_segs,
            mat_hose_idx=m_h, mat_fitting_idx=mi["brass"],
        )

    # Consola CNC touchscreen orientable en (X=+2.22, Y=-1.56, Z=0.00..1.58)
    cx_hmi, cy_hmi = 2.22, -1.56
    geo.add_beveled_box(
        bm_aux, (cx_hmi, cy_hmi, 0.04), (0.42, 0.42, 0.08), bevel_width=0.006,
        bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    geo.add_beveled_box(
        bm_aux, (cx_hmi, cy_hmi - 0.215, 0.05), (0.40, 0.02, 0.06), bevel_width=0.002,
        bevel_segments=1, mat_idx=mi["hazard_stripes"],
    )
    geo.add_cylinder_between(
        bm_aux, (cx_hmi, cy_hmi, 0.08), (cx_hmi, cy_hmi, 1.12),
        r0=0.052, segs=lod.small_cyl_segs, mat_idx=mi["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_aux, (cx_hmi, cy_hmi - 0.04, 1.18), (0.58, 0.34, 0.14), rot_euler=(0.30, 0.0, 0.0),
        bevel_width=0.008, bevel_segments=1, mat_idx=mi["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_aux, (cx_hmi, cy_hmi - 0.02, 1.42), (0.56, 0.10, 0.36), rot_euler=(0.24, 0.0, 0.0),
        bevel_width=0.008, bevel_segments=1, mat_idx=mi["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_aux, (cx_hmi, cy_hmi - 0.075, 1.42), (0.46, 0.02, 0.27), rot_euler=(0.24, 0.0, 0.0),
        bevel_width=0.002, bevel_segments=1, mat_idx=mi["hmi_screen"],
    )
    # Volante MPG cromado + botones + E-stop rojo
    geo.add_cylinder_between(
        bm_aux, (cx_hmi - 0.16, cy_hmi - 0.12, 1.24), (cx_hmi - 0.16, cy_hmi - 0.15, 1.28),
        r0=0.042, segs=12, mat_idx=mi["chrome_rod"],
    )
    geo.add_cylinder_between(
        bm_aux, (cx_hmi + 0.02, cy_hmi - 0.12, 1.24), (cx_hmi + 0.02, cy_hmi - 0.15, 1.28),
        r0=0.020, segs=8, mat_idx=mi["led_green"],
    )
    geo.add_cylinder_between(
        bm_aux, (cx_hmi + 0.18, cy_hmi - 0.12, 1.24), (cx_hmi + 0.18, cy_hmi - 0.16, 1.29),
        r0=0.028, segs=10, mat_idx=mi["safety_red"],
    )

    geo.finish_bmesh_to_object(
        "MCH_05_Aux_LaserSource_Chiller_HMI", bm_aux, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 4. CTRL_Gantry_X (PUENTE PÓRTICO, TESTEROS, PIÑONES, RASCADORES Y CADENA Y)
    # ==========================================================================
    gantry_pivot = (-0.35, 0.0, 1.02)
    ctrl_gantry = geo.create_ctrl_empty(
        "CTRL_Gantry_X", location=gantry_pivot, coll=coll, parent=root,
        display_type="ARROWS", size=0.45,
    )
    _add_limit_loc(ctrl_gantry, gantry_pivot, dx=(-2.95, 1.60))

    bm_gantry = bmesh.new()

    # Testeros laterales compactos retrasados en -X (X_world <= -0.135 detrás del faldón X_min=-0.113)
    for sy in (-1.18, 1.18):
        geo.add_beveled_box(
            bm_gantry, (-0.3875, sy, 1.16), (0.445, 0.24, 0.36), bevel_width=0.012,
            bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_slate"],
        )
        # Paragolpes de peligro en extremos del testero (X in [-0.625, -0.145])
        for ex in (-0.615, -0.155):
            geo.add_beveled_box(
                bm_gantry, (ex, sy, 1.12), (0.020, 0.22, 0.12), bevel_width=0.003,
                bevel_segments=1, mat_idx=mi["hazard_stripes"],
            )
        # Rascadores/fuelles compactos montados en testero dentro de [-0.640, -0.135]
        _add_pleated_bellows_section(
            bm_gantry, (-0.640, -0.610), sy, z_bot=0.92,
            width_y=0.14, height_z=0.10, n_pleats=3, mat_idx=mi["cast_iron"],
        )
        _add_pleated_bellows_section(
            bm_gantry, (-0.165, -0.135), sy, z_bot=0.92,
            width_y=0.14, height_z=0.10, n_pleats=3, mat_idx=mi["cast_iron"],
        )
        # Servomotor AC azul y reductor planetario + piñón acoplado a cremallera
        y_drv = sy + (0.08 if sy > 0 else -0.08)
        geo.add_gear_or_sprocket(
            bm_gantry, center=(-0.3875, y_drv, 0.99), axis=(0.0, 1.0, 0.0),
            pitch_radius=0.055, teeth=lod.pinion_teeth, thickness=0.045,
            bore_radius=0.018, hub_radius=0.032, mat_idx=mi["structural_steel"],
        )
        geo.add_cylinder_between(
            bm_gantry, (-0.3875, sy, 1.34), (-0.3875, sy, 1.46),
            r0=0.075, segs=lod.small_cyl_segs, bevel_caps=0.005, mat_idx=mi["cast_iron"],
        )
        geo.add_cylinder_between(
            bm_gantry, (-0.3875, sy, 1.46), (-0.3875, sy, 1.72),
            r0=0.068, segs=lod.small_cyl_segs, bevel_caps=0.006, mat_idx=mi["miller_blue"],
        )

    # Viga puente aeroespacial en voladizo superior (Z = 1.38..1.72 sobre faldón Z <= 1.30)
    geo.add_beveled_box(
        bm_gantry, (-0.25, 0.0, 1.55), (0.46, 2.64, 0.34), bevel_width=0.015,
        bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_white"],
    )
    for sy in (-1.28, 1.28):
        geo.add_beveled_box(
            bm_gantry, (-0.32, sy, 1.34), (0.34, 0.08, 0.24), bevel_width=0.008,
            bevel_segments=1, mat_idx=mi["spacex_slate"],
        )
    # Doble carril lineal Y cromado + cremallera Y en cara +X del puente
    for rz in (1.44, 1.66):
        geo.add_beveled_box(
            bm_gantry, (-0.015, 0.0, rz), (0.032, 2.48, 0.036), bevel_width=0.004,
            bevel_segments=1, mat_idx=mi["chrome_rod"],
        )
    geo.add_beveled_box(
        bm_gantry, (-0.015, 0.0, 1.55), (0.030, 2.46, 0.032), bevel_width=0.002,
        bevel_segments=1, mat_idx=mi["structural_steel"],
    )
    # Bandeja superior de cadena portacables Y sobre puente (Z = 1.72..1.76)
    geo.add_beveled_box(
        bm_gantry, (-0.34, 0.0, 1.74), (0.16, 2.50, 0.04), bevel_width=0.003,
        bevel_segments=1, mat_idx=mi["structural_steel"],
    )
    # Ménsula de soporte en +Y para unión a cadena X
    geo.add_beveled_box(
        bm_gantry, (-0.35, 1.28, 1.24), (0.18, 0.14, 0.08), bevel_width=0.004,
        bevel_segments=1, mat_idx=mi["caution_yellow"],
    )

    # Cadena portacables eje Y + conductos de puente pórtico (solidarios con CTRL_Gantry_X)
    geo.add_drag_chain(
        bm_gantry,
        [
            (-0.34, 1.18, 1.78),
            (-0.34, 0.45, 1.78),
            (-0.34, 0.16, 1.88),
            (-0.34, 0.06, 1.96),
        ],
        width=0.11, height=0.052, link_pitch=lod.drag_pitch_y,
        up_hint=(0.0, 0.0, 1.0), mat_body_idx=mi["cast_iron"], mat_pin_idx=mi["galvanized"],
    )
    geo.add_catenary_hose(
        bm_gantry, (-0.35, 1.28, 1.24), (-0.34, 1.18, 1.78),
        sag=0.03, radius=0.014, segs_length=lod.hose_len_segs, segs_radial=lod.hose_rad_segs,
        mat_hose_idx=mi["caution_yellow"], mat_fitting_idx=mi["brass"],
    )
    geo.add_catenary_hose(
        bm_gantry, (-0.34, 0.06, 1.96), (0.07, 0.0, 1.66),
        sag=0.08, radius=0.014, segs_length=lod.hose_len_segs, segs_radial=lod.hose_rad_segs,
        mat_hose_idx=mi["caution_yellow"], mat_fitting_idx=mi["brass"],
    )
    geo.add_catenary_hose(
        bm_gantry, (-0.34, 0.12, 1.94), (0.07, 0.08, 1.32),
        sag=0.10, radius=0.012, segs_length=lod.hose_len_segs, segs_radial=lod.hose_rad_segs,
        mat_hose_idx=mi["rubber_hose"], mat_fitting_idx=mi["brass"],
    )
    geo.add_catenary_hose(
        bm_gantry, (-0.34, 0.02, 1.94), (0.07, -0.04, 1.48),
        sag=0.09, radius=0.012, segs_length=lod.hose_len_segs, segs_radial=lod.hose_rad_segs,
        mat_hose_idx=mi["miller_blue"], mat_fitting_idx=mi["brass"],
    )

    _offset_bm(bm_gantry, (-gantry_pivot[0], -gantry_pivot[1], -gantry_pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_05_GantryBridge_X", bm_gantry, mat_list, coll, parent=ctrl_gantry,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 5. CTRL_Carriage_Y (CARRO Y, ACTUADOR Z MOTORIZADO Y FALDÓN PROTECTOR OD6+)
    # ==========================================================================
    carriage_local = (0.28, 0.0, 0.53)
    carriage_world = (
        gantry_pivot[0] + carriage_local[0],
        gantry_pivot[1] + carriage_local[1],
        gantry_pivot[2] + carriage_local[2],
    )  # (-0.07, 0.00, 1.55)
    ctrl_carriage = geo.create_ctrl_empty(
        "CTRL_Carriage_Y", location=carriage_local, coll=coll, parent=ctrl_gantry,
        display_type="ARROWS", size=0.40,
    )
    _add_limit_loc(ctrl_carriage, carriage_local, dy=(-1.00, 1.00))

    bm_carr = bmesh.new()

    # Carro Y principal + 4 patines lineales + servomotor Y
    geo.add_beveled_box(
        bm_carr, (0.075, 0.0, 1.55), (0.11, 0.52, 0.36), bevel_width=0.01,
        bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_slate"],
    )
    for by in (-0.18, 0.18):
        for bz in (1.44, 1.66):
            geo.add_beveled_box(
                bm_carr, (0.023, by, bz), (0.042, 0.11, 0.06), bevel_width=0.004,
                bevel_segments=1, mat_idx=mi["cast_iron"],
            )
    geo.add_cylinder_between(
        bm_carr, (0.06, -0.18, 1.73), (0.06, -0.18, 1.94),
        r0=0.055, segs=lod.small_cyl_segs, bevel_caps=0.005, mat_idx=mi["miller_blue"],
    )

    # Columna actuador Z motorizado (X_world in [+0.05, +0.26], Z_world = 1.24..2.46)
    geo.add_beveled_box(
        bm_carr, (0.15, 0.0, 1.76), (0.18, 0.26, 1.04), bevel_width=0.01,
        bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_white"],
    )
    geo.add_beveled_box(
        bm_carr, (0.09, 0.0, 1.76), (0.06, 0.28, 1.06), bevel_width=0.006,
        bevel_segments=1, mat_idx=mi["spacex_slate"],
    )
    # Husillo de bolas Z y doble guía cromada + motor superior Z (Z_world = 2.28..2.46)
    geo.add_cylinder_between(
        bm_carr, (0.19, 0.0, 1.28), (0.19, 0.0, 2.26),
        r0=0.016, segs=lod.small_cyl_segs, mat_idx=mi["chrome_rod"],
    )
    for gy in (-0.08, 0.08):
        geo.add_cylinder_between(
            bm_carr, (0.19, gy, 1.28), (0.19, gy, 2.24),
            r0=0.011, segs=8, mat_idx=mi["chrome_rod"],
        )
    geo.add_cylinder_between(
        bm_carr, (0.15, 0.0, 2.28), (0.15, 0.0, 2.46),
        r0=0.062, segs=lod.small_cyl_segs, bevel_caps=0.006, mat_idx=mi["miller_blue"],
    )
    geo.add_beveled_box(
        bm_carr, (0.15, -0.14, 1.82), (0.12, 0.02, 0.12), bevel_width=0.002,
        bevel_segments=1, mat_idx=mi["safety_sign"],
    )

    # Faldón protector láser OD6+ tintado esmeralda con ventana frontal abierta para visión de boquilla
    for sy_sh in (-0.24, 0.24):
        geo.add_beveled_box(
            bm_carr, (0.07, sy_sh, 1.15), (0.34, 0.016, 0.26), bevel_width=0.002,
            bevel_segments=1, mat_idx=mi["shield_glass"],
        )
        geo.add_beveled_box(
            bm_carr, (0.07, sy_sh, 1.285), (0.36, 0.026, 0.03), bevel_width=0.002,
            bevel_segments=1, mat_idx=mi["spacex_slate"],
        )
    # Visor trasero (+X) y soporte superior del faldón
    geo.add_beveled_box(
        bm_carr, (-0.10, 0.0, 1.15), (0.016, 0.48, 0.26), bevel_width=0.002,
        bevel_segments=1, mat_idx=mi["shield_glass"],
    )
    geo.add_beveled_box(
        bm_carr, (-0.10, 0.0, 1.285), (0.026, 0.50, 0.03), bevel_width=0.002,
        bevel_segments=1, mat_idx=mi["spacex_slate"],
    )

    _offset_bm(bm_carr, (-carriage_world[0], -carriage_world[1], -carriage_world[2]))
    geo.finish_bmesh_to_object(
        "MCH_05_Carriage_Y", bm_carr, mat_list, coll, parent=ctrl_carriage,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 6. CTRL_LaserHead_Z (CABEZAL AUTOENFOCABLE QBH, SENSOR, BOQUILLA COBRE)
    # ==========================================================================
    head_local = (0.14, 0.0, -0.15)
    head_world = (
        carriage_world[0] + head_local[0],
        carriage_world[1] + head_local[1],
        carriage_world[2] + head_local[2],
    )  # (0.07, 0.00, 1.40)
    ctrl_head = geo.create_ctrl_empty(
        "CTRL_LaserHead_Z", location=head_local, coll=coll, parent=ctrl_carriage,
        display_type="ARROWS", size=0.35,
    )
    _add_limit_loc(ctrl_head, head_local, dz=(0.00, 0.30))

    bm_head = bmesh.new()
    hx_w, hy_w = 0.07, 0.0

    # Conector óptico QBH superior y camisa de refrigeración (Z_world = 1.46..1.66)
    geo.add_cylinder_between(
        bm_head, (hx_w, hy_w, 1.56), (hx_w, hy_w, 1.66),
        r0=0.030, segs=lod.cyl_segs, bevel_caps=0.003, mat_idx=mi["caution_yellow"],
    )
    geo.add_cylinder_between(
        bm_head, (hx_w, hy_w, 1.52), (hx_w, hy_w, 1.56),
        r0=0.044, segs=lod.cyl_segs, bevel_caps=0.004, mat_idx=mi["brass"],
    )
    geo.add_cylinder_between(
        bm_head, (hx_w, hy_w, 1.44), (hx_w, hy_w, 1.52),
        r0=0.054, segs=lod.cyl_segs, bevel_caps=0.004, mat_idx=mi["miller_blue"],
    )

    # Cuerpo principal de sensores de autoenfoque y casete de lente protectora (Z = 1.18..1.44)
    geo.add_beveled_box(
        bm_head, (hx_w, hy_w, 1.31), (0.13, 0.13, 0.26), bevel_width=0.008,
        bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_head, (hx_w, hy_w - 0.072, 1.25), (0.08, 0.025, 0.04), bevel_width=0.003,
        bevel_segments=1, mat_idx=mi["galvanized"],
    )
    # Bloque de gas auxiliar N2/O2 con manómetro en +Y del cabezal
    geo.add_beveled_box(
        bm_head, (hx_w, hy_w + 0.08, 1.26), (0.06, 0.05, 0.08), bevel_width=0.003,
        bevel_segments=1, mat_idx=mi["brass"],
    )
    geo.add_cylinder_between(
        bm_head, (hx_w + 0.03, hy_w + 0.08, 1.26), (hx_w + 0.055, hy_w + 0.08, 1.26),
        r0=0.024, segs=10, mat_idx=mi["hmi_screen"],
    )

    # Anillo indicador LED de estado (con collarín separador de 3 mm)
    geo.add_cylinder_between(
        bm_head, (hx_w, hy_w, 1.164), (hx_w, hy_w, 1.178),
        r0=0.050, segs=lod.cyl_segs, mat_idx=mi["led_green"],
    )
    geo.add_cylinder_between(
        bm_head, (hx_w, hy_w, 1.158), (hx_w, hy_w, 1.161),
        r0=0.052, segs=lod.cyl_segs, mat_idx=mi["cast_iron"],
    )
    geo.add_cylinder_between(
        bm_head, (hx_w, hy_w, 1.142), (hx_w, hy_w, 1.155),
        r0=0.048, segs=lod.cyl_segs, mat_idx=mi["led_amber"],
    )

    # Aislador cerámico blanco + boquilla cónica de cobre refrigerada (Z = 0.971..1.140)
    geo.add_cylinder_between(
        bm_head, (hx_w, hy_w, 1.070), (hx_w, hy_w, 1.140),
        r0=0.036, r1=0.044, segs=lod.cyl_segs, bevel_caps=0.003, mat_idx=mi["spacex_white"],
    )
    geo.add_cylinder_between(
        bm_head, (hx_w, hy_w, 0.971), (hx_w, hy_w, 1.070),
        r0=0.011, r1=0.034, segs=lod.cyl_segs, bevel_caps=0.002, mat_idx=mi["copper"],
    )

    _offset_bm(bm_head, (-head_world[0], -head_world[1], -head_world[2]))
    geo.finish_bmesh_to_object(
        "MCH_05_LaserHead_Z", bm_head, mat_list, coll, parent=ctrl_head,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 7. CTRL_DragChain_Flex (ÚNICAMENTE LAZO MÓVIL DE CADENA PORTACABLES X EN Y=+1.32)
    # ==========================================================================
    drag_pivot = (-0.35, 1.30, 1.15)
    ctrl_drag = geo.create_ctrl_empty(
        "CTRL_DragChain_Flex", location=drag_pivot, coll=coll, parent=root,
        display_type="ARROWS", size=0.35,
    )
    _add_limit_loc(ctrl_drag, drag_pivot, dx=(-1.475, 0.800))

    bm_drag = bmesh.new()

    # Lazo móvil de cadena portacables eje X en bandeja +Y (Z_world = 0.98..1.24 m)
    geo.add_drag_chain(
        bm_drag,
        [
            (-1.90, 1.32, 0.98),
            (-0.95, 1.32, 0.98),
            (-0.55, 1.32, 1.11),
            (-0.35, 1.32, 1.24),
        ],
        width=0.14, height=0.062, link_pitch=lod.drag_pitch_x,
        up_hint=(0.0, 0.0, 1.0), mat_body_idx=mi["cast_iron"], mat_pin_idx=mi["galvanized"],
    )

    # Cable blindado amarillo interno al lazo móvil de la cadena portacables X
    geo.add_catenary_hose(
        bm_drag, (-1.90, 1.32, 0.98), (-0.35, 1.32, 1.24),
        sag=0.04, radius=0.013, segs_length=lod.hose_len_segs, segs_radial=lod.hose_rad_segs,
        mat_hose_idx=mi["caution_yellow"], mat_fitting_idx=mi["brass"],
    )

    _offset_bm(bm_drag, (-drag_pivot[0], -drag_pivot[1], -drag_pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_05_DragChains_Conduits", bm_drag, mat_list, coll, parent=ctrl_drag,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # Asegurar Z = 0.000 m, deduplicar materiales y reportar bounds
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
        build_mch05("CINEMA")
        blend_out = Path(config_paths.get_machinery_blend_path(ASSET_ID, FAMILY))
        blend_out.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_out))
        print(f"[{ASSET_ID}] Saved Perfil B .blend -> {blend_out}")

    if prof in ("WEBGL", "BOTH"):
        build_mch05("WEBGL")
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
