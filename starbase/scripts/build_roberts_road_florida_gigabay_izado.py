#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_roberts_road_florida_gigabay_izado.py
===========================================
Genera la simulacion inversa en la factoria SpaceX de Florida (Roberts Road, KSC)
en Blender 5.1.2 (escala real 1:1, Z-up, 1u = 1.0 m), SIN modificar ningun .blend fuente:

  - Abre `roberts_road_florida.blend` (campus completo de Florida + Gigabay en (112.5, 99.5, 0)).
  - Importa por append limpio el convoy SPMT horizontal (`09_SPMT_Horizontal_Cradles`) y el
    Booster 24 desnudo con balancin adaptador blanco y eslingas articuladas (`10_Booster_Horizontal_Lift`)
    desde `gigabay_animacion_booster_rollout.blend`.
  - Nivela `gigabay_Root` a Z=+0.095 m, despeja los coches del corredor de aproximacion Este
    y anade corredor de rodadura hormigonado + barreras/conos + iluminacion interior High-Bay.
  - Anima 20.0 segundos exactos (600 frames @ 30 fps) en 5 planos cinematograficos (`timeline_markers`):
      * Fase 1 (f.1-150,   0-5.0s):   Entrada horizontal del Booster (AFT primero) por el megaportón Este abierto
      * Fase 2 (f.151-228, 5.0-7.6s): Descenso del balancin 400t + cierre de eslingas (+-11.5 -> 0 deg)
      * Handoff (f.228->229):         Transferencia CHILD_OF SPMT -> Grua 400t (salto < 0.001 m)
      * Fase 3 (f.230-480, 7.7-16.0s):Izado acoplado Horizontal (90 deg) -> Vertical (0 deg) con bisagra AFT
      * Fase 4 (f.481-600, 16-20.0s): Revelado vertical y cierre telescopico completo del megaportón Este (78 -> 0 m)
  - Verifica matematicamente cero saltos (< 0.001 m), error base AFT (< 0.01 m) y cables (< 0.001 m).
  - Guarda `roberts_road_florida_gigabay_izado.blend` y genera 21 capturas rapidas EEVEE (1 cada segundo:
    t=0s..20s), hoja de contacto 5x5/7x3 y 3 vistas de detalle mecanico/arquitectonico (sin Cycles ni video).
"""

import math
import os
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix

# ==============================================================================
# 0. RUTAS DEL PROYECTO (RESPETANDO AGENTS.MD)
# ==============================================================================
BLENDER_ROOT = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender"
STARBASE_DIR = os.path.join(BLENDER_ROOT, "starbase")

ROBERTS_ROAD_SRC = os.path.join(BLENDER_ROOT, "florida", "roberts_road_florida.blend")
ROLLOUT_RIG_SRC = os.path.join(STARBASE_DIR, "gigabay_animacion_booster_rollout.blend")

OUT_BLEND = os.path.join(BLENDER_ROOT, "florida", "roberts_road_florida_gigabay_izado.blend")
OUT_CAPTURES_DIR = (
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship"
    r"\referencias\referencias_roberts_road_gigabay_izado\capturas_simulacion"
)

FPS = 30
FRAME_START = 1
FRAME_END = 600  # 20.0 segundos exactos @ 30 fps

GIGABAY_Z_OFFSET = 0.095  # Eleva suelo interior (+0.008 -> +0.103 m) limpiamente sobre losa/asfalto exterior
CONVOY_Y_START = -88.0    # Local en gigabay_Root -> AFT rear en Y_world=+48.1m (4.3m fuera), HSR en Y_world=-26.4m

# Geometria exacta del basculamiento acoplado AFT (en espacio local de gigabay_Root)
Y_H = 32.65
Z_H = 4.15
DY_90 = -31.00 - Y_H   # -63.65 m
DZ_90 = 9.05 - Z_H     # +4.90 m
Z_TROLLEY_LOCAL = 95.45 + 3.16   # 98.61 m
HOOK_TO_PIVOT = 2.38 + 12.00     # 14.38 m
HOOK_Z_SEATED = (9.05 + HOOK_TO_PIVOT) - Z_TROLLEY_LOCAL  # -75.18 m


# ==============================================================================
# 1. UTILIDADES DE COLOR, MATERIALES Y CURVAS (BLENDER 5.1.2)
# ==============================================================================
def srgb_to_lin(hex_str):
    h = hex_str.lstrip("#")
    vals = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in vals)


def make_mat(name, hex_col, roughness=0.70, metallic=0.0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    rgb = srgb_to_lin(hex_col)
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = float(roughness)
    bsdf.inputs["Metallic"].default_value = float(metallic)
    m.diffuse_color = (*rgb, 1.0)
    return m


def ensure_collection(name, parent=None):
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        if parent is None:
            bpy.context.scene.collection.children.link(col)
        else:
            parent.children.link(col)
    return col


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


def set_bezier_smooth(obj, data_path_substr=None):
    if not obj or not obj.animation_data or not obj.animation_data.action:
        return
    for fc in iter_action_fcurves(obj.animation_data.action):
        if data_path_substr and data_path_substr not in fc.data_path:
            continue
        for kp in fc.keyframe_points:
            kp.interpolation = "BEZIER"
            kp.handle_left_type = "AUTO_CLAMPED"
            kp.handle_right_type = "AUTO_CLAMPED"
        fc.update()


def set_constant_interp(obj, data_path_substr):
    if not obj or not obj.animation_data or not obj.animation_data.action:
        return
    for fc in iter_action_fcurves(obj.animation_data.action):
        if data_path_substr in fc.data_path:
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"
        fc.update()


def smoother_step(u):
    u = max(0.0, min(1.0, u))
    return u * u * u * (u * (u * 6.0 - 15.0) + 10.0)


def keyframe_vec(obj, data_path, frame, vec):
    setattr(obj, data_path, vec)
    obj.keyframe_insert(data_path=data_path, frame=frame)


# ==============================================================================
# 2. PREPARACION DEL CAMPUS ROBERTS ROAD Y CORREDOR DE ENTRADA A LA GIGABAY
# ==============================================================================
def prepare_roberts_road_corridor(gb_root):
    # Elevar suavemente gigabay_Root +9.5 cm para flush limpio sobre asfalto/losa exterior
    gb_root.location.z = GIGABAY_Z_OFFSET

    # Despejar unicamente los coches aparcados dentro del corredor de aproximacion del Booster
    # (corredor Este en X_world = 140.5 -> franja segura X in [125, 156], Y in [-38, +54])
    removed_cars = 0
    for obj in list(bpy.data.objects):
        if obj.name.startswith("Car_"):
            loc = obj.matrix_world.translation
            if 124.0 <= loc.x <= 157.0 and -38.0 <= loc.y <= 55.0:
                bpy.data.objects.remove(obj, do_unlink=True)
                removed_cars += 1
    print(f"[ROBERTS ROAD] Despejados {removed_cars} vehiculos del pasillo de entrada Este (X=124..157, Y=-38..55)")

    # Construir corredor hormigonado de carga pesada + señalizacion amarilla + conos de seguridad
    col_lane = ensure_collection("09_Florida_Rollout_Corridor")
    m_slab = make_mat("FL_GB_Rollout_Concrete", "#B8B5AE", roughness=0.82)
    m_yel = make_mat("FL_GB_Safety_Yellow", "#EBBA1C", roughness=0.48)
    m_wht = make_mat("FL_GB_Stripe_White", "#ECEEF0", roughness=0.58)
    m_curb = make_mat("FL_GB_Barrier_Concrete", "#9DA0A2", roughness=0.85)
    m_org = make_mat("FL_GB_Safety_Cone", "#E85516", roughness=0.45)

    bm = bmesh.new()
    mats = [m_slab, m_yel, m_wht, m_curb, m_org]

    def add_box(x0, x1, y0, y1, z0, z1, midx):
        m = Matrix.Translation(((x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5)) @ Matrix.Diagonal(
            (abs(x1 - x0), abs(y1 - y0), abs(z1 - z0), 1.0)
        )
        ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
        vs = set(ret["verts"])
        for f in {f for v in vs for f in v.link_faces}:
            if all(v in vs for v in f.verts):
                f.material_index = midx

    # En espacio local de gigabay_Root: corredor Este en X=28.0, desde Y=-138 hasta Y=-47.2
    cx = 28.0
    add_box(cx - 10.5, cx + 10.5, -138.0, -47.2, -0.09, 0.002, 0)
    # Lineas laterales amarillas de seguridad
    for sx in (cx - 9.0, cx + 9.0):
        add_box(sx - 0.16, sx + 0.16, -136.0, -47.4, 0.002, 0.008, 1)
    # Linea discontinua blanca central de alineacion SPMT
    for yd in range(-134, -49, 7):
        add_box(cx - 0.14, cx + 0.14, yd, yd + 3.6, 0.002, 0.008, 2)
    # Barreras bajas y conos delimitando el pasillo exterior (fuera de gálibo de ±5.5 m!)
    for side in (-11.4, 11.4):
        for yb in range(-132, -52, 10):
            add_box(cx + side - 0.30, cx + side + 0.30, yb, yb + 4.8, 0.0, 0.85, 3)
            add_box(cx + side - 0.22, cx + side + 0.22, yb + 0.2, yb + 4.6, 0.85, 0.94, 1)
        for yc in range(-135, -50, 6):
            m_cone = Matrix.Translation((cx + side * 0.92, yc, 0.42))
            ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=8, radius1=0.22, radius2=0.05, depth=0.84, matrix=m_cone)
            vs = set(ret["verts"])
            for f in {f for v in vs for f in v.link_faces}:
                if all(v in vs for v in f.verts):
                    f.material_index = 4

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("FL_Gigabay_East_Approach_Corridor")
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new("FL_Gigabay_East_Approach_Corridor", me)
    ob.parent = gb_root
    col_lane.objects.link(ob)


def add_gigabay_interior_lights(gb_root):
    """Iluminacion interior industrial High-Bay para el corredor Este de la Gigabay de Florida."""
    col_lit = ensure_collection("06_Cameras_Lighting")
    # 3 focos AREA principales en techo del corredor Este (con sombras suaves)
    for idx, yp in enumerate((-28.0, 0.0, 28.0)):
        ld = bpy.data.lights.new(f"FL_Gigabay_HighBay_E_{idx}", type="AREA")
        ld.shape = "RECTANGLE"
        ld.size = 18.0
        ld.size_y = 22.0
        ld.energy = 140000.0
        ld.color = (0.95, 0.97, 1.0)
        ld.use_shadow = True
        lo = bpy.data.objects.new(f"FL_Gigabay_HighBay_E_{idx}", ld)
        lo.parent = gb_root
        lo.location = (28.0, yp, 90.0)
        lo.rotation_euler = (0.0, 0.0, 0.0)
        col_lit.objects.link(lo)

    # 3 luces de relleno medio en corredor Este (sin sombras -> cero Shadow buffer full en EEVEE)
    for idx, (xp, yp, zp, rx, ry, rz) in enumerate([
        (14.0, -24.0, 24.0, math.radians(65.0), 0.0, math.radians(-60.0)),
        (14.0,   8.0, 32.0, math.radians(65.0), 0.0, math.radians(-85.0)),
        (42.0,  20.0, 48.0, math.radians(65.0), 0.0, math.radians(105.0)),
    ]):
        ld = bpy.data.lights.new(f"FL_Gigabay_Fill_E_{idx}", type="AREA")
        ld.shape = "RECTANGLE"
        ld.size = 14.0
        ld.size_y = 14.0
        ld.energy = 36000.0
        ld.color = (1.0, 0.95, 0.88)
        ld.use_shadow = False
        lo = bpy.data.objects.new(f"FL_Gigabay_Fill_E_{idx}", ld)
        lo.parent = gb_root
        lo.location = (xp, yp, zp)
        lo.rotation_euler = (rx, ry, rz)
        col_lit.objects.link(lo)

    # Relleno suave en corredor Oeste para profundidad interior
    ld_w = bpy.data.lights.new("FL_Gigabay_HighBay_W", type="AREA")
    ld_w.shape = "RECTANGLE"
    ld_w.size = 22.0
    ld_w.size_y = 55.0
    ld_w.energy = 90000.0
    ld_w.color = (0.90, 0.95, 1.0)
    ld_w.use_shadow = False
    lo_w = bpy.data.objects.new("FL_Gigabay_HighBay_W", ld_w)
    lo_w.parent = gb_root
    lo_w.location = (-28.0, 0.0, 88.0)
    col_lit.objects.link(lo_w)


# ==============================================================================
# 3. APPEND LIMPIO DEL CONVOY SPMT + BOOSTER + BALANCIN ADAPTADOR DE STARBASE
# ==============================================================================
def find_new_obj(new_objs, base_name):
    # Prefiere coincidencia exacta o con sufijo .001
    for o in new_objs:
        if o.name == base_name:
            return o
    for o in new_objs:
        if o.name.startswith(base_name + "."):
            return o
    raise RuntimeError(f"No se encontro objeto importado '{base_name}'")


def append_and_wire_lift_rig(gb_root):
    hook_e = bpy.data.objects["Crane_Hook_400t_E"]
    bridge_e = bpy.data.objects["Crane_Bridge_400t_E"]
    trolley_e = bpy.data.objects["Crane_Trolley_400t_E"]
    cables_e = bpy.data.objects["Crane_Cables_400t_E"]
    door_e = bpy.data.objects["Gigabay_Door_E"]
    door_w = bpy.data.objects["Gigabay_Door_W"]

    before_objs = set(bpy.data.objects)
    before_cols = set(bpy.data.collections)

    target_cols = ["09_SPMT_Horizontal_Cradles", "10_Booster_Horizontal_Lift"]
    with bpy.data.libraries.load(ROLLOUT_RIG_SRC, link=False) as (df, dt):
        dt.collections = [c for c in target_cols if c in df.collections]

    appended_cols = [c for c in dt.collections if c is not None]
    for c in appended_cols:
        if c.name not in bpy.context.scene.collection.children:
            bpy.context.scene.collection.children.link(c)

    new_objs = set(bpy.data.objects) - before_objs

    # Localizar los controladores clave recién importados
    convoy = find_new_obj(new_objs, "SPMT_Convoy_Master")
    aft_hinge = find_new_obj(new_objs, "AFT_Breakover_Hinge_Pivot")
    pivot = find_new_obj(new_objs, "Booster_Bare_Trunnion_Pivot")
    adapter_root = find_new_obj(new_objs, "Crane_Spreader_Adapter_Root")
    attach_pt = find_new_obj(new_objs, "Booster_Trunnion_Attach_Point")
    sling_l = find_new_obj(new_objs, "Sling_Release_Pivot_L")
    sling_r = find_new_obj(new_objs, "Sling_Release_Pivot_R")

    # Limpiar TODAS las animaciones heredadas de los objetos nuevos y de la grua/puerta
    for o in list(new_objs) + [bridge_e, trolley_e, hook_e, door_e]:
        if o.animation_data is not None:
            # Conservar drivers (ej. cables / hojas de puerta), eliminar solo Action!
            o.animation_data.action = None

    # Re-emparentar el balancin adaptador al gancho ORIGINAL de la Gigabay de Florida
    adapter_root.parent = hook_e
    adapter_root.matrix_parent_inverse = Matrix.Identity(4)
    adapter_root.location = (0.0, 0.0, -2.38)
    adapter_root.rotation_euler = (0.0, 0.0, 0.0)
    adapter_root.scale = (1.0, 1.0, 1.0)

    # Re-emparentar SPMT_Convoy_Master al gigabay_Root ORIGINAL de Florida
    convoy.parent = gb_root
    convoy.matrix_parent_inverse = Matrix.Identity(4)
    convoy.location = (28.0, CONVOY_Y_START, 0.0)
    convoy.rotation_euler = (0.0, 0.0, 0.0)
    convoy.scale = (1.0, 1.0, 1.0)

    # Desemparentar Booster_Bare_Trunnion_Pivot al mundo (parent=None) para que ambos CHILD_OF
    # operen en espacio mundo puro SIN doble traslacion de gigabay_Root!
    for c in list(pivot.constraints):
        pivot.constraints.remove(c)
    pivot.parent = None
    pivot.matrix_parent_inverse = Matrix.Identity(4)
    pivot.lock_location = (False, False, False)
    pivot.lock_rotation = (False, False, False)
    pivot.location = (0.0, 0.0, 0.0)
    pivot.rotation_euler = (math.radians(90.0), 0.0, 0.0)
    pivot.scale = (1.0, 1.0, 1.0)

    # Eliminar cualquier objeto duplicado de la Gigabay/gruas arrastrado por dependencias del append
    allowed_set = set()
    def collect_col(col):
        for o in col.objects:
            allowed_set.add(o)
        for sc in col.children:
            collect_col(sc)
    for c in appended_cols:
        collect_col(c)

    dup_prefixes = (
        "gigabay_Root", "Crane_Bridge_", "Crane_Trolley_", "Crane_Hook_",
        "Crane_Cables_", "Gigabay_Door_", "EXT_", "Cam_", "Light_",
    )
    pruned = 0
    for o in list(new_objs):
        if (o not in allowed_set) or o.name.startswith(dup_prefixes):
            bpy.data.objects.remove(o, do_unlink=True)
            pruned += 1

    # Eliminar colecciones duplicadas innecesarias
    allowed_cols = set()
    def collect_subcols(col):
        allowed_cols.add(col)
        for sc in col.children:
            collect_subcols(sc)
    for c in appended_cols:
        collect_subcols(c)
    for c in list(set(bpy.data.collections) - before_cols):
        if c not in allowed_cols:
            bpy.data.collections.remove(c)

    # Configurar los dos constraints CHILD_OF sobre Booster_Bare_Trunnion_Pivot (sin saltos!)
    c_spmt = pivot.constraints.new(type="CHILD_OF")
    c_spmt.name = "CO_SPMT_Convoy"
    c_spmt.target = convoy
    c_spmt.inverse_matrix = Matrix.Translation((0.0, -31.0, 9.05))
    c_spmt.influence = 1.0

    c_crane = pivot.constraints.new(type="CHILD_OF")
    c_crane.name = "CO_Crane_Attach"
    c_crane.target = attach_pt
    c_crane.inverse_matrix = Matrix.Identity(4)
    c_crane.influence = 0.0

    # Asegurar posicion inicial limpia de la puerta Oeste
    if door_w:
        door_w.location.z = 16.0

    bpy.context.view_layer.update()
    print(f"[RIG APPEND OK] Convoy + Booster + Spreader vinculados a Gigabay Florida | Pruned={pruned}")
    return {
        "gb_root": gb_root,
        "door_e": door_e,
        "bridge_e": bridge_e,
        "trolley_e": trolley_e,
        "hook_e": hook_e,
        "cables_e": cables_e,
        "convoy": convoy,
        "aft_hinge": aft_hinge,
        "pivot": pivot,
        "attach_pt": attach_pt,
        "sling_l": sling_l,
        "sling_r": sling_r,
        "c_spmt": c_spmt,
        "c_crane": c_crane,
    }


# ==============================================================================
# 4. ANIMACION INVERSA: ENTRADA HORIZONTAL -> IZADO 90°->0° -> CIERRE PORTON (600 f)
# ==============================================================================
def hook_z_for_pivot_z(z_piv):
    return (z_piv + HOOK_TO_PIVOT) - Z_TROLLEY_LOCAL


def build_reverse_upending_animation(r):
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.render.fps_base = 1.0
    scene.frame_start = FRAME_START
    scene.frame_end = FRAME_END

    door_e = r["door_e"]
    bridge_e = r["bridge_e"]
    trolley_e = r["trolley_e"]
    hook_e = r["hook_e"]
    convoy = r["convoy"]
    aft_hinge = r["aft_hinge"]
    pivot = r["pivot"]
    sling_l = r["sling_l"]
    sling_r = r["sling_r"]
    c_spmt = r["c_spmt"]
    c_crane = r["c_crane"]

    trolley_e.location.x = 0.0

    # --- A) CONVOY SPMT ENTRANDO EN LA GIGABAY DE FLORIDA (f.1..150: Y_local -88.0 -> 0.0 m) ---
    for fr, yc in ((1, CONVOY_Y_START), (150, 0.0), (600, 0.0)):
        convoy.location = (28.0, yc, 0.0)
        convoy.keyframe_insert(data_path="location", index=1, frame=fr)
    set_bezier_smooth(convoy)

    # --- B) DESCENSO DEL BALANCIN 400t SOBRE LOS MUNONES (f.1..152 arriba -> f.152..208 baja a Z=9.05) ---
    bridge_e.location.y = -31.0
    bridge_e.keyframe_insert(data_path="location", index=1, frame=1)
    bridge_e.keyframe_insert(data_path="location", index=1, frame=230)

    z_hook_wait = hook_z_for_pivot_z(33.0)
    for fr, hz in ((1, z_hook_wait), (152, z_hook_wait), (208, HOOK_Z_SEATED), (230, HOOK_Z_SEATED)):
        hook_e.location.z = hz
        hook_e.keyframe_insert(data_path="location", index=2, frame=fr)

    # --- C) CIERRE DE ESLINGAS INFERIORES VERDES (+-11.5 deg -> 0.0 deg abrazando munones) ---
    for fr, ang in ((1, 11.5), (204, 11.5), (226, 0.0), (600, 0.0)):
        sling_l.rotation_euler = (0.0, math.radians(ang), 0.0)
        sling_r.rotation_euler = (0.0, -math.radians(ang), 0.0)
        sling_l.keyframe_insert(data_path="rotation_euler", index=1, frame=fr)
        sling_r.keyframe_insert(data_path="rotation_euler", index=1, frame=fr)
    set_bezier_smooth(sling_l)
    set_bezier_smooth(sling_r)

    # --- D) TRANSFERENCIA INSTANTANEA CHILD_OF EN f.228 -> f.229 (SPMT -> GRUA 400t) ---
    for fr, inf_s, inf_c in ((1, 1.0, 0.0), (228, 1.0, 0.0), (229, 0.0, 1.0), (600, 0.0, 1.0)):
        c_spmt.influence = inf_s
        c_crane.influence = inf_c
        c_spmt.keyframe_insert(data_path="influence", frame=fr)
        c_crane.keyframe_insert(data_path="influence", frame=fr)
    set_constant_interp(pivot, "constraints")

    # --- E) IZADO ACOPLADO INVERSO: HORIZONTAL (90 deg) -> VERTICAL (0 deg) (f.230..480) ---
    def key_upending_pose(fr, theta_deg):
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

    # Mantener horizontal (90 deg) hasta el inicio del izado (f.230)
    pivot.rotation_euler = (math.radians(90.0), 0.0, 0.0)
    pivot.keyframe_insert(data_path="rotation_euler", index=0, frame=1)
    aft_hinge.rotation_euler = (math.radians(90.0), 0.0, 0.0)
    aft_hinge.keyframe_insert(data_path="rotation_euler", index=0, frame=1)
    key_upending_pose(230, 90.0)

    # Arco acoplado exacto cada 3 frames (f.233..480 -> 90 deg -> 0 deg!)
    for fr in range(233, 481, 3):
        u = smoother_step((fr - 230.0) / 250.0)
        key_upending_pose(fr, 90.0 * (1.0 - u))
    key_upending_pose(480, 0.0)
    key_upending_pose(600, 0.0)

    set_bezier_smooth(bridge_e)
    set_bezier_smooth(hook_e)
    set_bezier_smooth(pivot, "rotation_euler")
    set_bezier_smooth(aft_hinge, "rotation_euler")

    # --- F) MEGAPORTON ESTE: ABIERTO (78 m) HASTA f.495 -> CIERRE TELESCOPICO COMPLETO (f.495..595 -> 0 m) ---
    for fr, zv in ((1, 78.0), (495, 78.0), (595, 0.0), (600, 0.0)):
        door_e.location.z = zv
        door_e.keyframe_insert(data_path="location", index=2, frame=fr)
    set_bezier_smooth(door_e)


# ==============================================================================
# 5. AUDITORIA CINEMATICA DETERMINISTA (SALTO HANDOFF, ERROR AFT, CABLES)
# ==============================================================================
def verify_kinematics(r):
    scene = bpy.context.scene
    pivot = r["pivot"]
    aft_hinge = r["aft_hinge"]
    hook_e = r["hook_e"]
    cables_e = r["cables_e"]
    convoy = r["convoy"]
    door_e = r["door_e"]

    print("\n" + "=" * 92)
    print("VERIFICACION CINEMATICA DETERMINISTA — GIGABAY FLORIDA (ENTRADA + IZADO 90°->0° + CIERRE)")
    print("=" * 92)

    check_frames = [1, 60, 120, 150, 208, 228, 229, 270, 330, 360, 420, 480, 540, 600]
    p228 = None
    max_aft_err = 0.0
    max_cab_err = 0.0
    handoff_jump = 0.0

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

        booster_base_w = pe.matrix_world @ Vector((0.0, 0.0, -63.30))
        aft_clamp_w = ah.matrix_world @ Vector((0.0, 4.90, 0.35))
        aft_err = (booster_base_w - aft_clamp_w).length
        max_aft_err = max(max_aft_err, aft_err)

        cab_err = abs((ce.matrix_world.translation.z - ce.scale.z) - (he.matrix_world.translation.z + 1.45))
        max_cab_err = max(max_cab_err, cab_err)

        jump_str = ""
        if fr == 228:
            p228 = p_pos.copy()
        elif fr == 229 and p228 is not None:
            handoff_jump = (p_pos - p228).length
            jump_str = f" | HANDOFF_JUMP={handoff_jump:.6f}m"

        print(
            f"f={fr:3d} (t={(fr-1)/FPS:4.1f}s) | DoorZ={de.location.z:5.1f}m | "
            f"ConvoyY={ve.location.y:+6.1f}m | PivotW=({p_pos.x:5.1f},{p_pos.y:5.1f},{p_pos.z:5.2f}) | "
            f"rotX={p_rot_x:5.1f}° AFT={ah_rot_x:5.1f}° | AftErr={aft_err:.5f}m | CabErr={cab_err:.4f}m{jump_str}"
        )

    print(f"[CHECK] Max AftBaseErr={max_aft_err:.6f}m (<0.01) | Max CabErr={max_cab_err:.6f}m (<0.001) | HandoffJump={handoff_jump:.6f}m (<0.001)")
    assert max_aft_err < 0.01, f"AftBaseErr demasiado alto: {max_aft_err}"
    assert max_cab_err < 0.001, f"CabErr demasiado alto: {max_cab_err}"
    assert handoff_jump < 0.001, f"Handoff jump demasiado alto: {handoff_jump}"
    print("Estado global cinematica Gigabay Florida: 100% VERIFICADO")
    print("=" * 92 + "\n")


# ==============================================================================
# 6. SECUENCIA CINEMATOGRAFICA DE 5 PLANOS (TIMELINE MARKERS) + CAMARAS ESTATICAS
# ==============================================================================
def create_cam(col, name, lens, parent=None, clip_start=0.25, clip_end=15000.0):
    cd = bpy.data.cameras.new(name + "_Data")
    cd.lens = float(lens)
    cd.sensor_width = 36.0
    cd.clip_start = clip_start
    cd.clip_end = clip_end
    co = bpy.data.objects.new(name, cd)
    col.objects.link(co)
    if parent is not None:
        co.parent = parent
    return co


def make_target(col, name, parent=None):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = "PLAIN_AXES"
    e.empty_display_size = 2.0
    col.objects.link(e)
    if parent is not None:
        e.parent = parent
    return e


def bind_track_to(cam, tgt):
    con = cam.constraints.new(type="TRACK_TO")
    con.target = tgt
    con.track_axis = "TRACK_NEGATIVE_Z"
    con.up_axis = "UP_Y"
    return con


def build_cameras_5shots(gb_root):
    scene = bpy.context.scene
    col_cin = ensure_collection("00_CINEMA_CAMERAS_5SHOTS")
    col_sta = ensure_collection("00_STATIC_INSPECTION_CAMERAS")

    # Todos los planos emparentados a gb_root -> coordenadas limpias locales a la Gigabay!
    # --------------------------------------------------------------------------
    # PLANO 1 (f.1-120, 0-4s): Dron Exterior Roberts Road + Entrada a la Gigabay
    # Muestra la factoria de Florida (Gigabay, gruas, HangarX, estanques, arbolado)
    # y el convoy SPMT entrando horizontalmente por el megaportón Este abierto.
    # --------------------------------------------------------------------------
    cam1 = create_cam(col_cin, "Cinema_Shot01_RobertsRd_RollIn", lens=24.0, parent=gb_root)
    tgt1 = make_target(col_cin, "Cinema_Tgt01", parent=gb_root)
    bind_track_to(cam1, tgt1)
    keyframe_vec(cam1, "location", 1,   (-58.0, -182.0, 48.0))
    keyframe_vec(cam1, "location", 60,  (-38.0, -148.0, 36.0))
    keyframe_vec(cam1, "location", 120, (-22.0, -120.0, 26.0))
    keyframe_vec(tgt1, "location", 1,   (26.0,   -60.0, 16.0))
    keyframe_vec(tgt1, "location", 60,  (28.0,   -46.0, 18.0))
    keyframe_vec(tgt1, "location", 120, (28.0,   -28.0, 18.0))
    set_bezier_smooth(cam1); set_bezier_smooth(tgt1)

    # --------------------------------------------------------------------------
    # PLANO 2 (f.121-240, 4-8s): Interior Umbral — Frenada, Descenso Balancin y Cierre Eslingas
    # Posicionado limpiamente DENTRO del vano libre del megaportón Este (X=21.2 > 20.0 m)
    # sin obstruccion de jambas ni pilares, acompanando balancin blanco y eslingas verdes.
    # --------------------------------------------------------------------------
    cam2 = create_cam(col_cin, "Cinema_Shot02_Spreader_Lock", lens=22.0, parent=gb_root)
    tgt2 = make_target(col_cin, "Cinema_Tgt02", parent=gb_root)
    bind_track_to(cam2, tgt2)
    keyframe_vec(cam2, "location", 121, (21.2, -52.5, 13.8))
    keyframe_vec(cam2, "location", 180, (21.0, -47.0, 13.5))
    keyframe_vec(cam2, "location", 240, (20.8, -44.0, 12.2))
    keyframe_vec(tgt2, "location", 121, (28.0, -24.0, 16.5))
    keyframe_vec(tgt2, "location", 180, (28.0, -30.5, 16.5))
    keyframe_vec(tgt2, "location", 240, (28.0, -30.5, 12.5))
    set_bezier_smooth(cam2); set_bezier_smooth(tgt2)

    # --------------------------------------------------------------------------
    # PLANO 3 (f.241-360, 8-12s): Detalle Interior del Basculamiento AFT (90 deg -> 45 deg)
    # Usa el corredor interior despejado junto a la base de 33 motores (verificado en detalle_03)
    # mostrando la horquilla negra AFT girando limpiamente mientras sube el Booster.
    # --------------------------------------------------------------------------
    cam3 = create_cam(col_cin, "Cinema_Shot03_AFT_Breakover_Mid", lens=22.0, parent=gb_root)
    tgt3 = make_target(col_cin, "Cinema_Tgt03", parent=gb_root)
    bind_track_to(cam3, tgt3)
    keyframe_vec(cam3, "location", 241, (18.5,  19.0,  9.5))
    keyframe_vec(cam3, "location", 300, (19.5,  15.5, 11.5))
    keyframe_vec(cam3, "location", 360, (20.5,  11.0, 14.0))
    keyframe_vec(tgt3, "location", 241, (28.0,  31.5,  8.5))
    keyframe_vec(tgt3, "location", 300, (28.0,  29.0, 13.5))
    keyframe_vec(tgt3, "location", 360, (28.0,  26.5, 20.5))
    set_bezier_smooth(cam3); set_bezier_smooth(tgt3)

    # --------------------------------------------------------------------------
    # PLANO 4 (f.361-480, 12-16s): Gran Angular Interior — Verticalizacion Final (45 deg -> 0 deg)
    # Posicionado limpiamente en X=21.6 m (libre de jambas y pilares) mirando hacia arriba
    # siguiendo al Booster de 70m y al puente grua 400t hasta quedar 100% vertical.
    # --------------------------------------------------------------------------
    cam4 = create_cam(col_cin, "Cinema_Shot04_Interior_Vertical", lens=18.0, parent=gb_root)
    tgt4 = make_target(col_cin, "Cinema_Tgt04", parent=gb_root)
    bind_track_to(cam4, tgt4)
    keyframe_vec(cam4, "location", 361, (21.6, -42.5,  9.5))
    keyframe_vec(cam4, "location", 420, (21.6, -46.0, 11.0))
    keyframe_vec(cam4, "location", 480, (21.8, -50.0, 13.0))
    keyframe_vec(tgt4, "location", 361, (28.0,  20.0, 32.0))
    keyframe_vec(tgt4, "location", 420, (28.0,  28.5, 40.0))
    keyframe_vec(tgt4, "location", 480, (28.0,  32.5, 43.0))
    set_bezier_smooth(cam4); set_bezier_smooth(tgt4)

    # --------------------------------------------------------------------------
    # PLANO 5 (f.481-600, 16-20s): Dron Exterior Roberts Road + Cierre Completo del Porton
    # Comienza alineado revelando al Booster 100% vertical dentro del vano abierto y se aleja
    # sobre Roberts Road mientras las 11 hojas telescopicas descienden y sellan la Gigabay.
    # --------------------------------------------------------------------------
    cam5 = create_cam(col_cin, "Cinema_Shot05_RobertsRd_DoorClose", lens=24.0, parent=gb_root)
    tgt5 = make_target(col_cin, "Cinema_Tgt05", parent=gb_root)
    bind_track_to(cam5, tgt5)
    keyframe_vec(cam5, "location", 481, (34.0, -96.0,  20.0))
    keyframe_vec(cam5, "location", 540, (54.0, -134.0, 32.0))
    keyframe_vec(cam5, "location", 600, (72.0, -172.0, 44.0))
    keyframe_vec(tgt5, "location", 481, (28.0,   20.0, 36.0))
    keyframe_vec(tgt5, "location", 540, (26.0,  -14.0, 42.0))
    keyframe_vec(tgt5, "location", 600, (22.0,  -38.0, 48.0))
    set_bezier_smooth(cam5); set_bezier_smooth(tgt5)

    scene.timeline_markers.clear()
    markers = [
        ("Shot01_RobertsRd_RollIn",    1,   cam1),
        ("Shot02_Spreader_Lock",       121, cam2),
        ("Shot03_AFT_Breakover_Mid",   241, cam3),
        ("Shot04_Interior_Vertical",   361, cam4),
        ("Shot05_RobertsRd_DoorClose", 481, cam5),
    ]
    for mn, mf, mc in markers:
        mk = scene.timeline_markers.new(name=mn, frame=mf)
        mk.camera = mc

    scene.camera = cam1

    # 3 Camaras estaticas de auditoria (contexto Roberts Rd, detalle balancin, detalle AFT 45 deg)
    def aimed_static(name, loc_local, tgt_local, lens):
        c = create_cam(col_sta, name, lens=lens, parent=gb_root)
        c.location = Vector(loc_local)
        c.rotation_euler = (Vector(tgt_local) - Vector(loc_local)).to_track_quat("-Z", "Y").to_euler()
        return c

    static_cams = {
        "campus_rollin": aimed_static(
            "Cam_FL_GB_Static_01_Campus_RollIn",
            (-165.0, -240.0, 115.0), (15.0, -45.0, 26.0), 26.0
        ),
        "spreader_detail": aimed_static(
            "Cam_FL_GB_Static_02_Spreader_Closeup",
            (18.5, -42.0, 15.5), (28.0, -31.0, 13.0), 32.0
        ),
        "aft_45deg": aimed_static(
            "Cam_FL_GB_Static_03_AFT_45deg_Detail",
            (17.0, 20.0, 9.5), (28.0, 32.6, 8.5), 26.0
        ),
    }

    return markers, static_cams


def active_cam_for_frame(markers, frame):
    chosen = markers[0][2]
    for _, mf, mc in markers:
        if frame >= mf:
            chosen = mc
    return chosen


# ==============================================================================
# 7. CAPTURAS RAPIDAS EEVEE (1 POR SEGUNDO: 21 CAPTURAS + HOJA 7x3 + 3 DETALLES)
# ==============================================================================
def build_contact_sheet_7x3(image_paths, out_path):
    """Compone hoja de contacto 7x3 (21 capturas: t=0s..20s) con numpy + bpy.data.images."""
    n = len(image_paths)
    if n == 0:
        return
    cols, rows = 7, 3
    imgs = []
    w0, h0 = None, None
    for p in image_paths[:cols * rows]:
        im = bpy.data.images.load(p, check_existing=False)
        w, h = im.size[0], im.size[1]
        arr = np.array(im.pixels[:], dtype=np.float32).reshape((h, w, 4))
        bpy.data.images.remove(im)
        arr_small = arr[::2, ::2, :]  # 640x360 cada celda -> mosaico nitido 4544x1112!
        if w0 is None:
            h0, w0 = arr_small.shape[0], arr_small.shape[1]
        imgs.append(arr_small)

    pad = 8
    W = cols * w0 + (cols + 1) * pad
    H = rows * h0 + (rows + 1) * pad
    canvas = np.zeros((H, W, 4), dtype=np.float32)
    canvas[:, :, 0:3] = 0.06
    canvas[:, :, 3] = 1.0

    for idx, arr in enumerate(imgs):
        r = idx // cols
        c = idx % cols
        y_top = H - pad - r * (h0 + pad)
        y_bot = y_top - h0
        x_left = pad + c * (w0 + pad)
        x_right = x_left + w0
        canvas[y_bot:y_top, x_left:x_right, :] = arr

    out_img = bpy.data.images.new("FL_GB_Contact_Sheet_7x3", width=W, height=H, alpha=False)
    out_img.pixels.foreach_set(canvas.ravel())
    out_img.filepath_raw = out_path
    out_img.file_format = "PNG"
    out_img.save()
    bpy.data.images.remove(out_img)
    print(f"[CONTACT SHEET OK] {out_path} ({W}x{H})")


def configure_fast_eevee_preview(scene):
    scene.render.engine = "BLENDER_EEVEE"
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 12
    if hasattr(scene.eevee, "use_shadows"):
        scene.eevee.use_shadows = True
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = -0.20


def capture_review_shots(markers, static_cams):
    os.makedirs(OUT_CAPTURES_DIR, exist_ok=True)
    scene = bpy.context.scene
    configure_fast_eevee_preview(scene)

    # 1) 21 capturas (1 cada segundo exacto: t=0s..20s -> f=1, 30, 60, ..., 600)
    sec_frames = [1] + [s * FPS for s in range(1, 21)]
    sec_paths = []
    for sec_idx, f in enumerate(sec_frames):
        cam = active_cam_for_frame(markers, f)
        scene.frame_set(f)
        scene.camera = cam
        bpy.context.view_layer.update()
        fname = f"sec_{sec_idx:02d}_f{f:03d}.png"
        fpath = os.path.join(OUT_CAPTURES_DIR, fname)
        scene.render.filepath = fpath
        bpy.ops.render.render(write_still=True)
        sec_paths.append(fpath)
        print(f"[CAPTURE {sec_idx+1:2d}/21] t={sec_idx:2d}s f={f:3d} cam={cam.name} -> {fname}", flush=True)

    # 2) Hoja de contacto 7x3 con los 21 segundos
    cs_path = os.path.join(OUT_CAPTURES_DIR, "contact_sheet_simulacion_20s_7x3.png")
    build_contact_sheet_7x3(sec_paths, cs_path)

    # 3) 3 vistas estaticas de auditoria (desvinculando temporalmente mk.camera!)
    saved_mk = [(mk, mk.camera) for mk in scene.timeline_markers]
    for mk, _ in saved_mk:
        mk.camera = None

    detail_specs = [
        ("campus_rollin",   1,   "detalle_01_campus_roberts_road_entrada.png"),
        ("spreader_detail", 226, "detalle_02_enganche_balancin_eslingas.png"),
        ("aft_45deg",       355, "detalle_03_basculamiento_aft_45deg.png"),
    ]
    for key, f, fname in detail_specs:
        scene.frame_set(f)
        scene.camera = static_cams[key]
        bpy.context.view_layer.update()
        fpath = os.path.join(OUT_CAPTURES_DIR, fname)
        scene.render.filepath = fpath
        bpy.ops.render.render(write_still=True)
        print(f"[DETAIL CAPTURE OK] f={f:3d} cam={static_cams[key].name} -> {fname}", flush=True)

    for mk, cam in saved_mk:
        mk.camera = cam

    # Restaurar escena en frame 1 con Plano 1 activo
    scene.frame_set(1)
    scene.camera = markers[0][2]
    bpy.context.view_layer.update()


# ==============================================================================
# 8. EJECUCION PRINCIPAL
# ==============================================================================
def main():
    assert os.path.exists(ROBERTS_ROAD_SRC), f"No existe {ROBERTS_ROAD_SRC}"
    assert os.path.exists(ROLLOUT_RIG_SRC), f"No existe {ROLLOUT_RIG_SRC}"

    bpy.ops.wm.open_mainfile(filepath=ROBERTS_ROAD_SRC)
    scene = bpy.context.scene
    scene.name = "Roberts_Road_Florida_Gigabay_Izado"

    gb_root = bpy.data.objects["gigabay_Root"]
    prepare_roberts_road_corridor(gb_root)
    add_gigabay_interior_lights(gb_root)
    refs = append_and_wire_lift_rig(gb_root)
    build_reverse_upending_animation(refs)
    verify_kinematics(refs)
    markers, static_cams = build_cameras_5shots(gb_root)

    # Configurar EEVEE limpio antes de guardar para apertura agil en Blender
    configure_fast_eevee_preview(scene)
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080

    os.makedirs(os.path.dirname(OUT_BLEND), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    print(f"[SAVED BLEND] {OUT_BLEND}", flush=True)

    capture_review_shots(markers, static_cams)
    print("[DONE] Simulacion Gigabay Florida (entrada + izado 90°->0° + cierre porton) completada.", flush=True)


if __name__ == "__main__":
    main()
