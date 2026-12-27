#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
machinery_loader.py
===================
Cargador e instanciador limpio de activos de maquinaria B23 / S43 para Blender 5.1.2.

Características:
- Modos `APPEND_DEDUP` (0 materiales `.001` duplicados, deduplicación de imágenes y
  node_groups, Outliner limpio) y `COLLECTION_INSTANCE`.
- Montaje automático de EOAT (`MCH_09a..d`) en `J6_Flange_Socket` o hueso `J6_Flange`
  compensando el eje `+Y` del `parent_type='BONE'` de Blender (`rot_x = -pi/2`).
- Detección automática de offsets de escena (`MB1_Root`, `MB2_Root`, `SF_Machinery_Root`)
  y cotas reales de `starbase_rollout_gse_video.blend` (`+0.06 m` vs `0.00 m`).
- Copias de seguridad deterministas en `_archivo/backups_blender/` vía `backup_master_scene()`.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import json
import math
import os
import re
import shutil
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import bpy
from mathutils import Matrix, Vector

_SCRIPTS_DIR = str(Path(__file__).resolve().parents[1])
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import config_paths  # noqa: E402

_DUP_SUFFIX_RE = re.compile(r"^(?P<base>.+)\.\d{3}$")


def _resolve_asset_blend_path(asset_id: str, blend_override: Optional[str] = None) -> Path:
    if blend_override:
        p = Path(blend_override)
        if not p.is_file():
            raise FileNotFoundError(f"No existe blend_override: {p}")
        return p

    # Sub-EOATs MCH_09a..d viven dentro de MCH_09_eoats_welding_kit.blend
    lookup_id = (
        "MCH_09_eoats_welding_kit"
        if asset_id.startswith("MCH_09") and asset_id != "MCH_09_eoats_welding_kit"
        else asset_id
    )

    cat_path = Path(config_paths.MACHINERY_CATALOG_JSON)
    if cat_path.is_file():
        cat = json.loads(cat_path.read_text(encoding="utf-8"))
        for entry in cat.get("assets", []):
            if entry.get("asset_id") == lookup_id:
                cand = Path(config_paths.PROJECT_ROOT) / entry["blend_path"]
                if cand.is_file():
                    return cand

    lib_root = Path(config_paths.MACHINERY_LIBRARY_DIR)
    for fam_dir in config_paths.MACHINERY_FAMILY_DIRS.values():
        cand = lib_root / fam_dir / f"{lookup_id}.blend"
        if cand.is_file():
            return cand

    raise FileNotFoundError(
        f"No se encontró archivo .blend para el activo {asset_id!r} en {lib_root}"
    )


def _deduplicate_datablocks(
    new_objs: List[bpy.types.Object],
    pre_mats: Dict[str, bpy.types.Material],
    pre_imgs: Dict[str, bpy.types.Image],
    pre_ngs: Dict[str, bpy.types.NodeTree],
) -> None:
    """Remapea materiales/imágenes/nodegroups `.001` a sus canónicos y purga huérfanos."""
    # 1. Materiales en mallas y slots
    for obj in new_objs:
        if obj.type != "MESH" or obj.data is None:
            continue
        mesh = obj.data
        for idx, mat in enumerate(list(mesh.materials)):
            if mat is None:
                continue
            m = _DUP_SUFFIX_RE.match(mat.name)
            if m:
                base = m.group("base")
                canon = pre_mats.get(base) or bpy.data.materials.get(base)
                if canon is not None and canon is not mat:
                    mesh.materials[idx] = canon
                elif canon is None:
                    mat.name = base
        for slot in obj.material_slots:
            if slot.material is None:
                continue
            m = _DUP_SUFFIX_RE.match(slot.material.name)
            if m:
                base = m.group("base")
                canon = pre_mats.get(base) or bpy.data.materials.get(base)
                if canon is not None and canon is not slot.material:
                    slot.material = canon
                elif canon is None:
                    slot.material.name = base

    # 2. Remapear imágenes y node_groups dentro de materiales y node_groups anidados
    node_trees = [
        mat.node_tree for mat in list(bpy.data.materials) if mat.node_tree is not None
    ] + list(bpy.data.node_groups)
    for nt in node_trees:
        for node in nt.nodes:
            if node.type == "TEX_IMAGE" and node.image is not None:
                m = _DUP_SUFFIX_RE.match(node.image.name)
                if m:
                    base = m.group("base")
                    canon_img = pre_imgs.get(base) or bpy.data.images.get(base)
                    if canon_img is not None and canon_img is not node.image:
                        node.image = canon_img
                    elif canon_img is None:
                        node.image.name = base
            elif node.type == "GROUP" and node.node_tree is not None:
                m = _DUP_SUFFIX_RE.match(node.node_tree.name)
                if m:
                    base = m.group("base")
                    canon_ng = pre_ngs.get(base) or bpy.data.node_groups.get(base)
                    if canon_ng is not None and canon_ng is not node.node_tree:
                        node.node_tree = canon_ng
                    elif canon_ng is None:
                        node.node_tree.name = base

    # 3. Eliminar duplicados sin usuarios (orden dependencias: materials -> node_groups -> images)
    for mat in list(bpy.data.materials):
        if _DUP_SUFFIX_RE.match(mat.name) and mat.users == 0:
            bpy.data.materials.remove(mat)
    removed_ng = True
    while removed_ng:
        removed_ng = False
        for ng in list(bpy.data.node_groups):
            if _DUP_SUFFIX_RE.match(ng.name) and ng.users == 0:
                bpy.data.node_groups.remove(ng)
                removed_ng = True
    for img in list(bpy.data.images):
        if _DUP_SUFFIX_RE.match(img.name) and img.users == 0:
            bpy.data.images.remove(img)


def _find_root_and_rig(
    asset_id: str,
    new_objs: List[bpy.types.Object],
) -> Tuple[bpy.types.Object, Optional[bpy.types.Object]]:
    expected_root = f"{asset_id}_Root"
    root_obj: Optional[bpy.types.Object] = None

    for o in new_objs:
        if o.type == "EMPTY" and (
            o.name == expected_root or o.name.startswith(expected_root + ".")
        ):
            root_obj = o
            break
    if root_obj is None:
        # Fallback: primer Empty sin padre dentro de new_objs
        new_set = set(new_objs)
        for o in new_objs:
            if o.type == "EMPTY" and (o.parent is None or o.parent not in new_set):
                root_obj = o
                break
    if root_obj is None and new_objs:
        root_obj = new_objs[0]
    if root_obj is None:
        raise RuntimeError(f"No se importaron objetos para {asset_id!r}")

    rig_obj: Optional[bpy.types.Object] = None
    for o in new_objs:
        if o.type == "ARMATURE":
            rig_obj = o
            break
    if rig_obj is None:
        for o in new_objs:
            if o.type == "EMPTY" and o.name.startswith("CTRL_"):
                rig_obj = o
                break

    return root_obj, rig_obj


def _attach_eoat_to_robot(
    eoat_root: bpy.types.Object,
    robot_objs: List[bpy.types.Object],
    rig_obj: Optional[bpy.types.Object],
    socket_obj: Optional[bpy.types.Object] = None,
) -> None:
    if socket_obj is None:
        for o in robot_objs:
            if o.type == "EMPTY" and (
                o.name == "J6_Flange_Socket"
                or o.name.startswith("J6_Flange_Socket.")
                or o.name == "J6_Flange"
                or o.name.startswith("J6_Flange.")
            ):
                socket_obj = o
                break

    if socket_obj is not None:
        eoat_root.parent = socket_obj
        eoat_root.parent_type = "OBJECT"
        eoat_root.matrix_parent_inverse = Matrix.Identity(4)
        eoat_root.location = (0.0, 0.0, 0.0)
        eoat_root.rotation_euler = (0.0, 0.0, 0.0)
        return

    if rig_obj is not None and rig_obj.type == "ARMATURE" and "J6_Flange" in rig_obj.data.bones:
        eoat_root.parent = rig_obj
        eoat_root.parent_type = "BONE"
        eoat_root.parent_bone = "J6_Flange"
        eoat_root.matrix_parent_inverse = Matrix.Identity(4)
        eoat_root.location = (0.0, 0.0, 0.0)
        # Compensación eje +Y de parent_type='BONE' -> alinea +Z del EOAT con eje +Z saliente de brida
        eoat_root.rotation_euler = (-math.pi * 0.5, 0.0, 0.0)
        return

    raise RuntimeError(
        "El robot destino no expone 'J6_Flange_Socket' Empty ni hueso 'J6_Flange' en su Armature."
    )


def load_machinery_asset(
    asset_id: str,
    location: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    rot_z_deg: float = 0.0,
    parent: Optional[bpy.types.Object] = None,
    target_collection: Optional[bpy.types.Collection] = None,
    eoat: Optional[str] = None,
    instance_mode: str = "APPEND_DEDUP",
    scale: Tuple[float, float, float] = (1.0, 1.0, 1.0),
    name_prefix: Optional[str] = None,
    blend_override: Optional[str] = None,
    eoat_blend_override: Optional[str] = None,
) -> Tuple[bpy.types.Object, Optional[bpy.types.Object]]:
    """Carga un activo de maquinaria Perfil B en la escena activa sin materiales duplicados `.001`."""
    mode = instance_mode.upper()
    if mode not in ("APPEND_DEDUP", "COLLECTION_INSTANCE"):
        raise ValueError(f"instance_mode inválido: {instance_mode!r}")

    blend_path = _resolve_asset_blend_path(asset_id, blend_override=blend_override)
    dst_col = target_collection if target_collection is not None else bpy.context.scene.collection

    candidate_col_names = [f"ASSET_{asset_id}", asset_id]
    is_mch09_sub = asset_id.startswith("MCH_09") and asset_id != "MCH_09_eoats_welding_kit"

    if mode == "COLLECTION_INSTANCE":
        if eoat:
            warnings.warn(
                f"load_machinery_asset({asset_id!r}): el parámetro eoat={eoat!r} se ignora en modo "
                "instance_mode='COLLECTION_INSTANCE'. Use 'APPEND_DEDUP' para acoplar EOAT a J6_Flange.",
                RuntimeWarning,
                stacklevel=2,
            )
        pre_cols = set(bpy.data.collections)
        with bpy.data.libraries.load(str(blend_path), link=True) as (data_from, data_to):
            avail = list(data_from.collections)
            chosen = next((c for c in candidate_col_names if c in avail), None)
            if chosen is None and is_mch09_sub:
                raise ValueError(
                    f"Sub-EOAT desconocido {asset_id!r} en {blend_path.name} (disponibles: {avail})"
                )
            if chosen is None and avail:
                chosen = avail[0]
            if chosen is None:
                raise RuntimeError(f"Sin colecciones en {blend_path}")
            data_to.collections = [chosen]

        linked_col = next((c for c in data_to.collections if c is not None), None)
        if linked_col is None:
            new_cols = [c for c in bpy.data.collections if c not in pre_cols]
            linked_col = new_cols[0] if new_cols else None
        if linked_col is None:
            raise RuntimeError(f"Error vinculando colección de {blend_path}")

        inst_name = f"{name_prefix or ''}{asset_id}_Inst"
        inst_obj = bpy.data.objects.new(inst_name, None)
        inst_obj.instance_type = "COLLECTION"
        inst_obj.instance_collection = linked_col
        dst_col.objects.link(inst_obj)
        if parent is not None:
            inst_obj.parent = parent
            inst_obj.matrix_parent_inverse = Matrix.Identity(4)
        inst_obj.location = tuple(location)
        inst_obj.rotation_euler = (0.0, 0.0, math.radians(rot_z_deg))
        inst_obj.scale = tuple(scale)
        return inst_obj, None

    # --- APPEND_DEDUP ---
    pre_mats = {m.name: m for m in bpy.data.materials}
    pre_imgs = {im.name: im for im in bpy.data.images}
    pre_ngs = {ng.name: ng for ng in bpy.data.node_groups}
    pre_objs = set(bpy.data.objects)
    pre_cols = set(bpy.data.collections)

    with bpy.data.libraries.load(str(blend_path), link=False) as (data_from, data_to):
        avail = list(data_from.collections)
        chosen = next((c for c in candidate_col_names if c in avail), None)
        if chosen is None and is_mch09_sub:
            raise ValueError(
                f"Sub-EOAT desconocido {asset_id!r} en {blend_path.name} (disponibles: {avail})"
            )
        if chosen is None and avail:
            chosen = avail[0]
        if chosen is None:
            raise RuntimeError(f"Sin colecciones en {blend_path}")
        data_to.collections = [chosen]

    new_objs = [o for o in bpy.data.objects if o not in pre_objs]
    new_cols = [c for c in bpy.data.collections if c not in pre_cols]

    _deduplicate_datablocks(new_objs, pre_mats, pre_imgs, pre_ngs)

    # Enlazar objetos importados limpiamente en dst_col y retirar colecciones envoltorio redundantes
    for obj in new_objs:
        if obj.name not in dst_col.objects:
            dst_col.objects.link(obj)
        for col in list(obj.users_collection):
            if col in new_cols and col is not dst_col:
                col.objects.unlink(obj)

    new_col_set = set(new_cols)
    removed_any = True
    while removed_any:
        removed_any = False
        for col in list(new_col_set):
            if col == dst_col:
                new_col_set.discard(col)
                continue
            try:
                is_empty = len(col.objects) == 0 and len(col.children) == 0
            except ReferenceError:
                new_col_set.discard(col)
                continue
            if is_empty:
                bpy.data.collections.remove(col)
                new_col_set.discard(col)
                removed_any = True

    root_obj, rig_obj = _find_root_and_rig(asset_id, new_objs)
    socket_obj: Optional[bpy.types.Object] = None
    for o in new_objs:
        if o.type == "EMPTY" and (
            o.name == "J6_Flange_Socket"
            or o.name.startswith("J6_Flange_Socket.")
            or o.name == "J6_Flange"
            or o.name.startswith("J6_Flange.")
        ):
            socket_obj = o
            break

    if name_prefix:
        for obj in new_objs:
            if obj.name == "Rig_Liebherr_LR11350":
                continue
            m_dup = _DUP_SUFFIX_RE.match(obj.name)
            if m_dup and m_dup.group("base") == "Rig_Liebherr_LR11350":
                cand_name = f"{name_prefix}Rig_Liebherr_LR11350"
                obj.name = cand_name if cand_name not in bpy.data.objects else f"{name_prefix}{obj.name}"
            else:
                obj.name = f"{name_prefix}{obj.name}"

    if parent is not None:
        root_obj.parent = parent
        root_obj.matrix_parent_inverse = Matrix.Identity(4)
    root_obj.location = tuple(location)
    root_obj.rotation_euler = (0.0, 0.0, math.radians(rot_z_deg))
    root_obj.scale = tuple(scale)
    bpy.context.view_layer.update()

    if eoat:
        def _rollback_robot_and_eoat() -> None:
            for orphan_obj in list(bpy.data.objects):
                if orphan_obj not in pre_objs:
                    try:
                        bpy.data.objects.remove(orphan_obj, do_unlink=True)
                    except ReferenceError:
                        pass
            for orphan_col in list(bpy.data.collections):
                if orphan_col not in pre_cols:
                    try:
                        bpy.data.collections.remove(orphan_col)
                    except ReferenceError:
                        pass

        try:
            has_j6_bone = (
                rig_obj is not None
                and rig_obj.type == "ARMATURE"
                and "J6_Flange" in rig_obj.data.bones
            )
            if socket_obj is None and not has_j6_bone:
                raise RuntimeError(
                    "El robot destino no expone 'J6_Flange_Socket' Empty ni hueso 'J6_Flange' en su Armature."
                )
            eoat_root, _ = load_machinery_asset(
                eoat,
                location=(0.0, 0.0, 0.0),
                rot_z_deg=0.0,
                target_collection=dst_col,
                instance_mode="APPEND_DEDUP",
                name_prefix=name_prefix,
                blend_override=eoat_blend_override,
            )
            _attach_eoat_to_robot(eoat_root, new_objs, rig_obj, socket_obj=socket_obj)
            bpy.context.view_layer.update()
        except Exception:
            _rollback_robot_and_eoat()
            raise

    return root_obj, rig_obj


def get_scene_root_offset(root_name: str) -> Tuple[Optional[bpy.types.Object], Vector]:
    """Devuelve `(root_obj, world_translation)` para `MB1_Root`, `MB2_Root`, `SF_Machinery_Root`, etc."""
    obj = bpy.data.objects.get(root_name)
    if obj is None:
        return None, Vector((0.0, 0.0, 0.0))
    return obj, obj.matrix_world.translation.copy()


def detect_rollout_ground_z(surface: str = "highway4") -> float:
    """Detecta la cota Z real de apoyo en `starbase_rollout_gse_video.blend`."""
    surf = surface.lower()
    obj_name = "Hwy4_Road_Asphalt" if surf in ("highway4", "asphalt", "road") else "Hwy4_Terrain_Base"
    default_z = 0.06 if obj_name == "Hwy4_Road_Asphalt" else 0.00
    obj = bpy.data.objects.get(obj_name)
    if obj is None or obj.type != "MESH":
        return default_z

    mw = obj.matrix_world
    max_z = max((mw @ Vector(corner)).z for corner in obj.bound_box)
    return round(float(max_z), 4)


def backup_master_scene(
    scene_path: str | Path,
    backup_dir: Optional[str | Path] = None,
    overwrite: bool = False,
    timestamped: bool = False,
) -> Path:
    """Copia de seguridad determinista de una escena maestra en `_archivo/backups_blender/`."""
    src = Path(scene_path)
    if not src.is_file():
        raise FileNotFoundError(f"No existe la escena maestra a respaldar: {src}")

    dst_dir = (
        Path(backup_dir)
        if backup_dir is not None
        else Path(config_paths.BACKUPS_BLENDER_DIR)
    )
    dst_dir.mkdir(parents=True, exist_ok=True)

    if timestamped:
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")
        dst = dst_dir / f"{src.stem}_backup_{ts}{src.suffix}"
    else:
        dst = dst_dir / f"{src.stem}_backup_pre_machinery{src.suffix}"

    if dst.exists() and not overwrite and not timestamped:
        # Preservar backup original previo a integración
        return dst

    shutil.copy2(src, dst)
    if not dst.is_file() or dst.stat().st_size != src.stat().st_size:
        raise IOError(f"Fallo al verificar tamaño de copia de seguridad: {dst}")
    return dst
