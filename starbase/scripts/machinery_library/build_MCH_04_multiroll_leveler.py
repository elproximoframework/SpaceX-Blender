#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_04_multiroll_leveler.py
=================================
Generador paramétrico 100% original en Python/BMesh para Blender 5.1.2:
  MCH_04_multiroll_leveler — Aplanadora enderezadora multi-rodillo de precisión
  con respaldo (9 rodillos de trabajo en 5 bancos de apoyo, paso de banda 304L
  de 1.83 m a cota Z = 1.210 m) para la familia W1_bobinas_rolado.

Envolvente exacta: 4.80 m (X) x 3.00 m (Y) x 2.30 m (Z), base en Z = 0.000 m,
origen (0, 0, 0), rig CTRL_Empty (CTRL_UpperHead_Z, CTRL_WorkRolls_Rot,
CTRL_EntryGuide_Adjust). Soporta --profile CINEMA|WEBGL|BOTH.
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

ASSET_ID = "MCH_04_multiroll_leveler"
FAMILY = "W1"


@dataclass(frozen=True)
class LODParams:
    profile: str
    roll_segs: int
    cyl_segs: int
    small_cyl_segs: int
    hose_len_segs: int
    hose_rad_segs: int
    bevel_segs: int
    bolt_ring_count: int
    sheet_nx: int
    drag_pitch: float


def _get_lod(profile: str) -> LODParams:
    if profile.upper() == "WEBGL":
        return LODParams(
            profile="WEBGL",
            roll_segs=14,
            cyl_segs=10,
            small_cyl_segs=6,
            hose_len_segs=8,
            hose_rad_segs=5,
            bevel_segs=1,
            bolt_ring_count=4,
            sheet_nx=12,
            drag_pitch=0.16,
        )
    return LODParams(
        profile="CINEMA",
        roll_segs=24,
        cyl_segs=18,
        small_cyl_segs=10,
        hose_len_segs=12,
        hose_rad_segs=8,
        bevel_segs=2,
        bolt_ring_count=8,
        sheet_nx=24,
        drag_pitch=0.09,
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


def _add_limit_rot_y(
    obj: bpy.types.Object,
    deg_min: float = -360.0,
    deg_max: float = 360.0,
) -> None:
    con = obj.constraints.new(type="LIMIT_ROTATION")
    con.owner_space = "LOCAL"
    con.use_limit_x = True
    con.min_x = 0.0
    con.max_x = 0.0
    con.use_limit_y = True
    con.min_y = math.radians(deg_min)
    con.max_y = math.radians(deg_max)
    con.use_limit_z = True
    con.min_z = 0.0
    con.max_z = 0.0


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
    """Construye una lámina curva cerrada estanca entre z_bot_fn(x,y) y z_top_fn(x,y)."""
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
                    (top_grid[ix][iy], top_grid[ix + 1][iy], top_grid[ix + 1][iy + 1], top_grid[ix][iy + 1])
                )
            )
            faces.append(
                bm.faces.new(
                    (bot_grid[ix][iy + 1], bot_grid[ix + 1][iy + 1], bot_grid[ix + 1][iy], bot_grid[ix][iy])
                )
            )

    for ix in range(nx):
        faces.append(
            bm.faces.new((bot_grid[ix][0], bot_grid[ix + 1][0], top_grid[ix + 1][0], top_grid[ix][0]))
        )
        faces.append(
            bm.faces.new((top_grid[ix][ny], top_grid[ix + 1][ny], bot_grid[ix + 1][ny], bot_grid[ix][ny]))
        )
    for iy in range(ny):
        faces.append(
            bm.faces.new((top_grid[0][iy], top_grid[0][iy + 1], bot_grid[0][iy + 1], bot_grid[0][iy]))
        )
        faces.append(
            bm.faces.new((bot_grid[nx][iy], bot_grid[nx][iy + 1], top_grid[nx][iy + 1], top_grid[nx][iy]))
        )

    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True
    return faces


def _build_materials(profile: str) -> Tuple[List[bpy.types.Material], Dict[str, int]]:
    mats_dict = pbr.build_machinery_materials(profile=profile)
    leveler_blue = pbr.make_industrial_paint_mat(
        "MCH_Mat_Leveler_Blue",
        hex_color="#1F4E79",
        wear_amount=0.22,
        grime_ao_strength=0.35,
        metallic=0.22,
        rough_min=0.32,
        rough_max=0.48,
        coat_weight=0.35,
        profile=profile,
    )
    ordered: List[Tuple[str, bpy.types.Material]] = [
        ("spacex_slate", mats_dict["spacex_slate"]),         # 0
        ("leveler_blue", leveler_blue),                      # 1
        ("caution_yellow", mats_dict["caution_yellow"]),     # 2
        ("chrome_rod", mats_dict["chrome_rod"]),             # 3
        ("steel_304l", mats_dict["steel_304l"]),             # 4
        ("cast_iron", mats_dict["cast_iron"]),               # 5
        ("structural_steel", mats_dict["structural_steel"]), # 6
        ("brass", mats_dict["brass"]),                       # 7
        ("galvanized", mats_dict["galvanized"]),             # 8
        ("rubber_hose", mats_dict["rubber_hose"]),           # 9
        ("steel_mesh_woven", mats_dict["steel_mesh_woven"]), # 10
        ("hazard_stripes", mats_dict["hazard_stripes"]),     # 11
        ("safety_sign", mats_dict["safety_sign"]),           # 12
        ("wll_plate", mats_dict["wll_plate"]),               # 13
        ("hmi_screen", mats_dict["hmi_screen"]),             # 14
        ("led_green", mats_dict["led_green"]),               # 15
        ("led_amber", mats_dict["led_amber"]),               # 16
        ("safety_red", mats_dict["safety_red"]),             # 17
    ]
    mat_list = [m for _, m in ordered]
    idx_map = {k: i for i, (k, _) in enumerate(ordered)}
    return mat_list, idx_map


def _build_single_work_roll_bm(lod: LODParams, mi: Dict[str, int], include_spline: bool = True) -> bmesh.types.BMesh:
    """Construye un rodillo de trabajo centrado en (0, 0, 0) alineado con eje Y."""
    bm = bmesh.new()
    # Cuerpo templado principal Ø 0.160 m x 2.00 m (Y in [-1.00, +1.00])
    geo.add_cylinder_between(
        bm, (0.0, -1.00, 0.0), (0.0, 1.00, 0.0),
        r0=0.080, segs=lod.roll_segs, bevel_caps=0.006, mat_idx=mi["chrome_rod"],
    )
    # Muñones de apoyo escalonados en ambos extremos + chock collars
    for sgn in (-1.0, 1.0):
        geo.add_cylinder_between(
            bm, (0.0, sgn * 1.00, 0.0), (0.0, sgn * 1.18, 0.0),
            r0=0.055, segs=lod.small_cyl_segs, bevel_caps=0.004, mat_idx=mi["structural_steel"],
        )
        geo.add_beveled_box(
            bm, (0.0, sgn * 1.09, 0.0), (0.15, 0.12, 0.15),
            bevel_width=0.005, bevel_segments=1, mat_idx=mi["cast_iron"],
        )
    # Espiga estriada en lado accionamiento (+Y) hacia árbol cardán
    if include_spline:
        geo.add_cylinder_between(
            bm, (0.0, 1.18, 0.0), (0.0, 1.24, 0.0),
            r0=0.040, segs=lod.small_cyl_segs, bevel_caps=0.003, mat_idx=mi["galvanized"],
        )
    return bm


def build_mch04(profile: str = "CINEMA") -> bpy.types.Object:
    lod = _get_lod(profile)
    geo.setup_metric_scene(clear_scene=True)
    coll, root = geo.create_asset_hierarchy(ASSET_ID, clear_existing=False)
    mat_list, mi = _build_materials(lod.profile)

    lower_xs = (-0.72, -0.36, 0.0, 0.36, 0.72)
    upper_xs = (-0.54, -0.18, 0.18, 0.54)
    lower_z = 1.127
    upper_z = 1.312
    backup_ys = (-0.76, -0.38, 0.0, 0.38, 0.76)

    # ==========================================================================
    # 1. BANCADA PRINCIPAL, BASTIDORES LATERALES, RESPALDO INFERIOR Y HUSILLOS
    # ==========================================================================
    bm_frame = bmesh.new()

    # 4 zapatas de anclaje en Z = 0.000..0.06 m con cartelas y 16 pernos M24
    for px in (-1.05, 1.05):
        for py in (-1.12, 1.12):
            geo.add_beveled_box(
                bm_frame, (px, py, 0.03), (0.42, 0.36, 0.06), bevel_width=0.006,
                bevel_segments=lod.bevel_segs, mat_idx=mi["cast_iron"],
            )
            for bx in (-0.14, 0.14):
                for by in (-0.12, 0.12):
                    geo.add_hex_bolt(
                        bm_frame, (px + bx, py + by, 0.06), normal=(0.0, 0.0, 1.0),
                        bolt_radius=0.018, head_height=0.020, with_washer=True, mat_idx=mi["galvanized"],
                    )
            # Cartela triangular / nervio vertical en zapata
            geo.add_beveled_box(
                bm_frame, (px, py * 0.96, 0.12), (0.28, 0.04, 0.12), bevel_width=0.004,
                bevel_segments=1, mat_idx=mi["structural_steel"],
            )

    # Bancada inferior cajón (Z = 0.06..0.72 m)
    geo.add_beveled_box(
        bm_frame, (0.0, 0.0, 0.39), (2.46, 2.34, 0.66), bevel_width=0.014,
        bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_slate"],
    )
    # Placa cama mecanizada con listones en T (Z = 0.72..0.84 m)
    geo.add_beveled_box(
        bm_frame, (0.0, 0.0, 0.78), (2.26, 2.02, 0.12), bevel_width=0.008,
        bevel_segments=lod.bevel_segs, mat_idx=mi["structural_steel"],
    )
    for ty in (-0.75, -0.375, 0.0, 0.375, 0.75):
        geo.add_beveled_box(
            bm_frame, (0.0, ty, 0.85), (2.16, 0.06, 0.022), bevel_width=0.003,
            bevel_segments=1, mat_idx=mi["cast_iron"],
        )

    # 2 bastidores laterales macizos (Y = +-1.09 m, espesor 0.16 m -> ventana libre [-1.01, +1.01])
    for sy in (-1.09, 1.09):
        # Pórtico trasero (-X) y delantero (+X) formando ventana de rodillos (Z = 0.72..2.18)
        for px in (-0.98, 0.98):
            geo.add_beveled_box(
                bm_frame, (px, sy, 1.45), (0.50, 0.16, 1.46), bevel_width=0.012,
                bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_slate"],
            )
        # Puente inferior de ventana y dintel superior de bastidor
        geo.add_beveled_box(
            bm_frame, (0.0, sy, 0.88), (1.48, 0.16, 0.32), bevel_width=0.01,
            bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_slate"],
        )
        geo.add_beveled_box(
            bm_frame, (0.0, sy, 2.03), (2.46, 0.18, 0.30), bevel_width=0.012,
            bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_slate"],
        )
        # Rigidizadores verticales en perfil I en caras exteriores
        for rx in (-1.12, -0.56, 0.0, 0.56, 1.12):
            geo.add_structural_beam(
                bm_frame, (rx, sy + (0.095 if sy > 0 else -0.095), 0.10),
                (rx, sy + (0.095 if sy > 0 else -0.095), 2.15),
                profile="I", height=0.10, width=0.07, bevel_width=0.002,
                mat_idx=mi["spacex_slate"],
            )
        # Tapas de registro inferiores apernadas
        for hx in (-0.65, 0.65):
            hy_face = sy + (0.085 if sy > 0 else -0.085)
            geo.add_beveled_box(
                bm_frame, (hx, hy_face, 0.40), (0.48, 0.03, 0.34), bevel_width=0.005,
                bevel_segments=1, mat_idx=mi["cast_iron"],
            )
            if lod.profile == "CINEMA":
                sgn_y = 1.0 if sy > 0 else -1.0
                for bx in (-0.19, 0.0, 0.19):
                    for bz in (-0.12, 0.12):
                        geo.add_hex_bolt(
                            bm_frame, (hx + bx, hy_face + sgn_y * 0.015, 0.40 + bz),
                            normal=(0.0, sgn_y, 0.0), bolt_radius=0.010, head_height=0.010,
                            with_washer=False, mat_idx=mi["galvanized"],
                        )

    # Vigas puente superiores transversales uniendo ambos bastidores (Z = 1.92..2.18 m)
    for tx in (-0.85, 0.0, 0.85):
        geo.add_beveled_box(
            bm_frame, (tx, 0.0, 2.04), (0.34, 2.02, 0.24), bevel_width=0.01,
            bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_slate"],
        )

    # 5 bancos inferiores de rodillos de respaldo (25 rodillos Ø 0.14 m en Z = 0.977)
    for rx in lower_xs:
        for by in backup_ys:
            geo.add_beveled_box(
                bm_frame, (rx, by, 0.88), (0.20, 0.26, 0.10), bevel_width=0.005,
                bevel_segments=1, mat_idx=mi["cast_iron"],
            )
            geo.add_cylinder_between(
                bm_frame, (rx, by - 0.11, 0.977), (rx, by + 0.11, 0.977),
                r0=0.070, segs=lod.cyl_segs, bevel_caps=0.004, mat_idx=mi["chrome_rod"],
            )
            geo.add_cylinder_between(
                bm_frame, (rx, by - 0.14, 0.977), (rx, by + 0.14, 0.977),
                r0=0.025, segs=lod.small_cyl_segs, mat_idx=mi["structural_steel"],
            )

    # 4 husillos sincronizados de apriete (Worm-gear jacks) coronando exactamente Z = 2.300 m
    for jx in (-0.85, 0.85):
        for jy in (-1.09, 1.09):
            # Caja sinfín superior
            geo.add_beveled_box(
                bm_frame, (jx, jy, 2.21), (0.24, 0.24, 0.12), bevel_width=0.008,
                bevel_segments=1, mat_idx=mi["cast_iron"],
            )
            # Caperuza protectora del husillo hasta Z_max = 2.300 m
            geo.add_cylinder_between(
                bm_frame, (jx, jy, 2.27), (jx, jy, 2.300),
                r0=0.065, segs=lod.small_cyl_segs, bevel_caps=0.004, mat_idx=mi["leveler_blue"],
            )
            # Eje roscado cromado descendente hacia tuerca del cabezal móvil
            geo.add_cylinder_between(
                bm_frame, (jx, jy, 1.56), (jx, jy, 2.18),
                r0=0.042, segs=lod.small_cyl_segs, mat_idx=mi["chrome_rod"],
            )
        # Eje cardán transversal de sincronización Y
        geo.add_cylinder_between(
            bm_frame, (jx, -0.97, 2.21), (jx, 0.97, 2.21),
            r0=0.028, segs=lod.small_cyl_segs, mat_idx=mi["galvanized"],
        )
    # Eje longitudinal de sincronización entre parejas delantera y trasera
    geo.add_cylinder_between(
        bm_frame, (-0.85, 1.09, 2.21), (0.85, 1.09, 2.21),
        r0=0.024, segs=lod.small_cyl_segs, mat_idx=mi["galvanized"],
    )

    # Mesa fija de entrada (+X, X = +1.23..+2.400, Y = +-1.02) con patas y zapatas ancladas en Z = 0.000 m
    for sy in (-1.02, 1.02):
        geo.add_beveled_box(
            bm_frame, (1.81, sy, 0.99), (1.14, 0.12, 0.22), bevel_width=0.008,
            bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_slate"],
        )
        geo.add_beveled_box(
            bm_frame, (2.24, sy, 0.45), (0.14, 0.14, 0.86), bevel_width=0.006,
            bevel_segments=1, mat_idx=mi["spacex_slate"],
        )
        geo.add_beveled_box(
            bm_frame, (2.24, sy, 0.025), (0.24, 0.24, 0.05), bevel_width=0.004,
            bevel_segments=1, mat_idx=mi["cast_iron"],
        )
    # Paragolpes frontal de entrada en X_max = +2.400 m exacto
    geo.add_beveled_box(
        bm_frame, (2.365, 0.0, 0.99), (0.07, 2.20, 0.18), bevel_width=0.006,
        bevel_segments=1, mat_idx=mi["hazard_stripes"],
    )
    # 3 rodillos locos inferiores fijos de entrada cromados (Z_top = 1.190 m < 1.195 m min chapa, Y in [-0.917, +0.917] despejando guías)
    for rx in (1.44, 1.78, 2.12):
        geo.add_cylinder_between(
            bm_frame, (rx, -0.917, 1.130), (rx, 0.917, 1.130),
            r0=0.060, segs=lod.cyl_segs, bevel_caps=0.004, mat_idx=mi["chrome_rod"],
        )
        for sy in (-1.0, 1.0):
            geo.add_cylinder_between(
                bm_frame, (rx, sy * 0.917, 1.130), (rx, sy * 0.985, 1.130),
                r0=0.022, segs=lod.small_cyl_segs, mat_idx=mi["structural_steel"],
            )
            geo.add_beveled_box(
                bm_frame, (rx, sy * 1.02, 1.130), (0.11, 0.08, 0.11), bevel_width=0.004,
                bevel_segments=1, mat_idx=mi["cast_iron"],
            )
    # Rodillo pinzador inferior fijo (X = +1.04, Z_top = 1.189 m < 1.195 m min chapa) + columnas hidráulicas
    geo.add_cylinder_between(
        bm_frame, (1.04, -0.99, 1.094), (1.04, 0.99, 1.094),
        r0=0.095, segs=lod.roll_segs, bevel_caps=0.006, mat_idx=mi["chrome_rod"],
    )
    for sy in (-1.00, 1.00):
        geo.add_beveled_box(
            bm_frame, (1.04, sy, 1.094), (0.18, 0.08, 0.18), bevel_width=0.005,
            bevel_segments=1, mat_idx=mi["cast_iron"],
        )
    for sy in (-1.09, 1.09):
        geo.add_beveled_box(
            bm_frame, (1.26, sy, 1.24), (0.14, 0.16, 0.30), bevel_width=0.008,
            bevel_segments=1, mat_idx=mi["caution_yellow"],
        )
        geo.add_hydraulic_cylinder(
            bm_frame, (1.26, sy, 1.38), (1.26, sy, 1.66),
            bore_radius=0.055, rod_radius=0.032, barrel_ratio=0.58,
            add_ports=True, add_clevis=False, segs=lod.small_cyl_segs,
            mat_barrel_idx=mi["leveler_blue"], mat_rod_idx=mi["chrome_rod"],
            mat_collar_idx=mi["structural_steel"], mat_brass_idx=mi["brass"],
        )

    geo.finish_bmesh_to_object(
        "MCH_04_MainFrame_Base_Housings", bm_frame, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 2. TREN DE POTENCIA LATERAL (+Y): CAJA PINIÓN, 9 CARDANES Y MOTOR 110 kW
    # ==========================================================================
    bm_drive = bmesh.new()

    # Pedestal soporte del tren de potencia en +Y (Z = 0.00..0.72 m)
    geo.add_beveled_box(
        bm_drive, (-0.15, 1.37, 0.36), (2.25, 0.24, 0.72), bevel_width=0.01,
        bevel_segments=lod.bevel_segs, mat_idx=mi["cast_iron"],
    )
    # Caja multiplicadora de distribución vertical (X in [-0.95, +0.95], Y in [1.34, 1.48], Z in [0.72, 1.54])
    geo.add_beveled_box(
        bm_drive, (0.0, 1.41, 1.13), (1.90, 0.14, 0.82), bevel_width=0.01,
        bevel_segments=lod.bevel_segs, mat_idx=mi["leveler_blue"],
    )
    # Tapa de inspección apernada y visor de nivel de aceite
    geo.add_beveled_box(
        bm_drive, (0.0, 1.485, 1.13), (1.50, 0.02, 0.56), bevel_width=0.004,
        bevel_segments=1, mat_idx=mi["structural_steel"],
    )
    if lod.profile == "CINEMA":
        for bx in (-0.65, -0.32, 0.0, 0.32, 0.65):
            for bz in (-0.23, 0.23):
                geo.add_hex_bolt(
                    bm_drive, (bx, 1.495, 1.13 + bz), normal=(0.0, 1.0, 0.0),
                    bolt_radius=0.010, head_height=0.010, with_washer=False, mat_idx=mi["galvanized"],
                )
    geo.add_cylinder_between(
        bm_drive, (0.78, 1.48, 0.96), (0.78, 1.50, 0.96),
        r0=0.024, segs=10, mat_idx=mi["hmi_screen"],
    )
    # Respiradero superior en latón
    geo.add_cylinder_between(
        bm_drive, (0.60, 1.41, 1.54), (0.60, 1.41, 1.60),
        r0=0.022, segs=8, mat_idx=mi["brass"],
    )

    # 9 árboles cardán con horquillas acoplando rodillos de trabajo a caja de distribución
    all_rolls = [(rx, lower_z) for rx in lower_xs] + [(rx, upper_z) for rx in upper_xs]
    for rx, rz in all_rolls:
        # Collarín entrada caja distribución
        geo.add_cylinder_between(
            bm_drive, (rx, 1.30, rz), (rx, 1.35, rz),
            r0=0.042, segs=lod.small_cyl_segs, mat_idx=mi["cast_iron"],
        )
        # Horquillas Cardan en ambos extremos
        for jy in (1.23, 1.29):
            geo.add_beveled_box(
                bm_drive, (rx, jy, rz), (0.068, 0.045, 0.068), bevel_width=0.004,
                bevel_segments=1, mat_idx=mi["structural_steel"],
            )
        # Tubo estriado telescópico del cardán
        geo.add_cylinder_between(
            bm_drive, (rx, 1.21, rz), (rx, 1.31, rz),
            r0=0.032, segs=lod.small_cyl_segs, bevel_caps=0.003, mat_idx=mi["chrome_rod"],
        )

    # Reductor primario a 90 grados y motor AC TEFC de 110 kW a lo largo de -X (X in [-1.85, -0.95], Y in [1.14, 1.500])
    geo.add_beveled_box(
        bm_drive, (-1.12, 1.32, 1.13), (0.34, 0.34, 0.42), bevel_width=0.012,
        bevel_segments=lod.bevel_segs, mat_idx=mi["leveler_blue"],
    )
    # Resguardo amarillo del acoplamiento elástico motor-reductor
    geo.add_beveled_box(
        bm_drive, (-1.34, 1.32, 1.13), (0.14, 0.24, 0.24), bevel_width=0.008,
        bevel_segments=1, mat_idx=mi["caution_yellow"],
    )
    # Cuerpo motor TEFC de 110 kW hasta Y_max = 1.500 m exacto
    geo.add_cylinder_between(
        bm_drive, (-1.82, 1.32, 1.13), (-1.41, 1.32, 1.13),
        r0=0.175, segs=lod.cyl_segs, bevel_caps=0.012, mat_idx=mi["leveler_blue"],
    )
    # Aletas radiales de refrigeración en motor (solo detalles clave para ligereza WebGL)
    n_fins = 10 if lod.profile == "CINEMA" else 6
    for kf in range(n_fins):
        ang = (2.0 * math.pi * kf) / n_fins
        fy = 1.32 + 0.178 * math.cos(ang)
        fz = 1.13 + 0.178 * math.sin(ang)
        geo.add_beveled_box(
            bm_drive, (-1.62, fy, fz), (0.32, 0.012, 0.012),
            rot_euler=(ang, 0.0, 0.0), bevel_width=0.002, bevel_segments=1,
            mat_idx=mi["cast_iron"],
        )
    # Caperuza ventilador trasero y caja de bornes
    geo.add_cylinder_between(
        bm_drive, (-1.92, 1.32, 1.13), (-1.82, 1.32, 1.13),
        r0=0.165, segs=lod.cyl_segs, bevel_caps=0.01, mat_idx=mi["cast_iron"],
    )
    geo.add_beveled_box(
        bm_drive, (-1.58, 1.32, 1.34), (0.18, 0.16, 0.10), bevel_width=0.006,
        bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    # Pata soporte del motor sobre bancada auxiliar
    geo.add_beveled_box(
        bm_drive, (-1.62, 1.32, 0.84), (0.48, 0.32, 0.24), bevel_width=0.008,
        bevel_segments=1, mat_idx=mi["cast_iron"],
    )

    geo.finish_bmesh_to_object(
        "MCH_04_DriveTrain_Gearbox_Motor", bm_drive, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 3. MESA DE SALIDA, HIDRÁULICA, RESGUARDOS MALLA Y CONSOLA HMI (-Y)
    # ==========================================================================
    bm_aux = bmesh.new()

    # Mesa de salida (-X, X in [-2.400, -1.23], Y in [-1.10, +1.10])
    for sy in (-1.02, 1.02):
        # Largueros y patas de apoyo en Z = 0.000 m
        geo.add_beveled_box(
            bm_aux, (-1.81, sy, 0.99), (1.14, 0.12, 0.22), bevel_width=0.008,
            bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_slate"],
        )
        geo.add_beveled_box(
            bm_aux, (-2.24, sy, 0.45), (0.14, 0.14, 0.86), bevel_width=0.006,
            bevel_segments=1, mat_idx=mi["spacex_slate"],
        )
        geo.add_beveled_box(
            bm_aux, (-2.24, sy, 0.025), (0.24, 0.24, 0.05), bevel_width=0.004,
            bevel_segments=1, mat_idx=mi["cast_iron"],
        )
    # Travesaño y paragolpes frontal en X_min = -2.400 m exacto
    geo.add_beveled_box(
        bm_aux, (-2.365, 0.0, 0.99), (0.07, 2.20, 0.18), bevel_width=0.006,
        bevel_segments=1, mat_idx=mi["hazard_stripes"],
    )
    # 3 rodillos cromados de soporte de salida (Z = 1.135)
    for rx in (-2.12, -1.78, -1.44):
        geo.add_cylinder_between(
            bm_aux, (rx, -0.98, 1.135), (rx, 0.98, 1.135),
            r0=0.060, segs=lod.cyl_segs, bevel_caps=0.004, mat_idx=mi["chrome_rod"],
        )
        for sy in (-1.02, 1.02):
            geo.add_beveled_box(
                bm_aux, (rx, sy, 1.135), (0.11, 0.08, 0.11), bevel_width=0.004,
                bevel_segments=1, mat_idx=mi["cast_iron"],
            )
    # Puente sensor óptico de planitud a la salida (X = -1.58)
    geo.add_structural_beam(
        bm_aux, (-1.58, -1.04, 1.10), (-1.58, -1.04, 1.48),
        profile="RHS", height=0.06, width=0.06, web_t=0.008, bevel_width=0.002,
        mat_idx=mi["structural_steel"],
    )
    geo.add_structural_beam(
        bm_aux, (-1.58, 1.04, 1.10), (-1.58, 1.04, 1.48),
        profile="RHS", height=0.06, width=0.06, web_t=0.008, bevel_width=0.002,
        mat_idx=mi["structural_steel"],
    )
    geo.add_beveled_box(
        bm_aux, (-1.58, 0.0, 1.48), (0.12, 2.16, 0.09), bevel_width=0.006,
        bevel_segments=1, mat_idx=mi["leveler_blue"],
    )
    for sx in (-0.65, 0.0, 0.65):
        geo.add_cylinder_between(
            bm_aux, (-1.58, sx, 1.38), (-1.58, sx, 1.44),
            r0=0.025, segs=8, mat_idx=mi["led_green"],
        )

    # Bloque hidráulico lado operador (-Y: X=+0.65, Y=-1.30, Z=0.88) + válvulas + manómetros
    geo.add_beveled_box(
        bm_aux, (0.65, -1.29, 0.88), (0.48, 0.18, 0.28), bevel_width=0.008,
        bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    for vx in (0.49, 0.60, 0.71, 0.82):
        geo.add_beveled_box(
            bm_aux, (vx, -1.32, 1.07), (0.07, 0.10, 0.09), bevel_width=0.004,
            bevel_segments=1, mat_idx=mi["leveler_blue"],
        )
    for gx in (0.52, 0.65, 0.78):
        geo.add_cylinder_between(
            bm_aux, (gx, -1.38, 0.92), (gx, -1.42, 0.92),
            r0=0.036, segs=12, mat_idx=mi["brass"],
        )
        geo.add_cylinder_between(
            bm_aux, (gx, -1.422, 0.92), (gx, -1.428, 0.92),
            r0=0.028, segs=12, mat_idx=mi["hmi_screen"],
        )
    # 6 mangueras trenzadas en catenaria con racores SAE de latón
    hose_routes = [
        ((0.48, -1.30, 0.74), (-0.42, -1.22, 0.68), 0.16),
        ((0.55, -1.30, 0.74), (-0.75, -1.22, 0.56), 0.22),
        ((0.62, -1.30, 1.02), (0.85, -1.16, 1.82), 0.14),
        ((0.72, -1.30, 1.02), (1.04, -1.10, 1.48), 0.15),
        ((0.80, -1.30, 0.74), (1.35, -1.24, 0.62), 0.18),
        ((-0.92, -1.24, 0.75), (-0.98, -1.24, 1.42), 0.12),
    ]
    for p0, p1, sag in hose_routes:
        geo.add_catenary_hose(
            bm_aux, p0, p1, sag=sag, radius=0.018,
            segs_length=lod.hose_len_segs, segs_radial=lod.hose_rad_segs,
            mat_hose_idx=mi["rubber_hose"], mat_fitting_idx=mi["brass"],
        )

    # Tubería rígida galvanizada y caja de empalme eléctrico
    geo.add_beveled_box(
        bm_aux, (-0.52, -1.25, 0.88), (0.36, 0.14, 0.42), bevel_width=0.008,
        bevel_segments=1, mat_idx=mi["spacex_slate"],
    )
    geo.add_cylinder_between(
        bm_aux, (-0.34, -1.25, 0.72), (0.41, -1.25, 0.72),
        r0=0.018, segs=lod.small_cyl_segs, mat_idx=mi["galvanized"],
    )
    geo.add_cylinder_between(
        bm_aux, (-0.52, -1.25, 0.10), (-0.52, -1.25, 0.67),
        r0=0.020, segs=lod.small_cyl_segs, mat_idx=mi["galvanized"],
    )

    # Mitad fija de la cadena portacables vertical en (-1.08, -1.24)
    geo.add_drag_chain(
        bm_aux, [(-1.08, -1.24, 0.55), (-1.08, -1.24, 1.15)],
        width=0.10, height=0.048, link_pitch=lod.drag_pitch,
        up_hint=(0.0, -1.0, 0.0), mat_body_idx=mi["cast_iron"], mat_pin_idx=mi["galvanized"],
    )

    # Pedestal articulado HMI en lado operador (-Y, alcanza Y_min = -1.500 m exacto!)
    hx, hy = 1.42, -1.32
    geo.add_beveled_box(
        bm_aux, (hx, hy, 0.04), (0.36, 0.36, 0.08), bevel_width=0.006,
        bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    geo.add_cylinder_between(
        bm_aux, (hx, hy, 0.08), (hx, hy, 1.24),
        r0=0.048, segs=lod.small_cyl_segs, mat_idx=mi["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_aux, (hx, hy - 0.04, 1.32), (0.48, 0.28, 0.14), rot_euler=(0.30, 0.0, 0.0),
        bevel_width=0.008, bevel_segments=1, mat_idx=mi["leveler_blue"],
    )
    geo.add_beveled_box(
        bm_aux, (hx, hy - 0.02, 1.50), (0.42, 0.10, 0.26), rot_euler=(0.24, 0.0, 0.0),
        bevel_width=0.006, bevel_segments=1, mat_idx=mi["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_aux, (hx, hy - 0.075, 1.50), (0.34, 0.02, 0.20), rot_euler=(0.24, 0.0, 0.0),
        bevel_width=0.002, bevel_segments=1, mat_idx=mi["hmi_screen"],
    )
    # Pulsadores + seta E-Stop en Y = -1.48..-1.500
    geo.add_cylinder_between(
        bm_aux, (hx - 0.14, hy - 0.10, 1.34), (hx - 0.14, hy - 0.15, 1.38),
        r0=0.024, segs=8, mat_idx=mi["led_green"],
    )
    geo.add_cylinder_between(
        bm_aux, (hx + 0.14, hy - 0.10, 1.34), (hx + 0.14, hy - 0.18, 1.39),
        r0=0.028, segs=10, mat_idx=mi["safety_red"],
    )
    # Baliza tricolor sobre HMI (separadores 4 mm -> 0 aristas no-manifold)
    geo.add_cylinder_between(
        bm_aux, (hx + 0.16, hy + 0.02, 1.62), (hx + 0.16, hy + 0.02, 1.88),
        r0=0.012, segs=8, mat_idx=mi["chrome_rod"],
    )
    geo.add_cylinder_between(
        bm_aux, (hx + 0.16, hy + 0.02, 1.720), (hx + 0.16, hy + 0.02, 1.792),
        r0=0.030, segs=10, mat_idx=mi["led_green"],
    )
    geo.add_cylinder_between(
        bm_aux, (hx + 0.16, hy + 0.02, 1.796), (hx + 0.16, hy + 0.02, 1.800),
        r0=0.031, segs=10, mat_idx=mi["cast_iron"],
    )
    geo.add_cylinder_between(
        bm_aux, (hx + 0.16, hy + 0.02, 1.804), (hx + 0.16, hy + 0.02, 1.876),
        r0=0.030, segs=10, mat_idx=mi["led_amber"],
    )

    # Pedestal auxiliar de E-Stop en salida (-X)
    geo.add_beveled_box(
        bm_aux, (-2.18, -1.26, 0.03), (0.24, 0.24, 0.06), bevel_width=0.005,
        bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    geo.add_cylinder_between(
        bm_aux, (-2.18, -1.26, 0.06), (-2.18, -1.26, 1.02),
        r0=0.035, segs=8, mat_idx=mi["caution_yellow"],
    )
    geo.add_beveled_box(
        bm_aux, (-2.18, -1.26, 1.06), (0.14, 0.14, 0.10), bevel_width=0.005,
        bevel_segments=1, mat_idx=mi["caution_yellow"],
    )
    geo.add_cylinder_between(
        bm_aux, (-2.18, -1.26, 1.11), (-2.18, -1.26, 1.16),
        r0=0.028, segs=10, mat_idx=mi["safety_red"],
    )

    # Resguardos de barra y malla tejida amarilla en ventana de rodillos (lado -Y operador)
    # Ventana inferior protegida con malla + ventana superior abierta con barras de seguridad para ver rodillos cromados
    geo.add_beveled_box(
        bm_aux, (0.0, -1.21, 1.37), (1.42, 0.035, 0.045), bevel_width=0.004,
        bevel_segments=1, mat_idx=mi["caution_yellow"],
    )
    geo.add_beveled_box(
        bm_aux, (0.0, -1.21, 0.98), (1.42, 0.035, 0.045), bevel_width=0.004,
        bevel_segments=1, mat_idx=mi["caution_yellow"],
    )
    for gx in (-0.68, 0.0, 0.68):
        geo.add_beveled_box(
            bm_aux, (gx, -1.21, 1.175), (0.045, 0.035, 0.36), bevel_width=0.004,
            bevel_segments=1, mat_idx=mi["caution_yellow"],
        )
    # Malla baja (Z = 0.99..1.14) dejando mitad superior visible con 2 barras protectoras cromadas
    geo.add_beveled_box(
        bm_aux, (0.0, -1.21, 1.06), (1.30, 0.012, 0.12), bevel_width=0.002,
        bevel_segments=1, mat_idx=mi["steel_mesh_woven"],
    )
    for bz in (1.20, 1.28):
        geo.add_cylinder_between(
            bm_aux, (-0.68, -1.21, bz), (0.68, -1.21, bz),
            r0=0.009, segs=8, mat_idx=mi["chrome_rod"],
        )

    # Placas WLL y advertencia en bastidor frontal (-Y)
    geo.add_beveled_box(
        bm_aux, (0.0, -1.19, 2.03), (0.86, 0.02, 0.22), bevel_width=0.004,
        bevel_segments=1, mat_idx=mi["wll_plate"],
    )
    geo.add_beveled_box(
        bm_aux, (-0.98, -1.19, 1.56), (0.34, 0.02, 0.24), bevel_width=0.004,
        bevel_segments=1, mat_idx=mi["safety_sign"],
    )

    geo.finish_bmesh_to_object(
        "MCH_04_Hydraulics_Guards_HMI", bm_aux, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 4. BANDA DE ACERO 304L EN TRÁNSITO (1.83 m ANCHO, COTA Z = 1.210 m)
    # ==========================================================================
    bm_strip = bmesh.new()
    _add_watertight_curved_slab(
        bm_strip,
        x_span=(-2.34, 2.34),
        y_span=(-0.915, 0.915),
        nx=lod.sheet_nx,
        ny=4,
        z_bot_fn=lambda x, y: (
            1.207
            + (0.012 * max(0.0, min(1.0, (x + 0.40) / 1.40)) * math.sin(2.0 * math.pi * x / 0.36))
        ),
        z_top_fn=lambda x, y: (
            1.213
            + (0.012 * max(0.0, min(1.0, (x + 0.40) / 1.40)) * math.sin(2.0 * math.pi * x / 0.36))
        ),
        mat_idx=mi["steel_304l"],
    )
    geo.finish_bmesh_to_object(
        "MCH_04_Sheet304L_PassThrough", bm_strip, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 5. CTRL_WorkRolls_Rot + 5 RODILLOS INFERIORES + 4 RODILLOS SUPERIORES
    # ==========================================================================
    roll_rot_pivot = (0.0, 0.0, lower_z)
    ctrl_rolls = geo.create_ctrl_empty(
        "CTRL_WorkRolls_Rot", location=roll_rot_pivot, coll=coll, parent=root,
        display_type="ARROWS", size=0.38,
    )
    _add_limit_rot_y(ctrl_rolls, -360.0, 360.0)

    # ==========================================================================
    # 6. CTRL_UpperHead_Z (CABEZAL SUPERIOR MÓVIL, RESPALDOS SUPERIORES Y DRAG CHAIN)
    # ==========================================================================
    head_pivot = (0.0, 0.0, 1.54)
    ctrl_head = geo.create_ctrl_empty(
        "CTRL_UpperHead_Z", location=head_pivot, coll=coll, parent=root,
        display_type="ARROWS", size=0.45,
    )
    _add_limit_loc(ctrl_head, head_pivot, dz=(-0.005, 0.12))

    bm_head = bmesh.new()
    # Placa cajón móvil superior (Z_world = 1.52..1.76 m; a +0.12 m llega a 1.88 m < 1.92 m vigas puente)
    geo.add_beveled_box(
        bm_head, (0.0, 0.0, 1.64), (1.76, 1.98, 0.24), bevel_width=0.012,
        bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_slate"],
    )
    # 4 tuercas de bronce de los husillos y guías deslizantes laterales en bronce
    for jx in (-0.85, 0.85):
        for jy in (-1.09, 1.09):
            geo.add_cylinder_between(
                bm_head, (jx, jy, 1.52), (jx, jy, 1.68),
                r0=0.075, segs=lod.small_cyl_segs, bevel_caps=0.005, mat_idx=mi["brass"],
            )
            geo.add_beveled_box(
                bm_head, (jx, jy * 0.94, 1.64), (0.26, 0.04, 0.22), bevel_width=0.004,
                bevel_segments=1, mat_idx=mi["brass"],
            )
    # 5 bancos superiores de rodillos de respaldo (4 filas en X de los superiores, Z_bot = 1.394 > 1.392)
    for rx in upper_xs:
        for by in backup_ys:
            geo.add_beveled_box(
                bm_head, (rx, by, 1.50), (0.20, 0.26, 0.08), bevel_width=0.005,
                bevel_segments=1, mat_idx=mi["cast_iron"],
            )
            geo.add_cylinder_between(
                bm_head, (rx, by - 0.11, 1.464), (rx, by + 0.11, 1.464),
                r0=0.070, segs=lod.cyl_segs, bevel_caps=0.004, mat_idx=mi["chrome_rod"],
            )
    # 2 cilindros hidráulicos de equilibrado del cabezal (Z_max = 1.77 m; a +0.12 m = 1.89 m < 1.92 m)
    for bx in (-0.52, 0.52):
        geo.add_hydraulic_cylinder(
            bm_head, (bx, -0.96, 1.54), (bx, -0.96, 1.77),
            bore_radius=0.055, rod_radius=0.032, barrel_ratio=0.58,
            add_ports=True, add_clevis=False, segs=lod.small_cyl_segs,
            mat_barrel_idx=mi["leveler_blue"], mat_rod_idx=mi["chrome_rod"],
            mat_collar_idx=mi["structural_steel"], mat_brass_idx=mi["brass"],
        )
    # Mitad superior móvil de la cadena portacables en (-1.08, -1.24)
    geo.add_drag_chain(
        bm_head, [(-1.08, -1.24, 1.15), (-1.08, -1.24, 1.62)],
        width=0.10, height=0.048, link_pitch=lod.drag_pitch,
        up_hint=(0.0, -1.0, 0.0), mat_body_idx=mi["cast_iron"], mat_pin_idx=mi["galvanized"],
    )

    _offset_bm(bm_head, (-head_pivot[0], -head_pivot[1], -head_pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_04_UpperHead_Crosshead", bm_head, mat_list, coll, parent=ctrl_head,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # Crear los 5 rodillos inferiores (03 hijo de CTRL_WorkRolls_Rot; resto hijos de root con COPY_ROTATION)
    for idx, rx in enumerate(lower_xs, start=1):
        bm_r = _build_single_work_roll_bm(lod, mi, include_spline=True)
        if idx == 3:
            obj_r = geo.finish_bmesh_to_object(
                f"MCH_04_LowerWorkRoll_{idx:02d}", bm_r, mat_list, coll, parent=ctrl_rolls,
                location=(0.0, 0.0, 0.0), uv_mode="CYL", uv_scale=0.5, sharp_angle_deg=38.0,
            )
        else:
            obj_r = geo.finish_bmesh_to_object(
                f"MCH_04_LowerWorkRoll_{idx:02d}", bm_r, mat_list, coll, parent=root,
                location=(rx, 0.0, lower_z), uv_mode="CYL", uv_scale=0.5, sharp_angle_deg=38.0,
            )
            c_rot = obj_r.constraints.new(type="COPY_ROTATION")
            c_rot.target = ctrl_rolls
            c_rot.owner_space = "LOCAL"
            c_rot.target_space = "LOCAL"
            c_rot.use_x = False
            c_rot.use_y = True
            c_rot.use_z = False

    # Crear los 4 rodillos superiores (hijos de CTRL_UpperHead_Z, contrarrotación invert_y=True)
    for idx, rx in enumerate(upper_xs, start=1):
        bm_r = _build_single_work_roll_bm(lod, mi, include_spline=True)
        obj_r = geo.finish_bmesh_to_object(
            f"MCH_04_UpperWorkRoll_{idx:02d}", bm_r, mat_list, coll, parent=ctrl_head,
            location=(rx - head_pivot[0], 0.0 - head_pivot[1], upper_z - head_pivot[2]),
            uv_mode="CYL", uv_scale=0.5, sharp_angle_deg=38.0,
        )
        c_rot = obj_r.constraints.new(type="COPY_ROTATION")
        c_rot.target = ctrl_rolls
        c_rot.owner_space = "LOCAL"
        c_rot.target_space = "LOCAL"
        c_rot.use_x = False
        c_rot.use_y = True
        c_rot.invert_y = True
        c_rot.use_z = False

    # ==========================================================================
    # 7. CTRL_EntryGuide_Adjust (PINZADOR SUPERIOR Y GUÍAS LATERALES MÓVILES +X)
    # ==========================================================================
    entry_pivot = (1.80, 0.0, 1.21)
    ctrl_entry = geo.create_ctrl_empty(
        "CTRL_EntryGuide_Adjust", location=entry_pivot, coll=coll, parent=root,
        display_type="ARROWS", size=0.40,
    )
    _add_limit_loc(ctrl_entry, entry_pivot, dz=(0.0, 0.10))

    bm_entry = bmesh.new()

    # Rodillo pinzador superior móvil (X = +1.04, Ø 0.190 m, Z_bot = 1.229 m > 1.225 m chapa) + puente
    geo.add_cylinder_between(
        bm_entry, (1.04, -0.985, 1.324), (1.04, 0.985, 1.324),
        r0=0.095, segs=lod.roll_segs, bevel_caps=0.006, mat_idx=mi["chrome_rod"],
    )
    for sy in (-0.985, 0.985):
        geo.add_beveled_box(
            bm_entry, (1.04, sy, 1.354), (0.16, 0.036, 0.20), bevel_width=0.004,
            bevel_segments=1, mat_idx=mi["cast_iron"],
        )
    geo.add_beveled_box(
        bm_entry, (1.04, 0.0, 1.47), (0.14, 2.00, 0.08), bevel_width=0.006,
        bevel_segments=1, mat_idx=mi["leveler_blue"],
    )

    # Guías laterales autocentrantes despejando banda 1.83 m (|Y|_inner >= 0.920 m > 0.915 m)
    for sy_sgn in (-1.0, 1.0):
        gy = sy_sgn * 0.960
        geo.add_beveled_box(
            bm_entry, (1.84, gy, 1.258), (0.72, 0.04, 0.14), bevel_width=0.004,
            bevel_segments=1, mat_idx=mi["structural_steel"],
        )
        geo.add_beveled_box(
            bm_entry, (1.95, sy_sgn * 1.02, 1.20), (0.12, 0.10, 0.08), bevel_width=0.004,
            bevel_segments=1, mat_idx=mi["cast_iron"],
        )
        for gx in (1.58, 2.10):
            geo.add_cylinder_between(
                bm_entry, (gx, gy, 1.188), (gx, gy, 1.308),
                r0=0.040, segs=lod.small_cyl_segs, bevel_caps=0.003, mat_idx=mi["chrome_rod"],
            )
        # Husillo transversal Acme y volante manual en lado exterior
        geo.add_cylinder_between(
            bm_entry, (1.84, gy, 1.258), (1.84, sy_sgn * 1.18, 1.258),
            r0=0.018, segs=lod.small_cyl_segs, mat_idx=mi["chrome_rod"],
        )
        geo.add_cylinder_between(
            bm_entry, (1.84, sy_sgn * 1.16, 1.258), (1.84, sy_sgn * 1.20, 1.258),
            r0=0.095, segs=lod.cyl_segs, bevel_caps=0.006, mat_idx=mi["brass"],
        )

    _offset_bm(bm_entry, (-entry_pivot[0], -entry_pivot[1], -entry_pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_04_EntryPinch_SideGuides", bm_entry, mat_list, coll, parent=ctrl_entry,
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
        build_mch04("CINEMA")
        blend_out = Path(config_paths.get_machinery_blend_path(ASSET_ID, FAMILY))
        blend_out.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_out))
        print(f"[{ASSET_ID}] Saved Perfil B .blend -> {blend_out}")

    if prof in ("WEBGL", "BOTH"):
        build_mch04("WEBGL")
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
