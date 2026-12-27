#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verify_ship_v3_e2e.py
=====================
Opaque-box, requirement-driven, non-destructive E2E verification suite for
Starship V3 Hero Modular Rebuild (S43 / Flights 15-16).

Works both:
  1. Inside Blender 5.1.2:
     blender.exe --background --factory-startup --python-exit-code 1 --python verify_ship_v3_e2e.py -- --tier all
  2. Standalone Python (auto-launches Blender 5.1.2 for Blender-backed tiers 1-3,
     or executes pure-Python Tier 4 directly):
     python verify_ship_v3_e2e.py --tier all
"""

from __future__ import annotations

import argparse
import ast
import contextlib
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

try:
    import bpy  # type: ignore
    import bmesh  # type: ignore
    from mathutils import Matrix, Vector  # type: ignore
    from mathutils.bvhtree import BVHTree  # type: ignore
    IN_BLENDER = True
except ImportError:
    IN_BLENDER = False

try:
    import numpy as np  # type: ignore
    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False

SCRIPTS_STARBASE_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_STARBASE_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_STARBASE_DIR))

import config_paths  # noqa: E402

PROJECT_ROOT = Path(config_paths.PROJECT_ROOT)
STARBASE_DIR = Path(config_paths.STARBASE_DIR)
ARCHIVO_DIR = Path(config_paths.ARCHIVO_DIR)
DOSSIERS_DIR = Path(config_paths.DOSSIERS_DIR)
STARBASE_MODELS_DIR = Path(config_paths.STARBASE_MODELS_DIR)
SPACEX_EPISODES_ROOT = Path(config_paths.SPACEX_EPISODES_ROOT)

VALIDAR_GLB_PY = PROJECT_ROOT / ".agents" / "skills" / "starbase-3d-pipeline" / "scripts" / "validar_glb.py"
VERIFY_HERO_PY = STARBASE_DIR / "scripts" / "video_production" / "verify_hero_pipeline.py"
RENDER_AUDIT_PY = Path(__file__).resolve().parent / "render_ship_v3_audit_8x.py"

R_OUT = 4.500
RING_H = 1.8288
MODULE_SEAMS = [
    ("SHIP_MOD_01_AX_Root", "SHIP_MOD_01_AX", 0.0000),
    ("SHIP_MOD_02_A3_Root", "SHIP_MOD_02_A3", 7.3152),
    ("SHIP_MOD_03_A2_Root", "SHIP_MOD_03_A2", 14.6304),
    ("SHIP_MOD_04_CX_Root", "SHIP_MOD_04_CX", 20.1168),
    ("SHIP_MOD_05_FX_Root", "SHIP_MOD_05_FX", 25.6032),
    ("SHIP_MOD_06_PL_Root", "SHIP_MOD_06_PL", 32.9184),
    ("SHIP_MOD_07_NC_Root", "SHIP_MOD_07_NC", 38.4048),
]

REQUIRED_RIG_PROPS = [
    "BellyFlop_AllFlaps",
    "Gimbal_Pitch_Deg",
    "Gimbal_Yaw_Deg",
    "PEZ_Door_Open",
    "SQD_Door_Open",
    "Starlink_Eject_Progress",
    "Throttle_SL3",
    "Throttle_RVac3",
    "Cryo_Frost",
    "Reentry_Soot",
    "Reentry_Glow",
]

REQUIRED_AUDIT_RENDERS = [
    "01_leeward_full.png",
    "02_windward_tps_hex.png",
    "03_aft_engines_skirt_closeup.png",
    "04_catch_fittings_closeup.png",
    "05_pez_inward_door_starlink.png",
    "06_xray_4_downcomers_lox.png",
    "07_xray_nosecone_headers.png",
    "08_exploded_modular_s43.png",
    "09_flank_plus_x_full.png",
    "10_flank_minus_x_full.png",
    "11_three_quarter_hero.png",
    "12_sqd_raceways_aft_rcs_closeup.png",
    "13_fwd_flaps_hinges_closeup.png",
    "14_aft_flaps_hinges_closeup.png",
]

REQUIRED_SHIP_GLBS = [
    ("ship_v3_full", "vehicles/ship_v3_full.glb", True),
    ("part_barrel_4ring", "vehicle_parts/part_barrel_4ring.glb", False),
    ("part_ship_nosecone", "vehicle_parts/part_ship_nosecone.glb", False),
    ("part_fwd_dome", "vehicle_parts/part_fwd_dome.glb", False),
    ("part_common_dome", "vehicle_parts/part_common_dome.glb", False),
    ("part_ship_aft_thrust_puck", "vehicle_parts/part_ship_aft_thrust_puck.glb", False),
    ("part_ship_flaps_set", "vehicle_parts/part_ship_flaps_set.glb", False),
    ("part_raptor_engine", "vehicle_parts/part_raptor_engine.glb", False),
]


@dataclass
class CheckResult:
    tier: int
    check_id: str
    passed: bool
    detail: str
    metrics: Dict[str, Any]


class SuiteRecorder:
    def __init__(self) -> None:
        self.results: List[CheckResult] = []

    def record(
        self,
        tier: int,
        check_id: str,
        passed: bool,
        detail: str,
        metrics: Optional[Dict[str, Any]] = None,
    ) -> None:
        res = CheckResult(
            tier=tier,
            check_id=check_id,
            passed=bool(passed),
            detail=detail,
            metrics=metrics or {},
        )
        self.results.append(res)
        tag = "PASS" if res.passed else "FAIL"
        print(f"[T{tier}][{tag}] {check_id}: {detail}")

    @property
    def all_passed(self) -> bool:
        return len(self.results) > 0 and all(r.passed for r in self.results)

    def to_dict(self) -> Dict[str, Any]:
        passed_n = sum(1 for r in self.results if r.passed)
        failed_n = len(self.results) - passed_n
        return {
            "status": "PASS" if self.all_passed else "FAIL",
            "total": len(self.results),
            "passed": passed_n,
            "failed": failed_n,
            "checks": [asdict(r) for r in self.results],
        }


def find_blender_executable() -> Path:
    env_bin = os.environ.get("BLENDER_BIN")
    if env_bin and Path(env_bin).is_file():
        return Path(env_bin)
    which_bin = shutil.which("blender")
    if which_bin and Path(which_bin).is_file():
        return Path(which_bin)
    candidates = [
        Path(r"C:\Program Files\Blender Foundation\Blender 5.1\blender.exe"),
        Path(r"C:\Program Files\Blender Foundation\Blender 5.0\blender.exe"),
    ]
    for c in candidates:
        if c.is_file():
            return c
    bf_root = Path(r"C:\Program Files\Blender Foundation")
    if bf_root.is_dir():
        found = sorted(bf_root.glob("Blender*/blender.exe"), reverse=True)
        if found:
            return found[0]
    raise FileNotFoundError("Could not locate Blender 5.1.2 executable.")


def find_python_executable() -> str:
    if not IN_BLENDER:
        return sys.executable
    py = shutil.which("python")
    if py:
        return py
    prefix_py = Path(sys.prefix) / "bin" / "python.exe"
    if prefix_py.is_file():
        return str(prefix_py)
    return sys.executable


@contextlib.contextmanager
def open_blend_readonly(blend_path: Path, copy_on_read: bool):
    if not blend_path.is_file():
        raise FileNotFoundError(f"Blend file not found: {blend_path}")
    if copy_on_read:
        with tempfile.TemporaryDirectory(prefix="ship_v3_e2e_blend_") as tmpdir:
            tmp_blend = Path(tmpdir) / blend_path.name
            shutil.copy2(blend_path, tmp_blend)
            bpy.ops.wm.open_mainfile(filepath=str(tmp_blend), load_ui=False)
            try:
                yield tmp_blend
            finally:
                bpy.ops.wm.read_factory_settings(use_empty=True)
    else:
        bpy.ops.wm.open_mainfile(filepath=str(blend_path), load_ui=False)
        try:
            yield blend_path
        finally:
            bpy.ops.wm.read_factory_settings(use_empty=True)


def get_ship_collection_meshes() -> List[Any]:
    ship_coll = bpy.data.collections.get("01_SHIP_V3_MODULAR")
    lib_coll = bpy.data.collections.get("00_ASSET_LIBRARY")
    lib_objs = set(lib_coll.all_objects) if lib_coll else set()
    if ship_coll:
        objs = list(ship_coll.all_objects)
    else:
        objs = list(bpy.context.scene.objects)
    return [
        o for o in objs
        if o.type == "MESH" and not o.hide_render and o not in lib_objs
    ]


def _expand_mesh_objects(objs: Sequence[Any]) -> List[Any]:
    out = []
    seen = set()
    stack = list(objs)
    while stack:
        ob = stack.pop(0)
        if ob is None or ob.name in seen:
            continue
        seen.add(ob.name)
        if ob.type == "MESH":
            out.append(ob)
        else:
            stack.extend(list(ob.children))
    return out


def get_eval_world_bounds(
    objs: Sequence[Any],
    depsgraph: Any,
    rel_inv: Optional[Any] = None,
) -> Tuple[Vector, Vector]:
    mins = [float("inf"), float("inf"), float("inf")]
    maxs = [float("-inf"), float("-inf"), float("-inf")]
    mesh_objs = _expand_mesh_objects(objs)
    targets = mesh_objs if mesh_objs else [o for o in objs if o is not None]
    for ob in targets:
        ob_eval = ob.evaluated_get(depsgraph)
        mat = ob_eval.matrix_world if rel_inv is None else (rel_inv @ ob_eval.matrix_world)
        if ob.type == "MESH":
            me = ob_eval.to_mesh()
            try:
                if len(me.vertices) > 0:
                    for v in me.vertices:
                        p = mat @ v.co
                        if p.x < mins[0]: mins[0] = p.x
                        if p.y < mins[1]: mins[1] = p.y
                        if p.z < mins[2]: mins[2] = p.z
                        if p.x > maxs[0]: maxs[0] = p.x
                        if p.y > maxs[1]: maxs[1] = p.y
                        if p.z > maxs[2]: maxs[2] = p.z
                else:
                    for corner in ob_eval.bound_box:
                        p = mat @ Vector(corner)
                        if p.x < mins[0]: mins[0] = p.x
                        if p.y < mins[1]: mins[1] = p.y
                        if p.z < mins[2]: mins[2] = p.z
                        if p.x > maxs[0]: maxs[0] = p.x
                        if p.y > maxs[1]: maxs[1] = p.y
                        if p.z > maxs[2]: maxs[2] = p.z
            finally:
                ob_eval.to_mesh_clear()
        else:
            for corner in ob_eval.bound_box:
                p = mat @ Vector(corner)
                if p.x < mins[0]: mins[0] = p.x
                if p.y < mins[1]: mins[1] = p.y
                if p.z < mins[2]: mins[2] = p.z
                if p.x > maxs[0]: maxs[0] = p.x
                if p.y > maxs[1]: maxs[1] = p.y
                if p.z > maxs[2]: maxs[2] = p.z
    return Vector(mins), Vector(maxs)


def get_eval_world_verts(ob: Any, depsgraph: Any, rel_inv: Optional[Any] = None) -> List[Vector]:
    verts: List[Vector] = []
    for mob in _expand_mesh_objects([ob]):
        ob_eval = mob.evaluated_get(depsgraph)
        mat = ob_eval.matrix_world if rel_inv is None else (rel_inv @ ob_eval.matrix_world)
        me = ob_eval.to_mesh()
        try:
            verts.extend(mat @ v.co for v in me.vertices)
        finally:
            ob_eval.to_mesh_clear()
    return verts


def angle_deg_xy(x: float, y: float) -> float:
    return math.degrees(math.atan2(y, x)) % 360.0


def match_angle_set(
    measured_degs: Sequence[float],
    expected_degs: Sequence[float],
    tol_deg: float = 2.0,
) -> Tuple[bool, List[Tuple[float, float, float]]]:
    if len(measured_degs) != len(expected_degs):
        return False, []
    remaining = list(expected_degs)
    matches = []
    for m in measured_degs:
        best_i = None
        best_d = 999.0
        for i, e in enumerate(remaining):
            d = abs(((m - e + 180.0) % 360.0) - 180.0)
            if d < best_d:
                best_d = d
                best_i = i
        if best_i is None or best_d > tol_deg:
            matches.append((m, remaining[best_i] if best_i is not None else -1.0, best_d))
            return False, matches
        matches.append((m, remaining.pop(best_i), best_d))
    return True, matches


# ==============================================================================
# Socket-identity Shader Evaluator (for SH_Steel_304L_A / B)
# ==============================================================================

def _to_float(val: Any) -> float:
    if isinstance(val, (int, float)):
        return float(val)
    if hasattr(val, "__len__"):
        vals = list(val)
        if len(vals) >= 3:
            return 0.2126 * float(vals[0]) + 0.7152 * float(vals[1]) + 0.0722 * float(vals[2])
        if len(vals) >= 1:
            return float(vals[0])
    return 0.0


def _to_vec3(val: Any) -> Tuple[float, float, float]:
    if isinstance(val, (int, float)):
        v = float(val)
        return (v, v, v)
    vals = list(val)
    if len(vals) >= 3:
        return (float(vals[0]), float(vals[1]), float(vals[2]))
    if len(vals) == 2:
        return (float(vals[0]), float(vals[1]), 0.0)
    if len(vals) == 1:
        v = float(vals[0])
        return (v, v, v)
    return (0.0, 0.0, 0.0)


def _eval_color_ramp(node: Any, fac: float) -> Tuple[float, float, float]:
    elems = sorted(node.color_ramp.elements, key=lambda e: e.position)
    if not elems:
        return (0.0, 0.0, 0.0)
    fac = max(0.0, min(1.0, fac))
    if fac <= elems[0].position:
        c = elems[0].color
        return (float(c[0]), float(c[1]), float(c[2]))
    if fac >= elems[-1].position:
        c = elems[-1].color
        return (float(c[0]), float(c[1]), float(c[2]))
    for i in range(len(elems) - 1):
        p0, p1 = elems[i].position, elems[i + 1].position
        if p0 <= fac <= p1:
            t = 0.0 if p1 == p0 else (fac - p0) / (p1 - p0)
            c0, c1 = elems[i].color, elems[i + 1].color
            return (
                float(c0[0] + (c1[0] - c0[0]) * t),
                float(c0[1] + (c1[1] - c0[1]) * t),
                float(c0[2] + (c1[2] - c0[2]) * t),
            )
    c = elems[-1].color
    return (float(c[0]), float(c[1]), float(c[2]))


def _blend_rgb_channel(blend_type: str, fac: float, c1: float, c2: float) -> float:
    tm = 1.0 - fac
    if blend_type == "MIX":
        return tm * c1 + fac * c2
    if blend_type == "MULTIPLY":
        return c1 * (tm + fac * c2)
    if blend_type == "ADD":
        return c1 + fac * c2
    if blend_type == "SUBTRACT":
        return c1 - fac * c2
    if blend_type == "SCREEN":
        return 1.0 - (tm + fac * (1.0 - c2)) * (1.0 - c1)
    if blend_type == "DARKEN":
        return tm * c1 + fac * min(c1, c2)
    if blend_type == "LIGHTEN":
        return tm * c1 + fac * max(c1, c2)
    if blend_type == "DIFFERENCE":
        return tm * c1 + fac * abs(c1 - c2)
    if blend_type == "DIVIDE":
        return tm * c1 + fac * (c1 / c2 if abs(c2) > 1e-12 else 0.0)
    if blend_type == "BURN":
        tmp = tm + fac * c2
        if tmp <= 0.0:
            return 0.0
        return max(0.0, 1.0 - (1.0 - c1) / tmp)
    if blend_type == "DODGE":
        if c1 == 0.0:
            return 0.0
        tmp = 1.0 - fac * c2
        if tmp <= 0.0:
            return 1.0
        return min(1.0, c1 / tmp)
    if blend_type == "OVERLAY":
        ov = 2.0 * c1 * c2 if c1 < 0.5 else 1.0 - 2.0 * (1.0 - c1) * (1.0 - c2)
        return tm * c1 + fac * ov
    if blend_type == "SOFT_LIGHT":
        scr = 1.0 - (1.0 - c1) * (1.0 - c2)
        sl = ((1.0 - c1) * c2 + scr) * c1
        return tm * c1 + fac * sl
    if blend_type == "LINEAR_LIGHT":
        return c1 + fac * (2.0 * c2 - 1.0)
    return tm * c1 + fac * c2


def _eval_mix_rgba(
    blend_type: str,
    fac: float,
    a: Tuple[float, float, float],
    b: Tuple[float, float, float],
    clamp_res: bool,
) -> List[float]:
    out = [_blend_rgb_channel(blend_type, fac, a[i], b[i]) for i in range(3)]
    if clamp_res:
        out = [max(0.0, min(1.0, v)) for v in out]
    return out + [1.0]


def eval_shader_socket(
    nt: Any,
    sock: Any,
    overrides: Dict[str, float],
    obj_random: float = 0.5,
    depth: int = 0,
    group_inputs: Optional[Dict[str, Any]] = None,
) -> Any:
    if depth > 48:
        return getattr(sock, "default_value", 0.0)
    link = next((lk for lk in nt.links if lk.to_socket == sock), None)
    if link is None:
        if hasattr(sock, "default_value"):
            dv = sock.default_value
            return list(dv) if hasattr(dv, "__len__") else float(dv)
        return 0.0

    from_sock = link.from_socket
    node = link.from_node
    ntype = node.type

    if ntype == "GROUP_INPUT" and group_inputs is not None:
        if from_sock.name in group_inputs:
            return group_inputs[from_sock.name]
        return 0.0

    if ntype == "VALUE":
        for key in (node.name, node.label):
            if key in overrides:
                return float(overrides[key])
        return float(node.outputs[0].default_value)

    if ntype == "OBJECT_INFO":
        if from_sock.name == "Random":
            return float(obj_random)
        return 0.5

    if ntype in ("TEX_NOISE", "TEX_VORONOI", "TEX_WAVE", "TEX_MUSGRAVE", "TEX_WHITE_NOISE"):
        if from_sock.name in ("Color", "Position", "Normal"):
            return [0.5, 0.5, 0.5, 1.0]
        return 0.5

    if ntype == "GROUP" and node.node_tree is not None:
        sub_inputs = {
            inp.name: eval_shader_socket(nt, inp, overrides, obj_random, depth + 1, group_inputs)
            for inp in node.inputs
        }
        g_out = next((n for n in node.node_tree.nodes if n.type == "GROUP_OUTPUT"), None)
        if g_out:
            target = next((s for s in g_out.inputs if s.name == from_sock.name), None)
            if target:
                return eval_shader_socket(
                    node.node_tree, target, overrides, obj_random, depth + 1, sub_inputs
                )
        return 0.5

    if ntype == "MIX":
        dt = getattr(node, "data_type", "FLOAT")
        clamp_fac = getattr(node, "clamp_factor", True)
        if dt == "VECTOR" and getattr(node, "factor_mode", "UNIFORM") == "NON_UNIFORM":
            fvec = _to_vec3(eval_shader_socket(nt, node.inputs[1], overrides, obj_random, depth + 1, group_inputs))
            if clamp_fac:
                fvec = tuple(max(0.0, min(1.0, x)) for x in fvec)  # type: ignore[assignment]
            a = _to_vec3(eval_shader_socket(nt, node.inputs[4], overrides, obj_random, depth + 1, group_inputs))
            b = _to_vec3(eval_shader_socket(nt, node.inputs[5], overrides, obj_random, depth + 1, group_inputs))
            return [a[i] * (1.0 - fvec[i]) + b[i] * fvec[i] for i in range(3)]
        fac = _to_float(eval_shader_socket(nt, node.inputs[0], overrides, obj_random, depth + 1, group_inputs))
        if clamp_fac:
            fac = max(0.0, min(1.0, fac))
        if dt == "FLOAT":
            a = _to_float(eval_shader_socket(nt, node.inputs[2], overrides, obj_random, depth + 1, group_inputs))
            b = _to_float(eval_shader_socket(nt, node.inputs[3], overrides, obj_random, depth + 1, group_inputs))
            return a * (1.0 - fac) + b * fac
        if dt == "VECTOR":
            a = _to_vec3(eval_shader_socket(nt, node.inputs[4], overrides, obj_random, depth + 1, group_inputs))
            b = _to_vec3(eval_shader_socket(nt, node.inputs[5], overrides, obj_random, depth + 1, group_inputs))
            return [a[i] * (1.0 - fac) + b[i] * fac for i in range(3)]
        # RGBA
        a = _to_vec3(eval_shader_socket(nt, node.inputs[6], overrides, obj_random, depth + 1, group_inputs))
        b = _to_vec3(eval_shader_socket(nt, node.inputs[7], overrides, obj_random, depth + 1, group_inputs))
        btype = getattr(node, "blend_type", "MIX")
        clamp_res = bool(getattr(node, "clamp_result", False))
        return _eval_mix_rgba(btype, fac, a, b, clamp_res)

    if ntype == "MIX_RGB":
        fac = max(0.0, min(1.0, _to_float(
            eval_shader_socket(nt, node.inputs[0], overrides, obj_random, depth + 1, group_inputs)
        )))
        a = _to_vec3(eval_shader_socket(nt, node.inputs[1], overrides, obj_random, depth + 1, group_inputs))
        b = _to_vec3(eval_shader_socket(nt, node.inputs[2], overrides, obj_random, depth + 1, group_inputs))
        btype = getattr(node, "blend_type", "MIX")
        clamp_res = bool(getattr(node, "use_clamp", False))
        return _eval_mix_rgba(btype, fac, a, b, clamp_res)

    if ntype == "VALTORGB":
        fac = _to_float(eval_shader_socket(nt, node.inputs[0], overrides, obj_random, depth + 1, group_inputs))
        rgb = _eval_color_ramp(node, fac)
        return [rgb[0], rgb[1], rgb[2], 1.0] if from_sock.name == "Color" else 1.0

    if ntype == "MATH":
        op = node.operation
        v0 = _to_float(eval_shader_socket(nt, node.inputs[0], overrides, obj_random, depth + 1, group_inputs))
        v1 = _to_float(eval_shader_socket(nt, node.inputs[1], overrides, obj_random, depth + 1, group_inputs)) if len(node.inputs) > 1 else 0.0
        v2 = _to_float(eval_shader_socket(nt, node.inputs[2], overrides, obj_random, depth + 1, group_inputs)) if len(node.inputs) > 2 else 0.0
        res = v0
        if op == "ADD":
            res = v0 + v1
        elif op == "SUBTRACT":
            res = v0 - v1
        elif op == "MULTIPLY":
            res = v0 * v1
        elif op == "DIVIDE":
            res = v0 / v1 if abs(v1) > 1e-12 else 0.0
        elif op == "MULTIPLY_ADD":
            res = v0 * v1 + v2
        elif op == "POWER":
            res = pow(max(0.0, v0), v1)
        elif op == "MINIMUM":
            res = min(v0, v1)
        elif op == "MAXIMUM":
            res = max(v0, v1)
        elif op == "LESS_THAN":
            res = 1.0 if v0 < v1 else 0.0
        elif op == "GREATER_THAN":
            res = 1.0 if v0 > v1 else 0.0
        elif op == "SMOOTH_MIN":
            res = min(v0, v1)
        elif op == "ABS":
            res = abs(v0)
        if getattr(node, "use_clamp", False):
            res = max(0.0, min(1.0, res))
        return res

    if ntype == "CLAMP":
        val = _to_float(eval_shader_socket(nt, node.inputs[0], overrides, obj_random, depth + 1, group_inputs))
        cmin = _to_float(eval_shader_socket(nt, node.inputs[1], overrides, obj_random, depth + 1, group_inputs))
        cmax = _to_float(eval_shader_socket(nt, node.inputs[2], overrides, obj_random, depth + 1, group_inputs))
        lo, hi = min(cmin, cmax), max(cmin, cmax)
        return max(lo, min(hi, val))

    if ntype == "MAP_RANGE":
        val = _to_float(eval_shader_socket(nt, node.inputs[0], overrides, obj_random, depth + 1, group_inputs))
        fmin = _to_float(eval_shader_socket(nt, node.inputs[1], overrides, obj_random, depth + 1, group_inputs))
        fmax = _to_float(eval_shader_socket(nt, node.inputs[2], overrides, obj_random, depth + 1, group_inputs))
        tmin = _to_float(eval_shader_socket(nt, node.inputs[3], overrides, obj_random, depth + 1, group_inputs))
        tmax = _to_float(eval_shader_socket(nt, node.inputs[4], overrides, obj_random, depth + 1, group_inputs))
        t = 0.0 if abs(fmax - fmin) < 1e-12 else (val - fmin) / (fmax - fmin)
        if getattr(node, "clamp", True):
            t = max(0.0, min(1.0, t))
        return tmin + t * (tmax - tmin)

    if ntype == "COMBINE_COLOR":
        r = _to_float(eval_shader_socket(nt, node.inputs[0], overrides, obj_random, depth + 1, group_inputs))
        g = _to_float(eval_shader_socket(nt, node.inputs[1], overrides, obj_random, depth + 1, group_inputs))
        b = _to_float(eval_shader_socket(nt, node.inputs[2], overrides, obj_random, depth + 1, group_inputs))
        return [r, g, b, 1.0]

    if ntype == "SEPARATE_COLOR":
        rgb = _to_vec3(eval_shader_socket(nt, node.inputs[0], overrides, obj_random, depth + 1, group_inputs))
        idx = {"Red": 0, "Green": 1, "Blue": 2}.get(from_sock.name, 0)
        return rgb[idx]

    if ntype == "RGBTOBW":
        rgb = _to_vec3(eval_shader_socket(nt, node.inputs[0], overrides, obj_random, depth + 1, group_inputs))
        return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]

    if ntype == "HUE_SAT":
        val_scale = _to_float(eval_shader_socket(nt, node.inputs[2], overrides, obj_random, depth + 1, group_inputs))
        fac = _to_float(eval_shader_socket(nt, node.inputs[3], overrides, obj_random, depth + 1, group_inputs))
        col = _to_vec3(eval_shader_socket(nt, node.inputs[4], overrides, obj_random, depth + 1, group_inputs))
        scaled = [c * val_scale for c in col]
        return [col[i] * (1.0 - fac) + scaled[i] * fac for i in range(3)] + [1.0]

    if ntype == "GAMMA":
        col = _to_vec3(eval_shader_socket(nt, node.inputs[0], overrides, obj_random, depth + 1, group_inputs))
        gam = _to_float(eval_shader_socket(nt, node.inputs[1], overrides, obj_random, depth + 1, group_inputs))
        return [pow(max(0.0, c), gam) for c in col] + [1.0]

    if ntype == "BRIGHTCONTRAST":
        col = _to_vec3(eval_shader_socket(nt, node.inputs[0], overrides, obj_random, depth + 1, group_inputs))
        br = _to_float(eval_shader_socket(nt, node.inputs[1], overrides, obj_random, depth + 1, group_inputs))
        return [max(0.0, c + br) for c in col] + [1.0]

    if hasattr(from_sock, "default_value"):
        dv = from_sock.default_value
        return list(dv) if hasattr(dv, "__len__") else float(dv)
    return 0.5


# ==============================================================================
# Tier 1: Feature Coverage
# ==============================================================================

def _check_hex_tps_static_and_fft(rec: SuiteRecorder) -> None:
    mat = bpy.data.materials.get("SH_TPS_Hex_Tiles")
    if mat is None or mat.node_tree is None:
        rec.record(1, "T1.tps_hex_shader_static", False, "SH_TPS_Hex_Tiles missing or has no node_tree.")
        rec.record(1, "T1.tps_hex_shader_fft", False, "Skipped FFT because SH_TPS_Hex_Tiles is missing.")
        return

    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    glow_val = next((n for n in nt.nodes if n.type == "VALUE" and (n.name == "Reentry_Glow" or n.label == "Reentry_Glow")), None)
    tex_images = [n.name for n in nt.nodes if n.type == "TEX_IMAGE"]
    voronois = [n for n in nt.nodes if n.type == "TEX_VORONOI"]

    # Detect un-staggered single-Voronoi square grid anti-pattern
    square_voronoi_antipattern = False
    if len(voronois) == 1:
        vn = voronois[0]
        rand_sock = vn.inputs.get("Randomness")
        vec_sock = vn.inputs.get("Vector")
        rand_val = rand_sock.default_value if (rand_sock and not rand_sock.is_linked) else 1.0
        has_stagger = any(
            n.type == "MATH" and getattr(n, "operation", "") in ("FLOOR", "MODULO", "SNAP", "WRAP", "ROUND")
            for n in nt.nodes
        )
        if rand_val <= 1e-4 and not has_stagger:
            if vec_sock is None or not vec_sock.is_linked or vec_sock.links[0].from_node.type in ("MAPPING", "TEX_COORD"):
                square_voronoi_antipattern = True

    static_ok = (
        bsdf is not None
        and glow_val is not None
        and len(tex_images) == 0
        and not square_voronoi_antipattern
    )
    rec.record(
        1,
        "T1.tps_hex_shader_static",
        static_ok,
        (
            f"BSDF={bsdf is not None}, Reentry_Glow={glow_val is not None}, "
            f"TEX_IMAGE={len(tex_images)}, SquareVoronoiAntiPattern={square_voronoi_antipattern}"
        ),
        {
            "has_bsdf": bsdf is not None,
            "has_reentry_glow": glow_val is not None,
            "tex_image_count": len(tex_images),
            "square_voronoi_antipattern": square_voronoi_antipattern,
        },
    )

    if not HAS_NUMPY:
        rec.record(1, "T1.tps_hex_shader_fft", False, "NumPy unavailable in Blender Python.")
        return

    # Empirical Cycles 256x256 EMIT bake + 2D FFT autocorrelation
    scene = bpy.context.scene
    orig_engine = scene.render.engine
    orig_dev = scene.cycles.device
    orig_samples = scene.cycles.samples
    orig_active = bpy.context.view_layer.objects.active
    orig_sel = [o for o in bpy.context.selected_objects]

    tmp_mat = mat.copy()
    tmp_mat.name = "_E2E_TMP_TPS_BAKE"
    tmp_img = bpy.data.images.new("_E2E_TMP_TPS_IMG", width=256, height=256, alpha=False, float_buffer=True)
    tmp_me = bpy.data.meshes.new("_E2E_TMP_TPS_QUAD")
    tmp_obj = bpy.data.objects.new("_E2E_TMP_TPS_OBJ", tmp_me)

    try:
        bm = bmesh.new()
        v0 = bm.verts.new((0.0, 0.0, 0.0))
        v1 = bm.verts.new((1.0, 0.0, 0.0))
        v2 = bm.verts.new((1.0, 1.0, 0.0))
        v3 = bm.verts.new((0.0, 1.0, 0.0))
        face = bm.faces.new((v0, v1, v2, v3))
        uv_layer = bm.loops.layers.uv.new("UVMap")
        uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
        for loop, uv in zip(face.loops, uvs):
            loop[uv_layer].uv = uv
        bm.to_mesh(tmp_me)
        bm.free()

        scene.collection.objects.link(tmp_obj)
        tmp_obj.data.materials.append(tmp_mat)

        t_nt = tmp_mat.node_tree
        if t_nt.animation_data:
            t_nt.animation_data_clear()
        for n in t_nt.nodes:
            if n.type == "VALUE" and (n.name == "Reentry_Glow" or n.label == "Reentry_Glow"):
                n.outputs[0].default_value = 0.0

        t_bsdf = next((n for n in t_nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        t_out = next((n for n in t_nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
        em = t_nt.nodes.new("ShaderNodeEmission")
        bc_sock = t_bsdf.inputs["Base Color"]
        if bc_sock.is_linked:
            t_nt.links.new(bc_sock.links[0].from_socket, em.inputs["Color"])
        else:
            em.inputs["Color"].default_value = bc_sock.default_value
        for lk in list(t_nt.links):
            if lk.to_socket == t_out.inputs["Surface"]:
                t_nt.links.remove(lk)
        t_nt.links.new(em.outputs["Emission"], t_out.inputs["Surface"])

        tex_n = t_nt.nodes.new("ShaderNodeTexImage")
        tex_n.image = tmp_img
        t_nt.nodes.active = tex_n

        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.samples = 1
        scene.render.bake.use_selected_to_active = False

        bpy.ops.object.select_all(action="DESELECT")
        tmp_obj.select_set(True)
        bpy.context.view_layer.objects.active = tmp_obj
        bpy.ops.object.bake(type="EMIT")

        buf = np.array(tmp_img.pixels[:], dtype=np.float64).reshape((256, 256, 4))
        lum = 0.2126 * buf[:, :, 0] + 0.7152 * buf[:, :, 1] + 0.0722 * buf[:, :, 2]
        z = lum - lum.mean()
        std_val = float(np.std(z))
        if std_val < 1e-5:
            rec.record(1, "T1.tps_hex_shader_fft", False, f"TPS baked Base Color is flat (std={std_val:.6f}).")
        else:
            ac = np.fft.fftshift(np.fft.irfft2(np.abs(np.fft.rfft2(z)) ** 2, s=z.shape))
            center_val = float(ac[128, 128])
            ac = ac / center_val if abs(center_val) > 1e-12 else ac

            # 5x5 local maxima without scipy
            pad = np.pad(ac, 2, mode="constant", constant_values=-1.0)
            is_max = np.ones_like(ac, dtype=bool)
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    if dx == 0 and dy == 0:
                        continue
                    is_max &= ac >= pad[2 + dy : 2 + dy + 256, 2 + dx : 2 + dx + 256]

            yy, xx = np.indices((256, 256))
            dy_c = yy - 128.0
            dx_c = xx - 128.0
            rr = np.hypot(dx_c, dy_c)
            mask = is_max & (rr >= 8.0) & (rr <= 105.0) & (ac > 0.25)
            ys, xs = np.where(mask)
            peaks = []
            for y_i, x_i in zip(ys, xs):
                r_i = float(rr[y_i, x_i])
                a_i = math.degrees(math.atan2(float(y_i - 128), float(x_i - 128))) % 360.0
                v_i = float(ac[y_i, x_i])
                peaks.append((r_i, a_i, v_i))
            peaks.sort(key=lambda p: p[0])

            # Pick fundamental ring around smallest strong peak
            strong = [p for p in peaks if p[2] > 0.30] or peaks
            if not strong:
                rec.record(1, "T1.tps_hex_shader_fft", False, "No periodic autocorrelation peaks found in TPS shader.")
            else:
                r1 = strong[0][0]
                ring = [p for p in strong if 0.80 * r1 <= p[0] <= 1.22 * r1]
                # Deduplicate peaks closer than 15 deg keeping highest ac
                ring.sort(key=lambda p: p[1])
                dedup: List[Tuple[float, float, float]] = []
                for p in ring:
                    if not dedup:
                        dedup.append(p)
                    else:
                        if abs(((p[1] - dedup[-1][1] + 180.0) % 360.0) - 180.0) < 15.0:
                            if p[2] > dedup[-1][2]:
                                dedup[-1] = p
                        else:
                            dedup.append(p)
                if len(dedup) >= 2 and abs(((dedup[0][1] - dedup[-1][1] + 180.0) % 360.0) - 180.0) < 15.0:
                    if dedup[-1][2] > dedup[0][2]:
                        dedup[0] = dedup[-1]
                    dedup.pop()

                angles = sorted(p[1] for p in dedup)
                spacings = [
                    (angles[(i + 1) % len(angles)] - angles[i]) % 360.0
                    for i in range(len(angles))
                ] if len(angles) >= 2 else []
                hex_ok = (len(dedup) == 6) and all(54.0 <= sp <= 66.0 for sp in spacings)
                rec.record(
                    1,
                    "T1.tps_hex_shader_fft",
                    hex_ok,
                    (
                        f"Fundamental ring r1={r1:.1f}px peaks={len(dedup)}, "
                        f"angles={[round(a, 1) for a in angles]}, spacings={[round(s, 1) for s in spacings]}"
                    ),
                    {
                        "r1_px": round(r1, 2),
                        "peak_count": len(dedup),
                        "angles_deg": [round(a, 2) for a in angles],
                        "spacings_deg": [round(s, 2) for s in spacings],
                    },
                )
    finally:
        scene.render.engine = orig_engine
        scene.cycles.device = orig_dev
        scene.cycles.samples = orig_samples
        bpy.ops.object.select_all(action="DESELECT")
        for o in orig_sel:
            if o.name in bpy.data.objects:
                o.select_set(True)
        if orig_active and orig_active.name in bpy.data.objects:
            bpy.context.view_layer.objects.active = orig_active
        if tmp_obj.name in bpy.data.objects:
            bpy.data.objects.remove(tmp_obj, do_unlink=True)
        if tmp_me.name in bpy.data.meshes:
            bpy.data.meshes.remove(tmp_me)
        if tmp_mat.name in bpy.data.materials:
            bpy.data.materials.remove(tmp_mat)
        if tmp_img.name in bpy.data.images:
            bpy.data.images.remove(tmp_img)


def _check_steel_304l_shaders(rec: SuiteRecorder) -> None:
    results = {}
    all_ok = True
    details = []
    for name in ("SH_Steel_304L_A", "SH_Steel_304L_B"):
        mat = bpy.data.materials.get(name)
        if mat is None or mat.node_tree is None:
            all_ok = False
            details.append(f"{name}: missing")
            continue
        nt = mat.node_tree
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            all_ok = False
            details.append(f"{name}: missing BSDF_PRINCIPLED")
            continue
        has_frost = any(n.type == "VALUE" and (n.name == "Cryo_Frost" or n.label == "Cryo_Frost") for n in nt.nodes)
        has_soot = any(n.type == "VALUE" and (n.name == "Reentry_Soot" or n.label == "Reentry_Soot") for n in nt.nodes)

        ov = {"Cryo_Frost": 0.0, "Reentry_Soot": 0.0}
        met = _to_float(eval_shader_socket(nt, bsdf.inputs["Metallic"], ov, obj_random=0.5))
        bc_mid = _to_vec3(eval_shader_socket(nt, bsdf.inputs["Base Color"], ov, obj_random=0.5))
        bc_lo = _to_vec3(eval_shader_socket(nt, bsdf.inputs["Base Color"], ov, obj_random=0.0))
        bc_hi = _to_vec3(eval_shader_socket(nt, bsdf.inputs["Base Color"], ov, obj_random=1.0))

        v_mid = max(bc_mid)
        v_lo = max(bc_lo)
        v_hi = max(bc_hi)
        rand_delta = abs(v_hi - v_lo)
        met_ok = 0.948 <= met <= 0.962
        rand_ok = rand_delta <= 0.15
        if not (has_frost and has_soot and met_ok and rand_ok):
            all_ok = False
        results[name] = {
            "metallic": round(met, 4),
            "v_mid": round(v_mid, 4),
            "rand_delta": round(rand_delta, 4),
            "has_frost": has_frost,
            "has_soot": has_soot,
        }
        details.append(
            f"{name}(Met={met:.4f}, V={v_mid:.4f}, RandDelta={rand_delta:.4f}, Frost={has_frost}, Soot={has_soot})"
        )

    zebra_delta = None
    zebra_ok = False
    if "SH_Steel_304L_A" in results and "SH_Steel_304L_B" in results:
        zebra_delta = abs(results["SH_Steel_304L_A"]["v_mid"] - results["SH_Steel_304L_B"]["v_mid"])
        zebra_ok = zebra_delta <= 0.04
        if not zebra_ok:
            all_ok = False
    else:
        all_ok = False

    rec.record(
        1,
        "T1.steel_304l_shaders",
        all_ok,
        f"{'; '.join(details)}; ZebraDelta={zebra_delta:.4f}" if zebra_delta is not None else "; ".join(details),
        {"materials": results, "zebra_delta": round(zebra_delta, 4) if zebra_delta is not None else None},
    )


def run_tier_1(rec: SuiteRecorder, ship_blend: Path, fullstack_blend: Path, copy_on_read: bool) -> None:
    # 1. Backup exists
    bkp = ARCHIVO_DIR / "backups_blender" / "sueltos" / "ship_v3_modular_backup_pre_v4.blend"
    bkp_ok = bkp.is_file() and bkp.stat().st_size > 100_000
    rec.record(
        1,
        "T1.backup_exists",
        bkp_ok,
        f"{bkp} exists={bkp.is_file()}, size={bkp.stat().st_size if bkp.is_file() else 0}",
    )

    # 2. Workspace rule (no referencias_*, blender_*, renders_* in Noticias\SpaceX\)
    bad_dirs = []
    if SPACEX_EPISODES_ROOT.is_dir():
        for entry in SPACEX_EPISODES_ROOT.iterdir():
            if entry.is_dir() and re.match(r"^(referencias_|blender_|renders_)", entry.name, re.IGNORECASE):
                bad_dirs.append(entry.name)
    rec.record(
        1,
        "T1.workspace_root_clean",
        len(bad_dirs) == 0,
        f"Forbidden dirs in {SPACEX_EPISODES_ROOT}: {bad_dirs}",
    )

    # 3. Inspect ship_v3_modular.blend
    if not ship_blend.is_file():
        rec.record(1, "T1.ship_blend_exists", False, f"Missing {ship_blend}")
        return
    rec.record(1, "T1.ship_blend_exists", True, f"Found {ship_blend}")

    with open_blend_readonly(ship_blend, copy_on_read):
        scene = bpy.context.scene
        scene.frame_set(1)
        bpy.context.view_layer.update()
        deps = bpy.context.evaluated_depsgraph_get()
        ship_root = bpy.data.objects.get("Ship_V3_Root")
        meshes = get_ship_collection_meshes()

        if not meshes:
            rec.record(1, "T1.ship_dimensions", False, "No visible Ship meshes found.")
        else:
            bmin, bmax = get_eval_world_bounds(meshes, deps)
            height_z = bmax.z - bmin.z
            # Barrel hull diameter measured on cylindrical barrel rings (excludes flaps)
            ring_objs = [
                o for o in meshes
                if re.match(r"^(AX|A3|A2|CX|FX|PL)_Ring_R\d{2}$", o.name)
            ]
            if ring_objs:
                rmin, rmax = get_eval_world_bounds(ring_objs, deps)
                hull_dx = rmax.x - rmin.x
                hull_dy = rmax.y - rmin.y
            else:
                hull_dx = bmax.x - bmin.x
                hull_dy = bmax.y - bmin.y
            dim_ok = (
                abs(height_z - 52.105) <= 0.05
                and abs(bmin.z - 0.0) <= 0.01
                and abs(hull_dx - 9.000) <= 0.02
                and abs(hull_dy - 9.000) <= 0.02
            )
            rec.record(
                1,
                "T1.ship_dimensions",
                dim_ok,
                f"H={height_z:.4f}m (52.105±0.05), Z_min={bmin.z:.4f}m, HullXY=({hull_dx:.4f}, {hull_dy:.4f})m",
                {
                    "height_z": round(height_z, 4),
                    "z_min": round(bmin.z, 4),
                    "hull_dx": round(hull_dx, 4),
                    "hull_dy": round(hull_dy, 4),
                },
            )

        # UV coverage >= 98%
        missing_uv = [o.name for o in meshes if not (o.data and len(o.data.uv_layers) > 0)]
        uv_pct = 100.0 * (len(meshes) - len(missing_uv)) / max(1, len(meshes))
        rec.record(
            1,
            "T1.uv_coverage",
            uv_pct >= 98.0 and len(meshes) > 0,
            f"UV coverage {uv_pct:.2f}% ({len(meshes) - len(missing_uv)}/{len(meshes)}); missing={missing_uv[:15]}",
            {"uv_pct": round(uv_pct, 2), "missing_count": len(missing_uv), "missing": missing_uv},
        )

        # Zero .NNN duplicate materials (check ALL bpy.data.materials!)
        dup_mats = [f"{m.name}(users={m.users})" for m in bpy.data.materials if re.match(r"^.+\.\d{3}$", m.name)]
        rec.record(
            1,
            "T1.zero_dup_materials",
            len(dup_mats) == 0,
            f"Duplicate .NNN materials count={len(dup_mats)}: {dup_mats[:15]}",
            {"dup_count": len(dup_mats), "dup_names": dup_mats},
        )

        # Cycles + AgX + BSDF_PRINCIPLED
        engine_ok = scene.render.engine == "CYCLES" and scene.view_settings.view_transform == "AgX"
        req_mats = [
            "SH_TPS_Hex_Tiles",
            "SH_Steel_304L_A",
            "SH_Steel_304L_B",
            "SH_RVac_Regen_Bronze",
            "SH_Raptor3_Inconel_Dark",
            "SH_Vacuum_Jacket_Cryo",
            "SH_Starlink_Solar_Array",
            "SH_Starlink_Frame_White",
            "SH_TPS_Leeward_Patch",
            "SH_Decal_S43_White",
        ]
        missing_mats = []
        no_bsdf_mats = []
        for mn in req_mats:
            m = bpy.data.materials.get(mn)
            if m is None:
                missing_mats.append(mn)
            elif m.node_tree is None or not any(n.type == "BSDF_PRINCIPLED" for n in m.node_tree.nodes):
                no_bsdf_mats.append(mn)

        rec.record(
            1,
            "T1.cycles_agx_and_required_materials",
            engine_ok and not missing_mats and not no_bsdf_mats,
            (
                f"Engine={scene.render.engine}, View={scene.view_settings.view_transform}, "
                f"MissingMats={missing_mats}, NoBSDF={no_bsdf_mats}"
            ),
            {"missing_mats": missing_mats, "no_bsdf_mats": no_bsdf_mats},
        )

        _check_hex_tps_static_and_fft(rec)
        _check_steel_304l_shaders(rec)

        # S43-only decals (no X logo)
        s43_r = bpy.data.objects.get("NC_Decal_S43_R")
        s43_l = bpy.data.objects.get("NC_Decal_S43_L")
        x_decals = [o.name for o in bpy.data.objects if re.search(r"(?i)(decal.*_x\b|spacex_x|logo_x)", o.name)]
        rec.record(
            1,
            "T1.s43_only_decals",
            s43_r is not None and s43_l is not None and len(x_decals) == 0,
            f"NC_Decal_S43_R={s43_r is not None}, NC_Decal_S43_L={s43_l is not None}, ForbiddenX={x_decals}",
        )

        # Rig_Starship_V3 + 11 Custom Properties
        rig = bpy.data.objects.get("Rig_Starship_V3")
        ctrl = rig.pose.bones.get("CTRL_Ship_Flight") if (rig and rig.pose) else None
        missing_props = [p for p in REQUIRED_RIG_PROPS if ctrl is None or p not in ctrl]
        rec.record(
            1,
            "T1.flight_rig_props",
            rig is not None and ctrl is not None and len(missing_props) == 0 and ship_root is not None,
            f"Rig={rig is not None}, CTRL={ctrl is not None}, MissingProps={missing_props}",
        )

    # 4. Full Stack blend check
    if not fullstack_blend.is_file():
        rec.record(1, "T1.fullstack_blend", False, f"Missing {fullstack_blend}")
        return

    with open_blend_readonly(fullstack_blend, copy_on_read):
        scene = bpy.context.scene
        scene.frame_set(1)
        bpy.context.view_layer.update()
        deps = bpy.context.evaluated_depsgraph_get()
        lib_coll = bpy.data.collections.get("00_ASSET_LIBRARY")
        lib_objs = set(lib_coll.all_objects) if lib_coll else set()
        vis = [o for o in scene.objects if o.type == "MESH" and not o.hide_render and o not in lib_objs]
        bmin, bmax = get_eval_world_bounds(vis, deps)
        fs_h = bmax.z - bmin.z
        ship_root = bpy.data.objects.get("Ship_V3_Root")
        ship_z = ship_root.matrix_world.translation.z if ship_root else -999.0
        rig_sh = bpy.data.objects.get("Rig_SuperHeavy_V3")
        rig_ship = bpy.data.objects.get("Rig_Starship_V3")
        ctrl_ship = rig_ship.pose.bones.get("CTRL_Ship_Flight") if (rig_ship and rig_ship.pose) else None
        missing_fs_props = [p for p in REQUIRED_RIG_PROPS if ctrl_ship is None or p not in ctrl_ship]
        dup_fs = [m.name for m in bpy.data.materials if re.match(r"^.+\.\d{3}$", m.name)]
        uv_ok_n = sum(1 for o in vis if o.data and len(o.data.uv_layers) > 0)
        uv_pct_fs = 100.0 * uv_ok_n / max(1, len(vis))

        fs_ok = (
            abs(fs_h - 124.405) <= 0.15
            and abs(bmin.z - 0.0) <= 0.01
            and abs(ship_z - 72.3) <= 0.15
            and rig_sh is not None
            and rig_ship is not None
            and not missing_fs_props
            and len(dup_fs) == 0
            and uv_pct_fs >= 98.0
        )
        rec.record(
            1,
            "T1.fullstack_blend",
            fs_ok,
            (
                f"H={fs_h:.4f}m (124.405±0.15), Z_min={bmin.z:.4f}m, Ship_V3_Root.Z={ship_z:.3f}m, "
                f"UV={uv_pct_fs:.1f}%, DupMats={len(dup_fs)}, MissingShipProps={missing_fs_props}"
            ),
        )


# ==============================================================================
# Tier 2: Separable Inventory & Profile A .glb
# ==============================================================================

def _audit_glb_file(glb_path: Path, is_full_ship: bool) -> Tuple[bool, str, Dict[str, Any]]:
    if not glb_path.is_file():
        return False, f"Missing GLB file: {glb_path}", {}

    # 1. Invoke validar_glb.py --max-tris 60000 and parse JSON stdout
    py_exe = find_python_executable()
    proc = subprocess.run(
        [py_exe, str(VALIDAR_GLB_PY), "--glb", str(glb_path), "--max-tris", "60000"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        return False, f"validar_glb.py exited {proc.returncode}: {proc.stderr.strip()}", {}
    try:
        v_json = json.loads(proc.stdout)
    except Exception as exc:
        return False, f"Failed to parse validar_glb.py JSON: {exc} | stdout={proc.stdout[:200]}", {}

    tris = int(v_json.get("triangles", 999999))
    v_ok = v_json.get("status") == "OK" and tris < 60000

    # 2. Direct glTF 2.0 binary JSON chunk audit for PBR & Y-up transforms
    raw = glb_path.read_bytes()
    magic, version, _ = struct.unpack_from("<III", raw, 0)
    if magic != 0x46546C67 or version != 2:
        return False, f"Invalid glTF 2.0 binary header in {glb_path.name}", {}
    chunk_len, chunk_type = struct.unpack_from("<II", raw, 12)
    if chunk_type != 0x4E4F534A:
        return False, f"First chunk is not JSON in {glb_path.name}", {}
    gltf = json.loads(raw[20 : 20 + chunk_len].decode("utf-8"))

    mats = gltf.get("materials", [])
    bad_pbr = []
    for idx, m in enumerate(mats):
        pbr = m.get("pbrMetallicRoughness", {})
        met = pbr.get("metallicFactor", 1.0)
        rgh = pbr.get("roughnessFactor", 1.0)
        if met > 0.50 or rgh < 0.35:
            bad_pbr.append(f"{m.get('name', f'mat_{idx}')}(M={met},R={rgh})")

    # Traverse scene node hierarchy for Y-up world bbox
    nodes = gltf.get("nodes", [])
    meshes = gltf.get("meshes", [])
    accessors = gltf.get("accessors", [])
    scenes = gltf.get("scenes", [])
    root_indices = scenes[gltf.get("scene", 0)].get("nodes", []) if scenes else list(range(len(nodes)))

    # Pure-Python 4x4 matrix traversal so GLB audit works without Blender too
    def _mm(A, B):
        return [
            [sum(A[i][k] * B[k][j] for k in range(4)) for j in range(4)]
            for i in range(4)
        ]

    def _mv(A, v):
        return (
            A[0][0] * v[0] + A[0][1] * v[1] + A[0][2] * v[2] + A[0][3],
            A[1][0] * v[0] + A[1][1] * v[1] + A[1][2] * v[2] + A[1][3],
            A[2][0] * v[0] + A[2][1] * v[1] + A[2][2] * v[2] + A[2][3],
        )

    def _trs_mat(nd: Dict[str, Any]):
        if "matrix" in nd:
            c = nd["matrix"]
            return [
                [c[0], c[4], c[8], c[12]],
                [c[1], c[5], c[9], c[13]],
                [c[2], c[6], c[10], c[14]],
                [c[3], c[7], c[11], c[15]],
            ]
        t = nd.get("translation", [0.0, 0.0, 0.0])
        qx, qy, qz, qw = nd.get("rotation", [0.0, 0.0, 0.0, 1.0])
        sx, sy, sz = nd.get("scale", [1.0, 1.0, 1.0])
        xx, yy, zz = qx * qx, qy * qy, qz * qz
        xy, xz, yz = qx * qy, qx * qz, qy * qz
        wx, wy, wz = qw * qx, qw * qy, qw * qz
        return [
            [(1 - 2 * (yy + zz)) * sx, 2 * (xy - wz) * sy, 2 * (xz + wy) * sz, t[0]],
            [2 * (xy + wz) * sx, (1 - 2 * (xx + zz)) * sy, 2 * (yz - wx) * sz, t[1]],
            [2 * (xz - wy) * sx, 2 * (yz + wx) * sy, (1 - 2 * (xx + yy)) * sz, t[2]],
            [0.0, 0.0, 0.0, 1.0],
        ]

    ymin, ymax = float("inf"), float("-inf")
    xmin, xmax = float("inf"), float("-inf")
    zmin, zmax = float("inf"), float("-inf")

    def _walk(node_idx: int, parent_m):
        nonlocal ymin, ymax, xmin, xmax, zmin, zmax
        nd = nodes[node_idx]
        m = _mm(parent_m, _trs_mat(nd))
        if "mesh" in nd:
            mesh = meshes[nd["mesh"]]
            for prim in mesh.get("primitives", []):
                pos_idx = prim.get("attributes", {}).get("POSITION")
                if pos_idx is not None and pos_idx < len(accessors):
                    acc = accessors[pos_idx]
                    if "min" in acc and "max" in acc:
                        lo, hi = acc["min"], acc["max"]
                        for bx in (lo[0], hi[0]):
                            for by in (lo[1], hi[1]):
                                for bz in (lo[2], hi[2]):
                                    px, py, pz = _mv(m, (bx, by, bz))
                                    xmin, xmax = min(xmin, px), max(xmax, px)
                                    ymin, ymax = min(ymin, py), max(ymax, py)
                                    zmin, zmax = min(zmin, pz), max(zmax, pz)
        for ch in nd.get("children", []):
            _walk(ch, m)

    ident = [[1.0 if i == j else 0.0 for j in range(4)] for i in range(4)]
    for ri in root_indices:
        _walk(ri, ident)

    height_y = (ymax - ymin) if ymin != float("inf") else 0.0
    yup_ok = height_y > 0.1 and math.isfinite(ymin) and math.isfinite(ymax)
    if is_full_ship:
        yup_ok = yup_ok and abs(height_y - 52.105) <= 0.20 and abs(ymin) <= 0.25
    elif glb_path.name == "part_ship_nosecone.glb":
        yup_ok = yup_ok and height_y >= 12.0

    ok = v_ok and len(mats) > 0 and len(bad_pbr) == 0 and yup_ok
    detail = (
        f"status={v_json.get('status')}, tris={tris}, mats={len(mats)}, "
        f"badPBR={bad_pbr[:5]}, Y=[{ymin:.3f},{ymax:.3f}] (H_Y={height_y:.3f}m)"
    )
    return ok, detail, {
        "triangles": tris,
        "materials_count": len(mats),
        "bad_pbr": bad_pbr,
        "y_min": round(ymin, 4) if math.isfinite(ymin) else None,
        "height_y": round(height_y, 4) if math.isfinite(height_y) else None,
    }


def run_tier_2(rec: SuiteRecorder, ship_blend: Path, models_dir: Path, copy_on_read: bool) -> None:
    with open_blend_readonly(ship_blend, copy_on_read):
        scene = bpy.context.scene
        scene.frame_set(1)
        bpy.context.view_layer.update()
        deps = bpy.context.evaluated_depsgraph_get()
        ship_root = bpy.data.objects.get("Ship_V3_Root")
        ship_inv = ship_root.matrix_world.inverted() if ship_root else Matrix.Identity(4)

        # 1. Hierarchy & exact Z-seams
        top_coll = bpy.data.collections.get("01_SHIP_V3_MODULAR")
        missing_seams = []
        bad_seams = []
        for root_name, coll_name, exp_z in MODULE_SEAMS:
            ob = bpy.data.objects.get(root_name)
            col = bpy.data.collections.get(coll_name)
            if ob is None or col is None:
                missing_seams.append(f"{root_name}/{coll_name}")
            else:
                z_local = (ship_inv @ ob.matrix_world.translation).z
                if abs(z_local - exp_z) > 0.005:
                    bad_seams.append(f"{root_name}: z={z_local:.4f} != {exp_z:.4f}")
        rec.record(
            2,
            "T2.module_hierarchy_and_seams",
            top_coll is not None and ship_root is not None and not missing_seams and not bad_seams,
            f"01_SHIP_V3_MODULAR={top_coll is not None}, missing={missing_seams}, bad_seams={bad_seams}",
        )

        # 2. Separable rings, courses, domes, headers, shields, blankets
        req_rings = (
            [f"AX_Ring_R0{i}" for i in range(1, 5)]
            + [f"A3_Ring_R0{i}" for i in range(5, 9)]
            + [f"A2_Ring_R09"] + [f"A2_Ring_R{i}" for i in range(10, 12)]
            + [f"CX_Ring_R{i}" for i in range(12, 15)]
            + [f"FX_Ring_R{i}" for i in range(15, 19)]
            + [f"PL_Ring_R{i}" for i in range(19, 22)]
        )
        req_nose = [f"NC_Cone_Course_0{i}" for i in range(1, 7)] + ["NC_Nose_Cap"]
        req_domes = ["AX_Aft_Dome_304L", "CX_Common_Dome_304L", "FX_Forward_Dome_304L"]
        req_headers = ["NC_LOX_Header_Tank", "NC_CH4_Header_Tank"]
        req_tps = [f"{m}_TPS_Shield" for m in ("AX", "A3", "A2", "CX", "FX", "PL", "NC")]
        req_blankets = [f"{m}_TPS_Shield_Blanket" for m in ("AX", "A3", "A2", "CX", "FX", "PL", "NC")]

        missing_struct = [
            name for name in (req_rings + req_nose + req_domes + req_headers + req_tps + req_blankets)
            if bpy.data.objects.get(name) is None
        ]
        rec.record(
            2,
            "T2.separable_rings_domes_tps_inventory",
            len(missing_struct) == 0,
            f"Checked {len(req_rings + req_nose + req_domes + req_headers + req_tps + req_blankets)} parts; missing={missing_struct[:15]}",
            {"missing_count": len(missing_struct), "missing": missing_struct},
        )

        # 3. Catch Fittings V3 at Z_rel ≈ 39.405 ± 0.15 m
        catch_r = bpy.data.objects.get("NC_V3_Catch_Pin_Hero_R")
        catch_l = bpy.data.objects.get("NC_V3_Catch_Pin_Hero_L")
        catch_ok = False
        catch_info = []
        if catch_r and catch_l:
            z_ok = True
            for c_ob in (catch_r, catch_l):
                bmin, bmax = get_eval_world_bounds([c_ob], deps, rel_inv=ship_inv)
                cz = 0.5 * (bmin.z + bmax.z)
                catch_info.append(f"{c_ob.name}.Z={cz:.3f}m")
                if abs(cz - 39.405) > 0.25:
                    z_ok = False
            catch_ok = z_ok
        rec.record(
            2,
            "T2.catch_fittings_v3",
            catch_ok,
            f"CatchR={catch_r is not None}, CatchL={catch_l is not None}, {', '.join(catch_info)}",
        )

        # 4. PEZ door, curved rails, dispenser & exact 26 Starlink V3
        pez_req = ["PL_PEZ_Door_Pivot", "PL_PEZ_Door_Panel", "PL_PEZ_Rail_L", "PL_PEZ_Rail_R", "PL_PEZ_Dispenser_Root"]
        missing_pez = [n for n in pez_req if bpy.data.objects.get(n) is None]
        sat_objs = [bpy.data.objects.get(f"PL_Starlink_V3_Sat_{i:02d}") for i in range(1, 27)]
        missing_sats = [f"PL_Starlink_V3_Sat_{i:02d}" for i, o in enumerate(sat_objs, 1) if o is None]
        sat_coll = bpy.data.collections.get("PL_STARLINK_V3_SATELLITES_26X")
        sat_coll_count = len([o for o in sat_coll.objects if re.match(r"^PL_Starlink_V3_Sat_\d{2}$", o.name)]) if sat_coll else 0
        rec.record(
            2,
            "T2.pez_dispenser_and_26_starlink",
            not missing_pez and not missing_sats and sat_coll_count == 26,
            f"MissingPEZ={missing_pez}, MissingSats={missing_sats}, SatCollCount={sat_coll_count}",
        )

        # 5. SQD, raceways, RCS pods, nostrils, 6 leeward TPS patches
        sqd_piv = bpy.data.objects.get("AX_SQD_Cover_Pivot")
        raceways = [o.name for o in bpy.data.objects if "Raceway_Leeward" in o.name]
        aft_rcs = [o.name for o in bpy.data.objects if "Aft_RCS" in o.name]
        upper_rcs = [o.name for o in bpy.data.objects if re.search(r"(?i)(Upper_RCS|FX_.*RCS|NC_.*RCS)", o.name)]
        nostrils = [o.name for o in bpy.data.objects if "Nostril" in o.name]
        leeward_patches = [o.name for o in bpy.data.objects if re.search(r"(?i)TPS.*Patch|Leeward_Patch", o.name)]
        aux_ok = (
            sqd_piv is not None
            and len(raceways) >= 2
            and len(aft_rcs) >= 2
            and len(upper_rcs) >= 2
            and len(nostrils) >= 2
            and len(leeward_patches) >= 6
        )
        rec.record(
            2,
            "T2.sqd_raceways_rcs_nostrils_patches",
            aux_ok,
            (
                f"SQD={sqd_piv is not None}, Raceways={len(raceways)}, AftRCS={len(aft_rcs)}, "
                f"UpperRCS={len(upper_rcs)}, Nostrils={len(nostrils)}, LeewardPatches={len(leeward_patches)}"
            ),
        )

        # 6. Flaps 4 pivots + ±16.79° tilted forward hinge axis
        flap_pivots = [
            "Ship_Fwd_Flap_R_Pivot",
            "Ship_Fwd_Flap_L_Pivot",
            "Ship_Aft_Flap_R_Pivot",
            "Ship_Aft_Flap_L_Pivot",
        ]
        missing_flaps = [n for n in flap_pivots if bpy.data.objects.get(n) is None]
        tilt_ok = False
        tilt_info = []
        if not missing_flaps:
            ship_rot_inv = ship_root.matrix_world.to_3x3().inverted() if ship_root else Matrix.Identity(3)
            tilts = []
            xs = []
            for fn in ("Ship_Fwd_Flap_R_Pivot", "Ship_Fwd_Flap_L_Pivot"):
                piv = bpy.data.objects[fn]
                z_ax = (ship_rot_inv @ (piv.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0)))).normalized()
                tilt_deg = math.degrees(math.acos(max(-1.0, min(1.0, z_ax.z))))
                tilts.append(tilt_deg)
                xs.append(z_ax.x)
                tilt_info.append(f"{fn}:{tilt_deg:.2f}deg(x={z_ax.x:+.3f})")
            tilt_ok = all(16.29 <= t <= 17.29 for t in tilts) and (xs[0] * xs[1] < 0.0)
        rec.record(
            2,
            "T2.flaps_4_pivots_and_fwd_tilt",
            not missing_flaps and tilt_ok,
            f"Missing={missing_flaps}, Tilts={tilt_info}",
        )

        # 7. Raptor 3 angles & bell diameters: RVac 30/150/270 (Ø 2.30±0.10), SL 90/210/330 (Ø 1.30±0.15)
        rvac_angs, rvac_diams, rvac_missing = [], [], []
        for i in range(1, 4):
            piv = bpy.data.objects.get(f"Ship_Raptor3_RVac_0{i}_MountPivot")
            eng = bpy.data.objects.get(f"Ship_Raptor3_RVac_0{i}")
            if piv is None or eng is None:
                rvac_missing.append(f"RVac_0{i}")
                continue
            loc = ship_inv @ piv.matrix_world.translation
            rvac_angs.append(angle_deg_xy(loc.x, loc.y))
            bmin, bmax = get_eval_world_bounds([eng], deps, rel_inv=ship_inv)
            rvac_diams.append(max(bmax.x - bmin.x, bmax.y - bmin.y))

        sl_angs, sl_diams, sl_missing = [], [], []
        for i in range(1, 4):
            piv = bpy.data.objects.get(f"Ship_Raptor3_SL_0{i}_GimbalPivot")
            eng = bpy.data.objects.get(f"Ship_Raptor3_SL_0{i}")
            if piv is None or eng is None:
                sl_missing.append(f"SL_0{i}")
                continue
            loc = ship_inv @ piv.matrix_world.translation
            sl_angs.append(angle_deg_xy(loc.x, loc.y))
            bmin, bmax = get_eval_world_bounds([eng], deps, rel_inv=ship_inv)
            sl_diams.append(max(bmax.x - bmin.x, bmax.y - bmin.y))

        rvac_ang_ok, _ = match_angle_set(rvac_angs, [30.0, 150.0, 270.0], tol_deg=2.0)
        sl_ang_ok, _ = match_angle_set(sl_angs, [90.0, 210.0, 330.0], tol_deg=2.0)
        rvac_diam_ok = len(rvac_diams) == 3 and all(2.20 <= d <= 2.40 for d in rvac_diams)
        sl_diam_ok = len(sl_diams) == 3 and all(1.15 <= d <= 1.45 for d in sl_diams)
        rec.record(
            2,
            "T2.raptor3_angles_and_diameters",
            not rvac_missing and not sl_missing and rvac_ang_ok and sl_ang_ok and rvac_diam_ok and sl_diam_ok,
            (
                f"RVac angs={[round(a, 1) for a in rvac_angs]} (exp 30/150/270), diams={[round(d, 2) for d in rvac_diams]}; "
                f"SL angs={[round(a, 1) for a in sl_angs]} (exp 90/210/330), diams={[round(d, 2) for d in sl_diams]}"
            ),
        )

        # 8. 4 Downcomers across AX/A3/A2/CX + Common Dome lateral sumps at 30/150/270
        dc_bad = []
        for mod in ("AX", "A3", "A2", "CX"):
            c_ob = bpy.data.objects.get(f"{mod}_Downcomer_CenterSL") or (
                bpy.data.objects.get("CX_CH4_Sump_CenterSL") if mod == "CX" else None
            )
            lats = [bpy.data.objects.get(f"{mod}_Downcomer_RVac_{k}") for k in range(1, 4)]
            if mod == "CX" and any(x is None for x in lats):
                lats = [bpy.data.objects.get(f"CX_CH4_Downcomer_RVac_{k}") for k in range(1, 4)]
            if c_ob is None or any(x is None for x in lats):
                dc_bad.append(f"{mod}:missing")
                continue
            bmin_c, bmax_c = get_eval_world_bounds([c_ob], deps, rel_inv=ship_inv)
            cc_x, cc_y = 0.5 * (bmin_c.x + bmax_c.x), 0.5 * (bmin_c.y + bmax_c.y)
            if math.hypot(cc_x, cc_y) > 0.15:
                dc_bad.append(f"{mod}:center_off({cc_x:.2f},{cc_y:.2f})")
            lat_angs = []
            for lo in lats:
                bmin_l, bmax_l = get_eval_world_bounds([lo], deps, rel_inv=ship_inv)
                lx, ly = 0.5 * (bmin_l.x + bmax_l.x), 0.5 * (bmin_l.y + bmax_l.y)
                lat_angs.append(angle_deg_xy(lx, ly))
            a_ok, _ = match_angle_set(lat_angs, [30.0, 150.0, 270.0], tol_deg=2.0)
            if not a_ok:
                dc_bad.append(f"{mod}:angs={[round(a, 1) for a in lat_angs]}")

        rec.record(
            2,
            "T2.downcomers_and_sumps_angles",
            len(dc_bad) == 0,
            f"Downcomers/Sumps across AX/A3/A2/CX bad={dc_bad}",
        )

    # 9. Profile A .glb verification (works independently of .blend)
    glb_checks_ok = True
    glb_failures = []
    glb_metrics = {}
    for asset_id, rel_subpath, is_full_ship in REQUIRED_SHIP_GLBS:
        glb_path = models_dir / rel_subpath
        ok, detail, met = _audit_glb_file(glb_path, is_full_ship=is_full_ship)
        glb_metrics[asset_id] = {"ok": ok, **met}
        if not ok:
            glb_checks_ok = False
            glb_failures.append(f"{asset_id}: {detail}")

    rec.record(
        2,
        "T2.profile_a_glb_assets",
        glb_checks_ok,
        "All 8 Ship Profile A GLBs valid (<60k tris, M<=0.50, R>=0.35, Y-up)" if glb_checks_ok else f"Failures: {glb_failures}",
        glb_metrics,
    )


# ==============================================================================
# Tier 3: Cross-Feature Kinematics & Integration
# ==============================================================================

def _build_bvh_from_objects(objs: Sequence[Any], depsgraph: Any) -> BVHTree:
    bm = bmesh.new()
    for ob in _expand_mesh_objects(objs):
        ob_eval = ob.evaluated_get(depsgraph)
        me = ob_eval.to_mesh()
        try:
            bm_tmp = bmesh.new()
            bm_tmp.from_mesh(me)
            bm_tmp.transform(ob_eval.matrix_world)
            me_tmp = bpy.data.meshes.new("_tmp_bvh_m")
            bm_tmp.to_mesh(me_tmp)
            bm_tmp.free()
            bm.from_mesh(me_tmp)
            bpy.data.meshes.remove(me_tmp)
        finally:
            ob_eval.to_mesh_clear()
    bvh = BVHTree.FromBMesh(bm)
    bm.free()
    return bvh


def _bvh_overlap_excluding_hinge(
    flap_ob: Any,
    piv_ob: Any,
    bvh_hull: BVHTree,
    depsgraph: Any,
    hinge_excl_radius: float = 0.35,
) -> int:
    bm = bmesh.new()
    try:
        for mob in _expand_mesh_objects([flap_ob]):
            ob_eval = mob.evaluated_get(depsgraph)
            me = ob_eval.to_mesh()
            try:
                bm_tmp = bmesh.new()
                bm_tmp.from_mesh(me)
                bm_tmp.transform(ob_eval.matrix_world)
                me_tmp = bpy.data.meshes.new("_tmp_flap_bvh_m")
                bm_tmp.to_mesh(me_tmp)
                bm_tmp.free()
                bm.from_mesh(me_tmp)
                bpy.data.meshes.remove(me_tmp)
            finally:
                ob_eval.to_mesh_clear()
        p0 = piv_ob.matrix_world.translation
        u = (piv_ob.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
        to_del = []
        for f in bm.faces:
            c = f.calc_center_median()
            d_perp = ((c - p0) - (c - p0).dot(u) * u).length
            if d_perp <= hinge_excl_radius:
                to_del.append(f)
        if to_del:
            bmesh.ops.delete(bm, geom=to_del, context="FACES")
        bvh_flap = BVHTree.FromBMesh(bm)
        return len(bvh_flap.overlap(bvh_hull))
    finally:
        bm.free()


def _bvh_overlap_pair(ob_a: Any, obs_b: Sequence[Any], depsgraph: Any) -> int:
    bvh_a = _build_bvh_from_objects([ob_a], depsgraph)
    bvh_b = _build_bvh_from_objects(obs_b, depsgraph)
    return len(bvh_a.overlap(bvh_b))


def run_tier_3(
    rec: SuiteRecorder,
    ship_blend: Path,
    copy_on_read: bool,
    skip_hero_pipeline: bool,
) -> None:
    with open_blend_readonly(ship_blend, copy_on_read):
        scene = bpy.context.scene
        scene.frame_set(1)
        bpy.context.view_layer.update()
        ship_root = bpy.data.objects.get("Ship_V3_Root")
        ship_inv = ship_root.matrix_world.inverted() if ship_root else Matrix.Identity(4)
        rig = bpy.data.objects.get("Rig_Starship_V3")
        ctrl = rig.pose.bones.get("CTRL_Ship_Flight") if (rig and rig.pose) else None

        if ctrl is None:
            rec.record(3, "T3.rig_precondition", False, "Missing Rig_Starship_V3 / CTRL_Ship_Flight")
            return

        def _sync_rig_drivers():
            rig.update_tag()
            for mat in bpy.data.materials:
                if mat.node_tree and mat.node_tree.animation_data:
                    mat.node_tree.update_tag()
            scene.frame_set(scene.frame_current)
            bpy.context.view_layer.update()

        def _reset_rig():
            scene.frame_set(1)
            for p in REQUIRED_RIG_PROPS:
                if p in ctrl:
                    ctrl[p] = 0.0
            _sync_rig_drivers()

        try:
            # 1. Flaps sweep: BellyFlop_AllFlaps 0->1 AND direct 0°->65° pivot rotation
            _reset_rig()
            deps0 = bpy.context.evaluated_depsgraph_get()
            hull_objs = [
                o for o in get_ship_collection_meshes()
                if re.match(
                    r"^(NC_Cone_Course_\d{2}|NC_Nose_Cap|AX_Ring_R\d{2}|A3_Ring_R\d{2}|"
                    r"(AX|A3|NC)_TPS_Shield.*|NC_V3_Catch_Pin_Hero_[RL])$",
                    o.name,
                )
            ]
            bvh_hull = _build_bvh_from_objects(hull_objs, deps0)

            flap_pairs = [
                ("Ship_Fwd_Flap_R_Pivot", "Ship_Fwd_Flap_R"),
                ("Ship_Fwd_Flap_L_Pivot", "Ship_Fwd_Flap_L"),
                ("Ship_Aft_Flap_R_Pivot", "Ship_Aft_Flap_R"),
                ("Ship_Aft_Flap_L_Pivot", "Ship_Aft_Flap_L"),
            ]
            m0 = {
                pn: bpy.data.objects[pn].evaluated_get(deps0).matrix_world.to_3x3().copy()
                for pn, _ in flap_pairs if pn in bpy.data.objects
            }
            ctrl["BellyFlop_AllFlaps"] = 1.0
            _sync_rig_drivers()
            deps1 = bpy.context.evaluated_depsgraph_get()

            rig_angles = {}
            rig_overlaps = {}
            for pn, fn in flap_pairs:
                if pn in bpy.data.objects and fn in bpy.data.objects:
                    piv_ob = bpy.data.objects[pn]
                    flp_ob = bpy.data.objects[fn]
                    m1 = piv_ob.evaluated_get(deps1).matrix_world.to_3x3()
                    ang = math.degrees((m0[pn].inverted() @ m1).to_quaternion().angle)
                    rig_angles[pn] = round(ang, 2)
                    rig_overlaps[fn] = _bvh_overlap_excluding_hinge(flp_ob, piv_ob, bvh_hull, deps1)

            # Direct 0->65 deg rotation around pivot LOCAL +Z hinge axis on Fwd & Aft Flap pivots
            _reset_rig()
            direct_overlaps = {}
            for pn, fn in flap_pairs:
                if pn not in bpy.data.objects or fn not in bpy.data.objects:
                    continue
                piv_ob = bpy.data.objects[pn]
                flp_ob = bpy.data.objects[fn]
                orig_basis = piv_ob.matrix_basis.copy()
                # Determine sign that moves blade toward +Y leeward
                deps_a = bpy.context.evaluated_depsgraph_get()
                bmin0, bmax0 = get_eval_world_bounds([flp_ob], deps_a, rel_inv=ship_inv)
                y0 = 0.5 * (bmin0.y + bmax0.y)
                piv_ob.matrix_basis = orig_basis @ Matrix.Rotation(math.radians(10.0), 4, "Z")
                bpy.context.view_layer.update()
                deps_b = bpy.context.evaluated_depsgraph_get()
                bmin_p, bmax_p = get_eval_world_bounds([flp_ob], deps_b, rel_inv=ship_inv)
                sign = 1.0 if (0.5 * (bmin_p.y + bmax_p.y) >= y0) else -1.0

                max_ov = 0
                for deg in (0.0, 20.0, 45.0, 65.0):
                    piv_ob.matrix_basis = orig_basis @ Matrix.Rotation(sign * math.radians(deg), 4, "Z")
                    bpy.context.view_layer.update()
                    deps_s = bpy.context.evaluated_depsgraph_get()
                    ov = _bvh_overlap_excluding_hinge(flp_ob, piv_ob, bvh_hull, deps_s)
                    max_ov = max(max_ov, ov)
                piv_ob.matrix_basis = orig_basis
                bpy.context.view_layer.update()
                direct_overlaps[fn] = max_ov

            flaps_ok = (
                len(rig_angles) == 4
                and all(64.0 <= a <= 66.0 for a in rig_angles.values())
                and all(v == 0 for v in rig_overlaps.values())
                and all(v == 0 for v in direct_overlaps.values())
            )
            rec.record(
                3,
                "T3.flaps_sweep_65deg_zero_collision",
                flaps_ok,
                f"BellyFlop=1.0 angles={rig_angles}, rigOverlaps={rig_overlaps}, direct65Overlaps={direct_overlaps}",
            )

            # 2. PEZ Door 2-phase inward sweep (max_Y_door < R_OUT at all t > 0)
            _reset_rig()
            door_panel = bpy.data.objects.get("PL_PEZ_Door_Panel")
            dispenser = bpy.data.objects.get("PL_PEZ_Dispenser_Root")
            sats = [bpy.data.objects.get(f"PL_Starlink_V3_Sat_{i:02d}") for i in range(1, 27)]
            sats = [s for s in sats if s is not None]
            if door_panel is None:
                rec.record(3, "T3.pez_door_inward_2phase", False, "Missing PL_PEZ_Door_Panel")
            else:
                internal_obs = ([dispenser] if dispenser else []) + sats
                bvh_internal = _build_bvh_from_objects(internal_obs, bpy.context.evaluated_depsgraph_get()) if internal_obs else None
                samples = [0.0, 0.05, 0.15, 0.30, 0.50, 0.75, 1.0]
                stats = {}
                max_ov_int = 0
                for t in samples:
                    ctrl["PEZ_Door_Open"] = t
                    _sync_rig_drivers()
                    deps_t = bpy.context.evaluated_depsgraph_get()
                    verts = get_eval_world_verts(door_panel, deps_t, rel_inv=ship_inv)
                    max_y = max(v.y for v in verts)
                    max_r = max(math.hypot(v.x, v.y) for v in verts)
                    cy = sum(v.y for v in verts) / len(verts)
                    cx = sum(v.x for v in verts) / len(verts)
                    cz = sum(v.z for v in verts) / len(verts)
                    if bvh_internal:
                        bvh_door = _build_bvh_from_objects([door_panel], deps_t)
                        max_ov_int = max(max_ov_int, len(bvh_door.overlap(bvh_internal)))
                    stats[t] = (max_y, max_r, Vector((cx, cy, cz)))

                r0 = stats[0.0][1]
                p00 = stats[0.0][2]
                p03 = stats[0.30][2]
                p10 = stats[1.0][2]
                phase1_dy = p03.y - p00.y
                phase1_dz = abs(p03.z - p00.z)
                phase2_slide_xz = math.hypot(p10.x - p03.x, p10.z - p03.z)
                phase2_slide_z = abs(p10.z - p03.z)
                phase2_slide = (p10 - p03).length
                inward_y_ok = all(stats[t][0] < R_OUT for t in samples if t > 0.0)
                no_outward_r = all(stats[t][1] <= max(4.505, r0 + 0.002) for t in samples)
                pez_ok = (
                    phase1_dy <= -0.15
                    and phase1_dz <= 0.15
                    and (phase2_slide_xz >= 0.50 or phase2_slide_z >= 0.40)
                    and inward_y_ok
                    and no_outward_r
                    and max_ov_int == 0
                )
                rec.record(
                    3,
                    "T3.pez_door_inward_2phase",
                    pez_ok,
                    (
                        f"phase1_dY={phase1_dy:.3f}m (<=-0.15), phase1_dZ={phase1_dz:.3f}m (<=0.15), "
                        f"phase2_slide={phase2_slide:.3f}m (XZ={phase2_slide_xz:.3f}m >=0.50, dZ={phase2_slide_z:.3f}m >=0.40), "
                        f"maxY(t>0)={[round(stats[t][0], 3) for t in samples[1:]]} (<4.500), "
                        f"maxR={[round(stats[t][1], 3) for t in samples]}, intOverlaps={max_ov_int}"
                    ),
                )

            # 3. Starlink Eject Progress 0 -> 26 with PEZ_Door_Open = 1.0
            _reset_rig()
            if door_panel is not None and len(sats) == 26:
                ctrl["PEZ_Door_Open"] = 1.0
                _sync_rig_drivers()
                pl_rings = [bpy.data.objects.get(f"PL_Ring_R{i}") for i in range(19, 22)]
                pl_rings = [r for r in pl_rings if r is not None]
                bvh_obstacles = _build_bvh_from_objects([door_panel] + pl_rings, bpy.context.evaluated_depsgraph_get())
                eject_samples = [0.0, 0.65, 1.0, 13.5, 26.0]
                ejected_counts = {}
                max_sat_ov = 0
                for sv in eject_samples:
                    ctrl["Starlink_Eject_Progress"] = sv
                    _sync_rig_drivers()
                    deps_s = bpy.context.evaluated_depsgraph_get()
                    cnt_out = 0
                    for s_ob in sats:
                        bmin_s, bmax_s = get_eval_world_bounds([s_ob], deps_s, rel_inv=ship_inv)
                        if bmax_s.y > R_OUT:
                            cnt_out += 1
                    ejected_counts[sv] = cnt_out
                    # Check collision on active/all satellites against door + PEZ rings
                    bvh_sats = _build_bvh_from_objects(sats, deps_s)
                    max_sat_ov = max(max_sat_ov, len(bvh_sats.overlap(bvh_obstacles)))

                sat_ok = (
                    ejected_counts[0.0] == 0
                    and ejected_counts[1.0] >= 1
                    and ejected_counts[13.5] >= 13
                    and ejected_counts[26.0] == 26
                    and max_sat_ov == 0
                )
                rec.record(
                    3,
                    "T3.starlink_eject_0_to_26",
                    sat_ok,
                    f"EjectedOut(>4.5m)={ejected_counts}, Door/RingOverlaps={max_sat_ov}",
                )
            else:
                rec.record(3, "T3.starlink_eject_0_to_26", False, "Missing door panel or 26 Starlink objects.")

            # 4. SQD Door & Shader Drivers (Reentry_Glow, Cryo_Frost, Reentry_Soot)
            _reset_rig()
            sqd_piv = bpy.data.objects.get("AX_SQD_Cover_Pivot")
            sqd_ang = 0.0
            if sqd_piv:
                m_s0 = sqd_piv.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.to_3x3().copy()
                ctrl["SQD_Door_Open"] = 1.0
                _sync_rig_drivers()
                m_s1 = sqd_piv.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.to_3x3()
                sqd_ang = math.degrees((m_s0.inverted() @ m_s1).to_quaternion().angle)

            # Evaluate driver-updated shader Value nodes via depsgraph-evaluated node trees or driver eval
            ctrl["Reentry_Glow"] = 1.0
            ctrl["Cryo_Frost"] = 1.0
            ctrl["Reentry_Soot"] = 1.0
            _sync_rig_drivers()
            deps_d = bpy.context.evaluated_depsgraph_get()

            def _read_shader_val(mat_name: str, val_name: str) -> Optional[float]:
                m = bpy.data.materials.get(mat_name)
                if m is None or m.node_tree is None:
                    return None
                m_eval = m.evaluated_get(deps_d) if hasattr(m, "evaluated_get") else m
                nt = m_eval.node_tree
                vn = next((n for n in nt.nodes if n.type == "VALUE" and (n.name == val_name or n.label == val_name)), None)
                return float(vn.outputs[0].default_value) if vn else None

            glow_1 = _read_shader_val("SH_TPS_Hex_Tiles", "Reentry_Glow")
            frost_1 = _read_shader_val("SH_Steel_304L_A", "Cryo_Frost")
            soot_1 = _read_shader_val("SH_Steel_304L_A", "Reentry_Soot")
            drivers_ok = (
                sqd_ang >= 75.0
                and glow_1 is not None and glow_1 > 0.5
                and frost_1 is not None and frost_1 > 0.5
                and soot_1 is not None and soot_1 > 0.5
            )
            rec.record(
                3,
                "T3.sqd_and_shader_drivers",
                drivers_ok,
                f"SQD_rot={sqd_ang:.1f}deg, Reentry_Glow(1.0)={glow_1}, Cryo_Frost(1.0)={frost_1}, Reentry_Soot(1.0)={soot_1}",
            )

            # 5. F1 / F30 / F60 Exploded Keyframes
            _reset_rig()
            scene.frame_set(30)
            bpy.context.view_layer.update()
            deps30 = bpy.context.evaluated_depsgraph_get()
            mod_z30 = [
                (ship_inv @ bpy.data.objects[rn].evaluated_get(deps30).matrix_world.translation).z
                for rn, _, _ in MODULE_SEAMS if rn in bpy.data.objects
            ]
            mod_z1 = [z for _, _, z in MODULE_SEAMS]
            f30_sep_ok = (
                len(mod_z30) == 7
                and all(mod_z30[i] > mod_z1[i] + 2.0 for i in range(1, 7))
                and all(mod_z30[i + 1] > mod_z30[i] for i in range(6))
            )
            scene.frame_set(60)
            bpy.context.view_layer.update()
            deps60 = bpy.context.evaluated_depsgraph_get()
            tps_ys = []
            for m in ("AX", "A3", "A2", "CX", "FX", "PL", "NC"):
                tob = bpy.data.objects.get(f"{m}_TPS_Shield")
                if tob:
                    tps_ys.append(tob.evaluated_get(deps60).location.y)
            f60_tps_ok = len(tps_ys) == 7 and all(y <= -5.0 for y in tps_ys)
            rec.record(
                3,
                "T3.exploded_f30_f60_keyframes",
                f30_sep_ok and f60_tps_ok,
                f"F30_Z={[round(z, 2) for z in mod_z30]}, F60_TPS_Y={[round(y, 2) for y in tps_ys]}",
            )

            # 6. Header Pipe Z-continuity across NC <-> PL (38.4048) and PL <-> FX (32.9184)
            _reset_rig()
            deps1 = bpy.context.evaluated_depsgraph_get()
            pipe_pattern = re.compile(r"(?i)(Header.*(Pipe|Downcomer|Feedthrough)|NC_(LOX|CH4)_Header_(Pipe|Downcomer|Feedthrough|Line))")
            seam_checks = [
                ("SHIP_MOD_07_NC", "SHIP_MOD_06_PL", 38.4048),
                ("SHIP_MOD_06_PL", "SHIP_MOD_05_FX", 32.9184),
            ]
            seam_bad = []
            seam_details = []
            for upper_col, lower_col, z_seam in seam_checks:
                u_c = bpy.data.collections.get(upper_col)
                l_c = bpy.data.collections.get(lower_col)
                if not u_c or not l_c:
                    seam_bad.append(f"Missing {upper_col}/{lower_col}")
                    continue
                for gas in ("LOX", "CH4"):
                    u_pts = []
                    u_zs = []
                    for o in u_c.all_objects:
                        if o.type == "MESH" and pipe_pattern.search(o.name) and gas in o.name.upper():
                            for v in get_eval_world_verts(o, deps1, rel_inv=ship_inv):
                                u_zs.append(v.z)
                                if abs(v.z - z_seam) <= 0.04:
                                    u_pts.append((v.x, v.y))
                    l_pts = []
                    l_zs = []
                    for o in l_c.all_objects:
                        if o.type == "MESH" and pipe_pattern.search(o.name) and gas in o.name.upper():
                            for v in get_eval_world_verts(o, deps1, rel_inv=ship_inv):
                                l_zs.append(v.z)
                                if abs(v.z - z_seam) <= 0.04:
                                    l_pts.append((v.x, v.y))
                    if not u_zs or not l_zs:
                        seam_bad.append(f"{upper_col}<->{lower_col} {gas}: empty pipe meshes (u={len(u_zs)}, l={len(l_zs)})")
                        continue
                    min_u_z = min(u_zs)
                    max_l_z = max(l_zs)
                    z_gap = max(0.0, min_u_z - max_l_z)
                    if min_u_z > z_seam + 0.03 or max_l_z < z_seam - 0.03 or z_gap > 0.03:
                        seam_bad.append(
                            f"{gas}@{z_seam:.2f}:z_gap={z_gap:.4f}m(minU={min_u_z:.3f},maxL={max_l_z:.3f})"
                        )
                    if not u_pts or not l_pts:
                        seam_bad.append(f"{upper_col}<->{lower_col} {gas}: empty seam verts (u={len(u_pts)}, l={len(l_pts)})")
                        continue
                    ux = sum(p[0] for p in u_pts) / len(u_pts)
                    uy = sum(p[1] for p in u_pts) / len(u_pts)
                    lx = sum(p[0] for p in l_pts) / len(l_pts)
                    ly = sum(p[1] for p in l_pts) / len(l_pts)
                    gap = math.hypot(ux - lx, uy - ly)
                    seam_details.append(f"{gas}@{z_seam:.2f}:gap={gap:.4f}m,z_gap={z_gap:.4f}m")
                    if gap > 0.02:
                        seam_bad.append(f"{gas}@{z_seam:.2f}:gap={gap:.4f}m")
            rec.record(
                3,
                "T3.header_pipe_z_continuity",
                len(seam_bad) == 0,
                f"Seams={seam_details}, Bad={seam_bad}",
            )
        finally:
            _reset_rig()

    # 7. Subprocess integration with verify_hero_pipeline.py
    if skip_hero_pipeline:
        rec.record(3, "T3.verify_hero_pipeline", True, "Skipped via --skip-hero-pipeline flag.")
    else:
        if not VERIFY_HERO_PY.is_file():
            rec.record(3, "T3.verify_hero_pipeline", False, f"Missing {VERIFY_HERO_PY}")
            return
        blender_exe = find_blender_executable()
        proc = subprocess.run(
            [str(blender_exe), "--background", "--factory-startup", "--python", str(VERIFY_HERO_PY)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        out = proc.stdout
        has_ship = bool(re.search(r"\[PASS\]\s+Ship Block 3 Hero.*DupMats:0\b", out))
        has_fs = bool(re.search(r"\[PASS\]\s+Full Stack Block 3 Hero.*DupMats:0\b", out))
        has_global = "RESULTADO GLOBAL: ALL PASS" in out
        hero_ok = (proc.returncode == 0) and has_ship and has_fs and has_global
        rec.record(
            3,
            "T3.verify_hero_pipeline",
            hero_ok,
            f"rc={proc.returncode}, ShipPASS_Dup0={has_ship}, FullStackPASS_Dup0={has_fs}, GlobalAllPass={has_global}",
        )


# ==============================================================================
# Tier 4: End-to-End Application & Visual Audit Readiness (Pure Python capable)
# ==============================================================================

def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _inspect_png_stdlib(png_path: Path) -> Tuple[bool, str, Dict[str, Any]]:
    if not png_path.is_file():
        return False, f"Missing PNG: {png_path.name}", {}
    data = png_path.read_bytes()
    if len(data) < 33 or data[:8] != b"\x89PNG\r\n\x1a\n":
        return False, f"Invalid PNG magic header: {png_path.name}", {}

    try:
        pos = 8
        width = height = bit_depth = color_type = 0
        idat_chunks = []
        saw_ihdr = False
        while pos + 8 <= len(data):
            length, ctype = struct.unpack_from(">I4s", data, pos)
            pos += 8
            if pos + length + 4 > len(data):
                raise ValueError(
                    f"Truncated {ctype.decode('ascii', 'replace')} chunk "
                    f"(need {length + 4}B, have {len(data) - pos}B)"
                )
            chunk_data = data[pos : pos + length]
            pos += length + 4  # skip data + CRC
            if ctype == b"IHDR":
                if len(chunk_data) != 13:
                    raise ValueError(f"Invalid IHDR length {len(chunk_data)} != 13")
                width, height, bit_depth, color_type, comp, flt, interlace = struct.unpack(">IIBBBBB", chunk_data)
                if width <= 0 or height <= 0 or bit_depth not in (1, 2, 4, 8, 16):
                    raise ValueError(f"Invalid IHDR dimensions/depth: {width}x{height}@{bit_depth}")
                saw_ihdr = True
            elif ctype == b"IDAT":
                idat_chunks.append(chunk_data)
            elif ctype == b"IEND":
                break

        if not saw_ihdr or not idat_chunks:
            return False, f"Missing IHDR or IDAT in {png_path.name}", {}

        dim_ok = width >= 1024 and height >= 1024
        channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(color_type, 3)
        color_ch = 3 if color_type in (2, 6) and channels >= 3 else 1
        bpc = max(1, bit_depth // 8)
        bps = bpc * channels if bit_depth >= 8 else 1
        stride = width * bps if bit_depth >= 8 else max(1, (width * channels * bit_depth + 7) // 8)

        raw = zlib.decompress(b"".join(idat_chunks))
        if len(raw) < height * (stride + 1):
            return False, f"Truncated PNG image payload in {png_path.name}", {}

        # Sample up to 64 evenly spaced scanlines across all color channels (R/G/B)
        step = max(1, height // 64)
        prev_row = bytearray(stride)
        ch_samples: List[List[float]] = [[] for _ in range(color_ch)]
        idx = 0
        for y in range(height):
            flt = raw[idx]
            idx += 1
            row = bytearray(raw[idx : idx + stride])
            idx += stride
            if flt == 1:
                for i in range(bps, stride):
                    row[i] = (row[i] + row[i - bps]) & 0xFF
            elif flt == 2:
                for i in range(stride):
                    row[i] = (row[i] + prev_row[i]) & 0xFF
            elif flt == 3:
                for i in range(stride):
                    left = row[i - bps] if i >= bps else 0
                    row[i] = (row[i] + ((left + prev_row[i]) >> 1)) & 0xFF
            elif flt == 4:
                for i in range(stride):
                    left = row[i - bps] if i >= bps else 0
                    up = prev_row[i]
                    up_left = prev_row[i - bps] if i >= bps else 0
                    row[i] = (row[i] + _paeth(left, up, up_left)) & 0xFF
            elif flt != 0:
                raise ValueError(f"Unsupported PNG filter type {flt} at row {y}")
            prev_row = row
            if y % step == 0:
                x_step = max(bps, (stride // (64 * bps)) * bps)
                for x in range(0, stride - bps + 1, x_step):
                    for c in range(color_ch):
                        off = x + c * bpc
                        if bit_depth == 16 and off + 1 < stride:
                            val = ((row[off] << 8) | row[off + 1]) / 257.0
                        else:
                            val = float(row[off])
                        ch_samples[c].append(val)

        std_v = 0.0
        rng_v = 0.0
        for s_list in ch_samples:
            if not s_list:
                continue
            mean_c = sum(s_list) / len(s_list)
            var_c = sum((s - mean_c) ** 2 for s in s_list) / len(s_list)
            std_c = math.sqrt(var_c)
            rng_c = max(s_list) - min(s_list)
            std_v = max(std_v, std_c)
            rng_v = max(rng_v, rng_c)

        non_blank = std_v >= 2.0 and rng_v >= 10
        ok = dim_ok and non_blank
        rng_int = int(round(rng_v))
        return ok, f"{png_path.name}: {width}x{height} std={std_v:.2f} range={rng_int}", {
            "width": width,
            "height": height,
            "std": round(std_v, 2),
            "range": rng_int,
        }
    except (struct.error, zlib.error, IndexError, ValueError) as exc:
        return False, f"Corrupt/truncated PNG {png_path.name}: {exc}", {}


def run_tier_4(rec: SuiteRecorder, renders_dir: Path) -> None:
    # 1. Inspect all 14 fast BLENDER_EEVEE multi-side & detail audit PNGs
    png_ok_all = True
    png_bad = []
    png_metrics = {}
    for fname in REQUIRED_AUDIT_RENDERS:
        ok, detail, met = _inspect_png_stdlib(renders_dir / fname)
        png_metrics[fname] = {"ok": ok, **met}
        if not ok:
            png_ok_all = False
            png_bad.append(detail)

    rec.record(
        4,
        "T4.audit_renders_14x",
        png_ok_all,
        "All 14 PNGs valid (>=1024px W/H, non-blank)" if png_ok_all else f"Render failures: {png_bad}",
        png_metrics,
    )

    # 2. Structural/static integrity check on render_ship_v3_audit_8x.py
    if not RENDER_AUDIT_PY.is_file():
        rec.record(4, "T4.render_script_integrity", False, f"Missing {RENDER_AUDIT_PY}")
        return
    src = RENDER_AUDIT_PY.read_text(encoding="utf-8")
    try:
        tree = ast.parse(src)
        ast_ok = True
    except SyntaxError as exc:
        rec.record(4, "T4.render_script_integrity", False, f"SyntaxError in render_ship_v3_audit_8x.py: {exc}")
        return

    # Resolve simple module-level string constants for AST inspection
    mod_consts: Dict[str, Any] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if isinstance(node.value, ast.Constant):
                mod_consts[node.targets[0].id] = node.value.value

    def _eval_ast_val(node: ast.AST) -> Any:
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name) and node.id in mod_consts:
            return mod_consts[node.id]
        if isinstance(node, (ast.List, ast.Tuple)):
            return [_eval_ast_val(e) for e in node.elts]
        return None

    engine_default = None
    engine_choices: Optional[List[Any]] = None
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "add_argument":
            if node.args and isinstance(node.args[0], ast.Constant) and node.args[0].value == "--engine":
                for kw in node.keywords:
                    if kw.arg == "default":
                        engine_default = _eval_ast_val(kw.value)
                    elif kw.arg == "choices":
                        val = _eval_ast_val(kw.value)
                        if isinstance(val, list):
                            engine_choices = val

    has_shots = "--shots" in src
    has_engine_flag = "--engine" in src
    eevee_default_ok = (engine_default == "BLENDER_EEVEE") and ("BLENDER_EEVEE" in src) and ("BLENDER_EEVEE_NEXT" not in src)
    cycles_retained = ("CYCLES" in src) and ("AgX" in src) and (engine_choices is None or ("BLENDER_EEVEE" in engine_choices and "CYCLES" in engine_choices))
    has_clear_glass = "make_clear_glass" in src
    has_eevee_xray = ("surface_render_method" in src) and ("BLENDED" in src)
    bounces_match = re.findall(r"transparent_max_bounces\s*=\s*(\d+)", src)
    has_bounces = any(int(b) >= 12 for b in bounces_match)
    no_8_cap = not re.search(r"\bsid\s*>\s*8\b", src)
    missing_names = [fn for fn in REQUIRED_AUDIT_RENDERS if fn not in src]
    script_ok = (
        ast_ok
        and has_shots
        and has_engine_flag
        and eevee_default_ok
        and cycles_retained
        and has_clear_glass
        and has_eevee_xray
        and has_bounces
        and no_8_cap
        and not missing_names
    )
    rec.record(
        4,
        "T4.render_script_integrity",
        script_ok,
        (
            f"AST={ast_ok}, --shots={has_shots}, --engine={has_engine_flag}, "
            f"eeveeDefault={eevee_default_ok} (default={engine_default}), cycles+AgX={cycles_retained}, "
            f"eeveeXray={has_eevee_xray}, make_clear_glass={has_clear_glass}, "
            f"transparent_max_bounces>=12={has_bounces}, no8Cap={no_8_cap}, missingShotNames={missing_names}"
        ),
    )


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Opaque-box E2E verification for Starship V3 Modular (S43).")
    ap.add_argument("--tier", choices=["1", "2", "3", "4", "all"], default="all")
    ap.add_argument("--blend", type=Path, default=STARBASE_DIR / "ship_v3_modular.blend")
    ap.add_argument("--fullstack-blend", type=Path, default=STARBASE_DIR / "starship_full_stack_v3_modular.blend")
    ap.add_argument("--models-dir", type=Path, default=STARBASE_MODELS_DIR)
    ap.add_argument("--renders-dir", type=Path, default=DOSSIERS_DIR / "ship_v3_modular" / "renders")
    ap.add_argument("--json-report", type=Path, default=None)
    ap.add_argument("--copy-on-read", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--skip-hero-pipeline", action="store_true")
    return ap.parse_args(list(argv))


def main() -> int:
    raw_argv = sys.argv[sys.argv.index("--") + 1 :] if (IN_BLENDER and "--" in sys.argv) else sys.argv[1:]
    args = parse_args(raw_argv)

    if not IN_BLENDER and args.tier in ("1", "2", "3", "all"):
        blender_exe = find_blender_executable()
        cmd = [
            str(blender_exe),
            "--background",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            str(Path(__file__).resolve()),
            "--",
            *raw_argv,
        ]
        proc = subprocess.run(cmd)
        return proc.returncode

    rec = SuiteRecorder()
    if args.tier in ("1", "all"):
        run_tier_1(rec, args.blend, args.fullstack_blend, args.copy_on_read)
    if args.tier in ("2", "all"):
        run_tier_2(rec, args.blend, args.models_dir, args.copy_on_read)
    if args.tier in ("3", "all"):
        run_tier_3(rec, args.blend, args.copy_on_read, args.skip_hero_pipeline)
    if args.tier in ("4", "all"):
        run_tier_4(rec, args.renders_dir)

    report = rec.to_dict()
    print("=" * 80)
    print(f"E2E SUMMARY: {report['status']} ({report['passed']}/{report['total']} checks passed)")
    print("=" * 80)
    if args.json_report is not None:
        args.json_report.parent.mkdir(parents=True, exist_ok=True)
        args.json_report.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    return 0 if rec.all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
