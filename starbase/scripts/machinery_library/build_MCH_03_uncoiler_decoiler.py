#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_03_uncoiler_decoiler.py
=================================
Generador paramétrico 100% original (Python/BMesh) en Blender 5.1.2 para
`MCH_03_uncoiler_decoiler` (Desenrollador hidráulico pesado de 25 t y carro portabobinas).

Especificaciones clave:
  - Envolvente nominal (pose reposo): 5.50 m (X) x 3.20 m (Y) x 2.80 m (Z), base Z = 0.000 m.
  - Mandril expansor de 4 segmentos: Ø 0.580 m colapsado -> Ø 0.640 m expandido, L = 2.000 m,
    línea de centro Z = 1.400 m; salida de mesa peladora en pass line Z = 1.210 m (-Y).
  - Rig `CTRL_Empty`: `CTRL_Mandrel_Rotate`, `CTRL_Mandrel_Expand` (con restricciones `TRANSFORM`
    sobre los 4 segmentos), `CTRL_CoilCar_TravelX` (carrera 1.85 m) y `CTRL_Snubber_Arm`.
  - Doble perfil: `--profile CINEMA|WEBGL|BOTH` (por defecto `BOTH`).
"""

from __future__ import annotations

import argparse
import math
import sys
sys.dont_write_bytecode = True
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

_THIS_DIR = Path(__file__).resolve().parent
_SCRIPTS_DIR = _THIS_DIR.parent
for _p in (str(_SCRIPTS_DIR), str(_THIS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import audit_machinery_asset as audit  # noqa: E402
import config_paths  # noqa: E402
import machinery_geo_utils as geo  # noqa: E402
import machinery_pbr_kit as pbr  # noqa: E402

_VALIDAR_DIR = (
    Path(config_paths.PROJECT_ROOT)
    / ".agents"
    / "skills"
    / "starbase-3d-pipeline"
    / "scripts"
)
if str(_VALIDAR_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDAR_DIR))
import validar_glb  # noqa: E402

ASSET_ID = "MCH_03_uncoiler_decoiler"
FAMILY = "W1"
UV_SCALE = 0.5

# Cotas geométricas canónicas (m)
MANDREL_AXIS_Y = 0.000
MANDREL_AXIS_Z = 1.400
MANDREL_PIVOT_X = -0.820
MANDREL_X0 = -0.800
MANDREL_X1 = 1.200  # Longitud útil de tambor = 2.000 m
MANDREL_R_COLLAPSED = 0.290  # OD = 0.580 m (< 0.620 m ojo MCH_01)
MANDREL_R_INNER = 0.220
MANDREL_EXPAND_RADIAL = 0.030  # OD expandido = 0.640 m (>= 0.620 m)
PASS_LINE_Z = 1.210
COILCAR_PIVOT_X = 2.050
COILCAR_PIVOT_Z = 0.140
SNUBBER_PIVOT = (0.200, 0.920, 2.280)


@dataclass(frozen=True)
class LODParams:
    cyl_segs: int
    drum_segs: int
    leaf_arc_segs: int
    gear_teeth: int
    bevel_seg: int
    hose_len_segs: int
    hose_rad_segs: int
    drag_pitch: float
    detail_bolts: bool


def _get_lod(is_cinema: bool) -> LODParams:
    if is_cinema:
        return LODParams(
            cyl_segs=22,
            drum_segs=44,
            leaf_arc_segs=14,
            gear_teeth=28,
            bevel_seg=2,
            hose_len_segs=16,
            hose_rad_segs=10,
            drag_pitch=0.072,
            detail_bolts=True,
        )
    return LODParams(
        cyl_segs=12,
        drum_segs=26,
        leaf_arc_segs=8,
        gear_teeth=18,
        bevel_seg=1,
        hose_len_segs=10,
        hose_rad_segs=6,
        drag_pitch=0.105,
        detail_bolts=False,
    )


def _build_materials(profile: str) -> Tuple[List[bpy.types.Material], Dict[str, int]]:
    base = pbr.build_machinery_materials(profile=profile)
    uncoiler_blue = pbr.make_industrial_paint_mat(
        "MCH_Mat_Uncoiler_Blue",
        hex_color="#1D446B",
        metallic=0.12,
        rough_min=0.34,
        rough_max=0.48,
        coat_weight=0.25,
        profile=profile,
    )
    uhmw_blue = pbr.make_organic_workshop_mat(
        "MCH_Mat_UHMW_Blue",
        hex_color="#185C8A",
        roughness=0.58,
        bump_scale=28.0,
        bump_strength=0.03,
        profile=profile,
    )
    mat_map = {
        "uncoiler_blue": uncoiler_blue,
        "spacex_slate": base["spacex_slate"],
        "caution_yellow": base["caution_yellow"],
        "structural_steel": base["structural_steel"],
        "cast_iron": base["cast_iron"],
        "chrome_rod": base["chrome_rod"],
        "steel_304l": base["steel_304l"],
        "brass": base["brass"],
        "uhmw_blue": uhmw_blue,
        "rubber_hose": base["rubber_hose"],
        "rubber_tire": base["rubber_tire"],
        "foam_dark": base["foam_dark"],
        "safety_red": base["safety_red"],
        "hazard_stripes": base["hazard_stripes"],
        "wll_plate": base["wll_plate"],
        "safety_sign": base["safety_sign"],
        "hmi_screen": base["hmi_screen"],
        "led_green": base["led_green"],
        "led_amber": base["led_amber"],
        "cab_glass": base["cab_glass"],
    }
    keys = list(mat_map.keys())
    return [mat_map[k] for k in keys], {k: i for i, k in enumerate(keys)}


def _parent_to_ctrl_preserving_world(
    obj: bpy.types.Object,
    ctrl_obj: bpy.types.Object,
) -> None:
    bpy.context.view_layer.update()
    ctrl_world = ctrl_obj.matrix_world.translation.copy()
    obj.parent = ctrl_obj
    obj.matrix_parent_inverse = Matrix.Identity(4)
    obj.location = (-ctrl_world.x, -ctrl_world.y, -ctrl_world.z)


def _add_ctrl_limits(
    ctrl_obj: bpy.types.Object,
    loc_limits: Dict[str, Tuple[float, float]] | None = None,
    rot_limits_deg: Dict[str, Tuple[float, float]] | None = None,
) -> None:
    if loc_limits:
        con = ctrl_obj.constraints.new(type="LIMIT_LOCATION")
        con.owner_space = "LOCAL"
        for ax in ("x", "y", "z"):
            lo, hi = loc_limits.get(ax, (0.0, 0.0))
            setattr(con, f"use_min_{ax}", True)
            setattr(con, f"use_max_{ax}", True)
            setattr(con, f"min_{ax}", float(lo))
            setattr(con, f"max_{ax}", float(hi))
    if rot_limits_deg:
        con = ctrl_obj.constraints.new(type="LIMIT_ROTATION")
        con.owner_space = "LOCAL"
        for ax in ("x", "y", "z"):
            lo, hi = rot_limits_deg.get(ax, (0.0, 0.0))
            setattr(con, f"use_limit_{ax}", True)
            setattr(con, f"min_{ax}", math.radians(float(lo)))
            setattr(con, f"max_{ax}", math.radians(float(hi)))


def _recalc_bm_faces(bm: bmesh.types.BMesh, faces: List[bmesh.types.BMFace], mat_idx: int) -> None:
    for f in faces:
        if f.is_valid:
            f.material_index = mat_idx
    bmesh.ops.recalc_face_normals(bm, faces=[f for f in faces if f.is_valid])


def _add_hollow_ring_x(
    bm: bmesh.types.BMesh,
    center: Tuple[float, float, float],
    outer_r: float,
    inner_r: float,
    length_x: float,
    segs: int,
    mat_idx: int,
) -> List[bmesh.types.BMFace]:
    cx, cy, cz = center
    hx = 0.5 * length_x
    x0, x1 = cx - hx, cx + hx
    o0, o1, i0, i1 = [], [], [], []
    for k in range(segs):
        ang = (2.0 * math.pi * k) / segs
        ca, sa = math.cos(ang), math.sin(ang)
        o0.append(bm.verts.new((x0, cy + outer_r * ca, cz + outer_r * sa)))
        o1.append(bm.verts.new((x1, cy + outer_r * ca, cz + outer_r * sa)))
        i0.append(bm.verts.new((x0, cy + inner_r * ca, cz + inner_r * sa)))
        i1.append(bm.verts.new((x1, cy + inner_r * ca, cz + inner_r * sa)))
    faces: List[bmesh.types.BMFace] = []
    for k in range(segs):
        nk = (k + 1) % segs
        faces.append(bm.faces.new((o0[k], o0[nk], o1[nk], o1[k])))
        faces.append(bm.faces.new((i0[nk], i0[k], i1[k], i1[nk])))
        faces.append(bm.faces.new((o1[k], o1[nk], i1[nk], i1[k])))
        faces.append(bm.faces.new((o0[nk], o0[k], i0[k], i0[nk])))
    _recalc_bm_faces(bm, faces, mat_idx)
    return faces


def _add_rail_wheel_x(
    bm: bmesh.types.BMesh,
    center: Tuple[float, float, float],
    tread_r: float,
    flange_r: float,
    width_y: float,
    segs: int,
    mats: Dict[str, int],
) -> None:
    """Rueda ferroviaria acanalada sobre rail en X (eje de rotación Y)."""
    cx, cy, cz = center
    # Banda de rodadura principal
    geo.add_cylinder_between(
        bm,
        (cx, cy - 0.5 * width_y, cz),
        (cx, cy + 0.5 * width_y, cz),
        r0=tread_r,
        segs=segs,
        bevel_caps=0.005,
        mat_idx=mats["structural_steel"],
    )
    # Pestañas laterales de guiado
    fl_w = 0.018
    for sgn in (-1.0, 1.0):
        yc = cy + sgn * (0.5 * width_y - 0.5 * fl_w)
        geo.add_cylinder_between(
            bm,
            (cx, yc - 0.5 * fl_w, cz),
            (cx, yc + 0.5 * fl_w, cz),
            r0=flange_r,
            segs=segs,
            bevel_caps=0.003,
            mat_idx=mats["cast_iron"],
        )
    # Cubo central y tapa empernada
    geo.add_cylinder_between(
        bm,
        (cx, cy - 0.5 * width_y - 0.025, cz),
        (cx, cy + 0.5 * width_y + 0.025, cz),
        r0=tread_r * 0.42,
        segs=max(10, segs // 2),
        bevel_caps=0.004,
        mat_idx=mats["cast_iron"],
    )


def _add_curved_mandrel_leaf(
    bm: bmesh.types.BMesh,
    x0_local: float,
    x1_local: float,
    theta_center_deg: float,
    arc_deg: float,
    r_inner: float,
    r_outer: float,
    segs_arc: int,
    mat_body_idx: int,
    mat_wear_idx: int,
    with_gripper_bar: bool = False,
    mat_grip_idx: int = 0,
    detail_bolts: bool = True,
) -> None:
    """Construye un segmento curvo cerrado del mandril en coordenadas locales de CTRL_Mandrel_Rotate."""
    a0 = math.radians(theta_center_deg - 0.5 * arc_deg)
    a1 = math.radians(theta_center_deg + 0.5 * arc_deg)
    taper_len = 0.055
    xm = x1_local - taper_len
    r_tip_out = r_outer - 0.014

    # Anillos axiales: x0_local -> xm (cuerpo recto), xm -> x1_local (chaflán guía entrada bobina)
    ring_specs = [
        (x0_local, r_inner, r_outer),
        (xm, r_inner, r_outer),
        (x1_local, r_inner, r_tip_out),
    ]
    rings: List[Tuple[List[bmesh.types.BMVert], List[bmesh.types.BMVert]]] = []
    for xr, ri, ro in ring_specs:
        v_in, v_out = [], []
        for i in range(segs_arc + 1):
            a = a0 + (a1 - a0) * (i / segs_arc)
            ca, sa = math.cos(a), math.sin(a)
            v_in.append(bm.verts.new((xr, ri * ca, ri * sa)))
            v_out.append(bm.verts.new((xr, ro * ca, ro * sa)))
        rings.append((v_in, v_out))

    faces: List[bmesh.types.BMFace] = []
    # Tapas extremas en x0 y x1
    for i in range(segs_arc):
        faces.append(bm.faces.new((rings[0][0][i + 1], rings[0][0][i], rings[0][1][i], rings[0][1][i + 1])))
        faces.append(bm.faces.new((rings[-1][0][i], rings[-1][0][i + 1], rings[-1][1][i + 1], rings[-1][1][i])))

    # Caras cilíndricas interior/exterior y flancos laterales
    for r_idx in range(len(rings) - 1):
        in_a, out_a = rings[r_idx]
        in_b, out_b = rings[r_idx + 1]
        for i in range(segs_arc):
            faces.append(bm.faces.new((out_a[i], out_a[i + 1], out_b[i + 1], out_b[i])))
            faces.append(bm.faces.new((in_a[i + 1], in_a[i], in_b[i], in_b[i + 1])))
        # Bordes radiales laterales (i=0 e i=segs_arc)
        faces.append(bm.faces.new((in_a[0], out_a[0], out_b[0], in_b[0])))
        faces.append(bm.faces.new((out_a[-1], in_a[-1], in_b[-1], out_b[-1])))

    _recalc_bm_faces(bm, faces, mat_body_idx)

    # Tiras de desgaste axiales fresadas (sobresalen 3 mm manteniendo R_max = r_outer)
    # Construidas con radio base r_outer - 0.002 hasta r_outer para marcar contraste de mecanizado
    x_len = xm - x0_local - 0.06
    xc = 0.5 * (x0_local + xm)
    for rel_deg in (-26.0, 0.0, 26.0):
        ang = math.radians(theta_center_deg + rel_deg)
        ca, sa = math.cos(ang), math.sin(ang)
        rc = r_outer - 0.004
        geo.add_beveled_box(
            bm,
            center=(xc, rc * ca, rc * sa),
            dims=(x_len, 0.036, 0.010),
            rot_euler=(ang - 0.5 * math.pi, 0.0, 0.0),
            bevel_width=0.002,
            bevel_segments=1,
            mat_idx=mat_wear_idx,
        )

    # Mordaza dentada superior para sujeción de punta de chapa 304L
    if with_gripper_bar:
        ang_g = math.radians(theta_center_deg + 14.0)
        cg, sg = math.cos(ang_g), math.sin(ang_g)
        rg = r_outer - 0.006
        geo.add_beveled_box(
            bm,
            center=(xc, rg * cg, rg * sg),
            dims=(x_len - 0.06, 0.044, 0.016),
            rot_euler=(ang_g - 0.5 * math.pi, 0.0, 0.0),
            bevel_width=0.002,
            bevel_segments=1,
            mat_idx=mat_grip_idx,
        )
        if detail_bolts:
            for kb in range(8):
                bx = x0_local + 0.16 + kb * ((x_len - 0.20) / 7.0)
                geo.add_hex_bolt(
                    bm,
                    (bx, (r_outer - 0.001) * cg, (r_outer - 0.001) * sg),
                    normal=(0.0, cg, sg),
                    bolt_radius=0.008,
                    head_height=0.007,
                    with_washer=True,
                    mat_idx=mat_wear_idx,
                )
    elif detail_bolts:
        # Pernos de anclaje en la tira central de desgaste
        ang_c = math.radians(theta_center_deg)
        cc, sc = math.cos(ang_c), math.sin(ang_c)
        for kb in range(6):
            bx = x0_local + 0.18 + kb * ((x_len - 0.24) / 5.0)
            geo.add_hex_bolt(
                bm,
                (bx, (r_outer + 0.001) * cc, (r_outer + 0.001) * sc),
                normal=(0.0, cc, sc),
                bolt_radius=0.007,
                head_height=0.006,
                with_washer=False,
                mat_idx=mat_grip_idx,
            )


def _build_base_gearbox_peeler(
    lod: LODParams,
    mats: Dict[str, int],
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    root: bpy.types.Object,
) -> bpy.types.Object:
    """Bastidor soldado, caja reductora helicoidal, freno, motor TEFC, overarm y mesa peladora (Z_pass=1.21m)."""
    bm = bmesh.new()

    # 1) Bancada principal soldada (X = -2.750 .. +1.640, Z = 0.000 .. 0.160)
    # Patas / placas de anclaje en Z = 0.000..0.025
    anchor_xs = (-2.64, -1.85, -0.95, 0.35, 1.50)
    for ax in anchor_xs:
        for ay in (-0.82, 0.82):
            geo.add_beveled_box(
                bm, center=(ax, ay, 0.012), dims=(0.20, 0.22, 0.024),
                bevel_width=0.003, bevel_segments=1, mat_idx=mats["cast_iron"],
            )
            if lod.detail_bolts:
                for bx in (-0.06, 0.06):
                    for by in (-0.06, 0.06):
                        geo.add_hex_bolt(
                            bm, (ax + bx, ay + by, 0.024), normal=(0, 0, 1),
                            bolt_radius=0.012, head_height=0.010, mat_idx=mats["steel_304l"],
                        )

    # Largueros longitudinales en I (Y = ±0.78)
    for sy in (-0.78, 0.78):
        geo.add_structural_beam(
            bm, (-2.735, sy, 0.092), (1.620, sy, 0.092),
            profile="I", height=0.140, width=0.140, web_t=0.014, flange_t=0.018,
            bevel_width=0.002, mat_idx=mats["spacex_slate"],
        )
    # Tope frontal izquierdo exacto en X = -2.750 m
    geo.add_beveled_box(
        bm, center=(-2.742, 0.0, 0.092), dims=(0.016, 1.72, 0.145),
        bevel_width=0.003, bevel_segments=1, mat_idx=mats["hazard_stripes"],
    )
    # Travesaños transversales en I (con hueco central para raíles del carro en Y=[-0.50,+0.50])
    for tx in (-2.55, -1.95, -1.35, -0.84):
        geo.add_structural_beam(
            bm, (tx, -0.82, 0.092), (tx, 0.82, 0.092),
            profile="I", height=0.136, width=0.120, web_t=0.012, flange_t=0.016,
            bevel_width=0.002, mat_idx=mats["spacex_slate"],
        )
    # Cubierta superior de bancada zona reductor
    geo.add_beveled_box(
        bm, center=(-1.68, 0.0, 0.172), dims=(1.94, 1.72, 0.028),
        bevel_width=0.004, bevel_segments=lod.bevel_seg, mat_idx=mats["spacex_slate"],
    )

    # 2) Pedestal y caja reductora helicoidal (X = -2.44 .. -0.82, Z = 0.186 .. 1.92)
    geo.add_beveled_box(
        bm, center=(-1.62, 0.0, 0.62), dims=(1.54, 1.48, 0.86),
        bevel_width=0.014, bevel_segments=lod.bevel_seg, mat_idx=mats["uncoiler_blue"],
    )
    # Cárter superior redondeado del eje principal del mandril (Z=1.05..1.90)
    geo.add_beveled_box(
        bm, center=(-1.56, 0.0, 1.45), dims=(1.42, 1.24, 0.86),
        bevel_width=0.016, bevel_segments=lod.bevel_seg, mat_idx=mats["uncoiler_blue"],
    )
    # Costillas verticales estructurales exteriores del reductor
    for rx in (-2.28, -1.92, -1.56, -1.20, -0.88):
        for sy in (-0.75, 0.75):
            geo.add_beveled_box(
                bm, center=(rx, sy, 0.62), dims=(0.042, 0.06, 0.80),
                bevel_width=0.004, bevel_segments=1, mat_idx=mats["spacex_slate"],
            )
    # Tapa superior de inspección con anillo de pernos
    geo.add_beveled_box(
        bm, center=(-1.56, 0.0, 1.90), dims=(1.10, 0.92, 0.045),
        bevel_width=0.006, bevel_segments=1, mat_idx=mats["structural_steel"],
    )
    geo.add_flanged_bolt_ring(
        bm, center=(-1.56, 0.0, 1.93), normal=(0, 0, 1),
        flange_od=0.46, flange_id=0.22, flange_thick=0.028, pcd=0.38,
        bolt_count=10 if lod.detail_bolts else 6, bolt_radius=0.011,
        add_nuts=False, segs_ring=lod.cyl_segs,
        mat_flange_idx=mats["cast_iron"], mat_bolt_idx=mats["steel_304l"],
    )

    # Rodamiento principal delantero del mandril (X = -0.82, Z = 1.40)
    geo.add_flanged_bolt_ring(
        bm, center=(-0.82, 0.0, MANDREL_AXIS_Z), normal=(1, 0, 0),
        flange_od=0.72, flange_id=0.36, flange_thick=0.070, pcd=0.60,
        bolt_count=16 if lod.detail_bolts else 8, bolt_radius=0.013,
        add_nuts=False, segs_ring=lod.cyl_segs,
        mat_flange_idx=mats["cast_iron"], mat_bolt_idx=mats["steel_304l"],
    )
    # Tapas circulares de inspección en cara frontal (-Y) del reductor
    for cx_cov, cz_cov, od_c in ((-1.24, 0.76, 0.56), (-1.92, 0.68, 0.44)):
        geo.add_flanged_bolt_ring(
            bm, center=(cx_cov, -0.74, cz_cov), normal=(0, -1, 0),
            flange_od=od_c, flange_id=od_c * 0.40, flange_thick=0.036, pcd=od_c * 0.80,
            bolt_count=12 if lod.detail_bolts else 6, bolt_radius=0.010,
            add_nuts=False, segs_ring=lod.cyl_segs,
            mat_flange_idx=mats["cast_iron"], mat_bolt_idx=mats["steel_304l"],
        )
    # Mirilla de nivel de aceite y tapones de latón en cara frontal (-Y)
    geo.add_cylinder_between(
        bm, (-1.62, -0.745, 0.52), (-1.62, -0.775, 0.52), r0=0.045, segs=12,
        bevel_caps=0.004, mat_idx=mats["brass"],
    )
    geo.add_cylinder_between(
        bm, (-1.62, -0.770, 0.52), (-1.62, -0.785, 0.52), r0=0.028, segs=12,
        mat_idx=mats["cab_glass"],
    )
    # 4 orejetas superiores de izado en el reductor
    for lx in (-2.18, -0.96):
        for ly in (-0.54, 0.54):
            geo.add_beveled_box(
                bm, center=(lx, ly, 1.98), dims=(0.11, 0.036, 0.14),
                bevel_width=0.005, bevel_segments=1, mat_idx=mats["caution_yellow"],
            )
            geo.add_cylinder_between(
                bm, (lx, ly - 0.028, 2.01), (lx, ly + 0.028, 2.01),
                r0=0.020, segs=10, mat_idx=mats["chrome_rod"],
            )

    # Placas WLL 25T y advertencia de seguridad en cara -Y
    geo.add_beveled_box(
        bm, center=(-1.56, -0.635, 1.56), dims=(0.36, 0.012, 0.22),
        bevel_width=0.002, bevel_segments=1, mat_idx=mats["wll_plate"],
    )
    geo.add_beveled_box(
        bm, center=(-1.14, -0.635, 1.56), dims=(0.24, 0.012, 0.18),
        bevel_width=0.002, bevel_segments=1, mat_idx=mats["safety_sign"],
    )

    # 3) Motor eléctrico TEFC aletado + freno de disco neumático + unión rotativa trasera (X = -2.72 .. -2.15)
    # Motor paralelo en Y = -0.34, Z = 1.38
    geo.add_cylinder_between(
        bm, (-2.68, -0.34, 1.38), (-2.26, -0.34, 1.38), r0=0.21, segs=lod.cyl_segs,
        bevel_caps=0.012, mat_idx=mats["spacex_slate"],
    )
    # Aletas radiales del motor TEFC
    n_fins = 12 if lod.detail_bolts else 8
    for kf in range(n_fins):
        ang = (2.0 * math.pi * kf) / n_fins
        fy = -0.34 + 0.212 * math.cos(ang)
        fz = 1.38 + 0.212 * math.sin(ang)
        geo.add_beveled_box(
            bm, center=(-2.46, fy, fz), dims=(0.34, 0.014, 0.014),
            rot_euler=(ang, 0.0, 0.0), bevel_width=0.002, bevel_segments=1,
            mat_idx=mats["structural_steel"],
        )
    # Caja de bornes superior del motor y tapa ventilador trasera
    geo.add_beveled_box(
        bm, center=(-2.42, -0.34, 1.63), dims=(0.14, 0.14, 0.10),
        bevel_width=0.006, bevel_segments=1, mat_idx=mats["cast_iron"],
    )
    geo.add_cylinder_between(
        bm, (-2.72, -0.34, 1.38), (-2.66, -0.34, 1.38), r0=0.195, segs=lod.cyl_segs,
        bevel_caps=0.010, mat_idx=mats["structural_steel"],
    )

    # Freno de disco neumático en eje intermedio (Y = +0.26, Z = 1.38)
    geo.add_cylinder_between(
        bm, (-2.56, 0.26, 1.38), (-2.51, 0.26, 1.38), r0=0.23, segs=lod.cyl_segs,
        bevel_caps=0.004, mat_idx=mats["steel_304l"],
    )
    geo.add_cylinder_between(
        bm, (-2.51, 0.26, 1.38), (-2.26, 0.26, 1.38), r0=0.09, segs=12,
        mat_idx=mats["cast_iron"],
    )
    for sz_cal in (1.16, 1.60):
        geo.add_beveled_box(
            bm, center=(-2.535, 0.26, sz_cal), dims=(0.13, 0.16, 0.12),
            bevel_width=0.006, bevel_segments=1, mat_idx=mats["safety_red"],
        )

    # Unión rotativa hidráulica trasera en eje del mandril (X = -2.48 .. -2.26, Y = 0, Z = 1.40)
    geo.add_cylinder_between(
        bm, (-2.48, 0.0, MANDREL_AXIS_Z), (-2.26, 0.0, MANDREL_AXIS_Z), r0=0.095, segs=14,
        bevel_caps=0.006, mat_idx=mats["cast_iron"],
    )
    for px_port in (-2.44, -2.35):
        geo.add_cylinder_between(
            bm, (px_port, 0.06, MANDREL_AXIS_Z + 0.05), (px_port, 0.14, MANDREL_AXIS_Z + 0.08),
            r0=0.020, segs=6, bevel_caps=0.002, mat_idx=mats["brass"],
        )

    # 4) Brazo contrapunta abatible exterior (Outboard Overarm, X = +1.22 .. +1.62)
    # Columna soporte fija en +Y/+X sobre extensión de bancada
    geo.add_structural_beam(
        bm, (1.46, 0.78, 0.16), (1.46, 0.78, 1.56),
        profile="I", height=0.22, width=0.18, web_t=0.014, flange_t=0.018,
        bevel_width=0.003, mat_idx=mats["spacex_slate"],
    )
    # Puntal diagonal de refuerzo
    geo.add_structural_beam(
        bm, (1.46, 0.78, 0.96), (0.85, 0.78, 0.16),
        profile="RHS", height=0.12, width=0.12, web_t=0.012,
        bevel_width=0.002, mat_idx=mats["spacex_slate"],
    )
    # Brazo horizontal en voladizo hacia eje del mandril (Y = +0.78 -> -0.14, Z = 1.40)
    geo.add_structural_beam(
        bm, (1.46, 0.84, MANDREL_AXIS_Z), (1.46, -0.10, MANDREL_AXIS_Z),
        profile="RHS", height=0.22, width=0.18, web_t=0.016,
        bevel_width=0.004, mat_idx=mats["uncoiler_blue"],
    )
    # Tapa frontal biselada y banda de peligro en punta del contrapunta
    geo.add_beveled_box(
        bm, center=(1.46, -0.13, MANDREL_AXIS_Z), dims=(0.17, 0.06, 0.21),
        bevel_width=0.008, bevel_segments=1, mat_idx=mats["hazard_stripes"],
    )
    # Pasador superior de bloqueo y asa cromada del contrapunta
    geo.add_cylinder_between(
        bm, (1.36, 0.0, MANDREL_AXIS_Z + 0.14), (1.36, 0.0, MANDREL_AXIS_Z + 0.25),
        r0=0.022, segs=10, bevel_caps=0.004, mat_idx=mats["safety_red"],
    )
    # Alojamiento de rodamiento receptor (X = 1.24..1.48)
    geo.add_flanged_bolt_ring(
        bm, center=(1.36, 0.0, MANDREL_AXIS_Z), normal=(1, 0, 0),
        flange_od=0.38, flange_id=0.18, flange_thick=0.16, pcd=0.30,
        bolt_count=8 if lod.detail_bolts else 6, bolt_radius=0.010,
        add_nuts=False, segs_ring=lod.cyl_segs,
        mat_flange_idx=mats["cast_iron"], mat_bolt_idx=mats["steel_304l"],
    )
    # Cilindro hidráulico basculante del contrapunta
    geo.add_hydraulic_cylinder(
        bm, (1.52, 0.68, 0.56), (1.52, 0.34, 1.32),
        bore_radius=0.048, rod_radius=0.028, segs=max(10, lod.cyl_segs - 4),
        mat_barrel_idx=mats["caution_yellow"], mat_rod_idx=mats["chrome_rod"],
        mat_collar_idx=mats["cast_iron"], mat_brass_idx=mats["brass"],
    )

    # 5) Mástil fijo del brazo pisador (+Y = +0.92, X = +0.20, Z = 0.16 .. 2.38)
    geo.add_structural_beam(
        bm, (0.20, 0.92, 0.16), (0.20, 0.92, 2.38),
        profile="I", height=0.28, width=0.22, web_t=0.016, flange_t=0.022,
        bevel_width=0.003, mat_idx=mats["spacex_slate"],
    )
    # Cartelas y tirante al reductor
    geo.add_structural_beam(
        bm, (0.20, 0.92, 1.78), (-0.88, 0.58, 1.78),
        profile="RHS", height=0.14, width=0.14, web_t=0.012,
        bevel_width=0.002, mat_idx=mats["spacex_slate"],
    )
    # Orejetas pivote superiores para CTRL_Snubber_Arm (X=0.20, Y=0.92, Z=2.28)
    for sx_lug in (-0.16, 0.16):
        geo.add_beveled_box(
            bm, center=(0.20 + sx_lug, 0.92, 2.28), dims=(0.045, 0.24, 0.26),
            bevel_width=0.005, bevel_segments=1, mat_idx=mats["cast_iron"],
        )
    geo.add_cylinder_between(
        bm, (-0.02, 0.92, 2.28), (0.42, 0.92, 2.28), r0=0.042, segs=14,
        bevel_caps=0.004, mat_idx=mats["chrome_rod"],
    )

    # 6) Mesa peladora hidráulica y espátula de enhebrado (-Y = -1.600 .. -0.96, pass line Z = 1.210 m)
    # Pedestales de apoyo en suelo (Z = 0.000 .. 0.96)
    for px_p in (-0.64, 1.04):
        geo.add_beveled_box(
            bm, center=(px_p, -1.26, 0.015), dims=(0.28, 0.44, 0.030),
            bevel_width=0.004, bevel_segments=1, mat_idx=mats["cast_iron"],
        )
        geo.add_structural_beam(
            bm, (px_p, -1.26, 0.030), (px_p, -1.26, 0.980),
            profile="I", height=0.20, width=0.16, web_t=0.014, flange_t=0.018,
            bevel_width=0.002, mat_idx=mats["spacex_slate"],
        )
        # Cilindro inclinador de mesa peladora
        geo.add_hydraulic_cylinder(
            bm, (px_p, -1.04, 0.26), (px_p, -1.38, 1.02),
            bore_radius=0.052, rod_radius=0.030, segs=max(10, lod.cyl_segs - 4),
            mat_barrel_idx=mats["caution_yellow"], mat_rod_idx=mats["chrome_rod"],
            mat_collar_idx=mats["cast_iron"], mat_brass_idx=mats["brass"],
        )

    # Bastidor principal de mesa peladora (X = -0.74 .. +1.14, Y = -1.56 .. -0.96, superficie superior Z = 1.210)
    geo.add_beveled_box(
        bm, center=(0.20, -1.26, 1.075), dims=(1.90, 0.56, 0.19),
        bevel_width=0.008, bevel_segments=lod.bevel_seg, mat_idx=mats["uncoiler_blue"],
    )
    # Patines de desgaste UHMW-PE azul sobre mesa peladora (top en Z = 1.210 m)
    for kx in range(5):
        px_u = -0.60 + kx * 0.40
        geo.add_beveled_box(
            bm, center=(px_u, -1.26, 1.190), dims=(0.16, 0.52, 0.040),
            bevel_width=0.004, bevel_segments=1, mat_idx=mats["uhmw_blue"],
        )
    # Rodillo guía de salida en -Y exacto (Y = -1.555, borde en Y = -1.600, top Z = 1.210)
    geo.add_cylinder_between(
        bm, (-0.72, -1.545, PASS_LINE_Z - 0.055), (1.12, -1.545, PASS_LINE_Z - 0.055),
        r0=0.055, segs=lod.cyl_segs, bevel_caps=0.004, mat_idx=mats["chrome_rod"],
    )
    # Soportes de rodamiento del rodillo de salida (Y_min = -1.600)
    for px_b in (-0.75, 1.15):
        geo.add_beveled_box(
            bm, center=(px_b, -1.545, PASS_LINE_Z - 0.055), dims=(0.06, 0.110, 0.14),
            bevel_width=0.004, bevel_segments=1, mat_idx=mats["cast_iron"],
        )
    # Espátula de pelado en bronce/acero hacia la bobina (Y = -0.98 .. -0.84)
    geo.add_beveled_box(
        bm, center=(0.20, -0.92, 1.20), dims=(1.76, 0.18, 0.022),
        rot_euler=(math.radians(8.0), 0.0, 0.0), bevel_width=0.003, bevel_segments=1,
        mat_idx=mats["brass"],
    )

    return geo.finish_bmesh_to_object(
        "MCH_03_Base_Gearbox_Peeler",
        bm,
        mat_list,
        coll,
        parent=root,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )


def _build_mandrel_assembly(
    lod: LODParams,
    mats: Dict[str, int],
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    root: bpy.types.Object,
) -> Tuple[bpy.types.Object, bpy.types.Object, List[bpy.types.Object]]:
    """Mandril expansor de 4 segmentos (Ø 0.580 -> 0.640 m) con CTRL_Mandrel_Rotate y CTRL_Mandrel_Expand."""
    ctrl_rot = geo.create_ctrl_empty(
        "CTRL_Mandrel_Rotate",
        location=(MANDREL_PIVOT_X, MANDREL_AXIS_Y, MANDREL_AXIS_Z),
        coll=coll,
        parent=root,
        display_type="ARROWS",
        size=0.45,
    )
    _add_ctrl_limits(ctrl_rot, rot_limits_deg={"x": (-360.0, 360.0)})

    ctrl_exp = geo.create_ctrl_empty(
        "CTRL_Mandrel_Expand",
        location=(0.0, 0.0, 0.0),
        coll=coll,
        parent=ctrl_rot,
        display_type="SINGLE_ARROW",
        size=0.35,
    )
    _add_ctrl_limits(ctrl_exp, loc_limits={"x": (0.0, 0.12)})

    # 1) Eje hueco principal, disco tope Ø 1.10 m y 4 brazos retenedores (parent = ctrl_rot)
    bm_shaft = bmesh.new()
    # Eje principal X_world = -0.82 .. +1.34 => X_local = 0.00 .. +2.16
    _add_hollow_ring_x(
        bm_shaft, (1.02, 0.0, 0.0), outer_r=0.170, inner_r=0.085,
        length_x=2.04, segs=lod.cyl_segs, mat_idx=mats["structural_steel"],
    )
    # Muñón frontal de acoplamiento al contrapunta (X_local = 2.02 .. 2.24)
    geo.add_cylinder_between(
        bm_shaft, (2.00, 0.0, 0.0), (2.22, 0.0, 0.0), r0=0.088, segs=lod.cyl_segs,
        bevel_caps=0.008, mat_idx=mats["chrome_rod"],
    )
    # Disco tope posterior (backstop disc Ø 1.10 m en X_world = -0.78 => X_local = 0.04)
    _add_hollow_ring_x(
        bm_shaft, (0.04, 0.0, 0.0), outer_r=0.55, inner_r=0.17,
        length_x=0.045, segs=lod.drum_segs, mat_idx=mats["spacex_slate"],
    )
    # 4 brazos retenedores radiales de bobina en X_local = 0.06
    for k in range(4):
        ang = math.radians(45.0 + 90.0 * k)
        ca, sa = math.cos(ang), math.sin(ang)
        geo.add_beveled_box(
            bm_shaft,
            center=(0.065, 0.42 * ca, 0.42 * sa),
            dims=(0.042, 0.095, 0.48),
            rot_euler=(ang - 0.5 * math.pi, 0.0, 0.0),
            bevel_width=0.004, bevel_segments=1, mat_idx=mats["caution_yellow"],
        )
        geo.add_beveled_box(
            bm_shaft,
            center=(0.065, 0.62 * ca, 0.62 * sa),
            dims=(0.046, 0.100, 0.10),
            rot_euler=(ang - 0.5 * math.pi, 0.0, 0.0),
            bevel_width=0.003, bevel_segments=1, mat_idx=mats["hazard_stripes"],
        )

    geo.finish_bmesh_to_object(
        "MCH_03_Mandrel_Shaft_Backstop",
        bm_shaft,
        mat_list,
        coll,
        parent=ctrl_rot,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )

    # 2) Barra de tracción y 3 conos de cuña a 14° (parent = ctrl_exp)
    bm_wedge = bmesh.new()
    geo.add_cylinder_between(
        bm_wedge, (-0.12, 0.0, 0.0), (2.02, 0.0, 0.0), r0=0.062, segs=max(10, lod.cyl_segs // 2),
        bevel_caps=0.004, mat_idx=mats["chrome_rod"],
    )
    for wx in (0.32, 1.02, 1.72):
        geo.add_cylinder_between(
            bm_wedge, (wx - 0.11, 0.0, 0.0), (wx + 0.11, 0.0, 0.0),
            r0=0.175, r1=0.228, segs=lod.cyl_segs, bevel_caps=0.004, mat_idx=mats["brass"],
        )
    geo.finish_bmesh_to_object(
        "MCH_03_Mandrel_PullRod_Wedges",
        bm_wedge,
        mat_list,
        coll,
        parent=ctrl_exp,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )

    # 3) 4 Segmentos curvos del mandril (84° c/u, L = 2.000 m, X_local = 0.02..2.02)
    # Con restricciones TRANSFORM locales desde CTRL_Mandrel_Expand.location.x [0..0.12] -> ±0.030 m
    leaf_specs = [
        ("MCH_03_Mandrel_Leaf_Top", 90.0, "Z", +MANDREL_EXPAND_RADIAL, True),
        ("MCH_03_Mandrel_Leaf_Bot", 270.0, "Z", -MANDREL_EXPAND_RADIAL, False),
        ("MCH_03_Mandrel_Leaf_Back", 0.0, "Y", +MANDREL_EXPAND_RADIAL, False),
        ("MCH_03_Mandrel_Leaf_Front", 180.0, "Y", -MANDREL_EXPAND_RADIAL, False),
    ]
    leaf_objs: List[bpy.types.Object] = []
    for lname, theta_deg, move_ax, delta_m, has_grip in leaf_specs:
        bm_l = bmesh.new()
        _add_curved_mandrel_leaf(
            bm_l,
            x0_local=MANDREL_X0 - MANDREL_PIVOT_X,
            x1_local=MANDREL_X1 - MANDREL_PIVOT_X,
            theta_center_deg=theta_deg,
            arc_deg=84.0,
            r_inner=MANDREL_R_INNER,
            r_outer=MANDREL_R_COLLAPSED,
            segs_arc=lod.leaf_arc_segs,
            mat_body_idx=mats["structural_steel"],
            mat_wear_idx=mats["steel_304l"],
            with_gripper_bar=has_grip,
            mat_grip_idx=mats["cast_iron"],
            detail_bolts=lod.detail_bolts,
        )
        l_obj = geo.finish_bmesh_to_object(
            lname,
            bm_l,
            mat_list,
            coll,
            parent=ctrl_rot,
            bevel_width=0.0,
            sharp_angle_deg=35.0,
            uv_mode="BOX",
            uv_scale=UV_SCALE,
        )
        con = l_obj.constraints.new(type="TRANSFORM")
        con.name = "Expand_Radial"
        con.target = ctrl_exp
        con.owner_space = "LOCAL"
        con.target_space = "LOCAL"
        con.use_motion_extrapolate = False
        con.map_from = "LOCATION"
        con.map_to = "LOCATION"
        con.from_min_x = 0.0
        con.from_max_x = 0.12
        con.mix_mode = "ADD"
        if move_ax == "Z":
            con.map_to_z_from = "X"
            con.to_min_z = 0.0
            con.to_max_z = delta_m
        else:
            con.map_to_y_from = "X"
            con.to_min_y = 0.0
            con.to_max_y = delta_m
        leaf_objs.append(l_obj)

    return ctrl_rot, ctrl_exp, leaf_objs


def _build_rails_and_coil_car(
    lod: LODParams,
    mats: Dict[str, int],
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    root: bpy.types.Object,
) -> bpy.types.Object:
    """Raíles en I (X = -0.55 .. +2.75 m) y carro portabobinas hidráulico (`CTRL_CoilCar_TravelX`)."""
    # 1) Raíles fijos y topes finales
    bm_rails = bmesh.new()
    for sy in (-0.45, 0.45):
        geo.add_structural_beam(
            bm_rails, (-0.55, sy, 0.080), (2.71, sy, 0.080),
            profile="I", height=0.120, width=0.095, web_t=0.014, flange_t=0.018,
            bevel_width=0.002, mat_idx=mats["structural_steel"],
        )
    # Traviesas empernadas al suelo (Z = 0.000 .. 0.022)
    for sx in (-0.50, -0.05, 0.40, 0.85, 1.30, 1.75, 2.20, 2.66):
        geo.add_beveled_box(
            bm_rails, center=(sx, 0.0, 0.011), dims=(0.14, 1.12, 0.022),
            bevel_width=0.003, bevel_segments=1, mat_idx=mats["cast_iron"],
        )
        if lod.detail_bolts:
            for by in (-0.51, -0.39, 0.39, 0.51):
                geo.add_hex_bolt(
                    bm_rails, (sx, by, 0.022), normal=(0, 0, 1),
                    bolt_radius=0.010, head_height=0.008, mat_idx=mats["steel_304l"],
                )
    # Topes finales en +X (borde máximo exacto en X = +2.750 m)
    for sy in (-0.45, 0.45):
        geo.add_beveled_box(
            bm_rails, center=(2.705, sy, 0.185), dims=(0.06, 0.14, 0.19),
            bevel_width=0.004, bevel_segments=1, mat_idx=mats["caution_yellow"],
        )
        geo.add_beveled_box(
            bm_rails, center=(2.742, sy, 0.210), dims=(0.016, 0.13, 0.14),
            bevel_width=0.003, bevel_segments=1, mat_idx=mats["hazard_stripes"],
        )
    # Canaleta de apoyo de cadena portacables a lo largo de Y = -0.68 (base exactamente en Z = 0.000)
    geo.add_structural_beam(
        bm_rails, (-0.30, -0.68, 0.060), (2.55, -0.68, 0.060),
        profile="U", height=0.060, width=0.120, web_t=0.008, flange_t=0.008,
        roll_deg=-90.0, bevel_width=0.001, mat_idx=mats["spacex_slate"],
    )
    # Caja de conexiones fija en inicio de cadena portacables (X = 0.50, Y = -0.68)
    geo.add_beveled_box(
        bm_rails, center=(0.48, -0.68, 0.065), dims=(0.14, 0.14, 0.11),
        bevel_width=0.005, bevel_segments=1, mat_idx=mats["cast_iron"],
    )

    geo.finish_bmesh_to_object(
        "MCH_03_Rails_And_EndStops",
        bm_rails,
        mat_list,
        coll,
        parent=root,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )

    # 2) Carro portabobinas móvil (reposo centrado en X = +2.05 m, carrera -1.85 m -> +0.20 m)
    ctrl_car = geo.create_ctrl_empty(
        "CTRL_CoilCar_TravelX",
        location=(COILCAR_PIVOT_X, 0.0, COILCAR_PIVOT_Z),
        coll=coll,
        parent=root,
        display_type="ARROWS",
        size=0.40,
    )
    _add_ctrl_limits(ctrl_car, loc_limits={"x": (-1.85, 0.0)})

    bm_car = bmesh.new()
    # Chasis inferior en coordenadas mundo (luego _parent_to_ctrl_preserving_world mantiene pose)
    # X = 1.38 .. 2.72 (centro 2.05), Y = -0.78 .. +0.78, Z = 0.22 .. 0.36
    for sy in (-0.56, 0.56):
        geo.add_structural_beam(
            bm_car, (1.40, sy, 0.27), (2.70, sy, 0.27),
            profile="I", height=0.16, width=0.14, web_t=0.014, flange_t=0.018,
            bevel_width=0.002, mat_idx=mats["uncoiler_blue"],
        )
    for sx in (1.42, 2.05, 2.68):
        geo.add_structural_beam(
            bm_car, (sx, -0.62, 0.27), (sx, 0.62, 0.27),
            profile="I", height=0.15, width=0.12, web_t=0.012, flange_t=0.016,
            bevel_width=0.002, mat_idx=mats["spacex_slate"],
        )
    # Faldones laterales y parachoques de peligro
    for sx in (1.38, 2.72):
        geo.add_beveled_box(
            bm_car, center=(sx, 0.0, 0.26), dims=(0.04, 1.36, 0.16),
            bevel_width=0.004, bevel_segments=1, mat_idx=mats["hazard_stripes"],
        )
    # 4 ruedas ferroviarias con pestaña rodando exactamente sobre rail top Z = 0.140
    for wx in (1.56, 2.54):
        for wy in (-0.45, 0.45):
            _add_rail_wheel_x(
                bm_car, (wx, wy, 0.260), tread_r=0.120, flange_r=0.142,
                width_y=0.090, segs=lod.cyl_segs, mats=mats,
            )
    # Motor hidráulico de traslación del carro en rueda trasera
    geo.add_cylinder_between(
        bm_car, (2.54, 0.54, 0.260), (2.54, 0.78, 0.260),
        r0=0.085, segs=max(10, lod.cyl_segs - 4), bevel_caps=0.006, mat_idx=mats["cast_iron"],
    )

    # 4 columnas guía cromadas + 2 cilindros hidráulicos de elevación vertical
    for gx in (1.60, 2.50):
        for gy in (-0.54, 0.54):
            geo.add_cylinder_between(
                bm_car, (gx, gy, 0.18), (gx, gy, 0.52), r0=0.044,
                segs=max(10, lod.cyl_segs - 4), bevel_caps=0.004, mat_idx=mats["chrome_rod"],
            )
            geo.add_cylinder_between(
                bm_car, (gx, gy, 0.24), (gx, gy, 0.35), r0=0.068,
                segs=max(10, lod.cyl_segs - 4), bevel_caps=0.004, mat_idx=mats["cast_iron"],
            )
    for cx_cyl in (1.78, 2.32):
        geo.add_hydraulic_cylinder(
            bm_car, (cx_cyl, 0.0, 0.16), (cx_cyl, 0.0, 0.48),
            bore_radius=0.068, rod_radius=0.040, barrel_ratio=0.65,
            segs=max(12, lod.cyl_segs - 4),
            mat_barrel_idx=mats["caution_yellow"], mat_rod_idx=mats["chrome_rod"],
            mat_collar_idx=mats["cast_iron"], mat_brass_idx=mats["brass"],
        )

    # Cuna elevadora en V a 120° (Z_saddle = 0.340 m, pads en Z = 0.410 m < 0.475 m bobina)
    geo.add_beveled_box(
        bm_car, center=(2.05, 0.0, 0.365), dims=(1.22, 0.56, 0.08),
        bevel_width=0.006, bevel_segments=1, mat_idx=mats["uncoiler_blue"],
    )
    # Alas inclinadas de la V (±30° desde horizontal -> 120° ángulo incluido)
    for sgn in (-1.0, 1.0):
        geo.add_beveled_box(
            bm_car, center=(2.05, sgn * 0.44, 0.485), dims=(1.22, 0.52, 0.10),
            rot_euler=(sgn * math.radians(30.0), 0.0, 0.0),
            bevel_width=0.008, bevel_segments=lod.bevel_seg, mat_idx=mats["uncoiler_blue"],
        )
        # Costillas inferiores bajo alas de cuna
        for rx in (1.52, 2.05, 2.58):
            geo.add_beveled_box(
                bm_car, center=(rx, sgn * 0.48, 0.40), dims=(0.036, 0.38, 0.14),
                bevel_width=0.003, bevel_segments=1, mat_idx=mats["spacex_slate"],
            )
        # 2 patines de polietileno UHMW-PE azul por ala (Z_pads ~ 0.41..0.60)
        for px_pad in (1.72, 2.38):
            geo.add_beveled_box(
                bm_car, center=(px_pad, sgn * 0.42, 0.545), dims=(0.44, 0.32, 0.042),
                rot_euler=(sgn * math.radians(30.0), 0.0, 0.0),
                bevel_width=0.005, bevel_segments=1, mat_idx=mats["uhmw_blue"],
            )
    # Placa WLL lateral en el carro (-Y)
    geo.add_beveled_box(
        bm_car, center=(2.05, -0.635, 0.27), dims=(0.28, 0.012, 0.12),
        bevel_width=0.002, bevel_segments=1, mat_idx=mats["wll_plate"],
    )

    # Cadena portacables articulada lateral en Y = -0.68
    drag_pts = [
        (0.55, -0.68, 0.065),
        (1.15, -0.68, 0.065),
        (1.30, -0.68, 0.115),
        (1.36, -0.68, 0.195),
        (1.48, -0.68, 0.240),
        (1.85, -0.68, 0.240),
    ]
    geo.add_drag_chain(
        bm_car, drag_pts, width=0.10, height=0.050, link_pitch=lod.drag_pitch,
        up_hint=(0, 0, 1), mat_body_idx=mats["foam_dark"], mat_pin_idx=mats["steel_304l"],
    )

    car_obj = geo.finish_bmesh_to_object(
        "MCH_03_CoilCar_Assembly",
        bm_car,
        mat_list,
        coll,
        parent=None,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )
    _parent_to_ctrl_preserving_world(car_obj, ctrl_car)
    return ctrl_car


def _build_snubber_arm(
    lod: LODParams,
    mats: Dict[str, int],
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    root: bpy.types.Object,
) -> bpy.types.Object:
    """Brazo pisador hidráulico superior (`CTRL_Snubber_Arm`) alcanzando Z_max = 2.800 m."""
    ctrl_snub = geo.create_ctrl_empty(
        "CTRL_Snubber_Arm",
        location=SNUBBER_PIVOT,
        coll=coll,
        parent=root,
        display_type="ARROWS",
        size=0.35,
    )
    _add_ctrl_limits(ctrl_snub, rot_limits_deg={"x": (-35.0, 25.0)})

    bm = bmesh.new()
    # Doble brazo estructural en RHS amarillo (pivote (0.20, 0.92, 2.28) -> cabeza (-0.42, Z=2.52))
    for sx in (0.08, 0.32):
        geo.add_structural_beam(
            bm, (sx, 0.92, 2.28), (sx, -0.44, 2.52),
            profile="RHS", height=0.18, width=0.11, web_t=0.012,
            bevel_width=0.003, mat_idx=mats["caution_yellow"],
        )
    # Travesaños de unión y cresta superior de horquilla hasta Z = 2.71
    for t_arm in (0.25, 0.65, 0.96):
        py = 0.92 + (-0.44 - 0.92) * t_arm
        pz = 2.28 + (2.52 - 2.28) * t_arm
        geo.add_beveled_box(
            bm, center=(0.20, py, pz), dims=(0.20, 0.14, 0.14),
            bevel_width=0.004, bevel_segments=1, mat_idx=mats["spacex_slate"],
        )
    # Puente superior perfilado en RHS y baliza estroboscópica ámbar coronando en Z = 2.800 m
    geo.add_structural_beam(
        bm, (0.04, 0.18, 2.63), (0.36, 0.18, 2.63),
        profile="RHS", height=0.09, width=0.12, web_t=0.010,
        bevel_width=0.003, mat_idx=mats["spacex_slate"],
    )
    geo.add_cylinder_between(
        bm, (0.20, 0.18, 2.675), (0.20, 0.18, 2.715), r0=0.058, segs=14,
        bevel_caps=0.004, mat_idx=mats["cast_iron"],
    )
    geo.add_cylinder_between(
        bm, (0.20, 0.18, 2.715), (0.20, 0.18, 2.800), r0=0.044, r1=0.036, segs=14,
        bevel_caps=0.005, mat_idx=mats["led_amber"],
    )

    # Cilindro hidráulico basculante del brazo pisador (mástil -> brazo)
    geo.add_hydraulic_cylinder(
        bm, (0.20, 0.84, 1.72), (0.20, 0.30, 2.38),
        bore_radius=0.056, rod_radius=0.032, segs=max(12, lod.cyl_segs - 4),
        mat_barrel_idx=mats["caution_yellow"], mat_rod_idx=mats["chrome_rod"],
        mat_collar_idx=mats["cast_iron"], mat_brass_idx=mats["brass"],
    )

    # Horquilla colgante frontal y rodillo pisador de poliuretano (Ø 0.26 m x 0.45 m)
    for sx in (-0.02, 0.42):
        geo.add_beveled_box(
            bm, center=(sx, -0.44, 2.36), dims=(0.042, 0.18, 0.34),
            bevel_width=0.004, bevel_segments=1, mat_idx=mats["spacex_slate"],
        )
    # Eje y rodillo pisador (Y = -0.44, Z = 2.24)
    geo.add_cylinder_between(
        bm, (-0.08, -0.44, 2.24), (0.48, -0.44, 2.24),
        r0=0.036, segs=12, bevel_caps=0.004, mat_idx=mats["chrome_rod"],
    )
    geo.add_cylinder_between(
        bm, (-0.005, -0.44, 2.24), (0.405, -0.44, 2.24),
        r0=0.130, segs=lod.cyl_segs, bevel_caps=0.008, mat_idx=mats["uhmw_blue"],
    )
    # Motor hidráulico de arrastre en punta derecha del rodillo
    geo.add_cylinder_between(
        bm, (0.45, -0.44, 2.24), (0.62, -0.44, 2.24),
        r0=0.072, segs=max(10, lod.cyl_segs - 4), bevel_caps=0.005, mat_idx=mats["cast_iron"],
    )

    snub_obj = geo.finish_bmesh_to_object(
        "MCH_03_Snubber_Arm_Assembly",
        bm,
        mat_list,
        coll,
        parent=None,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )
    _parent_to_ctrl_preserving_world(snub_obj, ctrl_snub)
    return ctrl_snub


def _build_hpu_and_console(
    lod: LODParams,
    mats: Dict[str, int],
    mat_list: List[bpy.types.Material],
    coll: bpy.types.Collection,
    root: bpy.types.Object,
) -> bpy.types.Object:
    """Grupo hidráulico independiente (+Y) con mangueras en catenaria y pedestal HMI operador (-Y)."""
    bm = bmesh.new()

    # 1) HPU Skid (X = -2.70 .. -1.35, Y = +0.88 .. +1.600 exacto, Z = 0.000 .. 1.35)
    for px in (-2.62, -1.43):
        for py in (0.94, 1.54):
            geo.add_beveled_box(
                bm, center=(px, py, 0.015), dims=(0.12, 0.12, 0.030),
                bevel_width=0.003, bevel_segments=1, mat_idx=mats["cast_iron"],
            )
    # Bandeja antiderrame (borde +Y exacto en Y = +1.600)
    geo.add_beveled_box(
        bm, center=(-2.025, 1.240, 0.060), dims=(1.35, 0.720, 0.060),
        bevel_width=0.005, bevel_segments=1, mat_idx=mats["spacex_slate"],
    )
    # Depósito de aceite de 400 L (X = -2.62 .. -1.78, Y = 0.94 .. 1.54, Z = 0.09 .. 0.88)
    geo.add_beveled_box(
        bm, center=(-2.20, 1.24, 0.485), dims=(0.84, 0.58, 0.79),
        bevel_width=0.012, bevel_segments=lod.bevel_seg, mat_idx=mats["uncoiler_blue"],
    )
    # Mirilla vertical de nivel de aceite y filtro de retorno superior
    geo.add_cylinder_between(
        bm, (-1.92, 1.545, 0.25), (-1.92, 1.545, 0.72), r0=0.016, segs=10,
        bevel_caps=0.002, mat_idx=mats["cab_glass"],
    )
    for gz in (0.25, 0.72):
        geo.add_cylinder_between(
            bm, (-1.92, 1.52, gz), (-1.92, 1.56, gz), r0=0.022, segs=6, mat_idx=mats["brass"],
        )
    geo.add_cylinder_between(
        bm, (-2.46, 1.12, 0.88), (-2.46, 1.12, 1.12), r0=0.078, segs=14,
        bevel_caps=0.006, mat_idx=mats["cast_iron"],
    )
    geo.add_cylinder_between(
        bm, (-2.24, 1.12, 0.88), (-2.24, 1.12, 0.98), r0=0.038, segs=10,
        bevel_caps=0.003, mat_idx=mats["brass"],
    )

    # Motobomba hidráulica de 22 kW sobre el depósito
    geo.add_cylinder_between(
        bm, (-2.38, 1.34, 1.06), (-2.04, 1.34, 1.06), r0=0.14, segs=lod.cyl_segs,
        bevel_caps=0.008, mat_idx=mats["spacex_slate"],
    )
    geo.add_cylinder_between(
        bm, (-2.04, 1.34, 1.06), (-1.86, 1.34, 1.06), r0=0.095, segs=14,
        bevel_caps=0.006, mat_idx=mats["structural_steel"],
    )

    # Bloque distribuidor CETOP (X = -1.60, Y = 1.18, Z = 0.88 .. 1.14) + 4 electroválvulas + manómetros
    geo.add_beveled_box(
        bm, center=(-1.56, 1.18, 0.56), dims=(0.34, 0.42, 0.94),
        bevel_width=0.006, bevel_segments=1, mat_idx=mats["spacex_slate"],
    )
    geo.add_beveled_box(
        bm, center=(-1.56, 1.18, 1.06), dims=(0.30, 0.36, 0.14),
        bevel_width=0.004, bevel_segments=1, mat_idx=mats["structural_steel"],
    )
    for kv in range(4):
        vy = 1.04 + kv * 0.095
        geo.add_beveled_box(
            bm, center=(-1.56, vy, 1.17), dims=(0.14, 0.055, 0.08),
            bevel_width=0.003, bevel_segments=1, mat_idx=mats["cast_iron"],
        )
        geo.add_cylinder_between(
            bm, (-1.49, vy, 1.17), (-1.43, vy, 1.17), r0=0.016, segs=6, mat_idx=mats["brass"],
        )
    # 2 manómetros analógicos sobre el manifold
    for my in (1.08, 1.28):
        geo.add_cylinder_between(
            bm, (-1.62, my, 1.21), (-1.62, my, 1.27), r0=0.012, segs=8, mat_idx=mats["brass"],
        )
        geo.add_cylinder_between(
            bm, (-1.62, my - 0.018, 1.31), (-1.62, my + 0.018, 1.31), r0=0.044, segs=14,
            bevel_caps=0.004, mat_idx=mats["steel_304l"],
        )

    # Acumulador hidroneumático de nitrógeno rojo (X = -1.52, Y = 1.44, Z = 0.48 .. 1.28)
    geo.add_cylinder_between(
        bm, (-1.52, 1.44, 0.48), (-1.52, 1.44, 1.22), r0=0.105, segs=lod.cyl_segs,
        bevel_caps=0.024, mat_idx=mats["safety_red"],
    )
    geo.add_cylinder_between(
        bm, (-1.52, 1.44, 1.22), (-1.52, 1.44, 1.29), r0=0.024, segs=8, mat_idx=mats["brass"],
    )

    # 6 latiguillos hidráulicos flexibles en catenaria desde manifold hacia máquina
    hose_routes = [
        ((-1.45, 1.04, 1.04), (-2.35, 0.14, 1.48), 0.22),
        ((-1.45, 1.12, 1.04), (-2.44, 0.14, 1.48), 0.26),
        ((-1.45, 1.20, 1.04), (0.20, 0.84, 1.72), 0.28),
        ((-1.45, 1.28, 1.04), (0.20, 0.80, 1.88), 0.30),
        ((-1.45, 1.02, 0.98), (1.52, 0.68, 0.58), 0.32),
        ((-1.56, 0.98, 0.45), (0.55, 0.72, 0.24), 0.16),
    ]
    for p0, p1, sag_v in hose_routes:
        geo.add_catenary_hose(
            bm, p0, p1, sag=sag_v, radius=0.018,
            segs_length=lod.hose_len_segs, segs_radial=lod.hose_rad_segs,
            add_fittings=True, fitting_radius=0.025, fitting_len=0.050,
            mat_hose_idx=mats["rubber_hose"], mat_fitting_idx=mats["brass"],
        )

    # 2) Pedestal de control HMI del operador (X = -1.65, Y = -1.34, Z = 0.000 .. 1.38)
    cx_op, cy_op = -1.65, -1.34
    geo.add_beveled_box(
        bm, center=(cx_op, cy_op, 0.015), dims=(0.44, 0.42, 0.030),
        bevel_width=0.004, bevel_segments=1, mat_idx=mats["cast_iron"],
    )
    geo.add_structural_beam(
        bm, (cx_op, cy_op, 0.030), (cx_op, cy_op, 1.08),
        profile="RHS", height=0.14, width=0.14, web_t=0.012,
        bevel_width=0.003, mat_idx=mats["spacex_slate"],
    )
    # Pupitre inclinado superior
    geo.add_beveled_box(
        bm, center=(cx_op, cy_op, 1.18), dims=(0.56, 0.44, 0.22),
        rot_euler=(math.radians(24.0), 0.0, 0.0),
        bevel_width=0.010, bevel_segments=lod.bevel_seg, mat_idx=mats["uncoiler_blue"],
    )
    # Pantalla HMI emisiva
    geo.add_beveled_box(
        bm, center=(cx_op - 0.10, cy_op - 0.05, 1.28), dims=(0.28, 0.22, 0.024),
        rot_euler=(math.radians(24.0), 0.0, 0.0),
        bevel_width=0.003, bevel_segments=1, mat_idx=mats["hmi_screen"],
    )
    # Joystick, parada de emergencia roja y pilotos LED
    geo.add_cylinder_between(
        bm, (cx_op + 0.14, cy_op - 0.08, 1.24), (cx_op + 0.14, cy_op - 0.12, 1.34),
        r0=0.016, segs=10, bevel_caps=0.004, mat_idx=mats["foam_dark"],
    )
    geo.add_cylinder_between(
        bm, (cx_op + 0.18, cy_op + 0.05, 1.29), (cx_op + 0.18, cy_op + 0.03, 1.34),
        r0=0.026, segs=12, bevel_caps=0.004, mat_idx=mats["safety_red"],
    )
    geo.add_cylinder_between(
        bm, (cx_op + 0.08, cy_op + 0.08, 1.31), (cx_op + 0.08, cy_op + 0.07, 1.35),
        r0=0.014, segs=10, mat_idx=mats["led_green"],
    )
    # Cable blindado del pedestal al reductor
    geo.add_catenary_hose(
        bm, (cx_op, cy_op + 0.08, 0.18), (-1.65, -0.74, 0.24),
        sag=0.06, radius=0.020, segs_length=max(8, lod.hose_len_segs // 2),
        segs_radial=lod.hose_rad_segs,
        mat_hose_idx=mats["rubber_hose"], mat_fitting_idx=mats["brass"],
    )

    return geo.finish_bmesh_to_object(
        "MCH_03_HPU_And_Console",
        bm,
        mat_list,
        coll,
        parent=root,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )


def _build_single_profile(profile: str) -> Tuple[Path, Path | None]:
    prof = profile.upper()
    is_cinema = prof == "CINEMA"
    lod = _get_lod(is_cinema)

    geo.setup_metric_scene(clear_scene=True)
    coll, root = geo.create_asset_hierarchy(ASSET_ID, clear_existing=False)
    mat_list, mats = _build_materials(prof)

    _build_base_gearbox_peeler(lod, mats, mat_list, coll, root)
    _build_mandrel_assembly(lod, mats, mat_list, coll, root)
    _build_rails_and_coil_car(lod, mats, mat_list, coll, root)
    _build_snubber_arm(lod, mats, mat_list, coll, root)
    _build_hpu_and_console(lod, mats, mat_list, coll, root)

    pbr.deduplicate_materials()
    geo.ground_asset_to_z0(root)
    bpy.context.view_layer.update()
    bounds = geo.compute_hierarchy_bounds(root)
    print(f"[{ASSET_ID}] ({prof}) Bounds size={bounds['size']}, min_z={bounds['min'][2]:.4f}")

    blend_path = Path(config_paths.get_machinery_blend_path(ASSET_ID, FAMILY))
    glb_path = Path(config_paths.get_machinery_glb_path(ASSET_ID))
    spec_path = Path(config_paths.get_machinery_dossier_dir(ASSET_ID)) / "spec_3d.json"

    if is_cinema:
        blend_path.parent.mkdir(parents=True, exist_ok=True)
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
        b1 = blend_path.with_suffix(".blend1")
        if b1.exists():
            b1.unlink()
        rep = audit.audit_blend_against_spec(spec_path)
        print(
            f"[{ASSET_ID}] Audit CINEMA: status={rep['status']}, "
            f"tris={rep['triangles_perfil_b']}, uv={rep['uv_pct']}%, errors={rep['errors']}"
        )
        if rep["status"] != "PASS":
            raise RuntimeError(f"Audit FAIL for {ASSET_ID}: {rep['errors']}")
        return blend_path, None

    # WEBGL Perfil A: verificar conteo de triángulos y clamp PBR
    deps = bpy.context.evaluated_depsgraph_get()
    total_tris = 0
    mesh_objs = [o for o in coll.all_objects if o.type == "MESH"]
    for mo in mesh_objs:
        ev = mo.evaluated_get(deps)
        me = ev.to_mesh()
        me.calc_loop_triangles()
        total_tris += len(me.loop_triangles)
        ev.to_mesh_clear()
    print(f"[{ASSET_ID}] (WEBGL) Pre-decimate tris={total_tris}")
    if total_tris >= 57000:
        ratio = max(0.35, min(0.95, 51000.0 / float(total_tris)))
        for mo in mesh_objs:
            if len(mo.data.polygons) > 120:
                mod = mo.modifiers.new(name="_WebGL_LOD", type="DECIMATE")
                mod.ratio = ratio
                bpy.context.view_layer.objects.active = mo
                bpy.ops.object.modifier_apply(modifier=mod.name)

    pbr.clamp_materials_for_webgl()
    bpy.ops.object.select_all(action="DESELECT")
    for obj in bpy.context.view_layer.objects:
        obj.select_set(obj.type == "MESH")
    glb_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(glb_path),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_materials="EXPORT",
        export_cameras=False,
        export_lights=False,
    )
    v_res = validar_glb.inspect_glb(glb_path, max_triangles=60000)
    g_res = audit.verify_glb(glb_path, spec_path=spec_path, max_tris=60000)
    print(
        f"[{ASSET_ID}] GLB: validar={v_res['status']}, verify_glb={g_res['status']}, "
        f"tris={g_res['triangles']}, errors={g_res.get('errors')}"
    )
    if v_res["status"] != "OK" or g_res["status"] != "PASS":
        raise RuntimeError(f"GLB check FAIL for {ASSET_ID}: {v_res} | {g_res.get('errors')}")
    return blend_path, glb_path


def main() -> int:
    argv = sys.argv[1:]
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--profile", choices=("CINEMA", "WEBGL", "BOTH"), default="BOTH")
    args = ap.parse_args(argv)

    if args.profile in ("CINEMA", "BOTH"):
        _build_single_profile("CINEMA")
    if args.profile in ("WEBGL", "BOTH"):
        _build_single_profile("WEBGL")
    return 0


if __name__ == "__main__":
    sys.exit(main())
