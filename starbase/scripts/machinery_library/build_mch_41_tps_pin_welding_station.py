#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_mch_41_tps_pin_welding_station.py
=======================================
Generador paramétrico 100 % original (Python/BMesh) en Blender 5.1.2 para
`MCH_41_tps_pin_welding_station` — Estación Robotizada CNC de Soldadura de
Pines TPS por Descarga Capacitiva (3 pines en triángulo equilátero por loseta
hexagonal, doble cabezal paralelo sobre barril Ø 9.00 m en `MCH_11`).

Sistema de coordenadas y contrato mecánico:
  - Origen `(0, 0, 0)` en el centro de la base de la torre CNC sobre `Z = 0.000 m`.
  - Base pesada anclada `X ∈ [-0.82, +1.78]` (2.60 m), `Y ∈ [-1.20, +1.20]` (2.40 m),
    despejando `180 mm` respecto al borde exterior de `MCH_11` (`R = 5.10 m`) cuando
    la estación se coloca a `X = +6.10 m` del eje del barril (`R = 4.50 m`).
  - Los 2 cabezales *Auto-Feed CD Stud Welding Gun* apuntan hacia `-X` local.
  - Empties de punta exactos en reposo:
      * `TIP_Gun_Lower` = `(-1.520, 0.000, 2.500)` m
      * `TIP_Gun_Upper` = `(-1.520, 0.000, 4.550)` m
  - Rig jerárquico `CTRL_Empty` (directo para escena `S43-00B`):
      * `CTRL_Carriage_Lower_Z` (`Z ∈ [1.40, 3.80]`, reposo `2.50`)
        └─ `CTRL_HeadLower_Y` (`Y ∈ [-0.45, +0.45]`, reposo `0.00`)
           └─ `CTRL_GunLower_Plunge` (`X ∈ [-0.35, +0.18]`, reposo `0.00`)
              └─ `TIP_Gun_Lower` (local `(-1.520, 0.0, 0.0)`)
      * `CTRL_Carriage_Upper_Z` (`Z ∈ [3.80, 5.90]`, reposo `4.55`)
        └─ `CTRL_HeadUpper_Y` (`Y ∈ [-0.45, +0.45]`, reposo `0.00`)
           └─ `CTRL_GunUpper_Plunge` (`X ∈ [-0.35, +0.18]`, reposo `0.00`)
              └─ `TIP_Gun_Upper` (local `(-1.520, 0.0, 0.0)`)
  - Pin TPS 304L Hero de referencia `MCH_41_Pin_Reference` (brida Ø 11 mm × 3 mm,
    vástago Ø 6.5 mm × 32 mm, cabeza torneada con ranura de retención de muelle),
    oculto en viewport/render en `.blend` y excluido del `.glb`.

Uso CLI:
  blender --background --factory-startup --python build_mch_41_tps_pin_welding_station.py -- --profile BOTH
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
from mathutils import Euler, Matrix, Vector

_HERE = Path(__file__).resolve().parent
_SCRIPTS_DIR = _HERE.parent
for _p in (str(_HERE), str(_SCRIPTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import config_paths  # noqa: E402
import machinery_geo_utils as geo  # noqa: E402
import machinery_pbr_kit as pbr  # noqa: E402

ASSET_ID = "MCH_41_tps_pin_welding_station"
FAMILY = "W4"
UV_SCALE = 0.5

# Constantes geométricas maestras (m)
TIP_REST_X = -1.520
LOWER_REST_Z = 2.500
UPPER_REST_Z = 4.550
TOWER_HEIGHT_Z = 7.200
COL_Y = 0.680
BASE_TOP_Z = 0.280


@dataclass(frozen=True)
class LODParams:
    profile: str
    bevel_seg: int
    cyl_big: int
    cyl_med: int
    cyl_small: int
    hose_len_segs: int
    hose_rad_segs: int
    drag_pitch: float
    bowl_pin_count: int
    bowl_pin_segs: int
    detail_bolts: bool


def _get_lod(profile: str) -> LODParams:
    if profile.upper() == "WEBGL":
        return LODParams(
            profile="WEBGL",
            bevel_seg=1,
            cyl_big=10,
            cyl_med=8,
            cyl_small=6,
            hose_len_segs=5,
            hose_rad_segs=5,
            drag_pitch=0.38,
            bowl_pin_count=4,
            bowl_pin_segs=5,
            detail_bolts=False,
        )
    return LODParams(
        profile="CINEMA",
        bevel_seg=1,
        cyl_big=20,
        cyl_med=12,
        cyl_small=8,
        hose_len_segs=14,
        hose_rad_segs=8,
        drag_pitch=0.17,
        bowl_pin_count=18,
        bowl_pin_segs=6,
        detail_bolts=True,
    )


def _build_materials(profile: str) -> Tuple[List[bpy.types.Material], Dict[str, int]]:
    p = profile.upper()
    lib = pbr.build_machinery_materials(profile=p)

    # Manguera neumática azul translúcida/industrial de soplado automático de pines
    pneumatic_blue = pbr.make_industrial_glass_mat(
        name="MCH_Mat_Pneumatic_Blue_Tube",
        tint_hex="#1886E8",
        roughness=0.14,
        profile=p,
    )
    if p == "CINEMA" and pneumatic_blue.node_tree is not None:
        bsdf = pbr.get_principled_bsdf(pneumatic_blue)
        if "Transmission Weight" in bsdf.inputs:
            bsdf.inputs["Transmission Weight"].default_value = 0.42
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = 0.55

    # Escudo cerámico / boquilla aislante de alúmina blanca técnica
    ceramic_insulator = pbr.make_industrial_paint_mat(
        "MCH_Mat_Ceramic_Alumina",
        hex_color="#E9E6DC",
        metallic=0.0,
        rough_min=0.24,
        rough_max=0.36,
        coat_weight=0.20,
        profile=p,
    )

    ordered = [
        ("spacex_slate", lib["spacex_slate"]),           # 0
        ("structural_steel", lib["structural_steel"]),   # 1
        ("cast_iron", lib["cast_iron"]),                 # 2
        ("galvanized", lib["galvanized"]),               # 3
        ("chrome_rod", lib["chrome_rod"]),               # 4
        ("steel_304l", lib["steel_304l"]),               # 5
        ("copper", lib["copper"]),                       # 6
        ("brass", lib["brass"]),                         # 7
        ("miller_blue", lib["miller_blue"]),             # 8
        ("jlg_orange", lib["jlg_orange"]),               # 9
        ("caution_yellow", lib["caution_yellow"]),       # 10
        ("safety_red", lib["safety_red"]),               # 11
        ("hazard_stripes", lib["hazard_stripes"]),       # 12
        ("safety_sign", lib["safety_sign"]),             # 13
        ("wll_plate", lib["wll_plate"]),                 # 14
        ("rubber_hose", lib["rubber_hose"]),             # 15
        ("rubber_tire", lib["rubber_tire"]),             # 16
        ("steel_mesh_woven", lib["steel_mesh_woven"]),   # 17
        ("hmi_screen", lib["hmi_screen"]),               # 18
        ("led_green", lib["led_green"]),                 # 19
        ("led_amber", lib["led_amber"]),                 # 20
        ("led_red", lib["led_red"]),                     # 21
        ("cab_glass", lib["cab_glass"]),                 # 22
        ("pneumatic_blue", pneumatic_blue),              # 23
        ("ceramic_alumina", ceramic_insulator),          # 24
        ("spacex_white", lib["spacex_white"]),           # 25
    ]
    mat_list = [mat for _, mat in ordered]
    idx_map = {k: i for i, (k, _) in enumerate(ordered)}
    return mat_list, idx_map


def _add_location_limit(
    obj: bpy.types.Object,
    xlim: Tuple[float, float],
    ylim: Tuple[float, float],
    zlim: Tuple[float, float],
) -> None:
    con = obj.constraints.new(type="LIMIT_LOCATION")
    con.owner_space = "LOCAL"
    con.use_transform_limit = True
    con.use_min_x = con.use_max_x = True
    con.use_min_y = con.use_max_y = True
    con.use_min_z = con.use_max_z = True
    con.min_x, con.max_x = float(xlim[0]), float(xlim[1])
    con.min_y, con.max_y = float(ylim[0]), float(ylim[1])
    con.min_z, con.max_z = float(zlim[0]), float(zlim[1])


def _add_tps_pin_bmesh(
    bm: bmesh.types.BMesh,
    base_pt: Tuple[float, float, float],
    axis_dir: Tuple[float, float, float],
    mat_steel: int,
    segs: int = 16,
    detailed: bool = True,
) -> None:
    """Añade un Pin TPS 304L real:
    - Punta de ignición CD (`Ø 1.8 mm`, `h = 0.8 mm`) en la cara base de soldadura
    - Brida base soldada (`Ø 11.0 mm`, `h = 3.0 mm`)
    - Vástago 304L (`Ø 6.5 mm`, `L = 32.0 mm` total incluyendo cabeza de retención)
    - Cabeza torneada con ranura de retención de muelle para loseta cerámica.
    `base_pt` es la cara de contacto de la brida; `axis_dir` apunta hacia la cabeza del pin.
    """
    p0 = Vector(base_pt)
    w = Vector(axis_dir).normalized()

    # Brida base soldada (Ø 11.0 mm -> r = 0.0055 m, h = 3.0 mm)
    geo.add_cylinder_between(
        bm,
        tuple(p0),
        tuple(p0 + w * 0.0030),
        r0=0.0055,
        r1=0.0055,
        segs=segs,
        bevel_caps=0.0004 if detailed else 0.0,
        mat_idx=mat_steel,
    )
    # Punta diminuta de ignición por descarga capacitiva sobresaliendo 0.6 mm en cara -w (sólo si detailed)
    if detailed:
        geo.add_cylinder_between(
            bm,
            tuple(p0 - w * 0.0006),
            tuple(p0 + w * 0.0002),
            r0=0.0009,
            r1=0.0012,
            segs=max(8, segs // 2),
            mat_idx=mat_steel,
        )
    # Vástago principal Ø 6.5 mm (r = 0.00325 m) desde 3.0 mm hasta 26.5 mm
    geo.add_cylinder_between(
        bm,
        tuple(p0 + w * 0.0030),
        tuple(p0 + w * 0.0265),
        r0=0.00325,
        r1=0.00325,
        segs=segs,
        mat_idx=mat_steel,
    )
    if detailed:
        # Ranura de retención de muelle (cuello reducido Ø 4.8 mm -> r = 0.0024 m, 26.5..29.5 mm)
        geo.add_cylinder_between(
            bm,
            tuple(p0 + w * 0.0265),
            tuple(p0 + w * 0.0295),
            r0=0.00240,
            r1=0.00240,
            segs=segs,
            mat_idx=mat_steel,
        )
        # Cabeza torneada de retención (Ø 6.8 mm con bisel superior, 29.5..35.0 mm)
        geo.add_cylinder_between(
            bm,
            tuple(p0 + w * 0.0295),
            tuple(p0 + w * 0.0332),
            r0=0.00340,
            r1=0.00340,
            segs=segs,
            mat_idx=mat_steel,
        )
        geo.add_cylinder_between(
            bm,
            tuple(p0 + w * 0.0332),
            tuple(p0 + w * 0.0350),
            r0=0.00340,
            r1=0.00210,
            segs=segs,
            mat_idx=mat_steel,
        )
    else:
        # Versión simplificada para pines dentro de tolva vibratoria
        geo.add_cylinder_between(
            bm,
            tuple(p0 + w * 0.0265),
            tuple(p0 + w * 0.0350),
            r0=0.0028,
            r1=0.0022,
            segs=segs,
            mat_idx=mat_steel,
        )


def _add_fast_hex_bolt(
    bm: bmesh.types.BMesh,
    pos: Tuple[float, float, float],
    normal: Tuple[float, float, float],
    radius: float,
    height: float,
    mat_idx: int,
) -> None:
    """Perno hexagonal limpio de bajo coste (6 caras, ~20 tris vs ~240 tris de add_hex_bolt)."""
    p0 = Vector(pos)
    n = Vector(normal).normalized()
    geo.add_cylinder_between(
        bm, tuple(p0), tuple(p0 + n * height),
        r0=radius, r1=radius, segs=6, bevel_caps=0.0, mat_idx=mat_idx,
    )


def _add_light_drag_chain(
    bm: bmesh.types.BMesh,
    path_points: Sequence[Tuple[float, float, float]],
    width: float,
    height: float,
    link_pitch: float,
    up_hint: Tuple[float, float, float],
    mat_body_idx: int,
    mat_pin_idx: int,
) -> None:
    """Cadena portacables industrial limpia y optimizada para presupuesto Hero/WebGL."""
    if len(path_points) < 2:
        return
    pts = [Vector(p) for p in path_points]
    up_v = Vector(up_hint).normalized()

    samples: List[Tuple[Vector, Vector]] = []
    for i in range(len(pts) - 1):
        seg = pts[i + 1] - pts[i]
        seg_len = seg.length
        if seg_len < 1e-4:
            continue
        dir_v = seg.normalized()
        steps = max(1, int(round(seg_len / max(0.05, link_pitch))))
        for s in range(steps):
            t = (s + 0.5) / steps
            samples.append((pts[i].lerp(pts[i + 1], t), dir_v))

    wall_t = max(0.010, width * 0.14)
    link_l = link_pitch * 0.84

    for idx, (pos, dir_v) in enumerate(samples):
        side = dir_v.cross(up_v)
        if side.length < 1e-5:
            side = Vector((1.0, 0.0, 0.0))
        else:
            side.normalize()
        up_o = side.cross(dir_v).normalized()
        rot_e = Matrix((side, dir_v, up_o)).transposed().to_euler("XYZ")
        rot_t = (rot_e.x, rot_e.y, rot_e.z)

        # Dos placas laterales + travesaño frontal
        for sgn in (-1.0, 1.0):
            pc = pos + side * (sgn * 0.5 * (width - wall_t))
            geo.add_beveled_box(
                bm, tuple(pc), (wall_t, link_l, height),
                rot_euler=rot_t, bevel_width=0.0, mat_idx=mat_body_idx,
            )
        bar_c = pos + up_o * (0.40 * height)
        geo.add_beveled_box(
            bm, tuple(bar_c), (width - 1.2 * wall_t, link_l * 0.45, height * 0.18),
            rot_euler=rot_t, bevel_width=0.0, mat_idx=mat_body_idx,
        )
        # Pasador en eslabones alternos para mantener peso poligonal óptimo
        if idx % 2 == 0:
            p_a = pos - side * (0.52 * width)
            p_b = pos + side * (0.52 * width)
            geo.add_cylinder_between(
                bm, tuple(p_a), tuple(p_b), r0=height * 0.14, segs=6, mat_idx=mat_pin_idx,
            )


# ==============================================================================
# 1. BASE PESADA ANCLADA AL SUELO (~2.60 m x 2.40 m, Z = 0.000 .. 0.280 m)
# ==============================================================================


def _build_base_skid(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    parent: bpy.types.Object,
    lod: LODParams,
) -> bpy.types.Object:
    bm = bmesh.new()

    # 8 placas de anclaje al suelo en Z = 0.000 .. 0.036 m con pernos M24
    anchor_xy = [
        (-0.72, -1.06), (-0.72, 1.06),
        (0.00, -1.06),  (0.00, 1.06),
        (0.86, -1.06),  (0.86, 1.06),
        (1.66, -1.06),  (1.66, 1.06),
    ]
    for ax, ay in anchor_xy:
        geo.add_beveled_box(
            bm, (ax, ay, 0.018), (0.26, 0.26, 0.036),
            bevel_width=0.003, bevel_segments=1, mat_idx=m["cast_iron"],
        )
        # Tacos de apoyo bajo largueros
        geo.add_cylinder_between(
            bm, (ax, ay, 0.036), (ax, ay, 0.075),
            r0=0.055, segs=lod.cyl_small, mat_idx=m["structural_steel"],
        )
        bolt_offs = ((-0.085, -0.085), (0.085, 0.085)) if abs(ax) < 0.9 else (
            (-0.085, -0.085), (-0.085, 0.085), (0.085, -0.085), (0.085, 0.085)
        )
        for bx, by in (bolt_offs if lod.detail_bolts else ((-0.085, -0.085), (0.085, 0.085))):
            _add_fast_hex_bolt(
                bm, (ax + bx, ay + by, 0.036), normal=(0, 0, 1),
                radius=0.015, height=0.014, mat_idx=m["galvanized"],
            )

    # Largueros principales en I a lo largo de X (X = -0.80 .. +1.76 m)
    for ly in (-1.06, -0.68, 0.00, 0.68, 1.06):
        geo.add_structural_beam(
            bm, (-0.78, ly, 0.155), (1.74, ly, 0.155),
            profile="I", height=0.17, width=0.14, web_t=0.012, flange_t=0.015,
            bevel_width=0.0, mat_idx=m["spacex_slate"],
        )

    # Travesaños en I a lo largo de Y (Y = -1.16 .. +1.16 m)
    for tx in (-0.74, -0.18, 0.18, 0.72, 1.24, 1.70):
        geo.add_structural_beam(
            bm, (tx, -1.14, 0.155), (tx, 1.14, 0.155),
            profile="I", height=0.17, width=0.12, web_t=0.011, flange_t=0.014,
            bevel_width=0.0, mat_idx=m["structural_steel"],
        )

    # Chapa superior estructural de plataforma base (Z = 0.240 .. 0.280 m)
    geo.add_beveled_box(
        bm, (0.48, 0.0, 0.260), (2.54, 2.32, 0.040),
        bevel_width=0.004, bevel_segments=1, mat_idx=m["spacex_slate"],
    )

    # Canal pasacables empotrado en acero inoxidable (Z = 0.280 .. 0.295 m)
    geo.add_beveled_box(
        bm, (0.62, 0.0, 0.288), (1.26, 0.22, 0.016),
        bevel_width=0.002, bevel_segments=1, mat_idx=m["galvanized"],
    )
    geo.add_beveled_box(
        bm, (0.04, 0.0, 0.288), (0.20, 1.70, 0.016),
        bevel_width=0.002, bevel_segments=1, mat_idx=m["galvanized"],
    )

    # Faldones perimetrales con franjas de seguridad amarillo/negro (X = -0.82..+1.78, Y = ±1.20)
    # Frontal (-X) y Trasero (+X)
    geo.add_beveled_box(
        bm, (-0.80, 0.0, 0.165), (0.040, 2.40, 0.20),
        bevel_width=0.004, bevel_segments=1, mat_idx=m["hazard_stripes"],
    )
    geo.add_beveled_box(
        bm, (1.76, 0.0, 0.165), (0.040, 2.40, 0.20),
        bevel_width=0.004, bevel_segments=1, mat_idx=m["hazard_stripes"],
    )
    # Laterales (-Y y +Y)
    for sy in (-1.0, 1.0):
        geo.add_beveled_box(
            bm, (0.48, sy * 1.18, 0.165), (2.60, 0.040, 0.20),
            bevel_width=0.004, bevel_segments=1, mat_idx=m["hazard_stripes"],
        )

    # 4 cáncamos de izado en esquinas (amarillo seguridad)
    for lx, ly in ((-0.74, -1.14), (-0.74, 1.14), (1.70, -1.14), (1.70, 1.14)):
        geo.add_beveled_box(
            bm, (lx, ly, 0.305), (0.09, 0.032, 0.065),
            bevel_width=0.003, bevel_segments=1, mat_idx=m["caution_yellow"],
        )
        geo.add_cylinder_between(
            bm, (lx, ly - 0.022, 0.315), (lx, ly + 0.022, 0.315),
            r0=0.016, segs=8, mat_idx=m["cast_iron"],
        )

    # Bloque de barra de cobre de masa y pasacables frontal (-X) para retorno a MCH_11
    geo.add_beveled_box(
        bm, (-0.64, -0.35, 0.32), (0.18, 0.26, 0.08),
        bevel_width=0.004, bevel_segments=1, mat_idx=m["cast_iron"],
    )
    geo.add_beveled_box(
        bm, (-0.71, -0.35, 0.335), (0.06, 0.18, 0.024),
        bevel_width=0.002, bevel_segments=1, mat_idx=m["copper"],
    )
    for by in (-0.41, -0.35, -0.29):
        _add_fast_hex_bolt(
            bm, (-0.71, by, 0.347), normal=(0, 0, 1),
            radius=0.011, height=0.010, mat_idx=m["brass"],
        )
    # Colector pasacables trasero en +X (acometida de potencia y aire comprimido)
    geo.add_beveled_box(
        bm, (1.66, 0.0, 0.36), (0.14, 0.44, 0.16),
        bevel_width=0.004, bevel_segments=1, mat_idx=m["structural_steel"],
    )
    for gy in (-0.14, -0.05, 0.05, 0.14):
        geo.add_cylinder_between(
            bm, (1.72, gy, 0.36), (1.78, gy, 0.36),
            r0=0.024, segs=8, bevel_caps=0.002, mat_idx=m["brass"],
        )

    return geo.finish_bmesh_to_object(
        "MCH_41_Base_Skid", bm, mats, coll, parent=parent,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=UV_SCALE,
    )


# ==============================================================================
# 2. TORRE-PÓRTICO VERTICAL CNC DE DOBLE COLUMNA (H = 7.20 m)
#    + GUÍAS LINEALES CROMADAS + HUSILLOS + DRAG CHAINS + PLATAFORMA Y ESCALERA
# ==============================================================================


def _build_cnc_tower(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    parent: bpy.types.Object,
    lod: LODParams,
) -> bpy.types.Object:
    bm = bmesh.new()

    # Dos columnas estructurales robustas en Y = ±0.68 m, X = 0.00 m, Z = 0.28 .. 6.96 m
    for sy in (-1.0, 1.0):
        cy = sy * COL_Y
        # Placa base empernada de columna
        geo.add_beveled_box(
            bm, (0.02, cy, 0.315), (0.58, 0.46, 0.070),
            bevel_width=0.005, bevel_segments=1, mat_idx=m["spacex_slate"],
        )
        # 4 cartelas rígidas en la base de cada columna
        for gx, gy, dimx, dimy in (
            (-0.22, cy, 0.14, 0.026),
            (0.24, cy, 0.18, 0.026),
            (0.0, cy + sy * 0.18, 0.026, 0.12),
            (0.0, cy - sy * 0.18, 0.026, 0.12),
        ):
            geo.add_beveled_box(
                bm, (gx, gy, 0.62), (dimx, dimy, 0.56),
                bevel_width=0.003, bevel_segments=1, mat_idx=m["structural_steel"],
            )
        if lod.detail_bolts:
            for bx in (-0.23, 0.02, 0.25):
                for by in (cy - 0.18, cy + 0.18):
                    _add_fast_hex_bolt(
                        bm, (bx, by, 0.350), normal=(0, 0, 1),
                        radius=0.014, height=0.013, mat_idx=m["galvanized"],
                    )

        # Cuerpo principal de columna en azul industrial SpaceX (Miller Blue)
        geo.add_beveled_box(
            bm, (0.00, cy, 3.64), (0.34, 0.28, 6.64),
            bevel_width=0.008, bevel_segments=lod.bevel_seg, mat_idx=m["miller_blue"],
        )
        # Anillos de rigidez / bandas oscuras a lo largo de la columna
        for rz in (1.20, 2.50, 3.80, 5.10, 6.40):
            geo.add_beveled_box(
                bm, (0.02, cy, rz), (0.36, 0.30, 0.06),
                bevel_width=0.003, bevel_segments=1, mat_idx=m["spacex_slate"],
            )

        # Placa mecanizada frontal para guías lineales (X = -0.185 m, Z = 0.72 .. 6.68 m)
        geo.add_beveled_box(
            bm, (-0.185, cy, 3.70), (0.032, 0.26, 5.96),
            bevel_width=0.003, bevel_segments=1, mat_idx=m["structural_steel"],
        )

        # Doble guía lineal cromada de precisión por columna (Z = 0.80 .. 6.60 m)
        for ry_off in (-0.085, 0.085):
            geo.add_cylinder_between(
                bm, (-0.212, cy + ry_off, 0.80), (-0.212, cy + ry_off, 6.60),
                r0=0.018, segs=lod.cyl_med, bevel_caps=0.003, mat_idx=m["chrome_rod"],
            )
            # Patines tope de fin de carrera superior e inferior
            for tz in (0.76, 6.64):
                geo.add_beveled_box(
                    bm, (-0.212, cy + ry_off, tz), (0.045, 0.045, 0.055),
                    bevel_width=0.003, bevel_segments=1, mat_idx=m["safety_red"],
                )

        # Husillo de bolas vertical central (X = -0.215 m, Y = cy, Z = 0.80 .. 6.60 m)
        geo.add_cylinder_between(
            bm, (-0.215, cy, 0.80), (-0.215, cy, 6.60),
            r0=0.021, segs=lod.cyl_med, mat_idx=m["chrome_rod"],
        )
        # Cojinetes de soporte de husillo en extremos Z = 0.76 y Z = 6.64
        for bz in (0.76, 6.64):
            geo.add_beveled_box(
                bm, (-0.215, cy, bz), (0.075, 0.085, 0.090),
                bevel_width=0.004, bevel_segments=1, mat_idx=m["cast_iron"],
            )
        # Cremallera de precisión / regla óptica en cara interior de columna
        inner_y = cy - sy * 0.145
        geo.add_beveled_box(
            bm, (-0.08, inner_y, 3.70), (0.040, 0.024, 5.75),
            bevel_width=0.002, bevel_segments=1, mat_idx=m["galvanized"],
        )
        geo.add_beveled_box(
            bm, (-0.08, inner_y - sy * 0.014, 3.70), (0.018, 0.008, 5.65),
            bevel_width=0.0, mat_idx=m["brass"],
        )

    # Viga puente superior / corona de la torre CNC (Z = 6.86 .. 7.12 m)
    geo.add_beveled_box(
        bm, (0.02, 0.0, 6.99), (0.44, 1.88, 0.26),
        bevel_width=0.008, bevel_segments=lod.bevel_seg, mat_idx=m["spacex_slate"],
    )
    for sy in (-1.0, 1.0):
        # Tapas azules laterales de la corona
        geo.add_beveled_box(
            bm, (0.02, sy * 0.96, 6.99), (0.40, 0.05, 0.22),
            bevel_width=0.005, bevel_segments=1, mat_idx=m["miller_blue"],
        )
        # Servomotores verticales superiores acoplados a los husillos (Z = 6.72 .. 7.16 m)
        geo.add_cylinder_between(
            bm, (-0.215, sy * COL_Y, 6.70), (-0.215, sy * COL_Y, 7.06),
            r0=0.078, segs=lod.cyl_med, bevel_caps=0.005, mat_idx=m["miller_blue"],
        )
        geo.add_cylinder_between(
            bm, (-0.215, sy * COL_Y, 7.06), (-0.215, sy * COL_Y, 7.16),
            r0=0.056, segs=lod.cyl_small, bevel_caps=0.004, mat_idx=m["cast_iron"],
        )
        # Cáncamos de izado en corona (hasta Z = 7.18 m)
        geo.add_beveled_box(
            bm, (0.05, sy * 0.68, 7.15), (0.04, 0.12, 0.07),
            bevel_width=0.003, bevel_segments=1, mat_idx=m["caution_yellow"],
        )

    # Baliza LED superior de estado en centro de corona (exactamente hasta Z = 7.200 m)
    geo.add_cylinder_between(
        bm, (0.02, 0.0, 7.12), (0.02, 0.0, 7.155),
        r0=0.042, segs=lod.cyl_small, mat_idx=m["cast_iron"],
    )
    geo.add_cylinder_between(
        bm, (0.02, 0.0, 7.155), (0.02, 0.0, 7.200),
        r0=0.036, segs=lod.cyl_med, bevel_caps=0.003, mat_idx=m["led_amber"],
    )

    # Arriostramiento estructural trasero entre columnas (X = +0.24 m, cruces de San Andrés)
    brace_zs = [0.85, 2.05, 3.25, 4.45, 5.65, 6.75]
    for bz in brace_zs:
        geo.add_structural_beam(
            bm, (0.22, -COL_Y + 0.12, bz), (0.22, COL_Y - 0.12, bz),
            profile="RHS", height=0.12, width=0.10, web_t=0.010,
            bevel_width=0.0, mat_idx=m["structural_steel"],
        )
    for i in range(len(brace_zs) - 1):
        z0, z1 = brace_zs[i], brace_zs[i + 1]
        geo.add_structural_beam(
            bm, (0.24, -COL_Y + 0.14, z0), (0.24, COL_Y - 0.14, z1),
            profile="RHS", height=0.065, width=0.055, web_t=0.008,
            bevel_width=0.0, mat_idx=m["spacex_slate"],
        )
        geo.add_structural_beam(
            bm, (0.24, COL_Y - 0.14, z0), (0.24, -COL_Y + 0.14, z1),
            profile="RHS", height=0.065, width=0.055, web_t=0.008,
            bevel_width=0.0, mat_idx=m["spacex_slate"],
        )

    # Cartel de advertencia de soldadura / láser en cara exterior de columnas
    for sy in (-1.0, 1.0):
        geo.add_beveled_box(
            bm, (0.00, sy * 0.825, 1.75), (0.22, 0.010, 0.28),
            bevel_width=0.002, bevel_segments=1, mat_idx=m["safety_sign"],
        )

    # ------------------------------------------------------------------
    # CADENAS PORTACABLES NEGRAS (DRAG CHAINS) EN AMBOS FLANCOS (±Y)
    # ------------------------------------------------------------------
    # Canaleta metálica galvanizada vertical y bucle de cadena hasta carros en reposo
    for sy, target_z in ((-1.0, LOWER_REST_Z), (1.0, UPPER_REST_Z)):
        dy = sy * 0.90
        # Canaleta guía exterior fijada a la columna
        geo.add_beveled_box(
            bm, (-0.06, dy, 0.5 * (0.55 + target_z + 0.35)), (0.04, 0.13, (target_z + 0.35) - 0.55),
            bevel_width=0.002, bevel_segments=1, mat_idx=m["galvanized"],
        )
        # Soportes de canaleta a la columna
        for sz in (0.85, 2.05, 3.25, 4.45):
            if sz <= target_z + 0.20:
                geo.add_beveled_box(
                    bm, (-0.04, sy * 0.82, sz), (0.08, 0.16, 0.04),
                    bevel_width=0.0, mat_idx=m["structural_steel"],
                )
        # Bucle en U de cadena portacables desde base hasta carro
        loop_bot = max(0.58, target_z - 1.55)
        chain_pts = [
            (-0.02, dy, 0.58),
            (-0.02, dy, target_z - 0.18),
            (-0.07, dy, target_z - 0.32),
            (-0.18, dy, target_z - 0.35),
            (-0.26, dy, target_z - 0.24),
            (-0.28, dy, target_z),
        ]
        if target_z > 3.5:
            # Bucle más largo para carro superior
            chain_pts = [
                (-0.02, dy, 0.58),
                (-0.02, dy, loop_bot + 0.40),
                (-0.02, dy, target_z - 0.22),
                (-0.08, dy, target_z - 0.36),
                (-0.18, dy, target_z - 0.38),
                (-0.26, dy, target_z - 0.24),
                (-0.28, dy, target_z),
            ]
        _add_light_drag_chain(
            bm, chain_pts, width=0.095, height=0.045,
            link_pitch=lod.drag_pitch, up_hint=(1.0, 0.0, 0.0),
            mat_body_idx=m["rubber_tire"], mat_pin_idx=m["galvanized"],
        )

    # ------------------------------------------------------------------
    # PLATAFORMA TRASERA DE MANTENIMIENTO (Z = 3.25 m) + BARANDILLA + ESCALERA
    # ------------------------------------------------------------------
    plat_z = 3.25
    # Marco de plataforma trasera (X = +0.28 .. +1.04 m, Y = -0.88 .. +0.88 m)
    geo.add_beveled_box(
        bm, (0.66, 0.0, plat_z - 0.04), (0.76, 1.76, 0.08),
        bevel_width=0.004, bevel_segments=1, mat_idx=m["spacex_slate"],
    )
    # Rejilla pisable antideslizante
    geo.add_beveled_box(
        bm, (0.66, 0.0, plat_z + 0.006), (0.70, 1.70, 0.012),
        bevel_width=0.0, mat_idx=m["steel_mesh_woven"],
    )
    # Ménsulas diagonales de soporte hacia las dos columnas
    for sy in (-1.0, 1.0):
        geo.add_structural_beam(
            bm, (0.20, sy * COL_Y, plat_z - 0.85), (0.98, sy * COL_Y, plat_z - 0.06),
            profile="RHS", height=0.08, width=0.07, web_t=0.008,
            bevel_width=0.0, mat_idx=m["structural_steel"],
        )
    # Barandilla reglamentaria amarilla (deja hueco de entrada en cara -Y para escalera)
    guard_pts = [
        (0.30, 0.86, plat_z + 0.01),
        (1.02, 0.86, plat_z + 0.01),
        (1.02, -0.86, plat_z + 0.01),
        (0.76, -0.86, plat_z + 0.01),
    ]
    geo.add_guardrail(
        bm, guard_pts, height=1.10, post_spacing=0.90,
        rail_radius=0.020, kickplate_height=0.11, closed_loop=False,
        mat_rail_idx=m["caution_yellow"], mat_kick_idx=m["caution_yellow"],
    )
    # Escalera lateral en flanco -Y (X = +0.52 m, Y = -0.88 m, Z = 0.28 .. 3.25 m, despeja tolvas en X >= 0.78)
    geo.add_caged_ladder(
        bm, p_bottom=(0.52, -0.88, BASE_TOP_Z), height=(plat_z - BASE_TOP_Z),
        facing=(0.0, -1.0, 0.0), width=0.40, rung_spacing=0.30,
        cage_start_z=2.10, cage_radius=0.27,
        mat_rail_idx=m["caution_yellow"], mat_cage_idx=m["caution_yellow"],
    )
    # Barras de desembarco superior de escalera
    for sx in (0.32, 0.72):
        geo.add_cylinder_between(
            bm, (sx, -0.88, plat_z), (sx, -0.88, plat_z + 1.05),
            r0=0.018, segs=8, mat_idx=m["caution_yellow"],
        )
        geo.add_cylinder_between(
            bm, (sx, -0.88, plat_z + 1.05), (sx, -0.82, plat_z + 1.05),
            r0=0.018, segs=8, mat_idx=m["caution_yellow"],
        )

    return geo.finish_bmesh_to_object(
        "MCH_41_CNC_Tower", bm, mats, coll, parent=parent,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=UV_SCALE,
    )


# ==============================================================================
# 3 & 4. CARROS ELEVADORES (Z), EJES TRANSVERSALES (Y) Y CABEZALES HERO (-X)
# ==============================================================================


def _build_carriage_and_head(
    side: str,
    rest_z: float,
    z_limits: Tuple[float, float],
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    root: bpy.types.Object,
    lod: LODParams,
) -> Dict[str, bpy.types.Object]:
    """Construye la cadena cinemática completa de un carro (Lower o Upper):
       CTRL_Carriage_{side}_Z -> CTRL_Head{side}_Y -> CTRL_Gun{side}_Plunge -> TIP_Gun_{side}
    """
    is_lower = side == "Lower"
    chain_sy = -1.0 if is_lower else 1.0

    # --- 3A. Controlador Z ---
    ctrl_z = geo.create_ctrl_empty(
        f"CTRL_Carriage_{side}_Z",
        location=(0.0, 0.0, rest_z),
        coll=coll,
        parent=root,
        display_type="ARROWS",
        size=0.35,
    )
    _add_location_limit(ctrl_z, (0.0, 0.0), (0.0, 0.0), z_limits)

    bm_car = bmesh.new()

    # 4 patines lineales de precisión abrazando las 4 guías cromadas (X = -0.212, Y = ±0.595, ±0.765)
    for sy_col in (-1.0, 1.0):
        cy = sy_col * COL_Y
        for ry_off in (-0.085, 0.085):
            for rz_off in (-0.155, 0.155):
                geo.add_beveled_box(
                    bm_car, (-0.232, cy + ry_off, rz_off), (0.068, 0.064, 0.110),
                    bevel_width=0.004, bevel_segments=1, mat_idx=m["cast_iron"],
                )
        # Tuerca de husillo central y placa de carro lateral
        geo.add_cylinder_between(
            bm_car, (-0.215, cy, -0.065), (-0.215, cy, 0.065),
            r0=0.044, segs=lod.cyl_med, bevel_caps=0.004, mat_idx=m["brass"],
        )
        geo.add_beveled_box(
            bm_car, (-0.275, cy, 0.0), (0.055, 0.30, 0.44),
            bevel_width=0.005, bevel_segments=1, mat_idx=m["spacex_slate"],
        )

    # Puente transversal principal del carro en naranja industrial (X = -0.49 .. -0.29 m, Y = ±0.84 m)
    geo.add_beveled_box(
        bm_car, (-0.39, 0.0, 0.0), (0.20, 1.68, 0.38),
        bevel_width=0.008, bevel_segments=lod.bevel_seg, mat_idx=m["jlg_orange"],
    )
    # Nervaduras estructurales superior e inferior del puente
    for sz in (-0.18, 0.18):
        geo.add_beveled_box(
            bm_car, (-0.39, 0.0, sz), (0.24, 1.72, 0.036),
            bevel_width=0.004, bevel_segments=1, mat_idx=m["spacex_slate"],
        )

    # Servomotor transversal eje Y en extremo del puente
    motor_y = -chain_sy * 0.94
    geo.add_cylinder_between(
        bm_car, (-0.42, -chain_sy * 0.84, 0.0), (-0.42, motor_y - chain_sy * 0.12, 0.0),
        r0=0.064, segs=lod.cyl_med, bevel_caps=0.004, mat_idx=m["miller_blue"],
    )
    geo.add_cylinder_between(
        bm_car, (-0.42, motor_y - chain_sy * 0.12, 0.0), (-0.42, motor_y - chain_sy * 0.19, 0.0),
        r0=0.048, segs=lod.cyl_small, bevel_caps=0.003, mat_idx=m["cast_iron"],
    )
    # Soporte de llegada de cadena portacables en el extremo opuesto
    geo.add_beveled_box(
        bm_car, (-0.31, chain_sy * 0.90, 0.0), (0.14, 0.14, 0.12),
        bevel_width=0.004, bevel_segments=1, mat_idx=m["structural_steel"],
    )

    # Guías lineales horizontales del eje Y (X = -0.51 m, Y = -0.64 .. +0.64 m)
    geo.add_beveled_box(
        bm_car, (-0.495, 0.0, 0.0), (0.025, 1.34, 0.28),
        bevel_width=0.002, bevel_segments=1, mat_idx=m["structural_steel"],
    )
    for rz in (-0.105, 0.105):
        geo.add_cylinder_between(
            bm_car, (-0.520, -0.64, rz), (-0.520, 0.64, rz),
            r0=0.015, segs=lod.cyl_small, mat_idx=m["chrome_rod"],
        )
    # Husillo horizontal del eje Y
    geo.add_cylinder_between(
        bm_car, (-0.520, -0.66, 0.0), (-0.520, 0.66, 0.0),
        r0=0.016, segs=lod.cyl_small, mat_idx=m["chrome_rod"],
    )
    # Bloques tope de eje Y
    for ey in (-0.66, 0.66):
        geo.add_beveled_box(
            bm_car, (-0.520, ey, 0.0), (0.060, 0.050, 0.26),
            bevel_width=0.003, bevel_segments=1, mat_idx=m["cast_iron"],
        )

    mesh_car = geo.finish_bmesh_to_object(
        f"MCH_41_Carriage_{side}_Z", bm_car, mats, coll, parent=ctrl_z,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=UV_SCALE,
    )

    # --- 3B. Controlador Y transversal (±0.45 m) ---
    ctrl_y = geo.create_ctrl_empty(
        f"CTRL_Head{side}_Y",
        location=(0.0, 0.0, 0.0),
        coll=coll,
        parent=ctrl_z,
        display_type="ARROWS",
        size=0.26,
    )
    _add_location_limit(ctrl_y, (0.0, 0.0), (-0.45, 0.45), (0.0, 0.0))

    bm_y = bmesh.new()

    # Placa carro transversal Y con 4 patines sobre guías Y
    geo.add_beveled_box(
        bm_y, (-0.565, 0.0, 0.0), (0.065, 0.34, 0.31),
        bevel_width=0.005, bevel_segments=1, mat_idx=m["spacex_slate"],
    )
    for py in (-0.11, 0.11):
        for pz in (-0.105, 0.105):
            geo.add_beveled_box(
                bm_y, (-0.532, py, pz), (0.044, 0.075, 0.048),
                bevel_width=0.003, bevel_segments=1, mat_idx=m["cast_iron"],
            )

    # Bastidor-guía telescópico radial externo (X = -1.04 .. -0.59 m)
    # Laterales en naranja industrial + tapas mecanizadas CNC
    for sy_s in (-0.125, 0.125):
        geo.add_beveled_box(
            bm_y, (-0.82, sy_s, 0.0), (0.46, 0.032, 0.22),
            bevel_width=0.005, bevel_segments=1, mat_idx=m["jlg_orange"],
        )
    geo.add_beveled_box(
        bm_y, (-0.82, 0.0, 0.118), (0.46, 0.28, 0.026),
        bevel_width=0.004, bevel_segments=1, mat_idx=m["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_y, (-0.82, 0.0, -0.118), (0.46, 0.28, 0.026),
        bevel_width=0.004, bevel_segments=1, mat_idx=m["spacex_slate"],
    )
    # Brida frontal de guiado radial con casquillos de bronce (X = -1.055 m)
    geo.add_beveled_box(
        bm_y, (-1.055, 0.0, 0.0), (0.038, 0.27, 0.24),
        bevel_width=0.004, bevel_segments=1, mat_idx=m["galvanized"],
    )
    for ry in (-0.082, 0.082):
        for rz in (-0.062, 0.062):
            geo.add_cylinder_between(
                bm_y, (-1.080, ry, rz), (-1.030, ry, rz),
                r0=0.022, segs=lod.cyl_small, bevel_caps=0.002, mat_idx=m["brass"],
            )

    # Bloque distribuidor neumático y manómetro lateral en +Y del bastidor radial
    geo.add_beveled_box(
        bm_y, (-0.76, 0.160, 0.04), (0.14, 0.048, 0.085),
        bevel_width=0.003, bevel_segments=1, mat_idx=m["galvanized"],
    )
    geo.add_cylinder_between(
        bm_y, (-0.72, 0.184, 0.04), (-0.72, 0.212, 0.04),
        r0=0.028, segs=lod.cyl_med, bevel_caps=0.003, mat_idx=m["cast_iron"],
    )
    geo.add_cylinder_between(
        bm_y, (-0.72, 0.210, 0.04), (-0.72, 0.216, 0.04),
        r0=0.022, segs=lod.cyl_med, mat_idx=m["spacex_white"],
    )
    # Etiqueta industrial en lateral -Y
    geo.add_beveled_box(
        bm_y, (-0.82, -0.144, 0.0), (0.18, 0.006, 0.11),
        bevel_width=0.001, bevel_segments=1, mat_idx=m["wll_plate"],
    )
    # Actuador servo-neumático principal de avance radial alojado en el bastidor
    geo.add_cylinder_between(
        bm_y, (-0.59, 0.0, 0.0), (-0.98, 0.0, 0.0),
        r0=0.052, segs=lod.cyl_med, bevel_caps=0.004, mat_idx=m["miller_blue"],
    )

    mesh_y = geo.finish_bmesh_to_object(
        f"MCH_41_HeadSlide_{side}_Y", bm_y, mats, coll, parent=ctrl_y,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=UV_SCALE,
    )

    # --- 3C. Controlador telescópico radial -X (Plunge & Retract) + Cabezal Hero ---
    ctrl_plunge = geo.create_ctrl_empty(
        f"CTRL_Gun{side}_Plunge",
        location=(0.0, 0.0, 0.0),
        coll=coll,
        parent=ctrl_y,
        display_type="ARROWS",
        size=0.20,
    )
    _add_location_limit(ctrl_plunge, (-0.35, 0.18), (0.0, 0.0), (0.0, 0.0))

    bm_gun = bmesh.new()

    # 4 barras guía cromadas telescópicas (X = -1.10 .. -0.62 m -> nunca se desenganchan incluso en -0.35 m)
    for ry in (-0.082, 0.082):
        for rz in (-0.062, 0.062):
            geo.add_cylinder_between(
                bm_gun, (-1.10, ry, rz), (-0.62, ry, rz),
                r0=0.013, segs=lod.cyl_small, mat_idx=m["chrome_rod"],
            )
    # Vástago cromado del actuador lineal central
    geo.add_cylinder_between(
        bm_gun, (-1.12, 0.0, 0.0), (-0.72, 0.0, 0.0),
        r0=0.020, segs=lod.cyl_med, mat_idx=m["chrome_rod"],
    )

    # Brida de acople trasero de la pistola CNC (X = -1.12 .. -1.07 m)
    geo.add_beveled_box(
        bm_gun, (-1.095, 0.0, 0.0), (0.048, 0.22, 0.19),
        bevel_width=0.005, bevel_segments=1, mat_idx=m["galvanized"],
    )

    # --- CHASIS COMPACTO MECANIZADO CNC DE LA PISTOLA STUD-WELDING (X = -1.35 .. -1.12 m) ---
    geo.add_beveled_box(
        bm_gun, (-1.235, 0.0, 0.0), (0.23, 0.138, 0.148),
        bevel_width=0.008, bevel_segments=lod.bevel_seg, mat_idx=m["spacex_slate"],
    )
    # Placas laterales mecanizadas con tornillería visible
    for sy_p in (-0.072, 0.072):
        geo.add_beveled_box(
            bm_gun, (-1.235, sy_p, 0.0), (0.18, 0.012, 0.112),
            bevel_width=0.003, bevel_segments=1, mat_idx=m["galvanized"],
        )
        if lod.detail_bolts:
            for bx in (-1.30, -1.17):
                for bz in (-0.038, 0.038):
                    _add_fast_hex_bolt(
                        bm_gun, (bx, sy_p + (0.006 if sy_p > 0 else -0.006), bz),
                        normal=(0, 1 if sy_p > 0 else -1, 0),
                        radius=0.0055, height=0.005, mat_idx=m["chrome_rod"],
                    )
    # Marco paragolpe naranja protector superior e inferior
    for sz_b in (-0.078, 0.078):
        geo.add_beveled_box(
            bm_gun, (-1.225, 0.0, sz_b), (0.21, 0.148, 0.018),
            bevel_width=0.004, bevel_segments=1, mat_idx=m["jlg_orange"],
        )

    # Actuador neumático lineal cromado de golpe/retracción de precisión (X = -1.40 .. -1.34 m)
    geo.add_cylinder_between(
        bm_gun, (-1.345, 0.0, 0.0), (-1.395, 0.0, 0.0),
        r0=0.044, segs=lod.cyl_big, bevel_caps=0.003, mat_idx=m["structural_steel"],
    )
    # Anillo micrométrico moleteado de ajuste de arco / inmersión (latón)
    geo.add_cylinder_between(
        bm_gun, (-1.395, 0.0, 0.0), (-1.418, 0.0, 0.0),
        r0=0.036, segs=lod.cyl_big, bevel_caps=0.002, mat_idx=m["brass"],
    )
    # Vástago interno cromado portamandril
    geo.add_cylinder_between(
        bm_gun, (-1.415, 0.0, 0.0), (-1.445, 0.0, 0.0),
        r0=0.022, segs=lod.cyl_med, mat_idx=m["chrome_rod"],
    )

    # --- MANDRIL PORTAPIN DE COBRE HERO (COPPER COLLET / CHUCK, X = -1.498 .. -1.438 m) ---
    # Cuerpo escalonado de cobre de alta conductividad
    geo.add_cylinder_between(
        bm_gun, (-1.438, 0.0, 0.0), (-1.472, 0.0, 0.0),
        r0=0.021, r1=0.017, segs=lod.cyl_big, bevel_caps=0.002, mat_idx=m["copper"],
    )
    # Mordazas partidas de cobre sujetando el pin 304L (X = -1.472 .. -1.498 m)
    geo.add_cylinder_between(
        bm_gun, (-1.472, 0.0, 0.0), (-1.498, 0.0, 0.0),
        r0=0.014, r1=0.0095, segs=lod.cyl_big, bevel_caps=0.0015, mat_idx=m["copper"],
    )
    # Anillo de apriete rápido de latón sobre el portapin
    geo.add_cylinder_between(
        bm_gun, (-1.464, 0.0, 0.0), (-1.474, 0.0, 0.0),
        r0=0.0195, segs=lod.cyl_med, bevel_caps=0.001, mat_idx=m["brass"],
    )

    # --- PIN TPS 304L REAL CARGADO EN LA PUNTA (brida en X = -1.520 m exacto!) ---
    # La brida soldada (Ø 11 mm) está en X = -1.520 m apuntando a -X; el vástago se mete hacia +X en el mandril
    _add_tps_pin_bmesh(
        bm_gun,
        base_pt=(TIP_REST_X, 0.0, 0.0),
        axis_dir=(1.0, 0.0, 0.0),
        mat_steel=m["steel_304l"],
        segs=18 if lod.profile == "CINEMA" else 8,
        detailed=(lod.profile == "CINEMA"),
    )

    # --- ESCUDO CILÍNDRICO ANTIPROYECCIONES VENTILADO (ANTI-SPATTER SHROUD) ---
    # 3 varillas guía inoxidables con casquillo cerámico enrasado detrás del anillo frontal (0 clipping)
    for k in range(3):
        ang = math.radians(30.0 + k * 120.0)
        sy_r = math.cos(ang) * 0.0365
        sz_r = math.sin(ang) * 0.0365
        geo.add_cylinder_between(
            bm_gun, (-1.355, sy_r, sz_r), (-1.458, sy_r, sz_r),
            r0=0.0040, segs=8, mat_idx=m["chrome_rod"],
        )
        # Casquillo aislante cerámico apoyado exactamente contra la cara trasera del anillo (-1.456)
        geo.add_cylinder_between(
            bm_gun, (-1.438, sy_r, sz_r), (-1.456, sy_r, sz_r),
            r0=0.0062, segs=8, bevel_caps=0.001, mat_idx=m["ceramic_alumina"],
        )
    # Anillo-escudo cilíndrico antiproyecciones hueco (X = -1.496 .. -1.456 m, r_out = 0.041, r_in = 0.033)
    geo._add_hollow_ring_solid(
        bm_gun,
        center=Vector((-1.476, 0.0, 0.0)),
        normal=Vector((1.0, 0.0, 0.0)),
        outer_r=0.041,
        inner_r=0.033,
        thickness=0.040,
        segs=lod.cyl_big,
        mat_idx=m["steel_304l"],
    )
    # Labio frontal aislante cerámico del escudo (X = -1.502 .. -1.496 m, deja 18 mm de pin libre delante)
    geo._add_hollow_ring_solid(
        bm_gun,
        center=Vector((-1.499, 0.0, 0.0)),
        normal=Vector((1.0, 0.0, 0.0)),
        outer_r=0.042,
        inner_r=0.032,
        thickness=0.008,
        segs=lod.cyl_big,
        mat_idx=m["ceramic_alumina"],
    )

    # --- CARGADOR LATERAL AUTOMÁTICO + MANGUERA NEUMÁTICA AZUL TRANSLÚCIDA ---
    # Bloque cargador de pines acoplado en el flanco +Y (visible en macro desde 3/4)
    geo.add_beveled_box(
        bm_gun, (-1.365, 0.068, -0.015), (0.095, 0.052, 0.064),
        bevel_width=0.004, bevel_segments=1, mat_idx=m["galvanized"],
    )
    # Rampa/tubo oblicuo de inyección de pin hacia la recámara del mandril (detrás del escudo)
    geo.add_cylinder_between(
        bm_gun, (-1.396, 0.054, -0.012), (-1.438, 0.018, -0.004),
        r0=0.0105, segs=lod.cyl_small, bevel_caps=0.001, mat_idx=m["steel_304l"],
    )
    # Racor rápido de latón de entrada de pines
    geo.add_cylinder_between(
        bm_gun, (-1.318, 0.072, -0.015), (-1.288, 0.078, -0.015),
        r0=0.013, segs=8, bevel_caps=0.002, mat_idx=m["brass"],
    )
    # Bloque distribuidor neumático sobre la cara frontal de la brida trasera (sin clipping con borde!)
    geo.add_beveled_box(
        bm_gun, (-1.132, 0.095, 0.012), (0.028, 0.038, 0.095),
        bevel_width=0.003, bevel_segments=1, mat_idx=m["cast_iron"],
    )
    # Manguera neumática azul translúcida principal de soplado automático de pines (conecta limpia al distribuidor)
    geo.add_catenary_hose(
        bm_gun,
        p0=(-1.290, 0.078, -0.015),
        p1=(-1.142, 0.098, -0.018),
        sag=0.034,
        radius=0.0110,
        segs_length=max(10, lod.hose_len_segs) if lod.profile == "CINEMA" else max(6, lod.hose_len_segs - 2),
        segs_radial=lod.hose_rad_segs,
        add_fittings=True,
        fitting_radius=0.0145,
        fitting_len=0.020,
        mat_hose_idx=m["pneumatic_blue"],
        mat_fitting_idx=m["brass"],
    )
    # Segunda línea neumática azul fina superior (aire de actuación del cargador, paralela sin cruce)
    geo.add_catenary_hose(
        bm_gun,
        p0=(-1.23, 0.076, 0.044),
        p1=(-1.142, 0.098, 0.044),
        sag=0.016,
        radius=0.0060,
        segs_length=max(8, lod.hose_len_segs - 2) if lod.profile == "CINEMA" else 6,
        segs_radial=6,
        add_fittings=True,
        fitting_radius=0.0092,
        fitting_len=0.014,
        mat_hose_idx=m["pneumatic_blue"],
        mat_fitting_idx=m["brass"],
    )
    # Tramo de continuación de manguera azul saliendo hacia atrás por fuera de la brida (+Y = 0.145)
    geo.add_catenary_hose(
        bm_gun,
        p0=(-1.118, 0.114, -0.015),
        p1=(-0.92, 0.145, 0.015),
        sag=0.025,
        radius=0.0110,
        segs_length=8 if lod.profile == "CINEMA" else 6,
        segs_radial=lod.hose_rad_segs,
        add_fittings=True,
        fitting_radius=0.0145,
        fitting_len=0.018,
        mat_hose_idx=m["pneumatic_blue"],
        mat_fitting_idx=m["brass"],
    )

    # Cable grueso de alta corriente capacitiva + terminal de cobre inferior
    geo.add_beveled_box(
        bm_gun, (-1.27, -0.032, -0.095), (0.075, 0.048, 0.036),
        bevel_width=0.003, bevel_segments=1, mat_idx=m["copper"],
    )
    geo.add_catenary_hose(
        bm_gun,
        p0=(-1.23, -0.032, -0.098),
        p1=(-0.88, -0.105, -0.095),
        sag=0.085,
        radius=0.017,
        segs_length=lod.hose_len_segs,
        segs_radial=lod.hose_rad_segs,
        add_fittings=True,
        fitting_radius=0.022,
        fitting_len=0.030,
        mat_hose_idx=m["rubber_hose"],
        mat_fitting_idx=m["copper"],
    )

    # --- SENSOR LÁSER ÓPTICO DE DISTANCIA (sobre la nariz del cabezal) ---
    geo.add_beveled_box(
        bm_gun, (-1.335, 0.0, 0.104), (0.115, 0.056, 0.048),
        bevel_width=0.004, bevel_segments=1, mat_idx=m["cast_iron"],
    )
    # Soporte de fijación del sensor láser
    geo.add_beveled_box(
        bm_gun, (-1.315, 0.0, 0.082), (0.060, 0.068, 0.018),
        bevel_width=0.002, bevel_segments=1, mat_idx=m["galvanized"],
    )
    # Lente óptica + ventana de zafiro + emisor láser rojo mirando hacia -X
    geo.add_cylinder_between(
        bm_gun, (-1.390, -0.012, 0.104), (-1.404, -0.012, 0.104),
        r0=0.013, segs=lod.cyl_med, bevel_caps=0.001, mat_idx=m["chrome_rod"],
    )
    geo.add_cylinder_between(
        bm_gun, (-1.402, -0.012, 0.104), (-1.407, -0.012, 0.104),
        r0=0.0095, segs=lod.cyl_small, mat_idx=m["cab_glass"],
    )
    geo.add_cylinder_between(
        bm_gun, (-1.390, 0.014, 0.104), (-1.405, 0.014, 0.104),
        r0=0.0085, segs=lod.cyl_small, mat_idx=m["led_red"],
    )

    # --- LED INDICADOR DE ESTADO DE DISPARO (barra superior + anillo ámbar/verde) ---
    geo.add_beveled_box(
        bm_gun, (-1.19, 0.0, 0.098), (0.085, 0.072, 0.022),
        bevel_width=0.003, bevel_segments=1, mat_idx=m["cast_iron"],
    )
    geo.add_beveled_box(
        bm_gun, (-1.19, 0.0, 0.111), (0.068, 0.024, 0.012),
        bevel_width=0.002, bevel_segments=1, mat_idx=m["led_green"],
    )
    geo.add_beveled_box(
        bm_gun, (-1.19, 0.026, 0.111), (0.068, 0.014, 0.012),
        bevel_width=0.002, bevel_segments=1, mat_idx=m["led_amber"],
    )
    geo.add_beveled_box(
        bm_gun, (-1.19, -0.026, 0.111), (0.068, 0.014, 0.012),
        bevel_width=0.002, bevel_segments=1, mat_idx=m["led_amber"],
    )

    mesh_gun = geo.finish_bmesh_to_object(
        f"MCH_41_StudWeldGun_{side}", bm_gun, mats, coll, parent=ctrl_plunge,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=UV_SCALE,
    )

    # --- 3D. Empty de punta exacto (`TIP_Gun_Lower`, `TIP_Gun_Upper`) ---
    tip_empty = geo.create_ctrl_empty(
        f"TIP_Gun_{side}",
        location=(TIP_REST_X, 0.0, 0.0),
        coll=coll,
        parent=ctrl_plunge,
        display_type="PLAIN_AXES",
        size=0.08,
    )

    return {
        "ctrl_z": ctrl_z,
        "ctrl_y": ctrl_y,
        "ctrl_plunge": ctrl_plunge,
        "tip": tip_empty,
        "meshes": [mesh_car, mesh_y, mesh_gun],
    }


# ==============================================================================
# 5. UNIDAD DE ALIMENTACIÓN AUTOMÁTICA (DOBLE TOLVA VIBRATORIA)
#    + GENERADOR DE DESCARGA CAPACITIVA + CONSOLA HMI + BALIZA
# ==============================================================================


def _build_feeder_and_generator(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    parent: bpy.types.Object,
    lod: LODParams,
) -> bpy.types.Object:
    bm = bmesh.new()

    # ------------------------------------------------------------------
    # 5A. DOBLE TOLVA VIBRATORIA CILÍNDRICA EN ACERO INOX (X = +1.22, Y = -0.78 y -0.24)
    # ------------------------------------------------------------------
    # Pedestal tubular común atornillado a la base (Z = 0.28 .. 0.92 m)
    geo.add_beveled_box(
        bm, (1.22, -0.51, 0.90), (0.58, 1.06, 0.045),
        bevel_width=0.004, bevel_segments=1, mat_idx=m["spacex_slate"],
    )
    for lx in (0.97, 1.47):
        for ly in (-0.98, -0.51, -0.04):
            geo.add_structural_beam(
                bm, (lx, ly, BASE_TOP_Z), (lx, ly, 0.88),
                profile="RHS", height=0.065, width=0.065, web_t=0.007,
                bevel_width=0.0, mat_idx=m["structural_steel"],
            )
    # Bandeja intermedia de soporte de colector neumático
    geo.add_beveled_box(
        bm, (1.22, -0.51, 0.56), (0.50, 0.96, 0.026),
        bevel_width=0.003, bevel_segments=1, mat_idx=m["spacex_slate"],
    )

    bowl_centers = [(1.22, -0.78), (1.22, -0.24)]
    for b_idx, (bx, by) in enumerate(bowl_centers):
        # 4 silentblocks antivibratorios de goma
        for k in range(4):
            ang = math.radians(45.0 + k * 90.0)
            sx, sy = bx + math.cos(ang) * 0.16, by + math.sin(ang) * 0.16
            geo.add_cylinder_between(
                bm, (sx, sy, 0.92), (sx, sy, 0.96),
                r0=0.022, segs=8, mat_idx=m["rubber_tire"],
            )
        # Base electromagnética vibratoria (Z = 0.96 .. 1.18 m)
        geo.add_cylinder_between(
            bm, (bx, by, 0.96), (bx, by, 1.16),
            r0=0.185, r1=0.175, segs=lod.cyl_big, bevel_caps=0.005, mat_idx=m["miller_blue"],
        )
        geo.add_cylinder_between(
            bm, (bx, by, 1.16), (bx, by, 1.19),
            r0=0.195, segs=lod.cyl_big, bevel_caps=0.003, mat_idx=m["cast_iron"],
        )

        # Cuba cilíndrica abierta de acero inoxidable 304L (pines visibles desde exterior!)
        bowl_r_out = 0.225
        bowl_r_in = 0.205
        bowl_z0 = 1.19
        bowl_z1 = 1.38
        # Fondo elevado interior lleno de masa metálica de pines
        geo.add_cylinder_between(
            bm, (bx, by, bowl_z0), (bx, by, bowl_z0 + 0.095),
            r0=bowl_r_out, r1=bowl_r_out, segs=lod.cyl_big, mat_idx=m["steel_304l"],
        )
        geo.add_cylinder_between(
            bm, (bx, by, bowl_z0 + 0.095), (bx, by, bowl_z0 + 0.135),
            r0=0.075, r1=0.022, segs=lod.cyl_med, mat_idx=m["galvanized"],
        )
        # Pared cilíndrica hueca de la cuba
        geo._add_hollow_ring_solid(
            bm,
            center=Vector((bx, by, 0.5 * (bowl_z0 + 0.09 + bowl_z1))),
            normal=Vector((0.0, 0.0, 1.0)),
            outer_r=bowl_r_out,
            inner_r=bowl_r_in,
            thickness=(bowl_z1 - (bowl_z0 + 0.09)),
            segs=lod.cyl_big,
            mat_idx=m["steel_304l"],
        )
        # Pista helicoidal interior de subida de pines en inox pulido
        geo._add_hollow_ring_solid(
            bm,
            center=Vector((bx, by, bowl_z1 - 0.025)),
            normal=Vector((0.0, 0.0, 1.0)),
            outer_r=bowl_r_in,
            inner_r=bowl_r_in - 0.030,
            thickness=0.010,
            segs=lod.cyl_big,
            mat_idx=m["chrome_rod"],
        )

        # Pines TPS 304L brillantes visibles en la cuba abierta + fila subiendo por la rampa
        for p_i in range(lod.bowl_pin_count):
            frac = (p_i + 0.5) / float(lod.bowl_pin_count)
            ang = p_i * 2.399963 + b_idx * 1.1
            rad = 0.045 + 0.135 * math.sqrt(frac)
            px = bx + math.cos(ang) * rad
            py = by + math.sin(ang) * rad
            pz = bowl_z0 + 0.108 + 0.015 * (1.0 - frac) + 0.006 * math.sin(p_i * 1.9)
            dir_v = Vector((math.cos(ang + 0.9), math.sin(ang + 0.9), 0.45 + 0.25 * math.cos(p_i))).normalized()
            p0 = Vector((px, py, pz))
            # Brida + vástago 304L optimizado para lectura nítida dentro de tolva
            geo.add_cylinder_between(
                bm, tuple(p0), tuple(p0 + dir_v * 0.005),
                r0=0.0065, segs=lod.bowl_pin_segs, mat_idx=m["chrome_rod"],
            )
            geo.add_cylinder_between(
                bm, tuple(p0 + dir_v * 0.005), tuple(p0 + dir_v * 0.038),
                r0=0.0036, segs=lod.bowl_pin_segs, mat_idx=m["steel_304l"],
            )
        # 5 pines ordenados verticalmente sobre el borde superior de la rampa helicoidal
        if lod.profile == "CINEMA":
            for r_i in range(5):
                r_ang = math.radians(130.0 + r_i * 14.0)
                rx = bx + math.cos(r_ang) * (bowl_r_in - 0.015)
                ry = by + math.sin(r_ang) * (bowl_r_in - 0.015)
                rz = bowl_z1 - 0.020
                geo.add_cylinder_between(
                    bm, (rx, ry, rz), (rx, ry, rz + 0.004),
                    r0=0.0060, segs=6, mat_idx=m["chrome_rod"],
                )
                geo.add_cylinder_between(
                    bm, (rx, ry, rz + 0.004), (rx, ry, rz + 0.036),
                    r0=0.0034, segs=6, mat_idx=m["steel_304l"],
                )

        # Bloque orientador y válvula neumática de disparo en salida (-X de la cuba)
        geo.add_beveled_box(
            bm, (bx - 0.245, by, 1.34), (0.11, 0.095, 0.11),
            bevel_width=0.004, bevel_segments=1, mat_idx=m["galvanized"],
        )
        geo.add_cylinder_between(
            bm, (bx - 0.30, by, 1.36), (bx - 0.34, by, 1.36),
            r0=0.016, segs=8, bevel_caps=0.002, mat_idx=m["brass"],
        )

        # Tubo neumático azul translúcido saliendo de cada tolva hacia la cadena portacables correspondiente
        dst_y = -0.90 if b_idx == 0 else 0.90
        geo.add_catenary_hose(
            bm,
            p0=(bx - 0.33, by, 1.36),
            p1=(0.04, dst_y, 0.72),
            sag=0.20,
            radius=0.013,
            segs_length=lod.hose_len_segs,
            segs_radial=lod.hose_rad_segs,
            add_fittings=True,
            fitting_radius=0.017,
            fitting_len=0.025,
            mat_hose_idx=m["pneumatic_blue"],
            mat_fitting_idx=m["brass"],
        )

    # ------------------------------------------------------------------
    # 5B. GENERADOR DE DESCARGA CAPACITIVA (X = +0.84 .. +1.64, Y = +0.16 .. +1.04, Z = 0.28 .. 2.15 m)
    # ------------------------------------------------------------------
    gen_cx, gen_cy = 1.24, 0.60
    # Zócalo con franjas de seguridad
    geo.add_beveled_box(
        bm, (gen_cx, gen_cy, 0.34), (0.80, 0.88, 0.12),
        bevel_width=0.004, bevel_segments=1, mat_idx=m["hazard_stripes"],
    )
    # Armario principal en gris oscuro SpaceX Slate
    geo.add_beveled_box(
        bm, (gen_cx, gen_cy, 1.24), (0.78, 0.86, 1.68),
        bevel_width=0.010, bevel_segments=lod.bevel_seg, mat_idx=m["spacex_slate"],
    )
    # Paneles frontales/laterales en azul industrial Miller Blue
    geo.add_beveled_box(
        bm, (gen_cx, gen_cy + 0.435, 1.32), (0.64, 0.016, 1.34),
        bevel_width=0.004, bevel_segments=1, mat_idx=m["miller_blue"],
    )
    geo.add_beveled_box(
        bm, (gen_cx + 0.395, gen_cy, 1.32), (0.016, 0.72, 1.34),
        bevel_width=0.004, bevel_segments=1, mat_idx=m["miller_blue"],
    )
    # Manilla cromada y cierres en puerta +Y
    geo.add_beveled_box(
        bm, (gen_cx - 0.24, gen_cy + 0.452, 1.32), (0.026, 0.022, 0.16),
        bevel_width=0.003, bevel_segments=1, mat_idx=m["chrome_rod"],
    )
    # Rejillas de ventiladores de refrigeración (2 ventiladores circulares en cara +X y 2 en +Y)
    for vz in (0.78, 1.72):
        geo.add_cylinder_between(
            bm, (gen_cx + 0.398, gen_cy, vz), (gen_cx + 0.422, gen_cy, vz),
            r0=0.145, segs=lod.cyl_med, bevel_caps=0.003, mat_idx=m["cast_iron"],
        )
        geo.add_cylinder_between(
            bm, (gen_cx + 0.420, gen_cy, vz), (gen_cx + 0.428, gen_cy, vz),
            r0=0.125, segs=lod.cyl_med, mat_idx=m["steel_mesh_woven"],
        )
    # Ventilador lateral +Y inferior
    geo.add_cylinder_between(
        bm, (gen_cx + 0.10, gen_cy + 0.440, 0.80), (gen_cx + 0.10, gen_cy + 0.462, 0.80),
        r0=0.135, segs=lod.cyl_med, bevel_caps=0.003, mat_idx=m["cast_iron"],
    )
    geo.add_cylinder_between(
        bm, (gen_cx + 0.10, gen_cy + 0.460, 0.80), (gen_cx + 0.10, gen_cy + 0.468, 0.80),
        r0=0.115, segs=lod.cyl_med, mat_idx=m["steel_mesh_woven"],
    )
    # Placa de alta tensión / descarga capacitiva
    geo.add_beveled_box(
        bm, (gen_cx + 0.08, gen_cy + 0.448, 1.56), (0.24, 0.008, 0.28),
        bevel_width=0.001, bevel_segments=1, mat_idx=m["safety_sign"],
    )

    # Campana extractora superior + Barras de cobre de potencia en cara -X del armario
    geo.add_beveled_box(
        bm, (gen_cx, gen_cy, 2.13), (0.62, 0.68, 0.10),
        bevel_width=0.005, bevel_segments=1, mat_idx=m["structural_steel"],
    )
    # Caja de bornes de cobre de alta intensidad en cara -X del generador (X = +0.80 m)
    geo.add_beveled_box(
        bm, (0.81, gen_cy, 0.72), (0.09, 0.42, 0.28),
        bevel_width=0.004, bevel_segments=1, mat_idx=m["cast_iron"],
    )
    for cy_bar in (gen_cy - 0.11, gen_cy, gen_cy + 0.11):
        geo.add_beveled_box(
            bm, (0.76, cy_bar, 0.72), (0.04, 0.055, 0.18),
            bevel_width=0.002, bevel_segments=1, mat_idx=m["copper"],
        )
    # Cables gruesos de potencia y masa saliendo del generador hacia canaleta central y columnas
    geo.add_catenary_hose(
        bm, (0.75, gen_cy - 0.11, 0.66), (0.06, -0.88, 0.60),
        sag=0.14, radius=0.020, segs_length=lod.hose_len_segs, segs_radial=lod.hose_rad_segs,
        add_fittings=True, fitting_radius=0.025, fitting_len=0.030,
        mat_hose_idx=m["rubber_hose"], mat_fitting_idx=m["copper"],
    )
    geo.add_catenary_hose(
        bm, (0.75, gen_cy + 0.11, 0.66), (0.06, 0.88, 0.60),
        sag=0.10, radius=0.020, segs_length=lod.hose_len_segs, segs_radial=lod.hose_rad_segs,
        add_fittings=True, fitting_radius=0.025, fitting_len=0.030,
        mat_hose_idx=m["rubber_hose"], mat_fitting_idx=m["copper"],
    )
    # Cable grueso de retorno a masa hacia la barra frontal (-X)
    geo.add_catenary_hose(
        bm, (0.75, gen_cy, 0.66), (-0.64, -0.35, 0.34),
        sag=0.08, radius=0.022, segs_length=lod.hose_len_segs, segs_radial=lod.hose_rad_segs,
        add_fittings=True, fitting_radius=0.027, fitting_len=0.032,
        mat_hose_idx=m["rubber_hose"], mat_fitting_idx=m["copper"],
    )

    # Baliza LED ámbar/verde/roja sobre el generador (Z = 2.18 .. 2.66 m)
    bx_l, by_l = gen_cx - 0.20, gen_cy + 0.24
    geo.add_cylinder_between(
        bm, (bx_l, by_l, 2.18), (bx_l, by_l, 2.40),
        r0=0.014, segs=8, mat_idx=m["chrome_rod"],
    )
    for z0, z1, mat_led in (
        (2.40, 2.48, m["led_green"]),
        (2.48, 2.56, m["led_amber"]),
        (2.56, 2.64, m["led_red"]),
    ):
        geo.add_cylinder_between(
            bm, (bx_l, by_l, z0), (bx_l, by_l, z1),
            r0=0.036, segs=lod.cyl_med, bevel_caps=0.002, mat_idx=mat_led,
        )
    geo.add_cylinder_between(
        bm, (bx_l, by_l, 2.64), (bx_l, by_l, 2.665),
        r0=0.038, segs=lod.cyl_med, bevel_caps=0.003, mat_idx=m["cast_iron"],
    )

    # ------------------------------------------------------------------
    # 5C. CONSOLA HMI TÁCTIL INCLINADA EN ESQUINA OPERADOR (+X/+Y frontal, X=+0.38, Y=+1.04)
    # ------------------------------------------------------------------
    hx, hy = 0.42, 0.98
    yaw_hmi = math.radians(32.0)  # orientada hacia el cuadrante operador (-X/+Y)
    # Columna pedestal inclinada
    geo.add_beveled_box(
        bm, (hx, hy, 0.305), (0.28, 0.28, 0.05),
        rot_euler=(0.0, 0.0, yaw_hmi), bevel_width=0.004, bevel_segments=1, mat_idx=m["cast_iron"],
    )
    geo.add_structural_beam(
        bm, (hx, hy, 0.33), (hx, hy, 1.24),
        profile="RHS", height=0.11, width=0.11, web_t=0.009,
        bevel_width=0.0, mat_idx=m["spacex_slate"],
    )
    # Carcasa de consola táctil inclinada 30°
    tilt = math.radians(30.0)
    rot_con = Euler((tilt, 0.0, yaw_hmi), "XYZ")
    rot_m = rot_con.to_matrix()
    hmi_c = Vector((hx, hy, 1.34))

    geo.add_beveled_box(
        bm, tuple(hmi_c), (0.50, 0.14, 0.40),
        rot_euler=(tilt, 0.0, yaw_hmi), bevel_width=0.010, bevel_segments=lod.bevel_seg,
        mat_idx=m["miller_blue"],
    )
    # Bisel oscuro frontal + pantalla táctil emisiva HMI
    bezel_c = hmi_c + rot_m @ Vector((0.0, 0.072, 0.025))
    geo.add_beveled_box(
        bm, tuple(bezel_c), (0.43, 0.016, 0.28),
        rot_euler=(tilt, 0.0, yaw_hmi), bevel_width=0.003, bevel_segments=1,
        mat_idx=m["cast_iron"],
    )
    screen_c = hmi_c + rot_m @ Vector((0.0, 0.082, 0.025))
    geo.add_beveled_box(
        bm, tuple(screen_c), (0.39, 0.006, 0.24),
        rot_euler=(tilt, 0.0, yaw_hmi), bevel_width=0.001, bevel_segments=1,
        mat_idx=m["hmi_screen"],
    )
    # Seta de paro de emergencia roja sobre collar amarillo + pulsadores ciclo verde/ámbar
    estop_base = hmi_c + rot_m @ Vector((0.15, 0.072, -0.145))
    estop_n = rot_m @ Vector((0.0, 1.0, 0.0))
    geo.add_cylinder_between(
        bm, tuple(estop_base), tuple(estop_base + estop_n * 0.014),
        r0=0.026, segs=10, mat_idx=m["caution_yellow"],
    )
    geo.add_cylinder_between(
        bm, tuple(estop_base + estop_n * 0.014), tuple(estop_base + estop_n * 0.036),
        r0=0.020, segs=12, bevel_caps=0.004, mat_idx=m["safety_red"],
    )
    for bx_off, mat_b in ((-0.14, m["led_green"]), (-0.06, m["led_amber"]), (0.02, m["miller_blue"])):
        pb_pos = hmi_c + rot_m @ Vector((bx_off, 0.072, -0.145))
        geo.add_cylinder_between(
            bm, tuple(pb_pos), tuple(pb_pos + estop_n * 0.016),
            r0=0.014, segs=10, bevel_caps=0.002, mat_idx=mat_b,
        )

    return geo.finish_bmesh_to_object(
        "MCH_41_Feeder_And_Generator", bm, mats, coll, parent=parent,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=UV_SCALE,
    )


# ==============================================================================
# 6. PIN TPS 304L HERO DE REFERENCIA (`MCH_41_Pin_Reference`)
# ==============================================================================


def _build_reference_pin(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    parent: bpy.types.Object,
) -> bpy.types.Object:
    bm = bmesh.new()
    # Origen local exacto en base de brida (0, 0, 0), vástago hacia +Z
    _add_tps_pin_bmesh(
        bm,
        base_pt=(0.0, 0.0, 0.0),
        axis_dir=(0.0, 0.0, 1.0),
        mat_steel=m["steel_304l"],
        segs=24,
        detailed=True,
    )
    obj = geo.finish_bmesh_to_object(
        "MCH_41_Pin_Reference", bm, mats, coll, parent=parent,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="CYL", uv_scale=10.0,
    )
    obj.hide_viewport = True
    obj.hide_render = True
    return obj


# ==============================================================================
# ENSAMBLAJE COMPLETO DEL ACTIVO
# ==============================================================================


def build_asset(
    profile: str = "CINEMA",
) -> Tuple[bpy.types.Collection, bpy.types.Object, Dict[str, object]]:
    p_upper = profile.upper()
    lod = _get_lod(p_upper)

    coll, root = geo.create_asset_hierarchy(ASSET_ID, clear_existing=True)
    mats, m = _build_materials(profile=p_upper)

    base_obj = _build_base_skid(mats, m, coll, root, lod)
    tower_obj = _build_cnc_tower(mats, m, coll, root, lod)
    feeder_obj = _build_feeder_and_generator(mats, m, coll, root, lod)

    lower_rig = _build_carriage_and_head(
        side="Lower",
        rest_z=LOWER_REST_Z,
        z_limits=(1.40, 3.80),
        mats=mats,
        m=m,
        coll=coll,
        root=root,
        lod=lod,
    )
    upper_rig = _build_carriage_and_head(
        side="Upper",
        rest_z=UPPER_REST_Z,
        z_limits=(3.80, 5.90),
        mats=mats,
        m=m,
        coll=coll,
        root=root,
        lod=lod,
    )

    visible_meshes: List[bpy.types.Object] = [
        base_obj,
        tower_obj,
        feeder_obj,
        *lower_rig["meshes"],
        *upper_rig["meshes"],
    ]

    ref_pin: Optional[bpy.types.Object] = None
    if p_upper == "CINEMA":
        ref_pin = _build_reference_pin(mats, m, coll, root)

    # Aterrizar exactamente en Z = 0.000 m manteniendo raíz en (0, 0, 0)
    geo.ground_asset_to_z0(root)

    all_meshes = visible_meshes + ([ref_pin] if ref_pin is not None else [])
    pbr.deduplicate_materials(all_meshes)
    for obj in all_meshes:
        geo.ensure_mesh_uvs(obj, method="BOX", scale=UV_SCALE)

    # Purgar materiales no asignados a ninguna malla para escena limpia
    used_mats = {slot.material for obj in all_meshes for slot in obj.material_slots if slot.material is not None}
    for mat in list(bpy.data.materials):
        if mat not in used_mats and mat.users == 0:
            bpy.data.materials.remove(mat)

    bpy.context.view_layer.update()

    # Verificar que no haya ningún material duplicado .001
    dup_mats = [mat.name for mat in bpy.data.materials if "." in mat.name and mat.name.split(".")[-1].isdigit()]

    bounds = geo.compute_hierarchy_bounds(root)
    tris_visible = sum(
        sum(max(1, len(poly.vertices) - 2) for poly in obj.data.polygons)
        for obj in visible_meshes
    )
    tris_by_obj = {
        obj.name: sum(max(1, len(poly.vertices) - 2) for poly in obj.data.polygons)
        for obj in all_meshes
    }

    tip_lower_w = tuple(round(v, 4) for v in lower_rig["tip"].matrix_world.translation)
    tip_upper_w = tuple(round(v, 4) for v in upper_rig["tip"].matrix_world.translation)

    info = {
        "profile": p_upper,
        "tris_visible": tris_visible,
        "tris_by_obj": tris_by_obj,
        "bounds": bounds,
        "dup_mats": dup_mats,
        "materials_count": len(bpy.data.materials),
        "tip_lower_world": tip_lower_w,
        "tip_upper_world": tip_upper_w,
        "visible_meshes": visible_meshes,
        "ref_pin": ref_pin,
    }
    return coll, root, info


def render_qa_stills(out_dir: Path) -> List[Path]:
    """Renderiza 2 stills QA de estudio (overview 3/4 + macro cabezal inferior) en Cycles + AgX."""
    out_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for dev_type in ("OPTIX", "CUDA", "HIP", "ONEAPI"):
            try:
                prefs.compute_device_type = dev_type
                prefs.get_devices()
                gpus = [d for d in prefs.devices if d.type != "CPU"]
                if gpus:
                    for d in prefs.devices:
                        d.use = (d.type != "CPU")
                    scene.cycles.device = "GPU"
                    break
            except Exception:
                continue
    except Exception:
        pass

    scene.cycles.samples = 64
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 1000
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"

    # Fondo estudio neutro industrial + suelo de estudio
    world = bpy.data.worlds.get("QA_Studio_World") or bpy.data.worlds.new("QA_Studio_World")
    scene.world = world
    world.use_nodes = True
    w_nt = world.node_tree
    w_nt.nodes.clear()
    bg = w_nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.06, 0.07, 0.09, 1.0)
    bg.inputs["Strength"].default_value = 0.85
    w_out = w_nt.nodes.new("ShaderNodeOutputWorld")
    w_nt.links.new(bg.outputs["Background"], w_out.inputs["Surface"])

    # Suelo de estudio temporal
    qa_col = geo.ensure_collection("QA_Studio_Rig")
    bpy.ops.mesh.primitive_plane_add(size=40.0, location=(0.0, 0.0, -0.001))
    floor = bpy.context.active_object
    floor.name = "QA_Studio_Floor"
    for c in list(floor.users_collection):
        c.objects.unlink(floor)
    qa_col.objects.link(floor)
    f_mat = bpy.data.materials.new("QA_Floor_Mat")
    f_mat.use_nodes = True
    f_bsdf = next(n for n in f_mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    f_bsdf.inputs["Base Color"].default_value = (0.14, 0.15, 0.17, 1.0)
    f_bsdf.inputs["Roughness"].default_value = 0.62
    floor.data.materials.append(f_mat)

    def _add_area_light(name: str, loc: Tuple[float, float, float], target: Tuple[float, float, float],
                        energy: float, size: float, color: Tuple[float, float, float]) -> bpy.types.Object:
        ld = bpy.data.lights.new(name, type="AREA")
        ld.energy = energy
        ld.size = size
        ld.color = color
        lo = bpy.data.objects.new(name, ld)
        qa_col.objects.link(lo)
        lo.location = loc
        direction = Vector(target) - Vector(loc)
        lo.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        return lo

    _add_area_light("QA_Key", (-6.0, 6.5, 8.5), (0.1, 0.0, 2.8), 3200.0, 4.5, (1.0, 0.97, 0.93))
    _add_area_light("QA_Fill", (-5.5, -6.0, 4.5), (0.2, 0.0, 2.6), 1400.0, 5.0, (0.82, 0.90, 1.0))
    _add_area_light("QA_Rim", (6.5, -4.5, 6.5), (0.4, 0.0, 2.8), 2200.0, 3.8, (1.0, 0.95, 0.88))
    _add_area_light("QA_Head_Fill", (-2.6, 1.2, 2.9), (-1.40, 0.0, 2.50), 120.0, 1.1, (1.0, 0.98, 0.95))

    cam_data = bpy.data.cameras.new("QA_Camera")
    cam_obj = bpy.data.objects.new("QA_Camera", cam_data)
    qa_col.objects.link(cam_obj)
    scene.camera = cam_obj

    def _aim_cam(loc: Tuple[float, float, float], target: Tuple[float, float, float], lens: float) -> None:
        cam_obj.location = loc
        cam_data.lens = lens
        direction = Vector(target) - Vector(loc)
        cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

    outputs: List[Path] = []

    # 1. Overview 3/4 completa (desde base Z=0.00 hasta corona/baliza Z=7.20 m, doble carro, generador, tolvas y HMI)
    p_overview = out_dir / "mch41_overview.png"
    _aim_cam(loc=(-8.4, 8.6, 4.4), target=(0.25, 0.0, 3.55), lens=35.0)
    scene.render.filepath = str(p_overview)
    bpy.ops.render.render(write_still=True)
    outputs.append(p_overview)

    # 2. Macro primer plano del cabezal inferior (boquilla cobre, pin 304L cargado, escudo, manguera azul y sensor láser)
    p_macro = out_dir / "mch41_head_macro.png"
    _aim_cam(loc=(-1.98, 0.56, 2.66), target=(-1.36, 0.02, 2.50), lens=65.0)
    scene.cycles.samples = 96
    scene.render.filepath = str(p_macro)
    bpy.ops.render.render(write_still=True)
    outputs.append(p_macro)

    # 3. Vista trasera-lateral auxiliar de QA para comprobar tolvas vibratorias abiertas con pines y generador
    p_rear = out_dir / "mch41_rear_feeder_qa.png"
    _aim_cam(loc=(3.4, -2.8, 2.6), target=(1.10, -0.30, 1.35), lens=44.0)
    scene.cycles.samples = 48
    scene.render.filepath = str(p_rear)
    bpy.ops.render.render(write_still=True)
    outputs.append(p_rear)

    return outputs


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []
    ap = argparse.ArgumentParser(description=f"Build {ASSET_ID} (CINEMA .blend & WEBGL .glb)")
    ap.add_argument("--profile", choices=("CINEMA", "WEBGL", "BOTH"), default="BOTH")
    ap.add_argument("--render-qa", default=None, help="Directorio donde renderizar stills QA desde el perfil CINEMA")
    return ap.parse_args(list(argv))


def main() -> int:
    args = _parse_args(sys.argv)
    prof = args.profile.upper()

    if prof in ("CINEMA", "BOTH"):
        coll, root, info_b = build_asset(profile="CINEMA")
        if info_b["dup_mats"]:
            raise RuntimeError(f"Materiales duplicados detectados en CINEMA: {info_b['dup_mats']}")
        blend_path = Path(config_paths.get_machinery_blend_path(ASSET_ID, FAMILY))
        blend_path.parent.mkdir(parents=True, exist_ok=True)
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
        b_size = tuple(round(v, 4) for v in info_b["bounds"]["size"])
        b_min = tuple(round(v, 4) for v in info_b["bounds"]["min"])
        b_max = tuple(round(v, 4) for v in info_b["bounds"]["max"])
        print(
            f"[{ASSET_ID}][CINEMA] saved={blend_path}\n"
            f"  tris_visible={info_b['tris_visible']} mats={info_b['materials_count']} dup_mats=0\n"
            f"  bbox_size={b_size} min={b_min} max={b_max}\n"
            f"  TIP_Gun_Lower={info_b['tip_lower_world']} TIP_Gun_Upper={info_b['tip_upper_world']}\n"
            f"  tris_by_obj={info_b['tris_by_obj']}"
        )

        if args.render_qa:
            outs = render_qa_stills(Path(args.render_qa))
            print(f"[{ASSET_ID}][QA] rendered={[str(p) for p in outs]}")

    if prof in ("WEBGL", "BOTH"):
        coll, root, info_a = build_asset(profile="WEBGL")
        if info_a["dup_mats"]:
            raise RuntimeError(f"Materiales duplicados detectados en WEBGL: {info_a['dup_mats']}")
        pbr.clamp_materials_for_webgl()
        glb_path = Path(config_paths.get_machinery_glb_path(ASSET_ID))
        glb_path.parent.mkdir(parents=True, exist_ok=True)

        bpy.ops.object.select_all(action="DESELECT")
        for o in info_a["visible_meshes"]:
            o.select_set(True)
        bpy.context.view_layer.objects.active = info_a["visible_meshes"][0]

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
        b_size = tuple(round(v, 4) for v in info_a["bounds"]["size"])
        print(
            f"[{ASSET_ID}][WEBGL] exported={glb_path}\n"
            f"  tris_visible={info_a['tris_visible']} mats={info_a['materials_count']} dup_mats=0\n"
            f"  bbox_size={b_size} min_z={info_a['bounds']['min'][2]:.4f}"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
