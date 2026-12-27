"""Builder paramétrico Cinema Hero & WebGL para MCH_12_circumferential_welder_mast.

Manipulador vertical Columna y Brazo de 28.00 m para soldadura circunferencial
(láser de fibra + TIG hilo frío/caliente + planificador) de anillos y domos 304L
de Ø 9.00 m sobre mesas giratorias en MegaBay 1 / MegaBay 2 / Starfactory.

Uso CLI:
  blender --background --factory-startup --python build_MCH_12_circumferential_welder_mast.py -- --profile BOTH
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

ASSET_ID = "MCH_12_circumferential_welder_mast"
FAMILY = "W2"
ARMATURE_NAME = "Rig_MCH_12"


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


def _bind_mesh_multi_groups(
    obj: bpy.types.Object,
    arm_obj: bpy.types.Object,
    groups: Dict[str, List[int]],
) -> None:
    obj.parent = arm_obj
    obj.parent_type = "OBJECT"
    obj.matrix_parent_inverse = Matrix.Identity(4)
    for bname, v_indices in groups.items():
        if not v_indices:
            continue
        vg = obj.vertex_groups.get(bname) or obj.vertex_groups.new(name=bname)
        vg.add(v_indices, 1.0, "REPLACE")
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


def _build_material_slots(profile: str) -> Tuple[List[bpy.types.Material], Dict[str, int]]:
    lib = pbr.build_machinery_materials(profile=profile)
    ordered_keys = [
        "spacex_white",     # 0
        "spacex_slate",     # 1
        "structural_steel", # 2
        "cast_iron",        # 3
        "galvanized",       # 4
        "chrome_rod",       # 5
        "wire_rope",        # 6
        "brass",            # 7
        "copper",           # 8
        "rubber_hose",      # 9
        "jlg_orange",       # 10
        "miller_blue",      # 11
        "caution_yellow",   # 12
        "safety_red",       # 13
        "hazard_stripes",   # 14
        "safety_sign",      # 15
        "hmi_screen",       # 16
        "led_amber",        # 17
        "led_green",        # 18
        "led_red",          # 19
        "steel_304l",       # 20
    ]
    mat_list = [lib[k] for k in ordered_keys]
    idx_map = {k: i for i, k in enumerate(ordered_keys)}
    return mat_list, idx_map


def _build_base_pedestal_skid(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    bm = bmesh.new()
    is_cin = detail == "CINEMA"
    bseg = 2 if is_cin else 1
    cseg = 24 if is_cin else 10

    # 6 placas de nivelación mecanizadas en Z = 0.00..0.06 m
    foot_coords = [
        (-1.85, -1.92), (-1.85, 1.92),
        (0.00, -1.92),  (0.00, 1.92),
        (1.28, -1.92),  (1.28, 1.92),
    ]
    for fx, fy in foot_coords:
        geo.add_beveled_box(
            bm, (fx, fy, 0.025), (0.34, 0.34, 0.05),
            bevel_width=0.004, bevel_segments=bseg, mat_idx=m["cast_iron"],
        )
        geo.add_cylinder_between(
            bm, (fx, fy, 0.05), (fx, fy, 0.12),
            r0=0.075, segs=12 if is_cin else 8, bevel_caps=0.004, mat_idx=m["galvanized"],
        )
        for sx in (-0.11, 0.11):
            for sy in (-0.11, 0.11):
                geo.add_hex_bolt(
                    bm, (fx + sx, fy + sy, 0.05), normal=(0, 0, 1),
                    bolt_radius=0.014, head_height=0.014, with_washer=True, mat_idx=m["galvanized"],
                )

    # Largueros principales en I (X = -2.05..+1.45)
    for ly in (-1.92, -0.52, 0.52, 1.92):
        geo.add_structural_beam(
            bm, (-2.05, ly, 0.21), (1.45, ly, 0.21),
            profile="I", height=0.28, width=0.20, web_t=0.014, flange_t=0.018,
            bevel_width=0.003, mat_idx=m["spacex_slate"],
        )

    # Travesaños transversales en I (Y = -2.05..+2.05)
    for tx in (-1.90, -0.62, 0.62, 1.32):
        geo.add_structural_beam(
            bm, (tx, -2.05, 0.21), (tx, 2.05, 0.21),
            profile="I", height=0.28, width=0.18, web_t=0.014, flange_t=0.018,
            bevel_width=0.003, mat_idx=m["structural_steel"],
        )

    # Paragolpes laterales con franjas de seguridad exactamente hasta Y = ±2.10 m
    for sy in (-1.0, 1.0):
        geo.add_beveled_box(
            bm, (-0.30, sy * 2.075, 0.21), (3.55, 0.05, 0.22),
            bevel_width=0.005, bevel_segments=bseg, mat_idx=m["hazard_stripes"],
        )
    # Paragolpe trasero (X = -2.075) y frontal (X = +1.475)
    geo.add_beveled_box(
        bm, (-2.075, 0.0, 0.21), (0.05, 4.10, 0.22),
        bevel_width=0.005, bevel_segments=bseg, mat_idx=m["hazard_stripes"],
    )
    geo.add_beveled_box(
        bm, (1.475, 0.0, 0.21), (0.05, 4.10, 0.22),
        bevel_width=0.005, bevel_segments=bseg, mat_idx=m["hazard_stripes"],
    )

    # Placa superior de asiento central del pedestal (1.36 x 1.36 m, Z = 0.34..0.40)
    geo.add_beveled_box(
        bm, (0.0, 0.0, 0.37), (1.36, 1.36, 0.06),
        bevel_width=0.006, bevel_segments=bseg, mat_idx=m["spacex_slate"],
    )
    # Cartelas radiales de refuerzo alrededor del tambor
    for k in range(8):
        ang = (2.0 * math.pi * k) / 8.0
        gx, gy = math.cos(ang) * 0.74, math.sin(ang) * 0.74
        geo.add_beveled_box(
            bm, (gx, gy, 0.46), (0.28, 0.025, 0.16), rot_euler=(0.0, 0.0, ang),
            bevel_width=0.003, bevel_segments=1, mat_idx=m["structural_steel"],
        )

    # Tambor pedestal inferior y brida anular empernada
    geo.add_cylinder_between(
        bm, (0.0, 0.0, 0.40), (0.0, 0.0, 0.56),
        r0=0.64, segs=cseg, bevel_caps=0.008, mat_idx=m["cast_iron"],
    )
    geo.add_flanged_bolt_ring(
        bm, (0.0, 0.0, 0.415), normal=(0, 0, 1),
        flange_od=1.42, flange_id=1.18, flange_thick=0.03, pcd=1.30,
        bolt_count=20 if is_cin else 12, bolt_radius=0.015, add_nuts=False,
        segs_ring=cseg, mat_flange_idx=m["structural_steel"], mat_bolt_idx=m["galvanized"],
    )

    # Corona dentada de giro (slew ring gear) en Z = 0.57..0.64 m
    geo.add_gear_or_sprocket(
        bm, (0.0, 0.0, 0.605), axis=(0, 0, 1),
        pitch_radius=0.66, teeth=36 if is_cin else 24, thickness=0.07,
        bore_radius=0.45, hub_radius=0.52, is_sprocket=False, mat_idx=m["cast_iron"],
    )

    # Motorreductor planetario lateral de giro bajo cota Z = 0.80 m (libre bajo escalera Z >= 0.90 m)
    geo.add_gear_or_sprocket(
        bm, (0.82, 0.0, 0.605), axis=(0, 0, 1),
        pitch_radius=0.14, teeth=14 if is_cin else 10, thickness=0.07,
        bore_radius=0.03, hub_radius=0.06, is_sprocket=False, mat_idx=m["cast_iron"],
    )
    geo.add_cylinder_between(
        bm, (0.82, 0.0, 0.36), (0.82, 0.0, 0.66),
        r0=0.125, segs=16 if is_cin else 10, bevel_caps=0.006, mat_idx=m["miller_blue"],
    )
    geo.add_cylinder_between(
        bm, (0.82, 0.0, 0.66), (0.82, 0.0, 0.78),
        r0=0.105, segs=14 if is_cin else 10, bevel_caps=0.006, mat_idx=m["spacex_slate"],
    )

    obj = geo.finish_bmesh_to_object(
        "MCH_12_Base_Pedestal_Skid", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, "Root")
    return obj


def _build_power_chiller_pedestal(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    bm = bmesh.new()
    is_cin = detail == "CINEMA"
    bseg = 2 if is_cin else 1

    # --- 1) Armario Chiller Láser & Potencia en lado +Y (Y = +1.28..+2.02, R >= 1.28 m) ---
    geo.add_beveled_box(
        bm, (-0.45, 1.65, 1.18), (1.42, 0.72, 1.68),
        bevel_width=0.012, bevel_segments=bseg, mat_idx=m["spacex_white"],
    )
    geo.add_beveled_box(
        bm, (-0.45, 1.65, 0.39), (1.46, 0.76, 0.10),
        bevel_width=0.006, bevel_segments=bseg, mat_idx=m["spacex_slate"],
    )
    n_louvers = 10 if is_cin else 6
    for i in range(n_louvers):
        lz = 0.72 + i * 0.11
        geo.add_beveled_box(
            bm, (-0.45, 2.015, lz), (0.82, 0.02, 0.032),
            rot_euler=(0.35, 0.0, 0.0), bevel_width=0.002, bevel_segments=1, mat_idx=m["cast_iron"],
        )
    for fx in (-0.80, -0.10):
        geo.add_cylinder_between(
            bm, (fx, 1.65, 2.02), (fx, 1.65, 2.12),
            r0=0.24, segs=18 if is_cin else 12, bevel_caps=0.008, mat_idx=m["cast_iron"],
        )
        geo.add_cylinder_between(
            bm, (fx, 1.65, 2.12), (fx, 1.65, 2.15),
            r0=0.19, segs=14 if is_cin else 10, bevel_caps=0.004, mat_idx=m["galvanized"],
        )

    # Bloque colector de gas inerte (Ar/He) + manómetros y racores de latón
    geo.add_beveled_box(
        bm, (0.32, 1.65, 1.25), (0.14, 0.44, 0.56),
        bevel_width=0.005, bevel_segments=1, mat_idx=m["structural_steel"],
    )
    for gy in (1.51, 1.65, 1.79):
        geo.add_cylinder_between(
            bm, (0.39, gy, 1.38), (0.44, gy, 1.38),
            r0=0.042, segs=12, bevel_caps=0.004, mat_idx=m["brass"],
        )
        geo.add_cylinder_between(
            bm, (0.39, gy, 1.16), (0.45, gy, 1.16),
            r0=0.022, segs=8, mat_idx=m["brass"],
        )

    # Placa de advertencia láser en puerta frontal
    geo.add_beveled_box(
        bm, (-0.45, 1.285, 1.48), (0.34, 0.012, 0.22),
        bevel_width=0.002, bevel_segments=1, mat_idx=m["safety_sign"],
    )

    # Mangueras de refrigerante desde chiller a pedestal bajo cota Z = 0.58 m (libres de giro 360°)
    for hy, off_z in ((1.45, 0.44), (1.60, 0.48), (1.75, 0.52)):
        geo.add_catenary_hose(
            bm, (0.28, hy, 0.56), (0.16, 0.68, off_z),
            sag=0.10, radius=0.020, segs_length=14 if is_cin else 8, segs_radial=8,
            add_fittings=True, mat_hose_idx=m["rubber_hose"], mat_fitting_idx=m["brass"],
        )

    # --- 2) Consola HMI de Operador en lado -Y (Y = -1.96..-1.40, R >= 1.40 m) ---
    geo.add_cylinder_between(
        bm, (0.15, -1.68, 0.34), (0.15, -1.68, 1.22),
        r0=0.075, segs=14 if is_cin else 10, bevel_caps=0.004, mat_idx=m["spacex_slate"],
    )
    geo.add_beveled_box(
        bm, (0.15, -1.68, 0.37), (0.34, 0.34, 0.05),
        bevel_width=0.005, bevel_segments=1, mat_idx=m["cast_iron"],
    )
    geo.add_beveled_box(
        bm, (0.15, -1.68, 1.32), (0.54, 0.44, 0.24),
        rot_euler=(0.48, 0.0, 0.0), bevel_width=0.010, bevel_segments=bseg, mat_idx=m["spacex_slate"],
    )
    geo.add_beveled_box(
        bm, (0.12, -1.72, 1.44), (0.36, 0.24, 0.02),
        rot_euler=(0.48, 0.0, 0.0), bevel_width=0.003, bevel_segments=1, mat_idx=m["hmi_screen"],
    )
    geo.add_cylinder_between(
        bm, (0.36, -1.76, 1.38), (0.36, -1.80, 1.45),
        r0=0.036, segs=12, mat_idx=m["caution_yellow"],
    )
    geo.add_cylinder_between(
        bm, (0.36, -1.80, 1.45), (0.36, -1.82, 1.49),
        r0=0.032, segs=12, bevel_caps=0.004, mat_idx=m["safety_red"],
    )

    geo.add_cylinder_between(
        bm, (-0.06, -1.52, 1.36), (-0.06, -1.52, 2.02),
        r0=0.016, segs=10, mat_idx=m["chrome_rod"],
    )
    geo.add_cylinder_between(
        bm, (-0.06, -1.52, 2.02), (-0.06, -1.52, 2.11),
        r0=0.042, segs=14 if is_cin else 10, bevel_caps=0.004, mat_idx=m["led_green"],
    )
    geo.add_cylinder_between(
        bm, (-0.06, -1.52, 2.11), (-0.06, -1.52, 2.20),
        r0=0.042, segs=14 if is_cin else 10, bevel_caps=0.004, mat_idx=m["led_amber"],
    )

    obj = geo.finish_bmesh_to_object(
        "MCH_12_Power_Chiller_Pedestal", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, "Root")
    return obj


def _build_slew_column_28m(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    bm = bmesh.new()
    is_cin = detail == "CINEMA"
    bseg = 2 if is_cin else 1
    cseg = 24 if is_cin else 14

    # Mesa giratoria superior (Z = 0.665..0.85 m, holgura limpia sobre corona y cubo Z_max = 0.656 m)
    geo.add_cylinder_between(
        bm, (0.0, 0.0, 0.665), (0.0, 0.0, 0.80),
        r0=0.68, segs=cseg, bevel_caps=0.008, mat_idx=m["spacex_slate"],
    )
    geo.add_beveled_box(
        bm, (0.0, 0.0, 0.84), (1.18, 1.18, 0.08),
        bevel_width=0.006, bevel_segments=bseg, mat_idx=m["spacex_white"],
    )

    # 4 cordones principales en perfil H real (Z = 0.88..27.00 m, 5 tramos modulares)
    # Dejan libre el corredor central Y ∈ [-0.22, +0.22] para el paso del brazo telescópico
    chord_xy = [(-0.46, -0.46), (0.46, -0.46), (0.46, 0.46), (-0.46, 0.46)]
    z_start, z_end = 0.88, 27.00
    n_bays = 5
    bay_h = (z_end - z_start) / n_bays

    for bay in range(n_bays):
        zb0 = z_start + bay * bay_h
        zb1 = zb0 + bay_h
        for cx, cy in chord_xy:
            geo.add_structural_beam(
                bm, (cx, cy, zb0), (cx, cy, zb1 - 0.03),
                profile="H", height=0.16, width=0.16, web_t=0.014, flange_t=0.018,
                bevel_width=0.002 if is_cin else 0.0, mat_idx=m["spacex_white"],
            )
        if bay < n_bays - 1:
            z_spl = zb1 - 0.015
            for cx, cy in chord_xy:
                geo.add_beveled_box(
                    bm, (cx, cy, z_spl), (0.22, 0.22, 0.03),
                    bevel_width=0.003, bevel_segments=1, mat_idx=m["structural_steel"],
                )
                if is_cin:
                    for bx in (-0.08, 0.08):
                        for by in (-0.08, 0.08):
                            geo.add_hex_bolt(
                                bm, (cx + bx, cy + by, z_spl + 0.015), normal=(0, 0, 1),
                                bolt_radius=0.010, head_height=0.010, with_washer=False, mat_idx=m["galvanized"],
                            )

    # Celosía continua en RHS sobre las 2 caras laterales (+Y y -Y) y refuerzos en base/corona
    n_sub = 15
    sub_h = (z_end - z_start) / n_sub
    side_faces_pairs = [
        ((-0.46, -0.46), (0.46, -0.46)),  # -Y
        ((0.46, 0.46),   (-0.46, 0.46)),  # +Y
    ]
    end_faces_pairs = [
        ((0.46, -0.46),  (0.46, 0.46)),   # +X
        ((-0.46, 0.46),  (-0.46, -0.46)), # -X
    ]
    for s in range(n_sub + 1):
        zs = z_start + s * sub_h
        for p0, p1 in side_faces_pairs:
            geo.add_structural_beam(
                bm, (p0[0], p0[1], zs), (p1[0], p1[1], zs),
                profile="RHS", height=0.09, width=0.07, web_t=0.008,
                bevel_width=0.002 if is_cin else 0.0, mat_idx=m["structural_steel"],
            )
            if s < n_sub:
                zn = zs + sub_h
                a, b = (p0, p1) if (s % 2 == 0) else (p1, p0)
                geo.add_structural_beam(
                    bm, (a[0], a[1], zs), (b[0], b[1], zn),
                    profile="RHS", height=0.075, width=0.06, web_t=0.007,
                    bevel_width=0.0, mat_idx=m["structural_steel"],
                )

    # Travesaños frontales/traseros únicamente en pie (Z <= 1.20) y coronación (Z >= 26.60)
    for zs_end in (0.95, 26.92):
        for p0, p1 in end_faces_pairs:
            geo.add_structural_beam(
                bm, (p0[0], p0[1], zs_end), (p1[0], p1[1], zs_end),
                profile="RHS", height=0.09, width=0.07, web_t=0.008,
                bevel_width=0.002 if is_cin else 0.0, mat_idx=m["structural_steel"],
            )

    # Carriles guía lineales frontales cromados (+X) fuera de la ranura central (Y = ±0.35 m)
    for ry in (-0.35, 0.35):
        geo.add_beveled_box(
            bm, (0.545, ry, 13.95), (0.04, 0.12, 25.80),
            bevel_width=0.003, bevel_segments=1, mat_idx=m["spacex_slate"],
        )
        geo.add_beveled_box(
            bm, (0.585, ry, 13.95), (0.05, 0.06, 25.75),
            bevel_width=0.004, bevel_segments=1, mat_idx=m["chrome_rod"],
        )

    # Doble cremallera vertical en Y = ±0.26 m (deja libre Y ∈ [-0.22, +0.22])
    for ry in (-0.26, 0.26):
        geo.add_beveled_box(
            bm, (0.54, ry, 13.95), (0.05, 0.05, 25.70),
            bevel_width=0.002, bevel_segments=1, mat_idx=m["cast_iron"],
        )
        rack_step = 0.30 if is_cin else 1.25
        zr = 1.30
        while zr < 26.55:
            geo.add_beveled_box(
                bm, (0.575, ry, zr), (0.026, 0.048, 0.075),
                bevel_width=0.002 if is_cin else 0.0, bevel_segments=1, mat_idx=m["galvanized"],
            )
            zr += rack_step

    # Doble contrapeso interno guiado en laterales (Y = ±0.29 m, libre el túnel Y ∈ [-0.22, +0.22])
    for cy in (-0.29, 0.29):
        geo.add_beveled_box(
            bm, (-0.10, cy, 11.70), (0.42, 0.11, 2.20),
            bevel_width=0.006, bevel_segments=bseg, mat_idx=m["cast_iron"],
        )
        for cwz in (10.75, 11.70, 12.65):
            geo.add_beveled_box(
                bm, (-0.10, cy, cwz), (0.46, 0.125, 0.07),
                bevel_width=0.003, bevel_segments=1, mat_idx=m["caution_yellow"],
            )

    # Ménsula de arranque de escalera en cara trasera (-X, Z = 0.87 m)
    geo.add_beveled_box(
        bm, (-0.61, 0.0, 0.87), (0.24, 0.50, 0.04),
        bevel_width=0.003, bevel_segments=1, mat_idx=m["structural_steel"],
    )

    obj = geo.finish_bmesh_to_object(
        "MCH_12_Slew_Column_28m", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.25,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_Mast_BaseRotateZ")
    return obj


def _build_crown_sheaves_ropes(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    bm = bmesh.new()
    is_cin = detail == "CINEMA"
    bseg = 2 if is_cin else 1
    sseg = 24 if is_cin else 14

    # Bastidor cabezal superior (Z = 27.08..27.68 m, holgura sobre columna Z_max = 27.045 m)
    geo.add_beveled_box(
        bm, (0.05, 0.0, 27.165), (1.42, 1.24, 0.16),
        bevel_width=0.008, bevel_segments=bseg, mat_idx=m["spacex_slate"],
    )
    for sy in (-0.42, 0.42):
        geo.add_structural_beam(
            bm, (-0.65, sy, 27.38), (0.76, sy, 27.38),
            profile="I", height=0.26, width=0.14, web_t=0.012, flange_t=0.016,
            bevel_width=0.002, mat_idx=m["spacex_white"],
        )

    front_cable_carriage_verts: set[int] = set()
    for sy in (-0.18, 0.18):
        # Eje y polea principal
        geo.add_cylinder_between(
            bm, (0.24, sy - 0.14, 27.46), (0.24, sy + 0.14, 27.46),
            r0=0.045, segs=12, bevel_caps=0.004, mat_idx=m["chrome_rod"],
        )
        geo.add_cylinder_between(
            bm, (0.24, sy - 0.055, 27.46), (0.24, sy + 0.055, 27.46),
            r0=0.32, segs=sseg, bevel_caps=0.012, mat_idx=m["cast_iron"],
        )
        geo.add_cylinder_between(
            bm, (0.24, sy - 0.035, 27.46), (0.24, sy + 0.035, 27.46),
            r0=0.26, segs=sseg, mat_idx=m["structural_steel"],
        )
        # Polea trasera alineada sobre contrapeso lateral (Y = ±0.29 m)
        sy_cw = 0.29 if sy > 0 else -0.29
        geo.add_cylinder_between(
            bm, (-0.15, sy_cw - 0.045, 27.46), (-0.15, sy_cw + 0.045, 27.46),
            r0=0.24, segs=sseg, bevel_caps=0.010, mat_idx=m["cast_iron"],
        )
        # Cable frontal continuo hacia ecualizador del carro (extremo inferior ligado a CTRL_Carriage_Z)
        fc_faces = geo.add_cylinder_between(
            bm, (0.58, sy, 27.46), (0.72, sy, 15.41),
            r0=0.014, segs=8, mat_idx=m["wire_rope"],
        )
        for f in fc_faces:
            for v in f.verts:
                if v.co.z < 20.0:
                    front_cable_carriage_verts.add(v.index)

        # Cable trasero hacia contrapeso lateral (sin solape con contrapeso Z_max = 12.80 m)
        geo.add_cylinder_between(
            bm, (-0.15, sy_cw, 27.46), (-0.15, sy_cw, 12.82),
            r0=0.014, segs=8, mat_idx=m["wire_rope"],
        )
        geo.add_cylinder_between(
            bm, (-0.15, sy_cw, 27.70), (0.24, sy, 27.78),
            r0=0.014, segs=8, mat_idx=m["wire_rope"],
        )

    # Mástil y baliza aeronáutica roja en cota exacta Z = 28.00 m
    geo.add_beveled_box(
        bm, (0.0, 0.0, 27.62), (0.36, 0.36, 0.14),
        bevel_width=0.005, bevel_segments=1, mat_idx=m["structural_steel"],
    )
    geo.add_cylinder_between(
        bm, (0.0, 0.0, 27.69), (0.0, 0.0, 27.84),
        r0=0.032, segs=10, mat_idx=m["galvanized"],
    )
    geo.add_cylinder_between(
        bm, (0.0, 0.0, 27.84), (0.0, 0.0, 28.00),
        r0=0.065, segs=14 if is_cin else 10, bevel_caps=0.008, mat_idx=m["led_red"],
    )

    bm.verts.ensure_lookup_table()
    # Guardar coordenadas de vértices inferiores del cable frontal antes de split_edges en finish_bmesh_to_object
    obj = geo.finish_bmesh_to_object(
        "MCH_12_Crown_Sheaves_Ropes", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )
    carriage_idx = [
        v.index for v in obj.data.vertices
        if v.co.z < 20.0 and v.co.x > 0.40
    ]
    mast_idx = [
        v.index for v in obj.data.vertices
        if not (v.co.z < 20.0 and v.co.x > 0.40)
    ]
    _bind_mesh_multi_groups(
        obj, arm_obj,
        {"CTRL_Mast_BaseRotateZ": mast_idx, "CTRL_Carriage_Z": carriage_idx},
    )
    return obj


def _build_caged_ladder_platforms(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    bm = bmesh.new()
    is_cin = detail == "CINEMA"

    # Escalera enjaulada trasera desde Z = 0.90 m (sobre motorreductor Z_max = 0.78 m y mangueras Z <= 0.56 m)
    # Jaula comienza en 0.90 + 1.60 = 2.50 m (> Chiller/HMI Z_max = 2.20 m -> 0 colisiones en 360°)
    geo.add_caged_ladder(
        bm,
        p_bottom=(-0.68, 0.0, 0.90),
        height=24.70,
        facing=(-1.0, 0.0, 0.0),
        width=0.46,
        rung_spacing=0.34 if is_cin else 0.62,
        cage_start_z=1.60,
        cage_radius=0.38,
        mat_rail_idx=m["caution_yellow"],
        mat_cage_idx=m["galvanized"],
    )

    # Soportes laterales de fijación hacia cordones H traseros (X = -0.545..-0.66, Y = ±0.23)
    for sz in (3.5, 7.0, 10.5, 14.0, 17.5, 21.0, 24.5):
        for sy in (-0.23, 0.23):
            geo.add_beveled_box(
                bm, (-0.61, sy, sz), (0.10, 0.04, 0.04),
                bevel_width=0.002, bevel_segments=1, mat_idx=m["structural_steel"],
            )

    # 3 plataformas intermedias de descanso (X = -2.10..-0.545 m, Y = -0.82..+0.82 m)
    for pz in (8.80, 17.20, 25.60):
        geo.add_beveled_box(
            bm, (-1.325, 0.0, pz), (1.55, 1.64, 0.08),
            bevel_width=0.004, bevel_segments=1, mat_idx=m["galvanized"],
        )
        for sy in (-0.72, 0.72):
            geo.add_structural_beam(
                bm, (-0.56, sy, pz - 1.05), (-1.95, sy, pz - 0.04),
                profile="L", height=0.08, width=0.08, web_t=0.008, flange_t=0.008,
                bevel_width=0.0, mat_idx=m["structural_steel"],
            )
        rail_pts = [
            (-0.56, -0.78, pz + 0.04),
            (-2.06, -0.78, pz + 0.04),
            (-2.06,  0.78, pz + 0.04),
            (-0.56,  0.78, pz + 0.04),
        ]
        geo.add_guardrail(
            bm, rail_pts, height=1.10, post_spacing=0.90,
            rail_radius=0.020, kickplate_height=0.12, closed_loop=False,
            mat_rail_idx=m["caution_yellow"], mat_kick_idx=m["caution_yellow"],
        )

    obj = geo.finish_bmesh_to_object(
        "MCH_12_Caged_Ladder_Platforms", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_Mast_BaseRotateZ")
    return obj


def _build_elevating_carriage(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    bm = bmesh.new()
    is_cin = detail == "CINEMA"
    bseg = 2 if is_cin else 1
    zc = 14.50

    # Bastidor portal abierto en el centro (túnel Y ∈ [-0.22, +0.22], Z ∈ [14.00, 15.00] libre para el brazo)
    # Dos montantes laterales en Y = ±0.39 m, X = 0.64..1.28 m
    for sy_side in (-0.39, 0.39):
        geo.add_beveled_box(
            bm, (0.96, sy_side, zc), (0.64, 0.34, 1.54),
            bevel_width=0.012, bevel_segments=bseg, mat_idx=m["jlg_orange"],
        )
    # Puentes superior e inferior uniendo los dos montantes fuera del túnel del brazo
    for sz_br in (zc - 0.64, zc + 0.64):
        geo.add_beveled_box(
            bm, (0.96, 0.0, sz_br), (0.66, 1.14, 0.26),
            bevel_width=0.008, bevel_segments=bseg, mat_idx=m["jlg_orange"],
        )
        geo.add_beveled_box(
            bm, (0.96, 0.0, sz_br + (0.14 if sz_br > zc else -0.14)), (0.68, 1.16, 0.05),
            bevel_width=0.004, bevel_segments=1, mat_idx=m["structural_steel"],
        )

    # Costillas laterales de refuerzo, tapas atornilladas y señalización de seguridad
    for sy in (-0.565, 0.565):
        geo.add_beveled_box(
            bm, (0.96, sy, zc), (0.54, 0.025, 1.38),
            bevel_width=0.004, bevel_segments=1, mat_idx=m["spacex_slate"],
        )
        geo.add_beveled_box(
            bm, (0.96, sy * 1.02, zc + 0.32), (0.36, 0.018, 0.42),
            bevel_width=0.004, bevel_segments=1, mat_idx=m["structural_steel"],
        )
        geo.add_beveled_box(
            bm, (0.96, sy * 1.02, zc - 0.36), (0.32, 0.014, 0.16),
            bevel_width=0.002, bevel_segments=1, mat_idx=m["hazard_stripes"],
        )

    # 8 bloques de patines lineales delante de guías cromadas (X = 0.62..0.67 m, holgura sobre guía X_max = 0.610)
    for sy in (-0.35, 0.35):
        for sz in (zc - 0.62, zc + 0.62):
            geo.add_beveled_box(
                bm, (0.642, sy, sz), (0.044, 0.14, 0.20),
                bevel_width=0.004, bevel_segments=1, mat_idx=m["cast_iron"],
            )
            if is_cin:
                for bx in (-0.05, 0.05):
                    geo.add_hex_bolt(
                        bm, (0.665, sy, sz + bx), normal=(1, 0, 0),
                        bolt_radius=0.010, head_height=0.010, mat_idx=m["galvanized"],
                    )

    # Motorreductores servo de elevación Z + frenos (delante de columna, X = 0.68..1.20 m)
    for sy in (-0.42, 0.42):
        geo.add_cylinder_between(
            bm, (0.82, sy, zc - 0.22), (1.16, sy, zc - 0.22),
            r0=0.13, segs=14 if is_cin else 10, bevel_caps=0.006, mat_idx=m["miller_blue"],
        )
        geo.add_cylinder_between(
            bm, (0.68, sy, zc - 0.22), (0.82, sy, zc - 0.22),
            r0=0.11, segs=12 if is_cin else 8, bevel_caps=0.005, mat_idx=m["cast_iron"],
        )

    # Collarín frontal del túnel del brazo (X = 1.28..1.46 m, túnel abierto en el centro hasta Z = 14.96)
    for sy_side in (-0.28, 0.28):
        geo.add_beveled_box(
            bm, (1.37, sy_side, zc + 0.04), (0.18, 0.16, 0.92),
            bevel_width=0.008, bevel_segments=bseg, mat_idx=m["spacex_slate"],
        )
    geo.add_beveled_box(
        bm, (1.37, 0.0, zc - 0.42), (0.18, 0.72, 0.10),
        bevel_width=0.008, bevel_segments=bseg, mat_idx=m["spacex_slate"],
    )
    geo.add_beveled_box(
        bm, (1.37, 0.0, zc + 0.50), (0.18, 0.72, 0.09),
        bevel_width=0.008, bevel_segments=bseg, mat_idx=m["spacex_slate"],
    )

    # Rodillos inferiores y laterales superiores de apoyo del brazo (dejan libre el canal central Y ∈ [-0.10, +0.10] para la cadena X)
    for rx in (0.76, 1.37):
        geo.add_cylinder_between(
            bm, (rx, -0.19, zc - 0.27), (rx, 0.19, zc - 0.27),
            r0=0.042, segs=14 if is_cin else 10, bevel_caps=0.004, mat_idx=m["chrome_rod"],
        )
        for sy_top in (-0.15, 0.15):
            geo.add_cylinder_between(
                bm, (rx, sy_top - 0.04, zc + 0.27), (rx, sy_top + 0.04, zc + 0.27),
                r0=0.040, segs=12 if is_cin else 8, bevel_caps=0.004, mat_idx=m["chrome_rod"],
            )

    # Travesaño ecualizador superior donde amarran los cables de corona (Z = 15.32 m, X = 0.72 m libre de columna)
    geo.add_beveled_box(
        bm, (0.72, 0.0, 15.32), (0.20, 0.52, 0.14),
        bevel_width=0.006, bevel_segments=1, mat_idx=m["structural_steel"],
    )

    # Brida lateral de amarre hacia cadena portacables Z (Y = +0.58..+0.62 m)
    geo.add_beveled_box(
        bm, (0.84, 0.60, 14.35), (0.14, 0.04, 0.12),
        bevel_width=0.003, bevel_segments=1, mat_idx=m["structural_steel"],
    )

    obj = geo.finish_bmesh_to_object(
        "MCH_12_Elevating_Carriage", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_Carriage_Z")
    return obj


def _build_drag_chain_z(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    is_cin = detail == "CINEMA"

    # 1) Canaleta guía estacionaria de altura completa (Z = 1.25..26.50 m, ligada a CTRL_Mast_BaseRotateZ)
    bm_fix = bmesh.new()
    geo.add_structural_beam(
        bm_fix, (0.52, 0.72, 1.25), (0.52, 0.72, 26.50),
        profile="U", height=0.18, width=0.09, web_t=0.008, flange_t=0.010,
        bevel_width=0.0, mat_idx=m["galvanized"],
    )
    geo.add_cylinder_between(
        bm_fix, (0.52, 0.72, 1.30), (0.52, 0.72, 26.40),
        r0=0.018, segs=8, mat_idx=m["rubber_hose"],
    )
    obj_fix = geo.finish_bmesh_to_object(
        "MCH_12_DragChain_Z", bm_fix, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )
    n_fix = len(obj_fix.data.vertices)

    # 2) Bucle en U móvil (reposo Z ∈ [8.15, 14.40] m, ligado a DragChain_Z_Loop con factor 0.5 * CTRL_Carriage_Z)
    # En CARRIAGE_MIN (-12.50 m -> -6.25 m): Z_min >= 1.85 m (>= 1.75 m, 0 colisión con suelo/skid)
    # En CARRIAGE_MAX (+10.90 m -> +5.45 m): Z_max <= 19.85 m (<= 26.50 m)
    z_pts = [
        (0.54, 0.72, 14.40),
        (0.54, 0.72, 9.05),
        (0.60, 0.72, 8.32),
        (0.70, 0.72, 8.15),
        (0.80, 0.72, 8.32),
        (0.84, 0.72, 9.05),
        (0.84, 0.72, 14.35),
    ]
    bm_loop = bmesh.new()
    geo.add_drag_chain(
        bm_loop, z_pts, width=0.12, height=0.052,
        link_pitch=0.15 if is_cin else 0.36, up_hint=(1.0, 0.0, 0.0),
        mat_body_idx=m["cast_iron"], mat_pin_idx=m["galvanized"],
    )
    geo.add_catenary_hose(
        bm_loop, (0.54, 0.72, 14.40), (0.84, 0.72, 14.35),
        sag=6.05, radius=0.020, segs_length=16 if is_cin else 10, segs_radial=8,
        add_fittings=True, mat_hose_idx=m["rubber_hose"], mat_fitting_idx=m["brass"],
    )
    obj_loop = geo.finish_bmesh_to_object(
        "_tmp_drag_loop", bm_loop, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )

    bm_comb = bmesh.new()
    bm_comb.from_mesh(obj_fix.data)
    bm_comb.from_mesh(obj_loop.data)
    bm_comb.to_mesh(obj_fix.data)
    obj_fix.data.update()
    bm_comb.free()
    n_tot = len(obj_fix.data.vertices)
    bpy.data.objects.remove(obj_loop, do_unlink=True)

    _bind_mesh_multi_groups(
        obj_fix, arm_obj,
        {
            "CTRL_Mast_BaseRotateZ": list(range(0, n_fix)),
            "DragChain_Z_Loop": list(range(n_fix, n_tot)),
        },
    )
    return obj_fix


def _build_telescoping_boom_x(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    is_cin = detail == "CINEMA"
    zb = 14.50

    # Etapa 0: Camisa guía exterior estacionaria (X = -0.45..+2.20 m, ligada a CTRL_Carriage_Z)
    bm0 = bmesh.new()
    geo.add_structural_beam(
        bm0, (-0.45, 0.0, zb), (2.20, 0.0, zb),
        profile="RHS", height=0.44, width=0.36, web_t=0.016,
        bevel_width=0.004 if is_cin else 0.002, mat_idx=m["spacex_white"],
    )
    geo.add_beveled_box(
        bm0, (-0.42, 0.0, zb), (0.14, 0.40, 0.48),
        bevel_width=0.006, bevel_segments=1, mat_idx=m["spacex_slate"],
    )
    geo.add_beveled_box(
        bm0, (2.16, 0.0, zb), (0.08, 0.40, 0.48),
        bevel_width=0.005, bevel_segments=1, mat_idx=m["structural_steel"],
    )
    for rx in (0.10, 1.55, 2.05):
        geo.add_beveled_box(
            bm0, (rx, 0.0, zb), (0.04, 0.39, 0.46),
            bevel_width=0.003, bevel_segments=1, mat_idx=m["structural_steel"],
        )
    # Canaleta guía superior X sobre camisa exterior (dentro del túnel Y ∈ [-0.10, +0.10])
    geo.add_structural_beam(
        bm0, (-0.30, 0.0, zb + 0.25), (2.15, 0.0, zb + 0.25),
        profile="U", height=0.07, width=0.11, web_t=0.006, flange_t=0.008,
        bevel_width=0.0, mat_idx=m["galvanized"],
    )
    obj0 = geo.finish_bmesh_to_object(
        "MCH_12_Telescoping_Boom_X", bm0, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.4,
    )
    n0 = len(obj0.data.vertices)

    # Etapa 1: Tramo telescópico intermedio (X = +1.25..+4.00 m, ligado a Boom_Stage1_X = 0.5 * dx)
    bm1 = bmesh.new()
    geo.add_structural_beam(
        bm1, (1.25, 0.0, zb), (4.00, 0.0, zb),
        profile="RHS", height=0.34, width=0.26, web_t=0.014,
        bevel_width=0.003 if is_cin else 0.002, mat_idx=m["spacex_slate"],
    )
    geo.add_beveled_box(
        bm1, (3.96, 0.0, zb), (0.07, 0.30, 0.38),
        bevel_width=0.004, bevel_segments=1, mat_idx=m["structural_steel"],
    )
    for rx in (2.35, 3.15):
        geo.add_beveled_box(
            bm1, (rx, 0.0, zb), (0.035, 0.29, 0.36),
            bevel_width=0.003, bevel_segments=1, mat_idx=m["structural_steel"],
        )
    # Cadena portacables horizontal X sobre Etapa 1 (en BOOM_MIN = -3.60 -> X = -0.52..+2.15, libre de escalera y cabezal)
    x_pts = [
        (1.30, 0.0, zb + 0.24),
        (3.75, 0.0, zb + 0.24),
        (3.92, 0.0, zb + 0.31),
        (3.82, 0.0, zb + 0.37),
        (1.42, 0.0, zb + 0.37),
    ]
    geo.add_drag_chain(
        bm1, x_pts, width=0.085, height=0.040,
        link_pitch=0.16 if is_cin else 0.34, up_hint=(0.0, 0.0, 1.0),
        mat_body_idx=m["cast_iron"], mat_pin_idx=m["galvanized"],
    )
    obj1 = geo.finish_bmesh_to_object(
        "_tmp_boom_s1", bm1, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.4,
    )

    # Etapa 2: Tramo telescópico interior (X = +3.00..+5.76 m, ligado a CTRL_Boom_ExtendX = 1.0 * dx)
    bm2 = bmesh.new()
    geo.add_structural_beam(
        bm2, (3.00, 0.0, zb), (5.76, 0.0, zb),
        profile="RHS", height=0.24, width=0.18, web_t=0.012,
        bevel_width=0.003 if is_cin else 0.002, mat_idx=m["spacex_white"],
    )
    for rz in (zb - 0.135, zb + 0.135):
        geo.add_beveled_box(
            bm2, (4.38, 0.0, rz), (2.70, 0.07, 0.026),
            bevel_width=0.003, bevel_segments=1, mat_idx=m["chrome_rod"],
        )
    for rx in (4.10, 4.95, 5.65):
        geo.add_beveled_box(
            bm2, (rx, 0.0, zb), (0.035, 0.21, 0.26),
            bevel_width=0.003, bevel_segments=1, mat_idx=m["structural_steel"],
        )
    for ty in (-0.11, 0.11):
        geo.add_cylinder_between(
            bm2, (3.05, ty, zb), (5.74, ty, zb),
            r0=0.014, segs=8, mat_idx=m["steel_304l"],
        )
    obj2 = geo.finish_bmesh_to_object(
        "_tmp_boom_s2", bm2, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.4,
    )

    bm_comb = bmesh.new()
    bm_comb.from_mesh(obj0.data)
    bm_comb.from_mesh(obj1.data)
    n01 = len(bm_comb.verts)
    bm_comb.from_mesh(obj2.data)
    n012 = len(bm_comb.verts)
    bm_comb.to_mesh(obj0.data)
    obj0.data.update()
    bm_comb.free()
    bpy.data.objects.remove(obj1, do_unlink=True)
    bpy.data.objects.remove(obj2, do_unlink=True)

    _bind_mesh_multi_groups(
        obj0, arm_obj,
        {
            "CTRL_Carriage_Z": list(range(0, n0)),
            "Boom_Stage1_X": list(range(n0, n01)),
            "CTRL_Boom_ExtendX": list(range(n01, n012)),
        },
    )
    return obj0


def _build_laser_planisher_head(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    bm = bmesh.new()
    is_cin = detail == "CINEMA"
    bseg = 2 if is_cin else 1
    zh = 14.50

    # Horquilla articulada de cabeceo en punta de brazo (X = 5.88..6.10 m) con tapas y pernos
    for sy in (-0.14, 0.14):
        geo.add_beveled_box(
            bm, (5.98, sy, zh), (0.20, 0.045, 0.36),
            bevel_width=0.006, bevel_segments=bseg, mat_idx=m["spacex_slate"],
        )
    geo.add_beveled_box(
        bm, (5.92, 0.0, zh), (0.08, 0.32, 0.34),
        bevel_width=0.006, bevel_segments=bseg, mat_idx=m["structural_steel"],
    )
    geo.add_cylinder_between(
        bm, (6.04, -0.21, zh), (6.04, 0.21, zh),
        r0=0.042, segs=16 if is_cin else 10, bevel_caps=0.005, mat_idx=m["chrome_rod"],
    )
    if is_cin:
        for sy in (-0.215, 0.215):
            geo.add_hex_bolt(
                bm, (6.04, sy, zh), normal=(0, 1 if sy > 0 else -1, 0),
                bolt_radius=0.012, head_height=0.012, with_washer=True, mat_idx=m["galvanized"],
            )

    # Corredera motorizada de seguimiento de junta (Seam Tracker Z/Y) con guías en cola de milano
    geo.add_beveled_box(
        bm, (6.13, 0.0, zh), (0.14, 0.26, 0.56),
        bevel_width=0.007, bevel_segments=bseg, mat_idx=m["structural_steel"],
    )
    for sy in (-0.09, 0.09):
        geo.add_beveled_box(
            bm, (6.19, sy, zh), (0.03, 0.032, 0.50),
            bevel_width=0.003, bevel_segments=1, mat_idx=m["chrome_rod"],
        )
    # Placa láser con marco metálico
    geo.add_beveled_box(
        bm, (6.13, -0.136, zh + 0.06), (0.11, 0.012, 0.16),
        bevel_width=0.002, bevel_segments=1, mat_idx=m["galvanized"],
    )
    geo.add_beveled_box(
        bm, (6.13, -0.143, zh + 0.06), (0.09, 0.006, 0.13),
        bevel_width=0.001, bevel_segments=1, mat_idx=m["safety_sign"],
    )

    # Cañón óptico Láser de Fibra octogonal/cilíndrico + aletas refrigeradas + escudo térmico 304L + boquilla cobre
    geo.add_cylinder_between(
        bm, (6.16, 0.0, zh + 0.06), (6.28, 0.0, zh + 0.06),
        r0=0.072, segs=8 if is_cin else 8, bevel_caps=0.006, mat_idx=m["spacex_slate"],
    )
    # Aletas de refrigeración y collarín prensado con pernos
    for fx in (6.19, 6.22, 6.25):
        geo.add_cylinder_between(
            bm, (fx, 0.0, zh + 0.06), (fx + 0.012, 0.0, zh + 0.06),
            r0=0.082, segs=16 if is_cin else 10, bevel_caps=0.002, mat_idx=m["galvanized"],
        )
    geo.add_flanged_bolt_ring(
        bm, (6.28, 0.0, zh + 0.06), normal=(1, 0, 0),
        flange_od=0.17, flange_id=0.09, flange_thick=0.022, pcd=0.136,
        bolt_count=8 if is_cin else 6, bolt_radius=0.006, add_nuts=False,
        segs_ring=16 if is_cin else 10, mat_flange_idx=m["structural_steel"], mat_bolt_idx=m["chrome_rod"],
    )
    # Escudo térmico cónico en acero 304L envolviendo base de la boquilla
    geo.add_cylinder_between(
        bm, (6.29, 0.0, zh + 0.06), (6.36, 0.0, zh + 0.06),
        r0=0.066, r1=0.044, segs=18 if is_cin else 12, bevel_caps=0.003, mat_idx=m["steel_304l"],
    )
    # Boquilla cónica de cobre exactamente hasta X = +6.40 m
    geo.add_cylinder_between(
        bm, (6.35, 0.0, zh + 0.06), (6.40, 0.0, zh + 0.06),
        r0=0.036, r1=0.015, segs=18 if is_cin else 10, bevel_caps=0.002, mat_idx=m["copper"],
    )

    # Doble cámara óptica inclinada de triangulación láser (en ambos flancos ±Y) con viseras y LED
    for sy_cam in (-0.15, 0.15):
        yaw_cam = 0.22 if sy_cam < 0 else -0.22
        geo.add_beveled_box(
            bm, (6.21, sy_cam, zh + 0.20), (0.14, 0.075, 0.075),
            rot_euler=(0.0, 0.12, yaw_cam), bevel_width=0.006, bevel_segments=bseg, mat_idx=m["cast_iron"],
        )
        geo.add_cylinder_between(
            bm, (6.27, sy_cam * 0.94, zh + 0.19), (6.30, sy_cam * 0.89, zh + 0.185),
            r0=0.028, segs=12, bevel_caps=0.003, mat_idx=m["galvanized"],
        )
        geo.add_cylinder_between(
            bm, (6.295, sy_cam * 0.90, zh + 0.185), (6.308, sy_cam * 0.87, zh + 0.182),
            r0=0.020, segs=10, mat_idx=m["led_amber"] if sy_cam < 0 else m["led_green"],
        )

    # Devanador TIG hilo frío/caliente superior (Miller Blue + bobina cobre + tensor + conducto cuello de cisne)
    geo.add_beveled_box(
        bm, (6.08, 0.08, zh + 0.35), (0.24, 0.14, 0.20),
        bevel_width=0.008, bevel_segments=bseg, mat_idx=m["miller_blue"],
    )
    geo.add_cylinder_between(
        bm, (6.08, 0.16, zh + 0.35), (6.08, 0.24, zh + 0.35),
        r0=0.105, segs=18 if is_cin else 10, bevel_caps=0.005, mat_idx=m["copper"],
    )
    geo.add_cylinder_between(
        bm, (6.08, 0.23, zh + 0.35), (6.08, 0.26, zh + 0.35),
        r0=0.032, segs=12, bevel_caps=0.003, mat_idx=m["structural_steel"],
    )
    # Tensor de rodillos y conducto flexible hacia punta de soldadura
    geo.add_beveled_box(
        bm, (6.21, 0.08, zh + 0.30), (0.06, 0.08, 0.09),
        bevel_width=0.004, bevel_segments=1, mat_idx=m["galvanized"],
    )
    geo.add_catenary_hose(
        bm, (6.23, 0.08, zh + 0.28), (6.36, 0.03, zh + 0.08),
        sag=0.03, radius=0.011, segs_length=10 if is_cin else 6, segs_radial=8,
        add_fittings=True, mat_hose_idx=m["brass"], mat_fitting_idx=m["copper"],
    )

    # Rodillo planificador neumático inferior con cartelas de horquilla, cilindro JLG y racores SAE
    for sy_yoke in (-0.065, 0.065):
        geo.add_beveled_box(
            bm, (6.24, sy_yoke, zh - 0.18), (0.20, 0.022, 0.12),
            bevel_width=0.004, bevel_segments=1, mat_idx=m["structural_steel"],
        )
    geo.add_hydraulic_cylinder(
        bm, (6.11, 0.0, zh - 0.18), (6.31, 0.0, zh - 0.18),
        bore_radius=0.036, rod_radius=0.019, barrel_ratio=0.58,
        add_ports=True, add_clevis=False, segs=14 if is_cin else 8,
        mat_barrel_idx=m["jlg_orange"], mat_rod_idx=m["chrome_rod"],
        mat_collar_idx=m["cast_iron"], mat_brass_idx=m["brass"],
    )
    geo.add_cylinder_between(
        bm, (6.34, -0.052, zh - 0.18), (6.34, 0.052, zh - 0.18),
        r0=0.054, segs=18 if is_cin else 10, bevel_caps=0.006, mat_idx=m["chrome_rod"],
    )

    # Prensacables y mangueras flexibles de refrigeración y gas hacia boquilla
    for hy_off, hz_off in ((-0.10, 0.14), (0.10, 0.22)):
        geo.add_cylinder_between(
            bm, (5.88, hy_off, zh + hz_off), (5.93, hy_off, zh + hz_off),
            r0=0.022, segs=8, mat_idx=m["brass"],
        )
        geo.add_catenary_hose(
            bm, (5.92, hy_off, zh + hz_off), (6.18, hy_off * 0.55, zh + 0.10),
            sag=0.08, radius=0.013, segs_length=10 if is_cin else 6, segs_radial=8,
            add_fittings=True, mat_hose_idx=m["rubber_hose"], mat_fitting_idx=m["brass"],
        )

    obj = geo.finish_bmesh_to_object(
        "MCH_12_Laser_Planisher_Head", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=1.0,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_WeldHead_Pitch")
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
            "tail": (0.0, 0.0, 0.80),
            "roll_deg": 0.0,
            "parent": None,
        },
        {
            "name": "CTRL_Mast_BaseRotateZ",
            "head": (0.0, 0.0, 0.55),
            "tail": (0.0, 0.0, 2.00),
            "roll_deg": 0.0,
            "parent": "Root",
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (-180.0, 180.0), "z": (0.0, 0.0)},
        },
        {
            "name": "CTRL_Carriage_Z",
            "head": (0.75, 0.0, 14.50),
            "tail": (0.75, 0.0, 15.80),
            "roll_deg": 0.0,
            "parent": "CTRL_Mast_BaseRotateZ",
            "loc_limits_m": {"x": (0.0, 0.0), "y": (-12.50, 10.90), "z": (0.0, 0.0)},
        },
        {
            "name": "DragChain_Z_Loop",
            "head": (0.68, 0.72, 14.50),
            "tail": (0.68, 0.72, 15.50),
            "roll_deg": 0.0,
            "parent": "CTRL_Mast_BaseRotateZ",
        },
        {
            "name": "CTRL_Boom_ExtendX",
            "head": (0.95, 0.0, 14.50),
            "tail": (2.20, 0.0, 14.50),
            "roll_deg": 0.0,
            "parent": "CTRL_Carriage_Z",
            "loc_limits_m": {"x": (0.0, 0.0), "y": (-3.60, 1.10), "z": (0.0, 0.0)},
        },
        {
            "name": "Boom_Stage1_X",
            "head": (1.25, 0.0, 14.50),
            "tail": (2.25, 0.0, 14.50),
            "roll_deg": 0.0,
            "parent": "CTRL_Carriage_Z",
        },
        {
            "name": "CTRL_WeldHead_Pitch",
            "head": (6.04, 0.0, 14.50),
            "tail": (6.40, 0.0, 14.50),
            "roll_deg": 0.0,
            "parent": "CTRL_Boom_ExtendX",
            "rot_limits_deg": {"x": (-35.0, 35.0), "y": (0.0, 0.0), "z": (0.0, 0.0)},
        },
    ]
    arm_obj = geo.create_armature_rig(ARMATURE_NAME, bones_spec, coll, parent=root_obj)
    _add_copy_loc_y_constraint(arm_obj, "DragChain_Z_Loop", "CTRL_Carriage_Z", 0.5)
    _add_copy_loc_y_constraint(arm_obj, "Boom_Stage1_X", "CTRL_Boom_ExtendX", 0.5)

    parts = [
        _build_base_pedestal_skid(mats, m, coll, arm_obj, detail),
        _build_power_chiller_pedestal(mats, m, coll, arm_obj, detail),
        _build_slew_column_28m(mats, m, coll, arm_obj, detail),
        _build_crown_sheaves_ropes(mats, m, coll, arm_obj, detail),
        _build_caged_ladder_platforms(mats, m, coll, arm_obj, detail),
        _build_elevating_carriage(mats, m, coll, arm_obj, detail),
        _build_drag_chain_z(mats, m, coll, arm_obj, detail),
        _build_telescoping_boom_x(mats, m, coll, arm_obj, detail),
        _build_laser_planisher_head(mats, m, coll, arm_obj, detail),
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
