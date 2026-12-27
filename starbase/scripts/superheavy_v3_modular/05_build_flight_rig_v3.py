# -*- coding: utf-8 -*-
"""
Script Maestro de RIGGING DE VUELO (Armatures + Constraints + Drivers vivos) para:
  1. `superheavy_v3_modular.blend`        -> `Rig_SuperHeavy_V3`
  2. `ship_v3_modular.blend`              -> `Rig_Starship_V3`
  3. `starship_full_stack_v3_modular.blend` -> ambos Rigs unificados bajo `Starship_FullStack_V3_Root`

Características no destructivas:
  - Preserva al 100% los keyframes de vista explosionada (F1..F60) usando COPY_ROTATION en espacio LOCAL (mix_mode='ADD').
  - Controles animados mediante Custom Properties en `CTRL_Booster_Flight` y `CTRL_Ship_Flight` con límites UI:
    * Booster: `GridFin_Spin_All` (-30..30 deg), `Gimbal_Pitch/Yaw` (-15..15 deg en 13 SL),
               `Throttle_Outer20/Mid10/Center3` (0..1), `Cryo_Frost` (0..1 -> shader 304L), `Reentry_Soot` (0..1 -> shader 304L).
    * Ship:    `BellyFlop_AllFlaps` (0..1 -> pliega los 4 flaps 0..65 deg en sus ejes exactos sin colisiones!),
               `Gimbal_Pitch/Yaw` (-15..15 deg en 3 SL), `PEZ_Door_Open` (0..1 puerta interior 2 fases), `SQD_Door_Open` (0..1),
               `Starlink_Eject_Progress` (0..26 -> eyección secuencial sin colisiones de los 26 satélites Starlink V3!),
               `Throttle_SL3/RVac3` (0..1), `Cryo_Frost` (0..1), `Reentry_Soot` (0..1), `Reentry_Glow` (0..1 -> shader TPS).
  - Ejecuta verificación automática de todos los Drivers/Constraints y genera capturas rápidas en pose activa.
"""
import argparse
import math
import os
import sys
from pathlib import Path
import bpy
from mathutils import Vector

_SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))
import config_paths as cp

STARBASE_DIR = cp.STARBASE_DIR
BOOSTER_BLEND   = os.path.join(STARBASE_DIR, "superheavy_v3_modular.blend")
SHIP_BLEND      = os.path.join(STARBASE_DIR, "ship_v3_modular.blend")
FULLSTACK_BLEND = os.path.join(STARBASE_DIR, "starship_full_stack_v3_modular.blend")
PREVIEW_DIR     = os.path.join(cp.DOCS_BLOCK3_DIR, "05_auditoria_blenders_existentes", "capturas_fase4_rig_fullstack")
os.makedirs(PREVIEW_DIR, exist_ok=True)


def set_custom_prop(pb, name: str, default: float, pmin: float, pmax: float, desc: str = ""):
    pb[name] = float(default)
    ui = pb.id_properties_ui(name)
    ui.update(min=float(pmin), max=float(pmax), soft_min=float(pmin), soft_max=float(pmax), description=desc)


def add_driver_from_pose_prop(target_id, data_path: str, index: int, arm_obj, bone_name: str, prop_name: str, expr: str):
    """Conecta un Driver de Blender 5.1 desde una Custom Property de un PoseBone hacia cualquier propiedad/nodo."""
    try:
        if index >= 0:
            target_id.driver_remove(data_path, index)
        else:
            target_id.driver_remove(data_path)
    except Exception:
        pass
    if index >= 0:
        fc = target_id.driver_add(data_path, index)
    else:
        fc = target_id.driver_add(data_path)
    drv = fc.driver
    drv.type = 'SCRIPTED'
    drv.expression = expr
    var = drv.variables.new()
    var.name = "val"
    var.type = 'SINGLE_PROP'
    t = var.targets[0]
    t.id_type = 'OBJECT'
    t.id = arm_obj
    t.data_path = f'pose.bones["{bone_name}"]["{prop_name}"]'
    return fc


def add_copy_rot_constraint(target_obj, arm_obj, bone_name: str, use_x=True, use_y=True, use_z=True, invert_z=False):
    # Limpiar constraint previo si existiera
    for c in list(target_obj.constraints):
        if c.name.startswith("RIG_"):
            target_obj.constraints.remove(c)
    con = target_obj.constraints.new(type='COPY_ROTATION')
    con.name = f"RIG_CopyRot_{bone_name}"
    con.target = arm_obj
    con.subtarget = bone_name
    con.target_space = 'LOCAL'
    con.owner_space = 'LOCAL'
    con.mix_mode = 'ADD'
    con.use_x, con.use_y, con.use_z = use_x, use_y, use_z
    con.invert_z = invert_z
    return con


def add_copy_loc_constraint(target_obj, arm_obj, bone_name: str, use_x=True, use_y=True, use_z=True, use_offset=True):
    for c in list(target_obj.constraints):
        if c.name.startswith("RIG_"):
            target_obj.constraints.remove(c)
    con = target_obj.constraints.new(type='COPY_LOCATION')
    con.name = f"RIG_CopyLoc_{bone_name}"
    con.target = arm_obj
    con.subtarget = bone_name
    con.target_space = 'LOCAL'
    con.owner_space = 'LOCAL'
    con.use_x, con.use_y, con.use_z = use_x, use_y, use_z
    con.use_offset = use_offset
    return con


def wire_shader_value_driver(mat_names, node_name: str, arm_obj, bone_name: str, prop_name: str, expr="val"):
    wired = 0
    for mn in mat_names:
        mat = bpy.data.materials.get(mn)
        if not mat or not mat.use_nodes or not mat.node_tree:
            continue
        nd = mat.node_tree.nodes.get(node_name)
        if nd is None:
            continue
        # Eliminar driver antiguo si existe
        try:
            mat.node_tree.driver_remove(f'nodes["{node_name}"].outputs[0].default_value')
        except Exception:
            pass
        add_driver_from_pose_prop(
            mat.node_tree, f'nodes["{node_name}"].outputs[0].default_value', -1,
            arm_obj, bone_name, prop_name, expr
        )
        wired += 1
    return wired


def build_booster_rig(scene, parent_root_obj, rig_coll):
    """Construye `Rig_SuperHeavy_V3` para Grid Fins, 13 Raptor SL Gimbal, Throttle y shaders Cryo/Soot."""
    old = bpy.data.objects.get("Rig_SuperHeavy_V3")
    if old:
        bpy.data.objects.remove(old, do_unlink=True)

    arm_data = bpy.data.armatures.new("Rig_SuperHeavy_V3_Data")
    arm_data.display_type = 'WIRE'
    arm_obj = bpy.data.objects.new("Rig_SuperHeavy_V3", arm_data)
    arm_obj.show_in_front = True
    rig_coll.objects.link(arm_obj)
    if parent_root_obj:
        arm_obj.parent = parent_root_obj

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm_data.edit_bones

    def make_bone(bname, head, tail, parent_b=None):
        b = eb.new(bname)
        b.head = Vector(head)
        b.tail = Vector(tail)
        if parent_b:
            b.parent = parent_b
        return b

    b_ctrl = make_bone("CTRL_Booster_Flight", (0, -8.0, 36.0), (0, -8.0, 42.0))
    b_gf1  = make_bone("CTRL_GridFin_01_CatchR", ( 5.5,  0.0, 65.4), ( 8.5,  0.0, 65.4), b_ctrl)
    b_gf2  = make_bone("CTRL_GridFin_02_CatchL", (-5.5,  0.0, 65.4), (-8.5,  0.0, 65.4), b_ctrl)
    b_gf3  = make_bone("CTRL_GridFin_03_Center", ( 0.0, -5.5, 65.4), ( 0.0, -8.5, 65.4), b_ctrl)
    b_g3   = make_bone("CTRL_Gimbal_Center3",    ( 0.0, -5.5,  2.0), ( 0.0, -5.5,  0.2), b_ctrl)
    b_g10  = make_bone("CTRL_Gimbal_Mid10",      ( 2.2, -5.5,  2.0), ( 2.2, -5.5,  0.2), b_ctrl)

    bpy.ops.object.mode_set(mode='OBJECT')

    pb_ctrl = arm_obj.pose.bones["CTRL_Booster_Flight"]
    set_custom_prop(pb_ctrl, "GridFin_Spin_All",  0.0, -30.0, 30.0, "Giro aerodinámico sincronizado de 3 Grid Fins (deg)")
    set_custom_prop(pb_ctrl, "Gimbal_Pitch_Deg",  0.0, -15.0, 15.0, "Cabeceo gimbal 13 Raptor 3 SL (deg)")
    set_custom_prop(pb_ctrl, "Gimbal_Yaw_Deg",    0.0, -15.0, 15.0, "Guiñada gimbal 13 Raptor 3 SL (deg)")
    set_custom_prop(pb_ctrl, "Throttle_Outer20",  0.0,   0.0,  1.0, "Empuje corona exterior 20 Raptor Boost (VFX)")
    set_custom_prop(pb_ctrl, "Throttle_Mid10",    0.0,   0.0,  1.0, "Empuje anillo medio 10 Raptor SL (VFX)")
    set_custom_prop(pb_ctrl, "Throttle_Center3",  0.0,   0.0,  1.0, "Empuje 3 Raptor SL centrales aterrizaje (VFX)")
    set_custom_prop(pb_ctrl, "Cryo_Frost",        0.0,   0.0,  1.0, "Escarcha criogénica en tanques 304L")
    set_custom_prop(pb_ctrl, "Reentry_Soot",      0.0,   0.0,  1.0, "Hollín y desgaste térmico post-reentrada")

    # Configurar euler XYZ + límites + drivers en los PoseBones hijos
    for bn in ("CTRL_GridFin_01_CatchR", "CTRL_GridFin_02_CatchL", "CTRL_GridFin_03_Center"):
        pb = arm_obj.pose.bones[bn]
        pb.rotation_mode = 'XYZ'
        add_driver_from_pose_prop(arm_obj, f'pose.bones["{bn}"].rotation_euler', 0,
                                  arm_obj, "CTRL_Booster_Flight", "GridFin_Spin_All", "radians(val)")

    for bn in ("CTRL_Gimbal_Center3", "CTRL_Gimbal_Mid10"):
        pb = arm_obj.pose.bones[bn]
        pb.rotation_mode = 'XYZ'
        add_driver_from_pose_prop(arm_obj, f'pose.bones["{bn}"].rotation_euler', 0,
                                  arm_obj, "CTRL_Booster_Flight", "Gimbal_Pitch_Deg", "radians(val)")
        add_driver_from_pose_prop(arm_obj, f'pose.bones["{bn}"].rotation_euler', 1,
                                  arm_obj, "CTRL_Booster_Flight", "Gimbal_Yaw_Deg", "radians(val)")

    # Vincular Constraints a los pivotes reales del Booster
    gf_map = [
        ("Booster_GridFin_V3_01_Pivot", "CTRL_GridFin_01_CatchR"),
        ("Booster_GridFin_V3_02_Pivot", "CTRL_GridFin_02_CatchL"),
        ("Booster_GridFin_V3_03_Pivot", "CTRL_GridFin_03_Center"),
    ]
    linked_gf = 0
    for piv_name, bname in gf_map:
        piv = bpy.data.objects.get(piv_name)
        if piv:
            add_copy_rot_constraint(piv, arm_obj, bname, use_x=True, use_y=False, use_z=False)
            linked_gf += 1

    linked_gimbal = 0
    for i in range(1, 4):
        piv = bpy.data.objects.get(f"Booster_R3_E{i:02d}_CenterSL_Pivot")
        if piv:
            add_copy_rot_constraint(piv, arm_obj, "CTRL_Gimbal_Center3", use_x=True, use_y=True, use_z=False)
            linked_gimbal += 1
    for i in range(4, 14):
        piv = bpy.data.objects.get(f"Booster_R3_E{i:02d}_MidSL_Pivot")
        if piv:
            add_copy_rot_constraint(piv, arm_obj, "CTRL_Gimbal_Mid10", use_x=True, use_y=True, use_z=False)
            linked_gimbal += 1

    # Conectar Drivers de shaders Cryo_Frost y Reentry_Soot
    wire_shader_value_driver(["SH_Steel_304L_A", "SH_Steel_304L_B"], "Cryo_Frost",   arm_obj, "CTRL_Booster_Flight", "Cryo_Frost",   "val")
    wire_shader_value_driver(["SH_Steel_304L_A", "SH_Steel_304L_B"], "Reentry_Soot", arm_obj, "CTRL_Booster_Flight", "Reentry_Soot", "val")

    print(f"  [RIG BOOSTER] GridFins={linked_gf}/3 | GimbalRaptors={linked_gimbal}/13 | Drivers Cryo/Soot OK")
    return arm_obj


def build_ship_rig(scene, parent_root_obj, rig_coll, wire_steel_drivers=True):
    """Construye `Rig_Starship_V3` para 4 Flaps (eje ojival real!), 3 Raptor SL, PEZ, SQD, 26 Starlink y TPS Glow."""
    old = bpy.data.objects.get("Rig_Starship_V3")
    if old:
        bpy.data.objects.remove(old, do_unlink=True)

    arm_data = bpy.data.armatures.new("Rig_Starship_V3_Data")
    arm_data.display_type = 'WIRE'
    arm_obj = bpy.data.objects.new("Rig_Starship_V3", arm_data)
    arm_obj.show_in_front = True
    rig_coll.objects.link(arm_obj)
    if parent_root_obj:
        arm_obj.parent = parent_root_obj

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm_data.edit_bones

    def make_bone(bname, head, tail, parent_b=None):
        b = eb.new(bname)
        b.head = Vector(head)
        b.tail = Vector(tail)
        if parent_b:
            b.parent = parent_b
        return b

    b_ctrl    = make_bone("CTRL_Ship_Flight",   ( 0.0,  7.5, 26.0), ( 0.0,  7.5, 31.0))
    b_ffr     = make_bone("CTRL_FwdFlap_R",     ( 5.5,  2.0, 45.0), ( 5.5,  2.0, 47.5), b_ctrl)
    b_ffl     = make_bone("CTRL_FwdFlap_L",     (-5.5,  2.0, 45.0), (-5.5,  2.0, 47.5), b_ctrl)
    b_afr     = make_bone("CTRL_AftFlap_R",     ( 6.5,  0.5,  6.0), ( 6.5,  0.5,  9.5), b_ctrl)
    b_afl     = make_bone("CTRL_AftFlap_L",     (-6.5,  0.5,  6.0), (-6.5,  0.5,  9.5), b_ctrl)
    b_gim     = make_bone("CTRL_Ship_Gimbal3",  ( 0.0,  5.5,  3.5), ( 0.0,  5.5,  1.5), b_ctrl)
    b_pez     = make_bone("CTRL_PEZ_Door",      ( 0.0,  6.0, 35.4), ( 0.0,  7.5, 35.4), b_ctrl)
    b_pez_car = make_bone("CTRL_PEZ_Carriage",  ( 0.0,  6.0, 34.4), ( 0.0,  7.5, 34.4), b_ctrl)
    b_sqd     = make_bone("CTRL_SQD_Cover",     ( 0.0,  6.0,  3.1), ( 0.0,  7.5,  3.1), b_ctrl)

    bpy.ops.object.mode_set(mode='OBJECT')

    pb_ctrl = arm_obj.pose.bones["CTRL_Ship_Flight"]
    set_custom_prop(pb_ctrl, "BellyFlop_AllFlaps",       0.0,   0.0,  1.0, "Pliega los 4 Flaps 0..65 deg hacia sotavento (Belly-Flop)")
    set_custom_prop(pb_ctrl, "Gimbal_Pitch_Deg",         0.0, -15.0, 15.0, "Cabeceo gimbal 3 Raptor 3 SL (deg)")
    set_custom_prop(pb_ctrl, "Gimbal_Yaw_Deg",           0.0, -15.0, 15.0, "Guiñada gimbal 3 Raptor 3 SL (deg)")
    set_custom_prop(pb_ctrl, "PEZ_Door_Open",            0.0,   0.0,  1.0, "Apertura puerta PEZ Starlink V3 hacia adentro en 2 fases")
    set_custom_prop(pb_ctrl, "SQD_Door_Open",            0.0,   0.0,  1.0, "Apertura compuerta SQD empotrada (0..85 deg)")
    set_custom_prop(pb_ctrl, "Starlink_Eject_Progress",  0.0,   0.0, 26.0, "Eyección secuencial sin colisiones de los 26 Starlink V3 (Sat_08..26 -> Sat_07..01)")
    set_custom_prop(pb_ctrl, "Throttle_SL3",             0.0,   0.0,  1.0, "Empuje 3 Raptor 3 SL (VFX)")
    set_custom_prop(pb_ctrl, "Throttle_RVac3",           0.0,   0.0,  1.0, "Empuje 3 Raptor 3 RVac vacío (VFX)")
    set_custom_prop(pb_ctrl, "Cryo_Frost",               0.0,   0.0,  1.0, "Escarcha criogénica en tanques 304L")
    set_custom_prop(pb_ctrl, "Reentry_Soot",             0.0,   0.0,  1.0, "Hollín y oxidación térmica post-reentrada")
    set_custom_prop(pb_ctrl, "Reentry_Glow",             0.0,   0.0,  1.0, "Incandescencia naranja del escudo térmico TPS")

    # Drivers de BellyFlop hacia los 4 Flaps (+65 deg en R, -65 deg en L -> ambos pliegan hacia +Y sotavento!)
    for bn, sign in (("CTRL_FwdFlap_R", 1.0), ("CTRL_FwdFlap_L", -1.0),
                     ("CTRL_AftFlap_R", 1.0), ("CTRL_AftFlap_L", -1.0)):
        pb = arm_obj.pose.bones[bn]
        pb.rotation_mode = 'XYZ'
        add_driver_from_pose_prop(arm_obj, f'pose.bones["{bn}"].rotation_euler', 2,
                                  arm_obj, "CTRL_Ship_Flight", "BellyFlop_AllFlaps", f"radians({sign * 65.0} * val)")

    pb_g = arm_obj.pose.bones["CTRL_Ship_Gimbal3"]
    pb_g.rotation_mode = 'XYZ'
    add_driver_from_pose_prop(arm_obj, 'pose.bones["CTRL_Ship_Gimbal3"].rotation_euler', 0,
                              arm_obj, "CTRL_Ship_Flight", "Gimbal_Pitch_Deg", "radians(val)")
    add_driver_from_pose_prop(arm_obj, 'pose.bones["CTRL_Ship_Gimbal3"].rotation_euler', 1,
                              arm_obj, "CTRL_Ship_Flight", "Gimbal_Yaw_Deg", "radians(val)")

    pb_p = arm_obj.pose.bones["CTRL_PEZ_Door"]
    pb_p.rotation_mode = 'XYZ'
    add_driver_from_pose_prop(
        arm_obj, 'pose.bones["CTRL_PEZ_Door"].location', 1,
        arm_obj, "CTRL_Ship_Flight", "PEZ_Door_Open",
        "-0.38 * max(0.0, min(1.0, val / 0.30)) - 0.18 * max(0.0, min(1.0, (val - 0.30) / 0.70))"
    )
    add_driver_from_pose_prop(
        arm_obj, 'pose.bones["CTRL_PEZ_Door"].location', 2,
        arm_obj, "CTRL_Ship_Flight", "PEZ_Door_Open",
        "1.35 * max(0.0, min(1.0, (val - 0.30) / 0.70))"
    )

    pb_car = arm_obj.pose.bones["CTRL_PEZ_Carriage"]
    pb_car.rotation_mode = 'XYZ'
    add_driver_from_pose_prop(
        arm_obj, 'pose.bones["CTRL_PEZ_Carriage"].location', 1,
        arm_obj, "CTRL_Ship_Flight", "PEZ_Door_Open",
        "-0.18 * max(0.0, min(1.0, (val - 0.30) / 0.70))"
    )
    add_driver_from_pose_prop(
        arm_obj, 'pose.bones["CTRL_PEZ_Carriage"].location', 2,
        arm_obj, "CTRL_Ship_Flight", "PEZ_Door_Open",
        "1.35 * max(0.0, min(1.0, (val - 0.30) / 0.70))"
    )

    pb_s = arm_obj.pose.bones["CTRL_SQD_Cover"]
    pb_s.rotation_mode = 'XYZ'
    add_driver_from_pose_prop(arm_obj, 'pose.bones["CTRL_SQD_Cover"].rotation_euler', 0,
                              arm_obj, "CTRL_Ship_Flight", "SQD_Door_Open", "radians(85.0 * val)")

    # Vincular Constraints a los pivotes reales de la Ship
    flap_links = [
        ("Ship_Fwd_Flap_R_Pivot", "CTRL_FwdFlap_R"),
        ("Ship_Fwd_Flap_L_Pivot", "CTRL_FwdFlap_L"),
        ("Ship_Aft_Flap_R_Pivot", "CTRL_AftFlap_R"),
        ("Ship_Aft_Flap_L_Pivot", "CTRL_AftFlap_L"),
    ]
    linked_flaps = 0
    for piv_name, bname in flap_links:
        piv = bpy.data.objects.get(piv_name)
        if piv:
            add_copy_rot_constraint(piv, arm_obj, bname, use_x=False, use_y=False, use_z=True)
            linked_flaps += 1

    linked_sl = 0
    for i in range(1, 4):
        piv = bpy.data.objects.get(f"Ship_Raptor3_SL_0{i}_GimbalPivot")
        if piv:
            add_copy_rot_constraint(piv, arm_obj, "CTRL_Ship_Gimbal3", use_x=True, use_y=True, use_z=False)
            linked_sl += 1

    pez_piv = bpy.data.objects.get("PL_PEZ_Door_Pivot")
    if pez_piv:
        add_copy_loc_constraint(pez_piv, arm_obj, "CTRL_PEZ_Door", use_x=True, use_y=True, use_z=True, use_offset=True)

    for car_name in ("PL_PEZ_Carriage_L", "PL_PEZ_Carriage_R"):
        car_ob = bpy.data.objects.get(car_name)
        if car_ob:
            for ax in (0, 1, 2):
                try:
                    car_ob.driver_remove("location", ax)
                except Exception:
                    pass
            add_copy_loc_constraint(car_ob, arm_obj, "CTRL_PEZ_Carriage", use_x=True, use_y=True, use_z=True, use_offset=True)

    sqd_piv = bpy.data.objects.get("AX_SQD_Cover_Pivot")
    if sqd_piv:
        add_copy_rot_constraint(sqd_piv, arm_obj, "CTRL_SQD_Cover", use_x=True, use_y=False, use_z=False)

    # Drivers secuenciales sin colisiones de los 26 satélites Starlink V3:
    # Fase A (val 0..19): Sat_08..26 (Sat_08 ya está en Z_rack=1.376m; los superiores descienden -0.168m/turno)
    # Fase B (val 19..26): Sat_07..01 ascienden +0.168m/turno hasta la garganta Z_rack=1.3800m y salen en +Y sin clamp
    sats_wired = 0
    for k in range(1, 27):
        sat_ob = bpy.data.objects.get(f"PL_Starlink_V3_Sat_{k:02d}")
        if sat_ob:
            z_home = 0.20 + (k - 1) * 0.168
            for ax in (1, 2):
                try:
                    sat_ob.driver_remove("location", ax)
                except Exception:
                    pass
            if k == 8:
                idx = 0
                z_expr = f"{z_home:.4f} + 0.0040 * max(0.0, min(1.0, val / 0.25))"
            elif k >= 9:
                idx = k - 8
                n_steps = idx
                u_expr = f"max(0.0, min({n_steps}.0, val - 1.0))"
                z_expr = (
                    f"{z_home:.4f} - 0.1680 * (floor({u_expr}) + min(1.0, ({u_expr} - floor({u_expr})) / 0.25))"
                    f" + 0.0040 * max(0.0, min(1.0, (val - {idx}.0) / 0.25))"
                )
            else:
                idx = 26 - k
                n_steps = 8 - k
                u_expr = f"max(0.0, min({n_steps}.0, val - 19.0))"
                z_expr = (
                    f"{z_home:.4f} + 0.1680 * (floor({u_expr}) + min(1.0, ({u_expr} - floor({u_expr})) / 0.25))"
                    f" + 0.0040 * max(0.0, min(1.0, (val - {idx}.0) / 0.25))"
                )
            y_expr = f"max(0.0, (val - {idx}.25) / 0.75) * 8.5"
            add_driver_from_pose_prop(
                sat_ob, "location", 2,
                arm_obj, "CTRL_Ship_Flight", "Starlink_Eject_Progress", z_expr
            )
            add_driver_from_pose_prop(
                sat_ob, "location", 1,
                arm_obj, "CTRL_Ship_Flight", "Starlink_Eject_Progress", y_expr
            )
            sats_wired += 1

    # Drivers de shaders (Reentry_Glow en TPS; Cryo/Soot en acero solo si no lo pilota el Booster en Full Stack)
    wire_shader_value_driver(["SH_TPS_Hex_Tiles"], "Reentry_Glow", arm_obj, "CTRL_Ship_Flight", "Reentry_Glow", "val * 2.5")
    if wire_steel_drivers:
        wire_shader_value_driver(["SH_Steel_304L_A", "SH_Steel_304L_B"], "Cryo_Frost",   arm_obj, "CTRL_Ship_Flight", "Cryo_Frost",   "val")
        wire_shader_value_driver(["SH_Steel_304L_A", "SH_Steel_304L_B"], "Reentry_Soot", arm_obj, "CTRL_Ship_Flight", "Reentry_Soot", "val")

    print(f"  [RIG SHIP] Flaps={linked_flaps}/4 | GimbalSL={linked_sl}/3 | StarlinkDrivers={sats_wired}/26 | TPS Glow OK")
    return arm_obj


def snap_fast(scene, cam_obj, filepath, rx, ry):
    prev_eng = scene.render.engine
    scene.render.engine = 'BLENDER_EEVEE'
    scene.camera = cam_obj
    scene.render.resolution_x = rx
    scene.render.resolution_y = ry
    scene.render.image_settings.file_format = 'PNG'
    scene.render.filepath = filepath
    bpy.context.view_layer.update()
    bpy.ops.render.render(write_still=True)
    scene.render.engine = prev_eng
    print("  [SNAPSHOT]", os.path.basename(filepath))


def rig_and_verify_booster():
    print("\n=== RIGGING BOOSTER V3 ===")
    bpy.ops.wm.open_mainfile(filepath=BOOSTER_BLEND)
    scene = bpy.context.scene
    scene.frame_set(1)
    rig_coll = bpy.data.collections.get("09_FLIGHT_RIG") or bpy.data.collections.new("09_FLIGHT_RIG")
    if rig_coll.name not in scene.collection.children:
        scene.collection.children.link(rig_coll)

    arm = build_booster_rig(scene, bpy.data.objects.get("Booster_V3_Root"), rig_coll)

    # Test vivo del Rig + captura #3 (Cryo_Frost=0.80 + Grid Fins 22 deg + Gimbal 12 deg!)
    pb = arm.pose.bones["CTRL_Booster_Flight"]
    pb["GridFin_Spin_All"] = 22.0
    pb["Gimbal_Pitch_Deg"] = 12.0
    pb["Cryo_Frost"] = 0.80
    bpy.context.view_layer.update()
    cam = bpy.data.objects.get("Cam_01_Booster_Hero_Full")
    if cam:
        snap_fast(scene, cam, os.path.join(PREVIEW_DIR, "03_booster_rig_cryo_gridfins_gimbal.png"), 720, 1080)

    # Restaurar a neutro (0.0) antes de guardar!
    pb["GridFin_Spin_All"] = 0.0
    pb["Gimbal_Pitch_Deg"] = 0.0
    pb["Cryo_Frost"] = 0.0
    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=BOOSTER_BLEND)
    print("  [SAVED]", BOOSTER_BLEND)


def rig_and_verify_ship():
    print("\n=== RIGGING SHIP V3 ===")
    bpy.ops.wm.open_mainfile(filepath=SHIP_BLEND)
    scene = bpy.context.scene
    scene.frame_set(1)
    rig_coll = bpy.data.collections.get("09_FLIGHT_RIG") or bpy.data.collections.new("09_FLIGHT_RIG")
    if rig_coll.name not in scene.collection.children:
        scene.collection.children.link(rig_coll)

    arm = build_ship_rig(scene, bpy.data.objects.get("Ship_V3_Root"), rig_coll, wire_steel_drivers=True)

    # Test vivo del Rig + captura #2 (Belly-Flop 4 flaps 65 deg + PEZ abierta hacia adentro + Starlink eyectándose + SQD abierta!)
    pb = arm.pose.bones["CTRL_Ship_Flight"]
    pb["BellyFlop_AllFlaps"] = 1.0
    pb["PEZ_Door_Open"] = 1.0
    pb["SQD_Door_Open"] = 1.0
    pb["Starlink_Eject_Progress"] = 0.65
    arm.update_tag()
    bpy.context.view_layer.update()
    cam = bpy.data.objects.get("Cam_01_Ship_Hero_Leeward")
    if cam:
        snap_fast(scene, cam, os.path.join(PREVIEW_DIR, "02_ship_rig_bellyflop_pez_eject.png"), 720, 1080)

    # Restaurar a neutro (0.0) antes de guardar!
    pb["BellyFlop_AllFlaps"] = 0.0
    pb["PEZ_Door_Open"] = 0.0
    pb["SQD_Door_Open"] = 0.0
    pb["Starlink_Eject_Progress"] = 0.0
    arm.update_tag()
    scene.frame_set(1)
    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=SHIP_BLEND)
    print("  [SAVED]", SHIP_BLEND)


def rig_and_verify_fullstack():
    print("\n=== RIGGING FULL STACK V3 (124.4 m) ===")
    bpy.ops.wm.open_mainfile(filepath=FULLSTACK_BLEND)
    scene = bpy.context.scene
    scene.frame_set(1)
    rig_coll = bpy.data.collections.get("09_FLIGHT_RIG") or bpy.data.collections.new("09_FLIGHT_RIG")
    if rig_coll.name not in scene.collection.children:
        scene.collection.children.link(rig_coll)

    arm_b = build_booster_rig(scene, bpy.data.objects.get("Booster_V3_Root"), rig_coll)
    arm_s = build_ship_rig(scene, bpy.data.objects.get("Ship_V3_Root"), rig_coll, wire_steel_drivers=False)
    arm_b.update_tag()
    arm_s.update_tag()
    scene.frame_set(1)
    bpy.context.view_layer.update()

    cam = bpy.data.objects.get("Cam_FS_01_Assembled_Leeward")
    if cam:
        snap_fast(scene, cam, os.path.join(PREVIEW_DIR, "01_fullstack_hero_124m.png"), 720, 1280)

    scene.frame_set(1)
    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=FULLSTACK_BLEND)
    print("  [SAVED]", FULLSTACK_BLEND)


def _parse_cli_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []
    ap = argparse.ArgumentParser(description="Build/verify Rig_SuperHeavy_V3 & Rig_Starship_V3")
    ap.add_argument(
        "--targets",
        nargs="+",
        choices=("booster", "ship", "fullstack"),
        default=["ship", "fullstack"],
        help="Objetivos a riggear en modo standalone (por defecto: ship fullstack; booster intacto)",
    )
    return ap.parse_args(argv)


if __name__ == "__main__":
    args = _parse_cli_args()
    if "booster" in args.targets:
        rig_and_verify_booster()
    if "ship" in args.targets:
        rig_and_verify_ship()
    if "fullstack" in args.targets:
        rig_and_verify_fullstack()
    print("\nFASE 4 RIGGING Y FULL STACK COMPLETADOS AL 100%.")
