#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_31_olm_clamps_bqd_macro.py
====================================
Constructor paramétrico 100% original (Python/BMesh) para Blender 5.1.2 del activo:
  MCH_31_olm_clamps_bqd_macro — Corona Macro de 20 Mordazas OLM-B y Cabezal BQD/SQD.

Características principales:
- Envolvente métrica 1:1 Z-up: 11.20 x 11.20 x 3.20 m, base en Z = 0.000 m, origen (0, 0, 0).
- 20 mordazas hidráulicas articuladas cada 18.0° (9°, 27°, ..., 351°) sobre anillo de Ø 9.00 m,
  con costillas radiales I cada 18°, anillo hidráulico a 310 bar, 40 mangueras catenarias
  y anillo interior de diluvio con 20 boquillas.
- Cabezal blindado BQD/SQD en sector -X (180°) entre mordazas 10 (171°) y 11 (189°): placa frontal extensible
  en R_dock = 4.520 m (+2.0 cm de holgura al casco Ø 9.00 m), doble boquilla LOX/CH4 hueca con obturador cónico,
  4 conos guía, garras, focos LED y visera protectora abatible hasta Z = 3.200 m.
- Rig Armature `Rig_MCH_31` con controladores `CTRL_OLM_Clamps_20`,
  `CTRL_BQD_Coupler_Extend` y `CTRL_BQD_Visor_Tilt` más 20 huesos `OLM_Clamp_01..20`.
- Perfiles duales `--profile CINEMA|WEBGL|BOTH` (por defecto `BOTH`):
  - Perfil B `.blend`: 35,000-120,000 tris.
  - Perfil A `.glb`: < 60,000 tris, clamp PBR (`Metallic <= 0.50`, `Roughness >= 0.35`), Y-up.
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
from mathutils import Euler, Matrix, Vector

_HERE = Path(__file__).resolve().parent
_SCRIPTS_DIR = _HERE.parent
for _p in (str(_SCRIPTS_DIR), str(_HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import config_paths  # noqa: E402
import machinery_geo_utils as geo  # noqa: E402
import machinery_pbr_kit as pbr  # noqa: E402

ASSET_ID = "MCH_31_olm_clamps_bqd_macro"
FAMILY = "W6"
ARMATURE_NAME = "Rig_MCH_31"

# Geometría maestra del anillo OLM-B y cabezal BQD/SQD
CLAMP_COUNT = 20
CLAMP_STEP_DEG = 18.0
RING_OUTER_R = 5.600       # Ø 11.200 m exacto
RING_INNER_R = 4.720       # Ø 9.440 m paso libre de toberas
BOOSTER_OD_R = 4.500       # Ø 9.000 m falda Booster
CLAMP_HINGE_R = 4.920      # Eje trunnion de mordaza
CLAMP_HINGE_Z = 1.280
CLAMP_TIP_R = 4.440        # Yunque interior de sujeción
BQD_DOCK_X = 4.520         # +2.0 cm holgura frente a R=4.500 m
BQD_VISOR_PIVOT = (-5.320, 0.0, 2.980)
TOTAL_HEIGHT_Z = 3.200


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
        help="Perfil de construcción/exportación (por defecto BOTH).",
    )
    return ap.parse_args(args_list)


def _bind_mesh_to_bone(
    obj: bpy.types.Object,
    arm_obj: bpy.types.Object,
    bone_name: str,
) -> None:
    obj.parent = arm_obj
    obj.parent_type = "OBJECT"
    obj.matrix_parent_inverse = Matrix.Identity(4)
    vg = obj.vertex_groups.get(bone_name) or obj.vertex_groups.new(name=bone_name)
    idx_list = [v.index for v in obj.data.vertices]
    if idx_list:
        vg.add(idx_list, 1.0, "REPLACE")
    mod = obj.modifiers.new(name="Armature", type="ARMATURE")
    mod.object = arm_obj
    mod.use_vertex_groups = True


def _bind_mesh_weighted(
    obj: bpy.types.Object,
    arm_obj: bpy.types.Object,
    weights_by_bone: Dict[str, List[int]],
) -> None:
    obj.parent = arm_obj
    obj.parent_type = "OBJECT"
    obj.matrix_parent_inverse = Matrix.Identity(4)
    for bname, v_indices in weights_by_bone.items():
        if not v_indices:
            continue
        vg = obj.vertex_groups.get(bname) or obj.vertex_groups.new(name=bname)
        vg.add(v_indices, 1.0, "REPLACE")
    mod = obj.modifiers.new(name="Armature", type="ARMATURE")
    mod.object = arm_obj
    mod.use_vertex_groups = True


def _add_annular_profile(
    bm: bmesh.types.BMesh,
    rz_profile: Sequence[Tuple[float, float]],
    segs: int = 80,
    mat_idx: int = 0,
    mat_by_edge: Sequence[int] | None = None,
) -> List[bmesh.types.BMFace]:
    """Revoluciona un perfil poligonal cerrado (r, z) alrededor del eje Z."""
    n_p = len(rz_profile)
    rings: List[List[bmesh.types.BMVert]] = []
    for r, z in rz_profile:
        ring = []
        for k in range(segs):
            ang = (2.0 * math.pi * k) / segs
            ring.append(bm.verts.new((r * math.cos(ang), r * math.sin(ang), z)))
        rings.append(ring)

    faces: List[bmesh.types.BMFace] = []
    for p in range(n_p):
        pn = (p + 1) % n_p
        m_i = mat_by_edge[p] if mat_by_edge is not None else mat_idx
        ra, rb = rings[p], rings[pn]
        for k in range(segs):
            kn = (k + 1) % segs
            f = bm.faces.new((ra[k], ra[kn], rb[kn], rb[k]))
            f.material_index = m_i
            faces.append(f)

    geo._recalc_part_normals(bm, faces)
    return faces


def _add_annular_pipe_ring(
    bm: bmesh.types.BMesh,
    radius: float,
    z_center: float,
    tube_r: float,
    segs_ring: int = 48,
    segs_tube: int = 8,
    mat_idx: int = 4,
) -> List[bmesh.types.BMFace]:
    """Crea un anillo tubular continuo cerrado sin tapas intermedias."""
    rings: List[List[bmesh.types.BMVert]] = []
    for k in range(segs_ring):
        ang = (2.0 * math.pi * k) / segs_ring
        ca, sa = math.cos(ang), math.sin(ang)
        cx, cy = radius * ca, radius * sa
        ring = []
        for j in range(segs_tube):
            phi = (2.0 * math.pi * j) / segs_tube
            cp, sp = math.cos(phi), math.sin(phi)
            ring.append(bm.verts.new((cx + ca * cp * tube_r, cy + sa * cp * tube_r, z_center + sp * tube_r)))
        rings.append(ring)

    faces: List[bmesh.types.BMFace] = []
    for k in range(segs_ring):
        kn = (k + 1) % segs_ring
        ra, rb = rings[k], rings[kn]
        for j in range(segs_tube):
            jn = (j + 1) % segs_tube
            faces.append(bm.faces.new((ra[j], ra[jn], rb[jn], rb[j])))
    geo._recalc_part_normals(bm, faces)
    return geo._set_faces_mat(faces, mat_idx)


def _add_closed_loft(
    bm: bmesh.types.BMesh,
    sections: Sequence[Sequence[Tuple[float, float, float]]],
    mat_idx: int = 0,
) -> List[bmesh.types.BMFace]:
    """Loft poligonal cerrado y estanco con tapas en los extremos."""
    if len(sections) < 2:
        return []
    n_pts = len(sections[0])
    rings = [[bm.verts.new(pt) for pt in sec] for sec in sections]

    faces: List[bmesh.types.BMFace] = []
    for i in range(len(rings) - 1):
        ra, rb = rings[i], rings[i + 1]
        for k in range(n_pts):
            kn = (k + 1) % n_pts
            faces.append(bm.faces.new((ra[k], ra[kn], rb[kn], rb[k])))
    faces.append(bm.faces.new(list(reversed(rings[0]))))
    faces.append(bm.faces.new(rings[-1]))

    geo._recalc_part_normals(bm, faces)
    return geo._set_faces_mat(faces, mat_idx)


def _add_wedge_gusset(
    bm: bmesh.types.BMesh,
    p0: Tuple[float, float, float],
    p1: Tuple[float, float, float],
    p2: Tuple[float, float, float],
    thickness: float = 0.032,
    mat_idx: int = 0,
) -> List[bmesh.types.BMFace]:
    v0, v1, v2 = Vector(p0), Vector(p1), Vector(p2)
    n = (v1 - v0).cross(v2 - v0)
    if n.length < 1e-8:
        return []
    n.normalize()
    ht = 0.5 * thickness
    a = [bm.verts.new(p - n * ht) for p in (v0, v1, v2)]
    b = [bm.verts.new(p + n * ht) for p in (v0, v1, v2)]
    faces = [
        bm.faces.new((a[2], a[1], a[0])),
        bm.faces.new((b[0], b[1], b[2])),
        bm.faces.new((a[0], a[1], b[1], b[0])),
        bm.faces.new((a[1], a[2], b[2], b[1])),
        bm.faces.new((a[2], a[0], b[0], b[2])),
    ]
    geo._recalc_part_normals(bm, faces)
    return geo._set_faces_mat(faces, mat_idx)


def _transform_bm_verts(verts: Sequence[bmesh.types.BMVert], mat: Matrix) -> None:
    for v in verts:
        v.co = mat @ v.co


def _clamp_frame_matrix(ang_rad: float) -> Matrix:
    """Matriz de transformación local->mundo en la posición angular de cada mordaza.
    Local +X apunta radialmente hacia afuera (u_r), +Y tangencial CCW (u_t), +Z arriba.
    """
    ca, sa = math.cos(ang_rad), math.sin(ang_rad)
    rot = Matrix((
        (ca, -sa, 0.0, 0.0),
        (sa,  ca, 0.0, 0.0),
        (0.0, 0.0, 1.0, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))
    return rot


# ==============================================================================
# SUBCONJUNTO 1: ANILLO BASE DE REACCIÓN, COSTILLAS I, ZAPATAS M48 Y CAJA +Y
# ==============================================================================

def _build_base_reaction_ring(
    mats: Dict[str, bpy.types.Material],
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    root: bpy.types.Object,
    is_cinema: bool,
) -> bpy.types.Object:
    bm = bmesh.new()
    segs_ring = 64 if is_cinema else 48

    # Perfil escalonado cerrado del anillo de reacción OLM-B (Z=0.000..1.320 m, OD=11.200 m)
    profile = [
        (RING_INNER_R, 0.000),
        (RING_OUTER_R, 0.000),
        (RING_OUTER_R, 0.130),
        (5.540, 0.155),
        (5.440, 0.155),
        (5.440, 1.180),
        (5.320, 1.320),
        (4.820, 1.320),
        (4.780, 1.240),
        (4.780, 0.150),
        (RING_INNER_R, 0.130),
    ]
    edge_mats = [0, 0, 12 if is_cinema else 0, 0, 1, 1, 0, 1, 1, 0, 0]
    _add_annular_profile(bm, profile, segs=segs_ring, mat_by_edge=edge_mats)

    # Labio de refuerzo inferior y anillo de rodadura superior
    _add_annular_profile(
        bm,
        [(4.740, 1.160), (4.820, 1.160), (4.820, 1.260), (4.740, 1.260)],
        segs=segs_ring,
        mat_idx=3,
    )

    # 20 costillas radiales de perfil I entre bahías (ang = k * 18°) + cartelas
    for k in range(CLAMP_COUNT):
        ang = math.radians(k * CLAMP_STEP_DEG)
        ca, sa = math.cos(ang), math.sin(ang)
        # Columna vertical I adosada al perímetro
        geo.add_structural_beam(
            bm,
            (5.48 * ca, 5.48 * sa, 0.155),
            (5.48 * ca, 5.48 * sa, 1.220),
            profile="I",
            height=0.16,
            width=0.12,
            web_t=0.014,
            flange_t=0.018,
            roll_deg=math.degrees(ang),
            bevel_width=0.002 if is_cinema else 0.0,
            mat_idx=0,
        )
        # Cartela radial exterior
        _add_wedge_gusset(
            bm,
            (5.44 * ca, 5.44 * sa, 0.155),
            (5.58 * ca, 5.58 * sa, 0.155),
            (5.44 * ca, 5.44 * sa, 0.620),
            thickness=0.028,
            mat_idx=1,
        )
        if is_cinema:
            _add_wedge_gusset(
                bm,
                (5.44 * ca, 5.44 * sa, 0.720),
                (5.54 * ca, 5.54 * sa, 0.720),
                (5.44 * ca, 5.44 * sa, 1.160),
                thickness=0.022,
                mat_idx=1,
            )

    # 40 zapatas de anclaje M48 en el anillo base (entre las costillas)
    for k in range(40):
        ang = math.radians((k + 0.5) * 9.0)
        ca, sa = math.cos(ang), math.sin(ang)
        px, py = 5.505 * ca, 5.505 * sa
        geo.add_beveled_box(
            bm,
            (px, py, 0.150),
            (0.16, 0.22, 0.036),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.004 if is_cinema else 0.0,
            bevel_segments=1,
            mat_idx=3,
        )
        if is_cinema:
            for sgn in (-0.06, 0.06):
                bx = px - sa * sgn
                by = py + ca * sgn
                geo.add_hex_bolt(
                    bm,
                    (bx, by, 0.168),
                    normal=(0.0, 0.0, 1.0),
                    bolt_radius=0.020,
                    head_height=0.022,
                    with_washer=False,
                    mat_idx=4,
                )
        else:
            geo.add_cylinder_between(
                bm, (px, py, 0.168), (px, py, 0.192),
                r0=0.026, segs=6, bevel_caps=0.0, mat_idx=4,
            )

    # Placas de peligro, WLL / 310 BAR en 4 cuadrantes (evitando -X BQD)
    for idx_q, (ang_deg, mat_i) in enumerate(((45.0, 14), (135.0, 13), (225.0, 14), (315.0, 13))):
        ang = math.radians(ang_deg)
        ca, sa = math.cos(ang), math.sin(ang)
        geo.add_beveled_box(
            bm,
            (5.452 * ca, 5.452 * sa, 0.88),
            (0.024, 0.52, 0.24),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.003,
            bevel_segments=1,
            mat_idx=mat_i,
        )
        # Franja diagonal de peligro bajo el rótulo
        geo.add_beveled_box(
            bm,
            (5.448 * ca, 5.448 * sa, 0.34),
            (0.020, 0.84, 0.14),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.002,
            bevel_segments=1,
            mat_idx=12,
        )

    # Módulo auxiliar de derivación umbilical en sector +Y (90°) dentro de R <= 5.56 m
    geo.add_beveled_box(
        bm,
        (0.0, 5.24, 1.48),
        (1.36, 0.62, 0.68),
        bevel_width=0.018 if is_cinema else 0.008,
        bevel_segments=2 if is_cinema else 1,
        mat_idx=2,
    )
    geo.add_beveled_box(
        bm,
        (0.0, 5.24, 1.84),
        (1.24, 0.52, 0.10),
        bevel_width=0.008,
        bevel_segments=1,
        mat_idx=1,
    )
    for sx in (-0.34, 0.34):
        geo.add_cylinder_between(
            bm,
            (sx, 5.05, 1.48),
            (sx, 4.86, 1.48),
            r0=0.11,
            segs=14 if is_cinema else 10,
            bevel_caps=0.008,
            mat_idx=4,
        )
        geo.add_flanged_bolt_ring(
            bm,
            center=(sx, 4.85, 1.48),
            normal=(0.0, -1.0, 0.0),
            flange_od=0.30,
            flange_id=0.18,
            flange_thick=0.028,
            pcd=0.25,
            bolt_count=8 if is_cinema else 6,
            bolt_radius=0.011,
            add_nuts=False,
            segs_ring=18 if is_cinema else 12,
            mat_flange_idx=4,
            mat_bolt_idx=5,
        )

    return geo.finish_bmesh_to_object(
        "MCH_31_OLM_Base_Reaction_Ring",
        bm,
        mat_list,
        coll,
        parent=root,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )


# ==============================================================================
# SUBCONJUNTO 2: ANILLO HIDRÁULICO 310 BAR, DILUVIO, MANGUERAS Y CONTROL
# ==============================================================================

def _build_hydraulics_deluge(
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    root: bpy.types.Object,
    is_cinema: bool,
) -> bpy.types.Object:
    bm = bmesh.new()
    segs_ring = 48 if is_cinema else 32
    segs_tube = 8 if is_cinema else 6
    hose_len_segs = 8 if is_cinema else 5
    hose_rad_segs = 6 if is_cinema else 5

    # Doble anillo colector hidráulico exterior visible (presión y retorno) en R = 5.48 m, Z = 0.44 & 0.62 m
    for z_ring, r_pipe in ((0.44, 0.036), (0.62, 0.036)):
        _add_annular_pipe_ring(bm, 5.48, z_ring, r_pipe, segs_ring=segs_ring, segs_tube=segs_tube, mat_idx=4)

    # Anillo interior de supresión por agua (diluvio) en R = 4.74 m, Z = 0.36 m
    _add_annular_pipe_ring(bm, 4.74, 0.36, 0.036, segs_ring=segs_ring, segs_tube=segs_tube, mat_idx=4)

    # 20 bloques proporcionales, manómetros, 40 mangueras catenarias visibles y 20 boquillas de diluvio
    for k in range(CLAMP_COUNT):
        ang = math.radians((k + 0.5) * CLAMP_STEP_DEG)
        ca, sa = math.cos(ang), math.sin(ang)
        tx, ty = -sa, ca

        # Bloque distribuidor proporcional en el perímetro exterior (Z=0.53, R=5.50)
        bx, by = 5.50 * ca, 5.50 * sa
        geo.add_beveled_box(
            bm,
            (bx, by, 0.53),
            (0.11, 0.22, 0.22),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.008 if is_cinema else 0.0,
            bevel_segments=1,
            mat_idx=3,
        )
        # Manómetro analógico en glicerina + racor SAE
        gx, gy = 5.56 * ca, 5.56 * sa
        geo.add_cylinder_between(
            bm, (gx, gy, 0.58), (gx + 0.035 * ca, gy + 0.035 * sa, 0.58),
            r0=0.040, segs=10 if is_cinema else 6, bevel_caps=0.004 if is_cinema else 0.0, mat_idx=7,
        )
        if is_cinema:
            geo.add_cylinder_between(
                bm, (gx + 0.033 * ca, gy + 0.033 * sa, 0.58), (gx + 0.041 * ca, gy + 0.041 * sa, 0.58),
                r0=0.032, segs=8, mat_idx=2,
            )

        # 2 mangueras catenarias desde el bloque distribuidor exterior hacia la parte alta de la cuna
        for sgn, z_port_cyl in ((-1.0, 1.18), (1.0, 1.30)):
            p_start = (
                bx - tx * (sgn * 0.08) + ca * 0.03,
                by - ty * (sgn * 0.08) + sa * 0.03,
                0.56 + sgn * 0.05,
            )
            p_end = (
                5.24 * ca + tx * (sgn * 0.14),
                5.24 * sa + ty * (sgn * 0.14),
                z_port_cyl,
            )
            geo.add_catenary_hose(
                bm,
                p_start,
                p_end,
                sag=-0.06,
                radius=0.017,
                segs_length=hose_len_segs,
                segs_radial=hose_rad_segs,
                add_fittings=is_cinema,
                fitting_radius=0.026,
                fitting_len=0.045,
                mat_hose_idx=9,
                mat_fitting_idx=7,
            )

        # Boquilla de diluvio apuntando hacia el centro de la llama (+15° arriba, radialmente adentro)
        nx, ny = 4.72 * ca, 4.72 * sa
        geo.add_cylinder_between(
            bm, (nx, ny, 0.36), (nx - 0.14 * ca, ny - 0.14 * sa, 0.42),
            r0=0.030, r1=0.046, segs=8 if is_cinema else 6, bevel_caps=0.004 if is_cinema else 0.0, mat_idx=7,
        )

    # 2 cajas NEMA-4X y columna baliza LED de estado (sector +Y y -Y, Z <= 2.28 m)
    for sgn_y in (-1.0, 1.0):
        ang = math.radians(90.0 * sgn_y)
        cx, cy = 5.36 * math.cos(ang), 5.36 * math.sin(ang)
        geo.add_beveled_box(
            bm,
            (cx, cy, 1.54),
            (0.26, 0.42, 0.56),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.010,
            bevel_segments=1,
            mat_idx=1,
        )
        geo.add_beveled_box(
            bm,
            (5.50 * math.cos(ang), 5.50 * math.sin(ang), 1.62),
            (0.03, 0.30, 0.20),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.003,
            bevel_segments=1,
            mat_idx=15,
        )
    # Torre baliza LED sobre caja +Y (Z = 1.88 .. 2.26 m)
    geo.add_cylinder_between(bm, (0.0, 5.36, 1.82), (0.0, 5.36, 2.02), r0=0.022, segs=8, mat_idx=4)
    for idx_l, mat_l in enumerate((16, 17, 18)):
        z0 = 2.02 + idx_l * 0.075
        geo.add_cylinder_between(bm, (0.0, 5.36, z0), (0.0, 5.36, z0 + 0.065), r0=0.036, segs=10, mat_idx=mat_l)

    return geo.finish_bmesh_to_object(
        "MCH_31_Hydraulics_Deluge_Conduits",
        bm,
        mat_list,
        coll,
        parent=root,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )


# ==============================================================================
# SUBCONJUNTO 3: 20 CUNAS FIJAS DE MORDAZA + CAMISAS HIDRÁULICAS 310 BAR
# ==============================================================================

def _build_clamp_housings(
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    root: bpy.types.Object,
    is_cinema: bool,
) -> bpy.types.Object:
    bm = bmesh.new()
    cyl_segs = 12 if is_cinema else 8
    bev = 0.008 if is_cinema else 0.0
    bev_c = 0.005 if is_cinema else 0.0

    for k in range(CLAMP_COUNT):
        ang = math.radians((k + 0.5) * CLAMP_STEP_DEG)
        xf = _clamp_frame_matrix(ang)
        bm_loc = bmesh.new()

        # Cunas gemelas laterales biseladas (local X = radial outward, Z = world Z)
        for sgn in (-1.0, 1.0):
            geo.add_beveled_box(
                bm_loc,
                (5.06, sgn * 0.21, 1.44),
                (0.56, 0.065, 0.52),
                bevel_width=bev,
                bevel_segments=1,
                mat_idx=1,
            )
            # Refuerzo vertical trasero de apoyo sobre el anillo
            geo.add_beveled_box(
                bm_loc,
                (5.26, sgn * 0.18, 1.24),
                (0.24, 0.08, 0.36),
                bevel_width=0.006 if is_cinema else 0.0,
                bevel_segments=1,
                mat_idx=0,
            )

        # Escudo térmico interior mirando al centro del propulsor
        geo.add_beveled_box(
            bm_loc,
            (4.78, 0.0, 1.38),
            (0.06, 0.34, 0.38),
            bevel_width=0.006 if is_cinema else 0.0,
            bevel_segments=1,
            mat_idx=4,
        )

        # Placa soporte inferior de cilindro hidráulico
        geo.add_beveled_box(
            bm_loc,
            (5.18, 0.0, 0.94),
            (0.24, 0.24, 0.06),
            bevel_width=0.006 if is_cinema else 0.0,
            bevel_segments=1,
            mat_idx=3,
        )

        # Camisa fija de cilindro hidráulico 310 bar
        p_cyl0 = (5.18, 0.0, 0.96)
        p_cyl1 = (5.06, 0.0, 1.40)
        geo.add_cylinder_between(
            bm_loc, p_cyl0, p_cyl1, r0=0.092, segs=cyl_segs, bevel_caps=bev_c, mat_idx=10
        )
        # Collarín prensaestopas en la boca superior de la camisa
        geo.add_cylinder_between(
            bm_loc, (5.075, 0.0, 1.35), (5.055, 0.0, 1.425),
            r0=0.106, segs=cyl_segs, bevel_caps=0.0, mat_idx=3,
        )
        # Puertos hidráulicos SAE en latón
        if is_cinema:
            for z_p in (1.02, 1.30):
                geo.add_cylinder_between(
                    bm_loc, (5.16, 0.06, z_p), (5.20, 0.14, z_p),
                    r0=0.020, segs=6, bevel_caps=0.0, mat_idx=7,
                )
        else:
            geo.add_cylinder_between(
                bm_loc, (5.16, 0.06, 1.16), (5.20, 0.14, 1.16),
                r0=0.024, segs=6, bevel_caps=0.0, mat_idx=7,
            )

        # Soporte de sensor de proximidad (indicador de mordaza bloqueada)
        geo.add_beveled_box(
            bm_loc,
            (4.86, 0.22, 1.62),
            (0.08, 0.06, 0.08),
            bevel_width=0.0,
            bevel_segments=1,
            mat_idx=16,
        )

        # Transformar al sector k y volcar al BMesh principal
        _transform_bm_verts(bm_loc.verts, xf)
        me_tmp = bpy.data.meshes.new("_tmp_hc")
        bm_loc.to_mesh(me_tmp)
        bm_loc.free()
        bm.from_mesh(me_tmp)
        bpy.data.meshes.remove(me_tmp)

    return geo.finish_bmesh_to_object(
        "MCH_31_Clamp_Housing_Fixed_20x",
        bm,
        mat_list,
        coll,
        parent=root,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )


# ==============================================================================
# SUBCONJUNTO 4: 20 MORDAZAS ARTICULADAS (`OLM_Clamp_01..20`)
# ==============================================================================

def _build_articulated_clamps(
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    is_cinema: bool,
) -> List[bpy.types.Object]:
    clamp_objs: List[bpy.types.Object] = []
    cyl_segs = 10 if is_cinema else 8
    bev_c = 0.004 if is_cinema else 0.0

    for k in range(CLAMP_COUNT):
        ang = math.radians((k + 0.5) * CLAMP_STEP_DEG)
        xf = _clamp_frame_matrix(ang)
        bm_loc = bmesh.new()

        # Dos brazos laterales convergentes en V (local X: 5.14 exterior -> 4.44 interior; Z: 1.18..1.86)
        for sgn in (-1.0, 1.0):
            s0 = [
                (5.14, sgn * 0.06, 1.18),
                (5.14, sgn * 0.16, 1.18),
                (5.14, sgn * 0.15, 1.84),
                (5.14, sgn * 0.06, 1.84),
            ]
            s1 = [
                (4.78, sgn * 0.05, 1.24),
                (4.78, sgn * 0.14, 1.24),
                (4.78, sgn * 0.13, 1.86),
                (4.78, sgn * 0.05, 1.86),
            ]
            s2 = [
                (4.48, sgn * 0.03, 1.50),
                (4.48, sgn * 0.09, 1.50),
                (4.48, sgn * 0.08, 1.78),
                (4.48, sgn * 0.03, 1.78),
            ]
            if sgn < 0.0:
                s0, s1, s2 = [list(reversed(s)) for s in (s0, s1, s2)]
            _add_closed_loft(bm_loc, [s0, s1, s2], mat_idx=2)

        # Núcleo central estructural oscuro entre ambas aletas
        _add_closed_loft(
            bm_loc,
            [
                [(5.12, -0.07, 1.20), (5.12, 0.07, 1.20), (5.12, 0.07, 1.80), (5.12, -0.07, 1.80)],
                [(4.78, -0.06, 1.26), (4.78, 0.06, 1.26), (4.78, 0.06, 1.82), (4.78, -0.06, 1.82)],
                [(4.50, -0.04, 1.52), (4.50, 0.04, 1.52), (4.50, 0.04, 1.76), (4.50, -0.04, 1.76)],
            ],
            mat_idx=1,
        )

        # Yunque de contacto sustituible en acero 304L (punta a R = 4.440 m, Ø 9.00 m seat)
        geo.add_beveled_box(
            bm_loc,
            (4.50, 0.0, 1.66),
            (0.12, 0.17, 0.22),
            bevel_width=0.008 if is_cinema else 0.0,
            bevel_segments=1,
            mat_idx=4,
        )
        if is_cinema:
            geo.add_cylinder_between(
                bm_loc, (4.51, -0.10, 1.62), (4.51, 0.10, 1.62),
                r0=0.018, segs=6, bevel_caps=0.0, mat_idx=5,
            )

        # Eje trunnion cromado (Ø 0.16 m) en el pivote exacto (4.920, 0.0, 1.280)
        geo.add_cylinder_between(
            bm_loc, (CLAMP_HINGE_R, -0.26, CLAMP_HINGE_Z), (CLAMP_HINGE_R, 0.26, CLAMP_HINGE_Z),
            r0=0.078, segs=cyl_segs, bevel_caps=bev_c, mat_idx=5,
        )
        if is_cinema:
            for sgn in (-1.0, 1.0):
                geo.add_cylinder_between(
                    bm_loc,
                    (CLAMP_HINGE_R, sgn * 0.245, CLAMP_HINGE_Z),
                    (CLAMP_HINGE_R, sgn * 0.275, CLAMP_HINGE_Z),
                    r0=0.105, segs=cyl_segs, bevel_caps=0.0, mat_idx=3,
                )

        # Vástago cromado hidráulico y bulón superior articulado en (5.04, 0.0, 1.76)
        geo.add_cylinder_between(
            bm_loc, (5.07, 0.0, 1.38), (5.04, 0.0, 1.76),
            r0=0.052, segs=cyl_segs, bevel_caps=0.0, mat_idx=5,
        )
        geo.add_cylinder_between(
            bm_loc, (5.04, -0.18, 1.76), (5.04, 0.18, 1.76),
            r0=0.042, segs=8, bevel_caps=0.0, mat_idx=5,
        )

        # Cubierta térmica superior en chapa corrugada 304L
        geo.add_beveled_box(
            bm_loc,
            (4.88, 0.0, 1.875),
            (0.56, 0.24, 0.032),
            rot_euler=(0.0, -0.10, 0.0),
            bevel_width=0.005 if is_cinema else 0.0,
            bevel_segments=1,
            mat_idx=4,
        )
        if is_cinema:
            for i_rib in range(3):
                rx = 4.68 + i_rib * 0.18
                geo.add_beveled_box(
                    bm_loc,
                    (rx, 0.0, 1.89 - (rx - 4.88) * 0.10),
                    (0.035, 0.21, 0.020),
                    rot_euler=(0.0, -0.10, 0.0),
                    bevel_width=0.0,
                    bevel_segments=1,
                    mat_idx=1,
                )

        _transform_bm_verts(bm_loc.verts, xf)
        bname = f"OLM_Clamp_{k+1:02d}"
        obj = geo.finish_bmesh_to_object(
            f"MCH_31_{bname}",
            bm_loc,
            mat_list,
            coll,
            parent=None,
            uv_mode="BOX",
            uv_scale=0.5,
            sharp_angle_deg=35.0,
        )
        _bind_mesh_to_bone(obj, arm_obj, bname)
        clamp_objs.append(obj)

    return clamp_objs


# ==============================================================================
# SUBCONJUNTO 5: CAPOTA BLINDADA FIJA BQD/SQD EN SECTOR -X (180°)
# ==============================================================================

def _build_bqd_hood_frame(
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    root: bpy.types.Object,
    is_cinema: bool,
) -> bpy.types.Object:
    bm = bmesh.new()
    cyl_segs = 16 if is_cinema else 10

    # Carcasa blindada fija en sector -X (X_pre in [4.91, 5.55] m antes de RotZ(pi), Z in [1.28, 2.98] m).
    # Debajo de Z=1.98 m el pedestal central se mantiene en |Y| <= 0.44 m y X_pre >= 5.06 m (y columna
    # trasera en X_pre >= 5.32 m) para librar Clamps 10/11, Clamp_Housing y BQD_Coupler_Carriage.
    # Paredes laterales superiores alrededor del túnel central del carro BQD (solo por encima de Z=2.00 m)
    for sgn in (-1.0, 1.0):
        geo.add_beveled_box(
            bm,
            (5.23, sgn * 1.04, 2.47),
            (0.64, 0.34, 0.94),
            bevel_width=0.022 if is_cinema else 0.010,
            bevel_segments=2 if is_cinema else 1,
            mat_idx=2,
        )
        # Pedestal inferior estrecho en Z=1.28..1.53 m (|Y| <= 0.44 m, debajo del carro BQD Z >= 1.565 m)
        geo.add_beveled_box(
            bm,
            (5.26, sgn * 0.33, 1.405),
            (0.38, 0.20, 0.25),
            bevel_width=0.008 if is_cinema else 0.004,
            bevel_segments=1,
            mat_idx=1,
        )
        # Columna trasera vertical estrecha en X_pre=5.32..5.46 m, Z=1.50..1.98 m (|Y| <= 0.44 m)
        geo.add_beveled_box(
            bm,
            (5.39, sgn * 0.33, 1.74),
            (0.14, 0.20, 0.48),
            bevel_width=0.008 if is_cinema else 0.004,
            bevel_segments=1,
            mat_idx=1,
        )
        # Ménsula de transición sobre el eje Z=1.94..2.28 m librando la bahía de cilindros (|Y|=0.64..0.82, Z=1.96..2.14)
        s0 = [
            (5.32, sgn * 0.24, 1.94),
            (5.46, sgn * 0.24, 1.94),
            (5.46, sgn * 0.44, 2.15),
            (5.32, sgn * 0.44, 2.15),
        ]
        s1 = [
            (5.32, sgn * 0.62, 2.15),
            (5.46, sgn * 0.62, 2.15),
            (5.46, sgn * 1.04, 2.28),
            (5.32, sgn * 1.04, 2.28),
        ]
        if sgn < 0.0:
            s0, s1 = list(reversed(s0)), list(reversed(s1))
        _add_closed_loft(bm, [s0, s1], mat_idx=1)

        # Franja amarilla de precaución lateral (sobre pared superior Z >= 2.00 m)
        geo.add_beveled_box(
            bm,
            (5.22, sgn * 1.215, 2.34),
            (0.56, 0.024, 0.16),
            bevel_width=0.004,
            bevel_segments=1,
            mat_idx=12,
        )

    # Placa trasera blindada (X_pre in [5.32, 5.46] m: columna central Z=1.28..2.16 |Y|<=0.44 y mamparo superior Z>=2.16)
    geo.add_beveled_box(
        bm,
        (5.39, 0.0, 1.72),
        (0.14, 0.88, 0.88),
        bevel_width=0.012 if is_cinema else 0.0,
        bevel_segments=1,
        mat_idx=1,
    )
    geo.add_beveled_box(
        bm,
        (5.39, 0.0, 2.55),
        (0.14, 2.08, 0.78),
        bevel_width=0.016 if is_cinema else 0.0,
        bevel_segments=1,
        mat_idx=1,
    )
    geo.add_beveled_box(
        bm,
        (5.23, 0.0, 2.86),
        (0.64, 2.38, 0.22),
        bevel_width=0.018 if is_cinema else 0.008,
        bevel_segments=2 if is_cinema else 1,
        mat_idx=2,
    )
    # Refuerzos verticales traseros visibles y placa de peligro en cara trasera (X_pre=5.47)
    for y_rib in (-0.84, -0.56, 0.56, 0.84):
        geo.add_structural_beam(
            bm, (5.47, y_rib, 2.16), (5.47, y_rib, 2.74),
            profile="I", height=0.10, width=0.08, web_t=0.012, flange_t=0.014,
            roll_deg=0.0, bevel_width=0.0, mat_idx=0,
        )
    geo.add_beveled_box(
        bm, (5.465, 0.0, 2.48), (0.025, 0.72, 0.22),
        bevel_width=0.003, bevel_segments=1, mat_idx=12,
    )
    geo.add_beveled_box(
        bm, (5.465, 0.0, 1.68), (0.025, 0.54, 0.24),
        bevel_width=0.003, bevel_segments=1, mat_idx=14,
    )

    # Rieles guía interiores RHS para el carro BQD (montados en Z >= 2.26 m dentro de las paredes laterales)
    for sgn_y in (-0.82, 0.82):
        for z_rail in (2.26, 2.54):
            geo.add_structural_beam(
                bm,
                (4.92, sgn_y, z_rail),
                (5.32, sgn_y, z_rail),
                profile="RHS",
                height=0.09,
                width=0.09,
                web_t=0.012,
                bevel_width=0.003 if is_cinema else 0.0,
                mat_idx=0,
            )

    # Camisas huecas de cilindros de eyección laterales (en |Y|=0.73 m, libran carro |Y|<=0.62 m y vástagos r=0.042 m)
    for sgn_y in (-0.73, 0.73):
        # Tubo hueco (X_pre in [4.92, 5.48], ID=0.100 m, OD=0.152 m)
        geo._add_hollow_ring_solid(
            bm,
            Vector((5.20, sgn_y, 2.05)),
            Vector((-1.0, 0.0, 0.0)),
            outer_r=0.076,
            inner_r=0.050,
            thickness=0.56,
            segs=cyl_segs,
            mat_idx=10,
        )
        # Collarín prensaestopas hueco en la boca delantera (X_pre in [4.90, 4.96])
        geo._add_hollow_ring_solid(
            bm,
            Vector((4.93, sgn_y, 2.05)),
            Vector((-1.0, 0.0, 0.0)),
            outer_r=0.086,
            inner_r=0.050,
            thickness=0.06,
            segs=cyl_segs,
            mat_idx=3,
        )
        # Tapa trasera cerrada (X_pre in [5.48, 5.52]) detrás de la carrera máxima (+0.30 m -> 5.47 m)
        geo.add_cylinder_between(
            bm, (5.52, sgn_y, 2.05), (5.48, sgn_y, 2.05),
            r0=0.076, segs=cyl_segs, bevel_caps=0.004 if is_cinema else 0.0, mat_idx=3,
        )

    # Codos traseros criogénicos LOX y CH4 (Ø 0.26 m) visibles en el exterior trasero (X_pre=5.32..5.57)
    for sgn_y in (-0.32, 0.32):
        geo.add_cylinder_between(
            bm, (5.32, sgn_y, 2.05), (5.52, sgn_y, 2.05),
            r0=0.13, segs=cyl_segs, bevel_caps=0.006 if is_cinema else 0.0, mat_idx=4,
        )
        geo.add_cylinder_between(
            bm, (5.46, sgn_y, 2.05), (5.46, sgn_y, 1.24),
            r0=0.12, segs=cyl_segs, bevel_caps=0.006 if is_cinema else 0.0, mat_idx=4,
        )
        geo.add_flanged_bolt_ring(
            bm,
            center=(5.46, sgn_y, 1.26),
            normal=(0.0, 0.0, -1.0),
            flange_od=0.28,
            flange_id=0.18,
            flange_thick=0.028,
            pcd=0.24,
            bolt_count=8 if is_cinema else 4,
            bolt_radius=0.010,
            add_nuts=False,
            segs_ring=16 if is_cinema else 12,
            mat_flange_idx=4,
            mat_bolt_idx=5,
        )

    # Colector de purga GN2 trasero superior visible
    geo.add_cylinder_between(
        bm, (5.50, -0.62, 2.66), (5.50, 0.62, 2.66),
        r0=0.055, segs=12 if is_cinema else 8, bevel_caps=0.005 if is_cinema else 0.0, mat_idx=4,
    )

    # Orientar módulo BQD en sector -X (180°) mirando al centro del anillo (+X)
    _transform_bm_verts(bm.verts, Matrix.Rotation(math.pi, 4, "Z"))

    return geo.finish_bmesh_to_object(
        "MCH_31_BQD_Hood_Frame",
        bm,
        mat_list,
        coll,
        parent=root,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )


# ==============================================================================
# SUBCONJUNTO 6: CARRO ACOPLADOR CRIOGÉNICO MÓVIL (`CTRL_BQD_Coupler_Extend`)
# ==============================================================================

def _add_twin_hole_plate(
    bm: bmesh.types.BMesh,
    x_min: float,
    x_max: float,
    y_min: float,
    y_max: float,
    z_min: float,
    z_max: float,
    hole_centers_yz: Tuple[Tuple[float, float], Tuple[float, float]],
    hole_radius: float,
    subdiv_per_edge: int = 6,
    bevel_width: float = 0.008,
    bevel_segments: int = 2,
    mat_idx: int = 0,
) -> List[bmesh.types.BMFace]:
    """Construye una placa sólida manifold con dos aberturas circulares pasantes en el plano YZ."""
    m = max(2, int(subdiv_per_edge))
    y_mid = 0.5 * (y_min + y_max)
    v_cache: Dict[Tuple[int, int, int], bmesh.types.BMVert] = {}

    def _get_outer_vert(x_val: float, y_val: float, z_val: float) -> bmesh.types.BMVert:
        key = (round(x_val * 1_000_000), round(y_val * 1_000_000), round(z_val * 1_000_000))
        v = v_cache.get(key)
        if v is None:
            v = bm.verts.new((x_val, y_val, z_val))
            v_cache[key] = v
        return v

    def _cell_outer_loop(cy0: float, cy1: float, cz0: float, cz1: float) -> List[Tuple[float, float]]:
        pts: List[Tuple[float, float]] = []
        for i in range(m):
            pts.append((cy0 + (cy1 - cy0) * (i / m), cz0))
        for i in range(m):
            pts.append((cy1, cz0 + (cz1 - cz0) * (i / m)))
        for i in range(m):
            pts.append((cy1 - (cy1 - cy0) * (i / m), cz1))
        for i in range(m):
            pts.append((cy0, cz1 - (cz1 - cz0) * (i / m)))
        return pts

    cells = (
        ((y_min, y_mid, z_min, z_max), hole_centers_yz[0]),
        ((y_mid, y_max, z_min, z_max), hole_centers_yz[1]),
    )

    faces: List[bmesh.types.BMFace] = []
    plate_verts = set()

    for (cy0, cy1, cz0, cz1), (hy, hz) in cells:
        outer_yz = _cell_outer_loop(cy0, cy1, cz0, cz1)
        n = len(outer_yz)
        vo_f = [_get_outer_vert(x_min, py, pz) for py, pz in outer_yz]
        vo_b = [_get_outer_vert(x_max, py, pz) for py, pz in outer_yz]
        vi_f: List[bmesh.types.BMVert] = []
        vi_b: List[bmesh.types.BMVert] = []
        for py, pz in outer_yz:
            dy, dz = py - hy, pz - hz
            dist = math.hypot(dy, dz)
            uy, uz = dy / dist, dz / dist
            iy, iz = hy + hole_radius * uy, hz + hole_radius * uz
            vi_f.append(bm.verts.new((x_min, iy, iz)))
            vi_b.append(bm.verts.new((x_max, iy, iz)))

        plate_verts.update(vo_f)
        plate_verts.update(vo_b)
        plate_verts.update(vi_f)
        plate_verts.update(vi_b)

        for k in range(n):
            kn = (k + 1) % n
            faces.append(bm.faces.new((vo_f[k], vi_f[k], vi_f[kn], vo_f[kn])))
            faces.append(bm.faces.new((vo_b[k], vo_b[kn], vi_b[kn], vi_b[k])))
            faces.append(bm.faces.new((vi_f[k], vi_b[k], vi_b[kn], vi_f[kn])))

    perim_yz: List[Tuple[float, float]] = []
    for i in range(m):
        perim_yz.append((y_min + (y_mid - y_min) * (i / m), z_min))
    for i in range(m):
        perim_yz.append((y_mid + (y_max - y_mid) * (i / m), z_min))
    for i in range(m):
        perim_yz.append((y_max, z_min + (z_max - z_min) * (i / m)))
    for i in range(m):
        perim_yz.append((y_max - (y_max - y_mid) * (i / m), z_max))
    for i in range(m):
        perim_yz.append((y_mid - (y_mid - y_min) * (i / m), z_max))
    for i in range(m):
        perim_yz.append((y_min, z_max - (z_max - z_min) * (i / m)))

    n_perim = len(perim_yz)
    vp_f = [_get_outer_vert(x_min, py, pz) for py, pz in perim_yz]
    vp_b = [_get_outer_vert(x_max, py, pz) for py, pz in perim_yz]
    for k in range(n_perim):
        kn = (k + 1) % n_perim
        faces.append(bm.faces.new((vp_f[k], vp_f[kn], vp_b[kn], vp_b[k])))

    if bevel_width > 0.0:
        thresh = math.radians(40.0)
        plate_edges = list({e for f in faces for e in f.edges})
        bev_edges = [
            e for e in plate_edges
            if len(e.link_faces) == 2 and e.calc_face_angle(0.0) >= thresh
        ]
        if bev_edges:
            bw = min(float(bevel_width), 0.25 * (x_max - x_min))
            bev = bmesh.ops.bevel(
                bm,
                geom=bev_edges,
                offset=bw,
                offset_type="OFFSET",
                segments=max(1, int(bevel_segments)),
                profile=0.5,
                affect="EDGES",
                clamp_overlap=True,
            )
            all_v = plate_verts | set(bev.get("verts", []))
            faces = list(
                {f for vt in all_v if vt.is_valid for f in vt.link_faces if f.is_valid}
                | {f for f in bev.get("faces", []) if f.is_valid}
            )

    geo._recalc_part_normals(bm, faces)
    return geo._set_faces_mat(faces, mat_idx)


def _build_bqd_coupler_carriage(
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    is_cinema: bool,
) -> bpy.types.Object:
    bm = bmesh.new()
    cyl_segs = 20 if is_cinema else 14

    # Chasis telescópico del carro (X_pre in [4.63, 4.98] m, Y in [-0.62, 0.62] m, Z in [1.63, 2.47] m)
    # Permite retracción +0.30 m (hasta X_pre=5.28 m) librando el mamparo trasero X_pre=5.32 m y cilindros |Y|>=0.644 m
    geo.add_beveled_box(
        bm,
        (4.805, 0.0, 2.05),
        (0.35, 1.24, 0.84),
        bevel_width=0.016 if is_cinema else 0.008,
        bevel_segments=2 if is_cinema else 1,
        mat_idx=1,
    )
    # Vástagos cromados de eyección laterales (|Y|=0.73 m, r=0.042 m < ID 0.050 m de camisas en Hood_Frame)
    for sgn_y in (-0.73, 0.73):
        geo.add_cylinder_between(
            bm, (5.17, sgn_y, 2.05), (4.58, sgn_y, 2.05),
            r0=0.042, segs=12 if is_cinema else 8, bevel_caps=0.004, mat_idx=5,
        )
        # Cartela delantera de anclaje entre placa frontal y vástago (X_pre in [4.55, 4.59] -> < 4.90 m en +0.30)
        geo.add_beveled_box(
            bm,
            (4.57, math.copysign(0.67, sgn_y), 2.05),
            (0.04, 0.18, 0.11),
            bevel_width=0.004 if is_cinema else 0.0,
            bevel_segments=1,
            mat_idx=0,
        )

    # Placa frontal perforada de acoplamiento en sector -X mirando al centro (+X) en EXACT R_dock = 4.520 m
    # X_pre in [4.540, 4.650] m con dos aberturas circulares pasantes (Ø 0.292 m, r = 0.146 m >= 0.140 m)
    # centradas en (Y = ±0.32 m, Z = 2.05 m) para exponer sin oclusión la junta criogénica y la cámara 75 mm.
    _add_twin_hole_plate(
        bm,
        x_min=4.540,
        x_max=4.650,
        y_min=-0.590,
        y_max=0.590,
        z_min=1.570,
        z_max=2.530,
        hole_centers_yz=((-0.320, 2.050), (0.320, 2.050)),
        hole_radius=0.146,
        subdiv_per_edge=6 if is_cinema else 4,
        bevel_width=0.008 if is_cinema else 0.004,
        bevel_segments=2 if is_cinema else 1,
        mat_idx=0,
    )

    # Doble boquilla criogénica hueca de desconexión rápida LOX & CH4 en Y = ±0.32 m, Z = 2.05 m
    for sgn_y in (-0.32, 0.32):
        # Cuello trasero de alimentación detrás de la cavidad (X_pre in [4.625, 4.72])
        geo.add_cylinder_between(
            bm, (4.72, sgn_y, 2.05), (4.625, sgn_y, 2.05),
            r0=0.18, segs=cyl_segs, bevel_caps=0.006 if is_cinema else 0.0, mat_idx=4,
        )
        # Camisa oscura interior de la cámara hueca (X_pre in [4.588, 4.622], sella hueco entre collarín y fondo)
        geo._add_hollow_ring_solid(
            bm,
            Vector((4.605, sgn_y, 2.05)),
            Vector((-1.0, 0.0, 0.0)),
            outer_r=0.1455,
            inner_r=0.140,
            thickness=0.034,
            segs=cyl_segs,
            mat_idx=1,
        )
        # Fondo oscuro de la cámara hueca (retranqueado 75 mm tras BQD_DOCK_X)
        geo.add_cylinder_between(
            bm, (4.622, sgn_y, 2.05), (4.595, sgn_y, 2.05),
            r0=0.142, segs=cyl_segs, bevel_caps=0.0, mat_idx=1,
        )
        # Collarín exterior hueco cromado terminando exactamente en X_pre = 4.520 m (boca libre Ø 280 mm)
        geo._add_hollow_ring_solid(
            bm,
            Vector((4.555, sgn_y, 2.05)),
            Vector((-1.0, 0.0, 0.0)),
            outer_r=0.185,
            inner_r=0.140,
            thickness=0.070,
            segs=cyl_segs,
            mat_idx=5,
        )
        # Junta anular criogénica oscura dentro de la boca (ranura de sellado visible en X_pre = [4.553, 4.577])
        geo._add_hollow_ring_solid(
            bm,
            Vector((4.565, sgn_y, 2.05)),
            Vector((-1.0, 0.0, 0.0)),
            outer_r=0.140,
            inner_r=0.114,
            thickness=0.024,
            segs=cyl_segs,
            mat_idx=9,
        )
        # Obturador cónico interior (poppet en hierro fundido oscuro, r0=0.085 m deja canal anular a cámara 75 mm)
        geo.add_cylinder_between(
            bm, (4.595, sgn_y, 2.05), (BQD_DOCK_X + 0.014, sgn_y, 2.05),
            r0=0.085, r1=0.056, segs=cyl_segs, bevel_caps=0.004 if is_cinema else 0.0, mat_idx=3,
        )
        # Vástago guía central en latón del obturador (retranqueado 6 mm tras BQD_DOCK_X)
        geo.add_cylinder_between(
            bm, (BQD_DOCK_X + 0.016, sgn_y, 2.05), (BQD_DOCK_X + 0.006, sgn_y, 2.05),
            r0=0.026, r1=0.020, segs=12 if is_cinema else 8, bevel_caps=0.002 if is_cinema else 0.0, mat_idx=7,
        )
        # Brida apernada alrededor del collarín hueco
        geo.add_flanged_bolt_ring(
            bm,
            center=(4.56, sgn_y, 2.05),
            normal=(-1.0, 0.0, 0.0),
            flange_od=0.44,
            flange_id=0.36,
            flange_thick=0.024,
            pcd=0.40,
            bolt_count=10 if is_cinema else 4,
            bolt_radius=0.009,
            add_nuts=False,
            segs_ring=cyl_segs,
            mat_flange_idx=4,
            mat_bolt_idx=5,
        )

    # 4 conos guía de alineación en amarillo precaución
    for sgn_y in (-0.48, 0.48):
        for sgn_z in (-0.34, 0.34):
            geo.add_cylinder_between(
                bm,
                (4.60, sgn_y, 2.05 + sgn_z),
                (BQD_DOCK_X, sgn_y, 2.05 + sgn_z),
                r0=0.068,
                r1=0.026,
                segs=12 if is_cinema else 8,
                bevel_caps=0.004 if is_cinema else 0.0,
                mat_idx=10,
            )

    # Garras superior e inferior de acoplamiento mecánico (Z = 2.05 ± 0.42 m)
    for sgn_z in (-1.0, 1.0):
        geo.add_beveled_box(
            bm,
            (4.59, 0.0, 2.05 + sgn_z * 0.44),
            (0.14, 0.56, 0.09),
            bevel_width=0.008,
            bevel_segments=1,
            mat_idx=3,
        )

    # 2 focos LED de inspección en la parte superior del carro
    for sgn_y in (-0.36, 0.36):
        geo.add_beveled_box(
            bm,
            (4.62, sgn_y, 2.54),
            (0.10, 0.14, 0.07),
            bevel_width=0.005,
            bevel_segments=1,
            mat_idx=1,
        )
        geo.add_beveled_box(
            bm,
            (4.565, sgn_y, 2.54),
            (0.02, 0.11, 0.045),
            bevel_width=0.002,
            bevel_segments=1,
            mat_idx=15,
        )

    # Mangueras umbilicales flexibles interiores (Z_min >= 1.65 m y X_pre <= 4.96 m -> libran pedestal y mamparo en +0.30 m)
    for sgn_y in (-0.42, 0.42):
        geo.add_catenary_hose(
            bm,
            (4.96, sgn_y, 1.76),
            (4.70, sgn_y, 1.76),
            sag=0.08,
            radius=0.028,
            segs_length=10 if is_cinema else 6,
            segs_radial=8 if is_cinema else 6,
            add_fittings=True,
            mat_hose_idx=9,
            mat_fitting_idx=7,
        )

    # Orientar carro acoplador en sector -X (180°) con cara frontal en X = -4.520 m
    _transform_bm_verts(bm.verts, Matrix.Rotation(math.pi, 4, "Z"))

    obj = geo.finish_bmesh_to_object(
        "MCH_31_BQD_Coupler_Carriage",
        bm,
        mat_list,
        coll,
        parent=None,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_BQD_Coupler_Extend")
    return obj


# ==============================================================================
# SUBCONJUNTO 7: VISERA BLINDADA ARTICULABLE (`CTRL_BQD_Visor_Tilt`)
# ==============================================================================

def _build_bqd_armored_visor(
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    is_cinema: bool,
) -> bpy.types.Object:
    bm = bmesh.new()

    # Capota biselada principal peaking at EXACT Z = 3.200 m (X in [4.56, 5.56] m)
    s_back = [
        (5.54, -1.18, 2.94),
        (5.54,  1.18, 2.94),
        (5.54,  1.12, 3.16),
        (5.54, -1.12, 3.16),
    ]
    s_mid = [
        (5.12, -1.20, 2.92),
        (5.12,  1.20, 2.92),
        (5.12,  1.14, 3.16),
        (5.12, -1.14, 3.16),
    ]
    s_front = [
        (4.56, -1.12, 2.76),
        (4.56,  1.12, 2.76),
        (4.56,  1.06, 2.98),
        (4.56, -1.06, 2.98),
    ]
    _add_closed_loft(bm, [s_back, s_mid, s_front], mat_idx=2)

    # 11 nervios transversales de refuerzo térmico sobre el techo de la visera (hasta Z=3.200 m exacto)
    n_ribs = 11
    for i in range(n_ribs):
        t = i / max(1, n_ribs - 1)
        x_rib = 4.62 + t * 0.86
        z_base = 2.98 + min(1.0, (x_rib - 4.56) / (5.12 - 4.56)) * 0.18
        # Altura exacta en la zona trasera plana para clavar Z_max = 3.200 m
        z_top = z_base + 0.040
        geo.add_beveled_box(
            bm,
            (x_rib, 0.0, 0.5 * (z_base + z_top)),
            (0.036, 2.16, z_top - z_base),
            bevel_width=0.004 if is_cinema else 0.002,
            bevel_segments=1,
            mat_idx=0,
        )

    # Brazos laterales de bisagra bajando hacia el pivote (5.32, ±1.14, 2.98) + pasadores cromados
    px, pz = 5.320, BQD_VISOR_PIVOT[2]
    for sgn_y in (-1.0, 1.0):
        geo.add_beveled_box(
            bm,
            (px, sgn_y * 1.15, pz - 0.06),
            (0.32, 0.09, 0.24),
            bevel_width=0.008,
            bevel_segments=1,
            mat_idx=1,
        )
        geo.add_cylinder_between(
            bm,
            (px, sgn_y * 1.06, pz),
            (px, sgn_y * 1.22, pz),
            r0=0.045,
            segs=12 if is_cinema else 8,
            bevel_caps=0.004,
            mat_idx=5,
        )

    # Revestimiento térmico inferior y pestaña deflector delantera
    geo.add_beveled_box(
        bm,
        (4.78, 0.0, 2.82),
        (0.36, 1.88, 0.06),
        rot_euler=(0.0, -0.26, 0.0),
        bevel_width=0.006,
        bevel_segments=1,
        mat_idx=3,
    )

    # Orientar visera en sector -X (180°) con bisagra en (-5.320, 0.0, 2.980)
    _transform_bm_verts(bm.verts, Matrix.Rotation(math.pi, 4, "Z"))

    obj = geo.finish_bmesh_to_object(
        "MCH_31_BQD_Armored_Visor",
        bm,
        mat_list,
        coll,
        parent=None,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_BQD_Visor_Tilt")
    return obj


# ==============================================================================
# CONSTRUCCIÓN DEL RIG ARMATURE `Rig_MCH_31` Y ENSAMBLAJE DUAL
# ==============================================================================

def _build_rig_armature(
    coll: bpy.types.Collection,
    root: bpy.types.Object,
) -> bpy.types.Object:
    bones_spec: List[Dict[str, object]] = [
        {
            "name": "Root",
            "head": (0.0, 0.0, 0.0),
            "tail": (0.0, 0.0, 0.50),
            "parent": None,
            "roll_deg": 0.0,
            "use_deform": True,
        },
        # Controladores horizontales con roll=0 -> ejes locales alineados con (X, Y, Z) mundial
        {
            "name": "CTRL_OLM_Clamps_20",
            "head": (0.0, 0.0, 2.40),
            "tail": (0.0, 0.40, 2.40),
            "parent": "Root",
            "roll_deg": 0.0,
            "use_deform": False,
            "rot_limits_deg": {"x": (-35.0, 5.0), "y": (0.0, 0.0), "z": (0.0, 0.0)},
        },
        {
            "name": "CTRL_BQD_Coupler_Extend",
            "head": (-5.05, 0.0, 2.05),
            "tail": (-5.05, -0.40, 2.05),
            "parent": "Root",
            "roll_deg": 0.0,
            "use_deform": True,
            "loc_limits_m": {"x": (-0.25, 0.30), "y": (0.0, 0.0), "z": (0.0, 0.0)},
        },
        {
            "name": "CTRL_BQD_Visor_Tilt",
            "head": BQD_VISOR_PIVOT,
            "tail": (BQD_VISOR_PIVOT[0], -0.40, BQD_VISOR_PIVOT[2]),
            "parent": "Root",
            "roll_deg": 0.0,
            "use_deform": True,
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (-45.0, 15.0), "z": (0.0, 0.0)},
        },
    ]

    clamp_bone_dirs: List[Tuple[str, Vector]] = []
    for k in range(CLAMP_COUNT):
        ang = math.radians((k + 0.5) * CLAMP_STEP_DEG)
        u_r = Vector((math.cos(ang), math.sin(ang), 0.0))
        head = Vector((CLAMP_HINGE_R * u_r.x, CLAMP_HINGE_R * u_r.y, CLAMP_HINGE_Z))
        tail = head + u_r * 0.30
        bname = f"OLM_Clamp_{k+1:02d}"
        clamp_bone_dirs.append((bname, u_r))
        bones_spec.append(
            {
                "name": bname,
                "head": tuple(head),
                "tail": tuple(tail),
                "parent": "Root",
                "roll_deg": 0.0,
                "use_deform": True,
            }
        )

    arm_obj = geo.create_armature_rig(ARMATURE_NAME, bones_spec, coll, parent=root)

    # Alinear roll de OLM_Clamp_01..20 para que local +Z == +Z mundial y local +X sea tangencial
    view_layer = bpy.context.view_layer
    for o in view_layer.objects:
        o.select_set(False)
    arm_obj.select_set(True)
    view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        ebones = arm_obj.data.edit_bones
        for bname, _ in clamp_bone_dirs:
            eb = ebones.get(bname)
            if eb is not None:
                eb.align_roll(Vector((0.0, 0.0, 1.0)))
        for bname in ("CTRL_OLM_Clamps_20", "CTRL_BQD_Coupler_Extend", "CTRL_BQD_Visor_Tilt"):
            eb = ebones.get(bname)
            if eb is not None:
                eb.align_roll(Vector((0.0, 0.0, 1.0)))
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")

    # Vincular las 20 mordazas a CTRL_OLM_Clamps_20 mediante COPY_ROTATION LOCAL->LOCAL (eje X)
    for bname, _ in clamp_bone_dirs:
        pb = arm_obj.pose.bones.get(bname)
        if pb is not None:
            con = pb.constraints.new(type="COPY_ROTATION")
            con.target = arm_obj
            con.subtarget = "CTRL_OLM_Clamps_20"
            con.owner_space = "LOCAL"
            con.target_space = "LOCAL"
            con.use_x = True
            con.use_y = False
            con.use_z = False

    return arm_obj


def build_asset(profile: str = "CINEMA") -> Dict[str, object]:
    prof = profile.upper()
    is_cinema = prof == "CINEMA"

    coll, root = geo.create_asset_hierarchy(ASSET_ID, clear_existing=True)
    mats = pbr.build_machinery_materials(profile=prof)
    mat_list: List[bpy.types.Material] = [
        mats["structural_steel"],  # 0
        mats["spacex_slate"],      # 1
        mats["spacex_white"],      # 2
        mats["cast_iron"],         # 3
        mats["steel_304l"],        # 4
        mats["chrome_rod"],        # 5
        mats["galvanized"],        # 6
        mats["brass"],             # 7
        mats["copper"],            # 8
        mats["rubber_hose"],       # 9
        mats["caution_yellow"],    # 10
        mats["safety_red"],        # 11
        mats["hazard_stripes"],    # 12
        mats["safety_sign"],       # 13
        mats["wll_plate"],         # 14
        mats["hmi_screen"],        # 15
        mats["led_green"],         # 16
        mats["led_amber"],         # 17
        mats["led_red"],           # 18
    ]

    arm_obj = _build_rig_armature(coll, root)

    base_obj = _build_base_reaction_ring(mats, mat_list, coll, root, is_cinema=is_cinema)
    hyd_obj = _build_hydraulics_deluge(mat_list, coll, root, is_cinema=is_cinema)
    housing_obj = _build_clamp_housings(mat_list, coll, root, is_cinema=is_cinema)
    _build_articulated_clamps(mat_list, coll, arm_obj, is_cinema=is_cinema)
    hood_obj = _build_bqd_hood_frame(mat_list, coll, root, is_cinema=is_cinema)
    _build_bqd_coupler_carriage(mat_list, coll, arm_obj, is_cinema=is_cinema)
    _build_bqd_armored_visor(mat_list, coll, arm_obj, is_cinema=is_cinema)

    # Vincular partes estáticas al hueso Root para consistencia de jerarquía y exportación
    for static_obj in (base_obj, hyd_obj, housing_obj, hood_obj):
        _bind_mesh_to_bone(static_obj, arm_obj, "Root")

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
    bpy.context.preferences.filepaths.save_version = 0
    args = _parse_args(sys.argv)
    blend_path = Path(config_paths.get_machinery_blend_path(ASSET_ID, FAMILY))
    glb_path = Path(config_paths.get_machinery_glb_path(ASSET_ID))

    if args.profile in ("CINEMA", "BOTH"):
        res_b = build_asset(profile="CINEMA")
        blend_path.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
        blend1 = Path(str(blend_path) + "1")
        if blend1.exists():
            blend1.unlink()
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
