#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_15_dome_gore_welding_jig.py
======================================
Generador paramétrico 100% original en Python/BMesh para Blender 5.1.2:
  MCH_15_dome_gore_welding_jig — Jig rotativo de ensamblaje de gajos de domo
  304L (Ø 9.0–9.2 m, plataforma datum Z = 1.45 m) y manipulador orbital de
  soldadura TIG/Láser (W3_domos_prensas).

Envolvente exacta: 9.20 m (X) x 9.20 m (Y) x 4.50 m (Z), base en Z = 0.000 m,
origen (0, 0, 0), rig CTRL_Empty (CTRL_JigTable_RotateZ, CTRL_OrbitalArm_Pitch,
CTRL_GoreClamps). Soporta --profile CINEMA|WEBGL|BOTH.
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

_THIS_DIR = str(Path(__file__).resolve().parent)
_SCRIPTS_DIR = str(Path(__file__).resolve().parents[1])
for _p in (_SCRIPTS_DIR, _THIS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import config_paths  # noqa: E402
import machinery_geo_utils as geo  # noqa: E402
import machinery_pbr_kit as pbr  # noqa: E402

ASSET_ID = "MCH_15_dome_gore_welding_jig"
FAMILY = "W3"


@dataclass(frozen=True)
class LODParams:
    profile: str
    gore_rad_steps: int
    gore_ang_steps: int
    slew_teeth: int
    cyl_segs: int
    small_cyl_segs: int
    hose_len_segs: int
    hose_rad_segs: int
    bevel_segs: int
    arch_steps: int
    drag_pitch: float
    polar_bolts: int
    ring_bolts: int


def _get_lod(profile: str) -> LODParams:
    if profile.upper() == "WEBGL":
        return LODParams(
            profile="WEBGL",
            gore_rad_steps=6,
            gore_ang_steps=3,
            slew_teeth=36,
            cyl_segs=12,
            small_cyl_segs=8,
            hose_len_segs=8,
            hose_rad_segs=6,
            bevel_segs=1,
            arch_steps=14,
            drag_pitch=0.22,
            polar_bolts=8,
            ring_bolts=16,
        )
    return LODParams(
        profile="CINEMA",
        gore_rad_steps=10,
        gore_ang_steps=4,
        slew_teeth=64,
        cyl_segs=20,
        small_cyl_segs=12,
        hose_len_segs=12,
        hose_rad_segs=8,
        bevel_segs=2,
        arch_steps=24,
        drag_pitch=0.13,
        polar_bolts=16,
        ring_bolts=32,
    )


def _offset_bm(bm: bmesh.types.BMesh, offset: Tuple[float, float, float]) -> None:
    ox, oy, oz = offset
    if abs(ox) < 1e-9 and abs(oy) < 1e-9 and abs(oz) < 1e-9:
        return
    for v in bm.verts:
        v.co.x += ox
        v.co.y += oy
        v.co.z += oz


def _dome_z(r: float, z_base: float = 1.45, r_outer: float = 4.49, rise: float = 1.80) -> float:
    t = min(1.0, max(0.0, r / r_outer))
    return z_base + rise * math.sqrt(max(0.0, 1.0 - t * t))


def _arch_center_z(x: float) -> float:
    """Trayectoria parabólica del arco orbital desde pivote X=4.25, Z=3.20 hasta ápice Z=4.39."""
    t = (x + 0.15) / 4.40
    return 3.20 + 1.19 * max(0.0, 1.0 - t * t)


def _add_closed_gore_panel(
    bm: bmesh.types.BMesh,
    r_in: float,
    r_out: float,
    th0: float,
    th1: float,
    n_rad: int,
    n_ang: int,
    wall_t: float,
    z_base: float,
    dome_r_out: float,
    rise: float,
    mat_idx: int,
) -> List[bmesh.types.BMFace]:
    """Construye un gajo de domo elipsoidal como sólido cerrado estanco."""
    inner_grid: List[List[bmesh.types.BMVert]] = []
    outer_grid: List[List[bmesh.types.BMVert]] = []

    for ir in range(n_rad + 1):
        tr = ir / n_rad
        r = r_in + (r_out - r_in) * tr
        z_mid = _dome_z(r, z_base=z_base, r_outer=dome_r_out, rise=rise)
        # Normal radial-axial aproximada del elipsoide para espesor uniforme
        dr = 0.02
        z_next = _dome_z(min(dome_r_out, r + dr), z_base=z_base, r_outer=dome_r_out, rise=rise)
        dz_dr = (z_next - z_mid) / dr
        n_len = math.hypot(1.0, dz_dr)
        nr = -dz_dr / n_len
        nz = 1.0 / n_len

        row_in: List[bmesh.types.BMVert] = []
        row_out: List[bmesh.types.BMVert] = []
        for ia in range(n_ang + 1):
            ta = ia / n_ang
            th = th0 + (th1 - th0) * ta
            ca, sa = math.cos(th), math.sin(th)
            p_in = Vector((r * ca, r * sa, z_mid))
            p_out = Vector(((r + nr * wall_t) * ca, (r + nr * wall_t) * sa, z_mid + nz * wall_t))
            row_in.append(bm.verts.new(p_in))
            row_out.append(bm.verts.new(p_out))
        inner_grid.append(row_in)
        outer_grid.append(row_out)

    faces: List[bmesh.types.BMFace] = []
    for ir in range(n_rad):
        for ia in range(n_ang):
            faces.append(
                bm.faces.new(
                    (
                        outer_grid[ir][ia],
                        outer_grid[ir + 1][ia],
                        outer_grid[ir + 1][ia + 1],
                        outer_grid[ir][ia + 1],
                    )
                )
            )
            faces.append(
                bm.faces.new(
                    (
                        inner_grid[ir][ia + 1],
                        inner_grid[ir + 1][ia + 1],
                        inner_grid[ir + 1][ia],
                        inner_grid[ir][ia],
                    )
                )
            )

    for ir in range(n_rad):
        faces.append(
            bm.faces.new(
                (inner_grid[ir][0], inner_grid[ir + 1][0], outer_grid[ir + 1][0], outer_grid[ir][0])
            )
        )
        faces.append(
            bm.faces.new(
                (outer_grid[ir][n_ang], outer_grid[ir + 1][n_ang], inner_grid[ir + 1][n_ang], inner_grid[ir][n_ang])
            )
        )
    for ia in range(n_ang):
        faces.append(
            bm.faces.new(
                (outer_grid[0][ia], outer_grid[0][ia + 1], inner_grid[0][ia + 1], inner_grid[0][ia])
            )
        )
        faces.append(
            bm.faces.new(
                (inner_grid[n_rad][ia], inner_grid[n_rad][ia + 1], outer_grid[n_rad][ia + 1], outer_grid[n_rad][ia])
            )
        )

    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True
    return faces


def _add_closed_tube_polyline(
    bm: bmesh.types.BMesh,
    pts: Sequence[Vector],
    radius: float,
    segs: int,
    mat_idx: int,
) -> List[bmesh.types.BMFace]:
    """Extruye un tubo poligonal cerrado continuo (sin tapas internas coincidentes)."""
    if len(pts) < 2:
        return []
    rings: List[List[bmesh.types.BMVert]] = []
    for i, p in enumerate(pts):
        if i == 0:
            tg = pts[1] - pts[0]
        elif i == len(pts) - 1:
            tg = pts[-1] - pts[-2]
        else:
            tg = pts[i + 1] - pts[i - 1]
        u, v, _w = geo._ortho_basis(tuple(tg))
        ring: List[bmesh.types.BMVert] = []
        for s in range(segs):
            a = (2.0 * math.pi * s) / segs
            offset = u * (math.cos(a) * radius) + v * (math.sin(a) * radius)
            ring.append(bm.verts.new(p + offset))
        rings.append(ring)

    faces: List[bmesh.types.BMFace] = []
    faces.append(bm.faces.new(list(reversed(rings[0]))))
    faces.append(bm.faces.new(rings[-1]))
    for i in range(len(rings) - 1):
        ra, rb = rings[i], rings[i + 1]
        for s in range(segs):
            ns = (s + 1) % segs
            faces.append(bm.faces.new((ra[s], ra[ns], rb[ns], rb[s])))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True
    return faces


def _add_curved_arch_beam(
    bm: bmesh.types.BMesh,
    xs: Sequence[float],
    z_fn,
    half_w: float,
    half_h: float,
    mat_idx: int,
) -> List[bmesh.types.BMFace]:
    """Extruye una viga cajón cerrada curva siguiendo z_fn(x) en el plano Y=0."""
    pts = [Vector((x, 0.0, float(z_fn(x)))) for x in xs]
    rings: List[List[bmesh.types.BMVert]] = []
    for i, p in enumerate(pts):
        if i == 0:
            tg = pts[1] - pts[0]
        elif i == len(pts) - 1:
            tg = pts[-1] - pts[-2]
        else:
            tg = pts[i + 1] - pts[i - 1]
        tg.normalize()
        side_y = Vector((0.0, 1.0, 0.0))
        up_n = side_y.cross(tg).normalized()
        corners = [
            p - side_y * half_w - up_n * half_h,
            p + side_y * half_w - up_n * half_h,
            p + side_y * half_w + up_n * half_h,
            p - side_y * half_w + up_n * half_h,
        ]
        rings.append([bm.verts.new(c) for c in corners])

    faces: List[bmesh.types.BMFace] = []
    faces.append(bm.faces.new(list(reversed(rings[0]))))
    faces.append(bm.faces.new(rings[-1]))
    for i in range(len(rings) - 1):
        ra, rb = rings[i], rings[i + 1]
        for k in range(4):
            nk = (k + 1) % 4
            faces.append(bm.faces.new((ra[k], ra[nk], rb[nk], rb[k])))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True
    return faces


def _build_materials(profile: str) -> Tuple[List[bpy.types.Material], Dict[str, int]]:
    mats_dict = pbr.build_machinery_materials(profile=profile)
    ordered: List[Tuple[str, bpy.types.Material]] = [
        ("cast_iron", mats_dict["cast_iron"]),              # 0
        ("structural_steel", mats_dict["structural_steel"]),  # 1
        ("spacex_slate", mats_dict["spacex_slate"]),        # 2
        ("steel_304l", mats_dict["steel_304l"]),            # 3
        ("copper", mats_dict["copper"]),                    # 4
        ("chrome_rod", mats_dict["chrome_rod"]),            # 5
        ("brass", mats_dict["brass"]),                      # 6
        ("rubber_hose", mats_dict["rubber_hose"]),          # 7
        ("caution_yellow", mats_dict["caution_yellow"]),    # 8
        ("miller_blue", mats_dict["miller_blue"]),          # 9
        ("galvanized", mats_dict["galvanized"]),            # 10
        ("hazard_stripes", mats_dict["hazard_stripes"]),    # 11
        ("safety_sign", mats_dict["safety_sign"]),          # 12
        ("hmi_screen", mats_dict["hmi_screen"]),            # 13
        ("led_amber", mats_dict["led_amber"]),              # 14
        ("led_green", mats_dict["led_green"]),              # 15
        ("safety_red", mats_dict["safety_red"]),            # 16
    ]
    mat_list = [m for _, m in ordered]
    idx_map = {k: i for i, (k, _) in enumerate(ordered)}
    return mat_list, idx_map


def build_mch15(profile: str = "CINEMA") -> bpy.types.Object:
    lod = _get_lod(profile)
    geo.setup_metric_scene(clear_scene=True)
    coll, root = geo.create_asset_hierarchy(ASSET_ID, clear_existing=False)
    mat_list, mi = _build_materials(lod.profile)

    n_gores = 16

    # ==========================================================================
    # 1. BASE ESTACIONARIA, ANILLO DE GIRO, 4 SERVODRIVES, PEDESTAL Y CONSOLA HMI
    # ==========================================================================
    bm_base = bmesh.new()

    # Anillo poligonal base de 16 lados (R_ring = 3.92 m, Z = 0.24..0.52)
    n_sides = 16
    r_ring = 3.92
    for k in range(n_sides):
        a0 = (2.0 * math.pi * k) / n_sides
        a1 = (2.0 * math.pi * (k + 1)) / n_sides
        p0 = (r_ring * math.cos(a0), r_ring * math.sin(a0), 0.36)
        p1 = (r_ring * math.cos(a1), r_ring * math.sin(a1), 0.36)
        geo.add_structural_beam(
            bm_base, p0, p1, profile="I", height=0.28, width=0.22,
            bevel_width=0.002, mat_idx=mi["cast_iron"],
        )

    # 8 brazos radiales en perfil I desde cubo central (R=0.80) hasta zapatas (R=4.41)
    # En 0, 90, 180, 270 grados: 4.41 + 0.19 = 4.60 m -> BBox exacto 9.20 x 9.20 m
    for k in range(8):
        ang = (2.0 * math.pi * k) / 8.0
        ca, sa = math.cos(ang), math.sin(ang)
        geo.add_structural_beam(
            bm_base, (0.78 * ca, 0.78 * sa, 0.26), (4.35 * ca, 4.35 * sa, 0.26),
            profile="I", height=0.26, width=0.18, bevel_width=0.002, mat_idx=mi["structural_steel"],
        )
        # Zapata niveladora con gato roscado cromado y 4 pernos en Z = 0.000 m
        px, py = 4.41 * ca, 4.41 * sa
        geo.add_cylinder_between(
            bm_base, (px, py, 0.0), (px, py, 0.06),
            r0=0.19, segs=lod.cyl_segs, bevel_caps=0.006, mat_idx=mi["cast_iron"],
        )
        geo.add_cylinder_between(
            bm_base, (px, py, 0.06), (px, py, 0.38),
            r0=0.065, segs=lod.small_cyl_segs, mat_idx=mi["chrome_rod"],
        )
        geo.add_cylinder_between(
            bm_base, (px, py, 0.18), (px, py, 0.26),
            r0=0.10, segs=6, mat_idx=mi["brass"],
        )
        for ba in (0.4, 2.0, 3.6, 5.2):
            bx = px + 0.13 * math.cos(ang + ba)
            by = py + 0.13 * math.sin(ang + ba)
            geo.add_hex_bolt(
                bm_base, (bx, by, 0.06), normal=(0, 0, 1),
                bolt_radius=0.018, head_height=0.022, with_washer=True, mat_idx=mi["galvanized"],
            )

    # Cubo central estacionario y colector rotativo de purga Argón/Helio (Slip-Ring)
    geo.add_cylinder_between(
        bm_base, (0.0, 0.0, 0.0), (0.0, 0.0, 0.92),
        r0=0.78, segs=lod.cyl_segs * 2, bevel_caps=0.015, mat_idx=mi["cast_iron"],
    )
    geo.add_flanged_bolt_ring(
        bm_base, (0.0, 0.0, 0.94), normal=(0, 0, 1),
        flange_od=1.25, flange_id=0.42, flange_thick=0.08,
        pcd=0.98, bolt_count=12 if lod.profile == "CINEMA" else 8,
        bolt_radius=0.022, add_nuts=False, segs_ring=lod.cyl_segs,
        mat_flange_idx=mi["brass"], mat_bolt_idx=mi["galvanized"],
    )

    # Corona de giro dentada de gran diámetro (Z = 0.50..0.64) + pista apernada
    geo.add_gear_or_sprocket(
        bm_base, center=(0.0, 0.0, 0.56), axis=(0.0, 0.0, 1.0),
        pitch_radius=3.88, teeth=lod.slew_teeth, thickness=0.12,
        bore_radius=3.52, hub_radius=3.55, is_sprocket=False, mat_idx=mi["structural_steel"],
    )
    geo.add_flanged_bolt_ring(
        bm_base, center=(0.0, 0.0, 0.49), normal=(0, 0, 1),
        flange_od=4.05 * 2.0, flange_id=3.52 * 2.0, flange_thick=0.04,
        pcd=3.68 * 2.0, bolt_count=lod.ring_bolts, bolt_radius=0.022,
        add_nuts=False, segs_ring=lod.cyl_segs * 2,
        mat_flange_idx=mi["cast_iron"], mat_bolt_idx=mi["galvanized"],
    )

    # 4 motorreductores planetarios servo (45, 135, 225, 315 grados) bajo la cota del anillo giratorio
    for k in range(4):
        ang = math.radians(45.0 + 90.0 * k)
        ca, sa = math.cos(ang), math.sin(ang)
        mx, my = 4.10 * ca, 4.10 * sa
        sx_m, sy_m = 4.24 * ca, 4.24 * sa
        # Piñón engranado en Z = 0.50..0.62 m
        geo.add_gear_or_sprocket(
            bm_base, center=(mx, my, 0.56), axis=(0.0, 0.0, 1.0),
            pitch_radius=0.22, teeth=14 if lod.profile == "CINEMA" else 10,
            thickness=0.12, bore_radius=0.05, hub_radius=0.09, mat_idx=mi["structural_steel"],
        )
        # Reductor inferior y servomotor vertical desplazado a R=4.24 m (Z <= 0.92 m, 0 colisión con araña)
        geo.add_cylinder_between(
            bm_base, (mx, my, 0.24), (mx, my, 0.50),
            r0=0.18, segs=lod.small_cyl_segs, bevel_caps=0.008, mat_idx=mi["cast_iron"],
        )
        geo.add_cylinder_between(
            bm_base, (sx_m, sy_m, 0.42), (sx_m, sy_m, 0.92),
            r0=0.14, segs=lod.small_cyl_segs, bevel_caps=0.008, mat_idx=mi["miller_blue"],
        )
        geo.add_beveled_box(
            bm_base, (mx * 0.985, my * 0.985, 0.54), (0.48, 0.48, 0.15),
            rot_euler=(0.0, 0.0, ang), bevel_width=0.008, bevel_segments=1,
            mat_idx=mi["caution_yellow"],
        )

    # Pedestal pórtico estacionario del manipulador orbital en flanco +X (2 patas fuera de R=4.53 m)
    # Patas en (4.22, +/-2.42) -> R_in = 4.628 m > 4.53 m; puente superior Z = 2.34..2.62 m sobre mordazas/domo
    for py_leg, sgn_y in ((-2.42, -1.0), (2.42, 1.0)):
        geo.add_beveled_box(
            bm_base, (4.22, py_leg, 0.04), (0.52, 0.54, 0.08), bevel_width=0.008,
            bevel_segments=1, mat_idx=mi["cast_iron"],
        )
        geo.add_beveled_box(
            bm_base, (4.22, py_leg, 1.35), (0.34, 0.36, 2.54), bevel_width=0.012,
            bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_slate"],
        )
        geo.add_structural_beam(
            bm_base, (4.41, py_leg, 0.08), (4.41, py_leg, 2.60), profile="I",
            height=0.14, width=0.10, roll_deg=90.0, bevel_width=0.002, mat_idx=mi["structural_steel"],
        )
        # Franjas de peligro en base de patas del pórtico
        geo.add_beveled_box(
            bm_base, (4.22, py_leg + sgn_y * 0.19, 0.14), (0.32, 0.02, 0.12), bevel_width=0.003,
            bevel_segments=1, mat_idx=mi["hazard_stripes"],
        )

    # Puente yugo horizontal en Z = 2.34..2.62 m (X in [4.08, 4.42]) y torre central trunnion (Z = 2.62..3.18)
    geo.add_beveled_box(
        bm_base, (4.25, 0.0, 2.48), (0.34, 5.16, 0.28), bevel_width=0.012,
        bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_base, (4.43, 0.0, 2.48), (0.02, 0.56, 0.22), bevel_width=0.003,
        bevel_segments=1, mat_idx=mi["safety_sign"],
    )
    geo.add_beveled_box(
        bm_base, (4.25, 0.0, 2.90), (0.36, 0.48, 0.56), bevel_width=0.012,
        bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_slate"],
    )
    for sy in (-0.25, 0.25):
        geo.add_structural_beam(
            bm_base, (4.07, sy, 2.62), (4.07, sy, 3.16), profile="I",
            height=0.12, width=0.10, bevel_width=0.002, mat_idx=mi["structural_steel"],
        )
    # Horquilla de articulación en cima del pedestal (4.25, 0.0, 3.20)
    for sy in (-0.20, 0.20):
        geo.add_beveled_box(
            bm_base, (4.25, sy, 3.24), (0.36, 0.08, 0.26), bevel_width=0.008,
            bevel_segments=1, mat_idx=mi["cast_iron"],
        )
    geo.add_cylinder_between(
        bm_base, (4.25, -0.28, 3.20), (4.25, 0.28, 3.20),
        r0=0.055, segs=lod.small_cyl_segs, bevel_caps=0.005, mat_idx=mi["chrome_rod"],
    )

    # Consola HMI y bastidor de gas Argón/Helio en esquina (-3.88, -3.88, 0.00) (R_min = 4.88 m > 4.60 m)
    hx, hy = -3.88, -3.88
    geo.add_beveled_box(
        bm_base, (hx, hy, 0.04), (0.96, 0.76, 0.08), bevel_width=0.008,
        bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    geo.add_beveled_box(
        bm_base, (hx, hy - 0.385, 0.08), (0.94, 0.02, 0.07), bevel_width=0.002,
        bevel_segments=1, mat_idx=mi["hazard_stripes"],
    )
    geo.add_beveled_box(
        bm_base, (hx - 0.16, hy, 0.88), (0.52, 0.62, 1.60), bevel_width=0.012,
        bevel_segments=lod.bevel_segs, mat_idx=mi["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_base, (hx - 0.16, hy - 0.315, 0.80), (0.38, 0.02, 0.26), bevel_width=0.003,
        bevel_segments=1, mat_idx=mi["safety_sign"],
    )
    geo.add_beveled_box(
        bm_base, (hx - 0.16, hy - 0.32, 1.32), (0.34, 0.02, 0.24), bevel_width=0.002,
        bevel_segments=1, mat_idx=mi["hmi_screen"],
    )
    geo.add_cylinder_between(
        bm_base, (hx - 0.34, hy - 0.32, 1.12), (hx - 0.34, hy - 0.36, 1.12),
        r0=0.028, segs=8, mat_idx=mi["safety_red"],
    )
    # Baliza con collar separador 4 mm -> 0 aristas no-manifold
    geo.add_cylinder_between(
        bm_base, (hx - 0.16, hy, 1.68), (hx - 0.16, hy, 2.105),
        r0=0.014, segs=8, mat_idx=mi["chrome_rod"],
    )
    geo.add_cylinder_between(
        bm_base, (hx - 0.16, hy, 1.940), (hx - 0.16, hy, 2.016),
        r0=0.032, segs=10, mat_idx=mi["led_green"],
    )
    geo.add_cylinder_between(
        bm_base, (hx - 0.16, hy, 2.018), (hx - 0.16, hy, 2.022),
        r0=0.033, segs=10, mat_idx=mi["cast_iron"],
    )
    geo.add_cylinder_between(
        bm_base, (hx - 0.16, hy, 2.024), (hx - 0.16, hy, 2.102),
        r0=0.032, segs=10, mat_idx=mi["led_amber"],
    )
    # 2 botellas de gas de purga Ar/He con reguladores de latón, bajante y manguera a nivel de suelo (sector ~212°)
    for gy in (hy - 0.14, hy + 0.14):
        geo.add_cylinder_between(
            bm_base, (hx + 0.26, gy, 0.08), (hx + 0.26, gy, 1.48),
            r0=0.11, segs=lod.small_cyl_segs, bevel_caps=0.02, mat_idx=mi["miller_blue"],
        )
        geo.add_cylinder_between(
            bm_base, (hx + 0.26, gy, 1.48), (hx + 0.26, gy, 1.58),
            r0=0.03, segs=6, mat_idx=mi["brass"],
        )
    geo.add_cylinder_between(
        bm_base, (hx + 0.26, hy + 0.14, 1.50), (hx + 0.26, hy + 0.22, 0.08),
        r0=0.018, segs=6, mat_idx=mi["brass"],
    )
    geo.add_beveled_box(
        bm_base, (-3.35, -2.45, 0.03), (0.14, 0.14, 0.06), bevel_width=0.004,
        bevel_segments=1, mat_idx=mi["cast_iron"],
    )
    geo.add_catenary_hose(
        bm_base, (hx + 0.26, hy + 0.22, 0.08), (-3.35, -2.45, 0.06),
        sag=0.02, radius=0.020, segs_length=max(6, lod.hose_len_segs // 2), segs_radial=lod.hose_rad_segs,
        mat_hose_idx=mi["rubber_hose"], mat_fitting_idx=mi["brass"],
    )
    geo.add_catenary_hose(
        bm_base, (-3.35, -2.45, 0.06), (-0.68, -0.35, 0.10),
        sag=0.02, radius=0.020, segs_length=lod.hose_len_segs, segs_radial=lod.hose_rad_segs,
        mat_hose_idx=mi["rubber_hose"], mat_fitting_idx=mi["brass"],
    )

    geo.finish_bmesh_to_object(
        "MCH_15_BaseRing_Slew_Pedestal", bm_base, mat_list, coll, parent=root,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 2. CTRL_JigTable_RotateZ (Araña rotativa, cota Z=1.45 m, 16 respaldos cobre, domo 304L)
    # ==========================================================================
    table_pivot = (0.0, 0.0, 0.65)
    ctrl_table = geo.create_ctrl_empty(
        "CTRL_JigTable_RotateZ", location=table_pivot, coll=coll, parent=root,
        display_type="ARROWS", size=0.65,
    )
    con_rot_z = ctrl_table.constraints.new(type="LIMIT_ROTATION")
    con_rot_z.owner_space = "LOCAL"
    con_rot_z.use_limit_z = True
    con_rot_z.min_z = math.radians(-180.0)
    con_rot_z.max_z = math.radians(180.0)

    bm_table = bmesh.new()

    # Anillo plataforma datum Ø 9.00 m en Z_world = 1.45 m (r_in=4.05, r_out=4.50)
    geo._add_hollow_ring_solid(
        bm_table, Vector((0.0, 0.0, 1.40)), Vector((0.0, 0.0, 1.0)),
        outer_r=4.50, inner_r=4.05, thickness=0.10, segs=max(32, lod.cyl_segs * 2),
        mat_idx=mi["spacex_slate"],
    )
    # Anillo giratorio inferior sobre corona (Z_world = 0.65..0.75)
    geo._add_hollow_ring_solid(
        bm_table, Vector((0.0, 0.0, 0.70)), Vector((0.0, 0.0, 1.0)),
        outer_r=4.02, inner_r=3.48, thickness=0.10, segs=max(32, lod.cyl_segs * 2),
        mat_idx=mi["cast_iron"],
    )

    # 16 cerchas radiales inclinadas + 16 costillas curvas con zapata de respaldo de cobre
    for k in range(n_gores):
        ang = (2.0 * math.pi * k) / n_gores
        ca, sa = math.cos(ang), math.sin(ang)
        # Cercha radial Z = 1.02 -> 1.36 (despejada sobre cubo central R=0.78 y corona de giro)
        geo.add_structural_beam(
            bm_table, (0.82 * ca, 0.82 * sa, 1.02), (4.26 * ca, 4.26 * sa, 1.36),
            profile="RHS", height=0.14, width=0.10, web_t=0.012, bevel_width=0.002,
            mat_idx=mi["spacex_slate"],
        )
        geo.add_structural_beam(
            bm_table, (3.75 * ca, 3.75 * sa, 0.77), (4.26 * ca, 4.26 * sa, 1.36),
            profile="I", height=0.12, width=0.10, bevel_width=0.002,
            mat_idx=mi["structural_steel"],
        )

        # Zapata curva de respaldo térmico/purga en cobre bajo cada costura meridiana
        n_seg_cu = 6 if lod.profile == "CINEMA" else 4
        for s in range(n_seg_cu):
            r0 = 0.55 + (3.45 * s) / n_seg_cu
            r1 = 0.55 + (3.45 * (s + 1)) / n_seg_cu
            z0 = _dome_z(r0, z_base=1.453, r_outer=4.45, rise=1.80) - 0.11
            z1 = _dome_z(r1, z_base=1.453, r_outer=4.45, rise=1.80) - 0.11
            geo.add_structural_beam(
                bm_table, (r0 * ca, r0 * sa, z0), (r1 * ca, r1 * sa, z1),
                profile="RHS", height=0.06, width=0.08, web_t=0.014, bevel_width=0.0,
                mat_idx=mi["copper"],
            )

    # Torre central interna de apoyo polar (Z_world = 0.985..3.22, apoyada sobre brida slip-ring)
    geo.add_cylinder_between(
        bm_table, (0.0, 0.0, 0.985), (0.0, 0.0, 3.22),
        r0=0.42, segs=lod.cyl_segs, bevel_caps=0.01, mat_idx=mi["structural_steel"],
    )

    # 16 ménsulas fijas exteriores y camisas neumáticas soldadas al anillo giratorio (fuera del domo R=4.50..4.58 m)
    for k in range(n_gores):
        ang = (2.0 * math.pi * (k + 0.5)) / n_gores
        ca, sa = math.cos(ang), math.sin(ang)
        geo.add_beveled_box(
            bm_table, (4.54 * ca, 4.54 * sa, 1.44), (0.075, 0.12, 0.18),
            rot_euler=(0.0, 0.0, ang), bevel_width=0.005, bevel_segments=1,
            mat_idx=mi["structural_steel"],
        )
        geo.add_cylinder_between(
            bm_table, (4.54 * ca, 4.54 * sa, 1.40), (4.52 * ca, 4.52 * sa, 1.72),
            r0=0.040, segs=lod.small_cyl_segs, bevel_caps=0.004, mat_idx=mi["cast_iron"],
        )
        geo.add_cylinder_between(
            bm_table, (4.52 * ca, 4.52 * sa, 1.68), (4.515 * ca, 4.515 * sa, 1.74),
            r0=0.046, segs=lod.small_cyl_segs, bevel_caps=0.004, mat_idx=mi["structural_steel"],
        )

    _offset_bm(bm_table, (-table_pivot[0], -table_pivot[1], -table_pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_15_RotarySpider_CopperBacking", bm_table, mat_list, coll, parent=ctrl_table,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 3. DOMO ELIPSOIDAL 304L DE 16 GAJOS ESTANCOS + CORDONES TIG + COLLARÍN POLAR
    # ==========================================================================
    bm_dome = bmesh.new()
    gap_ang = 0.004
    for k in range(n_gores):
        th0 = (2.0 * math.pi * k) / n_gores + 0.5 * gap_ang
        th1 = (2.0 * math.pi * (k + 1)) / n_gores - 0.5 * gap_ang
        _add_closed_gore_panel(
            bm_dome,
            r_in=0.45,
            r_out=4.45,
            th0=th0,
            th1=th1,
            n_rad=lod.gore_rad_steps,
            n_ang=lod.gore_ang_steps,
            wall_t=0.045,
            z_base=1.453,
            dome_r_out=4.45,
            rise=1.80,
            mat_idx=mi["steel_304l"],
        )
        # Cordón continuo de soldadura meridiana ligeramente sobreelevado (tubo cerrado único, 0 no-manifold)
        seam_th = (2.0 * math.pi * k) / n_gores
        ca, sa = math.cos(seam_th), math.sin(seam_th)
        n_bead = 6 if lod.profile == "CINEMA" else 4
        bead_pts = [
            Vector((
                (0.50 + (3.90 * s) / n_bead) * ca,
                (0.50 + (3.90 * s) / n_bead) * sa,
                _dome_z(0.50 + (3.90 * s) / n_bead, z_base=1.453, r_outer=4.45, rise=1.80) + 0.048,
            ))
            for s in range(n_bead + 1)
        ]
        _add_closed_tube_polyline(bm_dome, bead_pts, radius=0.016, segs=6, mat_idx=mi["galvanized"])

    # Collarín polar apernado (r = 0.45..0.82 m, Z_apex = 3.25 m)
    geo.add_flanged_bolt_ring(
        bm_dome, center=(0.0, 0.0, 3.27), normal=(0.0, 0.0, 1.0),
        flange_od=1.60, flange_id=0.90, flange_thick=0.045,
        pcd=1.26, bolt_count=lod.polar_bolts, bolt_radius=0.020,
        add_nuts=False, segs_ring=lod.cyl_segs,
        mat_flange_idx=mi["steel_304l"], mat_bolt_idx=mi["galvanized"],
    )
    # Falda perimetral Y-ring inferior apoyada sobre mesa datum Z=1.45 m
    geo._add_hollow_ring_solid(
        bm_dome, Vector((0.0, 0.0, 1.482)), Vector((0.0, 0.0, 1.0)),
        outer_r=4.495, inner_r=4.41, thickness=0.06, segs=max(32, lod.cyl_segs * 2),
        mat_idx=mi["steel_304l"],
    )

    _offset_bm(bm_dome, (-table_pivot[0], -table_pivot[1], -table_pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_15_Dome_304L_16Gores", bm_dome, mat_list, coll, parent=ctrl_table,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 4. CTRL_GoreClamps (16 mordazas neumáticas radiales en Z_world = 1.45 m)
    # ==========================================================================
    clamps_world_pivot = (0.0, 0.0, 1.45)
    clamps_local_rel = (
        clamps_world_pivot[0] - table_pivot[0],
        clamps_world_pivot[1] - table_pivot[1],
        clamps_world_pivot[2] - table_pivot[2],
    )
    ctrl_clamps = geo.create_ctrl_empty(
        "CTRL_GoreClamps", location=clamps_local_rel, coll=coll, parent=ctrl_table,
        display_type="ARROWS", size=0.45,
    )
    con_clamps = ctrl_clamps.constraints.new(type="LIMIT_LOCATION")
    con_clamps.owner_space = "LOCAL"
    con_clamps.use_min_x = True
    con_clamps.use_max_x = True
    con_clamps.min_x = clamps_local_rel[0]
    con_clamps.max_x = clamps_local_rel[0]
    con_clamps.use_min_y = True
    con_clamps.use_max_y = True
    con_clamps.min_y = clamps_local_rel[1]
    con_clamps.max_y = clamps_local_rel[1]
    con_clamps.use_min_z = True
    con_clamps.use_max_z = True
    con_clamps.min_z = clamps_local_rel[2] - 0.01
    con_clamps.max_z = clamps_local_rel[2] + 0.08

    bm_clamps = bmesh.new()
    for k in range(n_gores):
        ang = (2.0 * math.pi * (k + 0.5)) / n_gores
        ca, sa = math.cos(ang), math.sin(ang)
        # Vástago cromado móvil (siempre insertado dentro de la camisa fija Z=1.40..1.74) y zapata prensa amarilla
        geo.add_cylinder_between(
            bm_clamps, (4.515 * ca, 4.515 * sa, 1.54), (4.505 * ca, 4.505 * sa, 1.90),
            r0=0.022, segs=lod.small_cyl_segs, bevel_caps=0.003, mat_idx=mi["chrome_rod"],
        )
        geo.add_beveled_box(
            bm_clamps, (4.485 * ca, 4.485 * sa, 1.91), (0.14, 0.10, 0.06),
            rot_euler=(0.0, 0.0, ang), bevel_width=0.005, bevel_segments=1,
            mat_idx=mi["caution_yellow"],
        )

    _offset_bm(bm_clamps, (-clamps_world_pivot[0], -clamps_world_pivot[1], -clamps_world_pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_15_GoreClamps_16x", bm_clamps, mat_list, coll, parent=ctrl_clamps,
        uv_mode="BOX", uv_scale=0.5, sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 5. CTRL_OrbitalArm_Pitch (Arco orbital curvo + carro TIG/Láser + drag chain)
    # ==========================================================================
    arm_pivot = (4.25, 0.0, 3.20)
    ctrl_arm = geo.create_ctrl_empty(
        "CTRL_OrbitalArm_Pitch", location=arm_pivot, coll=coll, parent=root,
        display_type="ARROWS", size=0.50,
    )
    con_arm = ctrl_arm.constraints.new(type="LIMIT_ROTATION")
    con_arm.owner_space = "LOCAL"
    con_arm.use_limit_y = True
    con_arm.min_y = math.radians(0.0)
    con_arm.max_y = math.radians(45.0)

    bm_arm = bmesh.new()
    xs = [4.25 - (4.60 * i) / lod.arch_steps for i in range(lod.arch_steps + 1)]
    # Viga cajón curva principal del arco orbital (Z hasta ~4.45 m)
    _add_curved_arch_beam(
        bm_arm, xs, _arch_center_z, half_w=0.14, half_h=0.10, mat_idx=mi["miller_blue"]
    )
    # Doble carril guía cromado en flancos del arco
    for sy in (-0.155, 0.155):
        pts_rail = [Vector((x, sy, _arch_center_z(x) - 0.04)) for x in xs]
        for i in range(len(pts_rail) - 1):
            geo.add_cylinder_between(
                bm_arm, tuple(pts_rail[i]), tuple(pts_rail[i + 1]),
                r0=0.018, segs=8, mat_idx=mi["chrome_rod"],
            )

    # Cadena portacables curva sobre el lomo del arco (alcanza Z_max = 4.50 m exacto)
    drag_pts = [
        (x, 0.0, _arch_center_z(x) + 0.11)
        for x in [4.10 - (3.60 * i) / 8 for i in range(9)]
    ]
    geo.add_drag_chain(
        bm_arm, drag_pts, width=0.12, height=0.055, link_pitch=lod.drag_pitch,
        up_hint=(0.0, 0.0, 1.0), mat_body_idx=mi["cast_iron"], mat_pin_idx=mi["galvanized"],
    )

    # Carro orbital motorizado de soldadura TIG/Láser a mitad de meridiano (X ~ 2.25)
    cx_head = 2.25
    cz_head = _arch_center_z(cx_head)
    geo.add_beveled_box(
        bm_arm, (cx_head, 0.0, cz_head - 0.14), (0.56, 0.44, 0.32),
        rot_euler=(0.0, -0.30, 0.0), bevel_width=0.012, bevel_segments=lod.bevel_segs,
        mat_idx=mi["caution_yellow"],
    )
    # Eje vertical de aproximación Z + antorcha GTAW/Láser + boquilla cobre (con luz libre sobre cordón)
    z_dome_tip = _dome_z(cx_head - 0.20, z_base=1.453, r_outer=4.45, rise=1.80)
    geo.add_cylinder_between(
        bm_arm, (cx_head, 0.0, cz_head - 0.28), (cx_head - 0.14, 0.0, z_dome_tip + 0.245),
        r0=0.055, segs=lod.small_cyl_segs, bevel_caps=0.006, mat_idx=mi["chrome_rod"],
    )
    geo.add_cylinder_between(
        bm_arm, (cx_head - 0.14, 0.0, z_dome_tip + 0.245), (cx_head - 0.20, 0.0, z_dome_tip + 0.105),
        r0=0.045, r1=0.022, segs=lod.small_cyl_segs, mat_idx=mi["copper"],
    )
    # Carrete de hilo ER308LSi y sensor óptico seam-tracker
    geo.add_cylinder_between(
        bm_arm, (cx_head + 0.12, -0.32, cz_head - 0.08), (cx_head + 0.12, -0.22, cz_head - 0.08),
        r0=0.16, segs=lod.cyl_segs, bevel_caps=0.008, mat_idx=mi["galvanized"],
    )
    geo.add_beveled_box(
        bm_arm, (cx_head - 0.28, 0.18, cz_head - 0.34), (0.14, 0.12, 0.16),
        bevel_width=0.005, bevel_segments=1, mat_idx=mi["spacex_slate"],
    )
    geo.add_cylinder_between(
        bm_arm, (cx_head - 0.28, 0.18, cz_head - 0.42), (cx_head - 0.28, 0.18, cz_head - 0.45),
        r0=0.026, segs=8, mat_idx=mi["led_amber"],
    )
    # Mangueras umbilicales desde pedestal al carro
    geo.add_catenary_hose(
        bm_arm, (4.10, 0.14, 3.25), (cx_head + 0.24, 0.18, cz_head - 0.10),
        sag=0.14, radius=0.020, segs_length=lod.hose_len_segs, segs_radial=lod.hose_rad_segs,
        mat_hose_idx=mi["rubber_hose"], mat_fitting_idx=mi["brass"],
    )

    _offset_bm(bm_arm, (-arm_pivot[0], -arm_pivot[1], -arm_pivot[2]))
    geo.finish_bmesh_to_object(
        "MCH_15_OrbitalArch_WeldCarriage", bm_arm, mat_list, coll, parent=ctrl_arm,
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
        build_mch15("CINEMA")
        blend_out = Path(config_paths.get_machinery_blend_path(ASSET_ID, FAMILY))
        blend_out.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_out))
        print(f"[{ASSET_ID}] Saved Perfil B .blend -> {blend_out}")

    if prof in ("WEBGL", "BOTH"):
        build_mch15("WEBGL")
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
