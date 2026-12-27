#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Exportador Perfil A (WebGL .glb para `web_simulador/`) de Starship V3 (`ship_v3_modular.blend`).

Genera los 8 activos oficiales requeridos por `starbase_manifest.json` y `verify_ship_v3_e2e.py`:
  1. `vehicles/ship_v3_full.glb` (52.105 m completo exterior)
  2. `vehicle_parts/part_barrel_4ring.glb`
  3. `vehicle_parts/part_ship_nosecone.glb`
  4. `vehicle_parts/part_fwd_dome.glb`
  5. `vehicle_parts/part_common_dome.glb`
  6. `vehicle_parts/part_ship_aft_thrust_puck.glb`
  7. `vehicle_parts/part_ship_flaps_set.glb`
  8. `vehicle_parts/part_raptor_engine.glb`

Reglas Perfil A (`.agents/rules/blender-5-1-2-rules.md`):
  - < 60,000 triángulos por activo (objetivo <= 54,000 tris mediante culling interno + DECIMATE dirigido)
  - Metallic <= 0.50 y Roughness >= 0.36 (evita redondeo float32 por debajo de 0.35 en glTF)
  - export_yup=True, export_apply=True, export_animations=False, origen Z_min = 0.0 en (0, 0, 0)
  - Acceso a BSDF estrictamente por `n.type == "BSDF_PRINCIPLED"` (independiente del idioma)
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import re
import shutil
import struct
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import bmesh
import bpy
from mathutils import Matrix, Vector

SCRIPT_DIR = Path(__file__).resolve().parent
SCRIPTS_STARBASE_DIR = SCRIPT_DIR.parent
if str(SCRIPTS_STARBASE_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_STARBASE_DIR))
import config_paths as cp  # noqa: E402

VALIDAR_GLB_PATH = (
    Path(cp.PROJECT_ROOT)
    / ".agents"
    / "skills"
    / "starbase-3d-pipeline"
    / "scripts"
    / "validar_glb.py"
)

# Tabla de aplanamiento Profile B -> Profile A (Roughness >= 0.36 por seguridad float32 >= 0.35)
PROFILE_A_MATS: Dict[str, Tuple[Tuple[float, float, float, float], float, float]] = {
    "SH_TPS_Hex_Tiles":        ((0.015, 0.017, 0.021, 1.0), 0.04, 0.62),
    "SH_TPS_Leeward_Patch":    ((0.016, 0.018, 0.022, 1.0), 0.04, 0.62),
    "SH_TPS_White_Blanket":    ((0.776, 0.791, 0.823, 1.0), 0.02, 0.86),
    "SH_Steel_304L_A":         ((0.485, 0.505, 0.535, 1.0), 0.50, 0.36),
    "SH_Steel_304L_B":         ((0.465, 0.485, 0.515, 1.0), 0.48, 0.38),
    "SH_Dome_304L":            ((0.410, 0.430, 0.460, 1.0), 0.48, 0.38),
    "SH_Steel_304L_WeldBand":  ((0.395, 0.385, 0.365, 1.0), 0.48, 0.40),
    "SH_Raceway_Steel":        ((0.360, 0.380, 0.415, 1.0), 0.48, 0.38),
    "SH_Steel_304L_Inner":     ((0.290, 0.315, 0.345, 1.0), 0.48, 0.40),
    "SH_Stringer_Steel":       ((0.300, 0.320, 0.350, 1.0), 0.48, 0.40),
    "SH_Thrust_Puck":          ((0.120, 0.130, 0.145, 1.0), 0.48, 0.42),
    "SH_RVac_Regen_Bronze":    ((0.380, 0.255, 0.115, 1.0), 0.48, 0.36),
    "SH_Raptor3_Inconel_Dark": ((0.019, 0.021, 0.025, 1.0), 0.48, 0.45),
    "R3_Nozzle_Graphite_Matte":((0.023, 0.025, 0.030, 1.0), 0.48, 0.50),
    "SH_Raptor3_Graphite":     ((0.023, 0.025, 0.030, 1.0), 0.48, 0.50),
    "SH_Dark_Mech":            ((0.055, 0.060, 0.068, 1.0), 0.45, 0.48),
    "SH_Actuator_Steel":       ((0.330, 0.350, 0.380, 1.0), 0.48, 0.38),
    "SH_Manifold_Pipe":        ((0.400, 0.420, 0.445, 1.0), 0.48, 0.38),
    "SH_Vacuum_Jacket_Cryo":   ((0.450, 0.470, 0.500, 1.0), 0.48, 0.38),
    "SH_Downcomer_Cryo":       ((0.350, 0.370, 0.400, 1.0), 0.48, 0.40),
    "SH_Copper_Alloy":         ((0.480, 0.240, 0.120, 1.0), 0.48, 0.38),
    "SH_SQD_Panel":            ((0.140, 0.155, 0.175, 1.0), 0.40, 0.45),
    "SH_Starlink_Solar_Array": ((0.012, 0.032, 0.105, 1.0), 0.30, 0.36),
    "SH_Starlink_Frame_White": ((0.716, 0.745, 0.791, 1.0), 0.18, 0.36),
    "SH_Starlink_Frame":       ((0.716, 0.745, 0.791, 1.0), 0.18, 0.36),
    "SH_Decal_S43_White":      ((0.823, 0.839, 0.863, 1.0), 0.04, 0.44),
}

EXCLUDED_INTERIOR_PATTERNS = [
    re.compile(r".*_TPS_Shield_Blanket$"),
    re.compile(r".*_Internal_Stringers.*"),
    re.compile(r".*_Internal_Frame.*"),
    re.compile(r".*_Slosh_Baffle.*"),
    re.compile(r".*_Baffle\d*_.*"),
    re.compile(r".*_Internal_GOX.*"),
    re.compile(r".*_Compression_Ring.*"),
    re.compile(r".*_Downcomer_.*"),
    re.compile(r".*_LOX_Header_.*"),
    re.compile(r".*_CH4_Header_.*"),
    re.compile(r".*_Header_.*"),
    re.compile(r".*_Feedthrough$"),
    re.compile(r".*_Sump.*"),
    re.compile(r".*_Bellmouth.*"),
    re.compile(r".*_Cruceta.*"),
    re.compile(r".*_TieStrut.*"),
    re.compile(r"^CX_Common_Dome_.*"),
    re.compile(r"^FX_Forward_Dome_.*"),
    re.compile(r"^FX_GCH4_Center_Port$"),
    re.compile(r"^AX_Aft_Dome_YRing$"),
    re.compile(r"^NC_LOX_Header_.*"),
    re.compile(r"^NC_CH4_Header_.*"),
    re.compile(r"^NC_Avionics_.*"),
    re.compile(r"^NC_FwdFlap_ActuatorAsm_.*"),
    re.compile(r"^PL_PEZ_Dispenser_Root$"),
    re.compile(r"^PL_PEZ_Col_.*"),
    re.compile(r"^PL_PEZ_Leadscrew_.*"),
    re.compile(r"^PL_PEZ_Lattice_Bracing$"),
    re.compile(r"^PL_PEZ_Elevator_Platform$"),
    re.compile(r"^PL_PEZ_Eject_Guide_.*"),
    re.compile(r"^PL_PEZ_Retainer_.*"),
    re.compile(r"^PL_PEZ_Pusher_.*"),
    re.compile(r"^PL_Deck_Frame_.*"),
    re.compile(r"^PL_Aux_COPV_.*"),
    re.compile(r"^PL_PEZ_Rail_.*"),
    re.compile(r"^PL_PEZ_Carriage_.*"),
    re.compile(r"^PL_PEZ_Actuator.*"),
    re.compile(r"^PL_Starlink_V3_Sat_\d+$"),
    re.compile(r"^Raptor_3_(SL|RVac)_CAD$"),
    re.compile(r".*_WaveWeld_.*"),
    re.compile(r".*_MiniStringers$"),
    re.compile(r".*_MiniStringer_WeldBelt$"),
]

# Exclusiones adicionales para el modelo ensamblado `ship_v3_full.glb`:
# micro-soldaduras no-silueta e internos ocluidos de la bahía de motores/domo inferior
# (conservando AX_EngineBay_Thermal_Shield, AX_HSR_*, AX_Skirt_VentSlot_* y los 6 Raptor 3).
EXCLUDED_FULL_SHIP_EXTRA_PATTERNS = [
    re.compile(r".*_Weld_.*"),
    re.compile(r".*_WeldBelt_Band$"),
    re.compile(r".*_Weld_Level_.*"),
    re.compile(r"^AX_Aft_Dome_.*"),
    re.compile(r"^AX_RVac_.*(Spider_Mount|WallStrut|CoreStrut|LOX_Feed).*"),
    re.compile(r"^AX_SL_Mount_Boss_.*"),
    re.compile(r"^AX_Thrust_Puck_Core$"),
]


def _is_excluded_exterior(name: str) -> bool:
    return any(rx.match(name) for rx in EXCLUDED_INTERIOR_PATTERNS)


def _is_excluded_full_ship(name: str) -> bool:
    return _is_excluded_exterior(name) or any(rx.match(name) for rx in EXCLUDED_FULL_SHIP_EXTRA_PATTERNS)


def flatten_materials_for_webgl() -> None:
    """Convierte todos los materiales de la escena al Perfil A WebGL (M<=0.50, R>=0.36)."""
    for mat in list(bpy.data.materials):
        if mat.animation_data:
            mat.animation_data_clear()
        nt = mat.node_tree
        if nt is None and hasattr(mat, "use_nodes"):
            mat.use_nodes = True
            nt = mat.node_tree
        if nt is None:
            continue
        if nt.animation_data:
            nt.animation_data_clear()

        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            nt.nodes.clear()
            out_n = nt.nodes.new("ShaderNodeOutputMaterial")
            bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
            nt.links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])

        # Desconectar todos los sockets procedurales de entrada del Principled BSDF
        for inp in bsdf.inputs:
            for lnk in list(inp.links):
                nt.links.remove(lnk)

        if mat.name in PROFILE_A_MATS:
            rgba, met, rgh = PROFILE_A_MATS[mat.name]
            bsdf.inputs["Base Color"].default_value = rgba
            bsdf.inputs["Metallic"].default_value = min(float(met), 0.50)
            bsdf.inputs["Roughness"].default_value = max(float(rgh), 0.36)
        else:
            if "Metallic" in bsdf.inputs:
                bsdf.inputs["Metallic"].default_value = min(float(bsdf.inputs["Metallic"].default_value), 0.50)
            if "Roughness" in bsdf.inputs:
                bsdf.inputs["Roughness"].default_value = max(float(bsdf.inputs["Roughness"].default_value), 0.36)

        for zero_sock in ("Coat Weight", "Anisotropic", "Emission Strength", "Transmission Weight"):
            if zero_sock in bsdf.inputs:
                bsdf.inputs[zero_sock].default_value = 0.0


def _mesh_tri_count(me: bpy.types.Mesh) -> int:
    me.calc_loop_triangles()
    return len(me.loop_triangles)


def _clean_mesh_for_webgl(ob: bpy.types.Object) -> None:
    """Elimina vértices/aristas sueltos, caras degeneradas (< 1e-8 m²) y valida malla para glTF."""
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)

    if bm.edges:
        bmesh.ops.dissolve_degenerate(bm, dist=1e-5, edges=bm.edges[:])

    tiny_faces = [f for f in bm.faces if f.calc_area() < 1e-8]
    if tiny_faces:
        bmesh.ops.delete(bm, geom=tiny_faces, context="FACES")

    loose_edges = [e for e in bm.edges if not e.link_faces]
    if loose_edges:
        bmesh.ops.delete(bm, geom=loose_edges, context="EDGES")
    loose_verts = [v for v in bm.verts if not v.link_faces]
    if loose_verts:
        bmesh.ops.delete(bm, geom=loose_verts, context="VERTS")

    bm.to_mesh(me)
    bm.free()
    me.validate(verbose=False)
    me.update()

    # Verificar si algún quad/n-gon no planar triangula en un triángulo sliver (< 1e-8 m²)
    me.calc_loop_triangles()
    bad_poly_indices = {lt.polygon_index for lt in me.loop_triangles if lt.area < 1e-8}
    if bad_poly_indices:
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.faces.ensure_lookup_table()
        bad_faces = [bm.faces[i] for i in bad_poly_indices if i < len(bm.faces)]
        if bad_faces:
            bmesh.ops.triangulate(bm, faces=bad_faces)
            tiny_tris = [f for f in bm.faces if f.calc_area() < 1e-8]
            if tiny_tris:
                bmesh.ops.delete(bm, geom=tiny_tris, context="FACES")
            loose_edges = [e for e in bm.edges if not e.link_faces]
            if loose_edges:
                bmesh.ops.delete(bm, geom=loose_edges, context="EDGES")
            loose_verts = [v for v in bm.verts if not v.link_faces]
            if loose_verts:
                bmesh.ops.delete(bm, geom=loose_verts, context="VERTS")
        bm.to_mesh(me)
        bm.free()
        me.validate(verbose=False)
        me.update()


def _apply_decimate_collapse(ob: bpy.types.Object, ratio: float) -> None:
    """Aplica modificador DECIMATE (COLLAPSE + triangulate) sin depender de bpy.ops."""
    ratio = max(0.04, min(0.98, float(ratio)))
    mod = ob.modifiers.new(name="_WebGL_Decimate", type="DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = ratio
    mod.use_collapse_triangulate = True

    deps = bpy.context.evaluated_depsgraph_get()
    ob_eval = ob.evaluated_get(deps)
    new_me = bpy.data.meshes.new_from_object(ob_eval, preserve_all_data_layers=True, depsgraph=deps)
    old_me = ob.data
    new_me.name = f"{old_me.name}_dec"
    ob.modifiers.remove(mod)
    ob.data = new_me
    if old_me.users == 0:
        bpy.data.meshes.remove(old_me)
    _clean_mesh_for_webgl(ob)


def _apply_decimate_dissolve(ob: bpy.types.Object, angle_deg: float = 3.0) -> None:
    """Aplica modificador DECIMATE (DISSOLVE planar + delimit UV) conservando segmentos radiales."""
    mod = ob.modifiers.new(name="_WebGL_Dissolve", type="DECIMATE")
    mod.decimate_type = "DISSOLVE"
    mod.angle_limit = math.radians(float(angle_deg))
    mod.delimit = {"UV"}

    deps = bpy.context.evaluated_depsgraph_get()
    ob_eval = ob.evaluated_get(deps)
    new_me = bpy.data.meshes.new_from_object(ob_eval, preserve_all_data_layers=True, depsgraph=deps)
    old_me = ob.data
    new_me.name = f"{old_me.name}_dis"
    ob.modifiers.remove(mod)
    ob.data = new_me
    if old_me.users == 0:
        bpy.data.meshes.remove(old_me)
    _clean_mesh_for_webgl(ob)


def _apply_decimate_unsubdivide(ob: bpy.types.Object, iterations: int) -> None:
    """Aplica modificador DECIMATE (UNSUBDIV) preservando anillos axisimétricos en toberas."""
    mod = ob.modifiers.new(name="_WebGL_Unsubdiv", type="DECIMATE")
    mod.decimate_type = "UNSUBDIV"
    mod.iterations = max(1, int(iterations))

    deps = bpy.context.evaluated_depsgraph_get()
    ob_eval = ob.evaluated_get(deps)
    new_me = bpy.data.meshes.new_from_object(ob_eval, preserve_all_data_layers=True, depsgraph=deps)
    old_me = ob.data
    new_me.name = f"{old_me.name}_unsub"
    ob.modifiers.remove(mod)
    ob.data = new_me
    if old_me.users == 0:
        bpy.data.meshes.remove(old_me)
    _clean_mesh_for_webgl(ob)


def _decimate_raptor_by_material(ob: bpy.types.Object, is_rvac: bool) -> None:
    """Diezma sub-partes de Raptor 3 por material/región para evitar cruces entre pared interior, aros y exterior."""
    me = ob.data
    z_min_mesh = min((v.co.z for v in me.vertices), default=0.0)

    if is_rvac:
        specs = [
            ({"SH_Raptor3_Inconel_Dark"}, "UNSUBDIV", 4, None, False),
            ({"SH_RVac_Regen_Bronze"}, "COLLAPSE", 0.18, None, False),
            ({"SH_Dark_Mechanism"}, "UNSUBDIV_DISSOLVE", (3, 12.0), ("INNER_R", 0.215), False),
        ]
        rest_ratio = 0.08
    else:
        # En SL, tanto el aro medio (z < z_min + 1.30) como el collar superior del
        # múltiple regenerativo (z < z_min + 1.66) en SH_Thrust_Puck deben conservar
        # anillos circulares (UNSUBDIV) y mantenerse fuera de la pared exterior de la tobera.
        specs = [
            ({"SH_Raptor3_Inconel_Dark", "R3_Nozzle_Graphite_Matte"}, "UNSUBDIV", 3, None, False),
            ({"SH_Thrust_Puck"}, "UNSUBDIV", 2, ("BELOW_Z", z_min_mesh + 1.30), False),
            ({"SH_Thrust_Puck"}, "UNSUBDIV", 2, ("BELOW_Z", z_min_mesh + 1.66), True),
            ({"SH_Dark_Mechanism"}, "UNSUBDIV_DISSOLVE", (3, 12.0), ("INNER_R", 0.205), False),
        ]
        rest_ratio = 0.08

    col = ob.users_collection[0] if ob.users_collection else bpy.context.scene.collection
    sub_objs: List[bpy.types.Object] = []

    try:
        # Calcular eje central de la tobera desde el borde inferior
        lip_vs = [v.co for v in me.vertices if v.co.z < z_min_mesh + 0.05]
        if lip_vs:
            bell_cx = sum(v.x for v in lip_vs) / len(lip_vs)
            bell_cy = sum(v.y for v in lip_vs) / len(lip_vs)
        else:
            bell_cx = 0.0
            bell_cy = 0.0

        def _face_matches_rule(f, rule) -> bool:
            if rule is None:
                return True
            kind, thresh = rule
            if kind == "BELOW_Z":
                fz = sum(v.co.z for v in f.verts) / max(1, len(f.verts))
                return fz < thresh
            if kind == "INNER_R":
                return all(math.hypot(v.co.x - bell_cx, v.co.y - bell_cy) <= thresh for v in f.verts)
            fz = sum(v.co.z for v in f.verts) / max(1, len(f.verts))
            return fz >= thresh

        # Construir partición exacta de caras disjuntas para no duplicar ni perder ninguna
        bm_src = bmesh.new()
        bm_src.from_mesh(me)
        bm_src.faces.ensure_lookup_table()
        assigned_faces = set()
        groups: List[Tuple[List[int], str, object, bool]] = []

        for gmats, mode, val, z_rule, clear_sl_collar in specs:
            keep_idx = {i for i, m in enumerate(me.materials) if m is not None and m.name in gmats}
            if not keep_idx:
                continue
            f_indices = [
                f.index for f in bm_src.faces
                if f.index not in assigned_faces and f.material_index in keep_idx and _face_matches_rule(f, z_rule)
            ]
            if f_indices:
                assigned_faces.update(f_indices)
                groups.append((f_indices, mode, val, clear_sl_collar))

        rem_indices = [f.index for f in bm_src.faces if f.index not in assigned_faces]
        if rem_indices:
            groups.append((rem_indices, "COLLAPSE", rest_ratio, False))
        bm_src.free()

        for idx, (keep_f_indices, mode, val, clear_sl_collar) in enumerate(groups):
            keep_set = set(keep_f_indices)
            sub_me = me.copy()
            sub_me.name = f"{me.name}_sub{idx}"
            bm = bmesh.new()
            bm.from_mesh(sub_me)
            bm.faces.ensure_lookup_table()
            del_faces = [f for f in bm.faces if f.index not in keep_set]
            if del_faces:
                bmesh.ops.delete(bm, geom=del_faces, context="FACES")
            loose_edges = [e for e in bm.edges if not e.link_faces]
            if loose_edges:
                bmesh.ops.delete(bm, geom=loose_edges, context="EDGES")
            loose_verts = [v for v in bm.verts if not v.link_faces]
            if loose_verts:
                bmesh.ops.delete(bm, geom=loose_verts, context="VERTS")
            has_faces = len(bm.faces) > 0
            bm.to_mesh(sub_me)
            bm.free()
            if not has_faces:
                bpy.data.meshes.remove(sub_me)
                continue

            sub_ob = bpy.data.objects.new(f"_{ob.name}_sub{idx}", sub_me)
            col.objects.link(sub_ob)
            sub_objs.append(sub_ob)

            if mode == "UNSUBDIV":
                _apply_decimate_unsubdivide(sub_ob, int(val))
            elif mode == "UNSUBDIV_DISSOLVE":
                iters, ang_deg = val
                _apply_decimate_unsubdivide(sub_ob, int(iters))
                _apply_decimate_dissolve(sub_ob, float(ang_deg))
            elif mode == "COLLAPSE":
                _apply_decimate_collapse(sub_ob, float(val))

            if clear_sl_collar:
                z_bell_top = z_min_mesh + 1.580
                for v in sub_ob.data.vertices:
                    if z_min_mesh + 1.35 <= v.co.z <= z_min_mesh + 1.66:
                        t = max(0.0, min(1.0, (z_bell_top - v.co.z) / 1.580))
                        r_bell_outer = 0.175 + 0.475 * (1.0 - (1.0 - t) ** 1.55)
                        min_r = r_bell_outer + 0.005
                        dx = v.co.x - bell_cx
                        dy = v.co.y - bell_cy
                        r_cur = math.hypot(dx, dy)
                        if 1e-6 < r_cur < min_r:
                            scale = min_r / r_cur
                            v.co.x = bell_cx + dx * scale
                            v.co.y = bell_cy + dy * scale
                sub_ob.data.update()

        if not sub_objs:
            return

        bm_out = bmesh.new()
        uv_out = bm_out.loops.layers.uv.verify()
        for sub_ob in sub_objs:
            bm_s = bmesh.new()
            bm_s.from_mesh(sub_ob.data)
            uv_s = bm_s.loops.layers.uv.active
            vmap = {v: bm_out.verts.new(v.co) for v in bm_s.verts}
            for f in bm_s.faces:
                try:
                    nf = bm_out.faces.new([vmap[v] for v in f.verts])
                except ValueError:
                    continue
                nf.material_index = f.material_index
                nf.smooth = f.smooth
                if uv_s is not None:
                    for ls, ld in zip(f.loops, nf.loops):
                        ld[uv_out].uv = ls[uv_s].uv
            bm_s.free()

        bm_out.to_mesh(me)
        bm_out.free()
        me.update()
        _clean_mesh_for_webgl(ob)
    finally:
        for sub_ob in sub_objs:
            sme = sub_ob.data
            bpy.data.objects.remove(sub_ob, do_unlink=True)
            if sme is not None and sme.users == 0:
                bpy.data.meshes.remove(sme)


def _strip_exp_prefix(name: str) -> str:
    return name[4:] if name.startswith("Exp_") else name


def _is_protected_mesh(base_name: str, tris: int, is_full_ship: bool) -> bool:
    if re.match(
        r"^(NC_Decal_S43_[RL]|Ship_(Fwd|Aft)_Flap_[RL]|Ship_Fwd_Flap_[RL]_GapSeal|"
        r"Ship_AftFlap_(Aerocover|Clevis_Hinges)_[RL]|NC_V3_Catch_Pin_Hero_[RL]|"
        r"NC_Catch_Double8_Port_[RL]|AX_HSR_Bottom_Rim)$",
        base_name,
    ):
        return True
    if is_full_ship and re.match(r".*_Ring_R\d{2}$", base_name) and tris <= 950:
        return True
    if is_full_ship and base_name.endswith("_TPS_Shield") and base_name != "NC_TPS_Shield" and tris <= 900:
        return True
    return False


def _min_tris_floor(base_name: str, is_full_ship: bool) -> int:
    if re.match(r"^Ship_Raptor3_RVac_\d+$", base_name):
        return 3400 if is_full_ship else 12000
    if re.match(r"^Ship_Raptor3_SL_\d+$", base_name):
        return 1300 if is_full_ship else 4000
    if re.match(r".*_Ring_R\d{2}$", base_name):
        return 900
    if re.match(r"^NC_Cone_Course_0\d$", base_name):
        return 400
    if base_name == "NC_Nose_Cap":
        return 560
    if base_name == "NC_TPS_Shield":
        return 2000
    if base_name.endswith("_TPS_Shield"):
        return 640
    if base_name == "PL_PEZ_Slot_Doubler":
        return 720
    if base_name == "PL_PEZ_Door_Panel":
        return 600
    if base_name == "AX_EngineBay_Thermal_Shield":
        return 450
    if base_name == "AX_HSR_Bottom_Rim":
        return 450
    if base_name == "AX_SQD_Cover_Door":
        return 320
    if re.match(r"^Ship_Fwd_Flap_[RL]_Hinge_Actuators$", base_name):
        return 280
    if re.match(r"^Ship_AftFlap_GapSeal_[RL]$", base_name):
        return 360
    if re.match(r".*_TPS_Leeward_Patch_[RL]$", base_name):
        return 260
    return 240


def _decimate_export_set(export_objs: List[bpy.types.Object], max_tris_target: int, is_full_ship: bool) -> int:
    """Reduce la geometría al presupuesto WebGL conservando detalles críticos (RVac, anillos, TPS, decals S43 y flaps)."""
    for ob in export_objs:
        base_name = _strip_exp_prefix(ob.name)
        tris = _mesh_tri_count(ob.data)
        if tris <= 300 or _is_protected_mesh(base_name, tris, is_full_ship):
            continue
        floor_t = _min_tris_floor(base_name, is_full_ship)
        if base_name == "NC_TPS_Shield" and tris > 3500:
            _apply_decimate_dissolve(ob, 2.5)
            cur_t = _mesh_tri_count(ob.data)
            if cur_t > 2400:
                _apply_decimate_collapse(ob, max(0.18, floor_t / cur_t) if is_full_ship else 0.45)
        elif re.match(r"^Ship_Raptor3_RVac_\d+$", base_name) and tris > 3500:
            if is_full_ship:
                _decimate_raptor_by_material(ob, is_rvac=True)
            else:
                _apply_decimate_collapse(ob, 0.70)
        elif re.match(r"^Ship_Raptor3_SL_\d+$", base_name) and tris > 1800:
            if is_full_ship:
                _decimate_raptor_by_material(ob, is_rvac=False)
            else:
                _apply_decimate_collapse(ob, 0.70)
        elif re.match(r".*_Ring_R\d{2}$", base_name) and tris > 950:
            if is_full_ship:
                _apply_decimate_dissolve(ob, 2.5)
            else:
                _apply_decimate_collapse(ob, 0.65)
        elif re.match(r"^NC_Cone_Course_0\d$", base_name) and tris > 1500:
            _apply_decimate_collapse(ob, 0.22 if is_full_ship else 0.45)
        elif base_name == "NC_Nose_Cap" and tris > 1500:
            _apply_decimate_collapse(ob, 0.16 if is_full_ship else 0.45)
        elif base_name.endswith("_TPS_Shield") and tris > 1500:
            # Disolver filas coplanares a lo largo de Z manteniendo los 64 segmentos radiales
            _apply_decimate_dissolve(ob, 3.0)
        elif base_name == "PL_PEZ_Slot_Doubler" and tris > 1200:
            _apply_decimate_collapse(ob, 0.36 if is_full_ship else 0.65)
        elif base_name == "PL_PEZ_Door_Panel" and tris > 1200:
            _apply_decimate_collapse(ob, 0.30 if is_full_ship else 0.60)
        elif tris > 2000:
            _apply_decimate_collapse(ob, max(0.30, floor_t / tris))
        elif tris > 1000 and is_full_ship:
            _apply_decimate_collapse(ob, max(0.35, floor_t / tris))
        elif tris > 500 and is_full_ship:
            _apply_decimate_collapse(ob, max(0.45, floor_t / tris))

    total_tris = sum(_mesh_tri_count(o.data) for o in export_objs)
    stalled = set()
    # Bucle adaptativo garantizando total_tris <= max_tris_target sin perforar los suelos mínimos
    for _ in range(60):
        if total_tris <= max_tris_target:
            break
        candidates = []
        for o in export_objs:
            if o.name in stalled:
                continue
            base_name = _strip_exp_prefix(o.name)
            if is_full_ship and re.match(r"^Ship_Raptor3_(RVac|SL)_\d+$", base_name):
                continue
            cur_t = _mesh_tri_count(o.data)
            if _is_protected_mesh(base_name, cur_t, is_full_ship):
                continue
            floor_t = _min_tris_floor(base_name, is_full_ship)
            if cur_t > int(floor_t * 1.05):
                candidates.append((cur_t - floor_t, cur_t, floor_t, o))
        if not candidates:
            break
        candidates.sort(key=lambda item: item[0], reverse=True)
        for _headroom, before_t, floor_t, ob in candidates[:12]:
            target_ratio = max(0.72, floor_t / max(1, before_t))
            if target_ratio >= 0.97:
                stalled.add(ob.name)
                continue
            _apply_decimate_collapse(ob, target_ratio)
            after_t = _mesh_tri_count(ob.data)
            if after_t >= before_t * 0.96 or after_t <= floor_t:
                stalled.add(ob.name)
            total_tris = sum(_mesh_tri_count(o.data) for o in export_objs)
            if total_tris <= max_tris_target:
                break

    for ob in export_objs:
        _clean_mesh_for_webgl(ob)

    return sum(_mesh_tri_count(o.data) for o in export_objs)


def _clone_objects_baked(
    src_objs: Sequence[bpy.types.Object],
    world_mats: Dict[str, Matrix],
    exp_coll: bpy.types.Collection,
    fallback_mat: bpy.types.Material,
) -> List[bpy.types.Object]:
    """Clona cada objeto con su malla única y transformada al espacio mundo de Frame 1."""
    clones: List[bpy.types.Object] = []
    for ob in src_objs:
        if ob is None or ob.type != "MESH" or ob.data is None:
            continue
        me = ob.data.copy()
        me.name = f"ExpMesh_{ob.name}"
        if me.animation_data:
            me.animation_data_clear()
        mw = world_mats.get(ob.name, ob.matrix_world)
        me.transform(mw)
        me.update()
        if len(me.materials) == 0:
            me.materials.append(fallback_mat)
        c_ob = bpy.data.objects.new(f"Exp_{ob.name}", me)
        exp_coll.objects.link(c_ob)
        clones.append(c_ob)
    return clones


def _objects_bounds(objs: Sequence[bpy.types.Object]) -> Tuple[Vector, Vector]:
    mins = [float("inf"), float("inf"), float("inf")]
    maxs = [float("-inf"), float("-inf"), float("-inf")]
    for ob in objs:
        for v in ob.data.vertices:
            co = ob.matrix_world @ v.co
            if co.x < mins[0]: mins[0] = co.x
            if co.y < mins[1]: mins[1] = co.y
            if co.z < mins[2]: mins[2] = co.z
            if co.x > maxs[0]: maxs[0] = co.x
            if co.y > maxs[1]: maxs[1] = co.y
            if co.z > maxs[2]: maxs[2] = co.z
    return Vector(mins), Vector(maxs)


def _shift_meshes(objs: Sequence[bpy.types.Object], delta: Vector) -> None:
    if delta.length < 1e-7:
        return
    t_mat = Matrix.Translation(delta)
    for ob in objs:
        ob.data.transform(t_mat)
        ob.data.update()


def _ground_and_center(objs: Sequence[bpy.types.Object], center_xy: bool = False) -> Tuple[Vector, Vector]:
    bmin, bmax = _objects_bounds(objs)
    dx = -0.5 * (bmin.x + bmax.x) if center_xy else 0.0
    dy = -0.5 * (bmin.y + bmax.y) if center_xy else 0.0
    dz = -bmin.z
    _shift_meshes(objs, Vector((dx, dy, dz)))
    return _objects_bounds(objs)


def _export_collection_to_glb(
    exp_coll: bpy.types.Collection,
    out_path: Path,
) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for ob in exp_coll.objects:
        ob.select_set(True)
    if exp_coll.objects:
        bpy.context.view_layer.objects.active = exp_coll.objects[0]

    bpy.ops.export_scene.gltf(
        filepath=str(out_path),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_materials="EXPORT",
        export_cameras=False,
        export_lights=False,
        export_animations=False,
    )


def _clear_export_collection(exp_coll: bpy.types.Collection) -> None:
    for ob in list(exp_coll.objects):
        me = ob.data
        bpy.data.objects.remove(ob, do_unlink=True)
        if me is not None and me.users == 0:
            bpy.data.meshes.remove(me)


def _load_validar_glb():
    spec = importlib.util.spec_from_file_location("validar_glb", str(VALIDAR_GLB_PATH))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _audit_exported_glb(glb_path: Path, validar_mod, is_full_ship: bool) -> dict:
    res = validar_mod.inspect_glb(glb_path, max_triangles=60000)
    if res["status"] != "OK" or res["triangles"] >= 60000:
        raise RuntimeError(f"validar_glb fallo en {glb_path.name}: {res}")

    raw = glb_path.read_bytes()
    chunk_len, chunk_type = struct.unpack_from("<II", raw, 12)
    assert chunk_type == 0x4E4F534A
    gltf = json.loads(raw[20 : 20 + chunk_len].decode("utf-8"))

    mats = gltf.get("materials", [])
    if not mats:
        raise RuntimeError(f"Sin materiales glTF en {glb_path.name}")
    for m in mats:
        pbr = m.get("pbrMetallicRoughness", {})
        met = pbr.get("metallicFactor", 1.0)
        rgh = pbr.get("roughnessFactor", 1.0)
        if met > 0.50 or rgh < 0.35:
            raise RuntimeError(f"PBR fuera de Perfil A en {glb_path.name} ({m.get('name')}): M={met}, R={rgh}")

    nodes = gltf.get("nodes", [])
    meshes = gltf.get("meshes", [])
    accessors = gltf.get("accessors", [])
    ymin, ymax = float("inf"), float("-inf")
    for nd in nodes:
        if "mesh" not in nd:
            continue
        t = nd.get("translation", [0.0, 0.0, 0.0])
        for prim in meshes[nd["mesh"]].get("primitives", []):
            pos_i = prim.get("attributes", {}).get("POSITION")
            if pos_i is not None:
                acc = accessors[pos_i]
                if "min" in acc and "max" in acc:
                    ymin = min(ymin, acc["min"][1] + t[1])
                    ymax = max(ymax, acc["max"][1] + t[1])
    height_y = ymax - ymin
    if is_full_ship and (abs(height_y - 52.105) > 0.20 or abs(ymin) > 0.25):
        raise RuntimeError(f"Altura Y-up incorrecta en {glb_path.name}: H={height_y:.3f}, ymin={ymin:.3f}")
    if glb_path.name == "part_ship_nosecone.glb" and height_y < 12.0:
        raise RuntimeError(f"Altura nosecone < 12m: {height_y:.3f}")
    return {"tris": res["triangles"], "mats": len(mats), "y_min": round(ymin, 4), "height_y": round(height_y, 4)}


def export_all_ship_glbs(blend_path: Path, models_dir: Path, max_tris_target: int) -> None:
    if not blend_path.is_file():
        raise FileNotFoundError(f"No existe el maestro Perfil B: {blend_path}")

    with tempfile.TemporaryDirectory(prefix="ship_v3_webgl_") as tmpdir:
        tmp_blend = Path(tmpdir) / blend_path.name
        shutil.copy2(blend_path, tmp_blend)
        bpy.ops.wm.open_mainfile(filepath=str(tmp_blend), load_ui=False)

        scene = bpy.context.scene
        scene.frame_set(1)
        bpy.context.view_layer.update()

        # Capturar matrices mundo neutrales en Frame 1 antes de limpiar animación
        deps = bpy.context.evaluated_depsgraph_get()
        world_mats: Dict[str, Matrix] = {}
        for ob in bpy.data.objects:
            if ob.type == "MESH":
                world_mats[ob.name] = ob.evaluated_get(deps).matrix_world.copy()

        flatten_materials_for_webgl()
        fallback_mat = bpy.data.materials.get("SH_Steel_304L_A") or bpy.data.materials.new("WebGL_Fallback")

        ship_coll = bpy.data.collections.get("01_SHIP_V3_MODULAR")
        lib_coll = bpy.data.collections.get("00_ASSET_LIBRARY")
        lib_objs = set(lib_coll.all_objects) if lib_coll else set()

        all_ship_meshes = [
            o for o in (ship_coll.all_objects if ship_coll else scene.objects)
            if o.type == "MESH" and not o.hide_render and o not in lib_objs
        ]
        by_name = {o.name: o for o in all_ship_meshes}

        def _coll_meshes(coll_name: str, exclude_interior: bool = True) -> List[bpy.types.Object]:
            col = bpy.data.collections.get(coll_name)
            if col is None:
                return []
            out = []
            for o in col.all_objects:
                if o.type == "MESH" and not o.hide_render and o not in lib_objs:
                    if exclude_interior and _is_excluded_exterior(o.name):
                        continue
                    out.append(o)
            return out

        def _by_prefixes(prefixes: Sequence[str]) -> List[bpy.types.Object]:
            return [
                o for o in all_ship_meshes
                if any(o.name.startswith(p) for p in prefixes)
            ]

        def _by_names(names: Sequence[str]) -> List[bpy.types.Object]:
            return [by_name[n] for n in names if n in by_name]

        exp_coll = bpy.data.collections.new("_WEBGL_EXPORT_TMP")
        scene.collection.children.link(exp_coll)

        assets = [
            (
                "vehicles/ship_v3_full.glb",
                True,
                False,
                False,
                lambda: [o for o in all_ship_meshes if not _is_excluded_full_ship(o.name)],
            ),
            (
                "vehicle_parts/part_barrel_4ring.glb",
                False,
                False,
                False,
                lambda: _by_names([
                    "A3_Ring_R05", "A3_Ring_R06", "A3_Ring_R07", "A3_Ring_R08",
                    "A3_Weld_R05_R06", "A3_Weld_R06_R07", "A3_Weld_R07_R08",
                    "A3_WaveWeld_R05", "A3_WaveWeld_R06", "A3_WaveWeld_R07", "A3_WaveWeld_R08",
                    "A3_Internal_Stringers_64x",
                ]),
            ),
            (
                "vehicle_parts/part_ship_nosecone.glb",
                False,
                False,
                False,
                lambda: _coll_meshes("SHIP_MOD_07_NC", exclude_interior=True)
                + _coll_meshes("SHIP_MOD_06_PL", exclude_interior=True),
            ),
            (
                "vehicle_parts/part_fwd_dome.glb",
                False,
                False,
                False,
                lambda: _by_names([
                    "FX_Forward_Dome_304L", "FX_Forward_Dome_YRing",
                    "FX_ForwardDome_MiniStringers", "FX_ForwardDome_WeldBelt_Band",
                    "FX_Header_LOX_DomeCollar", "FX_Header_CH4_DomeCollar",
                    "FX_GCH4_Center_Port",
                ]),
            ),
            (
                "vehicle_parts/part_common_dome.glb",
                False,
                False,
                False,
                lambda: _by_names([
                    "CX_Ring_R12", "CX_Ring_R13", "CX_Ring_R14",
                    "CX_Weld_R12_R13", "CX_Weld_R13_R14",
                    "CX_Common_Dome_304L", "CX_Common_Dome_YRing",
                    "CX_CommonDome_MiniStringers", "CX_CommonDome_WeldBelt_Band",
                    "CX_CH4_Sump_CenterSL", "CX_CH4_Sump_Bellmouth",
                    "CX_CH4_Downcomer_RVac_1", "CX_CH4_Downcomer_RVac_2", "CX_CH4_Downcomer_RVac_3",
                    "CX_CH4_Bellmouth_RVac_1", "CX_CH4_Bellmouth_RVac_2", "CX_CH4_Bellmouth_RVac_3",
                ]),
            ),
            (
                "vehicle_parts/part_ship_aft_thrust_puck.glb",
                False,
                False,
                False,
                lambda: _by_names([
                    "AX_Ring_R01", "AX_Ring_R02", "AX_Ring_R03",
                    "AX_Weld_R01_R02", "AX_Weld_R02_R03",
                    "AX_Aft_Dome_304L", "AX_Aft_Dome_YRing",
                    "AX_Weld_AftDome_Belt", "AX_MiniStringer_WeldBelt",
                    "AX_Thrust_Puck_Core", "AX_EngineBay_Thermal_Shield",
                    "AX_Internal_Stringers_72x",
                    "AX_Compression_Ring_1", "AX_Compression_Ring_2", "AX_Compression_Ring_3",
                    "AX_RVac_Spider_Mount_1", "AX_RVac_Spider_Mount_2", "AX_RVac_Spider_Mount_3",
                    "AX_RVac_Mount_Collar_1", "AX_RVac_Mount_Collar_2", "AX_RVac_Mount_Collar_3",
                    "AX_SL_Mount_Boss_1", "AX_SL_Mount_Boss_2", "AX_SL_Mount_Boss_3",
                    "AX_HSR_Bottom_Rim",
                    "AX_HSR_Clamp_Lug_1", "AX_HSR_Clamp_Lug_2", "AX_HSR_Clamp_Lug_3",
                    "AX_HSR_Clamp_Lug_4", "AX_HSR_Clamp_Lug_5", "AX_HSR_Clamp_Lug_6",
                    "AX_Service_Panel_Lower", "AX_SQD_Cover_Pivot",
                ]) + _by_prefixes(["AX_SQD_", "AX_Skirt_VentSlot_"]),
            ),
            (
                "vehicle_parts/part_ship_flaps_set.glb",
                False,
                True,
                True,
                lambda: _by_names([
                    "Ship_Aft_Flap_L", "Ship_Aft_Flap_R",
                    "Ship_Fwd_Flap_L", "Ship_Fwd_Flap_R",
                ]),
            ),
            (
                "vehicle_parts/part_raptor_engine.glb",
                False,
                True,
                False,
                lambda: _by_names(["Ship_Raptor3_RVac_01"]),
            ),
        ]

        validar_mod = _load_validar_glb()
        print("=" * 88)
        print("EXPORTANDO PERFIL A WEBGL (.glb) PARA STARSHIP V3")
        print("=" * 88)

        for rel_path, is_full_ship, center_xy, layout_flaps, pick_fn in assets:
            _clear_export_collection(exp_coll)
            src_list = list(dict.fromkeys(pick_fn()))
            if not src_list:
                raise RuntimeError(f"Lista de objetos vacía para {rel_path}")

            clones = _clone_objects_baked(src_list, world_mats, exp_coll, fallback_mat)
            if layout_flaps:
                # Reorganizar los 4 flaps en kit compacto vertical en Z_min=0
                x_cursor = -3.6
                for c_ob in clones:
                    bmin_f, bmax_f = _objects_bounds([c_ob])
                    cx_f = 0.5 * (bmin_f.x + bmax_f.x)
                    cy_f = 0.5 * (bmin_f.y + bmax_f.y)
                    w_f = max(1.2, bmax_f.x - bmin_f.x)
                    _shift_meshes([c_ob], Vector((x_cursor - cx_f, -cy_f, -bmin_f.z)))
                    x_cursor += w_f + 0.6
                _ground_and_center(clones, center_xy=True)
            else:
                _ground_and_center(clones, center_xy=center_xy)

            total_tris = _decimate_export_set(clones, max_tris_target=max_tris_target, is_full_ship=is_full_ship)
            out_file = models_dir / rel_path
            _export_collection_to_glb(exp_coll, out_file)
            audit = _audit_exported_glb(out_file, validar_mod, is_full_ship=is_full_ship)
            print(
                f"[GLB OK] {rel_path:<42} | Tris:{audit['tris']:6d} (eval:{total_tris:6d}) | "
                f"Mats:{audit['mats']:2d} | Y_min:{audit['y_min']:+.4f} | H_Y:{audit['height_y']:6.3f} m"
            )

        _clear_export_collection(exp_coll)
        print("=" * 88)
        print("EXPORTACION PERFIL A COMPLETA (8/8 .glb VALIDADOS).")


def main() -> None:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--blend",
        type=Path,
        default=Path(cp.STARBASE_DIR) / "ship_v3_modular.blend",
        help="Ruta al maestro Perfil B ship_v3_modular.blend",
    )
    ap.add_argument(
        "--models-dir",
        type=Path,
        default=Path(cp.STARBASE_MODELS_DIR),
        help="Directorio raíz de modelos WebGL (web_simulador/models/starbase)",
    )
    ap.add_argument(
        "--max-tris",
        type=int,
        default=54000,
        help="Presupuesto objetivo de triángulos por activo (< 60,000 obligatorio)",
    )
    args = ap.parse_args(argv)
    export_all_ship_glbs(args.blend, args.models_dir, max_tris_target=min(args.max_tris, 58000))


if __name__ == "__main__":
    main()
