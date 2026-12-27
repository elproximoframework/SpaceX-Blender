# -*- coding: utf-8 -*-
"""Construye la escena de MASSEY'S TEST SITE en la escena activa de Blender (Masseys_SpaceX.blend).

Uso (Blender CLI):
    blender --background --python build_all.py
    blender --background --python build_all.py -- --save
"""
import os
import sys

MS_DIR = os.path.dirname(os.path.abspath(__file__))

PARTS = (
    "ms_00_entorno.py",
    "ms_01_static_fire.py",
    "ms_03_tank_farm.py",
    "ms_04_can_crusher.py",
    "ms_05_cryo_stands.py",
    "ms_06_obra_ep155.py",
    "ms_02_camaras.py",
)

for part in PARTS:
    print("==>", part)
    exec(open(os.path.join(MS_DIR, part), encoding="utf-8").read(), {"MS_DIR": MS_DIR, "__name__": "ms"})

cli_args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if "--save" in cli_args:
    import bpy
    try:
        bpy.data.orphans_purge(do_recursive=True)
    except Exception:
        pass
    out_blend = os.path.join(MS_DIR, "Masseys_SpaceX.blend")
    bpy.ops.wm.save_as_mainfile(filepath=out_blend)
    print("Guardado:", out_blend)
