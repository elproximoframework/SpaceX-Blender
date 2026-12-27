#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_lc39a_florida_booster_stacking.py
=======================================
Genera la simulacion completa en el Complejo de Lanzamiento 39A (LC-39A, KSC, Florida)
en Blender 5.1.2 (escala real 1:1, Z-up, 1u = 1.0 m), SIN modificar ningun .blend fuente:

  - Abre `lc39a_florida.blend` (torre Starship en (205, 15, 0) rot_z=-50 deg, Chopsticks,
    OLM + trinchera, pad historico Falcon 9, torre de agua 88 m y costa atlantica).
  - Importa por append limpio el convoy vertical profesional (`01_SPMT_Pro_C1` +
    `02_Booster_Transport_Stand_Pro` + `02_BOOSTER_V3_MODULAR` con 33 Raptor 3 y Grid Fins)
    desde `spmt_booster_pro_stand.blend`.
  - Extiende el corredor de hormigon de llegada noreste hacia el punto exacto de recogida
    sin colisiones `P_pickup = (+8.87, +31.33)` en espacio local de la plataforma Starship.
  - Anima 20.0 segundos exactos (600 frames @ 30 fps) en 5 planos cinematograficos:
      * Fase 1 (f.1-165,   0-5.5s):   Llegada del SPMT + Booster vertical hasta P_pickup
      * Fase 2 (f.166-239, 5.5-8.0s): Cierre de Chopsticks (+14 -> +2.5/-3.8 deg) + ascenso
                                      al contacto con pines (65.0 -> 67.8 m) + Handoff 1
      * Fase 3 (f.240-450, 8.0-15.0s):Izado +18.5 m (toberas +4.4 m sobre OLM), retirada del
                                      SPMT vacio y giro aereo acoplado (+102 -> 0 deg) a la OLM
      * Fase 4 (f.451-545, 15-18.2s): Descenso de precision (-6.55 m) y asentado a ras sobre
                                      OLM_Clamp_Ring (Z_ring = 16.45 m) + Handoff 2
      * Fase 5 (f.546-600, 18.2-20s): Descenso leve y apertura de Chopsticks + panoramica LC-39A
  - Ejecuta auditoria determinista de saltos (< 0.001 m), holgura de toberas sobre OLM y
    asiento radial/vertical exacto en OLM_Clamp_Ring.
  - Guarda `lc39a_florida_booster_stacking.blend` y genera 21 capturas rapidas EEVEE
    (1 por segundo: t=0s..20s), hoja de contacto 7x3 y 3 vistas de detalle (sin Cycles ni video).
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

LC39A_SRC = os.path.join(BLENDER_ROOT, "florida", "lc39a_florida.blend")
SPMT_BOOSTER_SRC = os.path.join(STARBASE_DIR, "spmt_booster_pro_stand.blend")

OUT_BLEND = os.path.join(BLENDER_ROOT, "florida", "lc39a_florida_booster_stacking.blend")
OUT_CAPTURES_DIR = (
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship"
    r"\referencias\referencias_lc39a_booster_stacking\capturas_simulacion"
)

FPS = 30
FRAME_START = 1
FRAME_END = 600  # 20.0 segundos exactos @ 30 fps

# ==============================================================================
# 1. CONSTANTES GEOMETRICAS VERIFICADAS EN LC-39A Y SPMT_BOOSTER_PRO_STAND
# ==============================================================================
# En coordenadas locales de pad2_complex_assembly_Root:
HINGE_XY = Vector((7.50, 6.50))       # Pivote de Pad2_Carriage / Chopsticks en esquina NE torre
OLM_XY = Vector((31.50, 0.00))        # Centro del anillo OLM_Clamp_Ring
V_OLM = OLM_XY - HINGE_XY             # (+24.00, -6.50), R = 24.8646 m

SWING_PICKUP_DEG = 102.0              # Giro +102 deg hacia explanada NE (cero colision con trinchera/torre)
_rad_p = math.radians(SWING_PICKUP_DEG)
PICKUP_XY = Vector((
    HINGE_XY.x + V_OLM.x * math.cos(_rad_p) - V_OLM.y * math.sin(_rad_p),
    HINGE_XY.y + V_OLM.x * math.sin(_rad_p) + V_OLM.y * math.cos(_rad_p),
))  # (+8.869, +31.327)

SPMT_Y_START = 92.0                   # Inicio del convoy sobre carretera NE de LC-39A
SPMT_Y_RETREAT = 62.0                 # Retroceso del SPMT vacio tras despegar el Booster

CHOPSTICKS_ROOT_Z = 44.0              # Cota base de pad2_chopsticks_Root en lc39a_florida.blend
RAIL_TOP_OFFSET = 1.41                # Borde superior del riel de Chopsticks sobre Pad2_Carriage
PIN_HEIGHT_ABOVE_ROOT = 65.40         # Altura de pines de captura sobre Booster_V3_Root (67.80 - 2.40)
Z_ANCHOR_REL = RAIL_TOP_OFFSET - PIN_HEIGHT_ABOVE_ROOT  # -63.99 m (Z_root = Z_carriage_world - 63.99)

Z_ROOT_SPMT = 2.40                    # Booster_V3_Root montado en BTS_V3_Pro (falda en 4.50 m, toberas en 2.40 m)
Z_ROOT_LIFT = 20.90                   # Booster elevado (+18.50 m -> toberas +4.40 m sobre OLM_Top_Deck 16.50 m!)
Z_ROOT_OLM  = 13.50                   # Booster asentado en OLM (BA_Ring_01 a ras en 16.51 m sobre OLM_Top_Deck 16.50 m!)

# Angulos de apertura/cierre de los brazos (respecto al eje de giro comun theta_swing)
DELTA_L_OPEN  =  14.0
DELTA_R_OPEN  = -14.0
DELTA_L_CLAMP =   2.5                 # Cara interior en +4.85 m (+0.35 m libre del fuselaje R=4.50 m)
DELTA_R_CLAMP =  -3.8                 # Cara interior en -5.00 m (+0.50 m libre del fuselaje R=4.50 m)


def carriage_local_z_for_root_z(z_root):
    z_carriage_world = z_root - Z_ANCHOR_REL  # z_root + 63.99
    return z_carriage_world - CHOPSTICKS_ROOT_Z


# ==============================================================================
# 2. UTILIDADES DE COLOR, MATERIALES Y F-CURVES (BLENDER 5.1.2)
# ==============================================================================
def srgb_to_lin(hex_str):
    h = hex_str.lstrip("#")
    vals = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in vals)


def make_mat(name, hex_col, roughness=0.72, metallic=0.0):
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
# 3. EXTENSION DEL CORREDOR DE LLEGADA SPMT EN LC-39A
# ==============================================================================
def build_lc39a_spmt_approach_pad(pad_root):
    """Extiende el pavimento de hormigon NE y marcas de guia hasta el punto exacto de captura."""
    col = ensure_collection("07_LC39A_SPMT_Rollout_Apron")
    m_conc = make_mat("LC39A_Rollout_Concrete", "#BDBAB1", roughness=0.82)
    m_yel = make_mat("LC39A_Rollout_Yellow", "#EBBA1C", roughness=0.46)
    m_wht = make_mat("LC39A_Rollout_White", "#ECEEF0", roughness=0.58)
    mats = [m_conc, m_yel, m_wht]

    bm = bmesh.new()

    def add_box(x0, x1, y0, y1, z0, z1, midx):
        m = Matrix.Translation(((x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5)) @ Matrix.Diagonal(
            (abs(x1 - x0), abs(y1 - y0), abs(z1 - z0), 1.0)
        )
        ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
        vs = set(ret["verts"])
        for f in {f for v in vs for f in v.link_faces}:
            if all(v in vs for v in f.verts):
                f.material_index = midx

    px, py = PICKUP_XY.x, PICKUP_XY.y
    # Losa limpia de hormigon desde el borde de Pad_Base_Slab (Y=35.8) hasta la carretera (Y=118)
    add_box(px - 8.5, px + 7.0, 22.0, 118.0, -0.05, 0.015, 0)
    # Lineas laterales amarillas del corredor pesado SPMT
    add_box(px - 6.6, px - 6.3, 24.0, 114.0, 0.015, 0.022, 1)
    add_box(px + 6.0, px + 6.3, 24.0, 114.0, 0.015, 0.022, 1)
    # Linea discontinua blanca de centrado del convoy
    for yd in range(32, 112, 7):
        add_box(px - 0.14, px + 0.14, yd, yd + 3.6, 0.015, 0.022, 2)
    # Marca cuadrada amarilla del punto exacto de parada / recogida (P_pickup)
    add_box(px - 5.5, px + 5.5, py - 5.6, py - 5.2, 0.016, 0.024, 1)
    add_box(px - 5.5, px + 5.5, py + 5.2, py + 5.6, 0.016, 0.024, 1)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("LC39A_SPMT_Pickup_Lane")
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new("LC39A_SPMT_Pickup_Lane", me)
    ob.parent = pad_root
    col.objects.link(ob)


# ==============================================================================
# 4. ACTUALIZACION DEL RIG DE CHOPSTICKS PARA GIRO ACOPLADO (+102° -> 0°) + APERTURA
# ==============================================================================
def upgrade_chopsticks_rig_for_stacking(pad_root):
    carriage = bpy.data.objects["Pad2_Carriage"]
    arm_L = bpy.data.objects["Pad2_Chopstick_L"]
    arm_R = bpy.data.objects["Pad2_Chopstick_R"]
    ctrl = bpy.data.objects.get("Pad2_Chopsticks_CTRL")

    # 1) Actualizar limite de altura de Pad2_Carriage al rango fisico real de la torre [35 m, 132 m]
    #    (pad2_chopsticks_Root esta en Z = 44.0 m -> local min = -9.0 m, max = +88.0 m)
    for c in carriage.constraints:
        if c.type == "LIMIT_LOCATION":
            c.min_z = -9.0
            c.max_z = 88.0

    # 2) Crear un Empty intermedio `Chopsticks_Swing_Pivot` dentro de Pad2_Carriage para
    #    el giro acoplado de ambos brazos (+102° -> 0°) y el anclaje del Booster!
    col_chop = carriage.users_collection[0] if carriage.users_collection else bpy.context.scene.collection
    swing_piv = bpy.data.objects.new("Chopsticks_Swing_Pivot", None)
    swing_piv.empty_display_type = "ARROWS"
    swing_piv.empty_display_size = 3.0
    col_chop.objects.link(swing_piv)
    swing_piv.parent = carriage
    swing_piv.matrix_parent_inverse = Matrix.Identity(4)
    swing_piv.location = (0.0, 0.0, 0.0)
    swing_piv.rotation_euler = (0.0, 0.0, 0.0)

    # Desactivar constraints restrictivos antiguos en brazos y emparentarlos a Chopsticks_Swing_Pivot
    # para que puedan abrir/cerrar independientemente mientras giran juntos sobre swing_piv!
    for arm in (arm_L, arm_R):
        for c in list(arm.constraints):
            arm.constraints.remove(c)
        arm.parent = swing_piv
        arm.matrix_parent_inverse = Matrix.Identity(4)
        arm.location = (0.0, 0.0, 0.0)
        arm.rotation_euler = (0.0, 0.0, 0.0)
        arm.lock_rotation = (True, True, False)

    # Re-emparentar los pivotes base de los actuadores hidraulicos a swing_piv para que
    # trabajen limpiamente sobre el rango de apertura/cierre a cualquier angulo de giro!
    for act_nm in (
        "Actuator_L_Carriage_Pivot", "Actuator_R_Carriage_Pivot",
        "Carriage_Swing_Actuator_L_Barrel", "Carriage_Swing_Actuator_R_Barrel",
    ):
        ao = bpy.data.objects.get(act_nm)
        if ao is not None:
            loc_save = ao.location.copy()
            rot_save = ao.rotation_euler.copy()
            ao.parent = swing_piv
            ao.matrix_parent_inverse = Matrix.Identity(4)
            ao.location = loc_save
            ao.rotation_euler = rot_save

    # Anchor del Booster colgado de los Chopsticks (en espacio local de swing_piv!)
    # Cuando swing_piv.rot_z = 0° -> (+24.0, -6.5) = OLM (+31.5, 0.0)
    # Cuando swing_piv.rot_z = +102° -> P_pickup (+8.869, +31.327)
    anchor_chop = bpy.data.objects.new("Anchor_Chopsticks_Booster", None)
    anchor_chop.empty_display_type = "PLAIN_AXES"
    anchor_chop.empty_display_size = 2.5
    col_chop.objects.link(anchor_chop)
    anchor_chop.parent = swing_piv
    anchor_chop.matrix_parent_inverse = Matrix.Identity(4)
    anchor_chop.location = (V_OLM.x, V_OLM.y, Z_ANCHOR_REL)
    anchor_chop.rotation_euler = (0.0, 0.0, 0.0)

    # Anchor estatico de asiento definitivo sobre la OLM (en pad_root local)
    anchor_olm = bpy.data.objects.new("Anchor_OLM_Seat", None)
    anchor_olm.empty_display_type = "PLAIN_AXES"
    anchor_olm.empty_display_size = 2.5
    col_chop.objects.link(anchor_olm)
    anchor_olm.parent = pad_root
    anchor_olm.matrix_parent_inverse = Matrix.Identity(4)
    anchor_olm.location = (OLM_XY.x, OLM_XY.y, Z_ROOT_OLM)
    anchor_olm.rotation_euler = (0.0, 0.0, 0.0)

    if ctrl is not None:
        ctrl.rotation_euler = (0.0, 0.0, 0.0)

    bpy.context.view_layer.update()
    return {
        "carriage": carriage,
        "swing_piv": swing_piv,
        "arm_L": arm_L,
        "arm_R": arm_R,
        "anchor_chop": anchor_chop,
        "anchor_olm": anchor_olm,
    }


# ==============================================================================
# 5. APPEND LIMPIO DEL CONVOY VERTICAL (SPMT + BTS_V3_PRO + BOOSTER V3 33 RAPTORS)
# ==============================================================================
def append_vertical_spmt_and_booster(pad_root, chop_refs):
    before_objs = set(bpy.data.objects)
    target_cols = ["01_SPMT_Pro_C1", "02_Booster_Transport_Stand_Pro", "02_BOOSTER_V3_MODULAR"]
    with bpy.data.libraries.load(SPMT_BOOSTER_SRC, link=False) as (df, dt):
        dt.collections = [c for c in target_cols if c in df.collections]

    appended_cols = [c for c in dt.collections if c is not None]
    col_convoy_wrap = ensure_collection("08_LC39A_Booster_Vertical_Convoy")
    for c in appended_cols:
        if c.name not in col_convoy_wrap.children:
            col_convoy_wrap.children.link(c)

    new_objs = set(bpy.data.objects) - before_objs
    for o in new_objs:
        if o.animation_data is not None:
            o.animation_data_clear()

    spmt_root = bpy.data.objects["SPMT_U01_Booster_2x12"]
    bts_root = bpy.data.objects["BTS_V3_Pro_Root"]
    bts_anchor = bpy.data.objects["Booster_V3_On_BTS_Anchor"]
    booster_root = bpy.data.objects["Booster_V3_Root"]

    # Eliminar posible carretera/entorno sobrante si se importo
    for o in list(new_objs):
        if "Starbase_Rollout_Road" in o.name or o.type in ("CAMERA", "LIGHT"):
            bpy.data.objects.remove(o, do_unlink=True)

    # Crear controlador maestro `LC39A_SPMT_Vertical_Master` centrado bajo el eje del Booster
    # y orientado para circular recto por el corredor -Y hacia P_pickup (+8.869, +31.327)
    spmt_master = bpy.data.objects.new("LC39A_SPMT_Vertical_Master", None)
    spmt_master.empty_display_type = "ARROWS"
    spmt_master.empty_display_size = 4.0
    col_convoy_wrap.objects.link(spmt_master)
    spmt_master.parent = pad_root
    spmt_master.matrix_parent_inverse = Matrix.Identity(4)
    spmt_master.location = (PICKUP_XY.x, SPMT_Y_START, 0.0)
    spmt_master.rotation_euler = (0.0, 0.0, 0.0)

    # SPMT_U01_Booster_2x12 tiene el centro del stand BTS en local X=+2.465, Y=0.0.
    # Lo rotamos -90 deg en Z para que los 2 trenes de 12 ejes circulen paralelos al eje Y_pad
    # y desplazamos (0, +2.465, 0) para que el centro del Booster quede exactamente en (0, 0) de spmt_master!
    spmt_root.parent = spmt_master
    spmt_root.matrix_parent_inverse = Matrix.Identity(4)
    spmt_root.location = (0.0, 2.465, 0.0)
    spmt_root.rotation_euler = (0.0, 0.0, -math.pi * 0.5)

    # Ajustar la rotacion Z de bts_anchor para que en P_pickup la orientacion de las aletas/pines
    # coincida EXACTAMENTE con Anchor_Chopsticks_Booster (rot_z = +102 deg en pad_root!)
    # Como spmt_root tiene -90 deg, bts_anchor necesita +90 + 102 = +192 deg en local de bts_root!
    bts_anchor.location = (0.0, 0.0, Z_ROOT_SPMT)
    bts_anchor.rotation_euler = (0.0, 0.0, math.radians(90.0 + SWING_PICKUP_DEG))

    # Desemparentar Booster_V3_Root al mundo (parent=None) para usar 3 constraints CHILD_OF puros
    # sin doble traslacion de pad_root (salto verificado = 0.000000 m!)
    for c in list(booster_root.constraints):
        booster_root.constraints.remove(c)
    booster_root.parent = None
    booster_root.matrix_parent_inverse = Matrix.Identity(4)
    booster_root.location = (0.0, 0.0, 0.0)
    booster_root.rotation_euler = (0.0, 0.0, 0.0)
    booster_root.scale = (1.0, 1.0, 1.0)

    c_spmt = booster_root.constraints.new(type="CHILD_OF")
    c_spmt.name = "CO_SPMT_Stand"
    c_spmt.target = bts_anchor
    c_spmt.inverse_matrix = Matrix.Identity(4)
    c_spmt.influence = 1.0

    c_chop = booster_root.constraints.new(type="CHILD_OF")
    c_chop.name = "CO_Chopsticks_Lift"
    c_chop.target = chop_refs["anchor_chop"]
    c_chop.inverse_matrix = Matrix.Identity(4)
    c_chop.influence = 0.0

    c_olm = booster_root.constraints.new(type="CHILD_OF")
    c_olm.name = "CO_OLM_Seat"
    c_olm.target = chop_refs["anchor_olm"]
    c_olm.inverse_matrix = Matrix.Identity(4)
    c_olm.influence = 0.0

    bpy.context.view_layer.update()
    print("[CONVOY APPEND OK] SPMT 2x12 + BTS_V3_Pro + Booster V3 (33 Raptor 3) montados en LC-39A")
    return {
        "spmt_master": spmt_master,
        "bts_anchor": bts_anchor,
        "booster_root": booster_root,
        "c_spmt": c_spmt,
        "c_chop": c_chop,
        "c_olm": c_olm,
    }


# ==============================================================================
# 6. ANIMACION COMPLETA DE 20 s (600 FRAMES @ 30 FPS)
# ==============================================================================
def build_lc39a_stacking_animation(chop_refs, conv_refs):
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.render.fps_base = 1.0
    scene.frame_start = FRAME_START
    scene.frame_end = FRAME_END

    carriage = chop_refs["carriage"]
    swing_piv = chop_refs["swing_piv"]
    arm_L = chop_refs["arm_L"]
    arm_R = chop_refs["arm_R"]
    spmt = conv_refs["spmt_master"]
    booster = conv_refs["booster_root"]
    c_spmt = conv_refs["c_spmt"]
    c_chop = conv_refs["c_chop"]
    c_olm = conv_refs["c_olm"]

    # --- A) CONVOY SPMT + STAND VERTICAL: LLEGADA (f.1..165) Y RETIRADA VACIO (f.295..430) ---
    for fr, yp in (
        (1,   SPMT_Y_START),
        (165, PICKUP_XY.y),
        (295, PICKUP_XY.y),
        (430, SPMT_Y_RETREAT),
        (600, SPMT_Y_RETREAT),
    ):
        spmt.location = (PICKUP_XY.x, yp, 0.0)
        spmt.keyframe_insert(data_path="location", index=1, frame=fr)
    set_bezier_smooth(spmt)

    # --- B) ALTURA DEL CARRO `Pad2_Carriage` ---
    z_car_wait   = carriage_local_z_for_root_z(Z_ROOT_SPMT - 2.80)  # Riel en 65.0 m (2.8 m bajo pines)
    z_car_pickup = carriage_local_z_for_root_z(Z_ROOT_SPMT)         # Riel en 67.80 m (contacto pines!)
    z_car_lift   = carriage_local_z_for_root_z(Z_ROOT_LIFT)         # Riel en 86.30 m (+4.4 m toberas sobre OLM)
    z_car_olm    = carriage_local_z_for_root_z(Z_ROOT_OLM)          # Riel en 79.75 m (asiento en OLM!)
    z_car_rel    = carriage_local_z_for_root_z(Z_ROOT_OLM - 2.50)   # Riel baja 2.5 m al soltar

    for fr, zc in (
        (1,   z_car_wait),
        (206, z_car_wait),
        (238, z_car_pickup),
        (242, z_car_pickup),
        (325, z_car_lift),
        (450, z_car_lift),
        (545, z_car_olm),
        (548, z_car_olm),
        (595, z_car_rel),
        (600, z_car_rel),
    ):
        carriage.location = (0.0, 0.0, zc)
        carriage.keyframe_insert(data_path="location", index=2, frame=fr)
    set_bezier_smooth(carriage)

    # --- C) GIRO AEREO ACOPLADO DE LOS CHOPSTICKS (`+102° -> 0°`, f.320..452) ---
    for fr, deg in (
        (1,   SWING_PICKUP_DEG),
        (320, SWING_PICKUP_DEG),
        (452, 0.0),
        (600, 0.0),
    ):
        swing_piv.rotation_euler = (0.0, 0.0, math.radians(deg))
        swing_piv.keyframe_insert(data_path="rotation_euler", index=2, frame=fr)
    set_bezier_smooth(swing_piv)

    # --- D) APERTURA Y CIERRE DE BRAZOS CHOPSTICKS (L & R) ---
    for fr, dL, dR in (
        (1,   DELTA_L_OPEN,  DELTA_R_OPEN),
        (166, DELTA_L_OPEN,  DELTA_R_OPEN),
        (210, DELTA_L_CLAMP, DELTA_R_CLAMP),
        (548, DELTA_L_CLAMP, DELTA_R_CLAMP),
        (595, DELTA_L_OPEN,  DELTA_R_OPEN),
        (600, DELTA_L_OPEN,  DELTA_R_OPEN),
    ):
        arm_L.rotation_euler = (0.0, 0.0, math.radians(dL))
        arm_R.rotation_euler = (0.0, 0.0, math.radians(dR))
        arm_L.keyframe_insert(data_path="rotation_euler", index=2, frame=fr)
        arm_R.keyframe_insert(data_path="rotation_euler", index=2, frame=fr)
    set_bezier_smooth(arm_L)
    set_bezier_smooth(arm_R)

    # --- E) DOBLE TRANSFERENCIA INSTANTANEA `CHILD_OF` (SPMT -> CHOPSTICKS -> OLM) ---
    # Handoff 1 en f.238 -> f.239 (SPMT -> Chopsticks, ambos quietos en contacto exacto)
    # Handoff 2 en f.545 -> f.546 (Chopsticks -> OLM, ambos quietos asentados en OLM)
    for fr, i_s, i_c, i_o in (
        (1,   1.0, 0.0, 0.0),
        (238, 1.0, 0.0, 0.0),
        (239, 0.0, 1.0, 0.0),
        (545, 0.0, 1.0, 0.0),
        (546, 0.0, 0.0, 1.0),
        (600, 0.0, 0.0, 1.0),
    ):
        c_spmt.influence = i_s
        c_chop.influence = i_c
        c_olm.influence  = i_o
        c_spmt.keyframe_insert(data_path="influence", frame=fr)
        c_chop.keyframe_insert(data_path="influence", frame=fr)
        c_olm.keyframe_insert(data_path="influence", frame=fr)
    set_constant_interp(booster, "constraints")


# ==============================================================================
# 7. AUDITORIA DETERMINISTA (SALTOS HANDOFF, HOLGURA OLM, ASIENTO EXACTO)
# ==============================================================================
def verify_lc39a_stacking(pad_root, chop_refs, conv_refs):
    scene = bpy.context.scene
    booster = conv_refs["booster_root"]
    spmt = conv_refs["spmt_master"]
    carriage = chop_refs["carriage"]
    swing_piv = chop_refs["swing_piv"]
    inv_pad = pad_root.matrix_world.inverted()

    print("\n" + "=" * 94)
    print("VERIFICACION DETERMINISTA LC-39A FLORIDA (LLEGADA SPMT + CHOPSTICKS + ASIENTO EN OLM)")
    print("=" * 94)

    check_frames = [1, 90, 165, 210, 238, 239, 280, 325, 390, 452, 510, 545, 546, 600]
    pos_prev = {}
    h1_jump = 0.0
    h2_jump = 0.0
    min_olm_clr = 999.0

    for fr in check_frames:
        scene.frame_set(fr)
        bpy.context.view_layer.update()
        deps = bpy.context.evaluated_depsgraph_get()
        be = booster.evaluated_get(deps)
        se = spmt.evaluated_get(deps)
        ce = carriage.evaluated_get(deps)
        we = swing_piv.evaluated_get(deps)

        p_w = be.matrix_world.translation.copy()
        p_pad = inv_pad @ p_w
        pos_prev[fr] = p_w

        # Toberas Raptor 3 estan en Z = p_pad.z (2.40 m en stand, 20.90 m en giro, 14.35 m en OLM)
        olm_top_z = 16.50
        clr_olm = p_pad.z - olm_top_z
        if 325 <= fr <= 452:
            min_olm_clr = min(min_olm_clr, clr_olm)

        extra = ""
        if fr == 239:
            h1_jump = (pos_prev[239] - pos_prev[238]).length
            extra = f" | H1_JUMP={h1_jump:.6f}m"
        elif fr == 546:
            h2_jump = (pos_prev[546] - pos_prev[545]).length
            extra = f" | H2_JUMP={h2_jump:.6f}m"

        sw_deg = math.degrees(we.rotation_euler.z)
        print(
            f"f={fr:3d} (t={(fr-1)/FPS:4.1f}s) | SPMT_Y={se.location.y:+5.1f}m | "
            f"CarZ={CHOPSTICKS_ROOT_Z + ce.location.z:5.1f}m Sw={sw_deg:+5.1f}° | "
            f"BoosterPad=({p_pad.x:+5.2f},{p_pad.y:+5.2f},{p_pad.z:+5.2f}) | "
            f"NozzleVsOLM={clr_olm:+5.2f}m{extra}"
        )

    # Error radial y vertical final en la OLM (f = 600)
    scene.frame_set(600)
    bpy.context.view_layer.update()
    p_end = inv_pad @ booster.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.translation
    olm_rad_err = math.hypot(p_end.x - OLM_XY.x, p_end.y - OLM_XY.y)
    olm_z_err = abs(p_end.z - Z_ROOT_OLM)

    print(
        f"[CHECK] H1_JUMP={h1_jump:.6f}m (<0.001) | H2_JUMP={h2_jump:.6f}m (<0.001) | "
        f"MinNozzleOverOLM=+{min_olm_clr:.2f}m (>+3.5m) | OLM_Err_XY={olm_rad_err:.5f}m Z={olm_z_err:.5f}m"
    )
    assert h1_jump < 0.001, f"Handoff 1 jump too high: {h1_jump}"
    assert h2_jump < 0.001, f"Handoff 2 jump too high: {h2_jump}"
    assert min_olm_clr > 3.5, f"Nozzle clearance over OLM too low: {min_olm_clr}"
    assert olm_rad_err < 0.005 and olm_z_err < 0.005, f"OLM seat error: xy={olm_rad_err}, z={olm_z_err}"
    print("Estado global LC-39A Stacking Florida: 100% VERIFICADO")
    print("=" * 94 + "\n")


# ==============================================================================
# 8. SECUENCIA CINEMATOGRAFICA DE 5 PLANOS (`timeline_markers`) + 3 DETALLES
# ==============================================================================
def create_cam(col, name, lens, parent=None, clip_start=0.3, clip_end=25000.0):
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
    e.empty_display_size = 2.5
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


def build_cameras_5shots(pad_root):
    scene = bpy.context.scene
    col_cin = ensure_collection("00_CINEMA_CAMERAS_5SHOTS")
    col_sta = ensure_collection("00_STATIC_INSPECTION_CAMERAS")

    # Todos los planos emparentados a pad_root (coordenadas limpias de la plataforma Starship LC-39A)
    # --------------------------------------------------------------------------
    # PLANO 1 (f.1-150, 0-5s): Dron Aereo LC-39A — Llegada del SPMT + Booster Vertical (cuerpo completo!)
    # --------------------------------------------------------------------------
    cam1 = create_cam(col_cin, "Cinema_Shot01_LC39A_SPMT_Arrival", lens=20.0, parent=pad_root)
    tgt1 = make_target(col_cin, "Cinema_Tgt01", parent=pad_root)
    bind_track_to(cam1, tgt1)
    keyframe_vec(cam1, "location", 1,   (112.0, 142.0, 56.0))
    keyframe_vec(cam1, "location", 75,  ( 96.0, 110.0, 46.0))
    keyframe_vec(cam1, "location", 150, ( 84.0,  86.0, 38.0))
    keyframe_vec(tgt1, "location", 1,   ( 12.0,  62.0, 40.0))
    keyframe_vec(tgt1, "location", 75,  ( 12.0,  46.0, 42.0))
    keyframe_vec(tgt1, "location", 150, ( 10.0,  32.0, 44.0))
    set_bezier_smooth(cam1); set_bezier_smooth(tgt1)

    # --------------------------------------------------------------------------
    # PLANO 2 (f.151-255, 5-8.5s): Altura 68m — Cierre de Chopsticks sobre Pines de Captura
    # --------------------------------------------------------------------------
    cam2 = create_cam(col_cin, "Cinema_Shot02_Chopsticks_Grab_High", lens=30.0, parent=pad_root)
    tgt2 = make_target(col_cin, "Cinema_Tgt02", parent=pad_root)
    bind_track_to(cam2, tgt2)
    keyframe_vec(cam2, "location", 151, (38.0, 66.0, 74.0))
    keyframe_vec(cam2, "location", 210, (34.0, 60.0, 75.5))
    keyframe_vec(cam2, "location", 255, (32.0, 58.0, 78.0))
    keyframe_vec(tgt2, "location", 151, (8.9,  31.3, 66.5))
    keyframe_vec(tgt2, "location", 210, (8.9,  31.3, 68.0))
    keyframe_vec(tgt2, "location", 255, (8.9,  31.3, 71.5))
    set_bezier_smooth(cam2); set_bezier_smooth(tgt2)

    # --------------------------------------------------------------------------
    # PLANO 3 (f.256-360, 8.5-12s): Contrapicado Base — 33 Raptor 3 Despegando del Stand Vertical
    # --------------------------------------------------------------------------
    cam3 = create_cam(col_cin, "Cinema_Shot03_Raptors_Liftoff_Stand", lens=24.0, parent=pad_root)
    tgt3 = make_target(col_cin, "Cinema_Tgt03", parent=pad_root)
    bind_track_to(cam3, tgt3)
    keyframe_vec(cam3, "location", 256, (28.0, 56.0,  8.5))
    keyframe_vec(cam3, "location", 310, (34.0, 52.0, 11.5))
    keyframe_vec(cam3, "location", 360, (44.0, 48.0, 16.0))
    keyframe_vec(tgt3, "location", 256, (8.9,  31.3, 14.0))
    keyframe_vec(tgt3, "location", 310, (8.9,  31.3, 21.0))
    keyframe_vec(tgt3, "location", 360, (14.5, 29.0, 26.0))
    set_bezier_smooth(cam3); set_bezier_smooth(tgt3)

    # --------------------------------------------------------------------------
    # PLANO 4 (f.361-495, 12-16.5s): Dron Lateral 3/4 — Giro Aereo (+102° -> 0°) y Descenso OLM (completo!)
    # --------------------------------------------------------------------------
    cam4 = create_cam(col_cin, "Cinema_Shot04_Aerial_Swing_To_OLM", lens=20.0, parent=pad_root)
    tgt4 = make_target(col_cin, "Cinema_Tgt04", parent=pad_root)
    bind_track_to(cam4, tgt4)
    keyframe_vec(cam4, "location", 361, (124.0,  74.0, 72.0))
    keyframe_vec(cam4, "location", 430, (118.0,  36.0, 62.0))
    keyframe_vec(cam4, "location", 495, (108.0,  12.0, 50.0))
    keyframe_vec(tgt4, "location", 361, ( 18.0,  22.0, 52.0))
    keyframe_vec(tgt4, "location", 430, ( 28.0,   6.0, 52.0))
    keyframe_vec(tgt4, "location", 495, ( 31.5,   0.0, 44.0))
    set_bezier_smooth(cam4); set_bezier_smooth(tgt4)

    # --------------------------------------------------------------------------
    # PLANO 5 (f.496-600, 16.5-20s): Asentado en la OLM, Apertura Chopsticks y Hero LC-39A
    # --------------------------------------------------------------------------
    cam5 = create_cam(col_cin, "Cinema_Shot05_OLM_Seat_And_Hero", lens=24.0, parent=pad_root)
    tgt5 = make_target(col_cin, "Cinema_Tgt05", parent=pad_root)
    bind_track_to(cam5, tgt5)
    keyframe_vec(cam5, "location", 496, (68.0, -34.0, 26.0))
    keyframe_vec(cam5, "location", 548, (78.0, -48.0, 34.0))
    keyframe_vec(cam5, "location", 600, (124.0, -96.0, 74.0))
    keyframe_vec(tgt5, "location", 496, (31.5,   0.0, 24.0))
    keyframe_vec(tgt5, "location", 548, (31.5,   0.0, 34.0))
    keyframe_vec(tgt5, "location", 600, (22.0,   0.0, 52.0))
    set_bezier_smooth(cam5); set_bezier_smooth(tgt5)

    scene.timeline_markers.clear()
    markers = [
        ("Shot01_LC39A_SPMT_Arrival",    1,   cam1),
        ("Shot02_Chopsticks_Grab_High",  151, cam2),
        ("Shot03_Raptors_Liftoff_Stand", 256, cam3),
        ("Shot04_Aerial_Swing_To_OLM",   361, cam4),
        ("Shot05_OLM_Seat_And_Hero",     496, cam5),
    ]
    for mn, mf, mc in markers:
        mk = scene.timeline_markers.new(name=mn, frame=mf)
        mk.camera = mc

    scene.camera = cam1

    def aimed_static(name, loc_l, tgt_l, lens):
        c = create_cam(col_sta, name, lens=lens, parent=pad_root)
        c.location = Vector(loc_l)
        c.rotation_euler = (Vector(tgt_l) - Vector(loc_l)).to_track_quat("-Z", "Y").to_euler()
        return c

    static_cams = {
        "lc39a_overview": aimed_static(
            "Cam_LC39A_Static_01_Overview_BothPads",
            (185.0, -165.0, 128.0), (-20.0, 10.0, 34.0), 24.0
        ),
        "chopsticks_pin_detail": aimed_static(
            "Cam_LC39A_Static_02_Chopsticks_Pin_Contact",
            (22.0, 62.0, 77.0), (8.9, 31.3, 67.5), 28.0
        ),
        "olm_raptor_seat": aimed_static(
            "Cam_LC39A_Static_03_OLM_Raptor_Seat",
            (54.0, -24.0, 21.0), (31.5, 0.0, 16.5), 36.0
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
# 9. CAPTURAS RAPIDAS EEVEE (21 CAPTURAS 1/SEG + HOJA 7x3 + 3 DETALLES)
# ==============================================================================
def build_contact_sheet_7x3(image_paths, out_path):
    if not image_paths:
        return
    cols, rows = 7, 3
    imgs = []
    w0, h0 = None, None
    for p in image_paths[:cols * rows]:
        im = bpy.data.images.load(p, check_existing=False)
        w, h = im.size[0], im.size[1]
        arr = np.array(im.pixels[:], dtype=np.float32).reshape((h, w, 4))
        bpy.data.images.remove(im)
        arr_small = arr[::2, ::2, :]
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

    out_img = bpy.data.images.new("LC39A_Contact_Sheet_7x3", width=W, height=H, alpha=False)
    out_img.pixels.foreach_set(canvas.ravel())
    out_img.filepath_raw = out_path
    out_img.file_format = "PNG"
    out_img.save()
    bpy.data.images.remove(out_img)
    print(f"[CONTACT SHEET OK] {out_path} ({W}x{H})")


def configure_fast_eevee(scene):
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
    scene.view_settings.exposure = -0.15


def capture_review_shots(markers, static_cams):
    os.makedirs(OUT_CAPTURES_DIR, exist_ok=True)
    scene = bpy.context.scene
    configure_fast_eevee(scene)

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

    # 2) Hoja de contacto 7x3
    cs_path = os.path.join(OUT_CAPTURES_DIR, "contact_sheet_lc39a_20s_7x3.png")
    build_contact_sheet_7x3(sec_paths, cs_path)

    # 3) 3 vistas estaticas de auditoria (desvinculando temporalmente mk.camera)
    saved_mk = [(mk, mk.camera) for mk in scene.timeline_markers]
    for mk, _ in saved_mk:
        mk.camera = None

    detail_specs = [
        ("lc39a_overview",        600, "detalle_01_lc39a_panoramica_final.png"),
        ("chopsticks_pin_detail", 238, "detalle_02_contacto_chopsticks_pines.png"),
        ("olm_raptor_seat",       546, "detalle_03_asiento_raptors_en_olm.png"),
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

    scene.frame_set(1)
    scene.camera = markers[0][2]
    bpy.context.view_layer.update()


# ==============================================================================
# 10. EJECUCION PRINCIPAL
# ==============================================================================
def main():
    assert os.path.exists(LC39A_SRC), f"No existe {LC39A_SRC}"
    assert os.path.exists(SPMT_BOOSTER_SRC), f"No existe {SPMT_BOOSTER_SRC}"

    bpy.ops.wm.open_mainfile(filepath=LC39A_SRC)
    scene = bpy.context.scene
    scene.name = "LC39A_Florida_Booster_Stacking"

    pad_root = bpy.data.objects["pad2_complex_assembly_Root"]
    build_lc39a_spmt_approach_pad(pad_root)
    chop_refs = upgrade_chopsticks_rig_for_stacking(pad_root)
    conv_refs = append_vertical_spmt_and_booster(pad_root, chop_refs)
    build_lc39a_stacking_animation(chop_refs, conv_refs)
    verify_lc39a_stacking(pad_root, chop_refs, conv_refs)
    markers, static_cams = build_cameras_5shots(pad_root)

    configure_fast_eevee(scene)
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080

    os.makedirs(os.path.dirname(OUT_BLEND), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    print(f"[SAVED BLEND] {OUT_BLEND}", flush=True)

    capture_review_shots(markers, static_cams)
    print("[DONE] Simulacion LC-39A Florida (SPMT + Chopsticks + OLM Stacking) completada.", flush=True)


if __name__ == "__main__":
    main()
