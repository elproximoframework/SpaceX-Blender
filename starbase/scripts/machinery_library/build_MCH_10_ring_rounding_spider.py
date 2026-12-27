#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_10_ring_rounding_spider.py
====================================
Generador paramétrico 100% original (Python/BMesh) en Blender 5.1.2 para
`MCH_10_ring_rounding_spider` (Utillaje araña radial expansiva interna de
redondeo de anillos 304L de Ø 7.20 a Ø 9.00 m).

Especificaciones clave:
  - Envolvente nominal (expandido): 9.000 m (X) x 9.000 m (Y) x 1.850 m (Z),
    base en Z = 0.000 m, origen en (0, 0, 0).
  - 12 brazos radiales a paso de 30° (cardinales 0°, 90°, 180°, 270° en ±X/±Y).
  - Rig `CTRL_Empty`: `CTRL_CentralHub_Z`, `CTRL_RadialArms_Extend` (+ 12 slides).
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

ASSET_ID = "MCH_10_ring_rounding_spider"
FAMILY = "W2"
UV_SCALE = 0.5


@dataclass(frozen=True)
class LODParams:
    profile: str
    cyl_segs: int
    small_cyl_segs: int
    hose_len_segs: int
    hose_rad_segs: int
    shoe_arc_segs: int
    bevel_segs: int
    flange_bolts: int
    bail_ring_segs: int
    bail_tube_segs: int
    with_washer: bool


def _get_lod(profile: str) -> LODParams:
    if profile.upper() == "WEBGL":
        return LODParams(
            profile="WEBGL",
            cyl_segs=10,
            small_cyl_segs=8,
            hose_len_segs=6,
            hose_rad_segs=6,
            shoe_arc_segs=3,
            bevel_segs=1,
            flange_bolts=8,
            bail_ring_segs=16,
            bail_tube_segs=6,
            with_washer=False,
        )
    return LODParams(
        profile="CINEMA",
        cyl_segs=14,
        small_cyl_segs=8,
        hose_len_segs=6,
        hose_rad_segs=6,
        shoe_arc_segs=4,
        bevel_segs=1,
        flange_bolts=8,
        bail_ring_segs=20,
        bail_tube_segs=8,
        with_washer=False,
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
    poly_pad = pbr.make_organic_workshop_mat(
        "MCH_Mat_Polyurethane_Pad",
        hex_color="#D97706",
        roughness=0.46,
        bump_scale=32.0,
        bump_strength=0.04,
        profile=profile,
    )
    mat_map = {
        "spacex_slate": base["spacex_slate"],
        "structural_steel": base["structural_steel"],
        "cast_iron": base["cast_iron"],
        "galvanized": base["galvanized"],
        "caution_yellow": base["caution_yellow"],
        "chrome_rod": base["chrome_rod"],
        "brass": base["brass"],
        "miller_blue": base["miller_blue"],
        "safety_red": base["safety_red"],
        "rubber_hose": base["rubber_hose"],
        "wire_rope": base["wire_rope"],
        "poly_pad": poly_pad,
        "hazard_stripes": base["hazard_stripes"],
        "safety_sign": base["safety_sign"],
        "wll_plate": base["wll_plate"],
        "hmi_screen": base["hmi_screen"],
        "led_green": base["led_green"],
        "led_amber": base["led_amber"],
    }
    keys = list(mat_map.keys())
    return [mat_map[k] for k in keys], {k: i for i, k in enumerate(keys)}


def _add_octagonal_prism(
    bm: bmesh.types.BMesh,
    center_xy: Tuple[float, float],
    z0: float,
    z1: float,
    r0: float,
    r1: float,
    sides: int,
    mat_idx: int,
    phase_deg: float = 15.0,
) -> None:
    cx, cy = center_xy
    bot_verts = []
    top_verts = []
    phase = math.radians(phase_deg)
    for k in range(sides):
        a = phase + (2.0 * math.pi * k) / sides
        ca, sa = math.cos(a), math.sin(a)
        bot_verts.append(bm.verts.new((cx + r0 * ca, cy + r0 * sa, z0)))
        top_verts.append(bm.verts.new((cx + r1 * ca, cy + r1 * sa, z1)))
    faces = [
        bm.faces.new(list(reversed(bot_verts))),
        bm.faces.new(top_verts),
    ]
    for k in range(sides):
        nk = (k + 1) % sides
        faces.append(bm.faces.new((bot_verts[k], bot_verts[nk], top_verts[nk], top_verts[k])))
    geo._recalc_part_normals(bm, faces)
    for f in faces:
        f.material_index = mat_idx


def _add_curved_arc_shell(
    bm: bmesh.types.BMesh,
    r_in: float,
    r_out: float,
    z_min: float,
    z_max: float,
    ang_center_rad: float,
    arc_deg: float,
    n_ang: int,
    mat_idx: int,
) -> None:
    """Construye una zapata curva cilíndrica cerrada y estanca centrada en `ang_center_rad`."""
    half_arc = math.radians(arc_deg * 0.5)
    in_bot: List[bmesh.types.BMVert] = []
    in_top: List[bmesh.types.BMVert] = []
    out_bot: List[bmesh.types.BMVert] = []
    out_top: List[bmesh.types.BMVert] = []

    for i in range(n_ang + 1):
        t = i / n_ang
        ang = ang_center_rad - half_arc + (2.0 * half_arc) * t
        ca, sa = math.cos(ang), math.sin(ang)
        in_bot.append(bm.verts.new((r_in * ca, r_in * sa, z_min)))
        in_top.append(bm.verts.new((r_in * ca, r_in * sa, z_max)))
        out_bot.append(bm.verts.new((r_out * ca, r_out * sa, z_min)))
        out_top.append(bm.verts.new((r_out * ca, r_out * sa, z_max)))

    faces: List[bmesh.types.BMFace] = []
    for i in range(n_ang):
        faces.append(bm.faces.new((out_bot[i], out_bot[i + 1], out_top[i + 1], out_top[i])))
        faces.append(bm.faces.new((in_top[i], in_top[i + 1], in_bot[i + 1], in_bot[i])))
        faces.append(bm.faces.new((in_top[i], out_top[i], out_top[i + 1], in_top[i + 1])))
        faces.append(bm.faces.new((out_bot[i], in_bot[i], in_bot[i + 1], out_bot[i + 1])))

    faces.append(bm.faces.new((in_bot[0], out_bot[0], out_top[0], in_top[0])))
    faces.append(bm.faces.new((out_bot[-1], in_bot[-1], in_top[-1], out_top[-1])))

    geo._recalc_part_normals(bm, faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True


def _add_torus_bail(
    bm: bmesh.types.BMesh,
    center: Tuple[float, float, float],
    axis_normal: Tuple[float, float, float],
    major_r: float,
    minor_r: float,
    segs_major: int,
    segs_minor: int,
    mat_idx: int,
) -> None:
    """Construye un grillete/cáncamo toroidal cerrado de elevación."""
    c = Vector(center)
    u, v, _w = geo._ortho_basis(axis_normal)
    rings: List[List[bmesh.types.BMVert]] = []
    for i in range(segs_major):
        th = (2.0 * math.pi * i) / segs_major
        rad_dir = u * math.cos(th) + v * math.sin(th)
        ring_c = c + rad_dir * major_r
        ring: List[bmesh.types.BMVert] = []
        for j in range(segs_minor):
            ph = (2.0 * math.pi * j) / segs_minor
            pos = ring_c + (rad_dir * math.cos(ph) + Vector(axis_normal).normalized() * math.sin(ph)) * minor_r
            ring.append(bm.verts.new(pos))
        rings.append(ring)

    faces: List[bmesh.types.BMFace] = []
    for i in range(segs_major):
        ni = (i + 1) % segs_major
        for j in range(segs_minor):
            nj = (j + 1) % segs_minor
            faces.append(bm.faces.new((rings[i][j], rings[ni][j], rings[ni][nj], rings[i][nj])))

    geo._recalc_part_normals(bm, faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True


def build_asset(profile: str = "CINEMA") -> Tuple[Path, Path | None]:
    prof = profile.upper()
    lod = _get_lod(prof)

    geo.setup_metric_scene(clear_scene=True)
    coll, root = geo.create_asset_hierarchy(ASSET_ID, clear_existing=False)
    mat_list, mi = _build_materials(prof)

    n_arms = 12

    # ==========================================================================
    # 1. ESTRUCTURA CENTRAL FIJA, GUÍAS RADIALES, PATAS DE APOYO Y MANIFOLD
    # ==========================================================================
    bm_frame = bmesh.new()

    # Patín dodecagonal base en Z = 0.000 .. 0.065 m
    _add_octagonal_prism(
        bm_frame, (0.0, 0.0), 0.000, 0.065, r0=0.94, r1=0.90, sides=12,
        mat_idx=mi["spacex_slate"], phase_deg=15.0,
    )
    # 6 zapatas perimetrales de nivelación + topes de seguridad en base
    for k in range(6):
        ang = math.radians(k * 60.0 + 15.0)
        ca, sa = math.cos(ang), math.sin(ang)
        geo.add_beveled_box(
            bm_frame, center=(0.88 * ca, 0.88 * sa, 0.032),
            dims=(0.14, 0.24, 0.064), rot_euler=(0.0, 0.0, ang),
            bevel_width=0.006, bevel_segments=1, mat_idx=mi["hazard_stripes"],
        )

    # Jaula central soldada (R = 0.28..0.88 m, Z = 0.065..1.28 m; ánima central R >= 0.28 m para carrera de cilindro)
    geo._add_hollow_ring_solid(
        bm_frame, Vector((0.0, 0.0, 0.1025)), Vector((0.0, 0.0, 1.0)),
        outer_r=0.82, inner_r=0.28, thickness=0.075, segs=12, mat_idx=mi["cast_iron"],
    )
    geo._add_hollow_ring_solid(
        bm_frame, Vector((0.0, 0.0, 0.62)), Vector((0.0, 0.0, 1.0)),
        outer_r=0.84, inner_r=0.58, thickness=0.06, segs=24, mat_idx=mi["spacex_slate"],
    )
    geo._add_hollow_ring_solid(
        bm_frame, Vector((0.0, 0.0, 1.24)), Vector((0.0, 0.0, 1.0)),
        outer_r=0.86, inner_r=0.46, thickness=0.07, segs=24, mat_idx=mi["spacex_slate"],
    )
    geo.add_flanged_bolt_ring(
        bm_frame, (0.0, 0.0, 1.275), normal=(0.0, 0.0, 1.0),
        flange_od=1.68, flange_id=0.96, flange_thick=0.025,
        pcd=1.44, bolt_count=lod.flange_bolts, bolt_radius=0.015,
        add_nuts=False, segs_ring=24,
        mat_flange_idx=mi["structural_steel"], mat_bolt_idx=mi["galvanized"],
    )

    # 12 columnas de la jaula central + guías fijas RHS + puntales diagonales + patas suelo
    for k in range(n_arms):
        ang = math.radians(k * 30.0)
        ang_mid = math.radians(k * 30.0 + 15.0)
        ca, sa = math.cos(ang), math.sin(ang)
        cm, sm = math.cos(ang_mid), math.sin(ang_mid)

        # Montante de jaula central entre brazos
        geo.add_structural_beam(
            bm_frame, (0.74 * cm, 0.74 * sm, 0.14), (0.74 * cm, 0.74 * sm, 1.22),
            profile="RHS", height=0.09, width=0.09, web_t=0.008,
            bevel_width=0.0, mat_idx=mi["spacex_slate"],
        )

        # Camisa guía radial fija (R = 0.84 .. 2.95 m, Z = 0.72 m)
        geo.add_structural_beam(
            bm_frame, (0.84 * ca, 0.84 * sa, 0.72), (2.95 * ca, 2.95 * sa, 0.72),
            profile="RHS", height=0.20, width=0.20, web_t=0.012,
            bevel_width=0.0, mat_idx=mi["caution_yellow"],
        )
        # Collarín reforzado en boca exterior de guía (R = 2.92 m)
        geo.add_beveled_box(
            bm_frame, center=(2.90 * ca, 2.90 * sa, 0.72),
            dims=(0.12, 0.24, 0.24), rot_euler=(0.0, 0.0, ang),
            bevel_width=0.006, bevel_segments=1, mat_idx=mi["cast_iron"],
        )

        # Puntal diagonal inferior tipo viga I desde base central hasta R = 2.75 m
        geo.add_structural_beam(
            bm_frame, (0.82 * ca, 0.82 * sa, 0.14), (2.75 * ca, 2.75 * sa, 0.62),
            profile="I", height=0.14, width=0.10, web_t=0.010,
            bevel_width=0.0, mat_idx=mi["structural_steel"],
        )

        # Pata de apoyo exterior al suelo (Z = 0.000 .. 0.63 m en R = 2.75 m)
        geo.add_structural_beam(
            bm_frame, (2.75 * ca, 2.75 * sa, 0.05), (2.75 * ca, 2.75 * sa, 0.64),
            profile="RHS", height=0.11, width=0.11, web_t=0.008,
            bevel_width=0.0, mat_idx=mi["spacex_slate"],
        )
        # Zapata de apoyo en Z = 0.000 .. 0.050 m (polímero/acero antideslizante)
        geo.add_beveled_box(
            bm_frame, center=(2.75 * ca, 2.75 * sa, 0.025),
            dims=(0.24, 0.24, 0.050), rot_euler=(0.0, 0.0, ang),
            bevel_width=0.005, bevel_segments=1, mat_idx=mi["cast_iron"],
        )

        # Anillo dodecagonal perimetral de arriostramiento (R = 2.45 m, Z = 0.72 m)
        n_ang = math.radians(((k + 1) % n_arms) * 30.0)
        geo.add_structural_beam(
            bm_frame,
            (2.45 * ca, 2.45 * sa, 0.72),
            (2.45 * math.cos(n_ang), 2.45 * math.sin(n_ang), 0.72),
            profile="RHS", height=0.11, width=0.11, web_t=0.008,
            bevel_width=0.0, mat_idx=mi["structural_steel"],
        )

    # Bloque de válvulas hidráulicas + manómetros + HMI + baliza + placas WLL/seguridad
    # Ubicado entre brazos 270° y 300° (sector 285° / -75°), elevado (Z >= 0.85 m) y a r=1.16 m para despeje limpio de guías (Z <= 0.82 m)
    man_ang = math.radians(-75.0)
    man_rot_z = math.radians(15.0)
    ca_m, sa_m = math.cos(man_ang), math.sin(man_ang)
    def _man_pt(lx: float, ly: float, lz: float) -> Tuple[float, float, float]:
        # Sistema local centrado en cara frontal orientada hacia -Y local (rotado +15° Z -> 285°)
        cx_m, cy_m = 1.16 * ca_m, 1.16 * sa_m
        rx = lx * math.cos(man_rot_z) - ly * math.sin(man_rot_z)
        ry = lx * math.sin(man_rot_z) + ly * math.cos(man_rot_z)
        return (cx_m + rx, cy_m + ry, lz)

    # Pedestal estructural de soporte desde jaula central (r=0.78..1.16, Z=0.66..0.85 m)
    geo.add_structural_beam(
        bm_frame, (0.76 * ca_m, 0.76 * sa_m, 0.68), (1.16 * ca_m, 1.16 * sa_m, 0.68),
        profile="RHS", height=0.10, width=0.10, web_t=0.008,
        bevel_width=0.0, mat_idx=mi["structural_steel"],
    )
    geo.add_structural_beam(
        bm_frame, (1.16 * ca_m, 1.16 * sa_m, 0.68), (1.16 * ca_m, 1.16 * sa_m, 0.85),
        profile="RHS", height=0.10, width=0.10, web_t=0.008,
        bevel_width=0.0, mat_idx=mi["structural_steel"],
    )
    geo.add_beveled_box(
        bm_frame, center=_man_pt(0.0, 0.0, 1.045), dims=(0.42, 0.22, 0.39),
        rot_euler=(0.0, 0.0, man_rot_z),
        bevel_width=0.010, bevel_segments=lod.bevel_segs, mat_idx=mi["miller_blue"],
    )
    geo.add_beveled_box(
        bm_frame, center=_man_pt(0.0, -0.115, 1.09), dims=(0.28, 0.025, 0.18),
        rot_euler=(0.0, 0.0, man_rot_z),
        bevel_width=0.004, bevel_segments=1, mat_idx=mi["hmi_screen"],
    )
    # 2 manómetros con bisel galvanizado y cuerpo de latón
    for gx in (-0.13, -0.03):
        geo.add_cylinder_between(
            bm_frame, _man_pt(gx, -0.10, 1.27), _man_pt(gx, -0.14, 1.27),
            r0=0.038, segs=lod.small_cyl_segs, bevel_caps=0.003, mat_idx=mi["galvanized"],
        )
        geo.add_cylinder_between(
            bm_frame, _man_pt(gx, -0.10, 1.22), _man_pt(gx, -0.10, 1.27),
            r0=0.013, segs=8, mat_idx=mi["brass"],
        )
    # Botón seta E-Stop + baliza de estado LED
    geo.add_cylinder_between(
        bm_frame, _man_pt(0.16, -0.11, 1.12), _man_pt(0.16, -0.16, 1.12),
        r0=0.026, segs=10, bevel_caps=0.004, mat_idx=mi["safety_red"],
    )
    geo.add_cylinder_between(
        bm_frame, _man_pt(0.16, 0.0, 1.24), _man_pt(0.16, 0.0, 1.32),
        r0=0.024, segs=10, mat_idx=mi["led_green"],
    )
    geo.add_cylinder_between(
        bm_frame, _man_pt(0.16, 0.0, 1.32), _man_pt(0.16, 0.0, 1.39),
        r0=0.024, segs=10, mat_idx=mi["led_amber"],
    )
    # Placa WLL 15T y placa de seguridad
    geo.add_beveled_box(
        bm_frame, center=_man_pt(0.0, -0.115, 0.91), dims=(0.25, 0.014, 0.08),
        rot_euler=(0.0, 0.0, man_rot_z),
        bevel_width=0.002, bevel_segments=1, mat_idx=mi["wll_plate"],
    )
    geo.add_beveled_box(
        bm_frame, center=(0.92 * math.cos(math.radians(105.0)), 0.92 * math.sin(math.radians(105.0)), 0.96),
        dims=(0.36, 0.02, 0.22), rot_euler=(0.0, 0.0, math.radians(15.0)),
        bevel_width=0.003, bevel_segments=1, mat_idx=mi["safety_sign"],
    )

    # Anillo colector hidráulico estacionario en brida superior (R=0.58..0.68 m, Z=1.29..1.35 m)
    # para que mangueras y tirantes queden fijos al bastidor y el actuador central recorra toda su carrera sin colisión
    geo._add_hollow_ring_solid(
        bm_frame, Vector((0.0, 0.0, 1.32)), Vector((0.0, 0.0, 1.0)),
        outer_r=0.68, inner_r=0.56, thickness=0.055, segs=24, mat_idx=mi["cast_iron"],
    )
    # 4 tirantes diagonales de cable de acero desde brida superior (R=0.78, Z=1.29) al anillo perimetral (R=2.38, Z=0.80)
    for k in range(4):
        ang = math.radians(k * 90.0 + 45.0)
        ca, sa = math.cos(ang), math.sin(ang)
        geo.add_catenary_hose(
            bm_frame,
            (0.78 * ca, 0.78 * sa, 1.29),
            (2.38 * ca, 2.38 * sa, 0.80),
            sag=0.02,
            radius=0.012,
            segs_length=lod.hose_len_segs,
            segs_radial=lod.hose_rad_segs,
            add_fittings=True,
            fitting_radius=0.022,
            fitting_len=0.045,
            mat_hose_idx=mi["wire_rope"],
            mat_fitting_idx=mi["galvanized"],
        )

    # 12 mangueras hidráulicas en catenaria desde el colector superior fijo (R=0.62, Z=1.34) a las guías radiales (R=2.45, Z=0.85)
    for k in range(n_arms):
        ang = math.radians(k * 30.0)
        ca, sa = math.cos(ang), math.sin(ang)
        perp_x, perp_y = -sa * 0.06, ca * 0.06
        geo.add_catenary_hose(
            bm_frame,
            (0.62 * ca + perp_x, 0.62 * sa + perp_y, 1.34),
            (2.45 * ca + perp_x, 2.45 * sa + perp_y, 0.85),
            sag=0.04,
            radius=0.014,
            segs_length=lod.hose_len_segs,
            segs_radial=lod.hose_rad_segs,
            tangent0=(ca * 1.2, sa * 1.2, 0.50),
            tangent1=(ca * 0.8, sa * 0.8, -1.00),
            add_fittings=True,
            fitting_radius=0.022,
            fitting_len=0.045,
            mat_hose_idx=mi["rubber_hose"],
            mat_fitting_idx=mi["brass"],
        )

    geo.finish_bmesh_to_object(
        "MCH_10_CentralFrame_And_Guides",
        bm_frame,
        mat_list,
        coll,
        parent=root,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
        sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 2. CTRL_CentralHub_Z (Actuador vertical, cono cuña, mangueras, grillete Z=1.85 m)
    # ==========================================================================
    hub_pivot = (0.0, 0.0, 0.95)
    ctrl_hub = geo.create_ctrl_empty(
        "CTRL_CentralHub_Z",
        location=hub_pivot,
        coll=coll,
        parent=root,
        display_type="ARROWS",
        size=0.45,
    )
    con_hub = ctrl_hub.constraints.new(type="LIMIT_LOCATION")
    con_hub.owner_space = "LOCAL"
    con_hub.use_min_z = True
    con_hub.use_max_z = True
    con_hub.min_z = 0.70
    con_hub.max_z = 1.20

    bm_hub = bmesh.new()
    # Cilindro hidráulico maestro vertical central (Z = 0.32 .. 1.48; en carrera min_z=0.70 queda en Z = 0.070 m > 0.065 m)
    geo.add_cylinder_between(
        bm_hub, (0.0, 0.0, 0.32), (0.0, 0.0, 0.94),
        r0=0.22, segs=lod.cyl_segs, bevel_caps=0.015, mat_idx=mi["caution_yellow"],
    )
    geo.add_cylinder_between(
        bm_hub, (0.0, 0.0, 0.90), (0.0, 0.0, 1.00),
        r0=0.25, segs=lod.cyl_segs, bevel_caps=0.010, mat_idx=mi["cast_iron"],
    )
    geo.add_cylinder_between(
        bm_hub, (0.0, 0.0, 0.98), (0.0, 0.0, 1.48),
        r0=0.13, segs=lod.cyl_segs, bevel_caps=0.010, mat_idx=mi["chrome_rod"],
    )
    # Cono actuador dodecagonal de cuña (r0=0.43 < 0.46 ánima superior para libre recorrido vertical)
    _add_octagonal_prism(
        bm_hub, (0.0, 0.0), 0.72, 1.12, r0=0.43, r1=0.28, sides=12,
        mat_idx=mi["galvanized"], phase_deg=15.0,
    )
    # Distribuidor hidráulico rotativo superior (Z = 1.32 .. 1.46, r=0.28 < 0.46) con racores de latón
    geo.add_cylinder_between(
        bm_hub, (0.0, 0.0, 1.32), (0.0, 0.0, 1.46),
        r0=0.28, segs=lod.cyl_segs, bevel_caps=0.010, mat_idx=mi["cast_iron"],
    )
    for k in range(6):
        ang_f = math.radians(k * 60.0)
        cf, sf = math.cos(ang_f), math.sin(ang_f)
        geo.add_cylinder_between(
            bm_hub, (0.27 * cf, 0.27 * sf, 1.39), (0.33 * cf, 0.33 * sf, 1.39),
            r0=0.020, segs=8, bevel_caps=0.002, mat_idx=mi["brass"],
        )
    # Base del cáncamo de izado + grillete maestro coronando exactamente en Z = 1.850 m
    geo.add_cylinder_between(
        bm_hub, (0.0, 0.0, 1.46), (0.0, 0.0, 1.56),
        r0=0.14, r1=0.09, segs=lod.cyl_segs, bevel_caps=0.008, mat_idx=mi["safety_red"],
    )
    # Toroide principal: centro Z = 1.697, major_r = 0.125, minor_r = 0.028 -> Z_top = 1.850 m
    _add_torus_bail(
        bm_hub,
        center=(0.0, 0.0, 1.697),
        axis_normal=(0.0, 1.0, 0.0),
        major_r=0.125,
        minor_r=0.028,
        segs_major=lod.bail_ring_segs,
        segs_minor=lod.bail_tube_segs,
        mat_idx=mi["safety_red"],
    )

    _offset_bm(bm_hub, (-hub_pivot[0], -hub_pivot[1], -hub_pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_10_CentralHub_Actuator_Bail",
        bm_hub,
        mat_list,
        coll,
        parent=ctrl_hub,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
        sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 3. CTRL_RadialArms_Extend (12 brazos telescópicos + cilindros + zapatas curvas)
    # ==========================================================================
    arms_pivot = (0.0, 0.0, 0.72)
    ctrl_arms = geo.create_ctrl_empty(
        "CTRL_RadialArms_Extend",
        location=arms_pivot,
        coll=coll,
        parent=root,
        display_type="ARROWS",
        size=0.55,
    )
    con_arms = ctrl_arms.constraints.new(type="LIMIT_SCALE")
    con_arms.owner_space = "LOCAL"
    con_arms.use_min_x = True
    con_arms.use_max_x = True
    con_arms.use_min_y = True
    con_arms.use_max_y = True
    con_arms.use_min_z = True
    con_arms.use_max_z = True
    con_arms.min_x = 0.80
    con_arms.max_x = 1.00
    con_arms.min_y = 0.80
    con_arms.max_y = 1.00
    con_arms.min_z = 1.00
    con_arms.max_z = 1.00

    for k in range(n_arms):
        ang = math.radians(k * 30.0)
        ca, sa = math.cos(ang), math.sin(ang)

        slide_empty = geo.create_ctrl_empty(
            f"MCH_10_Arm_{k:02d}_Slide",
            location=(0.0, 0.0, 0.0),
            coll=coll,
            parent=ctrl_arms,
            display_type="PLAIN_AXES",
            size=0.20,
        )
        slide_empty.rotation_euler = (0.0, 0.0, ang)
        con_sl = slide_empty.constraints.new(type="LIMIT_LOCATION")
        con_sl.owner_space = "LOCAL"
        con_sl.use_min_x = True
        con_sl.use_max_x = True
        con_sl.min_x = -0.90
        con_sl.max_x = 0.00

        # Construir el brazo en el eje +X local del slide_empty (con Z=0.72 correspondiente a Z_local=0.0)
        bm_arm = bmesh.new()

        # Viga interior telescópica RHS 140x140 (X = 2.00 .. 4.34, Z_local = 0.0)
        geo.add_structural_beam(
            bm_arm, (2.00, 0.0, 0.0), (4.34, 0.0, 0.0),
            profile="RHS", height=0.14, width=0.14, web_t=0.010,
            bevel_width=0.0, mat_idx=mi["galvanized"],
        )

        # Cilindro hidráulico radial superior de expansión (X = 2.60 .. 4.28, Z_local = +0.16)
        geo.add_cylinder_between(
            bm_arm, (2.60, 0.0, 0.16), (3.55, 0.0, 0.16),
            r0=0.055, segs=lod.small_cyl_segs, bevel_caps=0.0, mat_idx=mi["caution_yellow"],
        )
        geo.add_cylinder_between(
            bm_arm, (3.50, 0.0, 0.16), (3.60, 0.0, 0.16),
            r0=0.064, segs=lod.small_cyl_segs, bevel_caps=0.0, mat_idx=mi["cast_iron"],
        )
        geo.add_cylinder_between(
            bm_arm, (3.60, 0.0, 0.16), (4.28, 0.0, 0.16),
            r0=0.032, segs=lod.small_cyl_segs, bevel_caps=0.0, mat_idx=mi["chrome_rod"],
        )
        geo.add_cylinder_between(
            bm_arm, (2.74, 0.04, 0.16), (2.74, 0.08, 0.16),
            r0=0.015, segs=6, bevel_caps=0.0, mat_idx=mi["brass"],
        )

        # Horquilla articulada y bulón en cabeza de brazo (X = 4.30 .. 4.42)
        geo.add_beveled_box(
            bm_arm, center=(4.35, 0.0, 0.0), dims=(0.14, 0.22, 0.26),
            bevel_width=0.006, bevel_segments=1, mat_idx=mi["cast_iron"],
        )
        geo.add_cylinder_between(
            bm_arm, (4.38, -0.14, 0.0), (4.38, 0.14, 0.0),
            r0=0.028, segs=lod.small_cyl_segs, bevel_caps=0.004, mat_idx=mi["chrome_rod"],
        )

        # Zapata trasera curva de acero estructural (Z_world = 0.18..1.38 -> Z_local = -0.54..+0.66)
        _add_curved_arc_shell(
            bm_arm,
            r_in=4.415,
            r_out=4.466,
            z_min=-0.54,
            z_max=0.66,
            ang_center_rad=0.0,
            arc_deg=14.0,
            n_ang=lod.shoe_arc_segs,
            mat_idx=mi["structural_steel"],
        )

        # 3 costillas horizontales de refuerzo en espalda de la zapata curva
        for rz in (-0.36, 0.00, 0.36):
            _add_curved_arc_shell(
                bm_arm,
                r_in=4.365,
                r_out=4.415,
                z_min=rz - 0.025,
                z_max=rz + 0.025,
                ang_center_rad=0.0,
                arc_deg=13.0,
                n_ang=max(3, lod.shoe_arc_segs - 1),
                mat_idx=mi["caution_yellow"],
            )

        # Forro exterior curvo segmentado en 3 bandas de poliuretano anti-marcado (R = 4.470 .. 4.500 m exacto!)
        for z_band0, z_band1 in ((-0.52, -0.17), (-0.13, 0.25), (0.29, 0.64)):
            _add_curved_arc_shell(
                bm_arm,
                r_in=4.470,
                r_out=4.500,
                z_min=z_band0,
                z_max=z_band1,
                ang_center_rad=0.0,
                arc_deg=13.2,
                n_ang=lod.shoe_arc_segs,
                mat_idx=mi["poly_pad"],
            )

        # Pernos de fijación del forro en los bordes superior/inferior de cada zapata
        for bz in (-0.48, 0.60):
            geo.add_hex_bolt(
                bm_arm,
                pos=(4.415, 0.0, bz),
                normal=(-1.0, 0.0, 0.0),
                bolt_radius=0.014,
                head_height=0.015,
                with_washer=lod.with_washer,
                mat_idx=mi["galvanized"],
            )

        geo.finish_bmesh_to_object(
            f"MCH_10_Arm_{k:02d}_Assembly",
            bm_arm,
            mat_list,
            coll,
            parent=slide_empty,
            uv_mode="BOX",
            uv_scale=UV_SCALE,
            sharp_angle_deg=35.0,
        )

    # Aterrizar en Z = 0.000 m, deduplicar materiales y auditar bounds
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
