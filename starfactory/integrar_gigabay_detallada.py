#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
integrar_gigabay_detallada.py

Reemplaza la antigua Gigabay exterior (SF_Gigabay) en `Starfactory_SpaceX.blend`
por la Gigabay detallada 1:1 de `Soporte/SimuladorStarship/Blender/starbase/gigabay.blend`
con todo su interior completo (24 celdas rectangulares abiertas, puertas telescópicas
articuladas, 2 puentes grúa de 400 t con cables dinámicos, Ship V3 vertical en WorkCell_CE1,
Booster V3 desnudo horizontal colgado del adaptador/eslingas verdes en la grúa Este y los
2 SPMTs con cunas horizontales FWD/AFT).

Mantiene escala real 1:1 (115 x 95 x 116 m) desplazando limpiamente el Parking Garage
(-32 m en X) y Mega Bay 1 (+18 m en Y) para cero colisiones, actualizando la explanada SW
y el delantal de acceso hacia Highway 4.
"""

import math
import os
import shutil
import bpy
import bmesh
from mathutils import Vector, Matrix

SF_BLEND = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starfactory\Starfactory_SpaceX.blend"
SF_BACKUP = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starfactory\Starfactory_SpaceX_backup_antes_gigabay_v2.blend"
GIGA_BLEND = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\gigabay.blend"
OUT_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starfactory\capturas_gigabay_integrada"

# Posición final de gigabay_Root en el campus Starfactory (escala 1:1):
# - Fachada Sur alineada exactamente con Starfactory y Parking en Y = -72.0 m => Y_center = -72.0 + 47.5 = -24.5 m
# - Fachada Este a 8.0 m del muro SW de Starfactory (X = -125.0 m) => X_east = -133.0 => X_center = -133.0 - 57.5 = -190.5 m
GIGA_LOC = Vector((-190.5, -24.5, 0.0))


def remove_collection_tree(col):
    if col is None:
        return 0
    n = 0
    for sc in list(col.children):
        n += remove_collection_tree(sc)
    for o in list(col.objects):
        bpy.data.objects.remove(o, do_unlink=True)
        n += 1
    bpy.data.collections.remove(col)
    return n


def shift_collection_objects(col_name, dx, dy, dz, name_prefix=None):
    """Desplaza todos los objetos raíz (sin padre dentro del grupo) en (dx, dy, dz)."""
    col = bpy.data.collections.get(col_name)
    if not col:
        return 0
    objs = [o for o in col.all_objects if (name_prefix is None or o.name.startswith(name_prefix))]
    obj_set = set(objs)
    moved = 0
    for o in objs:
        # Evitar mover objetos plantilla ocultos en Z=-1000 o hijos cuyo padre ya se mueve
        if o.parent is not None and o.parent in obj_set:
            continue
        if o.location.z < -500.0:
            continue
        o.location.x += dx
        o.location.y += dy
        o.location.z += dz
        moved += 1
    return moved


def main():
    import argparse
    import sys
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-backup", action="store_true", help="Explicitly restore SF_BACKUP (disabled by default to protect sequential M0 edits).")
    ap.add_argument("--no-backup", action="store_true", help="Skip creating SF_BACKUP.")
    ap.add_argument("--apply-shifts", action="store_true", help="Shift SF_ParkingGarage (-36m X) and SF_MegaBay (+18m Y). Auto-enabled only if restoring from backup or Gigabay not yet integrated.")
    ap.add_argument("--no-render", action="store_true", help="Skip EEVEE verification screenshots.")
    args = ap.parse_args(argv)

    # 0. Guardia segura de backup (NUNCA sobrescribe cambios secuenciales salvo --from-backup explícito)
    if args.from_backup:
        if not os.path.exists(SF_BACKUP):
            raise FileNotFoundError(f"--from-backup requested, but missing: {SF_BACKUP}")
        shutil.copy2(SF_BACKUP, SF_BLEND)
        print(f"[RESTORE] Explicitly restored base from -> {SF_BACKUP}")
    elif not args.no_backup and not os.path.exists(SF_BACKUP):
        shutil.copy2(SF_BLEND, SF_BACKUP)
        print(f"[BACKUP] Created initial backup -> {SF_BACKUP}")
    else:
        print(f"[KEEP] Operating in-place on live -> {SF_BLEND}")

    bpy.ops.wm.open_mainfile(filepath=SF_BLEND)
    sf_root_col = bpy.data.collections.get("STARFACTORY") or bpy.context.scene.collection
    already_integrated = bpy.data.objects.get("gigabay_Root") is not None
    do_shifts = args.from_backup or args.apply_shifts or (not already_integrated)

    # 1. Eliminar antigua SF_Gigabay (y cualquier integración previa)
    old_gb = bpy.data.collections.get("SF_Gigabay")
    if old_gb:
        n_rm = remove_collection_tree(old_gb)
        print(f"[CLEAN] Removed old SF_Gigabay ({n_rm} objects).")
    old_root = bpy.data.objects.get("gigabay_Root")
    if old_root:
        bpy.data.objects.remove(old_root, do_unlink=True)

    # Limpiar mallas huérfanas de la antigua Gigabay
    for me in list(bpy.data.meshes):
        if me.users == 0:
            bpy.data.meshes.remove(me)

    # 2. Desplazar Parking Garage y Mega Bays solo cuando corresponda (evita dobles desplazamientos en vivo!)
    if do_shifts:
        n_pg = shift_collection_objects("SF_ParkingGarage", -36.0, 0.0, 0.0)
        print(f"[LAYOUT] Shifted SF_ParkingGarage -36 m in X ({n_pg} objects) -> clear 18 m avenue to Gigabay West wall.")

        n_mb = shift_collection_objects("SF_MegaBay", 0.0, 18.0, 0.0)
        print(f"[LAYOUT] Shifted BOTH Mega Bay 1 & Mega Bay 2 (+18 m in Y, {n_mb} objects) -> preserves exact L-courtyard & clear doors.")
    else:
        print("[LAYOUT] Skipped SF_ParkingGarage/SF_MegaBay shifts (already integrated in live .blend).")

    # Ampliar SF_Explanada_SW hacia el Oeste para cubrir bajo Gigabay y Parking desplazado (X: -365..-125)
    exp_sw = bpy.data.objects.get("SF_Explanada_SW")
    if exp_sw and exp_sw.type == 'MESH':
        for v in exp_sw.data.vertices:
            if v.co.x < -200.0:
                v.co.x = -365.0
        exp_sw.data.update()
        print("[LAYOUT] Extended SF_Explanada_SW West edge to X = -365 m.")

    # Recortar SF_Cesped_Highway para no invadir el nuevo delantal frente a la Gigabay (X: -255..-125)
    cesp = bpy.data.objects.get("SF_Cesped_Highway")
    if cesp and cesp.type == 'MESH':
        for v in cesp.data.vertices:
            if v.co.x < -125.0:
                v.co.x = -125.0
        cesp.data.update()
        print("[LAYOUT] Trimmed SF_Cesped_Highway West edge to X = -125 m (clean concrete apron in front of Gigabay).")

    # 3. Crear nueva colección SF_Gigabay e importar todas las colecciones de gigabay.blend (excepto cámaras exteriores redundantes)
    gb_col = bpy.data.collections.new("SF_Gigabay")
    sf_root_col.children.link(gb_col)

    import_colls = [
        "01_Exterior_Envelope",
        "02_Interior_Shell_And_Glazing",
        "03_Primary_Steel_Structure",
        "04_Work_Cells_24x",
        "05_Overhead_Cranes_400t",
        "06_Cores_Stairs_And_Lighting",
        "08_Vehicles_Staging",
        "09_SPMT_Horizontal_Cradles",
        "10_Booster_Horizontal_Lift",
        "11_Gigabay_Mission_Control_Center",
    ]

    with bpy.data.libraries.load(GIGA_BLEND, link=False) as (data_from, data_to):
        data_to.collections = [c for c in import_colls if c in data_from.collections]
        # También traer gigabay_Root y las luces interiores principales del corredor Este
        wanted_objs = ["gigabay_Root"] + [
            o for o in data_from.objects
            if o.startswith("Light_HighBay_28_") or o.startswith("Light_MidBay_28_") or o.startswith("Light_Cyan_")
        ]
        data_to.objects = [o for o in wanted_objs if o in data_from.objects]

    for c in data_to.collections:
        if c is not None:
            gb_col.children.link(c)

    giga_root = bpy.data.objects.get("gigabay_Root")
    if giga_root is None:
        raise RuntimeError("gigabay_Root not found after appending from gigabay.blend!")
    if giga_root.name not in gb_col.objects:
        gb_col.objects.link(giga_root)

    # Emparentar luces interiores importadas a gigabay_Root (sin sombra en rellenos para evitar Shadow buffer full!)
    light_col = bpy.data.collections.new("GB_Interior_Lighting")
    gb_col.children.link(light_col)
    for o in data_to.objects:
        if o is not None and o.type == 'LIGHT':
            if o.name not in light_col.objects:
                light_col.objects.link(o)
            o.parent = giga_root
            if o.name.startswith("Light_HighBay_28_"):
                o.data.use_shadow = False  # En escena Starfactory completa ya hay luces globales con sombra
                o.data.energy = 18000.0
            else:
                o.data.use_shadow = False
                o.data.energy *= 0.65

    # Posicionar gigabay_Root exactamente en el campus Starfactory (escala 1:1, rot_z = 0°)
    giga_root.location = GIGA_LOC
    giga_root.rotation_euler = (0.0, 0.0, 0.0)
    giga_root.scale = (1.0, 1.0, 1.0)

    # Eliminar animaciones residuales de vista explosionada en la Ship (manteniendo frame 1 ensamblado!)
    bpy.context.scene.frame_set(1)
    ship_col = bpy.data.collections.get("01_SHIP_V3_MODULAR")
    if ship_col:
        n_act = 0
        for o in ship_col.all_objects:
            if o.animation_data and o.animation_data.action:
                o.animation_data.action = None
                n_act += 1
        print(f"[SHIP] Cleared {n_act} residual exploded-view actions (Ship locked assembled at frame 1).")

    # 4. Crear delantal frontal de hormigón entre la Gigabay (Y=-72) y la Highway 4 (Y=-88) con guías amarillas
    #    alineadas exactamente a las dos puertas telescópicas (X = -218.5 y X = -162.5)!
    m_losa = bpy.data.materials.get("SF_Explanada") or bpy.data.materials.get("GB_Losa_Hormigon")
    m_yel = bpy.data.materials.get("SF_Linea_Amarilla") or bpy.data.materials.get("safety_yellow")
    bm = bmesh.new()
    # Delantal X in [-258, -125], Y in [-88, -72], Z in [-0.34, -0.01]
    def _box(bm_, x0, x1, y0, y1, z0, z1, mi):
        m = Matrix.Translation(((x0+x1)*0.5, (y0+y1)*0.5, (z0+z1)*0.5)) @ Matrix.Diagonal((x1-x0, y1-y0, z1-z0, 1.0))
        r = bmesh.ops.create_cube(bm_, size=1.0, matrix=m)
        vs = set(r["verts"])
        for f in bm_.faces:
            if all(v in vs for v in f.verts):
                f.material_index = mi

    _box(bm, -258.0, -125.0, -88.0, -72.0, -0.34, -0.01, 0)
    for door_cx in (GIGA_LOC.x - 28.0, GIGA_LOC.x + 28.0):
        _box(bm, door_cx - 9.0, door_cx - 8.75, -88.0, -72.0, -0.01, 0.005, 1)
        _box(bm, door_cx + 8.75, door_cx + 9.0, -88.0, -72.0, -0.01, 0.005, 1)
        _box(bm, door_cx - 0.12, door_cx + 0.12, -86.0, -74.0, -0.01, 0.005, 1)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me_apron = bpy.data.meshes.new("GB_Delantal_Highway4")
    bm.to_mesh(me_apron)
    bm.free()
    if m_losa: me_apron.materials.append(m_losa)
    if m_yel: me_apron.materials.append(m_yel)
    ob_apron = bpy.data.objects.new("GB_Delantal_Highway4", me_apron)
    gb_col.objects.link(ob_apron)

    # 5. Verificar drivers/posiciones mundiales después del traslado al campus
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    hook_e = bpy.data.objects["Crane_Hook_400t_E"].evaluated_get(deps)
    cables_e = bpy.data.objects["Crane_Cables_400t_E"].evaluated_get(deps)
    pivot = bpy.data.objects["Booster_Bare_Trunnion_Pivot"].evaluated_get(deps)
    ship = bpy.data.objects["Ship_V3_Root"].evaluated_get(deps)
    door_e = bpy.data.objects["Gigabay_Door_E"].evaluated_get(deps)
    cab_err = abs((cables_e.matrix_world.translation.z - cables_e.scale.z) - (hook_e.matrix_world.translation.z + 1.45))

    print(f"[VERIFY] gigabay_Root world: {tuple(round(v,2) for v in giga_root.matrix_world.translation)}")
    print(f"[VERIFY] Door_E open Z: {door_e.matrix_world.translation.z:.2f} m | Cables_E err: {cab_err:.4f} m")
    print(f"[VERIFY] Booster Pivot world: {tuple(round(v,2) for v in pivot.matrix_world.translation)}")
    print(f"[VERIFY] Ship CE1 world: {tuple(round(v,2) for v in ship.matrix_world.translation)}")

    # Comprobar bounding boxes de los 4 edificios principales del campus
    for cname, pref in (("SF_ParkingGarage", None), ("SF_Gigabay", None), ("SF_Exterior", None), ("SF_MegaBay", "MB1_"), ("SF_MegaBay", "MB_")):
        c = bpy.data.collections.get(cname)
        if not c: continue
        mn = Vector((1e9, 1e9, 1e9)); mx = Vector((-1e9, -1e9, -1e9))
        for o in c.all_objects:
            if o.type != 'MESH' or o.location.z < -500 or o.name.endswith("_SRC") or o.name.startswith("GB_Delantal"):
                continue
            if pref and not o.name.startswith(pref):
                continue
            oe = o.evaluated_get(deps)
            for b in oe.bound_box:
                w = oe.matrix_world @ Vector(b)
                mn.x = min(mn.x, w.x); mn.y = min(mn.y, w.y); mn.z = min(mn.z, w.z)
                mx.x = max(mx.x, w.x); mx.y = max(mx.y, w.y); mx.z = max(mx.z, w.z)
        tag = f"{cname}({pref})" if pref else cname
        print(f"  [BBOX] {tag:22s} X:[{mn.x:6.1f}, {mx.x:6.1f}] Y:[{mn.y:6.1f}, {mx.y:6.1f}] Z:[{mn.z:5.1f}, {mx.z:5.1f}]")

    # 6. Guardar Starfactory_SpaceX.blend actualizado (save_version=0 -> 0 .blend1)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=SF_BLEND)
    print(f"[SAVED] Updated -> {SF_BLEND}")

    if args.no_render:
        print("[DONE] Skipped screenshots (--no-render).")
        return

    # 7. Renderizar 4 capturas de verificación (EEVEE 1280x720)
    os.makedirs(OUT_DIR, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 16

    # Evitar Shadow buffer full en toda la escena combinada (sombras solo en el Sol principal)
    for o in bpy.data.objects:
        if o.type == 'LIGHT' and o.data:
            if o.data.type != 'SUN':
                o.data.use_shadow = False

    cam_col = bpy.data.collections.get("SF_Camaras") or bpy.context.scene.collection

    def snap(name, loc, tgt, lens=24.0):
        old = bpy.data.objects.get(name)
        if old:
            bpy.data.objects.remove(old, do_unlink=True)
        cd = bpy.data.cameras.new(name)
        cd.lens = lens
        cd.clip_start = 0.3
        cd.clip_end = 4000.0
        co = bpy.data.objects.new(name, cd)
        co.location = Vector(loc)
        co.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        cam_col.objects.link(co)
        scene.camera = co
        out_p = os.path.join(OUT_DIR, f"{name}.png")
        scene.render.filepath = out_p
        bpy.ops.render.render(write_still=True)
        print(f"[SNAP] Saved -> {out_p}")
        return co

    # Captura 1: Aérea 3/4 del complejo completo (Parking + Nueva Gigabay abierta + Megabays + Starfactory + Oficinas)
    snap("01_campus_completo_aerea", (-355.0, -245.0, 132.0), (-115.0, -10.0, 32.0), lens=25.0)
    # Captura 2: Frente de la nueva Gigabay desde Highway 4 junto a Starfactory y Parking (puerta abierta mostrando Booster/Ship)
    snap("02_gigabay_frente_highway4", (-138.0, -172.0, 20.0), (-190.0, -45.0, 40.0), lens=21.0)
    # Captura 3: Umbral puerta Este mirando al interior (SPMTs FWD/AFT + Booster horizontal + adaptador blanco + Ship CE1)
    snap("03_gigabay_interior_booster_ship", (GIGA_LOC.x + 33.0, GIGA_LOC.y - 54.0, 6.5), (GIGA_LOC.x + 24.0, GIGA_LOC.y - 24.0, 15.0), lens=18.0)
    # Captura 4: Vista trasera-lateral mostrando encaje sin colisiones con Mega Bay 1, Mega Bay 2 y Starfactory
    snap("04_campus_trasera_megabays", (-285.0, 148.0, 95.0), (-150.0, 18.0, 35.0), lens=24.0)
    # Captura 5: Comparativa desde SE (oficinas/logo SpaceX) hacia NW (Starfactory + Megabays + Gigabay)
    snap("05_comparativa_angulo_SE_NW", (222.0, -148.0, 34.0), (-35.0, -10.0, 34.0), lens=28.0)
    # Captura 6: Puertas de ambas Megabays (Mega Bay 1 y Mega Bay 2) con su patio de maniobras libre
    snap("06_megabays_puertas", (-42.0, 18.0, 44.0), (-156.0, 82.0, 38.0), lens=24.0)

    # Dejar una buena cámara de revisión activa y volver a guardar las cámaras en el blend
    scene.camera = bpy.data.objects.get("02_gigabay_frente_highway4")
    bpy.ops.wm.save_mainfile()
    print("[DONE] All 4 screenshots rendered and saved!")


if __name__ == "__main__":
    main()
