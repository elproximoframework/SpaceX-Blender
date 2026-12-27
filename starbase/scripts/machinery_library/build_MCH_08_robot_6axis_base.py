#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_08_robot_6axis_base.py
=================================
Parametric Cinema Hero (Perfil B) & WebGL (Perfil A) builder for
`MCH_08_robot_6axis_base` in Blender 5.1.2.

100% original procedural BMesh modeling & public-domain industrial kinematics:
- 7th-axis linear transfer bed (`2.20 m`), dual 45 mm profiled rails, helical rack,
  planetary servo drive, end-stop buffers, articulated cable drag chain & runner carriage
- Octagonal ribbed pedestal with gussets, bolted flange, access hatch & slewing ring
- J1 rotating turret, J2/J3 ribbed cast arms, hydropneumatic counterbalance cylinder + N2 bottle
- Finned AC servo motors, brake drums, encoder caps, corrugated dress pack & clamps
- Hollow-wrist J4/J5 forearm & ISO-9409-1-160-4-M10 J6 flange (`OD 200 mm`, `PCD 160 mm`,
  `8x M10` bolts, `100 mm` pilot bore, `+X` index pin, `+Z` outward tool axis)
- Bone-parented `J6_Flange_Socket` Empty on `J6_Flange` (`parent_type='BONE'`, `rot_x=-pi/2`)
- Compact floor controller cabinet, 3-tier LED stack, E-stop, HMI teach pendant & rear
  safety fence + optical light-curtain columns fitting cleanly inside `(2.20, 1.50, 3.90)` m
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

ASSET_ID = "MCH_08_robot_6axis_base"
COLLECTION_NAME = f"ASSET_{ASSET_ID}"
ROOT_NAME = f"{ASSET_ID}_Root"
ARMATURE_NAME = "Rig_MCH_08"


def _tier_params(profile: str) -> Dict[str, int | float | bool]:
    if profile.upper() == "WEBGL":
        return {
            "cyl_segs": 14,
            "ring_segs": 20,
            "hose_len_segs": 10,
            "hose_rad_segs": 8,
            "bevel_segs": 1,
            "bolt_segs": 6,
            "drag_links": 14,
            "rack_teeth": 22,
            "rib_rings": 6,
            "mesh_wire_grid": False,
        }
    return {
        "cyl_segs": 24,
        "ring_segs": 32,
        "hose_len_segs": 18,
        "hose_rad_segs": 10,
        "bevel_segs": 2,
        "bolt_segs": 6,
        "drag_links": 24,
        "rack_teeth": 44,
        "rib_rings": 14,
        "mesh_wire_grid": True,
    }


def _add_octa_frustum(
    bm: bmesh.types.BMesh,
    z0: float,
    z1: float,
    r0: float,
    r1: float,
    cx: float = 0.0,
    cy: float = 0.0,
    sides: int = 8,
    rot_offset_deg: float = 22.5,
    mat_idx: int = 0,
) -> None:
    rot0 = math.radians(rot_offset_deg)
    bot_v = []
    top_v = []
    for k in range(sides):
        ang = rot0 + (2.0 * math.pi * k) / sides
        ca, sa = math.cos(ang), math.sin(ang)
        bot_v.append(bm.verts.new((cx + r0 * ca, cy + r0 * sa, z0)))
        top_v.append(bm.verts.new((cx + r1 * ca, cy + r1 * sa, z1)))
    faces = []
    for k in range(sides):
        nk = (k + 1) % sides
        faces.append(bm.faces.new((bot_v[k], bot_v[nk], top_v[nk], top_v[k])))
    faces.append(bm.faces.new(list(reversed(bot_v))))
    faces.append(bm.faces.new(top_v))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx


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


def _add_iso_9409_160_flange(
    bm: bmesh.types.BMesh,
    mating_center: Tuple[float, float, float],
    segs: int,
    mat_flange_idx: int,
    mat_bolt_idx: int,
    mat_pin_idx: int,
) -> None:
    """ISO-9409-1-160-4-M10 J6 mating flange:
    OD 200 mm, pilot bore 100 mm, PCD 160 mm, 8x M10 bolts phased at 22.5 + k*45 deg,
    index dowel pin strictly at +X, mating plane at `mating_center.z` (+Z outward).
    """
    cx, cy, cz = mating_center
    thick = 0.022
    _add_hollow_ring(
        bm,
        center=(cx, cy, cz - 0.5 * thick),
        normal=(0.0, 0.0, 1.0),
        outer_r=0.100,
        inner_r=0.050,
        thickness=thick,
        segs=segs,
        mat_idx=mat_flange_idx,
    )
    # Centering pilot shoulder collar on the underside
    _add_hollow_ring(
        bm,
        center=(cx, cy, cz - thick - 0.012),
        normal=(0.0, 0.0, 1.0),
        outer_r=0.092,
        inner_r=0.050,
        thickness=0.024,
        segs=max(12, segs - 4),
        mat_idx=mat_flange_idx,
    )
    # 8x M10 socket bolts phased by 22.5 deg to avoid overlapping +X dowel pin
    pcd_r = 0.080
    for k in range(8):
        ang = math.radians(22.5 + 45.0 * k)
        bx = cx + pcd_r * math.cos(ang)
        by = cy + pcd_r * math.sin(ang)
        geo.add_hex_bolt(
            bm,
            pos=(bx, by, cz + 0.0005),
            normal=(0.0, 0.0, 1.0),
            bolt_radius=0.0085,
            head_height=0.007,
            shank_len=0.0,
            with_washer=True,
            with_nut=False,
            mat_idx=mat_bolt_idx,
        )
    # Locating dowel pin strictly at +X (0 deg on PCD 160 mm)
    geo.add_cylinder_between(
        bm,
        (cx + pcd_r, cy, cz - 0.002),
        (cx + pcd_r, cy, cz + 0.012),
        r0=0.005,
        segs=10,
        bevel_caps=0.001,
        mat_idx=mat_pin_idx,
    )


def _add_finned_servo_motor(
    bm: bmesh.types.BMesh,
    base_pt: Tuple[float, float, float],
    tip_pt: Tuple[float, float, float],
    radius: float,
    segs: int,
    bevel_segs: int,
    mat_body_idx: int,
    mat_cap_idx: int,
    mat_brass_idx: int,
) -> None:
    p0 = Vector(base_pt)
    p1 = Vector(tip_pt)
    axis = p1 - p0
    length = axis.length
    if length < 1e-5:
        return
    u_dir = axis.normalized()
    # Brake flange collar (0..22%)
    p_brake = p0 + u_dir * (0.22 * length)
    geo.add_cylinder_between(
        bm, p0, p_brake, r0=radius * 1.12, segs=segs, bevel_caps=0.004, mat_idx=mat_cap_idx
    )
    # Main stator housing (22%..82%)
    p_end = p0 + u_dir * (0.82 * length)
    geo.add_cylinder_between(
        bm, p_brake, p_end, r0=radius, segs=segs, bevel_caps=0.003, mat_idx=mat_body_idx
    )
    # Cooling fins along stator
    rot_q = u_dir.to_track_quat("Z", "Y").to_euler()
    fin_center = (p_brake + p_end) * 0.5
    fin_len = (p_end - p_brake).length * 0.84
    for fin_ang in (0.0, math.pi * 0.25, math.pi * 0.5, math.pi * 0.75):
        eul = Euler(rot_q, "XYZ")
        eul.rotate_axis("Z", fin_ang)
        geo.add_beveled_box(
            bm,
            tuple(fin_center),
            (radius * 2.12, radius * 0.14, fin_len),
            rot_euler=tuple(eul),
            bevel_width=0.002,
            bevel_segments=1,
            mat_idx=mat_body_idx,
        )
    # Encoder rear cap (82%..100%) + aviation connector
    geo.add_cylinder_between(
        bm, p_end, p1, r0=radius * 0.86, segs=segs, bevel_caps=0.004, mat_idx=mat_cap_idx
    )
    ref = Vector((0.0, 0.0, 1.0)) if abs(u_dir.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    perp = u_dir.cross(ref).normalized()
    conn_base = p_end + u_dir * (0.08 * length) + perp * (radius * 0.75)
    geo.add_cylinder_between(
        bm, conn_base, conn_base + perp * 0.036, r0=0.014, segs=10, bevel_caps=0.002, mat_idx=mat_brass_idx
    )


def _create_bone_mesh(
    name: str,
    bm: bmesh.types.BMesh,
    mats: Sequence[bpy.types.Material],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    bone_name: str,
    uv_scale: float = 0.65,
    sharp_angle_deg: float = 35.0,
) -> bpy.types.Object:
    obj = geo.finish_bmesh_to_object(
        name=name,
        bm=bm,
        materials=mats,
        coll=coll,
        parent=None,
        bevel_width=0.0,
        sharp_angle_deg=sharp_angle_deg,
        uv_mode="BOX",
        uv_scale=uv_scale,
    )
    geo.bind_object_to_bone(obj, arm_obj, bone_name)
    # Compensate bone head world offset so BMesh built in world coordinates sits cleanly at rest
    pb = arm_obj.data.bones[bone_name]
    bone_tail = Vector(pb.tail_local)
    bone_mat = Matrix(pb.matrix_local)
    # Blender parent_type='BONE' places child origin at bone tail in bone-local frame
    inv_bone_world = (arm_obj.matrix_world @ bone_mat @ Matrix.Translation((0.0, (bone_tail - Vector(pb.head_local)).length, 0.0))).inverted()
    me = obj.data
    me.transform(inv_bone_world)
    me.update()
    return obj


def build_mch_08(profile: str = "CINEMA") -> Tuple[bpy.types.Collection, bpy.types.Object, bpy.types.Object]:
    prof = profile.upper()
    tp = _tier_params(prof)
    geo.setup_metric_scene(clear_scene=True)

    # Ensure clean scene collections/objects
    coll, root_obj = geo.create_asset_hierarchy(ASSET_ID, clear_existing=True)

    mat_dict = pbr.build_machinery_materials(profile=prof)
    mat_list: List[bpy.types.Material] = [
        mat_dict["kuka_orange"],       # 0
        mat_dict["cast_iron"],         # 1
        mat_dict["structural_steel"],  # 2
        mat_dict["galvanized"],        # 3
        mat_dict["chrome_rod"],        # 4
        mat_dict["steel_304l"],        # 5
        mat_dict["brass"],             # 6
        mat_dict["rubber_hose"],       # 7
        mat_dict["rubber_tire"],       # 8
        mat_dict["spacex_slate"],      # 9
        mat_dict["caution_yellow"],    # 10
        mat_dict["safety_red"],        # 11
        mat_dict["hmi_screen"],        # 12
        mat_dict["led_green"],         # 13
        mat_dict["led_amber"],         # 14
        mat_dict["led_red"],           # 15
        mat_dict["hazard_stripes"],    # 16
        mat_dict["safety_sign"],       # 17
        mat_dict["wll_plate"],         # 18
        mat_dict["cab_glass"],         # 19
    ]

    # 1. Create Rig_MCH_08 Armature (6+1 Axes + Counterbalance)
    # Bone-local +Y always points head -> tail in Blender; explicit roll_deg aligns
    # local +Z strictly with World -Y ([0, -1, 0]) for all XZ-plane pitch bones,
    # while J1_Base (+Z), J4_Forearm (forearm axis), and J6_Flange (+Z) align local +Y
    # along their rotational axes and local +Z with World -Y.
    roll_j2 = math.degrees(math.atan2(-0.430, 1.400))    # -17.073965 deg
    roll_j3 = math.degrees(math.atan2(0.750, 0.205))     # +74.712557 deg
    roll_j4 = math.degrees(math.atan2(0.840, 0.225))     # +75.004923 deg
    roll_cb_cyl = math.degrees(math.atan2(0.170, 0.720))
    roll_cb_rod = math.degrees(math.atan2(-0.170, -0.160))

    bones_spec = [
        {
            "name": "Axis7_Rail",
            "head": (-0.550, 0.000, 0.340),
            "tail": (-0.550, 0.000, 0.440),
            "parent": None,
            "roll_deg": 0.0,
            "loc_limits_m": {"x": (0.0, 1.10), "y": (0.0, 0.0), "z": (0.0, 0.0)},
        },
        {
            "name": "J1_Base",
            "head": (-0.550, 0.000, 1.120),
            "tail": (-0.550, 0.000, 1.650),
            "parent": "Axis7_Rail",
            "roll_deg": 0.0,
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (-185.0, 185.0), "z": (0.0, 0.0)},
        },
        {
            "name": "J2_Shoulder",
            "head": (-0.270, 0.000, 1.650),
            "tail": (-0.700, 0.000, 3.050),
            "parent": "J1_Base",
            "roll_deg": roll_j2,
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (-60.0, 75.0)},
        },
        {
            "name": "J3_Elbow",
            "head": (-0.700, 0.000, 3.050),
            "tail": (0.050, 0.000, 3.255),
            "parent": "J2_Shoulder",
            "roll_deg": roll_j3,
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (-130.0, 75.0)},
        },
        {
            "name": "J4_Forearm",
            "head": (0.050, 0.000, 3.255),
            "tail": (0.890, 0.000, 3.480),
            "parent": "J3_Elbow",
            "roll_deg": roll_j4,
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (-350.0, 350.0), "z": (0.0, 0.0)},
        },
        {
            "name": "J5_Wrist",
            "head": (0.890, 0.000, 3.480),
            "tail": (0.890, 0.000, 3.590),
            "parent": "J4_Forearm",
            "roll_deg": 0.0,
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (-125.0, 125.0)},
        },
        {
            "name": "J6_Flange",
            "head": (0.890, 0.000, 3.590),
            "tail": (0.890, 0.000, 3.740),
            "parent": "J5_Wrist",
            "roll_deg": 0.0,
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (-360.0, 360.0), "z": (0.0, 0.0)},
        },
        {
            "name": "J2_Counterbal_BasePin",
            "head": (-0.920, 0.000, 1.460),
            "tail": (-0.920, 0.000, 1.560),
            "parent": "J1_Base",
            "roll_deg": 0.0,
            "use_deform": False,
        },
        {
            "name": "J2_Counterbal_Cyl",
            "head": (-0.920, 0.000, 1.460),
            "tail": (-0.750, 0.000, 2.180),
            "parent": "J1_Base",
            "roll_deg": roll_cb_cyl,
        },
        {
            "name": "J2_Counterbal_Rod",
            "head": (-0.580, 0.000, 2.340),
            "tail": (-0.750, 0.000, 2.180),
            "parent": "J2_Shoulder",
            "roll_deg": roll_cb_rod,
        },
    ]
    arm_obj = geo.create_armature_rig(ARMATURE_NAME, bones_spec, coll, parent=root_obj, location=(0.0, 0.0, 0.0))
    bpy.context.view_layer.update()

    # Configure bone-local IK DOFs & limits on J1_Base..J5_Wrist so IK only bends real mechanical axes
    ik_dof_spec = {
        "J1_Base": ("y", -185.0, 185.0),
        "J2_Shoulder": ("z", -60.0, 75.0),
        "J3_Elbow": ("z", -130.0, 75.0),
        "J4_Forearm": ("y", -350.0, 350.0),
        "J5_Wrist": ("z", -125.0, 125.0),
    }
    for bname, (free_ax, lo_deg, hi_deg) in ik_dof_spec.items():
        pb = arm_obj.pose.bones[bname]
        pb.ik_stretch = 0.0
        for ax in ("x", "y", "z"):
            is_free = (ax == free_ax)
            setattr(pb, f"lock_ik_{ax}", not is_free)
            setattr(pb, f"use_ik_limit_{ax}", is_free)
            if is_free:
                setattr(pb, f"ik_min_{ax}", math.radians(lo_deg))
                setattr(pb, f"ik_max_{ax}", math.radians(hi_deg))

    # Add DAMPED_TRACK constraints for counterbalance cylinder/rod articulation (strict DAG, zero cycle)
    pb_cyl = arm_obj.pose.bones["J2_Counterbal_Cyl"]
    c_cyl = pb_cyl.constraints.new(type="DAMPED_TRACK")
    c_cyl.target = arm_obj
    c_cyl.subtarget = "J2_Counterbal_Rod"
    c_cyl.head_tail = 0.0
    c_cyl.track_axis = "TRACK_Y"

    pb_rod = arm_obj.pose.bones["J2_Counterbal_Rod"]
    c_rod = pb_rod.constraints.new(type="DAMPED_TRACK")
    c_rod.target = arm_obj
    c_rod.subtarget = "J2_Counterbal_BasePin"
    c_rod.head_tail = 0.0
    c_rod.track_axis = "TRACK_Y"

    # Mandatory J6_Flange_Socket Empty bone-parented to J6_Flange
    j6_sock = geo.create_ctrl_empty(
        "J6_Flange_Socket",
        location=(0.0, 0.0, 0.0),
        coll=coll,
        parent=None,
        display_type="ARROWS",
        size=0.25,
    )
    geo.bind_object_to_bone(j6_sock, arm_obj, "J6_Flange")
    j6_sock.location = (0.0, 0.0, 0.0)
    j6_sock.rotation_euler = (-math.pi * 0.5, 0.0, 0.0)

    # Optional IK helper Empty (influence=0.0 at rest so FK rest pose is deterministic)
    ik_target = geo.create_ctrl_empty(
        "CTRL_MCH_08_IK_Target",
        location=(0.890, 0.000, 3.590),
        coll=coll,
        parent=root_obj,
        display_type="PLAIN_AXES",
        size=0.30,
    )
    pb_j5 = arm_obj.pose.bones["J5_Wrist"]
    ik_con = pb_j5.constraints.new(type="IK")
    ik_con.target = ik_target
    ik_con.chain_count = 5
    ik_con.use_stretch = False
    ik_con.influence = 0.0

    cyl_s = int(tp["cyl_segs"])
    ring_s = int(tp["ring_segs"])
    bev_s = int(tp["bevel_segs"])

    # ------------------------------------------------------------------
    # 2. MCH_08_Axis7_TrackBed (Static on Root, X in [-1.10, +1.10], Z in [0.00, 0.34])
    # ------------------------------------------------------------------
    bm = bmesh.new()
    # 8 heavy floor anchor pads (Z = 0.00 .. 0.03) + M20 anchor bolts
    for xp in (-0.98, -0.33, 0.33, 0.98):
        for yp in (-0.28, 0.28):
            geo.add_beveled_box(
                bm, (xp, yp, 0.015), (0.18, 0.14, 0.030), bevel_width=0.004, bevel_segments=bev_s, mat_idx=1
            )
            geo.add_hex_bolt(bm, (xp - 0.05, yp, 0.030), bolt_radius=0.011, head_height=0.011, mat_idx=3)
            geo.add_hex_bolt(bm, (xp + 0.05, yp, 0.030), bolt_radius=0.011, head_height=0.011, mat_idx=3)

    # Twin longitudinal I-beams forming the 2.20 m track bed (X in [-1.10, +1.10])
    for yp in (-0.20, 0.20):
        geo.add_structural_beam(
            bm, (-1.10, yp, 0.16), (1.10, yp, 0.16),
            profile="I", height=0.26, width=0.14, web_t=0.016, flange_t=0.020,
            bevel_width=0.003, mat_idx=2,
        )
    # Cross web tie plates & top bed plate
    for xp in (-0.95, -0.48, 0.0, 0.48, 0.95):
        geo.add_beveled_box(
            bm, (xp, 0.0, 0.16), (0.04, 0.34, 0.20), bevel_width=0.003, bevel_segments=1, mat_idx=2
        )
    geo.add_beveled_box(
        bm, (0.0, 0.0, 0.295), (2.20, 0.58, 0.030), bevel_width=0.004, bevel_segments=bev_s, mat_idx=1
    )
    # Dual 45 mm profiled linear guideways (Z = 0.31 .. 0.34)
    for yp in (-0.22, 0.22):
        geo.add_beveled_box(
            bm, (0.0, yp, 0.325), (2.12, 0.045, 0.030), bevel_width=0.003, bevel_segments=1, mat_idx=4
        )
    # Helical rack spine + teeth along Y = 0.0
    geo.add_beveled_box(
        bm, (0.02, 0.0, 0.322), (1.96, 0.048, 0.024), bevel_width=0.002, bevel_segments=1, mat_idx=1
    )
    n_teeth = int(tp["rack_teeth"])
    for k in range(n_teeth):
        tx = -0.92 + (1.88 * k) / max(1, n_teeth - 1)
        geo.add_beveled_box(
            bm, (tx, 0.0, 0.338), (0.016, 0.044, 0.012), bevel_width=0.0015, bevel_segments=1, mat_idx=3
        )
    # End-stop polyurethane dampers (caution_yellow + rubber_tire)
    for xp in (-1.05, 1.05):
        for yp in (-0.22, 0.22):
            geo.add_beveled_box(
                bm, (xp, yp, 0.34), (0.06, 0.08, 0.06), bevel_width=0.004, bevel_segments=1, mat_idx=10
            )
            geo.add_cylinder_between(
                bm, (xp - math.copysign(0.03, xp), yp, 0.34), (xp - math.copysign(0.07, xp), yp, 0.34),
                r0=0.026, segs=10, bevel_caps=0.003, mat_idx=8,
            )
    # 7th-axis drive motor + planetary gearbox at -X end (within X >= -1.10)
    geo.add_beveled_box(
        bm, (-1.01, -0.02, 0.18), (0.16, 0.16, 0.16), bevel_width=0.005, bevel_segments=bev_s, mat_idx=1
    )
    _add_finned_servo_motor(
        bm, (-1.01, -0.10, 0.18), (-1.01, -0.34, 0.18), radius=0.075,
        segs=cyl_s, bevel_segs=bev_s, mat_body_idx=1, mat_cap_idx=3, mat_brass_idx=6,
    )
    # Side drag-chain trough + articulated drag chain (Y = -0.34, X in [-0.95, +0.95])
    geo.add_structural_beam(
        bm, (-1.02, -0.34, 0.06), (1.02, -0.34, 0.06),
        profile="U", height=0.09, width=0.14, web_t=0.006, flange_t=0.006,
        bevel_width=0.001, mat_idx=3,
    )
    dc_pts = [
        (-0.95, -0.34, 0.08),
        (-0.35, -0.34, 0.08),
        (-0.18, -0.34, 0.16),
        (-0.35, -0.34, 0.25),
        (-0.55, -0.34, 0.26),
    ]
    geo.add_drag_chain(
        bm, dc_pts, width=0.10, height=0.055,
        link_pitch=1.40 / float(tp["drag_links"]),
        up_hint=(0.0, 0.0, 1.0), mat_body_idx=8, mat_pin_idx=3,
    )
    geo.finish_bmesh_to_object(
        "MCH_08_Axis7_TrackBed", bm, mat_list, coll, parent=root_obj, uv_scale=0.5, sharp_angle_deg=35.0
    )

    # ------------------------------------------------------------------
    # 3. MCH_08_Axis7_Carriage & MCH_08_Pedestal (Bound to Axis7_Rail)
    # ------------------------------------------------------------------
    bm = bmesh.new()
    # Main CNC carriage plate (Z = 0.365 .. 0.455)
    geo.add_beveled_box(
        bm, (-0.55, 0.0, 0.410), (0.86, 0.70, 0.090), bevel_width=0.008, bevel_segments=bev_s, mat_idx=2
    )
    # 4 recirculating roller runner blocks around rails
    for rx in (-0.82, -0.28):
        for ry in (-0.22, 0.22):
            geo.add_beveled_box(
                bm, (rx, ry, 0.345), (0.18, 0.10, 0.065), bevel_width=0.004, bevel_segments=1, mat_idx=1
            )
    # Drag-chain tow arm on carriage (-Y side)
    geo.add_beveled_box(
        bm, (-0.55, -0.34, 0.335), (0.12, 0.08, 0.15), bevel_width=0.003, bevel_segments=1, mat_idx=0
    )
    # Grease lubrication block + brass fittings
    geo.add_beveled_box(
        bm, (-0.18, -0.26, 0.470), (0.09, 0.06, 0.045), bevel_width=0.003, bevel_segments=1, mat_idx=6
    )
    _create_bone_mesh("MCH_08_Axis7_Carriage", bm, mat_list, coll, arm_obj, "Axis7_Rail", uv_scale=0.6)

    # Octagonal Ribbed Pedestal (Z = 0.455 .. 1.120)
    bm = bmesh.new()
    _add_octa_frustum(bm, 0.455, 0.500, 0.440, 0.435, cx=-0.55, cy=0.0, sides=16, mat_idx=1)
    _add_octa_frustum(bm, 0.500, 1.040, 0.360, 0.335, cx=-0.55, cy=0.0, sides=8, mat_idx=1)
    # Base flange bolts (12x M20)
    for k in range(12):
        ang = (2.0 * math.pi * k) / 12.0
        geo.add_hex_bolt(
            bm, (-0.55 + 0.395 * math.cos(ang), 0.395 * math.sin(ang), 0.500),
            bolt_radius=0.012, head_height=0.012, mat_idx=3,
        )
    # 8 radial vertical gusset ribs
    for k in range(8):
        ang = math.radians(22.5 + 45.0 * k)
        rx = -0.55 + 0.365 * math.cos(ang)
        ry = 0.365 * math.sin(ang)
        geo.add_beveled_box(
            bm, (rx, ry, 0.72), (0.09, 0.022, 0.44),
            rot_euler=(0.0, 0.0, ang), bevel_width=0.003, bevel_segments=1, mat_idx=2,
        )
    # Access hatch + junction box + WLL plate
    geo.add_beveled_box(
        bm, (-0.55, -0.355, 0.78), (0.24, 0.035, 0.30), bevel_width=0.004, bevel_segments=1, mat_idx=9
    )
    geo.add_beveled_box(
        bm, (-0.55, 0.355, 0.78), (0.26, 0.08, 0.24), bevel_width=0.004, bevel_segments=1, mat_idx=9
    )
    geo.add_beveled_box(
        bm, (-0.55, -0.375, 0.96), (0.18, 0.008, 0.09), bevel_width=0.001, bevel_segments=1, mat_idx=18
    )
    # Top slewing bearing ring (Z = 1.040 .. 1.120)
    _add_hollow_ring(
        bm, (-0.55, 0.0, 1.080), (0.0, 0.0, 1.0), 0.420, 0.220, 0.080, ring_s, mat_idx=1
    )
    for k in range(16):
        ang = (2.0 * math.pi * k) / 16.0
        geo.add_hex_bolt(
            bm, (-0.55 + 0.370 * math.cos(ang), 0.370 * math.sin(ang), 1.120),
            bolt_radius=0.009, head_height=0.009, mat_idx=3,
        )
    _create_bone_mesh("MCH_08_Pedestal", bm, mat_list, coll, arm_obj, "Axis7_Rail", uv_scale=0.6)

    # ------------------------------------------------------------------
    # 4. MCH_08_J1_Turret (Bound to J1_Base)
    # ------------------------------------------------------------------
    bm = bmesh.new()
    # Turret base ring & main casting (Z = 1.120 .. 1.68)
    geo.add_cylinder_between(
        bm, (-0.55, 0.0, 1.122), (-0.55, 0.0, 1.24), r0=0.41, r1=0.39, segs=ring_s, bevel_caps=0.006, mat_idx=0
    )
    geo.add_beveled_box(
        bm, (-0.56, 0.0, 1.44), (0.78, 0.56, 0.42), bevel_width=0.022, bevel_segments=bev_s, mat_idx=0
    )
    # Twin shoulder clevis cheeks around J2 (-0.27, 0.0, 1.65)
    for yp in (-0.24, 0.24):
        geo.add_beveled_box(
            bm, (-0.36, yp, 1.63), (0.44, 0.11, 0.36), bevel_width=0.015, bevel_segments=bev_s, mat_idx=0
        )
        geo.add_cylinder_between(
            bm, (-0.27, yp - math.copysign(0.06, yp), 1.65), (-0.27, yp + math.copysign(0.06, yp), 1.65),
            r0=0.20, segs=cyl_s, bevel_caps=0.006, mat_idx=1,
        )
    # Rear counterbalance trunnion yoke (-0.92, 0.0, 1.46)
    for yp in (-0.14, 0.14):
        geo.add_beveled_box(
            bm, (-0.89, yp, 1.45), (0.20, 0.07, 0.18), bevel_width=0.008, bevel_segments=1, mat_idx=1
        )
    geo.add_cylinder_between(
        bm, (-0.92, -0.18, 1.46), (-0.92, 0.18, 1.46), r0=0.055, segs=16, bevel_caps=0.004, mat_idx=4
    )
    # J1 vertical servo motor (back top of turret) + J2 right-side servo motor
    _add_finned_servo_motor(
        bm, (-0.66, 0.16, 1.64), (-0.66, 0.16, 2.02), radius=0.095,
        segs=cyl_s, bevel_segs=bev_s, mat_body_idx=1, mat_cap_idx=3, mat_brass_idx=6,
    )
    _add_finned_servo_motor(
        bm, (-0.27, -0.31, 1.65), (-0.27, -0.62, 1.65), radius=0.105,
        segs=cyl_s, bevel_segs=bev_s, mat_body_idx=1, mat_cap_idx=3, mat_brass_idx=6,
    )
    # Dress-pack entry saddle & catenary umbilical loop from pedestal to turret
    geo.add_catenary_hose(
        bm, (-0.55, -0.34, 0.56), (-0.75, -0.34, 1.40),
        sag=0.12, radius=0.032, segs_length=int(tp["hose_len_segs"]),
        segs_radial=int(tp["hose_rad_segs"]), mat_hose_idx=7, mat_fitting_idx=6,
    )
    _create_bone_mesh("MCH_08_J1_Turret", bm, mat_list, coll, arm_obj, "J1_Base", uv_scale=0.6)

    # ------------------------------------------------------------------
    # 5. MCH_08_Counterbalance (Hydropneumatic Cylinder + N2 Accumulator + Rod)
    # ------------------------------------------------------------------
    bm_cyl = bmesh.new()
    geo.add_hydraulic_cylinder(
        bm_cyl, (-0.92, 0.0, 1.46), (-0.75, 0.0, 2.18),
        bore_radius=0.092, rod_radius=0.048, barrel_ratio=0.72,
        add_ports=True, add_clevis=True, segs=cyl_s,
        mat_barrel_idx=0, mat_rod_idx=4, mat_collar_idx=1, mat_brass_idx=6,
    )
    # Nitrogen accumulator bottle alongside counterbalance cylinder
    geo.add_cylinder_between(
        bm_cyl, (-0.98, -0.17, 1.42), (-0.86, -0.17, 1.94),
        r0=0.075, segs=cyl_s, bevel_caps=0.015, mat_idx=1,
    )
    geo.add_catenary_hose(
        bm_cyl, (-0.88, -0.17, 1.92), (-0.86, -0.07, 1.72),
        sag=0.04, radius=0.014, segs_length=8, segs_radial=8, mat_hose_idx=7, mat_fitting_idx=6,
    )
    _create_bone_mesh("MCH_08_Counterbal_Cyl", bm_cyl, mat_list, coll, arm_obj, "J2_Counterbal_Cyl", uv_scale=0.8)

    bm_rod = bmesh.new()
    geo.add_cylinder_between(
        bm_rod, (-0.58, 0.0, 2.34), (-0.78, 0.0, 2.14),
        r0=0.046, segs=cyl_s, bevel_caps=0.004, mat_idx=4,
    )
    geo.add_cylinder_between(
        bm_rod, (-0.58, -0.11, 2.34), (-0.58, 0.11, 2.34),
        r0=0.048, segs=14, bevel_caps=0.004, mat_idx=1,
    )
    _create_bone_mesh("MCH_08_Counterbal_Rod", bm_rod, mat_list, coll, arm_obj, "J2_Counterbal_Rod", uv_scale=0.8)

    # ------------------------------------------------------------------
    # 6. MCH_08_J2_LowerArm (Bound to J2_Shoulder)
    # ------------------------------------------------------------------
    bm = bmesh.new()
    p_j2 = Vector((-0.27, 0.0, 1.65))
    p_j3 = Vector((-0.70, 0.0, 3.05))
    arm_dir = (p_j3 - p_j2).normalized()
    arm_len = (p_j3 - p_j2).length
    arm_mid = (p_j2 + p_j3) * 0.5
    pitch_j2 = math.atan2(-arm_dir.x, arm_dir.z)  # rotation around +Y from +Z

    # Twin ribbed I-section side beams (Y = +/- 0.13)
    for yp in (-0.13, 0.13):
        geo.add_structural_beam(
            bm, (-0.27, yp, 1.65), (-0.70, yp, 3.05),
            profile="I", height=0.34, width=0.11, web_t=0.022, flange_t=0.028,
            roll_deg=90.0, bevel_width=0.004, mat_idx=0,
        )
    # Cross structural webs & counterweight lug bridge (recessed cleanly between twin I-beams)
    for frac in (0.24, 0.50, 0.76):
        cp = p_j2 + arm_dir * (frac * arm_len)
        geo.add_beveled_box(
            bm, tuple(cp), (0.16, 0.22, 0.055),
            rot_euler=(0.0, pitch_j2, 0.0), bevel_width=0.004, bevel_segments=1, mat_idx=0,
        )
    # Coaxial J2 & J3 bearing caps
    for cx, cz, rr in ((-0.27, 1.65, 0.21), (-0.70, 3.05, 0.19)):
        geo.add_cylinder_between(
            bm, (cx, -0.22, cz), (cx, 0.22, cz), r0=rr, segs=cyl_s, bevel_caps=0.008, mat_idx=1
        )
        geo.add_cylinder_between(
            bm, (cx, -0.24, cz), (cx, 0.24, cz), r0=rr * 0.62, segs=cyl_s, bevel_caps=0.005, mat_idx=3
        )
    # Corrugated flexible dress pack along Y=+0.26 side of lower arm
    dp_p0 = (-0.36, 0.28, 1.72)
    dp_p1 = (-0.74, 0.26, 3.02)
    geo.add_catenary_hose(
        bm, dp_p0, dp_p1, sag=0.06, radius=0.036,
        segs_length=int(tp["hose_len_segs"]), segs_radial=int(tp["hose_rad_segs"]),
        mat_hose_idx=7, mat_fitting_idx=6,
    )
    n_ribs = int(tp["rib_rings"])
    for k in range(n_ribs):
        t = (k + 0.5) / n_ribs
        rp0 = Vector(dp_p0).lerp(Vector(dp_p1), t)
        rp0.z -= 4.0 * 0.06 * t * (1.0 - t)
        rp1 = rp0 + arm_dir * 0.022
        is_clamp = (k % 4 == 0)
        geo.add_cylinder_between(
            bm, tuple(rp0), tuple(rp1),
            r0=0.050 if is_clamp else 0.044,
            segs=12, bevel_caps=0.003,
            mat_idx=1 if is_clamp else 7,
        )
    _create_bone_mesh("MCH_08_J2_LowerArm", bm, mat_list, coll, arm_obj, "J2_Shoulder", uv_scale=0.6)

    # ------------------------------------------------------------------
    # 7. MCH_08_J3_UpperArm (Bound to J3_Elbow — peaks cleanly at Z = 3.900 m!)
    # ------------------------------------------------------------------
    bm = bmesh.new()
    # Main elbow housing (X in [-1.06, +0.08], Z in [2.88, 3.85])
    geo.add_beveled_box(
        bm, (-0.52, 0.0, 3.30), (0.86, 0.42, 0.52), bevel_width=0.025, bevel_segments=bev_s, mat_idx=0
    )
    # Top dress-pack clamp bridge + amber warning beacon reaching Z_max = 3.900 m
    geo.add_beveled_box(
        bm, (-0.54, 0.0, 3.63), (0.48, 0.30, 0.14), bevel_width=0.010, bevel_segments=1, mat_idx=1
    )
    # Beacon stalk + amber lens dome (exact max Z = 3.900 m)
    geo.add_cylinder_between(
        bm, (-0.70, 0.0, 3.70), (-0.70, 0.0, 3.80), r0=0.032, segs=12, bevel_caps=0.003, mat_idx=1
    )
    geo.add_cylinder_between(
        bm, (-0.70, 0.0, 3.80), (-0.70, 0.0, 3.900), r0=0.042, r1=0.036, segs=cyl_s, bevel_caps=0.006, mat_idx=14
    )
    # Rear triple-servo motor pack (J3/J4/J5 drives extending to X = -1.06)
    _add_finned_servo_motor(
        bm, (-0.76, 0.0, 3.34), (-1.06, 0.0, 3.38), radius=0.095,
        segs=cyl_s, bevel_segs=bev_s, mat_body_idx=1, mat_cap_idx=3, mat_brass_idx=6,
    )
    _add_finned_servo_motor(
        bm, (-0.72, -0.15, 3.12), (-1.04, -0.15, 3.12), radius=0.075,
        segs=cyl_s, bevel_segs=bev_s, mat_body_idx=1, mat_cap_idx=3, mat_brass_idx=6,
    )
    _add_finned_servo_motor(
        bm, (-0.72, 0.15, 3.12), (-1.04, 0.15, 3.12), radius=0.075,
        segs=cyl_s, bevel_segs=bev_s, mat_body_idx=1, mat_cap_idx=3, mat_brass_idx=6,
    )
    # Forward collar transitioning into J4_Forearm at (0.05, 0.0, 3.255)
    geo.add_cylinder_between(
        bm, (-0.12, 0.0, 3.21), (0.05, 0.0, 3.255), r0=0.175, r1=0.155, segs=cyl_s, bevel_caps=0.006, mat_idx=1
    )
    _create_bone_mesh("MCH_08_J3_UpperArm", bm, mat_list, coll, arm_obj, "J3_Elbow", uv_scale=0.6)

    # ------------------------------------------------------------------
    # 8. MCH_08_J4_Forearm (Bound to J4_Forearm)
    # ------------------------------------------------------------------
    bm = bmesh.new()
    geo.add_cylinder_between(
        bm, (0.05, 0.0, 3.255), (0.36, 0.0, 3.34), r0=0.150, r1=0.135, segs=cyl_s, bevel_caps=0.006, mat_idx=0
    )
    # Rotary slip-ring collar
    geo.add_cylinder_between(
        bm, (0.36, 0.0, 3.34), (0.46, 0.0, 3.365), r0=0.145, segs=cyl_s, bevel_caps=0.004, mat_idx=1
    )
    # Tapered hollow-wrist barrel to J5_Wrist (0.89, 0.0, 3.48)
    geo.add_cylinder_between(
        bm, (0.46, 0.0, 3.365), (0.84, 0.0, 3.467), r0=0.125, r1=0.098, segs=cyl_s, bevel_caps=0.005, mat_idx=0
    )
    # Side-mounted corrugated umbilical loop (-Y front side) + pipe clamps
    geo.add_catenary_hose(
        bm, (0.12, -0.145, 3.29), (0.76, -0.115, 3.46),
        sag=0.07, radius=0.026, segs_length=int(tp["hose_len_segs"]),
        segs_radial=int(tp["hose_rad_segs"]), mat_hose_idx=7, mat_fitting_idx=6,
    )
    geo.add_beveled_box(
        bm, (0.42, -0.135, 3.35), (0.045, 0.06, 0.06), bevel_width=0.003, bevel_segments=1, mat_idx=1
    )
    _create_bone_mesh("MCH_08_J4_Forearm", bm, mat_list, coll, arm_obj, "J4_Forearm", uv_scale=0.8)

    # ------------------------------------------------------------------
    # 9. MCH_08_J5_Wrist & MCH_08_J6_Flange (ISO-9409-1-160-4-M10)
    # ------------------------------------------------------------------
    bm = bmesh.new()
    for yp in (-0.095, 0.095):
        geo.add_beveled_box(
            bm, (0.86, yp, 3.475), (0.16, 0.055, 0.14), bevel_width=0.008, bevel_segments=1, mat_idx=1
        )
    geo.add_cylinder_between(
        bm, (0.89, -0.135, 3.48), (0.89, 0.135, 3.48), r0=0.088, segs=cyl_s, bevel_caps=0.006, mat_idx=1
    )
    geo.add_cylinder_between(
        bm, (0.89, 0.0, 3.48), (0.89, 0.0, 3.60), r0=0.096, r1=0.088, segs=cyl_s, bevel_caps=0.004, mat_idx=1
    )
    _create_bone_mesh("MCH_08_J5_Wrist", bm, mat_list, coll, arm_obj, "J5_Wrist", uv_scale=1.0)

    bm = bmesh.new()
    geo.add_cylinder_between(
        bm, (0.89, 0.0, 3.595), (0.89, 0.0, 3.718), r0=0.088, r1=0.094, segs=ring_s, bevel_caps=0.004, mat_idx=1
    )
    _add_iso_9409_160_flange(
        bm,
        mating_center=(0.890, 0.000, 3.740),
        segs=ring_s,
        mat_flange_idx=5,
        mat_bolt_idx=3,
        mat_pin_idx=6,
    )
    _create_bone_mesh("MCH_08_J6_Flange", bm, mat_list, coll, arm_obj, "J6_Flange", uv_scale=1.5)

    # ------------------------------------------------------------------
    # 10. MCH_08_Controller_HMI (Static on Root: X in [-1.07,-0.26], Y in [-0.78,-0.43], Z in [0,1.65])
    #     Clears MCH_08_Pedestal (Y_min=-0.44) & TrackBed drag-chain trough (Y_min=-0.41)
    # ------------------------------------------------------------------
    bm = bmesh.new()
    # Plinth base (Z = 0.00 .. 0.08, Y in [-0.75, -0.45])
    geo.add_beveled_box(
        bm, (-0.68, -0.60, 0.04), (0.78, 0.30, 0.08), bevel_width=0.004, bevel_segments=1, mat_idx=1
    )
    # Main cabinet body (Z = 0.08 .. 1.45, Y in [-0.74, -0.46])
    geo.add_beveled_box(
        bm, (-0.68, -0.60, 0.765), (0.76, 0.28, 1.37), bevel_width=0.008, bevel_segments=bev_s, mat_idx=9
    )
    # Front twin recessed door panels + rotary isolator + E-stop mushroom
    for dxp in (-0.86, -0.50):
        geo.add_beveled_box(
            bm, (dxp, -0.745, 0.76), (0.32, 0.015, 1.18), bevel_width=0.003, bevel_segments=1, mat_idx=2
        )
    # Cooling louver slats on front lower right door
    for k in range(5):
        geo.add_beveled_box(
            bm, (-0.50, -0.750, 0.28 + k * 0.055), (0.22, 0.010, 0.022), bevel_width=0.001, bevel_segments=1, mat_idx=1
        )
    # Main rotary disconnect handle + E-stop button + high-voltage placard
    geo.add_beveled_box(
        bm, (-0.44, -0.752, 1.18), (0.07, 0.020, 0.07), bevel_width=0.002, bevel_segments=1, mat_idx=10
    )
    geo.add_cylinder_between(
        bm, (-0.44, -0.752, 1.05), (-0.44, -0.780, 1.05), r0=0.022, segs=12, bevel_caps=0.004, mat_idx=11
    )
    geo.add_beveled_box(
        bm, (-0.86, -0.752, 1.08), (0.16, 0.008, 0.12), bevel_width=0.001, bevel_segments=1, mat_idx=17
    )
    # 3-tier LED status tower on cabinet top (Z = 1.45 .. 1.65, centered at Y = -0.60)
    geo.add_cylinder_between(
        bm, (-0.98, -0.60, 1.45), (-0.98, -0.60, 1.50), r0=0.024, segs=12, bevel_caps=0.002, mat_idx=1
    )
    geo.add_cylinder_between(bm, (-0.98, -0.60, 1.502), (-0.98, -0.60, 1.548), r0=0.026, segs=12, mat_idx=13)
    geo.add_cylinder_between(bm, (-0.98, -0.60, 1.552), (-0.98, -0.60, 1.598), r0=0.026, segs=12, mat_idx=14)
    geo.add_cylinder_between(bm, (-0.98, -0.60, 1.602), (-0.98, -0.60, 1.650), r0=0.026, segs=12, bevel_caps=0.003, mat_idx=15)

    # HMI Teach Pendant mounted on right side cradle of controller (centered at Y = -0.60)
    geo.add_beveled_box(
        bm, (-0.28, -0.60, 1.12), (0.04, 0.22, 0.28), bevel_width=0.006, bevel_segments=1, mat_idx=8
    )
    geo.add_beveled_box(
        bm, (-0.258, -0.60, 1.13), (0.012, 0.17, 0.16), bevel_width=0.002, bevel_segments=1, mat_idx=12
    )
    geo.add_cylinder_between(
        bm, (-0.255, -0.54, 1.24), (-0.235, -0.54, 1.24), r0=0.016, segs=10, bevel_caps=0.003, mat_idx=11
    )
    # Pendant coiled umbilical (stays <= Y=-0.47, well clear of pedestal) + floor cable-gland conduit
    geo.add_catenary_hose(
        bm, (-0.28, -0.60, 0.98), (-0.34, -0.47, 0.80),
        sag=0.12, radius=0.012, segs_length=10, segs_radial=8, mat_hose_idx=7, mat_fitting_idx=6,
    )
    geo.add_catenary_hose(
        bm, (-0.68, -0.46, 0.12), (-0.68, -0.440, 0.020),
        sag=0.015, radius=0.016, segs_length=8, segs_radial=8, mat_hose_idx=7, mat_fitting_idx=6,
    )
    geo.add_cylinder_between(
        bm, (-0.68, -0.440, 0.000), (-0.68, -0.440, 0.024), r0=0.024, segs=12, bevel_caps=0.002, mat_idx=1
    )
    geo.finish_bmesh_to_object(
        "MCH_08_Controller_HMI", bm, mat_list, coll, parent=root_obj, uv_scale=0.6, sharp_angle_deg=35.0
    )

    # ------------------------------------------------------------------
    # 11. MCH_08_Safety_Perimeter (Exact Y in [-0.75, +0.75], X in [-1.10, +1.10])
    # ------------------------------------------------------------------
    bm = bmesh.new()
    # Rear safety fence along Y = +0.71 (outer plate Y_max = +0.750)
    post_xs = (-1.04, -0.35, 0.35, 1.04)
    for px in post_xs:
        # Hazard-striped anchor plate (Z = 0.00 .. 0.02)
        geo.add_beveled_box(
            bm, (px, 0.68, 0.010), (0.14, 0.14, 0.020), bevel_width=0.002, bevel_segments=1, mat_idx=16
        )
        # 80x80 mm yellow RHS stanchion (Z = 0.02 .. 1.85)
        geo.add_beveled_box(
            bm, (px, 0.70, 0.935), (0.075, 0.075, 1.83), bevel_width=0.004, bevel_segments=1, mat_idx=10
        )
    # 3 framed welded-wire safety panels between the 4 stanchions
    for i in range(3):
        x0, x1 = post_xs[i] + 0.04, post_xs[i + 1] - 0.04
        xc = 0.5 * (x0 + x1)
        pw = x1 - x0
        # Top/bottom/mid rails
        for rz in (0.18, 0.98, 1.78):
            geo.add_beveled_box(
                bm, (xc, 0.70, rz), (pw, 0.032, 0.036), bevel_width=0.002, bevel_segments=1, mat_idx=1
            )
        # Safety warning placard on center panel
        if i == 1:
            geo.add_beveled_box(
                bm, (xc, 0.678, 1.38), (0.28, 0.008, 0.18), bevel_width=0.001, bevel_segments=1, mat_idx=17
            )
        if bool(tp["mesh_wire_grid"]):
            for wx_i in range(1, 5):
                wx = x0 + (pw * wx_i) / 5.0
                geo.add_beveled_box(
                    bm, (wx, 0.70, 0.98), (0.010, 0.010, 1.56), bevel_width=0.001, bevel_segments=1, mat_idx=1
                )
            for wz_i in range(1, 6):
                wz = 0.18 + (1.60 * wz_i) / 6.0
                geo.add_beveled_box(
                    bm, (xc, 0.70, wz), (pw, 0.010, 0.010), bevel_width=0.001, bevel_segments=1, mat_idx=1
                )
        else:
            for wx_i in range(1, 3):
                wx = x0 + (pw * wx_i) / 3.0
                geo.add_beveled_box(
                    bm, (wx, 0.70, 0.98), (0.014, 0.014, 1.56), bevel_width=0.001, bevel_segments=1, mat_idx=1
                )

    # Front-right optical light-curtain column at (+1.04, -0.68, Z=0..1.72) defining Y_min=-0.75
    geo.add_beveled_box(
        bm, (1.03, -0.68, 0.010), (0.14, 0.14, 0.020), bevel_width=0.002, bevel_segments=1, mat_idx=16
    )
    geo.add_beveled_box(
        bm, (1.03, -0.68, 0.87), (0.070, 0.070, 1.70), bevel_width=0.004, bevel_segments=1, mat_idx=10
    )
    geo.add_beveled_box(
        bm, (0.992, -0.68, 0.92), (0.012, 0.042, 1.44), bevel_width=0.002, bevel_segments=1, mat_idx=19
    )
    geo.add_cylinder_between(
        bm, (1.03, -0.68, 1.72), (1.03, -0.68, 1.78), r0=0.024, segs=10, bevel_caps=0.003, mat_idx=13
    )

    geo.finish_bmesh_to_object(
        "MCH_08_Safety_Perimeter", bm, mat_list, coll, parent=root_obj, uv_scale=0.6, sharp_angle_deg=35.0
    )

    # Ground and deduplicate
    pbr.deduplicate_materials()
    geo.ground_asset_to_z0(root_obj)
    bpy.context.view_layer.update()

    return coll, root_obj, arm_obj


def export_webgl_glb(coll: bpy.types.Collection, glb_path: Path) -> Path:
    glb_path.parent.mkdir(parents=True, exist_ok=True)
    pbr.clamp_materials_for_webgl()

    for o in bpy.context.scene.objects:
        o.select_set(False)

    mesh_objs = [
        o for o in coll.all_objects
        if o.type == "MESH" and not o.hide_viewport and not o.hide_render
    ]
    # Bake bone/parent world transforms directly into mesh vertices so glTF AABB is axis-aligned
    bpy.context.view_layer.update()
    for o in mesh_objs:
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = Matrix.Identity(4)
        o.data.transform(mw)
        o.data.update()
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
        coll, root_obj, _ = build_mch_08(profile="CINEMA")
        blend_path.parent.mkdir(parents=True, exist_ok=True)
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
        bounds = geo.compute_hierarchy_bounds(root_obj)
        total_tris = sum(
            len(o.data.loop_triangles) if (o.data.loop_triangles or o.data.calc_loop_triangles() or True) else 0
            for o in coll.all_objects if o.type == "MESH"
        )
        print(f"[MCH_08 CINEMA] Saved {blend_path} | tris={total_tris} | size={bounds['size']} | min_z={bounds['min'][2]:.5f}")

        if args.render_sheet and spec_path.is_file():
            import audit_machinery_asset  # noqa: E402
            audit_machinery_asset.render_qa_contact_sheet(spec_path)

    if args.profile in ("WEBGL", "BOTH"):
        coll_w, root_w, _ = build_mch_08(profile="WEBGL")
        export_webgl_glb(coll_w, glb_path)
        bounds_w = geo.compute_hierarchy_bounds(root_w)
        total_tris_w = sum(
            len(o.data.loop_triangles) if (o.data.loop_triangles or o.data.calc_loop_triangles() or True) else 0
            for o in coll_w.all_objects if o.type == "MESH"
        )
        print(f"[MCH_08 WEBGL] Exported {glb_path} | tris={total_tris_w} | size={bounds_w['size']}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
