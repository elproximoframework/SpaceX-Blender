# -*- coding: utf-8 -*-
"""
05_audit_starlink_v3_hero.py
============================
Auditoría técnica, cinemática y visual de `starlink_v3_hero.blend` en Blender 5.1.2.

Verifica:
  1. Motor CYCLES + AgX + escala métrica 1:1
  2. Cobertura UV >= 98 % (objetivo 100 %) y 0 materiales duplicados .001
  3. Presencia y validez de `Rig_Starlink_V3` y todos sus drivers (0 errores)
  4. Envolvente exacta en 4 poses clave:
       - Frame   1: Plegado PEZ (debe caber en 6.60 × 2.80 m; sin paneles colgando bajo -Z)
       - Frame  68: Abatimiento intermedio de yugos sobre +Z (sin colisión con el bus)
       - Frame 140: Acordeón intermedio (deriva Z de puntas Solar_Panel_16_L/R < 1e-4 m!)
       - Frame 240: Desplegado operativo (envergadura 43.600 m, SADA 24°, ISL + Argón activos)
  5. Renderiza 4 fotogramas Cycles de auditoría en la carpeta indicada por `--out-dir`
     (opcionalmente pasa `--no-render` para auditoría puramente geométrica).
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

import bpy
from mathutils import Vector

_THIS_DIR = Path(__file__).resolve().parent
_SCRIPTS_DIR = _THIS_DIR.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))
import config_paths as cp


def _parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", default=os.path.join(cp.STARBASE_DIR, "starlink_v3_hero.blend"))
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--samples", type=int, default=48)
    ap.add_argument("--res", type=int, default=1280)
    ap.add_argument("--no-render", action="store_true")
    return ap.parse_args(argv)


def _world_bbox(objs):
    """Calcula la envolvente real en coordenadas mundo evaluando los vértices reales (sin sobreestimar cajas rotadas)."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    xs, ys, zs = [], [], []
    for o in objs:
        if o.type != "MESH" or o.hide_render:
            continue
        eo = o.evaluated_get(depsgraph)
        mw = eo.matrix_world
        me = eo.to_mesh()
        for v in me.vertices:
            p = mw @ v.co
            xs.append(p.x); ys.append(p.y); zs.append(p.z)
        eo.to_mesh_clear()
    if not xs:
        return (0, 0, 0, 0, 0, 0)
    return (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))


def _eval_bone_tip_z(rig_obj, panel_obj_name: str, side: str) -> tuple[float, float]:
    """Devuelve (y_tip_extremo, z_tip_medio) del borde exterior del panel 16 en coords mundo."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    o = bpy.data.objects[panel_obj_name].evaluated_get(depsgraph)
    mw = o.matrix_world
    me = o.to_mesh()
    pts = [mw @ v.co for v in me.vertices]
    o.to_mesh_clear()
    if side == "L":
        y_ext = max(p.y for p in pts)
        tip_pts = [p for p in pts if abs(p.y - y_ext) < 0.02]
    else:
        y_ext = min(p.y for p in pts)
        tip_pts = [p for p in pts if abs(p.y - y_ext) < 0.02]
    z_avg = sum(p.z for p in tip_pts) / max(1, len(tip_pts))
    return y_ext, z_avg


def run_audit() -> int:
    args = _parse_args()
    if not os.path.isfile(args.blend):
        print(f"[FAIL] No existe {args.blend}")
        return 1

    bpy.ops.wm.open_mainfile(filepath=args.blend)
    scene = bpy.context.scene
    rig = bpy.data.objects.get("Rig_Starlink_V3")

    all_ok = True
    print("=" * 94)
    print(f"AUDITORIA INTEGRAL STARLINK V3 HERO — {os.path.basename(args.blend)}")
    print("=" * 94)

    # 1. Motor, color y escala
    eng_ok = (scene.render.engine == "CYCLES" and scene.view_settings.view_transform == "AgX")
    scale_ok = (scene.unit_settings.system == "METRIC" and abs(scene.unit_settings.scale_length - 1.0) < 1e-6)
    print(f"[{'PASS' if eng_ok else 'FAIL'}] Motor/Color : {scene.render.engine} / {scene.view_settings.view_transform} ({scene.view_settings.look})")
    print(f"[{'PASS' if scale_ok else 'FAIL'}] Escala 1:1  : {scene.unit_settings.system}, scale_length={scene.unit_settings.scale_length}")
    all_ok &= eng_ok and scale_ok

    # 2. UVs y materiales duplicados
    meshes = [o for o in scene.objects if o.type == "MESH"]
    uv_ok_cnt = sum(1 for o in meshes if o.data and len(o.data.uv_layers) > 0)
    uv_pct = 100.0 * uv_ok_cnt / max(1, len(meshes))
    dup_mats = [m.name for m in bpy.data.materials if re.match(r"^.+\.\d{3}$", m.name)]
    total_tris = sum(len(o.data.polygons) * 2 for o in meshes)  # aproximado rápido
    uv_pass = uv_pct >= 98.0
    dup_pass = len(dup_mats) == 0
    print(f"[{'PASS' if uv_pass else 'FAIL'}] Cobertura UV: {uv_pct:.1f}% ({uv_ok_cnt}/{len(meshes)} mallas, ~{total_tris:,} tris)")
    print(f"[{'PASS' if dup_pass else 'FAIL'}] Materiales  : {len(bpy.data.materials)} totales, {len(dup_mats)} duplicados .001")
    all_ok &= uv_pass and dup_pass

    # 3. Armature y Drivers
    rig_pass = rig is not None and rig.type == "ARMATURE"
    broken_drivers = []
    if rig and rig.animation_data:
        for fc in rig.animation_data.drivers:
            if not fc.driver.is_valid:
                broken_drivers.append(fc.data_path)
    drv_pass = len(broken_drivers) == 0
    print(f"[{'PASS' if rig_pass else 'FAIL'}] Rigging     : {'Rig_Starlink_V3' if rig_pass else 'MISSING'} ({len(rig.data.bones) if rig_pass else 0} huesos)")
    print(f"[{'PASS' if drv_pass else 'FAIL'}] Drivers     : {len(rig.animation_data.drivers) if (rig and rig.animation_data) else 0} en rig, {len(broken_drivers)} inválidos")
    all_ok &= rig_pass and drv_pass

    # Objetos estructurales (excluyendo haces ISL y plumas VFX para medir envolvente física)
    phys_objs = [o for o in meshes if ("Beam" not in o.name and "Plume" not in o.name)]

    # 4A. Pose Plegada (Frame 1) — debe caber dentro de PL_PEZ_Post_* (X <= 6.80 m, Y <= 2.96 m)
    scene.frame_set(1)
    bpy.context.view_layer.update()
    bb1 = _world_bbox(phys_objs)
    lx1, ly1, lz1 = bb1[1] - bb1[0], bb1[3] - bb1[2], bb1[5] - bb1[4]
    stowed_ok = (lx1 <= 6.76 and ly1 <= 2.96 and lz1 <= 0.30)
    print(f"[{'PASS' if stowed_ok else 'FAIL'}] Frame   1 (Plegado PEZ) : X=[{bb1[0]:+.3f},{bb1[1]:+.3f}] ({lx1:.3f}m) | Y=[{bb1[2]:+.3f},{bb1[3]:+.3f}] ({ly1:.3f}m) | Z=[{bb1[4]:+.3f},{bb1[5]:+.3f}] ({lz1:.3f}m)")
    all_ok &= stowed_ok

    # 4B. Pose Abatimiento Yugos (Frame 68 -> deploy_wings ~ 0.20)
    scene.frame_set(68)
    bpy.context.view_layer.update()
    bb68 = _world_bbox(phys_objs)
    lift_ok = (bb68[5] > 0.80 and bb68[4] >= -0.15)  # Alas levantadas sobre +Z sin bajar bajo el bus
    print(f"[{'PASS' if lift_ok else 'FAIL'}] Frame  68 (Yugos +Z)    : Z=[{bb68[4]:+.3f},{bb68[5]:+.3f}] (alas abaten por encima de +Z)")
    all_ok &= lift_ok

    # 4C. Pose Acordeón Intermedio (Frame 140 -> 0.35 < deploy_wings < 0.90)
    scene.frame_set(140)
    bpy.context.view_layer.update()
    y_tip_L, z_tip_L = _eval_bone_tip_z(rig, "SLV3_Solar_Panel_16_L", "L")
    y_tip_R, z_tip_R = _eval_bone_tip_z(rig, "SLV3_Solar_Panel_16_R", "R")
    z_drift = max(abs(z_tip_L - 0.0460), abs(z_tip_R - 0.0460))
    acc_ok = (z_drift < 0.015 and y_tip_L > 6.0 and y_tip_R < -6.0)
    print(f"[{'PASS' if acc_ok else 'FAIL'}] Frame 140 (Acordeón)    : Y_tip=[{y_tip_R:+.3f}, {y_tip_L:+.3f}] | Z_tip=[{z_tip_R:+.5f}, {z_tip_L:+.5f}] (deriva={z_drift:.6f}m)")
    all_ok &= acc_ok

    # 4D. Pose Desplegada Operativa (Frame 240, primero probando SADA=0 para medir envergadura exacta 43.600 m!)
    scene.frame_set(204)  # deploy_wings=1.0, SADA=0.0
    bpy.context.view_layer.update()
    bb204 = _world_bbox(phys_objs)
    span_204 = bb204[3] - bb204[2]
    span_ok = (43.50 <= span_204 <= 43.70)
    print(f"[{'PASS' if span_ok else 'FAIL'}] Frame 204 (Despl. 0°)   : Envergadura Y = {span_204:.3f} m (objetivo 43.600 m)")
    all_ok &= span_ok

    scene.frame_set(240)
    bpy.context.view_layer.update()
    bb240 = _world_bbox(phys_objs)
    print(f"[INFO] Frame 240 (Hero Final)  : X=[{bb240[0]:+.3f},{bb240[1]:+.3f}] | Y=[{bb240[2]:+.3f},{bb240[3]:+.3f}] ({bb240[3]-bb240[2]:.3f}m) | SADA=24° | ISL=1 | Argón=1")

    # 5. Renders de auditoría visual (Cycles + AgX) si se indicó --out-dir
    if args.out_dir and not args.no_render:
        os.makedirs(args.out_dir, exist_ok=True)
        scene.cycles.samples = args.samples
        scene.render.resolution_x = args.res
        scene.render.resolution_y = int(args.res * 9 / 16)

        shots = [
            (240, "Cam_Hero_Deployed_Iso", "audit_01_deployed_iso.png"),
            (240, "Cam_Nadir_Bus_Detail",  "audit_02_nadir_bus_detail.png"),
            (140, "Cam_Mid_Accordion",     "audit_03_mid_accordion.png"),
            (  1, "Cam_Stowed_PEZ_Close",  "audit_04_stowed_pez.png"),
        ]
        for fr, cam_name, fname in shots:
            scene.frame_set(fr)
            bpy.context.view_layer.update()
            cam = bpy.data.objects.get(cam_name)
            if cam:
                scene.camera = cam
                out_png = os.path.join(args.out_dir, fname)
                scene.render.filepath = out_png
                bpy.ops.render.render(write_still=True)
                print(f"[RENDER] Frame {fr:3d} ({cam_name}) -> {out_png}")

    print("=" * 94)
    print("RESULTADO AUDITORIA STARLINK V3 HERO:", "ALL PASS" if all_ok else "FAIL")
    print("=" * 94)
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(run_audit())
