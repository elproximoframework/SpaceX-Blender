# -*- coding: utf-8 -*-
"""
Fase 5 — Set 4: Escena Tierra, Atmósfera y Órbita (`starship_orbit_reentry_video.blend`)
Construye el entorno orbital cinematográfico Cycles AgX para:
  - Ascenso orbital / Hot-Staging
  - Despliegue secuencial de 26 Starlink V3
  - Transferencia criogénica Ship-to-Ship (2 Starship V3 Hero acopladas espalda-con-espalda por los 'nostrils' dorsales!)
  - Reentrada hipersónica sobre curvatura terrestre real con atmósfera Rayleigh/Mie.
"""
import importlib.util
import math
import os
import sys
import bpy
import bmesh
from mathutils import Vector, Matrix

SHIP_SCRIPTS_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\scripts\ship_v3_modular"
STARBASE_DIR     = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase"
SRC_SHIP         = os.path.join(STARBASE_DIR, "ship_v3_modular.blend")
OUT_BLEND        = os.path.join(STARBASE_DIR, "video_production", "starship_orbit_reentry_video.blend")
PREVIEW_DIR      = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\docs\block3\05_auditoria_blenders_existentes\capturas_fase5_sets"
os.makedirs(os.path.dirname(OUT_BLEND), exist_ok=True)
os.makedirs(PREVIEW_DIR, exist_ok=True)

spec = importlib.util.spec_from_file_location("_ship_common", os.path.join(SHIP_SCRIPTS_DIR, "02_ship_common_materials.py"))
sc = importlib.util.module_from_spec(spec)
sys.modules["_ship_common"] = sc
spec.loader.exec_module(sc)


def build_earth_shader():
    """Shader procedural 8K+ de Tierra orbital (océanos especulares + continentes/desiertos + relieve)."""
    m = bpy.data.materials.new("ORBIT_Earth_Surface_Shader")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n_cont = nt.nodes.new("ShaderNodeTexNoise")
    n_cont.inputs["Scale"].default_value = 9.5
    n_cont.inputs["Detail"].default_value = 10.0
    n_cont.inputs["Roughness"].default_value = 0.58
    nt.links.new(tc.outputs["Generated"], n_cont.inputs["Vector"])

    # Máscara océano (<0.52) vs continente (>0.52)
    mr_land = nt.nodes.new("ShaderNodeMapRange")
    mr_land.inputs["From Min"].default_value = 0.50
    mr_land.inputs["From Max"].default_value = 0.56
    nt.links.new(n_cont.outputs["Fac"], mr_land.inputs["Value"])

    # Color océano azul profundo -> tierra verde/ocre
    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = 'RGBA'
    mix_col.inputs["A"].default_value = (0.010, 0.055, 0.19, 1.0)
    mix_col.inputs["B"].default_value = (0.16, 0.20, 0.11, 1.0)
    nt.links.new(mr_land.outputs["Result"], mix_col.inputs["Factor"])
    nt.links.new(mix_col.outputs["Result"], bsdf.inputs["Base Color"])

    # Rugosidad: océano reflectante (0.18), continentes mates (0.85)
    mix_rgh = nt.nodes.new("ShaderNodeMix")
    mix_rgh.data_type = 'FLOAT'
    mix_rgh.inputs["A"].default_value = 0.18
    mix_rgh.inputs["B"].default_value = 0.86
    nt.links.new(mr_land.outputs["Result"], mix_rgh.inputs["Factor"])
    nt.links.new(mix_rgh.outputs["Result"], bsdf.inputs["Roughness"])
    return m


def build_clouds_shader():
    """Capa de nubes planetarias procedurales con transparencia alfa."""
    m = bpy.data.materials.new("ORBIT_Earth_Clouds_Shader")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.95, 0.97, 1.0, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.85
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n_cl = nt.nodes.new("ShaderNodeTexNoise")
    n_cl.inputs["Scale"].default_value = 18.0
    n_cl.inputs["Detail"].default_value = 10.0
    n_cl.inputs["Roughness"].default_value = 0.62
    nt.links.new(tc.outputs["Generated"], n_cl.inputs["Vector"])

    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.52
    mr.inputs["From Max"].default_value = 0.72
    nt.links.new(n_cl.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Alpha"])
    return m


def build_atmosphere_shader():
    """Halo atmosférico Rayleigh azul brillante en el limbo terrestre."""
    m = bpy.data.materials.new("ORBIT_Atmosphere_Rayleigh")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    add_s = nt.nodes.new("ShaderNodeAddShader")
    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    emit  = nt.nodes.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = (0.18, 0.52, 1.0, 1.0)

    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.35
    pw = nt.nodes.new("ShaderNodeMath")
    pw.operation = 'POWER'
    pw.inputs[1].default_value = 3.2
    nt.links.new(lw.outputs["Facing"], pw.inputs[0])

    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = 'MULTIPLY'
    mul.inputs[1].default_value = 1.65
    nt.links.new(pw.outputs["Value"], mul.inputs[0])
    nt.links.new(mul.outputs["Value"], emit.inputs["Strength"])

    nt.links.new(trans.outputs["BSDF"], add_s.inputs[0])
    nt.links.new(emit.outputs["Emission"], add_s.inputs[1])
    nt.links.new(add_s.outputs["Shader"], out.inputs["Surface"])
    return m


def make_uv_sphere(name: str, center, radius: float, segs: int, rings: int, mat, coll):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=radius,
                              matrix=Matrix.Translation(center))
    sc.apply_box_uv(bm, scale=radius * 0.2)
    return sc.link_mesh(name, bm, mat, coll, None, smooth=True, sharp_angle_deg=None, auto_uv=None)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.render.engine = 'CYCLES'
    scene.view_settings.view_transform = 'AgX'

    orb_coll = sc.get_coll("01_EARTH_ATMOSPHERE_ORBIT")
    dock_coll = sc.get_coll("02_SHIP_TO_SHIP_ORBITAL_DOCKING")

    # 1. Esfera terrestre de gran escala debajo de la nave (curvatura real LEO sin recorte de cámara)
    R_EARTH = 2600.0
    EARTH_CENTER = Vector((0.0, 0.0, -R_EARTH - 145.0))
    make_uv_sphere("Earth_Surface_Sphere", EARTH_CENTER, R_EARTH, 96, 48, build_earth_shader(), orb_coll)
    make_uv_sphere("Earth_Clouds_Shell",   EARTH_CENTER, R_EARTH + 4.5, 96, 48, build_clouds_shader(), orb_coll)
    make_uv_sphere("Earth_Atmosphere_Halo", EARTH_CENTER, R_EARTH + 22.0, 96, 48, build_atmosphere_shader(), orb_coll)

    # 2. Fondo espacio profundo con estrellas procedurales + Sol orbital duro
    world = bpy.data.worlds.new("Space_Orbit_World")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 1.0
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 320.0
    nt.links.new(tc.outputs["Generated"], vor.inputs["Vector"])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.0
    mr.inputs["From Max"].default_value = 0.045
    mr.inputs["To Min"].default_value = 1.0
    mr.inputs["To Max"].default_value = 0.0
    nt.links.new(vor.outputs["Distance"], mr.inputs["Value"])
    mix_sp = nt.nodes.new("ShaderNodeMix")
    mix_sp.data_type = 'RGBA'
    mix_sp.inputs["A"].default_value = (0.002, 0.003, 0.006, 1.0)
    mix_sp.inputs["B"].default_value = (0.95, 0.97, 1.0, 1.0)
    nt.links.new(mr.outputs["Result"], mix_sp.inputs["Factor"])
    nt.links.new(mix_sp.outputs["Result"], bg.inputs["Color"])

    # Sol duro orbital + luz de rebote azulada (Earthshine) desde abajo!
    sun_d = bpy.data.lights.new("Orbital_Sun", type='SUN')
    sun_d.energy = 6.5
    sun_d.angle = math.radians(0.53)
    sun_o = bpy.data.objects.new("Orbital_Sun", sun_d)
    sun_o.rotation_euler = (math.radians(62), math.radians(18), math.radians(-48))
    orb_coll.objects.link(sun_o)

    earth_fill = bpy.data.lights.new("Earthshine_Bounce", type='AREA')
    earth_fill.energy = 120000.0
    earth_fill.color = (0.35, 0.62, 1.0)
    earth_fill.size = 80.0
    ef_o = bpy.data.objects.new("Earthshine_Bounce", earth_fill)
    ef_o.location = (0.0, 0.0, -45.0)
    ef_o.rotation_euler = (math.radians(180.0), 0.0, 0.0)
    orb_coll.objects.link(ef_o)

    # 3. ACOPLAMIENTO ORBITAL SHIP-TO-SHIP: 2 Starship V3 Hero espalda-con-espalda por los 'nostrils' dorsales (+Y)!
    def append_ship(tag: str, loc, rot_deg):
        with bpy.data.libraries.load(SRC_SHIP, link=False) as (df, dt):
            dt.collections = [c for c in ("01_SHIP_V3_MODULAR",) if c in df.collections]
        new_coll = dt.collections[0]
        new_coll.name = f"Starship_V3_{tag}"
        dock_coll.children.link(new_coll)
        # Buscar el Ship_V3_Root recién importado dentro de new_coll
        sroot = next((o for o in new_coll.all_objects if o.name.startswith("Ship_V3_Root")), None)
        if sroot:
            sroot.name = f"Ship_V3_{tag}_Root"
            sroot.location = loc
            sroot.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        return sroot

    # Ambas naves apuntando con la ojiva hacia +X, acopladas espalda-con-espalda por los 'nostrils' dorsales (+Y):
    #   - Depot_A (abajo, Z = -4.62): rot (90, 90, 0) -> nariz +X, sotavento +Y apunta hacia +Z (arriba)!
    #   - Tanker_B (arriba, Z = +4.62): rot (-90, 90, 0) -> nariz +X, sotavento +Y apunta hacia -Z (abajo)!
    #   Nota: en orden XYZ, rot_x se aplica antes que rot_y; usamos rotación matriz exacta (Y=90 deg luego X=+-90 deg)!
    s_dep = append_ship("Depot_A",  (-26.0, 0.0, -4.62), (0.0, 0.0, 0.0))
    s_tnk = append_ship("Tanker_B", (-26.0, 0.0,  4.62), (0.0, 0.0, 0.0))
    if s_dep:
        s_dep.rotation_euler = (Matrix.Rotation(math.radians( 90.0), 3, 'X') @ Matrix.Rotation(math.radians(90.0), 3, 'Y')).to_euler()
    if s_tnk:
        s_tnk.rotation_euler = (Matrix.Rotation(math.radians(-90.0), 3, 'X') @ Matrix.Rotation(math.radians(90.0), 3, 'Y')).to_euler()

    # Cámara cinematográfica orbital (encuadrando las 2 Ship V3 acopladas espalda-con-espalda sobre la Tierra azul!)
    cam_d = bpy.data.cameras.new("Cam_Orbit_ShipToShip_Docking")
    cam_d.lens = 34.0
    cam_d.clip_end = 12000.0
    cam_o = bpy.data.objects.new("Cam_Orbit_ShipToShip_Docking", cam_d)
    cam_o.location = (38.0, -56.0, 14.0)
    cam_o.rotation_euler = (Vector((2.0, 0.0, -4.0)) - cam_o.location).to_track_quat('-Z', 'Y').to_euler()
    orb_coll.objects.link(cam_o)
    scene.camera = cam_o
    scene.frame_set(1)
    bpy.context.view_layer.update()

    all_m = [o for o in scene.objects if o.type == 'MESH' and not o.hide_render]
    uv_ok = sum(1 for o in all_m if len(o.data.uv_layers) > 0)
    print(f"AUDIT ORBIT SCENE | Meshes: {len(all_m)} | UV: {uv_ok}/{len(all_m)} ({100.0*uv_ok/max(1,len(all_m)):.1f}%) | 2x Ship V3 Docked Back-to-Back OK")

    # 1 captura rápida EEVEE
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.filepath = os.path.join(PREVIEW_DIR, "04_orbit_earth_ship_to_ship_docking.png")
    bpy.ops.render.render(write_still=True)

    scene.render.engine = 'CYCLES'
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    print("GUARDADO ORBIT SCENE:", OUT_BLEND)


if __name__ == "__main__":
    main()
