#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sync_spmt_cradles_to_campus_blends.py

Sincroniza in-place la colección actualizada `09_SPMT_Horizontal_Cradles` (con el nuevo bastidor
trasero basculante `BOOSTER HORIZONTAL AFT FRAME — PN 02093000-501`) y el ajuste posicional del
puente grúa/adaptador/Booster horizontal (`Y = -31.0 m`, `Z_axis = 9.05 m`, `Attach_Point Z = -12.0 m`)
desde `gigabay.blend` hacia el campus maestro `Starfactory_SpaceX.blend` y todas las escenas
derivadas estáticas (`Anim_01_MegaBay2.blend`, `Anim_02_MegaBay1.blend`, `Anim_04_Starfactory.blend`,
`Starfactory_Produccion_Video.blend`).

Preserva intactos:
  - `gigabay_Root` en `(-190.5, -24.5, 0.0)`
  - Toda la flota Dic 2026 (`SF_Flota_Dic2026`), MegaBays, Starfactory, cielo, iluminación y cámaras.
"""

import math
import os
import bpy
from mathutils import Matrix, Vector

GIGA_SRC = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\gigabay.blend"

TARGET_BLENDS = [
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starfactory\Starfactory_SpaceX.blend",
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\renders\2026-12_flota_y_florida\blends\Anim_01_MegaBay2.blend",
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\renders\2026-12_flota_y_florida\blends\Anim_02_MegaBay1.blend",
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\renders\2026-12_flota_y_florida\blends\Anim_04_Starfactory.blend",
    r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\video_production\Starfactory_Produccion_Video.blend",
]


def remove_collection_tree(col):
    if col is None:
        return
    for sc in list(col.children):
        remove_collection_tree(sc)
    for o in list(col.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(col)


def ensure_adapter_extended_idempotent():
    adapter_root = bpy.data.objects.get("Crane_Spreader_Adapter_Root")
    attach_pt = bpy.data.objects.get("Booster_Trunnion_Attach_Point")
    if not adapter_root or not attach_pt:
        return
    if abs(attach_pt.location.z - (-12.00)) < 0.05:
        return
    dz_extra = -12.00 - attach_pt.location.z
    attach_pt.location = (0.0, 0.0, -12.00)
    for obj in list(adapter_root.children):
        if "Sling_Lower_" in obj.name and obj.type == 'MESH':
            me = obj.data
            for v in me.vertices:
                if v.co.z < -5.2:
                    v.co.z += dz_extra
            me.update()


def sync_single_blend(blend_path):
    assert os.path.exists(blend_path), f"Archivo no encontrado: {blend_path}"
    bpy.ops.wm.open_mainfile(filepath=blend_path)

    giga_root = bpy.data.objects.get("gigabay_Root")
    assert giga_root is not None, f"gigabay_Root no encontrado en {blend_path}"
    sf_gb_col = bpy.data.collections.get("SF_Gigabay") or bpy.context.scene.collection

    # 1) Eliminar la colección antigua 09_SPMT_Horizontal_Cradles
    old_col = bpy.data.collections.get("09_SPMT_Horizontal_Cradles")
    if old_col:
        remove_collection_tree(old_col)

    # Purgar mallas huérfanas de las cunas antiguas
    for me in list(bpy.data.meshes):
        if (
            me.name.startswith("SPMT_HC_")
            or me.name.startswith("Booster_Horizontal_Cradle_")
            or me.name.startswith("Booster_Horizontal_AFT_Frame_")
            or me.name.startswith("AFT_Breakover_")
            or me.name.startswith("Cradle_Label_")
            or me.name.startswith("AFT_Base_Label_")
        ) and me.users == 0:
            bpy.data.meshes.remove(me)

    # 2) Importar la colección actualizada desde gigabay.blend (sin duplicar gigabay_Root)
    before_objs = set(bpy.data.objects)
    with bpy.data.libraries.load(GIGA_SRC, link=False) as (df, dt):
        assert "09_SPMT_Horizontal_Cradles" in df.collections
        dt.collections = ["09_SPMT_Horizontal_Cradles"]

    new_col = dt.collections[0]
    sf_gb_col.children.link(new_col)
    new_objs = set(bpy.data.objects) - before_objs

    # Re-emparentar FWD y AFT al gigabay_Root existente y eliminar cualquier gigabay_Root.001 arrastrado
    spmt_fwd = bpy.data.objects.get("SPMT_Cradle_FWD_Root")
    spmt_aft = bpy.data.objects.get("SPMT_Cradle_AFT_Root")
    stray_roots = [o for o in new_objs if o.name.startswith("gigabay_Root") and o != giga_root]

    for root_u, loc in ((spmt_fwd, (28.0, -20.0, 0.0)), (spmt_aft, (28.0, 32.40, 0.0))):
        assert root_u is not None, f"No se importó correctamente {loc} en {blend_path}"
        root_u.parent = giga_root
        root_u.matrix_parent_inverse = Matrix.Identity(4)
        root_u.location = loc
        root_u.rotation_euler = (0.0, 0.0, 0.0)

    for sr in stray_roots:
        bpy.data.objects.remove(sr, do_unlink=True)

    # Asegurar que AFT_Breakover_Hinge_Pivot esté en pose horizontal (+90°)
    aft_hinge = bpy.data.objects.get("AFT_Breakover_Hinge_Pivot")
    assert aft_hinge is not None, f"AFT_Breakover_Hinge_Pivot ausente en {blend_path}"
    aft_hinge.rotation_euler = (math.pi * 0.5, 0.0, 0.0)

    # 3) Alinear grúa Este y Booster horizontal para asentar exactamente sobre FWD y AFT (Y=-31, Z=9.05)
    ensure_adapter_extended_idempotent()
    bridge_e = bpy.data.objects.get("Crane_Bridge_400t_E")
    trolley_e = bpy.data.objects.get("Crane_Trolley_400t_E")
    hook_e = bpy.data.objects.get("Crane_Hook_400t_E")
    pivot = bpy.data.objects.get("Booster_Bare_Trunnion_Pivot")
    if bridge_e:
        bridge_e.location.y = -31.0
    if trolley_e:
        trolley_e.location.x = 0.0
    if hook_e:
        hook_e.location.z = (9.05 + 14.38) - 98.61  # -75.18
    if pivot:
        pivot.location = (0.0, 0.0, 0.0)
        pivot.rotation_euler = (math.pi * 0.5, 0.0, 0.0)

    bpy.context.view_layer.update()

    # Verificación exacta del acople Booster <-> AFT_Breakover_Hinge_Pivot en mundo
    if pivot:
        booster_base_w = pivot.matrix_world @ Vector((0.0, 0.0, -63.30))
        aft_clamp_w = aft_hinge.matrix_world @ Vector((0.0, 4.90, 0.35))
        err = (booster_base_w - aft_clamp_w).length
        assert err < 0.002, f"AftBaseErr demasiado alto en {blend_path}: {err:.6f} m"
        print(f"[SYNC OK] {os.path.basename(blend_path):36s} | gigabay_Root={tuple(round(v,1) for v in giga_root.location)} | AftBaseErr={err:.6f} m")

    bpy.ops.wm.save_mainfile()


def main():
    for path in TARGET_BLENDS:
        sync_single_blend(path)
    print(f"\n[DONE] Synchronized {len(TARGET_BLENDS)} campus/derived .blend files cleanly.")


if __name__ == "__main__":
    main()
