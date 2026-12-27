#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_09_eoats_welding_kit.py
=================================
Parametric Cinema Hero (Perfil B) & WebGL (Perfil A) builder for
`MCH_09_eoats_welding_kit` (`MCH_09a..d` + 4-bay docking rack) in Blender 5.1.2.

100% original procedural BMesh modeling:
- 4 modular sub-EOATs in `ASSET_MCH_09a..d` child collections under `ASSET_MCH_09_eoats_welding_kit`:
  1. `MCH_09a_stringer_laser`: Stringer laser-hybrid head, seam tracker, air knife & dual wire feeder
  2. `MCH_09b_dome_tig_laser`: Orbital dome TIG/laser head, AVC slide, ceramic cup & trailing purge shield
  3. `MCH_09c_tps_stud_welder`: TPS pin/stud welding gun, ceramic ferrule magazine & ground return shoes
  4. `MCH_09d_tps_vacuum_gripper`: 6-cup bellows TPS tile vacuum gripper, Venturi manifold & stereo cameras
- Each sub-EOAT has an unparented `<sub_id>_Root` Empty (`parent=None`), local mating face at `Z = 0.000 m`,
  tool extending along `+Z`, and shared ISO-9409-1-160-4-M10 flange (`OD 200 mm`, `PCD 160 mm`, `8x M10`,
  `100 mm` pilot bore, `+X` index pin) matching `MCH_08_robot_6axis_base`.
- 4-bay quick-change docking & calibration rack (`2.40 x 1.20 x 1.10 m`) under `MCH_09_eoats_welding_kit_Root`.
- In saved `.blend`, `<sub_id>_Root` Empties rest at `(0, 0, 0)` (passing `test_t3_w1_mch09_subroot_mating_face_z0`
  and `machinery_loader` J6 coupling cleanly without animation keyframes), while during QA sheet rendering
  and Perfil A `.glb` export they are cleanly docked into the 4 rack bays (`X = -0.84, -0.28, +0.28, +0.84`,
  `Z = 0.20 m`) with zero overlap.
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
from mathutils import Vector

_HERE = Path(__file__).resolve().parent
_SCRIPTS_DIR = _HERE.parent
for _p in (str(_SCRIPTS_DIR), str(_HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import config_paths  # noqa: E402
import machinery_geo_utils as geo  # noqa: E402
import machinery_pbr_kit as pbr  # noqa: E402

ASSET_ID = "MCH_09_eoats_welding_kit"
COLLECTION_NAME = f"ASSET_{ASSET_ID}"
ROOT_NAME = f"{ASSET_ID}_Root"

SUB_EOAT_RACK_BAYS: Dict[str, Tuple[float, float, float]] = {
    "MCH_09a_stringer_laser": (-0.84, 0.0, 0.20),
    "MCH_09b_dome_tig_laser": (-0.28, 0.0, 0.20),
    "MCH_09c_tps_stud_welder": (0.28, 0.0, 0.20),
    "MCH_09d_tps_vacuum_gripper": (0.84, 0.0, 0.20),
}


def _tier_params(profile: str) -> Dict[str, int | float | bool]:
    if profile.upper() == "WEBGL":
        return {
            "cyl_segs": 12,
            "ring_segs": 18,
            "hose_len_segs": 8,
            "hose_rad_segs": 6,
            "bevel_segs": 1,
            "bellows_folds": 2,
        }
    return {
        "cyl_segs": 22,
        "ring_segs": 28,
        "hose_len_segs": 14,
        "hose_rad_segs": 10,
        "bevel_segs": 2,
        "bellows_folds": 3,
    }


def _add_hollow_ring(
    bm: bmesh.types.BMesh,
    center: Tuple[float, float, float],
    normal: Tuple[float, float, float],
    outer_r: float,
    inner_r: float,
    thickness: float,
    segs: int,
    mat_idx: int,
) -> None:
    n = Vector(normal).normalized()
    ref = Vector((1.0, 0.0, 0.0)) if abs(n.x) < 0.9 else Vector((0.0, 1.0, 0.0))
    u = n.cross(ref).normalized()
    v = n.cross(u).normalized()
    c = Vector(center)
    p_bot = c - n * (0.5 * thickness)
    p_top = c + n * (0.5 * thickness)

    ob, ot, ib, it = [], [], [], []
    for k in range(segs):
        ang = (2.0 * math.pi * k) / segs
        d = u * math.cos(ang) + v * math.sin(ang)
        ob.append(bm.verts.new(p_bot + d * outer_r))
        ot.append(bm.verts.new(p_top + d * outer_r))
        ib.append(bm.verts.new(p_bot + d * inner_r))
        it.append(bm.verts.new(p_top + d * inner_r))

    faces = []
    for k in range(segs):
        nk = (k + 1) % segs
        faces.append(bm.faces.new((ob[k], ob[nk], ot[nk], ot[k])))
        faces.append(bm.faces.new((ib[nk], ib[k], it[k], it[nk])))
        faces.append(bm.faces.new((ot[k], ot[nk], it[nk], it[k])))
        faces.append(bm.faces.new((ob[nk], ob[k], ib[k], ib[nk])))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx


def _add_eoat_iso_mating_collar(
    bm: bmesh.types.BMesh,
    segs: int,
    bev_segs: int,
    mat_flange_idx: int,
    mat_collar_idx: int,
    mat_bolt_idx: int,
    mat_brass_idx: int,
) -> None:
    """Shared ISO-9409-1-160-4-M10 EOAT mating plate at local Z=0.000 m, tool along +Z, index pin at +X."""
    # Main ISO flange ring (Z = 0.000 .. 0.022 m)
    _add_hollow_ring(
        bm,
        center=(0.0, 0.0, 0.011),
        normal=(0.0, 0.0, 1.0),
        outer_r=0.100,
        inner_r=0.050,
        thickness=0.022,
        segs=segs,
        mat_idx=mat_flange_idx,
    )
    # 8x M10 socket bolts at 22.5 + k*45 deg on PCD 160 mm
    for k in range(8):
        ang = math.radians(22.5 + 45.0 * k)
        bx = 0.080 * math.cos(ang)
        by = 0.080 * math.sin(ang)
        geo.add_hex_bolt(
            bm,
            pos=(bx, by, 0.0222),
            normal=(0.0, 0.0, 1.0),
            bolt_radius=0.0085,
            head_height=0.009,
            shank_len=0.0,
            with_washer=True,
            with_nut=False,
            mat_idx=mat_bolt_idx,
        )
    # +X index dowel bushing/pin marker at (0.080, 0, 0.022..0.036)
    geo.add_cylinder_between(
        bm, (0.080, 0.0, 0.022), (0.080, 0.0, 0.036), r0=0.007, segs=10, bevel_caps=0.001, mat_idx=mat_brass_idx
    )
    # Quick-change / breakaway pneumatic lock housing (Z = 0.022 .. 0.085 m)
    geo.add_cylinder_between(
        bm, (0.0, 0.0, 0.022), (0.0, 0.0, 0.085), r0=0.088, r1=0.084, segs=segs, bevel_caps=0.004, mat_idx=mat_collar_idx
    )
    # Side pass-through electrical & pneumatic quick-coupler blocks (+Y / -Y)
    geo.add_beveled_box(
        bm, (0.0, 0.095, 0.055), (0.068, 0.032, 0.044), bevel_width=0.003, bevel_segments=bev_segs, mat_idx=mat_collar_idx
    )
    geo.add_cylinder_between(
        bm, (0.015, 0.111, 0.055), (0.015, 0.132, 0.055), r0=0.009, segs=8, bevel_caps=0.001, mat_idx=mat_brass_idx
    )
    geo.add_cylinder_between(
        bm, (-0.015, 0.111, 0.055), (-0.015, 0.132, 0.055), r0=0.009, segs=8, bevel_caps=0.001, mat_idx=mat_brass_idx
    )


def _build_mch09a_stringer_laser(
    parent_coll: bpy.types.Collection,
    mats: Sequence[bpy.types.Material],
    tp: Dict[str, int | float | bool],
) -> Tuple[bpy.types.Collection, bpy.types.Object]:
    sub_id = "MCH_09a_stringer_laser"
    sub_coll = geo.ensure_collection(f"ASSET_{sub_id}", parent=parent_coll)
    sub_root = geo.create_ctrl_empty(f"{sub_id}_Root", location=(0.0, 0.0, 0.0), coll=sub_coll, parent=None, size=0.22)
    geo.create_ctrl_empty(sub_id, location=(0.0, 0.0, 0.0), coll=sub_coll, parent=sub_root, size=0.10)
    ctrl_focus = geo.create_ctrl_empty("CTRL_09a_Optics_FocusZ", location=(0.0, 0.0, 0.56), coll=sub_coll, parent=sub_root, size=0.14)

    cyl_s = int(tp["cyl_segs"])
    ring_s = int(tp["ring_segs"])
    bev_s = int(tp["bevel_segs"])

    # Main body & seam tracker & wire feeder
    bm = bmesh.new()
    _add_eoat_iso_mating_collar(bm, ring_s, bev_s, mat_flange_idx=4, mat_collar_idx=0, mat_bolt_idx=3, mat_brass_idx=5)

    # Structural mounting spine bracket (Z = 0.085 .. 0.42)
    geo.add_beveled_box(bm, (0.0, 0.0, 0.24), (0.14, 0.13, 0.30), bevel_width=0.006, bevel_segments=bev_s, mat_idx=1)
    # Upper fiber-laser collimator & finned cooling barrel (angled slightly toward +X=0.05)
    geo.add_cylinder_between(bm, (0.0, 0.0, 0.10), (0.03, 0.0, 0.46), r0=0.048, segs=cyl_s, bevel_caps=0.004, mat_idx=0)
    geo.add_cylinder_between(bm, (-0.01, 0.0, 0.06), (-0.04, -0.05, 0.16), r0=0.022, segs=10, bevel_caps=0.002, mat_idx=5)
    # Armored top fiber-optic feed umbilical
    geo.add_catenary_hose(
        bm, (-0.04, -0.05, 0.15), (-0.02, -0.10, 0.38),
        sag=0.04, radius=0.012, segs_length=int(tp["hose_len_segs"]), segs_radial=int(tp["hose_rad_segs"]),
        mat_hose_idx=7, mat_fitting_idx=5,
    )
    # Dual brass chilled-water cooling manifolds
    for yp in (-0.075, 0.075):
        geo.add_beveled_box(bm, (0.01, yp, 0.32), (0.05, 0.025, 0.08), bevel_width=0.002, bevel_segments=1, mat_idx=5)
        geo.add_catenary_hose(
            bm, (0.01, yp, 0.28), (0.01, yp, 0.12),
            sag=0.025, radius=0.008, segs_length=8, segs_radial=6, mat_hose_idx=7, mat_fitting_idx=5,
        )
    # Forward +X Laser Triangulation Seam-Tracking Sensor (Z = 0.36 .. 0.64)
    geo.add_beveled_box(bm, (0.11, 0.0, 0.44), (0.14, 0.07, 0.045), bevel_width=0.003, bevel_segments=1, mat_idx=1)
    geo.add_beveled_box(bm, (0.16, 0.0, 0.54), (0.08, 0.08, 0.16), bevel_width=0.005, bevel_segments=bev_s, mat_idx=0)
    geo.add_cylinder_between(bm, (0.16, 0.0, 0.62), (0.14, 0.0, 0.655), r0=0.022, segs=12, bevel_caps=0.002, mat_idx=12)
    geo.add_cylinder_between(bm, (0.19, 0.02, 0.57), (0.205, 0.02, 0.57), r0=0.008, segs=8, mat_idx=11)

    # -X Dual-Drive Wire Feeder + Twin Wire Guide Tubes (Z = 0.16 .. 0.78)
    geo.add_beveled_box(bm, (-0.12, 0.0, 0.28), (0.11, 0.12, 0.14), bevel_width=0.005, bevel_segments=bev_s, mat_idx=1)
    geo.add_cylinder_between(bm, (-0.12, -0.07, 0.28), (-0.12, -0.13, 0.28), r0=0.036, segs=cyl_s, bevel_caps=0.003, mat_idx=3)
    for wy in (-0.025, 0.025):
        geo.add_catenary_hose(
            bm, (-0.12, wy, 0.35), (-0.01, wy * 0.6, 0.72),
            sag=0.035, radius=0.007, segs_length=int(tp["hose_len_segs"]), segs_radial=6,
            mat_hose_idx=5, mat_fitting_idx=6,
        )
    # Cross-jet air knife & safety warning label
    geo.add_beveled_box(bm, (0.04, 0.0, 0.50), (0.12, 0.09, 0.045), bevel_width=0.003, bevel_segments=1, mat_idx=3)
    geo.add_beveled_box(bm, (0.0, -0.068, 0.24), (0.09, 0.006, 0.06), bevel_width=0.001, bevel_segments=1, mat_idx=14)
    geo.finish_bmesh_to_object(f"{sub_id}_Body", bm, mats, sub_coll, parent=sub_root, uv_scale=1.2)

    # Focusing Nozzle Tip (under CTRL_09a_Optics_FocusZ)
    bm_tip = bmesh.new()
    geo.add_cylinder_between(bm_tip, (0.03, 0.0, -0.10), (0.045, 0.0, 0.08), r0=0.042, r1=0.028, segs=cyl_s, bevel_caps=0.003, mat_idx=1)
    geo.add_cylinder_between(bm_tip, (0.045, 0.0, 0.08), (0.060, 0.0, 0.260), r0=0.024, r1=0.007, segs=cyl_s, bevel_caps=0.002, mat_idx=6)
    geo.finish_bmesh_to_object(f"{sub_id}_FocusNozzle", bm_tip, mats, sub_coll, parent=ctrl_focus, uv_scale=1.5)

    return sub_coll, sub_root


def _build_mch09b_dome_tig_laser(
    parent_coll: bpy.types.Collection,
    mats: Sequence[bpy.types.Material],
    tp: Dict[str, int | float | bool],
) -> Tuple[bpy.types.Collection, bpy.types.Object]:
    sub_id = "MCH_09b_dome_tig_laser"
    sub_coll = geo.ensure_collection(f"ASSET_{sub_id}", parent=parent_coll)
    sub_root = geo.create_ctrl_empty(f"{sub_id}_Root", location=(0.0, 0.0, 0.0), coll=sub_coll, parent=None, size=0.22)
    geo.create_ctrl_empty(sub_id, location=(0.0, 0.0, 0.0), coll=sub_coll, parent=sub_root, size=0.10)
    ctrl_orbit = geo.create_ctrl_empty("CTRL_09b_Torch_OrbitZ", location=(0.0, 0.0, 0.11), coll=sub_coll, parent=sub_root, size=0.14)

    cyl_s = int(tp["cyl_segs"])
    ring_s = int(tp["ring_segs"])
    bev_s = int(tp["bevel_segs"])

    # Base Flange + Motorized Orbital Indexing Ring (Z = 0.00 .. 0.11)
    bm_base = bmesh.new()
    _add_eoat_iso_mating_collar(bm_base, ring_s, bev_s, mat_flange_idx=4, mat_collar_idx=0, mat_bolt_idx=3, mat_brass_idx=5)
    _add_hollow_ring(bm_base, (0.0, 0.0, 0.098), (0.0, 0.0, 1.0), 0.086, 0.045, 0.026, ring_s, mat_idx=1)
    # Orbital drive pinion housing + encoder plug
    geo.add_beveled_box(bm_base, (-0.092, 0.0, 0.095), (0.042, 0.056, 0.045), bevel_width=0.003, bevel_segments=bev_s, mat_idx=1)
    geo.finish_bmesh_to_object(f"{sub_id}_BaseCollar", bm_base, mats, sub_coll, parent=sub_root, uv_scale=1.2)

    # Orbiting AVC Slide + GTAW/TIG Torch + Trailing Purge Shield (under CTRL_09b_Torch_OrbitZ, local Z=0 -> world Z=0.11)
    bm = bmesh.new()
    # AVC dovetail baseplate + twin chrome guide rods + carriage + bolted end caps
    geo.add_beveled_box(bm, (0.0, 0.0, 0.14), (0.072, 0.118, 0.25), bevel_width=0.005, bevel_segments=bev_s, mat_idx=0)
    geo.add_beveled_box(bm, (0.032, 0.0, 0.18), (0.030, 0.092, 0.12), bevel_width=0.004, bevel_segments=bev_s, mat_idx=1)
    for ry in (-0.042, 0.042):
        geo.add_cylinder_between(bm, (0.036, ry, 0.02), (0.036, ry, 0.26), r0=0.009, segs=10, bevel_caps=0.001, mat_idx=2)
    for ez in (0.02, 0.26):
        geo.add_beveled_box(bm, (0.015, 0.0, ez), (0.088, 0.124, 0.022), bevel_width=0.003, bevel_segments=1, mat_idx=1)
        for bx in (-0.015, 0.040):
            for by in (-0.044, 0.044):
                geo.add_hex_bolt(bm, (bx, by, ez + 0.011), normal=(0.0, 0.0, 1.0), bolt_radius=0.0055, head_height=0.005, mat_idx=3)
    # Central ball-screw lead shaft
    geo.add_cylinder_between(bm, (0.04, 0.0, 0.02), (0.04, 0.0, 0.28), r0=0.011, segs=10, mat_idx=2)
    # Stepper motor + cooling fins on AVC slide
    geo.add_beveled_box(bm, (-0.068, 0.0, 0.07), (0.068, 0.068, 0.088), bevel_width=0.004, bevel_segments=bev_s, mat_idx=1)
    for fz in (0.042, 0.060, 0.078, 0.096):
        geo.add_beveled_box(bm, (-0.068, 0.0, fz), (0.074, 0.074, 0.006), bevel_width=0.001, bevel_segments=1, mat_idx=3)
    geo.add_cylinder_between(bm, (0.0, 0.065, 0.14), (0.0, 0.082, 0.14), r0=0.010, segs=8, mat_idx=10)
    # Safety placard on AVC housing
    geo.add_beveled_box(bm, (0.0, -0.062, 0.14), (0.048, 0.005, 0.065), bevel_width=0.001, bevel_segments=1, mat_idx=14)

    # GTAW/TIG Torch Barrel + Cooling Collar + Back Cap + Stepped Alumina Ceramic Cup + Tungsten Tip (world Z = 0.78)
    geo.add_cylinder_between(bm, (0.03, 0.0, 0.26), (0.05, 0.0, 0.52), r0=0.028, r1=0.022, segs=cyl_s, bevel_caps=0.003, mat_idx=6)
    geo.add_cylinder_between(bm, (0.036, 0.0, 0.34), (0.042, 0.0, 0.44), r0=0.033, segs=cyl_s, bevel_caps=0.003, mat_idx=5)
    # Rear tungsten back-cap
    geo.add_cylinder_between(bm, (0.03, 0.0, 0.26), (0.015, 0.0, 0.16), r0=0.014, r1=0.010, segs=10, bevel_caps=0.002, mat_idx=1)
    # Stepped alumina/ceramic gas-lens cup (spacex_white) + brass collet nut
    geo.add_cylinder_between(bm, (0.05, 0.0, 0.50), (0.052, 0.0, 0.54), r0=0.026, segs=cyl_s, bevel_caps=0.002, mat_idx=5)
    geo.add_cylinder_between(bm, (0.052, 0.0, 0.54), (0.055, 0.0, 0.625), r0=0.024, r1=0.015, segs=cyl_s, bevel_caps=0.002, mat_idx=16)
    # Sharp tungsten electrode tip reaching local Z = 0.670 (world Z = 0.780 m)
    geo.add_cylinder_between(bm, (0.055, 0.0, 0.625), (0.058, 0.0, 0.670), r0=0.003, r1=0.001, segs=8, mat_idx=3)

    # Contoured 304L Trailing Purge Shield Shoe (-X behind torch) with bolted clamp bar
    geo.add_beveled_box(bm, (-0.06, 0.0, 0.54), (0.14, 0.075, 0.065), bevel_width=0.004, bevel_segments=bev_s, mat_idx=4)
    geo.add_beveled_box(bm, (-0.06, 0.0, 0.505), (0.11, 0.055, 0.016), bevel_width=0.002, bevel_segments=1, mat_idx=5)
    for bx in (-0.10, -0.02):
        geo.add_hex_bolt(bm, (bx, 0.0, 0.573), normal=(0.0, 0.0, 1.0), bolt_radius=0.005, head_height=0.005, mat_idx=3)
    for hy in (-0.022, 0.022):
        geo.add_catenary_hose(
            bm, (-0.04, hy, 0.28), (-0.08, hy, 0.51),
            sag=0.03, radius=0.009, segs_length=int(tp["hose_len_segs"]), segs_radial=6,
            mat_hose_idx=7, mat_fitting_idx=5,
        )
    # Offset laser-assist optics barrel (+X side) + cold-wire feed guide + clamp blocks
    geo.add_beveled_box(bm, (0.07, 0.03, 0.28), (0.08, 0.05, 0.04), bevel_width=0.002, bevel_segments=1, mat_idx=1)
    geo.add_cylinder_between(bm, (0.11, 0.05, 0.22), (0.07, 0.02, 0.56), r0=0.020, segs=12, bevel_caps=0.002, mat_idx=1)
    geo.add_cylinder_between(bm, (0.07, 0.02, 0.56), (0.062, 0.01, 0.62), r0=0.012, segs=10, mat_idx=12)
    geo.add_catenary_hose(
        bm, (0.09, -0.06, 0.24), (0.06, -0.02, 0.61),
        sag=0.02, radius=0.006, segs_length=8, segs_radial=6, mat_hose_idx=5, mat_fitting_idx=6,
    )
    geo.finish_bmesh_to_object(f"{sub_id}_TorchAssembly", bm, mats, sub_coll, parent=ctrl_orbit, uv_scale=1.2)

    return sub_coll, sub_root


def _build_mch09c_tps_stud_welder(
    parent_coll: bpy.types.Collection,
    mats: Sequence[bpy.types.Material],
    tp: Dict[str, int | float | bool],
) -> Tuple[bpy.types.Collection, bpy.types.Object]:
    sub_id = "MCH_09c_tps_stud_welder"
    sub_coll = geo.ensure_collection(f"ASSET_{sub_id}", parent=parent_coll)
    sub_root = geo.create_ctrl_empty(f"{sub_id}_Root", location=(0.0, 0.0, 0.0), coll=sub_coll, parent=None, size=0.22)
    geo.create_ctrl_empty(sub_id, location=(0.0, 0.0, 0.0), coll=sub_coll, parent=sub_root, size=0.10)
    ctrl_plunge = geo.create_ctrl_empty("CTRL_09c_Chuck_PlungeZ", location=(0.0, 0.0, 0.42), coll=sub_coll, parent=sub_root, size=0.14)

    cyl_s = int(tp["cyl_segs"])
    ring_s = int(tp["ring_segs"])
    bev_s = int(tp["bevel_segs"])

    bm = bmesh.new()
    _add_eoat_iso_mating_collar(bm, ring_s, bev_s, mat_flange_idx=4, mat_collar_idx=1, mat_bolt_idx=3, mat_brass_idx=5)

    # Dual parallel chrome guide-rod linear compliance chassis (Z = 0.085 .. 0.42) with bolted yokes
    geo.add_beveled_box(bm, (0.0, 0.0, 0.115), (0.18, 0.12, 0.045), bevel_width=0.004, bevel_segments=1, mat_idx=1)
    for rx in (-0.065, 0.065):
        geo.add_cylinder_between(bm, (rx, 0.0, 0.13), (rx, 0.0, 0.42), r0=0.014, segs=12, bevel_caps=0.002, mat_idx=2)
        geo.add_cylinder_between(bm, (rx, 0.0, 0.24), (rx, 0.0, 0.29), r0=0.022, segs=12, bevel_caps=0.002, mat_idx=5)
        geo.add_hex_bolt(bm, (rx, -0.042, 0.138), normal=(0.0, 0.0, 1.0), bolt_radius=0.006, head_height=0.006, mat_idx=3)
        geo.add_hex_bolt(bm, (rx, 0.042, 0.138), normal=(0.0, 0.0, 1.0), bolt_radius=0.006, head_height=0.006, mat_idx=3)
    # Central servo/pneumatic lift-plunge actuator & finned magnetic coil housing
    geo.add_cylinder_between(bm, (0.0, 0.0, 0.13), (0.0, 0.0, 0.44), r0=0.046, segs=cyl_s, bevel_caps=0.004, mat_idx=0)
    for cz in (0.19, 0.24, 0.29, 0.34):
        _add_hollow_ring(bm, (0.0, 0.0, cz), (0.0, 0.0, 1.0), 0.054, 0.046, 0.010, cyl_s, mat_idx=1)
    geo.add_beveled_box(bm, (0.0, 0.0, 0.42), (0.18, 0.11, 0.045), bevel_width=0.004, bevel_segments=1, mat_idx=1)

    # Side rotary ceramic-ferrule escapement magazine (-X, Z = 0.22 .. 0.38) + mounting arm + bolts
    geo.add_beveled_box(bm, (-0.075, 0.0, 0.28), (0.06, 0.04, 0.04), bevel_width=0.002, bevel_segments=1, mat_idx=1)
    geo.add_cylinder_between(bm, (-0.11, -0.05, 0.28), (-0.11, 0.05, 0.28), r0=0.068, segs=cyl_s, bevel_caps=0.005, mat_idx=3)
    geo.add_cylinder_between(bm, (-0.11, -0.06, 0.28), (-0.11, 0.06, 0.28), r0=0.022, segs=12, bevel_caps=0.002, mat_idx=5)
    geo.add_catenary_hose(
        bm, (-0.11, 0.0, 0.35), (-0.03, 0.0, 0.58),
        sag=0.025, radius=0.011, segs_length=int(tp["hose_len_segs"]), segs_radial=6,
        mat_hose_idx=16, mat_fitting_idx=5,
    )
    # Heavy weld power umbilical (+X) + busbar lug + stand-off optical sensors
    geo.add_beveled_box(bm, (0.06, -0.05, 0.14), (0.035, 0.035, 0.04), bevel_width=0.002, bevel_segments=1, mat_idx=6)
    geo.add_catenary_hose(
        bm, (0.06, -0.05, 0.15), (0.05, -0.06, 0.48),
        sag=0.04, radius=0.015, segs_length=int(tp["hose_len_segs"]), segs_radial=8,
        mat_hose_idx=7, mat_fitting_idx=6,
    )
    for sy in (-0.06, 0.06):
        geo.add_cylinder_between(bm, (0.07, sy, 0.40), (0.07, sy, 0.54), r0=0.010, segs=8, mat_idx=1)
        geo.add_cylinder_between(bm, (0.07, sy, 0.54), (0.07, sy, 0.56), r0=0.011, segs=8, mat_idx=9)
    geo.add_beveled_box(bm, (0.0, -0.062, 0.42), (0.09, 0.006, 0.035), bevel_width=0.001, bevel_segments=1, mat_idx=14)
    geo.finish_bmesh_to_object(f"{sub_id}_Body", bm, mats, sub_coll, parent=sub_root, uv_scale=1.2)

    # Plunge Chuck, TPS Double-Tip Retention Pin & Ground-Return Shoes (under CTRL_09c_Chuck_PlungeZ, local Z=0 -> world Z=0.42)
    bm_ch = bmesh.new()
    geo.add_cylinder_between(bm_ch, (0.0, 0.0, 0.0), (0.0, 0.0, 0.16), r0=0.030, r1=0.022, segs=cyl_s, bevel_caps=0.003, mat_idx=6)
    # Loaded 304L TPS stud pin (world Z = 0.58 .. 0.74 m)
    geo.add_cylinder_between(bm_ch, (0.0, 0.0, 0.16), (0.0, 0.0, 0.320), r0=0.006, r1=0.004, segs=10, bevel_caps=0.001, mat_idx=4)
    # Dual spring-loaded copper ground-return contact shoes flanking the pin
    for gy in (-0.055, 0.055):
        geo.add_cylinder_between(bm_ch, (0.0, gy, 0.02), (0.0, gy, 0.25), r0=0.011, segs=10, mat_idx=2)
        geo.add_beveled_box(bm_ch, (0.0, gy, 0.275), (0.034, 0.024, 0.05), bevel_width=0.003, bevel_segments=1, mat_idx=6)
    geo.finish_bmesh_to_object(f"{sub_id}_PlungeChuck", bm_ch, mats, sub_coll, parent=ctrl_plunge, uv_scale=1.4)

    return sub_coll, sub_root


def _build_mch09d_tps_vacuum_gripper(
    parent_coll: bpy.types.Collection,
    mats: Sequence[bpy.types.Material],
    tp: Dict[str, int | float | bool],
) -> Tuple[bpy.types.Collection, bpy.types.Object]:
    sub_id = "MCH_09d_tps_vacuum_gripper"
    sub_coll = geo.ensure_collection(f"ASSET_{sub_id}", parent=parent_coll)
    sub_root = geo.create_ctrl_empty(f"{sub_id}_Root", location=(0.0, 0.0, 0.0), coll=sub_coll, parent=None, size=0.22)
    geo.create_ctrl_empty(sub_id, location=(0.0, 0.0, 0.0), coll=sub_coll, parent=sub_root, size=0.10)
    ctrl_cups = geo.create_ctrl_empty("CTRL_09d_Cups_ComplianceZ", location=(0.0, 0.0, 0.32), coll=sub_coll, parent=sub_root, size=0.14)

    cyl_s = int(tp["cyl_segs"])
    ring_s = int(tp["ring_segs"])
    bev_s = int(tp["bevel_segs"])
    folds = int(tp["bellows_folds"])

    bm = bmesh.new()
    _add_eoat_iso_mating_collar(bm, ring_s, bev_s, mat_flange_idx=4, mat_collar_idx=0, mat_bolt_idx=3, mat_brass_idx=5)

    # Octagonal CNC hub (Z = 0.085 .. 0.20)
    geo.add_cylinder_between(bm, (0.0, 0.0, 0.085), (0.0, 0.0, 0.21), r0=0.095, r1=0.105, segs=8, bevel_caps=0.005, mat_idx=1)

    # Venturi Vacuum Manifold Block (+X side) + Muffler + Digital Vacuum Gauge
    geo.add_beveled_box(bm, (0.115, 0.0, 0.16), (0.065, 0.13, 0.075), bevel_width=0.004, bevel_segments=bev_s, mat_idx=3)
    geo.add_cylinder_between(bm, (0.14, 0.07, 0.16), (0.18, 0.07, 0.16), r0=0.016, segs=10, bevel_caps=0.002, mat_idx=5)
    geo.add_beveled_box(bm, (0.15, -0.02, 0.16), (0.012, 0.055, 0.036), bevel_width=0.001, bevel_segments=1, mat_idx=8)
    geo.add_cylinder_between(bm, (0.148, -0.055, 0.18), (0.155, -0.055, 0.18), r0=0.007, segs=8, mat_idx=9)

    # Dual Opposing Stereo Alignment Camera Pods (+/- Y outriggers)
    for sy in (-0.18, 0.18):
        geo.add_structural_beam(
            bm, (0.0, math.copysign(0.08, sy), 0.17), (0.0, sy, 0.24),
            profile="RHS", height=0.032, width=0.032, web_t=0.005, flange_t=0.005, bevel_width=0.001, mat_idx=1,
        )
        geo.add_beveled_box(bm, (0.0, sy, 0.27), (0.065, 0.055, 0.055), bevel_width=0.003, bevel_segments=1, mat_idx=0)
        geo.add_cylinder_between(bm, (0.0, sy, 0.295), (0.0, sy * 0.92, 0.34), r0=0.016, segs=10, mat_idx=12)
        geo.add_cylinder_between(bm, (0.022, sy, 0.295), (0.022, sy, 0.315), r0=0.006, segs=8, mat_idx=11)

    # 6-Arm Radial Spider Frame (r = 0.165 m hex pitch) + Vacuum Tubes
    for k in range(6):
        ang = math.radians(60.0 * k)
        px = 0.165 * math.cos(ang)
        py = 0.165 * math.sin(ang)
        geo.add_structural_beam(
            bm, (0.06 * math.cos(ang), 0.06 * math.sin(ang), 0.17), (px, py, 0.26),
            profile="RHS", height=0.034, width=0.030, web_t=0.005, flange_t=0.005, bevel_width=0.001, mat_idx=0,
        )
        geo.add_cylinder_between(bm, (px, py, 0.24), (px, py, 0.34), r0=0.018, segs=12, bevel_caps=0.002, mat_idx=3)
        geo.add_catenary_hose(
            bm, (0.10, 0.04 * math.sin(ang), 0.19), (px * 0.92, py * 0.92, 0.28),
            sag=0.02, radius=0.006, segs_length=6, segs_radial=6, mat_hose_idx=7, mat_fitting_idx=5,
        )
    geo.finish_bmesh_to_object(f"{sub_id}_SpiderHub", bm, mats, sub_coll, parent=sub_root, uv_scale=1.2)

    # 6 Spring-Compensated Bellows Suction Cups (under CTRL_09d_Cups_ComplianceZ, local Z=0 -> world Z=0.32)
    bm_cups = bmesh.new()
    for k in range(6):
        ang = math.radians(60.0 * k)
        px = 0.165 * math.cos(ang)
        py = 0.165 * math.sin(ang)
        # Chrome compliance stem + collar
        geo.add_cylinder_between(bm_cups, (px, py, 0.0), (px, py, 0.10), r0=0.011, segs=10, mat_idx=2)
        geo.add_cylinder_between(bm_cups, (px, py, 0.03), (px, py, 0.09), r0=0.020, segs=10, bevel_caps=0.002, mat_idx=5)
        # Multi-fold silicone bellows suction cup reaching world Z = 0.560 m (local Z = 0.240)
        z_start = 0.10
        z_end = 0.240
        dz = (z_end - z_start) / folds
        for f_i in range(folds):
            fz0 = z_start + f_i * dz
            fz1 = fz0 + dz
            r_top = 0.042 if f_i == folds - 1 else 0.034
            geo.add_cylinder_between(bm_cups, (px, py, fz0), (px, py, fz0 + 0.5 * dz), r0=0.022, r1=0.034, segs=cyl_s, mat_idx=15)
            geo.add_cylinder_between(bm_cups, (px, py, fz0 + 0.5 * dz), (px, py, fz1), r0=0.034, r1=r_top, segs=cyl_s, mat_idx=15)
    geo.finish_bmesh_to_object(f"{sub_id}_SuctionCups", bm_cups, mats, sub_coll, parent=ctrl_cups, uv_scale=1.5)

    return sub_coll, sub_root


def _build_rack_base(
    coll: bpy.types.Collection,
    root_obj: bpy.types.Object,
    mats: Sequence[bpy.types.Material],
    tp: Dict[str, int | float | bool],
) -> bpy.types.Object:
    """2.400 x 1.200 x 1.100 m 4-bay quick-change EOAT docking & calibration rack."""
    bm = bmesh.new()
    cyl_s = int(tp["cyl_segs"])
    ring_s = int(tp["ring_segs"])
    bev_s = int(tp["bevel_segs"])

    # 6 heavy floor leveling feet (Z = 0.000 .. 0.030) spanning X in [-1.20, +1.20], Y in [-0.60, +0.60]
    for fx in (-1.12, 0.0, 1.12):
        for fy in (-0.52, 0.52):
            geo.add_beveled_box(bm, (fx, fy, 0.015), (0.16, 0.16, 0.030), bevel_width=0.003, bevel_segments=1, mat_idx=1)
            geo.add_hex_bolt(bm, (fx - 0.04, fy, 0.030), bolt_radius=0.009, head_height=0.009, mat_idx=3)
            geo.add_hex_bolt(bm, (fx + 0.04, fy, 0.030), bolt_radius=0.009, head_height=0.009, mat_idx=3)

    # Lower welded base perimeter I-beams (Z = 0.03 .. 0.17)
    for fy in (-0.50, 0.50):
        geo.add_structural_beam(
            bm, (-1.18, fy, 0.10), (1.18, fy, 0.10),
            profile="I", height=0.14, width=0.10, web_t=0.010, flange_t=0.014, bevel_width=0.002, mat_idx=0,
        )
    for fx in (-1.12, -0.56, 0.0, 0.56, 1.12):
        geo.add_structural_beam(
            bm, (fx, -0.50, 0.10), (fx, 0.50, 0.10),
            profile="RHS", height=0.12, width=0.08, web_t=0.008, flange_t=0.008, bevel_width=0.002, mat_idx=1,
        )
    # Central docking deck beam (X in [-1.14, +1.14], Y in [-0.20, +0.20], Z = 0.10 .. 0.185)
    geo.add_beveled_box(bm, (0.0, 0.0, 0.145), (2.28, 0.42, 0.075), bevel_width=0.005, bevel_segments=bev_s, mat_idx=1)
    # Front hazard-striped kickplate (Y = -0.555, Z = 0.03 .. 0.16)
    geo.add_beveled_box(bm, (0.0, -0.555, 0.095), (2.26, 0.015, 0.12), bevel_width=0.002, bevel_segments=1, mat_idx=13)

    # 4 ISO-9409-1 Quick-Change Docking Cradles at X = -0.84, -0.28, +0.28, +0.84 (top face Z = 0.200 m)
    for idx, (sub_id, (bx, by, bz)) in enumerate(SUB_EOAT_RACK_BAYS.items()):
        _add_hollow_ring(bm, (bx, by, bz - 0.012), (0.0, 0.0, 1.0), 0.112, 0.055, 0.024, ring_s, mat_idx=3)
        geo.add_beveled_box(bm, (bx, by - 0.13, bz - 0.02), (0.08, 0.04, 0.035), bevel_width=0.002, bevel_segments=1, mat_idx=17)
        geo.add_cylinder_between(bm, (bx, by + 0.13, bz - 0.02), (bx, by + 0.17, bz - 0.02), r0=0.012, segs=8, mat_idx=5)
        # Rear bay status LED on overhead gantry
        geo.add_cylinder_between(bm, (bx, 0.46, 1.04), (bx, 0.46, 1.08), r0=0.018, segs=10, mat_idx=9 if idx != 2 else 10)

    # Rear A-Frame Uprights & Top Calibration Crossbar reaching Z_max = 1.100 m
    for fx in (-1.12, 0.0, 1.12):
        geo.add_structural_beam(
            bm, (fx, 0.50, 0.16), (fx, 0.48, 1.06),
            profile="RHS", height=0.10, width=0.10, web_t=0.008, flange_t=0.008, bevel_width=0.002, mat_idx=0,
        )
        # Diagonal brace down to base
        geo.add_structural_beam(
            bm, (fx, 0.48, 0.65), (fx, 0.18, 0.16),
            profile="RHS", height=0.06, width=0.06, web_t=0.006, flange_t=0.006, bevel_width=0.001, mat_idx=1,
        )
    # Top calibration header beam (exact Z_max = 1.100 m, X in [-1.20, +1.20])
    geo.add_beveled_box(bm, (0.0, 0.48, 1.06), (2.40, 0.12, 0.08), bevel_width=0.004, bevel_segments=bev_s, mat_idx=0)
    # Safety & WLL placards on overhead beam
    geo.add_beveled_box(bm, (-0.56, 0.415, 1.06), (0.34, 0.008, 0.065), bevel_width=0.001, bevel_segments=1, mat_idx=14)
    geo.add_beveled_box(bm, (0.56, 0.415, 1.06), (0.34, 0.008, 0.065), bevel_width=0.001, bevel_segments=1, mat_idx=18)

    # Side Pneumatic/Power Test Manifold on right upright (+1.12)
    geo.add_beveled_box(bm, (1.16, 0.34, 0.62), (0.08, 0.22, 0.26), bevel_width=0.004, bevel_segments=1, mat_idx=3)
    geo.add_catenary_hose(
        bm, (1.16, 0.24, 0.52), (1.12, -0.05, 0.22),
        sag=0.08, radius=0.014, segs_length=int(tp["hose_len_segs"]), segs_radial=6,
        mat_hose_idx=7, mat_fitting_idx=5,
    )

    return geo.finish_bmesh_to_object(
        "MCH_09_Kit_Rack_Base", bm, mats, coll, parent=root_obj, uv_scale=0.6, sharp_angle_deg=35.0
    )


def build_mch_09(
    profile: str = "CINEMA",
    dock_eoats_for_display: bool = False,
) -> Tuple[bpy.types.Collection, bpy.types.Object, Dict[str, bpy.types.Object]]:
    prof = profile.upper()
    tp = _tier_params(prof)
    geo.setup_metric_scene(clear_scene=True)

    coll, root_obj = geo.create_asset_hierarchy(ASSET_ID, clear_existing=True)

    mat_dict = pbr.build_machinery_materials(profile=prof)
    mats: List[bpy.types.Material] = [
        mat_dict["spacex_slate"],      # 0
        mat_dict["cast_iron"],         # 1
        mat_dict["chrome_rod"],        # 2
        mat_dict["galvanized"],        # 3
        mat_dict["steel_304l"],        # 4
        mat_dict["brass"],             # 5
        mat_dict["copper"],            # 6
        mat_dict["rubber_hose"],       # 7
        mat_dict["hmi_screen"],        # 8
        mat_dict["led_green"],         # 9
        mat_dict["led_amber"],         # 10
        mat_dict["led_red"],           # 11
        mat_dict["cab_glass"],         # 12
        mat_dict["hazard_stripes"],    # 13
        mat_dict["safety_sign"],       # 14
        mat_dict["foam_dark"],         # 15
        mat_dict["spacex_white"],      # 16
        mat_dict["caution_yellow"],    # 17
        mat_dict["wll_plate"],         # 18
    ]

    _build_rack_base(coll, root_obj, mats, tp)

    _, r_a = _build_mch09a_stringer_laser(coll, mats, tp)
    _, r_b = _build_mch09b_dome_tig_laser(coll, mats, tp)
    _, r_c = _build_mch09c_tps_stud_welder(coll, mats, tp)
    _, r_d = _build_mch09d_tps_vacuum_gripper(coll, mats, tp)

    sub_roots = {
        "MCH_09a_stringer_laser": r_a,
        "MCH_09b_dome_tig_laser": r_b,
        "MCH_09c_tps_stud_welder": r_c,
        "MCH_09d_tps_vacuum_gripper": r_d,
    }

    if dock_eoats_for_display:
        for sid, robj in sub_roots.items():
            robj.location = SUB_EOAT_RACK_BAYS[sid]
    else:
        for robj in sub_roots.values():
            robj.location = (0.0, 0.0, 0.0)

    pbr.deduplicate_materials()
    geo.ground_asset_to_z0(root_obj)
    bpy.context.view_layer.update()

    return coll, root_obj, sub_roots


def export_webgl_glb(coll: bpy.types.Collection, glb_path: Path) -> Path:
    glb_path.parent.mkdir(parents=True, exist_ok=True)
    pbr.clamp_materials_for_webgl()

    for o in bpy.context.scene.objects:
        o.select_set(False)

    mesh_objs = [
        o for o in coll.all_objects
        if o.type == "MESH" and not o.hide_viewport and not o.hide_render
    ]
    for o in mesh_objs:
        o.select_set(True)
    if mesh_objs:
        bpy.context.view_layer.objects.active = mesh_objs[0]

    bpy.ops.export_scene.gltf(
        filepath=str(glb_path),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_materials="EXPORT",
    )
    return glb_path


def _count_tris(objs: Sequence[bpy.types.Object]) -> int:
    total = 0
    for o in objs:
        if o.type == "MESH" and o.data is not None:
            o.data.calc_loop_triangles()
            total += len(o.data.loop_triangles)
    return total


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--profile", choices=("CINEMA", "WEBGL", "BOTH"), default="BOTH")
    ap.add_argument("--render-sheet", action="store_true")
    args = ap.parse_args(argv)

    blend_path = Path(config_paths.get_machinery_blend_path(ASSET_ID, "W2"))
    glb_path = Path(config_paths.get_machinery_glb_path(ASSET_ID))
    spec_path = Path(config_paths.get_machinery_dossier_dir(ASSET_ID)) / "spec_3d.json"

    if args.profile in ("CINEMA", "BOTH"):
        coll, root_obj, sub_roots = build_mch_09(profile="CINEMA", dock_eoats_for_display=False)

        if args.render_sheet and spec_path.is_file():
            # Dock onto 4 rack cradles for non-overlapping 4-view QA contact sheet
            for sid, robj in sub_roots.items():
                robj.location = SUB_EOAT_RACK_BAYS[sid]
            bpy.context.view_layer.update()
            import audit_machinery_asset  # noqa: E402
            audit_machinery_asset.render_qa_contact_sheet(spec_path)
            # Restore (0,0,0) for saved .blend contract
            for robj in sub_roots.values():
                robj.location = (0.0, 0.0, 0.0)
            bpy.context.view_layer.update()

        blend_path.parent.mkdir(parents=True, exist_ok=True)
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
        total_tris = _count_tris(list(coll.all_objects))
        sub_tris = {
            sid: _count_tris(list(bpy.data.collections[f"ASSET_{sid}"].all_objects))
            for sid in SUB_EOAT_RACK_BAYS
        }
        bounds = geo.compute_hierarchy_bounds(root_obj)
        print(f"[MCH_09 CINEMA] Saved {blend_path} | total_tris={total_tris} | sub_tris={sub_tris} | size={bounds['size']}")

    if args.profile in ("WEBGL", "BOTH"):
        # Dock onto 4 rack cradles for non-overlapping WebGL .glb export
        coll_w, root_w, _ = build_mch_09(profile="WEBGL", dock_eoats_for_display=True)
        export_webgl_glb(coll_w, glb_path)
        total_tris_w = _count_tris(list(coll_w.all_objects))
        print(f"[MCH_09 WEBGL] Exported {glb_path} | total_tris={total_tris_w}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
