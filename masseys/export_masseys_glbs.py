#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Exporta los 5 conjuntos de Massey's Outpost desde Masseys_SpaceX.blend (sin modificar el maestro)
a .blend individuales en Blender/starbase/ y .glb optimizados (<= 250,000 triangulos) en
web_simulador/models/starbase/masseys_site/.

Conjuntos exportados:
  1. masseys_static_fire_stand
  2. masseys_supercrusher_2
  3. masseys_cryo_stands_tanks
  4. masseys_east_expansion
  5. masseys_test_complex

Uso:
  "C:/Program Files/Blender Foundation/Blender 5.1/blender.exe" --background --factory-startup --python-exit-code 1 --python export_masseys_glbs.py
"""
import importlib.util
import json
import os
import sys
import bpy
from mathutils import Vector

MS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(MS_DIR, "..", ".."))
SRC_BLEND = os.path.join(MS_DIR, "Masseys_SpaceX.blend")
STARBASE_BLEND_DIR = os.path.join(PROJECT_ROOT, "Blender", "starbase")
MASSEYS_GLB_DIR = os.path.join(
    PROJECT_ROOT, "web_simulador", "models", "starbase", "masseys_site"
)
VALIDAR_GLB_PATH = os.path.join(
    PROJECT_ROOT, ".agents", "skills", "starbase-3d-pipeline", "scripts", "validar_glb.py"
)

# Constantes de pivote tomadas de ms_common.py
MSF_OFFSET = Vector((-71.4, -138.2, 0.0))
SC_POS = Vector((72.5, 83.5, 0.0))
EAST_EXP_CENTER = Vector((0.5 * (168.0 + 315.0), 0.5 * (-168.0 + 35.0), 0.0))  # (241.5, -66.5, 0.0)

MAX_TRIS = 250000
SAFE_UNIQUE_TRIS = 235000


def load_validar_glb():
    spec = importlib.util.spec_from_file_location("validar_glb", VALIDAR_GLB_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


VALIDATOR = load_validar_glb()


def is_collection_visible(coll, layer_coll=None):
    if coll.hide_viewport or coll.hide_render:
        return False
    return True


def collect_visible_objects_in_coll(coll_name, exclude_subcolls=()):
    coll = bpy.data.collections.get(coll_name)
    if not coll:
        return set()
    exclude_set = set(exclude_subcolls)
    out = set()

    def walk(c):
        if c.name in exclude_set or c.hide_viewport or c.hide_render:
            return
        for o in c.objects:
            if o.type in ('MESH', 'EMPTY') and not o.hide_viewport and not o.hide_render:
                out.add(o)
        for sub in c.children:
            walk(sub)

    walk(coll)
    return out


def include_parent_chain(objs):
    """Asegura que los padres (EMPTY/MESH) de cualquier objeto retenido tambien se conserven."""
    expanded = set(objs)
    changed = True
    while changed:
        changed = False
        for o in list(expanded):
            if o.parent and o.parent not in expanded:
                expanded.add(o.parent)
                changed = True
    return expanded


def apply_modifiers_on_kept(keep_objs):
    """Aplica modificadores (ej. Boolean en MS_Peninsula_Explanada) antes de borrar cortadores."""
    bpy.context.view_layer.update()
    for o in list(keep_objs):
        if o.type != 'MESH' or not o.modifiers:
            continue
        if o.data and o.data.users > 1:
            o.data = o.data.copy()
        bpy.ops.object.select_all(action='DESELECT')
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        for mod in list(o.modifiers):
            try:
                bpy.ops.object.modifier_apply(modifier=mod.name)
            except Exception as exc:
                print(f"  [WARN] No se pudo aplicar mod {mod.name} en {o.name}: {exc}")
                try:
                    o.modifiers.remove(mod)
                except Exception:
                    pass


def prune_scene_to_objects(keep_objs, target_coll_name):
    """Elimina todo objeto ajeno al subconjunto y reorganiza en una coleccion limpia."""
    keep_objs = include_parent_chain(keep_objs)

    # Primero aplicar modificadores mientras aun existen objetos cortadores de referencia
    apply_modifiers_on_kept(keep_objs)

    # Desemparentar de objetos excluidos si por alguna razon quedo alguno, aunque include_parent_chain los cubre
    for o in list(bpy.data.objects):
        if o not in keep_objs:
            bpy.data.objects.remove(o, do_unlink=True)

    # Crear coleccion raiz limpia y vincular objetos retenidos preservando jerarquia de escena limpia
    root_coll = bpy.data.collections.new(target_coll_name)
    bpy.context.scene.collection.children.link(root_coll)
    for o in bpy.data.objects:
        if o.name not in root_coll.objects:
            root_coll.objects.link(o)

    # Eliminar colecciones antiguas excepto root_coll
    for c in list(bpy.data.collections):
        if c != root_coll:
            for o in list(c.objects):
                c.objects.unlink(o)
            bpy.data.collections.remove(c)

    # Quitar objetos directos sueltos de Scene Collection que no esten en root_coll (por si acaso)
    for o in list(bpy.context.scene.collection.objects):
        bpy.context.scene.collection.objects.unlink(o)

    # Limpieza de bloques huerfanos
    for _ in range(3):
        try:
            bpy.data.orphans_purge(do_recursive=True)
        except Exception:
            break

    bpy.context.view_layer.update()


def world_bbox_xy_center(objs):
    mn_x = mn_y = float("inf")
    mx_x = mx_y = float("-inf")
    found = False
    for o in objs:
        if o.type != 'MESH' or not o.data or len(o.data.vertices) == 0:
            continue
        mw = o.matrix_world
        for corner in o.bound_box:
            wc = mw @ Vector(corner)
            mn_x = min(mn_x, wc.x)
            mx_x = max(mx_x, wc.x)
            mn_y = min(mn_y, wc.y)
            mx_y = max(mx_y, wc.y)
            found = True
    if not found:
        return Vector((0.0, 0.0, 0.0))
    return Vector((0.5 * (mn_x + mx_x), 0.5 * (mn_y + mx_y), 0.0))


def shift_roots(offset_vec):
    """Traslada todos los objetos raiz (sin padre) por offset_vec."""
    if offset_vec.length < 1e-6:
        return
    for o in bpy.data.objects:
        if o.parent is None:
            o.location = Vector(o.location) + offset_vec
    bpy.context.view_layer.update()


def sanitize_materials_for_gltf():
    """Convierte materiales procedurales en factores PBR exportables a glTF 2.0 / Three.js."""
    for m in bpy.data.materials:
        if not m.node_tree:
            continue
        b = next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if not b:
            continue
        bc = b.inputs.get('Base Color')
        if bc and bc.links:
            for lk in list(bc.links):
                m.node_tree.links.remove(lk)
            bc.default_value = tuple(m.diffuse_color)
        for sock_name in ('Roughness', 'Normal'):
            sock = b.inputs.get(sock_name)
            if sock and sock.links:
                for lk in list(sock.links):
                    m.node_tree.links.remove(lk)
        if 'Metallic' in b.inputs:
            b.inputs['Metallic'].default_value = min(float(b.inputs['Metallic'].default_value), 0.50)
        if 'Roughness' in b.inputs:
            b.inputs['Roughness'].default_value = max(float(b.inputs['Roughness'].default_value), 0.28)


def unique_mesh_triangles():
    seen = set()
    total = 0
    for o in bpy.data.objects:
        if o.type == 'MESH' and o.data and o.data.name not in seen:
            seen.add(o.data.name)
            o.data.calc_loop_triangles()
            total += len(o.data.loop_triangles)
    return total


def decimate_heaviest_meshes(target_tris):
    """Reduce progresivamente las mallas mas densas en la copia temporal en memoria."""
    current = unique_mesh_triangles()
    if current <= target_tris:
        return

    # Agrupar objetos por malla unica
    mesh_users = {}
    for o in bpy.data.objects:
        if o.type == 'MESH' and o.data and len(o.data.polygons) > 0:
            mesh_users.setdefault(o.data.name, []).append(o)

    ranked = []
    for mname, objs in mesh_users.items():
        me = objs[0].data
        me.calc_loop_triangles()
        nt = len(me.loop_triangles)
        if nt >= 400:
            ranked.append((nt, mname, objs))
    ranked.sort(reverse=True)

    ratio = max(0.35, min(0.85, (target_tris * 0.90) / max(current, 1)))
    print(f"  [OPT] Reduciendo geometria: {current:,} tris -> objetivo <= {target_tris:,} (ratio inicial {ratio:.2f})")

    for nt, mname, objs in ranked:
        if unique_mesh_triangles() <= target_tris:
            break
        rep = objs[0]
        # Hacer single-user temporal para aplicar Decimate, y reasignar la malla optimizada a todas las instancias
        shared_users = list(objs)
        old_mesh = rep.data
        temp_mesh = old_mesh.copy()
        rep.data = temp_mesh
        bpy.ops.object.select_all(action='DESELECT')
        rep.select_set(True)
        bpy.context.view_layer.objects.active = rep
        mod = rep.modifiers.new("TempDecimate", 'DECIMATE')
        mod.decimate_type = 'COLLAPSE'
        mod.ratio = ratio
        mod.use_collapse_triangulate = True
        try:
            bpy.ops.object.modifier_apply(modifier=mod.name)
            for u in shared_users:
                u.data = rep.data
            if old_mesh.users == 0:
                bpy.data.meshes.remove(old_mesh)
        except Exception as exc:
            print(f"  [WARN] Decimate fallo en {mname}: {exc}")
            rep.data = old_mesh
            if temp_mesh.users == 0:
                bpy.data.meshes.remove(temp_mesh)


def export_glb_and_validate(glb_path):
    os.makedirs(os.path.dirname(glb_path), exist_ok=True)
    for attempt in range(4):
        utris = unique_mesh_triangles()
        if utris > SAFE_UNIQUE_TRIS:
            decimate_heaviest_meshes(SAFE_UNIQUE_TRIS - attempt * 20000)

        bpy.ops.object.select_all(action='DESELECT')
        for o in bpy.data.objects:
            if o.type in ('MESH', 'EMPTY'):
                o.select_set(True)

        bpy.ops.export_scene.gltf(
            filepath=glb_path,
            export_format='GLB',
            use_selection=True,
            export_yup=True,
            export_apply=False,  # Modificadores ya aplicados; mantiene instanciacion compartida
            export_materials='EXPORT',
            export_cameras=False,
            export_lights=False,
            export_draco_mesh_compression_enable=False,
        )

        from pathlib import Path
        report = VALIDATOR.inspect_glb(Path(glb_path), max_triangles=MAX_TRIS)
        if report["status"] == "OK":
            return report
        print(f"  [OPT] glTF reporto {report['triangles']:,} tris > {MAX_TRIS:,}; optimizando (ronda {attempt + 1})...")
        decimate_heaviest_meshes(int(SAFE_UNIQUE_TRIS * (0.80 - 0.12 * attempt)))

    raise RuntimeError(f"{os.path.basename(glb_path)} excede {MAX_TRIS} tris tras optimizacion: {report}")


def build_export_target(name, select_fn, pivot_mode):
    print(f"\n=== Exportando {name} ===")
    bpy.ops.wm.open_mainfile(filepath=SRC_BLEND)
    keep_objs = select_fn()
    if not keep_objs:
        raise RuntimeError(f"Sin objetos seleccionados para {name}")

    prune_scene_to_objects(keep_objs, name)

    if pivot_mode == "MSF_OFFSET":
        shift_roots(-MSF_OFFSET)
    elif pivot_mode == "SC_POS":
        shift_roots(-SC_POS)
    elif pivot_mode == "EAST_EXP_CENTER":
        shift_roots(-EAST_EXP_CENTER)
    elif pivot_mode == "BBOX_XY_ZERO_Z":
        c = world_bbox_xy_center(bpy.data.objects)
        shift_roots(Vector((-c.x, -c.y, 0.0)))
    elif pivot_mode == "ORIGIN":
        pass
    else:
        raise ValueError(f"pivot_mode desconocido: {pivot_mode}")

    os.makedirs(STARBASE_BLEND_DIR, exist_ok=True)
    blend_out = os.path.join(STARBASE_BLEND_DIR, f"{name}.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_out)
    print(f"  [BLEND] {blend_out} ({len(bpy.data.objects)} objs)")

    # En memoria (sin guardar sobre el .blend): preparar materiales para Three.js / glTF 2.0 y exportar .glb
    sanitize_materials_for_gltf()
    glb_out = os.path.join(MASSEYS_GLB_DIR, f"{name}.glb")
    report = export_glb_and_validate(glb_out)
    print(
        f"  [GLB]   {glb_out} | status={report['status']} | tris={report['triangles']:,} | "
        f"meshes={report['meshes_count']} | size={report['size_kb']} KB | bbox={report['local_Upload_bbox_m']}"
    )
    return report


def sel_static_fire():
    return collect_visible_objects_in_coll("MS_StaticFire", exclude_subcolls=("MS_SF_Fuentes_Instancias",))


def sel_supercrusher_2():
    return collect_visible_objects_in_coll("MS_CR_SuperCrusher")


def sel_cryo_stands_tanks():
    objs = set()
    objs |= collect_visible_objects_in_coll("MS_TankFarm", exclude_subcolls=("MS_TF_Fuentes_Instancias",))
    objs |= collect_visible_objects_in_coll("MS_CR_CryoStations")
    objs |= collect_visible_objects_in_coll("MS_CR_Perimetro_Tuberias")
    losa = bpy.data.objects.get("MCR_Losa_CryoStations")
    if losa and not losa.hide_viewport and not losa.hide_render:
        objs.add(losa)
    return objs


def sel_east_expansion():
    objs = collect_visible_objects_in_coll("MS_Expansion")
    for nm in (
        "MS_Parcela_Triangular_Tierra",
        "MS_Parcela_Triangular_Arena",
        "MS_Parcela_Triangular_Calzos",
        "MS_Parcela_Triangular_Cortina_Turbidez",
    ):
        o = bpy.data.objects.get(nm)
        if o and not o.hide_viewport and not o.hide_render:
            objs.add(o)
    return objs


def sel_test_complex():
    objs = set()
    objs |= sel_static_fire()
    objs |= sel_cryo_stands_tanks()
    objs |= collect_visible_objects_in_coll("MS_CanCrusher")
    objs |= sel_supercrusher_2()
    objs |= sel_east_expansion()

    # Elementos de explanada industrial de MS_Entorno (excluyendo terreno, agua, horizonte, vegetacion y terraplen lejano)
    entorno_keep = [
        "MS_Peninsula_Explanada",
        "MS_Escollera",
        "MS_Balsa_Retencion_Cubeta",
        "MS_Balsa_Retencion_Agua",
        "MS_Balsa_Retencion_Canal_Entrada",
        "MS_Carpa_Norte_Losa",
        "MS_Carpa_Norte_Nave",
        "MS_Parking_Asfalto",
        "MS_Parking_Bordillos",
        "MS_Parking_Lineas_Blancas",
        "MS_Parking_Zona_No_Parking",
    ]
    for nm in entorno_keep:
        o = bpy.data.objects.get(nm)
        if o and not o.hide_viewport and not o.hide_render:
            objs.add(o)
    for o in bpy.data.objects:
        if o.name.startswith("MS_Roca_") and not o.hide_viewport and not o.hide_render:
            objs.add(o)
    return objs


def main():
    if not os.path.isfile(SRC_BLEND):
        raise FileNotFoundError(f"No existe {SRC_BLEND}")

    targets = [
        ("masseys_static_fire_stand", sel_static_fire, "MSF_OFFSET"),
        ("masseys_supercrusher_2", sel_supercrusher_2, "SC_POS"),
        ("masseys_cryo_stands_tanks", sel_cryo_stands_tanks, "BBOX_XY_ZERO_Z"),
        ("masseys_east_expansion", sel_east_expansion, "EAST_EXP_CENTER"),
        ("masseys_test_complex", sel_test_complex, "ORIGIN"),
    ]

    reports = {}
    for name, fn, pivot_mode in targets:
        reports[name] = build_export_target(name, fn, pivot_mode)

    print("\n=== RESUMEN EXPORTACION MASSEY'S ===")
    print(json.dumps(reports, indent=2, ensure_ascii=False))
    print("export_masseys_glbs OK")


if __name__ == "__main__":
    main()
