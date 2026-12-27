#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
corregir_iluminacion_interior_megabays.py

Elimina el artefacto de bandas/cortes blancos en los escudos térmicos de Mega Bay 2 y
en los fuselajes de los Boosters de Mega Bay 1.

Causa raíz detectada:
- Las luces AREA gigantes (18-20 m) colocadas a media altura (`Z = 18..24 m`) y a `Z = 65 m`
  atravesaban físicamente los cohetes, creando un corte horizontal brusco (negro arriba del
  plano emisor y blanco saturado por distancia ~0 justo debajo).

Solución físicamente realista:
- Eliminar las luces flotantes que interceptan los vehículos.
- Colocar únicamente luces de techo por ENCIMA de los vehículos (Z = 71..74.8 m) y rellenos
  suaves exclusivamente en el pasillo central despejado (lejos de todos los cascos), con
  `specular_factor` controlado (0.18-0.25) para iluminar la arquitectura sin pintar manchas
  blancas artificiales sobre las losetas negras TPS ni sobre el acero inoxidable 304L.
- Revisar también las luces `Light_MidBay_*` de la Gigabay para evitar el mismo artefacto.
"""

import math
import os
import bpy
from mathutils import Vector, Euler

SF_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starfactory"
SF_BLEND = os.path.join(SF_DIR, "Starfactory_SpaceX.blend")
GAL_DIR = os.path.join(SF_DIR, "capturas_galeria_megabays")
MB1_STANDALONE = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\megabay_1.blend"
MB2_STANDALONE = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\megabay_2.blend"

MB1 = Vector((-186.00, 64.00, 0.00))
MB2 = Vector((-142.00, 107.50, 0.00))


def rebuild_mb1_lights(col_int, mb1_root):
    # Eliminar luces antiguas MB1_Light_Interior_*
    for o in list(bpy.data.objects):
        if o.type == 'LIGHT' and o.name.startswith("MB1_Light_"):
            ld = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            if ld.users == 0:
                bpy.data.lights.remove(ld)

    # Luces limpias:
    # 1) Dos luces de techo altas a Z=74.8 m (ENCIMA de B23/B25 que llegan a 73.44 m!)
    # 2) Dos rellenos verticales/diagonales suaves DESDE EL PASILLO FRONTAL (X=+12.5 m, lejos de los Boosters)
    #    mirando suavemente hacia el interior (-X) con specular_factor bajo -> 0 bandas blancas!
    specs = [
        # (name, loc, rot_deg, energy, size_x, size_y, spec_fac, color)
        ("MB1_Light_Ceiling_Rear",  (-9.0,  0.0, 74.8), (0.0,   0.0, 0.0), 16000.0, 16.0, 30.0, 0.22, (0.95, 0.97, 1.0)),
        ("MB1_Light_Ceiling_Front", ( 6.5,  0.0, 74.8), (0.0,   0.0, 0.0), 14000.0, 14.0, 30.0, 0.22, (0.95, 0.97, 1.0)),
        ("MB1_Light_Corridor_Low",  (12.5,  0.0, 16.0), (0.0,  82.0, 0.0),  5500.0, 12.0, 14.0, 0.14, (0.96, 0.98, 1.0)),
        ("MB1_Light_Corridor_High", (12.5,  0.0, 46.0), (0.0,  82.0, 0.0),  5500.0, 12.0, 14.0, 0.14, (0.96, 0.98, 1.0)),
    ]
    for name, loc, rot_deg, energy, sx, sy, spec, col in specs:
        ld = bpy.data.lights.new(name, 'AREA')
        ld.shape = 'RECTANGLE'
        ld.size = sx
        ld.size_y = sy
        ld.energy = energy
        ld.color = col
        ld.use_shadow = False
        if hasattr(ld, "specular_factor"):
            ld.specular_factor = spec
        lo = bpy.data.objects.new(name, ld)
        col_int.objects.link(lo)
        lo.parent = mb1_root
        lo.location = loc
        lo.rotation_euler = Euler(tuple(math.radians(a) for a in rot_deg), 'XYZ')


def rebuild_mb2_lights(col_int, mb2_root):
    # Eliminar luces antiguas MB2_Light_Bay_* (conservar MB2_Light_Lounge_* intactas!)
    for o in list(bpy.data.objects):
        if o.type == 'LIGHT' and o.name.startswith("MB2_Light_Bay_"):
            ld = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            if ld.users == 0:
                bpy.data.lights.remove(ld)

    # Luces limpias:
    # 1) Dos luces de techo muy altas en Z=71.2 m (15 m POR ENCIMA de todas las Starships!)
    # 2) Dos rellenos suaves en el vano del portón (Y=-14.2 m, fuera de todos los cascos) mirando hacia +Y
    #    con specular_factor bajo (0.12) -> ilumina escudos negros y pasarelas uniformemente SIN cortes blancos!
    specs = [
        ("MB2_Light_Bay_Ceil_S",  (0.0, -5.5, 71.2), (  0.0, 0.0, 0.0), 22000.0, 28.0, 14.0, 0.20, (0.96, 0.98, 1.0)),
        ("MB2_Light_Bay_Ceil_N",  (0.0,  8.5, 71.2), (  0.0, 0.0, 0.0), 22000.0, 28.0, 14.0, 0.20, (0.96, 0.98, 1.0)),
        ("MB2_Light_Bay_Door_Lo", (0.0, -14.0, 15.0), ( 84.0, 0.0, 0.0),  5200.0, 12.0, 14.0, 0.10, (0.97, 0.98, 1.0)),
        ("MB2_Light_Bay_Door_Hi", (0.0, -14.0, 42.0), ( 84.0, 0.0, 0.0),  5200.0, 12.0, 14.0, 0.10, (0.97, 0.98, 1.0)),
    ]
    for name, loc, rot_deg, energy, sx, sy, spec, col in specs:
        ld = bpy.data.lights.new(name, 'AREA')
        ld.shape = 'RECTANGLE'
        ld.size = sx
        ld.size_y = sy
        ld.energy = energy
        ld.color = col
        ld.use_shadow = False
        if hasattr(ld, "specular_factor"):
            ld.specular_factor = spec
        lo = bpy.data.objects.new(name, ld)
        col_int.objects.link(lo)
        lo.parent = mb2_root
        lo.location = loc
        lo.rotation_euler = Euler(tuple(math.radians(a) for a in rot_deg), 'XYZ')


def soften_gigabay_mid_lights():
    """Reduce specular_factor en luces interiores de Gigabay para evitar manchas blancas en S40/B24."""
    for o in bpy.data.objects:
        if o.type == 'LIGHT' and o.name.startswith("Light_MidBay_"):
            if hasattr(o.data, "specular_factor"):
                o.data.specular_factor = 0.15


def render_shots():
    os.makedirs(GAL_DIR, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 32

    cam_d = bpy.data.cameras.new("_FixLightCam")
    cam_d.clip_start = 0.2
    cam_d.clip_end = 5000.0
    cam_o = bpy.data.objects.new("_FixLightCam", cam_d)
    scene.collection.objects.link(cam_o)
    prev = scene.camera
    scene.camera = cam_o

    shots = [
        ("mb1_01_suelo_cartel_spacex_y_boosters.png",
         MB1 + Vector((14.2, -3.2, 3.2)), MB1 + Vector((-8.5, 1.5, 15.5)), 16.0),
        ("mb1_02_contrapicado_b23_raptors_y_b25.png",
         MB1 + Vector((4.8, -12.8, 2.2)), MB1 + Vector((-9.4, -6.5, 13.5)), 18.0),
        ("mb1_03_altura_gruas_y_gridfins.png",
         MB1 + Vector((11.5, 13.5, 58.0)), MB1 + Vector((-9.0, -5.0, 56.0)), 17.0),
        ("mb2_01_pasillo_suelo_plataformas_circulares.png",
         MB2 + Vector((1.5, -14.8, 3.2)), MB2 + Vector((-1.0, 8.5, 13.5)), 16.0),
        ("mb2_02_altura_media_flota_4_ships.png",
         MB2 + Vector((11.0, -10.5, 25.0)), MB2 + Vector((-5.5, 6.5, 27.0)), 18.0),
    ]
    for fname, loc, tgt, lens in shots:
        cam_d.lens = lens
        cam_o.location = loc
        cam_o.rotation_euler = (tgt - loc).to_track_quat('-Z', 'Y').to_euler()
        out_path = os.path.join(GAL_DIR, fname)
        scene.render.filepath = out_path
        bpy.context.view_layer.update()
        bpy.ops.render.render(write_still=True)
        print(f"  [RENDER OK] {out_path}")

    scene.camera = prev
    bpy.data.objects.remove(cam_o, do_unlink=True)
    bpy.data.cameras.remove(cam_d)


def main():
    print("=" * 78)
    print("CORRIGIENDO ILUMINACIÓN INTERIOR DE MEGA BAY 1 Y MEGA BAY 2")
    print("=" * 78)

    bpy.ops.wm.open_mainfile(filepath=SF_BLEND)
    bpy.context.scene.frame_set(1)

    rebuild_mb1_lights(bpy.data.collections["MB1_Interior"], bpy.data.objects["MB1_Root"])
    rebuild_mb2_lights(bpy.data.collections["MB2_Interior"], bpy.data.objects["MB2_Root"])
    soften_gigabay_mid_lights()

    bpy.ops.wm.save_as_mainfile(filepath=SF_BLEND)
    print(f"[SAVED] {SF_BLEND}")

    render_shots()

    # Sincronizar standalone megabay_1.blend y megabay_2.blend
    if os.path.isfile(MB1_STANDALONE):
        bpy.ops.wm.open_mainfile(filepath=MB1_STANDALONE)
        rebuild_mb1_lights(bpy.data.collections["MB1_Interior"], bpy.data.objects["MB1_Root"])
        bpy.ops.wm.save_as_mainfile(filepath=MB1_STANDALONE)
        print(f"[STANDALONE OK] {MB1_STANDALONE}")

    if os.path.isfile(MB2_STANDALONE):
        bpy.ops.wm.open_mainfile(filepath=MB2_STANDALONE)
        rebuild_mb2_lights(bpy.data.collections["MB2_Interior"], bpy.data.objects["MB2_Root"])
        bpy.ops.wm.save_as_mainfile(filepath=MB2_STANDALONE)
        print(f"[STANDALONE OK] {MB2_STANDALONE}")

    print("ILUMINACIÓN INTERIOR CORREGIDA CON ÉXITO.")


if __name__ == "__main__":
    main()
