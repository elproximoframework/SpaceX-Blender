#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
audit_machinery_asset.py
========================
Auditoría geométrica, renderizado de hoja de contacto 4 vistas (1920x1080) y verificación
WebGL GLB (Perfil A) para los activos de maquinaria B23 / S43 en Blender 5.1.2.

Funciona tanto dentro de `blender --background <archivo.blend> --python ...` como en
Python 3 estándar para `--verify-glb` (el import de `bpy` está encapsulado).
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import json
import math
import os
import re
import shutil
import struct
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# Rutas canónicas del proyecto
_SCRIPTS_DIR = str(Path(__file__).resolve().parents[1])
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import config_paths  # noqa: E402

_VALIDAR_GLB_DIR = str(
    Path(config_paths.PROJECT_ROOT)
    / ".agents"
    / "skills"
    / "starbase-3d-pipeline"
    / "scripts"
)
if _VALIDAR_GLB_DIR not in sys.path:
    sys.path.insert(0, _VALIDAR_GLB_DIR)

import validar_glb  # noqa: E402

_DUP_SUFFIX_RE = re.compile(r"^.+\.\d{3}$")

# Fuente bitmap 5x7 mínima para etiquetar paneles sin PIL
_FONT_5X7: Dict[str, Tuple[str, ...]] = {
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01111", "10000", "10000", "10000", "10000", "10000", "01111"),
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01111", "10000", "10000", "10111", "10001", "10001", "01111"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("11111", "00100", "00100", "00100", "00100", "00100", "11111"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "0": ("01110", "10011", "10101", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "3": ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "10000", "11110", "00001", "00001", "11110"),
    "6": ("01110", "10000", "10000", "11110", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00001", "01110"),
    "/": ("00001", "00010", "00010", "00100", "01000", "01000", "10000"),
    ".": ("00000", "00000", "00000", "00000", "00000", "01100", "01100"),
    "+": ("00000", "00100", "00100", "11111", "00100", "00100", "00000"),
    "#": ("01010", "11111", "01010", "01010", "11111", "01010", "00000"),
    " ": ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
}


# ==============================================================================
# VERIFICACIÓN DE GLB PERFIL A (PYTHON PURO + VALIDAR_GLB)
# ==============================================================================


def _mat4_identity() -> List[List[float]]:
    return [
        [1.0, 0.0, 0.0, 0.0],
        [0.0, 1.0, 0.0, 0.0],
        [0.0, 0.0, 1.0, 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ]


def _mat4_mul(a: List[List[float]], b: List[List[float]]) -> List[List[float]]:
    out = [[0.0] * 4 for _ in range(4)]
    for i in range(4):
        for j in range(4):
            out[i][j] = sum(a[i][k] * b[k][j] for k in range(4))
    return out


def _mat4_transform_pt(m: List[List[float]], pt: Sequence[float]) -> Tuple[float, float, float]:
    x = m[0][0] * pt[0] + m[0][1] * pt[1] + m[0][2] * pt[2] + m[0][3]
    y = m[1][0] * pt[0] + m[1][1] * pt[1] + m[1][2] * pt[2] + m[1][3]
    z = m[2][0] * pt[0] + m[2][1] * pt[1] + m[2][2] * pt[2] + m[2][3]
    return (x, y, z)


def _node_local_matrix(node: Dict[str, Any]) -> List[List[float]]:
    if "matrix" in node and len(node["matrix"]) == 16:
        # glTF usa column-major
        raw = node["matrix"]
        return [
            [raw[0], raw[4], raw[8], raw[12]],
            [raw[1], raw[5], raw[9], raw[13]],
            [raw[2], raw[6], raw[10], raw[14]],
            [raw[3], raw[7], raw[11], raw[15]],
        ]

    tx, ty, tz = node.get("translation", [0.0, 0.0, 0.0])
    qx, qy, qz, qw = node.get("rotation", [0.0, 0.0, 0.0, 1.0])
    sx, sy, sz = node.get("scale", [1.0, 1.0, 1.0])

    # Matriz rotación cuaternión [x, y, z, w]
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


def _parse_glb_json(glb_path: Path) -> Dict[str, Any]:
    data = glb_path.read_bytes()
    if len(data) < 20:
        raise ValueError(f"GLB inválido ({len(data)} bytes): {glb_path}")
    magic, _, _ = struct.unpack_from("<III", data, 0)
    if magic != 0x46546C67:
        raise ValueError(f"Cabecera mágica no glTF en {glb_path}")
    chunk_len, chunk_type = struct.unpack_from("<II", data, 12)
    if chunk_type != 0x4E4F534A:
        raise ValueError(f"Primer chunk no es JSON en {glb_path}")
    return json.loads(data[20:20 + chunk_len].decode("utf-8"))


def verify_glb(
    glb_path: str | Path,
    spec_path: Optional[str | Path] = None,
    max_tris: int = 60000,
    max_metallic: float = 0.50,
    min_roughness: float = 0.35,
) -> Dict[str, Any]:
    """Valida un GLB Perfil A contra validar_glb.py, límites PBR WebGL, datos binarios BIN y orientación Y-up."""
    gp = Path(glb_path)
    base_res = validar_glb.inspect_glb(gp, max_triangles=max_tris)
    gltf = _parse_glb_json(gp)
    raw = gp.read_bytes()

    errors: List[str] = []
    bin_blob: Optional[bytes] = None
    if len(raw) < 28:
        errors.append(f"GLB demasiado pequeño o sin chunk BIN ({len(raw)} bytes)")
    else:
        magic, version, total_len = struct.unpack_from("<III", raw, 0)
        if magic != 0x46546C67:
            errors.append(f"Cabecera mágica no glTF: {magic:#x}")
        if version != 2:
            errors.append(f"Versión glTF inesperada: {version}")
        if total_len != len(raw):
            errors.append(f"GLB header total_len ({total_len}) != tamaño real ({len(raw)})")
        json_len, json_type = struct.unpack_from("<II", raw, 12)
        if json_type != 0x4E4F534A:
            errors.append(f"Primer chunk no es JSON: {json_type:#x}")
        json_end = 20 + json_len
        if json_end + 8 > len(raw):
            errors.append(f"Falta chunk BIN o json_len ({json_len}) fuera de rango ({len(raw)})")
        else:
            bin_len, bin_type = struct.unpack_from("<II", raw, json_end)
            if bin_type != 0x004E4942:
                errors.append(f"Segundo chunk no es BIN: {bin_type:#x}")
            elif 12 + 8 + json_len + 8 + bin_len > len(raw):
                errors.append(
                    f"Chunk BIN excede tamaño de archivo: 12+8+{json_len}+8+{bin_len} > {len(raw)}"
                )
            else:
                bin_blob = raw[json_end + 8 : json_end + 8 + bin_len]

    tris = int(base_res["triangles"])
    if tris >= max_tris:
        errors.append(f"Triángulos {tris} >= límite estricto {max_tris}")

    # 1. Revisión PBR WebGL y extensiones en cada material
    materials_list = gltf.get("materials", [])
    if not materials_list:
        errors.append("GLB sin materiales (materials vacío)")

    mat_violations: List[Dict[str, Any]] = []
    for idx, mat in enumerate(materials_list):
        mname = str(mat.get("name", f"mat_{idx}"))
        if _DUP_SUFFIX_RE.match(mname):
            errors.append(f"Material duplicado (.001) en GLB: {mname!r}")
        pbr = mat.get("pbrMetallicRoughness", {})
        metallic = float(pbr.get("metallicFactor", 1.0))
        roughness = float(pbr.get("roughnessFactor", 1.0))
        if metallic > max_metallic + 1e-5 or roughness < min_roughness - 1e-5:
            mat_violations.append(
                {
                    "index": idx,
                    "name": mname,
                    "metallicFactor": metallic,
                    "roughnessFactor": roughness,
                }
            )
        exts = mat.get("extensions", {}) or {}
        if "KHR_materials_transmission" in exts:
            errors.append(f"Extensión KHR_materials_transmission prohibida en WebGL ({mname!r})")
        cc = exts.get("KHR_materials_clearcoat")
        if isinstance(cc, dict) and float(cc.get("clearcoatFactor", 0.0)) > 1e-5:
            errors.append(f"clearcoatFactor > 0 prohibido en WebGL ({mname!r}: {cc.get('clearcoatFactor')})")
        aniso = exts.get("KHR_materials_anisotropy")
        if isinstance(aniso, dict) and float(aniso.get("anisotropyStrength", 0.0)) > 1e-5:
            errors.append(f"anisotropyStrength > 0 prohibido en WebGL ({mname!r}: {aniso.get('anisotropyStrength')})")
    if mat_violations:
        errors.append(
            f"Violaciones PBR WebGL (Metallic<={max_metallic}, Roughness>={min_roughness}): {mat_violations}"
        )

    # 1b. Verificación de material, atributos POSITION/NORMAL/TEXCOORD_0 finitos e índices en BIN
    meshes = gltf.get("meshes", [])
    accessors = gltf.get("accessors", [])
    buffer_views = gltf.get("bufferViews", [])

    def _validate_attr_bin(acc_idx: Any, n_comps: int, attr_name: str, label: str) -> Optional[int]:
        if not isinstance(acc_idx, int) or isinstance(acc_idx, bool) or not (0 <= acc_idx < len(accessors)):
            errors.append(f"{label}: accessor {attr_name} inválido ({acc_idx!r})")
            return None
        acc = accessors[acc_idx]
        bv_idx = acc.get("bufferView")
        if not isinstance(bv_idx, int) or isinstance(bv_idx, bool) or not (0 <= bv_idx < len(buffer_views)):
            errors.append(f"{label}: {attr_name} sin bufferView válido ({bv_idx!r})")
            return None
        bv = buffer_views[bv_idx]
        ct = int(acc.get("componentType", 0))
        count = int(acc.get("count", 0))
        if count <= 0:
            errors.append(f"{label}: {attr_name} count={count} <= 0")
            return None
        offset = int(bv.get("byteOffset", 0)) + int(acc.get("byteOffset", 0))
        if ct == 5126:
            elem_size = 4 * n_comps
            stride = int(bv.get("byteStride") or elem_size)
            if bin_blob is None:
                return count
            needed = offset + (count - 1) * stride + elem_size
            if offset < 0 or stride < elem_size or needed > len(bin_blob):
                errors.append(f"{label}: {attr_name} fuera de límites BIN ({needed} > {len(bin_blob)})")
                return count
            fmt = f"<{n_comps}f"
            for vi in range(count):
                vals = struct.unpack_from(fmt, bin_blob, offset + vi * stride)
                if not all(math.isfinite(x) for x in vals):
                    errors.append(f"{label}: {attr_name} contiene NaN/Inf en vértice {vi}")
                    break
        elif ct in (5121, 5123, 5125):
            comp_sz = {5121: 1, 5123: 2, 5125: 4}[ct]
            elem_size = comp_sz * n_comps
            stride = int(bv.get("byteStride") or elem_size)
            if bin_blob is not None:
                needed = offset + (count - 1) * stride + elem_size
                if offset < 0 or stride < elem_size or needed > len(bin_blob):
                    errors.append(f"{label}: {attr_name} fuera de límites BIN ({needed} > {len(bin_blob)})")
        else:
            errors.append(f"{label}: {attr_name} componentType no soportado ({ct})")
        return count

    for m_idx, m in enumerate(meshes):
        for p_idx, prim in enumerate(m.get("primitives", [])):
            label = f"Primitiva mesh[{m_idx}].primitives[{p_idx}]"
            mat_idx = prim.get("material")
            if not isinstance(mat_idx, int) or isinstance(mat_idx, bool) or not (0 <= mat_idx < len(materials_list)):
                errors.append(
                    f"{label} sin 'material' válido ({mat_idx!r}, materials={len(materials_list)})"
                )
            attrs = prim.get("attributes", {})
            pos_count: Optional[int] = None
            if "POSITION" not in attrs:
                errors.append(f"{label} sin atributo POSITION")
            else:
                pos_count = _validate_attr_bin(attrs["POSITION"], 3, "POSITION", label)
            if "NORMAL" not in attrs:
                errors.append(f"{label} sin atributo NORMAL")
            else:
                _validate_attr_bin(attrs["NORMAL"], 3, "NORMAL", label)
            if "TEXCOORD_0" not in attrs:
                errors.append(f"{label} sin atributo TEXCOORD_0")
            else:
                _validate_attr_bin(attrs["TEXCOORD_0"], 2, "TEXCOORD_0", label)

            idx_i = prim.get("indices")
            if idx_i is not None:
                if not isinstance(idx_i, int) or isinstance(idx_i, bool) or not (0 <= idx_i < len(accessors)):
                    errors.append(f"{label} con accessor indices inválido ({idx_i!r})")
                elif pos_count is not None and bin_blob is not None:
                    idx_acc = accessors[idx_i]
                    ibv_i = idx_acc.get("bufferView")
                    if not isinstance(ibv_i, int) or isinstance(ibv_i, bool) or not (0 <= ibv_i < len(buffer_views)):
                        errors.append(f"{label} indices sin bufferView válido ({ibv_i!r})")
                    else:
                        ibv = buffer_views[ibv_i]
                        ict = int(idx_acc.get("componentType", 0))
                        if ict not in (5121, 5123, 5125):
                            errors.append(f"{label} indices componentType no soportado ({ict})")
                        else:
                            fmt, step = {5121: ("<B", 1), 5123: ("<H", 2), 5125: ("<I", 4)}[ict]
                            ioff = int(ibv.get("byteOffset", 0)) + int(idx_acc.get("byteOffset", 0))
                            istride = int(ibv.get("byteStride") or step)
                            icnt = int(idx_acc.get("count", 0))
                            needed = ioff + (icnt - 1) * istride + step if icnt > 0 else ioff
                            if ioff < 0 or istride < step or needed > len(bin_blob):
                                errors.append(f"{label} indices fuera de límites BIN ({needed} > {len(bin_blob)})")
                            else:
                                for k in range(icnt):
                                    (ind,) = struct.unpack_from(fmt, bin_blob, ioff + k * istride)
                                    if ind < 0 or ind >= pos_count:
                                        errors.append(
                                            f"{label} índice de triángulo fuera de rango ({ind} >= {pos_count})"
                                        )
                                        break

    # 2. Envolvente mundial Y-up acumulada por nodos
    nodes = gltf.get("nodes", [])
    scenes = gltf.get("scenes", [])
    def_scene = gltf.get("scene", 0)
    if not nodes:
        errors.append("GLB sin nodos en escena (nodes vacío)")
    root_indices = (
        scenes[def_scene].get("nodes", [])
        if scenes and def_scene < len(scenes)
        else list(range(len(nodes)))
    )

    mn = [float("inf"), float("inf"), float("inf")]
    mx = [float("-inf"), float("-inf"), float("-inf")]
    cycle_reported = False

    def _visit(node_idx: int, parent_m: List[List[float]], trail: Optional[set] = None) -> None:
        nonlocal cycle_reported
        if node_idx < 0 or node_idx >= len(nodes):
            return
        if trail is None:
            trail = set()
        if node_idx in trail:
            if not cycle_reported:
                errors.append(f"Jerarquía glTF cíclica detectada en nodo {node_idx}")
                cycle_reported = True
            return
        next_trail = trail | {node_idx}
        nd = nodes[node_idx]
        cur_m = _mat4_mul(parent_m, _node_local_matrix(nd))
        m_idx = nd.get("mesh")
        if m_idx is not None and m_idx < len(meshes):
            for prim in meshes[m_idx].get("primitives", []):
                pos_acc_i = prim.get("attributes", {}).get("POSITION")
                if pos_acc_i is None or pos_acc_i >= len(accessors):
                    continue
                acc = accessors[pos_acc_i]
                if "min" in acc and "max" in acc:
                    amn, amx = acc["min"], acc["max"]
                    for cx in (amn[0], amx[0]):
                        for cy in (amn[1], amx[1]):
                            for cz in (amn[2], amx[2]):
                                px, py, pz = _mat4_transform_pt(cur_m, (cx, cy, cz))
                                mn[0] = min(mn[0], px)
                                mn[1] = min(mn[1], py)
                                mn[2] = min(mn[2], pz)
                                mx[0] = max(mx[0], px)
                                mx[1] = max(mx[1], py)
                                mx[2] = max(mx[2], pz)
        for ch in nd.get("children", []):
            _visit(ch, cur_m, next_trail)

    ident = _mat4_identity()
    for ri in root_indices:
        _visit(ri, ident, set())

    if mn[0] == float("inf"):
        errors.append("No se pudo calcular la envolvente Y-up desde POSITION accessors")
        yup_bbox = {"min": [0, 0, 0], "max": [0, 0, 0], "size": [0, 0, 0]}
    else:
        yup_bbox = {
            "min": [round(v, 4) for v in mn],
            "max": [round(v, 4) for v in mx],
            "size": [round(mx[i] - mn[i], 4) for i in range(3)],
        }
        if mn[1] < -0.05 or mn[1] > 0.05:
            errors.append(f"Base Y-up fuera de rango [-0.05, +0.05] (min_y={mn[1]:.4f})")

        if spec_path is not None:
            spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
            sb = spec.get("bounding_box_m", {})
            exp_x = float(sb.get("width_x", 0.0))
            exp_y_yup = float(sb.get("height_z", 0.0))  # Blender +Z -> glTF +Y
            exp_z_yup = float(sb.get("depth_y", 0.0))   # Blender Y -> glTF Z
            act_x, act_y, act_z = yup_bbox["size"]
            for ax_name, act, exp in (
                ("X(width_x)", act_x, exp_x),
                ("Y(height_z)", act_y, exp_y_yup),
                ("Z(depth_y)", act_z, exp_z_yup),
            ):
                if exp > 1e-4:
                    err_pct = 100.0 * abs(act - exp) / exp
                    if err_pct > 3.05:
                        errors.append(
                            f"Desajuste eje glTF Y-up {ax_name}: actual={act:.3f}m vs esperado={exp:.3f}m ({err_pct:.2f}%)"
                        )

    status = "PASS" if not errors else "FAIL"
    return {
        "status": status,
        "glb_path": str(gp),
        "triangles": tris,
        "max_triangles": max_tris,
        "materials_count": len(gltf.get("materials", [])),
        "material_violations": mat_violations,
        "yup_bbox_m": yup_bbox,
        "validar_glb": base_res,
        "errors": errors,
    }


# ==============================================================================
# AUDITORÍA PERFIL B (.BLEND) CONTRA SPEC_3D.JSON
# ==============================================================================


def _collect_collection_objects(coll: Any) -> List[Any]:
    objs: List[Any] = []
    seen = set()

    def _walk(c: Any) -> None:
        for o in c.objects:
            if o.name not in seen:
                seen.add(o.name)
                objs.append(o)
        for ch in c.children:
            _walk(ch)

    _walk(coll)
    return objs


def _check_mesh_normals_watertight(me: Any) -> Tuple[int, int]:
    """Devuelve (aristas_manifiestas_no_contiguas, caras_en_componentes_cerrados_o_cilindros_invertidos)."""
    import bmesh
    from mathutils import Vector

    bm = bmesh.new()
    try:
        bm.from_mesh(me)
        if not bm.faces:
            return 0, 0
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        bm.edges.ensure_lookup_table()
        bm.faces.ensure_lookup_table()

        non_contig = sum(
            1 for e in bm.edges if e.is_manifold and not e.is_contiguous
        )

        bmesh.ops.triangulate(bm, faces=list(bm.faces))
        bm.faces.ensure_lookup_table()

        visited = set()
        inverted_faces = 0
        for f in bm.faces:
            if f in visited:
                continue
            comp: List[Any] = []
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

            comp_edges = {e for cf in comp for e in cf.edges}
            is_closed = all(len(e.link_faces) == 2 for e in comp_edges)
            if is_closed:
                origin = comp[0].verts[0].co
                ox, oy, oz = float(origin.x), float(origin.y), float(origin.z)
                signed_vol = 0.0
                for cf in comp:
                    if len(cf.verts) >= 3:
                        p0 = cf.verts[0].co
                        p1 = cf.verts[1].co
                        p2 = cf.verts[2].co
                        x0, y0, z0 = float(p0.x) - ox, float(p0.y) - oy, float(p0.z) - oz
                        x1, y1, z1 = float(p1.x) - ox, float(p1.y) - oy, float(p1.z) - oz
                        x2, y2, z2 = float(p2.x) - ox, float(p2.y) - oy, float(p2.z) - oz
                        cx = y1 * z2 - z1 * y2
                        cy = z1 * x2 - x1 * z2
                        cz = x1 * y2 - y1 * x2
                        signed_vol += (x0 * cx + y0 * cy + z0 * cz) / 6.0
                if signed_vol < -1e-6:
                    inverted_faces += len(comp)
            elif len(comp) >= 8:
                total_area = 0.0
                weighted_centroid = Vector((0.0, 0.0, 0.0))
                weighted_normal = Vector((0.0, 0.0, 0.0))
                for cf in comp:
                    area = float(cf.calc_area())
                    if area <= 1e-12:
                        continue
                    cf.normal_update()
                    total_area += area
                    weighted_centroid += cf.calc_center_median() * area
                    weighted_normal += cf.normal * area
                if total_area > 1e-6 and (weighted_normal.length / total_area) < 0.25:
                    centroid = weighted_centroid / total_area
                    radial_score = 0.0
                    neg_area = 0.0
                    for cf in comp:
                        area = float(cf.calc_area())
                        if area <= 1e-12:
                            continue
                        dot_val = (cf.calc_center_median() - centroid).dot(cf.normal)
                        radial_score += area * dot_val
                        if dot_val < 0.0:
                            neg_area += area
                    if (neg_area / total_area) > 0.85 and radial_score < -1e-4 * total_area:
                        inverted_faces += len(comp)

        return non_contig, inverted_faces
    finally:
        bm.free()


def audit_blend_against_spec(spec_path: str | Path) -> Dict[str, Any]:
    """Ejecuta la auditoría completa del .blend activo contra `spec_3d.json`."""
    import bmesh
    import bpy

    spec_p = Path(spec_path)
    spec = json.loads(spec_p.read_text(encoding="utf-8"))
    asset_id = spec["asset_id"]
    coll_name = spec["collection_name"]
    root_name = spec["root_empty"]

    errors: List[str] = []
    warnings: List[str] = []

    scene = bpy.context.scene
    # 1. Unidades métricas 1:1
    metric_ok = (
        scene.unit_settings.system == "METRIC"
        and abs(scene.unit_settings.scale_length - 1.0) <= 1e-4
    )
    if not metric_ok:
        errors.append(
            f"Unidades no métricas 1:1 ({scene.unit_settings.system}, scale={scene.unit_settings.scale_length})"
        )

    # 2. Colección y Root Empty
    bpy.context.view_layer.update()
    coll = bpy.data.collections.get(coll_name)
    if coll is None:
        errors.append(f"Falta colección {coll_name!r}")
    root_obj = bpy.data.objects.get(root_name)
    if root_obj is None or root_obj.type != "EMPTY":
        errors.append(f"Falta Empty raíz {root_name!r}")
    elif root_obj.matrix_world.translation.length > 1e-3:
        errors.append(
            f"{root_name} no está en origen (0,0,0): {tuple(root_obj.matrix_world.translation)}"
        )

    # Chequeo especial kit MCH_09
    if asset_id == "MCH_09_eoats_welding_kit" and "sub_assets" in spec:
        for sub in spec["sub_assets"]:
            sub_id = sub if isinstance(sub, str) else sub.get("asset_id")
            if sub_id and (
                bpy.data.collections.get(f"ASSET_{sub_id}") is None
                and bpy.data.collections.get(sub_id) is None
                and bpy.data.objects.get(f"{sub_id}_Root") is None
            ):
                errors.append(f"Falta sub-EOAT en kit MCH_09: {sub_id}")

    coll_objs = _collect_collection_objects(coll) if coll is not None else []
    mesh_objs = [
        o for o in coll_objs
        if o.type == "MESH" and not o.hide_viewport and not o.hide_render
    ]
    if not mesh_objs:
        errors.append(f"Sin objetos MESH visibles dentro de {coll_name}")

    # 3. Bounding box evaluado, base Z=0.00m y presupuesto de triángulos
    for obj in mesh_objs:
        if obj.data is not None:
            obj.data.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    depsgraph.update()

    mn = [float("inf"), float("inf"), float("inf")]
    mx = [float("-inf"), float("-inf"), float("-inf")]
    total_tris = 0
    total_polys = 0
    valid_uv_polys = 0
    meshes_with_uv = 0
    per_mesh_uv_failures: List[str] = []
    used_mats = set()
    non_contig_total = 0
    inverted_faces_total = 0

    for obj in mesh_objs:
        if any(float(s) < 0.0 for s in obj.scale):
            errors.append(f"Escala negativa en objeto {obj.name!r}: {tuple(obj.scale)}")
        elif any(abs(float(s)) <= 1e-6 for s in obj.scale):
            errors.append(f"Escala cero/degenerada en objeto {obj.name!r}: {tuple(obj.scale)}")
        if not obj.material_slots or obj.data is None or len(obj.data.materials) == 0:
            errors.append(f"Malla visible {obj.name!r} sin slots de material")
        elif any(slot.material is None for slot in obj.material_slots):
            errors.append(f"Malla visible {obj.name!r} contiene slot de material vacío (None)")

        eval_obj = obj.evaluated_get(depsgraph)
        me = eval_obj.to_mesh()
        try:
            mw = eval_obj.matrix_world
            det_mw = float(mw.determinant())
            if det_mw < -1e-9:
                errors.append(f"Determinante de matrix_world negativo (espejo) en {obj.name!r}")
            elif abs(det_mw) <= 1e-9:
                errors.append(f"Determinante de matrix_world cero/degenerado en {obj.name!r}: {det_mw}")
            for v in me.vertices:
                wv = mw @ v.co
                for i in range(3):
                    mn[i] = min(mn[i], wv[i])
                    mx[i] = max(mx[i], wv[i])
            me.calc_loop_triangles()
            total_tris += len(me.loop_triangles)

            # UVs (compacidad isoperimétrica invariante a escala por cara + piso de colapso absoluto)
            n_polys = len(me.polygons)
            total_polys += n_polys
            mesh_valid_uv = 0
            if len(me.uv_layers) > 0:
                meshes_with_uv += 1
                uv_layer_obj = me.uv_layers.active or me.uv_layers[0]
                uv_data = uv_layer_obj.data
                me_loops = me.loops
                me_verts = me.vertices
                for poly in me.polygons:
                    loops = poly.loop_indices
                    n_lp = len(loops)
                    if n_lp < 3:
                        continue
                    p_area = float(poly.area)
                    verts_3d = [me_verts[me_loops[li].vertex_index].co for li in loops]
                    p_perim = sum(
                        (verts_3d[(i + 1) % n_lp] - verts_3d[i]).length
                        for i in range(n_lp)
                    )
                    if p_area <= 1e-18 or p_perim <= 1e-12:
                        continue
                    uvs = [(float(uv_data[li].uv[0]), float(uv_data[li].uv[1])) for li in loops]
                    u0, v0 = uvs[0]
                    uv_area2d = 0.5 * abs(
                        sum(
                            (uvs[i][0] - u0) * (uvs[(i + 1) % n_lp][1] - v0)
                            - (uvs[(i + 1) % n_lp][0] - u0) * (uvs[i][1] - v0)
                            for i in range(n_lp)
                        )
                    )
                    uv_perim = sum(
                        math.hypot(
                            uvs[(i + 1) % n_lp][0] - uvs[i][0],
                            uvs[(i + 1) % n_lp][1] - uvs[i][1],
                        )
                        for i in range(n_lp)
                    )
                    max_edge_scale = 0.0
                    for i in range(n_lp):
                        p_edge_len = (verts_3d[(i + 1) % n_lp] - verts_3d[i]).length
                        if p_edge_len > 1e-12:
                            u_edge_len = math.hypot(
                                uvs[(i + 1) % n_lp][0] - uvs[i][0],
                                uvs[(i + 1) % n_lp][1] - uvs[i][1],
                            )
                            edge_scale = u_edge_len / p_edge_len
                            if edge_scale > max_edge_scale:
                                max_edge_scale = edge_scale
                    p_compact = p_area / max(1e-18, p_perim * p_perim)
                    uv_compact = uv_area2d / max(1e-18, uv_perim * uv_perim)
                    uv_jac_iso = (
                        (uv_area2d / p_area) / max(1e-36, max_edge_scale * max_edge_scale)
                        if max_edge_scale > 1e-18
                        else 0.0
                    )
                    quad_ok = True
                    if n_lp == 4:
                        p1x, p1y = uvs[1][0] - u0, uvs[1][1] - v0
                        p2x, p2y = uvs[2][0] - u0, uvs[2][1] - v0
                        p3x, p3y = uvs[3][0] - u0, uvs[3][1] - v0
                        c012 = p1x * p2y - p1y * p2x
                        c023 = p2x * p3y - p2y * p3x
                        c123 = (p2x - p1x) * (p3y - p1y) - (p2y - p1y) * (p3x - p1x)
                        c130 = (p3x - p1x) * (-p1y) - (p3y - p1y) * (-p1x)
                        quad_ok = (
                            (c012 > 0.0 and c023 > 0.0)
                            or (c012 < 0.0 and c023 < 0.0)
                            or (c123 > 0.0 and c130 > 0.0)
                            or (c123 < 0.0 and c130 < 0.0)
                        )
                    if (
                        quad_ok
                        and uv_compact > 1e-3 * p_compact
                        and uv_jac_iso > 1e-3
                        and uv_area2d > max(1e-18, 1e-10 * p_area)
                        and uv_perim > 1e-7
                    ):
                        valid_uv_polys += 1
                        mesh_valid_uv += 1

            if n_polys > 0:
                mesh_uv_pct = 100.0 * mesh_valid_uv / n_polys
                if len(me.uv_layers) == 0 or mesh_uv_pct < 98.0:
                    per_mesh_uv_failures.append(f"{obj.name}:{mesh_uv_pct:.1f}%")

            # Normales en malla evaluada curada
            nc, inv = _check_mesh_normals_watertight(me)
            non_contig_total += nc
            inverted_faces_total += inv
        finally:
            eval_obj.to_mesh_clear()

        for slot in obj.material_slots:
            if slot.material is not None:
                used_mats.add(slot.material)

    uv_mesh_pct = 100.0 * meshes_with_uv / max(1, len(mesh_objs))
    uv_poly_pct = 100.0 * valid_uv_polys / max(1, total_polys)
    uv_pct = min(uv_mesh_pct, uv_poly_pct)
    if uv_pct < 98.0:
        errors.append(
            f"Cobertura UV insuficiente: {uv_pct:.2f}% (< 98.0%)"
        )
    if per_mesh_uv_failures:
        errors.append(
            f"Mallas con cobertura UV < 98.0%: {per_mesh_uv_failures[:10]}"
        )

    if non_contig_total > 0 or inverted_faces_total > 0:
        errors.append(
            f"Normales invertidas/no contiguas: non_contig={non_contig_total}, inverted_faces={inverted_faces_total}"
        )

    # Bounding box vs spec_3d.json (±3%) y base Z = 0.00 m (±0.005 m)
    actual_bbox = {"width_x": 0.0, "depth_y": 0.0, "height_z": 0.0}
    actual_min_z = 0.0
    if mn[0] != float("inf"):
        actual_min_z = mn[2]
        actual_bbox = {
            "width_x": round(mx[0] - mn[0], 4),
            "depth_y": round(mx[1] - mn[1], 4),
            "height_z": round(mx[2] - mn[2], 4),
        }
        base_z = float(spec.get("base_z_m", 0.0))
        if abs(actual_min_z - base_z) > 0.005:
            errors.append(
                f"Base Z fuera de tolerancia (±0.005 m): actual={actual_min_z:.4f} m vs esperado={base_z:.4f} m"
            )

        tol_pct = float(spec.get("bbox_tolerance_pct", 3.0))
        exp_bbox = spec.get("bounding_box_m", {})
        for ax in ("width_x", "depth_y", "height_z"):
            exp_val = float(exp_bbox.get(ax, 0.0))
            if exp_val > 1e-4:
                err_pct = 100.0 * abs(actual_bbox[ax] - exp_val) / exp_val
                if err_pct > tol_pct:
                    errors.append(
                        f"BBox {ax} fuera de ±{tol_pct}%: actual={actual_bbox[ax]:.4f}m vs spec={exp_val:.4f}m ({err_pct:.2f}%)"
                    )

    # Presupuesto triángulos Perfil B
    budget = spec.get("triangle_budget_perfil_b", [8000, 120000])
    if not (int(budget[0]) <= total_tris <= int(budget[1])):
        errors.append(
            f"Triángulos Perfil B fuera de presupuesto {budget}: actual={total_tris}"
        )

    # 4. Materiales: 0 duplicados .001 (incluso con 0 usuarios) y 0 nodos de shader rotos
    dup_mats = [
        m.name for m in bpy.data.materials
        if _DUP_SUFFIX_RE.match(m.name)
    ]
    if dup_mats:
        errors.append(f"Materiales duplicados (.001): {dup_mats}")

    # Validar nodos usando la regla de BSDF_PRINCIPLED + OUTPUT_MATERIAL
    broken_nodes: List[str] = []
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import machinery_pbr_kit  # noqa: E402

    for mat in sorted(used_mats, key=lambda m: m.name):
        broken_nodes.extend(machinery_pbr_kit.validate_material_nodes(mat))
    if broken_nodes:
        errors.append(f"Nodos de shader rotos/desconectados: {broken_nodes}")

    # 5. Verificación del Rig
    rig_type = spec.get("rig_type", "Static")
    rig_ok = True
    if rig_type == "Armature":
        arm_name = spec.get("armature_name")
        arm_obj = bpy.data.objects.get(arm_name) if arm_name else None
        if arm_obj is None or arm_obj.type != "ARMATURE":
            rig_ok = False
            errors.append(f"Falta Armature declarado {arm_name!r}")
        else:
            for node in spec.get("articulated_nodes", []):
                bname = node.get("bone_name") or node.get("node_name")
                if bname and (bname not in arm_obj.data.bones or bname not in arm_obj.pose.bones):
                    rig_ok = False
                    errors.append(f"Falta hueso {bname!r} en Armature {arm_name!r}")
            if asset_id == "MCH_08_robot_6axis_base":
                has_j6_bone = "J6_Flange" in arm_obj.data.bones
                has_j6_sock = bpy.data.objects.get("J6_Flange_Socket") is not None
                if not has_j6_bone:
                    rig_ok = False
                    errors.append("MCH_08 debe declarar el hueso 'J6_Flange' en su Armature")
                if not has_j6_sock:
                    warnings.append("MCH_08 no tiene 'J6_Flange_Socket' Empty auxiliar (usará bone J6_Flange)")
    elif rig_type == "CTRL_Empty":
        coll_names = {o.name for o in coll_objs if o.type == "EMPTY"}
        for node in spec.get("articulated_nodes", []):
            nname = node.get("node_name")
            if nname and nname not in coll_names and bpy.data.objects.get(nname) is None:
                rig_ok = False
                errors.append(f"Falta controlador Empty {nname!r}")

    status = "PASS" if not errors else "FAIL"
    return {
        "status": status,
        "asset_id": asset_id,
        "metric_1_1": metric_ok,
        "collection_name": coll_name,
        "root_empty": root_name,
        "meshes_count": len(mesh_objs),
        "triangles_perfil_b": total_tris,
        "triangle_budget_perfil_b": budget,
        "actual_min_z_m": round(actual_min_z, 4),
        "actual_bbox_m": actual_bbox,
        "expected_bbox_m": spec.get("bounding_box_m"),
        "uv_pct": round(uv_pct, 2),
        "dup_materials_count": len(dup_mats),
        "dup_materials": dup_mats,
        "broken_shader_nodes": broken_nodes,
        "non_contiguous_edges": non_contig_total,
        "inverted_exterior_faces": inverted_faces_total,
        "rig_type": rig_type,
        "rig_verified": rig_ok,
        "errors": errors,
        "warnings": warnings,
    }


# ==============================================================================
# LOCK ATÓMICO Y RENDERIZADO 4-VIEW 1920x1080 (NUMPY + BPY.DATA.IMAGES)
# ==============================================================================


class _BlenderQALock:
    """Bloqueo atómico de archivo para serializar renders Blender en GPU."""

    def __init__(self, lock_path: Path, asset_id: str, timeout_s: float = 300.0, stale_s: float = 600.0):
        self.lock_path = lock_path
        self.asset_id = asset_id
        self.timeout_s = timeout_s
        self.stale_s = stale_s
        self._acquired = False

    def __enter__(self) -> "_BlenderQALock":
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.time() + self.timeout_s
        while True:
            try:
                fd = os.open(str(self.lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                try:
                    payload = json.dumps(
                        {"pid": os.getpid(), "asset_id": self.asset_id, "ts": time.time()}
                    ).encode("utf-8")
                    os.write(fd, payload)
                finally:
                    os.close(fd)
                self._acquired = True
                return self
            except FileExistsError:
                try:
                    age = time.time() - self.lock_path.stat().st_mtime
                    if age > self.stale_s:
                        self.lock_path.unlink(missing_ok=True)
                        continue
                except OSError:
                    pass
                if time.time() >= deadline:
                    raise TimeoutError(
                        f"Timeout esperando .blender_qa.lock ({self.lock_path})"
                    )
                time.sleep(0.5)

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        if self._acquired:
            try:
                self.lock_path.unlink(missing_ok=True)
            except OSError:
                pass
            self._acquired = False


def _stamp_text_rgba(
    canvas: Any,
    text: str,
    x0: int,
    y_top_row: int,
    scale: int = 2,
    fg: Tuple[float, float, float, float] = (0.96, 0.98, 1.0, 1.0),
    bg: Tuple[float, float, float, float] = (0.06, 0.08, 0.11, 0.85),
) -> None:
    """Estampa texto bitmap 5x7 en un array float32 (H, W, 4) bottom-up de Blender."""
    h, w, _ = canvas.shape
    msg = text.upper()
    pad = 4 * scale
    text_w = len(msg) * 6 * scale
    box_h = 7 * scale + 2 * pad
    box_w = text_w + 2 * pad

    # y_top_row es distancia desde arriba; convertir a coordenadas bottom-up
    y_bot = max(0, h - y_top_row - box_h)
    y_top = min(h, y_bot + box_h)
    x_end = min(w, x0 + box_w)
    canvas[y_bot:y_top, x0:x_end] = bg

    cursor_x = x0 + pad
    glyph_top = h - y_top_row - pad - 1
    for ch in msg:
        glyph = _FONT_5X7.get(ch, _FONT_5X7[" "])
        for row_i, row_bits in enumerate(glyph):
            for col_i, bit in enumerate(row_bits):
                if bit != "1":
                    continue
                for sy in range(scale):
                    py = glyph_top - (row_i * scale + sy)
                    if py < 0 or py >= h:
                        continue
                    px0 = cursor_x + col_i * scale
                    px1 = min(w, px0 + scale)
                    if px0 >= 0 and px0 < w:
                        canvas[py, px0:px1] = fg
        cursor_x += 6 * scale


def _spawn_human_silhouette_175m(coll: Any, x: float, y: float) -> Any:
    """Crea una silueta humana procedimental exacta de 1.750 m de altura para escala."""
    import bmesh
    import bpy
    from mathutils import Matrix

    bm = bmesh.new()
    parts = [
        # Pies y piernas (0.00 .. 0.88)
        ((0.0, -0.09, 0.44), (0.14, 0.12, 0.88)),
        ((0.0, 0.09, 0.44), (0.14, 0.12, 0.88)),
        # Pelvis y torso (0.88 .. 1.46)
        ((0.0, 0.0, 1.17), (0.24, 0.40, 0.58)),
        # Brazos (0.86 .. 1.42)
        ((0.0, -0.25, 1.14), (0.11, 0.09, 0.56)),
        ((0.0, 0.25, 1.14), (0.11, 0.09, 0.56)),
        # Cuello y cabeza (1.46 .. 1.75)
        ((0.0, 0.0, 1.50), (0.10, 0.10, 0.08)),
        ((0.0, 0.0, 1.645), (0.18, 0.16, 0.21)),
    ]
    for (cx, cy, cz), (dx, dy, dz) in parts:
        ret = bmesh.ops.create_cube(bm, size=1.0)
        for v in ret["verts"]:
            v.co.x = v.co.x * dx + cx
            v.co.y = v.co.y * dy + cy
            v.co.z = v.co.z * dz + cz

    # Normalizar exactamente a Z=[0.000, 1.750]
    zs = [v.co.z for v in bm.verts]
    z0, z1 = min(zs), max(zs)
    scale_z = 1.750 / max(1e-6, z1 - z0)
    for v in bm.verts:
        v.co.z = (v.co.z - z0) * scale_z

    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    me = bpy.data.meshes.new("_QA_Human_175m")
    bm.to_mesh(me)
    bm.free()

    mat = bpy.data.materials.new("_QA_Mat_Human_175m")
    if hasattr(mat, "use_nodes") and not mat.use_nodes:
        mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (0.035, 0.045, 0.065, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.78
    me.materials.append(mat)

    obj = bpy.data.objects.new("_QA_Human_175m", me)
    coll.objects.link(obj)
    obj.location = (x, y, 0.0)
    return obj


def _aim_camera(cam_obj: Any, eye: Sequence[float], target: Sequence[float]) -> None:
    from mathutils import Vector

    direction = Vector(target) - Vector(eye)
    cam_obj.location = tuple(eye)
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def render_qa_contact_sheet(
    spec_path: str | Path,
    sheet_out: Optional[str | Path] = None,
) -> Path:
    """Renderiza una hoja de contacto 2x2 (1920x1080) serializada con .blender_qa.lock."""
    import bmesh
    import bpy
    import numpy as np
    from mathutils import Vector

    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    asset_id = spec["asset_id"]
    coll_name = spec["collection_name"]
    coll = bpy.data.collections.get(coll_name)
    if coll is None:
        raise ValueError(f"No se encontró colección {coll_name!r} para renderizar")

    if sheet_out is None:
        out_path = Path(config_paths.MACHINERY_QA_DIR) / f"{asset_id}_sheet.png"
    else:
        out_path = Path(sheet_out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    lock_path = Path(config_paths.MACHINERY_LIBRARY_DIR) / ".blender_qa.lock"

    # Calcular bounds del activo
    depsgraph = bpy.context.evaluated_depsgraph_get()
    depsgraph.update()
    mesh_objs = [
        o for o in _collect_collection_objects(coll)
        if o.type == "MESH" and not o.hide_viewport and not o.hide_render
    ]
    mn = [float("inf"), float("inf"), float("inf")]
    mx = [float("-inf"), float("-inf"), float("-inf")]
    for obj in mesh_objs:
        ev = obj.evaluated_get(depsgraph)
        me = ev.to_mesh()
        try:
            mw = ev.matrix_world
            for v in me.vertices:
                wv = mw @ v.co
                for i in range(3):
                    mn[i] = min(mn[i], wv[i])
                    mx[i] = max(mx[i], wv[i])
        finally:
            ev.to_mesh_clear()

    if mn[0] == float("inf"):
        mn, mx = [-1.0, -1.0, 0.0], [1.0, 1.0, 2.0]

    cx = 0.5 * (mn[0] + mx[0])
    cy = 0.5 * (mn[1] + mx[1])
    cz = 0.5 * (mn[2] + mx[2])
    dx = max(0.2, mx[0] - mn[0])
    dy = max(0.2, mx[1] - mn[1])
    dz = max(0.2, mx[2] - mn[2])
    max_dim = max(dx, dy, dz)
    radius = 0.5 * math.sqrt(dx * dx + dy * dy + dz * dz)

    scene = bpy.context.scene
    prev_cam = scene.camera
    prev_world = scene.world
    prev_engine = scene.render.engine
    prev_rx = scene.render.resolution_x
    prev_ry = scene.render.resolution_y
    prev_pct = scene.render.resolution_percentage
    prev_fmt = scene.render.image_settings.file_format
    prev_fp = scene.render.filepath

    studio_coll = bpy.data.collections.new("_QA_Studio_Temp")
    scene.collection.children.link(studio_coll)
    tmp_dir = Path(tempfile.mkdtemp(prefix=f"qa_{asset_id}_"))
    temp_worlds: List[Any] = []
    temp_mats: List[Any] = []
    temp_meshes: List[Any] = []
    temp_lights: List[Any] = []
    temp_cams: List[Any] = []

    def _make_world(name: str, rgb_linear: Tuple[float, float, float], strength: float) -> Any:
        w = bpy.data.worlds.new(name)
        if hasattr(w, "use_nodes") and not w.use_nodes:
            w.use_nodes = True
        bg = next((n for n in w.node_tree.nodes if n.type == "BACKGROUND"), None)
        if bg is None:
            bg = w.node_tree.nodes.new("ShaderNodeBackground")
        bg.inputs["Color"].default_value = (rgb_linear[0], rgb_linear[1], rgb_linear[2], 1.0)
        bg.inputs["Strength"].default_value = strength
        temp_worlds.append(w)
        return w

    def _make_floor(name: str, rgb_linear: Tuple[float, float, float], roughness: float) -> Tuple[Any, Any]:
        bm = bmesh.new()
        size = max(24.0, max_dim * 6.0)
        bmesh.ops.create_grid(bm, x_segments=2, y_segments=2, size=size)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        mat = bpy.data.materials.new(name + "_Mat")
        if hasattr(mat, "use_nodes") and not mat.use_nodes:
            mat.use_nodes = True
        bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        bsdf.inputs["Base Color"].default_value = (*rgb_linear, 1.0)
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = 0.0
        me.materials.append(mat)
        obj = bpy.data.objects.new(name, me)
        obj.location = (cx, cy, -0.002)
        studio_coll.objects.link(obj)
        temp_meshes.append(me)
        temp_mats.append(mat)
        return obj, mat

    def _add_area_light(name: str, pos: Tuple[float, float, float], target: Tuple[float, float, float],
                        energy: float, color: Tuple[float, float, float], size: float) -> Any:
        ldata = bpy.data.lights.new(name, type="AREA")
        ldata.energy = energy
        ldata.color = color
        ldata.size = size
        lobj = bpy.data.objects.new(name, ldata)
        studio_coll.objects.link(lobj)
        _aim_camera(lobj, pos, target)
        temp_lights.append(ldata)
        return lobj

    try:
        with _BlenderQALock(lock_path, asset_id=asset_id):
            scene.render.engine = "BLENDER_EEVEE"
            if hasattr(scene, "eevee"):
                if hasattr(scene.eevee, "use_raytracing"):
                    scene.eevee.use_raytracing = True
                if hasattr(scene.eevee, "taa_render_samples"):
                    scene.eevee.taa_render_samples = 32
                if hasattr(scene.eevee, "use_shadows"):
                    scene.eevee.use_shadows = True
            try:
                scene.view_settings.view_transform = "AgX"
                scene.view_settings.look = "AgX - Medium High Contrast"
                scene.view_settings.exposure = 0.0
            except Exception:
                pass

            scene.render.resolution_x = 960
            scene.render.resolution_y = 540
            scene.render.resolution_percentage = 100
            scene.render.image_settings.file_format = "PNG"

            cam_data = bpy.data.cameras.new("_QA_Cam")
            cam_data.clip_start = 0.02
            cam_data.clip_end = 500.0
            cam_obj = bpy.data.objects.new("_QA_Cam", cam_data)
            studio_coll.objects.link(cam_obj)
            scene.camera = cam_obj
            temp_cams.append(cam_data)

            # #E9EFF6 en lineal (~0.815, 0.863, 0.913)
            studio_rgb = (0.815, 0.863, 0.913)
            floor_studio_rgb = (0.715, 0.775, 0.855)
            w_studio = _make_world("_QA_World_Studio", studio_rgb, 1.1)
            w_dark = _make_world("_QA_World_Dark", (0.005, 0.007, 0.011), 0.25)
            floor_obj, floor_mat = _make_floor("_QA_Floor", floor_studio_rgb, 0.88)

            dist_base = max(2.2, radius * 3.1)
            light_scale = (dist_base / 5.0) ** 2
            key_l = _add_area_light(
                "_QA_Key",
                (cx + dist_base * 0.9, cy - dist_base * 0.9, cz + dist_base * 0.85),
                (cx, cy, cz),
                energy=1200.0 * light_scale,
                color=(1.0, 0.98, 0.95),
                size=max(1.5, max_dim * 0.7),
            )
            fill_l = _add_area_light(
                "_QA_Fill",
                (cx - dist_base * 1.1, cy - dist_base * 0.5, cz + dist_base * 0.4),
                (cx, cy, cz),
                energy=450.0 * light_scale,
                color=(0.86, 0.92, 1.0),
                size=max(2.0, max_dim * 0.9),
            )
            rim_l = _add_area_light(
                "_QA_Rim",
                (cx - dist_base * 0.6, cy + dist_base * 1.1, cz + dist_base * 0.9),
                (cx, cy, cz),
                energy=750.0 * light_scale,
                color=(0.94, 0.97, 1.0),
                size=max(1.5, max_dim * 0.6),
            )

            panel_files = {
                "tl": tmp_dir / "panel_tl.png",
                "tr": tmp_dir / "panel_tr.png",
                "bl": tmp_dir / "panel_bl.png",
                "br": tmp_dir / "panel_br.png",
            }

            # --- Panel 1 (Top-Left): 3/4 Studio #E9EFF6 ---
            scene.world = w_studio
            cam_data.type = "PERSP"
            cam_data.lens = 50.0
            az = math.radians(40.0)
            el = math.radians(22.0)
            d1 = dist_base * 1.05
            eye1 = (
                cx + d1 * math.cos(el) * math.sin(az),
                cy - d1 * math.cos(el) * math.cos(az),
                cz + d1 * math.sin(el),
            )
            _aim_camera(cam_obj, eye1, (cx, cy, cz))
            scene.render.filepath = str(panel_files["tl"])
            bpy.ops.render.render(write_still=True)

            # --- Panel 2 (Top-Right): Macro Detail ---
            cam_data.lens = 85.0
            macro_target = tuple(
                spec.get("macro_focus_point", [cx, cy, cz + 0.15 * dz])
            )
            d2 = max(0.85, max_dim * 0.58)
            eye2 = (
                macro_target[0] + d2 * 0.65,
                macro_target[1] - d2 * 0.85,
                macro_target[2] + d2 * 0.35,
            )
            _aim_camera(cam_obj, eye2, macro_target)
            key_l.data.energy *= 1.35
            scene.render.filepath = str(panel_files["tr"])
            bpy.ops.render.render(write_still=True)
            key_l.data.energy /= 1.35

            # --- Panel 3 (Bottom-Left): Side Elevation + 1.75 m Silhouette ---
            human_x = mn[0] - max(0.75, 0.12 * dx)
            human_obj = _spawn_human_silhouette_175m(studio_coll, human_x, cy)
            temp_meshes.append(human_obj.data)
            temp_mats.extend(list(human_obj.data.materials))

            cam_data.type = "ORTHO"
            span_w = (mx[0] - (human_x - 0.35))
            span_h = max(dz, 1.85)
            cam_data.ortho_scale = max(span_w * 1.12, span_h * (16.0 / 9.0) * 1.15)
            elev_cx = 0.5 * ((human_x - 0.25) + mx[0])
            elev_cz = 0.5 * max(dz, 1.75)
            _aim_camera(
                cam_obj,
                (elev_cx, cy - max(12.0, max_dim * 3.0), elev_cz),
                (elev_cx, cy, elev_cz),
            )
            scene.render.filepath = str(panel_files["bl"])
            bpy.ops.render.render(write_still=True)
            bpy.data.objects.remove(human_obj, do_unlink=True)

            # --- Panel 4 (Bottom-Right): Dark Industrial ---
            scene.world = w_dark
            bsdf_fl = next(n for n in floor_mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
            bsdf_fl.inputs["Base Color"].default_value = (0.010, 0.013, 0.018, 1.0)
            bsdf_fl.inputs["Roughness"].default_value = 0.55

            key_l.data.color = (1.0, 0.84, 0.65)
            key_l.data.energy = 1600.0 * light_scale
            _aim_camera(
                key_l,
                (cx + 0.3 * dist_base, cy - 0.5 * dist_base, cz + max(2.5, dz * 1.6)),
                (cx, cy, cz),
            )
            fill_l.data.energy = 120.0 * light_scale
            rim_l.data.color = (0.52, 0.78, 1.0)
            rim_l.data.energy = 1350.0 * light_scale

            cam_data.type = "PERSP"
            cam_data.lens = 50.0
            _aim_camera(cam_obj, eye1, (cx, cy, cz))
            scene.render.filepath = str(panel_files["br"])
            bpy.ops.render.render(write_still=True)

            # --- Composición 2x2 1920x1080 en numpy + bpy.data.images ---
            canvas = np.zeros((1080, 1920, 4), dtype=np.float32)

            def _load_panel(p: Path) -> np.ndarray:
                img = bpy.data.images.load(str(p), check_existing=False)
                try:
                    arr = np.empty(960 * 540 * 4, dtype=np.float32)
                    img.pixels.foreach_get(arr)
                    return arr.reshape((540, 960, 4))
                finally:
                    bpy.data.images.remove(img)

            # Bottom-up row ordering en Blender
            canvas[540:1080, 0:960] = _load_panel(panel_files["tl"])
            canvas[540:1080, 960:1920] = _load_panel(panel_files["tr"])
            canvas[0:540, 0:960] = _load_panel(panel_files["bl"])
            canvas[0:540, 960:1920] = _load_panel(panel_files["br"])

            # Líneas divisorias 2 px
            canvas[:, 959:961] = (0.08, 0.10, 0.13, 1.0)
            canvas[539:541, :] = (0.08, 0.10, 0.13, 1.0)

            _stamp_text_rgba(canvas, "3/4 STUDIO #E9EFF6", 14, 14, scale=2)
            _stamp_text_rgba(canvas, "MACRO DETAIL", 974, 14, scale=2)
            _stamp_text_rgba(canvas, "SIDE + 1.75M REF", 14, 554, scale=2)
            _stamp_text_rgba(canvas, "DARK INDUSTRIAL", 974, 554, scale=2)

            sheet_img = bpy.data.images.new(
                f"_QA_Sheet_{asset_id}", width=1920, height=1080, alpha=True
            )
            try:
                sheet_img.pixels.foreach_set(canvas.ravel())
                sheet_img.filepath_raw = str(out_path)
                sheet_img.file_format = "PNG"
                sheet_img.save()
            finally:
                bpy.data.images.remove(sheet_img)

        return out_path
    finally:
        scene.camera = prev_cam
        scene.world = prev_world
        scene.render.engine = prev_engine
        scene.render.resolution_x = prev_rx
        scene.render.resolution_y = prev_ry
        scene.render.resolution_percentage = prev_pct
        scene.render.image_settings.file_format = prev_fmt
        scene.render.filepath = prev_fp

        for o in list(studio_coll.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(studio_coll)
        for me in temp_meshes:
            if me and me.users == 0:
                bpy.data.meshes.remove(me)
        for mat in temp_mats:
            if mat and mat.users == 0:
                bpy.data.materials.remove(mat)
        for w in temp_worlds:
            if w and w.users == 0:
                bpy.data.worlds.remove(w)
        for ld in temp_lights:
            if ld and ld.users == 0:
                bpy.data.lights.remove(ld)
        for cd in temp_cams:
            if cd and cd.users == 0:
                bpy.data.cameras.remove(cd)

        shutil.rmtree(tmp_dir, ignore_errors=True)


# ==============================================================================
# CLI
# ==============================================================================


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--spec", help="Ruta al spec_3d.json del activo")
    ap.add_argument("--render-sheet", action="store_true", help="Generar hoja 2x2 1920x1080")
    ap.add_argument("--sheet-out", help="Ruta de salida personalizada para el PNG")
    ap.add_argument("--verify-glb", help="Ruta al .glb Perfil A para validar")
    ap.add_argument("--max-tris", type=int, default=60000)
    ap.add_argument("--json-out", help="Guardar informe JSON en disco")
    return ap.parse_args(list(argv))


def main() -> int:
    args = _parse_args(sys.argv[1:])
    report: Dict[str, Any] = {}
    overall_pass = True

    if args.verify_glb:
        glb_rep = verify_glb(
            args.verify_glb,
            spec_path=args.spec,
            max_tris=args.max_tris,
        )
        report["glb_verification"] = glb_rep
        if glb_rep["status"] != "PASS":
            overall_pass = False

    if args.spec and not args.verify_glb:
        blend_rep = audit_blend_against_spec(args.spec)
        report["blend_audit"] = blend_rep
        if blend_rep["status"] != "PASS":
            overall_pass = False

    if args.render_sheet:
        if not args.spec:
            raise ValueError("--render-sheet requiere --spec <spec_3d.json>")
        sheet_path = render_qa_contact_sheet(args.spec, sheet_out=args.sheet_out)
        report["qa_sheet_path"] = str(sheet_path)

    report["overall_status"] = "PASS" if overall_pass else "FAIL"
    out_str = json.dumps(report, indent=2, ensure_ascii=False)
    print(out_str)

    if args.json_out:
        Path(args.json_out).write_text(out_str, encoding="utf-8")

    return 0 if overall_pass else 1


if __name__ == "__main__":
    sys.exit(main())
