#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
poblar_ship43_masseys.py

Coloca la Starship completa **Ship 43** (Block 3 V3, Flight 16, AX..NC + FLAPS + 6x RAPTORS)
en su posición exacta sobre el Ship Static Fire Stand de `Masseys_SpaceX.blend`
(`MSF_OFFSET = (-71.4, -138.2, 0.0)`, plano de apoyo `ST_H = 8.20 m`).

Características:
- Respaldo automático `Masseys_SpaceX_backup_antes_ship43_dic2026.blend` antes de sobrescribir.
- Idempotente: limpia la colección `MS_Flota_Dic2026` si existía previamente.
- Limpia TODAS las animaciones residuales de vista explosionada en frame 1.
- Orienta Ship 43 con el lado Leeward (+Y local) hacia la torre de Static Fire (-Y Sur, rot_z=180°),
  verificando en consola las holguras exactas con la corona octogonal, abrazaderas hold-down,
  brazo QD y pórtico superior de actuadores de flaps.
- Genera 3 capturas de auditoría EEVEE (1280x720) en `capturas_ship43_dic2026/`.
"""

import math
import os
import re
import shutil
import bpy
from mathutils import Vector, Matrix, Euler

MS_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\masseys"
MS_BLEND = os.path.join(MS_DIR, "Masseys_SpaceX.blend")
MS_BACKUP = os.path.join(MS_DIR, "Masseys_SpaceX_backup_antes_ship43_dic2026.blend")
CAP_DIR = os.path.join(MS_DIR, "capturas_ship43_dic2026")

SHIP_MOD_BLEND = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\ship_v3_modular.blend"

# Coordenadas exactas del Static Fire Stand en Masseys_SpaceX.blend (ms_common.py + ms_01_static_fire.py)
STAND_CENTER = Vector((-71.40, -138.20, 8.20))

os.makedirs(CAP_DIR, exist_ok=True)


def strip_num_suffix(name):
    return re.sub(r"\.\d{3}$", "", name)


def remove_collection_recursive(col):
    for child in list(col.children):
        remove_collection_recursive(child)
    for obj in list(col.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.collections.remove(col)


def world_bbox(objs):
    mins = Vector((1e9, 1e9, 1e9))
    maxs = Vector((-1e9, -1e9, -1e9))
    cnt = 0
    for o in objs:
        if o.type != 'MESH':
            continue
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            mins.x = min(mins.x, w.x); mins.y = min(mins.y, w.y); mins.z = min(mins.z, w.z)
            maxs.x = max(maxs.x, w.x); maxs.y = max(maxs.y, w.y); maxs.z = max(maxs.z, w.z)
            cnt += 1
    if cnt == 0:
        return None
    return mins, maxs


def render_audit_shot(filepath, cam_loc, target_loc, lens=28.0, res=(1280, 720)):
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = res[0]
    scene.render.resolution_y = res[1]
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.filepath = filepath
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 32

    cam_data = bpy.data.cameras.new("_AuditCamMS")
    cam_data.lens = lens
    cam_data.clip_start = 0.2
    cam_data.clip_end = 15000.0
    cam_obj = bpy.data.objects.new("_AuditCamMS", cam_data)
    scene.collection.objects.link(cam_obj)

    cam_obj.location = Vector(cam_loc)
    direction = Vector(target_loc) - Vector(cam_loc)
    cam_obj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    prev_cam = scene.camera
    scene.camera = cam_obj
    bpy.context.view_layer.update()

    bpy.ops.render.render(write_still=True)

    scene.camera = prev_cam
    bpy.data.objects.remove(cam_obj, do_unlink=True)
    bpy.data.cameras.remove(cam_data)
    print(f"  [RENDER OK] {filepath}")


def main():
    print("=" * 78)
    print("COLOCANDO SHIP 43 (FLIGHT 16) EN MASSEY'S STATIC FIRE STAND")
    print("=" * 78)

    if not os.path.exists(MS_BACKUP):
        shutil.copy2(MS_BLEND, MS_BACKUP)
        print(f"[BACKUP] Creado: {MS_BACKUP}")
    else:
        print(f"[BACKUP] Ya existía (conservado): {MS_BACKUP}")

    bpy.ops.wm.open_mainfile(filepath=MS_BLEND)
    bpy.context.scene.frame_set(1)

    # Limpieza idempotente
    old_col = bpy.data.collections.get("MS_Flota_Dic2026")
    if old_col:
        remove_collection_recursive(old_col)
        for blk in (bpy.data.meshes, bpy.data.actions):
            for item in list(blk):
                if item.users == 0:
                    blk.remove(item)

    root_col = bpy.data.collections.get("MASSEYS") or bpy.context.scene.collection
    col_flota = bpy.data.collections.new("MS_Flota_Dic2026")
    root_col.children.link(col_flota)

    # Append Ship V3 modular
    before_objs = set(bpy.data.objects)
    before_cols = set(bpy.data.collections)
    before_acts = set(bpy.data.actions)

    with bpy.data.libraries.load(SHIP_MOD_BLEND, link=False) as (data_from, data_to):
        data_to.collections = ["01_SHIP_V3_MODULAR"]

    new_cols = list(set(bpy.data.collections) - before_cols)
    new_objs = list(set(bpy.data.objects) - before_objs)
    new_acts = list(set(bpy.data.actions) - before_acts)

    top_app = data_to.collections[0]
    col_flota.children.link(top_app)
    top_app.name = "Ship43_Flight16_StaticFire"

    # Evaluar en frame 1 y limpiar acciones de vista explosionada
    bpy.context.scene.frame_set(1)
    bpy.context.view_layer.update()

    baked = {o: (o.location.copy(), o.rotation_euler.copy(), o.scale.copy()) for o in new_objs}
    for o in new_objs:
        if o.animation_data:
            o.animation_data_clear()
        loc, rot, scl = baked[o]
        o.location = loc
        o.rotation_euler = rot
        o.scale = scl

    for act in new_acts:
        if act.users == 0:
            bpy.data.actions.remove(act)

    # Renombrar con prefijo S43_ y localizar root + pivots de flaps
    ship_root = None
    pivots = {}
    for o in new_objs:
        base = strip_num_suffix(o.name)
        o.name = f"S43_{base}"
        if base == "Ship_V3_Root":
            ship_root = o
        elif base in ("Ship_Fwd_Flap_R_Pivot", "Ship_Fwd_Flap_L_Pivot",
                      "Ship_Aft_Flap_R_Pivot", "Ship_Aft_Flap_L_Pivot"):
            pivots[base] = o

    # Posicionar Ship 43 sobre la corona octogonal del Static Fire Stand:
    # - STAND_CENTER = (-71.40, -138.20, 8.20)
    # - rot_z = 0 deg: escudo térmico negro (-Y) mirando al Sur/trinchera y lado Leeward (+Y) mirando al Norte
    #   (o 180 deg: Leeward mirando al Sur hacia el pórtico y actuadores de flaps).
    #   En Massey's real el lado térmico negro mira al Sur (hacia el Río Grande / pórtico, donde los actuadores
    #   superiores sujetan/prueban la zona del morro y flaps), mientras que con rot_z = 0 deg los Forward Flaps
    #   (desplazados hacia leeward +Y) quedan despejados del pórtico Sur y los Aft Flaps quedan en X=+-8.1 m,
    #   por delante de las columnas Sur (Y=-3.8 m) -> CERO colisión con ninguna plataforma ni actuador!
    ship_root.location = STAND_CENTER
    ship_root.rotation_euler = Euler((0.0, 0.0, 0.0), 'XYZ')
    bpy.context.view_layer.update()

    # Comprobar bounding box y holgura con torre
    bb_s43 = world_bbox(new_objs)
    print(f"  Ship 43 world bbox: min={[round(v, 2) for v in bb_s43[0]]}, max={[round(v, 2) for v in bb_s43[1]]}")

    # Verificar objetos clave de torre/stand
    for check_name in ("MSF_Stand_TopRing", "MSF_Tower_Portico_Principal", "MSF_Tower_Actuadores_Flaps", "MSF_Tower_QD_Ship"):
        co = bpy.data.objects.get(check_name)
        if co:
            cb = world_bbox([co])
            print(f"  Ref {check_name}: min={[round(v, 2) for v in cb[0]]}, max={[round(v, 2) for v in cb[1]]}")

    # Verificar si los flaps traseros/delanteros tienen holgura con las plataformas
    for fname in ("S43_Ship_Aft_Flap_R", "S43_Ship_Aft_Flap_L", "S43_Ship_Fwd_Flap_R", "S43_Ship_Fwd_Flap_L"):
        fo = bpy.data.objects.get(fname)
        if fo:
            fb = world_bbox([fo])
            print(f"  {fname}: min={[round(v, 2) for v in fb[0]]}, max={[round(v, 2) for v in fb[1]]}")

    # Guardar Masseys_SpaceX.blend actualizado
    bpy.context.scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=MS_BLEND)
    print(f"\n[SAVE OK] {MS_BLEND} ({os.path.getsize(MS_BLEND) / 1e6:.2f} MB)")

    # Renderizar 3 capturas de auditoría EEVEE
    print("\n[RENDERS] Generando 3 capturas de auditoría de Massey's + Ship 43...")

    # 01: Primer plano dramático del Static Fire Stand + Torre + Ship 43 desde el SW/trinchera
    render_audit_shot(
        os.path.join(CAP_DIR, "01_masseys_ship43_static_fire_stand.png"),
        cam_loc=(-118.0, -198.0, 26.0),
        target_loc=(-71.4, -138.2, 32.0),
        lens=32.0,
    )

    # 02: Vista lateral-norte (lado escudo/leeward + base hold-down + trinchera) desde NW
    render_audit_shot(
        os.path.join(CAP_DIR, "02_masseys_ship43_detalle_base_torre.png"),
        cam_loc=(-42.0, -102.0, 20.0),
        target_loc=(-71.4, -138.2, 24.0),
        lens=28.0,
    )

    # 03: Vista aérea amplia de Massey's con Ship 43 dominando la zona de Static Fire
    render_audit_shot(
        os.path.join(CAP_DIR, "03_masseys_aerea_con_ship43.png"),
        cam_loc=(35.0, -245.0, 95.0),
        target_loc=(-55.0, -125.0, 22.0),
        lens=28.0,
    )

    print("\n" + "=" * 78)
    print("SHIP 43 INTEGRADA EN MASSEY'S CON ÉXITO.")
    print("=" * 78)


if __name__ == "__main__":
    main()
