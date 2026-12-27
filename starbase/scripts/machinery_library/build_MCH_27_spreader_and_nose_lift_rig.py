#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_27_spreader_and_nose_lift_rig.py
==========================================
Generador paramétrico 100 % original en Python/BMesh (Blender 5.1.2) para:
  MCH_27_spreader_and_nose_lift_rig — Conjunto Dual de Balancín Separador de
  Propulsor (Booster Spreader Upgrade, 10.20 m) y Adaptador de Izado de Ojiva
  (Ship Nosecone Lift Adapter, Ø 9.16 m, 8 zapatas UHMW-PE + collarín Ø 2.20 m).

Perfiles soportados (--profile CINEMA|WEBGL|BOTH, por defecto BOTH):
  - CINEMA (Perfil B): Blender/starbase/machinery_library/W5_raptor_gruas/MCH_27_spreader_and_nose_lift_rig.blend
  - WEBGL  (Perfil A): web_simulador/models/starbase/machinery/MCH_27_spreader_and_nose_lift_rig.glb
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

ASSET_ID = "MCH_27_spreader_and_nose_lift_rig"
FAMILY = "W5"

# ==============================================================================
# COTAS CANÓNICAS (10.20 x 10.33 x 4.50 m, base Z = 0.000 m, origen (0,0,0))
# ==============================================================================
HALF_SPAN_X = 5.100
HALF_DEPTH_Y = 5.100
HEIGHT_Z = 4.500

# Subconjunto 1: Booster Spreader Adapter (zona frontal Y = -4.745 m)
BOOSTER_Y = -4.745
BOOSTER_BEAM_Z = 0.860
BOOSTER_TUBE_R = 0.270  # Ø 0.54 m
BOOSTER_LUG_X = 4.850
BOOSTER_LOWER_PIN_Z = 0.495
TRESTLE_X = 3.600
TRESTLE_Y_MIN = -5.100
TRESTLE_Y_MAX = -4.430

# Subconjunto 2: Ship Nosecone Lift Adapter (zona posterior Y_c = +0.430 m, claro > 4.500 m)
NOSE_CX = 0.000
NOSE_CY = 0.430  # 0.430 - 4.785 = -4.355 m (45 mm libre a bridas Booster -4.400 m); max Y = +5.215 m
NOSE_RING_R_IN = 4.580
NOSE_RING_R_OUT = 4.760
NOSE_RING_Z0 = 0.450
NOSE_RING_Z1 = 0.850
R_VEHICLE = 4.500
GUIDE_R_IN = 1.060
GUIDE_R_OUT = 1.180
GUIDE_Z0 = 2.020
GUIDE_Z1 = 2.220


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
    loc_limits: Dict[str, Tuple[float, float]] | None = None,
    rot_limits_deg: Dict[str, Tuple[float, float]] | None = None,
) -> None:
    if loc_limits:
        con = ctrl_obj.constraints.new(type="LIMIT_LOCATION")
        con.owner_space = "LOCAL"
        con.use_transform_limit = True
        for ax, (lo, hi) in loc_limits.items():
            setattr(con, f"use_min_{ax}", True)
            setattr(con, f"use_max_{ax}", True)
            setattr(con, f"min_{ax}", float(lo))
            setattr(con, f"max_{ax}", float(hi))
    if rot_limits_deg:
        con = ctrl_obj.constraints.new(type="LIMIT_ROTATION")
        con.owner_space = "LOCAL"
        con.use_transform_limit = True
        for ax, (lo, hi) in rot_limits_deg.items():
            setattr(con, f"use_limit_{ax}", True)
            setattr(con, f"min_{ax}", math.radians(float(lo)))
            setattr(con, f"max_{ax}", math.radians(float(hi)))


def _create_rest_ctrl_pair(
    ctrl_name: str,
    pivot_world: Tuple[float, float, float],
    coll: bpy.types.Collection,
    parent: bpy.types.Object,
    display_type: str = "ARROWS",
    size: float = 0.40,
    loc_limits: Dict[str, Tuple[float, float]] | None = None,
    rot_limits_deg: Dict[str, Tuple[float, float]] | None = None,
) -> bpy.types.Object:
    """Crea un par REST_<CTRL> en el pivote y <CTRL> en (0,0,0) local sin recorte en reposo."""
    rest_obj = geo.create_ctrl_empty(
        f"REST_{ctrl_name}",
        location=pivot_world,
        coll=coll,
        parent=parent,
        display_type="PLAIN_AXES",
        size=0.14,
    )
    ctrl_obj = geo.create_ctrl_empty(
        ctrl_name,
        location=(0.0, 0.0, 0.0),
        coll=coll,
        parent=rest_obj,
        display_type=display_type,
        size=size,
    )
    _add_ctrl_limits(ctrl_obj, loc_limits=loc_limits, rot_limits_deg=rot_limits_deg)
    return ctrl_obj


def _build_swept_tube(
    bm: bmesh.types.BMesh,
    points: Sequence[Vector],
    rx: float,
    ry: float | None = None,
    segs_rad: int = 12,
    closed_loop: bool = False,
    mat_idx: int = 0,
    ref_normal: Vector | None = None,
) -> List[bmesh.types.BMFace]:
    """Barre una sección circular o elíptica cerrada a lo largo de `points`."""
    pts = [Vector(p) for p in points]
    n_pts = len(pts)
    if n_pts < 2 or (closed_loop and n_pts < 3):
        return []
    r_y = rx if ry is None else float(ry)
    n_rad = max(6, int(segs_rad))

    tangents: List[Vector] = []
    for i in range(n_pts):
        if closed_loop:
            t = pts[(i + 1) % n_pts] - pts[(i - 1) % n_pts]
        elif i == 0:
            t = pts[1] - pts[0]
        elif i == n_pts - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
        if t.length < 1e-8:
            t = Vector((0.0, 0.0, 1.0))
        else:
            t.normalize()
        tangents.append(t)

    # Marco paralelo (Bishop) para evitar torsión en curvas 3D
    t0 = tangents[0]
    if ref_normal is not None and ref_normal.length > 1e-6:
        u0 = ref_normal - t0 * ref_normal.dot(t0)
    else:
        up = Vector((1.0, 0.0, 0.0)) if abs(t0.z) > 0.90 else Vector((0.0, 0.0, 1.0))
        u0 = up.cross(t0)
    if u0.length < 1e-6:
        u0 = Vector((0.0, 1.0, 0.0)).cross(t0)
    u0.normalize()
    v0 = t0.cross(u0).normalized()

    frames: List[Tuple[Vector, Vector]] = [(u0, v0)]
    for i in range(1, n_pts):
        prev_t = tangents[i - 1]
        cur_t = tangents[i]
        q = prev_t.rotation_difference(cur_t)
        ui = (q @ frames[-1][0]).normalized()
        vi = cur_t.cross(ui).normalized()
        ui = vi.cross(cur_t).normalized()
        frames.append((ui, vi))

    rings: List[List[bmesh.types.BMVert]] = []
    for i in range(n_pts):
        p = pts[i]
        ui, vi = frames[i]
        ring: List[bmesh.types.BMVert] = []
        for k in range(n_rad):
            ang = (2.0 * math.pi * k) / n_rad
            ca, sa = math.cos(ang), math.sin(ang)
            ring.append(bm.verts.new(p + ui * (rx * ca) + vi * (r_y * sa)))
        rings.append(ring)

    faces: List[bmesh.types.BMFace] = []
    seg_count = n_pts if closed_loop else n_pts - 1
    for i in range(seg_count):
        r0 = rings[i]
        r1 = rings[(i + 1) % n_pts]
        for k in range(n_rad):
            nk = (k + 1) % n_rad
            faces.append(bm.faces.new((r0[k], r0[nk], r1[nk], r1[k])))

    if not closed_loop:
        faces.append(bm.faces.new(list(reversed(rings[0]))))
        faces.append(bm.faces.new(rings[-1]))

    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True
    return faces


def _add_forged_bow_shackle(
    bm: bmesh.types.BMesh,
    pin_center: Tuple[float, float, float],
    pin_axis: str,
    bow_dir: Tuple[float, float, float],
    bow_radius: float,
    body_radius: float,
    pin_radius: float,
    jaw_span: float,
    segs_arc: int,
    segs_rad: int,
    mat_bow_idx: int,
    mat_pin_idx: int,
    mat_cotter_idx: int,
) -> None:
    """Construye un grillete lira forjado estanco con bulón y chaveta de seguridad."""
    pc = Vector(pin_center)
    bdir = Vector(bow_dir).normalized()
    if pin_axis.upper() == "X":
        p_ax = Vector((1.0, 0.0, 0.0))
    elif pin_axis.upper() == "Y":
        p_ax = Vector((0.0, 1.0, 0.0))
    else:
        p_ax = Vector((0.0, 0.0, 1.0))

    # Asegurar ortogonalidad entre eje de bulón y dirección del arco
    p_ax = (p_ax - bdir * p_ax.dot(bdir)).normalized()
    w_ax = p_ax.cross(bdir).normalized()  # plano del arco: (w_ax, bdir)

    half_jaw = 0.5 * jaw_span
    eye_r = body_radius * 1.65
    eye_thick = body_radius * 1.15
    pts: List[Vector] = []

    # Tramo recto izquierdo desde ojo hasta hombro
    pts.append(pc - p_ax * half_jaw + bdir * (eye_r * 0.25))
    pts.append(pc - p_ax * (half_jaw * 1.04) + bdir * (bow_radius * 0.62))
    # Arco superior omega
    for k in range(segs_arc + 1):
        ang = math.pi * (k / segs_arc)  # 0..pi
        # De -p_ax a +p_ax pasando por +bdir
        x_lat = -math.cos(ang) * bow_radius
        z_bow = bow_radius * 0.85 + math.sin(ang) * bow_radius
        pts.append(pc + p_ax * x_lat + bdir * z_bow)
    pts.append(pc + p_ax * (half_jaw * 1.04) + bdir * (bow_radius * 0.62))
    pts.append(pc + p_ax * half_jaw + bdir * (eye_r * 0.25))

    _build_swept_tube(
        bm,
        pts,
        rx=body_radius,
        ry=body_radius,
        segs_rad=segs_rad,
        closed_loop=False,
        mat_idx=mat_bow_idx,
        ref_normal=w_ax,
    )

    # Orejetas cilíndricas en los extremos del arco
    for sgn in (-1.0, 1.0):
        ec = pc + p_ax * (sgn * half_jaw)
        geo.add_cylinder_between(
            bm,
            ec - p_ax * (0.5 * eye_thick),
            ec + p_ax * (0.5 * eye_thick),
            r0=eye_r,
            segs=max(10, segs_rad),
            bevel_caps=body_radius * 0.14,
            mat_idx=mat_bow_idx,
        )

    # Bulón pasante rectificado + cabeza hexagonal + pasador de chaveta roja
    pin_ext = half_jaw + eye_thick * 0.95
    geo.add_cylinder_between(
        bm,
        pc - p_ax * pin_ext,
        pc + p_ax * (pin_ext * 1.08),
        r0=pin_radius,
        segs=max(10, segs_rad),
        bevel_caps=pin_radius * 0.14,
        mat_idx=mat_pin_idx,
    )
    geo.add_cylinder_between(
        bm,
        pc - p_ax * (pin_ext * 1.18),
        pc - p_ax * (pin_ext * 0.92),
        r0=pin_radius * 1.48,
        segs=6,
        bevel_caps=pin_radius * 0.12,
        mat_idx=mat_pin_idx,
    )
    # Tuerca y chaveta de seguridad roja en extremo opuesto
    geo.add_cylinder_between(
        bm,
        pc + p_ax * (pin_ext * 0.72),
        pc + p_ax * (pin_ext * 0.98),
        r0=pin_radius * 1.42,
        segs=6,
        bevel_caps=pin_radius * 0.10,
        mat_idx=mat_pin_idx,
    )
    cotter_c = pc + p_ax * (pin_ext * 1.02)
    geo.add_cylinder_between(
        bm,
        cotter_c - bdir * (pin_radius * 1.65),
        cotter_c + bdir * (pin_radius * 1.65),
        r0=max(0.005, pin_radius * 0.22),
        segs=8,
        mat_idx=mat_cotter_idx,
    )


def _build_tapered_swept_tube(
    bm: bmesh.types.BMesh,
    points: Sequence[Vector],
    radii_xy: Sequence[Tuple[float, float]],
    segs_rad: int = 10,
    mat_idx: int = 0,
    ref_normal: Vector | None = None,
) -> List[bmesh.types.BMFace]:
    """Barre una sección elíptica con radios variables (rx, ry) para fundas con extremo ahusado."""
    pts = [Vector(p) for p in points]
    n_pts = len(pts)
    if n_pts < 2 or len(radii_xy) != n_pts:
        return []
    n_rad = max(6, int(segs_rad))

    tangents: List[Vector] = []
    for i in range(n_pts):
        if i == 0:
            t = pts[1] - pts[0]
        elif i == n_pts - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
        t = Vector((0.0, 0.0, 1.0)) if t.length < 1e-8 else t.normalized()
        tangents.append(t)

    t0 = tangents[0]
    if ref_normal is not None and ref_normal.length > 1e-6:
        u0 = ref_normal - t0 * ref_normal.dot(t0)
    else:
        up = Vector((1.0, 0.0, 0.0)) if abs(t0.z) > 0.90 else Vector((0.0, 0.0, 1.0))
        u0 = up.cross(t0)
    if u0.length < 1e-6:
        u0 = Vector((0.0, 1.0, 0.0)).cross(t0)
    u0.normalize()
    v0 = t0.cross(u0).normalized()

    frames: List[Tuple[Vector, Vector]] = [(u0, v0)]
    for i in range(1, n_pts):
        q = tangents[i - 1].rotation_difference(tangents[i])
        ui = (q @ frames[-1][0]).normalized()
        vi = tangents[i].cross(ui).normalized()
        ui = vi.cross(tangents[i]).normalized()
        frames.append((ui, vi))

    rings: List[List[bmesh.types.BMVert]] = []
    for i in range(n_pts):
        p = pts[i]
        rx_i, ry_i = radii_xy[i]
        ui, vi = frames[i]
        ring: List[bmesh.types.BMVert] = []
        for k in range(n_rad):
            ang = (2.0 * math.pi * k) / n_rad
            ca, sa = math.cos(ang), math.sin(ang)
            ring.append(bm.verts.new(p + ui * (rx_i * ca) + vi * (ry_i * sa)))
        rings.append(ring)

    faces: List[bmesh.types.BMFace] = []
    for i in range(n_pts - 1):
        r0 = rings[i]
        r1 = rings[i + 1]
        for k in range(n_rad):
            nk = (k + 1) % n_rad
            faces.append(bm.faces.new((r0[k], r0[nk], r1[nk], r1[k])))
    faces.append(bm.faces.new(list(reversed(rings[0]))))
    faces.append(bm.faces.new(rings[-1]))

    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True
    return faces


def _add_closed_loop_sling_between_crowns(
    bm: bmesh.types.BMesh,
    p_crown_a: Vector,
    p_crown_b: Vector,
    r_loop_a: float,
    r_loop_b: float,
    pin_axis_vec: Vector,
    strap_width_half: float,
    strap_thick_half: float,
    segs_arc: int,
    segs_rad: int,
    mat_sling_idx: int,
    mat_pad_idx: int,
    sleeve_len: float = 0.14,
) -> None:
    """Construye una eslinga cerrada continua enlazando dos coronas de grillete (o bucle libre)
    con fundas antidesgaste ahusadas en ambos extremos (cero tapas planas cortadas)."""
    pa = Vector(p_crown_a)
    pb = Vector(p_crown_b)
    u_ab = pb - pa
    dist = u_ab.length
    if dist < 1e-4:
        return
    u_ab.normalize()
    p_ax = Vector(pin_axis_vec).normalized()
    w_ax = p_ax.cross(u_ab).normalized()

    pts: List[Vector] = []
    arc_n = max(6, int(segs_arc))
    # Semicírculo en A: de +w_ax pasando por -u_ab (interior garganta grillete A) hasta -w_ax
    for k in range(arc_n + 1):
        ang = math.pi * (k / arc_n)
        pts.append(pa + w_ax * (r_loop_a * math.cos(ang)) - u_ab * (r_loop_a * math.sin(ang)))
    # Puntos intermedios del tramo recto -w_ax para estabilidad de marco paralelo
    p_a_neg = pa - w_ax * r_loop_a
    p_b_neg = pb - w_ax * r_loop_b
    for tf in (0.25, 0.50, 0.75):
        pts.append(p_a_neg.lerp(p_b_neg, tf))
    # Semicírculo en B: de -w_ax pasando por +u_ab (interior garganta grillete B) hasta +w_ax
    for k in range(arc_n + 1):
        ang = math.pi * (k / arc_n)
        pts.append(pb - w_ax * (r_loop_b * math.cos(ang)) + u_ab * (r_loop_b * math.sin(ang)))
    # Puntos intermedios del tramo recto +w_ax
    p_b_pos = pb + w_ax * r_loop_b
    p_a_pos = pa + w_ax * r_loop_a
    for tf in (0.25, 0.50, 0.75):
        pts.append(p_b_pos.lerp(p_a_pos, tf))

    _build_swept_tube(
        bm,
        pts,
        rx=strap_width_half,
        ry=strap_thick_half,
        segs_rad=segs_rad,
        closed_loop=True,
        mat_idx=mat_sling_idx,
        ref_normal=p_ax,
    )

    # Fundas negras antidesgaste con extremos cónicos rematados sobre la cinta
    pad_w = strap_width_half * 1.15
    pad_t = strap_thick_half * 1.22
    tuck_w = strap_width_half * 0.96
    tuck_t = strap_thick_half * 0.96
    sl_main = min(sleeve_len, 0.30 * dist)
    sl_taper = sl_main + 0.035

    # Funda extremo A
    sl_pts_a: List[Vector] = [
        pa + w_ax * r_loop_a + u_ab * sl_taper,
        pa + w_ax * r_loop_a + u_ab * sl_main,
    ]
    sl_rad_a: List[Tuple[float, float]] = [(tuck_w, tuck_t), (pad_w, pad_t)]
    for k in range(arc_n + 1):
        ang = math.pi * (k / arc_n)
        sl_pts_a.append(pa + w_ax * (r_loop_a * math.cos(ang)) - u_ab * (r_loop_a * math.sin(ang)))
        sl_rad_a.append((pad_w, pad_t))
    sl_pts_a.extend([
        pa - w_ax * r_loop_a + u_ab * sl_main,
        pa - w_ax * r_loop_a + u_ab * sl_taper,
    ])
    sl_rad_a.extend([(pad_w, pad_t), (tuck_w, tuck_t)])
    _build_tapered_swept_tube(
        bm,
        sl_pts_a,
        sl_rad_a,
        segs_rad=max(8, segs_rad - 2),
        mat_idx=mat_pad_idx,
        ref_normal=p_ax,
    )

    # Funda extremo B
    sl_pts_b: List[Vector] = [
        pb - w_ax * r_loop_b - u_ab * sl_taper,
        pb - w_ax * r_loop_b - u_ab * sl_main,
    ]
    sl_rad_b: List[Tuple[float, float]] = [(tuck_w, tuck_t), (pad_w, pad_t)]
    for k in range(arc_n + 1):
        ang = math.pi * (k / arc_n)
        sl_pts_b.append(pb - w_ax * (r_loop_b * math.cos(ang)) + u_ab * (r_loop_b * math.sin(ang)))
        sl_rad_b.append((pad_w, pad_t))
    sl_pts_b.extend([
        pb + w_ax * r_loop_b - u_ab * sl_main,
        pb + w_ax * r_loop_b - u_ab * sl_taper,
    ])
    sl_rad_b.extend([(pad_w, pad_t), (tuck_w, tuck_t)])
    _build_tapered_swept_tube(
        bm,
        sl_pts_b,
        sl_rad_b,
        segs_rad=max(8, segs_rad - 2),
        mat_idx=mat_pad_idx,
        ref_normal=p_ax,
    )


def _add_curved_solid_arc(
    bm: bmesh.types.BMesh,
    center_xy: Tuple[float, float],
    r_in: float,
    r_out: float,
    z0: float,
    z1: float,
    ang0_deg: float,
    ang1_deg: float,
    segs_arc: int,
    mat_idx: int,
    full_circle: bool = False,
) -> List[bmesh.types.BMFace]:
    """Construye un arco rectangular o anillo cerrado estanco alrededor de `center_xy`."""
    cx, cy = center_xy
    n_seg = max(4, int(segs_arc))
    a0 = math.radians(ang0_deg)
    a1 = math.radians(ang1_deg)

    strips: List[Tuple[bmesh.types.BMVert, bmesh.types.BMVert, bmesh.types.BMVert, bmesh.types.BMVert]] = []
    count = n_seg if full_circle else n_seg + 1
    for i in range(count):
        t = i / n_seg
        a = a0 + (a1 - a0) * t
        ca, sa = math.cos(a), math.sin(a)
        strips.append(
            (
                bm.verts.new((cx + r_in * ca, cy + r_in * sa, z0)),
                bm.verts.new((cx + r_out * ca, cy + r_out * sa, z0)),
                bm.verts.new((cx + r_out * ca, cy + r_out * sa, z1)),
                bm.verts.new((cx + r_in * ca, cy + r_in * sa, z1)),
            )
        )

    faces: List[bmesh.types.BMFace] = []
    if not full_circle:
        faces.append(bm.faces.new(strips[0]))
        faces.append(bm.faces.new(list(reversed(strips[-1]))))
    for i in range(n_seg):
        a_ib, a_ob, a_ot, a_it = strips[i]
        b_ib, b_ob, b_ot, b_it = strips[(i + 1) % len(strips)]
        faces.append(bm.faces.new((a_ib, b_ib, b_ob, a_ob)))
        faces.append(bm.faces.new((a_ot, b_ot, b_it, a_it)))
        faces.append(bm.faces.new((a_ob, b_ob, b_ot, a_ot)))
        faces.append(bm.faces.new((a_it, b_it, b_ib, a_ib)))

    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True
    return faces


def _build_asset_materials(prof: str) -> Dict[str, bpy.types.Material]:
    mats = pbr.build_machinery_materials(profile=prof)
    mats["rubber_pad"] = pbr.make_rubber_mat(
        "MCH_Mat_Rubber_Pad", variant="pad", profile=prof
    )
    mats["shackle_green"] = pbr.make_industrial_paint_mat(
        "MCH_Mat_Shackle_Green",
        hex_color="#127A2A",
        metallic=0.22,
        rough_min=0.34,
        rough_max=0.48,
        coat_weight=0.25,
        profile=prof,
    )
    mats["sling_green"] = pbr.make_organic_workshop_mat(
        "MCH_Mat_Sling_Green",
        hex_color="#168A34",
        roughness=0.66,
        bump_scale=42.0,
        bump_strength=0.08,
        profile=prof,
    )
    return mats


def build_asset(profile: str = "CINEMA") -> Tuple[bpy.types.Collection, bpy.types.Object]:
    prof = profile.upper()
    is_hi = prof == "CINEMA"

    geo.setup_metric_scene(clear_scene=True)
    coll, root_obj = geo.create_asset_hierarchy(ASSET_ID, clear_existing=False)
    mats = _build_asset_materials(prof)

    # Controladores CTRL_Empty exigidos por spec_3d.json y asset_specs.py
    # Cada CTRL_* se aloja bajo un REST_<CTRL> en el pivote exacto para que
    # local=(0,0,0) sea el reposo sin recorte de LIMIT_LOCATION/LIMIT_ROTATION.
    ctrl_shackles = _create_rest_ctrl_pair(
        "CTRL_BoosterSpreader_Shackles",
        pivot_world=(0.0, BOOSTER_Y, BOOSTER_LOWER_PIN_Z),
        coll=coll,
        parent=root_obj,
        display_type="ARROWS",
        size=0.42,
        loc_limits={"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (-0.03, 0.03)},
        rot_limits_deg={"x": (-18.0, 18.0), "y": (0.0, 0.0), "z": (0.0, 0.0)},
    )

    ctrl_nose = _create_rest_ctrl_pair(
        "CTRL_NoseLift_Adapter",
        pivot_world=(NOSE_CX, NOSE_CY, 0.65),
        coll=coll,
        parent=root_obj,
        display_type="CIRCLE",
        size=0.75,
        loc_limits={"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (0.0, 2.00)},
        rot_limits_deg={"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (-15.0, 15.0)},
    )

    ctrl_tension = _create_rest_ctrl_pair(
        "CTRL_SlingTension",
        pivot_world=(0.0, BOOSTER_Y, 4.335),
        coll=coll,
        parent=root_obj,
        display_type="PLAIN_AXES",
        size=0.45,
        loc_limits={"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (-0.018, 0.018)},
        rot_limits_deg={"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (0.0, 0.0)},
    )

    # Resoluciones paramétricas Perfil B (CINEMA) vs Perfil A (WEBGL)
    tube_segs = 36 if is_hi else 20
    ring_segs = 48 if is_hi else 32
    guide_segs = 36 if is_hi else 24
    flange_bolt_n = 16 if is_hi else 10
    shackle_arc_segs = 14 if is_hi else 8
    shackle_rad_segs = 12 if is_hi else 8
    sling_arc_segs = 10 if is_hi else 6
    sling_rad_segs = 12 if is_hi else 8
    rope_segs = 12 if is_hi else 8
    bev_seg = 2 if is_hi else 1

    # ==========================================================================
    # 1. CABALLETES DE BOOSTER SPREADER & PATAS DE NOSECONE (ESTÁTICOS Z=0.000)
    # ==========================================================================
    bm_stands = bmesh.new()
    stands_mats = [
        mats["spacex_slate"],      # 0 chasis caballetes/patas
        mats["structural_steel"],  # 1 placas base y cartelas
        mats["rubber_pad"],        # 2 cunas de goma
        mats["hazard_stripes"],    # 3 topes frontales seguridad
        mats["galvanized"],        # 4 pernos anclaje
        mats["caution_yellow"],    # 5 collarines niveladores
    ]

    # 1A. Dos caballetes de estacionamiento Booster Spreader (Y = -5.100 .. -4.430)
    for tx in (-TRESTLE_X, TRESTLE_X):
        # Placa base Z = 0.000..0.024 m, Y = -5.09.. -4.43 m
        geo.add_beveled_box(
            bm_stands,
            center=(tx, -4.760, 0.012),
            dims=(0.68, 0.66, 0.024),
            bevel_width=0.004,
            bevel_segments=bev_seg,
            mat_idx=1,
        )
        # Tope frontal de peligro tocando Y = -5.100 m exacto (center Y = -5.085, dy=0.030)
        geo.add_beveled_box(
            bm_stands,
            center=(tx, -5.085, 0.055),
            dims=(0.62, 0.030, 0.070),
            bevel_width=0.003,
            bevel_segments=1,
            mat_idx=3,
        )
        # Pernos de anclaje al pavimento
        for bx_off in (-0.27, 0.27):
            for by_off in (-0.26, 0.26):
                geo.add_hex_bolt(
                    bm_stands,
                    pos=(tx + bx_off, -4.760 + by_off, 0.024),
                    normal=(0.0, 0.0, 1.0),
                    bolt_radius=0.014,
                    head_height=0.014,
                    with_washer=True,
                    mat_idx=4,
                )
        # Patas en A inclinadas y traviesa horizontal
        for sy_foot, sy_top in ((-5.00, -4.84), (-4.48, -4.64)):
            for sx_off in (-0.22, 0.22):
                geo.add_structural_beam(
                    bm_stands,
                    (tx + sx_off, sy_foot, 0.024),
                    (tx + sx_off, sy_top, 0.54),
                    profile="RHS",
                    height=0.09,
                    width=0.09,
                    web_t=0.010,
                    bevel_width=0.002,
                    mat_idx=0,
                )
        geo.add_structural_beam(
            bm_stands,
            (tx, -4.96, 0.26),
            (tx, -4.52, 0.26),
            profile="RHS",
            height=0.08,
            width=0.38,
            web_t=0.010,
            bevel_width=0.002,
            mat_idx=0,
        )
        # Cuna superior y almohadilla de caucho abrazando el tubo Ø 0.54 m (Z_bot = 0.59 m)
        geo.add_beveled_box(
            bm_stands,
            center=(tx, BOOSTER_Y, 0.545),
            dims=(0.56, 0.42, 0.055),
            bevel_width=0.005,
            bevel_segments=bev_seg,
            mat_idx=1,
        )
        for sy_pad in (-0.15, 0.15):
            geo.add_beveled_box(
                bm_stands,
                center=(tx, BOOSTER_Y + sy_pad, 0.588),
                dims=(0.52, 0.12, 0.036),
                rot_euler=(math.radians(-18.0 if sy_pad < 0 else 18.0), 0.0, 0.0),
                bevel_width=0.004,
                bevel_segments=1,
                mat_idx=2,
            )

    # 1B. Cuatro patas niveladoras de taller para el anillo Nosecone (Z = 0.000..0.450 m, todo r >= 4.57 m)
    for ang_deg in (45.0, 135.0, 225.0, 315.0):
        ang = math.radians(ang_deg)
        ca_s, sa_s = math.cos(ang), math.sin(ang)
        col_x = NOSE_CX + 4.680 * ca_s
        col_y = NOSE_CY + 4.680 * sa_s
        plate_x = NOSE_CX + 4.780 * ca_s
        plate_y = NOSE_CY + 4.780 * sa_s
        geo.add_beveled_box(
            bm_stands,
            center=(plate_x, plate_y, 0.013),
            dims=(0.40, 0.40, 0.026),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.004,
            bevel_segments=bev_seg,
            mat_idx=1,
        )
        for sx_b in (-0.14, 0.14):
            for sy_b in (-0.14, 0.14):
                px = plate_x + sx_b * ca_s - sy_b * sa_s
                py = plate_y + sx_b * sa_s + sy_b * ca_s
                geo.add_hex_bolt(
                    bm_stands,
                    pos=(px, py, 0.026),
                    normal=(0.0, 0.0, 1.0),
                    bolt_radius=0.013,
                    head_height=0.013,
                    with_washer=True,
                    mat_idx=4,
                )
        # Columna vertical tubular + cuna tangencial superior (Z <= 0.448 m) + collarín amarillo + cartelas (r >= 4.57 m)
        geo.add_structural_beam(
            bm_stands,
            (col_x, col_y, 0.026),
            (col_x, col_y, NOSE_RING_Z0 - 0.024),
            profile="RHS",
            height=0.18,
            width=0.18,
            web_t=0.015,
            bevel_width=0.003,
            mat_idx=0,
        )
        geo.add_beveled_box(
            bm_stands,
            center=(col_x, col_y, 0.14),
            dims=(0.22, 0.22, 0.10),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.003,
            bevel_segments=1,
            mat_idx=5,
        )
        tan_x = -sa_s * 0.36
        tan_y = ca_s * 0.36
        geo.add_beveled_box(
            bm_stands,
            center=(col_x, col_y, NOSE_RING_Z0 - 0.013),
            dims=(0.18, 0.74, 0.022),
            rot_euler=(0.0, 0.0, ang),
            bevel_width=0.003,
            bevel_segments=1,
            mat_idx=1,
        )
        for sgn_t in (-1.0, 1.0):
            geo.add_cylinder_between(
                bm_stands,
                (col_x, col_y, 0.16),
                (col_x + sgn_t * 0.85 * tan_x, col_y + sgn_t * 0.85 * tan_y, NOSE_RING_Z0 - 0.036),
                r0=0.028,
                segs=8,
                mat_idx=0,
            )

    geo.finish_bmesh_to_object(
        "MCH_27_Parking_Stands_Static",
        bm_stands,
        stands_mats,
        coll,
        parent=root_obj,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.5,
    )

    # ==========================================================================
    # 2. VIGA TUBULAR MODULAR DEL BOOSTER SPREADER + GRILLETES SUPERIORES FIJOS
    # ==========================================================================
    bm_beam = bmesh.new()
    beam_mats = [
        mats["spacex_white"],      # 0 tubo principal 3 tramos
        mats["structural_steel"],  # 1 bridas, orejetas y rigidizadores
        mats["galvanized"],        # 2 pernos hexagonales M24
        mats["wll_plate"],         # 3 placas WLL 160T
        mats["safety_sign"],       # 4 placas advertencia
        mats["caution_yellow"],    # 5 cantoneras de seguridad
        mats["shackle_green"],     # 6 grilletes superiores fijos en orejetas
        mats["cast_iron"],         # 7 bulones rectificados
        mats["safety_red"],        # 8 chavetas de seguridad
    ]

    # 3 tramos tubulares principales Ø 0.54 m
    tube_spans = [
        (-4.950, -4.080),
        (-4.080, -1.400),
        (-1.400, 1.400),
        (1.400, 4.080),
        (4.080, 4.950),
    ]
    for x0, x1 in tube_spans:
        geo.add_cylinder_between(
            bm_beam,
            (x0, BOOSTER_Y, BOOSTER_BEAM_Z),
            (x1, BOOSTER_Y, BOOSTER_BEAM_Z),
            r0=BOOSTER_TUBE_R,
            segs=tube_segs,
            bevel_caps=0.008,
            mat_idx=0,
        )

    # 4 bridas de empalme anulares con círculo completo de pernos y tuercas
    for fx in (-4.080, -1.400, 1.400, 4.080):
        geo.add_flanged_bolt_ring(
            bm_beam,
            center=(fx, BOOSTER_Y, BOOSTER_BEAM_Z),
            normal=(1.0, 0.0, 0.0),
            flange_od=0.690,
            flange_id=0.480,
            flange_thick=0.056,
            pcd=0.615,
            bolt_count=flange_bolt_n,
            bolt_radius=0.015,
            add_nuts=True,
            segs_ring=tube_segs,
            mat_flange_idx=1,
            mat_bolt_idx=2,
        )

    # Tapas extremas, horquillas de acoplamiento (X = ±5.100 m) y orejetas en ±4.850 m
    for sgn in (-1.0, 1.0):
        lx = sgn * BOOSTER_LUG_X
        geo.add_beveled_box(
            bm_beam,
            center=(sgn * 5.015, BOOSTER_Y, BOOSTER_BEAM_Z),
            dims=(0.170, 0.240, 0.520),
            bevel_width=0.008,
            bevel_segments=bev_seg,
            mat_idx=1,
        )
        # Orejeta superior en X = ±4.850 m (placas en plano X-Z, bulón en eje Y)
        up_lug_z = BOOSTER_BEAM_Z + 0.335
        for sy_ear in (-0.055, 0.055):
            geo.add_beveled_box(
                bm_beam,
                center=(lx, BOOSTER_Y + sy_ear, up_lug_z),
                dims=(0.190, 0.036, 0.230),
                bevel_width=0.006,
                bevel_segments=bev_seg,
                mat_idx=1,
            )
        # Orejeta inferior en X = ±4.850 m (placas en plano Y-Z, bulón en eje X para oscilar sin choque)
        lo_lug_z = BOOSTER_BEAM_Z - 0.335
        for sx_ear in (-0.055, 0.055):
            geo.add_beveled_box(
                bm_beam,
                center=(lx + sx_ear, BOOSTER_Y, lo_lug_z),
                dims=(0.032, 0.190, 0.230),
                bevel_width=0.006,
                bevel_segments=bev_seg,
                mat_idx=1,
            )
        # Cartela triangular superior longitudinal entre orejetas (Z = 1.095..1.205 m)
        geo.add_beveled_box(
            bm_beam,
            center=(sgn * (BOOSTER_LUG_X - 0.16), BOOSTER_Y, BOOSTER_BEAM_Z + 0.29),
            dims=(0.24, 0.045, 0.11),
            bevel_width=0.004,
            bevel_segments=1,
            mat_idx=1,
        )
        # Silla de refuerzo inferior sobre orejetas (Z >= 0.590 m) y nervio interior fuera del barrido del grillete (|X| <= 4.65 m)
        geo.add_beveled_box(
            bm_beam,
            center=(lx, BOOSTER_Y, 0.615),
            dims=(0.170, 0.210, 0.050),
            bevel_width=0.004,
            bevel_segments=1,
            mat_idx=1,
        )
        geo.add_beveled_box(
            bm_beam,
            center=(sgn * (BOOSTER_LUG_X - 0.29), BOOSTER_Y, BOOSTER_BEAM_Z - 0.260),
            dims=(0.180, 0.045, 0.070),
            bevel_width=0.004,
            bevel_segments=1,
            mat_idx=1,
        )
        # Grillete superior fijo alineado con la eslinga hacia barra ecualizadora
        p_up_pin = Vector((lx, BOOSTER_Y, BOOSTER_BEAM_Z + 0.365))
        p_eq_pin = Vector((sgn * 0.620, BOOSTER_Y, 4.085))
        u_sling = (p_eq_pin - p_up_pin).normalized()
        _add_forged_bow_shackle(
            bm_beam,
            pin_center=(p_up_pin.x, p_up_pin.y, p_up_pin.z),
            pin_axis="Y",
            bow_dir=(u_sling.x, u_sling.y, u_sling.z),
            bow_radius=0.140,
            body_radius=0.036,
            pin_radius=0.042,
            jaw_span=0.196,
            segs_arc=shackle_arc_segs,
            segs_rad=shackle_rad_segs,
            mat_bow_idx=6,
            mat_pin_idx=7,
            mat_cotter_idx=8,
        )
        # Orejetas intermedias auxiliares de izado en X = ±1.90 m
        for sy_ear in (-0.045, 0.045):
            geo.add_beveled_box(
                bm_beam,
                center=(sgn * 1.90, BOOSTER_Y + sy_ear, BOOSTER_BEAM_Z + 0.305),
                dims=(0.16, 0.028, 0.16),
                bevel_width=0.004,
                bevel_segments=1,
                mat_idx=5,
            )

    # Placas de capacidad WLL 160T y señalética frontal/trasera en centro de viga
    for sy_p in (-0.285, 0.285):
        geo.add_beveled_box(
            bm_beam,
            center=(0.0, BOOSTER_Y + sy_p, BOOSTER_BEAM_Z + 0.02),
            dims=(0.68, 0.016, 0.18),
            bevel_width=0.003,
            bevel_segments=1,
            mat_idx=3,
        )
        for sx_s in (-0.64, 0.64):
            geo.add_beveled_box(
                bm_beam,
                center=(sx_s, BOOSTER_Y + sy_p, BOOSTER_BEAM_Z + 0.02),
                dims=(0.24, 0.014, 0.16),
                bevel_width=0.003,
                bevel_segments=1,
                mat_idx=4,
            )

    geo.finish_bmesh_to_object(
        "MCH_27_Booster_Spreader_Beam",
        bm_beam,
        beam_mats,
        coll,
        parent=root_obj,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.5,
    )

    # ==========================================================================
    # 3. GRILLETES INFERIORES Y ESLINGAS INFERIORES (CTRL_BoosterSpreader_Shackles)
    # ==========================================================================
    bm_shackles = bmesh.new()
    shackle_mats = [
        mats["shackle_green"],  # 0 arco grillete forjado inferior
        mats["cast_iron"],      # 1 bulones rectificados
        mats["safety_red"],     # 2 chavetas seguridad
        mats["sling_green"],    # 3 eslingas poliéster verde
        mats["rubber_pad"],     # 4 fundas negras antidesgaste
    ]

    for sgn in (-1.0, 1.0):
        lx = sgn * BOOSTER_LUG_X
        # Grillete inferior (bulón en X, arco hacia -Z; libre de choque con orejetas)
        _add_forged_bow_shackle(
            bm_shackles,
            pin_center=(lx, BOOSTER_Y, BOOSTER_LOWER_PIN_Z),
            pin_axis="X",
            bow_dir=(0.0, 0.0, -1.0),
            bow_radius=0.135,
            body_radius=0.034,
            pin_radius=0.040,
            jaw_span=0.224,
            segs_arc=shackle_arc_segs,
            segs_rad=shackle_rad_segs,
            mat_bow_idx=0,
            mat_pin_idx=1,
            mat_cotter_idx=2,
        )
        # Bucle cerrado inferior colgado limpiamente del arco del grillete (sin intersección acero-funda)
        p_lo_crown = Vector((lx, BOOSTER_Y, BOOSTER_LOWER_PIN_Z - 1.85 * 0.135))
        p_lo_bot = Vector((lx, BOOSTER_Y, 0.125))
        _add_closed_loop_sling_between_crowns(
            bm_shackles,
            p_crown_a=p_lo_crown,
            p_crown_b=p_lo_bot,
            r_loop_a=0.058,
            r_loop_b=0.046,
            pin_axis_vec=Vector((1.0, 0.0, 0.0)),
            strap_width_half=0.034,
            strap_thick_half=0.017,
            segs_arc=sling_arc_segs,
            segs_rad=sling_rad_segs,
            mat_sling_idx=3,
            mat_pad_idx=4,
            sleeve_len=0.034,
        )

    obj_shackles = geo.finish_bmesh_to_object(
        "MCH_27_Booster_Shackles_And_Lower_Slings",
        bm_shackles,
        shackle_mats,
        coll,
        parent=ctrl_shackles,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=1.0,
    )
    _parent_to_ctrl_preserving_world(obj_shackles, ctrl_shackles)

    # ==========================================================================
    # 4. BRIDA SUPERIOR BOOSTER, ECUALIZADOR Y CÉLULA DE CARGA (CTRL_SlingTension)
    # ==========================================================================
    bm_upper = bmesh.new()
    upper_mats = [
        mats["sling_green"],       # 0 eslingas superiores poliéster
        mats["rubber_pad"],        # 1 fundas negras antidesgaste
        mats["spacex_slate"],      # 2 barra ecualizadora y orejetas
        mats["shackle_green"],     # 3 grilletes ecualizador
        mats["cast_iron"],         # 4 cuerpo célula carga
        mats["safety_red"],        # 5 anillo maestro superior Z=4.500 m
        mats["hmi_screen"],        # 6 pantalla LED célula carga
        mats["wll_plate"],         # 7 placa capacidad
    ]

    for sgn in (-1.0, 1.0):
        lx = sgn * BOOSTER_LUG_X
        p_up_pin = Vector((lx, BOOSTER_Y, BOOSTER_BEAM_Z + 0.365))
        p_eq_pin = Vector((sgn * 0.620, BOOSTER_Y, 4.085))
        u_sling = (p_eq_pin - p_up_pin).normalized()
        p_up_crown = p_up_pin + u_sling * (1.85 * 0.140)
        p_eq_crown = p_eq_pin - u_sling * (1.85 * 0.095)

        # Eslinga cerrada continua enlazando el grillete superior y el grillete del ecualizador
        _add_closed_loop_sling_between_crowns(
            bm_upper,
            p_crown_a=p_up_crown,
            p_crown_b=p_eq_crown,
            r_loop_a=0.060,
            r_loop_b=0.052,
            pin_axis_vec=Vector((0.0, 1.0, 0.0)),
            strap_width_half=0.034,
            strap_thick_half=0.017,
            segs_arc=sling_arc_segs,
            segs_rad=sling_rad_segs,
            mat_sling_idx=0,
            mat_pad_idx=1,
            sleeve_len=0.18,
        )

        # Orejetas inferiores bajo barra ecualizadora + grillete de conexión en barra ecualizadora
        for sy_eq in (-0.052, 0.052):
            geo.add_beveled_box(
                bm_upper,
                center=(sgn * 0.620, BOOSTER_Y + sy_eq, 4.100),
                dims=(0.140, 0.032, 0.140),
                bevel_width=0.004,
                bevel_segments=1,
                mat_idx=2,
            )
        _add_forged_bow_shackle(
            bm_upper,
            pin_center=(p_eq_pin.x, p_eq_pin.y, p_eq_pin.z),
            pin_axis="Y",
            bow_dir=(-u_sling.x, -u_sling.y, -u_sling.z),
            bow_radius=0.095,
            body_radius=0.028,
            pin_radius=0.032,
            jaw_span=0.168,
            segs_arc=max(8, shackle_arc_segs - 2),
            segs_rad=max(8, shackle_rad_segs - 2),
            mat_bow_idx=3,
            mat_pin_idx=4,
            mat_cotter_idx=5,
        )

    # Barra ecualizadora, célula de carga digital y grillete maestro (Z_max = 4.500 m)
    geo.add_beveled_box(
        bm_upper,
        center=(0.0, BOOSTER_Y, 4.210),
        dims=(1.460, 0.240, 0.160),
        bevel_width=0.008,
        bevel_segments=bev_seg,
        mat_idx=2,
    )
    geo.add_beveled_box(
        bm_upper,
        center=(0.0, BOOSTER_Y, 4.335),
        dims=(0.300, 0.220, 0.140),
        bevel_width=0.006,
        bevel_segments=bev_seg,
        mat_idx=4,
    )
    for sy_hmi in (-0.114, 0.114):
        geo.add_beveled_box(
            bm_upper,
            center=(0.0, BOOSTER_Y + sy_hmi, 4.335),
            dims=(0.140, 0.010, 0.068),
            bevel_width=0.002,
            bevel_segments=1,
            mat_idx=6,
        )
    # Anillo maestro superior coronando exactamente en Z = 4.500 m
    _add_forged_bow_shackle(
        bm_upper,
        pin_center=(0.0, BOOSTER_Y, 4.355),
        pin_axis="Y",
        bow_dir=(0.0, 0.0, 1.0),
        bow_radius=0.065,
        body_radius=0.024,
        pin_radius=0.030,
        jaw_span=0.120,
        segs_arc=shackle_arc_segs,
        segs_rad=shackle_rad_segs,
        mat_bow_idx=5,
        mat_pin_idx=4,
        mat_cotter_idx=5,
    )

    obj_upper = geo.finish_bmesh_to_object(
        "MCH_27_Booster_Upper_Bridle_And_LoadCell",
        bm_upper,
        upper_mats,
        coll,
        parent=ctrl_tension,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.5,
    )
    _parent_to_ctrl_preserving_world(obj_upper, ctrl_tension)

    # ==========================================================================
    # 5. ADAPTADOR DE OJIVA SHIP (ANILLO Ø 9.16 m, 8 ZAPATAS, COLLARÍN Ø 2.20 m)
    # ==========================================================================
    bm_nose = bmesh.new()
    nose_mats = [
        mats["spacex_slate"],      # 0 anillo estructural cajón
        mats["caution_yellow"],    # 1 estabilizadores, collarín guía y mordazas
        mats["rubber_pad"],        # 2 zapatas UHMW-PE/caucho (R=4.50 m)
        mats["cast_iron"],         # 3 cuerpos husillos Acme
        mats["chrome_rod"],        # 4 husillos Acme cromados
        mats["foam_dark"],         # 5 almohadillas collarín Ø 2.20 m
        mats["structural_steel"],  # 6 cartelas y rigidizadores
        mats["galvanized"],        # 7 pernos de empalme
        mats["safety_red"],        # 8 pasadores bloqueo rápido
        mats["hazard_stripes"],    # 9 avisos en punteras
    ]

    # 5A. Anillo estructural principal Ø 9.52 m (R_in=4.58, R_out=4.76, Z=0.45..0.85 m)
    _add_curved_solid_arc(
        bm_nose,
        center_xy=(NOSE_CX, NOSE_CY),
        r_in=NOSE_RING_R_IN,
        r_out=NOSE_RING_R_OUT,
        z0=NOSE_RING_Z0 + 0.03,
        z1=NOSE_RING_Z1 - 0.03,
        ang0_deg=0.0,
        ang1_deg=360.0,
        segs_arc=ring_segs,
        mat_idx=0,
        full_circle=True,
    )
    # Cordones superior e inferior amarillos (4.57..4.76 m)
    for sz_lip in (NOSE_RING_Z0, NOSE_RING_Z1 - 0.03):
        _add_curved_solid_arc(
            bm_nose,
            center_xy=(NOSE_CX, NOSE_CY),
            r_in=NOSE_RING_R_IN - 0.01,
            r_out=NOSE_RING_R_OUT,
            z0=sz_lip,
            z1=sz_lip + 0.03,
            ang0_deg=0.0,
            ang1_deg=360.0,
            segs_arc=ring_segs,
            mat_idx=1,
            full_circle=True,
        )

    # 16 cartelas rigidizadoras radiales externas (r >= 4.59 m) + 4 bridas apernadas de empalme
    n_ribs = 16 if is_hi else 12
    for k in range(n_ribs):
        a = (2.0 * math.pi * k) / n_ribs
        rx = NOSE_CX + 4.695 * math.cos(a)
        ry = NOSE_CY + 4.695 * math.sin(a)
        geo.add_beveled_box(
            bm_nose,
            center=(rx, ry, 0.65),
            dims=(0.21, 0.026, 0.34),
            rot_euler=(0.0, 0.0, a),
            bevel_width=0.003,
            bevel_segments=1,
            mat_idx=6,
        )

    for ang_d in (0.0, 90.0, 180.0, 270.0):
        a = math.radians(ang_d)
        fx = NOSE_CX + 4.685 * math.cos(a)
        fy = NOSE_CY + 4.685 * math.sin(a)
        geo.add_beveled_box(
            bm_nose,
            center=(fx, fy, 0.65),
            dims=(0.20, 0.08, 0.40),
            rot_euler=(0.0, 0.0, a),
            bevel_width=0.004,
            bevel_segments=1,
            mat_idx=6,
        )
        tan_v = (-math.sin(a), math.cos(a), 0.0)
        for dr in (-0.055, 0.055):
            for dz in (-0.14, 0.14):
                bx = fx + dr * math.cos(a)
                by = fy + dr * math.sin(a)
                geo.add_hex_bolt(
                    bm_nose,
                    pos=(bx + 0.04 * tan_v[0], by + 0.04 * tan_v[1], 0.65 + dz),
                    normal=tan_v,
                    bolt_radius=0.012,
                    head_height=0.012,
                    shank_len=0.08,
                    with_washer=True,
                    with_nut=True,
                    mat_idx=7,
                )

    # 5B. 4 brazos estabilizadores radiales en 45°, 135°, 225°, 315° + orejetas de izado
    for ang_d in (45.0, 135.0, 225.0, 315.0):
        a = math.radians(ang_d)
        ca, sa = math.cos(a), math.sin(a)
        # Viga brazo hacia afuera desde R=4.585 hasta R=5.060 (todo r >= 4.585 m)
        geo.add_structural_beam(
            bm_nose,
            (NOSE_CX + 4.585 * ca, NOSE_CY + 4.585 * sa, 0.68),
            (NOSE_CX + 5.060 * ca, NOSE_CY + 5.060 * sa, 0.68),
            profile="I",
            height=0.34,
            width=0.22,
            web_t=0.020,
            flange_t=0.026,
            bevel_width=0.004,
            mat_idx=1,
        )
        # Doble orejeta superior de izado en R = 4.920 m
        tan_x, tan_y = -sa, ca
        for off_t in (-0.048, 0.048):
            geo.add_beveled_box(
                bm_nose,
                center=(NOSE_CX + 4.920 * ca + off_t * tan_x, NOSE_CY + 4.920 * sa + off_t * tan_y, 0.90),
                dims=(0.22, 0.032, 0.22),
                rot_euler=(0.0, 0.0, a),
                bevel_width=0.005,
                bevel_segments=1,
                mat_idx=6,
            )
        # Puntera de seguridad con franjas
        geo.add_beveled_box(
            bm_nose,
            center=(NOSE_CX + 5.070 * ca, NOSE_CY + 5.070 * sa, 0.68),
            dims=(0.04, 0.22, 0.34),
            rot_euler=(0.0, 0.0, a),
            bevel_width=0.003,
            bevel_segments=1,
            mat_idx=9,
        )

    # 5C. 8 zapatas de sujeción UHMW-PE/caucho (r_in=4.505 m) con husillos Acme (libres en ±X Catch Pins)
    clamp_angles = (24.0, 66.0, 114.0, 156.0, 204.0, 246.0, 294.0, 336.0)
    for ang_d in clamp_angles:
        a = math.radians(ang_d)
        ca, sa = math.cos(a), math.sin(a)
        # Almohadilla curva fuera de R_VEHICLE = 4.500 m (r in [4.505, 4.555] m)
        _add_curved_solid_arc(
            bm_nose,
            center_xy=(NOSE_CX, NOSE_CY),
            r_in=R_VEHICLE + 0.005,
            r_out=R_VEHICLE + 0.055,
            z0=0.56,
            z1=0.92,
            ang0_deg=ang_d - 3.6,
            ang1_deg=ang_d + 3.6,
            segs_arc=6 if is_hi else 4,
            mat_idx=2,
        )
        # Respaldo metálico amarillo de zapata (r in [4.555, 4.580] m)
        _add_curved_solid_arc(
            bm_nose,
            center_xy=(NOSE_CX, NOSE_CY),
            r_in=R_VEHICLE + 0.055,
            r_out=NOSE_RING_R_IN,
            z0=0.55,
            z1=0.93,
            ang0_deg=ang_d - 3.8,
            ang1_deg=ang_d + 3.8,
            segs_arc=6 if is_hi else 4,
            mat_idx=1,
        )
        # Husillo Acme cromado (r in [4.580, 4.840] m) + caja de accionamiento + maneral hexagonal
        geo.add_cylinder_between(
            bm_nose,
            (NOSE_CX + 4.580 * ca, NOSE_CY + 4.580 * sa, 0.74),
            (NOSE_CX + 4.840 * ca, NOSE_CY + 4.840 * sa, 0.74),
            r0=0.022,
            segs=10 if is_hi else 8,
            bevel_caps=0.003,
            mat_idx=4,
        )
        geo.add_beveled_box(
            bm_nose,
            center=(NOSE_CX + 4.765 * ca, NOSE_CY + 4.765 * sa, 0.74),
            dims=(0.11, 0.11, 0.14),
            rot_euler=(0.0, 0.0, a),
            bevel_width=0.004,
            bevel_segments=1,
            mat_idx=3,
        )
        geo.add_cylinder_between(
            bm_nose,
            (NOSE_CX + 4.840 * ca, NOSE_CY + 4.840 * sa, 0.74),
            (NOSE_CX + 4.890 * ca, NOSE_CY + 4.890 * sa, 0.74),
            r0=0.042,
            segs=6,
            bevel_caps=0.004,
            mat_idx=8,
        )

    # 5D. Collarín guía superior acolchado Ø 2.20 m sobre 4 postes y puntales inclinados
    _add_curved_solid_arc(
        bm_nose,
        center_xy=(NOSE_CX, NOSE_CY),
        r_in=GUIDE_R_IN,
        r_out=GUIDE_R_OUT,
        z0=GUIDE_Z0,
        z1=GUIDE_Z1,
        ang0_deg=0.0,
        ang1_deg=360.0,
        segs_arc=guide_segs,
        mat_idx=1,
        full_circle=True,
    )
    # 4 segmentos acolchados internos de centrado en espuma técnica oscura
    for seg_d in (0.0, 90.0, 180.0, 270.0):
        _add_curved_solid_arc(
            bm_nose,
            center_xy=(NOSE_CX, NOSE_CY),
            r_in=GUIDE_R_IN - 0.05,
            r_out=GUIDE_R_IN,
            z0=GUIDE_Z0 + 0.02,
            z1=GUIDE_Z1 - 0.02,
            ang0_deg=seg_d + 8.0,
            ang1_deg=seg_d + 82.0,
            segs_arc=8 if is_hi else 5,
            mat_idx=5,
        )
    # 4 postes verticales (Z=0.85..1.08 m en r=4.67 m) + puntales inclinados (Z=1.08..2.04 m)
    for ang_d in (45.0, 135.0, 225.0, 315.0):
        a = math.radians(ang_d)
        ca, sa = math.cos(a), math.sin(a)
        p_ring_base = (NOSE_CX + 4.670 * ca, NOSE_CY + 4.670 * sa, 0.85)
        p_post_top = (NOSE_CX + 4.670 * ca, NOSE_CY + 4.670 * sa, 1.08)
        p_guide = (NOSE_CX + 1.150 * ca, NOSE_CY + 1.150 * sa, 2.04)
        geo.add_cylinder_between(
            bm_nose,
            p_ring_base,
            p_post_top,
            r0=0.060,
            segs=12 if is_hi else 8,
            bevel_caps=0.005,
            mat_idx=1,
        )
        geo.add_cylinder_between(
            bm_nose,
            p_post_top,
            p_guide,
            r0=0.055,
            segs=12 if is_hi else 8,
            bevel_caps=0.005,
            mat_idx=1,
        )
        # Cartela en base del poste (r >= 4.59 m)
        geo.add_beveled_box(
            bm_nose,
            center=(NOSE_CX + 4.690 * ca, NOSE_CY + 4.690 * sa, 0.89),
            dims=(0.20, 0.16, 0.14),
            rot_euler=(0.0, 0.0, a),
            bevel_width=0.004,
            bevel_segments=1,
            mat_idx=6,
        )

    obj_nose = geo.finish_bmesh_to_object(
        "MCH_27_NoseLift_Ring_And_Clamps",
        bm_nose,
        nose_mats,
        coll,
        parent=ctrl_nose,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.5,
    )
    _parent_to_ctrl_preserving_world(obj_nose, ctrl_nose)

    # ==========================================================================
    # 6. BRIDA DE 4 RAMALES DE CABLE DE ACERO NOSECONE (CTRL_NoseLift_Adapter)
    # ==========================================================================
    bm_bridle = bmesh.new()
    bridle_mats = [
        mats["shackle_green"],  # 0 grilletes inferiores de izado
        mats["cast_iron"],      # 1 bulones
        mats["safety_red"],     # 2 chavetas rojas
        mats["wire_rope"],      # 3 cable acero trenzado
        mats["galvanized"],     # 4 guardacabos y casquillos prensados
    ]

    for ang_d in (45.0, 135.0, 225.0, 315.0):
        a = math.radians(ang_d)
        ca, sa = math.cos(a), math.sin(a)
        tan_v = (-sa, ca, 0.0)
        sh_pin = (NOSE_CX + 4.920 * ca, NOSE_CY + 4.920 * sa, 0.94)
        pin_ax_str = "Y" if abs(tan_v[1]) >= abs(tan_v[0]) else "X"
        p_sh_v = Vector(sh_pin)
        p_c1 = Vector((NOSE_CX + 1.28 * ca, NOSE_CY + 1.28 * sa, 3.45))
        b_dir_v = (p_c1 - p_sh_v).normalized()

        _add_forged_bow_shackle(
            bm_bridle,
            pin_center=sh_pin,
            pin_axis=pin_ax_str,
            bow_dir=(b_dir_v.x, b_dir_v.y, b_dir_v.z),
            bow_radius=0.110,
            body_radius=0.030,
            pin_radius=0.034,
            jaw_span=0.168,
            segs_arc=max(8, shackle_arc_segs - 2),
            segs_rad=max(8, shackle_rad_segs - 2),
            mat_bow_idx=0,
            mat_pin_idx=1,
            mat_cotter_idx=2,
        )
        # Ramal inferior de cable desde corona del grillete hasta tensor (Z >= 1.056 m, r >= 4.75 m)
        p_c0 = p_sh_v + b_dir_v * (1.85 * 0.110)
        geo.add_cylinder_between(
            bm_bridle,
            p_c0,
            p_c1,
            r0=0.024,
            segs=rope_segs,
            mat_idx=3,
        )
        # Casquillos prensados en ambos extremos del ramal
        geo.add_cylinder_between(
            bm_bridle,
            p_c0,
            p_c0.lerp(p_c1, 0.06),
            r0=0.034,
            segs=rope_segs,
            bevel_caps=0.003,
            mat_idx=4,
        )
        geo.add_cylinder_between(
            bm_bridle,
            p_c1.lerp(p_c0, 0.06),
            p_c1,
            r0=0.034,
            segs=rope_segs,
            bevel_caps=0.003,
            mat_idx=4,
        )
        # Tramo superior de cable desde tensor hasta placa colectora (R=0.80 -> R=0.22, Z=3.85 -> 4.24)
        p_c2 = Vector((NOSE_CX + 0.80 * ca, NOSE_CY + 0.80 * sa, 3.85))
        p_c3 = Vector((NOSE_CX + 0.22 * ca, NOSE_CY + 0.22 * sa, 4.24))
        geo.add_cylinder_between(
            bm_bridle,
            p_c2,
            p_c3,
            r0=0.024,
            segs=rope_segs,
            mat_idx=3,
        )
        geo.add_cylinder_between(
            bm_bridle,
            p_c2,
            p_c2.lerp(p_c3, 0.14),
            r0=0.034,
            segs=rope_segs,
            bevel_caps=0.003,
            mat_idx=4,
        )

    obj_bridle = geo.finish_bmesh_to_object(
        "MCH_27_NoseLift_Wire_Bridle",
        bm_bridle,
        bridle_mats,
        coll,
        parent=ctrl_nose,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.5,
    )
    _parent_to_ctrl_preserving_world(obj_bridle, ctrl_nose)

    # ==========================================================================
    # 7. TENSORES FORJADOS, PLACA COLECTORA Y GRILLETE GIRATORIO (CTRL_NoseLift_Adapter)
    # ==========================================================================
    bm_turn = bmesh.new()
    turn_mats = [
        mats["caution_yellow"],    # 0 cuerpos de tensores
        mats["chrome_rod"],        # 1 espárragos roscados
        mats["cast_iron"],         # 2 tuercas y célula de carga
        mats["spacex_slate"],      # 3 placa colectora octogonal
        mats["safety_red"],        # 4 grillete giratorio maestro Z=4.500 m
        mats["hmi_screen"],        # 5 visor digital célula carga
    ]

    for ang_d in (45.0, 135.0, 225.0, 315.0):
        a = math.radians(ang_d)
        ca, sa = math.cos(a), math.sin(a)
        p_t0 = Vector((NOSE_CX + 1.28 * ca, NOSE_CY + 1.28 * sa, 3.45))
        p_t1 = Vector((NOSE_CX + 0.80 * ca, NOSE_CY + 0.80 * sa, 3.85))
        # Espárragos roscados cromados
        geo.add_cylinder_between(
            bm_turn,
            p_t0,
            p_t1,
            r0=0.022,
            segs=10 if is_hi else 8,
            mat_idx=1,
        )
        # Cuerpo central hexagonal/cilíndrico del tensor forjado
        geo.add_cylinder_between(
            bm_turn,
            p_t0.lerp(p_t1, 0.20),
            p_t0.lerp(p_t1, 0.80),
            r0=0.048,
            segs=8,
            bevel_caps=0.005,
            mat_idx=0,
        )
        # Contratuercas hexagonales en ambos extremos
        for tf in (0.18, 0.82):
            pc = p_t0.lerp(p_t1, tf)
            dir_v = (p_t1 - p_t0).normalized()
            geo.add_cylinder_between(
                bm_turn,
                pc - dir_v * 0.025,
                pc + dir_v * 0.025,
                r0=0.036,
                segs=6,
                bevel_caps=0.003,
                mat_idx=2,
            )

    # Placa colectora superior + eslabón célula carga + grillete maestro en Z = 4.500 m
    geo.add_cylinder_between(
        bm_turn,
        (NOSE_CX, NOSE_CY, 4.195),
        (NOSE_CX, NOSE_CY, 4.265),
        r0=0.310,
        segs=8,
        bevel_caps=0.008,
        mat_idx=3,
    )
    geo.add_beveled_box(
        bm_turn,
        center=(NOSE_CX, NOSE_CY, 4.335),
        dims=(0.240, 0.220, 0.140),
        bevel_width=0.006,
        bevel_segments=bev_seg,
        mat_idx=2,
    )
    for sy_s in (-0.114, 0.114):
        geo.add_beveled_box(
            bm_turn,
            center=(NOSE_CX, NOSE_CY + sy_s, 4.335),
            dims=(0.120, 0.010, 0.064),
            bevel_width=0.002,
            bevel_segments=1,
            mat_idx=5,
        )
    _add_forged_bow_shackle(
        bm_turn,
        pin_center=(NOSE_CX, NOSE_CY, 4.355),
        pin_axis="Y",
        bow_dir=(0.0, 0.0, 1.0),
        bow_radius=0.065,
        body_radius=0.024,
        pin_radius=0.030,
        jaw_span=0.120,
        segs_arc=shackle_arc_segs,
        segs_rad=shackle_rad_segs,
        mat_bow_idx=4,
        mat_pin_idx=2,
        mat_cotter_idx=4,
    )

    obj_turn = geo.finish_bmesh_to_object(
        "MCH_27_Turnbuckle_Tensioner_Collars",
        bm_turn,
        turn_mats,
        coll,
        parent=ctrl_nose,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=1.0,
    )
    _parent_to_ctrl_preserving_world(obj_turn, ctrl_nose)

    # Grounding exacto Z=0.000 m + deduplicación de materiales
    geo.ground_asset_to_z0(root_obj)
    pbr.deduplicate_materials()

    # Guardia de seguridad WebGL (< 60,000 tris estrictamente)
    if prof == "WEBGL":
        depsgraph = bpy.context.evaluated_depsgraph_get()
        depsgraph.update()
        mesh_objs = [
            o for o in coll.objects
            if o.type == "MESH" and not o.hide_viewport and not o.hide_render
        ]
        total_tris = 0
        for mo in mesh_objs:
            ev = mo.evaluated_get(depsgraph)
            me = ev.to_mesh()
            me.calc_loop_triangles()
            total_tris += len(me.loop_triangles)
            ev.to_mesh_clear()
        if total_tris >= 57000:
            ratio = max(0.40, min(0.94, 52000.0 / float(total_tris)))
            for mo in mesh_objs:
                if len(mo.data.polygons) > 120:
                    mod = mo.modifiers.new(name="WebGL_LOD_Decimate", type="DECIMATE")
                    mod.decimate_type = "COLLAPSE"
                    mod.ratio = ratio
                    mod.use_collapse_triangulate = False

    return coll, root_obj


def _export_glb(glb_path: Path, coll: bpy.types.Collection) -> None:
    pbr.clamp_materials_for_webgl()
    bpy.context.view_layer.update()
    coll_objs = {o.name for o in coll.all_objects}
    for o in bpy.context.view_layer.objects:
        o.select_set(
            o.name in coll_objs
            and not o.hide_viewport
            and not o.hide_render
        )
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
        coll_a, root_a = build_asset(profile="WEBGL")
        _export_glb(glb_path, coll_a)
        a_bounds = geo.compute_hierarchy_bounds(root_a)
        print(
            f"[{ASSET_ID}] Exported Perfil A: {glb_path} | "
            f"bbox={tuple(round(x, 4) for x in a_bounds['size'])}"
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())
