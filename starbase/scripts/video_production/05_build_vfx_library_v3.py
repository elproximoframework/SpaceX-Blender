# -*- coding: utf-8 -*-
"""
Fase 6: Librería Reutilizable de VFX y Look-Dev Cinematográfico Cycles AgX (`starship_vfx_library_v3.blend`)
Colecciones listas para Link/Append en cualquier plano del vídeo (compatibles con Cycles AgX y EEVEE):
  1. VFX_01_Welding_Sparks       — Chispas balísticas incandescentes + luz de soldadura láser (Starfactory)
  2. VFX_02_Cryo_Vents_And_Frost — Plumas descendentes de vapor criogénico frío (LOX/CH4/Torre/SQD/BQD)
  3. VFX_03_Raptor3_Plume_Master — Pluma unitaria Raptor 3 (metano azul-violeta + diamantes de Mach) + Clúster 33x (20+10+3)
  4. VFX_04_Pad2_Deluge_Plume    — Doble columna horizontal de vapor iluminado en naranja para trinchera bicameral Pad 2
  5. VFX_05_HotStaging_Ring_Plume— Chorro anular dorado/naranja atravesando la celosía Warren Truss HSR
  6. VFX_06_Reentry_Plasma_Envelope — Envolvente hipersónica violeta/magenta/rosa + incandescencia naranja en barlovento
  7. LookDev_Presets_AgX         — 5 entornos World de Boca Chica/Órbita + Compositor físico (Glare Fog Glow)
"""
import importlib.util
import math
import os
import random
import sys
import bpy
import bmesh
from mathutils import Vector, Matrix

SHIP_SCRIPTS_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\scripts\ship_v3_modular"
STARBASE_DIR     = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase"
OUT_BLEND        = os.path.join(STARBASE_DIR, "video_production", "starship_vfx_library_v3.blend")
PREVIEW_DIR      = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\docs\block3\05_auditoria_blenders_existentes\capturas_fase6_vfx"
os.makedirs(os.path.dirname(OUT_BLEND), exist_ok=True)
os.makedirs(PREVIEW_DIR, exist_ok=True)

spec = importlib.util.spec_from_file_location("_ship_common", os.path.join(SHIP_SCRIPTS_DIR, "02_ship_common_materials.py"))
sc = importlib.util.module_from_spec(spec)
sys.modules["_ship_common"] = sc
spec.loader.exec_module(sc)


# ------------------------------------------------------------------ SHADERS VFX (CYCLES + EEVEE)

def build_raptor_plume_shader(name="VFX_Mat_Raptor3_MachPlume"):
    """Shader Principled BSDF (Alpha + Emission) compatible 100% con Cycles AgX y EEVEE Next:
      - Núcleo Methalox violeta-azul-blanco con ondas periódicas de diamantes de Mach (Wave Z)
      - Desvanecimiento suave en bordes (Layer Weight Facing) y hacia la punta inferior (Generated Z)
    """
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.05, 0.08, 0.25, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.8
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])

    # Diamantes de Mach periódicos a lo largo de Z (Generated Z: 1=tobera arriba, 0=punta abajo)
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = 'BANDS'
    wave.bands_direction = 'Z'
    wave.inputs["Scale"].default_value = 3.2
    wave.inputs["Distortion"].default_value = 0.6
    nt.links.new(tc.outputs["Generated"], wave.inputs["Vector"])

    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.45
    inv_f = nt.nodes.new("ShaderNodeMath")
    inv_f.operation = 'SUBTRACT'
    inv_f.inputs[0].default_value = 1.0
    nt.links.new(lw.outputs["Facing"], inv_f.inputs[1])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.15
    ramp.color_ramp.elements[0].color = (0.16, 0.28, 1.0, 1.0)
    e_mid = ramp.color_ramp.elements.new(0.60)
    e_mid.color = (0.72, 0.56, 1.0, 1.0)
    ramp.color_ramp.elements[1].position = 0.88
    ramp.color_ramp.elements[1].color = (1.0, 0.90, 0.72, 1.0)
    nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Emission Color"])

    m_wave = nt.nodes.new("ShaderNodeMath")
    m_wave.operation = 'MULTIPLY_ADD'
    m_wave.inputs[1].default_value = 0.85
    m_wave.inputs[2].default_value = 0.30
    nt.links.new(wave.outputs["Fac"], m_wave.inputs[0])

    m_z = nt.nodes.new("ShaderNodeMath")
    m_z.operation = 'MULTIPLY'
    nt.links.new(sep.outputs["Z"], m_z.inputs[0])
    nt.links.new(inv_f.outputs["Value"], m_z.inputs[1])

    m_alpha = nt.nodes.new("ShaderNodeMath")
    m_alpha.operation = 'MULTIPLY'
    nt.links.new(m_z.outputs["Value"], m_alpha.inputs[0])
    nt.links.new(m_wave.outputs["Value"], m_alpha.inputs[1])
    nt.links.new(m_alpha.outputs["Value"], bsdf.inputs["Alpha"])

    m_gain = nt.nodes.new("ShaderNodeMath")
    m_gain.operation = 'MULTIPLY'
    m_gain.inputs[1].default_value = 16.0
    nt.links.new(m_alpha.outputs["Value"], m_gain.inputs[0])
    nt.links.new(m_gain.outputs["Value"], bsdf.inputs["Emission Strength"])
    return m


def build_reentry_plasma_shader(name="VFX_Mat_Reentry_Plasma_Magenta"):
    """Shader Principled (Alpha + Emission) de plasma hipersónico real (violeta/magenta/rosa + naranja)."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.35, 0.05, 0.45, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.85
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.5, 1.5, 0.35)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 0.22
    noise.inputs["Detail"].default_value = 7.0
    noise.inputs["Distortion"].default_value = 1.4
    nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])

    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.42

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.22
    ramp.color_ramp.elements[0].color = (0.45, 0.08, 0.98, 1.0)  # Violeta plasma ionizado
    e1 = ramp.color_ramp.elements.new(0.54)
    e1.color = (1.0, 0.14, 0.58, 1.0)                            # Magenta/rosa intenso
    ramp.color_ramp.elements[1].position = 0.82
    ramp.color_ramp.elements[1].color = (1.0, 0.65, 0.25, 1.0)   # Naranja-blanco borde de ataque
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Emission Color"])

    mul_s = nt.nodes.new("ShaderNodeMath")
    mul_s.operation = 'MULTIPLY'
    nt.links.new(lw.outputs["Facing"], mul_s.inputs[0])
    nt.links.new(noise.outputs["Fac"], mul_s.inputs[1])

    mr_a = nt.nodes.new("ShaderNodeMapRange")
    mr_a.inputs["From Min"].default_value = 0.05
    mr_a.inputs["From Max"].default_value = 0.55
    mr_a.inputs["To Min"].default_value = 0.08
    mr_a.inputs["To Max"].default_value = 0.85
    nt.links.new(mul_s.outputs["Value"], mr_a.inputs["Value"])
    nt.links.new(mr_a.outputs["Result"], bsdf.inputs["Alpha"])

    mul_g = nt.nodes.new("ShaderNodeMath")
    mul_g.operation = 'MULTIPLY'
    mul_g.inputs[1].default_value = 18.0
    nt.links.new(mul_s.outputs["Value"], mul_g.inputs[0])
    nt.links.new(mul_g.outputs["Value"], bsdf.inputs["Emission Strength"])
    return m


def build_hotstage_plume_shader(name="VFX_Mat_HotStaging_GoldRing"):
    """Shader Principled (Alpha + Emission) de chorro anular dorado/naranja atravesando la celosía Warren Truss."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.85, 0.35, 0.05, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.85
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1.6
    noise.inputs["Detail"].default_value = 6.0
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])

    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.42
    inv_f = nt.nodes.new("ShaderNodeMath")
    inv_f.operation = 'SUBTRACT'
    inv_f.inputs[0].default_value = 1.0
    nt.links.new(lw.outputs["Facing"], inv_f.inputs[1])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.20
    ramp.color_ramp.elements[0].color = (1.0, 0.28, 0.03, 1.0)
    ramp.color_ramp.elements[1].position = 0.78
    ramp.color_ramp.elements[1].color = (1.0, 0.88, 0.45, 1.0)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Emission Color"])

    mr_a = nt.nodes.new("ShaderNodeMapRange")
    mr_a.inputs["From Min"].default_value = 0.1
    mr_a.inputs["From Max"].default_value = 0.9
    mr_a.inputs["To Min"].default_value = 0.15
    mr_a.inputs["To Max"].default_value = 0.82
    nt.links.new(inv_f.outputs["Value"], mr_a.inputs["Value"])
    nt.links.new(mr_a.outputs["Result"], bsdf.inputs["Alpha"])

    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = 'MULTIPLY'
    mul.inputs[1].default_value = 14.0
    nt.links.new(inv_f.outputs["Value"], mul.inputs[0])
    nt.links.new(mul.outputs["Value"], bsdf.inputs["Emission Strength"])
    return m


def build_deluge_steam_shader(name="VFX_Mat_Pad2_DelugeSteam", warm_core=True):
    """Vapor denso turbulento de diluvio bicameral Pad 2 (iluminación naranja interna -> vapor blanco) o vapor criogénico."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.86, 0.90, 0.95, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.92
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 0.35 if warm_core else 1.2
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Roughness"].default_value = 0.65
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])

    mr_a = nt.nodes.new("ShaderNodeMapRange")
    mr_a.inputs["From Min"].default_value = 0.35
    mr_a.inputs["From Max"].default_value = 0.72
    mr_a.inputs["To Min"].default_value = 0.08
    mr_a.inputs["To Max"].default_value = 0.88 if warm_core else 0.52
    nt.links.new(noise.outputs["Fac"], mr_a.inputs["Value"])
    nt.links.new(mr_a.outputs["Result"], bsdf.inputs["Alpha"])

    if warm_core:
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
        # Brillo naranja fuerte cerca de la boca de la trinchera (X/Y cerca del centro)
        mr_e = nt.nodes.new("ShaderNodeMapRange")
        mr_e.inputs["From Min"].default_value = 0.0
        mr_e.inputs["From Max"].default_value = 0.55
        mr_e.inputs["To Min"].default_value = 4.5
        mr_e.inputs["To Max"].default_value = 0.0
        nt.links.new(sep.outputs["X"], mr_e.inputs["Value"])
        bsdf.inputs["Emission Color"].default_value = (1.0, 0.42, 0.08, 1.0)
        nt.links.new(mr_e.outputs["Result"], bsdf.inputs["Emission Strength"])
    return m


# ------------------------------------------------------------------ CONSTRUCTORES VFX

def build_vfx_01_sparks(parent_coll, offset=(0, 0, 0)):
    coll = sc.get_coll("VFX_01_Welding_Sparks", parent_coll)
    root = sc.make_empty("VFX_Welding_Sparks_Root", offset, coll, size=0.8)
    mat_sp = sc.make_mat("VFX_Mat_WeldSpark_Glow", "#FFF2C2", metallic=0.0, roughness=0.2, emit_hex="#FFAE38", emit_str=28.0)

    rng = random.Random(42)
    bm = bmesh.new()
    for i in range(95):
        az = rng.uniform(0.0, 2.0 * math.pi)
        el = rng.uniform(-0.75, 0.55)
        dist = rng.uniform(0.18, 2.45)
        length = rng.uniform(0.12, 0.42)
        p0 = Vector((dist * math.cos(el) * math.cos(az), dist * math.cos(el) * math.sin(az), dist * math.sin(el) - 0.18 * dist * dist))
        vel = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el) - 0.36 * dist)).normalized()
        p1 = p0 + vel * length
        q = Vector((0, 0, 1)).rotation_difference(vel)
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=6,
                              radius1=0.012, radius2=0.003, depth=length,
                              matrix=Matrix.Translation((p0 + p1) * 0.5) @ q.to_matrix().to_4x4())
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    sc.link_mesh("VFX_Welding_Sparks_Burst_95x", bm, mat_sp, coll, root, smooth=False)

    ld = bpy.data.lights.new("VFX_Weld_Arc_Light", type='POINT')
    ld.energy = 8500.0
    ld.color = (0.75, 0.88, 1.0)
    lo = bpy.data.objects.new("VFX_Weld_Arc_Light", ld)
    lo.parent = root
    coll.objects.link(lo)
    return root


def build_vfx_02_cryo_vents(parent_coll, offset=(0, 0, 0)):
    coll = sc.get_coll("VFX_02_Cryo_Vents_And_Frost", parent_coll)
    root = sc.make_empty("VFX_Cryo_Vent_Plume_Root", offset, coll, size=0.8)
    mat_cryo = build_deluge_steam_shader("VFX_Mat_Cryo_ColdVapor", warm_core=False)

    bm = bmesh.new()
    # Pluma criogénica cayendo por densidad negativa (Buoyancy = -1.5) en curva parabólica descendente
    n_seg, n_u = 18, 20
    rows = []
    for i in range(n_seg + 1):
        t = i / n_seg
        cx = t * 5.8
        cz = -3.8 * (t ** 1.85)
        r = 0.14 + 1.45 * (t ** 0.85)
        row = []
        for j in range(n_u):
            ang = 2.0 * math.pi * j / n_u
            wob = 1.0 + 0.15 * math.sin(ang * 3.0 + t * 8.0)
            row.append(bm.verts.new((cx, r * wob * math.cos(ang), cz + r * wob * math.sin(ang))))
        rows.append(row)
    for i in range(n_seg):
        for j in range(n_u):
            jn = (j + 1) % n_u
            bm.faces.new((rows[i][j], rows[i][jn], rows[i + 1][jn], rows[i + 1][j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    sc.link_mesh("VFX_Cryo_Vent_Cascading_Vapor", bm, mat_cryo, coll, root, smooth=True)
    return root


def build_vfx_03_raptor3_plumes(parent_coll, offset=(0, 0, 0)):
    coll = sc.get_coll("VFX_03_Raptor3_Plume_Master", parent_coll)
    root = sc.make_empty("VFX_Raptor3_Cluster33_Root", offset, coll, size=2.0)
    mat_plume = build_raptor_plume_shader()

    # Crear 1 malla maestra de pluma Raptor 3 SL (L = 16.5 m, cono ligeramente expandido)
    bm = bmesh.new()
    n_z, n_s = 16, 20
    rows = []
    for i in range(n_z + 1):
        t = i / n_z  # 0 = boca tobera, 1 = cola pluma en -16.5 m
        z = -16.5 * t
        # Ligera contracción/expansión imitando ondas de choque de Mach
        r = 0.56 * (1.0 + 0.85 * (t ** 0.75) + 0.08 * math.sin(t * 22.0)) * (1.0 - 0.35 * (t ** 2.2))
        rows.append([bm.verts.new((r * math.cos(2 * math.pi * j / n_s),
                                   r * math.sin(2 * math.pi * j / n_s), z)) for j in range(n_s)])
    for i in range(n_z):
        for j in range(n_s):
            jn = (j + 1) % n_s
            bm.faces.new((rows[i][j], rows[i][jn], rows[i + 1][jn], rows[i + 1][j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    sc.apply_cylindrical_uv(bm, radius_ref=0.6)
    me_plume = bpy.data.meshes.new("VFX_Raptor3_SL_Plume_Master_Mesh")
    bm.to_mesh(me_plume)
    bm.free()
    me_plume.polygons.foreach_set("use_smooth", [True] * len(me_plume.polygons))
    me_plume.materials.append(mat_plume)

    # Instanciar las 33 plumas en las 3 coronas exactas del Booster Block 3 (3 + 10 + 20)
    c_c3  = sc.get_coll("Cluster_Center3", coll)
    c_m10 = sc.get_coll("Cluster_Mid10", coll)
    c_o20 = sc.get_coll("Cluster_Outer20", coll)

    def spawn(cname, target_c, r_m, deg, z_off=0.0):
        rad = math.radians(deg)
        ob = bpy.data.objects.new(cname, me_plume)
        ob.location = (r_m * math.cos(rad), r_m * math.sin(rad), z_off)
        ob.parent = root
        target_c.objects.link(ob)

    for i, deg in enumerate((90.0, 210.0, 330.0), start=1):
        spawn(f"VFX_Plume_E{i:02d}_CenterSL", c_c3, 0.810, deg, 0.0)
    for i in range(10):
        spawn(f"VFX_Plume_E{i + 4:02d}_MidSL", c_m10, 2.170, 18.0 + 36.0 * i, 0.0)
    for i in range(20):
        spawn(f"VFX_Plume_E{i + 14:02d}_OuterBoost", c_o20, 3.890, 9.0 + 18.0 * i, 0.14)

    # Luz intensa bajo el clúster de 33 motores
    ld = bpy.data.lights.new("VFX_Cluster33_PlumeLight", type='POINT')
    ld.energy = 850000.0
    ld.color = (0.72, 0.78, 1.0)
    lo = bpy.data.objects.new("VFX_Cluster33_PlumeLight", ld)
    lo.location = (0.0, 0.0, -7.5)
    lo.parent = root
    coll.objects.link(lo)
    return root


def build_vfx_04_pad2_deluge(parent_coll, offset=(0, 0, 0)):
    coll = sc.get_coll("VFX_04_Pad2_Deluge_Plume", parent_coll)
    root = sc.make_empty("VFX_Pad2_Bicameral_Deluge_Root", offset, coll, size=2.0)
    mat_del = build_deluge_steam_shader("VFX_Mat_Pad2_DelugeSteam", warm_core=True)

    # Doble columna horizontal opuesta (+X / -X local) emergiendo de la trinchera bicameral
    rng = random.Random(7)
    for side, sx in (("East", 1.0), ("West", -1.0)):
        bm = bmesh.new()
        for ip in range(18):
            t = ip / 17.0
            px = sx * (3.5 + t * 34.0)
            py = rng.uniform(-2.8, 2.8) * (0.4 + t)
            pz = 2.2 + 7.5 * (t ** 1.35) + rng.uniform(-1.0, 1.8)
            rad = 2.8 + 5.8 * (t ** 0.85)
            bmesh.ops.create_icosphere(bm, subdivisions=2, radius=rad, matrix=Matrix.Translation((px, py, pz)))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        sc.link_mesh(f"VFX_Pad2_Deluge_Billow_{side}", bm, mat_del, coll, root, smooth=True)
    return root


def build_vfx_05_hotstaging(parent_coll, offset=(0, 0, 0)):
    coll = sc.get_coll("VFX_05_HotStaging_Ring_Plume", parent_coll)
    root = sc.make_empty("VFX_HotStaging_WarrenTruss_Root", offset, coll, size=1.8)
    mat_hs = build_hotstage_plume_shader()

    # Anillo de chorro radial dorado atravesando las 20 bahías V de la celosía Warren Truss
    bm = bmesh.new()
    for k in range(20):
        ang = math.radians(k * 18.0)
        c, s = math.cos(ang), math.sin(ang)
        p0 = Vector((4.3 * c, 4.3 * s, 1.4))
        p1 = Vector((11.5 * c, 11.5 * s, -0.8))
        dv = p1 - p0
        q = Vector((0, 0, 1)).rotation_difference(dv.normalized())
        bmesh.ops.create_cone(bm, cap_ends=False, cap_tris=False, segments=12,
                              radius1=0.65, radius2=1.95, depth=dv.length,
                              matrix=Matrix.Translation((p0 + p1) * 0.5) @ q.to_matrix().to_4x4())
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    sc.link_mesh("VFX_HotStaging_20Jets_Ring", bm, mat_hs, coll, root, smooth=True)
    return root


def build_vfx_06_reentry_plasma(parent_coll, offset=(0, 0, 0)):
    coll = sc.get_coll("VFX_06_Reentry_Plasma_Envelope", parent_coll)
    root = sc.make_empty("VFX_Reentry_Plasma_Ship_Root", offset, coll, size=2.0)
    mat_pl = build_reentry_plasma_shader()

    # Envolvente de onda de choque (bow shock) rodeando la cara de barlovento (-Y) de una Ship de 52 m!
    bm = bmesh.new()
    n_z, n_arc = 28, 36
    rows = []
    for iz in range(n_z + 1):
        z = -1.5 + 55.0 * (iz / n_z)
        if z < 38.4:
            r_base = 4.95 + 0.65 * (1.0 - max(0.0, z) / 38.4)
        else:
            r_base = sc.nosecone_radius(min(sc.NC_H, z - 38.4)) + 0.55
        row = []
        for ia in range(n_arc + 1):
            ang = math.radians(150.0 + 240.0 * (ia / n_arc))
            # Envolvente más abierta hacia sotavento formando la estela de plasma magenta
            r_wake = r_base + (1.4 * abs(math.cos(ang)) if math.sin(ang) > -0.2 else 0.0)
            row.append(bm.verts.new((r_wake * math.cos(ang), r_wake * math.sin(ang) - 0.35, z)))
        rows.append(row)
    for iz in range(n_z):
        for ia in range(n_arc):
            bm.faces.new((rows[iz][ia], rows[iz][ia + 1], rows[iz + 1][ia + 1], rows[iz + 1][ia]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    sc.link_mesh("VFX_Reentry_BowShock_Plasma_Shell", bm, mat_pl, coll, root, smooth=True)
    return root


def create_lookdev_worlds_and_compositor(scene):
    """Crea 5 Worlds cinematográficos (Boca Chica Amanecer/Mediodía/Atardecer/Noche + Espacio) y Compositor AgX."""
    presets = [
        ("World_BocaChica_Sunrise",          (0.65, 0.36, 0.22, 1.0), 1.1),
        ("World_BocaChica_Noon",             (0.32, 0.52, 0.78, 1.0), 1.35),
        ("World_BocaChica_Sunset",           (0.72, 0.30, 0.14, 1.0), 1.0),
        ("World_BocaChica_Night_Floodlights",(0.015, 0.022, 0.042, 1.0), 0.75),
        ("World_Deep_Space_Orbit",           (0.002, 0.003, 0.006, 1.0), 1.0),
    ]
    for wname, col, strength in presets:
        w = bpy.data.worlds.new(wname)
        w.use_fake_user = True
        w.use_nodes = True
        bg = next((n for n in w.node_tree.nodes if n.type == 'BACKGROUND'), None)
        if bg:
            bg.inputs["Color"].default_value = col
            bg.inputs["Strength"].default_value = strength

    # Usar fondo nocturno para máxima legibilidad de las capturas VFX!
    scene.world = bpy.data.worlds["World_BocaChica_Night_Floodlights"]
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'

    # Compositor físico compatible con Blender 5.1 (compositing_node_group) con Glare Fog Glow
    try:
        ct = getattr(scene, "compositing_node_group", None)
        if ct is None and hasattr(scene, "compositing_node_group"):
            ct = bpy.data.node_groups.new("Starship_VFX_Compositor", "CompositorNodeTree")
            scene.compositing_node_group = ct
        if ct is not None:
            ct.nodes.clear()
            rl = ct.nodes.new("CompositorNodeRLayers")
            gl = ct.nodes.new("CompositorNodeGlare")
            gl.glare_type = 'FOG_GLOW'
            if "Threshold" in gl.inputs:
                gl.inputs["Threshold"].default_value = 1.2
            elif hasattr(gl, "threshold"):
                gl.threshold = 1.2
            out_n = ct.nodes.new("NodeGroupOutput") if "CompositorNodeComposite" not in dir(bpy.types) else ct.nodes.new("CompositorNodeComposite")
            ct.links.new(rl.outputs["Image"], gl.inputs["Image"])
            if "Image" in out_n.inputs:
                ct.links.new(gl.outputs["Image"], out_n.inputs["Image"])
            elif len(out_n.inputs) > 0:
                ct.links.new(gl.outputs["Image"], out_n.inputs[0])
    except Exception as exc:
        print("  [INFO] Compositor skip:", exc)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.render.engine = 'CYCLES'

    root_coll = sc.get_coll("STARSHIP_VFX_LIBRARY_V3")
    create_lookdev_worlds_and_compositor(scene)

    # Disponer los 6 módulos VFX en galería ordenada (separados en X para inspección limpia y Link/Append individual)
    build_vfx_03_raptor3_plumes(root_coll, offset=(0.0, 0.0, 18.0))
    build_vfx_05_hotstaging(root_coll,     offset=(0.0, 0.0, 32.0))
    build_vfx_06_reentry_plasma(root_coll, offset=(68.0, 0.0, 0.0))
    build_vfx_04_pad2_deluge(root_coll,    offset=(-110.0, 0.0, 0.0))
    build_vfx_02_cryo_vents(root_coll,     offset=(-110.0, -18.0, 12.0))
    build_vfx_01_sparks(root_coll,         offset=(-92.0, -14.0, 4.0))

    # Luz sutil para leer volumen de vapor del diluvio
    ld = bpy.data.lights.new("VFX_Preview_Fill", type='SUN')
    ld.energy = 1.4
    lo = bpy.data.objects.new("VFX_Preview_Fill", ld)
    lo.rotation_euler = (math.radians(52), 0, math.radians(-30))
    root_coll.objects.link(lo)

    def make_cam(name, loc, target, lens=34.0):
        cd = bpy.data.cameras.new(name)
        cd.lens = lens
        cd.clip_end = 1500.0
        co = bpy.data.objects.new(name, cd)
        co.location = loc
        co.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        root_coll.objects.link(co)
        return co

    cam1 = make_cam("Cam_VFX_01_Raptor33_HotStage", (26.0, -34.0, 22.0), (0.0, 0.0, 18.0), lens=30.0)
    cam2 = make_cam("Cam_VFX_02_Reentry_Plasma",    (102.0, -56.0, 32.0), (68.0, 0.0, 26.0), lens=32.0)
    cam3 = make_cam("Cam_VFX_03_Deluge_Cryo_Sparks",(-100.0, -68.0, 18.0), (-106.0, -4.0, 6.0), lens=30.0)

    all_m = [o for o in scene.objects if o.type == 'MESH']
    uv_ok = sum(1 for o in all_m if len(o.data.uv_layers) > 0)
    print(f"AUDIT VFX LIBRARY | Meshes: {len(all_m)} | UV: {uv_ok}/{len(all_m)} ({100.0*uv_ok/max(1,len(all_m)):.1f}%) | Worlds: {len(bpy.data.worlds)}")

    # 3 capturas rápidas EEVEE
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.image_settings.file_format = 'PNG'
    for cam, fn in (
        (cam1, "01_vfx_raptor3_33cluster_hotstage.png"),
        (cam2, "02_vfx_reentry_plasma_magenta.png"),
        (cam3, "03_vfx_pad2_deluge_cryo_sparks.png"),
    ):
        scene.camera = cam
        scene.render.resolution_x = 1280
        scene.render.resolution_y = 720
        scene.render.filepath = os.path.join(PREVIEW_DIR, fn)
        bpy.ops.render.render(write_still=True)
        print("SNAPSHOT:", fn)

    scene.camera = cam1
    scene.render.engine = 'CYCLES'
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    print("GUARDADO VFX LIBRARY:", OUT_BLEND)


if __name__ == "__main__":
    main()
