#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
integrate_master_scenes.py
==========================
Integración determinista de activos Hero de maquinaria (MCH_01..MCH_40) en las
4 escenas maestras de Starbase (Blender 5.1.2):
  1. Blender/starbase/video_production/Starfactory_Produccion_Video.blend
  2. Blender/starbase/megabay_1.blend
  3. Blender/starbase/megabay_2.blend
  4. Blender/starbase/video_production/starbase_rollout_gse_video.blend

Características:
- Copias de seguridad previas verificadas en `_archivo/backups_blender/` (nunca sobrescribe).
- Carga limpia con `machinery_loader.load_machinery_asset(..., instance_mode="APPEND_DEDUP")`.
- Deduplicación de materiales consciente de firma de grafo de nodos (`DupMats == 0`)
  sin alterar colores/shaders distintos en vehículos o piezas preservadas.
- Proyección UV en BMesh (`machinery_geo_utils.ensure_mesh_uvs(..., method="BOX", scale=0.5)`)
  para garantizar `uv_pct >= 98.0%`.
- Validación de envolventes `ST01..ST06` (`±6.0 m`), holgura `BVHTree` y limpieza de `.blend1`/`.blend2`.
- Generación opcional (`--render-qa`) de comparativas visuales Antes/Después en
  `renders/machinery_integration_qa/` usando `_BlenderQALock` y directorio temporal OS.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import io
import math
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

import bpy
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

_MACH_DIR = str(Path(__file__).resolve().parent)
_SCRIPTS_DIR = str(Path(__file__).resolve().parents[1])
for _p in (_MACH_DIR, _SCRIPTS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import audit_machinery_asset  # noqa: E402
import config_paths as cp  # noqa: E402
import machinery_geo_utils as mgu  # noqa: E402
import machinery_loader as ml  # noqa: E402

try:
    import zstandard  # type: ignore
except ImportError:
    zstandard = None

_DUP_MAT_RE = re.compile(r"^(?P<base>.+)\.\d{3}$")

MASTER_SCENES: Dict[str, Path] = {
    "starfactory": Path(cp.STARBASE_DIR) / "video_production" / "Starfactory_Produccion_Video.blend",
    "megabay1": Path(cp.STARBASE_DIR) / "megabay_1.blend",
    "megabay2": Path(cp.STARBASE_DIR) / "megabay_2.blend",
    "rollout": Path(cp.STARBASE_DIR) / "video_production" / "starbase_rollout_gse_video.blend",
}

EXPECTED_STATIONS: Dict[str, Tuple[float, float]] = {
    "ST01": (82.0, 22.0),
    "ST02": (44.0, 22.0),
    "ST03": (6.0, 22.0),
    "ST04": (-32.0, 22.0),
    "ST05": (-68.0, 22.0),
    "ST06": (-228.0, 64.0),  # M0.3: Relocated into MB1_Rear_Raptor_Annex
}

LOUNGE_SKIP_UV_NAMES: Set[str] = {
    "MB2_Lounge_Mars_Astronaut_Mural",
    "MB_Lounge_Vidrio_NE",
    "MB_Lounge_Vidrio_NW",
    "MB_Lounge_Vidrio_SE",
    "MB_Lounge_Vidrio_SW",
}


# ==============================================================================
# BACKUPS, LIMPIEZA DE ESCENA, UV Y DEDUPLICACIÓN SEGURA DE MATERIALES
# ==============================================================================


def ensure_pre_machinery_backup(scene_path: Path) -> Path:
    """Garantiza copia de seguridad previa en `_archivo/backups_blender/` con cabecera `b'BLENDER'`."""
    dst = ml.backup_master_scene(scene_path, overwrite=False, timestamped=False)
    head = dst.read_bytes()[:7]
    if head != b"BLENDER":
        raw = dst.read_bytes()
        if raw[:4] == b"\x28\xb5\x2f\xfd" and zstandard is not None:
            dctx = zstandard.ZstdDecompressor()
            with io.BytesIO(raw) as bio, dctx.stream_reader(bio, read_across_frames=True) as sr:
                decomp = sr.read()
            if decomp[:7] != b"BLENDER":
                raise RuntimeError(f"Backup descomprimido sin cabecera BLENDER: {dst}")
            dst.write_bytes(decomp)
        else:
            raise RuntimeError(f"Backup inválido (cabecera {head!r}): {dst}")
    if dst.stat().st_size <= 64:
        raise RuntimeError(f"Backup vacío: {dst}")
    return dst


def _purge_orphans() -> None:
    try:
        bpy.ops.outliner.orphans_purge(
            do_local_ids=True, do_linked_ids=True, do_recursive=True
        )
    except Exception:
        pass


def _delete_objects(objs: Iterable[bpy.types.Object]) -> int:
    # Instantánea previa obligatoria: evita crash Collection_all_objects_next en Blender 5.1.2
    targets = list(objs)
    count = 0
    for obj in targets:
        try:
            bpy.data.objects.remove(obj, do_unlink=True)
            count += 1
        except ReferenceError:
            pass
    _purge_orphans()
    return count


def _delete_by_names(names: Sequence[str]) -> int:
    to_del = []
    for name in names:
        obj = bpy.data.objects.get(name)
        if obj is not None:
            to_del.append(obj)
    return _delete_objects(to_del)


def _material_signature(mat: bpy.types.Material) -> Tuple[Any, ...]:
    """Firma determinista del árbol de nodos y parámetros PBR para fusionar sin pérdida visual."""
    use_nodes = bool(getattr(mat, "use_nodes", False))
    dc = tuple(round(float(x), 5) for x in getattr(mat, "diffuse_color", (0.8, 0.8, 0.8, 1.0)))
    met = round(float(getattr(mat, "metallic", 0.0)), 5)
    rgh = round(float(getattr(mat, "roughness", 0.5)), 5)
    if not use_nodes or mat.node_tree is None:
        return ("NO_NODES", dc, met, rgh)

    nodes_sig = []
    for n in sorted(mat.node_tree.nodes, key=lambda nd: (nd.type, nd.name)):
        inp_vals = []
        for inp in n.inputs:
            if inp.is_linked:
                continue
            dv = getattr(inp, "default_value", None)
            if dv is None:
                continue
            if isinstance(dv, (int, float, bool)):
                inp_vals.append((inp.name, round(float(dv), 5)))
            else:
                try:
                    inp_vals.append((inp.name, tuple(round(float(x), 5) for x in dv)))
                except TypeError:
                    inp_vals.append((inp.name, str(dv)))
        img_fp = ""
        if n.type == "TEX_IMAGE" and getattr(n, "image", None) is not None:
            img_fp = n.image.filepath or n.image.name
        ng_name = ""
        if n.type == "GROUP" and getattr(n, "node_tree", None) is not None:
            ng_name = n.node_tree.name
        nodes_sig.append((n.type, tuple(inp_vals), img_fp, ng_name))

    links_sig = sorted(
        (lk.from_node.type, lk.from_socket.name, lk.to_node.type, lk.to_socket.name)
        for lk in mat.node_tree.links
    )
    return ("NODES", dc, met, rgh, tuple(nodes_sig), tuple(links_sig))


def dedup_all_scene_materials() -> Dict[str, int]:
    """
    Elimina todos los materiales `.NNN` en la escena de forma lossless:
    - Si la firma coincide con el material canónico (sin `.NNN`) o con otro ya procesado,
      remapea todas las referencias al canónico.
    - Si la firma es distinta (p. ej. `Material.001..024` en Raptor 3 / Flaps), renombra
      a `<base>_Var<NNN>` (sin sufijo `.NNN`) preservando exactamente el shader.
    - Purga materiales, node_groups e imágenes `.NNN` con 0 usuarios.
    """
    sig_cache: Dict[str, Tuple[Any, ...]] = {}
    for mat in list(bpy.data.materials):
        sig_cache[mat.name] = _material_signature(mat)

    remap: Dict[bpy.types.Material, bpy.types.Material] = {}
    sig_registry: Dict[Tuple[str, Tuple[Any, ...]], bpy.types.Material] = {}

    # Registrar materiales base limpios primero
    for mat in list(bpy.data.materials):
        if not _DUP_MAT_RE.match(mat.name):
            sig_registry[(mat.name, sig_cache[mat.name])] = mat

    merged = 0
    renamed = 0
    dup_mats = [m for m in list(bpy.data.materials) if _DUP_MAT_RE.match(m.name)]
    for mat in sorted(dup_mats, key=lambda m: m.name):
        m_re = _DUP_MAT_RE.match(mat.name)
        if not m_re:
            continue
        base = m_re.group("base")
        sig = sig_cache[mat.name]
        canon = bpy.data.materials.get(base)

        if canon is not None and canon is not mat and sig_cache.get(canon.name) == sig:
            remap[mat] = canon
            merged += 1
            continue

        if (base, sig) in sig_registry:
            target = sig_registry[(base, sig)]
            if target is not mat:
                remap[mat] = target
                merged += 1
                continue

        if canon is None:
            mat.name = base
            sig_cache[mat.name] = sig
            sig_registry[(base, sig)] = mat
            renamed += 1
        else:
            suffix_num = mat.name.rsplit(".", 1)[-1]
            cand_name = f"{base}_Var{suffix_num}"
            idx = 1
            while bpy.data.materials.get(cand_name) is not None or _DUP_MAT_RE.match(cand_name):
                cand_name = f"{base}_Var{suffix_num}_{idx}"
                idx += 1
            mat.name = cand_name
            sig_cache[mat.name] = sig
            sig_registry[(base, sig)] = mat
            renamed += 1

    # Aplicar remapeo en todas las mallas y slots
    if remap:
        for mesh in list(bpy.data.meshes):
            for idx, mat in enumerate(list(mesh.materials)):
                if mat in remap:
                    mesh.materials[idx] = remap[mat]
        for obj in list(bpy.data.objects):
            for slot in obj.material_slots:
                if slot.material in remap:
                    slot.material = remap[slot.material]

    # Eliminar huérfanos .NNN
    removed_mats = 0
    for mat in list(bpy.data.materials):
        if _DUP_MAT_RE.match(mat.name) or (mat in remap and mat.users == 0):
            if mat.users == 0:
                bpy.data.materials.remove(mat)
                removed_mats += 1

    # Repasar también node_groups e images .NNN con 0 usuarios
    for ng in list(bpy.data.node_groups):
        if _DUP_MAT_RE.match(ng.name) and ng.users == 0:
            bpy.data.node_groups.remove(ng)
    for img in list(bpy.data.images):
        if _DUP_MAT_RE.match(img.name) and img.users == 0:
            bpy.data.images.remove(img)

    _purge_orphans()
    remaining_dups = [m.name for m in bpy.data.materials if _DUP_MAT_RE.match(m.name)]
    return {
        "merged": merged,
        "renamed": renamed,
        "removed": removed_mats,
        "remaining_dups": len(remaining_dups),
    }


def ensure_collection_box_uvs(
    col_names: Sequence[str],
    skip_names: Optional[Set[str]] = None,
    scale: float = 0.5,
) -> int:
    """Proyecta Box-UV en todas las mallas no-`MCH_` de las colecciones dadas."""
    skip = skip_names or set()
    processed_meshes: Set[bpy.types.Mesh] = set()
    updated = 0
    for cname in col_names:
        col = bpy.data.collections.get(cname)
        if col is None:
            continue
        objs = list(col.all_objects)
        for obj in objs:
            if obj.type != "MESH" or obj.data is None:
                continue
            if obj.name.startswith("MCH_") or obj.name in skip:
                continue
            if obj.data in processed_meshes:
                continue
            processed_meshes.add(obj.data)
            pct = mgu.ensure_mesh_uvs(obj, method="BOX", scale=scale)
            if pct >= 98.0:
                updated += 1
    return updated


def _ensure_subcollection(name: str, parent_col: bpy.types.Collection) -> bpy.types.Collection:
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
    if col.name not in parent_col.children:
        parent_col.children.link(col)
    return col


def _link_exclusively_to_collection(obj: bpy.types.Object, target_col: bpy.types.Collection) -> None:
    if obj.name not in target_col.objects:
        target_col.objects.link(obj)
    for c in list(obj.users_collection):
        if c is not target_col:
            c.objects.unlink(obj)


def _save_clean_blend(path: Path) -> None:
    prefs = bpy.context.preferences
    prev_save_ver = prefs.filepaths.save_version
    try:
        prefs.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)
    finally:
        prefs.filepaths.save_version = prev_save_ver

    for ext in (".blend1", ".blend2"):
        resid = Path(str(path) + ext)
        if resid.exists():
            resid.unlink()


# ==============================================================================
# POSADO DE RIGS & VALIDACIONES GEOMÉTRICAS
# ==============================================================================


def _pose_mch08_robot(
    rig_obj: Optional[bpy.types.Object],
    rail_m: float,
    j2_deg: float,
    j3_deg: float,
    j5_deg: float,
) -> None:
    if rig_obj is None or rig_obj.type != "ARMATURE":
        return
    p = rig_obj.pose.bones
    if "Axis7_Rail" in p:
        p["Axis7_Rail"].location = (rail_m, 0.0, 0.0)
    if "J2_Shoulder" in p:
        p["J2_Shoulder"].rotation_mode = "XYZ"
        p["J2_Shoulder"].rotation_euler = (0.0, 0.0, math.radians(j2_deg))
    if "J3_Elbow" in p:
        p["J3_Elbow"].rotation_mode = "XYZ"
        p["J3_Elbow"].rotation_euler = (0.0, 0.0, math.radians(j3_deg))
    if "J5_Wrist" in p:
        p["J5_Wrist"].rotation_mode = "XYZ"
        p["J5_Wrist"].rotation_euler = (0.0, 0.0, math.radians(j5_deg))


def _pose_mch12_slew(rig_obj: Optional[bpy.types.Object], slew_deg: float) -> None:
    """Rota el mástil MCH_12 alrededor del eje vertical mundial Z (eje Y local del hueso)."""
    if rig_obj is None or rig_obj.type != "ARMATURE":
        return
    pb = rig_obj.pose.bones.get("CTRL_Mast_BaseRotateZ")
    if pb is not None:
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = (0.0, math.radians(slew_deg), 0.0)


def _pose_mch26_hook(rig_obj: Optional[bpy.types.Object], hook_drop_m: float) -> None:
    """Ajusta el descenso del gancho MCH_26 (eje Y local del hueso con límite [-45.0, 0.35])."""
    if rig_obj is None or rig_obj.type != "ARMATURE":
        return
    pb = rig_obj.pose.bones.get("CTRL_HookBlock_Z")
    if pb is not None:
        pb.location = (0.0, hook_drop_m, 0.0)


def _bvh_from_object(obj: bpy.types.Object, depsgraph: bpy.types.Depsgraph) -> Optional[BVHTree]:
    if obj.type != "MESH" or obj.data is None:
        return None
    ev = obj.evaluated_get(depsgraph)
    me = ev.to_mesh()
    try:
        if len(me.polygons) == 0:
            return None
        mw = ev.matrix_world
        verts = [mw @ v.co for v in me.vertices]
        polys = [tuple(p.vertices) for p in me.polygons]
        return BVHTree.FromPolygons(verts, polys)
    finally:
        ev.to_mesh_clear()


def _check_bvh_overlaps(
    group_a: Sequence[bpy.types.Object],
    group_b: Sequence[bpy.types.Object],
    depsgraph: bpy.types.Depsgraph,
) -> List[Tuple[str, str, int]]:
    trees_a = []
    for o in group_a:
        t = _bvh_from_object(o, depsgraph)
        if t is not None:
            trees_a.append((o.name, t))
    trees_b = []
    for o in group_b:
        t = _bvh_from_object(o, depsgraph)
        if t is not None:
            trees_b.append((o.name, t))

    hits = []
    for na, ta in trees_a:
        for nb, tb in trees_b:
            if na == nb:
                continue
            ov = ta.overlap(tb)
            if ov:
                hits.append((na, nb, len(ov)))
    return hits


def _eval_collection_bbox_and_tris(
    objs: Sequence[bpy.types.Object], depsgraph: bpy.types.Depsgraph
) -> Tuple[Dict[str, float], int]:
    mn = [float("inf"), float("inf"), float("inf")]
    mx = [float("-inf"), float("-inf"), float("-inf")]
    tris = 0
    for obj in objs:
        if obj.type != "MESH" or obj.data is None:
            continue
        ev = obj.evaluated_get(depsgraph)
        me = ev.to_mesh()
        try:
            me.calc_loop_triangles()
            tris += len(me.loop_triangles)
            mw = ev.matrix_world
            for v in me.vertices:
                wv = mw @ v.co
                mn[0] = min(mn[0], wv.x)
                mn[1] = min(mn[1], wv.y)
                mn[2] = min(mn[2], wv.z)
                mx[0] = max(mx[0], wv.x)
                mx[1] = max(mx[1], wv.y)
                mx[2] = max(mx[2], wv.z)
        finally:
            ev.to_mesh_clear()
    if mn[0] == float("inf"):
        mn = [0.0, 0.0, 0.0]
        mx = [0.0, 0.0, 0.0]
    return {
        "min_x": mn[0],
        "max_x": mx[0],
        "min_y": mn[1],
        "max_y": mx[1],
        "min_z": mn[2],
        "max_z": mx[2],
    }, tris


def _get_source_blend_path(scene_path: Path, from_backup: bool) -> Path:
    if not from_backup:
        return scene_path
    bkp_dir = Path(cp.BACKUPS_BLENDER_DIR)
    bkp = bkp_dir / f"{scene_path.stem}_backup_pre_machinery{scene_path.suffix}"
    if not bkp.is_file() or bkp.read_bytes()[:7] != b"BLENDER":
        raise RuntimeError(f"Backup pre-machinery inválido o ausente: {bkp}")
    return bkp


def _clean_mb2_platforms_cell4_and_cell5() -> Dict[str, int]:
    """
    Limpia `MB2_Starship_Circular_Platforms_5x` en BMesh:
    - Cell 5 (12.40, -8.50): elimina el anillo circular completo para que `MCH_21` quede libre.
    - Cell 4 (12.40, +6.60): desplaza radialmente +0.80 m hacia fuera las 8 patas/zapatas
      interiores (< 5.45 m, Z < 2.60 m) y apoya las zapatas en Z=0.00 m, eliminando la
      colisión de 320 triángulos con `MCH_11` (r=5.10 m) manteniendo intacto el anillo
      superior que soporta `S46`.
    """
    plat = bpy.data.objects.get("MB2_Starship_Circular_Platforms_5x")
    if plat is None or plat.type != "MESH" or plat.data is None:
        return {"cell5_faces_deleted": 0, "cell4_comps_shifted": 0}

    import bmesh

    cells = {
        "Cell1": (-12.40, -8.50),
        "Cell2": (-12.40, 6.60),
        "Cell3": (0.00, 11.50),
        "Cell4": (12.40, 6.60),
        "Cell5": (12.40, -8.50),
    }

    bm = bmesh.new()
    bm.from_mesh(plat.data)
    bm.faces.ensure_lookup_table()
    visited: Set[int] = set()
    to_del: List[Any] = []
    shifted_c4 = 0

    for f in bm.faces:
        if f.index in visited:
            continue
        stack = [f]
        comp = []
        visited.add(f.index)
        while stack:
            cf = stack.pop()
            comp.append(cf)
            for v in cf.verts:
                for lf in v.link_faces:
                    if lf.index not in visited:
                        visited.add(lf.index)
                        stack.append(lf)

        verts = list({v for cf in comp for v in cf.verts})
        xs = [v.co.x for v in verts]
        ys = [v.co.y for v in verts]
        zs = [v.co.z for v in verts]
        cx = 0.5 * (min(xs) + max(xs))
        cy = 0.5 * (min(ys) + max(ys))
        best_k = min(cells, key=lambda k: math.hypot(cx - cells[k][0], cy - cells[k][1]))

        if best_k == "Cell5":
            to_del.extend(comp)
        elif best_k == "Cell4":
            rs = [math.hypot(v.co.x - 12.40, v.co.y - 6.60) for v in verts]
            if min(zs) < 1.0 and max(zs) < 2.60 and max(rs) < 5.45:
                ang = math.atan2(cy - 6.60, cx - 12.40)
                dx = 0.80 * math.cos(ang)
                dy = 0.80 * math.sin(ang)
                for v in verts:
                    v.co.x += dx
                    v.co.y += dy
                    if v.co.z < 0.70:
                        v.co.z = 0.0
                shifted_c4 += 1

    del_count = len(to_del)
    if to_del:
        bmesh.ops.delete(bm, geom=to_del, context="FACES")
    bm.normal_update()
    bm.to_mesh(plat.data)
    bm.free()
    plat.data.update()
    mgu.ensure_mesh_uvs(plat, method="BOX", scale=0.5)
    return {"cell5_faces_deleted": del_count, "cell4_comps_shifted": shifted_c4}


def _assert_group_bvh_clean(
    inst_groups: Dict[str, List[bpy.types.Object]],
    env_names: Sequence[str],
    depsgraph: bpy.types.Depsgraph,
    label: str,
) -> None:
    """Verifica 0 solapes BVHTree entre cada instancia de maquinaria y el entorno + entre pares."""
    env_bvhs: List[Tuple[str, BVHTree]] = []
    for en in env_names:
        eo = bpy.data.objects.get(en)
        if eo is None:
            continue
        eb = _bvh_from_object(eo, depsgraph)
        if eb is not None:
            env_bvhs.append((en, eb))

    inst_bvhs: Dict[str, List[Tuple[str, BVHTree]]] = {}
    for inst, objs in inst_groups.items():
        trees = []
        for o in objs:
            ob = _bvh_from_object(o, depsgraph)
            if ob is not None:
                trees.append((o.name, ob))
        inst_bvhs[inst] = trees

    hits: List[Tuple[str, str, str, int]] = []
    for inst, items in inst_bvhs.items():
        for en, eb in env_bvhs:
            for on, ob in items:
                ov = ob.overlap(eb)
                if ov:
                    hits.append((inst, on, en, len(ov)))

    keys = sorted(inst_bvhs.keys())
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            for on1, ob1 in inst_bvhs[keys[i]]:
                for on2, ob2 in inst_bvhs[keys[j]]:
                    ov = ob1.overlap(ob2)
                    if ov:
                        hits.append((keys[i], on1, on2, len(ov)))

    if hits:
        raise RuntimeError(f"Colisión BVHTree en {label}: {hits[:10]}")


# ==============================================================================
# INTEGRACIÓN 1: Starfactory_Produccion_Video.blend
# ==============================================================================


def _upgrade_embedded_megabays_in_starfactory() -> None:
    """Actualiza MB1_Interior y MB2_Interior embebidos en Starfactory preservando B23/B25/B26/S42..S46."""
    mb1_col = bpy.data.collections.get("MB1_Interior")
    mb2_col = bpy.data.collections.get("MB2_Interior")
    mb1_root = bpy.data.objects.get("MB1_Root")
    mb2_root = bpy.data.objects.get("MB2_Root")

    # Renombrar logo si tiene .001
    logo = bpy.data.objects.get("MB1_SpaceX_Logo_3D.001")
    if logo is not None and bpy.data.objects.get("MB1_SpaceX_Logo_3D") is None:
        logo.name = "MB1_SpaceX_Logo_3D"

    # MB1 embebido: conservar MB1_Rear_Booster_Workstands_3x porque B23/B25 descansan sobre él (Z=3.22m)
    _delete_by_names([
        "MB1_Turntable_Base_L", "MB1_Turntable_Disk_L",
        "MB1_Turntable_Base_R", "MB1_Turntable_Disk_R",
        "MB1_Robotic_Welder_Mast_L", "MB1_Robotic_Welder_Mast_R",
        "MB1_Crane_200t_Trolley", "MB1_Crane_200t_Hook", "MB1_Crane_200t_Cables",
        "MB1_Crane_110t_Trolley", "MB1_Crane_110t_Hook", "MB1_Crane_110t_Cables",
    ])
    if mb1_col is not None:
        _delete_objects([
            o for o in list(mb1_col.all_objects)
            if o.name.startswith("SF_MB1_")
        ])

    if mb1_col is not None and mb1_root is not None:
        ml.load_machinery_asset(
            "MCH_11_turntable_welding_pro",
            location=(8.60, -12.60, 0.0),
            rot_z_deg=0.0,
            parent=mb1_root,
            target_collection=mb1_col,
            instance_mode="APPEND_DEDUP",
            name_prefix="SF_MB1_TT_L_",
        )
        ml.load_machinery_asset(
            "MCH_11_turntable_welding_pro",
            location=(8.60, 12.60, 0.0),
            rot_z_deg=0.0,
            parent=mb1_root,
            target_collection=mb1_col,
            instance_mode="APPEND_DEDUP",
            name_prefix="SF_MB1_TT_R_",
        )
        _, rig_l = ml.load_machinery_asset(
            "MCH_12_circumferential_welder_mast",
            location=(2.15, -13.20, 0.0),
            rot_z_deg=0.0,
            parent=mb1_root,
            target_collection=mb1_col,
            instance_mode="APPEND_DEDUP",
            name_prefix="SF_MB1_Welder_L_",
        )
        _pose_mch12_slew(rig_l, +5.31)

        _, rig_r = ml.load_machinery_asset(
            "MCH_12_circumferential_welder_mast",
            location=(2.15, 13.20, 0.0),
            rot_z_deg=0.0,
            parent=mb1_root,
            target_collection=mb1_col,
            instance_mode="APPEND_DEDUP",
            name_prefix="SF_MB1_Welder_R_",
        )
        _pose_mch12_slew(rig_r, -5.31)

        br200 = bpy.data.objects.get("MB1_Crane_200t_Bridge")
        if br200 is not None:
            _, rig_200 = ml.load_machinery_asset(
                "MCH_26_bridge_crane_trolley_hero",
                location=(0.0, 0.0, 0.35),
                rot_z_deg=90.0,
                parent=br200,
                target_collection=mb1_col,
                instance_mode="APPEND_DEDUP",
                scale=(1.0, 1.0, 1.0),
                name_prefix="SF_MB1_Crane200t_",
            )
            # Parqueo alto para liberar B23/B25 (Z=73.44m)
            _pose_mch26_hook(rig_200, 0.0)

        br110 = bpy.data.objects.get("MB1_Crane_110t_Bridge")
        if br110 is not None:
            _, rig_110 = ml.load_machinery_asset(
                "MCH_26_bridge_crane_trolley_hero",
                location=(0.0, -5.5, 0.3512),
                rot_z_deg=90.0,
                parent=br110,
                target_collection=mb1_col,
                instance_mode="APPEND_DEDUP",
                scale=(0.76, 0.76, 0.76),
                name_prefix="SF_MB1_Crane110t_",
            )
            _pose_mch26_hook(rig_110, 0.0)

    # MB2 embebido: limpiar anillo Cell 5 y ajustar patas/zapatas Cell 4 antes de colocar MCH_11 y MCH_21
    _delete_by_names([
        "MB2_Cell4_Turntable_Base", "MB2_Cell4_Turntable_Disk",
        "MB2_Crane_180t_Trolley", "MB2_Crane_180t_Hook", "MB2_Crane_180t_Cables",
    ])
    if mb2_col is not None:
        _delete_objects([
            o for o in list(mb2_col.all_objects)
            if o.name.startswith("SF_MB2_")
        ])
    _clean_mb2_platforms_cell4_and_cell5()

    if mb2_col is not None and mb2_root is not None:
        ml.load_machinery_asset(
            "MCH_11_turntable_welding_pro",
            location=(12.40, 6.60, 0.0),
            rot_z_deg=0.0,
            parent=mb2_root,
            target_collection=mb2_col,
            instance_mode="APPEND_DEDUP",
            name_prefix="SF_MB2_Cell4_TT_",
        )
        ml.load_machinery_asset(
            "MCH_21_starlink_pez_loader",
            location=(12.40, -8.50, 0.024),
            rot_z_deg=180.0,
            parent=mb2_root,
            target_collection=mb2_col,
            instance_mode="APPEND_DEDUP",
            name_prefix="SF_MB2_Cell5_PEZ_",
        )
        br180 = bpy.data.objects.get("MB2_Crane_180t_Bridge")
        if br180 is not None:
            _, rig_180 = ml.load_machinery_asset(
                "MCH_26_bridge_crane_trolley_hero",
                location=(0.0, 0.0, 0.40),
                rot_z_deg=0.0,
                parent=br180,
                target_collection=mb2_col,
                instance_mode="APPEND_DEDUP",
                scale=(1.0, 1.0, 1.0),
                name_prefix="SF_MB2_Crane180t_",
            )
            _pose_mch26_hook(rig_180, 0.0)

    ensure_collection_box_uvs(
        ["MB1_Interior", "MB1_Exterior", "MB2_Interior", "MB2_Exterior"],
        skip_names=LOUNGE_SKIP_UV_NAMES,
        scale=0.5,
    )

    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    if mb2_col is not None:
        sf_mb2_groups: Dict[str, List[bpy.types.Object]] = {}
        for o in mb2_col.all_objects:
            if o.type != "MESH":
                continue
            for pfx in ("SF_MB2_Cell4_TT_", "SF_MB2_Cell5_PEZ_"):
                if o.name.startswith(pfx):
                    sf_mb2_groups.setdefault(pfx, []).append(o)
                    break
        sf_mb2_envs = [
            "MB2_Starship_Circular_Platforms_5x",
            "MB2_WorkCells_White_Towers_5x",
            "MB2_Elevator_And_Stairs",
            "MB2_Int_Wall_White_N",
            "MB2_Int_Wall_White_S",
            "MB2_Int_Wall_White_W",
            "MB2_Int_Wall_White_E",
            "MB2_Struct_Primary_White",
            "MB2_Struct_Ceiling_Trusses_7x",
        ] + [o.name for o in bpy.data.objects if o.type == "MESH" and o.name.startswith("S46_")]
        _assert_group_bvh_clean(sf_mb2_groups, sf_mb2_envs, depsgraph, "Starfactory MB2 embebido")


def integrate_starfactory(skip_backup: bool = False, from_backup: bool = False) -> Dict[str, Any]:
    path = MASTER_SCENES["starfactory"]
    if not skip_backup:
        ensure_pre_machinery_backup(path)

    src_path = _get_source_blend_path(path, from_backup)
    bpy.ops.wm.open_mainfile(filepath=str(src_path))
    sf_col = bpy.data.collections.get("SF_MAQUINARIA_FABRICACION_VIDEO")
    if sf_col is None:
        raise RuntimeError("Falta colección SF_MAQUINARIA_FABRICACION_VIDEO")
    sf_root = bpy.data.objects.get("SF_Machinery_Root")
    if sf_root is None:
        raise RuntimeError("Falta objeto raíz SF_Machinery_Root")

    # 1. Preservar luces, cámaras, carriles de seguridad y piezas de trabajo
    preserve_names: Set[str] = {
        "SF_Machinery_Root",
        "SF_SafetyLane_North",
        "SF_SafetyLane_South",
        "Cam_SF_Interior_6Stations",
        "Cam_SF_Mid_Robots_Domes_TPS",
        "SF_Bay_Light_82",
        "SF_Bay_Light_44",
        "SF_Bay_Light_6",
        "SF_Bay_Light_-32",
        "SF_Bay_Light_-68",
        "SF_Bay_Light_-100",
        "ST02_Ring_9m_InWelder",
        "ST03_Barrel_Ring_1",
        "ST03_Barrel_Ring_2",
        "ST03_Barrel_Ring_3",
        "ST03_Barrel_Ring_4",
        "ST03_Barrel_Stringers_72x",
        "ST05_TPS_Barrel_Ring_1",
        "ST05_TPS_Barrel_Ring_2",
        "ST05_TPS_Barrel_Ring_3",
        "ST05_TPS_Barrel_Ring_4",
        "ST05_TPS_HalfApplied",
        "ST05_TPS_HalfApplied_Blanket",
        "ST06_AftSkirt_OnStand_R1",
        "ST06_AftSkirt_OnStand_R2",
    }

    to_delete = [o for o in list(sf_col.all_objects) if o.name not in preserve_names]
    deleted_cnt = _delete_objects(to_delete)

    # 2. Sub-colecciones oficiales ST01..ST06
    st01 = _ensure_subcollection("ST01_Bobinas_Acero_304L", sf_col)
    st02 = _ensure_subcollection("ST02_Linea_Rolado_Soldadura_Anillos", sf_col)
    st03 = _ensure_subcollection("ST03_Celda_Robots_Stringers", sf_col)
    st04 = _ensure_subcollection("ST04_Prensa_Hidraulica_Domos", sf_col)
    st05 = _ensure_subcollection("ST05_Celda_Robotica_TPS", sf_col)
    st06 = _ensure_subcollection("ST06_Integracion_Raptor3", sf_col)

    # 3. Reubicar piezas preservadas en South Bay y asignarlas a su sub-colección
    def _place_workpiece(
        name: str,
        loc: Tuple[float, float, float],
        col: bpy.types.Collection,
        rot_z_deg: float = 0.0,
        parent: Optional[bpy.types.Object] = sf_root,
    ) -> None:
        obj = bpy.data.objects.get(name)
        if obj is None:
            return
        if parent is not None:
            obj.parent = parent
            obj.matrix_parent_inverse = Matrix.Identity(4)
        obj.location = loc
        obj.rotation_euler = (0.0, 0.0, math.radians(rot_z_deg))
        _link_exclusively_to_collection(obj, col)

    _place_workpiece("ST02_Ring_9m_InWelder", (33.43, 16.00, 0.00), st02)
    for rname in (
        "ST03_Barrel_Ring_1",
        "ST03_Barrel_Ring_2",
        "ST03_Barrel_Ring_3",
        "ST03_Barrel_Ring_4",
        "ST03_Barrel_Stringers_72x",
    ):
        _place_workpiece(rname, (6.00, 15.55, 0.16), st03)

    for rname in (
        "ST05_TPS_Barrel_Ring_1",
        "ST05_TPS_Barrel_Ring_2",
        "ST05_TPS_Barrel_Ring_3",
        "ST05_TPS_Barrel_Ring_4",
    ):
        _place_workpiece(rname, (-68.00, 15.55, 0.19), st05)
    _place_workpiece("ST05_TPS_HalfApplied", (-68.00, 15.55, 0.19), st05, rot_z_deg=-90.0)
    blanket = bpy.data.objects.get("ST05_TPS_HalfApplied_Blanket")
    if blanket is not None:
        # Sigue siendo hijo directo de ST05_TPS_HalfApplied en (0,0,0)
        _link_exclusively_to_collection(blanket, st05)

    _place_workpiece("ST06_AftSkirt_OnStand_R1", (-218.00, 64.00, 0.00), st06)
    _place_workpiece("ST06_AftSkirt_OnStand_R2", (-218.00, 64.00, 0.00), st06)

    # Box-UV en piezas de trabajo preservadas
    ensure_collection_box_uvs(
        [st02.name, st03.name, st05.name, st06.name],
        scale=0.5,
    )

    # 4. Cargar maquinaria Hero en cada estación (esquema libre de pilares Y∈[21.20, 22.80])
    # --- ST01: Bobinas 304L ---
    coil_xs = (73.5, 76.6, 79.7, 82.8, 85.9, 89.0)
    coil_ys = (24.80, 29.50)
    for r_idx, cy in enumerate(coil_ys, 1):
        for c_idx, cx in enumerate(coil_xs, 1):
            ml.load_machinery_asset(
                "MCH_01_coil_304l_hero",
                location=(cx, cy, 0.00),
                rot_z_deg=90.0,
                parent=sf_root,
                target_collection=st01,
                instance_mode="APPEND_DEDUP",
                name_prefix=f"ST01_Coil_{r_idx}_{c_idx}_",
            )
    ml.load_machinery_asset(
        "MCH_02_chook_coil_lifter",
        location=(70.50, 25.00, 0.00),
        rot_z_deg=0.0,
        parent=sf_root,
        target_collection=st01,
        instance_mode="APPEND_DEDUP",
        name_prefix="ST01_CHook_1_",
    )
    ml.load_machinery_asset(
        "MCH_02_chook_coil_lifter",
        location=(73.50, 24.80, 2.95),
        rot_z_deg=-90.0,
        parent=sf_root,
        target_collection=st01,
        instance_mode="APPEND_DEDUP",
        name_prefix="ST01_CHook_2_",
    )
    ml.load_machinery_asset(
        "MCH_39_flatbed_coil_truck",
        location=(83.50, 14.50, 0.00),
        rot_z_deg=0.0,
        parent=sf_root,
        target_collection=st01,
        instance_mode="APPEND_DEDUP",
        name_prefix="ST01_Truck_",
    )
    ml.load_machinery_asset(
        "MCH_38_forklift_coil_ram",
        location=(69.00, 15.50, 0.00),
        rot_z_deg=0.0,
        parent=sf_root,
        target_collection=st01,
        instance_mode="APPEND_DEDUP",
        name_prefix="ST01_Forklift_",
    )

    # --- ST02: Desbobinado, Nivelado, Láser, Rolado, Costura ---
    ml.load_machinery_asset(
        "MCH_03_uncoiler_decoiler",
        location=(62.50, 16.20, 0.00),
        rot_z_deg=-90.0,
        parent=sf_root,
        target_collection=st02,
        instance_mode="APPEND_DEDUP",
        name_prefix="ST02_Uncoiler_",
    )
    ml.load_machinery_asset(
        "MCH_04_multiroll_leveler",
        location=(57.80, 16.00, 0.00),
        rot_z_deg=0.0,
        parent=sf_root,
        target_collection=st02,
        instance_mode="APPEND_DEDUP",
        name_prefix="ST02_Leveler_",
    )
    ml.load_machinery_asset(
        "MCH_05_fiber_laser_cutter",
        location=(50.80, 16.00, 0.00),
        rot_z_deg=180.0,
        parent=sf_root,
        target_collection=st02,
        instance_mode="APPEND_DEDUP",
        name_prefix="ST02_Laser_",
    )
    ml.load_machinery_asset(
        "MCH_06_plate_roll_bender",
        location=(42.80, 16.00, 0.00),
        rot_z_deg=0.0,
        parent=sf_root,
        target_collection=st02,
        instance_mode="APPEND_DEDUP",
        name_prefix="ST02_Bender_",
    )
    ml.load_machinery_asset(
        "MCH_07_seam_welder_planisher",
        location=(27.50, 16.00, 0.00),
        rot_z_deg=0.0,
        parent=sf_root,
        target_collection=st02,
        instance_mode="APPEND_DEDUP",
        name_prefix="ST02_SeamWeld_",
    )
    ml.load_machinery_asset(
        "MCH_11_turntable_welding_pro",
        location=(19.50, 15.55, 0.00),
        rot_z_deg=0.0,
        parent=sf_root,
        target_collection=st02,
        instance_mode="APPEND_DEDUP",
        name_prefix="ST02_Turntable_",
    )
    ml.load_machinery_asset(
        "MCH_10_ring_rounding_spider",
        location=(44.00, 27.95, 0.00),
        rot_z_deg=0.0,
        parent=sf_root,
        target_collection=st02,
        instance_mode="APPEND_DEDUP",
        name_prefix="ST02_Spider_",
    )
    ml.load_machinery_asset(
        "MCH_13_mobile_welding_station",
        location=(27.50, 13.00, 0.00),
        rot_z_deg=90.0,
        parent=sf_root,
        target_collection=st02,
        instance_mode="APPEND_DEDUP",
        name_prefix="ST02_WeldCart_1_",
    )
    ml.load_machinery_asset(
        "MCH_13_mobile_welding_station",
        location=(56.00, 26.00, 0.00),
        rot_z_deg=-45.0,
        parent=sf_root,
        target_collection=st02,
        instance_mode="APPEND_DEDUP",
        name_prefix="ST02_WeldCart_2_",
    )

    # --- ST03: Celda Robots & Stringers ---
    ml.load_machinery_asset(
        "MCH_11_turntable_welding_pro",
        location=(6.00, 15.55, 0.00),
        rot_z_deg=0.0,
        parent=sf_root,
        target_collection=st03,
        instance_mode="APPEND_DEDUP",
        name_prefix="ST03_Turntable_",
    )
    for idx, deg in enumerate((30.0, 150.0, 210.0, 330.0), 1):
        rad = math.radians(deg)
        rx = 6.00 + 7.50 * math.cos(rad)
        ry = 15.55 + 7.50 * math.sin(rad)
        _, r_arm = ml.load_machinery_asset(
            "MCH_08_robot_6axis_base",
            location=(rx, ry, 0.00),
            rot_z_deg=deg + 180.0,
            parent=sf_root,
            target_collection=st03,
            eoat="MCH_09a_stringer_laser",
            instance_mode="APPEND_DEDUP",
            name_prefix=f"ST03_Robot_{idx}_",
        )
        _pose_mch08_robot(r_arm, rail_m=0.78, j2_deg=-10.0, j3_deg=-20.0, j5_deg=-60.0)

    # Equipos de apoyo ST03 en North Bay (mantiene centroide Y de ST03 dentro de +-6m de Y=22.0)
    ml.load_machinery_asset(
        "MCH_13_mobile_welding_station",
        location=(3.50, 26.50, 0.00),
        rot_z_deg=0.0,
        parent=sf_root,
        target_collection=st03,
        instance_mode="APPEND_DEDUP",
        name_prefix="ST03_WeldCart_North_",
    )
    ml.load_machinery_asset(
        "MCH_37_scissor_lift_genie",
        location=(8.50, 26.50, 0.00),
        rot_z_deg=0.0,
        parent=sf_root,
        target_collection=st03,
        instance_mode="APPEND_DEDUP",
        name_prefix="ST03_ScissorLift_",
    )

    # --- ST04: Prensa Hidráulica & Domos ---
    ml.load_machinery_asset(
        "MCH_14_hydraulic_dome_press",
        location=(-25.50, 15.60, 0.00),
        rot_z_deg=0.0,
        parent=sf_root,
        target_collection=st04,
        instance_mode="APPEND_DEDUP",
        name_prefix="ST04_Press_",
    )
    ml.load_machinery_asset(
        "MCH_15_dome_gore_welding_jig",
        location=(-36.80, 15.60, 0.00),
        rot_z_deg=0.0,
        parent=sf_root,
        target_collection=st04,
        instance_mode="APPEND_DEDUP",
        name_prefix="ST04_DomeJig_",
    )
    dome_aim_deg = math.degrees(math.atan2(15.60 - 19.60, -36.80 - (-43.80)))
    _, dome_arm = ml.load_machinery_asset(
        "MCH_08_robot_6axis_base",
        location=(-43.80, 19.60, 0.00),
        rot_z_deg=dome_aim_deg,
        parent=sf_root,
        target_collection=st04,
        eoat="MCH_09b_dome_tig_laser",
        instance_mode="APPEND_DEDUP",
        name_prefix="ST04_DomeRobot_",
    )
    _pose_mch08_robot(dome_arm, rail_m=0.838, j2_deg=-45.0, j3_deg=+10.0, j5_deg=-60.0)

    # Útil de volteo ST04 en North Bay (mantiene centroide Y de ST04 dentro de +-6m de Y=22.0)
    ml.load_machinery_asset(
        "MCH_17_barrel_flip_rig",
        location=(-32.00, 27.50, 0.00),
        rot_z_deg=0.0,
        parent=sf_root,
        target_collection=st04,
        instance_mode="APPEND_DEDUP",
        name_prefix="ST04_BarrelFlip_",
    )

    # MCH_16 en Front High Bay (techo 23.5 m): en SF_MAQUINARIA_FABRICACION_VIDEO raíz, NO en ST04_*
    ml.load_machinery_asset(
        "MCH_16_nosecone_stretch_jig",
        location=(46.50, -37.50, 0.02),
        rot_z_deg=0.0,
        parent=sf_root,
        target_collection=sf_col,
        instance_mode="APPEND_DEDUP",
        name_prefix="FHB_NoseconeJig_",
    )

    # --- ST05: Celda Robótica TPS ---
    ml.load_machinery_asset(
        "MCH_11_turntable_welding_pro",
        location=(-68.00, 15.55, 0.00),
        rot_z_deg=0.0,
        parent=sf_root,
        target_collection=st05,
        instance_mode="APPEND_DEDUP",
        name_prefix="ST05_Turntable_",
    )
    st05_robots = [
        (1, 150.0, "MCH_09d_tps_vacuum_gripper", 0.85),
        (2, 180.0, "MCH_09c_tps_stud_welder", 0.75),
        (3, 210.0, "MCH_09d_tps_vacuum_gripper", 0.85),
    ]
    for idx, deg, eoat_id, rail_m in st05_robots:
        rad = math.radians(deg)
        rx = -68.00 + 7.40 * math.cos(rad)
        ry = 15.55 + 7.40 * math.sin(rad)
        _, r_arm = ml.load_machinery_asset(
            "MCH_08_robot_6axis_base",
            location=(rx, ry, 0.00),
            rot_z_deg=deg + 180.0,
            parent=sf_root,
            target_collection=st05,
            eoat=eoat_id,
            instance_mode="APPEND_DEDUP",
            name_prefix=f"ST05_Robot_{idx}_",
        )
        _pose_mch08_robot(r_arm, rail_m=rail_m, j2_deg=-10.0, j3_deg=-20.0, j5_deg=-60.0)

    for idx, cx in enumerate((-75.5, -72.0, -64.0, -60.5), 1):
        ml.load_machinery_asset(
            "MCH_18_tps_tile_cart_rack",
            location=(cx, 25.50, 0.00),
            rot_z_deg=0.0,
            parent=sf_root,
            target_collection=st05,
            instance_mode="APPEND_DEDUP",
            name_prefix=f"ST05_TileCart_{idx}_",
        )
    ml.load_machinery_asset(
        "MCH_19_tps_blanket_dispenser",
        location=(-56.50, 25.50, 0.00),
        rot_z_deg=0.0,
        parent=sf_root,
        target_collection=st05,
        instance_mode="APPEND_DEDUP",
        name_prefix="ST05_BlanketDisp_",
    )
    ml.load_machinery_asset(
        "MCH_13_mobile_welding_station",
        location=(-57.50, 14.50, 0.00),
        rot_z_deg=90.0,
        parent=sf_root,
        target_collection=st05,
        instance_mode="APPEND_DEDUP",
        name_prefix="ST05_WeldCart_3_",
    )

    # --- ST06: Integración Raptor 3 (M0.3: reubicada fuera de Bay 4 West -> MB1_Rear_Raptor_Annex) ---
    ml.load_machinery_asset(
        "MCH_25_megabay_engine_workstand",
        location=(-218.00, 64.00, 0.00),
        rot_z_deg=0.0,
        parent=sf_root,
        target_collection=st06,
        instance_mode="APPEND_DEDUP",
        name_prefix="ST06_Workstand_",
    )
    mch23_ys = (64.0, 59.5, 68.5, 55.0, 73.0, 50.5)
    for cart_idx, cy in enumerate(mch23_ys, 1):
        ml.load_machinery_asset(
            "MCH_23_raptor_install_lift_cart",
            location=(-226.80, cy, 0.00),
            rot_z_deg=0.0,
            parent=sf_root,
            target_collection=st06,
            instance_mode="APPEND_DEDUP",
            name_prefix=f"ST06_RaptorCart_{cart_idx}_",
        )

    # 45x MCH_24 Raptor transport racks (West bay X[-246.5, -231.5], Y[48.0, 76.0])
    rack_idx = 1
    for rx in (-246.5, -243.0, -239.5, -236.0, -232.5):
        for ry in (48.0, 51.5, 55.0, 58.5, 62.0, 65.5, 69.0, 72.5, 76.0):
            ml.load_machinery_asset(
                "MCH_24_raptor_transport_rack",
                location=(rx, ry, 0.00),
                rot_z_deg=0.0,
                parent=sf_root,
                target_collection=st06,
                instance_mode="APPEND_DEDUP",
                name_prefix=f"ST06_RaptorRack_{rack_idx:02d}_",
            )
            rack_idx += 1

    ml.load_machinery_asset(
        "MCH_22_fts_arming_kit",
        location=(-215.00, 52.00, 0.00),
        rot_z_deg=0.0,
        parent=sf_root,
        target_collection=st06,
        instance_mode="APPEND_DEDUP",
        name_prefix="ST06_FTSKit_",
    )
    ml.load_machinery_asset(
        "MCH_40_workshop_props_pack",
        location=(-215.00, 77.50, 0.00),
        rot_z_deg=0.0,
        parent=sf_root,
        target_collection=st06,
        instance_mode="APPEND_DEDUP",
        name_prefix="ST06_Props_",
    )

    # 5. Actualizar MB1/MB2 embebidos en Starfactory
    _upgrade_embedded_megabays_in_starfactory()

    # 6. Deduplicación lossless de todos los materiales .NNN (los 93 heredados -> 0)
    mat_stats = dedup_all_scene_materials()

    # 7. Verificar envolventes ST01..ST06 (<= 6.0m respecto a eje nominal)
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    station_stats: Dict[str, Any] = {}
    for st_key, (exp_x, exp_y) in EXPECTED_STATIONS.items():
        st_col = next((c for c in bpy.data.collections if c.name.startswith(st_key)), None)
        st_meshes = [o for o in st_col.all_objects if o.type == "MESH"] if st_col else []
        bbox, tris = _eval_collection_bbox_and_tris(st_meshes, depsgraph)
        cx = 0.5 * (bbox["min_x"] + bbox["max_x"])
        cy = 0.5 * (bbox["min_y"] + bbox["max_y"])
        dx = abs(cx - exp_x)
        dy = abs(cy - exp_y)
        station_stats[st_key] = {"cx": round(cx, 2), "cy": round(cy, 2), "dx": round(dx, 2), "dy": round(dy, 2), "tris": tris}
        if dx > 6.0 or dy > 6.0:
            raise RuntimeError(
                f"Estación {st_key} fuera de límite ±6.0m: center=({cx:.2f},{cy:.2f}) vs ({exp_x},{exp_y})"
            )

    _save_clean_blend(path)
    return {
        "scene": path.name,
        "deleted_legacy": deleted_cnt,
        "mat_stats": mat_stats,
        "stations": station_stats,
    }


# ==============================================================================
# INTEGRACIÓN 2: megabay_1.blend
# ==============================================================================


def integrate_megabay1(skip_backup: bool = False, from_backup: bool = False) -> Dict[str, Any]:
    path = MASTER_SCENES["megabay1"]
    if not skip_backup:
        ensure_pre_machinery_backup(path)

    src_path = _get_source_blend_path(path, from_backup)
    bpy.ops.wm.open_mainfile(filepath=str(src_path))
    mb1_int = bpy.data.collections.get("MB1_Interior")
    mb1_root = bpy.data.objects.get("MB1_Root")
    if mb1_int is None or mb1_root is None:
        raise RuntimeError("Falta MB1_Interior o MB1_Root en megabay_1.blend")

    # Renombrar logo si conserva .001
    logo = bpy.data.objects.get("MB1_SpaceX_Logo_3D.001")
    if logo is not None and bpy.data.objects.get("MB1_SpaceX_Logo_3D") is None:
        logo.name = "MB1_SpaceX_Logo_3D"

    deleted_cnt = _delete_by_names([
        "MB1_Rear_Booster_Workstands_3x",
        "MB1_Turntable_Base_L", "MB1_Turntable_Disk_L",
        "MB1_Turntable_Base_R", "MB1_Turntable_Disk_R",
        "MB1_Robotic_Welder_Mast_L", "MB1_Robotic_Welder_Mast_R",
        "MB1_Crane_200t_Trolley", "MB1_Crane_200t_Hook", "MB1_Crane_200t_Cables",
        "MB1_Crane_110t_Trolley", "MB1_Crane_110t_Hook", "MB1_Crane_110t_Cables",
    ])
    deleted_cnt += _delete_objects([
        o for o in list(mb1_int.all_objects)
        if o.name.startswith((
            "MB1_Workstand_", "MB1_TT_", "MB1_Welder_",
            "MB1_Crane200t_", "MB1_Crane110t_", "MB1_Spreader_", "MB1_FTS_",
        ))
    ])

    ensure_collection_box_uvs(["MB1_Interior", "MB1_Exterior"], scale=0.5)

    # Cargar reemplazos Hero (Opción A Refinada M0.3: Workstand_C +3.00 m East en (-6.40, 0.0, 0.025) rot_z=180°,
    # los 3 workstands elevados a Z = 0.025 m para librar MB1_Int_Floor_Slab)
    for tag, wx, wy, rz in (("L", -9.40, -12.0, 0.0), ("C", -6.40, 0.0, 180.0), ("R", -9.40, 11.30, 0.0)):
        ml.load_machinery_asset(
            "MCH_25_megabay_engine_workstand",
            location=(wx, wy, 0.025),
            rot_z_deg=rz,
            parent=mb1_root,
            target_collection=mb1_int,
            instance_mode="APPEND_DEDUP",
            name_prefix=f"MB1_Workstand_{tag}_",
        )

    for tag, ty in (("L", -12.60), ("R", 12.60)):
        ml.load_machinery_asset(
            "MCH_11_turntable_welding_pro",
            location=(8.60, ty, 0.025),
            rot_z_deg=0.0,
            parent=mb1_root,
            target_collection=mb1_int,
            instance_mode="APPEND_DEDUP",
            name_prefix=f"MB1_TT_{tag}_",
        )

    _, rig_l = ml.load_machinery_asset(
        "MCH_12_circumferential_welder_mast",
        location=(2.15, -13.20, 0.025),
        rot_z_deg=0.0,
        parent=mb1_root,
        target_collection=mb1_int,
        instance_mode="APPEND_DEDUP",
        name_prefix="MB1_Welder_L_",
    )
    _pose_mch12_slew(rig_l, +5.31)

    _, rig_r = ml.load_machinery_asset(
        "MCH_12_circumferential_welder_mast",
        location=(2.15, 13.20, 0.025),
        rot_z_deg=0.0,
        parent=mb1_root,
        target_collection=mb1_int,
        instance_mode="APPEND_DEDUP",
        name_prefix="MB1_Welder_R_",
    )
    _pose_mch12_slew(rig_r, -5.31)

    br200 = bpy.data.objects.get("MB1_Crane_200t_Bridge")
    if br200 is not None:
        _, rig_200 = ml.load_machinery_asset(
            "MCH_26_bridge_crane_trolley_hero",
            location=(0.0, 0.0, 0.35),
            rot_z_deg=90.0,
            parent=br200,
            target_collection=mb1_int,
            instance_mode="APPEND_DEDUP",
            scale=(1.0, 1.0, 1.0),
            name_prefix="MB1_Crane200t_",
        )
        _pose_mch26_hook(rig_200, -24.0)

    br110 = bpy.data.objects.get("MB1_Crane_110t_Bridge")
    if br110 is not None:
        _, rig_110 = ml.load_machinery_asset(
            "MCH_26_bridge_crane_trolley_hero",
            location=(0.0, -5.5, 0.3512),
            rot_z_deg=90.0,
            parent=br110,
            target_collection=mb1_int,
            instance_mode="APPEND_DEDUP",
            scale=(0.76, 0.76, 0.76),
            name_prefix="MB1_Crane110t_",
        )
        _pose_mch26_hook(rig_110, -19.0)

    ml.load_machinery_asset(
        "MCH_27_spreader_and_nose_lift_rig",
        location=(8.60, 0.00, 0.024),
        rot_z_deg=0.0,
        parent=mb1_root,
        target_collection=mb1_int,
        instance_mode="APPEND_DEDUP",
        name_prefix="MB1_Spreader_",
    )
    ml.load_machinery_asset(
        "MCH_22_fts_arming_kit",
        location=(1.35, 0.00, 0.024),
        rot_z_deg=0.0,
        parent=mb1_root,
        target_collection=mb1_int,
        instance_mode="APPEND_DEDUP",
        name_prefix="MB1_FTS_",
    )

    mat_stats = dedup_all_scene_materials()

    # Verificar BVHTree de TODA la maquinaria de suelo (MCH_12, MCH_25, MCH_11, MCH_27, MCH_22)
    # frente a torres, banner gantry, paredes, estructura primaria/cerchas y entre sí
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    mb1_groups: Dict[str, List[bpy.types.Object]] = {}
    mb1_prefixes = ("MB1_Workstand_", "MB1_TT_", "MB1_Welder_", "MB1_Spreader_", "MB1_FTS_")
    for o in mb1_int.all_objects:
        if o.type != "MESH":
            continue
        for pfx in mb1_prefixes:
            if o.name.startswith(pfx):
                inst = (
                    "_".join(o.name.split("_")[:3])
                    if pfx in ("MB1_Workstand_", "MB1_TT_", "MB1_Welder_")
                    else "_".join(o.name.split("_")[:2])
                )
                mb1_groups.setdefault(inst, []).append(o)
                break
    mb1_envs = (
        "MB1_Elevator_And_Stair_Towers",
        "MB1_SpaceX_Banner_Gantry",
        "MB1_Multilevel_White_Platforms",
        "MB1_Int_Floor_Slab",
        "MB1_Int_Wall_NegX",
        "MB1_Int_Wall_PosX",
        "MB1_Int_Wall_NegY",
        "MB1_Int_Wall_PosY",
        "MB1_Struct_Primary_Steel",
        "MB1_Struct_Roof_Trusses",
    )
    _assert_group_bvh_clean(mb1_groups, mb1_envs, depsgraph, "megabay_1")

    _save_clean_blend(path)
    return {"scene": path.name, "deleted_legacy": deleted_cnt, "mat_stats": mat_stats, "mb1_bvh_hits": 0}


# ==============================================================================
# INTEGRACIÓN 3: megabay_2.blend
# ==============================================================================


def integrate_megabay2(skip_backup: bool = False, from_backup: bool = False) -> Dict[str, Any]:
    path = MASTER_SCENES["megabay2"]
    if not skip_backup:
        ensure_pre_machinery_backup(path)

    src_path = _get_source_blend_path(path, from_backup)
    bpy.ops.wm.open_mainfile(filepath=str(src_path))
    mb2_int = bpy.data.collections.get("MB2_Interior")
    mb2_root = bpy.data.objects.get("MB2_Root")
    if mb2_int is None or mb2_root is None:
        raise RuntimeError("Falta MB2_Interior o MB2_Root en megabay_2.blend")

    deleted_cnt = _delete_by_names([
        "MB2_Cell4_Turntable_Base",
        "MB2_Cell4_Turntable_Disk",
        "MB2_Crane_180t_Trolley",
        "MB2_Crane_180t_Hook",
        "MB2_Crane_180t_Cables",
    ])
    deleted_cnt += _delete_objects([
        o for o in list(mb2_int.all_objects)
        if o.name.startswith(("MB2_Cell", "MB2_Corridor_", "MB2_Crane180t_"))
    ])

    plat_stats = _clean_mb2_platforms_cell4_and_cell5()

    ensure_collection_box_uvs(
        ["MB2_Interior", "MB2_Exterior"],
        skip_names=LOUNGE_SKIP_UV_NAMES,
        scale=0.5,
    )

    ml.load_machinery_asset(
        "MCH_11_turntable_welding_pro",
        location=(12.40, 6.60, 0.00),
        rot_z_deg=0.0,
        parent=mb2_root,
        target_collection=mb2_int,
        instance_mode="APPEND_DEDUP",
        name_prefix="MB2_Cell4_TT_",
    )
    ml.load_machinery_asset(
        "MCH_21_starlink_pez_loader",
        location=(12.40, -8.50, 0.024),
        rot_z_deg=180.0,
        parent=mb2_root,
        target_collection=mb2_int,
        instance_mode="APPEND_DEDUP",
        name_prefix="MB2_Cell5_PEZ_",
    )

    br180 = bpy.data.objects.get("MB2_Crane_180t_Bridge")
    if br180 is not None:
        _, rig_180 = ml.load_machinery_asset(
            "MCH_26_bridge_crane_trolley_hero",
            location=(0.0, 0.0, 0.40),
            rot_z_deg=0.0,
            parent=br180,
            target_collection=mb2_int,
            instance_mode="APPEND_DEDUP",
            scale=(1.0, 1.0, 1.0),
            name_prefix="MB2_Crane180t_",
        )
        _pose_mch26_hook(rig_180, -24.0)

    ml.load_machinery_asset(
        "MCH_20_flap_gridfin_install_rig",
        location=(-12.40, -8.50, 0.024),
        rot_z_deg=0.0,
        parent=mb2_root,
        target_collection=mb2_int,
        instance_mode="APPEND_DEDUP",
        name_prefix="MB2_Cell1_FlapRig_",
    )
    ml.load_machinery_asset(
        "MCH_22_fts_arming_kit",
        location=(-12.40, 6.60, 0.024),
        rot_z_deg=0.0,
        parent=mb2_root,
        target_collection=mb2_int,
        instance_mode="APPEND_DEDUP",
        name_prefix="MB2_Cell2_FTS_",
    )
    ml.load_machinery_asset(
        "MCH_32_ship_combined_stand",
        location=(0.00, -3.50, 0.024),
        rot_z_deg=90.0,
        parent=mb2_root,
        target_collection=mb2_int,
        instance_mode="APPEND_DEDUP",
        name_prefix="MB2_Corridor_STS_",
    )

    mat_stats = dedup_all_scene_materials()

    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    mb2_groups: Dict[str, List[bpy.types.Object]] = {}
    mb2_prefixes = (
        "MB2_Cell4_TT_",
        "MB2_Cell5_PEZ_",
        "MB2_Cell1_FlapRig_",
        "MB2_Cell2_FTS_",
        "MB2_Corridor_STS_",
    )
    for o in mb2_int.all_objects:
        if o.type != "MESH":
            continue
        for pfx in mb2_prefixes:
            if o.name.startswith(pfx):
                mb2_groups.setdefault(pfx, []).append(o)
                break
    mb2_envs = (
        "MB2_Starship_Circular_Platforms_5x",
        "MB2_WorkCells_White_Towers_5x",
        "MB2_Elevator_And_Stairs",
        "MB2_Int_Wall_White_N",
        "MB2_Int_Wall_White_S",
        "MB2_Int_Wall_White_W",
        "MB2_Int_Wall_White_E",
        "MB2_Struct_Primary_White",
        "MB2_Struct_Ceiling_Trusses_7x",
    )
    _assert_group_bvh_clean(mb2_groups, mb2_envs, depsgraph, "megabay_2")

    _save_clean_blend(path)
    return {
        "scene": path.name,
        "deleted_legacy": deleted_cnt,
        "plat_stats": plat_stats,
        "mat_stats": mat_stats,
        "mb2_bvh_hits": 0,
    }


# ==============================================================================
# INTEGRACIÓN 4: starbase_rollout_gse_video.blend
# ==============================================================================


def integrate_rollout(skip_backup: bool = False, from_backup: bool = False) -> Dict[str, Any]:
    path = MASTER_SCENES["rollout"]
    if not skip_backup:
        ensure_pre_machinery_backup(path)

    src_path = _get_source_blend_path(path, from_backup)
    bpy.ops.wm.open_mainfile(filepath=str(src_path))
    gse_col = bpy.data.collections.get("01_ROLLOUT_GSE_ASSETS")
    if gse_col is None:
        raise RuntimeError("Falta colección 01_ROLLOUT_GSE_ASSETS en starbase_rollout_gse_video.blend")

    deleted_cnt = _delete_objects(list(gse_col.all_objects))

    z_asphalt = ml.detect_rollout_ground_z("highway4")
    z_terrain = ml.detect_rollout_ground_z("terrain")

    ml.load_machinery_asset(
        "MCH_33_spmt_bts_night_kit",
        location=(-22.0, 0.0, z_asphalt),
        rot_z_deg=0.0,
        parent=None,
        target_collection=gse_col,
        instance_mode="APPEND_DEDUP",
        name_prefix="GSE_BTS_",
    )
    ml.load_machinery_asset(
        "MCH_32_ship_combined_stand",
        location=(8.0, 0.0, z_asphalt),
        rot_z_deg=0.0,
        parent=None,
        target_collection=gse_col,
        instance_mode="APPEND_DEDUP",
        name_prefix="GSE_STS_",
    )
    ml.load_machinery_asset(
        "MCH_34_ring_barrel_transfer_cart",
        location=(36.0, 0.0, z_asphalt),
        rot_z_deg=0.0,
        parent=None,
        target_collection=gse_col,
        instance_mode="APPEND_DEDUP",
        name_prefix="GSE_RTS_",
    )
    ml.load_machinery_asset(
        "MCH_35_liebherr_lr11000_hero",
        location=(-52.0, 24.0, z_terrain),
        rot_z_deg=0.0,
        parent=None,
        target_collection=gse_col,
        instance_mode="APPEND_DEDUP",
        name_prefix="GSE_LR11000_",
    )

    if bpy.data.objects.get("Rig_Liebherr_LR11350") is None:
        raise RuntimeError("Rig_Liebherr_LR11350 no preservado tras carga de MCH_35")

    ensure_collection_box_uvs(["01_ROLLOUT_GSE_ASSETS"], scale=0.5)
    mat_stats = dedup_all_scene_materials()
    _save_clean_blend(path)
    return {
        "scene": path.name,
        "deleted_legacy": deleted_cnt,
        "z_asphalt": z_asphalt,
        "z_terrain": z_terrain,
        "mat_stats": mat_stats,
    }


# ==============================================================================
# RENDERIZADO DE COMPARATIVAS ANTES / DESPUÉS (DELIVERABLE 3d)
# ==============================================================================


def _aim_camera(cam_obj: bpy.types.Object, eye: Sequence[float], target: Sequence[float]) -> None:
    direction = Vector(target) - Vector(eye)
    cam_obj.location = tuple(eye)
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def _render_view_panel(
    blend_path: Path,
    out_png: Path,
    cam_name: Optional[str] = None,
    cam_eye: Optional[Tuple[float, float, float]] = None,
    cam_target: Optional[Tuple[float, float, float]] = None,
    cam_lens: float = 24.0,
    boost_interior_lights: bool = False,
) -> None:
    """Abre `blend_path` en solo lectura y renderiza un panel 960x540 PNG con BLENDER_EEVEE + AgX."""
    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    scene = bpy.context.scene
    scene.frame_set(1)
    bpy.context.view_layer.update()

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

    if boost_interior_lights:
        # Asegurar iluminación visible en escenas standalone sin cámara previa (MB1/MB2)
        for o in bpy.data.objects:
            if o.type == "LIGHT" and o.data is not None:
                o.hide_render = False
                if o.data.type == "AREA" and o.data.energy < 20000.0:
                    o.data.energy = max(o.data.energy, 35000.0)
        if scene.world is not None and scene.world.use_nodes and scene.world.node_tree:
            bg = next((n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND"), None)
            if bg is not None and bg.inputs["Strength"].default_value < 0.35:
                bg.inputs["Strength"].default_value = 0.45

    if cam_name and bpy.data.objects.get(cam_name) is not None:
        cam_obj = bpy.data.objects[cam_name]
    else:
        cam_data = bpy.data.cameras.new("_QA_Comp_Cam")
        cam_data.lens = cam_lens
        cam_data.clip_start = 0.1
        cam_data.clip_end = 1200.0
        cam_obj = bpy.data.objects.new("_QA_Comp_Cam", cam_data)
        scene.collection.objects.link(cam_obj)
        if cam_eye is not None and cam_target is not None:
            _aim_camera(cam_obj, cam_eye, cam_target)

    scene.camera = cam_obj
    scene.render.resolution_x = 960
    scene.render.resolution_y = 540
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(out_png)
    bpy.ops.render.render(write_still=True)


_FULL_FONT_5X7: Dict[str, Tuple[str, ...]] = {
    **audit_machinery_asset._FONT_5X7,
    "J": ("00111", "00010", "00010", "00010", "10010", "10010", "01100"),
    "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    "W": ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    "X": ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    "2": ("01110", "10001", "00001", "00110", "01000", "10000", "11111"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "-": ("00000", "00000", "00000", "11111", "00000", "00000", "00000"),
    ":": ("00000", "01100", "01100", "00000", "01100", "01100", "00000"),
}


def _stamp_label(canvas: Any, text: str, x0: int, y_top_row: int, scale: int = 2) -> None:
    prev = dict(audit_machinery_asset._FONT_5X7)
    try:
        audit_machinery_asset._FONT_5X7.update(_FULL_FONT_5X7)
        audit_machinery_asset._stamp_text_rgba(canvas, text, x0, y_top_row, scale=scale)
    finally:
        audit_machinery_asset._FONT_5X7.clear()
        audit_machinery_asset._FONT_5X7.update(prev)


def _compose_2x2_comparison(
    tl_png: Path,
    tr_png: Path,
    bl_png: Path,
    br_png: Path,
    labels: Tuple[str, str, str, str],
    out_png: Path,
) -> None:
    """Compone 4 paneles 960x540 en una lámina 1920x1080 PNG etiquetada."""
    import numpy as np

    canvas = np.zeros((1080, 1920, 4), dtype=np.float32)

    def _load(p: Path) -> np.ndarray:
        img = bpy.data.images.load(str(p), check_existing=False)
        try:
            arr = np.empty(960 * 540 * 4, dtype=np.float32)
            img.pixels.foreach_get(arr)
            return arr.reshape((540, 960, 4))
        finally:
            bpy.data.images.remove(img)

    canvas[540:1080, 0:960] = _load(tl_png)
    canvas[540:1080, 960:1920] = _load(tr_png)
    canvas[0:540, 0:960] = _load(bl_png)
    canvas[0:540, 960:1920] = _load(br_png)

    # Divisores limpios de 2 px
    canvas[:, 959:961] = (0.08, 0.10, 0.13, 1.0)
    canvas[539:541, :] = (0.08, 0.10, 0.13, 1.0)

    # Coordenadas top-row para _stamp_text_rgba
    _stamp_label(canvas, labels[0], 14, 14, scale=2)
    _stamp_label(canvas, labels[1], 974, 14, scale=2)
    _stamp_label(canvas, labels[2], 14, 554, scale=2)
    _stamp_label(canvas, labels[3], 974, 554, scale=2)

    out_png.parent.mkdir(parents=True, exist_ok=True)
    comp_img = bpy.data.images.new(f"_QA_Comp_{out_png.stem}", width=1920, height=1080, alpha=True)
    try:
        comp_img.pixels.foreach_set(canvas.ravel())
        comp_img.filepath_raw = str(out_png)
        comp_img.file_format = "PNG"
        comp_img.save()
    finally:
        bpy.data.images.remove(comp_img)


def _compose_1x2_comparison(
    left_png: Path,
    right_png: Path,
    labels: Tuple[str, str],
    out_png: Path,
) -> None:
    """Compone 2 paneles 960x540 centrados en una lámina 1920x1080 side-by-side."""
    import numpy as np

    canvas = np.full((1080, 1920, 4), (0.04, 0.05, 0.07, 1.0), dtype=np.float32)

    def _load(p: Path) -> np.ndarray:
        img = bpy.data.images.load(str(p), check_existing=False)
        try:
            arr = np.empty(960 * 540 * 4, dtype=np.float32)
            img.pixels.foreach_get(arr)
            return arr.reshape((540, 960, 4))
        finally:
            bpy.data.images.remove(img)

    canvas[270:810, 0:960] = _load(left_png)
    canvas[270:810, 960:1920] = _load(right_png)
    canvas[:, 959:961] = (0.10, 0.12, 0.16, 1.0)

    _stamp_label(canvas, labels[0], 14, 284, scale=2)
    _stamp_label(canvas, labels[1], 974, 284, scale=2)

    out_png.parent.mkdir(parents=True, exist_ok=True)
    comp_img = bpy.data.images.new(f"_QA_Comp_{out_png.stem}", width=1920, height=1080, alpha=True)
    try:
        comp_img.pixels.foreach_set(canvas.ravel())
        comp_img.filepath_raw = str(out_png)
        comp_img.file_format = "PNG"
        comp_img.save()
    finally:
        bpy.data.images.remove(comp_img)


def render_m6a_qa_comparisons() -> List[Path]:
    """Renderiza comparativas Before/After en `renders/machinery_integration_qa/` sin dejar residuos."""
    out_dir = Path(cp.RENDERS_DIR) / "machinery_integration_qa"
    out_dir.mkdir(parents=True, exist_ok=True)
    lock_path = Path(cp.MACHINERY_LIBRARY_DIR) / ".blender_qa.lock"
    bkp_dir = Path(cp.BACKUPS_BLENDER_DIR)

    outputs: List[Path] = []
    with audit_machinery_asset._BlenderQALock(lock_path, asset_id="M6A_MASTER_QA"):
        with tempfile.TemporaryDirectory(prefix="mch_m6a_qa_") as tmp:
            tmp_dir = Path(tmp)

            # 1. Starfactory overview + mid-bay (2x2)
            sf_before = bkp_dir / "Starfactory_Produccion_Video_backup_pre_machinery.blend"
            sf_after = MASTER_SCENES["starfactory"]
            _render_view_panel(sf_before, tmp_dir / "sf_b_wide.png", cam_name="Cam_SF_Interior_6Stations")
            _render_view_panel(sf_after, tmp_dir / "sf_a_wide.png", cam_name="Cam_SF_Interior_6Stations")
            _render_view_panel(sf_before, tmp_dir / "sf_b_mid.png", cam_name="Cam_SF_Mid_Robots_Domes_TPS")
            _render_view_panel(sf_after, tmp_dir / "sf_a_mid.png", cam_name="Cam_SF_Mid_Robots_Domes_TPS")
            sf_comp = out_dir / "starfactory_before_after_comparison.png"
            _compose_2x2_comparison(
                tmp_dir / "sf_b_wide.png",
                tmp_dir / "sf_a_wide.png",
                tmp_dir / "sf_b_mid.png",
                tmp_dir / "sf_a_mid.png",
                ("BEFORE ST01..ST06", "AFTER HERO ST01..ST06", "BEFORE MID ST03..ST06", "AFTER HERO ST03..ST06"),
                sf_comp,
            )
            outputs.append(sf_comp)

            # 2. Starfactory ST01/ST02 línea 304L (1x2 side-by-side)
            _render_view_panel(
                sf_before,
                tmp_dir / "sf_b_st01.png",
                cam_eye=(92.0, 6.0, 5.8),
                cam_target=(56.0, 21.0, 2.2),
                cam_lens=24.0,
            )
            _render_view_panel(
                sf_after,
                tmp_dir / "sf_a_st01.png",
                cam_eye=(92.0, 6.0, 5.8),
                cam_target=(56.0, 21.0, 2.2),
                cam_lens=24.0,
            )
            sf_st01_comp = out_dir / "starfactory_st01_st02_before_after_comparison.png"
            _compose_1x2_comparison(
                tmp_dir / "sf_b_st01.png",
                tmp_dir / "sf_a_st01.png",
                ("BEFORE ST01/ST02 304L", "AFTER HERO ST01/ST02 304L"),
                sf_st01_comp,
            )
            outputs.append(sf_st01_comp)

            # 3. MegaBay 1 (2x2: interior bajo + puente grúa superior)
            mb1_before = bkp_dir / "megabay_1_backup_pre_machinery.blend"
            mb1_after = MASTER_SCENES["megabay1"]
            _render_view_panel(
                mb1_before,
                tmp_dir / "mb1_b_low.png",
                cam_eye=(13.0, -1.5, 17.5),
                cam_target=(-2.0, 0.0, 3.5),
                cam_lens=18.0,
                boost_interior_lights=True,
            )
            _render_view_panel(
                mb1_after,
                tmp_dir / "mb1_a_low.png",
                cam_eye=(13.0, -1.5, 17.5),
                cam_target=(-2.0, 0.0, 3.5),
                cam_lens=18.0,
                boost_interior_lights=True,
            )
            _render_view_panel(
                mb1_before,
                tmp_dir / "mb1_b_top.png",
                cam_eye=(11.5, 11.5, 53.0),
                cam_target=(-2.0, -2.0, 69.5),
                cam_lens=22.0,
                boost_interior_lights=True,
            )
            _render_view_panel(
                mb1_after,
                tmp_dir / "mb1_a_top.png",
                cam_eye=(11.5, 11.5, 53.0),
                cam_target=(-2.0, -2.0, 69.5),
                cam_lens=22.0,
                boost_interior_lights=True,
            )
            mb1_comp = out_dir / "megabay_1_before_after_comparison.png"
            _compose_2x2_comparison(
                tmp_dir / "mb1_b_low.png",
                tmp_dir / "mb1_a_low.png",
                tmp_dir / "mb1_b_top.png",
                tmp_dir / "mb1_a_top.png",
                ("BEFORE MB1 INTERIOR", "AFTER HERO MB1", "BEFORE MB1 CRANES", "AFTER HERO MB1 CRANES"),
                mb1_comp,
            )
            outputs.append(mb1_comp)

            # 4. MegaBay 2 (2x2: interior celdas + puente 180t)
            mb2_before = bkp_dir / "megabay_2_backup_pre_machinery.blend"
            mb2_after = MASTER_SCENES["megabay2"]
            _render_view_panel(
                mb2_before,
                tmp_dir / "mb2_b_low.png",
                cam_eye=(-10.5, -13.0, 9.5),
                cam_target=(7.5, 2.0, 8.5),
                cam_lens=20.0,
                boost_interior_lights=True,
            )
            _render_view_panel(
                mb2_after,
                tmp_dir / "mb2_a_low.png",
                cam_eye=(-10.5, -13.0, 9.5),
                cam_target=(7.5, 2.0, 8.5),
                cam_lens=20.0,
                boost_interior_lights=True,
            )
            _render_view_panel(
                mb2_before,
                tmp_dir / "mb2_b_top.png",
                cam_eye=(-12.0, -12.5, 52.0),
                cam_target=(0.0, -2.5, 68.5),
                cam_lens=22.0,
                boost_interior_lights=True,
            )
            _render_view_panel(
                mb2_after,
                tmp_dir / "mb2_a_top.png",
                cam_eye=(-12.0, -12.5, 52.0),
                cam_target=(0.0, -2.5, 68.5),
                cam_lens=22.0,
                boost_interior_lights=True,
            )
            mb2_comp = out_dir / "megabay_2_before_after_comparison.png"
            _compose_2x2_comparison(
                tmp_dir / "mb2_b_low.png",
                tmp_dir / "mb2_a_low.png",
                tmp_dir / "mb2_b_top.png",
                tmp_dir / "mb2_a_top.png",
                ("BEFORE MB2 CELLS", "AFTER HERO MB2 CELLS", "BEFORE MB2 CRANE 180T", "AFTER HERO MB2 CRANE"),
                mb2_comp,
            )
            outputs.append(mb2_comp)

            # 5. Rollout GSE + Liebherr (2x2: Overview + detalle cercano)
            rg_before = bkp_dir / "starbase_rollout_gse_video_backup_pre_machinery.blend"
            rg_after = MASTER_SCENES["rollout"]
            _render_view_panel(rg_before, tmp_dir / "rg_b_over.png", cam_name="Cam_Rollout_GSE_Overview")
            _render_view_panel(rg_after, tmp_dir / "rg_a_over.png", cam_name="Cam_Rollout_GSE_Overview")
            _render_view_panel(
                rg_before,
                tmp_dir / "rg_b_det.png",
                cam_eye=(24.0, -24.0, 7.5),
                cam_target=(-18.0, 5.0, 4.0),
                cam_lens=28.0,
            )
            _render_view_panel(
                rg_after,
                tmp_dir / "rg_a_det.png",
                cam_eye=(24.0, -24.0, 7.5),
                cam_target=(-18.0, 5.0, 4.0),
                cam_lens=28.0,
            )
            rg_comp = out_dir / "rollout_gse_before_after_comparison.png"
            _compose_2x2_comparison(
                tmp_dir / "rg_b_over.png",
                tmp_dir / "rg_a_over.png",
                tmp_dir / "rg_b_det.png",
                tmp_dir / "rg_a_det.png",
                ("BEFORE ROLLOUT GSE", "AFTER HERO ROLLOUT GSE", "BEFORE GSE CLOSEUP", "AFTER HERO GSE CLOSEUP"),
                rg_comp,
            )
            outputs.append(rg_comp)

    return outputs


# ==============================================================================
# CLI
# ==============================================================================


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--scenes",
        nargs="+",
        default=["all"],
        help="Escenas a integrar: all | starfactory | megabay1 | megabay2 | rollout",
    )
    ap.add_argument(
        "--skip-backup",
        action="store_true",
        help="Omitir creación de backup previo (solo si ya existe)",
    )
    ap.add_argument(
        "--from-backup",
        action="store_true",
        help="Abrir la escena desde `_archivo/backups_blender/*_backup_pre_machinery.blend` (solo lectura) y guardar en la escena maestra",
    )
    ap.add_argument(
        "--render-qa",
        action="store_true",
        help="Renderizar comparativas Before/After en renders/machinery_integration_qa/",
    )
    ap.add_argument(
        "--only-render-qa",
        action="store_true",
        help="Renderizar únicamente las comparativas QA sin modificar escenas .blend",
    )
    return ap.parse_args(list(argv))


def main() -> int:
    args = _parse_args(sys.argv[1:])

    if not args.only_render_qa:
        selected: List[str] = []
        for token in args.scenes:
            for part in token.split(","):
                p = part.strip().lower()
                if not p:
                    continue
                if p == "all":
                    selected = ["starfactory", "megabay1", "megabay2", "rollout"]
                    break
                if p not in MASTER_SCENES:
                    raise ValueError(f"Escena desconocida: {p!r}")
                if p not in selected:
                    selected.append(p)
            if "all" in args.scenes:
                break

        runners = {
            "starfactory": integrate_starfactory,
            "megabay1": integrate_megabay1,
            "megabay2": integrate_megabay2,
            "rollout": integrate_rollout,
        }
        for key in selected:
            print(f"\n>>> Integrando escena maestra: {key} ...")
            res = runners[key](skip_backup=args.skip_backup, from_backup=args.from_backup)
            print(f"[OK] {key}: {res}")

    if args.render_qa or args.only_render_qa:
        print("\n>>> Renderizando comparativas visuales Before/After ...")
        outs = render_m6a_qa_comparisons()
        for p in outs:
            print(f"[QA PNG] {p} ({p.stat().st_size} bytes)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
