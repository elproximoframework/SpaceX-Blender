"""Builder paramétrico Cinema Hero & WebGL para MCH_26_bridge_crane_trolley_hero.

Carro polipasto pesado de puente grúa de doble viga (200 t MegaBay / 50 t Starfactory)
con testeros cajón, ruedas de doble pestaña (vía 3.70 m en Y = ±1.85 m), topes extremos,
pasarela y barandilla reglamentaria, armario VFD/PLC con festón catenario, doble tambor
helicoidal contrarrotatorio, motoreductores con frenos electrohidráulicos de disco,
aparejo de 8 ramales de cable trenzado y gancho doble Ramshorn forjado.

Uso CLI:
  blender --background --factory-startup --python build_MCH_26_bridge_crane_trolley_hero.py -- --profile BOTH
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

ASSET_ID = "MCH_26_bridge_crane_trolley_hero"
FAMILY = "W5"
ARMATURE_NAME = "Rig_MCH_26"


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


def _add_copy_rot_y_inverted(
    arm_obj: bpy.types.Object,
    bone_name: str,
    target_bone: str,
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
    con.invert_y = True
    con.owner_space = "LOCAL"
    con.target_space = "LOCAL"
    con.influence = 1.0


def _build_material_slots(profile: str) -> Tuple[List[bpy.types.Material], Dict[str, int]]:
    lib = pbr.build_machinery_materials(profile=profile)
    ordered_keys = [
        "caution_yellow",    # 0
        "spacex_slate",      # 1
        "structural_steel",  # 2
        "cast_iron",         # 3
        "steel_304l",        # 4
        "wire_rope",         # 5
        "chrome_rod",        # 6
        "galvanized",        # 7
        "rubber_tire",       # 8
        "rubber_hose",       # 9
        "brass",             # 10
        "safety_red",        # 11
        "hazard_stripes",    # 12
        "safety_sign",       # 13
        "wll_plate",         # 14
        "hmi_screen",        # 15
        "led_amber",         # 16
        "led_green",         # 17
        "led_red",           # 18
    ]
    mat_list = [lib[k] for k in ordered_keys]
    idx_map = {k: i for i, k in enumerate(ordered_keys)}
    return mat_list, idx_map


def _add_grooved_sheave(
    bm: bmesh.types.BMesh,
    center: Tuple[float, float, float],
    axis: Tuple[float, float, float] = (0.0, 1.0, 0.0),
    outer_r: float = 0.26,
    groove_r: float = 0.225,
    bore_r: float = 0.075,
    width: float = 0.068,
    segs: int = 24,
    mat_sheave_idx: int = 3,
    mat_hub_idx: int = 4,
) -> List[bmesh.types.BMFace]:
    """Construye una polea acanalada maciza con garganta en V, alma rebajada y cubo."""
    c = Vector(center)
    ax = Vector(axis).normalized()
    # Local basis: w along axis
    ref = Vector((1.0, 0.0, 0.0)) if abs(ax.x) < 0.9 else Vector((0.0, 0.0, 1.0))
    u = ax.cross(ref).normalized()
    v = ax.cross(u).normalized()

    hw = 0.5 * width
    # Closed revolution profile (r, y_off) around axis
    prof = [
        (bore_r, -hw * 0.95),
        (bore_r * 1.45, -hw * 0.95),
        (bore_r * 1.45, -hw * 0.52),
        (groove_r * 0.88, -hw * 0.52),
        (groove_r * 0.88, -hw * 0.88),
        (outer_r, -hw * 0.88),
        (outer_r, -hw * 0.58),
        (groove_r, 0.0),
        (outer_r, hw * 0.58),
        (outer_r, hw * 0.88),
        (groove_r * 0.88, hw * 0.88),
        (groove_r * 0.88, hw * 0.52),
        (bore_r * 1.45, hw * 0.52),
        (bore_r * 1.45, hw * 0.95),
        (bore_r, hw * 0.95),
    ]
    n_p = len(prof)
    rings: List[List[bmesh.types.BMVert]] = []
    for k in range(segs):
        ang = (2.0 * math.pi * k) / segs
        rad = u * math.cos(ang) + v * math.sin(ang)
        ring = [bm.verts.new(c + rad * r_val + ax * y_val) for r_val, y_val in prof]
        rings.append(ring)

    faces: List[bmesh.types.BMFace] = []
    for k in range(segs):
        ra = rings[k]
        rb = rings[(k + 1) % segs]
        for i in range(n_p):
            ni = (i + 1) % n_p
            f = bm.faces.new((ra[i], ra[ni], rb[ni], rb[i]))
            f.material_index = mat_hub_idx if prof[i][0] < bore_r * 1.5 else mat_sheave_idx
            f.smooth = True
            faces.append(f)

    bmesh.ops.recalc_face_normals(bm, faces=faces)
    return faces


def _add_flanged_crane_wheel(
    bm: bmesh.types.BMesh,
    center: Tuple[float, float, float],
    tread_r: float = 0.230,
    flange_r: float = 0.262,
    width: float = 0.180,
    bore_r: float = 0.068,
    segs: int = 24,
    mat_wheel_idx: int = 3,
    mat_hub_idx: int = 4,
) -> List[bmesh.types.BMFace]:
    """Rueda ferroviaria forjada de doble pestaña (eje Y, contacto en Z = center_z - tread_r)."""
    c = Vector(center)
    ax = Vector((0.0, 1.0, 0.0))
    u = Vector((1.0, 0.0, 0.0))
    v = Vector((0.0, 0.0, 1.0))

    hw = 0.5 * width
    ft = 0.026  # espesor de pestaña
    prof = [
        (bore_r, -hw * 1.05),
        (bore_r * 1.60, -hw * 1.05),
        (bore_r * 1.60, -hw * 0.65),
        (tread_r * 0.72, -hw * 0.65),
        (tread_r * 0.72, -hw),
        (flange_r, -hw),
        (flange_r, -hw + ft),
        (tread_r, -hw + ft * 1.15),
        (tread_r, hw - ft * 1.15),
        (flange_r, hw - ft),
        (flange_r, hw),
        (tread_r * 0.72, hw),
        (tread_r * 0.72, hw * 0.65),
        (bore_r * 1.60, hw * 0.65),
        (bore_r * 1.60, hw * 1.05),
        (bore_r, hw * 1.05),
    ]
    n_p = len(prof)
    rings: List[List[bmesh.types.BMVert]] = []
    for k in range(segs):
        ang = (2.0 * math.pi * k) / segs
        rad = u * math.cos(ang) + v * math.sin(ang)
        ring = [bm.verts.new(c + rad * r_val + ax * y_val) for r_val, y_val in prof]
        rings.append(ring)

    faces: List[bmesh.types.BMFace] = []
    for k in range(segs):
        ra = rings[k]
        rb = rings[(k + 1) % segs]
        for i in range(n_p):
            ni = (i + 1) % n_p
            f = bm.faces.new((ra[i], ra[ni], rb[ni], rb[i]))
            f.material_index = mat_hub_idx if prof[i][0] < bore_r * 1.65 else mat_wheel_idx
            f.smooth = True
            faces.append(f)

    bmesh.ops.recalc_face_normals(bm, faces=faces)
    return faces


def _build_trolley_chassis_frame(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    bm = bmesh.new()
    is_cin = detail == "CINEMA"
    bseg = 2 if is_cin else 1

    # 1. Dos testeros cajón longitudinales (Y = ±1.85 m, X ∈ [-2.32, +2.32] m)
    for sy in (-1.85, 1.85):
        # Viga cajón central entre alojamientos de ruedas
        geo.add_beveled_box(
            bm, (0.0, sy, 2.09), (2.40, 0.34, 0.30),
            bevel_width=0.008, bevel_segments=bseg, mat_idx=m["caution_yellow"],
        )
        # Placas superiores continuas de testero (sobre ruedas)
        geo.add_beveled_box(
            bm, (0.0, sy, 2.21), (4.62, 0.36, 0.08),
            bevel_width=0.006, bevel_segments=bseg, mat_idx=m["caution_yellow"],
        )
        # Extremos cajón en voladizo fuera de las ruedas (X = ±2.14 m)
        for sx in (-1.0, 1.0):
            geo.add_beveled_box(
                bm, (sx * 2.13, sy, 2.09), (0.36, 0.34, 0.28),
                bevel_width=0.006, bevel_segments=bseg, mat_idx=m["caution_yellow"],
            )
            # Placa frontal de tope con franjas de seguridad
            geo.add_beveled_box(
                bm, (sx * 2.315, sy, 2.09), (0.025, 0.32, 0.26),
                bevel_width=0.004, bevel_segments=1, mat_idx=m["hazard_stripes"],
            )
            # Placas laterales de refuerzo alrededor de paso de rueda (X = ±1.65 m)
            for y_side in (-0.155, 0.155):
                geo.add_beveled_box(
                    bm, (sx * 1.65, sy + y_side, 2.18), (0.62, 0.032, 0.14),
                    bevel_width=0.004, bevel_segments=1, mat_idx=m["spacex_slate"],
                )
        # Cartelas verticales y costillas exteriores
        for rx in (-1.05, -0.55, 0.0, 0.55, 1.05):
            geo.add_beveled_box(
                bm, (rx, sy, 2.09), (0.035, 0.37, 0.26),
                bevel_width=0.003, bevel_segments=1, mat_idx=m["spacex_slate"],
            )
        # Cáncamos superiores de izado de testero
        for lx in (-2.05, 2.05):
            geo.add_beveled_box(
                bm, (lx, sy, 2.28), (0.14, 0.04, 0.11),
                bevel_width=0.004, bevel_segments=1, mat_idx=m["structural_steel"],
            )
            geo.add_cylinder_between(
                bm, (lx, sy - 0.03, 2.30), (lx, sy + 0.03, 2.30),
                r0=0.022, segs=10 if is_cin else 8, mat_idx=m["chrome_rod"],
            )

    # 2. Vigas transversales principales perfil I (X = ±1.28 m, Y = -1.68..+1.68 m)
    for tx in (-1.28, 1.28):
        geo.add_structural_beam(
            bm, (tx, -1.68, 2.08), (tx, 1.68, 2.08),
            profile="I", height=0.34, width=0.20, web_t=0.018, flange_t=0.024,
            bevel_width=0.004 if is_cin else 0.002, mat_idx=m["caution_yellow"],
        )
        # Cartelas triangulares de unión viga-testero
        for sy in (-1.58, 1.58):
            geo.add_beveled_box(
                bm, (tx, sy, 2.08), (0.34, 0.14, 0.30),
                bevel_width=0.005, bevel_segments=1, mat_idx=m["spacex_slate"],
            )
            if is_cin:
                for bx in (-0.11, 0.11):
                    for bz in (-0.09, 0.09):
                        geo.add_hex_bolt(
                            bm, (tx + bx, sy + (0.075 if sy > 0 else -0.075), 2.08 + bz),
                            normal=(0.0, 1.0 if sy > 0 else -1.0, 0.0),
                            bolt_radius=0.014, head_height=0.014, mat_idx=m["galvanized"],
                        )

    # 3. Largueros centrales portantes de bancada (Y = ±0.76 m) y sub-bastidor de tambores
    for ly in (-0.76, 0.76):
        geo.add_structural_beam(
            bm, (-1.28, ly, 2.11), (1.28, ly, 2.11),
            profile="I", height=0.26, width=0.18, web_t=0.014, flange_t=0.020,
            bevel_width=0.003, mat_idx=m["spacex_slate"],
        )
    for mx in (-0.52, 0.52):
        geo.add_structural_beam(
            bm, (mx, -1.55, 2.12), (mx, 1.25, 2.12),
            profile="H", height=0.22, width=0.18, web_t=0.014, flange_t=0.018,
            bevel_width=0.003, mat_idx=m["structural_steel"],
        )

    # 4. Cubierta mecanizada de maquinaria (Z = 2.22..2.26 m) con hueco central para paso de cables
    for sx in (-1.0, 1.0):
        geo.add_beveled_box(
            bm, (sx * 0.98, -0.08, 2.24), (0.62, 2.75, 0.04),
            bevel_width=0.005, bevel_segments=bseg, mat_idx=m["spacex_slate"],
        )
    for sy in (-1.06, 0.94):
        geo.add_beveled_box(
            bm, (0.0, sy, 2.24), (1.36, 0.80, 0.04),
            bevel_width=0.005, bevel_segments=bseg, mat_idx=m["spacex_slate"],
        )

    # 5. Viga ecualizadora central superior bajo puente (alojamiento de poleas ecualizadoras)
    geo.add_beveled_box(
        bm, (0.0, 0.0, 2.04), (1.42, 0.56, 0.22),
        bevel_width=0.006, bevel_segments=bseg, mat_idx=m["structural_steel"],
    )

    # 6. Placas de capacidad WLL (200t / 50t) y señalización en ambos testeros exteriores (libres de costillas en ±2.035 m)
    for sy_dir in (-1.0, 1.0):
        py_bezel = sy_dir * 2.038
        py_plate = sy_dir * 2.046
        geo.add_beveled_box(
            bm, (0.0, py_bezel, 2.10), (0.98, 0.012, 0.22),
            bevel_width=0.003, bevel_segments=1, mat_idx=m["spacex_slate"],
        )
        geo.add_beveled_box(
            bm, (0.0, py_plate, 2.10), (0.92, 0.010, 0.17),
            bevel_width=0.002, bevel_segments=1, mat_idx=m["wll_plate"],
        )
        for sx_sign in (-0.80, 0.80):
            geo.add_beveled_box(
                bm, (sx_sign, py_bezel, 2.10), (0.34, 0.012, 0.18),
                bevel_width=0.002, bevel_segments=1, mat_idx=m["spacex_slate"],
            )
            geo.add_beveled_box(
                bm, (sx_sign, py_plate, 2.10), (0.30, 0.010, 0.14),
                bevel_width=0.002, bevel_segments=1, mat_idx=m["safety_sign"],
            )

    obj = geo.finish_bmesh_to_object(
        "MCH_26_Trolley_Chassis_Frame", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_Trolley_BridgeX")
    return obj


def _build_endtruck_bogies_buffers(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    bm = bmesh.new()
    is_cin = detail == "CINEMA"
    w_segs = 26 if is_cin else 16
    bseg = 2 if is_cin else 1

    # 1. 4 ruedas forjadas de doble pestaña (X = ±1.65 m, Y = ±1.85 m, eje Z = 2.110 m -> fondo Z = 1.880 m)
    for wx in (-1.65, 1.65):
        for wy in (-1.85, 1.85):
            _add_flanged_crane_wheel(
                bm, (wx, wy, 2.110),
                tread_r=0.230, flange_r=0.262, width=0.180, bore_r=0.068,
                segs=w_segs, mat_wheel_idx=m["cast_iron"], mat_hub_idx=m["steel_304l"],
            )
            # Eje de rueda y 2 soportes de rodamiento (pillow blocks) a cada lado
            geo.add_cylinder_between(
                bm, (wx, wy - 0.21, 2.110), (wx, wy + 0.21, 2.110),
                r0=0.066, segs=14 if is_cin else 10, bevel_caps=0.004, mat_idx=m["steel_304l"],
            )
            for y_pb in (-0.17, 0.17):
                geo.add_beveled_box(
                    bm, (wx, wy + y_pb, 2.12), (0.24, 0.085, 0.19),
                    bevel_width=0.006, bevel_segments=bseg, mat_idx=m["cast_iron"],
                )
                geo.add_cylinder_between(
                    bm, (wx, wy + y_pb - 0.045, 2.110), (wx, wy + y_pb + 0.045, 2.110),
                    r0=0.095, segs=12 if is_cin else 8, bevel_caps=0.004, mat_idx=m["structural_steel"],
                )
                if is_cin:
                    for bx in (-0.085, 0.085):
                        geo.add_hex_bolt(
                            bm, (wx + bx, wy + y_pb, 2.22), normal=(0, 0, 1),
                            bolt_radius=0.012, head_height=0.012, mat_idx=m["galvanized"],
                        )

    # 2. 4 limpia-vías (rail sweepers) en extremos de testeros
    for sx in (-1.0, 1.0):
        for wy in (-1.85, 1.85):
            geo.add_beveled_box(
                bm, (sx * 2.08, wy, 1.945), (0.14, 0.22, 0.09),
                bevel_width=0.004, bevel_segments=1, mat_idx=m["hazard_stripes"],
            )

    # 3. 4 topes celulares pesados en X = ±2.400 m exacto (width_x = 4.800 m)
    for sx in (-1.0, 1.0):
        for wy in (-1.85, 1.85):
            # Placa base atornillada
            geo.add_beveled_box(
                bm, (sx * 2.33, wy, 2.09), (0.024, 0.24, 0.22),
                bevel_width=0.004, bevel_segments=1, mat_idx=m["structural_steel"],
            )
            # Cuerpo cónico/cilíndrico de caucho celular hasta X = ±2.400 m
            geo.add_cylinder_between(
                bm, (sx * 2.34, wy, 2.09), (sx * 2.400, wy, 2.09),
                r0=0.095, r1=0.082, segs=16 if is_cin else 10,
                bevel_caps=0.008, mat_idx=m["rubber_tire"],
            )

    # 4. Eje de transmisión de traslación transversal (X = +1.65 m) y motorreductor lateral
    geo.add_cylinder_between(
        bm, (1.65, -1.62, 2.110), (1.65, 1.62, 2.110),
        r0=0.034, segs=12 if is_cin else 8, mat_idx=m["galvanized"],
    )
    for cy in (-1.35, -0.45, 0.45, 1.35):
        geo.add_cylinder_between(
            bm, (1.65, cy - 0.045, 2.110), (1.65, cy + 0.045, 2.110),
            r0=0.062, segs=12 if is_cin else 8, bevel_caps=0.004, mat_idx=m["cast_iron"],
        )
    # Motorreductor de traslación del carro montado en X = +1.85, Y = -1.52
    geo.add_beveled_box(
        bm, (1.84, -1.56, 2.12), (0.28, 0.24, 0.26),
        bevel_width=0.008, bevel_segments=bseg, mat_idx=m["spacex_slate"],
    )
    geo.add_cylinder_between(
        bm, (1.84, -1.44, 2.12), (1.84, -1.06, 2.12),
        r0=0.115, segs=14 if is_cin else 10, bevel_caps=0.006, mat_idx=m["caution_yellow"],
    )

    obj = geo.finish_bmesh_to_object(
        "MCH_26_EndTruck_Bogies_Buffers", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_Trolley_BridgeX")
    return obj


def _build_walkway_guardrails(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    bm = bmesh.new()
    is_cin = detail == "CINEMA"
    bseg = 2 if is_cin else 1

    # 1. Plataforma antideslizante galvanizada lateral (+Y: Y ∈ [1.38, 2.08] m, X ∈ [-2.18, +2.18] m, top Z = 2.200 m)
    geo.add_beveled_box(
        bm, (0.0, 1.73, 2.18), (4.36, 0.70, 0.04),
        bevel_width=0.004, bevel_segments=bseg, mat_idx=m["galvanized"],
    )
    # Bastidor perimetral en perfil C bajo la pasarela
    for px in (-2.16, 2.16):
        geo.add_structural_beam(
            bm, (px, 1.38, 2.13), (px, 2.08, 2.13),
            profile="C", height=0.08, width=0.05, web_t=0.006, flange_t=0.008,
            bevel_width=0.002, mat_idx=m["structural_steel"],
        )
    # Costillas antideslizantes sobre el tramex
    n_ribs = 22 if is_cin else 12
    for i in range(n_ribs):
        rx = -2.05 + (4.10 * i) / max(1, n_ribs - 1)
        geo.add_beveled_box(
            bm, (rx, 1.73, 2.204), (0.018, 0.64, 0.008),
            bevel_width=0.001, bevel_segments=1, mat_idx=m["structural_steel"],
        )

    # 2. Plataforma de servicio secundaria (-Y: Y ∈ [-1.70, -1.26] m, X ∈ [-1.25, +0.45] m)
    geo.add_beveled_box(
        bm, (-0.40, -1.48, 2.24), (1.70, 0.44, 0.035),
        bevel_width=0.004, bevel_segments=1, mat_idx=m["galvanized"],
    )

    # 3. Barandilla perimetral reglamentaria en +Y: Z_base = 2.200, height = 0.978, rail_radius = 0.022 -> Z_max = 3.200 m exacto
    #    y Y = +2.078 -> Y_max = +2.100 m exacto
    rail_path = [
        (-2.16, 1.44, 2.200),
        (-2.16, 2.078, 2.200),
        (2.16, 2.078, 2.200),
        (2.16, 1.44, 2.200),
    ]
    geo.add_guardrail(
        bm,
        path_points=rail_path,
        height=0.978,
        post_spacing=1.08,
        rail_radius=0.022,
        kickplate_height=0.12,
        closed_loop=False,
        mat_rail_idx=m["caution_yellow"],
        mat_kick_idx=m["spacex_slate"],
    )

    obj = geo.finish_bmesh_to_object(
        "MCH_26_Walkway_Guardrails", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_Trolley_BridgeX")
    return obj


def _build_electrical_cabinet_festoon(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    bm = bmesh.new()
    is_cin = detail == "CINEMA"
    bseg = 2 if is_cin else 1

    # 1. Armario VFD/PLC estanco IP65 en lateral -Y (alcanza Y_min = -2.100 m exacto)
    #    X ∈ [-1.18, +0.26] m, Y ∈ [-2.090, -1.68] m, Z ∈ [2.26, 3.04] m
    geo.add_beveled_box(
        bm, (-0.46, -1.885, 2.65), (1.44, 0.41, 0.78),
        bevel_width=0.010, bevel_segments=bseg, mat_idx=m["spacex_slate"],
    )
    # Tejadillo inclinado de protección IP65
    geo.add_beveled_box(
        bm, (-0.46, -1.89, 3.05), (1.48, 0.44, 0.03),
        bevel_width=0.005, bevel_segments=1, mat_idx=m["structural_steel"],
    )
    # Doble puerta frontal rebajada hacia -Y (alcanzando Y = -2.100 m)
    for dx in (-0.82, -0.10):
        geo.add_beveled_box(
            bm, (dx, -2.092, 2.65), (0.68, 0.016, 0.70),
            bevel_width=0.004, bevel_segments=1, mat_idx=m["structural_steel"],
        )
        # Rejillas de ventilación inferiores
        for vz in (2.38, 2.42, 2.46):
            geo.add_beveled_box(
                bm, (dx, -2.098, vz), (0.42, 0.006, 0.014),
                bevel_width=0.001, bevel_segments=1, mat_idx=m["cast_iron"],
            )
    # Pantalla HMI iluminada, seccionador rojo, seta E-stop y placa de alta tensión
    geo.add_beveled_box(
        bm, (-0.82, -2.098, 2.76), (0.28, 0.008, 0.19),
        bevel_width=0.002, bevel_segments=1, mat_idx=m["hmi_screen"],
    )
    geo.add_beveled_box(
        bm, (-0.10, -2.098, 2.78), (0.22, 0.008, 0.16),
        bevel_width=0.002, bevel_segments=1, mat_idx=m["safety_sign"],
    )
    geo.add_cylinder_between(
        bm, (-0.46, -2.095, 2.78), (-0.46, -2.100, 2.78),
        r0=0.032, segs=12 if is_cin else 8, bevel_caps=0.004, mat_idx=m["safety_red"],
    )
    geo.add_cylinder_between(
        bm, (-0.46, -2.095, 2.66), (-0.46, -2.100, 2.66),
        r0=0.024, segs=12 if is_cin else 8, bevel_caps=0.004, mat_idx=m["safety_red"],
    )

    # 2. Torre de baliza LED de estado de grúa (sobre techo del armario hasta Z = 3.19 m)
    geo.add_cylinder_between(
        bm, (0.16, -1.88, 3.06), (0.16, -1.88, 3.11),
        r0=0.022, segs=10, mat_idx=m["structural_steel"],
    )
    for idx_led, mat_led in enumerate((m["led_green"], m["led_amber"], m["led_red"])):
        z0 = 3.11 + idx_led * 0.026
        geo.add_cylinder_between(
            bm, (0.16, -1.88, z0), (0.16, -1.88, z0 + 0.024),
            r0=0.034, segs=12 if is_cin else 8, bevel_caps=0.002, mat_idx=mat_led,
        )

    # 3. Carril superior tipo C para festón de cables y 4 bucles catenarios
    geo.add_structural_beam(
        bm, (-2.24, -1.96, 3.12), (2.24, -1.96, 3.12),
        profile="C", height=0.06, width=0.045, web_t=0.005, flange_t=0.007,
        bevel_width=0.001, mat_idx=m["galvanized"],
    )
    for sx_st in (-2.12, -1.10, 0.30, 1.25, 2.12):
        geo.add_structural_beam(
            bm, (sx_st, -1.96, 2.25), (sx_st, -1.96, 3.12),
            profile="RHS", height=0.055, width=0.055, web_t=0.005,
            bevel_width=0.002, mat_idx=m["structural_steel"],
        )
    # 5 carros colectores en carril C y 4 bucles catenarios de cable umbilical
    festoon_xs = [-2.10, -1.58, -1.06, -0.54, -0.02]
    for fx in festoon_xs:
        geo.add_beveled_box(
            bm, (fx, -1.96, 3.07), (0.09, 0.06, 0.05),
            bevel_width=0.003, bevel_segments=1, mat_idx=m["caution_yellow"],
        )
    hose_len_segs = 14 if is_cin else 8
    hose_rad_segs = 8 if is_cin else 6
    for i in range(len(festoon_xs) - 1):
        geo.add_catenary_hose(
            bm,
            (festoon_xs[i], -1.96, 3.04),
            (festoon_xs[i + 1], -1.96, 3.04),
            sag=0.28,
            radius=0.017,
            segs_length=hose_len_segs,
            segs_radial=hose_rad_segs,
            add_fittings=True,
            mat_hose_idx=m["rubber_hose"],
            mat_fitting_idx=m["brass"],
        )

    # Conductos de alimentación desde el armario VFD a ambos motores de elevación
    for mx in (-0.52, 0.52):
        geo.add_catenary_hose(
            bm,
            (mx * 0.65, -1.68, 2.52),
            (mx, -1.42, 2.78),
            sag=0.14,
            radius=0.016,
            segs_length=hose_len_segs,
            segs_radial=hose_rad_segs,
            add_fittings=True,
            mat_hose_idx=m["rubber_hose"],
            mat_fitting_idx=m["brass"],
        )

    obj = geo.finish_bmesh_to_object(
        "MCH_26_Electrical_Cabinet_Festoon", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_Trolley_BridgeX")
    return obj


def _build_single_hoist_drum(
    name: str,
    x_center: float,
    bone_name: str,
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    bm = bmesh.new()
    is_cin = detail == "CINEMA"
    d_segs = 28 if is_cin else 16
    n_wraps = 24 if is_cin else 12

    z_drum = 2.600
    # 1. Alma cilíndrica del tambor (Y ∈ [-0.62, +0.62] m, r = 0.238 m)
    geo.add_cylinder_between(
        bm, (x_center, -0.62, z_drum), (x_center, 0.62, z_drum),
        r0=0.238, segs=d_segs, bevel_caps=0.005, mat_idx=m["structural_steel"],
    )

    # 2. Surcos y espiras enrolladas de cable trenzado (Y ∈ [-0.56, +0.56] m)
    y_start, y_end = -0.56, 0.56
    pitch = (y_end - y_start) / n_wraps
    rope_r = min(0.016, pitch * 0.44)
    wrap_r = 0.238 + rope_r * 0.55
    for k in range(n_wraps):
        yc = y_start + (k + 0.5) * pitch
        geo.add_cylinder_between(
            bm, (x_center, yc - rope_r * 0.72, z_drum), (x_center, yc + rope_r * 0.72, z_drum),
            r0=wrap_r, segs=d_segs, bevel_caps=rope_r * 0.32, mat_idx=m["wire_rope"],
        )

    # 3. Bridas extremas mecanizadas y empernadas (Ø 0.64 m)
    for y_fl in (-0.645, 0.645):
        geo.add_flanged_bolt_ring(
            bm,
            center=(x_center, y_fl, z_drum),
            normal=(0.0, 1.0 if y_fl > 0 else -1.0, 0.0),
            flange_od=0.64,
            flange_id=0.14,
            flange_thick=0.045,
            pcd=0.38,
            bolt_count=12 if is_cin else 6,
            bolt_radius=0.011,
            add_nuts=False,
            segs_ring=d_segs,
            mat_flange_idx=m["cast_iron"],
            mat_bolt_idx=m["galvanized"],
        )

    # 4. Cuñas de anclaje de cable en brida y muñones de eje
    for sx_w in (-1.0, 1.0):
        geo.add_beveled_box(
            bm, (x_center + sx_w * 0.25, -0.60, z_drum), (0.045, 0.075, 0.055),
            bevel_width=0.003, bevel_segments=1, mat_idx=m["caution_yellow"],
        )
    geo.add_cylinder_between(
        bm, (x_center, -0.82, z_drum), (x_center, 0.82, z_drum),
        r0=0.072, segs=16 if is_cin else 10, bevel_caps=0.004, mat_idx=m["steel_304l"],
    )

    obj = geo.finish_bmesh_to_object(
        name, bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, bone_name)
    return obj


def _build_hoist_motors_gearboxes_brakes(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    bm = bmesh.new()
    is_cin = detail == "CINEMA"
    bseg = 2 if is_cin else 1
    c_segs = 18 if is_cin else 12
    z_axis = 2.600

    for mx in (-0.52, 0.52):
        # 1. Pedestales de rodamientos (4x en Y = ±0.72 m)
        for py in (-0.72, 0.72):
            geo.add_beveled_box(
                bm, (mx, py, 2.41), (0.28, 0.11, 0.30),
                bevel_width=0.006, bevel_segments=bseg, mat_idx=m["cast_iron"],
            )
            geo.add_cylinder_between(
                bm, (mx, py - 0.06, z_axis), (mx, py + 0.06, z_axis),
                r0=0.115, segs=c_segs, bevel_caps=0.005, mat_idx=m["cast_iron"],
            )
            if is_cin:
                for bx in (-0.10, 0.10):
                    geo.add_hex_bolt(
                        bm, (mx + bx, py, 2.265), normal=(0, 0, 1),
                        bolt_radius=0.012, head_height=0.012, mat_idx=m["galvanized"],
                    )

        # 2. Reductor planetario/helicoidal en +Y (Y = 0.82..1.20 m) + acoplamiento dentado
        geo.add_gear_or_sprocket(
            bm, center=(mx, 0.785, z_axis), axis=(0.0, 1.0, 0.0),
            pitch_radius=0.145, teeth=18 if is_cin else 12, thickness=0.055,
            bore_radius=0.055, hub_radius=0.088, is_sprocket=False, mat_idx=m["steel_304l"],
        )
        geo.add_beveled_box(
            bm, (mx, 1.01, z_axis - 0.03), (0.40, 0.36, 0.42),
            bevel_width=0.010, bevel_segments=bseg, mat_idx=m["spacex_slate"],
        )
        geo.add_beveled_box(
            bm, (mx, 1.01, 2.31), (0.46, 0.40, 0.10),
            bevel_width=0.005, bevel_segments=1, mat_idx=m["structural_steel"],
        )
        # Mirilla de aceite y tapón respiradero de latón
        geo.add_cylinder_between(
            bm, (mx, 1.01, z_axis + 0.18), (mx, 1.01, z_axis + 0.24),
            r0=0.022, segs=8, bevel_caps=0.003, mat_idx=m["brass"],
        )

        # 3. Freno electrohidráulico de disco en -Y (Y = -0.84 m)
        geo.add_cylinder_between(
            bm, (mx, -0.855, z_axis), (mx, -0.825, z_axis),
            r0=0.220, segs=22 if is_cin else 14, bevel_caps=0.003, mat_idx=m["steel_304l"],
        )
        # Pinzas de freno rojas y actuador hidráulico
        geo.add_beveled_box(
            bm, (mx + 0.21, -0.84, z_axis), (0.11, 0.12, 0.18),
            bevel_width=0.005, bevel_segments=1, mat_idx=m["safety_red"],
        )
        geo.add_hydraulic_cylinder(
            bm, (mx + 0.27, -0.84, 2.28), (mx + 0.27, -0.84, 2.66),
            bore_radius=0.042, rod_radius=0.022, barrel_ratio=0.58,
            add_ports=True, add_clevis=True, segs=12 if is_cin else 8,
            mat_barrel_idx=m["spacex_slate"], mat_rod_idx=m["chrome_rod"],
            mat_collar_idx=m["cast_iron"], mat_brass_idx=m["brass"],
        )

        # 4. Motor CA/servo aleteado (Y = -0.96..-1.46 m)
        geo.add_cylinder_between(
            bm, (mx, -0.96, z_axis), (mx, -1.42, z_axis),
            r0=0.195, segs=c_segs, bevel_caps=0.008, mat_idx=m["caution_yellow"],
        )
        # Caperuza ventilador trasera y tapas
        geo.add_cylinder_between(
            bm, (mx, -1.42, z_axis), (mx, -1.52, z_axis),
            r0=0.185, r1=0.155, segs=c_segs, bevel_caps=0.008, mat_idx=m["spacex_slate"],
        )
        # Bancada del motor sobre cubierta
        geo.add_beveled_box(
            bm, (mx, -1.19, 2.34), (0.34, 0.42, 0.16),
            bevel_width=0.005, bevel_segments=1, mat_idx=m["structural_steel"],
        )
        # Aletas radiales de refrigeración
        n_fins = 12 if is_cin else 6
        for kf in range(n_fins):
            ang = (2.0 * math.pi * kf) / n_fins
            fx = mx + math.cos(ang) * 0.205
            fz = z_axis + math.sin(ang) * 0.205
            geo.add_beveled_box(
                bm, (fx, -1.19, fz), (0.014, 0.42, 0.026),
                rot_euler=(0.0, -ang, 0.0),
                bevel_width=0.001, bevel_segments=1, mat_idx=m["caution_yellow"],
            )
        # Caja de bornes superior
        geo.add_beveled_box(
            bm, (mx, -1.08, z_axis + 0.22), (0.14, 0.14, 0.09),
            bevel_width=0.004, bevel_segments=1, mat_idx=m["spacex_slate"],
        )

    obj = geo.finish_bmesh_to_object(
        "MCH_26_Hoist_Motors_Gearboxes_Brakes", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_Trolley_BridgeX")
    return obj


def _build_wire_rope_falls(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    bm = bmesh.new()
    is_cin = detail == "CINEMA"
    r_segs = 10 if is_cin else 6

    # 1. Poleas ecualizadoras superiores (rígidas en CTRL_Trolley_BridgeX, Z = 1.98 m)
    for ex in (-0.28, 0.28):
        _add_grooved_sheave(
            bm, center=(ex, 0.0, 2.02), axis=(0.0, 1.0, 0.0),
            outer_r=0.18, groove_r=0.155, bore_r=0.045, width=0.06,
            segs=18 if is_cin else 12,
            mat_sheave_idx=m["cast_iron"], mat_hub_idx=m["steel_304l"],
        )

    # 2. Contrapeso del interruptor fin de carrera Anti-Two-Block (Z = 1.62..1.74 m)
    geo.add_cylinder_between(
        bm, (-0.12, 0.30, 1.62), (-0.12, 0.30, 1.74),
        r0=0.055, segs=12 if is_cin else 8, bevel_caps=0.006, mat_idx=m["caution_yellow"],
    )
    geo.add_cylinder_between(
        bm, (-0.12, 0.30, 1.74), (-0.12, 0.30, 2.02),
        r0=0.008, segs=6, mat_idx=m["galvanized"],
    )

    # 3. 8 ramales verticales de cable de acero (2x4 falls)
    #    Eje de tambores en X = ±0.52 m, radio de enrollamiento ~0.24 m -> tangentes en X = ±0.76 y ±0.28 m
    #    Eje de poleas en pasteca en X = ±0.52 m, Z = 1.06 m, radio garganta = 0.24 m -> tangentes idénticas!
    falls_xy = [
        (-0.76, -0.21), (-0.76, 0.07),
        (-0.28, -0.07), (-0.28, 0.21),
        (0.28, -0.21),  (0.28, 0.07),
        (0.76, -0.07),  (0.76, 0.21),
    ]
    z_top = 2.58
    z_bot = 1.06
    for fx, fy in falls_xy:
        geo.add_cylinder_between(
            bm, (fx, fy, z_bot), (fx, fy, z_top),
            r0=0.017, segs=r_segs, cap=True, bevel_caps=0.0, mat_idx=m["wire_rope"],
        )

    obj = geo.finish_bmesh_to_object(
        "MCH_26_Wire_Rope_Falls", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )

    # Ponderación dual: anillos superiores (z > 1.80 m) -> CTRL_Trolley_BridgeX;
    # anillos inferiores de los 8 ramales (z <= 1.50 m) -> CTRL_HookBlock_Z;
    # poleas ecualizadoras & Anti-Two-Block (z > 1.50 m) -> CTRL_Trolley_BridgeX
    w_top: List[Tuple[int, float]] = []
    w_bot: List[Tuple[int, float]] = []
    for v in obj.data.vertices:
        if v.co.z <= 1.50:
            w_bot.append((v.index, 1.0))
        else:
            w_top.append((v.index, 1.0))
    _bind_mesh_weighted(obj, arm_obj, {
        "CTRL_Trolley_BridgeX": w_top,
        "CTRL_HookBlock_Z": w_bot,
    })
    return obj


def _build_hook_block_sheaves(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    bm = bmesh.new()
    is_cin = detail == "CINEMA"
    bseg = 2 if is_cin else 1
    s_segs = 24 if is_cin else 14

    # 1. Dos bancos de 4 poleas ranuradas (X = ±0.52 m, Y = -0.21, -0.07, +0.07, +0.21 m, Z = 1.06 m)
    for bx in (-0.52, 0.52):
        for sy in (-0.21, -0.07, 0.07, 0.21):
            _add_grooved_sheave(
                bm, center=(bx, sy, 1.06), axis=(0.0, 1.0, 0.0),
                outer_r=0.275, groove_r=0.240, bore_r=0.075, width=0.068,
                segs=s_segs, mat_sheave_idx=m["cast_iron"], mat_hub_idx=m["steel_304l"],
            )
        # Bulón pasante central de banco de poleas + bridas circulares empernadas en caras exteriores
        geo.add_cylinder_between(
            bm, (bx, -0.45, 1.06), (bx, 0.45, 1.06),
            r0=0.074, segs=16 if is_cin else 10, bevel_caps=0.005, mat_idx=m["steel_304l"],
        )
        for y_dir in (-1.0, 1.0):
            geo.add_flanged_bolt_ring(
                bm,
                center=(bx, y_dir * 0.405, 1.06),
                normal=(0.0, y_dir, 0.0),
                flange_od=0.26,
                flange_id=0.145,
                flange_thick=0.024,
                pcd=0.205,
                bolt_count=8 if is_cin else 6,
                bolt_radius=0.011,
                add_nuts=False,
                segs_ring=18 if is_cin else 12,
                mat_flange_idx=m["spacex_slate"],
                mat_bolt_idx=m["galvanized"],
            )
            geo.add_cylinder_between(
                bm, (bx, y_dir * 0.425, 1.06), (bx, y_dir * 0.460, 1.06),
                r0=0.095, segs=16 if is_cin else 10, bevel_caps=0.006, mat_idx=m["chrome_rod"],
            )

    # 2. Placas laterales exteriores de pasteca con perfil rebajado para mostrar poleas superiores (Y = ±0.35 m)
    for sy_dir in (-1.0, 1.0):
        py_chk = sy_dir * 0.35
        # Cuerpo principal de placa lateral (Z = 0.72..1.18 m, dejando ver las poleas arriba hasta Z = 1.335 m!)
        geo.add_beveled_box(
            bm, (0.0, py_chk, 0.95), (1.72, 0.075, 0.46),
            bevel_width=0.012, bevel_segments=bseg, mat_idx=m["caution_yellow"],
        )
        # Puente central elevado entre bancos de poleas
        geo.add_beveled_box(
            bm, (0.0, py_chk, 1.24), (0.44, 0.075, 0.16),
            bevel_width=0.008, bevel_segments=1, mat_idx=m["caution_yellow"],
        )
        # Bandas de peligro diagonales en ambos extremos laterales
        for sx_hz in (-0.72, 0.72):
            geo.add_beveled_box(
                bm, (sx_hz, py_chk + sy_dir * 0.036, 0.95), (0.24, 0.014, 0.40),
                bevel_width=0.004, bevel_segments=1, mat_idx=m["hazard_stripes"],
            )
        # Marco biselado y placa central WLL 200t / 50t con 4 remaches
        geo.add_beveled_box(
            bm, (0.0, py_chk + sy_dir * 0.038, 0.96), (0.46, 0.014, 0.24),
            bevel_width=0.004, bevel_segments=1, mat_idx=m["spacex_slate"],
        )
        geo.add_beveled_box(
            bm, (0.0, py_chk + sy_dir * 0.044, 0.96), (0.42, 0.010, 0.20),
            bevel_width=0.003, bevel_segments=1, mat_idx=m["wll_plate"],
        )
        for rx_rv in (-0.18, 0.18):
            for rz_rv in (0.89, 1.03):
                geo.add_cylinder_between(
                    bm,
                    (rx_rv, py_chk + sy_dir * 0.046, rz_rv),
                    (rx_rv, py_chk + sy_dir * 0.054, rz_rv),
                    r0=0.009, segs=8, bevel_caps=0.002, mat_idx=m["brass"],
                )
        # Protectores superiores arqueados de cable sobre cada banco de poleas
        for bx in (-0.52, 0.52):
            geo.add_beveled_box(
                bm, (bx, py_chk + sy_dir * 0.025, 1.35), (0.58, 0.040, 0.045),
                bevel_width=0.005, bevel_segments=1, mat_idx=m["spacex_slate"],
            )

    # 3. Separadores laterales exteriores en X = ±0.86 m y tirantes de unión empernados
    for sx_end in (-0.86, 0.86):
        geo.add_beveled_box(
            bm, (sx_end, 0.0, 0.95), (0.09, 0.78, 0.44),
            bevel_width=0.010, bevel_segments=bseg, mat_idx=m["hazard_stripes"],
        )
    for tx in (-0.84, 0.0, 0.84):
        for tz in (0.78, 1.15):
            geo.add_cylinder_between(
                bm, (tx, -0.40, tz), (tx, 0.40, tz),
                r0=0.026, segs=10 if is_cin else 8, bevel_caps=0.003, mat_idx=m["galvanized"],
            )
    # Placas superiores guardacables en X = ±0.52 m, Y = ±0.35 m con pilares extremos
    for bx in (-0.52, 0.52):
        for sx_p in (-0.28, 0.28):
            for py_p in (-0.35, 0.35):
                geo.add_cylinder_between(
                    bm, (bx + sx_p, py_p, 1.16), (bx + sx_p, py_p, 1.35),
                    r0=0.020, segs=8, mat_idx=m["spacex_slate"],
                )

    # 4. Traviesa inferior forjada y alojamiento de rodamiento axial (Z = 0.58..0.76 m)
    geo.add_beveled_box(
        bm, (0.0, 0.0, 0.67), (1.36, 0.62, 0.18),
        bevel_width=0.010, bevel_segments=bseg, mat_idx=m["structural_steel"],
    )
    geo.add_cylinder_between(
        bm, (0.0, 0.0, 0.56), (0.0, 0.0, 0.78),
        r0=0.175, segs=18 if is_cin else 12, bevel_caps=0.008, mat_idx=m["cast_iron"],
    )

    obj = geo.finish_bmesh_to_object(
        "MCH_26_Hook_Block_Sheaves", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_HookBlock_Z")
    return obj


def _add_ramshorn_horn_solid(
    bm: bmesh.types.BMesh,
    side_sign: float,
    arc_segs: int,
    rad_segs: int,
    mat_idx: int,
) -> List[bmesh.types.BMFace]:
    """Barre un cuerno forjado Ramshorn estanco con asiento exacto en Z_min = 0.000 m."""
    # Puntos de control cúbicos en plano X-Z (sin auto-intersección)
    # Empieza dentro del núcleo forjado en X = sgn*0.03, Z = 0.25 -> baja hasta Z_min = 0.000 m
    # alrededor de t ~ 0.35 -> sube hacia el cuerno exterior y gira ligeramente hacia dentro en la punta.
    p0 = Vector((side_sign * 0.02, 0.0, 0.23))
    p1 = Vector((side_sign * 0.18, 0.0, 0.05))
    p2 = Vector((side_sign * 0.56, 0.0, 0.04))
    p3 = Vector((side_sign * 0.44, 0.0, 0.38))

    pts: List[Vector] = []
    r_xz_list: List[float] = []
    r_y_list: List[float] = []

    for i in range(arc_segs + 1):
        t = i / arc_segs
        omt = 1.0 - t
        pt = (
            (omt ** 3) * p0
            + 3.0 * (omt ** 2) * t * p1
            + 3.0 * omt * (t ** 2) * p2
            + (t ** 3) * p3
        )
        # Grosor forjado robusto en la garganta, afilándose suavemente hacia la punta
        rx = 0.092 * (1.0 - 0.62 * (t ** 1.35))
        ry = 0.088 * (1.0 - 0.64 * (t ** 1.35))
        pts.append(pt)
        r_xz_list.append(rx)
        r_y_list.append(ry)

    # Desplazar Z para que el punto más bajo del perfil toque exactamente Z = 0.000 m
    min_z_est = min(pts[i].z - r_xz_list[i] for i in range(len(pts)))
    z_shift = -min_z_est
    for pt in pts:
        pt.z += z_shift

    rings: List[List[bmesh.types.BMVert]] = []
    y_ax = Vector((0.0, 1.0, 0.0))
    for i in range(len(pts)):
        if i == 0:
            tg = (pts[1] - pts[0]).normalized()
        elif i == len(pts) - 1:
            tg = (pts[-1] - pts[-2]).normalized()
        else:
            tg = (pts[i + 1] - pts[i - 1]).normalized()
        n_xz = tg.cross(y_ax).normalized()
        rx = r_xz_list[i]
        ry = r_y_list[i]
        ring: List[bmesh.types.BMVert] = []
        for k in range(rad_segs):
            ang = (2.0 * math.pi * k) / rad_segs
            # Ligero aplanado trapezoidal típico de gancho forjado Ramshorn
            ca = math.cos(ang)
            sa = math.sin(ang)
            pos = pts[i] + n_xz * (ca * rx) + y_ax * (sa * ry)
            ring.append(bm.verts.new(pos))
        rings.append(ring)

    faces: List[bmesh.types.BMFace] = []
    faces.append(bm.faces.new(list(reversed(rings[0]))))
    faces.append(bm.faces.new(rings[-1]))
    for i in range(len(rings) - 1):
        ra = rings[i]
        rb = rings[i + 1]
        for k in range(rad_segs):
            nk = (k + 1) % rad_segs
            faces.append(bm.faces.new((ra[k], ra[nk], rb[nk], rb[k])))

    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True
    return faces


def _build_ramshorn_double_hook(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    bm = bmesh.new()
    is_cin = detail == "CINEMA"
    arc_segs = 26 if is_cin else 14
    rad_segs = 14 if is_cin else 8
    c_segs = 20 if is_cin else 12

    # 1. Vástago forjado, collarín de empuje y tuerca almenada superior (Z = 0.28..0.68 m)
    geo.add_cylinder_between(
        bm, (0.0, 0.0, 0.24), (0.0, 0.0, 0.62),
        r0=0.095, r1=0.088, segs=c_segs, bevel_caps=0.006, mat_idx=m["steel_304l"],
    )
    geo.add_cylinder_between(
        bm, (0.0, 0.0, 0.54), (0.0, 0.0, 0.60),
        r0=0.132, segs=c_segs, bevel_caps=0.005, mat_idx=m["chrome_rod"],
    )
    geo.add_cylinder_between(
        bm, (0.0, 0.0, 0.60), (0.0, 0.0, 0.68),
        r0=0.145, segs=6, bevel_caps=0.006, mat_idx=m["steel_304l"],
    )
    # Cubo central de transición forjada entre vástago y ambos cuernos
    geo.add_beveled_box(
        bm, (0.0, 0.0, 0.21), (0.24, 0.19, 0.22),
        bevel_width=0.018, bevel_segments=2 if is_cin else 1, mat_idx=m["steel_304l"],
    )

    # 2. Dos cuernos forjados simétricos Ramshorn (asiento exacto en Z_min = 0.000 m)
    for sgn in (-1.0, 1.0):
        _add_ramshorn_horn_solid(
            bm, side_sign=sgn, arc_segs=arc_segs, rad_segs=rad_segs, mat_idx=m["steel_304l"],
        )

    # 3. Doble pestillo de seguridad rojo cargado por resorte
    for sgn in (-1.0, 1.0):
        p_hinge = Vector((sgn * 0.11, 0.0, 0.37))
        p_tip = Vector((sgn * 0.42, 0.0, 0.35))
        geo.add_cylinder_between(
            bm, p_hinge - Vector((0, 0.045, 0)), p_hinge + Vector((0, 0.045, 0)),
            r0=0.016, segs=10 if is_cin else 8, bevel_caps=0.002, mat_idx=m["chrome_rod"],
        )
        geo.add_cylinder_between(
            bm, p_hinge, p_tip,
            r0=0.018, r1=0.014, segs=8, bevel_caps=0.002, mat_idx=m["safety_red"],
        )
        mid_latch = 0.5 * (p_hinge + p_tip)
        geo.add_beveled_box(
            bm, tuple(mid_latch), (0.28, 0.048, 0.022),
            bevel_width=0.002, bevel_segments=1, mat_idx=m["safety_red"],
        )

    obj = geo.finish_bmesh_to_object(
        "MCH_26_Ramshorn_Double_Hook", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_Ramshorn_SwivelZ")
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
            "tail": (0.0, 0.0, 0.45),
            "roll_deg": 0.0,
            "parent": None,
            "use_deform": False,
        },
        {
            "name": "CTRL_Trolley_BridgeX",
            "head": (0.0, 0.0, 2.05),
            "tail": (0.65, 0.0, 2.05),
            "roll_deg": 0.0,
            "parent": "Root",
            "loc_limits_m": {"x": (0.0, 0.0), "y": (-16.0, 16.0), "z": (0.0, 0.0)},
        },
        {
            "name": "CTRL_Hoist_DrumRot",
            "head": (-0.52, 0.0, 2.60),
            "tail": (-0.52, 0.70, 2.60),
            "roll_deg": 0.0,
            "parent": "CTRL_Trolley_BridgeX",
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (-3600.0, 3600.0), "z": (0.0, 0.0)},
        },
        {
            "name": "Hoist_Drum_R",
            "head": (0.52, 0.0, 2.60),
            "tail": (0.52, 0.70, 2.60),
            "roll_deg": 0.0,
            "parent": "CTRL_Trolley_BridgeX",
        },
        {
            "name": "CTRL_HookBlock_Z",
            "head": (0.0, 0.0, 1.02),
            "tail": (0.0, 0.0, 1.48),
            "roll_deg": 0.0,
            "parent": "CTRL_Trolley_BridgeX",
            "loc_limits_m": {"x": (0.0, 0.0), "y": (-45.0, 0.35), "z": (0.0, 0.0)},
        },
        {
            "name": "CTRL_Ramshorn_SwivelZ",
            "head": (0.0, 0.0, 0.48),
            "tail": (0.0, 0.0, 0.88),
            "roll_deg": 0.0,
            "parent": "CTRL_HookBlock_Z",
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (-180.0, 180.0), "z": (0.0, 0.0)},
        },
    ]
    arm_obj = geo.create_armature_rig(ARMATURE_NAME, bones_spec, coll, parent=root_obj)
    _add_copy_rot_y_inverted(arm_obj, "Hoist_Drum_R", "CTRL_Hoist_DrumRot")

    parts = [
        _build_trolley_chassis_frame(mats, m, coll, arm_obj, detail),
        _build_endtruck_bogies_buffers(mats, m, coll, arm_obj, detail),
        _build_walkway_guardrails(mats, m, coll, arm_obj, detail),
        _build_electrical_cabinet_festoon(mats, m, coll, arm_obj, detail),
        _build_single_hoist_drum("MCH_26_Drums_Drives_Brakes_L", -0.52, "CTRL_Hoist_DrumRot", mats, m, coll, arm_obj, detail),
        _build_single_hoist_drum("MCH_26_Drums_Drives_Brakes_R", 0.52, "Hoist_Drum_R", mats, m, coll, arm_obj, detail),
        _build_hoist_motors_gearboxes_brakes(mats, m, coll, arm_obj, detail),
        _build_wire_rope_falls(mats, m, coll, arm_obj, detail),
        _build_hook_block_sheaves(mats, m, coll, arm_obj, detail),
        _build_ramshorn_double_hook(mats, m, coll, arm_obj, detail),
    ]

    geo.ground_asset_to_z0(root_obj)
    pbr.deduplicate_materials(parts)
    for obj in parts:
        geo.ensure_mesh_uvs(obj, method="BOX", scale=0.5)

    bpy.context.view_layer.update()
    total_tris = sum(sum(max(1, len(p.vertices) - 2) for p in o.data.polygons) for o in parts)

    if detail == "WEBGL" and total_tris >= 57000:
        ratio = max(0.40, min(0.95, 51000.0 / float(total_tris)))
        for o in parts:
            if len(o.data.polygons) > 120:
                dec = o.modifiers.new(name="WebGL_Decimate", type="DECIMATE")
                dec.ratio = ratio
                bpy.context.view_layer.objects.active = o
                bpy.ops.object.modifier_apply(modifier=dec.name)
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
