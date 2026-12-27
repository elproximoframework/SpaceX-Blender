#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_24_raptor_transport_rack.py
=====================================
Generador paramétrico 100% original (Python/BMesh) en Blender 5.1.2 para
`MCH_24_raptor_transport_rack` (Bastidor modular tubular de transporte de
motores Raptor 3 SL y RVac, familia W5).

Especificaciones clave:
  - Envolvente nominal: 2.70 m (X) x 2.70 m (Y) x 2.60 m (Z), base Z = 0.000 m.
  - Luz libre interna: 2.42 m (>= 2.38 m) para paso de Raptor 3 RVac (Ø 2.35 m)
    y Raptor 3 SL (Ø 1.30 m), plano de transferencia MCH_23 en Z = 1.55 m.
  - Rig: `CTRL_Empty` (`CTRL_UpperRetentionFrame_Open`,
    `CTRL_SL_RVac_AdapterRing`, `CTRL_SL_AdapterArm_1..4`,
    `CTRL_ToggleClamps_Lock`).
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
from mathutils import Vector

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

ASSET_ID = "MCH_24_raptor_transport_rack"
FAMILY = "W5"
UV_SCALE = 0.5


@dataclass(frozen=True)
class LODParams:
    profile: str
    cyl_segs: int
    small_segs: int
    ring_segs: int
    bevel_segs: int
    bolt_ring_count: int
    coil_turns: int
    coil_segs: int


def _get_lod(profile: str) -> LODParams:
    if profile.upper() == "WEBGL":
        return LODParams(
            profile="WEBGL",
            cyl_segs=12,
            small_segs=8,
            ring_segs=28,
            bevel_segs=1,
            bolt_ring_count=4,
            coil_turns=4,
            coil_segs=6,
        )
    return LODParams(
        profile="CINEMA",
        cyl_segs=20,
        small_segs=12,
        ring_segs=48,
        bevel_segs=2,
        bolt_ring_count=6,
        coil_turns=5,
        coil_segs=8,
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
    keys = [
        "spacex_white",
        "spacex_slate",
        "structural_steel",
        "steel_304l",
        "cast_iron",
        "galvanized",
        "chrome_rod",
        "brass",
        "wire_rope",
        "rubber_tire",
        "foam_dark",
        "caution_yellow",
        "jlg_orange",
        "genie_blue",
        "safety_red",
        "hazard_stripes",
        "safety_sign",
        "wll_plate",
        "hmi_screen",
    ]
    return [base[k] for k in keys], {k: i for i, k in enumerate(keys)}


def _add_wedge_gusset(
    bm: bmesh.types.BMesh,
    p_corner: Tuple[float, float, float],
    dx: float,
    dy: float,
    dz: float,
    thick: float,
    axis_plane: str,
    mat_idx: int,
) -> None:
    """Cartela triangular estanca soldada en nudos estructurales."""
    cx, cy, cz = p_corner
    ht = 0.5 * thick
    if axis_plane == "XZ":
        p0 = Vector((cx, cy - ht, cz))
        p1 = Vector((cx + dx, cy - ht, cz))
        p2 = Vector((cx, cy - ht, cz + dz))
        q0 = Vector((cx, cy + ht, cz))
        q1 = Vector((cx + dx, cy + ht, cz))
        q2 = Vector((cx, cy + ht, cz + dz))
    else:
        p0 = Vector((cx - ht, cy, cz))
        p1 = Vector((cx - ht, cy + dy, cz))
        p2 = Vector((cx - ht, cy, cz + dz))
        q0 = Vector((cx + ht, cy, cz))
        q1 = Vector((cx + ht, cy + dy, cz))
        q2 = Vector((cx + ht, cy, cz + dz))

    vs = [bm.verts.new(p) for p in (p0, p1, p2, q0, q1, q2)]
    faces = [
        bm.faces.new((vs[0], vs[1], vs[2])),
        bm.faces.new((vs[5], vs[4], vs[3])),
        bm.faces.new((vs[0], vs[3], vs[4], vs[1])),
        bm.faces.new((vs[1], vs[4], vs[5], vs[2])),
        bm.faces.new((vs[2], vs[5], vs[3], vs[0])),
    ]
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx


def _add_curved_arc_block(
    bm: bmesh.types.BMesh,
    center_xy: Tuple[float, float],
    z_bot: float,
    z_top: float,
    r_in: float,
    r_out: float,
    ang0_deg: float,
    ang1_deg: float,
    segs: int,
    mat_idx: int,
) -> None:
    """Bloque de arco anular cerrado para zapatas o segmentos de cuna."""
    cx, cy = center_xy
    n = max(3, segs)
    is_closed = abs(ang1_deg - ang0_deg) >= 360.0 - 1e-4
    n_pts = n if is_closed else n + 1
    ib, it, ob, ot = [], [], [], []
    for i in range(n_pts):
        frac = (i / n)
        a = math.radians(ang0_deg + (ang1_deg - ang0_deg) * frac)
        ca, sa = math.cos(a), math.sin(a)
        ib.append(bm.verts.new((cx + r_in * ca, cy + r_in * sa, z_bot)))
        it.append(bm.verts.new((cx + r_in * ca, cy + r_in * sa, z_top)))
        ob.append(bm.verts.new((cx + r_out * ca, cy + r_out * sa, z_bot)))
        ot.append(bm.verts.new((cx + r_out * ca, cy + r_out * sa, z_top)))

    faces: List[bmesh.types.BMFace] = []
    for i in range(n):
        j = (i + 1) % n if is_closed else i + 1
        faces.append(bm.faces.new((ob[i], ob[j], ot[j], ot[i])))
        faces.append(bm.faces.new((ib[j], ib[i], it[i], it[j])))
        faces.append(bm.faces.new((ot[i], ot[j], it[j], it[i])))
        faces.append(bm.faces.new((ob[j], ob[i], ib[i], ib[j])))
    if not is_closed:
        faces.append(bm.faces.new((ib[0], ob[0], ot[0], it[0])))
        faces.append(bm.faces.new((ob[n], ib[n], it[n], ot[n])))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx


def _add_wire_rope_isolator(
    bm: bmesh.types.BMesh,
    center: Tuple[float, float, float],
    axis: Tuple[float, float, float],
    lod: LODParams,
    mi: Dict[str, int],
    half_span: float = 0.072,
    plate_r: float = 0.052,
) -> None:
    """Aislador helicoidal de cable de acero entre placas galvanizadas y elastómero."""
    c = Vector(center)
    u, v, w = geo._ortho_basis(Vector(axis))
    plate_t = 0.016
    core_half = max(0.024, half_span - plate_t)
    # Dos placas extremo galvanizadas + núcleo elastómero
    for sgn in (-1.0, 1.0):
        p0 = c + w * (sgn * core_half)
        p1 = c + w * (sgn * half_span)
        geo.add_cylinder_between(
            bm, tuple(p0), tuple(p1), r0=plate_r, segs=lod.small_segs,
            bevel_caps=0.002, mat_idx=mi["galvanized"],
        )
    geo.add_cylinder_between(
        bm, tuple(c - w * core_half), tuple(c + w * core_half), r0=0.026,
        segs=lod.small_segs, mat_idx=mi["rubber_tire"],
    )
    # Espiras de cable de acero alrededor del núcleo
    n_pts = lod.coil_turns * lod.coil_segs
    prev_p = None
    for i in range(n_pts + 1):
        t = i / n_pts
        ang = 2.0 * math.pi * lod.coil_turns * t
        r_coil = 0.042 + 0.005 * math.sin(math.pi * t)
        pt = c + w * ((t - 0.5) * (2.0 * core_half - 0.002)) + (u * math.cos(ang) + v * math.sin(ang)) * r_coil
        if prev_p is not None:
            geo.add_cylinder_between(
                bm, tuple(prev_p), tuple(pt), r0=0.0065, segs=6, mat_idx=mi["wire_rope"],
            )
        prev_p = pt


def _build_base_skid_and_fork_pockets(
    bm: bmesh.types.BMesh,
    lod: LODParams,
    mi: Dict[str, int],
) -> None:
    """Patín base HSS 140x140, apoyos en Z=0, bolsillos de carretilla y cuna inferior."""
    # 4 almohadillas antivibratorias en esquinas (exactamente Z = 0.000..0.025 m, extremos ±1.35 m)
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            cx, cy = sx * 1.23, sy * 1.23
            geo.add_beveled_box(
                bm, center=(cx, cy, 0.0125), dims=(0.24, 0.24, 0.025),
                bevel_width=0.004, bevel_segments=1, mat_idx=mi["rubber_tire"],
            )
            geo.add_beveled_box(
                bm, center=(cx, cy, 0.035), dims=(0.22, 0.22, 0.020),
                bevel_width=0.004, bevel_segments=1, mat_idx=mi["structural_steel"],
            )
            for bx in (-0.075, 0.075):
                for by in (-0.075, 0.075):
                    geo.add_hex_bolt(
                        bm, (cx + bx, cy + by, 0.045), normal=(0.0, 0.0, 1.0),
                        bolt_radius=0.010, head_height=0.010, with_washer=True,
                        mat_idx=mi["galvanized"],
                    )

    # Largueros perimetrales base HSS 140x140 (Z = 0.045..0.185, centro Z = 0.115)
    for sy in (-1.28, 1.28):
        geo.add_structural_beam(
            bm, (-1.35, sy, 0.115), (1.35, sy, 0.115), profile="RHS",
            height=0.14, width=0.14, web_t=0.012, bevel_width=0.003,
            mat_idx=mi["spacex_white"],
        )
    for sx in (-1.28, 1.28):
        geo.add_structural_beam(
            bm, (sx, -1.21, 0.115), (sx, 1.21, 0.115), profile="RHS",
            height=0.14, width=0.14, web_t=0.012, bevel_width=0.003,
            mat_idx=mi["spacex_white"],
        )

    # Travesaños transversales y canales de horquilla (Y = ±0.60 m, luz 240x100 mm)
    for fy in (-0.60, 0.60):
        # Canal superior, inferior y flancos de bolsillo (Z = 0.06..0.20 m)
        geo.add_beveled_box(
            bm, center=(0.0, fy, 0.192), dims=(2.68, 0.28, 0.022),
            bevel_width=0.003, bevel_segments=1, mat_idx=mi["spacex_slate"],
        )
        geo.add_beveled_box(
            bm, center=(0.0, fy, 0.068), dims=(2.68, 0.28, 0.022),
            bevel_width=0.003, bevel_segments=1, mat_idx=mi["spacex_slate"],
        )
        for dy in (-0.13, 0.13):
            geo.add_beveled_box(
                bm, center=(0.0, fy + dy, 0.130), dims=(2.68, 0.020, 0.104),
                bevel_width=0.002, bevel_segments=1, mat_idx=mi["spacex_slate"],
            )
        # Paragolpes de peligro en entradas ±X de bolsillo
        for sx in (-1.0, 1.0):
            for dy in (-0.155, 0.155):
                geo.add_beveled_box(
                    bm, center=(sx * 1.32, fy + dy, 0.130), dims=(0.045, 0.030, 0.145),
                    bevel_width=0.004, bevel_segments=1, mat_idx=mi["hazard_stripes"],
                )

    # Anillo inferior de cuna de tobera y travesaños cruzados (Z = 0.20..0.30 m)
    for ang_d in (0.0, 45.0, 90.0, 135.0):
        a = math.radians(ang_d)
        ca, sa = math.cos(a), math.sin(a)
        geo.add_structural_beam(
            bm, (-1.20 * ca, -1.20 * sa, 0.22), (1.20 * ca, 1.20 * sa, 0.22),
            profile="I", height=0.10, width=0.08, web_t=0.010, flange_t=0.012,
            bevel_width=0.002, mat_idx=mi["structural_steel"],
        )

    # Bandeja central anti-FOD en acero 304L (Ø 1.48 m) + 8 zapatas para RVac (R=1.175) y SL (R=0.65)
    geo.add_cylinder_between(
        bm, (0.0, 0.0, 0.268), (0.0, 0.0, 0.284), r0=0.76, segs=lod.ring_segs,
        bevel_caps=0.003, mat_idx=mi["steel_304l"],
    )
    geo._add_hollow_ring_solid(
        bm, Vector((0.0, 0.0, 0.285)), Vector((0.0, 0.0, 1.0)),
        outer_r=1.22, inner_r=1.10, thickness=0.036, segs=lod.ring_segs,
        mat_idx=mi["spacex_slate"],
    )
    for k in range(8):
        ang = math.radians(22.5 + 45.0 * k)
        ca, sa = math.cos(ang), math.sin(ang)
        # Calzo RVac (R = 1.16 m)
        geo.add_beveled_box(
            bm, center=(1.16 * ca, 1.16 * sa, 0.318), dims=(0.14, 0.22, 0.040),
            rot_euler=(0.0, 0.0, ang), bevel_width=0.005, bevel_segments=1,
            mat_idx=mi["foam_dark"],
        )
        # Calzo SL (R = 0.65 m)
        if k % 2 == 0:
            geo.add_beveled_box(
                bm, center=(0.65 * ca, 0.65 * sa, 0.305), dims=(0.12, 0.18, 0.042),
                rot_euler=(0.0, 0.0, ang), bevel_width=0.005, bevel_segments=1,
                mat_idx=mi["foam_dark"],
            )


def _build_tubular_cage_and_padeyes(
    bm: bmesh.types.BMesh,
    lod: LODParams,
    mi: Dict[str, int],
) -> None:
    """4 pilares HSS con cartelas, tornapuntas, largueros y 4 cáncamos + grilletes (Z_max=2.60)."""
    corners = [(-1.28, -1.28), (1.28, -1.28), (1.28, 1.28), (-1.28, 1.28)]
    for cx, cy in corners:
        sx = 1.0 if cx > 0 else -1.0
        sy = 1.0 if cy > 0 else -1.0
        # Columna vertical HSS 140x140 (Z = 0.185..2.460)
        geo.add_structural_beam(
            bm, (cx, cy, 0.185), (cx, cy, 2.460), profile="RHS",
            height=0.14, width=0.14, web_t=0.012, bevel_width=0.003,
            mat_idx=mi["spacex_white"],
        )
        # Placa tapa superior de columna (Z = 2.455..2.475)
        geo.add_beveled_box(
            bm, center=(cx, cy, 2.465), dims=(0.15, 0.15, 0.020),
            bevel_width=0.003, bevel_segments=1, mat_idx=mi["structural_steel"],
        )
        # Tornapuntas diagonales en base
        geo.add_structural_beam(
            bm, (cx, cy - sy * 0.52, 0.185), (cx, cy - sy * 0.06, 0.68),
            profile="RHS", height=0.08, width=0.08, web_t=0.008, bevel_width=0.002,
            mat_idx=mi["spacex_white"],
        )
        geo.add_structural_beam(
            bm, (cx - sx * 0.52, cy, 0.185), (cx - sx * 0.06, cy, 0.68),
            profile="RHS", height=0.08, width=0.08, web_t=0.008, bevel_width=0.002,
            mat_idx=mi["spacex_white"],
        )
        # Cartelas triangulares + 4 pernos M16 en base
        _add_wedge_gusset(
            bm, (cx - sx * 0.07, cy, 0.185), -sx * 0.22, 0.0, 0.24, 0.016, "XZ", mi["structural_steel"]
        )
        _add_wedge_gusset(
            bm, (cx, cy - sy * 0.07, 0.185), 0.0, -sy * 0.22, 0.24, 0.016, "YZ", mi["structural_steel"]
        )
        for bz in (0.24, 0.34):
            geo.add_hex_bolt(
                bm, (cx - sx * 0.14, cy, bz), normal=(0.0, sy, 0.0),
                bolt_radius=0.011, head_height=0.010, with_washer=True, mat_idx=mi["galvanized"],
            )
            geo.add_hex_bolt(
                bm, (cx, cy - sy * 0.14, bz), normal=(sx, 0.0, 0.0),
                bolt_radius=0.011, head_height=0.010, with_washer=True, mat_idx=mi["galvanized"],
            )

        # Orejeta superior de izado (Z = 2.475..2.565) + grillete tipo lira (corona exacta Z = 2.600)
        geo.add_beveled_box(
            bm, center=(cx, cy, 2.520), dims=(0.045, 0.11, 0.090),
            bevel_width=0.006, bevel_segments=1, mat_idx=mi["structural_steel"],
        )
        # Pasador rojo del grillete en Z = 2.535
        geo.add_cylinder_between(
            bm, (cx - 0.055, cy, 2.535), (cx + 0.055, cy, 2.535),
            r0=0.014, segs=lod.small_segs, bevel_caps=0.002, mat_idx=mi["safety_red"],
        )
        # Arco en U del grillete hasta Z = 2.600 m exacto
        arc_pts = [
            (cx, cy - 0.042, 2.535),
            (cx, cy - 0.048, 2.568),
            (cx, cy - 0.026, 2.589),
            (cx, cy, 2.589),
            (cx, cy + 0.026, 2.589),
            (cx, cy + 0.048, 2.568),
            (cx, cy + 0.042, 2.535),
        ]
        for i in range(len(arc_pts) - 1):
            geo.add_cylinder_between(
                bm, arc_pts[i], arc_pts[i + 1], r0=0.011, segs=lod.small_segs,
                mat_idx=mi["galvanized"],
            )

    # Largueros intermedios en Z = 1.52 m (-X) y Z = 1.42 m (±Y) (3 lados fijos; +X abierto)
    geo.add_structural_beam(
        bm, (-1.29, -1.21, 1.52), (-1.29, 1.21, 1.52), profile="RHS",
        height=0.08, width=0.08, web_t=0.008, bevel_width=0.002, mat_idx=mi["spacex_white"],
    )
    for sy in (-1.29, 1.29):
        geo.add_structural_beam(
            bm, (-1.21, sy, 1.42), (1.21, sy, 1.42), profile="RHS",
            height=0.08, width=0.08, web_t=0.008, bevel_width=0.002, mat_idx=mi["spacex_white"],
        )
    # Larguero superior fijo en -X (Z = 2.38 m, soporte de bisagras) + orejetas de bisagra
    geo.add_structural_beam(
        bm, (-1.28, -1.21, 2.38), (-1.28, 1.21, 2.38), profile="RHS",
        height=0.10, width=0.10, web_t=0.010, bevel_width=0.002, mat_idx=mi["spacex_white"],
    )
    for sy in (-0.85, 0.85):
        for dy in (-0.052, 0.052):
            geo.add_beveled_box(
                bm, center=(-1.26, sy + dy, 2.475), dims=(0.070, 0.014, 0.090),
                bevel_width=0.002, bevel_segments=1, mat_idx=mi["structural_steel"],
            )
    # Receptores de pasador superior en columnas +X y receptores del cierre frontal +X
    for sy in (-1.0, 1.0):
        geo.add_beveled_box(
            bm, center=(1.185, sy * 1.215, 2.455), dims=(0.080, 0.040, 0.042),
            bevel_width=0.003, bevel_segments=1, mat_idx=mi["structural_steel"],
        )
        geo.add_beveled_box(
            bm, center=(1.280, sy * 1.225, 1.490), dims=(0.090, 0.040, 0.032),
            bevel_width=0.003, bevel_segments=1, mat_idx=mi["structural_steel"],
        )
        geo.add_beveled_box(
            bm, center=(1.228, sy * 1.225, 1.550), dims=(0.020, 0.040, 0.110),
            bevel_width=0.002, bevel_segments=1, mat_idx=mi["structural_steel"],
        )


def _build_shock_mounts(
    bm: bmesh.types.BMesh,
    lod: LODParams,
    mi: Dict[str, int],
) -> None:
    """8 aisladores helicoidales anclados con cartelas entre la jaula y el anillo / cuna."""
    # 4 aisladores superiores en Z = 1.55 m (cara interna a R = 1.227 m, 2 mm libre fuera del anillo R = 1.225 m)
    ang_x = math.atan2(0.55, 1.095)
    for sy in (-1.0, 1.0):
        a = sy * ang_x
        ca, sa = math.cos(a), math.sin(a)
        _add_wire_rope_isolator(
            bm, (-1.295 * ca, 1.295 * sa, 1.55), (-ca, sa, 0.0),
            lod, mi, half_span=0.068, plate_r=0.048,
        )
        # Cartela soldada desde larguero -X (X = -1.25) hasta placa exterior del aislador
        geo.add_beveled_box(
            bm, center=(-1.234, sy * 0.612, 1.55), dims=(0.048, 0.095, 0.095),
            bevel_width=0.003, bevel_segments=1, mat_idx=mi["structural_steel"],
        )
    for sy in (-1.0, 1.0):
        _add_wire_rope_isolator(
            bm, (0.0, sy * 1.280, 1.55), (0.0, sy, 0.0),
            lod, mi, half_span=0.053, plate_r=0.046,
        )
        # Pedestal soldado desde larguero ±Y (Z = 1.46) hasta placa exterior (|Y| = 1.333)
        geo.add_beveled_box(
            bm, center=(0.0, sy * 1.340, 1.525), dims=(0.110, 0.020, 0.130),
            bevel_width=0.003, bevel_segments=1, mat_idx=mi["structural_steel"],
        )
        geo.add_beveled_box(
            bm, center=(0.0, sy * 1.305, 1.472), dims=(0.110, 0.090, 0.026),
            bevel_width=0.003, bevel_segments=1, mat_idx=mi["structural_steel"],
        )

    # 4 aisladores inferiores en Z = 0.265 m sobre ménsulas soldadas a largueros/bolsillos y cuna R = 1.22 m
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            _add_wire_rope_isolator(
                bm, (sx * 1.140, sy * 0.60, 0.265), (sx, 0.0, 0.0),
                lod, mi, half_span=0.070, plate_r=0.048,
            )
            # Ménsula exterior soldada sobre bolsillo (Z = 0.203) y larguero base (X = ±1.28)
            geo.add_beveled_box(
                bm, center=(sx * 1.245, sy * 0.60, 0.245), dims=(0.072, 0.115, 0.125),
                bevel_width=0.003, bevel_segments=1, mat_idx=mi["structural_steel"],
            )
            # Lengüeta radial interior soldada al anillo inferior (|X| = 1.062 en Y = ±0.60)
            geo.add_beveled_box(
                bm, center=(sx * 1.055, sy * 0.60, 0.285), dims=(0.032, 0.105, 0.070),
                bevel_width=0.003, bevel_segments=1, mat_idx=mi["structural_steel"],
            )


def _build_upper_retention_frame(
    lod: LODParams,
    mi: Dict[str, int],
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    ctrl_upper: bpy.types.Object,
) -> None:
    """Marco superior abatible (Z = 2.43..2.54 m) con bisagras, tensores y collarín acolchado."""
    pivot = (-1.26, 0.0, 2.495)
    bm = bmesh.new()

    # Bisagras en -X (Y = ±0.85, casquillo y muñones cortos con holgura >= 3 mm frente a orejetas ±0.052)
    for sy in (-0.85, 0.85):
        geo.add_cylinder_between(
            bm, (-1.26, sy - 0.036, 2.495), (-1.26, sy + 0.036, 2.495),
            r0=0.026, segs=lod.small_segs, bevel_caps=0.002, mat_idx=mi["cast_iron"],
        )
        geo.add_cylinder_between(
            bm, (-1.26, sy - 0.042, 2.495), (-1.26, sy + 0.042, 2.495),
            r0=0.013, segs=lod.small_segs, bevel_caps=0.002, mat_idx=mi["chrome_rod"],
        )

    # Brazos laterales de horquilla y traviesa frontal (+X)
    for sy in (-0.85, 0.85):
        geo.add_structural_beam(
            bm, (-1.23, sy, 2.495), (1.16, sy, 2.495), profile="RHS",
            height=0.085, width=0.08, web_t=0.008, bevel_width=0.002,
            mat_idx=mi["spacex_white"],
        )
    geo.add_structural_beam(
        bm, (1.16, -1.185, 2.495), (1.16, 1.185, 2.495), profile="RHS",
        height=0.085, width=0.08, web_t=0.008, bevel_width=0.002,
        mat_idx=mi["caution_yellow"],
    )
    # Pasadores rápidos rojos en extremos frontales (+X) hacia receptores
    for sy in (-1.0, 1.0):
        geo.add_cylinder_between(
            bm, (1.16, sy * 1.14, 2.495), (1.16, sy * 1.192, 2.495), r0=0.015,
            segs=lod.small_segs, bevel_caps=0.002, mat_idx=mi["safety_red"],
        )

    # Collarín central acolchado estabilizador del cabezal motor (Ø 0.78 m) + 4 tensores turnbuckle
    geo._add_hollow_ring_solid(
        bm, Vector((0.0, 0.0, 2.48)), Vector((0.0, 0.0, 1.0)),
        outer_r=0.45, inner_r=0.38, thickness=0.085, segs=lod.ring_segs,
        mat_idx=mi["caution_yellow"],
    )
    geo._add_hollow_ring_solid(
        bm, Vector((0.0, 0.0, 2.48)), Vector((0.0, 0.0, 1.0)),
        outer_r=0.38, inner_r=0.34, thickness=0.095, segs=lod.ring_segs,
        mat_idx=mi["foam_dark"],
    )
    for sx, sy in ((-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)):
        p_outer = Vector((sx * 1.12, sy * 0.85, 2.495))
        p_inner = Vector((sx * 0.30, sy * 0.30, 2.48))
        p_mid = 0.5 * (p_outer + p_inner)
        d = (p_inner - p_outer).normalized()
        geo.add_cylinder_between(
            bm, tuple(p_outer), tuple(p_inner), r0=0.012, segs=lod.small_segs,
            mat_idx=mi["chrome_rod"],
        )
        geo.add_cylinder_between(
            bm, tuple(p_mid - d * 0.12), tuple(p_mid + d * 0.12), r0=0.022,
            segs=6, bevel_caps=0.003, mat_idx=mi["brass"],
        )

    _offset_bm(bm, (-pivot[0], -pivot[1], -pivot[2]))
    # Empty rotado 180° en Z para que +95° en Y local abra hacia arriba (+Z)
    for v in bm.verts:
        v.co.x = -v.co.x
        v.co.y = -v.co.y
    geo.finish_bmesh_to_object(
        "MCH_24_UpperRetentionFrame_Assembly", bm, mat_list, coll, parent=ctrl_upper,
        uv_mode="BOX", uv_scale=UV_SCALE, sharp_angle_deg=35.0,
    )


def _build_sl_rvac_adapter_ring(
    lod: LODParams,
    mi: Dict[str, int],
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    ctrl_ring: bpy.types.Object,
) -> None:
    """Anillo modular RVac en Z=1.55 m (R_in=1.185, R_out=1.225) + 4 horquillas para brazos SL."""
    pivot = (0.0, 0.0, 1.55)
    bm = bmesh.new()

    # Anillo estructural principal (R_in = 1.185 m, R_out = 1.225 m -> despeja Ø 2.35 m y largueros)
    geo._add_hollow_ring_solid(
        bm, Vector((0.0, 0.0, 1.55)), Vector((0.0, 0.0, 1.0)),
        outer_r=1.225, inner_r=1.185, thickness=0.100, segs=lod.ring_segs,
        mat_idx=mi["caution_yellow"],
    )
    for k in range(4):
        ang_d = 45.0 + 90.0 * k
        ang = math.radians(ang_d)
        ca, sa = math.cos(ang), math.sin(ang)
        tx, ty = -sa, ca
        # Almohadilla curva interior de elastómero RVac (R_in = 1.178 m > 1.175 m -> 0 intrusión)
        _add_curved_arc_block(
            bm, (0.0, 0.0), 1.508, 1.592, 1.178, 1.185,
            ang_d - 10.0, ang_d + 10.0,
            segs=max(4, lod.small_segs // 2), mat_idx=mi["foam_dark"],
        )
        # Horquilla inferior bajo el anillo para brazo SL abatible (R=1.245, Z=1.470 m)
        for dt in (-0.044, 0.044):
            cx = 1.235 * ca + dt * tx
            cy = 1.235 * sa + dt * ty
            geo.add_beveled_box(
                bm, center=(cx, cy, 1.478), dims=(0.068, 0.014, 0.055),
                rot_euler=(0.0, 0.0, ang), bevel_width=0.002, bevel_segments=1,
                mat_idx=mi["cast_iron"],
            )
            # Tapones exteriores de pasador en caras externas de horquilla
            sgn_t = 1.0 if dt > 0 else -1.0
            geo.add_cylinder_between(
                bm,
                (1.245 * ca + sgn_t * 0.051 * tx, 1.245 * sa + sgn_t * 0.051 * ty, 1.470),
                (1.245 * ca + sgn_t * 0.060 * tx, 1.245 * sa + sgn_t * 0.060 * ty, 1.470),
                r0=0.012, segs=lod.small_segs, bevel_caps=0.002, mat_idx=mi["chrome_rod"],
            )

    _offset_bm(bm, (-pivot[0], -pivot[1], -pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_24_SL_RVac_AdapterRing_Assembly", bm, mat_list, coll, parent=ctrl_ring,
        uv_mode="BOX", uv_scale=UV_SCALE, sharp_angle_deg=35.0,
    )


def _build_sl_adapter_arms(
    lod: LODParams,
    mi: Dict[str, int],
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    ctrl_ring: bpy.types.Object,
) -> List[bpy.types.Object]:
    """4 brazos abatibles SL (CTRL_SL_AdapterArm_1..4): plegados R>=1.19 m en reposo, +90°->R=0.65 m."""
    arm_ctrls: List[bpy.types.Object] = []
    for k in range(4):
        ang_d = 45.0 + 90.0 * k
        ang = math.radians(ang_d)
        ca, sa = math.cos(ang), math.sin(ang)
        ctrl_arm = geo.create_ctrl_empty(
            f"CTRL_SL_AdapterArm_{k + 1}",
            location=(1.245 * ca, 1.245 * sa, -0.080),
            coll=coll, parent=ctrl_ring, display_type="ARROWS", size=0.18,
        )
        ctrl_arm.rotation_euler = (0.0, 0.0, ang)
        con_a = ctrl_arm.constraints.new(type="LIMIT_ROTATION")
        con_a.owner_space = "LOCAL"
        con_a.use_limit_y = True
        con_a.min_y = math.radians(0.0)
        con_a.max_y = math.radians(90.0)
        arm_ctrls.append(ctrl_arm)

        bm = bmesh.new()
        # Casquillo raíz entre orejetas de horquilla (Y_local in [-0.032, +0.032], muñón hasta ±0.035)
        geo.add_cylinder_between(
            bm, (0.0, -0.032, 0.0), (0.0, 0.032, 0.0),
            r0=0.026, segs=lod.small_segs, bevel_caps=0.002, mat_idx=mi["cast_iron"],
        )
        geo.add_cylinder_between(
            bm, (0.0, -0.035, 0.0), (0.0, 0.035, 0.0),
            r0=0.012, segs=lod.small_segs, bevel_caps=0.001, mat_idx=mi["chrome_rod"],
        )
        # Brazo estructural naranja colgado hacia -Z en reposo (X_local in [-0.025, +0.035] -> R >= 1.220 m)
        geo.add_structural_beam(
            bm, (0.005, 0.0, -0.026), (0.005, 0.0, -0.569), profile="RHS",
            height=0.060, width=0.056, web_t=0.007, bevel_width=0.002,
            mat_idx=mi["jlg_orange"],
        )
        # Zapata curva SL (0.028 m radial al desplegar +90° -> R_in=0.648 m, Z=1.418..1.513 m; en reposo R>=1.2025 m)
        geo.add_beveled_box(
            bm, center=(0.005, 0.0, -0.583), dims=(0.095, 0.24, 0.028),
            bevel_width=0.004, bevel_segments=1, mat_idx=mi["foam_dark"],
        )
        # Pasador rápido en T
        geo.add_cylinder_between(
            bm, (0.040, 0.0, -0.06), (0.085, 0.0, -0.06),
            r0=0.010, segs=8, mat_idx=mi["chrome_rod"],
        )
        geo.add_cylinder_between(
            bm, (0.085, -0.038, -0.06), (0.085, 0.038, -0.06),
            r0=0.009, segs=8, bevel_caps=0.002, mat_idx=mi["safety_red"],
        )
        geo.finish_bmesh_to_object(
            f"MCH_24_SL_AdapterArm_{k + 1}", bm, mat_list, coll, parent=ctrl_arm,
            uv_mode="BOX", uv_scale=UV_SCALE, sharp_angle_deg=35.0,
        )
    return arm_ctrls


def _build_toggle_clamps_front_lock(
    lod: LODParams,
    mi: Dict[str, int],
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    ctrl_clamps: bpy.types.Object,
) -> None:
    """Barra frontal de cierre rápido en +X con 2 cierres toggle over-center (pivote [1.28, 0.0, 1.59])."""
    pivot = (1.28, 0.0, 1.59)
    bm = bmesh.new()

    geo.add_structural_beam(
        bm, (1.28, -1.200, 1.55), (1.28, 1.200, 1.55), profile="RHS",
        height=0.080, width=0.070, web_t=0.008, bevel_width=0.002,
        mat_idx=mi["caution_yellow"],
    )
    for sy in (-0.85, 0.85):
        geo.add_beveled_box(
            bm, center=(1.31, sy, 1.546), dims=(0.060, 0.080, 0.088),
            bevel_width=0.004, bevel_segments=1, mat_idx=mi["cast_iron"],
        )
        geo.add_cylinder_between(
            bm, (1.320, sy, 1.555), (1.345, sy, 1.425), r0=0.012,
            segs=lod.small_segs, bevel_caps=0.002, mat_idx=mi["safety_red"],
        )

    _offset_bm(bm, (-pivot[0], -pivot[1], -pivot[2]))
    # Empty rotado 180° en Z para que +75° en Y local abra hacia afuera (+X)
    for v in bm.verts:
        v.co.x = -v.co.x
        v.co.y = -v.co.y
    geo.finish_bmesh_to_object(
        "MCH_24_ToggleClamps_FrontLock", bm, mat_list, coll, parent=ctrl_clamps,
        uv_mode="BOX", uv_scale=UV_SCALE, sharp_angle_deg=35.0,
    )


def _build_fod_cap_straps_placards(
    bm: bmesh.types.BMesh,
    lod: LODParams,
    mi: Dict[str, int],
) -> None:
    """Tapa protectora FOD estibada en bastidor, 4 cinchas de trincaje ancladas, WLL, RFID y señalización."""
    # Tapa FOD estibada en soporte vertical unido a largueros (-Y, X=0.0, Z=0.185..1.46)
    geo.add_structural_beam(
        bm, (0.0, -1.29, 0.185), (0.0, -1.29, 1.46), profile="RHS",
        height=0.06, width=0.06, web_t=0.006, bevel_width=0.002,
        mat_idx=mi["structural_steel"],
    )
    geo.add_cylinder_between(
        bm, (0.0, -1.26, 0.94), (0.0, -1.35, 0.94), r0=0.34,
        segs=lod.cyl_segs, bevel_caps=0.008, mat_idx=mi["genie_blue"],
    )
    geo.add_cylinder_between(
        bm, (0.0, -1.34, 0.94), (0.0, -1.37, 0.94), r0=0.09,
        segs=lod.small_segs, bevel_caps=0.004, mat_idx=mi["safety_red"],
    )
    # Escuadra de estiba de tapa FOD soldada al poste vertical (cara interna Y <= -1.20 m)
    geo.add_beveled_box(
        bm, center=(0.0, -1.255, 0.62), dims=(0.38, 0.11, 0.06),
        bevel_width=0.004, bevel_segments=1, mat_idx=mi["structural_steel"],
    )

    # 4 cinchas de trincaje amarillas con carraca desde cáncamos fijos en pilares (Z=1.52) a cáncamos en larguero base (Z=0.185)
    for sx, sy in ((-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)):
        p_top = Vector((sx * 1.205, sy * 1.23, 1.52))
        p_bot = Vector((sx * 1.280, sy * 0.68, 0.185))
        # Cáncamo inferior soldado sobre larguero base (Z = 0.185 m) y cáncamo superior en cara interna del pilar (|X| = 1.21 m)
        geo.add_cylinder_between(
            bm, (p_bot.x, p_bot.y, 0.180), (p_bot.x, p_bot.y, 0.225),
            r0=0.022, segs=8, mat_idx=mi["galvanized"],
        )
        geo.add_cylinder_between(
            bm, (sx * 1.215, p_top.y, p_top.z), (sx * 1.185, p_top.y, p_top.z),
            r0=0.022, segs=8, mat_idx=mi["galvanized"],
        )
        mid = 0.5 * (p_top + p_bot)
        span = (p_top - p_bot).length
        yaw = math.atan2(p_top.y - p_bot.y, p_top.x - p_bot.x)
        pitch = math.atan2(p_top.z - p_bot.z, math.hypot(p_top.x - p_bot.x, p_top.y - p_bot.y))
        geo.add_beveled_box(
            bm, center=tuple(mid), dims=(span, 0.044, 0.008),
            rot_euler=(0.0, -pitch, yaw), bevel_width=0.002, bevel_segments=1,
            mat_idx=mi["caution_yellow"],
        )
        # Carraca metálica en tercio inferior
        p_rat = p_bot.lerp(p_top, 0.28)
        geo.add_beveled_box(
            bm, center=tuple(p_rat), dims=(0.13, 0.068, 0.050),
            rot_euler=(0.0, -pitch, yaw), bevel_width=0.004, bevel_segments=1,
            mat_idx=mi["cast_iron"],
        )

    # Placa WLL + cartel seguridad + tag RFID UHF montados a ras en larguero -Y (Z = 1.42 m)
    geo.add_beveled_box(
        bm, center=(0.55, -1.335, 1.42), dims=(0.36, 0.018, 0.20),
        bevel_width=0.003, bevel_segments=1, mat_idx=mi["wll_plate"],
    )
    geo.add_beveled_box(
        bm, center=(-0.55, -1.335, 1.42), dims=(0.36, 0.018, 0.20),
        bevel_width=0.003, bevel_segments=1, mat_idx=mi["safety_sign"],
    )
    geo.add_beveled_box(
        bm, center=(0.95, -1.335, 1.42), dims=(0.14, 0.022, 0.09),
        bevel_width=0.003, bevel_segments=1, mat_idx=mi["hmi_screen"],
    )


def _build_single_profile(profile: str) -> Tuple[Path, Path | None]:
    prof = profile.upper()
    lod = _get_lod(prof)

    geo.setup_metric_scene(clear_scene=True)
    coll, root = geo.create_asset_hierarchy(ASSET_ID, clear_existing=True)
    mat_list, mi = _build_materials(prof)

    # 1. Subconjuntos fijos en Root
    bm_base = bmesh.new()
    _build_base_skid_and_fork_pockets(bm_base, lod, mi)
    geo.finish_bmesh_to_object(
        "MCH_24_BaseSkid_ForkPockets", bm_base, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=UV_SCALE, sharp_angle_deg=35.0,
    )

    bm_cage = bmesh.new()
    _build_tubular_cage_and_padeyes(bm_cage, lod, mi)
    geo.finish_bmesh_to_object(
        "MCH_24_TubularCage_Padeyes", bm_cage, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=UV_SCALE, sharp_angle_deg=35.0,
    )

    bm_shock = bmesh.new()
    _build_shock_mounts(bm_shock, lod, mi)
    geo.finish_bmesh_to_object(
        "MCH_24_ShockMounts_8x", bm_shock, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=UV_SCALE, sharp_angle_deg=35.0,
    )

    bm_fod = bmesh.new()
    _build_fod_cap_straps_placards(bm_fod, lod, mi)
    geo.finish_bmesh_to_object(
        "MCH_24_FOD_Cap_Straps_Placards", bm_fod, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=UV_SCALE, sharp_angle_deg=35.0,
    )

    # 2. Subconjuntos articulados bajo CTRL_* Empties
    ctrl_upper = geo.create_ctrl_empty(
        "CTRL_UpperRetentionFrame_Open", location=(-1.26, 0.0, 2.495),
        coll=coll, parent=root, display_type="ARROWS", size=0.35,
    )
    ctrl_upper.rotation_euler = (0.0, 0.0, math.pi)
    con_up = ctrl_upper.constraints.new(type="LIMIT_ROTATION")
    con_up.owner_space = "LOCAL"
    con_up.use_limit_y = True
    con_up.min_y = math.radians(0.0)
    con_up.max_y = math.radians(95.0)
    _build_upper_retention_frame(lod, mi, mat_list, coll, ctrl_upper)

    ctrl_ring = geo.create_ctrl_empty(
        "CTRL_SL_RVac_AdapterRing", location=(0.0, 0.0, 1.55),
        coll=coll, parent=root, display_type="ARROWS", size=0.45,
    )
    con_ring = ctrl_ring.constraints.new(type="LIMIT_LOCATION")
    con_ring.owner_space = "LOCAL"
    con_ring.use_min_z = True
    con_ring.use_max_z = True
    con_ring.min_z = 1.20
    con_ring.max_z = 1.90
    _build_sl_rvac_adapter_ring(lod, mi, mat_list, coll, ctrl_ring)
    _build_sl_adapter_arms(lod, mi, mat_list, coll, ctrl_ring)

    ctrl_clamps = geo.create_ctrl_empty(
        "CTRL_ToggleClamps_Lock", location=(1.28, 0.0, 1.59),
        coll=coll, parent=root, display_type="ARROWS", size=0.30,
    )
    ctrl_clamps.rotation_euler = (0.0, 0.0, math.pi)
    con_cl = ctrl_clamps.constraints.new(type="LIMIT_ROTATION")
    con_cl.owner_space = "LOCAL"
    con_cl.use_limit_y = True
    con_cl.min_y = math.radians(0.0)
    con_cl.max_y = math.radians(75.0)
    _build_toggle_clamps_front_lock(lod, mi, mat_list, coll, ctrl_clamps)

    # Aterrizar en Z=0.000 y limpiar materiales duplicados
    geo.ground_asset_to_z0(root)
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
        print(
            f"[{ASSET_ID}] Audit CINEMA: status={rep['status']}, "
            f"tris={rep['triangles_perfil_b']}, uv={rep['uv_pct']}%"
        )
        if rep["status"] != "PASS":
            raise RuntimeError(f"Audit FAIL for {ASSET_ID}: {rep['errors']}")
        return blend_path, None

    # WEBGL: verificar límite < 60,000 tris + clamp PBR + exportar Y-up
    deps = bpy.context.evaluated_depsgraph_get()
    total_tris = 0
    mesh_objs = [o for o in coll.all_objects if o.type == "MESH"]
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
    pbr.deduplicate_materials()
    bpy.ops.object.select_all(action="DESELECT")
    for obj in coll.all_objects:
        if obj.type in {"MESH", "EMPTY"}:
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
    print(
        f"[{ASSET_ID}] GLB: validar={v_res['status']}, "
        f"verify_glb={g_res['status']}, tris={g_res['triangles']}"
    )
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
