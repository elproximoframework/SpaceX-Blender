#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_escena_puerto_florida_descarga.py
=======================================
Genera una escena completa en Blender 5.1.2 (escala real 1:1, Z-up, 1u = 1.0 m)
de una terminal portuaria de desembarque Ro-Ro de SpaceX en Florida (estetica
Space Coast / KSC Turn Basin / Port Canaveral, diseno arquitectonico original
diferenciado del Puerto de Brownsville / Starbase).

Ensambla (por append limpio, sin alterar los archivos fuente):
  - Barcaza SpaceX "You'll Thank Me Later" (MARMAC 31)
  - Remolcador "SIGNET LIGHTNING" asistiendo por el costado de ESTRIBOR (+X)
  - Super Heavy Booster 24 desnudo (acero 304L) + convoy SPMT horizontal (FWD + AFT)

Simula fisicamente el desembarque completo del Booster SALIENDO de la barcaza
(15.0 s = 450 frames @ 30 fps):
  - Fase 1 (f.1-60):    Apertura de porton enrollable de popa (Booster 100% dentro)
  - Fase 2 (f.61-165):  Salida de popa (bastidor AFT) cruzando la rampa Ro-Ro
  - Fase 3 (f.166-285): Despliegue continuo del fuselaje 304L sobre el muelle
  - Fase 4 (f.286-375): Cruce de cuna FWD y salida del anillo HSR al sol de Florida
  - Fase 5 (f.376-450): Posicionamiento final en el corredor pesado hacia Roberts Rd

Incluye:
  - Verificacion determinista de cero colisiones y cero flotacion de ruedas
  - Secuencia cinematografica de 5 planos vinculados con scene.timeline_markers
  - 3 camaras estaticas de inspeccion arquitectonica del puerto de Florida
  - Capturas rapidas EEVEE (1 cada segundo: t=0s..15s -> 16 capturas + hoja 4x4)
    SIN render pesado en Cycles ni codificacion de video.
"""

import math
import os
import random
import sys
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix, Euler

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
import env_photoreal_kit as epk

# ==============================================================================
# 0. RUTAS DEL PROYECTO (RESPETANDO AGENTS.MD)
# ==============================================================================
STARBASE_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase"
BLENDER_ROOT = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender"

BLEND_SHIP = os.path.join(STARBASE_DIR, "ship_youll_thank_me_later.blend")
BLEND_BOOSTER = os.path.join(STARBASE_DIR, "superheavy_v3_bare_lift.blend")
BLEND_SPMT = os.path.join(STARBASE_DIR, "gigabay_animacion_booster_rollout.blend")

OUT_BLEND = os.path.join(BLENDER_ROOT, "florida", "puerto_florida_descarga_booster.blend")
OUT_CAPTURES_DIR = (
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship"
    r"\referencias\referencias_puerto_florida\capturas_simulacion"
)

# Constantes geometricas exactas (compatibles al milimetro con YTML + SPMT + B24)
DOCK_Z = 3.50          # Cota superior del muelle de hormigon y cubierta ligera de barcaza
QUAY_Y = -3.80         # Borde del cantil de hormigon frente a la popa de la barcaza (Y = 0.0)
RAMP_LIP_Y = -5.50     # Apoyo principal del labio trasero de YTML_RoRo_Ramp sobre el muelle

FPS = 30
FRAME_START = 1
FRAME_END = 450        # 15.0 segundos exactos @ 30 fps

# ==============================================================================
# 1. LIMPIEZA DE ESCENA Y UTILIDADES DE COLECCIONES / APPEND
# ==============================================================================
def clear_scene_clean():
    scene = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
    for pool in (
        bpy.data.meshes,
        bpy.data.materials,
        bpy.data.cameras,
        bpy.data.lights,
        bpy.data.curves,
        bpy.data.actions,
        bpy.data.worlds,
    ):
        for item in list(pool):
            if item.users == 0:
                pool.remove(item)

    scene.name = "Puerto_Florida_Descarga_Booster"
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene.render.fps = FPS
    scene.render.fps_base = 1.0
    scene.frame_start = FRAME_START
    scene.frame_end = FRAME_END
    scene.frame_set(FRAME_START)
    scene.timeline_markers.clear()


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
        assert chosen is not None, (
            f"Ninguna coleccion {candidates} existe en {filepath} "
            f"(disponibles: {list(df.collections)})"
        )
        dt.collections = [chosen]
    col = dt.collections[0]
    bpy.context.scene.collection.children.link(col)
    return col


# ==============================================================================
# 2. UTILIDADES DE COLOR, MATERIALES PBR (BLENDER 5.1.2) Y BMESH
# ==============================================================================
def srgb_to_lin(hex_str):
    h = hex_str.lstrip("#")
    vals = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in vals)


def get_bsdf(mat):
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return bsdf


def make_mat(
    name,
    hex_color,
    metallic=0.0,
    roughness=0.55,
    specular=0.5,
    coat=0.0,
    emit_hex=None,
    emit_strength=0.0,
    noise_scale=0.0,
    bump_strength=0.0,
):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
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

    if noise_scale > 0.0 and bump_strength > 0.0:
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.inputs["Scale"].default_value = float(noise_scale)
        ns.inputs["Detail"].default_value = 6.0
        ns.inputs["Roughness"].default_value = 0.62
        bmp = nt.nodes.new("ShaderNodeBump")
        bmp.inputs["Strength"].default_value = float(bump_strength)
        bmp.inputs["Distance"].default_value = 0.04
        nt.links.new(geo.outputs["Position"], ns.inputs["Vector"])
        nt.links.new(ns.outputs["Fac"], bmp.inputs["Height"])
        nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])

    m.diffuse_color = (*rgb, 1.0)
    return m


def make_florida_water_mat():
    """Agua costera turquesa-azul profundo estilo Port Canaveral / Banana River."""
    m = bpy.data.materials.new("FL_SpaceCoast_Water")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    geom = nt.nodes.new("ShaderNodeNewGeometry")

    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (1.0, 1.85, 1.0)
    # Oleaje animado suavemente
    drv_x = mapping.inputs["Location"].driver_add("default_value", 0).driver
    drv_x.expression = "frame * 0.035"
    drv_y = mapping.inputs["Location"].driver_add("default_value", 1).driver
    drv_y.expression = "frame * 0.022"
    nt.links.new(geom.outputs["Position"], mapping.inputs["Vector"])

    # Color turquesa-azul atlantico con parches de profundidad
    n_col = nt.nodes.new("ShaderNodeTexNoise")
    n_col.inputs["Scale"].default_value = 0.018
    n_col.inputs["Detail"].default_value = 5.0
    n_col.inputs["Roughness"].default_value = 0.55
    nt.links.new(mapping.outputs["Vector"], n_col.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.24
    ramp.color_ramp.elements[0].color = (*srgb_to_lin("#0B3B54"), 1.0)
    ramp.color_ramp.elements[1].position = 0.76
    ramp.color_ramp.elements[1].color = (*srgb_to_lin("#196D86"), 1.0)
    nt.links.new(n_col.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    # Oleaje multi-escala (Swell + Chop + Rizado fino)
    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 0.14
    n1.inputs["Detail"].default_value = 5.0
    n1.inputs["Roughness"].default_value = 0.52
    nt.links.new(mapping.outputs["Vector"], n1.inputs["Vector"])

    n2 = nt.nodes.new("ShaderNodeTexNoise")
    n2.inputs["Scale"].default_value = 0.75
    n2.inputs["Detail"].default_value = 7.0
    n2.inputs["Roughness"].default_value = 0.60
    nt.links.new(mapping.outputs["Vector"], n2.inputs["Vector"])

    mix_n = nt.nodes.new("ShaderNodeMix")
    mix_n.data_type = "FLOAT"
    mix_n.inputs["Factor"].default_value = 0.42
    nt.links.new(n1.outputs["Fac"], mix_n.inputs[2])
    nt.links.new(n2.outputs["Fac"], mix_n.inputs[3])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.22
    bump.inputs["Distance"].default_value = 0.10
    nt.links.new(mix_n.outputs[0], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Metallic"].default_value = 0.04
    bsdf.inputs["Roughness"].default_value = 0.09
    bsdf.inputs["IOR"].default_value = 1.333
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.75
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.45
        bsdf.inputs["Coat Roughness"].default_value = 0.04

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    m.diffuse_color = (*srgb_to_lin("#12556E"), 1.0)
    return m


def make_florida_concrete_mat():
    """Hormigon calizo claro de Florida con juntas de dilatacion y rodadura sutil."""
    m = bpy.data.materials.new("FL_Concrete_Wharf")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    geom = nt.nodes.new("ShaderNodeNewGeometry")

    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.offset = 0.0
    brick.inputs["Scale"].default_value = 0.12
    brick.inputs["Mortar Size"].default_value = 0.005
    brick.inputs["Mortar Smooth"].default_value = 0.30
    brick.inputs["Color1"].default_value = (*srgb_to_lin("#CBC7BE"), 1.0)
    brick.inputs["Color2"].default_value = (*srgb_to_lin("#C0BCB2"), 1.0)
    brick.inputs["Mortar"].default_value = (*srgb_to_lin("#8F8C84"), 1.0)
    nt.links.new(geom.outputs["Position"], brick.inputs["Vector"])

    n_weath = nt.nodes.new("ShaderNodeTexNoise")
    n_weath.inputs["Scale"].default_value = 0.028
    n_weath.inputs["Detail"].default_value = 6.0
    n_weath.inputs["Roughness"].default_value = 0.62
    nt.links.new(geom.outputs["Position"], n_weath.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (*srgb_to_lin("#B2ADA2"), 1.0)
    ramp.color_ramp.elements[1].position = 0.78
    ramp.color_ramp.elements[1].color = (*srgb_to_lin("#DEDAD0"), 1.0)
    nt.links.new(n_weath.outputs["Fac"], ramp.inputs["Fac"])

    mix_c = nt.nodes.new("ShaderNodeMix")
    mix_c.data_type = "RGBA"
    mix_c.blend_type = "MULTIPLY"
    mix_c.inputs["Factor"].default_value = 0.28
    nt.links.new(brick.outputs["Color"], mix_c.inputs[6])
    nt.links.new(ramp.outputs["Color"], mix_c.inputs[7])
    nt.links.new(mix_c.outputs[2], bsdf.inputs["Base Color"])

    n_grain = nt.nodes.new("ShaderNodeTexNoise")
    n_grain.inputs["Scale"].default_value = 1.15
    n_grain.inputs["Detail"].default_value = 6.0
    nt.links.new(geom.outputs["Position"], n_grain.inputs["Vector"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.08
    bump.inputs["Distance"].default_value = 0.02
    nt.links.new(n_grain.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Roughness"].default_value = 0.82
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.28
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    m.diffuse_color = (*srgb_to_lin("#C5C1B8"), 1.0)
    return m


def make_florida_flatwoods_mat():
    """Suelo subtropical de Merritt Island (verde pinar + matorral + arena costera)."""
    m = bpy.data.materials.new("FL_Merritt_Flatwoods")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    geom = nt.nodes.new("ShaderNodeNewGeometry")

    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 0.010
    n1.inputs["Detail"].default_value = 6.0
    n1.inputs["Roughness"].default_value = 0.62
    nt.links.new(geom.outputs["Position"], n1.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (*srgb_to_lin("#263D22"), 1.0)
    e_mid = ramp.color_ramp.elements.new(0.55)
    e_mid.color = (*srgb_to_lin("#425A2E"), 1.0)
    ramp.color_ramp.elements[2].position = 0.82
    ramp.color_ramp.elements[2].color = (*srgb_to_lin("#73744A"), 1.0)
    nt.links.new(n1.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    n2 = nt.nodes.new("ShaderNodeTexNoise")
    n2.inputs["Scale"].default_value = 0.65
    n2.inputs["Detail"].default_value = 7.0
    nt.links.new(geom.outputs["Position"], n2.inputs["Vector"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.42
    bump.inputs["Distance"].default_value = 0.14
    nt.links.new(n2.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Roughness"].default_value = 0.92
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    m.diffuse_color = (*srgb_to_lin("#3A5229"), 1.0)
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
            @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
            @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
        )
        ret = bmesh.ops.create_cube(self.bm, size=1.0, matrix=m)
        self._tag(ret["verts"], mat)

    def prism_xy(self, pts_xy, z0, z1, mat):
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

    def cyl(self, center, radius, depth, axis, mat, segs=16, smooth=True):
        m = Matrix.Translation(Vector(center))
        if axis == "X":
            m = m @ Matrix.Rotation(math.pi * 0.5, 4, "Y")
        elif axis == "Y":
            m = m @ Matrix.Rotation(math.pi * 0.5, 4, "X")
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

    def cone(self, center, r1, r2, depth, mat, segs=12, smooth=True):
        m = Matrix.Translation(Vector(center))
        ret = bmesh.ops.create_cone(
            self.bm,
            cap_ends=True,
            cap_tris=False,
            segments=segs,
            radius1=r1,
            radius2=r2,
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
# 3. ENTORNO ATMOSFERICO Y LUCES DE FLORIDA (00_ENVIRONMENT_FLORIDA)
# ==============================================================================
def build_florida_environment():
    col_env = get_or_create_collection("00_ENVIRONMENT_FLORIDA")
    scene = bpy.context.scene

    # Configuracion EEVEE 5.1 Raytracing + Cielo HDRI 2K Pure Sky + Perspectiva Aerea (Mist)
    epk.configure_eevee_photoreal(scene, render_samples=48, viewport_samples=24)
    epk.setup_photoreal_sky_and_mist(
        scene,
        world_name="FL_SpaceCoast_Morning_Sky",
        hdri_key="sky_florida_partly_cloudy",
        sun_azimuth_deg=-138.0,
        sun_elev_deg=34.0,
        sun_energy=4.2,
        hdri_strength=1.08,
        hdri_rot_z_deg=24.0,
        exposure=-0.32,
        mist_start=240.0,
        mist_depth=3400.0,
        mist_strength=0.38,
        mist_color_hex="#BDD3E4",
        sun_col_name="00_ENVIRONMENT_FLORIDA",
    )
    return col_env


def add_hangar_interior_lights(barge_master, col_env):
    """Focos calidos direccionales interiores dentro del hangar arqueado de YTML."""
    for idx, y_pos in enumerate([7.0, 19.0, 31.0, 43.0, 55.0, 65.0]):
        for side_lbl, x_pos, aim_y in [("Port", -7.5, -0.55), ("Stbd", 7.5, 0.55)]:
            ld = bpy.data.lights.new(f"YTML_IntLight_{idx}_{side_lbl}", type="SPOT")
            ld.energy = 2800.0
            ld.color = (1.0, 0.84, 0.60)
            ld.spot_size = math.radians(120.0)
            ld.spot_blend = 0.50
            ld.shadow_soft_size = 0.55
            if hasattr(ld, "use_shadow"):
                ld.use_shadow = True
            if hasattr(ld, "use_custom_distance"):
                ld.use_custom_distance = True
                ld.cutoff_distance = 18.5
            lo = bpy.data.objects.new(f"YTML_IntLight_{idx}_{side_lbl}", ld)
            col_env.objects.link(lo)
            lo.parent = barge_master
            lo.location = (x_pos, y_pos, 7.15)
            lo.rotation_euler = (0.0, aim_y, 0.0)


def enhance_roller_door_material(door_obj):
    """Textura de lamas metalicas horizontales en la puerta enrollable de popa."""
    m = bpy.data.materials.new("YTML_RollerDoor_Ribbed_FL")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tc = nt.nodes.new("ShaderNodeTexCoord")

    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "Z"
    wave.wave_profile = "SAW"
    wave.inputs["Scale"].default_value = 34.0

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.15
    ramp.color_ramp.elements[0].color = (*srgb_to_lin("#353C45"), 1.0)
    ramp.color_ramp.elements[1].position = 0.85
    ramp.color_ramp.elements[1].color = (*srgb_to_lin("#58616B"), 1.0)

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
    m.diffuse_color = (*srgb_to_lin("#48505A"), 1.0)

    door_obj.data.materials.clear()
    door_obj.data.materials.append(m)


# ==============================================================================
# 4. TERMINAL PORTUARIA DE FLORIDA — DARSENA RO-RO Y ENTORNO MERRITT ISLAND
# ==============================================================================
def build_florida_port_terminal(mats):
    col_port = get_or_create_collection("01_FLORIDA_PORT_TERMINAL")
    root = bpy.data.objects.new("Florida_RoRo_Terminal_Root", None)
    col_port.objects.link(root)

    # 1) Superficie de agua continua hasta el horizonte (Z = 0.0) + lecho marino
    mb_w = MeshBuilder(mats["water"])
    mb_w.box(-2800.0, 2800.0, -1600.0, 3200.0, -0.05, 0.0, mats["water"])
    mb_w.finish("FL_SpaceCoast_Water_Surface", col_port, parent=root)

    mb_sb = MeshBuilder(mats["seabed"])
    mb_sb.box(-2800.0, 2800.0, -1600.0, 3200.0, -5.0, -4.6, mats["seabed"])
    mb_sb.finish("FL_Basin_Seabed", col_port, parent=root)

    # 2) Muelle Principal Ro-Ro de Florida + Brazo Espigon de Estribor (Darsena en L)
    #    - Cantil principal en Y = QUAY_Y (-3.80 m) de X = -92 m a X = +112 m
    #    - Espigon de servicio de estribor en X in [+44.0, +72.0], Y in [-3.80, +94.0]
    #      (deja 57.8 m libres entre duques de alba de babor X=-13.8 y espigon X=+44.0,
    #       alojando YTML en X=[-11,+11] y remolcador SIGNET LIGHTNING a estribor en X=+18.2!)
    mb_wharf = MeshBuilder(mats["concrete_apron"])
    wharf_poly = [
        (-92.0, -195.0),
        (112.0, -195.0),
        (112.0, -3.80),
        (72.0, -3.80),
        (72.0, 94.0),
        (44.0, 94.0),
        (44.0, QUAY_Y),
        (-92.0, QUAY_Y),
    ]
    mb_wharf.prism_xy(wharf_poly, 3.05, DOCK_Z, mats["concrete_apron"])
    mb_wharf.prism_xy(wharf_poly, -4.20, 3.05, mats["concrete_wall"])

    # Borde perimetral de escollera caliza (riprap) en costado oeste del muelle y este del espigon
    riprap_west = [
        (-104.0, -195.0), (-92.0, -195.0), (-92.0, QUAY_Y), (-102.0, -10.0),
    ]
    mb_wharf.prism_xy(riprap_west, -2.5, 2.75, mats["riprap_stone"])
    riprap_east = [
        (72.0, -3.80), (84.0, -3.80), (80.0, 96.0), (72.0, 94.0),
    ]
    mb_wharf.prism_xy(riprap_east, -2.5, 2.65, mats["riprap_stone"])

    # Corredor Ro-Ro de carga pesada pintado sobre el hormigon (X in [-9.2, +9.2], Y in [-142, -5.8])
    mb_wharf.box(-8.8, 8.8, -142.0, -5.8, DOCK_Z + 0.004, DOCK_Z + 0.009, mats["apron_heavy_lane"])
    # Lineas amarillas dobles laterales de seguridad del corredor Ro-Ro
    for sx in (-8.5, 8.5):
        mb_wharf.box(sx - 0.18, sx + 0.18, -142.0, -6.0, DOCK_Z + 0.009, DOCK_Z + 0.014, mats["safety_yellow"])
    # Linea discontinua blanca de eje central (guia para SPMTs)
    for y_dash in range(-138, -8, 6):
        mb_wharf.box(-0.14, 0.14, y_dash, y_dash + 3.2, DOCK_Z + 0.009, DOCK_Z + 0.014, mats["road_white"])
    # Franja cebra amarillo/negro de precaucion en umbral de rampa (Y = -6.8..-5.8)
    for xi in range(-8, 8):
        mk = "safety_yellow" if (xi % 2 == 0) else "dark_steel"
        mb_wharf.box(xi + 0.02, xi + 0.98, -6.9, -5.8, DOCK_Z + 0.009, DOCK_Z + 0.014, mats[mk])

    # Marcas de rodadura de neumaticos SPMT (suaves)
    mb_wharf.box(-4.2, -2.5, -138.0, -6.9, DOCK_Z + 0.009, DOCK_Z + 0.012, mats["apron_wear"])
    mb_wharf.box(2.5, 4.2, -138.0, -6.9, DOCK_Z + 0.009, DOCK_Z + 0.012, mats["apron_wear"])

    mb_wharf.finish("FL_RoRo_Wharf_And_Jetty", col_port, parent=root)

    # 3) Cantil, Defensas, Bolardos, Cabos de Amarre y Duques de Alba (Mooring Dolphins) a Babor
    mb_mar = MeshBuilder(mats["concrete_curb"])
    # Bordillo de seguridad dejando vano limpio de X in [-8.2, +8.2] para la rampa Ro-Ro
    mb_mar.box(-92.0, -8.2, QUAY_Y, QUAY_Y - 0.55, DOCK_Z, DOCK_Z + 0.18, mats["concrete_curb"])
    mb_mar.box(8.2, 44.0, QUAY_Y, QUAY_Y - 0.55, DOCK_Z, DOCK_Z + 0.18, mats["concrete_curb"])
    mb_mar.box(44.0, 44.55, QUAY_Y, 94.0, DOCK_Z, DOCK_Z + 0.18, mats["concrete_curb"])

    # Defensas cilindricas negras a lo largo del cantil y del espigon de estribor
    for xf in list(range(-86, -8, 8)) + list(range(10, 42, 8)):
        mb_mar.cyl((xf, QUAY_Y + 0.30, 2.35), 0.34, 2.10, "Z", mats["rubber_black"], segs=12)
        mb_mar.box(xf - 0.18, xf + 0.18, QUAY_Y - 0.05, QUAY_Y + 0.32, 3.20, 3.38, mats["dark_steel"])
    for yf in range(4, 92, 10):
        mb_mar.cyl((43.68, yf, 2.35), 0.34, 2.10, "Z", mats["rubber_black"], segs=12)
        mb_mar.box(43.68, 44.05, yf - 0.18, yf + 0.18, 3.20, 3.38, mats["dark_steel"])

    # Bolardos dobles amarillos en el muelle y espigon
    for xb in [-78, -62, -46, -30, -16, -9.8, 9.8, 18, 30, 40]:
        mb_mar.box(xb - 0.65, xb + 0.65, QUAY_Y - 1.25, QUAY_Y - 0.40, DOCK_Z, DOCK_Z + 0.15, mats["dark_steel"])
        mb_mar.cyl((xb - 0.32, QUAY_Y - 0.82, DOCK_Z + 0.44), 0.16, 0.60, "Z", mats["safety_yellow"], segs=12)
        mb_mar.cyl((xb + 0.32, QUAY_Y - 0.82, DOCK_Z + 0.44), 0.16, 0.60, "Z", mats["safety_yellow"], segs=12)
    for yb in [14, 34, 54, 74, 88]:
        mb_mar.box(44.45, 45.35, yb - 0.65, yb + 0.65, DOCK_Z, DOCK_Z + 0.15, mats["dark_steel"])
        mb_mar.cyl((44.90, yb - 0.32, DOCK_Z + 0.44), 0.16, 0.60, "Z", mats["safety_yellow"], segs=12)
        mb_mar.cyl((44.90, yb + 0.32, DOCK_Z + 0.44), 0.16, 0.60, "Z", mats["safety_yellow"], segs=12)

    # 3 Duques de Alba (Mooring Dolphins) en el costado de BABOR (X = -14.8 m, holgura > 1.7 m al casco)
    dolphin_ys = [16.0, 44.0, 72.0]
    dx = -14.8
    for dy in dolphin_ys:
        # 4 pilotes inclinados de acero galvanizado + dado cilindrico de hormigon armado
        for px, py in [(-1.4, -1.4), (1.4, -1.4), (1.4, 1.4), (-1.4, 1.4)]:
            mb_mar.cyl((dx + px, dy + py, 0.4), 0.32, 6.2, "Z", mats["dark_steel"], segs=10)
        mb_mar.cyl((dx, dy, 2.70), 2.35, 1.65, "Z", mats["concrete_apron"], segs=18)
        mb_mar.cyl((dx, dy, 3.55), 2.40, 0.12, "Z", mats["concrete_curb"], segs=18)
        # Defensa de goma mirando hacia la barcaza (+X)
        mb_mar.box(dx + 2.15, dx + 2.65, dy - 1.25, dy + 1.25, 1.50, 3.65, mats["rubber_black"])
        # Bita de amarre amarilla superior + baliza blanca/ambar
        mb_mar.cyl((dx - 0.4, dy, 4.00), 0.24, 0.85, "Z", mats["safety_yellow"], segs=12)
        mb_mar.cyl((dx - 1.5, dy, 4.60), 0.08, 2.0, "Z", mats["galv_steel"], segs=8)
        mb_mar.cyl((dx - 1.5, dy, 5.70), 0.18, 0.25, "Z", mats["beacon_amber"], segs=10)

    # Pasarela metalica elevada (catwalk) con barandillas amarillas uniendo el muelle con los 3 duques de alba
    cw_x = -15.4
    mb_mar.box(cw_x - 0.70, cw_x + 0.70, QUAY_Y, 72.0, 3.50, 3.72, mats["galv_steel"])
    for side_x in (cw_x - 0.68, cw_x + 0.68):
        mb_mar.box(side_x - 0.04, side_x + 0.04, QUAY_Y, 72.0, 4.55, 4.62, mats["safety_yellow"])
        mb_mar.box(side_x - 0.03, side_x + 0.03, QUAY_Y, 72.0, 4.10, 4.16, mats["safety_yellow"])
        for yp in range(-2, 74, 4):
            mb_mar.box(side_x - 0.04, side_x + 0.04, yp - 0.04, yp + 0.04, 3.72, 4.62, mats["galv_steel"])

    # Cabos de amarre tensos (popa al muelle + costados babor a los duques de alba + remolcador a estribor)
    mb_mar.beam((-16.0, QUAY_Y - 0.82, DOCK_Z + 0.48), (-10.8, 3.0, DOCK_Z + 0.55), 0.08, 0.08, mats["hawser_rope"])
    mb_mar.beam((-9.8, QUAY_Y - 0.82, DOCK_Z + 0.48), (-10.8, 9.0, DOCK_Z + 0.55), 0.08, 0.08, mats["hawser_rope"])
    mb_mar.beam((18.0, QUAY_Y - 0.82, DOCK_Z + 0.48), (10.8, 3.0, DOCK_Z + 0.55), 0.08, 0.08, mats["hawser_rope"])
    mb_mar.beam((9.8, QUAY_Y - 0.82, DOCK_Z + 0.48), (10.8, 9.0, DOCK_Z + 0.55), 0.08, 0.08, mats["hawser_rope"])
    for dy in dolphin_ys:
        mb_mar.beam((dx - 0.4, dy, 4.05), (-10.8, dy - 3.5, DOCK_Z + 0.55), 0.08, 0.08, mats["hawser_rope"])
        mb_mar.beam((dx - 0.4, dy, 4.05), (-10.8, dy + 3.5, DOCK_Z + 0.55), 0.08, 0.08, mats["hawser_rope"])
    # Cabos del remolcador SIGNET LIGHTNING a estribor (X=+18.8, Y=+34.0) hacia el espigon (+44.9) y popa
    mb_mar.beam((30.0, QUAY_Y - 0.82, DOCK_Z + 0.48), (18.8, 15.5, 2.45), 0.08, 0.08, mats["hawser_rope"])
    mb_mar.beam((44.9, 34.0, DOCK_Z + 0.48), (24.4, 34.0, 2.55), 0.08, 0.08, mats["hawser_rope"])

    # Faro/Torreta de balizamiento costero en la punta del espigon de estribor (X=+58, Y=+90)
    mb_mar.cyl((58.0, 90.0, DOCK_Z + 0.6), 1.6, 1.2, "Z", mats["concrete_curb"], segs=14)
    mb_mar.cyl((58.0, 90.0, DOCK_Z + 6.5), 0.45, 11.2, "Z", mats["spacex_white"], segs=12)
    mb_mar.cyl((58.0, 90.0, DOCK_Z + 10.5), 0.50, 1.8, "Z", mats["beacon_green"], segs=12)
    mb_mar.cyl((58.0, 90.0, DOCK_Z + 12.4), 0.36, 0.75, "Z", mats["beacon_green"], segs=12)

    # Balizas maritimas USCG en el canal de navegacion (verde a babor, roja a estribor)
    for bx, by, mk in [(-46.0, 118.0, "beacon_green"), (36.0, 145.0, "beacon_red"), (-85.0, 185.0, "beacon_green"), (22.0, 225.0, "beacon_red")]:
        mb_mar.cyl((bx, by, 1.8), 0.28, 7.0, "Z", mats["dark_steel"], segs=10)
        mb_mar.box(bx - 0.9, bx + 0.9, by - 0.12, by + 0.12, 3.8, 5.4, mats[mk])
        mb_mar.cyl((bx, by, 5.75), 0.22, 0.35, "Z", mats[mk], segs=10)

    mb_mar.finish("FL_Quay_Dolphins_And_Mooring", col_port, parent=root)

    # 4) Terreno Subtropical de Merritt Island + Calzada Pesada hacia KSC / Roberts Rd + Islas Opuestas
    mb_land = MeshBuilder(mats["florida_ground"])
    # Masa terrestre principal sur/este/oeste detras de la terminal (se extiende hasta horizonte)
    south_land = [
        (-2600.0, -1550.0),
        (2600.0, -1550.0),
        (2600.0, 480.0),
        (460.0, 220.0),
        (112.0, -3.80),
        (112.0, -195.0),
        (-92.0, -195.0),
        (-104.0, -12.0),
        (-360.0, -110.0),
        (-1250.0, -180.0),
        (-2600.0, -320.0),
    ]
    mb_land.prism_xy(south_land, -2.0, 3.25, mats["florida_ground"])
    # Hombros de arena caliza clara de Florida rodeando la plataforma de hormigon
    mb_land.box(-145.0, 165.0, -235.0, -192.0, 3.26, 3.42, mats["limestone_sand"])
    mb_land.box(108.0, 165.0, -235.0, -10.0, 3.26, 3.42, mats["limestone_sand"])
    mb_land.box(-145.0, -90.0, -235.0, -28.0, 3.26, 3.42, mats["limestone_sand"])

    # Gran carretera pesada asfaltada saliendo hacia el Oeste/Sur-Oeste rumbo a Roberts Rd / LC-39A
    mb_land.box(-1800.0, -88.0, -162.0, -140.0, 3.36, 3.52, mats["asphalt"])
    mb_land.box(-1800.0, -88.0, -151.3, -150.7, 3.52, 3.54, mats["safety_yellow"])
    mb_land.box(-1800.0, -88.0, -160.8, -160.5, 3.52, 3.54, mats["road_white"])
    mb_land.box(-1800.0, -88.0, -141.5, -141.2, 3.52, 3.54, mats["road_white"])
    # Enlace asfaltado curvo/oblicuo conectando el corredor de la explanada (Y=-142) con la carretera
    road_link = [
        (-92.0, -162.0), (14.0, -162.0), (14.0, -140.0), (-92.0, -140.0),
    ]
    mb_land.prism_xy(road_link, 3.44, 3.515, mats["asphalt"])

    # Orilla opuesta / Islas de marisma de Merritt Island al Norte (Y = 260..2800 m)
    north_islands = [
        (-2600.0, 290.0),
        (-420.0, 260.0),
        (-140.0, 295.0),
        (90.0, 335.0),
        (360.0, 385.0),
        (1200.0, 560.0),
        (2600.0, 950.0),
        (2600.0, 2900.0),
        (-2600.0, 2900.0),
    ]
    mb_land.prism_xy(north_islands, -3.5, 2.85, mats["florida_ground"])
    # Isla de manglar/marisma en primer plano medio-izquierdo (le da profundidad organica de Florida!)
    marsh_isle = [
        (-360.0, 155.0), (-210.0, 142.0), (-155.0, 178.0),
        (-195.0, 224.0), (-340.0, 212.0), (-395.0, 185.0),
    ]
    mb_land.prism_xy(marsh_isle, -2.5, 1.95, mats["florida_ground"])
    # Orilla arenosa clara en la isla de marisma y ribera norte
    mb_land.prism_xy(
        [(-365.0, 150.0), (-205.0, 136.0), (-148.0, 178.0), (-195.0, 228.0), (-345.0, 216.0), (-402.0, 185.0)],
        -1.0, 0.55, mats["limestone_sand"]
    )
    mb_land.prism_xy(
        [(-900.0, 268.0), (-420.0, 250.0), (-140.0, 286.0), (90.0, 326.0), (360.0, 376.0),
         (360.0, 392.0), (90.0, 342.0), (-140.0, 302.0), (-420.0, 266.0), (-900.0, 286.0)],
        -1.0, 0.70, mats["limestone_sand"]
    )
    mb_land.finish("FL_MerrittIsland_Terrain_And_Roads", col_port, parent=root)

    # 5) Vegetacion Subtropical 3D de Florida (Palmeras Sabal + Pinar + Matorral Costero)
    build_florida_vegetation(col_port, root, mats)

    # 6) Hitos Lejanos de la Costa Espacial en el Horizonte (Puente/Calzada + Silueta VAB lejana)
    mb_far = MeshBuilder(mats["concrete_apron"])
    # Puente/calzada costera de Florida cruzando la laguna a lo lejos (Y = 720 m)
    mb_far.box(-1400.0, 1200.0, 712.0, 728.0, 5.5, 7.6, mats["concrete_apron"])
    for px in range(-1200, 1100, 55):
        mb_far.box(px - 1.4, px + 1.4, 714.0, 726.0, -2.0, 5.5, mats["concrete_wall"])
    # Silueta lejana del VAB de KSC en la orilla norte (-460, 1180) — ancla inequivoca de Florida!
    vab_x, vab_y = -440.0, 1120.0
    mb_far.box(vab_x - 78.0, vab_x + 78.0, vab_y - 68.0, vab_y + 68.0, 2.8, 160.0, mats["spacex_white"])
    mb_far.box(vab_x - 24.0, vab_x + 24.0, vab_y - 68.8, vab_y - 67.5, 10.0, 148.0, mats["dark_steel"])
    mb_far.box(vab_x - 108.0, vab_x - 76.0, vab_y - 45.0, vab_y + 45.0, 2.8, 64.0, mats["spacex_white"])
    mb_far.finish("FL_Distant_SpaceCoast_Landmarks", col_port, parent=root)

    return col_port, root


def build_florida_vegetation(col, parent, mats):
    """Genera bosques reales de Slash Pine, Live Oak/Scrub, juncos y Palmeras Sabal vía Geometry Nodes."""
    rng = random.Random(202612)
    fol_lib = epk.build_florida_foliage_library("_LIB_FL_Port_Vegetation")

    pine_pts = []
    scrub_pts = []
    grass_pts = []

    def add_tree(px, py, z0, scale_mul=1.0):
        c = rng.random()
        if c < 0.48:
            pine_pts.append((px, py, z0, rng.uniform(0.78, 1.22) * scale_mul))
        else:
            scrub_pts.append((px, py, z0, rng.uniform(0.85, 1.38) * scale_mul))

    # Isla de marisma en primer plano medio-izquierdo (matorral + juncos costeros en borde)
    for _ in range(135):
        px = rng.uniform(-375.0, -165.0)
        py = rng.uniform(150.0, 216.0)
        add_tree(px, py, 1.88, scale_mul=0.82)
    for _ in range(210):
        px = rng.uniform(-390.0, -152.0)
        py = rng.uniform(142.0, 222.0)
        grass_pts.append((px, py, 1.15 if (py < 156.0 or py > 210.0) else 1.88, rng.uniform(1.1, 2.2)))

    # Orilla norte opuesta (denso bosque subtropical de Merritt Island hasta el horizonte)
    for _ in range(2400):
        px = rng.uniform(-1100.0, 1050.0)
        y_edge = 285.0 + max(0.0, (px + 200.0) * 0.22)
        py = rng.uniform(y_edge + 6.0, y_edge + 480.0)
        add_tree(px, py, 2.80, scale_mul=1.22)
    for _ in range(520):
        px = rng.uniform(-900.0, 820.0)
        y_edge = 285.0 + max(0.0, (px + 200.0) * 0.22)
        py = rng.uniform(y_edge - 4.0, y_edge + 26.0)
        grass_pts.append((px, py, 1.45, rng.uniform(1.4, 2.6)))

    # Franja verde detras de la terminal (Sur/Oeste/Este, bosque tupido sobre tierra firme)
    for _ in range(2200):
        zone = rng.random()
        if zone < 0.36:
            px = rng.uniform(138.0, 680.0)
            y_shore_e = -3.8 + (px - 112.0) * (223.8 / 348.0) - 12.0
            py = rng.uniform(-420.0, y_shore_e)
        elif zone < 0.64:
            px = rng.uniform(-620.0, -118.0)
            y_shore_w = -12.0 + (px + 104.0) * (98.0 / 256.0) - 12.0
            if y_shore_w <= -130.0:
                continue
            py = rng.uniform(-130.0, y_shore_w)
        else:
            px = rng.uniform(-760.0, 620.0)
            py = rng.uniform(-680.0, -204.0)
        add_tree(px, py, 3.22, scale_mul=1.12)

    # Juncos/matorral bajo en borde de escollera y orillas
    for _ in range(260):
        px = rng.uniform(128.0, 420.0)
        y_shore_e = -3.8 + (px - 112.0) * (223.8 / 348.0) - 6.0
        grass_pts.append((px, y_shore_e + rng.uniform(-14.0, 2.0), 3.18, rng.uniform(1.2, 2.1)))

    epk.scatter_vegetation_geonodes("FL_Foliage_SlashPines_GN", pine_pts, fol_lib["pines"], col, parent=parent, seed=11)
    epk.scatter_vegetation_geonodes("FL_Foliage_LiveOakScrub_GN", scrub_pts, fol_lib["scrub"], col, parent=parent, seed=22)
    epk.scatter_vegetation_geonodes("FL_Foliage_MarshGrass_GN", grass_pts, fol_lib["grass"], col, parent=parent, seed=33)

    # Palmeras Sabal de Florida reales (20 frondas pinnadas HD por ejemplar, instanciadas)
    palm_spots = [
        (94.0, -28.0, DOCK_Z), (98.0, -42.0, DOCK_Z), (98.0, -58.0, DOCK_Z),
        (98.0, -74.0, DOCK_Z), (98.0, -90.0, DOCK_Z), (98.0, -106.0, DOCK_Z),
        (86.0, -120.0, DOCK_Z), (68.0, -120.0, DOCK_Z), (50.0, -120.0, DOCK_Z),
        (-96.0, -24.0, 3.25), (-98.0, -44.0, 3.25), (-98.0, -66.0, 3.25),
        (-98.0, -88.0, 3.25), (-98.0, -110.0, 3.25), (-118.0, -132.0, 3.25),
        (-138.0, -132.0, 3.25), (-160.0, -132.0, 3.25), (-118.0, -172.0, 3.25),
        (-142.0, -172.0, 3.25), (-168.0, -172.0, 3.25),
        (65.0, 8.0, DOCK_Z), (67.0, 20.0, DOCK_Z), (66.0, 34.0, DOCK_Z),
        (67.0, 48.0, DOCK_Z), (66.0, 62.0, DOCK_Z), (67.0, 76.0, DOCK_Z),
        (65.0, 86.0, DOCK_Z),
        (-225.0, 158.0, 1.90), (-248.0, 165.0, 1.90), (-272.0, 160.0, 1.90),
        (-195.0, 174.0, 1.90), (-305.0, 172.0, 1.90),
    ]
    palm_pts = [(px, py, pz, rng.uniform(0.88, 1.16)) for (px, py, pz) in palm_spots]
    epk.scatter_vegetation_geonodes("FL_Sabal_Palms_GN", palm_pts, fol_lib["palms"], col, parent=parent, seed=44)


# ==============================================================================
# 5. ARQUITECTURA SPACEX FLORIDA Y PROPS PORTUARIOS (02_FLORIDA_BUILDINGS_PROPS)
# ==============================================================================
def build_spacex_florida_ops_building(col, parent, mats):
    """
    Nave moderna de Operaciones Marinas SpaceX Florida con detalles arquitectonicos reales:
    chapa corrugada PBR, portones enrollables con marco y bolardos, muro cortina con montantes
    de aluminio 3D, bajantes pluviales, unidades HVAC detalladas con ventiladores y pasarela.
    """
    mb = MeshBuilder(mats["spacex_black"])
    # Cuerpo principal: 38 m ancho (X) x 74 m largo (Y) x 14.5 m alto
    mb.box(-19.0, 19.0, -37.0, 37.0, 0.0, 6.6, mats["spacex_black"])
    mb.box(-19.0, 19.0, -37.0, 37.0, 6.6, 14.4, mats["spacex_white"])
    # Cornisa superior oscura con peto perimetral y cubierta TPO remetida
    mb.box(-19.4, 19.4, -37.4, 37.4, 14.4, 15.15, mats["dark_steel"])
    mb.box(-18.6, 18.6, -36.6, 36.6, 15.05, 15.22, mats["roof_tpo"])
    # Franjas arquitectonicas azul/gris SpaceX en fachada oeste y sur
    mb.box(-19.14, -18.95, -36.8, 36.8, 6.35, 6.82, mats["spacex_blue"])
    mb.box(-19.14, -18.95, -36.8, 36.8, 13.65, 14.10, mats["spacex_blue"])
    # 3 grandes portones industriales enrollables con marco metalico, marquesina y bolardos amarillos
    for dy in (-22.0, 0.0, 22.0):
        mb.box(-19.16, -18.80, dy - 4.2, dy + 4.2, 0.0, 6.0, mats["door_grey"])
        mb.box(-19.34, -18.80, dy - 4.55, dy - 4.2, 0.0, 6.35, mats["dark_steel"])
        mb.box(-19.34, -18.80, dy + 4.2, dy + 4.55, 0.0, 6.35, mats["dark_steel"])
        mb.box(-19.95, -18.80, dy - 4.65, dy + 4.65, 6.10, 6.42, mats["dark_steel"])
        for by in (dy - 4.85, dy + 4.85):
            mb.cyl((-19.75, by, 0.65), 0.14, 1.30, "Z", mats["safety_yellow"], segs=10)
    # Pilastras estructurales exteriores + bajantes pluviales
    for dy in range(-36, 37, 12):
        mb.box(-19.28, -18.85, dy - 0.30, dy + 0.30, 0.0, 14.4, mats["dark_steel"])
        mb.cyl((19.18, dy, 7.2), 0.12, 14.4, "Z", mats["dark_steel"], segs=8)
    # Rejilla de 2x6 unidades HVAC detalladas con ventiladores y conductos en cubierta
    idx_hv = mb._idx(mats["hvac_silver"])
    idx_dk = mb._idx(mats["dark_steel"])
    for hx in (-7.5, 7.5):
        for hy in (-25.0, -15.0, -5.0, 5.0, 15.0, 25.0):
            epk.add_detailed_hvac_unit(mb.bm, hx, hy, 15.22, sx=3.8, sy=2.8, sz=1.35, mat_body=idx_hv, mat_dark=idx_dk)
    # Conducto colector longitudinal en cubierta + escalera de acceso de mantenimiento
    mb.box(-0.7, 0.7, -28.0, 28.0, 15.30, 15.95, mats["galv_steel"])

    # Modulo de Oficinas y Control Portuario Acristalado (2 plantas + muro cortina con montantes 3D)
    mb.box(-19.2, -2.0, 37.0, 49.5, 0.0, 10.6, mats["spacex_black"])
    mb.box(-19.28, -19.05, 37.8, 48.7, 1.3, 9.7, mats["glass_dark"])
    mb.box(-18.4, -2.8, 49.42, 49.68, 1.3, 9.7, mats["glass_dark"])
    # Montantes verticales de aluminio en muro cortina (rompen el bloque liso de vidrio!)
    for my in range(38, 49, 2):
        mb.box(-19.38, -19.15, my - 0.08, my + 0.08, 1.2, 10.5, mats["dark_steel"])
    for mx in range(-18, -2, 2):
        mb.box(mx - 0.08, mx + 0.08, 49.40, 49.76, 1.2, 10.5, mats["dark_steel"])
    mb.box(-19.55, -1.8, 36.8, 49.9, 5.2, 5.7, mats["spacex_white"])
    mb.box(-20.45, -1.5, 36.8, 50.8, 10.5, 11.15, mats["spacex_white"])
    mb.cyl((-10.5, 43.0, 13.8), 0.14, 5.5, "Z", mats["galv_steel"], segs=10)
    mb.box(-11.2, -9.8, 42.3, 43.7, 16.4, 16.7, mats["spacex_white"])

    return mb.finish(
        "FL_SpaceX_Marine_Ops_Hangar",
        col,
        parent=parent,
        loc=(64.0, -74.0, DOCK_Z),
        rot=(0.0, 0.0, 0.0),
    )


def build_mobile_crane_spacex(col, parent, mats):
    """Grua movil hidraulica fotorrealista estilo Liebherr LTM SpaceX."""
    return epk.build_photoreal_mobile_crane(
        "FL_SpaceX_Mobile_Crane",
        col,
        parent,
        loc=(-72.0, -48.0, DOCK_Z),
        rot_z_deg=25.0,
    )


def build_cybertruck(name, col, parent, loc, rot_z, body_mat, mats):
    """Tesla Cybertruck refinado con ruedas/llantas, pasos de rueda y cristales Fresnel."""
    is_steel = (body_mat == mats.get("cyber_steel"))
    return epk.build_photoreal_cybertruck(name, col, parent, loc, rot_z, steel=is_steel, has_camera_rig=False)


def build_florida_buildings_and_props(mats):
    col_props = get_or_create_collection("02_FLORIDA_BUILDINGS_PROPS")
    root = bpy.data.objects.new("Florida_Buildings_Props_Root", None)
    col_props.objects.link(root)

    # 1) Nave moderna de Operaciones Marinas SpaceX Florida (Estribor)
    build_spacex_florida_ops_building(col_props, root, mats)

    # 2) Grua movil blanca/gris SpaceX estilo Liebherr LTM (Patio GSE Oeste)
    build_mobile_crane_spacex(col_props, root, mats)

    # 3) Barreras New Jersey reales (perfil trapezoidal escalonado) delimitando el corredor Ro-Ro
    bm_bar = bmesh.new()
    for side_x in (-12.4, 12.4):
        for y_b in range(-132, -16, 7):
            epk.add_jersey_barrier_mesh(bm_bar, side_x, y_b + 2.8, 0.0, length=5.6, rot_z=0.0, mat_concrete_idx=0, mat_stripe_idx=1)
    bmesh.ops.recalc_face_normals(bm_bar, faces=bm_bar.faces)
    me_bar = bpy.data.meshes.new("FL_RoRo_Jersey_Barriers")
    bm_bar.to_mesh(me_bar); bm_bar.free()
    me_bar.materials.append(mats["concrete_curb"])
    me_bar.materials.append(mats["safety_yellow"])
    ob_bar = bpy.data.objects.new("FL_RoRo_Jersey_Barriers", me_bar)
    col_props.objects.link(ob_bar); ob_bar.parent = root; ob_bar.location = (0.0, 0.0, DOCK_Z)

    # 4) Patio GSE Oeste: Contenedores ISO corrugados 3D instanciados + mastil Starlink
    iso_meshes = epk.build_iso_container_meshes()
    gse_containers = [
        (-48.0, -24.0, "40ft", "white", 0.02),
        (-48.0, -27.4, "40ft", "blue", -0.01),
        (-48.0, -30.8, "40ft", "grey",  0.03),
        (-68.0, -56.0, "40ft", "white", 0.0),
        (-68.0, -59.5, "40ft", "grey", -0.02),
        (-68.0, -63.0, "20ft", "blue",  0.04),
        ( 56.0,  18.0, "20ft", "white", math.pi * 0.5),
        ( 56.0,  28.5, "40ft", "grey",  math.pi * 0.5 + 0.02),
    ]
    for idx_c, (cx, cy, sz_k, col_k, rz) in enumerate(gse_containers):
        ob_c = bpy.data.objects.new(f"FL_ISO_Container_{idx_c:02d}", iso_meshes[(sz_k, col_k)])
        col_props.objects.link(ob_c); ob_c.parent = root
        ob_c.location = (cx, cy, DOCK_Z)
        ob_c.rotation_euler = (0.0, 0.0, rz)

    mb_gse = MeshBuilder(mats["galv_steel"])
    mb_gse.cyl((-42.0, -24.0, 6.0), 0.14, 12.0, "Z", mats["galv_steel"], segs=10)
    mb_gse.box(-42.6, -41.4, -24.6, -23.4, 12.0, 12.25, mats["spacex_white"])
    mb_gse.finish("FL_GSE_Starlink_Mast", col_props, parent=root, loc=(0.0, 0.0, DOCK_Z))

    # 5) Caseta de Control de Acceso / Seguridad con marco de ventana, marquesina y bolardos
    mb_gate = MeshBuilder(mats["spacex_white"])
    mb_gate.box(-98.0, -88.0, -138.0, -131.0, 0.0, 3.6, mats["spacex_white"])
    mb_gate.box(-98.25, -87.75, -138.25, -130.75, 3.6, 4.15, mats["spacex_black"])
    mb_gate.box(-97.5, -88.5, -138.15, -137.9, 1.2, 2.95, mats["glass_dark"])
    for mx in (-95.5, -93.0, -90.5):
        mb_gate.box(mx - 0.06, mx + 0.06, -138.20, -137.88, 1.2, 2.95, mats["dark_steel"])
    mb_gate.box(-95.0, -89.0, -162.5, -138.0, 6.8, 7.5, mats["spacex_white"])
    mb_gate.box(-95.2, -88.8, -162.7, -137.8, 7.5, 7.82, mats["spacex_blue"])
    for py in (-162.0, -139.0):
        mb_gate.cyl((-92.0, py, 3.4), 0.32, 6.8, "Z", mats["dark_steel"], segs=12)
        mb_gate.cyl((-92.0, py, 0.55), 0.44, 1.1, "Z", mats["safety_yellow"], segs=12)
    mb_gate.finish("FL_Security_Gatehouse", col_props, parent=root, loc=(0.0, 0.0, DOCK_Z))

    # 6) Torres de Iluminacion Portuarias detalladas (8 proyectores LED + plataforma)
    bm_lt = bmesh.new()
    for lx, ly in [(-78.0, -18.0), (46.0, -14.0), (-78.0, -118.0), (40.0, -118.0), (58.0, 56.0)]:
        epk.add_detailed_floodlight_tower(bm_lt, lx, ly, 0.0, height=26.5, mat_galv=0, mat_dark=1, mat_yellow=2, mat_emit=3)
    bmesh.ops.recalc_face_normals(bm_lt, faces=bm_lt.faces)
    me_lt = bpy.data.meshes.new("FL_Port_Floodlight_Towers")
    bm_lt.to_mesh(me_lt); bm_lt.free()
    for mt in (mats["galv_steel"], mats["dark_steel"], mats["safety_yellow"], mats["flood_emit"]):
        me_lt.materials.append(mt)
    ob_lt = bpy.data.objects.new("FL_Port_Floodlight_Towers", me_lt)
    col_props.objects.link(ob_lt); ob_lt.parent = root; ob_lt.location = (0.0, 0.0, DOCK_Z)

    # 7) Aparcamiento de Personal SpaceX con asfalto PBR, lineas de plazas y flota realista variada
    mb_pk = MeshBuilder(mats["asphalt"])
    mb_pk.box(34.0, 90.0, -152.0, -118.0, 0.01, 0.06, mats["asphalt"])
    # Bordillo perimetral de hormigon del parking
    mb_pk.box(33.7, 90.3, -152.3, -151.9, 0.01, 0.18, mats["concrete_curb"])
    mb_pk.box(33.7, 90.3, -118.1, -117.7, 0.01, 0.18, mats["concrete_curb"])
    # Rayas blancas de plazas
    for row_y in (-125.0, -135.0, -145.0):
        for cx in range(38, 88, 4):
            mb_pk.box(cx - 0.07, cx + 0.07, row_y - 2.6, row_y + 2.6, 0.062, 0.070, mats["road_white"])
    mb_pk.finish("FL_Parking_Pad_And_Lines", col_props, parent=root, loc=(0.0, 0.0, DOCK_Z))

    fleet_meshes = epk.build_realistic_vehicle_meshes()
    rng = random.Random(404)
    car_idx = 0
    for row_y in (-125.0, -135.0, -145.0):
        for cx in range(40, 86, 4):
            if rng.random() < 0.65:
                me_car = rng.choice(fleet_meshes)
                ob_car = bpy.data.objects.new(f"FL_Fleet_Car_{car_idx:03d}", me_car)
                col_props.objects.link(ob_car); ob_car.parent = root
                ob_car.location = (cx + rng.uniform(-0.18, 0.18), row_y + rng.uniform(-0.25, 0.25), DOCK_Z + 0.06)
                flip = math.pi if rng.random() < 0.45 else 0.0
                ob_car.rotation_euler = (0.0, 0.0, flip + rng.uniform(-0.08, 0.08))
                car_idx += 1

    # 8) Dos Tesla Cybertruck de escolta SpaceX junto al corredor de descarga
    build_cybertruck("FL_Escort_Cybertruck_Steel", col_props, root, (18.5, -36.0, DOCK_Z), math.radians(-165.0), mats["cyber_steel"], mats)
    build_cybertruck("FL_Escort_Cybertruck_Black", col_props, root, (-18.5, -52.0, DOCK_Z), math.radians(172.0), mats["cyber_black"], mats)

    return col_props


# ==============================================================================
# 6. ENSAMBLAJE DE ACTIVOS HEROICOS (BARCAZA + REMOLCADOR ESTRIBOR + B24 + SPMT)
# ==============================================================================
def assemble_hero_assets():
    c_barge = append_collection(BLEND_SHIP, "01_BARGE_YOULL_THANK_ME_LATER")
    c_tug = append_collection(BLEND_SHIP, "02_TUG_SIGNET_LIGHTNING")
    c_boost = append_collection(BLEND_BOOSTER, ["02_BOOSTER_V3_BARE_LIFT", "02_BOOSTER_V3_MODULAR"])
    c_spmt = append_collection(BLEND_SPMT, "09_SPMT_Horizontal_Cradles")

    # Limpiar animaciones heredadas de los .blend fuente
    for obj in list(bpy.data.objects):
        if obj.animation_data is not None:
            obj.animation_data_clear()

    # Desemparentar posible 'gigabay_Root' importado con SPMT_Convoy_Master
    spmt_master = bpy.data.objects["SPMT_Convoy_Master"]
    old_parent = spmt_master.parent
    spmt_master.parent = None
    spmt_master.matrix_parent_inverse.identity()
    if old_parent is not None and old_parent.name == "gigabay_Root":
        bpy.data.objects.remove(old_parent, do_unlink=True)

    # Barcaza centrada en (0, 0, 0)
    barge_master = bpy.data.objects["YTML_Barge_Master"]
    barge_master.location = (0.0, 0.0, 0.0)
    barge_master.rotation_euler = (0.0, 0.0, 0.0)

    # Bloquear bisagra AFT horizontal a +90 deg
    aft_hinge = bpy.data.objects.get("AFT_Breakover_Hinge_Pivot")
    if aft_hinge is not None:
        aft_hinge.rotation_euler = (math.pi * 0.5, 0.0, 0.0)

    # Posicion inicial de DESCARGA: Convoy 100% DENTRO de la barcaza (y_c = +36.90)
    spmt_master.location = (0.0, 36.90, DOCK_Z - 0.075)
    spmt_master.rotation_euler = (0.0, 0.0, math.pi)
    spmt_master.scale = (1.0, 1.0, 1.0)

    # Acoplamiento exacto de Booster 24 sobre las cunas horizontales
    booster_pivot = bpy.data.objects.get("Booster_Bare_Trunnion_Pivot")
    if booster_pivot is None:
        booster_root = bpy.data.objects.get("Booster_V3_Root") or bpy.data.objects.get("Booster_Bare_V3_Root")
        assert booster_root is not None, "No se encontro Booster_V3_Root ni Booster_Bare_Trunnion_Pivot"
        booster_pivot = bpy.data.objects.new("Booster_Bare_Trunnion_Pivot", None)
        booster_pivot.empty_display_type = "ARROWS"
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

    # Remolcador SIGNET LIGHTNING reubicado en el costado de ESTRIBOR (+X = +18.8 m, Y = +34.0 m)
    tug = bpy.data.objects["Tug_Signet_Lightning_Master"]
    tug.location = (18.8, 34.0, 0.0)
    tug.rotation_euler = (0.0, 0.0, math.pi)

    bpy.context.view_layer.update()
    return {
        "barge": barge_master,
        "tug": tug,
        "ramp": bpy.data.objects["YTML_RoRo_Ramp"],
        "door": bpy.data.objects["YTML_Stern_RollerDoor"],
        "spmt": spmt_master,
        "booster_pivot": booster_pivot,
        "aft_hinge": aft_hinge,
        "col_barge": c_barge,
        "col_tug": c_tug,
        "col_boost": c_boost,
        "col_spmt": c_spmt,
    }


# ==============================================================================
# 7. SIMULACION FISICA DE DESEMBARQUE (BOOSTER SALIENDO: FRAMES 1..450 @ 30 FPS)
# ==============================================================================
def smoothstep(edge0, edge1, x):
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def eval_convoy_y_unload(f):
    """
    Trayectoria longitudinal suave de DESCARGA Y_convoy(f) en metros (saliendo hacia -Y):
      - f=1..60:   +36.90 m (estibado 100% dentro mientras sube el porton enrollable)
      - f=90:      +33.00 m (Y_aft_spmt = +0.60 m, bastidor AFT en umbral del portico)
      - f=120:     +27.00 m (Y_aft_spmt = -5.40 m, SPMT AFT cruzando rampa Ro-Ro)
      - f=150:     +20.00 m (Y_aft_spmt = -12.40 m, base de 33 motores ya en muelle Florida)
      - f=180:     +11.50 m (despliegue continuo)
      - f=210:      +2.00 m (~45% fuera)
      - f=240:      -7.50 m (~58% fuera)
      - f=270:     -17.00 m (~70% fuera)
      - f=300:     -25.50 m (Y_fwd_spmt = -5.50 m sobre labio rampa, HSR aproximandose al portal)
      - f=330:     -34.00 m (Y_nose = +3.92 m, HSR emergiendo a la luz de Florida)
      - f=360:     -42.00 m (Y_nose = -4.08 m, Booster 100% fuera de la barcaza!)
      - f=390:     -49.00 m (desaceleracion suave)
      - f=420:     -54.50 m
      - f=438..450:-56.00 m (estacionado limpio en corredor de Florida: Y_nose=-18.08 m)
    """
    knots = [
        (1.0,    36.90),
        (60.0,   36.90),
        (90.0,   33.00),
        (120.0,  27.00),
        (150.0,  20.00),
        (180.0,  11.50),
        (210.0,   2.00),
        (240.0,  -7.50),
        (270.0, -17.00),
        (300.0, -25.50),
        (330.0, -34.00),
        (360.0, -42.00),
        (390.0, -49.00),
        (420.0, -54.50),
        (438.0, -56.00),
        (450.0, -56.00),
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
            if f0 == 60.0:
                # Arranque muy suave al salir
                t = t * t * (3.0 - 2.0 * t)
            elif f0 >= 420.0:
                # Frenado suave al detenerse
                t = 1.0 - (1.0 - t) ** 2.2
            return y0 + (y1 - y0) * t
    return knots[-1][1]


def eval_barge_ballast_unload(f):
    """
    Respuesta hidrostatica realista inversa al DESCARGAR el Booster:
      - Comienza cargada y nivelada: dz = -0.075 m, pitch = 0.0 deg
      - Al salir AFT SPMT por popa (f ~ 85..155): ligero asiento popero (+0.12 deg)
        y comienzo de emersion al descargar peso (-0.075 -> -0.042 m)
      - Al salir FWD SPMT por popa (f ~ 265..340): leve pulso (+0.14 deg) y
        recuperacion total de francobordo ligero (dz -> 0.00 m, pitch -> 0.00 deg).
    """
    if f <= 70.0:
        return -0.075, 0.0
    u_aft = smoothstep(80.0, 155.0, f)
    u_fwd = smoothstep(260.0, 340.0, f)
    dz = -0.075 + 0.035 * u_aft + 0.040 * u_fwd  # -0.075 m -> 0.000 m

    p_aft = 0.12 * math.sin(math.pi * smoothstep(78.0, 165.0, f))
    p_fwd = 0.14 * math.sin(math.pi * smoothstep(255.0, 348.0, f))
    pitch_deg = p_aft + p_fwd
    return dz, pitch_deg


def deck_surface_z(y_world, barge_dz, barge_rx):
    z_hinge = DOCK_Z + barge_dz
    if y_world <= RAMP_LIP_Y:
        return DOCK_Z
    elif y_world < 0.0:
        t = (y_world - RAMP_LIP_Y) / (0.0 - RAMP_LIP_Y)
        return DOCK_Z + (z_hinge - DOCK_Z) * t
    else:
        return z_hinge + y_world * math.sin(barge_rx)


def iter_action_fcurves(action):
    if action is None:
        return
    if hasattr(action, "layers") and len(action.layers) > 0:
        for layer in action.layers:
            for strip in layer.strips:
                if hasattr(strip, "channelbags"):
                    for cb in strip.channelbags:
                        for fc in cb.fcurves:
                            yield fc
    elif hasattr(action, "fcurves"):
        for fc in action.fcurves:
            yield fc


def setup_unloading_animation(refs):
    barge = refs["barge"]
    ramp = refs["ramp"]
    door = refs["door"]
    spmt = refs["spmt"]
    tug = refs["tug"]

    sample_frames = sorted(
        set(list(range(1, FRAME_END + 1, 2)) + [1, 30, 60, 90, 120, 150, 180, 210, 240, 270, 300, 330, 360, 390, 420, 450])
    )

    DOOR_OPEN_SCALE_Z = 1.0
    DOOR_CLOSED_SCALE_Z = (19.75 - DOCK_Z) / 0.49  # 33.163265

    for f in sample_frames:
        # 1) Barcaza: heave y pitch hidrostatico de descarga
        dz, pitch_deg = eval_barge_ballast_unload(f)
        barge_rx = math.radians(pitch_deg)
        barge.location = (0.0, 0.0, dz)
        barge.rotation_euler = (barge_rx, 0.0, 0.0)
        barge.keyframe_insert(data_path="location", frame=f)
        barge.keyframe_insert(data_path="rotation_euler", frame=f)

        # 2) Rampa Ro-Ro articulada apoyada al milimetro sobre Y = -5.50, Z = 3.50
        ramp_rx_world = math.asin(max(-0.2, min(0.2, dz / abs(RAMP_LIP_Y))))
        ramp_rx_local = ramp_rx_world - barge_rx
        ramp.location = (0.0, 0.0, DOCK_Z)
        ramp.rotation_euler = (ramp_rx_local, 0.0, 0.0)
        ramp.keyframe_insert(data_path="rotation_euler", frame=f)

        # 3) Convoy SPMT + Booster saliendo hacia -Y con contacto exacto FWD/AFT
        y_c = eval_convoy_y_unload(f)
        y_fwd = y_c + 20.0
        y_aft = y_c - 32.40
        z_fwd = deck_surface_z(y_fwd, dz, barge_rx)
        z_aft = deck_surface_z(y_aft, dz, barge_rx)
        z_origin = z_aft + (z_fwd - z_aft) * (32.40 / 52.40)
        slope_rx_world = math.atan2(z_fwd - z_aft, 52.40)
        spmt.location = (0.0, y_c, z_origin)
        spmt.rotation_euler = (-slope_rx_world, 0.0, math.pi)
        spmt.keyframe_insert(data_path="location", frame=f)
        spmt.keyframe_insert(data_path="rotation_euler", frame=f)

        # 4) Oleaje suave realista en el remolcador SIGNET LIGHTNING (a estribor, +X = +18.8, Y = +34.0)
        tug_dz = 0.040 * math.sin(2.0 * math.pi * f / 120.0)
        tug_roll = math.radians(0.35 * math.sin(2.0 * math.pi * f / 140.0))
        tug.location = (18.8, 34.0, tug_dz)
        tug.rotation_euler = (0.0, tug_roll, math.pi)
        tug.keyframe_insert(data_path="location", frame=f)
        tug.keyframe_insert(data_path="rotation_euler", frame=f)

        # 5) Apertura de la puerta enrollable en Fase 1 (f = 4..58: cerrada -> abierta 100%)
        t_open = smoothstep(4.0, 58.0, f)
        door_sz = DOOR_CLOSED_SCALE_Z + (DOOR_OPEN_SCALE_Z - DOOR_CLOSED_SCALE_Z) * t_open
        door.scale = (1.0, 1.0, door_sz)
        door.keyframe_insert(data_path="scale", frame=f)

    for obj in (barge, ramp, spmt, tug, door):
        if obj.animation_data and obj.animation_data.action:
            for fc in iter_action_fcurves(obj.animation_data.action):
                for kp in fc.keyframe_points:
                    kp.interpolation = "LINEAR"


# ==============================================================================
# 8. AUDITORIA DETERMINISTA DE COLISIONES Y CONTACTO DE RUEDAS
# ==============================================================================
def world_bbox_of_objects(objs):
    mn = Vector((1e9, 1e9, 1e9))
    mx = Vector((-1e9, -1e9, -1e9))
    for o in objs:
        if o.type == "MESH" and o.data and len(o.data.vertices) > 0:
            for c in o.bound_box:
                w = o.matrix_world @ Vector(c)
                mn.x = min(mn.x, w.x); mn.y = min(mn.y, w.y); mn.z = min(mn.z, w.z)
                mx.x = max(mx.x, w.x); mx.y = max(mx.y, w.y); mx.z = max(mx.z, w.z)
    return mn, mx


def verify_clearances(refs):
    scene = bpy.context.scene
    convoy_meshes = [o for o in list(refs["col_boost"].all_objects) + list(refs["col_spmt"].all_objects) if o.type == "MESH"]
    boost_meshes = [o for o in refs["col_boost"].all_objects if o.type == "MESH"]
    fwd_spmt_meshes = [o for o in refs["col_spmt"].all_objects if o.type == "MESH" and "FWD" in o.name]
    aft_spmt_meshes = [o for o in refs["col_spmt"].all_objects if o.type == "MESH" and "AFT" in o.name]

    PORTAL_X = 7.800
    WINCH_X = 7.290
    PORTAL_TOP_Z = 18.973
    TUNNEL_CEIL_Z = 19.350
    BOW_BULKHEAD_Y = 75.100

    print("\n" + "=" * 86)
    print("VERIFICACION DETERMINISTA DE DESCARGA EN FLORIDA (CERO COLISIONES / CERO FLOTACION)")
    print("=" * 86)

    all_ok = True
    for f in [1, 30, 60, 90, 120, 180, 240, 300, 360, 420, 450]:
        scene.frame_set(f)
        bpy.context.view_layer.update()

        mn, mx = world_bbox_of_objects(convoy_meshes)
        b_mn, b_mx = world_bbox_of_objects(boost_meshes)
        fwd_mn, _ = world_bbox_of_objects(fwd_spmt_meshes)
        aft_mn, _ = world_bbox_of_objects(aft_spmt_meshes)

        dz, pitch_deg = eval_barge_ballast_unload(f)
        barge_rx = math.radians(pitch_deg)
        y_c = refs["spmt"].location.y
        z_surf_fwd = deck_surface_z(y_c + 20.0, dz, barge_rx)
        z_surf_aft = deck_surface_z(y_c - 32.40, dz, barge_rx)

        err_fwd = fwd_mn.z - z_surf_fwd
        err_aft = aft_mn.z - z_surf_aft

        clr_portal_x = PORTAL_X - max(abs(mn.x), abs(mx.x))
        clr_winch_x = WINCH_X - max(abs(mn.x), abs(mx.x))
        clr_portal_z = (PORTAL_TOP_Z + dz) - mx.z
        clr_tunnel_z = (TUNNEL_CEIL_Z + dz) - mx.z
        clr_bow_y = BOW_BULKHEAD_Y - b_mx.y
        clr_door_y = mn.y - (-0.18)

        ok_frame = (
            clr_portal_x > 0.50
            and clr_winch_x > 0.50
            and clr_portal_z > 0.50
            and clr_tunnel_z > 0.50
            and clr_bow_y > 0.25
            and abs(err_fwd) < 0.03
            and abs(err_aft) < 0.03
        )
        if f == 1:
            ok_frame = ok_frame and (clr_door_y > 0.25)
        if not ok_frame:
            all_ok = False

        print(
            f"f={f:3d} (t={((f-1)/FPS):4.1f}s) | Y_nose={b_mx.y:+6.2f} Y_aft={mn.y:+6.2f} | "
            f"ClrX={clr_portal_x:+.2f}/{clr_winch_x:+.2f}m | ClrZ={clr_portal_z:+.2f}m | "
            f"ClrBow={clr_bow_y:+.2f}m | WheelErr={err_fwd:+.4f}/{err_aft:+.4f}m | "
            f"{'OK' if ok_frame else 'WARN'}"
        )

    # Verificar integridad de shaders Blender 5.1.2
    non_bsdf = [m.name for m in bpy.data.materials if m.use_nodes and not any(n.type == "BSDF_PRINCIPLED" for n in m.node_tree.nodes)]
    print(f"Materiales totales: {len(bpy.data.materials)} | Sin BSDF_PRINCIPLED: {non_bsdf}")
    print(f"Estado global descarga Florida: {'100% VERIFICADO' if all_ok else 'REVISAR AVISOS'}")
    print("=" * 86 + "\n")
    return all_ok


# ==============================================================================
# 9. SECUENCIA CINEMATOGRAFICA DE 5 PLANOS (TIMELINE MARKERS) + CAMARAS ESTATICAS
# ==============================================================================
def keyframe_vec(obj, data_path, frame, vec):
    setattr(obj, data_path, vec)
    obj.keyframe_insert(data_path=data_path, frame=frame)


def set_bezier_smooth(obj):
    if not obj or not obj.animation_data or not obj.animation_data.action:
        return
    for fc in iter_action_fcurves(obj.animation_data.action):
        for kp in fc.keyframe_points:
            kp.interpolation = "BEZIER"
            kp.handle_left_type = "AUTO_CLAMPED"
            kp.handle_right_type = "AUTO_CLAMPED"
        fc.update()


def create_cinema_cam(col, name, lens, clip_start=0.2, clip_end=6000.0):
    cd = bpy.data.cameras.new(name + "_Data")
    cd.lens = float(lens)
    cd.sensor_width = 36.0
    cd.clip_start = clip_start
    cd.clip_end = clip_end
    co = bpy.data.objects.new(name, cd)
    col.objects.link(co)
    return co


def create_aimed_cam(col, name, loc, target, lens):
    co = create_cinema_cam(col, name, lens)
    co.location = Vector(loc)
    co.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return co


def bind_track_to(cam, tgt):
    con = cam.constraints.new(type="TRACK_TO")
    con.target = tgt
    con.track_axis = "TRACK_NEGATIVE_Z"
    con.up_axis = "UP_Y"
    return con


def build_cameras_sequence_and_static(refs):
    scene = bpy.context.scene
    col_cin = get_or_create_collection("00_CINEMA_CAMERAS_5SHOTS")
    col_sta = get_or_create_collection("00_STATIC_INSPECTION_CAMERAS")
    barge = refs["barge"]

    def make_tgt(name, parent=None):
        e = bpy.data.objects.new(name, None)
        e.empty_display_type = "PLAIN_AXES"
        e.empty_display_size = 2.0
        col_cin.objects.link(e)
        if parent is not None:
            e.parent = parent
        return e

    # --------------------------------------------------------------------------
    # PLANO 1 (f.1 - 90, 0s - 3s): Dron de Establecimiento desde ESTRIBOR + Apertura Porton
    # Vista 3/4 desde el lado de estribor (despejado frente a la nave SpaceX) revelando
    # en primer termino el remolcador SIGNET LIGHTNING a estribor, la barcaza YTML,
    # la apertura del porton enrollable, los duques de alba de babor y la laguna de Florida.
    # --------------------------------------------------------------------------
    cam1 = create_cinema_cam(col_cin, "Cinema_Shot01_Florida_Establish_DoorOpen", lens=28.0)
    tgt1 = make_tgt("Cinema_Tgt01")
    bind_track_to(cam1, tgt1)
    keyframe_vec(cam1, "location", 1,  (42.0, -52.0, 29.0))
    keyframe_vec(cam1, "location", 45, (36.0, -40.0, 23.0))
    keyframe_vec(cam1, "location", 90, (30.0, -28.0, 18.0))
    keyframe_vec(tgt1, "location", 1,  (4.0,   16.0, 10.5))
    keyframe_vec(tgt1, "location", 45, (3.0,   12.0, 10.5))
    keyframe_vec(tgt1, "location", 90, (1.0,    6.0, 10.5))
    set_bezier_smooth(cam1); set_bezier_smooth(tgt1)

    # --------------------------------------------------------------------------
    # PLANO 2 (f.91 - 180, 3s - 6s): Tracking Bajo sobre Rampa Ro-Ro
    # Sigue el cruce del bastidor AFT y la bahia de 33 motores saliendo por el
    # portico y descendiendo por la rampa hacia el hormigon de Florida.
    # --------------------------------------------------------------------------
    cam2 = create_cinema_cam(col_cin, "Cinema_Shot02_Low_Ramp_AFT_Exit", lens=34.0)
    tgt2 = make_tgt("Cinema_Tgt02")
    bind_track_to(cam2, tgt2)
    keyframe_vec(cam2, "location", 91,  (-25.5, -14.0,  9.2))
    keyframe_vec(cam2, "location", 135, (-26.5, -24.0,  9.6))
    keyframe_vec(cam2, "location", 180, (-28.5, -36.0, 10.4))
    keyframe_vec(tgt2, "location", 91,  (0.0,   -1.0,  10.2))
    keyframe_vec(tgt2, "location", 135, (0.0,  -10.5,  10.4))
    keyframe_vec(tgt2, "location", 180, (0.0,  -20.5,  10.6))
    set_bezier_smooth(cam2); set_bezier_smooth(tgt2)

    # --------------------------------------------------------------------------
    # PLANO 3 (f.181 - 270, 6s - 9s): Panoramica Lateral 3/4 de la Terminal Florida
    # Booster saliendo al 50-70% frente a la nave blanca/negra SpaceX Florida,
    # palmeras, remolcador a estribor y horizonte de Merritt Island.
    # --------------------------------------------------------------------------
    cam3 = create_cinema_cam(col_cin, "Cinema_Shot03_Florida_Terminal_MidRollout", lens=30.0)
    tgt3 = make_tgt("Cinema_Tgt03")
    bind_track_to(cam3, tgt3)
    keyframe_vec(cam3, "location", 181, (-56.0, -86.0, 21.0))
    keyframe_vec(cam3, "location", 225, (-58.0, -96.0, 24.0))
    keyframe_vec(cam3, "location", 270, (-60.0, -108.0, 27.0))
    keyframe_vec(tgt3, "location", 181, (8.0,   -12.0, 11.0))
    keyframe_vec(tgt3, "location", 225, (6.0,   -18.0, 11.0))
    keyframe_vec(tgt3, "location", 270, (4.0,   -24.0, 11.0))
    set_bezier_smooth(cam3); set_bezier_smooth(tgt3)

    # --------------------------------------------------------------------------
    # PLANO 4 (f.271 - 345, 9s - 11.5s): Interior del Hangar mirando a Florida
    # Camara parented a YTML_Barge_Master dentro del tunel de cerchas iluminado,
    # acompanando la salida del anillo HSR y cuna FWD hacia el sol de Florida.
    # Espacio verificado: X=-6.35 (libre entre pared -8.95 y Booster -4.52),
    # Y=44->24 siempre detras de Y_nose (20.9 -> -0.1)!
    # --------------------------------------------------------------------------
    cam4 = create_cinema_cam(col_cin, "Cinema_Shot04_Interior_Hangar_Lookout", lens=24.0, clip_start=0.15)
    tgt4 = make_tgt("Cinema_Tgt04", parent=barge)
    cam4.parent = barge
    bind_track_to(cam4, tgt4)
    keyframe_vec(cam4, "location", 271, (-6.35, 44.0, 12.6))
    keyframe_vec(cam4, "location", 308, (-6.35, 34.0, 12.4))
    keyframe_vec(cam4, "location", 345, (-6.35, 23.0, 12.2))
    keyframe_vec(tgt4, "location", 271, (0.2,   12.0, 11.8))
    keyframe_vec(tgt4, "location", 308, (0.2,    2.0, 11.5))
    keyframe_vec(tgt4, "location", 345, (0.0,  -12.0, 11.0))
    set_bezier_smooth(cam4); set_bezier_smooth(tgt4)

    # --------------------------------------------------------------------------
    # PLANO 5 (f.346 - 450, 11.5s - 15s): Dron Aereo Alejandose (Despliegue Total)
    # Revela el morro HSR liberando la barcaza y el Booster 24 ya 100% fuera
    # estacionado sobre el corredor pesado de la terminal de Florida.
    # --------------------------------------------------------------------------
    cam5 = create_cinema_cam(col_cin, "Cinema_Shot05_Florida_Drone_Pullback", lens=26.0)
    tgt5 = make_tgt("Cinema_Tgt05")
    bind_track_to(cam5, tgt5)
    keyframe_vec(cam5, "location", 346, (-64.0,  -82.0, 34.0))
    keyframe_vec(cam5, "location", 398, (-88.0, -108.0, 50.0))
    keyframe_vec(cam5, "location", 450, (-112.0, -134.0, 68.0))
    keyframe_vec(tgt5, "location", 346, (2.0,   -18.0, 11.0))
    keyframe_vec(tgt5, "location", 398, (4.0,   -26.0, 10.5))
    keyframe_vec(tgt5, "location", 450, (6.0,   -32.0, 10.0))
    set_bezier_smooth(cam5); set_bezier_smooth(tgt5)

    # Vincular timeline_markers oficiales
    scene.timeline_markers.clear()
    markers = [
        ("Shot01_Florida_DoorOpen",    1,   cam1),
        ("Shot02_Low_Ramp_AFT_Exit",   91,  cam2),
        ("Shot03_Florida_MidRollout",  181, cam3),
        ("Shot04_Interior_Lookout",    271, cam4),
        ("Shot05_Florida_Pullback",    346, cam5),
    ]
    for m_name, m_frame, m_cam in markers:
        mk = scene.timeline_markers.new(name=m_name, frame=m_frame)
        mk.camera = m_cam

    scene.camera = cam1

    # Camaras estaticas de inspeccion arquitectonica del puerto de Florida
    static_cams = {
        "aerial": create_aimed_cam(
            col_sta, "Cam_FL_Static_01_Aerial_Overview",
            loc=(-148.0, -155.0, 112.0), target=(14.0, -10.0, 8.0), lens=26.0,
        ),
        "starboard": create_aimed_cam(
            col_sta, "Cam_FL_Static_02_Starboard_Tug_Hangar",
            loc=(122.0, 128.0, 56.0), target=(8.0, -14.0, 10.0), lens=28.0,
        ),
        "dolphins": create_aimed_cam(
            col_sta, "Cam_FL_Static_03_Port_Dolphins_Slip",
            loc=(-72.0, 96.0, 34.0), target=(10.0, 18.0, 9.0), lens=30.0,
        ),
    }

    return markers, static_cams


def active_camera_for_frame(markers, frame):
    chosen = markers[0][2]
    for _, mf, mc in markers:
        if frame >= mf:
            chosen = mc
    return chosen


# ==============================================================================
# 10. CAPTURAS RAPIDAS EEVEE (1 POR SEGUNDO + 3 VISTAS PUERTO + HOJA 4X4)
# ==============================================================================
def build_contact_sheet_4x4(image_paths, out_path):
    """Compone una hoja de contacto 4x4 limpia usando numpy + bpy.data.images (sin deps externas)."""
    if len(image_paths) < 16:
        return
    imgs = []
    w0, h0 = None, None
    for p in image_paths[:16]:
        im = bpy.data.images.load(p, check_existing=False)
        w, h = im.size[0], im.size[1]
        arr = np.array(im.pixels[:], dtype=np.float32).reshape((h, w, 4))
        bpy.data.images.remove(im)
        # Reducir a 1/2 para mosaico ligero 2560x1440 (4 x 640 x 360)
        arr_small = arr[::2, ::2, :]
        if w0 is None:
            h0, w0 = arr_small.shape[0], arr_small.shape[1]
        imgs.append(arr_small)

    pad = 8
    cols, rows = 4, 4
    W = cols * w0 + (cols + 1) * pad
    H = rows * h0 + (rows + 1) * pad
    canvas = np.zeros((H, W, 4), dtype=np.float32)
    canvas[:, :, 0:3] = 0.06
    canvas[:, :, 3] = 1.0

    # Blender images son bottom-up (fila 0 abajo), asi que t=0s va en la fila superior!
    for idx, arr in enumerate(imgs):
        r = idx // cols
        c = idx % cols
        y_top = H - pad - r * (h0 + pad)
        y_bot = y_top - h0
        x_left = pad + c * (w0 + pad)
        x_right = x_left + w0
        canvas[y_bot:y_top, x_left:x_right, :] = arr

    out_img = bpy.data.images.new("FL_Contact_Sheet_4x4", width=W, height=H, alpha=False)
    out_img.pixels.foreach_set(canvas.ravel())
    out_img.filepath_raw = out_path
    out_img.file_format = "PNG"
    out_img.save()
    bpy.data.images.remove(out_img)
    print(f"[CONTACT SHEET OK] {out_path} ({W}x{H})")


def capture_review_previews(markers, static_cams):
    os.makedirs(OUT_CAPTURES_DIR, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 32
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"

    # 1) 16 capturas de la simulacion (1 cada segundo exacto: t=0s..15s -> f=1, 30, 60, ..., 450)
    sec_frames = [1] + [s * FPS for s in range(1, 16)]
    sec_paths = []
    for sec_idx, f in enumerate(sec_frames):
        cam = active_camera_for_frame(markers, f)
        scene.camera = cam
        scene.frame_set(f)
        bpy.context.view_layer.update()
        fname = f"sec_{sec_idx:02d}_f{f:03d}.png"
        fpath = os.path.join(OUT_CAPTURES_DIR, fname)
        scene.render.filepath = fpath
        bpy.ops.render.render(write_still=True)
        sec_paths.append(fpath)
        print(f"[CAPTURE {sec_idx+1:2d}/16] t={sec_idx:2d}s f={f:3d} cam={cam.name} -> {fname}", flush=True)

    # 2) Hoja de contacto 4x4 con los 16 segundos
    cs_path = os.path.join(OUT_CAPTURES_DIR, "contact_sheet_simulacion_4x4.png")
    build_contact_sheet_4x4(sec_paths, cs_path)

    # 3) 3 vistas arquitectonicas estaticas del puerto de Florida
    #    Desvincular temporalmente mk.camera para que timeline_markers no sobreescriba scene.camera!
    saved_mk_cams = [(mk, mk.camera) for mk in scene.timeline_markers]
    for mk, _ in saved_mk_cams:
        mk.camera = None

    arch_specs = [
        ("aerial",    210, "puerto_fl_01_vista_aerea.png"),
        ("starboard", 210, "puerto_fl_02_estribor_remolcador_nave.png"),
        ("dolphins",  120, "puerto_fl_03_babor_duques_rampa.png"),
    ]
    for key, f, fname in arch_specs:
        scene.frame_set(f)
        scene.camera = static_cams[key]
        bpy.context.view_layer.update()
        fpath = os.path.join(OUT_CAPTURES_DIR, fname)
        scene.render.filepath = fpath
        bpy.ops.render.render(write_still=True)
        print(f"[ARCH CAPTURE OK] f={f:3d} cam={static_cams[key].name} -> {fname}", flush=True)

    # Restaurar timeline_markers oficiales
    for mk, cam in saved_mk_cams:
        mk.camera = cam

    # Dejar la escena en frame 1 con la camara del Plano 1 lista para abrir/revisar en Blender
    scene.camera = markers[0][2]
    scene.frame_set(1)
    bpy.context.view_layer.update()


# ==============================================================================
# 11. EJECUCION PRINCIPAL
# ==============================================================================
def build_all(do_captures=True, do_save=True):
    clear_scene_clean()

    mats = {
        "water": epk.make_pbr_water("FL_SpaceCoast_Water", style="florida_port", animated=True),
        "seabed": make_mat("FL_Seabed", "#081C24", roughness=0.95),
        "concrete_apron": epk.make_pbr_concrete_wharf("FL_Concrete_Wharf", tint_hex="#C4BEB4", wet_edge_z=0.5),
        "concrete_wall": epk.make_pbr_concrete_wharf("FL_Concrete_Bulkhead", tint_hex="#727679", wet_edge_z=0.9),
        "concrete_curb": epk.make_pbr_triplanar_material("FL_Concrete_Curb", "concrete_clean", tile_meters=3.5, tint_hex="#A8A49B", tint_strength=0.45, rough_min=0.72, rough_max=0.92),
        "apron_heavy_lane": epk.make_pbr_triplanar_material("FL_Heavy_Lane_Slab", "concrete_worn", tile_meters=6.5, tint_hex="#ABA69D", tint_strength=0.38, rough_min=0.68, rough_max=0.92),
        "apron_wear": make_mat("FL_SPMT_Tire_Wear", "#696A6B", roughness=0.88),
        "limestone_sand": epk.make_pbr_triplanar_material("FL_Limestone_Sand", "coast_sand", tile_meters=7.5, tint_hex="#D0C5B2", tint_strength=0.35, rough_min=0.80, rough_max=0.96),
        "riprap_stone": epk.make_pbr_triplanar_material("FL_Riprap_Limestone", "gravel_trail", tile_meters=3.2, tint_hex="#8A8274", tint_strength=0.32, rough_min=0.82, rough_max=0.98, normal_strength=0.95),
        "florida_ground": epk.make_pbr_florida_flatwoods("FL_Merritt_Flatwoods"),
        "asphalt": epk.make_pbr_asphalt("FL_Asphalt_Road", dark=True),
        "road_white": make_mat("FL_Road_Stripe_White", "#DCDFE2", roughness=0.72),
        "safety_yellow": epk.make_pbr_painted_steel("FL_Safety_Yellow", "#C9961A", metallic=0.14, rough_min=0.44, rough_max=0.68),
        "rubber_black": epk.make_pbr_painted_steel("FL_Rubber_Fender", "#16181B", metallic=0.0, rough_min=0.76, rough_max=0.92),
        "dark_steel": epk.make_pbr_painted_steel("FL_Dark_Steel", "#24282F", metallic=0.50, rough_min=0.38, rough_max=0.62),
        "galv_steel": epk.make_pbr_painted_steel("FL_Galv_Steel", "#9AA2AA", metallic=0.62, rough_min=0.30, rough_max=0.50),
        "hawser_rope": make_mat("FL_Hawser_Rope", "#B8AE94", roughness=0.92),
        "spacex_white": epk.make_pbr_corrugated_facade("FL_SpaceX_White_Cladding", "#E0E4E9", tile_m=3.2, metallic=0.18, rough_min=0.38, rough_max=0.60),
        "spacex_black": epk.make_pbr_corrugated_facade("FL_SpaceX_Black_Cladding", "#191D23", tile_m=3.2, metallic=0.22, rough_min=0.40, rough_max=0.64),
        "spacex_blue": epk.make_pbr_corrugated_facade("FL_SpaceX_Accent_Blue", "#1B4C74", tile_m=3.0, metallic=0.24, rough_min=0.36, rough_max=0.58),
        "door_grey": epk.make_pbr_roller_door("FL_Industrial_Door_Grey", "#4E555E"),
        "roof_tpo": epk.make_pbr_triplanar_material("FL_Roof_TPO_White", "concrete_clean", tile_meters=9.0, tint_hex="#D5DAE0", tint_strength=0.60, rough_min=0.58, rough_max=0.84),
        "hvac_silver": epk.make_pbr_painted_steel("FL_HVAC_Silver", "#B2BAC2", metallic=0.45, rough_min=0.35, rough_max=0.55),
        "glass_dark": epk.make_pbr_glass("FL_Office_Glass", "#101E2B", rough=0.05),
        "foliage_pine": make_mat("FL_Foliage_Pine", "#21381C", roughness=0.88),
        "foliage_scrub": make_mat("FL_Foliage_Scrub", "#385226", roughness=0.90),
        "foliage_olive": make_mat("FL_Foliage_Olive", "#556835", roughness=0.90),
        "palm_trunk": make_mat("FL_Palm_Trunk", "#6C5B4A", roughness=0.92),
        "palm_frond": make_mat("FL_Palm_Frond", "#3E6B2A", roughness=0.76),
        "car_silver": make_mat("FL_Car_Silver", "#A2A9B2", metallic=0.36, roughness=0.36, coat=0.55),
        "cyber_steel": make_mat("FL_Cybertruck_Steel", "#BDC4CC", metallic=0.50, roughness=0.35),
        "cyber_black": make_mat("FL_Cybertruck_Black", "#1A1C20", metallic=0.22, roughness=0.50),
        "flood_emit": make_mat("FL_Flood_Emit", "#FFFFFF", emit_hex="#FFF8E8", emit_strength=6.5),
        "beacon_green": make_mat("FL_USCG_Green", "#198C44", roughness=0.40, emit_hex="#22CC60", emit_strength=1.2),
        "beacon_red": make_mat("FL_USCG_Red", "#B8221D", roughness=0.40, emit_hex="#E83026", emit_strength=1.2),
        "beacon_amber": make_mat("FL_Beacon_Amber", "#F0A518", roughness=0.38, emit_hex="#FFB828", emit_strength=2.5),
    }

    col_env = build_florida_environment()
    build_florida_port_terminal(mats)
    build_florida_buildings_and_props(mats)
    refs = assemble_hero_assets()
    enhance_roller_door_material(refs["door"])
    add_hangar_interior_lights(refs["barge"], col_env)
    setup_unloading_animation(refs)
    verify_clearances(refs)
    markers, static_cams = build_cameras_sequence_and_static(refs)
    epk.pack_all_external_images()

    if do_save:
        os.makedirs(os.path.dirname(OUT_BLEND), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
        print(f"[SAVED BLEND] {OUT_BLEND}", flush=True)

    if do_captures:
        capture_review_previews(markers, static_cams)

    print("[DONE] Escena Puerto de Florida + capturas de revision completadas.", flush=True)


if __name__ == "__main__":
    build_all(do_captures=True, do_save=True)
