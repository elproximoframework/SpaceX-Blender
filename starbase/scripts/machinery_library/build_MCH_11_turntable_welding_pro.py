#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_11_turntable_welding_pro.py
=====================================
Generador paramétrico 100% original (Python/BMesh) en Blender 5.1.2 para
`MCH_11_turntable_welding_pro` (Mesa giratoria motorizada de precisión de
Ø 10.20 m con corona dentada exterior, 4 accionamientos y 16 mordazas radiales).

Especificaciones clave:
  - Envolvente nominal: 10.200 m (X) x 10.200 m (Y) x 0.720 m (Z),
    base en Z = 0.000 m, origen en (0, 0, 0).
  - Rig `CTRL_Empty`: `CTRL_Turntable_RotateZ`, `CTRL_RadialClamps_16`.
  - Doble perfil paramétrico (`LODParams`, sin decimación destructiva):
    Perfil B `35,000–120,000` tris y Perfil A WebGL `< 60,000` tris.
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
from mathutils import Matrix, Vector

_THIS_DIR = Path(__file__).resolve().parent
_SCRIPTS_DIR = _THIS_DIR.parent
for _p in (str(_SCRIPTS_DIR), str(_THIS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import audit_machinery_asset as audit  # noqa: E402
import config_paths  # noqa: E402
import machinery_geo_utils as geo  # noqa: E402
import machinery_pbr_kit as pbr  # noqa: E402

_VALIDAR_DIR = (
    Path(config_paths.PROJECT_ROOT)
    / ".agents"
    / "skills"
    / "starbase-3d-pipeline"
    / "scripts"
)
if str(_VALIDAR_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDAR_DIR))
import validar_glb  # noqa: E402

ASSET_ID = "MCH_11_turntable_welding_pro"
FAMILY = "W2"
UV_SCALE = 0.5


@dataclass(frozen=True)
class LODParams:
    profile: str
    ring_segs: int
    slew_teeth: int
    pinion_teeth: int
    slew_bolts: int
    hub_bolts: int
    cyl_segs: int
    small_cyl_segs: int
    hose_len_segs: int
    hose_rad_segs: int
    motor_fins: int
    bevel_segs: int
    clamp_bolts: bool


def _get_lod(profile: str) -> LODParams:
    if profile.upper() == "WEBGL":
        return LODParams(
            profile="WEBGL",
            ring_segs=64,
            slew_teeth=64,
            pinion_teeth=12,
            slew_bolts=24,
            hub_bolts=12,
            cyl_segs=12,
            small_cyl_segs=8,
            hose_len_segs=6,
            hose_rad_segs=6,
            motor_fins=3,
            bevel_segs=1,
            clamp_bolts=False,
        )
    return LODParams(
        profile="CINEMA",
        ring_segs=96,
        slew_teeth=108,
        pinion_teeth=16,
        slew_bolts=48,
        hub_bolts=16,
        cyl_segs=18,
        small_cyl_segs=12,
        hose_len_segs=8,
        hose_rad_segs=8,
        motor_fins=6,
        bevel_segs=2,
        clamp_bolts=True,
    )


def _offset_bm(bm: bmesh.types.BMesh, offset: Tuple[float, float, float]) -> None:
    ox, oy, oz = offset
    if abs(ox) < 1e-9 and abs(oy) < 1e-9 and abs(oz) < 1e-9:
        return
    for v in bm.verts:
        v.co.x += ox
        v.co.y += oy
        v.co.z += oz


def _build_materials(profile: str) -> Tuple[List[bpy.types.Material], Dict[str, int]]:
    base = pbr.build_machinery_materials(profile=profile)
    mat_map = {
        "cast_iron": base["cast_iron"],
        "structural_steel": base["structural_steel"],
        "spacex_slate": base["spacex_slate"],
        "steel_304l": base["steel_304l"],
        "galvanized": base["galvanized"],
        "chrome_rod": base["chrome_rod"],
        "copper": base["copper"],
        "brass": base["brass"],
        "miller_blue": base["miller_blue"],
        "caution_yellow": base["caution_yellow"],
        "safety_red": base["safety_red"],
        "rubber_hose": base["rubber_hose"],
        "hazard_stripes": base["hazard_stripes"],
        "safety_sign": base["safety_sign"],
        "wll_plate": base["wll_plate"],
        "hmi_screen": base["hmi_screen"],
        "led_amber": base["led_amber"],
        "led_green": base["led_green"],
    }
    keys = list(mat_map.keys())
    return [mat_map[k] for k in keys], {k: i for i, k in enumerate(keys)}


def build_asset(profile: str = "CINEMA") -> Tuple[Path, Path | None]:
    prof = profile.upper()
    lod = _get_lod(prof)

    geo.setup_metric_scene(clear_scene=True)
    coll, root = geo.create_asset_hierarchy(ASSET_ID, clear_existing=False)
    mat_list, mi = _build_materials(prof)

    n_clamps = 16

    # ==========================================================================
    # 1. BASE ARAÑA FIJA, CORONA DENTADA EXTERIOR Y 4 MOTORES DE PIÑÓN
    # ==========================================================================
    bm_base = bmesh.new()

    # Pedestal central de base (Z = 0.000 .. 0.220 m)
    geo.add_cylinder_between(
        bm_base, (0.0, 0.0, 0.000), (0.0, 0.0, 0.040),
        r0=0.92, segs=lod.cyl_segs, bevel_caps=0.004, mat_idx=mi["cast_iron"],
    )
    geo._add_hollow_ring_solid(
        bm_base, Vector((0.0, 0.0, 0.130)), Vector((0.0, 0.0, 1.0)),
        outer_r=0.86, inner_r=0.66, thickness=0.180, segs=24, mat_idx=mi["spacex_slate"],
    )

    # 16 brazos radiales tipo I + anillo perimetral octogonal/hexadecagonal + 16 placas de anclaje al suelo
    for k in range(n_clamps):
        ang = math.radians(k * 22.5)
        ca, sa = math.cos(ang), math.sin(ang)

        geo.add_structural_beam(
            bm_base, (0.85 * ca, 0.85 * sa, 0.115), (4.65 * ca, 4.65 * sa, 0.115),
            profile="I", height=0.17, width=0.14, web_t=0.012,
            bevel_width=0.0, mat_idx=mi["cast_iron"],
        )

        # Anillo estructural perimetral inferior (R = 4.60 m, Z = 0.115 m)
        ang_next = math.radians(((k + 1) % n_clamps) * 22.5)
        geo.add_structural_beam(
            bm_base,
            (4.56 * ca, 4.56 * sa, 0.115),
            (4.56 * math.cos(ang_next), 4.56 * math.sin(ang_next), 0.115),
            profile="I", height=0.17, width=0.14, web_t=0.012,
            bevel_width=0.0, mat_idx=mi["spacex_slate"],
        )

        # Placa de anclaje al suelo en Z = 0.000 .. 0.032 m con pernos M30
        geo.add_beveled_box(
            bm_base, center=(4.56 * ca, 4.56 * sa, 0.016),
            dims=(0.36, 0.36, 0.032), rot_euler=(0.0, 0.0, ang),
            bevel_width=0.004, bevel_segments=1, mat_idx=mi["structural_steel"],
        )
        for bx in (-0.11, 0.11):
            for by in (-0.11, 0.11):
                px = 4.56 * ca + bx * ca - by * sa
                py = 4.56 * sa + bx * sa + by * ca
                geo.add_hex_bolt(
                    bm_base, pos=(px, py, 0.032), normal=(0.0, 0.0, 1.0),
                    bolt_radius=0.016, head_height=0.016, with_washer=False,
                    mat_idx=mi["galvanized"],
                )

    # Anillo intermedio de rigidez (R = 2.65 m, Z = 0.115 m)
    for k in range(n_clamps):
        a0 = math.radians(k * 22.5)
        a1 = math.radians(((k + 1) % n_clamps) * 22.5)
        geo.add_structural_beam(
            bm_base,
            (2.65 * math.cos(a0), 2.65 * math.sin(a0), 0.115),
            (2.65 * math.cos(a1), 2.65 * math.sin(a1), 0.115),
            profile="RHS", height=0.12, width=0.10, web_t=0.008,
            bevel_width=0.0, mat_idx=mi["structural_steel"],
        )

    # Pista inferior del rodamiento + Corona dentada exterior Ø 9.30 m (Z = 0.20..0.36 m)
    geo._add_hollow_ring_solid(
        bm_base, Vector((0.0, 0.0, 0.220)), Vector((0.0, 0.0, 1.0)),
        outer_r=4.66, inner_r=4.32, thickness=0.040, segs=lod.ring_segs,
        mat_idx=mi["cast_iron"],
    )
    geo.add_gear_or_sprocket(
        bm_base,
        center=(0.0, 0.0, 0.295),
        axis=(0.0, 0.0, 1.0),
        pitch_radius=4.650,
        teeth=lod.slew_teeth,
        thickness=0.110,
        bore_radius=4.340,
        hub_radius=4.340,
        is_sprocket=False,
        mat_idx=mi["structural_steel"],
    )
    geo.add_flanged_bolt_ring(
        bm_base, center=(0.0, 0.0, 0.235), normal=(0.0, 0.0, 1.0),
        flange_od=9.12, flange_id=8.68, flange_thick=0.020,
        pcd=8.92, bolt_count=lod.slew_bolts, bolt_radius=0.014,
        add_nuts=False, segs_ring=lod.ring_segs,
        mat_flange_idx=mi["cast_iron"], mat_bolt_idx=mi["galvanized"],
    )

    # 4 Accionamientos motorizados con piñón en diagonales 45°, 135°, 225°, 315°
    # R_ext = 5.85 m -> |X|=|Y| = 5.85 * 0.7071 = 4.136 m < 5.100 m (no expande el BBox!)
    for d_idx in range(4):
        ang = math.radians(45.0 + d_idx * 90.0)
        ca, sa = math.cos(ang), math.sin(ang)
        tx, ty = -sa, ca

        def _drv_pt(r_pos: float, t_off: float, z_pos: float) -> Tuple[float, float, float]:
            return (r_pos * ca + t_off * tx, r_pos * sa + t_off * ty, z_pos)

        # Brazo outrigger base desde R = 4.55 hasta R = 5.75 m (Z = 0.000 .. 0.140 m)
        geo.add_beveled_box(
            bm_base, center=_drv_pt(5.15, 0.0, 0.070), dims=(1.24, 0.56, 0.140),
            rot_euler=(0.0, 0.0, ang), bevel_width=0.008, bevel_segments=1,
            mat_idx=mi["cast_iron"],
        )
        geo.add_beveled_box(
            bm_base, center=_drv_pt(5.68, 0.0, 0.016), dims=(0.36, 0.62, 0.032),
            rot_euler=(0.0, 0.0, ang), bevel_width=0.004, bevel_segments=1,
            mat_idx=mi["structural_steel"],
        )

        # Piñón vertical en R = 4.89 m engranando en corona R = 4.65 m
        geo.add_gear_or_sprocket(
            bm_base,
            center=_drv_pt(4.89, 0.0, 0.295),
            axis=(0.0, 0.0, 1.0),
            pitch_radius=0.240,
            teeth=lod.pinion_teeth,
            thickness=0.115,
            bore_radius=0.060,
            hub_radius=0.100,
            is_sprocket=False,
            mat_idx=mi["galvanized"],
        )
        geo.add_cylinder_between(
            bm_base, _drv_pt(4.89, 0.0, 0.140), _drv_pt(4.89, 0.0, 0.375),
            r0=0.055, segs=lod.small_cyl_segs, bevel_caps=0.004, mat_idx=mi["chrome_rod"],
        )

        # Reductor planetario y guarda protectora amarilla bajo Z=0.41 m (despeje libre bajo plato R=5.10 m)
        geo.add_cylinder_between(
            bm_base, _drv_pt(5.26, 0.0, 0.140), _drv_pt(5.26, 0.0, 0.405),
            r0=0.19, segs=lod.cyl_segs, bevel_caps=0.008, mat_idx=mi["cast_iron"],
        )
        geo.add_beveled_box(
            bm_base, center=_drv_pt(4.94, 0.0, 0.382), dims=(0.44, 0.48, 0.035),
            rot_euler=(0.0, 0.0, ang), bevel_width=0.005, bevel_segments=1,
            mat_idx=mi["caution_yellow"],
        )
        geo.add_beveled_box(
            bm_base, center=_drv_pt(5.16, 0.0, 0.295), dims=(0.04, 0.48, 0.17),
            rot_euler=(0.0, 0.0, ang), bevel_width=0.004, bevel_segments=1,
            mat_idx=mi["hazard_stripes"],
        )

        # Motor eléctrico horizontal con aletas de refrigeración en R = 5.30 .. 5.82 m (despeje >= 60 mm del plato)
        geo.add_cylinder_between(
            bm_base, _drv_pt(5.28, 0.0, 0.45), _drv_pt(5.76, 0.0, 0.45),
            r0=0.165, segs=lod.cyl_segs, bevel_caps=0.010, mat_idx=mi["miller_blue"],
        )
        for fi in range(lod.motor_fins):
            rf = 5.34 + (0.36 * fi) / max(1, lod.motor_fins - 1)
            geo.add_cylinder_between(
                bm_base, _drv_pt(rf - 0.010, 0.0, 0.45), _drv_pt(rf + 0.010, 0.0, 0.45),
                r0=0.182, segs=lod.cyl_segs, bevel_caps=0.0, mat_idx=mi["cast_iron"],
            )
        # Tapa trasera de ventilador + encoder
        geo.add_cylinder_between(
            bm_base, _drv_pt(5.76, 0.0, 0.45), _drv_pt(5.84, 0.0, 0.45),
            r0=0.140, r1=0.110, segs=lod.cyl_segs, bevel_caps=0.006, mat_idx=mi["spacex_slate"],
        )
        geo.add_cylinder_between(
            bm_base, _drv_pt(5.84, 0.0, 0.45), _drv_pt(5.88, 0.0, 0.45),
            r0=0.055, segs=lod.small_cyl_segs, bevel_caps=0.003, mat_idx=mi["chrome_rod"],
        )

        # Caja de bornes NEMA + LEDs + E-stop + manguera conduit al bastidor
        geo.add_beveled_box(
            bm_base, center=_drv_pt(5.48, 0.24, 0.46), dims=(0.22, 0.16, 0.22),
            rot_euler=(0.0, 0.0, ang), bevel_width=0.005, bevel_segments=1,
            mat_idx=mi["spacex_slate"],
        )
        geo.add_cylinder_between(
            bm_base, _drv_pt(5.48, 0.24, 0.57), _drv_pt(5.48, 0.24, 0.61),
            r0=0.022, segs=8, mat_idx=mi["led_green"],
        )
        geo.add_cylinder_between(
            bm_base, _drv_pt(5.48, 0.24, 0.61), _drv_pt(5.48, 0.24, 0.65),
            r0=0.022, segs=8, mat_idx=mi["led_amber"],
        )
        geo.add_cylinder_between(
            bm_base, _drv_pt(5.48, 0.32, 0.48), _drv_pt(5.48, 0.36, 0.48),
            r0=0.024, segs=8, bevel_caps=0.003, mat_idx=mi["safety_red"],
        )
        geo.add_catenary_hose(
            bm_base,
            _drv_pt(5.40, 0.24, 0.35),
            _drv_pt(4.56, 0.18, 0.14),
            sag=0.12,
            radius=0.016,
            segs_length=lod.hose_len_segs,
            segs_radial=lod.hose_rad_segs,
            mat_hose_idx=mi["rubber_hose"],
            mat_fitting_idx=mi["brass"],
        )

    geo.finish_bmesh_to_object(
        "MCH_11_Base_SlewGear_Drives",
        bm_base,
        mat_list,
        coll,
        parent=root,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
        sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 2. TORRETA CENTRAL SLIP-RING DE POTENCIA/GAS Y GABINETE (Z = 0.00..0.720 m)
    # ==========================================================================
    bm_slip = bmesh.new()
    # Cuerpo cilíndrico de acero inoxidable 304L (Z = 0.22 .. 0.66 m)
    geo.add_cylinder_between(
        bm_slip, (0.0, 0.0, 0.22), (0.0, 0.0, 0.66),
        r0=0.72, segs=lod.cyl_segs, bevel_caps=0.010, mat_idx=mi["steel_304l"],
    )
    # Anillos de cobre y latón del colector rotativo de 1500 A visibles en banda superior
    for zr in (0.44, 0.50, 0.56):
        geo.add_cylinder_between(
            bm_slip, (0.0, 0.0, zr - 0.018), (0.0, 0.0, zr + 0.018),
            r0=0.745, segs=lod.cyl_segs, bevel_caps=0.002,
            mat_idx=mi["copper"] if zr != 0.50 else mi["brass"],
        )
    # Tapa superior abombada/biselada alcanzando exacto Z = 0.720 m
    geo.add_cylinder_between(
        bm_slip, (0.0, 0.0, 0.66), (0.0, 0.0, 0.720),
        r0=0.76, r1=0.68, segs=lod.cyl_segs, bevel_caps=0.008, mat_idx=mi["cast_iron"],
    )
    geo.add_flanged_bolt_ring(
        bm_slip, center=(0.0, 0.0, 0.675), normal=(0.0, 0.0, 1.0),
        flange_od=1.48, flange_id=1.18, flange_thick=0.015,
        pcd=1.34, bolt_count=lod.hub_bolts, bolt_radius=0.012,
        add_nuts=False, segs_ring=lod.cyl_segs,
        mat_flange_idx=mi["spacex_slate"], mat_bolt_idx=mi["galvanized"],
    )
    # Gabinete HMI lateral (-Y) + manómetros Ar/He + E-Stop + placas WLL 250T
    geo.add_beveled_box(
        bm_slip, center=(0.0, -0.74, 0.58), dims=(0.46, 0.14, 0.22),
        bevel_width=0.006, bevel_segments=1, mat_idx=mi["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_slip, center=(-0.08, -0.815, 0.60), dims=(0.24, 0.016, 0.12),
        bevel_width=0.002, bevel_segments=1, mat_idx=mi["hmi_screen"],
    )
    geo.add_cylinder_between(
        bm_slip, (0.14, -0.81, 0.60), (0.14, -0.84, 0.60),
        r0=0.024, segs=8, bevel_caps=0.003, mat_idx=mi["safety_red"],
    )
    geo.add_beveled_box(
        bm_slip, center=(0.0, 0.75, 0.58), dims=(0.36, 0.03, 0.14),
        bevel_width=0.003, bevel_segments=1, mat_idx=mi["wll_plate"],
    )
    geo.add_beveled_box(
        bm_slip, center=(0.75, 0.0, 0.58), dims=(0.03, 0.36, 0.16),
        bevel_width=0.003, bevel_segments=1, mat_idx=mi["safety_sign"],
    )

    geo.finish_bmesh_to_object(
        "MCH_11_SlipRing_PowerCabinet",
        bm_slip,
        mat_list,
        coll,
        parent=root,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
        sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 3. CTRL_Turntable_RotateZ (Plato Ø 10.20 m, anillos datum Ø 9.00 m, T-slots)
    # ==========================================================================
    table_pivot = (0.0, 0.0, 0.360)
    ctrl_table = geo.create_ctrl_empty(
        "CTRL_Turntable_RotateZ",
        location=table_pivot,
        coll=coll,
        parent=root,
        display_type="ARROWS",
        size=0.65,
    )
    con_table = ctrl_table.constraints.new(type="LIMIT_ROTATION")
    con_table.owner_space = "LOCAL"
    con_table.use_limit_z = True
    con_table.min_z = math.radians(-180.0)
    con_table.max_z = math.radians(180.0)

    bm_deck = bmesh.new()
    # Pista superior del rodamiento (Z = 0.36 .. 0.42 m)
    geo._add_hollow_ring_solid(
        bm_deck, Vector((0.0, 0.0, 0.390)), Vector((0.0, 0.0, 1.0)),
        outer_r=4.72, inner_r=4.34, thickness=0.060, segs=lod.ring_segs,
        mat_idx=mi["cast_iron"],
    )
    # Plato giratorio principal Ø 10.200 m (R_out = 5.100, R_in = 0.90, Z = 0.420 .. 0.560 m)
    geo._add_hollow_ring_solid(
        bm_deck, Vector((0.0, 0.0, 0.490)), Vector((0.0, 0.0, 1.0)),
        outer_r=5.100, inner_r=0.900, thickness=0.140, segs=lod.ring_segs,
        mat_idx=mi["spacex_slate"],
    )
    # Bisel/faldón inferior perimetral del plato
    geo._add_hollow_ring_solid(
        bm_deck, Vector((0.0, 0.0, 0.415)), Vector((0.0, 0.0, 1.0)),
        outer_r=5.060, inner_r=4.850, thickness=0.025, segs=lod.ring_segs,
        mat_idx=mi["structural_steel"],
    )
    # Anillo datum mecanizado Ø 9.000 m (R = 4.50 m, 304L) + anillos Ø 7.40 m y Ø 5.80 m
    geo._add_hollow_ring_solid(
        bm_deck, Vector((0.0, 0.0, 0.570)), Vector((0.0, 0.0, 1.0)),
        outer_r=4.540, inner_r=4.420, thickness=0.020, segs=lod.ring_segs,
        mat_idx=mi["steel_304l"],
    )
    for r_ref in (3.70, 2.90):
        geo._add_hollow_ring_solid(
            bm_deck, Vector((0.0, 0.0, 0.566)), Vector((0.0, 0.0, 1.0)),
            outer_r=r_ref + 0.045, inner_r=r_ref - 0.045, thickness=0.012, segs=lod.ring_segs,
            mat_idx=mi["galvanized"],
        )

    # 16 costillas radiales inferiores + 16 guías radiales T-slot + topes perimetrales hazard
    for k in range(n_clamps):
        ang = math.radians(k * 22.5)
        ca, sa = math.cos(ang), math.sin(ang)
        # Costilla inferior bajo plato (Z = 0.39 m)
        geo.add_structural_beam(
            bm_deck, (1.00 * ca, 1.00 * sa, 0.39), (4.35 * ca, 4.35 * sa, 0.39),
            profile="I", height=0.08, width=0.08, web_t=0.008,
            bevel_width=0.0, mat_idx=mi["structural_steel"],
        )
        # Guía T-slot radial superior (R = 1.05 .. 4.42 m, Z = 0.572 m)
        geo.add_structural_beam(
            bm_deck, (1.05 * ca, 1.05 * sa, 0.572), (4.42 * ca, 4.42 * sa, 0.572),
            profile="U", height=0.09, width=0.04, web_t=0.008,
            roll_deg=90.0, bevel_width=0.0, mat_idx=mi["structural_steel"],
        )
        # Franja hazard perimetral en canto del plato
        geo.add_beveled_box(
            bm_deck, center=(5.075 * ca, 5.075 * sa, 0.490),
            dims=(0.045, 0.32, 0.11), rot_euler=(0.0, 0.0, ang),
            bevel_width=0.003, bevel_segments=1, mat_idx=mi["hazard_stripes"],
        )

    # 4 zapatas de retorno de masa de cobre + 4 cáncamos de izado en el plato
    for d_idx in range(4):
        ang_cu = math.radians(d_idx * 90.0 + 11.25)
        geo.add_beveled_box(
            bm_deck, center=(2.20 * math.cos(ang_cu), 2.20 * math.sin(ang_cu), 0.580),
            dims=(0.24, 0.16, 0.040), rot_euler=(0.0, 0.0, ang_cu),
            bevel_width=0.004, bevel_segments=1, mat_idx=mi["copper"],
        )
        ang_lug = math.radians(d_idx * 90.0 + 33.75)
        geo.add_beveled_box(
            bm_deck, center=(4.92 * math.cos(ang_lug), 4.92 * math.sin(ang_lug), 0.600),
            dims=(0.14, 0.06, 0.080), rot_euler=(0.0, 0.0, ang_lug),
            bevel_width=0.004, bevel_segments=1, mat_idx=mi["safety_red"],
        )

    _offset_bm(bm_deck, (-table_pivot[0], -table_pivot[1], -table_pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_11_RotatingDeck_TSlots",
        bm_deck,
        mat_list,
        coll,
        parent=ctrl_table,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
        sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 4. 16 BASES FIJAS DE MORDAZA + CTRL_RadialClamps_16 (Z hasta 0.720 m)
    # ==========================================================================
    bm_clamp_bases = bmesh.new()
    for k in range(n_clamps):
        ang = math.radians(k * 22.5)
        ca, sa = math.cos(ang), math.sin(ang)
        tx, ty = -sa, ca

        # Cuerpo en C fijo de cada mordaza (R = 4.78 m, Z_world = 0.56 .. 0.655 m)
        geo.add_beveled_box(
            bm_clamp_bases, center=(4.78 * ca, 4.78 * sa, 0.605),
            dims=(0.42, 0.18, 0.090), rot_euler=(0.0, 0.0, ang),
            bevel_width=0.006, bevel_segments=1, mat_idx=mi["cast_iron"],
        )
        # Camisa compacta del actuador hidráulico lateral
        geo.add_cylinder_between(
            bm_clamp_bases,
            (4.92 * ca, 4.92 * sa, 0.560),
            (4.92 * ca, 4.92 * sa, 0.645),
            r0=0.052, segs=lod.small_cyl_segs, bevel_caps=0.003, mat_idx=mi["caution_yellow"],
        )
        # Racor SAE de latón + manguera corta hacia el plato
        geo.add_cylinder_between(
            bm_clamp_bases,
            (4.92 * ca + tx * 0.05, 4.92 * sa + ty * 0.05, 0.610),
            (4.92 * ca + tx * 0.09, 4.92 * sa + ty * 0.09, 0.610),
            r0=0.014, segs=6, mat_idx=mi["brass"],
        )
        geo.add_catenary_hose(
            bm_clamp_bases,
            (4.92 * ca + tx * 0.09, 4.92 * sa + ty * 0.09, 0.610),
            (4.32 * ca + tx * 0.10, 4.32 * sa + ty * 0.10, 0.568),
            sag=0.01,
            radius=0.011,
            segs_length=5,
            segs_radial=6,
            add_fittings=True,
            fitting_radius=0.017,
            fitting_len=0.030,
            mat_hose_idx=mi["rubber_hose"],
            mat_fitting_idx=mi["brass"],
        )
        if lod.clamp_bolts:
            for bx in (-0.14, 0.14):
                geo.add_hex_bolt(
                    bm_clamp_bases,
                    pos=((4.78 + bx) * ca, (4.78 + bx) * sa, 0.650),
                    normal=(0.0, 0.0, 1.0),
                    bolt_radius=0.012, head_height=0.012, with_washer=False,
                    mat_idx=mi["galvanized"],
                )

    _offset_bm(bm_clamp_bases, (-table_pivot[0], -table_pivot[1], -table_pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_11_ClampHousings_16x",
        bm_clamp_bases,
        mat_list,
        coll,
        parent=ctrl_table,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
        sharp_angle_deg=35.0,
    )

    clamps_local_rel = (0.0, 0.0, 0.200)  # Z_world = 0.560 m
    clamps_world_pivot = (0.0, 0.0, 0.560)
    ctrl_clamps = geo.create_ctrl_empty(
        "CTRL_RadialClamps_16",
        location=clamps_local_rel,
        coll=coll,
        parent=ctrl_table,
        display_type="ARROWS",
        size=0.45,
    )
    con_clamps = ctrl_clamps.constraints.new(type="LIMIT_LOCATION")
    con_clamps.owner_space = "LOCAL"
    con_clamps.use_min_z = True
    con_clamps.use_max_z = True
    con_clamps.min_z = clamps_local_rel[2] - 0.02
    con_clamps.max_z = clamps_local_rel[2] + 0.08

    bm_clamps = bmesh.new()
    for k in range(n_clamps):
        ang = math.radians(k * 22.5)
        ca, sa = math.cos(ang), math.sin(ang)

        # Vástago cromado guía/husillo (Z_world = 0.58 .. 0.71 m)
        geo.add_cylinder_between(
            bm_clamps, (4.92 * ca, 4.92 * sa, 0.580), (4.92 * ca, 4.92 * sa, 0.715),
            r0=0.026, segs=lod.small_cyl_segs, bevel_caps=0.003, mat_idx=mi["chrome_rod"],
        )
        # Brazo mordaza en voladizo hacia el anillo Ø 9.00 m (R = 4.46 .. 4.96 m, Z_top = 0.720 m exacto!)
        geo.add_beveled_box(
            bm_clamps, center=(4.71 * ca, 4.71 * sa, 0.692),
            dims=(0.50, 0.14, 0.056), rot_euler=(0.0, 0.0, ang),
            bevel_width=0.005, bevel_segments=1, mat_idx=mi["caution_yellow"],
        )
        # Zapata dentada de contacto cobre/acero sobre borde R = 4.50 m
        geo.add_beveled_box(
            bm_clamps, center=(4.50 * ca, 4.50 * sa, 0.650),
            dims=(0.11, 0.12, 0.036), rot_euler=(0.0, 0.0, ang),
            bevel_width=0.003, bevel_segments=1, mat_idx=mi["copper"],
        )

    _offset_bm(bm_clamps, (-clamps_world_pivot[0], -clamps_world_pivot[1], -clamps_world_pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_11_RadialClamps_16x",
        bm_clamps,
        mat_list,
        coll,
        parent=ctrl_clamps,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
        sharp_angle_deg=35.0,
    )

    # Aterrizar en Z = 0.000 m, deduplicar materiales y auditar
    geo.ground_asset_to_z0(root, tolerance=1e-4)
    pbr.deduplicate_materials()
    bpy.context.view_layer.update()

    bounds = geo.compute_hierarchy_bounds(root)
    print(f"[{ASSET_ID}] ({prof}) Bounds size={bounds['size']}, min_z={bounds['min'][2]:.4f}")

    blend_path = Path(config_paths.get_machinery_blend_path(ASSET_ID, FAMILY))
    glb_path = Path(config_paths.get_machinery_glb_path(ASSET_ID))
    spec_path = Path(config_paths.get_machinery_dossier_dir(ASSET_ID)) / "spec_3d.json"

    if prof == "CINEMA":
        blend_path.parent.mkdir(parents=True, exist_ok=True)
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
        rep = audit.audit_blend_against_spec(spec_path)
        print(f"[{ASSET_ID}] Audit CINEMA: status={rep['status']}, tris={rep['triangles_perfil_b']}, uv={rep['uv_pct']}%")
        if rep["status"] != "PASS":
            raise RuntimeError(f"Audit FAIL for {ASSET_ID}: {rep['errors']}")
        return blend_path, None

    pbr.clamp_materials_for_webgl()
    pbr.deduplicate_materials()
    bpy.ops.object.select_all(action="DESELECT")
    for obj in coll.all_objects:
        if obj.type in ("MESH", "EMPTY"):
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
    v_res = validar_glb.inspect_glb(glb_path, max_triangles=60000)
    g_res = audit.verify_glb(glb_path, spec_path=spec_path, max_tris=60000)
    print(f"[{ASSET_ID}] GLB: validar={v_res['status']}, verify_glb={g_res['status']}, tris={g_res['triangles']}")
    if v_res["status"] != "OK" or g_res["status"] != "PASS":
        raise RuntimeError(f"GLB check FAIL for {ASSET_ID}: {v_res} | {g_res['errors']}")
    return blend_path, glb_path


def main() -> int:
    argv = sys.argv[1:]
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--profile", choices=("CINEMA", "WEBGL", "BOTH"), default="BOTH")
    args = ap.parse_args(argv)

    if args.profile in ("CINEMA", "BOTH"):
        build_asset("CINEMA")
    if args.profile in ("WEBGL", "BOTH"):
        build_asset("WEBGL")
    return 0


if __name__ == "__main__":
    sys.exit(main())
