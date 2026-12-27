"""Builder paramétrico Cinema Hero & WebGL para MCH_37_scissor_lift_genie.

Plataforma elevadora de tijera todoterreno (Genie GS-4069 RT) para acceso en altura
alrededor de anillos 304L, barriletes, domos y montaje Raptor en Starfactory, MegaBay 1/2
y rollout GSE:
  - Envolvente replegada 1:1 métrica: 3.12 m (X) x 1.75 m (Y) x 2.74 m (Z), base Z = 0.00 m
  - Armature Rig_MCH_37: CTRL_Scissor_LiftZ, CTRL_Deck_ExtendX, CTRL_Stabilizers_4, CTRL_Wheels_Steer
  - Pantógrafo tijera 5 etapas, 4 estabilizadores hidráulicos de esquina, tren 4x4 RT Ø 0.66 m,
    armarios laterales abatibles, escalera trasera y consola colgante con cable espiralado.

Uso CLI:
  blender --background --factory-startup --python build_MCH_37_scissor_lift_genie.py -- --profile BOTH --render-sheet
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

ASSET_ID = "MCH_37_scissor_lift_genie"
FAMILY = "W7"
ARMATURE_NAME = "Rig_MCH_37"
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
            "tread_lugs": 12,
            "bevel_segs": 1,
            "hose_segs": 8,
            "hose_rad": 6,
            "bolt_detail": 0,
            "louver_count": 5,
            "deck_ribs": 7,
        }
    return {
        "cyl_segs": 12,
        "wheel_segs": 18,
        "tread_lugs": 14,
        "bevel_segs": 1,
        "hose_segs": 8,
        "hose_rad": 6,
        "bolt_detail": 1,
        "louver_count": 6,
        "deck_ribs": 10,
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


def _mark_faces_deform(
    deform_lay: bmesh.types.BMLayerItem,
    bone_to_gid: Dict[str, int],
    faces: Sequence[bmesh.types.BMFace],
    bone_weights: Dict[str, float],
) -> None:
    filtered = [(bone_to_gid[b], float(w)) for b, w in bone_weights.items() if float(w) > 1e-6]
    total_w = sum(w for _, w in filtered)
    if total_w <= 1e-6:
        return
    norm_pairs = [(gid, w / total_w) for gid, w in filtered]
    verts = {v for f in faces for v in f.verts}
    for v in verts:
        dv = v[deform_lay]
        dv.clear()
        for gid, w in norm_pairs:
            dv[gid] = w


def _mark_verts_deform_fn(
    deform_lay: bmesh.types.BMLayerItem,
    bone_to_gid: Dict[str, int],
    faces: Sequence[bmesh.types.BMFace],
    weight_fn,
) -> None:
    verts = {v for f in faces for v in f.verts}
    for v in verts:
        bw = weight_fn(v)
        filtered = [(bone_to_gid[b], float(w)) for b, w in bw.items() if float(w) > 1e-6]
        total_w = sum(w for _, w in filtered)
        if total_w <= 1e-6:
            continue
        dv = v[deform_lay]
        dv.clear()
        for gid, w in filtered:
            dv[gid] = w / total_w


def _bind_mesh_from_deform_layer(
    obj: bpy.types.Object,
    arm_obj: bpy.types.Object,
    bone_order: Sequence[str],
) -> None:
    if len(obj.vertex_groups) != 0:
        raise RuntimeError(f"{obj.name} already has vertex_groups before _bind_mesh_from_deform_layer()")
    obj.parent = arm_obj
    obj.parent_type = "OBJECT"
    obj.matrix_parent_inverse = Matrix.Identity(4)
    for idx, bname in enumerate(bone_order):
        vg = obj.vertex_groups.new(name=bname)
        if vg.index != idx:
            raise RuntimeError(f"Vertex group index mismatch on {obj.name}: {bname} -> {vg.index} != {idx}")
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
        "genie_blue",       # 0
        "spacex_slate",     # 1
        "cast_iron",        # 2
        "structural_steel", # 3
        "galvanized",       # 4
        "chrome_rod",       # 5
        "brass",            # 6
        "rubber_tire",      # 7
        "rubber_hose",      # 8
        "hazard_stripes",   # 9
        "safety_sign",      # 10
        "wll_plate",        # 11
        "safety_red",       # 12
        "led_amber",        # 13
        "hmi_screen",       # 14
    ]
    mat_list = [lib[k] for k in ordered_keys]
    idx_map = {k: i for i, k in enumerate(ordered_keys)}
    return mat_list, idx_map


def _build_chassis_and_cabinets(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    tp: Dict[str, int | float],
) -> bpy.types.Object:
    bm = bmesh.new()
    bseg = int(tp["bevel_segs"])
    cseg = int(tp["cyl_segs"])

    # Largueros longitudinales RHS (Z = 0.24..0.72 m, dejando paso a ruedas y estabilizadores)
    for ly in (-0.42, 0.42):
        geo.add_structural_beam(
            bm, (-1.48, ly, 0.44), (1.48, ly, 0.44),
            profile="RHS", height=0.24, width=0.14, web_t=0.014,
            bevel_width=0.004, mat_idx=m["spacex_slate"],
        )

    # Travesaños transversales RHS + plataforma inferior chasis (ground clearance 0.24 m)
    for tx in (-1.38, -0.78, 0.0, 0.78, 1.38):
        geo.add_structural_beam(
            bm, (tx, -0.52, 0.36), (tx, 0.52, 0.36),
            profile="RHS", height=0.18, width=0.12, web_t=0.012,
            bevel_width=0.004, mat_idx=m["structural_steel"],
        )

    # Plancha inferior y bandeja central porta-tijera (Z = 0.24..0.72 m)
    geo.add_beveled_box(
        bm, (0.0, 0.0, 0.48), (2.76, 0.96, 0.46),
        bevel_width=0.010, bevel_segments=bseg, mat_idx=m["spacex_slate"],
    )

    # Parachoques delantero y trasero biselados (X = +-1.56 m exactos -> 3.12 m largo)
    for sgn in (-1.0, 1.0):
        bx = sgn * 1.495
        geo.add_beveled_box(
            bm, (bx, 0.0, 0.44), (0.13, 1.42, 0.26),
            bevel_width=0.012, bevel_segments=bseg, mat_idx=m["genie_blue"],
        )
        # Franjas de advertencia en extremos de paragolpes
        for sy in (-0.54, 0.54):
            geo.add_beveled_box(
                bm, (sgn * 1.545, sy, 0.44), (0.03, 0.28, 0.20),
                bevel_width=0.004, bevel_segments=1, mat_idx=m["hazard_stripes"],
            )
        # 2 cáncamos de remolque/amarre por extremo
        for ty in (-0.32, 0.32):
            geo.add_beveled_box(
                bm, (sgn * 1.535, ty, 0.36), (0.05, 0.06, 0.08),
                bevel_width=0.005, bevel_segments=1, mat_idx=m["safety_red"],
            )
            geo.add_cylinder_between(
                bm, (sgn * 1.545, ty - 0.035, 0.36), (sgn * 1.545, ty + 0.035, 0.36),
                r0=0.016, segs=10, mat_idx=m["cast_iron"],
            )

    # Carriles guía en C superiores sobre chasis para el pantógrafo (Z = 0.72 m)
    for ty in (-0.36, 0.36):
        geo.add_structural_beam(
            bm, (-1.18, ty, 0.73), (1.18, ty, 0.73),
            profile="C", height=0.09, width=0.07, web_t=0.009, flange_t=0.012,
            roll_deg=90.0, bevel_width=0.002, mat_idx=m["cast_iron"],
        )

    # Dos armarios laterales abatibles (motor HPU en -Y, baterías/control en +Y)
    # X ∈ [-0.69, +0.69] (1.38 m), Y = +-0.64 m (ancho 0.34 m -> Y_ext = +-0.81 m <= 0.875 m)
    n_louvers = int(tp["louver_count"])
    for sy in (-1.0, 1.0):
        cy = sy * 0.64
        geo.add_beveled_box(
            bm, (0.0, cy, 0.54), (1.38, 0.34, 0.56),
            bevel_width=0.012, bevel_segments=bseg, mat_idx=m["spacex_slate"],
        )
        # Puerta frontal embutida con marco azul/gris y rejillas
        geo.add_beveled_box(
            bm, (0.0, sy * 0.805, 0.54), (1.26, 0.025, 0.46),
            bevel_width=0.005, bevel_segments=1, mat_idx=m["spacex_slate"],
        )
        # Rejillas de ventilación
        for li in range(n_louvers):
            lx = -0.46 + li * (0.42 / max(1, n_louvers - 1))
            geo.add_beveled_box(
                bm, (lx, sy * 0.818, 0.55), (0.022, 0.014, 0.28),
                bevel_width=0.0, bevel_segments=1, mat_idx=m["cast_iron"],
            )
        # Bisagras y cierres en T
        for hx in (-0.58, 0.58):
            geo.add_cylinder_between(
                bm, (hx, sy * 0.818, 0.42), (hx, sy * 0.818, 0.66),
                r0=0.011, segs=8, mat_idx=m["chrome_rod"],
            )
        geo.add_beveled_box(
            bm, (0.12, sy * 0.822, 0.56), (0.08, 0.018, 0.045),
            bevel_width=0.003, bevel_segments=1, mat_idx=m["chrome_rod"],
        )
        # Placa WLL 363 kg y señal 4x4/seguridad
        geo.add_beveled_box(
            bm, (0.38, sy * 0.820, 0.64), (0.24, 0.012, 0.12),
            bevel_width=0.002, bevel_segments=1, mat_idx=m["wll_plate"],
        )
        geo.add_beveled_box(
            bm, (0.38, sy * 0.820, 0.45), (0.22, 0.012, 0.11),
            bevel_width=0.002, bevel_segments=1, mat_idx=m["safety_sign"],
        )

    # Detalle armario -Y (HPU hidráulico, filtro, bloque válvulas, manómetro y escape)
    geo.add_beveled_box(
        bm, (-0.18, -0.78, 0.62), (0.16, 0.08, 0.14),
        bevel_width=0.005, bevel_segments=1, mat_idx=m["brass"],
    )
    geo.add_cylinder_between(
        bm, (-0.18, -0.82, 0.66), (-0.18, -0.845, 0.66),
        r0=0.032, segs=12, bevel_caps=0.003, mat_idx=m["hmi_screen"],
    )
    geo.add_cylinder_between(
        bm, (-0.52, -0.74, 0.72), (-0.52, -0.83, 0.82),
        r0=0.028, segs=10, bevel_caps=0.003, mat_idx=m["cast_iron"],
    )

    # Detalle armario +Y (Caja mando suelo con seta emergencia, selector y pantalla diagnóstico)
    geo.add_beveled_box(
        bm, (0.18, 0.825, 0.58), (0.24, 0.05, 0.18),
        bevel_width=0.005, bevel_segments=1, mat_idx=m["genie_blue"],
    )
    geo.add_beveled_box(
        bm, (0.13, 0.852, 0.60), (0.09, 0.012, 0.06),
        bevel_width=0.002, bevel_segments=1, mat_idx=m["hmi_screen"],
    )
    geo.add_cylinder_between(
        bm, (0.24, 0.850, 0.60), (0.24, 0.872, 0.60),
        r0=0.022, segs=12, bevel_caps=0.004, mat_idx=m["safety_red"],
    )

    # Baliza estroboscópica ámbar en esquina trasera derecha del chasis (Z = 0.72..0.88 m)
    geo.add_cylinder_between(
        bm, (-1.42, -0.58, 0.57), (-1.42, -0.58, 0.63),
        r0=0.048, segs=cseg, bevel_caps=0.004, mat_idx=m["spacex_slate"],
    )
    geo.add_cylinder_between(
        bm, (-1.42, -0.58, 0.63), (-1.42, -0.58, 0.72),
        r0=0.040, segs=cseg, bevel_caps=0.008, mat_idx=m["led_amber"],
    )

    # Escalera trasera de 4 peldaños anclada al chasis (Root) (Z = 0.38..1.62 m en X = -1.48..-1.42 m)
    for ly in (-0.22, 0.22):
        geo.add_structural_beam(
            bm, (-1.48, ly, 0.38), (-1.42, ly, 1.62),
            profile="RHS", height=0.055, width=0.030, web_t=0.005,
            bevel_width=0.002, mat_idx=m["galvanized"],
        )
    for r_i in range(4):
        frac = (r_i + 0.6) / 4.2
        rz = 0.38 + frac * (1.62 - 0.38)
        rx = -1.48 + frac * 0.06
        geo.add_cylinder_between(
            bm, (rx, -0.22, rz), (rx, 0.22, rz),
            r0=0.015, segs=8, mat_idx=m["galvanized"],
        )

    if int(tp["bolt_detail"]):
        for bx in (-1.38, -0.78, 0.78, 1.38):
            for by in (-0.42, 0.42):
                geo.add_hex_bolt(
                    bm, (bx, by, 0.715), normal=(0.0, 0.0, 1.0),
                    bolt_radius=0.011, head_height=0.010, mat_idx=m["galvanized"],
                )

    obj = geo.finish_bmesh_to_object(
        "MCH_37_Chassis_And_Cabinets", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=UV_SCALE,
    )
    _bind_mesh_to_bone(obj, arm_obj, "Root")
    return obj


def _build_rt_wheels_4x(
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
    bone_order = ("Root", "Steer_FL", "Steer_FR")
    bone_to_gid = {b: i for i, b in enumerate(bone_order)}
    deform_lay = bm.verts.layers.deform.verify()

    def _mark(faces: Sequence[bmesh.types.BMFace], bname: str) -> None:
        _mark_faces_deform(deform_lay, bone_to_gid, faces, {bname: 1.0})

    # Ejes rígidos trasero (-1.145) y delantero (+1.145) + cilindro transversal de dirección
    for ax_x in (-1.145, 1.145):
        f_ax = geo.add_cylinder_between(
            bm, (ax_x, -0.62, 0.33), (ax_x, 0.62, 0.33),
            r0=0.055, segs=cseg, bevel_caps=0.005, mat_idx=m["cast_iron"],
        )
        _mark(f_ax, "Root")

    # Barra de acoplamiento y cilindro hidráulico de dirección delantera (X = +1.01)
    f_steer_cyl = geo.add_hydraulic_cylinder(
        bm, (1.00, -0.45, 0.31), (1.00, 0.45, 0.31),
        bore_radius=0.042, rod_radius=0.024, barrel_ratio=0.55,
        add_ports=True, add_clevis=True, segs=12,
        mat_barrel_idx=m["spacex_slate"], mat_rod_idx=m["chrome_rod"],
        mat_collar_idx=m["cast_iron"], mat_brass_idx=m["brass"],
    )
    _mark(f_steer_cyl, "Root")

    # 4 neumáticos RT Ø 0.66 m (R = 0.33 m, ancho 0.26 m, centros Y = +-0.745 m -> ext +-0.875 m = 1.75 m)
    wheel_specs = [
        (-1.145, -0.745, "Root"),
        (-1.145,  0.745, "Root"),
        ( 1.145, -0.745, "Steer_FL"),
        ( 1.145,  0.745, "Steer_FR"),
    ]
    for wx, wy, bname in wheel_specs:
        sgn = -1.0 if wy < 0 else 1.0
        # Mangueta / cubo pivote
        if bname != "Root":
            f_kn = geo.add_cylinder_between(
                bm, (wx, wy - sgn * 0.14, 0.23), (wx, wy - sgn * 0.14, 0.45),
                r0=0.048, segs=12, bevel_caps=0.004, mat_idx=m["cast_iron"],
            )
            _mark(f_kn, bname)
        # Carcasa neumático RT hueca (anillo Ø_ext=0.632 m, Ø_int=0.39 m) para dejar ver la llanta galvanizada
        f_carc = geo._add_hollow_ring_solid(
            bm,
            center=Vector((wx, wy, 0.33)),
            normal=Vector((0.0, sgn, 0.0)),
            outer_r=0.316,
            inner_r=0.195,
            thickness=0.26,
            segs=wsegs,
            mat_idx=m["rubber_tire"],
        )
        _mark(f_carc, bname)
        # Tacos todoterreno profundos en circunferencia (Ø total = 0.660 m exacto)
        lug_h = 0.015
        lug_w = (2.0 * math.pi * 0.33 / lugs) * 0.48
        for k in range(lugs):
            ang = (2.0 * math.pi * k) / lugs
            ca, sa = math.cos(ang), math.sin(ang)
            lx = wx + 0.3225 * ca
            lz = 0.33 + 0.3225 * sa
            f_lug = geo.add_beveled_box(
                bm,
                center=(lx, wy, lz),
                dims=(lug_h, 0.235, lug_w),
                rot_euler=(0.0, -ang, 0.0),
                bevel_width=0.0,
                bevel_segments=1,
                mat_idx=m["rubber_tire"],
            )
            _mark(f_lug, bname)
        # Llanta de acero galvanizada de 8 pernos exteriores + cubo planetario (visibles dentro del hueco)
        f_rim = geo.add_cylinder_between(
            bm, (wx, wy - sgn * 0.095, 0.33), (wx, wy + sgn * 0.095, 0.33),
            r0=0.200, segs=wsegs, bevel_caps=0.006, mat_idx=m["galvanized"],
        )
        _mark(f_rim, bname)
        f_dish = geo.add_cylinder_between(
            bm, (wx, wy + sgn * 0.085, 0.33), (wx, wy + sgn * 0.112, 0.33),
            r0=0.145, segs=wsegs, bevel_caps=0.0, mat_idx=m["galvanized"],
        )
        _mark(f_dish, bname)
        for bk in range(8):
            bang = (2.0 * math.pi * bk) / 8
            bx = wx + 0.115 * math.cos(bang)
            bz = 0.33 + 0.115 * math.sin(bang)
            f_nut = geo.add_cylinder_between(
                bm, (bx, wy + sgn * 0.112, bz), (bx, wy + sgn * 0.128, bz),
                r0=0.011, segs=6, bevel_caps=0.0, mat_idx=m["cast_iron"],
            )
            _mark(f_nut, bname)
        # Tapa planetaria central
        f_cap = geo.add_cylinder_between(
            bm, (wx, wy + sgn * 0.10, 0.33), (wx, wy + sgn * 0.132, 0.33),
            r0=0.068, segs=10, bevel_caps=0.0, mat_idx=m["cast_iron"],
        )
        _mark(f_cap, bname)

    obj = geo.finish_bmesh_to_object(
        "MCH_37_RT_Wheels_4x", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=UV_SCALE,
    )
    _bind_mesh_from_deform_layer(obj, arm_obj, bone_order)
    return obj


def _build_outrigger_stabilizers_4x(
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
    bone_order = ("Root", "CTRL_Stabilizers_4")
    bone_to_gid = {b: i for i, b in enumerate(bone_order)}
    deform_lay = bm.verts.layers.deform.verify()

    def _mark(faces: Sequence[bmesh.types.BMFace], bname: str) -> None:
        _mark_faces_deform(deform_lay, bone_to_gid, faces, {bname: 1.0})

    # 4 estabilizadores embutidos en las esquinas (dentro de 3.12 x 1.75 m): X=+-1.38, Y=+-0.73
    corners = [(-1.38, -0.73), (-1.38, 0.73), (1.38, -0.73), (1.38, 0.73)]
    for cx, cy in corners:
        sx = -1.0 if cx < 0 else 1.0
        sy = -1.0 if cy < 0 else 1.0

        # Carcasa fija (Root) Z = 0.26..1.04 m
        f_box = geo.add_beveled_box(
            bm, (cx, cy, 0.65), (0.21, 0.21, 0.78),
            bevel_width=0.008, bevel_segments=bseg, mat_idx=m["genie_blue"],
        )
        _mark(f_box, "Root")
        # Cartela soldada al larguero chasis
        f_gus = geo.add_beveled_box(
            bm, (cx - sx * 0.08, cy - sy * 0.16, 0.50), (0.18, 0.18, 0.36),
            bevel_width=0.006, bevel_segments=1, mat_idx=m["spacex_slate"],
        )
        _mark(f_gus, "Root")
        # Franja seguridad en base fija de carcasa
        f_haz = geo.add_beveled_box(
            bm, (cx, cy + sy * 0.106, 0.34), (0.18, 0.010, 0.14),
            bevel_width=0.002, bevel_segments=1, mat_idx=m["hazard_stripes"],
        )
        _mark(f_haz, "Root")
        # Racor y manguera en arco hacia chasis
        f_hose = geo.add_catenary_hose(
            bm,
            (cx, cy - sy * 0.08, 0.96),
            (cx - sx * 0.24, cy - sy * 0.22, 0.68),
            sag=0.06, radius=0.012, segs_length=hseg, segs_radial=hrad,
            add_fittings=True, mat_hose_idx=m["rubber_hose"], mat_fitting_idx=m["brass"],
        )
        _mark(f_hose, "Root")

        # Parte móvil (CTRL_Stabilizers_4): vástago cromado + zapata articulada (Z_min_world = +0.1501 m en reposo -> >= 0.0 m a -0.15 m)
        f_rod = geo.add_cylinder_between(
            bm, (cx, cy, 0.2005), (cx, cy, 0.6205),
            r0=0.042, segs=cseg, bevel_caps=0.004, mat_idx=m["chrome_rod"],
        )
        _mark(f_rod, "CTRL_Stabilizers_4")
        f_ball = geo.add_cylinder_between(
            bm, (cx, cy, 0.1805), (cx, cy, 0.2205),
            r0=0.055, segs=12, bevel_caps=0.005, mat_idx=m["cast_iron"],
        )
        _mark(f_ball, "CTRL_Stabilizers_4")
        f_pad = geo.add_beveled_box(
            bm, (cx, cy, 0.1705), (0.24, 0.24, 0.04),
            bevel_width=0.006, bevel_segments=1, mat_idx=m["cast_iron"],
        )
        _mark(f_pad, "CTRL_Stabilizers_4")

    obj = geo.finish_bmesh_to_object(
        "MCH_37_Outrigger_Stabilizers_4x", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=UV_SCALE,
    )
    _bind_mesh_from_deform_layer(obj, arm_obj, bone_order)
    return obj


def _build_scissor_pantograph_stack(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    tp: Dict[str, int | float],
) -> bpy.types.Object:
    bm = bmesh.new()
    cseg = int(tp["cyl_segs"])
    hseg = int(tp["hose_segs"])
    hrad = int(tp["hose_rad"])
    stage_bones = ("Root", "Scissor_Stage_1", "Scissor_Stage_2", "Scissor_Stage_3", "Scissor_Stage_4", "CTRL_Scissor_LiftZ")
    bone_to_gid = {b: i for i, b in enumerate(stage_bones)}
    deform_lay = bm.verts.layers.deform.verify()

    def _add_weighted_faces(faces: Sequence[bmesh.types.BMFace], bone_weights: Dict[str, float]) -> None:
        _mark_faces_deform(deform_lay, bone_to_gid, faces, bone_weights)

    # Pantógrafo de 5 etapas (Z = 0.74..1.58 m)
    n_stages = 5
    z_bot_start = 0.74
    dz_stage = 0.168
    x_span = 1.06  # de -1.06 a +1.06 m (longitud barra ~2.13 m)

    for s in range(n_stages):
        b_low = stage_bones[s]
        b_high = stage_bones[s + 1]
        z0 = z_bot_start + s * dz_stage
        z1 = z0 + dz_stage
        z_mid = 0.5 * (z0 + z1)

        for sy in (-0.36, 0.36):
            # Brazo ascendente (-X, z0) -> (+X, z1) en cara exterior/interior alterna
            y_a = sy + (0.042 if sy > 0 else -0.042)
            y_b = sy - (0.042 if sy > 0 else -0.042)

            # Crear brazo A en segmentos cortos para asignar pesos lineales entre b_low y b_high
            p0a = Vector((-x_span, y_a, z0))
            p1a = Vector((x_span, y_a, z1))
            f_arm_a = geo.add_structural_beam(
                bm, tuple(p0a), tuple(p1a),
                profile="RHS", height=0.11, width=0.06, web_t=0.008,
                bevel_width=0.0, mat_idx=m["genie_blue"],
            )
            seg_a = p1a - p0a
            seg_a_l2 = max(1e-6, seg_a.length_squared)
            _mark_verts_deform_fn(
                deform_lay, bone_to_gid, f_arm_a,
                lambda v, p0=p0a, s=seg_a, l2=seg_a_l2, bl=b_low, bh=b_high: (
                    {bl: 1.0} if ((v.co - p0).dot(s) / l2) < 0.5 else {bh: 1.0}
                ),
            )

            p0b = Vector((x_span, y_b, z0))
            p1b = Vector((-x_span, y_b, z1))
            f_arm_b = geo.add_structural_beam(
                bm, tuple(p0b), tuple(p1b),
                profile="RHS", height=0.11, width=0.06, web_t=0.008,
                bevel_width=0.0, mat_idx=m["genie_blue"],
            )
            seg_b = p1b - p0b
            seg_b_l2 = max(1e-6, seg_b.length_squared)
            _mark_verts_deform_fn(
                deform_lay, bone_to_gid, f_arm_b,
                lambda v, p0=p0b, s=seg_b, l2=seg_b_l2, bl=b_low, bh=b_high: (
                    {bl: 1.0} if ((v.co - p0).dot(s) / l2) < 0.5 else {bh: 1.0}
                ),
            )

            # Bulón central X-pivot
            f_cpin = geo.add_cylinder_between(
                bm, (0.0, sy - 0.09, z_mid), (0.0, sy + 0.09, z_mid),
                r0=0.024, segs=10, bevel_caps=0.0, mat_idx=m["chrome_rod"],
            )
            _add_weighted_faces(f_cpin, {b_low: 0.5, b_high: 0.5})

        # Travesaños transversales entre ambos lados en vértices inferiores y central
        for tx, z_bar, bw in ((-x_span, z0, {b_low: 1.0}), (x_span, z0, {b_low: 1.0}), (0.0, z_mid, {b_low: 0.5, b_high: 0.5})):
            f_tr = geo.add_cylinder_between(
                bm, (tx, -0.44, z_bar), (tx, 0.44, z_bar),
                r0=0.026, segs=10, bevel_caps=0.0, mat_idx=m["spacex_slate"],
            )
            _add_weighted_faces(f_tr, bw)

    # Travesaños superiores de acoplamiento a plataforma
    for tx in (-x_span, x_span):
        f_top_tr = geo.add_cylinder_between(
            bm, (tx, -0.44, z_bot_start + n_stages * dz_stage), (tx, 0.44, z_bot_start + n_stages * dz_stage),
            r0=0.028, segs=10, bevel_caps=0.0, mat_idx=m["cast_iron"],
        )
        _add_weighted_faces(f_top_tr, {"CTRL_Scissor_LiftZ": 1.0})

    # Doble cilindro hidráulico principal de elevación en el centro del pantógrafo
    for cy in (-0.16, 0.16):
        c_p0 = Vector((-0.52, cy, 0.84))
        c_p1 = Vector((0.58, cy, 1.44))
        c_ax = c_p1 - c_p0
        c_l2 = max(1e-6, c_ax.length_squared)
        f_cyl = geo.add_hydraulic_cylinder(
            bm, tuple(c_p0), tuple(c_p1),
            bore_radius=0.068, rod_radius=0.040, barrel_ratio=0.62,
            add_ports=True, add_clevis=True, segs=cseg,
            mat_barrel_idx=m["genie_blue"], mat_rod_idx=m["chrome_rod"],
            mat_collar_idx=m["cast_iron"], mat_brass_idx=m["brass"],
        )
        _mark_verts_deform_fn(
            deform_lay, bone_to_gid, f_cyl,
            lambda v, p0=c_p0, ax=c_ax, l2=c_l2: {
                "Scissor_Stage_1": 1.0 - max(0.0, min(1.0, (v.co - p0).dot(ax) / l2)),
                "Scissor_Stage_4": max(0.0, min(1.0, (v.co - p0).dot(ax) / l2)),
            },
        )

    # Puntal mecánico rojo de seguridad para mantenimiento (plegado en etapa inferior)
    f_prop = geo.add_structural_beam(
        bm, (-0.30, 0.47, 0.78), (0.30, 0.47, 0.84),
        profile="RHS", height=0.055, width=0.045, web_t=0.006,
        bevel_width=0.002, mat_idx=m["safety_red"],
    )
    _add_weighted_faces(f_prop, {"Root": 1.0})

    # Lazos de mangueras hidráulicas y cable de mando subiendo por el pantógrafo
    for hy in (-0.28, 0.28):
        h_p0 = Vector((-0.42, hy, 0.74))
        h_p1 = Vector((0.35, hy, 1.56))
        h_ch = h_p1 - h_p0
        h_l2 = max(1e-6, h_ch.length_squared)
        f_h = geo.add_catenary_hose(
            bm, tuple(h_p0), tuple(h_p1),
            sag=0.14, radius=0.015, segs_length=hseg, segs_radial=hrad,
            add_fittings=True, mat_hose_idx=m["rubber_hose"], mat_fitting_idx=m["brass"],
        )
        _mark_verts_deform_fn(
            deform_lay, bone_to_gid, f_h,
            lambda v, p0=h_p0, ch=h_ch, l2=h_l2: {
                "Root": 1.0 - max(0.0, min(1.0, (v.co - p0).dot(ch) / l2)),
                "CTRL_Scissor_LiftZ": max(0.0, min(1.0, (v.co - p0).dot(ch) / l2)),
            },
        )

    obj = geo.finish_bmesh_to_object(
        "MCH_37_Scissor_Pantograph_Stack", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=UV_SCALE,
    )
    _bind_mesh_from_deform_layer(obj, arm_obj, stage_bones)
    return obj


def _build_main_platform_and_guardrails(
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

    # Plataforma principal 2.79 x 1.60 m (X ∈ [-1.395, +1.395], Y ∈ [-0.80, +0.80], suelo Z = 1.62 m)
    geo.add_beveled_box(
        bm, (0.0, 0.0, 1.59), (2.79, 1.60, 0.06),
        bevel_width=0.008, bevel_segments=bseg, mat_idx=m["spacex_slate"],
    )
    # Nervaduras antideslizantes sobre el piso
    n_ribs = int(tp["deck_ribs"])
    for ri in range(n_ribs):
        rx = -1.26 + ri * (2.52 / max(1, n_ribs - 1))
        geo.add_beveled_box(
            bm, (rx, 0.0, 1.623), (0.035, 1.48, 0.006),
            bevel_width=0.001, bevel_segments=1, mat_idx=m["galvanized"],
        )

    # Rodapié perimetral 0.15 m (Z = 1.62..1.77 m) con abertura trasera para puerta
    # Laterales Y = +-0.79 m
    for sy in (-0.79, 0.79):
        geo.add_beveled_box(
            bm, (0.0, sy, 1.695), (2.79, 0.02, 0.15),
            bevel_width=0.003, bevel_segments=1, mat_idx=m["genie_blue"],
        )
    # Frontal X = +1.385 m
    geo.add_beveled_box(
        bm, (1.385, 0.0, 1.695), (0.02, 1.60, 0.15),
        bevel_width=0.003, bevel_segments=1, mat_idx=m["genie_blue"],
    )
    # Trasero lateral izquierdo/derecho dejando paso puerta central (Y ∈ [-0.34, +0.34])
    for sy in (-0.57, 0.57):
        geo.add_beveled_box(
            bm, (-1.385, sy, 1.695), (0.02, 0.46, 0.15),
            bevel_width=0.003, bevel_segments=1, mat_idx=m["genie_blue"],
        )

    # Barandillas tubulares reglamentarias (1.12 m -> pasamanos Z_max = 2.740 m exacto!)
    # Rail radius = 0.020 m -> altura de centro de barra = 1.10 m desde Z = 1.62 m -> centro en 2.720 m -> tope 2.740 m
    rail_path = [
        (-1.375, -0.34, 1.62),
        (-1.375, -0.78, 1.62),
        ( 1.375, -0.78, 1.62),
        ( 1.375,  0.78, 1.62),
        (-1.375,  0.78, 1.62),
        (-1.375,  0.34, 1.62),
    ]
    geo.add_guardrail(
        bm, rail_path,
        height=1.10, post_spacing=0.92, rail_radius=0.020, kickplate_height=0.0,
        closed_loop=False, mat_rail_idx=m["genie_blue"], mat_kick_idx=m["genie_blue"],
    )

    # Puerta trasera de acceso abatible (en X = -1.375, Y ∈ [-0.32, +0.32])
    geo.add_guardrail(
        bm, [(-1.375, -0.31, 1.62), (-1.375, 0.31, 1.62)],
        height=1.10, post_spacing=0.62, rail_radius=0.017, kickplate_height=0.14,
        closed_loop=False, mat_rail_idx=m["genie_blue"], mat_kick_idx=m["genie_blue"],
    )

    # Casquillos de plegado de barandilla a media altura
    for px in (-1.375, 0.0, 1.375):
        for py in (-0.78, 0.78):
            geo.add_cylinder_between(
                bm, (px - 0.025, py, 2.17), (px + 0.025, py, 2.17),
                r0=0.026, segs=10, bevel_caps=0.003, mat_idx=m["galvanized"],
            )

    # Consola superior extraíble de operador (anclada al poste delantero derecho X=+1.375, Y=-0.78)
    geo.add_cylinder_between(
        bm, (1.375, -0.78, 2.48), (1.30, -0.68, 2.50),
        r0=0.016, segs=8, bevel_caps=0.002, mat_idx=m["galvanized"],
    )
    geo.add_beveled_box(
        bm, (1.30, -0.68, 2.52), (0.26, 0.18, 0.14),
        rot_euler=(0.0, -0.22, 0.0), bevel_width=0.008, bevel_segments=bseg,
        mat_idx=m["spacex_slate"],
    )
    # Joystick + Seta emergencia + HMI superior
    geo.add_cylinder_between(
        bm, (1.30, -0.68, 2.59), (1.32, -0.68, 2.71),
        r0=0.014, segs=10, bevel_caps=0.003, mat_idx=m["cast_iron"],
    )
    geo.add_cylinder_between(
        bm, (1.32, -0.68, 2.70), (1.32, -0.68, 2.735),
        r0=0.025, segs=12, bevel_caps=0.005, mat_idx=m["cast_iron"],
    )
    geo.add_cylinder_between(
        bm, (1.24, -0.64, 2.59), (1.24, -0.64, 2.62),
        r0=0.020, segs=10, bevel_caps=0.004, mat_idx=m["safety_red"],
    )
    geo.add_beveled_box(
        bm, (1.34, -0.64, 2.595), (0.07, 0.05, 0.010),
        rot_euler=(0.0, -0.22, 0.0), bevel_width=0.001, bevel_segments=1,
        mat_idx=m["hmi_screen"],
    )
    # Cable umbilical desde la base de la consola al piso de plataforma
    geo.add_catenary_hose(
        bm, (1.30, -0.68, 2.45), (1.30, -0.73, 1.65),
        sag=0.06, radius=0.011, segs_length=hseg, segs_radial=hrad,
        add_fittings=True, mat_hose_idx=m["rubber_hose"], mat_fitting_idx=m["galvanized"],
    )

    obj = geo.finish_bmesh_to_object(
        "MCH_37_Main_Platform_And_Guardrails", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=UV_SCALE,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_Scissor_LiftZ")
    return obj


def _build_extension_deck_152m(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    tp: Dict[str, int | float],
) -> bpy.types.Object:
    bm = bmesh.new()
    bseg = int(tp["bevel_segs"])

    # Cubierta extensible anidada dentro de la plataforma principal (X ∈ [-0.17, +1.35], Y ∈ [-0.72, +0.72])
    geo.add_beveled_box(
        bm, (0.59, 0.0, 1.642), (1.52, 1.44, 0.036),
        bevel_width=0.006, bevel_segments=bseg, mat_idx=m["galvanized"],
    )
    # Rodillos laterales de guía y pestillo pedal trasero
    for ry in (-0.73, 0.73):
        for rx in (-0.10, 0.60, 1.25):
            geo.add_cylinder_between(
                bm, (rx, ry - 0.02, 1.635), (rx, ry + 0.02, 1.635),
                r0=0.022, segs=10, bevel_caps=0.002, mat_idx=m["cast_iron"],
            )
    geo.add_beveled_box(
        bm, (-0.12, 0.45, 1.67), (0.14, 0.08, 0.03),
        bevel_width=0.004, bevel_segments=1, mat_idx=m["safety_red"],
    )
    # Barandilla anidada extensible (altura máx Z = 2.710 m <= 2.740 m para no exceder envolvente)
    ext_rail = [
        (-0.14, -0.71, 1.66),
        ( 1.33, -0.71, 1.66),
        ( 1.33,  0.71, 1.66),
        (-0.14,  0.71, 1.66),
    ]
    geo.add_guardrail(
        bm, ext_rail,
        height=1.03, post_spacing=0.75, rail_radius=0.017, kickplate_height=0.12,
        closed_loop=False, mat_rail_idx=m["genie_blue"], mat_kick_idx=m["hazard_stripes"],
    )

    obj = geo.finish_bmesh_to_object(
        "MCH_37_Extension_Deck_152m", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=UV_SCALE,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_Deck_ExtendX")
    return obj


def build_asset(profile: str = "CINEMA") -> Tuple[bpy.types.Collection, bpy.types.Object, int]:
    p_upper = profile.upper()
    tp = _tier_params(p_upper)

    geo.setup_metric_scene(clear_scene=True)
    coll, root_obj = geo.create_asset_hierarchy(ASSET_ID, clear_existing=True)
    mats, m = _build_material_slots(profile=p_upper)

    bones_spec = [
        {"name": "Root", "head": (0.0, 0.0, 0.0), "tail": (0.0, 0.0, 0.45), "roll_deg": 0.0, "parent": None},
        {
            "name": "CTRL_Wheels_Steer",
            "head": (1.145, 0.0, 0.33),
            "tail": (1.145, 0.0, 0.63),
            "roll_deg": 0.0,
            "parent": "Root",
            "use_deform": False,
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (-38.0, 38.0), "z": (0.0, 0.0)},
        },
        {"name": "Steer_FL", "head": (1.145, -0.745, 0.33), "tail": (1.145, -0.745, 0.63), "roll_deg": 0.0, "parent": "Root"},
        {"name": "Steer_FR", "head": (1.145,  0.745, 0.33), "tail": (1.145,  0.745, 0.63), "roll_deg": 0.0, "parent": "Root"},
        {
            "name": "CTRL_Stabilizers_4",
            "head": (0.0, 0.0, 0.26),
            "tail": (0.0, 0.0, 0.66),
            "roll_deg": 0.0,
            "parent": "Root",
            "loc_limits_m": {"x": (0.0, 0.0), "y": (-0.15, 0.0), "z": (0.0, 0.0)},
        },
        {
            "name": "CTRL_Scissor_LiftZ",
            "head": (0.0, 0.0, 1.56),
            "tail": (0.0, 0.0, 2.06),
            "roll_deg": 0.0,
            "parent": "Root",
            "loc_limits_m": {"x": (0.0, 0.0), "y": (0.0, 10.57), "z": (0.0, 0.0)},
        },
        {"name": "Scissor_Stage_1", "head": (0.0, 0.0, 0.85), "tail": (0.0, 0.0, 1.05), "roll_deg": 0.0, "parent": "Root"},
        {"name": "Scissor_Stage_2", "head": (0.0, 0.0, 1.02), "tail": (0.0, 0.0, 1.22), "roll_deg": 0.0, "parent": "Root"},
        {"name": "Scissor_Stage_3", "head": (0.0, 0.0, 1.19), "tail": (0.0, 0.0, 1.39), "roll_deg": 0.0, "parent": "Root"},
        {"name": "Scissor_Stage_4", "head": (0.0, 0.0, 1.36), "tail": (0.0, 0.0, 1.56), "roll_deg": 0.0, "parent": "Root"},
        {
            "name": "CTRL_Deck_ExtendX",
            "head": (0.60, 0.0, 1.635),
            "tail": (1.37, 0.0, 1.635),
            "roll_deg": 0.0,
            "parent": "CTRL_Scissor_LiftZ",
            "loc_limits_m": {"x": (0.0, 0.0), "y": (0.0, 1.52), "z": (0.0, 0.0)},
        },
    ]
    arm_obj = geo.create_armature_rig(ARMATURE_NAME, bones_spec, coll, parent=root_obj)
    for sb in ("Steer_FL", "Steer_FR"):
        _add_copy_rot_y_constraint(arm_obj, sb, "CTRL_Wheels_Steer", 1.0)
    for idx, sb in enumerate(("Scissor_Stage_1", "Scissor_Stage_2", "Scissor_Stage_3", "Scissor_Stage_4"), start=1):
        _add_copy_loc_y_constraint(arm_obj, sb, "CTRL_Scissor_LiftZ", idx / 5.0)

    parts = [
        _build_chassis_and_cabinets(mats, m, coll, arm_obj, tp),
        _build_rt_wheels_4x(mats, m, coll, arm_obj, tp),
        _build_outrigger_stabilizers_4x(mats, m, coll, arm_obj, tp),
        _build_scissor_pantograph_stack(mats, m, coll, arm_obj, tp),
        _build_main_platform_and_guardrails(mats, m, coll, arm_obj, tp),
        _build_extension_deck_152m(mats, m, coll, arm_obj, tp),
    ]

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
