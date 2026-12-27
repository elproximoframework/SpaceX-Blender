#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_19_tps_blanket_dispenser.py
=====================================
Generador paramétrico 100% original (Python/BMesh) en Blender 5.1.2 para
`MCH_19_tps_blanket_dispenser` (Carro dispensador de manta térmica TPS + escáner óptico).

Especificaciones clave:
  - Envolvente nominal: 2.20 m (X) x 1.10 m (Y) x 1.65 m (Z), base en Z = 0.000 m.
  - Manta térmica cerámica blanca fibrosa (`0.014 m` de espesor nominal, rollo Ø 0.54 m x 1.28 m).
  - Carro cortador lineal con disco de carburo y escáner óptico portátil de juntas TPS.
  - Rig: `CTRL_Empty` (`CTRL_BlanketRoll_Rot`, `CTRL_CutterBar_Slide`, `CTRL_HandheldScanner`).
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

ASSET_ID = "MCH_19_tps_blanket_dispenser"
FAMILY = "W4"
UV_SCALE = 0.5


def _build_materials(profile: str) -> Tuple[List[bpy.types.Material], Dict[str, int]]:
    base = pbr.build_machinery_materials(profile=profile)
    blanket_mat = pbr.make_organic_workshop_mat(
        "MCH_Mat_TPS_Blanket_Fibrous",
        hex_color="#ECEAE2",
        roughness=0.88,
        bump_scale=65.0,
        bump_strength=0.06,
        profile=profile,
    )
    scanner_body = pbr.make_industrial_paint_mat(
        "MCH_Mat_Scanner_Body",
        hex_color="#232830",
        metallic=0.22,
        rough_min=0.38,
        rough_max=0.52,
        coat_weight=0.10,
        profile=profile,
    )
    mat_map = {
        "spacex_slate": base["spacex_slate"],
        "miller_blue": base["miller_blue"],
        "blanket": blanket_mat,
        "steel_304l": base["steel_304l"],
        "cast_iron": base["cast_iron"],
        "brass": base["brass"],
        "safety_red": base["safety_red"],
        "scanner_body": scanner_body,
        "jlg_orange": base["jlg_orange"],
        "hmi_screen": base["hmi_screen"],
        "rubber_hose": base["rubber_hose"],
        "cab_glass": base["cab_glass"],
        "led_amber": base["led_amber"],
        "led_green": base["led_green"],
        "rubber_tire": base["rubber_tire"],
        "hazard_stripes": base["hazard_stripes"],
        "wll_plate": base["wll_plate"],
        "caution_yellow": base["caution_yellow"],
    }
    keys = list(mat_map.keys())
    return [mat_map[k] for k in keys], {k: i for i, k in enumerate(keys)}


def _add_caster_unit(
    bm: bmesh.types.BMesh,
    center_xy: Tuple[float, float],
    mats: Dict[str, int],
    segs: int,
    has_brake: bool = True,
) -> None:
    cx, cy = center_xy
    wheel_r = 0.075
    trail_y = -0.028
    geo.add_wheel_tire_assembly(
        bm,
        center=(cx, cy + trail_y, wheel_r),
        axis=(1.0, 0.0, 0.0),
        outer_radius=wheel_r,
        width=0.048,
        rim_radius_ratio=0.56,
        tread_lugs=0,
        segs=segs,
        mat_tire_idx=mats["rubber_tire"],
        mat_rim_idx=mats["cast_iron"],
        mat_bolt_idx=mats["steel_304l"],
    )
    geo.add_beveled_box(
        bm, center=(cx, cy, 0.202), dims=(0.115, 0.115, 0.016),
        bevel_width=0.003, bevel_segments=1, mat_idx=mats["cast_iron"],
    )
    for sx in (-0.04, 0.04):
        for sy in (-0.04, 0.04):
            geo.add_hex_bolt(
                bm, (cx + sx, cy + sy, 0.210), normal=(0.0, 0.0, 1.0),
                bolt_radius=0.007, head_height=0.007, mat_idx=mats["steel_304l"],
            )
    geo.add_cylinder_between(
        bm, (cx, cy, 0.172), (cx, cy, 0.194), r0=0.046, r1=0.050,
        segs=max(12, segs), bevel_caps=0.002, mat_idx=mats["steel_304l"],
    )
    for sgn in (-1.0, 1.0):
        geo.add_beveled_box(
            bm, center=(cx + sgn * 0.036, cy + trail_y * 0.5, 0.122),
            dims=(0.010, 0.072, 0.098), rot_euler=(math.radians(16.0), 0.0, 0.0),
            bevel_width=0.002, bevel_segments=1, mat_idx=mats["cast_iron"],
        )
    geo.add_cylinder_between(
        bm, (cx - 0.046, cy + trail_y, wheel_r), (cx + 0.046, cy + trail_y, wheel_r),
        r0=0.011, segs=10, mat_idx=mats["steel_304l"],
    )
    if has_brake:
        geo.add_beveled_box(
            bm, center=(cx, cy + trail_y - 0.054, 0.118), dims=(0.054, 0.040, 0.010),
            rot_euler=(math.radians(-20.0), 0.0, 0.0), bevel_width=0.002, bevel_segments=1,
            mat_idx=mats["caution_yellow"],
        )


def _add_extruded_blanket_sheet(
    bm: bmesh.types.BMesh,
    pts_yz: List[Tuple[float, float]],
    x0: float,
    x1: float,
    thickness: float,
    mat_idx: int,
) -> None:
    """Construye una lámina cerrada de manta térmica de espesor exacto (0.014 m) entre x0 y x1."""
    if len(pts_yz) < 2:
        return
    half_t = 0.5 * thickness
    top_pts: List[Vector] = []
    bot_pts: List[Vector] = []
    n_pts = len(pts_yz)
    for i, (py, pz) in enumerate(pts_yz):
        if i == 0:
            dy, dz = pts_yz[1][0] - py, pts_yz[1][1] - pz
        elif i == n_pts - 1:
            dy, dz = py - pts_yz[-2][0], pz - pts_yz[-2][1]
        else:
            dy, dz = pts_yz[i + 1][0] - pts_yz[i - 1][0], pts_yz[i + 1][1] - pts_yz[i - 1][1]
        ln = max(1e-6, math.hypot(dy, dz))
        ny, nz = -dz / ln, dy / ln  # normal perpendicular en plano YZ
        top_pts.append(Vector((0.0, py + ny * half_t, pz + nz * half_t)))
        bot_pts.append(Vector((0.0, py - ny * half_t, pz - nz * half_t)))

    # Bucle cerrado de sección transversal en plano YZ
    sec = top_pts + list(reversed(bot_pts))
    ring0 = [bm.verts.new((x0, p.y, p.z)) for p in sec]
    ring1 = [bm.verts.new((x1, p.y, p.z)) for p in sec]
    m = len(sec)
    faces: List[bmesh.types.BMFace] = []
    faces.append(bm.faces.new(list(reversed(ring0))))
    faces.append(bm.faces.new(ring1))
    for k in range(m):
        nk = (k + 1) % m
        faces.append(bm.faces.new((ring0[k], ring0[nk], ring1[nk], ring1[k])))
    geo._recalc_part_normals(bm, faces)
    for f in faces:
        f.material_index = mat_idx


def build_asset(profile: str = "CINEMA") -> Tuple[Path, Path | None]:
    prof = profile.upper()
    is_cinema = prof == "CINEMA"
    segs_cyl = 24 if is_cinema else 14
    segs_hose = 20 if is_cinema else 12
    bevel_seg = 2 if is_cinema else 1

    geo.setup_metric_scene(clear_scene=True)
    mat_list, mats = _build_materials(prof)
    coll, root = geo.create_asset_hierarchy(ASSET_ID, clear_existing=False)

    # ------------------------------------------------------------------
    # 1. CHASIS MÓVIL, ESTANTE INFERIOR, TORRES LATERALES, MESA CORTE Y CONSOLA HMI
    #    Envolvente total X: -1.100..+1.100 (2.20 m), Y: -0.550..+0.550 (1.10 m)
    # ------------------------------------------------------------------
    bm_main = bmesh.new()
    # Marco base principal desplazado a X_centro = -0.10 m (X = -0.90..+0.70, Y = -0.48..+0.48)
    x_min_f, x_max_f = -0.90, 0.72
    y_half = 0.48
    z_ch = 0.235

    for sy in (-y_half, y_half):
        geo.add_structural_beam(
            bm_main, (x_min_f, sy, z_ch), (x_max_f, sy, z_ch),
            profile="RHS", height=0.050, width=0.050, web_t=0.005,
            bevel_width=0.002, mat_idx=mats["spacex_slate"],
        )
    for sx in (x_min_f, -0.45, 0.0, 0.42, x_max_f):
        geo.add_structural_beam(
            bm_main, (sx, -y_half + 0.025, z_ch), (sx, y_half - 0.025, z_ch),
            profile="RHS", height=0.048, width=0.048, web_t=0.005,
            bevel_width=0.002, mat_idx=mats["spacex_slate"],
        )

    # 4 Ruedas giratorias con freno total
    for cx, cy, brk in (
        (-0.80, -0.39, True),
        (0.62, -0.39, False),
        (-0.80, 0.39, False),
        (0.62, 0.39, True),
    ):
        _add_caster_unit(bm_main, (cx, cy), mats, segs=max(12, segs_cyl - 4), has_brake=brk)

    # Bandeja inferior porta-consumibles + rollo repuesto + cintas + cartuchos RTV
    geo.add_beveled_box(
        bm_main, center=(-0.09, 0.0, 0.272), dims=(1.48, 0.86, 0.024),
        bevel_width=0.004, bevel_segments=1, mat_idx=mats["spacex_slate"],
    )
    # Rollo de manta de repuesto embolsado en bandeja inferior
    geo.add_cylinder_between(
        bm_main, (-0.72, 0.14, 0.44), (0.38, 0.14, 0.44),
        r0=0.16, segs=segs_cyl, bevel_caps=0.015, mat_idx=mats["blanket"],
    )
    geo.add_cylinder_between(
        bm_main, (-0.75, 0.14, 0.44), (0.41, 0.14, 0.44),
        r0=0.042, segs=12, mat_idx=mats["cast_iron"],
    )
    # 2 rollos de cinta poliimida + 3 cartuchos adhesivo RTV en bandeja
    for idx_t in range(2):
        tx = -0.58 + idx_t * 0.22
        geo.add_cylinder_between(
            bm_main, (tx, -0.22, 0.284), (tx, -0.22, 0.364),
            r0=0.078, segs=16, bevel_caps=0.004, mat_idx=mats["jlg_orange"],
        )
    for idx_c in range(3):
        cx = -0.05 + idx_c * 0.11
        geo.add_cylinder_between(
            bm_main, (cx, -0.24, 0.284), (cx, -0.24, 0.49),
            r0=0.028, segs=12, bevel_caps=0.003, mat_idx=mats["hmi_screen"],
        )
        geo.add_cylinder_between(
            bm_main, (cx, -0.24, 0.49), (cx, -0.24, 0.56),
            r0=0.014, r1=0.004, segs=10, mat_idx=mats["brass"],
        )

    # Manillar ergonómico en extremo -X hasta X = -1.100 m (width_x = 2.20 m)
    for sy in (-0.34, 0.34):
        geo.add_cylinder_between(
            bm_main, (-0.88, sy, 0.26), (-1.080, sy, 0.98),
            r0=0.018, segs=segs_cyl, bevel_caps=0.002, mat_idx=mats["steel_304l"],
        )
        geo.add_cylinder_between(
            bm_main, (-0.82, sy, 0.98), (-1.080, sy, 0.98),
            r0=0.018, segs=segs_cyl, bevel_caps=0.002, mat_idx=mats["steel_304l"],
        )
    geo.add_cylinder_between(
        bm_main, (-1.080, -0.34, 0.98), (-1.080, 0.34, 0.98),
        r0=0.020, segs=segs_cyl, bevel_caps=0.003, mat_idx=mats["rubber_tire"],
    )

    # Torres verticales en A (X = -0.85 y X = +0.61 -> luz interior 1.415 m, centro exacto X=-0.12)
    tower_xs = (-0.85, 0.61)
    for tx in tower_xs:
        for sy_b, sy_t in ((-0.36, -0.09), (0.36, 0.09)):
            geo.add_structural_beam(
                bm_main, (tx, sy_b, 0.26), (tx, sy_t, 1.18),
                profile="RHS", height=0.055, width=0.045, web_t=0.005,
                bevel_width=0.002, mat_idx=mats["miller_blue"],
            )
        # Cabezal superior + chumacera U de fundición en Z = 1.08 m
        geo.add_beveled_box(
            bm_main, center=(tx, 0.0, 1.12), dims=(0.075, 0.24, 0.14),
            bevel_width=0.006, bevel_segments=bevel_seg, mat_idx=mats["cast_iron"],
        )
        geo.add_beveled_box(
            bm_main, center=(tx, 0.0, 1.21), dims=(0.085, 0.20, 0.04),
            bevel_width=0.004, bevel_segments=1, mat_idx=mats["caution_yellow"],
        )

    # Barra transversal superior + placa WLL 250 kg + bandas hazard
    geo.add_structural_beam(
        bm_main, (-0.85, 0.0, 1.24), (0.61, 0.0, 1.24),
        profile="RHS", height=0.045, width=0.045, web_t=0.004,
        bevel_width=0.002, mat_idx=mats["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_main, center=(-0.12, -0.495, 0.235), dims=(0.30, 0.014, 0.06),
        bevel_width=0.002, bevel_segments=1, mat_idx=mats["wll_plate"],
    )
    for hx in (-0.82, 0.64):
        geo.add_beveled_box(
            bm_main, center=(hx, -0.502, 0.235), dims=(0.14, 0.012, 0.048),
            bevel_width=0.002, bevel_segments=1, mat_idx=mats["hazard_stripes"],
        )

    # Rodillos guía de aluminio anodizado / 304L (Ø 46 mm) en cara -Y (despeja carro cortador)
    for ry, rz in ((-0.26, 0.94), (-0.32, 0.88)):
        geo.add_cylinder_between(
            bm_main, (-0.83, ry, rz), (0.59, ry, rz),
            r0=0.023, segs=segs_cyl, bevel_caps=0.002, mat_idx=mats["steel_304l"],
        )

    # Mesa de corte inclinada frontal (Y alcanza exactamente -0.550 m, Y_trasero +0.550 m para depth_y=1.10)
    geo.add_beveled_box(
        bm_main, center=(-0.12, -0.435, 0.835), dims=(1.44, 0.230, 0.028),
        rot_euler=(math.radians(14.0), 0.0, 0.0),
        bevel_width=0.005, bevel_segments=bevel_seg, mat_idx=mats["spacex_slate"],
    )
    # Tope de paragolpe trasero en +Y=+0.550 para simetría Y (-0.550..+0.550 = 1.100 m)
    geo.add_beveled_box(
        bm_main, center=(-0.12, 0.525, 0.235), dims=(1.40, 0.050, 0.052),
        bevel_width=0.006, bevel_segments=1, mat_idx=mats["rubber_tire"],
    )
    # Escala métrica grabada 0-1300 mm + barra pisadora con muelles + carril lineal del cortador
    geo.add_beveled_box(
        bm_main, center=(-0.12, -0.47, 0.846), dims=(1.36, 0.036, 0.008),
        rot_euler=(math.radians(14.0), 0.0, 0.0),
        bevel_width=0.001, bevel_segments=1, mat_idx=mats["wll_plate"],
    )
    geo.add_cylinder_between(
        bm_main, (-0.85, -0.39, 0.928), (0.61, -0.39, 0.928),
        r0=0.013, segs=12, mat_idx=mats["steel_304l"],
    )
    # Soportes del carril lineal (caras interiores en X=-0.8275 y +0.5875 -> ±0.7075 m desde -0.12)
    for sx in (-0.85, 0.61):
        geo.add_beveled_box(
            bm_main, center=(sx, -0.40, 0.892), dims=(0.045, 0.14, 0.098),
            bevel_width=0.003, bevel_segments=1, mat_idx=mats["cast_iron"],
        )

    # Manta térmica blanca fibrosa alimentada sobre los rodillos hasta la mesa de corte (0.014 m)
    tail_pts_yz = [
        (-0.08, 0.84),
        (-0.22, 0.945),
        (-0.32, 0.915),
        (-0.42, 0.862),
        (-0.52, 0.818),
        (-0.54, 0.72),
    ]
    _add_extruded_blanket_sheet(
        bm_main, tail_pts_yz, x0=-0.74, x1=0.50, thickness=0.014, mat_idx=mats["blanket"]
    )

    # Consola HMI / Caja DAQ IP54 en extremo +X + torre LED hasta Z = 1.650 m
    geo.add_structural_beam(
        bm_main, (0.72, -0.28, 0.26), (0.72, -0.28, 1.18),
        profile="RHS", height=0.055, width=0.055, web_t=0.005,
        bevel_width=0.002, mat_idx=mats["spacex_slate"],
    )
    geo.add_structural_beam(
        bm_main, (0.72, 0.24, 0.26), (0.72, 0.24, 0.98),
        profile="RHS", height=0.045, width=0.045, web_t=0.004,
        bevel_width=0.002, mat_idx=mats["spacex_slate"],
    )
    geo.add_structural_beam(
        bm_main, (0.58, -0.28, 0.95), (0.98, -0.28, 0.95),
        profile="RHS", height=0.045, width=0.045, web_t=0.004,
        bevel_width=0.002, mat_idx=mats["spacex_slate"],
    )
    # Armario DAQ / Batería con pantalla HMI, seta E-Stop y racores MIL de latón
    geo.add_beveled_box(
        bm_main, center=(0.82, -0.10, 0.72), dims=(0.26, 0.34, 0.36),
        bevel_width=0.010, bevel_segments=bevel_seg, mat_idx=mats["miller_blue"],
    )
    geo.add_beveled_box(
        bm_main, center=(0.84, -0.10, 1.02), dims=(0.24, 0.30, 0.20),
        rot_euler=(0.0, math.radians(-22.0), 0.0),
        bevel_width=0.008, bevel_segments=bevel_seg, mat_idx=mats["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_main, center=(0.945, -0.10, 1.055), dims=(0.012, 0.22, 0.13),
        rot_euler=(0.0, math.radians(-22.0), 0.0),
        bevel_width=0.002, bevel_segments=1, mat_idx=mats["hmi_screen"],
    )
    # Seta E-Stop roja sobre base amarilla
    geo.add_cylinder_between(
        bm_main, (0.85, -0.28, 0.97), (0.85, -0.28, 1.00),
        r0=0.028, segs=12, mat_idx=mats["caution_yellow"],
    )
    geo.add_cylinder_between(
        bm_main, (0.85, -0.28, 1.00), (0.85, -0.28, 1.032),
        r0=0.022, segs=12, bevel_caps=0.004, mat_idx=mats["safety_red"],
    )
    # Torre de estado LED (cima exacta en Z = 1.650 m -> height_z = 1.65 m)
    geo.add_cylinder_between(
        bm_main, (0.72, 0.24, 0.98), (0.72, 0.24, 1.50),
        r0=0.016, segs=12, mat_idx=mats["steel_304l"],
    )
    geo.add_cylinder_between(
        bm_main, (0.72, 0.24, 1.50), (0.72, 0.24, 1.575),
        r0=0.032, segs=16, mat_idx=mats["led_green"],
    )
    geo.add_cylinder_between(
        bm_main, (0.72, 0.24, 1.575), (0.72, 0.24, 1.650),
        r0=0.032, segs=16, bevel_caps=0.005, mat_idx=mats["led_amber"],
    )

    # Funda acolchada (holster) para el escáner óptico en brazo +X
    geo.add_beveled_box(
        bm_main, center=(0.98, -0.28, 0.96), dims=(0.14, 0.16, 0.14),
        bevel_width=0.006, bevel_segments=1, mat_idx=mats["cast_iron"],
    )
    # Cable umbilical industrial catenario (2.2 m equivalente) entre caja DAQ y funda del escáner
    geo.add_catenary_hose(
        bm_main, (0.82, -0.26, 0.58), (0.98, -0.26, 0.88),
        sag=0.22, radius=0.011, segs_length=segs_hose, segs_radial=10,
        tangent0=(0.25, -0.15, -0.5), tangent1=(-0.15, -0.15, 0.5),
        add_fittings=True, fitting_len=0.04,
        mat_hose_idx=mats["rubber_hose"], mat_fitting_idx=mats["brass"],
    )
    geo.add_catenary_hose(
        bm_main, (0.76, -0.26, 0.62), (0.94, -0.24, 0.95),
        sag=0.14, radius=0.009, segs_length=segs_hose, segs_radial=8,
        add_fittings=True, fitting_len=0.035,
        mat_hose_idx=mats["rubber_hose"], mat_fitting_idx=mats["brass"],
    )

    geo.finish_bmesh_to_object(
        "MCH_19_Frame_And_Console_Assembly",
        bm_main,
        mat_list,
        coll,
        parent=root,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )

    # ------------------------------------------------------------------
    # 2. ROLLO DE MANTA TÉRMICA + EJE MANDRIL + FRENO (`CTRL_BlanketRoll_Rot`)
    # ------------------------------------------------------------------
    ctrl_roll = geo.create_ctrl_empty(
        "CTRL_BlanketRoll_Rot", location=(-0.12, 0.0, 1.08), coll=coll, parent=root, size=0.30
    )
    bm_roll = bmesh.new()
    # Eje mandril acero Ø 50 mm (desde X_local = -0.80 hasta +0.81 para cruzar torres en ±0.73)
    geo.add_cylinder_between(
        bm_roll, (-0.80, 0.0, 0.0), (0.81, 0.0, 0.0),
        r0=0.025, segs=segs_cyl, bevel_caps=0.002, mat_idx=mats["steel_304l"],
    )
    # Conos centradores escalonados de aluminio (Ø 76/152 mm)
    for sx, dir_x in ((-0.64, 1.0), (0.64, -1.0)):
        geo.add_cylinder_between(
            bm_roll, (sx - dir_x * 0.05, 0.0, 0.0), (sx + dir_x * 0.06, 0.0, 0.0),
            r0=0.095, r1=0.048, segs=segs_cyl, bevel_caps=0.003, mat_idx=mats["steel_304l"],
        )
    # Disco de freno de fricción + volante tensor de estrella en extremo +X
    geo.add_cylinder_between(
        bm_roll, (0.76, 0.0, 0.0), (0.778, 0.0, 0.0),
        r0=0.105, segs=segs_cyl, bevel_caps=0.002, mat_idx=mats["cast_iron"],
    )
    geo.add_cylinder_between(
        bm_roll, (0.795, 0.0, 0.0), (0.825, 0.0, 0.0),
        r0=0.065, segs=8, bevel_caps=0.004, mat_idx=mats["caution_yellow"],
    )
    # Rollo principal de manta cerámica blanca fibrosa (Ø 0.54 m x 1.26 m)
    geo.add_cylinder_between(
        bm_roll, (-0.63, 0.0, 0.0), (0.63, 0.0, 0.0),
        r0=0.270, segs=max(24, segs_cyl), bevel_caps=0.014, mat_idx=mats["blanket"],
    )
    # Núcleo interior de cartón/acero visible en tapas
    geo.add_cylinder_between(
        bm_roll, (-0.638, 0.0, 0.0), (0.638, 0.0, 0.0),
        r0=0.076, segs=18, bevel_caps=0.002, mat_idx=mats["cast_iron"],
    )

    geo.finish_bmesh_to_object(
        "MCH_19_BlanketRoll_Assembly",
        bm_roll,
        mat_list,
        coll,
        parent=ctrl_roll,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="CYL",
        uv_scale=UV_SCALE,
    )

    # ------------------------------------------------------------------
    # 3. CARRO CORTADOR LINEAL DE CARBURO (`CTRL_CutterBar_Slide`)
    #    Parented under static `MCH_19_CutterRail_Socket` at (-0.12, -0.39, 0.925)
    #    so `CTRL_CutterBar_Slide` rests at (0,0,0) with local travel [-0.62, +0.62].
    # ------------------------------------------------------------------
    rail_socket = geo.create_ctrl_empty(
        "MCH_19_CutterRail_Socket",
        location=(-0.12, -0.39, 0.925),
        coll=coll,
        parent=root,
        display_type="PLAIN_AXES",
        size=0.14,
    )
    ctrl_cut = geo.create_ctrl_empty(
        "CTRL_CutterBar_Slide",
        location=(0.0, 0.0, 0.0),
        coll=coll,
        parent=rail_socket,
        size=0.20,
    )
    lim_cut = ctrl_cut.constraints.new(type="LIMIT_LOCATION")
    lim_cut.use_min_x = True
    lim_cut.use_max_x = True
    lim_cut.min_x = -0.62
    lim_cut.max_x = 0.62
    lim_cut.owner_space = "LOCAL"

    bm_cut = bmesh.new()
    # Cuerpo en horquilla abierta alrededor del eje guía (Y=0, Z=+0.003, r=0.013) para 0 colisión BVH
    geo.add_beveled_box(
        bm_cut, center=(0.0, 0.0, 0.028), dims=(0.11, 0.068, 0.020),
        bevel_width=0.004, bevel_segments=bevel_seg, mat_idx=mats["safety_red"],
    )
    geo.add_beveled_box(
        bm_cut, center=(0.0, -0.025, 0.005), dims=(0.11, 0.018, 0.034),
        bevel_width=0.003, bevel_segments=1, mat_idx=mats["safety_red"],
    )
    geo.add_beveled_box(
        bm_cut, center=(0.0, 0.025, 0.005), dims=(0.11, 0.018, 0.034),
        bevel_width=0.003, bevel_segments=1, mat_idx=mats["safety_red"],
    )
    # Disco rotativo de carburo + guarda (despejado sobre la manta para reposo sin intersección)
    geo.add_cylinder_between(
        bm_cut, (-0.008, -0.038, 0.008), (0.008, -0.038, 0.008),
        r0=0.024, segs=segs_cyl, bevel_caps=0.002, mat_idx=mats["steel_304l"],
    )
    # Empuñadura en T ergonómica superior
    geo.add_cylinder_between(
        bm_cut, (0.0, 0.0, 0.038), (0.0, 0.0, 0.082),
        r0=0.012, segs=10, mat_idx=mats["steel_304l"],
    )
    geo.add_cylinder_between(
        bm_cut, (-0.050, 0.0, 0.086), (0.050, 0.0, 0.086),
        r0=0.016, segs=12, bevel_caps=0.003, mat_idx=mats["rubber_tire"],
    )

    geo.finish_bmesh_to_object(
        "MCH_19_CutterCarriage_Assembly",
        bm_cut,
        mat_list,
        coll,
        parent=ctrl_cut,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )

    # ------------------------------------------------------------------
    # 4. ESCÁNER ÓPTICO PORTÁTIL DE JUNTAS TPS (`CTRL_HandheldScanner`)
    #    Extremo +X en X = +1.100 m para envolvente exacta width_x = 2.20 m
    # ------------------------------------------------------------------
    ctrl_scan = geo.create_ctrl_empty(
        "CTRL_HandheldScanner", location=(0.98, -0.26, 1.07), coll=coll, parent=root, size=0.22
    )
    bm_scan = bmesh.new()
    # Cuerpo principal biselado del escáner óptico (llega a X_world = +1.100 m)
    geo.add_beveled_box(
        bm_scan, center=(0.02, 0.0, 0.04), dims=(0.20, 0.13, 0.085),
        bevel_width=0.012, bevel_segments=bevel_seg, mat_idx=mats["scanner_body"],
    )
    # Paragolpe perimetral naranja de goma antichoque
    geo.add_beveled_box(
        bm_scan, center=(0.045, 0.0, 0.04), dims=(0.15, 0.145, 0.095),
        bevel_width=0.010, bevel_segments=bevel_seg, mat_idx=mats["jlg_orange"],
    )
    # Doble ventana óptica de zafiro + anillo LED láser en cara -Y
    for ox in (-0.032, 0.048):
        geo.add_cylinder_between(
            bm_scan, (ox, -0.068, 0.042), (ox, -0.078, 0.042),
            r0=0.024, segs=16, bevel_caps=0.002, mat_idx=mats["led_amber"],
        )
        geo.add_cylinder_between(
            bm_scan, (ox, -0.075, 0.042), (ox, -0.082, 0.042),
            r0=0.018, segs=16, mat_idx=mats["cab_glass"],
        )
    # Pantalla OLED trasera
    geo.add_beveled_box(
        bm_scan, center=(0.01, 0.068, 0.045), dims=(0.095, 0.008, 0.055),
        bevel_width=0.001, bevel_segments=1, mat_idx=mats["hmi_screen"],
    )
    # Empuñadura pistola + gatillo + conector inferior
    geo.add_cylinder_between(
        bm_scan, (0.0, 0.0, 0.0), (-0.015, 0.02, -0.145),
        r0=0.023, r1=0.019, segs=12, bevel_caps=0.003, mat_idx=mats["rubber_tire"],
    )
    geo.add_cylinder_between(
        bm_scan, (-0.015, 0.02, -0.145), (-0.015, 0.02, -0.175),
        r0=0.014, segs=10, mat_idx=mats["brass"],
    )

    geo.finish_bmesh_to_object(
        "MCH_19_HandheldScanner_Assembly",
        bm_scan,
        mat_list,
        coll,
        parent=ctrl_scan,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )

    # Aterrizar en Z = 0.000 m manteniendo MCH_19_tps_blanket_dispenser_Root en (0, 0, 0)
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
        build_asset("CINEMA")
    if args.profile in ("WEBGL", "BOTH"):
        build_asset("WEBGL")
    return 0


if __name__ == "__main__":
    sys.exit(main())
