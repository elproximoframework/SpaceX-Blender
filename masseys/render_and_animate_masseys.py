#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Renderiza las 9 vistas de verificacion de Massey's Outpost (BLENDER_EEVEE, 1920x1080)
desde Masseys_SpaceX.blend y genera Masseys_SpaceX_animacion_10s.blend con una camara
orbital suave de 10 s (frames 1..300 @ 30 fps) recorriendo todo el complejo actualizado.

Uso:
  "C:/Program Files/Blender Foundation/Blender 5.1/blender.exe" --background --factory-startup --python-exit-code 1 --python render_and_animate_masseys.py
"""
import math
import os
import sys
import bpy
from mathutils import Vector

MS_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_BLEND = os.path.join(MS_DIR, "Masseys_SpaceX.blend")
ANIM_BLEND = os.path.join(MS_DIR, "Masseys_SpaceX_animacion_10s.blend")

RENDER_VIEWS = [
    ("MS_Cam_Masseys_General", "render_masseys_general.png"),
    ("MS_Cam_StaticFire_Aerea", "render_static_fire_aerea.png"),
    ("MS_Cam_StaticFire_Trinchera", "render_static_fire_trinchera.png"),
    ("MS_Cam_StaticFire_Torre", "render_static_fire_torre.png"),
    ("MS_Cam_TankFarm_Aerea", "render_tank_farm.png"),
    ("MS_Cam_CryoStands", "render_cryo_stands.png"),
    ("MS_Cam_SuperCrusher", "render_super_crusher.png"),
    ("MS_Cam_Expansion_Este", "render_expansion_este.png"),
    ("MS_Cam_Parcela_Triangular", "render_parcela_triangular.png"),
]


def catmull_rom(pts, u, alpha=0.5):
    """Centripetal Catmull-Rom spline over Vector list pts for u in [0, 1]."""
    n = len(pts)
    if n == 1:
        return pts[0].copy()
    u = max(0.0, min(1.0, u))
    seg_f = u * (n - 1)
    i = min(int(math.floor(seg_f)), n - 2)
    t_local = seg_f - i

    p0 = pts[max(0, i - 1)]
    p1 = pts[i]
    p2 = pts[i + 1]
    p3 = pts[min(n - 1, i + 2)]

    # Endpoint phantom extrapolation so tangents remain smooth at boundaries
    if i == 0:
        p0 = p1 + (p1 - p2)
    if i + 1 == n - 1:
        p3 = p2 + (p2 - p1)

    def tj(ti, pa, pb):
        d = max((pb - pa).length, 1e-4)
        return ti + (d ** alpha)

    t0 = 0.0
    t1 = tj(t0, p0, p1)
    t2 = tj(t1, p1, p2)
    t3 = tj(t2, p2, p3)
    t = t1 + t_local * (t2 - t1)

    def lerp_pt(pa, pb, ta, tb, tc):
        denom = max(tb - ta, 1e-6)
        return pa * ((tb - tc) / denom) + pb * ((tc - ta) / denom)

    a1 = lerp_pt(p0, p1, t0, t1, t)
    a2 = lerp_pt(p1, p2, t1, t2, t)
    a3 = lerp_pt(p2, p3, t2, t3, t)
    b1 = lerp_pt(a1, a2, t0, t2, t)
    b2 = lerp_pt(a2, a3, t1, t3, t)
    return lerp_pt(b1, b2, t1, t2, t)


def configure_render(scene):
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    for attr, val in (
        ("use_raytracing", True),
        ("use_shadows", True),
        ("taa_render_samples", 48),
        ("shadow_resolution_scale", 1.0),
    ):
        try:
            setattr(scene.eevee, attr, val)
        except Exception:
            pass


def render_all_views(scene):
    for cam_name, out_png in RENDER_VIEWS:
        cam_obj = bpy.data.objects.get(cam_name)
        if cam_obj is None or cam_obj.type != 'CAMERA':
            raise RuntimeError(f"Camara no encontrada en Masseys_SpaceX.blend: {cam_name}")
        scene.camera = cam_obj
        out_path = os.path.join(MS_DIR, out_png)
        scene.render.filepath = out_path
        print(f"[RENDER] {cam_name} -> {out_png}")
        bpy.ops.render.render(write_still=True)
        if not os.path.isfile(out_path):
            raise RuntimeError(f"Fallo al generar render: {out_path}")


def build_orbital_animation(scene):
    cam_coll = bpy.data.collections.get("MS_Camaras") or scene.collection

    # Limpia posibles restos previos de CAM_Anim_10s / TGT_Anim_10s
    for nm in ("CAM_Anim_10s", "TGT_Anim_10s"):
        ob = bpy.data.objects.get(nm)
        if ob:
            bpy.data.objects.remove(ob, do_unlink=True)

    tgt = bpy.data.objects.new("TGT_Anim_10s", None)
    tgt.empty_display_type = 'PLAIN_AXES'
    tgt.empty_display_size = 3.0
    cam_coll.objects.link(tgt)

    cam_data = bpy.data.cameras.new("CAM_Anim_10s")
    cam_data.lens = 26.0
    cam_data.clip_start = 0.2
    cam_data.clip_end = 6000.0
    cam = bpy.data.objects.new("CAM_Anim_10s", cam_data)
    cam_coll.objects.link(cam)

    tr = cam.constraints.new('TRACK_TO')
    tr.target = tgt
    tr.track_axis = 'TRACK_NEGATIVE_Z'
    tr.up_axis = 'UP_Y'

    # Trayectoria orbital suave de 10 s (frames 1..300 @ 30 fps) cubriendo:
    # 1) Static Fire -> 2) Parcela Triangular -> 3) Expansion Este ->
    # 4) Tank Farm & Cryo Stands -> 5) Supercrusher #2 + CC#1 (S43.1) -> 6) Panoramica NW->SE
    cam_waypoints = [
        Vector((-158.0, -215.0, 62.0)),   # 0.0 s: Aproximacion SW Static Fire
        Vector((-25.0, -238.0, 56.0)),    # 1.7 s: Trinchera Static Fire -> Parcela Triangular
        Vector((118.0, -222.0, 58.0)),    # 3.3 s: Parcela Triangular + borde resaca
        Vector((288.0, -172.0, 72.0)),    # 5.0 s: Expansion Este + zanja criogenica + maquinaria
        Vector((215.0, 68.0, 74.0)),      # 6.7 s: Vista Tank Farm + 32 pedestales + Cryo Stands
        Vector((98.0, 158.0, 52.0)),      # 8.3 s: Supercrusher #2 + CC#1 con S43.1 + losa GSE
        Vector((-78.0, 172.0, 112.0)),    # 10.0 s: Panoramica final de todo Massey's actualizado
    ]
    tgt_waypoints = [
        Vector((-68.0, -138.0, 7.0)),     # Static Fire Stand
        Vector((18.0, -132.0, 3.0)),      # Transicion SF -> Parcela Triangular
        Vector((74.0, -102.0, 2.0)),      # Parcela Triangular SE
        Vector((208.0, -68.0, 1.0)),      # Expansion Este + Zanja
        Vector((48.0, 10.0, 4.0)),        # Tank Farm + Cryo Stands
        Vector((56.0, 84.0, 6.0)),        # Supercrusher #2 + CC#1 (S43.1)
        Vector((26.0, -22.0, 4.0)),       # Centro general del complejo
    ]

    scene.frame_start = 1
    scene.frame_end = 300
    scene.render.fps = 30
    scene.camera = cam

    for f in range(1, 301):
        u = (f - 1) / 299.0
        # Ligero ease-in/out en los extremos manteniendo velocidad de crucero uniforme
        u_smooth = u * u * (3.0 - 2.0 * u) * 0.25 + u * 0.75
        cam.location = catmull_rom(cam_waypoints, u_smooth)
        tgt.location = catmull_rom(tgt_waypoints, u_smooth)
        cam.keyframe_insert(data_path="location", frame=f)
        tgt.keyframe_insert(data_path="location", frame=f)

    bpy.context.view_layer.update()
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=ANIM_BLEND)
    print(f"[ANIM] Guardado {ANIM_BLEND} (frames {scene.frame_start}..{scene.frame_end} @ {scene.render.fps} fps)")


def main():
    if not os.path.isfile(SRC_BLEND):
        raise FileNotFoundError(f"No existe {SRC_BLEND}")
    bpy.ops.wm.open_mainfile(filepath=SRC_BLEND)
    scene = bpy.context.scene
    configure_render(scene)
    render_all_views(scene)
    build_orbital_animation(scene)
    print("render_and_animate_masseys OK")


if __name__ == "__main__":
    main()
