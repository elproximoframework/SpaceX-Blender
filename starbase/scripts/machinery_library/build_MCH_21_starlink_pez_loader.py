#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_21_starlink_pez_loader.py
===================================
Constructor paramétrico 100% original en Python/BMesh para Blender 5.1.2 (AgX):
  `MCH_21_starlink_pez_loader` — Cargador cleanroom de pila Starlink V3 (26 satélites)
  para dispensador PEZ (6.50 x 3.50 x 5.00 m, familia W4_tps_flaps_payload).

Perfil B (`CINEMA`): .blend en `Blender/starbase/machinery_library/W4_tps_flaps_payload/`
  con rig `CTRL_Empty` (`CTRL_StackCarriage_SlideX`, `CTRL_LiftStage_Z`, `CTRL_Stabilizers`).
Perfil A (`WEBGL`): reconstrucción paramétrica `lod="WEBGL"` (< 60,000 tris) manteniendo
  la envolvente exacta 6.50 x 3.50 x 5.00 m + `clamp_materials_for_webgl()` + `.glb` Y-up.
"""

from __future__ import annotations

import argparse
import math
import sys
sys.dont_write_bytecode = True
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
import machinery_pbr_kit as pbr  # noqa: E402
import machinery_geo_utils as geo  # noqa: E402
import audit_machinery_asset as audit  # noqa: E402

_VALIDAR_DIR = str(
    Path(config_paths.PROJECT_ROOT)
    / ".agents"
    / "skills"
    / "starbase-3d-pipeline"
    / "scripts"
)
if _VALIDAR_DIR not in sys.path:
    sys.path.insert(0, _VALIDAR_DIR)
import validar_glb  # noqa: E402

ASSET_ID = "MCH_21_starlink_pez_loader"
FAMILY = "W4"


def _build_materials(profile: str) -> Tuple[List[bpy.types.Material], Dict[str, int]]:
    mats = pbr.build_machinery_materials(profile=profile)
    # Materiales dedicados para la pila de satélites Starlink V3
    mats["starlink_chassis"] = pbr.make_industrial_paint_mat(
        "MCH_Mat_Starlink_Chassis",
        hex_color="#232830",
        wear_amount=0.14,
        grime_ao_strength=0.25,
        metallic=0.30,
        rough_min=0.35,
        rough_max=0.46,
        coat_weight=0.20,
        profile=profile,
    )
    mats["starlink_solar"] = pbr.make_industrial_paint_mat(
        "MCH_Mat_Starlink_Solar",
        hex_color="#0E223D",
        wear_amount=0.06,
        grime_ao_strength=0.15,
        metallic=0.22,
        rough_min=0.35,
        rough_max=0.42,
        coat_weight=0.45,
        profile=profile,
    )

    ordered_keys = [
        "spacex_white",     # 0
        "spacex_slate",     # 1
        "structural_steel", # 2
        "galvanized",       # 3
        "chrome_rod",       # 4
        "brass",            # 5
        "rubber_tire",      # 6
        "rubber_hose",      # 7
        "caution_yellow",   # 8
        "safety_red",       # 9
        "hazard_stripes",   # 10
        "hmi_screen",       # 11
        "led_green",        # 12
        "led_amber",        # 13
        "cab_glass",        # 14
        "starlink_chassis", # 15
        "starlink_solar",   # 16
        "wll_plate",        # 17
    ]
    mat_list = [mats[k] for k in ordered_keys]
    idx_map = {k: i for i, k in enumerate(ordered_keys)}
    return mat_list, idx_map


def _build_base_frame_and_rails(
    m: Dict[str, int],
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    root: bpy.types.Object,
    lod: str,
) -> bpy.types.Object:
    """Chasis principal (X: -3.25..+3.25), rieles lineales, ruedas ESD, escalera, barandilla y HMI."""
    bm = bmesh.new()
    is_cin = lod == "CINEMA"
    bseg = 2 if is_cin else 1
    cseg = 16 if is_cin else 10

    # 1. Vigas longitudinales I principales en Y = ±1.18, Z = 0.28 (X: -3.18..+3.18)
    for sy in (-1.18, 1.18):
        geo.add_structural_beam(
            bm,
            (-3.18, sy, 0.28),
            (3.18, sy, 0.28),
            profile="I",
            height=0.26,
            width=0.16,
            web_t=0.014,
            flange_t=0.018,
            bevel_width=0.002 if is_cin else 0.0,
            mat_idx=m["structural_steel"],
        )

    # Vigas transversales RHS en 5 estaciones
    for xx in (-3.06, -1.55, 0.0, 1.55, 3.06):
        geo.add_structural_beam(
            bm,
            (xx, -1.26, 0.26),
            (xx, 1.26, 0.26),
            profile="RHS",
            height=0.20,
            width=0.14,
            web_t=0.012,
            bevel_width=0.002 if is_cin else 0.0,
            mat_idx=m["structural_steel"],
        )

    # Topes traseros y delanteros llegando exactamente a X = ±3.250 m
    for sx, x_pos in ((-1.0, -3.21), (1.0, 3.21)):
        geo.add_beveled_box(
            bm,
            (x_pos, 0.0, 0.26),
            (0.08, 2.64, 0.24),
            bevel_width=0.008,
            bevel_segments=bseg,
            mat_idx=m["hazard_stripes"],
        )
        for sy in (-1.18, 1.18):
            geo.add_beveled_box(
                bm,
                (x_pos + sx * 0.02, sy, 0.26),
                (0.04, 0.22, 0.18),
                bevel_width=0.005,
                bevel_segments=1,
                mat_idx=m["rubber_tire"],
            )

    # Cartelas de refuerzo con pernos en esquinas del chasis
    for sx in (-3.02, -1.55, 0.0, 1.55, 3.02):
        for sy in (-1.12, 1.12):
            geo.add_beveled_box(
                bm,
                (sx, sy, 0.39),
                (0.24, 0.20, 0.018),
                bevel_width=0.003,
                bevel_segments=1,
                mat_idx=m["spacex_slate"],
            )
            if is_cin:
                for bx in (-0.07, 0.07):
                    geo.add_hex_bolt(
                        bm,
                        (sx + bx, sy, 0.40),
                        normal=(0.0, 0.0, 1.0),
                        bolt_radius=0.010,
                        head_height=0.010,
                        mat_idx=m["galvanized"],
                    )

    # 2. Guías lineales rectificadas (Y = ±1.06, Z = 0.45) y husillos centrales (Y = ±0.42, Z = 0.36)
    for sy in (-1.06, 1.06):
        geo.add_beveled_box(
            bm,
            (0.08, sy, 0.415),
            (6.24, 0.09, 0.045),
            bevel_width=0.004,
            bevel_segments=1,
            mat_idx=m["galvanized"],
        )
        geo.add_cylinder_between(
            bm,
            (-3.00, sy, 0.46),
            (3.18, sy, 0.46),
            r0=0.028,
            segs=cseg,
            bevel_caps=0.003,
            mat_idx=m["chrome_rod"],
        )

    for sy in (-0.42, 0.42):
        geo.add_cylinder_between(
            bm,
            (-2.95, sy, 0.36),
            (3.12, sy, 0.36),
            r0=0.026,
            segs=cseg,
            bevel_caps=0.003,
            mat_idx=m["chrome_rod"],
        )
        # Motorreductor servo trasero + brida apernada
        geo.add_beveled_box(
            bm,
            (-3.04, sy, 0.36),
            (0.24, 0.20, 0.20),
            bevel_width=0.008,
            bevel_segments=1,
            mat_idx=m["spacex_slate"],
        )
        geo.add_flanged_bolt_ring(
            bm,
            (-2.91, sy, 0.36),
            normal=(1.0, 0.0, 0.0),
            flange_od=0.18,
            flange_id=0.07,
            flange_thick=0.022,
            pcd=0.14,
            bolt_count=6 if is_cin else 4,
            bolt_radius=0.007,
            add_nuts=False,
            segs_ring=16 if is_cin else 12,
            mat_flange_idx=m["galvanized"],
            mat_bolt_idx=m["brass"],
        )

    # 3. 8 ruedas bogie ESD apoyadas exactamente en Z = 0.000 m (centro Z = 0.160, radio 0.160)
    for wx in (-2.75, -1.10, 1.10, 2.75):
        for wy in (-1.28, 1.28):
            geo.add_wheel_tire_assembly(
                bm,
                center=(wx, wy, 0.16),
                axis=(0.0, 1.0, 0.0),
                outer_radius=0.16,
                width=0.12,
                rim_radius_ratio=0.58,
                tread_lugs=10 if is_cin else 6,
                segs=16 if is_cin else 10,
                mat_tire_idx=m["rubber_tire"],
                mat_rim_idx=m["galvanized"],
                mat_bolt_idx=m["brass"],
            )
            # Horquilla de rueda unida al larguero
            geo.add_beveled_box(
                bm,
                (wx, wy, 0.25),
                (0.22, 0.16, 0.14),
                bevel_width=0.005,
                bevel_segments=1,
                mat_idx=m["structural_steel"],
            )

    # 4. Pasarela lateral de operador (-Y), peldaños y barandilla reglamentaria 1.10 m
    geo.add_beveled_box(
        bm,
        (-2.22, -1.46, 0.34),
        (1.48, 0.38, 0.045),
        bevel_width=0.004,
        bevel_segments=1,
        mat_idx=m["structural_steel"],
    )
    geo.add_guardrail(
        bm,
        [(-2.42, -1.63, 0.36), (-1.52, -1.63, 0.36)],
        height=1.10,
        post_spacing=0.90,
        rail_radius=0.020,
        kickplate_height=0.12,
        mat_rail_idx=m["caution_yellow"],
        mat_kick_idx=m["hazard_stripes"],
    )

    # 5. Cadena portacables articulada (drag chain) a lo largo del raíl -Y
    geo.add_drag_chain(
        bm,
        [(-2.75, -1.27, 0.39), (-0.85, -1.27, 0.39), (0.85, -1.27, 0.39), (1.35, -1.27, 0.44)],
        width=0.11,
        height=0.055,
        link_pitch=0.11 if is_cin else 0.18,
        mat_body_idx=m["spacex_slate"],
        mat_pin_idx=m["galvanized"],
    )

    # 6. Pupitre HMI de operador con pantalla emisiva, seta E-Stop y baliza LED
    geo.add_beveled_box(
        bm,
        (-2.72, -1.56, 0.86),
        (0.24, 0.24, 1.00),
        bevel_width=0.008,
        bevel_segments=bseg,
        mat_idx=m["spacex_slate"],
    )
    geo.add_beveled_box(
        bm,
        (-2.72, -1.58, 1.44),
        (0.42, 0.32, 0.24),
        rot_euler=(math.radians(24.0), 0.0, 0.0),
        bevel_width=0.010,
        bevel_segments=bseg,
        mat_idx=m["spacex_slate"],
    )
    geo.add_beveled_box(
        bm,
        (-2.72, -1.64, 1.52),
        (0.32, 0.026, 0.22),
        rot_euler=(math.radians(-66.0), 0.0, 0.0),
        bevel_width=0.004,
        bevel_segments=1,
        mat_idx=m["hmi_screen"],
    )
    # Seta E-Stop roja sobre collar amarillo
    geo.add_cylinder_between(
        bm,
        (-2.55, -1.64, 1.46),
        (-2.55, -1.64, 1.51),
        r0=0.036,
        segs=12,
        mat_idx=m["caution_yellow"],
    )
    geo.add_cylinder_between(
        bm,
        (-2.55, -1.64, 1.51),
        (-2.55, -1.64, 1.56),
        r0=0.028,
        segs=12,
        bevel_caps=0.004,
        mat_idx=m["safety_red"],
    )
    # Placa WLL lateral
    geo.add_beveled_box(
        bm,
        (-2.00, -1.29, 0.28),
        (0.38, 0.016, 0.22),
        bevel_width=0.002,
        bevel_segments=1,
        mat_idx=m["wll_plate"],
    )

    return geo.finish_bmesh_to_object(
        f"{ASSET_ID}_Base_Frame",
        bm,
        mat_list,
        coll,
        parent=root,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )


def _build_cleanroom_shroud_and_hvac(
    m: Dict[str, int],
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    root: bpy.types.Object,
    lod: str,
) -> bpy.types.Object:
    """Carenado cleanroom blanco con costillas horizontales, pleno HEPA a Z=5.00 m,
    unidad HVAC lateral (Y=+1.75 m), cortinas de fuelle y pines guía delanteros."""
    bm = bmesh.new()
    is_cin = lod == "CINEMA"
    bseg = 2 if is_cin else 1
    cseg = 16 if is_cin else 10

    # 1. Columnas verticales RHS del pórtico cleanroom (X: -3.18..+1.55, Y: ±1.56, Z: 0.28..4.60)
    col_xs = (-3.14, -1.58, 0.0, 1.52)
    for cx in col_xs:
        for sy in (-1.56, 1.56):
            geo.add_structural_beam(
                bm,
                (cx, sy, 0.28),
                (cx, sy, 4.60),
                profile="RHS",
                height=0.14,
                width=0.14,
                web_t=0.012,
                bevel_width=0.002 if is_cin else 0.0,
                mat_idx=m["spacex_white"],
            )

    # Paneles cerramiento laterales blancos (espesor sólido 0.045 m) con ventanas de inspección
    for sy in (-1.58, 1.58):
        # Faldón inferior sólido (Z: 0.40..1.75)
        geo.add_beveled_box(
            bm,
            (-0.81, sy, 1.08),
            (4.74, 0.045, 1.36),
            bevel_width=0.006,
            bevel_segments=1,
            mat_idx=m["spacex_white"],
        )
        # Faldón superior sólido (Z: 3.10..4.60)
        geo.add_beveled_box(
            bm,
            (-0.81, sy, 3.85),
            (4.74, 0.045, 1.50),
            bevel_width=0.006,
            bevel_segments=1,
            mat_idx=m["spacex_white"],
        )
        # Pilares intermedios entre ventanas en banda media (Z: 1.75..3.10)
        for px, pw in ((-3.00, 0.40), (-1.58, 0.34), (0.0, 0.34), (1.38, 0.34)):
            geo.add_beveled_box(
                bm,
                (px, sy, 2.425),
                (pw, 0.050, 1.35),
                bevel_width=0.005,
                bevel_segments=1,
                mat_idx=m["spacex_white"],
            )
        # 3 ventanales macizos estancos (cab_glass t=0.018 m) con marco perimetral sin rendijas
        for wx, ww in ((-2.275, 1.08), (-0.79, 1.26), (0.69, 1.06)):
            geo.add_beveled_box(
                bm,
                (wx, sy, 2.425),
                (ww, 0.018, 1.22),
                bevel_width=0.0,
                bevel_segments=1,
                mat_idx=m["cab_glass"],
            )
            geo.add_beveled_box(
                bm,
                (wx, sy, 1.80),
                (ww + 0.04, 0.068, 0.055),
                bevel_width=0.004,
                bevel_segments=1,
                mat_idx=m["galvanized"],
            )
            geo.add_beveled_box(
                bm,
                (wx, sy, 3.05),
                (ww + 0.04, 0.068, 0.055),
                bevel_width=0.004,
                bevel_segments=1,
                mat_idx=m["galvanized"],
            )
            for mx in (wx - 0.5 * ww + 0.01, wx + 0.5 * ww - 0.01):
                geo.add_beveled_box(
                    bm,
                    (mx, sy, 2.425),
                    (0.055, 0.068, 1.24),
                    bevel_width=0.004,
                    bevel_segments=1,
                    mat_idx=m["galvanized"],
                )

        # Costillas estructurales horizontales exteriores estilo Speedloader real
        for rz in (0.65, 1.55, 3.25, 4.35):
            geo.add_beveled_box(
                bm,
                (-0.81, sy + (0.040 if sy > 0 else -0.040), rz),
                (4.78, 0.075, 0.095),
                bevel_width=0.006,
                bevel_segments=1,
                mat_idx=m["spacex_white"],
            )

    # Panel trasero cerrado con puerta de servicio y costillas (X = -3.18)
    geo.add_beveled_box(
        bm,
        (-3.16, 0.0, 2.48),
        (0.055, 3.20, 4.24),
        bevel_width=0.006,
        bevel_segments=1,
        mat_idx=m["spacex_white"],
    )
    for rz in (1.10, 2.25, 3.40, 4.35):
        geo.add_beveled_box(
            bm,
            (-3.21, 0.0, rz),
            (0.065, 3.22, 0.085),
            bevel_width=0.005,
            bevel_segments=1,
            mat_idx=m["spacex_white"],
        )

    # 2. Pleno superior HEPA (Z = 4.58..5.000 m exacto!) con cornisa perimetral gris pizarra
    geo.add_beveled_box(
        bm,
        (-0.82, 0.0, 4.78),
        (4.78, 3.24, 0.40),
        bevel_width=0.012,
        bevel_segments=bseg,
        mat_idx=m["spacex_white"],
    )
    for ty in (-1.60, 1.60):
        geo.add_beveled_box(
            bm,
            (-0.82, ty, 4.965),
            (4.78, 0.06, 0.070),
            bevel_width=0.005,
            bevel_segments=1,
            mat_idx=m["spacex_slate"],
        )
    for tx in (-3.18, 1.54):
        geo.add_beveled_box(
            bm,
            (tx, 0.0, 4.965),
            (0.06, 3.24, 0.070),
            bevel_width=0.005,
            bevel_segments=1,
            mat_idx=m["spacex_slate"],
        )
    # 6 módulos de rejilla HEPA en techo y difusores internos
    for hx in (-2.35, -0.82, 0.72):
        for hy in (-0.82, 0.82):
            geo.add_beveled_box(
                bm,
                (hx, hy, 4.975),
                (1.18, 1.12, 0.050),
                bevel_width=0.004,
                bevel_segments=1,
                mat_idx=m["galvanized"],
            )
            if is_cin:
                for lx in range(-2, 3):
                    geo.add_beveled_box(
                        bm,
                        (hx + lx * 0.20, hy, 4.992),
                        (0.04, 1.02, 0.016),
                        bevel_width=0.002,
                        bevel_segments=1,
                        mat_idx=m["spacex_slate"],
                    )

    # Cáncamos de izado y balizas LED superiores (hasta Z = 5.000 m sin rebasarlo)
    for lx in (-3.05, 1.40):
        for ly in (-1.48, 1.48):
            geo.add_beveled_box(
                bm,
                (lx, ly, 4.94),
                (0.14, 0.14, 0.12),
                bevel_width=0.005,
                bevel_segments=1,
                mat_idx=m["caution_yellow"],
            )
    geo.add_cylinder_between(
        bm,
        (1.42, -1.48, 4.85),
        (1.42, -1.48, 4.99),
        r0=0.055,
        segs=12,
        bevel_caps=0.006,
        mat_idx=m["led_amber"],
    )
    geo.add_cylinder_between(
        bm,
        (1.42, 1.48, 4.85),
        (1.42, 1.48, 4.99),
        r0=0.055,
        segs=12,
        bevel_caps=0.006,
        mat_idx=m["led_green"],
    )

    # 3. Módulo HVAC / HEPA externo en flanco +Y (llega a Y = +1.750 m exacto!)
    geo.add_beveled_box(
        bm,
        (-0.85, 1.665, 2.55),
        (0.92, 0.17, 1.68),
        bevel_width=0.008,
        bevel_segments=bseg,
        mat_idx=m["galvanized"],
    )
    for lz in (1.92, 2.08, 2.24, 2.40, 2.95, 3.12):
        geo.add_beveled_box(
            bm,
            (-0.85, 1.742, lz),
            (0.76, 0.016, 0.065),
            bevel_width=0.002,
            bevel_segments=1,
            mat_idx=m["spacex_slate"],
        )
    # Conducto de suministro desde HVAC al pleno superior y mangueras catenarias
    geo.add_beveled_box(
        bm,
        (-0.85, 1.64, 3.98),
        (0.36, 0.12, 1.24),
        bevel_width=0.006,
        bevel_segments=1,
        mat_idx=m["galvanized"],
    )
    geo.add_catenary_hose(
        bm,
        (-1.26, 1.64, 1.80),
        (-1.55, 1.62, 0.72),
        sag=0.18,
        radius=0.022,
        segs_length=12 if is_cin else 8,
        segs_radial=8,
        mat_hose_idx=m["rubber_hose"],
        mat_fitting_idx=m["brass"],
    )
    geo.add_catenary_hose(
        bm,
        (-0.44, 1.64, 1.80),
        (-0.15, 1.62, 0.72),
        sag=0.16,
        radius=0.018,
        segs_length=12 if is_cin else 8,
        segs_radial=8,
        mat_hose_idx=m["rubber_hose"],
        mat_fitting_idx=m["brass"],
    )

    # 4. Fuelle delantero cleanroom y láminas verticales gruesas (t=0.014 m) en X = +1.55..+1.72
    for sy in (-1.48, 1.48):
        geo.add_beveled_box(
            bm,
            (1.64, sy, 2.55),
            (0.18, 0.14, 4.16),
            bevel_width=0.008,
            bevel_segments=1,
            mat_idx=m["spacex_slate"],
        )
    # Dintel superior del fuelle de acople (elevado a Z=4.56..4.68 m para librar torres guía y pila)
    geo.add_beveled_box(
        bm,
        (1.64, 0.0, 4.62),
        (0.18, 3.10, 0.12),
        bevel_width=0.008,
        bevel_segments=1,
        mat_idx=m["spacex_slate"],
    )
    # Tiras superiores de cortina antiestática en dintel de puerta (Z=4.48..4.59 m, Y dentro de torres guía)
    for k in range(10):
        cy = -0.90 + k * 0.20
        geo.add_beveled_box(
            bm,
            (1.66, cy, 4.535),
            (0.014, 0.17, 0.11),
            bevel_width=0.002,
            bevel_segments=1,
            mat_idx=m["cab_glass"],
        )

    # 5. Dos pines de alineación cónicos en nariz delantera (X = +2.98..+3.250, Y = ±1.32, Z = 1.45)
    for sy in (-1.32, 1.32):
        geo.add_beveled_box(
            bm,
            (2.86, sy, 0.92),
            (0.26, 0.16, 1.08),
            bevel_width=0.006,
            bevel_segments=1,
            mat_idx=m["spacex_slate"],
        )
        geo.add_flanged_bolt_ring(
            bm,
            (2.99, sy, 1.45),
            normal=(1.0, 0.0, 0.0),
            flange_od=0.22,
            flange_id=0.09,
            flange_thick=0.024,
            pcd=0.16,
            bolt_count=8 if is_cin else 4,
            bolt_radius=0.008,
            add_nuts=False,
            segs_ring=16 if is_cin else 10,
            mat_flange_idx=m["galvanized"],
            mat_bolt_idx=m["brass"],
        )
        geo.add_cylinder_between(
            bm,
            (3.00, sy, 1.45),
            (3.250, sy, 1.45),
            r0=0.042,
            r1=0.016,
            segs=cseg,
            bevel_caps=0.003,
            mat_idx=m["chrome_rod"],
        )

    return geo.finish_bmesh_to_object(
        f"{ASSET_ID}_Cleanroom_Shroud",
        bm,
        mat_list,
        coll,
        parent=root,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )


def _build_stabilizers_node(
    m: Dict[str, int],
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    root: bpy.types.Object,
    lod: str,
) -> Tuple[bpy.types.Object, bpy.types.Object]:
    """Nodo CTRL_Stabilizers (0,0,0) con 4 estabilizadores hidráulicos alcanzando Y = ±1.750 m y Z = 0.000 m."""
    ctrl_stab = geo.create_ctrl_empty(
        "CTRL_Stabilizers",
        location=(0.0, 0.0, 0.0),
        coll=coll,
        parent=root,
        display_type="ARROWS",
        size=0.35,
    )
    bm = bmesh.new()
    is_cin = lod == "CINEMA"
    cseg = 14 if is_cin else 10

    for sx in (-2.96, 2.96):
        for sy in (-1.0, 1.0):
            y_box = sy * 1.46
            y_pad = sy * 1.62
            # Brazo transversal del estabilizador
            geo.add_beveled_box(
                bm,
                (sx, y_box, 0.34),
                (0.24, 0.42, 0.22),
                bevel_width=0.008,
                bevel_segments=1,
                mat_idx=m["caution_yellow"],
            )
            # Cilindro hidráulico vertical
            geo.add_hydraulic_cylinder(
                bm,
                (sx, y_pad, 0.52),
                (sx, y_pad, 0.04),
                bore_radius=0.068,
                rod_radius=0.040,
                barrel_ratio=0.60,
                add_ports=is_cin,
                add_clevis=False,
                segs=cseg,
                mat_barrel_idx=m["caution_yellow"],
                mat_rod_idx=m["chrome_rod"],
                mat_collar_idx=m["structural_steel"],
                mat_brass_idx=m["brass"],
            )
            # Zapato de apoyo biselado tocando Z = 0.000 m y llegando exactamente a Y = ±1.750 m
            geo.add_beveled_box(
                bm,
                (sx, y_pad, 0.020),
                (0.28, 0.26, 0.040),
                bevel_width=0.005,
                bevel_segments=1,
                mat_idx=m["structural_steel"],
            )
            # Manguera hidráulica hacia chasis
            geo.add_catenary_hose(
                bm,
                (sx, sy * 1.25, 0.38),
                (sx, y_pad, 0.46),
                sag=0.07,
                radius=0.013,
                segs_length=8,
                segs_radial=6,
                add_fittings=is_cin,
                mat_hose_idx=m["rubber_hose"],
                mat_fitting_idx=m["brass"],
            )

    obj = geo.finish_bmesh_to_object(
        f"{ASSET_ID}_Stabilizers_Mesh",
        bm,
        mat_list,
        coll,
        parent=ctrl_stab,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )
    return ctrl_stab, obj


def _build_carriage_and_lift_stack(
    m: Dict[str, int],
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    root: bpy.types.Object,
    lod: str,
) -> Tuple[bpy.types.Object, bpy.types.Object]:
    """Crea CTRL_StackCarriage_SlideX (0,0,0.38) y su hijo CTRL_LiftStage_Z (-0.65,0,0.0) con 26 satélites Starlink V3."""
    ctrl_slide = geo.create_ctrl_empty(
        "CTRL_StackCarriage_SlideX",
        location=(0.0, 0.0, 0.38),
        coll=coll,
        parent=root,
        display_type="ARROWS",
        size=0.45,
    )

    is_cin = lod == "CINEMA"
    bseg = 2 if is_cin else 1
    cseg = 14 if is_cin else 8

    # --- 1. Carro deslizable (coordenadas locales respecto a CTRL_StackCarriage_SlideX en Z=0.38) ---
    bm_car = bmesh.new()
    for sy in (-1.06, 1.06):
        geo.add_structural_beam(
            bm_car,
            (-2.88, sy, 0.16),
            (1.62, sy, 0.16),
            profile="RHS",
            height=0.14,
            width=0.12,
            web_t=0.010,
            bevel_width=0.002 if is_cin else 0.0,
            mat_idx=m["spacex_slate"],
        )
        # Patines de rodamiento lineal sobre rieles
        for px in (-2.55, 1.25):
            geo.add_beveled_box(
                bm_car,
                (px, sy, 0.085),
                (0.32, 0.16, 0.10),
                bevel_width=0.006,
                bevel_segments=1,
                mat_idx=m["galvanized"],
            )
            if is_cin:
                for bx in (-0.10, 0.10):
                    geo.add_hex_bolt(
                        bm_car,
                        (px + bx, sy, 0.136),
                        normal=(0.0, 0.0, 1.0),
                        bolt_radius=0.009,
                        head_height=0.008,
                        mat_idx=m["brass"],
                    )

    # Travesaños del carro y tuercas de husillo
    for xx in (-2.80, -0.65, 1.50):
        geo.add_structural_beam(
            bm_car,
            (xx, -1.12, 0.16),
            (xx, 1.12, 0.16),
            profile="RHS",
            height=0.12,
            width=0.10,
            web_t=0.010,
            bevel_width=0.0,
            mat_idx=m["spacex_slate"],
        )

    # 4 torres guía verticales de la pila dentro del carro (Z_local: 0.18..4.15 -> Z_world: 0.56..4.53 < 4.58 HEPA)
    for tx in (-2.85, 1.55):
        for ty in (-1.10, 1.10):
            geo.add_structural_beam(
                bm_car,
                (tx, ty, 0.18),
                (tx, ty, 4.11),
                profile="RHS",
                height=0.10,
                width=0.10,
                web_t=0.009,
                bevel_width=0.0,
                mat_idx=m["galvanized"],
            )
    # Arriostramiento superior de las 4 torres (tope Z_local=4.15 -> Z_world=4.53 m)
    geo.add_structural_beam(bm_car, (-2.85, -1.10, 4.11), (1.55, -1.10, 4.11), profile="RHS", height=0.08, width=0.08, web_t=0.008, bevel_width=0.0, mat_idx=m["galvanized"])
    geo.add_structural_beam(bm_car, (-2.85, 1.10, 4.11), (1.55, 1.10, 4.11), profile="RHS", height=0.08, width=0.08, web_t=0.008, bevel_width=0.0, mat_idx=m["galvanized"])

    # Dos cilindros hidráulicos elevadores desde carro hacia la base de la mesa elevadora (Z_local=0.24)
    for sx in (-1.80, 0.50):
        geo.add_hydraulic_cylinder(
            bm_car,
            (sx, 0.0, 0.12),
            (sx, 0.0, 0.24),
            bore_radius=0.055,
            rod_radius=0.032,
            barrel_ratio=0.58,
            add_ports=is_cin,
            add_clevis=False,
            segs=cseg,
            mat_barrel_idx=m["caution_yellow"],
            mat_rod_idx=m["chrome_rod"],
            mat_collar_idx=m["structural_steel"],
            mat_brass_idx=m["brass"],
        )

    geo.finish_bmesh_to_object(
        f"{ASSET_ID}_StackCarriage_Mesh",
        bm_car,
        mat_list,
        coll,
        parent=ctrl_slide,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )

    # --- 2. Etapa vertical CTRL_LiftStage_Z (local (-0.65, 0.0, 0.0) respecto a SlideX -> rest_pose = 0.0 exacto!) ---
    ctrl_lift = geo.create_ctrl_empty(
        "CTRL_LiftStage_Z",
        location=(-0.65, 0.0, 0.0),
        coll=coll,
        parent=ctrl_slide,
        display_type="ARROWS",
        size=0.40,
    )

    bm_lift = bmesh.new()
    # Plataforma elevadora principal (4.46 x 2.08 x 0.09 m, Z_local 0.24..0.33 -> Z_world 0.62..0.71 en reposo)
    geo.add_beveled_box(
        bm_lift,
        (0.0, 0.0, 0.285),
        (4.46, 2.08, 0.09),
        bevel_width=0.008,
        bevel_segments=1,
        mat_idx=m["spacex_slate"],
    )
    # 4 collarines de guiado deslizantes abrazando las torres
    for cx in (-2.20, 2.20):
        for cy in (-1.10, 1.10):
            geo.add_beveled_box(
                bm_lift,
                (cx, cy, 0.295),
                (0.16, 0.16, 0.13),
                bevel_width=0.005,
                bevel_segments=1,
                mat_idx=m["caution_yellow"],
            )

    # Pila exacta de 26 satélites Starlink V3 (4.32 x 1.96 x 0.126 m, paso Z = 0.138 m -> +0.012 m hueco entre satélites)
    # Z_local base = 0.40 m -> Z_world_max en reposo = 0.38 + 0.40 + 25*0.138 + 0.058 = 4.288 m; en +0.18 m = 4.468 m (< 4.530 torres, < 4.580 HEPA)
    for k in range(26):
        sz = 0.40 + k * 0.138
        # Chasis principal achaflanado del satélite
        geo.add_beveled_box(
            bm_lift,
            (0.0, 0.0, sz),
            (4.12, 1.90, 0.052),
            bevel_width=0.010,
            bevel_segments=1,
            mat_idx=m["starlink_chassis"],
        )
        # 2 módulos de paneles solares azul oscuro plegados encima
        for px in (-1.00, 1.00):
            geo.add_beveled_box(
                bm_lift,
                (px, 0.0, sz + 0.040),
                (1.86, 1.72, 0.028),
                bevel_width=0.004 if is_cin else 0.0,
                bevel_segments=1,
                mat_idx=m["starlink_solar"],
            )
        # Bisagra central plateada y rieles de despliegue laterales
        geo.add_beveled_box(
            bm_lift,
            (0.0, 0.0, sz + 0.042),
            (0.11, 1.78, 0.032),
            bevel_width=0.0,
            bevel_segments=1,
            mat_idx=m["galvanized"],
        )
        for rx in (-2.11, 2.11):
            geo.add_beveled_box(
                bm_lift,
                (rx, 0.0, sz + 0.004),
                (0.085, 1.95, 0.064),
                bevel_width=0.003 if is_cin else 0.0,
                bevel_segments=1,
                mat_idx=m["galvanized"],
            )
            # Rodillos en los extremos de los rieles
            if is_cin:
                for ry in (-0.82, 0.82):
                    geo.add_cylinder_between(
                        bm_lift,
                        (rx - 0.04, ry, sz + 0.004),
                        (rx + 0.04, ry, sz + 0.004),
                        r0=0.034,
                        segs=8,
                        mat_idx=m["chrome_rod"],
                    )
        # 2 domos inferiores de propulsor/antena
        if is_cin:
            for dx in (-1.02, 1.02):
                geo.add_cylinder_between(
                    bm_lift,
                    (dx, 0.08, sz - 0.026),
                    (dx, 0.08, sz - 0.068),
                    r0=0.30,
                    r1=0.20,
                    segs=10,
                    mat_idx=m["spacex_slate"],
                )

    geo.finish_bmesh_to_object(
        f"{ASSET_ID}_LiftStage_Starlink26x",
        bm_lift,
        mat_list,
        coll,
        parent=ctrl_lift,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )
    return ctrl_slide, ctrl_lift


def build_asset(profile: str = "CINEMA") -> Dict[str, object]:
    prof = profile.upper()
    lod = "WEBGL" if prof == "WEBGL" else "CINEMA"

    geo.setup_metric_scene(clear_scene=True)
    coll, root = geo.create_asset_hierarchy(ASSET_ID, clear_existing=False)
    mat_list, m = _build_materials(profile="CINEMA")

    _build_base_frame_and_rails(m, mat_list, coll, root, lod=lod)
    _build_cleanroom_shroud_and_hvac(m, mat_list, coll, root, lod=lod)
    _build_stabilizers_node(m, mat_list, coll, root, lod=lod)
    _build_carriage_and_lift_stack(m, mat_list, coll, root, lod=lod)

    geo.ground_asset_to_z0(root)
    pbr.deduplicate_materials()

    spec_path = Path(config_paths.get_machinery_dossier_dir(ASSET_ID)) / "spec_3d.json"
    blend_path = Path(config_paths.get_machinery_blend_path(ASSET_ID, FAMILY))
    glb_path = Path(config_paths.get_machinery_glb_path(ASSET_ID))
    blend_path.parent.mkdir(parents=True, exist_ok=True)
    glb_path.parent.mkdir(parents=True, exist_ok=True)

    result: Dict[str, object] = {"profile": prof}

    if prof == "CINEMA":
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
        rep = audit.audit_blend_against_spec(spec_path)
        if rep["status"] != "PASS":
            raise RuntimeError(f"Auditoría CINEMA FAIL para {ASSET_ID}: {rep['errors']}")
        result["blend_path"] = str(blend_path)
        result["audit"] = rep
    else:
        pbr.clamp_materials_for_webgl()
        for o in bpy.context.view_layer.objects:
            o.select_set(o.type == "MESH" and not o.hide_viewport)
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
        v_res = validar_glb.inspect_glb(glb_path, max_triangles=60000)
        g_res = audit.verify_glb(glb_path, spec_path=spec_path, max_tris=60000)
        if v_res["status"] != "OK" or g_res["status"] != "PASS":
            raise RuntimeError(
                f"Validación GLB FAIL para {ASSET_ID}: validar={v_res}, verify={g_res['errors']}"
            )
        result["glb_path"] = str(glb_path)
        result["validar_glb"] = v_res
        result["verify_glb"] = g_res

    return result


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--profile", choices=("CINEMA", "WEBGL", "BOTH"), default="BOTH")
    args = ap.parse_args(argv)

    if args.profile in ("CINEMA", "BOTH"):
        res_c = build_asset("CINEMA")
        print(f"[{ASSET_ID}] CINEMA PASS: tris={res_c['audit']['triangles_perfil_b']}, bbox={res_c['audit']['actual_bbox_m']}")
    if args.profile in ("WEBGL", "BOTH"):
        res_w = build_asset("WEBGL")
        print(f"[{ASSET_ID}] WEBGL PASS: tris={res_w['verify_glb']['triangles']}, yup_bbox={res_w['verify_glb']['yup_bbox_m']['size']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
