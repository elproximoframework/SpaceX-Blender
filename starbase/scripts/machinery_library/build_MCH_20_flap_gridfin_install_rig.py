#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_20_flap_gridfin_install_rig.py
========================================
Generador paramétrico 100% original (Python/BMesh) en Blender 5.1.2 para
`MCH_20_flap_gridfin_install_rig` (Rig hidráulico basculante para Ship Flaps y Booster Grid Fins V3).

Especificaciones clave:
  - Envolvente nominal (pose reposo): 5.20 m (X) x 3.20 m (Y) x 3.60 m (Z), base Z = 0.000 m.
  - Interfaces reales: 4 Ship Flaps (V3 clevis + cunas V acolchadas UHMW-PE ajustables 3.0-8.0 m)
    y 3 Booster V3 Grid Fins (brida adaptadora Ø 0.88 m con 12 pernos en PCD 0.78 m).
  - Rig: `CTRL_Empty` (`CTRL_TiltCradle_Pitch`, `CTRL_LevelingJacks_4`, `CTRL_LiftBeam_Adjust`)
    + Armature auxiliar `Rig_MCH_20_flap_gridfin_install_rig` (`DAMPED_TRACK` cilindros hidráulicos).
  - Doble perfil: `--profile CINEMA|WEBGL|BOTH` (por defecto `BOTH`).
"""

from __future__ import annotations

import argparse
import math
import sys
sys.dont_write_bytecode = True
from pathlib import Path
from typing import Dict, List, Tuple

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

ASSET_ID = "MCH_20_flap_gridfin_install_rig"
FAMILY = "W4"
UV_SCALE = 0.5


def _build_materials(profile: str) -> Tuple[List[bpy.types.Material], Dict[str, int]]:
    base = pbr.build_machinery_materials(profile=profile)
    uhmw_blue = pbr.make_organic_workshop_mat(
        "MCH_Mat_UHMW_Blue",
        hex_color="#185C8A",
        roughness=0.62,
        bump_scale=28.0,
        bump_strength=0.03,
        profile=profile,
    )
    mat_map = {
        "spacex_slate": base["spacex_slate"],
        "caution_yellow": base["caution_yellow"],
        "liebherr_yellow": base["liebherr_yellow"],
        "spacex_white": base["spacex_white"],
        "chrome_rod": base["chrome_rod"],
        "structural_steel": base["structural_steel"],
        "cast_iron": base["cast_iron"],
        "steel_304l": base["steel_304l"],
        "brass": base["brass"],
        "rubber_hose": base["rubber_hose"],
        "rubber_tire": base["rubber_tire"],
        "foam_dark": base["foam_dark"],
        "uhmw_blue": uhmw_blue,
        "wire_rope": base["wire_rope"],
        "hmi_screen": base["hmi_screen"],
        "led_amber": base["led_amber"],
        "led_green": base["led_green"],
        "safety_red": base["safety_red"],
        "hazard_stripes": base["hazard_stripes"],
        "wll_plate": base["wll_plate"],
        "safety_sign": base["safety_sign"],
    }
    keys = list(mat_map.keys())
    return [mat_map[k] for k in keys], {k: i for i, k in enumerate(keys)}


def _add_bogie_caster(
    bm: bmesh.types.BMesh,
    center_xy: Tuple[float, float],
    mats: Dict[str, int],
    segs: int,
    tread_lugs: int,
) -> None:
    """Rueda industrial doble (bogie) con soporte de giro y placa empernada (Z=0.000..0.320 m)."""
    cx, cy = center_xy
    wheel_r = 0.140
    # Dos ruedas gemelas en X = ±0.065
    for sx in (-0.068, 0.068):
        geo.add_wheel_tire_assembly(
            bm,
            center=(cx + sx, cy, wheel_r),
            axis=(1.0, 0.0, 0.0),
            outer_radius=wheel_r,
            width=0.082,
            rim_radius_ratio=0.56,
            tread_lugs=tread_lugs,
            segs=segs,
            mat_tire_idx=mats["rubber_tire"],
            mat_rim_idx=mats["cast_iron"],
            mat_bolt_idx=mats["steel_304l"],
        )
    # Eje central y horquilla pesada
    geo.add_cylinder_between(
        bm, (cx - 0.13, cy, wheel_r), (cx + 0.13, cy, wheel_r),
        r0=0.024, segs=12, bevel_caps=0.004, mat_idx=mats["steel_304l"],
    )
    for sx in (-0.125, 0.0, 0.125):
        geo.add_beveled_box(
            bm, center=(cx + sx, cy, 0.215), dims=(0.022, 0.16, 0.165),
            bevel_width=0.004, bevel_segments=1, mat_idx=mats["cast_iron"],
        )
    # Corona giratoria y placa superior (Z = 0.30..0.33 m)
    geo.add_cylinder_between(
        bm, (cx, cy, 0.285), (cx, cy, 0.315), r0=0.115, r1=0.125,
        segs=max(14, segs), bevel_caps=0.003, mat_idx=mats["steel_304l"],
    )
    geo.add_beveled_box(
        bm, center=(cx, cy, 0.328), dims=(0.28, 0.28, 0.026),
        bevel_width=0.004, bevel_segments=1, mat_idx=mats["cast_iron"],
    )


def _add_cylinder_split_meshes(
    side_tag: str,
    p_base: Vector,
    p_tip: Vector,
    mats: Dict[str, int],
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    barrel_bone: str,
    rod_bone: str,
    arm_obj: bpy.types.Object,
    segs: int,
) -> Tuple[bpy.types.Object, bpy.types.Object]:
    """Crea camisa y vástago cromado por separado, ligados a huesos de tracking DAMPED_TRACK."""
    axis = p_tip - p_base
    total_len = axis.length
    bore_r = 0.075
    rod_r = 0.042
    # Dimensionado para todo el recorrido 0°-90° (min_dist=0.7709 m @ 30°, max_dist=1.2376 m @ 90°)
    clevis_len = 0.085
    barrel_len = 0.580
    rod_len = 0.580
    collar_len = 0.044

    # 1) Camisa del cilindro en espacio local de barrel_bone (eje +Y en espacio de hueso)
    bm_b = bmesh.new()
    # Horquilla base (Y = 0 .. clevis_len)
    geo.add_cylinder_between(
        bm_b, (-0.065, clevis_len * 0.55, 0.0), (0.065, clevis_len * 0.55, 0.0),
        r0=bore_r * 0.72, segs=12, bevel_caps=0.005, mat_idx=mats["cast_iron"],
    )
    geo.add_cylinder_between(
        bm_b, (-0.085, clevis_len * 0.55, 0.0), (0.085, clevis_len * 0.55, 0.0),
        r0=bore_r * 0.36, segs=10, mat_idx=mats["chrome_rod"],
    )
    # Camisa principal
    geo.add_cylinder_between(
        bm_b, (0.0, clevis_len, 0.0), (0.0, clevis_len + barrel_len, 0.0),
        r0=bore_r, segs=segs, bevel_caps=0.006, mat_idx=mats["caution_yellow"],
    )
    # Collarín prensaestopas
    geo.add_cylinder_between(
        bm_b,
        (0.0, clevis_len + barrel_len - collar_len * 0.7, 0.0),
        (0.0, clevis_len + barrel_len + collar_len * 0.45, 0.0),
        r0=bore_r * 1.15, segs=segs, bevel_caps=0.006, mat_idx=mats["cast_iron"],
    )
    # Bloque válvula contrabalance + 2 puertos SAE de latón
    geo.add_beveled_box(
        bm_b, center=(bore_r + 0.025, clevis_len + 0.14, 0.0), dims=(0.055, 0.11, 0.085),
        bevel_width=0.005, bevel_segments=1, mat_idx=mats["cast_iron"],
    )
    for t_p in (0.14, 0.86):
        py = clevis_len + barrel_len * t_p
        geo.add_cylinder_between(
            bm_b, (bore_r * 0.92, py, 0.0), (bore_r * 1.35, py, 0.0),
            r0=0.018, segs=6, bevel_caps=0.002, mat_idx=mats["brass"],
        )

    obj_barrel = geo.finish_bmesh_to_object(
        f"MCH_20_HydCyl_Barrel_{side_tag}",
        bm_b,
        mat_list,
        coll,
        parent=None,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )
    geo.bind_object_to_bone(obj_barrel, arm_obj, barrel_bone)
    # En Blender parent_type='BONE' ubica el origen en la cola (tail) del hueso;
    # desplazamos -0.15 en Y local para fijar el origen exactamente en la cabeza (head).
    obj_barrel.location = (0.0, -0.15, 0.0)

    # 2) Vástago cromado en espacio local de rod_bone (desde origen punta hacia +Y hasta camisa)
    bm_r = bmesh.new()
    geo.add_cylinder_between(
        bm_r, (-0.055, clevis_len * 0.55, 0.0), (0.055, clevis_len * 0.55, 0.0),
        r0=rod_r * 1.35, segs=12, bevel_caps=0.004, mat_idx=mats["cast_iron"],
    )
    geo.add_cylinder_between(
        bm_r, (-0.075, clevis_len * 0.55, 0.0), (0.075, clevis_len * 0.55, 0.0),
        r0=rod_r * 0.65, segs=10, mat_idx=mats["steel_304l"],
    )
    geo.add_cylinder_between(
        bm_r, (0.0, clevis_len, 0.0), (0.0, clevis_len + rod_len, 0.0),
        r0=rod_r, segs=segs, bevel_caps=0.004, mat_idx=mats["chrome_rod"],
    )

    obj_rod = geo.finish_bmesh_to_object(
        f"MCH_20_HydCyl_Rod_{side_tag}",
        bm_r,
        mat_list,
        coll,
        parent=None,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )
    geo.bind_object_to_bone(obj_rod, arm_obj, rod_bone)
    obj_rod.location = (0.0, -0.15, 0.0)
    return obj_barrel, obj_rod


def _build_single_profile(profile: str) -> Tuple[Path, Path | None]:
    prof = profile.upper()
    is_cinema = prof == "CINEMA"
    segs_cyl = 22 if is_cinema else 12
    segs_hose = 18 if is_cinema else 10
    bevel_seg = 2 if is_cinema else 1
    tread_lugs = 12 if is_cinema else 0
    drag_pitch = 0.075 if is_cinema else 0.13

    geo.setup_metric_scene(clear_scene=True)
    mat_list, mats = _build_materials(prof)
    coll, root = geo.create_asset_hierarchy(ASSET_ID, clear_existing=False)

    # ------------------------------------------------------------------
    # 1. CHASIS H-FRAME I-BEAM, TORRES TRUNNION, PÓRTICO, HPU Y BARANDILLA
    #    Envolvente: X: -2.600..+2.600 (5.20 m), Y: -1.600..+1.600 (3.20 m), Z: 0..3.600 m
    # ------------------------------------------------------------------
    bm_base = bmesh.new()
    z_beam = 0.44  # Centro de vigas I W250 (Z = 0.32..0.56 m)

    # Largueros principales en H (X = -2.45..+2.45, Y = ±1.05 m)
    for sy in (-1.05, 1.05):
        geo.add_structural_beam(
            bm_base, (-2.45, sy, z_beam), (2.45, sy, z_beam),
            profile="I", height=0.24, width=0.16, web_t=0.014, flange_t=0.018,
            bevel_width=0.002, mat_idx=mats["spacex_slate"],
        )
    # Vigas transversales de H-frame en X = ±2.40, ±0.85 (despejan cunas V en ±1.98 durante giro 90°)
    for tx in (-2.40, -0.85, 0.85, 2.40):
        geo.add_structural_beam(
            bm_base, (tx, -1.05, z_beam), (tx, 1.05, z_beam),
            profile="I", height=0.22, width=0.14, web_t=0.012, flange_t=0.016,
            bevel_width=0.002, mat_idx=mats["spacex_slate"],
        )
    # Extensiones transversales hacia estabilizadores de esquina (X = ±2.42, Y = ±1.42)
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            geo.add_structural_beam(
                bm_base, (sx * 2.38, sy * 1.05, z_beam), (sx * 2.42, sy * 1.42, z_beam),
                profile="RHS", height=0.20, width=0.18, web_t=0.012,
                bevel_width=0.003, mat_idx=mats["spacex_slate"],
            )
            # Carcasa de gato estabilizador en las 4 esquinas (llega a X=±2.600, Y=±1.600)
            geo.add_beveled_box(
                bm_base, center=(sx * 2.42, sy * 1.42, 0.42), dims=(0.24, 0.24, 0.36),
                bevel_width=0.008, bevel_segments=bevel_seg, mat_idx=mats["caution_yellow"],
            )
            geo.add_beveled_box(
                bm_base, center=(sx * 2.42, sy * 1.42, 0.30), dims=(0.25, 0.25, 0.08),
                bevel_width=0.004, bevel_segments=1, mat_idx=mats["hazard_stripes"],
            )

    # Bolsillos para carretilla elevadora (forklift pockets) en vigas laterales
    for fx in (-0.65, 0.65):
        geo.add_structural_beam(
            bm_base, (fx, -1.16, 0.30), (fx, 1.16, 0.30),
            profile="RHS", height=0.10, width=0.22, web_t=0.010,
            bevel_width=0.002, mat_idx=mats["structural_steel"],
        )

    # Lanza de remolque A-frame plegada vertical en -X (anclada al larguero -2.40)
    geo.add_structural_beam(
        bm_base, (-2.40, -0.35, 0.44), (-2.55, 0.0, 1.15),
        profile="RHS", height=0.06, width=0.06, web_t=0.006,
        bevel_width=0.002, mat_idx=mats["caution_yellow"],
    )
    geo.add_structural_beam(
        bm_base, (-2.40, 0.35, 0.44), (-2.55, 0.0, 1.15),
        profile="RHS", height=0.06, width=0.06, web_t=0.006,
        bevel_width=0.002, mat_idx=mats["caution_yellow"],
    )
    geo.add_cylinder_between(
        bm_base, (-2.55, 0.0, 1.15), (-2.55, 0.0, 1.24), r0=0.045, segs=14,
        bevel_caps=0.005, mat_idx=mats["safety_red"],
    )

    # 4 Bogies de ruedas dobles pesadas (Z = 0.000..0.340)
    for cx, cy in ((-1.85, -1.05), (1.85, -1.05), (-1.85, 1.05), (1.85, 1.05)):
        _add_bogie_caster(bm_base, (cx, cy), mats, segs=max(12, segs_cyl - 2), tread_lugs=tread_lugs)

    # Cartelas empernadas en nodos estructurales
    for sx in (-2.40, 2.40):
        for sy in (-1.05, 1.05):
            geo.add_beveled_box(
                bm_base, center=(sx, sy, 0.57), dims=(0.30, 0.34, 0.018),
                bevel_width=0.003, bevel_segments=1, mat_idx=mats["structural_steel"],
            )
            if is_cinema:
                for bx_o in (-0.09, 0.09):
                    for by_o in (-0.11, 0.11):
                        geo.add_hex_bolt(
                            bm_base, (sx + bx_o, sy + by_o, 0.58),
                            bolt_radius=0.012, head_height=0.010, mat_idx=mats["steel_304l"],
                        )

    # Torres Trunnion en A y columnas del pórtico en X = ±2.40 m (cara interior ±2.33 m,
    # completamente fuera del barrido de la cuna X=±2.24 m entre 0°-90°)
    z_trunnion = 1.58
    for sx in (-2.40, 2.40):
        for sy_b in (-0.75, 0.75):
            geo.add_structural_beam(
                bm_base, (sx, sy_b, 0.56), (sx, 0.0, z_trunnion),
                profile="I", height=0.22, width=0.14, web_t=0.012, flange_t=0.016,
                bevel_width=0.002, mat_idx=mats["spacex_slate"],
            )
        # Cabecera pórtico elevación hasta Z = 3.16 m
        geo.add_structural_beam(
            bm_base, (sx, 0.0, z_trunnion + 0.08), (sx, 0.0, 3.16),
            profile="I", height=0.20, width=0.14, web_t=0.012, flange_t=0.016,
            bevel_width=0.002, mat_idx=mats["spacex_slate"],
        )
        # Chumacera pesada de rodillos esféricos + brida empernada
        geo.add_beveled_box(
            bm_base, center=(sx, 0.0, z_trunnion), dims=(0.20, 0.34, 0.28),
            bevel_width=0.010, bevel_segments=bevel_seg, mat_idx=mats["cast_iron"],
        )
        geo.add_flanged_bolt_ring(
            bm_base, center=(sx - math.copysign(0.11, sx), 0.0, z_trunnion),
            normal=(-math.copysign(1.0, sx), 0.0, 0.0),
            flange_od=0.28, flange_id=0.12, flange_thick=0.025, pcd=0.21,
            bolt_count=8 if is_cinema else 6, bolt_radius=0.010, add_nuts=False,
            segs_ring=max(16, segs_cyl), mat_flange_idx=mats["steel_304l"], mat_bolt_idx=mats["chrome_rod"],
        )
        # Orejeta superior ASME BTH-1 de izado en pórtico + grillete
        geo.add_beveled_box(
            bm_base, center=(sx, 0.0, 3.24), dims=(0.04, 0.18, 0.16),
            bevel_width=0.006, bevel_segments=1, mat_idx=mats["caution_yellow"],
        )
        geo.add_cylinder_between(
            bm_base, (sx - 0.06, 0.0, 3.26), (sx + 0.06, 0.0, 3.26),
            r0=0.022, segs=12, mat_idx=mats["safety_red"],
        )

    # Viga puente superior del pórtico (Z = 3.14 m)
    geo.add_structural_beam(
        bm_base, (-2.48, 0.0, 3.14), (2.48, 0.0, 3.14),
        profile="I", height=0.20, width=0.14, web_t=0.012, flange_t=0.016,
        bevel_width=0.002, mat_idx=mats["spacex_slate"],
    )

    # Soportes inferiores de horquilla para los 2 cilindros hidráulicos (X=±1.45, Y=-1.05, Z=0.56)
    for sx in (-1.45, 1.45):
        geo.add_beveled_box(
            bm_base, center=(sx, -1.05, 0.56), dims=(0.18, 0.22, 0.14),
            bevel_width=0.006, bevel_segments=1, mat_idx=mats["cast_iron"],
        )

    # Skid HPU en plataforma -X (Y = -1.14..-0.86, completamente fuera del barrido de la cuna >= -0.82)
    geo.add_beveled_box(
        bm_base, center=(-1.32, -1.00, 0.56), dims=(0.76, 0.28, 0.04),
        bevel_width=0.005, bevel_segments=1, mat_idx=mats["structural_steel"],
    )
    # Depósito hidráulico 50L con visor de nivel
    geo.add_beveled_box(
        bm_base, center=(-1.44, -1.00, 0.80), dims=(0.44, 0.24, 0.42),
        bevel_width=0.012, bevel_segments=bevel_seg, mat_idx=mats["spacex_white"],
    )
    geo.add_cylinder_between(
        bm_base, (-1.20, -1.05, 0.68), (-1.20, -1.05, 0.94),
        r0=0.014, segs=10, mat_idx=mats["led_green"],
    )
    # Motor eléctrico trifásico TEFC con aletas de refrigeración
    geo.add_cylinder_between(
        bm_base, (-1.20, -1.00, 0.72), (-0.96, -1.00, 0.72),
        r0=0.115, segs=segs_cyl, bevel_caps=0.012, mat_idx=mats["structural_steel"],
    )
    for fin_i in range(5 if is_cinema else 3):
        fx = -1.18 + fin_i * (0.042 if is_cinema else 0.075)
        geo.add_cylinder_between(
            bm_base, (fx, -1.00, 0.72), (fx + 0.010, -1.00, 0.72),
            r0=0.130, segs=segs_cyl, mat_idx=mats["cast_iron"],
        )
    # Bloque colector CETOP + 2 manómetros de glicerina + bomba manual de respaldo
    geo.add_beveled_box(
        bm_base, center=(-1.38, -1.00, 1.08), dims=(0.22, 0.18, 0.12),
        bevel_width=0.006, bevel_segments=1, mat_idx=mats["brass"],
    )
    for gx in (-1.43, -1.33):
        geo.add_cylinder_between(
            bm_base, (gx, -1.00, 1.14), (gx, -1.00, 1.19), r0=0.032, segs=14,
            bevel_caps=0.003, mat_idx=mats["steel_304l"],
        )
        geo.add_cylinder_between(
            bm_base, (gx, -1.00, 1.19), (gx, -1.00, 1.196), r0=0.026, segs=14,
            mat_idx=mats["hmi_screen"],
        )
    geo.add_cylinder_between(
        bm_base, (-1.58, -1.00, 1.00), (-1.58, -1.00, 1.38),
        r0=0.014, segs=10, mat_idx=mats["safety_red"],
    )

    # Pedestal de control del operador (HMI, joysticks, seta E-Stop, baliza ámbar, inclinómetro)
    geo.add_structural_beam(
        bm_base, (-0.85, -1.08, 0.56), (-0.85, -1.08, 1.22),
        profile="RHS", height=0.09, width=0.09, web_t=0.007,
        bevel_width=0.003, mat_idx=mats["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_base, center=(-0.85, -1.12, 1.28), dims=(0.46, 0.28, 0.18),
        rot_euler=(math.radians(26.0), 0.0, 0.0),
        bevel_width=0.010, bevel_segments=bevel_seg, mat_idx=mats["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_base, center=(-0.85, -1.16, 1.355), dims=(0.24, 0.14, 0.012),
        rot_euler=(math.radians(26.0), 0.0, 0.0),
        bevel_width=0.002, bevel_segments=1, mat_idx=mats["hmi_screen"],
    )
    # 2 Joysticks + seta E-Stop
    for jx in (-0.98, -0.72):
        geo.add_cylinder_between(
            bm_base, (jx, -1.21, 1.32), (jx, -1.24, 1.44),
            r0=0.012, segs=10, mat_idx=mats["rubber_tire"],
        )
    geo.add_cylinder_between(
        bm_base, (-0.65, -1.14, 1.34), (-0.65, -1.16, 1.38),
        r0=0.026, segs=12, bevel_caps=0.004, mat_idx=mats["safety_red"],
    )
    # Baliza estroboscópica ámbar en torre izquierda
    geo.add_cylinder_between(
        bm_base, (-2.40, -0.14, 3.24), (-2.40, -0.14, 3.40),
        r0=0.042, segs=14, bevel_caps=0.006, mat_idx=mats["led_amber"],
    )
    # Placa WLL 25 t y placa de advertencia
    geo.add_beveled_box(
        bm_base, center=(0.0, -1.135, 0.44), dims=(0.48, 0.016, 0.14),
        bevel_width=0.002, bevel_segments=1, mat_idx=mats["wll_plate"],
    )
    geo.add_beveled_box(
        bm_base, center=(-1.44, -1.125, 0.80), dims=(0.24, 0.012, 0.16),
        bevel_width=0.002, bevel_segments=1, mat_idx=mats["safety_sign"],
    )

    # Barandilla reglamentaria 1.10 m y escalerilla de acceso en plataforma HPU (-X, Y=-1.14..-0.86)
    geo.add_guardrail(
        bm_base,
        [(-1.66, -0.86, 0.56), (-1.66, -1.14, 0.56), (-0.96, -1.14, 0.56)],
        height=1.10, post_spacing=0.70, rail_radius=0.020, kickplate_height=0.10,
        mat_rail_idx=mats["caution_yellow"], mat_kick_idx=mats["hazard_stripes"],
    )
    geo.add_caged_ladder(
        bm_base, p_bottom=(-1.32, -1.24, 0.00), height=0.58,
        facing=(0.0, -1.0, 0.0), width=0.44, rung_spacing=0.24, cage_start_z=2.0,
        mat_rail_idx=mats["caution_yellow"], mat_cage_idx=mats["caution_yellow"],
    )

    # Mangueras hidráulicas trenzadas (HPU -> cilindros hidráulicos y torre trunnion)
    geo.add_catenary_hose(
        bm_base, (-1.38, -1.06, 1.04), (-1.45, -1.05, 0.65),
        sag=0.10, radius=0.016, segs_length=segs_hose, segs_radial=10,
        add_fittings=True, mat_hose_idx=mats["rubber_hose"], mat_fitting_idx=mats["brass"],
    )
    geo.add_catenary_hose(
        bm_base, (-1.32, -1.06, 1.04), (1.45, -1.05, 0.65),
        sag=0.18, radius=0.016, segs_length=segs_hose, segs_radial=10,
        add_fittings=True, mat_hose_idx=mats["rubber_hose"], mat_fitting_idx=mats["brass"],
    )
    # Cadena portacables articulada por el lateral de la torre izquierda (-2.33) hacia el pivote trunnion
    geo.add_drag_chain(
        bm_base,
        [(-2.33, -0.52, 0.62), (-2.33, -0.30, 1.04), (-2.33, -0.06, 1.48)],
        width=0.10, height=0.055, link_pitch=drag_pitch,
        mat_body_idx=mats["cast_iron"], mat_pin_idx=mats["steel_304l"],
    )

    geo.finish_bmesh_to_object(
        "MCH_20_Chassis_Towers_HPU_Assembly",
        bm_base,
        mat_list,
        coll,
        parent=root,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )

    # ------------------------------------------------------------------
    # 2. 4 GATOS NIVELADORES TELESCÓPICOS (`CTRL_LevelingJacks_4`)
    #    Sus bases tocan Z = 0.000 m, extremos en X=±2.600, Y=±1.600
    # ------------------------------------------------------------------
    ctrl_jacks = geo.create_ctrl_empty(
        "CTRL_LevelingJacks_4", location=(0.0, 0.0, 0.0), coll=coll, parent=root, size=0.35
    )
    lim_j = ctrl_jacks.constraints.new(type="LIMIT_LOCATION")
    lim_j.use_min_z = True
    lim_j.use_max_z = True
    lim_j.min_z = -0.35
    lim_j.max_z = 0.15
    lim_j.owner_space = "LOCAL"

    bm_jacks = bmesh.new()
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            jx, jy = sx * 2.42, sy * 1.42
            # Columna interior acme cromada + vástago
            geo.add_beveled_box(
                bm_jacks, center=(jx, jy, 0.24), dims=(0.17, 0.17, 0.34),
                bevel_width=0.005, bevel_segments=1, mat_idx=mats["structural_steel"],
            )
            geo.add_cylinder_between(
                bm_jacks, (jx, jy, 0.045), (jx, jy, 0.16), r0=0.055, segs=segs_cyl,
                mat_idx=mats["chrome_rod"],
            )
            # Plato de apoyo circular Ø 360 mm (alcanza X=±2.600, Y=±1.600 y base Z=0.000)
            geo.add_cylinder_between(
                bm_jacks, (jx, jy, 0.000), (jx, jy, 0.045), r0=0.180, r1=0.165,
                segs=segs_cyl, bevel_caps=0.005, mat_idx=mats["cast_iron"],
            )

    geo.finish_bmesh_to_object(
        "MCH_20_LevelingJacks_4_Assembly",
        bm_jacks,
        mat_list,
        coll,
        parent=ctrl_jacks,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )

    # ------------------------------------------------------------------
    # 3. CUNA BASCULANTE (`CTRL_TiltCradle_Pitch`, pose reposo 20°)
    #    Soporta Ship Flaps (4x) con cunas V UHMW-PE + Grid Fins V3 (brida 12 pernos Ø 0.88 m)
    # ------------------------------------------------------------------
    tilt_deg = 20.0
    ctrl_tilt = geo.create_ctrl_empty(
        "CTRL_TiltCradle_Pitch",
        location=(0.0, 0.0, z_trunnion),
        coll=coll,
        parent=root,
        size=0.45,
    )
    ctrl_tilt.rotation_euler = (math.radians(tilt_deg), 0.0, 0.0)
    lim_t = ctrl_tilt.constraints.new(type="LIMIT_ROTATION")
    lim_t.use_limit_x = True
    lim_t.min_x = 0.0
    lim_t.max_x = math.radians(90.0)
    lim_t.owner_space = "LOCAL"

    bm_cradle = bmesh.new()
    # Muñones del eje trunnion (X = ±2.08..±2.50 en Z_local=0 hacia chumaceras ±2.40)
    for sx in (-1.0, 1.0):
        geo.add_cylinder_between(
            bm_cradle, (sx * 2.08, 0.0, 0.0), (sx * 2.50, 0.0, 0.0),
            r0=0.078, segs=segs_cyl, bevel_caps=0.005, mat_idx=mats["chrome_rod"],
        )

    # Bastidor escalera de la cuna (X = -2.18..+2.18, Y = ±0.76 -> interior a las torres ±2.33)
    for sy in (-0.76, 0.76):
        geo.add_structural_beam(
            bm_cradle, (-2.18, sy, 0.06), (2.18, sy, 0.06),
            profile="RHS", height=0.16, width=0.12, web_t=0.010,
            bevel_width=0.003, mat_idx=mats["caution_yellow"],
        )
    for tx in (-2.12, -1.45, -0.75, 0.0, 0.75, 1.45, 2.12):
        geo.add_structural_beam(
            bm_cradle, (tx, -0.76, 0.06), (tx, 0.76, 0.06),
            profile="RHS", height=0.14, width=0.12, web_t=0.010,
            bevel_width=0.002, mat_idx=mats["spacex_slate"],
        )

    # Brazos telescópicos extensibles L/R (3.0-8.0 m alcance efectivo; recogidos a ±2.24 m, despejan ±2.275)
    for sx in (-1.0, 1.0):
        for sy in (-0.76, 0.76):
            geo.add_structural_beam(
                bm_cradle, (sx * 1.60, sy, 0.06), (sx * 2.24, sy, 0.06),
                profile="RHS", height=0.12, width=0.09, web_t=0.008,
                bevel_width=0.002, mat_idx=mats["steel_304l"],
            )

    # 4 Cunas en V acolchadas (UHMW-PE azul + goma) con garganta libre >= 0.80 m para Ship Flaps V3 (0.27-0.75 m)
    for cx in (-1.98, 1.98):
        for cy in (-0.76, 0.76):
            # Puntal vertical regulable
            geo.add_cylinder_between(
                bm_cradle, (cx, cy, 0.14), (cx, cy, 0.28),
                r0=0.042, segs=14, mat_idx=mats["steel_304l"],
            )
            # Base ancha de cuna (0.98 m en Y para mordazas de garganta >= 0.80 m)
            geo.add_beveled_box(
                bm_cradle, center=(cx, cy, 0.30), dims=(0.36, 0.98, 0.042),
                bevel_width=0.004, bevel_segments=1, mat_idx=mats["cast_iron"],
            )
            # Cama inferior escalonada de goma/UHMW-PE
            geo.add_beveled_box(
                bm_cradle, center=(cx, cy, 0.333), dims=(0.34, 0.78, 0.024),
                bevel_width=0.003, bevel_segments=1, mat_idx=mats["foam_dark"],
            )
            # Dos mordazas laterales regulables con tornillo acme y almohadillas UHMW-PE + espuma
            # Garganta libre interior: ~0.793 m en base (Z=0.35), 0.824 m a media altura, 0.855 m arriba
            for s_jaw in (-1.0, 1.0):
                tilt_jaw = -s_jaw * math.radians(10.0)
                geo.add_beveled_box(
                    bm_cradle,
                    center=(cx, cy + s_jaw * 0.470, 0.435),
                    dims=(0.34, 0.040, 0.22),
                    rot_euler=(tilt_jaw, 0.0, 0.0),
                    bevel_width=0.005, bevel_segments=1,
                    mat_idx=mats["structural_steel"],
                )
                geo.add_beveled_box(
                    bm_cradle,
                    center=(cx, cy + s_jaw * 0.438, 0.435),
                    dims=(0.32, 0.030, 0.20),
                    rot_euler=(tilt_jaw, 0.0, 0.0),
                    bevel_width=0.005, bevel_segments=1,
                    mat_idx=mats["uhmw_blue"],
                )
                geo.add_beveled_box(
                    bm_cradle,
                    center=(cx, cy + s_jaw * 0.418, 0.435),
                    dims=(0.30, 0.012, 0.18),
                    rot_euler=(tilt_jaw, 0.0, 0.0),
                    bevel_width=0.003, bevel_segments=1,
                    mat_idx=mats["foam_dark"],
                )
                # Husillo acme y volante de apriete lateral (0.27-0.75 m)
                geo.add_cylinder_between(
                    bm_cradle,
                    (cx, cy + s_jaw * 0.485, 0.43),
                    (cx, cy + s_jaw * 0.535, 0.43),
                    r0=0.012, segs=10, mat_idx=mats["steel_304l"],
                )
                geo.add_cylinder_between(
                    bm_cradle,
                    (cx, cy + s_jaw * 0.535, 0.43),
                    (cx, cy + s_jaw * 0.550, 0.43),
                    r0=0.036, segs=10, bevel_caps=0.003, mat_idx=mats["caution_yellow"],
                )

    # Brida adaptadora central para raíz de Booster Grid Fin V3 (Ø 0.88 m, 12 pernos en PCD 0.78 m)
    geo.add_beveled_box(
        bm_cradle, center=(0.0, 0.0, 0.22), dims=(0.98, 0.98, 0.08),
        bevel_width=0.008, bevel_segments=bevel_seg, mat_idx=mats["spacex_slate"],
    )
    geo.add_flanged_bolt_ring(
        bm_cradle,
        center=(0.0, 0.0, 0.28),
        normal=(0.0, 0.0, 1.0),
        flange_od=0.88,
        flange_id=0.46,
        flange_thick=0.055,
        pcd=0.78,
        bolt_count=12,
        bolt_radius=0.020,
        add_nuts=True,
        segs_ring=max(18, segs_cyl),
        mat_flange_idx=mats["steel_304l"],
        mat_bolt_idx=mats["chrome_rod"],
    )

    # Brazos cigüeñal (crank arms) para anclaje de cilindros hidráulicos en Y = -0.68, Z = -0.14
    for sx in (-1.45, 1.45):
        geo.add_structural_beam(
            bm_cradle, (sx, -0.35, 0.02), (sx, -0.68, -0.14),
            profile="RHS", height=0.14, width=0.10, web_t=0.010,
            bevel_width=0.003, mat_idx=mats["caution_yellow"],
        )
        geo.add_beveled_box(
            bm_cradle, center=(sx, -0.68, -0.14), dims=(0.14, 0.14, 0.12),
            bevel_width=0.005, bevel_segments=1, mat_idx=mats["cast_iron"],
        )

    geo.finish_bmesh_to_object(
        "MCH_20_TiltingCradle_Assembly",
        bm_cradle,
        mat_list,
        coll,
        parent=ctrl_tilt,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )

    # Empties objetivo de horquilla en cuna para el tracking de cilindros hidráulicos
    clevis_tip_l = geo.create_ctrl_empty(
        "Clevis_Tip_L", location=(-1.45, -0.68, -0.14), coll=coll, parent=ctrl_tilt,
        display_type="PLAIN_AXES", size=0.12,
    )
    clevis_tip_r = geo.create_ctrl_empty(
        "Clevis_Tip_R", location=(1.45, -0.68, -0.14), coll=coll, parent=ctrl_tilt,
        display_type="PLAIN_AXES", size=0.12,
    )
    cyl_base_l = geo.create_ctrl_empty(
        "Cyl_Base_L", location=(-1.45, -1.05, 0.56), coll=coll, parent=root,
        display_type="PLAIN_AXES", size=0.12,
    )
    cyl_base_r = geo.create_ctrl_empty(
        "Cyl_Base_R", location=(1.45, -1.05, 0.56), coll=coll, parent=root,
        display_type="PLAIN_AXES", size=0.12,
    )

    # ------------------------------------------------------------------
    # 4. VIGA SEPARADORA DE GRÚA SUPERIOR (`CTRL_LiftBeam_Adjust`, techo Z=3.600 m)
    # ------------------------------------------------------------------
    ctrl_beam = geo.create_ctrl_empty(
        "CTRL_LiftBeam_Adjust", location=(0.0, 0.0, 3.28), coll=coll, parent=root, size=0.35
    )
    bm_beam = bmesh.new()
    # Viga separadora amarilla Liebherr (5.00 m en X) + orejeta central doble para gancho grúa (Z=3.600)
    geo.add_structural_beam(
        bm_beam, (-2.50, 0.0, 0.06), (2.50, 0.0, 0.06),
        profile="I", height=0.22, width=0.15, web_t=0.012, flange_t=0.016,
        bevel_width=0.002, mat_idx=mats["liebherr_yellow"],
    )
    # Torreta central de izado (cima en Z_local = +0.32 -> Z_world = 3.600 m)
    geo.add_beveled_box(
        bm_beam, center=(0.0, 0.0, 0.22), dims=(0.36, 0.16, 0.20),
        bevel_width=0.008, bevel_segments=bevel_seg, mat_idx=mats["liebherr_yellow"],
    )
    geo.add_cylinder_between(
        bm_beam, (-0.11, 0.0, 0.27), (0.11, 0.0, 0.27), r0=0.032, segs=14,
        bevel_caps=0.004, mat_idx=mats["safety_red"],
    )
    # 4 cables de acero (wire_rope) + grilletes desde extremos de viga hacia orejetas del pórtico (±2.40)
    for sx in (-1.0, 1.0):
        geo.add_beveled_box(
            bm_beam, center=(sx * 2.40, 0.0, -0.06), dims=(0.14, 0.12, 0.08),
            bevel_width=0.004, bevel_segments=1, mat_idx=mats["cast_iron"],
        )
        geo.add_cylinder_between(
            bm_beam, (sx * 2.40, 0.0, -0.08), (sx * 2.40, 0.0, -0.02),
            r0=0.014, segs=10, mat_idx=mats["wire_rope"],
        )

    geo.finish_bmesh_to_object(
        "MCH_20_LiftSpreaderBeam_Assembly",
        bm_beam,
        mat_list,
        coll,
        parent=ctrl_beam,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )

    # ------------------------------------------------------------------
    # 5. ARMATURE AUXILIAR PARA CILINDROS HIDRÁULICOS (`Rig_MCH_20_flap_gridfin_install_rig`)
    # ------------------------------------------------------------------
    bpy.context.view_layer.update()
    tip_l_w = clevis_tip_l.matrix_world.translation.copy()
    tip_r_w = clevis_tip_r.matrix_world.translation.copy()
    base_l_w = cyl_base_l.matrix_world.translation.copy()
    base_r_w = cyl_base_r.matrix_world.translation.copy()

    dir_l = (tip_l_w - base_l_w).normalized()
    dir_r = (tip_r_w - base_r_w).normalized()

    bones_spec = [
        {"name": "Cyl_Barrel_L", "head": tuple(base_l_w), "tail": tuple(base_l_w + dir_l * 0.15), "parent": None},
        {"name": "Cyl_Barrel_R", "head": tuple(base_r_w), "tail": tuple(base_r_w + dir_r * 0.15), "parent": None},
        {"name": "Cyl_Rod_L", "head": tuple(tip_l_w), "tail": tuple(tip_l_w - dir_l * 0.15), "parent": None},
        {"name": "Cyl_Rod_R", "head": tuple(tip_r_w), "tail": tuple(tip_r_w - dir_r * 0.15), "parent": None},
    ]
    arm_obj = geo.create_armature_rig(
        "Rig_MCH_20_flap_gridfin_install_rig", bones_spec, coll, parent=root
    )
    # Añadir restricciones DAMPED_TRACK y COPY_LOCATION en modo pose
    for bname, target_obj in (("Cyl_Barrel_L", clevis_tip_l), ("Cyl_Barrel_R", clevis_tip_r)):
        pb = arm_obj.pose.bones[bname]
        c_trk = pb.constraints.new(type="DAMPED_TRACK")
        c_trk.target = target_obj
        c_trk.track_axis = "TRACK_Y"

    for bname, loc_target, trk_target in (
        ("Cyl_Rod_L", clevis_tip_l, cyl_base_l),
        ("Cyl_Rod_R", clevis_tip_r, cyl_base_r),
    ):
        pb = arm_obj.pose.bones[bname]
        c_loc = pb.constraints.new(type="COPY_LOCATION")
        c_loc.target = loc_target
        c_trk = pb.constraints.new(type="DAMPED_TRACK")
        c_trk.target = trk_target
        c_trk.track_axis = "TRACK_Y"

    bpy.context.view_layer.update()
    cyl_objs: List[bpy.types.Object] = []
    cyl_objs.extend(
        _add_cylinder_split_meshes(
            "L", base_l_w, tip_l_w, mats, mat_list, coll,
            "Cyl_Barrel_L", "Cyl_Rod_L", arm_obj, segs=segs_cyl,
        )
    )
    cyl_objs.extend(
        _add_cylinder_split_meshes(
            "R", base_r_w, tip_r_w, mats, mat_list, coll,
            "Cyl_Barrel_R", "Cyl_Rod_R", arm_obj, segs=segs_cyl,
        )
    )

    # Aterrizar en Z = 0.000 m manteniendo MCH_20_flap_gridfin_install_rig_Root en (0, 0, 0)
    geo.ground_asset_to_z0(root)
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

    # WEBGL: hornear transformaciones de los cilindros ligados a huesos para exportación glTF limpia
    bpy.ops.object.select_all(action="DESELECT")
    for co in cyl_objs:
        mw = co.matrix_world.copy()
        co.parent = root
        co.parent_type = "OBJECT"
        co.matrix_world = mw
    bpy.context.view_layer.update()

    # Contar triángulos reales y aplicar Decimate seguro solo si >= 56,000 tris
    deps = bpy.context.evaluated_depsgraph_get()
    total_tris = 0
    mesh_objs = [o for o in coll.objects if o.type == "MESH"]
    for mo in mesh_objs:
        ev = mo.evaluated_get(deps)
        me = ev.to_mesh()
        me.calc_loop_triangles()
        total_tris += len(me.loop_triangles)
        ev.to_mesh_clear()
    print(f"[{ASSET_ID}] (WEBGL) Pre-decimate tris={total_tris}")
    if total_tris >= 56000:
        ratio = max(0.35, min(0.95, 51000.0 / float(total_tris)))
        for mo in mesh_objs:
            if len(mo.data.polygons) > 120:
                mod = mo.modifiers.new(name="_WebGL_LOD", type="DECIMATE")
                mod.ratio = ratio
                bpy.context.view_layer.objects.active = mo
                bpy.ops.object.modifier_apply(modifier=mod.name)

    pbr.clamp_materials_for_webgl()
    for obj in bpy.context.view_layer.objects:
        obj.select_set(obj.type == "MESH")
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
        _build_single_profile("CINEMA")
    if args.profile in ("WEBGL", "BOTH"):
        _build_single_profile("WEBGL")
    return 0


if __name__ == "__main__":
    sys.exit(main())
