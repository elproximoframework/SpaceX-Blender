#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_02_chook_coil_lifter.py
=================================
Generador paramétrico 100 % original en Python/BMesh (Blender 5.1.2) para:
  MCH_02_chook_coil_lifter — Gancho en C equilibrado de 25 t para manipulación
  de bobinas criogénicas 304L (W1_bobinas_rolado, envolvente 2.60 x 0.80 x 2.40 m).

Perfiles soportados (--profile CINEMA|WEBGL|BOTH, por defecto BOTH):
  - CINEMA (Perfil B): Blender/starbase/machinery_library/W1_bobinas_rolado/MCH_02_chook_coil_lifter.blend
  - WEBGL  (Perfil A): web_simulador/models/starbase/machinery/MCH_02_chook_coil_lifter.glb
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

ASSET_ID = "MCH_02_chook_coil_lifter"
FAMILY = "W1"
UV_SCALE = 0.5

# Cotas canónicas (spec_3d.json: 2.600 x 0.800 x 2.400 m)
X_MIN = -1.150
X_MAX = 1.450
HALF_Y = 0.400
Z_MAX = 2.400

# Geometría clave de interfaz con MCH_01 (Ø 1.85 m, ojo Ø 0.62 m, ancho 1.83 m)
ARM_UNDERSIDE_Z = 1.520
PRONG_TOP_Z = 0.735      # throat_vertical_gap_m = 1.520 - 0.735 = 0.785 m (> 0.615 m)
PRONG_BASE_Z = 0.380     # altura total de brazo = 0.355 m (cota nominal 0.36 m < 0.58 m)
BACKSTOP_FACE_X = -0.490  # prong_usable_length_m = 1.450 - (-0.490) = 1.940 m (> 1.83 m)

SHACKLE_PIVOT_Z = 2.160
SWIVEL_PIVOT_Z = 1.980
PRONG_PIVOT_XYZ = (-0.520, 0.0, 0.560)


def _parent_to_ctrl_preserving_world(
    obj: bpy.types.Object,
    ctrl_obj: bpy.types.Object,
) -> None:
    bpy.context.view_layer.update()
    ctrl_world = ctrl_obj.matrix_world.translation.copy()
    obj.parent = ctrl_obj
    obj.matrix_parent_inverse = Matrix.Identity(4)
    obj.location = (-ctrl_world.x, -ctrl_world.y, -ctrl_world.z)


def _add_ctrl_limits(
    ctrl_obj: bpy.types.Object,
    rot_limits_deg: Dict[str, Tuple[float, float]] | None = None,
) -> None:
    if rot_limits_deg:
        con = ctrl_obj.constraints.new(type="LIMIT_ROTATION")
        con.owner_space = "LOCAL"
        for ax, (lo, hi) in rot_limits_deg.items():
            setattr(con, f"use_limit_{ax}", True)
            setattr(con, f"min_{ax}", math.radians(float(lo)))
            setattr(con, f"max_{ax}", math.radians(float(hi)))


def _add_extruded_xz_polygon(
    bm: bmesh.types.BMesh,
    pts_xz: Sequence[Tuple[float, float]],
    y0: float,
    y1: float,
    bevel_width: float = 0.0,
    mat_idx: int = 0,
) -> List[bmesh.types.BMFace]:
    """Extruye un polígono cerrado en el plano X-Z a lo largo de Y in [y0, y1]."""
    if len(pts_xz) < 3 or abs(y1 - y0) < 1e-6:
        return []
    ya, yb = (y0, y1) if y0 < y1 else (y1, y0)
    r0 = [bm.verts.new((px, ya, pz)) for px, pz in pts_xz]
    r1 = [bm.verts.new((px, yb, pz)) for px, pz in pts_xz]
    n = len(pts_xz)

    faces: List[bmesh.types.BMFace] = []
    faces.append(bm.faces.new(list(reversed(r0))))
    faces.append(bm.faces.new(r1))
    for i in range(n):
        j = (i + 1) % n
        faces.append(bm.faces.new((r0[i], r0[j], r1[j], r1[i])))

    if bevel_width > 0.0:
        edges = list({e for f in faces for e in f.edges})
        thresh = math.radians(35.0)
        bev_edges = [
            e for e in edges
            if len(e.link_faces) == 2 and e.calc_face_angle(0.0) >= thresh
        ]
        if bev_edges:
            bev = bmesh.ops.bevel(
                bm,
                geom=bev_edges,
                offset=float(bevel_width),
                offset_type="OFFSET",
                segments=1,
                profile=0.5,
                affect="EDGES",
                clamp_overlap=True,
            )
            all_v = set(r0) | set(r1) | set(bev.get("verts", []))
            faces = list(
                {f for vt in all_v if vt.is_valid for f in vt.link_faces if f.is_valid}
                | {f for f in bev.get("faces", []) if f.is_valid}
            )

    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
    return faces


def _add_extruded_yz_polygon(
    bm: bmesh.types.BMesh,
    pts_yz: Sequence[Tuple[float, float]],
    x0: float,
    x1: float,
    bevel_width: float = 0.0,
    mat_idx: int = 0,
) -> List[bmesh.types.BMFace]:
    """Extruye un polígono cerrado en el plano Y-Z a lo largo de X in [x0, x1]."""
    if len(pts_yz) < 3 or abs(x1 - x0) < 1e-6:
        return []
    xa, xb = (x0, x1) if x0 < x1 else (x1, x0)
    r0 = [bm.verts.new((xa, py, pz)) for py, pz in pts_yz]
    r1 = [bm.verts.new((xb, py, pz)) for py, pz in pts_yz]
    n = len(pts_yz)

    faces: List[bmesh.types.BMFace] = []
    faces.append(bm.faces.new(list(reversed(r0))))
    faces.append(bm.faces.new(r1))
    for i in range(n):
        j = (i + 1) % n
        faces.append(bm.faces.new((r0[i], r0[j], r1[j], r1[i])))

    if bevel_width > 0.0:
        edges = list({e for f in faces for e in f.edges})
        thresh = math.radians(35.0)
        bev_edges = [
            e for e in edges
            if len(e.link_faces) == 2 and e.calc_face_angle(0.0) >= thresh
        ]
        if bev_edges:
            bev = bmesh.ops.bevel(
                bm,
                geom=bev_edges,
                offset=float(bevel_width),
                offset_type="OFFSET",
                segments=1,
                profile=0.5,
                affect="EDGES",
                clamp_overlap=True,
            )
            all_v = set(r0) | set(r1) | set(bev.get("verts", []))
            faces = list(
                {f for vt in all_v if vt.is_valid for f in vt.link_faces if f.is_valid}
                | {f for f in bev.get("faces", []) if f.is_valid}
            )

    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
    return faces


def _add_lofted_taper_section(
    bm: bmesh.types.BMesh,
    ring_a: Sequence[Tuple[float, float, float]],
    ring_b: Sequence[Tuple[float, float, float]],
    mat_idx: int = 0,
) -> List[bmesh.types.BMFace]:
    """Crea un sólido cerrado entre dos anillos poligonales de igual longitud."""
    n = len(ring_a)
    if n < 3 or len(ring_b) != n:
        return []
    va = [bm.verts.new(p) for p in ring_a]
    vb = [bm.verts.new(p) for p in ring_b]
    faces: List[bmesh.types.BMFace] = [
        bm.faces.new(list(reversed(va))),
        bm.faces.new(vb),
    ]
    for i in range(n):
        j = (i + 1) % n
        faces.append(bm.faces.new((va[i], va[j], vb[j], vb[i])))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
    return faces


def _add_omega_shackle_bow(
    bm: bmesh.types.BMesh,
    pin_z: float,
    bow_center_z: float,
    bow_radius: float,
    leg_half_x: float,
    tube_radius: float,
    segs_arc: int,
    segs_rad: int,
    mat_idx: int,
) -> None:
    """Arco forjado cerrado tipo lira (bow shackle) con coronación exacta."""
    pts: List[Vector] = []
    # Tramo recto inferior izquierdo + arco superior hasta +X + tramo inferior derecho
    pts.append(Vector((-leg_half_x, 0.0, pin_z + 0.020)))
    # Ángulo inicial del arco que enlaza suavemente con las patas laterales
    ang_start = math.radians(205.0)
    ang_end = math.radians(-25.0)
    for i in range(segs_arc + 1):
        ang = ang_start + (ang_end - ang_start) * (i / segs_arc)
        pts.append(
            Vector((
                bow_radius * math.cos(ang),
                0.0,
                bow_center_z + bow_radius * math.sin(ang),
            ))
        )
    pts.append(Vector((leg_half_x, 0.0, pin_z + 0.020)))

    rings: List[List[bmesh.types.BMVert]] = []
    for i, pt in enumerate(pts):
        if i == 0:
            tg = pts[1] - pts[0]
        elif i == len(pts) - 1:
            tg = pts[-1] - pts[-2]
        else:
            tg = pts[i + 1] - pts[i - 1]
        tg.normalize()
        u_dir = Vector((0.0, 1.0, 0.0))
        v_dir = tg.cross(u_dir).normalized()
        ring = []
        for k in range(segs_rad):
            a = (2.0 * math.pi * k) / segs_rad
            ring.append(
                bm.verts.new(pt + (u_dir * math.cos(a) + v_dir * math.sin(a)) * tube_radius)
            )
        rings.append(ring)

    faces: List[bmesh.types.BMFace] = [
        bm.faces.new(list(reversed(rings[0]))),
        bm.faces.new(rings[-1]),
    ]
    for i in range(len(rings) - 1):
        ra, rb = rings[i], rings[i + 1]
        for k in range(segs_rad):
            nk = (k + 1) % segs_rad
            faces.append(bm.faces.new((ra[k], ra[nk], rb[nk], rb[k])))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True


def _add_grab_handle(
    bm: bmesh.types.BMesh,
    x_mount: float,
    y_sign: float,
    y_wall: float,
    z_bot: float,
    z_top: float,
    standoff: float,
    tube_r: float,
    segs: int,
    mat_tube_idx: int,
    mat_bracket_idx: int,
    mat_bolt_idx: int,
) -> None:
    """Asidero tubular ergonómico en 304L con cartelas de montaje y pernos."""
    y_out = y_sign * (abs(y_wall) + standoff)
    y_in = y_sign * abs(y_wall)
    for z_end in (z_bot, z_top):
        # Placa base atornillada al lateral del bastidor
        geo.add_beveled_box(
            bm,
            (x_mount, y_sign * (abs(y_wall) + 0.006), z_end),
            (0.068, 0.012, 0.068),
            bevel_width=0.002,
            bevel_segments=1,
            mat_idx=mat_bracket_idx,
        )
        # Separador tubular
        geo.add_cylinder_between(
            bm,
            (x_mount, y_in, z_end),
            (x_mount, y_out, z_end),
            r0=tube_r * 1.05,
            segs=segs,
            bevel_caps=0.002,
            mat_idx=mat_tube_idx,
        )
        # Tornillos M10 de placa
        for dz_b in (-0.022, 0.022):
            geo.add_cylinder_between(
                bm,
                (x_mount + 0.020, y_sign * (abs(y_wall) + 0.011), z_end + dz_b),
                (x_mount + 0.020, y_sign * (abs(y_wall) + 0.018), z_end + dz_b),
                r0=0.006,
                segs=6,
                bevel_caps=0.0,
                mat_idx=mat_bolt_idx,
            )
    # Barra vertical continua con remates esféricos/biselados en extremos
    geo.add_cylinder_between(
        bm,
        (x_mount, y_out, z_bot - 0.022),
        (x_mount, y_out, z_top + 0.022),
        r0=tube_r,
        segs=segs,
        bevel_caps=tube_r * 0.35,
        mat_idx=mat_tube_idx,
    )


def _build_materials(profile: str) -> Dict[str, bpy.types.Material]:
    prof = profile.upper()
    mats = pbr.build_machinery_materials(profile=prof)
    mats["uhmw_blue"] = pbr.make_organic_workshop_mat(
        "MCH_Mat_UHMW_Blue",
        hex_color="#185C8A",
        roughness=0.62,
        bump_scale=28.0,
        bump_strength=0.03,
        profile=prof,
    )
    return mats


def build_asset(profile: str = "CINEMA") -> Tuple[bpy.types.Collection, bpy.types.Object]:
    """Construye MCH_02_chook_coil_lifter completo en la escena activa."""
    prof = profile.upper()
    is_cinema = prof == "CINEMA"
    geo.setup_metric_scene(clear_scene=True)
    mats = _build_materials(prof)

    coll, root_obj = geo.create_asset_hierarchy(ASSET_ID, clear_existing=False)

    # Controladores CTRL_Empty
    ctrl_shackle = geo.create_ctrl_empty(
        "CTRL_Lift_Shackle",
        location=(0.0, 0.0, SHACKLE_PIVOT_Z),
        coll=coll,
        parent=root_obj,
        display_type="ARROWS",
        size=0.35,
    )
    _add_ctrl_limits(
        ctrl_shackle,
        rot_limits_deg={"x": (-15.0, 15.0), "y": (-15.0, 15.0), "z": (-180.0, 180.0)},
    )

    ctrl_swivel = geo.create_ctrl_empty(
        "CTRL_CHook_Swivel",
        location=(0.0, 0.0, SWIVEL_PIVOT_Z),
        coll=coll,
        parent=root_obj,
        display_type="CIRCLE",
        size=0.40,
    )
    _add_ctrl_limits(
        ctrl_swivel,
        rot_limits_deg={"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (-180.0, 180.0)},
    )

    ctrl_prong = geo.create_ctrl_empty(
        "CTRL_Coil_Prong_Pivot",
        location=PRONG_PIVOT_XYZ,
        coll=coll,
        parent=ctrl_swivel,
        display_type="ARROWS",
        size=0.32,
    )
    # Reajustar posición local bajo ctrl_swivel para conservar punto mundial PRONG_PIVOT_XYZ
    _parent_to_ctrl_preserving_world(ctrl_prong, ctrl_swivel)
    ctrl_prong.location = (
        PRONG_PIVOT_XYZ[0],
        PRONG_PIVOT_XYZ[1],
        PRONG_PIVOT_XYZ[2] - SWIVEL_PIVOT_Z,
    )
    _add_ctrl_limits(
        ctrl_prong,
        rot_limits_deg={"x": (0.0, 0.0), "y": (-4.0, 4.0), "z": (0.0, 0.0)},
    )

    seg_cyl = 18 if is_cinema else 14
    seg_arc = 18 if is_cinema else 14
    seg_rad = 12 if is_cinema else 10

    # ==========================================================================
    # 1. GRILLETE MAESTRO DE 25 T Y HORQUILLA SUPERIOR (CTRL_Lift_Shackle)
    # ==========================================================================
    bm_shackle = bmesh.new()
    shackle_mats = [
        mats["safety_red"],        # 0 arco forjado 25t
        mats["structural_steel"],  # 1 orejetas clevis
        mats["chrome_rod"],        # 2 bulón rectificado Ø 68 mm
        mats["steel_304l"],        # 3 collarín y pasador de retención
    ]

    # Placa base de horquilla sobre el cabezal (Z = 2.080..2.104)
    geo.add_beveled_box(
        bm_shackle,
        (0.0, 0.0, 2.092),
        (0.220, 0.190, 0.024),
        bevel_width=0.004,
        bevel_segments=2,
        mat_idx=1,
    )
    # Doble orejeta vertical de horquilla (Y = ±0.068)
    lug_profile_xz = [
        (-0.088, 2.102),
        (0.088, 2.102),
        (0.072, 2.195),
        (0.038, 2.226),
        (-0.038, 2.226),
        (-0.072, 2.195),
    ]
    for sy_l in (-0.068, 0.068):
        _add_extruded_xz_polygon(
            bm_shackle,
            lug_profile_xz,
            sy_l - 0.016,
            sy_l + 0.016,
            bevel_width=0.003,
            mat_idx=1,
        )
        # Refuerzo anular alrededor del ojo del bulón
        geo.add_cylinder_between(
            bm_shackle,
            (0.0, sy_l - 0.020, SHACKLE_PIVOT_Z),
            (0.0, sy_l + 0.020, SHACKLE_PIVOT_Z),
            r0=0.062,
            segs=seg_cyl,
            bevel_caps=0.004,
            mat_idx=1,
        )

    # Bulón maestro Ø 68 mm + cabeza hexagonal + pasador
    geo.add_cylinder_between(
        bm_shackle,
        (0.0, -0.118, SHACKLE_PIVOT_Z),
        (0.0, 0.116, SHACKLE_PIVOT_Z),
        r0=0.034,
        segs=seg_cyl,
        bevel_caps=0.004,
        mat_idx=2,
    )
    geo.add_cylinder_between(
        bm_shackle,
        (0.0, -0.126, SHACKLE_PIVOT_Z),
        (0.0, -0.104, SHACKLE_PIVOT_Z),
        r0=0.050,
        segs=6,
        bevel_caps=0.003,
        mat_idx=3,
    )
    geo.add_cylinder_between(
        bm_shackle,
        (0.0, 0.104, SHACKLE_PIVOT_Z - 0.048),
        (0.0, 0.104, SHACKLE_PIVOT_Z + 0.048),
        r0=0.007,
        segs=10,
        bevel_caps=0.001,
        mat_idx=3,
    )

    # Ojos inferiores del grillete y arco tipo lira coronado en Z = 2.400 m exacto
    # bow_center_z = 2.215, bow_radius = 0.145, tube_radius = 0.040 -> crown = 2.400 m
    for sx_e in (-0.132, 0.132):
        geo.add_cylinder_between(
            bm_shackle,
            (sx_e, -0.042, SHACKLE_PIVOT_Z),
            (sx_e, 0.042, SHACKLE_PIVOT_Z),
            r0=0.056,
            segs=seg_cyl,
            bevel_caps=0.005,
            mat_idx=0,
        )
    # Nota: el arco tipo lira envuelve el ojo central (X=0, Z=2.160 -> 2.400 m)
    _add_omega_shackle_bow(
        bm_shackle,
        pin_z=SHACKLE_PIVOT_Z,
        bow_center_z=2.215,
        bow_radius=0.145,
        leg_half_x=0.132,
        tube_radius=0.040,
        segs_arc=seg_arc,
        segs_rad=seg_rad,
        mat_idx=0,
    )
    # Ojos de puente inferiores sobre las patas del arco hacia el bulón
    for sx_leg in (-0.132, 0.132):
        geo.add_cylinder_between(
            bm_shackle,
            (sx_leg, 0.0, SHACKLE_PIVOT_Z),
            (0.0, 0.0, SHACKLE_PIVOT_Z),
            r0=0.038,
            segs=seg_rad,
            bevel_caps=0.004,
            mat_idx=0,
        )

    obj_shackle = geo.finish_bmesh_to_object(
        "MCH_02_Master_Lift_Shackle",
        bm_shackle,
        shackle_mats,
        coll,
        parent=ctrl_shackle,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )
    _parent_to_ctrl_preserving_world(obj_shackle, ctrl_shackle)

    # ==========================================================================
    # 2. CABEZAL GIRATORIO DE EMPUJE AXIAL (CTRL_CHook_Swivel)
    # ==========================================================================
    bm_swivel = bmesh.new()
    swivel_mats = [
        mats["cast_iron"],         # 0 cuerpo rodamiento axial
        mats["structural_steel"],  # 1 brida base soldada
        mats["steel_304l"],        # 2 pernería brida
        mats["brass"],             # 3 engrasadores zerk
        mats["chrome_rod"],        # 4 pasador de indexación
        mats["safety_red"],        # 5 pomo bloqueador
    ]

    # Placa base octogonal/biselada soldada sobre el lomo de la viga (Z = 1.940..1.964)
    geo.add_beveled_box(
        bm_swivel,
        (0.0, 0.0, 1.952),
        (0.340, 0.340, 0.024),
        bevel_width=0.006,
        bevel_segments=2,
        mat_idx=1,
    )
    for bx in (-0.135, 0.135):
        for by in (-0.135, 0.135):
            geo.add_hex_bolt(
                bm_swivel,
                (bx, by, 1.964),
                normal=(0, 0, 1),
                bolt_radius=0.013,
                head_height=0.012,
                with_washer=True,
                mat_idx=2,
            )

    # Cuerpo cilíndrico escalonado del rodamiento de empuje (Z = 1.964..2.060)
    geo.add_cylinder_between(
        bm_swivel,
        (0.0, 0.0, 1.964),
        (0.0, 0.0, 2.020),
        r0=0.145,
        r1=0.140,
        segs=seg_cyl,
        bevel_caps=0.004,
        mat_idx=0,
    )
    geo.add_cylinder_between(
        bm_swivel,
        (0.0, 0.0, 2.020),
        (0.0, 0.0, 2.062),
        r0=0.122,
        r1=0.116,
        segs=seg_cyl,
        bevel_caps=0.004,
        mat_idx=0,
    )
    # Brida anular empernada superior (Z = 2.062..2.082)
    geo.add_flanged_bolt_ring(
        bm_swivel,
        center=(0.0, 0.0, 2.072),
        normal=(0.0, 0.0, 1.0),
        flange_od=0.236,
        flange_id=0.080,
        flange_thick=0.020,
        pcd=0.190,
        bolt_count=6,
        bolt_radius=0.009,
        add_nuts=False,
        segs_ring=seg_cyl,
        mat_flange_idx=1,
        mat_bolt_idx=2,
    )
    # Engrasadores radiales de latón (brass zerks)
    for ang_deg in (45.0, -45.0, 135.0):
        ang = math.radians(ang_deg)
        ca, sa = math.cos(ang), math.sin(ang)
        geo.add_cylinder_between(
            bm_swivel,
            (0.138 * ca, 0.138 * sa, 1.994),
            (0.168 * ca, 0.168 * sa, 1.994),
            r0=0.009,
            r1=0.006,
            segs=8,
            bevel_caps=0.001,
            mat_idx=3,
        )
    # Pasador lateral de indexación y bloqueo 0°/90° con pomo rojo
    geo.add_cylinder_between(
        bm_swivel,
        (0.0, -0.136, 2.038),
        (0.0, -0.195, 2.038),
        r0=0.014,
        segs=12,
        bevel_caps=0.002,
        mat_idx=4,
    )
    geo.add_cylinder_between(
        bm_swivel,
        (0.0, -0.192, 2.038),
        (0.0, -0.222, 2.038),
        r0=0.022,
        segs=14,
        bevel_caps=0.004,
        mat_idx=5,
    )

    obj_swivel = geo.finish_bmesh_to_object(
        "MCH_02_Thrust_Swivel_Housing",
        bm_swivel,
        swivel_mats,
        coll,
        parent=ctrl_swivel,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )
    _parent_to_ctrl_preserving_world(obj_swivel, ctrl_swivel)

    # ==========================================================================
    # 3. BASTIDOR EN C DE VIGA CAJÓN SOLDADA (CTRL_CHook_Swivel)
    # ==========================================================================
    bm_cframe = bmesh.new()
    cframe_mats = [
        mats["caution_yellow"],    # 0 viga cajón principal
        mats["structural_steel"],  # 1 rigidizadores, cartelas y marcos
        mats["foam_dark"],         # 2 tope elastomérico inferior del brazo
        mats["steel_304l"],        # 3 asideros 304L y pernería
        mats["hazard_stripes"],    # 4 franjas de peligro
        mats["wll_plate"],         # 5 placa WLL 25T
        mats["safety_sign"],       # 6 placa seguridad
    ]

    # A) Brazo horizontal superior de doble alma (X = -0.820..+0.520, Z = 1.540..1.940)
    # Platabanda superior e inferior (Y = ±0.180)
    geo.add_beveled_box(
        bm_cframe,
        (-0.180, 0.0, 1.9225),
        (1.280, 0.360, 0.035),
        bevel_width=0.005,
        bevel_segments=2,
        mat_idx=0,
    )
    geo.add_beveled_box(
        bm_cframe,
        (-0.160, 0.0, 1.5575),
        (1.320, 0.360, 0.035),
        bevel_width=0.005,
        bevel_segments=2,
        mat_idx=0,
    )
    # Núcleo central rebajado (Y = ±0.132) creando bolsillo estructural lateral de 48 mm
    geo.add_beveled_box(
        bm_cframe,
        (-0.170, 0.0, 1.740),
        (1.260, 0.264, 0.334),
        bevel_width=0.004,
        bevel_segments=1,
        mat_idx=0,
    )
    # Puntera delantera achaflanada del brazo superior (X = +0.440..+0.520)
    nose_upper_xz = [
        (0.440, 1.540),
        (0.500, 1.540),
        (0.520, 1.600),
        (0.520, 1.855),
        (0.455, 1.940),
        (0.440, 1.940),
    ]
    _add_extruded_xz_polygon(
        bm_cframe, nose_upper_xz, -0.176, 0.176, bevel_width=0.004, mat_idx=0
    )
    # Banda de peligro en la puntera del brazo superior
    geo.add_beveled_box(
        bm_cframe,
        (0.506, 0.0, 1.728),
        (0.028, 0.336, 0.210),
        bevel_width=0.003,
        bevel_segments=1,
        mat_idx=4,
    )

    # Tope inferior elastomérico del brazo superior -> Z_underside = 1.520 m EXACTO
    geo.add_beveled_box(
        bm_cframe,
        (-0.040, 0.0, 1.530),
        (0.900, 0.280, 0.020),
        bevel_width=0.003,
        bevel_segments=1,
        mat_idx=2,
    )

    # B) Columna vertical cajón (X = -0.820..-0.540, Z = 0.360..1.905)
    # Ala frontal (-0.575..-0.540) y ala trasera (-0.820..-0.785)
    geo.add_beveled_box(
        bm_cframe,
        (-0.5575, 0.0, 1.070),
        (0.035, 0.360, 1.420),
        bevel_width=0.005,
        bevel_segments=2,
        mat_idx=0,
    )
    geo.add_beveled_box(
        bm_cframe,
        (-0.8025, 0.0, 1.1325),
        (0.035, 0.360, 1.545),
        bevel_width=0.005,
        bevel_segments=2,
        mat_idx=0,
    )
    # Alma central rebajada de la columna (Y = ±0.132)
    geo.add_beveled_box(
        bm_cframe,
        (-0.680, 0.0, 1.1325),
        (0.212, 0.264, 1.545),
        bevel_width=0.004,
        bevel_segments=1,
        mat_idx=0,
    )

    # C) Cartelas en inglete a 45° (garganta superior, talón inferior y rodilla trasera)
    gusset_upper_throat = [
        (-0.542, 1.320),
        (-0.320, 1.542),
        (-0.542, 1.542),
    ]
    for sy_g in (-0.140, 0.140):
        _add_extruded_xz_polygon(
            bm_cframe,
            gusset_upper_throat,
            sy_g - 0.012,
            sy_g + 0.012,
            bevel_width=0.002,
            mat_idx=1,
        )
    # Refuerzo central del inglete superior
    _add_extruded_xz_polygon(
        bm_cframe,
        [(-0.542, 1.345), (-0.345, 1.542), (-0.542, 1.542)],
        -0.115,
        0.115,
        bevel_width=0.003,
        mat_idx=0,
    )
    # Cartelas inferiores en talón (X = -0.542..-0.390, Z = 0.380..0.520)
    gusset_heel = [
        (-0.542, 0.380),
        (-0.390, 0.380),
        (-0.542, 0.520),
    ]
    for sy_g in (-0.145, 0.145):
        _add_extruded_xz_polygon(
            bm_cframe,
            gusset_heel,
            sy_g - 0.011,
            sy_g + 0.011,
            bevel_width=0.002,
            mat_idx=1,
        )

    # D) 14 pares de nervios rigidizadores transversales exteriores (bolsillos cajón)
    for rx in (-0.680, -0.440, -0.200, 0.040, 0.280):
        for sy_s in (-0.154, 0.154):
            geo.add_beveled_box(
                bm_cframe,
                (rx, sy_s, 1.740),
                (0.024, 0.042, 0.326),
                bevel_width=0.002,
                bevel_segments=1,
                mat_idx=1,
            )
    for rz in (0.720, 0.960, 1.200, 1.440):
        for sy_s in (-0.154, 0.154):
            geo.add_beveled_box(
                bm_cframe,
                (-0.680, sy_s, rz),
                (0.208, 0.042, 0.024),
                bevel_width=0.002,
                bevel_segments=1,
                mat_idx=1,
            )

    # E) Orejetas guía superiores de puntera (para centrado visual bajo grúa)
    for sy_e in (-0.135, 0.135):
        geo.add_beveled_box(
            bm_cframe,
            (0.415, sy_e, 1.958),
            (0.075, 0.022, 0.042),
            bevel_width=0.003,
            bevel_segments=1,
            mat_idx=1,
        )

    # F) Asideros tubulares ergonómicos 304L en ambos lados de la columna (escala humana)
    for sy_sign in (-1.0, 1.0):
        _add_grab_handle(
            bm_cframe,
            x_mount=-0.725,
            y_sign=sy_sign,
            y_wall=0.180,
            z_bot=0.980,
            z_top=1.340,
            standoff=0.056,
            tube_r=0.016,
            segs=12 if is_cinema else 8,
            mat_tube_idx=3,
            mat_bracket_idx=1,
            mat_bolt_idx=3,
        )

    # G) Placas atornilladas WLL 25T y advertencia de seguridad con marco biselado y franjas grabadas
    placard_specs = [
        (-0.560, 1.740, 0.240, 0.145, 5, 1),  # WLL 25T brazo superior
        (-0.080, 1.740, 0.210, 0.140, 6, 4),  # Seguridad pinch-point brazo superior
        (-0.635, 0.840, 0.155, 0.115, 5, 1),  # WLL 25T en columna (visible en macro)
    ]
    for px, pz, pw, ph, p_mat, hdr_mat in placard_specs:
        for sy_sign in (-1.0, 1.0):
            y_plate = sy_sign * 0.138
            # Marco exterior oscuro de respaldo
            geo.add_beveled_box(
                bm_cframe,
                (px, y_plate, pz),
                (pw + 0.014, 0.008, ph + 0.014),
                bevel_width=0.0015,
                bevel_segments=1,
                mat_idx=1,
            )
            # Placa principal
            geo.add_beveled_box(
                bm_cframe,
                (px, y_plate + sy_sign * 0.004, pz),
                (pw, 0.006, ph),
                bevel_width=0.001,
                bevel_segments=1,
                mat_idx=p_mat,
            )
            # Franja superior de cabecera y líneas grabadas de datos
            geo.add_beveled_box(
                bm_cframe,
                (px, y_plate + sy_sign * 0.007, pz + 0.34 * ph),
                (pw * 0.88, 0.003, ph * 0.18),
                bevel_width=0.0,
                mat_idx=hdr_mat,
            )
            for r_off in (0.08 * ph, -0.10 * ph, -0.28 * ph):
                geo.add_beveled_box(
                    bm_cframe,
                    (px, y_plate + sy_sign * 0.007, pz + r_off),
                    (pw * 0.76, 0.0025, ph * 0.08),
                    bevel_width=0.0,
                    mat_idx=1,
                )
            for bx in (-0.43 * pw, 0.43 * pw):
                for bz in (-0.40 * ph, 0.40 * ph):
                    geo.add_cylinder_between(
                        bm_cframe,
                        (px + bx, y_plate + sy_sign * 0.005, pz + bz),
                        (px + bx, y_plate + sy_sign * 0.010, pz + bz),
                        r0=0.005,
                        segs=6,
                        bevel_caps=0.0,
                        mat_idx=3,
                    )

    obj_cframe = geo.finish_bmesh_to_object(
        "MCH_02_BoxGirder_CFrame_Spine",
        bm_cframe,
        cframe_mats,
        coll,
        parent=ctrl_swivel,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )
    _parent_to_ctrl_preserving_world(obj_cframe, ctrl_swivel)

    # ==========================================================================
    # 4. CONTRAPESO LAMINADO Y CABALLETE INTEGRADO (CTRL_CHook_Swivel)
    # ==========================================================================
    bm_cw = bmesh.new()
    cw_mats = [
        mats["spacex_slate"],      # 0 cuna contrapeso y patas estacionamiento
        mats["cast_iron"],         # 1 pila 7 placas de lastre
        mats["structural_steel"],  # 2 cartelas y traviesas C
        mats["steel_304l"],        # 3 tirantes M24 y pernos de anclaje
        mats["hazard_stripes"],    # 4 parachoques traseros y zapatas
        mats["foam_dark"],         # 5 almohadillas de suelo Z = 0.000 m
    ]

    # Cuna estructural soldada al dorso de la columna (X = -0.860..-0.820)
    geo.add_beveled_box(
        bm_cw,
        (-0.840, 0.0, 0.940),
        (0.042, 0.530, 1.240),
        bevel_width=0.005,
        bevel_segments=2,
        mat_idx=0,
    )
    # Bandeja inferior y sombrerete superior del contrapeso
    geo.add_beveled_box(
        bm_cw,
        (-0.990, 0.0, 0.355),
        (0.320, 0.540, 0.044),
        bevel_width=0.005,
        bevel_segments=2,
        mat_idx=0,
    )
    geo.add_beveled_box(
        bm_cw,
        (-0.990, 0.0, 1.545),
        (0.320, 0.540, 0.036),
        bevel_width=0.005,
        bevel_segments=2,
        mat_idx=0,
    )
    # Pila de 7 placas macizas laminadas de fundición (X = -1.135..-0.860, Z = 0.38..1.52)
    num_slabs = 7
    z_slab0 = 0.380
    z_slab_tot = 1.140
    pitch = z_slab_tot / num_slabs
    slab_h = pitch - 0.006
    for idx in range(num_slabs):
        zc = z_slab0 + (idx + 0.5) * pitch
        geo.add_beveled_box(
            bm_cw,
            (-0.996, 0.0, zc),
            (0.272, 0.500, slab_h),
            bevel_width=0.004,
            bevel_segments=1,
            mat_idx=1,
        )

    # 6 tirantes pasantes M24 con tuercas en el frente/dorso del contrapeso
    for sy_tie in (-0.195, 0.0, 0.195):
        for sz_tie in (0.580, 1.320):
            geo.add_cylinder_between(
                bm_cw,
                (-1.142, sy_tie, sz_tie),
                (-0.816, sy_tie, sz_tie),
                r0=0.012,
                segs=8,
                bevel_caps=0.0,
                mat_idx=3,
            )
            geo.add_hex_bolt(
                bm_cw,
                (-1.132, sy_tie, sz_tie),
                normal=(-1.0, 0.0, 0.0),
                bolt_radius=0.018,
                head_height=0.014,
                with_washer=True,
                mat_idx=3,
            )

    # Topes traseros en X_MIN = -1.150 m EXACTO
    for sy_b in (-0.215, 0.215):
        geo.add_beveled_box(
            bm_cw,
            (-1.136, sy_b, 0.940),
            (0.028, 0.075, 0.960),
            bevel_width=0.004,
            bevel_segments=1,
            mat_idx=4,
        )
        geo.add_beveled_box(
            bm_cw,
            (-1.144, sy_b, 0.480),
            (0.012, 0.068, 0.140),
            bevel_width=0.002,
            bevel_segments=1,
            mat_idx=5,
        )

    # Caballete integrado de estacionamiento en taller (patas abiertas Y = ±0.400, Z = 0.000 m)
    # Zapatas en las 4 esquinas: X in {-1.04, -0.36}, Y = ±0.335 (borde ext = ±0.400 m EXACTO)
    foot_coords = [
        (-1.040, -0.335, -0.890, -0.210, 0.355),
        (-1.040, 0.335, -0.890, 0.210, 0.355),
        (-0.360, -0.335, -0.575, -0.155, 0.375),
        (-0.360, 0.335, -0.575, 0.155, 0.375),
    ]
    for fx, fy, tx, ty, tz in foot_coords:
        # Pata tubular RHS inclinada
        geo.add_structural_beam(
            bm_cw,
            (fx, fy, 0.040),
            (tx, ty, tz),
            profile="RHS",
            height=0.095,
            width=0.085,
            web_t=0.009,
            bevel_width=0.0,
            mat_idx=0,
        )
        # Almohadilla elastomérica apoyada exactamente en Z = 0.000..0.020 m
        geo.add_beveled_box(
            bm_cw,
            (fx, fy, 0.010),
            (0.180, 0.130, 0.020),
            bevel_width=0.003,
            bevel_segments=1,
            mat_idx=5,
        )
        # Placa base metálica atornillada (Z = 0.020..0.044)
        geo.add_beveled_box(
            bm_cw,
            (fx, fy, 0.032),
            (0.174, 0.124, 0.024),
            bevel_width=0.003,
            bevel_segments=1,
            mat_idx=2,
        )
        for bx in (-0.062, 0.062):
            geo.add_cylinder_between(
                bm_cw,
                (fx + bx, fy + (0.042 if fy > 0 else -0.042), 0.044),
                (fx + bx, fy + (0.042 if fy > 0 else -0.042), 0.054),
                r0=0.009,
                segs=6,
                bevel_caps=0.0,
                mat_idx=3,
            )

    # Patines longitudinales laterales RHS uniendo patas delanteras y traseras en cada costado
    for sy_s in (-0.335, 0.335):
        geo.add_structural_beam(
            bm_cw,
            (-1.040, sy_s, 0.085),
            (-0.360, sy_s, 0.085),
            profile="RHS",
            height=0.085,
            width=0.085,
            web_t=0.008,
            bevel_width=0.0,
            mat_idx=0,
        )
        # Topes laterales con franjas de peligro exactas en Y = ±0.400 m
        geo.add_beveled_box(
            bm_cw,
            (-0.725, sy_s + (0.049 if sy_s > 0 else -0.049), 0.085),
            (0.280, 0.032, 0.072),
            bevel_width=0.003,
            bevel_segments=1,
            mat_idx=4,
        )

    # Traviesas transversales en perfil C uniendo ambos patines sin invadir paso del brazo
    for rx_c in (-1.010, -0.725, -0.440):
        geo.add_structural_beam(
            bm_cw,
            (rx_c, -0.310, 0.125),
            (rx_c, 0.310, 0.125),
            profile="C",
            height=0.090,
            width=0.055,
            web_t=0.008,
            flange_t=0.010,
            bevel_width=0.0015,
            mat_idx=2,
        )

    obj_cw = geo.finish_bmesh_to_object(
        "MCH_02_Counterweight_And_ParkingStand",
        bm_cw,
        cw_mats,
        coll,
        parent=ctrl_swivel,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )
    _parent_to_ctrl_preserving_world(obj_cw, ctrl_swivel)

    # ==========================================================================
    # 5. BRAZO DE CARGA Y PATINES PROTECTORES UHMW-PE (CTRL_Coil_Prong_Pivot)
    # ==========================================================================
    bm_prong = bmesh.new()
    prong_mats = [
        mats["caution_yellow"],    # 0 cuerpo forjado del brazo
        mats["spacex_slate"],      # 1 placas de talón
        mats["chrome_rod"],        # 2 bulón articulado Ø 90 mm
        mats["uhmw_blue"],         # 3 cuna curva y tope vertical UHMW-PE
        mats["foam_dark"],         # 4 base elastomérica del tope vertical
        mats["steel_304l"],        # 5 puntera inoxidable y pernos laterales
        mats["hazard_stripes"],    # 6 anillo de señalización en punta
        mats["structural_steel"],  # 7 marco retenedor del tope vertical
    ]

    # A) Placas laterales de talón y bulón Ø 90 mm en (-0.520, 0.0, 0.560)
    for sy_c in (-0.152, 0.152):
        geo.add_beveled_box(
            bm_prong,
            (-0.560, sy_c, 0.545),
            (0.320, 0.026, 0.320),
            bevel_width=0.005,
            bevel_segments=2,
            mat_idx=1,
        )
        for bx in (-0.675, -0.455):
            for bz in (0.430, 0.655):
                geo.add_hex_bolt(
                    bm_prong,
                    (bx, sy_c + (0.013 if sy_c > 0 else -0.013), bz),
                    normal=(0.0, 1.0 if sy_c > 0 else -1.0, 0.0),
                    bolt_radius=0.011,
                    head_height=0.010,
                    with_washer=True,
                    mat_idx=5,
                )
    geo.add_cylinder_between(
        bm_prong,
        (-0.520, -0.194, 0.560),
        (-0.520, 0.194, 0.560),
        r0=0.045,
        segs=seg_cyl,
        bevel_caps=0.004,
        mat_idx=2,
    )

    # B) Viga principal del brazo de izado (X = -0.520..+1.300, Y = ±0.120, Z = 0.380..0.700)
    geo.add_beveled_box(
        bm_prong,
        (0.390, 0.0, 0.540),
        (1.820, 0.240, 0.320),
        bevel_width=0.008,
        bevel_segments=2,
        mat_idx=0,
    )
    # Nervios longitudinales inferiores de refuerzo a flexión
    for sy_rib in (-0.114, 0.114):
        geo.add_beveled_box(
            bm_prong,
            (0.360, sy_rib, 0.425),
            (1.700, 0.024, 0.056),
            bevel_width=0.003,
            bevel_segments=1,
            mat_idx=0,
        )

    # Anillo de señalización hazard en la transición hacia la punta (X = +1.230..+1.300)
    geo.add_beveled_box(
        bm_prong,
        (1.265, 0.0, 0.540),
        (0.068, 0.246, 0.312),
        bevel_width=0.004,
        bevel_segments=1,
        mat_idx=6,
    )

    # Puntera cónica guía forjada (X = +1.300..+1.410) + capuchón 304L (X = +1.410..+1.450 EXACTO)
    ring_nose_0 = [
        (1.298, -0.118, 0.410),
        (1.298, -0.088, 0.382),
        (1.298, 0.088, 0.382),
        (1.298, 0.118, 0.410),
        (1.298, 0.118, 0.672),
        (1.298, 0.088, 0.698),
        (1.298, -0.088, 0.698),
        (1.298, -0.118, 0.672),
    ]
    ring_nose_1 = [
        (1.410, -0.072, 0.455),
        (1.410, -0.048, 0.435),
        (1.410, 0.048, 0.435),
        (1.410, 0.072, 0.455),
        (1.410, 0.072, 0.605),
        (1.410, 0.048, 0.625),
        (1.410, -0.048, 0.625),
        (1.410, -0.072, 0.605),
    ]
    ring_nose_2 = [
        (1.450, -0.040, 0.482),
        (1.450, -0.025, 0.470),
        (1.450, 0.025, 0.470),
        (1.450, 0.040, 0.482),
        (1.450, 0.040, 0.568),
        (1.450, 0.025, 0.580),
        (1.450, -0.025, 0.580),
        (1.450, -0.040, 0.568),
    ]
    _add_lofted_taper_section(bm_prong, ring_nose_0, ring_nose_1, mat_idx=0)
    _add_lofted_taper_section(bm_prong, ring_nose_1, ring_nose_2, mat_idx=5)

    # C) Cuna superior curva de desgaste UHMW-PE azul (R = 0.305 m, corona Z = 0.735 m)
    # 4 segmentos modulares reemplazables en X in [-0.460, +1.290] con pernos laterales
    r_saddle = 0.305
    z_saddle_c = PRONG_TOP_Z - r_saddle  # 0.430 m -> corona exacta en Z = 0.735 m
    n_arc_pts = 8
    saddle_profile_yz: List[Tuple[float, float]] = [
        (-0.128, 0.668),
        (0.128, 0.668),
        (0.128, 0.706),
    ]
    for i in range(n_arc_pts + 1):
        yy = 0.120 - 0.240 * (i / n_arc_pts)
        zz = z_saddle_c + math.sqrt(max(1e-6, r_saddle * r_saddle - yy * yy))
        saddle_profile_yz.append((yy, zz))
    saddle_profile_yz.append((-0.128, 0.706))

    saddle_spans = [
        (-0.460, -0.030),
        (-0.018, 0.412),
        (0.424, 0.854),
        (0.866, 1.292),
    ]
    for sx0, sx1 in saddle_spans:
        _add_extruded_yz_polygon(
            bm_prong, saddle_profile_yz, sx0, sx1, bevel_width=0.002, mat_idx=3
        )
        # 4 pernos laterales M16 por segmento (2 por costado)
        for bx in (sx0 + 0.085, sx1 - 0.085):
            for sy_sign in (-1.0, 1.0):
                geo.add_cylinder_between(
                    bm_prong,
                    (bx, sy_sign * 0.128, 0.684),
                    (bx, sy_sign * 0.136, 0.684),
                    r0=0.0085,
                    segs=6,
                    bevel_caps=0.0,
                    mat_idx=5,
                )

    # Labio retenedor de puntera delante de la cuna UHMW-PE (X = 1.292..1.318)
    geo.add_beveled_box(
        bm_prong,
        (1.305, 0.0, 0.712),
        (0.026, 0.220, 0.032),
        bevel_width=0.003,
        bevel_segments=1,
        mat_idx=5,
    )

    # D) Escudo tope vertical amortiguado contra el respaldo (cara frontal X = -0.490 m EXACTO)
    # Respaldo metálico + base elastomérica (-0.540..-0.518) + placa frontal UHMW-PE (-0.518..-0.490)
    geo.add_beveled_box(
        bm_prong,
        (-0.530, 0.0, 1.040),
        (0.022, 0.340, 0.620),
        bevel_width=0.004,
        bevel_segments=1,
        mat_idx=7,
    )
    geo.add_beveled_box(
        bm_prong,
        (-0.516, 0.0, 1.040),
        (0.018, 0.310, 0.580),
        bevel_width=0.003,
        bevel_segments=1,
        mat_idx=4,
    )
    geo.add_beveled_box(
        bm_prong,
        (-0.501, 0.0, 1.040),
        (0.022, 0.300, 0.570),
        bevel_width=0.004,
        bevel_segments=1,
        mat_idx=3,
    )
    for sy_b in (-0.158, 0.158):
        for bz in (0.810, 0.960, 1.120, 1.270):
            geo.add_cylinder_between(
                bm_prong,
                (-0.519, sy_b, bz),
                (-0.510, sy_b, bz),
                r0=0.009,
                segs=6,
                bevel_caps=0.0,
                mat_idx=5,
            )

    obj_prong = geo.finish_bmesh_to_object(
        "MCH_02_Lifting_Prong_And_WearPads",
        bm_prong,
        prong_mats,
        coll,
        parent=ctrl_prong,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )
    _parent_to_ctrl_preserving_world(obj_prong, ctrl_prong)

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
        _, root_b = build_asset(profile="CINEMA")
        blend_path.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
        blend_path.with_suffix(".blend1").unlink(missing_ok=True)
        b_bounds = geo.compute_hierarchy_bounds(root_b)
        print(
            f"[{ASSET_ID}] Saved Perfil B: {blend_path} | "
            f"bbox={tuple(round(x, 4) for x in b_bounds['size'])}"
        )

    if args.profile in ("WEBGL", "BOTH"):
        _, root_a = build_asset(profile="WEBGL")
        _export_glb(glb_path)
        a_bounds = geo.compute_hierarchy_bounds(root_a)
        print(
            f"[{ASSET_ID}] Exported Perfil A: {glb_path} | "
            f"bbox={tuple(round(x, 4) for x in a_bounds['size'])}"
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())
