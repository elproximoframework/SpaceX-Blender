"""Builder paramétrico Cinema Hero & WebGL para MCH_38_forklift_coil_ram.

Carretilla elevadora pesada 16 t (Hyster H360HD2) con espolón forjado para bobinas 304L
(Ø 0.40 m x 2.44 m) y horquillas pesadas abatibles de 2.44 m para Starfactory y rollout GSE:
  - Envolvente nominal 1:1 métrica: 7.44 m (X) x 2.54 m (Y) x 3.57 m (Z), base Z = 0.00 m
  - Armature Rig_MCH_38: CTRL_RearAxle_Steer, CTRL_Mast_Tilt, CTRL_Carriage_LiftZ,
    CTRL_Attach_CoilRam_Forks (más ejes auxiliares Rear_Steer_L/R, Mast_Inner_Stage, Tilt_Cyl/Rod)
  - Chasis pesado con peldaños, contrapeso fundido esculpido, cabina ROPS/FOPS acristalada con
    interior, doble rueda motriz delantera (4x Ø 1.22 m), eje directriz trasero (2x Ø 1.18 m),
    mástil dúplex con cadenas/poleas/mangueras en catenaria, espolón activo y horquillas estibadas.

Uso CLI:
  blender --background --factory-startup --python build_MCH_38_forklift_coil_ram.py -- --profile BOTH --render-sheet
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

import audit_machinery_asset as audit  # noqa: E402
import config_paths  # noqa: E402
import machinery_geo_utils as geo  # noqa: E402
import machinery_pbr_kit as pbr  # noqa: E402

ASSET_ID = "MCH_38_forklift_coil_ram"
FAMILY = "W7"
ARMATURE_NAME = "Rig_MCH_38"
UV_SCALE = 0.5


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
    ap.add_argument(
        "--render-sheet",
        action="store_true",
        help="Renderizar hoja de contacto QA 2x2 tras generar CINEMA .blend (usa .blender_qa.lock).",
    )
    return ap.parse_args(list(argv))


def _tier_params(profile: str) -> Dict[str, int | float]:
    if profile.upper() == "WEBGL":
        return {
            "cyl_segs": 10,
            "wheel_segs": 16,
            "tread_lugs": 10,
            "hub_bolts": 8,
            "bevel_segs": 1,
            "hose_segs": 10,
            "hose_rad": 6,
            "chain_pitch": 0.16,
            "ram_segs": 18,
            "louver_count": 5,
            "bolt_detail": 0,
        }
    return {
        "cyl_segs": 20,
        "wheel_segs": 24,
        "tread_lugs": 18,
        "hub_bolts": 20,
        "bevel_segs": 2,
        "hose_segs": 16,
        "hose_rad": 8,
        "chain_pitch": 0.085,
        "ram_segs": 28,
        "louver_count": 10,
        "bolt_detail": 1,
    }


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


def _bind_mesh_deform_groups(
    obj: bpy.types.Object,
    arm_obj: bpy.types.Object,
    bone_names: Sequence[str],
) -> None:
    if len(obj.vertex_groups) != 0:
        raise RuntimeError(f"{obj.name} already has vertex_groups before _bind_mesh_deform_groups()")
    obj.parent = arm_obj
    obj.parent_type = "OBJECT"
    obj.matrix_parent_inverse = Matrix.Identity(4)
    for idx, bname in enumerate(bone_names):
        vg = obj.vertex_groups.new(name=bname)
        if vg.index != idx:
            raise RuntimeError(f"Vertex group index mismatch on {obj.name}: {bname} -> {vg.index} != {idx}")
    n_vg = len(obj.vertex_groups)
    bad = sum(
        1 for v in obj.data.vertices
        if len(v.groups) != 1 or abs(v.groups[0].weight - 1.0) > 1e-5 or v.groups[0].group >= n_vg
    )
    if bad:
        raise RuntimeError(f"{obj.name}: {bad} vertices with missing or non-unit deform weights")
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


def _add_damped_track_bone(
    arm_obj: bpy.types.Object,
    bone_name: str,
    target_bone: str,
) -> None:
    pb = arm_obj.pose.bones.get(bone_name)
    if pb is None:
        return
    con = pb.constraints.new(type="DAMPED_TRACK")
    con.target = arm_obj
    con.subtarget = target_bone
    con.track_axis = "TRACK_Y"


def _build_material_slots(profile: str) -> Tuple[List[bpy.types.Material], Dict[str, int]]:
    lib = pbr.build_machinery_materials(profile=profile)
    ordered_keys = [
        "liebherr_yellow",  # 0
        "spacex_slate",     # 1
        "cast_iron",        # 2
        "structural_steel", # 3
        "galvanized",       # 4
        "wire_rope",        # 5
        "chrome_rod",       # 6
        "brass",            # 7
        "rubber_tire",      # 8
        "rubber_hose",      # 9
        "foam_dark",        # 10
        "cab_glass",        # 11
        "hmi_screen",       # 12
        "led_amber",        # 13
        "led_red",          # 14
        "led_green",        # 15
        "hazard_stripes",   # 16
        "safety_sign",      # 17
        "wll_plate",        # 18
        "safety_red",       # 19
    ]
    mat_list = [lib[k] for k in ordered_keys]
    idx_map = {k: i for i, k in enumerate(ordered_keys)}
    return mat_list, idx_map


def _build_chassis_counterweight_hood(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    tp: Dict[str, int | float],
) -> bpy.types.Object:
    bm = bmesh.new()
    bseg = int(tp["bevel_segs"])
    cseg = int(tp["cyl_segs"])
    n_louvers = int(tp["louver_count"])

    # Bastidor principal de chapa soldada (altura libre 0.25 m, X ∈ [-2.50, +1.05] m)
    for ly in (-0.54, 0.54):
        geo.add_structural_beam(
            bm, (-2.55, ly, 0.56), (0.98, ly, 0.56),
            profile="RHS", height=0.46, width=0.20, web_t=0.020,
            bevel_width=0.008, mat_idx=m["spacex_slate"],
        )
    geo.add_beveled_box(
        bm, (-0.75, 0.0, 0.62), (3.45, 1.38, 0.68),
        bevel_width=0.018, bevel_segments=bseg, mat_idx=m["spacex_slate"],
    )
    # Pedestal / carenado motor e hidráulico bajo la cabina (elimina hueco Z = 0.94..1.50 m)
    geo.add_beveled_box(
        bm, (-0.48, 0.0, 1.22), (1.76, 1.28, 0.56),
        bevel_width=0.016, bevel_segments=bseg, mat_idx=m["spacex_slate"],
    )
    geo.add_beveled_box(
        bm, (0.36, 0.0, 1.15), (0.28, 1.18, 0.42),
        bevel_width=0.012, bevel_segments=1, mat_idx=m["cast_iron"],
    )

    # Carenado lateral amarillo y depósitos de combustible/hidráulico (X ∈ [-1.70, +0.35], Y = +-0.96)
    for sy in (-1.0, 1.0):
        # Tanque lateral amarillo
        geo.add_beveled_box(
            bm, (-0.72, sy * 0.94, 0.72), (1.72, 0.44, 0.78),
            bevel_width=0.025, bevel_segments=bseg, mat_idx=m["liebherr_yellow"],
        )
        # Tapa de llenado + indicador de nivel
        geo.add_cylinder_between(
            bm, (-0.30, sy * 1.04, 1.11), (-0.30, sy * 1.04, 1.16),
            r0=0.045, segs=12, bevel_caps=0.005, mat_idx=m["cast_iron"],
        )
        # 3 peldaños perforados antideslizantes y pasamanos tubulares de acceso a cabina
        for si in range(3):
            sz = 0.42 + si * 0.30
            sx = -0.30 - si * 0.08
            geo.add_beveled_box(
                bm, (sx, sy * 1.16, sz), (0.34, 0.14, 0.032),
                bevel_width=0.004, bevel_segments=1, mat_idx=m["galvanized"],
            )
        # Pasamanos tubulares de acceso
        geo.add_cylinder_between(
            bm, (-0.52, sy * 1.18, 0.95), (-0.52, sy * 1.18, 1.85),
            r0=0.018, segs=10, bevel_caps=0.003, mat_idx=m["spacex_slate"],
        )
        geo.add_cylinder_between(
            bm, (-0.52, sy * 1.18, 1.85), (-0.18, sy * 0.90, 1.85),
            r0=0.018, segs=10, bevel_caps=0.003, mat_idx=m["spacex_slate"],
        )
        # Guardabarros delantero sobre doble neumático
        geo.add_beveled_box(
            bm, (0.48, sy * 0.92, 1.32), (1.10, 0.66, 0.06),
            bevel_width=0.010, bevel_segments=bseg, mat_idx=m["spacex_slate"],
        )
        geo.add_beveled_box(
            bm, (0.04, sy * 0.92, 1.10), (0.08, 0.66, 0.48),
            rot_euler=(0.0, 0.38, 0.0), bevel_width=0.008, bevel_segments=1,
            mat_idx=m["spacex_slate"],
        )
        # Placa WLL 16T y señalización lateral
        geo.add_beveled_box(
            bm, (-1.15, sy * 1.165, 0.88), (0.38, 0.015, 0.16),
            bevel_width=0.002, bevel_segments=1, mat_idx=m["wll_plate"],
        )

    # Contrapeso trasero macizo fundido esculpido (X ∈ [-3.720, -2.350], Y ∈ [-1.20, +1.20], Z ∈ [0.26, 1.68])
    # Parte inferior central entre ruedas directrices (Y ∈ [-0.64, +0.64], Z = 0.26..1.24 m) -> libre paso de neumáticos Ø 1.18 m
    geo.add_beveled_box(
        bm, (-3.035, 0.0, 0.75), (1.37, 1.28, 0.98),
        bevel_width=0.075, bevel_segments=bseg, mat_idx=m["liebherr_yellow"],
    )
    # Bloque trasero tras las ruedas directrices (X ∈ [-3.720, -3.44], ancho completo 2.40 m)
    geo.add_beveled_box(
        bm, (-3.58, 0.0, 0.86), (0.28, 2.28, 1.16),
        bevel_width=0.060, bevel_segments=bseg, mat_idx=m["liebherr_yellow"],
    )
    # Corona superior del contrapeso por encima de los pasos de rueda (Z = 1.24..1.68 m, ancho total 2.40 m)
    geo.add_beveled_box(
        bm, (-3.035, 0.0, 1.46), (1.37, 2.40, 0.44),
        bevel_width=0.075, bevel_segments=max(2, bseg), mat_idx=m["liebherr_yellow"],
    )
    # Guardabarros traseros envolventes y franjas de seguridad / pilotos LED
    for sy in (-1.0, 1.0):
        geo.add_beveled_box(
            bm, (-2.82, sy * 0.98, 1.26), (1.18, 0.44, 0.06),
            bevel_width=0.010, bevel_segments=1, mat_idx=m["spacex_slate"],
        )
        # Franjas de advertencia traseras en esquinas del contrapeso
        geo.add_beveled_box(
            bm, (-3.705, sy * 0.86, 0.56), (0.025, 0.36, 0.32),
            bevel_width=0.004, bevel_segments=1, mat_idx=m["hazard_stripes"],
        )
        # Grupos ópticos LED traseros empotrados (rojo + ámbar)
        geo.add_beveled_box(
            bm, (-3.70, sy * 0.86, 1.38), (0.04, 0.24, 0.14),
            bevel_width=0.005, bevel_segments=1, mat_idx=m["cast_iron"],
        )
        geo.add_beveled_box(
            bm, (-3.715, sy * 0.91, 1.38), (0.02, 0.10, 0.09),
            bevel_width=0.002, bevel_segments=1, mat_idx=m["led_red"],
        )
        geo.add_beveled_box(
            bm, (-3.715, sy * 0.80, 1.38), (0.02, 0.08, 0.09),
            bevel_width=0.002, bevel_segments=1, mat_idx=m["led_amber"],
        )

    # Faldón inferior del contrapeso y bolsillo trasero con bulón rojo de remolque
    geo.add_beveled_box(
        bm, (-3.52, 0.0, 0.34), (0.36, 1.32, 0.22),
        bevel_width=0.025, bevel_segments=bseg, mat_idx=m["cast_iron"],
    )
    geo.add_beveled_box(
        bm, (-3.69, 0.0, 0.52), (0.08, 0.34, 0.24),
        bevel_width=0.006, bevel_segments=1, mat_idx=m["cast_iron"],
    )
    geo.add_cylinder_between(
        bm, (-3.69, 0.0, 0.42), (-3.69, 0.0, 0.66),
        r0=0.024, segs=12, bevel_caps=0.004, mat_idx=m["safety_red"],
    )

    # Rejilla trasera del radiador sobre el contrapeso
    geo.add_beveled_box(
        bm, (-3.66, 0.0, 1.24), (0.06, 0.98, 0.46),
        bevel_width=0.008, bevel_segments=1, mat_idx=m["cast_iron"],
    )
    for ri in range(n_louvers):
        rz = 1.06 + ri * (0.36 / max(1, n_louvers - 1))
        geo.add_beveled_box(
            bm, (-3.695, 0.0, rz), (0.018, 0.90, 0.018),
            bevel_width=0.002, bevel_segments=1, mat_idx=m["spacex_slate"],
        )

    # Capó motor superior inclinado (X ∈ [-2.45, -1.20], Z = 1.60..1.86 m)
    geo.add_beveled_box(
        bm, (-1.82, 0.0, 1.66), (1.30, 1.48, 0.34),
        rot_euler=(0.0, -0.06, 0.0), bevel_width=0.030, bevel_segments=bseg,
        mat_idx=m["liebherr_yellow"],
    )
    # Rejillas laterales capó + placa de seguridad
    for sy in (-1.0, 1.0):
        for li in range(n_louvers):
            lx = -2.28 + li * (0.86 / max(1, n_louvers - 1))
            geo.add_beveled_box(
                bm, (lx, sy * 0.742, 1.68), (0.024, 0.016, 0.16),
                bevel_width=0.002, bevel_segments=1, mat_idx=m["cast_iron"],
            )
    geo.add_beveled_box(
        bm, (-1.82, -0.75, 1.44), (0.28, 0.014, 0.14),
        bevel_width=0.002, bevel_segments=1, mat_idx=m["safety_sign"],
    )

    # Tubo de escape diésel vertical con silenciador y sombrerete + prefiltro ciclónico de admisión
    # Silenciador y protector térmico perforado (X = -1.62, Y = -0.62)
    geo.add_cylinder_between(
        bm, (-1.62, -0.62, 1.78), (-1.62, -0.62, 2.38),
        r0=0.085, segs=cseg, bevel_caps=0.010, mat_idx=m["cast_iron"],
    )
    geo.add_cylinder_between(
        bm, (-1.62, -0.62, 1.90), (-1.62, -0.62, 2.32),
        r0=0.098, segs=cseg, bevel_caps=0.005, mat_idx=m["galvanized"],
    )
    geo.add_cylinder_between(
        bm, (-1.62, -0.62, 2.38), (-1.62, -0.62, 2.86),
        r0=0.048, segs=cseg, bevel_caps=0.004, mat_idx=m["spacex_slate"],
    )
    # Sombrerete basculante en tope de escape
    geo.add_cylinder_between(
        bm, (-1.62, -0.62, 2.86), (-1.66, -0.62, 2.91),
        r0=0.056, segs=14, bevel_caps=0.004, mat_idx=m["galvanized"],
    )

    # Prefiltro ciclónico de aire (X = -1.55, Y = +0.58)
    geo.add_cylinder_between(
        bm, (-1.55, 0.58, 1.78), (-1.55, 0.58, 2.08),
        r0=0.052, segs=cseg, bevel_caps=0.004, mat_idx=m["spacex_slate"],
    )
    geo.add_cylinder_between(
        bm, (-1.55, 0.58, 2.08), (-1.55, 0.58, 2.24),
        r0=0.105, segs=cseg, bevel_caps=0.012, mat_idx=m["cast_iron"],
    )
    geo.add_cylinder_between(
        bm, (-1.55, 0.58, 2.24), (-1.55, 0.58, 2.28),
        r0=0.115, segs=cseg, bevel_caps=0.006, mat_idx=m["spacex_slate"],
    )

    # Orejetas delanteras en mamparo para cilindros de inclinación del mástil (X = -0.10, Y = +-0.64, Z = 1.38)
    for sy in (-0.64, 0.64):
        geo.add_beveled_box(
            bm, (-0.08, sy, 1.36), (0.20, 0.10, 0.18),
            bevel_width=0.008, bevel_segments=1, mat_idx=m["cast_iron"],
        )

    # Orejetas trunnion inferiores en eje delantero para pivote del mástil (X = +0.78, Y = +-0.58, Z = 0.55)
    for sy in (-0.575, 0.575):
        geo.add_beveled_box(
            bm, (0.76, sy, 0.55), (0.26, 0.18, 0.26),
            bevel_width=0.012, bevel_segments=1, mat_idx=m["cast_iron"],
        )
        geo.add_cylinder_between(
            bm, (0.78, sy - 0.11, 0.55), (0.78, sy + 0.11, 0.55),
            r0=0.048, segs=14, bevel_caps=0.005, mat_idx=m["chrome_rod"],
        )

    if int(tp["bolt_detail"]):
        for bx in (-2.40, -1.50, -0.60, 0.25):
            for by in (-0.98, 0.98):
                geo.add_hex_bolt(
                    bm, (bx, by, 1.115), normal=(0.0, 0.0, 1.0),
                    bolt_radius=0.014, head_height=0.012, mat_idx=m["galvanized"],
                )

    obj = geo.finish_bmesh_to_object(
        "MCH_38_Chassis_Counterweight_Hood", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=UV_SCALE,
    )
    _bind_mesh_to_bone(obj, arm_obj, "Root")
    return obj


def _build_front_dual_drive_axle(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    tp: Dict[str, int | float],
) -> bpy.types.Object:
    bm = bmesh.new()
    wsegs = int(tp["wheel_segs"])
    lugs = int(tp["tread_lugs"])
    cseg = int(tp["cyl_segs"])
    hbolts = int(tp["hub_bolts"])

    # Puente planetario delantero en X = +0.48 m, Z = 0.61 m
    geo.add_cylinder_between(
        bm, (0.48, -1.12, 0.61), (0.48, 1.12, 0.61),
        r0=0.14, segs=cseg, bevel_caps=0.010, mat_idx=m["cast_iron"],
    )
    # Carcasa diferencial central
    geo.add_cylinder_between(
        bm, (0.34, 0.0, 0.61), (0.62, 0.0, 0.61),
        r0=0.26, segs=cseg, bevel_caps=0.016, mat_idx=m["cast_iron"],
    )

    # 4 neumáticos delanteros (doble rueda por lado): Ø 1.22 m (R = 0.61 m), ancho 0.36 m
    # Y_inner = +-0.65 m, Y_outer = +-1.09 m -> caras exteriores en Y = +-1.270 m (ancho total 2.540 m exacto!)
    for wy in (-1.09, -0.65, 0.65, 1.09):
        sgn = -1.0 if wy < 0 else 1.0
        geo.add_wheel_tire_assembly(
            bm,
            center=(0.48, wy, 0.61),
            axis=(0.0, sgn, 0.0),
            outer_radius=0.61,
            width=0.36,
            rim_radius_ratio=0.52,
            tread_lugs=lugs,
            segs=wsegs,
            mat_tire_idx=m["rubber_tire"],
            mat_rim_idx=m["galvanized"],
            mat_bolt_idx=m["cast_iron"],
        )

    # Cubos reductores planetarios exteriores con corona de 20 pernos (dentro de Y = +-1.26 m)
    for sy in (-1.0, 1.0):
        geo.add_flanged_bolt_ring(
            bm,
            center=(0.48, sy * 1.21, 0.61),
            normal=(0.0, sy, 0.0),
            flange_od=0.44,
            flange_id=0.22,
            flange_thick=0.055,
            pcd=0.34,
            bolt_count=hbolts,
            bolt_radius=0.013,
            add_nuts=False,
            segs_ring=cseg,
            mat_flange_idx=m["cast_iron"],
            mat_bolt_idx=m["galvanized"],
        )
        geo.add_cylinder_between(
            bm, (0.48, sy * 1.18, 0.61), (0.48, sy * 1.255, 0.61),
            r0=0.11, segs=16, bevel_caps=0.008, mat_idx=m["spacex_slate"],
        )

    obj = geo.finish_bmesh_to_object(
        "MCH_38_Front_Dual_Drive_Axle_4x", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=UV_SCALE,
    )
    _bind_mesh_to_bone(obj, arm_obj, "Root")
    return obj


def _build_rear_steer_axle(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    tp: Dict[str, int | float],
) -> bpy.types.Object:
    bm = bmesh.new()
    wsegs = int(tp["wheel_segs"])
    lugs = int(tp["tread_lugs"])
    cseg = int(tp["cyl_segs"])
    dvert_lay = bm.verts.layers.deform.verify()
    bone_names = ("Root", "Rear_Steer_L", "Rear_Steer_R")
    bone_idx = {b: i for i, b in enumerate(bone_names)}

    def _mark(faces: Sequence[bmesh.types.BMFace], bname: str) -> None:
        gi = bone_idx[bname]
        for v in {vt for f in faces for vt in f.verts}:
            dv = v[dvert_lay]
            dv.clear()
            dv[gi] = 1.0

    # Puente directriz trasero oscilante en X = -2.82 m, Z = 0.59 m
    f_beam = geo.add_beveled_box(
        bm, (-2.82, 0.0, 0.59), (0.28, 1.38, 0.22),
        bevel_width=0.016, bevel_segments=1, mat_idx=m["cast_iron"],
    )
    _mark(f_beam, "Root")

    # Cilindro transversal hidráulico de dirección trasera con doble vástago
    f_cyl = geo.add_cylinder_between(
        bm, (-2.62, -0.34, 0.59), (-2.62, 0.34, 0.59),
        r0=0.068, segs=14, bevel_caps=0.006, mat_idx=m["spacex_slate"],
    )
    _mark(f_cyl, "Root")
    for sy in (-1.0, 1.0):
        f_rod = geo.add_cylinder_between(
            bm, (-2.62, sy * 0.34, 0.59), (-2.62, sy * 0.66, 0.59),
            r0=0.036, segs=12, bevel_caps=0.004, mat_idx=m["chrome_rod"],
        )
        _mark(f_rod, "Root")

    # 2 neumáticos directrices traseros (Ø 1.18 m -> R = 0.59 m, ancho 0.38 m, Y = +-0.92 m -> ext +-1.11 m)
    for wy, bname in ((-0.92, "Rear_Steer_L"), (0.92, "Rear_Steer_R")):
        sgn = -1.0 if wy < 0 else 1.0
        # Mangueta de pivote vertical + bieleta
        f_kn = geo.add_cylinder_between(
            bm, (-2.82, wy - sgn * 0.20, 0.42), (-2.82, wy - sgn * 0.20, 0.76),
            r0=0.065, segs=12, bevel_caps=0.006, mat_idx=m["cast_iron"],
        )
        _mark(f_kn, bname)
        f_arm = geo.add_beveled_box(
            bm, (-2.72, wy - sgn * 0.23, 0.59), (0.22, 0.08, 0.10),
            bevel_width=0.006, bevel_segments=1, mat_idx=m["cast_iron"],
        )
        _mark(f_arm, bname)
        f_whl = geo.add_wheel_tire_assembly(
            bm,
            center=(-2.82, wy, 0.59),
            axis=(0.0, sgn, 0.0),
            outer_radius=0.59,
            width=0.38,
            rim_radius_ratio=0.52,
            tread_lugs=lugs,
            segs=wsegs,
            mat_tire_idx=m["rubber_tire"],
            mat_rim_idx=m["galvanized"],
            mat_bolt_idx=m["cast_iron"],
        )
        _mark(f_whl, bname)
        f_cap = geo.add_cylinder_between(
            bm, (-2.82, wy + sgn * 0.14, 0.59), (-2.82, wy + sgn * 0.185, 0.59),
            r0=0.11, segs=cseg, bevel_caps=0.008, mat_idx=m["cast_iron"],
        )
        _mark(f_cap, bname)

    obj = geo.finish_bmesh_to_object(
        "MCH_38_Rear_Steer_Axle_2x", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=UV_SCALE,
    )
    _bind_mesh_deform_groups(obj, arm_obj, bone_names)
    return obj


def _build_enclosed_rops_cab(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    tp: Dict[str, int | float],
) -> bpy.types.Object:
    bm = bmesh.new()
    bseg = int(tp["bevel_segs"])
    cseg = int(tp["cyl_segs"])

    # Cabina ROPS/FOPS cerrada: X ∈ [-1.25, +0.35] m, Y ∈ [-0.66, +0.66] m, Z ∈ [1.45, 3.05] m (techo en 3.05 m exacto)
    # Piso de cabina y zócalo inferior
    geo.add_beveled_box(
        bm, (-0.45, 0.0, 1.49), (1.58, 1.30, 0.10),
        bevel_width=0.012, bevel_segments=bseg, mat_idx=m["spacex_slate"],
    )
    # Mamparo frontal inclinado inferior (cubre columna dirección)
    geo.add_beveled_box(
        bm, (0.28, 0.0, 1.80), (0.18, 1.24, 0.54),
        rot_euler=(0.0, -0.14, 0.0), bevel_width=0.010, bevel_segments=1,
        mat_idx=m["spacex_slate"],
    )
    # Techo FOPS protector superior (Z = 2.97..3.05 m)
    geo.add_beveled_box(
        bm, (-0.48, 0.0, 3.01), (1.56, 1.32, 0.08),
        bevel_width=0.014, bevel_segments=bseg, mat_idx=m["spacex_slate"],
    )

    # 4 pilares estructurales ROPS inclinados (delanteros +X, traseros -X)
    for sy in (-0.61, 0.61):
        # Pilar delantero
        geo.add_structural_beam(
            bm, (0.31, sy, 1.52), (0.22, sy, 3.00),
            profile="RHS", height=0.085, width=0.075, web_t=0.008,
            bevel_width=0.003, mat_idx=m["spacex_slate"],
        )
        # Pilar trasero
        geo.add_structural_beam(
            bm, (-1.21, sy, 1.52), (-1.21, sy, 3.00),
            profile="RHS", height=0.095, width=0.080, web_t=0.008,
            bevel_width=0.003, mat_idx=m["spacex_slate"],
        )
        # Travesaño inferior puerta lateral + tirador
        geo.add_beveled_box(
            bm, (-0.45, sy * 1.03, 1.82), (1.42, 0.06, 0.58),
            bevel_width=0.008, bevel_segments=1, mat_idx=m["spacex_slate"],
        )
        geo.add_beveled_box(
            bm, (-0.22, sy * 1.09, 1.98), (0.14, 0.03, 0.045),
            bevel_width=0.003, bevel_segments=1, mat_idx=m["chrome_rod"],
        )
        # Ventanilla lateral de vidrio templado (Z = 2.12..2.94 m)
        geo.add_beveled_box(
            bm, (-0.48, sy * 1.01, 2.53), (1.36, 0.020, 0.82),
            bevel_width=0.002, bevel_segments=1, mat_idx=m["cab_glass"],
        )

    # Parabrisas frontal inclinado de vidrio templado + limpiaparabrisas
    geo.add_beveled_box(
        bm, (0.26, 0.0, 2.48), (0.022, 1.18, 0.92),
        rot_euler=(0.0, -0.07, 0.0), bevel_width=0.002, bevel_segments=1,
        mat_idx=m["cab_glass"],
    )
    geo.add_cylinder_between(
        bm, (0.31, -0.18, 2.04), (0.25, 0.22, 2.74),
        r0=0.010, segs=8, mat_idx=m["cast_iron"],
    )

    # Luneta trasera de vidrio templado
    geo.add_beveled_box(
        bm, (-1.21, 0.0, 2.42), (0.022, 1.16, 1.04),
        bevel_width=0.002, bevel_segments=1, mat_idx=m["cab_glass"],
    )
    # Tablero trasero bajo luneta
    geo.add_beveled_box(
        bm, (-1.20, 0.0, 1.72), (0.06, 1.18, 0.36),
        bevel_width=0.006, bevel_segments=1, mat_idx=m["spacex_slate"],
    )

    # Interior de cabina: asiento con suspensión, volante, palancas hidráulicas y pantalla HMI
    geo.add_beveled_box(
        bm, (-0.62, 0.0, 1.72), (0.44, 0.46, 0.14),
        bevel_width=0.020, bevel_segments=1, mat_idx=m["foam_dark"],
    )
    geo.add_beveled_box(
        bm, (-0.82, 0.0, 2.04), (0.14, 0.44, 0.56),
        rot_euler=(0.0, -0.14, 0.0), bevel_width=0.022, bevel_segments=1,
        mat_idx=m["foam_dark"],
    )
    # Columna y volante
    geo.add_cylinder_between(
        bm, (0.12, 0.0, 1.62), (-0.14, 0.0, 2.18),
        r0=0.040, segs=12, bevel_caps=0.004, mat_idx=m["cast_iron"],
    )
    geo.add_cylinder_between(
        bm, (-0.14, 0.0, 2.18), (-0.16, 0.0, 2.21),
        r0=0.17, segs=16, bevel_caps=0.008, mat_idx=m["foam_dark"],
    )
    # Consola lateral derecha con 4 palancas hidráulicas y pantalla HMI
    geo.add_beveled_box(
        bm, (-0.18, -0.44, 1.92), (0.48, 0.22, 0.24),
        bevel_width=0.010, bevel_segments=1, mat_idx=m["cast_iron"],
    )
    for li in range(4):
        lx = -0.02 - li * 0.07
        geo.add_cylinder_between(
            bm, (lx, -0.42, 2.04), (lx + 0.04, -0.42, 2.20),
            r0=0.009, segs=8, mat_idx=m["chrome_rod"],
        )
        geo.add_cylinder_between(
            bm, (lx + 0.04, -0.42, 2.20), (lx + 0.04, -0.42, 2.24),
            r0=0.018, segs=10, bevel_caps=0.004, mat_idx=m["safety_red" if li == 0 else "foam_dark"],
        )
    geo.add_beveled_box(
        bm, (-0.34, -0.42, 2.06), (0.16, 0.12, 0.02),
        rot_euler=(0.0, 0.35, 0.0), bevel_width=0.002, bevel_segments=1,
        mat_idx=m["hmi_screen"],
    )

    # 4 focos de trabajo LED en techo + 2 espejos retrovisores + baliza estroboscópica ámbar (Z = 3.16 m)
    for lx, ly in ((0.28, -0.50), (0.28, 0.50), (-1.22, -0.48), (-1.22, 0.48)):
        geo.add_beveled_box(
            bm, (lx, ly, 3.07), (0.08, 0.14, 0.08),
            bevel_width=0.006, bevel_segments=1, mat_idx=m["cast_iron"],
        )
        face_x = lx + (0.042 if lx > 0 else -0.042)
        geo.add_beveled_box(
            bm, (face_x, ly, 3.07), (0.015, 0.11, 0.055),
            bevel_width=0.002, bevel_segments=1, mat_idx=m["hmi_screen"],
        )
    for sy in (-1.0, 1.0):
        geo.add_cylinder_between(
            bm, (0.22, sy * 0.64, 2.68), (0.28, sy * 0.86, 2.68),
            r0=0.012, segs=8, mat_idx=m["cast_iron"],
        )
        geo.add_beveled_box(
            bm, (0.28, sy * 0.88, 2.58), (0.04, 0.13, 0.24),
            bevel_width=0.005, bevel_segments=1, mat_idx=m["cast_iron"],
        )

    geo.add_cylinder_between(
        bm, (-1.05, 0.0, 3.05), (-1.05, 0.0, 3.09),
        r0=0.055, segs=cseg, bevel_caps=0.005, mat_idx=m["spacex_slate"],
    )
    geo.add_cylinder_between(
        bm, (-1.05, 0.0, 3.09), (-1.05, 0.0, 3.17),
        r0=0.045, segs=cseg, bevel_caps=0.008, mat_idx=m["led_amber"],
    )

    obj = geo.finish_bmesh_to_object(
        "MCH_38_Enclosed_ROPS_Cab", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=UV_SCALE,
    )
    _bind_mesh_to_bone(obj, arm_obj, "Root")
    return obj


def _build_tilt_cylinders_2x(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    tp: Dict[str, int | float],
) -> bpy.types.Object:
    bm = bmesh.new()
    cseg = int(tp["cyl_segs"])
    dvert_lay = bm.verts.layers.deform.verify()
    bone_names = ("Tilt_Cyl_L", "Tilt_Cyl_R", "Tilt_Rod_L", "Tilt_Rod_R")
    bone_idx = {b: i for i, b in enumerate(bone_names)}

    def _mark(faces: Sequence[bmesh.types.BMFace], bname: str) -> None:
        gi = bone_idx[bname]
        for v in {vt for f in faces for vt in f.verts}:
            dv = v[dvert_lay]
            dv.clear()
            dv[gi] = 1.0

    # Cilindros de inclinación del mástil: mamparo (-0.10, +-0.64, 1.38) -> orejeta mástil (+0.78, +-0.64, 1.62)
    for side, sy in (("L", -0.64), ("R", 0.64)):
        p0 = Vector((-0.10, sy, 1.38))
        p1 = Vector((0.78, sy, 1.62))
        dir_v = (p1 - p0).normalized()
        b_end = p0 + dir_v * 0.56

        f_bar = geo.add_cylinder_between(
            bm, tuple(p0), tuple(b_end),
            r0=0.072, segs=cseg, bevel_caps=0.008, mat_idx=m["liebherr_yellow"],
        )
        _mark(f_bar, f"Tilt_Cyl_{side}")
        f_col = geo.add_cylinder_between(
            bm, tuple(b_end - dir_v * 0.06), tuple(b_end + dir_v * 0.04),
            r0=0.082, segs=cseg, bevel_caps=0.005, mat_idx=m["cast_iron"],
        )
        _mark(f_col, f"Tilt_Cyl_{side}")
        f_port = geo.add_cylinder_between(
            bm, tuple(p0 + dir_v * 0.14), tuple(p0 + dir_v * 0.14 + Vector((0, 0, 0.095))),
            r0=0.018, segs=6, bevel_caps=0.002, mat_idx=m["brass"],
        )
        _mark(f_port, f"Tilt_Cyl_{side}")

        f_rod = geo.add_cylinder_between(
            bm, tuple(p1), tuple(p0 + dir_v * 0.24),
            r0=0.044, segs=cseg, bevel_caps=0.005, mat_idx=m["chrome_rod"],
        )
        _mark(f_rod, f"Tilt_Rod_{side}")
        f_eye = geo.add_cylinder_between(
            bm, tuple(p1 - Vector((0, 0.05, 0))), tuple(p1 + Vector((0, 0.05, 0))),
            r0=0.055, segs=12, bevel_caps=0.004, mat_idx=m["cast_iron"],
        )
        _mark(f_eye, f"Tilt_Rod_{side}")

    obj = geo.finish_bmesh_to_object(
        "MCH_38_Tilt_Cylinders_2x", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=UV_SCALE,
    )
    _bind_mesh_deform_groups(obj, arm_obj, bone_names)
    return obj


def _build_duplex_mast_and_cylinders(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    tp: Dict[str, int | float],
) -> bpy.types.Object:
    bm = bmesh.new()
    bseg = int(tp["bevel_segs"])
    cseg = int(tp["cyl_segs"])
    hseg = int(tp["hose_segs"])
    hrad = int(tp["hose_rad"])
    ch_pitch = float(tp["chain_pitch"])

    dvert_lay = bm.verts.layers.deform.verify()
    bone_names = ("CTRL_Mast_Tilt", "Mast_Inner_Stage")
    bone_idx = {b: i for i, b in enumerate(bone_names)}

    def _mark(faces: Sequence[bmesh.types.BMFace], bname: str) -> None:
        gi = bone_idx[bname]
        for v in {vt for f in faces for vt in f.verts}:
            dv = v[dvert_lay]
            dv.clear()
            dv[gi] = 1.0

    # Mástil exterior fijo inclinable (CTRL_Mast_Tilt): dos columnas I (0.26 x 0.14 m) en Y = +-0.575 m (1.15 m entre centros)
    # Z ∈ [0.25, 3.570 m] exacto!
    for sy in (-0.575, 0.575):
        f_beam = geo.add_structural_beam(
            bm, (0.86, sy, 0.25), (0.86, sy, 3.570),
            profile="I", height=0.26, width=0.14, web_t=0.018, flange_t=0.022,
            bevel_width=0.003, mat_idx=m["spacex_slate"],
        )
        _mark(f_beam, "CTRL_Mast_Tilt")

        # Orejetas para cilindros de inclinación en Y = +-0.64 m, Z = 1.62 m
        f_ear = geo.add_beveled_box(
            bm, (0.78, sy * 1.11, 1.62), (0.18, 0.09, 0.16),
            bevel_width=0.008, bevel_segments=1, mat_idx=m["cast_iron"],
        )
        _mark(f_ear, "CTRL_Mast_Tilt")

        # Cilindros principales de elevación (camisas en mástil exterior)
        f_lbar = geo.add_cylinder_between(
            bm, (0.74, sy * 0.78, 0.34), (0.74, sy * 0.78, 3.12),
            r0=0.080, segs=cseg, bevel_caps=0.008, mat_idx=m["liebherr_yellow"],
        )
        _mark(f_lbar, "CTRL_Mast_Tilt")
        f_lcol = geo.add_cylinder_between(
            bm, (0.74, sy * 0.78, 3.04), (0.74, sy * 0.78, 3.16),
            r0=0.090, segs=cseg, bevel_caps=0.006, mat_idx=m["cast_iron"],
        )
        _mark(f_lcol, "CTRL_Mast_Tilt")

    # Travesaños soldados del mástil exterior
    for tz in (0.42, 1.55, 2.55, 3.46):
        f_tie = geo.add_beveled_box(
            bm, (0.82, 0.0, tz), (0.14, 1.15, 0.14),
            bevel_width=0.006, bevel_segments=bseg, mat_idx=m["spacex_slate"],
        )
        _mark(f_tie, "CTRL_Mast_Tilt")

    # Etapa telescópica interna (Mast_Inner_Stage, relación 2:1): dos perfiles I anidados + vástagos + poleas + cadenas
    for sy in (-0.42, 0.42):
        f_in = geo.add_structural_beam(
            bm, (0.94, sy, 0.32), (0.94, sy, 3.53),
            profile="I", height=0.22, width=0.12, web_t=0.015, flange_t=0.020,
            bevel_width=0.003, mat_idx=m["liebherr_yellow"],
        )
        _mark(f_in, "Mast_Inner_Stage")

        # Vástagos cromados principales
        f_lrod = geo.add_cylinder_between(
            bm, (0.74, sy * 1.07, 3.14), (0.74, sy * 1.07, 3.46),
            r0=0.050, segs=cseg, bevel_caps=0.006, mat_idx=m["chrome_rod"],
        )
        _mark(f_lrod, "Mast_Inner_Stage")

        # Poleas superiores acanaladas para cadenas de izado (Ø 0.26 m)
        f_shv = geo.add_gear_or_sprocket(
            bm, center=(0.94, sy, 3.40), axis=(0.0, 1.0, 0.0),
            pitch_radius=0.12, teeth=12, thickness=0.07, bore_radius=0.032, hub_radius=0.06,
            is_sprocket=True, mat_idx=m["cast_iron"],
        )
        _mark(f_shv, "Mast_Inner_Stage")

        # Cadena articulada de placas (leaf chain) sobre mástil
        f_chn = geo.add_drag_chain(
            bm,
            [(0.86, sy, 1.25), (0.86, sy, 3.36), (1.03, sy, 3.36), (1.03, sy, 1.38)],
            width=0.065, height=0.032, link_pitch=ch_pitch,
            up_hint=(1.0, 0.0, 0.0),
            mat_body_idx=m["wire_rope"], mat_pin_idx=m["galvanized"],
        )
        _mark(f_chn, "Mast_Inner_Stage")

    # Travesaño superior de etapa interna
    f_itop = geo.add_beveled_box(
        bm, (0.90, 0.0, 3.46), (0.16, 0.96, 0.14),
        bevel_width=0.008, bevel_segments=1, mat_idx=m["liebherr_yellow"],
    )
    _mark(f_itop, "Mast_Inner_Stage")

    # Mangueras hidráulicas en catenaria sobre el mástil con racores SAE
    for hy in (-0.18, 0.18):
        f_hose = geo.add_catenary_hose(
            bm,
            (0.76, hy, 0.72), (1.04, hy, 1.38),
            sag=-1.65, radius=0.018, segs_length=hseg, segs_radial=hrad,
            add_fittings=True, mat_hose_idx=m["rubber_hose"], mat_fitting_idx=m["brass"],
        )
        _mark(f_hose, "Mast_Inner_Stage")

    obj = geo.finish_bmesh_to_object(
        "MCH_38_Duplex_Mast_And_Cylinders", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=UV_SCALE,
    )
    _bind_mesh_deform_groups(obj, arm_obj, bone_names)
    return obj


def _build_carriage_and_attachments(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    tp: Dict[str, int | float],
) -> List[bpy.types.Object]:
    bseg = int(tp["bevel_segs"])
    cseg = int(tp["cyl_segs"])
    rseg = int(tp["ram_segs"])

    # 1. Carro ITA Clase IV (CTRL_Carriage_LiftZ): 2.30 m ancho x 1.28 m alto, cara frontal en X = +1.28 m
    bm_car = bmesh.new()
    # Placa principal del carro y barras portahorquillas superior/inferior
    geo.add_beveled_box(
        bm_car, (1.16, 0.0, 0.86), (0.16, 2.28, 0.92),
        bevel_width=0.012, bevel_segments=bseg, mat_idx=m["spacex_slate"],
    )
    # Vigas superiores/inferiores de carro + ejes cilíndricos para horquillas abatibles (Y ∈ [-1.14, +1.14])
    for bz in (0.48, 1.24):
        geo.add_beveled_box(
            bm_car, (1.22, 0.0, bz), (0.12, 2.30, 0.14),
            bevel_width=0.008, bevel_segments=1, mat_idx=m["liebherr_yellow"],
        )
    geo.add_cylinder_between(
        bm_car, (1.24, -1.14, 1.36), (1.24, 1.14, 1.36),
        r0=0.042, segs=cseg, bevel_caps=0.004, mat_idx=m["chrome_rod"],
    )
    geo.add_cylinder_between(
        bm_car, (1.24, -1.14, 0.42), (1.24, 1.14, 0.42),
        r0=0.036, segs=cseg, bevel_caps=0.004, mat_idx=m["chrome_rod"],
    )
    # Respaldo protector de carga superior
    for ry in (-1.05, -0.55, 0.55, 1.05):
        geo.add_structural_beam(
            bm_car, (1.14, ry, 1.30), (1.14, ry, 1.98),
            profile="RHS", height=0.065, width=0.045, web_t=0.006,
            bevel_width=0.002, mat_idx=m["spacex_slate"],
        )
    geo.add_beveled_box(
        bm_car, (1.14, 0.0, 1.98), (0.06, 2.16, 0.08),
        bevel_width=0.005, bevel_segments=1, mat_idx=m["spacex_slate"],
    )
    # Rodillos guía traseros del carro en canales del mástil
    for rz in (0.42, 1.26):
        for ry in (-0.42, 0.42):
            geo.add_cylinder_between(
                bm_car, (1.01, ry - 0.04, rz), (1.01, ry + 0.04, rz),
                r0=0.065, segs=14, bevel_caps=0.006, mat_idx=m["cast_iron"],
            )
    # Cilindro hidráulico de desplazamiento lateral (sideshift)
    geo.add_hydraulic_cylinder(
        bm_car, (1.10, -0.52, 0.86), (1.10, 0.52, 0.86),
        bore_radius=0.052, rod_radius=0.030, barrel_ratio=0.55,
        add_ports=True, add_clevis=True, segs=12,
        mat_barrel_idx=m["liebherr_yellow"], mat_rod_idx=m["chrome_rod"],
        mat_collar_idx=m["cast_iron"], mat_brass_idx=m["brass"],
    )
    # Placa WLL 16T frontal en carro
    geo.add_beveled_box(
        bm_car, (1.265, -0.52, 0.88), (0.015, 0.28, 0.14),
        bevel_width=0.002, bevel_segments=1, mat_idx=m["wll_plate"],
    )

    obj_car = geo.finish_bmesh_to_object(
        "MCH_38_Carriage_ITA_ClassIV", bm_car, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=UV_SCALE,
    )
    _bind_mesh_to_bone(obj_car, arm_obj, "CTRL_Carriage_LiftZ")

    # 2. Espolón forjado activo para bobinas 304L (CTRL_Attach_CoilRam_Forks)
    # Ø = 0.40 m (R = 0.20 m <= 0.50 m < 0.62 m), longitud 2.44 m (X = +1.28..+3.72 m exactos!), centrado (Y=0.0, Z=0.925 m)
    bm_ram = bmesh.new()
    # Placa trasera empernada al carro + cartelas de refuerzo amarillas
    geo.add_beveled_box(
        bm_ram, (1.33, 0.0, 0.925), (0.10, 0.64, 0.72),
        bevel_width=0.010, bevel_segments=bseg, mat_idx=m["liebherr_yellow"],
    )
    for sy in (-0.23, 0.23):
        geo.add_beveled_box(
            bm_ram, (1.53, sy, 0.925), (0.34, 0.045, 0.52),
            bevel_width=0.006, bevel_segments=1, mat_idx=m["liebherr_yellow"],
        )
    # Fuste cilíndrico macizo forjado Ø 0.40 m (X = +1.36..+3.48 m) + punta cónica redondeada (X = +3.48..+3.720 m)
    geo.add_cylinder_between(
        bm_ram, (1.36, 0.0, 0.925), (3.48, 0.0, 0.925),
        r0=0.200, r1=0.200, segs=rseg, bevel_caps=0.012, mat_idx=m["structural_steel"],
    )
    geo.add_cylinder_between(
        bm_ram, (3.48, 0.0, 0.925), (3.720, 0.0, 0.925),
        r0=0.200, r1=0.115, segs=rseg, bevel_caps=0.018, mat_idx=m["structural_steel"],
    )
    # Banda de advertencia amarilla en el tramo de entrada de bobina + anillo tope trasero delante de cartelas
    geo.add_cylinder_between(
        bm_ram, (3.28, 0.0, 0.925), (3.40, 0.0, 0.925),
        r0=0.202, segs=rseg, bevel_caps=0.003, mat_idx=m["hazard_stripes"],
    )
    geo.add_cylinder_between(
        bm_ram, (1.70, 0.0, 0.925), (1.76, 0.0, 0.925),
        r0=0.245, segs=rseg, bevel_caps=0.008, mat_idx=m["cast_iron"],
    )
    if int(tp["bolt_detail"]):
        for bz in (0.64, 1.21):
            for by in (-0.25, 0.25):
                geo.add_hex_bolt(
                    bm_ram, (1.385, by, bz), normal=(1.0, 0.0, 0.0),
                    bolt_radius=0.016, head_height=0.014, mat_idx=m["galvanized"],
                )

    obj_ram = geo.finish_bmesh_to_object(
        "MCH_38_Attach_CoilRam", bm_ram, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=UV_SCALE,
    )
    _bind_mesh_to_bone(obj_ram, arm_obj, "CTRL_Attach_CoilRam_Forks")

    # 3. Dos horquillas pesadas de 2.44 m estibadas verticalmente en soportes abatibles (Y = +-0.88 m, Z = 0.65..3.09 m)
    # Asentadas sobre las barras del carro (X = 1.24..1.38 m) sin intersecar el carro ni el espolón central
    bm_forks = bmesh.new()
    for fy in (-0.88, 0.88):
        # Soporte articulado superior abrazando la barra de carro (X = 1.24, Z = 1.36 m) con bulón rojo
        geo.add_beveled_box(
            bm_forks, (1.28, fy, 1.36), (0.18, 0.24, 0.16),
            bevel_width=0.008, bevel_segments=1, mat_idx=m["cast_iron"],
        )
        geo.add_cylinder_between(
            bm_forks, (1.24, fy - 0.16, 1.36), (1.24, fy + 0.16, 1.36),
            r0=0.036, segs=12, bevel_caps=0.004, mat_idx=m["safety_red"],
        )
        # Soporte de bloqueo inferior contra barra del carro (Z = 0.42..0.68 m)
        geo.add_beveled_box(
            bm_forks, (1.29, fy, 0.56), (0.14, 0.20, 0.22),
            bevel_width=0.006, bevel_segments=1, mat_idx=m["cast_iron"],
        )
        # Talón forjado y pala vertical de 2.44 m en X = 1.355 m (X ∈ [1.31, 1.40], Z = 0.65..3.09 m)
        geo.add_beveled_box(
            bm_forks, (1.355, fy, 1.87), (0.09, 0.22, 2.44),
            bevel_width=0.008, bevel_segments=bseg, mat_idx=m["structural_steel"],
        )
        # Punta afilada en extremo superior de pala + banda de seguridad
        geo.add_beveled_box(
            bm_forks, (1.355, fy, 2.98), (0.075, 0.20, 0.20),
            bevel_width=0.006, bevel_segments=1, mat_idx=m["hazard_stripes"],
        )

    obj_forks = geo.finish_bmesh_to_object(
        "MCH_38_Attach_Forks_Stowed", bm_forks, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=UV_SCALE,
    )
    _bind_mesh_to_bone(obj_forks, arm_obj, "CTRL_Carriage_LiftZ")

    return [obj_car, obj_ram, obj_forks]


def build_asset(profile: str = "CINEMA") -> Tuple[bpy.types.Collection, bpy.types.Object, int]:
    p_upper = profile.upper()
    tp = _tier_params(p_upper)

    geo.setup_metric_scene(clear_scene=True)
    coll, root_obj = geo.create_asset_hierarchy(ASSET_ID, clear_existing=True)
    mats, m = _build_material_slots(profile=p_upper)

    bones_spec = [
        {"name": "Root", "head": (0.0, 0.0, 0.0), "tail": (0.0, 0.0, 0.60), "roll_deg": 0.0, "parent": None},
        {
            "name": "CTRL_RearAxle_Steer",
            "head": (-2.82, 0.0, 0.59),
            "tail": (-2.82, 0.0, 0.99),
            "roll_deg": 0.0,
            "parent": "Root",
            "use_deform": False,
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (-68.0, 68.0), "z": (0.0, 0.0)},
        },
        {"name": "Rear_Steer_L", "head": (-2.82, -0.92, 0.59), "tail": (-2.82, -0.92, 0.94), "roll_deg": 0.0, "parent": "Root"},
        {"name": "Rear_Steer_R", "head": (-2.82,  0.92, 0.59), "tail": (-2.82,  0.92, 0.94), "roll_deg": 0.0, "parent": "Root"},
        {
            "name": "CTRL_Mast_Tilt",
            "head": (0.78, 0.0, 0.55),
            "tail": (0.78, 0.0, 1.35),
            "roll_deg": 180.0,
            "parent": "Root",
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (-12.0, 15.0)},
        },
        {
            "name": "CTRL_Carriage_LiftZ",
            "head": (1.17, 0.0, 0.84),
            "tail": (1.17, 0.0, 1.44),
            "roll_deg": 0.0,
            "parent": "CTRL_Mast_Tilt",
            "loc_limits_m": {"x": (0.0, 0.0), "y": (0.0, 2.80), "z": (0.0, 0.0)},
        },
        {
            "name": "Mast_Inner_Stage",
            "head": (0.90, 0.0, 0.84),
            "tail": (0.90, 0.0, 1.44),
            "roll_deg": 0.0,
            "parent": "CTRL_Mast_Tilt",
        },
        {
            "name": "CTRL_Attach_CoilRam_Forks",
            "head": (1.28, 0.0, 0.925),
            "tail": (1.98, 0.0, 0.925),
            "roll_deg": 0.0,
            "parent": "CTRL_Carriage_LiftZ",
            "loc_limits_m": {"x": (-0.15, 0.15), "y": (0.0, 0.0), "z": (0.0, 0.0)},
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (-180.0, 180.0), "z": (0.0, 0.0)},
        },
        # Cilindros hidráulicos de inclinación con DAMPED_TRACK sin ciclos
        {"name": "Tilt_Target_Base_L", "head": (-0.10, -0.64, 1.38), "tail": (-0.10, -0.64, 1.50), "roll_deg": 0.0, "parent": "Root", "use_deform": False},
        {"name": "Tilt_Target_Base_R", "head": (-0.10,  0.64, 1.38), "tail": (-0.10,  0.64, 1.50), "roll_deg": 0.0, "parent": "Root", "use_deform": False},
        {"name": "Tilt_Target_Mast_L", "head": (0.78, -0.64, 1.62), "tail": (0.78, -0.64, 1.74), "roll_deg": 0.0, "parent": "CTRL_Mast_Tilt", "use_deform": False},
        {"name": "Tilt_Target_Mast_R", "head": (0.78,  0.64, 1.62), "tail": (0.78,  0.64, 1.74), "roll_deg": 0.0, "parent": "CTRL_Mast_Tilt", "use_deform": False},
        {"name": "Tilt_Cyl_L", "head": (-0.10, -0.64, 1.38), "tail": (0.78, -0.64, 1.62), "roll_deg": 0.0, "parent": "Root"},
        {"name": "Tilt_Cyl_R", "head": (-0.10,  0.64, 1.38), "tail": (0.78,  0.64, 1.62), "roll_deg": 0.0, "parent": "Root"},
        {"name": "Tilt_Rod_L", "head": (0.78, -0.64, 1.62), "tail": (-0.10, -0.64, 1.38), "roll_deg": 0.0, "parent": "CTRL_Mast_Tilt"},
        {"name": "Tilt_Rod_R", "head": (0.78,  0.64, 1.62), "tail": (-0.10,  0.64, 1.38), "roll_deg": 0.0, "parent": "CTRL_Mast_Tilt"},
    ]

    arm_obj = geo.create_armature_rig(ARMATURE_NAME, bones_spec, coll, parent=root_obj)
    _add_copy_rot_y_constraint(arm_obj, "Rear_Steer_L", "CTRL_RearAxle_Steer", 1.0)
    _add_copy_rot_y_constraint(arm_obj, "Rear_Steer_R", "CTRL_RearAxle_Steer", 1.0)
    _add_copy_loc_y_constraint(arm_obj, "Mast_Inner_Stage", "CTRL_Carriage_LiftZ", 0.5)
    _add_damped_track_bone(arm_obj, "Tilt_Cyl_L", "Tilt_Target_Mast_L")
    _add_damped_track_bone(arm_obj, "Tilt_Cyl_R", "Tilt_Target_Mast_R")
    _add_damped_track_bone(arm_obj, "Tilt_Rod_L", "Tilt_Target_Base_L")
    _add_damped_track_bone(arm_obj, "Tilt_Rod_R", "Tilt_Target_Base_R")

    parts = [
        _build_chassis_counterweight_hood(mats, m, coll, arm_obj, tp),
        _build_front_dual_drive_axle(mats, m, coll, arm_obj, tp),
        _build_rear_steer_axle(mats, m, coll, arm_obj, tp),
        _build_enclosed_rops_cab(mats, m, coll, arm_obj, tp),
        _build_tilt_cylinders_2x(mats, m, coll, arm_obj, tp),
        _build_duplex_mast_and_cylinders(mats, m, coll, arm_obj, tp),
    ]
    parts.extend(_build_carriage_and_attachments(mats, m, coll, arm_obj, tp))

    geo.ground_asset_to_z0(root_obj)
    pbr.deduplicate_materials(parts)
    for obj in parts:
        geo.ensure_mesh_uvs(obj, method="BOX", scale=UV_SCALE)

    for obj in parts:
        n_vg = len(obj.vertex_groups)
        for v in obj.data.vertices:
            w_sum = sum(g.weight for g in v.groups)
            if abs(w_sum - 1.0) > 1e-4 or any(g.group >= n_vg for g in v.groups):
                raise RuntimeError(
                    f"Vertex weight invariant failed on {obj.name} v[{v.index}]: sum={w_sum:.6f}, n_vg={n_vg}"
                )

    bpy.context.view_layer.update()
    total_tris = sum(sum(max(1, len(p.vertices) - 2) for p in o.data.polygons) for o in parts)
    return coll, root_obj, total_tris


def main() -> int:
    args = _parse_args(sys.argv)
    prof = args.profile.upper()
    spec_path = Path(config_paths.get_machinery_dossier_dir(ASSET_ID)) / "spec_3d.json"

    if prof in ("CINEMA", "BOTH"):
        coll, root, tris_b = build_asset(profile="CINEMA")
        bounds = geo.compute_hierarchy_bounds(root)
        blend_path = Path(config_paths.get_machinery_blend_path(ASSET_ID, FAMILY))
        blend_path.parent.mkdir(parents=True, exist_ok=True)
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
        print(
            f"[{ASSET_ID}][CINEMA] saved={blend_path} tris={tris_b} "
            f"bbox={tuple(round(v, 4) for v in bounds['size'])} min_z={bounds['min'][2]:.4f}"
        )
        if spec_path.exists():
            rep = audit.audit_blend_against_spec(spec_path)
            print(f"[{ASSET_ID}][AUDIT] status={rep['status']} tris={rep['triangles_perfil_b']} uv={rep['uv_pct']}% errs={rep['errors']}")
            if rep["status"] != "PASS":
                raise RuntimeError(f"Audit FAIL for {ASSET_ID}: {rep['errors']}")
            if args.render_sheet:
                sheet_p = audit.render_qa_contact_sheet(spec_path)
                print(f"[{ASSET_ID}][QA_SHEET] saved={sheet_p}")

    if prof in ("WEBGL", "BOTH"):
        coll, root, tris_a = build_asset(profile="WEBGL")
        if tris_a >= 57000:
            ratio = max(0.40, min(0.95, 52000.0 / float(tris_a)))
            for mo in [o for o in coll.all_objects if o.type == "MESH"]:
                if len(mo.data.polygons) > 200:
                    mod = mo.modifiers.new(name="_WebGL_LOD", type="DECIMATE")
                    mod.ratio = ratio
                    bpy.context.view_layer.objects.active = mo
                    bpy.ops.object.modifier_apply(modifier=mod.name)
            tris_a = sum(sum(max(1, len(p.vertices) - 2) for p in o.data.polygons) for o in coll.all_objects if o.type == "MESH")

        pbr.clamp_materials_for_webgl()
        pbr.deduplicate_materials([o for o in coll.all_objects if o.type == "MESH"])
        bounds = geo.compute_hierarchy_bounds(root)
        glb_path = Path(config_paths.get_machinery_glb_path(ASSET_ID))
        glb_path.parent.mkdir(parents=True, exist_ok=True)

        bpy.ops.object.select_all(action="DESELECT")
        for o in coll.all_objects:
            if o.type == "MESH" and not o.hide_get():
                o.select_set(True)
        bpy.context.view_layer.objects.active = root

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
        print(
            f"[{ASSET_ID}][WEBGL] exported={glb_path} tris={tris_a} "
            f"bbox={tuple(round(v, 4) for v in bounds['size'])} min_z={bounds['min'][2]:.4f}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
