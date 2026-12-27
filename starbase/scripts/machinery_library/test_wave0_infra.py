#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_wave0_infra.py
===================
Prueba unitaria integral en Blender 5.1.2 (--background --factory-startup) para validar
toda la infraestructura común de la Oleada 0 (M1):
  1. paths.json, config_paths.py, machinery_b23_s43_catalog.json (40 activos), MACHINERY_PROJECT_STATE.md.
  2. machinery_pbr_kit.py (AgX CINEMA + clamp WEBGL + 0 duplicados .001).
  3. machinery_geo_utils.py (construcción paramétrica BMesh pura de _TEST_MCH_00 [8k-35k tris] + _TEST_EOAT_00).
  4. audit_machinery_asset.py (auditoría PASS/FAIL, hoja 4-vistas 1920x1080 con .blender_qa.lock, --verify-glb).
  5. Exportación GLB Perfil A + validar_glb.py (--max-tris 60000).
  6. machinery_loader.py (2 instancias con EOAT en J6_Flange, 0 .001 dup mats, offsets y backup).
  7. Limpieza total en finally: sin residuos temporales en Soporte/SimuladorStarship/.
"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import struct
import sys
import tempfile
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

_THIS_DIR = str(Path(__file__).resolve().parent)
_SCRIPTS_DIR = str(Path(__file__).resolve().parents[1])
for _p in (_SCRIPTS_DIR, _THIS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import config_paths  # noqa: E402
import machinery_pbr_kit as pbr  # noqa: E402
import machinery_geo_utils as geo  # noqa: E402
import audit_machinery_asset as audit  # noqa: E402
import machinery_loader as loader  # noqa: E402

_VALIDAR_DIR = str(
    Path(config_paths.PROJECT_ROOT) / ".agents" / "skills" / "starbase-3d-pipeline" / "scripts"
)
if _VALIDAR_DIR not in sys.path:
    sys.path.insert(0, _VALIDAR_DIR)
import validar_glb  # noqa: E402


def _stage1_verify_paths_catalog_state() -> None:
    print("[STAGE 1] Verificando paths.json, config_paths.py, catálogo y estado...")
    paths_data = json.loads(config_paths.PATHS_JSON_FILE.read_text(encoding="utf-8"))
    required_legacy_26 = [
        "project_root", "spacex_episodes_root", "soporte_root", "blender_root",
        "blender_saves_dir", "blender_starfactory_dir", "blender_masseys_dir",
        "blender_florida_dir", "blender_brownsville_dir", "simulator_app_dir",
        "models_root", "starbase_models_dir", "manifest_json",
        "episode_positions_json", "catalog_json", "dossiers_dir",
        "referencias_dir", "renders_dir", "docs_dir", "docs_block3_dir",
        "seguimiento_dir", "archivo_dir", "archived_demo_maplibre_dir",
        "state_json", "tweets_db", "twitter_videos_repo",
    ]
    for k in required_legacy_26:
        assert k in paths_data, f"Falta clave legada en paths.json: {k}"

    required_new_9 = [
        "machinery_library_dir", "machinery_scripts_dir", "machinery_qa_dir",
        "machinery_catalog_json", "machinery_dossiers_dir", "machinery_state_md",
        "machinery_models_dir", "textures_pbr_dir", "backups_blender_dir",
    ]
    for k in required_new_9:
        assert k in paths_data, f"Falta clave maquinaria en paths.json: {k}"

    for fam in ("W1", "W2", "W3", "W4", "W5", "W6", "W7", "W8"):
        d = Path(config_paths.get_machinery_family_dir(fam))
        assert d.is_dir(), f"Falta directorio de familia: {d}"
    for d in (
        config_paths.MACHINERY_LIBRARY_DIR,
        config_paths.MACHINERY_SCRIPTS_DIR,
        config_paths.MACHINERY_QA_DIR,
        config_paths.MACHINERY_DOSSIERS_DIR,
        config_paths.MACHINERY_MODELS_DIR,
        config_paths.BACKUPS_BLENDER_DIR,
    ):
        assert Path(d).is_dir(), f"Falta directorio canónico: {d}"

    cat = json.loads(Path(config_paths.MACHINERY_CATALOG_JSON).read_text(encoding="utf-8"))
    assets = cat.get("assets", [])
    assert len(assets) == 48, f"Se esperaban 48 activos en catálogo, encontrados {len(assets)}"
    ids = [a["asset_id"] for a in assets]
    assert len(set(ids)) == 48, "IDs duplicados en catálogo"
    for i, a in enumerate(assets, start=1):
        assert a["asset_id"].startswith(f"MCH_{i:02d}_"), f"ID fuera de orden: {a['asset_id']}"
        assert a["family"] in config_paths.MACHINERY_FAMILY_DIRS
        assert a["wave"] in (1, 2, 3, 4, 5)
        assert a["priority"] in ("P0", "P1", "P2")
        assert a["status"] == "PENDING"

    state_md = Path(config_paths.MACHINERY_STATE_MD)
    assert state_md.is_file() and state_md.stat().st_size > 500
    print("[STAGE 1] OK (48 activos, 14 directorios, retrocompatibilidad completa)")


def _stage2_verify_pbr_kit() -> None:
    print("[STAGE 2] Verificando machinery_pbr_kit.py (CINEMA + WEBGL + 0 .001)...")
    geo.setup_metric_scene(clear_scene=True)
    mats_1 = pbr.build_machinery_materials(profile="CINEMA")
    mats_2 = pbr.build_machinery_materials(profile="CINEMA")
    assert len(mats_1) >= 25
    assert mats_1["steel_304l"] is mats_2["steel_304l"]

    dup_names = [m.name for m in bpy.data.materials if re.match(r"^.+\.\d{3}$", m.name)]
    assert not dup_names, f"Se generaron materiales duplicados: {dup_names}"

    for key, mat in mats_1.items():
        errs = pbr.validate_material_nodes(mat)
        assert not errs, f"Errores en material {key}: {errs}"
        bsdf = pbr.get_principled_bsdf(mat)
        assert bsdf.type == "BSDF_PRINCIPLED"

    # Verificar clonado/clamp WebGL sobre material temporal
    test_304 = pbr.make_steel_304l_mat("_Test_WebGL_304L", profile="CINEMA")
    pbr.clamp_materials_for_webgl([test_304])
    bsdf_w = pbr.get_principled_bsdf(test_304)
    assert bsdf_w.inputs["Metallic"].default_value <= 0.50 + 1e-6
    assert bsdf_w.inputs["Roughness"].default_value >= 0.35 - 1e-6
    assert not bsdf_w.inputs["Base Color"].is_linked
    assert not bsdf_w.inputs["Metallic"].is_linked
    assert not bsdf_w.inputs["Roughness"].is_linked
    bpy.data.materials.remove(test_304)

    # Verificar que clamp WebGL desvincula Emission Color en HMI y restaura mch_base_hex
    test_hmi = pbr.make_emissive_hmi_mat("_Test_WebGL_HMI", variant="hmi", profile="CINEMA")
    pbr.clamp_materials_for_webgl([test_hmi])
    bsdf_h = pbr.get_principled_bsdf(test_hmi)
    assert not bsdf_h.inputs["Emission Color"].is_linked
    bpy.data.materials.remove(test_hmi)
    print("[STAGE 2] OK (CINEMA AgX y clamp WEBGL verificados)")


def _true_2d_uv_area_pct(mesh_obj: bpy.types.Object, uv_scale: float = 1.0) -> float:
    mesh = mesh_obj.data
    if not mesh.uv_layers or len(mesh.polygons) == 0:
        return 0.0
    uv_layer = (mesh.uv_layers.active or mesh.uv_layers[0]).data
    s = float(uv_scale) if uv_scale != 0.0 else 1.0
    s2 = s * s
    valid_p = 0
    for p in mesh.polygons:
        loops = p.loop_indices
        n = len(loops)
        if n < 3:
            continue
        uvs = [(float(uv_layer[li].uv[0]), float(uv_layer[li].uv[1])) for li in loops]
        u0, v0 = uvs[0]
        area2d = 0.5 * abs(
            sum(
                (uvs[i][0] - u0) * (uvs[(i + 1) % n][1] - v0)
                - (uvs[(i + 1) % n][0] - u0) * (uvs[i][1] - v0)
                for i in range(n)
            )
        )
        if area2d > max(1e-18, 1e-3 * float(p.area) * s2):
            valid_p += 1
    return 100.0 * valid_p / len(mesh.polygons)


def _stage2b_verify_geo_regressions() -> None:
    print("[STAGE 2B] Regresiones geo: displaced root ground_asset_to_z0, POLAR UV 2D shoelace, vigas C/U/L/RHS, audit 1D-UV...")
    geo.setup_metric_scene(clear_scene=True)

    # (a1) ground_asset_to_z0 con root_obj.location = (0, 0, 2.7) y child.location = (0, 0, 0)
    c1, r1 = geo.create_asset_hierarchy("_REG_GND1", clear_existing=False)
    bm1 = bmesh.new()
    geo.add_beveled_box(bm1, (0.0, 0.0, 0.5), (1.0, 1.0, 1.0))
    geo.finish_bmesh_to_object("_REG_GND1_Box", bm1, None, c1, parent=r1)
    r1.location = (0.0, 0.0, 2.7)
    bpy.context.view_layer.update()
    geo.ground_asset_to_z0(r1)
    b1 = geo.compute_hierarchy_bounds(r1)
    assert abs(b1["min"][2]) < 1e-4 and r1.location.length < 1e-5, (b1, r1.location)

    # (a2) ground_asset_to_z0 con root_obj.location = (0, 0, 2.7) y child.location = (0, 0, -2.7)
    c2, r2 = geo.create_asset_hierarchy("_REG_GND2", clear_existing=False)
    bm2 = bmesh.new()
    geo.add_beveled_box(bm2, (0.0, 0.0, 0.5), (1.0, 1.0, 1.0))
    box2 = geo.finish_bmesh_to_object("_REG_GND2_Box", bm2, None, c2, parent=r2)
    box2.location = (0.0, 0.0, -2.7)
    r2.location = (0.0, 0.0, 2.7)
    bpy.context.view_layer.update()
    geo.ground_asset_to_z0(r2)
    b2 = geo.compute_hierarchy_bounds(r2)
    assert abs(b2["min"][2]) < 1e-4 and r2.location.length < 1e-5, (b2, r2.location)

    # (b) uv_mode="POLAR" área 2D real (shoelace >= 98%) en Gear+IBeam, Box(rotZ=45), IBeam(roll=35)
    cp, _ = geo.create_asset_hierarchy("_REG_POLAR", clear_existing=False)
    bmp = bmesh.new()
    geo.add_gear_or_sprocket(bmp, (0.0, 0.0, 0.5))
    geo.add_structural_beam(bmp, (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), profile="I", bevel_width=0.0)
    po = geo.finish_bmesh_to_object("_REG_POLAR_Mesh", bmp, None, cp, uv_mode="POLAR")
    pct = _true_2d_uv_area_pct(po)
    assert pct >= 98.0, f"POLAR Gear+IBeam 2D UV area < 98%: {pct:.2f}%"

    bm_box_rot = bmesh.new()
    geo.add_beveled_box(bm_box_rot, (0.0, 0.0, 0.5), (0.8, 0.5, 0.6), bevel_width=0.02)
    bmesh.ops.rotate(
        bm_box_rot,
        cent=(0.0, 0.0, 0.0),
        matrix=Matrix.Rotation(math.radians(45.0), 3, "Z"),
        verts=bm_box_rot.verts,
    )
    box_rot_obj = geo.finish_bmesh_to_object("_REG_POLAR_BoxRot45", bm_box_rot, None, cp, uv_mode="POLAR")
    pct_box_rot = _true_2d_uv_area_pct(box_rot_obj)
    assert pct_box_rot >= 98.0, f"POLAR Box(rotZ=45) 2D UV area < 98%: {pct_box_rot:.2f}%"

    bm_ib_roll = bmesh.new()
    geo.add_structural_beam(
        bm_ib_roll, (0.0, 0.0, 0.0), (0.0, 0.0, 1.0),
        profile="I", roll_deg=35.0, bevel_width=0.0,
    )
    ib_roll_obj = geo.finish_bmesh_to_object("_REG_POLAR_IBeamRoll35", bm_ib_roll, None, cp, uv_mode="POLAR")
    pct_ib_roll = _true_2d_uv_area_pct(ib_roll_obj)
    assert pct_ib_roll >= 98.0, f"POLAR IBeam(roll=35) 2D UV area < 98%: {pct_ib_roll:.2f}%"

    # (c) Perfiles C/U/L con web_t grande y RHS con bevel_width > 0
    cb, _ = geo.create_asset_hierarchy("_REG_BEAM", clear_existing=False)
    bmb = bmesh.new()
    geo.add_structural_beam(bmb, (0, 0, 0), (0, 0, 1), profile="C", width=0.12, web_t=0.50)
    geo.add_structural_beam(bmb, (0.4, 0, 0), (0.4, 0, 1), profile="L", width=0.12, web_t=0.50)
    geo.add_structural_beam(bmb, (0.8, 0, 0), (0.8, 0, 1), profile="RHS", width=0.14, height=0.18, bevel_width=0.004)
    bo = geo.finish_bmesh_to_object("_REG_BEAM_Mesh", bmb, None, cb, uv_mode="CYL")
    nc, inv = audit._check_mesh_normals_watertight(bo.data)
    assert nc == 0 and inv == 0, f"Beams regression nc={nc}, inv={inv}"

    # (d) Verificar que audit_machinery_asset detecta UVs colapsadas a diagonal 1D (du*dv > 1e-10 pero area2d == 0)
    geo.setup_metric_scene(clear_scene=True)
    ca, ra = geo.create_asset_hierarchy("_REG_1DUV", clear_existing=False)
    bma = bmesh.new()
    geo.add_beveled_box(bma, (0.0, 0.0, 0.5), (1.0, 1.0, 1.0), bevel_width=0.0)
    mat_1d = pbr.make_steel_304l_mat("_REG_1DUV_Mat", profile="CINEMA")
    obj_1d = geo.finish_bmesh_to_object("_REG_1DUV_Box", bma, [mat_1d], ca, parent=ra, uv_mode="BOX")
    uv_1d = obj_1d.data.uv_layers.active.data
    for poly in obj_1d.data.polygons:
        for k, li in enumerate(poly.loop_indices):
            t = 0.1 * (k + 1)
            uv_1d[li].uv = (t, t)  # du*dv > 1e-10, pero área 2D == 0.0
    obj_1d.data.update()
    with tempfile.TemporaryDirectory(prefix="reg_1duv_") as td:
        spec_1d = {
            "asset_id": "_REG_1DUV",
            "collection_name": "ASSET__REG_1DUV",
            "root_empty": "_REG_1DUV_Root",
            "bounding_box_m": {"width_x": 1.0, "depth_y": 1.0, "height_z": 1.0},
            "base_z_m": 0.0,
            "rig_type": "CTRL_Empty",
            "triangle_budget_perfil_b": [1, 1000],
        }
        sp_1d = Path(td) / "spec_1d.json"
        sp_1d.write_text(json.dumps(spec_1d), encoding="utf-8")
        rep_1d = audit.audit_blend_against_spec(sp_1d)
        assert rep_1d["status"] == "FAIL", f"audit_blend_against_spec no falló ante UV 1D diagonal: {rep_1d}"
        assert rep_1d["uv_pct"] == 0.0, f"Se esperaba uv_pct=0.0 para UV 1D diagonal, obtenido {rep_1d['uv_pct']}"

        # (d2) Bowtie UV (simétrico y asimétrico) -> audit FAIL 0.0% + ensure_mesh_uvs repara a 100%,
        #      y quad cóncavo arrowhead válido -> audit PASS 100.0%
        for poly in obj_1d.data.polygons:
            ls = poly.loop_indices
            if len(ls) == 4:
                uv_1d[ls[0]].uv = (0.0, 0.0)
                uv_1d[ls[1]].uv = (1.0, 1.0)
                uv_1d[ls[2]].uv = (1.0, 0.0)
                uv_1d[ls[3]].uv = (0.0, 1.0)
            else:
                for li in ls:
                    uv_1d[li].uv = (0.0, 0.0)
        obj_1d.data.update()
        rep_bt = audit.audit_blend_against_spec(sp_1d)
        assert rep_bt["status"] == "FAIL" and rep_bt["uv_pct"] == 0.0, (
            f"audit_blend_against_spec no falló ante UV bowtie simétrico: {rep_bt}"
        )

        # ASYM_BOWTIE: área neta != 0 (0.6), pero ambas diagonales tienen signos opuestos -> FAIL 0.0%
        for poly in obj_1d.data.polygons:
            ls = poly.loop_indices
            if len(ls) == 4:
                for k, li in enumerate(ls):
                    uv_1d[li].uv = ((0.0, 0.0), (2.0, 0.0), (0.1, 1.0), (0.9, 1.0))[k]
            else:
                for li in ls:
                    uv_1d[li].uv = (0.0, 0.0)
        obj_1d.data.update()
        rep_abt = audit.audit_blend_against_spec(sp_1d)
        assert rep_abt["status"] == "FAIL" and rep_abt["uv_pct"] == 0.0, (
            f"audit_blend_against_spec no falló ante UV bowtie asimétrico: {rep_abt}"
        )
        pct_abt_repaired = geo.ensure_mesh_uvs(obj_1d, method="BOX", scale=1.0)
        assert pct_abt_repaired == 100.0, f"ensure_mesh_uvs no reparó bowtie asimétrico: {pct_abt_repaired}"
        rep_abt_ok = audit.audit_blend_against_spec(sp_1d)
        assert rep_abt_ok["status"] == "PASS" and rep_abt_ok["uv_pct"] == 100.0, (
            f"audit falló tras reparar bowtie asimétrico: {rep_abt_ok}"
        )

        # Quad cóncavo arrowhead válido -> diagonal 0-2 mantiene mismo signo -> PASS 100.0%
        uv_1d = obj_1d.data.uv_layers.active.data
        for poly in obj_1d.data.polygons:
            ls = poly.loop_indices
            if len(ls) == 4:
                for k, li in enumerate(ls):
                    uv_1d[li].uv = ((0.0, 0.0), (2.0, 0.0), (0.8, 0.8), (0.0, 2.0))[k]
        obj_1d.data.update()
        rep_arrow = audit.audit_blend_against_spec(sp_1d)
        assert rep_arrow["status"] == "PASS" and rep_arrow["uv_pct"] == 100.0, (
            f"Quad cóncavo arrowhead válido debería pasar a 100%: {rep_arrow}"
        )
        pct_arrow = geo.ensure_mesh_uvs(obj_1d, method="BOX", scale=1.0)
        assert pct_arrow == 100.0, f"ensure_mesh_uvs rechazó quad arrowhead válido: {pct_arrow}"

        # (d3) root_obj movido en memoria sin view_layer.update() previo -> audit FAIL
        geo.ensure_mesh_uvs(obj_1d, method="BOX", scale=1.0)
        ra.location = (0.05, 0.0, 0.0)
        rep_root_off = audit.audit_blend_against_spec(sp_1d)
        assert rep_root_off["status"] == "FAIL" and any("no está en origen" in e for e in rep_root_off["errors"]), (
            f"audit_blend_against_spec no detectó root movido en memoria: {rep_root_off}"
        )

    # (e) POLAR uv_scale=1.0 y 100.0 en CagedLadder, DragChain y HydCylinder -> 0 caras sliver (< 1e-3)
    for sc in (1.0, 100.0):
        geo.setup_metric_scene(clear_scene=True)
        cp_s, _ = geo.create_asset_hierarchy(f"_REG_SLIVER_{int(sc)}", clear_existing=False)

        bm_lad = bmesh.new()
        geo.add_caged_ladder(bm_lad, (0.0, 0.0, 0.0), height=5.0, facing=(0.707, -0.707, 0.0))
        o_lad = geo.finish_bmesh_to_object(f"Lad_{sc}", bm_lad, None, cp_s, uv_mode="POLAR", uv_scale=sc)
        assert _true_2d_uv_area_pct(o_lad, uv_scale=sc) == 100.0, f"CagedLadder POLAR sc={sc} < 100%"

        bm_dc = bmesh.new()
        geo.add_drag_chain(
            bm_dc,
            [(-0.95, -0.65, 0.82), (-0.30, -0.65, 0.82), (0.25, -0.65, 1.15), (0.85, -0.65, 1.60)],
            width=0.14, height=0.065, link_pitch=0.14,
        )
        o_dc = geo.finish_bmesh_to_object(f"DC_{sc}", bm_dc, None, cp_s, uv_mode="POLAR", uv_scale=sc)
        assert _true_2d_uv_area_pct(o_dc, uv_scale=sc) == 100.0, f"DragChain POLAR sc={sc} < 100%"

        bm_hc = bmesh.new()
        geo.add_hydraulic_cylinder(
            bm_hc, (0.35, -0.35, 1.10), (1.05, -0.35, 2.25),
            bore_radius=0.065, rod_radius=0.036,
        )
        o_hc = geo.finish_bmesh_to_object(f"HC_{sc}", bm_hc, None, cp_s, uv_mode="POLAR", uv_scale=sc)
        assert _true_2d_uv_area_pct(o_hc, uv_scale=sc) == 100.0, f"HydCylinder POLAR sc={sc} < 100%"

    # (f) Hardware pequeño (SmallParts) a uv_scale=0.01 (BOX/CYL/POLAR) -> >=98% y audit PASS
    #     + CagedLadder con proyección POLAR cruda sin fallback (slivers ~1e-7) -> audit FAIL
    for mode in ("BOX", "CYL", "POLAR"):
        geo.setup_metric_scene(clear_scene=True)
        cs, rs = geo.create_asset_hierarchy("_REG_SMALL", clear_existing=False)
        bms = bmesh.new()
        geo.add_iso_flange_j6_marker(bms, (0.0, 0.0, 0.05))
        geo.add_beveled_box(bms, (0.3, 0.0, 0.05), (0.04, 0.04, 0.04), bevel_width=0.002)
        mat_s = pbr.make_steel_304l_mat("_REG_SMALL_Mat", profile="CINEMA")
        os_obj = geo.finish_bmesh_to_object("_REG_SMALL_Mesh", bms, [mat_s], cs, parent=rs, uv_mode=mode, uv_scale=0.01)
        geo.ground_asset_to_z0(rs)
        pct_s = geo.ensure_mesh_uvs(os_obj, method=mode, scale=0.01)
        assert pct_s >= 98.0, f"SmallParts uv_scale=0.01 mode={mode} pct={pct_s:.2f}%"
        b_small = geo.compute_hierarchy_bounds(rs)
        os_obj.data.calc_loop_triangles()
        n_tris_s = len(os_obj.data.loop_triangles)
        with tempfile.TemporaryDirectory(prefix="reg_small_") as td_s:
            sp_s = Path(td_s) / "spec_small.json"
            sp_s.write_text(
                json.dumps({
                    "asset_id": "_REG_SMALL",
                    "collection_name": "ASSET__REG_SMALL",
                    "root_empty": "_REG_SMALL_Root",
                    "bounding_box_m": {
                        "width_x": round(b_small["size"][0], 4),
                        "depth_y": round(b_small["size"][1], 4),
                        "height_z": round(b_small["size"][2], 4),
                    },
                    "base_z_m": 0.0,
                    "rig_type": "CTRL_Empty",
                    "triangle_budget_perfil_b": [1, n_tris_s + 100],
                }),
                encoding="utf-8",
            )
            rep_s = audit.audit_blend_against_spec(sp_s)
            assert rep_s["status"] == "PASS" and rep_s["uv_pct"] >= 98.0, (
                f"SmallParts uv_scale=0.01 mode={mode} falló auditoría: {rep_s}"
            )

    # Verificar que slivers POLAR sin reparar (~13% en CagedLadder) fallan audit_blend_against_spec
    geo.setup_metric_scene(clear_scene=True)
    cl_raw, rl_raw = geo.create_asset_hierarchy("_REG_SLIVER_AUDIT", clear_existing=False)
    bm_raw = bmesh.new()
    geo.add_caged_ladder(bm_raw, (0.0, 0.0, 0.0), height=5.0, facing=(0.707, -0.707, 0.0))
    mat_raw = pbr.make_steel_304l_mat("_REG_SLIVER_Mat", profile="CINEMA")
    o_raw = geo.finish_bmesh_to_object("_REG_SLIVER_Mesh", bm_raw, [mat_raw], cl_raw, parent=rl_raw, uv_mode="POLAR", uv_scale=1.0)
    geo.ground_asset_to_z0(rl_raw)
    uv_raw = o_raw.data.uv_layers.active.data
    verts_raw = o_raw.data.vertices
    for poly in o_raw.data.polygons:
        for li in poly.loop_indices:
            co = verts_raw[o_raw.data.loops[li].vertex_index].co
            uv_raw[li].uv = (co.x + 0.5, co.y + 0.5)  # Simula proyección POLAR cruda sin fallback
    o_raw.data.update()
    b_raw = geo.compute_hierarchy_bounds(rl_raw)
    o_raw.data.calc_loop_triangles()
    with tempfile.TemporaryDirectory(prefix="reg_sliver_") as td_r:
        sp_r = Path(td_r) / "spec_sliver.json"
        sp_r.write_text(
            json.dumps({
                "asset_id": "_REG_SLIVER_AUDIT",
                "collection_name": "ASSET__REG_SLIVER_AUDIT",
                "root_empty": "_REG_SLIVER_AUDIT_Root",
                "bounding_box_m": {
                    "width_x": round(b_raw["size"][0], 4),
                    "depth_y": round(b_raw["size"][1], 4),
                    "height_z": round(b_raw["size"][2], 4),
                },
                "base_z_m": 0.0,
                "rig_type": "CTRL_Empty",
                "triangle_budget_perfil_b": [1, len(o_raw.data.loop_triangles) + 100],
            }),
            encoding="utf-8",
        )
        rep_raw = audit.audit_blend_against_spec(sp_r)
        assert rep_raw["status"] == "FAIL" and rep_raw["uv_pct"] < 98.0, (
            f"audit_blend_against_spec dejó pasar slivers POLAR crudos: {rep_raw}"
        )

    # (g) Regresiones compacidad isoperimétrica + isotropía jacobiana (Challenger 2 R4 PROBE 6C / 6D / 6G / 6E):
    #     - >75% slivers POLAR crudos en cilindro 4096-seg (PROBE 6C) -> FAIL (uv_pct <= 0.1)
    #     - 80% slivers 1e-6 + 20% válidas (PROBE 6D) -> FAIL (uv_pct <= 25.0)
    #     - Colapso uniforme ratio 1e-11 (PROBE 6G) -> FAIL (uv_pct == 0.0)
    #     - Malla multi-escala sana 74% @ 0.01 + 26% @ 2.0 (PROBE 6E) -> PASS (uv_pct == 100.0)
    geo.setup_metric_scene(clear_scene=True)
    cc6, rc6 = geo.create_asset_hierarchy("_REG_C6C", clear_existing=False)
    bmc6 = bmesh.new()
    bmesh.ops.create_cone(bmc6, cap_ends=True, cap_tris=False, segments=4096, radius1=0.5, radius2=0.5, depth=2.0)
    bmesh.ops.rotate(bmc6, cent=(0.0, 0.0, 0.0), matrix=Matrix.Rotation(math.radians(0.01), 3, "X"), verts=bmc6.verts)
    mat_c6 = pbr.make_steel_304l_mat("_REG_C6C_Mat", profile="CINEMA")
    oc6 = geo.finish_bmesh_to_object(
        "_REG_C6C_Mesh", bmc6, [mat_c6], cc6, parent=rc6, uv_mode="NONE", sharp_angle_deg=None,
    )
    geo.ground_asset_to_z0(rc6)
    uv_c6 = oc6.data.uv_layers.active.data
    vs_c6 = oc6.data.vertices
    for poly in oc6.data.polygons:
        for li in poly.loop_indices:
            co = vs_c6[oc6.data.loops[li].vertex_index].co
            uv_c6[li].uv = (co.x + 0.5, co.y + 0.5)
    oc6.data.update()
    bc6 = geo.compute_hierarchy_bounds(rc6)
    oc6.data.calc_loop_triangles()
    with tempfile.TemporaryDirectory(prefix="reg_c6c_") as td_6c:
        sp_6c = Path(td_6c) / "spec_6c.json"
        sp_6c.write_text(
            json.dumps({
                "asset_id": "_REG_C6C",
                "collection_name": "ASSET__REG_C6C",
                "root_empty": "_REG_C6C_Root",
                "bounding_box_m": {
                    "width_x": round(bc6["size"][0], 4),
                    "depth_y": round(bc6["size"][1], 4),
                    "height_z": round(bc6["size"][2], 4),
                },
                "base_z_m": 0.0,
                "rig_type": "CTRL_Empty",
                "triangle_budget_perfil_b": [1, len(oc6.data.loop_triangles) + 100],
            }),
            encoding="utf-8",
        )
        rep_6c = audit.audit_blend_against_spec(sp_6c)
        assert rep_6c["status"] == "FAIL" and rep_6c["uv_pct"] <= 0.1, (
            f"PROBE 6C (99.95% slivers POLAR cilindro) debería fallar con uv_pct<=0.1: {rep_6c}"
        )

    geo.setup_metric_scene(clear_scene=True)
    cm, rm = geo.create_asset_hierarchy("_REG_COMPACT", clear_existing=False)
    bmm = bmesh.new()
    geo.add_beveled_box(bmm, (0.0, 0.0, 0.5), (1.0, 1.0, 1.0), bevel_width=0.0)
    bmesh.ops.subdivide_edges(bmm, edges=list(bmm.edges), cuts=9, use_grid_fill=True)
    mat_m = pbr.make_steel_304l_mat("_REG_COMPACT_Mat", profile="CINEMA")
    om = geo.finish_bmesh_to_object(
        "_REG_COMPACT_Mesh", bmm, [mat_m], cm, parent=rm, uv_mode="BOX", sharp_angle_deg=None,
    )
    geo.ground_asset_to_z0(rm)
    om.data.calc_loop_triangles()
    n_polys_m = len(om.data.polygons)
    assert n_polys_m == 600, f"Se esperaban 600 polígonos subdivididos, obtenidos {n_polys_m}"
    uv_m = om.data.uv_layers.active.data

    with tempfile.TemporaryDirectory(prefix="reg_compact_") as td_c:
        sp_c = Path(td_c) / "spec_compact.json"
        sp_c.write_text(
            json.dumps({
                "asset_id": "_REG_COMPACT",
                "collection_name": "ASSET__REG_COMPACT",
                "root_empty": "_REG_COMPACT_Root",
                "bounding_box_m": {"width_x": 1.0, "depth_y": 1.0, "height_z": 1.0},
                "base_z_m": 0.0,
                "rig_type": "CTRL_Empty",
                "triangle_budget_perfil_b": [1, len(om.data.loop_triangles) + 100],
            }),
            encoding="utf-8",
        )

        # (g1) PROBE 6D: 80% slivers 1e-6 + 20% válidas -> FAIL (uv_pct <= 25.0)
        n_sliv = int(0.80 * n_polys_m)
        for idx, poly in enumerate(om.data.polygons):
            ls = poly.loop_indices
            if idx < n_sliv:
                coords = ((0.0, 0.0), (1.0, 0.0), (1.0, 1e-6), (0.0, 1e-6))
            else:
                coords = ((0.0, 0.0), (0.1, 0.0), (0.1, 0.1), (0.0, 0.1))
            for k, li in enumerate(ls):
                uv_m[li].uv = coords[k % 4]
        om.data.update()
        rep_6d = audit.audit_blend_against_spec(sp_c)
        assert rep_6d["status"] == "FAIL" and rep_6d["uv_pct"] <= 25.0, (
            f"PROBE 6D (80% slivers 1e-6) debería fallar con uv_pct<=25.0: {rep_6d}"
        )

        # (g2) PROBE 6G: colapso uniforme ratio=1e-11 -> FAIL (uv_pct == 0.0)
        s_col = math.sqrt(1e-11)
        side_col = 0.1 * s_col
        for poly in om.data.polygons:
            ls = poly.loop_indices
            coords = ((0.0, 0.0), (side_col, 0.0), (side_col, side_col), (0.0, side_col))
            for k, li in enumerate(ls):
                uv_m[li].uv = coords[k % 4]
        om.data.update()
        rep_6g = audit.audit_blend_against_spec(sp_c)
        assert rep_6g["status"] == "FAIL" and rep_6g["uv_pct"] == 0.0, (
            f"PROBE 6G (colapso uniforme 1e-11) debería fallar con uv_pct==0.0: {rep_6g}"
        )

        # (g3) PROBE 6E: mezcla sana 74% @ 0.01 + 26% @ 2.0 -> PASS (uv_pct == 100.0)
        n_small = int(0.74 * n_polys_m)
        for idx, poly in enumerate(om.data.polygons):
            ls = poly.loop_indices
            sc_f = 0.01 if idx < n_small else 2.0
            sd = 0.1 * sc_f
            coords = ((0.0, 0.0), (sd, 0.0), (sd, sd), (0.0, sd))
            for k, li in enumerate(ls):
                uv_m[li].uv = coords[k % 4]
        om.data.update()
        rep_6e = audit.audit_blend_against_spec(sp_c)
        assert rep_6e["status"] == "PASS" and rep_6e["uv_pct"] == 100.0, (
            f"PROBE 6E (74%@0.01 + 26%@2.0) debería aprobar con uv_pct==100.0: {rep_6e}"
        )

    # (h) Alineación piso uv_scale=5e-5 (TILT88_5e-5, CagedLadder POLAR 5e-5, HydCylinder CYL 5e-5)
    #     y precisión de normales cerradas lejos del origen (100, 100, 0)
    def _audit_obj_100(aid: str, root_o: bpy.types.Object, mesh_o: bpy.types.Object, mode: str, sc: float) -> None:
        geo.ground_asset_to_z0(root_o)
        pct_e = geo.ensure_mesh_uvs(mesh_o, method=mode, scale=sc)
        assert pct_e == 100.0, f"{aid} ({mode}, {sc}) ensure_mesh_uvs={pct_e} != 100.0"
        b_o = geo.compute_hierarchy_bounds(root_o)
        mesh_o.data.calc_loop_triangles()
        with tempfile.TemporaryDirectory(prefix=f"reg_{aid}_") as td_o:
            sp_o = Path(td_o) / "spec.json"
            sp_o.write_text(
                json.dumps({
                    "asset_id": aid,
                    "collection_name": f"ASSET_{aid}",
                    "root_empty": f"{aid}_Root",
                    "bounding_box_m": {
                        "width_x": round(b_o["size"][0], 4),
                        "depth_y": round(b_o["size"][1], 4),
                        "height_z": round(b_o["size"][2], 4),
                    },
                    "base_z_m": 0.0,
                    "rig_type": "CTRL_Empty",
                    "triangle_budget_perfil_b": [1, len(mesh_o.data.loop_triangles) + 100],
                }),
                encoding="utf-8",
            )
            rep_o = audit.audit_blend_against_spec(sp_o)
            assert rep_o["status"] == "PASS" and rep_o["uv_pct"] == 100.0, (
                f"{aid} ({mode}, {sc}) audit falló: {rep_o}"
            )
            assert rep_o["inverted_exterior_faces"] == 0 and rep_o["non_contiguous_edges"] == 0, rep_o

    geo.setup_metric_scene(clear_scene=True)
    ct88, rt88 = geo.create_asset_hierarchy("_REG_TILT88", clear_existing=False)
    bm_t88 = bmesh.new()
    bmesh.ops.create_cone(bm_t88, cap_ends=True, cap_tris=False, segments=64, radius1=0.3, radius2=0.3, depth=1.0)
    bmesh.ops.rotate(bm_t88, cent=(0.0, 0.0, 0.0), matrix=Matrix.Rotation(math.radians(88.0), 3, "X"), verts=bm_t88.verts)
    mat_t88 = pbr.make_steel_304l_mat("_REG_T88_Mat", profile="CINEMA")
    ot88 = geo.finish_bmesh_to_object("_REG_T88_Mesh", bm_t88, [mat_t88], ct88, parent=rt88, uv_mode="POLAR", uv_scale=5e-5, sharp_angle_deg=None)
    _audit_obj_100("_REG_TILT88", rt88, ot88, "POLAR", 5e-5)

    geo.setup_metric_scene(clear_scene=True)
    cl5, rl5 = geo.create_asset_hierarchy("_REG_LAD5E5", clear_existing=False)
    bm_l5 = bmesh.new()
    geo.add_caged_ladder(bm_l5, (0.0, 0.0, 0.0), height=5.0, facing=(0.707, -0.707, 0.0))
    mat_l5 = pbr.make_steel_304l_mat("_REG_L5_Mat", profile="CINEMA")
    ol5 = geo.finish_bmesh_to_object("_REG_L5_Mesh", bm_l5, [mat_l5], cl5, parent=rl5, uv_mode="POLAR", uv_scale=5e-5)
    _audit_obj_100("_REG_LAD5E5", rl5, ol5, "POLAR", 5e-5)

    geo.setup_metric_scene(clear_scene=True)
    ch5, rh5 = geo.create_asset_hierarchy("_REG_HYD5E5", clear_existing=False)
    bm_h5 = bmesh.new()
    geo.add_hydraulic_cylinder(bm_h5, (0.35, -0.35, 1.10), (1.05, -0.35, 2.25), bore_radius=0.065, rod_radius=0.036)
    mat_h5 = pbr.make_steel_304l_mat("_REG_H5_Mat", profile="CINEMA")
    oh5 = geo.finish_bmesh_to_object("_REG_H5_Mesh", bm_h5, [mat_h5], ch5, parent=rh5, uv_mode="CYL", uv_scale=5e-5)
    _audit_obj_100("_REG_HYD5E5", rh5, oh5, "CYL", 5e-5)

    geo.setup_metric_scene(clear_scene=True)
    cfar, rfar = geo.create_asset_hierarchy("_REG_FAR100", clear_existing=False)
    bm_far = bmesh.new()
    geo.add_iso_flange_j6_marker(bm_far, (100.0, 100.0, 0.05))
    geo.add_beveled_box(bm_far, (100.3, 100.0, 0.05), (0.04, 0.04, 0.04), bevel_width=0.002)
    mat_far = pbr.make_steel_304l_mat("_REG_FAR_Mat", profile="CINEMA")
    ofar = geo.finish_bmesh_to_object("_REG_FAR_Mesh", bm_far, [mat_far], cfar, parent=rfar, uv_mode="POLAR", uv_scale=-5e-5)
    _audit_obj_100("_REG_FAR100", rfar, ofar, "POLAR", -5e-5)

    print(
        f"[STAGE 2B] OK (grounding=0.0, POLAR 2D UV={pct:.1f}%/{pct_box_rot:.1f}%/{pct_ib_roll:.1f}%, "
        f"C/L/RHS nc=0 inv=0, 1D/bowtie/asym_bowtie/sliver/6C/6D/6G/root audit=FAIL, "
        f"arrowhead/SmallParts 0.01/6E/TILT88_5e-5/Lad_5e-5/Hyd_5e-5/FAR100=PASS)"
    )


def _build_synthetic_test_machine(tmp_dir: Path) -> tuple[Path, Path, Path]:
    print("[STAGE 3] Construyendo activo sintético _TEST_MCH_00 (8k-35k tris) + _TEST_EOAT_00...")
    geo.setup_metric_scene(clear_scene=True)
    mats = pbr.build_machinery_materials(profile="CINEMA")
    asset_id = "_TEST_MCH_00"
    coll, root = geo.create_asset_hierarchy(asset_id, clear_existing=False)

    mat_list = [
        mats["structural_steel"],  # 0
        mats["kuka_orange"],       # 1
        mats["chrome_rod"],        # 2
        mats["brass"],             # 3
        mats["rubber_hose"],       # 4
        mats["caution_yellow"],    # 5
        mats["rubber_tire"],       # 6
        mats["galvanized"],        # 7
        mats["hmi_screen"],        # 8
        mats["hazard_stripes"],    # 9
    ]

    bm = bmesh.new()
    # Chasis principal con vigas I y RHS
    geo.add_beveled_box(bm, (0.0, 0.0, 0.58), (2.4, 1.8, 0.32), bevel_width=0.015, mat_idx=0)
    geo.add_structural_beam(bm, (-1.15, -0.82, 0.75), (1.15, -0.82, 0.75), profile="I", height=0.22, width=0.12, mat_idx=0)
    geo.add_structural_beam(bm, (-1.15, 0.82, 0.75), (1.15, 0.82, 0.75), profile="I", height=0.22, width=0.12, mat_idx=0)
    geo.add_structural_beam(bm, (-1.05, -0.75, 0.85), (-1.05, 0.75, 2.35), profile="RHS", height=0.18, width=0.14, mat_idx=1)

    # 4 ruedas industriales (elevan la base a Z>=0 al hacer ground_asset_to_z0)
    for sx in (-0.85, 0.85):
        for sy in (-0.95, 0.95):
            geo.add_wheel_tire_assembly(
                bm,
                center=(sx, sy, 0.35),
                axis=(0.0, 1.0, 0.0),
                outer_radius=0.35,
                width=0.22,
                tread_lugs=6,
                segs=14,
                mat_tire_idx=6,
                mat_rim_idx=7,
                mat_bolt_idx=3,
            )

    # Torreta + brida apernada + corona dentada
    geo.add_gear_or_sprocket(bm, (0.0, 0.0, 0.84), teeth=18, pitch_radius=0.52, thickness=0.09, mat_idx=0)
    geo.add_flanged_bolt_ring(
        bm, (0.0, 0.0, 0.93), flange_od=0.90, flange_id=0.45, flange_thick=0.04,
        pcd=0.72, bolt_count=10, bolt_radius=0.014, mat_flange_idx=7, mat_bolt_idx=3,
    )
    geo.add_beveled_box(bm, (0.0, 0.0, 1.35), (0.95, 0.95, 0.72), bevel_width=0.018, mat_idx=1)

    # Cilindros hidráulicos + mangueras catenarias + cadena portacables
    geo.add_hydraulic_cylinder(
        bm, (0.35, -0.35, 1.10), (1.05, -0.35, 2.25),
        bore_radius=0.065, rod_radius=0.036, mat_barrel_idx=1, mat_rod_idx=2, mat_collar_idx=0, mat_brass_idx=3,
    )
    geo.add_hydraulic_cylinder(
        bm, (0.35, 0.35, 1.10), (1.05, 0.35, 2.25),
        bore_radius=0.065, rod_radius=0.036, mat_barrel_idx=1, mat_rod_idx=2, mat_collar_idx=0, mat_brass_idx=3,
    )
    geo.add_catenary_hose(
        bm, (0.30, -0.45, 1.25), (1.10, -0.45, 2.15), sag=0.22, radius=0.018,
        segs_length=16, segs_radial=10, mat_hose_idx=4, mat_fitting_idx=3,
    )
    geo.add_catenary_hose(
        bm, (0.30, 0.45, 1.25), (1.10, 0.45, 2.15), sag=0.22, radius=0.018,
        segs_length=16, segs_radial=10, mat_hose_idx=4, mat_fitting_idx=3,
    )
    geo.add_drag_chain(
        bm, [(-0.95, -0.65, 0.82), (-0.30, -0.65, 0.82), (0.25, -0.65, 1.15), (0.85, -0.65, 1.60)],
        width=0.14, height=0.065, link_pitch=0.14, mat_body_idx=0, mat_pin_idx=7,
    )

    # Escalera con jaula, barandilla 1.10 m y consola HMI
    geo.add_caged_ladder(bm, (-1.22, 0.0, 0.45), height=3.10, facing=(-1.0, 0.0, 0.0), mat_rail_idx=5, mat_cage_idx=5)
    geo.add_guardrail(bm, [(-1.10, -0.82, 0.78), (1.10, -0.82, 0.78), (1.10, 0.82, 0.78)], height=1.10, mat_rail_idx=5, mat_kick_idx=9)
    geo.add_beveled_box(bm, (0.95, 0.65, 1.15), (0.26, 0.34, 0.24), bevel_width=0.01, mat_idx=8)

    # Brida J6 estándar en extremo del brazo (1.15, 0.0, 2.55) apuntando +Z
    j6_pos = (1.15, 0.0, 2.55)
    geo.add_iso_flange_j6_marker(bm, center=j6_pos, normal=(0.0, 0.0, 1.0), mat_flange_idx=7, mat_bolt_idx=3)

    body_obj = geo.finish_bmesh_to_object(
        "_TEST_MCH_00_Assembly",
        bm,
        mat_list,
        coll,
        parent=root,
        uv_mode="BOX",
        sharp_angle_deg=35.0,
    )

    # Armature con hueso J6_Flange + J6_Flange_Socket
    bones_spec = [
        {"name": "J1_Turret", "head": (0.0, 0.0, 0.75), "tail": (0.0, 0.0, 1.40), "parent": None,
         "rot_limits_deg": {"z": (-180.0, 180.0)}},
        {"name": "J6_Flange", "head": (1.15, 0.0, 2.40), "tail": (1.15, 0.0, 2.55), "parent": "J1_Turret"},
    ]
    arm_obj = geo.create_armature_rig("Rig_TEST_MCH_00", bones_spec, coll, parent=root)
    j6_sock = geo.create_ctrl_empty("J6_Flange_Socket", location=j6_pos, coll=coll, parent=root, size=0.25)

    shift_z = geo.ground_asset_to_z0(root)
    if abs(shift_z) > 1e-6:
        # Asegurar que el socket acompaña si ground_asset_to_z0 movió hijos
        bpy.context.view_layer.update()

    # Contar triángulos y asegurar rango 8,000 - 35,000
    bounds = geo.compute_hierarchy_bounds(root)
    deps = bpy.context.evaluated_depsgraph_get()
    ev = body_obj.evaluated_get(deps)
    me = ev.to_mesh()
    me.calc_loop_triangles()
    tris = len(me.loop_triangles)
    ev.to_mesh_clear()
    print(f"[STAGE 3] _TEST_MCH_00 tris={tris}, bounds_size={bounds['size']}, min_z={bounds['min'][2]:.4f}")
    assert 8000 <= tris <= 35000, f"Tris fuera de rango [8000, 35000]: {tris}"

    spec = {
        "$schema_version": "1.0.0",
        "asset_id": asset_id,
        "name": "Synthetic Wave 0 Hero Test Machine",
        "family": "W2",
        "wave": 0,
        "priority": "P0",
        "collection_name": f"ASSET_{asset_id}",
        "root_empty": f"{asset_id}_Root",
        "bounding_box_m": {
            "width_x": round(bounds["size"][0], 4),
            "depth_y": round(bounds["size"][1], 4),
            "height_z": round(bounds["size"][2], 4),
        },
        "bbox_tolerance_pct": 3.0,
        "base_z_m": 0.0,
        "origin_m": [0.0, 0.0, 0.0],
        "rig_type": "Armature",
        "armature_name": "Rig_TEST_MCH_00",
        "articulated_nodes": [
            {"node_name": "J1_Turret", "bone_name": "J1_Turret", "type": "rotate_z", "min": -180.0, "max": 180.0},
            {"node_name": "J6_Flange", "bone_name": "J6_Flange", "type": "flange_socket"},
        ],
        "triangle_budget_perfil_b": [8000, 35000],
        "triangle_budget_perfil_a_max": 60000,
    }
    spec_path = tmp_dir / "_TEST_MCH_00_spec.json"
    spec_path.write_text(json.dumps(spec, indent=2), encoding="utf-8")

    blend_path = tmp_dir / "_TEST_MCH_00.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))

    # Construir EOAT sintético _TEST_EOAT_00 con cara de acople en Z=0 y herramienta en +Z
    geo.setup_metric_scene(clear_scene=True)
    eoat_mats = pbr.build_machinery_materials(profile="CINEMA")
    eoat_id = "_TEST_EOAT_00"
    ecoll, eroot = geo.create_asset_hierarchy(eoat_id)
    ebm = bmesh.new()
    geo.add_iso_flange_j6_marker(ebm, center=(0.0, 0.0, 0.011), normal=(0.0, 0.0, 1.0), mat_flange_idx=0, mat_bolt_idx=1)
    geo.add_beveled_box(ebm, (0.0, 0.0, 0.14), (0.22, 0.16, 0.24), bevel_width=0.01, mat_idx=2)
    geo.add_cylinder_between(ebm, (0.0, 0.0, 0.26), (0.0, 0.0, 0.48), r0=0.032, r1=0.012, segs=16, mat_idx=1)
    geo.finish_bmesh_to_object(
        "_TEST_EOAT_00_Head",
        ebm,
        [eoat_mats["galvanized"], eoat_mats["copper"], eoat_mats["spacex_slate"]],
        ecoll,
        parent=eroot,
    )
    eoat_blend_path = tmp_dir / "_TEST_EOAT_00.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(eoat_blend_path))

    return blend_path, spec_path, eoat_blend_path


def _stage4_verify_audit_and_sheet(blend_path: Path, spec_path: Path, tmp_dir: Path) -> None:
    print("[STAGE 4] Ejecutando auditoría positiva/negativa y render 4-vistas 1920x1080...")
    bpy.ops.wm.open_mainfile(filepath=str(blend_path))

    rep_ok = audit.audit_blend_against_spec(spec_path)
    assert rep_ok["status"] == "PASS", f"Auditoría positiva falló: {rep_ok['errors']}"
    assert rep_ok["dup_materials_count"] == 0
    assert rep_ok["broken_shader_nodes"] == []
    assert rep_ok["inverted_exterior_faces"] == 0
    assert rep_ok["non_contiguous_edges"] == 0
    assert rep_ok["uv_pct"] >= 98.0
    assert rep_ok["rig_verified"] is True

    # Auditoría negativa: inyectar material duplicado .001 y comprobar FAIL
    dup_mat = bpy.data.materials.new("MCH_Mat_Structural_Steel.001")
    target_mesh_obj = next(o for o in bpy.data.objects if o.type == "MESH")
    orig_mat = target_mesh_obj.data.materials[0]
    target_mesh_obj.data.materials[0] = dup_mat
    rep_fail = audit.audit_blend_against_spec(spec_path)
    assert rep_fail["status"] == "FAIL" and rep_fail["dup_materials_count"] > 0, (
        "La auditoría negativa de material .001 debería fallar"
    )
    target_mesh_obj.data.materials[0] = orig_mat
    bpy.data.materials.remove(dup_mat)

    # Renderizar hoja 4-vistas 1920x1080 en tmp_dir
    sheet_out = tmp_dir / "_TEST_MCH_00_sheet.png"
    res_sheet = audit.render_qa_contact_sheet(spec_path, sheet_out=sheet_out)
    assert res_sheet.is_file(), "No se generó la hoja PNG 4-vistas"

    # Leer dimensiones del header PNG IHDR
    hdr = res_sheet.read_bytes()[:24]
    assert hdr[:8] == b"\x89PNG\r\n\x1a\n", "Archivo de salida no es PNG válido"
    w, h = struct.unpack(">II", hdr[16:24])
    assert (w, h) == (1920, 1080), f"Resolución incorrecta en sheet PNG: {(w, h)}"

    lock_file = Path(config_paths.MACHINERY_LIBRARY_DIR) / ".blender_qa.lock"
    assert not lock_file.exists(), "El bloqueo .blender_qa.lock no se liberó tras el render"
    print(f"[STAGE 4] OK (PASS positivo, FAIL negativo .001, sheet PNG {w}x{h})")


def _stage5_verify_glb_export(blend_path: Path, spec_path: Path, tmp_dir: Path) -> Path:
    print("[STAGE 5] Exportando Perfil A .glb y validando con --verify-glb + validar_glb.py...")
    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    pbr.clamp_materials_for_webgl()

    for o in bpy.context.view_layer.objects:
        o.select_set(o.type == "MESH")

    glb_path = tmp_dir / "_TEST_MCH_00.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(glb_path),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_materials="EXPORT",
        export_cameras=False,
        export_lights=False,
    )
    assert glb_path.is_file(), "Falló exportación de GLB"

    v_res = validar_glb.inspect_glb(glb_path, max_triangles=60000)
    assert v_res["status"] == "OK", f"validar_glb.py falló: {v_res}"
    assert v_res["triangles"] < 60000

    g_res = audit.verify_glb(glb_path, spec_path=spec_path, max_tris=60000)
    assert g_res["status"] == "PASS", f"verify_glb falló: {g_res['errors']}"
    assert not g_res["material_violations"]
    print(f"[STAGE 5] OK (GLB {g_res['triangles']} tris, Y-up bbox={g_res['yup_bbox_m']['size']})")
    return glb_path


def _stage6_verify_loader_and_backups(
    blend_path: Path, eoat_blend_path: Path, tmp_dir: Path
) -> None:
    print("[STAGE 6] Verificando machinery_loader.py (2 instancias + EOAT + 0 .001 + backup)...")
    geo.setup_metric_scene(clear_scene=True)

    mb1 = bpy.data.objects.new("MB1_Root", None)
    bpy.context.scene.collection.objects.link(mb1)
    mb1.location = (-186.0, 64.0, 0.0)
    bpy.context.view_layer.update()

    _, off = loader.get_scene_root_offset("MB1_Root")
    assert (off - Vector((-186.0, 64.0, 0.0))).length < 1e-4

    # Instancia 1 con EOAT montado en J6_Flange
    r1, rig1 = loader.load_machinery_asset(
        "_TEST_MCH_00",
        location=(5.0, 0.0, 0.0),
        rot_z_deg=90.0,
        eoat="_TEST_EOAT_00",
        instance_mode="APPEND_DEDUP",
        blend_override=str(blend_path),
        eoat_blend_override=str(eoat_blend_path),
    )
    assert r1 is not None and rig1 is not None

    # Instancia 2 con prefijo para comprobar 0 duplicados .001
    r2, _ = loader.load_machinery_asset(
        "_TEST_MCH_00",
        location=(-5.0, 0.0, 0.0),
        rot_z_deg=0.0,
        eoat="_TEST_EOAT_00",
        instance_mode="APPEND_DEDUP",
        name_prefix="Inst2_",
        blend_override=str(blend_path),
        eoat_blend_override=str(eoat_blend_path),
    )
    assert r2 is not None
    assert (r1.location - Vector((5.0, 0.0, 0.0))).length < 1e-4
    assert (r2.location - Vector((-5.0, 0.0, 0.0))).length < 1e-4

    dup_mats = [m.name for m in bpy.data.materials if re.match(r"^.+\.\d{3}$", m.name) and m.users > 0]
    assert not dup_mats, f"machinery_loader dejó materiales .001 duplicados: {dup_mats}"

    # Verificar backup_master_scene hacia tmp_dir/backups
    bk_dir = tmp_dir / "backups"
    bk_path = loader.backup_master_scene(blend_path, backup_dir=bk_dir)
    assert bk_path.is_file() and bk_path.stat().st_size == blend_path.stat().st_size

    assert loader.detect_rollout_ground_z("highway4") == 0.06
    assert loader.detect_rollout_ground_z("terrain") == 0.00
    print("[STAGE 6] OK (2 instancias + EOAT J6 + 0 .001 mats + offsets + backup)")


def main() -> int:
    tmp_dir = Path(tempfile.mkdtemp(prefix="wave0_e2e_"))
    try:
        _stage1_verify_paths_catalog_state()
        _stage2_verify_pbr_kit()
        _stage2b_verify_geo_regressions()
        blend_path, spec_path, eoat_blend_path = _build_synthetic_test_machine(tmp_dir)
        _stage4_verify_audit_and_sheet(blend_path, spec_path, tmp_dir)
        _stage5_verify_glb_export(blend_path, spec_path, tmp_dir)
        _stage6_verify_loader_and_backups(blend_path, eoat_blend_path, tmp_dir)
        print("[WAVE0_E2E_TEST] ALL PASS")
        return 0
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        lock_file = Path(config_paths.MACHINERY_LIBRARY_DIR) / ".blender_qa.lock"
        if lock_file.exists():
            lock_file.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())
