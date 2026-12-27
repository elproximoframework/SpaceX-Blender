#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
export_legacy_webgl_overrides.py
================================
Read-only import of the 3 pre-M0 legacy GLBs from `web_simulador/models/starbase/`,
decimates high-tri / instanced meshes cleanly (preserving node names & instancing),
strips forbidden BSDF extensions / clamps PBR to Perfil A WebGL (`M <= 0.50, R >= 0.36`,
zero Coat / Anisotropic / Transmission), and exports uncompressed glTF 2.0 overrides
EXCLUSIVELY to `juego_starfactory_web/.cache/m0_overrides/<zone>/<file>.glb`.

NEVER overwrites `web_simulador/models/` or any `.blend` file!
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Callable, Dict, List

import bpy

R = Path(r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship")
SRC_BASE = R / "web_simulador" / "models" / "starbase"
OUT_BASE = R / "juego_starfactory_web" / ".cache" / "m0_overrides"
CHECKER = R / "Blender" / "starbase" / "scripts" / "check_glb_instanced_tris.py"


def _clear_scene() -> None:
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for col in list(bpy.data.collections):
        bpy.data.collections.remove(col)
    for pool in (
        bpy.data.meshes,
        bpy.data.materials,
        bpy.data.images,
        bpy.data.lights,
        bpy.data.cameras,
        bpy.data.armatures,
    ):
        for item in list(pool):
            pool.remove(item)


def _strip_and_clamp_pbr_all() -> None:
    """Rebuild minimal BSDF_PRINCIPLED graph per material so glTF emits zero Coat/Aniso/Trans."""
    for mat in bpy.data.materials:
        if not mat.use_nodes or not mat.node_tree:
            continue
        nt = mat.node_tree
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
        if bsdf is None or out is None:
            continue

        base_col = tuple(bsdf.inputs["Base Color"].default_value)
        base_img = None
        if bsdf.inputs["Base Color"].is_linked:
            src_n = bsdf.inputs["Base Color"].links[0].from_node
            if src_n.type == "TEX_IMAGE" and src_n.image is not None:
                base_img = src_n.image

        metallic = float(bsdf.inputs["Metallic"].default_value) if "Metallic" in bsdf.inputs else 0.0
        metallic = max(0.0, min(0.50, metallic))

        roughness = float(bsdf.inputs["Roughness"].default_value) if "Roughness" in bsdf.inputs else 0.50
        roughness = max(0.36, min(1.0, roughness))

        alpha = float(bsdf.inputs["Alpha"].default_value) if "Alpha" in bsdf.inputs else 1.0
        em_col = tuple(bsdf.inputs["Emission Color"].default_value) if "Emission Color" in bsdf.inputs else (0.0, 0.0, 0.0, 1.0)
        em_str = float(bsdf.inputs["Emission Strength"].default_value) if "Emission Strength" in bsdf.inputs else 0.0

        # Clear all nodes except creating a minimal clean Principled graph
        for n in list(nt.nodes):
            nt.nodes.remove(n)
        new_out = nt.nodes.new("ShaderNodeOutputMaterial")
        new_out.location = (300, 0)
        new_bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        new_bsdf.location = (0, 0)
        new_bsdf.inputs["Base Color"].default_value = base_col
        if base_img is not None:
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = base_img
            tex.location = (-320, 120)
            nt.links.new(tex.outputs["Color"], new_bsdf.inputs["Base Color"])
            if alpha < 0.999:
                nt.links.new(tex.outputs["Alpha"], new_bsdf.inputs["Alpha"])
        new_bsdf.inputs["Metallic"].default_value = metallic
        new_bsdf.inputs["Roughness"].default_value = roughness
        new_bsdf.inputs["Alpha"].default_value = alpha
        if "Emission Color" in new_bsdf.inputs:
            new_bsdf.inputs["Emission Color"].default_value = em_col
        if "Emission Strength" in new_bsdf.inputs:
            new_bsdf.inputs["Emission Strength"].default_value = em_str
        # Zero forbidden Perfil A channels
        for key in ("Coat Weight", "Anisotropic", "Transmission Weight"):
            if key in new_bsdf.inputs:
                new_bsdf.inputs[key].default_value = 0.0
        nt.links.new(new_bsdf.outputs["BSDF"], new_out.inputs["Surface"])


def _mesh_tri_count(mesh: bpy.types.Mesh) -> int:
    return sum(max(0, len(p.vertices) - 2) for p in mesh.polygons)


def _decimate_unique_meshes(ratio_fn: Callable[[str, int], float]) -> Dict[str, tuple[int, int]]:
    """Apply DECIMATE once per unique mesh datablock (preserving multi-user instancing)."""
    scene = bpy.context.scene
    report: Dict[str, tuple[int, int]] = {}
    users_by_mesh: Dict[bpy.types.Mesh, List[bpy.types.Object]] = {}
    for obj in bpy.data.objects:
        if obj.type == "MESH" and obj.data is not None:
            users_by_mesh.setdefault(obj.data, []).append(obj)

    for mesh, users in list(users_by_mesh.items()):
        tris_before = _mesh_tri_count(mesh)
        ratio = ratio_fn(mesh.name, tris_before)
        if ratio >= 0.999 or tris_before < 16:
            continue
        tmp_mesh = mesh.copy()
        tmp_obj = bpy.data.objects.new(f"_DEC_TMP_{mesh.name}", tmp_mesh)
        scene.collection.objects.link(tmp_obj)
        bpy.ops.object.select_all(action="DESELECT")
        tmp_obj.select_set(True)
        bpy.context.view_layer.objects.active = tmp_obj
        mod = tmp_obj.modifiers.new("Decimate_WebGL", type="DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = ratio
        mod.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=mod.name)
        tris_after = _mesh_tri_count(tmp_mesh)
        orig_name = mesh.name
        for u in users:
            u.data = tmp_mesh
        bpy.data.objects.remove(tmp_obj, do_unlink=True)
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)
        tmp_mesh.name = orig_name
        report[orig_name] = (tris_before, tris_after)
    return report


def _export_override(
    rel_path: str,
    cap_inst_tris: int,
    ratio_fn: Callable[[str, int], float],
) -> None:
    src = SRC_BASE / rel_path
    dst = OUT_BASE / rel_path
    assert src.is_file(), f"Missing source GLB: {src}"
    dst.parent.mkdir(parents=True, exist_ok=True)

    _clear_scene()
    bpy.ops.import_scene.gltf(filepath=str(src))
    dec_report = _decimate_unique_meshes(ratio_fn)
    _strip_and_clamp_pbr_all()

    bpy.ops.export_scene.gltf(
        filepath=str(dst),
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_materials="EXPORT",
        export_texcoords=True,
        export_normals=True,
        export_tangents=False,
        export_draco_mesh_compression_enable=False,
    )

    out = subprocess.check_output(
        [
            "python",
            str(CHECKER),
            "--glb",
            str(dst),
            "--max-instanced-tris",
            str(cap_inst_tris),
            "--strict-pbr",
            "--brief",
        ],
        text=True,
    )
    meta = json.loads(out)
    print(
        f"[OVERRIDE OK] {rel_path} | kb={meta['size_mb']*1024:.1f} "
        f"| unique={meta['unique_tris']} | inst={meta['instanced_tris']} (cap={cap_inst_tris}) "
        f"| pbr={len(meta['pbr_violations'])} | decimated_meshes={len(dec_report)}"
    )
    for nm, (b, a) in sorted(dec_report.items(), key=lambda kv: -kv[1][0])[:8]:
        print(f"    {nm}: {b} -> {a}")


def main() -> None:
    # 1. part_ship_nosecone.glb: 36,971 -> < 30,000
    _export_override(
        "vehicle_parts/part_ship_nosecone.glb",
        29999,
        lambda nm, t: 0.72 if t >= 300 else (0.85 if t >= 100 else 1.0),
    )

    # 2. megabay_2.glb: 91,806 inst -> < 60,000
    def _mb2_ratio(nm: str, t: int) -> float:
        if "WorkCells_White_Towers" in nm:
            return 0.34
        if "Circular_Platforms" in nm:
            return 0.36
        if "Elevator_And_Stairs" in nm or "HighBar_And_Furniture" in nm:
            return 0.65
        if "Exoesqueleto" in nm:
            return 0.85
        if t >= 1200:
            return 0.65
        return 1.0

    _export_override("production_site/megabay_2.glb", 59999, _mb2_ratio)

    # 3. masseys_cryo_stands_tanks.glb: 230,424 inst -> < 60,000
    def _masseys_ratio(nm: str, t: int) -> float:
        if any(k in nm for k in ("Vaporizer", "TankH_", "TankV_", "Pump_Skid")):
            return 0.16
        if "PipeRack_A_Tuberias" in nm:
            return 0.22
        if t >= 500:
            return 0.24
        if t >= 120:
            return 0.35
        return 1.0

    _export_override("masseys_site/masseys_cryo_stands_tanks.glb", 59999, _masseys_ratio)


if __name__ == "__main__":
    main()
