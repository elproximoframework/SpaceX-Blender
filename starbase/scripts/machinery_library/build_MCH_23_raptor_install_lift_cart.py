"""Builder paramétrico Cinema Hero & WebGL para MCH_23_raptor_install_lift_cart.

Carro elevador hidráulico autopropulsado para transporte, basculación (0°-90°),
alineación gimbal y elevación vertical (1.20-4.80 m) de motores Raptor 3 SL (Ø 1.30 m)
y Raptor 3 Vacuum (Ø 2.35 m) en Starfactory ST06 y MegaBay 1/2.

Uso CLI:
  blender --background --factory-startup --python build_MCH_23_raptor_install_lift_cart.py -- --profile BOTH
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
for _p in (str(_HERE), str(_SCRIPTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import config_paths  # noqa: E402
import machinery_geo_utils as geo  # noqa: E402
import machinery_pbr_kit as pbr  # noqa: E402

ASSET_ID = "MCH_23_raptor_install_lift_cart"
FAMILY = "W5"
ARMATURE_NAME = "Rig_MCH_23"


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    ap = argparse.ArgumentParser(description=f"Build {ASSET_ID} (Perfil B .blend / Perfil A .glb)")
    ap.add_argument(
        "--profile",
        choices=["CINEMA", "WEBGL", "BOTH"],
        default="BOTH",
        help="Perfil de salida (CINEMA=.blend, WEBGL=.glb, BOTH=ambos).",
    )
    return ap.parse_args(list(argv))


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
    weights_by_bone: Dict[str, List[Tuple[int, float]]],
) -> None:
    obj.parent = arm_obj
    obj.parent_type = "OBJECT"
    obj.matrix_parent_inverse = Matrix.Identity(4)
    for bname, pairs in weights_by_bone.items():
        if not pairs:
            continue
        vg = obj.vertex_groups.get(bname) or obj.vertex_groups.new(name=bname)
        for v_idx, w in pairs:
            if w > 1e-6:
                vg.add([v_idx], float(w), "ADD")
    mod = obj.modifiers.new(name="Armature", type="ARMATURE")
    mod.object = arm_obj
    mod.use_vertex_groups = True


def _add_copy_loc_y_constraint(
    arm_obj: bpy.types.Object,
    bone_name: str,
    target_bone: str,
    influence: float,
) -> None:
    pb = arm_obj.pose.bones.get(bone_name)
    if pb is None:
        return
    con = pb.constraints.new(type="COPY_LOCATION")
    con.target = arm_obj
    con.subtarget = target_bone
    con.use_x = False
    con.use_y = True
    con.use_z = False
    con.use_offset = False
    con.owner_space = "LOCAL"
    con.target_space = "LOCAL"
    con.influence = float(influence)


def _add_copy_rot_y_constraint(
    arm_obj: bpy.types.Object,
    bone_name: str,
    target_bone: str,
    influence: float = 1.0,
) -> None:
    pb = arm_obj.pose.bones.get(bone_name)
    if pb is None:
        return
    con = pb.constraints.new(type="COPY_ROTATION")
    con.target = arm_obj
    con.subtarget = target_bone
    con.use_x = False
    con.use_y = True
    con.use_z = False
    con.owner_space = "LOCAL"
    con.target_space = "LOCAL"
    con.influence = float(influence)


def _build_material_slots(profile: str) -> Tuple[List[bpy.types.Material], Dict[str, int]]:
    lib = pbr.build_machinery_materials(profile=profile)
    ordered_keys = [
        "spacex_white",     # 0
        "spacex_slate",     # 1
        "structural_steel", # 2
        "cast_iron",        # 3
        "galvanized",       # 4
        "chrome_rod",       # 5
        "brass",            # 6
        "rubber_tire",      # 7
        "rubber_hose",      # 8
        "foam_dark",        # 9
        "caution_yellow",   # 10
        "jlg_orange",       # 11
        "genie_blue",       # 12
        "safety_red",       # 13
        "hazard_stripes",   # 14
        "safety_sign",      # 15
        "wll_plate",        # 16
        "hmi_screen",       # 17
        "led_amber",        # 18
    ]
    mat_list = [lib[k] for k in ordered_keys]
    idx_map = {k: i for i, k in enumerate(ordered_keys)}
    return mat_list, idx_map


def _add_curved_c_channel_arc(
    bm: bmesh.types.BMesh,
    side_x: float,
    r_inner: float,
    r_outer: float,
    z_bot: float,
    z_top: float,
    ang_span_deg: float,
    segs: int,
    mat_idx: int,
) -> None:
    """Barre un arco C continuo con ingletes exactos y chaflán integrado en sección."""
    ch = 0.008
    # Sección cerrada de 8 puntos en coordenadas (r, z) con esquinas biseladas
    prof_rz = [
        (r_inner + ch, z_bot),
        (r_outer - ch, z_bot),
        (r_outer,      z_bot + ch),
        (r_outer,      z_top - ch),
        (r_outer - ch, z_top),
        (r_inner + ch, z_top),
        (r_inner,      z_top - ch),
        (r_inner,      z_bot + ch),
    ]
    n_prof = len(prof_rz)
    rings: List[List[bmesh.types.BMVert]] = []
    for k in range(segs + 1):
        ang = math.radians(-ang_span_deg + (2.0 * ang_span_deg * k) / segs)
        ca, sa = math.cos(ang), math.sin(ang)
        ring = []
        for r_val, z_val in prof_rz:
            px = side_x * r_val * ca
            py = r_val * sa
            ring.append(bm.verts.new((px, py, z_val)))
        rings.append(ring)

    faces: List[bmesh.types.BMFace] = []
    faces.append(bm.faces.new(list(reversed(rings[0]))))
    faces.append(bm.faces.new(rings[-1]))
    for k in range(segs):
        ra = rings[k]
        rb = rings[k + 1]
        for i in range(n_prof):
            ni = (i + 1) % n_prof
            faces.append(bm.faces.new((ra[i], ra[ni], rb[ni], rb[i])))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True


def _build_chassis_bumpers(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    bm = bmesh.new()
    is_cin = detail == "CINEMA"
    bseg = 2 if is_cin else 1

    # Largueros longitudinales RHS (Z = 0.44..0.60 m, dejando pasos libres para ruedas en Y ∈ [±0.44, ±0.74])
    for ly in (-0.79, -0.37, 0.37, 0.79):
        geo.add_structural_beam(
            bm, (-1.34, ly, 0.52), (1.34, ly, 0.52),
            profile="RHS", height=0.16, width=0.10, web_t=0.012,
            bevel_width=0.004 if is_cin else 0.002, mat_idx=m["spacex_slate"],
        )

    # Travesaños transversales RHS (evitan X = ±0.86 donde giran las ruedas ±45°)
    for tx in (-1.28, -0.45, 0.0, 0.45, 1.28):
        geo.add_structural_beam(
            bm, (tx, -0.82, 0.52), (tx, 0.82, 0.52),
            profile="RHS", height=0.16, width=0.11, web_t=0.012,
            bevel_width=0.004 if is_cin else 0.002, mat_idx=m["structural_steel"],
        )

    # Cubierta superior mecanizada (Z = 0.59..0.63 m) + carriles guía en C para tijera
    geo.add_beveled_box(
        bm, (0.0, 0.0, 0.61), (2.48, 1.56, 0.04),
        bevel_width=0.006, bevel_segments=bseg, mat_idx=m["spacex_slate"],
    )
    for ty in (-0.36, 0.36):
        geo.add_structural_beam(
            bm, (-0.74, ty, 0.66), (0.74, ty, 0.66),
            profile="C", height=0.08, width=0.06, web_t=0.008, flange_t=0.010,
            roll_deg=90.0, bevel_width=0.002, mat_idx=m["cast_iron"],
        )

    # Casquillos superiores fijos de apoyo rey sobre cubierta (sobre ruedas en Z = 0.43..0.58 m)
    for kx in (-0.86, 0.86):
        for ky in (-0.61, 0.61):
            geo.add_cylinder_between(
                bm, (kx, ky, 0.435), (kx, ky, 0.59),
                r0=0.065, segs=12, bevel_caps=0.004, mat_idx=m["cast_iron"],
            )

    # Ejes transversales de dirección y tirantes fijos en Root (libres de horquillas en Y ∈ [-0.38, +0.38])
    for ax in (-0.86, 0.86):
        geo.add_cylinder_between(
            bm, (ax - 0.11, -0.38, 0.24), (ax - 0.11, 0.38, 0.24),
            r0=0.020, segs=10, mat_idx=m["galvanized"],
        )
        geo.add_hydraulic_cylinder(
            bm, (ax + 0.09, -0.37, 0.25), (ax + 0.09, 0.37, 0.25),
            bore_radius=0.032, rod_radius=0.018, barrel_ratio=0.55,
            add_ports=True, add_clevis=True, segs=12 if is_cin else 8,
            mat_barrel_idx=m["spacex_slate"], mat_rod_idx=m["chrome_rod"],
            mat_collar_idx=m["cast_iron"], mat_brass_idx=m["brass"],
        )

    # Paragolpes extremos biselados con franjas de seguridad exactamente hasta X = ±1.40 m (Z = 0.42..0.61)
    for sx in (-1.0, 1.0):
        geo.add_beveled_box(
            bm, (sx * 1.37, 0.0, 0.515), (0.06, 1.72, 0.19),
            bevel_width=0.008, bevel_segments=bseg, mat_idx=m["hazard_stripes"],
        )
    # Defensas laterales y túneles para horquillas de carretilla hasta Y = ±0.90 m
    for sy in (-1.0, 1.0):
        geo.add_beveled_box(
            bm, (0.0, sy * 0.870, 0.515), (2.68, 0.044, 0.18),
            bevel_width=0.005, bevel_segments=bseg, mat_idx=m["spacex_slate"],
        )
        for fx in (-0.28, 0.28):
            geo.add_beveled_box(
                bm, (fx, sy * 0.892, 0.510), (0.24, 0.012, 0.12),
                bevel_width=0.003, bevel_segments=1, mat_idx=m["hazard_stripes"],
            )
            geo.add_beveled_box(
                bm, (fx, sy * 0.897, 0.510), (0.18, 0.006, 0.075),
                bevel_width=0.001, bevel_segments=1, mat_idx=m["cast_iron"],
            )

    # 4 cáncamos de trincaje e izado en esquinas
    for cx in (-1.28, 1.28):
        for cy in (-0.84, 0.84):
            geo.add_beveled_box(
                bm, (cx, cy, 0.57), (0.08, 0.04, 0.09),
                bevel_width=0.004, bevel_segments=1, mat_idx=m["caution_yellow"],
            )
            geo.add_cylinder_between(
                bm, (cx, cy - 0.03, 0.59), (cx, cy + 0.03, 0.59),
                r0=0.020, segs=10, mat_idx=m["galvanized"],
            )

    # Placas WLL y advertencia en ambos costados con marco metálico biselado y remaches
    for sy in (-1.0, 1.0):
        for px, pw, ph, mat_k in ((0.64, 0.26, 0.12, "wll_plate"), (-0.62, 0.24, 0.12, "safety_sign")):
            # Marco biselado metálico (galvanizado)
            geo.add_beveled_box(
                bm, (px, sy * 0.894, 0.515), (pw + 0.024, 0.006, ph + 0.022),
                bevel_width=0.002, bevel_segments=1, mat_idx=m["galvanized"],
            )
            # Placa gráfica ligeramente adelantada (sin Z-fighting)
            geo.add_beveled_box(
                bm, (px, sy * 0.897, 0.515), (pw, 0.004, ph),
                bevel_width=0.001, bevel_segments=1, mat_idx=m[mat_k],
            )
            if is_cin:
                for rx in (px - 0.5 * pw - 0.004, px + 0.5 * pw + 0.004):
                    for rz in (0.515 - 0.5 * ph - 0.003, 0.515 + 0.5 * ph + 0.003):
                        geo.add_cylinder_between(
                            bm, (rx, sy * 0.896, rz), (rx, sy * 0.899, rz),
                            r0=0.0045, segs=6, mat_idx=m["chrome_rod"],
                        )

    if is_cin:
        for bx in (-1.10, -0.55, 0.0, 0.55, 1.10):
            for by in (-0.76, 0.76):
                geo.add_hex_bolt(
                    bm, (bx, by, 0.63), normal=(0, 0, 1),
                    bolt_radius=0.012, head_height=0.012, mat_idx=m["galvanized"],
                )

    obj = geo.finish_bmesh_to_object(
        "MCH_23_Box_Chassis_Forklift_Bumpers", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, "Root")
    return obj


def _build_outriggers_4x(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    bm = bmesh.new()
    is_cin = detail == "CINEMA"
    bseg = 2 if is_cin else 1

    # 4 estabilizadores hidráulicos integrados en esquinas (X = ±1.22, Y = ±0.75, libres de ruedas ±45°)
    for ox in (-1.22, 1.22):
        for oy in (-0.75, 0.75):
            geo.add_beveled_box(
                bm, (ox, oy, 0.51), (0.16, 0.20, 0.20),
                bevel_width=0.006, bevel_segments=bseg, mat_idx=m["caution_yellow"],
            )
            geo.add_hydraulic_cylinder(
                bm, (ox, oy, 0.62), (ox, oy, 0.045),
                bore_radius=0.052, rod_radius=0.034, barrel_ratio=0.52,
                add_ports=True, add_clevis=False, segs=14 if is_cin else 10,
                mat_barrel_idx=m["caution_yellow"], mat_rod_idx=m["chrome_rod"],
                mat_collar_idx=m["cast_iron"], mat_brass_idx=m["brass"],
            )
            geo.add_cylinder_between(
                bm, (ox, oy, 0.00), (ox, oy, 0.045),
                r0=0.095, r1=0.080, segs=14 if is_cin else 8, bevel_caps=0.005, mat_idx=m["cast_iron"],
            )
            sgn_y = 1.0 if oy > 0 else -1.0
            geo.add_catenary_hose(
                bm, (ox * 0.88, oy - sgn_y * 0.10, 0.56), (ox, oy - sgn_y * 0.06, 0.58),
                sag=0.03, radius=0.011, segs_length=8 if is_cin else 6, segs_radial=8,
                add_fittings=True, mat_hose_idx=m["rubber_hose"], mat_fitting_idx=m["brass"],
            )

    obj = geo.finish_bmesh_to_object(
        "MCH_23_Outrigger_Stabilizers_4x", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, "Root")
    return obj


def _build_steerable_wheels_4x(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    is_cin = detail == "CINEMA"
    w_segs = 22 if is_cin else 14
    lugs = 16 if is_cin else 10

    wheel_specs = [
        ("Steer_RL", -0.86, -0.61),
        ("Steer_RR", -0.86,  0.61),
        ("Steer_FL",  0.86, -0.61),
        ("Steer_FR",  0.86,  0.61),
    ]
    bm_comb = bmesh.new()
    groups: Dict[str, List[Tuple[int, float]]] = {}
    tmp_objs: List[bpy.types.Object] = []
    v_cursor = 0

    for bname, wx, wy in wheel_specs:
        bm = bmesh.new()
        # Rueda con diámetro reducido (r=0.195 m) centrada en Z=0.1955 m; libre de chasis (Z>=0.435) y outriggers (X>=1.125) en ±45°
        geo.add_wheel_tire_assembly(
            bm, (wx, wy, 0.1955), axis=(0.0, 1.0, 0.0),
            outer_radius=0.195, width=0.16, rim_radius_ratio=0.56,
            tread_lugs=lugs, segs=w_segs,
            mat_tire_idx=m["rubber_tire"], mat_rim_idx=m["jlg_orange"], mat_bolt_idx=m["galvanized"],
        )
        # Horquilla giratoria bajo cubierta (Z_max = 0.425 m < 0.435 m)
        geo.add_beveled_box(
            bm, (wx, wy, 0.395), (0.21, 0.21, 0.045),
            bevel_width=0.005, bevel_segments=1, mat_idx=m["cast_iron"],
        )
        for sy in (-0.095, 0.095):
            geo.add_beveled_box(
                bm, (wx, wy + sy, 0.285), (0.14, 0.022, 0.20),
                bevel_width=0.004, bevel_segments=1, mat_idx=m["cast_iron"],
            )
        geo.add_cylinder_between(
            bm, (wx, wy, 0.415), (wx, wy, 0.432),
            r0=0.048, segs=12, bevel_caps=0.003, mat_idx=m["chrome_rod"],
        )
        tobj = geo.finish_bmesh_to_object(
            f"_tmp_{bname}", bm, mats, coll, parent=arm_obj,
            bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
        )
        tmp_objs.append(tobj)
        bm_comb.from_mesh(tobj.data)
        bm_comb.verts.ensure_lookup_table()
        new_count = len(bm_comb.verts)
        groups[bname] = [(i, 1.0) for i in range(v_cursor, new_count)]
        v_cursor = new_count

    main_obj = tmp_objs[0]
    main_obj.name = "MCH_23_Steerable_Caster_Wheels_4x"
    main_obj.data.name = "MCH_23_Steerable_Caster_Wheels_4x"
    bm_comb.to_mesh(main_obj.data)
    main_obj.data.update()
    bm_comb.free()
    for tobj in tmp_objs[1:]:
        bpy.data.objects.remove(tobj, do_unlink=True)

    _bind_mesh_weighted(main_obj, arm_obj, groups)
    return main_obj


def _build_hpu_console_pendant(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    bm = bmesh.new()
    is_cin = detail == "CINEMA"
    bseg = 2 if is_cin else 1

    # Central Hidráulica HPU 210 bar compacta en extremo trasero (-X = -1.30..-0.76 m, Z_max <= 1.14 m)
    geo.add_beveled_box(
        bm, (-1.04, -0.22, 0.82), (0.48, 0.56, 0.38),
        bevel_width=0.010, bevel_segments=bseg, mat_idx=m["spacex_slate"],
    )
    geo.add_cylinder_between(
        bm, (-1.24, 0.28, 0.80), (-0.82, 0.28, 0.80),
        r0=0.15, segs=18 if is_cin else 12, bevel_caps=0.008, mat_idx=m["genie_blue"],
    )
    geo.add_cylinder_between(
        bm, (-0.82, 0.28, 0.80), (-0.70, 0.28, 0.80),
        r0=0.105, segs=14 if is_cin else 10, bevel_caps=0.005, mat_idx=m["cast_iron"],
    )
    if is_cin:
        for fx in (-1.18, -1.10, -1.02, -0.94, -0.86):
            geo.add_cylinder_between(
                bm, (fx, 0.28, 0.80), (fx + 0.02, 0.28, 0.80),
                r0=0.162, segs=16, mat_idx=m["genie_blue"],
            )

    geo.add_beveled_box(
        bm, (-0.79, -0.22, 0.90), (0.14, 0.44, 0.18),
        bevel_width=0.005, bevel_segments=1, mat_idx=m["galvanized"],
    )
    for vy in (-0.36, -0.26, -0.16, -0.06):
        geo.add_beveled_box(
            bm, (-0.72, vy, 0.95), (0.07, 0.055, 0.08),
            bevel_width=0.003, bevel_segments=1, mat_idx=m["cast_iron"],
        )
        geo.add_cylinder_between(
            bm, (-0.79, vy, 0.99), (-0.79, vy, 1.05),
            r0=0.024, segs=10, mat_idx=m["brass"],
        )

    geo.add_cylinder_between(
        bm, (-1.04, -0.22, 1.01), (-1.04, -0.22, 1.06),
        r0=0.042, segs=12, bevel_caps=0.004, mat_idx=m["brass"],
    )
    geo.add_beveled_box(
        bm, (-1.04, -0.505, 0.82), (0.05, 0.015, 0.20),
        bevel_width=0.002, bevel_segments=1, mat_idx=m["led_amber"],
    )

    # Consola HMI lateral (+Y = +0.70 m, Z_max = 1.09 m -> libre de alabeo ±15°)
    geo.add_beveled_box(
        bm, (-0.98, 0.70, 0.84), (0.36, 0.24, 0.50),
        bevel_width=0.008, bevel_segments=bseg, mat_idx=m["spacex_slate"],
    )
    geo.add_beveled_box(
        bm, (-0.98, 0.822, 0.93), (0.24, 0.015, 0.18),
        bevel_width=0.002, bevel_segments=1, mat_idx=m["hmi_screen"],
    )
    geo.add_cylinder_between(
        bm, (-0.86, 0.82, 0.78), (-0.86, 0.86, 0.78),
        r0=0.028, segs=10, mat_idx=m["caution_yellow"],
    )
    geo.add_cylinder_between(
        bm, (-0.86, 0.86, 0.78), (-0.86, 0.885, 0.78),
        r0=0.026, segs=10, bevel_caps=0.003, mat_idx=m["safety_red"],
    )

    # Mando colgante manual y cable flexible en catenaria
    geo.add_beveled_box(
        bm, (-1.22, 0.76, 0.90), (0.10, 0.07, 0.20),
        bevel_width=0.006, bevel_segments=1, mat_idx=m["caution_yellow"],
    )
    geo.add_catenary_hose(
        bm, (-1.14, 0.72, 1.03), (-1.22, 0.76, 1.00),
        sag=0.20, radius=0.010, segs_length=12 if is_cin else 8, segs_radial=8,
        add_fittings=True, mat_hose_idx=m["rubber_hose"], mat_fitting_idx=m["cast_iron"],
    )

    obj = geo.finish_bmesh_to_object(
        "MCH_23_HPU_Console_Pendant", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.6,
    )
    _bind_mesh_to_bone(obj, arm_obj, "Root")
    return obj


def _build_pantograph_scissor_column(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    is_cin = detail == "CINEMA"
    stage_bones = ["Root", "Scissor_Stage_1", "Scissor_Stage_2", "CTRL_Lift_Scissor_Z"]
    z_levels = [0.66, 0.81, 0.96, 1.11]
    arm_span_x = 0.47

    bm_comb = bmesh.new()
    weights: Dict[str, List[Tuple[int, float]]] = {b: [] for b in stage_bones}
    tmp_objs: List[bpy.types.Object] = []
    v_cursor = 0

    def _append_part(bm_part: bmesh.types.BMesh, tag: str, assign_fn) -> None:
        nonlocal v_cursor
        tobj = geo.finish_bmesh_to_object(
            f"_tmp_sc_{tag}", bm_part, mats, coll, parent=arm_obj,
            bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
        )
        tmp_objs.append(tobj)
        bm_comb.from_mesh(tobj.data)
        bm_comb.verts.ensure_lookup_table()
        new_count = len(bm_comb.verts)
        for v_idx in range(v_cursor, new_count):
            co = bm_comb.verts[v_idx].co
            for bname, w in assign_fn(co):
                weights[bname].append((v_idx, w))
        v_cursor = new_count

    # 1) 3 etapas de tijera pantógrafo (brazos articulados por extremos entre etapa s y s+1)
    for stage in range(3):
        z0 = z_levels[stage]
        z1 = z_levels[stage + 1]
        zm = 0.5 * (z0 + z1)
        b_lo = stage_bones[stage]
        b_hi = stage_bones[stage + 1]

        # Brazos cruzados (vértices inferiores -> b_lo, superiores -> b_hi)
        bm_arms = bmesh.new()
        for sy in (-0.36, 0.36):
            geo.add_structural_beam(
                bm_arms, (-arm_span_x, sy + 0.032, z0), (arm_span_x, sy + 0.032, z1),
                profile="RHS", height=0.068, width=0.042, web_t=0.007,
                bevel_width=0.002 if is_cin else 0.0, mat_idx=m["caution_yellow"],
            )
            geo.add_structural_beam(
                bm_arms, (arm_span_x, sy - 0.032, z0), (-arm_span_x, sy - 0.032, z1),
                profile="RHS", height=0.068, width=0.042, web_t=0.007,
                bevel_width=0.002 if is_cin else 0.0, mat_idx=m["caution_yellow"],
            )
        _append_part(
            bm_arms, f"arms_{stage}",
            lambda co, _zm=zm, _lo=b_lo, _hi=b_hi: [(_lo, 1.0)] if co.z < _zm else [(_hi, 1.0)],
        )

        # Bulones centrales de tijera (50% b_lo + 50% b_hi para permanecer exactos en el cruce X)
        bm_pins = bmesh.new()
        for sy in (-0.36, 0.36):
            geo.add_cylinder_between(
                bm_pins, (0.0, sy - 0.065, zm), (0.0, sy + 0.065, zm),
                r0=0.024, segs=12 if is_cin else 8, bevel_caps=0.003, mat_idx=m["chrome_rod"],
            )
        _append_part(
            bm_pins, f"pins_{stage}",
            lambda _co, _lo=b_lo, _hi=b_hi: [(_lo, 0.5), (_hi, 0.5)],
        )

        # Travesaños nodales y rodillos en nivel z0 ligados a b_lo
        bm_nodes = bmesh.new()
        for px in (-arm_span_x, arm_span_x):
            geo.add_cylinder_between(
                bm_nodes, (px, -0.43, z0), (px, 0.43, z0),
                r0=0.025, segs=12 if is_cin else 8, bevel_caps=0.003, mat_idx=m["structural_steel"],
            )
            for sy in (-0.36, 0.36):
                geo.add_cylinder_between(
                    bm_nodes, (px, sy - 0.032, z0), (px, sy + 0.032, z0),
                    r0=0.036, segs=12 if is_cin else 8, bevel_caps=0.003, mat_idx=m["cast_iron"],
                )
        _append_part(bm_nodes, f"nodes_{stage}", lambda _co, _lo=b_lo: [(_lo, 1.0)])

    # Travesaño nodal superior (z = 1.14 m) ligado a CTRL_Lift_Scissor_Z
    bm_top_n = bmesh.new()
    for px in (-arm_span_x, arm_span_x):
        geo.add_cylinder_between(
            bm_top_n, (px, -0.43, z_levels[-1]), (px, 0.43, z_levels[-1]),
            r0=0.025, segs=12 if is_cin else 8, bevel_caps=0.003, mat_idx=m["structural_steel"],
        )
    _append_part(bm_top_n, "nodes_top", lambda _co: [("CTRL_Lift_Scissor_Z", 1.0)])

    # 2) Cilindro hidráulico telescópico central de 7 tramos rígidos imbricados (solape >= 8 cm a +3.60 m)
    # Pesos fraccionarios: 0/6, 1/6, 2/6, 3/6, 4/6, 5/6, 6/6 mediante Root, Stage_1, Stage_2, CTRL_Lift_Scissor_Z
    tele_specs = [
        (0.44, 1.11, 0.130, m["caution_yellow"], [("Root", 1.0)], True),
        (0.45, 1.12, 0.114, m["structural_steel"], [("Root", 0.5), ("Scissor_Stage_1", 0.5)], False),
        (0.46, 1.13, 0.098, m["chrome_rod"], [("Scissor_Stage_1", 1.0)], False),
        (0.47, 1.135, 0.084, m["structural_steel"], [("Scissor_Stage_1", 0.5), ("Scissor_Stage_2", 0.5)], False),
        (0.48, 1.140, 0.070, m["chrome_rod"], [("Scissor_Stage_2", 1.0)], False),
        (0.49, 1.145, 0.056, m["structural_steel"], [("Scissor_Stage_2", 0.5), ("CTRL_Lift_Scissor_Z", 0.5)], False),
        (0.50, 1.150, 0.042, m["chrome_rod"], [("CTRL_Lift_Scissor_Z", 1.0)], False),
    ]
    for idx_t, (zt0, zt1, rad, mat_id, w_list, is_base) in enumerate(tele_specs):
        bm_t = bmesh.new()
        geo.add_cylinder_between(
            bm_t, (0.0, 0.0, zt0), (0.0, 0.0, zt1),
            r0=rad, segs=18 if is_cin else 12, bevel_caps=0.004, mat_idx=mat_id,
        )
        # Collarín superior prensaestopas
        geo.add_cylinder_between(
            bm_t, (0.0, 0.0, zt1 - 0.035), (0.0, 0.0, zt1 + 0.005),
            r0=rad * 1.08, segs=18 if is_cin else 12, bevel_caps=0.003, mat_idx=m["cast_iron"],
        )
        if is_base:
            for py in (-1.0, 1.0):
                geo.add_cylinder_between(
                    bm_t, (0.0, py * rad * 0.9, 0.58), (0.0, py * (rad + 0.025), 0.58),
                    r0=0.016, segs=6, mat_idx=m["brass"],
                )
        _append_part(bm_t, f"tele_{idx_t}", lambda _co, _wl=w_list: _wl)

    # 3) Dos cilindros auxiliares laterales telescópicos (base en Root, collar medio Stage_1/2, vástago CTRL_Lift_Scissor_Z)
    for sy in (-0.21, 0.21):
        aux_specs = [
            ((-0.24, sy, 0.62), (0.16, sy, 0.99), 0.044, m["structural_steel"], [("Root", 1.0)]),
            ((-0.12, sy, 0.72), (0.24, sy, 1.06), 0.032, m["chrome_rod"], [("Scissor_Stage_1", 0.5), ("Scissor_Stage_2", 0.5)]),
            ((0.00, sy, 0.82), (0.30, sy, 1.12), 0.022, m["chrome_rod"], [("CTRL_Lift_Scissor_Z", 1.0)]),
        ]
        for a_idx, (ap0, ap1, arad, amat, awl) in enumerate(aux_specs):
            bm_a = bmesh.new()
            geo.add_cylinder_between(
                bm_a, ap0, ap1, r0=arad, segs=12 if is_cin else 8, bevel_caps=0.003, mat_idx=amat,
            )
            _append_part(bm_a, f"aux_{sy}_{a_idx}", lambda _co, _wl=awl: _wl)

    main_obj = tmp_objs[0]
    main_obj.name = "MCH_23_Pantograph_Scissor_Column"
    main_obj.data.name = "MCH_23_Pantograph_Scissor_Column"
    bm_comb.to_mesh(main_obj.data)
    main_obj.data.update()
    bm_comb.free()
    for tobj in tmp_objs[1:]:
        bpy.data.objects.remove(tobj, do_unlink=True)

    _bind_mesh_weighted(main_obj, arm_obj, weights)
    return main_obj


def _build_catenary_hydraulic_hoses(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    is_cin = detail == "CINEMA"
    slen = 20 if is_cin else 12
    srad = 10 if is_cin else 6

    x_hpu = -0.705
    x_man = -0.10
    hose_routes = [
        ((x_hpu, -0.455, 0.88), (x_man,        -0.495, 1.175), 0.16, 0.017),
        ((x_hpu, -0.455, 0.93), (x_man + 0.06, -0.495, 1.175), 0.20, 0.017),
        ((x_hpu, -0.495, 0.88), (x_man + 0.02, -0.460, 1.170), 0.14, 0.015),
        ((x_hpu, -0.495, 0.93), (x_man + 0.08, -0.460, 1.170), 0.18, 0.015),
    ]

    stage_bones = ["Root", "Scissor_Stage_1", "Scissor_Stage_2", "CTRL_Lift_Scissor_Z"]
    weights: Dict[str, List[Tuple[int, float]]] = {b: [] for b in stage_bones}
    bm_comb = bmesh.new()
    tmp_objs: List[bpy.types.Object] = []
    v_cursor = 0

    def _append_hose_part(bm_part: bmesh.types.BMesh, tag: str, assign_fn) -> None:
        nonlocal v_cursor
        tobj = geo.finish_bmesh_to_object(
            f"_tmp_hs_{tag}", bm_part, mats, coll, parent=arm_obj,
            bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
        )
        tmp_objs.append(tobj)
        bm_comb.from_mesh(tobj.data)
        bm_comb.verts.ensure_lookup_table()
        new_count = len(bm_comb.verts)
        for v_idx in range(v_cursor, new_count):
            co = bm_comb.verts[v_idx].co
            for bname, w in assign_fn(co):
                weights[bname].append((v_idx, w))
        v_cursor = new_count

    # 1) Tubos flexibles de manguera (sin racores) ponderados suavemente entre Root y CTRL_Lift_Scissor_Z
    bm_tubes = bmesh.new()
    for p0, p1, sag, rad in hose_routes:
        geo.add_catenary_hose(
            bm_tubes, p0, p1, sag=sag, radius=rad,
            segs_length=slen, segs_radial=srad, add_fittings=False,
            mat_hose_idx=m["rubber_hose"], mat_fitting_idx=m["brass"],
        )
    x_lo_pin = x_hpu + 0.075
    x_hi_pin = x_man - 0.018
    span_x = max(1e-4, x_hi_pin - x_lo_pin)

    def _hose_weights(co: Vector) -> List[Tuple[str, float]]:
        t = max(0.0, min(1.0, (co.x - x_lo_pin) / span_x))
        if t <= 0.0:
            return [("Root", 1.0)]
        if t >= 1.0:
            return [("CTRL_Lift_Scissor_Z", 1.0)]
        seg_f = t * 3.0
        idx0 = min(2, int(math.floor(seg_f)))
        frac = seg_f - idx0
        return [(stage_bones[idx0], 1.0 - frac), (stage_bones[idx0 + 1], frac)]

    _append_hose_part(bm_tubes, "tubes", _hose_weights)

    # 2) Racores hexagonales SAE inferiores rígidos en Root + superiores rígidos en CTRL_Lift_Scissor_Z
    bm_fit_lo = bmesh.new()
    bm_fit_hi = bmesh.new()
    for p0, p1, sag, rad in hose_routes:
        v0 = Vector(p0)
        v1 = Vector(p1)
        fl = min(0.055, (v1 - v0).length * 0.25)
        fr = rad * 1.45
        p_a = v0.lerp(v1, 1.0 / slen)
        p_a.z -= sag * 4.0 * (1.0 / slen) * (1.0 - 1.0 / slen)
        t_a = (p_a - v0).normalized()
        geo.add_cylinder_between(
            bm_fit_lo, v0, v0 + t_a * fl,
            r0=fr, segs=6, bevel_caps=fr * 0.12, mat_idx=m["brass"],
        )
        t_last = (slen - 1.0) / slen
        p_b = v0.lerp(v1, t_last)
        p_b.z -= sag * 4.0 * t_last * (1.0 - t_last)
        t_b = (v1 - p_b).normalized()
        geo.add_cylinder_between(
            bm_fit_hi, v1, v1 - t_b * fl,
            r0=fr, segs=6, bevel_caps=fr * 0.12, mat_idx=m["brass"],
        )
    _append_hose_part(bm_fit_lo, "fit_lo", lambda _co: [("Root", 1.0)])
    _append_hose_part(bm_fit_hi, "fit_hi", lambda _co: [("CTRL_Lift_Scissor_Z", 1.0)])

    # 3) Colector hidráulico galvanizado superior rígido 100% en CTRL_Lift_Scissor_Z (sin cizallamiento)
    bm_man = bmesh.new()
    geo.add_beveled_box(
        bm_man, (x_man + 0.02, -0.48, 1.165), (0.24, 0.08, 0.07),
        bevel_width=0.004, bevel_segments=1, mat_idx=m["galvanized"],
    )
    _append_hose_part(bm_man, "manifold", lambda _co: [("CTRL_Lift_Scissor_Z", 1.0)])

    main_obj = tmp_objs[0]
    main_obj.name = "MCH_23_Catenary_Hydraulic_Hoses"
    main_obj.data.name = "MCH_23_Catenary_Hydraulic_Hoses"
    bm_comb.to_mesh(main_obj.data)
    main_obj.data.update()
    bm_comb.free()
    for tobj in tmp_objs[1:]:
        bpy.data.objects.remove(tobj, do_unlink=True)

    _bind_mesh_weighted(main_obj, arm_obj, weights)
    return main_obj


def _build_gimbal_pitch_frame(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    is_cin = detail == "CINEMA"
    bseg = 2 if is_cin else 1

    # Parte 1: Plataforma superior de tijera (X <= 0.50 m) y muñones elevados en X = +0.62, Z = 1.40 m (CTRL_Lift_Scissor_Z)
    bm_fix = bmesh.new()
    geo.add_beveled_box(
        bm_fix, (-0.12, 0.0, 1.185), (1.24, 1.06, 0.040),
        bevel_width=0.008, bevel_segments=bseg, mat_idx=m["spacex_slate"],
    )
    for sy in (-0.50, 0.50):
        sgn_y = 1.0 if sy > 0 else -1.0
        # Poste vertical sobre cubierta (X <= 0.50 m) + brazo volado superior para muñón (X = 0.62, Z = 1.40)
        geo.add_beveled_box(
            bm_fix, (0.44, sy, 1.275), (0.12, 0.072, 0.14),
            bevel_width=0.004, bevel_segments=1, mat_idx=m["structural_steel"],
        )
        geo.add_beveled_box(
            bm_fix, (0.55, sy, 1.395), (0.24, 0.072, 0.090),
            bevel_width=0.005, bevel_segments=1, mat_idx=m["structural_steel"],
        )
        geo.add_cylinder_between(
            bm_fix, (0.62, sy - sgn_y * 0.036, 1.40), (0.62, sy + sgn_y * 0.055, 1.40),
            r0=0.036, segs=14 if is_cin else 10, bevel_caps=0.004, mat_idx=m["chrome_rod"],
        )
        # Camisa base de cilindro de basculación anclada a plataforma
        geo.add_hydraulic_cylinder(
            bm_fix, (-0.42, sy * 0.72, 1.23), (0.12, sy * 0.72, 1.23),
            bore_radius=0.026, rod_radius=0.015, barrel_ratio=0.72,
            add_ports=True, add_clevis=True, segs=12 if is_cin else 8,
            mat_barrel_idx=m["caution_yellow"], mat_rod_idx=m["chrome_rod"],
            mat_collar_idx=m["cast_iron"], mat_brass_idx=m["brass"],
        )
    obj_fix = geo.finish_bmesh_to_object(
        "MCH_23_Gimbal_Pitch_Frame", bm_fix, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )
    n_fix = len(obj_fix.data.vertices)

    # Parte 2: Subbastidor basculante de asiento gimbal elevado (Z = 1.315 m, libre de plataforma a -4° y de cuna a ±15°)
    bm_tilt = bmesh.new()
    geo.add_beveled_box(
        bm_tilt, (0.04, 0.0, 1.315), (1.00, 0.52, 0.030),
        bevel_width=0.006, bevel_segments=bseg, mat_idx=m["structural_steel"],
    )
    geo.add_beveled_box(
        bm_tilt, (0.57, 0.0, 1.315), (0.10, 0.90, 0.030),
        bevel_width=0.004, bevel_segments=1, mat_idx=m["structural_steel"],
    )
    for sy in (-0.440, 0.440):
        geo.add_beveled_box(
            bm_tilt, (0.58, sy, 1.368), (0.14, 0.036, 0.120),
            bevel_width=0.004, bevel_segments=1, mat_idx=m["spacex_slate"],
        )
    geo.add_cylinder_between(
        bm_tilt, (0.0, 0.0, 1.330), (0.0, 0.0, 1.425),
        r0=0.18, r1=0.065, segs=24 if is_cin else 14, bevel_caps=0.004, mat_idx=m["spacex_slate"],
    )
    obj_tilt = geo.finish_bmesh_to_object(
        "_tmp_gimbal_tilt", bm_tilt, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )

    bm_comb = bmesh.new()
    bm_comb.from_mesh(obj_fix.data)
    bm_comb.from_mesh(obj_tilt.data)
    n_tot = len(bm_comb.verts)
    bm_comb.to_mesh(obj_fix.data)
    obj_fix.data.update()
    bm_comb.free()
    bpy.data.objects.remove(obj_tilt, do_unlink=True)

    _bind_mesh_weighted(
        obj_fix, arm_obj,
        {
            "CTRL_Lift_Scissor_Z": [(i, 1.0) for i in range(0, n_fix)],
            "CTRL_Cradle_TiltPitch": [(i, 1.0) for i in range(n_fix, n_tot)],
        },
    )
    return obj_fix


def _build_raptor_cradle_arch(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    bm = bmesh.new()
    is_cin = detail == "CINEMA"
    bseg = 2 if is_cin else 1
    arc_segs = 36 if is_cin else 18

    # Mesa giratoria de alabeo (Z = 1.448..1.475 m, libre de pedestal cónico en alabeo ±15°)
    geo.add_cylinder_between(
        bm, (0.0, 0.0, 1.448), (0.0, 0.0, 1.475),
        r0=0.46, segs=24 if is_cin else 14, bevel_caps=0.005, mat_idx=m["cast_iron"],
    )

    # Vigas espina (hasta X = -1.26..+1.16 m) y travesaños bajo plano de apoyo de campana (Z <= 1.530 m)
    for sy in (-0.36, 0.36):
        geo.add_structural_beam(
            bm, (-1.26, sy, 1.495), (1.16, sy, 1.495),
            profile="I", height=0.070, width=0.09, web_t=0.010, flange_t=0.012,
            bevel_width=0.002, mat_idx=m["spacex_slate"],
        )
    for sx in (-0.82, 0.82):
        geo.add_structural_beam(
            bm, (sx, -0.82, 1.495), (sx, 0.82, 1.495),
            profile="RHS", height=0.070, width=0.08, web_t=0.008,
            bevel_width=0.002, mat_idx=m["structural_steel"],
        )

    # Doble cuna curva suave con ingletes exactos (R_in = 1.215 m > 1.2061 m labio RVac; R_out = 1.310 m)
    r_in = 1.215
    r_out = 1.310
    ang_span = 41.0
    for side_x in (-1.0, 1.0):
        _add_curved_c_channel_arc(
            bm, side_x=side_x, r_inner=r_in, r_outer=r_out,
            z_bot=1.51, z_top=1.615, ang_span_deg=ang_span,
            segs=arc_segs, mat_idx=m["spacex_white"],
        )
        # Bridas extremas mecanizadas en ±41° desplazadas +15 mm hacia afuera (R_in >= 1.220 m >= 1.215 m)
        r_flange_c = 0.5 * (r_in + r_out) + 0.015
        for end_deg in (-ang_span, ang_span):
            ea = math.radians(end_deg)
            ex = side_x * r_flange_c * math.cos(ea)
            ey = r_flange_c * math.sin(ea)
            yaw = math.atan2(ey, ex)
            geo.add_beveled_box(
                bm, (ex, ey, 1.562), (0.115, 0.024, 0.12),
                rot_euler=(0.0, 0.0, yaw), bevel_width=0.003, bevel_segments=1, mat_idx=m["structural_steel"],
            )
        # 5 cartelas radiales exteriores de rigidez
        for rib_deg in (-30.0, -15.0, 0.0, 15.0, 30.0):
            ra = math.radians(rib_deg)
            rx = side_x * (r_out + 0.022) * math.cos(ra)
            ry = (r_out + 0.022) * math.sin(ra)
            yaw = ra if side_x > 0 else (math.pi - ra)
            geo.add_beveled_box(
                bm, (rx, ry, 1.562), (0.045, 0.018, 0.095),
                rot_euler=(0.0, 0.0, yaw), bevel_width=0.002, bevel_segments=1, mat_idx=m["structural_steel"],
            )
        # Almohadillas de espuma oscura sobre labio cónico (Z = 1.62..1.72 m -> dz = 0.11..0.21 m)
        for pad_deg in (-28.0, 0.0, 28.0):
            pa = math.radians(pad_deg)
            p_x = side_x * 1.205 * math.cos(pa)
            p_y = 1.205 * math.sin(pa)
            yaw = pa if side_x > 0 else (math.pi - pa)
            geo.add_beveled_box(
                bm, (p_x, p_y, 1.67), (0.045, 0.24, 0.10),
                rot_euler=(0.0, 0.0, yaw), bevel_width=0.006, bevel_segments=1, mat_idx=m["foam_dark"],
            )

    # 4 soportes articulados de extensión RVac en extremos de arco (R >= 1.22 m -> 0 solape con campana RVac)
    for sx_sgn in (-1.0, 1.0):
        for sy_sgn in (-1.0, 1.0):
            bx = sx_sgn * 1.05
            by = sy_sgn * 0.80
            # Horquilla base soldada al extremo de arco
            geo.add_beveled_box(
                bm, (bx, by, 1.515), (0.14, 0.075, 0.09),
                bevel_width=0.005, bevel_segments=1, mat_idx=m["structural_steel"],
            )
            # Cartela triangular lateral
            geo.add_beveled_box(
                bm, (bx, by - sy_sgn * 0.032, 1.505), (0.18, 0.020, 0.065),
                bevel_width=0.003, bevel_segments=1, mat_idx=m["spacex_slate"],
            )
            # Brazo basculante naranja biselado (R_in >= 1.23 m)
            geo.add_beveled_box(
                bm, (sx_sgn * 1.13, by, 1.545), (0.20, 0.065, 0.090),
                bevel_width=0.006, bevel_segments=bseg, mat_idx=m["jlg_orange"],
            )
            # Pasador rojo de bloqueo + empuñadura de leva
            geo.add_cylinder_between(
                bm, (sx_sgn * 1.07, by, 1.46), (sx_sgn * 1.07, by, 1.615),
                r0=0.015, segs=10, bevel_caps=0.002, mat_idx=m["safety_red"],
            )
            geo.add_beveled_box(
                bm, (sx_sgn * 1.09, by + sy_sgn * 0.035, 1.61), (0.08, 0.020, 0.024),
                bevel_width=0.003, bevel_segments=1, mat_idx=m["safety_red"],
            )

    # 4 husillos radiales de adaptación Raptor 3 SL retraídos en reposo (R_in >= 1.225 m -> 0 solape con RVac/SL)
    for ang_deg in (34.0, 146.0, 214.0, 326.0):
        ang = math.radians(ang_deg)
        ca, sa = math.cos(ang), math.sin(ang)
        r_mount = 1.255
        px_in, py_in = ca * r_mount, sa * r_mount
        px_out, py_out = ca * (r_mount + 0.13), sa * (r_mount + 0.13)
        geo.add_cylinder_between(
            bm, (px_out, py_out, 1.55), (px_in, py_in, 1.55),
            r0=0.020, segs=10, mat_idx=m["chrome_rod"],
        )
        geo.add_beveled_box(
            bm, (px_in, py_in, 1.55), (0.04, 0.16, 0.10),
            rot_euler=(0.0, 0.0, ang), bevel_width=0.005, bevel_segments=1, mat_idx=m["foam_dark"],
        )

    # Arco portal de retención superior en extremo trasero (X = -1.26 m -> R >= 1.37 m, 0 solape con RVac/SL)
    arch_x = -1.26
    for sy in (-0.56, 0.56):
        sgn_y = 1.0 if sy > 0 else -1.0
        # Base atornillada al bastidor con cartela lateral hacia afuera (libre de campana RVac)
        geo.add_beveled_box(
            bm, (arch_x, sy, 1.495), (0.16, 0.16, 0.03),
            bevel_width=0.004, bevel_segments=1, mat_idx=m["structural_steel"],
        )
        geo.add_structural_beam(
            bm, (arch_x, sy, 1.49), (arch_x, sy, 2.28),
            profile="RHS", height=0.10, width=0.08, web_t=0.008,
            bevel_width=0.003, mat_idx=m["spacex_white"],
        )
        # Tornapunta lateral hacia columna (en Y exterior ±0.74 -> R = 1.46 m)
        geo.add_structural_beam(
            bm, (arch_x, sy + sgn_y * 0.18, 1.49), (arch_x, sy, 1.98),
            profile="RHS", height=0.065, width=0.055, web_t=0.006,
            bevel_width=0.002, mat_idx=m["structural_steel"],
        )
        if is_cin:
            for bx in (-0.05, 0.05):
                for by in (-0.05, 0.05):
                    geo.add_hex_bolt(
                        bm, (arch_x + bx, sy + by, 1.51), normal=(0, 0, 1),
                        bolt_radius=0.008, head_height=0.008, with_washer=True, mat_idx=m["galvanized"],
                    )

    # Conducto de sensor y abrazaderas en poste -Y del arco
    geo.add_cylinder_between(
        bm, (arch_x - 0.05, -0.56, 1.52), (arch_x - 0.05, -0.56, 2.28),
        r0=0.012, segs=8, mat_idx=m["rubber_hose"],
    )

    # Puente superior del arco y mordaza articulada trasera de powerhead (X_max = -1.16 m -> libre de RVac r<=1.14 m)
    geo.add_structural_beam(
        bm, (arch_x, -0.62, 2.28), (arch_x, 0.62, 2.28),
        profile="RHS", height=0.10, width=0.10, web_t=0.008,
        bevel_width=0.003, mat_idx=m["spacex_white"],
    )
    for sy in (-0.54, 0.54):
        geo.add_beveled_box(
            bm, (arch_x, sy, 2.25), (0.12, 0.09, 0.12),
            bevel_width=0.004, bevel_segments=1, mat_idx=m["structural_steel"],
        )
    geo.add_beveled_box(
        bm, (-1.22, 0.0, 2.24), (0.12, 0.44, 0.12),
        bevel_width=0.008, bevel_segments=bseg, mat_idx=m["spacex_slate"],
    )
    geo.add_beveled_box(
        bm, (-1.18, 0.0, 2.24), (0.04, 0.36, 0.13),
        bevel_width=0.006, bevel_segments=1, mat_idx=m["foam_dark"],
    )
    for sy_lat in (-0.18, 0.18):
        geo.add_cylinder_between(
            bm, (-1.28, sy_lat, 2.24), (-1.33, sy_lat, 2.24),
            r0=0.014, segs=10, bevel_caps=0.003, mat_idx=m["safety_red"],
        )

    # Baliza estroboscópica ámbar en cúspide exacta Z = 2.400 m
    geo.add_cylinder_between(
        bm, (arch_x, 0.0, 2.31), (arch_x, 0.0, 2.34),
        r0=0.056, segs=14 if is_cin else 10, bevel_caps=0.004, mat_idx=m["spacex_slate"],
    )
    geo.add_cylinder_between(
        bm, (arch_x, 0.0, 2.34), (arch_x, 0.0, 2.40),
        r0=0.046, segs=14 if is_cin else 10, bevel_caps=0.006, mat_idx=m["led_amber"],
    )

    obj = geo.finish_bmesh_to_object(
        "MCH_23_Raptor_Cradle_235m_Arch", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_Cradle_Roll")
    return obj


def build_asset(profile: str = "CINEMA") -> Tuple[bpy.types.Collection, bpy.types.Object, int]:
    p_upper = profile.upper()
    detail = "WEBGL" if p_upper == "WEBGL" else "CINEMA"

    coll, root_obj = geo.create_asset_hierarchy(ASSET_ID, clear_existing=True)
    mats, m = _build_material_slots(profile=p_upper)

    bones_spec = [
        {
            "name": "Root",
            "head": (0.0, 0.0, 0.0),
            "tail": (0.0, 0.0, 0.55),
            "roll_deg": 0.0,
            "parent": None,
        },
        {
            "name": "CTRL_Wheels_Steer",
            "head": (0.86, 0.0, 0.20),
            "tail": (0.86, 0.0, 0.45),
            "roll_deg": 0.0,
            "parent": "Root",
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (-45.0, 45.0), "z": (0.0, 0.0)},
        },
        {
            "name": "Steer_RL",
            "head": (-0.86, -0.61, 0.20),
            "tail": (-0.86, -0.61, 0.45),
            "roll_deg": 0.0,
            "parent": "Root",
        },
        {
            "name": "Steer_RR",
            "head": (-0.86, 0.61, 0.20),
            "tail": (-0.86, 0.61, 0.45),
            "roll_deg": 0.0,
            "parent": "Root",
        },
        {
            "name": "Steer_FL",
            "head": (0.86, -0.61, 0.20),
            "tail": (0.86, -0.61, 0.45),
            "roll_deg": 0.0,
            "parent": "Root",
        },
        {
            "name": "Steer_FR",
            "head": (0.86, 0.61, 0.20),
            "tail": (0.86, 0.61, 0.45),
            "roll_deg": 0.0,
            "parent": "Root",
        },
        {
            "name": "CTRL_Lift_Scissor_Z",
            "head": (0.0, 0.0, 1.20),
            "tail": (0.0, 0.0, 1.80),
            "roll_deg": 0.0,
            "parent": "Root",
            "loc_limits_m": {"x": (0.0, 0.0), "y": (0.0, 3.60), "z": (0.0, 0.0)},
        },
        {
            "name": "Scissor_Stage_1",
            "head": (0.0, 0.0, 0.80),
            "tail": (0.0, 0.0, 1.20),
            "roll_deg": 0.0,
            "parent": "Root",
        },
        {
            "name": "Scissor_Stage_2",
            "head": (0.0, 0.0, 1.00),
            "tail": (0.0, 0.0, 1.40),
            "roll_deg": 0.0,
            "parent": "Root",
        },
        {
            "name": "CTRL_Cradle_TiltPitch",
            "head": (0.62, 0.0, 1.40),
            "tail": (1.22, 0.0, 1.40),
            "roll_deg": 180.0,
            "parent": "CTRL_Lift_Scissor_Z",
            "rot_limits_deg": {"x": (-4.0, 90.0), "y": (0.0, 0.0), "z": (0.0, 0.0)},
        },
        {
            "name": "CTRL_Cradle_Roll",
            "head": (0.0, 0.0, 1.43),
            "tail": (0.60, 0.0, 1.43),
            "roll_deg": 0.0,
            "parent": "CTRL_Cradle_TiltPitch",
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (-15.0, 15.0), "z": (0.0, 0.0)},
        },
    ]
    arm_obj = geo.create_armature_rig(ARMATURE_NAME, bones_spec, coll, parent=root_obj)
    for steer_b in ("Steer_RL", "Steer_RR", "Steer_FL", "Steer_FR"):
        _add_copy_rot_y_constraint(arm_obj, steer_b, "CTRL_Wheels_Steer", 1.0)
    _add_copy_loc_y_constraint(arm_obj, "Scissor_Stage_1", "CTRL_Lift_Scissor_Z", 1.0 / 3.0)
    _add_copy_loc_y_constraint(arm_obj, "Scissor_Stage_2", "CTRL_Lift_Scissor_Z", 2.0 / 3.0)

    parts = [
        _build_chassis_bumpers(mats, m, coll, arm_obj, detail),
        _build_outriggers_4x(mats, m, coll, arm_obj, detail),
        _build_steerable_wheels_4x(mats, m, coll, arm_obj, detail),
        _build_hpu_console_pendant(mats, m, coll, arm_obj, detail),
        _build_pantograph_scissor_column(mats, m, coll, arm_obj, detail),
        _build_catenary_hydraulic_hoses(mats, m, coll, arm_obj, detail),
        _build_gimbal_pitch_frame(mats, m, coll, arm_obj, detail),
        _build_raptor_cradle_arch(mats, m, coll, arm_obj, detail),
    ]

    geo.ground_asset_to_z0(root_obj)
    pbr.deduplicate_materials(parts)
    for obj in parts:
        geo.ensure_mesh_uvs(obj, method="BOX", scale=0.5)

    bpy.context.view_layer.update()
    total_tris = sum(sum(max(1, len(p.vertices) - 2) for p in o.data.polygons) for o in parts)
    return coll, root_obj, total_tris


def main() -> None:
    args = _parse_args(sys.argv)
    prof = args.profile.upper()

    if prof in ("CINEMA", "BOTH"):
        coll, root, tris_b = build_asset(profile="CINEMA")
        bounds = geo.compute_hierarchy_bounds(root)
        blend_path = Path(config_paths.get_machinery_blend_path(ASSET_ID, FAMILY))
        blend_path.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
        print(
            f"[{ASSET_ID}][CINEMA] saved={blend_path} tris={tris_b} "
            f"bbox={tuple(round(v, 4) for v in bounds['size'])} min_z={bounds['min'][2]:.4f}"
        )

    if prof in ("WEBGL", "BOTH"):
        coll, root, tris_a = build_asset(profile="WEBGL")
        pbr.clamp_materials_for_webgl()
        bounds = geo.compute_hierarchy_bounds(root)
        glb_path = Path(config_paths.get_machinery_glb_path(ASSET_ID))
        glb_path.parent.mkdir(parents=True, exist_ok=True)

        bpy.ops.object.select_all(action="DESELECT")
        for o in coll.all_objects:
            o.select_set(True)
        bpy.context.view_layer.objects.active = root

        bpy.ops.export_scene.gltf(
            filepath=str(glb_path),
            export_format="GLB",
            use_selection=True,
            export_yup=True,
            export_apply=True,
        )
        print(
            f"[{ASSET_ID}][WEBGL] exported={glb_path} tris={tris_a} "
            f"bbox={tuple(round(v, 4) for v in bounds['size'])} min_z={bounds['min'][2]:.4f}"
        )


if __name__ == "__main__":
    main()
