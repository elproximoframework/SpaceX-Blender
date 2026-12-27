#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_33_spmt_bts_night_kit.py
==================================
Constructor híbrido (upgrade limpio del convoy `SPMT_U01_Booster_2x12` de
`spmt_booster_pro_stand.blend` + reconstrucción paramétrica 100% original en BMesh
del Booster Transport Stand V3 y Night Escort Kit) para Blender 5.1.2:
  MCH_33_spmt_bts_night_kit — SPMT C1 (2x12A, SP=7.000 m) + BTS (20 clamps,
  cota asiento Z=4.000 m) + Mástiles LED nocturnos (Z=5.600 m) + 6 Balizas Ámbar.

Características principales:
- Importa EXCLUSIVAMENTE los objetos `SPMT_U01_*` desde
  `Blender/starbase/spmt_booster_pro_stand.blend` (excluyendo por completo
  `02_BOOSTER_V3_MODULAR` y `00_Environment`).
- Normaliza transformaciones, re-despliega UVs >= 98% en cada malla individual
  (incluidas las placas de logo), mapea los 17 materiales legados sobre
  `machinery_pbr_kit` (0 duplicados `.001`, compatibilidad AgX y WebGL).
- Reconstruye el BTS (`SP = 7.000 m`, 20 clamps radiales, anillos/columnas H,
  diagonales RHS, pasarelas tramex, barandillas 1.10 m, 2 escaleras con jaula,
  armario HPU/purga + generador, 8 patas telescópicas) y el Night Kit (4 mástiles
  telescópicos de focos LED a Z = 5.600 m, 6 balizas rotativas, tiras LED).
- Rig `CTRL_Empty`: `CTRL_SPMT_Steering`, `CTRL_NightBeacons_RotZ`,
  `CTRL_Floodlights_Aim`, `CTRL_BTS_Legs_8`.
- En Perfil A (`WEBGL`): sustituye a nivel de datablock de malla los 48 bogies
  multi-usuario y las 8 placas logo por mallas LOD limpias (< 60,000 tris totales,
  cero `DECIMATE` sobre datablocks compartidos) y aplica `clamp_materials_for_webgl()`.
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
from mathutils import Euler, Matrix, Vector

_HERE = Path(__file__).resolve().parent
_SCRIPTS_DIR = _HERE.parent
for _p in (str(_SCRIPTS_DIR), str(_HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import config_paths  # noqa: E402
import machinery_geo_utils as geo  # noqa: E402
import machinery_pbr_kit as pbr  # noqa: E402

ASSET_ID = "MCH_33_spmt_bts_night_kit"
FAMILY = "W7"

BTS_CENTER_X = 2.465
SP_M = 7.000
SPMT_Y_HALF = 0.5 * SP_M  # 3.500 m
DECK_Z = 1.500
ROCKET_SEAT_Z = 4.000

PIVOT_STEERING = (0.0, 0.0, 0.420)
PIVOT_BEACON_PRIMARY = (-10.795, -2.575, 1.820)
PIVOT_FLOODLIGHTS = (BTS_CENTER_X, 0.0, 5.450)
PIVOT_LEGS_8 = (BTS_CENTER_X, 0.0, 0.480)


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


def _shift_bmesh_to_pivot(bm: bmesh.types.BMesh, pivot: Tuple[float, float, float]) -> None:
    off = Vector(pivot)
    for v in bm.verts:
        v.co -= off


def _build_materials(profile: str) -> Tuple[Dict[str, bpy.types.Material], List[bpy.types.Material], Dict[str, int]]:
    prof = profile.upper()
    mats = pbr.build_machinery_materials(profile=prof)
    mats["rubber_pad"] = pbr.make_rubber_mat("MCH_Mat_Rubber_Pad", variant="pad", profile=prof)
    mats["led_white"] = pbr.make_emissive_hmi_mat("MCH_Mat_LED_White", variant="led_white", profile=prof)

    keys = [
        "safety_red",       # 0
        "spacex_slate",     # 1
        "spacex_white",     # 2
        "structural_steel", # 3
        "cast_iron",        # 4
        "galvanized",       # 5
        "chrome_rod",       # 6
        "brass",            # 7
        "rubber_tire",      # 8
        "rubber_hose",      # 9
        "rubber_pad",       # 10
        "caution_yellow",   # 11
        "led_amber",        # 12
        "led_white",        # 13
        "led_red",          # 14
        "hmi_screen",       # 15
        "wll_plate",        # 16
        "hazard_stripes",   # 17
        "miller_blue",      # 18
        "steel_304l",       # 19
    ]
    mat_list = [mats[k] for k in keys]
    idx = {k: i for i, k in enumerate(keys)}
    return mats, mat_list, idx


def _create_lod_bogie_mesh(mats: Dict[str, bpy.types.Material]) -> bpy.types.Mesh:
    """Construye un datablock LOD ligero (~260 tris) para los 48 bogies en Perfil A WebGL."""
    bm = bmesh.new()
    mat_list = [
        mats["spacex_slate"],  # 0 swing arm / frame
        mats["rubber_tire"],   # 1 tires
        mats["galvanized"],    # 2 rims / hub
        mats["chrome_rod"],    # 3 hyd cylinder rod
    ]

    # Brazo pendular y corona superior (centrado en bogie local (0, 0, 0..1.24))
    geo.add_beveled_box(bm, (0.0, 0.0, 0.72), (0.28, 0.24, 0.62), bevel_width=0.0, mat_idx=0)
    geo.add_cylinder_between(bm, (0.0, 0.0, 1.06), (0.0, 0.0, 1.24), r0=0.22, segs=8, mat_idx=0)
    geo.add_cylinder_between(bm, (-0.18, 0.0, 0.42), (-0.18, 0.0, 1.08), r0=0.045, segs=6, mat_idx=3)
    geo.add_cylinder_between(bm, (0.0, -0.44, 0.42), (0.0, 0.44, 0.42), r0=0.095, segs=6, mat_idx=0)

    # 2 neumáticos gemelos 355/65-15 (R=0.420 m, tw=0.334 m, gap=0.286 m -> centros en y = ±0.310 m)
    for sy in (-0.310, 0.310):
        geo._add_hollow_ring_solid(
            bm,
            Vector((0.0, sy, 0.420)),
            Vector((0.0, 1.0, 0.0)),
            outer_r=0.420,
            inner_r=0.205,
            thickness=0.334,
            segs=10,
            mat_idx=1,
        )
        geo.add_cylinder_between(
            bm,
            (0.0, sy - 0.125, 0.420),
            (0.0, sy + 0.125, 0.420),
            r0=0.210,
            segs=8,
            mat_idx=2,
        )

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
    geo.apply_box_uv(bm, scale=0.5)

    me = bpy.data.meshes.new("MCH_33_SPMT_Bogie_LOD")
    bm.to_mesh(me)
    bm.free()
    me.update()
    for m in mat_list:
        me.materials.append(m)
    return me


def _create_lod_logo_mesh(mats: Dict[str, bpy.types.Material]) -> bpy.types.Mesh:
    """Construye una placa identificativa limpia (~12 tris) para sustituir la malla de texto multi-usuario en WebGL."""
    bm = bmesh.new()
    # En local del objeto Logo (rotado X=90deg), plano XY mide ~2.1 x 0.20 m
    geo.add_beveled_box(bm, (0.0, 0.0, 0.0), (2.10, 0.18, 0.012), bevel_width=0.0, mat_idx=0)
    bm.normal_update()
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    geo.apply_box_uv(bm, scale=0.5)

    me = bpy.data.meshes.new("MCH_33_SPMT_Logo_LOD")
    bm.to_mesh(me)
    bm.free()
    me.update()
    me.materials.append(mats["spacex_white"])
    return me


def _append_and_upgrade_legacy_spmt(
    coll: bpy.types.Collection,
    root: bpy.types.Object,
    mats: Dict[str, bpy.types.Material],
    profile: str,
) -> Tuple[bpy.types.Object, List[bpy.types.Object]]:
    """Carga SOLO `SPMT_U01_*` desde `spmt_booster_pro_stand.blend`, normaliza UVs/normales/materiales y devuelve (spmt_root, bogie_objs)."""
    legacy_blend = Path(config_paths.STARBASE_DIR) / "spmt_booster_pro_stand.blend"
    if not legacy_blend.is_file():
        raise FileNotFoundError(f"No existe escena base legada: {legacy_blend}")

    with bpy.data.libraries.load(str(legacy_blend), link=False) as (data_from, data_to):
        data_to.objects = [n for n in data_from.objects if n.startswith("SPMT_U01")]

    appended: List[bpy.types.Object] = [o for o in data_to.objects if o is not None]
    if not appended:
        raise RuntimeError(f"No se encontraron objetos SPMT_U01_* en {legacy_blend}")

    spmt_root: Optional[bpy.types.Object] = None
    bogie_objs: List[bpy.types.Object] = []
    logo_objs: List[bpy.types.Object] = []

    for obj in appended:
        for c in list(obj.users_collection):
            c.objects.unlink(obj)
        if obj.name not in coll.objects:
            coll.objects.link(obj)
        if obj.name == "SPMT_U01_Booster_2x12":
            spmt_root = obj
        if "_Eje" in obj.name and obj.type == "MESH":
            bogie_objs.append(obj)
        elif "_Logo_" in obj.name and obj.type == "MESH":
            logo_objs.append(obj)

    if spmt_root is None:
        raise RuntimeError("Falta SPMT_U01_Booster_2x12 al importar desde spmt_booster_pro_stand.blend")

    spmt_root.parent = root
    spmt_root.matrix_parent_inverse = Matrix.Identity(4)
    spmt_root.location = (0.0, 0.0, 0.0)
    spmt_root.rotation_euler = (0.0, 0.0, 0.0)
    spmt_root.scale = (1.0, 1.0, 1.0)

    # En WEBGL sustituir datablocks multi-usuario de alta poligonización por LOD limpios
    if profile.upper() == "WEBGL":
        bogie_lod = _create_lod_bogie_mesh(mats)
        logo_lod = _create_lod_logo_mesh(mats)
        for bo in bogie_objs:
            bo.data = bogie_lod
        for lo in logo_objs:
            lo.data = logo_lod

    # Mapeo completo de los 17 materiales legados SPMT_* -> machinery_pbr_kit
    mat_remap = {
        "SPMT_Chasis_Rojo_TII": mats["safety_red"],
        "SPMT_Espina_Antracita": mats["spacex_slate"],
        "SPMT_Manguera_Hidr": mats["rubber_hose"],
        "SPMT_Acero_Pernos": mats["structural_steel"],
        "SPMT_Aluminio_Puertas": mats["galvanized"],
        "SPMT_Acero_Inox_Ctrl": mats["steel_304l"],
        "SPMT_Aviso_Amarillo": mats["caution_yellow"],
        "SPMT_Cromo_Vastago": mats["chrome_rod"],
        "SPMT_Bronce_Acoplador": mats["brass"],
        "SPMT_Conector_Electrico": mats["miller_blue"],
        "SPMT_LED_Trabajo": mats["led_white"],
        "SPMT_Baliza_Ambar": mats["led_amber"],
        "SPMT_Neumatico_Caucho": mats["rubber_tire"],
        "SPMT_Logo_Blanco": mats["spacex_white"],
        "SPMT_Puerta_Lamas": mats["cast_iron"],
        "SPMT_Rejilla_Radiador": mats["cast_iron"],
        "SPMT_Reflectante_RojoBlanco": mats["hazard_stripes"],
    }

    processed_meshes = set()
    for obj in appended:
        if obj.type != "MESH" or obj.data is None:
            continue
        me: bpy.types.Mesh = obj.data
        if me.name in processed_meshes:
            continue
        processed_meshes.add(me.name)

        # Remapear materiales legados sin duplicados
        for slot_i, old_m in enumerate(list(me.materials)):
            if old_m is None:
                me.materials[slot_i] = mats["structural_steel"]
            else:
                base_name = old_m.name.split(".")[0]
                if base_name in mat_remap:
                    me.materials[slot_i] = mat_remap[base_name]
        if len(me.materials) == 0:
            me.materials.append(mats["structural_steel"])

        # Recalcular normales por componente conectado (excepto placas 2D de logo) y forzar Box UV >= 98%
        bm = bmesh.new()
        try:
            bm.from_mesh(me)
            bm.normal_update()
            if bm.faces and not me.name.startswith("SPMT_SRC_Logo"):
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
            geo.apply_box_uv(bm, scale=0.5)
            bm.to_mesh(me)
            me.update()
        finally:
            bm.free()

    # Eliminar materiales legados huérfanos de la carga sin borrar MCH_Mat_*
    for m in list(bpy.data.materials):
        if m.users == 0 and not m.name.startswith("MCH_Mat_"):
            bpy.data.materials.remove(m)
    for me in list(bpy.data.meshes):
        if me.users == 0:
            bpy.data.meshes.remove(me)

    return spmt_root, bogie_objs


def _build_bts_and_night_kit(
    coll: bpy.types.Collection,
    root: bpy.types.Object,
    spmt_root: bpy.types.Object,
    bogie_objs: List[bpy.types.Object],
    mat_list: List[bpy.types.Material],
    mi: Dict[str, int],
    profile: str,
) -> None:
    is_cinema = profile.upper() == "CINEMA"
    bev_s = 2 if is_cinema else 1
    cyl_segs = 10 if is_cinema else 6
    hose_len_segs = 10 if is_cinema else 4
    hose_rad_segs = 7 if is_cinema else 5
    bw_macro = 0.008 if is_cinema else 0.0
    bw_small = 0.004 if is_cinema else 0.0

    cx = BTS_CENTER_X
    r_mid = 4.650

    # ==========================================================================
    # 1. RIG CONTROLLERS (`CTRL_Empty`)
    # ==========================================================================
    ctrl_steer = geo.create_ctrl_empty(
        "CTRL_SPMT_Steering", location=PIVOT_STEERING, coll=coll, parent=root, display_type="ARROWS", size=0.65
    )
    con_st = ctrl_steer.constraints.new(type="LIMIT_ROTATION")
    con_st.owner_space = "LOCAL"
    con_st.use_limit_x = True
    con_st.min_x = 0.0
    con_st.max_x = 0.0
    con_st.use_limit_y = True
    con_st.min_y = 0.0
    con_st.max_y = 0.0
    con_st.use_limit_z = True
    con_st.min_z = math.radians(-135.0)
    con_st.max_z = math.radians(135.0)

    for bo in bogie_objs:
        c = bo.constraints.new(type="COPY_ROTATION")
        c.target = ctrl_steer
        c.use_x = False
        c.use_y = False
        c.use_z = True
        c.owner_space = "LOCAL"
        c.target_space = "LOCAL"

    ctrl_beacons = geo.create_ctrl_empty(
        "CTRL_NightBeacons_RotZ", location=PIVOT_BEACON_PRIMARY, coll=coll, parent=root, display_type="ARROWS", size=0.32
    )
    con_bc = ctrl_beacons.constraints.new(type="LIMIT_ROTATION")
    con_bc.owner_space = "LOCAL"
    con_bc.use_limit_x = True
    con_bc.use_limit_y = True
    con_bc.use_limit_z = True
    con_bc.min_z = math.radians(-180.0)
    con_bc.max_z = math.radians(180.0)

    ctrl_floods = geo.create_ctrl_empty(
        "CTRL_Floodlights_Aim", location=PIVOT_FLOODLIGHTS, coll=coll, parent=root, display_type="ARROWS", size=0.45
    )
    ctrl_floods.rotation_euler = (0.0, 0.0, 0.0)
    con_fl = ctrl_floods.constraints.new(type="LIMIT_ROTATION")
    con_fl.owner_space = "LOCAL"
    con_fl.use_limit_x = True
    con_fl.use_limit_y = True
    con_fl.min_y = math.radians(-45.0)
    con_fl.max_y = math.radians(60.0)
    con_fl.use_limit_z = True

    piv_legs = geo.create_ctrl_empty(
        "Pivot_BTS_Legs_8", location=PIVOT_LEGS_8, coll=coll, parent=root, display_type="PLAIN_AXES", size=0.25
    )
    ctrl_legs = geo.create_ctrl_empty(
        "CTRL_BTS_Legs_8", location=(0.0, 0.0, 0.0), coll=coll, parent=piv_legs, display_type="ARROWS", size=0.45
    )
    con_lg = ctrl_legs.constraints.new(type="LIMIT_LOCATION")
    con_lg.owner_space = "LOCAL"
    con_lg.use_min_x = True
    con_lg.use_max_x = True
    con_lg.min_x = 0.0
    con_lg.max_x = 0.0
    con_lg.use_min_y = True
    con_lg.use_max_y = True
    con_lg.min_y = 0.0
    con_lg.max_y = 0.0
    con_lg.use_min_z = True
    con_lg.use_max_z = True
    con_lg.min_z = -0.480
    con_lg.max_z = 0.0

    # ==========================================================================
    # 2. VIGAS BOLSTER (SP = 7.000 m) + CELOSÍA BTS + ASIENTO Z = 4.000 m
    # ==========================================================================
    bm_truss = bmesh.new()
    bolster_len = 11.400
    for sy in (-SPMT_Y_HALF, SPMT_Y_HALF):
        # Patín elastómero sobre deck SPMT (Z = 1.500..1.545 m)
        geo.add_beveled_box(
            bm_truss,
            (cx, sy, 1.5225),
            (bolster_len, 0.74, 0.045),
            bevel_width=0.004,
            bevel_segments=1,
            mat_idx=mi["rubber_pad"],
        )
        # Viga H estructural principal (Z = 1.545..2.000 m)
        geo.add_structural_beam(
            bm_truss,
            (cx - 0.5 * bolster_len, sy, 1.7725),
            (cx + 0.5 * bolster_len, sy, 1.7725),
            profile="H",
            height=0.455,
            width=0.58,
            web_t=0.030,
            flange_t=0.036,
            bevel_width=0.004 if is_cinema else 0.0,
            mat_idx=mi["spacex_slate"],
        )
        # Nervios rigidizadores cada 1.40 m coincidiendo con paso de ejes SPMT
        for rx_off in (-4.90, -3.50, -2.10, -0.70, 0.70, 2.10, 3.50, 4.90):
            for side_y in (-0.18, 0.18):
                geo.add_beveled_box(
                    bm_truss,
                    (cx + rx_off, sy + side_y, 1.7725),
                    (0.032, 0.22, 0.38),
                    bevel_width=0.003,
                    bevel_segments=1,
                    mat_idx=mi["structural_steel"],
                )
        # Placas de cierre de extremos + bandas reflectantes
        for sx in (-1.0, 1.0):
            geo.add_beveled_box(
                bm_truss,
                (cx + sx * 0.5 * bolster_len, sy, 1.7725),
                (0.04, 0.62, 0.46),
                bevel_width=0.004,
                bevel_segments=1,
                mat_idx=mi["hazard_stripes"],
            )

    # Traviesas de cierre bajo el anillo inferior
    for sx in (-1.0, 1.0):
        geo.add_structural_beam(
            bm_truss,
            (cx + sx * 4.95, -SPMT_Y_HALF, 1.7725),
            (cx + sx * 4.95, SPMT_Y_HALF, 1.7725),
            profile="H",
            height=0.38,
            width=0.34,
            web_t=0.024,
            flange_t=0.030,
            bevel_width=0.0,
            mat_idx=mi["spacex_slate"],
        )

    # Anillo inferior (Z = 2.000..2.360 m) y anillo superior (Z = 3.580..3.970 m) + asiento Z = 4.000 m
    n_seg = 20
    pts_ring = []
    for k in range(n_seg):
        a = (2.0 * math.pi * k) / n_seg
        pts_ring.append((cx + r_mid * math.cos(a), r_mid * math.sin(a)))

    for k in range(n_seg):
        p0 = pts_ring[k]
        p1 = pts_ring[(k + 1) % n_seg]
        mid_xy = (0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1]))
        seg_v = Vector((p1[0] - p0[0], p1[1] - p0[1], 0.0))
        seg_l = seg_v.length
        yaw = math.atan2(seg_v.y, seg_v.x)

        # Cuerda inferior
        geo.add_beveled_box(
            bm_truss,
            (mid_xy[0], mid_xy[1], 2.180),
            (seg_l + 0.14, 0.48, 0.36),
            rot_euler=(0.0, 0.0, yaw),
            bevel_width=bw_macro,
            bevel_segments=bev_s,
            mat_idx=mi["spacex_slate"],
        )
        # Cuerda superior
        geo.add_beveled_box(
            bm_truss,
            (mid_xy[0], mid_xy[1], 3.775),
            (seg_l + 0.16, 0.54, 0.39),
            rot_euler=(0.0, 0.0, yaw),
            bevel_width=bw_macro,
            bevel_segments=bev_s,
            mat_idx=mi["spacex_slate"],
        )
        # Diagonal RHS alternada en K/N entre nodos k y k+1
        z_a, z_b = (2.34, 3.60) if (k % 2 == 0) else (3.60, 2.34)
        geo.add_structural_beam(
            bm_truss,
            (p0[0], p0[1], z_a),
            (p1[0], p1[1], z_b),
            profile="RHS",
            height=0.20,
            width=0.20,
            web_t=0.018,
            bevel_width=0.0,
            mat_idx=mi["structural_steel"],
        )

    # 20 Columnas verticales H + zapatas de asiento mecanizadas a exacto Z = 4.000 m (R = 4.50 m)
    for k in range(n_seg):
        a = (2.0 * math.pi * k) / n_seg
        ca, sa = math.cos(a), math.sin(a)
        px, py = cx + r_mid * ca, r_mid * sa
        geo.add_structural_beam(
            bm_truss,
            (px, py, 2.340),
            (px, py, 3.600),
            profile="H",
            height=0.28,
            width=0.28,
            web_t=0.020,
            flange_t=0.024,
            roll_deg=math.degrees(a),
            bevel_width=0.0,
            mat_idx=mi["spacex_slate"],
        )
        # Zapata mecanizada de contacto del Booster en R = 4.50 m, Z_top = 4.000 m
        sx, sy = cx + 4.500 * ca, 4.500 * sa
        geo.add_beveled_box(
            bm_truss,
            (sx, sy, 3.985),
            (0.24, 0.32, 0.030),
            rot_euler=(0.0, 0.0, a),
            bevel_width=0.003,
            bevel_segments=1,
            mat_idx=mi["steel_304l"],
        )

    # Cartelas triangulares pesadas uniendo el anillo inferior a las vigas bolster
    for k in range(n_seg):
        a = (2.0 * math.pi * k) / n_seg
        px, py = cx + r_mid * math.cos(a), r_mid * math.sin(a)
        if abs(abs(py) - SPMT_Y_HALF) < 1.35:
            sy_b = SPMT_Y_HALF if py >= 0.0 else -SPMT_Y_HALF
            geo.add_beveled_box(
                bm_truss,
                (px, 0.5 * (py + sy_b), 2.000),
                (0.32, max(0.30, abs(py - sy_b) + 0.32), 0.16),
                bevel_width=0.005,
                bevel_segments=1,
                mat_idx=mi["structural_steel"],
            )

    geo.finish_bmesh_to_object(
        "MCH_33_BTS_Bolsters_And_RingTruss",
        bm_truss,
        mat_list,
        coll,
        parent=root,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 3. 20 CLAMPS RADIALES HIDRÁULICOS + MANGUERAS EN ANILLO + CADENAS TRINCAJE
    # ==========================================================================
    bm_clamps = bmesh.new()
    for k in range(n_seg):
        a = (2.0 * math.pi * k) / n_seg
        ca, sa = math.cos(a), math.sin(a)
        rad = Vector((ca, sa, 0.0))
        tan = Vector((-sa, ca, 0.0))

        # Caja principal del clamp (1.10 x 0.44 x 0.36 m) sobre anillo superior
        c_box = Vector((cx, 0.0, 4.130)) + rad * 4.92
        geo.add_beveled_box(
            bm_clamps,
            tuple(c_box),
            (1.10, 0.44, 0.32),
            rot_euler=(0.0, 0.0, a),
            bevel_width=bw_macro,
            bevel_segments=bev_s,
            mat_idx=mi["spacex_slate"],
        )
        # Mordaza interior de retención (R = 4.46 m, Z = 4.00..4.28 m)
        c_jaw = Vector((cx, 0.0, 4.140)) + rad * 4.46
        geo.add_beveled_box(
            bm_clamps,
            tuple(c_jaw),
            (0.32, 0.34, 0.28),
            rot_euler=(0.0, 0.0, a),
            bevel_width=bw_small,
            bevel_segments=1,
            mat_idx=mi["steel_304l"],
        )
        # Cilindro hidráulico superior de accionamiento + vástago cromado
        p_c0 = Vector((cx, 0.0, 4.280)) + rad * 5.38
        p_c1 = Vector((cx, 0.0, 4.260)) + rad * 4.62
        if is_cinema:
            geo.add_hydraulic_cylinder(
                bm_clamps,
                tuple(p_c0),
                tuple(p_c1),
                bore_radius=0.055,
                rod_radius=0.032,
                barrel_ratio=0.58,
                add_ports=True,
                add_clevis=False,
                segs=cyl_segs,
                mat_barrel_idx=mi["cast_iron"],
                mat_rod_idx=mi["chrome_rod"],
                mat_collar_idx=mi["structural_steel"],
                mat_brass_idx=mi["brass"],
            )
        else:
            p_mid = p_c0.lerp(p_c1, 0.58)
            geo.add_cylinder_between(bm_clamps, tuple(p_c0), tuple(p_mid), r0=0.055, segs=6, mat_idx=mi["cast_iron"])
            geo.add_cylinder_between(bm_clamps, tuple(p_mid), tuple(p_c1), r0=0.032, segs=6, mat_idx=mi["chrome_rod"])
        # Tapa trasera amarilla de aviso / seguro
        p_cap = Vector((cx, 0.0, 4.130)) + rad * 5.49
        geo.add_beveled_box(
            bm_clamps,
            tuple(p_cap),
            (0.05, 0.36, 0.24),
            rot_euler=(0.0, 0.0, a),
            bevel_width=bw_small,
            bevel_segments=1,
            mat_idx=mi["caution_yellow"],
        )
        if is_cinema:
            for sgn_t in (-0.14, 0.14):
                b_pos = Vector((cx, 0.0, 4.290)) + rad * 5.05 + tan * sgn_t
                geo.add_hex_bolt(
                    bm_clamps,
                    tuple(b_pos),
                    normal=(0.0, 0.0, 1.0),
                    bolt_radius=0.022,
                    head_height=0.016,
                    with_washer=False,
                    mat_idx=mi["galvanized"],
                )
        # Manguera hidráulica en bucle entre clamps contiguos
        a_next = (2.0 * math.pi * ((k + 1) % n_seg)) / n_seg
        h0 = Vector((cx + 5.18 * math.cos(a + 0.04), 5.18 * math.sin(a + 0.04), 3.94))
        h1 = Vector((cx + 5.18 * math.cos(a_next - 0.04), 5.18 * math.sin(a_next - 0.04), 3.94))
        geo.add_catenary_hose(
            bm_clamps,
            tuple(h0),
            tuple(h1),
            sag=0.14,
            radius=0.016,
            segs_length=hose_len_segs,
            segs_radial=hose_rad_segs,
            add_fittings=is_cinema,
            mat_hose_idx=mi["rubber_hose"],
            mat_fitting_idx=mi["brass"],
        )

    # 8 Cadenas diagonales de trincaje entre vigas bolster y bolsillos de cubierta SPMT
    for sy_sgn in (-1.0, 1.0):
        sy_b = sy_sgn * SPMT_Y_HALF
        for rx_off in (-4.20, -1.40, 1.40, 4.20):
            for y_side in (-0.36, 0.36):
                p_top = (cx + rx_off, sy_b + y_side, 1.72)
                p_bot = (cx + rx_off + (0.45 if rx_off >= 0 else -0.45), sy_b + y_side * 3.15, 1.51)
                geo.add_cylinder_between(bm_clamps, p_top, p_bot, r0=0.016, segs=6, mat_idx=mi["cast_iron"])
                geo.add_cylinder_between(
                    bm_clamps,
                    tuple(Vector(p_top).lerp(Vector(p_bot), 0.35)),
                    tuple(Vector(p_top).lerp(Vector(p_bot), 0.65)),
                    r0=0.028,
                    segs=8,
                    mat_idx=mi["caution_yellow"],
                )

    _shift_bmesh_to_pivot(bm_clamps, (cx, 0.0, 4.10))
    geo.finish_bmesh_to_object(
        "MCH_33_BTS_Clamps_20_And_Manifold",
        bm_clamps,
        mat_list,
        coll,
        parent=root,
        location=(cx, 0.0, 4.10),
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 4. PASARELAS PERIMETRALES, BARANDILLAS 1.10 m, ESCALERAS Y PACK GSE
    # ==========================================================================
    bm_walk = bmesh.new()
    # 4 sectores de pasarela perimetral (evitando paso de los 2 trenes SPMT en ±Y donde cruza escalera)
    walk_sectors = [
        (math.radians(-36.0), math.radians(36.0), 8 if is_cinema else 4),
        (math.radians(54.0), math.radians(126.0), 8 if is_cinema else 4),
        (math.radians(144.0), math.radians(216.0), 8 if is_cinema else 4),
        (math.radians(234.0), math.radians(306.0), 8 if is_cinema else 4),
    ]
    r_walk_in, r_walk_out = 4.92, 5.64
    r_walk_mid = 0.5 * (r_walk_in + r_walk_out)
    w_walk = r_walk_out - r_walk_in

    for a0, a1, n_w in walk_sectors:
        rail_pts: List[Tuple[float, float, float]] = []
        for i in range(n_w):
            t0 = a0 + (a1 - a0) * (i / n_w)
            t1 = a0 + (a1 - a0) * ((i + 1) / n_w)
            tm = 0.5 * (t0 + t1)
            seg_len = r_walk_mid * (t1 - t0) + 0.04
            geo.add_beveled_box(
                bm_walk,
                (cx + r_walk_mid * math.cos(tm), r_walk_mid * math.sin(tm), 2.040),
                (w_walk, seg_len, 0.06),
                rot_euler=(0.0, 0.0, tm),
                bevel_width=bw_small,
                bevel_segments=1,
                mat_idx=mi["galvanized"],
            )
            if is_cinema or i == 0:
                geo.add_structural_beam(
                    bm_walk,
                    (cx + 4.86 * math.cos(t0), 4.86 * math.sin(t0), 2.00),
                    (cx + 5.60 * math.cos(t0), 5.60 * math.sin(t0), 2.00),
                    profile="C",
                    height=0.10,
                    width=0.06,
                    bevel_width=0.0,
                    mat_idx=mi["structural_steel"],
                )
            rail_pts.append((cx + 5.61 * math.cos(t0), 5.61 * math.sin(t0), 2.07))
        rail_pts.append((cx + 5.61 * math.cos(a1), 5.61 * math.sin(a1), 2.07))
        geo.add_guardrail(
            bm_walk,
            rail_pts,
            height=1.10,
            post_spacing=1.50 if is_cinema else 3.20,
            rail_radius=0.020,
            kickplate_height=0.11 if is_cinema else 0.0,
            closed_loop=False,
            mat_rail_idx=mi["caution_yellow"],
            mat_kick_idx=mi["hazard_stripes"],
        )

    # Topes exteriores exactos en Y = ±5.700 m (depth_y = 11.400 m) en los bordes de pasarela ±Y
    for sy_bumper in (-5.675, 5.675):
        geo.add_beveled_box(
            bm_walk,
            (cx, sy_bumper, 2.040),
            (1.10, 0.050, 0.080),
            bevel_width=bw_small,
            bevel_segments=1,
            mat_idx=mi["hazard_stripes"],
        )

    # 2 Escaleras con jaula de seguridad en costados +X / -X de la pasarela
    for ang_lad, f_dir in ((math.radians(18.0), (1.0, 0.32, 0.0)), (math.radians(198.0), (-1.0, -0.32, 0.0))):
        lx = cx + 5.68 * math.cos(ang_lad)
        ly = 5.68 * math.sin(ang_lad)
        geo.add_caged_ladder(
            bm_walk,
            (lx, ly, 0.35),
            height=3.45,
            facing=f_dir,
            width=0.46,
            rung_spacing=0.32 if is_cinema else 0.60,
            cage_start_z=2.10 if is_cinema else 99.0,
            cage_radius=0.34,
            mat_rail_idx=mi["caution_yellow"],
            mat_cage_idx=mi["galvanized"],
        )

    # Plataforma auxiliar +X para Armario HPU/Purga y Generador Diésel Compacto
    geo.add_beveled_box(
        bm_walk,
        (cx + 5.55, 0.0, 1.98),
        (1.25, 2.50, 0.10),
        bevel_width=0.008,
        bevel_segments=1,
        mat_idx=mi["structural_steel"],
    )
    # Armario NEMA hidráulico/purga (Y = -0.68 m)
    geo.add_beveled_box(
        bm_walk,
        (cx + 5.62, -0.68, 2.63),
        (0.68, 0.85, 1.20),
        bevel_width=0.012,
        bevel_segments=bev_s,
        mat_idx=mi["spacex_white"],
    )
    geo.add_beveled_box(
        bm_walk,
        (cx + 5.97, -0.68, 2.80),
        (0.02, 0.36, 0.24),
        bevel_width=0.002,
        bevel_segments=1,
        mat_idx=mi["hmi_screen"],
    )
    geo.add_beveled_box(
        bm_walk,
        (cx + 5.97, -0.68, 2.40),
        (0.015, 0.42, 0.16),
        bevel_width=0.002,
        bevel_segments=1,
        mat_idx=mi["wll_plate"],
    )
    # Generador auxiliar diésel encapsulado (Y = +0.58 m)
    geo.add_beveled_box(
        bm_walk,
        (cx + 5.58, 0.58, 2.56),
        (0.86, 1.22, 1.06),
        bevel_width=0.016,
        bevel_segments=bev_s,
        mat_idx=mi["miller_blue"],
    )
    geo.add_beveled_box(
        bm_walk,
        (cx + 6.02, 0.58, 2.62),
        (0.03, 0.72, 0.54),
        bevel_width=0.004,
        bevel_segments=1,
        mat_idx=mi["cast_iron"],
    )
    geo.add_cylinder_between(
        bm_walk,
        (cx + 5.58, 0.95, 3.09),
        (cx + 5.58, 0.95, 3.42),
        r0=0.045,
        segs=10,
        mat_idx=mi["steel_304l"],
    )
    # Mangueras umbilicales desde armario HPU hacia el anillo superior
    for y_u in (-0.85, -0.52):
        geo.add_catenary_hose(
            bm_walk,
            (cx + 5.60, y_u, 3.22),
            (cx + 4.92, y_u * 0.85, 3.78),
            sag=0.18,
            radius=0.022,
            segs_length=hose_len_segs,
            segs_radial=hose_rad_segs,
            add_fittings=True,
            mat_hose_idx=mi["rubber_hose"],
            mat_fitting_idx=mi["brass"],
        )

    geo.finish_bmesh_to_object(
        "MCH_33_BTS_Walkways_Ladders_GSE",
        bm_walk,
        mat_list,
        coll,
        parent=root,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 5. 8 PATAS TELESCÓPICAS (`CTRL_BTS_Legs_8`) + CAMISAS FIJAS
    # ==========================================================================
    leg_angles_deg = (22.5, 67.5, 112.5, 157.5, 202.5, 247.5, 292.5, 337.5)
    r_leg = 5.05

    bm_sleeves = bmesh.new()
    bm_legs_inner = bmesh.new()
    for a_deg in leg_angles_deg:
        a = math.radians(a_deg)
        lx, ly = cx + r_leg * math.cos(a), r_leg * math.sin(a)
        # Camisa exterior fija bajo pasarela + cartela al anillo inferior
        geo.add_structural_beam(
            bm_sleeves,
            (lx, ly, 1.12),
            (lx, ly, 2.00),
            profile="RHS",
            height=0.34,
            width=0.34,
            web_t=0.024,
            bevel_width=0.004 if is_cinema else 0.0,
            mat_idx=mi["spacex_slate"],
        )
        geo.add_beveled_box(
            bm_sleeves,
            (cx + 4.82 * math.cos(a), 4.82 * math.sin(a), 1.92),
            (0.42, 0.30, 0.20),
            rot_euler=(0.0, 0.0, a),
            bevel_width=0.006,
            bevel_segments=1,
            mat_idx=mi["structural_steel"],
        )
        # Vástago interior móvil (Z = 0.53..1.88 m) + zapata base (Z = 0.48..0.53 m)
        geo.add_structural_beam(
            bm_legs_inner,
            (lx, ly, 0.530),
            (lx, ly, 1.880),
            profile="RHS",
            height=0.25,
            width=0.25,
            web_t=0.020,
            bevel_width=0.0,
            mat_idx=mi["chrome_rod"],
        )
        geo.add_beveled_box(
            bm_legs_inner,
            (lx, ly, 0.505),
            (0.56, 0.56, 0.050),
            bevel_width=0.006,
            bevel_segments=1,
            mat_idx=mi["caution_yellow"],
        )
        # Pasador de bloqueo
        geo.add_cylinder_between(
            bm_legs_inner,
            (lx - 0.19, ly, 1.04),
            (lx + 0.19, ly, 1.04),
            r0=0.022,
            segs=8,
            mat_idx=mi["brass"],
        )

    geo.finish_bmesh_to_object(
        "MCH_33_BTS_Legs_Sleeves_8",
        bm_sleeves,
        mat_list,
        coll,
        parent=root,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )
    _shift_bmesh_to_pivot(bm_legs_inner, PIVOT_LEGS_8)
    geo.finish_bmesh_to_object(
        "MCH_33_BTS_Legs_Lower_8",
        bm_legs_inner,
        mat_list,
        coll,
        parent=ctrl_legs,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )

    # ==========================================================================
    # 6. NIGHT KIT: 4 MÁSTILES LED (Z = 5.600 m), 6 BALIZAS ÁMBAR, TIRAS LED
    # ==========================================================================
    bm_masts = bmesh.new()
    mast_angles_deg = (45.0, 135.0, 225.0, 315.0)
    r_mast = 5.38

    for m_idx, a_deg in enumerate(mast_angles_deg):
        a = math.radians(a_deg)
        mx, my = cx + r_mast * math.cos(a), r_mast * math.sin(a)
        # Base telescópica inferior (Z = 3.60..4.55 m) y mástil superior (Z = 4.55..5.45 m)
        geo.add_structural_beam(
            bm_masts,
            (mx, my, 3.60),
            (mx, my, 4.55),
            profile="RHS",
            height=0.12,
            width=0.12,
            web_t=0.012,
            bevel_width=0.0,
            mat_idx=mi["spacex_slate"],
        )
        geo.add_structural_beam(
            bm_masts,
            (mx, my, 4.55),
            (mx, my, 5.45),
            profile="RHS",
            height=0.085,
            width=0.085,
            web_t=0.010,
            bevel_width=0.0,
            mat_idx=mi["galvanized"],
        )
        # Soporte lateral al anillo superior
        geo.add_beveled_box(
            bm_masts,
            (cx + 5.14 * math.cos(a), 5.14 * math.sin(a), 3.78),
            (0.48, 0.18, 0.20),
            rot_euler=(0.0, 0.0, a),
            bevel_width=0.004,
            bevel_segments=1,
            mat_idx=mi["structural_steel"],
        )
        # Cable de alimentación en espiral/catenaria
        geo.add_catenary_hose(
            bm_masts,
            (mx, my, 4.45),
            (mx + 0.08 * math.cos(a), my + 0.08 * math.sin(a), 5.38),
            sag=0.08,
            radius=0.012,
            segs_length=8 if is_cinema else 5,
            segs_radial=6,
            add_fittings=False,
            mat_hose_idx=mi["rubber_hose"],
            mat_fitting_idx=mi["brass"],
        )

    # Tiras laterales LED ámbar/rojas de escolta nocturna en ambos trenes SPMT (Y = ±4.715 m, Z = 1.24 m)
    for y_skirt in (-4.716, -2.284, 2.284, 4.716):
        for x_seg in (-5.2, -1.8, 1.6, 5.0, 8.4):
            geo.add_beveled_box(
                bm_masts,
                (x_seg, y_skirt, 1.255),
                (0.45, 0.014, 0.032),
                bevel_width=0.002,
                bevel_segments=1,
                mat_idx=mi["led_amber"],
            )
    # Luces de gálibo rojas traseras (+X = 11.18 m) y frontales (-X = -11.04 m)
    for sy_t in (-3.50, 3.50):
        for dy_l in (-0.95, 0.95):
            geo.add_beveled_box(
                bm_masts,
                (11.18, sy_t + dy_l, 1.32),
                (0.025, 0.14, 0.08),
                bevel_width=0.003,
                bevel_segments=1,
                mat_idx=mi["led_red"],
            )
            geo.add_beveled_box(
                bm_masts,
                (-11.04, sy_t + dy_l, 1.12),
                (0.025, 0.14, 0.08),
                bevel_width=0.003,
                bevel_segments=1,
                mat_idx=mi["led_white"],
            )

    geo.finish_bmesh_to_object(
        "MCH_33_NightKit_Masts_And_Markers",
        bm_masts,
        mat_list,
        coll,
        parent=root,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )

    # 4 Cabezas dobles de focos LED nocturnos a Z = 5.45..5.600 m (`CTRL_Floodlights_Aim`)
    for m_idx, a_deg in enumerate(mast_angles_deg, start=1):
        a = math.radians(a_deg)
        mx, my = cx + r_mast * math.cos(a), r_mast * math.sin(a)
        pivot_head = (mx, my, 5.450)
        piv_fh = geo.create_ctrl_empty(
            f"Pivot_Floodlight_{m_idx:02d}",
            location=pivot_head,
            coll=coll,
            parent=root,
            display_type="PLAIN_AXES",
            size=0.12,
        )
        piv_fh.rotation_euler = (0.0, 0.0, a)

        # BMesh en espacio local del pivote: +X apunta radialmente hacia el exterior, +Z arriba
        bm_fh = bmesh.new()
        geo.add_beveled_box(
            bm_fh,
            (0.0, 0.0, 0.020),
            (0.06, 0.42, 0.06),
            bevel_width=0.004,
            bevel_segments=1,
            mat_idx=mi["cast_iron"],
        )
        for s_off in (-0.14, 0.14):
            geo.add_beveled_box(
                bm_fh,
                (0.0, s_off, 0.065),
                (0.14, 0.22, 0.155),
                bevel_width=0.006,
                bevel_segments=1,
                mat_idx=mi["cast_iron"],
            )
            # Lente LED emisiva blanca en cara +X (orientada hacia el exterior/abajo)
            geo.add_beveled_box(
                bm_fh,
                (0.072, s_off, 0.065),
                (0.016, 0.18, 0.12),
                bevel_width=0.002,
                bevel_segments=1,
                mat_idx=mi["led_white"],
            )
        fh_obj = geo.finish_bmesh_to_object(
            f"MCH_33_Floodlight_Head_{m_idx:02d}",
            bm_fh,
            mat_list,
            coll,
            parent=piv_fh,
            location=(0.0, 0.0, 0.0),
            rot_euler=(0.0, math.radians(15.0), 0.0),
            uv_mode="BOX",
            uv_scale=0.5,
            sharp_angle_deg=35.0,
        )
        c_fl = fh_obj.constraints.new(type="COPY_ROTATION")
        c_fl.target = ctrl_floods
        c_fl.use_x = False
        c_fl.use_y = True
        c_fl.use_z = False
        c_fl.owner_space = "LOCAL"
        c_fl.target_space = "LOCAL"
        c_fl.mix_mode = "ADD"

    # 6 Balizas rotativas LED ámbar (`CTRL_NightBeacons_RotZ`): 2 en PPUs + 4 en esquinas BTS
    beacon_pivots = [
        PIVOT_BEACON_PRIMARY,
        (-10.795, 4.425, 1.820),
    ]
    for a_deg in mast_angles_deg:
        a = math.radians(a_deg)
        beacon_pivots.append((cx + 5.60 * math.cos(a), 5.60 * math.sin(a), 3.22))

    # Postes fijos para las 4 balizas en barandillas BTS
    bm_bst = bmesh.new()
    for bp in beacon_pivots[2:]:
        geo.add_cylinder_between(bm_bst, (bp[0], bp[1], 2.08), (bp[0], bp[1], bp[2]), r0=0.022, segs=8, mat_idx=mi["caution_yellow"])
    geo.finish_bmesh_to_object(
        "MCH_33_NightBeacons_Stanchions",
        bm_bst,
        mat_list,
        coll,
        parent=root,
        uv_mode="BOX",
        uv_scale=0.5,
        sharp_angle_deg=35.0,
    )

    for b_idx, bp in enumerate(beacon_pivots, start=1):
        bm_b = bmesh.new()
        geo.add_cylinder_between(bm_b, (bp[0], bp[1], bp[2]), (bp[0], bp[1], bp[2] + 0.045), r0=0.068, segs=10, mat_idx=mi["cast_iron"])
        geo.add_cylinder_between(bm_b, (bp[0], bp[1], bp[2] + 0.045), (bp[0], bp[1], bp[2] + 0.165), r0=0.056, r1=0.048, segs=10, mat_idx=mi["led_amber"])
        # Reflector asimétrico interior/rotor
        geo.add_beveled_box(bm_b, (bp[0] + 0.025, bp[1], bp[2] + 0.105), (0.045, 0.018, 0.075), bevel_width=0.002, bevel_segments=1, mat_idx=mi["chrome_rod"])
        _shift_bmesh_to_pivot(bm_b, bp)

        if b_idx == 1:
            geo.finish_bmesh_to_object(
                f"MCH_33_NightBeacon_Rotor_{b_idx:02d}",
                bm_b,
                mat_list,
                coll,
                parent=ctrl_beacons,
                location=(0.0, 0.0, 0.0),
                uv_mode="BOX",
                uv_scale=0.5,
                sharp_angle_deg=35.0,
            )
        else:
            b_obj = geo.finish_bmesh_to_object(
                f"MCH_33_NightBeacon_Rotor_{b_idx:02d}",
                bm_b,
                mat_list,
                coll,
                parent=root,
                location=bp,
                uv_mode="BOX",
                uv_scale=0.5,
                sharp_angle_deg=35.0,
            )
            cb = b_obj.constraints.new(type="COPY_ROTATION")
            cb.target = ctrl_beacons
            cb.use_x = False
            cb.use_y = False
            cb.use_z = True
            cb.owner_space = "LOCAL"
            cb.target_space = "LOCAL"


def build_asset(profile: str = "CINEMA") -> Dict[str, object]:
    prof = profile.upper()
    coll, root = geo.create_asset_hierarchy(ASSET_ID, clear_existing=True)
    mats, mat_list, mi = _build_materials(prof)

    spmt_root, bogie_objs = _append_and_upgrade_legacy_spmt(coll, root, mats, prof)
    _build_bts_and_night_kit(coll, root, spmt_root, bogie_objs, mat_list, mi, prof)

    bpy.context.view_layer.update()
    shift_z = geo.ground_asset_to_z0(root)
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
        "tris": total_tris,
        "bounds": bounds,
        "shift_z": shift_z,
    }


def _export_glb(glb_path: Path) -> None:
    pbr.clamp_materials_for_webgl()
    for o in bpy.context.view_layer.objects:
        o.select_set(o.type in ("MESH", "EMPTY") and not o.hide_viewport)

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
    args = _parse_args(sys.argv)
    blend_path = Path(config_paths.get_machinery_blend_path(ASSET_ID, FAMILY))
    glb_path = Path(config_paths.get_machinery_glb_path(ASSET_ID))

    if args.profile in ("CINEMA", "BOTH"):
        res_b = build_asset(profile="CINEMA")
        blend_path.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
        print(
            f"[PERFIL B] Guardado {blend_path} | tris={res_b['tris']} | "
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
