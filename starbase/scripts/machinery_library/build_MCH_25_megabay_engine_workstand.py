#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_25_megabay_engine_workstand.py
========================================
Generador paramétrico 100% original (Python/BMesh) en Blender 5.1.2 para
`MCH_25_megabay_engine_workstand` (Bancada elevada dodecagonal de montaje
de motores Raptor 3 para MegaBay 1/2 y Starfactory ST06, familia W5).

Especificaciones clave:
  - Envolvente exacta: 11.20 m (X) x 11.20 m (Y) x 5.75 m (Z), base Z = 0.000 m.
  - Interfaz vehículo: Ø 9.00 m (R = 4.50 m) a Z = 4.80 m, cubierta a Z = 4.65 m,
    pórtico frontal +X de acceso al foso de 3.46 m ancho x 4.55 m alto libre
    para ingreso de MCH_23_raptor_install_lift_cart.
  - Rig: `CTRL_Empty` (`CTRL_RetractableWalkways`, `CTRL_PitFloodlights_Tilt`,
    `CTRL_AccessGate`, `CTRL_PitEntry_BarrierArm`).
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

ASSET_ID = "MCH_25_megabay_engine_workstand"
FAMILY = "W5"
UV_SCALE = 0.5

# Ángulos de las 12 columnas H en R = 5.05 m (apertura +X entre -24.5° y +24.5° -> luz >= 3.48 m)
COLUMN_ANGLES_DEG = (
    24.5, 45.0, 75.0, 105.0, 135.0, 165.0,
    -165.0, -135.0, -105.0, -75.0, -45.0, -24.5,
)


@dataclass(frozen=True)
class LODParams:
    profile: str
    cyl_segs: int
    small_segs: int
    bevel_segs: int
    anchor_bolts: bool
    grating_bars: int
    hose_len_segs: int
    hose_rad_segs: int
    rail_segs: int


def _get_lod(profile: str) -> LODParams:
    if profile.upper() == "WEBGL":
        return LODParams(
            profile="WEBGL",
            cyl_segs=10,
            small_segs=6,
            bevel_segs=1,
            anchor_bolts=False,
            grating_bars=3,
            hose_len_segs=8,
            hose_rad_segs=6,
            rail_segs=8,
        )
    return LODParams(
        profile="CINEMA",
        cyl_segs=16,
        small_segs=10,
        bevel_segs=2,
        anchor_bolts=True,
        grating_bars=5,
        hose_len_segs=14,
        hose_rad_segs=8,
        rail_segs=12,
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
        "cast_iron",
        "galvanized",
        "chrome_rod",
        "brass",
        "rubber_hose",
        "foam_dark",
        "caution_yellow",
        "safety_red",
        "hazard_stripes",
        "safety_sign",
        "wll_plate",
        "hmi_screen",
        "led_amber",
        "led_green",
    ]
    return [base[k] for k in keys], {k: i for i, k in enumerate(keys)}


def _add_quad_prism(
    bm: bmesh.types.BMesh,
    pts_bot: Sequence[Tuple[float, float, float]],
    pts_top: Sequence[Tuple[float, float, float]],
    mat_idx: int,
) -> None:
    """Construye un prisma cerrado cuadrangular entre 4 puntos inferiores y 4 superiores."""
    vb = [bm.verts.new(p) for p in pts_bot]
    vt = [bm.verts.new(p) for p in pts_top]
    faces = [
        bm.faces.new((vb[3], vb[2], vb[1], vb[0])),
        bm.faces.new((vt[0], vt[1], vt[2], vt[3])),
        bm.faces.new((vb[0], vb[1], vt[1], vt[0])),
        bm.faces.new((vb[1], vb[2], vt[2], vt[1])),
        bm.faces.new((vb[2], vb[3], vt[3], vt[2])),
        bm.faces.new((vb[3], vb[0], vt[0], vt[3])),
    ]
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx


def _add_curved_arc_solid(
    bm: bmesh.types.BMesh,
    r_in: float,
    r_out: float,
    z_bot: float,
    z_top: float,
    ang0_deg: float,
    ang1_deg: float,
    segs: int,
    mat_idx: int,
) -> None:
    """Segmento anular cerrado estanco para collarín o plataforma (sin aristas no-manifold en 360°)."""
    n = max(2, segs)
    is_closed = abs(ang1_deg - ang0_deg) >= 360.0 - 1e-4
    n_pts = n if is_closed else n + 1
    ib, it, ob, ot = [], [], [], []
    for i in range(n_pts):
        a = math.radians(ang0_deg + (ang1_deg - ang0_deg) * (i / n))
        ca, sa = math.cos(a), math.sin(a)
        ib.append(bm.verts.new((r_in * ca, r_in * sa, z_bot)))
        it.append(bm.verts.new((r_in * ca, r_in * sa, z_top)))
        ob.append(bm.verts.new((r_out * ca, r_out * sa, z_bot)))
        ot.append(bm.verts.new((r_out * ca, r_out * sa, z_top)))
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


def _build_columns_and_bracing(
    bm: bmesh.types.BMesh,
    lod: LODParams,
    mi: Dict[str, int],
) -> None:
    """12 pilares H en R=5.05 m, placas base M30, arriostramientos K y dintel +X."""
    r_col = 5.05
    n_cols = len(COLUMN_ANGLES_DEG)
    col_pts: List[Tuple[float, float]] = []

    for ang_d in COLUMN_ANGLES_DEG:
        a = math.radians(ang_d)
        cx, cy = r_col * math.cos(a), r_col * math.sin(a)
        col_pts.append((cx, cy))

        is_portal_col = abs(abs(ang_d) - 24.5) < 0.1
        bp_w = 0.50 if is_portal_col else 0.62
        bp_d = 0.60 if is_portal_col else 0.62
        bolt_ly = 0.17 if is_portal_col else 0.22

        # Placa base anclada en Z = 0.000..0.045 m
        geo.add_beveled_box(
            bm, center=(cx, cy, 0.0225), dims=(bp_d, bp_w, 0.045),
            rot_euler=(0.0, 0.0, a), bevel_width=0.006, bevel_segments=1,
            mat_idx=mi["structural_steel"],
        )
        if lod.anchor_bolts:
            ca, sa = math.cos(a), math.sin(a)
            for lx in (-0.21, 0.21):
                for ly in (-bolt_ly, bolt_ly):
                    bx = cx + lx * ca - ly * sa
                    by = cy + lx * sa + ly * ca
                    geo.add_hex_bolt(
                        bm, (bx, by, 0.045), normal=(0.0, 0.0, 1.0),
                        bolt_radius=0.018, head_height=0.018, with_washer=True,
                        mat_idx=mi["galvanized"],
                    )

        # Columna wide-flange H (Z = 0.045..4.26 m)
        geo.add_structural_beam(
            bm, (cx, cy, 0.045), (cx, cy, 4.26), profile="H",
            height=0.34, width=0.34, web_t=0.020, flange_t=0.026,
            roll_deg=ang_d, bevel_width=0.003, mat_idx=mi["spacex_slate"],
        )
        # Cartelas de base en cara interior/exterior
        for s_rad in (-1.0, 1.0):
            dx_r = s_rad * 0.17 * math.cos(a)
            dy_r = s_rad * 0.17 * math.sin(a)
            geo.add_beveled_box(
                bm, center=(cx + dx_r * 1.15, cy + dy_r * 1.15, 0.18),
                dims=(0.14, 0.030, 0.26), rot_euler=(0.0, 0.0, a),
                bevel_width=0.003, bevel_segments=1, mat_idx=mi["structural_steel"],
            )

    # Arriostramiento perimetral en K entre pilares (omitido en el pórtico +X índice 11->0)
    for i in range(n_cols):
        j = (i + 1) % n_cols
        a0, a1 = COLUMN_ANGLES_DEG[i], COLUMN_ANGLES_DEG[j]
        if {a0, a1} == {24.5, -24.5}:
            continue  # Portal +X abierto (>= 3.48 m x 4.55 m)
        p0 = Vector((col_pts[i][0], col_pts[i][1], 0.0))
        p1 = Vector((col_pts[j][0], col_pts[j][1], 0.0))
        mid_xy = 0.5 * (p0 + p1)

        # Viga horizontal intermedia Z = 2.25 m y tirantes diagonales K en vanos alternos
        if i % 2 == 1:
            geo.add_structural_beam(
                bm, (p0.x, p0.y, 2.25), (p1.x, p1.y, 2.25), profile="RHS",
                height=0.14, width=0.12, web_t=0.010, bevel_width=0.002,
                mat_idx=mi["spacex_white"],
            )
            for z_end in (0.35, 4.10):
                geo.add_structural_beam(
                    bm, (p0.x, p0.y, z_end), (mid_xy.x, mid_xy.y, 2.25), profile="RHS",
                    height=0.11, width=0.10, web_t=0.008, bevel_width=0.002,
                    mat_idx=mi["spacex_slate"],
                )
                geo.add_structural_beam(
                    bm, (p1.x, p1.y, z_end), (mid_xy.x, mid_xy.y, 2.25), profile="RHS",
                    height=0.11, width=0.10, web_t=0.008, bevel_width=0.002,
                    mat_idx=mi["spacex_slate"],
                )

    # Franja dintel de gálibo del pórtico +X (Z = 4.550 m exacto bajo dintel)
    p_pos = col_pts[0]
    p_neg = col_pts[-1]
    geo.add_beveled_box(
        bm, center=(0.5 * (p_pos[0] + p_neg[0]) + 0.22, 0.0, 4.60),
        dims=(0.14, abs(p_pos[1] - p_neg[1]) - 0.34, 0.10),
        bevel_width=0.004, bevel_segments=1, mat_idx=mi["hazard_stripes"],
    )


def _build_dodecagonal_ring_girder(
    bm: bmesh.types.BMesh,
    lod: LODParams,
    mi: Dict[str, int],
) -> None:
    """Viga anular dodecagonal (Z=4.24..4.60 m; dintel +X elevado Z=4.55..4.63 m) y ménsulas."""
    n_cols = len(COLUMN_ANGLES_DEG)
    r_in_g, r_out_g = 4.52, 5.26

    for i in range(n_cols):
        j = (i + 1) % n_cols
        a0_d, a1_d = COLUMN_ANGLES_DEG[i], COLUMN_ANGLES_DEG[j]
        da_d = (a1_d - a0_d) % 360.0
        # Dejar separación de 0.35° en cada extremo dentro de las alas de la columna H (evita caras coincidentes)
        a0 = math.radians(a0_d + 0.35)
        a1 = math.radians(a0_d + da_d - 0.35)
        is_portal = {a0_d, a1_d} == {24.5, -24.5}

        # En el pórtico +X, la cara inferior se eleva a Z = 4.550 m (under_skirt_clearance_m)
        z_b = 4.550 if is_portal else 4.240
        z_t = 4.630 if is_portal else 4.600

        c0, s0 = math.cos(a0), math.sin(a0)
        c1, s1 = math.cos(a1), math.sin(a1)
        pts_b = [(r_in_g * c0, r_in_g * s0, z_b), (r_out_g * c0, r_out_g * s0, z_b),
                 (r_out_g * c1, r_out_g * s1, z_b), (r_in_g * c1, r_in_g * s1, z_b)]
        pts_t = [(r_in_g * c0, r_in_g * s0, z_t), (r_out_g * c0, r_out_g * s0, z_t),
                 (r_out_g * c1, r_out_g * s1, z_t), (r_in_g * c1, r_in_g * s1, z_t)]
        _add_quad_prism(bm, pts_b, pts_t, mat_idx=mi["spacex_white"])

        # Ménsulas radiales exteriores hacia borde cubierta R=5.45 m (omitida en dintel +X para gálibo >= 4.55 m)
        if not is_portal:
            a_mid = 0.5 * (a0 + a1)
            cm, sm = math.cos(a_mid), math.sin(a_mid)
            geo.add_structural_beam(
                bm, (4.48 * cm, 4.48 * sm, 4.52), (5.42 * cm, 5.42 * sm, 4.52),
                profile="I", height=0.14, width=0.10, web_t=0.010, flange_t=0.012,
                bevel_width=0.002, mat_idx=mi["spacex_slate"],
            )

        # Placas de empalme empernadas en nudo de columna
        ac = math.radians(a0_d)
        cc, sc = math.cos(ac), math.sin(ac)
        geo.add_beveled_box(
            bm, center=(5.28 * cc, 5.28 * sc, 4.42), dims=(0.04, 0.36, 0.32),
            rot_euler=(0.0, 0.0, ac), bevel_width=0.003, bevel_segments=1,
            mat_idx=mi["structural_steel"],
        )
        if lod.anchor_bolts:
            for dz in (-0.09, 0.09):
                for dy in (-0.11, 0.11):
                    bx = 5.30 * cc - dy * sc
                    by = 5.30 * sc + dy * cc
                    geo.add_cylinder_between(
                        bm, (bx, by, 4.42 + dz), (bx + 0.016 * cc, by + 0.016 * sc, 4.42 + dz),
                        r0=0.018, segs=6, bevel_caps=0.0, mat_idx=mi["galvanized"],
                    )


def _build_aft_skirt_saddles_and_clamps(
    bm: bmesh.types.BMesh,
    lod: LODParams,
    mi: Dict[str, int],
) -> None:
    """Collarín Ø 9.00 m (Z=4.65..4.80 m) con 12 cunas de alineación y husillos."""
    # Anillo base de apoyo Ø 9.00 m (R_in = 4.44 m, R_out = 4.62 m, Z = 4.65..4.74 m)
    _add_curved_arc_solid(
        bm, r_in=4.44, r_out=4.62, z_bot=4.65, z_top=4.74,
        ang0_deg=0.0, ang1_deg=360.0, segs=36 if lod.profile == "CINEMA" else 24,
        mat_idx=mi["spacex_slate"],
    )
    # 12 cunas y mordazas de sujeción de faldón trasero (Z_max = 4.800 m)
    for k in range(12):
        ang = math.radians(15.0 + 30.0 * k)
        ca, sa = math.cos(ang), math.sin(ang)
        # Bloque cuna amarillo
        geo.add_beveled_box(
            bm, center=(4.52 * ca, 4.52 * sa, 4.76), dims=(0.24, 0.42, 0.075),
            rot_euler=(0.0, 0.0, ang), bevel_width=0.006, bevel_segments=1,
            mat_idx=mi["caution_yellow"],
        )
        # Zapata de elastómero en cara superior (asiento exacto Z = 4.800 m)
        geo.add_beveled_box(
            bm, center=(4.50 * ca, 4.50 * sa, 4.788), dims=(0.14, 0.34, 0.024),
            rot_euler=(0.0, 0.0, ang), bevel_width=0.004, bevel_segments=1,
            mat_idx=mi["foam_dark"],
        )
        # Husillo roscado de apriete radial y volante pequeño
        geo.add_cylinder_between(
            bm, (4.62 * ca, 4.62 * sa, 4.76), (4.86 * ca, 4.86 * sa, 4.76),
            r0=0.018, segs=lod.small_segs, bevel_caps=0.002, mat_idx=mi["chrome_rod"],
        )
        geo.add_cylinder_between(
            bm, (4.85 * ca, 4.85 * sa, 4.76), (4.89 * ca, 4.89 * sa, 4.76),
            r0=0.065, segs=lod.small_segs, bevel_caps=0.003, mat_idx=mi["safety_red"],
        )


def _build_perforated_grating_deck(
    bm: bmesh.types.BMesh,
    lod: LODParams,
    mi: Dict[str, int],
) -> None:
    """Cubierta anular de rejilla galvanizada (Z=4.60..4.65 m) y borde interior amarillo."""
    n_segs = 24
    # Cubierta principal R = 4.62..5.48 m, Z = 4.60..4.65 m
    _add_curved_arc_solid(
        bm, r_in=4.62, r_out=5.48, z_bot=4.600, z_top=4.650,
        ang0_deg=0.0, ang1_deg=360.0, segs=n_segs, mat_idx=mi["galvanized"],
    )
    # Borde interior amarillo de advertencia del foso (R = 4.44..4.618 m, holgura 2 mm sin aristas no-manifold)
    _add_curved_arc_solid(
        bm, r_in=4.44, r_out=4.618, z_bot=4.600, z_top=4.650,
        ang0_deg=0.0, ang1_deg=360.0, segs=n_segs, mat_idx=mi["caution_yellow"],
    )
    # Listones de rejilla radiales para relieve Cinema Hero
    for k in range(24):
        ang = math.radians(7.5 + 15.0 * k)
        ca, sa = math.cos(ang), math.sin(ang)
        geo.add_beveled_box(
            bm, center=(5.04 * ca, 5.04 * sa, 4.652), dims=(0.76, 0.032, 0.012),
            rot_euler=(0.0, 0.0, ang), bevel_width=0.002, bevel_segments=1,
            mat_idx=mi["structural_steel"],
        )
    # Extensión de desembarco de escalera en cuadrante +X/-Y (entre -52° y -34°, R hasta 5.60 m)
    _add_curved_arc_solid(
        bm, r_in=5.20, r_out=5.60, z_bot=4.600, z_top=4.650,
        ang0_deg=-52.0, ang1_deg=-34.0, segs=4, mat_idx=mi["galvanized"],
    )


def _build_handrails_and_stair_tower(
    bm: bmesh.types.BMesh,
    lod: LODParams,
    mi: Dict[str, int],
) -> None:
    """Barandilla OSHA Z=4.65..5.75 m (extremos ±5.60 m exactos) + torre de escalera +X/-Y."""
    # Polígono 24-lados en R = 5.578 m -> rail_radius=0.022 m -> envelope exacto ±5.600 m!
    # Apertura de puerta entre -46° y -36° para desembarco de escalera (CTRL_AccessGate)
    r_rail = 5.578
    rail_pts: List[Tuple[float, float, float]] = [(4.35, -3.14, 4.650)]
    for k in range(25):
        ang_d = -36.0 + (350.0 * k) / 24.0
        a = math.radians(ang_d)
        rail_pts.append((r_rail * math.cos(a), r_rail * math.sin(a), 4.650))
    rail_pts.append((3.76, -3.77, 4.650))

    # Pasamanos a altura 1.060 m (tope Z <= 5.745 m < 5.76 m MB1 L1)
    geo.add_guardrail(
        bm, rail_pts, height=1.060, post_spacing=1.55, rail_radius=0.022,
        kickplate_height=0.14, closed_loop=False,
        mat_rail_idx=mi["caution_yellow"], mat_kick_idx=mi["caution_yellow"],
    )

    # Torre de escalera compacta de dos tramos en esquina +X/-Y (X<=5.55, Y>=-5.55, Z>=0.000)
    # 4 pilares de soporte de descansillo intermedio (X in [4.48, 5.42], Y in [-5.42, -4.48], Z=2.325)
    for lx in (4.54, 5.36):
        for ly in (-5.36, -4.54):
            geo.add_structural_beam(
                bm, (lx, ly, 0.0), (lx, ly, 2.325), profile="RHS",
                height=0.10, width=0.10, web_t=0.008, bevel_width=0.002,
                mat_idx=mi["spacex_slate"],
            )
    geo.add_beveled_box(
        bm, center=(4.95, -4.95, 2.30), dims=(0.94, 0.94, 0.05),
        bevel_width=0.004, bevel_segments=1, mat_idx=mi["galvanized"],
    )
    # Barandilla solo en lados exteriores (-Y y +X), dejando abiertos -X (llegada tramo 1) y +Y (salida tramo 2)
    geo.add_guardrail(
        bm, [(4.50, -5.38, 2.325), (5.38, -5.38, 2.325), (5.38, -4.50, 2.325)],
        height=1.05, post_spacing=0.95, rail_radius=0.020, kickplate_height=0.12,
        closed_loop=False, mat_rail_idx=mi["caution_yellow"], mat_kick_idx=mi["caution_yellow"],
    )

    # Tramo 1: desde suelo (2.35, -4.95, 0.0) hasta borde -X de descansillo (4.48, -4.95, 2.325)
    n_steps = 10
    p1_a, p1_b = Vector((2.35, -4.95, 0.0)), Vector((4.48, -4.95, 2.325))
    for sy in (-0.36, 0.36):
        # Placa de apoyo en Z = 0.000..0.025 m para evitar protrusión bajo Z=0
        geo.add_beveled_box(
            bm, center=(p1_a.x, p1_a.y + sy, 0.0125), dims=(0.24, 0.10, 0.025),
            bevel_width=0.003, bevel_segments=1, mat_idx=mi["structural_steel"],
        )
        geo.add_structural_beam(
            bm, (p1_a.x, p1_a.y + sy, 0.085), (p1_b.x, p1_b.y + sy, 2.30),
            profile="C", height=0.16, width=0.06, web_t=0.008, flange_t=0.010,
            bevel_width=0.002, mat_idx=mi["spacex_slate"],
        )
        geo.add_cylinder_between(
            bm, (p1_a.x, p1_a.y + sy, 1.02), (p1_b.x, p1_b.y + sy, 3.32),
            r0=0.020, segs=lod.rail_segs, mat_idx=mi["caution_yellow"],
        )
        for t_p in (0.02, 0.50, 0.98):
            pt_s = p1_a.lerp(p1_b, t_p)
            z_rail = 1.02 + t_p * (3.32 - 1.02)
            geo.add_cylinder_between(
                bm, (pt_s.x, pt_s.y + sy, max(0.025, pt_s.z - 0.01)),
                (pt_s.x, pt_s.y + sy, z_rail),
                r0=0.018, segs=lod.rail_segs, mat_idx=mi["caution_yellow"],
            )
    for s in range(n_steps):
        t = (s + 0.5) / n_steps
        pt = p1_a.lerp(p1_b, t)
        geo.add_beveled_box(
            bm, center=(pt.x, pt.y, pt.z), dims=(0.23, 0.68, 0.032),
            bevel_width=0.003, bevel_segments=1, mat_idx=mi["galvanized"],
        )

    # Tramo 2: desde borde +Y de descansillo (4.92, -4.48, 2.325) hasta cubierta (4.16, -3.65, 4.650) dentro R<=5.58 m
    p2_a, p2_b = Vector((4.92, -4.48, 2.325)), Vector((4.16, -3.65, 4.650))
    dir2 = Vector((p2_b.x - p2_a.x, p2_b.y - p2_a.y, 0.0)).normalized()
    side2 = Vector((-dir2.y, dir2.x, 0.0))
    yaw2 = math.atan2(dir2.y, dir2.x)
    for sgn in (-0.30, 0.30):
        off = side2 * sgn
        geo.add_structural_beam(
            bm, (p2_a.x + off.x, p2_a.y + off.y, p2_a.z),
            (p2_b.x + off.x, p2_b.y + off.y, p2_b.z - 0.04),
            profile="C", height=0.16, width=0.06, web_t=0.008, flange_t=0.010,
            bevel_width=0.002, mat_idx=mi["spacex_slate"],
        )
        geo.add_cylinder_between(
            bm, (p2_a.x + off.x, p2_a.y + off.y, p2_a.z + 1.00),
            (p2_b.x + off.x, p2_b.y + off.y, p2_b.z + 1.00),
            r0=0.020, segs=lod.rail_segs, mat_idx=mi["caution_yellow"],
        )
        for t_p in (0.04, 0.50, 0.96):
            pt_s = p2_a.lerp(p2_b, t_p)
            geo.add_cylinder_between(
                bm, (pt_s.x + off.x, pt_s.y + off.y, pt_s.z - 0.01),
                (pt_s.x + off.x, pt_s.y + off.y, pt_s.z + 1.00),
                r0=0.018, segs=lod.rail_segs, mat_idx=mi["caution_yellow"],
            )
    for s in range(n_steps):
        t = (s + 0.5) / n_steps
        pt = p2_a.lerp(p2_b, t)
        geo.add_beveled_box(
            bm, center=(pt.x, pt.y, pt.z), dims=(0.22, 0.56, 0.032),
            rot_euler=(0.0, 0.0, yaw2), bevel_width=0.003, bevel_segments=1,
            mat_idx=mi["galvanized"],
        )


def _build_retractable_service_bridge(
    lod: LODParams,
    mi: Dict[str, int],
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    ctrl_walk: bpy.types.Object,
) -> None:
    """Puente interior retráctil en -X (CTRL_RetractableWalkways, pivote [-4.35, 0.0, 4.58], 0 colisiones)."""
    pivot = (-4.35, 0.0, 4.58)
    bm = bmesh.new()

    # Dos vigas guía bajo viga anular (Z = 4.09..4.21 m < 4.24 m, X = -4.75..-2.35 m > -4.82 m arriostramiento)
    for sy in (-0.76, 0.76):
        geo.add_structural_beam(
            bm, (-4.75, sy, 4.15), (-2.35, sy, 4.15), profile="I",
            height=0.12, width=0.08, web_t=0.009, flange_t=0.012,
            bevel_width=0.002, mat_idx=mi["spacex_white"],
        )
        # Rodillos guía bajo viga anular
        for rx in (-4.65, -4.38):
            geo.add_cylinder_between(
                bm, (rx, sy - 0.075, 4.15), (rx, sy + 0.075, 4.15),
                r0=0.042, segs=lod.small_segs, bevel_caps=0.003, mat_idx=mi["cast_iron"],
            )
        # Montantes verticales dentro del foso (X >= -4.32 > -4.366) uniendo vigas inferiores y cubierta
        for px in (-4.28, -2.42):
            geo.add_structural_beam(
                bm, (px, sy, 4.21), (px, sy, 4.60), profile="RHS",
                height=0.08, width=0.08, web_t=0.008, bevel_width=0.002,
                mat_idx=mi["spacex_slate"],
            )

    # Plataforma de rejilla estrictamente dentro del foso (X = -4.34..-2.34 m)
    geo.add_beveled_box(
        bm, center=(-3.34, 0.0, 4.62), dims=(2.00, 1.50, 0.045),
        bevel_width=0.004, bevel_segments=1, mat_idx=mi["galvanized"],
    )
    # Barandilla de seguridad U del puente retráctil (altura 1.02 m -> top Z = 5.68 m < 5.75 m)
    geo.add_guardrail(
        bm, [(-4.32, -0.73, 4.64), (-2.36, -0.73, 4.64), (-2.36, 0.73, 4.64), (-4.32, 0.73, 4.64)],
        height=1.02, post_spacing=0.98, rail_radius=0.020, kickplate_height=0.12,
        closed_loop=False, mat_rail_idx=mi["caution_yellow"], mat_kick_idx=mi["caution_yellow"],
    )
    # Montante, caja de transmisión, eje y volante manual rojo conectado solidariamente al puente
    geo.add_cylinder_between(
        bm, (-4.20, 0.73, 4.64), (-4.20, 0.73, 5.06),
        r0=0.022, segs=lod.small_segs, mat_idx=mi["structural_steel"],
    )
    geo.add_beveled_box(
        bm, center=(-4.20, 0.745, 4.95), dims=(0.14, 0.08, 0.14),
        bevel_width=0.004, bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    geo.add_cylinder_between(
        bm, (-4.20, 0.74, 4.95), (-4.20, 0.86, 4.95),
        r0=0.022, segs=lod.small_segs, mat_idx=mi["chrome_rod"],
    )
    geo.add_cylinder_between(
        bm, (-4.20, 0.85, 4.95), (-4.20, 0.94, 4.95),
        r0=0.14, segs=lod.cyl_segs, bevel_caps=0.004, mat_idx=mi["safety_red"],
    )

    _offset_bm(bm, (-pivot[0], -pivot[1], -pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_25_Retractable_Service_Bridge", bm, mat_list, coll, parent=ctrl_walk,
        uv_mode="BOX", uv_scale=UV_SCALE, sharp_angle_deg=35.0,
    )


def _build_pit_floodlights_tilt(
    lod: LODParams,
    mi: Dict[str, int],
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    ctrl_lights: bpy.types.Object,
) -> None:
    """Barra basculante de proyectores LED bajo viga -X (CTRL_PitFloodlights_Tilt, 0 colisiones)."""
    pivot = (-4.42, 0.0, 3.65)
    bm = bmesh.new()

    # Barra transversal entre cojinetes (±1.145 m) y muñones axiales (±1.153 m, holgura 4 mm)
    geo.add_cylinder_between(
        bm, (-4.42, -1.145, 3.65), (-4.42, 1.145, 3.65),
        r0=0.026, segs=lod.small_segs, bevel_caps=0.003, mat_idx=mi["cast_iron"],
    )
    for sgn in (-1.0, 1.0):
        geo.add_cylinder_between(
            bm, (-4.42, sgn * 1.145, 3.65), (-4.42, sgn * 1.153, 3.65),
            r0=0.016, segs=lod.small_segs, bevel_caps=0.002, mat_idx=mi["chrome_rod"],
        )
    for sy in (-0.85, 0.0, 0.85):
        geo.add_beveled_box(
            bm, center=(-4.30, sy, 3.65), dims=(0.18, 0.36, 0.16),
            rot_euler=(0.0, -0.35, 0.0), bevel_width=0.008, bevel_segments=1,
            mat_idx=mi["spacex_slate"],
        )
        geo.add_beveled_box(
            bm, center=(-4.21, sy, 3.68), dims=(0.025, 0.31, 0.12),
            rot_euler=(0.0, -0.35, 0.0), bevel_width=0.003, bevel_segments=1,
            mat_idx=mi["led_amber"],
        )

    _offset_bm(bm, (-pivot[0], -pivot[1], -pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_25_Pit_Floodlights_TiltBoom", bm, mat_list, coll, parent=ctrl_lights,
        uv_mode="BOX", uv_scale=UV_SCALE, sharp_angle_deg=35.0,
    )


def _build_access_gate_and_barrier(
    lod: LODParams,
    mi: Dict[str, int],
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    ctrl_gate: bpy.types.Object,
    ctrl_barrier: bpy.types.Object,
) -> None:
    """Puerta oscilante superior OSHA (CTRL_AccessGate) y barrera +X (CTRL_PitEntry_BarrierArm)."""
    # 1. Puerta OSHA bisagra interior en (4.30, -3.18, 4.680), giro -90°..0° con 0 colisiones
    p_gate = (4.30, -3.18, 4.680)
    bm_g = bmesh.new()
    geo.add_cylinder_between(
        bm_g, (4.30, -3.18, 4.680), (4.30, -3.18, 5.720),
        r0=0.024, segs=lod.small_segs, bevel_caps=0.003, mat_idx=mi["cast_iron"],
    )
    geo.add_guardrail(
        bm_g, [(4.30, -3.18, 4.685), (3.85, -3.65, 4.685)],
        height=1.02, post_spacing=1.0, rail_radius=0.018, kickplate_height=0.14,
        closed_loop=False, mat_rail_idx=mi["caution_yellow"], mat_kick_idx=mi["caution_yellow"],
    )
    _offset_bm(bm_g, (-p_gate[0], -p_gate[1], -p_gate[2]))
    geo.finish_bmesh_to_object(
        "MCH_25_AccessGate_Assembly", bm_g, mat_list, coll, parent=ctrl_gate,
        uv_mode="BOX", uv_scale=UV_SCALE, sharp_angle_deg=35.0,
    )

    # 2. Barrera abatible de pórtico vehicular +X montada externa en (5.36, -1.92, 1.02), eje X (0°..+85° cruza +Y)
    p_bar = (5.36, -1.92, 1.02)
    bm_b = bmesh.new()
    geo.add_beveled_box(
        bm_b, center=(5.37, -1.92, 1.02), dims=(0.09, 0.14, 0.16),
        bevel_width=0.005, bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    # Brazo ligero vertical levantado (Z = 1.05..4.05 m; al rotar +85° en X cruza Y = -1.92..+1.10 m)
    geo.add_beveled_box(
        bm_b, center=(5.37, -1.92, 2.55), dims=(0.06, 0.05, 3.00),
        bevel_width=0.004, bevel_segments=1, mat_idx=mi["hazard_stripes"],
    )
    # Contrapeso inferior externo al poste
    geo.add_beveled_box(
        bm_b, center=(5.37, -1.92, 0.77), dims=(0.12, 0.14, 0.24),
        bevel_width=0.006, bevel_segments=1, mat_idx=mi["safety_red"],
    )
    _offset_bm(bm_b, (-p_bar[0], -p_bar[1], -p_bar[2]))
    # Rotar 180° en Z local para que rotación local +85° en X abata el brazo hacia +Y mundo
    for v in bm_b.verts:
        v.co.x = -v.co.x
        v.co.y = -v.co.y
    geo.finish_bmesh_to_object(
        "MCH_25_PitEntry_BarrierArm", bm_b, mat_list, coll, parent=ctrl_barrier,
        uv_mode="BOX", uv_scale=UV_SCALE, sharp_angle_deg=35.0,
    )


def _build_manifolds_floodlights_placards(
    bm: bmesh.types.BMesh,
    lod: LODParams,
    mi: Dict[str, int],
) -> None:
    """Armarios neumáticos GN2 con HMI, mangueras en catenaria, focos fijos y placas WLL."""
    # Poste de barrera vehicular en suelo (Z = 0.00..1.10 m) con muñón externo +X hacia pivote [5.36, -1.92, 1.02]
    geo.add_beveled_box(
        bm, center=(5.15, -1.92, 0.55), dims=(0.20, 0.20, 1.10),
        bevel_width=0.006, bevel_segments=1, mat_idx=mi["caution_yellow"],
    )
    geo.add_cylinder_between(
        bm, (5.24, -1.92, 1.02), (5.32, -1.92, 1.02),
        r0=0.032, segs=lod.small_segs, bevel_caps=0.002, mat_idx=mi["cast_iron"],
    )
    # Soportes de barra basculante de focos bajo viga anular -X con cojinete exterior (|Y| = 1.157..1.213 m)
    for sy in (-1.0, 1.0):
        geo.add_beveled_box(
            bm, center=(-4.55, sy * 1.185, 3.98), dims=(0.30, 0.06, 0.54),
            bevel_width=0.004, bevel_segments=1, mat_idx=mi["structural_steel"],
        )
        geo.add_beveled_box(
            bm, center=(-4.42, sy * 1.185, 3.65), dims=(0.10, 0.056, 0.12),
            bevel_width=0.004, bevel_segments=1, mat_idx=mi["cast_iron"],
        )

    # 8 luminarias LED fijas perimetrales bajo el anillo portante (Z = 4.18 m)
    for ang_d in (45.0, 90.0, 135.0, 225.0, 270.0, 315.0):
        a = math.radians(ang_d)
        ca, sa = math.cos(a), math.sin(a)
        geo.add_beveled_box(
            bm, center=(4.85 * ca, 4.85 * sa, 4.17), dims=(0.22, 0.34, 0.12),
            rot_euler=(0.0, 0.35, a), bevel_width=0.005, bevel_segments=1,
            mat_idx=mi["spacex_slate"],
        )
        geo.add_beveled_box(
            bm, center=(4.78 * ca, 4.78 * sa, 4.15), dims=(0.03, 0.28, 0.09),
            rot_euler=(0.0, 0.35, a), bevel_width=0.002, bevel_segments=1,
            mat_idx=mi["led_amber"],
        )

    # Doble armario neumático / GN2 en cubierta (en +Y y -Y, Z = 4.65..5.65 m < 5.75 m)
    for ang_d in (90.0, -135.0):
        a = math.radians(ang_d)
        ca, sa = math.cos(a), math.sin(a)
        cx, cy = 5.12 * ca, 5.12 * sa
        geo.add_beveled_box(
            bm, center=(cx, cy, 5.15), dims=(0.36, 0.72, 0.98),
            rot_euler=(0.0, 0.0, a), bevel_width=0.010, bevel_segments=1,
            mat_idx=mi["spacex_white"],
        )
        # Pantalla HMI + LED estado verde + 3 válvulas latón
        geo.add_beveled_box(
            bm, center=(cx - 0.185 * ca, cy - 0.185 * sa, 5.32), dims=(0.02, 0.28, 0.20),
            rot_euler=(0.0, 0.0, a), bevel_width=0.002, bevel_segments=1,
            mat_idx=mi["hmi_screen"],
        )
        geo.add_cylinder_between(
            bm, (cx - 0.185 * ca, cy - 0.185 * sa, 5.50),
            (cx - 0.21 * ca, cy - 0.21 * sa, 5.50),
            r0=0.022, segs=8, mat_idx=mi["led_green"],
        )
        for dv in (-0.18, 0.0, 0.18):
            vx = cx - 0.19 * ca - dv * sa
            vy = cy - 0.19 * sa + dv * ca
            geo.add_cylinder_between(
                bm, (vx, vy, 4.92), (vx - 0.07 * ca, vy - 0.07 * sa, 4.92),
                r0=0.022, segs=6, bevel_caps=0.002, mat_idx=mi["brass"],
            )
            geo.add_catenary_hose(
                bm, (vx - 0.07 * ca, vy - 0.07 * sa, 4.92),
                (4.65 * ca - dv * sa, 4.65 * sa + dv * ca, 4.66),
                sag=0.14, radius=0.015,
                segs_length=lod.hose_len_segs, segs_radial=lod.hose_rad_segs,
                mat_hose_idx=mi["rubber_hose"], mat_fitting_idx=mi["brass"],
            )

    # Carteles WLL y señalización de seguridad montados a ras en caras exteriores de columnas del pórtico +X (±24.5°)
    for ang_d, mat_key in ((24.5, "wll_plate"), (-24.5, "safety_sign")):
        a = math.radians(ang_d)
        r_sign = 5.233
        geo.add_beveled_box(
            bm, center=(r_sign * math.cos(a), r_sign * math.sin(a), 2.45),
            dims=(0.025, 0.48, 0.34), rot_euler=(0.0, 0.0, a),
            bevel_width=0.004, bevel_segments=1, mat_idx=mi[mat_key],
        )


def _build_single_profile(profile: str) -> Tuple[Path, Path | None]:
    prof = profile.upper()
    lod = _get_lod(prof)

    geo.setup_metric_scene(clear_scene=True)
    coll, root = geo.create_asset_hierarchy(ASSET_ID, clear_existing=True)
    mat_list, mi = _build_materials(prof)

    # 1. Subconjuntos fijos bajo Root
    bm_cols = bmesh.new()
    _build_columns_and_bracing(bm_cols, lod, mi)
    geo.finish_bmesh_to_object(
        "MCH_25_HColumns_And_Bracing", bm_cols, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=UV_SCALE, sharp_angle_deg=35.0,
    )

    bm_girder = bmesh.new()
    _build_dodecagonal_ring_girder(bm_girder, lod, mi)
    geo.finish_bmesh_to_object(
        "MCH_25_Dodecagonal_Ring_Girder", bm_girder, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=UV_SCALE, sharp_angle_deg=35.0,
    )

    bm_saddles = bmesh.new()
    _build_aft_skirt_saddles_and_clamps(bm_saddles, lod, mi)
    geo.finish_bmesh_to_object(
        "MCH_25_AftSkirt_Saddles_And_Clamps_12x", bm_saddles, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=UV_SCALE, sharp_angle_deg=35.0,
    )

    bm_deck = bmesh.new()
    _build_perforated_grating_deck(bm_deck, lod, mi)
    geo.finish_bmesh_to_object(
        "MCH_25_Perforated_Grating_Deck", bm_deck, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=UV_SCALE, sharp_angle_deg=35.0,
    )

    bm_rails = bmesh.new()
    _build_handrails_and_stair_tower(bm_rails, lod, mi)
    geo.finish_bmesh_to_object(
        "MCH_25_Handrails_And_StairTower", bm_rails, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=UV_SCALE, sharp_angle_deg=35.0,
    )

    bm_mani = bmesh.new()
    _build_manifolds_floodlights_placards(bm_mani, lod, mi)
    geo.finish_bmesh_to_object(
        "MCH_25_Manifolds_Floodlights_Placards", bm_mani, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=UV_SCALE, sharp_angle_deg=35.0,
    )

    # 2. Subconjuntos articulados bajo CTRL_* Empties
    ctrl_walk = geo.create_ctrl_empty(
        "CTRL_RetractableWalkways", location=(-4.35, 0.0, 4.58),
        coll=coll, parent=root, display_type="ARROWS", size=0.45,
    )
    con_w = ctrl_walk.constraints.new(type="LIMIT_LOCATION")
    con_w.owner_space = "LOCAL"
    con_w.use_min_x = True
    con_w.use_max_x = True
    con_w.min_x = -4.35
    con_w.max_x = -2.20
    _build_retractable_service_bridge(lod, mi, mat_list, coll, ctrl_walk)

    ctrl_lights = geo.create_ctrl_empty(
        "CTRL_PitFloodlights_Tilt", location=(-4.42, 0.0, 3.65),
        coll=coll, parent=root, display_type="ARROWS", size=0.35,
    )
    con_l = ctrl_lights.constraints.new(type="LIMIT_ROTATION")
    con_l.owner_space = "LOCAL"
    con_l.use_limit_y = True
    con_l.min_y = math.radians(-45.0)
    con_l.max_y = math.radians(45.0)
    _build_pit_floodlights_tilt(lod, mi, mat_list, coll, ctrl_lights)

    ctrl_gate = geo.create_ctrl_empty(
        "CTRL_AccessGate", location=(4.30, -3.18, 4.680),
        coll=coll, parent=root, display_type="ARROWS", size=0.35,
    )
    con_g = ctrl_gate.constraints.new(type="LIMIT_ROTATION")
    con_g.owner_space = "LOCAL"
    con_g.use_limit_z = True
    con_g.min_z = math.radians(-90.0)
    con_g.max_z = math.radians(0.0)

    ctrl_barrier = geo.create_ctrl_empty(
        "CTRL_PitEntry_BarrierArm", location=(5.36, -1.92, 1.02),
        coll=coll, parent=root, display_type="ARROWS", size=0.35,
    )
    ctrl_barrier.rotation_euler = (0.0, 0.0, math.pi)
    con_b = ctrl_barrier.constraints.new(type="LIMIT_ROTATION")
    con_b.owner_space = "LOCAL"
    con_b.use_limit_x = True
    con_b.min_x = math.radians(0.0)
    con_b.max_x = math.radians(85.0)

    _build_access_gate_and_barrier(lod, mi, mat_list, coll, ctrl_gate, ctrl_barrier)

    # Aterrizar en Z = 0.000 m y limpiar materiales duplicados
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
