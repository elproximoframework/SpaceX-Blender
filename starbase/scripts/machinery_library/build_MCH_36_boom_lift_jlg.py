"""Builder paramétrico Cinema Hero & WebGL para MCH_36_boom_lift_jlg.

Plataforma elevadora telescópica/articulada JLG 1350SJP Ultra-Boom en postura de
transporte plegada (11.86 x 2.49 x 3.05 m), con ejes en X extensibles hasta 3.81 m,
neumáticos todoterreno Ø 1.12 m, torreta giratoria con capós abatibles, pluma
telescópica de 3 etapas con cadena portacables, plumín articulado, cesta de trabajo
autonivelante con consola y rig Armature `Rig_MCH_36`.

Uso CLI:
  blender --background --factory-startup --python build_MCH_36_boom_lift_jlg.py -- --profile BOTH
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

ASSET_ID = "MCH_36_boom_lift_jlg"
FAMILY = "W7"
ARMATURE_NAME = "Rig_MCH_36"

# Geometría de referencia (+X adelante, +Y izquierda, +Z arriba)
WHEEL_REAR_X = -4.900
WHEEL_FRONT_X = -1.090
WHEEL_Y = 1.025
WHEEL_R = 0.560
WHEEL_W = 0.440

PIVOT_REAR_X = -3.650
PIVOT_FRONT_X = -2.340
PIVOT_Y = 0.320

TURRET_X = -3.000
BOOM_PIVOT = Vector((-5.100, 0.0, 2.660))
BOOM_NOSE = Vector((5.650, 0.0, 2.770))
JIB_PIVOT = Vector((5.650, 0.0, 2.700))
JIB_TIP = Vector((4.800, 0.0, 0.560))
LUFF_BASE = Vector((-3.450, 0.0, 1.620))
LUFF_TIP = Vector((-1.150, 0.0, 2.400))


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


def _tier_params(detail: str) -> Dict[str, object]:
    if detail == "WEBGL":
        return {
            "cyl": 10,
            "bevel": 1,
            "gear_teeth": 20,
            "tire_segs": 16,
            "tread_lugs": 12,
            "louvers": 5,
            "drag_pitch": 0.34,
            "hose_len": 8,
            "hose_rad": 6,
            "mesh_bars": 6,
            "bolts": 0,
        }
    return {
        "cyl": 16,
        "bevel": 2,
        "gear_teeth": 32,
        "tire_segs": 24,
        "tread_lugs": 18,
        "louvers": 8,
        "drag_pitch": 0.14,
        "hose_len": 14,
        "hose_rad": 10,
        "mesh_bars": 12,
        "bolts": 1,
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


def _finish_multi_bone_bmeshes(
    name: str,
    bone_bms: List[Tuple[str, bmesh.types.BMesh]],
    mats: Sequence[bpy.types.Material],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    sharp_angle_deg: Optional[float] = 35.0,
    uv_mode: str = "BOX",
    uv_scale: float = 0.5,
) -> bpy.types.Object:
    """Procesa cada sub-BMesh por hueso de forma aislada (normales, UV, split_edges)
    y los combina en un único Mesh sin reordenar índices ni mezclar grupos de vértices."""
    combined_bm = bmesh.new()
    comb_uv = combined_bm.loops.layers.uv.verify()
    bone_vert_refs: Dict[str, List[bmesh.types.BMVert]] = {}

    try:
        for bone_name, sub_bm in bone_bms:
            try:
                sub_bm.normal_update()
                if sub_bm.faces:
                    visited = set()
                    for f in sub_bm.faces:
                        if f in visited:
                            continue
                        comp: List[bmesh.types.BMFace] = []
                        q = [f]
                        visited.add(f)
                        while q:
                            cur = q.pop()
                            comp.append(cur)
                            for e in cur.edges:
                                for lf in e.link_faces:
                                    if lf not in visited:
                                        visited.add(lf)
                                        q.append(lf)
                        bmesh.ops.recalc_face_normals(sub_bm, faces=comp)

                uv_upper = uv_mode.upper()
                if uv_upper == "CYL":
                    geo.apply_cylindrical_uv(sub_bm, scale=uv_scale)
                elif uv_upper == "POLAR":
                    geo.apply_polar_uv(sub_bm, scale=uv_scale)
                else:
                    geo.apply_box_uv(sub_bm, scale=uv_scale)

                if sharp_angle_deg is not None and sub_bm.edges:
                    thresh = math.radians(sharp_angle_deg)
                    sharp_edges = [
                        e for e in sub_bm.edges
                        if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > thresh
                    ]
                    if sharp_edges:
                        bmesh.ops.split_edges(sub_bm, edges=sharp_edges)

                sub_uv = sub_bm.loops.layers.uv.verify()
                sub_bm.verts.ensure_lookup_table()
                v_map: Dict[bmesh.types.BMVert, bmesh.types.BMVert] = {}
                b_refs = bone_vert_refs.setdefault(bone_name, [])
                for sv in sub_bm.verts:
                    nv = combined_bm.verts.new(sv.co)
                    v_map[sv] = nv
                    b_refs.append(nv)

                for sf in sub_bm.faces:
                    try:
                        nf = combined_bm.faces.new([v_map[lp.vert] for lp in sf.loops])
                    except ValueError:
                        continue
                    nf.material_index = sf.material_index
                    nf.smooth = True
                    for nlp, slp in zip(nf.loops, sf.loops):
                        nlp[comb_uv].uv = slp[sub_uv].uv
            finally:
                sub_bm.free()

        combined_bm.normal_update()
        combined_bm.verts.ensure_lookup_table()
        combined_bm.verts.index_update()

        groups: Dict[str, List[int]] = {
            bname: [v.index for v in vrefs]
            for bname, vrefs in bone_vert_refs.items()
        }

        mesh = bpy.data.meshes.new(name)
        combined_bm.to_mesh(mesh)
        mesh.update()
    finally:
        combined_bm.free()

    for mat in mats:
        mesh.materials.append(mat)

    obj = bpy.data.objects.new(name, mesh)
    coll.objects.link(obj)
    assigned_count = sum(len(idxs) for idxs in groups.values())
    if assigned_count != len(mesh.vertices):
        raise RuntimeError(
            f"{name}: desajuste de vértices asignados ({assigned_count} vs {len(mesh.vertices)})"
        )
    _bind_mesh_multi_groups(obj, arm_obj, groups)
    return obj


def _add_axle_transform_constraint(
    arm_obj: bpy.types.Object,
    bone_name: str,
    target_bone: str,
    rot_z_deg: float,
) -> None:
    pb = arm_obj.pose.bones.get(bone_name)
    if pb is None:
        return
    con = pb.constraints.new(type="TRANSFORM")
    con.target = arm_obj
    con.subtarget = target_bone
    con.owner_space = "LOCAL"
    con.target_space = "LOCAL"
    con.map_from = "LOCATION"
    con.from_min_y = 0.0
    con.from_max_y = 0.66
    con.map_to = "ROTATION"
    con.map_to_y_from = "Y"
    con.to_min_y_rot = 0.0
    con.to_max_y_rot = math.radians(rot_z_deg)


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


def _add_damped_track(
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
    old_mesh_mat = bpy.data.materials.get("MCH_Mat_Steel_Mesh_Woven")
    if old_mesh_mat is not None and old_mesh_mat.users == 0:
        bpy.data.materials.remove(old_mesh_mat)
    lib["steel_mesh_woven"] = pbr.make_bare_metal_mat(
        "MCH_Mat_Steel_Mesh_Woven",
        hex_color="#2A3037",
        metallic=0.86,
        rough_min=0.38,
        rough_max=0.56,
        bump_strength=0.06,
        ao_strength=0.45,
        profile=profile,
    )
    lib["jlg_cream"] = pbr.make_industrial_paint_mat(
        "MCH_Mat_JLG_Cream",
        hex_color="#D8CFC0",
        wear_amount=0.20,
        grime_ao_strength=0.35,
        metallic=0.12,
        rough_min=0.34,
        rough_max=0.50,
        coat_weight=0.32,
        profile=profile,
    )
    ordered_keys = [
        "jlg_orange",        # 0
        "jlg_cream",         # 1
        "spacex_slate",      # 2
        "structural_steel",  # 3
        "cast_iron",         # 4
        "galvanized",        # 5
        "chrome_rod",        # 6
        "brass",             # 7
        "rubber_tire",       # 8
        "rubber_hose",       # 9
        "foam_dark",         # 10
        "steel_mesh_woven",  # 11
        "hazard_stripes",    # 12
        "safety_sign",       # 13
        "wll_plate",         # 14
        "safety_red",        # 15
        "caution_yellow",    # 16
        "hmi_screen",        # 17
        "led_amber",         # 18
        "led_green",         # 19
    ]
    mats = [lib[k] for k in ordered_keys]
    idx_map = {k: i for i, k in enumerate(ordered_keys)}
    return mats, idx_map


def _build_chassis_undercarriage(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    tp = _tier_params(detail)
    bm = bmesh.new()

    # Bastidor central entre ejes (X = -5.15..-0.85, Y = -0.62..+0.62, Z = 0.36..1.06)
    geo.add_beveled_box(
        bm,
        center=(-3.00, 0.0, 0.71),
        dims=(4.30, 1.24, 0.70),
        bevel_width=0.03,
        bevel_segments=int(tp["bevel"]),
        mat_idx=m["jlg_orange"],
    )
    # Mamparos delantero y trasero inclinados + orejetas de amarre / izado
    for sx in (-1.0, 1.0):
        geo.add_beveled_box(
            bm,
            center=(-3.00 + sx * 2.18, 0.0, 0.72),
            dims=(0.18, 1.08, 0.56),
            bevel_width=0.02,
            bevel_segments=1,
            mat_idx=m["structural_steel"],
        )
        for sy in (-0.42, 0.42):
            geo.add_beveled_box(
                bm,
                center=(-3.00 + sx * 2.24, sy, 0.52),
                dims=(0.16, 0.08, 0.18),
                bevel_width=0.01,
                bevel_segments=1,
                mat_idx=m["cast_iron"],
            )

    # Placa lateral de extensión de ejes <-> con marco biselado oscuro y bloque hidráulico interno
    for sy in (-0.63, 0.63):
        sgn_sy = 1.0 if sy > 0 else -1.0
        geo.add_beveled_box(
            bm,
            center=(-3.00, sy, 0.74),
            dims=(0.98, 0.032, 0.28),
            bevel_width=0.008,
            bevel_segments=1,
            mat_idx=m["cast_iron"],
        )
        geo.add_beveled_box(
            bm,
            center=(-3.00, sy + sgn_sy * 0.012, 0.74),
            dims=(0.90, 0.016, 0.21),
            bevel_width=0.004,
            bevel_segments=1,
            mat_idx=m["wll_plate"],
        )
    # Cilindros internos de extensión de ejes en X
    for cx in (-3.65, -2.34):
        geo.add_hydraulic_cylinder(
            bm,
            (cx, -0.48, 0.56),
            (cx, 0.48, 0.56),
            bore_radius=0.065,
            rod_radius=0.038,
            segs=int(tp["cyl"]),
            add_ports=(detail == "CINEMA"),
            mat_barrel_idx=m["spacex_slate"],
            mat_rod_idx=m["chrome_rod"],
            mat_collar_idx=m["cast_iron"],
            mat_brass_idx=m["brass"],
        )

    # Pedestal central de corona dentada de giro Ø 1.26 m (Z = 1.06..1.24 m)
    geo.add_gear_or_sprocket(
        bm,
        center=(-3.00, 0.0, 1.15),
        axis=(0.0, 0.0, 1.0),
        pitch_radius=0.63,
        teeth=int(tp["gear_teeth"]),
        thickness=0.18,
        bore_radius=0.35,
        hub_radius=0.48,
        is_sprocket=False,
        mat_idx=m["cast_iron"],
    )

    obj = geo.finish_bmesh_to_object(
        "MCH_36_Chassis_Undercarriage",
        bm,
        mats,
        coll,
        parent=arm_obj,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, "Root")
    return obj


def _build_axle_arms_4x(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    tp = _tier_params(detail)
    bone_bms: List[Tuple[str, bmesh.types.BMesh]] = []

    axle_defs = [
        ("Axle_RL", "Wheel_Steer_RL", Vector((PIVOT_REAR_X, PIVOT_Y, WHEEL_R)), Vector((WHEEL_REAR_X, WHEEL_Y, WHEEL_R))),
        ("Axle_RR", "Wheel_Steer_RR", Vector((PIVOT_REAR_X, -PIVOT_Y, WHEEL_R)), Vector((WHEEL_REAR_X, -WHEEL_Y, WHEEL_R))),
        ("Axle_FL", "Wheel_Steer_FL", Vector((PIVOT_FRONT_X, PIVOT_Y, WHEEL_R)), Vector((WHEEL_FRONT_X, WHEEL_Y, WHEEL_R))),
        ("Axle_FR", "Wheel_Steer_FR", Vector((PIVOT_FRONT_X, -PIVOT_Y, WHEEL_R)), Vector((WHEEL_FRONT_X, -WHEEL_Y, WHEEL_R))),
    ]

    for axle_bone, steer_bone, p_piv, p_hub in axle_defs:
        bm_axle = bmesh.new()
        # Brazo oscilante cajón naranja
        geo.add_structural_beam(
            bm_axle,
            tuple(p_piv),
            tuple(p_hub - Vector((0.0, (0.24 if p_hub.y > 0 else -0.24), 0.0))),
            profile="RHS",
            height=0.28,
            width=0.22,
            web_t=0.025,
            bevel_width=0.008,
            mat_idx=m["jlg_orange"],
        )
        # Casquillo pivote en chasis + bulón vertical
        geo.add_cylinder_between(
            bm_axle,
            (p_piv.x, p_piv.y, p_piv.z - 0.19),
            (p_piv.x, p_piv.y, p_piv.z + 0.19),
            r0=0.14,
            segs=int(tp["cyl"]),
            bevel_caps=0.015,
            mat_idx=m["cast_iron"],
        )
        # Manguera hidráulica hacia mangueta
        geo.add_catenary_hose(
            bm_axle,
            (p_piv.x, p_piv.y, p_piv.z + 0.16),
            (p_hub.x, p_hub.y * 0.78, p_hub.z + 0.12),
            sag=0.08,
            radius=0.022,
            segs_length=int(tp["hose_len"]),
            segs_radial=int(tp["hose_rad"]),
            add_fittings=True,
            mat_hose_idx=m["rubber_hose"],
            mat_fitting_idx=m["brass"],
        )
        bone_bms.append((axle_bone, bm_axle))

        # Horquilla de dirección y cilindro de dirección en extremo del brazo
        bm_steer = bmesh.new()
        sgn_y = 1.0 if p_hub.y > 0 else -1.0
        geo.add_cylinder_between(
            bm_steer,
            (p_hub.x, p_hub.y - sgn_y * 0.25, p_hub.z - 0.20),
            (p_hub.x, p_hub.y - sgn_y * 0.25, p_hub.z + 0.20),
            r0=0.095,
            segs=int(tp["cyl"]),
            bevel_caps=0.01,
            mat_idx=m["cast_iron"],
        )
        geo.add_cylinder_between(
            bm_steer,
            (p_hub.x, p_hub.y - sgn_y * 0.26, p_hub.z),
            (p_hub.x, p_hub.y - sgn_y * 0.05, p_hub.z),
            r0=0.11,
            segs=int(tp["cyl"]),
            bevel_caps=0.01,
            mat_idx=m["structural_steel"],
        )
        geo.add_hydraulic_cylinder(
            bm_steer,
            (p_hub.x - 0.18, p_hub.y - sgn_y * 0.36, p_hub.z - 0.10),
            (p_hub.x + 0.16, p_hub.y - sgn_y * 0.28, p_hub.z - 0.10),
            bore_radius=0.038,
            rod_radius=0.022,
            segs=int(tp["cyl"]),
            add_ports=False,
            mat_barrel_idx=m["spacex_slate"],
            mat_rod_idx=m["chrome_rod"],
            mat_collar_idx=m["cast_iron"],
            mat_brass_idx=m["brass"],
        )
        bone_bms.append((steer_bone, bm_steer))

    return _finish_multi_bone_bmeshes(
        "MCH_36_Axle_Arms_4x",
        bone_bms,
        mats,
        coll,
        arm_obj,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.5,
    )


def _build_wheels_tires_4x(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    tp = _tier_params(detail)
    bone_bms: List[Tuple[str, bmesh.types.BMesh]] = []

    wheel_defs = [
        ("Wheel_Spin_RL", (WHEEL_REAR_X, WHEEL_Y, WHEEL_R)),
        ("Wheel_Spin_RR", (WHEEL_REAR_X, -WHEEL_Y, WHEEL_R)),
        ("Wheel_Spin_FL", (WHEEL_FRONT_X, WHEEL_Y, WHEEL_R)),
        ("Wheel_Spin_FR", (WHEEL_FRONT_X, -WHEEL_Y, WHEEL_R)),
    ]

    for w_bone, w_pos in wheel_defs:
        bm_w = bmesh.new()
        geo.add_wheel_tire_assembly(
            bm_w,
            center=w_pos,
            axis=(0.0, 1.0, 0.0),
            outer_radius=WHEEL_R,
            width=WHEEL_W,
            rim_radius_ratio=0.55,
            tread_lugs=int(tp["tread_lugs"]),
            segs=int(tp["tire_segs"]),
            mat_tire_idx=m["rubber_tire"],
            mat_rim_idx=m["galvanized"],
            mat_bolt_idx=m["cast_iron"],
        )
        # Cubo reductor planetario exterior
        sgn_y = 1.0 if w_pos[1] > 0 else -1.0
        geo.add_cylinder_between(
            bm_w,
            (w_pos[0], w_pos[1] + sgn_y * 0.14, w_pos[2]),
            (w_pos[0], w_pos[1] + sgn_y * 0.22, w_pos[2]),
            r0=0.16,
            segs=int(tp["cyl"]),
            bevel_caps=0.015,
            mat_idx=m["cast_iron"],
        )
        bone_bms.append((w_bone, bm_w))

    return _finish_multi_bone_bmeshes(
        "MCH_36_Wheels_Tires_4x",
        bone_bms,
        mats,
        coll,
        arm_obj,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.5,
    )


def _build_turret_superstructure(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    tp = _tier_params(detail)
    bm = bmesh.new()

    # Plataforma base de torreta (X = -5.75..-1.15, Y = -1.00..+1.00, Z = 1.24..1.52)
    geo.add_beveled_box(
        bm,
        center=(-3.45, 0.0, 1.38),
        dims=(4.60, 2.00, 0.28),
        bevel_width=0.025,
        bevel_segments=int(tp["bevel"]),
        mat_idx=m["structural_steel"],
    )
    # Contrapeso trasero envolvente (hasta X_min = -5.930 m exacto)
    geo.add_beveled_box(
        bm,
        center=(-5.38, 0.0, 1.80),
        dims=(1.10, 2.04, 0.96),
        bevel_width=0.05,
        bevel_segments=int(tp["bevel"]),
        mat_idx=m["cast_iron"],
    )
    # Paragolpes trasero con franjas de peligro (X = -5.930 m)
    geo.add_beveled_box(
        bm,
        center=(-5.915, 0.0, 1.48),
        dims=(0.03, 1.92, 0.26),
        bevel_width=0.005,
        bevel_segments=1,
        mat_idx=m["hazard_stripes"],
    )

    # Capós laterales abatibles (gull-wing) en naranja JLG con inclinación frontal
    for sy in (-0.64, 0.64):
        geo.add_beveled_box(
            bm,
            center=(-3.15, sy, 1.92),
            dims=(3.75, 0.72, 0.86),
            bevel_width=0.045,
            bevel_segments=int(tp["bevel"]),
            mat_idx=m["jlg_orange"],
        )
        # Morros inclinados hacia el eje delantero (hasta X = -1.05)
        geo.add_beveled_box(
            bm,
            center=(-1.38, sy, 1.72),
            dims=(0.66, 0.68, 0.56),
            rot_euler=(0.0, 0.36, 0.0),
            bevel_width=0.03,
            bevel_segments=int(tp["bevel"]),
            mat_idx=m["jlg_orange"],
        )
        # Rejillas de refrigeración en capós (sin solapar placa lateral)
        sgn_y = 1.0 if sy > 0 else -1.0
        for k in range(int(tp["louvers"])):
            lx = -3.45 + (1.30 * k) / max(1, int(tp["louvers"]) - 1)
            geo.add_beveled_box(
                bm,
                center=(lx, sy + sgn_y * 0.365, 1.98),
                dims=(0.12, 0.03, 0.42),
                bevel_width=0.004,
                bevel_segments=1,
                mat_idx=m["spacex_slate"],
            )
        # Cierres de capó T-latch
        for lx in (-4.40, -1.90):
            geo.add_beveled_box(
                bm,
                center=(lx, sy + sgn_y * 0.37, 1.62),
                dims=(0.09, 0.03, 0.14),
                bevel_width=0.004,
                bevel_segments=1,
                mat_idx=m["cast_iron"],
            )

    # Caja de control inferior empotrada (lado derecho -Y) con HMI, seta de emergencia y placa
    geo.add_beveled_box(
        bm,
        center=(-4.20, -1.03, 1.88),
        dims=(0.82, 0.08, 0.56),
        bevel_width=0.015,
        bevel_segments=1,
        mat_idx=m["spacex_slate"],
    )
    geo.add_beveled_box(
        bm,
        center=(-4.33, -1.075, 1.94),
        dims=(0.24, 0.02, 0.18),
        bevel_width=0.003,
        bevel_segments=1,
        mat_idx=m["hmi_screen"],
    )
    geo.add_cylinder_between(
        bm,
        (-4.00, -1.07, 1.86),
        (-4.00, -1.12, 1.86),
        r0=0.032,
        segs=10,
        bevel_caps=0.004,
        mat_idx=m["safety_red"],
    )
    # Placa WLL en el faldón estructural inferior (Z <= 1.50 m, totalmente despejada de rejillas Z in [1.77, 2.19])
    geo.add_beveled_box(
        bm,
        center=(-2.55, -1.015, 1.38),
        dims=(0.82, 0.032, 0.23),
        bevel_width=0.008,
        bevel_segments=1,
        mat_idx=m["cast_iron"],
    )
    geo.add_beveled_box(
        bm,
        center=(-2.55, -1.028, 1.38),
        dims=(0.74, 0.016, 0.17),
        bevel_width=0.004,
        bevel_segments=1,
        mat_idx=m["wll_plate"],
    )
    for rx_off in (-0.34, 0.34):
        for rz_off in (-0.065, 0.065):
            geo.add_cylinder_between(
                bm,
                (-2.55 + rx_off, -1.026, 1.38 + rz_off),
                (-2.55 + rx_off, -1.038, 1.38 + rz_off),
                r0=0.009,
                segs=6,
                mat_idx=m["galvanized"],
            )

    # Escape diésel vertical con protector perforado y baliza ámbar superior
    geo.add_cylinder_between(
        bm, (-4.55, 0.65, 2.25), (-4.55, 0.65, 2.78),
        r0=0.06, segs=int(tp["cyl"]), bevel_caps=0.008, mat_idx=m["cast_iron"],
    )
    geo.add_cylinder_between(
        bm, (-4.55, 0.65, 2.34), (-4.55, 0.65, 2.68),
        r0=0.095, segs=int(tp["cyl"]), bevel_caps=0.005, mat_idx=m["galvanized"],
    )
    geo.add_cylinder_between(
        bm, (-5.10, -0.72, 2.28), (-5.10, -0.72, 2.48),
        r0=0.065, segs=int(tp["cyl"]), bevel_caps=0.01, mat_idx=m["led_amber"],
    )

    # Caballete vertical negro de pivote de pluma (Z = 1.52..2.86, X = -5.10)
    for sy_r in (-0.28, 0.28):
        geo.add_beveled_box(
            bm,
            center=(-5.05, sy_r, 2.18),
            dims=(0.62, 0.08, 1.32),
            bevel_width=0.015,
            bevel_segments=1,
            mat_idx=m["spacex_slate"],
        )
    geo.add_cylinder_between(
        bm,
        (BOOM_PIVOT.x, -0.36, BOOM_PIVOT.z),
        (BOOM_PIVOT.x, 0.36, BOOM_PIVOT.z),
        r0=0.085,
        segs=int(tp["cyl"]),
        bevel_caps=0.01,
        mat_idx=m["galvanized"],
    )
    # Orejeta para base del cilindro de elevación
    geo.add_beveled_box(
        bm,
        center=(LUFF_BASE.x, 0.0, LUFF_BASE.z - 0.10),
        dims=(0.36, 0.24, 0.30),
        bevel_width=0.015,
        bevel_segments=1,
        mat_idx=m["structural_steel"],
    )

    obj = geo.finish_bmesh_to_object(
        "MCH_36_Turret_Superstructure",
        bm,
        mats,
        coll,
        parent=arm_obj,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_Turret_SlewZ")
    return obj


def _build_boom_base_dragchain(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    tp = _tier_params(detail)
    bone_bms: List[Tuple[str, bmesh.types.BMesh]] = []

    # 1. Tramo exterior de la pluma principal (CREMA JLG, 10.75 m, X = -5.35..+5.65)
    bm_boom = bmesh.new()
    boom_dir = (BOOM_NOSE - BOOM_PIVOT).normalized()
    p_butt = BOOM_PIVOT - boom_dir * 0.25
    geo.add_structural_beam(
        bm_boom,
        tuple(p_butt),
        tuple(BOOM_NOSE),
        profile="RHS",
        height=0.50,
        width=0.40,
        web_t=0.032,
        bevel_width=0.012,
        mat_idx=m["jlg_cream"],
    )
    # Tapa trasera maciza de la pluma + collarín frontal de desgaste (sube a Z_max = 3.050 m)
    geo.add_beveled_box(
        bm_boom,
        center=tuple(p_butt + boom_dir * 0.14),
        dims=(0.30, 0.42, 0.52),
        bevel_width=0.015,
        bevel_segments=1,
        mat_idx=m["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_boom,
        center=(BOOM_NOSE.x - 0.18, 0.0, 2.79),
        dims=(0.38, 0.46, 0.52),
        bevel_width=0.015,
        bevel_segments=1,
        mat_idx=m["spacex_slate"],
    )
    # Patines UHMW oscuros en boca frontal
    for sy_p, sz_p in ((0.0, 3.035), (0.0, 2.505), (-0.215, 2.77), (0.215, 2.77)):
        geo.add_beveled_box(
            bm_boom,
            center=(BOOM_NOSE.x - 0.14, sy_p, sz_p),
            dims=(0.24, 0.14 if sy_p == 0 else 0.03, 0.03 if sy_p == 0 else 0.14),
            bevel_width=0.004,
            bevel_segments=1,
            mat_idx=m["foam_dark"],
        )

    # Canaleta lateral galvanizada en U (lado derecho -Y) + cadena portacables articulada
    geo.add_structural_beam(
        bm_boom,
        (-4.85, -0.29, 2.78),
        (5.25, -0.29, 2.88),
        profile="U",
        height=0.14,
        width=0.12,
        web_t=0.012,
        flange_t=0.012,
        roll_deg=-90.0,
        bevel_width=0.002,
        mat_idx=m["galvanized"],
    )
    # Cadena portacables desde canaleta derecha curvando sobre el techo de la pluma hasta Z_max = 3.050 m
    drag_pts = [
        (-4.70, -0.29, 2.84),
        (-2.20, -0.29, 2.87),
        (0.40, -0.29, 2.90),
        (3.00, -0.29, 2.93),
        (4.85, -0.29, 2.96),
        (5.12, -0.22, 3.01),
        (4.75, -0.10, 3.015),
        (3.20, -0.05, 3.015),
    ]
    geo.add_drag_chain(
        bm_boom,
        drag_pts,
        width=0.11,
        height=0.07,
        link_pitch=float(tp["drag_pitch"]),
        up_hint=(0.0, 0.0, 1.0),
        mat_body_idx=m["spacex_slate"],
        mat_pin_idx=m["galvanized"],
    )
    # Soporte superior delantero de guía para asegurar Z_max = 3.050 m exacto
    geo.add_beveled_box(
        bm_boom,
        center=(4.65, -0.18, 3.025),
        dims=(0.95, 0.24, 0.05),
        bevel_width=0.008,
        bevel_segments=1,
        mat_idx=m["galvanized"],
    )
    # Cartela inferior para anclaje de vástago del cilindro de elevación
    geo.add_beveled_box(
        bm_boom,
        center=(LUFF_TIP.x, 0.0, LUFF_TIP.z + 0.14),
        dims=(0.42, 0.24, 0.30),
        bevel_width=0.015,
        bevel_segments=1,
        mat_idx=m["structural_steel"],
    )
    bone_bms.append(("CTRL_MainBoom_LuffY", bm_boom))

    # 2. Camisa de cilindro hidráulico de elevación (MainCyl_Cyl) y vástago (MainCyl_Rod)
    cyl_axis = (LUFF_TIP - LUFF_BASE).normalized()
    p_mid = LUFF_BASE.lerp(LUFF_TIP, 0.62)

    bm_cyl = bmesh.new()
    geo.add_cylinder_between(
        bm_cyl,
        tuple(LUFF_BASE),
        tuple(p_mid),
        r0=0.115,
        segs=int(tp["cyl"]),
        bevel_caps=0.015,
        mat_idx=m["spacex_slate"],
    )
    geo.add_cylinder_between(
        bm_cyl,
        tuple(p_mid - cyl_axis * 0.08),
        tuple(p_mid + cyl_axis * 0.05),
        r0=0.132,
        segs=int(tp["cyl"]),
        bevel_caps=0.012,
        mat_idx=m["cast_iron"],
    )
    bone_bms.append(("MainCyl_Cyl", bm_cyl))

    bm_rod = bmesh.new()
    geo.add_cylinder_between(
        bm_rod,
        tuple(p_mid - cyl_axis * 0.15),
        tuple(LUFF_TIP),
        r0=0.068,
        segs=int(tp["cyl"]),
        bevel_caps=0.01,
        mat_idx=m["chrome_rod"],
    )
    bone_bms.append(("MainCyl_Rod", bm_rod))

    return _finish_multi_bone_bmeshes(
        "MCH_36_Boom_Base_DragChain",
        bone_bms,
        mats,
        coll,
        arm_obj,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.5,
    )


def _build_boom_stages_1_2_3(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    bone_bms: List[Tuple[str, bmesh.types.BMesh]] = []

    stages = [
        ("Boom_Stage1", (-4.40, 0.0, 2.67), (5.55, 0.0, 2.77), 0.42, 0.32, m["jlg_cream"]),
        ("Boom_Stage2", (-4.10, 0.0, 2.675), (5.60, 0.0, 2.77), 0.35, 0.25, m["jlg_cream"]),
        ("CTRL_Boom_Extend", (-3.80, 0.0, 2.68), (5.65, 0.0, 2.77), 0.28, 0.19, m["jlg_orange"]),
    ]
    for bname, p0, p1, h, w, mat_idx in stages:
        bm_st = bmesh.new()
        geo.add_structural_beam(
            bm_st, p0, p1, profile="RHS", height=h, width=w, web_t=0.022,
            bevel_width=0.008, mat_idx=mat_idx,
        )
        # Collarín de desgaste en boca delantera del tramo
        geo.add_beveled_box(
            bm_st,
            center=(p1[0] - 0.08, 0.0, p1[2]),
            dims=(0.16, w + 0.03, h + 0.03),
            bevel_width=0.008,
            bevel_segments=1,
            mat_idx=m["spacex_slate"],
        )
        bone_bms.append((bname, bm_st))

    return _finish_multi_bone_bmeshes(
        "MCH_36_Boom_Stages_1_2_3",
        bone_bms,
        mats,
        coll,
        arm_obj,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.5,
    )


def _build_jib_assembly(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    tp = _tier_params(detail)
    bm = bmesh.new()

    # Horquilla de articulación en punta de pluma
    for sy in (-0.16, 0.16):
        geo.add_beveled_box(
            bm,
            center=(JIB_PIVOT.x + 0.08, sy, JIB_PIVOT.z),
            dims=(0.36, 0.06, 0.34),
            bevel_width=0.012,
            bevel_segments=1,
            mat_idx=m["spacex_slate"],
        )
    geo.add_cylinder_between(
        bm,
        (JIB_PIVOT.x, -0.22, JIB_PIVOT.z),
        (JIB_PIVOT.x, 0.22, JIB_PIVOT.z),
        r0=0.055,
        segs=int(tp["cyl"]),
        bevel_caps=0.008,
        mat_idx=m["galvanized"],
    )

    # Brazo principal del plumín (2.30 m plegado desde (+5.65,0,2.70) hasta (+4.80,0,0.56))
    geo.add_structural_beam(
        bm,
        tuple(JIB_PIVOT),
        tuple(JIB_TIP),
        profile="RHS",
        height=0.22,
        width=0.16,
        web_t=0.02,
        bevel_width=0.008,
        mat_idx=m["jlg_orange"],
    )
    # Barra paralela de autonivelación + cilindro hidráulico del plumín
    p_bar0 = JIB_PIVOT + Vector((-0.18, 0.0, -0.10))
    p_bar1 = JIB_TIP + Vector((-0.18, 0.0, -0.10))
    geo.add_cylinder_between(
        bm, tuple(p_bar0), tuple(p_bar1), r0=0.042, segs=int(tp["cyl"]),
        bevel_caps=0.008, mat_idx=m["structural_steel"],
    )
    geo.add_hydraulic_cylinder(
        bm,
        tuple(JIB_PIVOT + Vector((-0.24, 0.13, -0.18))),
        tuple(JIB_PIVOT.lerp(JIB_TIP, 0.65) + Vector((-0.12, 0.13, 0.0))),
        bore_radius=0.048,
        rod_radius=0.028,
        segs=int(tp["cyl"]),
        add_ports=(detail == "CINEMA"),
        mat_barrel_idx=m["spacex_slate"],
        mat_rod_idx=m["chrome_rod"],
        mat_collar_idx=m["cast_iron"],
        mat_brass_idx=m["brass"],
    )
    # Actuador rotativo hidráulico de la cesta en extremo del plumín
    geo.add_cylinder_between(
        bm,
        (JIB_TIP.x - 0.10, -0.14, JIB_TIP.z),
        (JIB_TIP.x - 0.10, 0.14, JIB_TIP.z),
        r0=0.11,
        segs=int(tp["cyl"]),
        bevel_caps=0.015,
        mat_idx=m["cast_iron"],
    )
    # Bucle catenario de mangueras hidráulicas en punta del plumín
    for sy_h in (-0.11, 0.11):
        geo.add_catenary_hose(
            bm,
            (JIB_PIVOT.x - 0.05, sy_h, JIB_PIVOT.z - 0.12),
            (JIB_TIP.x + 0.06, sy_h, JIB_TIP.z + 0.12),
            sag=0.14,
            radius=0.018,
            segs_length=int(tp["hose_len"]),
            segs_radial=int(tp["hose_rad"]),
            add_fittings=True,
            mat_hose_idx=m["rubber_hose"],
            mat_fitting_idx=m["brass"],
        )

    obj = geo.finish_bmesh_to_object(
        "MCH_36_Jib_Assembly",
        bm,
        mats,
        coll,
        parent=arm_obj,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_Jib_Pitch")
    return obj


def _build_basket_platform(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    tp = _tier_params(detail)
    bm = bmesh.new()

    # Cesta de trabajo: 2.44 m ancho Y [-1.22, +1.22], 0.91 m fondo X [+4.96, +5.87] + paragolpes esbelto 0.06 m hasta +5.930 m
    x0, x1 = 4.96, 5.87
    cx = 0.5 * (x0 + x1)
    y_half = 1.22
    z_floor = 0.44
    h_rail = 1.12  # tope en Z = 1.56 m

    # Piso industrial oscuro perforado + rejilla metálica de barras antideslizantes (tope en Z = z_floor + 0.025)
    geo.add_beveled_box(
        bm,
        center=(cx, 0.0, z_floor - 0.005),
        dims=(x1 - x0 - 0.02, 2.42, 0.03),
        bevel_width=0.005,
        bevel_segments=1,
        mat_idx=m["cast_iron"],
    )
    n_y_bars = int(tp["mesh_bars"])
    for bi in range(n_y_bars):
        by = -1.14 + (2.28 * bi) / max(1, n_y_bars - 1)
        geo.add_beveled_box(
            bm,
            center=(cx, by, z_floor + 0.0175),
            dims=(x1 - x0 - 0.04, 0.018, 0.015),
            bevel_width=0.002,
            bevel_segments=1,
            mat_idx=m["steel_mesh_woven"],
        )
    for bx_off in (-0.34, -0.17, 0.0, 0.17, 0.34):
        geo.add_beveled_box(
            bm,
            center=(cx + bx_off, 0.0, z_floor + 0.0175),
            dims=(0.018, 2.34, 0.015),
            bevel_width=0.002,
            bevel_segments=1,
            mat_idx=m["steel_mesh_woven"],
        )
    # Vigas transversales bajo piso
    for ky in (-1.0, -0.5, 0.0, 0.5, 1.0):
        geo.add_beveled_box(
            bm,
            center=(cx, ky, z_floor - 0.03),
            dims=(x1 - x0 - 0.04, 0.04, 0.04),
            bevel_width=0.004,
            bevel_segments=1,
            mat_idx=m["jlg_orange"],
        )
    # Placa trasera de acoplamiento y brazos de soporte hacia el rotador en (+4.80, 0, 0.56)
    geo.add_beveled_box(
        bm,
        center=(x0 - 0.02, 0.0, 0.62),
        dims=(0.06, 0.56, 0.44),
        bevel_width=0.01,
        bevel_segments=1,
        mat_idx=m["structural_steel"],
    )
    for sy_arm in (-0.18, 0.18):
        geo.add_beveled_box(
            bm,
            center=(4.86, sy_arm, 0.56),
            dims=(0.18, 0.08, 0.16),
            bevel_width=0.008,
            bevel_segments=1,
            mat_idx=m["structural_steel"],
        )

    # Barandilla perimetral reglamentaria de 1.12 m + rodapié de 0.15 m
    rail_loop = [
        (x0, -y_half, z_floor + 0.025),
        (x1, -y_half, z_floor + 0.025),
        (x1, y_half, z_floor + 0.025),
        (x0, y_half, z_floor + 0.025),
        (x0, -y_half, z_floor + 0.025),
    ]
    geo.add_guardrail(
        bm,
        rail_loop,
        height=h_rail,
        post_spacing=0.92,
        rail_radius=0.022,
        kickplate_height=0.15,
        closed_loop=True,
        mat_rail_idx=m["jlg_orange"],
        mat_kick_idx=m["jlg_orange"],
    )

    # Paragolpes frontal esbelto (0.06 m) montado con soportes sobre barandilla y rodapié (X_max = +5.930 m)
    geo.add_beveled_box(
        bm,
        center=(5.90, 0.0, 1.00),
        dims=(0.06, 2.26, 0.065),
        bevel_width=0.010,
        bevel_segments=1,
        mat_idx=m["foam_dark"],
    )
    geo.add_beveled_box(
        bm,
        center=(5.895, 0.0, 0.51),
        dims=(0.05, 2.36, 0.075),
        bevel_width=0.008,
        bevel_segments=1,
        mat_idx=m["hazard_stripes"],
    )
    for sy_br in (-0.90, -0.30, 0.30, 0.90):
        for sz_br in (0.51, 1.00):
            geo.add_beveled_box(
                bm,
                center=(x1 - 0.005, sy_br, sz_br),
                dims=(0.055, 0.045, 0.055),
                bevel_width=0.004,
                bevel_segments=1,
                mat_idx=m["structural_steel"],
            )

    # Pedal de hombre muerto en el suelo + caja documental trasera
    geo.add_beveled_box(
        bm,
        center=(cx + 0.12, 0.32, z_floor + 0.06),
        dims=(0.24, 0.18, 0.07),
        rot_euler=(0.0, -0.22, 0.0),
        bevel_width=0.008,
        bevel_segments=1,
        mat_idx=m["caution_yellow"],
    )
    geo.add_beveled_box(
        bm,
        center=(x0 + 0.07, -0.68, z_floor + 0.45),
        dims=(0.10, 0.34, 0.40),
        bevel_width=0.01,
        bevel_segments=1,
        mat_idx=m["spacex_slate"],
    )

    # Consola inclinada del operador en barandilla frontal (+X) con joysticks y seta
    geo.add_beveled_box(
        bm,
        center=(x1 - 0.16, 0.0, z_floor + 0.96),
        dims=(0.34, 0.72, 0.18),
        rot_euler=(0.0, -0.28, 0.0),
        bevel_width=0.018,
        bevel_segments=int(tp["bevel"]),
        mat_idx=m["spacex_slate"],
    )
    for sy_j in (-0.22, 0.22):
        geo.add_cylinder_between(
            bm,
            (x1 - 0.16, sy_j, z_floor + 1.05),
            (x1 - 0.18, sy_j, z_floor + 1.22),
            r0=0.022,
            segs=8,
            bevel_caps=0.005,
            mat_idx=m["foam_dark"],
        )
        geo.add_cylinder_between(
            bm,
            (x1 - 0.18, sy_j, z_floor + 1.21),
            (x1 - 0.19, sy_j, z_floor + 1.26),
            r0=0.030,
            segs=8,
            bevel_caps=0.005,
            mat_idx=m["cast_iron"],
        )
    geo.add_cylinder_between(
        bm,
        (x1 - 0.12, 0.0, z_floor + 1.04),
        (x1 - 0.12, 0.0, z_floor + 1.11),
        r0=0.028,
        segs=10,
        bevel_caps=0.004,
        mat_idx=m["safety_red"],
    )
    geo.add_beveled_box(
        bm,
        center=(x1 - 0.20, 0.0, z_floor + 1.055),
        dims=(0.12, 0.18, 0.02),
        rot_euler=(0.0, -0.28, 0.0),
        bevel_width=0.002,
        bevel_segments=1,
        mat_idx=m["led_green"],
    )

    obj = geo.finish_bmesh_to_object(
        "MCH_36_Basket_Platform",
        bm,
        mats,
        coll,
        parent=arm_obj,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_Basket_Level")
    return obj


def build_asset(profile: str = "CINEMA") -> Tuple[bpy.types.Collection, bpy.types.Object, int]:
    p_upper = profile.upper()
    detail = "WEBGL" if p_upper == "WEBGL" else "CINEMA"

    coll, root_obj = geo.create_asset_hierarchy(ASSET_ID, clear_existing=True)
    mats, m = _build_material_slots(profile=p_upper)

    bones_spec = [
        {"name": "Root", "head": (0.0, 0.0, 0.0), "tail": (0.0, 0.0, 0.50), "roll_deg": 0.0, "parent": None},
        {
            "name": "CTRL_Chassis_AxlesExtend",
            "head": (TURRET_X, 0.0, WHEEL_R),
            "tail": (TURRET_X, 0.50, WHEEL_R),
            "roll_deg": 0.0,
            "parent": "Root",
            "loc_limits_m": {"x": (0.0, 0.0), "y": (0.0, 0.66), "z": (0.0, 0.0)},
        },
        # Brazos oscilantes en X (eje vertical +Z -> LOCAL Y)
        {"name": "Axle_RL", "head": (PIVOT_REAR_X, PIVOT_Y, WHEEL_R), "tail": (PIVOT_REAR_X, PIVOT_Y, WHEEL_R + 0.40), "roll_deg": 0.0, "parent": "Root"},
        {"name": "Axle_RR", "head": (PIVOT_REAR_X, -PIVOT_Y, WHEEL_R), "tail": (PIVOT_REAR_X, -PIVOT_Y, WHEEL_R + 0.40), "roll_deg": 0.0, "parent": "Root"},
        {"name": "Axle_FL", "head": (PIVOT_FRONT_X, PIVOT_Y, WHEEL_R), "tail": (PIVOT_FRONT_X, PIVOT_Y, WHEEL_R + 0.40), "roll_deg": 0.0, "parent": "Root"},
        {"name": "Axle_FR", "head": (PIVOT_FRONT_X, -PIVOT_Y, WHEEL_R), "tail": (PIVOT_FRONT_X, -PIVOT_Y, WHEEL_R + 0.40), "roll_deg": 0.0, "parent": "Root"},
        # Pivotes de dirección y giro de rueda
        {"name": "Wheel_Steer_RL", "head": (WHEEL_REAR_X, WHEEL_Y, WHEEL_R), "tail": (WHEEL_REAR_X, WHEEL_Y, WHEEL_R + 0.35), "roll_deg": 0.0, "parent": "Axle_RL"},
        {"name": "Wheel_Steer_RR", "head": (WHEEL_REAR_X, -WHEEL_Y, WHEEL_R), "tail": (WHEEL_REAR_X, -WHEEL_Y, WHEEL_R + 0.35), "roll_deg": 0.0, "parent": "Axle_RR"},
        {"name": "Wheel_Steer_FL", "head": (WHEEL_FRONT_X, WHEEL_Y, WHEEL_R), "tail": (WHEEL_FRONT_X, WHEEL_Y, WHEEL_R + 0.35), "roll_deg": 0.0, "parent": "Axle_FL"},
        {"name": "Wheel_Steer_FR", "head": (WHEEL_FRONT_X, -WHEEL_Y, WHEEL_R), "tail": (WHEEL_FRONT_X, -WHEEL_Y, WHEEL_R + 0.35), "roll_deg": 0.0, "parent": "Axle_FR"},
        {"name": "Wheel_Spin_RL", "head": (WHEEL_REAR_X, WHEEL_Y, WHEEL_R), "tail": (WHEEL_REAR_X, WHEEL_Y + 0.30, WHEEL_R), "roll_deg": 0.0, "parent": "Wheel_Steer_RL"},
        {"name": "Wheel_Spin_RR", "head": (WHEEL_REAR_X, -WHEEL_Y, WHEEL_R), "tail": (WHEEL_REAR_X, -WHEEL_Y + 0.30, WHEEL_R), "roll_deg": 0.0, "parent": "Wheel_Steer_RR"},
        {"name": "Wheel_Spin_FL", "head": (WHEEL_FRONT_X, WHEEL_Y, WHEEL_R), "tail": (WHEEL_FRONT_X, WHEEL_Y + 0.30, WHEEL_R), "roll_deg": 0.0, "parent": "Wheel_Steer_FL"},
        {"name": "Wheel_Spin_FR", "head": (WHEEL_FRONT_X, -WHEEL_Y, WHEEL_R), "tail": (WHEEL_FRONT_X, -WHEEL_Y + 0.30, WHEEL_R), "roll_deg": 0.0, "parent": "Wheel_Steer_FR"},
        # Torreta y Pluma principal
        {
            "name": "CTRL_Turret_SlewZ",
            "head": (TURRET_X, 0.0, 1.06),
            "tail": (TURRET_X, 0.0, 1.86),
            "roll_deg": 0.0,
            "parent": "Root",
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (-180.0, 180.0), "z": (0.0, 0.0)},
        },
        {
            "name": "CTRL_MainBoom_LuffY",
            "head": tuple(BOOM_PIVOT),
            "tail": (4.850, 0.0, 2.760),
            "roll_deg": 89.4242,
            "parent": "CTRL_Turret_SlewZ",
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (-5.0, 75.0)},
        },
        {"name": "MainCyl_BasePin", "head": tuple(LUFF_BASE), "tail": tuple(LUFF_TIP), "roll_deg": 0.0, "parent": "CTRL_Turret_SlewZ", "use_deform": False},
        {"name": "MainCyl_Cyl", "head": tuple(LUFF_BASE), "tail": tuple(LUFF_TIP), "roll_deg": 0.0, "parent": "CTRL_Turret_SlewZ"},
        {"name": "MainCyl_Rod", "head": tuple(LUFF_TIP), "tail": tuple(LUFF_BASE), "roll_deg": 0.0, "parent": "CTRL_MainBoom_LuffY"},
        # Tramos telescópicos
        {
            "name": "CTRL_Boom_Extend",
            "head": (-2.000, 0.0, 2.690),
            "tail": tuple(BOOM_NOSE),
            "roll_deg": 89.4048,
            "parent": "CTRL_MainBoom_LuffY",
            "loc_limits_m": {"x": (0.0, 0.0), "y": (0.0, 26.0), "z": (0.0, 0.0)},
        },
        {"name": "Boom_Stage1", "head": (-2.000, 0.0, 2.690), "tail": tuple(BOOM_NOSE), "roll_deg": 89.4048, "parent": "CTRL_MainBoom_LuffY"},
        {"name": "Boom_Stage2", "head": (-2.000, 0.0, 2.690), "tail": tuple(BOOM_NOSE), "roll_deg": 89.4048, "parent": "CTRL_MainBoom_LuffY"},
        # Plumín articulado y cesta autonivelante
        {
            "name": "CTRL_Jib_Pitch",
            "head": tuple(JIB_PIVOT),
            "tail": tuple(JIB_TIP),
            "roll_deg": -158.3372,
            "parent": "CTRL_Boom_Extend",
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (-10.0, 195.0)},
        },
        {
            "name": "JibTip_LevelComp",
            "head": tuple(JIB_TIP),
            "tail": (JIB_TIP.x, 0.0, JIB_TIP.z + 0.40),
            "roll_deg": 0.0,
            "parent": "CTRL_Jib_Pitch",
            "use_deform": False,
        },
        {
            "name": "CTRL_Basket_Level",
            "head": tuple(JIB_TIP),
            "tail": (JIB_TIP.x + 0.50, 0.0, JIB_TIP.z),
            "roll_deg": 90.0,
            "parent": "JibTip_LevelComp",
            "rot_limits_deg": {"x": (-90.0, 90.0), "y": (0.0, 0.0), "z": (-20.0, 20.0)},
        },
    ]

    arm_obj = geo.create_armature_rig(ARMATURE_NAME, bones_spec, coll, parent=root_obj)

    # Desactivar herencia de rotación en JibTip_LevelComp para autonivelación horizontal
    comp_data_bone = arm_obj.data.bones.get("JibTip_LevelComp")
    if comp_data_bone is not None:
        comp_data_bone.use_inherit_rotation = False
    pb_comp = arm_obj.pose.bones.get("JibTip_LevelComp")
    if pb_comp is not None:
        con_lvl = pb_comp.constraints.new(type="COPY_ROTATION")
        con_lvl.target = arm_obj
        con_lvl.subtarget = "CTRL_Turret_SlewZ"
        con_lvl.use_x = False
        con_lvl.use_y = False
        con_lvl.use_z = True
        con_lvl.owner_space = "WORLD"
        con_lvl.target_space = "WORLD"

    # Restricciones de ejes en X, telescópico y cilindro de elevación (sin ciclos DAG)
    _add_axle_transform_constraint(arm_obj, "Axle_RL", "CTRL_Chassis_AxlesExtend", -42.5)
    _add_axle_transform_constraint(arm_obj, "Axle_RR", "CTRL_Chassis_AxlesExtend", 42.5)
    _add_axle_transform_constraint(arm_obj, "Axle_FL", "CTRL_Chassis_AxlesExtend", 42.5)
    _add_axle_transform_constraint(arm_obj, "Axle_FR", "CTRL_Chassis_AxlesExtend", -42.5)

    _add_axle_transform_constraint(arm_obj, "Wheel_Steer_RL", "CTRL_Chassis_AxlesExtend", 42.5)
    _add_axle_transform_constraint(arm_obj, "Wheel_Steer_RR", "CTRL_Chassis_AxlesExtend", -42.5)
    _add_axle_transform_constraint(arm_obj, "Wheel_Steer_FL", "CTRL_Chassis_AxlesExtend", -42.5)
    _add_axle_transform_constraint(arm_obj, "Wheel_Steer_FR", "CTRL_Chassis_AxlesExtend", 42.5)

    _add_copy_loc_y_constraint(arm_obj, "Boom_Stage1", "CTRL_Boom_Extend", 0.333)
    _add_copy_loc_y_constraint(arm_obj, "Boom_Stage2", "CTRL_Boom_Extend", 0.667)

    _add_damped_track(arm_obj, "MainCyl_Cyl", "MainCyl_Rod")
    _add_damped_track(arm_obj, "MainCyl_Rod", "MainCyl_BasePin")

    parts = [
        _build_chassis_undercarriage(mats, m, coll, arm_obj, detail),
        _build_axle_arms_4x(mats, m, coll, arm_obj, detail),
        _build_wheels_tires_4x(mats, m, coll, arm_obj, detail),
        _build_turret_superstructure(mats, m, coll, arm_obj, detail),
        _build_boom_base_dragchain(mats, m, coll, arm_obj, detail),
        _build_boom_stages_1_2_3(mats, m, coll, arm_obj, detail),
        _build_jib_assembly(mats, m, coll, arm_obj, detail),
        _build_basket_platform(mats, m, coll, arm_obj, detail),
    ]

    geo.ground_asset_to_z0(root_obj)
    pbr.deduplicate_materials(parts)
    for obj in parts:
        geo.ensure_mesh_uvs(obj, method="BOX", scale=0.5)

    bpy.context.view_layer.update()
    total_tris = sum(sum(max(1, len(p.vertices) - 2) for p in o.data.polygons) for o in parts)
    return coll, root_obj, total_tris


def _apply_webgl_decimate_guard(parts: List[bpy.types.Object], target_max: int = 58000) -> int:
    total_tris = sum(sum(max(1, len(p.vertices) - 2) for p in o.data.polygons) for o in parts)
    if total_tris <= target_max:
        return total_tris
    ratio = max(0.35, min(0.95, (target_max - 1500) / max(1, total_tris)))
    for obj in parts:
        mod = obj.modifiers.new(name="WebGL_LOD", type="DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = ratio
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier=mod.name)
        geo.ensure_mesh_uvs(obj, method="BOX", scale=0.5)
    bpy.context.view_layer.update()
    return sum(sum(max(1, len(p.vertices) - 2) for p in o.data.polygons) for o in parts)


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
        mesh_parts = [o for o in coll.all_objects if o.type == "MESH"]
        tris_a = _apply_webgl_decimate_guard(mesh_parts, target_max=58000)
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
