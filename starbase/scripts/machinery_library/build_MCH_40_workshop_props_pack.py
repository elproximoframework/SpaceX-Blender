#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_40_workshop_props_pack.py
===================================
Constructor paramétrico 100% original en Python/BMesh para Blender 5.1.2 (AgX):
  `MCH_40_workshop_props_pack` — Pack modular de realismo industrial,
  equipamiento de taller y vehículo pickup de escolta nocturna (B23-05A).

Envolvente exacta: 8.00 m (X) x 6.00 m (Y) x 4.50 m (Z), base Z = 0.000 m,
origen (0, 0, 0). Rigging: `CTRL_Empty` con 4 controles articulados:
  - CTRL_Escort_Beacons (rot Z)
  - CTRL_LightTower_MastZ (loc Z)
  - CTRL_ToolCart_Drawers (loc Y)
  - CTRL_HMI_Screen (rot X)

Uso CLI:
  blender --background --factory-startup --python build_MCH_40_workshop_props_pack.py -- --profile BOTH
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

ASSET_ID = "MCH_40_workshop_props_pack"
FAMILY = "W7"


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


def _add_limit_rot(
    obj: bpy.types.Object,
    x: Tuple[float, float] | None = None,
    y: Tuple[float, float] | None = None,
    z: Tuple[float, float] | None = None,
) -> None:
    con = obj.constraints.new(type="LIMIT_ROTATION")
    con.owner_space = "LOCAL"
    for ax, rng in (("x", x), ("y", y), ("z", z)):
        if rng is not None:
            setattr(con, f"use_limit_{ax}", True)
            setattr(con, f"min_{ax}", math.radians(rng[0]))
            setattr(con, f"max_{ax}", math.radians(rng[1]))


def _add_limit_loc(
    obj: bpy.types.Object,
    x: Tuple[float, float] | None = None,
    y: Tuple[float, float] | None = None,
    z: Tuple[float, float] | None = None,
) -> None:
    con = obj.constraints.new(type="LIMIT_LOCATION")
    con.owner_space = "LOCAL"
    for ax, rng in (("x", x), ("y", y), ("z", z)):
        if rng is not None:
            setattr(con, f"use_min_{ax}", True)
            setattr(con, f"use_max_{ax}", True)
            setattr(con, f"min_{ax}", float(rng[0]))
            setattr(con, f"max_{ax}", float(rng[1]))


def _finish_shifted(
    name: str,
    bm: bmesh.types.BMesh,
    mats: List[bpy.types.Material],
    coll: bpy.types.Collection,
    parent: bpy.types.Object,
    parent_world_pos: Tuple[float, float, float],
    uv_scale: float = 0.5,
) -> bpy.types.Object:
    off = -Vector(parent_world_pos)
    if off.length > 1e-7:
        bmesh.ops.translate(bm, verts=bm.verts, vec=off)
    return geo.finish_bmesh_to_object(
        name,
        bm,
        mats,
        coll,
        parent=parent,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=uv_scale,
    )


def _build_material_slots(profile: str) -> Tuple[List[bpy.types.Material], Dict[str, int]]:
    lib = pbr.build_machinery_materials(profile=profile)
    lib["led_white"] = pbr.make_emissive_hmi_mat(
        "MCH_Mat_LED_White", variant="led_white", profile=profile
    )
    lib["gas_argon_green"] = pbr.make_industrial_paint_mat(
        "MCH_Mat_Gas_Argon_Green",
        hex_color="#1E6B43",
        wear_amount=0.16,
        grime_ao_strength=0.25,
        metallic=0.25,
        rough_min=0.34,
        rough_max=0.48,
        coat_weight=0.30,
        profile=profile,
    )
    lib["gas_helium_brown"] = pbr.make_industrial_paint_mat(
        "MCH_Mat_Gas_Helium_Brown",
        hex_color="#5C4033",
        wear_amount=0.16,
        grime_ao_strength=0.25,
        metallic=0.25,
        rough_min=0.34,
        rough_max=0.48,
        coat_weight=0.30,
        profile=profile,
    )

    ordered_keys = [
        "spacex_white",     # 0
        "spacex_slate",     # 1
        "structural_steel", # 2
        "galvanized",       # 3
        "steel_304l",       # 4
        "chrome_rod",       # 5
        "brass",            # 6
        "caution_yellow",   # 7
        "safety_red",       # 8
        "jlg_orange",       # 9
        "gas_argon_green",  # 10
        "gas_helium_brown", # 11
        "rubber_tire",      # 12
        "rubber_hose",      # 13
        "foam_dark",        # 14
        "cab_glass",        # 15
        "hazard_stripes",   # 16
        "safety_sign",      # 17
        "wll_plate",        # 18
        "hmi_screen",       # 19
        "led_amber",        # 20
        "led_green",        # 21
        "led_red",          # 22
        "led_white",        # 23
    ]
    mats = [lib[k] for k in ordered_keys]
    idx = {k: i for i, k in enumerate(ordered_keys)}
    return mats, idx


def _add_wheel_LOD(
    bm: bmesh.types.BMesh,
    center: Tuple[float, float, float],
    axis: Tuple[float, float, float],
    outer_radius: float,
    width: float,
    tread_lugs: int,
    segs: int,
    mat_tire_idx: int,
    mat_rim_idx: int,
    mat_bolt_idx: int,
    is_cin: bool,
) -> None:
    if is_cin:
        geo.add_wheel_tire_assembly(
            bm, center, axis=axis, outer_radius=outer_radius, width=width,
            rim_radius_ratio=0.56, tread_lugs=tread_lugs, segs=segs,
            mat_tire_idx=mat_tire_idx, mat_rim_idx=mat_rim_idx, mat_bolt_idx=mat_bolt_idx,
        )
        return
    c = Vector(center)
    ax = Vector(axis).normalized()
    w_half = width * 0.5
    rim_r = outer_radius * 0.56
    # Neumático + llanta + cubo ligeros para Perfil A (< 55k tris) manteniendo radio exacto
    r_eff = outer_radius if tread_lugs > 0 else outer_radius * 0.96
    geo.add_cylinder_between(bm, tuple(c - ax * w_half), tuple(c + ax * w_half), r0=r_eff, segs=14, bevel_caps=0.01, mat_idx=mat_tire_idx)
    geo.add_cylinder_between(bm, tuple(c - ax * (w_half * 1.02)), tuple(c + ax * (w_half * 1.02)), r0=rim_r, segs=12, bevel_caps=0.0, mat_idx=mat_rim_idx)
    geo.add_cylinder_between(bm, tuple(c - ax * (w_half * 1.06)), tuple(c + ax * (w_half * 1.06)), r0=rim_r * 0.42, segs=8, bevel_caps=0.0, mat_idx=mat_bolt_idx)


def _build_zone1_escort_pickup(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    root: bpy.types.Object,
    detail: str,
) -> List[bpy.types.Object]:
    """Zona 1: Pickup doble cabina escolta nocturna B23-05A (X in [-3.95, +1.80], Y in [+0.49, +2.61])."""
    is_cin = detail == "CINEMA"
    bseg = 2 if is_cin else 1
    wseg = 20 if is_cin else 16
    wlugs = 12 if is_cin else 6
    cseg = 16 if is_cin else 10

    g_pos = (-1.075, 1.55, 0.0)
    grp = geo.create_ctrl_empty("MCH_40_Pickup_Group", location=g_pos, coll=coll, parent=root, display_type="PLAIN_AXES", size=0.30)

    bm = bmesh.new()
    py = 1.55  # centro Y de la pickup

    # 4 ruedas todoterreno (OD = 0.84 m -> r = 0.42 m, centro Z = 0.42 m)
    for wx in (-2.75, 0.72):
        for wy_off in (-0.88, 0.88):
            _add_wheel_LOD(
                bm, (wx, py + wy_off, 0.42), axis=(0.0, 1.0, 0.0),
                outer_radius=0.4198, width=0.28,
                tread_lugs=wlugs, segs=wseg,
                mat_tire_idx=m["rubber_tire"], mat_rim_idx=m["spacex_slate"], mat_bolt_idx=m["chrome_rod"],
                is_cin=is_cin,
            )

    # Bastidor y ejes inferiores
    for sy in (-0.52, 0.52):
        geo.add_structural_beam(bm, (-3.85, py + sy, 0.52), (1.70, py + sy, 0.52), profile="C", height=0.18, width=0.07, web_t=0.010, flange_t=0.012, bevel_width=0.002, mat_idx=m["spacex_slate"])
    for ax in (-2.75, 0.72):
        geo.add_cylinder_between(bm, (ax, py - 0.80, 0.42), (ax, py + 0.80, 0.42), r0=0.065, segs=10, bevel_caps=0.004, mat_idx=m["structural_steel"])

    # Paragolpes delantero reforzado (X_max = +1.80 m) + defensa tubular + argollas + cabrestante
    geo.add_beveled_box(bm, (1.72, py, 0.56), (0.16, 2.02, 0.24), bevel_width=0.010, bevel_segments=bseg, mat_idx=m["spacex_slate"])
    geo.add_beveled_box(bm, (1.78, py, 0.62), (0.06, 0.42, 0.12), bevel_width=0.004, bevel_segments=1, mat_idx=m["structural_steel"])
    for sy in (-0.42, 0.42):
        geo.add_cylinder_between(bm, (1.74, py + sy, 0.48), (1.80, py + sy, 0.48), r0=0.022, segs=8, bevel_caps=0.002, mat_idx=m["safety_red"])
        geo.add_beveled_box(bm, (1.795, py + sy * 1.9, 0.56), (0.02, 0.14, 0.07), bevel_width=0.002, bevel_segments=1, mat_idx=m["led_white"])
    # Paragolpes trasero (X_min = -3.95 m)
    geo.add_beveled_box(bm, (-3.88, py, 0.58), (0.14, 2.00, 0.22), bevel_width=0.008, bevel_segments=1, mat_idx=m["spacex_slate"])
    geo.add_beveled_box(bm, (-3.94, py, 0.58), (0.03, 0.85, 0.06), bevel_width=0.002, bevel_segments=1, mat_idx=m["hazard_stripes"])

    # Estribos laterales + pasos de rueda
    for sy in (-1.0, 1.0):
        geo.add_beveled_box(bm, (-1.05, py + sy * 1.02, 0.44), (2.25, 0.14, 0.05), bevel_width=0.005, bevel_segments=1, mat_idx=m["spacex_slate"])
        for ax in (-2.75, 0.72):
            geo.add_beveled_box(bm, (ax, py + sy * 1.00, 0.88), (0.98, 0.12, 0.14), bevel_width=0.010, bevel_segments=1, mat_idx=m["spacex_slate"])

    # Capó delantero (X = -0.10..+1.72 m, Z = 0.68..1.32 m) + parrilla + faros LED
    geo.add_beveled_box(bm, (0.82, py, 1.02), (1.76, 1.94, 0.62), rot_euler=(0.0, 0.03, 0.0), bevel_width=0.028, bevel_segments=bseg, mat_idx=m["spacex_white"])
    geo.add_beveled_box(bm, (1.69, py, 1.00), (0.06, 1.12, 0.46), bevel_width=0.008, bevel_segments=1, mat_idx=m["spacex_slate"])
    for gz in (0.86, 1.00, 1.14):
        geo.add_beveled_box(bm, (1.715, py, gz), (0.02, 1.04, 0.035), bevel_width=0.003, bevel_segments=1, mat_idx=m["chrome_rod"])
    for sy in (-0.76, 0.76):
        geo.add_beveled_box(bm, (1.69, py + sy, 1.02), (0.05, 0.30, 0.20), bevel_width=0.005, bevel_segments=1, mat_idx=m["led_white"])
        geo.add_beveled_box(bm, (1.69, py + sy, 0.89), (0.05, 0.28, 0.05), bevel_width=0.003, bevel_segments=1, mat_idx=m["led_amber"])

    # Doble cabina (Crew Cab, X = -1.88..-0.06 m, Z = 0.68..1.86 m)
    geo.add_beveled_box(bm, (-0.98, py, 1.06), (1.84, 1.96, 0.72), bevel_width=0.025, bevel_segments=bseg, mat_idx=m["spacex_white"])
    geo.add_beveled_box(bm, (-1.08, py, 1.60), (1.42, 1.84, 0.52), bevel_width=0.030, bevel_segments=bseg, mat_idx=m["spacex_white"])
    # Cristales cabina (parabrisas, luneta, 4 puertas)
    geo.add_beveled_box(bm, (-0.28, py, 1.56), (0.08, 1.64, 0.46), rot_euler=(0.0, -0.45, 0.0), bevel_width=0.006, bevel_segments=1, mat_idx=m["cab_glass"])
    geo.add_beveled_box(bm, (-1.80, py, 1.58), (0.04, 1.56, 0.38), bevel_width=0.004, bevel_segments=1, mat_idx=m["cab_glass"])
    for sy in (-1.0, 1.0):
        geo.add_beveled_box(bm, (-0.68, py + sy * 0.93, 1.58), (0.64, 0.04, 0.38), bevel_width=0.004, bevel_segments=1, mat_idx=m["cab_glass"])
        geo.add_beveled_box(bm, (-1.40, py + sy * 0.93, 1.58), (0.56, 0.04, 0.38), bevel_width=0.004, bevel_segments=1, mat_idx=m["cab_glass"])
        # Manillas de puertas
        for dx in (-0.82, -1.52):
            geo.add_beveled_box(bm, (dx, py + sy * 0.99, 1.24), (0.12, 0.03, 0.045), bevel_width=0.003, bevel_segments=1, mat_idx=m["spacex_slate"])
        # Retrovisores laterales (Y = py ± 1.06 m -> max Y = 2.61 m)
        geo.add_cylinder_between(bm, (-0.34, py + sy * 0.94, 1.44), (-0.34, py + sy * 1.03, 1.46), r0=0.015, segs=8, bevel_caps=0.002, mat_idx=m["spacex_slate"])
        geo.add_beveled_box(bm, (-0.34, py + sy * 1.02, 1.46), (0.10, 0.08, 0.18), bevel_width=0.006, bevel_segments=1, mat_idx=m["spacex_slate"])
        # Emblema puerta
        geo.add_beveled_box(bm, (-0.62, py + sy * 0.985, 1.05), (0.36, 0.015, 0.16), bevel_width=0.002, bevel_segments=1, mat_idx=m["wll_plate"])

    # Caja trasera (Pickup Bed, X = -3.90..-1.90 m, Z = 0.68..1.34 m) + revestimiento + cofre + arco antivuelco
    geo.add_beveled_box(bm, (-2.90, py, 0.74), (2.00, 1.94, 0.16), bevel_width=0.012, bevel_segments=1, mat_idx=m["spacex_white"])
    for sy in (-0.90, 0.90):
        geo.add_beveled_box(bm, (-2.90, py + sy, 1.06), (2.00, 0.14, 0.56), bevel_width=0.014, bevel_segments=bseg, mat_idx=m["spacex_white"])
    geo.add_beveled_box(bm, (-3.84, py, 1.06), (0.12, 1.88, 0.54), bevel_width=0.012, bevel_segments=1, mat_idx=m["spacex_white"])
    geo.add_beveled_box(bm, (-2.88, py, 0.84), (1.84, 1.66, 0.04), bevel_width=0.004, bevel_segments=1, mat_idx=m["foam_dark"])
    # Cofre de herramientas aluminio en la caja + arco antivuelco
    geo.add_beveled_box(bm, (-2.18, py, 1.08), (0.48, 1.64, 0.46), bevel_width=0.008, bevel_segments=1, mat_idx=m["steel_304l"])
    for sy in (-0.84, 0.84):
        geo.add_cylinder_between(bm, (-1.94, py + sy, 1.32), (-1.94, py + sy, 1.80), r0=0.032, segs=cseg, bevel_caps=0.004, mat_idx=m["spacex_slate"])
        geo.add_cylinder_between(bm, (-1.94, py + sy, 1.80), (-2.65, py + sy, 1.34), r0=0.028, segs=10, bevel_caps=0.003, mat_idx=m["spacex_slate"])
    geo.add_cylinder_between(bm, (-1.94, py - 0.84, 1.80), (-1.94, py + 0.84, 1.80), r0=0.032, segs=cseg, bevel_caps=0.004, mat_idx=m["spacex_slate"])
    # Pilotos traseros LED rojos
    for sy in (-0.88, 0.88):
        geo.add_beveled_box(bm, (-3.905, py + sy, 1.08), (0.03, 0.14, 0.28), bevel_width=0.004, bevel_segments=1, mat_idx=m["led_red"])

    body_obj = _finish_shifted("MCH_40_Escort_Pickup_Body", bm, mats, coll, grp, g_pos)

    # --- Pivot_Escort_Beacons -> CTRL_Escort_Beacons (en techo de cabina, Z_world = 1.88 m) ---
    piv_world = (-1.35, 1.55, 1.88)
    piv_local = tuple(Vector(piv_world) - Vector(g_pos))
    piv = geo.create_ctrl_empty("Pivot_Escort_Beacons", location=piv_local, coll=coll, parent=grp, display_type="PLAIN_AXES", size=0.22)
    ctrl = geo.create_ctrl_empty("CTRL_Escort_Beacons", location=(0.0, 0.0, 0.0), coll=coll, parent=piv, display_type="ARROWS", size=0.32)
    _add_limit_rot(ctrl, x=(0.0, 0.0), y=(0.0, 0.0), z=(-180.0, 180.0))

    bm_b = bmesh.new()
    # Soportes al techo
    for sy in (-0.54, 0.54):
        geo.add_beveled_box(bm_b, (-1.35, py + sy, 1.875), (0.18, 0.08, 0.03), bevel_width=0.003, bevel_segments=1, mat_idx=m["spacex_slate"])
    # Barra dual-tier de balizas LED ámbar (Z = 1.89..2.02 m)
    geo.add_beveled_box(bm_b, (-1.35, py, 1.91), (0.28, 1.32, 0.045), bevel_width=0.006, bevel_segments=1, mat_idx=m["spacex_slate"])
    geo.add_beveled_box(bm_b, (-1.35, py, 1.965), (0.24, 1.28, 0.075), bevel_width=0.010, bevel_segments=bseg, mat_idx=m["led_amber"])
    geo.add_beveled_box(bm_b, (-1.35, py, 2.005), (0.14, 0.42, 0.03), bevel_width=0.004, bevel_segments=1, mat_idx=m["spacex_slate"])
    # Dos balizas rotatorias extremas
    for sy in (-0.52, 0.52):
        geo.add_cylinder_between(bm_b, (-1.35, py + sy, 1.94), (-1.35, py + sy, 2.02), r0=0.068, r1=0.056, segs=cseg, bevel_caps=0.008, mat_idx=m["led_amber"])

    beacon_obj = _finish_shifted("MCH_40_Escort_Lightbar_Beacons", bm_b, mats, coll, ctrl, piv_world)
    return [body_obj, beacon_obj]


def _build_zone2_light_tower(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    root: bpy.types.Object,
    detail: str,
) -> List[bpy.types.Object]:
    """Zona 2: Remolque torre de iluminación LED móvil (X in [+2.15, +3.95], Y in [+0.35, +2.75], Z_max = 4.50 m)."""
    is_cin = detail == "CINEMA"
    bseg = 2 if is_cin else 1
    cseg = 16 if is_cin else 10
    wseg = 18 if is_cin else 14
    wlugs = 10 if is_cin else 6

    g_pos = (3.05, 1.55, 0.0)
    grp = geo.create_ctrl_empty("MCH_40_LightTower_Group", location=g_pos, coll=coll, parent=root, display_type="PLAIN_AXES", size=0.30)

    bm = bmesh.new()
    tx, ty = 3.05, 1.55

    # Eje simple con 2 ruedas (OD = 0.64 m -> r = 0.32 m, Z = 0.32 m)
    geo.add_cylinder_between(bm, (tx - 0.84, ty + 0.15, 0.32), (tx + 0.84, ty + 0.15, 0.32), r0=0.045, segs=10, bevel_caps=0.003, mat_idx=m["structural_steel"])
    for sx in (-0.76, 0.76):
        _add_wheel_LOD(
            bm, (tx + sx, ty + 0.15, 0.32), axis=(1.0, 0.0, 0.0),
            outer_radius=0.3198, width=0.20,
            tread_lugs=wlugs, segs=wseg,
            mat_tire_idx=m["rubber_tire"], mat_rim_idx=m["galvanized"], mat_bolt_idx=m["steel_304l"],
            is_cin=is_cin,
        )
        # Guardabarros
        geo.add_beveled_box(bm, (tx + sx, ty + 0.15, 0.68), (0.24, 0.62, 0.03), bevel_width=0.004, bevel_segments=1, mat_idx=m["spacex_slate"])

    # Chasis del remolque y lanza en A hacia -Y (hasta Y = +0.35 m)
    geo.add_beveled_box(bm, (tx, ty + 0.25, 0.44), (1.15, 1.48, 0.10), bevel_width=0.006, bevel_segments=1, mat_idx=m["spacex_slate"])
    geo.add_structural_beam(bm, (tx - 0.50, ty - 0.48, 0.44), (tx, ty - 1.18, 0.44), profile="RHS", height=0.07, width=0.07, web_t=0.007, flange_t=0.007, bevel_width=0.002, mat_idx=m["spacex_slate"])
    geo.add_structural_beam(bm, (tx + 0.50, ty - 0.48, 0.44), (tx, ty - 1.18, 0.44), profile="RHS", height=0.07, width=0.07, web_t=0.007, flange_t=0.007, bevel_width=0.002, mat_idx=m["spacex_slate"])
    # Enganche de bola + gato delantero apoyado en Z=0.000
    geo.add_beveled_box(bm, (tx, ty - 1.16, 0.44), (0.10, 0.16, 0.08), bevel_width=0.004, bevel_segments=1, mat_idx=m["galvanized"])
    geo.add_cylinder_between(bm, (tx, ty - 0.92, 0.04), (tx, ty - 0.92, 0.68), r0=0.028, segs=10, bevel_caps=0.003, mat_idx=m["galvanized"])
    geo.add_beveled_box(bm, (tx, ty - 0.92, 0.02), (0.14, 0.14, 0.04), bevel_width=0.003, bevel_segments=1, mat_idx=m["cast_iron" if "cast_iron" in m else "structural_steel"])

    # 4 estabilizadores niveladores apoyando en Z=0.000
    for ox, oy in ((-0.82, -0.45), (0.82, -0.45), (-0.82, 0.98), (0.82, 0.98)):
        geo.add_structural_beam(bm, (tx + ox * 0.65, ty + oy, 0.44), (tx + ox, ty + oy, 0.44), profile="RHS", height=0.055, width=0.055, web_t=0.005, flange_t=0.005, bevel_width=0.001, mat_idx=m["galvanized"])
        geo.add_cylinder_between(bm, (tx + ox, ty + oy, 0.03), (tx + ox, ty + oy, 0.52), r0=0.024, segs=8, bevel_caps=0.002, mat_idx=m["galvanized"])
        geo.add_beveled_box(bm, (tx + ox, ty + oy, 0.015), (0.14, 0.14, 0.03), bevel_width=0.003, bevel_segments=1, mat_idx=m["structural_steel"])

    # Capota del generador diésel (amarillo seguridad + rejillas + placa WLL + panel E-stop)
    geo.add_beveled_box(bm, (tx, ty + 0.25, 0.96), (1.06, 1.38, 0.94), bevel_width=0.018, bevel_segments=bseg, mat_idx=m["caution_yellow"])
    geo.add_beveled_box(bm, (tx, ty + 0.25, 1.44), (1.10, 1.42, 0.06), bevel_width=0.008, bevel_segments=1, mat_idx=m["spacex_slate"])
    for sx in (-0.54, 0.54):
        for gz in (0.78, 0.92, 1.06):
            geo.add_beveled_box(bm, (tx + sx, ty + 0.25, gz), (0.02, 0.72, 0.06), bevel_width=0.002, bevel_segments=1, mat_idx=m["spacex_slate"])
    # Caja de control trasera + seta parada emergencia + pilotos traseros
    geo.add_beveled_box(bm, (tx - 0.24, ty + 0.96, 0.98), (0.42, 0.06, 0.44), bevel_width=0.004, bevel_segments=1, mat_idx=m["spacex_slate"])
    geo.add_cylinder_between(bm, (tx - 0.34, ty + 0.99, 1.08), (tx - 0.34, ty + 1.03, 1.08), r0=0.024, segs=10, bevel_caps=0.003, mat_idx=m["safety_red"])
    geo.add_beveled_box(bm, (tx + 0.26, ty + 0.96, 1.02), (0.32, 0.02, 0.22), bevel_width=0.002, bevel_segments=1, mat_idx=m["safety_sign"])
    geo.add_beveled_box(bm, (tx, ty + 0.98, 0.44), (0.96, 0.04, 0.08), bevel_width=0.002, bevel_segments=1, mat_idx=m["hazard_stripes"])

    # Tramo base fijo del mástil telescópico (X = 3.05, Y = 1.85, Z = 0.48..2.65 m)
    mx, my = 3.05, 1.85
    geo.add_beveled_box(bm, (mx, my, 1.56), (0.16, 0.16, 2.18), bevel_width=0.006, bevel_segments=1, mat_idx=m["galvanized"])
    geo.add_beveled_box(bm, (mx, my - 0.14, 1.32), (0.14, 0.14, 0.18), bevel_width=0.004, bevel_segments=1, mat_idx=m["spacex_slate"])

    trailer_obj = _finish_shifted("MCH_40_LightTower_Trailer", bm, mats, coll, grp, g_pos)

    # --- Pivot_LightTower_MastZ -> CTRL_LightTower_MastZ (en X=3.05, Y=1.85, Z=2.55) ---
    piv_w = (3.05, 1.85, 2.55)
    piv_l = tuple(Vector(piv_w) - Vector(g_pos))
    piv = geo.create_ctrl_empty("Pivot_LightTower_MastZ", location=piv_l, coll=coll, parent=grp, display_type="PLAIN_AXES", size=0.22)
    ctrl = geo.create_ctrl_empty("CTRL_LightTower_MastZ", location=(0.0, 0.0, 0.0), coll=coll, parent=piv, display_type="ARROWS", size=0.35)
    _add_limit_loc(ctrl, x=(0.0, 0.0), y=(0.0, 0.0), z=(-1.50, 3.00))

    bm_m = bmesh.new()
    # Tramos telescópicos 2 y 3 hasta Z = 4.30 m
    geo.add_beveled_box(bm_m, (mx, my, 3.05), (0.12, 0.12, 1.15), bevel_width=0.005, bevel_segments=1, mat_idx=m["chrome_rod"])
    geo.add_beveled_box(bm_m, (mx, my, 3.92), (0.09, 0.09, 0.78), bevel_width=0.004, bevel_segments=1, mat_idx=m["chrome_rod"])
    # Cable espiral lateral
    geo.add_catenary_hose(bm_m, (mx + 0.08, my, 2.65), (mx + 0.08, my, 4.22), sag=0.14, radius=0.012, segs_length=12 if is_cin else 6, segs_radial=8 if is_cin else 6, mat_hose_idx=m["rubber_hose"], mat_fitting_idx=m["brass"])
    # Cruceta superior en T (Z = 4.32 m)
    geo.add_structural_beam(bm_m, (mx - 0.62, my, 4.32), (mx + 0.62, my, 4.32), profile="RHS", height=0.06, width=0.06, web_t=0.006, flange_t=0.006, bevel_width=0.002, mat_idx=m["galvanized"])
    # 4 focos LED blancos orientables con disipador y visera alcanzando Z_max = 4.500 m exacto
    for fx in (-0.52, -0.18, 0.18, 0.52):
        # Soporte en U
        geo.add_beveled_box(bm_m, (mx + fx, my, 4.37), (0.04, 0.14, 0.08), bevel_width=0.003, bevel_segments=1, mat_idx=m["structural_steel"])
        # Carcasa foco LED
        geo.add_beveled_box(bm_m, (mx + fx, my - 0.02, 4.425), (0.24, 0.12, 0.15), rot_euler=(-0.18, 0.0, 0.0), bevel_width=0.006, bevel_segments=1, mat_idx=m["spacex_slate"])
        # Emisor LED blanco + marco
        geo.add_beveled_box(bm_m, (mx + fx, my - 0.085, 4.415), (0.20, 0.02, 0.11), rot_euler=(-0.18, 0.0, 0.0), bevel_width=0.002, bevel_segments=1, mat_idx=m["led_white"])
        # Aletas disipadoras traseras
        if is_cin:
            for rx in (-0.08, 0.0, 0.08):
                geo.add_beveled_box(bm_m, (mx + fx + rx, my + 0.055, 4.43), (0.015, 0.03, 0.12), rot_euler=(-0.18, 0.0, 0.0), bevel_width=0.002, bevel_segments=1, mat_idx=m["steel_304l"])

    mast_obj = _finish_shifted("MCH_40_LightTower_MastUpper_LEDs", bm_m, mats, coll, ctrl, piv_w)
    return [trailer_obj, mast_obj]


def _build_zone3_tool_cart(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    root: bpy.types.Object,
    detail: str,
) -> List[bpy.types.Object]:
    """Zona 3: Carro rodante portaherramientas (X in [-3.70, -2.20], Y in [-2.45, -1.65])."""
    is_cin = detail == "CINEMA"
    bseg = 2 if is_cin else 1
    cseg = 12 if is_cin else 8

    g_pos = (-2.95, -2.05, 0.0)
    grp = geo.create_ctrl_empty("MCH_40_ToolCart_Group", location=g_pos, coll=coll, parent=root, display_type="PLAIN_AXES", size=0.25)

    bm = bmesh.new()
    cx, cy = -2.95, -2.05

    # 4 ruedas giratorias con freno (Z = 0.000..0.14 m)
    for ox in (-0.64, 0.64):
        for oy in (-0.30, 0.30):
            geo.add_beveled_box(bm, (cx + ox, cy + oy, 0.13), (0.10, 0.10, 0.02), bevel_width=0.002, bevel_segments=1, mat_idx=m["galvanized"])
            _add_wheel_LOD(
                bm, (cx + ox, cy + oy, 0.065), axis=(1.0, 0.0, 0.0),
                outer_radius=0.0648, width=0.045,
                tread_lugs=0, segs=16,
                mat_tire_idx=m["rubber_tire"], mat_rim_idx=m["galvanized"], mat_bolt_idx=m["steel_304l"],
                is_cin=is_cin,
            )

    # Faldón inferior con franjas de seguridad + chasis RHS + armario principal (Z = 0.14..0.94 m)
    geo.add_beveled_box(bm, (cx, cy, 0.18), (1.44, 0.74, 0.08), bevel_width=0.005, bevel_segments=1, mat_idx=m["hazard_stripes"])
    geo.add_beveled_box(bm, (cx, cy, 0.56), (1.42, 0.72, 0.70), bevel_width=0.012, bevel_segments=bseg, mat_idx=m["safety_red"])
    # 3 cajones inferiores estáticos con tiradores 304L
    for dz, dh in ((0.28, 0.14), (0.44, 0.14), (0.58, 0.11)):
        geo.add_beveled_box(bm, (cx - 0.16, cy - 0.365, dz), (0.98, 0.025, dh), bevel_width=0.004, bevel_segments=1, mat_idx=m["safety_red"])
        geo.add_beveled_box(bm, (cx - 0.16, cy - 0.382, dz + dh * 0.25), (0.92, 0.014, 0.022), bevel_width=0.002, bevel_segments=1, mat_idx=m["steel_304l"])
    # Puerta lateral derecha con cerradura y pegboard
    geo.add_beveled_box(bm, (cx + 0.48, cy - 0.365, 0.54), (0.34, 0.025, 0.64), bevel_width=0.004, bevel_segments=1, mat_idx=m["spacex_slate"])
    geo.add_beveled_box(bm, (cx + 0.715, cy, 0.58), (0.02, 0.60, 0.54), bevel_width=0.002, bevel_segments=1, mat_idx=m["wll_plate"])

    # Encimera engomada + bordes 304L + asa tubular de empuje
    geo.add_beveled_box(bm, (cx, cy, 0.93), (1.46, 0.76, 0.04), bevel_width=0.006, bevel_segments=1, mat_idx=m["foam_dark"])
    geo.add_cylinder_between(bm, (cx - 0.74, cy - 0.32, 0.88), (cx - 0.74, cy + 0.32, 0.88), r0=0.018, segs=cseg, bevel_caps=0.003, mat_idx=m["chrome_rod"])
    for oy in (-0.30, 0.30):
        geo.add_cylinder_between(bm, (cx - 0.70, cy + oy, 0.88), (cx - 0.74, cy + oy, 0.88), r0=0.014, segs=8, bevel_caps=0.002, mat_idx=m["chrome_rod"])

    # Tornillo de banco sobre encimera + maletín de calibración + llave dinamométrica
    geo.add_beveled_box(bm, (cx + 0.48, cy - 0.14, 1.02), (0.20, 0.24, 0.14), bevel_width=0.006, bevel_segments=1, mat_idx=m["spacex_slate"])
    geo.add_cylinder_between(bm, (cx + 0.48, cy - 0.34, 1.04), (cx + 0.48, cy - 0.24, 1.04), r0=0.016, segs=8, bevel_caps=0.002, mat_idx=m["chrome_rod"])
    geo.add_beveled_box(bm, (cx - 0.34, cy + 0.08, 1.00), (0.44, 0.28, 0.10), bevel_width=0.008, bevel_segments=1, mat_idx=m["caution_yellow"])
    geo.add_cylinder_between(bm, (cx - 0.18, cy - 0.18, 0.965), (cx + 0.22, cy - 0.14, 0.965), r0=0.014, segs=8, bevel_caps=0.002, mat_idx=m["steel_304l"])

    body_obj = _finish_shifted("MCH_40_ToolCart_Body", bm, mats, coll, grp, g_pos)

    # --- Pivot_ToolCart_Drawers -> CTRL_ToolCart_Drawers (2 cajones superiores deslizantes en Y) ---
    piv_w = (-2.95, -2.05, 0.72)
    piv_l = tuple(Vector(piv_w) - Vector(g_pos))
    piv = geo.create_ctrl_empty("Pivot_ToolCart_Drawers", location=piv_l, coll=coll, parent=grp, display_type="PLAIN_AXES", size=0.18)
    ctrl = geo.create_ctrl_empty("CTRL_ToolCart_Drawers", location=(0.0, 0.0, 0.0), coll=coll, parent=piv, display_type="ARROWS", size=0.25)
    _add_limit_loc(ctrl, x=(0.0, 0.0), y=(-0.40, 0.0), z=(0.0, 0.0))

    bm_d = bmesh.new()
    for dz, dh in ((0.70, 0.09), (0.81, 0.09)):
        geo.add_beveled_box(bm_d, (cx - 0.16, cy - 0.365, dz), (0.98, 0.025, dh), bevel_width=0.004, bevel_segments=1, mat_idx=m["safety_red"])
        geo.add_beveled_box(bm_d, (cx - 0.16, cy - 0.382, dz + dh * 0.2), (0.92, 0.014, 0.020), bevel_width=0.002, bevel_segments=1, mat_idx=m["steel_304l"])
        # Caja interna + espuma EVA + 4 llaves fijas 3D
        geo.add_beveled_box(bm_d, (cx - 0.16, cy - 0.12, dz - 0.01), (0.92, 0.44, dh - 0.02), bevel_width=0.003, bevel_segments=1, mat_idx=m["foam_dark"])
        for wi in range(4):
            wx_tool = cx - 0.46 + wi * 0.16
            geo.add_beveled_box(bm_d, (wx_tool, cy - 0.12, dz + 0.025), (0.024, 0.24, 0.012), bevel_width=0.002, bevel_segments=1, mat_idx=m["chrome_rod"])

    drawers_obj = _finish_shifted("MCH_40_ToolCart_Drawers_Mesh", bm_d, mats, coll, ctrl, piv_w)
    return [body_obj, drawers_obj]


def _build_zone4_hmi_console(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    root: bpy.types.Object,
    detail: str,
) -> List[bpy.types.Object]:
    """Zona 4: Consola industrial HMI/CNC sobre pedestal (X in [-1.65, -0.65], Y in [-2.48, -1.72])."""
    is_cin = detail == "CINEMA"
    bseg = 2 if is_cin else 1
    cseg = 14 if is_cin else 8

    g_pos = (-1.15, -2.10, 0.0)
    grp = geo.create_ctrl_empty("MCH_40_HMI_Group", location=g_pos, coll=coll, parent=root, display_type="PLAIN_AXES", size=0.25)

    bm = bmesh.new()
    hx, hy = -1.15, -2.10

    # Base anclada al suelo (Z = 0.000..0.04 m) + pernos
    geo.add_beveled_box(bm, (hx, hy, 0.02), (0.86, 0.68, 0.04), bevel_width=0.005, bevel_segments=1, mat_idx=m["spacex_slate"])
    for ox in (-0.36, 0.36):
        for oy in (-0.28, 0.28):
            geo.add_hex_bolt(bm, (hx + ox, hy + oy, 0.04), normal=(0.0, 0.0, 1.0), bolt_radius=0.012, head_height=0.012, mat_idx=m["galvanized"])

    # Armario NEMA inferior + rejillas + cierres
    geo.add_beveled_box(bm, (hx, hy + 0.04, 0.46), (0.76, 0.54, 0.84), bevel_width=0.010, bevel_segments=bseg, mat_idx=m["spacex_slate"])
    geo.add_beveled_box(bm, (hx, hy - 0.24, 0.46), (0.64, 0.02, 0.72), bevel_width=0.003, bevel_segments=1, mat_idx=m["structural_steel"])
    geo.add_beveled_box(bm, (hx + 0.24, hy - 0.255, 0.56), (0.04, 0.02, 0.12), bevel_width=0.002, bevel_segments=1, mat_idx=m["chrome_rod"])
    geo.add_beveled_box(bm, (hx - 0.20, hy - 0.255, 0.32), (0.22, 0.01, 0.14), bevel_width=0.001, bevel_segments=1, mat_idx=m["safety_sign"])

    # Pupitre inclinado con seta E-stop y selectores
    geo.add_beveled_box(bm, (hx, hy - 0.06, 0.96), (0.88, 0.52, 0.16), rot_euler=(-0.22, 0.0, 0.0), bevel_width=0.008, bevel_segments=1, mat_idx=m["steel_304l"])
    geo.add_cylinder_between(bm, (hx - 0.28, hy - 0.22, 1.01), (hx - 0.28, hy - 0.22, 1.06), r0=0.035, segs=10, bevel_caps=0.003, mat_idx=m["caution_yellow"])
    geo.add_cylinder_between(bm, (hx - 0.28, hy - 0.22, 1.06), (hx - 0.28, hy - 0.22, 1.095), r0=0.026, segs=10, bevel_caps=0.004, mat_idx=m["safety_red"])
    for sx in (-0.10, 0.04, 0.18, 0.30):
        geo.add_cylinder_between(bm, (hx + sx, hy - 0.20, 1.01), (hx + sx, hy - 0.20, 1.05), r0=0.015, segs=8, bevel_caps=0.002, mat_idx=m["led_green"] if sx < 0.1 else m["led_amber"])

    # Columna soporte trasera + conducto blindado + columna semafórica de estado (verde/ámbar/rojo)
    geo.add_beveled_box(bm, (hx, hy + 0.14, 1.18), (0.14, 0.14, 0.56), bevel_width=0.005, bevel_segments=1, mat_idx=m["structural_steel"])
    geo.add_catenary_hose(bm, (hx + 0.24, hy + 0.14, 0.88), (hx + 0.22, hy + 0.10, 1.24), sag=0.10, radius=0.016, segs_length=10 if is_cin else 6, segs_radial=8 if is_cin else 6, mat_hose_idx=m["rubber_hose"], mat_fitting_idx=m["brass"])
    # Baliza semafórica lateral derecha
    geo.add_cylinder_between(bm, (hx + 0.34, hy + 0.14, 0.96), (hx + 0.34, hy + 0.14, 1.42), r0=0.014, segs=8, bevel_caps=0.002, mat_idx=m["chrome_rod"])
    for sz, sm in ((1.44, m["led_green"]), (1.50, m["led_amber"]), (1.56, m["led_red"])):
        geo.add_cylinder_between(bm, (hx + 0.34, hy + 0.14, sz), (hx + 0.34, hy + 0.14, sz + 0.055), r0=0.032, segs=cseg, bevel_caps=0.003, mat_idx=sm)

    ped_obj = _finish_shifted("MCH_40_HMI_Pedestal", bm, mats, coll, grp, g_pos)

    # --- Pivot_HMI_Screen -> CTRL_HMI_Screen (en X=-1.15, Y=-2.10, Z=1.28) ---
    piv_w = (-1.15, -2.10, 1.28)
    piv_l = tuple(Vector(piv_w) - Vector(g_pos))
    piv = geo.create_ctrl_empty("Pivot_HMI_Screen", location=piv_l, coll=coll, parent=grp, display_type="PLAIN_AXES", size=0.18)
    ctrl = geo.create_ctrl_empty("CTRL_HMI_Screen", location=(0.0, 0.0, 0.0), coll=coll, parent=piv, display_type="ARROWS", size=0.25)
    _add_limit_rot(ctrl, x=(-25.0, 35.0), y=(0.0, 0.0), z=(0.0, 0.0))

    bm_s = bmesh.new()
    # Carcasa doble pantalla 304L + visera parasol + doble display emisivo
    geo.add_beveled_box(bm_s, (hx, hy + 0.02, 1.38), (0.94, 0.12, 0.42), rot_euler=(-0.18, 0.0, 0.0), bevel_width=0.010, bevel_segments=bseg, mat_idx=m["steel_304l"])
    geo.add_beveled_box(bm_s, (hx, hy - 0.05, 1.56), (0.94, 0.18, 0.03), rot_euler=(-0.18, 0.0, 0.0), bevel_width=0.004, bevel_segments=1, mat_idx=m["spacex_slate"])
    for sx in (-0.22, 0.22):
        geo.add_beveled_box(bm_s, (hx + sx, hy - 0.045, 1.38), (0.40, 0.02, 0.30), rot_euler=(-0.18, 0.0, 0.0), bevel_width=0.003, bevel_segments=1, mat_idx=m["hmi_screen"])

    scr_obj = _finish_shifted("MCH_40_HMI_Screen_Assembly", bm_s, mats, coll, ctrl, piv_w)
    return [ped_obj, scr_obj]


def _build_zone5_gas_rack(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    root: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    """Zona 5: Rack de 6 botellas de gas comprimido Ar/He/N2 (X in [-0.10, +1.30], Y in [-2.55, -1.60])."""
    is_cin = detail == "CINEMA"
    bseg = 2 if is_cin else 1
    cseg = 20 if is_cin else 12

    g_pos = (0.60, -2.08, 0.0)
    grp = geo.create_ctrl_empty("MCH_40_GasRack_Group", location=g_pos, coll=coll, parent=root, display_type="PLAIN_AXES", size=0.25)

    bm = bmesh.new()
    gx, gy = 0.60, -2.08

    # Base palé con huecos para carretilla (Z = 0.000..0.14 m)
    for oy in (-0.36, 0.36):
        geo.add_beveled_box(bm, (gx, gy + oy, 0.04), (1.36, 0.16, 0.08), bevel_width=0.005, bevel_segments=1, mat_idx=m["spacex_slate"])
    geo.add_beveled_box(bm, (gx, gy, 0.11), (1.38, 0.92, 0.06), bevel_width=0.006, bevel_segments=1, mat_idx=m["galvanized"])

    # Jaula tubular RHS (X = -0.06..+1.26, Y = -2.52..-1.64, Z = 0.14..1.66 m)
    for ox in (-0.64, 0.64):
        for oy in (-0.42, 0.42):
            geo.add_structural_beam(bm, (gx + ox, gy + oy, 0.14), (gx + ox, gy + oy, 1.64), profile="RHS", height=0.06, width=0.06, web_t=0.006, flange_t=0.006, bevel_width=0.002, mat_idx=m["spacex_slate"])
    for hz in (0.92, 1.62):
        geo.add_structural_beam(bm, (gx - 0.64, gy + 0.42, hz), (gx + 0.64, gy + 0.42, hz), profile="RHS", height=0.05, width=0.05, web_t=0.005, flange_t=0.005, bevel_width=0.002, mat_idx=m["caution_yellow"])
        for ox in (-0.64, 0.64):
            geo.add_structural_beam(bm, (gx + ox, gy - 0.42, hz), (gx + ox, gy + 0.42, hz), profile="RHS", height=0.05, width=0.05, web_t=0.005, flange_t=0.005, bevel_width=0.002, mat_idx=m["caution_yellow"])
    # Barra frontal abatible + cadenas de retención + argolla de izado superior
    geo.add_structural_beam(bm, (gx - 0.64, gy - 0.42, 0.92), (gx + 0.64, gy - 0.42, 0.92), profile="RHS", height=0.045, width=0.045, web_t=0.005, flange_t=0.005, bevel_width=0.002, mat_idx=m["safety_red"])
    geo.add_catenary_hose(bm, (gx - 0.62, gy - 0.42, 1.24), (gx + 0.62, gy - 0.42, 1.24), sag=0.08, radius=0.010, segs_length=12 if is_cin else 6, segs_radial=6, mat_hose_idx=m["galvanized"], mat_fitting_idx=m["brass"])
    geo.add_beveled_box(bm, (gx, gy, 1.66), (1.30, 0.10, 0.06), bevel_width=0.004, bevel_segments=1, mat_idx=m["caution_yellow"])
    geo.add_beveled_box(bm, (gx + 0.66, gy, 1.15), (0.02, 0.36, 0.24), bevel_width=0.002, bevel_segments=1, mat_idx=m["wll_plate"])

    # 6 botellas de alta presión (2 filas x 3 columnas, Ø 0.23 m x 1.48 m) + válvulas + reguladores + mangueras
    gas_mats = [
        m["gas_argon_green"], m["gas_argon_green"],
        m["gas_helium_brown"], m["gas_helium_brown"],
        m["structural_steel"], m["structural_steel"],
    ]
    idx_g = 0
    for row_y in (-0.18, 0.18):
        for col_x in (-0.38, 0.0, 0.38):
            bx, by = gx + col_x, gy + row_y
            gm = gas_mats[idx_g]
            idx_g += 1
            geo.add_cylinder_between(bm, (bx, by, 0.14), (bx, by, 1.32), r0=0.115, segs=cseg, bevel_caps=0.008, mat_idx=gm)
            geo.add_cylinder_between(bm, (bx, by, 1.32), (bx, by, 1.48), r0=0.115, r1=0.042, segs=cseg, bevel_caps=0.006, mat_idx=gm)
            # Collarín y válvula de latón
            geo.add_cylinder_between(bm, (bx, by, 1.48), (bx, by, 1.54), r0=0.038, segs=10, bevel_caps=0.003, mat_idx=m["brass"])
            geo.add_cylinder_between(bm, (bx, by, 1.54), (bx, by, 1.62), r0=0.020, segs=8, bevel_caps=0.003, mat_idx=m["brass"])
            geo.add_cylinder_between(bm, (bx, by, 1.62), (bx, by, 1.65), r0=0.036, segs=10, bevel_caps=0.003, mat_idx=m["safety_red"])
            # Regulador con doble manómetro en la fila frontal
            if row_y < 0:
                geo.add_cylinder_between(bm, (bx, by - 0.02, 1.56), (bx, by - 0.09, 1.56), r0=0.016, segs=8, bevel_caps=0.002, mat_idx=m["brass"])
                for mx_off in (-0.035, 0.035):
                    geo.add_cylinder_between(bm, (bx + mx_off, by - 0.09, 1.60), (bx + mx_off, by - 0.12, 1.60), r0=0.026, segs=10, bevel_caps=0.003, mat_idx=m["chrome_rod"])
                geo.add_catenary_hose(
                    bm, (bx, by - 0.09, 1.54), (bx + 0.14, by - 0.20, 0.96),
                    sag=0.14, radius=0.010, segs_length=10 if is_cin else 6, segs_radial=6,
                    mat_hose_idx=m["rubber_hose"], mat_fitting_idx=m["brass"]
                )

    return _finish_shifted("MCH_40_Gas_Bottle_Rack", bm, mats, coll, grp, g_pos)


def _build_zone6_safety_perimeter(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    root: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    """Zona 6: 6 conos ponderados (4 en esquinas ±3.82, ±2.82 definiendo 8.00x6.00 m exacto) y 2 barreras."""
    is_cin = detail == "CINEMA"
    cseg = 18 if is_cin else 12

    g_pos = (0.0, 0.0, 0.0)
    grp = geo.create_ctrl_empty("MCH_40_SafetyPerimeter_Group", location=g_pos, coll=coll, parent=root, display_type="PLAIN_AXES", size=0.25)

    bm = bmesh.new()

    # 6 conos de seguridad (0.36 x 0.36 x 0.75 m)
    cone_coords = [
        (-3.82, -2.82), (3.82, -2.82), (-3.82, 2.82), (3.82, 2.82),
        (-1.95, -2.75), (1.50, -2.75),
    ]
    for cx, cy in cone_coords:
        # Base de goma ponderada 0.360 x 0.360 m -> bordes exactos en ±4.000 m, ±3.000 m
        geo.add_beveled_box(bm, (cx, cy, 0.022), (0.360, 0.360, 0.044), bevel_width=0.005, bevel_segments=1, mat_idx=m["rubber_tire"])
        # Cuerpo cónico naranja en tramos con banda reflectante blanca
        geo.add_cylinder_between(bm, (cx, cy, 0.044), (cx, cy, 0.34), r0=0.135, r1=0.088, segs=cseg, bevel_caps=0.002, mat_idx=m["jlg_orange"])
        geo.add_cylinder_between(bm, (cx, cy, 0.34), (cx, cy, 0.50), r0=0.090, r1=0.066, segs=cseg, bevel_caps=0.002, mat_idx=m["spacex_white"])
        geo.add_cylinder_between(bm, (cx, cy, 0.50), (cx, cy, 0.75), r0=0.064, r1=0.028, segs=cseg, bevel_caps=0.004, mat_idx=m["jlg_orange"])

    # 2 barreras entrelazables de seguridad industrial en SE (X in [+1.75, +3.65], Y in [-2.55, -1.35])
    for bx, by, rot_z in ((2.70, -2.35, 0.0), (2.70, -1.60, 0.0)):
        # Pies ponderados de goma (Z = 0.000..0.06 m)
        for ox in (-0.75, 0.75):
            geo.add_beveled_box(bm, (bx + ox, by, 0.03), (0.14, 0.48, 0.06), bevel_width=0.006, bevel_segments=1, mat_idx=m["rubber_tire"])
            geo.add_beveled_box(bm, (bx + ox, by, 0.54), (0.08, 0.08, 0.96), bevel_width=0.005, bevel_segments=1, mat_idx=m["caution_yellow"])
        # Traviesas superior e inferior + banda hazard
        geo.add_beveled_box(bm, (bx, by, 0.98), (1.86, 0.09, 0.14), bevel_width=0.008, bevel_segments=1, mat_idx=m["caution_yellow"])
        geo.add_beveled_box(bm, (bx, by, 0.34), (1.82, 0.08, 0.22), bevel_width=0.006, bevel_segments=1, mat_idx=m["caution_yellow"])
        geo.add_beveled_box(bm, (bx, by, 0.72), (1.76, 0.095, 0.14), bevel_width=0.004, bevel_segments=1, mat_idx=m["hazard_stripes"])
        for px in (-0.52, -0.18, 0.18, 0.52):
            geo.add_beveled_box(bm, (bx + px, by, 0.54), (0.05, 0.06, 0.42), bevel_width=0.003, bevel_segments=1, mat_idx=m["caution_yellow"])

    return _finish_shifted("MCH_40_Safety_Cones_Barriers", bm, mats, coll, grp, g_pos)


def build_asset(profile: str = "CINEMA") -> Tuple[bpy.types.Collection, bpy.types.Object, int]:
    p_upper = profile.upper()
    detail = "WEBGL" if p_upper == "WEBGL" else "CINEMA"

    geo.setup_metric_scene(clear_scene=True)
    coll, root_obj = geo.create_asset_hierarchy(ASSET_ID, clear_existing=True)
    mats, m = _build_material_slots(profile=p_upper)

    parts: List[bpy.types.Object] = []
    parts.extend(_build_zone1_escort_pickup(mats, m, coll, root_obj, detail))
    parts.extend(_build_zone2_light_tower(mats, m, coll, root_obj, detail))
    parts.extend(_build_zone3_tool_cart(mats, m, coll, root_obj, detail))
    parts.extend(_build_zone4_hmi_console(mats, m, coll, root_obj, detail))
    parts.append(_build_zone5_gas_rack(mats, m, coll, root_obj, detail))
    parts.append(_build_zone6_safety_perimeter(mats, m, coll, root_obj, detail))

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
