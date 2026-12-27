#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
check_glb_instanced_tris.py
===========================
Inspects a glTF 2.0 binary (.glb) and reports:
  - unique_tris (sum of unique meshes[] primitives, matching legacy validar_glb.py)
  - instanced_tris (true rendered triangle count walking scene graph nodes +
    EXT_mesh_gpu_instancing instance counts, handling TRIANGLES/TRIANGLE_STRIP/TRIANGLE_FAN)
  - PBR WebGL Perfil A compliance (Metallic <= 0.50, Roughness >= 0.36,
    zero Coat/Anisotropic/Transmission extensions)
  - CTRL_* nodes present
  - Optional --max-instanced-tris exit-code enforcement and --require-node checks
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path
from typing import Dict, List, Set

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def _prim_tris(prim: dict, accessors: List[dict]) -> int:
    mode = prim.get("mode", 4)  # default TRIANGLES
    if "indices" in prim:
        idx_i = prim["indices"]
        count = accessors[idx_i].get("count", 0) if idx_i < len(accessors) else 0
    else:
        pos_i = prim.get("attributes", {}).get("POSITION")
        count = accessors[pos_i].get("count", 0) if (pos_i is not None and pos_i < len(accessors)) else 0
    if mode == 4:  # TRIANGLES
        return count // 3
    if mode in (5, 6):  # TRIANGLE_STRIP / TRIANGLE_FAN
        return max(0, count - 2)
    return 0


def _gpu_instance_count(node: dict, accessors: List[dict]) -> int:
    ext = node.get("extensions", {}).get("EXT_mesh_gpu_instancing")
    if not ext:
        return 1
    attrs = ext.get("attributes", {})
    for key in ("TRANSLATION", "ROTATION", "SCALE"):
        acc_i = attrs.get(key)
        if acc_i is not None and acc_i < len(accessors):
            return max(1, int(accessors[acc_i].get("count", 1)))
    if attrs:
        first_acc = next(iter(attrs.values()))
        if first_acc < len(accessors):
            return max(1, int(accessors[first_acc].get("count", 1)))
    return 1


def inspect_glb_instanced(glb_path: Path) -> dict:
    if not glb_path.is_file():
        raise FileNotFoundError(f"GLB not found: {glb_path}")
    data = glb_path.read_bytes()
    if len(data) < 20:
        raise ValueError(f"GLB too small ({len(data)} bytes): {glb_path}")
    magic, version, _ = struct.unpack_from("<III", data, 0)
    if magic != 0x46546C67 or version != 2:
        raise ValueError(f"Invalid glTF 2.0 header in {glb_path}")
    chunk_len, chunk_type = struct.unpack_from("<II", data, 12)
    if chunk_type != 0x4E4F534A:
        raise ValueError(f"First chunk is not JSON in {glb_path}")

    gltf = json.loads(data[20:20 + chunk_len].decode("utf-8"))
    nodes = gltf.get("nodes", [])
    meshes = gltf.get("meshes", [])
    materials = gltf.get("materials", [])
    accessors = gltf.get("accessors", [])
    scenes = gltf.get("scenes", [])

    mesh_tris: List[int] = [
        sum(_prim_tris(p, accessors) for p in m.get("primitives", []))
        for m in meshes
    ]
    unique_tris = sum(mesh_tris)

    # Compute instanced_tris by walking scene graph from default scene (or all scenes if none set)
    instanced_tris = 0
    mesh_inst_counts: Dict[int, int] = {}
    node_visit_warnings: List[str] = []

    def walk(node_idx: int, parent_mult: int, stack: Set[int]) -> None:
        nonlocal instanced_tris
        if node_idx in stack or node_idx < 0 or node_idx >= len(nodes):
            node_visit_warnings.append(f"Cycle or invalid node idx {node_idx}")
            return
        node = nodes[node_idx]
        mult = parent_mult * _gpu_instance_count(node, accessors)
        m_idx = node.get("mesh")
        if m_idx is not None and 0 <= m_idx < len(mesh_tris):
            instanced_tris += mesh_tris[m_idx] * mult
            mesh_inst_counts[m_idx] = mesh_inst_counts.get(m_idx, 0) + mult
        stack.add(node_idx)
        for ch in node.get("children", []):
            walk(ch, mult, stack)
        stack.remove(node_idx)

    if scenes:
        sc_idx = gltf.get("scene", 0)
        sc = scenes[sc_idx] if 0 <= sc_idx < len(scenes) else scenes[0]
        for root_idx in sc.get("nodes", []):
            walk(root_idx, 1, set())
    else:
        for i in range(len(nodes)):
            walk(i, 1, set())

    # Top 10 meshes by instanced tris
    top_meshes = sorted(
        (
            {
                "name": meshes[mi].get("name", f"mesh_{mi}"),
                "tris": mesh_tris[mi],
                "instances": cnt,
                "inst_tris": mesh_tris[mi] * cnt,
            }
            for mi, cnt in mesh_inst_counts.items()
        ),
        key=lambda x: x["inst_tris"],
        reverse=True,
    )[:10]

    # PBR WebGL Perfil A audit
    pbr_violations: List[str] = []
    for mi, mat in enumerate(materials):
        mname = mat.get("name", f"mat_{mi}")
        pbr = mat.get("pbrMetallicRoughness", {})
        metallic = float(pbr.get("metallicFactor", 1.0))  # glTF default is 1.0 if omitted!
        roughness = float(pbr.get("roughnessFactor", 1.0))  # glTF default is 1.0 if omitted!
        if metallic > 0.5001:
            pbr_violations.append(f"{mname}: metallic={metallic:.3f} > 0.50")
        if roughness < 0.3599:
            pbr_violations.append(f"{mname}: roughness={roughness:.3f} < 0.36")
        exts = mat.get("extensions", {})
        for bad_ext in ("KHR_materials_clearcoat", "KHR_materials_anisotropy", "KHR_materials_transmission"):
            if bad_ext in exts:
                ext_val = exts[bad_ext]
                pbr_violations.append(f"{mname}: has {bad_ext}={ext_val}")

    # Check compression extensions
    exts_used = gltf.get("extensionsUsed", [])
    bad_comp = [e for e in exts_used if e in ("EXT_meshopt_compression", "KHR_texture_basisu", "KHR_draco_mesh_compression")]

    # Collect CTRL_* nodes
    ctrl_nodes = [n.get("name", "") for n in nodes if n.get("name", "").startswith("CTRL_")]
    all_node_names = [n.get("name", "") for n in nodes]

    # Bounding box from POSITION accessors in world-node-untransformed space (for sanity)
    mins = [float("inf"), float("inf"), float("inf")]
    maxs = [float("-inf"), float("-inf"), float("-inf")]
    for m in meshes:
        for prim in m.get("primitives", []):
            pos_i = prim.get("attributes", {}).get("POSITION")
            if pos_i is not None and pos_i < len(accessors):
                acc = accessors[pos_i]
                if "min" in acc and "max" in acc and len(acc["min"]) == 3:
                    for i in range(3):
                        mins[i] = min(mins[i], acc["min"][i])
                        maxs[i] = max(maxs[i], acc["max"][i])

    return {
        "file": str(glb_path),
        "size_mb": round(len(data) / (1024 * 1024), 3),
        "nodes_count": len(nodes),
        "meshes_count": len(meshes),
        "materials_count": len(materials),
        "unique_tris": unique_tris,
        "instanced_tris": instanced_tris,
        "extensions_used": exts_used,
        "forbidden_compression": bad_comp,
        "pbr_violations": pbr_violations,
        "ctrl_nodes": ctrl_nodes,
        "top_meshes_by_inst_tris": top_meshes,
        "warnings": node_visit_warnings,
        "all_node_names_count": len(all_node_names),
        "_all_node_names": all_node_names,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--glb", required=True, help="Path to .glb")
    ap.add_argument("--max-instanced-tris", type=int, default=0, help="Fail if instanced_tris >= limit (0=no limit)")
    ap.add_argument("--strict-pbr", action="store_true", help="Fail if any PBR violation or forbidden compression")
    ap.add_argument("--require-node", action="append", default=[], help="Node name that must exist (repeatable)")
    ap.add_argument("--brief", action="store_true", help="Omit top_meshes detail")
    args = ap.parse_args()

    res = inspect_glb_instanced(Path(args.glb))
    all_names = set(res.pop("_all_node_names"))
    missing_nodes = [nm for nm in args.require_node if nm not in all_names]
    res["missing_required_nodes"] = missing_nodes
    if args.brief:
        res.pop("top_meshes_by_inst_tris", None)

    print(json.dumps(res, indent=2, ensure_ascii=False))

    failed = False
    if args.max_instanced_tris > 0 and res["instanced_tris"] >= args.max_instanced_tris:
        print(f"FAIL: instanced_tris={res['instanced_tris']} >= limit={args.max_instanced_tris}", file=sys.stderr)
        failed = True
    if args.strict_pbr and (res["pbr_violations"] or res["forbidden_compression"]):
        print(f"FAIL: PBR/compression violations found: {len(res['pbr_violations'])} PBR, {res['forbidden_compression']}", file=sys.stderr)
        failed = True
    if missing_nodes:
        print(f"FAIL: Missing required nodes: {missing_nodes}", file=sys.stderr)
        failed = True
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
