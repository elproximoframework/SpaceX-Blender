#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_gigabay_rollout_animation.py

Crea `gigabay_animacion_booster_rollout.blend` a partir de `gigabay.blend` (sin modificar el original)
con:
  1. Entorno exterior completo de Starbase (`11_Exterior_Starbase_Environment`):
     explanada de hormigón de rollout, Highway 4, marisma/dunas de Boca Chica, bahía/Golfo al
     horizonte, palmeras costeras, siluetas contextuales de Starfactory/Megabays/Parking y cielo
     físico Nishita.
  2. Rigging cinemático avanzado (Opción B — Abatimiento Vertical -> Horizontal sobre cunas FWD/AFT):
     - Extensión +1,50 m de las eslingas inferiores del adaptador (holgura limpia de 1,00 m bajo el
       balancín blanco incluso a rot_x = 0° vertical puro).
     - `SPMT_Convoy_Master` agrupando ambos SPMTs (FWD + AFT) para movimiento sincronizado.
     - Doble constraint `CHILD_OF` en `Booster_Bare_Trunnion_Pivot` para transferencia limpia
       Grúa -> Convoy SPMT sin saltos (< 0,001 m).
     - Pivotes de apertura de las eslingas verdes inferiores al desconectarse.
  3. Animación cinematográfica de 24 s (720 frames @ 30 fps, 1920x1080) en 1 plano secuencia continuo:
     - f.1–100:   Puerta cerrada -> apertura telescópica (0 m -> 78 m) revelando Booster vertical
     - f.100–310: Abatimiento acoplado Vertical (0°) -> Horizontal (90°) + traslado de grúa Y:+18 -> -28 m
     - f.310–380: Descenso vertical de precisión sobre ambas cunas FWD y AFT (Z_axis: 11,80 -> 9,05 m)
     - f.380–470: Transferencia Child Of + desconexión de eslingas (±11°) + subida libre del adaptador
     - f.470–700: Rollout sincronizado de los dos SPMTs sacando el Booster horizontal fuera de la Gigabay
     - f.700–720: Pausa panorámica final con la Gigabay y entorno de Starbase.
  4. Optimización EEVEE (eliminación de `Shadow buffer full`).
"""

import math
import os
import random
import bpy
import bmesh
from mathutils import Vector, Matrix

GIGA_SRC = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\gigabay.blend"
ANIM_BLEND = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\gigabay_animacion_booster_rollout.blend"
OUT_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\data\dossiers\gigabay\animacion_rollout"
AUDIT_DIR = os.path.join(OUT_DIR, "audit_keyframes")


# ==============================================================================
# UTILIDADES MATERIALES Y BMESH
# ==============================================================================

def hex_rgb(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    f = lambda v: v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return (f(c[0]), f(c[1]), f(c[2]))


def get_mat(name, col_hex, rough=0.65, metal=0.0, emit_hex=None, estr=0.0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    rgb = hex_rgb(col_hex)
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = max(float(rough), 0.35)
    bsdf.inputs["Metallic"].default_value = min(float(metal), 0.50)
    if emit_hex and estr > 0:
        bsdf.inputs["Emission Color"].default_value = (*hex_rgb(emit_hex), 1.0)
        bsdf.inputs["Emission Strength"].default_value = float(estr)
    m.diffuse_color = (*rgb, 1.0)
    return m


def add_box(bm, x0, x1, y0, y1, z0, z1, mat_idx=0):
    m = Matrix.Translation(((x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5)) @ Matrix.Diagonal((abs(x1 - x0), abs(y1 - y0), abs(z1 - z0), 1.0))
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    vs = set(ret["verts"])
    for f in bm.faces:
        if all(v in vs for v in f.verts):
            f.material_index = mat_idx


def make_mesh_obj(name, bm, mats, col, parent=None, loc=(0, 0, 0)):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    ob.location = loc
    col.objects.link(ob)
    if parent:
        ob.parent = parent
    return ob


# ==============================================================================
# 1. ENTORNO EXTERIOR DE STARBASE + CIELO FÍSICO NISHITA
# ==============================================================================

def build_starbase_exterior(root):
    old = bpy.data.collections.get("11_Exterior_Starbase_Environment")
    if old:
        for o in list(old.all_objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(old)

    col = bpy.data.collections.new("11_Exterior_Starbase_Environment")
    bpy.context.scene.collection.children.link(col)

    m_sand    = get_mat("EXT_BocaChica_Sand",      "#8E7C60", rough=0.95, metal=0.0)
    m_marsh   = get_mat("EXT_Coastal_Marsh",       "#5E6648", rough=0.92, metal=0.0)
    m_water   = get_mat("EXT_Gulf_Bay_Water",      "#2B4F64", rough=0.35, metal=0.15)
    m_apron   = get_mat("EXT_Concrete_Apron",      "#9A9DA0", rough=0.82, metal=0.0)
    m_asphalt = get_mat("EXT_Highway4_Asphalt",    "#2B2D31", rough=0.86, metal=0.0)
    m_yellow  = get_mat("EXT_Road_Line_Yellow",    "#E6B422", rough=0.55, metal=0.0)
    m_white   = get_mat("EXT_Road_Line_White",     "#ECEEF0", rough=0.55, metal=0.0)
    m_grass   = get_mat("EXT_Campus_Grass",        "#4A6E30", rough=0.90, metal=0.0)
    m_trunk   = get_mat("EXT_Palm_Trunk",          "#6B5844", rough=0.90, metal=0.0)
    m_leaf    = get_mat("EXT_Palm_Frond",          "#46692B", rough=0.72, metal=0.0)
    m_bldg_w  = get_mat("EXT_Starbase_Bldg_White", "#CFD4DA", rough=0.60, metal=0.15)
    m_bldg_d  = get_mat("EXT_Starbase_Bldg_Dark",  "#22262C", rough=0.55, metal=0.25)
    m_pole    = get_mat("EXT_LightPole_Steel",     "#3C424A", rough=0.45, metal=0.45)
    m_lamp    = get_mat("EXT_Lamp_Glow",           "#FFF6E5", rough=0.35, metal=0.0, emit_hex="#FFF2D6", estr=4.0)

    # --- Terreno general, marisma, agua al horizonte, explanada hormigón y Highway 4 ---
    bm = bmesh.new()
    mats_ground = [m_sand, m_marsh, m_water, m_apron, m_asphalt, m_yellow, m_white, m_grass]
    # Base terreno arenoso de Boca Chica (2400 x 2400 m)
    add_box(bm, -1200, 1200, -1200, 1200, -1.20, -0.45, 0)
    # Franjas de marisma costera al Sur/Oeste
    add_box(bm, -1200, 1200, -900, -210, -0.46, -0.36, 1)
    add_box(bm, -1200, -140, -210, 800,  -0.46, -0.36, 1)
    # Agua de la bahía / Golfo en el horizonte Sur y Este lejano
    add_box(bm, -1200, 1200, -1200, -520, -0.40, -0.30, 2)
    # Gran explanada de hormigón de rollout rodeando la Gigabay (cota exacta Z = -0.02 m para cero Z-fighting con losa interior Z=0)
    add_box(bm, -210, 240, -162, 140, -0.45, -0.02, 3)
    # Rampas/prolongación de los dos corredores (Oeste X=-28 y Este X=+28) hacia la explanada Sur
    for cx in (-28.0, 28.0):
        # Líneas laterales amarillas de seguridad prolongadas hasta Highway 4
        add_box(bm, cx - 9.0, cx - 8.75, -160, -47.5, -0.02, -0.008, 5)
        add_box(bm, cx + 8.75, cx + 9.0, -160, -47.5, -0.02, -0.008, 5)
        # Línea discontinua central de guía SPMT
        for yseg in range(-154, -48, 8):
            add_box(bm, cx - 0.12, cx + 0.12, yseg, yseg + 4.0, -0.02, -0.008, 5)
    # Juntas de hormigón en la explanada exterior
    for jx in range(-180, 220, 20):
        add_box(bm, jx - 0.04, jx + 0.04, -160, -48, -0.02, -0.012, 4)
    for jy in range(-160, -48, 16):
        add_box(bm, -190, 220, jy - 0.04, jy + 0.04, -0.02, -0.012, 4)
    # Franja verde/césped campus entre explanada y Highway 4
    add_box(bm, -320, 380, -168, -160, -0.45, -0.04, 7)
    # Highway 4 (asfalto 16 m de ancho, Y = -184..-168)
    add_box(bm, -1200, 1200, -184, -168, -0.45, -0.01, 4)
    # Doble línea amarilla central y bordes blancos de Highway 4
    add_box(bm, -1200, 1200, -176.35, -176.15, -0.01, 0.004, 5)
    add_box(bm, -1200, 1200, -175.85, -175.65, -0.01, 0.004, 5)
    add_box(bm, -1200, 1200, -168.7,  -168.5,  -0.01, 0.004, 6)
    add_box(bm, -1200, 1200, -183.5,  -183.3,  -0.01, 0.004, 6)
    # Vía de acceso/rollout perpendicular conectando explanada con Highway 4
    add_box(bm, 12.0, 44.0, -172.0, -158.0, -0.03, -0.006, 3)

    make_mesh_obj("EXT_Starbase_Terrain_Apron_Hwy4", bm, mats_ground, col, parent=root)

    # --- Contexto arquitectónico vecino (Starfactory al Este, Megabays al NE, Parking al Oeste) ---
    bm = bmesh.new()
    mats_ctx = [m_bldg_w, m_bldg_d, m_pole, m_lamp]
    # Starfactory (al Este, +X = +95..+335 m, Y = -85..+95 m, altura 24 m)
    add_box(bm, 95, 335, -85, 95, 0.0, 24.0, 0)
    add_box(bm, 94.5, 335.5, -85.5, 95.5, 22.8, 24.6, 1)
    # Detalle de bandas oscuras en fachada Starfactory
    for zb in (6.0, 14.0):
        add_box(bm, 94.6, 335.4, -85.4, -84.8, zb, zb + 1.8, 1)
    # Megabay 2 (al Este-Norte, X = +115..+178 m, Y = +115..+185 m, altura 81 m)
    add_box(bm, 115, 178, 115, 185, 0.0, 81.0, 1)
    add_box(bm, 114.6, 178.4, 114.6, 185.4, 72.0, 77.5, 0)
    # Megabay 1 (junto a Megabay 2, X = +195..+255 m, Y = +120..+185 m, altura 81 m)
    add_box(bm, 195, 255, 120, 185, 0.0, 81.0, 1)
    add_box(bm, 194.6, 255.4, 119.6, 185.4, 72.0, 77.5, 0)
    # Parking Garage Multinivel (al Oeste, X = -195..-95 m, Y = -95..-15 m, altura 18 m)
    add_box(bm, -195, -95, -95, -15, 0.0, 18.0, 0)
    for zp in (4.5, 9.0, 13.5):
        add_box(bm, -195.4, -94.6, -95.4, -14.6, zp, zp + 1.1, 1)
    # Torres de iluminación exteriores alrededor de la explanada de rollout (sin estorbar el plano final SE)
    for lx, ly in ((-78, -95), (-78, -148), (112, -95), (112, -148), (-10, -154)):
        add_box(bm, lx - 0.22, lx + 0.22, ly - 0.22, ly + 0.22, 0.0, 18.0, 2)
        add_box(bm, lx - 1.2, lx + 1.2, ly - 0.45, ly + 0.45, 17.8, 18.5, 2)
        add_box(bm, lx - 1.0, lx + 1.0, ly - 0.35, ly + 0.35, 17.65, 17.85, 3)

    make_mesh_obj("EXT_Starbase_Context_Buildings", bm, mats_ctx, col, parent=root)

    # --- Palmeras costeras instanciadas junto a Highway 4 (dejando libre el corredor de salida!) ---
    random.seed(42)
    bm_p = bmesh.new()
    Ht = 8.5
    ret = bmesh.ops.create_cone(bm_p, cap_ends=True, cap_tris=False, segments=8, radius1=0.34, radius2=0.22, depth=Ht, matrix=Matrix.Translation((0, 0, Ht * 0.5)))
    for f in {f for v in ret["verts"] for f in v.link_faces}:
        f.material_index = 0
    for i in range(12):
        a = 2.0 * math.pi * i / 12.0 + random.uniform(-0.12, 0.12)
        ca, sa = math.cos(a), math.sin(a)
        side = Vector((-sa, ca, 0))
        Lf, droop, rise = 4.0, 2.7, 1.1
        prev = None
        for k in range(7):
            s = k / 6.0
            c = Vector((ca * s * Lf, sa * s * Lf, Ht + rise * s - droop * s * s))
            w = 0.68 * math.sin(math.pi * (0.1 + 0.8 * s)) + 0.05
            vl = bm_p.verts.new(c + side * w + Vector((0, 0, -0.15 * w)))
            vc = bm_p.verts.new(c + Vector((0, 0, 0.04)))
            vr = bm_p.verts.new(c - side * w + Vector((0, 0, -0.15 * w)))
            if prev:
                for quad in ((prev[0], prev[1], vc, vl), (prev[1], prev[2], vr, vc)):
                    f = bm_p.faces.new(quad)
                    f.material_index = 1
            prev = (vl, vc, vr)
    bmesh.ops.recalc_face_normals(bm_p, faces=bm_p.faces)
    palm_me = bpy.data.meshes.new("EXT_Palm_Shared_Mesh")
    bm_p.to_mesh(palm_me)
    bm_p.free()
    palm_me.materials.append(m_trunk)
    palm_me.materials.append(m_leaf)

    palm_xs = list(range(-180, 0, 14)) + list(range(54, 240, 14))
    for idx, px in enumerate(palm_xs):
        ob = bpy.data.objects.new(f"EXT_Palm_{idx:02d}", palm_me)
        ob.location = (px, -163.5, 0.0)
        ob.rotation_euler = (0.0, 0.0, random.uniform(0.0, 6.28))
        sc = random.uniform(0.88, 1.15)
        ob.scale = (sc, sc, sc)
        ob.parent = root
        col.objects.link(ob)

    # --- Cielo Físico Realista Nishita (Texas soleado, reflejos reales sobre acero inoxidable) ---
    scene = bpy.context.scene
    world = scene.world or bpy.data.worlds.new("Starbase_Sky_World")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")
    if hasattr(sky, "sky_type"):
        sky.sky_type = 'MULTIPLE_SCATTERING'
    if hasattr(sky, "sun_disc"):
        sky.sun_disc = True
    if hasattr(sky, "sun_elevation"):
        sky.sun_elevation = math.radians(28.0)
    if hasattr(sky, "sun_rotation"):
        sky.sun_rotation = math.radians(145.0)
    if hasattr(sky, "air_density"):
        sky.air_density = 1.2
    if hasattr(sky, "dust_density"):
        sky.dust_density = 1.4
    bg.inputs["Strength"].default_value = 0.45
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


# ==============================================================================
# 2. AJUSTE DEL ADAPTADOR (+1.50 m ESLINGAS INFERIORES + PIVOTES DE DESCONEXIÓN)
# ==============================================================================

def upgrade_adapter_for_vertical_downending():
    """
    Asegura de forma idempotente que las eslingas inferiores estén alargadas +1.50 m
    (Attach_Point en Z=-12.00) para garantizar +1.00 m de aire limpio entre el HSR vertical
    (6.92 m) y el balancín blanco (Z = -4.08 m) a rot_x = 0° puro.
    Además crea dos pivotes de oscilación (`Sling_Release_Pivot_L` y `_R`) en los grilletes
    inferiores (X = ±5.05, Z = -4.18) para abrir las eslingas ±11.5° al soltar el Booster!
    """
    adapter_root = bpy.data.objects["Crane_Spreader_Adapter_Root"]
    attach_pt = bpy.data.objects["Booster_Trunnion_Attach_Point"]
    col_lift = bpy.data.collections["10_Booster_Horizontal_Lift"]

    Z_SHACKLE = -4.18
    Z_TRUNNION_NEW = -12.00
    need_extend = abs(attach_pt.location.z - Z_TRUNNION_NEW) > 0.05
    dz_extra = Z_TRUNNION_NEW - attach_pt.location.z if need_extend else 0.0
    attach_pt.location = (0.0, 0.0, Z_TRUNNION_NEW)

    existing_l = bpy.data.objects.get("Sling_Release_Pivot_L")
    existing_r = bpy.data.objects.get("Sling_Release_Pivot_R")
    if existing_l and existing_r:
        return existing_l, existing_r, abs(Z_TRUNNION_NEW)

    sling_groups = {
        "L": (-5.050, []),
        "R": ( 5.050, []),
    }
    for obj in list(adapter_root.children):
        nm = obj.name
        if "Sling_Lower_" in nm and obj.type == 'MESH':
            if need_extend:
                me = obj.data
                for v in me.vertices:
                    if v.co.z < -5.2:
                        v.co.z += dz_extra
                me.update()
            side = "L" if nm.endswith("_L") or "_L." in nm else "R"
            sling_groups[side][1].append(obj)

    pivots = {}
    for side, (sx, objs) in sling_groups.items():
        piv = bpy.data.objects.new(f"Sling_Release_Pivot_{side}", None)
        piv.empty_display_type = 'PLAIN_AXES'
        piv.empty_display_size = 0.6
        piv.parent = adapter_root
        piv.location = (sx, 0.0, Z_SHACKLE)
        col_lift.objects.link(piv)
        for o in objs:
            loc_rel = Vector(o.location) - Vector((sx, 0.0, Z_SHACKLE))
            o.parent = piv
            o.location = loc_rel
        pivots[side] = piv

    return pivots["L"], pivots["R"], abs(Z_TRUNNION_NEW)


# ==============================================================================
# 3. CONVOY SPMT + TRANSFERENCIA CHILD OF (GRÚA <-> SPMT) + ANIMACIÓN 720 FRAMES
# ==============================================================================

def smooth_step(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


def smoother_step(u):
    u = max(0.0, min(1.0, u))
    return u * u * u * (u * (u * 6.0 - 15.0) + 10.0)


def setup_convoy_and_handoff(root):
    col_spmt = bpy.data.collections["09_SPMT_Horizontal_Cradles"]
    spmt_fwd = bpy.data.objects["SPMT_Cradle_FWD_Root"]
    spmt_aft = bpy.data.objects["SPMT_Cradle_AFT_Root"]
    aft_hinge = bpy.data.objects["AFT_Breakover_Hinge_Pivot"]

    # Controlador maestro del convoy SPMT en (28.0, 0.0, 0.0)
    convoy = bpy.data.objects.new("SPMT_Convoy_Master", None)
    convoy.empty_display_type = 'ARROWS'
    convoy.empty_display_size = 4.0
    convoy.location = (28.0, 0.0, 0.0)
    convoy.parent = root
    col_spmt.objects.link(convoy)

    # Re-emparentar FWD (Y=-20.0) y AFT (Y=+32.40, base del Booster) al convoy
    spmt_fwd.parent = convoy
    spmt_fwd.matrix_parent_inverse = Matrix.Identity(4)
    spmt_fwd.location = (0.0, -20.0, 0.0)
    spmt_aft.parent = convoy
    spmt_aft.matrix_parent_inverse = Matrix.Identity(4)
    spmt_aft.location = (0.0,  32.40, 0.0)

    # Configurar doble CHILD_OF en Booster_Bare_Trunnion_Pivot (sin saltos)
    pivot = bpy.data.objects["Booster_Bare_Trunnion_Pivot"]
    attach_pt = bpy.data.objects["Booster_Trunnion_Attach_Point"]
    bridge_e = bpy.data.objects["Crane_Bridge_400t_E"]
    trolley_e = bpy.data.objects["Crane_Trolley_400t_E"]
    hook_e = bpy.data.objects["Crane_Hook_400t_E"]

    for c in list(pivot.constraints):
        pivot.constraints.remove(c)

    Z_TROLLEY_W = 95.45 + 3.16     # 98.61 m
    HOOK_TO_PIVOT = 2.38 + 12.00   # 14.38 m
    HOOK_Z_SEATED = (9.05 + HOOK_TO_PIVOT) - Z_TROLLEY_W  # -75.18 m

    bridge_e.location.y = -31.0
    trolley_e.location.x = 0.0
    hook_e.location.z = HOOK_Z_SEATED
    convoy.location = (28.0, 0.0, 0.0)
    aft_hinge.rotation_euler = (math.pi * 0.5, 0.0, 0.0)

    pivot.lock_location = (False, False, False)
    pivot.lock_rotation = (False, False, False)
    pivot.parent = root
    pivot.matrix_parent_inverse = Matrix.Identity(4)
    pivot.location = (0.0, 0.0, 0.0)
    pivot.rotation_euler = (0.0, 0.0, 0.0)
    bpy.context.view_layer.update()

    # Constraint 1: Grúa (attach_pt)
    c_crane = pivot.constraints.new(type='CHILD_OF')
    c_crane.name = "CO_Crane_Attach"
    c_crane.target = attach_pt
    c_crane.inverse_matrix = Matrix.Identity(4)
    c_crane.influence = 1.0

    # Constraint 2: Convoy SPMT (en pose de asiento horizontal: pivot en local (0, -31.0, 9.05))
    c_spmt = pivot.constraints.new(type='CHILD_OF')
    c_spmt.name = "CO_SPMT_Convoy"
    c_spmt.target = convoy
    c_spmt.inverse_matrix = Matrix.Translation((0.0, -31.0, 9.05))
    c_spmt.influence = 0.0

    bpy.context.view_layer.update()
    return convoy, pivot, aft_hinge, c_crane, c_spmt, Z_TROLLEY_W, HOOK_TO_PIVOT, HOOK_Z_SEATED


def set_bezier_smooth(obj, data_path=None):
    if not obj.animation_data or not obj.animation_data.action:
        return
    act = obj.animation_data.action
    # Blender 5.x layered actions compatibility
    fcurves = []
    if hasattr(act, "fcurves") and act.fcurves:
        fcurves = list(act.fcurves)
    elif hasattr(act, "layers"):
        for layer in act.layers:
            for strip in layer.strips:
                for cb in strip.channelbags:
                    fcurves.extend(cb.fcurves)
    for fc in fcurves:
        if data_path and data_path not in fc.data_path:
            continue
        for kp in fc.keyframe_points:
            kp.interpolation = 'BEZIER'
            kp.handle_left_type = 'AUTO_CLAMPED'
            kp.handle_right_type = 'AUTO_CLAMPED'


def set_constant_interp(obj, data_path_substr):
    if not obj.animation_data or not obj.animation_data.action:
        return
    act = obj.animation_data.action
    fcurves = []
    if hasattr(act, "fcurves") and act.fcurves:
        fcurves = list(act.fcurves)
    elif hasattr(act, "layers"):
        for layer in act.layers:
            for strip in layer.strips:
                for cb in strip.channelbags:
                    fcurves.extend(cb.fcurves)
    for fc in fcurves:
        if data_path_substr in fc.data_path:
            for kp in fc.keyframe_points:
                kp.interpolation = 'CONSTANT'


def build_animation(convoy, pivot, aft_hinge, c_crane, c_spmt, sling_l, sling_r, Z_TROLLEY_W, HOOK_TO_PIVOT, HOOK_Z_SEATED):
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 720
    scene.render.fps = 30

    door_e = bpy.data.objects["Gigabay_Door_E"]
    bridge_e = bpy.data.objects["Crane_Bridge_400t_E"]
    trolley_e = bpy.data.objects["Crane_Trolley_400t_E"]
    hook_e = bpy.data.objects["Crane_Hook_400t_E"]

    def hook_z_for_pivot_z(z_piv):
        return (z_piv + HOOK_TO_PIVOT) - Z_TROLLEY_W

    # --- A) PUERTA TELESCÓPICA ESTE (f.1–15 cerrada -> f.15–105 abre 0 -> 78 m) ---
    for fr, zv in ((1, 0.0), (15, 0.0), (105, 78.0), (720, 78.0)):
        door_e.location.z = zv
        door_e.keyframe_insert(data_path="location", index=2, frame=fr)
    set_bezier_smooth(door_e)

    # --- B) BREAKOVER REAL ACOPLADO AL BASTIDOR TRASERO AFT (0° VERTICAL -> 90° HORIZONTAL) ---
    # Bisagra fija del bastidor AFT en H = (28.0, Y_H=32.65, Z_H=4.15)
    # Vector H -> Pivot en horizontal (90°): DY_90 = -31.0 - 32.65 = -63.65 m, DZ_90 = 9.05 - 4.15 = +4.90 m
    # Para todo ángulo theta in [0°, 90°]:
    #   Y_bridge(theta) = Y_H + DY_90*sin(theta) + DZ_90*cos(theta)   [+37.55 -> -31.00 m]
    #   Z_pivot(theta)  = Z_H - DY_90*cos(theta) + DZ_90*sin(theta)   [+67.80 ->  +9.05 m]
    #   rot_x(Booster)  = rot_x(AFT_Breakover_Hinge_Pivot) = theta    [   0°  ->   90°   ]
    Y_H = 32.65
    Z_H = 4.15
    DY_90 = -31.00 - Y_H   # -63.65 m
    DZ_90 = 9.05 - Z_H     # +4.90 m

    def key_breakover_pose(fr, theta_deg):
        th = math.radians(theta_deg)
        y_br = Y_H + DY_90 * math.sin(th) + DZ_90 * math.cos(th)
        z_piv = Z_H - DY_90 * math.cos(th) + DZ_90 * math.sin(th)
        bridge_e.location.y = y_br
        bridge_e.keyframe_insert(data_path="location", index=1, frame=fr)
        hook_e.location.z = hook_z_for_pivot_z(z_piv)
        hook_e.keyframe_insert(data_path="location", index=2, frame=fr)
        pivot.rotation_euler = (th, 0.0, 0.0)
        pivot.keyframe_insert(data_path="rotation_euler", index=0, frame=fr)
        aft_hinge.rotation_euler = (th, 0.0, 0.0)
        aft_hinge.keyframe_insert(data_path="rotation_euler", index=0, frame=fr)

    # Hold vertical (0°) sujeto por la base en la plataforma AFT mientras abre la puerta
    key_breakover_pose(1,   0.0)
    key_breakover_pose(100, 0.0)

    # Breakover acoplado suave cada 4 frames (f.104..360 -> arco exacto < 0.001 m!)
    for fr in range(104, 361, 4):
        u = smoother_step((fr - 100.0) / 260.0)
        key_breakover_pose(fr, 90.0 * u)

    # Breve pausa asentado en horizontal (90°) sobre cuna FWD y topes AFT (f.360..380)
    key_breakover_pose(380, 90.0)

    # Mantener gancho quieto durante transferencia y apertura de eslingas (f.380..408)
    hook_e.location.z = HOOK_Z_SEATED
    hook_e.keyframe_insert(data_path="location", index=2, frame=408)
    # Subir el adaptador vacío limpiamente +24 m (f.408..475)
    hook_e.location.z = hook_z_for_pivot_z(33.0)
    hook_e.keyframe_insert(data_path="location", index=2, frame=475)
    hook_e.keyframe_insert(data_path="location", index=2, frame=720)
    # Mantener puente en Y=-31 y rotación de Booster + bastidor AFT en 90° hasta el final
    bridge_e.location.y = -31.0
    bridge_e.keyframe_insert(data_path="location", index=1, frame=720)
    pivot.rotation_euler = (math.radians(90.0), 0.0, 0.0)
    pivot.keyframe_insert(data_path="rotation_euler", index=0, frame=720)
    aft_hinge.rotation_euler = (math.radians(90.0), 0.0, 0.0)
    aft_hinge.keyframe_insert(data_path="rotation_euler", index=0, frame=720)

    set_bezier_smooth(bridge_e)
    set_bezier_smooth(hook_e)
    set_bezier_smooth(pivot, "rotation_euler")
    set_bezier_smooth(aft_hinge, "rotation_euler")

    # --- C) TRANSFERENCIA INSTANTÁNEA CHILD_OF EN f.382 (Booster ya quieto en cunas Z=9.05 m) ---
    c_crane.influence = 1.0
    c_spmt.influence = 0.0
    c_crane.keyframe_insert(data_path="influence", frame=1)
    c_spmt.keyframe_insert(data_path="influence", frame=1)
    c_crane.keyframe_insert(data_path="influence", frame=381)
    c_spmt.keyframe_insert(data_path="influence", frame=381)

    c_crane.influence = 0.0
    c_spmt.influence = 1.0
    c_crane.keyframe_insert(data_path="influence", frame=382)
    c_spmt.keyframe_insert(data_path="influence", frame=382)
    c_crane.keyframe_insert(data_path="influence", frame=720)
    c_spmt.keyframe_insert(data_path="influence", frame=720)
    set_constant_interp(pivot, "constraints")

    # --- D) DESCONEXIÓN DE ESLINGAS INFERIORES (±11.5° en Y librando las bridas Ø 0.96 m) ---
    for fr, ang_deg in ((1, 0.0), (384, 0.0), (412, 11.5), (455, 11.5), (490, 2.0), (720, 2.0)):
        sling_l.rotation_euler = (0.0,  math.radians(ang_deg), 0.0)
        sling_r.rotation_euler = (0.0, -math.radians(ang_deg), 0.0)
        sling_l.keyframe_insert(data_path="rotation_euler", index=1, frame=fr)
        sling_r.keyframe_insert(data_path="rotation_euler", index=1, frame=fr)
    set_bezier_smooth(sling_l)
    set_bezier_smooth(sling_r)

    # --- E) CONVOY SPMT SACANDO EL BOOSTER HORIZONTAL FUERA DE LA GIGABAY (f.465..700) ---
    for fr, yc in ((1, 0.0), (465, 0.0), (700, -112.0), (720, -112.0)):
        convoy.location = (28.0, yc, 0.0)
        convoy.keyframe_insert(data_path="location", index=1, frame=fr)
    set_bezier_smooth(convoy)

    # --- F) CÁMARA CINEMATOGRÁFICA CONTINUA (1 PLANO SECUENCIA FLUIDO DE 24 s) ---
    col_cam = bpy.data.collections.get("07_Cameras_Lights") or bpy.context.scene.collection
    for nm in ("Cam_Cinema_Rollout", "Cam_Cinema_Target"):
        old = bpy.data.objects.get(nm)
        if old:
            bpy.data.objects.remove(old, do_unlink=True)

    tgt = bpy.data.objects.new("Cam_Cinema_Target", None)
    tgt.empty_display_type = 'SPHERE'
    tgt.empty_display_size = 1.5
    col_cam.objects.link(tgt)

    cd = bpy.data.cameras.new("Cam_Cinema_Rollout")
    cd.lens = 22.0
    cd.clip_start = 0.3
    cd.clip_end = 3000.0
    cam = bpy.data.objects.new("Cam_Cinema_Rollout", cd)
    col_cam.objects.link(cam)

    tr = cam.constraints.new(type='TRACK_TO')
    tr.target = tgt
    tr.track_axis = 'TRACK_NEGATIVE_Z'
    tr.up_axis = 'UP_Y'

    cam_keys = [
        # 1. Exterior panorámico frente a puerta cerrada -> abriéndose
        (1,   (56.0, -138.0, 17.0), (26.0, -47.0, 38.0), 22.0),
        (95,  (36.0,  -88.0, 16.0), (28.0,  18.0, 26.0), 21.0),
        # 2. Avance al umbral revelando interior + Booster vertical sujeto en plataforma AFT comenzando breakover
        (170, (22.5,  -48.0, 14.0), (28.0,  22.0, 20.0), 19.0),
        # 3. Descenso elegante acompañando el basculamiento de AFT + tumbado hacia cuna FWD
        (260, (21.5,  -48.0, 11.5), (28.0,   4.0, 15.0), 19.5),
        (355, (21.0,  -50.0,  9.5), (28.0, -20.0, 12.0), 21.0),
        # 4. Encaje final y desenganche de eslingas + subida del balancín
        (380, (21.0,  -51.0,  9.5), (28.0, -28.0, 12.5), 22.0),
        (455, (22.0,  -54.0, 11.5), (28.0, -28.0, 22.0), 21.0),
        # 5. Retroceso fluido hacia el exterior Sureste acompañando la salida completa del convoy SPMT
        (540, (48.0,  -96.0, 16.0), (28.0, -52.0, 13.0), 24.0),
        (650, (82.0, -150.0, 22.0), (26.0, -96.0, 14.0), 25.0),
        # 6. Plano general panorámico final fuera de la Gigabay (mostrando también el nuevo bastidor AFT saliendo!)
        (720, (90.0, -162.0, 25.0), (26.0, -108.0, 16.0), 25.0),
    ]
    for fr, cloc, tloc, lens in cam_keys:
        cam.location = Vector(cloc)
        cam.keyframe_insert(data_path="location", frame=fr)
        cd.lens = lens
        cd.keyframe_insert(data_path="lens", frame=fr)
        tgt.location = Vector(tloc)
        tgt.keyframe_insert(data_path="location", frame=fr)

    set_bezier_smooth(cam)
    set_bezier_smooth(tgt)
    scene.camera = cam
    return cam


# ==============================================================================
# 4. OPTIMIZACIÓN DE ILUMINACIÓN EEVEE (CERO SHADOW BUFFER FULL)
# ==============================================================================

def optimize_lighting_and_render():
    scene = bpy.context.scene
    # Desactivar sombras en luces secundarias de relleno para eliminar Shadow buffer full (3753/2048)
    for o in bpy.data.objects:
        if o.type == 'LIGHT' and o.data:
            nm = o.name
            if nm == "Key_Sun_Starbase":
                o.data.energy = 4.2
                o.data.use_shadow = True
            elif nm.startswith("Light_HighBay_28_"):
                # Mantener sombras suaves en las 3 luces principales del corredor Este
                o.data.use_shadow = True
            else:
                # Luces de relleno medio/bajo, corredor Oeste y cian superior sin mapa de sombras
                o.data.use_shadow = False

    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 16
    if hasattr(scene.eevee, "use_shadows"):
        scene.eevee.use_shadows = True
    try:
        scene.view_settings.view_transform = 'AgX'
        scene.view_settings.look = 'AgX - Punchy'
    except Exception:
        pass
    scene.view_settings.exposure = -0.25


# ==============================================================================
# 5. AUDITORÍA CINEMÁTICA Y RENDERS DE FOTOGRAMAS CLAVE
# ==============================================================================

def verify_and_render_audits():
    scene = bpy.context.scene
    pivot = bpy.data.objects["Booster_Bare_Trunnion_Pivot"]
    aft_hinge = bpy.data.objects["AFT_Breakover_Hinge_Pivot"]
    hook_e = bpy.data.objects["Crane_Hook_400t_E"]
    cables_e = bpy.data.objects["Crane_Cables_400t_E"]
    convoy = bpy.data.objects["SPMT_Convoy_Master"]
    door_e = bpy.data.objects["Gigabay_Door_E"]

    print("\n=== VERIFICACIÓN CINEMÁTICA DETERMINISTA (BREAKOVER ACOPLADO AFT) ===")
    check_frames = [1, 100, 150, 200, 230, 280, 330, 360, 381, 382, 412, 470, 580, 700]
    p381 = None
    max_aft_err = 0.0
    max_cab_err = 0.0
    for fr in check_frames:
        scene.frame_set(fr)
        bpy.context.view_layer.update()
        deps = bpy.context.evaluated_depsgraph_get()
        pe = pivot.evaluated_get(deps)
        he = hook_e.evaluated_get(deps)
        ce = cables_e.evaluated_get(deps)
        ve = convoy.evaluated_get(deps)
        de = door_e.evaluated_get(deps)
        ah = aft_hinge.evaluated_get(deps)

        p_pos = pe.matrix_world.translation.copy()
        p_rot_x = math.degrees(pe.matrix_world.to_euler().x)
        ah_rot_x = math.degrees(ah.matrix_world.to_euler().x)
        # Centro real del collar base del Booster vs centro de sujeción en la horquilla AFT
        booster_base_w = pe.matrix_world @ Vector((0.0, 0.0, -63.30))
        aft_clamp_w = ah.matrix_world @ Vector((0.0, 4.90, 0.35))
        aft_err = (booster_base_w - aft_clamp_w).length
        max_aft_err = max(max_aft_err, aft_err)

        cab_err = abs((ce.matrix_world.translation.z - ce.scale.z) - (he.matrix_world.translation.z + 1.45))
        max_cab_err = max(max_cab_err, cab_err)
        if fr == 381:
            p381 = p_pos.copy()
        jump_str = ""
        if fr == 382 and p381 is not None:
            jump_str = f" | HANDOFF_JUMP={(p_pos - p381).length:.6f}m"
        print(
            f"f.{fr:3d} | Door={de.matrix_world.translation.z:5.1f}m | Pivot=({p_pos.x:5.1f},{p_pos.y:6.1f},{p_pos.z:5.2f}) "
            f"rotX={p_rot_x:5.1f}° | AFT_Hinge={ah_rot_x:5.1f}° | AftErr={aft_err:.5f}m | ConvoyY={ve.matrix_world.translation.y:6.1f} | CabErr={cab_err:.4f}m{jump_str}"
        )

    print(f"[CHECK] Max AftBaseErr={max_aft_err:.6f}m (<0.01m?) | Max CabErr={max_cab_err:.6f}m (<0.001m?)")
    assert max_aft_err < 0.01, f"AftBaseErr too large: {max_aft_err}"
    assert max_cab_err < 0.001, f"CabErr too large: {max_cab_err}"

    # Renderizar 7 fotogramas clave de auditoría (1280x720 rápido)
    os.makedirs(AUDIT_DIR, exist_ok=True)
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.image_settings.file_format = 'PNG'

    audit_frames = [
        (5,   "01_f005_door_closed.png"),
        (115, "02_f115_door_open_vertical.png"),
        (230, "03_f230_downending_mid.png"),
        (370, "04_f370_seated_on_cradles.png"),
        (445, "05_f445_slings_open_rising.png"),
        (680, "06_f680_spmt_rollout_outside.png"),
    ]
    for fr, fn in audit_frames:
        scene.frame_set(fr)
        scene.render.filepath = os.path.join(AUDIT_DIR, fn)
        bpy.ops.render.render(write_still=True)

    # Renderizar plano de detalle del basculamiento AFT a ~45° (f.230) con cámara auxiliar temporal
    cd_tmp = bpy.data.cameras.new("_TmpAftMidCam")
    cd_tmp.lens = 24.0
    cd_tmp.clip_end = 2000.0
    co_tmp = bpy.data.objects.new("_TmpAftMidCam", cd_tmp)
    scene.collection.objects.link(co_tmp)
    co_tmp.location = Vector((17.0, 21.0, 8.5))
    co_tmp.rotation_euler = (Vector((28.0, 33.5, 7.5)) - co_tmp.location).to_track_quat('-Z', 'Y').to_euler()
    prev_cam = scene.camera
    scene.camera = co_tmp
    scene.frame_set(230)
    scene.render.filepath = os.path.join(AUDIT_DIR, "03b_f230_aft_frame_tilting_45deg.png")
    bpy.ops.render.render(write_still=True)
    scene.camera = prev_cam
    bpy.data.objects.remove(co_tmp, do_unlink=True)
    bpy.data.cameras.remove(cd_tmp)

    # Restaurar resolución final 1080p y frame 1 antes de guardar
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.frame_set(1)


def main():
    bpy.ops.wm.open_mainfile(filepath=GIGA_SRC)
    root = bpy.data.objects["gigabay_Root"]

    build_starbase_exterior(root)
    sling_l, sling_r, _ = upgrade_adapter_for_vertical_downending()
    convoy, pivot, aft_hinge, c_crane, c_spmt, Z_TROLLEY_W, HOOK_TO_PIVOT, HOOK_Z_SEATED = setup_convoy_and_handoff(root)
    build_animation(convoy, pivot, aft_hinge, c_crane, c_spmt, sling_l, sling_r, Z_TROLLEY_W, HOOK_TO_PIVOT, HOOK_Z_SEATED)
    optimize_lighting_and_render()

    verify_and_render_audits()

    # Guardar archivo animado dedicado (sin tocar gigabay.blend!)
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'VIEW_3D':
                for space in area.spaces:
                    if space.type == 'VIEW_3D':
                        space.region_3d.view_perspective = 'CAMERA'
                        space.shading.type = 'MATERIAL'
                        space.clip_end = 3000.0

    bpy.ops.wm.save_as_mainfile(filepath=ANIM_BLEND)
    print(f"[DONE] Saved animated scene -> {ANIM_BLEND}")


if __name__ == "__main__":
    main()
