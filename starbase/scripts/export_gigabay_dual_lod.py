#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
export_gigabay_dual_lod.py
==========================
Block A6 / M0.1-3D dual-LOD exporter for `gigabay.blend`:
  - CRITICAL: Excludes by EXACT collection names:
      {"07_Cameras_Lights", "08_Vehicles_Staging", "09_SPMT_Horizontal_Cradles", "10_Booster_Horizontal_Lift"}
    and explicitly includes only architectural/cell/MCC collections — NEVER filters by prefix "01_" / "02_"!
  - Exports:
      1) production_site/gigabay_lod0_webgl.glb (< 58,000 instanced_tris):
           01-03, 05-06 (35,704) + WorkCell_LOD0_Mesh (<= 500 tris x 24 = <= 12,000) +
           11_Gigabay_Mission_Control_Center (1,680) => ~49,000 inst_tris.
      2) production_site/gigabay_interior_hero.glb (<= 240,000 instanced_tris):
           01-06 (incl. Row_CE_6x, Row_CW_6x, Row_E_6x, Row_W_6x) + 11_Gigabay_Mission_Control_Center => 232,132 inst_tris.
  - All materials strictly clamped Perfil A WebGL (Metallic<=0.50, Roughness>=0.36, zero Coat/Aniso/Trans).
  - Uncompressed glTF 2.0, export_yup=True, export_apply=True. Never modifies gigabay.blend!
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import List, Set, Tuple

import bmesh
import bpy
from mathutils import Matrix, Vector

BASE = Path(r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship")
GIGA_BLEND = BASE / "Blender" / "starbase" / "gigabay.blend"
OUT_DIR = BASE / "web_simulador" / "models" / "starbase" / "production_site"
OUT_LOD0 = OUT_DIR / "gigabay_lod0_webgl.glb"
OUT_HERO = OUT_DIR / "gigabay_interior_hero.glb"

EXACT_EXCLUDE_COLLECTIONS: Set[str] = {
    "07_Cameras_Lights",
    "08_Vehicles_Staging",
    "09_SPMT_Horizontal_Cradles",
    "10_Booster_Horizontal_Lift",
}

INCLUDE_COLLECTIONS: Tuple[str, ...] = (
    "01_Exterior_Envelope",
    "02_Interior_Shell_And_Glazing",
    "03_Primary_Steel_Structure",
    "04_Work_Cells_24x",
    "Row_CE_6x",
    "Row_CW_6x",
    "Row_E_6x",
    "Row_W_6x",
    "05_Overhead_Cranes_400t",
    "06_Cores_Stairs_And_Lighting",
    "11_Gigabay_Mission_Control_Center",
)


def _clamp_materials_perfil_a(objs: List[bpy.types.Object]) -> None:
    seen = set()
    for o in objs:
        if o.type != 'MESH' or not o.data:
            continue
        for m in o.data.materials:
            if m is None or m.name in seen or not m.node_tree:
                continue
            seen.add(m.name)
            bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf is None:
                continue
            bc = tuple(bsdf.inputs["Base Color"].default_value)
            met = min(max(float(bsdf.inputs["Metallic"].default_value), 0.0), 0.50)
            rgh = max(float(bsdf.inputs["Roughness"].default_value), 0.36)
            alp = float(bsdf.inputs["Alpha"].default_value) if "Alpha" in bsdf.inputs else 1.0
            emc = tuple(bsdf.inputs["Emission Color"].default_value) if "Emission Color" in bsdf.inputs else (0.0, 0.0, 0.0, 1.0)
            ems = float(bsdf.inputs["Emission Strength"].default_value) if "Emission Strength" in bsdf.inputs else 0.0
            nt = m.node_tree
            nt.nodes.clear()
            out_n = nt.nodes.new("ShaderNodeOutputMaterial")
            nb = nt.nodes.new("ShaderNodeBsdfPrincipled")
            nt.links.new(nb.outputs["BSDF"], out_n.inputs["Surface"])
            nb.inputs["Base Color"].default_value = bc
            nb.inputs["Metallic"].default_value = met
            nb.inputs["Roughness"].default_value = rgh
            if "Alpha" in nb.inputs:
                nb.inputs["Alpha"].default_value = alp
            if "Emission Color" in nb.inputs and ems > 0.0:
                nb.inputs["Emission Color"].default_value = emc
                nb.inputs["Emission Strength"].default_value = ems


def _collect_allowed_objects() -> List[bpy.types.Object]:
    # Build exact exclusion set (objects belonging to any exact excluded collection)
    excluded_ptrs: Set[int] = set()
    for exc_name in EXACT_EXCLUDE_COLLECTIONS:
        ec = bpy.data.collections.get(exc_name)
        if ec:
            for o in ec.all_objects:
                excluded_ptrs.add(o.as_pointer())

    allowed: List[bpy.types.Object] = []
    seen: Set[int] = set()

    # Always keep gigabay_Root
    root = bpy.data.objects.get("gigabay_Root")
    if root and root.as_pointer() not in excluded_ptrs:
        allowed.append(root)
        seen.add(root.as_pointer())

    for cname in INCLUDE_COLLECTIONS:
        col = bpy.data.collections.get(cname)
        if col is None:
            continue
        for o in col.all_objects:
            ptr = o.as_pointer()
            if ptr in seen or ptr in excluded_ptrs:
                continue
            if o.type in ('MESH', 'EMPTY'):
                allowed.append(o)
                seen.add(ptr)
    return allowed


def _build_workcell_lod0_mesh(src_mesh: bpy.types.Mesh) -> bpy.types.Mesh:
    """Builds a crisp <= 500-tri WorkCell_LOD0_Mesh matching WorkCell_Static_Mesh footprint & 12 platform tiers."""
    xs = [v.co.x for v in src_mesh.vertices]
    ys = [v.co.y for v in src_mesh.vertices]
    zs = [v.co.z for v in src_mesh.vertices]
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    z0, z1 = min(zs), max(zs)

    bm = bmesh.new()
    def _box(ax0, ax1, ay0, ay1, az0, az1, mi):
        m = Matrix.Translation((0.5*(ax0+ax1), 0.5*(ay0+ay1), 0.5*(az0+az1))) @ Matrix.Diagonal((max(0.05, ax1-ax0), max(0.05, ay1-ay0), max(0.05, az1-az0), 1.0))
        r = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
        vs = set(r["verts"])
        for f in bm.faces:
            if all(v in vs for v in f.verts):
                f.material_index = mi

    # 4 corner structural columns (4 * 12 = 48 tris)
    for cx in (x0 + 0.35, x1 - 0.35):
        for cy in (y0 + 0.35, y1 - 0.35):
            _box(cx - 0.25, cx + 0.25, cy - 0.25, cy + 0.25, z0, z1, 0)
    # 12 platform slabs with side depth (12 * 3 slabs = 36 boxes max, 12*12=144 tris — wait, keep C-shape using 3 slabs or 1 solid slab with rear wall!)
    # Use 12 perimeter C-decks (rear + 2 side arms = 36 boxes = 432 tris + 4 cols = 480 tris <= 500 tris!)
    # Actually 12 floors * 2 boxes (side shelf + front beam) + 4 cols = 28 boxes = 336 tris <= 500 tris!
    levels = [7.5, 14.5, 21.5, 28.5, 35.5, 42.5, 49.5, 56.5, 63.5, 70.5, 77.5, 84.5]
    for lz in levels:
        # Left & right side deck strips (keeps center open for rocket silhouette)
        _box(x0 + 0.2, x1 - 0.2, y0 + 0.2, y0 + 2.4, lz - 0.22, lz, 0)
        _box(x0 + 0.2, x1 - 0.2, y1 - 2.4, y1 - 0.2, lz - 0.22, lz, 0)
        # Back rear walkway strip
        _box(x0 + 0.2, x0 + 2.2, y0 + 2.4, y1 - 2.4, lz - 0.22, lz, 1)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("WorkCell_LOD0_Mesh")
    bm.to_mesh(me)
    bm.free()
    # Reuse white steel + grating materials from source mesh
    for i in range(min(2, len(src_mesh.materials))):
        me.materials.append(src_mesh.materials[i])
    if len(me.materials) == 0 and len(src_mesh.materials) > 0:
        me.materials.append(src_mesh.materials[0])
    me.calc_loop_triangles()
    assert len(me.loop_triangles) <= 500, f"WorkCell_LOD0_Mesh too heavy: {len(me.loop_triangles)}"
    print(f"[LOD0] WorkCell_LOD0_Mesh built: {len(me.loop_triangles)} tris/inst (x24 = {len(me.loop_triangles)*24:,})")
    return me


def _export_set(objs: List[bpy.types.Object], out_glb: Path, cap: int) -> Tuple[int, int]:
    keep_set = set(objs)
    for o in list(bpy.data.objects):
        if o not in keep_set:
            bpy.data.objects.remove(o, do_unlink=True)
    _clamp_materials_perfil_a(objs)
    bpy.context.view_layer.update()
    u_seen = set(); u = 0; inst = 0
    for o in bpy.data.objects:
        if o.type == 'MESH' and o.data:
            o.data.calc_loop_triangles()
            inst += len(o.data.loop_triangles)
            if o.data.name not in u_seen:
                u_seen.add(o.data.name)
                u += len(o.data.loop_triangles)
    bpy.ops.object.select_all(action='DESELECT')
    for o in bpy.data.objects:
        if o.type in ('MESH', 'EMPTY'):
            o.hide_viewport = False
            o.select_set(True)
    out_glb.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(out_glb),
        export_format='GLB',
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_materials='EXPORT',
        export_cameras=False,
        export_lights=False,
    )
    print(f"[GIGABAY DUAL-LOD] {out_glb.name}: unique={u:,} inst={inst:,} (cap={cap:,}) | {out_glb.stat().st_size/1024:.1f} KB")
    assert inst <= cap, f"{out_glb.name} exceeded {cap}: {inst}"
    return u, inst


def main() -> None:
    bpy.context.preferences.filepaths.save_version = 0

    # 1. Hero Interior GLB (01..06 + Row_* + 11_MCC <= 240,000)
    bpy.ops.wm.open_mainfile(filepath=str(GIGA_BLEND))
    hero_objs = _collect_allowed_objects()
    _export_set(hero_objs, OUT_HERO, 240000)

    # 2. LOD0 WebGL GLB (01..03, 05..06 + 24x WorkCell_LOD0_Mesh + 11_MCC < 58,000)
    bpy.ops.wm.open_mainfile(filepath=str(GIGA_BLEND))
    lod0_objs = _collect_allowed_objects()
    wc_src = bpy.data.meshes.get("WorkCell_Static_Mesh")
    if wc_src is not None:
        lod0_me = _build_workcell_lod0_mesh(wc_src)
        swapped = 0
        for o in lod0_objs:
            if o.type == 'MESH' and o.data == wc_src:
                o.data = lod0_me
                swapped += 1
        print(f"[LOD0] Swapped {swapped} WorkCell instances -> WorkCell_LOD0_Mesh")
    _export_set(lod0_objs, OUT_LOD0, 57999)


if __name__ == "__main__":
    main()
