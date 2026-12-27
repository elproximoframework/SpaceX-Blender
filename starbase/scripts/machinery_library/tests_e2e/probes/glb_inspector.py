"""GLB validator combining validar_glb.py with direct binary glTF 2.0 JSON chunk PBR & Y-up inspection."""

from __future__ import annotations

import json
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple


GLB_MAGIC = 0x46546C67
JSON_CHUNK_TYPE = 0x4E4F534A
MAX_TRIS_WEBGL = 60000
MAX_METALLIC_WEBGL = 0.50
MIN_ROUGHNESS_WEBGL = 0.35
DEFAULT_BBOX_TOL_PCT = 0.0305
PBR_EPS = 1e-4


def _mat4_identity() -> List[List[float]]:
    return [
        [1.0, 0.0, 0.0, 0.0],
        [0.0, 1.0, 0.0, 0.0],
        [0.0, 0.0, 1.0, 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ]


def _mat4_mul(a: List[List[float]], b: List[List[float]]) -> List[List[float]]:
    return [
        [sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)]
        for i in range(4)
    ]


def _mat4_transform_pt(m: List[List[float]], pt: Sequence[float]) -> Tuple[float, float, float]:
    return (
        m[0][0] * pt[0] + m[0][1] * pt[1] + m[0][2] * pt[2] + m[0][3],
        m[1][0] * pt[0] + m[1][1] * pt[1] + m[1][2] * pt[2] + m[1][3],
        m[2][0] * pt[0] + m[2][1] * pt[1] + m[2][2] * pt[2] + m[2][3],
    )


def _node_local_matrix(node: Dict[str, Any]) -> List[List[float]]:
    raw_mat = node.get("matrix")
    if isinstance(raw_mat, list) and len(raw_mat) == 16:
        # glTF 2.0 matrices are column-major
        m = [float(v) for v in raw_mat]
        return [
            [m[0], m[4], m[8], m[12]],
            [m[1], m[5], m[9], m[13]],
            [m[2], m[6], m[10], m[14]],
            [m[3], m[7], m[11], m[15]],
        ]

    t = node.get("translation", [0.0, 0.0, 0.0])
    r = node.get("rotation", [0.0, 0.0, 0.0, 1.0])
    s = node.get("scale", [1.0, 1.0, 1.0])
    tx, ty, tz = float(t[0]), float(t[1]), float(t[2])
    qx, qy, qz, qw = float(r[0]), float(r[1]), float(r[2]), float(r[3])
    sx, sy, sz = float(s[0]), float(s[1]), float(s[2])

    xx, yy, zz = qx * qx, qy * qy, qz * qz
    xy, xz, yz = qx * qy, qx * qz, qy * qz
    wx, wy, wz = qw * qx, qw * qy, qw * qz

    r00 = 1.0 - 2.0 * (yy + zz)
    r01 = 2.0 * (xy - wz)
    r02 = 2.0 * (xz + wy)
    r10 = 2.0 * (xy + wz)
    r11 = 1.0 - 2.0 * (xx + zz)
    r12 = 2.0 * (yz - wx)
    r20 = 2.0 * (xz - wy)
    r21 = 2.0 * (yz + wx)
    r22 = 1.0 - 2.0 * (xx + yy)

    return [
        [r00 * sx, r01 * sy, r02 * sz, tx],
        [r10 * sx, r11 * sy, r12 * sz, ty],
        [r20 * sx, r21 * sy, r22 * sz, tz],
        [0.0, 0.0, 0.0, 1.0],
    ]


def parse_glb_json_chunk(glb_path: Path) -> Tuple[int, Dict[str, Any]]:
    """Parse GLB header and JSON chunk directly without external dependencies."""
    if not glb_path.is_file():
        raise FileNotFoundError(f"GLB not found: {glb_path}")
    data = glb_path.read_bytes()
    if len(data) < 20:
        raise ValueError(f"GLB too small ({len(data)} bytes): {glb_path}")
    magic, version, total_len = struct.unpack_from("<III", data, 0)
    if magic != GLB_MAGIC or version != 2:
        raise ValueError(f"Invalid glTF 2.0 GLB magic/version in {glb_path.name}: magic={magic:#x}, v={version}")
    if total_len > len(data):
        raise ValueError(f"Truncated GLB {glb_path.name}: header len {total_len} > file len {len(data)}")
    chunk_len, chunk_type = struct.unpack_from("<II", data, 12)
    if chunk_type != JSON_CHUNK_TYPE:
        raise ValueError(f"First GLB chunk in {glb_path.name} is not JSON: {chunk_type:#x}")
    if 20 + chunk_len > len(data):
        raise ValueError(f"Truncated JSON chunk in {glb_path.name}")
    gltf = json.loads(data[20 : 20 + chunk_len].decode("utf-8"))
    return version, gltf


def _compute_mesh_stats_and_bounds(gltf: Dict[str, Any]) -> Dict[str, Any]:
    meshes = gltf.get("meshes", [])
    accessors = gltf.get("accessors", [])
    nodes = gltf.get("nodes", [])
    scenes = gltf.get("scenes", [])

    total_verts = 0
    total_tris = 0
    for mesh in meshes:
        for prim in mesh.get("primitives", []):
            attrs = prim.get("attributes", {})
            pos_idx = attrs.get("POSITION")
            if pos_idx is not None and pos_idx < len(accessors):
                total_verts += int(accessors[pos_idx].get("count", 0))
            idx_acc = prim.get("indices")
            if idx_acc is not None and idx_acc < len(accessors):
                total_tris += int(accessors[idx_acc].get("count", 0)) // 3
            elif pos_idx is not None and pos_idx < len(accessors):
                total_tris += int(accessors[pos_idx].get("count", 0)) // 3

    mins = [float("inf"), float("inf"), float("inf")]
    maxs = [float("-inf"), float("-inf"), float("-inf")]

    def _accumulate_mesh(m_idx: int, world_m: List[List[float]]) -> None:
        if m_idx < 0 or m_idx >= len(meshes):
            return
        for prim in meshes[m_idx].get("primitives", []):
            pos_idx = prim.get("attributes", {}).get("POSITION")
            if pos_idx is None or pos_idx >= len(accessors):
                continue
            acc = accessors[pos_idx]
            if "min" in acc and "max" in acc and len(acc["min"]) == 3 and len(acc["max"]) == 3:
                amn, amx = acc["min"], acc["max"]
                for cx in (float(amn[0]), float(amx[0])):
                    for cy in (float(amn[1]), float(amx[1])):
                        for cz in (float(amn[2]), float(amx[2])):
                            px, py, pz = _mat4_transform_pt(world_m, (cx, cy, cz))
                            mins[0] = min(mins[0], px)
                            mins[1] = min(mins[1], py)
                            mins[2] = min(mins[2], pz)
                            maxs[0] = max(maxs[0], px)
                            maxs[1] = max(maxs[1], py)
                            maxs[2] = max(maxs[2], pz)

    ident = _mat4_identity()
    if nodes:
        def_scene = int(gltf.get("scene", 0))
        if scenes and 0 <= def_scene < len(scenes):
            root_indices = scenes[def_scene].get("nodes", [])
        else:
            child_set: Set[int] = {
                int(ch) for nd in nodes for ch in nd.get("children", [])
            }
            root_indices = [i for i in range(len(nodes)) if i not in child_set]
            if not root_indices:
                root_indices = list(range(len(nodes)))

        def _visit(node_idx: int, parent_m: List[List[float]], trail: Set[int]) -> None:
            if node_idx < 0 or node_idx >= len(nodes) or node_idx in trail:
                return
            nd = nodes[node_idx]
            cur_m = _mat4_mul(parent_m, _node_local_matrix(nd))
            m_idx = nd.get("mesh")
            if m_idx is not None:
                _accumulate_mesh(int(m_idx), cur_m)
            next_trail = trail | {node_idx}
            for ch in nd.get("children", []):
                _visit(int(ch), cur_m, next_trail)

        for ri in root_indices:
            _visit(int(ri), ident, set())
    else:
        for m_idx in range(len(meshes)):
            _accumulate_mesh(m_idx, ident)

    if mins[0] == float("inf"):
        mins = [0.0, 0.0, 0.0]
        maxs = [0.0, 0.0, 0.0]

    bbox_yup = [round(maxs[i] - mins[i], 4) for i in range(3)]
    return {
        "meshes_count": len(meshes),
        "vertices": total_verts,
        "triangles": total_tris,
        "mins_yup": [round(v, 4) for v in mins],
        "maxs_yup": [round(v, 4) for v in maxs],
        "bbox_yup": bbox_yup,
    }


def inspect_glb_contract(
    glb_path: Path,
    validar_glb_script: Optional[Path] = None,
    expected_zup_bbox: Optional[Tuple[float, float, float]] = None,
    bbox_tol_pct: float = DEFAULT_BBOX_TOL_PCT,
    max_tris_strict: int = MAX_TRIS_WEBGL,
) -> Dict[str, Any]:
    """
    Validate a Perfil A WebGL GLB by:
    1) Running validar_glb.py --max-tris 60000 (when script path provided/exists)
    2) Directly parsing GLB JSON chunk for strict < 60,000 tris, PBR caps, and Y-up bounds.
    """
    errors: List[str] = []
    validar_payload: Optional[Dict[str, Any]] = None

    if validar_glb_script is not None and validar_glb_script.is_file():
        proc = subprocess.run(
            [
                sys.executable,
                "-B",
                str(validar_glb_script),
                "--glb",
                str(glb_path),
                "--max-tris",
                str(max_tris_strict),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
        )
        if proc.returncode != 0:
            errors.append(
                f"validar_glb.py exited {proc.returncode}: {proc.stderr.strip() or proc.stdout.strip()}"
            )
        else:
            try:
                validar_payload = json.loads(proc.stdout)
                if validar_payload.get("status") != "OK":
                    errors.append(f"validar_glb.py status={validar_payload.get('status')!r} != 'OK'")
            except json.JSONDecodeError as exc:
                errors.append(f"validar_glb.py non-JSON stdout: {exc}")

    version, gltf = parse_glb_json_chunk(glb_path)
    stats = _compute_mesh_stats_and_bounds(gltf)

    if stats["meshes_count"] < 1 or stats["vertices"] <= 0:
        errors.append("GLB contains zero meshes or zero vertices")

    # Strictly < 60,000 triangles per PROJECT.md & blender-5-1-2-rules.md
    tris = stats["triangles"]
    if tris >= max_tris_strict:
        errors.append(f"GLB triangle count {tris} must be strictly < {max_tris_strict}")

    materials = gltf.get("materials", [])
    if not materials:
        errors.append("GLB defines zero materials")

    mat_reports: List[Dict[str, Any]] = []
    for idx, mat in enumerate(materials):
        m_name = mat.get("name", f"mat_{idx}")
        pbr = mat.get("pbrMetallicRoughness")
        if not isinstance(pbr, dict):
            # glTF 2.0 spec default metallicFactor = 1.0, roughnessFactor = 1.0
            errors.append(
                f"Material {m_name!r} missing pbrMetallicRoughness (glTF default metallicFactor=1.0 > {MAX_METALLIC_WEBGL})"
            )
            mat_reports.append({"name": m_name, "metallicFactor": 1.0, "roughnessFactor": 1.0})
            continue
        # glTF 2.0 spec: metallicFactor defaults to 1.0 if omitted; roughnessFactor defaults to 1.0 if omitted
        metallic = float(pbr.get("metallicFactor", 1.0))
        roughness = float(pbr.get("roughnessFactor", 1.0))
        mat_reports.append({"name": m_name, "metallicFactor": metallic, "roughnessFactor": roughness})
        if metallic > MAX_METALLIC_WEBGL + PBR_EPS:
            errors.append(
                f"Material {m_name!r} metallicFactor={metallic:.4f} exceeds WebGL limit {MAX_METALLIC_WEBGL:.2f}"
            )
        if roughness < MIN_ROUGHNESS_WEBGL - PBR_EPS:
            errors.append(
                f"Material {m_name!r} roughnessFactor={roughness:.4f} below WebGL limit {MIN_ROUGHNESS_WEBGL:.2f}"
            )

    # Y-up check: Z-up (width_x, depth_y, height_z) exports via export_yup=True to glTF (X=width_x, Y=height_z, Z=depth_y)
    min_y = stats["mins_yup"][1]
    if min_y < -0.10 or min_y > 0.10:
        errors.append(f"GLB Y-up ground min_y={min_y:.4f}m outside [-0.10, +0.10]m")

    if expected_zup_bbox is not None:
        exp_x, exp_y, exp_z = expected_zup_bbox
        got_x, got_y_height, got_z_depth = stats["bbox_yup"]
        checks = [
            ("X(width_x)", got_x, exp_x),
            ("Y(height_z)", got_y_height, exp_z),
            ("Z(depth_y)", got_z_depth, exp_y),
        ]
        for label, got_v, exp_v in checks:
            if exp_v > 0:
                rel_err = abs(got_v - exp_v) / exp_v
                if rel_err > bbox_tol_pct:
                    errors.append(
                        f"GLB Y-up {label}={got_v:.3f}m differs from spec {exp_v:.3f}m by {rel_err*100:.1f}% (>{bbox_tol_pct*100:.1f}%)"
                    )

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "gltf_version": version,
        "file": str(glb_path),
        "validar_glb": validar_payload,
        "materials": mat_reports,
        **stats,
    }
