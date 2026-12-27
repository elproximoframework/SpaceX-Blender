#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
06_consolidate_starfactory_14_stations.py
=========================================
Consolida en la escena maestra `Blender/starbase/video_production/Starfactory_Produccion_Video.blend`
TODAS las estaciones industriales de fabricación de Starship & Super Heavy Block 3 creadas en
`2026-12-12-DirectoVuelo16` (14 estaciones completas dentro de Starfactory, sin colisiones con
pilares, cubiertas ni flota existente).

Arquitectura de 3 Corredores (Z-up, 1 u = 1 m, Blender 5.1.2):
  - CORREDOR NORTE (Bay 4, Y ∈ [-0.5, +20.5], techo 18,3 m):
      ST01_Bobinas_Acero_304L                (conservada, X=[65..93])
      ST02_Linea_Rolado_Anillos_V16          (B23-01A Hero, X=[14..61])
      ST03_Apilado_Barril4X_Elevador_V16     (B23-01A4 Hero + elevador bietapa, X=[-5..11])
      ST04_Prensa_Hidraulica_Domos_V16       (B23-01B1 Hero + gajos + RTU, X=[-43..-15])
      ST05_Celda_Robotica_TPS                (conserva robots/carros + barril Hero S43-00C Crunchwrap, X=[-76..-55])
      ST06_Integracion_Raptor3               (conservada, X=[-111..-84])
      ST11_Convoy_Remolcador_MCH34_V16       (Avenida Central Bay 4, X=[-62..-44], Y=[0..10])
  - CORREDOR CENTRAL-SUR (Bay 3, Y ∈ [-24.5, -3.5], techo 18,3 m):
      ST07_Soldadura_Orbital_Domo_V16        (B23-01B2 Hero 16 gajos + brazo orbital, X=[114..126])
      ST08_Union_Domo_Barril_Sleeving_V16    (B23-01B3 Hero MCH_11 + MCH_12, X=[88..105])
      ST09_Soldadura_Pines_TPS_MCH41_V16     (S43-00B Hero MCH_41 pines 304L, X=[63..76])
      ST10_Carga_Base_Ruedas_MCH34_V16       (B23-01A5 Hero MCH_34 + barril 4× izado, X=[36..49])
      ST12_Revista_12_Secciones_Fase1_V16    (B23-01A6 Hero 12 secciones: 7 Ship + 5 Booster, X=[-118..+9])
  - CORREDOR SUR / NAVE ALTA DE OJIVAS (Bay 1 y Bay 2, Y ∈ [-70.9, -26.0], techo 24,0 m):
      ST13_Nave_Ojivas_Union_NC_PL3_V16      (Bay 2, S43-01 Hero NC + PL:3 + 2× elevadores robóticos, X=[-56..-39])
      ST14_Integracion_Aletas_Delanteras_V16 (Bay 1, S43-01B Hero Forward Flaps V3 + 2× MCH_20 + 2× MCH_36, X=[-70..-31])

Idempotente: parte siempre del backup `Starfactory_Produccion_Video_backup_pre_vuelo16_14stations.blend`
en `_archivo/backups_blender/` y garantiza DupMats == 0 y cobertura UV >= 98% (100% en maquinaria).
"""

from __future__ import annotations

import os
import re
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

sys.dont_write_bytecode = True

import bmesh
import bpy
from mathutils import Matrix, Vector

_SCRIPTS_DIR = str(Path(__file__).resolve().parents[1])
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import config_paths as cp  # noqa: E402

VUELO16_WORK_DIR = Path(
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\Extra"
    r"\2026-12-12-DirectoVuelo16\blender_construccion_b23_s43"
    r"\motion_remotion\blender_work"
)

MASTER_BLEND = Path(cp.STARBASE_DIR) / "video_production" / "Starfactory_Produccion_Video.blend"
BACKUP_BLEND = (
    Path(cp.BACKUPS_BLENDER_DIR)
    / "Starfactory_Produccion_Video_backup_pre_vuelo16_14stations.blend"
)


# ---------------------------------------------------------------------------
# Especificación de las 11 extracciones de DirectoVuelo16
# ---------------------------------------------------------------------------
# Cada tupla define:
#   tag:              prefijo único y nombre de colección de staging
#   target_col_name:  nombre de la subcolección final bajo SF_MAQUINARIA_FABRICACION_VIDEO
#   rel_blend:        ruta relativa dentro de VUELO16_WORK_DIR
#   hero_frame:       fotograma exacto de pose heroica a evaluar y hornear
#   src_collections:  colecciones origen a inspeccionar
#   include_roots:    si no es None, solo se incluyen objetos cuyo ancestro raíz esté aquí
#   exclude_substrings: subcadenas de nombre a excluir (chispas, arcos, grúas redundantes, etc.)
#   offset_xyz:       traslación (dx, dy, dz) en mundo para colocar la estación en su slot final
#   clamp_z_max:      si no es None, baja cualquier malla alta (p. ej. puente grúa) por encima de esta cota
#   min_z_top_filter: descarta mallas escondidas bajo el suelo cuyo z_max < este umbral
STATION_SPECS = [
    {
        "tag": "ST02_V16",
        "target_col_name": "ST02_Linea_Rolado_Anillos_V16",
        "rel_blend": r"sim_b23_01a_bobina_anillos_stringers\sim_b23_01a_bobina_anillos_stringers.blend",
        "hero_frame": 300,
        "src_collections": ["B23_01A_HERO_ST02"],
        "include_roots": None,
        "exclude_substrings": ["WeldSpark", "TIGArc", "ActiveCoil", "PathC1", "Spark"],
        "offset_xyz": (0.0, 0.0, 0.0),
        "clamp_z_max": 18.0,
        "min_z_top_filter": 0.02,
    },
    {
        "tag": "ST03_V16",
        "target_col_name": "ST03_Apilado_Barril4X_Elevador_V16",
        "rel_blend": r"sim_b23_01a4_cuarto_anillo_barril_4x\sim_b23_01a4_cuarto_anillo_barril_4x.blend",
        "hero_frame": 240,
        "src_collections": ["B23_01A4_HERO_BARREL4X"],
        "include_roots": None,
        "exclude_substrings": ["WeldSpark", "TIGArc", "Spark", "HeroCrane"],
        "offset_xyz": (-19.0, 0.5, 0.0),
        "clamp_z_max": 18.0,
        "min_z_top_filter": 0.02,
    },
    {
        "tag": "ST04_V16",
        "target_col_name": "ST04_Prensa_Hidraulica_Domos_V16",
        "rel_blend": r"sim_b23_01b1_prensa_gajos_domo\sim_b23_01b1_prensa_gajos_domo.blend",
        "hero_frame": 300,
        "src_collections": ["B23_01B1_HERO_DOME_PRESS"],
        "include_roots": None,
        "exclude_substrings": ["Spark", "BeaconHalo"],
        "offset_xyz": (-34.0, 0.0, 0.0),
        "clamp_z_max": 18.0,
        "min_z_top_filter": 0.02,
    },
    {
        "tag": "ST05_BARREL_V16",
        "target_col_name": "ST05_Celda_Robotica_TPS",  # se fusiona dentro de ST05 existente
        "rel_blend": r"sim_s43_00c_colocacion_losetas_crunchwrap\sim_s43_00c_colocacion_losetas_crunchwrap.blend",
        "hero_frame": 270,
        "src_collections": ["S43_00C_HERO_TPS_CRUNCHWRAP"],
        "include_roots": None,
        "exclude_substrings": ["Spark"],
        "offset_xyz": (-80.0, 3.55, 0.0),
        "clamp_z_max": 18.0,
        "min_z_top_filter": 0.02,
    },
    {
        "tag": "ST07_V16",
        "target_col_name": "ST07_Soldadura_Orbital_Domo_V16",
        "rel_blend": r"sim_b23_01b2_soldadura_orbital_domo\sim_b23_01b2_soldadura_orbital_domo.blend",
        "hero_frame": 270,
        "src_collections": ["B23_01B2_HERO_ORBITAL_WELD"],
        "include_roots": None,
        "exclude_substrings": ["Spark", "TIGArc"],
        "offset_xyz": (119.0, -27.5, 0.0),  # M0.4: shifted into X[126,138] Y[-20,-8] + 2-dome buffer
        "clamp_z_max": 18.0,
        "min_z_top_filter": 0.02,
    },
    {
        "tag": "ST08_V16",
        "target_col_name": "ST08_Union_Domo_Barril_Sleeving_V16",
        "rel_blend": r"sim_b23_01b3_union_domo_barril\sim_b23_01b3_union_domo_barril.blend",
        "hero_frame": 270,
        "src_collections": ["B23_01B3_HERO_DOME_BARREL"],
        "include_roots": None,
        "exclude_substrings": ["WeldSpark", "TIGArc", "Spark", "HeroCrane"],
        "offset_xyz": (81.0, -26.0, 0.0),
        "clamp_z_max": 18.0,
        "min_z_top_filter": 0.02,
    },
    {
        "tag": "ST09_V16",
        "target_col_name": "ST09_Soldadura_Pines_TPS_MCH41_V16",
        "rel_blend": r"sim_s43_00b_estacion_pines_tps\sim_s43_00b_estacion_pines_tps.blend",
        "hero_frame": 270,
        "src_collections": ["S43_00B_HERO_TPS_PINS"],
        "include_roots": None,
        "exclude_substrings": ["Spark", "TIGArc"],
        "offset_xyz": (56.0, -26.0, 0.0),
        "clamp_z_max": 18.0,
        "min_z_top_filter": 0.02,
    },
    {
        "tag": "ST10_V16",
        "target_col_name": "ST10_Carga_Base_Ruedas_MCH34_V16",
        "rel_blend": r"sim_b23_01a5_traslado_barril_4x_base_ruedas\sim_b23_01a5_traslado_barril_4x_base_ruedas.blend",
        "hero_frame": 270,
        "src_collections": ["B23_01A5_HERO_TRANSFER"],
        "include_roots": [
            "B23_01A5_Cart_MCH_34_ring_barrel_transfer_cart_Root",
        ],
        "exclude_substrings": ["Spark", "HeroCrane"],  # M0.4: exclude HeroCrane
        "offset_xyz": (35.0, -24.0, 0.0),
        "clamp_z_max": 18.0,
        "min_z_top_filter": 0.02,
    },
    {
        "tag": "ST11_V16",
        "target_col_name": "ST11_Convoy_Remolcador_MCH34_V16",
        "rel_blend": r"sim_b23_01a6_recorrido_starfactory_secciones\sim_b23_01a6_recorrido_starfactory_secciones.blend",
        "hero_frame": 420,
        "src_collections": ["B23_01A6_HERO_CONVOY_SECTIONS"],
        "include_roots": ["B23A6_Convoy_Root"],
        "exclude_substrings": ["Spark"],
        "offset_xyz": (3.0, -1.2, 0.0),
        "clamp_z_max": 18.0,
        "min_z_top_filter": 0.02,
    },
    {
        "tag": "ST12_V16",
        "target_col_name": "ST12_Revista_12_Secciones_Fase1_V16",
        "rel_blend": r"sim_b23_01a6_recorrido_starfactory_secciones\sim_b23_01a6_recorrido_starfactory_secciones.blend",
        "hero_frame": 420,
        "src_collections": ["B23_01A6_HERO_CONVOY_SECTIONS"],
        "include_roots": None,
        "exclude_substrings": ["Convoy", "Spark"],
        "offset_xyz": (4.0, -30.5, 0.0),
        "min_final_x": -112.0,  # M0.4: keep X >= -112.0
        "clamp_z_max": 13.5,    # M0.4: clamp_z_max = 13.5 m
        "min_z_top_filter": 0.02,
    },
    {
        "tag": "ST13_V16",
        "target_col_name": "ST13_Nave_Ojivas_Union_NC_PL3_V16",
        "rel_blend": r"sim_s43_01_ojiva_pl3_pez\sim_s43_01_ojiva_pl3_pez.blend",
        "hero_frame": 330,
        "src_collections": ["S43_01_HERO_STATION", "SHIP43_V3", "S43_01_RIG"],  # M0.4: removed S43_HEADER_INTERNALS
        "include_roots": None,
        "exclude_substrings": ["Spark", "TIGArc", "FX_CUTTER", "HeroCrane", "MCH_16"],  # M0.4: exclude HeroCrane & extracted ST15 MCH_16
        "offset_xyz": (-72.0, -4.3, 0.0),
        "sub_deltas": [
            (["nc_", "nosecone", "ship_mod_07"], (15.50, 0.0, -7.360)),
        ],
        "clamp_z_max": 23.6,
        "min_z_top_filter": 0.02,
    },
    {
        "tag": "ST14_V16",
        "target_col_name": "ST14_Integracion_Aletas_Delanteras_V16",
        "rel_blend": r"sim_s43_01b_aletas_delanteras_nc\sim_s43_01b_aletas_delanteras_nc.blend",
        "hero_frame": 270,
        "src_collections": ["S43_01B_HERO_STATION", "SHIP43_V3", "S43_01B_RIG"],
        "include_roots": None,
        "exclude_substrings": ["Spark", "TIGArc", "HeroCrane"],  # M0.4: exclude HeroCrane
        "offset_xyz": (-75.0, -21.7, 0.0),
        "sub_deltas": [
            (["mch_36", "jlg_"], (0.0, -2.50, 0.0)),  # M0.4 fix: ΔY = -2.50 m (NOT ΔZ!) so MCH_36 stays seated at Z >= 0.0
            (["mch_11", "s43b_tt_", "pl3", "ship_mod_06"], (0.0, -0.65, 0.0)),  # M0.4 fix: ΔY = -0.65 m (NOT ΔZ!) so ST14 stays seated at Z >= 0.0
            (["nc_", "nosecone", "ship_mod_07"], (-25.0, -4.0, -5.646)),
        ],
        "clamp_z_max": 23.6,
        "min_z_top_filter": 0.02,
    },
    {
        "tag": "ST15_V16",
        "target_col_name": "ST15_Ensamblaje_Ojiva_MCH16",
        "rel_blend": r"sim_s43_01_ojiva_pl3_pez\sim_s43_01_ojiva_pl3_pez.blend",
        "hero_frame": 330,
        "src_collections": ["S43_01_HERO_STATION"],
        "include_roots": ["S43_01_MCH_16_nosecone_stretch_jig_Root"],
        "exclude_substrings": ["Spark", "TIGArc", "FX_CUTTER", "HeroCrane"],
        "ignore_hidden": True,  # MCH_16 is parked hidden at frame 330 in source blend
        "offset_xyz": (-72.0, -3.5, 0.0),  # +0.8 m N clears ST12 Y_max=-9.2 -> Y[-8.8, +1.8]
        "clamp_z_max": 23.6,
        "min_z_top_filter": 0.02,
    },
]


# ---------------------------------------------------------------------------
# Utilidades de Geometría, UVs y Materiales
# ---------------------------------------------------------------------------

def _ensure_box_uv(me: bpy.types.Mesh, scale: float = 0.5) -> bool:
    """Garantiza que la malla tiene al menos una capa UV mediante proyección cúbica BMesh."""
    if len(me.uv_layers) > 0 or len(me.polygons) == 0:
        return False
    bm = bmesh.new()
    bm.from_mesh(me)
    uv_layer = bm.loops.layers.uv.verify()
    for face in bm.faces:
        n = face.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in face.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                u, v = co.x * scale, co.y * scale
            elif ax >= ay and ax >= az:
                u, v = co.y * scale, co.z * scale
            else:
                u, v = co.x * scale, co.z * scale
            loop[uv_layer].uv = (u, v)
    bm.to_mesh(me)
    bm.free()
    me.update()
    return True


def _is_effectively_visible(obj: bpy.types.Object) -> bool:
    """Comprueba que el objeto y toda su cadena de padres estén visibles en viewport y render."""
    if obj.hide_render or obj.hide_viewport:
        return False
    cur = obj.parent
    while cur is not None:
        if cur.hide_render or cur.hide_viewport:
            return False
        cur = cur.parent
    return True


def _root_of(obj: bpy.types.Object, scope_set: Set[bpy.types.Object]) -> bpy.types.Object:
    cur = obj
    while cur.parent is not None and cur.parent in scope_set:
        cur = cur.parent
    return cur


def _world_bbox(obj: bpy.types.Object) -> Tuple[Vector, Vector]:
    mn = Vector((1e9, 1e9, 1e9))
    mx = Vector((-1e9, -1e9, -1e9))
    for corner in obj.bound_box:
        w = obj.matrix_world @ Vector(corner)
        mn.x = min(mn.x, w.x)
        mn.y = min(mn.y, w.y)
        mn.z = min(mn.z, w.z)
        mx.x = max(mx.x, w.x)
        mx.y = max(mx.y, w.y)
        mx.z = max(mx.z, w.z)
    return mn, mx


def _mat_signature(mat: bpy.types.Material) -> Tuple:
    """Firma estructural de material independiente de idioma (por tipo de nodo)."""
    if not mat.use_nodes or not mat.node_tree:
        dc = tuple(round(float(c), 3) for c in mat.diffuse_color)
        return ("NO_NODES", dc, round(float(mat.metallic), 3), round(float(mat.roughness), 3))
    nt = mat.node_tree
    nodes_sig = []
    for n in sorted(nt.nodes, key=lambda x: (x.type, x.name)):
        if n.type == "BSDF_PRINCIPLED":
            vals = []
            for idx in (0, 1, 2, 3, 27, 28):  # BaseColor, Metallic, Roughness, IOR, Emission
                if idx < len(n.inputs):
                    inp = n.inputs[idx]
                    dv = getattr(inp, "default_value", None)
                    if dv is not None:
                        try:
                            vals.append((inp.name, tuple(round(float(x), 3) for x in dv)))
                        except TypeError:
                            vals.append((inp.name, round(float(dv), 3)))
            nodes_sig.append((n.type, tuple(vals)))
        elif n.type == "TEX_IMAGE":
            img_name = n.image.name if n.image else None
            nodes_sig.append((n.type, img_name))
        else:
            nodes_sig.append((n.type,))
    return (
        "NODES",
        tuple(nodes_sig),
        len(nt.links),
        getattr(mat, "blend_method", ""),
    )


def deduplicate_all_materials() -> Tuple[int, int]:
    """
    Elimina al 100% los sufijos `.001/.002/...` en todos los materiales:
      1. Si un material `.NNN` coincide en firma con su base (u otro material limpio ya visto),
         se reasigna al material limpio.
      2. Si tiene firma distinta a su base, se renombra limpiamente a `<base>_V16_<k>`
         conservando intacto su aspecto visual y logrando DupMats == 0.
    """
    dup_re = re.compile(r"^(.+)\.(\d{3})$")
    sig_to_clean: Dict[Tuple, bpy.types.Material] = {}
    clean_names: Set[str] = set()

    # Primera pasada: registrar materiales ya limpios
    for m in list(bpy.data.materials):
        if not dup_re.match(m.name):
            clean_names.add(m.name)
            sig = _mat_signature(m)
            sig_to_clean.setdefault(sig, m)

    merged = 0
    renamed = 0
    for m in list(bpy.data.materials):
        match = dup_re.match(m.name)
        if not match:
            continue
        base_name = match.group(1)
        sig = _mat_signature(m)

        # Preferir base_name exacto si coincide en firma
        base_mat = bpy.data.materials.get(base_name)
        target = None
        if base_mat is not None and not dup_re.match(base_mat.name) and _mat_signature(base_mat) == sig:
            target = base_mat
        elif sig in sig_to_clean:
            target = sig_to_clean[sig]

        if target is not None and target != m:
            m.user_remap(target)
            bpy.data.materials.remove(m)
            merged += 1
        else:
            # Firma única: darle un nombre limpio sin .NNN
            idx = 1
            new_name = f"{base_name}_V16_{idx}"
            while new_name in clean_names or bpy.data.materials.get(new_name) is not None:
                idx += 1
                new_name = f"{base_name}_V16_{idx}"
            m.name = new_name
            clean_names.add(new_name)
            sig_to_clean[sig] = m
            renamed += 1

    return merged, renamed


# ---------------------------------------------------------------------------
# Fase 1: Extracción y horneado de pose heroica por escena de DirectoVuelo16
# ---------------------------------------------------------------------------

def bake_station_to_stage(spec: dict, stage_dir: Path) -> Path:
    tag = spec["tag"]
    src_blend = VUELO16_WORK_DIR / spec["rel_blend"]
    if not src_blend.is_file():
        raise FileNotFoundError(f"No existe escena origen para {tag}: {src_blend}")

    bpy.ops.wm.open_mainfile(filepath=str(src_blend))
    scene = bpy.context.scene
    scene.frame_set(spec["hero_frame"])
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()

    # Reunir objetos de las colecciones solicitadas
    scope_objs: List[bpy.types.Object] = []
    seen_ids: Set[int] = set()
    for cname in spec["src_collections"]:
        col = bpy.data.collections.get(cname)
        if col is None:
            print(f"  [WARN] {tag}: colección {cname} no encontrada")
            continue
        for o in col.all_objects:
            if o.as_pointer() not in seen_ids:
                seen_ids.add(o.as_pointer())
                scope_objs.append(o)

    scope_set = set(scope_objs)
    include_roots = set(spec["include_roots"]) if spec["include_roots"] else None
    excl_subs = [s.lower() for s in spec["exclude_substrings"]]

    export_col_name = f"STAGE_{tag}"
    export_col = bpy.data.collections.new(export_col_name)
    scene.collection.children.link(export_col)

    root_empty = bpy.data.objects.new(f"ROOT_{tag}", None)
    root_empty.empty_display_type = "PLAIN_AXES"
    root_empty.empty_display_size = 1.0
    export_col.objects.link(root_empty)

    baked_count = 0
    skipped_hidden = 0
    skipped_subfloor = 0

    for obj in scope_objs:
        if obj.type != "MESH":
            continue
        if not spec.get("ignore_hidden", False) and not _is_effectively_visible(obj):
            skipped_hidden += 1
            continue

        # Comprobar inclusión por ancestro raíz y exclusión por subcadena en cadena de nombres
        root = _root_of(obj, scope_set)
        if include_roots is not None and root.name not in include_roots:
            continue

        chain_names = [obj.name.lower()]
        p = obj.parent
        while p is not None:
            chain_names.append(p.name.lower())
            p = p.parent
        if any(ex in nm for nm in chain_names for ex in excl_subs):
            continue

        eval_obj = obj.evaluated_get(depsgraph)
        try:
            me = bpy.data.meshes.new_from_object(
                eval_obj, preserve_all_data_layers=True, depsgraph=depsgraph
            )
        except Exception as exc:
            print(f"  [WARN] {tag}: no se pudo hornear {obj.name}: {exc}")
            continue

        if len(me.vertices) == 0 or len(me.polygons) == 0:
            bpy.data.meshes.remove(me)
            continue

        # Comprobar cota Z mundial real (filtrar piezas aparcadas bajo suelo)
        mw = eval_obj.matrix_world.copy()
        zs = [(mw @ v.co).z for v in me.vertices]
        z_max = max(zs)
        z_min = min(zs)
        if z_max < spec["min_z_top_filter"] or z_min < -2.0:
            bpy.data.meshes.remove(me)
            skipped_subfloor += 1
            continue

        # Aplicar sub_deltas por subensamblaje (p. ej. MCH_36, MCH_11+PL:3, NC en ST13/ST14)
        for subs, (sdx, sdy, sdz) in spec.get("sub_deltas", []):
            if any(sub in nm for nm in chain_names for sub in subs):
                mw = Matrix.Translation((sdx, sdy, sdz)) @ mw
                break

        # Aplicar límite mínimo X final (p. ej. ST12 X >= -112.0)
        min_fx = spec.get("min_final_x")
        if min_fx is not None:
            dx_off = spec["offset_xyz"][0]
            min_world_x = min((mw @ v.co).x for v in me.vertices) + dx_off
            if min_world_x < min_fx:
                mw = Matrix.Translation((min_fx - min_world_x, 0.0, 0.0)) @ mw

        # Si el objeto es parte de un puente grúa que sobresale del techo del bay, ajustarlo abajo
        clamp_z = spec.get("clamp_z_max")
        if clamp_z is not None:
            z_max_cur = max((mw @ v.co).z for v in me.vertices)
            if z_max_cur > clamp_z:
                dz_fix = clamp_z - z_max_cur
                mw = Matrix.Translation((0.0, 0.0, dz_fix)) @ mw

        _ensure_box_uv(me, scale=0.5)
        new_name = f"{tag}_{obj.name}"
        me.name = f"{new_name}_Mesh"
        new_obj = bpy.data.objects.new(new_name, me)
        new_obj.matrix_world = mw
        new_obj.parent = root_empty
        new_obj.matrix_parent_inverse = Matrix.Identity(4)
        export_col.objects.link(new_obj)
        baked_count += 1

    # Aplicar traslación destino al nodo raíz de la estación
    dx, dy, dz = spec["offset_xyz"]
    root_empty.location = Vector((dx, dy, dz))
    bpy.context.view_layer.update()

    # Calcular bbox final
    mn = Vector((1e9, 1e9, 1e9))
    mx = Vector((-1e9, -1e9, -1e9))
    for o in export_col.objects:
        if o.type == "MESH":
            omn, omx = _world_bbox(o)
            mn.x = min(mn.x, omn.x); mn.y = min(mn.y, omn.y); mn.z = min(mn.z, omn.z)
            mx.x = max(mx.x, omx.x); mx.y = max(mx.y, omx.y); mx.z = max(mx.z, omx.z)

    stage_path = stage_dir / f"{tag}.blend"
    bpy.data.libraries.write(str(stage_path), {export_col}, fake_user=False)
    print(
        f"  [STAGE OK] {tag:<15} | {baked_count:3d} meshes (skip hid:{skipped_hidden}, sub:{skipped_subfloor}) "
        f"| Final X=[{mn.x:6.1f},{mx.x:6.1f}] Y=[{mn.y:5.1f},{mx.y:5.1f}] Z=[{mn.z:4.1f},{mx.z:4.1f}]"
    )
    return stage_path


# ---------------------------------------------------------------------------
# Fase 2: Ensamblaje en el maestro Starfactory_Produccion_Video.blend
# ---------------------------------------------------------------------------

def _delete_collection_and_contents(col_name: str) -> None:
    col = bpy.data.collections.get(col_name)
    if col is None:
        return
    for obj in list(col.all_objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for child in list(col.children):
        bpy.data.collections.remove(child)
    bpy.data.collections.remove(col)


def _get_or_create_subcollection(name: str, parent: bpy.types.Collection) -> bpy.types.Collection:
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        parent.children.link(col)
    elif col.name not in parent.children:
        parent.children.link(col)
    return col


def _create_station_cameras(scene: bpy.types.Scene) -> None:
    cam_parent = bpy.data.collections.get("SF_Camaras")
    if cam_parent is None:
        cam_parent = scene.collection
    sub = bpy.data.collections.get("SF_Camaras_14_Estaciones")
    if sub is not None:
        for o in list(sub.all_objects):
            bpy.data.objects.remove(o, do_unlink=True)
    else:
        sub = bpy.data.collections.new("SF_Camaras_14_Estaciones")
        cam_parent.children.link(sub)

    cam_defs = [
        # Panorámicas de los 3 corredores
        ("Cam_Master_CorredorNorte_ST01_ST06", (102.0, 4.0, 8.0), (15.0, 15.0, 3.0), 22.0),
        ("Cam_Master_CorredorCentro_Bay3_ST07_ST12", (134.0, -5.5, 8.2), (35.0, -14.0, 3.5), 22.0),
        ("Cam_Master_CorredorCentro_12Secciones", (18.0, -5.0, 8.5), (-65.0, -14.0, 4.5), 22.0),
        ("Cam_Master_CorredorSur_NaveOjivas", (92.0, -29.0, 12.5), (-15.0, -35.0, 8.5), 22.0),
        # Cámaras individuales por estación nueva / actualizada
        ("Cam_ST02_Rolado_Anillos_V16", (52.0, 2.5, 5.2), (35.5, 13.5, 1.8), 26.0),
        ("Cam_ST03_Barril4X_Elevador_V16", (18.0, 2.0, 6.8), (2.5, 12.5, 4.0), 26.0),
        ("Cam_ST04_Prensa_Domos_V16", (-12.0, 1.5, 5.8), (-31.0, 13.0, 3.2), 26.0),
        ("Cam_ST05_TPS_Crunchwrap_V16", (-54.0, 4.0, 4.8), (-68.0, 15.5, 3.2), 28.0),
        ("Cam_ST07_Soldadura_Orbital_Domo_V16", (109.0, -22.5, 5.2), (120.0, -14.0, 1.8), 28.0),
        ("Cam_ST08_Union_Domo_Barril_V16", (82.0, -22.5, 6.8), (96.0, -14.0, 4.0), 26.0),
        ("Cam_ST09_Pines_TPS_MCH41_V16", (82.0, -22.0, 4.6), (69.0, -14.0, 3.2), 28.0),
        ("Cam_ST10_Carga_MCH34_V16", (27.0, -22.5, 6.2), (43.0, -14.0, 4.5), 26.0),
        ("Cam_ST11_Convoy_Remolcador_V16", (-68.0, -0.5, 5.0), (-52.0, 5.0, 2.5), 28.0),
        ("Cam_ST12_Revista_12_Secciones_V16", (14.0, -6.0, 7.5), (-45.0, -14.0, 4.5), 24.0),
        ("Cam_ST13_Nave_Ojivas_NC_PL3_V16", (-26.0, -28.0, 11.0), (-47.5, -33.2, 9.5), 24.0),
        ("Cam_ST14_Aletas_Delanteras_V16", (-33.0, -50.5, 11.0), (-50.5, -56.0, 11.2), 22.0),
    ]
    for name, eye, target, lens in cam_defs:
        cdata = bpy.data.cameras.new(name)
        cdata.lens = lens
        cdata.clip_start = 0.2
        cdata.clip_end = 1500.0
        cobj = bpy.data.objects.new(name, cdata)
        cobj.location = Vector(eye)
        cobj.rotation_euler = (Vector(target) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
        sub.objects.link(cobj)


def assemble_master(stage_files: Dict[str, Path]) -> None:
    if not BACKUP_BLEND.is_file():
        BACKUP_BLEND.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(MASTER_BLEND, BACKUP_BLEND)
        print(f"[BACKUP] Creado {BACKUP_BLEND}")

    print(f"\n=== FASE 2: ENSAMBLAJE MAESTRO DESDE {BACKUP_BLEND.name} ===")
    bpy.ops.wm.open_mainfile(filepath=str(BACKUP_BLEND))
    scene = bpy.context.scene
    scene.frame_set(1)

    sf_mach = bpy.data.collections.get("SF_MAQUINARIA_FABRICACION_VIDEO")
    if sf_mach is None:
        raise RuntimeError("No existe colección SF_MAQUINARIA_FABRICACION_VIDEO en el maestro")

    # 1. Eliminar versiones antiguas de ST02, ST03, ST04 y omitir ST06 de Bay 4 (M0.3: reubicada en MB1_Rear_Raptor_Annex)
    for old_col in [
        "ST02_Linea_Rolado_Soldadura_Anillos",
        "ST03_Celda_Robots_Stringers",
        "ST04_Prensa_Hidraulica_Domos",
        "ST06_Integracion_Raptor3",
    ]:
        _delete_collection_and_contents(old_col)
        print(f"  [REPLACE/OMIT] Eliminada colección de Bay 4: {old_col}")

    # 2. Limpiar solo el barril antiguo y mesa dentro de ST05 (preservando robots, carros MCH_18 y MCH_19)
    st05 = bpy.data.collections.get("ST05_Celda_Robotica_TPS")
    if st05 is not None:
        st05_remove_prefixes = (
            "ST05_TPS_Barrel_Ring_",
            "ST05_TPS_HalfApplied",
            "ST05_Turntable_MCH_11",
        )
        to_remove = []
        for o in list(st05.all_objects):
            if any(o.name.startswith(pref) for pref in st05_remove_prefixes):
                to_remove.append(o)
        # Incluir descendientes de los roots marcados
        stack = list(to_remove)
        rem_set = set(to_remove)
        while stack:
            cur = stack.pop()
            for ch in cur.children:
                if ch not in rem_set:
                    rem_set.add(ch)
                    stack.append(ch)
        for o in rem_set:
            bpy.data.objects.remove(o, do_unlink=True)
        print(f"  [UPGRADE] ST05: retirados {len(rem_set)} objetos del barril antiguo para insertar S43-00C Crunchwrap")

    # 3. Anexar cada estación horneada en su subcolección bajo SF_MAQUINARIA_FABRICACION_VIDEO
    for spec in STATION_SPECS:
        tag = spec["tag"]
        target_name = spec["target_col_name"]
        stage_path = stage_files[tag]
        stage_col_name = f"STAGE_{tag}"

        with bpy.data.libraries.load(str(stage_path), link=False) as (data_from, data_to):
            data_to.collections = [stage_col_name]

        loaded_col = bpy.data.collections.get(stage_col_name)
        if loaded_col is None:
            raise RuntimeError(f"No se pudo cargar {stage_col_name} desde {stage_path}")

        target_col = _get_or_create_subcollection(target_name, sf_mach)
        moved = 0
        for obj in list(loaded_col.objects):
            loaded_col.objects.unlink(obj)
            target_col.objects.link(obj)
            moved += 1
        bpy.data.collections.remove(loaded_col)
        print(f"  [LINKED] {target_name:<42} <- {moved:3d} objetos desde {tag}")

    # 3b. Recortar ST01 / ST02 / ST05 a Y_max = 20.50 m (y Z <= 12.0 m si Y > 20.0 m) en espacio MUNDIAL
    def _trim_station_y_max(col_name: str, y_max: float = 20.50, z_cap: float = 12.0) -> None:
        col = bpy.data.collections.get(col_name)
        if col is None:
            return
        bpy.context.view_layer.update()
        col_objs = set(col.all_objects)
        # Agrupar por sub-raíz dentro de la colección para no romper jerarquías ni ejes rotados
        roots = [o for o in col.all_objects if o.parent is None or o.parent not in col_objs]
        trimmed = 0
        for r in roots:
            meshes = [r] if (r.type == "MESH" and not r.hide_render) else []
            stack = list(r.children)
            while stack:
                ch = stack.pop()
                if ch in col_objs and ch.type == "MESH" and not ch.hide_render:
                    meshes.append(ch)
                stack.extend(ch.children)
            if not meshes:
                continue
            max_y = max(_world_bbox(m)[1].y for m in meshes)
            dy_shift = (y_max - max_y) if max_y > y_max else 0.0
            if dy_shift != 0.0:
                mw = r.matrix_world.copy()
                r.matrix_world = Matrix.Translation((0.0, dy_shift, 0.0)) @ mw
                trimmed += 1
        bpy.context.view_layer.update()
        # Clamp ONLY individual vertices with world Y > 20.0 AND world Z > z_cap (never sink whole station root below Z=0!)
        clamped_verts = 0
        for o in col.all_objects:
            if o.type != "MESH" or o.hide_render or not o.data:
                continue
            mw = o.matrix_world
            mwi = mw.inverted()
            dirty = False
            for v in o.data.vertices:
                wv = mw @ v.co
                if wv.y > 20.0 and wv.z > z_cap:
                    wv.z = z_cap
                    v.co = mwi @ wv
                    dirty = True
                    clamped_verts += 1
            if dirty:
                o.data.update()
        print(f"  [TRIM Y_MAX] {col_name:<42} ajustados {trimmed} raíces, {clamped_verts} verts Z<={z_cap} (Y>20, suelo Z>=0)")

    for st_trim in ("ST01_Bobinas_Acero_304L", "ST02_Linea_Rolado_Anillos_V16", "ST05_Celda_Robotica_TPS"):
        _trim_station_y_max(st_trim, y_max=20.50, z_cap=12.0)

    # 3c. Buffers oficiales de Bay 5 y Bay 3 (M0.4)
    def _add_buffer_zone(col_name: str, anchor_name: str, x0: float, x1: float, y0: float, y1: float, z_max: float, note: str) -> None:
        bcol = _get_or_create_subcollection(col_name, sf_mach)
        em = bpy.data.objects.new(anchor_name, None)
        em.empty_display_type = "CUBE"
        em.empty_display_size = 1.0
        em.location = (0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.0)
        em["bounds_x"] = [x0, x1]
        em["bounds_y"] = [y0, y1]
        em["z_max_m"] = z_max
        em["note"] = note
        bcol.objects.link(em)

    _add_buffer_zone("ST05_TPS_Wh_Doc", "ST05_TPS_Wh_Doc_Zone", -105.0, -55.0, 58.0, 67.5, 4.50, "Bay 5 North TPS Bakery Dry-Van & Forklift dock")
    _add_buffer_zone("ST03_RingBuf_Doc", "ST03_RingBuf_Doc_Zone", -12.0, 18.0, 24.0, 44.0, 12.0, "Bay 5 Ring Buffer staging")
    _add_buffer_zone("ST04_DomeYard_Doc", "ST04_DomeYard_Doc_Zone", -48.0, -18.0, 24.0, 44.0, 12.0, "Bay 5 Dome Yard staging")
    _add_buffer_zone("ST01_CoilYard_Doc", "ST01_CoilYard_Doc_Zone", 64.0, 96.0, 24.0, 44.0, 12.0, "Bay 5 304L Coil Yard buffer")
    _add_buffer_zone("ST07_Soldadura_Orbital_Domo_V16", "ST07_DomeBuf_2x_Doc", 118.0, 138.0, -24.5, -20.5, 12.0, "Bay 3 2-dome buffer next to ST07 X[126,138] Y[-20.1,-7.7]")

    # 4. Deduplicar materiales (DupMats == 0) y garantizar UVs 100% en maquinaria
    merged, renamed = deduplicate_all_materials()
    print(f"\n  [MATS] Deduplicados: {merged} fusionados, {renamed} renombrados limpios")

    uv_fixed = 0
    mach_meshes = [o for o in sf_mach.all_objects if o.type == "MESH" and not o.hide_render]
    for o in mach_meshes:
        if o.data and _ensure_box_uv(o.data, scale=0.5):
            uv_fixed += 1
    uv_ok = sum(1 for o in mach_meshes if o.data and len(o.data.uv_layers) > 0)
    uv_pct = 100.0 * uv_ok / max(1, len(mach_meshes))
    print(f"  [UVs] SF_MAQUINARIA_FABRICACION_VIDEO: {uv_ok}/{len(mach_meshes)} ({uv_pct:.1f}%, {uv_fixed} proyectadas)")

    # 5. Crear cámaras de inspección de las 14 estaciones
    _create_station_cameras(scene)

    # 6. Purgar huérfanos y verificar DupMats
    for _ in range(3):
        bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

    dup_re = re.compile(r"^.+\.\d{3}$")
    remaining_dups = [m.name for m in bpy.data.materials if dup_re.match(m.name)]
    print(f"  [CHECK] DupMats restantes: {len(remaining_dups)}")
    if remaining_dups:
        print("   Ejemplos:", remaining_dups[:10])

    # 7. Auditoría final de bounding boxes de las 14 estaciones
    print("\n=== RESUMEN ESPACIAL DE LAS 14 ESTACIONES ===")
    bpy.context.view_layer.update()
    for sub in sorted(sf_mach.children, key=lambda c: c.name):
        ms = [o for o in sub.all_objects if o.type == "MESH" and not o.hide_render]
        if not ms:
            continue
        mn = Vector((1e9, 1e9, 1e9))
        mx = Vector((-1e9, -1e9, -1e9))
        for o in ms:
            omn, omx = _world_bbox(o)
            mn.x = min(mn.x, omn.x); mn.y = min(mn.y, omn.y); mn.z = min(mn.z, omn.z)
            mx.x = max(mx.x, omx.x); mx.y = max(mx.y, omx.y); mx.z = max(mx.z, omx.z)
        print(
            f"  {sub.name:<42} | {len(ms):3d} meshes | "
            f"X=[{mn.x:6.1f},{mx.x:6.1f}] Y=[{mn.y:5.1f},{mx.y:5.1f}] Z=[{mn.z:4.1f},{mx.z:4.1f}]"
        )

    # 8. Guardar sin crear .blend1 residual
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(MASTER_BLEND), compress=True)
    size_mb = MASTER_BLEND.stat().st_size / (1024 * 1024)
    print(f"\n[SAVED] {MASTER_BLEND} ({size_mb:.2f} MB)")


def main() -> None:
    print("=" * 96)
    print("CONSOLIDACION STARFACTORY 14 ESTACIONES COMPLETAS (M6A + DIRECTO VUELO 16)")
    print("=" * 96)
    with tempfile.TemporaryDirectory(prefix="sf14_stage_") as tmp:
        stage_dir = Path(tmp)
        stage_files: Dict[str, Path] = {}
        print("\n=== FASE 1: HORNEADO DE POSE HEROICA POR ESTACION ===")
        for spec in STATION_SPECS:
            stage_files[spec["tag"]] = bake_station_to_stage(spec, stage_dir)
        assemble_master(stage_files)
    print("\n=== CONSOLIDACION COMPLETADA ===")


if __name__ == "__main__":
    main()
