#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_01_coil_304l_hero.py
==============================
Generador paramétrico 100% original (Python/BMesh) en Blender 5.1.2 para
`MCH_01_coil_304l_hero` (Bobina maestra de acero inoxidable 304L con cuna en V
estructural y banda desenrollada).

Especificaciones clave:
  - Envolvente nominal: 2.10 m (X) x 1.90 m (Y) x 2.05 m (Z), base en Z = 0.000 m.
  - Bobina 304L: OD = 1.850 m (R = 0.925 m), ancho = 1.830 m (Y in [-0.915, +0.915]),
    alma interior ID = 0.620 m (R = 0.310 m), espesor de chapa = 3.97 mm.
  - Rig: `CTRL_Empty` (`CTRL_Coil_Body`, `CTRL_Unroll_Strip`).
  - Doble perfil: `--profile CINEMA|WEBGL|BOTH` (por defecto `BOTH`).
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

ASSET_ID = "MCH_01_coil_304l_hero"
FAMILY = "W1"
UV_SCALE = 0.5

COIL_R_OUT = 0.925
COIL_R_IN_BORE = 0.310
COIL_R_IN_STEEL = 0.316
COIL_WIDTH = 1.830
COIL_HALF_W = 0.5 * COIL_WIDTH
SHEET_THICK = 0.00397
COIL_CENTER_Z = 1.125


def _build_materials(profile: str) -> Tuple[List[bpy.types.Material], Dict[str, int]]:
    base = pbr.build_machinery_materials(profile=profile)
    slit_edge = pbr.make_steel_304l_mat(
        name="MCH_Mat_Steel_304L_SlitEdge",
        profile=profile,
        brushed_scale=36.0,
        oil_canning_strength=0.014,
        metallic=0.94,
        rough_min=0.26,
        rough_max=0.38,
        anisotropic=0.25,
    )
    mat_map = {
        "steel_304l": base["steel_304l"],
        "slit_edge": slit_edge,
        "spacex_slate": base["spacex_slate"],
        "structural_steel": base["structural_steel"],
        "cast_iron": base["cast_iron"],
        "galvanized": base["galvanized"],
        "wood_cradle": base["wood_cradle"],
        "rubber_tire": base["rubber_tire"],
        "hazard_stripes": base["hazard_stripes"],
        "wll_plate": base["wll_plate"],
        "safety_sign": base["safety_sign"],
    }
    keys = list(mat_map.keys())
    return [mat_map[k] for k in keys], {k: i for i, k in enumerate(keys)}


def _add_revolved_y_solid(
    bm: bmesh.types.BMesh,
    profile_ry: Sequence[Tuple[float, float]],
    segs: int,
    seg_mat_indices: Sequence[int],
) -> List[bmesh.types.BMFace]:
    """Revoluciona un perfil cerrado (r, y) 360 grados alrededor del eje Y."""
    n_pts = len(profile_ry)
    rings: List[List[bmesh.types.BMVert]] = []
    for s in range(segs):
        ang = (2.0 * math.pi * s) / segs
        ca, sa = math.cos(ang), math.sin(ang)
        ring = [bm.verts.new((r * ca, y, r * sa)) for r, y in profile_ry]
        rings.append(ring)

    faces: List[bmesh.types.BMFace] = []
    for s in range(segs):
        ns = (s + 1) % segs
        r0 = rings[s]
        r1 = rings[ns]
        for i in range(n_pts):
            ni = (i + 1) % n_pts
            f = bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
            f.material_index = seg_mat_indices[i]
            faces.append(f)

    geo._recalc_part_normals(bm, faces)
    return faces


def _build_cradle_bmesh(
    bm: bmesh.types.BMesh,
    mats: Dict[str, int],
    is_cinema: bool,
) -> None:
    """Cuna estructural en V (acero + madera técnica + neopreno) con base en Z=0.000 m."""
    bevel_seg = 2 if is_cinema else 1
    segs_cyl = 14 if is_cinema else 10

    # 1. 4 zapatas elastoméricas de apoyo en el suelo (Z = 0.000 .. 0.020 m)
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            geo.add_beveled_box(
                bm,
                center=(sx * 0.89, sy * 0.875, 0.010),
                dims=(0.24, 0.14, 0.020),
                bevel_width=0.004,
                bevel_segments=1,
                mat_idx=mats["rubber_tire"],
            )

    # 2. Largueros longitudinales RHS 120x100 a lo largo de X (Z = 0.020 .. 0.140 m)
    for sy in (-0.875, 0.875):
        geo.add_structural_beam(
            bm,
            (-1.010, sy, 0.080),
            (1.010, sy, 0.080),
            profile="RHS",
            height=0.120,
            width=0.100,
            web_t=0.010,
            bevel_width=0.003,
            mat_idx=mats["spacex_slate"],
        )

    # 3. 4 vigas transversales perfil I (140x100 mm) entre Y = -0.920 y +0.920 (Z = 0.040 .. 0.180 m)
    for tx in (-0.82, -0.32, 0.32, 0.82):
        geo.add_structural_beam(
            bm,
            (tx, -0.920, 0.110),
            (tx, 0.920, 0.110),
            profile="I",
            height=0.140,
            width=0.100,
            web_t=0.012,
            flange_t=0.016,
            bevel_width=0.002,
            mat_idx=mats["spacex_slate"],
        )

    # 4. 2 bolsillos pasantes de horquilla (RHS huecos 220x110 mm en X = ±0.48 m, Z = 0.025 .. 0.135 m)
    for fx in (-0.48, 0.48):
        geo.add_structural_beam(
            bm,
            (fx, -0.915, 0.080),
            (fx, 0.915, 0.080),
            profile="RHS",
            height=0.110,
            width=0.220,
            web_t=0.012,
            bevel_width=0.003,
            mat_idx=mats["structural_steel"],
        )
        # Collares de refuerzo en bocas de horquilla (Y = ±0.905)
        for sy in (-0.905, 0.905):
            geo.add_beveled_box(
                bm,
                center=(fx, sy, 0.140),
                dims=(0.240, 0.030, 0.018),
                bevel_width=0.003,
                bevel_segments=1,
                mat_idx=mats["hazard_stripes"],
            )

    # 5. Topes de esquina con franjas hazard y guías laterales exactas (X=±1.050, Y=±0.950)
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            geo.add_beveled_box(
                bm,
                center=(sx * 1.020, sy * 0.915, 0.080),
                dims=(0.060, 0.070, 0.120),
                bevel_width=0.006,
                bevel_segments=bevel_seg,
                mat_idx=mats["hazard_stripes"],
            )
            # Orejetas D-lug de amarre/izado en esquinas
            geo.add_beveled_box(
                bm,
                center=(sx * 0.955, sy * 0.875, 0.175),
                dims=(0.075, 0.056, 0.070),
                bevel_width=0.005,
                bevel_segments=1,
                mat_idx=mats["structural_steel"],
            )
            geo.add_cylinder_between(
                bm,
                (sx * 0.955, sy * 0.835, 0.185),
                (sx * 0.955, sy * 0.915, 0.185),
                r0=0.015,
                segs=segs_cyl,
                bevel_caps=0.002,
                mat_idx=mats["cast_iron"],
            )
            # Cartela triangular / placa de refuerzo con pernos M20
            geo.add_beveled_box(
                bm,
                center=(sx * 0.82, sy * 0.875, 0.160),
                dims=(0.140, 0.090, 0.020),
                bevel_width=0.003,
                bevel_segments=1,
                mat_idx=mats["structural_steel"],
            )
            for bx_off in (-0.042, 0.042):
                geo.add_hex_bolt(
                    bm,
                    pos=(sx * 0.82 + bx_off, sy * 0.875, 0.170),
                    normal=(0.0, 0.0, 1.0),
                    bolt_radius=0.011,
                    head_height=0.011,
                    with_washer=True,
                    mat_idx=mats["galvanized"],
                )

    # Guías protectoras laterales en Y = ±0.935 (cara exterior ±0.950 m -> depth_y = 1.900 m)
    for sy in (-1.0, 1.0):
        for rx in (-0.64, 0.0, 0.64):
            geo.add_beveled_box(
                bm,
                center=(rx, sy * 0.935, 0.085),
                dims=(0.24, 0.030, 0.070),
                bevel_width=0.004,
                bevel_segments=1,
                mat_idx=mats["rubber_tire"],
            )

    # 6. Cunas anguladas en V (±34 deg) de madera técnica + neopreno + cartelas metálicas
    saddle_ang = math.radians(34.0)
    for sx in (-1.0, 1.0):
        rot_y = -sx * saddle_ang
        n_out = Vector((sx * math.sin(saddle_ang), 0.0, -math.cos(saddle_ang)))
        p_contact = Vector((
            sx * COIL_R_OUT * math.sin(saddle_ang),
            0.0,
            COIL_CENTER_Z - COIL_R_OUT * math.cos(saddle_ang),
        ))

        # Tira continua de neopreno (24 mm espesor)
        pad_c = p_contact + n_out * 0.012
        geo.add_beveled_box(
            bm,
            center=tuple(pad_c),
            dims=(0.165, 1.78, 0.024),
            rot_euler=(0.0, rot_y, 0.0),
            bevel_width=0.003,
            bevel_segments=1,
            mat_idx=mats["rubber_tire"],
        )
        # Costillas transversales de neopreno para agarre antideslizante
        for ry in (-0.72, -0.43, -0.14, 0.14, 0.43, 0.72):
            rib_c = p_contact + n_out * 0.016 + Vector((0.0, ry, 0.0))
            geo.add_beveled_box(
                bm,
                center=tuple(rib_c),
                dims=(0.170, 0.080, 0.028),
                rot_euler=(0.0, rot_y, 0.0),
                bevel_width=0.003,
                bevel_segments=1,
                mat_idx=mats["rubber_tire"],
            )

        # Viga de madera dura técnica (180x110 mm) bajo el neopreno
        wood_c = p_contact + n_out * (0.024 + 0.055)
        geo.add_beveled_box(
            bm,
            center=tuple(wood_c),
            dims=(0.185, 1.80, 0.110),
            rot_euler=(0.0, rot_y, 0.0),
            bevel_width=0.006,
            bevel_segments=bevel_seg,
            mat_idx=mats["wood_cradle"],
        )

        # Canaleta/cuna metálica y cartelas verticales apoyadas sobre vigas I (Z=0.18 m)
        pocket_c = p_contact + n_out * (0.024 + 0.110 + 0.014)
        geo.add_beveled_box(
            bm,
            center=tuple(pocket_c),
            dims=(0.205, 1.82, 0.028),
            rot_euler=(0.0, rot_y, 0.0),
            bevel_width=0.003,
            bevel_segments=1,
            mat_idx=mats["spacex_slate"],
        )

        # Soportes pedestal triangulados en 4 estaciones Y (-0.82, -0.32, +0.32, +0.82)
        for gy in (-0.82, -0.32, 0.32, 0.82):
            geo.add_beveled_box(
                bm,
                center=(sx * 0.62, gy, 0.255),
                dims=(0.21, 0.075, 0.170),
                bevel_width=0.004,
                bevel_segments=1,
                mat_idx=mats["structural_steel"],
            )
            geo.add_beveled_box(
                bm,
                center=(sx * 0.48, gy, 0.215),
                dims=(0.14, 0.068, 0.095),
                bevel_width=0.003,
                bevel_segments=1,
                mat_idx=mats["spacex_slate"],
            )
            # Perno de sujeción en la cara exterior de la canaleta de madera
            bolt_p = wood_c + Vector((sx * 0.095, gy, 0.0))
            geo.add_hex_bolt(
                bm,
                pos=tuple(bolt_p),
                normal=(sx, 0.0, 0.0),
                bolt_radius=0.010,
                head_height=0.010,
                with_washer=True,
                mat_idx=mats["galvanized"],
            )

    # 7. Placas grabadas WLL / Colada (28.5 t · 304L) y señal de precaución
    # Cara frontal -Y (zona macro)
    geo.add_beveled_box(
        bm,
        center=(0.64, -0.942, 0.095),
        dims=(0.24, 0.012, 0.095),
        bevel_width=0.002,
        bevel_segments=1,
        mat_idx=mats["wll_plate"],
    )
    geo.add_beveled_box(
        bm,
        center=(0.30, -0.942, 0.095),
        dims=(0.18, 0.012, 0.095),
        bevel_width=0.002,
        bevel_segments=1,
        mat_idx=mats["safety_sign"],
    )
    for rx in (0.53, 0.75, 0.22, 0.38):
        for rz in (0.058, 0.132):
            geo.add_hex_bolt(
                bm,
                pos=(rx, -0.948, rz),
                normal=(0.0, -1.0, 0.0),
                bolt_radius=0.005,
                head_height=0.005,
                with_washer=False,
                mat_idx=mats["steel_304l"],
            )
    # Cara trasera +Y
    geo.add_beveled_box(
        bm,
        center=(-0.64, 0.942, 0.095),
        dims=(0.24, 0.012, 0.095),
        bevel_width=0.002,
        bevel_segments=1,
        mat_idx=mats["wll_plate"],
    )


def _build_coil_body_bmesh(
    bm: bmesh.types.BMesh,
    mats: Dict[str, int],
    is_cinema: bool,
) -> None:
    """Bobina 304L estanca alrededor del eje Y local con relieves concéntricos, alma y solapa."""
    segs = 64 if is_cinema else 40
    n_bands = 10

    # Perfil cerrado (r, y) para el rollo principal 304L
    pts: List[Tuple[float, float]] = []
    seg_mats: List[int] = []

    def _add_pt(r: float, y: float, mat_after: int) -> None:
        pts.append((r, y))
        seg_mats.append(mat_after)

    # Pared exterior (r=0.925) con biseles de 3 mm en extremos Y=±0.915
    _add_pt(COIL_R_OUT, -COIL_HALF_W + 0.003, mats["steel_304l"])
    _add_pt(COIL_R_OUT, COIL_HALF_W - 0.003, mats["steel_304l"])
    _add_pt(COIL_R_OUT - 0.003, COIL_HALF_W, mats["steel_304l"])

    # Cara +Y: 10 bandas concéntricas escalonadas (relieve de laminación/fleje)
    r_hi = COIL_R_OUT - 0.006
    r_lo = COIL_R_IN_STEEL + 0.006
    for b in range(n_bands):
        r0 = r_hi - (r_hi - r_lo) * (b / n_bands)
        r1 = r_hi - (r_hi - r_lo) * ((b + 1) / n_bands)
        y_step = COIL_HALF_W if (b % 2 == 0) else (COIL_HALF_W - 0.0020)
        mat_b = mats["slit_edge"] if (b % 2 == 1) else mats["steel_304l"]
        _add_pt(r0 - 0.002, y_step, mat_b)
        _add_pt(r1 + 0.002, y_step, mats["slit_edge"])

    # Bisel interior +Y y pared interior (r=0.316)
    _add_pt(COIL_R_IN_STEEL + 0.003, COIL_HALF_W, mats["steel_304l"])
    _add_pt(COIL_R_IN_STEEL, COIL_HALF_W - 0.003, mats["steel_304l"])
    _add_pt(COIL_R_IN_STEEL, -COIL_HALF_W + 0.003, mats["steel_304l"])
    _add_pt(COIL_R_IN_STEEL + 0.003, -COIL_HALF_W, mats["steel_304l"])

    # Cara -Y: 10 bandas concéntricas escalonadas desde r_lo hasta r_hi
    for b in range(n_bands - 1, -1, -1):
        r0 = r_hi - (r_hi - r_lo) * (b / n_bands)
        r1 = r_hi - (r_hi - r_lo) * ((b + 1) / n_bands)
        y_step = -COIL_HALF_W if (b % 2 == 0) else (-COIL_HALF_W + 0.0020)
        mat_b = mats["slit_edge"] if (b % 2 == 1) else mats["steel_304l"]
        _add_pt(r1 + 0.002, y_step, mat_b)
        _add_pt(r0 - 0.002, y_step, mats["slit_edge"])

    _add_pt(COIL_R_OUT - 0.003, -COIL_HALF_W, mats["steel_304l"])

    _add_revolved_y_solid(bm, pts, segs=segs, seg_mat_indices=seg_mats)

    # Casquillo interior galvanizado del alma (ID exacto = 0.620 m -> R_in = 0.310 m)
    liner_pts = [
        (COIL_R_IN_STEEL - 0.0004, -COIL_HALF_W),
        (COIL_R_IN_STEEL - 0.0004, COIL_HALF_W),
        (COIL_R_IN_BORE + 0.002, COIL_HALF_W + 0.001),
        (COIL_R_IN_BORE, COIL_HALF_W - 0.001),
        (COIL_R_IN_BORE, -COIL_HALF_W + 0.001),
        (COIL_R_IN_BORE + 0.002, -COIL_HALF_W - 0.001),
    ]
    _add_revolved_y_solid(
        bm,
        liner_pts,
        segs=segs,
        seg_mat_indices=[mats["galvanized"]] * len(liner_pts),
    )

    # Escalón de solape de última espira (theta = -14 deg .. 0 deg) hacia el punto de despegue +X
    arc_steps = 6 if is_cinema else 4
    r_a = COIL_R_OUT - 0.0004
    r_b = COIL_R_OUT + SHEET_THICK
    lap_rings: List[Tuple[List[bmesh.types.BMVert], List[bmesh.types.BMVert]]] = []
    for k in range(arc_steps + 1):
        ang = math.radians(-14.0 + 14.0 * (k / arc_steps))
        ca, sa = math.cos(ang), math.sin(ang)
        v_in_m = bm.verts.new((r_a * ca, -COIL_HALF_W, r_a * sa))
        v_in_p = bm.verts.new((r_a * ca, COIL_HALF_W, r_a * sa))
        v_out_m = bm.verts.new((r_b * ca, -COIL_HALF_W, r_b * sa))
        v_out_p = bm.verts.new((r_b * ca, COIL_HALF_W, r_b * sa))
        lap_rings.append(([v_in_m, v_in_p], [v_out_m, v_out_p]))

    lap_faces: List[bmesh.types.BMFace] = []
    # Tapas inicial y final del tramo solapado
    in0, out0 = lap_rings[0]
    lap_faces.append(bm.faces.new((in0[0], out0[0], out0[1], in0[1])))
    in_e, out_e = lap_rings[-1]
    lap_faces.append(bm.faces.new((in_e[1], out_e[1], out_e[0], in_e[0])))
    for k in range(arc_steps):
        ia, oa = lap_rings[k]
        ib, ob = lap_rings[k + 1]
        lap_faces.append(bm.faces.new((oa[0], ob[0], ob[1], oa[1])))
        lap_faces.append(bm.faces.new((ia[1], ib[1], ib[0], ia[0])))
        lap_faces.append(bm.faces.new((ia[0], ib[0], ob[0], oa[0])))
        lap_faces.append(bm.faces.new((oa[1], ob[1], ib[1], ia[1])))
    geo._recalc_part_normals(bm, lap_faces)
    for f in lap_faces:
        f.material_index = mats["steel_304l"]

    # Proyección UV cilíndrica explícita alrededor del eje Y
    geo.apply_cylindrical_uv(bm, axis="Y", radius_ref=COIL_R_OUT, scale=UV_SCALE)


def _add_closed_strap_loop(
    bm: bmesh.types.BMesh,
    pts_xz: Sequence[Tuple[float, float]],
    y_center: float,
    strap_w: float,
    thick: float,
    mat_idx: int,
) -> List[bmesh.types.BMFace]:
    """Construye un fleje cerrado estanco a lo largo de un bucle 2D (x, z)."""
    n = len(pts_xz)
    hy = 0.5 * strap_w
    ring_in_m: List[bmesh.types.BMVert] = []
    ring_in_p: List[bmesh.types.BMVert] = []
    ring_out_m: List[bmesh.types.BMVert] = []
    ring_out_p: List[bmesh.types.BMVert] = []

    for i in range(n):
        p_prev = Vector((pts_xz[(i - 1) % n][0], 0.0, pts_xz[(i - 1) % n][1]))
        p_curr = Vector((pts_xz[i][0], 0.0, pts_xz[i][1]))
        p_next = Vector((pts_xz[(i + 1) % n][0], 0.0, pts_xz[(i + 1) % n][1]))
        t1 = (p_curr - p_prev).normalized()
        t2 = (p_next - p_curr).normalized()
        n1 = Vector((t1.z, 0.0, -t1.x))
        n2 = Vector((t2.z, 0.0, -t2.x))
        n_avg = n1 + n2
        if n_avg.length < 1e-6:
            n_avg = n1
        else:
            n_avg.normalize()
        # Asegurar que n_avg apunta hacia el exterior del centro (0,0,0) o respecto al bucle
        p_in = p_curr
        p_out = p_curr + n_avg * thick
        ring_in_m.append(bm.verts.new((p_in.x, y_center - hy, p_in.z)))
        ring_in_p.append(bm.verts.new((p_in.x, y_center + hy, p_in.z)))
        ring_out_m.append(bm.verts.new((p_out.x, y_center - hy, p_out.z)))
        ring_out_p.append(bm.verts.new((p_out.x, y_center + hy, p_out.z)))

    faces: List[bmesh.types.BMFace] = []
    for i in range(n):
        ni = (i + 1) % n
        faces.append(bm.faces.new((ring_out_m[i], ring_out_m[ni], ring_out_p[ni], ring_out_p[i])))
        faces.append(bm.faces.new((ring_in_p[i], ring_in_p[ni], ring_in_m[ni], ring_in_m[i])))
        faces.append(bm.faces.new((ring_in_m[i], ring_in_m[ni], ring_out_m[ni], ring_out_m[i])))
        faces.append(bm.faces.new((ring_out_p[i], ring_out_p[ni], ring_in_p[ni], ring_in_p[i])))
    geo._recalc_part_normals(bm, faces)
    for f in faces:
        f.material_index = mat_idx
    return faces


def _build_coil_hardware_bmesh(
    bm: bmesh.types.BMesh,
    mats: Dict[str, int],
    is_cinema: bool,
) -> None:
    """Flejes circunferenciales y radiales, sellos crimpados, cantoneras y etiqueta de colada."""
    segs = 64 if is_cinema else 40
    bevel_seg = 2 if is_cinema else 1

    # 1. 4 flejes circunferenciales de acero templado azulado (32 x 4 mm) con sellos crimpados en +X/+Z
    for y_pos in (-0.68, -0.24, 0.24, 0.68):
        # Orden en (x, z) horario para que (t.z, -t.x) apunte hacia afuera radialmente
        loop_xz = [
            (
                (COIL_R_OUT + 0.0005) * math.cos(-2.0 * math.pi * k / segs),
                (COIL_R_OUT + 0.0005) * math.sin(-2.0 * math.pi * k / segs),
            )
            for k in range(segs)
        ]
        _add_closed_strap_loop(
            bm, loop_xz, y_center=y_pos, strap_w=0.032, thick=0.004, mat_idx=mats["structural_steel"]
        )
        # Sello metálico crimpado a theta = +22 deg (visible en 3/4 sobre la banda)
        seal_ang = math.radians(22.0)
        sx = (COIL_R_OUT + 0.0045) * math.cos(seal_ang)
        sz = (COIL_R_OUT + 0.0045) * math.sin(seal_ang)
        geo.add_beveled_box(
            bm,
            center=(sx, y_pos, sz),
            dims=(0.012, 0.042, 0.056),
            rot_euler=(0.0, -seal_ang, 0.0),
            bevel_width=0.002,
            bevel_segments=1,
            mat_idx=mats["galvanized"],
        )

    # 2. 3 flejes radiales pasantes por el alma (60, 170, 270 deg — libres de cuna y tira)
    for ang_deg in (60.0, 170.0, 270.0):
        ang = math.radians(ang_deg)
        ca, sa = math.cos(ang), math.sin(ang)
        # Sección rectangular cerrada en el plano radial-Y
        r_in_s = COIL_R_IN_BORE - 0.003
        r_out_s = COIL_R_OUT + 0.005
        y_s = COIL_HALF_W + 0.004
        loop_ry = [
            (r_in_s, -y_s),
            (r_in_s, y_s),
            (r_out_s, y_s),
            (r_out_s, -y_s),
        ]
        n = len(loop_ry)
        hw = 0.016
        t_dir = Vector((-sa, 0.0, ca))
        r_dir = Vector((ca, 0.0, sa))
        r_in_pts = []
        r_out_pts = []
        # Puntos en bucle cerrado con offset normal hacia afuera
        normals_ry = [(-1.0, 0.0), (0.0, 1.0), (1.0, 0.0), (0.0, -1.0)]
        thick_s = 0.004
        for idx, (rr, yy) in enumerate(loop_ry):
            nr_prev, ny_prev = normals_ry[(idx - 1) % n]
            nr_cur, ny_cur = normals_ry[idx]
            dr = (nr_prev + nr_cur)
            dy = (ny_prev + ny_cur)
            c_in = r_dir * rr + Vector((0.0, yy, 0.0))
            c_out = r_dir * (rr + dr * thick_s) + Vector((0.0, yy + dy * thick_s, 0.0))
            r_in_pts.append((bm.verts.new(tuple(c_in - t_dir * hw)), bm.verts.new(tuple(c_in + t_dir * hw))))
            r_out_pts.append((bm.verts.new(tuple(c_out - t_dir * hw)), bm.verts.new(tuple(c_out + t_dir * hw))))

        s_faces: List[bmesh.types.BMFace] = []
        for i in range(n):
            ni = (i + 1) % n
            i0a, i0b = r_in_pts[i]
            i1a, i1b = r_in_pts[ni]
            o0a, o0b = r_out_pts[i]
            o1a, o1b = r_out_pts[ni]
            s_faces.append(bm.faces.new((o0a, o1a, o1b, o0b)))
            s_faces.append(bm.faces.new((i0b, i1b, i1a, i0a)))
            s_faces.append(bm.faces.new((i0a, i1a, o1a, o0a)))
            s_faces.append(bm.faces.new((o0b, o1b, i1b, i0b)))
        geo._recalc_part_normals(bm, s_faces)
        for f in s_faces:
            f.material_index = mats["structural_steel"]

        # Cantoneras protectoras de borde interior en ±Y y sello crimpado en cara -Y
        for sy_end in (-1.0, 1.0):
            clip_p = r_dir * (COIL_R_IN_BORE + 0.020) + Vector((0.0, sy_end * (COIL_HALF_W + 0.006), 0.0))
            geo.add_beveled_box(
                bm,
                center=tuple(clip_p),
                dims=(0.055, 0.012, 0.048),
                rot_euler=(0.0, -ang, 0.0),
                bevel_width=0.002,
                bevel_segments=1,
                mat_idx=mats["galvanized"],
            )
        seal_p = r_dir * (0.5 * (COIL_R_IN_BORE + COIL_R_OUT)) + Vector((0.0, -(COIL_HALF_W + 0.008), 0.0))
        geo.add_beveled_box(
            bm,
            center=tuple(seal_p),
            dims=(0.052, 0.012, 0.042),
            rot_euler=(0.0, -ang, 0.0),
            bevel_width=0.002,
            bevel_segments=1,
            mat_idx=mats["galvanized"],
        )

    # 3. Etiqueta colgante de número de colada / lote térmico con lazo de alambre en cara -Y del alma
    wire_pts = [
        (-0.312, -0.916, -0.02),
        (-0.320, -0.938, -0.04),
        (-0.315, -0.946, -0.08),
        (-0.305, -0.936, -0.04),
        (-0.312, -0.916, -0.02),
    ]
    for i in range(len(wire_pts) - 1):
        geo.add_cylinder_between(
            bm,
            wire_pts[i],
            wire_pts[i + 1],
            r0=0.0025,
            segs=8,
            mat_idx=mats["steel_304l"],
        )
    geo.add_beveled_box(
        bm,
        center=(-0.314, -0.946, -0.140),
        dims=(0.068, 0.005, 0.115),
        rot_euler=(math.radians(4.0), 0.0, math.radians(-12.0)),
        bevel_width=0.0015,
        bevel_segments=bevel_seg,
        mat_idx=mats["wll_plate"],
    )


def _build_unroll_strip_bmesh(
    bm: bmesh.types.BMesh,
    mats: Dict[str, int],
    is_cinema: bool,
) -> None:
    """Lengüeta de chapa 304L (3.97 mm) desenrollándose desde el punto tangente (0.923, 0, 1.125)."""
    segs = 12 if is_cinema else 8
    thick = SHEET_THICK
    hy = COIL_HALF_W

    # Trayectoria suave en coordenadas locales de CTRL_Unroll_Strip (origen en punto de despegue)
    # Termina en x_local = +0.123 (X_world = 1.048 <= 1.050), z_local = -0.240 (Z_world = 0.885)
    pts_in: List[Vector] = []
    pts_out: List[Vector] = []
    for k in range(segs + 1):
        t = k / segs
        # Curva tangente vertical al inicio que abre suavemente hacia +X
        lx = 0.122 * (t ** 1.35)
        lz = -0.240 * t
        # Vector normal saliente aproximado (+X)
        nx = 1.0 - 0.35 * t
        nz = 0.25 * t
        nrm = Vector((nx, 0.0, nz)).normalized()
        p0 = Vector((lx, 0.0, lz))
        p1 = p0 + nrm * thick
        pts_in.append(p0)
        pts_out.append(p1)

    rings_in = [(bm.verts.new((p.x, -hy, p.z)), bm.verts.new((p.x, hy, p.z))) for p in pts_in]
    rings_out = [(bm.verts.new((p.x, -hy, p.z)), bm.verts.new((p.x, hy, p.z))) for p in pts_out]

    faces: List[bmesh.types.BMFace] = []
    # Tapas superior e inferior
    faces.append(bm.faces.new((rings_in[0][0], rings_out[0][0], rings_out[0][1], rings_in[0][1])))
    faces.append(bm.faces.new((rings_in[-1][1], rings_out[-1][1], rings_out[-1][0], rings_in[-1][0])))
    for k in range(segs):
        ia, oa = rings_in[k], rings_out[k]
        ib, ob = rings_in[k + 1], rings_out[k + 1]
        faces.append(bm.faces.new((oa[0], ob[0], ob[1], oa[1])))
        faces.append(bm.faces.new((ia[1], ib[1], ib[0], ia[0])))
        faces.append(bm.faces.new((ia[0], ib[0], ob[0], oa[0])))
        faces.append(bm.faces.new((oa[1], ob[1], ib[1], ia[1])))

    geo._recalc_part_normals(bm, faces)
    for f in faces:
        f.material_index = mats["steel_304l"]


def build_asset(profile: str = "CINEMA") -> Tuple[Path, Path | None]:
    prof = profile.upper()
    is_cinema = prof == "CINEMA"

    geo.setup_metric_scene(clear_scene=True)
    mat_list, mats = _build_materials(prof)
    coll, root = geo.create_asset_hierarchy(ASSET_ID, clear_existing=False)

    # 1. Cuna estructural estática (en coordenadas del Root, base Z=0.000)
    bm_cradle = bmesh.new()
    _build_cradle_bmesh(bm_cradle, mats, is_cinema=is_cinema)
    geo.finish_bmesh_to_object(
        "MCH_01_Cradle_Assembly",
        bm_cradle,
        mat_list,
        coll,
        parent=root,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )

    # 2. Controlador rotacional del cuerpo de la bobina en eje Y (Z = 1.125 m)
    ctrl_coil = geo.create_ctrl_empty(
        "CTRL_Coil_Body",
        location=(0.0, 0.0, COIL_CENTER_Z),
        coll=coll,
        parent=root,
        size=0.45,
    )
    lim_coil = ctrl_coil.constraints.new(type="LIMIT_ROTATION")
    lim_coil.use_limit_x = True
    lim_coil.min_x = 0.0
    lim_coil.max_x = 0.0
    lim_coil.use_limit_z = True
    lim_coil.min_z = 0.0
    lim_coil.max_z = 0.0
    lim_coil.use_limit_y = True
    lim_coil.min_y = math.radians(-180.0)
    lim_coil.max_y = math.radians(180.0)
    lim_coil.owner_space = "LOCAL"

    bm_coil = bmesh.new()
    _build_coil_body_bmesh(bm_coil, mats, is_cinema=is_cinema)
    geo.finish_bmesh_to_object(
        "MCH_01_Coil_Body_Assembly",
        bm_coil,
        mat_list,
        coll,
        parent=ctrl_coil,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="NONE",
        uv_scale=UV_SCALE,
    )

    bm_hw = bmesh.new()
    _build_coil_hardware_bmesh(bm_hw, mats, is_cinema=is_cinema)
    geo.finish_bmesh_to_object(
        "MCH_01_Coil_Hardware_Assembly",
        bm_hw,
        mat_list,
        coll,
        parent=ctrl_coil,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )

    # 3. Controlador de despegue de banda desenrollada (4 mm) en punto tangente +X
    ctrl_strip = geo.create_ctrl_empty(
        "CTRL_Unroll_Strip",
        location=(COIL_R_OUT, 0.0, 0.0),
        coll=coll,
        parent=ctrl_coil,
        size=0.25,
    )
    lim_strip = ctrl_strip.constraints.new(type="LIMIT_ROTATION")
    lim_strip.use_limit_y = True
    lim_strip.min_y = math.radians(-35.0)
    lim_strip.max_y = math.radians(25.0)
    lim_strip.owner_space = "LOCAL"

    bm_strip = bmesh.new()
    _build_unroll_strip_bmesh(bm_strip, mats, is_cinema=is_cinema)
    geo.finish_bmesh_to_object(
        "MCH_01_Unroll_Strip_Assembly",
        bm_strip,
        mat_list,
        coll,
        parent=ctrl_strip,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )

    # Asegurar aterrizaje en Z = 0.000 m manteniendo MCH_01_coil_304l_hero_Root en (0, 0, 0)
    pbr.deduplicate_materials()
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
        blend1_path = blend_path.with_suffix(".blend1")
        if blend1_path.exists():
            blend1_path.unlink()
        rep = audit.audit_blend_against_spec(spec_path)
        print(
            f"[{ASSET_ID}] Audit CINEMA: status={rep['status']}, "
            f"tris={rep['triangles_perfil_b']}, uv={rep['uv_pct']}%"
        )
        if rep["status"] != "PASS":
            raise RuntimeError(f"Audit FAIL for {ASSET_ID}: {rep['errors']}")
        return blend_path, None

    # Exportar GLB Perfil A WebGL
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
        build_asset("CINEMA")
    if args.profile in ("WEBGL", "BOTH"):
        build_asset("WEBGL")
    return 0


if __name__ == "__main__":
    sys.exit(main())
