"""Builder paramétrico Cinema Hero & WebGL para MCH_35_liebherr_lr11000_hero.

Grúa sobre orugas Liebherr LR 11000 / LR 11350 de gran tonelaje (18.00 x 11.00 x 82.00 m)
con tren de rodaje de 13.10 m, lastre central de 90 t, superestructura giratoria, cabina
panorámica basculante, caballete A de 12.5 m, derrick de 34 m + VarioTray, pluma de
celosía S-system de 58.0 m, plumín abatible de 20.5 m, gancho doble Ramshorn de 600 t
y rig Armature `Rig_Liebherr_LR11350`.

Uso CLI:
  blender --background --factory-startup --python build_MCH_35_liebherr_lr11000_hero.py -- --profile BOTH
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

ASSET_ID = "MCH_35_liebherr_lr11000_hero"
FAMILY = "W7"
ARMATURE_NAME = "Rig_Liebherr_LR11350"

# Coordenadas cinemáticas de referencia (+X adelante, +Y izquierda, +Z arriba)
BOOM_FOOT = Vector((1.60, 0.0, 3.55))
BOOM_LEN = 58.0
BOOM_ELEV_RAD = math.radians(87.7)
BOOM_TIP = Vector((
    BOOM_FOOT.x + BOOM_LEN * math.cos(BOOM_ELEV_RAD),
    0.0,
    BOOM_FOOT.z + BOOM_LEN * math.sin(BOOM_ELEV_RAD),
))

JIB_LEN = 20.5
JIB_ELEV_RAD = math.radians(79.7)
JIB_TIP = Vector((
    BOOM_TIP.x + JIB_LEN * math.cos(JIB_ELEV_RAD),
    0.0,
    BOOM_TIP.z + JIB_LEN * math.sin(JIB_ELEV_RAD),
))

DERRICK_FOOT = Vector((-1.60, 0.0, 4.20))
DERRICK_TIP = Vector((-9.00, 0.0, 37.38))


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
    return ap.parse_args(list(argv))


def _tier_params(detail: str) -> Dict[str, int]:
    if detail == "WEBGL":
        return {
            "cyl": 10,
            "tube": 6,
            "bevel": 1,
            "sprocket_teeth": 14,
            "gear_teeth": 28,
            "track_pads": 14,
            "rollers": 7,
            "bolts": 0,
            "hose_len": 10,
            "hose_rad": 6,
            "louver_cnt": 5,
            "wire_wraps": 8,
        }
    return {
        "cyl": 16,
        "tube": 8,
        "bevel": 2,
        "sprocket_teeth": 20,
        "gear_teeth": 44,
        "track_pads": 20,
        "rollers": 11,
        "bolts": 1,
        "hose_len": 16,
        "hose_rad": 10,
        "louver_cnt": 9,
        "wire_wraps": 14,
    }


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


def _build_material_slots(profile: str) -> Tuple[List[bpy.types.Material], Dict[str, int]]:
    lib = pbr.build_machinery_materials(profile=profile)
    ordered_keys = [
        "liebherr_yellow",   # 0
        "liebherr_white",    # 1
        "spacex_white",      # 2
        "spacex_slate",      # 3
        "structural_steel",  # 4
        "cast_iron",         # 5
        "galvanized",        # 6
        "chrome_rod",        # 7
        "wire_rope",         # 8
        "brass",             # 9
        "rubber_hose",       # 10
        "cab_glass",         # 11
        "hazard_stripes",    # 12
        "safety_sign",       # 13
        "wll_plate",         # 14
        "hmi_screen",        # 15
        "led_amber",         # 16
        "led_red",           # 17
    ]
    mats = [lib[k] for k in ordered_keys]
    idx_map = {k: i for i, k in enumerate(ordered_keys)}
    return mats, idx_map


def _add_prism_solid(
    bm: bmesh.types.BMesh,
    p0: Vector,
    p1: Vector,
    r_pts0: Sequence[Tuple[float, float]],
    r_pts1: Sequence[Tuple[float, float]],
    mat_idx: int = 0,
) -> List[bmesh.types.BMFace]:
    """Crea un prisma cerrado entre sección 2D en p0 y sección 2D en p1 (en plano Y-Z local)."""
    vec = p1 - p0
    if vec.length < 1e-5:
        return []
    u, v, _ = geo._ortho_basis(vec)
    # Alinear u con +Y global si vec está en X-Z
    if abs(vec.y) < 1e-4:
        u = Vector((0.0, 1.0, 0.0))
        v = vec.normalized().cross(u).normalized()
    ring0 = [bm.verts.new(p0 + u * y + v * z) for y, z in r_pts0]
    ring1 = [bm.verts.new(p1 + u * y + v * z) for y, z in r_pts1]
    n = len(ring0)
    faces: List[bmesh.types.BMFace] = [
        bm.faces.new(list(reversed(ring0))),
        bm.faces.new(ring1),
    ]
    for i in range(n):
        ni = (i + 1) % n
        faces.append(bm.faces.new((ring0[i], ring0[ni], ring1[ni], ring1[i])))
    geo._recalc_part_normals(bm, faces)
    return geo._set_faces_mat(faces, mat_idx)


def _add_lattice_bay(
    bm: bmesh.types.BMesh,
    p0: Vector,
    p1: Vector,
    w0: float,
    h0: float,
    w1: float,
    h1: float,
    n_sub: int,
    chord_r: float,
    brace_r: float,
    tube_segs: int,
    mat_chord: int,
    mat_brace: int,
    mat_flange: int,
    add_flanges: bool = True,
) -> None:
    """Construye un tramo de celosía de 4 cordones con diagonales Warren y bridas."""
    axis = p1 - p0
    length = axis.length
    if length < 1e-4:
        return
    u_lat = Vector((0.0, 1.0, 0.0))
    w_dir = axis.normalized()
    v_up = u_lat.cross(w_dir).normalized()

    def _corners(t: float) -> List[Vector]:
        c = p0.lerp(p1, t)
        hw = 0.5 * (w0 + (w1 - w0) * t)
        hh = 0.5 * (h0 + (h1 - h0) * t)
        return [
            c - u_lat * hw - v_up * hh,  # 0: -Y -Z
            c + u_lat * hw - v_up * hh,  # 1: +Y -Z
            c + u_lat * hw + v_up * hh,  # 2: +Y +Z
            c - u_lat * hw + v_up * hh,  # 3: -Y +Z
        ]

    c_start = _corners(0.0)
    c_end = _corners(1.0)
    # 4 cordones principales
    for k in range(4):
        geo.add_cylinder_between(
            bm, c_start[k], c_end[k], r0=chord_r, segs=tube_segs,
            bevel_caps=chord_r * 0.1, mat_idx=mat_chord,
        )

    # Marcos transversales y diagonales Warren en las 4 caras
    for s in range(n_sub):
        t0 = s / n_sub
        t1 = (s + 1) / n_sub
        a = _corners(t0)
        b = _corners(t1)
        # Anillo transversal en t0
        for k in range(4):
            nk = (k + 1) % 4
            geo.add_cylinder_between(
                bm, a[k], a[nk], r0=brace_r * 0.9, segs=max(6, tube_segs - 2),
                mat_idx=mat_brace,
            )
            # Diagonal alternada en cara k
            if (s + k) % 2 == 0:
                geo.add_cylinder_between(
                    bm, a[k], b[nk], r0=brace_r, segs=max(6, tube_segs - 2),
                    mat_idx=mat_brace,
                )
            else:
                geo.add_cylinder_between(
                    bm, a[nk], b[k], r0=brace_r, segs=max(6, tube_segs - 2),
                    mat_idx=mat_brace,
                )
    # Anillo final
    for k in range(4):
        nk = (k + 1) % 4
        geo.add_cylinder_between(
            bm, c_end[k], c_end[nk], r0=brace_r * 0.9, segs=max(6, tube_segs - 2),
            mat_idx=mat_brace,
        )
        if add_flanges:
            for c_pt in (c_start[k], c_end[k]):
                geo.add_cylinder_between(
                    bm,
                    c_pt - w_dir * 0.04,
                    c_pt + w_dir * 0.04,
                    r0=chord_r * 1.48,
                    segs=8,
                    bevel_caps=0.008,
                    mat_idx=mat_flange,
                )


def _build_undercarriage_tracks(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    tp = _tier_params(detail)
    bm = bmesh.new()

    # 1. Trenes de orugas izquierdo (+Y) y derecho (-Y): 13.10 m L x 2.00 m zapata, out-to-out 11.00 m
    track_len = 13.10
    pad_w = 2.00
    pad_t = 0.16
    side_y_centers = (-4.50, 4.50)
    x_axle = 5.45  # +/-5.45 m entre centros de rueda motriz/tensora; +/-6.55 m con radio 1.10 m

    for sy in side_y_centers:
        # Viga lateral trapezoidal principal
        geo.add_beveled_box(
            bm,
            center=(0.0, sy, 1.12),
            dims=(10.90, 1.18, 1.24),
            bevel_width=0.04,
            bevel_segments=tp["bevel"],
            mat_idx=m["structural_steel"],
        )
        # Cabeceras inclinadas hacia ruedas extremas
        for sx in (-1.0, 1.0):
            geo.add_beveled_box(
                bm,
                center=(sx * 5.20, sy, 1.12),
                dims=(1.25, 0.96, 0.88),
                bevel_width=0.03,
                bevel_segments=tp["bevel"],
                mat_idx=m["structural_steel"],
            )
            # Pasadores de tensado / reductor planetario exterior
            geo.add_cylinder_between(
                bm,
                (sx * x_axle, sy - 0.82, 1.125),
                (sx * x_axle, sy + 0.82, 1.125),
                r0=0.48,
                segs=tp["cyl"],
                bevel_caps=0.03,
                mat_idx=m["cast_iron"],
            )
            # Rueda dentada trasera / tensora delantera
            geo.add_gear_or_sprocket(
                bm,
                center=(sx * x_axle, sy, 1.125),
                axis=(0.0, 1.0, 0.0),
                pitch_radius=0.88,
                teeth=tp["sprocket_teeth"],
                thickness=0.52,
                bore_radius=0.22,
                hub_radius=0.45,
                is_sprocket=(sx < 0.0),
                mat_idx=m["cast_iron"],
            )

        # Rodillos inferiores (apoyo) y superiores (retorno)
        n_bot = tp["rollers"]
        for i in range(n_bot):
            rx = -4.30 + (8.60 * i) / max(1, n_bot - 1)
            geo.add_cylinder_between(
                bm,
                (rx, sy - 0.72, 0.42),
                (rx, sy + 0.72, 0.42),
                r0=0.26,
                segs=tp["cyl"],
                bevel_caps=0.02,
                mat_idx=m["cast_iron"],
            )
        for rx in (-3.20, 0.0, 3.20):
            geo.add_cylinder_between(
                bm,
                (rx, sy - 0.65, 1.88),
                (rx, sy + 0.65, 1.88),
                r0=0.18,
                segs=tp["cyl"],
                bevel_caps=0.015,
                mat_idx=m["cast_iron"],
            )

        # Zapatas inferiores (min_z = 0.000 m) y superiores (max_z = 2.250 m)
        n_pads = tp["track_pads"]
        pad_pitch = 10.90 / n_pads
        for i in range(n_pads):
            px = -5.45 + (i + 0.5) * pad_pitch
            # Zapata inferior: centro en Z=0.08 -> cara inferior en Z=0.000
            geo.add_beveled_box(
                bm,
                center=(px, sy, 0.08),
                dims=(pad_pitch * 0.88, pad_w, pad_t),
                bevel_width=0.015,
                bevel_segments=1,
                mat_idx=m["cast_iron"],
            )
            # Zapata superior: centro en Z=2.17 -> cara superior en Z=2.250
            geo.add_beveled_box(
                bm,
                center=(px, sy, 2.17),
                dims=(pad_pitch * 0.88, pad_w, pad_t),
                bevel_width=0.015,
                bevel_segments=1,
                mat_idx=m["cast_iron"],
            )

        # Zapatas envolventes en los arcos extremos (X_min = -6.55, X_max = +6.55)
        arc_steps = 8 if detail == "CINEMA" else 6
        for sx in (-1.0, 1.0):
            for k in range(1, arc_steps):
                ang = -0.5 * math.pi + math.pi * (k / arc_steps)
                if sx < 0.0:
                    ang = math.pi - ang
                r_track = 1.02
                cx = sx * x_axle + math.cos(ang) * r_track
                cz = 1.125 + math.sin(ang) * r_track
                # Normal radial = (cos(ang), 0, sin(ang)); alinear eje local Z de la zapata con la radial
                pitch_ang = 0.5 * math.pi - ang
                geo.add_beveled_box(
                    bm,
                    center=(cx, sy, cz),
                    dims=(pad_pitch * 0.72, pad_w, pad_t * 0.92),
                    rot_euler=(0.0, pitch_ang, 0.0),
                    bevel_width=0.015,
                    bevel_segments=1,
                    mat_idx=m["cast_iron"],
                )

        # Escalones laterales y placa identificativa en bastidor
        for sx in (-1.0, 1.0):
            geo.add_beveled_box(
                bm,
                center=(sx * 2.8, sy + (1.0 if sy > 0 else -1.0) * 0.72, 1.05),
                dims=(0.65, 0.24, 0.05),
                bevel_width=0.008,
                bevel_segments=1,
                mat_idx=m["galvanized"],
            )

    # 2. Vigas transversales Carbody en X y pedestal central
    for sx in (-1.0, 1.0):
        geo.add_beveled_box(
            bm,
            center=(sx * 1.95, 0.0, 1.42),
            dims=(1.45, 7.60, 1.05),
            bevel_width=0.03,
            bevel_segments=tp["bevel"],
            mat_idx=m["structural_steel"],
        )
    # Tambor central del carbody
    geo.add_cylinder_between(
        bm,
        (0.0, 0.0, 0.85),
        (0.0, 0.0, 2.25),
        r0=2.25,
        segs=max(20, tp["cyl"] + 6),
        bevel_caps=0.04,
        mat_idx=m["structural_steel"],
    )
    # Corona de giro dentada Ø 3.80 m (Z = 2.25..2.75 m)
    geo.add_gear_or_sprocket(
        bm,
        center=(0.0, 0.0, 2.50),
        axis=(0.0, 0.0, 1.0),
        pitch_radius=1.90,
        teeth=tp["gear_teeth"],
        thickness=0.46,
        bore_radius=1.05,
        hub_radius=1.40,
        is_sprocket=False,
        mat_idx=m["cast_iron"],
    )

    # 3. Pilas de lastre central 90 t entre orugas (delante y detrás del pedestal)
    for sx in (-1.0, 1.0):
        for stack_idx in range(3):
            z_slab = 1.05 + stack_idx * 0.52
            geo.add_beveled_box(
                bm,
                center=(sx * 3.55, 0.0, z_slab),
                dims=(1.25, 4.40, 0.46),
                bevel_width=0.025,
                bevel_segments=tp["bevel"],
                mat_idx=m["spacex_slate"] if stack_idx % 2 == 0 else m["cast_iron"],
            )
        # Orejetas de izado y placa WLL
        for sy_lug in (-1.6, 1.6):
            geo.add_beveled_box(
                bm,
                center=(sx * 3.55, sy_lug, 2.38),
                dims=(0.24, 0.08, 0.22),
                bevel_width=0.01,
                bevel_segments=1,
                mat_idx=m["galvanized"],
            )
        geo.add_beveled_box(
            bm,
            center=(sx * 4.20, 0.0, 1.65),
            dims=(0.04, 0.72, 0.36),
            bevel_width=0.005,
            bevel_segments=1,
            mat_idx=m["wll_plate"],
        )

    # Cilindros de bloqueo rápido carbody-oruga
    for sx in (-1.0, 1.0):
        for sy_p in (-3.45, 3.45):
            geo.add_hydraulic_cylinder(
                bm,
                (sx * 1.95, sy_p * 0.75, 1.55),
                (sx * 1.95, sy_p, 1.55),
                bore_radius=0.14,
                rod_radius=0.08,
                segs=tp["cyl"],
                add_ports=(detail == "CINEMA"),
                add_clevis=True,
                mat_barrel_idx=m["structural_steel"],
                mat_rod_idx=m["chrome_rod"],
                mat_collar_idx=m["cast_iron"],
                mat_brass_idx=m["brass"],
            )

    obj = geo.finish_bmesh_to_object(
        "MCH_35_Undercarriage_Tracks",
        bm,
        mats,
        coll,
        parent=arm_obj,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.35,
    )
    _bind_mesh_to_bone(obj, arm_obj, "Root")
    return obj


def _build_slewing_house_cab(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    tp = _tier_params(detail)
    bm = bmesh.new()

    # 1. Plataforma giratoria principal y casa de máquinas (X = -7.20..+3.30, Z = 2.75..5.55)
    geo.add_beveled_box(
        bm,
        center=(-1.95, 0.0, 3.12),
        dims=(10.50, 3.50, 0.74),
        bevel_width=0.035,
        bevel_segments=tp["bevel"],
        mat_idx=m["structural_steel"],
    )
    # Compartimento principal motor/hidráulica (amarillo Liebherr + franja blanca superior)
    geo.add_beveled_box(
        bm,
        center=(-2.35, 0.0, 4.42),
        dims=(8.40, 3.28, 1.88),
        bevel_width=0.05,
        bevel_segments=tp["bevel"],
        mat_idx=m["liebherr_yellow"],
    )
    geo.add_beveled_box(
        bm,
        center=(-2.35, 0.0, 5.42),
        dims=(8.20, 3.18, 0.26),
        bevel_width=0.03,
        bevel_segments=tp["bevel"],
        mat_idx=m["liebherr_white"],
    )

    # Rejillas de ventilación laterales + tapas de acceso
    for sy_side in (-1.0, 1.0):
        for bx in (-4.4, -2.5, -0.6):
            geo.add_beveled_box(
                bm,
                center=(bx, sy_side * 1.65, 4.45),
                dims=(1.45, 0.06, 1.15),
                bevel_width=0.01,
                bevel_segments=1,
                mat_idx=m["spacex_slate"],
            )
            for k in range(tp["louver_cnt"]):
                lz = 3.98 + (0.94 * k) / max(1, tp["louver_cnt"] - 1)
                geo.add_beveled_box(
                    bm,
                    center=(bx, sy_side * 1.68, lz),
                    dims=(1.32, 0.04, 0.035),
                    rot_euler=(sy_side * 0.35, 0.0, 0.0),
                    bevel_width=0.004,
                    bevel_segments=1,
                    mat_idx=m["cast_iron"],
                )

    # Escapes gemelos con protector térmico perforado y baliza ámbar
    for sy_ex in (-0.85, 0.85):
        geo.add_cylinder_between(
            bm,
            (-4.2, sy_ex, 5.52),
            (-4.2, sy_ex, 6.45),
            r0=0.14,
            segs=tp["cyl"],
            bevel_caps=0.015,
            mat_idx=m["cast_iron"],
        )
        geo.add_cylinder_between(
            bm,
            (-4.2, sy_ex, 5.65),
            (-4.2, sy_ex, 6.28),
            r0=0.19,
            segs=tp["cyl"],
            bevel_caps=0.01,
            mat_idx=m["galvanized"],
        )
    geo.add_cylinder_between(
        bm,
        (-1.2, 1.15, 5.55),
        (-1.2, 1.15, 5.82),
        r0=0.11,
        segs=tp["cyl"],
        bevel_caps=0.015,
        mat_idx=m["led_amber"],
    )

    # Doble tambor de cabrestante delantero ranurado (Z = 3.70..4.55)
    for wx in (-0.25, 1.15):
        geo.add_cylinder_between(
            bm,
            (wx, -1.10, 4.05),
            (wx, 1.10, 4.05),
            r0=0.52,
            segs=tp["cyl"],
            bevel_caps=0.02,
            mat_idx=m["cast_iron"],
        )
        for wy in (-1.12, 1.12):
            geo.add_cylinder_between(
                bm,
                (wx, wy - 0.06, 4.05),
                (wx, wy + 0.06, 4.05),
                r0=0.72,
                segs=tp["cyl"],
                bevel_caps=0.02,
                mat_idx=m["structural_steel"],
            )
        # Espiras de cable enrollado
        for w_i in range(tp["wire_wraps"]):
            wy = -0.92 + (1.84 * w_i) / max(1, tp["wire_wraps"] - 1)
            geo.add_cylinder_between(
                bm,
                (wx, wy - 0.03, 4.05),
                (wx, wy + 0.03, 4.05),
                r0=0.56,
                segs=tp["cyl"],
                mat_idx=m["wire_rope"],
            )

    # Mangueras hidráulicas en catenaria desde bloque distribuidor hasta pie de pluma
    for sy_h in (-0.55, 0.55):
        geo.add_catenary_hose(
            bm,
            (0.45, sy_h, 3.65),
            (1.60, sy_h, 3.55),
            sag=0.18,
            radius=0.035,
            segs_length=tp["hose_len"],
            segs_radial=tp["hose_rad"],
            add_fittings=True,
            mat_hose_idx=m["rubber_hose"],
            mat_fitting_idx=m["brass"],
        )

    # Pasarelas laterales + barandillas + escalera de acceso trasera
    for sy_cat in (-2.05, 2.05):
        geo.add_beveled_box(
            bm,
            center=(-2.35, sy_cat, 2.95),
            dims=(7.60, 0.62, 0.06),
            bevel_width=0.01,
            bevel_segments=1,
            mat_idx=m["galvanized"],
        )
        edge_y = sy_cat + (0.28 if sy_cat > 0 else -0.28)
        geo.add_guardrail(
            bm,
            [(-6.05, edge_y, 2.98), (1.35, edge_y, 2.98)],
            height=1.10,
            post_spacing=1.85,
            rail_radius=0.024,
            kickplate_height=0.12,
            mat_rail_idx=m["galvanized"],
            mat_kick_idx=m["liebherr_yellow"],
        )
    geo.add_caged_ladder(
        bm,
        p_bottom=(-5.65, 1.85, 2.35),
        height=3.20,
        facing=(0.0, 1.0, 0.0),
        width=0.46,
        cage_start_z=2.40,
        mat_rail_idx=m["galvanized"],
        mat_cage_idx=m["galvanized"],
    )

    # 2. Cabina panorámica del operador en lateral derecho (-Y), brazo hidráulico basculante
    # Brazo articulado de soporte
    geo.add_structural_beam(
        bm,
        (1.65, -1.55, 3.25),
        (2.55, -2.35, 3.45),
        profile="RHS",
        height=0.28,
        width=0.22,
        web_t=0.025,
        bevel_width=0.008,
        mat_idx=m["structural_steel"],
    )
    geo.add_hydraulic_cylinder(
        bm,
        (1.85, -1.65, 2.95),
        (2.60, -2.30, 3.38),
        bore_radius=0.075,
        rod_radius=0.045,
        segs=tp["cyl"],
        add_ports=(detail == "CINEMA"),
        mat_barrel_idx=m["structural_steel"],
        mat_rod_idx=m["chrome_rod"],
        mat_collar_idx=m["cast_iron"],
        mat_brass_idx=m["brass"],
    )
    # Cuerpo de cabina (2.60 x 1.30 x 2.10 m en (+2.80, -2.45, 4.20))
    geo.add_beveled_box(
        bm,
        center=(2.80, -2.45, 4.20),
        dims=(2.60, 1.30, 2.10),
        bevel_width=0.06,
        bevel_segments=tp["bevel"],
        mat_idx=m["spacex_white"],
    )
    # Visor frontal inclinado, cristales laterales y ventana inferior de suelo
    geo.add_beveled_box(
        bm,
        center=(4.05, -2.45, 4.28),
        dims=(0.14, 1.12, 1.58),
        bevel_width=0.015,
        bevel_segments=1,
        mat_idx=m["cab_glass"],
    )
    geo.add_beveled_box(
        bm,
        center=(2.95, -3.09, 4.35),
        dims=(1.75, 0.08, 1.35),
        bevel_width=0.01,
        bevel_segments=1,
        mat_idx=m["cab_glass"],
    )
    # Limpiaparabrisas, barra de focos LED exterior en techo y consola LMI con HMI interior
    geo.add_cylinder_between(
        bm,
        (4.12, -2.85, 3.60),
        (4.12, -2.25, 4.65),
        r0=0.018,
        segs=6,
        mat_idx=m["cast_iron"],
    )
    # Barra de focos LED exteriores sobre el techo frontal de cabina (sin HMI exterior)
    geo.add_beveled_box(
        bm,
        center=(3.96, -2.45, 5.29),
        dims=(0.18, 0.68, 0.10),
        bevel_width=0.015,
        bevel_segments=1,
        mat_idx=m["spacex_slate"],
    )
    for sy_fl in (-2.67, -2.23):
        geo.add_beveled_box(
            bm,
            center=(3.96, sy_fl, 5.23),
            dims=(0.10, 0.06, 0.06),
            bevel_width=0.005,
            bevel_segments=1,
            mat_idx=m["structural_steel"],
        )
        geo.add_beveled_box(
            bm,
            center=(4.05, sy_fl, 5.29),
            dims=(0.04, 0.22, 0.07),
            bevel_width=0.006,
            bevel_segments=1,
            mat_idx=m["led_amber"],
        )
    # Consola LMI y pantalla HMI montadas en el interior de la cabina
    geo.add_beveled_box(
        bm,
        center=(3.64, -2.22, 3.78),
        dims=(0.24, 0.30, 0.56),
        bevel_width=0.015,
        bevel_segments=1,
        mat_idx=m["spacex_slate"],
    )
    geo.add_beveled_box(
        bm,
        center=(3.60, -2.22, 4.14),
        dims=(0.07, 0.38, 0.26),
        rot_euler=(0.0, -0.35, 0.0),
        bevel_width=0.01,
        bevel_segments=1,
        mat_idx=m["cast_iron"],
    )
    geo.add_beveled_box(
        bm,
        center=(3.575, -2.22, 4.148),
        dims=(0.03, 0.34, 0.22),
        rot_euler=(0.0, -0.35, 0.0),
        bevel_width=0.004,
        bevel_segments=1,
        mat_idx=m["hmi_screen"],
    )
    # Balcón con rejilla y barandilla delante de la cabina
    geo.add_beveled_box(
        bm,
        center=(2.80, -3.32, 3.18),
        dims=(2.40, 0.52, 0.06),
        bevel_width=0.01,
        bevel_segments=1,
        mat_idx=m["galvanized"],
    )
    geo.add_guardrail(
        bm,
        [(1.65, -3.55, 3.21), (3.95, -3.55, 3.21), (3.95, -3.10, 3.21)],
        height=1.02,
        post_spacing=1.20,
        rail_radius=0.020,
        kickplate_height=0.10,
        mat_rail_idx=m["galvanized"],
        mat_kick_idx=m["liebherr_yellow"],
    )

    # 3. Contrapeso superior 250 t (2 torres simétricas de losas de 10 t en X = -7.80..-5.80)
    geo.add_beveled_box(
        bm,
        center=(-6.80, 0.0, 2.95),
        dims=(2.00, 6.20, 0.40),
        bevel_width=0.03,
        bevel_segments=tp["bevel"],
        mat_idx=m["structural_steel"],
    )
    for sy_cw in (-2.05, 2.05):
        for slab in range(5):
            sz = 3.42 + slab * 0.56
            geo.add_beveled_box(
                bm,
                center=(-6.80, sy_cw, sz),
                dims=(1.96, 2.04, 0.50),
                bevel_width=0.03,
                bevel_segments=tp["bevel"],
                mat_idx=m["cast_iron"] if slab % 2 == 0 else m["spacex_slate"],
            )
        # Franja diagonal de peligro en caras traseras/exteriores
        geo.add_beveled_box(
            bm,
            center=(-7.79, sy_cw, 4.45),
            dims=(0.04, 1.85, 0.45),
            bevel_width=0.006,
            bevel_segments=1,
            mat_idx=m["hazard_stripes"],
        )
        # Tirante de amarre y orejeta superior
        geo.add_cylinder_between(
            bm,
            (-6.80, sy_cw, 2.95),
            (-6.80, sy_cw, 6.25),
            r0=0.06,
            segs=8,
            mat_idx=m["galvanized"],
        )

    # 4. Caballete A (12.5 m de altura, hasta Z = 16.50 m, adelantado frente al mástil Derrick)
    a_crown_l = Vector((-2.20, 0.95, 16.50))
    a_crown_r = Vector((-2.20, -0.95, 16.50))
    for sgn, cr in ((1.0, a_crown_l), (-1.0, a_crown_r)):
        # Pata delantera
        geo.add_cylinder_between(
            bm, (-0.90, sgn * 1.45, 5.55), cr, r0=0.19, segs=tp["cyl"],
            bevel_caps=0.02, mat_idx=m["liebherr_yellow"],
        )
        # Pata trasera de arriostramiento
        geo.add_cylinder_between(
            bm, (-3.10, sgn * 1.35, 5.55), cr, r0=0.16, segs=tp["cyl"],
            bevel_caps=0.02, mat_idx=m["liebherr_yellow"],
        )
    # Traviesas del caballete A + eje de poleas superior
    for t_c in (0.35, 0.70, 1.0):
        pl = Vector((-0.90, 1.45, 5.55)).lerp(a_crown_l, t_c)
        pr = Vector((-0.90, -1.45, 5.55)).lerp(a_crown_r, t_c)
        geo.add_cylinder_between(
            bm, pl, pr, r0=0.14, segs=tp["cyl"], mat_idx=m["structural_steel"],
        )
    # Poleas de cabecera del caballete A
    for sy_sh in (-0.65, -0.25, 0.25, 0.65):
        geo.add_cylinder_between(
            bm,
            (-2.20, sy_sh - 0.08, 16.50),
            (-2.20, sy_sh + 0.08, 16.50),
            r0=0.52,
            segs=tp["cyl"],
            bevel_caps=0.02,
            mat_idx=m["cast_iron"],
        )
    # Tirantes desde corona caballete A hasta cabeza de pluma (estabilización nominal)
    for sgn in (-1.0, 1.0):
        geo.add_cylinder_between(
            bm,
            (-2.20, sgn * 0.75, 16.50),
            (BOOM_TIP.x - 0.40, sgn * 0.85, BOOM_TIP.z - 0.40),
            r0=0.045,
            segs=tp["tube"],
            mat_idx=m["wire_rope"],
        )

    # Soportes en techo de casa de máquinas para cilindros de tope anti-vuelco (Z >= 5.55 m),
    # horquillas inferiores V-Frame y orejetas de pie de pluma / derrick
    for sgn in (-1.0, 1.0):
        geo.add_beveled_box(
            bm,
            center=(0.40, sgn * 1.44, 5.72),
            dims=(0.44, 0.22, 0.36),
            bevel_width=0.02,
            bevel_segments=1,
            mat_idx=m["structural_steel"],
        )
        geo.add_cylinder_between(
            bm,
            (0.40, sgn * 1.30, 5.82),
            (0.40, sgn * 1.58, 5.82),
            r0=0.065,
            segs=tp["cyl"],
            bevel_caps=0.01,
            mat_idx=m["galvanized"],
        )
        geo.add_beveled_box(
            bm,
            center=(-6.00, sgn * 1.55, 2.66),
            dims=(0.36, 0.20, 0.20),
            bevel_width=0.015,
            bevel_segments=1,
            mat_idx=m["structural_steel"],
        )
        geo.add_beveled_box(
            bm,
            center=(1.60, sgn * 1.15, 3.55),
            dims=(0.85, 0.22, 0.82),
            bevel_width=0.025,
            bevel_segments=1,
            mat_idx=m["structural_steel"],
        )
        geo.add_beveled_box(
            bm,
            center=(-1.60, sgn * 0.95, 4.20),
            dims=(0.75, 0.20, 0.72),
            bevel_width=0.02,
            bevel_segments=1,
            mat_idx=m["structural_steel"],
        )

    obj = geo.finish_bmesh_to_object(
        "MCH_35_Slewing_House_Cab",
        bm,
        mats,
        coll,
        parent=arm_obj,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.35,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_Crane_Slew")
    return obj


def _build_derrick_variotray(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    tp = _tier_params(detail)
    bm = bmesh.new()

    # 1. Mástil Derrick trasero de 34 m (2.20 x 1.90 m, 5 tramos modulares)
    d_p0 = DERRICK_FOOT
    d_p1 = DERRICK_TIP
    # Pie cónico 0..5m + 3 tramos rectos + cabeza cónica 29..34m
    pts_d = [d_p0.lerp(d_p1, t) for t in (0.0, 0.14, 0.42, 0.70, 0.88, 1.0)]
    dims_d = [(1.80, 1.20), (2.20, 1.90), (2.20, 1.90), (2.20, 1.90), (2.00, 1.70), (1.30, 1.00)]
    for i in range(len(pts_d) - 1):
        w0, h0 = dims_d[i]
        w1, h1 = dims_d[i + 1]
        _add_lattice_bay(
            bm,
            pts_d[i],
            pts_d[i + 1],
            w0, h0, w1, h1,
            n_sub=4 if detail == "CINEMA" else 3,
            chord_r=0.085,
            brace_r=0.042,
            tube_segs=tp["tube"],
            mat_chord=m["liebherr_yellow"],
            mat_brace=m["liebherr_yellow"],
            mat_flange=m["structural_steel"],
            add_flanges=(tp["bolts"] > 0),
        )

    # Cabeza del Derrick con poleas
    for sy_sh in (-0.42, 0.0, 0.42):
        geo.add_cylinder_between(
            bm,
            (d_p1.x, sy_sh - 0.08, d_p1.z),
            (d_p1.x, sy_sh + 0.08, d_p1.z),
            r0=0.58,
            segs=tp["cyl"],
            bevel_caps=0.02,
            mat_idx=m["cast_iron"],
        )

    # 2. Bandeja VarioTray suspendida detrás del contrapeso superior (X = -10.000 .. -8.000 m, gap >= 0.19 m tras contrapeso X_min = -7.81 m)
    vt_cx = -9.000
    geo.add_beveled_box(
        bm,
        center=(vt_cx, 0.0, 0.88),
        dims=(1.94, 6.40, 0.46),
        bevel_width=0.03,
        bevel_segments=tp["bevel"],
        mat_idx=m["liebherr_yellow"],
    )
    # Paragolpes con franjas de peligro en extremos (X_min = -10.000 m, X_max = -8.000 m)
    for sx_b in (-1.0, 1.0):
        geo.add_beveled_box(
            bm,
            center=(vt_cx + sx_b * 0.985, 0.0, 0.88),
            dims=(0.03, 6.20, 0.36),
            bevel_width=0.005,
            bevel_segments=1,
            mat_idx=m["hazard_stripes"],
        )
    # Pilas de lastre sobre VarioTray (2 filas x 4 torres x 4 losas, íntegramente en X in [-9.88, -8.12])
    for bx in (-9.46, -8.54):
        for by in (-2.18, -0.74, 0.74, 2.18):
            for layer in range(4):
                bz = 1.42 + layer * 0.56
                geo.add_beveled_box(
                    bm,
                    center=(bx, by, bz),
                    dims=(0.84, 1.28, 0.50),
                    bevel_width=0.025,
                    bevel_segments=tp["bevel"],
                    mat_idx=m["cast_iron"] if layer % 2 == 0 else m["spacex_slate"],
                )
    # Vigas en I laterales de izado VarioTray + orejetas y barras verticales de suspensión hasta cabeza de Derrick (X = -9.00)
    for by in (-2.98, 2.98):
        geo.add_structural_beam(
            bm,
            (-9.90, by, 1.10),
            (-8.10, by, 1.10),
            profile="I",
            height=0.30,
            width=0.18,
            mat_idx=m["structural_steel"],
        )
        geo.add_beveled_box(
            bm,
            center=(vt_cx, by, 1.28),
            dims=(0.32, 0.16, 0.24),
            bevel_width=0.015,
            bevel_segments=1,
            mat_idx=m["structural_steel"],
        )
        geo.add_cylinder_between(
            bm,
            (vt_cx, by, 1.36),
            (d_p1.x, by * 0.20, d_p1.z - 0.15),
            r0=0.055,
            segs=tp["tube"],
            mat_idx=m["wire_rope"],
        )

    # 3. Bastidor telescópico V-Frame (anclado bajo plataforma giratoria Z=2.65 hasta VarioTray X=-8.03, Z=1.05)
    for sy_v in (-1.55, 1.55):
        geo.add_beveled_box(
            bm,
            center=(-8.05, sy_v, 1.05),
            dims=(0.24, 0.18, 0.22),
            bevel_width=0.012,
            bevel_segments=1,
            mat_idx=m["structural_steel"],
        )
        geo.add_hydraulic_cylinder(
            bm,
            (-6.00, sy_v, 2.65),
            (-8.03, sy_v, 1.05),
            bore_radius=0.13,
            rod_radius=0.08,
            segs=tp["cyl"],
            add_ports=(detail == "CINEMA"),
            mat_barrel_idx=m["liebherr_yellow"],
            mat_rod_idx=m["chrome_rod"],
            mat_collar_idx=m["cast_iron"],
            mat_brass_idx=m["brass"],
        )

    # Cableado de retenida entre Derrick y cabeza de Pluma Principal
    for sy_p in (-0.45, 0.45):
        geo.add_cylinder_between(
            bm,
            (d_p1.x, sy_p, d_p1.z),
            (BOOM_TIP.x, sy_p * 1.5, BOOM_TIP.z),
            r0=0.05,
            segs=tp["tube"],
            mat_idx=m["wire_rope"],
        )

    obj = geo.finish_bmesh_to_object(
        "MCH_35_Derrick_VarioTray",
        bm,
        mats,
        coll,
        parent=arm_obj,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.35,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_Crane_Derrick_Luff")
    return obj


def _build_main_lattice_boom(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    tp = _tier_params(detail)
    bm = bmesh.new()

    # Pluma Principal 58.0 m: pie cónico 9.0 m + 7 tramos x 6.0 m (3.46 x 3.26 m) + cabeza cónica 7.0 m
    dir_b = (BOOM_TIP - BOOM_FOOT).normalized()
    # Tramo 0: Pie cónico 0..9 m
    p_foot_end = BOOM_FOOT + dir_b * 9.0
    _add_lattice_bay(
        bm, BOOM_FOOT, p_foot_end,
        2.30, 1.80, 3.46, 3.26,
        n_sub=5 if detail == "CINEMA" else 3,
        chord_r=0.115,
        brace_r=0.052,
        tube_segs=tp["tube"],
        mat_chord=m["liebherr_yellow"],
        mat_brace=m["liebherr_yellow"],
        mat_flange=m["structural_steel"],
        add_flanges=(tp["bolts"] > 0),
    )

    # Pasadores clevis Ø 0.30 m en pie de pluma + traviesa y cilindros de tope anti-vuelco
    # anclados entre los soportes de techo (0.40, ±1.44, 5.82) y las orejetas en los cordones traseros de la pluma (4.5 m)
    u_lat = Vector((0.0, 1.0, 0.0))
    v_up_b = u_lat.cross(dir_b).normalized()
    p_bs_center = BOOM_FOOT + dir_b * 4.5
    hw_bs = 0.5 * (2.30 + 3.46) * 0.5  # 1.44 m
    hh_bs = 0.5 * (1.80 + 3.26) * 0.5  # 1.265 m
    p_bs_aft_mid = p_bs_center - v_up_b * hh_bs
    geo.add_structural_beam(
        bm,
        tuple(p_bs_aft_mid - u_lat * hw_bs),
        tuple(p_bs_aft_mid + u_lat * hw_bs),
        profile="RHS",
        height=0.28,
        width=0.22,
        web_t=0.025,
        bevel_width=0.008,
        mat_idx=m["liebherr_yellow"],
    )
    for sgn in (-1.0, 1.0):
        geo.add_cylinder_between(
            bm,
            (BOOM_FOOT.x, sgn * 0.92, BOOM_FOOT.z),
            (BOOM_FOOT.x, sgn * 1.38, BOOM_FOOT.z),
            r0=0.15,
            segs=tp["cyl"],
            bevel_caps=0.02,
            mat_idx=m["galvanized"],
        )
        p_lug = p_bs_aft_mid + u_lat * (sgn * hw_bs)
        geo.add_beveled_box(
            bm,
            center=tuple(p_lug - v_up_b * 0.08),
            dims=(0.34, 0.20, 0.30),
            bevel_width=0.02,
            bevel_segments=1,
            mat_idx=m["structural_steel"],
        )
        geo.add_hydraulic_cylinder(
            bm,
            (0.40, sgn * hw_bs, 5.82),
            tuple(p_lug - v_up_b * 0.08),
            bore_radius=0.13,
            rod_radius=0.075,
            segs=tp["cyl"],
            add_ports=(detail == "CINEMA"),
            mat_barrel_idx=m["structural_steel"],
            mat_rod_idx=m["chrome_rod"],
            mat_collar_idx=m["cast_iron"],
            mat_brass_idx=m["brass"],
        )

    # 7 tramos modulares S-system de 6.0 m (9.0 m -> 51.0 m)
    for bay in range(7):
        pa = BOOM_FOOT + dir_b * (9.0 + bay * 6.0)
        pb = BOOM_FOOT + dir_b * (9.0 + (bay + 1) * 6.0)
        _add_lattice_bay(
            bm, pa, pb,
            3.46, 3.26, 3.46, 3.26,
            n_sub=4 if detail == "CINEMA" else 3,
            chord_r=0.11,
            brace_r=0.05,
            tube_segs=tp["tube"],
            mat_chord=m["liebherr_yellow"],
            mat_brace=m["liebherr_yellow"],
            mat_flange=m["structural_steel"],
            add_flanges=(tp["bolts"] > 0),
        )

    # Cabeza cónica 51.0 m -> 58.0 m (BOOM_TIP)
    p_head_start = BOOM_FOOT + dir_b * 51.0
    _add_lattice_bay(
        bm, p_head_start, BOOM_TIP,
        3.46, 3.26, 2.40, 2.10,
        n_sub=4 if detail == "CINEMA" else 3,
        chord_r=0.105,
        brace_r=0.048,
        tube_segs=tp["tube"],
        mat_chord=m["liebherr_yellow"],
        mat_brace=m["liebherr_yellow"],
        mat_flange=m["structural_steel"],
        add_flanges=(tp["bolts"] > 0),
    )

    # Cartelas y poleas en cabeza de pluma
    for sgn in (-1.0, 1.0):
        geo.add_beveled_box(
            bm,
            center=(BOOM_TIP.x, sgn * 1.08, BOOM_TIP.z),
            dims=(0.95, 0.16, 0.95),
            bevel_width=0.02,
            bevel_segments=1,
            mat_idx=m["spacex_slate"],
        )
    for sy_sh in (-0.42, 0.0, 0.42):
        geo.add_cylinder_between(
            bm,
            (BOOM_TIP.x, sy_sh - 0.08, BOOM_TIP.z),
            (BOOM_TIP.x, sy_sh + 0.08, BOOM_TIP.z),
            r0=0.52,
            segs=tp["cyl"],
            bevel_caps=0.02,
            mat_idx=m["cast_iron"],
        )

    obj = geo.finish_bmesh_to_object(
        "MCH_35_Main_Lattice_Boom",
        bm,
        mats,
        coll,
        parent=arm_obj,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.35,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_Crane_Boom_Luff")
    return obj


def _build_luffing_jib_struts(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    tp = _tier_params(detail)
    bm = bmesh.new()

    dir_j = (JIB_TIP - BOOM_TIP).normalized()
    # 5 tramos modulares del plumín abatible (20.5 m, 2.40 x 2.10 m, cabeza cónica al final)
    bay_edges = [0.0, 4.0, 8.2, 12.4, 16.6, 20.5]
    bay_dims = [(2.40, 2.10), (2.40, 2.10), (2.40, 2.10), (2.40, 2.10), (2.10, 1.85), (1.40, 1.15)]
    for i in range(5):
        pa = BOOM_TIP + dir_j * bay_edges[i]
        pb = BOOM_TIP + dir_j * bay_edges[i + 1]
        w0, h0 = bay_dims[i]
        w1, h1 = bay_dims[i + 1]
        _add_lattice_bay(
            bm, pa, pb,
            w0, h0, w1, h1,
            n_sub=4 if detail == "CINEMA" else 3,
            chord_r=0.085,
            brace_r=0.040,
            tube_segs=tp["tube"],
            mat_chord=m["liebherr_yellow"],
            mat_brace=m["liebherr_yellow"],
            mat_flange=m["structural_steel"],
            add_flanges=(tp["bolts"] > 0),
        )

    # Doble puntal A del plumín (14.0 m) en la rodilla pluma-plumín + tirantes rígidos
    strut_rear = Vector((BOOM_TIP.x - 4.80, 0.0, BOOM_TIP.z + 9.20))
    strut_fwd = Vector((BOOM_TIP.x + 1.10, 0.0, BOOM_TIP.z + 12.20))
    for sgn in (-1.0, 1.0):
        geo.add_cylinder_between(
            bm,
            (BOOM_TIP.x, sgn * 0.95, BOOM_TIP.z),
            (strut_rear.x, sgn * 0.55, strut_rear.z),
            r0=0.095,
            segs=tp["tube"],
            mat_idx=m["liebherr_yellow"],
        )
        geo.add_cylinder_between(
            bm,
            (BOOM_TIP.x, sgn * 0.95, BOOM_TIP.z),
            (strut_fwd.x, sgn * 0.55, strut_fwd.z),
            r0=0.095,
            segs=tp["tube"],
            mat_idx=m["liebherr_yellow"],
        )
        # Tirante hacia cabeza de plumín (sin exceder Z_max = 82.00)
        geo.add_cylinder_between(
            bm,
            (strut_fwd.x, sgn * 0.55, strut_fwd.z),
            (JIB_TIP.x, sgn * 0.50, JIB_TIP.z),
            r0=0.042,
            segs=tp["tube"],
            mat_idx=m["wire_rope"],
        )
    geo.add_cylinder_between(
        bm,
        (strut_fwd.x, -0.65, strut_fwd.z),
        (strut_fwd.x, 0.65, strut_fwd.z),
        r0=0.11,
        segs=tp["cyl"],
        mat_idx=m["structural_steel"],
    )

    # Cabeza de plumín: poleas principales y parachoques frontal (X_max ~ +8.28 m, Z_max = 82.000 m)
    geo.add_beveled_box(
        bm,
        center=(JIB_TIP.x + 0.12, 0.0, JIB_TIP.z),
        dims=(0.74, 1.25, 0.62),
        bevel_width=0.025,
        bevel_segments=1,
        mat_idx=m["spacex_slate"],
    )
    for sy_sh in (-0.36, -0.12, 0.12, 0.36):
        geo.add_cylinder_between(
            bm,
            (JIB_TIP.x, sy_sh - 0.05, JIB_TIP.z),
            (JIB_TIP.x, sy_sh + 0.05, JIB_TIP.z),
            r0=0.32,
            segs=tp["cyl"],
            bevel_caps=0.015,
            mat_idx=m["cast_iron"],
        )
    # Anemómetro + baliza roja de obstrucción aérea en cota Z = 82.000 m
    geo.add_cylinder_between(
        bm,
        (JIB_TIP.x - 0.10, 0.45, JIB_TIP.z + 0.30),
        (JIB_TIP.x - 0.10, 0.45, 81.92),
        r0=0.025,
        segs=6,
        mat_idx=m["galvanized"],
    )
    geo.add_cylinder_between(
        bm,
        (JIB_TIP.x - 0.10, 0.45, 81.92),
        (JIB_TIP.x - 0.10, 0.45, 82.000),
        r0=0.065,
        segs=tp["cyl"],
        bevel_caps=0.01,
        mat_idx=m["led_red"],
    )

    obj = geo.finish_bmesh_to_object(
        "MCH_35_Luffing_Jib_Struts",
        bm,
        mats,
        coll,
        parent=arm_obj,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.35,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_Crane_Jib_Luff")
    return obj


def _build_hook_block_reeving(
    mats: List[bpy.types.Material],
    m: Dict[str, int],
    coll: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    detail: str,
) -> bpy.types.Object:
    tp = _tier_params(detail)
    bm = bmesh.new()

    hx = JIB_TIP.x  # +9.053 m
    # Caja superior de poleas de pasteca (600 t Ramshorn, total Z = 42.00 .. 46.20 m)
    geo.add_beveled_box(
        bm,
        center=(hx, 0.0, 45.25),
        dims=(0.94, 1.80, 1.88),
        bevel_width=0.04,
        bevel_segments=tp["bevel"],
        mat_idx=m["liebherr_yellow"],
    )
    # Placas laterales con franjas de peligro y placa WLL
    for sgn in (-1.0, 1.0):
        geo.add_beveled_box(
            bm,
            center=(hx, sgn * 0.915, 45.25),
            dims=(0.86, 0.04, 1.65),
            bevel_width=0.008,
            bevel_segments=1,
            mat_idx=m["hazard_stripes"],
        )
        geo.add_beveled_box(
            bm,
            center=(hx + sgn * 0.48, 0.0, 45.25),
            dims=(0.04, 0.72, 0.36),
            bevel_width=0.005,
            bevel_segments=1,
            mat_idx=m["wll_plate"],
        )
    # 4 poleas visibles en parte superior de la pasteca
    for sy_sh in (-0.42, -0.14, 0.14, 0.42):
        geo.add_cylinder_between(
            bm,
            (hx, sy_sh - 0.06, 45.55),
            (hx, sy_sh + 0.06, 45.55),
            r0=0.45,
            segs=tp["cyl"],
            bevel_caps=0.015,
            mat_idx=m["cast_iron"],
        )
    # Eje giratorio y cruceta forjada del gancho doble Ramshorn
    geo.add_cylinder_between(
        bm,
        (hx, 0.0, 43.35),
        (hx, 0.0, 44.35),
        r0=0.22,
        segs=tp["cyl"],
        bevel_caps=0.02,
        mat_idx=m["structural_steel"],
    )
    geo.add_beveled_box(
        bm,
        center=(hx, 0.0, 43.25),
        dims=(0.56, 0.85, 0.42),
        bevel_width=0.03,
        bevel_segments=tp["bevel"],
        mat_idx=m["cast_iron"],
    )
    # Cuernos gemelos del gancho Ramshorn (bajan hasta Z = 42.00 m)
    for sy_horn in (-1.0, 1.0):
        pts_h = [
            Vector((hx, sy_horn * 0.18, 43.10)),
            Vector((hx, sy_horn * 0.32, 42.45)),
            Vector((hx, sy_horn * 0.58, 42.12)),
            Vector((hx, sy_horn * 0.84, 42.38)),
            Vector((hx, sy_horn * 0.88, 42.82)),
        ]
        rads_h = [0.16, 0.18, 0.17, 0.13, 0.09]
        for k in range(len(pts_h) - 1):
            geo.add_cylinder_between(
                bm, pts_h[k], pts_h[k + 1], r0=rads_h[k], r1=rads_h[k + 1],
                segs=tp["cyl"], bevel_caps=0.01, mat_idx=m["cast_iron"],
            )
        # Pestillo de seguridad rojo
        geo.add_cylinder_between(
            bm,
            (hx, sy_horn * 0.42, 42.98),
            (hx, sy_horn * 0.85, 42.82),
            r0=0.03,
            segs=8,
            mat_idx=m["safety_sign"],
        )

    # Reenvío de 8 ramales de cable desde pasteca hasta poleas del plumín
    for sy_sh in (-0.36, -0.12, 0.12, 0.36):
        for sx_r in (-0.28, 0.28):
            geo.add_cylinder_between(
                bm,
                (hx + sx_r, sy_sh, 45.60),
                (JIB_TIP.x + sx_r, sy_sh, JIB_TIP.z - 0.10),
                r0=0.022,
                segs=tp["tube"],
                mat_idx=m["wire_rope"],
            )

    obj = geo.finish_bmesh_to_object(
        "MCH_35_Hook_Block_Reeving",
        bm,
        mats,
        coll,
        parent=arm_obj,
        bevel_width=0.0,
        sharp_angle_deg=35.0,
        uv_mode="BOX",
        uv_scale=0.5,
    )
    _bind_mesh_to_bone(obj, arm_obj, "CTRL_Crane_Hook_Z")
    return obj


def build_asset(profile: str = "CINEMA") -> Tuple[bpy.types.Collection, bpy.types.Object, int]:
    p_upper = profile.upper()
    detail = "WEBGL" if p_upper == "WEBGL" else "CINEMA"

    coll, root_obj = geo.create_asset_hierarchy(ASSET_ID, clear_existing=True)
    mats, m = _build_material_slots(profile=p_upper)

    # Huesos en plano X-Z usan roll_deg calculado para alinear LOCAL Z con World -Y
    # (rotación positiva alrededor de LOCAL Z cabecea +X hacia +Z en plano X-Z).
    def _xz_roll_deg(p0: Vector, p1: Vector) -> float:
        return math.degrees(math.atan2(p1.x - p0.x, p1.z - p0.z))

    bones_spec = [
        {
            "name": "Root",
            "head": (0.0, 0.0, 0.0),
            "tail": (0.0, 0.0, 1.50),
            "roll_deg": 0.0,
            "parent": None,
        },
        {
            "name": "CTRL_Crane_Slew",
            "head": (0.0, 0.0, 2.75),
            "tail": (0.0, 0.0, 12.00),
            "roll_deg": 0.0,
            "parent": "Root",
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (-180.0, 180.0), "z": (0.0, 0.0)},
        },
        {
            "name": "CTRL_Crane_Derrick_Luff",
            "head": tuple(DERRICK_FOOT),
            "tail": tuple(DERRICK_TIP),
            "roll_deg": _xz_roll_deg(DERRICK_FOOT, DERRICK_TIP),
            "parent": "CTRL_Crane_Slew",
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (-20.0, 20.0)},
        },
        {
            "name": "CTRL_Crane_Boom_Luff",
            "head": tuple(BOOM_FOOT),
            "tail": tuple(BOOM_TIP),
            "roll_deg": _xz_roll_deg(BOOM_FOOT, BOOM_TIP),
            "parent": "CTRL_Crane_Slew",
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (-15.0, 45.0)},
        },
        {
            "name": "CTRL_Crane_Jib_Luff",
            "head": tuple(BOOM_TIP),
            "tail": tuple(JIB_TIP),
            "roll_deg": _xz_roll_deg(BOOM_TIP, JIB_TIP),
            "parent": "CTRL_Crane_Boom_Luff",
            "rot_limits_deg": {"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (-20.0, 55.0)},
        },
        {
            "name": "JibTip_HookComp",
            "head": tuple(JIB_TIP),
            "tail": (JIB_TIP.x, 0.0, JIB_TIP.z + 1.00),
            "roll_deg": 0.0,
            "parent": "CTRL_Crane_Jib_Luff",
            "use_deform": False,
        },
        {
            "name": "CTRL_Crane_Hook_Z",
            "head": (JIB_TIP.x, 0.0, 42.00),
            "tail": (JIB_TIP.x, 0.0, 46.20),
            "roll_deg": 0.0,
            "parent": "JibTip_HookComp",
            "loc_limits_m": {"x": (0.0, 0.0), "y": (-38.0, 30.0), "z": (0.0, 0.0)},
        },
    ]
    arm_obj = geo.create_armature_rig(ARMATURE_NAME, bones_spec, coll, parent=root_obj)

    # Compensación gravitatoria de plomada para el gancho (mantiene vertical +Z bajo cabeceo de pluma/plumín)
    comp_bone = arm_obj.data.bones.get("JibTip_HookComp")
    if comp_bone is not None:
        comp_bone.use_inherit_rotation = False
    pb_comp = arm_obj.pose.bones.get("JibTip_HookComp")
    if pb_comp is not None:
        con_plumb = pb_comp.constraints.new(type="COPY_ROTATION")
        con_plumb.target = arm_obj
        con_plumb.subtarget = "CTRL_Crane_Slew"
        con_plumb.use_x = False
        con_plumb.use_y = False
        con_plumb.use_z = True
        con_plumb.owner_space = "WORLD"
        con_plumb.target_space = "WORLD"

    parts = [
        _build_undercarriage_tracks(mats, m, coll, arm_obj, detail),
        _build_slewing_house_cab(mats, m, coll, arm_obj, detail),
        _build_derrick_variotray(mats, m, coll, arm_obj, detail),
        _build_main_lattice_boom(mats, m, coll, arm_obj, detail),
        _build_luffing_jib_struts(mats, m, coll, arm_obj, detail),
        _build_hook_block_reeving(mats, m, coll, arm_obj, detail),
    ]

    geo.ground_asset_to_z0(root_obj)
    pbr.deduplicate_materials(parts)
    for obj in parts:
        geo.ensure_mesh_uvs(obj, method="BOX", scale=0.35)

    bpy.context.view_layer.update()
    total_tris = sum(sum(max(1, len(p.vertices) - 2) for p in o.data.polygons) for o in parts)
    return coll, root_obj, total_tris


def _apply_webgl_decimate_guard(parts: List[bpy.types.Object], target_max: int = 58000) -> int:
    total_tris = sum(sum(max(1, len(p.vertices) - 2) for p in o.data.polygons) for o in parts)
    if total_tris <= target_max:
        return total_tris
    ratio = max(0.35, min(0.95, (target_max - 1500) / max(1, total_tris)))
    for obj in parts:
        mod = obj.modifiers.new(name="WebGL_LOD", type="DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = ratio
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier=mod.name)
        geo.ensure_mesh_uvs(obj, method="BOX", scale=0.35)
    bpy.context.view_layer.update()
    return sum(sum(max(1, len(p.vertices) - 2) for p in o.data.polygons) for o in parts)


def main() -> None:
    args = _parse_args(sys.argv)
    prof = args.profile.upper()

    if prof in ("CINEMA", "BOTH"):
        coll, root, tris_b = build_asset(profile="CINEMA")
        bounds = geo.compute_hierarchy_bounds(root)
        blend_path = Path(config_paths.get_machinery_blend_path(ASSET_ID, FAMILY))
        blend_path.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
        print(
            f"[{ASSET_ID}][CINEMA] saved={blend_path} tris={tris_b} "
            f"bbox={tuple(round(v, 4) for v in bounds['size'])} min_z={bounds['min'][2]:.4f}"
        )

    if prof in ("WEBGL", "BOTH"):
        coll, root, tris_a = build_asset(profile="WEBGL")
        mesh_parts = [o for o in coll.all_objects if o.type == "MESH"]
        tris_a = _apply_webgl_decimate_guard(mesh_parts, target_max=58000)
        pbr.clamp_materials_for_webgl()
        bounds = geo.compute_hierarchy_bounds(root)
        glb_path = Path(config_paths.get_machinery_glb_path(ASSET_ID))
        glb_path.parent.mkdir(parents=True, exist_ok=True)

        bpy.ops.object.select_all(action="DESELECT")
        for o in coll.all_objects:
            o.select_set(True)
        bpy.context.view_layer.objects.active = root

        bpy.ops.export_scene.gltf(
            filepath=str(glb_path),
            export_format="GLB",
            use_selection=True,
            export_yup=True,
            export_apply=True,
        )
        print(
            f"[{ASSET_ID}][WEBGL] exported={glb_path} tris={tris_a} "
            f"bbox={tuple(round(v, 4) for v in bounds['size'])} min_z={bounds['min'][2]:.4f}"
        )


if __name__ == "__main__":
    main()
