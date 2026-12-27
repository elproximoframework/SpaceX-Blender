"""
rig_tower_chopsticks.py — Mechanical Rigging for Starbase Launch Tower Chopsticks & Carriage
============================================================================================
Reproducible Blender 5.1+ rigging script for:
  - pad2_complex_assembly.blend  (rigs BOTH Pad 2 and Pad 1 towers)
  - pad2_chopsticks.blend        (rigs standalone Pad 2 carriage & chopsticks)

Features:
  1. Vertical carriage travel (G Z on Pad2_Carriage / pad1_Pad2_Carriage):
     - Locks X/Y translation and all rotations/scales.
     - LOCAL LIMIT_LOCATION Z: [-73.0 m, +24.0 m] -> World Z: [35.0 m, 132.0 m]
       (base rest pose Z_world = 108.0 m). Verified collision-free against
       Tower_Winch_Drum (15.78 m), Tower_Drawworks_House (14.80 m),
       Tower_Base_Pedestal (13.50 m), OLM (21.23 m), Tower_Top_Head gusset
       (135.515 m), and Tower_Crown_Sheaves (141.65 m).
  2. Chopsticks arm rotation (R Z on Pad2_Chopstick_L/R & pad1_Pad2_Chopstick_L/R):
     - Locks location, X/Y rotation, and scale.
     - LOCAL LIMIT_ROTATION Z:
         Left  (Pad2_Chopstick_L): [-6 deg (close), +32 deg (open)]
         Right (Pad2_Chopstick_R): [-23 deg (open), +6 deg (close)]
       (Right arm stops at -23 deg to avoid touching Carriage_Collar_Upper at -24 deg.)
     - Optional symmetric master control Empty (Pad2_Chopsticks_CTRL, R Z in [-6, +23 deg])
       driving both arms via additive COPY_ROTATION without blocking direct R Z manipulation.
  3. Dynamic Hoist Belt (Tower_Hoist_Belt_Drop & pad1_Tower_Hoist_Belt_Drop):
     - Separates the 3 vertical drop strands (Z=142.80 m -> 109.50 m) from the static
       drawworks/riser belt (Tower_Hoist_Belt) and applies STRETCH_TO (NO_VOLUME) toward
       Carriage_Hoist_Anchor so the belt stays taut at all carriage heights.
  4. Telescopic Hydraulic Swing Actuators:
     - Replaces static Carriage_Swing_Actuators with 2-piece telescoping barrel + rod pairs
       tracking opposite pivot Empties via DAMPED_TRACK (TRACK_Y), with rest rotations
       pre-aligned for 100% glTF / Three.js compatibility.

Usage (inside Blender or via CLI --background):
  blender --background pad2_complex_assembly.blend --python rig_tower_chopsticks.py
  or import and call apply_rig_to_current_file().
"""

import math
import os
import bpy
import bmesh
from mathutils import Vector, Matrix

# ---------------------------------------------------------------------------
# Engineering constants (measured directly on pad2_complex_assembly.blend)
# ---------------------------------------------------------------------------
CARRIAGE_Z_WORLD_BASE = 108.0
CARRIAGE_Z_LOCAL_MIN = -73.0   # Z_world = 35.00 m (+0.67 m above Winch Drum 15.78 m)
CARRIAGE_Z_LOCAL_MAX = 24.0    # Z_world = 132.00 m (Pulley top 134.54 m < Top Head 135.515 m)

ARM_L_MIN_DEG = -6.0           # Inward close limit (no clash with Arm R)
ARM_L_MAX_DEG = 32.0           # Outward open limit (+Z opens Left arm toward +Y)
ARM_R_MIN_DEG = -23.0          # Outward open limit (-Z opens Right arm toward -Y; -24 deg hits Collar_Upper)
ARM_R_MAX_DEG = 6.0            # Inward close limit (symmetric with Arm L)

CTRL_MIN_DEG = -6.0            # Master symmetric close limit
CTRL_MAX_DEG = 23.0            # Master symmetric open limit (clamped to Arm R safe stop)

# Hoist belt top crown anchor & rest drop length (in tower-root local coordinates)
HOIST_TOP_ANCHOR_TOWER_LOCAL = Vector((7.500, 6.500, 142.800))
HOIST_CARRIAGE_ANCHOR_LOCAL = Vector((0.000, 0.000, 1.500))   # Z = 109.500 m at rest
HOIST_DROP_REST_LENGTH = 33.300                               # 142.800 - 109.500 m

# Swing actuators geometry (in Pad2_Carriage local space, Z = -0.800 m -> W_Z = 107.200 m,
# flush within 1-4 cm of Carriage_Collar_Upper and Pad2_Chopstick_L/R upper truss chords)
ACTUATOR_SPECS = {
    "L": {
        "arm_suffix": "Pad2_Chopstick_L",
        "base_local": Vector((-2.4000, 1.2500, -0.8000)),
        "tip_local": Vector((4.5828, 2.3849, -0.8000)),
        "barrel_len": 4.60,
        "barrel_radius": 0.26,
        "rod_len": 4.20,
        "rod_radius": 0.16,
    },
    "R": {
        "arm_suffix": "Pad2_Chopstick_R",
        "base_local": Vector((0.2500, -2.8000, -0.8000)),
        "tip_local": Vector((2.7529, -4.3717, -0.8000)),
        "barrel_len": 1.95,
        "barrel_radius": 0.26,
        "rod_len": 1.90,
        "rod_radius": 0.16,
    },
}

MANAGED_CONSTRAINT_NAMES = {
    "Limit_Carriage_Height",
    "Sync_Chopsticks_CTRL",
    "Limit_Arm_Swing",
    "Limit_Master_Open",
    "Stretch_Hoist_Drop",
    "Track_Actuator",
}


# ---------------------------------------------------------------------------
# Helper utilities
# ---------------------------------------------------------------------------
def _link_to_same_collections(obj, ref_obj):
    """Link obj to the exact same collections as ref_obj."""
    cols = list(ref_obj.users_collection) if ref_obj and ref_obj.users_collection else [bpy.context.scene.collection]
    for col in list(obj.users_collection):
        col.objects.unlink(obj)
    for col in cols:
        col.objects.link(obj)


def _remove_object_if_exists(name):
    obj = bpy.data.objects.get(name)
    if obj is not None:
        mesh_data = obj.data if obj.type == 'MESH' else None
        bpy.data.objects.remove(obj, do_unlink=True)
        if mesh_data is not None and mesh_data.users == 0:
            bpy.data.meshes.remove(mesh_data)


def _clear_managed_constraints(obj):
    for c in list(obj.constraints):
        if c.name in MANAGED_CONSTRAINT_NAMES:
            obj.constraints.remove(c)


def _create_empty(name, parent, local_pos, ref_collection_obj, display_type='PLAIN_AXES', display_size=0.6):
    _remove_object_if_exists(name)
    emp = bpy.data.objects.new(name, None)
    emp.empty_display_type = display_type
    emp.empty_display_size = display_size
    _link_to_same_collections(emp, ref_collection_obj)
    emp.parent = parent
    emp.matrix_parent_inverse = Matrix.Identity(4)
    emp.location = local_pos.copy()
    emp.rotation_euler = (0.0, 0.0, 0.0)
    emp.scale = (1.0, 1.0, 1.0)
    return emp


def _create_cylinder_mesh_along_pos_y(mesh_name, length, radius, mat, segments=16, add_collar=False, collar_at_tip=True):
    """Create a cylinder extending from y=0.0 to y=+length along local +Y."""
    old = bpy.data.meshes.get(mesh_name)
    if old is not None and old.users == 0:
        bpy.data.meshes.remove(old)

    me = bpy.data.meshes.new(mesh_name)
    bm = bmesh.new()

    # Main cylinder shaft (created along Z by bmesh, then rotated -90 deg X -> +Y)
    rot_z_to_y = Matrix.Rotation(-math.pi / 2.0, 4, 'X')

    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segments,
        radius1=radius,
        radius2=radius,
        depth=length,
        matrix=Matrix.Translation((0.0, length * 0.5, 0.0)) @ rot_z_to_y,
    )

    if add_collar:
        collar_len = 0.14
        collar_r = radius + 0.032
        y_center = (length - collar_len * 0.5) if collar_at_tip else (collar_len * 0.5)
        bmesh.ops.create_cone(
            bm,
            cap_ends=True,
            cap_tris=False,
            segments=segments,
            radius1=collar_r,
            radius2=collar_r,
            depth=collar_len,
            matrix=Matrix.Translation((0.0, y_center, 0.0)) @ rot_z_to_y,
        )
        # Base clevis lug ring around y = 0.0
        if collar_at_tip:
            bmesh.ops.create_cone(
                bm,
                cap_ends=True,
                cap_tris=False,
                segments=segments,
                radius1=radius * 0.85,
                radius2=radius * 0.85,
                depth=0.22,
                matrix=Matrix.Translation((0.0, 0.0, 0.0)),
            )

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()

    # Smooth shading on cylindrical sides (flat on end caps via angle threshold)
    for poly in me.polygons:
        poly.use_smooth = abs(poly.normal.y) < 0.85

    if mat is not None:
        me.materials.append(mat)
    me.update()
    return me


def _valid_enum(rna_obj, prop_name, preferred):
    """Return the first valid enum identifier from preferred list."""
    items = [it.identifier for it in rna_obj.bl_rna.properties[prop_name].enum_items]
    for cand in preferred:
        if cand in items:
            return cand
    return items[0]


# ---------------------------------------------------------------------------
# 1. Rig Carriage + Chopsticks Arms + Master CTRL
# ---------------------------------------------------------------------------
def rig_carriage_and_arms(prefix=""):
    carriage = bpy.data.objects.get(f"{prefix}Pad2_Carriage")
    arm_L = bpy.data.objects.get(f"{prefix}Pad2_Chopstick_L")
    arm_R = bpy.data.objects.get(f"{prefix}Pad2_Chopstick_R")
    if not (carriage and arm_L and arm_R):
        print(f"[SKIP] Missing carriage/arms for prefix='{prefix}'")
        return False

    # Reset to exact default pose before rigging
    carriage.location = (0.0, 0.0, 0.0)
    carriage.rotation_euler = (0.0, 0.0, 0.0)
    arm_L.location = (0.0, 0.0, 0.0)
    arm_L.rotation_euler = (0.0, 0.0, 0.0)
    arm_R.location = (0.0, 0.0, 0.0)
    arm_R.rotation_euler = (0.0, 0.0, 0.0)

    # --- Carriage vertical rig ---
    _clear_managed_constraints(carriage)
    carriage.lock_location = (True, True, False)
    carriage.lock_rotation = (True, True, True)
    carriage.lock_scale = (True, True, True)

    c_lim = carriage.constraints.new(type='LIMIT_LOCATION')
    c_lim.name = "Limit_Carriage_Height"
    c_lim.owner_space = 'LOCAL'
    c_lim.use_transform_limit = True
    c_lim.use_min_x = c_lim.use_max_x = True
    c_lim.min_x = c_lim.max_x = 0.0
    c_lim.use_min_y = c_lim.use_max_y = True
    c_lim.min_y = c_lim.max_y = 0.0
    c_lim.use_min_z = c_lim.use_max_z = True
    c_lim.min_z = CARRIAGE_Z_LOCAL_MIN
    c_lim.max_z = CARRIAGE_Z_LOCAL_MAX

    # Informative custom properties on Carriage
    root_z = carriage.parent.matrix_world.translation.z if carriage.parent else 0.0
    carriage["z_world_base_m"] = round(root_z, 3)
    carriage["z_world_min_m"] = round(root_z + CARRIAGE_Z_LOCAL_MIN, 3)
    carriage["z_world_max_m"] = round(root_z + CARRIAGE_Z_LOCAL_MAX, 3)
    carriage["rig_controls"] = (
        f"G Z on {carriage.name} ({CARRIAGE_Z_LOCAL_MIN:+.0f}..{CARRIAGE_Z_LOCAL_MAX:+.0f}m local) | "
        f"R Z on {arm_L.name} ({ARM_L_MIN_DEG:+.0f}..{ARM_L_MAX_DEG:+.0f} deg), "
        f"{arm_R.name} ({ARM_R_MIN_DEG:+.0f}..{ARM_R_MAX_DEG:+.0f} deg), "
        f"or {prefix}Pad2_Chopsticks_CTRL ({CTRL_MIN_DEG:+.0f}..{CTRL_MAX_DEG:+.0f} deg symmetric)"
    )

    # --- Symmetric master control Empty ---
    ctrl = _create_empty(
        f"{prefix}Pad2_Chopsticks_CTRL",
        parent=carriage,
        local_pos=Vector((0.0, 0.0, 3.0)),
        ref_collection_obj=carriage,
        display_type='CIRCLE',
        display_size=3.0,
    )
    ctrl.lock_location = (True, True, True)
    ctrl.lock_rotation = (True, True, False)
    ctrl.lock_scale = (True, True, True)

    ctrl_lim = ctrl.constraints.new(type='LIMIT_ROTATION')
    ctrl_lim.name = "Limit_Master_Open"
    ctrl_lim.owner_space = 'LOCAL'
    ctrl_lim.use_transform_limit = True
    ctrl_lim.use_limit_x = True
    ctrl_lim.min_x = ctrl_lim.max_x = 0.0
    ctrl_lim.use_limit_y = True
    ctrl_lim.min_y = ctrl_lim.max_y = 0.0
    ctrl_lim.use_limit_z = True
    ctrl_lim.min_z = math.radians(CTRL_MIN_DEG)
    ctrl_lim.max_z = math.radians(CTRL_MAX_DEG)

    # --- Arm L & Arm R rotation rigs ---
    for arm, min_deg, max_deg, invert_ctrl in (
        (arm_L, ARM_L_MIN_DEG, ARM_L_MAX_DEG, False),
        (arm_R, ARM_R_MIN_DEG, ARM_R_MAX_DEG, True),
    ):
        _clear_managed_constraints(arm)
        arm.lock_location = (True, True, True)
        arm.lock_rotation = (True, True, False)
        arm.lock_scale = (True, True, True)

        # Additive symmetric sync from CTRL (does NOT block direct R Z on the arm!)
        c_copy = arm.constraints.new(type='COPY_ROTATION')
        c_copy.name = "Sync_Chopsticks_CTRL"
        c_copy.target = ctrl
        c_copy.use_x = False
        c_copy.use_y = False
        c_copy.use_z = True
        c_copy.invert_z = invert_ctrl
        c_copy.mix_mode = _valid_enum(c_copy, "mix_mode", ["ADD", "AFTER"])
        c_copy.target_space = 'LOCAL'
        c_copy.owner_space = 'LOCAL'

        # Physical collision-free angular limit (evaluated AFTER Sync_Chopsticks_CTRL)
        c_rot = arm.constraints.new(type='LIMIT_ROTATION')
        c_rot.name = "Limit_Arm_Swing"
        c_rot.owner_space = 'LOCAL'
        c_rot.use_transform_limit = True
        c_rot.use_limit_x = True
        c_rot.min_x = c_rot.max_x = 0.0
        c_rot.use_limit_y = True
        c_rot.min_y = c_rot.max_y = 0.0
        c_rot.use_limit_z = True
        c_rot.min_z = math.radians(min_deg)
        c_rot.max_z = math.radians(max_deg)

    print(f"[OK] Rigged carriage & arms for prefix='{prefix}' (Z_local=[{CARRIAGE_Z_LOCAL_MIN}, {CARRIAGE_Z_LOCAL_MAX}], L=[{ARM_L_MIN_DEG}, {ARM_L_MAX_DEG}] deg, R=[{ARM_R_MIN_DEG}, {ARM_R_MAX_DEG}] deg)")
    return True


# ---------------------------------------------------------------------------
# 2. Telescopic Hydraulic Swing Actuators
# ---------------------------------------------------------------------------
def rig_telescopic_swing_actuators(prefix=""):
    carriage = bpy.data.objects.get(f"{prefix}Pad2_Carriage")
    if carriage is None:
        return False

    mat_black = bpy.data.materials.get("Pad2_Chopsticks_Black")
    mat_steel = bpy.data.materials.get("Pad2_Chopsticks_Steel")

    # Fallback: harvest materials from existing static Carriage_Swing_Actuators if present
    static_act = bpy.data.objects.get(f"{prefix}Carriage_Swing_Actuators")
    if static_act and static_act.type == 'MESH':
        for m in static_act.data.materials:
            if m and "Black" in m.name and mat_black is None:
                mat_black = m
            elif m and "Steel" in m.name and mat_steel is None:
                mat_steel = m

    for side, spec in ACTUATOR_SPECS.items():
        arm = bpy.data.objects.get(f"{prefix}{spec['arm_suffix']}")
        if arm is None:
            print(f"[WARN] Missing arm {prefix}{spec['arm_suffix']} for actuator {side}")
            continue

        p_base = spec["base_local"]
        p_tip = spec["tip_local"]

        # Create anchor pivot Empties (one on Carriage, one on Chopstick Arm)
        piv_car = _create_empty(
            f"{prefix}Actuator_{side}_Carriage_Pivot",
            parent=carriage,
            local_pos=p_base,
            ref_collection_obj=carriage,
            display_type='PLAIN_AXES',
            display_size=0.45,
        )
        piv_arm = _create_empty(
            f"{prefix}Actuator_{side}_Arm_Pivot",
            parent=arm,
            local_pos=p_tip,
            ref_collection_obj=carriage,
            display_type='PLAIN_AXES',
            display_size=0.45,
        )
        for p_emp in (piv_car, piv_arm):
            p_emp.lock_location = (True, True, True)
            p_emp.lock_rotation = (True, True, True)
            p_emp.lock_scale = (True, True, True)

        # Pre-aligned rest rotations (so even glTF without constraints renders perfectly at 0 deg)
        dir_car_to_arm = (p_tip - p_base).normalized()
        dir_arm_to_car = (p_base - p_tip).normalized()
        rot_barrel = dir_car_to_arm.to_track_quat('Y', 'Z').to_euler('XYZ')
        rot_rod = dir_arm_to_car.to_track_quat('Y', 'Z').to_euler('XYZ')

        # --- Barrel (parented to Carriage, tracks Arm Pivot) ---
        barrel_name = f"{prefix}Carriage_Swing_Actuator_{side}_Barrel"
        _remove_object_if_exists(barrel_name)
        me_barrel = _create_cylinder_mesh_along_pos_y(
            f"{barrel_name}_Mesh",
            length=spec["barrel_len"],
            radius=spec["barrel_radius"],
            mat=mat_black,
            segments=16,
            add_collar=True,
            collar_at_tip=True,
        )
        obj_barrel = bpy.data.objects.new(barrel_name, me_barrel)
        _link_to_same_collections(obj_barrel, carriage)
        obj_barrel.parent = carriage
        obj_barrel.matrix_parent_inverse = Matrix.Identity(4)
        obj_barrel.location = p_base.copy()
        obj_barrel.rotation_euler = rot_barrel
        obj_barrel.lock_location = (True, True, True)
        obj_barrel.lock_rotation = (True, True, True)
        obj_barrel.lock_scale = (True, True, True)

        c_tr_b = obj_barrel.constraints.new(type='DAMPED_TRACK')
        c_tr_b.name = "Track_Actuator"
        c_tr_b.target = piv_arm
        c_tr_b.track_axis = 'TRACK_Y'

        # --- Rod (parented to Chopstick Arm, tracks Carriage Pivot) ---
        rod_name = f"{prefix}Carriage_Swing_Actuator_{side}_Rod"
        _remove_object_if_exists(rod_name)
        me_rod = _create_cylinder_mesh_along_pos_y(
            f"{rod_name}_Mesh",
            length=spec["rod_len"],
            radius=spec["rod_radius"],
            mat=mat_steel,
            segments=16,
            add_collar=True,
            collar_at_tip=False,
        )
        obj_rod = bpy.data.objects.new(rod_name, me_rod)
        _link_to_same_collections(obj_rod, carriage)
        obj_rod.parent = arm
        obj_rod.matrix_parent_inverse = Matrix.Identity(4)
        obj_rod.location = p_tip.copy()
        obj_rod.rotation_euler = rot_rod
        obj_rod.lock_location = (True, True, True)
        obj_rod.lock_rotation = (True, True, True)
        obj_rod.lock_scale = (True, True, True)

        c_tr_r = obj_rod.constraints.new(type='DAMPED_TRACK')
        c_tr_r.name = "Track_Actuator"
        c_tr_r.target = piv_car
        c_tr_r.track_axis = 'TRACK_Y'

    # Remove old static swing actuators mesh object
    if static_act is not None:
        _remove_object_if_exists(static_act.name)

    print(f"[OK] Built telescopic swing actuators (L & R) for prefix='{prefix}'")
    return True


# ---------------------------------------------------------------------------
# 3. Dynamic Hoist Belt (Separates vertical drop strands & applies STRETCH_TO)
# ---------------------------------------------------------------------------
def rig_dynamic_hoist_belt(prefix=""):
    belt = bpy.data.objects.get(f"{prefix}Tower_Hoist_Belt")
    carriage = bpy.data.objects.get(f"{prefix}Pad2_Carriage")
    if not (belt and carriage):
        print(f"[INFO] No Tower_Hoist_Belt for prefix='{prefix}' (standalone chopsticks file).")
        return False

    tower_root = belt.parent
    drop_name = f"{prefix}Tower_Hoist_Belt_Drop"
    anchor_name = f"{prefix}Carriage_Hoist_Anchor"

    # Make belt mesh single-user before editing so Pad 1 & Pad 2 stay independent
    if belt.data.users > 1:
        belt.data = belt.data.copy()
        belt.data.name = f"{prefix}Tower_Hoist_Belt_Mesh"

    # Partition islands in belt local space
    bm = bmesh.new()
    bm.from_mesh(belt.data)
    bm.verts.ensure_lookup_table()
    visited = set()
    drop_vert_indices = set()

    for v in bm.verts:
        if v.index in visited:
            continue
        stack = [v]
        comp = []
        while stack:
            cur = stack.pop()
            if cur.index in visited:
                continue
            visited.add(cur.index)
            comp.append(cur)
            for e in cur.link_edges:
                o = e.other_vert(cur)
                if o.index not in visited:
                    stack.append(o)
        z_min = min(vv.co.z for vv in comp)
        z_max = max(vv.co.z for vv in comp)
        # Identify the 3 vertical drop strands from crown sheaves (142.80 m) to pulley block (109.50 m)
        if 105.0 <= z_min <= 115.0 and z_max >= 140.0:
            for vv in comp:
                drop_vert_indices.add(vv.index)

    # Create or update Carriage_Hoist_Anchor Empty (child of Carriage at pulley block center)
    anchor = _create_empty(
        anchor_name,
        parent=carriage,
        local_pos=HOIST_CARRIAGE_ANCHOR_LOCAL,
        ref_collection_obj=carriage,
        display_type='PLAIN_AXES',
        display_size=0.6,
    )
    anchor.lock_location = (True, True, True)
    anchor.lock_rotation = (True, True, True)
    anchor.lock_scale = (True, True, True)

    if drop_vert_indices:
        # Build drop mesh by copying bm and removing non-drop verts
        bm_drop = bm.copy()
        bm_drop.verts.ensure_lookup_table()
        non_drop = [vv for vv in bm_drop.verts if vv.index not in drop_vert_indices]
        bmesh.ops.delete(bm_drop, geom=non_drop, context='VERTS')

        # Remove drop verts from the static belt mesh
        drop_verts_static = [vv for vv in bm.verts if vv.index in drop_vert_indices]
        bmesh.ops.delete(bm, geom=drop_verts_static, context='VERTS')
        bm.to_mesh(belt.data)
        belt.data.update()

        # Transform drop mesh vertices into drop object local space:
        # Origin at HOIST_TOP_ANCHOR_TOWER_LOCAL, rotated -90 deg X so local +Y points straight DOWN (-Z)
        drop_rot = Matrix.Rotation(-math.pi / 2.0, 4, 'X')
        mat_drop_in_tower = Matrix.Translation(HOIST_TOP_ANCHOR_TOWER_LOCAL) @ drop_rot
        mat_inv = mat_drop_in_tower.inverted()
        for vv in bm_drop.verts:
            vv.co = mat_inv @ vv.co
        bmesh.ops.recalc_face_normals(bm_drop, faces=bm_drop.faces)

        _remove_object_if_exists(drop_name)
        me_drop = bpy.data.meshes.new(f"{drop_name}_Mesh")
        bm_drop.to_mesh(me_drop)
        bm_drop.free()
        for mat in belt.data.materials:
            me_drop.materials.append(mat)
        me_drop.update()

        obj_drop = bpy.data.objects.new(drop_name, me_drop)
        _link_to_same_collections(obj_drop, belt)
        obj_drop.parent = tower_root
        obj_drop.matrix_parent_inverse = Matrix.Identity(4)
        obj_drop.location = HOIST_TOP_ANCHOR_TOWER_LOCAL.copy()
        obj_drop.rotation_euler = (-math.pi / 2.0, 0.0, 0.0)
        obj_drop.scale = (1.0, 1.0, 1.0)
    else:
        # Already split on a previous run; reuse existing Tower_Hoist_Belt_Drop
        obj_drop = bpy.data.objects.get(drop_name)
        if obj_drop is None:
            bm.free()
            print(f"[WARN] No drop strands found in {belt.name} and no {drop_name} exists.")
            return False

    bm.free()

    # Apply STRETCH_TO constraint (NO_VOLUME -> cross-section stays constant at all heights!)
    _clear_managed_constraints(obj_drop)
    obj_drop.lock_location = (True, True, True)
    obj_drop.lock_rotation = (True, True, True)
    obj_drop.lock_scale = (True, True, True)

    c_str = obj_drop.constraints.new(type='STRETCH_TO')
    c_str.name = "Stretch_Hoist_Drop"
    c_str.target = anchor
    c_str.rest_length = HOIST_DROP_REST_LENGTH
    c_str.bulge = 0.0
    c_str.volume = _valid_enum(c_str, "volume", ["NO_VOLUME"])
    c_str.keep_axis = _valid_enum(c_str, "keep_axis", ["PLANE_Z", "SWING_Y", "PLANE_X"])

    print(f"[OK] Rigged dynamic hoist belt '{drop_name}' -> '{anchor_name}' (rest_len={HOIST_DROP_REST_LENGTH:.3f} m, NO_VOLUME)")
    return True


# ---------------------------------------------------------------------------
# 4. Main entry point for currently open .blend file
# ---------------------------------------------------------------------------
def apply_rig_to_current_file():
    """Detect all Pad towers/chopsticks in current .blend and apply the full rig."""
    prefixes = []
    if "Pad2_Carriage" in bpy.data.objects:
        prefixes.append("")
    if "pad1_Pad2_Carriage" in bpy.data.objects:
        prefixes.append("pad1_")

    if not prefixes:
        raise RuntimeError("No Pad2_Carriage or pad1_Pad2_Carriage found in current .blend file!")

    for p in prefixes:
        rig_carriage_and_arms(p)
        rig_telescopic_swing_actuators(p)
        rig_dynamic_hoist_belt(p)

    bpy.context.view_layer.update()
    print(f"[DONE] Applied tower chopsticks rig to prefixes: {prefixes} in '{bpy.data.filepath}'")
    return prefixes


def export_glb(filepath):
    """Export current scene to GLB preserving exact articulated node hierarchy and names."""
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=filepath,
        export_format='GLB',
        export_yup=True,
        export_apply=False,       # Preserve node hierarchy & transforms!
        export_materials='EXPORT',
        export_extras=True,
        export_cameras=False,
        export_lights=False,
        use_selection=False,
    )
    size_kb = os.path.getsize(filepath) / 1024.0
    print(f"[EXPORTED] {filepath} ({size_kb:.1f} KB)")


def reset_to_default_pose(prefixes):
    """Restore default rest pose (Z_local=0 -> Z_world=108m, arms=0 deg, CTRL=0 deg)."""
    for p in prefixes:
        for obj_name in (
            f"{p}Pad2_Carriage",
            f"{p}Pad2_Chopstick_L",
            f"{p}Pad2_Chopstick_R",
            f"{p}Pad2_Chopsticks_CTRL",
        ):
            obj = bpy.data.objects.get(obj_name)
            if obj is not None:
                obj.location = (0.0, 0.0, 0.0)
                obj.rotation_euler = (0.0, 0.0, 0.0)
    bpy.context.view_layer.update()


def verify_rig_kinematics(prefixes):
    """Run comprehensive kinematic verification on carriage limits, hoist belt, arms, CTRL, and actuators."""
    for p in prefixes:
        car = bpy.data.objects[f"{p}Pad2_Carriage"]
        arm_L = bpy.data.objects[f"{p}Pad2_Chopstick_L"]
        arm_R = bpy.data.objects[f"{p}Pad2_Chopstick_R"]
        ctrl = bpy.data.objects[f"{p}Pad2_Chopsticks_CTRL"]
        drop = bpy.data.objects.get(f"{p}Tower_Hoist_Belt_Drop")
        anc = bpy.data.objects.get(f"{p}Carriage_Hoist_Anchor")
        bL = bpy.data.objects[f"{p}Carriage_Swing_Actuator_L_Barrel"]
        rL = bpy.data.objects[f"{p}Carriage_Swing_Actuator_L_Rod"]
        bR = bpy.data.objects[f"{p}Carriage_Swing_Actuator_R_Barrel"]
        rR = bpy.data.objects[f"{p}Carriage_Swing_Actuator_R_Rod"]

        print(f"\n=== KINEMATIC VERIFICATION prefix='{p}' ===")
        # 1. Vertical clamp + Hoist belt stretch
        for req_z in (-100.0, CARRIAGE_Z_LOCAL_MIN, -33.0, 0.0, CARRIAGE_Z_LOCAL_MAX, 60.0):
            car.location.z = req_z
            bpy.context.view_layer.update()
            dg = bpy.context.evaluated_depsgraph_get()
            ev_car = car.evaluated_get(dg)
            wz = ev_car.matrix_world.translation.z
            if drop and anc:
                ev_drop = drop.evaluated_get(dg)
                ev_anc = anc.evaluated_get(dg)
                wpts = [ev_drop.matrix_world @ v.co for v in ev_drop.data.vertices]
                bmin, bmax = min(pt.z for pt in wpts), max(pt.z for pt in wpts)
                az = ev_anc.matrix_world.translation.z
                assert abs(bmin - az) < 1e-3, f"Hoist bottom {bmin} != anchor {az}"
                assert abs(bmax - 142.800) < 1e-3, f"Hoist top {bmax} != 142.800"
                print(f"  Carriage req={req_z:+6.1f} -> W_Z={wz:6.2f}m | Belt=[{bmin:6.2f}, {bmax:6.2f}] OK")
            else:
                print(f"  Carriage req={req_z:+6.1f} -> W_Z={wz:6.2f}m OK")
        car.location.z = 0.0

        # 2. Direct arm rotation limits + Telescopic actuators collinearity & overlap
        for name, l_deg, r_deg, ctrl_deg in (
            ("REST", 0.0, 0.0, 0.0),
            ("CLOSED_CLAMP", -20.0, 20.0, 0.0),
            ("OPEN_FULL_DIRECT", 45.0, -45.0, 0.0),
            ("OPEN_CTRL_SYMMETRIC", 0.0, 0.0, 35.0),
            ("CLOSE_CTRL_SYMMETRIC", 0.0, 0.0, -20.0),
        ):
            ctrl.rotation_euler.z = math.radians(ctrl_deg)
            arm_L.rotation_euler.z = math.radians(l_deg)
            arm_R.rotation_euler.z = math.radians(r_deg)
            bpy.context.view_layer.update()
            dg = bpy.context.evaluated_depsgraph_get()
            evL = math.degrees(arm_L.evaluated_get(dg).matrix_world.to_euler('XYZ').z)
            evR = math.degrees(arm_R.evaluated_get(dg).matrix_world.to_euler('XYZ').z)

            # Check actuator collinearity and non-separation
            act_info = []
            for side, bar, rod, spec in (("L", bL, rL, ACTUATOR_SPECS["L"]), ("R", bR, rR, ACTUATOR_SPECS["R"])):
                be = bar.evaluated_get(dg)
                re = rod.evaluated_get(dg)
                yb = (be.matrix_world.to_3x3() @ Vector((0, 1, 0))).normalized()
                yr = (re.matrix_world.to_3x3() @ Vector((0, 1, 0))).normalized()
                dot = yb.dot(yr)
                dist = (re.matrix_world.translation - be.matrix_world.translation).length
                overlap = (spec["barrel_len"] + spec["rod_len"]) - dist
                assert dot < -0.99999, f"Actuator {side} misaligned: dot={dot}"
                assert overlap > 0.25, f"Actuator {side} disconnected: overlap={overlap}"
                assert dist > max(spec["barrel_len"], spec["rod_len"]) + 0.15, f"Actuator {side} bottomed out: dist={dist}"
                act_info.append(f"{side}:d={dist:.2f}m(ovl={overlap:.2f}m)")
            print(f"  Pose {name:20s}: eval L={evL:+6.2f} deg, R={evR:+6.2f} deg | {', '.join(act_info)} OK")

        # Restore rest pose
        reset_to_default_pose([p])


if __name__ == "__main__":
    import sys

    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    do_save = "--save" in argv
    do_verify = "--verify" in argv
    glb_path = None
    if "--export-glb" in argv:
        idx = argv.index("--export-glb")
        if idx + 1 < len(argv):
            glb_path = argv[idx + 1]

    prefixes = apply_rig_to_current_file()
    if do_verify:
        verify_rig_kinematics(prefixes)
    reset_to_default_pose(prefixes)

    if do_save:
        bpy.ops.wm.save_mainfile()
        print(f"[SAVED] {bpy.data.filepath}")
    if glb_path:
        export_glb(glb_path)

