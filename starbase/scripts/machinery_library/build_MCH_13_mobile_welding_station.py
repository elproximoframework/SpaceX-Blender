#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_13_mobile_welding_station.py
======================================
Generador paramétrico 100% original (Python/BMesh) en Blender 5.1.2 para
`MCH_13_mobile_welding_station` (Carro móvil de soldadura TIG/MIG de taller
con fuente azul industrial, doble botella Ar/He, manómetros, devanador aéreo
giratorio y antorcha con pinza de masa).

Especificaciones clave:
  - Envolvente nominal: 1.600 m (X) x 0.950 m (Y) x 1.650 m (Z),
    base en Z = 0.000 m, origen en (0, 0, 0).
  - Rig `CTRL_Empty`: `CTRL_Wheels_Front` (+ `CTRL_Caster_FL/FR`),
    `CTRL_Wheels_Rear`, `CTRL_BoomWireFeeder_Swing`, `CTRL_Torch_Handle`.
  - Doble perfil: `--profile CINEMA|WEBGL|BOTH` (por defecto `BOTH`).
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

ASSET_ID = "MCH_13_mobile_welding_station"
FAMILY = "W2"
UV_SCALE = 0.5


@dataclass(frozen=True)
class LODParams:
    profile: str
    cyl_segs: int
    small_cyl_segs: int
    hose_len_segs: int
    hose_rad_segs: int
    coil_segs: int
    bevel_segs: int
    tread_lugs: int
    chain_links: int


def _get_lod(profile: str) -> LODParams:
    if profile.upper() == "WEBGL":
        return LODParams(
            profile="WEBGL",
            cyl_segs=12,
            small_cyl_segs=8,
            hose_len_segs=8,
            hose_rad_segs=6,
            coil_segs=18,
            bevel_segs=1,
            tread_lugs=0,
            chain_links=9,
        )
    return LODParams(
        profile="CINEMA",
        cyl_segs=18,
        small_cyl_segs=10,
        hose_len_segs=10,
        hose_rad_segs=8,
        coil_segs=26,
        bevel_segs=2,
        tread_lugs=12,
        chain_links=13,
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
    gas_argon = pbr.make_industrial_paint_mat(
        "MCH_Mat_Gas_Argon_Green",
        hex_color="#1D5B45",
        metallic=0.12,
        rough_min=0.30,
        rough_max=0.45,
        coat_weight=0.25,
        profile=profile,
    )
    gas_helium = pbr.make_industrial_paint_mat(
        "MCH_Mat_Gas_Helium_Brown",
        hex_color="#6E4A30",
        metallic=0.12,
        rough_min=0.30,
        rough_max=0.45,
        coat_weight=0.25,
        profile=profile,
    )
    mat_map = {
        "spacex_slate": base["spacex_slate"],
        "structural_steel": base["structural_steel"],
        "cast_iron": base["cast_iron"],
        "galvanized": base["galvanized"],
        "steel_304l": base["steel_304l"],
        "chrome_rod": base["chrome_rod"],
        "miller_blue": base["miller_blue"],
        "caution_yellow": base["caution_yellow"],
        "safety_red": base["safety_red"],
        "rubber_tire": base["rubber_tire"],
        "rubber_hose": base["rubber_hose"],
        "brass": base["brass"],
        "copper": base["copper"],
        "gas_argon": gas_argon,
        "gas_helium": gas_helium,
        "cab_glass": base["cab_glass"],
        "hmi_screen": base["hmi_screen"],
        "led_green": base["led_green"],
        "led_amber": base["led_amber"],
        "hazard_stripes": base["hazard_stripes"],
        "safety_sign": base["safety_sign"],
        "wll_plate": base["wll_plate"],
    }
    keys = list(mat_map.keys())
    return [mat_map[k] for k in keys], {k: i for i, k in enumerate(keys)}


def _add_tube_polyline(
    bm: bmesh.types.BMesh,
    pts: Sequence[Tuple[float, float, float]],
    radius: float,
    segs_radial: int,
    mat_idx: int,
) -> None:
    """Barre un tubo poligonal cerrado continuo a través de puntos 3D."""
    if len(pts) < 2:
        return
    vecs = [Vector(p) for p in pts]
    tangents: List[Vector] = []
    for i in range(len(vecs)):
        if i == 0:
            tg = vecs[1] - vecs[0]
        elif i == len(vecs) - 1:
            tg = vecs[-1] - vecs[-2]
        else:
            tg = vecs[i + 1] - vecs[i - 1]
        tangents.append(Vector((1.0, 0.0, 0.0)) if tg.length < 1e-8 else tg.normalized())

    u_cur, v_cur, _ = geo._ortho_basis(tangents[0])
    rings: List[List[bmesh.types.BMVert]] = []
    for i, (pt, tg) in enumerate(zip(vecs, tangents)):
        if i > 0:
            q = tangents[i - 1].rotation_difference(tg)
            u_cur = (q @ u_cur).normalized()
            v_cur = tg.cross(u_cur).normalized()
        ring: List[bmesh.types.BMVert] = []
        for k in range(segs_radial):
            ang = (2.0 * math.pi * k) / segs_radial
            ring.append(bm.verts.new(pt + (u_cur * math.cos(ang) + v_cur * math.sin(ang)) * radius))
        rings.append(ring)

    faces: List[bmesh.types.BMFace] = [
        bm.faces.new(list(reversed(rings[0]))),
        bm.faces.new(rings[-1]),
    ]
    for i in range(len(rings) - 1):
        ra, rb = rings[i], rings[i + 1]
        for k in range(segs_radial):
            nk = (k + 1) % segs_radial
            faces.append(bm.faces.new((ra[k], ra[nk], rb[nk], rb[k])))
    geo._recalc_part_normals(bm, faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True


def _add_gas_cylinder(
    bm: bmesh.types.BMesh,
    cx: float,
    cy: float,
    z_base: float,
    radius: float,
    segs: int,
    mat_body: int,
    mat_neck: int,
    mat_brass: int,
    mat_glass: int,
    mat_dial: int,
    mat_red: int,
    small_segs: int,
) -> None:
    """Botella industrial de gas Ø 0.23 m con hombro elipsoidal, válvula CGA-580, doble manómetro y flujómetro."""
    # Aro base + cuerpo cilíndrico (z_base .. z_base + 0.98)
    geo.add_cylinder_between(
        bm, (cx, cy, z_base), (cx, cy, z_base + 0.03),
        r0=radius * 0.98, segs=segs, bevel_caps=0.002, mat_idx=mat_neck,
    )
    geo.add_cylinder_between(
        bm, (cx, cy, z_base + 0.03), (cx, cy, z_base + 0.98),
        r0=radius, segs=segs, bevel_caps=0.0, mat_idx=mat_body,
    )
    # Hombro abovedado suave en 3 escalones cónicos hasta cuello
    dome_steps = [
        (0.98, radius, 1.04, radius * 0.88),
        (1.04, radius * 0.88, 1.10, radius * 0.64),
        (1.10, radius * 0.64, 1.15, radius * 0.34),
    ]
    for z0, r0, z1, r1 in dome_steps:
        geo.add_cylinder_between(
            bm, (cx, cy, z_base + z0), (cx, cy, z_base + z1),
            r0=r0, r1=r1, segs=segs, bevel_caps=0.0, mat_idx=mat_body,
        )
    # Collar roscado 304L
    geo.add_cylinder_between(
        bm, (cx, cy, z_base + 1.15), (cx, cy, z_base + 1.19),
        r0=radius * 0.32, segs=small_segs, bevel_caps=0.003, mat_idx=mat_neck,
    )
    # Válvula CGA-580 de latón + volante superior
    vz0 = z_base + 1.19
    geo.add_cylinder_between(
        bm, (cx, cy, vz0), (cx, cy, vz0 + 0.075),
        r0=0.022, segs=small_segs, bevel_caps=0.002, mat_idx=mat_brass,
    )
    geo.add_cylinder_between(
        bm, (cx, cy, vz0 + 0.075), (cx, cy, vz0 + 0.095),
        r0=0.036, segs=10, bevel_caps=0.003, mat_idx=mat_brass,
    )
    # Cuerpo regulador hacia +X con 2 manómetros y tubo flujómetro vertical
    rx = cx + 0.068
    geo.add_cylinder_between(
        bm, (cx, cy, vz0 + 0.042), (rx + 0.025, cy, vz0 + 0.042),
        r0=0.016, segs=8, bevel_caps=0.002, mat_idx=mat_brass,
    )
    geo.add_cylinder_between(
        bm, (rx, cy, vz0 + 0.015), (rx, cy, vz0 + 0.070),
        r0=0.028, segs=small_segs, bevel_caps=0.003, mat_idx=mat_brass,
    )
    # 2 manómetros orientados hacia lateral (+X/+Y)
    for dy_g in (-0.032, 0.032):
        gc = (rx + 0.012, cy + dy_g, vz0 + 0.088)
        geo.add_cylinder_between(
            bm, (rx, cy + dy_g * 0.6, vz0 + 0.055), gc,
            r0=0.007, segs=6, mat_idx=mat_brass,
        )
        geo.add_cylinder_between(
            bm, (gc[0] - 0.012, gc[1], gc[2]), (gc[0] + 0.012, gc[1], gc[2]),
            r0=0.028, segs=small_segs, bevel_caps=0.002, mat_idx=mat_brass,
        )
        geo.add_cylinder_between(
            bm, (gc[0] + 0.010, gc[1], gc[2]), (gc[0] + 0.015, gc[1], gc[2]),
            r0=0.023, segs=small_segs, mat_idx=mat_dial,
        )
    # Flujómetro vertical de columna transparente (Z hasta ~1.625 m)
    fx = rx + 0.040
    geo.add_cylinder_between(
        bm, (fx, cy, vz0 + 0.035), (fx, cy, vz0 + 0.055),
        r0=0.015, segs=8, mat_idx=mat_brass,
    )
    geo.add_cylinder_between(
        bm, (fx, cy, vz0 + 0.055), (fx, cy, vz0 + 0.145),
        r0=0.011, segs=8, mat_idx=mat_glass,
    )
    geo.add_cylinder_between(
        bm, (fx, cy, vz0 + 0.095), (fx, cy, vz0 + 0.105),
        r0=0.006, segs=8, mat_idx=mat_red,
    )
    geo.add_cylinder_between(
        bm, (fx, cy, vz0 + 0.145), (fx, cy, vz0 + 0.160),
        r0=0.014, segs=8, bevel_caps=0.002, mat_idx=mat_brass,
    )


def _build_caster_bmesh(
    bm: bmesh.types.BMesh,
    mi: Dict[str, int],
    lod: LODParams,
) -> None:
    """Rueda giratoria industrial Ø 0.150 m (Z_min=0.000 hasta placa giratoria Z=0.202 m)."""
    wheel_r = 0.075
    wheel_w = 0.046
    trail_x = -0.032
    # Ajustar radio exterior si tread_lugs == 0 para tocar Z = 0.000 m exacto
    eff_r = wheel_r if lod.tread_lugs > 0 else (wheel_r / 0.96)
    geo.add_wheel_tire_assembly(
        bm,
        center=(trail_x, 0.0, wheel_r),
        axis=(0.0, 1.0, 0.0),
        outer_radius=eff_r,
        width=wheel_w,
        rim_radius_ratio=0.56,
        tread_lugs=lod.tread_lugs,
        segs=lod.cyl_segs,
        mat_tire_idx=mi["rubber_tire"],
        mat_rim_idx=mi["cast_iron"],
        mat_bolt_idx=mi["steel_304l"],
    )
    # Placa giratoria inferior de rodamiento (Z = 0.190 .. 0.202 m, despejada 2 mm bajo placa chasis Z = 0.204 m)
    geo.add_beveled_box(
        bm, center=(0.0, 0.0, 0.196), dims=(0.115, 0.115, 0.012),
        bevel_width=0.003, bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    for sx in (-0.042, 0.042):
        for sy in (-0.042, 0.042):
            geo.add_hex_bolt(
                bm, pos=(sx, sy, 0.190), normal=(0.0, 0.0, -1.0),
                bolt_radius=0.006, head_height=0.006, with_washer=False,
                mat_idx=mi["steel_304l"],
            )
    geo.add_cylinder_between(
        bm, (0.0, 0.0, 0.172), (0.0, 0.0, 0.190),
        r0=0.044, r1=0.048, segs=max(12, lod.cyl_segs), bevel_caps=0.002, mat_idx=mi["steel_304l"],
    )
    for sgn in (-1.0, 1.0):
        geo.add_beveled_box(
            bm, center=(trail_x * 0.5, sgn * 0.035, 0.122), dims=(0.072, 0.010, 0.098),
            rot_euler=(0.0, math.radians(-18.0), 0.0),
            bevel_width=0.002, bevel_segments=1, mat_idx=mi["cast_iron"],
        )
    geo.add_cylinder_between(
        bm, (trail_x, -0.046, wheel_r), (trail_x, 0.046, wheel_r),
        r0=0.010, segs=8, bevel_caps=0.002, mat_idx=mi["steel_304l"],
    )
    geo.add_beveled_box(
        bm, center=(trail_x - 0.068, 0.0, 0.132), dims=(0.046, 0.036, 0.010),
        rot_euler=(0.0, math.radians(-15.0), 0.0),
        bevel_width=0.002, bevel_segments=1, mat_idx=mi["caution_yellow"],
    )


def build_asset(profile: str = "CINEMA") -> Tuple[Path, Path | None]:
    prof = profile.upper()
    lod = _get_lod(prof)

    geo.setup_metric_scene(clear_scene=True)
    coll, root = geo.create_asset_hierarchy(ASSET_ID, clear_existing=False)
    mat_list, mi = _build_materials(prof)

    # ==========================================================================
    # 1. CHASIS TUBULAR RHS, MANILLAR, CUNA DE BOTELLAS, MÁSTIL Y PINZA DE MASA
    # ==========================================================================
    bm_chassis = bmesh.new()

    # Largueros longitudinales RHS 50x50 (Y = ±0.365, X = -0.680 .. +0.750, Z = 0.235)
    for sy in (-0.365, 0.365):
        geo.add_structural_beam(
            bm_chassis, (-0.680, sy, 0.235), (0.750, sy, 0.235),
            profile="RHS", height=0.050, width=0.050, web_t=0.004,
            bevel_width=0.0, mat_idx=mi["spacex_slate"],
        )
    # Travesaños transversales
    for cx in (-0.655, -0.240, 0.160, 0.560, 0.725):
        geo.add_structural_beam(
            bm_chassis, (cx, -0.340, 0.235), (cx, 0.340, 0.235),
            profile="RHS", height=0.050, width=0.050, web_t=0.004,
            bevel_width=0.0, mat_idx=mi["spacex_slate"],
        )
    # Plataforma de acero Z = 0.260 .. 0.275 + parachoques frontal (X_max = +0.800 m exacto)
    geo.add_beveled_box(
        bm_chassis, center=(0.04, 0.0, 0.2675), dims=(1.40, 0.76, 0.015),
        bevel_width=0.003, bevel_segments=1, mat_idx=mi["structural_steel"],
    )
    geo.add_beveled_box(
        bm_chassis, center=(0.775, 0.0, 0.238), dims=(0.050, 0.78, 0.058),
        bevel_width=0.006, bevel_segments=1, mat_idx=mi["rubber_tire"],
    )
    for sy in (-0.31, 0.31):
        geo.add_beveled_box(
            bm_chassis, center=(0.745, sy, 0.238), dims=(0.020, 0.14, 0.056),
            bevel_width=0.002, bevel_segments=1, mat_idx=mi["hazard_stripes"],
        )

    # Soportes eje trasero (X = -0.480, Y = ±0.355) y placas de ruedas delanteras (X = +0.560, Y = ±0.310)
    for sy in (-0.355, 0.355):
        geo.add_beveled_box(
            bm_chassis, center=(-0.480, sy, 0.168), dims=(0.11, 0.045, 0.085),
            bevel_width=0.004, bevel_segments=1, mat_idx=mi["cast_iron"],
        )
    for sy in (-0.310, 0.310):
        geo.add_beveled_box(
            bm_chassis, center=(0.560, sy, 0.210), dims=(0.13, 0.13, 0.012),
            bevel_width=0.002, bevel_segments=1, mat_idx=mi["structural_steel"],
        )

    # Montantes traseros + cuna doble de botellas + 2 cadenas de seguridad (Z=0.72 y 1.02)
    for sy in (-0.320, 0.320):
        geo.add_structural_beam(
            bm_chassis, (-0.575, sy, 0.275), (-0.575, sy, 1.050),
            profile="RHS", height=0.040, width=0.040, web_t=0.003,
            bevel_width=0.0, mat_idx=mi["spacex_slate"],
        )
        # Manillar ergonómico trasero hasta X_min = -0.800 m exacto en Z = 1.000 m
        geo.add_cylinder_between(
            bm_chassis, (-0.655, sy, 0.260), (-0.782, sy, 1.000),
            r0=0.016, segs=10, bevel_caps=0.002, mat_idx=mi["steel_304l"],
        )
        geo.add_cylinder_between(
            bm_chassis, (-0.575, sy, 0.720), (-0.735, sy, 0.720),
            r0=0.014, segs=8, mat_idx=mi["spacex_slate"],
        )
    # Barra transversal del manillar y empuñadura de goma (X_min = -0.782 - 0.018 = -0.800 m)
    geo.add_cylinder_between(
        bm_chassis, (-0.782, -0.33, 1.000), (-0.782, 0.33, 1.000),
        r0=0.018, segs=12, bevel_caps=0.004, mat_idx=mi["rubber_tire"],
    )

    for cz in (0.72, 1.02):
        # Silla trasera de cuna de botellas
        geo.add_beveled_box(
            bm_chassis, center=(-0.565, 0.0, cz), dims=(0.045, 0.66, 0.055),
            bevel_width=0.004, bevel_segments=1, mat_idx=mi["spacex_slate"],
        )
        for cy_b in (-0.145, 0.145):
            geo.add_beveled_box(
                bm_chassis, center=(-0.545, cy_b, cz), dims=(0.030, 0.15, 0.046),
                bevel_width=0.003, bevel_segments=1, mat_idx=mi["rubber_tire"],
            )
        # Cadena articulada frontal abrazando ambas botellas y anclada a los montantes traseros (Y=±0.32)
        for li in range(lod.chain_links):
            t = li / max(1, lod.chain_links - 1)
            ly = -0.32 + 0.64 * t
            # Arco continuo desde montante X=-0.56 (t=0,1) pasando por frente de botellas X=-0.315 (t=0.5)
            arc = math.sin(t * math.pi)
            lx = -0.555 + 0.240 * arc
            yaw = math.atan2(0.240 * math.pi * math.cos(t * math.pi), 0.64)
            rot_x = math.radians(90.0 if li % 2 == 1 else 0.0)
            geo.add_beveled_box(
                bm_chassis, center=(lx, ly, cz), dims=(0.014, 0.056, 0.022),
                rot_euler=(rot_x, 0.0, yaw), bevel_width=0.002, bevel_segments=1,
                mat_idx=mi["galvanized"],
            )

    # Ganchos laterales en J para cables (+Y antorcha, -Y cable de masa)
    for sy_s, sx_h in ((-1.0, 0.22), (-1.0, -0.02), (1.0, 0.22), (1.0, -0.02)):
        geo.add_cylinder_between(
            bm_chassis, (sx_h, sy_s * 0.26, 0.66), (sx_h, sy_s * 0.41, 0.66),
            r0=0.011, segs=8, mat_idx=mi["structural_steel"],
        )
        geo.add_cylinder_between(
            bm_chassis, (sx_h, sy_s * 0.41, 0.66), (sx_h, sy_s * 0.41, 0.74),
            r0=0.011, segs=8, bevel_caps=0.002, mat_idx=mi["caution_yellow"],
        )

    # Mástil vertical para devanador aéreo (X = 0.040, Y = 0.000, Z = 0.960 .. 1.420 m)
    geo.add_flanged_bolt_ring(
        bm_chassis, center=(0.040, 0.0, 0.970), normal=(0.0, 0.0, 1.0),
        flange_od=0.16, flange_id=0.06, flange_thick=0.018, pcd=0.12,
        bolt_count=4, bolt_radius=0.007, add_nuts=False, segs_ring=16,
        mat_flange_idx=mi["cast_iron"], mat_bolt_idx=mi["galvanized"],
    )
    geo.add_cylinder_between(
        bm_chassis, (0.040, 0.0, 0.960), (0.040, 0.0, 1.420),
        r0=0.032, segs=lod.cyl_segs, bevel_caps=0.003, mat_idx=mi["spacex_slate"],
    )
    for sy in (-0.16, 0.16):
        geo.add_cylinder_between(
            bm_chassis, (-0.10, sy, 0.960), (0.040, sy * 0.12, 1.18),
            r0=0.014, segs=8, mat_idx=mi["structural_steel"],
        )

    # Cable de masa de cobre + conector Dinse (-) + pinza cocodrilo mordiendo el larguero -Y del chasis
    _add_tube_polyline(
        bm_chassis,
        [
            (0.625, -0.11, 0.40),
            (0.66, -0.22, 0.36),
            (0.44, -0.39, 0.56),
            (0.22, -0.40, 0.68),
            (-0.02, -0.40, 0.68),
            (-0.14, -0.39, 0.48),
            (-0.08, -0.39, 0.30),
        ],
        radius=0.010,
        segs_radial=lod.hose_rad_segs,
        mat_idx=mi["rubber_hose"],
    )
    # Pinza de masa de cobre/latón amarrada directamente al larguero lateral -Y (Y=-0.365, Z=0.26)
    geo.add_beveled_box(
        bm_chassis, center=(-0.08, -0.375, 0.275), dims=(0.11, 0.042, 0.048),
        rot_euler=(0.0, math.radians(15.0), 0.0),
        bevel_width=0.003, bevel_segments=1, mat_idx=mi["copper"],
    )
    geo.add_beveled_box(
        bm_chassis, center=(-0.03, -0.365, 0.255), dims=(0.055, 0.056, 0.028),
        bevel_width=0.002, bevel_segments=1, mat_idx=mi["brass"],
    )

    geo.finish_bmesh_to_object(
        "MCH_13_Chassis_And_GroundLead",
        bm_chassis,
        mat_list,
        coll,
        parent=root,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
        sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 2. FUENTE INDUSTRIAL DE SOLDADURA TIG/MIG AZUL (MCH_Mat_Miller_Blue)
    # ==========================================================================
    bm_welder = bmesh.new()
    # Patines inferiores de goma + carcasa azul principal (X = -0.12..+0.62, Y = ±0.26, Z = 0.275..0.960)
    for sy in (-0.20, 0.20):
        geo.add_beveled_box(
            bm_welder, center=(0.25, sy, 0.290), dims=(0.72, 0.06, 0.030),
            bevel_width=0.004, bevel_segments=1, mat_idx=mi["rubber_tire"],
        )
    geo.add_beveled_box(
        bm_welder, center=(0.25, 0.0, 0.632), dims=(0.74, 0.52, 0.655),
        bevel_width=0.016, bevel_segments=lod.bevel_segs, mat_idx=mi["miller_blue"],
    )
    # Asas superiores de izado
    for sy in (-0.22, 0.22):
        geo.add_cylinder_between(
            bm_welder, (-0.06, sy, 0.96), (-0.06, sy, 0.995),
            r0=0.014, segs=8, mat_idx=mi["structural_steel"],
        )
        geo.add_cylinder_between(
            bm_welder, (0.56, sy, 0.96), (0.56, sy, 0.995),
            r0=0.014, segs=8, mat_idx=mi["structural_steel"],
        )
        geo.add_cylinder_between(
            bm_welder, (-0.06, sy, 0.995), (0.56, sy, 0.995),
            r0=0.014, segs=10, bevel_caps=0.003, mat_idx=mi["cast_iron"],
        )
    # Lamas laterales de ventilación (2 bancos x 6 lamas por costado)
    for sy_s in (-1.0, 1.0):
        geo.add_beveled_box(
            bm_welder, center=(0.25, sy_s * 0.256, 0.62), dims=(0.48, 0.016, 0.34),
            bevel_width=0.002, bevel_segments=1, mat_idx=mi["cast_iron"],
        )
        for li in range(7):
            lz = 0.48 + li * 0.045
            geo.add_beveled_box(
                bm_welder, center=(0.25, sy_s * 0.264, lz), dims=(0.42, 0.012, 0.018),
                rot_euler=(sy_s * math.radians(24.0), 0.0, 0.0),
                bevel_width=0.002, bevel_segments=1, mat_idx=mi["miller_blue"],
            )
    # Rejilla de ventilador trasero (X = -0.12 m)
    geo.add_cylinder_between(
        bm_welder, (-0.13, 0.0, 0.62), (-0.115, 0.0, 0.62),
        r0=0.145, segs=lod.cyl_segs, bevel_caps=0.003, mat_idx=mi["cast_iron"],
    )
    for rg in (0.04, 0.08, 0.12):
        geo._add_hollow_ring_solid(
            bm_welder, Vector((-0.134, 0.0, 0.62)), Vector((1.0, 0.0, 0.0)),
            outer_r=rg + 0.004, inner_r=rg - 0.004, thickness=0.008, segs=16,
            mat_idx=mi["steel_304l"],
        )
    # Panel frontal rehundido (X = +0.620 m): visor digital doble, 4 perillas, interruptor, LEDs, Dinse
    geo.add_beveled_box(
        bm_welder, center=(0.616, 0.0, 0.62), dims=(0.022, 0.46, 0.56),
        bevel_width=0.004, bevel_segments=1, mat_idx=mi["spacex_slate"],
    )
    for dy_d in (-0.10, 0.10):
        # Bisel oscuro exterior + pantalla HMI emisiva visible sin cristal opaco en EEVEE
        geo.add_beveled_box(
            bm_welder, center=(0.627, dy_d, 0.80), dims=(0.010, 0.155, 0.088),
            bevel_width=0.002, bevel_segments=1, mat_idx=mi["cast_iron"],
        )
        geo.add_beveled_box(
            bm_welder, center=(0.632, dy_d, 0.80), dims=(0.008, 0.135, 0.070),
            bevel_width=0.002, bevel_segments=1, mat_idx=mi["hmi_screen"],
        )
    # 4 perillas rotativas moleteadas (24 segmentos para acabado suave en zoom macro)
    for kx, ky, kz in ((0.628, -0.13, 0.65), (0.628, 0.0, 0.65), (0.628, 0.13, 0.65), (0.628, -0.09, 0.53)):
        geo.add_cylinder_between(
            bm_welder, (kx - 0.005, ky, kz), (kx + 0.024, ky, kz),
            r0=0.024, r1=0.020, segs=24, bevel_caps=0.003, mat_idx=mi["cast_iron"],
        )
        geo.add_cylinder_between(
            bm_welder, (kx + 0.022, ky, kz), (kx + 0.028, ky, kz),
            r0=0.015, segs=24, mat_idx=mi["miller_blue"],
        )
    # Interruptor principal rojo + LEDs + placas
    geo.add_beveled_box(
        bm_welder, center=(0.632, 0.11, 0.53), dims=(0.022, 0.036, 0.056),
        bevel_width=0.003, bevel_segments=1, mat_idx=mi["safety_red"],
    )
    geo.add_cylinder_between(
        bm_welder, (0.626, -0.18, 0.87), (0.635, -0.18, 0.87),
        r0=0.010, segs=8, mat_idx=mi["led_green"],
    )
    geo.add_cylinder_between(
        bm_welder, (0.626, -0.14, 0.87), (0.635, -0.14, 0.87),
        r0=0.010, segs=8, mat_idx=mi["led_amber"],
    )
    # Conectores Dinse (+) y (-) + toma 14 pines
    for dy_c in (-0.11, 0.11):
        geo.add_cylinder_between(
            bm_welder, (0.620, dy_c, 0.40), (0.646, dy_c, 0.40),
            r0=0.024, segs=10, bevel_caps=0.003, mat_idx=mi["rubber_tire"],
        )
        geo.add_cylinder_between(
            bm_welder, (0.642, dy_c, 0.40), (0.665, dy_c, 0.40),
            r0=0.014, segs=10, bevel_caps=0.002, mat_idx=mi["brass"],
        )
    geo.add_cylinder_between(
        bm_welder, (0.620, 0.0, 0.40), (0.648, 0.0, 0.40),
        r0=0.020, segs=10, bevel_caps=0.002, mat_idx=mi["galvanized"],
    )
    # Placa de características y advertencia eléctrica
    geo.add_beveled_box(
        bm_welder, center=(0.629, 0.06, 0.88), dims=(0.008, 0.24, 0.045),
        bevel_width=0.001, bevel_segments=1, mat_idx=mi["wll_plate"],
    )
    geo.add_beveled_box(
        bm_welder, center=(0.629, 0.0, 0.34), dims=(0.008, 0.26, 0.045),
        bevel_width=0.001, bevel_segments=1, mat_idx=mi["safety_sign"],
    )

    geo.finish_bmesh_to_object(
        "MCH_13_Welder_PowerSource",
        bm_welder,
        mat_list,
        coll,
        parent=root,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
        sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 3. DOBLE BOTELLA DE GAS Ar / He, REGULADORES, FLUJÓMETROS Y MANGUERAS
    # ==========================================================================
    bm_gas = bmesh.new()
    _add_gas_cylinder(
        bm_gas, cx=-0.440, cy=0.145, z_base=0.275, radius=0.115, segs=lod.cyl_segs,
        mat_body=mi["gas_argon"], mat_neck=mi["steel_304l"], mat_brass=mi["brass"],
        mat_glass=mi["cab_glass"], mat_dial=mi["wll_plate"], mat_red=mi["safety_red"],
        small_segs=lod.small_cyl_segs,
    )
    _add_gas_cylinder(
        bm_gas, cx=-0.440, cy=-0.145, z_base=0.275, radius=0.115, segs=lod.cyl_segs,
        mat_body=mi["gas_helium"], mat_neck=mi["steel_304l"], mat_brass=mi["brass"],
        mat_glass=mi["cab_glass"], mat_dial=mi["wll_plate"], mat_red=mi["safety_red"],
        small_segs=lod.small_cyl_segs,
    )
    # 2 mangueras trenzadas de gas desde los reguladores hasta el colector trasero de la fuente
    for cy_b in (-0.145, 0.145):
        geo.add_catenary_hose(
            bm_gas,
            (-0.332, cy_b, 1.50),
            (-0.125, cy_b * 0.7, 0.78),
            sag=0.12,
            radius=0.008,
            segs_length=lod.hose_len_segs,
            segs_radial=lod.hose_rad_segs,
            add_fittings=True,
            fitting_radius=0.013,
            fitting_len=0.032,
            mat_hose_idx=mi["steel_304l"],
            mat_fitting_idx=mi["brass"],
        )

    geo.finish_bmesh_to_object(
        "MCH_13_GasCylinders_Assembly",
        bm_gas,
        mat_list,
        coll,
        parent=root,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
        sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 4. RUEDAS DELANTERAS GIRATORIAS (CTRL_Wheels_Front) Y TRASERAS (CTRL_Wheels_Rear)
    # ==========================================================================
    front_pivot = (0.560, 0.0, 0.210)
    ctrl_front = geo.create_ctrl_empty(
        "CTRL_Wheels_Front",
        location=front_pivot,
        coll=coll,
        parent=root,
        display_type="ARROWS",
        size=0.25,
    )
    con_fr = ctrl_front.constraints.new(type="LIMIT_ROTATION")
    con_fr.owner_space = "LOCAL"
    con_fr.use_limit_z = True
    con_fr.min_z = math.radians(-180.0)
    con_fr.max_z = math.radians(180.0)

    # Cada caster pivota sobre su propio pivote vertical (kingpin) en (0.560, ±0.310, 0.210) bajo root,
    # siguiendo el giro Z de CTRL_Wheels_Front mediante COPY_ROTATION local sin orbitar el eje central.
    for cname, cy in (("CTRL_Caster_FL", -0.310), ("CTRL_Caster_FR", 0.310)):
        c_empty = geo.create_ctrl_empty(
            cname, location=(front_pivot[0], cy, front_pivot[2]), coll=coll, parent=root,
            display_type="PLAIN_AXES", size=0.14,
        )
        con_cr = c_empty.constraints.new(type="COPY_ROTATION")
        con_cr.target = ctrl_front
        con_cr.use_x = False
        con_cr.use_y = False
        con_cr.use_z = True
        con_cr.target_space = "LOCAL"
        con_cr.owner_space = "LOCAL"
        bm_c = bmesh.new()
        _build_caster_bmesh(bm_c, mi, lod)
        _offset_bm(bm_c, (0.0, 0.0, -front_pivot[2]))
        geo.finish_bmesh_to_object(
            f"MCH_13_{cname}_Mesh", bm_c, mat_list, coll, parent=c_empty,
            uv_mode="BOX", uv_scale=UV_SCALE, sharp_angle_deg=35.0,
        )

    rear_pivot = (-0.480, 0.0, 0.125)
    ctrl_rear = geo.create_ctrl_empty(
        "CTRL_Wheels_Rear",
        location=rear_pivot,
        coll=coll,
        parent=root,
        display_type="ARROWS",
        size=0.25,
    )
    con_rr = ctrl_rear.constraints.new(type="LIMIT_ROTATION")
    con_rr.owner_space = "LOCAL"
    con_rr.use_limit_y = True
    con_rr.min_y = math.radians(-360.0)
    con_rr.max_y = math.radians(360.0)

    bm_rear = bmesh.new()
    # Eje rígido trasero (Y = -0.455 .. +0.455) + 2 ruedas Ø 0.250 m + tapas hasta Y = ±0.475 m (0.950 m)
    geo.add_cylinder_between(
        bm_rear, (rear_pivot[0], -0.455, rear_pivot[2]), (rear_pivot[0], 0.455, rear_pivot[2]),
        r0=0.016, segs=12, mat_idx=mi["steel_304l"],
    )
    rear_r = 0.125 if lod.tread_lugs > 0 else (0.125 / 0.96)
    for sy in (-1.0, 1.0):
        geo.add_wheel_tire_assembly(
            bm_rear,
            center=(rear_pivot[0], sy * 0.435, rear_pivot[2]),
            axis=(0.0, 1.0, 0.0),
            outer_radius=rear_r,
            width=0.064,
            rim_radius_ratio=0.58,
            tread_lugs=lod.tread_lugs,
            segs=lod.cyl_segs,
            mat_tire_idx=mi["rubber_tire"],
            mat_rim_idx=mi["cast_iron"],
            mat_bolt_idx=mi["steel_304l"],
        )
        # Tapa cuboje exterior tocando exactamente Y = ±0.475 m (depth_y = 0.950 m)
        geo.add_cylinder_between(
            bm_rear,
            (rear_pivot[0], sy * 0.460, rear_pivot[2]),
            (rear_pivot[0], sy * 0.475, rear_pivot[2]),
            r0=0.036, segs=12, bevel_caps=0.003, mat_idx=mi["galvanized"],
        )

    _offset_bm(bm_rear, (-rear_pivot[0], -rear_pivot[1], -rear_pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_13_Rear_Axle_Wheels", bm_rear, mat_list, coll, parent=ctrl_rear,
        uv_mode="BOX", uv_scale=UV_SCALE, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 5. DEVANADOR DE HILO GIRATORIO (CTRL_BoomWireFeeder_Swing, Z_max = 1.650 m)
    # ==========================================================================
    boom_pivot = (0.040, 0.0, 1.420)
    ctrl_boom = geo.create_ctrl_empty(
        "CTRL_BoomWireFeeder_Swing",
        location=boom_pivot,
        coll=coll,
        parent=root,
        display_type="ARROWS",
        size=0.30,
    )
    con_bm = ctrl_boom.constraints.new(type="LIMIT_ROTATION")
    con_bm.owner_space = "LOCAL"
    con_bm.use_limit_z = True
    con_bm.min_z = math.radians(-110.0)
    con_bm.max_z = math.radians(110.0)

    bm_boom = bmesh.new()
    # Collarín giratorio + brazo pluma voladizo + refuerzo superior coronando en Z_world = 1.650 m
    geo.add_cylinder_between(
        bm_boom, (0.040, 0.0, 1.38), (0.040, 0.0, 1.49),
        r0=0.048, segs=lod.cyl_segs, bevel_caps=0.004, mat_idx=mi["cast_iron"],
    )
    geo.add_structural_beam(
        bm_boom, (0.040, 0.0, 1.46), (0.600, 0.0, 1.46),
        profile="RHS", height=0.055, width=0.055, web_t=0.005,
        bevel_width=0.0, mat_idx=mi["caution_yellow"],
    )
    # Argolla superior de pluma (Z_world = 1.650 m exacto!)
    geo.add_cylinder_between(
        bm_boom, (0.040, 0.0, 1.49), (0.040, 0.0, 1.650),
        r0=0.026, r1=0.018, segs=12, bevel_caps=0.003, mat_idx=mi["safety_red"],
    )
    geo.add_cylinder_between(
        bm_boom, (0.040, 0.0, 1.60), (0.48, 0.0, 1.48),
        r0=0.012, segs=8, mat_idx=mi["structural_steel"],
    )

    # Caja devanadora con compartimento rehundido real para bobina 304L (X = 0.24..0.58, Y = ±0.115, Z = 1.20..1.45)
    # Mitad +Y cerrada (electrónica y motorreductor)
    geo.add_beveled_box(
        bm_boom, center=(0.41, 0.052, 1.325), dims=(0.34, 0.126, 0.25),
        bevel_width=0.008, bevel_segments=lod.bevel_segs, mat_idx=mi["miller_blue"],
    )
    # Bandeja inferior, techo, pared trasera y frontal formando hueco real en -Y (Y = -0.115 .. -0.011)
    geo.add_beveled_box(
        bm_boom, center=(0.41, -0.063, 1.210), dims=(0.34, 0.104, 0.020),
        bevel_width=0.004, bevel_segments=1, mat_idx=mi["miller_blue"],
    )
    geo.add_beveled_box(
        bm_boom, center=(0.41, -0.063, 1.440), dims=(0.34, 0.104, 0.020),
        bevel_width=0.004, bevel_segments=1, mat_idx=mi["miller_blue"],
    )
    geo.add_beveled_box(
        bm_boom, center=(0.250, -0.063, 1.325), dims=(0.020, 0.104, 0.210),
        bevel_width=0.004, bevel_segments=1, mat_idx=mi["miller_blue"],
    )
    geo.add_beveled_box(
        bm_boom, center=(0.555, -0.063, 1.325), dims=(0.050, 0.104, 0.210),
        bevel_width=0.004, bevel_segments=1, mat_idx=mi["miller_blue"],
    )
    # Marco biselado de ventana abierta en -Y (X = 0.26..0.53, Z = 1.22..1.43, Y = -0.115..-0.107)
    for b_c, b_d in (
        ((0.395, -0.111, 1.422), (0.28, 0.008, 0.016)),
        ((0.395, -0.111, 1.228), (0.28, 0.008, 0.016)),
        ((0.268, -0.111, 1.325), (0.016, 0.008, 0.194)),
        ((0.522, -0.111, 1.325), (0.016, 0.008, 0.194)),
    ):
        geo.add_beveled_box(
            bm_boom, center=b_c, dims=b_d,
            bevel_width=0.002, bevel_segments=1, mat_idx=mi["cast_iron"],
        )
    # Carrete 304L Ø 0.176 m y eje de latón alojados completamente dentro del compartimento (Y = -0.100 .. -0.022)
    geo.add_cylinder_between(
        bm_boom, (0.365, -0.100, 1.325), (0.365, -0.022, 1.325),
        r0=0.088, segs=lod.cyl_segs, bevel_caps=0.004, mat_idx=mi["steel_304l"],
    )
    geo.add_cylinder_between(
        bm_boom, (0.365, -0.106, 1.325), (0.365, -0.096, 1.325),
        r0=0.028, segs=12, bevel_caps=0.002, mat_idx=mi["brass"],
    )
    # Rodillos de tracción de hilo alojados dentro de la ventana delante del carrete
    for rz in (1.295, 1.355):
        geo.add_cylinder_between(
            bm_boom, (0.488, -0.092, rz), (0.488, -0.026, rz),
            r0=0.016, segs=12, mat_idx=mi["brass"],
        )
    # Pantalla frontal de velocidad de hilo + conector Euro de antorcha
    geo.add_beveled_box(
        bm_boom, center=(0.582, 0.0, 1.37), dims=(0.012, 0.14, 0.065),
        bevel_width=0.002, bevel_segments=1, mat_idx=mi["hmi_screen"],
    )
    geo.add_cylinder_between(
        bm_boom, (0.580, 0.0, 1.27), (0.630, 0.0, 1.27),
        r0=0.020, segs=10, bevel_caps=0.003, mat_idx=mi["brass"],
    )
    # Manguera umbilical corta desde base de pluma a devanador
    geo.add_catenary_hose(
        bm_boom,
        (0.08, -0.06, 1.36),
        (0.24, -0.06, 1.30),
        sag=0.04,
        radius=0.015,
        segs_length=lod.hose_len_segs,
        segs_radial=lod.hose_rad_segs,
        mat_hose_idx=mi["rubber_hose"],
        mat_fitting_idx=mi["brass"],
    )

    _offset_bm(bm_boom, (-boom_pivot[0], -boom_pivot[1], -boom_pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_13_BoomWireFeeder_Assembly", bm_boom, mat_list, coll, parent=ctrl_boom,
        uv_mode="BOX", uv_scale=UV_SCALE, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 6. ANTORCHA TIG/MIG (CTRL_Torch_Handle) + LÁTIGO ESTACIONARIO ENROLLADO
    # ==========================================================================
    # Conector Euro y latiguillo enrollado estacionarios bajo root (despejados de PowerSource y ganchos +Y)
    bm_whip = bmesh.new()
    geo.add_cylinder_between(
        bm_whip, (0.668, 0.11, 0.40), (0.692, 0.11, 0.40),
        r0=0.016, r1=0.012, segs=10, bevel_caps=0.002, mat_idx=mi["brass"],
    )
    _add_tube_polyline(
        bm_whip,
        [
            (0.690, 0.11, 0.40),
            (0.715, 0.22, 0.42),
            (0.665, 0.33, 0.50),
            (0.42, 0.36, 0.64),
            (0.26, 0.36, 0.686),
            (0.22, 0.36, 0.686),
            (-0.02, 0.36, 0.686),
            (-0.06, 0.36, 0.686),
            (-0.12, 0.35, 0.54),
            (0.10, 0.34, 0.48),
            (0.34, 0.34, 0.60),
            (0.48, 0.33, 0.78),
            (0.504, 0.325, 0.844),
        ],
        radius=0.009,
        segs_radial=lod.hose_rad_segs,
        mat_idx=mi["rubber_hose"],
    )
    geo.finish_bmesh_to_object(
        "MCH_13_Torch_Whip_Stationary", bm_whip, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=UV_SCALE, sharp_angle_deg=35.0,
    )

    torch_pivot = (0.580, 0.325, 0.920)
    ctrl_torch = geo.create_ctrl_empty(
        "CTRL_Torch_Handle",
        location=torch_pivot,
        coll=coll,
        parent=root,
        display_type="ARROWS",
        size=0.20,
    )
    con_th = ctrl_torch.constraints.new(type="LIMIT_ROTATION")
    con_th.owner_space = "LOCAL"
    con_th.use_limit_y = True
    con_th.min_y = math.radians(-45.0)
    con_th.max_y = math.radians(45.0)

    bm_torch = bmesh.new()
    # Mango ergonómico de antorcha + gatillo rojo + cuello de cisne de cobre + tobera (despejado en Y=0.325)
    geo.add_cylinder_between(
        bm_torch, (0.52, 0.325, 0.86), (0.62, 0.325, 0.96),
        r0=0.020, r1=0.024, segs=lod.small_cyl_segs, bevel_caps=0.003, mat_idx=mi["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_torch, center=(0.58, 0.325, 0.90), dims=(0.032, 0.014, 0.018),
        bevel_width=0.002, bevel_segments=1, mat_idx=mi["safety_red"],
    )
    geo.add_cylinder_between(
        bm_torch, (0.62, 0.325, 0.96), (0.67, 0.325, 1.01),
        r0=0.011, segs=8, mat_idx=mi["copper"],
    )
    geo.add_cylinder_between(
        bm_torch, (0.67, 0.325, 1.01), (0.71, 0.325, 1.00),
        r0=0.014, r1=0.009, segs=10, bevel_caps=0.002, mat_idx=mi["brass"],
    )

    _offset_bm(bm_torch, (-torch_pivot[0], -torch_pivot[1], -torch_pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_13_Torch_And_Whip", bm_torch, mat_list, coll, parent=ctrl_torch,
        uv_mode="BOX", uv_scale=UV_SCALE, sharp_angle_deg=35.0,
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
