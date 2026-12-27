#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_39_flatbed_coil_truck.py
==================================
Constructor paramétrico 100% original en Python/BMesh para Blender 5.1.2 (AgX):
  `MCH_39_flatbed_coil_truck` — Tractocamión Clase 8 con cabina sleeper y
  semirremolque plataforma (flatbed) portando 3 bobinas de acero inoxidable 304L
  (OD 1.85 m x W 1.83 m, ID 0.62 m) con cunas de madera/acero, cadenas y tensores.

Envolvente exacta: 19.50 m (X) x 2.58 m (Y) x 3.95 m (Z), base Z = 0.000 m,
origen (0, 0, 0). Rigging: Armature `Rig_MCH_39` con huesos:
  - CTRL_FifthWheel_ArticulateZ
  - CTRL_Tractor_Wheels (+ esclavos Tractor_Axle_Steer, Tractor_Axle_Drive2)
  - CTRL_Trailer_Wheels (+ esclavo Trailer_Axle_Rear)
  - CTRL_LandingGear_Z

Uso CLI:
  blender --background --factory-startup --python build_MCH_39_flatbed_coil_truck.py -- --profile BOTH
"""

from __future__ import annotations

import argparse
import math
import sys
sys.dont_write_bytecode = True
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import bmesh
import bpy
from mathutils import Matrix, Vector

_HERE = Path(__file__).resolve().parent
_SCRIPTS_DIR = _HERE.parent
for _p in (str(_HERE), str(_SCRIPTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import config_paths  # noqa: E402
import machinery_geo_utils as geo  # noqa: E402
import machinery_pbr_kit as pbr  # noqa: E402
import audit_machinery_asset as audit  # noqa: E402

_VALIDAR_DIR = str(
    Path(config_paths.PROJECT_ROOT)
    / ".agents"
    / "skills"
    / "starbase-3d-pipeline"
    / "scripts"
)
if _VALIDAR_DIR not in sys.path:
    sys.path.insert(0, _VALIDAR_DIR)
import validar_glb  # noqa: E402

ASSET_ID = "MCH_39_flatbed_coil_truck"
FAMILY = "W7"
ARMATURE_NAME = "Rig_MCH_39"


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    ap = argparse.ArgumentParser(description=f"Build {ASSET_ID} (Perfil B .blend / Perfil A .glb)")
    ap.add_argument(
        "--profile",
        choices=["CINEMA", "WEBGL", "BOTH"],
        default="BOTH",
        help="Perfil de salida (CINEMA=.blend, WEBGL=.glb, BOTH=ambos).",
    )
    ap.add_argument(
        "--render-sheet",
        action="store_true",
        help="Renderizar hoja de contacto QA de 4 vistas tras guardar el .blend.",
    )
    return ap.parse_args(list(argv))


def _bind_mesh_to_bone(
    obj: bpy.types.Object,
    arm_obj: bpy.types.Object,
    bone_name: str,
) -> None:
    obj.parent = arm_obj
    obj.parent_type = "OBJECT"
    obj.matrix_parent_inverse = Matrix.Identity(4)
    vg = obj.vertex_groups.get(bone_name) or obj.vertex_groups.new(name=bone_name)
    idx_list = [v.index for v in obj.data.vertices]
    if idx_list:
        vg.add(idx_list, 1.0, "REPLACE")
    mod = obj.modifiers.new(name="Armature", type="ARMATURE")
    mod.object = arm_obj
    mod.use_vertex_groups = True


def _add_copy_rot_y_constraint(
    arm_obj: bpy.types.Object,
    bone_name: str,
    target_bone: str,
    influence: float = 1.0,
) -> None:
    pb = arm_obj.pose.bones.get(bone_name)
    if pb is None:
        return
    con = pb.constraints.new(type="COPY_ROTATION")
    con.target = arm_obj
    con.subtarget = target_bone
    con.use_x = False
    con.use_y = True
    con.use_z = False
    con.owner_space = "LOCAL"
    con.target_space = "LOCAL"
    con.influence = float(influence)


def _build_material_slots(profile: str) -> Tuple[List[bpy.types.Material], Dict[str, int]]:
    lib = pbr.build_machinery_materials(profile=profile)
    lib["led_white"] = pbr.make_emissive_hmi_mat(
        "MCH_Mat_LED_White", variant="led_white", profile=profile
    )
    ordered_keys = [
        "spacex_white",     # 0
        "spacex_slate",     # 1
        "structural_steel", # 2
        "cast_iron",        # 3
        "galvanized",       # 4
        "chrome_rod",       # 5
        "steel_304l",       # 6
        "wood_cradle",      # 7
        "foam_dark",        # 8
        "wire_rope",        # 9
        "rubber_tire",      # 10
        "rubber_hose",      # 11
        "safety_red",       # 12
        "caution_yellow",   # 13
        "cab_glass",        # 14
        "led_amber",        # 15
        "led_red",          # 16
        "led_white",        # 17
        "brass",            # 18
        "hazard_stripes",   # 19
        "safety_sign",      # 20
        "wll_plate",        # 21
    ]
    mats = [lib[k] for k in ordered_keys]
    idx = {k: i for i, k in enumerate(ordered_keys)}
    return mats, idx


def _add_hollow_ring_y(
    bm: bmesh.types.BMesh,
    center: Tuple[float, float, float],
    outer_r: float,
    inner_r: float,
    width_y: float,
    segs: int,
    mat_idx: int,
    chamfer: float = 0.012,
) -> None:
    """Crea un anillo hueco cerrado y estanco con eje a lo largo de Y."""
    cx, cy, cz = center
    hy = width_y * 0.5
    c = min(chamfer, (outer_r - inner_r) * 0.25, hy * 0.25)
    # Perfil de 8 puntos en el plano radial (r, y_offset) en sentido antihorario
    prof = [
        (inner_r + c, -hy),
        (outer_r - c, -hy),
        (outer_r, -hy + c),
        (outer_r, hy - c),
        (outer_r - c, hy),
        (inner_r + c, hy),
        (inner_r, hy - c),
        (inner_r, -hy + c),
    ]
    n_p = len(prof)
    rings: List[List[bmesh.types.BMVert]] = []
    for k in range(segs):
        ang = (2.0 * math.pi * k) / segs
        ca, sa = math.cos(ang), math.sin(ang)
        ring_v = []
        for r_val, y_off in prof:
            vx = cx + r_val * ca
            vy = cy + y_off
            vz = cz + r_val * sa
            ring_v.append(bm.verts.new((vx, vy, vz)))
        rings.append(ring_v)

    for k in range(segs):
        k_next = (k + 1) % segs
        r0 = rings[k]
        r1 = rings[k_next]
        for j in range(n_p):
            j_next = (j + 1) % n_p
            f = bm.faces.new((r0[j], r0[j_next], r1[j_next], r1[j]))
            f.material_index = mat_idx


def _add_closed_torus_link(
    bm: bmesh.types.BMesh,
    center: Vector,
    dir_v: Vector,
    lat: Vector,
    norm: Vector,
    half_len: float,
    half_w: float,
    wire_r: float,
    mat_idx: int,
) -> None:
    """Crea un único eslabón cerrado y estanco (1 solo componente conectado) para cadenas."""
    # 8 puntos de trayectoria ovalada en el plano (dir_v, lat)
    path = [
        (-half_len, -half_w * 0.55),
        (-half_len * 0.55, -half_w),
        (half_len * 0.55, -half_w),
        (half_len, -half_w * 0.55),
        (half_len, half_w * 0.55),
        (half_len * 0.55, half_w),
        (-half_len * 0.55, half_w),
        (-half_len, half_w * 0.55),
    ]
    n_p = len(path)
    rings: List[List[bmesh.types.BMVert]] = []
    for i in range(n_p):
        p_prev = path[(i - 1) % n_p]
        p_curr = path[i]
        p_next = path[(i + 1) % n_p]
        t_vec = dir_v * (p_next[0] - p_prev[0]) + lat * (p_next[1] - p_prev[1])
        if t_vec.length < 1e-6:
            t_vec = dir_v
        t_vec.normalize()
        rad_out = t_vec.cross(norm).normalized()
        c_pt = center + dir_v * p_curr[0] + lat * p_curr[1]
        ring_v = []
        for s_ang in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5):
            v_pos = c_pt + (rad_out * math.cos(s_ang) + norm * math.sin(s_ang)) * wire_r
            ring_v.append(bm.verts.new(v_pos))
        rings.append(ring_v)

    for i in range(n_p):
        r0 = rings[i]
        r1 = rings[(i + 1) % n_p]
        for j in range(4):
            j1 = (j + 1) % 4
            f = bm.faces.new((r0[j], r0[j1], r1[j1], r1[j]))
            f.material_index = mat_idx


def _add_chain_link_segment(
    bm: bmesh.types.BMesh,
    p0: Vector,
    p1: Vector,
    link_radius: float,
    mat_idx: int,
    detailed: bool,
) -> None:
    """Genera cadena tensada entre p0 y p1 con eslabones cerrados en CINEMA o cable/eslabón en WEBGL."""
    vec = p1 - p0
    length = vec.length
    if length < 1e-4:
        return
    if not detailed:
        segs_n = max(2, int(length / 0.35))
        for i in range(segs_n):
            a = p0.lerp(p1, i / segs_n)
            b = p0.lerp(p1, (i + 1) / segs_n)
            r_eff = link_radius * (1.45 if i % 2 == 0 else 1.15)
            geo.add_cylinder_between(bm, tuple(a), tuple(b), r0=r_eff, segs=6, bevel_caps=0.002, mat_idx=mat_idx)
        return

    dir_v = vec.normalized()
    pitch = 0.145
    n_links = max(2, int(length / pitch))
    up_ref = Vector((0.0, 0.0, 1.0)) if abs(dir_v.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    u = dir_v.cross(up_ref).normalized()
    v = dir_v.cross(u).normalized()

    for i in range(n_links):
        t = (i + 0.5) / n_links
        c = p0.lerp(p1, t)
        lat, norm = (u, v) if (i % 2 == 0) else (v, u)
        _add_closed_torus_link(
            bm, c, dir_v, lat, norm,
            half_len=pitch * 0.62,
            half_w=link_radius * 1.65,
            wire_r=link_radius * 0.65,
            mat_idx=mat_idx,
        )


def _build_tractor_chassis_drivetrain(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    is_cin = detail == "CINEMA"
    bseg = 1
    cseg = 14 if is_cin else 10
    bw_beam = 0.002 if is_cin else 0.0

    bm = bmesh.new()

    # Doble larguero principal en canal C (Y = ±0.43 m, X = 2.75..9.55 m, Z = 0.85 m)
    for sy in (-0.43, 0.43):
        geo.add_structural_beam(
            bm, (2.75, sy, 0.85), (9.55, sy, 0.85),
            profile="C", height=0.26, width=0.09, web_t=0.012, flange_t=0.016,
            roll_deg=0.0 if sy > 0 else 180.0, bevel_width=bw_beam, mat_idx=m["spacex_slate"]
        )

    # Traviesas del chasis
    for cx in (2.82, 3.55, 4.225, 4.90, 5.75, 6.75, 7.80, 8.75, 9.48):
        geo.add_structural_beam(
            bm, (cx, -0.41, 0.85), (cx, 0.41, 0.85),
            profile="C", height=0.20, width=0.08, web_t=0.010, flange_t=0.014,
            bevel_width=bw_beam, mat_idx=m["structural_steel"]
        )

    # Eje delantero direccional (X=8.75) y diferenciales tándem (X=4.90, 3.55)
    geo.add_structural_beam(
        bm, (8.75, -0.84, 0.52), (8.75, 0.84, 0.52),
        profile="I", height=0.12, width=0.09, web_t=0.012, flange_t=0.014,
        bevel_width=bw_beam, mat_idx=m["cast_iron"]
    )
    for dx in (4.90, 3.55):
        geo.add_cylinder_between(bm, (dx, -0.78, 0.52), (dx, 0.78, 0.52), r0=0.095, segs=cseg, bevel_caps=0.005, mat_idx=m["cast_iron"])
        geo.add_cylinder_between(bm, (dx - 0.22, 0.0, 0.52), (dx + 0.22, 0.0, 0.52), r0=0.21, segs=cseg, bevel_caps=0.010, mat_idx=m["cast_iron"])
        # Muelles neumáticos (4x por eje)
        for ay in (-0.43, 0.43):
            for ox in (-0.20, 0.20):
                geo.add_cylinder_between(bm, (dx + ox, ay, 0.58), (dx + ox, ay, 0.74), r0=0.11, segs=12 if is_cin else 8, bevel_caps=0.005, mat_idx=m["rubber_hose"])
    # Árbol de transmisión longitudinal
    geo.add_cylinder_between(bm, (3.55, 0.0, 0.55), (7.60, 0.0, 0.64), r0=0.055, segs=12 if is_cin else 8, bevel_caps=0.004, mat_idx=m["structural_steel"])

    # Paragolpes delantero cromado (X_max = +9.750 m, Z = 0.42..0.78 m)
    geo.add_beveled_box(bm, (9.66, 0.0, 0.60), (0.18, 2.48, 0.36), bevel_width=0.012, bevel_segments=bseg, mat_idx=m["chrome_rod"])
    # Recorte de matrícula y ganchos de remolque frontales
    geo.add_beveled_box(bm, (9.73, 0.0, 0.58), (0.04, 0.34, 0.18), bevel_width=0.004, bevel_segments=1, mat_idx=m["spacex_slate"])
    for sy in (-0.43, 0.43):
        geo.add_cylinder_between(bm, (9.65, sy, 0.50), (9.74, sy, 0.50), r0=0.025, segs=8, bevel_caps=0.003, mat_idx=m["safety_red"])
        geo.add_beveled_box(bm, (9.74, sy * 2.25, 0.52), (0.03, 0.16, 0.07), bevel_width=0.004, bevel_segments=1, mat_idx=m["led_amber"])

    # Tanques cilíndricos de combustible cromados (Y = ±0.96 m, X = 5.95..7.55 m) + estribos
    for sy in (-1.0, 1.0):
        fy = sy * 0.96
        geo.add_cylinder_between(bm, (5.98, fy, 0.68), (7.52, fy, 0.68), r0=0.31, segs=cseg, bevel_caps=0.025, mat_idx=m["chrome_rod"])
        for sx in (6.15, 6.75, 7.35):
            geo.add_cylinder_between(bm, (sx - 0.02, fy, 0.68), (sx + 0.02, fy, 0.68), r0=0.318, segs=cseg, bevel_caps=0.002, mat_idx=m["steel_304l"])
        # Estribos antideslizantes
        geo.add_beveled_box(bm, (6.95, sy * 1.15, 0.48), (1.10, 0.16, 0.035), bevel_width=0.004, bevel_segments=1, mat_idx=m["galvanized"])
        geo.add_beveled_box(bm, (7.05, sy * 1.10, 0.72), (0.85, 0.14, 0.030), bevel_width=0.004, bevel_segments=1, mat_idx=m["galvanized"])

    # Guardabarros traseros tándem (quarter fenders) + faldones
    for sy in (-1.0, 1.0):
        fy = sy * 0.94
        geo.add_beveled_box(bm, (5.48, fy, 1.00), (0.44, 0.58, 0.035), rot_euler=(0.0, 0.32, 0.0), bevel_width=0.005, bevel_segments=1, mat_idx=m["steel_304l"])
        geo.add_beveled_box(bm, (2.82, fy, 0.68), (0.04, 0.56, 0.62), bevel_width=0.004, bevel_segments=1, mat_idx=m["rubber_hose"])
        geo.add_beveled_box(bm, (2.80, fy, 0.96), (0.05, 0.58, 0.07), bevel_width=0.003, bevel_segments=1, mat_idx=m["hazard_stripes"])
    # Traviesa trasera del tractor con pilotos LED
    geo.add_beveled_box(bm, (2.77, 0.0, 0.85), (0.07, 1.25, 0.22), bevel_width=0.005, bevel_segments=1, mat_idx=m["spacex_slate"])
    for sy in (-0.42, 0.42):
        geo.add_beveled_box(bm, (2.735, sy, 0.85), (0.02, 0.16, 0.08), bevel_width=0.003, bevel_segments=1, mat_idx=m["led_red"])

    # Quinta rueda en X=4.225, Z=1.08..1.15 m
    geo.add_beveled_box(bm, (4.225, 0.0, 1.00), (0.95, 0.92, 0.08), bevel_width=0.006, bevel_segments=1, mat_idx=m["structural_steel"])
    geo.add_cylinder_between(bm, (4.225, 0.0, 1.05), (4.225, 0.0, 1.15), r0=0.45, segs=cseg, bevel_caps=0.015, mat_idx=m["cast_iron"])
    geo.add_beveled_box(bm, (3.85, -0.26, 1.07), (0.45, 0.18, 0.07), rot_euler=(0.0, -0.18, 0.0), bevel_width=0.006, bevel_segments=1, mat_idx=m["cast_iron"])
    geo.add_beveled_box(bm, (3.85, 0.26, 1.07), (0.45, 0.18, 0.07), rot_euler=(0.0, -0.18, 0.0), bevel_width=0.006, bevel_segments=1, mat_idx=m["cast_iron"])
    # Manivela liberación quinta rueda
    geo.add_cylinder_between(bm, (4.225, -0.45, 1.09), (4.225, -0.68, 1.09), r0=0.014, segs=8, bevel_caps=0.003, mat_idx=m["safety_red"])

    # Poste pogo trasero (X=5.85 m, despejado del barrido ±65° del remolque) y manifold con bucles neumáticos
    geo.add_cylinder_between(bm, (5.85, 0.0, 0.95), (5.85, 0.0, 2.22), r0=0.020, segs=10 if is_cin else 8, bevel_caps=0.004, mat_idx=m["chrome_rod"])
    geo.add_beveled_box(bm, (5.86, 0.0, 1.38), (0.04, 0.44, 0.12), bevel_width=0.003, bevel_segments=1, mat_idx=m["galvanized"])
    for gy, gm in ((-0.16, m["safety_red"]), (0.0, m["brass"]), (0.16, m["caution_yellow"])):
        geo.add_cylinder_between(bm, (5.845, gy, 1.38), (5.875, gy, 1.38), r0=0.018, segs=8, bevel_caps=0.002, mat_idx=gm)
    h_seg = 14 if is_cin else 8
    h_rad = 8 if is_cin else 6
    geo.add_catenary_hose(bm, (5.85, -0.05, 2.18), (5.86, -0.16, 1.38), sag=0.14, radius=0.014, segs_length=h_seg, segs_radial=h_rad, mat_hose_idx=m["safety_red"], mat_fitting_idx=m["brass"])
    geo.add_catenary_hose(bm, (5.85, 0.0, 2.20), (5.86, 0.0, 1.38), sag=0.16, radius=0.014, segs_length=h_seg, segs_radial=h_rad, mat_hose_idx=m["rubber_hose"], mat_fitting_idx=m["brass"])
    geo.add_catenary_hose(bm, (5.85, 0.05, 2.18), (5.86, 0.16, 1.38), sag=0.14, radius=0.013, segs_length=h_seg, segs_radial=h_rad, mat_hose_idx=m["caution_yellow"], mat_fitting_idx=m["brass"])

    obj = geo.finish_bmesh_to_object(
        "MCH_39_Tractor_Chassis_Drivetrain", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, "Root")
    return obj


def _build_tractor_sleeper_cab(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    is_cin = detail == "CINEMA"
    bseg = 2 if is_cin else 1
    cseg = 14 if is_cin else 10
    bw_beam = 0.002 if is_cin else 0.0

    bm = bmesh.new()

    # Faldón inferior del tractor y pasos de rueda delanteros (despejado de barrido en X>=5.925 m)
    geo.add_beveled_box(bm, (7.55, 0.0, 1.05), (3.25, 2.26, 0.34), bevel_width=0.012, bevel_segments=bseg, mat_idx=m["spacex_slate"])

    # Capó delantero inclinado (X = 7.82..9.62 m)
    geo.add_beveled_box(bm, (8.72, 0.0, 1.76), (1.76, 1.88, 0.88), rot_euler=(0.0, 0.08, 0.0), bevel_width=0.035, bevel_segments=bseg, mat_idx=m["spacex_white"])
    # Pasos de rueda delanteros acampanados
    for sy in (-1.0, 1.0):
        geo.add_beveled_box(bm, (8.75, sy * 1.02, 1.25), (1.42, 0.38, 0.28), bevel_width=0.018, bevel_segments=bseg, mat_idx=m["spacex_white"])
        geo.add_beveled_box(bm, (8.75, sy * 1.21, 1.24), (1.36, 0.06, 0.14), bevel_width=0.008, bevel_segments=1, mat_idx=m["spacex_slate"])
        # Carcasas de faros LED + intermitentes
        geo.add_beveled_box(bm, (9.58, sy * 0.96, 1.18), (0.12, 0.30, 0.18), bevel_width=0.008, bevel_segments=1, mat_idx=m["chrome_rod"])
        geo.add_beveled_box(bm, (9.64, sy * 0.96, 1.20), (0.03, 0.22, 0.09), bevel_width=0.003, bevel_segments=1, mat_idx=m["led_white"])
        geo.add_beveled_box(bm, (9.64, sy * 0.96, 1.12), (0.03, 0.22, 0.045), bevel_width=0.003, bevel_segments=1, mat_idx=m["led_amber"])
        # Branquias laterales del capó
        for gx in (8.05, 8.18, 8.31):
            geo.add_beveled_box(bm, (gx, sy * 0.95, 1.85), (0.05, 0.03, 0.32), bevel_width=0.003, bevel_segments=1, mat_idx=m["chrome_rod"])

    # Parrilla delantera cromada con lamas verticales (X = 9.56..9.68 m)
    geo.add_beveled_box(bm, (9.61, 0.0, 1.62), (0.10, 1.22, 0.96), bevel_width=0.015, bevel_segments=bseg, mat_idx=m["chrome_rod"])
    geo.add_beveled_box(bm, (9.64, 0.0, 1.62), (0.06, 1.08, 0.82), bevel_width=0.006, bevel_segments=1, mat_idx=m["spacex_slate"])
    n_bars = 9 if is_cin else 5
    for bi in range(n_bars):
        by = -0.46 + (0.92 * bi) / max(1, n_bars - 1)
        geo.add_beveled_box(bm, (9.66, by, 1.62), (0.035, 0.024, 0.80), bevel_width=0.003, bevel_segments=1, mat_idx=m["chrome_rod"])
    geo.add_beveled_box(bm, (9.67, 0.0, 2.02), (0.04, 0.28, 0.09), bevel_width=0.004, bevel_segments=1, mat_idx=m["spacex_white"])

    # Cabina principal (X = 7.05..7.90 m, Z = 1.18..3.15 m)
    geo.add_beveled_box(bm, (7.48, 0.0, 2.18), (0.92, 2.24, 1.98), bevel_width=0.025, bevel_segments=bseg, mat_idx=m["spacex_white"])
    # Módulo Sleeper (X = 5.95..7.08 m, Z = 1.18..3.48 m) + techo aerodinámico hasta Z = 3.68 m
    geo.add_beveled_box(bm, (6.52, 0.0, 2.34), (1.14, 2.34, 2.28), bevel_width=0.025, bevel_segments=bseg, mat_idx=m["spacex_white"])
    geo.add_beveled_box(bm, (6.55, 0.0, 3.55), (1.06, 2.12, 0.26), bevel_width=0.035, bevel_segments=bseg, mat_idx=m["spacex_white"])
    # Alerón superior visor frontal + 5 luces de gálibo ámbar
    geo.add_beveled_box(bm, (7.95, 0.0, 2.98), (0.28, 2.18, 0.12), rot_euler=(0.0, 0.22, 0.0), bevel_width=0.010, bevel_segments=1, mat_idx=m["chrome_rod"])
    for ly in (-0.75, -0.38, 0.0, 0.38, 0.75):
        geo.add_beveled_box(bm, (7.90, ly, 3.16), (0.07, 0.11, 0.055), bevel_width=0.004, bevel_segments=1, mat_idx=m["led_amber"])
    # Dos bocinas neumáticas cromadas en techo
    for hy in (-0.42, 0.42):
        geo.add_cylinder_between(bm, (7.25, hy, 3.24), (7.78, hy, 3.22), r0=0.032, r1=0.068, segs=12 if is_cin else 8, bevel_caps=0.004, mat_idx=m["chrome_rod"])

    # Parabrisas dividido + ventanas laterales + ventanas sleeper (`cab_glass`)
    for wy in (-0.48, 0.48):
        geo.add_beveled_box(bm, (7.93, wy, 2.52), (0.06, 0.88, 0.68), rot_euler=(0.0, -0.14, 0.0), bevel_width=0.006, bevel_segments=1, mat_idx=m["cab_glass"])
        # Limpiaparabrisas
        geo.add_beveled_box(bm, (7.97, wy * 0.9, 2.26), (0.025, 0.42, 0.025), rot_euler=(0.15, 0.0, 0.0), bevel_width=0.002, bevel_segments=1, mat_idx=m["spacex_slate"])
    for sy in (-1.0, 1.0):
        geo.add_beveled_box(bm, (7.48, sy * 1.12, 2.52), (0.72, 0.04, 0.62), bevel_width=0.006, bevel_segments=1, mat_idx=m["cab_glass"])
        geo.add_beveled_box(bm, (6.52, sy * 1.17, 2.54), (0.48, 0.04, 0.56), bevel_width=0.006, bevel_segments=1, mat_idx=m["cab_glass"])
        # Manillas y bisagras puerta
        geo.add_beveled_box(bm, (7.22, sy * 1.14, 1.88), (0.14, 0.04, 0.06), bevel_width=0.004, bevel_segments=1, mat_idx=m["chrome_rod"])
        # Espejos West-Coast alcanzando Y = ±1.290 m exacto
        geo.add_cylinder_between(bm, (7.76, sy * 1.12, 2.75), (7.76, sy * 1.26, 2.75), r0=0.014, segs=8, bevel_caps=0.002, mat_idx=m["chrome_rod"])
        geo.add_cylinder_between(bm, (7.76, sy * 1.12, 2.15), (7.76, sy * 1.26, 2.15), r0=0.014, segs=8, bevel_caps=0.002, mat_idx=m["chrome_rod"])
        geo.add_beveled_box(bm, (7.76, sy * 1.255, 2.46), (0.12, 0.07, 0.48), bevel_width=0.006, bevel_segments=1, mat_idx=m["chrome_rod"])
        # Franjas de seguridad laterales y placas WLL/Identificación
        geo.add_beveled_box(bm, (6.65, sy * 1.175, 1.55), (0.44, 0.02, 0.24), bevel_width=0.002, bevel_segments=1, mat_idx=m["wll_plate"])

    # Doble chimenea de escape vertical cromada hasta Z = 3.950 m exacto (con escudo perforado)
    for sy in (-1.0, 1.0):
        ey = sy * 1.06
        geo.add_cylinder_between(bm, (5.84, ey, 1.12), (5.84, ey, 3.72), r0=0.072, segs=cseg, bevel_caps=0.006, mat_idx=m["chrome_rod"])
        geo.add_cylinder_between(bm, (5.84, ey, 3.72), (5.76, ey, 3.925), r0=0.070, r1=0.068, segs=cseg, bevel_caps=0.004, mat_idx=m["chrome_rod"])
        # Escudo térmico de acero 304L con anillos
        geo.add_cylinder_between(bm, (5.84, ey, 1.38), (5.84, ey, 3.05), r0=0.098, segs=cseg, bevel_caps=0.008, mat_idx=m["steel_304l"])
        for rz in (1.42, 2.20, 3.02):
            geo.add_cylinder_between(bm, (5.84, ey, rz - 0.02), (5.84, ey, rz + 0.02), r0=0.106, segs=cseg, bevel_caps=0.002, mat_idx=m["chrome_rod"])

    # Rejilla protectora trasera (Headache Rack, X = 5.875 m, despejado del radio de giro 5.798 m y escapes)
    for sy in (-0.86, 0.86):
        geo.add_structural_beam(bm, (5.875, sy, 1.00), (5.875, sy, 3.15), profile="RHS", height=0.08, width=0.06, web_t=0.008, flange_t=0.010, bevel_width=bw_beam, mat_idx=m["steel_304l"])
        # Soportes al larguero del chasis (Y = ±0.43 -> ±0.86)
        geo.add_structural_beam(bm, (5.875, sy * 0.50, 0.98), (5.875, sy, 1.00), profile="RHS", height=0.06, width=0.06, web_t=0.006, flange_t=0.008, bevel_width=bw_beam, mat_idx=m["structural_steel"])
    for hz in (1.20, 1.85, 2.50, 3.10):
        geo.add_structural_beam(bm, (5.875, -0.86, hz), (5.875, 0.86, hz), profile="RHS", height=0.07, width=0.06, web_t=0.008, flange_t=0.008, bevel_width=bw_beam, mat_idx=m["steel_304l"])
    for vy in (-0.56, -0.28, 0.0, 0.28, 0.56):
        geo.add_structural_beam(bm, (5.875, vy, 1.24), (5.875, vy, 3.06), profile="RHS", height=0.035, width=0.035, web_t=0.005, flange_t=0.005, bevel_width=0.0, mat_idx=m["steel_304l"])
    # Balizas ámbar de trabajo en headache rack
    for sy in (-0.76, 0.76):
        geo.add_cylinder_between(bm, (5.875, sy, 3.14), (5.875, sy, 3.26), r0=0.050, segs=10 if is_cin else 8, bevel_caps=0.006, mat_idx=m["led_amber"])

    obj = geo.finish_bmesh_to_object(
        "MCH_39_Tractor_Sleeper_Cab", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, "Root")
    return obj


def _add_webgl_truck_wheel(
    bm: bmesh.types.BMesh,
    center: Tuple[float, float, float],
    outer_radius: float,
    width: float,
    mat_tire_idx: int,
    mat_rim_idx: int,
    mat_bolt_idx: int,
) -> None:
    """Rueda optimizada para Perfil A (< 60k tris) manteniendo perfil hueco, llanta y cubo."""
    cx, cy, cz = center
    segs = 14
    rim_r = outer_radius * 0.56
    tire_inner_r = rim_r * 0.90
    # Neumático hueco con eje Y (borde exterior exacto en outer_radius)
    _add_hollow_ring_y(
        bm, (cx, cy, cz), outer_r=outer_radius, inner_r=tire_inner_r,
        width_y=width, segs=segs, mat_idx=mat_tire_idx, chamfer=0.015,
    )
    # Llanta de acero rehundida
    geo.add_cylinder_between(
        bm, (cx, cy - width * 0.36, cz), (cx, cy + width * 0.36, cz),
        r0=rim_r, segs=segs, bevel_caps=0.0, mat_idx=mat_rim_idx,
    )
    # Cubo de eje
    geo.add_cylinder_between(
        bm, (cx, cy - width * 0.45, cz), (cx, cy + width * 0.45, cz),
        r0=rim_r * 0.42, segs=10, bevel_caps=0.0, mat_idx=mat_bolt_idx,
    )


def _build_wheel_set(
    obj_name: str,
    wheel_specs: List[Tuple[float, float, float, float]],
    bone_name: str,
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    is_cin = detail == "CINEMA"
    bm = bmesh.new()
    segs = 16 if is_cin else 14
    lugs = 8 if is_cin else 0
    for wx, wy, wz, width in wheel_specs:
        if is_cin:
            geo.add_wheel_tire_assembly(
                bm,
                center=(wx, wy, wz),
                axis=(0.0, 1.0, 0.0),
                outer_radius=0.5197,
                width=width,
                rim_radius_ratio=0.56,
                tread_lugs=lugs,
                segs=segs,
                mat_tire_idx=m["rubber_tire"],
                mat_rim_idx=m["chrome_rod"],
                mat_bolt_idx=m["galvanized"],
            )
        else:
            _add_webgl_truck_wheel(
                bm,
                center=(wx, wy, wz),
                outer_radius=0.520,
                width=width,
                mat_tire_idx=m["rubber_tire"],
                mat_rim_idx=m["chrome_rod"],
                mat_bolt_idx=m["galvanized"],
            )
    obj = geo.finish_bmesh_to_object(
        obj_name, bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, bone_name)
    return obj


def _add_gooseneck_ibeam_x(
    bm: bmesh.types.BMesh,
    y_center: float,
    stations: Sequence[Tuple[float, float, float]],
    width: float = 0.16,
    web_t: float = 0.014,
    flange_t: float = 0.020,
    mat_idx: int = 0,
) -> None:
    """Extruye una viga I continua y estanca a lo largo de X con transición a cuello de cisne."""
    hw = 0.5 * width
    htw = 0.5 * web_t
    ft = flange_t
    rings: List[List[bmesh.types.BMVert]] = []
    for x, zb, zt in stations:
        pts_yz = [
            (-hw, zb),
            (hw, zb),
            (hw, zb + ft),
            (htw, zb + ft),
            (htw, zt - ft),
            (hw, zt - ft),
            (hw, zt),
            (-hw, zt),
            (-hw, zt - ft),
            (-htw, zt - ft),
            (-htw, zb + ft),
            (-hw, zb + ft),
        ]
        rings.append([bm.verts.new((x, y_center + dy, z)) for dy, z in pts_yz])

    faces: List[bmesh.types.BMFace] = []
    n_p = len(rings[0])
    faces.append(bm.faces.new(list(reversed(rings[0]))))
    faces.append(bm.faces.new(rings[-1]))
    for si in range(len(rings) - 1):
        r0 = rings[si]
        r1 = rings[si + 1]
        for j in range(n_p):
            jn = (j + 1) % n_p
            faces.append(bm.faces.new((r0[j], r0[jn], r1[jn], r1[j])))

    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True


def _build_flatbed_trailer_deck(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    is_cin = detail == "CINEMA"
    bseg = 1
    cseg = 12 if is_cin else 10
    bw_beam = 0.002 if is_cin else 0.0

    bm = bmesh.new()

    # Doble viga I principal longitudinal con cuello de cisne delantero (Y = ±0.55 m):
    # - Zona trasera/central (X = -9.68..+2.10 m): canto completo 0.40 m (Z = 0.88..1.28 m)
    # - Transición cónica (X = +2.10..+2.45 m): despeja neumáticos tándem y faldones en barrido ±65°
    # - Cuello de cisne sobre quinta rueda (X = +2.45..+5.10 m): Z = 1.16..1.30 m (> Z_tire 1.04, > Z_fender 1.09)
    gooseneck_stations = [
        (-9.68, 0.88, 1.28),
        (2.10, 0.88, 1.28),
        (2.45, 1.16, 1.30),
        (5.10, 1.16, 1.30),
    ]
    for sy in (-0.55, 0.55):
        _add_gooseneck_ibeam_x(
            bm, y_center=sy, stations=gooseneck_stations,
            width=0.16, web_t=0.014, flange_t=0.020, mat_idx=m["spacex_slate"]
        )
    # Placa superior de acoplamiento (Upper Coupler Bolster) centrada en pivote X=4.225 m, Z=1.152..1.192 m
    geo.add_beveled_box(bm, (4.225, 0.0, 1.172), (0.95, 0.94, 0.040), bevel_width=0.004, bevel_segments=1, mat_idx=m["structural_steel"])
    for bx in (3.77, 4.68):
        geo.add_beveled_box(bm, (bx, 0.0, 1.23), (0.04, 0.94, 0.11), bevel_width=0.003, bevel_segments=1, mat_idx=m["structural_steel"])

    # Traviesas en canal C cada ~0.95 m
    n_cross = 16 if is_cin else 10
    for ci in range(n_cross):
        cx = -9.50 + (14.40 * ci) / max(1, n_cross - 1)
        geo.add_structural_beam(
            bm, (cx, -1.24, 1.24), (cx, 1.24, 1.24),
            profile="C", height=0.12, width=0.06, web_t=0.008, flange_t=0.010,
            bevel_width=bw_beam, mat_idx=m["structural_steel"]
        )

    # Carriles perimetrales (rub rails) alcanzando exactamente Y = ±1.290 m
    for sy in (-1.0, 1.0):
        ry = sy * 1.265
        geo.add_beveled_box(bm, (-2.3125, ry, 1.32), (14.875, 0.050, 0.14), bevel_width=0.004, bevel_segments=1, mat_idx=m["structural_steel"])
        # Bolsillos de estacas y marcadores laterales LED + franjas reflectantes
        n_pockets = 14 if is_cin else 8
        for pi in range(n_pockets):
            px = -9.20 + (13.80 * pi) / max(1, n_pockets - 1)
            geo.add_beveled_box(bm, (px, sy * 1.235, 1.32), (0.10, 0.06, 0.13), bevel_width=0.003, bevel_segments=1, mat_idx=m["galvanized"])
            if pi % 2 == 0:
                geo.add_beveled_box(bm, (px + 0.35, sy * 1.288, 1.32), (0.28, 0.004, 0.05), bevel_width=0.001, bevel_segments=1, mat_idx=m["hazard_stripes"])
        for lx in (-8.80, -5.20, -1.60, 2.00, 4.70):
            geo.add_beveled_box(bm, (lx, sy * 1.288, 1.32), (0.09, 0.004, 0.04), bevel_width=0.001, bevel_segments=1, mat_idx=m["led_amber"])

    # Cubierta de tablones de madera dura (Z_top = 1.380 m, X = -9.74..+5.125 m)
    n_planks = 6 if is_cin else 4
    plank_w = 2.42 / n_planks
    for pi in range(n_planks):
        py = -1.21 + (pi + 0.5) * plank_w
        geo.add_beveled_box(
            bm, (-2.3125, py, 1.34), (14.84, plank_w - 0.012, 0.08),
            bevel_width=0.004, bevel_segments=1, mat_idx=m["wood_cradle"]
        )

    # Mampara frontal de acero (Bulkhead, X = 5.02..5.125 m, Z = 1.38..2.65 m)
    geo.add_beveled_box(bm, (5.0725, 0.0, 2.015), (0.105, 2.52, 1.27), bevel_width=0.008, bevel_segments=bseg, mat_idx=m["spacex_slate"])
    for by in (-1.12, -0.55, 0.0, 0.55, 1.12):
        geo.add_structural_beam(bm, (5.00, by, 1.38), (5.00, by, 2.65), profile="RHS", height=0.08, width=0.08, web_t=0.008, flange_t=0.008, bevel_width=0.002, mat_idx=m["structural_steel"])
    # Placa frontal gladhand y avisos de seguridad
    geo.add_beveled_box(bm, (5.13, 0.0, 1.72), (0.03, 0.62, 0.22), bevel_width=0.003, bevel_segments=1, mat_idx=m["galvanized"])
    for gy, gm in ((-0.22, m["safety_red"]), (0.0, m["brass"]), (0.22, m["caution_yellow"])):
        geo.add_cylinder_between(bm, (5.13, gy, 1.72), (5.17, gy, 1.72), r0=0.025, segs=8, bevel_caps=0.003, mat_idx=gm)
    geo.add_beveled_box(bm, (5.13, -0.82, 2.15), (0.02, 0.36, 0.24), bevel_width=0.002, bevel_segments=1, mat_idx=m["safety_sign"])
    geo.add_beveled_box(bm, (5.13, 0.82, 2.15), (0.02, 0.36, 0.24), bevel_width=0.002, bevel_segments=1, mat_idx=m["wll_plate"])

    # Caja lateral de estiba/cadenas bajo cubierta (X = -3.00 m, Y = +0.88 m)
    geo.add_beveled_box(bm, (-3.00, 0.88, 0.92), (1.45, 0.52, 0.44), bevel_width=0.008, bevel_segments=1, mat_idx=m["galvanized"])
    geo.add_beveled_box(bm, (-3.00, 1.145, 0.92), (0.18, 0.02, 0.08), bevel_width=0.002, bevel_segments=1, mat_idx=m["chrome_rod"])

    # Ejes y suspensión tándem trasera del remolque (X = -7.00 y -8.35 m)
    for tx in (-7.00, -8.35):
        geo.add_cylinder_between(bm, (tx, -0.82, 0.52), (tx, 0.82, 0.52), r0=0.082, segs=cseg, bevel_caps=0.004, mat_idx=m["cast_iron"])
        for ay in (-0.55, 0.55):
            geo.add_beveled_box(bm, (tx, ay, 0.72), (0.48, 0.14, 0.28), bevel_width=0.004, bevel_segments=1, mat_idx=m["cast_iron"])
            geo.add_cylinder_between(bm, (tx - 0.16, ay, 0.56), (tx - 0.16, ay, 0.86), r0=0.11, segs=10 if is_cin else 8, bevel_caps=0.004, mat_idx=m["rubber_hose"])
    # Depósitos de aire bajo chasis
    for ry in (-0.28, 0.28):
        geo.add_cylinder_between(bm, (-6.25, ry, 0.78), (-5.35, ry, 0.78), r0=0.11, segs=12 if is_cin else 8, bevel_caps=0.012, mat_idx=m["spacex_slate"])

    # Parachoques trasero antiempotramiento ICC (X_min = -9.750 m exacto!) y luces DOT
    geo.add_beveled_box(bm, (-9.71, 0.0, 1.28), (0.08, 2.54, 0.22), bevel_width=0.005, bevel_segments=1, mat_idx=m["spacex_slate"])
    geo.add_beveled_box(bm, (-9.70, 0.0, 0.54), (0.10, 2.40, 0.14), bevel_width=0.005, bevel_segments=1, mat_idx=m["hazard_stripes"])
    for sy in (-0.90, 0.90):
        geo.add_structural_beam(bm, (-9.65, sy, 0.56), (-9.65, sy, 1.24), profile="RHS", height=0.08, width=0.08, web_t=0.008, flange_t=0.008, bevel_width=0.002, mat_idx=m["structural_steel"])
        # Faldones traseros del remolque
        geo.add_beveled_box(bm, (-9.25, sy * 1.05, 0.62), (0.03, 0.56, 0.60), bevel_width=0.003, bevel_segments=1, mat_idx=m["rubber_hose"])
        # Pilotos LED traseros
        for oz, lm in ((1.28, m["led_red"]), (1.28, m["led_red"])):
            geo.add_cylinder_between(bm, (-9.74, sy * 1.08, oz), (-9.75, sy * 1.08, oz), r0=0.055, segs=10, bevel_caps=0.002, mat_idx=lm)
        geo.add_cylinder_between(bm, (-9.74, sy * 0.85, 1.28), (-9.75, sy * 0.85, 1.28), r0=0.050, segs=10, bevel_caps=0.002, mat_idx=m["led_amber"])

    # Carcasas superiores fijas del tren de aterrizaje (Landing Gear Upper, X = +2.05 m)
    for sy in (-0.82, 0.82):
        geo.add_beveled_box(bm, (2.05, sy, 0.84), (0.18, 0.18, 0.68), bevel_width=0.006, bevel_segments=1, mat_idx=m["spacex_slate"])
        geo.add_structural_beam(bm, (2.05, sy, 0.68), (1.45, sy, 1.18), profile="L", height=0.07, width=0.07, web_t=0.008, flange_t=0.008, bevel_width=0.002, mat_idx=m["structural_steel"])
    geo.add_cylinder_between(bm, (2.05, -0.88, 0.92), (2.05, 0.88, 0.92), r0=0.025, segs=8, bevel_caps=0.003, mat_idx=m["galvanized"])
    # Manivela en lado -Y
    geo.add_cylinder_between(bm, (2.05, -0.92, 0.92), (2.05, -1.06, 0.92), r0=0.016, segs=8, bevel_caps=0.002, mat_idx=m["chrome_rod"])
    geo.add_cylinder_between(bm, (2.05, -1.06, 0.92), (2.25, -1.06, 0.78), r0=0.016, segs=8, bevel_caps=0.002, mat_idx=m["chrome_rod"])

    obj = geo.finish_bmesh_to_object(
        "MCH_39_Flatbed_Trailer_Deck", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_FifthWheel_ArticulateZ")
    return obj


def _build_landing_gear_legs(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    bm = bmesh.new()
    for sy in (-0.82, 0.82):
        # Patas telescópicas interiores (Z = 0.36..0.72 m)
        geo.add_beveled_box(bm, (2.05, sy, 0.56), (0.14, 0.14, 0.40), bevel_width=0.005, bevel_segments=1, mat_idx=m["galvanized"])
        # Zapatas articuladas (sand shoes, Z_min = 0.32 m)
        geo.add_beveled_box(bm, (2.05, sy, 0.34), (0.34, 0.28, 0.04), bevel_width=0.004, bevel_segments=1, mat_idx=m["cast_iron"])
        geo.add_cylinder_between(bm, (2.05, sy - 0.12, 0.37), (2.05, sy + 0.12, 0.37), r0=0.022, segs=8, bevel_caps=0.002, mat_idx=m["steel_304l"])

    obj = geo.finish_bmesh_to_object(
        "MCH_39_LandingGear_Legs_Pads", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_LandingGear_Z")
    return obj


def _build_coil_cradles_and_304l_coils(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    is_cin = detail == "CINEMA"
    bseg = 2 if is_cin else 1
    coil_segs = 32 if is_cin else 22
    bw_beam = 0.002 if is_cin else 0.0

    bm = bmesh.new()
    coil_xs = (-4.40, -1.10, 2.20)
    coil_z = 2.42
    outer_r = 0.925   # OD = 1.85 m
    inner_r = 0.310   # ID = 0.62 m
    width_y = 1.830   # W = 1.83 m

    for cx in coil_xs:
        # --- Cuna de acero galvanizado + calzos de madera dura + goma ---
        for ox in (-0.54, 0.54):
            # Canal C transversal
            geo.add_structural_beam(
                bm, (cx + ox, -1.02, 1.43), (cx + ox, 1.02, 1.43),
                profile="C", height=0.10, width=0.08, web_t=0.008, flange_t=0.010,
                bevel_width=bw_beam, mat_idx=m["galvanized"]
            )
            # Calzos de madera dura biselados
            tilt = -0.34 if ox < 0 else 0.34
            geo.add_beveled_box(
                bm, (cx + ox, 0.0, 1.56), (0.28, 1.94, 0.16),
                rot_euler=(0.0, tilt, 0.0), bevel_width=0.008, bevel_segments=bseg, mat_idx=m["wood_cradle"]
            )
            # Almohadillas de fricción negras
            geo.add_beveled_box(
                bm, (cx + ox * 0.94, 0.0, 1.64), (0.26, 1.86, 0.03),
                rot_euler=(0.0, tilt, 0.0), bevel_width=0.004, bevel_segments=1, mat_idx=m["foam_dark"]
            )
            # Topes amarillos de seguridad en los extremos
            for ey in (-0.98, 0.98):
                geo.add_beveled_box(
                    bm, (cx + ox, ey, 1.54), (0.14, 0.07, 0.18),
                    bevel_width=0.005, bevel_segments=1, mat_idx=m["caution_yellow"]
                )

        # --- Bobina 304L (anillo principal + ranuras concéntricas de espesor de chapa) ---
        _add_hollow_ring_y(
            bm, (cx, 0.0, coil_z), outer_r=outer_r, inner_r=inner_r,
            width_y=width_y, segs=coil_segs, mat_idx=m["steel_304l"], chamfer=0.010
        )
        if is_cin:
            # Anillos concéntricos de solape en las caras frontales/traseras
            for r_step in (0.48, 0.68):
                _add_hollow_ring_y(
                    bm, (cx, 0.0, coil_z), outer_r=r_step + 0.012, inner_r=r_step,
                    width_y=width_y + 0.006, segs=coil_segs, mat_idx=m["galvanized"], chamfer=0.002
                )
        # 4 flejes circunferenciales de sujeción + placa WLL
        for fy in (-0.68, -0.23, 0.23, 0.68):
            _add_hollow_ring_y(
                bm, (cx, fy, coil_z), outer_r=outer_r + 0.007, inner_r=inner_r - 0.007,
                width_y=0.032, segs=coil_segs, mat_idx=m["galvanized"], chamfer=0.002
            )
        geo.add_beveled_box(bm, (cx, -0.92, coil_z + 0.52), (0.24, 0.012, 0.16), bevel_width=0.002, bevel_segments=1, mat_idx=m["wll_plate"])

    obj = geo.finish_bmesh_to_object(
        "MCH_39_Coil_Cradles_And_304L_Coils", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_FifthWheel_ArticulateZ")
    return obj


def _build_securement_chains_binders(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    is_cin = detail == "CINEMA"
    bm = bmesh.new()
    coil_xs = (-4.40, -1.10, 2.20)
    coil_z = 2.42
    bore_r = 0.310

    for cx in coil_xs:
        # Protectores amarillos en bordes del ojo interior (Y = ±0.915 m)
        for sy in (-1.0, 1.0):
            geo.add_beveled_box(
                bm, (cx, sy * 0.915, coil_z - bore_r + 0.02), (0.20, 0.08, 0.07),
                bevel_width=0.006, bevel_segments=1, mat_idx=m["caution_yellow"]
            )

        # Dos cadenas cruzadas por el ojo hacia ambos laterales del remolque (Y = ±1.25 m)
        for sgn_x in (-1.0, 1.0):
            p_left_deck = Vector((cx + sgn_x * 0.58, -1.25, 1.38))
            p_left_bore = Vector((cx + sgn_x * 0.05, -0.915, coil_z - bore_r + 0.02))
            p_right_bore = Vector((cx + sgn_x * 0.05, 0.915, coil_z - bore_r + 0.02))
            p_right_deck = Vector((cx + sgn_x * 0.58, 1.25, 1.38))

            _add_chain_link_segment(bm, p_left_deck, p_left_bore, 0.015, m["wire_rope"], detailed=is_cin)
            _add_chain_link_segment(bm, p_left_bore, p_right_bore, 0.015, m["wire_rope"], detailed=is_cin)
            _add_chain_link_segment(bm, p_right_bore, p_right_deck, 0.015, m["wire_rope"], detailed=is_cin)

            # Tensores de trinquete rojos (ratchet binders) en cada lateral
            for deck_pt, bore_pt in ((p_left_deck, p_left_bore), (p_right_deck, p_right_bore)):
                mid = deck_pt.lerp(bore_pt, 0.38)
                vec_b = (bore_pt - deck_pt).normalized()
                p_b0 = mid - vec_b * 0.14
                p_b1 = mid + vec_b * 0.14
                geo.add_cylinder_between(bm, tuple(p_b0), tuple(p_b1), r0=0.032, segs=8, bevel_caps=0.004, mat_idx=m["safety_red"])
                # Palanca del trinquete
                geo.add_cylinder_between(bm, tuple(mid), tuple(mid + Vector((0.0, 0.0, 0.24))), r0=0.014, segs=6, bevel_caps=0.002, mat_idx=m["safety_red"])

    obj = geo.finish_bmesh_to_object(
        "MCH_39_Securement_Chains_Binders", bm, mats, coll, parent=arm_obj,
        bevel_width=0.0, sharp_angle_deg=35.0, uv_mode="BOX", uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_FifthWheel_ArticulateZ")
    return obj


def build_asset(profile: str = "CINEMA") -> Tuple[bpy.types.Collection, bpy.types.Object, int]:
    p_upper = profile.upper()
    detail = "WEBGL" if p_upper == "WEBGL" else "CINEMA"

    geo.setup_metric_scene(clear_scene=True)
    coll, root_obj = geo.create_asset_hierarchy(ASSET_ID, clear_existing=True)
    mats, m = _build_material_slots(profile=p_upper)

    bones_spec = [
        {
            "name": "Root",
            "head": (0.0, 0.0, 0.0),
            "tail": (0.0, 0.0, 0.80),
            "roll_deg": 0.0,
            "parent": None,
        },
        {
            "name": "CTRL_Tractor_Wheels",
            "head": (4.90, 0.0, 0.52),
            "tail": (4.90, 0.60, 0.52),
            "roll_deg": 0.0,
            "parent": "Root",
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (-3600.0, 3600.0), "z": (0.0, 0.0)},
        },
        {
            "name": "Tractor_Axle_Steer",
            "head": (8.75, 0.0, 0.52),
            "tail": (8.75, 0.60, 0.52),
            "roll_deg": 0.0,
            "parent": "Root",
        },
        {
            "name": "Tractor_Axle_Drive2",
            "head": (3.55, 0.0, 0.52),
            "tail": (3.55, 0.60, 0.52),
            "roll_deg": 0.0,
            "parent": "Root",
        },
        {
            "name": "CTRL_FifthWheel_ArticulateZ",
            "head": (4.225, 0.0, 1.15),
            "tail": (4.225, 0.0, 1.95),
            "roll_deg": 0.0,
            "parent": "Root",
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (-65.0, 65.0), "z": (0.0, 0.0)},
        },
        {
            "name": "CTRL_Trailer_Wheels",
            "head": (-7.00, 0.0, 0.52),
            "tail": (-7.00, 0.60, 0.52),
            "roll_deg": 0.0,
            "parent": "CTRL_FifthWheel_ArticulateZ",
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (-3600.0, 3600.0), "z": (0.0, 0.0)},
        },
        {
            "name": "Trailer_Axle_Rear",
            "head": (-8.35, 0.0, 0.52),
            "tail": (-8.35, 0.60, 0.52),
            "roll_deg": 0.0,
            "parent": "CTRL_FifthWheel_ArticulateZ",
        },
        {
            "name": "CTRL_LandingGear_Z",
            "head": (2.05, 0.0, 0.32),
            "tail": (2.05, 0.0, 0.92),
            "roll_deg": 0.0,
            "parent": "CTRL_FifthWheel_ArticulateZ",
            "loc_limits_m": {"x": (0.0, 0.0), "y": (-0.32, 0.05), "z": (0.0, 0.0)},
        },
    ]

    arm_obj = geo.create_armature_rig(ARMATURE_NAME, bones_spec, coll, parent=root_obj)
    _add_copy_rot_y_constraint(arm_obj, "Tractor_Axle_Steer", "CTRL_Tractor_Wheels", 1.0)
    _add_copy_rot_y_constraint(arm_obj, "Tractor_Axle_Drive2", "CTRL_Tractor_Wheels", 1.0)
    _add_copy_rot_y_constraint(arm_obj, "Trailer_Axle_Rear", "CTRL_Trailer_Wheels", 1.0)

    # Especificaciones de los 18 neumáticos (OD = 1.04 m)
    steer_wheels = [(8.75, -1.04, 0.52, 0.31), (8.75, 1.04, 0.52, 0.31)]
    drive_front = [
        (4.90, -1.11, 0.52, 0.28), (4.90, -0.78, 0.52, 0.28),
        (4.90, 0.78, 0.52, 0.28), (4.90, 1.11, 0.52, 0.28),
    ]
    drive_rear = [
        (3.55, -1.11, 0.52, 0.28), (3.55, -0.78, 0.52, 0.28),
        (3.55, 0.78, 0.52, 0.28), (3.55, 1.11, 0.52, 0.28),
    ]
    trailer_front = [
        (-7.00, -1.11, 0.52, 0.28), (-7.00, -0.78, 0.52, 0.28),
        (-7.00, 0.78, 0.52, 0.28), (-7.00, 1.11, 0.52, 0.28),
    ]
    trailer_rear = [
        (-8.35, -1.11, 0.52, 0.28), (-8.35, -0.78, 0.52, 0.28),
        (-8.35, 0.78, 0.52, 0.28), (-8.35, 1.11, 0.52, 0.28),
    ]

    parts = [
        _build_tractor_chassis_drivetrain(mats, m, coll, arm_obj, detail),
        _build_tractor_sleeper_cab(mats, m, coll, arm_obj, detail),
        _build_wheel_set("MCH_39_Tractor_Wheels_Steer", steer_wheels, "Tractor_Axle_Steer", mats, m, coll, arm_obj, detail),
        _build_wheel_set("MCH_39_Tractor_Wheels_DriveFront", drive_front, "CTRL_Tractor_Wheels", mats, m, coll, arm_obj, detail),
        _build_wheel_set("MCH_39_Tractor_Wheels_DriveRear", drive_rear, "Tractor_Axle_Drive2", mats, m, coll, arm_obj, detail),
        _build_flatbed_trailer_deck(mats, m, coll, arm_obj, detail),
        _build_landing_gear_legs(mats, m, coll, arm_obj, detail),
        _build_wheel_set("MCH_39_Trailer_Wheels_Front", trailer_front, "CTRL_Trailer_Wheels", mats, m, coll, arm_obj, detail),
        _build_wheel_set("MCH_39_Trailer_Wheels_Rear", trailer_rear, "Trailer_Axle_Rear", mats, m, coll, arm_obj, detail),
        _build_coil_cradles_and_304l_coils(mats, m, coll, arm_obj, detail),
        _build_securement_chains_binders(mats, m, coll, arm_obj, detail),
    ]

    geo.ground_asset_to_z0(root_obj)
    pbr.deduplicate_materials(parts)
    for obj in parts:
        geo.ensure_mesh_uvs(obj, method="BOX", scale=0.5)

    bpy.context.view_layer.update()
    total_tris = sum(sum(max(1, len(p.vertices) - 2) for p in o.data.polygons) for o in parts)
    return coll, root_obj, total_tris


def export_webgl_glb(coll: bpy.types.Collection, glb_path: Path) -> Path:
    glb_path.parent.mkdir(parents=True, exist_ok=True)
    pbr.clamp_materials_for_webgl()

    for o in bpy.context.scene.objects:
        o.select_set(False)

    mesh_objs = [
        o for o in coll.all_objects
        if o.type == "MESH" and not o.hide_viewport and not o.hide_render
    ]
    bpy.context.view_layer.update()
    for o in mesh_objs:
        mw = o.matrix_world.copy()
        for mod in list(o.modifiers):
            if mod.type == "ARMATURE":
                o.modifiers.remove(mod)
        o.parent = None
        o.matrix_world = Matrix.Identity(4)
        o.data.transform(mw)
        o.data.update()
        o.select_set(True)
    if mesh_objs:
        bpy.context.view_layer.objects.active = mesh_objs[0]

    bpy.ops.export_scene.gltf(
        filepath=str(glb_path),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_materials="EXPORT",
    )
    return glb_path


def main() -> int:
    args = _parse_args(sys.argv)
    prof = args.profile.upper()

    blend_path = Path(config_paths.get_machinery_blend_path(ASSET_ID, FAMILY))
    glb_path = Path(config_paths.get_machinery_glb_path(ASSET_ID))
    spec_path = Path(config_paths.get_machinery_dossier_dir(ASSET_ID)) / "spec_3d.json"

    if prof in ("CINEMA", "BOTH"):
        coll, root, tris_b = build_asset(profile="CINEMA")
        bounds = geo.compute_hierarchy_bounds(root)
        blend_path.parent.mkdir(parents=True, exist_ok=True)
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
        print(
            f"[{ASSET_ID}][CINEMA] saved={blend_path} tris={tris_b} "
            f"bbox={tuple(round(v, 4) for v in bounds['size'])} min_z={bounds['min'][2]:.4f}"
        )
        if spec_path.is_file():
            rep = audit.audit_blend_against_spec(spec_path)
            if rep["status"] != "PASS":
                raise RuntimeError(f"Auditoría CINEMA FAIL para {ASSET_ID}: {rep['errors']}")
            print(f"[{ASSET_ID}][CINEMA] audit=PASS tris={rep['triangles_perfil_b']}")
            if args.render_sheet:
                sheet_out = audit.render_qa_contact_sheet(spec_path)
                print(f"[{ASSET_ID}][CINEMA] sheet={sheet_out}")

    if prof in ("WEBGL", "BOTH"):
        coll, root, tris_a = build_asset(profile="WEBGL")
        bounds = geo.compute_hierarchy_bounds(root)
        export_webgl_glb(coll, glb_path)
        print(
            f"[{ASSET_ID}][WEBGL] exported={glb_path} tris={tris_a} "
            f"bbox={tuple(round(v, 4) for v in bounds['size'])} min_z={bounds['min'][2]:.4f}"
        )
        v_res = validar_glb.inspect_glb(glb_path, max_triangles=60000)
        g_res = audit.verify_glb(glb_path, spec_path=spec_path if spec_path.is_file() else None, max_tris=60000)
        if v_res["status"] != "OK" or g_res["status"] != "PASS":
            raise RuntimeError(f"Validación GLB FAIL para {ASSET_ID}: validar={v_res}, verify={g_res['errors']}")
        print(f"[{ASSET_ID}][WEBGL] verify_glb=PASS tris={g_res['triangles']}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
