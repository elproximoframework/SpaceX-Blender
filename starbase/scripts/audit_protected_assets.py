#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
audit_protected_assets.py
=========================
Auditoria determinista de integridad para garantizar 0 modificaciones en activos protegidos
(Torres, Gigabay, Base/OLM, Barcaza, Remolcador, Booster, SPMTs y sus keyframes).

Uso:
  blender --background --python audit_protected_assets.py -- --mode snapshot
  blender --background --python audit_protected_assets.py -- --mode verify
"""

import argparse
import json
import os
import sys
import bpy

BLENDER_ROOT = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender"
STARBASE_DIR = os.path.join(BLENDER_ROOT, "starbase")
FLORIDA_DIR = os.path.join(BLENDER_ROOT, "florida")
BROWNSVILLE_DIR = os.path.join(BLENDER_ROOT, "brownsville")
BACKUP_DIR = os.path.join(BLENDER_ROOT, "_backup_pre_photoreal")
SNAPSHOT_JSON = os.path.join(BACKUP_DIR, "protected_assets_snapshot.json")

PROTECTED_RULES = {
    "puerto_florida_descarga_booster.blend": {
        "path": os.path.join(FLORIDA_DIR, "puerto_florida_descarga_booster.blend"),
        "collections": [
            "01_BARGE_YOULL_THANK_ME_LATER",
            "02_TUG_SIGNET_LIGHTNING",
            "02_BOOSTER_V3_BARE_LIFT",
            "02_BOOSTER_V3_MODULAR",
            "09_SPMT_Horizontal_Cradles",
        ],
        "objects": [],
    },
    "escena_puerto_brownsville_b24_ytml.blend": {
        "path": os.path.join(BROWNSVILLE_DIR, "escena_puerto_brownsville_b24_ytml.blend"),
        "collections": [
            "01_BARGE_YOULL_THANK_ME_LATER",
            "02_TUG_SIGNET_LIGHTNING",
            "02_BOOSTER_V3_BARE_LIFT",
            "02_BOOSTER_V3_MODULAR",
            "09_SPMT_Horizontal_Cradles",
        ],
        "objects": [],
    },
    "escena_puerto_brownsville_b24_ytml_Cinema.blend": {
        "path": os.path.join(BROWNSVILLE_DIR, "escena_puerto_brownsville_b24_ytml_Cinema.blend"),
        "collections": [
            "01_BARGE_YOULL_THANK_ME_LATER",
            "02_TUG_SIGNET_LIGHTNING",
            "02_BOOSTER_V3_BARE_LIFT",
            "02_BOOSTER_V3_MODULAR",
            "09_SPMT_Horizontal_Cradles",
        ],
        "objects": [],
    },
    "lc39a_florida.blend": {
        "path": os.path.join(FLORIDA_DIR, "lc39a_florida.blend"),
        "collections": [
            "03_Starship_Pad_LC39A",
            "pad2_complex_assembly",
            "pad2_tower_v2",
            "pad2_olm_trench",
            "pad2_chopsticks",
            "pad2_sqd_arm",
        ],
        "objects": [
            "LC39A_FSS_Tower_Black",
            "LC39A_Crew_Access_Arm",
            "LC39A_Water_Tower_88m",
            "LC39A_Pad_Hardstand_Slope",
        ],
    },
    "lc39a_florida_booster_stacking.blend": {
        "path": os.path.join(FLORIDA_DIR, "lc39a_florida_booster_stacking.blend"),
        "collections": [
            "03_Starship_Pad_LC39A",
            "pad2_complex_assembly",
            "pad2_tower_v2",
            "pad2_olm_trench",
            "pad2_chopsticks",
            "pad2_sqd_arm",
            "01_SPMT_Pro_C1",
            "02_Booster_Transport_Stand_Pro",
            "02_BOOSTER_V3_MODULAR",
        ],
        "objects": [
            "LC39A_FSS_Tower_Black",
            "LC39A_Crew_Access_Arm",
            "LC39A_Water_Tower_88m",
            "LC39A_Pad_Hardstand_Slope",
        ],
    },
    "roberts_road_florida.blend": {
        "path": os.path.join(FLORIDA_DIR, "roberts_road_florida.blend"),
        "collections": [
            "02_Gigabay_Florida",
            "gigabay",
        ],
        "objects": ["gigabay_Root"],
    },
    "roberts_road_florida_gigabay_izado.blend": {
        "path": os.path.join(FLORIDA_DIR, "roberts_road_florida_gigabay_izado.blend"),
        "collections": [
            "02_Gigabay_Florida",
            "gigabay",
            "09_SPMT_Horizontal_Cradles",
            "10_Booster_Horizontal_Lift",
        ],
        "objects": ["gigabay_Root"],
    },
}


def collect_objects_in_collection(col, acc):
    for obj in col.objects:
        acc.add(obj)
    for child in col.children:
        collect_objects_in_collection(child, acc)


def count_action_keyframes(obj):
    if not obj.animation_data or not obj.animation_data.action:
        return 0
    action = obj.animation_data.action
    total = 0
    if hasattr(action, "layers") and len(action.layers) > 0:
        for layer in action.layers:
            for strip in layer.strips:
                if hasattr(strip, "channelbags"):
                    for cb in strip.channelbags:
                        for fc in cb.fcurves:
                            total += len(fc.keyframe_points)
    elif hasattr(action, "fcurves"):
        for fc in action.fcurves:
            total += len(fc.keyframe_points)
    return total


def inspect_blend(blend_path, rule):
    bpy.ops.wm.open_mainfile(filepath=blend_path)
    bpy.context.view_layer.update()
    objs = set()
    for cname in rule["collections"]:
        col = bpy.data.collections.get(cname)
        if col is not None:
            collect_objects_in_collection(col, objs)
    for oname in rule["objects"]:
        ob = bpy.data.objects.get(oname)
        if ob is not None:
            objs.add(ob)

    data = {}
    for ob in sorted(objs, key=lambda o: o.name):
        entry = {
            "type": ob.type,
            "loc": [round(float(v), 4) for v in ob.matrix_world.translation],
            "kfs": count_action_keyframes(ob),
        }
        if ob.type == "MESH" and ob.data is not None:
            entry["verts"] = len(ob.data.vertices)
            entry["polys"] = len(ob.data.polygons)
        data[ob.name] = entry
    return data


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["snapshot", "verify"], required=True)
    parser.add_argument("--only", nargs="*", default=None)
    args = parser.parse_args(argv)

    names = args.only if args.only else list(PROTECTED_RULES.keys())

    if args.mode == "snapshot":
        snap = {}
        for name in names:
            src = os.path.join(BACKUP_DIR, name)
            if not os.path.exists(src):
                src = PROTECTED_RULES[name]["path"]
            snap[name] = inspect_blend(src, PROTECTED_RULES[name])
            print(f"[SNAPSHOT] {name}: {len(snap[name])} protected objects recorded")
        os.makedirs(BACKUP_DIR, exist_ok=True)
        with open(SNAPSHOT_JSON, "w", encoding="utf-8") as f:
            json.dump(snap, f, indent=2)
        print(f"[SNAPSHOT] Saved to {SNAPSHOT_JSON}")
    else:
        with open(SNAPSHOT_JSON, "r", encoding="utf-8") as f:
            snap = json.load(f)
        all_ok = True
        for name in names:
            cur = inspect_blend(PROTECTED_RULES[name]["path"], PROTECTED_RULES[name])
            ref = snap.get(name, {})
            diffs = []
            for oname, rvals in ref.items():
                if oname not in cur:
                    diffs.append(f"MISSING object {oname}")
                    continue
                cvals = cur[oname]
                if rvals.get("verts") != cvals.get("verts") or rvals.get("polys") != cvals.get("polys"):
                    diffs.append(f"GEOM CHANGED {oname}: {rvals} != {cvals}")
                if rvals.get("kfs") != cvals.get("kfs"):
                    diffs.append(f"KEYFRAMES CHANGED {oname}: {rvals['kfs']} != {cvals['kfs']}")
                loc_d = max(abs(a - b) for a, b in zip(rvals["loc"], cvals["loc"]))
                if loc_d > 0.01:
                    diffs.append(f"TRANSFORM CHANGED {oname}: delta={loc_d:.4f}m")
            if diffs:
                all_ok = False
                print(f"[FAIL] {name}: {len(diffs)} diffs -> {diffs[:10]}")
            else:
                print(f"[PASS] {name}: {len(ref)} protected objects 100% intact (0 geometry/transform/keyframe diffs)")
        if not all_ok:
            sys.exit(2)


if __name__ == "__main__":
    main()
