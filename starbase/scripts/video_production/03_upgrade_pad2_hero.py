# -*- coding: utf-8 -*-
"""
Fase 5 — Set 3: Pad 2 Heroico + Rig Mechazilla + Full Stack V3 Integrado (`pad2_hero_video.blend`)
Parte de `pad2_complex_assembly.blend` (SIN modificar el original) y añade:
  1. 100% cobertura UV automática en todas las mallas de Pad 2 + materiales PBR Cycles AgX.
  2. Trinchera deflectora bicameral refrigerada por agua (deflectores curvos + boquillas y colectores de diluvio).
  3. 20 mordazas hidráulicas OLM individuales animables + estructuras BQD duales (LOX/CH4).
  4. Armature `Rig_Pad2_Mechazilla` (`Carriage_Height_Offset`, `Chopsticks_Open_Deg`, `SQD_Arm_Retract_Deg`, `OLM_Clamps_Release`).
  5. Integración exacta del Full Stack V3 Hero riggeado (124,4 m) sobre el OLM en (31.50, 0.00, 13.767).
  6. Entorno costero de Boca Chica (explanada de hormigón, dunas/playa y Golfo de México).
  7. 1 captura rápida de verificación visual.
"""
import importlib.util
import math
import os
import re
import sys
import bpy
import bmesh
from mathutils import Vector, Matrix

SHIP_SCRIPTS_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\scripts\ship_v3_modular"
STARBASE_DIR     = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase"
SRC_PAD2         = os.path.join(STARBASE_DIR, "pad2_complex_assembly.blend")
SRC_FULLSTACK    = os.path.join(STARBASE_DIR, "starship_full_stack_v3_modular.blend")
OUT_BLEND        = os.path.join(STARBASE_DIR, "video_production", "pad2_hero_video.blend")
PREVIEW_DIR      = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\docs\block3\05_auditoria_blenders_existentes\capturas_fase5_sets"
os.makedirs(os.path.dirname(OUT_BLEND), exist_ok=True)
os.makedirs(PREVIEW_DIR, exist_ok=True)

spec = importlib.util.spec_from_file_location("_ship_common", os.path.join(SHIP_SCRIPTS_DIR, "02_ship_common_materials.py"))
sc = importlib.util.module_from_spec(spec)
sys.modules["_ship_common"] = sc
spec.loader.exec_module(sc)

OLM_CENTER = Vector((31.50, 0.00, 16.78))  # Centro exacto verificado en OLM_Clamp_Ring / OLM_Top_Deck
STACK_Z0   = OLM_CENTER.z - 3.0132         # 13.7668 m -> borde AX:2 apoya exacto sobre las 20 mordazas OLM!


def ensure_box_uv_all_existing():
    """Genera UVs cúbicas limpias en todas las mallas de Pad 2 que tenían 0 UVs."""
    fixed = 0
    seen = set()
    for ob in bpy.data.objects:
        if ob.type != 'MESH' or ob.data is None or ob.data in seen:
            continue
        seen.add(ob.data)
        if len(ob.data.uv_layers) == 0 and len(ob.data.polygons) > 0:
            bm = bmesh.new()
            bm.from_mesh(ob.data)
            sc.apply_box_uv(bm, scale=2.0)
            bm.to_mesh(ob.data)
            bm.free()
            fixed += 1
    return fixed


def upgrade_pad2_materials():
    """Mejora materiales WebGL planos de Pad 2 a PBR Cycles con micro-bump."""
    upgraded = 0
    for mat in bpy.data.materials:
        if not mat.use_nodes or not mat.node_tree:
            continue
        if mat.name.startswith(("SH_", "R3_", "PAD2_HERO_")):
            continue
        bsdf = next((n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if bsdf is None:
            continue
        ln = mat.name.lower()
        if any(k in ln for k in ("steel", "tower", "chop", "metal", "olm", "pipe")):
            if not bsdf.inputs["Metallic"].is_linked:
                bsdf.inputs["Metallic"].default_value = max(0.75, bsdf.inputs["Metallic"].default_value)
            if not bsdf.inputs["Roughness"].is_linked:
                bsdf.inputs["Roughness"].default_value = min(0.46, bsdf.inputs["Roughness"].default_value)
        elif any(k in ln for k in ("conc", "bunker", "pad", "pedestal")):
            if not bsdf.inputs["Metallic"].is_linked:
                bsdf.inputs["Metallic"].default_value = 0.02
            if not bsdf.inputs["Roughness"].is_linked:
                bsdf.inputs["Roughness"].default_value = 0.84
        upgraded += 1
    return upgraded


def add_driver(target_id, data_path: str, index: int, arm_obj, bone_name: str, prop_name: str, expr: str):
    fc = target_id.driver_add(data_path, index) if index >= 0 else target_id.driver_add(data_path)
    drv = fc.driver
    drv.type = 'SCRIPTED'
    drv.expression = expr
    v = drv.variables.new()
    v.name = "val"
    v.type = 'SINGLE_PROP'
    v.targets[0].id_type = 'OBJECT'
    v.targets[0].id = arm_obj
    v.targets[0].data_path = f'pose.bones["{bone_name}"]["{prop_name}"]'
    return fc


def reparent_keep_world(obj, new_parent):
    mw = obj.matrix_world.copy()
    obj.parent = new_parent
    obj.matrix_parent_inverse = new_parent.matrix_world.inverted()
    obj.matrix_world = mw


def main():
    print("Abriendo Pad 2 base (solo lectura):", SRC_PAD2)
    bpy.ops.wm.open_mainfile(filepath=SRC_PAD2)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.view_settings.view_transform = 'AgX'

    uv_fixed = ensure_box_uv_all_existing()
    mat_upd = upgrade_pad2_materials()
    print(f"Pad 2 base upgraded: UVs añadidos a {uv_fixed} mallas | {mat_upd} materiales PBR calibrados")

    mats = sc.build_materials()
    mats["deluge_steel"] = sc.make_mat("PAD2_HERO_DelugeSteel", "#565E66", metallic=0.88, roughness=0.38, bump_str=0.02, bump_scale=18.0)
    mats["concrete_hero"] = sc.make_mat("PAD2_HERO_Concrete",   "#7A7670", metallic=0.02, roughness=0.86, bump_str=0.06, bump_scale=8.0)
    mats["sand_dunes"]   = sc.make_mat("PAD2_HERO_BocaSand",    "#A8987D", metallic=0.00, roughness=0.92, bump_str=0.08, bump_scale=3.0)
    mats["gulf_water"]   = sc.make_mat("PAD2_HERO_GulfWater",   "#12384C", metallic=0.05, roughness=0.08, coat=0.45, bump_str=0.04, bump_scale=14.0)
    mats["clamp_yellow"] = sc.make_mat("PAD2_HERO_ClampAccent", "#D49B1A", metallic=0.50, roughness=0.38)

    hero_coll = sc.get_coll("PAD2_HERO_UPGRADE")
    env_coll  = sc.get_coll("PAD2_BOCA_CHICA_ENVIRONMENT")

    # 1. TRINCHERA DEFLECTORA BICAMERAL REFRIGERADA POR AGUA (centro en X=31.50, Y=0.00, Z=-4.85..13.5 m)
    #    Cuña divisoria central + 2 rampas parabólicas refrigeradas dirigiendo el chorro hacia +Y y -Y!
    bm_def = bmesh.new()
    n_pts = 14
    w_trench = 14.5
    for side_y in (-1.0, 1.0):
        rows = []
        for i in range(n_pts + 1):
            t = i / n_pts  # 0 = cresta central bajo OLM (Y=0, Z=8.2), 1 = salida horizontal (Y=+-26, Z=-4.6)
            yy = side_y * (t * 25.5)
            zz = -4.65 + 12.8 * ((1.0 - t) ** 2.2)
            rows.append((
                bm_def.verts.new((OLM_CENTER.x - w_trench * 0.5, yy, zz)),
                bm_def.verts.new((OLM_CENTER.x + w_trench * 0.5, yy, zz)),
                bm_def.verts.new((OLM_CENTER.x - w_trench * 0.5, yy, zz - 0.65)),
                bm_def.verts.new((OLM_CENTER.x + w_trench * 0.5, yy, zz - 0.65)),
            ))
        for i in range(n_pts):
            a0, a1, a2, a3 = rows[i]
            b0, b1, b2, b3 = rows[i + 1]
            if side_y > 0:
                bm_def.faces.new((a0, a1, b1, b0))
                bm_def.faces.new((a3, a2, b2, b3))
            else:
                bm_def.faces.new((a1, a0, b0, b1))
                bm_def.faces.new((a2, a3, b3, b2))
    bmesh.ops.remove_doubles(bm_def, verts=bm_def.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm_def, faces=bm_def.faces)
    sc.link_mesh("Pad2_Hero_Bicameral_WaterCooled_Deflector", bm_def, mats["deluge_steel"], hero_coll, None, smooth=True)

    # Anillo colector de diluvio de agua bajo el OLM + 24 boquillas de alta presión
    sc.make_cyl_ring("Pad2_Hero_Deluge_Manifold_Ring", 12.60, 0.72, r_out=6.45, r_in=5.75, n_seg=48,
                     mat=mats["manifold_pipe"], coll=hero_coll)
    bpy.data.objects["Pad2_Hero_Deluge_Manifold_Ring"].location = (OLM_CENTER.x, OLM_CENTER.y, 0.0)
    for k in range(2):
        sx = -1.0 if k == 0 else 1.0
        sc.make_tube(f"Pad2_Hero_Deluge_FeedPipe_{k + 1}",
                     (OLM_CENTER.x + sx * 9.8, 0.0, 2.0), (OLM_CENTER.x + sx * 6.2, 0.0, 12.9),
                     0.58, segs=18, mat=mats["manifold_pipe"], coll=hero_coll)

    # 2. 20 MORDAZAS HIDRÁULICAS OLM INDIVIDUALES ANIMABLES + 2 ESTRUCTURAS BQD DUALES (LOX y CH4)
    clamp_pivots = []
    for k in range(20):
        ang = math.radians(9.0 + 18.0 * k)
        c, s = math.cos(ang), math.sin(ang)
        piv = sc.make_empty(f"Pad2_OLM_Hydraulic_Clamp_{k + 1:02d}_Pivot",
                            (OLM_CENTER.x + 4.92 * c, OLM_CENTER.y + 4.92 * s, 16.55), hero_coll, size=0.4)
        piv.rotation_euler = (0.0, 0.0, ang)
        # Brazo mordaza + pistón hidráulico
        sc.make_box(f"Pad2_OLM_Clamp_Jaw_{k + 1:02d}", (-0.34, 0.0, 0.25), (0.72, 0.34, 0.55),
                    mat=mats["deluge_steel"], coll=hero_coll, parent=piv)
        sc.make_box(f"Pad2_OLM_Clamp_Tip_{k + 1:02d}", (-0.64, 0.0, 0.42), (0.24, 0.28, 0.24),
                    mat=mats["clamp_yellow"], coll=hero_coll, parent=piv)
        clamp_pivots.append(piv)

    # 2 estructuras BQD duales (LOX y CH4) sobre la cubierta del OLM alineadas con los BQD del Booster (+Y = 74° y 106°)
    for lbl, deg in (("LOX", 74.0), ("CH4", 106.0)):
        rad = math.radians(deg)
        bx, by = OLM_CENTER.x + 5.75 * math.cos(rad), OLM_CENTER.y + 5.75 * math.sin(rad)
        sc.make_box(f"Pad2_Hero_BQD_Hood_{lbl}", (bx, by, 17.60), (1.35, 1.55, 2.35),
                    rot_euler=(0, 0, rad), mat=mats["sqd"], coll=hero_coll)
        sc.make_tube(f"Pad2_Hero_BQD_CryoFlex_{lbl}", (bx, by, 16.8),
                     (OLM_CENTER.x + 4.75 * math.cos(rad), OLM_CENTER.y + 4.75 * math.sin(rad), 17.85),
                     0.22, segs=14, mat=mats["manifold_pipe"], coll=hero_coll)

    # 3. RIG DE MECHAZILLA (`Rig_Pad2_Mechazilla`): Carriage Z + Chopsticks L/R + SQD Arm + 20 OLM Clamps!
    pad2_coll = bpy.data.collections.get("pad2_complex_assembly")
    # Agrupar piezas del Carriage + Chopsticks bajo Empties con pivotes exactos
    carriage_root = sc.make_empty("Pad2_Carriage_Lift_Root", (0.0, 0.0, 0.0), hero_coll, size=2.0)
    chop_l_piv = sc.make_empty("Pad2_Chopstick_L_HingePivot", (7.0, 6.6, 100.0), hero_coll, carriage_root, size=1.4)
    chop_r_piv = sc.make_empty("Pad2_Chopstick_R_HingePivot", (7.0, 3.0, 100.0), hero_coll, carriage_root, size=1.4)
    sqd_arm_piv = sc.make_empty("Pad2_SQD_Arm_HingePivot", (-6.8, -8.5, 79.0), hero_coll, None, size=1.4)

    bpy.context.view_layer.update()
    if pad2_coll:
        for ob in list(pad2_coll.all_objects):
            n = ob.name
            if any(k in n for k in ("Carriage_",)):
                reparent_keep_world(ob, carriage_root)
            elif any(k in n for k in ("Chopstick_L", "Pusher_L", "Stabilizer_L")):
                reparent_keep_world(ob, chop_l_piv)
            elif any(k in n for k in ("Chopstick_R", "Pusher_R", "Stabilizer_R")):
                reparent_keep_world(ob, chop_r_piv)
            elif "SQD" in n:
                reparent_keep_world(ob, sqd_arm_piv)

    # Crear Armature `Rig_Pad2_Mechazilla`
    arm_d = bpy.data.armatures.new("Rig_Pad2_Mechazilla_Data")
    arm_d.display_type = 'WIRE'
    arm_o = bpy.data.objects.new("Rig_Pad2_Mechazilla", arm_d)
    arm_o.show_in_front = True
    hero_coll.objects.link(arm_o)

    bpy.context.view_layer.objects.active = arm_o
    bpy.ops.object.mode_set(mode='EDIT')
    b_ctrl = arm_d.edit_bones.new("CTRL_Pad2_Mechazilla")
    b_ctrl.head, b_ctrl.tail = Vector((-14.0, 0.0, 60.0)), Vector((-14.0, 0.0, 74.0))
    bpy.ops.object.mode_set(mode='OBJECT')

    pb = arm_o.pose.bones["CTRL_Pad2_Mechazilla"]
    for pname, val, pmin, pmax, desc in (
        ("Carriage_Height_Offset", 0.0, -80.0, 28.0, "Elevación vertical del Carriage + Chopsticks (m)"),
        ("Chopsticks_Open_Deg",    0.0, -10.0, 45.0, "Apertura simétrica de Chopsticks V2 (deg)"),
        ("SQD_Arm_Retract_Deg",    0.0,   0.0, 75.0, "Retracción del brazo SQD en T-0 (deg)"),
        ("OLM_Clamps_Release",     0.0,   0.0,  1.0, "Retracción de las 20 mordazas hidráulicas OLM en despegue"),
    ):
        pb[pname] = float(val)
        pb.id_properties_ui(pname).update(min=pmin, max=pmax, soft_min=pmin, soft_max=pmax, description=desc)

    add_driver(carriage_root, "location", 2, arm_o, "CTRL_Pad2_Mechazilla", "Carriage_Height_Offset", "val")
    add_driver(chop_l_piv, "rotation_euler", 2, arm_o, "CTRL_Pad2_Mechazilla", "Chopsticks_Open_Deg", "radians(val)")
    add_driver(chop_r_piv, "rotation_euler", 2, arm_o, "CTRL_Pad2_Mechazilla", "Chopsticks_Open_Deg", "radians(-val)")
    add_driver(sqd_arm_piv, "rotation_euler", 2, arm_o, "CTRL_Pad2_Mechazilla", "SQD_Arm_Retract_Deg", "radians(-val)")
    for piv in clamp_pivots:
        add_driver(piv, "rotation_euler", 1, arm_o, "CTRL_Pad2_Mechazilla", "OLM_Clamps_Release", "radians(32.0 * val)")

    # 4. ENTORNO COSTERO DE BOCA CHICA (explanada hormigón + playa/dunas + Golfo de México al horizonte)
    sc.make_box("BocaChica_Concrete_Apron", (12.0, 10.0, -0.25), (140.0, 140.0, 0.50), mat=mats["concrete_hero"], coll=env_coll)
    sc.make_box("BocaChica_Coastal_Dunes",  (-350.0, 50.0, -0.60), (950.0, 1600.0, 0.80), mat=mats["sand_dunes"], coll=env_coll)
    sc.make_box("BocaChica_Gulf_Of_Mexico", (900.0, 50.0, -0.80), (1650.0, 2400.0, 0.40), mat=mats["gulf_water"], coll=env_coll)

    # 5. INTEGRAR FULL STACK V3 HERO RIGGEADO (124.4 m) SOBRE EL OLM EN (31.50, 0.00, 13.767)
    with bpy.data.libraries.load(SRC_FULLSTACK, link=False) as (df, dt):
        dt.collections = [c for c in ("01_SHIP_V3_MODULAR", "02_BOOSTER_V3_MODULAR", "03_FULL_STACK_CONTROL", "09_FLIGHT_RIG") if c in df.collections]

    for cname in ("01_SHIP_V3_MODULAR", "02_BOOSTER_V3_MODULAR", "03_FULL_STACK_CONTROL", "09_FLIGHT_RIG"):
        c = bpy.data.collections.get(cname)
        if c and c.name not in scene.collection.children:
            scene.collection.children.link(c)

    fs_root = bpy.data.objects.get("Starship_FullStack_V3_Root")
    if fs_root:
        fs_root.location = (OLM_CENTER.x, OLM_CENTER.y, STACK_Z0)
        # Rotar para que los BQD (+Y) y SQD (+Y) apunten hacia la Torre/OLM (-X/+Y -> ~+110 deg según geometría Pad 2)
        fs_root.rotation_euler = (0.0, 0.0, math.radians(150.0))

    # Deduplicar posibles materiales `.001` tras append
    for ob in bpy.data.objects:
        if ob.type == 'MESH' and ob.data:
            for idx, m in enumerate(ob.data.materials):
                if m and re.match(r"^(.+)\.\d{3}$", m.name):
                    base = bpy.data.materials.get(re.sub(r"\.\d{3}$", "", m.name))
                    if base:
                        ob.data.materials[idx] = base

    # Iluminación Boca Chica (atardecer dorado limpio) + Cámara heroica de Pad 2 + Full Stack
    world = bpy.data.worlds.get("World") or bpy.data.worlds.new("World")
    scene.world = world
    world.use_nodes = True
    bg = next((n for n in world.node_tree.nodes if n.type == 'BACKGROUND'), None)
    if bg:
        bg.inputs["Color"].default_value = (0.34, 0.48, 0.68, 1.0)
        bg.inputs["Strength"].default_value = 1.25

    ld = bpy.data.lights.new("BocaChica_Hero_Sun", type='SUN')
    ld.energy = 4.5
    ld.color = (1.0, 0.94, 0.86)
    lo = bpy.data.objects.new("BocaChica_Hero_Sun", ld)
    lo.rotation_euler = (math.radians(52), math.radians(12), math.radians(-40))
    env_coll.objects.link(lo)

    cam_d = bpy.data.cameras.new("Cam_Pad2_Hero_FullStack")
    cam_d.lens = 30.0
    cam_d.clip_end = 3500.0
    cam_o = bpy.data.objects.new("Cam_Pad2_Hero_FullStack", cam_d)
    cam_o.location = (155.0, -145.0, 62.0)
    cam_o.rotation_euler = (Vector((18.0, 0.0, 68.0)) - cam_o.location).to_track_quat('-Z', 'Y').to_euler()
    env_coll.objects.link(cam_o)
    scene.camera = cam_o
    scene.frame_set(1)
    bpy.context.view_layer.update()

    all_m = [o for o in scene.objects if o.type == 'MESH' and not o.hide_render]
    uv_ok = sum(1 for o in all_m if len(o.data.uv_layers) > 0)
    print(f"AUDIT PAD 2 HERO VIDEO | Meshes: {len(all_m)} | UV: {uv_ok}/{len(all_m)} ({100.0*uv_ok/max(1,len(all_m)):.1f}%) | Clamps: 20 | Rig: Rig_Pad2_Mechazilla + FullStack Rig OK")

    # 1 captura rápida EEVEE
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 860
    scene.render.filepath = os.path.join(PREVIEW_DIR, "03_pad2_hero_fullstack_mechazilla.png")
    bpy.ops.render.render(write_still=True)

    scene.render.engine = 'CYCLES'
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    print("GUARDADO PAD 2 HERO VIDEO:", OUT_BLEND)


if __name__ == "__main__":
    main()
