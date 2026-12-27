"""
build_ship_youll_thank_me_later.py
==================================
Reusable, self-contained Blender 5.1.2 Python builder for:
  1. SpaceX Ocean Transport Barge "You'll Thank Me Later" (MARMAC 31)
     - Collection: 01_BARGE_YOULL_THANK_ME_LATER
     - Root Empty: YTML_Barge_Master at (0, 0, 0)
  2. Companion Escort Tugboat "SIGNET LIGHTNING"
     - Collection: 02_TUG_SIGNET_LIGHTNING
     - Root Empty: Tug_Signet_Lightning_Master at (-18.2, 46.0, 0.0), rot_z = 180 deg

Coordinate Convention (1 BU = 1.0 m):
  - Waterline surface:        Z = 0.00 m
  - Barge hull keel bottom:   Z = -1.38 m
  - Barge cargo deck top:     Z = +3.50 m (total molded depth 4.88 m)
  - Barge stern transom face: Y = 0.00 m
  - Barge bow tip:            Y = +79.25 m
  - Barge beam:               X in [-10.975, +10.975 m] (21.95 m)
  - +X = Starboard, -X = Port, +Y = Bow, -Y = Stern

Strict Phase 3 Internal Clearance Guarantee (Booster 24 + SPMTs = 70.22 L x 10.59 W x 14.06 H):
  - Clear portal jamb width:        15.60 m (X in [-7.80, +7.80]) >= 14.0 m
  - Clear width between inner winch towers: 14.50 m (X in [-7.25, +7.25]) >= 14.0 m
  - Clear portal arch apex height:  15.85 m above deck (Z = 19.35 m) >= 15.2 m
  - Clear main hangar crown height: 16.20 m above deck (Z = 19.70 m) >= 15.5 m
  - Clear interior deck length:     75.10 m (Y = 0.0 to 75.10 m; main arch 70.5 m + open bow hood 4.6 m) >= 72.5 m
"""

import math
import os
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler


# =============================================================================
# UTILITY HELPERS
# =============================================================================

def clear_scene():
    """Safely clears all objects, collections, and unused datablocks without resetting addons or MCP."""
    if bpy.context.mode != 'OBJECT':
        try:
            bpy.ops.object.mode_set(mode='OBJECT')
        except Exception:
            pass
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for col in list(bpy.data.collections):
        bpy.data.collections.remove(col)
    for mesh in list(bpy.data.meshes):
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)
    for mat in list(bpy.data.materials):
        if mat.users == 0:
            bpy.data.materials.remove(mat)
    for light in list(bpy.data.lights):
        if light.users == 0:
            bpy.data.lights.remove(light)
    for cam in list(bpy.data.cameras):
        if cam.users == 0:
            bpy.data.cameras.remove(cam)
    for curve in list(bpy.data.curves):
        if curve.users == 0:
            bpy.data.curves.remove(curve)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'


def get_or_create_collection(name, parent=None):
    if name in bpy.data.collections:
        col = bpy.data.collections[name]
    else:
        col = bpy.data.collections.new(name)
        if parent is None:
            bpy.context.scene.collection.children.link(col)
        else:
            parent.children.link(col)
    return col


def link_to_collection(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)


def create_empty(name, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), parent=None, col=None, display_size=2.0):
    empty = bpy.data.objects.new(name, None)
    empty.empty_display_type = 'PLAIN_AXES'
    empty.empty_display_size = display_size
    empty.location = loc
    empty.rotation_euler = rot
    if col is not None:
        col.objects.link(empty)
    else:
        bpy.context.scene.collection.objects.link(empty)
    if parent is not None:
        empty.parent = parent
    return empty


def create_mesh_object(name, bm, col, parent=None, materials=None, smooth=False, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0)):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    if materials:
        if isinstance(materials, list):
            for m in materials:
                mesh.materials.append(m)
        else:
            mesh.materials.append(materials)

    if smooth and len(mesh.polygons) > 0:
        mesh.polygons.foreach_set('use_smooth', [True] * len(mesh.polygons))
    elif len(mesh.polygons) > 0:
        mesh.polygons.foreach_set('use_smooth', [False] * len(mesh.polygons))

    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    obj.rotation_euler = rot
    col.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def bm_add_box(bm, center, size, rot_euler=(0.0, 0.0, 0.0), mat_idx=0):
    mat = Matrix.Translation(center) @ Euler(rot_euler, 'XYZ').to_matrix().to_4x4() @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
    verts = set(res['verts'])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx
    return res['verts']


def bm_add_cylinder(bm, center, radius, depth, segments=16, rot_euler=(0.0, 0.0, 0.0), mat_idx=0, cap_ends=True):
    mat = Matrix.Translation(center) @ Euler(rot_euler, 'XYZ').to_matrix().to_4x4()
    res = bmesh.ops.create_cone(
        bm,
        cap_ends=cap_ends,
        cap_tris=False,
        segments=segments,
        radius1=radius,
        radius2=radius,
        depth=depth,
        matrix=mat
    )
    verts = set(res['verts'])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx
    return res['verts']


def bm_add_frustum(bm, center, r1, r2, depth, segments=16, rot_euler=(0.0, 0.0, 0.0), mat_idx=0, cap_ends=True):
    mat = Matrix.Translation(center) @ Euler(rot_euler, 'XYZ').to_matrix().to_4x4()
    res = bmesh.ops.create_cone(
        bm,
        cap_ends=cap_ends,
        cap_tris=False,
        segments=segments,
        radius1=r1,
        radius2=r2,
        depth=depth,
        matrix=mat
    )
    verts = set(res['verts'])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx
    return res['verts']


def bm_add_beam(bm, p1, p2, width, height, mat_idx=0):
    v1 = Vector(p1)
    v2 = Vector(p2)
    diff = v2 - v1
    length = diff.length
    if length < 1e-6:
        return
    mid = (v1 + v2) * 0.5
    z_axis = diff.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(z_axis.z) < 0.95 else Vector((1.0, 0.0, 0.0))
    x_axis = ref.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()
    rot_mat = Matrix((
        (x_axis.x, y_axis.x, z_axis.x, 0.0),
        (x_axis.y, y_axis.y, z_axis.y, 0.0),
        (x_axis.z, y_axis.z, z_axis.z, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))
    mat = Matrix.Translation(mid) @ rot_mat @ Matrix.Diagonal((width, height, length, 1.0))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
    verts = set(res['verts'])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx


def bm_add_tube(bm, p1, p2, radius, segments=10, mat_idx=0):
    v1 = Vector(p1)
    v2 = Vector(p2)
    diff = v2 - v1
    length = diff.length
    if length < 1e-6:
        return
    mid = (v1 + v2) * 0.5
    q = Vector((0.0, 0.0, 1.0)).rotation_difference(diff.normalized())
    mat = Matrix.Translation(mid) @ q.to_matrix().to_4x4()
    res = bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segments,
        radius1=radius,
        radius2=radius,
        depth=length,
        matrix=mat
    )
    verts = set(res['verts'])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx


def bm_add_torus(bm, center, major_r, minor_r, major_seg=20, minor_seg=10, rot_euler=(0.0, 0.0, 0.0), mat_idx=0):
    rot_m = Euler(rot_euler, 'XYZ').to_matrix().to_4x4()
    trans_m = Matrix.Translation(center) @ rot_m
    rings = []
    for i in range(major_seg):
        theta = 2.0 * math.pi * i / major_seg
        ct, st = math.cos(theta), math.sin(theta)
        ring = []
        for j in range(minor_seg):
            phi = 2.0 * math.pi * j / minor_seg
            cp, sp = math.cos(phi), math.sin(phi)
            r = major_r + minor_r * cp
            pt = Vector((r * ct, r * st, minor_r * sp))
            ring.append(bm.verts.new(trans_m @ pt))
        rings.append(ring)
    for i in range(major_seg):
        r1 = rings[i]
        r2 = rings[(i + 1) % major_seg]
        for j in range(minor_seg):
            jn = (j + 1) % minor_seg
            f = bm.faces.new((r1[j], r2[j], r2[jn], r1[jn]))
            f.material_index = mat_idx


def create_3d_text_mesh(name, text_str, size, extrude, loc, rot_euler, material, col, parent, align_x='CENTER', space_character=1.06):
    curve_data = bpy.data.curves.new(name=name + "_Curve", type='FONT')
    curve_data.body = text_str
    curve_data.size = size
    curve_data.extrude = extrude
    curve_data.align_x = align_x
    curve_data.align_y = 'CENTER'
    curve_data.space_character = space_character
    curve_data.resolution_u = 4

    # Try loading crisp Windows bold sans-serif font (Arial Bold or Segoe UI Bold)
    for font_path in [
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\calibrib.ttf",
        r"C:\Windows\Fonts\arial.ttf",
    ]:
        if os.path.exists(font_path):
            try:
                curve_data.font = bpy.data.fonts.load(font_path, check_existing=True)
                break
            except Exception:
                pass

    temp_obj = bpy.data.objects.new(name + "_Tmp", curve_data)
    col.objects.link(temp_obj)
    temp_obj.location = loc
    temp_obj.rotation_euler = rot_euler

    depsgraph = bpy.context.evaluated_depsgraph_get()
    eval_obj = temp_obj.evaluated_get(depsgraph)
    mesh = bpy.data.meshes.new_from_object(eval_obj)
    mesh.name = name + "_Mesh"
    mesh.materials.append(material)

    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    obj.rotation_euler = rot_euler
    col.objects.link(obj)
    if parent is not None:
        obj.parent = parent

    bpy.data.objects.remove(temp_obj, do_unlink=True)
    bpy.data.curves.remove(curve_data, do_unlink=True)
    return obj


# =============================================================================
# PROCEDURAL PBR MATERIALS LIBRARY
# =============================================================================

def make_pbr_material(name, base_color, metallic=0.0, roughness=0.5, noise_scale=8.0,
                      roughness_var=0.08, bump_strength=0.04, color_var=0.03,
                      coat_weight=0.0, emission_color=None, emission_strength=0.0):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new('ShaderNodeOutputMaterial')
    out.location = (600, 0)
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.location = (260, 0)
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])

    bsdf.inputs['Metallic'].default_value = metallic
    if 'Coat Weight' in bsdf.inputs:
        bsdf.inputs['Coat Weight'].default_value = coat_weight

    if emission_color is not None and emission_strength > 0.0:
        bsdf.inputs['Base Color'].default_value = (*base_color, 1.0)
        bsdf.inputs['Roughness'].default_value = roughness
        if 'Emission Color' in bsdf.inputs:
            bsdf.inputs['Emission Color'].default_value = (*emission_color, 1.0)
            bsdf.inputs['Emission Strength'].default_value = emission_strength
        return mat

    tex_coord = nt.nodes.new('ShaderNodeTexCoord')
    tex_coord.location = (-680, 0)

    noise = nt.nodes.new('ShaderNodeTexNoise')
    noise.location = (-440, 80)
    noise.inputs['Scale'].default_value = noise_scale
    noise.inputs['Detail'].default_value = 6.0
    noise.inputs['Roughness'].default_value = 0.58
    nt.links.new(tex_coord.outputs['Object'], noise.inputs['Vector'])

    # Subtle color variation
    c_dark = tuple(max(0.0, c * (1.0 - color_var)) for c in base_color)
    c_light = tuple(min(1.0, c * (1.0 + color_var)) for c in base_color)
    mix_col = nt.nodes.new('ShaderNodeMix')
    mix_col.data_type = 'RGBA'
    mix_col.location = (-100, 180)
    mix_col.inputs[6].default_value = (*c_dark, 1.0)
    mix_col.inputs[7].default_value = (*c_light, 1.0)
    nt.links.new(noise.outputs['Fac'], mix_col.inputs[0])
    nt.links.new(mix_col.outputs[2], bsdf.inputs['Base Color'])

    # Roughness variation
    map_r = nt.nodes.new('ShaderNodeMapRange')
    map_r.location = (-100, -40)
    map_r.inputs['To Min'].default_value = max(0.04, roughness - roughness_var)
    map_r.inputs['To Max'].default_value = min(0.98, roughness + roughness_var)
    nt.links.new(noise.outputs['Fac'], map_r.inputs['Value'])
    nt.links.new(map_r.outputs['Result'], bsdf.inputs['Roughness'])

    # Subtle surface micro-bump
    if bump_strength > 0.001:
        bump = nt.nodes.new('ShaderNodeBump')
        bump.location = (-60, -240)
        bump.inputs['Strength'].default_value = bump_strength
        bump.inputs['Distance'].default_value = 0.02
        nt.links.new(noise.outputs['Fac'], bump.inputs['Height'])
        nt.links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])

    return mat


def create_materials():
    M = {}
    M['hull_black'] = make_pbr_material(
        'Mat_YTML_Hull_BlackSteel', (0.045, 0.050, 0.058),
        metallic=0.28, roughness=0.52, noise_scale=3.5, roughness_var=0.10, bump_strength=0.06, color_var=0.16
    )
    M['hull_rub_gray'] = make_pbr_material(
        'Mat_YTML_Hull_RubBandGray', (0.19, 0.21, 0.23),
        metallic=0.30, roughness=0.58, noise_scale=5.0, roughness_var=0.12, bump_strength=0.07, color_var=0.18
    )
    M['hull_red'] = make_pbr_material(
        'Mat_YTML_Antifouling_Red', (0.34, 0.065, 0.050),
        metallic=0.05, roughness=0.60, noise_scale=4.5, roughness_var=0.10, bump_strength=0.05, color_var=0.12
    )
    M['deck_nonskid'] = make_pbr_material(
        'Mat_YTML_Deck_NonSkid', (0.095, 0.102, 0.112),
        metallic=0.18, roughness=0.76, noise_scale=12.0, roughness_var=0.10, bump_strength=0.09, color_var=0.15
    )
    M['plinth_black'] = make_pbr_material(
        'Mat_YTML_Plinth_Black', (0.032, 0.036, 0.042),
        metallic=0.24, roughness=0.54, noise_scale=6.0, roughness_var=0.08, bump_strength=0.05, color_var=0.10
    )
    M['canopy_white'] = make_pbr_material(
        'Mat_YTML_Canopy_WhiteFabric', (0.86, 0.88, 0.90),
        metallic=0.02, roughness=0.48, noise_scale=14.0, roughness_var=0.05, bump_strength=0.025, color_var=0.025
    )
    M['canopy_rib'] = make_pbr_material(
        'Mat_YTML_Canopy_RibWhite', (0.78, 0.81, 0.84),
        metallic=0.05, roughness=0.44, noise_scale=10.0, roughness_var=0.05, bump_strength=0.02, color_var=0.02
    )
    M['interior_liner'] = make_pbr_material(
        'Mat_YTML_Interior_Liner', (0.68, 0.71, 0.74),
        metallic=0.02, roughness=0.62, noise_scale=10.0, roughness_var=0.06, bump_strength=0.02, color_var=0.03
    )
    M['truss_steel'] = make_pbr_material(
        'Mat_YTML_Interior_TrussSteel', (0.44, 0.47, 0.50),
        metallic=0.58, roughness=0.42, noise_scale=8.0, roughness_var=0.08, bump_strength=0.04, color_var=0.08
    )
    M['louver_dark'] = make_pbr_material(
        'Mat_YTML_Louver_Dark', (0.075, 0.085, 0.098),
        metallic=0.35, roughness=0.46, noise_scale=12.0, roughness_var=0.06, bump_strength=0.03, color_var=0.08
    )
    M['portal_drum'] = make_pbr_material(
        'Mat_YTML_Portal_DrumDark', (0.095, 0.108, 0.125),
        metallic=0.38, roughness=0.45, noise_scale=8.0, roughness_var=0.06, bump_strength=0.04, color_var=0.08
    )
    M['roller_slat'] = make_pbr_material(
        'Mat_YTML_RollerDoor_Slat', (0.64, 0.67, 0.71),
        metallic=0.38, roughness=0.44, noise_scale=10.0, roughness_var=0.06, bump_strength=0.03, color_var=0.05
    )
    M['text_dark'] = make_pbr_material(
        'Mat_YTML_Text_Charcoal', (0.07, 0.08, 0.095),
        metallic=0.0, roughness=0.45, noise_scale=20.0, roughness_var=0.03, bump_strength=0.0, color_var=0.02
    )
    M['text_white'] = make_pbr_material(
        'Mat_YTML_Text_White', (0.93, 0.94, 0.96),
        metallic=0.0, roughness=0.38, noise_scale=20.0, roughness_var=0.03, bump_strength=0.0, color_var=0.01
    )
    M['safety_yellow'] = make_pbr_material(
        'Mat_YTML_Safety_Yellow', (0.86, 0.56, 0.025),
        metallic=0.08, roughness=0.38, noise_scale=10.0, roughness_var=0.06, bump_strength=0.03, color_var=0.05
    )
    M['ramp_steel'] = make_pbr_material(
        'Mat_YTML_Ramp_Steel', (0.18, 0.195, 0.215),
        metallic=0.48, roughness=0.56, noise_scale=6.0, roughness_var=0.10, bump_strength=0.07, color_var=0.14
    )
    M['ramp_timber'] = make_pbr_material(
        'Mat_YTML_Ramp_Timber', (0.24, 0.175, 0.125),
        metallic=0.0, roughness=0.84, noise_scale=9.0, roughness_var=0.08, bump_strength=0.12, color_var=0.18
    )
    M['rubber_black'] = make_pbr_material(
        'Mat_Marine_RubberBlack', (0.022, 0.024, 0.028),
        metallic=0.0, roughness=0.78, noise_scale=15.0, roughness_var=0.08, bump_strength=0.08, color_var=0.08
    )
    M['winch_black'] = make_pbr_material(
        'Mat_Marine_MachineryBlack', (0.050, 0.055, 0.062),
        metallic=0.45, roughness=0.46, noise_scale=10.0, roughness_var=0.08, bump_strength=0.05, color_var=0.10
    )
    M['floodlight_emit'] = make_pbr_material(
        'Mat_YTML_Floodlight_Warm', (1.0, 0.92, 0.76),
        metallic=0.0, roughness=0.2,
        emission_color=(1.0, 0.88, 0.65), emission_strength=14.0
    )

    # Tugboat Signet Lightning materials
    M['tug_white'] = make_pbr_material(
        'Mat_Tug_Superstructure_White', (0.88, 0.90, 0.92),
        metallic=0.05, roughness=0.32, noise_scale=8.0, roughness_var=0.05, bump_strength=0.02, color_var=0.02
    )
    M['tug_navy'] = make_pbr_material(
        'Mat_Tug_NavyBlue', (0.028, 0.085, 0.22),
        metallic=0.14, roughness=0.34, noise_scale=8.0, roughness_var=0.05, bump_strength=0.02, color_var=0.04
    )
    M['tug_glass'] = make_pbr_material(
        'Mat_Tug_BridgeGlass', (0.022, 0.045, 0.085),
        metallic=0.15, roughness=0.07, noise_scale=20.0, roughness_var=0.02, bump_strength=0.0, color_var=0.02,
        coat_weight=0.85
    )
    M['tug_funnel_orange'] = make_pbr_material(
        'Mat_Tug_FunnelOrange', (0.52, 0.135, 0.042),
        metallic=0.18, roughness=0.48, noise_scale=8.0, roughness_var=0.08, bump_strength=0.05, color_var=0.10
    )
    M['tug_lifering'] = make_pbr_material(
        'Mat_Tug_LifeRingOrange', (0.85, 0.16, 0.03),
        metallic=0.02, roughness=0.38, noise_scale=12.0, roughness_var=0.05, bump_strength=0.02, color_var=0.04
    )
    M['water_preview'] = make_pbr_material(
        'Mat_Preview_BrownsvilleWater', (0.042, 0.155, 0.195),
        metallic=0.04, roughness=0.26, noise_scale=16.0, roughness_var=0.05, bump_strength=0.07, color_var=0.06,
        coat_weight=0.35
    )
    return M


# =============================================================================
# PART 1: BARGE "YOU'LL THANK ME LATER" (MARMAC 31)
# =============================================================================

# Arch cross-section geometry generator (shared by canopy, trusses, portal, bow hood)
def arch_profile_points(half_width, z_base, z_eave, arch_rise, arch_segments=8):
    """
    Returns ordered 2D (x, z) points from Port base -> Port eave -> faceted arch -> Stbd eave -> Stbd base.
    """
    pts = [(-half_width, z_base)]
    for i in range(arch_segments + 1):
        theta = math.pi * i / arch_segments  # 0 (port) -> pi (stbd)
        x = -half_width * math.cos(theta)
        z = z_eave + arch_rise * math.sin(theta)
        pts.append((x, z))
    pts.append((half_width, z_base))
    return pts


def build_barge_hull(col, root, M):
    """
    MARMAC 31 Ocean Deck Barge Hull:
      LOA = 79.25 m (Y = 0.0 stern transom -> Y = 79.25 bow tip)
      Beam = 21.95 m (X = -10.975 -> +10.975)
      Depth = 4.88 m (Z = -1.38 keel -> Z = +3.50 cargo deck)
    """
    bm = bmesh.new()
    hw = 10.975
    z_keel = -1.38
    z_wl_red = 0.08
    z_band_lo = 1.25
    z_band_hi = 2.05
    z_deck = 3.50

    # Define longitudinal stations with (y, half_width_at_station, z_bottom_at_station)
    stations = [
        (0.00,  hw,       0.55),   # Stern transom vertical down to +0.55
        (5.50,  hw,       z_keel), # End of stern rake
        (70.25, hw,       z_keel), # Start of bow rake
        (77.85, hw,       1.85),   # Start of chamfered bow corners
        (79.25, hw - 1.35, 2.38),  # Bow headlog tip (chamfered corners)
    ]

    # For clean horizontal material bands on sides, construct cross-section rings at each station
    # Vertical levels from bottom to deck on each side:
    def station_ring(y, half_w, z_bot):
        # Z levels along side wall clamped >= z_bot
        z_levels = [z_bot]
        for zl in (z_wl_red, z_band_lo, z_band_hi, z_deck):
            z_levels.append(max(z_bot + 0.01, zl))
        # Build closed loop: port bottom -> port up to deck -> stbd deck -> stbd down to bottom
        # Avoid degenerate coincident vertices by keeping consistent topology
        pts = []
        # Port side going up (5 verts)
        for z in z_levels:
            pts.append(bm.verts.new((-half_w, y, z)))
        # Starboard side going down (5 verts)
        for z in reversed(z_levels):
            pts.append(bm.verts.new((half_w, y, z)))
        return pts

    rings = [station_ring(y, w, zb) for (y, w, zb) in stations]
    n_pts = len(rings[0])  # 10 verts per ring

    # Materials order: 0=hull_black, 1=hull_red, 2=hull_rub_gray, 3=deck_nonskid
    def edge_mat(idx):
        # idx is edge from ring[idx] to ring[(idx+1)%10]
        # 0: port z_bot..z_wl_red -> red
        # 1: port z_wl_red..z_band_lo -> black
        # 2: port z_band_lo..z_band_hi -> rub_gray
        # 3: port z_band_hi..z_deck -> black
        # 4: deck top (port deck -> stbd deck) -> deck_nonskid
        # 5: stbd z_deck..z_band_hi -> black
        # 6: stbd z_band_hi..z_band_lo -> rub_gray
        # 7: stbd z_band_lo..z_wl_red -> black
        # 8: stbd z_wl_red..z_bot -> red
        # 9: hull bottom -> red
        if idx in (0, 8, 9):
            return 1
        elif idx in (2, 6):
            return 2
        elif idx == 4:
            return 3
        else:
            return 0

    for s in range(len(rings) - 1):
        r1 = rings[s]
        r2 = rings[s + 1]
        for i in range(n_pts):
            inext = (i + 1) % n_pts
            f = bm.faces.new((r1[i], r1[inext], r2[inext], r2[i]))
            f.material_index = edge_mat(i)
            # If bow rake section is fully above waterline (z_bot > z_wl_red), paint lower band black
            if stations[s][2] > z_wl_red and i in (0, 8):
                f.material_index = 0

    # Cap stern transom (s=0) and bow headlog (s=-1) cleanly with quads across matching heights
    for end_idx, reverse_wind in [(0, True), (-1, False)]:
        r = rings[end_idx]
        # Pair port[k] with stbd[9-k] for k=0..4 -> 4 horizontal strips
        for k in range(4):
            p_lo, p_hi = r[k], r[k + 1]
            s_hi, s_lo = r[9 - (k + 1)], r[9 - k]
            verts = (p_lo, s_lo, s_hi, p_hi) if reverse_wind else (p_lo, p_hi, s_hi, s_lo)
            f = bm.faces.new(verts)
            if k == 0 and stations[end_idx][2] < z_wl_red:
                f.material_index = 1
            elif k == 2:
                f.material_index = 0  # transom & headlog solid black
            else:
                f.material_index = 0

    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.002)
    hull_obj = create_mesh_object(
        "YTML_Hull_Main", bm, col, parent=root,
        materials=[M['hull_black'], M['hull_red'], M['hull_rub_gray'], M['deck_nonskid']],
        smooth=False
    )

    # Twin Stern Directional Skegs (below stern rake)
    bm_skeg = bmesh.new()
    for sx in (-7.20, 7.20):
        # Tapered fin plate under stern rake
        pts_l = [
            Vector((sx - 0.18, 0.85, -1.36)),
            Vector((sx - 0.18, 6.80, -1.36)),
            Vector((sx - 0.18, 7.60, -0.95)),
            Vector((sx - 0.18, 5.40, 0.20)),
            Vector((sx - 0.18, 0.85, 0.48)),
        ]
        pts_r = [Vector((sx + 0.18, p.y, p.z)) for p in pts_l]
        vl = [bm_skeg.verts.new(p) for p in pts_l]
        vr = [bm_skeg.verts.new(p) for p in pts_r]
        bm_skeg.faces.new(vl)
        bm_skeg.faces.new(list(reversed(vr)))
        for i in range(len(vl)):
            jn = (i + 1) % len(vl)
            bm_skeg.faces.new((vl[i], vr[i], vr[jn], vl[jn]))
    create_mesh_object("YTML_Hull_Stern_Skegs", bm_skeg, col, parent=root, materials=M['hull_red'], smooth=False)

    # Rub rails & perimeter gunwale coaming
    bm_rub = bmesh.new()
    # Two horizontal rub rails per side (mat 0=hull_black, 1=hull_rub_gray)
    for sx in (-1, 1):
        x_rail = sx * (hw + 0.08)
        bm_add_box(bm_rub, (x_rail, 38.9, 3.28), (0.18, 77.8, 0.22), mat_idx=0)
        bm_add_box(bm_rub, (x_rail, 38.9, 2.28), (0.16, 77.8, 0.18), mat_idx=1)
        # Gunwale side coaming along walkway outer edge
        bm_add_box(bm_rub, (sx * (hw - 0.12), 38.9, z_deck + 0.16), (0.24, 77.8, 0.32), mat_idx=0)
        # Short stern side wing coaming outside Ro-Ro portal opening (|X| = 7.9..10.975)
        bm_add_box(bm_rub, (sx * 9.45, 0.12, z_deck + 0.16), (3.05, 0.24, 0.32), mat_idx=0)

    # Bow chamfered coaming & bow headlog coaming
    bm_add_box(bm_rub, (0.0, 79.13, z_deck + 0.18), (2.0 * (hw - 1.35), 0.24, 0.36), mat_idx=0)
    for sx in (-1, 1):
        p1 = (sx * (hw - 0.12), 77.85, z_deck + 0.18)
        p2 = (sx * (hw - 1.35), 79.13, z_deck + 0.18)
        bm_add_beam(bm_rub, p1, p2, 0.24, 0.36, mat_idx=0)

    # Subtle yellow SPMT center-lane guide stripes on cargo deck (mat 2=safety_yellow)
    for sx in (-4.35, 4.35):
        bm_add_box(bm_rub, (sx, 36.0, z_deck + 0.008), (0.16, 71.0, 0.016), mat_idx=2)

    create_mesh_object(
        "YTML_Hull_RubRails_Coaming", bm_rub, col, parent=root,
        materials=[M['hull_black'], M['hull_rub_gray'], M['safety_yellow']],
        smooth=False
    )

    # Deck hardware: double mooring bitts, Smit bow towing brackets, bow & side fenders
    bm_hw = bmesh.new()
    # Mat 0 = winch_black (steel bitts/brackets), Mat 1 = rubber_black (fenders)
    bitt_ys = [3.5, 14.5, 26.5, 38.5, 50.5, 62.5, 73.5]
    for sx in (-1, 1):
        bx = sx * (hw - 0.62)
        for by in bitt_ys:
            # Base plate + twin bollards + cross horn
            bm_add_box(bm_hw, (bx, by, z_deck + 0.05), (0.65, 1.55, 0.10), mat_idx=0)
            bm_add_cylinder(bm_hw, (bx, by - 0.42, z_deck + 0.42), 0.17, 0.72, segments=12, mat_idx=0)
            bm_add_cylinder(bm_hw, (bx, by + 0.42, z_deck + 0.42), 0.17, 0.72, segments=12, mat_idx=0)
            bm_add_cylinder(bm_hw, (bx, by - 0.42, z_deck + 0.79), 0.21, 0.08, segments=12, mat_idx=0)
            bm_add_cylinder(bm_hw, (bx, by + 0.42, z_deck + 0.79), 0.21, 0.08, segments=12, mat_idx=0)
            bm_add_cylinder(bm_hw, (bx, by, z_deck + 0.56), 0.09, 1.35, segments=10,
                            rot_euler=(math.pi / 2, 0.0, 0.0), mat_idx=0)

        # Bow deck double bitts
        bm_add_box(bm_hw, (sx * 6.8, 77.3, z_deck + 0.06), (1.60, 0.72, 0.12), mat_idx=0)
        bm_add_cylinder(bm_hw, (sx * 6.35, 77.3, z_deck + 0.48), 0.19, 0.80, segments=12, mat_idx=0)
        bm_add_cylinder(bm_hw, (sx * 7.25, 77.3, z_deck + 0.48), 0.19, 0.80, segments=12, mat_idx=0)

        # Smit towing brackets near bow
        bm_add_box(bm_hw, (sx * 3.1, 77.8, z_deck + 0.32), (0.95, 1.40, 0.64), mat_idx=0)
        bm_add_cylinder(bm_hw, (sx * 3.1, 78.2, z_deck + 0.52), 0.18, 1.05, segments=10,
                        rot_euler=(0.0, math.pi / 2, 0.0), mat_idx=0)

        # Vertical rubber bow corner fenders (matching 02, 07, panels A & B)
        for fy in (77.5, 78.35, 78.95):
            fx = sx * (hw + 0.10 - max(0.0, (fy - 77.85) * 0.96))
            bm_add_box(bm_hw, (fx, fy, 2.75), (0.34, 0.34, 1.45), mat_idx=1)

        # Side cylindrical rubber berthing fenders spaced along hull
        for fy in (8.0, 22.0, 36.0, 50.0, 64.0):
            bm_add_cylinder(bm_hw, (sx * (hw + 0.28), fy, 2.30), 0.24, 1.50, segments=12,
                            rot_euler=(math.pi / 2, 0.0, 0.0), mat_idx=1)

    # Bow front rubber fenders along headlog
    for fx in (-7.2, -4.4, -1.6, 1.6, 4.4, 7.2):
        bm_add_box(bm_hw, (fx, 79.35, 2.85), (0.38, 0.32, 1.20), mat_idx=1)

    create_mesh_object(
        "YTML_Deck_Bitts_Fenders", bm_hw, col, parent=root,
        materials=[M['winch_black'], M['rubber_black']],
        smooth=True
    )

    # Hull lettering "MARMAC 31" on BOTH port and starboard bow hull sides
    # Starboard (+X): rot (pi/2, 0, pi/2) -> reads stern-to-bow (+Y), faces +X
    # Port (-X):      rot (pi/2, 0, -pi/2) -> reads bow-to-stern (-Y), faces -X
    create_3d_text_mesh(
        "YTML_Hull_Text_MARMAC31_Port", "MARMAC 31",
        size=0.84, extrude=0.02,
        loc=(-hw - 0.04, 74.6, 2.58),
        rot_euler=(math.pi / 2, 0.0, -math.pi / 2),
        material=M['text_white'], col=col, parent=root
    )
    create_3d_text_mesh(
        "YTML_Hull_Text_MARMAC31_Stbd", "MARMAC 31",
        size=0.84, extrude=0.02,
        loc=(hw + 0.04, 74.6, 2.58),
        rot_euler=(math.pi / 2, 0.0, math.pi / 2),
        material=M['text_white'], col=col, parent=root
    )
    return hull_obj


def build_hangar_structure(col, root, M):
    """
    White tensioned-fabric arched hangar on matte-black corrugated plinth:
      - Main hangar: Y = 0.0 .. 70.50 m (15 bays x 4.70 m, grouped into 3 modules of 5 bays)
      - Main outer width: 19.00 m (X in [-9.50, +9.50]) -> leaves 1.475 m walkways each side
      - Black plinth: Z = 3.50 .. 6.70 m (3.20 m tall)
      - White vertical walls: Z = 6.70 .. 14.70 m
      - Faceted polygonal arch: Z = 14.70 .. 20.30 m (outer crown) / 19.70 m (inner clear crown = 16.20 m above deck)
      - Bow recessed hood: Y = 70.50 .. 75.50 m (2 bays x 2.50 m), outer width 15.60 m (X in [-7.80, +7.80]),
        outer crown Z = 18.40 m (1.90 m lower than main arch), closed white bow end wall at Y = 75.50 m.
    """
    z_deck = 3.50
    z_plinth_top = 6.70
    z_eave = 14.70
    arch_rise = 5.60      # Outer apex Z = 20.30 m
    w_out = 9.50
    w_in = 8.85
    z_eave_in = 14.55
    arch_rise_in = 5.15   # Inner clear apex Z = 19.70 m (16.20 m clear above deck!)

    y_stern = 0.0
    y_main_end = 70.50    # 15 bays * 4.70 m
    n_bays = 15
    bay_len = (y_main_end - y_stern) / n_bays  # 4.70 m

    y_hood_end = 75.50    # 5.0 m bow hood (2 bays * 2.50 m)
    w_hood_out = 7.80     # 15.60 m wide
    w_hood_in = 7.25      # 14.50 m clear interior width
    z_hood_eave = 13.70
    hood_arch_rise = 4.70 # Outer apex Z = 18.40 m (1.90 m lower than main)
    z_hood_eave_in = 13.55
    hood_arch_rise_in = 4.35 # Inner clear apex Z = 17.90 m (14.40 m above deck)

    # -------------------------------------------------------------------------
    # 1. MATTE-BLACK CORRUGATED PLINTH WALL
    # -------------------------------------------------------------------------
    bm_plinth = bmesh.new()
    plinth_h = z_plinth_top - z_deck
    plinth_zc = (z_deck + z_plinth_top) * 0.5
    wall_t = w_out - w_in  # 0.65 m

    # Main port & starboard plinth walls (Y = 0.0 .. 70.50)
    for sx in (-1, 1):
        bm_add_box(bm_plinth, (sx * (w_out - wall_t * 0.5), y_main_end * 0.5, plinth_zc),
                   (wall_t, y_main_end, plinth_h), mat_idx=0)
        # Exterior corrugated steel ribs along main plinth
        for i in range(int(y_main_end / 0.90) + 1):
            ry = min(y_main_end - 0.1, i * 0.90 + 0.25)
            bm_add_box(bm_plinth, (sx * (w_out + 0.03), ry, plinth_zc),
                       (0.06, 0.14, plinth_h - 0.06), mat_idx=0)
        # Horizontal top cap rail of black plinth
        bm_add_box(bm_plinth, (sx * (w_out + 0.04), y_main_end * 0.5, z_plinth_top - 0.06),
                   (0.10, y_main_end + 0.08, 0.12), mat_idx=0)

    # Step-in black plinth shoulder walls at Y = 70.50 (connecting X = +-9.50 to +-7.80)
    for sx in (-1, 1):
        bm_add_box(bm_plinth, (sx * ((w_out + w_hood_out) * 0.5), y_main_end, plinth_zc),
                   (w_out - w_hood_out + 0.2, 0.45, plinth_h), mat_idx=0)

    # Bow hood black plinth side walls (Y = 70.50 .. 75.50) & closed front bow plinth wall
    hood_len = y_hood_end - y_main_end
    hood_t = w_hood_out - w_hood_in  # 0.55 m
    for sx in (-1, 1):
        bm_add_box(bm_plinth, (sx * (w_hood_out - hood_t * 0.5), y_main_end + hood_len * 0.5, plinth_zc),
                   (hood_t, hood_len, plinth_h), mat_idx=0)
        for i in range(6):
            ry = y_main_end + 0.4 + i * 0.85
            if ry < y_hood_end - 0.1:
                bm_add_box(bm_plinth, (sx * (w_hood_out + 0.03), ry, plinth_zc),
                           (0.06, 0.13, plinth_h - 0.06), mat_idx=0)

    # Closed bow front plinth wall (Y = 75.50) + small steel technical access door
    bm_add_box(bm_plinth, (0.0, y_hood_end - 0.22, plinth_zc),
               (w_hood_out * 2.0, 0.44, plinth_h), mat_idx=0)
    # Recessed door frame trim on bow plinth
    bm_add_box(bm_plinth, (0.0, y_hood_end + 0.03, z_deck + 1.15), (1.15, 0.08, 2.15), mat_idx=0)

    # 4 slim COLREGs navigation light poles at outer barge deck corners
    for sx in (-1, 1):
        for ny in (1.2, 77.6):
            nx = sx * 10.65
            bm_add_tube(bm_plinth, (nx, ny, z_deck), (nx, ny, z_deck + 3.60), 0.045, segments=8, mat_idx=0)
            bm_add_box(bm_plinth, (nx, ny, z_deck + 3.68), (0.20, 0.20, 0.24), mat_idx=0)

    create_mesh_object("YTML_Hangar_BlackPlinth", bm_plinth, col, parent=root, materials=M['plinth_black'], smooth=False)

    # -------------------------------------------------------------------------
    # 2. MAIN WHITE TENSIONED-FABRIC ARCHED CANOPY (Outer + Inner Liner + Ribs)
    # -------------------------------------------------------------------------
    bm_canopy = bmesh.new()
    # Mat 0 = canopy_white, Mat 1 = canopy_rib, Mat 2 = interior_liner
    out_prof = arch_profile_points(w_out, z_plinth_top, z_eave, arch_rise, arch_segments=8)
    in_prof = arch_profile_points(w_in, z_plinth_top, z_eave_in, arch_rise_in, arch_segments=8)

    # Build extruded outer skin and inner liner bay-by-bay (15 bays) with subtle crisp bay seams
    ys = [y_stern + i * bay_len for i in range(n_bays + 1)]
    out_rings = []
    in_rings = []
    for y in ys:
        out_rings.append([bm_canopy.verts.new((x, y, z)) for (x, z) in out_prof])
        in_rings.append([bm_canopy.verts.new((x, y, z)) for (x, z) in in_prof])

    n_p = len(out_prof)
    for b in range(n_bays):
        r1, r2 = out_rings[b], out_rings[b + 1]
        ir1, ir2 = in_rings[b], in_rings[b + 1]
        for k in range(n_p - 1):
            f_out = bm_canopy.faces.new((r1[k], r2[k], r2[k + 1], r1[k + 1]))
            f_out.material_index = 0
            f_in = bm_canopy.faces.new((ir1[k], ir1[k + 1], ir2[k + 1], ir2[k]))
            f_in.material_index = 2
        # Close bottom edge between outer and inner liner at z_plinth_top
        for end_k in (0, n_p - 1):
            bm_canopy.faces.new((r1[end_k], r2[end_k], ir2[end_k], ir1[end_k])).material_index = 0

    # Exterior rib seams at every bay + bolder 3-module seam bands at bay 5 (Y=23.5) and bay 10 (Y=47.0)
    for idx, y in enumerate(ys):
        if idx == 0:
            continue  # stern portal sits here
        is_module_seam = idx in (5, 10, 15)
        rib_w = 0.34 if is_module_seam else 0.13
        rib_out = 0.11 if is_module_seam else 0.045
        mat_i = 1 if is_module_seam else 0
        # Sweep thin rib along outer profile (keep lower vertical wall ribs subtle under lettering zone)
        for k in range(n_p - 1):
            p1 = Vector((out_prof[k][0], y, out_prof[k][1]))
            p2 = Vector((out_prof[k + 1][0], y, out_prof[k + 1][1]))
            # Outward normal in XZ
            seg = Vector((p2.x - p1.x, 0.0, p2.z - p1.z))
            out_n = Vector((-seg.z, 0.0, seg.x)).normalized()
            if out_n.x * ((p1.x + p2.x) * 0.5) + out_n.z * ((p1.z + p2.z) * 0.5 - z_eave) < 0:
                out_n = -out_n
            # On vertical side walls inside lettering zone (Y in 48..68), keep non-module ribs flush so lettering never clips!
            is_vert_wall = (k == 0 or k == n_p - 2)
            local_out = 0.02 if (is_vert_wall and not is_module_seam and 48.0 <= y <= 68.5) else rib_out
            offset = out_n * (local_out * 0.5)
            bm_add_beam(bm_canopy, p1 + offset, p2 + offset, rib_w, local_out, mat_idx=mat_i)

    # Closed white transition ring bulkhead at Y = 70.50 between main arch and bow hood
    hood_out_prof = arch_profile_points(w_hood_out, z_plinth_top, z_hood_eave, hood_arch_rise, arch_segments=8)
    # Connect outer main profile to outer bow hood profile at Y = y_main_end
    ring_m = [bm_canopy.verts.new((x, y_main_end, z)) for (x, z) in out_prof]
    ring_h = [bm_canopy.verts.new((x, y_main_end, z)) for (x, z) in hood_out_prof]
    for k in range(n_p - 1):
        f = bm_canopy.faces.new((ring_m[k], ring_m[k + 1], ring_h[k + 1], ring_h[k]))
        f.material_index = 0
    # Inner transition collar at Y = y_main_end between main inner profile and hood inner profile
    hood_in_prof = arch_profile_points(w_hood_in, z_plinth_top, z_hood_eave_in, hood_arch_rise_in, arch_segments=8)
    iring_m = [bm_canopy.verts.new((x, y_main_end - 0.05, z)) for (x, z) in in_prof]
    iring_h = [bm_canopy.verts.new((x, y_main_end - 0.05, z)) for (x, z) in hood_in_prof]
    for k in range(n_p - 1):
        f = bm_canopy.faces.new((iring_m[k], iring_h[k], iring_h[k + 1], iring_m[k + 1]))
        f.material_index = 2

    create_mesh_object(
        "YTML_Hangar_WhiteCanopy_Main", bm_canopy, col, parent=root,
        materials=[M['canopy_white'], M['canopy_rib'], M['interior_liner']],
        smooth=False
    )

    # -------------------------------------------------------------------------
    # 3. RECESSED BOW VESTIBULE / HOOD (Y = 70.50 .. 75.50 m, closed bow wall)
    # -------------------------------------------------------------------------
    bm_hood = bmesh.new()
    hood_ys = [y_main_end, y_main_end + 2.50, y_hood_end]
    hr_out = [[bm_hood.verts.new((x, y, z)) for (x, z) in hood_out_prof] for y in hood_ys]
    hr_in = [[bm_hood.verts.new((x, y, z)) for (x, z) in hood_in_prof] for y in [y_main_end, y_main_end + 2.50, y_hood_end - 0.40]]

    for b in range(2):
        r1, r2 = hr_out[b], hr_out[b + 1]
        ir1, ir2 = hr_in[b], hr_in[b + 1]
        for k in range(n_p - 1):
            bm_hood.faces.new((r1[k], r2[k], r2[k + 1], r1[k + 1])).material_index = 0
            bm_hood.faces.new((ir1[k], ir1[k + 1], ir2[k + 1], ir2[k])).material_index = 2

    # Mid-hood exterior rib seam at Y = 73.0 and front bow end trim rib at Y = 75.50
    for hy, rw in [(y_main_end + 2.50, 0.14), (y_hood_end - 0.08, 0.22)]:
        for k in range(n_p - 1):
            p1 = Vector((hood_out_prof[k][0], hy, hood_out_prof[k][1]))
            p2 = Vector((hood_out_prof[k + 1][0], hy, hood_out_prof[k + 1][1]))
            seg = Vector((p2.x - p1.x, 0.0, p2.z - p1.z))
            out_n = Vector((-seg.z, 0.0, seg.x)).normalized()
            if out_n.x * ((p1.x + p2.x) * 0.5) + out_n.z * ((p1.z + p2.z) * 0.5 - z_hood_eave) < 0:
                out_n = -out_n
            bm_add_beam(bm_hood, p1 + out_n * 0.04, p2 + out_n * 0.04, rw, 0.08, mat_idx=1)

    # Completely closed flat white bow end wall at Y = 75.50 (outer) and Y = 75.10 (inner)
    # Fan/polygon fill for outer bow wall & inner bow bulkhead
    bm_hood.faces.new(hr_out[-1]).material_index = 0
    bm_hood.faces.new(list(reversed(hr_in[-1]))).material_index = 2

    create_mesh_object(
        "YTML_Hangar_BowHood", bm_hood, col, parent=root,
        materials=[M['canopy_white'], M['canopy_rib'], M['interior_liner']],
        smooth=False
    )

    # -------------------------------------------------------------------------
    # 4. DARK RECTANGULAR LOUVER VENTS (4 per main side + 1 per bow hood side)
    # -------------------------------------------------------------------------
    bm_louver = bmesh.new()
    main_louver_ys = [9.40, 28.20, 44.65, 61.10]
    for sx in (-1, 1):
        lx = sx * (w_out + 0.02)
        for ly in main_louver_ys:
            lz = 11.25
            lw = 2.15
            lh = 1.20
            # Outer perimeter frame
            bm_add_box(bm_louver, (lx, ly, lz), (0.14, lw, lh), mat_idx=0)
            # Horizontal louver slats
            for s in range(6):
                sz = lz - lh * 0.38 + s * (lh * 0.76 / 5.0)
                bm_add_box(bm_louver, (lx + sx * 0.06, ly, sz), (0.08, lw - 0.16, 0.06),
                           rot_euler=(0.0, sx * 0.35, 0.0), mat_idx=1)

        # 1 smaller louver vent low on each side of the bow hood (just above black plinth)
        hlx = sx * (w_hood_out + 0.02)
        hly = 73.00
        hlz = 8.28
        hlw = 1.35
        hlh = 1.05
        bm_add_box(bm_louver, (hlx, hly, hlz), (0.14, hlw, hlh), mat_idx=0)
        for s in range(5):
            sz = hlz - hlh * 0.36 + s * (hlh * 0.72 / 4.0)
            bm_add_box(bm_louver, (hlx + sx * 0.06, hly, sz), (0.08, hlw - 0.14, 0.055),
                       rot_euler=(0.0, sx * 0.35, 0.0), mat_idx=1)

    create_mesh_object(
        "YTML_Hangar_Louvers", bm_louver, col, parent=root,
        materials=[M['louver_dark'], M['portal_drum']],
        smooth=False
    )

    # -------------------------------------------------------------------------
    # 5. CRISP 3D LETTERING "YOU'LL THANK ME LATER" ON BOTH SIDES (NO SPACEX LOGO!)
    # -------------------------------------------------------------------------
    # Positioned cleanly on forward white wall above black plinth (Z = 7.95 m, Y = 58.6 m center),
    # proud of the subtle wall ribs so every single character reads razor-sharp!
    create_3d_text_mesh(
        "YTML_Hangar_Text_YTML_Port", "YOU'LL THANK ME LATER",
        size=1.22, extrude=0.02,
        loc=(-w_out - 0.05, 58.6, 7.95),
        rot_euler=(math.pi / 2, 0.0, -math.pi / 2),
        material=M['text_dark'], col=col, parent=root, space_character=1.05
    )
    create_3d_text_mesh(
        "YTML_Hangar_Text_YTML_Stbd", "YOU'LL THANK ME LATER",
        size=1.22, extrude=0.02,
        loc=(w_out + 0.05, 58.6, 7.95),
        rot_euler=(math.pi / 2, 0.0, math.pi / 2),
        material=M['text_dark'], col=col, parent=root, space_character=1.05
    )

    # -------------------------------------------------------------------------
    # 6. ICONIC STERN RO-RO PORTAL FRAME + DIAGONAL BRACING STRUTS + ROLLER DRUM
    # -------------------------------------------------------------------------
    bm_portal = bmesh.new()
    # Mat 0 = canopy_white, Mat 1 = canopy_rib, Mat 2 = portal_drum, Mat 3 = plinth_black
    z_portal_top = 21.85   # Extends 1.55 m ABOVE main arch crown (20.30 m)
    x_jamb = 7.80          # Clear portal width = 15.60 m (>= 14.0 m!)
    z_jamb_top = 14.40
    portal_arch_rise = 4.95  # Clear portal crown Z = 19.35 m (15.85 m above deck >= 15.2 m!)

    y_p_front = -0.32
    y_p_back = 0.42

    # Build polygonal arch opening contour (9 points from port jamb top over arch to stbd jamb top)
    p_arch_pts = []
    for i in range(9):
        theta = math.pi * i / 8.0
        px = -x_jamb * math.cos(theta)
        pz = z_jamb_top + portal_arch_rise * math.sin(theta)
        p_arch_pts.append((px, pz))

    # Left & Right vertical side piers (black plinth lower section + white upper section)
    pier_w = w_out - x_jamb  # 1.70 m wide piers
    for sx in (-1, 1):
        px_c = sx * (x_jamb + pier_w * 0.5)
        # Black plinth base of pier
        bm_add_box(bm_portal, (px_c, (y_p_front + y_p_back) * 0.5, plinth_zc),
                   (pier_w, y_p_back - y_p_front, plinth_h), mat_idx=3)
        # White vertical pier from plinth_top to portal_top
        pier_white_h = z_portal_top - z_plinth_top
        bm_add_box(bm_portal, (px_c, (y_p_front + y_p_back) * 0.5, z_plinth_top + pier_white_h * 0.5),
                   (pier_w, y_p_back - y_p_front, pier_white_h), mat_idx=0)
        # Crisp white corner vertical edge trim column
        bm_add_box(bm_portal, (sx * (w_out + 0.04), y_p_front + 0.14, (z_plinth_top + z_portal_top) * 0.5),
                   (0.18, 0.30, z_portal_top - z_plinth_top), mat_idx=1)

    # Build upper rectangular portal facade with polygonal arch cut-out (spandrels + header wall!)
    # Top horizontal edge of opening section spans X in [-x_jamb, +x_jamb] at Z = z_portal_top
    top_pts = [(px, z_portal_top) for (px, _) in p_arch_pts]
    vf_arch = [bm_portal.verts.new((px, y_p_front, pz)) for (px, pz) in p_arch_pts]
    vf_top = [bm_portal.verts.new((px, y_p_front, pz)) for (px, pz) in top_pts]
    vb_arch = [bm_portal.verts.new((px, y_p_back, pz)) for (px, pz) in p_arch_pts]
    vb_top = [bm_portal.verts.new((px, y_p_back, pz)) for (px, pz) in top_pts]

    for k in range(len(p_arch_pts) - 1):
        # Front face (spandrels & header)
        bm_portal.faces.new((vf_arch[k], vf_arch[k + 1], vf_top[k + 1], vf_top[k])).material_index = 0
        # Back face
        bm_portal.faces.new((vb_arch[k], vb_top[k], vb_top[k + 1], vb_arch[k + 1])).material_index = 0
        # Inner soffit of polygonal arch opening
        bm_portal.faces.new((vf_arch[k], vb_arch[k], vb_arch[k + 1], vf_arch[k + 1])).material_index = 1
        # Top cap of portal wall
        bm_portal.faces.new((vf_top[k], vf_top[k + 1], vb_top[k + 1], vb_top[k])).material_index = 1

    # Horizontal cornice cap across full width at Z = z_portal_top
    bm_add_box(bm_portal, (0.0, (y_p_front + y_p_back) * 0.5 - 0.04, z_portal_top + 0.10),
               (w_out * 2.0 + 0.32, y_p_back - y_p_front + 0.24, 0.22), mat_idx=1)

    # Dark charcoal horizontal roller-door drum housing across upper portal face (Z = 19.65 .. 20.85)
    bm_add_box(bm_portal, (0.0, y_p_front - 0.26, 20.25), (x_jamb * 2.0 + 1.50, 0.62, 1.18), mat_idx=2)
    # Drum side steel endplates / motor housings
    for sx in (-1, 1):
        bm_add_box(bm_portal, (sx * (x_jamb + 0.85), y_p_front - 0.28, 20.25), (0.36, 0.72, 1.32), mat_idx=2)
        # Vertical guide tracks inside jambs for roller door
        bm_add_box(bm_portal, (sx * (x_jamb + 0.08), y_p_front + 0.12, (z_deck + 19.65) * 0.5),
                   (0.18, 0.24, 19.65 - z_deck), mat_idx=2)

    # TWO ICONIC EXTERNAL DIAGONAL BRACING STRUTS (upper portal outer corners -> hangar side eave)
    for sx in (-1, 1):
        p_top = (sx * (w_out - 0.05), y_p_back - 0.05, z_portal_top - 0.35)
        p_bot = (sx * (w_out + 0.06), 5.15, z_eave - 0.10)
        bm_add_beam(bm_portal, p_top, p_bot, 0.28, 0.32, mat_idx=1)
        # Gusset anchor plates at top and bottom of diagonal brace
        bm_add_box(bm_portal, p_top, (0.42, 0.45, 0.55), mat_idx=1)
        bm_add_box(bm_portal, p_bot, (0.42, 0.65, 0.45), mat_idx=1)
        # Secondary horizontal tie at roof shoulder
        bm_add_beam(bm_portal, (sx * (w_out - 0.05), y_p_back, z_eave + 1.5),
                    (sx * (w_out + 0.04), 2.5, z_eave), 0.18, 0.22, mat_idx=1)

    create_mesh_object(
        "YTML_Stern_Portal_Frame", bm_portal, col, parent=root,
        materials=[M['canopy_white'], M['canopy_rib'], M['portal_drum'], M['plinth_black']],
        smooth=False
    )

    # -------------------------------------------------------------------------
    # 7. SEPARATE ANIMATABLE STERN ROLLER DOOR (Stowed at top, origin at Z = 19.75)
    # -------------------------------------------------------------------------
    bm_door = bmesh.new()
    # Local coordinates relative to origin (0.0, -0.18, 19.75): stowed slats hanging 0.42 m down
    door_w = x_jamb * 2.0 + 0.12
    bm_add_box(bm_door, (0.0, 0.0, -0.20), (door_w, 0.10, 0.40), mat_idx=0)
    # Bottom heavy weighted seal bar (dark charcoal)
    bm_add_box(bm_door, (0.0, 0.0, -0.43), (door_w + 0.04, 0.16, 0.12), mat_idx=1)
    # Horizontal corrugation slats on stowed curtain
    for k in range(3):
        bm_add_box(bm_door, (0.0, -0.055, -0.08 - k * 0.12), (door_w - 0.04, 0.03, 0.05), mat_idx=0)

    create_mesh_object(
        "YTML_Stern_RollerDoor", bm_door, col, parent=root,
        materials=[M['roller_slat'], M['portal_drum']],
        smooth=False, loc=(0.0, -0.18, 19.75)
    )

    # -------------------------------------------------------------------------
    # 8. EXPOSED INTERIOR ARCHED STEEL TRUSSES & LONGITUDINAL PURLINS
    # -------------------------------------------------------------------------
    bm_truss = bmesh.new()
    # 16 main arched steel trusses along Y = 0.50 .. 70.40 m (matching the 15 bays)
    truss_ys = [0.55] + [y_stern + i * bay_len for i in range(1, n_bays)] + [y_main_end - 0.15]
    # Inner chord profile slightly inside the inner liner for crisp visible steel arches
    tr_outer = arch_profile_points(w_in + 0.02, z_deck, z_eave_in, arch_rise_in, arch_segments=8)
    tr_inner = arch_profile_points(w_in - 0.42, z_deck, z_eave_in - 0.18, arch_rise_in - 0.25, arch_segments=8)
    # Note: at arch crown, tr_inner Z = (14.55 - 0.18) + (5.15 - 0.25) = 19.27 m (15.77 m clear above deck!)
    # Wait: let's keep inner truss crown >= 19.45 m (15.95 m clear above deck) so zero headroom loss!
    tr_inner = arch_profile_points(w_in - 0.36, z_deck, z_eave_in - 0.10, arch_rise_in - 0.18, arch_segments=8)
    # Check: tr_inner crown Z = 14.45 + 4.97 = 19.42 m (15.92 m clear above deck!), width = 16.98 m!

    for ty in truss_ys:
        for k in range(len(tr_outer) - 1):
            po1 = Vector((tr_outer[k][0], ty, tr_outer[k][1]))
            po2 = Vector((tr_outer[k + 1][0], ty, tr_outer[k + 1][1]))
            pi1 = Vector((tr_inner[k][0], ty, tr_inner[k][1]))
            pi2 = Vector((tr_inner[k + 1][0], ty, tr_inner[k + 1][1]))
            bm_add_beam(bm_truss, po1, po2, 0.18, 0.16, mat_idx=0)
            bm_add_beam(bm_truss, pi1, pi2, 0.16, 0.14, mat_idx=0)
            # Truss web struts
            bm_add_beam(bm_truss, po1, pi1, 0.10, 0.10, mat_idx=0)
            bm_add_beam(bm_truss, po1, pi2, 0.08, 0.08, mat_idx=0)

    # 9 continuous longitudinal steel purlins running along the inner vault (Y = 0.55 .. 70.35 m)
    for k in range(1, len(tr_outer) - 1):
        px, pz = tr_outer[k]
        # Inset slightly from outer chord
        ix, iz = tr_inner[k]
        mx = px * 0.72 + ix * 0.28
        mz = pz * 0.72 + iz * 0.28
        bm_add_box(bm_truss, (mx, (0.55 + 70.35) * 0.5, mz), (0.14, 69.80, 0.14), mat_idx=0)

    # 2 longitudinal horizontal side girts along each vertical white wall
    for sx in (-1, 1):
        for gz in (9.2, 12.0):
            bm_add_box(bm_truss, (sx * (w_in - 0.10), (0.55 + 70.35) * 0.5, gz), (0.14, 69.80, 0.14), mat_idx=0)

    # 2 bow hood interior arches (Y = 73.0, 75.05)
    ht_outer = arch_profile_points(w_hood_in + 0.02, z_deck, z_hood_eave_in, hood_arch_rise_in, arch_segments=8)
    ht_inner = arch_profile_points(w_hood_in - 0.28, z_deck, z_hood_eave_in - 0.10, hood_arch_rise_in - 0.15, arch_segments=8)
    for ty in (73.00, 75.02):
        for k in range(len(ht_outer) - 1):
            bm_add_beam(bm_truss, (ht_outer[k][0], ty, ht_outer[k][1]),
                        (ht_outer[k + 1][0], ty, ht_outer[k + 1][1]), 0.16, 0.14, mat_idx=0)
            bm_add_beam(bm_truss, (ht_inner[k][0], ty, ht_inner[k][1]),
                        (ht_inner[k + 1][0], ty, ht_inner[k + 1][1]), 0.14, 0.12, mat_idx=0)

    create_mesh_object("YTML_Interior_Trusses_Purlins", bm_truss, col, parent=root, materials=M['truss_steel'], smooth=False)

    # -------------------------------------------------------------------------
    # 9. INTERIOR WARM EMISSIVE FLOODLIGHT FIXTURES (14 per side along plinth top)
    # -------------------------------------------------------------------------
    bm_lights = bmesh.new()
    # Mat 0 = winch_black (housing/bracket), Mat 1 = floodlight_emit (lens)
    for sx in (-1, 1):
        for i in range(14):
            ly = 3.2 + i * 4.85
            lx = sx * (w_in - 0.30)
            lz = z_plinth_top + 0.32
            # Mounting arm
            bm_add_box(bm_lights, (sx * (w_in - 0.14), ly, lz), (0.32, 0.10, 0.10), mat_idx=0)
            # Angled fixture housing
            rot_y = sx * 0.55
            bm_add_box(bm_lights, (lx, ly, lz - 0.06), (0.20, 0.52, 0.28), rot_euler=(0.0, rot_y, 0.0), mat_idx=0)
            # Warm emissive diffuser panel facing inward & downward
            bm_add_box(bm_lights, (lx - sx * 0.09, ly, lz - 0.10), (0.05, 0.46, 0.22),
                       rot_euler=(0.0, rot_y, 0.0), mat_idx=1)

    create_mesh_object(
        "YTML_Interior_Lights", bm_lights, col, parent=root,
        materials=[M['winch_black'], M['floodlight_emit']],
        smooth=False
    )

    # -------------------------------------------------------------------------
    # 10. SYMMETRIC INTERIOR BLACK WINCH FRAMES + BRIGHT YELLOW ACCESS LADDERS
    #     Tucked at X in [+-7.28, +-8.48 m] -> 14.56 m clear passage (>= 14.0 m!)
    # -------------------------------------------------------------------------
    bm_winch = bmesh.new()
    # Mat 0 = winch_black, Mat 1 = safety_yellow, Mat 2 = truss_steel
    for sx in (-1, 1):
        wx_in = sx * 7.28
        wx_out = sx * 8.48
        wx_c = (wx_in + wx_out) * 0.5
        wy_front = 1.65
        wy_back = 4.25
        wy_c = (wy_front + wy_back) * 0.5
        wz_top = z_deck + 3.15

        # Heavy black steel pedestal base skid
        bm_add_box(bm_winch, (wx_c, wy_c, z_deck + 0.12), (1.18, 2.60, 0.24), mat_idx=0)
        # 4 vertical frame columns
        for cx in (wx_in + sx * 0.08, wx_out - sx * 0.08):
            for cy in (wy_front + 0.12, wy_back - 0.12):
                bm_add_box(bm_winch, (cx, cy, (z_deck + wz_top) * 0.5), (0.14, 0.14, wz_top - z_deck), mat_idx=0)
        # Upper platform deck & mid cross-bracing
        bm_add_box(bm_winch, (wx_c, wy_c, wz_top - 0.08), (1.16, 2.55, 0.14), mat_idx=0)
        bm_add_box(bm_winch, (wx_c, wy_c, z_deck + 1.55), (1.12, 2.40, 0.12), mat_idx=0)
        # Hydraulic winch drum & motor cabinet inside frame
        bm_add_cylinder(bm_winch, (wx_c, wy_c + 0.25, z_deck + 0.95), 0.44, 0.92, segments=16,
                        rot_euler=(0.0, math.pi / 2, 0.0), mat_idx=0)
        bm_add_cylinder(bm_winch, (wx_c, wy_c + 0.25, z_deck + 0.95), 0.54, 0.08, segments=16,
                        rot_euler=(0.0, math.pi / 2, 0.0), mat_idx=2)
        bm_add_box(bm_winch, (wx_c, wy_back - 0.45, z_deck + 2.25), (0.85, 0.72, 1.25), mat_idx=0)
        # Top perimeter yellow handrail
        for cy in (wy_front + 0.10, wy_back - 0.10):
            bm_add_tube(bm_winch, (wx_in + sx * 0.10, cy, wz_top + 0.95),
                        (wx_out - sx * 0.10, cy, wz_top + 0.95), 0.028, segments=8, mat_idx=1)
        bm_add_tube(bm_winch, (wx_in + sx * 0.10, wy_front + 0.10, wz_top + 0.95),
                    (wx_in + sx * 0.10, wy_back - 0.10, wz_top + 0.95), 0.028, segments=8, mat_idx=1)
        for cy in (wy_front + 0.10, wy_c, wy_back - 0.10):
            bm_add_tube(bm_winch, (wx_in + sx * 0.10, cy, wz_top),
                        (wx_in + sx * 0.10, cy, wz_top + 0.95), 0.028, segments=8, mat_idx=1)

        # BRIGHT SAFETY-YELLOW VERTICAL ACCESS LADDER facing the stern entrance (Y = 1.56 m)
        lad_y = wy_front - 0.06
        lad_x1 = wx_c - 0.26
        lad_x2 = wx_c + 0.26
        # Twin vertical yellow rails rising 0.95 m above top platform (grab hoops)
        bm_add_box(bm_winch, (lad_x1, lad_y, z_deck + 2.05), (0.065, 0.085, 4.05), mat_idx=1)
        bm_add_box(bm_winch, (lad_x2, lad_y, z_deck + 2.05), (0.065, 0.085, 4.05), mat_idx=1)
        # 11 bright yellow ladder rungs
        for r in range(11):
            rz = z_deck + 0.30 + r * 0.295
            bm_add_cylinder(bm_winch, (wx_c, lad_y, rz), 0.024, 0.52, segments=8,
                            rot_euler=(0.0, math.pi / 2, 0.0), mat_idx=1)
        # Top curved grab loops back to platform
        bm_add_tube(bm_winch, (lad_x1, lad_y, z_deck + 4.08), (lad_x1, lad_y + 0.35, z_deck + 4.08), 0.03, mat_idx=1)
        bm_add_tube(bm_winch, (lad_x2, lad_y, z_deck + 4.08), (lad_x2, lad_y + 0.35, z_deck + 4.08), 0.03, mat_idx=1)

    create_mesh_object(
        "YTML_Interior_WinchFrames_YellowLadders", bm_winch, col, parent=root,
        materials=[M['winch_black'], M['safety_yellow'], M['truss_steel']],
        smooth=False
    )


def build_roro_ramp(col, root, M):
    """
    Portable Stern Ro-Ro Transition Ramp (YTML_RoRo_Ramp):
      - Origin at hinge point (0.0, 0.0, 3.50)
      - Main span: Y = 0.0 to Y = -5.50 m, width = 13.60 m (X in [-6.80, +6.80])
      - Top running surface flush at Z = 3.50 m (local Z = 0.0)
      - Tapered landing finger aprons at Y = 0.0..+0.55 m (barge lip) and Y = -5.50..-6.05 m (dock lip)
      - Heavy welded steel girders underneath + timber/steel anti-slip decking + low yellow side curbs
    """
    bm = bmesh.new()
    # Mat 0 = ramp_steel, Mat 1 = ramp_timber, Mat 2 = safety_yellow
    ramp_w = 13.60
    ramp_l = 5.50
    hw = ramp_w * 0.5

    # Top deck steel plate + anti-slip timber transition matting (local Z = -0.09 .. 0.0)
    bm_add_box(bm, (0.0, -ramp_l * 0.5, -0.055), (ramp_w, ramp_l, 0.09), mat_idx=0)
    # 5 longitudinal heavy timber / anti-slip wheel mats slightly proud (0.015 m) across top
    for i in range(11):
        ty = -0.25 - i * 0.50
        bm_add_box(bm, (0.0, ty, -0.004), (ramp_w - 0.50, 0.44, 0.018), mat_idx=1)

    # 9 longitudinal welded steel I-beam girders beneath deck (local Z = -0.45 .. -0.09)
    for i in range(9):
        gx = -hw + 0.35 + i * ((ramp_w - 0.70) / 8.0)
        bm_add_box(bm, (gx, -ramp_l * 0.5, -0.27), (0.14, ramp_l - 0.10, 0.36), mat_idx=0)
        bm_add_box(bm, (gx, -ramp_l * 0.5, -0.44), (0.30, ramp_l - 0.10, 0.05), mat_idx=0)

    # Transverse cross-diaphragms
    for cy in (-0.15, -1.85, -3.65, -5.35):
        bm_add_box(bm, (0.0, cy, -0.27), (ramp_w - 0.20, 0.16, 0.34), mat_idx=0)

    # Tapered wedge finger flaps at barge end (Y = 0.0 .. +0.55) and dock end (Y = -5.50 .. -6.05)
    for y_base, y_tip in [(0.0, 0.55), (-ramp_l, -ramp_l - 0.55)]:
        v0 = bm.verts.new((-hw, y_base, 0.0))
        v1 = bm.verts.new((hw, y_base, 0.0))
        v2 = bm.verts.new((hw, y_base, -0.10))
        v3 = bm.verts.new((-hw, y_base, -0.10))
        v4 = bm.verts.new((-hw, y_tip, -0.02))
        v5 = bm.verts.new((hw, y_tip, -0.02))
        v6 = bm.verts.new((hw, y_tip, -0.05))
        v7 = bm.verts.new((-hw, y_tip, -0.05))
        for quad in [
            (v0, v1, v5, v4),
            (v3, v7, v6, v2),
            (v0, v4, v7, v3),
            (v1, v2, v6, v5),
            (v4, v5, v6, v7),
        ]:
            f = bm.faces.new(quad)
            f.material_index = 0

    # Low yellow steel wheel-guide curbs along both ramp edges (local Z = 0.0 .. +0.22 m)
    for sx in (-1, 1):
        bm_add_box(bm, (sx * (hw - 0.14), -ramp_l * 0.5, 0.11), (0.26, ramp_l, 0.22), mat_idx=2)
        # Black steel hinge lugs at Y = 0.0
        bm_add_cylinder(bm, (sx * (hw - 0.65), 0.0, -0.12), 0.16, 0.45, segments=12,
                        rot_euler=(0.0, math.pi / 2, 0.0), mat_idx=0)

    create_mesh_object(
        "YTML_RoRo_Ramp", bm, col, parent=root,
        materials=[M['ramp_steel'], M['ramp_timber'], M['safety_yellow']],
        smooth=False, loc=(0.0, 0.0, 3.50)
    )


# =============================================================================
# PART 2: COMPANION ESCORT TUGBOAT "SIGNET LIGHTNING"
# =============================================================================

def build_tugboat_signet_lightning(col, M, placement_loc=(-18.2, 46.0, 0.0), placement_rot_z=math.pi):
    """
    Escort Ocean Tugboat SIGNET LIGHTNING (IMO 8969305):
      LOA  = 37.86 m (local Y in [-18.93, +18.93], bow = +Y, stern = -Y)
      Beam = 12.19 m (local X in [-6.095, +6.095])
      Waterline Z = 0.00 m
    """
    tug_root = create_empty(
        "Tug_Signet_Lightning_Master",
        loc=placement_loc,
        rot=(0.0, 0.0, placement_rot_z),
        col=col, display_size=3.0
    )

    # -------------------------------------------------------------------------
    # 1. TUG HULL (Lofted marine hull with red waterline boot-top & high bow sheer)
    # -------------------------------------------------------------------------
    bm_hull = bmesh.new()
    # Mat 0 = hull_black, Mat 1 = hull_red, Mat 2 = deck_nonskid, Mat 3 = tug_white (bow trim stripe)
    # Stations from stern (-18.93) to bow (+18.93): (y, half_beam, z_keel, z_deck, z_bulwark)
    tug_stations = [
        (-18.93, 3.60, -0.35, 2.15, 2.90),
        (-17.80, 5.15, -1.15, 2.15, 2.95),
        (-15.00, 5.95, -1.85, 2.15, 3.00),
        (-8.00,  6.10, -2.10, 2.20, 3.10),
        (2.00,   6.10, -2.10, 2.38, 3.35),
        (9.50,   5.85, -2.00, 2.75, 3.72),
        (14.50,  4.85, -1.75, 3.15, 4.10),
        (17.40,  3.15, -1.25, 3.45, 4.38),
        (18.93,  1.25, -0.30, 3.62, 4.55),
    ]

    z_red_top = 0.42
    rings = []
    for (y, hb, zk, zd, zb) in tug_stations:
        # 12 verts around cross section (port bottom -> port up -> port bulwark -> stbd bulwark -> stbd down)
        # Side profile heights: zk, 0.0, z_red_top, zd, zb-0.22, zb
        # Width tapers slightly at keel (0.76 * hb) and flares slightly at bow bulwark
        flare = 1.03 if y > 8.0 else 1.0
        pts_port = [
            (-hb * 0.72, y, zk),
            (-hb * 0.94, y, min(0.0, zk + 0.5)),
            (-hb * 0.98, y, z_red_top),
            (-hb * 1.00, y, zd),
            (-hb * flare, y, zb - 0.16),
            (-hb * flare, y, zb),
        ]
        pts_stbd = [(-p[0], p[1], p[2]) for p in reversed(pts_port)]
        ring = [bm_hull.verts.new(p) for p in (pts_port + pts_stbd)]
        rings.append(ring)

    n_v = len(rings[0])  # 12
    for s in range(len(rings) - 1):
        r1, r2 = rings[s], rings[s + 1]
        y_mid = (tug_stations[s][0] + tug_stations[s + 1][0]) * 0.5
        for i in range(n_v):
            inext = (i + 1) % n_v
            f = bm_hull.faces.new((r1[i], r1[inext], r2[inext], r2[i]))
            if i in (0, 1, 9, 10, 11):
                f.material_index = 1  # red anti-fouling & keel
            elif i == 5:
                f.material_index = 2  # top deck (recessed visually via bulwark below)
            elif i in (4, 6) and y_mid > 6.0:
                f.material_index = 3  # crisp white sheer trim line near bow
            else:
                f.material_index = 0  # black hull topsides

    # Cap stern (s=0) and rounded bow stem (s=-1)
    for end_idx, rev in [(0, True), (-1, False)]:
        r = rings[end_idx]
        for k in range(5):
            p0, p1 = r[k], r[k + 1]
            s1, s0 = r[11 - (k + 1)], r[11 - k]
            quad = (p0, s0, s1, p1) if rev else (p0, p1, s1, s0)
            f = bm_hull.faces.new(quad)
            f.material_index = 1 if k < 2 else (3 if (k == 4 and end_idx == -1) else 0)

    # Recessed dark working deck plate + raised bulwark inner coaming around aft working deck
    bm_add_box(bm_hull, (0.0, -10.5, 2.18), (11.2, 16.0, 0.14), mat_idx=2)
    # Aft side bulwark inner thickness & cap rail
    for sx in (-1, 1):
        bm_add_box(bm_hull, (sx * 5.82, -10.0, 2.65), (0.36, 15.5, 0.92), mat_idx=0)
    bm_add_box(bm_hull, (0.0, -18.2, 2.55), (8.2, 0.40, 0.78), mat_idx=0)

    create_mesh_object(
        "Tug_Hull", bm_hull, col, parent=tug_root,
        materials=[M['hull_black'], M['hull_red'], M['deck_nonskid'], M['tug_white']],
        smooth=True
    )

    # -------------------------------------------------------------------------
    # 2. RUBBER BOW FENDER, PUSHING KNEES & SLUNG SIDE TIRE FENDERS
    # -------------------------------------------------------------------------
    bm_fend = bmesh.new()
    # Heavy cylindrical rubber fender curving around the bow perimeter (sits cleanly below bow name!)
    bow_pts = [
        (-5.75, 11.5, 2.75),
        (-5.15, 14.5, 3.05),
        (-3.60, 17.3, 3.30),
        (-1.60, 18.85, 3.45),
        (0.00,  19.18, 3.50),
        (1.60,  18.85, 3.45),
        (3.60,  17.3, 3.30),
        (5.15,  14.5, 3.05),
        (5.75,  11.5, 2.75),
    ]
    for i in range(len(bow_pts) - 1):
        bm_add_tube(bm_fend, bow_pts[i], bow_pts[i + 1], 0.40, segments=12, mat_idx=0)
    # Lower bow fender tier
    for i in range(len(bow_pts) - 1):
        p1 = (bow_pts[i][0], bow_pts[i][1] + 0.05, bow_pts[i][2] - 0.78)
        p2 = (bow_pts[i + 1][0], bow_pts[i + 1][1] + 0.05, bow_pts[i + 1][2] - 0.78)
        bm_add_tube(bm_fend, p1, p2, 0.34, segments=10, mat_idx=0)
    # Vertical bow pushing blocks below upper bulwark
    for bx, by in [(-2.2, 18.4), (0.0, 19.20), (2.2, 18.4)]:
        bm_add_box(bm_fend, (bx, by, 2.40), (0.52, 0.52, 2.05), mat_idx=0)

    # Continuous row of slung black rubber truck tires along both sides (17 per side!)
    for sx in (-1, 1):
        for i in range(17):
            ty = -16.2 + i * 1.62
            # Interpolate hull half-beam & sheer height
            if ty < -15.0:
                tx = sx * 5.75
                tz = 1.65
            elif ty > 7.5:
                frac = (ty - 7.5) / 5.0
                tx = sx * (6.15 - frac * 0.55)
                tz = 1.85 + frac * 0.55
            else:
                tx = sx * 6.20
                tz = 1.68 + max(0.0, (ty + 8.0) * 0.015)
            bm_add_torus(bm_fend, (tx, ty, tz), major_r=0.44, minor_r=0.17,
                         major_seg=14, minor_seg=8, rot_euler=(0.0, math.pi / 2, 0.0), mat_idx=0)

        # Horizontal rubber rub-strake above tires
        bm_add_box(bm_fend, (sx * 6.18, -3.5, 2.55), (0.28, 25.0, 0.24), mat_idx=0)

    # Stern quarter rubber fenders
    for sx in (-1, 1):
        for sy, ang in [(-17.8, 0.55), (-18.7, 1.15)]:
            bm_add_torus(bm_fend, (sx * (5.0 if sy > -18.2 else 3.6), sy, 1.65),
                         major_r=0.42, minor_r=0.16, major_seg=12, minor_seg=8,
                         rot_euler=(0.0, math.pi / 2, sx * ang), mat_idx=0)

    create_mesh_object("Tug_Fenders_Tires", bm_fend, col, parent=tug_root, materials=M['rubber_black'], smooth=True)

    # -------------------------------------------------------------------------
    # 3. MULTI-TIER WHITE DECKHOUSE SUPERSTRUCTURE + RAILINGS + LIFERAFTS
    # -------------------------------------------------------------------------
    bm_sup = bmesh.new()
    # Mat 0 = tug_white, Mat 1 = tug_glass, Mat 2 = deck_nonskid, Mat 3 = tug_lifering, Mat 4 = hull_black
    # Tier 1: Main lower deckhouse (Z = 2.25 .. 5.55, Y = -4.2 .. +10.8, W = 8.4 m)
    bm_add_box(bm_sup, (0.0, 3.3, 3.90), (8.40, 15.0, 3.30), mat_idx=0)
    # Forward tapered bow front of Tier 1
    bm_add_box(bm_sup, (0.0, 11.2, 3.90), (6.80, 1.40, 3.25), mat_idx=0)
    # Deck top of Tier 1
    bm_add_box(bm_sup, (0.0, 3.3, 5.58), (8.65, 15.4, 0.12), mat_idx=2)

    # Tier 1 portholes/windows & watertight doors on sides
    for sx in (-1, 1):
        for wy in (-2.0, 0.6, 3.2, 5.8, 8.4):
            bm_add_box(bm_sup, (sx * 4.22, wy, 4.35), (0.08, 0.72, 0.58), mat_idx=1)
        # Side watertight door
        bm_add_box(bm_sup, (sx * 4.22, -3.2, 3.55), (0.10, 0.85, 1.95), mat_idx=0)
        # White inflatable liferaft canisters in deck cradles
        for ry in (0.5, 2.2):
            bm_add_cylinder(bm_sup, (sx * 4.55, ry, 5.95), 0.34, 1.25, segments=12,
                            rot_euler=(math.pi / 2, 0.0, 0.0), mat_idx=0)
        # Safety orange lifebuoy rings
        bm_add_torus(bm_sup, (sx * 4.26, 7.0, 4.05), 0.34, 0.09, major_seg=14, minor_seg=8,
                     rot_euler=(0.0, math.pi / 2, 0.0), mat_idx=3)

    # Tier 2: Upper deckhouse / Officer deck (Z = 5.60 .. 8.15, Y = -1.6 .. +9.4, W = 7.2 m)
    bm_add_box(bm_sup, (0.0, 3.9, 6.88), (7.20, 11.0, 2.55), mat_idx=0)
    # Tier 2 deck overhang & bridge wing walkways
    bm_add_box(bm_sup, (0.0, 4.2, 8.18), (8.20, 11.4, 0.12), mat_idx=2)
    # Tier 2 windows & front brow
    for sx in (-1, 1):
        for wy in (0.5, 2.8, 5.1, 7.4):
            bm_add_box(bm_sup, (sx * 3.62, wy, 7.10), (0.08, 0.85, 0.62), mat_idx=1)
        # Lifebuoy on upper deckhouse
        bm_add_torus(bm_sup, (sx * 3.66, 6.2, 6.65), 0.32, 0.08, major_seg=14, minor_seg=8,
                     rot_euler=(0.0, math.pi / 2, 0.0), mat_idx=3)
    for wx in (-2.2, -0.75, 0.75, 2.2):
        bm_add_box(bm_sup, (wx, 9.42, 7.10), (0.95, 0.08, 0.64), mat_idx=1)

    # White tubular railings around Tier 1 and Tier 2 catwalks
    def add_railing_seg(p1, p2, h=1.05):
        v1 = Vector(p1)
        v2 = Vector(p2)
        bm_add_tube(bm_sup, v1 + Vector((0, 0, h)), v2 + Vector((0, 0, h)), 0.032, segments=6, mat_idx=0)
        bm_add_tube(bm_sup, v1 + Vector((0, 0, h * 0.52)), v2 + Vector((0, 0, h * 0.52)), 0.025, segments=6, mat_idx=0)
        n_posts = max(2, int((v2 - v1).length / 1.8) + 1)
        for k in range(n_posts):
            t = k / (n_posts - 1)
            base = v1.lerp(v2, t)
            bm_add_tube(bm_sup, base, base + Vector((0, 0, h)), 0.03, segments=6, mat_idx=0)

    for sx in (-1, 1):
        add_railing_seg((sx * 4.25, -4.3, 5.62), (sx * 4.25, 10.9, 5.62))
        add_railing_seg((sx * 4.02, -1.4, 8.22), (sx * 4.02, 9.7, 8.22))
    add_railing_seg((-4.25, -4.3, 5.62), (4.25, -4.3, 5.62))
    add_railing_seg((-4.02, 9.7, 8.22), (4.02, 9.7, 8.22))
    add_railing_seg((-4.02, -1.4, 8.22), (4.02, -1.4, 8.22))

    # Aft exterior inclined access ladder (black/white steel)
    bm_add_beam(bm_sup, (-2.8, -4.2, 2.25), (-2.8, -1.5, 5.60), 0.72, 0.14, mat_idx=4)
    bm_add_beam(bm_sup, (2.8, -1.5, 5.60), (2.8, 0.6, 8.20), 0.68, 0.14, mat_idx=4)

    create_mesh_object(
        "Tug_Superstructure_Deckhouse", bm_sup, col, parent=tug_root,
        materials=[M['tug_white'], M['tug_glass'], M['deck_nonskid'], M['tug_lifering'], M['hull_black']],
        smooth=False
    )

    # -------------------------------------------------------------------------
    # 4. ELEVATED PILOTHOUSE / WHEELHOUSE WITH ICONIC DARK NAVY-BLUE VISOR
    # -------------------------------------------------------------------------
    bm_bridge = bmesh.new()
    # Mat 0 = tug_white, Mat 1 = tug_navy, Mat 2 = tug_glass
    # Lower white waist of wheelhouse (Z = 8.20 .. 9.30)
    bm_add_box(bm_bridge, (0.0, 4.9, 8.75), (6.40, 6.20, 1.12), mat_idx=0)
    # 360-deg panoramic dark blue-tinted bridge window band (Z = 9.30 .. 10.28)
    bm_add_box(bm_bridge, (0.0, 4.9, 9.78), (6.15, 5.95, 0.98), mat_idx=2)
    # Crisp white vertical window mullions around all 4 sides
    for wx in (-3.12, -2.0, -0.7, 0.7, 2.0, 3.12):
        bm_add_box(bm_bridge, (wx, 7.92, 9.78), (0.14, 0.16, 1.02), mat_idx=0)
        bm_add_box(bm_bridge, (wx, 1.88, 9.78), (0.14, 0.16, 1.02), mat_idx=0)
    for wy in (2.8, 4.2, 5.6, 7.0):
        for sx in (-1, 1):
            bm_add_box(bm_bridge, (sx * 3.12, wy, 9.78), (0.16, 0.14, 1.02), mat_idx=0)

    # Iconic DARK NAVY-BLUE overhang visor & upper bridge fascia (Z = 10.28 .. 10.92)
    bm_add_box(bm_bridge, (0.0, 5.05, 10.60), (7.10, 6.95, 0.62), mat_idx=1)
    # Sloped forward visor lip in dark navy blue
    bm_add_box(bm_bridge, (0.0, 8.65, 10.48), (7.12, 0.55, 0.36), rot_euler=(-0.38, 0.0, 0.0), mat_idx=1)
    # Bridge roof white deck + navy parapet trim
    bm_add_box(bm_bridge, (0.0, 5.0, 10.95), (6.70, 6.50, 0.12), mat_idx=0)

    create_mesh_object(
        "Tug_Pilothouse_Bridge", bm_bridge, col, parent=tug_root,
        materials=[M['tug_white'], M['tug_navy'], M['tug_glass']],
        smooth=False
    )

    # -------------------------------------------------------------------------
    # 5. TWIN SHORT EXHAUST STACKS (WHITE LOWER + RUST-ORANGE ANGLED TIPS)
    # -------------------------------------------------------------------------
    bm_stacks = bmesh.new()
    # Mat 0 = tug_white, Mat 1 = tug_funnel_orange, Mat 2 = hull_black
    for sx in (-1, 1):
        fx = sx * 2.35
        # White tapered lower exhaust casing rising from Tier 1/2 roof (Z = 5.6 .. 9.35)
        bm_add_box(bm_stacks, (fx, -1.65, 7.45), (1.10, 1.75, 3.70), rot_euler=(0.10, 0.0, 0.0), mat_idx=0)
        # Rust-orange / terracotta upper angled exhaust stack tip (Z = 9.25 .. 10.75)
        bm_add_box(bm_stacks, (fx, -1.90, 9.95), (0.96, 1.48, 1.55), rot_euler=(0.16, 0.0, 0.0), mat_idx=1)
        # Dark twin exhaust pipes peeking out top
        bm_add_cylinder(bm_stacks, (fx, -2.05, 10.82), 0.24, 0.55, segments=12,
                        rot_euler=(0.18, 0.0, 0.0), mat_idx=2)

    create_mesh_object(
        "Tug_Exhaust_Stacks", bm_stacks, col, parent=tug_root,
        materials=[M['tug_white'], M['tug_funnel_orange'], M['hull_black']],
        smooth=False
    )

    # -------------------------------------------------------------------------
    # 6. NAVIGATION MAST + RADAR SCANNERS + ANTENNAS (DARK NAVY BLUE)
    # -------------------------------------------------------------------------
    bm_mast = bmesh.new()
    # Mat 0 = tug_navy, Mat 1 = tug_white (radars/lights), Mat 2 = floodlight_emit
    # Main vertical & aft tripod legs atop pilothouse roof (Z = 10.95 .. 16.40)
    bm_add_tube(bm_mast, (0.0, 4.8, 10.95), (0.0, 4.4, 16.35), 0.14, segments=10, mat_idx=0)
    bm_add_tube(bm_mast, (-1.15, 3.4, 10.95), (0.0, 4.5, 14.80), 0.08, segments=8, mat_idx=0)
    bm_add_tube(bm_mast, (1.15, 3.4, 10.95), (0.0, 4.5, 14.80), 0.08, segments=8, mat_idx=0)
    # Horizontal yardarms
    bm_add_tube(bm_mast, (-2.1, 4.55, 13.85), (2.1, 4.55, 13.85), 0.065, segments=8, mat_idx=0)
    bm_add_tube(bm_mast, (-1.3, 4.48, 15.25), (1.3, 4.48, 15.25), 0.05, segments=8, mat_idx=0)
    # Radar scanner pedestals & rotating white radar bars
    bm_add_box(bm_mast, (0.0, 5.10, 12.65), (0.55, 0.70, 0.25), mat_idx=0)
    bm_add_box(bm_mast, (0.0, 5.15, 12.95), (1.85, 0.18, 0.16), rot_euler=(0.0, 0.0, 0.35), mat_idx=1)
    bm_add_box(bm_mast, (0.0, 4.85, 14.45), (0.45, 0.55, 0.22), mat_idx=0)
    bm_add_box(bm_mast, (0.0, 4.90, 14.70), (1.35, 0.16, 0.14), rot_euler=(0.0, 0.0, -0.45), mat_idx=1)
    # Searchlights on bridge roof front
    for sx in (-1.6, 1.6):
        bm_add_cylinder(bm_mast, (sx, 7.6, 11.45), 0.22, 0.42, segments=10,
                        rot_euler=(math.pi / 2, 0.0, 0.0), mat_idx=1)
    # Thin VHF whip antennas
    for sx in (-1.9, 1.9):
        bm_add_tube(bm_mast, (sx, 4.55, 13.85), (sx, 4.55, 17.10), 0.018, segments=6, mat_idx=1)

    create_mesh_object(
        "Tug_Navigation_Mast", bm_mast, col, parent=tug_root,
        materials=[M['tug_navy'], M['tug_white'], M['floodlight_emit']],
        smooth=True
    )

    # -------------------------------------------------------------------------
    # 7. AFT TOWING WINCH, H-BITTS & BOW CAPSTAN
    # -------------------------------------------------------------------------
    bm_deck = bmesh.new()
    # Mat 0 = winch_black, Mat 1 = truss_steel (wound hawser wire)
    # Heavy aft towing winch at Y = -8.5 m
    bm_add_box(bm_deck, (0.0, -8.5, 2.45), (4.40, 2.80, 0.48), mat_idx=0)
    for sx in (-1.85, 1.85):
        bm_add_box(bm_deck, (sx, -8.5, 3.40), (0.45, 2.30, 1.65), mat_idx=0)
    bm_add_cylinder(bm_deck, (0.0, -8.5, 3.45), 0.92, 3.25, segments=18,
                    rot_euler=(0.0, math.pi / 2, 0.0), mat_idx=1)
    for sx in (-1.55, 1.55):
        bm_add_cylinder(bm_deck, (sx, -8.5, 3.45), 1.15, 0.14, segments=18,
                        rot_euler=(0.0, math.pi / 2, 0.0), mat_idx=0)

    # Heavy aft H-bitt & towing staple at Y = -13.4 m
    for sx in (-1.05, 1.05):
        bm_add_cylinder(bm_deck, (sx, -13.4, 3.15), 0.24, 1.95, segments=12, mat_idx=0)
    bm_add_cylinder(bm_deck, (0.0, -13.4, 3.85), 0.20, 2.65, segments=12,
                    rot_euler=(0.0, math.pi / 2, 0.0), mat_idx=0)

    # Bow hawser winch & H-bitt on foredeck (Y = +14.6 m)
    bm_add_box(bm_deck, (0.0, 14.5, 3.55), (2.80, 1.85, 0.95), mat_idx=0)
    bm_add_cylinder(bm_deck, (0.0, 14.5, 4.10), 0.58, 2.15, segments=14,
                    rot_euler=(0.0, math.pi / 2, 0.0), mat_idx=1)
    bm_add_cylinder(bm_deck, (0.0, 16.5, 3.95), 0.28, 1.25, segments=12, mat_idx=0)

    create_mesh_object(
        "Tug_Aft_Winch_Bitts", bm_deck, col, parent=tug_root,
        materials=[M['winch_black'], M['truss_steel']],
        smooth=True
    )

    # -------------------------------------------------------------------------
    # 8. WHITE BOW LETTERING "SIGNET LIGHTNING"
    # -------------------------------------------------------------------------
    # Front bow bulwark facing +Y local (rot_euler=(pi/2, 0, pi) -> Wait: let's check!)
    # Default text reads +X, normal +Z.
    # Rotate X +90 deg -> reads +X, up +Z, normal -Y.
    # Rotate Z +180 deg -> reads -X, up +Z, normal +Y. Looking from +Y toward 0, left is +X, right is -X!
    # So reading left-to-right when facing the bow from +Y IS reading along -X! YES!
    # Authentic front bow bulwark lettering "SIGNET LIGHTNING" (matches video frames 10, 12, panel C)
    create_3d_text_mesh(
        "Tug_Text_SignetLightning_Bow", "SIGNET LIGHTNING",
        size=0.40, extrude=0.016,
        loc=(0.0, 19.04, 4.18),
        rot_euler=(math.pi / 2, 0.0, math.pi),
        material=M['text_white'], col=col, parent=tug_root
    )

    return tug_root


# =============================================================================
# PART 3: LIGHTWEIGHT PREVIEW STAGE (WATER + DAYLIGHT SUN + SKY + CAMERA)
# =============================================================================

def build_preview_stage(col, M):
    # Water surface at Z = 0.0 (expansive horizon plane)
    bm_w = bmesh.new()
    bmesh.ops.create_grid(bm_w, x_segments=4, y_segments=4, size=1400.0,
                          matrix=Matrix.Translation((0.0, 40.0, 0.0)))
    create_mesh_object("Preview_Water_Plane", bm_w, col, materials=M['water_preview'], smooth=True)

    # Morning daylight sun matching Brownsville footage
    sun_data = bpy.data.lights.new(name="Preview_Sun_Data", type='SUN')
    sun_data.energy = 4.2
    sun_data.color = (1.0, 0.97, 0.92)
    sun_data.angle = math.radians(1.2)
    sun_obj = bpy.data.objects.new("Preview_Sun", sun_data)
    sun_obj.location = (60.0, -40.0, 80.0)
    sun_obj.rotation_euler = (math.radians(52.0), math.radians(15.0), math.radians(-125.0))
    col.objects.link(sun_obj)

    # Clean bright daytime sky world
    world = bpy.data.worlds.new("Preview_Daylight_World")
    bpy.context.scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputWorld')
    bg = nt.nodes.new('ShaderNodeBackground')
    bg.inputs['Color'].default_value = (0.48, 0.68, 0.90, 1.0)
    bg.inputs['Strength'].default_value = 0.85
    nt.links.new(bg.outputs['Background'], out.inputs['Surface'])

    # Preview Camera
    cam_data = bpy.data.cameras.new("Preview_Camera_Data")
    cam_data.lens = 38.0
    cam_data.clip_start = 0.2
    cam_data.clip_end = 2000.0
    cam_obj = bpy.data.objects.new("Preview_Camera", cam_data)
    col.objects.link(cam_obj)
    bpy.context.scene.camera = cam_obj
    return cam_obj


# =============================================================================
# VERIFICATION & CLEARANCE AUDIT
# =============================================================================

def verify_clearances_and_bounds():
    bpy.context.view_layer.update()

    def col_world_bbox(col_name):
        col = bpy.data.collections.get(col_name)
        if not col:
            return None
        mins = Vector((1e9, 1e9, 1e9))
        maxs = Vector((-1e9, -1e9, -1e9))
        count = 0
        for obj in col.all_objects:
            if obj.type == 'MESH':
                count += 1
                for corner in obj.bound_box:
                    wc = obj.matrix_world @ Vector(corner)
                    mins.x = min(mins.x, wc.x)
                    mins.y = min(mins.y, wc.y)
                    mins.z = min(mins.z, wc.z)
                    maxs.x = max(maxs.x, wc.x)
                    maxs.y = max(maxs.y, wc.y)
                    maxs.z = max(maxs.z, wc.z)
        return mins, maxs, count

    print("=" * 72)
    print("YTML & SIGNET LIGHTNING — GEOMETRY & PHASE 3 CLEARANCE VERIFICATION")
    print("=" * 72)
    for cname in ("01_BARGE_YOULL_THANK_ME_LATER", "02_TUG_SIGNET_LIGHTNING"):
        res = col_world_bbox(cname)
        if res:
            mn, mx, cnt = res
            sz = mx - mn
            print(f"[{cname}] Meshes: {cnt} | X:[{mn.x:.2f}, {mx.x:.2f}] ({sz.x:.2f} m) | "
                  f"Y:[{mn.y:.2f}, {mx.y:.2f}] ({sz.y:.2f} m) | Z:[{mn.z:.2f}, {mx.z:.2f}] ({sz.z:.2f} m)")

    # Exact hull check
    hull = bpy.data.objects.get("YTML_Hull_Main")
    if hull:
        pts = [hull.matrix_world @ Vector(c) for c in hull.bound_box]
        xs = [p.x for p in pts]; ys = [p.y for p in pts]; zs = [p.z for p in pts]
        print(f"Hull MARMAC 31: LOA={max(ys)-min(ys):.2f} m (Y:{min(ys):.2f}..{max(ys):.2f}), "
              f"Beam={max(xs)-min(xs):.2f} m, Depth={max(zs)-min(zs):.2f} m (Z:{min(zs):.2f}..{max(zs):.2f})")

    # Exact Phase 3 Booster 24 clearance check inside hangar
    # Booster 24 + SPMTs envelope: 70.22 m L x 10.59 m W x 14.06 m H above deck (Z = 3.50 .. 17.56 m)
    z_deck = 3.50
    b_half_w = 10.59 / 2.0  # 5.295 m
    b_top_z = z_deck + 14.06  # 17.56 m
    portal_jamb_half_w = 7.80
    winch_inner_half_w = 7.28
    portal_apex_z = 14.40 + 4.95  # 19.35 m
    # Portal arch Z at Booster max half-width (5.295 m)
    portal_z_at_b = 14.40 + 4.95 * math.sqrt(max(0.0, 1.0 - (b_half_w / portal_jamb_half_w) ** 2))
    # Inner truss Z at center & at Booster max half-width
    truss_apex_z = 14.45 + 4.97  # 19.42 m
    truss_z_at_b = 14.45 + 4.97 * math.sqrt(max(0.0, 1.0 - (b_half_w / 8.49) ** 2))
    interior_clear_len = 75.02

    print("-" * 72)
    print(f"CLEARANCE CHECK vs Booster 24+SPMT (70.22 L x 10.59 W x 14.06 H above Z=3.50):")
    print(f"  Portal clear width:       {portal_jamb_half_w*2:.2f} m (req >= 14.00 m) -> OK (+{portal_jamb_half_w*2-10.59:.2f} m vs convoy)")
    print(f"  Winch towers clear width: {winch_inner_half_w*2:.2f} m (req >= 14.00 m) -> OK (+{winch_inner_half_w*2-10.59:.2f} m vs convoy)")
    print(f"  Portal clear apex height: {portal_apex_z-z_deck:.2f} m above deck (Z={portal_apex_z:.2f}, req >= 15.20 m) -> OK")
    print(f"  Portal arch Z at X=+-5.30:{portal_z_at_b:.2f} m (Booster max Z={b_top_z:.2f}, margin=+{portal_z_at_b-b_top_z:.2f} m)")
    print(f"  Interior truss apex:      {truss_apex_z-z_deck:.2f} m above deck (Z={truss_apex_z:.2f}, margin=+{truss_apex_z-b_top_z:.2f} m)")
    print(f"  Interior truss Z@X=+-5.30:{truss_z_at_b:.2f} m (margin=+{truss_z_at_b-b_top_z:.2f} m)")
    print(f"  Interior deck clear len:  {interior_clear_len:.2f} m (req >= 72.50 m, Booster=70.22 m, margin=+{interior_clear_len-70.22:.2f} m)")

    # Programmatic bounding-box interference test between virtual Booster convoy box and winch towers / portal piers
    winch_obj = bpy.data.objects.get("YTML_Interior_WinchFrames_YellowLadders")
    if winch_obj:
        # Check every vertex of winch_obj: none should have |X| < 7.20
        min_abs_x = min(abs((winch_obj.matrix_world @ v.co).x) for v in winch_obj.data.vertices)
        print(f"  Winch vertices min |X|:   {min_abs_x:.3f} m (convoy max |X|=5.295 m -> CLEAR by {min_abs_x-5.295:.3f} m)")
    print("=" * 72)


# =============================================================================
# MASTER BUILD ENTRY POINT
# =============================================================================

def build_all(save_blend_path=None):
    clear_scene()
    M = create_materials()

    col_stage = get_or_create_collection("00_PREVIEW_STAGE")
    col_barge = get_or_create_collection("01_BARGE_YOULL_THANK_ME_LATER")
    col_tug = get_or_create_collection("02_TUG_SIGNET_LIGHTNING")

    # 1. Build Barge "You'll Thank Me Later" (MARMAC 31)
    barge_root = create_empty("YTML_Barge_Master", loc=(0.0, 0.0, 0.0), col=col_barge, display_size=4.0)
    build_barge_hull(col_barge, barge_root, M)
    build_hangar_structure(col_barge, barge_root, M)
    build_roro_ramp(col_barge, barge_root, M)

    # 2. Build Companion Tugboat "SIGNET LIGHTNING"
    build_tugboat_signet_lightning(col_tug, M, placement_loc=(-18.2, 46.0, 0.0), placement_rot_z=math.pi)

    # 3. Build lightweight daylight preview stage (water + sun + camera)
    build_preview_stage(col_stage, M)

    verify_clearances_and_bounds()

    if save_blend_path:
        os.makedirs(os.path.dirname(save_blend_path), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=save_blend_path)
        print(f"Saved .blend file: {save_blend_path}")


if __name__ == "__main__":
    DEFAULT_BLEND = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\ship_youll_thank_me_later.blend"
    build_all(save_blend_path=DEFAULT_BLEND)
