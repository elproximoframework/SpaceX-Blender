#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
poblar_flota_starbase_dic2026.py

Puebla la flota actual de Starbase (fecha de corte: 6 de diciembre de 2026,
según `estado_flota_actual_bays.json`) dentro de `Starfactory_SpaceX.blend`:

- Gigabay (`SF_Gigabay`): INTACTA (ya contiene Ship 40 en CE1 y Booster 24 horizontal en East Corridor).
- Mega Bay 1 (`MB1_Root` = (-186.0, 64.0, 0.0)):
    * Booster 23 en `Rear_Stand_L` (-9.4, -12.0, Z_collar=3.22): Completo (AFT..HSR + CHINES + GRIDFINS + 33x RAPTORS).
    * Booster 25 en `Rear_Stand_C` (-9.4, 0.0, Z_collar=3.22): Estructural completo (AFT..HSR + CHINES, SIN Grid Fins, SIN Raptors).
    * Booster 26 en `Turntable_Front_R` (+8.6, +12.6, Z_deck=0.55): Apilado temprano (LOX_LOW + COM soldados, sin Chines/GridFins/Raptors).
    * Vacíos: `Rear_Stand_R` y `Turntable_Front_L`.
- Mega Bay 2 (`MB2_Root` = (-142.0, 107.5, 0.0)):
    * Ship 42 en `Cell_1_SW` (-12.4, -8.5, Z_ped=3.22): Completa post-vuelo (AX..NC + FLAPS + RAPTORS).
    * Ship 44 en `Cell_2_NW` (-12.4, +6.6, Z_ped=3.22): Completa pre-motores (AX..NC + FLAPS, sin Raptors instalados aún).
    * Ship 45 en `Cell_3_N_Center` (0.0, +11.4, Z_ped=4.55): Completa estructural pre-crio (AX..NC + FLAPS, sin Raptors).
    * Ship 46 en `Cell_4_NE_Turntable` (+12.4, +6.6, Z_deck=0.63): En apilado (A3..NC + FLAPS_FWD, sin AX, sin FLAPS_AFT, sin Raptors).
    * Vacío: `Cell_5_SE_Pez` (esperando rollback de Ship 43 desde Massey's).
- Starfactory Interior (Nave Frontal Alta SE, Y in [-72, -26], H=24 m, carril grúas Z=19 m):
    * Ship 47 (NC + PL) sobre grada baja en Bahía F2 (-96.5, -37.5, cerca de NC_DOOR).
    * Ship 48 (NC completo) sobre grada de fabricación en Bahía F2 (-74.5, -37.5).
    * Ship 49 (NC completo) sobre grada de fabricación en Bahía F2 (-19.5, -37.5).
    * Ship 50 (NC_TIP: cursos 04..06 + Cap + LOX Header) en línea de puntas Bahía F2 (+2.5, -37.5).
    * Ship 51 (NC_TIP: cursos 04..06 + Cap + LOX Header) en línea de puntas Bahía F2 (+24.5, -37.5).
    * Starship HLS Cabin 1 (mockup cabina lunar a escala real Ø9 x 15.5 m + andamiaje) en Bahía F1 (+13.5, -59.5).

Características técnicas:
- Respaldo automático `Starfactory_SpaceX_backup_antes_flota_dic2026.blend` antes de sobrescribir.
- Idempotente: limpia `SF_Flota_Dic2026` si existía previamente.
- Reutiliza mallas (instancing de mesh data) para mantener el `.blend` ligero y rápido.
- Limpia TODAS las animaciones de vista explosionada en frame 1 antes de clonar/posicionar.
- Verifica holguras reales y evita `Shadow buffer full` (solo `SF_Sol` proyecta sombras).
- Genera 4 capturas de auditoría EEVEE (1280x720) en `capturas_flota_dic2026/`.
"""

import math
import os
import re
import shutil
import sys
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler

SCRIPTS_STARBASE_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\scripts"
if SCRIPTS_STARBASE_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_STARBASE_DIR)
from actualizar_acero_inoxidable_304l import upgrade_stainless_materials_in_current_file

# --------------------------------------------------------------------------- RUTAS
SF_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starfactory"
SF_BLEND = os.path.join(SF_DIR, "Starfactory_SpaceX.blend")
SF_BACKUP = os.path.join(SF_DIR, "Starfactory_SpaceX_backup_antes_flota_dic2026.blend")
CAP_DIR = os.path.join(SF_DIR, "capturas_flota_dic2026")

STARBASE_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase"
SHIP_MOD_BLEND = os.path.join(STARBASE_DIR, "ship_v3_modular.blend")
BOOSTER_MOD_BLEND = os.path.join(STARBASE_DIR, "superheavy_v3_modular.blend")

MB1_CENTER = Vector((-186.00, 64.00, 0.00))
MB2_CENTER = Vector((-142.00, 107.50, 0.00))

os.makedirs(CAP_DIR, exist_ok=True)


# --------------------------------------------------------------------------- HELPERS GENERALES
def hex_to_linear(h):
    h = h.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    def s2l(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (s2l(r), s2l(g), s2l(b), 1.0)


def make_pbr_mat(name, color_hex, metallic=0.15, roughness=0.45, emit_hex=None, emit_strength=0.0):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    metallic = min(max(metallic, 0.0), 0.50)
    roughness = max(roughness, 0.35)
    bsdf.inputs["Base Color"].default_value = hex_to_linear(color_hex)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emit_hex and emit_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = hex_to_linear(emit_hex)
        bsdf.inputs["Emission Strength"].default_value = emit_strength
    return mat


def strip_num_suffix(name):
    return re.sub(r"\.\d{3}$", "", name)


def remove_collection_recursive(col):
    for child in list(col.children):
        remove_collection_recursive(child)
    for obj in list(col.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.collections.remove(col)


def get_or_create_col(name, parent_col):
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
    if col.name not in parent_col.children:
        parent_col.children.link(col)
    return col


def world_bbox(objs):
    mins = Vector((1e9, 1e9, 1e9))
    maxs = Vector((-1e9, -1e9, -1e9))
    cnt = 0
    for o in objs:
        if o.type != 'MESH':
            continue
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            mins.x = min(mins.x, w.x); mins.y = min(mins.y, w.y); mins.z = min(mins.z, w.z)
            maxs.x = max(maxs.x, w.x); maxs.y = max(maxs.y, w.y); maxs.z = max(maxs.z, w.z)
            cnt += 1
    if cnt == 0:
        return None
    return mins, maxs


def bm_add_box(bm, x0, x1, y0, y1, z0, z1, mat_idx=0):
    if x1 <= x0 or y1 <= y0 or z1 <= z0:
        return
    m = Matrix.Translation(((x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5)) @ Matrix.Diagonal(
        (x1 - x0, y1 - y0, z1 - z0, 1.0)
    )
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    vs = set(res["verts"])
    for f in bm.faces:
        if all(v in vs for v in f.verts):
            f.material_index = mat_idx


def bm_add_cyl(bm, center, r1, h, segs=32, axis='Z', mat_idx=0, r2=None):
    if r2 is None:
        r2 = r1
    rot = Matrix.Identity(4)
    if axis == 'X':
        rot = Matrix.Rotation(math.pi * 0.5, 4, 'Y')
    elif axis == 'Y':
        rot = Matrix.Rotation(math.pi * 0.5, 4, 'X')
    m = Matrix.Translation(center) @ rot
    res = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=r1, radius2=r2, depth=h, matrix=m
    )
    vs = set(res["verts"])
    for f in bm.faces:
        if all(v in vs for v in f.verts):
            f.material_index = mat_idx


def bm_add_ring(bm, cx, cy, z0, z1, r_in, r_out, segs=36, mat_idx=0):
    pts_in, pts_out = [], []
    for k in range(segs + 1):
        a = 2.0 * math.pi * k / float(segs)
        ca, sa = math.cos(a), math.sin(a)
        pts_in.append((cx + r_in * ca, cy + r_in * sa))
        pts_out.append((cx + r_out * ca, cy + r_out * sa))
    for k in range(segs):
        p00 = bm.verts.new((pts_in[k][0], pts_in[k][1], z0))
        p10 = bm.verts.new((pts_out[k][0], pts_out[k][1], z0))
        p11 = bm.verts.new((pts_out[k + 1][0], pts_out[k + 1][1], z0))
        p01 = bm.verts.new((pts_in[k + 1][0], pts_in[k + 1][1], z0))
        q00 = bm.verts.new((pts_in[k][0], pts_in[k][1], z1))
        q10 = bm.verts.new((pts_out[k][0], pts_out[k][1], z1))
        q11 = bm.verts.new((pts_out[k + 1][0], pts_out[k + 1][1], z1))
        q01 = bm.verts.new((pts_in[k + 1][0], pts_in[k + 1][1], z1))
        for fv in ((q00, q10, q11, q01), (p01, p11, p10, p00), (p10, p11, q11, q10), (p01, p00, q00, q01)):
            try:
                f = bm.faces.new(fv)
                f.material_index = mat_idx
            except ValueError:
                pass


def obj_from_bm(name, bm, col, mats, loc=(0.0, 0.0, 0.0), parent=None):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    ob.location = loc
    if parent is not None:
        ob.parent = parent
    return ob


# --------------------------------------------------------------------------- PLANTILLAS MODULARES
def load_modular_template(blend_path, col_name):
    """
    Appends `col_name` from `blend_path`, evaluates on Frame 1, strips all exploded-view actions
    while preserving frame-1 assembled transforms, and returns metadata records for cloning.
    """
    before_objs = set(bpy.data.objects)
    before_cols = set(bpy.data.collections)
    before_acts = set(bpy.data.actions)

    with bpy.data.libraries.load(blend_path, link=False) as (data_from, data_to):
        assert col_name in data_from.collections, f"No se encontró {col_name} en {blend_path}"
        data_to.collections = [col_name]

    new_cols = list(set(bpy.data.collections) - before_cols)
    new_objs = list(set(bpy.data.objects) - before_objs)
    new_acts = list(set(bpy.data.actions) - before_acts)

    # Vincular temporalmente para evaluar depsgraph en frame 1
    top_col = data_to.collections[0]
    bpy.context.scene.collection.children.link(top_col)
    bpy.context.scene.frame_set(1)
    bpy.context.view_layer.update()

    # Guardar transforms evaluados en frame 1 antes de borrar acciones
    baked = {}
    for o in new_objs:
        baked[o] = (o.location.copy(), o.rotation_euler.copy(), o.scale.copy())

    for o in new_objs:
        if o.animation_data:
            o.animation_data_clear()
        loc, rot, scl = baked[o]
        o.location = loc
        o.rotation_euler = rot
        o.scale = scl

    # Borrar acciones temporales recién importadas
    for act in new_acts:
        if act.users == 0:
            bpy.data.actions.remove(act)

    bpy.context.view_layer.update()

    # Mapear cada objeto a su subcolección origen (nombre limpio sin .001)
    records = []
    for o in new_objs:
        subcols = [strip_num_suffix(c.name) for c in o.users_collection if c in new_cols]
        # Preferir SHIP_MOD_* o BOOSTER_MOD_*
        mod_col = next((s for s in subcols if "_MOD_" in s), subcols[0] if subcols else col_name)
        records.append({
            "obj": o,
            "base_name": strip_num_suffix(o.name),
            "mod_col": mod_col,
            "parent": o.parent,
        })

    return {
        "top_col": top_col,
        "new_cols": new_cols,
        "new_objs": new_objs,
        "records": records,
    }


def cleanup_template(tpl):
    """Elimina los objetos y colecciones temporales de la plantilla (las mallas compartidas se conservan)."""
    if tpl["top_col"].name in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.unlink(tpl["top_col"])
    for o in list(tpl["new_objs"]):
        if o.name in bpy.data.objects:
            bpy.data.objects.remove(o, do_unlink=True)
    for c in list(tpl["new_cols"]):
        if c.name in bpy.data.collections:
            bpy.data.collections.remove(c)


def spawn_vehicle(tpl, prefix, target_col, keep_fn, location=(0.0, 0.0, 0.0),
                  rot_z_deg=0.0, module_z_offsets=None, flap_fold=None):
    """
    Clona un vehículo (completo o parcial) desde la plantilla compartiendo mesh data.
    - keep_fn(rec) -> bool decide qué objetos incluir.
    - module_z_offsets: dict {base_name_root: delta_z} para recolocar secciones parciales (ej. B26, S46, S47..S51).
    - flap_fold: dict {base_name_pivot: rot_z_deg} para plegar flaps limpiamente dentro de las bahías.
    """
    kept = [r for r in tpl["records"] if keep_fn(r)]
    kept_set = {r["obj"] for r in kept}

    # Crear mapa viejo -> nuevo
    clone_map = {}
    root_clone = None
    for r in kept:
        src = r["obj"]
        dup = src.copy()  # comparte src.data (ligero!)
        dup.name = f"{prefix}_{r['base_name']}"
        if dup.animation_data:
            dup.animation_data_clear()
        target_col.objects.link(dup)
        clone_map[src] = dup
        if r["base_name"] in ("Ship_V3_Root", "Booster_V3_Root"):
            root_clone = dup

    # Si el root principal no está en kept (por ejemplo, si clonamos solo subsecciones), crear Empty root
    if root_clone is None:
        root_clone = bpy.data.objects.new(f"{prefix}_Root", None)
        root_clone.empty_display_type = 'PLAIN_AXES'
        root_clone.empty_display_size = 3.0
        target_col.objects.link(root_clone)

    # Reconstruir jerarquía parent-child preservando transforms locales exactos
    for r in kept:
        src = r["obj"]
        dup = clone_map[src]
        if dup == root_clone:
            dup.parent = None
            continue
        p = r["parent"]
        if p in clone_map:
            dup.parent = clone_map[p]
            dup.matrix_parent_inverse = src.matrix_parent_inverse.copy()
        else:
            # Si el padre fue filtrado, emparentar directamente al root preservando posición en espacio del vehículo
            dup.parent = root_clone
            dup.matrix_parent_inverse = Matrix.Identity(4)
            dup.matrix_local = src.matrix_world.copy()

    # Aplicar desplazamientos Z por módulo (ej. B26 LOX_LOW+COM, S46 sin AX, S47..S51 NC)
    if module_z_offsets:
        for r in kept:
            if r["base_name"] in module_z_offsets:
                dup = clone_map[r["obj"]]
                dup.location.z += module_z_offsets[r["base_name"]]

    # Plegado de flaps si se solicita
    if flap_fold:
        for r in kept:
            if r["base_name"] in flap_fold:
                dup = clone_map[r["obj"]]
                dup.rotation_euler.z += math.radians(flap_fold[r["base_name"]])

    # Posicionar y rotar el root
    root_clone.location = Vector(location)
    root_clone.rotation_euler = Euler((0.0, 0.0, math.radians(rot_z_deg)), 'XYZ')
    bpy.context.view_layer.update()

    all_objs = list(clone_map.values())
    if root_clone not in all_objs:
        all_objs.append(root_clone)
    return root_clone, all_objs


# --------------------------------------------------------------------------- STANDS DE FABRICACIÓN & HLS CABIN
def build_fab_ring_stand(name, col, cx, cy, r_ring=4.60, h=0.85, mats=None):
    """Construye una grada circular metálica de fabricación dentro de la Starfactory."""
    bm = bmesh.new()
    # Base anular de acero oscuro + anillo de apoyo superior amarillo
    bm_add_ring(bm, 0.0, 0.0, 0.0, 0.14, r_ring - 0.55, r_ring + 0.55, segs=32, mat_idx=0)
    bm_add_ring(bm, 0.0, 0.0, h - 0.22, h, r_ring - 0.25, r_ring + 0.35, segs=32, mat_idx=0)
    bm_add_ring(bm, 0.0, 0.0, h, h + 0.06, r_ring - 0.18, r_ring + 0.12, segs=32, mat_idx=1)
    # 8 patas radiales + refuerzos
    for k in range(8):
        a = math.radians(k * 45.0)
        ca, sa = math.cos(a), math.sin(a)
        px, py = r_ring * ca, r_ring * sa
        bm_add_box(bm, px - 0.18, px + 0.18, py - 0.18, py + 0.18, 0.14, h - 0.20, 0)
        # Mordaza de centrado
        bm_add_box(bm, (r_ring + 0.15) * ca - 0.14, (r_ring + 0.15) * ca + 0.14,
                   (r_ring + 0.15) * sa - 0.14, (r_ring + 0.15) * sa + 0.14, h, h + 0.30, 1)
    return obj_from_bm(name, bm, col, mats, loc=(cx, cy, 0.02))


def build_hls_cabin_mockup(col, cx, cy, mats):
    """
    Construye el Starship HLS Cabin 1 (mockup full-scale Ø 9.0 m x 15.5 m de cabina lunar Artemis)
    con pintura térmica blanca lunar, ventanas trapezoidales superiores oscuras, esclusa/airlock,
    anillo de paneles solares y andamiaje de integración en Bahía F1 de la Starfactory.
    """
    root = bpy.data.objects.new("Starship_HLS_Cabin_1_Root", None)
    root.empty_display_type = 'PLAIN_AXES'
    root.empty_display_size = 3.0
    root.location = (cx, cy, 0.02)
    col.objects.link(root)

    # 1. Pedestal de montaje H = 1.20 m
    build_fab_ring_stand("HLS_Cabin_1_Stand", col, cx, cy, r_ring=4.65, h=1.20, mats=[mats["steel_dark"], mats["safety_yellow"]])

    # 2. Casco cilíndrico + cono superior truncado blanco lunar (Z = 1.26 .. 16.40 m)
    #    mats_hls = [white_thermal, dark_window, steel_dark, solar_blue, safety_yellow]
    bm = bmesh.new()
    z0 = 1.26
    # Sección inferior de esclusa / habitáculo cilíndrico (Z = 1.26 .. 11.26 m, R = 4.50 m)
    bm_add_cyl(bm, (0.0, 0.0, z0 + 5.0), 4.50, 10.0, segs=48, mat_idx=0)
    # Anillos de unión estructurales
    for zr in (z0 + 0.12, z0 + 3.4, z0 + 6.8, z0 + 10.0):
        bm_add_ring(bm, 0.0, 0.0, zr - 0.09, zr + 0.09, 4.48, 4.58, segs=48, mat_idx=2)
    # Banda de paneles solares integrados alrededor del módulo inferior (Z = 2.0 .. 4.6 m)
    bm_add_ring(bm, 0.0, 0.0, z0 + 0.9, z0 + 3.2, 4.50, 4.55, segs=48, mat_idx=3)
    # Esclusa / Airlock EVA mirando a -Y (hacia los ventanales de Highway 4)
    bm_add_box(bm, -1.35, 1.35, -4.72, -4.35, z0 + 1.2, z0 + 4.4, 2)
    bm_add_box(bm, -0.95, 0.95, -4.78, -4.68, z0 + 1.5, z0 + 4.1, 0)
    # Cubierta superior cónica (puente de mando HLS, Z = 11.26 .. 16.06 m, R 4.50 -> 2.80 m)
    bm_add_cyl(bm, (0.0, 0.0, z0 + 12.4), 4.50, 4.80, segs=48, mat_idx=0, r2=2.80)
    # Adaptador de acoplamiento superior NASA NDS (Z = 16.06 .. 16.86 m)
    bm_add_cyl(bm, (0.0, 0.0, z0 + 15.2), 1.45, 0.85, segs=32, mat_idx=2)
    # 5 Ventanas oscuras de cubierta de vuelo HLS orientadas hacia -Y / SE
    for ang_deg in (-130, -110, -90, -70, -50):
        a = math.radians(ang_deg)
        wx = 4.25 * math.cos(a)
        wy = 4.25 * math.sin(a)
        m_win = Matrix.Translation((wx, wy, z0 + 11.45)) @ Matrix.Rotation(a + math.pi * 0.5, 4, 'Z') @ Matrix.Rotation(math.radians(-18.0), 4, 'X') @ Matrix.Diagonal((1.25, 0.25, 1.05, 1.0))
        res = bmesh.ops.create_cube(bm, size=1.0, matrix=m_win)
        vs = set(res["verts"])
        for f in bm.faces:
            if all(v in vs for v in f.verts):
                f.material_index = 1

    # 3. Torre de acceso / andamiaje blanco de 3 niveles junto a la cabina (lado +X)
    for sx in (5.2, 7.6):
        for sy in (-3.2, 3.2):
            bm_add_box(bm, sx - 0.12, sx + 0.12, sy - 0.12, sy + 0.12, 0.0, 12.5, 2)
    for lz in (3.8, 7.8, 11.8):
        bm_add_box(bm, 4.8, 7.8, -3.4, 3.4, lz - 0.18, lz, 2)
        # Barandillas amarillas
        bm_add_box(bm, 7.72, 7.82, -3.4, 3.4, lz, lz + 1.05, 4)
        bm_add_box(bm, 4.8, 7.8, -3.42, -3.32, lz, lz + 1.05, 4)
        bm_add_box(bm, 4.8, 7.8, 3.32, 3.42, lz, lz + 1.05, 4)

    obj_from_bm(
        "Starship_HLS_Cabin_1_Mockup", bm, col,
        [mats["hls_white"], mats["hls_window"], mats["steel_dark"], mats["hls_solar"], mats["safety_yellow"]],
        loc=(0.0, 0.0, 0.0), parent=root
    )
    return root


# --------------------------------------------------------------------------- RENDER AUDIT HELPER
def render_audit_shot(filepath, cam_loc, target_loc, lens=26.0, res=(1280, 720)):
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = res[0]
    scene.render.resolution_y = res[1]
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.filepath = filepath

    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 32

    cam_data = bpy.data.cameras.new("_AuditCam")
    cam_data.lens = lens
    cam_data.clip_start = 0.2
    cam_data.clip_end = 5000.0
    cam_obj = bpy.data.objects.new("_AuditCam", cam_data)
    scene.collection.objects.link(cam_obj)

    cam_obj.location = Vector(cam_loc)
    direction = Vector(target_loc) - Vector(cam_loc)
    cam_obj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    prev_cam = scene.camera
    scene.camera = cam_obj
    bpy.context.view_layer.update()

    bpy.ops.render.render(write_still=True)

    scene.camera = prev_cam
    bpy.data.objects.remove(cam_obj, do_unlink=True)
    bpy.data.cameras.remove(cam_data)
    print(f"  [RENDER OK] {filepath}")


# --------------------------------------------------------------------------- MAIN
def main():
    print("=" * 78)
    print("POBLANDO FLOTA ACTUAL STARBASE (6 DIC 2026) EN Starfactory_SpaceX.blend")
    print("=" * 78)

    # 1. Backup de seguridad (preserva el backup previo si ya existe)
    if not os.path.exists(SF_BACKUP):
        shutil.copy2(SF_BLEND, SF_BACKUP)
        print(f"[BACKUP] Creado: {SF_BACKUP}")
    else:
        print(f"[BACKUP] Ya existía (conservado): {SF_BACKUP}")

    # 2. Abrir Starfactory_SpaceX.blend
    bpy.ops.wm.open_mainfile(filepath=SF_BLEND)
    bpy.context.scene.frame_set(1)

    # Limpieza idempotente de SF_Flota_Dic2026 si ya existía
    old_flota = bpy.data.collections.get("SF_Flota_Dic2026")
    if old_flota:
        remove_collection_recursive(old_flota)
        for blk in (bpy.data.meshes, bpy.data.materials, bpy.data.actions):
            for item in list(blk):
                if item.users == 0:
                    blk.remove(item)

    # Crear jerarquía limpia bajo STARFACTORY
    sf_root_col = bpy.data.collections.get("STARFACTORY") or bpy.context.scene.collection
    col_flota = get_or_create_col("SF_Flota_Dic2026", sf_root_col)
    col_mb1 = get_or_create_col("MB1_Boosters", col_flota)
    col_mb2 = get_or_create_col("MB2_Starships", col_flota)
    col_sf = get_or_create_col("Starfactory_Produccion", col_flota)

    # 3. Asegurar que solo el SOL proyecta sombras (evitar Shadow buffer full en EEVEE 5.1)
    for o in bpy.data.objects:
        if o.type == 'LIGHT':
            o.data.use_shadow = (o.data.type == 'SUN')

    # 4. Ajustar posición de puentes grúa en Mega Bay 1 para despejar B23/B25 y situar 110t sobre B26
    mb1_crane_200 = bpy.data.objects.get("MB1_Crane_200t_Bridge")
    mb1_crane_200_hook = bpy.data.objects.get("MB1_Crane_200t_Hook")
    if mb1_crane_200:
        mb1_crane_200.location.x = 1.6  # Despeja totalmente los stands traseros (X <= -4.9)
    if mb1_crane_200_hook:
        mb1_crane_200_hook.location.z = -12.0  # Gancho alto sobre pasillo central (Z ~ 59 m)

    mb1_crane_110 = bpy.data.objects.get("MB1_Crane_110t_Bridge")
    mb1_crane_110_trolley = bpy.data.objects.get("MB1_Crane_110t_Trolley")
    mb1_crane_110_hook = bpy.data.objects.get("MB1_Crane_110t_Hook")
    if mb1_crane_110:
        mb1_crane_110.location.x = 8.6  # Sobre la mesa giratoria donde se apila B26!
    if mb1_crane_110_trolley:
        mb1_crane_110_trolley.location.y = 12.6
    if mb1_crane_110_hook:
        mb1_crane_110_hook.location.z = -38.0  # Gancho bajado hacia Z ~ 33 m sobre B26

    # Asegurar portones de Megabays abiertos a 54 m para visibilidad
    for dname in ("MB1_Door_Ctrl", "MB2_Door_Ctrl"):
        dc = bpy.data.objects.get(dname)
        if dc:
            dc.location.z = 54.0

    # 5. Cargar plantillas modulares (1 sola vez cada una -> mallas compartidas!)
    print("\n[TEMPLATES] Cargando ship_v3_modular.blend y superheavy_v3_modular.blend...")
    tpl_ship = load_modular_template(SHIP_MOD_BLEND, "01_SHIP_V3_MODULAR")
    tpl_booster = load_modular_template(BOOSTER_MOD_BLEND, "02_BOOSTER_V3_MODULAR")
    print(f"  Ship template: {len(tpl_ship['records'])} objetos | Booster template: {len(tpl_booster['records'])} objetos")

    # =========================================================================
    # MEGA BAY 1 — BOOSTERS (B23, B25, B26)
    # =========================================================================
    print("\n[MEGA BAY 1] Colocando Booster 23, Booster 25 y Booster 26...")

    # B23 (Rear_Stand_L: local (-9.4, -12.0), top ring Z=3.22 -> collar Z_local=2.10 -> root Z=1.12)
    # Completo: AFT..HSR + CHINES + GRIDFINS + 33x RAPTORS.
    # rot_z = +148 deg garantiza holgura en las 3 Grid Fins respecto a muros -X/-Y y respecto a B25!
    b23_loc = MB1_CENTER + Vector((-9.40, -12.00, 1.12))
    _, b23_objs = spawn_vehicle(
        tpl_booster, "B23", col_mb1,
        keep_fn=lambda r: True,
        location=b23_loc, rot_z_deg=148.0,
    )
    print("  B23 (Rear_Stand_L, Completo + 33 Raptors + GridFins): bb =", world_bbox(b23_objs))

    # B25 (Rear_Stand_C: local (-9.4, 0.0), top ring Z=3.22 -> root Z=1.12)
    # Estructural completo: AFT..HSR + CHINES, SIN GRIDFINS, SIN RAPTORS.
    b25_loc = MB1_CENTER + Vector((-9.40, 0.00, 1.12))
    _, b25_objs = spawn_vehicle(
        tpl_booster, "B25", col_mb1,
        keep_fn=lambda r: r["mod_col"] not in ("BOOSTER_MOD_10_GRIDFINS", "BOOSTER_MOD_11_RAPTORS_33X"),
        location=b25_loc, rot_z_deg=0.0,
    )
    print("  B25 (Rear_Stand_C, Estructural SIN GridFins/Raptors): bb =", world_bbox(b25_objs))

    # B26 (Turntable_Front_R: local (+8.6, +12.6), turntable top Z=0.55)
    # Apilado temprano: LOX_LOW (Z 6.30..17.28 -> desplazado a 0.55..11.53) + COM (Z 41.40..46.89 -> desplazado a 11.53..17.02).
    # Sin Chines (Booster_Chine_*).
    b26_loc = MB1_CENTER + Vector((8.60, 12.60, 0.55))
    _, b26_objs = spawn_vehicle(
        tpl_booster, "B26", col_mb1,
        keep_fn=lambda r: (
            r["base_name"] == "Booster_V3_Root"
            or (r["mod_col"] in ("BOOSTER_MOD_02_LOX_LOW", "BOOSTER_MOD_05_COM")
                and "Chine" not in r["base_name"])
        ),
        location=b26_loc, rot_z_deg=35.0,
        module_z_offsets={
            "BOOSTER_MOD_02_LOX_LOW_Root": -6.30,         # Z local 0.00 .. 10.98
            "BOOSTER_MOD_05_COM_Root": -41.40 + 10.98,    # Z local 10.98 .. 16.47 (soldado sobre LOX_LOW!)
        },
    )
    print("  B26 (Turntable_Front_R, LOX_LOW + COM en apilado): bb =", world_bbox(b26_objs))

    # =========================================================================
    # MEGA BAY 2 — STARSHIPS (S42, S44, S45, S46)
    # =========================================================================
    print("\n[MEGA BAY 2] Colocando Ship 42, Ship 44, Ship 45 y Ship 46...")

    # Plegado limpio de flaps hacia +Y (leeward/trasero) para alojarse tras el casco dentro de la U abierta.
    # Con el escudo térmico (-Y) mirando hacia afuera (hacia el pasillo central / portón de Mega Bay 2),
    # los flaps plegados hacia atrás quedan totalmente despejados del frente y sin colisionar con las plataformas (R_in=5.08m).
    FLAP_STOW_ALL = {
        "Ship_Aft_Flap_R_Pivot": +78.0,
        "Ship_Aft_Flap_L_Pivot": -78.0,
        "Ship_Fwd_Flap_R_Pivot": +32.0,
        "Ship_Fwd_Flap_L_Pivot": -32.0,
    }
    FLAP_STOW_FWD_ONLY = {
        "Ship_Fwd_Flap_R_Pivot": +32.0,
        "Ship_Fwd_Flap_L_Pivot": -32.0,
    }

    # S42 (Cell_1_SW: local (-12.4, -8.5), plataforma circular top Z=3.60, frente abierto hacia +X -> TPS (-Y) mirando a +X => rot_z=+90)
    # Completa post-vuelo: AX..NC + FLAPS + RAPTORS
    s42_loc = MB2_CENTER + Vector((-12.40, -8.50, 3.60))
    _, s42_objs = spawn_vehicle(
        tpl_ship, "S42", col_mb2,
        keep_fn=lambda r: True,
        location=s42_loc, rot_z_deg=90.0,
        flap_fold=FLAP_STOW_ALL,
    )
    print("  S42 (Cell_1_SW, Completa + Raptors, TPS->+X): bb =", world_bbox(s42_objs))

    # S44 (Cell_2_NW: local (-12.4, +6.6), plataforma circular top Z=3.60, frente abierto hacia +X -> TPS (-Y) mirando a +X => rot_z=+90)
    # Completa estructural en integración de motores (AX..NC + FLAPS, sin Raptors instalados aún)
    s44_loc = MB2_CENTER + Vector((-12.40, 6.60, 3.60))
    _, s44_objs = spawn_vehicle(
        tpl_ship, "S44", col_mb2,
        keep_fn=lambda r: r["mod_col"] != "SHIP_MOD_09_RAPTORS",
        location=s44_loc, rot_z_deg=90.0,
        flap_fold=FLAP_STOW_ALL,
    )
    print("  S44 (Cell_2_NW, Completa sin Raptors, TPS->+X): bb =", world_bbox(s44_objs))

    # S45 (Cell_3_N_Center: local (0.0, +11.4), Master Circular Platform top Z=4.55, frente abierto hacia -Y -> TPS (-Y) mirando al portón => rot_z=0)
    # Completa estructural pre-crio (AX..NC + FLAPS, sin Raptors)
    s45_loc = MB2_CENTER + Vector((0.00, 11.40, 4.55))
    _, s45_objs = spawn_vehicle(
        tpl_ship, "S45", col_mb2,
        keep_fn=lambda r: r["mod_col"] != "SHIP_MOD_09_RAPTORS",
        location=s45_loc, rot_z_deg=0.0,
        flap_fold=FLAP_STOW_ALL,
    )
    print("  S45 (Cell_3_N_Center, Completa sin Raptors, TPS->-Y portón): bb =", world_bbox(s45_objs))

    # S46 (Cell_4_NE_Turntable: local (+12.4, +6.6), plataforma circular sobre mesa giratoria top Z=3.20, frente abierto hacia -X -> rot_z=-90)
    # En apilado: A3, A2, CX, FX, PL, NC + FLAPS_FWD (SIN AX, SIN FLAPS_AFT, SIN RAPTORS)
    s46_loc = MB2_CENTER + Vector((12.40, 6.60, 3.20))
    s46_keep_mods = {
        "SHIP_MOD_02_A3", "SHIP_MOD_03_A2", "SHIP_MOD_04_CX",
        "SHIP_MOD_05_FX", "SHIP_MOD_06_PL", "SHIP_MOD_07_NC",
    }
    _, s46_objs = spawn_vehicle(
        tpl_ship, "S46", col_mb2,
        keep_fn=lambda r: (
            r["base_name"] == "Ship_V3_Root"
            or r["mod_col"] in s46_keep_mods
            or (r["mod_col"] == "SHIP_MOD_08_FLAPS" and "Fwd" in r["base_name"])
        ),
        location=s46_loc, rot_z_deg=-90.0,
        module_z_offsets={
            "SHIP_MOD_02_A3_Root": -7.315,
            "SHIP_MOD_03_A2_Root": -7.315,
            "SHIP_MOD_04_CX_Root": -7.315,
            "SHIP_MOD_05_FX_Root": -7.315,
            "SHIP_MOD_06_PL_Root": -7.315,
            "SHIP_MOD_07_NC_Root": -7.315,
        },
        flap_fold=FLAP_STOW_FWD_ONLY,
    )
    print("  S46 (Cell_4_NE_Turntable, A3..NC + FwdFlaps, TPS->-X): bb =", world_bbox(s46_objs))

    # =========================================================================
    # STARFACTORY INTERIOR — S47, S48, S49, S50, S51 + HLS CABIN 1
    # =========================================================================
    print("\n[STARFACTORY] Colocando S47..S51 (Nosecones/Tips) y Starship HLS Cabin 1...")

    mats_sf = {
        "steel_dark": make_pbr_mat("FLOTA_FabStand_Steel", "#2E343B", metallic=0.45, roughness=0.45),
        "safety_yellow": make_pbr_mat("FLOTA_FabStand_Yellow", "#E8B014", metallic=0.10, roughness=0.42),
        "hls_white": make_pbr_mat("FLOTA_HLS_ThermalWhite", "#ECEFF2", metallic=0.05, roughness=0.42),
        "hls_window": make_pbr_mat("FLOTA_HLS_WindowDark", "#121820", metallic=0.25, roughness=0.35),
        "hls_solar": make_pbr_mat("FLOTA_HLS_SolarBlue", "#1A2C46", metallic=0.35, roughness=0.38),
    }

    # S47: NC + PL (19.22 m) en Bahía F2 cerca del portón NC_DOOR (-96.5, -37.5), grada baja H=0.50 m -> top Z=19.74 m (< 22.3 m cubierta)
    build_fab_ring_stand("SF_Stand_S47", col_sf, -96.5, -37.5, r_ring=4.60, h=0.50, mats=[mats_sf["steel_dark"], mats_sf["safety_yellow"]])
    _, s47_objs = spawn_vehicle(
        tpl_ship, "S47", col_sf,
        keep_fn=lambda r: (
            r["base_name"] == "Ship_V3_Root"
            or r["mod_col"] in ("SHIP_MOD_06_PL", "SHIP_MOD_07_NC")
        ),
        location=(-96.5, -37.5, 0.52), rot_z_deg=-90.0,
        module_z_offsets={
            "SHIP_MOD_06_PL_Root": -32.918,
            "SHIP_MOD_07_NC_Root": -32.918,
        },
    )
    print("  S47 (Starfactory F2, NC + PL): bb =", world_bbox(s47_objs))

    # S48: NC completo (13.70 m) en Bahía F2 (-74.5, -37.5), grada H=0.80 m -> top Z=14.52 m (< 19.0 m carril grúa)
    build_fab_ring_stand("SF_Stand_S48", col_sf, -74.5, -37.5, r_ring=4.60, h=0.80, mats=[mats_sf["steel_dark"], mats_sf["safety_yellow"]])
    _, s48_objs = spawn_vehicle(
        tpl_ship, "S48", col_sf,
        keep_fn=lambda r: (
            r["base_name"] == "Ship_V3_Root"
            or r["mod_col"] == "SHIP_MOD_07_NC"
        ),
        location=(-74.5, -37.5, 0.82), rot_z_deg=-90.0,
        module_z_offsets={"SHIP_MOD_07_NC_Root": -38.405},
    )
    print("  S48 (Starfactory F2, NC): bb =", world_bbox(s48_objs))

    # S49: NC completo (13.70 m) en Bahía F2 (-19.5, -37.5), grada H=0.80 m -> top Z=14.52 m
    build_fab_ring_stand("SF_Stand_S49", col_sf, -19.5, -37.5, r_ring=4.60, h=0.80, mats=[mats_sf["steel_dark"], mats_sf["safety_yellow"]])
    _, s49_objs = spawn_vehicle(
        tpl_ship, "S49", col_sf,
        keep_fn=lambda r: (
            r["base_name"] == "Ship_V3_Root"
            or r["mod_col"] == "SHIP_MOD_07_NC"
        ),
        location=(-19.5, -37.5, 0.82), rot_z_deg=-90.0,
        module_z_offsets={"SHIP_MOD_07_NC_Root": -38.405},
    )
    print("  S49 (Starfactory F2, NC): bb =", world_bbox(s49_objs))

    # S50 & S51: NC_TIP (Cap + Cursos 04..06 + LOX Header + anillos 03..05 -> Z_local 45.0..52.105, H=7.10 m, R_base=3.60 m)
    NC_TIP_KEEP = {
        "Ship_V3_Root", "SHIP_MOD_07_NC_Root",
        "NC_Cone_Course_04", "NC_Cone_Course_05", "NC_Cone_Course_06", "NC_Nose_Cap",
        "NC_Weld_Level_03", "NC_Weld_Level_04", "NC_Weld_Level_05",
        "NC_Internal_Frame_03", "NC_Internal_Frame_04", "NC_Internal_Frame_05",
        "NC_LOX_Header_Tank",
        "NC_LOX_Header_Strut_1", "NC_LOX_Header_Strut_2", "NC_LOX_Header_Strut_3", "NC_LOX_Header_Strut_4",
    }
    for code, sx in (("S50", 2.5), ("S51", 24.5)):
        build_fab_ring_stand(f"SF_Stand_{code}", col_sf, sx, -37.5, r_ring=3.68, h=1.00, mats=[mats_sf["steel_dark"], mats_sf["safety_yellow"]])
        _, s_objs = spawn_vehicle(
            tpl_ship, code, col_sf,
            keep_fn=lambda r: r["base_name"] in NC_TIP_KEEP,
            location=(sx, -37.5, 1.02), rot_z_deg=-90.0,
            module_z_offsets={"SHIP_MOD_07_NC_Root": -45.00},
        )
        print(f"  {code} (Starfactory F2, NC_TIP): bb =", world_bbox(s_objs))

    # Starship HLS Cabin 1 en Bahía F1 (lado Highway 4, X=+13.5, Y=-59.5, libre de grúas en X=46.5/79.5)
    build_hls_cabin_mockup(col_sf, 13.5, -59.5, mats_sf)
    print("  Starship_HLS_Cabin_1 colocada en Starfactory Bahía F1 (+13.5, -59.5)")

    # 6. Limpiar plantillas temporales (mallas compartidas siguen vinculadas a los vehículos reales)
    cleanup_template(tpl_ship)
    cleanup_template(tpl_booster)
    for blk in (bpy.data.meshes, bpy.data.actions):
        for item in list(blk):
            if item.users == 0:
                blk.remove(item)

    # 6b. Asegurar que TODOS los vehículos (incluidos Ship 40 y Booster 24 en Gigabay) usen el acero 304L actualizado
    upd_steel = upgrade_stainless_materials_in_current_file()
    print(f"\n[STEEL 304L] Materiales actualizados en toda la escena: {len(upd_steel)}")

    # 7. Guardar Starfactory_SpaceX.blend actualizado
    bpy.context.scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=SF_BLEND)
    print(f"\n[SAVE OK] {SF_BLEND} ({os.path.getsize(SF_BLEND) / 1e6:.2f} MB)")

    # 8. Renderizar 6 capturas de auditoría EEVEE (1280x720)
    print("\n[RENDERS] Generando 6 capturas de auditoría EEVEE...")

    # 01: Mega Bay 1 interior mirando por el portón +X hacia B23 (izq), B25 (centro) y B26 (primer plano dcha)
    render_audit_shot(
        os.path.join(CAP_DIR, "01_megabay1_flota_B23_B25_B26.png"),
        cam_loc=MB1_CENTER + Vector((28.0, -5.5, 10.5)),
        target_loc=MB1_CENTER + Vector((-4.0, 2.5, 25.0)),
        lens=17.0,
    )

    # 02: Mega Bay 2 interior mirando por el portón -Y hacia S42 (SW), S44 (NW), S45 (N Center) y S46 (NE Turntable)
    render_audit_shot(
        os.path.join(CAP_DIR, "02_megabay2_flota_S42_S44_S45_S46.png"),
        cam_loc=MB2_CENTER + Vector((3.0, -25.0, 17.0)),
        target_loc=MB2_CENTER + Vector((-1.0, 6.0, 29.0)),
        lens=19.0,
    )

    # 03: Starfactory interior (nave alta SE) mostrando S47, S48, S49, S50, S51 y HLS Cabin 1
    render_audit_shot(
        os.path.join(CAP_DIR, "03_starfactory_interior_S47_S51_HLS.png"),
        cam_loc=(-118.0, -64.0, 11.5),
        target_loc=(-20.0, -42.0, 9.0),
        lens=22.0,
    )

    # 04: Vista exterior del patio Megabays con portones abiertos viendo B23/B25/B26 y S42/S44/S45/S46 dentro
    render_audit_shot(
        os.path.join(CAP_DIR, "04_campus_megabays_gigabay_flota.png"),
        cam_loc=(-102.0, 34.0, 26.0),
        target_loc=(-168.0, 78.0, 29.0),
        lens=21.0,
    )

    # 05: Vista interior Starfactory desde el Este mirando hacia el Oeste (HLS Cabin 1 + S51..S47)
    render_audit_shot(
        os.path.join(CAP_DIR, "05_starfactory_interior_HLS_y_tips.png"),
        cam_loc=(62.0, -64.0, 10.5),
        target_loc=(-10.0, -44.0, 8.5),
        lens=24.0,
    )

    # 06: Encuadre frontal de Mega Bay 2 (mismo ángulo que foto de referencia: escudo térmico hacia afuera y frente abierto!)
    render_audit_shot(
        os.path.join(CAP_DIR, "06_megabay2_frontal_referencia_S45.png"),
        cam_loc=MB2_CENTER + Vector((0.0, -34.0, 24.0)),
        target_loc=MB2_CENTER + Vector((0.0, 11.4, 30.0)),
        lens=26.0,
    )

    print("\n" + "=" * 78)
    print("POBLACIÓN STARBASE COMPLETADA CON ÉXITO.")
    print("=" * 78)


if __name__ == "__main__":
    main()
