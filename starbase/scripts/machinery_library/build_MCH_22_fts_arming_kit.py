#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_22_fts_arming_kit.py
==============================
Constructor paramétrico 100% original en Python/BMesh para Blender 5.1.2 (AgX):
  `MCH_22_fts_arming_kit` — Carro FTS de armado pirotécnico, 3 maletines Pelican
  estancos (con 3 SMRs y barra de calibración Invar) y trípode Laser Tracker
  (3.20 x 2.20 x 1.80 m, familia W4_tps_flaps_payload).

Perfil B (`CINEMA`): .blend en `Blender/starbase/machinery_library/W4_tps_flaps_payload/`
  con rig `CTRL_Empty` (`CTRL_TrackerHead_Azimuth`, `CTRL_TrackerHead_Elevation`, `CTRL_CartLid_Open`).
Perfil A (`WEBGL`): reconstrucción paramétrica `lod="WEBGL"` (< 60,000 tris) manteniendo
  la envolvente exacta 3.20 x 2.20 x 1.80 m + `clamp_materials_for_webgl()` + `.glb` Y-up.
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

ASSET_ID = "MCH_22_fts_arming_kit"
FAMILY = "W4"


def _build_materials(profile: str) -> Tuple[List[bpy.types.Material], Dict[str, int]]:
    mats = pbr.build_machinery_materials(profile=profile)
    mats["tracker_blue"] = pbr.make_industrial_paint_mat(
        "MCH_Mat_Tracker_Blue",
        hex_color="#1B4D7E",
        wear_amount=0.14,
        grime_ao_strength=0.22,
        metallic=0.35,
        rough_min=0.32,
        rough_max=0.45,
        coat_weight=0.40,
        profile=profile,
    )

    ordered_keys = [
        "spacex_slate",     # 0
        "structural_steel", # 1
        "galvanized",       # 2
        "steel_304l",       # 3
        "chrome_rod",       # 4
        "brass",            # 5
        "rubber_tire",      # 6
        "rubber_hose",      # 7
        "safety_red",       # 8
        "caution_yellow",   # 9
        "jlg_orange",       # 10
        "hazard_stripes",   # 11
        "hmi_screen",       # 12
        "led_green",        # 13
        "led_amber",        # 14
        "led_red",          # 15
        "cab_glass",        # 16
        "foam_dark",        # 17
        "tracker_blue",     # 18
        "wll_plate",        # 19
    ]
    mat_list = [mats[k] for k in ordered_keys]
    idx_map = {k: i for i, k in enumerate(ordered_keys)}
    return mat_list, idx_map


def _build_laser_tracker_tripod_and_gimbal(
    m: Dict[str, int],
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    root: bpy.types.Object,
    lod: str,
) -> Tuple[bpy.types.Object, bpy.types.Object]:
    """Trípode industrial (-0.95, 0.15) llegando a X=-1.600 m y Z=0.000 m, con
    CTRL_TrackerHead_Azimuth (-0.95, 0.15, 1.32) -> CTRL_TrackerHead_Elevation (0,0,0.27) hasta Z=1.800 m."""
    is_cin = lod == "CINEMA"
    bseg = 2 if is_cin else 1
    cseg = 18 if is_cin else 12

    tx, ty = -0.95, 0.15

    # --- 1. Trípode estático + tribrach ---
    bm_tri = bmesh.new()
    # Cabeza superior del trípode (Z = 1.24..1.32)
    geo.add_cylinder_between(
        bm_tri, (tx, ty, 1.20), (tx, ty, 1.28), r0=0.14, r1=0.12, segs=cseg, bevel_caps=0.004, mat_idx=m["spacex_slate"]
    )
    geo.add_flanged_bolt_ring(
        bm_tri,
        (tx, ty, 1.30),
        normal=(0.0, 0.0, 1.0),
        flange_od=0.22,
        flange_id=0.09,
        flange_thick=0.024,
        pcd=0.17,
        bolt_count=6 if is_cin else 4,
        bolt_radius=0.008,
        add_nuts=False,
        segs_ring=18 if is_cin else 12,
        mat_flange_idx=m["galvanized"],
        mat_bolt_idx=m["brass"],
    )

    # 3 patas telescópicas a 120 deg (pata a 210 deg llega a X = -1.600 m exacto!)
    r_foot = 0.698  # 0.698*cos(30) + 0.045 pad = 0.6495 -> -0.95 - 0.650 = -1.600 m!
    r_top = 0.115
    leg_angles_deg = (90.0, 210.0, 330.0)
    spreader_z = 0.54
    geo.add_cylinder_between(
        bm_tri, (tx, ty, spreader_z - 0.02), (tx, ty, spreader_z + 0.025), r0=0.065, segs=14, bevel_caps=0.003, mat_idx=m["galvanized"]
    )

    for ang_d in leg_angles_deg:
        ang = math.radians(ang_d)
        ux, uy = math.cos(ang), math.sin(ang)
        sx, sy = -uy, ux  # vector tangencial para doble tirante superior

        p_top = (tx + ux * r_top, ty + uy * r_top, 1.23)
        p_foot = (tx + ux * r_foot, ty + uy * r_foot, 0.030)
        p_mid = (
            tx + ux * (0.45 * r_top + 0.55 * r_foot),
            ty + uy * (0.45 * r_top + 0.55 * r_foot),
            0.58,
        )

        # Doble tubo superior
        for off in (-0.028, 0.028):
            geo.add_cylinder_between(
                bm_tri,
                (p_top[0] + sx * off, p_top[1] + sy * off, p_top[2]),
                (p_mid[0] + sx * off * 0.7, p_mid[1] + sy * off * 0.7, p_mid[2]),
                r0=0.019,
                segs=10,
                bevel_caps=0.002,
                mat_idx=m["spacex_slate"],
            )
        # Collarín de bloqueo de latón a media altura
        geo.add_cylinder_between(
            bm_tri,
            (p_mid[0], p_mid[1], p_mid[2] - 0.03),
            (p_mid[0], p_mid[1], p_mid[2] + 0.04),
            r0=0.042,
            segs=12,
            bevel_caps=0.003,
            mat_idx=m["brass"],
        )
        # Tramo inferior telescópico cromado
        geo.add_cylinder_between(
            bm_tri, p_mid, p_foot, r0=0.017, segs=12, bevel_caps=0.002, mat_idx=m["chrome_rod"]
        )
        # Disco de apoyo en suelo Z = 0.000 m (radio 0.045 -> X_min = -1.600 m!)
        geo.add_cylinder_between(
            bm_tri,
            (p_foot[0], p_foot[1], 0.0),
            (p_foot[0], p_foot[1], 0.024),
            r0=0.045,
            r1=0.038,
            segs=14,
            bevel_caps=0.003,
            mat_idx=m["rubber_tire"],
        )
        geo.add_cylinder_between(
            bm_tri,
            (p_foot[0], p_foot[1], 0.022),
            (p_foot[0], p_foot[1], 0.042),
            r0=0.026,
            segs=10,
            mat_idx=m["galvanized"],
        )
        # Brazo del separador central
        geo.add_cylinder_between(
            bm_tri, (tx, ty, spreader_z), p_mid, r0=0.011, segs=8, mat_idx=m["structural_steel"]
        )

    # 3 tornillos niveladores tribrach de latón
    for ang_d in (30.0, 150.0, 270.0):
        ang = math.radians(ang_d)
        lx = tx + math.cos(ang) * 0.095
        ly = ty + math.sin(ang) * 0.095
        geo.add_cylinder_between(
            bm_tri, (lx, ly, 1.25), (lx, ly, 1.31), r0=0.018, segs=10, bevel_caps=0.002, mat_idx=m["brass"]
        )

    # Cable de datos/potencia desde cabezal por una pata del trípode
    geo.add_catenary_hose(
        bm_tri,
        (tx + 0.08, ty - 0.06, 1.24),
        (tx + 0.35, ty - 0.16, 0.48),
        sag=0.14,
        radius=0.010,
        segs_length=12 if is_cin else 8,
        segs_radial=8,
        mat_hose_idx=m["rubber_hose"],
        mat_fitting_idx=m["brass"],
    )

    geo.finish_bmesh_to_object(
        f"{ASSET_ID}_Tripod_Mesh",
        bm_tri,
        mat_list,
        coll,
        parent=root,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )

    # --- 2. CTRL_TrackerHead_Azimuth en (-0.95, 0.15, 1.32) ---
    ctrl_az = geo.create_ctrl_empty(
        "CTRL_TrackerHead_Azimuth",
        location=(tx, ty, 1.32),
        coll=coll,
        parent=root,
        display_type="ARROWS",
        size=0.30,
    )
    bm_az = bmesh.new()
    # Base giratoria del gimbal
    geo.add_cylinder_between(
        bm_az, (0.0, 0.0, 0.0), (0.0, 0.0, 0.082), r0=0.105, r1=0.095, segs=cseg, bevel_caps=0.004, mat_idx=m["spacex_slate"]
    )
    # Horquilla U de azimut en azul Tracker (travesaño bajo Z_local=0.078..0.122 -> despeja inclinación [-65, +65] deg)
    geo.add_beveled_box(
        bm_az, (0.0, 0.0, 0.100), (0.12, 0.312, 0.044), bevel_width=0.008, bevel_segments=bseg, mat_idx=m["tracker_blue"]
    )
    for sy in (-0.135, 0.135):
        # Brazo principal de horquilla con chaflán pronunciado y cuello de rodamiento superior
        geo.add_beveled_box(
            bm_az, (0.0, sy, 0.215), (0.115, 0.042, 0.23), bevel_width=0.010, bevel_segments=bseg, mat_idx=m["tracker_blue"]
        )
        geo.add_beveled_box(
            bm_az, (0.0, sy, 0.270), (0.092, 0.046, 0.115), bevel_width=0.012, bevel_segments=bseg, mat_idx=m["tracker_blue"]
        )
        # Anillo codificador lateral y muñón de eje (con holgura respecto al cuerpo óptico)
        geo.add_cylinder_between(
            bm_az,
            (0.0, sy + (0.023 if sy > 0 else -0.023), 0.270),
            (0.0, sy + (0.038 if sy > 0 else -0.038), 0.270),
            r0=0.046,
            segs=cseg,
            bevel_caps=0.004,
            mat_idx=m["galvanized"],
        )
        geo.add_cylinder_between(
            bm_az,
            (0.0, sy + (-0.021 if sy > 0 else 0.021), 0.270),
            (0.0, sy + (-0.042 if sy > 0 else 0.042), 0.270),
            r0=0.022,
            segs=12,
            bevel_caps=0.002,
            mat_idx=m["galvanized"],
        )
    # Conector trasero Ethernet/alimentación
    geo.add_cylinder_between(
        bm_az, (-0.06, 0.0, 0.055), (-0.09, 0.0, 0.055), r0=0.016, segs=8, mat_idx=m["brass"]
    )

    geo.finish_bmesh_to_object(
        f"{ASSET_ID}_TrackerYoke_Azimuth",
        bm_az,
        mat_list,
        coll,
        parent=ctrl_az,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )

    # --- 3. CTRL_TrackerHead_Elevation en (0, 0, 0.27) bajo Azimuth -> tope Z = 1.800 m ---
    ctrl_el = geo.create_ctrl_empty(
        "CTRL_TrackerHead_Elevation",
        location=(0.0, 0.0, 0.27),
        coll=coll,
        parent=ctrl_az,
        display_type="ARROWS",
        size=0.25,
    )
    bm_el = bmesh.new()
    # Cuerpo óptico cilíndrico/biselado de elevación (r_max XZ = 0.131 m -> despeja travesaño Z=0.122 m en [-65, +65] deg)
    geo.add_beveled_box(
        bm_el, (0.0, 0.0, 0.0), (0.20, 0.18, 0.17), bevel_width=0.014, bevel_segments=bseg, mat_idx=m["spacex_slate"]
    )
    geo.add_beveled_box(
        bm_el, (0.0, 0.0, 0.085), (0.16, 0.14, 0.055), bevel_width=0.008, bevel_segments=1, mat_idx=m["tracker_blue"]
    )
    # Ventana óptica frontal de vidrio y anillo LED verde de alineación
    geo.add_cylinder_between(
        bm_el, (0.095, 0.0, 0.0), (0.112, 0.0, 0.0), r0=0.048, segs=cseg, bevel_caps=0.003, mat_idx=m["galvanized"]
    )
    geo.add_cylinder_between(
        bm_el, (0.108, 0.0, 0.0), (0.120, 0.0, 0.0), r0=0.040, segs=cseg, mat_idx=m["led_green"]
    )
    geo.add_cylinder_between(
        bm_el, (0.114, 0.0, 0.0), (0.124, 0.0, 0.0), r0=0.032, segs=cseg, mat_idx=m["cab_glass"]
    )
    # Asa superior alcanzando Z_world = 1.32 + 0.27 + 0.210 = 1.800 m exacto!
    for hx in (-0.06, 0.06):
        geo.add_cylinder_between(
            bm_el, (hx, 0.0, 0.11), (hx, 0.0, 0.198), r0=0.011, segs=8, mat_idx=m["galvanized"]
        )
    geo.add_cylinder_between(
        bm_el, (-0.07, 0.0, 0.198), (0.07, 0.0, 0.198), r0=0.012, segs=10, bevel_caps=0.003, mat_idx=m["rubber_tire"]
    )
    # Puerto trasero para SMR (despeja eje Y de horquilla y travesaño en [-65, +65] deg)
    geo.add_cylinder_between(
        bm_el, (-0.098, 0.0, 0.0), (-0.112, 0.0, 0.0), r0=0.020, segs=12, mat_idx=m["steel_304l"]
    )

    geo.finish_bmesh_to_object(
        f"{ASSET_ID}_TrackerHead_Elevation",
        bm_el,
        mat_list,
        coll,
        parent=ctrl_el,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )
    return ctrl_az, ctrl_el


def _build_fts_arming_cart(
    m: Dict[str, int],
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    root: bpy.types.Object,
    lod: str,
) -> bpy.types.Object:
    """Carro FTS en (+0.78, +0.05) llegando a X=+1.600 m, con ruedas ESD en Z=0.000 m,
    cajones con cerradura, carrete ESD, mangueras naranja/amarilla y CTRL_CartLid_Open."""
    is_cin = lod == "CINEMA"
    bseg = 2 if is_cin else 1
    cseg = 14 if is_cin else 10

    cx, cy = 0.78, 0.05
    bm = bmesh.new()

    # 1. 4 ruedas ESD giratorias tocando Z = 0.000 m (radio 0.080, centro Z = 0.080)
    for wx in (cx - 0.48, cx + 0.48):
        for wy in (cy - 0.30, cy + 0.30):
            geo.add_wheel_tire_assembly(
                bm,
                center=(wx, wy, 0.080),
                axis=(0.0, 1.0, 0.0),
                outer_radius=0.080,
                width=0.055,
                rim_radius_ratio=0.56,
                tread_lugs=8 if is_cin else 0,
                segs=14 if is_cin else 10,
                mat_tire_idx=m["rubber_tire"],
                mat_rim_idx=m["galvanized"],
                mat_bolt_idx=m["brass"],
            )
            geo.add_beveled_box(
                bm, (wx, wy, 0.145), (0.10, 0.08, 0.06), bevel_width=0.004, bevel_segments=1, mat_idx=m["structural_steel"]
            )

    # 2. Bastidor tubular RHS del carro (1.20 x 0.80 m, Z: 0.17..1.05)
    # Plataforma inferior y parachoques de seguridad
    geo.add_beveled_box(
        bm, (cx, cy, 0.21), (1.20, 0.80, 0.075), bevel_width=0.006, bevel_segments=bseg, mat_idx=m["spacex_slate"]
    )
    geo.add_beveled_box(
        bm, (cx, cy, 0.185), (1.23, 0.83, 0.032), bevel_width=0.004, bevel_segments=1, mat_idx=m["hazard_stripes"]
    )
    # 4 columnas RHS en las esquinas
    for px in (cx - 0.54, cx + 0.54):
        for py in (cy - 0.34, cy + 0.34):
            geo.add_structural_beam(
                bm, (px, py, 0.24), (px, py, 1.04), profile="RHS", height=0.055, width=0.055, web_t=0.006, bevel_width=0.0, mat_idx=m["spacex_slate"]
            )

    # Gabinete superior pirotécnico (rojo seguridad + gris pizarra, techo en Z = 1.005 m)
    geo.add_beveled_box(
        bm, (cx, cy, 0.765), (1.12, 0.72, 0.48), bevel_width=0.008, bevel_segments=bseg, mat_idx=m["spacex_slate"]
    )
    # Dos frentes de cajón con paneles rojo seguridad y tiradores galvanizados
    for dz in (0.64, 0.86):
        geo.add_beveled_box(
            bm, (cx, cy - 0.365, dz), (0.98, 0.024, 0.18), bevel_width=0.004, bevel_segments=1, mat_idx=m["safety_red"]
        )
        geo.add_cylinder_between(
            bm, (cx - 0.16, cy - 0.39, dz), (cx + 0.16, cy - 0.39, dz), r0=0.010, segs=8, mat_idx=m["galvanized"]
        )
    # Placa frontal WLL/ESD
    geo.add_beveled_box(
        bm, (cx - 0.38, cy - 0.365, 0.42), (0.28, 0.014, 0.14), bevel_width=0.002, bevel_segments=1, mat_idx=m["wll_plate"]
    )

    # Asa ergonómica de empuje en +X alcanzando X = +1.600 m exacto!
    for py in (cy - 0.30, cy + 0.30):
        geo.add_cylinder_between(
            bm, (cx + 0.56, py, 0.96), (1.585, py, 1.02), r0=0.018, segs=10, mat_idx=m["galvanized"]
        )
    geo.add_cylinder_between(
        bm, (1.582, cy - 0.32, 1.02), (1.582, cy + 0.32, 1.02), r0=0.018, segs=12, bevel_caps=0.004, mat_idx=m["rubber_tire"]
    )

    # Carrete de puesta a tierra ESD lateral (+Y) y pinza de latón
    geo.add_cylinder_between(
        bm, (cx - 0.25, cy + 0.37, 0.45), (cx - 0.25, cy + 0.46, 0.45), r0=0.11, segs=cseg, bevel_caps=0.005, mat_idx=m["caution_yellow"]
    )
    geo.add_cylinder_between(
        bm, (cx - 0.25, cy + 0.45, 0.45), (cx - 0.25, cy + 0.49, 0.45), r0=0.025, segs=10, mat_idx=m["brass"]
    )

    # Mazo doble de cables umbilicales FTS blindados (naranja y amarillo) en gancho lateral -X
    for oy, mat_k in ((cy - 0.14, m["jlg_orange"]), (cy + 0.14, m["caution_yellow"])):
        geo.add_catenary_hose(
            bm,
            (cx - 0.56, oy, 0.92),
            (cx - 0.56, oy, 0.38),
            sag=0.22,
            radius=0.020,
            segs_length=14 if is_cin else 8,
            segs_radial=8,
            mat_hose_idx=mat_k,
            mat_fitting_idx=m["brass"],
        )

    # Consola superior de diagnóstico retranqueada bajo la tapa (Z <= 1.019 m << Z_lid_bottom = 1.060 m)
    geo.add_beveled_box(
        bm, (cx + 0.22, cy - 0.13, 1.010), (0.38, 0.38, 0.018), bevel_width=0.003, bevel_segments=1, mat_idx=m["hmi_screen"]
    )
    # Bloques de bisagra en el bastidor (despejan tapa incluso a -110 deg)
    for hy in (0.08, 0.40):
        geo.add_beveled_box(
            bm, (0.762, -0.34 + hy, 1.022), (0.022, 0.044, 0.034), bevel_width=0.003, bevel_segments=1, mat_idx=m["galvanized"]
        )
    # Selector rotativo Safe/Arm, seta E-stop y 3 balizas LED de estado (en lado -X fuera de la tapa)
    geo.add_cylinder_between(
        bm, (cx - 0.25, cy - 0.12, 1.005), (cx - 0.25, cy - 0.12, 1.055), r0=0.035, segs=12, mat_idx=m["caution_yellow"]
    )
    geo.add_cylinder_between(
        bm, (cx - 0.25, cy - 0.12, 1.055), (cx - 0.25, cy - 0.12, 1.095), r0=0.026, segs=12, bevel_caps=0.004, mat_idx=m["safety_red"]
    )
    for k_led, (lx, mat_led) in enumerate(((cx - 0.38, m["led_green"]), (cx - 0.25, m["led_amber"]), (cx - 0.12, m["led_red"]))):
        geo.add_cylinder_between(
            bm, (lx, cy + 0.22, 1.005), (lx, cy + 0.22, 1.085), r0=0.024, segs=10, bevel_caps=0.003, mat_idx=mat_led
        )

    geo.finish_bmesh_to_object(
        f"{ASSET_ID}_FTS_Arming_Cart",
        bm,
        mat_list,
        coll,
        parent=root,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )

    # --- Nodo CTRL_CartLid_Open en (0.78, -0.34, 1.06), reposo -78 deg en Y ---
    ctrl_lid = geo.create_ctrl_empty(
        "CTRL_CartLid_Open",
        location=(0.78, -0.34, 1.06),
        coll=coll,
        parent=root,
        display_type="ARROWS",
        size=0.25,
    )
    ctrl_lid.rotation_euler = (0.0, math.radians(-78.0), 0.0)

    bm_lid = bmesh.new()
    # Tapa con bisagra en X_local=0 y base en Z_local=0.000 (Z_world >= 1.060 m al cerrar a 0 deg)
    geo.add_beveled_box(
        bm_lid, (0.23, 0.24, 0.022), (0.46, 0.48, 0.044), bevel_width=0.006, bevel_segments=bseg, mat_idx=m["spacex_slate"]
    )
    geo.add_beveled_box(
        bm_lid, (0.23, 0.24, 0.046), (0.38, 0.40, 0.012), bevel_width=0.002, bevel_segments=1, mat_idx=m["safety_red"]
    )
    # Bisagras de acero inoxidable centradas en el eje (0, hy, 0)
    for hy in (0.08, 0.40):
        geo.add_cylinder_between(
            bm_lid, (0.0, hy - 0.020, 0.0), (0.0, hy + 0.020, 0.0), r0=0.009, segs=10, mat_idx=m["galvanized"]
        )

    geo.finish_bmesh_to_object(
        f"{ASSET_ID}_Cart_Console_Lid",
        bm_lid,
        mat_list,
        coll,
        parent=ctrl_lid,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )
    return ctrl_lid


def _build_pelican_cases(
    m: Dict[str, int],
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    root: bpy.types.Object,
    lod: str,
) -> bpy.types.Object:
    """3 maletines estancos Pelican:
    1) Maletín abierto de metrología (-0.15, -0.79, Y_min = -1.100 m) con 3 SMRs y barra Invar 0.50 m.
    2) Maletín FTS amarillo (+0.85, -0.78, Z: 0..0.32 m).
    3) Maletín de accesorios/calibración (+0.05, +0.92, Y_max = +1.100 m)."""
    is_cin = lod == "CINEMA"
    bseg = 2 if is_cin else 1
    cseg = 16 if is_cin else 10

    bm = bmesh.new()

    def _add_case_shell(center: Tuple[float, float, float], dims: Tuple[float, float, float], mat_idx: int) -> None:
        cx, cy, cz = center
        dx, dy, dz = dims
        geo.add_beveled_box(bm, (cx, cy, cz), (dx, dy, dz), bevel_width=0.012, bevel_segments=bseg, mat_idx=mat_idx)
        # Costillas de refuerzo laterales
        for rx in (-0.30 * dx, 0.0, 0.30 * dx):
            geo.add_beveled_box(
                bm, (cx + rx, cy, cz), (0.032, dy + 0.016, dz * 0.82), bevel_width=0.004, bevel_segments=1, mat_idx=mat_idx
            )
        # 2 cierres frontales metálicos y válvula de purga
        for lx in (-0.25 * dx, 0.25 * dx):
            geo.add_beveled_box(
                bm, (cx + lx, cy - 0.5 * dy - 0.008, cz + 0.15 * dz), (0.055, 0.022, 0.075), bevel_width=0.003, bevel_segments=1, mat_idx=m["galvanized"]
            )
        geo.add_cylinder_between(
            bm, (cx, cy - 0.5 * dy, cz - 0.10 * dz), (cx, cy - 0.5 * dy - 0.018, cz - 0.10 * dz), r0=0.014, segs=8, mat_idx=m["brass"]
        )

    # 1. Maletín abierto de metrología en (-0.15, -0.79) -> llega a Y = -1.100 m exacto!
    c1x, c1y = -0.15, -0.79
    _add_case_shell((c1x, c1y, 0.13), (0.85, 0.62, 0.26), m["spacex_slate"])
    # Espuma EVA CNC oscura en interior
    geo.add_beveled_box(
        bm, (c1x, c1y, 0.22), (0.78, 0.54, 0.10), bevel_width=0.006, bevel_segments=1, mat_idx=m["foam_dark"]
    )
    # 3 SMRs de 38.1 mm exactos (radio 0.01905 m) en acero inoxidable pulido + barra de calibración Invar de 0.50 m
    for sx in (c1x - 0.22, c1x - 0.08, c1x + 0.06):
        ret = bmesh.ops.create_uvsphere(bm, u_segments=cseg, v_segments=max(8, cseg // 2), radius=0.01905)
        for v in ret["verts"]:
            v.co.x += sx
            v.co.y += c1y - 0.10
            v.co.z += 0.280
        fs = list({f for v in ret["verts"] for f in v.link_faces})
        for f in fs:
            f.material_index = m["steel_304l"]
            f.smooth = True
    geo.add_cylinder_between(
        bm, (c1x - 0.25, c1y + 0.10, 0.282), (c1x + 0.25, c1y + 0.10, 0.282), r0=0.016, segs=12, bevel_caps=0.003, mat_idx=m["steel_304l"]
    )
    # Tapa abierta hacia +Y (aprox 102 deg) con espuma interior
    geo.add_beveled_box(
        bm, (c1x, c1y + 0.34, 0.54), (0.85, 0.09, 0.60), rot_euler=(math.radians(-12.0), 0.0, 0.0), bevel_width=0.010, bevel_segments=bseg, mat_idx=m["spacex_slate"]
    )
    geo.add_beveled_box(
        bm, (c1x, c1y + 0.30, 0.53), (0.76, 0.035, 0.52), rot_euler=(math.radians(-12.0), 0.0, 0.0), bevel_width=0.004, bevel_segments=1, mat_idx=m["foam_dark"]
    )

    # 2. Maletín FTS amarillo en (+0.85, -0.78)
    _add_case_shell((0.85, -0.78, 0.16), (0.64, 0.48, 0.32), m["caution_yellow"])
    geo.add_beveled_box(
        bm, (0.85, -0.78, 0.325), (0.24, 0.06, 0.035), bevel_width=0.004, bevel_segments=1, mat_idx=m["spacex_slate"]
    )

    # 3. Maletín de objetivos SMR / accesorios en (+0.05, +0.92) -> llega a Y = +1.100 m exacto!
    _add_case_shell((0.05, 0.92, 0.10), (0.48, 0.36, 0.20), m["spacex_slate"])
    geo.add_beveled_box(
        bm, (0.05, 0.92, 0.205), (0.20, 0.05, 0.030), bevel_width=0.004, bevel_segments=1, mat_idx=m["caution_yellow"]
    )

    return geo.finish_bmesh_to_object(
        f"{ASSET_ID}_Pelican_Cases",
        bm,
        mat_list,
        coll,
        parent=root,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )


def build_asset(profile: str = "CINEMA") -> Dict[str, object]:
    prof = profile.upper()
    lod = "WEBGL" if prof == "WEBGL" else "CINEMA"

    geo.setup_metric_scene(clear_scene=True)
    coll, root = geo.create_asset_hierarchy(ASSET_ID, clear_existing=False)
    mat_list, m = _build_materials(profile="CINEMA")

    _build_laser_tracker_tripod_and_gimbal(m, mat_list, coll, root, lod=lod)
    _build_fts_arming_cart(m, mat_list, coll, root, lod=lod)
    _build_pelican_cases(m, mat_list, coll, root, lod=lod)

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
