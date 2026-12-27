#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_28_cryo_thrust_simulator.py
=====================================
Constructor paramétrico 100% original (Python/BMesh) para Blender 5.1.2 del activo:
  MCH_28_cryo_thrust_simulator — Simulador Hidráulico Criogénico de Empuje (13 Pistones).

Características principales:
- Envolvente métrica 1:1 Z-up: 6.80 x 6.80 x 4.20 m, base en Z = 0.000 m, origen (0, 0, 0).
- Corona central de 3 pistones (r = 0.81 m: 90°, -150°, -30°) y corona media de 10 pistones
  (r = 2.17 m: 18° + 36°*k), compatibles con el Thrust Puck Ø 5.80 m de Super Heavy V3.
- Rig Armature `Rig_MCH_28` con controladores `CTRL_Thrust_Pistons_Center3_Z`,
  `CTRL_Thrust_Pistons_Mid10_Z` y `CTRL_N2_Manifold_Valves`, más 13 huesos y objetos
  individuales `MCH_28_Piston_Center_01..03` y `MCH_28_Piston_Mid_01..10`.
- Perfiles duales `--profile CINEMA|WEBGL|BOTH` (por defecto `BOTH`):
  - Perfil B `.blend`: 35,000–120,000 tris.
  - Perfil A `.glb`: < 60,000 tris, clamp PBR (`Metallic <= 0.50`, `Roughness >= 0.35`), Y-up.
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

ASSET_ID = "MCH_28_cryo_thrust_simulator"
FAMILY = "W6"
ARMATURE_NAME = "Rig_MCH_28"

# Coordenadas exactas medidas frente a superheavy_v3_modular.blend
CENTER_CROWN_R = 0.8100
CENTER_CROWN_ANGLES_DEG = (90.0, -150.0, -30.0)
MID_CROWN_R = 2.1700
MID_CROWN_ANGLES_DEG = tuple(18.0 + 36.0 * k for k in range(10))

PISTON_HEAD_Z = 3.1000
PISTON_TAIL_Z = 3.6000
PISTON_TOP_Z = 4.2000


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


def _add_annular_solid(
    bm: bmesh.types.BMesh,
    z0: float,
    z1: float,
    r_in: float,
    r_out: float,
    segs: int = 48,
    bevel_w: float = 0.0,
    mat_idx: int = 0,
    center_xy: Tuple[float, float] = (0.0, 0.0),
) -> List[bmesh.types.BMFace]:
    """Crea un sólido anular cerrado y estanco entre z0 y z1."""
    cx, cy = center_xy
    ob, ot, ib, it = [], [], [], []
    for k in range(segs):
        ang = (2.0 * math.pi * k) / segs
        ca, sa = math.cos(ang), math.sin(ang)
        ob.append(bm.verts.new((cx + r_out * ca, cy + r_out * sa, z0)))
        ot.append(bm.verts.new((cx + r_out * ca, cy + r_out * sa, z1)))
        ib.append(bm.verts.new((cx + r_in * ca, cy + r_in * sa, z0)))
        it.append(bm.verts.new((cx + r_in * ca, cy + r_in * sa, z1)))

    faces: List[bmesh.types.BMFace] = []
    for k in range(segs):
        nk = (k + 1) % segs
        faces.append(bm.faces.new((ob[k], ob[nk], ot[nk], ot[k])))
        faces.append(bm.faces.new((ib[nk], ib[k], it[k], it[nk])))
        faces.append(bm.faces.new((ot[k], ot[nk], it[nk], it[k])))
        faces.append(bm.faces.new((ob[nk], ob[k], ib[k], ib[nk])))

    if bevel_w > 0.0:
        edges = list({e for f in faces for e in f.edges})
        bev_edges = [
            e for e in edges
            if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > math.radians(40.0)
        ]
        if bev_edges:
            bw = min(bevel_w, 0.30 * abs(z1 - z0), 0.30 * max(0.01, r_out - r_in))
            bev = bmesh.ops.bevel(
                bm,
                geom=bev_edges,
                offset=bw,
                offset_type="OFFSET",
                segments=1,
                profile=0.5,
                affect="EDGES",
                clamp_overlap=True,
            )
            all_v = set(ob) | set(ot) | set(ib) | set(it) | set(bev.get("verts", []))
            faces = list(
                {v_f for v in all_v if v.is_valid for v_f in v.link_faces if v_f.is_valid}
                | {f for f in bev.get("faces", []) if f.is_valid}
            )

    geo._recalc_part_normals(bm, faces)
    return geo._set_faces_mat(faces, mat_idx)


def _add_lathe_vessel(
    bm: bmesh.types.BMesh,
    center_xy: Tuple[float, float],
    profile_rz: Sequence[Tuple[float, float]],
    segs: int = 20,
    mat_idx: int = 0,
) -> List[bmesh.types.BMFace]:
    """Crea un sólido de revolución cerrado (sin vértices polo degenerados)."""
    cx, cy = center_xy
    rings: List[List[bmesh.types.BMVert]] = []
    for r, z in profile_rz:
        ring = []
        for k in range(segs):
            ang = (2.0 * math.pi * k) / segs
            ring.append(bm.verts.new((cx + r * math.cos(ang), cy + r * math.sin(ang), z)))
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


def _add_wedge_gusset(
    bm: bmesh.types.BMesh,
    p_inner_bot: Vector,
    p_outer_bot: Vector,
    p_inner_top: Vector,
    thickness: float = 0.028,
    mat_idx: int = 0,
) -> List[bmesh.types.BMFace]:
    """Cartela triangular estructural maciza con espesor real."""
    v0 = Vector(p_inner_bot)
    v1 = Vector(p_outer_bot)
    v2 = Vector(p_inner_top)
    n = (v1 - v0).cross(v2 - v0)
    if n.length < 1e-8:
        return []
    n.normalize()
    half_t = 0.5 * thickness
    a = [bm.verts.new(p - n * half_t) for p in (v0, v1, v2)]
    b = [bm.verts.new(p + n * half_t) for p in (v0, v1, v2)]
    faces = [
        bm.faces.new((a[2], a[1], a[0])),
        bm.faces.new((b[0], b[1], b[2])),
        bm.faces.new((a[0], a[1], b[1], b[0])),
        bm.faces.new((a[1], a[2], b[2], b[1])),
        bm.faces.new((a[2], a[0], b[0], b[2])),
    ]
    geo._recalc_part_normals(bm, faces)
    return geo._set_faces_mat(faces, mat_idx)


def _add_handwheel(
    bm: bmesh.types.BMesh,
    center: Tuple[float, float, float],
    axis: Tuple[float, float, float],
    radius: float = 0.09,
    tube_r: float = 0.011,
    segs_ring: int = 12,
    segs_tube: int = 6,
    mat_wheel_idx: int = 0,
    mat_stem_idx: int = 1,
) -> List[bmesh.types.BMFace]:
    """Volante de válvula industrial con vástago, radios y aro toroidal facetado."""
    c = Vector(center)
    u, v, w = geo._ortho_basis(axis)
    faces: List[bmesh.types.BMFace] = []
    # Vástago y cubo
    faces.extend(
        geo.add_cylinder_between(
            bm, c - w * 0.08, c + w * 0.015, r0=0.014, segs=8, mat_idx=mat_stem_idx
        )
    )
    faces.extend(
        geo.add_cylinder_between(
            bm, c - w * 0.015, c + w * 0.020, r0=0.024, segs=8, bevel_caps=0.003, mat_idx=mat_wheel_idx
        )
    )
    # 3 radios
    for k in range(3):
        ang = (2.0 * math.pi * k) / 3.0
        d = u * math.cos(ang) + v * math.sin(ang)
        faces.extend(
            geo.add_cylinder_between(
                bm, c + d * 0.018, c + d * (radius - tube_r * 0.5), r0=0.008, segs=6, mat_idx=mat_wheel_idx
            )
        )
    # Aro exterior cerrado mediante segmentos tubulares conectados
    rings: List[List[bmesh.types.BMVert]] = []
    for k in range(segs_ring):
        ang = (2.0 * math.pi * k) / segs_ring
        rad = u * math.cos(ang) + v * math.sin(ang)
        ring_c = c + rad * radius
        ring = []
        for j in range(segs_tube):
            phi = (2.0 * math.pi * j) / segs_tube
            pt = ring_c + (rad * math.cos(phi) + w * math.sin(phi)) * tube_r
            ring.append(bm.verts.new(pt))
        rings.append(ring)

    ring_faces: List[bmesh.types.BMFace] = []
    for k in range(segs_ring):
        nk = (k + 1) % segs_ring
        ra, rb = rings[k], rings[nk]
        for j in range(segs_tube):
            nj = (j + 1) % segs_tube
            ring_faces.append(bm.faces.new((ra[j], ra[nj], rb[nj], rb[j])))
    geo._recalc_part_normals(bm, ring_faces)
    faces.extend(geo._set_faces_mat(ring_faces, mat_wheel_idx))
    return faces


def _build_piston_rod_bmesh(
    bore_r: float,
    rod_r: float,
    is_cinema: bool,
) -> bmesh.types.BMesh:
    """
    Construye un vástago móvil completo centrado en X=0, Y=0.
    Origen de hueso en tail = (x, y, 3.60 m). Con obj.rotation_euler = (-pi/2, 0, 0),
    el eje +Z local del objeto apunta a +Z mundial, por lo que:
      - z_local = -0.95 m -> Z_world = 2.65 m (vástago extendido dentro de camisa; mantiene >= 0.22 m en prensaestopas a +0.65 m)
      - z_local = +0.60 m -> Z_world = 4.20 m (tope de la rótula contra el Thrust Puck)
    Materiales de malla: [0: chrome_rod, 1: steel_304l, 2: rubber_hose, 3: jlg_orange, 4: cast_iron, 5: brass]
    """
    bm = bmesh.new()
    segs = 20 if is_cinema else 12
    segs_bel = 16 if is_cinema else 10
    bellows_rings = 4 if is_cinema else 2

    # 1. Vástago cromado rectificado (Z_world 2.65 .. 4.02 -> z_local -0.95 .. +0.42)
    geo.add_cylinder_between(
        bm, (0.0, 0.0, -0.95), (0.0, 0.0, 0.42), r0=rod_r, segs=segs, bevel_caps=0.005 if is_cinema else 0.0, mat_idx=0
    )

    # 2. Fuelle plisado de purga GN2 (Z_world 3.52 .. 3.86 -> z_local -0.08 .. +0.26)
    z0_bel, z1_bel = -0.08, 0.26
    r_lo = rod_r * 1.18
    r_hi = rod_r * 1.42
    prof_bel: List[Tuple[float, float]] = [(r_lo * 0.92, z0_bel), (r_lo, z0_bel)]
    steps = bellows_rings * 2
    for i in range(1, steps):
        zt = z0_bel + (z1_bel - z0_bel) * (i / steps)
        rt = r_hi if (i % 2 == 1) else r_lo
        prof_bel.append((rt, zt))
    prof_bel.extend([(r_lo, z1_bel), (r_lo * 0.92, z1_bel)])
    _add_lathe_vessel(bm, (0.0, 0.0), prof_bel, segs=segs_bel, mat_idx=2)

    # Collarines de sujeción del fuelle en acero 304L
    _add_annular_solid(bm, z0_bel - 0.018, z0_bel + 0.008, rod_r * 1.02, r_lo * 1.10, segs=segs_bel, mat_idx=1)
    _add_annular_solid(bm, z1_bel - 0.008, z1_bel + 0.018, rod_r * 1.02, r_lo * 1.10, segs=segs_bel, mat_idx=1)

    # 3. Brida inferior del conjunto cabezal + célula de carga de compresión (z_local +0.36 .. +0.43)
    geo.add_cylinder_between(
        bm, (0.0, 0.0, 0.36), (0.0, 0.0, 0.43), r0=bore_r * 0.80, segs=segs, bevel_caps=0.006 if is_cinema else 0.0, mat_idx=4
    )
    # Conector eléctrico de galgas de carga en latón
    geo.add_cylinder_between(
        bm, (bore_r * 0.72, 0.0, 0.395), (bore_r * 0.94, 0.0, 0.395), r0=0.018, segs=6, mat_idx=5
    )

    # 4. Disco aislador térmico G10/G11 (-196°C vs fluido hidráulico, z_local +0.43 .. +0.50)
    geo.add_cylinder_between(
        bm, (0.0, 0.0, 0.43), (0.0, 0.0, 0.505), r0=bore_r * 0.84, segs=segs, bevel_caps=0.006 if is_cinema else 0.0, mat_idx=3
    )

    # 5. Rótula esférica superior y placa de apoyo al Thrust Puck (z_local +0.505 .. +0.600 exacto -> Z=4.200m)
    cap_r = bore_r * 0.76
    prof_cap = [
        (cap_r * 0.85, 0.505),
        (cap_r, 0.525),
        (cap_r * 0.96, 0.555),
        (cap_r * 0.78, 0.585),
        (cap_r * 0.48, 0.600),
    ]
    _add_lathe_vessel(bm, (0.0, 0.0), prof_cap, segs=segs, mat_idx=1)
    return bm


def build_asset(profile: str = "CINEMA") -> Dict[str, object]:
    prof = profile.upper()
    is_cinema = prof == "CINEMA"

    geo.setup_metric_scene(clear_scene=True)
    bpy.context.preferences.filepaths.save_version = 0
    mats = pbr.build_machinery_materials(profile=prof)
    coll, root = geo.create_asset_hierarchy(ASSET_ID, clear_existing=False)

    # Paleta ordenada para BMesh principal
    mat_list = [
        mats["structural_steel"],  # 0
        mats["spacex_slate"],      # 1
        mats["cast_iron"],         # 2
        mats["spacex_white"],      # 3
        mats["chrome_rod"],        # 4
        mats["steel_304l"],        # 5
        mats["galvanized"],        # 6
        mats["brass"],             # 7
        mats["copper"],            # 8
        mats["rubber_hose"],       # 9
        mats["caution_yellow"],    # 10
        mats["safety_red"],        # 11
        mats["jlg_orange"],        # 12
        mats["hazard_stripes"],    # 13
        mats["wll_plate"],         # 14
        mats["safety_sign"],       # 15
        mats["hmi_screen"],        # 16
        mats["led_green"],         # 17
        mats["led_amber"],         # 18
        mats["led_red"],           # 19
    ]

    segs_ring = 48 if is_cinema else 24
    segs_cyl = 20 if is_cinema else 12
    segs_hose_len = 12 if is_cinema else 7
    segs_hose_rad = 6
    bolts_flange = 8 if is_cinema else 4
    bolts_base = 16 if is_cinema else 8

    # ==========================================================================
    # 1. ANILLO BASE DE REACCIÓN, OREJETAS Y BASTIDOR ARAÑA (Z = 0.00 .. 2.25 m)
    # ==========================================================================
    bm_base = bmesh.new()
    # Placa anular principal (OD = 6.80 m exacto -> R = 3.40 m, Z = 0.000 .. 0.14 m)
    _add_annular_solid(bm_base, 0.000, 0.140, r_in=0.90, r_out=3.40, segs=segs_ring, bevel_w=0.008 if is_cinema else 0.0, mat_idx=0)
    # Anillo escalonado superior de rigidez (Z = 0.140 .. 0.360 m)
    _add_annular_solid(bm_base, 0.140, 0.360, r_in=1.10, r_out=3.24, segs=segs_ring, bevel_w=0.008 if is_cinema else 0.0, mat_idx=1)
    # Anillo interior central para columna del núcleo
    _add_annular_solid(bm_base, 0.140, 0.380, r_in=0.50, r_out=1.05, segs=24 if is_cinema else 16, bevel_w=0.008 if is_cinema else 0.0, mat_idx=2)

    # Banda perimetral de peligro y orejetas de anclaje M48 (R <= 3.38 m)
    for k in range(bolts_base):
        ang = (2.0 * math.pi * k) / bolts_base
        ca, sa = math.cos(ang), math.sin(ang)
        lug_c = (3.16 * ca, 3.16 * sa, 0.25)
        geo.add_beveled_box(
            bm_base, lug_c, (0.34, 0.24, 0.22), rot_euler=(0.0, 0.0, ang), bevel_width=0.008 if is_cinema else 0.0, mat_idx=2
        )
        geo.add_hex_bolt(
            bm_base,
            (3.22 * ca, 3.22 * sa, 0.36),
            normal=(0.0, 0.0, 1.0),
            bolt_radius=0.036,
            head_height=0.032,
            with_washer=is_cinema,
            mat_idx=5,
        )
        if k % 2 == 0:
            geo.add_beveled_box(
                bm_base,
                (3.33 * ca, 3.33 * sa, 0.075),
                (0.08, 0.36, 0.11),
                rot_euler=(0.0, 0.0, ang),
                bevel_width=0.004 if is_cinema else 0.0,
                mat_idx=13,
            )

    # 10 Columnas exteriores perfil H/I alineadas con corona media (r = 2.68 m, Z = 0.36 .. 2.28 m)
    for ang_deg in MID_CROWN_ANGLES_DEG:
        ang = math.radians(ang_deg)
        ca, sa = math.cos(ang), math.sin(ang)
        geo.add_structural_beam(
            bm_base,
            (2.68 * ca, 2.68 * sa, 0.36),
            (2.68 * ca, 2.68 * sa, 2.28),
            profile="H",
            height=0.34,
            width=0.30,
            web_t=0.022,
            flange_t=0.028,
            roll_deg=ang_deg,
            bevel_width=0.004 if is_cinema else 0.0,
            mat_idx=0,
        )
        # Cartela radial exterior e interior
        _add_wedge_gusset(
            bm_base,
            Vector((2.84 * ca, 2.84 * sa, 0.36)),
            Vector((3.20 * ca, 3.20 * sa, 0.36)),
            Vector((2.84 * ca, 2.84 * sa, 1.15)),
            thickness=0.026,
            mat_idx=1,
        )
        _add_wedge_gusset(
            bm_base,
            Vector((2.50 * ca, 2.50 * sa, 2.28)),
            Vector((1.85 * ca, 1.85 * sa, 2.28)),
            Vector((2.50 * ca, 2.50 * sa, 1.55)),
            thickness=0.024,
            mat_idx=1,
        )

    # 3 Columnas interiores perfil I (r = 1.25 m, Z = 0.36 .. 2.28 m) + arriostramientos
    for ang_deg in CENTER_CROWN_ANGLES_DEG:
        ang = math.radians(ang_deg)
        ca, sa = math.cos(ang), math.sin(ang)
        geo.add_structural_beam(
            bm_base,
            (1.25 * ca, 1.25 * sa, 0.36),
            (1.25 * ca, 1.25 * sa, 2.28),
            profile="I",
            height=0.32,
            width=0.22,
            web_t=0.020,
            flange_t=0.026,
            roll_deg=ang_deg,
            bevel_width=0.004 if is_cinema else 0.0,
            mat_idx=0,
        )
        # Riostra diagonal hacia corona exterior
        geo.add_structural_beam(
            bm_base,
            (1.28 * ca, 1.28 * sa, 0.48),
            (2.55 * ca, 2.55 * sa, 2.20),
            profile="RHS",
            height=0.16,
            width=0.14,
            web_t=0.016,
            roll_deg=ang_deg,
            bevel_width=0.003 if is_cinema else 0.0,
            mat_idx=1,
        )

    # Vigas anulares perimetrales de arriostramiento a Z = 1.25 m
    for k in range(10):
        a0 = math.radians(MID_CROWN_ANGLES_DEG[k])
        a1 = math.radians(MID_CROWN_ANGLES_DEG[(k + 1) % 10])
        geo.add_structural_beam(
            bm_base,
            (2.68 * math.cos(a0), 2.68 * math.sin(a0), 1.25),
            (2.68 * math.cos(a1), 2.68 * math.sin(a1), 1.25),
            profile="I",
            height=0.22,
            width=0.14,
            web_t=0.014,
            flange_t=0.018,
            bevel_width=0.002 if is_cinema else 0.0,
            mat_idx=1,
        )

    geo.finish_bmesh_to_object(
        "MCH_28_Base_Spider_Frame",
        bm_base,
        mat_list,
        coll,
        parent=root,
        uv_mode="POLAR",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 2. MESA SUPERIOR DE EMPUJE (Ø 5.80 m CORE) Y 13 CAMISAS HIDRÁULICAS
    # ==========================================================================
    bm_deck = bmesh.new()
    # Mesa principal Ø 5.80 m (R = 2.90 m) + collar exterior biselado hasta R = 3.16 m (Z = 2.25 .. 2.75 m)
    _add_annular_solid(bm_deck, 2.25, 2.56, r_in=0.35, r_out=3.16, segs=segs_ring, bevel_w=0.010 if is_cinema else 0.0, mat_idx=1)
    _add_annular_solid(bm_deck, 2.56, 2.76, r_in=0.25, r_out=2.90, segs=segs_ring, bevel_w=0.010 if is_cinema else 0.0, mat_idx=2)
    # Tapa central de inspección apernada sobre el taladro central (cubre el hueco negro)
    geo.add_flanged_bolt_ring(
        bm_deck,
        center=(0.0, 0.0, 2.775),
        normal=(0.0, 0.0, 1.0),
        flange_od=0.64,
        flange_id=0.0,
        flange_thick=0.032,
        pcd=0.52,
        bolt_count=bolts_flange,
        bolt_radius=0.016,
        add_nuts=False,
        segs_ring=20 if is_cinema else 12,
        mat_flange_idx=5,
        mat_bolt_idx=2,
    )

    # 3 Camisas hidráulicas centrales (r = 0.81 m)
    for idx, ang_deg in enumerate(CENTER_CROWN_ANGLES_DEG, start=1):
        ang = math.radians(ang_deg)
        x = CENTER_CROWN_R * math.cos(ang)
        y = CENTER_CROWN_R * math.sin(ang)
        # Brida de anclaje apernada sobre cubierta (Z = 2.76)
        geo.add_flanged_bolt_ring(
            bm_deck,
            center=(x, y, 2.785),
            normal=(0.0, 0.0, 1.0),
            flange_od=0.80,
            flange_id=0.54,
            flange_thick=0.050,
            pcd=0.68,
            bolt_count=bolts_flange,
            bolt_radius=0.018,
            add_nuts=False,
            segs_ring=segs_cyl,
            mat_flange_idx=5,
            mat_bolt_idx=2,
        )
        # Camisa pesada (Z = 2.08 .. 3.45, OD 0.54 m -> r = 0.27 m)
        geo.add_cylinder_between(
            bm_deck, (x, y, 2.08), (x, y, 3.45), r0=0.27, segs=segs_cyl, bevel_caps=0.012 if is_cinema else 0.0, mat_idx=3
        )
        # Collarín prensaestopas roscado (Z = 3.35 .. 3.52)
        geo.add_cylinder_between(
            bm_deck, (x, y, 3.35), (x, y, 3.52), r0=0.305, segs=segs_cyl, bevel_caps=0.010 if is_cinema else 0.0, mat_idx=2
        )
        # Puertos SAE en latón apuntando radialmente hacia el exterior + pasamuros en cubierta
        rad = Vector((math.cos(ang), math.sin(ang), 0.0))
        tan = Vector((-math.sin(ang), math.cos(ang), 0.0))
        for zp in (2.22, 3.24):
            p0 = Vector((x, y, zp)) + rad * 0.26
            geo.add_cylinder_between(bm_deck, p0, p0 + rad * 0.075, r0=0.032, segs=6, bevel_caps=0.004 if is_cinema else 0.0, mat_idx=7)
        bh_xy = rad * 1.49 + tan * 0.045
        _add_annular_solid(
            bm_deck, 2.755, 2.81, r_in=0.024, r_out=0.064, segs=12, mat_idx=5, center_xy=(bh_xy.x, bh_xy.y)
        )

    # 10 Camisas hidráulicas intermedias (r = 2.17 m)
    for idx, ang_deg in enumerate(MID_CROWN_ANGLES_DEG, start=1):
        ang = math.radians(ang_deg)
        x = MID_CROWN_R * math.cos(ang)
        y = MID_CROWN_R * math.sin(ang)
        geo.add_flanged_bolt_ring(
            bm_deck,
            center=(x, y, 2.782),
            normal=(0.0, 0.0, 1.0),
            flange_od=0.64,
            flange_id=0.42,
            flange_thick=0.045,
            pcd=0.54,
            bolt_count=bolts_flange,
            bolt_radius=0.015,
            add_nuts=False,
            segs_ring=segs_cyl,
            mat_flange_idx=5,
            mat_bolt_idx=2,
        )
        geo.add_cylinder_between(
            bm_deck, (x, y, 2.15), (x, y, 3.45), r0=0.21, segs=segs_cyl, bevel_caps=0.010 if is_cinema else 0.0, mat_idx=3
        )
        geo.add_cylinder_between(
            bm_deck, (x, y, 3.36), (x, y, 3.52), r0=0.24, segs=segs_cyl, bevel_caps=0.008 if is_cinema else 0.0, mat_idx=2
        )
        rad = Vector((math.cos(ang), math.sin(ang), 0.0))
        tan = Vector((-math.sin(ang), math.cos(ang), 0.0))
        for zp in (2.26, 3.26):
            p0 = Vector((x, y, zp)) + rad * 0.20
            geo.add_cylinder_between(bm_deck, p0, p0 + rad * 0.070, r0=0.026, segs=6, bevel_caps=0.003 if is_cinema else 0.0, mat_idx=7)
        bh_xy = rad * 2.42 + tan * 0.026
        _add_annular_solid(
            bm_deck, 2.755, 2.81, r_in=0.022, r_out=0.056, segs=12, mat_idx=5, center_xy=(bh_xy.x, bh_xy.y)
        )

    geo.finish_bmesh_to_object(
        "MCH_28_Thrust_Deck_and_Barrels",
        bm_deck,
        mat_list,
        coll,
        parent=root,
        uv_mode="CYL",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 3. ACUMULADORES N2 (6x), COLECTORES, MANÓMETROS Y MANGUERAS CATENARIAS
    # ==========================================================================
    bm_hyd = bmesh.new()
    # 6 Acumuladores verticales N2 en cunas perimetrales (R = 2.98 m, Z = 0.42 .. 2.08 m)
    acc_angles = (38.0, 94.0, 146.0, 214.0, 266.0, 322.0)
    for ang_deg in acc_angles:
        ang = math.radians(ang_deg)
        ca, sa = math.cos(ang), math.sin(ang)
        ax, ay = 2.98 * ca, 2.98 * sa
        vessel_prof = [
            (0.08, 0.42),
            (0.16, 0.46),
            (0.21, 0.56),
            (0.21, 1.88),
            (0.16, 2.00),
            (0.09, 2.05),
        ]
        _add_lathe_vessel(bm_hyd, (ax, ay), vessel_prof, segs=20 if is_cinema else 12, mat_idx=10)
        # Válvula superior de carga N2 en latón + protector
        geo.add_cylinder_between(bm_hyd, (ax, ay, 2.05), (ax, ay, 2.16), r0=0.032, segs=10, mat_idx=7)
        geo.add_cylinder_between(bm_hyd, (ax, ay, 2.16), (ax, ay, 2.20), r0=0.044, segs=8, mat_idx=11)
        # 2 abrazaderas de sujeción al bastidor
        for z_clamp in (0.78, 1.62):
            _add_annular_solid(bm_hyd, z_clamp - 0.03, z_clamp + 0.03, 0.212, 0.232, segs=16, mat_idx=0, center_xy=(ax, ay))
            geo.add_beveled_box(
                bm_hyd,
                (2.74 * ca, 2.74 * sa, z_clamp),
                (0.28, 0.14, 0.06),
                rot_euler=(0.0, 0.0, ang),
                bevel_width=0.004,
                mat_idx=0,
            )

    # Anillo colector octogonal de alimentación y retorno (R = 2.48 m, Z = 1.66 & 1.84 m)
    n_man = 12
    for z_ring, mat_r in ((1.66, 5), (1.84, 5)):
        for k in range(n_man):
            a0 = (2.0 * math.pi * k) / n_man
            a1 = (2.0 * math.pi * ((k + 1) % n_man)) / n_man
            p0 = (2.46 * math.cos(a0), 2.46 * math.sin(a0), z_ring)
            p1 = (2.46 * math.cos(a1), 2.46 * math.sin(a1), z_ring)
            geo.add_cylinder_between(bm_hyd, p0, p1, r0=0.044, segs=10, bevel_caps=0.003, mat_idx=mat_r)

    # 13 Bloques de válvulas proporcionales + manómetros analógicos
    for idx, ang_deg in enumerate(MID_CROWN_ANGLES_DEG):
        ang = math.radians(ang_deg)
        ca, sa = math.cos(ang), math.sin(ang)
        bx, by = 2.38 * ca, 2.38 * sa
        geo.add_beveled_box(
            bm_hyd, (bx, by, 1.75), (0.18, 0.22, 0.24), rot_euler=(0.0, 0.0, ang), bevel_width=0.008, mat_idx=2
        )
        # Manómetro en glicerina orientado hacia afuera
        gx, gy = 2.52 * ca, 2.52 * sa
        geo.add_cylinder_between(
            bm_hyd, (gx, gy, 1.92), (gx + 0.045 * ca, gy + 0.045 * sa, 1.92), r0=0.055, segs=14, bevel_caps=0.004, mat_idx=7
        )
        geo.add_cylinder_between(
            bm_hyd,
            (gx + 0.042 * ca, gy + 0.042 * sa, 1.92),
            (gx + 0.052 * ca, gy + 0.052 * sa, 1.92),
            r0=0.046,
            segs=14,
            mat_idx=16,
        )

    # 26 Mangueras catenarias (2 por cada uno de los 13 pistones -> colector, estrictamente dentro R<=3.20m)
    for ang_deg in CENTER_CROWN_ANGLES_DEG:
        ang = math.radians(ang_deg)
        rad = Vector((math.cos(ang), math.sin(ang), 0.0))
        tan = Vector((-math.sin(ang), math.cos(ang), 0.0))
        base_xy = rad * CENTER_CROWN_R
        for side, zp, zm in ((-1.0, 2.22, 1.66), (1.0, 3.24, 1.84)):
            p_cyl = base_xy + rad * 0.33 + Vector((0.0, 0.0, zp))
            p_man = rad * 2.26 + tan * (side * 0.14) + Vector((0.0, 0.0, zm))
            geo.add_catenary_hose(
                bm_hyd,
                tuple(p_cyl),
                tuple(p_man),
                sag=0.14,
                radius=0.020,
                segs_length=segs_hose_len,
                segs_radial=segs_hose_rad,
                add_fittings=is_cinema,
                mat_hose_idx=9,
                mat_fitting_idx=7,
            )

    for ang_deg in MID_CROWN_ANGLES_DEG:
        ang = math.radians(ang_deg)
        rad = Vector((math.cos(ang), math.sin(ang), 0.0))
        tan = Vector((-math.sin(ang), math.cos(ang), 0.0))
        base_xy = rad * MID_CROWN_R
        for side, zp, zm in ((-1.0, 2.26, 1.66), (1.0, 3.26, 1.84)):
            p_cyl = base_xy + rad * 0.27 + Vector((0.0, 0.0, zp))
            p_man = rad * 2.38 + tan * (side * 0.08) + Vector((0.0, 0.0, zm))
            geo.add_catenary_hose(
                bm_hyd,
                tuple(p_cyl),
                tuple(p_man),
                sag=0.10,
                radius=0.017,
                segs_length=segs_hose_len,
                segs_radial=segs_hose_rad,
                add_fittings=is_cinema,
                mat_hose_idx=9,
                mat_fitting_idx=7,
            )

    # 2 Montantes rígidos de purga criogénica GN2 (R = 2.86 m)
    for ang_deg in (72.0, 288.0):
        ang = math.radians(ang_deg)
        ca, sa = math.cos(ang), math.sin(ang)
        geo.add_cylinder_between(
            bm_hyd, (2.86 * ca, 2.86 * sa, 0.36), (2.86 * ca, 2.86 * sa, 2.48), r0=0.036, segs=12, mat_idx=5
        )
        geo.add_cylinder_between(
            bm_hyd, (2.86 * ca, 2.86 * sa, 2.48), (2.25 * ca, 2.25 * sa, 2.48), r0=0.030, segs=10, mat_idx=5
        )

    geo.finish_bmesh_to_object(
        "MCH_28_Accumulators_Manifolds_Hoses",
        bm_hyd,
        mat_list,
        coll,
        parent=root,
        uv_mode="CYL",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 4. PLATAFORMA DE SERVICIO, BARANDILLA, ESCALERA, CONSOLA HMI Y PLACAS
    # ==========================================================================
    bm_plat = bmesh.new()
    # Plataforma en lado -X (X in [-3.18, -2.55], Y in [-1.02, +1.02], Z = 1.72..1.80)
    # R_corner = hypot(-3.18, 1.02) = 3.34 m <= 3.40 m (dentro del Ø 6.80 m!)
    geo.add_beveled_box(bm_plat, (-2.865, 0.0, 1.76), (0.63, 2.04, 0.08), bevel_width=0.008, mat_idx=6)
    # Ménsulas de soporte bajo plataforma
    for sy in (-0.88, 0.88):
        geo.add_structural_beam(
            bm_plat, (-2.62, sy, 1.10), (-3.14, sy, 1.72), profile="RHS", height=0.10, width=0.08, mat_idx=0
        )

    # Barandilla OSHA 1.10 m en perímetro de plataforma (dejando paso de escalera en Y = 0)
    geo.add_guardrail(
        bm_plat,
        [(-3.15, -0.32, 1.80), (-3.15, -1.00, 1.80), (-2.58, -1.00, 1.80)],
        height=1.10,
        post_spacing=0.70,
        rail_radius=0.020,
        kickplate_height=0.11,
        mat_rail_idx=10,
        mat_kick_idx=13,
    )
    geo.add_guardrail(
        bm_plat,
        [(-2.58, 1.00, 1.80), (-3.15, 1.00, 1.80), (-3.15, 0.32, 1.80)],
        height=1.10,
        post_spacing=0.70,
        rail_radius=0.020,
        kickplate_height=0.11,
        mat_rail_idx=10,
        mat_kick_idx=13,
    )

    # Escalera vertical de acceso desde Z=0.00 hasta Z=1.80 m en X = -3.22
    geo.add_caged_ladder(
        bm_plat,
        p_bottom=(-3.22, 0.0, 0.0),
        height=1.82,
        facing=(-1.0, 0.0, 0.0),
        width=0.46,
        rung_spacing=0.28,
        cage_start_z=2.40,
        mat_rail_idx=10,
        mat_cage_idx=10,
    )

    # Consola HMI industrial NEMA-4X en (-2.96, 0.68, 1.80 .. 2.74)
    geo.add_beveled_box(bm_plat, (-2.96, 0.68, 2.18), (0.28, 0.44, 0.76), bevel_width=0.012, mat_idx=1)
    geo.add_beveled_box(bm_plat, (-3.11, 0.68, 2.34), (0.04, 0.34, 0.24), bevel_width=0.004, mat_idx=16)
    # Seta E-Stop roja y pedestal de baliza LED
    geo.add_cylinder_between(bm_plat, (-3.10, 0.56, 2.12), (-3.14, 0.56, 2.12), r0=0.024, segs=12, mat_idx=11)
    for idx_l, mat_l in enumerate((17, 18, 19)):
        z_led = 2.60 + idx_l * 0.075
        geo.add_cylinder_between(bm_plat, (-2.96, 0.84, z_led), (-2.96, 0.84, z_led + 0.06), r0=0.032, segs=12, mat_idx=mat_l)

    # Placas WLL / 310 BAR y señalización de seguridad en perímetro
    for ang_deg, m_sign in ((0.0, 14), (180.0, 15), (90.0, 14), (270.0, 15)):
        ang = math.radians(ang_deg)
        ca, sa = math.cos(ang), math.sin(ang)
        geo.add_beveled_box(
            bm_plat,
            (3.26 * ca, 3.26 * sa, 0.26),
            (0.025, 0.42, 0.18),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.003,
            mat_idx=m_sign,
        )

    geo.finish_bmesh_to_object(
        "MCH_28_Platform_HMI_Safety",
        bm_plat,
        mat_list,
        coll,
        parent=root,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 5. RIG ARMATURE `Rig_MCH_28` + 13 PISTONES + 6 VOLANTES ARTICULADOS
    # ==========================================================================
    bones_spec: List[Dict[str, object]] = [
        {
            "name": "Root",
            "head": (0.0, 0.0, 0.0),
            "tail": (0.0, 0.0, 0.50),
            "parent": None,
            "use_deform": False,
        },
        # Controladores horizontales con roll=0 -> eje local +Z == +Z mundial
        {
            "name": "CTRL_Thrust_Pistons_Center3_Z",
            "head": (0.0, 0.0, 3.55),
            "tail": (0.0, 0.40, 3.55),
            "parent": "Root",
            "roll_deg": 0.0,
            "use_deform": False,
            "loc_limits_m": {"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (-0.35, 0.65)},
        },
        {
            "name": "CTRL_Thrust_Pistons_Mid10_Z",
            "head": (0.0, 0.0, 3.75),
            "tail": (0.0, 0.40, 3.75),
            "parent": "Root",
            "roll_deg": 0.0,
            "use_deform": False,
            "loc_limits_m": {"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (-0.35, 0.65)},
        },
        {
            "name": "CTRL_N2_Manifold_Valves",
            "head": (2.55, 0.0, 1.85),
            "tail": (2.55, 0.30, 1.85),
            "parent": "Root",
            "roll_deg": 0.0,
            "use_deform": False,
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (0.0, 90.0), "z": (0.0, 0.0)},
        },
    ]

    center_positions: List[Tuple[str, float, float]] = []
    for idx, ang_deg in enumerate(CENTER_CROWN_ANGLES_DEG, start=1):
        ang = math.radians(ang_deg)
        x = round(CENTER_CROWN_R * math.cos(ang), 5)
        y = round(CENTER_CROWN_R * math.sin(ang), 5)
        bname = f"Piston_Center_{idx:02d}"
        center_positions.append((bname, x, y))
        bones_spec.append(
            {
                "name": bname,
                "head": (x, y, PISTON_HEAD_Z),
                "tail": (x, y, PISTON_TAIL_Z),
                "parent": "CTRL_Thrust_Pistons_Center3_Z",
                "roll_deg": 0.0,
            }
        )

    mid_positions: List[Tuple[str, float, float]] = []
    for idx, ang_deg in enumerate(MID_CROWN_ANGLES_DEG, start=1):
        ang = math.radians(ang_deg)
        x = round(MID_CROWN_R * math.cos(ang), 5)
        y = round(MID_CROWN_R * math.sin(ang), 5)
        bname = f"Piston_Mid_{idx:02d}"
        mid_positions.append((bname, x, y))
        bones_spec.append(
            {
                "name": bname,
                "head": (x, y, PISTON_HEAD_Z),
                "tail": (x, y, PISTON_TAIL_Z),
                "parent": "CTRL_Thrust_Pistons_Mid10_Z",
                "roll_deg": 0.0,
            }
        )

    valve_angles = (0.0, 60.0, 120.0, 180.0, 240.0, 300.0)
    valve_positions: List[Tuple[str, float, float, float]] = []
    for idx, ang_deg in enumerate(valve_angles, start=1):
        ang = math.radians(ang_deg)
        vx = round(2.54 * math.cos(ang), 5)
        vy = round(2.54 * math.sin(ang), 5)
        vz = 1.84
        bname = f"Valve_Actuator_{idx:02d}"
        valve_positions.append((bname, vx, vy, vz))
        bones_spec.append(
            {
                "name": bname,
                "head": (vx, vy, vz),
                "tail": (vx + 0.16 * math.cos(ang), vy + 0.16 * math.sin(ang), vz),
                "parent": "Root",
                "roll_deg": 0.0,
            }
        )

    arm_obj = geo.create_armature_rig(ARMATURE_NAME, bones_spec, coll, parent=root)

    # Restricción COPY_ROTATION de los 6 volantes al controlador CTRL_N2_Manifold_Valves
    for bname, _, _, _ in valve_positions:
        pb = arm_obj.pose.bones.get(bname)
        if pb is not None:
            con = pb.constraints.new(type="COPY_ROTATION")
            con.target = arm_obj
            con.subtarget = "CTRL_N2_Manifold_Valves"
            con.owner_space = "LOCAL"
            con.target_space = "LOCAL"
            con.use_x = False
            con.use_y = True
            con.use_z = False

    piston_mats = [
        mats["chrome_rod"],   # 0
        mats["steel_304l"],   # 1
        mats["rubber_hose"],  # 2
        mats["jlg_orange"],   # 3
        mats["cast_iron"],    # 4
        mats["brass"],        # 5
    ]

    # 3 Objetos individuales de pistones centrales
    for idx, (bname, x, y) in enumerate(center_positions, start=1):
        bm_p = _build_piston_rod_bmesh(bore_r=0.27, rod_r=0.14, is_cinema=is_cinema)
        p_obj = geo.finish_bmesh_to_object(
            f"MCH_28_Piston_Center_{idx:02d}",
            bm_p,
            piston_mats,
            coll,
            parent=None,
            uv_mode="CYL",
            uv_scale=0.5,
            sharp_angle_deg=35.0,
        )
        geo.bind_object_to_bone(p_obj, arm_obj, bname)
        # Compensar eje +Y de parent_type='BONE' para hueso vertical (+Z)
        p_obj.rotation_euler = (-math.pi * 0.5, 0.0, 0.0)

    # 10 Objetos individuales de pistones intermedios
    for idx, (bname, x, y) in enumerate(mid_positions, start=1):
        bm_p = _build_piston_rod_bmesh(bore_r=0.21, rod_r=0.11, is_cinema=is_cinema)
        p_obj = geo.finish_bmesh_to_object(
            f"MCH_28_Piston_Mid_{idx:02d}",
            bm_p,
            piston_mats,
            coll,
            parent=None,
            uv_mode="CYL",
            uv_scale=0.5,
            sharp_angle_deg=35.0,
        )
        geo.bind_object_to_bone(p_obj, arm_obj, bname)
        p_obj.rotation_euler = (-math.pi * 0.5, 0.0, 0.0)

    # 6 Volantes de válvula N2 vinculados a Valve_Actuator_01..06
    valve_mats = [mats["safety_red"], mats["steel_304l"]]
    for idx, (bname, vx, vy, vz) in enumerate(valve_positions, start=1):
        bm_v = bmesh.new()
        _add_handwheel(bm_v, (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), radius=0.085, segs_ring=12 if is_cinema else 8, segs_tube=6, mat_wheel_idx=0, mat_stem_idx=1)
        v_obj = geo.finish_bmesh_to_object(
            f"MCH_28_Manifold_Valve_{idx:02d}",
            bm_v,
            valve_mats,
            coll,
            parent=None,
            uv_mode="BOX",
            uv_scale=1.0,
            sharp_angle_deg=35.0,
        )
        geo.bind_object_to_bone(v_obj, arm_obj, bname)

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
        "armature": arm_obj,
        "tris": total_tris,
        "bounds": bounds,
        "shift_z": shift_z,
    }


def _export_glb(glb_path: Path) -> None:
    pbr.clamp_materials_for_webgl()
    for o in bpy.context.view_layer.objects:
        o.select_set(o.type in ("MESH", "ARMATURE") and not o.hide_viewport)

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
