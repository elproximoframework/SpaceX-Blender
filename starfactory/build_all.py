# -*- coding: utf-8 -*-
"""Construye la Starfactory completa en la escena activa de Blender.
Uso (desde la consola Python de Blender o via MCP):
    exec(open(r"d:/YoutubeElProximoFrameworkEnElEspacio/Noticias/SpaceX/Soporte/SimuladorStarship/Blender/starfactory/build_all.py", encoding="utf-8").read())
"""
import os
SF_DIR = r"d:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starfactory"
for part in ("sf_01_exterior.py", "sf_02_interior.py", "sf_03_oficinas.py", "sf_04_entorno.py", "sf_05_megabay.py", "sf_06_gigabay.py", "sf_07_parking.py"):
    print("==>", part)
    exec(open(os.path.join(SF_DIR, part), encoding="utf-8").read(), {"SF_DIR": SF_DIR, "__name__": "sf"})
