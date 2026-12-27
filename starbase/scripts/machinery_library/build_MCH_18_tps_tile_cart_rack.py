#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_MCH_18_tps_tile_cart_rack.py
==================================
Generador paramétrico 100% original (Python/BMesh) en Blender 5.1.2 para
`MCH_18_tps_tile_cart_rack` (Carro-rack inclinado de losetas cerámicas TPS hexagonales).

Especificaciones clave:
  - Envolvente nominal: 1.85 m (X) x 1.15 m (Y) x 1.75 m (Z), base en Z = 0.000 m.
  - Compatibilidad: reemplazo directo de `ST05_TileCart_*` (1.80 x 1.10 m) y losetas
    hexagonales V3 (`0.180 m` entre caras planas, `0.055 m` espesor, radio R=4.578 m).
  - Rig: `CTRL_Empty` (`CTRL_Casters_Swivel`, `CTRL_PinDrawer_SlideX`, `CTRL_TrayTilt`).
  - Doble perfil: `--profile CINEMA|WEBGL|BOTH` (por defecto `BOTH`).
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

ASSET_ID = "MCH_18_tps_tile_cart_rack"
FAMILY = "W4"
UV_SCALE = 0.5


def _build_materials(profile: str) -> Tuple[List[bpy.types.Material], Dict[str, int]]:
    base = pbr.build_machinery_materials(profile=profile)
    tps_ceramic = pbr.make_organic_workshop_mat(
        "MCH_Mat_TPS_Tile_Ceramic",
        hex_color="#121418",
        roughness=0.62,
        bump_scale=52.0,
        bump_strength=0.04,
        profile=profile,
    )
    tps_core = pbr.make_organic_workshop_mat(
        "MCH_Mat_TPS_Tile_Core",
        hex_color="#D9D7D0",
        roughness=0.86,
        bump_scale=75.0,
        bump_strength=0.06,
        profile=profile,
    )
    qr_plate = pbr.make_organic_workshop_mat(
        "MCH_Mat_QR_Plate",
        hex_color="#ECEEF2",
        roughness=0.44,
        bump_scale=85.0,
        bump_strength=0.02,
        profile=profile,
    )
    mat_map = {
        "caution_yellow": base["caution_yellow"],
        "spacex_slate": base["spacex_slate"],
        "spacex_white": base["spacex_white"],
        "foam_dark": base["foam_dark"],
        "tps_ceramic": tps_ceramic,
        "tps_core": tps_core,
        "qr_plate": qr_plate,
        "steel_304l": base["steel_304l"],
        "cast_iron": base["cast_iron"],
        "rubber_tire": base["rubber_tire"],
        "copper": base["copper"],
        "hazard_stripes": base["hazard_stripes"],
        "wll_plate": base["wll_plate"],
        "hmi_screen": base["hmi_screen"],
        "rubber_hose": base["rubber_hose"],
    }
    keys = list(mat_map.keys())
    return [mat_map[k] for k in keys], {k: i for i, k in enumerate(keys)}


def _add_hex_tps_tile(
    bm: bmesh.types.BMesh,
    center: Vector,
    normal: Vector,
    up_hint: Vector,
    flat_to_flat: float,
    thickness: float,
    mat_ceramic: int,
    mat_core: int,
    mat_qr: int,
    detailed: bool = True,
) -> None:
    """Construye una loseta TPS hexagonal curva (0.180 m, R=4.578 m) con núcleo trasero y etiqueta QR."""
    n = normal.normalized()
    u = up_hint.cross(n)
    if u.length < 1e-6:
        u = Vector((1.0, 0.0, 0.0))
    else:
        u.normalize()
    v = n.cross(u).normalized()

    r_corner = flat_to_flat / math.sqrt(3.0)
    r_bevel = r_corner * 0.94
    r_step = r_corner * 0.88
    curve_r = 4.578

    def _pt(ang: float, rad: float, depth_n: float) -> Vector:
        lx = math.cos(ang) * rad
        ly = math.sin(ang) * rad
        sag = (lx * lx) / (2.0 * curve_r)
        return center + u * lx + v * ly + n * (depth_n - sag)

    angles = [math.radians(60.0 * k + 30.0) for k in range(6)]
    ring_back = [bm.verts.new(_pt(a, r_step, -0.5 * thickness)) for a in angles]
    ring_mid = [bm.verts.new(_pt(a, r_corner, -0.15 * thickness)) for a in angles]
    ring_front = [bm.verts.new(_pt(a, r_bevel, 0.5 * thickness)) for a in angles]

    faces_core: List[bmesh.types.BMFace] = []
    faces_cer: List[bmesh.types.BMFace] = []

    f_back = bm.faces.new(list(reversed(ring_back)))
    faces_core.append(f_back)
    f_front = bm.faces.new(ring_front)
    faces_cer.append(f_front)

    for k in range(6):
        nk = (k + 1) % 6
        faces_core.append(bm.faces.new((ring_back[k], ring_back[nk], ring_mid[nk], ring_mid[k])))
        faces_cer.append(bm.faces.new((ring_mid[k], ring_mid[nk], ring_front[nk], ring_front[k])))

    geo._recalc_part_normals(bm, faces_core + faces_cer)
    for f in faces_core:
        f.material_index = mat_core
    for f in faces_cer:
        f.material_index = mat_ceramic

    if detailed:
        # Etiqueta DataMatrix/QR blanca en esquina superior + cavidad indicadora frontal
        tag_c = center + u * (0.34 * flat_to_flat) + v * (0.26 * flat_to_flat) + n * (0.5 * thickness + 0.001)
        rot_m = Matrix((u, v, n)).transposed().to_euler("XYZ")
        geo.add_beveled_box(
            bm,
            center=tuple(tag_c),
            dims=(0.024, 0.024, 0.003),
            rot_euler=(rot_m.x, rot_m.y, rot_m.z),
            bevel_width=0.0008,
            bevel_segments=1,
            mat_idx=mat_qr,
        )


def _build_caster_bmesh(
    bm: bmesh.types.BMesh,
    mats: Dict[str, int],
    segs: int,
    has_brake: bool = True,
) -> None:
    """Construye una rueda giratoria industrial (base Z=0.000 m hasta placa superior Z=0.210 m)."""
    # Rueda centrada en Z = 0.075 m (outer_radius = 0.075 m -> toca Z = 0.000 m)
    wheel_r = 0.075
    wheel_w = 0.048
    # Desplazamiento trail en -Y para realismo de horquilla giratoria
    trail_y = -0.032
    geo.add_wheel_tire_assembly(
        bm,
        center=(0.0, trail_y, wheel_r),
        axis=(1.0, 0.0, 0.0),
        outer_radius=wheel_r,
        width=wheel_w,
        rim_radius_ratio=0.56,
        tread_lugs=0,
        segs=segs,
        mat_tire_idx=mats["rubber_tire"],
        mat_rim_idx=mats["cast_iron"],
        mat_bolt_idx=mats["steel_304l"],
    )
    # Placa superior de montaje (Z = 0.194 .. 0.210)
    geo.add_beveled_box(
        bm,
        center=(0.0, 0.0, 0.202),
        dims=(0.115, 0.115, 0.016),
        bevel_width=0.003,
        bevel_segments=1,
        mat_idx=mats["cast_iron"],
    )
    for sx in (-0.042, 0.042):
        for sy in (-0.042, 0.042):
            geo.add_hex_bolt(
                bm,
                pos=(sx, sy, 0.210),
                normal=(0.0, 0.0, 1.0),
                bolt_radius=0.007,
                head_height=0.007,
                with_washer=True,
                mat_idx=mats["steel_304l"],
            )
    # Corona de bolas giratoria (Z = 0.172 .. 0.194)
    geo.add_cylinder_between(
        bm,
        (0.0, 0.0, 0.172),
        (0.0, 0.0, 0.194),
        r0=0.046,
        r1=0.050,
        segs=max(12, segs),
        bevel_caps=0.002,
        mat_idx=mats["steel_304l"],
    )
    # Horquilla lateral izquierda/derecha
    for sgn in (-1.0, 1.0):
        px = sgn * 0.036
        geo.add_beveled_box(
            bm,
            center=(px, trail_y * 0.5, 0.122),
            dims=(0.010, 0.072, 0.098),
            rot_euler=(math.radians(18.0), 0.0, 0.0),
            bevel_width=0.002,
            bevel_segments=1,
            mat_idx=mats["cast_iron"],
        )
    # Eje pasante y protector puntera (toe guard)
    geo.add_cylinder_between(
        bm,
        (-0.048, trail_y, wheel_r),
        (0.048, trail_y, wheel_r),
        r0=0.011,
        segs=10,
        bevel_caps=0.002,
        mat_idx=mats["steel_304l"],
    )
    if has_brake:
        geo.add_beveled_box(
            bm,
            center=(0.0, trail_y - 0.056, 0.118),
            dims=(0.054, 0.042, 0.010),
            rot_euler=(math.radians(-22.0), 0.0, 0.0),
            bevel_width=0.002,
            bevel_segments=1,
            mat_idx=mats["caution_yellow"],
        )


def build_asset(profile: str = "CINEMA") -> Tuple[Path, Path | None]:
    prof = profile.upper()
    is_cinema = prof == "CINEMA"
    segs_cyl = 16 if is_cinema else 12
    segs_hose = 14 if is_cinema else 10
    bevel_seg = 2 if is_cinema else 1

    geo.setup_metric_scene(clear_scene=True)
    mat_list, mats = _build_materials(prof)
    coll, root = geo.create_asset_hierarchy(ASSET_ID, clear_existing=False)

    # ------------------------------------------------------------------
    # 1. CHASIS BASE SOLDADO (RHS 50x50), PARAGOLPES, MANILLARES, ESD, HMI
    #    Envolvente X: -0.925..+0.925 (1.85 m), Y: -0.575..+0.575 (1.15 m)
    # ------------------------------------------------------------------
    bm_base = bmesh.new()
    bx = 0.875   # centros largueros X (0.875 + 0.025 + 0.025 bumper = 0.925)
    by = 0.525   # centros largueros Y (0.525 + 0.025 + 0.025 bumper = 0.575)
    z_ch = 0.235 # centro vigas RHS 50x50 (Z = 0.210..0.260)

    # Marco perimetral RHS 50x50
    for sy in (-by, by):
        geo.add_structural_beam(
            bm_base, (-bx, sy, z_ch), (bx, sy, z_ch),
            profile="RHS", height=0.050, width=0.050, web_t=0.005,
            bevel_width=0.002, mat_idx=mats["spacex_slate"],
        )
    for sx in (-bx, bx):
        geo.add_structural_beam(
            bm_base, (sx, -by + 0.025, z_ch), (sx, by - 0.025, z_ch),
            profile="RHS", height=0.050, width=0.050, web_t=0.005,
            bevel_width=0.002, mat_idx=mats["spacex_slate"],
        )
    # Travesaños internos de soporte (4x)
    for tx in (-0.64, -0.22, 0.22, 0.64):
        geo.add_structural_beam(
            bm_base, (tx, -by + 0.025, z_ch), (tx, by - 0.025, z_ch),
            profile="RHS", height=0.045, width=0.045, web_t=0.004,
            bevel_width=0.001, mat_idx=mats["spacex_slate"],
        )
    # Cartelas de esquina + placas soporte ruedas
    for cx in (-0.76, 0.76):
        for cy in (-0.43, 0.43):
            geo.add_beveled_box(
                bm_base, center=(cx, cy, 0.214), dims=(0.15, 0.15, 0.012),
                bevel_width=0.002, bevel_segments=1, mat_idx=mats["spacex_slate"],
            )
    # Paragolpes EPDM y esquinas hazard exactas en X=±0.925, Y=±0.575
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            geo.add_beveled_box(
                bm_base,
                center=(sx * 0.895, sy * 0.545, z_ch),
                dims=(0.060, 0.060, 0.058),
                bevel_width=0.008, bevel_segments=bevel_seg,
                mat_idx=mats["rubber_tire"],
            )
            geo.add_beveled_box(
                bm_base,
                center=(sx * 0.80, sy * 0.545, z_ch),
                dims=(0.12, 0.048, 0.052),
                bevel_width=0.004, bevel_segments=1,
                mat_idx=mats["hazard_stripes"],
            )

    # Plataforma inferior de chapa + carcasa hueca del cajón de pines (Z = 0.26..0.474)
    # Bahía abierta en +X (X = 0.04..0.84) para evitar intersección BVH con el cajón en reposo
    geo.add_beveled_box(
        bm_base, center=(0.0, 0.0, 0.272), dims=(1.62, 0.96, 0.024),
        bevel_width=0.004, bevel_segments=1, mat_idx=mats["spacex_slate"],
    )
    # Compartimento trasero cerrado (X = -0.74..+0.04, 40 mm detrás del cajón)
    geo.add_beveled_box(
        bm_base, center=(-0.35, 0.0, 0.378), dims=(0.78, 0.83, 0.184),
        bevel_width=0.005, bevel_segments=bevel_seg, mat_idx=mats["spacex_slate"],
    )
    # Paredes laterales de la bahía del cajón (Y = ±0.408, cara interior ±0.397 > ±0.384 guías)
    for sy_w in (-0.408, 0.408):
        geo.add_beveled_box(
            bm_base, center=(0.44, sy_w, 0.378), dims=(0.80, 0.022, 0.184),
            bevel_width=0.003, bevel_segments=1, mat_idx=mats["spacex_slate"],
        )
    # Tapa superior de la carcasa (Z = 0.460..0.474, despeja pines Z=0.449 y frente Z=0.448)
    geo.add_beveled_box(
        bm_base, center=(0.44, 0.0, 0.467), dims=(0.80, 0.838, 0.014),
        bevel_width=0.003, bevel_segments=1, mat_idx=mats["spacex_slate"],
    )

    # 8 Montantes verticales estáticos inferiores (Z = 0.27..0.62 m) con orejetas trunnion en Z = 0.62 m
    stanchion_xs = (-0.74, -0.26, 0.26, 0.72)
    for side_sgn in (-1.0, 1.0):
        sy_st = side_sgn * 0.445  # cara interior ±0.425, despeja bahía (±0.419) y bastidor basculante (±0.405)
        for px in stanchion_xs:
            is_pivot = abs(px) > 0.50
            top_z = 0.62 if is_pivot else 0.54
            geo.add_structural_beam(
                bm_base, (px, sy_st, 0.27), (px, sy_st, top_z),
                profile="RHS", height=0.040, width=0.040, web_t=0.004,
                bevel_width=0.001, mat_idx=mats["spacex_slate"],
            )
            if is_pivot:
                # Horquilla clevis y casquillo en Z = 0.62 m (holgura de cojinete 2 mm respecto a ±0.420)
                geo.add_beveled_box(
                    bm_base, center=(px, side_sgn * 0.446, 0.62), dims=(0.064, 0.044, 0.054),
                    bevel_width=0.004, bevel_segments=1, mat_idx=mats["cast_iron"],
                )
                geo.add_cylinder_between(
                    bm_base, (px, side_sgn * 0.422, 0.62), (px, side_sgn * 0.472, 0.62),
                    r0=0.016, segs=12, bevel_caps=0.002, mat_idx=mats["steel_304l"],
                )
            else:
                # Tope elastomérico de inclinación en Z = 0.545 m
                geo.add_beveled_box(
                    bm_base, center=(px, sy_st, 0.546), dims=(0.048, 0.048, 0.014),
                    bevel_width=0.002, bevel_segments=1, mat_idx=mats["rubber_tire"],
                )

    # Manillares ergonómicos 304L en extremo -X (llega a X = -0.925, despeja rack basculante X >= -0.79)
    for sy in (-0.36, 0.36):
        geo.add_cylinder_between(
            bm_base, (-0.84, sy, 0.26), (-0.905, sy, 0.98),
            r0=0.017, segs=segs_cyl, bevel_caps=0.002, mat_idx=mats["steel_304l"],
        )
        geo.add_cylinder_between(
            bm_base, (-0.82, sy, 0.98), (-0.905, sy, 0.98),
            r0=0.017, segs=segs_cyl, bevel_caps=0.002, mat_idx=mats["steel_304l"],
        )
    geo.add_cylinder_between(
        bm_base, (-0.905, -0.36, 0.98), (-0.905, 0.36, 0.98),
        r0=0.020, segs=segs_cyl, bevel_caps=0.003, mat_idx=mats["rubber_tire"],
    )

    # Pedal freno de bloqueo de suelo (floor-lock) en -X
    geo.add_beveled_box(
        bm_base, center=(-0.78, 0.0, 0.155), dims=(0.14, 0.14, 0.13),
        bevel_width=0.004, bevel_segments=1, mat_idx=mats["cast_iron"],
    )
    geo.add_cylinder_between(
        bm_base, (-0.78, 0.0, 0.022), (-0.78, 0.0, 0.10),
        r0=0.042, segs=segs_cyl, mat_idx=mats["rubber_tire"],
    )

    # Toma de tierra ESD de cobre + correa/cadena catenaria hacia el suelo
    geo.add_beveled_box(
        bm_base, center=(-0.68, -0.515, 0.24), dims=(0.06, 0.028, 0.045),
        bevel_width=0.003, bevel_segments=1, mat_idx=mats["copper"],
    )
    geo.add_catenary_hose(
        bm_base, (-0.68, -0.525, 0.22), (-0.54, -0.525, 0.025),
        sag=0.05, radius=0.006, segs_length=segs_hose, segs_radial=8,
        add_fittings=True, mat_hose_idx=mats["copper"], mat_fitting_idx=mats["steel_304l"],
    )

    # Placa WLL 150 kg y portapapeles de manifiesto A4 en cara frontal -Y
    geo.add_beveled_box(
        bm_base, center=(-0.48, -0.495, 0.38), dims=(0.24, 0.012, 0.12),
        bevel_width=0.002, bevel_segments=1, mat_idx=mats["wll_plate"],
    )
    # Soporte tablet/lector de códigos de barras + cable espiral en extremo +X/-Y
    geo.add_cylinder_between(
        bm_base, (0.78, -0.475, 0.26), (0.83, -0.485, 0.96),
        r0=0.015, segs=segs_cyl, mat_idx=mats["steel_304l"],
    )
    geo.add_beveled_box(
        bm_base, center=(0.83, -0.505, 1.02), dims=(0.22, 0.04, 0.16),
        rot_euler=(math.radians(22.0), 0.0, math.radians(-12.0)),
        bevel_width=0.006, bevel_segments=bevel_seg, mat_idx=mats["spacex_slate"],
    )
    geo.add_beveled_box(
        bm_base, center=(0.827, -0.520, 1.024), dims=(0.18, 0.010, 0.12),
        rot_euler=(math.radians(22.0), 0.0, math.radians(-12.0)),
        bevel_width=0.001, bevel_segments=1, mat_idx=mats["hmi_screen"],
    )
    geo.add_catenary_hose(
        bm_base, (0.81, -0.48, 0.94), (0.76, -0.46, 0.44),
        sag=0.08, radius=0.007, segs_length=segs_hose, segs_radial=8,
        add_fittings=True, mat_hose_idx=mats["rubber_hose"], mat_fitting_idx=mats["steel_304l"],
    )

    geo.finish_bmesh_to_object(
        "MCH_18_Chassis_Assembly",
        bm_base,
        mat_list,
        coll,
        parent=root,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )

    # ------------------------------------------------------------------
    # 2. 4 RUEDAS GIRATORIAS RIGGEADAS (`CTRL_Casters_Swivel`)
    # ------------------------------------------------------------------
    ctrl_casters = geo.create_ctrl_empty(
        "CTRL_Casters_Swivel", location=(0.0, 0.0, 0.14), coll=coll, parent=root, size=0.28
    )
    caster_specs = [
        ("CTRL_Caster_FL", (-0.76, -0.43, 0.0), True),
        ("CTRL_Caster_FR", (0.76, -0.43, 0.0), False),
        ("CTRL_Caster_RL", (-0.76, 0.43, 0.0), False),
        ("CTRL_Caster_RR", (0.76, 0.43, 0.0), True),
    ]
    for cname, cloc, has_brk in caster_specs:
        c_emp = geo.create_ctrl_empty(
            cname, location=cloc, coll=coll, parent=ctrl_casters, display_type="PLAIN_AXES", size=0.14
        )
        lim = c_emp.constraints.new(type="LIMIT_ROTATION")
        lim.use_limit_z = True
        lim.min_z = math.radians(-180.0)
        lim.max_z = math.radians(180.0)
        lim.owner_space = "LOCAL"

        bm_c = bmesh.new()
        _build_caster_bmesh(bm_c, mats, segs=max(12, segs_cyl), has_brake=has_brk)
        geo.finish_bmesh_to_object(
            f"MCH_18_{cname}_Mesh",
            bm_c,
            mat_list,
            coll,
            parent=c_emp,
            location=(0.0, 0.0, -0.14),
            bevel_width=0.0,
            sharp_angle_deg=35.0,
            uv_mode="BOX",
            uv_scale=UV_SCALE,
        )

    # ------------------------------------------------------------------
    # 3. CAJÓN DESLIZANTE CON PINES TPS (`CTRL_PinDrawer_SlideX`)
    #    Parented under static socket `MCH_18_PinDrawer_Socket` at (0.68, 0.0, 0.367)
    #    so `CTRL_PinDrawer_SlideX` rests at (0,0,0) with local travel [0.0, 0.52].
    # ------------------------------------------------------------------
    drawer_socket = geo.create_ctrl_empty(
        "MCH_18_PinDrawer_Socket",
        location=(0.68, 0.0, 0.367),
        coll=coll,
        parent=root,
        display_type="PLAIN_AXES",
        size=0.14,
    )
    ctrl_drawer = geo.create_ctrl_empty(
        "CTRL_PinDrawer_SlideX",
        location=(0.0, 0.0, 0.0),
        coll=coll,
        parent=drawer_socket,
        size=0.22,
    )
    lim_drw = ctrl_drawer.constraints.new(type="LIMIT_LOCATION")
    lim_drw.use_min_x = True
    lim_drw.use_max_x = True
    lim_drw.min_x = 0.0
    lim_drw.max_x = 0.52
    lim_drw.owner_space = "LOCAL"

    bm_drw = bmesh.new()
    # Frente de cajón en X_local = +0.18 (X_world = +0.86, despeja bahía X=0.84)
    geo.add_beveled_box(
        bm_drw, center=(0.18, 0.0, 0.0), dims=(0.036, 0.78, 0.162),
        bevel_width=0.004, bevel_segments=bevel_seg, mat_idx=mats["caution_yellow"],
    )
    # Cuerpo interior y guías telescópicas 304L
    geo.add_beveled_box(
        bm_drw, center=(-0.22, 0.0, -0.01), dims=(0.76, 0.72, 0.135),
        bevel_width=0.003, bevel_segments=1, mat_idx=mats["spacex_slate"],
    )
    for sy in (-0.375, 0.375):
        geo.add_beveled_box(
            bm_drw, center=(-0.18, sy, 0.0), dims=(0.72, 0.018, 0.038),
            bevel_width=0.002, bevel_segments=1, mat_idx=mats["steel_304l"],
        )
    # Tirador T inoxidable + cerradura cilíndrica + placa ID
    geo.add_cylinder_between(
        bm_drw, (0.20, -0.14, 0.02), (0.235, -0.14, 0.02),
        r0=0.008, segs=10, mat_idx=mats["steel_304l"],
    )
    geo.add_cylinder_between(
        bm_drw, (0.20, 0.14, 0.02), (0.235, 0.14, 0.02),
        r0=0.008, segs=10, mat_idx=mats["steel_304l"],
    )
    geo.add_cylinder_between(
        bm_drw, (0.235, -0.15, 0.02), (0.235, 0.15, 0.02),
        r0=0.011, segs=12, bevel_caps=0.002, mat_idx=mats["steel_304l"],
    )
    geo.add_cylinder_between(
        bm_drw, (0.195, 0.26, 0.045), (0.212, 0.26, 0.045),
        r0=0.012, segs=12, mat_idx=mats["steel_304l"],
    )
    # Inserto de espuma ESD con 16 pines TPS inoxidables (visibles al abrir el cajón)
    geo.add_beveled_box(
        bm_drw, center=(-0.15, 0.0, 0.035), dims=(0.56, 0.64, 0.03),
        bevel_width=0.003, bevel_segments=1, mat_idx=mats["foam_dark"],
    )
    for ix in range(4):
        for iy in range(4):
            px = -0.35 + ix * 0.12
            py = -0.21 + iy * 0.14
            geo.add_cylinder_between(
                bm_drw, (px, py, 0.045), (px, py, 0.082),
                r0=0.006, segs=8, mat_idx=mats["steel_304l"],
            )
            geo.add_cylinder_between(
                bm_drw, (px, py, 0.045), (px, py, 0.055),
                r0=0.014, segs=8, mat_idx=mats["copper"],
            )

    geo.finish_bmesh_to_object(
        "MCH_18_PinDrawer_Assembly",
        bm_drw,
        mat_list,
        coll,
        parent=ctrl_drawer,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )

    # ------------------------------------------------------------------
    # 4. ESTRUCTURA EN A INCLINADA (14°), ESPUMA ESD, 34 LOSETAS HEX Y ARCO QR
    #    (`CTRL_TrayTilt` en Z=0.62 sobre eje trunnion; cima del arco en Z=1.747 m)
    # ------------------------------------------------------------------
    z_pivot = 0.62
    ctrl_tilt = geo.create_ctrl_empty(
        "CTRL_TrayTilt", location=(0.0, 0.0, z_pivot), coll=coll, parent=root, size=0.30
    )
    lim_t = ctrl_tilt.constraints.new(type="LIMIT_ROTATION")
    lim_t.use_limit_x = True
    lim_t.min_x = math.radians(-6.0)
    lim_t.max_x = math.radians(12.0)
    lim_t.owner_space = "LOCAL"

    bm_rack = bmesh.new()
    # Coordenadas locales relativas a z_pivot = 0.62 (recortado por encima de la cubierta y carcasa cajón)
    z_rack_bot = -0.02  # Z_world = 0.60 (despeja horquillas y cubierta en -6..+12 deg)
    z_rack_top = 1.01   # Z_world = 1.63
    y_bot = 0.365
    y_top = 0.115
    lean_vec = Vector((0.0, -(y_bot - y_top), z_rack_top - z_rack_bot)).normalized()

    # 4 pares de montantes inclinados RHS 40x40 en amarillo precaución
    post_xs = (-0.74, -0.26, 0.26, 0.74)
    for side_sgn in (-1.0, 1.0):
        for px in post_xs:
            p0 = (px, side_sgn * y_bot, z_rack_bot)
            p1 = (px, side_sgn * y_top, z_rack_top)
            geo.add_structural_beam(
                bm_rack, p0, p1,
                profile="RHS", height=0.040, width=0.040, web_t=0.004,
                bevel_width=0.002, mat_idx=mats["caution_yellow"],
            )
            if abs(px) > 0.50:
                # Muñón de pivote trunnion del bastidor hacia la horquilla (holgura 2 mm con ±0.422)
                geo.add_cylinder_between(
                    bm_rack, (px, side_sgn * y_bot, 0.0), (px, side_sgn * 0.420, 0.0),
                    r0=0.015, segs=12, bevel_caps=0.002, mat_idx=mats["steel_304l"],
                )
    # Largueros y travesaños inferiores de la cuna basculante en Z_local = z_rack_bot
    for side_sgn in (-1.0, 1.0):
        geo.add_structural_beam(
            bm_rack, (-0.76, side_sgn * y_bot, z_rack_bot), (0.76, side_sgn * y_bot, z_rack_bot),
            profile="RHS", height=0.040, width=0.040, web_t=0.004,
            bevel_width=0.002, mat_idx=mats["spacex_slate"],
        )
    for px in (-0.74, 0.74):
        geo.add_structural_beam(
            bm_rack, (px, -y_bot + 0.02, z_rack_bot), (px, y_bot - 0.02, z_rack_bot),
            profile="RHS", height=0.038, width=0.038, web_t=0.004,
            bevel_width=0.001, mat_idx=mats["spacex_slate"],
        )

    # Viga espina superior y travesaños horizontales + arco indicador QR (hasta Z_world = 1.747)
    geo.add_structural_beam(
        bm_rack, (-0.78, 0.0, z_rack_top + 0.015), (0.78, 0.0, z_rack_top + 0.015),
        profile="RHS", height=0.050, width=0.19, web_t=0.005,
        bevel_width=0.002, mat_idx=mats["caution_yellow"],
    )
    # Arco superior de cabecera con placa QR/Zona (cima en Z_local = 1.127 -> Z_world = 1.747 m)
    for sx in (-0.52, 0.52):
        geo.add_structural_beam(
            bm_rack, (sx, 0.0, z_rack_top + 0.02), (sx, 0.0, 1.112),
            profile="RHS", height=0.032, width=0.032, web_t=0.003,
            bevel_width=0.001, mat_idx=mats["spacex_slate"],
        )
    geo.add_beveled_box(
        bm_rack, center=(0.0, 0.0, 1.099), dims=(1.22, 0.042, 0.056),
        bevel_width=0.004, bevel_segments=bevel_seg, mat_idx=mats["spacex_slate"],
    )
    for side_sgn in (-1.0, 1.0):
        geo.add_beveled_box(
            bm_rack, center=(0.0, side_sgn * 0.022, 1.099), dims=(1.10, 0.008, 0.042),
            bevel_width=0.001, bevel_segments=1, mat_idx=mats["qr_plate"],
        )

    # 4 niveles de bandejas ranuradas en espuma ESD XLPE oscura por cada cara (Z >= 0.71 m, sobre clevis)
    tier_zs = (0.09, 0.31, 0.53, 0.75)
    col_xs = (-0.645, -0.430, -0.215, 0.0, 0.215, 0.430, 0.645)  # 7 columnas a paso 215 mm
    # Huecos intencionados para aspecto realista de kitting activo (34 losetas de 40/56 ranuras)
    skip_slots = {
        (-1, 0, 5), (-1, 1, 2), (-1, 2, 6), (-1, 3, 1), (-1, 3, 4),
        (1, 0, 1), (1, 1, 4), (1, 2, 0), (1, 3, 3), (1, 3, 6),
    }

    for side_sgn in (-1.0, 1.0):
        # Vector normal saliente de la cara del rack
        n_face = Vector((0.0, side_sgn * (z_rack_top - z_rack_bot), y_bot - y_top)).normalized()
        up_face = Vector((0.0, -side_sgn * (y_bot - y_top), z_rack_top - z_rack_bot)).normalized()
        tilt_ang = math.atan2(y_bot - y_top, z_rack_top - z_rack_bot)
        rot_x_rail = side_sgn * (-tilt_ang)

        for t_idx, tz in enumerate(tier_zs):
            frac = (tz - z_rack_bot) / (z_rack_top - z_rack_bot)
            ty = side_sgn * (y_bot * (1.0 - frac) + y_top * frac)
            # Larguero de acero de apoyo de la fila
            geo.add_structural_beam(
                bm_rack, (-0.79, ty - side_sgn * 0.01, tz), (0.79, ty - side_sgn * 0.01, tz),
                profile="C", height=0.032, width=0.032, web_t=0.004,
                bevel_width=0.001, mat_idx=mats["spacex_slate"],
            )
            # Carril inferior acanalado en espuma ESD oscura
            rail_c = Vector((0.0, ty, tz)) + n_face * 0.032
            geo.add_beveled_box(
                bm_rack,
                center=tuple(rail_c),
                dims=(1.54, 0.068, 0.032),
                rot_euler=(rot_x_rail, 0.0, 0.0),
                bevel_width=0.004, bevel_segments=1,
                mat_idx=mats["foam_dark"],
            )
            # Peines separadores de espuma ESD entre columnas (8 separadores por fila)
            for div_i in range(8):
                dx_pos = -0.7525 + div_i * 0.215
                div_c = Vector((dx_pos, ty, tz)) + n_face * 0.042 + up_face * 0.095
                geo.add_beveled_box(
                    bm_rack,
                    center=tuple(div_c),
                    dims=(0.022, 0.070, 0.165),
                    rot_euler=(rot_x_rail, 0.0, 0.0),
                    bevel_width=0.003, bevel_segments=1,
                    mat_idx=mats["foam_dark"],
                )

            # Losetas TPS hexagonales curvas (0.180 m entre caras planas, 0.055 m espesor)
            # Poblamos las 3 filas inferiores completas (menos algunos huecos) y parte de la superior
            for c_idx, cx in enumerate(col_xs):
                if t_idx == 3 and c_idx in (0, 2, 5):
                    continue
                if (int(side_sgn), t_idx, c_idx) in skip_slots:
                    continue
                tile_c = Vector((cx, ty, tz)) + n_face * 0.056 + up_face * 0.106
                _add_hex_tps_tile(
                    bm_rack,
                    center=tile_c,
                    normal=n_face,
                    up_hint=up_face,
                    flat_to_flat=0.180,
                    thickness=0.055,
                    mat_ceramic=mats["tps_ceramic"],
                    mat_core=mats["tps_core"],
                    mat_qr=mats["qr_plate"],
                    detailed=is_cinema or (c_idx % 2 == 0),
                )

    geo.finish_bmesh_to_object(
        "MCH_18_CantedRack_Assembly",
        bm_rack,
        mat_list,
        coll,
        parent=ctrl_tilt,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=UV_SCALE,
    )

    # Aterrizar en Z = 0.000 m manteniendo MCH_18_tps_tile_cart_rack_Root en (0, 0, 0)
    geo.ground_asset_to_z0(root)
    bpy.context.view_layer.update()
    bounds = geo.compute_hierarchy_bounds(root)
    print(f"[{ASSET_ID}] ({prof}) Bounds size={bounds['size']}, min_z={bounds['min'][2]:.4f}")

    blend_path = Path(config_paths.get_machinery_blend_path(ASSET_ID, FAMILY))
    glb_path = Path(config_paths.get_machinery_glb_path(ASSET_ID))
    spec_path = Path(config_paths.get_machinery_dossier_dir(ASSET_ID)) / "spec_3d.json"

    if prof == "CINEMA":
        blend_path.parent.mkdir(parents=True, exist_ok=True)
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
        rep = audit.audit_blend_against_spec(spec_path)
        print(f"[{ASSET_ID}] Audit CINEMA: status={rep['status']}, tris={rep['triangles_perfil_b']}, uv={rep['uv_pct']}%")
        if rep["status"] != "PASS":
            raise RuntimeError(f"Audit FAIL for {ASSET_ID}: {rep['errors']}")
        return blend_path, None

    # Exportar GLB Perfil A WebGL
    pbr.clamp_materials_for_webgl()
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
    print(f"[{ASSET_ID}] GLB: validar={v_res['status']}, verify_glb={g_res['status']}, tris={g_res['triangles']}")
    if v_res["status"] != "OK" or g_res["status"] != "PASS":
        raise RuntimeError(f"GLB check FAIL for {ASSET_ID}: {v_res} | {g_res['errors']}")
    return blend_path, glb_path


def main() -> int:
    argv = sys.argv[1:]
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--profile", choices=("CINEMA", "WEBGL", "BOTH"), default="BOTH")
    args = ap.parse_args(argv)

    if args.profile in ("CINEMA", "BOTH"):
        build_asset("CINEMA")
    if args.profile in ("WEBGL", "BOTH"):
        build_asset("WEBGL")
    return 0


if __name__ == "__main__":
    sys.exit(main())
