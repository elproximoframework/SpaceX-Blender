#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_30_catch_interface_steelwool_hero.py
==============================================
Constructor paramétrico 100% original (Python/BMesh) para Blender 5.1.2 del activo:
  MCH_30_catch_interface_steelwool_hero — Interfaz de Captura V3 Macro (85 mm),
  Almohadilla de Malla Tejida Inoxidable y Variante Comparativa Pyron.

Características principales:
- Envolvente métrica 1:1 Z-up: 2.40 x 1.60 x 1.80 m, base en Z = 0.000 m, origen (0, 0, 0).
- Interfaces 1:1 medidas frente a `pad2_chopsticks.blend` (raíl 0.32 x 0.52 m) y
  `ship_v3_modular.blend` (Catch Pin Ø 0.23-0.29 x 0.46 m, collar Ø 0.44 m, silla 0.56 x 0.92 m).
- Almohadilla comprimible 85 mm de malla tejida 304L (`MCH_Mat_Steel_Mesh_Woven`) con trenzado
  macro 3D estanco en Perfil B y cartucho de lamas escalonadas LOD en Perfil A.
- Variante comparativa Pyron OPAN desgastada en bandeja articulada dedicada (cero Z-fighting).
- Rig `CTRL_Empty` con `CTRL_CatchPin_SlideX`, `CTRL_Pad_CompressionZ`, `CTRL_PusherArm_Extend`
  y `CTRL_Variant_Pyron`.
- Perfiles duales `--profile CINEMA|WEBGL|BOTH` (por defecto `BOTH`).
"""

from __future__ import annotations

import argparse
import math
import sys
sys.dont_write_bytecode = True
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

_HERE = Path(__file__).resolve().parent
_SCRIPTS_DIR = _HERE.parent
for _p in (str(_SCRIPTS_DIR), str(_HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import config_paths  # noqa: E402
import machinery_geo_utils as geo  # noqa: E402
import machinery_pbr_kit as pbr  # noqa: E402

ASSET_ID = "MCH_30_catch_interface_steelwool_hero"
FAMILY = "W6"

PIVOT_CATCH_PIN = (0.0, 0.48, 1.09)
PIVOT_PAD_COMP = (-0.26, 0.0, 0.88)
PIVOT_PUSHER = (0.76, -0.44, 0.42)
PIVOT_PYRON = (-0.80, -0.75, 0.20)


def _shift_bmesh_to_pivot(bm: bmesh.types.BMesh, pivot_local_m: Tuple[float, float, float]) -> None:
    """Traslada los vértices de `bm` al espacio local del pivote para mantener la pose de reposo."""
    offset = Vector(pivot_local_m)
    for v in bm.verts:
        v.co -= offset


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    args_list = list(argv)
    if "--" in args_list:
        args_list = args_list[args_list.index("--") + 1 :]
    else:
        args_list = []
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--profile",
        choices=("CINEMA", "WEBGL", "BOTH"),
        default="BOTH",
        help="Perfil de construcción/exportación (por defecto BOTH)",
    )
    return ap.parse_args(args_list)


def _add_local_ctrl(
    name: str,
    pivot_local_m: Tuple[float, float, float],
    coll: bpy.types.Collection,
    parent: bpy.types.Object,
    loc_limits: Optional[Dict[str, Tuple[float, float]]] = None,
    rot_limits_deg: Optional[Dict[str, Tuple[float, float]]] = None,
    size: float = 0.28,
) -> bpy.types.Object:
    pivot_name = f"Pivot_{name.removeprefix('CTRL_')}"
    pivot_empty = geo.create_ctrl_empty(
        pivot_name, location=pivot_local_m, coll=coll, parent=parent, display_type="PLAIN_AXES", size=0.12
    )
    ctrl = geo.create_ctrl_empty(
        name, location=(0.0, 0.0, 0.0), coll=coll, parent=pivot_empty, display_type="ARROWS", size=size
    )
    if loc_limits:
        con = ctrl.constraints.new(type="LIMIT_LOCATION")
        con.owner_space = "LOCAL"
        for ax in ("x", "y", "z"):
            if ax in loc_limits:
                lo, hi = loc_limits[ax]
                setattr(con, f"use_min_{ax}", True)
                setattr(con, f"use_max_{ax}", True)
                setattr(con, f"min_{ax}", float(lo))
                setattr(con, f"max_{ax}", float(hi))
    if rot_limits_deg:
        con = ctrl.constraints.new(type="LIMIT_ROTATION")
        con.owner_space = "LOCAL"
        for ax in ("x", "y", "z"):
            if ax in rot_limits_deg:
                lo, hi = rot_limits_deg[ax]
                setattr(con, f"use_limit_{ax}", True)
                setattr(con, f"min_{ax}", math.radians(float(lo)))
                setattr(con, f"max_{ax}", math.radians(float(hi)))
    return ctrl


def _add_sweep_wire(
    bm: bmesh.types.BMesh,
    pts: Sequence[Vector],
    radius: float = 0.0040,
    segs_radial: int = 6,
    mat_idx: int = 0,
) -> List[bmesh.types.BMFace]:
    """Barre un hilo cerrado y estanco de sección poligonal a lo largo de `pts`."""
    if len(pts) < 2:
        return []
    tangents: List[Vector] = []
    for i in range(len(pts)):
        if i == 0:
            tg = pts[1] - pts[0]
        elif i == len(pts) - 1:
            tg = pts[-1] - pts[-2]
        else:
            tg = pts[i + 1] - pts[i - 1]
        tg = Vector((1.0, 0.0, 0.0)) if tg.length < 1e-8 else tg.normalized()
        tangents.append(tg)

    u_cur, _, _ = geo._ortho_basis(tangents[0])
    rings: List[List[bmesh.types.BMVert]] = []
    for i, (pt, tg) in enumerate(zip(pts, tangents)):
        if i > 0:
            q = tangents[i - 1].rotation_difference(tg)
            u_cur = (q @ u_cur).normalized()
        v_cur = tg.cross(u_cur).normalized()
        ring = []
        for k in range(segs_radial):
            ang = (2.0 * math.pi * k) / segs_radial
            pos = pt + (u_cur * math.cos(ang) + v_cur * math.sin(ang)) * radius
            ring.append(bm.verts.new(pos))
        rings.append(ring)

    faces: List[bmesh.types.BMFace] = []
    faces.append(bm.faces.new(list(reversed(rings[0]))))
    faces.append(bm.faces.new(rings[-1]))
    for i in range(len(rings) - 1):
        ra, rb = rings[i], rings[i + 1]
        for k in range(segs_radial):
            nk = (k + 1) % segs_radial
            faces.append(bm.faces.new((ra[k], ra[nk], rb[nk], rb[k])))

    geo._recalc_part_normals(bm, faces)
    return geo._set_faces_mat(faces, mat_idx)


def _add_lathe_y(
    bm: bmesh.types.BMesh,
    center_xz: Tuple[float, float],
    profile_ry: Sequence[Tuple[float, float]],
    segs: int = 28,
    mat_idx: int = 0,
) -> List[bmesh.types.BMFace]:
    """Revolución estanca alrededor del eje Y (para el Pin de Captura V3)."""
    cx, cz = center_xz
    rings: List[List[bmesh.types.BMVert]] = []
    for r, y in profile_ry:
        ring = []
        for k in range(segs):
            ang = (2.0 * math.pi * k) / segs
            ring.append(bm.verts.new((cx + r * math.cos(ang), y, cz + r * math.sin(ang))))
        rings.append(ring)

    faces: List[bmesh.types.BMFace] = []
    faces.append(bm.faces.new(list(reversed(rings[0]))))
    faces.append(bm.faces.new(rings[-1]))
    for i in range(len(rings) - 1):
        ra, rb = rings[i], rings[i + 1]
        for k in range(segs):
            nk = (k + 1) % segs
            faces.append(bm.faces.new((ra[k], ra[nk], rb[nk], rb[k])))
    geo._recalc_part_normals(bm, faces)
    return geo._set_faces_mat(faces, mat_idx)


def _add_curved_hull_arc(
    bm: bmesh.types.BMesh,
    arc_center_y: float,
    radius: float,
    x_half_span: float,
    z0: float,
    z1: float,
    thickness: float,
    segs_x: int = 20,
    segs_z: int = 6,
    mat_idx: int = 0,
) -> List[bmesh.types.BMFace]:
    """Placa curva estanca R = 4.50 m del casco Ship V3 304L."""
    # En X=0, piel exterior en Y = arc_center_y - radius
    outer_grid: List[List[bmesh.types.BMVert]] = []
    inner_grid: List[List[bmesh.types.BMVert]] = []
    r_out = radius
    r_in = radius - thickness
    max_ang = math.asin(min(0.95, x_half_span / radius))

    for iz in range(segs_z + 1):
        z = z0 + (z1 - z0) * (iz / segs_z)
        row_o, row_i = [], []
        for ix in range(segs_x + 1):
            ang = -max_ang + 2.0 * max_ang * (ix / segs_x)
            row_o.append(bm.verts.new((r_out * math.sin(ang), arc_center_y - r_out * math.cos(ang), z)))
            row_i.append(bm.verts.new((r_in * math.sin(ang), arc_center_y - r_in * math.cos(ang), z)))
        outer_grid.append(row_o)
        inner_grid.append(row_i)

    faces: List[bmesh.types.BMFace] = []
    for iz in range(segs_z):
        for ix in range(segs_x):
            faces.append(
                bm.faces.new(
                    (
                        outer_grid[iz][ix],
                        outer_grid[iz][ix + 1],
                        outer_grid[iz + 1][ix + 1],
                        outer_grid[iz + 1][ix],
                    )
                )
            )
            faces.append(
                bm.faces.new(
                    (
                        inner_grid[iz][ix + 1],
                        inner_grid[iz][ix],
                        inner_grid[iz + 1][ix],
                        inner_grid[iz + 1][ix + 1],
                    )
                )
            )
    # Bordes laterales, inferior y superior
    for ix in range(segs_x):
        faces.append(bm.faces.new((inner_grid[0][ix], inner_grid[0][ix + 1], outer_grid[0][ix + 1], outer_grid[0][ix])))
        faces.append(bm.faces.new((outer_grid[segs_z][ix], outer_grid[segs_z][ix + 1], inner_grid[segs_z][ix + 1], inner_grid[segs_z][ix])))
    for iz in range(segs_z):
        faces.append(bm.faces.new((outer_grid[iz][0], outer_grid[iz + 1][0], inner_grid[iz + 1][0], inner_grid[iz][0])))
        faces.append(bm.faces.new((inner_grid[iz][segs_x], inner_grid[iz + 1][segs_x], outer_grid[iz + 1][segs_x], outer_grid[iz][segs_x])))

    geo._recalc_part_normals(bm, faces)
    return geo._set_faces_mat(faces, mat_idx)


def _add_hex_tps_tile(
    bm: bmesh.types.BMesh,
    center: Tuple[float, float, float],
    radius: float = 0.088,
    depth: float = 0.038,
    bevel_w: float = 0.004,
    mat_idx: int = 0,
) -> List[bmesh.types.BMFace]:
    """Loseta hexagonal biselada de escudo térmico TPS orientada hacia -Y."""
    cx, cy, cz = center
    front, back = [], []
    for k in range(6):
        ang = math.radians(30.0 + 60.0 * k)
        px = cx + radius * math.cos(ang)
        pz = cz + radius * math.sin(ang)
        front.append(bm.verts.new((px, cy - 0.5 * depth, pz)))
        back.append(bm.verts.new((px, cy + 0.5 * depth, pz)))

    faces: List[bmesh.types.BMFace] = [
        bm.faces.new(list(reversed(front))),
        bm.faces.new(back),
    ]
    for k in range(6):
        nk = (k + 1) % 6
        faces.append(bm.faces.new((front[k], front[nk], back[nk], back[k])))

    if bevel_w > 0.0:
        edges = list({e for f in faces for e in f.edges})
        bev = bmesh.ops.bevel(
            bm, geom=edges, offset=bevel_w, offset_type="OFFSET", segments=1, profile=0.5, affect="EDGES", clamp_overlap=True
        )
        all_v = set(front) | set(back) | set(bev.get("verts", []))
        faces = list(
            {vf for v in all_v if v.is_valid for vf in v.link_faces if vf.is_valid}
            | {f for f in bev.get("faces", []) if f.is_valid}
        )
    geo._recalc_part_normals(bm, faces)
    return geo._set_faces_mat(faces, mat_idx)


def _add_grooved_pyron_pad(
    bm: bmesh.types.BMesh,
    center: Tuple[float, float, float],
    dims: Tuple[float, float, float] = (0.58, 0.28, 0.085),
    nx: int = 16,
    ny: int = 10,
    mat_idx: int = 0,
) -> List[bmesh.types.BMFace]:
    """Bloque ablativo Pyron OPAN desgastado con surco cóncavo de fricción y bordes biselados."""
    cx, cy, cz = center
    dx, dy, dz = dims
    hx, hy, hz = 0.5 * dx, 0.5 * dy, 0.5 * dz

    top_grid: List[List[bmesh.types.BMVert]] = []
    bot_grid: List[List[bmesh.types.BMVert]] = []
    for iy in range(ny + 1):
        v_norm = 2.0 * (iy / ny) - 1.0  # -1..+1
        y = cy + v_norm * hy
        row_t, row_b = [], []
        for ix in range(nx + 1):
            u_norm = 2.0 * (ix / nx) - 1.0
            x = cx + u_norm * hx
            # Surco de desgaste central + ligera delaminación en borde
            groove = 0.019 * math.exp(-((v_norm / 0.42) ** 2)) * (1.0 - 0.35 * abs(u_norm))
            edge_chamfer = 0.006 * max(0.0, abs(v_norm) - 0.78) / 0.22
            z_top = cz + hz - groove - edge_chamfer
            row_t.append(bm.verts.new((x, y, z_top)))
            row_b.append(bm.verts.new((x, y, cz - hz)))
        top_grid.append(row_t)
        bot_grid.append(row_b)

    faces: List[bmesh.types.BMFace] = []
    for iy in range(ny):
        for ix in range(nx):
            faces.append(bm.faces.new((top_grid[iy][ix], top_grid[iy][ix + 1], top_grid[iy + 1][ix + 1], top_grid[iy + 1][ix])))
            faces.append(bm.faces.new((bot_grid[iy][ix + 1], bot_grid[iy][ix], bot_grid[iy + 1][ix], bot_grid[iy + 1][ix + 1])))
    for ix in range(nx):
        faces.append(bm.faces.new((bot_grid[0][ix], bot_grid[0][ix + 1], top_grid[0][ix + 1], top_grid[0][ix])))
        faces.append(bm.faces.new((top_grid[ny][ix], top_grid[ny][ix + 1], bot_grid[ny][ix + 1], bot_grid[ny][ix])))
    for iy in range(ny):
        faces.append(bm.faces.new((top_grid[iy][0], top_grid[iy + 1][0], bot_grid[iy + 1][0], bot_grid[iy][0])))
        faces.append(bm.faces.new((bot_grid[iy][nx], bot_grid[iy + 1][nx], top_grid[iy + 1][nx], top_grid[iy][nx])))

    geo._recalc_part_normals(bm, faces)
    return geo._set_faces_mat(faces, mat_idx)


def build_asset(profile: str = "CINEMA") -> Dict[str, object]:
    prof = profile.upper()
    is_cinema = prof == "CINEMA"

    geo.setup_metric_scene(clear_scene=True)
    bpy.context.preferences.filepaths.save_version = 0
    mats = pbr.build_machinery_materials(profile=prof)

    # Materiales dedicados para losetas TPS y variante ablativa Pyron
    mat_tps = pbr.make_organic_workshop_mat(
        "MCH_Mat_TPS_Ceramic_Char",
        hex_color="#16191D",
        roughness=0.68,
        bump_scale=32.0,
        bump_strength=0.05,
        profile=prof,
    )
    mat_pyron = pbr.make_organic_workshop_mat(
        "MCH_Mat_Pyron_Ablative_Worn",
        hex_color="#1A1614",
        roughness=0.90,
        bump_scale=42.0,
        bump_strength=0.10,
        profile=prof,
    )

    coll, root = geo.create_asset_hierarchy(ASSET_ID, clear_existing=False)

    mat_list = [
        mats["structural_steel"],  # 0
        mats["spacex_slate"],      # 1
        mats["cast_iron"],         # 2
        mats["steel_304l"],        # 3
        mats["steel_mesh_woven"],  # 4
        mats["chrome_rod"],        # 5
        mats["brass"],             # 6
        mats["rubber_hose"],       # 7
        mats["rubber_tire"],       # 8
        mats["galvanized"],        # 9
        mats["caution_yellow"],    # 10
        mats["hazard_stripes"],    # 11
        mats["wll_plate"],         # 12
        mats["safety_sign"],       # 13
        mats["led_green"],         # 14
        mats["led_amber"],         # 15
        mat_tps,                   # 16
        mat_pyron,                 # 17
    ]

    segs_cyl = 28 if is_cinema else 14
    segs_hose_len = 14 if is_cinema else 10
    segs_hose_rad = 8 if is_cinema else 6
    bevel_std = 0.005 if is_cinema else 0.002

    # Controladores Empty con pivote local real (`Pivot_*` -> `CTRL_*` en origen local)
    ctrl_catch_pin = _add_local_ctrl(
        "CTRL_CatchPin_SlideX",
        pivot_local_m=PIVOT_CATCH_PIN,
        coll=coll,
        parent=root,
        loc_limits={"x": (-0.40, 0.40), "y": (0.0, 0.0), "z": (-0.04, 0.12)},
    )
    ctrl_pad_comp = _add_local_ctrl(
        "CTRL_Pad_CompressionZ",
        pivot_local_m=PIVOT_PAD_COMP,
        coll=coll,
        parent=root,
        loc_limits={"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (-0.08, 0.00)},
    )
    ctrl_pusher = _add_local_ctrl(
        "CTRL_PusherArm_Extend",
        pivot_local_m=PIVOT_PUSHER,
        coll=coll,
        parent=root,
        loc_limits={"x": (0.0, 0.0), "y": (-0.10, 0.005), "z": (0.0, 0.0)},
        rot_limits_deg=None,
    )
    ctrl_pyron = _add_local_ctrl(
        "CTRL_Variant_Pyron",
        pivot_local_m=PIVOT_PYRON,
        coll=coll,
        parent=root,
        loc_limits={"x": (-0.05, 0.55), "y": (0.0, 0.18), "z": (0.0, 0.0)},
        rot_limits_deg={"x": (0.0, 35.0)},
    )

    # ==========================================================================
    # 1. BASTIDOR BASE (2.40 x 1.60 m, Z=0.00..0.14) + RAÍL CAJÓN CHOPSTICK (Z=0.14..0.66, H=0.52m)
    # ==========================================================================
    bm_frame = bmesh.new()
    # 4 apoyos niveladores exactos en las esquinas -> X in [-1.20, +1.20], Y in [-0.80, +0.80], min_z = 0.000
    for sx in (-1.12, 1.12):
        for sy in (-0.72, 0.72):
            geo.add_beveled_box(bm_frame, (sx, sy, 0.020), (0.16, 0.16, 0.040), bevel_width=0.004, mat_idx=2)
            # Esquinero con franjas de peligro
            geo.add_beveled_box(bm_frame, (sx * 0.99, sy * 0.99, 0.090), (0.14, 0.14, 0.100), bevel_width=0.004, mat_idx=11)

    # Largueros y travesaños perfiles H/RHS (Z = 0.04 .. 0.14 m)
    for sy in (-0.70, 0.70):
        geo.add_structural_beam(
            bm_frame, (-1.16, sy, 0.090), (1.16, sy, 0.090), profile="H", height=0.10, width=0.12, bevel_width=0.002, mat_idx=0
        )
    for sx in (-1.10, -0.36, 0.36, 1.10):
        geo.add_structural_beam(
            bm_frame, (sx, -0.66, 0.090), (sx, 0.66, 0.090), profile="RHS", height=0.09, width=0.10, bevel_width=0.002, mat_idx=0
        )
    # Placa base superior de cubierta parcial bajo el raíl (Z = 0.115 .. 0.140)
    geo.add_beveled_box(bm_frame, (0.0, 0.0, 0.1275), (2.30, 0.56, 0.025), bevel_width=0.004, mat_idx=1)

    # Soportes de bisagra para la bandeja Pyron (-Y)
    for hx in (-1.06, -0.54):
        geo.add_beveled_box(bm_frame, (hx, -0.75, 0.170), (0.06, 0.06, 0.060), bevel_width=0.003, mat_idx=2)

    # Placas WLL y advertencia frontales (-Y)
    geo.add_beveled_box(bm_frame, (-0.12, -0.765, 0.090), (0.48, 0.015, 0.09), bevel_width=0.002, mat_idx=12)
    geo.add_beveled_box(bm_frame, (0.42, -0.765, 0.090), (0.34, 0.015, 0.09), bevel_width=0.002, mat_idx=13)

    # Viga cajón del Raíl de Pinza (0.32 m ancho x 0.52 m alto exacto, Z = 0.14 .. 0.66 m, tramo 2.28 m)
    geo.add_beveled_box(bm_frame, (0.0, 0.0, 0.1675), (2.28, 0.36, 0.055), bevel_width=0.006, mat_idx=1)
    for sy in (-0.144, 0.144):
        geo.add_beveled_box(bm_frame, (0.0, sy, 0.4275), (2.26, 0.032, 0.465), bevel_width=0.004, mat_idx=1)
    # Cartelas interiores del raíl cada 0.36 m + bridas en extremos de 0.52 m de altura
    for xr in (-1.08, -0.72, -0.36, 0.0, 0.36, 0.72, 1.08):
        geo.add_beveled_box(bm_frame, (xr, 0.0, 0.3875), (0.026, 0.256, 0.385), bevel_width=0.003, mat_idx=0)
    for x_end in (-1.13, 1.13):
        sgn = -1.0 if x_end < 0 else 1.0
        geo.add_beveled_box(bm_frame, (x_end, 0.0, 0.400), (0.032, 0.40, 0.520), bevel_width=0.005, mat_idx=2)
        for bz in (0.22, 0.40, 0.58):
            for by in (-0.16, 0.16):
                geo.add_hex_bolt(bm_frame, (x_end + sgn * 0.016, by, bz), normal=(sgn, 0.0, 0.0), bolt_radius=0.012, mat_idx=3)

    # 4 camisas inferiores de los cartuchos amortiguadores + mangueras catenarias
    damper_xs = (-0.90, -0.30, 0.30, 0.90)
    for xd in damper_xs:
        for yd in (-0.08, 0.08):
            geo.add_cylinder_between(
                bm_frame, (xd, yd, 0.20), (xd, yd, 0.64), r0=0.056, segs=segs_cyl, bevel_caps=0.005, mat_idx=2
            )
            geo.add_cylinder_between(
                bm_frame, (xd, yd, 0.58), (xd, yd, 0.66), r0=0.066, segs=segs_cyl, bevel_caps=0.004, mat_idx=3
            )
        # Manguera hidráulica en el lateral -Y hacia el raíl
        geo.add_catenary_hose(
            bm_frame,
            (xd, -0.135, 0.38),
            (xd + 0.14, -0.175, 0.22),
            sag=0.065,
            radius=0.012,
            segs_length=segs_hose_len,
            segs_radial=segs_hose_rad,
            mat_hose_idx=7,
            mat_fitting_idx=6,
        )

    # Guías lineales fijas del actuador empujador paralelas al eje Y + camisa fija (-Y / +X)
    for x_rail in (0.58, 0.94):
        geo.add_structural_beam(
            bm_frame, (x_rail, -0.70, 0.185), (x_rail, -0.24, 0.185), profile="RHS", height=0.070, width=0.065, bevel_width=0.002, mat_idx=0
        )
    geo.add_hydraulic_cylinder(
        bm_frame,
        (0.76, -0.74, 0.34),
        (0.76, -0.44, 0.34),
        bore_radius=0.072,
        rod_radius=0.042,
        barrel_ratio=0.72,
        segs=segs_cyl,
        mat_barrel_idx=1,
        mat_rod_idx=5,
        mat_collar_idx=2,
        mat_brass_idx=6,
    )

    geo.finish_bmesh_to_object(
        "MCH_30_Base_Rail_and_Dampers",
        bm_frame,
        mat_list,
        coll,
        parent=root,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 2. ZAPATA FLOTANTE Y ALMOHADILLA DE MALLA TEJIDA 85mm (`CTRL_Pad_CompressionZ`)
    # ==========================================================================
    bm_pad = bmesh.new()
    # Vástagos cromados de los 4x2 amortiguadores (Z = 0.56 .. 0.75 m -> siempre dentro de camisa a -0.08m)
    for xd in damper_xs:
        for yd in (-0.08, 0.08):
            geo.add_cylinder_between(bm_pad, (xd, yd, 0.56), (xd, yd, 0.75), r0=0.032, segs=segs_cyl, mat_idx=5)

    # Zapata flotante superior (2.14 x 0.34 x 0.095 m, Z = 0.745 .. 0.840 -> libre sobre raíl 0.660 a -0.08m)
    geo.add_beveled_box(bm_pad, (-0.04, 0.0, 0.7925), (2.14, 0.34, 0.095), bevel_width=0.008, mat_idx=1)
    # Guías laterales abocinadas ±18° (cheek guides) en acero 304L
    for sy_s, ang_x in ((-0.195, -0.314), (0.195, 0.314)):
        geo.add_beveled_box(
            bm_pad, (-0.18, sy_s, 0.865), (1.76, 0.035, 0.090), rot_euler=(ang_x, 0.0, 0.0), bevel_width=0.004, mat_idx=3
        )

    # Cuna de retención de la almohadilla de 85 mm (Z = 0.840 .. 0.925 m)
    # Núcleo estanco de malla tejida inoxidable (1.56 x 0.275 x 0.076 m)
    geo.add_beveled_box(bm_pad, (-0.26, 0.0, 0.878), (1.56, 0.275, 0.076), bevel_width=0.010, mat_idx=4)

    # Barras retenedoras en L atornilladas con 14 pernos M16 + 8 clips elásticos
    for sy_ret in (-0.148, 0.148):
        geo.add_beveled_box(bm_pad, (-0.26, sy_ret, 0.862), (1.60, 0.026, 0.046), bevel_width=0.003, mat_idx=3)
        for kb in range(7):
            xb = -0.96 + kb * 0.233
            geo.add_hex_bolt(bm_pad, (xb, sy_ret, 0.886), normal=(0.0, 0.0, 1.0), bolt_radius=0.011, mat_idx=3)
    for kc in range(4):
        xc = -0.82 + kc * 0.37
        for sy_c in (-0.132, 0.132):
            geo.add_beveled_box(bm_pad, (xc, sy_c, 0.895), (0.045, 0.024, 0.042), bevel_width=0.003, mat_idx=9)

    if is_cinema:
        # Perfil B Cinema: trenzado macro 3D estanco de 14 hilos longitudinales x 38 transversales
        n_long = 14
        n_trans = 38
        x_lo, x_hi = -1.02, 0.50
        y_lo, y_hi = -0.128, 0.128
        z_mid = 0.916
        amp = 0.0046

        for il in range(n_long):
            u = il / (n_long - 1)
            y_base = y_lo + (y_hi - y_lo) * u
            pts_l: List[Vector] = []
            steps_x = 36
            for ix in range(steps_x + 1):
                t = ix / steps_x
                x = x_lo + (x_hi - x_lo) * t
                z = z_mid + amp * math.sin(t * math.pi * (n_trans * 0.5) + (il % 2) * math.pi)
                pts_l.append(Vector((x, y_base, z)))
            _add_sweep_wire(bm_pad, pts_l, radius=0.0038, segs_radial=6, mat_idx=4)

        for it in range(n_trans):
            t = it / (n_trans - 1)
            x_base = x_lo + (x_hi - x_lo) * t
            pts_t: List[Vector] = []
            steps_y = 14
            for iy in range(steps_y + 1):
                u = iy / steps_y
                y = y_lo + (y_hi - y_lo) * u
                z = z_mid - amp * math.sin(u * math.pi * (n_long * 0.5) + (it % 2) * math.pi)
                pts_t.append(Vector((x_base, y, z)))
            _add_sweep_wire(bm_pad, pts_t, radius=0.0036, segs_radial=6, mat_idx=4)
    else:
        # Perfil A WebGL LOD: cartucho escalonado de lamas estancas (<60k tris total)
        for il in range(7):
            y_slat = -0.114 + il * 0.038
            geo.add_beveled_box(bm_pad, (-0.26, y_slat, 0.920), (1.52, 0.022, 0.010), bevel_width=0.002, mat_idx=4)
        for it in range(18):
            x_slat = -0.98 + it * 0.085
            geo.add_beveled_box(bm_pad, (x_slat, 0.0, 0.917), (0.022, 0.255, 0.009), bevel_width=0.002, mat_idx=4)

    _shift_bmesh_to_pivot(bm_pad, PIVOT_PAD_COMP)
    geo.finish_bmesh_to_object(
        "MCH_30_SteelWool_Pad_Shoe",
        bm_pad,
        mat_list,
        coll,
        parent=ctrl_pad_comp,
        uv_mode="BOX",
        uv_scale=1.0,
        sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 3. CUPÓN CASCO SHIP V3 (1.80 m alto), SILLA 0.56x0.92 m, LOSETAS TPS Y PIN (`CTRL_CatchPin_SlideX`)
    # ==========================================================================
    bm_pin = bmesh.new()
    # Cupón curvo 304L R = 4.50 m (X in [-0.74, +0.74], Z = 0.18 .. 1.800 m exacto!)
    # En X=0, Y_outer = 5.04 - 4.50 = +0.54 m
    _add_curved_hull_arc(
        bm_pin,
        arc_center_y=5.04,
        radius=4.50,
        x_half_span=0.74,
        z0=0.18,
        z1=1.800,
        thickness=0.028,
        segs_x=22 if is_cinema else 12,
        segs_z=8 if is_cinema else 4,
        mat_idx=3,
    )

    # 2 Largueros verticales I y 2 cuadernas horizontales posteriores hasta Y = +0.800 m exacto
    for sx_str in (-0.44, 0.44):
        geo.add_structural_beam(
            bm_pin, (sx_str, 0.69, 0.19), (sx_str, 0.69, 1.79), profile="I", height=0.22, width=0.14, bevel_width=0.002, mat_idx=0
        )
    for sz_ring in (0.48, 1.46):
        geo.add_beveled_box(bm_pin, (0.0, 0.70, sz_ring), (1.44, 0.20, 0.11), bevel_width=0.004, mat_idx=1)

    # Losetas hexagonales TPS fuera de la silla 0.56 x 0.92 m (Z in [0.64, 1.56]) y dentro de Z <= 1.800 m
    tile_coords = [
        (-0.52, 0.80), (-0.52, 0.98), (-0.52, 1.16), (-0.52, 1.34), (-0.52, 1.52),
        (0.52, 0.80), (0.52, 0.98), (0.52, 1.16), (0.52, 1.34), (0.52, 1.52),
        (-0.37, 0.71), (0.37, 0.71), (-0.37, 1.62), (0.37, 1.62),
        (-0.21, 1.67), (-0.05, 1.67), (0.11, 1.67), (0.27, 1.67),
    ]
    for tx, tz in tile_coords:
        # Proyectar Y ligeramente por delante de la piel curva R=4.50m
        y_skin = 5.04 - math.sqrt(max(1.0, 4.50 * 4.50 - tx * tx))
        _add_hex_tps_tile(bm_pin, (tx, y_skin - 0.024, tz), radius=0.072, depth=0.044, bevel_w=0.004, mat_idx=16)

    # Rampa guía metálica TPS bajo la silla del pin
    geo.add_beveled_box(bm_pin, (0.0, 0.505, 0.56), (0.60, 0.06, 0.14), rot_euler=(-0.38, 0.0, 0.0), bevel_width=0.005, mat_idx=3)

    # Placa silla forjada exacta 0.56 x 0.92 m (Z = 0.64 .. 1.56 m) + 12 pernos de cizalladura M24
    geo.add_beveled_box(bm_pin, (0.0, 0.515, 1.100), (0.56, 0.065, 0.92), bevel_width=0.010, mat_idx=3)
    for bx in (-0.22, -0.08, 0.08, 0.22):
        for bz in (0.72, 1.48):
            geo.add_hex_bolt(bm_pin, (bx, 0.482, bz), normal=(0.0, -1.0, 0.0), bolt_radius=0.018, mat_idx=2)
    for bz in (0.98, 1.22):
        for bx in (-0.23, 0.23):
            geo.add_hex_bolt(bm_pin, (bx, 0.482, bz), normal=(0.0, -1.0, 0.0), bolt_radius=0.018, mat_idx=2)

    # Carenado aerodinámico cónico superior sobre el pin (Z = 1.22 .. 1.62 m)
    geo.add_beveled_box(bm_pin, (0.0, 0.455, 1.40), (0.34, 0.14, 0.34), rot_euler=(0.24, 0.0, 0.0), bevel_width=0.018, mat_idx=3)
    geo.add_cylinder_between(bm_pin, (0.0, 0.37, 1.22), (0.0, 0.48, 1.62), r0=0.14, r1=0.05, segs=18, bevel_caps=0.008, mat_idx=3)

    # Pin de captura forjado 1:1 (collar Ø0.44m, muñón Ø0.29->Ø0.23m x 0.460m proyección desde cara silla Y=0.4825, centro Z=1.090m)
    pin_z = 1.090
    pin_profile = [
        (0.06, 0.51),
        (0.22, 0.4825),
        (0.22, 0.4225),
        (0.20, 0.395),
        (0.175, 0.365),  # radio de acuerdo R30 en raíz
        (0.145, 0.325),  # Ø 0.29 m raíz
        (0.132, 0.185),
        (0.115, 0.048),  # Ø 0.23 m punta
        (0.095, 0.028),
        (0.055, 0.028),
    ]
    _add_lathe_y(bm_pin, (0.0, pin_z), pin_profile, segs=32 if is_cinema else 18, mat_idx=3)
    # Tapa frontal apernada en punta del pin + aro calibrado 85 mm (proyección neta 0.460 m)
    geo.add_cylinder_between(bm_pin, (0.0, 0.030, pin_z), (0.0, 0.0225, pin_z), r0=0.0425, segs=20, bevel_caps=0.002, mat_idx=2)
    for kb in range(6):
        ang = (2.0 * math.pi * kb) / 6.0
        geo.add_hex_bolt(
            bm_pin,
            (0.075 * math.cos(ang), 0.028, pin_z + 0.075 * math.sin(ang)),
            normal=(0.0, -1.0, 0.0),
            bolt_radius=0.009,
            head_height=0.0055,
            mat_idx=2,
        )

    _shift_bmesh_to_pivot(bm_pin, PIVOT_CATCH_PIN)
    geo.finish_bmesh_to_object(
        "MCH_30_V3_Hull_and_CatchPin",
        bm_pin,
        mat_list,
        coll,
        parent=ctrl_catch_pin,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 4. CARRO ACTUADOR EMPUJADOR LATERAL + DRAG CHAIN (`CTRL_PusherArm_Extend`)
    # ==========================================================================
    bm_push = bmesh.new()
    # Carro móvil sobre guías lineales Y (Y_max <= -0.230 m en reposo, cero solape con raíl/mangueras/zapata)
    geo.add_beveled_box(bm_push, (0.76, -0.44, 0.33), (0.48, 0.24, 0.22), bevel_width=0.010, mat_idx=1)
    geo.add_beveled_box(bm_push, (0.76, -0.33, 0.61), (0.36, 0.12, 0.34), bevel_width=0.010, mat_idx=0)
    # Zapata amortiguadora elastomérica de contacto (Y in [-0.274, -0.230] en reposo)
    geo.add_beveled_box(bm_push, (0.76, -0.252, 0.65), (0.32, 0.044, 0.22), bevel_width=0.006, mat_idx=8)
    # Cadena portacables articulada (add_drag_chain)
    geo.add_drag_chain(
        bm_push,
        [(0.44, -0.65, 0.22), (0.44, -0.52, 0.26), (0.56, -0.44, 0.34)],
        width=0.09,
        height=0.045,
        link_pitch=0.068,
        mat_body_idx=2,
        mat_pin_idx=9,
    )
    # Baliza LED de estado sobre carro empujador
    geo.add_cylinder_between(bm_push, (0.94, -0.52, 0.44), (0.94, -0.52, 0.56), r0=0.018, segs=10, mat_idx=3)
    geo.add_cylinder_between(bm_push, (0.94, -0.52, 0.56), (0.94, -0.52, 0.62), r0=0.028, segs=12, mat_idx=14)
    geo.add_cylinder_between(bm_push, (0.94, -0.52, 0.62), (0.94, -0.52, 0.68), r0=0.028, segs=12, mat_idx=15)

    _shift_bmesh_to_pivot(bm_push, PIVOT_PUSHER)
    geo.finish_bmesh_to_object(
        "MCH_30_Pusher_Carriage",
        bm_push,
        mat_list,
        coll,
        parent=ctrl_pusher,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 5. BANDEJA COMPARATIVA VARIANTE ABLATIVA PYRON (`CTRL_Variant_Pyron`)
    # ==========================================================================
    bm_pyr = bmesh.new()
    # Estación lateral dedicada en (-0.80, -0.58, 0.20..0.3665), pivote de bisagra en (-0.80, -0.75, 0.20)
    geo.add_beveled_box(bm_pyr, (-0.80, -0.58, 0.24), (0.64, 0.34, 0.08), bevel_width=0.008, mat_idx=1)
    # Bloque ablativo Pyron OPAN desgastado y surcado
    _add_grooved_pyron_pad(
        bm_pyr,
        center=(-0.80, -0.58, 0.3225),
        dims=(0.56, 0.27, 0.085),
        nx=18 if is_cinema else 10,
        ny=12 if is_cinema else 6,
        mat_idx=17,
    )
    # Grapas decoloradas por calor y pernos de fijación
    for sy_cl in (-0.725, -0.435):
        geo.add_beveled_box(bm_pyr, (-0.80, sy_cl, 0.305), (0.58, 0.024, 0.048), bevel_width=0.003, mat_idx=6)
        for xb in (-1.02, -0.80, -0.58):
            geo.add_hex_bolt(bm_pyr, (xb, sy_cl, 0.330), normal=(0.0, 0.0, 1.0), bolt_radius=0.010, mat_idx=2)
    # Placa identificativa Pyron
    geo.add_beveled_box(bm_pyr, (-0.80, -0.755, 0.24), (0.34, 0.012, 0.070), bevel_width=0.002, mat_idx=10)

    _shift_bmesh_to_pivot(bm_pyr, PIVOT_PYRON)
    geo.finish_bmesh_to_object(
        "MCH_30_Pyron_Comparative_Tray",
        bm_pyr,
        mat_list,
        coll,
        parent=ctrl_pyron,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )

    bpy.context.view_layer.update()
    shift_z = geo.ground_asset_to_z0(root)
    bpy.context.view_layer.update()
    pbr.deduplicate_materials()

    bounds = geo.compute_hierarchy_bounds(root)
    deps = bpy.context.evaluated_depsgraph_get()
    total_tris = 0
    for obj in coll.all_objects:
        if obj.type == "MESH" and not obj.hide_viewport:
            ev = obj.evaluated_get(deps)
            me = ev.to_mesh()
            me.calc_loop_triangles()
            total_tris += len(me.loop_triangles)
            ev.to_mesh_clear()

    return {
        "profile": prof,
        "coll": coll,
        "root": root,
        "tris": total_tris,
        "bounds": bounds,
        "shift_z": shift_z,
    }


def _export_glb(glb_path: Path) -> None:
    pbr.clamp_materials_for_webgl()
    for o in bpy.context.view_layer.objects:
        o.select_set(o.type in ("MESH", "EMPTY") and not o.hide_viewport)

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
    args = _parse_args(sys.argv)
    blend_path = Path(config_paths.get_machinery_blend_path(ASSET_ID, FAMILY))
    glb_path = Path(config_paths.get_machinery_glb_path(ASSET_ID))

    if args.profile in ("CINEMA", "BOTH"):
        res_b = build_asset(profile="CINEMA")
        blend_path.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
        print(
            f"[PERFIL B] Guardado {blend_path} | tris={res_b['tris']} | "
            f"size={[round(v, 4) for v in res_b['bounds']['size']]} | shift_z={res_b['shift_z']:.5f}"
        )

    if args.profile in ("WEBGL", "BOTH"):
        res_a = build_asset(profile="WEBGL")
        _export_glb(glb_path)
        print(
            f"[PERFIL A] Exportado {glb_path} | tris_src={res_a['tris']} | "
            f"size={[round(v, 4) for v in res_a['bounds']['size']]}"
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())
