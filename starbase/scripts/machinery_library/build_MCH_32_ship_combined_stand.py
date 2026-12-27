#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_32_ship_combined_stand.py
===================================
Constructor paramétrico 100% original en Python/BMesh para Blender 5.1.2 del activo:
  MCH_32_ship_combined_stand — Bastidor Combinado de Transporte y Encendido Estático
  para Starship (STS, W6_pruebas_captura).

Especificaciones geométricas exactas (1:1 métrico Z-up):
- Envolvente en reposo: 10.00 m (X) x 9.80 m (Y) x 3.20 m (Z) (±3%), base en Z = 0.000 m,
  origen (0, 0, 0).
- Interfaz SPMT C2: 2 vigas bolster en Y = ±3.250 m (SP = 6.500 m, L = 8.20 m), patines
  elastoméricos en Z = 1.500..1.550 m, rigidizadores cada 1.40 m, argollas de trincaje.
- Doble anillo I-beam (R = 4.55 m, Z = 1.92..3.20 m) con collarín Ø 9.00 m, 12 columnas H
  cada 30° con placas apernadas y 24 cartelas triangulares, y colector anular GN2/hidráulico.
- 6 mordazas radiales articuladas cada 60° (CTRL_Clamps_6) con cilindros hidráulicos,
  pasadores Ø 0.080 m y mangueras catenarias con racores SAE de latón.
- 8 patas telescópicas (4 exteriores Y = ±4.69 m, 4 interiores Y = ±1.55 m, 100% despejadas
  de los trenes SPMT C2 |Y| ∈ [2.035, 4.465] m) bajo CTRL_ParkingLegs_ExtendZ.
- Pasarela técnica +X, barandilla 1.10 m, puerta abatible (CTRL_AccessPlatform), escalera
  con peldaños tramex y módulo GSE -X con armario NEMA, HMI y baliza LED.
- Soporta --profile CINEMA|WEBGL|BOTH (por defecto BOTH).
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

_THIS_DIR = str(Path(__file__).resolve().parent)
_SCRIPTS_DIR = str(Path(__file__).resolve().parents[1])
for _p in (_SCRIPTS_DIR, _THIS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import config_paths  # noqa: E402
import machinery_geo_utils as geo  # noqa: E402
import machinery_pbr_kit as pbr  # noqa: E402

ASSET_ID = "MCH_32_ship_combined_stand"
FAMILY = "W6"

SP_C2_M = 6.500
HALF_SP_M = 0.5 * SP_C2_M  # 3.250 m
RING_RADIUS_M = 4.550
BOLSTER_LEN_M = 8.200

PIVOT_CLAMPS = (0.0, 0.0, 3.05)
PIVOT_LEGS = (0.0, 0.0, 0.0)
PIVOT_PLATFORM = (4.85, 1.38, 1.98)


@dataclass(frozen=True)
class LODParams:
    profile: str
    ring_segs: int
    cyl_segs: int
    small_cyl_segs: int
    hose_len_segs: int
    hose_rad_segs: int
    bevel_segs: int
    detailed_bolts: bool
    grating_bars: int
    stair_treads: int


def _get_lod(profile: str) -> LODParams:
    if profile.upper() == "WEBGL":
        return LODParams(
            profile="WEBGL",
            ring_segs=24,
            cyl_segs=12,
            small_cyl_segs=8,
            hose_len_segs=8,
            hose_rad_segs=6,
            bevel_segs=1,
            detailed_bolts=False,
            grating_bars=10,
            stair_treads=7,
        )
    return LODParams(
        profile="CINEMA",
        ring_segs=24,
        cyl_segs=20,
        small_cyl_segs=12,
        hose_len_segs=12,
        hose_rad_segs=8,
        bevel_segs=2,
        detailed_bolts=True,
        grating_bars=18,
        stair_treads=9,
    )


def _shift_bm(bm: bmesh.types.BMesh, pivot: Tuple[float, float, float]) -> None:
    ox, oy, oz = pivot
    if abs(ox) < 1e-9 and abs(oy) < 1e-9 and abs(oz) < 1e-9:
        return
    for v in bm.verts:
        v.co.x -= ox
        v.co.y -= oy
        v.co.z -= oz


def _add_wedge_gusset(
    bm: bmesh.types.BMesh,
    origin: Tuple[float, float, float],
    dir_x: Tuple[float, float, float],
    dir_z: Tuple[float, float, float],
    len_x: float,
    len_z: float,
    thickness: float,
    mat_idx: int,
) -> List[bmesh.types.BMFace]:
    """Cartela triangular prismática cerrada y estanca con normales hacia el exterior."""
    o = Vector(origin)
    ux = Vector(dir_x).normalized()
    uz = Vector(dir_z).normalized()
    uy = ux.cross(uz)
    if uy.length < 1e-6:
        return []
    uy.normalize()
    ht = 0.5 * thickness

    p0 = o
    p1 = o + ux * len_x
    p2 = o + uz * len_z

    a0 = bm.verts.new(p0 - uy * ht)
    a1 = bm.verts.new(p1 - uy * ht)
    a2 = bm.verts.new(p2 - uy * ht)
    b0 = bm.verts.new(p0 + uy * ht)
    b1 = bm.verts.new(p1 + uy * ht)
    b2 = bm.verts.new(p2 + uy * ht)

    faces = [
        bm.faces.new((a0, a2, a1)),
        bm.faces.new((b0, b1, b2)),
        bm.faces.new((a0, a1, b1, b0)),
        bm.faces.new((a1, a2, b2, b1)),
        bm.faces.new((a2, a0, b0, b2)),
    ]
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = False
    return faces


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


def _build_materials(profile: str) -> Tuple[List[bpy.types.Material], Dict[str, int]]:
    mats_dict = pbr.build_machinery_materials(profile=profile)
    ordered: List[Tuple[str, bpy.types.Material]] = [
        ("spacex_slate", mats_dict["spacex_slate"]),          # 0
        ("spacex_white", mats_dict["spacex_white"]),          # 1
        ("structural_steel", mats_dict["structural_steel"]),  # 2
        ("cast_iron", mats_dict["cast_iron"]),                # 3
        ("steel_304l", mats_dict["steel_304l"]),              # 4
        ("chrome_rod", mats_dict["chrome_rod"]),              # 5
        ("galvanized", mats_dict["galvanized"]),              # 6
        ("brass", mats_dict["brass"]),                        # 7
        ("rubber_tire", mats_dict["rubber_tire"]),            # 8
        ("rubber_hose", mats_dict["rubber_hose"]),            # 9
        ("caution_yellow", mats_dict["caution_yellow"]),      # 10
        ("safety_red", mats_dict["safety_red"]),              # 11
        ("hazard_stripes", mats_dict["hazard_stripes"]),      # 12
        ("safety_sign", mats_dict["safety_sign"]),            # 13
        ("wll_plate", mats_dict["wll_plate"]),                # 14
        ("hmi_screen", mats_dict["hmi_screen"]),              # 15
        ("led_green", mats_dict["led_green"]),                # 16
        ("led_amber", mats_dict["led_amber"]),                # 17
    ]
    mat_list = [m for _, m in ordered]
    idx_map = {k: i for i, (k, _) in enumerate(ordered)}
    return mat_list, idx_map


def _build_bolsters_and_crossframe(
    bm: bmesh.types.BMesh, lod: LODParams, mi: Dict[str, int]
) -> None:
    """Construye las vigas bolster SPMT C2 (SP = 6.500 m), traviesas, patines y argollas."""
    # 2 vigas longitudinales bolster en Y = +-3.250 m, X in [-4.10, +4.10] m
    for sgn_y in (-1.0, 1.0):
        yc = sgn_y * HALF_SP_M

        # Patines elastoméricos inferiores (Z = 1.500..1.550 m) segmentados bajo ejes SPMT
        for seg_i in range(6):
            x_pad = -3.40 + seg_i * 1.36
            geo.add_beveled_box(
                bm,
                center=(x_pad, yc, 1.525),
                dims=(1.22, 0.58, 0.050),
                bevel_width=0.006,
                bevel_segments=1,
                mat_idx=mi["rubber_tire"],
            )

        # Ala inferior y superior + alma central doble (sección cajón reforzada Z = 1.550..1.920 m)
        geo.add_beveled_box(
            bm,
            center=(0.0, yc, 1.570),
            dims=(BOLSTER_LEN_M, 0.56, 0.040),
            bevel_width=0.005,
            bevel_segments=lod.bevel_segs,
            mat_idx=mi["spacex_slate"],
        )
        geo.add_beveled_box(
            bm,
            center=(0.0, yc, 1.900),
            dims=(BOLSTER_LEN_M, 0.54, 0.040),
            bevel_width=0.005,
            bevel_segments=lod.bevel_segs,
            mat_idx=mi["spacex_slate"],
        )
        for wy in (-0.15, 0.15):
            geo.add_beveled_box(
                bm,
                center=(0.0, yc + wy, 1.735),
                dims=(BOLSTER_LEN_M - 0.06, 0.045, 0.290),
                bevel_width=0.004,
                bevel_segments=1,
                mat_idx=mi["structural_steel"],
            )

        # Rigidizadores verticales cada 1.40 m (paso Scheuerle) + placas de extremo
        stiff_xs = (-4.06, -3.50, -2.10, -0.70, 0.70, 2.10, 3.50, 4.06)
        for sx in stiff_xs:
            for side_y in (-0.21, 0.21):
                geo.add_beveled_box(
                    bm,
                    center=(sx, yc + side_y, 1.735),
                    dims=(0.036, 0.11, 0.290),
                    bevel_width=0.003,
                    bevel_segments=1,
                    mat_idx=mi["structural_steel"],
                )
            if abs(sx) > 4.0:
                # Placa de empalme frontal con 4 pernos hexagonales y banda de peligro
                geo.add_beveled_box(
                    bm,
                    center=(sx + (0.03 if sx > 0 else -0.03), yc, 1.735),
                    dims=(0.035, 0.52, 0.34),
                    bevel_width=0.004,
                    bevel_segments=1,
                    mat_idx=mi["cast_iron"],
                )
                geo.add_beveled_box(
                    bm,
                    center=(sx + (0.052 if sx > 0 else -0.052), yc, 1.735),
                    dims=(0.014, 0.46, 0.12),
                    bevel_width=0.002,
                    bevel_segments=1,
                    mat_idx=mi["hazard_stripes"],
                )
                if lod.detailed_bolts:
                    nx_dir = 1.0 if sx > 0 else -1.0
                    for bz in (1.62, 1.85):
                        for by in (-0.18, 0.18):
                            geo.add_hex_bolt(
                                bm,
                                (sx + nx_dir * 0.048, yc + by, bz),
                                normal=(nx_dir, 0.0, 0.0),
                                bolt_radius=0.015,
                                head_height=0.018,
                                with_washer=True,
                                mat_idx=mi["galvanized"],
                            )

        # 4 argollas de trincaje forjadas por bolster (8 en total)
        for lx in (-3.15, -1.05, 1.05, 3.15):
            ly_out = yc + sgn_y * 0.295
            geo.add_beveled_box(
                bm,
                center=(lx, ly_out, 1.66),
                dims=(0.14, 0.06, 0.12),
                bevel_width=0.004,
                bevel_segments=1,
                mat_idx=mi["cast_iron"],
            )
            geo.add_cylinder_between(
                bm,
                (lx - 0.05, ly_out + sgn_y * 0.045, 1.64),
                (lx + 0.05, ly_out + sgn_y * 0.045, 1.64),
                r0=0.018,
                segs=lod.small_cyl_segs,
                bevel_caps=0.003,
                mat_idx=mi["caution_yellow"],
            )

        # Placas WLL y de seguridad en cara exterior de cada bolster
        geo.add_beveled_box(
            bm,
            center=(0.0, yc + sgn_y * 0.275, 1.74),
            dims=(0.64, 0.016, 0.20),
            bevel_width=0.002,
            bevel_segments=1,
            mat_idx=mi["wll_plate"],
        )
        geo.add_beveled_box(
            bm,
            center=(1.40 * sgn_y, yc + sgn_y * 0.275, 1.74),
            dims=(0.42, 0.016, 0.18),
            bevel_width=0.002,
            bevel_segments=1,
            mat_idx=mi["safety_sign"],
        )

    # 2 traviesas transversales en X = +-3.85 m uniendo ambas vigas bolster
    for sx in (-3.85, 3.85):
        geo.add_structural_beam(
            bm,
            (sx, -3.12, 1.735),
            (sx, 3.12, 1.735),
            profile="I",
            height=0.30,
            width=0.22,
            web_t=0.018,
            flange_t=0.024,
            bevel_width=0.002,
            mat_idx=mi["spacex_slate"],
        )

    # 4 ménsulas silla de transferencia entre vigas bolster (Y=+-3.25) y anillo inferior (R=4.55)
    # En R=4.55, Y=+-3.25 -> X = +-sqrt(4.55^2 - 3.25^2) = +-3.184 m
    x_ring_bolster = math.sqrt(RING_RADIUS_M * RING_RADIUS_M - HALF_SP_M * HALF_SP_M)
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            bx = sx * x_ring_bolster
            by = sy * HALF_SP_M
            geo.add_beveled_box(
                bm,
                center=(bx, by, 1.93),
                dims=(0.48, 0.48, 0.14),
                bevel_width=0.008,
                bevel_segments=lod.bevel_segs,
                mat_idx=mi["cast_iron"],
            )
            # Riostra diagonal desde traviesa hacia el anillo inferior
            geo.add_structural_beam(
                bm,
                (sx * 3.85, sy * 2.25, 1.76),
                (sx * 3.92, sy * 2.32, 2.02),
                profile="H",
                height=0.20,
                width=0.18,
                web_t=0.014,
                flange_t=0.020,
                bevel_width=0.002,
                mat_idx=mi["structural_steel"],
            )


def _build_double_ring_and_columns(
    bm: bmesh.types.BMesh, lod: LODParams, mi: Dict[str, int]
) -> None:
    """Construye el doble anillo I-beam R=4.55 m, collarín Ø 9.00 m, 12 columnas H y colector."""
    # Anillo inferior (Z = 1.92..2.22 -> eje Z = 2.07) y anillo superior (Z = 2.90..3.18 -> eje Z = 3.04)
    n_seg = lod.ring_segs
    for k in range(n_seg):
        a0 = (2.0 * math.pi * k) / n_seg
        a1 = (2.0 * math.pi * (k + 1)) / n_seg
        p0_xy = (RING_RADIUS_M * math.cos(a0), RING_RADIUS_M * math.sin(a0))
        p1_xy = (RING_RADIUS_M * math.cos(a1), RING_RADIUS_M * math.sin(a1))

        geo.add_structural_beam(
            bm,
            (p0_xy[0], p0_xy[1], 2.07),
            (p1_xy[0], p1_xy[1], 2.07),
            profile="I",
            height=0.30,
            width=0.28,
            web_t=0.020,
            flange_t=0.028,
            bevel_width=0.002,
            mat_idx=mi["spacex_slate"],
        )
        geo.add_structural_beam(
            bm,
            (p0_xy[0], p0_xy[1], 3.04),
            (p1_xy[0], p1_xy[1], 3.04),
            profile="I",
            height=0.28,
            width=0.28,
            web_t=0.020,
            flange_t=0.026,
            bevel_width=0.002,
            mat_idx=mi["spacex_white"],
        )

    # Collarín superior mecanizado Ø 9.00 m (R_in=4.42, R_out=4.58) y asiento elastomérico en Z=3.200 m
    geo._add_hollow_ring_solid(
        bm,
        Vector((0.0, 0.0, 3.175)),
        Vector((0.0, 0.0, 1.0)),
        outer_r=4.60,
        inner_r=4.42,
        thickness=0.028,
        segs=max(36, n_seg * 2),
        mat_idx=mi["steel_304l"],
    )
    geo._add_hollow_ring_solid(
        bm,
        Vector((0.0, 0.0, 3.195)),
        Vector((0.0, 0.0, 1.0)),
        outer_r=4.55,
        inner_r=4.45,
        thickness=0.012,
        segs=max(36, n_seg * 2),
        mat_idx=mi["rubber_tire"],
    )

    # 12 columnas verticales H cada 30° (Z = 2.22..2.90) + placas base/capitel + 24 cartelas
    for k in range(12):
        ang = math.radians(k * 30.0)
        ca, sa = math.cos(ang), math.sin(ang)
        cx, cy = RING_RADIUS_M * ca, RING_RADIUS_M * sa
        geo.add_structural_beam(
            bm,
            (cx, cy, 2.22),
            (cx, cy, 2.90),
            profile="H",
            height=0.26,
            width=0.26,
            web_t=0.018,
            flange_t=0.024,
            roll_deg=k * 30.0,
            bevel_width=0.002,
            mat_idx=mi["structural_steel"],
        )
        # Placas base y capitel
        for z_pl in (2.225, 2.895):
            geo.add_beveled_box(
                bm,
                center=(cx, cy, z_pl),
                dims=(0.32, 0.32, 0.028),
                rot_euler=(0.0, 0.0, ang),
                bevel_width=0.003,
                bevel_segments=1,
                mat_idx=mi["cast_iron"],
            )
            if lod.detailed_bolts:
                z_dir = 1.0 if z_pl < 2.5 else -1.0
                for dx_b in (-0.12, 0.12):
                    for dy_b in (-0.12, 0.12):
                        bx = cx + dx_b * ca - dy_b * sa
                        by = cy + dx_b * sa + dy_b * ca
                        geo.add_hex_bolt(
                            bm,
                            (bx, by, z_pl + z_dir * 0.014),
                            normal=(0.0, 0.0, z_dir),
                            bolt_radius=0.014,
                            head_height=0.016,
                            with_washer=True,
                            mat_idx=mi["galvanized"],
                        )

        # Pletinas exteriores de empalme apernadas en ambos anillos cada 30°
        for z_ring_web in (2.07, 3.04):
            geo.add_beveled_box(
                bm,
                center=(4.69 * ca, 4.69 * sa, z_ring_web),
                dims=(0.032, 0.28, 0.20),
                rot_euler=(0.0, 0.0, ang),
                bevel_width=0.003,
                bevel_segments=1,
                mat_idx=mi["cast_iron"],
            )
            if lod.detailed_bolts:
                for dz_s in (-0.055, 0.055):
                    geo.add_hex_bolt(
                        bm,
                        (4.706 * ca, 4.706 * sa, z_ring_web + dz_s),
                        normal=(ca, sa, 0.0),
                        bolt_radius=0.013,
                        head_height=0.014,
                        with_washer=False,
                        mat_idx=mi["galvanized"],
                    )

        # 2 cartelas triangulares tangenciales por columna (24 en total)
        tx, ty = -sa, ca
        for sgn_t in (-1.0, 1.0):
            _add_wedge_gusset(
                bm,
                origin=(cx + tx * sgn_t * 0.135, cy + ty * sgn_t * 0.135, 2.22),
                dir_x=(tx * sgn_t, ty * sgn_t, 0.0),
                dir_z=(0.0, 0.0, 1.0),
                len_x=0.18,
                len_z=0.22,
                thickness=0.018,
                mat_idx=mi["spacex_slate"],
            )
            _add_wedge_gusset(
                bm,
                origin=(cx + tx * sgn_t * 0.135, cy + ty * sgn_t * 0.135, 2.90),
                dir_x=(tx * sgn_t, ty * sgn_t, 0.0),
                dir_z=(0.0, 0.0, -1.0),
                len_x=0.18,
                len_z=0.22,
                thickness=0.018,
                mat_idx=mi["spacex_slate"],
            )

    # Colector anular hidráulico y de purga GN2 (R = 4.74 m, Z = 2.84 m) con abrazaderas
    r_pipe = 4.74
    n_pipe = max(24, n_seg)
    for k in range(n_pipe):
        a0 = (2.0 * math.pi * k) / n_pipe
        a1 = (2.0 * math.pi * (k + 1)) / n_pipe
        geo.add_cylinder_between(
            bm,
            (r_pipe * math.cos(a0), r_pipe * math.sin(a0), 2.84),
            (r_pipe * math.cos(a1), r_pipe * math.sin(a1), 2.84),
            r0=0.026,
            segs=lod.small_cyl_segs,
            mat_idx=mi["steel_304l"],
        )
    for k in range(12):
        ang = math.radians(k * 30.0)
        ca, sa = math.cos(ang), math.sin(ang)
        geo.add_beveled_box(
            bm,
            center=(4.65 * ca, 4.65 * sa, 2.84),
            dims=(0.18, 0.08, 0.07),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.003,
            bevel_segments=1,
            mat_idx=mi["cast_iron"],
        )


def _build_fixed_clamp_housings(
    bm: bmesh.types.BMesh, lod: LODParams, mi: Dict[str, int]
) -> None:
    """Construye los 6 bastidores abiertos en horquilla (cada 60°), racores SAE y mangueras."""
    for k in range(6):
        ang = math.radians(k * 60.0)
        ca, sa = math.cos(ang), math.sin(ang)
        tx, ty = -sa, ca

        # Placa base silla montada sobre el anillo superior (R = 4.66..4.90 m, Z = 2.90..2.97)
        geo.add_beveled_box(
            bm,
            center=(4.77 * ca, 4.77 * sa, 2.935),
            dims=(0.34, 0.62, 0.07),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.008,
            bevel_segments=lod.bevel_segs,
            mat_idx=mi["cast_iron"],
        )
        # Traviesa trasera inferior de apoyo del cilindro hidráulico (R = 4.87, Z = 2.99)
        geo.add_beveled_box(
            bm,
            center=(4.87 * ca, 4.87 * sa, 2.99),
            dims=(0.10, 0.56, 0.08),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.006,
            bevel_segments=1,
            mat_idx=mi["spacex_slate"],
        )
        # Dos pletinas laterales de horquilla abiertas (dejan visible el cilindro y pasador Ø 0.08 m)
        for sgn_t in (-1.0, 1.0):
            ox = 4.69 * ca + tx * sgn_t * 0.24
            oy = 4.69 * sa + ty * sgn_t * 0.24
            geo.add_beveled_box(
                bm,
                center=(ox, oy, 3.09),
                dims=(0.48, 0.075, 0.26),
                rot_euler=(0.0, 0.0, ang),
                bevel_width=0.007,
                bevel_segments=lod.bevel_segs,
                mat_idx=mi["cast_iron"],
            )
            # Cartela exterior en cada pletina
            _add_wedge_gusset(
                bm,
                origin=(4.80 * ca + tx * sgn_t * 0.24, 4.80 * sa + ty * sgn_t * 0.24, 2.97),
                dir_x=(ca, sa, 0.0),
                dir_z=(0.0, 0.0, 1.0),
                len_x=0.14,
                len_z=0.18,
                thickness=0.030,
                mat_idx=mi["structural_steel"],
            )
            if lod.detailed_bolts:
                geo.add_hex_bolt(
                    bm,
                    (ox + 0.14 * ca, oy + 0.14 * sa, 3.22),
                    normal=(0.0, 0.0, 1.0),
                    bolt_radius=0.016,
                    head_height=0.018,
                    with_washer=True,
                    mat_idx=mi["galvanized"],
                )

        # Cilindro hidráulico compacto fijo sobre traviesa trasera (R = 4.86..4.72, Z = 2.97..3.14)
        geo.add_hydraulic_cylinder(
            bm,
            p_base=(4.86 * ca, 4.86 * sa, 2.97),
            p_tip=(4.72 * ca, 4.72 * sa, 3.14),
            bore_radius=0.055,
            rod_radius=0.030,
            barrel_ratio=0.64,
            add_ports=True,
            add_clevis=True,
            segs=lod.small_cyl_segs,
            mat_barrel_idx=mi["spacex_white"],
            mat_rod_idx=mi["chrome_rod"],
            mat_collar_idx=mi["cast_iron"],
            mat_brass_idx=mi["brass"],
        )

        # Bloque distribuidor SAE de latón y 2 mangueras catenarias visibles desde colector (R=4.74, Z=2.84)
        mx = 4.78 * ca + tx * 0.26
        my = 4.78 * sa + ty * 0.26
        geo.add_beveled_box(
            bm,
            center=(mx, my, 2.84),
            dims=(0.10, 0.12, 0.10),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.003,
            bevel_segments=1,
            mat_idx=mi["brass"],
        )
        for sgn_h, r_end, dz_end in ((-1.0, 4.86, 3.02), (1.0, 4.77, 3.12)):
            p_start = (4.76 * ca + tx * (0.21 * sgn_h), 4.76 * sa + ty * (0.21 * sgn_h), 2.84)
            p_end = (r_end * ca + tx * (0.09 * sgn_h), r_end * sa + ty * (0.09 * sgn_h), dz_end)
            geo.add_catenary_hose(
                bm,
                p_start,
                p_end,
                sag=0.08,
                radius=0.014,
                segs_length=lod.hose_len_segs,
                segs_radial=lod.hose_rad_segs,
                mat_hose_idx=mi["rubber_hose"],
                mat_fitting_idx=mi["brass"],
            )


def _build_articulated_clamp_jaw(
    bm: bmesh.types.BMesh,
    pivot_r: float,
    pivot_z: float,
    lod: LODParams,
    mi: Dict[str, int],
) -> None:
    """Construye una mordaza articulada móvil (eje +X radial) en reposo (Z <= 3.24 m)."""
    # Pasador principal de articulación cromado Ø 0.080 m (R = pivot_r, Z = pivot_z) con tapas de retención
    geo.add_cylinder_between(
        bm,
        (pivot_r, -0.31, pivot_z),
        (pivot_r, 0.31, pivot_z),
        r0=0.040,
        segs=lod.cyl_segs,
        bevel_caps=0.005,
        mat_idx=mi["chrome_rod"],
    )
    for sgn_cap in (-1.0, 1.0):
        geo.add_cylinder_between(
            bm,
            (pivot_r, 0.31 * sgn_cap, pivot_z),
            (pivot_r, 0.335 * sgn_cap, pivot_z),
            r0=0.052,
            segs=lod.small_cyl_segs,
            bevel_caps=0.004,
            mat_idx=mi["galvanized"],
        )

    # Cuerpo principal de la mordaza (R = 4.46..4.74 m, Z = 3.09..3.24 m)
    geo.add_beveled_box(
        bm,
        center=(4.60, 0.0, 3.165),
        dims=(0.28, 0.34, 0.15),
        bevel_width=0.008,
        bevel_segments=lod.bevel_segs,
        mat_idx=mi["caution_yellow"],
    )
    # Brazo delantero escalonado (R = 4.33..4.51 m, Z = 3.16..3.24 m)
    geo.add_beveled_box(
        bm,
        center=(4.42, 0.0, 3.20),
        dims=(0.18, 0.30, 0.08),
        bevel_width=0.006,
        bevel_segments=lod.bevel_segs,
        mat_idx=mi["caution_yellow"],
    )
    # Uña interior escalonada y zapata de contacto sobre falda Ø 9.00 m (R_min = 4.27 m, Z = 3.14..3.235 m)
    geo.add_beveled_box(
        bm,
        center=(4.35, 0.0, 3.20),
        dims=(0.16, 0.28, 0.07),
        bevel_width=0.006,
        bevel_segments=1,
        mat_idx=mi["steel_304l"],
    )
    geo.add_beveled_box(
        bm,
        center=(4.345, 0.0, 3.155),
        dims=(0.15, 0.26, 0.024),
        bevel_width=0.003,
        bevel_segments=1,
        mat_idx=mi["rubber_tire"],
    )
    # Horquilla trasera de acople al vástago del cilindro hidráulico
    geo.add_beveled_box(
        bm,
        center=(4.71, 0.0, 3.14),
        dims=(0.06, 0.10, 0.08),
        bevel_width=0.004,
        bevel_segments=1,
        mat_idx=mi["cast_iron"],
    )


def _parking_leg_positions() -> List[Tuple[float, float, float, float, float]]:
    """Devuelve [(x, y, pad_w, brace_x, brace_y), ...] de las 8 patas despejadas de SPMT C2."""
    # 4 exteriores en (X=+-2.10, Y=+-4.69) -> |Y_in|=4.48 > 4.465 (SPMT C2), |Y_out|=4.900 (9.80 m)
    # 4 interiores en (X=+-4.15, Y=+-1.55) -> |Y_out|=1.78 < 2.035 (SPMT C2)
    legs: List[Tuple[float, float, float, float, float]] = []
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            legs.append((sx * 2.10, sy * 4.69, 0.42, sx * 2.10, sy * HALF_SP_M))
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            legs.append((sx * 4.15, sy * 1.55, 0.46, sx * 3.85, sy * 1.55))
    return legs


def _build_parking_legs_sleeves(
    bm: bmesh.types.BMesh, lod: LODParams, mi: Dict[str, int]
) -> None:
    """Construye las 8 camisas exteriores fijas, brazos en voladizo y pasadores."""
    for lx, ly, _pad_w, bx, by in _parking_leg_positions():
        # Brazo estructural en voladizo desde bolster/traviesa hacia la camisa (Z = 1.66..1.92 m)
        geo.add_structural_beam(
            bm,
            (bx, by, 1.79),
            (lx, ly, 1.79),
            profile="H",
            height=0.26,
            width=0.24,
            web_t=0.016,
            flange_t=0.022,
            bevel_width=0.002,
            mat_idx=mi["spacex_slate"],
        )
        # Cartela inferior bajo el brazo en voladizo (sin bajar de Z=1.52 m para no invadir SPMT)
        vec_xy = Vector((lx - bx, ly - by, 0.0))
        if vec_xy.length > 0.25:
            ux = vec_xy.normalized()
            _add_wedge_gusset(
                bm,
                origin=(bx, by, 1.66),
                dir_x=(ux.x, ux.y, 0.0),
                dir_z=(0.0, 0.0, -1.0),
                len_x=min(0.42, vec_xy.length * 0.45),
                len_z=0.14,
                thickness=0.022,
                mat_idx=mi["structural_steel"],
            )

        # Camisa tubular fija RHS 0.34 x 0.34 m (Z = 0.95..1.94 m)
        geo.add_structural_beam(
            bm,
            (lx, ly, 0.95),
            (lx, ly, 1.94),
            profile="RHS",
            height=0.34,
            width=0.34,
            web_t=0.024,
            bevel_width=0.004,
            mat_idx=mi["spacex_slate"],
        )
        # Collarín inferior reforzado y franja de peligro
        geo.add_beveled_box(
            bm,
            center=(lx, ly, 1.00),
            dims=(0.38, 0.38, 0.10),
            bevel_width=0.006,
            bevel_segments=1,
            mat_idx=mi["cast_iron"],
        )
        sgn_out_y = 1.0 if ly >= 0 else -1.0
        geo.add_beveled_box(
            bm,
            center=(lx, ly + sgn_out_y * 0.175, 1.38),
            dims=(0.30, 0.015, 0.16),
            bevel_width=0.002,
            bevel_segments=1,
            mat_idx=mi["hazard_stripes"],
        )
        # Pasador cromado de bloqueo en la camisa
        geo.add_cylinder_between(
            bm,
            (lx - 0.23, ly, 1.16),
            (lx + 0.23, ly, 1.16),
            r0=0.024,
            segs=lod.small_cyl_segs,
            bevel_caps=0.004,
            mat_idx=mi["chrome_rod"],
        )


def _build_parking_legs_inner(
    bm: bmesh.types.BMesh, lod: LODParams, mi: Dict[str, int]
) -> None:
    """Construye los 8 vástagos telescópicos móviles y zapatas en Z = 0.000 m."""
    for lx, ly, pad_w, _bx, _by in _parking_leg_positions():
        # Zapata cuadrada biselada apoyada exactamente en Z = 0.000..0.060 m
        geo.add_beveled_box(
            bm,
            center=(lx, ly, 0.030),
            dims=(pad_w, pad_w, 0.060),
            bevel_width=0.008,
            bevel_segments=lod.bevel_segs,
            mat_idx=mi["cast_iron"],
        )
        # Cuello base reforzado (Z = 0.06..0.14 m)
        geo.add_beveled_box(
            bm,
            center=(lx, ly, 0.100),
            dims=(0.32, 0.32, 0.080),
            bevel_width=0.006,
            bevel_segments=1,
            mat_idx=mi["structural_steel"],
        )
        # Vástago interior telescópico (Z = 0.14..1.42 m -> solape 0.47 m dentro de camisa Z=0.95)
        geo.add_beveled_box(
            bm,
            center=(lx, ly, 0.780),
            dims=(0.25, 0.25, 1.280),
            bevel_width=0.006,
            bevel_segments=lod.bevel_segs,
            mat_idx=mi["galvanized"],
        )
        # Aros/casquillos de orificios de indexado cada 0.15 m
        for pz in (0.35, 0.50, 0.65, 0.80, 0.95):
            geo.add_cylinder_between(
                bm,
                (lx - 0.135, ly, pz),
                (lx + 0.135, ly, pz),
                r0=0.022,
                segs=lod.small_cyl_segs,
                bevel_caps=0.003,
                mat_idx=mi["cast_iron"],
            )
        if lod.detailed_bolts:
            d_b = pad_w * 0.36
            for sx_b in (-1.0, 1.0):
                for sy_b in (-1.0, 1.0):
                    geo.add_hex_bolt(
                        bm,
                        (lx + sx_b * d_b, ly + sy_b * d_b, 0.060),
                        normal=(0.0, 0.0, 1.0),
                        bolt_radius=0.015,
                        head_height=0.018,
                        with_washer=True,
                        mat_idx=mi["galvanized"],
                    )


def _build_access_platform_stair_and_gse(
    bm: bmesh.types.BMesh, lod: LODParams, mi: Dict[str, int]
) -> None:
    """Construye pasarela técnica +X, escalera tramex, barandilla 1.10 m y módulo GSE -X."""
    # --- FLANCO +X: PASARELA TÉCNICA (X = 4.44..4.98 m, Y = -1.50..+1.50 m, Z = 1.92..2.00 m) ---
    geo.add_beveled_box(
        bm,
        center=(4.71, 0.0, 1.96),
        dims=(0.54, 3.00, 0.08),
        bevel_width=0.006,
        bevel_segments=1,
        mat_idx=mi["spacex_slate"],
    )
    # Tope parachoques exterior en X_max = +5.000 m
    geo.add_beveled_box(
        bm,
        center=(4.985, 0.0, 1.97),
        dims=(0.030, 2.86, 0.09),
        bevel_width=0.003,
        bevel_segments=1,
        mat_idx=mi["hazard_stripes"],
    )
    # Rejilla tramex superior sobre plataforma
    for i in range(lod.grating_bars):
        gy = -1.40 + (2.80 * i) / max(1, lod.grating_bars - 1)
        geo.add_beveled_box(
            bm,
            center=(4.71, gy, 2.005),
            dims=(0.48, 0.04, 0.016),
            bevel_width=0.002,
            bevel_segments=1,
            mat_idx=mi["galvanized"],
        )
    # Cartelas de soporte bajo plataforma +X
    for sy in (-1.25, 0.0, 1.25):
        _add_wedge_gusset(
            bm,
            origin=(4.52, sy, 1.92),
            dir_x=(1.0, 0.0, 0.0),
            dir_z=(0.0, 0.0, -1.0),
            len_x=0.38,
            len_z=0.32,
            thickness=0.024,
            mat_idx=mi["structural_steel"],
        )

    # Barandilla reglamentaria 1.10 m (Z_base=2.00 -> Z_top=3.10 m <= 3.20 m) en flanco +X
    # Deja apertura en extremo +Y (Y in [0.95, 1.38]) para la puerta abatible CTRL_AccessPlatform
    geo.add_guardrail(
        bm,
        [
            (4.94, -1.46, 2.00),
            (4.94, 0.92, 2.00),
        ],
        height=1.10,
        post_spacing=1.15,
        rail_radius=0.022,
        kickplate_height=0.12,
        closed_loop=False,
        mat_rail_idx=mi["caution_yellow"],
        mat_kick_idx=mi["spacex_slate"],
    )
    geo.add_guardrail(
        bm,
        [
            (4.52, 1.46, 2.00),
            (4.94, 1.46, 2.00),
        ],
        height=1.10,
        post_spacing=0.60,
        rail_radius=0.022,
        kickplate_height=0.12,
        closed_loop=False,
        mat_rail_idx=mi["caution_yellow"],
        mat_kick_idx=mi["spacex_slate"],
    )

    # Escalera de acceso lateral descendiendo desde (4.71, -1.50, 1.92) hasta (4.71, -2.90, 0.00)
    p_bot_l = (4.48, -2.90, 0.09)
    p_top_l = (4.48, -1.48, 1.94)
    p_bot_r = (4.94, -2.90, 0.09)
    p_top_r = (4.94, -1.48, 1.94)
    for pb, pt in ((p_bot_l, p_top_l), (p_bot_r, p_top_r)):
        geo.add_structural_beam(
            bm,
            pb,
            pt,
            profile="C",
            height=0.14,
            width=0.06,
            web_t=0.010,
            flange_t=0.012,
            bevel_width=0.002,
            mat_idx=mi["spacex_slate"],
        )
        # Pie de escalera apoyado exactamente en Z = 0.000 m
        geo.add_beveled_box(
            bm,
            center=(pb[0], pb[1], 0.030),
            dims=(0.14, 0.16, 0.060),
            bevel_width=0.004,
            bevel_segments=1,
            mat_idx=mi["cast_iron"],
        )
        # Pasamanos inclinado de escalera
        geo.add_cylinder_between(
            bm,
            (pb[0], pb[1], pb[2] + 0.95),
            (pt[0], pt[1], pt[2] + 1.10),
            r0=0.020,
            segs=lod.small_cyl_segs,
            bevel_caps=0.003,
            mat_idx=mi["caution_yellow"],
        )
        for t_post in (0.0, 0.5, 1.0):
            px_p = pb[0]
            py_p = pb[1] + (pt[1] - pb[1]) * t_post
            pz_p = pb[2] + (pt[2] - pb[2]) * t_post
            geo.add_cylinder_between(
                bm,
                (px_p, py_p, pz_p),
                (px_p, py_p, pz_p + (0.95 + 0.15 * t_post)),
                r0=0.018,
                segs=lod.small_cyl_segs,
                mat_idx=mi["caution_yellow"],
            )

    for i in range(lod.stair_treads):
        t = (i + 0.5) / lod.stair_treads
        ty = -2.90 + 1.42 * t
        tz = 0.04 + 1.90 * t
        geo.add_beveled_box(
            bm,
            center=(4.71, ty, tz),
            dims=(0.44, 0.22, 0.030),
            bevel_width=0.003,
            bevel_segments=1,
            mat_idx=mi["galvanized"],
        )

    # --- FLANCO -X: MÓDULO GSE HIDRÁULICO / PURGA / NEMA (X = -5.00..-4.44, Z = 1.92..3.18) ---
    geo.add_beveled_box(
        bm,
        center=(-4.71, 0.0, 1.96),
        dims=(0.54, 2.50, 0.08),
        bevel_width=0.006,
        bevel_segments=1,
        mat_idx=mi["spacex_slate"],
    )
    # Parachoques exterior en X_min = -5.000 m
    geo.add_beveled_box(
        bm,
        center=(-4.985, 0.0, 1.97),
        dims=(0.030, 2.40, 0.09),
        bevel_width=0.003,
        bevel_segments=1,
        mat_idx=mi["hazard_stripes"],
    )
    for sy in (-1.00, 0.0, 1.00):
        _add_wedge_gusset(
            bm,
            origin=(-4.52, sy, 1.92),
            dir_x=(-1.0, 0.0, 0.0),
            dir_z=(0.0, 0.0, -1.0),
            len_x=0.38,
            len_z=0.32,
            thickness=0.024,
            mat_idx=mi["structural_steel"],
        )

    # Armario NEMA hidráulico/eléctrico (-4.72, -0.58, 2.00..2.98)
    geo.add_beveled_box(
        bm,
        center=(-4.72, -0.58, 2.49),
        dims=(0.46, 0.86, 0.98),
        bevel_width=0.012,
        bevel_segments=lod.bevel_segs,
        mat_idx=mi["spacex_white"],
    )
    # Pantalla HMI, E-Stop y placa técnica en cara -X
    geo.add_beveled_box(
        bm,
        center=(-4.955, -0.45, 2.66),
        dims=(0.02, 0.34, 0.24),
        bevel_width=0.002,
        bevel_segments=1,
        mat_idx=mi["hmi_screen"],
    )
    geo.add_cylinder_between(
        bm,
        (-4.95, -0.80, 2.66),
        (-4.98, -0.80, 2.66),
        r0=0.028,
        segs=lod.small_cyl_segs,
        mat_idx=mi["safety_red"],
    )
    geo.add_beveled_box(
        bm,
        center=(-4.955, -0.58, 2.26),
        dims=(0.018, 0.50, 0.20),
        bevel_width=0.002,
        bevel_segments=1,
        mat_idx=mi["safety_sign"],
    )
    # Torre de baliza LED verde/ámbar con collarín separador 4 mm (Z <= 3.22 m)
    geo.add_cylinder_between(
        bm,
        (-4.72, -0.90, 2.98),
        (-4.72, -0.90, 3.06),
        r0=0.014,
        segs=8,
        mat_idx=mi["chrome_rod"],
    )
    geo.add_cylinder_between(
        bm,
        (-4.72, -0.90, 3.060),
        (-4.72, -0.90, 3.136),
        r0=0.032,
        segs=lod.small_cyl_segs,
        mat_idx=mi["led_green"],
    )
    geo.add_cylinder_between(
        bm,
        (-4.72, -0.90, 3.138),
        (-4.72, -0.90, 3.142),
        r0=0.034,
        segs=lod.small_cyl_segs,
        mat_idx=mi["cast_iron"],
    )
    geo.add_cylinder_between(
        bm,
        (-4.72, -0.90, 3.144),
        (-4.72, -0.90, 3.220),
        r0=0.032,
        segs=lod.small_cyl_segs,
        mat_idx=mi["led_amber"],
    )

    # Grupo de purga N2 + acumuladores hidráulicos en (-4.72, +0.48, 2.00..2.94)
    geo.add_beveled_box(
        bm,
        center=(-4.72, 0.48, 2.38),
        dims=(0.44, 0.88, 0.76),
        bevel_width=0.010,
        bevel_segments=1,
        mat_idx=mi["structural_steel"],
    )
    for ay in (0.28, 0.68):
        geo.add_cylinder_between(
            bm,
            (-4.72, ay, 2.12),
            (-4.72, ay, 2.94),
            r0=0.11,
            segs=lod.cyl_segs,
            bevel_caps=0.015,
            mat_idx=mi["caution_yellow"],
        )
        geo.add_cylinder_between(
            bm,
            (-4.72, ay, 2.94),
            (-4.72, ay, 3.03),
            r0=0.030,
            segs=lod.small_cyl_segs,
            mat_idx=mi["brass"],
        )
    # Mangueras umbilicales hacia el colector anular
    for hy in (-0.20, 0.28):
        geo.add_catenary_hose(
            bm,
            (-4.68, hy, 2.86),
            (-4.74, hy * 0.6, 2.84),
            sag=0.08,
            radius=0.016,
            segs_length=lod.hose_len_segs,
            segs_radial=lod.hose_rad_segs,
            mat_hose_idx=mi["rubber_hose"],
            mat_fitting_idx=mi["brass"],
        )


def _build_swing_gate_platform(
    bm: bmesh.types.BMesh, lod: LODParams, mi: Dict[str, int]
) -> None:
    """Construye la puerta de seguridad y extensión abatible bajo CTRL_AccessPlatform."""
    # Pivote en (4.85, 1.38, 1.98)
    # Extensión de suelo abatible hacia +Y (Y = 0.94..1.40, X = 4.62..4.94, Z = 1.96..2.00)
    geo.add_beveled_box(
        bm,
        center=(4.78, 1.18, 1.98),
        dims=(0.30, 0.42, 0.04),
        bevel_width=0.004,
        bevel_segments=1,
        mat_idx=mi["galvanized"],
    )
    # Poste bisagra y puerta amarilla 1.10 m (Y = 0.94..1.38, X = 4.94, Z = 2.00..3.10)
    geo.add_cylinder_between(
        bm,
        (4.94, 1.38, 1.98),
        (4.94, 1.38, 3.10),
        r0=0.026,
        segs=lod.small_cyl_segs,
        bevel_caps=0.004,
        mat_idx=mi["chrome_rod"],
    )
    geo.add_cylinder_between(
        bm,
        (4.94, 0.94, 2.04),
        (4.94, 0.94, 3.10),
        r0=0.022,
        segs=lod.small_cyl_segs,
        bevel_caps=0.003,
        mat_idx=mi["caution_yellow"],
    )
    for hz in (2.55, 3.10):
        geo.add_cylinder_between(
            bm,
            (4.94, 0.94, hz),
            (4.94, 1.38, hz),
            r0=0.022,
            segs=lod.small_cyl_segs,
            mat_idx=mi["caution_yellow"],
        )
    geo.add_beveled_box(
        bm,
        center=(4.94, 1.16, 2.06),
        dims=(0.016, 0.42, 0.12),
        bevel_width=0.002,
        bevel_segments=1,
        mat_idx=mi["spacex_slate"],
    )


def build_mch32(profile: str = "CINEMA") -> Dict[str, object]:
    lod = _get_lod(profile)
    geo.setup_metric_scene(clear_scene=True)
    coll, root = geo.create_asset_hierarchy(ASSET_ID, clear_existing=False)
    mat_list, mi = _build_materials(lod.profile)

    # 1. Estructura fija principal (Bolsters, Doble Anillo, 12 Columnas, 6 Cajones, 8 Camisas, Pasarela, GSE)
    bm_static = bmesh.new()
    _build_bolsters_and_crossframe(bm_static, lod, mi)
    _build_double_ring_and_columns(bm_static, lod, mi)
    _build_fixed_clamp_housings(bm_static, lod, mi)
    _build_parking_legs_sleeves(bm_static, lod, mi)
    _build_access_platform_stair_and_gse(bm_static, lod, mi)
    geo.finish_bmesh_to_object(
        "MCH_32_Static_Frame_and_Ring",
        bm_static,
        mat_list,
        coll,
        parent=root,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )

    # 2. CTRL_Clamps_6 (6 mordazas articuladas sincronizadas cada 60°)
    ctrl_clamps = _add_local_ctrl(
        "CTRL_Clamps_6",
        PIVOT_CLAMPS,
        coll,
        root,
        loc_limits={"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (-0.04, 0.12)},
        size=0.55,
    )
    clamp_pivot_r = 4.62
    clamp_pivot_z = 3.12
    for k in range(6):
        ang = math.radians(k * 60.0)
        ca, sa = math.cos(ang), math.sin(ang)
        jaw_pivot_world = (clamp_pivot_r * ca, clamp_pivot_r * sa, clamp_pivot_z)
        jaw_piv = geo.create_ctrl_empty(
            f"Pivot_ClampJaw_{k}",
            location=jaw_pivot_world,
            coll=coll,
            parent=root,
            display_type="PLAIN_AXES",
            size=0.14,
        )
        jaw_piv.rotation_euler = (0.0, 0.0, ang)
        # Restricción TRANSFORMATION sin drivers Python: al elevar CTRL_Clamps_6 en Z [0..0.12],
        # cada mordaza bascula radialmente hacia fuera (+75° alrededor de su eje Y local) sobre
        # su pasador fijo Z = 3.12 m, despejando limpiamente la falda R = 4.50 m.
        con_tx = jaw_piv.constraints.new(type="TRANSFORM")
        con_tx.target = ctrl_clamps
        con_tx.owner_space = "LOCAL"
        con_tx.target_space = "LOCAL"
        con_tx.map_from = "LOCATION"
        con_tx.map_to = "ROTATION"
        con_tx.from_min_z = 0.0
        con_tx.from_max_z = 0.12
        con_tx.map_to_x_from = "Z"
        con_tx.map_to_y_from = "Z"
        con_tx.map_to_z_from = "Z"
        con_tx.mix_mode_rot = "ADD"
        con_tx.to_min_x_rot = 0.0
        con_tx.to_max_x_rot = 0.0
        con_tx.to_min_y_rot = 0.0
        con_tx.to_max_y_rot = math.radians(75.0)
        con_tx.to_min_z_rot = 0.0
        con_tx.to_max_z_rot = 0.0

        bm_jaw = bmesh.new()
        _build_articulated_clamp_jaw(bm_jaw, clamp_pivot_r, clamp_pivot_z, lod, mi)
        _shift_bm(bm_jaw, (clamp_pivot_r, 0.0, clamp_pivot_z))
        geo.finish_bmesh_to_object(
            f"MCH_32_ClampJaw_{k}",
            bm_jaw,
            mat_list,
            coll,
            parent=jaw_piv,
            uv_mode="BOX",
            uv_scale=0.5,
            sharp_angle_deg=35.0,
        )

    # 3. CTRL_ParkingLegs_ExtendZ (8 vástagos telescópicos y zapatas en Z = 0.000 m)
    ctrl_legs = _add_local_ctrl(
        "CTRL_ParkingLegs_ExtendZ",
        PIVOT_LEGS,
        coll,
        root,
        loc_limits={"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (0.0, 1.05)},
        size=0.60,
    )
    bm_legs = bmesh.new()
    _build_parking_legs_inner(bm_legs, lod, mi)
    _shift_bm(bm_legs, PIVOT_LEGS)
    geo.finish_bmesh_to_object(
        "MCH_32_ParkingLegs_8x_Inner",
        bm_legs,
        mat_list,
        coll,
        parent=ctrl_legs,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )

    # 4. CTRL_AccessPlatform (Puerta abatible y extensión de plataforma +X)
    ctrl_plat = _add_local_ctrl(
        "CTRL_AccessPlatform",
        PIVOT_PLATFORM,
        coll,
        root,
        rot_limits_deg={"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (0.0, 90.0)},
        size=0.45,
    )
    bm_gate = bmesh.new()
    _build_swing_gate_platform(bm_gate, lod, mi)
    _shift_bm(bm_gate, PIVOT_PLATFORM)
    geo.finish_bmesh_to_object(
        "MCH_32_AccessPlatform_SwingGate",
        bm_gate,
        mat_list,
        coll,
        parent=ctrl_plat,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )

    bpy.context.view_layer.update()
    shift_z = geo.ground_asset_to_z0(root, tolerance=1e-4)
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
        "profile": lod.profile,
        "coll": coll,
        "root": root,
        "tris": total_tris,
        "bounds": bounds,
        "shift_z": shift_z,
    }


def _export_glb(glb_path: Path) -> None:
    pbr.clamp_materials_for_webgl()
    pbr.deduplicate_materials()
    bpy.ops.object.select_all(action="DESELECT")
    coll = bpy.data.collections.get(f"ASSET_{ASSET_ID}")
    if coll is not None:
        for obj in coll.all_objects:
            if obj.type in ("MESH", "EMPTY") and not obj.hide_viewport:
                obj.select_set(True)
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
        help="Perfil de construcción/exportación (CINEMA .blend, WEBGL .glb o BOTH)",
    )
    return ap.parse_args(args_list)


def main() -> int:
    args = _parse_args(sys.argv)
    blend_path = Path(config_paths.get_machinery_blend_path(ASSET_ID, FAMILY))
    glb_path = Path(config_paths.get_machinery_glb_path(ASSET_ID))

    if args.profile in ("CINEMA", "BOTH"):
        res_b = build_mch32("CINEMA")
        blend_path.parent.mkdir(parents=True, exist_ok=True)
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
        bak = blend_path.with_suffix(".blend1")
        if bak.exists():
            bak.unlink()
        print(
            f"[{ASSET_ID}] PERFIL B -> {blend_path} | tris={res_b['tris']} | "
            f"size={[round(v, 4) for v in res_b['bounds']['size']]} | "
            f"min_z={res_b['bounds']['min'][2]:.4f} | shift_z={res_b['shift_z']:.5f}"
        )

    if args.profile in ("WEBGL", "BOTH"):
        res_a = build_mch32("WEBGL")
        _export_glb(glb_path)
        print(
            f"[{ASSET_ID}] PERFIL A -> {glb_path} | tris_src={res_a['tris']} | "
            f"size={[round(v, 4) for v in res_a['bounds']['size']]} | "
            f"min_z={res_a['bounds']['min'][2]:.4f}"
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())
