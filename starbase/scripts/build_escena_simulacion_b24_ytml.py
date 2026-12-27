#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_escena_simulacion_b24_ytml.py

Ensambla la escena completa del Puerto de Brownsville (Cargo Dock 10) recreando el
vídeo aéreo real de la carga de Super Heavy Booster 24 en la barcaza SpaceX
"You'll Thank Me Later" (MARMAC 31) asistida por el remolcador SIGNET LIGHTNING,
anima la secuencia física completa de embarque Ro-Ro (240 frames @ 24 fps),
verifica numéricamente cero colisiones y cero flotación, guarda el archivo .blend
y captura 8 vistas OpenGL Viewport Material Preview (1920x1080, sin render Cycles).

Ejecución dentro de Blender 5.1.2 (o vía MCP):
  exec(open(r"D:\\YoutubeElProximoFrameworkEnElEspacio\\Noticias\\SpaceX\\Soporte\\SimuladorStarship\\Blender\\starbase\\scripts\\build_escena_simulacion_b24_ytml.py", encoding="utf-8").read())
"""

import math
import os
import random
import sys
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
import env_photoreal_kit as epk

# ==============================================================================
# 0. RUTAS DEL WORKSPACE
# ==============================================================================
BLENDER_ROOT = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender"
STARBASE_DIR = os.path.join(BLENDER_ROOT, "starbase")
BROWNSVILLE_DIR = os.path.join(BLENDER_ROOT, "brownsville")
BLEND_SHIP = os.path.join(STARBASE_DIR, "ship_youll_thank_me_later.blend")
BLEND_BOOSTER = os.path.join(STARBASE_DIR, "superheavy_v3_bare_lift.blend")
BLEND_SPMT = os.path.join(STARBASE_DIR, "gigabay_animacion_booster_rollout.blend")

OUT_BLEND = os.path.join(BROWNSVILLE_DIR, "escena_puerto_brownsville_b24_ytml.blend")
OUT_CAPTURES_DIR = (
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship"
    r"\referencias\referencias_youll_thank_me_later\capturas_blender\simulacion"
)

DOCK_Z = 3.50          # Cota superior del hormigón de Cargo Dock 10 y cubierta barcaza
QUAY_Y = -3.80         # Borde del cantil de hormigón frente a la popa de la barcaza (Y = 0.0)
RAMP_LIP_Y = -5.50     # Punto de apoyo principal del labio trasero de YTML_RoRo_Ramp sobre muelle


# ==============================================================================
# 1. LIMPIEZA SEGURA DE ESCENA (SIN RESETEAR ADDONS / MCP)
# ==============================================================================
def clear_scene_clean():
    scene = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
    for datablock_coll in (
        bpy.data.meshes,
        bpy.data.materials,
        bpy.data.cameras,
        bpy.data.lights,
        bpy.data.curves,
        bpy.data.actions,
        bpy.data.worlds,
    ):
        for item in list(datablock_coll):
            if item.users == 0:
                datablock_coll.remove(item)

    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0
    scene.render.fps = 24
    scene.frame_start = 1
    scene.frame_end = 240
    scene.frame_set(1)


def get_or_create_collection(name, parent=None):
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        if parent is None:
            bpy.context.scene.collection.children.link(col)
        else:
            parent.children.link(col)
    return col


def append_collection(filepath, col_name):
    assert os.path.exists(filepath), f"Archivo no encontrado: {filepath}"
    candidates = [col_name] if isinstance(col_name, str) else list(col_name)
    with bpy.data.libraries.load(filepath, link=False) as (df, dt):
        chosen = next((c for c in candidates if c in df.collections), None)
        assert chosen is not None, f"Ninguna colección {candidates} existe en {filepath} (disponibles: {list(df.collections)})"
        dt.collections = [chosen]
    col = dt.collections[0]
    bpy.context.scene.collection.children.link(col)
    return col


# ==============================================================================
# 2. UTILIDADES DE MATERIALES PBR Y BMESH (BLENDER 5.1.2)
# ==============================================================================
def srgb_to_lin(hex_str):
    h = hex_str.lstrip("#")
    vals = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in vals)


def make_mat(
    name,
    hex_color,
    metallic=0.0,
    roughness=0.55,
    specular=0.5,
    coat=0.0,
    emit_hex=None,
    emit_strength=0.0,
):
    m = bpy.data.materials.get(name)
    if m is None:
        m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    rgb = srgb_to_lin(hex_color)
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Metallic"].default_value = float(metallic)
    bsdf.inputs["Roughness"].default_value = float(roughness)
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = float(specular)
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = float(coat)
    if emit_hex and emit_strength > 0.0:
        ergb = srgb_to_lin(emit_hex)
        bsdf.inputs["Emission Color"].default_value = (*ergb, 1.0)
        bsdf.inputs["Emission Strength"].default_value = float(emit_strength)
    m.diffuse_color = (*rgb, 1.0)
    return m


def make_water_mat():
    m = bpy.data.materials.new("PB_Harbor_Water")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")

    # Multi-scale harbor wind ripples
    noise_big = nt.nodes.new("ShaderNodeTexNoise")
    noise_big.inputs["Scale"].default_value = 0.22
    noise_big.inputs["Detail"].default_value = 6.0
    noise_big.inputs["Roughness"].default_value = 0.55

    noise_fine = nt.nodes.new("ShaderNodeTexNoise")
    noise_fine.inputs["Scale"].default_value = 1.65
    noise_fine.inputs["Detail"].default_value = 8.0
    noise_fine.inputs["Roughness"].default_value = 0.62

    mix_n = nt.nodes.new("ShaderNodeMix")
    mix_n.data_type = 'FLOAT'
    mix_n.inputs["Factor"].default_value = 0.45

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.14
    bump.inputs["Distance"].default_value = 0.08

    # Subtle color variation (Gulf coastal teal-blue matching video frames #01-#26)
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.28
    ramp.color_ramp.elements[0].color = (*srgb_to_lin("#134B5E"), 1.0)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (*srgb_to_lin("#26758C"), 1.0)

    nt.links.new(tex_coord.outputs["Object"], noise_big.inputs["Vector"])
    nt.links.new(tex_coord.outputs["Object"], noise_fine.inputs["Vector"])
    nt.links.new(noise_big.outputs["Fac"], mix_n.inputs[2])
    nt.links.new(noise_fine.outputs["Fac"], mix_n.inputs[3])
    nt.links.new(noise_big.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(mix_n.outputs[0], bump.inputs["Height"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Metallic"].default_value = 0.05
    bsdf.inputs["Roughness"].default_value = 0.14
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.85
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.35
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    m.diffuse_color = (*srgb_to_lin("#1D6075"), 1.0)
    return m


def make_concrete_apron_mat():
    m = bpy.data.materials.new("PB_Concrete_Apron")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tc = nt.nodes.new("ShaderNodeTexCoord")

    # Large-scale weathering patches
    noise1 = nt.nodes.new("ShaderNodeTexNoise")
    noise1.inputs["Scale"].default_value = 0.035
    noise1.inputs["Detail"].default_value = 7.0
    noise1.inputs["Roughness"].default_value = 0.62

    # Fine aggregate grain
    noise2 = nt.nodes.new("ShaderNodeTexNoise")
    noise2.inputs["Scale"].default_value = 0.8
    noise2.inputs["Detail"].default_value = 5.0

    # Expansion joint grid (subtle weathered concrete slabs ~8m x 8m)
    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.offset = 0.0
    brick.inputs["Scale"].default_value = 0.11
    brick.inputs["Mortar Size"].default_value = 0.004
    brick.inputs["Mortar Smooth"].default_value = 0.35
    brick.inputs["Color1"].default_value = (*srgb_to_lin("#A2A3A5"), 1.0)
    brick.inputs["Color2"].default_value = (*srgb_to_lin("#9A9C9E"), 1.0)
    brick.inputs["Mortar"].default_value = (*srgb_to_lin("#828487"), 1.0)

    ramp_w = nt.nodes.new("ShaderNodeValToRGB")
    ramp_w.color_ramp.elements[0].position = 0.25
    ramp_w.color_ramp.elements[0].color = (*srgb_to_lin("#8B8D90"), 1.0)
    ramp_w.color_ramp.elements[1].position = 0.78
    ramp_w.color_ramp.elements[1].color = (*srgb_to_lin("#B0B1B3"), 1.0)

    mix_c = nt.nodes.new("ShaderNodeMix")
    mix_c.data_type = 'RGBA'
    mix_c.blend_type = 'MULTIPLY'
    mix_c.inputs["Factor"].default_value = 0.35

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.06
    bump.inputs["Distance"].default_value = 0.02

    nt.links.new(tc.outputs["Object"], noise1.inputs["Vector"])
    nt.links.new(tc.outputs["Object"], noise2.inputs["Vector"])
    nt.links.new(tc.outputs["Object"], brick.inputs["Vector"])
    nt.links.new(noise1.outputs["Fac"], ramp_w.inputs["Fac"])
    nt.links.new(brick.outputs["Color"], mix_c.inputs[6])
    nt.links.new(ramp_w.outputs["Color"], mix_c.inputs[7])
    nt.links.new(mix_c.outputs[2], bsdf.inputs["Base Color"])
    nt.links.new(noise2.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Roughness"].default_value = 0.84
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.25
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    m.diffuse_color = (*srgb_to_lin("#96989A"), 1.0)
    return m


class MeshBuilder:
    """Constructor BMesh multimaterial limpio y ligero."""

    def __init__(self, base_mat):
        self.bm = bmesh.new()
        self.mats = [base_mat]

    def _idx(self, mat):
        if mat not in self.mats:
            self.mats.append(mat)
        return self.mats.index(mat)

    def _tag(self, verts, mat, smooth=False):
        idx = self._idx(mat)
        vset = set(verts)
        for f in {f for v in vset for f in v.link_faces}:
            if all(v in vset for v in f.verts):
                f.material_index = idx
                f.smooth = smooth

    def box(self, x0, x1, y0, y1, z0, z1, mat):
        x0, x1 = min(x0, x1), max(x0, x1)
        y0, y1 = min(y0, y1), max(y0, y1)
        z0, z1 = min(z0, z1), max(z0, z1)
        if x1 - x0 < 1e-4 or y1 - y0 < 1e-4 or z1 - z0 < 1e-4:
            return
        m = Matrix.Translation(((x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5)) @ Matrix.Diagonal(
            (x1 - x0, y1 - y0, z1 - z0, 1.0)
        )
        ret = bmesh.ops.create_cube(self.bm, size=1.0, matrix=m)
        self._tag(ret["verts"], mat)

    def boxc(self, center, size, mat, rot_euler=(0.0, 0.0, 0.0)):
        m = (
            Matrix.Translation(Vector(center))
            @ Euler(rot_euler, 'XYZ').to_matrix().to_4x4()
            @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
        )
        ret = bmesh.ops.create_cube(self.bm, size=1.0, matrix=m)
        self._tag(ret["verts"], mat)

    def prism_xy(self, pts_xy, z0, z1, mat):
        """Extruye un polígono 2D CCW desde z0 hasta z1."""
        vs_bot = [self.bm.verts.new((x, y, z0)) for (x, y) in pts_xy]
        vs_top = [self.bm.verts.new((x, y, z1)) for (x, y) in pts_xy]
        idx = self._idx(mat)
        n = len(pts_xy)
        try:
            f_bot = self.bm.faces.new(list(reversed(vs_bot)))
            f_bot.material_index = idx
            f_top = self.bm.faces.new(vs_top)
            f_top.material_index = idx
            for i in range(n):
                j = (i + 1) % n
                fs = self.bm.faces.new((vs_bot[i], vs_bot[j], vs_top[j], vs_top[i]))
                fs.material_index = idx
        except ValueError:
            pass

    def cyl(self, center, radius, depth, axis, mat, segs=18, smooth=True):
        m = Matrix.Translation(Vector(center))
        if axis == 'X':
            m = m @ Matrix.Rotation(math.pi * 0.5, 4, 'Y')
        elif axis == 'Y':
            m = m @ Matrix.Rotation(math.pi * 0.5, 4, 'X')
        ret = bmesh.ops.create_cone(
            self.bm,
            cap_ends=True,
            cap_tris=False,
            segments=segs,
            radius1=radius,
            radius2=radius,
            depth=depth,
            matrix=m,
        )
        self._tag(ret["verts"], mat, smooth=smooth)

    def beam(self, p0, p1, w, h, mat):
        v0, v1 = Vector(p0), Vector(p1)
        d = v1 - v0
        L = d.length
        if L < 1e-4:
            return
        mid = (v0 + v1) * 0.5
        z_ax = d.normalized()
        ref = Vector((0, 0, 1)) if abs(z_ax.z) < 0.95 else Vector((1, 0, 0))
        x_ax = ref.cross(z_ax).normalized()
        y_ax = z_ax.cross(x_ax).normalized()
        rm = Matrix((
            (x_ax.x, y_ax.x, z_ax.x, 0),
            (x_ax.y, y_ax.y, z_ax.y, 0),
            (x_ax.z, y_ax.z, z_ax.z, 0),
            (0, 0, 0, 1),
        ))
        m = Matrix.Translation(mid) @ rm @ Matrix.Diagonal((w, h, L, 1.0))
        ret = bmesh.ops.create_cube(self.bm, size=1.0, matrix=m)
        self._tag(ret["verts"], mat)

    def finish(self, name, col, parent=None, loc=(0, 0, 0), rot=(0, 0, 0)):
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        me = bpy.data.meshes.new(name)
        self.bm.to_mesh(me)
        self.bm.free()
        for mat in self.mats:
            me.materials.append(mat)
        obj = bpy.data.objects.new(name, me)
        col.objects.link(obj)
        obj.location = loc
        obj.rotation_euler = rot
        if parent is not None:
            obj.parent = parent
        return obj


# ==============================================================================
# 3. CIELO, SOL E ILUMINACIÓN DEL HANGAR (00_ENVIRONMENT)
# ==============================================================================
def build_environment():
    col_env = get_or_create_collection("00_ENVIRONMENT")
    scene = bpy.context.scene

    epk.configure_eevee_photoreal(scene, render_samples=48, viewport_samples=24)
    epk.setup_photoreal_sky_and_mist(
        scene,
        world_name="PB_Coastal_Day_Sky",
        hdri_key="sky_texas_clear",
        sun_azimuth_deg=-128.0,
        sun_elev_deg=35.0,
        sun_energy=4.1,
        hdri_strength=1.05,
        hdri_rot_z_deg=18.0,
        exposure=-0.30,
        mist_start=260.0,
        mist_depth=3600.0,
        mist_strength=0.38,
        mist_color_hex="#C4D6E4",
        sun_col_name="00_ENVIRONMENT",
    )
    return col_env


def add_hangar_interior_lights(barge_master, col_env):
    """Añade focos cálidos direccionales (SPOT con sombra) a lo largo del interior del hangar sin fuga al agua."""
    for idx, y_pos in enumerate([7.0, 19.0, 31.0, 43.0, 55.0, 65.0]):
        for side_lbl, x_pos, aim_y in [("Port", -7.5, -0.55), ("Stbd", 7.5, 0.55)]:
            ld = bpy.data.lights.new(f"YTML_IntLight_{idx}_{side_lbl}", type='SPOT')
            ld.energy = 1600.0
            ld.color = (1.0, 0.87, 0.68)
            ld.spot_size = math.radians(118.0)
            ld.spot_blend = 0.45
            ld.shadow_soft_size = 0.5
            if hasattr(ld, "use_shadow"):
                ld.use_shadow = True
            if hasattr(ld, "use_custom_distance"):
                ld.use_custom_distance = True
                ld.cutoff_distance = 17.5
            lo = bpy.data.objects.new(f"YTML_IntLight_{idx}_{side_lbl}", ld)
            col_env.objects.link(lo)
            lo.parent = barge_master
            lo.location = (x_pos, y_pos, 7.15)
            # Aim inward & slightly downward toward centerline floor (X=0, Z=3.8)
            lo.rotation_euler = (0.0, aim_y, 0.0)


def enhance_roller_door_material(door_obj):
    """Añade relieve horizontal de lamas metálicas a la puerta enrollable para realismo al cerrar (f=240)."""
    m = bpy.data.materials.new("YTML_RollerDoor_Ribbed")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = 'BANDS'
    wave.bands_direction = 'Z'
    wave.wave_profile = 'SAW'
    wave.inputs["Scale"].default_value = 34.0
    wave.inputs["Distortion"].default_value = 0.0

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.15
    ramp.color_ramp.elements[0].color = (*srgb_to_lin("#353B42"), 1.0)
    ramp.color_ramp.elements[1].position = 0.85
    ramp.color_ramp.elements[1].color = (*srgb_to_lin("#555D66"), 1.0)

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.35
    bump.inputs["Distance"].default_value = 0.03

    nt.links.new(tc.outputs["Generated"], wave.inputs["Vector"])
    nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(wave.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Metallic"].default_value = 0.45
    bsdf.inputs["Roughness"].default_value = 0.42
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    m.diffuse_color = (*srgb_to_lin("#464D55"), 1.0)

    door_obj.data.materials.clear()
    door_obj.data.materials.append(m)


# ==============================================================================
# 4. PUERTO DE BROWNSVILLE — CARGO DOCK 10 & ENTORNO (03_PORT_OF_BROWNSVILLE)
# ==============================================================================
def build_port_of_brownsville(mats):
    col_port = get_or_create_collection("03_PORT_OF_BROWNSVILLE")
    root = bpy.data.objects.new("Port_Of_Brownsville_Root", None)
    col_port.objects.link(root)

    # 1) Turning Basin Water Surface (Z = 0.0) & Seabed (Z = -4.5)
    mb_w = MeshBuilder(mats["water"])
    mb_w.box(-2400.0, 2400.0, -1200.0, 2800.0, -0.04, 0.0, mats["water"])
    mb_w.finish("PB_TurningBasin_Water", col_port, parent=root)

    mb_sb = MeshBuilder(mats["seabed"])
    mb_sb.box(-2400.0, 2400.0, -1200.0, 2800.0, -4.8, -4.5, mats["seabed"])
    mb_sb.finish("PB_TurningBasin_Seabed", col_port, parent=root)

    # 2) Cargo Dock 10 Concrete Pier + Adjacent Starboard Ship Channel Berth
    #    Matches real video #01-#05 & #18-#21:
    #    - Main stern-to quay wall along Y = QUAY_Y (-3.80 m) from X = -112 m to X = +56 m
    #    - Port-side slip edge along X = -112 m going back to Y = -195 m
    #    - Starboard corner at (56, -3.80) turning ~44 deg out along the Brownsville Ship Channel
    #      from (56, -3.80) to (296, +246.0), leaving wide open blue water behind YTML!
    berth_p0 = Vector((56.0, QUAY_Y))
    berth_p1 = Vector((296.0, 246.0))
    mb_dock = MeshBuilder(mats["concrete_apron"])
    pier_poly = [
        (-112.0, -195.0),
        (520.0, -195.0),
        (520.0, 246.0),
        (berth_p1.x, berth_p1.y),  # End of starboard Bulk Carrier berth along Ship Channel
        (berth_p0.x, berth_p0.y),  # Corner of Cargo Dock 10 & Bulk Carrier berth
        (-112.0, QUAY_Y),          # Straight quay edge where YTML moors stern-to
    ]
    # Main concrete slab (Z = 3.05 to DOCK_Z = 3.50)
    mb_dock.prism_xy(pier_poly, 3.05, DOCK_Z, mats["concrete_apron"])
    # Sheet-pile / heavy concrete bulkhead wall plunging into water (Z = -3.80 to 3.05)
    mb_dock.prism_xy(pier_poly, -3.80, 3.05, mats["concrete_wall"])
    # Subtle dark tire-wear / SPMT rollout lane markings along X = 0 (-100 to -5)
    mb_dock.box(-4.2, -2.5, -96.0, -5.8, DOCK_Z + 0.004, DOCK_Z + 0.008, mats["apron_wear"])
    mb_dock.box(2.5, 4.2, -96.0, -5.8, DOCK_Z + 0.004, DOCK_Z + 0.008, mats["apron_wear"])
    # Centerline subtle yellow alignment guide stripe on dock
    mb_dock.box(-0.12, 0.12, -95.0, -6.2, DOCK_Z + 0.006, DOCK_Z + 0.010, mats["safety_yellow"])
    mb_dock.finish("PB_CargoDock10_Pier", col_port, parent=root)

    # 3) Quay Coping Curb, Black Rubber Fenders, Bollards & Mooring Hawsers
    mb_qf = MeshBuilder(mats["concrete_curb"])
    # Concrete safety curb along Y = QUAY_Y, leaving clean flush opening at X in [-7.8, +7.8] for Ro-Ro ramp
    mb_qf.box(-112.0, -7.8, QUAY_Y, QUAY_Y - 0.55, DOCK_Z, DOCK_Z + 0.16, mats["concrete_curb"])
    mb_qf.box(7.8, 56.0, QUAY_Y, QUAY_Y - 0.55, DOCK_Z, DOCK_Z + 0.16, mats["concrete_curb"])
    # Vertical cylindrical black rubber quay fenders along Y = QUAY_Y
    for xf in list(range(-108, -7, 8)) + list(range(10, 54, 8)):
        mb_qf.cyl((xf, QUAY_Y + 0.30, 2.35), 0.34, 2.10, 'Z', mats["rubber_black"], segs=12)
        mb_qf.box(xf - 0.18, xf + 0.18, QUAY_Y - 0.05, QUAY_Y + 0.32, 3.20, 3.38, mats["dark_steel"])
    # Fenders along the starboard Bulk Carrier berth (berth_p0 -> berth_p1)
    d_ab = berth_p1 - berth_p0
    n_out = Vector((-d_ab.y, d_ab.x)).normalized()  # Outward toward water (-X, +Y)
    for k in range(1, 28):
        t = k / 28.0
        pt = berth_p0.lerp(berth_p1, t) + n_out * 0.32
        mb_qf.cyl((pt.x, pt.y, 2.35), 0.34, 2.10, 'Z', mats["rubber_black"], segs=12)
    # Heavy yellow-painted double mooring bollards along Y = QUAY_Y
    for xb in [-96, -80, -64, -48, -32, -16, -9.5, 9.5, 18, 34, 50]:
        mb_qf.box(xb - 0.65, xb + 0.65, QUAY_Y - 1.15, QUAY_Y - 0.35, DOCK_Z, DOCK_Z + 0.14, mats["dark_steel"])
        mb_qf.cyl((xb - 0.32, QUAY_Y - 0.75, DOCK_Z + 0.42), 0.16, 0.58, 'Z', mats["safety_yellow"], segs=12)
        mb_qf.cyl((xb + 0.32, QUAY_Y - 0.75, DOCK_Z + 0.42), 0.16, 0.58, 'Z', mats["safety_yellow"], segs=12)
    # Taut stern mooring hawser ropes from dock bollards to YTML barge stern corners
    mb_qf.beam((-16.0, QUAY_Y - 0.75, DOCK_Z + 0.45), (-10.8, 3.0, DOCK_Z + 0.55), 0.07, 0.07, mats["hawser_rope"])
    mb_qf.beam((-9.5, QUAY_Y - 0.75, DOCK_Z + 0.45), (-10.8, 8.5, DOCK_Z + 0.55), 0.07, 0.07, mats["hawser_rope"])
    mb_qf.beam((18.0, QUAY_Y - 0.75, DOCK_Z + 0.45), (10.8, 3.0, DOCK_Z + 0.55), 0.07, 0.07, mats["hawser_rope"])
    mb_qf.beam((9.5, QUAY_Y - 0.75, DOCK_Z + 0.45), (10.8, 8.5, DOCK_Z + 0.55), 0.07, 0.07, mats["hawser_rope"])
    # Tug stern line to port quay
    mb_qf.beam((-32.0, QUAY_Y - 0.75, DOCK_Z + 0.45), (-18.2, 27.5, 2.45), 0.07, 0.07, mats["hawser_rope"])
    mb_qf.finish("PB_Quay_Fenders_Bollards", col_port, parent=root)

    # 4) Port Transit Warehouse on Starboard Pier (corrugated steel, pilastras, puertas enrollables, HVAC)
    berth_angle = math.atan2(d_ab.x, d_ab.y)  # ~+43.8 deg off +Y -> rot_z = -berth_angle
    wh_mid = berth_p0.lerp(berth_p1, 0.56) - n_out * 52.0
    mb_wh = MeshBuilder(mats["warehouse_wall"])
    mb_wh.boxc((0.0, 0.0, 4.5), (38.0, 148.0, 9.0), mats["warehouse_wall"])
    mb_wh.boxc((0.0, 0.0, 9.35), (39.4, 149.4, 0.7), mats["warehouse_roof"])
    mb_wh.boxc((0.0, 0.0, 10.1), (26.0, 147.0, 0.9), mats["warehouse_roof"])
    # Pilastras estructurales y portones industriales con marquesina
    for dy in range(-64, 68, 16):
        mb_wh.boxc((-19.12, dy, 2.6), (0.30, 5.4, 5.2), mats["door_shutter"])
        mb_wh.boxc((-19.45, dy, 5.45), (1.1, 6.2, 0.25), mats["dark_steel"])
        mb_wh.boxc((-19.15, dy - 8.0, 4.5), (0.28, 0.35, 9.0), mats["dark_steel"])
        mb_wh.boxc(( 19.15, dy - 8.0, 4.5), (0.28, 0.35, 9.0), mats["dark_steel"])
    idx_lg = mb_wh._idx(mats["light_grey"])
    idx_dk = mb_wh._idx(mats["dark_steel"])
    for dy in range(-54, 60, 24):
        epk.add_detailed_hvac_unit(mb_wh.bm, -6.5, float(dy), 10.55, sx=3.6, sy=2.6, sz=1.2, mat_body=idx_lg, mat_dark=idx_dk)
        epk.add_detailed_hvac_unit(mb_wh.bm,  6.5, float(dy), 10.55, sx=3.6, sy=2.6, sz=1.2, mat_body=idx_lg, mat_dark=idx_dk)
    mb_wh.finish("PB_Port_Warehouse_East", col_port, parent=root, loc=(wh_mid.x, wh_mid.y, DOCK_Z), rot=(0.0, 0.0, -berth_angle))

    # 5) Expansive Coastal Texas Horizon Terrain (extends to horizon so no floating island edges appear)
    mb_land = MeshBuilder(mats["coastal_grass"])
    # Vast coastal plain south & east of port (-Y and +X)
    south_east_plain = [
        (-2200.0, -1400.0),
        (2400.0, -1400.0),
        (2400.0, 2200.0),
        (1400.0, 1450.0),
        (berth_p1.x, berth_p1.y),
        (450.0, 120.0),
        (450.0, -124.0),
        (-2200.0, -124.0),
    ]
    mb_land.prism_xy(south_east_plain, 1.5, 3.32, mats["coastal_grass"])
    # Two-lane port highway parallel to the railway tracks (matching #01, #18)
    mb_land.box(-1400.0, 1400.0, -142.0, -128.0, 3.33, 3.45, mats["asphalt"])
    mb_land.box(-1400.0, 1400.0, -135.2, -134.8, 3.45, 3.47, mats["safety_yellow"])

    # Opposite shore across Turning Basin & North bank of Brownsville Ship Channel (extends to horizon!)
    north_shore = [
        (-2400.0, 210.0),
        (-240.0, 210.0),
        (-95.0, 238.0),
        (45.0, 265.0),
        (190.0, 395.0),
        (1350.0, 1580.0),
        (1350.0, 2600.0),
        (-2400.0, 2600.0),
    ]
    mb_land.prism_xy(north_shore, -3.5, 3.2, mats["coastal_grass"])
    # Riprap rocky shoreline bank along the Turning Basin north edge
    riprap = [
        (-250.0, 203.0),
        (-95.0, 231.0),
        (48.0, 258.0),
        (45.0, 268.0),
        (-95.0, 241.0),
        (-250.0, 213.0),
    ]
    mb_land.prism_xy(riprap, -1.5, 2.4, mats["riprap_stone"])
    mb_land.finish("PB_Shoreline_And_Terrain", col_port, parent=root)

    # 6) Distant White Storage Tank Farm & Industrial Sheds across Turning Basin (matching #01, #15)
    mb_far = MeshBuilder(mats["tank_white"])
    # White cylindrical fuel storage tanks on far shore
    tank_specs = [
        (-235, 315, 16.0, 12.0), (-190, 322, 15.0, 12.0), (-145, 330, 17.5, 13.0),
        (-95, 342, 14.0, 11.5),  (-50, 355, 16.5, 13.0),  (-10, 370, 13.0, 11.0),
        (-210, 368, 14.5, 12.0), (-160, 376, 16.0, 12.5), (-110, 390, 18.0, 13.5),
        (-60, 405, 15.0, 12.0),  (-15, 420, 14.0, 11.5),  (30, 445, 16.5, 13.0),
        (75, 475, 15.0, 12.0),   (115, 510, 17.0, 13.5),
    ]
    for tx, ty, tr, th in tank_specs:
        mb_far.cyl((tx, ty, 3.2 + th * 0.5), tr, th, 'Z', mats["tank_white"], segs=20)
        mb_far.cyl((tx, ty, 3.2 + th + 0.25), tr * 0.98, 0.5, 'Z', mats["light_grey"], segs=20)

    # Low industrial port sheds on the opposite Turning Basin quay (visible behind portal in frame #15)
    sheds = [
        (-85.0, 275.0, 52.0, 24.0, 8.5),
        (-20.0, 288.0, 46.0, 22.0, 7.5),
        (35.0, 318.0, 42.0, 20.0, 8.0),
        (-160.0, 260.0, 58.0, 22.0, 8.0),
        (-265.0, 248.0, 48.0, 20.0, 7.5),
        (115.0, 385.0, 54.0, 24.0, 9.0),
        (185.0, 440.0, 62.0, 26.0, 9.5),
        (-340.0, 280.0, 56.0, 22.0, 8.0),
    ]
    for sx, sy, sw, sd, sh in sheds:
        mb_far.box(sx - sw * 0.5, sx + sw * 0.5, sy - sd * 0.5, sy + sd * 0.5, 3.2, 3.2 + sh, mats["warehouse_wall"])
        mb_far.box(sx - sw * 0.51, sx + sw * 0.51, sy - sd * 0.51, sy + sd * 0.51, 3.2 + sh, 3.2 + sh + 0.5, mats["warehouse_roof"])
        for dx_d in (-sw * 0.25, 0.0, sw * 0.25):
            mb_far.box(sx + dx_d - 2.4, sx + dx_d + 2.4, sy - sd * 0.5 - 0.15, sy - sd * 0.5 + 0.15, 3.2, 3.2 + 4.4, mats["door_shutter"])
    mb_far.finish("PB_OppositeShore_TankFarm_Sheds", col_port, parent=root)

    # Vegetacion costera semiarida de Texas estrictamente sobre tierra firme (orilla norte y sur)
    fol_lib = epk.build_florida_foliage_library("_LIB_PB_Texas_Vegetation")
    rng_v = random.Random(202608)
    scrub_pts = []
    grass_pts = []
    def north_shore_y(px):
        if px <= -240.0:
            return 210.0
        if px <= -95.0:
            return 210.0 + (px + 240.0) * (28.0 / 145.0)
        if px <= 45.0:
            return 238.0 + (px + 95.0) * (27.0 / 140.0)
        if px <= 190.0:
            return 265.0 + (px - 45.0) * (130.0 / 145.0)
        return 395.0 + (px - 190.0) * (1185.0 / 1160.0)

    for _ in range(750):
        px = rng_v.uniform(-680.0, 560.0)
        y_edge = north_shore_y(px)
        py = rng_v.uniform(y_edge + 14.0, y_edge + 360.0)
        scrub_pts.append((px, py, 3.18, rng_v.uniform(0.68, 1.25)))
    for _ in range(360):
        px = rng_v.uniform(-420.0, 40.0)
        y_edge = north_shore_y(px)
        grass_pts.append((px, y_edge + rng_v.uniform(1.5, 14.0), 2.55, rng_v.uniform(1.0, 2.0)))
    for _ in range(520):
        px = rng_v.uniform(-520.0, 520.0)
        py = rng_v.uniform(-420.0, -148.0)
        scrub_pts.append((px, py, 3.25, rng_v.uniform(0.60, 1.15)))
        if rng_v.random() < 0.6:
            grass_pts.append((px + rng_v.uniform(-8, 8), py + rng_v.uniform(-8, 8), 3.25, rng_v.uniform(1.0, 2.0)))
    epk.scatter_vegetation_geonodes("PB_Texas_Coastal_Scrub_GN", scrub_pts, fol_lib["scrub"], col_port, parent=root, seed=71)
    epk.scatter_vegetation_geonodes("PB_Texas_Shore_Grass_GN", grass_pts, fol_lib["grass"], col_port, parent=root, seed=72)

    return col_port, root


# ==============================================================================
# 5. ATREZO ICÓNICO DEL VÍDEO (04_PORT_PROPS)
# ==============================================================================
def build_bulk_carrier(col, parent, mats):
    """Buque granelero de casco rojo óxido + superestructura blanca + 4 grúas blancas (165 m)."""
    mb = MeshBuilder(mats["bulk_hull_red"])
    L = 166.0
    B = 25.0
    # Local coords: Y = -83 (stern) to +83 (bow), Z = 0 waterline
    # Lower hull (underwater + red freeboard up to Z = 8.2 m)
    hull_pts = [
        (-B * 0.38, -L * 0.50),
        (B * 0.38, -L * 0.50),
        (B * 0.50, -L * 0.36),
        (B * 0.50, L * 0.34),
        (B * 0.30, L * 0.45),
        (0.0, L * 0.51),
        (-B * 0.30, L * 0.45),
        (-B * 0.50, L * 0.34),
        (-B * 0.50, -L * 0.36),
    ]
    mb.prism_xy(hull_pts, -5.5, 8.2, mats["bulk_hull_red"])
    # Upper dark coaming / black topside stripe & deck
    mb.prism_xy(hull_pts, 8.2, 9.6, mats["hull_dark"])
    # Forecastle raised bow deck
    fcastle = [
        (-B * 0.48, L * 0.35),
        (B * 0.48, L * 0.35),
        (B * 0.28, L * 0.45),
        (0.0, L * 0.51),
        (-B * 0.28, L * 0.45),
    ]
    mb.prism_xy(fcastle, 9.6, 12.2, mats["bulk_hull_red"])
    # 5 dark brown corrugated cargo hatch covers with coamings along main deck
    for hy in [-34.0, -12.0, 10.0, 32.0, 52.0]:
        mb.box(-9.2, 9.2, hy - 8.0, hy + 8.0, 9.6, 10.6, mats["hull_dark"])
        mb.box(-8.6, 8.6, hy - 7.5, hy + 7.5, 10.6, 11.5, mats["bulk_hatch"])
        for rx in (-6.0, -2.0, 2.0, 6.0):
            mb.box(rx - 0.16, rx + 0.16, hy - 7.4, hy + 7.4, 11.48, 11.72, mats["hull_dark"])

    # Aft white/cream accommodation superstructure (5 tiers with real cabin windows & deck walkways)
    tiers_ac = [
        (-10.2, 10.2, -73.0, -54.0, 9.6, 14.5),
        (-9.4,   9.4, -72.2, -54.8, 14.5, 19.0),
        (-8.4,   8.4, -71.2, -55.8, 19.0, 23.0),
    ]
    for x0, x1, y0, y1, z0, z1 in tiers_ac:
        mb.box(x0, x1, y0, y1, z0, z1, mats["ship_cream"])
        # Pasarela exterior y barandilla en cada cubierta
        mb.box(x0 - 0.5, x1 + 0.5, y0 - 0.4, y1 + 0.4, z0, z0 + 0.14, mats["hull_dark"])
        mb.box(x0 - 0.5, x1 + 0.5, y1 + 0.35, y1 + 0.42, z0 + 0.95, z0 + 1.05, mats["ship_white"])
        # Ventanas de camarotes en cara proa (+Y) y costados
        zm = 0.5 * (z0 + z1) + 0.35
        for wx in range(int(x0) + 2, int(x1) - 1, 2):
            mb.box(wx - 0.42, wx + 0.42, y1 - 0.05, y1 + 0.10, zm - 0.45, zm + 0.45, mats["glass_dark"])
        for wy in range(int(y0) + 3, int(y1) - 2, 3):
            mb.box(x0 - 0.10, x0 + 0.05, wy - 0.45, wy + 0.45, zm - 0.45, zm + 0.45, mats["glass_dark"])
            mb.box(x1 - 0.05, x1 + 0.10, wy - 0.45, wy + 0.45, zm - 0.45, zm + 0.45, mats["glass_dark"])

    # Bridge deck + wide bridge wings + mullioned panoramic windows
    mb.box(-13.2, 13.2, -63.2, -57.2, 23.0, 25.9, mats["ship_cream"])
    mb.box(-12.4, 12.4, -57.3, -57.05, 24.0, 25.35, mats["glass_dark"])
    for wx in range(-11, 12, 2):
        mb.box(wx - 0.07, wx + 0.07, -57.34, -57.02, 24.0, 25.35, mats["hull_dark"])
    # Funnel (black/dark blue with red band + exhaust pipes)
    mb.box(-2.8, 2.8, -72.5, -65.5, 23.0, 30.8, mats["hull_dark"])
    mb.box(-2.86, 2.86, -72.56, -65.44, 27.0, 28.6, mats["bulk_hull_red"])
    for ex in (-1.0, 1.0):
        mb.cyl((ex, -69.0, 31.4), 0.55, 1.6, 'Z', mats["dark_steel"], segs=10)
    # Radar mast & rotating scanner bar
    mb.cyl((0.0, -59.5, 30.5), 0.25, 9.5, 'Z', mats["ship_cream"], segs=10)
    mb.box(-3.2, 3.2, -59.7, -59.3, 32.8, 33.1, mats["ship_white"])
    mb.box(-1.6, 1.6, -59.7, -59.3, 35.1, 35.4, mats["ship_white"])
    # 2 Orange lifeboats on stern quarters + davits
    mb.box(-11.4, -9.8, -68.0, -61.5, 14.6, 16.6, mats["boom_orange"])
    mb.box(9.8, 11.4, -68.0, -61.5, 14.6, 16.6, mats["boom_orange"])

    # 4 White Deck Cranes between cargo hatches with glazed cab, twin cables & hook
    for cy in [-23.0, -1.0, 21.0, 42.0]:
        mb.cyl((0.0, cy, 13.8), 1.65, 8.5, 'Z', mats["ship_white"], segs=14)
        mb.box(-1.8, 1.8, cy - 2.3, cy + 2.3, 17.5, 21.4, mats["ship_white"])
        mb.box(1.5, 2.3, cy + 0.6, cy + 2.4, 18.2, 20.6, mats["glass_dark"])
        mb.beam((0.0, cy + 1.2, 19.0), (0.0, cy + 20.5, 38.5), 0.95, 1.15, mats["ship_white"])
        for dx_c in (-0.55, 0.55):
            mb.beam((dx_c, cy - 1.5, 21.2), (dx_c * 0.6, cy + 20.0, 38.2), 0.06, 0.06, mats["dark_steel"])
        mb.beam((0.0, cy + 20.3, 38.3), (0.0, cy + 20.3, 21.0), 0.05, 0.05, mats["dark_steel"])
        mb.box(-0.35, 0.35, cy + 19.9, cy + 20.7, 20.2, 21.1, mats["safety_yellow"])

    # Moored cleanly IN WATER alongside the 43.8 deg starboard Ship Channel berth (berth_p0=(56,-3.8) -> berth_p1=(296,246))
    berth_p0 = Vector((56.0, QUAY_Y))
    berth_p1 = Vector((296.0, 246.0))
    d_ab = berth_p1 - berth_p0
    n_out = Vector((-d_ab.y, d_ab.x)).normalized()  # Outward toward water (-X, +Y)
    berth_angle = math.atan2(d_ab.x, d_ab.y)        # ~43.8 deg off +Y
    # Place ship centerline 14.2 m out into the water from berth wall (beam=25m -> 1.7m fender gap, ZERO concrete clip!)
    ship_mid = berth_p0.lerp(berth_p1, 0.39) + n_out * 14.2
    return mb.finish(
        "PB_BulkCarrier_RedHull",
        col,
        parent=parent,
        loc=(ship_mid.x, ship_mid.y, 0.0),
        rot=(0.0, 0.0, -berth_angle),
    )


def build_railway_and_tank_cars(col, parent, mats):
    """Vía férrea paralela al borde trasero del muelle + 8 vagones cisterna negros."""
    mb = MeshBuilder(mats["gravel_ballast"])
    track_y = -107.0
    track_rot = (0.0, 0.0, math.radians(-5.5))

    # Gravel ballast bed & twin steel rails spanning 260 m
    mb.box(-130.0, 130.0, -2.1, 2.1, 0.0, 0.24, mats["gravel_ballast"])
    for rx in range(-128, 129, 2):
        mb.box(rx - 0.14, rx + 0.14, -1.25, 1.25, 0.22, 0.34, mats["wood_tie"])
    mb.box(-130.0, 130.0, -0.78, -0.68, 0.34, 0.48, mats["rail_steel"])
    mb.box(-130.0, 130.0, 0.68, 0.78, 0.34, 0.48, mats["rail_steel"])

    # 8 Coupled Black Railway Tank Cars (15.6 m long each)
    for idx in range(8):
        cx = -62.0 + idx * 16.4
        # Underframe sill
        mb.box(cx - 7.6, cx + 7.6, -1.25, 1.25, 0.92, 1.28, mats["tankcar_black"])
        # Main horizontal cylindrical black tank
        mb.cyl((cx, 0.0, 2.68), 1.48, 13.8, 'X', mats["tankcar_black"], segs=18)
        # End domes
        mb.cyl((cx - 7.0, 0.0, 2.68), 1.36, 0.45, 'X', mats["tankcar_black"], segs=16)
        mb.cyl((cx + 7.0, 0.0, 2.68), 1.36, 0.45, 'X', mats["tankcar_black"], segs=16)
        # Top manway & white stencil band
        mb.cyl((cx, 0.0, 4.30), 0.52, 0.45, 'Z', mats["dark_steel"], segs=12)
        mb.box(cx - 2.6, cx + 2.6, -1.50, 1.50, 2.50, 2.86, mats["tank_stencil"])
        # Dual bogies (4 wheelsets per car)
        for bx in (cx - 5.2, cx + 5.2):
            mb.box(bx - 1.35, bx + 1.35, -1.15, 1.15, 0.65, 1.05, mats["dark_steel"])
            for wx in (bx - 0.85, bx + 0.85):
                mb.cyl((wx, -0.73, 0.76), 0.42, 0.16, 'Y', mats["rail_steel"], segs=12)
                mb.cyl((wx, 0.73, 0.76), 0.42, 0.16, 'Y', mats["rail_steel"], segs=12)
        # Couplers between cars
        mb.box(cx + 7.6, cx + 8.8, -0.18, 0.18, 0.95, 1.18, mats["dark_steel"])

    return mb.finish(
        "PB_Railway_BlackTankCars",
        col,
        parent=parent,
        loc=(0.0, track_y, DOCK_Z),
        rot=track_rot,
    )


def build_red_crawler_crane(col, parent, mats):
    """Grua sobre orugas de celosia fotorrealista (estilo Manitowoc / Liebherr LR)."""
    return epk.build_photoreal_crawler_crane(
        "PB_CrawlerCrane_RedLattice",
        col,
        parent,
        loc=(14.5, -84.0, DOCK_Z),
        yaw_deg=-18.0,
        boom_len=31.0,
        boom_elev_deg=78.0,
        jib_len=0.0,
        scale=0.52,
        has_superlift=False,
        color_hex="#9E241C",
    )


def build_cybertruck(name, col, parent, loc, rot_z, body_mat, mats, has_camera_rig=False):
    """Tesla Cybertruck refinado con ruedas/llantas, pasos de rueda y cristales Fresnel."""
    is_steel = (body_mat == mats.get("cyber_steel"))
    return epk.build_photoreal_cybertruck(name, col, parent, loc, rot_z, steel=is_steel, has_camera_rig=has_camera_rig)


def build_port_props_and_vehicles(mats):
    col_props = get_or_create_collection("04_PORT_PROPS")
    root = bpy.data.objects.new("Port_Props_Root", None)
    col_props.objects.link(root)

    # 1) Red-hulled Bulk Carrier at adjacent berth
    build_bulk_carrier(col_props, root, mats)

    # 2) Black Railway Tank Cars on track along back of dock
    build_railway_and_tank_cars(col_props, root, mats)

    # 3) Red Lattice Crawler Crane (fotorrealista)
    build_red_crawler_crane(col_props, root, mats)

    # 4) Cargo Staging Yard: Contenedores ISO corrugados 3D + cajas de madera con listones y lonas reales
    iso_meshes = epk.build_iso_container_meshes()
    iso_yard = [
        (22.0, -76.0, "20ft", "blue",  0.04),
        (29.0, -76.5, "20ft", "green", -0.03),
        (43.0, -77.5, "20ft", "grey",  0.06),
        (50.0, -78.0, "20ft", "blue", -0.02),
        (23.5, -88.0, "20ft", "green", 0.01),
        (38.0, -89.0, "20ft", "blue", -0.04),
        (45.5, -89.5, "20ft", "rust",  0.02),
        (26.0, -64.0, "20ft", "blue",  0.10),
        (41.0, -65.0, "20ft", "green", 0.03),
        (-19.5, -84.0, "20ft", "blue", -0.07),
        (-27.0, -85.0, "20ft", "green", 0.04),
        (-28.5, -94.0, "20ft", "grey", -0.04),
        (-36.5, -95.0, "20ft", "blue",  0.02),
    ]
    for idx_i, (cx, cy, sz_k, ck, rz) in enumerate(iso_yard):
        ob_i = bpy.data.objects.new(f"PB_ISO_Cargo_{idx_i:02d}", iso_meshes[(sz_k, ck)])
        col_props.objects.link(ob_i); ob_i.parent = root
        ob_i.location = (cx, cy, DOCK_Z)
        ob_i.rotation_euler = (0.0, 0.0, rz)

    mb_cargo = MeshBuilder(mats["crate_wood"])
    wood_crates = [
        (36.0, -77.0, 5.2, 3.0, 2.4, "crate_wood", 0.02),
        (31.0, -88.5, 5.6, 2.8, 2.4, "crate_wood", 0.04),
        (33.5, -64.5, 5.4, 2.6, 2.3, "crate_wood", -0.08),
        (-34.0, -86.0, 5.6, 3.0, 2.5, "crate_wood", -0.02),
        (-20.5, -93.0, 5.8, 3.0, 2.6, "crate_wood", 0.05),
    ]
    for cx, cy, sx, sy, sz, mk, rz in wood_crates:
        mb_cargo.boxc((cx, cy, sz * 0.5), (sx, sy, sz), mats[mk], rot_euler=(0.0, 0.0, rz))
        # Listones/correas oscuras de embalaje alrededor de cada caja
        for ox in (-sx * 0.32, 0.0, sx * 0.32):
            mb_cargo.boxc((cx + ox, cy, sz * 0.5), (0.14, sy + 0.08, sz + 0.06), mats["dark_steel"], rot_euler=(0.0, 0.0, rz))
    # Contenedor roll-off marron envejecido con nervaduras laterales
    mb_cargo.boxc((-17.5, -72.0, 0.95), (6.6, 2.5, 1.9), mats["dumpster_brown"], rot_euler=(0.0, 0.0, -0.15))
    mb_cargo.finish("PB_Cargo_Staging_Crates", col_props, parent=root, loc=(0.0, 0.0, DOCK_Z))

    # 5) Flota de pickups/SUVs/coches reales aparcados en el muelle (fiel a la foto real de dron!)
    fleet_meshes = epk.build_realistic_vehicle_meshes()
    rng_v = random.Random(2026)
    dock_car_spots = [
        (-24.0, -10.5, 0.05), (-28.5, -10.5, -0.04), (-33.0, -10.5, 0.02), (-37.5, -10.5, 0.06),
        (-42.0, -10.5, -0.03), (-46.5, -10.5, 0.04), (24.0, -10.5, -0.04), (29.0, -10.5, 0.03),
        (34.0, -10.5, 0.05), (48.0, -32.0, -1.55), (48.0, -36.5, -1.58), (48.0, -41.0, -1.52),
        (-52.0, -68.0, 0.12), (-56.5, -68.0, -0.08), (-61.0, -68.0, 0.05), (-65.5, -68.0, 0.02),
    ]
    for idx_v, (vx, vy, vrot) in enumerate(dock_car_spots):
        ob_v = bpy.data.objects.new(f"PB_Dock_Vehicle_{idx_v:02d}", rng_v.choice(fleet_meshes))
        col_props.objects.link(ob_v); ob_v.parent = root
        ob_v.location = (vx, vy, DOCK_Z)
        ob_v.rotation_euler = (0.0, 0.0, vrot)

    # 6) Tall Port Floodlight Towers detalladas (8 proyectores LED + plataforma)
    bm_lt = bmesh.new()
    for lx, ly in [(-64.0, -48.0), (48.0, -48.0), (-42.0, -98.0), (38.0, -98.0)]:
        epk.add_detailed_floodlight_tower(bm_lt, lx, ly, 0.0, height=26.5, mat_galv=0, mat_dark=1, mat_yellow=2, mat_emit=3)
    bmesh.ops.recalc_face_normals(bm_lt, faces=bm_lt.faces)
    me_lt = bpy.data.meshes.new("PB_Port_Floodlight_Towers")
    bm_lt.to_mesh(me_lt); bm_lt.free()
    for mt in (mats["galv_steel"], mats["dark_steel"], mats["safety_yellow"], mats["flood_emit"]):
        me_lt.materials.append(mt)
    ob_lt = bpy.data.objects.new("PB_Port_Floodlight_Towers", me_lt)
    col_props.objects.link(ob_lt); ob_lt.parent = root; ob_lt.location = (0.0, 0.0, DOCK_Z)

    return col_props


# ==============================================================================
# 6. ENSAMBLAJE DE ASSETS EXISTENTES (BARGE + TUG + BOOSTER 24 + SPMTs)
# ==============================================================================
def assemble_hero_assets():
    c_barge = append_collection(BLEND_SHIP, "01_BARGE_YOULL_THANK_ME_LATER")
    c_tug = append_collection(BLEND_SHIP, "02_TUG_SIGNET_LIGHTNING")
    c_boost = append_collection(BLEND_BOOSTER, ["02_BOOSTER_V3_BARE_LIFT", "02_BOOSTER_V3_MODULAR"])
    c_spmt = append_collection(BLEND_SPMT, "09_SPMT_Horizontal_Cradles")

    # Clear ANY pre-existing animations / keyframes imported from source blends
    for obj in list(bpy.data.objects):
        if obj.animation_data is not None:
            obj.animation_data_clear()

    # Remove stray parent 'gigabay_Root' if pulled along with SPMT_Convoy_Master
    spmt_master = bpy.data.objects["SPMT_Convoy_Master"]
    old_parent = spmt_master.parent
    spmt_master.parent = None
    spmt_master.matrix_parent_inverse.identity()
    if old_parent is not None and old_parent.name == "gigabay_Root":
        bpy.data.objects.remove(old_parent, do_unlink=True)

    # Ensure YTML_Barge_Master is at (0, 0, 0)
    barge_master = bpy.data.objects["YTML_Barge_Master"]
    barge_master.location = (0.0, 0.0, 0.0)
    barge_master.rotation_euler = (0.0, 0.0, 0.0)

    # Ensure AFT_Breakover_Hinge_Pivot stays locked at +90 deg horizontal after clearing imported actions
    aft_hinge = bpy.data.objects.get("AFT_Breakover_Hinge_Pivot")
    if aft_hinge is not None:
        aft_hinge.rotation_euler = (math.pi * 0.5, 0.0, 0.0)

    # Rotate SPMT_Convoy_Master 180 deg around Z so:
    #   - FWD Cradle (local Y=-20.0) -> world Y_convoy + 20.0 (FRONT, entering barge FIRST)
    #   - AFT Breakover Stand (local Y=+32.40) -> world Y_convoy - 32.40 (REAR, holding Booster base!)
    #   - Booster HSR bow (local Y=-37.92) -> world Y_convoy + 37.92 (+Y, BOW-FIRST!)
    #   - Booster Aft thrust puck (local Y=+32.30) -> world Y_convoy - 32.30 (-Y, TRAILING!)
    spmt_master.location = (0.0, -56.0, DOCK_Z)
    spmt_master.rotation_euler = (0.0, 0.0, math.pi)
    spmt_master.scale = (1.0, 1.0, 1.0)

    # Parent Booster 24 bare horizontal onto SPMT_Convoy_Master using verified exact coupling formula
    booster_pivot = bpy.data.objects.get("Booster_Bare_Trunnion_Pivot")
    if booster_pivot is None:
        booster_root = bpy.data.objects.get("Booster_V3_Root") or bpy.data.objects.get("Booster_Bare_V3_Root")
        assert booster_root is not None, "No se encontró Booster_V3_Root ni Booster_Bare_Trunnion_Pivot"
        booster_pivot = bpy.data.objects.new("Booster_Bare_Trunnion_Pivot", None)
        booster_pivot.empty_display_type = 'ARROWS'
        booster_pivot.empty_display_size = 2.0
        c_boost.objects.link(booster_pivot)
        booster_root.parent = booster_pivot
        booster_root.matrix_parent_inverse.identity()
        booster_root.location = (0.0, 0.0, -65.40)
        booster_root.rotation_euler = (0.0, 0.0, 0.0)
    booster_pivot.parent = spmt_master
    booster_pivot.matrix_parent_inverse.identity()
    booster_pivot.location = (0.0, -31.0, 9.05)
    booster_pivot.rotation_euler = (math.pi * 0.5, 0.0, 0.0)
    booster_pivot.scale = (1.0, 1.0, 1.0)

    bpy.context.view_layer.update()
    return {
        "barge": barge_master,
        "tug": bpy.data.objects["Tug_Signet_Lightning_Master"],
        "ramp": bpy.data.objects["YTML_RoRo_Ramp"],
        "door": bpy.data.objects["YTML_Stern_RollerDoor"],
        "spmt": spmt_master,
        "booster_pivot": booster_pivot,
        "col_barge": c_barge,
        "col_tug": c_tug,
        "col_boost": c_boost,
        "col_spmt": c_spmt,
    }


# ==============================================================================
# 7. SIMULACIÓN DE CARGA FÍSICAMENTE COHERENTE (FRAMES 1..240 @ 24 FPS)
# ==============================================================================
def smoothstep(edge0, edge1, x):
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def eval_convoy_y(f):
    """
    Trayectoria longitudinal suave Y_convoy(f) en metros (SPMT FWD en local Y=-20.0,
    SPMT AFT Breakover en local Y=+32.40 -> batalla 52.40 m; HSR en local Y=-37.92,
    borde trasero SPMT AFT en local Y=+36.60 -> longitud total 74.52 m en hangar 75.28 m):
      - f=1:   -56.0 m  (Y_nose = -18.08 m, inicio en muelle)
      - f=35:  -39.0 m  (Y_nose =  -1.08 m, borde del pórtico)
      - f=55:  -34.0 m  (Y_nose =  +3.92 m, proa HSR entrando al portal)
      - f=75:  -29.5 m  (Y_nose =  +8.42 m, vista teleobjetivo popa)
      - f=95:  -21.5 m  (Y_fwd_spmt = -1.50 m, SPMT delantero sobre la rampa Ro-Ro)
      - f=135:  -2.0 m  (Y_nose = +35.92 m, interior hangar en tránsito)
      - f=140:  +1.0 m  (Y_nose = +38.92 m, Y_aft_base = -31.30 m)
      - f=175: +26.5 m  (Y_aft_spmt = -5.90 m, SPMT trasero entrando a la rampa)
      - f=210: +36.8 m  (Y_nose = +74.72 m, Y_aft_base = +4.50 m, Y_aft_spmt_rear = +0.20 m > puerta -0.18 m!)
      - f=240: +36.8 m  (100% estibado mientras baja puerta enrollable)
    """
    knots = [
        (1.0, -56.0),
        (35.0, -39.0),
        (55.0, -34.0),
        (75.0, -29.5),
        (95.0, -21.5),
        (135.0, -2.0),
        (140.0, 1.0),
        (175.0, 26.5),
        (210.0, 36.9),
        (240.0, 36.9),
    ]
    if f <= knots[0][0]:
        return knots[0][1]
    if f >= knots[-1][0]:
        return knots[-1][1]
    for i in range(len(knots) - 1):
        f0, y0 = knots[i]
        f1, y1 = knots[i + 1]
        if f0 <= f <= f1:
            t = (f - f0) / (f1 - f0)
            # Smooth deceleration in final docking phase (175..210) and smooth start (1..35)
            if f0 >= 175.0:
                t = 1.0 - (1.0 - t) ** 2.2
            elif f1 <= 35.0:
                t = t * t * (3.0 - 2.0 * t) * 0.25 + t * 0.75
            return y0 + (y1 - y0) * t
    return knots[-1][1]


def eval_barge_ballast(f):
    """
    Respuesta hidrostática sutil y realista de la barcaza con lastre activo:
      - dz (heave en metros): 0.0 -> -0.12 m al recibir el peso del convoy -> -0.07 m nivelada
      - pitch_deg (alrededor de X, + = proa sube / popa baja):
          suave trim stern-down (+0.16°) cuando el peso cruza popa,
          luego compensación por bombas de lastre activas (-0.06° -> 0.00°) al centrarse.
    """
    if f <= 72.0:
        return 0.0, 0.0
    # Heave sink as FWD SPMT (f~80-105) and AFT SPMT (f~150-180) transfer onto barge
    w_fwd = smoothstep(72.0, 110.0, f)
    w_aft = smoothstep(145.0, 185.0, f)
    w_pump = smoothstep(178.0, 212.0, f)
    dz = -0.055 * w_fwd - 0.065 * w_aft + 0.045 * w_pump  # max sink -0.12 m, settles at -0.075 m

    # Pitch trim (deg): stern slightly dips when FWD/AFT SPMT crosses transom, then active ballast levels to 0.0
    p_fwd = 0.16 * math.sin(math.pi * smoothstep(72.0, 125.0, f))
    p_aft = 0.12 * math.sin(math.pi * smoothstep(140.0, 195.0, f))
    p_settle = -0.05 * math.sin(math.pi * smoothstep(185.0, 215.0, f))
    pitch_deg = p_fwd + p_aft + p_settle
    return dz, pitch_deg


def deck_surface_z(y_world, barge_dz, barge_rx):
    """Altura exacta Z de la superficie de rodadura (muelle / rampa articulada / cubierta barcaza) en y_world."""
    z_hinge = DOCK_Z + barge_dz
    if y_world <= RAMP_LIP_Y:
        return DOCK_Z
    elif y_world < 0.0:
        # Ramp bridges linearly from (RAMP_LIP_Y, DOCK_Z) to (0.0, z_hinge)
        t = (y_world - RAMP_LIP_Y) / (0.0 - RAMP_LIP_Y)
        return DOCK_Z + (z_hinge - DOCK_Z) * t
    else:
        # Barge deck plane: hinge at (0, z_hinge), rotated by barge_rx around X
        return z_hinge + y_world * math.sin(barge_rx)


def setup_loading_animation(refs):
    barge = refs["barge"]
    ramp = refs["ramp"]
    door = refs["door"]
    spmt = refs["spmt"]
    tug = refs["tug"]

    # Dense physically exact keyframes (every 2 frames + all key milestone frames)
    sample_frames = sorted(set(list(range(1, 241, 2)) + [1, 35, 55, 75, 80, 95, 100, 135, 140, 150, 175, 210, 240]))

    # Roller door local Z spans [-0.49, 0.0] from origin Z=19.75 -> closed scale_z = (19.75 - 3.50) / 0.49
    DOOR_OPEN_SCALE_Z = 1.0
    DOOR_CLOSED_SCALE_Z = (19.75 - DOCK_Z) / 0.49  # 33.163265 -> bottom edge flush at Z = 3.50 m!

    for f in sample_frames:
        # 1) Barge heave & pitch trim
        dz, pitch_deg = eval_barge_ballast(f)
        barge_rx = math.radians(pitch_deg)
        barge.location = (0.0, 0.0, dz)
        barge.rotation_euler = (barge_rx, 0.0, 0.0)
        barge.keyframe_insert(data_path="location", frame=f)
        barge.keyframe_insert(data_path="rotation_euler", frame=f)

        # 2) Ro-Ro Ramp dynamic hinge so aft lip at Y = -5.50 stays flush on dock Z = 3.50 m
        ramp_rx_world = math.asin(max(-0.2, min(0.2, dz / abs(RAMP_LIP_Y))))
        ramp_rx_local = ramp_rx_world - barge_rx
        ramp.location = (0.0, 0.0, DOCK_Z)
        ramp.rotation_euler = (ramp_rx_local, 0.0, 0.0)
        ramp.keyframe_insert(data_path="rotation_euler", frame=f)

        # 3) Convoy Y progression + exact dual-SPMT contact Z & pitch
        #    SPMT_FWD is at local Y=-20.0 -> world Y = y_c + 20.0
        #    SPMT_AFT is at local Y=+32.4 -> world Y = y_c - 32.4  (wheelbase = 52.4 m!)
        y_c = eval_convoy_y(f)
        y_fwd = y_c + 20.0
        y_aft = y_c - 32.40
        z_fwd = deck_surface_z(y_fwd, dz, barge_rx)
        z_aft = deck_surface_z(y_aft, dz, barge_rx)
        # Exact linear height at convoy origin (local Y = 0, located 32.4 m ahead of AFT along 52.4 m wheelbase)
        z_origin = z_aft + (z_fwd - z_aft) * (32.40 / 52.40)
        slope_rx_world = math.atan2(z_fwd - z_aft, 52.40)
        spmt.location = (0.0, y_c, z_origin)
        spmt.rotation_euler = (-slope_rx_world, 0.0, math.pi)
        spmt.keyframe_insert(data_path="location", frame=f)
        spmt.keyframe_insert(data_path="rotation_euler", frame=f)

        # 4) Subtle realistic harbor swell on Tugboat SIGNET LIGHTNING
        tug_dz = 0.035 * math.sin(2.0 * math.pi * f / 96.0)
        tug_roll = math.radians(0.32 * math.sin(2.0 * math.pi * f / 110.0))
        tug.location = (-18.2, 46.0, tug_dz)
        tug.rotation_euler = (0.0, tug_roll, math.pi)
        tug.keyframe_insert(data_path="location", frame=f)
        tug.keyframe_insert(data_path="rotation_euler", frame=f)

        # 5) Stern Roller Door closure in Phase 5 (f = 211..240)
        t_door = smoothstep(211.0, 239.0, f)
        door_sz = DOOR_OPEN_SCALE_Z + (DOOR_CLOSED_SCALE_Z - DOOR_OPEN_SCALE_Z) * t_door
        door.scale = (1.0, 1.0, door_sz)
        door.keyframe_insert(data_path="scale", frame=f)

    # Set linear interpolation between our dense 2-frame samples for crisp exact curve tracking
    for obj in (barge, ramp, spmt, tug, door):
        if obj.animation_data and obj.animation_data.action:
            act = obj.animation_data.action
            fcurves = []
            if hasattr(act, "fcurves"):
                fcurves = act.fcurves
            elif hasattr(act, "layers"):
                for layer in act.layers:
                    for strip in layer.strips:
                        for cb in strip.channelbags:
                            fcurves.extend(cb.fcurves)
            for fc in fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = 'LINEAR'


# ==============================================================================
# 8. VERIFICACIÓN PROGRAMÁTICA DE COLISIONES Y HOLGURAS
# ==============================================================================
def world_bbox_of_objects(objs):
    mn = Vector((1e9, 1e9, 1e9))
    mx = Vector((-1e9, -1e9, -1e9))
    for o in objs:
        if o.type == 'MESH' and o.data and len(o.data.vertices) > 0:
            for c in o.bound_box:
                w = o.matrix_world @ Vector(c)
                mn.x = min(mn.x, w.x); mn.y = min(mn.y, w.y); mn.z = min(mn.z, w.z)
                mx.x = max(mx.x, w.x); mx.y = max(mx.y, w.y); mx.z = max(mx.z, w.z)
    return mn, mx


def verify_clearances(refs):
    scene = bpy.context.scene
    convoy_meshes = [o for o in list(refs["col_boost"].all_objects) + list(refs["col_spmt"].all_objects) if o.type == 'MESH']
    boost_meshes = [o for o in refs["col_boost"].all_objects if o.type == 'MESH']
    fwd_spmt_meshes = [o for o in refs["col_spmt"].all_objects if o.type == 'MESH' and "FWD" in o.name]
    aft_spmt_meshes = [o for o in refs["col_spmt"].all_objects if o.type == 'MESH' and "AFT" in o.name]

    # Reference barge interior boundaries in barge-local coords (verified earlier):
    PORTAL_X = 7.800
    WINCH_X = 7.290
    PORTAL_TOP_Z = 18.973
    TUNNEL_CEIL_Z = 19.350
    BOW_BULKHEAD_Y = 75.100
    BOW_HOOD_CEIL_Z = 17.590

    print("\n" + "=" * 78)
    print("VERIFICACION PROGRAMATICA DE HOLGURAS, CONTACTO Y CERO COLISIONES")
    print("=" * 78)

    all_ok = True
    for f in [1, 55, 75, 95, 100, 140, 150, 210, 240]:
        scene.frame_set(f)
        bpy.context.view_layer.update()

        mn, mx = world_bbox_of_objects(convoy_meshes)
        b_mn, b_mx = world_bbox_of_objects(boost_meshes)
        fwd_mn, _ = world_bbox_of_objects(fwd_spmt_meshes)
        aft_mn, _ = world_bbox_of_objects(aft_spmt_meshes)

        dz, pitch_deg = eval_barge_ballast(f)
        barge_rx = math.radians(pitch_deg)
        y_c = refs["spmt"].location.y
        z_surf_fwd = deck_surface_z(y_c + 20.0, dz, barge_rx)
        z_surf_aft = deck_surface_z(y_c - 32.40, dz, barge_rx)

        # Contact error (wheel bottom minus support surface Z)
        err_fwd = fwd_mn.z - z_surf_fwd
        err_aft = aft_mn.z - z_surf_aft

        # Clearances against barge envelope (shifted by barge dz)
        clr_portal_x = PORTAL_X - max(abs(mn.x), abs(mx.x))
        clr_winch_x = WINCH_X - max(abs(mn.x), abs(mx.x))
        clr_portal_z = (PORTAL_TOP_Z + dz) - mx.z
        clr_tunnel_z = (TUNNEL_CEIL_Z + dz) - mx.z
        clr_bow_y = BOW_BULKHEAD_Y - b_mx.y

        # Check roller door clearance for FULL convoy (including rear AFT Breakover SPMT & foot pads) at f=210 & f=240
        door_y = -0.18
        clr_door_y = mn.y - door_y

        ok_frame = (
            clr_portal_x > 0.5
            and clr_winch_x > 0.5
            and clr_portal_z > 0.5
            and clr_tunnel_z > 0.5
            and clr_bow_y > 0.25
            and abs(err_fwd) < 0.03
            and abs(err_aft) < 0.03
        )
        if f >= 210:
            ok_frame = ok_frame and (clr_door_y > 0.25)
        if not ok_frame:
            all_ok = False

        print(
            f"Frame {f:3d} | Y_nose={b_mx.y:+6.2f} Y_aft_convoy={mn.y:+6.2f} | "
            f"ClrX(portal/winch)=+{clr_portal_x:.2f}/+{clr_winch_x:.2f}m | "
            f"ClrZ(portal/ceil)=+{clr_portal_z:.2f}/+{clr_tunnel_z:.2f}m | "
            f"ClrBow=+{clr_bow_y:.2f}m | ClrDoor={clr_door_y:+.2f}m | "
            f"WheelErr(FWD/AFT)={err_fwd:+.4f}/{err_aft:+.4f}m | "
            f"{'OK' if ok_frame else 'WARN'}"
        )

    # Verify Booster bow-first orientation explicitly (HSR at +Y, Aft skirt at -Y)
    scene.frame_set(1)
    bpy.context.view_layer.update()
    hsr_col = bpy.data.collections.get("BOOSTER_MOD_08_HSR")
    aft_col = bpy.data.collections.get("BOOSTER_MOD_01_AFT")
    hsr_objs = [o for o in (hsr_col.all_objects if hsr_col else refs["col_boost"].all_objects) if o.type == 'MESH' and (hsr_col or "HSR" in o.name)]
    aft_objs = [o for o in (aft_col.all_objects if aft_col else refs["col_boost"].all_objects) if o.type == 'MESH']
    hsr_mn, hsr_mx = world_bbox_of_objects(hsr_objs)
    aft_mn, aft_mx = world_bbox_of_objects(aft_objs)
    print(f"\nOrientacion Booster 24 (f=1): HSR_Y=[{hsr_mn.y:.2f}, {hsr_mx.y:.2f}] > AFT_Y=[{aft_mn.y:.2f}, {aft_mx.y:.2f}] -> "
          f"{'BOW-FIRST VERIFICADO!' if hsr_mn.y > aft_mx.y else 'ERROR ORIENTACION!'}")
    print(f"Estado global de colisiones y contacto: {'100% VERIFICADO (CERO CLIPPING / CERO FLOTACION)' if all_ok else 'REVISAR AVISOS'}")
    print("=" * 78 + "\n")
    return all_ok


# ==============================================================================
# 9. CÁMARAS CINEMATOGRÁFICAS REPLICANDO EL VÍDEO (00_CAMERAS)
# ==============================================================================
def create_aimed_camera(name, loc, target, lens, col):
    cd = bpy.data.cameras.new(name)
    cd.lens = float(lens)
    cd.sensor_width = 36.0
    cd.clip_start = 0.2
    cd.clip_end = 4500.0
    co = bpy.data.objects.new(name, cd)
    col.objects.link(co)
    co.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    co.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    return co


def build_cameras():
    col_cam = get_or_create_collection("00_CAMERAS")
    cams = {}
    # 1) High port-quarter overview replicating video frames #01-#05 (Barge, Tug, Booster, Bulk Carrier, Basin)
    cams["01"] = create_aimed_camera(
        "Cam_01_Drone_Overview_Start",
        loc=(-138.0, 118.0, 88.0),
        target=(34.0, -4.0, 8.0),
        lens=28.0,
        col=col_cam,
    )
    # 2) Iconic diagonal blue-water drone angle replicating video frames #22-#26 (Tug + Portal + Full Booster + Cybertrucks!)
    cams["02"] = create_aimed_camera(
        "Cam_02_Drone_Loading_Quarter",
        loc=(-56.0, -104.0, 35.0),
        target=(-5.0, -4.0, 10.2),
        lens=36.0,
        col=col_cam,
    )
    # 3) Inline telephoto behind rail tank cars & aft thrust puck looking into lit hangar, replicating frames #32-#38!
    cams["03"] = create_aimed_camera(
        "Cam_03_Aft_Inline_Telephoto",
        loc=(-8.0, -148.0, 20.5),
        target=(0.0, -8.0, 11.8),
        lens=82.0,
        col=col_cam,
    )
    # 4) Close-up low-angle showing FWD SPMT & black cradle crossing the Ro-Ro ramp onto barge deck (f=95)
    cams["04"] = create_aimed_camera(
        "Cam_04_Closeup_Ramp_SPMT",
        loc=(-25.5, -18.5, 9.2),
        target=(0.0, -1.5, 7.6),
        lens=38.0,
        col=col_cam,
    )
    # 5) Interior camera inside the lit truss hangar looking aft as Booster 24 rolls straight toward us (f=135)
    cams["05"] = create_aimed_camera(
        "Cam_05_Interior_Hangar_Transit",
        loc=(-5.8, 63.0, 13.8),
        target=(0.0, 22.0, 11.2),
        lens=26.0,
        col=col_cam,
    )
    # 6) Elevated starboard-quarter drone shot showing Booster exactly 50% inside the barge (f=140)
    cams["06"] = create_aimed_camera(
        "Cam_06_Drone_Halfway_Entry",
        loc=(88.0, -56.0, 56.0),
        target=(0.0, 14.0, 10.0),
        lens=34.0,
        col=col_cam,
    )
    # 7) Rear-quarter view looking into open portal showing Booster 24 100% stowed inside (f=210)
    cams["07"] = create_aimed_camera(
        "Cam_07_Stowed_Inside_Portal",
        loc=(-26.0, -46.0, 16.5),
        target=(0.0, 16.0, 11.8),
        lens=42.0,
        col=col_cam,
    )
    # 8) Overview at frame 240 with stern roller door completely closed, ready for sea departure!
    cams["08"] = create_aimed_camera(
        "Cam_08_Door_Closed_Departure",
        loc=(-62.0, -76.0, 42.0),
        target=(0.0, 26.0, 11.0),
        lens=34.0,
        col=col_cam,
    )
    return cams


# ==============================================================================
# 10. CAPTURAS VIEWPORT OPENGL MATERIAL PREVIEW (NO CYCLES RENDER!)
# ==============================================================================
def capture_viewport_shots(cams):
    os.makedirs(OUT_CAPTURES_DIR, exist_ok=True)
    scene = bpy.context.scene
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'

    shot_plan = [
        ("01", 1,   "01_escena_vista_dron_inicio_f001.png"),
        ("02", 55,  "02_entrada_diagonal_video_f055.png"),
        ("03", 75,  "03_entrada_popa_ejes_video_f075.png"),
        ("04", 95,  "04_detalle_rampa_spmt_f095.png"),
        ("05", 135, "05_interior_hangar_transito_f135.png"),
        ("06", 140, "06_dron_mitad_entrada_f140.png"),
        ("07", 210, "07_booster_estibado_interior_f210.png"),
        ("08", 240, "08_puerta_cerrada_zarpe_f240.png"),
    ]

    saved = []
    if bpy.app.background or not bpy.context.window_manager.windows:
        # Headless EEVEE fast render fallback
        scene.render.engine = 'BLENDER_EEVEE'
        if hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = 16
        for cam_key, frame_num, fname in shot_plan:
            scene.camera = cams[cam_key]
            scene.frame_set(frame_num)
            bpy.context.view_layer.update()
            out_path = os.path.join(OUT_CAPTURES_DIR, fname)
            scene.render.filepath = out_path
            bpy.ops.render.render(write_still=True)
            saved.append(out_path)
            print(f"[CAPTURE EEVEE OK] f={frame_num:3d} cam={cams[cam_key].name} -> {out_path}")
        scene.camera = cams["02"]
        scene.frame_set(55)
        bpy.context.view_layer.update()
        return saved

    # Find VIEW_3D area for OpenGL viewport capture
    win = bpy.context.window_manager.windows[0]
    area = next((a for a in win.screen.areas if a.type == 'VIEW_3D'), None)
    assert area is not None, "No se encontró un área VIEW_3D para captura OpenGL"
    region = next((r for r in area.regions if r.type == 'WINDOW'), None)
    space = area.spaces.active

    # Configure crisp Material Preview viewport shading with scene lights & scene world, NO overlays
    space.shading.type = 'MATERIAL'
    space.shading.use_scene_lights = True
    space.shading.use_scene_world = True
    space.overlay.show_overlays = False
    space.show_gizmo = False
    space.clip_start = 0.2
    space.clip_end = 4500.0
    space.region_3d.view_perspective = 'CAMERA'

    with bpy.context.temp_override(window=win, area=area, region=region):
        for cam_key, frame_num, fname in shot_plan:
            scene.camera = cams[cam_key]
            scene.frame_set(frame_num)
            bpy.context.view_layer.update()
            space.region_3d.view_perspective = 'CAMERA'
            out_path = os.path.join(OUT_CAPTURES_DIR, fname)
            scene.render.filepath = out_path
            bpy.ops.render.opengl(write_still=True)
            saved.append(out_path)
            print(f"[CAPTURE OK] f={frame_num:3d} cam={cams[cam_key].name} -> {out_path}")

    # Restore overlays off / active camera to iconic diagonal frame 55 before saving .blend
    scene.camera = cams["02"]
    scene.frame_set(55)
    bpy.context.view_layer.update()
    space.region_3d.view_perspective = 'CAMERA'
    return saved


# ==============================================================================
# 11. EJECUCIÓN PRINCIPAL
# ==============================================================================
def build_all(do_captures=True, do_save=True):
    clear_scene_clean()

    mats = {
        "water": epk.make_pbr_water("PB_ShipChannel_Water", style="brownsville", animated=True),
        "seabed": make_mat("PB_Seabed", "#081C22", roughness=0.95),
        "concrete_apron": epk.make_pbr_concrete_wharf("PB_Concrete_Apron", tint_hex="#C0BBB2", wet_edge_z=0.5),
        "concrete_wall": epk.make_pbr_concrete_wharf("PB_Concrete_Wall", tint_hex="#686C70", wet_edge_z=0.9),
        "concrete_curb": epk.make_pbr_triplanar_material("PB_Concrete_Curb", "concrete_clean", tile_meters=3.5, tint_hex="#929596", tint_strength=0.45, rough_min=0.72, rough_max=0.92),
        "apron_wear": make_mat("PB_Apron_Wear", "#65686B", roughness=0.88),
        "rubber_black": epk.make_pbr_painted_steel("PB_Rubber_Black", "#16181B", metallic=0.0, rough_min=0.76, rough_max=0.92),
        "dark_steel": epk.make_pbr_painted_steel("PB_Dark_Steel", "#252930", metallic=0.52, rough_min=0.38, rough_max=0.62),
        "galv_steel": epk.make_pbr_painted_steel("PB_Galv_Steel", "#949BA2", metallic=0.62, rough_min=0.30, rough_max=0.50),
        "safety_yellow": epk.make_pbr_painted_steel("PB_Safety_Yellow", "#C9961A", metallic=0.14, rough_min=0.44, rough_max=0.68),
        "hawser_rope": make_mat("PB_Hawser_Rope", "#B8AE94", roughness=0.92),
        "warehouse_wall": epk.make_pbr_corrugated_facade("PB_Warehouse_Wall", "#AAB0B6", tile_m=3.4, metallic=0.22, rough_min=0.48, rough_max=0.74),
        "warehouse_roof": epk.make_pbr_corrugated_facade("PB_Warehouse_Roof", "#666C74", tile_m=4.0, metallic=0.28, rough_min=0.50, rough_max=0.78),
        "door_shutter": epk.make_pbr_roller_door("PB_Warehouse_Shutter", "#4A5058"),
        "coastal_grass": epk.make_pbr_florida_flatwoods("PB_Coastal_Grass"),
        "riprap_stone": epk.make_pbr_triplanar_material("PB_Riprap_Stone", "gravel_trail", tile_meters=3.2, tint_hex="#847D72", tint_strength=0.34, rough_min=0.82, rough_max=0.98, normal_strength=0.95),
        "asphalt": epk.make_pbr_asphalt("PB_Asphalt_Road", dark=False),
        "tank_white": epk.make_pbr_painted_steel("PB_Tank_White", "#D6DBE0", metallic=0.18, rough_min=0.42, rough_max=0.68),
        "light_grey": epk.make_pbr_painted_steel("PB_Light_Grey", "#B2B8BE", metallic=0.28, rough_min=0.44, rough_max=0.68),
        "bulk_hull_red": epk.make_pbr_painted_steel("PB_Bulk_Hull_Red", "#73231C", metallic=0.24, rough_min=0.48, rough_max=0.78),
        "hull_dark": epk.make_pbr_painted_steel("PB_Hull_Dark", "#1D2127", metallic=0.30, rough_min=0.44, rough_max=0.70),
        "bulk_hatch": epk.make_pbr_painted_steel("PB_Bulk_Hatch", "#4A3226", metallic=0.26, rough_min=0.55, rough_max=0.82),
        "ship_cream": epk.make_pbr_painted_steel("PB_Ship_Cream", "#DFDACB", metallic=0.14, rough_min=0.42, rough_max=0.64),
        "ship_white": epk.make_pbr_painted_steel("PB_Ship_White", "#E2E6EA", metallic=0.16, rough_min=0.38, rough_max=0.58),
        "glass_dark": epk.make_pbr_glass("PB_Glass_Dark", "#101B26", rough=0.05),
        "gravel_ballast": epk.make_pbr_triplanar_material("PB_Gravel_Ballast", "gravel_trail", tile_meters=2.8, tint_hex="#6F6B62", tint_strength=0.36, rough_min=0.84, rough_max=0.98, normal_strength=0.95),
        "wood_tie": make_mat("PB_Wood_Tie", "#3A2C20", roughness=0.92),
        "rail_steel": epk.make_pbr_painted_steel("PB_Rail_Steel", "#565B60", metallic=0.75, rough_min=0.34, rough_max=0.56),
        "tankcar_black": epk.make_pbr_painted_steel("PB_TankCar_Black", "#1D1F22", metallic=0.26, rough_min=0.44, rough_max=0.70),
        "tank_stencil": make_mat("PB_Tank_Stencil", "#2C2E32", metallic=0.20, roughness=0.56),
        "crane_red": epk.make_pbr_painted_steel("PB_Crane_Red", "#9E241C", metallic=0.26, rough_min=0.38, rough_max=0.62),
        "tarp_green": epk.make_pbr_triplanar_material("PB_Tarp_IndustrialGreen", "concrete_clean", tile_meters=2.0, tint_hex="#2F5E3B", tint_strength=0.78, rough_min=0.62, rough_max=0.85),
        "tarp_blue": epk.make_pbr_triplanar_material("PB_Tarp_IndustrialBlue", "concrete_clean", tile_meters=2.0, tint_hex="#234872", tint_strength=0.78, rough_min=0.62, rough_max=0.85),
        "crate_wood": epk.make_pbr_triplanar_material("PB_Crate_Plywood", "pine_bark", tile_meters=2.2, tint_hex="#B5966C", tint_strength=0.68, rough_min=0.74, rough_max=0.92, normal_strength=0.45),
        "dumpster_brown": epk.make_pbr_painted_steel("PB_Dumpster_Brown", "#5A3826", metallic=0.28, rough_min=0.55, rough_max=0.82),
        "forklift_yellow": epk.make_pbr_painted_steel("PB_Forklift_Yellow", "#D4A018", metallic=0.22, rough_min=0.38, rough_max=0.60),
        "boom_orange": epk.make_pbr_painted_steel("PB_Boom_Orange", "#C84B16", metallic=0.20, rough_min=0.38, rough_max=0.60),
        "cyber_steel": make_mat("PB_Cybertruck_Steel", "#B8BFC6", metallic=0.90, roughness=0.22),
        "cyber_black": make_mat("PB_Cybertruck_MatteBlack", "#17181B", metallic=0.18, roughness=0.55),
        "flood_emit": make_mat("PB_Floodlight_Emit", "#FFFFFF", emit_hex="#FFF8E8", emit_strength=6.0),
        "vest_neon": make_mat("PB_Crew_HiVis_Vest", "#C8F01A", roughness=0.55, emit_hex="#C8F01A", emit_strength=0.25),
    }

    col_env = build_environment()
    build_port_of_brownsville(mats)
    build_port_props_and_vehicles(mats)
    refs = assemble_hero_assets()
    enhance_roller_door_material(refs["door"])
    add_hangar_interior_lights(refs["barge"], col_env)
    setup_loading_animation(refs)
    verify_clearances(refs)
    cams = build_cameras()
    epk.pack_all_external_images()

    if do_captures:
        capture_viewport_shots(cams)

    if do_save:
        bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
        print(f"[SAVED BLEND] {OUT_BLEND}")

    return refs, cams


if __name__ == "__main__":
    build_all(do_captures=True, do_save=True)
