# -*- coding: utf-8 -*-
"""
Paso 1: Prepara escena métrica 1:1 en Blender 5.1.2, importa starship_block3/scene.gltf,
extrae y normaliza los activos maestros reutilizables (Raptor 3 SL, Raptor 3 RVac,
Aft Flaps, Forward Flaps, Cargo Door) a escala exacta 1:1 en Z-up dentro de
00_ASSET_LIBRARY, y elimina las mallas monolíticas pesadas del Booster/casco antiguo.
"""
import math
import bpy
from mathutils import Vector, Matrix

GLTF_PATH = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\web_simulador\models\starship_block3\scene.gltf"
SCALE_TO_M = 124.4 / 25.14  # ~4.9482896 m por unidad glTF (verificado: Ø=9.0m, Ship=52.4m, Booster=72.0m)

# 1. Limpiar escena de forma segura SIN resetear add-ons ni servidor MCP
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
for c in list(bpy.data.collections):
    bpy.data.collections.remove(c)
bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.unit_settings.scale_length = 1.0
scene.render.engine = 'BLENDER_EEVEE'
scene.frame_start = 1
scene.frame_end = 60
scene.frame_set(1)

# 2. Importar starship_block3 en colección temporal
tmp_coll = bpy.data.collections.new("_TMP_IMPORT_BLOCK3")
scene.collection.children.link(tmp_coll)
layer_coll = bpy.context.view_layer.layer_collection.children[tmp_coll.name]
bpy.context.view_layer.active_layer_collection = layer_coll

bpy.ops.import_scene.gltf(filepath=GLTF_PATH)

# Verificar objetos importados bajo Starship Block 3
print("=== Objetos top-level y grupos relevantes importados ===")
targets = {}
for obj in list(tmp_coll.objects):
    nm = obj.name
    for key in ("Starship Block 3", "Raptor 3_7", "Raptor 3 Vaccum_8", "Aft Flaps.002", "Aft Flaps.003", "Foward Flap.002", "Foward Flap.003", "Cargo Door"):
        if nm.startswith(key):
            targets[nm] = obj
            # Compute world bbox of subtree
            pts = []
            def collect_pts(o):
                if o.type == 'MESH' and o.data.vertices:
                    mw = o.matrix_world
                    for c in o.bound_box:
                        pts.append(mw @ Vector(c))
                for ch in o.children:
                    collect_pts(ch)
            collect_pts(obj)
            if pts:
                mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
                mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
                sz = (mx - mn) * SCALE_TO_M
                print(f"  {nm:28s} | ch={len(obj.children):2d} | raw_z=[{mn.z:.3f},{mx.z:.3f}] | scaled_sz=({sz.x:.2f}, {sz.y:.2f}, {sz.z:.2f}) m")
            else:
                print(f"  {nm:28s} | ch={len(obj.children):2d} | no mesh pts")

# Helper: clonar un grupo de mallas en un solo mesh o jerarquía limpia a escala 1:1 en colección destino
def get_or_create_coll(name, parent=None):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        (parent or scene.collection).children.link(c)
    return c

lib_coll = get_or_create_coll("00_ASSET_LIBRARY")

def extract_joined_asset(src_root, new_name, target_height_m=None, target_xy_diam_m=None, pivot_mode="top_center"):
    """Duplica las mallas hijas de src_root, aplica su transformacion mundial * SCALE_TO_M,
    las une en una sola malla limpia multi-material y coloca el origen segun pivot_mode."""
    mesh_objs = []
    def gather(o):
        if o.type == 'MESH' and len(o.data.vertices) > 0:
            mesh_objs.append(o)
        for ch in o.children:
            gather(ch)
    gather(src_root)
    if not mesh_objs:
        print(f"WARNING: No meshes found under {src_root.name}")
        return None

    # Crear copias independientes con matriz mundial horneada a escala 1:1
    clones = []
    S = Matrix.Scale(SCALE_TO_M, 4)
    for mo in mesh_objs:
        me = mo.data.copy()
        me.transform(S @ mo.matrix_world)
        ob = bpy.data.objects.new(f"_tmp_{mo.name}", me)
        lib_coll.objects.link(ob)
        clones.append(ob)

    # Unir todos los clones en un unico objeto multi-material limpio
    bpy.ops.object.select_all(action='DESELECT')
    for ob in clones:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = clones[0]
    if len(clones) > 1:
        bpy.ops.object.join()
    joined = bpy.context.view_layer.objects.active
    joined.name = new_name
    joined.data.name = f"{new_name}_Mesh"

    # Calcular bbox real en metros
    verts = [v.co for v in joined.data.vertices]
    mn = Vector((min(v.x for v in verts), min(v.y for v in verts), min(v.z for v in verts)))
    mx = Vector((max(v.x for v in verts), max(v.y for v in verts), max(v.z for v in verts)))
    ctr = (mn + mx) * 0.5
    sz = mx - mn

    # Centrar segun pivot_mode
    if pivot_mode == "top_center":
        shift = Vector((-ctr.x, -ctr.y, -mx.z))
    elif pivot_mode == "bottom_center":
        shift = Vector((-ctr.x, -ctr.y, -mn.z))
    else:
        shift = Vector((-ctr.x, -ctr.y, -ctr.z))
    joined.data.transform(Matrix.Translation(shift))

    # Re-escalar fino si se especificaron cotas exactas de ingenieria
    if target_height_m or target_xy_diam_m:
        sx = sy = sz_f = 1.0
        if target_height_m and sz.z > 0.01:
            sz_f = target_height_m / sz.z
        if target_xy_diam_m:
            cur_d = max(sz.x, sz.y)
            if cur_d > 0.01:
                sx = sy = target_xy_diam_m / cur_d
        elif target_height_m:
            sx = sy = sz_f
        joined.data.transform(Matrix.Diagonal((sx, sy, sz_f, 1.0)))

    # Recalcular bbox final
    verts = [v.co for v in joined.data.vertices]
    mn = Vector((min(v.x for v in verts), min(v.y for v in verts), min(v.z for v in verts)))
    mx = Vector((max(v.x for v in verts), max(v.y for v in verts), max(v.z for v in verts)))
    fsz = mx - mn
    print(f"  EXTRACTED {new_name:24s} | verts={len(verts):6d} | mats={len(joined.data.materials):2d} | bbox_z=[{mn.z:.3f}, {mx.z:.3f}] | sz=({fsz.x:.3f}, {fsz.y:.3f}, {fsz.z:.3f}) m")
    return joined

# Extraer maestros de Raptor 3 SL y Raptor 3 RVac
r3_sl_src = next((o for o in tmp_coll.objects if o.name.startswith("Raptor 3_7")), None)
r3_vac_src = next((o for o in tmp_coll.objects if o.name.startswith("Raptor 3 Vaccum_8")), None)

r3_sl = extract_joined_asset(r3_sl_src, "Raptor_3_SL_Master", target_height_m=3.10, target_xy_diam_m=1.25, pivot_mode="top_center")
r3_vac = extract_joined_asset(r3_vac_src, "Raptor_3_RVac_Master", target_height_m=4.45, target_xy_diam_m=2.35, pivot_mode="top_center")

# Extraer tambien Flaps y Cargo Door preservando su posicion relativa a la base de la Ship para auditar su geometria!
ship_root = next((o for o in tmp_coll.objects if o.name.startswith("Starship Block 3")), None)
# Encontrar cota Z minima y centro XY de la Ship importada (en metros)
ship_pts = []
def gather_ship(o):
    if o.type == 'MESH' and o.data.vertices:
        mw = o.matrix_world
        for c in o.bound_box:
            ship_pts.append((mw @ Vector(c)) * SCALE_TO_M)
    for ch in o.children:
        gather_ship(ch)
gather_ship(ship_root)
ship_z_min = min(p.z for p in ship_pts)
ship_z_max = max(p.z for p in ship_pts)
# Centro XY real del cilindro de la Ship (Object_4 es el hemisferio +X de sotavento, radio real 4.50 m)
obj4 = next((o for o in tmp_coll.objects if o.name == "Object_4"), None)
if obj4:
    o4_pts = [(obj4.matrix_world @ v.co) * SCALE_TO_M for v in obj4.data.vertices]
    # El radio real del cilindro en Object_4 es 0.5 * (max_y - min_y) ≈ 4.52 m
    r_cyl = 0.5 * (max(p.y for p in o4_pts) - min(p.y for p in o4_pts))
    ship_cx = max(p.x for p in o4_pts) - r_cyl
    ship_cy = 0.5 * (min(p.y for p in o4_pts) + max(p.y for p in o4_pts))
    print(f"Ship raw scaled Z=[{ship_z_min:.3f}, {ship_z_max:.3f}] (H={ship_z_max-ship_z_min:.3f}m), r_cyl={r_cyl:.3f}m, TRUE center XY=({ship_cx:.3f}, {ship_cy:.3f})")

def extract_ship_part_in_ship_frame(src_root, new_name, ref_cx, ref_cy, ref_z0):
    """Extrae una pieza de la Ship al marco canonico Blender:
    Z=0 en borde inferior Aft Skirt, -Y=Windward (TPS), +Y=Leeward (acero/SQD/PEZ), +-X=Flaps."""
    mesh_objs = []
    def gather(o):
        if o.type == 'MESH' and len(o.data.vertices) > 0:
            mesh_objs.append(o)
        for ch in o.children:
            gather(ch)
    gather(src_root)
    if not mesh_objs: return None
    clones = []
    S = Matrix.Scale(SCALE_TO_M, 4)
    T = Matrix.Translation((-ref_cx, -ref_cy, -ref_z0))
    # Rotacion +90 deg en Z: +X (leeward original) -> +Y (leeward canonico), -X (windward) -> -Y (windward), +-Y (flaps) -> -+X (flaps)
    RZ = Matrix.Rotation(math.radians(90.0), 4, 'Z')
    # Escala fina Z para ajustar 52.48 m -> 52.105 m exactos de Block 3
    SZ = Matrix.Diagonal((1.0, 1.0, 52.105 / (ship_z_max - ship_z_min), 1.0))
    M_conv = SZ @ RZ @ T @ S
    for mo in mesh_objs:
        me = mo.data.copy()
        me.transform(M_conv @ mo.matrix_world)
        ob = bpy.data.objects.new(f"_tmp_{mo.name}", me)
        lib_coll.objects.link(ob)
        clones.append(ob)
    bpy.ops.object.select_all(action='DESELECT')
    for ob in clones: ob.select_set(True)
    bpy.context.view_layer.objects.active = clones[0]
    if len(clones) > 1: bpy.ops.object.join()
    joined = bpy.context.view_layer.objects.active
    joined.name = new_name
    joined.data.name = f"{new_name}_Mesh"
    verts = [v.co for v in joined.data.vertices]
    mn = Vector((min(v.x for v in verts), min(v.y for v in verts), min(v.z for v in verts)))
    mx = Vector((max(v.x for v in verts), max(v.y for v in verts), max(v.z for v in verts)))
    print(f"  SHIP PART {new_name:24s} | X=[{mn.x:6.2f},{mx.x:6.2f}] Y=[{mn.y:6.2f},{mx.y:6.2f}] Z=[{mn.z:6.2f},{mx.z:6.2f}]")
    return joined

for prefix, label in [
    ("Aft Flaps.002", "Ref_Aft_Flap_A"),
    ("Aft Flaps.003", "Ref_Aft_Flap_B"),
    ("Foward Flap.002", "Ref_Fwd_Flap_A"),
    ("Foward Flap.003", "Ref_Fwd_Flap_B"),
    ("Cargo Door", "Ref_Cargo_Door"),
]:
    src = next((o for o in tmp_coll.objects if o.name.startswith(prefix)), None)
    if src:
        extract_ship_part_in_ship_frame(src, label, ship_cx, ship_cy, ship_z_min)

# También guardar referencia del Heatshield_Tiles texture para reutilizarla en el TPS modular!
tex_hs = bpy.data.images.get("Heatshield_Tiles_baseColor.jpeg")
if tex_hs:
    tex_hs.use_fake_user = True
    print("Preserved Heatshield texture:", tex_hs.name, tex_hs.size[:])

# Eliminar la colección temporal completa (los 900k tris antiguos!)
for obj in list(tmp_coll.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
bpy.data.collections.remove(tmp_coll)
bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

# Colocar los dos maestros Raptor lado a lado en X=-12, -16 para inspeccion rapida
if r3_sl: r3_sl.location = (-12.0, 0.0, 3.10)
if r3_vac: r3_vac.location = (-16.0, 0.0, 4.45)

OUT_LIB = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\_ship_v3_hybrid_lib.blend"
bpy.ops.wm.save_as_mainfile(filepath=OUT_LIB)
print("Paso 1 completado. Guardado:", OUT_LIB, "| Objetos:", len(bpy.data.objects))
