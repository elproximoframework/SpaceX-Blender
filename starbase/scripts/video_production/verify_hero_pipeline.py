# -*- coding: utf-8 -*-
"""
Script de Verificación Integral (Solo Lectura) de TODAS las Fases (1 a 6) del Pipeline Block 3 Hero.
Verifica automáticamente PASS/FAIL:
  - Dimensiones exactas (Booster 72.3 m, Ship 52.1 m, Full Stack 124.4 m)
  - Cobertura UV >= 98% en vehículos y sets de vídeo (SF_MAQUINARIA_FABRICACION_VIDEO, MB1_Interior, MB2_Interior)
  - Cero materiales duplicados .001 en escenas Hero y M6A (req_zero_dup=True -> DupMats:0)
  - Motor CYCLES + AgX en Ship y Full Stack (req_cycles_agx=True)
  - Presencia de Armatures de vuelo/grúa/Mechazilla (incluyendo Rig_SuperHeavy_V3 + Rig_Starship_V3 en Full Stack)
"""
import os
import re
import sys

sys.dont_write_bytecode = True

from pathlib import Path
import bpy
from mathutils import Vector

_SCRIPTS_DIR = str(Path(__file__).resolve().parents[1])
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)
import config_paths as cp

STARBASE = os.environ.get("MOCK_STARBASE_DIR") or cp.STARBASE_DIR
VID = os.path.join(STARBASE, "video_production")

CHECKS = [
    ("Booster Block 3 Hero",      os.path.join(STARBASE, "superheavy_v3_modular.blend"),          72.0,  72.5,  ("Rig_SuperHeavy_V3",),                    False, False),
    ("Ship Block 3 Hero",         os.path.join(STARBASE, "ship_v3_modular.blend"),                52.0,  52.2,  ("Rig_Starship_V3",),                      True,  True),
    ("Full Stack Block 3 Hero",   os.path.join(STARBASE, "starship_full_stack_v3_modular.blend"), 124.3, 124.6, ("Rig_SuperHeavy_V3", "Rig_Starship_V3"), True,  True),
    ("Starfactory 6 Estaciones",  os.path.join(VID, "Starfactory_Produccion_Video.blend"),        None,  None,  (),                                        True,  False),
    ("MegaBay 1 Hero",            os.path.join(STARBASE, "megabay_1.blend"),                     None,  None,  (),                                        True,  False),
    ("MegaBay 2 Hero",            os.path.join(STARBASE, "megabay_2.blend"),                     None,  None,  (),                                        True,  False),
    ("Rollout GSE + Liebherr",    os.path.join(VID, "starbase_rollout_gse_video.blend"),          None,  None,  ("Rig_Liebherr_LR11350",),                 True,  False),
    ("Pad 2 Hero + Full Stack",   os.path.join(VID, "pad2_hero_video.blend"),                     None,  None,  ("Rig_Pad2_Mechazilla",),                  False, False),
    ("Earth & Orbit Docking",     os.path.join(VID, "starship_orbit_reentry_video.blend"),        None,  None,  (),                                        False, False),
    ("VFX Library Cycles AgX",    os.path.join(VID, "starship_vfx_library_v3.blend"),             None,  None,  (),                                        False, False),
]

if os.environ.get("MOCK_STARBASE_DIR") and not os.path.isfile(os.path.join(STARBASE, "ship_v3_modular.blend")):
    _M6A_FILENAMES = {
        "Starfactory_Produccion_Video.blend",
        "megabay_1.blend",
        "megabay_2.blend",
        "starbase_rollout_gse_video.blend",
    }
    CHECKS = [row for row in CHECKS if os.path.basename(row[1]) in _M6A_FILENAMES]

_SCOPED_UV_COLS = {
    "Starfactory": "SF_MAQUINARIA_FABRICACION_VIDEO",
    "MegaBay 1": "MB1_Interior",
    "MegaBay 2": "MB2_Interior",
}

all_ok = True
print("=" * 102)
print("VERIFICACION INTEGRAL PIPELINE STARSHIP & SUPER HEAVY BLOCK 3 HERO (FASES 1 A 6)")
print("=" * 102)
for label, path, h_min, h_max, req_rigs, req_zero_dup, req_cycles_agx in CHECKS:
    if not os.path.isfile(path):
        print(f"[FAIL] {label}: NO EXISTE {path}")
        all_ok = False
        continue
    bpy.ops.wm.open_mainfile(filepath=path)
    scene = bpy.context.scene
    scene.frame_set(1)
    bpy.context.view_layer.update()
    size_mb = os.path.getsize(path) / (1024 * 1024)
    hidden_lib = bpy.data.collections.get("00_ASSET_LIBRARY")
    hidden_objs = set(hidden_lib.all_objects) if hidden_lib else set()
    vis = [o for o in scene.objects if o.type == 'MESH' and not o.hide_render and o not in hidden_objs]
    uv_ok = sum(1 for o in vis if o.data and len(o.data.uv_layers) > 0)
    uv_pct = 100.0 * uv_ok / max(1, len(vis))

    if req_zero_dup:
        dup_mats = [m.name for m in bpy.data.materials if re.match(r"^.+\.\d{3}$", m.name)]
    else:
        dup_mats = [m.name for m in bpy.data.materials if re.match(r"^.+\.\d{3}$", m.name) and m.users > 0]
    dup_ok = (not req_zero_dup) or (len(dup_mats) == 0)

    rig_ok = all(bpy.data.objects.get(r) is not None for r in req_rigs)
    engine_ok = (not req_cycles_agx) or (
        scene.render.engine == 'CYCLES' and scene.view_settings.view_transform == 'AgX'
    )

    h_str = "-"
    h_ok = True
    if h_min is not None:
        zs_min = min((o.matrix_world @ Vector(b)).z for o in vis for b in o.bound_box)
        zs_max = max((o.matrix_world @ Vector(b)).z for o in vis for b in o.bound_box)
        h_val = zs_max - zs_min
        h_str = f"{h_val:.3f}m"
        h_ok = (h_min <= h_val <= h_max)

    for token, col_name in _SCOPED_UV_COLS.items():
        if token in label:
            mc = bpy.data.collections.get(col_name)
            m_new = [o for o in mc.all_objects if o.type == 'MESH' and not o.hide_render] if mc else []
            uv_pct = 100.0 * sum(1 for o in m_new if o.data and len(o.data.uv_layers) > 0) / max(1, len(m_new))
            break

    ok = (uv_pct >= 98.0 and rig_ok and h_ok and dup_ok and engine_ok)
    status = "PASS" if ok else "FAIL"
    if not ok:
        all_ok = False
    dup_label = f"DupMats:{len(dup_mats)}" if req_zero_dup else f"LegacyDups:{len(dup_mats)}"
    print(
        f"[{status}] {label:<26} | {size_mb:6.2f} MB | Meshes:{len(vis):4d} | "
        f"UV:{uv_pct:5.1f}% | H:{h_str:<8} | Rig:{'OK' if rig_ok else 'MISS':<4} | "
        f"Eng:{scene.render.engine[:3]}/{scene.view_settings.view_transform:<3} | {dup_label}"
    )

print("=" * 102)
print("RESULTADO GLOBAL:", "ALL PASS" if all_ok else "FAIL")
print("=" * 102)
if not all_ok:
    sys.exit(1)
sys.exit(0)
