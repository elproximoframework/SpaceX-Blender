#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_16_nosecone_stretch_jig.py
====================================
Generador paramétrico 100 % original en Python/BMesh (Blender 5.1.2) para:
  MCH_16_nosecone_stretch_jig — Jig vertical de conformado y ensamblaje de ojiva
  Ship V3 (Ø 9.00 m x 13.7002 m) + pórtico superior de inserción de Header Tanks.

Perfiles soportados (--profile CINEMA|WEBGL|BOTH, por defecto BOTH):
  - CINEMA (Perfil B): Blender/starbase/machinery_library/W3_domos_prensas/MCH_16_nosecone_stretch_jig.blend
  - WEBGL  (Perfil A): web_simulador/models/starbase/machinery/MCH_16_nosecone_stretch_jig.glb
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
from mathutils import Matrix, Vector

_HERE = Path(__file__).resolve().parent
_SCRIPTS_DIR = _HERE.parent
for _p in (str(_SCRIPTS_DIR), str(_HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import config_paths  # noqa: E402
import machinery_geo_utils as geo  # noqa: E402
import machinery_pbr_kit as pbr  # noqa: E402

ASSET_ID = "MCH_16_nosecone_stretch_jig"
FAMILY = "W3"

# Perfil exacto de ojiva Ship V3 extraído de ship_v3_modular.blend (SHIP_MOD_07_NC_Root)
R_NC_BASE = 4.5000
Z_DATUM = 0.6500  # Cota del anillo datum base sobre el pavimento Z = 0.000 m
GANTRY_PIVOT_Z = 14.8600  # Cota de apoyo del pórtico superior sobre las 8 columnas

NC_PROFILE_POINTS: Tuple[Tuple[float, float], ...] = (
    (0.000, 4.5000),
    (0.367, 4.4941),
    (0.733, 4.4805),
    (1.100, 4.4607),
    (1.467, 4.4355),
    (1.833, 4.4052),
    (2.200, 4.3700),
    (2.567, 4.3302),
    (2.933, 4.2859),
    (3.300, 4.2371),
    (3.667, 4.1840),
    (4.033, 4.1265),
    (4.400, 4.0648),
    (4.767, 3.9987),
    (5.133, 3.9283),
    (5.500, 3.8535),
    (5.867, 3.7743),
    (6.233, 3.6905),
    (6.600, 3.6022),
    (6.967, 3.5091),
    (7.333, 3.4111),
    (7.700, 3.3080),
    (8.067, 3.1997),
    (8.433, 3.0857),
    (8.800, 2.9659),
    (9.150, 2.8456),
    (9.500, 2.7191),
    (9.850, 2.5859),
    (10.200, 2.4453),
    (10.550, 2.2964),
    (10.900, 2.1379),
    (11.242, 1.9725),
    (11.583, 1.7941),
    (11.925, 1.5989),
    (12.267, 1.3803),
    (12.608, 1.1223),
    (12.950, 0.7200),
    (13.013, 0.7172),
    (13.075, 0.7095),
    (13.138, 0.6965),
    (13.200, 0.6781),
    (13.263, 0.6537),
    (13.325, 0.6226),
    (13.388, 0.5839),
    (13.450, 0.5357),
    (13.513, 0.4753),
    (13.575, 0.3972),
    (13.638, 0.2871),
    (13.7002, 0.0000),
)

# Niveles de trabajo y sujeción (z_nc sobre base de ojiva)
LEVEL_SPECS: Tuple[Tuple[int, float, bool, int], ...] = (
    # (nivel_idx, z_nc_m, has_walkway, clamp_count)
    (1, 0.000, True, 16),
    (2, 2.200, False, 16),
    (3, 4.400, True, 8),
    (4, 6.600, False, 8),
    (5, 8.800, True, 8),
    (6, 10.900, True, 8),
    (7, 12.950, False, 0),
)

# Huella octogonal alineada a ejes: caras planas en X=±5.228 m, Y=±5.228 m
# Con radio de barandilla 0.022 m -> envolvente exterior exacta ±5.250 m (10.500 x 10.500 m)
OUTER_FLAT_HALF = 5.228
OUTER_CORNER_K = 2.1655  # 5.228 * tan(22.5°)
COL_OCT_R = 4.920  # 8 columnas rotadas 22.5° -> (±4.545, ±1.883) y (±1.883, ±4.545)


def nosecone_outer_radius(z_nc: float) -> float:
    """Radio exterior de acero 304L de la ojiva V3 en z_nc [0, 13.7002 m] (interpolación exacta)."""
    if z_nc <= NC_PROFILE_POINTS[0][0]:
        return NC_PROFILE_POINTS[0][1]
    if z_nc >= NC_PROFILE_POINTS[-1][0]:
        return NC_PROFILE_POINTS[-1][1]
    for i in range(len(NC_PROFILE_POINTS) - 1):
        z0, r0 = NC_PROFILE_POINTS[i]
        z1, r1 = NC_PROFILE_POINTS[i + 1]
        if z0 <= z_nc <= z1:
            t = (z_nc - z0) / max(1e-9, z1 - z0)
            return r0 + t * (r1 - r0)
    return 0.0


def nosecone_slope_dr_dz(z_nc: float) -> float:
    """Pendiente local dR/dz (negativa en ojiva ascendente) para orientar las zapatas."""
    za = max(0.0, z_nc - 0.15)
    zb = min(13.60, z_nc + 0.15)
    return (nosecone_outer_radius(zb) - nosecone_outer_radius(za)) / max(1e-6, zb - za)


def _octagon_vertices(half_flat: float, z: float) -> List[Tuple[float, float, float]]:
    """8 vértices CCW de octógono regular con caras planas en ±X y ±Y."""
    k = half_flat * math.tan(math.radians(22.5))
    return [
        (half_flat, -k, z),
        (half_flat, k, z),
        (k, half_flat, z),
        (-k, half_flat, z),
        (-half_flat, k, z),
        (-half_flat, -k, z),
        (-k, -half_flat, z),
        (k, -half_flat, z),
    ]


def _column_positions() -> List[Tuple[float, float]]:
    """8 columnas principales rotadas 22.5° dejando portales libres en ±X y ±Y."""
    pts: List[Tuple[float, float]] = []
    for i in range(8):
        ang = math.radians(22.5 + 45.0 * i)
        pts.append((COL_OCT_R * math.cos(ang), COL_OCT_R * math.sin(ang)))
    return pts


def _is_catch_pin_zone(ang_rad: float, z_nc: float) -> bool:
    """Reserva ±X (0°/180°, ±18°) en niveles 1-2 para herrajes NC_V3_Catch_Pin_Hero_L/R."""
    if z_nc > 2.40:
        return False
    ca = abs(math.cos(ang_rad))
    return ca > math.cos(math.radians(17.5))


def _add_closed_annulus_sector(
    bm: bmesh.types.BMesh,
    r_in: float,
    r_out: float,
    z0: float,
    z1: float,
    a0: float,
    a1: float,
    segs: int,
    mat_idx: int,
) -> None:
    """Sector anular estanco sin vértices colgantes."""
    closed = abs((a1 - a0) - 2.0 * math.pi) < 1e-4
    steps = max(3, segs)
    loops: List[Tuple[bmesh.types.BMVert, bmesh.types.BMVert, bmesh.types.BMVert, bmesh.types.BMVert]] = []
    n_pts = steps if closed else steps + 1
    for i in range(n_pts):
        a = a0 + (a1 - a0) * (i / steps)
        ca, sa = math.cos(a), math.sin(a)
        loops.append(
            (
                bm.verts.new((r_in * ca, r_in * sa, z0)),
                bm.verts.new((r_out * ca, r_out * sa, z0)),
                bm.verts.new((r_out * ca, r_out * sa, z1)),
                bm.verts.new((r_in * ca, r_in * sa, z1)),
            )
        )
    faces: List[bmesh.types.BMFace] = []
    if not closed:
        faces.append(bm.faces.new((loops[0][0], loops[0][1], loops[0][2], loops[0][3])))
        faces.append(bm.faces.new((loops[-1][3], loops[-1][2], loops[-1][1], loops[-1][0])))
    for i in range(steps):
        ni = (i + 1) % steps if closed else i + 1
        a_ib, a_ob, a_ot, a_it = loops[i]
        b_ib, b_ob, b_ot, b_it = loops[ni]
        faces.append(bm.faces.new((a_ib, b_ib, b_ob, a_ob)))
        faces.append(bm.faces.new((a_ot, b_ot, b_it, a_it)))
        faces.append(bm.faces.new((a_ob, b_ob, b_ot, a_ot)))
        faces.append(bm.faces.new((a_it, b_it, b_ib, a_ib)))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True


def _add_octagonal_walkway_deck(
    bm: bmesh.types.BMesh,
    r_inner: float,
    outer_half: float,
    z_top: float,
    thick: float,
    segs_arc: int,
    mat_deck_idx: int,
    mat_trim_idx: int,
    notch_catch_pins: bool = False,
) -> None:
    """Construye una plataforma octogonal estanca alrededor de la ojiva con viga borde."""
    outer_pts = _octagon_vertices(outer_half, z_top)
    z_bot = z_top - thick
    # Construimos 8 trapecios radiales (entre cada lado del octógono y arco interior)
    for edge_i in range(8):
        p_a = Vector(outer_pts[edge_i])
        p_b = Vector(outer_pts[(edge_i + 1) % 8])
        # Lados 0 (entre +X,-k y +X,+k) y 4 (entre -X,+k y -X,-k) corresponden a ±X
        is_x_portal = edge_i in (0, 4)
        ang_a = math.atan2(p_a.y, p_a.x)
        ang_b = math.atan2(p_b.y, p_b.x)
        # Unwrap ang_b
        while ang_b < ang_a - math.pi:
            ang_b += 2.0 * math.pi
        while ang_b > ang_a + math.pi:
            ang_b -= 2.0 * math.pi

        sub = max(6, segs_arc // 8)
        r_in_eff = max(r_inner, 4.98 if (notch_catch_pins and is_x_portal) else r_inner)
        if r_in_eff >= outer_half - 0.16:
            # En portal de catch pin dejamos solo el borde exterior pasante
            r_in_eff = outer_half - 0.24

        quad_strips: List[Tuple[bmesh.types.BMVert, bmesh.types.BMVert, bmesh.types.BMVert, bmesh.types.BMVert]] = []
        for s in range(sub + 1):
            t = s / sub
            po = p_a.lerp(p_b, t)
            ang = ang_a + (ang_b - ang_a) * t
            pi = Vector((r_in_eff * math.cos(ang), r_in_eff * math.sin(ang), z_top))
            quad_strips.append(
                (
                    bm.verts.new((pi.x, pi.y, z_bot)),
                    bm.verts.new((po.x, po.y, z_bot)),
                    bm.verts.new((po.x, po.y, z_top)),
                    bm.verts.new((pi.x, pi.y, z_top)),
                )
            )
        faces: List[bmesh.types.BMFace] = []
        faces.append(bm.faces.new(quad_strips[0]))
        faces.append(bm.faces.new(list(reversed(quad_strips[-1]))))
        for s in range(sub):
            a_ib, a_ob, a_ot, a_it = quad_strips[s]
            b_ib, b_ob, b_ot, b_it = quad_strips[s + 1]
            faces.append(bm.faces.new((a_ib, b_ib, b_ob, a_ob)))
            faces.append(bm.faces.new((a_ot, b_ot, b_it, a_it)))
            faces.append(bm.faces.new((a_ob, b_ob, b_ot, a_ot)))
            faces.append(bm.faces.new((a_it, b_it, b_ib, a_ib)))
        bmesh.ops.recalc_face_normals(bm, faces=faces)
        for f in faces:
            f.material_index = mat_deck_idx
            f.smooth = False

        # Viga perimetral en C bajo el borde del octógono
        mid_z = z_top - 0.12
        geo.add_structural_beam(
            bm,
            (p_a.x * 0.985, p_a.y * 0.985, mid_z),
            (p_b.x * 0.985, p_b.y * 0.985, mid_z),
            profile="C",
            height=0.18,
            width=0.08,
            web_t=0.010,
            flange_t=0.012,
            bevel_width=0.0,
            mat_idx=mat_trim_idx,
        )


def _parent_to_ctrl_preserving_world(
    obj: bpy.types.Object,
    ctrl_obj: bpy.types.Object,
) -> None:
    """Emparenta un objeto al Empty CTRL manteniendo sus coordenadas mundiales exactas."""
    bpy.context.view_layer.update()
    ctrl_world = ctrl_obj.matrix_world.translation.copy()
    obj.parent = ctrl_obj
    obj.matrix_parent_inverse = Matrix.Identity(4)
    obj.location = (-ctrl_world.x, -ctrl_world.y, -ctrl_world.z)


def _add_ctrl_limits(
    ctrl_obj: bpy.types.Object,
    loc_limits: Dict[str, Tuple[float, float]] | None = None,
    rot_limits_deg: Dict[str, Tuple[float, float]] | None = None,
) -> None:
    if loc_limits:
        con = ctrl_obj.constraints.new(type="LIMIT_LOCATION")
        con.owner_space = "LOCAL"
        for ax, (lo, hi) in loc_limits.items():
            setattr(con, f"use_min_{ax}", True)
            setattr(con, f"use_max_{ax}", True)
            setattr(con, f"min_{ax}", float(lo))
            setattr(con, f"max_{ax}", float(hi))
    if rot_limits_deg:
        con = ctrl_obj.constraints.new(type="LIMIT_ROTATION")
        con.owner_space = "LOCAL"
        for ax, (lo, hi) in rot_limits_deg.items():
            setattr(con, f"use_limit_{ax}", True)
            setattr(con, f"min_{ax}", math.radians(float(lo)))
            setattr(con, f"max_{ax}", math.radians(float(hi)))


def build_asset(profile: str = "CINEMA", detail_level: str = "CINEMA") -> Tuple[bpy.types.Collection, bpy.types.Object]:
    """Construye MCH_16_nosecone_stretch_jig en la escena activa."""
    prof = profile.upper()
    det = detail_level.upper()
    is_hi = det == "CINEMA"

    geo.setup_metric_scene(clear_scene=True)
    mats = pbr.build_machinery_materials(profile=prof)
    mats["rubber_pad"] = pbr.make_rubber_mat("MCH_Mat_Rubber_Pad", variant="pad", profile=prof)
    mats["led_white"] = pbr.make_emissive_hmi_mat("MCH_Mat_LED_White", variant="led_white", profile=prof)

    coll, root_obj = geo.create_asset_hierarchy(ASSET_ID, clear_existing=False)

    # Controladores CTRL_Empty con pivotes estáticos para que rest_pose=0.0 sea location=(0,0,0)
    piv_platforms = geo.create_ctrl_empty(
        "MCH_16_Platforms_Pivot",
        location=(0.0, 0.0, Z_DATUM),
        coll=coll,
        parent=root_obj,
        display_type="PLAIN_AXES",
        size=0.35,
    )
    ctrl_platforms = geo.create_ctrl_empty(
        "CTRL_LevelPlatforms_Adjust",
        location=(0.0, 0.0, 0.0),
        coll=coll,
        parent=piv_platforms,
        display_type="ARROWS",
        size=0.55,
    )
    _add_ctrl_limits(ctrl_platforms, loc_limits={"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (-0.15, 0.25)})

    piv_gantry = geo.create_ctrl_empty(
        "MCH_16_Gantry_Pivot",
        location=(0.0, 0.0, GANTRY_PIVOT_Z),
        coll=coll,
        parent=root_obj,
        display_type="PLAIN_AXES",
        size=0.35,
    )
    ctrl_gantry_z = geo.create_ctrl_empty(
        "CTRL_HeaderGantry_Z",
        location=(0.0, 0.0, 0.0),
        coll=coll,
        parent=piv_gantry,
        display_type="ARROWS",
        size=0.55,
    )
    _add_ctrl_limits(ctrl_gantry_z, loc_limits={"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (-0.30, 0.50)})

    piv_hoist = geo.create_ctrl_empty(
        "MCH_16_Hoist_Pivot",
        location=(0.0, 0.0, -0.10),  # world Z = GANTRY_PIVOT_Z - 0.10 m bajo CTRL_HeaderGantry_Z
        coll=coll,
        parent=ctrl_gantry_z,
        display_type="PLAIN_AXES",
        size=0.30,
    )
    ctrl_hoist_y = geo.create_ctrl_empty(
        "CTRL_HeaderHoist_Y",
        location=(0.0, 0.0, 0.0),
        coll=coll,
        parent=piv_hoist,
        display_type="ARROWS",
        size=0.45,
    )
    _add_ctrl_limits(ctrl_hoist_y, loc_limits={"x": (0.0, 0.0), "y": (-2.20, 2.20), "z": (0.0, 0.0)})

    col_pts = _column_positions()
    segs_ring = 48 if is_hi else 32
    chord_k = 1.0 / math.cos(math.pi / segs_ring)
    segs_cyl = 10 if is_hi else 6
    segs_hose = 10 if is_hi else 6
    segs_hose_rad = 6 if is_hi else 5
    bevel_w = 0.006 if is_hi else 0.0
    bevel_seg = 1

    # ==========================================================================
    # 1. BASE DATUM SPIDER & Z=0.000 ANCHOR PADS (estático bajo Root)
    # ==========================================================================
    bm_base = bmesh.new()
    base_mats = [
        mats["spacex_slate"],      # 0
        mats["structural_steel"],  # 1
        mats["galvanized"],        # 2
        mats["hazard_stripes"],    # 3
        mats["chrome_rod"],        # 4
    ]

    # Anillo maestro Datum Ring a Z = Z_DATUM (0.65 m), cuerdas libres > 4.500 m
    _add_closed_annulus_sector(
        bm_base, 4.525 * chord_k, 4.860, Z_DATUM - 0.16, Z_DATUM + 0.04, 0.0, 2.0 * math.pi, segs_ring, mat_idx=1
    )
    # Labio de apoyo mecanizado superior para base de ojiva Ø 9.00 m (holgura 2 mm bajo Z_DATUM)
    _add_closed_annulus_sector(
        bm_base, 4.435, 4.560, Z_DATUM - 0.04, Z_DATUM - 0.002, 0.0, 2.0 * math.pi, segs_ring, mat_idx=4
    )

    # 8 zapatas de anclaje al suelo Z=0.000 + vigas radiales + cartelas + gatos niveladores
    for i, (cx, cy) in enumerate(col_pts):
        ang = math.atan2(cy, cx)
        ux, uy = math.cos(ang), math.sin(ang)
        # Zapata de acero macizo apoyada exactamente en Z=0.000
        geo.add_beveled_box(
            bm_base,
            (cx, cy, 0.030),
            (0.66, 0.66, 0.060),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.006,
            bevel_segments=1,
            mat_idx=0,
        )
        # 4 pernos M36 de cimentación por zapata
        n_bolts = 4 if is_hi else 2
        for bx in (-0.24, 0.24):
            for by in (-0.24, 0.24):
                if n_bolts == 2 and bx * by < 0:
                    continue
                px = cx + bx * ux - by * uy
                py = cy + bx * uy + by * ux
                geo.add_hex_bolt(
                    bm_base,
                    (px, py, 0.060),
                    normal=(0.0, 0.0, 1.0),
                    bolt_radius=0.024,
                    head_height=0.022,
                    with_washer=True,
                    mat_idx=2,
                )

        # Viga radial I-beam desde R=2.80 m hasta R=4.95 m sobre el suelo
        geo.add_structural_beam(
            bm_base,
            (ux * 2.85, uy * 2.85, 0.20),
            (ux * 4.92, uy * 4.92, 0.20),
            profile="I",
            height=0.36,
            width=0.20,
            web_t=0.016,
            flange_t=0.022,
            bevel_width=0.0,
            mat_idx=0,
        )
        # Pedestal interior en R=3.00 m apoyado en Z=0.000
        geo.add_beveled_box(
            bm_base,
            (ux * 3.00, uy * 3.00, 0.025),
            (0.42, 0.42, 0.050),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.004,
            bevel_segments=1,
            mat_idx=3,
        )
        # Gato vertical hasta el datum ring
        geo.add_cylinder_between(
            bm_base,
            (ux * 4.65, uy * 4.65, 0.36),
            (ux * 4.65, uy * 4.65, Z_DATUM - 0.16),
            r0=0.085,
            segs=segs_cyl,
            bevel_caps=0.008,
            mat_idx=4,
        )

    # Anillo estabilizador interior R=3.00 m sobre pavimento (permitiendo paso humano)
    oct_in = _octagon_vertices(3.05, 0.18)
    for i in range(8):
        p0, p1 = oct_in[i], oct_in[(i + 1) % 8]
        geo.add_structural_beam(
            bm_base, p0, p1, profile="RHS", height=0.22, width=0.14, web_t=0.012, bevel_width=0.0, mat_idx=1
        )

    geo.finish_bmesh_to_object(
        "MCH_16_Base_Datum_Spider",
        bm_base,
        base_mats,
        coll,
        parent=root_obj,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.5,
    )

    # ==========================================================================
    # 2. EXOESQUELETO DE 8 COLUMNAS, ARRIOSTRAMIENTO Y ESCALERA ENJAULADA
    # ==========================================================================
    bm_tower = bmesh.new()
    tower_mats = [
        mats["spacex_slate"],      # 0
        mats["structural_steel"],  # 1
        mats["caution_yellow"],    # 2
        mats["galvanized"],        # 3
        mats["hazard_stripes"],    # 4
    ]

    z_bay_levels = [0.65, 2.85, 5.05, 7.25, 9.45, 11.55, 13.60, GANTRY_PIVOT_Z]
    # 8 columnas verticales en H (HEB 240)
    for cx, cy in col_pts:
        ang = math.degrees(math.atan2(cy, cx))
        geo.add_structural_beam(
            bm_tower,
            (cx, cy, 0.060),
            (cx, cy, GANTRY_PIVOT_Z),
            profile="H",
            height=0.24,
            width=0.24,
            web_t=0.014,
            flange_t=0.018,
            roll_deg=ang,
            bevel_width=0.0,
            mat_idx=0,
        )
        # Placa de empalme intermedia a Z=7.25 m
        if is_hi:
            geo.add_beveled_box(
                bm_tower, (cx, cy, 7.25), (0.30, 0.30, 0.14), rot_euler=(0, 0, math.radians(ang)), bevel_width=0.004, bevel_segments=1, mat_idx=1
            )

    # Vigas horizontales de enlace y arriostramiento X/K entre columnas
    for bay_idx in range(len(z_bay_levels) - 1):
        za = z_bay_levels[bay_idx]
        zb = z_bay_levels[bay_idx + 1]
        for i in range(8):
            c0 = col_pts[i]
            c1 = col_pts[(i + 1) % 8]
            # Viga horizontal perimetral en cota zb
            geo.add_structural_beam(
                bm_tower,
                (c0[0], c0[1], zb - 0.10),
                (c1[0], c1[1], zb - 0.10),
                profile="I",
                height=0.20,
                width=0.12,
                web_t=0.010,
                flange_t=0.014,
                bevel_width=0.0,
                mat_idx=1,
            )
            # Dejar portales ±X (i==7) y -Y (i==5) libres en planta baja (bay 0) para acceso/catch-pins
            if bay_idx == 0 and i in (3, 5, 7):
                continue
            # Arriostramiento diagonal en cruceta alterna (4 caras alternas para visibilidad interior)
            if (i + bay_idx) % 2 == 0:
                geo.add_structural_beam(
                    bm_tower,
                    (c0[0], c0[1], za + 0.06),
                    (c1[0], c1[1], zb - 0.16),
                    profile="RHS",
                    height=0.11,
                    width=0.11,
                    web_t=0.008,
                    bevel_width=0.0,
                    mat_idx=0,
                )
                if is_hi or bay_idx in (1, 3, 5):
                    geo.add_structural_beam(
                        bm_tower,
                        (c1[0], c1[1], za + 0.06),
                        (c0[0], c0[1], zb - 0.16),
                        profile="RHS",
                        height=0.11,
                        width=0.11,
                        web_t=0.008,
                        bevel_width=0.0,
                        mat_idx=0,
                    )

    # Escalera vertical enjaulada en cara -Y alineada con puerta de acceso en Nivel 1 (X=1.15, Y=-4.62)
    # Jaula dentro de Y >= -5.23 m para mantener profundidad exacta 10.50 m y tope <= 15.25 m
    geo.add_caged_ladder(
        bm_tower,
        p_bottom=(1.15, -4.62, 0.00),
        height=14.25,
        facing=(0.0, -1.0, 0.0),
        width=0.46,
        rung_spacing=0.36 if is_hi else 0.48,
        cage_start_z=2.20,
        cage_radius=0.33,
        mat_rail_idx=2,
        mat_cage_idx=4,
    )

    # Vigas apoyo transversales del pórtico superior en Y = ±4.54 m entre columnas (±1.883, ±4.545)
    for sy in (-1.0, 1.0):
        geo.add_structural_beam(
            bm_tower,
            (-2.05, sy * 4.54, GANTRY_PIVOT_Z - 0.13),
            (2.05, sy * 4.54, GANTRY_PIVOT_Z - 0.13),
            profile="I",
            height=0.26,
            width=0.18,
            web_t=0.014,
            flange_t=0.020,
            bevel_width=0.0,
            mat_idx=1,
        )

    geo.finish_bmesh_to_object(
        "MCH_16_Octagonal_Tower_And_Ladder",
        bm_tower,
        tower_mats,
        coll,
        parent=root_obj,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.5,
    )

    # ==========================================================================
    # 3. PLATAFORMAS ESCALONADAS, ANILLOS DE OJIVA Y BARANDILLAS (CTRL_LevelPlatforms_Adjust)
    # ==========================================================================
    bm_decks = bmesh.new()
    deck_mats = [
        mats["galvanized"],        # 0
        mats["structural_steel"],  # 1
        mats["caution_yellow"],    # 2
        mats["hazard_stripes"],    # 3
        mats["spacex_white"],      # 4
    ]

    for lv_idx, z_nc, has_walkway, _ in LEVEL_SPECS:
        z_lv = Z_DATUM + z_nc
        # Evaluar radio máximo de ojiva en la banda vertical del anillo [z_nc - 0.12, z_nc + 0.06]
        r_nc_band = max(
            nosecone_outer_radius(max(0.0, z_nc + dz))
            for dz in (-0.12, -0.06, 0.0, 0.06)
        )

        # Anillo estructural interno de sujeción (holgura radial >= 0.14 m y compensación de cuerda)
        r_ring_in = (r_nc_band + 0.14) * chord_k
        r_ring_out = min(4.78, r_ring_in + 0.28)
        if lv_idx <= 2:
            # En niveles 1-2 omitimos los sectores ±X (±18°) para liberar catch pins (R_max=4.953 m)
            gap_rad = math.radians(19.0)
            _add_closed_annulus_sector(
                bm_decks, r_ring_in, r_ring_out, z_lv - 0.10, z_lv + 0.06,
                gap_rad, math.pi - gap_rad, max(12, segs_ring // 2), mat_idx=1
            )
            _add_closed_annulus_sector(
                bm_decks, r_ring_in, r_ring_out, z_lv - 0.10, z_lv + 0.06,
                math.pi + gap_rad, 2.0 * math.pi - gap_rad, max(12, segs_ring // 2), mat_idx=1
            )
        else:
            _add_closed_annulus_sector(
                bm_decks, r_ring_in, r_ring_out, z_lv - 0.10, z_lv + 0.06,
                0.0, 2.0 * math.pi, segs_ring, mat_idx=1
            )

        # Brazos radiales desde las 8 columnas hasta el anillo interior de ojiva
        if lv_idx >= 2:
            for cx, cy in col_pts:
                ang = math.atan2(cy, cx)
                ux, uy = math.cos(ang), math.sin(ang)
                geo.add_structural_beam(
                    bm_decks,
                    (ux * r_ring_out, uy * r_ring_out, z_lv - 0.04),
                    (cx, cy, z_lv - 0.04),
                    profile="I",
                    height=0.16,
                    width=0.10,
                    web_t=0.009,
                    flange_t=0.012,
                    bevel_width=0.0,
                    mat_idx=1,
                )

        # Plataformas de trabajo con barandillas OSHA 1.10 m en niveles 1, 3, 5, 6
        if has_walkway:
            deck_half = OUTER_FLAT_HALF if lv_idx == 1 else 4.92
            _add_octagonal_walkway_deck(
                bm_decks,
                r_inner=r_ring_in + 0.04,
                outer_half=deck_half,
                z_top=z_lv,
                thick=0.055,
                segs_arc=segs_ring,
                mat_deck_idx=0,
                mat_trim_idx=1,
                notch_catch_pins=(lv_idx == 1),
            )
            # Barandilla perimetral exterior (exacta en ±5.228 m + 0.022 m = ±5.250 m en Nivel 1)
            gr_pts = _octagon_vertices(deck_half, z_lv)
            if lv_idx == 1:
                # Abrir paso limpio de puerta (0.74 m) alineado con la escalera en cara -Y (X=1.15)
                gr_pts_gate = [(1.52, -deck_half, z_lv)] + gr_pts[7:] + gr_pts[:7] + [(0.78, -deck_half, z_lv)]
                geo.add_guardrail(
                    bm_decks,
                    gr_pts_gate,
                    height=1.10,
                    post_spacing=2.15 if is_hi else 2.75,
                    rail_radius=0.022,
                    kickplate_height=0.12,
                    closed_loop=False,
                    mat_rail_idx=2,
                    mat_kick_idx=3,
                )
            else:
                geo.add_guardrail(
                    bm_decks,
                    gr_pts,
                    height=1.10,
                    post_spacing=2.15 if is_hi else 2.75,
                    rail_radius=0.022,
                    kickplate_height=0.12,
                    closed_loop=True,
                    mat_rail_idx=2,
                    mat_kick_idx=3,
                )
            # Barandilla interior de seguridad en niveles altos (5 y 6) donde R_nc es pequeño
            if lv_idx in (5, 6):
                n_gr_in = 16 if is_hi else 12
                r_guard_in = (r_ring_in + 0.10) / math.cos(math.pi / n_gr_in)
                in_pts = [
                    (
                        r_guard_in * math.cos(2.0 * math.pi * k / n_gr_in),
                        r_guard_in * math.sin(2.0 * math.pi * k / n_gr_in),
                        z_lv,
                    )
                    for k in range(n_gr_in)
                ]
                geo.add_guardrail(
                    bm_decks,
                    in_pts,
                    height=1.05,
                    post_spacing=2.10 if is_hi else 2.60,
                    rail_radius=0.018,
                    kickplate_height=0.10,
                    closed_loop=True,
                    mat_rail_idx=2,
                    mat_kick_idx=4,
                )

    obj_decks = geo.finish_bmesh_to_object(
        "MCH_16_Level_Platforms_And_Guardrails",
        bm_decks,
        deck_mats,
        coll,
        parent=ctrl_platforms,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.5,
    )
    _parent_to_ctrl_preserving_world(obj_decks, ctrl_platforms)

    # ==========================================================================
    # 4. 64 ACTUADORES RADIALES TOGGLE CLAMP + ZAPATAS UHMW-PE (CTRL_LevelPlatforms_Adjust)
    # ==========================================================================
    bm_clamps = bmesh.new()
    clamp_mats = [
        mats["caution_yellow"],  # 0 camisa cilindro
        mats["chrome_rod"],      # 1 vástago cromado
        mats["cast_iron"],       # 2 soporte y collarín
        mats["brass"],           # 3 racores SAE
        mats["rubber_pad"],      # 4 zapata UHMW-PE/elastómero
    ]

    for lv_idx, z_nc, _, n_clamps in LEVEL_SPECS:
        if n_clamps <= 0:
            continue
        z_pad_nc = z_nc + 0.24
        z_pad = Z_DATUM + z_pad_nc
        r_pad_nc = nosecone_outer_radius(z_pad_nc)
        dr_dz = nosecone_slope_dr_dz(z_pad_nc)
        # En XYZ Euler, rot_y negativo inclina +Z hacia -X siguiendo la convergencia de la ojiva
        pitch_ang = math.atan2(dr_dz, 1.0)
        nx, nz = math.cos(pitch_ang), -math.sin(pitch_ang)
        for k in range(n_clamps):
            ang = (2.0 * math.pi * k) / n_clamps + math.radians(11.25 if n_clamps == 16 else 22.5)
            if _is_catch_pin_zone(ang, z_nc):
                # Desplazar ligeramente fuera del escote de catch-pins en ±X
                ang += math.radians(16.0 if math.sin(ang) >= 0 else -16.0)
            ux, uy = math.cos(ang), math.sin(ang)
            p_base = (ux * (r_pad_nc + 0.56 * nx), uy * (r_pad_nc + 0.56 * nx), z_pad + 0.56 * nz)
            p_tip = (ux * (r_pad_nc + 0.068 * nx), uy * (r_pad_nc + 0.068 * nx), z_pad + 0.068 * nz)

            # Ménsula de anclaje al anillo
            geo.add_beveled_box(
                bm_clamps,
                (ux * (r_pad_nc + 0.58 * nx), uy * (r_pad_nc + 0.58 * nx), Z_DATUM + z_nc + 0.14),
                (0.24, 0.14, 0.22),
                rot_euler=(0.0, 0.0, ang),
                bevel_width=0.004 if (is_hi and lv_idx <= 2) else 0.0,
                bevel_segments=1,
                mat_idx=2,
            )
            if is_hi:
                # Cilindro hidráulico/neumático radial con puertos SAE en nivel base
                geo.add_hydraulic_cylinder(
                    bm_clamps,
                    p_base=p_base,
                    p_tip=p_tip,
                    bore_radius=0.046,
                    rod_radius=0.024,
                    barrel_ratio=0.58,
                    add_ports=(lv_idx == 1),
                    add_clevis=False,
                    segs=8,
                    mat_barrel_idx=0,
                    mat_rod_idx=1,
                    mat_collar_idx=2,
                    mat_brass_idx=3,
                )
            else:
                # Versión WEBGL paramétrica limpia (sin bevel_caps extra, conserva silueta y 3 materiales)
                v_b, v_t = Vector(p_base), Vector(p_tip)
                v_mid = v_b.lerp(v_t, 0.58)
                geo.add_cylinder_between(bm_clamps, tuple(v_b), tuple(v_mid), r0=0.046, segs=6, bevel_caps=0.0, mat_idx=0)
                geo.add_cylinder_between(bm_clamps, tuple(v_mid), tuple(v_t), r0=0.024, segs=6, bevel_caps=0.0, mat_idx=1)
                geo.add_cylinder_between(
                    bm_clamps,
                    tuple(v_b.lerp(v_t, 0.54)),
                    tuple(v_b.lerp(v_t, 0.62)),
                    r0=0.052,
                    segs=6,
                    bevel_caps=0.0,
                    mat_idx=2,
                )
            # Zapata curva no-marcante UHMW-PE con cara interior a >= +0.023 m normal a la piel 304L
            pad_center = (ux * (r_pad_nc + 0.044 * nx), uy * (r_pad_nc + 0.044 * nx), z_pad + 0.044 * nz)
            geo.add_beveled_box(
                bm_clamps,
                pad_center,
                (0.042, 0.28, 0.17),
                rot_euler=(0.0, pitch_ang, ang),
                bevel_width=0.0,
                bevel_segments=1,
                mat_idx=4,
            )

    obj_clamps = geo.finish_bmesh_to_object(
        "MCH_16_Radial_Toggle_Clamps_64x",
        bm_clamps,
        clamp_mats,
        coll,
        parent=ctrl_platforms,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=1.0,
    )
    _parent_to_ctrl_preserving_world(obj_clamps, ctrl_platforms)

    # ==========================================================================
    # 5. PÓRTICO SUPERIOR HEADER TANK (CTRL_HeaderGantry_Z) & CARRO (CTRL_HeaderHoist_Y)
    # ==========================================================================
    bm_gantry = bmesh.new()
    gantry_mats = [
        mats["caution_yellow"],    # 0
        mats["structural_steel"],  # 1
        mats["spacex_slate"],      # 2
        mats["cast_iron"],         # 3
        mats["rubber_hose"],       # 4
        mats["chrome_rod"],        # 5
        mats["wll_plate"],         # 6
        mats["led_amber"],         # 7
    ]

    # Dos testeros sobre vigas de apoyo en Y = ±4.54 m (Z_apoyo = GANTRY_PIVOT_Z = 14.86 m)
    for sy in (-1.0, 1.0):
        geo.add_beveled_box(
            bm_gantry,
            (0.0, sy * 4.54, 15.03),
            (1.85, 0.38, 0.22),
            bevel_width=bevel_w,
            bevel_segments=bevel_seg,
            mat_idx=2,
        )
        # Ruedas de rodadura del puente apoyadas en Z = 14.86 m
        for sx in (-0.65, 0.65):
            geo.add_cylinder_between(
                bm_gantry,
                (sx, sy * 4.40, 14.95),
                (sx, sy * 4.68, 14.95),
                r0=0.09,
                segs=segs_cyl,
                mat_idx=3,
            )

    # Puente birraíl en Y (X = ±0.85 m, Y in [-4.72, +4.72] m, Z = 15.25 m) sobre testeros
    for sx in (-0.85, 0.85):
        geo.add_structural_beam(
            bm_gantry,
            (sx, -4.72, 15.25),
            (sx, 4.72, 15.25),
            profile="I",
            height=0.28,
            width=0.18,
            web_t=0.015,
            flange_t=0.020,
            bevel_width=0.0,
            mat_idx=0,
        )
    # Bastidor de amarre superior del pórtico + cadena portacables en Y + placas WLL 5.0 T
    geo.add_beveled_box(bm_gantry, (0.0, 0.0, 15.44), (2.05, 1.35, 0.10), bevel_width=bevel_w, bevel_segments=bevel_seg, mat_idx=0)
    # Baliza LED ámbar en coronación Z = 15.570 m (dentro de 15.25 m ±3%)
    geo.add_cylinder_between(bm_gantry, (0.0, 0.0, 15.49), (0.0, 0.0, 15.570), r0=0.080, r1=0.070, segs=segs_cyl, bevel_caps=0.008, mat_idx=7)
    for sx in (-0.96, 0.96):
        geo.add_beveled_box(bm_gantry, (sx, 0.0, 15.25), (0.024, 1.10, 0.22), bevel_width=0.003, bevel_segments=1, mat_idx=6)

    # Cadena portacables articulada a lo largo del puente Y
    geo.add_drag_chain(
        bm_gantry,
        [(1.02, -3.60, 15.41), (1.02, -0.80, 15.41), (1.02, 0.20, 15.46)],
        width=0.14,
        height=0.06,
        link_pitch=0.14 if is_hi else 0.24,
        mat_body_idx=4,
        mat_pin_idx=5,
    )

    obj_gantry = geo.finish_bmesh_to_object(
        "MCH_16_Header_Gantry_Bridge",
        bm_gantry,
        gantry_mats,
        coll,
        parent=ctrl_gantry_z,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.5,
    )
    _parent_to_ctrl_preserving_world(obj_gantry, ctrl_gantry_z)

    # Carro móvil polipasto Y (CTRL_HeaderHoist_Y) — punto más bajo del grillete en Z >= 14.40 m (> ápice 14.3502 m)
    bm_hoist = bmesh.new()
    hoist_mats = [
        mats["miller_blue"],   # 0
        mats["cast_iron"],     # 1
        mats["wire_rope"],     # 2
        mats["caution_yellow"],# 3
        mats["safety_red"],    # 4
        mats["chrome_rod"],    # 5
    ]
    # Bastidor carro suspendido bajo vigas puente (Z_flange = 15.11 m)
    geo.add_beveled_box(bm_hoist, (0.0, 0.0, 15.04), (1.88, 1.05, 0.14), bevel_width=bevel_w, bevel_segments=bevel_seg, mat_idx=0)
    # Tambor de polipasto 5.0 t + motorreductor lateral
    geo.add_cylinder_between(bm_hoist, (-0.52, 0.0, 14.86), (0.52, 0.0, 14.86), r0=0.13, segs=segs_cyl, bevel_caps=0.010 if is_hi else 0.0, mat_idx=1)
    geo.add_cylinder_between(bm_hoist, (0.52, 0.0, 14.86), (0.92, 0.0, 14.86), r0=0.11, segs=segs_cyl, bevel_caps=0.008 if is_hi else 0.0, mat_idx=0)
    # 4 cables de acero bajando al bloque de gancho + vigueta de izado Header Tank
    for sx in (-0.36, 0.36):
        for sy in (-0.16, 0.16):
            geo.add_cylinder_between(bm_hoist, (sx, sy, 14.86), (sx, sy, 14.58), r0=0.014, segs=6, mat_idx=2)
    # Bloque polea + grillete rojo + vigueta cruceta sobre ápice NC_Nose_Cap (Z_min = 14.400 m)
    geo.add_beveled_box(bm_hoist, (0.0, 0.0, 14.51), (1.10, 0.44, 0.14), bevel_width=bevel_w, bevel_segments=bevel_seg, mat_idx=3)
    geo.add_cylinder_between(bm_hoist, (0.0, -0.14, 14.435), (0.0, 0.14, 14.435), r0=0.035, segs=segs_cyl, mat_idx=4)
    geo.add_cylinder_between(bm_hoist, (-0.12, 0.0, 14.435), (0.12, 0.0, 14.435), r0=0.024, segs=segs_cyl, mat_idx=5)

    obj_hoist = geo.finish_bmesh_to_object(
        "MCH_16_Header_Hoist_Trolley",
        bm_hoist,
        hoist_mats,
        coll,
        parent=ctrl_hoist_y,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.5,
    )
    _parent_to_ctrl_preserving_world(obj_hoist, ctrl_hoist_y)

    # ==========================================================================
    # 6. HPU, ARMARIO PLC/HMI, COLECTORES, MANGUERAS Y 16 NIDOS SMR METROLOGÍA
    # ==========================================================================
    bm_ctrl = bmesh.new()
    ctrl_mats = [
        mats["miller_blue"],   # 0
        mats["spacex_white"],  # 1
        mats["spacex_slate"],  # 2
        mats["cast_iron"],     # 3
        mats["chrome_rod"],    # 4
        mats["brass"],         # 5
        mats["rubber_hose"],   # 6
        mats["hmi_screen"],    # 7
        mats["led_green"],     # 8
        mats["led_amber"],     # 9
        mats["led_red"],       # 10
        mats["safety_sign"],   # 11
        mats["wll_plate"],     # 12
    ]

    # Armario PLC / HMI NEMA-4 en (-3.95, -3.95, 0.00) dentro del octógono
    cab_x, cab_y = -3.85, -3.85
    geo.add_beveled_box(bm_ctrl, (cab_x, cab_y, 0.04), (1.10, 0.62, 0.08), bevel_width=0.005, bevel_segments=1, mat_idx=2)
    geo.add_beveled_box(bm_ctrl, (cab_x, cab_y, 0.96), (1.02, 0.56, 1.76), bevel_width=0.010, bevel_segments=bevel_seg, mat_idx=1)
    # Pantalla HMI emisiva en cara -Y
    geo.add_beveled_box(bm_ctrl, (cab_x - 0.14, cab_y - 0.285, 1.32), (0.44, 0.022, 0.30), bevel_width=0.004, bevel_segments=1, mat_idx=7)
    # Seta E-Stop roja y placa de seguridad
    geo.add_cylinder_between(bm_ctrl, (cab_x + 0.26, cab_y - 0.28, 1.18), (cab_x + 0.26, cab_y - 0.34, 1.18), r0=0.045, segs=12, mat_idx=10)
    geo.add_beveled_box(bm_ctrl, (cab_x + 0.24, cab_y - 0.285, 1.48), (0.28, 0.015, 0.18), bevel_width=0.002, bevel_segments=1, mat_idx=11)
    geo.add_beveled_box(bm_ctrl, (cab_x, cab_y - 0.285, 0.62), (0.50, 0.015, 0.20), bevel_width=0.002, bevel_segments=1, mat_idx=12)
    # Baliza tricolor sobre armario
    for idx_led, (lz, m_led) in enumerate(((1.90, 8), (1.98, 9), (2.06, 10))):
        geo.add_cylinder_between(bm_ctrl, (cab_x + 0.36, cab_y, lz - 0.04), (cab_x + 0.36, cab_y, lz + 0.04), r0=0.045, segs=10, mat_idx=m_led)

    # Skid HPU hidráulica en (+3.85, -3.85, 0.00)
    hx, hy = 3.85, -3.85
    geo.add_beveled_box(bm_ctrl, (hx, hy, 0.05), (1.35, 0.90, 0.10), bevel_width=0.006, bevel_segments=1, mat_idx=2)
    geo.add_beveled_box(bm_ctrl, (hx - 0.20, hy, 0.48), (0.82, 0.72, 0.76), bevel_width=0.010, bevel_segments=bevel_seg, mat_idx=0)
    geo.add_cylinder_between(bm_ctrl, (hx + 0.34, hy - 0.18, 0.36), (hx + 0.34, hy + 0.22, 0.36), r0=0.18, segs=segs_cyl, bevel_caps=0.015, mat_idx=3)
    geo.add_beveled_box(bm_ctrl, (hx, hy, 0.94), (0.48, 0.26, 0.16), bevel_width=0.005, bevel_segments=1, mat_idx=5)

    # Colectores verticales + catenarias de mangueras desde HPU y PLC hasta niveles superiores
    # Estrictamente fuera de r_nc(z) + 0.25 m en toda la trayectoria
    riser_cols = (0, 2, 4, 6) if is_hi else (0, 4)
    hose_lvs = (2.85, 5.05, 9.45, 11.55) if is_hi else (2.85, 9.45)
    for col_i in riser_cols:
        cx, cy = col_pts[col_i]
        ang = math.atan2(cy, cx)
        rx = cx - 0.16 * math.cos(ang)
        ry = cy - 0.16 * math.sin(ang)
        r_riser = math.hypot(rx, ry)
        geo.add_cylinder_between(bm_ctrl, (rx, ry, 0.30), (rx, ry, 12.20), r0=0.026, segs=6, mat_idx=4)
        for lv_z in hose_lvs:
            z_sag_nc = max(0.0, (lv_z + 0.15) - Z_DATUM - 0.16)
            r_nc_hose = nosecone_outer_radius(z_sag_nc)
            r_end = max(r_nc_hose + 0.30, r_riser - 0.45)
            geo.add_catenary_hose(
                bm_ctrl,
                (rx, ry, lv_z + 0.15),
                (r_end * math.cos(ang), r_end * math.sin(ang), lv_z + 0.25),
                sag=0.14,
                radius=0.016,
                segs_length=segs_hose,
                segs_radial=segs_hose_rad,
                add_fittings=False,
                mat_hose_idx=6,
                mat_fitting_idx=5,
            )

    # 16 Nidos fiduciales SMR 1.5-in (38.1 mm) Laser Tracker (8 en Nivel 1, 4 en Nivel 3, 4 en Nivel 6)
    smr_specs = [
        (Z_DATUM + 0.08, 4.74, 8),
        (Z_DATUM + 4.40 + 0.08, nosecone_outer_radius(4.40) + 0.30, 4),
        (Z_DATUM + 10.90 + 0.08, nosecone_outer_radius(10.90) + 0.30, 4),
    ]
    for z_smr, r_smr, count in smr_specs:
        for k in range(count):
            a = (2.0 * math.pi * k) / count + math.radians(15.0)
            sx, sy = r_smr * math.cos(a), r_smr * math.sin(a)
            geo.add_cylinder_between(bm_ctrl, (sx, sy, z_smr - 0.06), (sx, sy, z_smr + 0.04), r0=0.026, segs=10, mat_idx=5)
            # Esfera SMR 38.1 mm
            ret = bmesh.ops.create_icosphere(bm_ctrl, subdivisions=2 if is_hi else 1, radius=0.01905)
            for v in ret["verts"]:
                v.co += Vector((sx, sy, z_smr + 0.056))
            for f in ret["verts"][0].link_faces:
                pass
            sph_faces = list({f for v in ret["verts"] for f in v.link_faces})
            for f in sph_faces:
                f.material_index = 4
                f.smooth = True

    geo.finish_bmesh_to_object(
        "MCH_16_HPU_PLC_SMR_And_Hoses",
        bm_ctrl,
        ctrl_mats,
        coll,
        parent=root_obj,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.5,
    )

    # Grounding exacto Z=0.000 m + deduplicación de materiales
    geo.ground_asset_to_z0(root_obj)
    pbr.deduplicate_materials()
    return coll, root_obj


def _export_glb(glb_path: Path) -> None:
    pbr.clamp_materials_for_webgl()
    bpy.context.view_layer.update()
    for o in bpy.context.view_layer.objects:
        o.select_set(o.type == "MESH" and not o.hide_viewport and not o.hide_render)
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


def main() -> int:
    argv = sys.argv[1:]
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--profile", choices=("CINEMA", "WEBGL", "BOTH"), default="BOTH")
    args = ap.parse_args(argv)

    blend_path = Path(config_paths.get_machinery_blend_path(ASSET_ID, FAMILY))
    glb_path = Path(config_paths.get_machinery_glb_path(ASSET_ID))

    if args.profile in ("CINEMA", "BOTH"):
        _, root_b = build_asset(profile="CINEMA", detail_level="CINEMA")
        blend_path.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
        blend_path.with_suffix(".blend1").unlink(missing_ok=True)
        b_bounds = geo.compute_hierarchy_bounds(root_b)
        print(f"[{ASSET_ID}] Saved Perfil B: {blend_path} | bbox={tuple(round(x, 4) for x in b_bounds['size'])}")

    if args.profile in ("WEBGL", "BOTH"):
        _, root_a = build_asset(profile="WEBGL", detail_level="WEBGL")
        _export_glb(glb_path)
        a_bounds = geo.compute_hierarchy_bounds(root_a)
        print(f"[{ASSET_ID}] Exported Perfil A: {glb_path} | bbox={tuple(round(x, 4) for x in a_bounds['size'])}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
