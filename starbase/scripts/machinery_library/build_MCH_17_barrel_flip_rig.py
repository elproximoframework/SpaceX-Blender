#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_17_barrel_flip_rig.py
===============================
Generador paramétrico 100 % original en Python/BMesh (Blender 5.1.2) para:
  MCH_17_barrel_flip_rig — Balancín separador motorizado de volteo controlado 180°
  para secciones barrel y domos 304L de Ø 9.00 m (luz 10.00 m, WLL 100 t).

Perfiles soportados (--profile CINEMA|WEBGL|BOTH, por defecto BOTH):
  - CINEMA (Perfil B): Blender/starbase/machinery_library/W3_domos_prensas/MCH_17_barrel_flip_rig.blend
  - WEBGL  (Perfil A): web_simulador/models/starbase/machinery/MCH_17_barrel_flip_rig.glb
"""

from __future__ import annotations

import argparse
import math
import sys
sys.dont_write_bytecode = True
from pathlib import Path
from typing import Dict, List, Tuple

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

ASSET_ID = "MCH_17_barrel_flip_rig"
FAMILY = "W3"

# Cotas canónicas (asset_specs.py: 10.00 x 2.20 x 4.00 m)
HALF_SPAN_X = 5.000
HALF_DEPTH_Y = 1.100
HEIGHT_Z = 4.000
TRUNNION_X = 4.660
TRUNNION_Z = 1.400
BEAM_Z0 = 2.750
BEAM_Z1 = 3.350  # BEAM_Z0 - TRUNNION_Z = 1.350 m de luz vertical bajo viga
R_BARREL = 4.500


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


def _add_curved_clamp_shoe(
    bm: bmesh.types.BMesh,
    side_sign: float,
    z_center: float,
    arc_half_deg: float,
    arc_h: float,
    radial_thick: float,
    r_grip: float,
    segs_arc: int,
    mat_idx: int,
) -> None:
    """Construye una zapata curva sólida ajustada al radio R_BARREL=4.50 m."""
    # En +X el centro del barrel está en (0, 0), así que el arco va alrededor de θ=0 o θ=π
    theta_center = 0.0 if side_sign > 0 else math.pi
    a0 = theta_center - math.radians(arc_half_deg)
    a1 = theta_center + math.radians(arc_half_deg)
    r_in = r_grip
    r_out = r_grip + radial_thick
    z0 = z_center - 0.5 * arc_h
    z1 = z_center + 0.5 * arc_h

    strips: List[Tuple[bmesh.types.BMVert, bmesh.types.BMVert, bmesh.types.BMVert, bmesh.types.BMVert]] = []
    for i in range(segs_arc + 1):
        a = a0 + (a1 - a0) * (i / segs_arc)
        ca, sa = math.cos(a), math.sin(a)
        strips.append(
            (
                bm.verts.new((r_in * ca, r_in * sa, z0)),
                bm.verts.new((r_out * ca, r_out * sa, z0)),
                bm.verts.new((r_out * ca, r_out * sa, z1)),
                bm.verts.new((r_in * ca, r_in * sa, z1)),
            )
        )
    faces: List[bmesh.types.BMFace] = []
    faces.append(bm.faces.new(strips[0]))
    faces.append(bm.faces.new(list(reversed(strips[-1]))))
    for i in range(segs_arc):
        a_ib, a_ob, a_ot, a_it = strips[i]
        b_ib, b_ob, b_ot, b_it = strips[i + 1]
        faces.append(bm.faces.new((a_ib, b_ib, b_ob, a_ob)))
        faces.append(bm.faces.new((a_ot, b_ot, b_it, a_it)))
        faces.append(bm.faces.new((a_ob, b_ob, b_ot, a_ot)))
        faces.append(bm.faces.new((a_it, b_it, b_ib, a_ib)))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True


def _add_arched_shackle_bow(
    bm: bmesh.types.BMesh,
    center: Tuple[float, float, float],
    bow_radius: float,
    tube_radius: float,
    segs_arc: int,
    segs_rad: int,
    mat_idx: int,
) -> None:
    """Arco superior cerrado para el grillete maestro de 200 t (corona exacta en center.z + bow_radius + tube_radius)."""
    cx, cy, cz = center
    pts: List[Vector] = []
    for i in range(segs_arc + 1):
        ang = math.pi * (i / segs_arc)
        pts.append(Vector((cx + bow_radius * math.cos(ang), cy, cz + bow_radius * math.sin(ang))))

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
            ring.append(bm.verts.new(pt + (u_dir * math.cos(a) + v_dir * math.sin(a)) * tube_radius))
        rings.append(ring)

    faces: List[bmesh.types.BMFace] = []
    faces.append(bm.faces.new(list(reversed(rings[0]))))
    faces.append(bm.faces.new(rings[-1]))
    for i in range(len(rings) - 1):
        ra, rb = rings[i], rings[i + 1]
        for k in range(segs_rad):
            nk = (k + 1) % segs_rad
            faces.append(bm.faces.new((ra[k], ra[nk], rb[nk], rb[k])))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True


def build_asset(profile: str = "CINEMA") -> Tuple[bpy.types.Collection, bpy.types.Object]:
    """Construye MCH_17_barrel_flip_rig en la escena activa."""
    prof = profile.upper()
    geo.setup_metric_scene(clear_scene=True)
    mats = pbr.build_machinery_materials(profile=prof)
    mats["rubber_pad"] = pbr.make_rubber_mat("MCH_Mat_Rubber_Pad", variant="pad", profile=prof)

    coll, root_obj = geo.create_asset_hierarchy(ASSET_ID, clear_existing=False)

    # Controladores CTRL_Empty
    ctrl_hook = geo.create_ctrl_empty(
        "CTRL_MainLift_Hook",
        location=(0.0, 0.0, 3.85),
        coll=coll,
        parent=root_obj,
        display_type="ARROWS",
        size=0.45,
    )
    _add_ctrl_limits(ctrl_hook, rot_limits_deg={"x": (-15.0, 15.0), "y": (-10.0, 10.0), "z": (-180.0, 180.0)})

    ctrl_flip = geo.create_ctrl_empty(
        "CTRL_Flip_Rotate180",
        location=(0.0, 0.0, TRUNNION_Z),
        coll=coll,
        parent=root_obj,
        display_type="CIRCLE",
        size=0.55,
    )
    _add_ctrl_limits(ctrl_flip, rot_limits_deg={"x": (0.0, 180.0), "y": (0.0, 0.0), "z": (0.0, 0.0)})

    ctrl_shoes = geo.create_ctrl_empty(
        "CTRL_ClampingShoes",
        location=(0.0, 0.0, 0.0),  # world Z = TRUNNION_Z (1.40 m) bajo CTRL_Flip_Rotate180
        coll=coll,
        parent=ctrl_flip,
        display_type="ARROWS",
        size=0.45,
    )
    _add_ctrl_limits(ctrl_shoes, loc_limits={"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (-0.18, 0.18)})

    # ==========================================================================
    # 1. CABALLETES DE ESTACIONAMIENTO EN TALLER (Z = 0.000 -> 2.748 m, 0 solape con viga)
    # ==========================================================================
    bm_stands = bmesh.new()
    stand_mats = [
        mats["spacex_slate"],      # 0
        mats["structural_steel"],  # 1
        mats["galvanized"],        # 2
        mats["hazard_stripes"],    # 3
        mats["rubber_pad"],        # 4
    ]

    for sx in (-3.55, 3.55):
        # Dos patines de apoyo por caballete con profundidad exacta Y in [-1.100, +1.100] m
        for sy in (-0.96, 0.96):
            geo.add_beveled_box(bm_stands, (sx, sy, 0.030), (0.96, 0.28, 0.060), bevel_width=0.006, bevel_segments=2, mat_idx=0)
            # Pernos de anclaje / nivelación
            for bx in (-0.36, 0.36):
                geo.add_hex_bolt(bm_stands, (sx + bx, sy, 0.060), normal=(0, 0, 1), bolt_radius=0.020, head_height=0.018, mat_idx=2)
        # Traviesa longitudinal de unión entre patines (Y = -1.06 .. +1.06, Z = 0.12)
        geo.add_structural_beam(
            bm_stands,
            (sx, -1.04, 0.12),
            (sx, 1.04, 0.12),
            profile="RHS",
            height=0.16,
            width=0.18,
            web_t=0.012,
            bevel_width=0.002,
            mat_idx=1,
        )
        # Topes frontales y traseros con franjas de peligro exactos en Y=±1.100 m
        for sy in (-1.075, 1.075):
            geo.add_beveled_box(bm_stands, (sx, sy, 0.12), (0.34, 0.050, 0.18), bevel_width=0.004, bevel_segments=1, mat_idx=3)

        # Dos patas inclinadas en A desde Y=±0.86 hasta cuna superior en Y=±0.32, Z=2.668
        for sy_s in (-1.0, 1.0):
            geo.add_structural_beam(
                bm_stands,
                (sx, sy_s * 0.86, 0.12),
                (sx, sy_s * 0.32, 2.668),
                profile="H",
                height=0.18,
                width=0.16,
                web_t=0.012,
                flange_t=0.016,
                bevel_width=0.0,
                mat_idx=0,
            )
            # Riostra diagonal lateral en X
            geo.add_structural_beam(
                bm_stands,
                (sx - (0.38 if sx > 0 else -0.38), sy_s * 0.92, 0.06),
                (sx, sy_s * 0.48, 1.95),
                profile="RHS",
                height=0.10,
                width=0.10,
                web_t=0.008,
                bevel_width=0.0,
                mat_idx=1,
            )
        # Travesaño intermedio y cuna superior acolchada bajo BEAM_Z0 = 2.750 m (tope Z = 2.748 m)
        geo.add_structural_beam(bm_stands, (sx, -0.60, 1.35), (sx, 0.60, 1.35), profile="C", height=0.14, width=0.08, mat_idx=1)
        geo.add_beveled_box(bm_stands, (sx, 0.0, 2.668), (0.48, 0.86, 0.096), bevel_width=0.006, bevel_segments=2, mat_idx=1)
        for sy_p in (-0.32, 0.32):
            geo.add_beveled_box(bm_stands, (sx, sy_p, 2.732), (0.44, 0.14, 0.032), bevel_width=0.003, bevel_segments=1, mat_idx=4)

    geo.finish_bmesh_to_object(
        "MCH_17_Parking_Trestles",
        bm_stands,
        stand_mats,
        coll,
        parent=root_obj,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.5,
    )

    # ==========================================================================
    # 2. VIGA CAJÓN PRINCIPAL, PATAS VERTICALES RÍGIDAS DE BAJADA (1.35 m) Y HPU
    # ==========================================================================
    bm_beam = bmesh.new()
    beam_mats = [
        mats["caution_yellow"],    # 0 viga principal
        mats["structural_steel"],  # 1 rigidizadores y bridas
        mats["galvanized"],        # 2 tornillería
        mats["hazard_stripes"],    # 3 topes
        mats["wll_plate"],         # 4 placa WLL 100T
        mats["safety_sign"],       # 5 placa seguridad
        mats["miller_blue"],       # 6 HPU
        mats["spacex_white"],      # 7 armario slip-ring
        mats["cast_iron"],         # 8 bombas y reductoras
        mats["brass"],             # 9 racores SAE
        mats["rubber_hose"],       # 10 mangueras catenaria
        mats["hmi_screen"],        # 11 pantalla HMI
        mats["led_amber"],         # 12 baliza
        mats["led_green"],         # 13 LED OK
        mats["rubber_pad"],        # 14 topes goma
    ]

    beam_z_mid = 0.5 * (BEAM_Z0 + BEAM_Z1)  # 3.050 m
    beam_h = BEAM_Z1 - BEAM_Z0              # 0.600 m
    # Platabandas superior/inferior + doble alma formando viga cajón de 9.52 m (X in [-4.76, +4.76])
    beam_len = 9.52
    geo.add_beveled_box(bm_beam, (0.0, 0.0, BEAM_Z0 + 0.025), (beam_len, 0.74, 0.050), bevel_width=0.006, bevel_segments=2, mat_idx=0)
    geo.add_beveled_box(bm_beam, (0.0, 0.0, BEAM_Z1 - 0.025), (beam_len, 0.74, 0.050), bevel_width=0.006, bevel_segments=2, mat_idx=0)
    for sy_w in (-0.28, 0.28):
        geo.add_beveled_box(bm_beam, (0.0, sy_w, beam_z_mid), (beam_len - 0.04, 0.045, beam_h - 0.10), bevel_width=0.004, bevel_segments=1, mat_idx=0)
    # Tapa central de cierre entre almas para efecto sólido robusto
    geo.add_beveled_box(bm_beam, (0.0, 0.0, beam_z_mid), (beam_len - 0.06, 0.52, beam_h - 0.12), bevel_width=0.004, bevel_segments=1, mat_idx=1)

    # 13 pares de rigidizadores verticales exteriores a lo largo de la viga
    for k in range(13):
        rx = -4.20 + k * 0.70
        for sy_s in (-0.33, 0.33):
            geo.add_beveled_box(bm_beam, (rx, sy_s, beam_z_mid), (0.045, 0.08, beam_h - 0.11), bevel_width=0.003, bevel_segments=1, mat_idx=1)

    # Brida central apernada de empalme (X = 0.0)
    geo.add_beveled_box(bm_beam, (0.0, 0.0, beam_z_mid), (0.14, 0.80, beam_h + 0.04), bevel_width=0.006, bevel_segments=2, mat_idx=1)
    for sy_b in (-0.37, 0.37):
        for bz in (BEAM_Z0 + 0.12, beam_z_mid, BEAM_Z1 - 0.12):
            geo.add_hex_bolt(bm_beam, (0.07, sy_b, bz), normal=(1, 0, 0), bolt_radius=0.016, head_height=0.014, mat_idx=2)
            geo.add_hex_bolt(bm_beam, (-0.07, sy_b, bz), normal=(-1, 0, 0), bolt_radius=0.016, head_height=0.014, mat_idx=2)

    # Brazos estabilizadores laterales transversales (Y in [-1.100, +1.100] m) en X = ±1.85 m
    for sx_arm in (-1.85, 1.85):
        geo.add_structural_beam(
            bm_beam,
            (sx_arm, -1.06, beam_z_mid),
            (sx_arm, 1.06, beam_z_mid),
            profile="I",
            height=0.22,
            width=0.16,
            web_t=0.012,
            flange_t=0.016,
            bevel_width=0.0,
            mat_idx=0,
        )
        for sy_cap in (-1.08, 1.08):
            geo.add_beveled_box(bm_beam, (sx_arm, sy_cap, beam_z_mid), (0.24, 0.040, 0.26), bevel_width=0.004, bevel_segments=1, mat_idx=14)

    # Placas WLL 100T y advertencias en ambos lados de la viga
    for sy_p in (-0.382, 0.382):
        geo.add_beveled_box(bm_beam, (-1.05, sy_p, beam_z_mid), (0.95, 0.018, 0.30), bevel_width=0.003, bevel_segments=1, mat_idx=4)
        geo.add_beveled_box(bm_beam, (1.05, sy_p, beam_z_mid), (0.72, 0.018, 0.26), bevel_width=0.003, bevel_segments=1, mat_idx=5)

    # Unidad HPU hidráulica superior (X = -1.05, Z = 3.352 -> 3.632, libre bajo cableado de brida)
    geo.add_beveled_box(bm_beam, (-1.05, 0.0, 3.49), (1.00, 0.56, 0.28), bevel_width=0.008, bevel_segments=2, mat_idx=6)
    geo.add_cylinder_between(bm_beam, (-1.78, 0.0, 3.48), (-1.55, 0.0, 3.48), r0=0.11, segs=14, bevel_caps=0.010, mat_idx=8)
    geo.add_beveled_box(bm_beam, (-0.72, -0.18, 3.66), (0.30, 0.16, 0.06), bevel_width=0.004, bevel_segments=1, mat_idx=9)

    # Armario Slip-Ring (X = +1.05, Z = 3.352 -> 3.640) con HMI y baliza lateral libre de cables
    geo.add_beveled_box(bm_beam, (1.05, 0.0, 3.495), (0.86, 0.50, 0.29), bevel_width=0.008, bevel_segments=2, mat_idx=7)
    geo.add_beveled_box(bm_beam, (1.05, -0.255, 3.50), (0.34, 0.018, 0.18), bevel_width=0.003, bevel_segments=1, mat_idx=11)
    # Baliza LED ámbar + verde en esquina frontal del armario (Y = -0.18, libre de cables Y = ±0.06)
    geo.add_cylinder_between(bm_beam, (1.34, -0.18, 3.64), (1.34, -0.18, 3.70), r0=0.038, segs=12, mat_idx=13)
    geo.add_cylinder_between(bm_beam, (1.34, -0.18, 3.70), (1.34, -0.18, 3.76), r0=0.038, segs=12, mat_idx=12)

    # Tendido simétrico de mangueras hidráulicas en catenaria en Y = ±0.24 (libre de orejetas en Y = ±0.15)
    for side_s, x_start in ((-1.0, -1.55), (1.0, -0.58)):
        x_end = side_s * 4.55
        for y_off in (-0.24, 0.24):
            geo.add_catenary_hose(
                bm_beam,
                (x_start, y_off, 3.46),
                (x_end, y_off, 3.42),
                sag=0.030,
                radius=0.015,
                segs_length=14,
                segs_radial=8,
                add_fittings=True,
                mat_hose_idx=10,
                mat_fitting_idx=9,
            )
    # Abrazaderas guía de manguera sobre la platabanda superior (Z=3.38)
    for cx_clamp in (-3.80, -2.40, 2.40, 3.80):
        geo.add_beveled_box(bm_beam, (cx_clamp, 0.0, 3.375), (0.08, 0.56, 0.045), bevel_width=0.004, bevel_segments=1, mat_idx=1)

    # Patas rígidas verticales de bajada (X in [±4.76, ±4.96]) + reductoras extremas hasta X = ±5.000 m
    for side_s in (-1.0, 1.0):
        # Pata vertical exterior descendente desde BEAM_Z1=3.350 hasta Z=1.140 m (totalmente fuera de X=±4.760)
        geo.add_beveled_box(bm_beam, (side_s * 4.860, 0.0, 2.245), (0.200, 0.60, 2.210), bevel_width=0.008, bevel_segments=2, mat_idx=0)
        # Cartela de refuerzo superior en cabecera de pata
        geo.add_beveled_box(bm_beam, (side_s * 4.860, 0.0, 3.38), (0.24, 0.64, 0.06), bevel_width=0.004, bevel_segments=1, mat_idx=3)
        # Carcasa reductora montada en cara exterior de la pata de bajada (X in [±4.84, ±4.98], Z in [1.30, 2.34])
        geo.add_beveled_box(bm_beam, (side_s * 4.910, 0.0, 1.82), (0.14, 0.56, 1.04), bevel_width=0.008, bevel_segments=2, mat_idx=8)
        # Brida circular apernada de rodamiento en cara interior de la pata (X = ±4.750 -> [4.740, 4.760], pernos >= 4.726)
        geo.add_flanged_bolt_ring(
            bm_beam,
            center=(side_s * 4.750, 0.0, TRUNNION_Z),
            normal=(-side_s, 0.0, 0.0),
            flange_od=0.42,
            flange_id=0.24,
            flange_thick=0.020,
            pcd=0.33,
            bolt_count=8,
            bolt_radius=0.012,
            add_nuts=False,
            segs_ring=20,
            mat_flange_idx=1,
            mat_bolt_idx=2,
        )
        # Motor eléctrico de freno 15 kW sobresaliendo exteriormente hasta exacto ±5.000 m
        geo.add_cylinder_between(
            bm_beam,
            (side_s * 4.950, 0.0, 1.96),
            (side_s * HALF_SPAN_X, 0.0, 1.96),
            r0=0.16,
            segs=16,
            bevel_caps=0.012,
            mat_idx=6,
        )

    geo.finish_bmesh_to_object(
        "MCH_17_Spreader_Beam_And_Drives",
        bm_beam,
        beam_mats,
        coll,
        parent=root_obj,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.5,
    )

    # ==========================================================================
    # 3. BRIDA SUPERIOR DE IZADO Y GRILLETE MAESTRO 200T (CTRL_MainLift_Hook Z=3.85 -> 4.000 m)
    # ==========================================================================
    bm_hook = bmesh.new()
    hook_mats = [
        mats["wire_rope"],        # 0
        mats["safety_red"],       # 1
        mats["chrome_rod"],       # 2
        mats["structural_steel"], # 3
        mats["galvanized"],       # 4
    ]

    # Orejetas asentadas limpiamente SOBRE BEAM_Z1 = 3.350 m (Z_min = 3.352 m -> 0 solape con viga)
    for sx in (-3.05, 3.05):
        geo.add_beveled_box(bm_hook, (sx, 0.0, 3.368), (0.38, 0.28, 0.032), bevel_width=0.004, bevel_segments=1, mat_idx=3)
        for sy_lug in (-0.10, 0.10):
            geo.add_beveled_box(bm_hook, (sx, sy_lug, 3.48), (0.32, 0.052, 0.20), bevel_width=0.006, bevel_segments=2, mat_idx=3)
        geo.add_cylinder_between(bm_hook, (sx, -0.17, 3.53), (sx, 0.17, 3.53), r0=0.038, segs=12, bevel_caps=0.006, mat_idx=2)
        # Doble eslinga de cable de acero Ø 44 mm convergiendo al bloque central (Z >= 3.68 m sobre HPU/Armario)
        for sy_s in (-0.055, 0.055):
            geo.add_cylinder_between(bm_hook, (sx, sy_s, 3.53), (sx * 0.11, sy_s, 3.78), r0=0.022, segs=10, mat_idx=0)
            # Casquillo prensado inferior y superior
            geo.add_cylinder_between(bm_hook, (sx, sy_s, 3.53), (sx * 0.90, sy_s, 3.56), r0=0.032, segs=10, mat_idx=4)
            geo.add_cylinder_between(bm_hook, (sx * 0.18, sy_s, 3.75), (sx * 0.11, sy_s, 3.78), r0=0.032, segs=10, mat_idx=4)

    # Cabezal central de izado + celda de carga + grillete maestro rojo (pivote Z=3.85 m, corona Z=4.000 m)
    geo.add_beveled_box(bm_hook, (0.0, 0.0, 3.76), (0.82, 0.22, 0.14), bevel_width=0.008, bevel_segments=2, mat_idx=3)
    geo.add_cylinder_between(bm_hook, (-0.28, -0.14, 3.76), (-0.28, 0.14, 3.76), r0=0.036, segs=12, mat_idx=2)
    geo.add_cylinder_between(bm_hook, (0.28, -0.14, 3.76), (0.28, 0.14, 3.76), r0=0.036, segs=12, mat_idx=2)
    # Bulón maestro del grillete en Z=3.850 m + arco subiendo a Z = 3.850 + 0.115 + 0.035 = 4.000 m
    geo.add_cylinder_between(bm_hook, (-0.16, 0.0, 3.850), (0.16, 0.0, 3.850), r0=0.042, segs=14, bevel_caps=0.006, mat_idx=2)
    _add_arched_shackle_bow(bm_hook, (0.0, 0.0, 3.850), bow_radius=0.115, tube_radius=0.035, segs_arc=16, segs_rad=12, mat_idx=1)

    obj_hook = geo.finish_bmesh_to_object(
        "MCH_17_Bridle_And_Master_Shackle",
        bm_hook,
        hook_mats,
        coll,
        parent=ctrl_hook,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.5,
    )
    _parent_to_ctrl_preserving_world(obj_hook, ctrl_hook)

    # ==========================================================================
    # 4. ROTADORES 180°, CORONAS DENTADAS Y YUGOS EN C (CTRL_Flip_Rotate180, Z=1.400 m)
    # ==========================================================================
    bm_flip = bmesh.new()
    flip_mats = [
        mats["caution_yellow"],    # 0 yugo en C
        mats["structural_steel"],  # 1 plato indexado / traviesa / orejetas inferiores
        mats["cast_iron"],         # 2 corona dentada
        mats["chrome_rod"],        # 3 eje muñón y pasadores de bloqueo Ø 52 mm
        mats["wire_rope"],         # 4 eslingas auxiliares de retención
    ]

    for side_s in (-1.0, 1.0):
        # Eje muñón rotatorio en X in [4.585, 4.758] (pasa libre por taladro R=0.120 de la brida)
        geo.add_cylinder_between(
            bm_flip,
            (side_s * 4.585, 0.0, TRUNNION_Z),
            (side_s * 4.758, 0.0, TRUNNION_Z),
            r0=0.095,
            segs=16,
            bevel_caps=0.01,
            mat_idx=3,
        )
        # Corona dentada de giro en X = ±4.692 (X in [4.670, 4.714], libre de pernos brida X >= 4.726)
        geo.add_gear_or_sprocket(
            bm_flip,
            center=(side_s * 4.692, 0.0, TRUNNION_Z),
            axis=(1.0, 0.0, 0.0),
            pitch_radius=0.24,
            teeth=22,
            thickness=0.044,
            bore_radius=0.095,
            hub_radius=0.130,
            mat_idx=2,
        )
        # Plato perforado de indexado + pasador mecánico Ø 50 mm (0°/90°/180°, X <= 4.715)
        geo.add_cylinder_between(
            bm_flip,
            (side_s * 4.650, 0.0, TRUNNION_Z),
            (side_s * 4.666, 0.0, TRUNNION_Z),
            r0=0.17,
            segs=18,
            mat_idx=1,
        )
        geo.add_cylinder_between(
            bm_flip,
            (side_s * 4.628, -0.14, TRUNNION_Z),
            (side_s * 4.714, -0.14, TRUNNION_Z),
            r0=0.024,
            segs=10,
            mat_idx=3,
        )

        # Yugo compacto en C (X in [4.585, 4.645] >= 4.580 m, Z in [0.71, 1.43] -> radio giro <= 0.72 m)
        geo.add_beveled_box(bm_flip, (side_s * 4.615, 0.0, 1.070), (0.060, 0.36, 0.72), bevel_width=0.008, bevel_segments=2, mat_idx=0)
        # Traviesa inferior del yugo + orejeta inferior para eslingas MegaBay (L >= 4.8 m)
        geo.add_beveled_box(bm_flip, (side_s * 4.615, 0.0, 0.740), (0.070, 0.42, 0.100), bevel_width=0.006, bevel_segments=2, mat_idx=1)
        geo.add_beveled_box(bm_flip, (side_s * 4.615, 0.0, 0.655), (0.060, 0.14, 0.070), bevel_width=0.004, bevel_segments=1, mat_idx=1)
        geo.add_cylinder_between(bm_flip, (side_s * 4.580, 0.0, 0.650), (side_s * 4.650, 0.0, 0.650), r0=0.022, segs=10, mat_idx=3)
        # Tirantes de cable auxiliares entre cabeza del yugo y traviesa inferior
        for sy_c in (-0.15, 0.15):
            geo.add_cylinder_between(bm_flip, (side_s * 4.615, sy_c, TRUNNION_Z), (side_s * 4.615, sy_c, 0.78), r0=0.014, segs=8, mat_idx=4)

    obj_flip = geo.finish_bmesh_to_object(
        "MCH_17_Trunnion_Yokes_And_Gears",
        bm_flip,
        flip_mats,
        coll,
        parent=ctrl_flip,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.5,
    )
    _parent_to_ctrl_preserving_world(obj_flip, ctrl_flip)

    # ==========================================================================
    # 5. MORDAZAS CURVAS ACOLCHADAS Ø 9.00 m Y CILINDROS DE APRIETE (CTRL_ClampingShoes)
    # ==========================================================================
    bm_shoes = bmesh.new()
    shoe_mats = [
        mats["caution_yellow"],    # 0 cuerpo zapata
        mats["rubber_pad"],        # 1 forro de caucho vulcanizado 40 mm
        mats["chrome_rod"],        # 2 vástago cilindro
        mats["cast_iron"],         # 3 collarín
        mats["brass"],             # 4 puertos SAE
        mats["structural_steel"],  # 5 guía
    ]

    for side_s in (-1.0, 1.0):
        # Zapata curva de acero en R=4.5415..4.5775 m (sin solapar yugo en X=4.580)
        # + forro de caucho vulcanizado 40 mm en R=4.5015..4.5415 m (asiento limpio en Ø 9.00 m)
        _add_curved_clamp_shoe(
            bm_shoes,
            side_sign=side_s,
            z_center=1.01,
            arc_half_deg=6.5,
            arc_h=0.44,
            radial_thick=0.036,
            r_grip=R_BARREL + 0.0415,
            segs_arc=16,
            mat_idx=0,
        )
        _add_curved_clamp_shoe(
            bm_shoes,
            side_sign=side_s,
            z_center=1.01,
            arc_half_deg=6.3,
            arc_h=0.40,
            radial_thick=0.040,
            r_grip=R_BARREL + 0.0015,
            segs_arc=16,
            mat_idx=1,
        )
        # Dos cilindros hidráulicos verticales de apriete por mordaza (X <= 4.578 m, libre de yugo)
        for sy_cyl in (-0.16, 0.16):
            geo.add_hydraulic_cylinder(
                bm_shoes,
                p_base=(side_s * 4.558, sy_cyl, 1.22),
                p_tip=(side_s * 4.558, sy_cyl, 0.84),
                bore_radius=0.020,
                rod_radius=0.011,
                barrel_ratio=0.58,
                add_ports=True,
                add_clevis=True,
                segs=10,
                mat_barrel_idx=0,
                mat_rod_idx=2,
                mat_collar_idx=3,
                mat_brass_idx=4,
            )

    obj_shoes = geo.finish_bmesh_to_object(
        "MCH_17_Clamping_Shoes_And_Pads",
        bm_shoes,
        shoe_mats,
        coll,
        parent=ctrl_shoes,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=1.0,
    )
    _parent_to_ctrl_preserving_world(obj_shoes, ctrl_shoes)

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
        print(f"[{ASSET_ID}] Saved Perfil B: {blend_path} | bbox={tuple(round(x, 4) for x in b_bounds['size'])}")

    if args.profile in ("WEBGL", "BOTH"):
        _, root_a = build_asset(profile="WEBGL")
        _export_glb(glb_path)
        a_bounds = geo.compute_hierarchy_bounds(root_a)
        print(f"[{ASSET_ID}] Exported Perfil A: {glb_path} | bbox={tuple(round(x, 4) for x in a_bounds['size'])}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
