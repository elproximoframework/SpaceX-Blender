# -*- coding: utf-8 -*-
"""
03_slv3_rig_and_anim.py
=======================
Construye la Armature de producción `Rig_Starlink_V3` (Blender 5.1.2), sus restricciones,
propiedades maestras, drivers cinemáticos exactos (acordeón solar sin deriva Z < 1e-12 m,
SADA 360°, Backhaul_Arm_01..04, 6× ISL 2-DOF, 4× PEZ_Latch, 2× Hall Thruster + Pluma,
variante ocultable CamPod_Test_Bracket_F13_14) y la animación de despliegue Frames 1..240.
"""
from __future__ import annotations

import math
import bpy
from mathutils import Vector

import importlib
import sys
import os

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

geom = importlib.import_module("02_slv3_geometry")


def _add_bone(
    edit_bones,
    name: str,
    head: tuple[float, float, float],
    tail: tuple[float, float, float],
    parent_name: str | None = None,
    roll: float = 0.0,
):
    b = edit_bones.new(name)
    b.head = Vector(head)
    b.tail = Vector(tail)
    b.roll = roll
    b.use_deform = False
    if parent_name is not None:
        b.parent = edit_bones[parent_name]
        b.use_connect = False
    return b


def _add_prop_driver(
    target_struct,
    data_path: str,
    index: int,
    rig_obj: bpy.types.Object,
    prop_name: str,
    expr: str,
    var_name: str = "val",
):
    """Crea un driver Blender 5.1.2 enlazado a una Custom Property del objeto Rig_Starlink_V3."""
    fcurve = target_struct.driver_add(data_path, index) if index >= 0 else target_struct.driver_add(data_path)
    drv = fcurve.driver
    drv.type = "SCRIPTED"
    for v in list(drv.variables):
        drv.variables.remove(v)
    var = drv.variables.new()
    var.name = var_name
    var.type = "SINGLE_PROP"
    tgt = var.targets[0]
    tgt.id_type = "OBJECT"
    tgt.id = rig_obj
    tgt.data_path = f'["{prop_name}"]'
    drv.expression = expr
    return fcurve


def _set_custom_prop(obj: bpy.types.Object, name: str, default, pmin: float, pmax: float, desc: str):
    obj[name] = default
    ui = obj.id_properties_ui(name)
    ui.update(min=pmin, max=pmax, soft_min=pmin, soft_max=pmax, description=desc)


def _parent_to_bone(obj: bpy.types.Object, rig_obj: bpy.types.Object, bone_name: str) -> None:
    """Emparenta un objeto rígido a un hueso conservando su posición exacta en Rest Pose."""
    # En Rest Pose (matriz identidad en todos los huesos), la matriz inversa del hueso es inv(bone.matrix_local)
    bone = rig_obj.data.bones[bone_name]
    world_mat = obj.matrix_world.copy()
    obj.parent = rig_obj
    obj.parent_type = "BONE"
    obj.parent_bone = bone_name
    # En Blender, parent_type='BONE' toma como origen el TAIL del hueso!
    # Calcular matrix_parent_inverse exacta respecto al tail en Rest Pose:
    bone_mat = rig_obj.matrix_world @ bone.matrix_local
    tail_offset = Vector((0.0, bone.length, 0.0))
    bone_tail_mat = bone_mat.copy()
    bone_tail_mat.translation = bone_mat @ tail_offset
    obj.matrix_parent_inverse = bone_tail_mat.inverted()
    obj.matrix_world = world_mat


def _add_limit_rot(pb, min_x=None, max_x=None, min_y=None, max_y=None, min_z=None, max_z=None):
    c = pb.constraints.new("LIMIT_ROTATION")
    c.owner_space = "LOCAL"
    c.use_transform_limit = True
    if min_x is not None and max_x is not None:
        c.use_limit_x = True
        c.min_x = math.radians(min_x)
        c.max_x = math.radians(max_x)
    if min_y is not None and max_y is not None:
        c.use_limit_y = True
        c.min_y = math.radians(min_y)
        c.max_y = math.radians(max_y)
    if min_z is not None and max_z is not None:
        c.use_limit_z = True
        c.min_z = math.radians(min_z)
        c.max_z = math.radians(max_z)
    return c


def _add_limit_loc(pb, min_x=None, max_x=None, min_y=None, max_y=None, min_z=None, max_z=None):
    c = pb.constraints.new("LIMIT_LOCATION")
    c.owner_space = "LOCAL"
    c.use_transform_limit = True
    if min_x is not None and max_x is not None:
        c.use_min_x = c.use_max_x = True
        c.min_x, c.max_x = min_x, max_x
    if min_y is not None and max_y is not None:
        c.use_min_y = c.use_max_y = True
        c.min_y, c.max_y = min_y, max_y
    if min_z is not None and max_z is not None:
        c.use_min_z = c.use_max_z = True
        c.min_z, c.max_z = min_z, max_z
    return c


def build_starlink_v3_rig(
    assets: dict,
    coll_rig: bpy.types.Collection,
) -> bpy.types.Object:
    """
    Crea `Rig_Starlink_V3`, emparenta todas las mallas de `assets` en Rest Pose (desplegado),
    configura Custom Properties, Constraints y Drivers, y graba la animación de despliegue 1..240.
    """
    arm_data = bpy.data.armatures.new("Rig_Starlink_V3_Data")
    rig_obj = bpy.data.objects.new("Rig_Starlink_V3", arm_data)
    rig_obj.display_type = "WIRE"
    rig_obj.show_in_front = True
    coll_rig.objects.link(rig_obj)

    bpy.context.view_layer.objects.active = rig_obj
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones

    # Todos los huesos usan tail = head + (0, +0.35, 0), roll = 0.0 ->
    # EJES LOCALES DEL HUESO IDENTICOS A WORLD (+X, +Y, +Z)!
    # Esto garantiza que los ángulos de rotación en X, Y, Z coincidan 1:1 con el Informe Maestro.
    def _aligned_bone(name, head, parent=None, length=0.35):
        hx, hy, hz = head
        return _add_bone(eb, name, (hx, hy, hz), (hx, hy + length, hz), parent_name=parent, roll=0.0)

    _aligned_bone("Root", (0.0, 0.0, 0.0), parent=None, length=0.60)
    _aligned_bone("Bus_Main", (0.0, 0.0, 0.0), parent="Root", length=0.50)

    # Pod radiador lateral -Y desplegable
    _aligned_bone("Radiator_Side_Deploy", (+1.180, -1.400, +0.028), parent="Bus_Main", length=0.30)

    # Alas solares L (+Y) y R (-Y)
    for side in ("L", "R"):
        sgn = +1.0 if side == "L" else -1.0
        y_root = sgn * 1.400
        y_yoke_tip = sgn * 2.800

        _aligned_bone(f"Wing_Deploy_{side}", (0.0, y_root, geom.HINGE_Z), parent="Bus_Main", length=0.35)
        _aligned_bone(f"Wing_SADA_{side}", (0.0, y_root, geom.HINGE_Z), parent=f"Wing_Deploy_{side}", length=0.35)
        _aligned_bone(f"Solar_Yoke_{side}", (0.0, y_root, geom.HINGE_Z), parent=f"Wing_SADA_{side}", length=0.45)

        # 16 sub-paneles en cadena (agrupados en 4 macro-segmentos Solar_Seg_01..04)
        parent_name = f"Solar_Yoke_{side}"
        for k in range(1, geom.NUM_PANELS + 1):
            y_h = sgn * (2.800 + (k - 1) * geom.PANEL_LEN)
            bname = f"Solar_Panel_{k:02d}_{side}"
            _aligned_bone(bname, (0.0, y_h, geom.HINGE_Z), parent=parent_name, length=0.30)
            parent_name = bname

        # Boom telescópico dorsal (anclado a Solar_Yoke en Y = ±2.800, escala en Y)
        b_boom = eb.new(f"Scissor_Boom_{side}")
        b_boom.head = Vector((0.0, y_yoke_tip, 0.0215))
        b_boom.tail = Vector((0.0, sgn * 21.800, 0.0215))
        b_boom.roll = 0.0
        b_boom.use_deform = False
        b_boom.parent = eb[f"Solar_Yoke_{side}"]
        b_boom.use_connect = False

    # 4× Brazos articulados Backhaul (Backhaul_Arm_01..04)
    for idx, _sx, _sy, piv, _dc, _stowed_deg in geom.BACKHAUL_SPECS:
        _aligned_bone(f"Backhaul_Arm_{idx:02d}", piv, parent="Bus_Main", length=0.30)

    # 6× Terminales Láser ISL (ISL_Az_01..06 -> ISL_El_01..06)
    for idx, x_pos, y_pos, _dir_x in geom.ISL_SPECS:
        _aligned_bone(f"ISL_Az_{idx:02d}", (x_pos, y_pos, +0.020), parent="Bus_Main", length=0.18)
        _aligned_bone(f"ISL_El_{idx:02d}", (x_pos, y_pos, +0.055), parent=f"ISL_Az_{idx:02d}", length=0.18)

    # 4× Pestillos / Patines PEZ (PEZ_Latch_01..04)
    for idx, x_pos, y_pos, _dir_x in geom.PEZ_LATCH_SPECS:
        _aligned_bone(f"PEZ_Latch_{idx:02d}", (x_pos, y_pos, 0.000), parent="Bus_Main", length=0.18)

    # 2× Propulsores Hall de Argón (Thruster_Gimbal_01..02)
    for idx, x_pos, y_pos, z_pos in geom.THRUSTER_SPECS:
        _aligned_bone(f"Thruster_Gimbal_{idx:02d}", (x_pos, y_pos, z_pos), parent="Bus_Main", length=0.22)

    # Variante F13/F14 (CamPod_Test_Bracket_F13_14)
    _aligned_bone("CamPod_Test_Bracket_F13_14", (+2.600, 0.000, +0.040), parent="Bus_Main", length=0.20)

    bpy.ops.object.mode_set(mode="OBJECT")

    # -----------------------------------------------------------------------
    # Custom Properties Maestras en Rig_Starlink_V3
    # -----------------------------------------------------------------------
    _set_custom_prop(rig_obj, "deploy_wings", 1.0, 0.0, 1.0, "Progreso despliegue alas solares (0=PEZ plegado, 1=43.6m desplegado)")
    _set_custom_prop(rig_obj, "deploy_dishes", 1.0, 0.0, 1.0, "Progreso despliegue 4 platos Backhaul y pod lateral (0=plegado, 1=desplegado)")
    _set_custom_prop(rig_obj, "sada_angle_L", 0.0, -180.0, 180.0, "Rotación continua SADA ala izquierda (+Y) en grados (90° = modo aero-neutral)")
    _set_custom_prop(rig_obj, "sada_angle_R", 0.0, -180.0, 180.0, "Rotación continua SADA ala derecha (-Y) en grados (90° = modo aero-neutral)")
    _set_custom_prop(rig_obj, "isl_active", 1.0, 0.0, 1.0, "Activación y apuntado de los 6 terminales láser ISL 400 Gbps (0=apagado, 1=activo)")
    _set_custom_prop(rig_obj, "Thruster_Plume", 0.0, 0.0, 1.0, "Empuje y visibilidad de las plumas de plasma de Argón (0=apagado, 1=encendido)")
    _set_custom_prop(rig_obj, "pez_latch_retract", 1.0, 0.0, 1.0, "Retracción de los 4 pestillos/patines laterales PEZ (0=enganchado, 1=retraído 80 mm)")
    _set_custom_prop(rig_obj, "Variant_CamPod_F13_14", 0, 0, 1, "Variante experimental Flight 13/14: kit de 4 cámaras inspección TPS (0=oculto, 1=visible)")

    # -----------------------------------------------------------------------
    # Emparentar todas las mallas rígidas a sus huesos en Rest Pose
    # -----------------------------------------------------------------------
    _parent_to_bone(assets["bus"]["bus"], rig_obj, "Bus_Main")
    _parent_to_bone(assets["bus"]["phased_arrays"], rig_obj, "Bus_Main")
    _parent_to_bone(assets["bus"]["side_pod"], rig_obj, "Radiator_Side_Deploy")

    for side in ("L", "R"):
        w = assets[f"wing_{side}"]
        # La carcasa fija del actuador SADA va atornillada al chasis (Bus_Main); el eje/yugo rota desde ella
        _parent_to_bone(w["sada"], rig_obj, "Bus_Main")
        _parent_to_bone(w["yoke"], rig_obj, f"Solar_Yoke_{side}")
        _parent_to_bone(w["boom"], rig_obj, f"Scissor_Boom_{side}")
        for k, p_obj in enumerate(w["panels"], start=1):
            _parent_to_bone(p_obj, rig_obj, f"Solar_Panel_{k:02d}_{side}")

    for idx, dish_obj in enumerate(assets["backhaul"], start=1):
        _parent_to_bone(dish_obj, rig_obj, f"Backhaul_Arm_{idx:02d}")

    for item in assets["isl"]:
        idx = item["idx"]
        _parent_to_bone(item["az"], rig_obj, f"ISL_Az_{idx:02d}")
        _parent_to_bone(item["el"], rig_obj, f"ISL_El_{idx:02d}")
        _parent_to_bone(item["beam"], rig_obj, f"ISL_El_{idx:02d}")

    for idx, latch_obj in enumerate(assets["pez_latches"], start=1):
        _parent_to_bone(latch_obj, rig_obj, f"PEZ_Latch_{idx:02d}")

    for item in assets["thrusters"]:
        idx = item["idx"]
        _parent_to_bone(item["thruster"], rig_obj, f"Thruster_Gimbal_{idx:02d}")
        _parent_to_bone(item["plume"], rig_obj, f"Thruster_Gimbal_{idx:02d}")

    _parent_to_bone(assets["campod"], rig_obj, "CamPod_Test_Bracket_F13_14")

    # -----------------------------------------------------------------------
    # Configurar Pose Bones: Euler XYZ, Limits y Drivers Cinemáticos Exactos
    # -----------------------------------------------------------------------
    pbones = rig_obj.pose.bones
    for pb in pbones:
        pb.rotation_mode = "XYZ"

    # 1. Pod lateral -Y: rota -180° en X (abate sobre +Z) cuando deploy_dishes=0 -> 0° desplegado
    pb_pod = pbones["Radiator_Side_Deploy"]
    _add_limit_rot(pb_pod, min_x=-180.0, max_x=0.0, min_y=0.0, max_y=0.0, min_z=0.0, max_z=0.0)
    _add_prop_driver(
        pb_pod, "rotation_euler", 0, rig_obj, "deploy_dishes",
        "radians(-180.0 * (1.0 - max(0.0, min(1.0, val))))",
    )

    # 2. Alas Solares L y R (Cinemática exacta sin deriva Z < 1e-12 m!)
    for side in ("L", "R"):
        sgn = +1.0 if side == "L" else -1.0

        # 2A. Wing_Deploy_L (+180° -> 0° en [0.05..0.35]) / Wing_Deploy_R (-180° -> 0°)
        pb_wd = pbones[f"Wing_Deploy_{side}"]
        if side == "L":
            _add_limit_rot(pb_wd, min_x=0.0, max_x=180.0, min_y=0.0, max_y=0.0, min_z=0.0, max_z=0.0)
            expr_wd = "radians(180.0 * (1.0 - max(0.0, min(1.0, (val - 0.05) / 0.30))))"
        else:
            _add_limit_rot(pb_wd, min_x=-180.0, max_x=0.0, min_y=0.0, max_y=0.0, min_z=0.0, max_z=0.0)
            expr_wd = "radians(-180.0 * (1.0 - max(0.0, min(1.0, (val - 0.05) / 0.30))))"
        _add_prop_driver(pb_wd, "rotation_euler", 0, rig_obj, "deploy_wings", expr_wd)

        # 2B. Wing_SADA_L/R: Rotación continua 360° alrededor de +Y (eje del ala)
        pb_sada = pbones[f"Wing_SADA_{side}"]
        _add_limit_rot(pb_sada, min_x=-15.0, max_x=15.0, min_y=-180.0, max_y=180.0, min_z=0.0, max_z=0.0)
        _add_prop_driver(pb_sada, "rotation_euler", 1, rig_obj, f"sada_angle_{side}", "radians(val)")

        # 2C. Solar_Panel_01_L/R: pre_lift en [0.31..0.35] (90° -> 0°) + alpha en [0.35..0.90] (90° -> 0°)
        pb_p1 = pbones[f"Solar_Panel_01_{side}"]
        if side == "L":
            _add_limit_rot(pb_p1, min_x=0.0, max_x=180.0, min_y=0.0, max_y=0.0, min_z=0.0, max_z=0.0)
        else:
            _add_limit_rot(pb_p1, min_x=-180.0, max_x=0.0, min_y=0.0, max_y=0.0, min_z=0.0, max_z=0.0)
        sign_str = "" if side == "L" else "-"
        expr_p1 = (
            f"{sign_str}radians("
            "90.0 * (1.0 - max(0.0, min(1.0, (val - 0.31) / 0.04))) + "
            "90.0 * (1.0 - max(0.0, min(1.0, (val - 0.35) / 0.55)))"
            ")"
        )
        _add_prop_driver(pb_p1, "rotation_euler", 0, rig_obj, "deploy_wings", expr_p1)

        # 2D. Solar_Panel_02..16_L/R: acordeón alterno exacto ±2α (0.000 m deriva Z en todos los pares!)
        for k in range(2, geom.NUM_PANELS + 1):
            pb_pk = pbones[f"Solar_Panel_{k:02d}_{side}"]
            alt_sign = ((-1) ** (k - 1)) if side == "L" else ((-1) ** k)
            if alt_sign > 0:
                _add_limit_rot(pb_pk, min_x=0.0, max_x=180.0, min_y=0.0, max_y=0.0, min_z=0.0, max_z=0.0)
                k_prefix = ""
            else:
                _add_limit_rot(pb_pk, min_x=-180.0, max_x=0.0, min_y=0.0, max_y=0.0, min_z=0.0, max_z=0.0)
                k_prefix = "-"
            expr_pk = (
                f"{k_prefix}radians(180.0 * (1.0 - max(0.0, min(1.0, (val - 0.35) / 0.55))))"
            )
            _add_prop_driver(pb_pk, "rotation_euler", 0, rig_obj, "deploy_wings", expr_pk)

        # 2E. Scissor_Boom_L/R: escala en Y siguiendo exactamente cos(alpha) = sin(pi/2 * t_acc)!
        pb_boom = pbones[f"Scissor_Boom_{side}"]
        expr_boom = "max(0.002, sin(radians(90.0 * max(0.0, min(1.0, (val - 0.35) / 0.55)))))"
        _add_prop_driver(pb_boom, "scale", 1, rig_obj, "deploy_wings", expr_boom)

    # 3. 4× Brazos Articulados Backhaul (Backhaul_Arm_01..04)
    for idx, _sx, _sy, _piv, _dc, stowed_deg in geom.BACKHAUL_SPECS:
        pb_bh = pbones[f"Backhaul_Arm_{idx:02d}"]
        if stowed_deg < 0:
            _add_limit_rot(pb_bh, min_x=0.0, max_x=0.0, min_y=0.0, max_y=0.0, min_z=stowed_deg, max_z=0.0)
        else:
            _add_limit_rot(pb_bh, min_x=0.0, max_x=0.0, min_y=0.0, max_y=0.0, min_z=0.0, max_z=stowed_deg)
        expr_bh = f"radians({stowed_deg:.1f} * (1.0 - max(0.0, min(1.0, val))))"
        _add_prop_driver(pb_bh, "rotation_euler", 2, rig_obj, "deploy_dishes", expr_bh)

    # 4. 6× Terminales Láser ISL (2-DOF Azimut/Elevación + visibilidad/escala de haces)
    isl_demo_angles = [
        (-18.0, +16.0),
        (  0.0, +24.0),
        (+18.0, +16.0),
        (+16.0, +18.0),
        (  0.0, +22.0),
        (-16.0, +18.0),
    ]
    for item in assets["isl"]:
        idx = item["idx"]
        az_deg, el_deg = isl_demo_angles[idx - 1]
        pb_az = pbones[f"ISL_Az_{idx:02d}"]
        pb_el = pbones[f"ISL_El_{idx:02d}"]
        _add_limit_rot(pb_az, min_x=0.0, max_x=0.0, min_y=0.0, max_y=0.0, min_z=-180.0, max_z=180.0)
        _add_limit_rot(pb_el, min_x=-15.0, max_x=75.0, min_y=0.0, max_y=0.0, min_z=0.0, max_z=0.0)
        _add_prop_driver(pb_az, "rotation_euler", 2, rig_obj, "isl_active", f"radians({az_deg:.1f} * val)")
        _add_prop_driver(pb_el, "rotation_euler", 0, rig_obj, "isl_active", f"radians({el_deg:.1f} * val)")

        # Escala/visibilidad del haz láser óptico con isl_active
        beam_obj = item["beam"]
        _add_prop_driver(beam_obj, "hide_viewport", -1, rig_obj, "isl_active", "val < 0.05")
        _add_prop_driver(beam_obj, "hide_render", -1, rig_obj, "isl_active", "val < 0.05")

    # 5. 4× Pestillos / Patines PEZ (retracción 0 -> -0.080 m hacia el interior del bus)
    for idx, _x_pos, _y_pos, dir_x in geom.PEZ_LATCH_SPECS:
        pb_lat = pbones[f"PEZ_Latch_{idx:02d}"]
        if dir_x > 0:
            _add_limit_loc(pb_lat, min_x=-0.080, max_x=0.0, min_y=0.0, max_y=0.0, min_z=0.0, max_z=0.0)
            expr_lat = "-0.080 * max(0.0, min(1.0, val))"
        else:
            _add_limit_loc(pb_lat, min_x=0.0, max_x=+0.080, min_y=0.0, max_y=0.0, min_z=0.0, max_z=0.0)
            expr_lat = "0.080 * max(0.0, min(1.0, val))"
        _add_prop_driver(pb_lat, "location", 0, rig_obj, "pez_latch_retract", expr_lat)

    # 6. 2× Propulsores Hall de Argón en canto -X (gimbal ±8° Y/Z + escala/visibilidad de plumas a lo largo de X)
    for item in assets["thrusters"]:
        idx = item["idx"]
        pb_th = pbones[f"Thruster_Gimbal_{idx:02d}"]
        _add_limit_rot(pb_th, min_x=0.0, max_x=0.0, min_y=-8.0, max_y=8.0, min_z=-8.0, max_z=8.0)

        plume_obj = item["plume"]
        _add_prop_driver(plume_obj, "hide_viewport", -1, rig_obj, "Thruster_Plume", "val < 0.02")
        _add_prop_driver(plume_obj, "hide_render", -1, rig_obj, "Thruster_Plume", "val < 0.02")
        _add_prop_driver(plume_obj, "scale", 0, rig_obj, "Thruster_Plume", "0.10 + 0.90 * max(0.0, min(1.0, val))")
        _add_prop_driver(plume_obj, "scale", 1, rig_obj, "Thruster_Plume", "0.35 + 0.65 * max(0.0, min(1.0, val))")
        _add_prop_driver(plume_obj, "scale", 2, rig_obj, "Thruster_Plume", "0.35 + 0.65 * max(0.0, min(1.0, val))")

    # 7. Variante opcional F13/F14 (Kit 4 cámaras TPS oculto por defecto en satélite operacional)
    campod_obj = assets["campod"]
    _add_prop_driver(campod_obj, "hide_viewport", -1, rig_obj, "Variant_CamPod_F13_14", "val < 0.5")
    _add_prop_driver(campod_obj, "hide_render", -1, rig_obj, "Variant_CamPod_F13_14", "val < 0.5")

    # -----------------------------------------------------------------------
    # Animación Maestra de Despliegue Orbital (Frames 1..240 a 24 fps)
    # -----------------------------------------------------------------------
    scene = bpy.context.scene
    scene.render.fps = 24
    scene.frame_start = 1
    scene.frame_end = 240

    def _kf(prop: str, frame: int, value):
        rig_obj[prop] = value
        rig_obj.keyframe_insert(data_path=f'["{prop}"]', frame=frame)

    # Frame 1: Completamente plegado (configuración bahía PEZ)
    _kf("pez_latch_retract", 1, 0.0)
    _kf("deploy_dishes", 1, 0.0)
    _kf("deploy_wings", 1, 0.0)
    _kf("sada_angle_L", 1, 0.0)
    _kf("sada_angle_R", 1, 0.0)
    _kf("isl_active", 1, 0.0)
    _kf("Thruster_Plume", 1, 0.0)
    _kf("Variant_CamPod_F13_14", 1, 0)

    # Fase 1-2 (Frames 10..40): Liberación PEZ + despliegue de 4 platos Backhaul y pod lateral
    _kf("pez_latch_retract", 10, 0.0)
    _kf("pez_latch_retract", 24, 1.0)
    _kf("deploy_dishes", 16, 0.0)
    _kf("deploy_dishes", 44, 1.0)

    # Fase 3 (Frames 40..96): Abatimiento limpio de yugos sobre +Z (0.05 -> 0.35)
    _kf("deploy_wings", 36, 0.0)
    _kf("deploy_wings", 44, 0.05)
    _kf("deploy_wings", 96, 0.35)

    # Fase 4 (Frames 96..190): Extensión en acordeón simétrico 16 paneles/ala hasta 43.600 m (0.35 -> 0.90)
    _kf("deploy_wings", 190, 0.90)
    _kf("deploy_wings", 204, 1.0)

    # Fase 5-6 (Frames 196..240): Seguimiento solar SADA, adquisición láser ISL y encendido Hall Argón
    _kf("sada_angle_L", 196, 0.0)
    _kf("sada_angle_R", 196, 0.0)
    _kf("sada_angle_L", 232, 24.0)
    _kf("sada_angle_R", 232, 24.0)

    _kf("isl_active", 204, 0.0)
    _kf("isl_active", 224, 1.0)

    _kf("Thruster_Plume", 210, 0.0)
    _kf("Thruster_Plume", 236, 1.0)
    _kf("Thruster_Plume", 240, 1.0)

    # Dejar Frame 240 (Hero totalmente desplegado) como pose inicial al abrir el .blend
    scene.frame_set(240)
    bpy.context.view_layer.update()
    return rig_obj
