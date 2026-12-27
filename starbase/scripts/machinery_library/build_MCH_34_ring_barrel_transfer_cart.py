#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_34_ring_barrel_transfer_cart.py
=========================================
Constructor paramétrico Hero 100% original (Python/BMesh) para Blender 5.1.2:
  MCH_34_ring_barrel_transfer_cart — Base Industrial con Ruedas Integradas y
  Gran Lanza de Remolque (A-Frame Tow Bar) para Transporte de Secciones de
  Anillos/Barriles (hasta 4 anillos, Ø 9.00 m x 7.32 m, ~6.4 t).

Características Hero de producción:
- Escala física 1:1 Z-up, origen (0, 0, 0), base apoyada en Z = 0.000 m,
  cota exacta de asiento del barril Z_seat = 1.250 m sobre círculo nominal Ø 9.000 m (r = 4.500 m).
- Sin SPMT modular debajo: estructura baja y compacta de anillo dodecagonal en viga H
  (Ø 9.28 m entre vértices, Z = 0.850..1.170 m) + bastidor interno `#` reforzado con
  cartelas, franjas hazard amarillo-negro, caja hidráulica compacta integrada y 4 balizas LED ámbar.
- 12 bogies industriales dobles de carga pesada integrados directamente bajo cada lado del
  anillo (WHEEL_R = 0.340 m, 24 neumáticos macizos negros con llanta reforzada y horquilla pivotante).
- 12 cunas de apoyo de poliuretano/goma oscura con guías cónicas en V centradas en r = 4.500 m,
  Z_seat = 1.250 m + 12 mordazas hidráulicas radiales amarillas/negras (`MCH_34_ClampJaw_01..12`).
- 4 patas estabilizadoras hidráulicas retráctiles compactas integradas en el perímetro
  (`MCH_34_ParkingLegs_4_Inner`, Z = 0.000 m apoyadas ↔ +0.350 m retraídas).
- Gran mango / lanza de tiro en A (`MCH_34_TowBar_AFrame`, ~4.00 m en -X desde X = -4.76 m
  hasta X = -8.76 m) con doble brazo amarillo reforzado, travesaños, patín de apoyo,
  latiguillo hidráulico de freno y gran argolla/empuñadura de tiro reforzada.
- Rig Armature profesional `Rig_MCH_34` (0 drivers Python, restricciones nativas):
  - `Root` en (0, 0, 0)
  - `CTRL_Wheel_Spin`: `rotation_euler.y` (rad, +dx / 0.340) -> 12 bogies dobles (24 ruedas)
  - `CTRL_Bogie_SteerZ`: `rotation_euler.z` (rad, [-pi, +pi]) -> 12 horquillas + ruedas
  - `CTRL_Clamps_Close`: `location.x` (m, 0.00 = cerradas r=4.500 m, +0.30 = abiertas r=4.800 m)
  - `CTRL_ParkingLegs_Z`: `location.z` (m, 0.00 = apoyadas Z=0.000 m, +0.35 = retraídas Z=0.350 m)
  - `CTRL_TowBar_Pitch`: `rotation_euler.y` (rad, 0.0 = horizontal en tiro Z=0.720 m, -0.55 = levantado)
- `EDGE_SPLIT` limpio en todas las mallas, 0 materiales `.001`.
"""

from __future__ import annotations

import argparse
import math
import sys

sys.dont_write_bytecode = True
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import bmesh
import bpy
from mathutils import Matrix, Vector

_HERE = Path(__file__).resolve().parent
_SCRIPTS_DIR = _HERE.parent
for _p in (str(_SCRIPTS_DIR), str(_HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import config_paths  # noqa: E402
import machinery_geo_utils as geo  # noqa: E402
import machinery_pbr_kit as pbr  # noqa: E402

ASSET_ID = "MCH_34_ring_barrel_transfer_cart"
ARMATURE_NAME = "Rig_MCH_34"
FAMILY = "W7"

# Dimensiones canónicas (metros, Z-up)
WHEEL_R = 0.340
TIRE_W = 0.220
BOGIE_GAP = 0.160
BOGIE_COUNT = 12
BOGIE_STEER_Z = 0.800

RING_Z_BOT = 0.850
RING_Z_TOP = 1.170
RING_Z_MID = 0.5 * (RING_Z_BOT + RING_Z_TOP)  # 1.010 m

BARREL_R = 4.500
RING_VERT_R = 4.640  # Ø 9.280 m entre vértices (mid-edge = 4.482 m)
BOGIE_R = RING_VERT_R * math.cos(math.pi / 12.0)  # 4.482 m directamente bajo centro de cada viga del anillo
SEAT_Z = 1.250
CLAMP_COUNT = 12
CLAMP_OPEN_STROKE = 0.300
LEG_RETRACT_STROKE = 0.350

# Posiciones angulares de patas (4 vértices simétricos a 30/150/210/330°, 1.28 m libres de cada bogie)
LEG_ANGLES_DEG = (30.0, 150.0, 210.0, 330.0)
LEG_R = 4.860

# 4 balizas LED ámbar perimetrales a 45/135/225/315° (entre mordazas, 0 interferencia)
BEACON_ANGLES_DEG = (45.0, 135.0, 225.0, 315.0)
BEACON_R = 4.740

# Lanza de tiro / mango grande en -X
TOW_HINGE_X = -4.760
TOW_HINGE_Z = 0.720
TOW_ARM_Y_HALF = 1.120
TOW_LEN = 4.000  # desde X = -4.760 m hasta X = -8.760 m

BONE_CTRL_LEN = 0.50
BONE_BOGIE_LEN = 0.28
BONE_CLAMP_LEN = 0.25
BONE_TOW_LEN = 0.60


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    args_list = list(argv)
    if "--" in args_list:
        args_list = args_list[args_list.index("--") + 1 :]
    else:
        args_list = []
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--profile",
        choices=("CINEMA", "WEBGL", "BOTH"),
        default="BOTH",
        help="Perfil de construcción/exportación (por defecto BOTH)",
    )
    return ap.parse_args(args_list)


def _add_edge_split_modifier(obj: bpy.types.Object, angle_deg: float = 35.0) -> None:
    """Añade modificador EDGE_SPLIT limpio para evitar sombreado abombado."""
    mod = obj.modifiers.get("EdgeSplit")
    if mod is None:
        mod = obj.modifiers.new(name="EdgeSplit", type="EDGE_SPLIT")
    mod.use_edge_angle = True
    mod.split_angle = math.radians(angle_deg)
    mod.use_edge_sharp = True


def _bind_object_to_bone_at_head(
    obj: bpy.types.Object,
    arm_obj: bpy.types.Object,
    bone_name: str,
    bone_len: float,
) -> None:
    """Emparenta rígidamente `obj` al hueso `bone_name` con su origen exacto en la cabeza del hueso."""
    obj.parent = arm_obj
    obj.parent_type = "BONE"
    obj.parent_bone = bone_name
    obj.matrix_parent_inverse = Matrix.Identity(4)
    obj.location = (0.0, -bone_len, 0.0)
    obj.rotation_euler = (0.0, 0.0, 0.0)
    obj.scale = (1.0, 1.0, 1.0)


def _finalize_shared_bmesh_to_mesh(
    bm: bmesh.types.BMesh,
    mesh_name: str,
    mat_list: List[bpy.types.Material],
    uv_scale: float = 0.5,
    sharp_angle_deg: float = 32.0,
) -> bpy.types.Mesh:
    """Recalcula normales por componente, aplica UV box y divide aristas vivas en un Mesh compartido."""
    try:
        bm.normal_update()
        visited = set()
        for f in bm.faces:
            if f in visited:
                continue
            comp = []
            q = [f]
            visited.add(f)
            while q:
                cur = q.pop()
                comp.append(cur)
                for e in cur.edges:
                    for lf in e.link_faces:
                        if lf not in visited:
                            visited.add(lf)
                            q.append(lf)
            bmesh.ops.recalc_face_normals(bm, faces=comp)

        geo.apply_box_uv(bm, scale=uv_scale)

        if sharp_angle_deg is not None and bm.edges:
            thresh = math.radians(sharp_angle_deg)
            sharp_edges = [
                e
                for e in bm.edges
                if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > thresh
            ]
            if sharp_edges:
                bmesh.ops.split_edges(bm, edges=sharp_edges)

        for f in bm.faces:
            f.smooth = True

        me = bpy.data.meshes.new(mesh_name)
        bm.to_mesh(me)
        me.update()
        for m in mat_list:
            me.materials.append(m)
        return me
    finally:
        bm.free()


def _add_prism_extrude_y(
    bm: bmesh.types.BMesh,
    xz_poly: Sequence[Tuple[float, float]],
    y_min: float,
    y_max: float,
    mat_idx: int = 0,
    xform: Optional[Matrix] = None,
) -> List[bmesh.types.BMFace]:
    """Extruye un polígono 2D (x, z) a lo largo de Y en [y_min, y_max] y lo transforma con `xform`."""
    n = len(xz_poly)
    front_v = [bm.verts.new((x, y_min, z)) for (x, z) in xz_poly]
    back_v = [bm.verts.new((x, y_max, z)) for (x, z) in xz_poly]
    if xform is not None:
        for v in front_v + back_v:
            v.co = xform @ v.co

    faces: List[bmesh.types.BMFace] = []
    faces.append(bm.faces.new(front_v))
    faces.append(bm.faces.new(list(reversed(back_v))))
    for i in range(n):
        j = (i + 1) % n
        faces.append(bm.faces.new((front_v[i], back_v[i], back_v[j], front_v[j])))

    for f in faces:
        f.material_index = mat_idx
        f.smooth = True
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    return faces


def _build_materials(profile: str) -> Tuple[List[bpy.types.Material], Dict[str, int]]:
    prof = profile.upper()
    mats = pbr.build_machinery_materials(profile=prof)
    mats["rubber_pad"] = pbr.make_rubber_mat("MCH_Mat_Rubber_Pad", variant="pad", profile=prof)

    keys = [
        "spacex_slate",     # 0
        "structural_steel", # 1
        "cast_iron",        # 2
        "galvanized",       # 3
        "chrome_rod",       # 4
        "brass",            # 5
        "rubber_tire",      # 6
        "rubber_hose",      # 7
        "rubber_pad",       # 8
        "caution_yellow",   # 9
        "led_amber",        # 10
        "hmi_screen",       # 11
        "wll_plate",        # 12
        "hazard_stripes",   # 13
        "safety_red",       # 14 (solo para detalle botón E-stop)
    ]
    mat_list = [mats[k] for k in keys]
    idx = {k: i for i, k in enumerate(keys)}
    return mat_list, idx


def _create_shared_wheel_mesh(
    mat_list: List[bpy.types.Material], mi: Dict[str, int], is_cinema: bool
) -> bpy.types.Mesh:
    """Genera malla compartida de pareja de ruedas industriales macizas de carga pesada (WHEEL_R = 0.340 m)."""
    bm = bmesh.new()
    tire_segs = 20 if is_cinema else 16
    rim_segs = 16 if is_cinema else 12
    n_lugs = 12 if is_cinema else 8
    lug_h = 0.008
    lug_z_w = 0.044
    outer_r = WHEEL_R - lug_h  # 0.332 m
    lug_r_center = WHEEL_R - 0.5 * lug_h  # cara inferior exacta del taco en 270° = Z 0.000 m
    rim_r = 0.185
    hub_r = 0.095
    y_offset = 0.5 * (BOGIE_GAP + TIRE_W)  # 0.190 m

    # Eje central robusto
    geo.add_cylinder_between(
        bm, (0.0, -0.34, 0.0), (0.0, 0.34, 0.0), r0=0.068, segs=10 if is_cinema else 8, mat_idx=mi["cast_iron"]
    )
    for sgn in (-1.0, 1.0):
        yc = sgn * y_offset
        # Neumático macizo negro industrial
        geo._add_hollow_ring_solid(
            bm,
            Vector((0.0, yc, 0.0)),
            Vector((0.0, 1.0, 0.0)),
            outer_r=outer_r,
            inner_r=rim_r * 0.92,
            thickness=TIRE_W,
            segs=tire_segs,
            mat_idx=mi["rubber_tire"],
        )
        # Llanta de acero reforzada (galvanizada + aro central)
        geo.add_cylinder_between(
            bm,
            (0.0, yc - TIRE_W * 0.40, 0.0),
            (0.0, yc + TIRE_W * 0.40, 0.0),
            r0=rim_r,
            segs=rim_segs,
            mat_idx=mi["galvanized"],
        )
        # Cubo planetario/rodamiento industrial
        geo.add_cylinder_between(
            bm,
            (0.0, yc - TIRE_W * 0.48, 0.0),
            (0.0, yc + TIRE_W * 0.48, 0.0),
            r0=hub_r,
            segs=10 if is_cinema else 8,
            mat_idx=mi["cast_iron"],
        )
        # Tacos de banda de rodadura
        for k in range(n_lugs):
            ang = (2.0 * math.pi * k) / n_lugs
            geo.add_beveled_box(
                bm,
                (lug_r_center * math.cos(ang), yc, lug_r_center * math.sin(ang)),
                (lug_h, TIRE_W * 0.86, lug_z_w),
                rot_euler=(0.0, -ang, 0.0),
                bevel_width=0.0,
                mat_idx=mi["rubber_tire"],
            )
        # 6 pernos de llanta en cara exterior de cada rueda
        y_nut = sgn * (y_offset + TIRE_W * 0.40)
        for k in range(6):
            ang = (2.0 * math.pi * k) / 6.0
            p0 = (0.135 * math.cos(ang), y_nut, 0.135 * math.sin(ang))
            p1 = (0.135 * math.cos(ang), y_nut + sgn * 0.016, 0.135 * math.sin(ang))
            geo.add_cylinder_between(bm, p0, p1, r0=0.012, segs=6, mat_idx=mi["structural_steel"])

    return _finalize_shared_bmesh_to_mesh(bm, "MCH_34_WheelPair_Mesh", mat_list, uv_scale=0.5, sharp_angle_deg=32.0)


def _create_shared_bogie_yoke_mesh(
    mat_list: List[bpy.types.Material], mi: Dict[str, int], is_cinema: bool
) -> bpy.types.Mesh:
    """Horquilla pesada giratoria (heavy dual-caster yoke) en local del pivote Z = BOGIE_STEER_Z (0.800 m)."""
    bm = bmesh.new()
    segs = 12 if is_cinema else 8
    z_off = BOGIE_STEER_Z

    # Corona giratoria inferior (Z_world = 0.72..0.80 m)
    geo.add_cylinder_between(
        bm, (0.0, 0.0, 0.72 - z_off), (0.0, 0.0, 0.80 - z_off), r0=0.23, segs=segs, mat_idx=mi["cast_iron"]
    )
    # Puente superior macizo transversal de la horquilla (Z_world = 0.68..0.74 m, ancho Y = 0.72 m)
    geo.add_beveled_box(
        bm, (0.0, 0.0, 0.710 - z_off), (0.34, 0.72, 0.065), bevel_width=0.008, bevel_segments=1, mat_idx=mi["spacex_slate"]
    )
    # 3 placas verticales de horquilla (2 exteriores en Y=±0.34 m + 1 nervio central en Y=0.0 m)
    for sy_leg, thick_y in ((-0.335, 0.045), (0.0, 0.060), (0.335, 0.045)):
        _add_prism_extrude_y(
            bm,
            [
                (-0.16, 0.69 - z_off),
                (0.16, 0.69 - z_off),
                (0.11, WHEEL_R - 0.06 - z_off),
                (-0.11, WHEEL_R - 0.06 - z_off),
            ],
            sy_leg - 0.5 * thick_y,
            sy_leg + 0.5 * thick_y,
            mat_idx=mi["spacex_slate"] if abs(sy_leg) > 0.1 else mi["structural_steel"],
        )
    # Casquillos exteriores de rodamiento del eje + tapón cromado
    for sgn in (-1.0, 1.0):
        geo.add_cylinder_between(
            bm,
            (0.0, sgn * 0.31, WHEEL_R - z_off),
            (0.0, sgn * 0.385, WHEEL_R - z_off),
            r0=0.088,
            segs=segs,
            mat_idx=mi["caution_yellow"],
        )
        geo.add_cylinder_between(
            bm,
            (0.0, sgn * 0.385, WHEEL_R - z_off),
            (0.0, sgn * 0.405, WHEEL_R - z_off),
            r0=0.045,
            segs=8,
            mat_idx=mi["brass"],
        )

    return _finalize_shared_bmesh_to_mesh(bm, "MCH_34_BogieYoke_Mesh", mat_list, uv_scale=0.5, sharp_angle_deg=32.0)


def _create_shared_clamp_jaw_mesh(
    mat_list: List[bpy.types.Material], mi: Dict[str, int], is_cinema: bool
) -> bpy.types.Mesh:
    """
    Malla compartida de la mordaza hidráulica radial en espacio local de `ClampJaw_01..12`:
      - Origen del hueso: r = 4.650 m, Z = SEAT_Z (1.250 m).
      - +X local = radialmente HACIA AFUERA (r = 4.650 + x_local).
      - En posición CERRADA (0.00 m), la zapata de goma negra toca exactamente r = 4.500 m (x_local = -0.150 m).
      - En posición ABIERTA (+0.30 m), se retrae limpiamente a r = 4.800 m.
    """
    bm = bmesh.new()
    segs = 10 if is_cinema else 8

    # 1. Carro deslizante inferior en acero pizarra
    geo.add_beveled_box(
        bm, (0.065, 0.0, 0.005), (0.23, 0.175, 0.075), bevel_width=0.006, bevel_segments=1, mat_idx=mi["spacex_slate"]
    )
    # 2. Brazo principal deslizante AMARILLO INDUSTRIAL
    geo.add_beveled_box(
        bm, (0.055, 0.0, 0.155), (0.17, 0.185, 0.250), bevel_width=0.008, bevel_segments=1, mat_idx=mi["caution_yellow"]
    )
    geo.add_beveled_box(
        bm, (-0.055, 0.0, 0.150), (0.13, 0.180, 0.205), bevel_width=0.007, bevel_segments=1, mat_idx=mi["caution_yellow"]
    )
    # Pestaña superior de retención biselada (sin invadir r < 4.505 m)
    geo.add_beveled_box(
        bm, (-0.072, 0.0, 0.268), (0.135, 0.170, 0.042), bevel_width=0.005, bevel_segments=1, mat_idx=mi["caution_yellow"]
    )
    # 2 cartelas laterales de refuerzo
    for sy in (-0.088, 0.088):
        _add_prism_extrude_y(
            bm,
            [(-0.08, 0.042), (0.14, 0.042), (0.14, 0.255), (-0.08, 0.195)],
            sy - 0.010,
            sy + 0.010,
            mat_idx=mi["structural_steel"],
        )

    # 3. Zapata de apriete de goma negra (cara interior EXACTA en x_local = -0.150 -> r = 4.5000 m)
    geo.add_beveled_box(
        bm, (-0.130, 0.0, 0.140), (0.040, 0.215, 0.220), bevel_width=0.004, bevel_segments=1, mat_idx=mi["rubber_pad"]
    )
    geo.add_beveled_box(
        bm, (-0.104, 0.0, 0.140), (0.014, 0.205, 0.205), bevel_width=0.002, bevel_segments=1, mat_idx=mi["cast_iron"]
    )

    # 4. Husillo superior de bloqueo + indicador latón
    geo.add_cylinder_between(bm, (0.06, 0.0, 0.280), (0.06, 0.0, 0.340), r0=0.018, segs=segs, mat_idx=mi["chrome_rod"])
    geo.add_cylinder_between(bm, (0.06, -0.11, 0.335), (0.06, 0.11, 0.335), r0=0.014, segs=8, mat_idx=mi["caution_yellow"])
    geo.add_cylinder_between(bm, (0.14, 0.0, 0.160), (0.185, 0.0, 0.160), r0=0.022, segs=8, mat_idx=mi["brass"])

    # 5. Horquilla inferior + vástago cromado hidráulico (cilindro fijo en Z_world = 1.070 m -> z_local = -0.180 m)
    geo.add_beveled_box(
        bm, (0.055, 0.0, -0.105), (0.075, 0.095, 0.165), bevel_width=0.005, bevel_segments=1, mat_idx=mi["structural_steel"]
    )
    geo.add_cylinder_between(
        bm, (0.055, -0.062, -0.180), (0.055, 0.062, -0.180), r0=0.018, segs=8, mat_idx=mi["brass"]
    )
    geo.add_cylinder_between(
        bm, (-0.330, 0.0, -0.180), (0.055, 0.0, -0.180), r0=0.024, segs=segs, mat_idx=mi["chrome_rod"]
    )

    return _finalize_shared_bmesh_to_mesh(bm, "MCH_34_ClampJaw_Mesh", mat_list, uv_scale=0.5, sharp_angle_deg=32.0)


def _build_tow_bar_object(
    mat_list: List[bpy.types.Material],
    mi: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    is_cinema: bool,
) -> bpy.types.Object:
    """
    Construye el gran mango / lanza de tiro en A (`MCH_34_TowBar_AFrame`, ~4.00 m de largo)
    en espacio local del hueso `CTRL_TowBar_Pitch`:
      - Origen del hueso: (TOW_HINGE_X = -4.760, 0.0, TOW_HINGE_Z = 0.720)
      - +X local = hacia -X mundial (avance de la lanza hacia el frente!)
      - +Y local = hacia -Y mundial
      - +Z local = hacia +Z mundial (arriba)
      - Con esta orientación, `rotation_euler.y = 0.0` es horizontal y `rotation_euler.y = -0.55` LEVANTA la lanza!
    """
    bm = bmesh.new()
    segs = 14 if is_cinema else 10

    # 1. Dos brazos principales convergentes en A (vigas RHS 0.14 x 0.14 m en amarillo industrial)
    for sgn in (-1.0, 1.0):
        p0 = (0.0, sgn * TOW_ARM_Y_HALF, 0.0)
        p1 = (3.32, sgn * 0.14, 0.0)
        geo.add_structural_beam(
            bm,
            p0,
            p1,
            profile="RHS",
            height=0.14,
            width=0.14,
            web_t=0.016,
            bevel_width=0.0,
            mat_idx=mi["caution_yellow"],
        )
        # Ojal macizo de bisagra en el extremo trasero de cada brazo
        geo.add_cylinder_between(
            bm,
            (0.0, sgn * (TOW_ARM_Y_HALF - 0.085), 0.0),
            (0.0, sgn * (TOW_ARM_Y_HALF + 0.085), 0.0),
            r0=0.095,
            segs=segs,
            mat_idx=mi["spacex_slate"],
        )
        # Pasador cromado + tuerca de latón
        geo.add_cylinder_between(
            bm,
            (0.0, sgn * (TOW_ARM_Y_HALF - 0.18), 0.0),
            (0.0, sgn * (TOW_ARM_Y_HALF + 0.18), 0.0),
            r0=0.042,
            segs=10,
            mat_idx=mi["chrome_rod"],
        )
        # Cartela de refuerzo triangular junto a la bisagra
        geo.add_beveled_box(
            bm,
            (0.22, sgn * (TOW_ARM_Y_HALF - 0.06), 0.0),
            (0.32, 0.03, 0.16),
            bevel_width=0.004,
            bevel_segments=1,
            mat_idx=mi["structural_steel"],
        )

    # 2. Travesaños estructurales y refuerzos en X para máxima legibilidad industrial
    def _arm_y(x_loc: float) -> float:
        return TOW_ARM_Y_HALF + (0.14 - TOW_ARM_Y_HALF) * (x_loc / 3.32)

    for xb, h_beam, m_key in ((0.75, 0.11, "spacex_slate"), (1.85, 0.10, "spacex_slate"), (2.82, 0.095, "structural_steel")):
        yb = _arm_y(xb)
        geo.add_structural_beam(
            bm,
            (xb, -yb, 0.0),
            (xb, yb, 0.0),
            profile="RHS",
            height=h_beam,
            width=h_beam,
            web_t=0.012,
            bevel_width=0.0,
            mat_idx=mi[m_key],
        )

    # Refuerzos diagonales internos entre travesaño 1 y 2
    y1, y2 = _arm_y(0.75) * 0.85, _arm_y(1.85) * 0.85
    geo.add_structural_beam(bm, (0.75, -y1, 0.0), (1.85, y2, 0.0), profile="RHS", height=0.07, width=0.07, web_t=0.010, mat_idx=mi["caution_yellow"])
    geo.add_structural_beam(bm, (0.75, y1, 0.0), (1.85, -y2, 0.0), profile="RHS", height=0.07, width=0.07, web_t=0.010, mat_idx=mi["caution_yellow"])

    # Placas reflectantes hazard amarillo-negro sobre ambos flancos del primer tramo
    for sgn in (-1.0, 1.0):
        ang_arm = math.atan2(0.14 - TOW_ARM_Y_HALF, 3.32) * sgn
        geo.add_beveled_box(
            bm,
            (1.30, sgn * (_arm_y(1.30) + 0.078), 0.0),
            (0.95, 0.018, 0.11),
            rot_euler=(0.0, 0.0, ang_arm),
            bevel_width=0.002,
            bevel_segments=1,
            mat_idx=mi["hazard_stripes"],
        )

    # 3. Cabezal delantero reforzado + patín protector inferior
    geo.add_beveled_box(
        bm, (3.30, 0.0, 0.0), (0.44, 0.36, 0.19), bevel_width=0.010, bevel_segments=1, mat_idx=mi["spacex_slate"]
    )
    geo.add_beveled_box(
        bm, (3.30, 0.0, 0.102), (0.38, 0.30, 0.018), bevel_width=0.003, bevel_segments=1, mat_idx=mi["caution_yellow"]
    )
    # Patín corto inferior bajo el cabezal (z_local = -0.22 m -> Z_world = 0.50 m)
    geo.add_structural_beam(bm, (2.68, 0.0, -0.04), (2.68, 0.0, -0.22), profile="RHS", height=0.07, width=0.07, web_t=0.010, mat_idx=mi["structural_steel"])
    geo.add_beveled_box(bm, (2.68, 0.0, -0.24), (0.28, 0.18, 0.035), bevel_width=0.005, bevel_segments=1, mat_idx=mi["rubber_pad"])

    # 4. GRAN EMPUÑADURA / ARGOLLA DE TIRO REFORZADA (extremo delantero X_local = 3.52..4.00 m => X_world = -8.76 m)
    # Vástago amortiguador cromado + cuello forjado
    geo.add_cylinder_between(bm, (3.48, 0.0, 0.0), (3.64, 0.0, 0.0), r0=0.055, segs=segs, mat_idx=mi["chrome_rod"])
    # Gran argolla/aro toroidal sólido de tiro (radio ext 0.21 m, int 0.125 m, espesor 0.080 m) centrado en x_local = 3.79 m
    geo._add_hollow_ring_solid(
        bm,
        Vector((3.79, 0.0, 0.0)),
        Vector((0.0, 0.0, 1.0)),
        outer_r=0.210,
        inner_r=0.125,
        thickness=0.082,
        segs=20 if is_cinema else 14,
        mat_idx=mi["cast_iron"],
    )
    # Asas laterales amarillas de maniobra manual en la cabeza del mango (muy legibles en plano general!)
    for sgn in (-1.0, 1.0):
        geo.add_cylinder_between(
            bm, (3.40, sgn * 0.18, 0.03), (3.40, sgn * 0.42, 0.03), r0=0.022, segs=8, mat_idx=mi["caution_yellow"]
        )
        geo.add_cylinder_between(
            bm, (3.32, sgn * 0.42, 0.03), (3.62, sgn * 0.42, 0.03), r0=0.024, segs=8, mat_idx=mi["rubber_pad"]
        )

    # 5. Manguera hidráulica / cable de freno guiado a lo largo del brazo izquierdo con racor de latón
    geo.add_catenary_hose(
        bm,
        (0.10, _arm_y(0.10) - 0.10, 0.06),
        (1.75, _arm_y(1.75) - 0.10, 0.06),
        sag=0.09,
        radius=0.017,
        segs_length=8,
        segs_radial=6,
        add_fittings=True,
        mat_hose_idx=mi["rubber_hose"],
        mat_fitting_idx=mi["brass"],
    )
    geo.add_catenary_hose(
        bm,
        (1.75, _arm_y(1.75) - 0.10, 0.06),
        (3.25, 0.15, 0.07),
        sag=0.08,
        radius=0.017,
        segs_length=8,
        segs_radial=6,
        add_fittings=True,
        mat_hose_idx=mi["rubber_hose"],
        mat_fitting_idx=mi["brass"],
    )

    tow_obj = geo.finish_bmesh_to_object(
        "MCH_34_TowBar_AFrame",
        bm,
        mat_list,
        coll,
        parent=None,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=32.0,
    )
    _add_edge_split_modifier(tow_obj)
    _bind_object_to_bone_at_head(tow_obj, arm_obj, "CTRL_TowBar_Pitch", BONE_TOW_LEN)
    return tow_obj


def _build_rig_armature(
    coll: bpy.types.Collection,
    root: bpy.types.Object,
    bogie_centers: Sequence[Tuple[float, float, float]],
) -> bpy.types.Object:
    """Construye el Armature profesional `Rig_MCH_34` con ejes locales limpios y 0 drivers Python."""
    bones_spec: List[Dict[str, object]] = [
        # Root en (0, 0, 0), ejes locales == XYZ mundiales
        {
            "name": "Root",
            "head": (0.0, 0.0, 0.0),
            "tail": (0.0, BONE_CTRL_LEN, 0.0),
            "parent": None,
            "roll_deg": 0.0,
            "use_deform": False,
        },
        # CTRL_Wheel_Spin: rot_y ilimitada (+dx / WHEEL_R), X/Z bloqueados
        {
            "name": "CTRL_Wheel_Spin",
            "head": (0.0, 0.0, WHEEL_R),
            "tail": (0.0, BONE_CTRL_LEN, WHEEL_R),
            "parent": "Root",
            "roll_deg": 0.0,
            "use_deform": False,
            "rot_limits_deg": {"x": (0.0, 0.0), "z": (0.0, 0.0)},
        },
        # CTRL_Bogie_SteerZ: rot_z en [-180°, +180°], X/Y bloqueados
        {
            "name": "CTRL_Bogie_SteerZ",
            "head": (0.0, 0.0, BOGIE_STEER_Z),
            "tail": (0.0, BONE_CTRL_LEN, BOGIE_STEER_Z),
            "parent": "Root",
            "roll_deg": 0.0,
            "use_deform": False,
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (-180.0, 180.0)},
        },
        # CTRL_Clamps_Close: location.x en [0.00 m (cerrado r=4.50 m), +0.30 m (abierto r=4.80 m)]
        {
            "name": "CTRL_Clamps_Close",
            "head": (0.0, 0.0, SEAT_Z),
            "tail": (0.0, BONE_CTRL_LEN, SEAT_Z),
            "parent": "Root",
            "roll_deg": 0.0,
            "use_deform": False,
            "loc_limits_m": {"x": (0.0, CLAMP_OPEN_STROKE), "y": (0.0, 0.0), "z": (0.0, 0.0)},
        },
        # CTRL_ParkingLegs_Z: location.z en [0.00 m (apoyadas Z=0.00 m), +0.35 m (retraídas Z=0.35 m)]
        {
            "name": "CTRL_ParkingLegs_Z",
            "head": (0.0, 0.0, 0.0),
            "tail": (0.0, BONE_CTRL_LEN, 0.0),
            "parent": "Root",
            "roll_deg": 0.0,
            "use_deform": False,
            "loc_limits_m": {"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (0.0, LEG_RETRACT_STROKE)},
        },
        # CTRL_TowBar_Pitch: tail hacia -Y y roll alineado a +Z => local +X = -X mundial (avance lanza).
        # Así rotation_euler.y = 0.0 es horizontal y rotation_euler.y < 0 (ej. -0.55 rad) LEVANTA la lanza!
        {
            "name": "CTRL_TowBar_Pitch",
            "head": (TOW_HINGE_X, 0.0, TOW_HINGE_Z),
            "tail": (TOW_HINGE_X, -BONE_TOW_LEN, TOW_HINGE_Z),
            "parent": "Root",
            "roll_deg": 0.0,
            "use_deform": False,
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (-75.0, 8.0), "z": (0.0, 0.0)},
        },
    ]

    # 12 parejas de huesos Bogie_Steer_01..12 -> Bogie_Wheel_01..12 integrados bajo el anillo
    for idx_b, (bx, by, _) in enumerate(bogie_centers, start=1):
        steer_name = f"Bogie_Steer_{idx_b:02d}"
        wheel_name = f"Bogie_Wheel_{idx_b:02d}"
        bones_spec.append(
            {
                "name": steer_name,
                "head": (bx, by, BOGIE_STEER_Z),
                "tail": (bx, by + BONE_BOGIE_LEN, BOGIE_STEER_Z),
                "parent": "Root",
                "roll_deg": 0.0,
                "use_deform": False,
            }
        )
        bones_spec.append(
            {
                "name": wheel_name,
                "head": (bx, by, WHEEL_R),
                "tail": (bx, by + BONE_BOGIE_LEN, WHEEL_R),
                "parent": steer_name,
                "roll_deg": 0.0,
                "use_deform": False,
            }
        )

    # 12 huesos radiales ClampJaw_01..12 (local +X = radial hacia afuera, local +Z = arriba)
    for k in range(CLAMP_COUNT):
        a = (2.0 * math.pi * k) / CLAMP_COUNT
        ca, sa = math.cos(a), math.sin(a)
        hx, hy, hz = 4.650 * ca, 4.650 * sa, SEAT_Z
        tx, ty, tz = hx - sa * BONE_CLAMP_LEN, hy + ca * BONE_CLAMP_LEN, hz
        bones_spec.append(
            {
                "name": f"ClampJaw_{k + 1:02d}",
                "head": (hx, hy, hz),
                "tail": (tx, ty, tz),
                "parent": "Root",
                "roll_deg": 0.0,
                "use_deform": False,
            }
        )

    arm_obj = geo.create_armature_rig(ARMATURE_NAME, bones_spec, coll, parent=root, location=(0.0, 0.0, 0.0))

    # Alinear eje local +Z de todos los huesos con +Z mundial
    view_layer = bpy.context.view_layer
    for o in view_layer.objects:
        o.select_set(False)
    arm_obj.select_set(True)
    view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        for eb in arm_obj.data.edit_bones:
            eb.align_roll(Vector((0.0, 0.0, 1.0)))
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")

    # Restricciones nativas Pose Mode (0 drivers Python)
    for idx_b in range(1, len(bogie_centers) + 1):
        pb_steer = arm_obj.pose.bones[f"Bogie_Steer_{idx_b:02d}"]
        c_st = pb_steer.constraints.new(type="COPY_ROTATION")
        c_st.target = arm_obj
        c_st.subtarget = "CTRL_Bogie_SteerZ"
        c_st.owner_space = "LOCAL"
        c_st.target_space = "LOCAL"
        c_st.use_x = False
        c_st.use_y = False
        c_st.use_z = True

        pb_wheel = arm_obj.pose.bones[f"Bogie_Wheel_{idx_b:02d}"]
        c_wh = pb_wheel.constraints.new(type="COPY_ROTATION")
        c_wh.target = arm_obj
        c_wh.subtarget = "CTRL_Wheel_Spin"
        c_wh.owner_space = "LOCAL"
        c_wh.target_space = "LOCAL"
        c_wh.use_x = False
        c_wh.use_y = True
        c_wh.use_z = False

    for k in range(1, CLAMP_COUNT + 1):
        pb_jaw = arm_obj.pose.bones[f"ClampJaw_{k:02d}"]
        c_cl = pb_jaw.constraints.new(type="COPY_LOCATION")
        c_cl.target = arm_obj
        c_cl.subtarget = "CTRL_Clamps_Close"
        c_cl.owner_space = "LOCAL"
        c_cl.target_space = "LOCAL"
        c_cl.use_x = True
        c_cl.use_y = False
        c_cl.use_z = False

    return arm_obj


def build_asset(profile: str = "CINEMA") -> Dict[str, object]:
    prof = profile.upper()
    is_cinema = prof == "CINEMA"
    coll, root = geo.create_asset_hierarchy(ASSET_ID, clear_existing=True)
    mat_list, mi = _build_materials(prof)

    # 12 bogies industriales integrados bajo los 12 puntos medios del anillo dodecagonal (15°, 45°, ..., 345°)
    bogie_centers: List[Tuple[float, float, float]] = []
    for k in range(BOGIE_COUNT):
        ang = math.radians(15.0 + 30.0 * k)
        bogie_centers.append((BOGIE_R * math.cos(ang), BOGIE_R * math.sin(ang), ang))

    # ==========================================================================
    # 1. ARMATURE PROFESIONAL `Rig_MCH_34`
    # ==========================================================================
    arm_obj = _build_rig_armature(coll, root, bogie_centers)

    # ==========================================================================
    # 2. ESTRUCTURA PRINCIPAL DE LA BASE: ANILLO DODECAGONAL H + BASTIDOR `#`
    #    + CORONAS DE BOGIES + SOPORTES DE LANZA + CAJA HIDRÁULICA + 4 BALIZAS LED
    # ==========================================================================
    bm_frame = bmesh.new()

    # 2a. Anillo poligonal de 12 lados en perfil H-beam robusto (Z = 0.850..1.170 m, R_vert = 4.640 m => Ø 9.28 m)
    ring_pts = [
        (RING_VERT_R * math.cos(2.0 * math.pi * k / CLAMP_COUNT), RING_VERT_R * math.sin(2.0 * math.pi * k / CLAMP_COUNT))
        for k in range(CLAMP_COUNT)
    ]
    for k in range(CLAMP_COUNT):
        p0 = ring_pts[k]
        p1 = ring_pts[(k + 1) % CLAMP_COUNT]
        geo.add_structural_beam(
            bm_frame,
            (p0[0], p0[1], RING_Z_MID),
            (p1[0], p1[1], RING_Z_MID),
            profile="H",
            height=0.32,
            width=0.34,
            web_t=0.024,
            flange_t=0.028,
            bevel_width=0.0,
            mat_idx=mi["spacex_slate"],
        )
        # Franja reflectante amarillo-negro nítida en la cara exterior del alma de cada segmento
        mid_a = math.radians(15.0 + 30.0 * k)
        ca_m, sa_m = math.cos(mid_a), math.sin(mid_a)
        r_stripe = BOGIE_R + 0.168
        geo.add_beveled_box(
            bm_frame,
            (r_stripe * ca_m, r_stripe * sa_m, RING_Z_MID),
            (0.020, 1.55, 0.145),
            rot_euler=(0.0, 0.0, mid_a),
            bevel_width=0.002,
            bevel_segments=1,
            mat_idx=mi["hazard_stripes"],
        )
        # Cartela radial de refuerzo en cada vértice
        a_v = (2.0 * math.pi * k) / CLAMP_COUNT
        geo.add_beveled_box(
            bm_frame,
            (4.50 * math.cos(a_v), 4.50 * math.sin(a_v), RING_Z_MID),
            (0.48, 0.045, 0.25),
            rot_euler=(0.0, 0.0, a_v),
            bevel_width=0.003,
            bevel_segments=1,
            mat_idx=mi["structural_steel"],
        )

    # 2b. Bastidor interno en `#` de vigas H enrasado a la misma cota Z = 0.850..1.170 m
    for y_beam in (-1.60, 1.60):
        geo.add_structural_beam(
            bm_frame,
            (-4.20, y_beam, RING_Z_MID),
            (4.20, y_beam, RING_Z_MID),
            profile="H",
            height=0.32,
            width=0.28,
            web_t=0.022,
            flange_t=0.026,
            bevel_width=0.0,
            mat_idx=mi["spacex_slate"],
        )
    for x_beam in (-1.60, 1.60):
        geo.add_structural_beam(
            bm_frame,
            (x_beam, -4.20, RING_Z_MID),
            (x_beam, 4.20, RING_Z_MID),
            profile="H",
            height=0.32,
            width=0.28,
            web_t=0.022,
            flange_t=0.026,
            bevel_width=0.0,
            mat_idx=mi["spacex_slate"],
        )
    # Placas de empalme atornilladas en los 4 cruces `#` + 4 diagonales RHS hacia el anillo
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            geo.add_beveled_box(
                bm_frame, (sx * 1.60, sy * 1.60, RING_Z_TOP + 0.012), (0.50, 0.50, 0.024), bevel_width=0.003, bevel_segments=1, mat_idx=mi["structural_steel"]
            )
            if is_cinema:
                for dx in (-0.17, 0.17):
                    for dy in (-0.17, 0.17):
                        geo.add_hex_bolt(
                            bm_frame,
                            (sx * 1.60 + dx, sy * 1.60 + dy, RING_Z_TOP + 0.024),
                            normal=(0.0, 0.0, 1.0),
                            bolt_radius=0.013,
                            head_height=0.011,
                            with_washer=False,
                            mat_idx=mi["galvanized"],
                        )
            geo.add_structural_beam(
                bm_frame,
                (sx * 1.60, sy * 1.60, RING_Z_MID),
                (sx * 3.16, sy * 3.16, RING_Z_MID),
                profile="RHS",
                height=0.22,
                width=0.22,
                web_t=0.018,
                bevel_width=0.0,
                mat_idx=mi["structural_steel"],
            )

    # 2c. 12 Coronas superiores fijas de giro de los bogies soldadas a la cara inferior del anillo (Z = 0.800..0.855 m)
    for bx, by, ang in bogie_centers:
        geo.add_beveled_box(
            bm_frame, (bx, by, 0.840), (0.52, 0.52, 0.032), rot_euler=(0.0, 0.0, ang), bevel_width=0.004, bevel_segments=1, mat_idx=mi["structural_steel"]
        )
        geo.add_cylinder_between(
            bm_frame, (bx, by, BOGIE_STEER_Z), (bx, by, 0.835), r0=0.245, segs=12 if is_cinema else 8, mat_idx=mi["cast_iron"]
        )

    # 2d. Horquillas delanteras reforzadas en -X para bisagra del mango grande (X = -4.760 m, Y = ±1.120 m, Z = 0.720 m)
    # Vigas de transferencia desde el anillo/bastidor hacia las dos bisagras
    geo.add_structural_beam(
        bm_frame,
        (-4.52, -1.32, 0.88),
        (-4.52, 1.32, 0.88),
        profile="RHS",
        height=0.22,
        width=0.24,
        web_t=0.018,
        bevel_width=0.0,
        mat_idx=mi["spacex_slate"],
    )
    for sgn in (-1.0, 1.0):
        yc = sgn * TOW_ARM_Y_HALF
        # Ménsula inferior robusta que baja desde la viga frontal hasta la bisagra Z = 0.720 m
        geo.add_beveled_box(
            bm_frame, (-4.56, yc, 0.78), (0.38, 0.34, 0.24), bevel_width=0.008, bevel_segments=1, mat_idx=mi["spacex_slate"]
        )
        # 2 orejetas de horquilla flanqueando el ojal de la lanza
        for dy_ear in (-0.125, 0.125):
            geo.add_beveled_box(
                bm_frame, (-4.73, yc + dy_ear, TOW_HINGE_Z), (0.28, 0.048, 0.22), bevel_width=0.006, bevel_segments=1, mat_idx=mi["structural_steel"]
            )

    # 2e. Caja hidráulica compacta + HMI + colector integrada en el propio bastidor (sin PPU SPMT roja)
    geo.add_beveled_box(
        bm_frame, (-3.40, -1.60, 0.99), (0.85, 0.52, 0.44), bevel_width=0.010, bevel_segments=1, mat_idx=mi["spacex_slate"]
    )
    geo.add_beveled_box(
        bm_frame, (-3.40, -1.87, 1.03), (0.48, 0.03, 0.30), bevel_width=0.004, bevel_segments=1, mat_idx=mi["galvanized"]
    )
    geo.add_beveled_box(
        bm_frame, (-3.48, -1.89, 1.06), (0.24, 0.02, 0.16), bevel_width=0.002, bevel_segments=1, mat_idx=mi["hmi_screen"]
    )
    # Botón seta E-Stop rojo + racores de latón
    geo.add_cylinder_between(bm_frame, (-3.24, -1.87, 1.04), (-3.24, -1.92, 1.04), r0=0.026, segs=8, mat_idx=mi["safety_red"])
    for dx_r in (-0.18, -0.06, 0.06, 0.18):
        geo.add_cylinder_between(bm_frame, (-3.40 + dx_r, -1.35, 0.88), (-3.40 + dx_r, -1.26, 0.88), r0=0.016, segs=6, mat_idx=mi["brass"])
    # Placa WLL en lado trasero +X
    geo.add_beveled_box(
        bm_frame, (4.68, 0.0, RING_Z_MID), (0.022, 0.60, 0.22), bevel_width=0.002, bevel_segments=1, mat_idx=mi["wll_plate"]
    )

    # 2f. 4 Balizas LED ámbar giratorias/emisivas con jaula protectora en el perímetro (45°, 135°, 225°, 315°)
    beacon_segs = 12 if is_cinema else 8
    for deg in BEACON_ANGLES_DEG:
        a = math.radians(deg)
        bx, by = BEACON_R * math.cos(a), BEACON_R * math.sin(a)
        # Ménsula soldada al flanco del anillo
        geo.add_beveled_box(
            bm_frame,
            ((BEACON_R - 0.08) * math.cos(a), (BEACON_R - 0.08) * math.sin(a), 1.135),
            (0.24, 0.18, 0.045),
            rot_euler=(0.0, 0.0, a),
            bevel_width=0.004,
            bevel_segments=1,
            mat_idx=mi["spacex_slate"],
        )
        geo.add_cylinder_between(bm_frame, (bx, by, 1.155), (bx, by, 1.220), r0=0.072, segs=beacon_segs, mat_idx=mi["cast_iron"])
        geo.add_cylinder_between(bm_frame, (bx, by, 1.220), (bx, by, 1.375), r0=0.062, r1=0.052, segs=beacon_segs, mat_idx=mi["led_amber"])
        geo.add_cylinder_between(bm_frame, (bx, by, 1.375), (bx, by, 1.400), r0=0.052, r1=0.024, segs=beacon_segs, mat_idx=mi["led_amber"])
        for k_bar in range(4):
            ang_b = (math.pi * 0.5) * k_bar + math.pi * 0.25
            px = bx + 0.074 * math.cos(ang_b)
            py = by + 0.074 * math.sin(ang_b)
            geo.add_cylinder_between(bm_frame, (px, py, 1.200), (px, py, 1.415), r0=0.006, segs=5, mat_idx=mi["cast_iron"])
        geo.add_cylinder_between(bm_frame, (bx, by, 1.408), (bx, by, 1.422), r0=0.076, segs=beacon_segs, mat_idx=mi["cast_iron"])

    frame_obj = geo.finish_bmesh_to_object(
        "MCH_34_Base_Frame_And_Ring",
        bm_frame,
        mat_list,
        coll,
        parent=None,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=32.0,
    )
    _add_edge_split_modifier(frame_obj)
    _bind_object_to_bone_at_head(frame_obj, arm_obj, "Root", BONE_CTRL_LEN)

    # ==========================================================================
    # 3. 12 BOGIES DOBLES INDUSTRIALES INTEGRADOS (YUGOS + 24 RUEDAS MACIZAS)
    # ==========================================================================
    me_yoke = _create_shared_bogie_yoke_mesh(mat_list, mi, is_cinema=is_cinema)
    me_wheel = _create_shared_wheel_mesh(mat_list, mi, is_cinema=is_cinema)

    for idx_b in range(1, BOGIE_COUNT + 1):
        y_obj = bpy.data.objects.new(f"MCH_34_BogieYoke_{idx_b:02d}", me_yoke)
        coll.objects.link(y_obj)
        _add_edge_split_modifier(y_obj)
        _bind_object_to_bone_at_head(y_obj, arm_obj, f"Bogie_Steer_{idx_b:02d}", BONE_BOGIE_LEN)

        w_obj = bpy.data.objects.new(f"MCH_34_BogieWheelPair_{idx_b:02d}", me_wheel)
        coll.objects.link(w_obj)
        _add_edge_split_modifier(w_obj)
        _bind_object_to_bone_at_head(w_obj, arm_obj, f"Bogie_Wheel_{idx_b:02d}", BONE_BOGIE_LEN)

    # ==========================================================================
    # 4. 12 CUNAS DE POLIURETANO CON GUÍAS EN V (r = 4.500 m, Z_seat = 1.250 m)
    #    + 12 CARCASAS/CILINDROS HIDRÁULICOS + 12 MORDAZAS RADIALES MÓVILES
    # ==========================================================================
    bm_clamps_fixed = bmesh.new()
    for k in range(CLAMP_COUNT):
        a = (2.0 * math.pi * k) / CLAMP_COUNT
        xform = Matrix.Rotation(a, 4, "Z")

        # Placa base radial atornillada sobre el anillo (Z = 1.170..1.195 m, r = 4.30..5.06 m)
        geo.add_beveled_box(
            bm_clamps_fixed,
            tuple(xform @ Vector((4.680, 0.0, 1.1825))),
            (0.76, 0.52, 0.025),
            rot_euler=(0.0, 0.0, a),
            bevel_width=0.003,
            bevel_segments=1,
            mat_idx=mi["structural_steel"],
        )

        # CUNA DE APOYO DE POLIURETANO/GOMA OSCURA con plano superior EXACTO en Z_seat = 1.250 m
        geo.add_beveled_box(
            bm_clamps_fixed,
            tuple(xform @ Vector((BARREL_R, 0.0, 1.2225))),
            (0.120, 0.50, 0.055),
            rot_euler=(0.0, 0.0, a),
            bevel_width=0.004,
            bevel_segments=1,
            mat_idx=mi["rubber_pad"],
        )

        # Guía cónica interior en V (rampa poliuretano + respaldo amarillo)
        _add_prism_extrude_y(
            bm_clamps_fixed,
            [(4.345, 1.195), (4.440, 1.195), (4.440, SEAT_Z), (4.365, 1.395), (4.345, 1.395)],
            -0.235,
            0.235,
            mat_idx=mi["rubber_pad"],
            xform=xform,
        )
        _add_prism_extrude_y(
            bm_clamps_fixed,
            [(4.305, 1.195), (4.345, 1.195), (4.345, 1.395), (4.315, 1.395)],
            -0.230,
            0.230,
            mat_idx=mi["caution_yellow"],
            xform=xform,
        )

        # Guías cónicas exteriores gemelas en V (flanqueando la mordaza radial)
        for sy_cheek in (-0.185, 0.185):
            _add_prism_extrude_y(
                bm_clamps_fixed,
                [(4.560, 1.195), (4.655, 1.195), (4.655, 1.370), (4.635, 1.370), (4.560, SEAT_Z)],
                sy_cheek - 0.055,
                sy_cheek + 0.055,
                mat_idx=mi["rubber_pad"],
                xform=xform,
            )
            _add_prism_extrude_y(
                bm_clamps_fixed,
                [(4.655, 1.195), (4.695, 1.195), (4.685, 1.370), (4.655, 1.370)],
                sy_cheek - 0.052,
                sy_cheek + 0.052,
                mat_idx=mi["caution_yellow"],
                xform=xform,
            )

        # Carriles guía fijos de la mordaza radial (r = 4.62..5.08 m, Z = 1.195..1.295 m)
        for sy_rail in (-0.108, 0.108):
            geo.add_beveled_box(
                bm_clamps_fixed,
                tuple(xform @ Vector((4.850, sy_rail, 1.245))),
                (0.46, 0.036, 0.100),
                rot_euler=(0.0, 0.0, a),
                bevel_width=0.004,
                bevel_segments=1,
                mat_idx=mi["spacex_slate"],
            )
        geo.add_beveled_box(
            bm_clamps_fixed,
            tuple(xform @ Vector((5.085, 0.0, 1.245))),
            (0.032, 0.252, 0.105),
            rot_euler=(0.0, 0.0, a),
            bevel_width=0.003,
            bevel_segments=1,
            mat_idx=mi["structural_steel"],
        )

        # Cilindro hidráulico fijo bajo el ala superior del anillo (r = 4.24..4.66 m, Z = 1.070 m)
        geo.add_cylinder_between(
            bm_clamps_fixed,
            tuple(xform @ Vector((4.240, 0.0, 1.070))),
            tuple(xform @ Vector((4.660, 0.0, 1.070))),
            r0=0.048,
            segs=10 if is_cinema else 8,
            mat_idx=mi["cast_iron"],
        )
        geo.add_cylinder_between(
            bm_clamps_fixed,
            tuple(xform @ Vector((4.630, 0.0, 1.070))),
            tuple(xform @ Vector((4.675, 0.0, 1.070))),
            r0=0.056,
            segs=10 if is_cinema else 8,
            mat_idx=mi["structural_steel"],
        )
        geo.add_cylinder_between(
            bm_clamps_fixed,
            tuple(xform @ Vector((4.340, 0.045, 1.070))),
            tuple(xform @ Vector((4.340, 0.095, 1.070))),
            r0=0.015,
            segs=6,
            mat_idx=mi["brass"],
        )

    clamps_fixed_obj = geo.finish_bmesh_to_object(
        "MCH_34_ClampBodies_12",
        bm_clamps_fixed,
        mat_list,
        coll,
        parent=None,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=32.0,
    )
    _add_edge_split_modifier(clamps_fixed_obj)
    _bind_object_to_bone_at_head(clamps_fixed_obj, arm_obj, "Root", BONE_CTRL_LEN)

    me_jaw = _create_shared_clamp_jaw_mesh(mat_list, mi, is_cinema=is_cinema)
    for k in range(1, CLAMP_COUNT + 1):
        jaw_obj = bpy.data.objects.new(f"MCH_34_ClampJaw_{k:02d}", me_jaw)
        coll.objects.link(jaw_obj)
        _add_edge_split_modifier(jaw_obj)
        _bind_object_to_bone_at_head(jaw_obj, arm_obj, f"ClampJaw_{k:02d}", BONE_CLAMP_LEN)

    # ==========================================================================
    # 5. 4 PATAS ESTABILIZADORAS HIDRÁULICAS COMPACTAS (`CTRL_ParkingLegs_Z`)
    #    Reposo (0.00 m): zapatas apoyadas en Z = 0.000 m exacto
    #    Retraídas (+0.35 m): zapatas a Z = +0.350 m limpiamente sobre el suelo
    # ==========================================================================
    bm_leg_slv = bmesh.new()
    bm_leg_in = bmesh.new()

    for deg in LEG_ANGLES_DEG:
        a = math.radians(deg)
        ca, sa = math.cos(a), math.sin(a)
        lx, ly = LEG_R * ca, LEG_R * sa

        # Ménsula corta soldada al vértice del anillo (r = 4.55..4.86 m, Z = 0.850..1.160 m)
        geo.add_beveled_box(
            bm_leg_slv,
            (4.70 * ca, 4.70 * sa, 1.005),
            (0.36, 0.28, 0.30),
            rot_euler=(0.0, 0.0, a),
            bevel_width=0.006,
            bevel_segments=1,
            mat_idx=mi["spacex_slate"],
        )
        # Camisa exterior fija RHS (Z = 0.560..1.160 m, enrasada bajo la placa de mordaza Z = 1.170 m)
        geo.add_structural_beam(
            bm_leg_slv,
            (lx, ly, 0.560),
            (lx, ly, 1.160),
            profile="RHS",
            height=0.25,
            width=0.25,
            web_t=0.020,
            bevel_width=0.0,
            mat_idx=mi["spacex_slate"],
        )
        # Collarín reflectante amarillo-negro en boca inferior de la camisa (Z = 0.560..0.640 m)
        geo.add_beveled_box(
            bm_leg_slv, (lx, ly, 0.600), (0.275, 0.275, 0.080), rot_euler=(0.0, 0.0, a), bevel_width=0.003, bevel_segments=1, mat_idx=mi["hazard_stripes"]
        )
        # Racor hidráulico superior en latón
        geo.add_cylinder_between(
            bm_leg_slv,
            (lx - 0.12 * ca, ly - 0.12 * sa, 1.10),
            (lx - 0.20 * ca, ly - 0.20 * sa, 1.10),
            r0=0.016,
            segs=6,
            mat_idx=mi["brass"],
        )

        # --- PARTE MÓVIL (`MCH_34_ParkingLegs_4_Inner`, en Z = 0.000 m cuando CTRL_ParkingLegs_Z = 0.00) ---
        # Suela de goma antideslizante tocando exactamente Z = 0.000..0.016 m
        geo.add_beveled_box(
            bm_leg_in, (lx, ly, 0.008), (0.48, 0.48, 0.016), rot_euler=(0.0, 0.0, a), bevel_width=0.003, bevel_segments=1, mat_idx=mi["rubber_pad"]
        )
        # Zapata ancha amarilla industrial (Z = 0.016..0.062 m, 0.50 x 0.50 m)
        geo.add_beveled_box(
            bm_leg_in, (lx, ly, 0.039), (0.50, 0.50, 0.046), rot_euler=(0.0, 0.0, a), bevel_width=0.005, bevel_segments=1, mat_idx=mi["caution_yellow"]
        )
        # Rótula + 4 cartelas amarillas (Z = 0.062..0.140 m -> al subir +0.35 m queda en 0.490 m < 0.560 m!)
        geo.add_cylinder_between(
            bm_leg_in, (lx, ly, 0.062), (lx, ly, 0.140), r0=0.125, r1=0.110, segs=12 if is_cinema else 8, mat_idx=mi["cast_iron"]
        )
        for k_rib in range(4):
            ang_rib = a + 0.5 * math.pi * k_rib
            geo.add_beveled_box(
                bm_leg_in,
                (lx + 0.155 * math.cos(ang_rib), ly + 0.155 * math.sin(ang_rib), 0.095),
                (0.15, 0.032, 0.065),
                rot_euler=(0.0, 0.0, ang_rib),
                bevel_width=0.003,
                bevel_segments=1,
                mat_idx=mi["caution_yellow"],
            )
        # Vástago telescópico cromado (Z = 0.140..0.790 m -> al subir +0.35 m llega a 1.140 m < 1.160 m!)
        geo.add_structural_beam(
            bm_leg_in,
            (lx, ly, 0.140),
            (lx, ly, 0.790),
            profile="RHS",
            height=0.18,
            width=0.18,
            web_t=0.015,
            bevel_width=0.0,
            mat_idx=mi["chrome_rod"],
        )
        # Pasador de seguridad en latón
        geo.add_cylinder_between(
            bm_leg_in,
            (lx - 0.125 * sa, ly + 0.125 * ca, 0.340),
            (lx + 0.125 * sa, ly - 0.125 * ca, 0.340),
            r0=0.016,
            segs=8,
            mat_idx=mi["brass"],
        )

    leg_slv_obj = geo.finish_bmesh_to_object(
        "MCH_34_ParkingLegs_4_Sleeves",
        bm_leg_slv,
        mat_list,
        coll,
        parent=None,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=32.0,
    )
    _add_edge_split_modifier(leg_slv_obj)
    _bind_object_to_bone_at_head(leg_slv_obj, arm_obj, "Root", BONE_CTRL_LEN)

    leg_in_obj = geo.finish_bmesh_to_object(
        "MCH_34_ParkingLegs_4_Inner",
        bm_leg_in,
        mat_list,
        coll,
        parent=None,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=32.0,
    )
    _add_edge_split_modifier(leg_in_obj)
    _bind_object_to_bone_at_head(leg_in_obj, arm_obj, "CTRL_ParkingLegs_Z", BONE_CTRL_LEN)

    # ==========================================================================
    # 6. GRAN MANGO / LANZA DE TIRO EN A (`MCH_34_TowBar_AFrame`, -X, ~4.00 m)
    # ==========================================================================
    _build_tow_bar_object(mat_list, mi, coll, arm_obj, is_cinema=is_cinema)

    # ==========================================================================
    # 7. GROUNDING EXACTO, DEDUPLICACIÓN DE MATERIALES Y MÉTRICAS
    # ==========================================================================
    bpy.context.view_layer.update()
    shift_z = geo.ground_asset_to_z0(root, tolerance=5e-4)
    bpy.context.view_layer.update()
    pbr.deduplicate_materials()

    bounds = geo.compute_hierarchy_bounds(root)
    deps = bpy.context.evaluated_depsgraph_get()
    total_tris = 0
    for obj in coll.all_objects:
        if obj.type == "MESH" and not obj.hide_viewport:
            ev = obj.evaluated_get(deps)
            me = ev.to_mesh()
            me.calc_loop_triangles()
            total_tris += len(me.loop_triangles)
            ev.to_mesh_clear()

    return {
        "profile": prof,
        "coll": coll,
        "root": root,
        "armature": arm_obj,
        "tris": total_tris,
        "bounds": bounds,
        "shift_z": shift_z,
    }


def _export_glb(glb_path: Path) -> None:
    pbr.clamp_materials_for_webgl()
    for o in bpy.context.view_layer.objects:
        o.select_set(o.type in ("MESH", "ARMATURE", "EMPTY") and not o.hide_viewport)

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


def main() -> int:
    bpy.context.preferences.filepaths.save_version = 0
    args = _parse_args(sys.argv)
    blend_path = Path(config_paths.get_machinery_blend_path(ASSET_ID, FAMILY))
    glb_path = Path(config_paths.get_machinery_glb_path(ASSET_ID))

    if args.profile in ("CINEMA", "BOTH"):
        res_b = build_asset(profile="CINEMA")
        blend_path.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
        blend1 = Path(str(blend_path) + "1")
        if blend1.exists():
            blend1.unlink()
        print(
            f"[PERFIL B] Guardado {blend_path} | tris={res_b['tris']} | "
            f"min={[round(v, 4) for v in res_b['bounds']['min']]} | "
            f"max={[round(v, 4) for v in res_b['bounds']['max']]} | "
            f"size={[round(v, 4) for v in res_b['bounds']['size']]} | shift_z={res_b['shift_z']:.5f}"
        )

    if args.profile in ("WEBGL", "BOTH"):
        res_a = build_asset(profile="WEBGL")
        _export_glb(glb_path)
        print(
            f"[PERFIL A] Exportado {glb_path} | tris_src={res_a['tris']} | "
            f"size={[round(v, 4) for v in res_a['bounds']['size']]}"
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())
