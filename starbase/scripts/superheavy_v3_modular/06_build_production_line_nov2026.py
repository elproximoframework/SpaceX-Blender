# -*- coding: utf-8 -*-
"""
Genera la escena 3D completa de la Línea de Producción de Starbase (estado 21 Nov 2026,
basado en la infografía de The Ring Watchers) en Blender 5.1.2:
  - 5 Super Heavy Boosters V3: Booster 22 .. Booster 26 (fila en Y = +85 m)
  - 17 Starship Upper Stages V3: Ship 40, Ship 42 .. Ship 57 (fila en Y = 0 m)
Usa instanciado ligero (shared mesh data-blocks) desde starship_full_stack_v3_modular.blend,
asignando materiales reales 304L/TPS/Raptor 3 a las partes construidas y material fantasma
blanco translúcido (OBJECT-linked material override) a las secciones pendientes ("not stacked").
Incluye etiquetas 3D, pedestales de estado y 5 cámaras de presentación/auditoría.
"""
import math
import os
import bpy
import bmesh
from mathutils import Vector, Matrix

SRC_FULLSTACK = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\starship_full_stack_v3_modular.blend"
OUT_BLEND     = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\starbase_production_line_nov2026.blend"
RENDER_DIR    = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\data\dossiers\production_line_nov2026\renders"
os.makedirs(RENDER_DIR, exist_ok=True)

# 1. Abrir el Full Stack V3 como plantilla maestra en Frame 1 (todo ensamblado)
bpy.ops.wm.open_mainfile(filepath=SRC_FULLSTACK)
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE'
scene.frame_start = 1
scene.frame_end = 1
scene.frame_set(1)

# Limpiar animaciones heredadas para fijar la pose ensamblada limpia
for ob in bpy.data.objects:
    ob.animation_data_clear()

# Referencias a las dos raices maestras (las ocultaremos como plantilla al terminar)
tpl_booster = bpy.data.objects["Booster_V3_Root"]
tpl_ship    = bpy.data.objects["Ship_V3_Root"]
# Colocar tpl_ship en Z=0 local para facilitar el clonado limpio en la fila de Ships
tpl_ship.parent = None
tpl_ship.location = (0.0, 0.0, 0.0)
tpl_booster.parent = None
tpl_booster.location = (0.0, 0.0, 0.0)
bpy.context.view_layer.update()

# 2. Crear materiales especiales de presentacion (Ghost blanco translucido + pedestales + etiquetas)
def make_ghost_mat():
    m = bpy.data.materials.new("PROD_Ghost_Pending_White")
    m.use_nodes = True
    bsdf = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    bsdf.inputs["Base Color"].default_value = (0.86, 0.89, 0.94, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.05
    bsdf.inputs["Roughness"].default_value = 0.55
    if "Alpha" in bsdf.inputs:
        bsdf.inputs["Alpha"].default_value = 0.24
    if "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (0.75, 0.80, 0.88, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 0.22
    m.blend_method = 'BLEND' if hasattr(m, "blend_method") else 'HASHED'
    return m

def make_simple_mat(name, rgba, metallic=0.1, roughness=0.45, emit_str=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    bsdf.inputs["Base Color"].default_value = rgba
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emit_str > 0 and "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = rgba
        bsdf.inputs["Emission Strength"].default_value = emit_str
    return m

mat_ghost        = make_ghost_mat()
mat_bar_booster  = make_simple_mat("PROD_Bar_Booster", (0.88, 0.36, 0.24, 1.0), metallic=0.2, roughness=0.35, emit_str=0.15)
mat_bar_ship     = make_simple_mat("PROD_Bar_Ship",    (0.18, 0.42, 0.86, 1.0), metallic=0.2, roughness=0.35, emit_str=0.15)
mat_text_white   = make_simple_mat("PROD_Text_White",  (0.95, 0.97, 1.00, 1.0), metallic=0.0, roughness=0.30, emit_str=0.65)
mat_text_sub     = make_simple_mat("PROD_Text_Sub",    (0.75, 0.82, 0.92, 1.0), metallic=0.0, roughness=0.35, emit_str=0.35)
mat_text_badge   = make_simple_mat("PROD_Text_Badge",  (0.98, 0.78, 0.28, 1.0), metallic=0.0, roughness=0.30, emit_str=0.55)
mat_floor        = make_simple_mat("PROD_Studio_Floor",(0.07, 0.08, 0.11, 1.0), metallic=0.25, roughness=0.65)

# 3. Funcion de clonado ligero (instanciado de mallas!) con clasificacion Built vs Ghost por objeto
def get_coll(name, parent=None):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        (parent or scene.collection).children.link(c)
    return c

prod_root_coll    = get_coll("00_PRODUCTION_LINE_NOV2026")
boosters_coll     = get_coll("01_BOOSTER_PRODUCTION_LINE", prod_root_coll)
ships_coll        = get_coll("02_SHIP_PRODUCTION_LINE", prod_root_coll)
ghost_global_coll = get_coll("03_ALL_PENDING_GHOST_PARTS", prod_root_coll)
labels_coll       = get_coll("04_LABELS_AND_PEDESTALS", prod_root_coll)

def clone_vehicle(template_root, prefix, world_loc, target_coll, is_built_fn):
    """Clona toda la jerarquia bajo template_root compartiendo mesh data-blocks (muy ligero!).
    Aplica mat_ghost a nivel de OBJECT slot cuando is_built_fn(orig_obj_name, ancestor_names) devuelve False."""
    old_to_new = {}
    built_cnt = 0
    ghost_cnt = 0

    def walk(orig, parent_new, anc_names):
        nonlocal built_cnt, ghost_cnt
        cur_anc = anc_names + [orig.name]
        # Compartir mesh data-block (linked duplicate!)
        new_ob = bpy.data.objects.new(f"{prefix}__{orig.name}", orig.data)
        new_ob.matrix_local = orig.matrix_local.copy()
        if orig.type == 'EMPTY':
            new_ob.empty_display_type = orig.empty_display_type
            new_ob.empty_display_size = orig.empty_display_size

        is_built = True
        if orig.type == 'MESH':
            is_built = is_built_fn(orig.name, cur_anc)
            if is_built:
                built_cnt += 1
                target_coll.objects.link(new_ob)
            else:
                ghost_cnt += 1
                # Vincular en la coleccion del vehiculo Y en la coleccion global de fantasmas para control facil
                target_coll.objects.link(new_ob)
                ghost_global_coll.objects.link(new_ob)
                # Override de material por OBJETO sin afectar al mesh data-block compartido!
                if len(new_ob.material_slots) == 0:
                    new_ob.data.materials.append(mat_ghost)
                for sl in new_ob.material_slots:
                    sl.link = 'OBJECT'
                    sl.material = mat_ghost
        else:
            target_coll.objects.link(new_ob)

        if parent_new is not None:
            new_ob.parent = parent_new
        old_to_new[orig] = new_ob
        for ch in orig.children:
            walk(ch, new_ob, cur_anc)

    walk(template_root, None, [])
    v_root = old_to_new[template_root]
    v_root.location = world_loc
    return v_root, built_cnt, ghost_cnt


def add_3d_label(name, text, loc, size, mat, rot_x_deg=90.0):
    fc = bpy.data.curves.new(f"{name}_Curve", type='FONT')
    fc.body = text
    fc.align_x = 'CENTER'
    fc.align_y = 'TOP'
    fc.size = size
    fc.extrude = 0.06
    ob = bpy.data.objects.new(name, fc)
    ob.location = loc
    ob.rotation_euler = (math.radians(rot_x_deg), 0.0, 0.0)
    ob.data.materials.append(mat)
    labels_coll.objects.link(ob)
    return ob


def add_box(name, center, dims, mat, coll):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation(center) @ Matrix.Diagonal((dims[0], dims[1], dims[2], 1.0)))
    me = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.data.materials.append(mat)
    coll.objects.link(ob)
    return ob


# ------------------------------------------------------------------ 4. REGLAS DE ESTADO DE CONSTRUCCION (21 NOV 2026)
def booster_rule(state_name):
    """Devuelve True si una pieza del Booster esta construida segun la grafica de Ring Watchers."""
    def check(nm, ancs):
        joined = " ".join(ancs)
        is_raptor = ("Booster_R3_" in joined)
        is_aft    = ("BOOSTER_MOD_01_AFT_Root" in ancs and not is_raptor)
        is_lox1   = ("BOOSTER_MOD_02_LOX_LOW_Root" in ancs)
        is_lox2   = ("BOOSTER_MOD_03_LOX_MID_Root" in ancs)
        is_lox3   = ("BOOSTER_MOD_04_LOX_UP_Root" in ancs)
        is_com    = ("BOOSTER_MOD_05_COM_Root" in ancs)
        is_ch4    = ("BOOSTER_MOD_06_CH4_Root" in ancs)
        is_fwd    = ("BOOSTER_MOD_07_FWD_Root" in ancs)
        is_hsr    = ("BOOSTER_MOD_08_HSR_Root" in ancs)

        if state_name == "full_with_engines":
            return True
        if state_name == "full_no_engines":
            return not is_raptor
        if state_name == "b25_nov30_aft_lox_com_top":
            # Booster 25 (30 Nov 2026): AFT + LOX + Common construidos abajo, y CH4 sup (BM_Ring_05..09) + FWD (sin Grid Fins) + HSR arriba;
            # quedan en fantasma: tramo inferior CH4 (hueco blanco sobre Common), 3 Grid Fins y 33 Raptor 3!
            is_gridfin = ("Booster_GridFin_" in joined)
            if is_raptor or is_gridfin:
                return False
            if is_aft or is_lox1 or is_lox2 or is_lox3 or is_com or is_fwd or is_hsr:
                return True
            if is_ch4:
                return any(k in nm for k in ("BM_Ring_05", "BM_Ring_06", "BM_Ring_07", "BM_Ring_08", "BM_Ring_09",
                                             "BM_Weld_05", "BM_Weld_06", "BM_Weld_07", "BM_Weld_08",
                                             "BM_CH4_Slosh_Baffle_2"))
            return False
        if state_name == "lox_and_common_only":
            return (is_lox1 or is_lox2 or is_lox3 or is_com)
        if state_name == "ghost_all":
            return False
        return False
    return check


def ship_rule(state_name):
    """Devuelve True si una pieza de la Ship esta construida segun la grafica de Ring Watchers."""
    def check(nm, ancs):
        joined = " ".join(ancs)
        is_raptor   = ("Ship_Raptor3_" in joined)
        is_aft_flap = ("Ship_Aft_Flap_" in joined)
        is_fwd_flap = ("Ship_Fwd_Flap_" in joined)
        is_ax = ("SHIP_MOD_01_AX_Root" in ancs and not is_raptor and not is_aft_flap)
        is_a3 = ("SHIP_MOD_02_A3_Root" in ancs)
        is_a2 = ("SHIP_MOD_03_A2_Root" in ancs)
        is_cx = ("SHIP_MOD_04_CX_Root" in ancs)
        is_fx = ("SHIP_MOD_05_FX_Root" in ancs)
        is_pl = ("SHIP_MOD_06_PL_Root" in ancs)
        is_nc = ("SHIP_MOD_07_NC_Root" in ancs and not is_fwd_flap)

        if state_name == "full_with_engines":
            return True
        if state_name == "full_no_engines":
            return not is_raptor
        if state_name == "s46_nov30_all_except_ax":
            # Ship 46 (30 Nov 2026): NC + Forward Flaps + PL:3 + FX:4 + CX:3 + A2:3 + A3:4 construidos;
            # solo quedan en fantasma AX:4 (Aft Skirt), 2 Aft Flaps y 6 Raptor 3!
            return (is_nc or is_fwd_flap or is_pl or is_fx or is_cx or is_a2 or is_a3)
        if state_name == "nc_pl_fx_and_fwd_flaps":
            return (is_nc or is_fwd_flap or is_pl or is_fx)
        if state_name == "nc_only":
            # Ships 47, 48, 49: Nosecone completo construido (sin Forward Flaps ni barriles debajo)
            return is_nc
        if state_name == "nc_tip_only":
            # Ships 50, 51: Solo parte superior del Nosecone (Cap + niveles conicos 04..06 + LOX Header)
            if not is_nc:
                return False
            return any(k in nm for k in ("NC_Nose_Cap", "NC_Cone_Course_04", "NC_Cone_Course_05",
                                         "NC_Cone_Course_06", "NC_LOX_Header", "NC_Weld_Level_04", "NC_Weld_Level_05"))
        if state_name == "ghost_all":
            return False
        return False
    return check


# ------------------------------------------------------------------ 5. GENERAR FILA DE 5 BOOSTERS (Y = +85 m) — 30 NOV 2026
Y_BOOSTERS = 85.0
booster_specs = [
    ("Booster_22", "BOOSTER 22", "Gulf of Mexico", "2x Cryo · 1x SF · 1x Flight", "full_with_engines",        -52.0),
    ("Booster_23", "BOOSTER 23", "Mega Bay 1",     "1x Cryo",                     "full_no_engines",          -26.0),
    ("Booster_24", "BOOSTER 24", "Mega Bay 1",     "1x Cryo",                     "full_no_engines",            0.0),
    ("Booster_25", "BOOSTER 25", "Mega Bay 1",     "AFT+LOX+COM · Top CH4+HSR",   "b25_nov30_aft_lox_com_top", 26.0),
    ("Booster_26", "BOOSTER 26", "Planned",        "Not stacked",                 "ghost_all",                 52.0),
]

for bid, title, loc_txt, badge_txt, state, xpos in booster_specs:
    vc = get_coll(bid, boosters_coll)
    _, bc, gc = clone_vehicle(tpl_booster, bid, (xpos, Y_BOOSTERS, 0.0), vc, booster_rule(state))
    add_3d_label(f"Lbl_{bid}_Title", title,     (xpos, Y_BOOSTERS - 6.2, -2.2), 2.5, mat_text_white)
    add_3d_label(f"Lbl_{bid}_Loc",   loc_txt,   (xpos, Y_BOOSTERS - 6.2, -5.4), 1.6, mat_text_sub)
    add_3d_label(f"Lbl_{bid}_Badge", badge_txt, (xpos, Y_BOOSTERS - 6.2, -7.8), 1.25, mat_text_badge)
    print(f"  {bid:12s} @ X={xpos:6.1f} | built={bc:3d}, ghost={gc:3d}")

# Barra/pedestal estilizado bajo la fila de Boosters
add_box("Pedestal_Bar_Boosters", (0.0, Y_BOOSTERS, -1.2), (130.0, 11.0, 1.4), mat_bar_booster, labels_coll)
add_3d_label("Header_Booster_Line", "BOOSTER PRODUCTION · NOV 30, 2026", (0.0, Y_BOOSTERS - 2.0, 82.0), 4.6, mat_text_white)

# ------------------------------------------------------------------ 6. GENERAR FILA DE 17 SHIPS (Y = 0 m) — 30 NOV 2026
Y_SHIPS = 0.0
ship_specs = [
    ("Ship_40", "SHIP 40", "Giga Bay",    "2x Cryo · 2x SF · 1x Flight", "full_with_engines"),
    ("Ship_42", "SHIP 42", "Mega Bay 2",  "3x Cryo · 2x SF · 1x Flight", "full_with_engines"),
    ("Ship_43", "SHIP 43", "Mega Bay 2",  "2x Cryo",                     "full_no_engines"),
    ("Ship_44", "SHIP 44", "Mega Bay 2",  "3x Cryo",                     "full_no_engines"),
    ("Ship_45", "SHIP 45", "Mega Bay 2",  "Stacked",                     "full_no_engines"),
    ("Ship_46", "SHIP 46", "Mega Bay 2",  "Stacking (Aft pending)",      "s46_nov30_all_except_ax"),
    ("Ship_47", "SHIP 47", "Starfactory", "Nosecone",                    "nc_only"),
    ("Ship_48", "SHIP 48", "Starfactory", "Nosecone",                    "nc_only"),
    ("Ship_49", "SHIP 49", "Starfactory", "Nosecone",                    "nc_only"),
    ("Ship_50", "SHIP 50", "Starfactory", "Nosecone Tip",                "nc_tip_only"),
    ("Ship_51", "SHIP 51", "Starfactory", "Nosecone Tip",                "nc_tip_only"),
    ("Ship_52", "SHIP 52", "Planned",     "Not stacked",                 "ghost_all"),
    ("Ship_53", "SHIP 53", "Planned",     "Not stacked",                 "ghost_all"),
    ("Ship_54", "SHIP 54", "Planned",     "Not stacked",                 "ghost_all"),
    ("Ship_55", "SHIP 55", "Planned",     "Not stacked",                 "ghost_all"),
    ("Ship_56", "SHIP 56", "Planned",     "Not stacked",                 "ghost_all"),
    ("Ship_57", "SHIP 57", "Planned",     "Not stacked",                 "ghost_all"),
]

SHIP_SPACING = 18.5
x0_ship = -0.5 * (len(ship_specs) - 1) * SHIP_SPACING  # -148.0 m .. +148.0 m

for idx, (sid, title, loc_txt, badge_txt, state) in enumerate(ship_specs):
    xpos = x0_ship + idx * SHIP_SPACING
    vc = get_coll(sid, ships_coll)
    _, bc, gc = clone_vehicle(tpl_ship, sid, (xpos, Y_SHIPS, 0.0), vc, ship_rule(state))
    add_3d_label(f"Lbl_{sid}_Title", title,     (xpos, Y_SHIPS - 6.2, -2.0), 2.3, mat_text_white)
    add_3d_label(f"Lbl_{sid}_Loc",   loc_txt,   (xpos, Y_SHIPS - 6.2, -5.0), 1.5, mat_text_sub)
    add_3d_label(f"Lbl_{sid}_Badge", badge_txt, (xpos, Y_SHIPS - 6.2, -7.2), 1.15, mat_text_badge)
    print(f"  {sid:12s} @ X={xpos:6.1f} | built={bc:3d}, ghost={gc:3d}")

add_box("Pedestal_Bar_Ships", (0.0, Y_SHIPS, -1.2), (len(ship_specs) * SHIP_SPACING + 12.0, 11.0, 1.4), mat_bar_ship, labels_coll)
add_3d_label("Header_Ship_Line", "STARSHIP PRODUCTION · NOV 30, 2026", (0.0, Y_SHIPS - 2.0, 61.0), 5.2, mat_text_white)

# ------------------------------------------------------------------ 7. OCULTAR PLANTILLAS ORIGINALES (sin borrar data-blocks!)
for cname in ("00_ASSET_LIBRARY", "01_SHIP_V3_MODULAR", "02_BOOSTER_V3_MODULAR", "03_FULL_STACK_CONTROL"):
    c = bpy.data.collections.get(cname)
    if c:
        c.hide_viewport = True
        c.hide_render = True

# ------------------------------------------------------------------ 8. ESTUDIO, ILUMINACION Y 5 CAMARAS DE AUDITORIA
studio_coll = bpy.data.collections.get("99_STUDIO_CAMERAS_LIGHTS") or get_coll("99_STUDIO_CAMERAS_LIGHTS")

# Limpiar camaras antiguas para dejar solo las camaras limpias de la linea de produccion
for o in list(studio_coll.objects):
    if o.type == 'CAMERA':
        bpy.data.objects.remove(o, do_unlink=True)

# Fondo degradado espacial oscuro elegante
if scene.world and scene.world.use_nodes:
    bg = next((n for n in scene.world.node_tree.nodes if n.type == 'BACKGROUND'), None)
    if bg:
        bg.inputs["Color"].default_value = (0.075, 0.095, 0.135, 1.0)
        bg.inputs["Strength"].default_value = 1.10

def make_cam(name, loc, target, lens=38.0, ortho_scale=None, clip_end=2000.0):
    cd = bpy.data.cameras.new(name)
    cd.clip_end = clip_end
    if ortho_scale is not None:
        cd.type = 'ORTHO'
        cd.ortho_scale = ortho_scale
    else:
        cd.lens = lens
    co = bpy.data.objects.new(name, cd)
    co.location = loc
    co.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    studio_coll.objects.link(co)
    return co

# Cam 1: Linea limpia de 5 Boosters (camara en Y=+22 m, ENTRE las Ships y los Boosters -> 0 solapamiento!)
cam_boosters    = make_cam("Cam_01_Booster_Production_Line",  (  0.0, Y_BOOSTERS - 60.0,  37.0), (  0.0, Y_BOOSTERS, 37.0), ortho_scale=178.0)
# Cam 2: Linea completa de 17 Starships (clip_end=175 m desde Y=-140 -> corta en Y=+35 m, ocultando los Boosters detras!)
cam_ships_full  = make_cam("Cam_02_Starship_Production_Full", (  0.0, Y_SHIPS - 140.0,    26.0), (  0.0, Y_SHIPS,    26.0), ortho_scale=342.0, clip_end=175.0)
# Cam 3: Primer plano naves activas (Ship 40 -> Ship 51, clip_end=175 m -> 100% limpio sin Boosters detras!)
cam_ships_act   = make_cam("Cam_03_Starship_Active_S40_S51",  (-46.0, Y_SHIPS - 140.0,    26.0), (-46.0, Y_SHIPS,    26.0), ortho_scale=238.0, clip_end=175.0)
# Cam 4: Vista 3D perspectiva heroica de los 5 Boosters (en Y=+16 m -> delante de los Boosters y detras de las Ships!)
cam_boost_3d    = make_cam("Cam_04_Booster_Line_3D_Angle",    (-72.0, Y_BOOSTERS - 70.0,  32.0), (  0.0, Y_BOOSTERS, 35.0), lens=28.0)
# Cam 5: Gran Panorama 3D aereo de toda la flota (5 Boosters + 17 Ships de S40 a S57 enteras sin recortes!)
cam_panorama    = make_cam("Cam_05_Full_Fleet_3D_Panorama",   (-165.0,-230.0,            138.0), ( -4.0, 34.0,       22.0), lens=26.0)

scene.camera = cam_panorama
scene.render.image_settings.file_format = 'PNG'

# Guardar archivo maestro .blend
bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
print("GUARDADO LINEA DE PRODUCCION:", OUT_BLEND)

# 9. Renderizar las 5 vistas de auditoria
shots = [
    (cam_boosters,   1920, 1080, "01_booster_production_line_nov2026.png"),
    (cam_ships_full, 2400,  840, "02_starship_production_line_full_s40_s57.png"),
    (cam_ships_act,  1920,  960, "03_starship_active_fleet_s40_s51.png"),
    (cam_boost_3d,   1920, 1080, "04_booster_line_3d_perspective.png"),
    (cam_panorama,   1920, 1080, "05_starbase_full_fleet_22vehicles_panorama.png"),
]
for cam, rx, ry, fname in shots:
    scene.camera = cam
    scene.render.resolution_x = rx
    scene.render.resolution_y = ry
    scene.render.filepath = os.path.join(RENDER_DIR, fname)
    bpy.ops.render.render(write_still=True)
    print("RENDERED:", fname)

scene.camera = cam_panorama
scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
print("PRODUCTION LINE BUILD COMPLETADO AL 100%.")
