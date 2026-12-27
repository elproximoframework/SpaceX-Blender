# -*- coding: utf-8 -*-
"""
Fase 5 — Set 1: Interior Industrial de Starfactory (`Starfactory_Produccion_Video.blend`)
Parte de `Starfactory_SpaceX.blend` (SIN modificar el original) y equipa la nave norte vacía
(X = +82 -> -100 m, Y = +22 m, Z = 0.0 m) con las 6 estaciones reales de fabricación Block 3:
  1. Recepción y almacén de bobinas 304L (camión flatbed + 12 bobinas 1.83 m en bastidores + gancho C)
  2. Desenrollado, corte láser, rolado de anillo Ø 9 m y torre de soldadura láser + planishing
  3. Celda robotizada de stringers (barril de 4 anillos sobre mesa giratoria 360° + 4 brazos robóticos 6 ejes)
  4. Prensa hidráulica de gajos + mesa giratoria de soldadura de domos + domo terminado
  5. Celda robótica de escudo térmico TPS (barril a medio recubrir + 3 robots + 4 carros de losetas)
  6. Zona de preparación e integración de Raptor 3 (pórtico de montaje + 6 carros de motores + faldón AX)
"""
import importlib.util
import math
import os
import sys
import bpy
import bmesh
from mathutils import Vector, Matrix

SHIP_SCRIPTS_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\scripts\ship_v3_modular"
SRC_STARFACTORY  = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starfactory\Starfactory_SpaceX.blend"
OUT_BLEND        = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\video_production\Starfactory_Produccion_Video.blend"
PREVIEW_DIR      = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\docs\block3\05_auditoria_blenders_existentes\capturas_fase5_sets"
os.makedirs(os.path.dirname(OUT_BLEND), exist_ok=True)
os.makedirs(PREVIEW_DIR, exist_ok=True)

spec = importlib.util.spec_from_file_location("_ship_common", os.path.join(SHIP_SCRIPTS_DIR, "02_ship_common_materials.py"))
sc = importlib.util.module_from_spec(spec)
sys.modules["_ship_common"] = sc
spec.loader.exec_module(sc)


def build_robot_arm(name: str, base_loc, yaw_deg: float, reach_dir: float, mats: dict, coll, parent):
    """Brazo robótico industrial articulado de 6 ejes (estilo KUKA/FANUC naranja industrial + base negra)."""
    bx, by, bz = base_loc
    piv = sc.make_empty(f"{name}_Root", (bx, by, bz), coll, parent, size=0.6)
    piv.rotation_euler = (0.0, 0.0, math.radians(yaw_deg))
    # Pedestal + torreta rotativa
    sc.make_tube(f"{name}_Pedestal", (0, 0, 0.0), (0, 0, 1.10), 0.42, radius2=0.36, segs=16,
                 mat=mats["dark_mech"], coll=coll, parent=piv)
    sc.make_box(f"{name}_Turret", (0, 0, 1.38), (0.72, 0.68, 0.56), mat=mats["robot_orange"], coll=coll, parent=piv)
    # Brazo inferior inclinado hacia el vehículo
    p1 = (0.0, 0.0, 1.60)
    p2 = (reach_dir * 1.10, 0.0, 3.85)
    p3 = (reach_dir * 2.85, 0.0, 4.15)
    p4 = (reach_dir * 3.35, 0.0, 3.95)
    sc.make_tube(f"{name}_LowerArm", p1, p2, 0.19, radius2=0.15, segs=14, mat=mats["robot_orange"], coll=coll, parent=piv)
    sc.make_tube(f"{name}_ElbowJoint", (p2[0], -0.24, p2[2]), (p2[0], 0.24, p2[2]), 0.22, segs=14, mat=mats["dark_mech"], coll=coll, parent=piv)
    sc.make_tube(f"{name}_UpperArm", p2, p3, 0.14, radius2=0.10, segs=14, mat=mats["robot_orange"], coll=coll, parent=piv)
    sc.make_tube(f"{name}_WristTool", p3, p4, 0.08, radius2=0.04, segs=12, mat=mats["manifold_pipe"], coll=coll, parent=piv)
    return piv


def build_steel_coil(name: str, center, axis_y: bool, mats: dict, coll, parent):
    """Bobina de acero inoxidable 304L real (ancho 1,83 m, Ø exterior 1,85 m, hueco interior Ø 0,62 m) con flejes."""
    bm = bmesh.new()
    w = 1.83
    r_o, r_i = 0.92, 0.31
    n_s = 36
    rot = Matrix.Rotation(math.radians(90.0), 4, 'X' if axis_y else 'Y')
    xform = Matrix.Translation(center) @ rot
    for i in range(n_s):
        a0 = 2.0 * math.pi * i / n_s
        a1 = 2.0 * math.pi * ((i + 1) % n_s) / n_s
        c0, s0, c1, s1 = math.cos(a0), math.sin(a0), math.cos(a1), math.sin(a1)
        vo0 = bm.verts.new(xform @ Vector((r_o * c0, r_o * s0, -w * 0.5)))
        vo1 = bm.verts.new(xform @ Vector((r_o * c1, r_o * s1, -w * 0.5)))
        vo2 = bm.verts.new(xform @ Vector((r_o * c1, r_o * s1,  w * 0.5)))
        vo3 = bm.verts.new(xform @ Vector((r_o * c0, r_o * s0,  w * 0.5)))
        vi0 = bm.verts.new(xform @ Vector((r_i * c0, r_i * s0, -w * 0.5)))
        vi1 = bm.verts.new(xform @ Vector((r_i * c1, r_i * s1, -w * 0.5)))
        vi2 = bm.verts.new(xform @ Vector((r_i * c1, r_i * s1,  w * 0.5)))
        vi3 = bm.verts.new(xform @ Vector((r_i * c0, r_i * s0,  w * 0.5)))
        bm.faces.new((vo0, vo1, vo2, vo3))
        bm.faces.new((vi1, vi0, vi3, vi2))
        bm.faces.new((vo0, vi0, vi1, vo1))
        bm.faces.new((vo3, vo2, vi2, vi3))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return sc.link_mesh(name, bm, mats["steel_a"], coll, parent, smooth=True)


def main():
    print("Abriendo Starfactory base (solo lectura):", SRC_STARFACTORY)
    bpy.ops.wm.open_mainfile(filepath=SRC_STARFACTORY)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.view_settings.exposure = -0.35

    # Calibrar iluminación y paleta industrial REAL de Starfactory (evitar el quemado blanco de las 3 luces de 230kW!)
    for lo in bpy.data.objects:
        if lo.type == 'LIGHT':
            if lo.name.startswith("SF_Luz_Nave"):
                lo.data.energy = 11000.0
                lo.data.color = (0.94, 0.96, 1.0)
            elif lo.name == "SF_Sol":
                lo.data.energy = 1.4

    # Re-calibrar materiales de la nave para contraste cinematográfico (suelo hormigón pulido gris oscuro + vigas acero grafito!)
    def tune_mat(mname, col_lin, met=None, rgh=None, emit=None, add_concrete_noise=False):
        m = bpy.data.materials.get(mname)
        if not m or not m.use_nodes:
            return
        nt = m.node_tree
        bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if not bsdf:
            return
        if add_concrete_noise:
            nt.nodes.clear()
            out = nt.nodes.new("ShaderNodeOutputMaterial")
            bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
            nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
            tc = nt.nodes.new("ShaderNodeTexCoord")
            n1 = nt.nodes.new("ShaderNodeTexNoise")
            n1.inputs["Scale"].default_value = 0.14
            n1.inputs["Detail"].default_value = 7.0
            n1.inputs["Roughness"].default_value = 0.62
            nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])
            mixc = nt.nodes.new("ShaderNodeMix")
            mixc.data_type = 'RGBA'
            mixc.inputs["A"].default_value = (col_lin[0] * 0.72, col_lin[1] * 0.72, col_lin[2] * 0.72, 1.0)
            mixc.inputs["B"].default_value = (col_lin[0] * 1.25, col_lin[1] * 1.25, col_lin[2] * 1.25, 1.0)
            nt.links.new(n1.outputs["Fac"], mixc.inputs["Factor"])
            nt.links.new(mixc.outputs["Result"], bsdf.inputs["Base Color"])
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.inputs["To Min"].default_value = 0.24
            mr.inputs["To Max"].default_value = 0.44
            nt.links.new(n1.outputs["Fac"], mr.inputs["Value"])
            nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
            bmp = nt.nodes.new("ShaderNodeBump")
            bmp.inputs["Strength"].default_value = 0.04
            bmp.inputs["Distance"].default_value = 0.015
            nt.links.new(n1.outputs["Fac"], bmp.inputs["Height"])
            nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
            bsdf.inputs["Metallic"].default_value = 0.04
        else:
            if col_lin and not bsdf.inputs["Base Color"].is_linked:
                bsdf.inputs["Base Color"].default_value = (*col_lin, 1.0)
            if met is not None:
                bsdf.inputs["Metallic"].default_value = met
            if rgh is not None:
                bsdf.inputs["Roughness"].default_value = rgh
            if emit is not None and "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = emit

    tune_mat("SF_Hormigon_Pulido",  (0.11, 0.12, 0.135), add_concrete_noise=True)
    tune_mat("SF_Explanada",        (0.16, 0.17, 0.18),  rgh=0.80)
    tune_mat("SF_Viga_Carrilera",   (0.08, 0.095, 0.115), met=0.72, rgh=0.42)  # Acero industrial grafito en vez de salmón
    tune_mat("SF_Acero_Blanco",     (0.38, 0.40, 0.43),  met=0.30, rgh=0.46)
    tune_mat("SF_Panel_Blanco",     (0.32, 0.34, 0.37),  met=0.22, rgh=0.52)
    tune_mat("SF_Cubierta_Blanca",  (0.28, 0.30, 0.33),  met=0.10, rgh=0.72)
    tune_mat("SF_Zocalo_Blanco",    (0.25, 0.27, 0.30),  met=0.05, rgh=0.65)
    tune_mat("SF_Luminaria_Emisor", (1.0, 0.94, 0.85),   emit=6.0)
    tune_mat("SF_Luminaria_Cobre",  (0.06, 0.07, 0.08),  met=0.75, rgh=0.40)

    mats = sc.build_materials()
    mats["robot_orange"]  = sc.make_mat("SF_Industrial_Robot_Orange", "#E05A18", metallic=0.25, roughness=0.35, coat=0.20)
    mats["machine_blue"]  = sc.make_mat("SF_Machine_Industrial_Blue", "#284B6E", metallic=0.45, roughness=0.42)
    mats["safety_yellow"] = sc.make_mat("SF_Safety_Yellow",           "#E5B21A", metallic=0.15, roughness=0.38)
    mats["truck_white"]   = sc.make_mat("SF_Truck_Cab_White",         "#DCE0E6", metallic=0.20, roughness=0.32, coat=0.30)
    mats["tire_rubber"]   = sc.make_mat("SF_Rubber_Tire",             "#141618", metallic=0.02, roughness=0.82)

    mach_coll = sc.get_coll("SF_MAQUINARIA_FABRICACION_VIDEO")
    mach_root = sc.make_empty("SF_Machinery_Root", (0.0, 0.0, 0.0), mach_coll, size=2.0)

    Y_LINE = 22.0  # Pasillo central-norte despejado de Starfactory

    # ------------------------------------------------------------------ ESTACION 1: BOBINAS 304L Y CAMION (X = +82)
    st1 = sc.make_empty("ST01_Bobinas_Acero_304L", (82.0, Y_LINE, 0.0), mach_coll, mach_root, size=1.5)
    # Camión flatbed estacionado con 3 bobinas 304L recién llegadas
    sc.make_box("ST01_Truck_Trailer_Deck", (0.0, -7.5, 1.32), (14.5, 2.55, 0.34), mat=mats["dark_mech"], coll=mach_coll, parent=st1)
    sc.make_box("ST01_Truck_Cab", (8.8, -7.5, 2.15), (3.4, 2.50, 2.85), mat=mats["truck_white"], coll=mach_coll, parent=st1)
    for wx in (-5.5, -4.1, 4.5, 7.6, 9.6):
        for wy in (-8.75, -6.25):
            sc.make_tube(f"ST01_Truck_Wheel_{int(wx*10)}_{int(wy*10)}", (wx, wy - 0.16, 0.52), (wx, wy + 0.16, 0.52),
                         0.52, segs=16, mat=mats["tire_rubber"], coll=mach_coll, parent=st1)
    for idx, cx in enumerate((-4.2, -0.5, 3.2), start=1):
        sc.make_box(f"ST01_Truck_Cradle_{idx}", (cx, -7.5, 1.62), (1.40, 2.10, 0.32), mat=mats["safety_yellow"], coll=mach_coll, parent=st1)
        build_steel_coil(f"ST01_Truck_Coil304L_{idx}", (cx, -7.5, 2.65), axis_y=True, mats=mats, coll=mach_coll, parent=st1)

    # Almacén de 12 bobinas 304L en 2 hileras sobre cunas de acero + gancho C suspendido
    for row_i, ry in enumerate((2.5, 7.2)):
        for col_i in range(6):
            cx = -8.5 + col_i * 3.1
            sc.make_box(f"ST01_CoilRack_{row_i}_{col_i}", (cx, ry, 0.22), (1.65, 2.15, 0.44), mat=mats["safety_yellow"], coll=mach_coll, parent=st1)
            build_steel_coil(f"ST01_Stock_Coil304L_{row_i}_{col_i}", (cx, ry, 1.32), axis_y=True, mats=mats, coll=mach_coll, parent=st1)
    # Gancho C-Hook industrial suspendido sobre la primera bobina
    sc.make_box("ST01_CHook_TopBeam", (-8.5, 2.5, 5.20), (0.35, 2.40, 0.35), mat=mats["safety_yellow"], coll=mach_coll, parent=st1)
    sc.make_box("ST01_CHook_BackVert", (-8.5, 3.65, 4.10), (0.35, 0.35, 2.40), mat=mats["safety_yellow"], coll=mach_coll, parent=st1)
    sc.make_tube("ST01_CHook_Pin", (-8.5, 1.40, 3.05), (-8.5, 3.65, 3.05), 0.18, segs=16, mat=mats["safety_yellow"], coll=mach_coll, parent=st1)

    # ------------------------------------------------------------------ ESTACION 2: DESENROLLADO, ROLADO Y SOLDADURA DE ANILLOS (X = +44)
    st2 = sc.make_empty("ST02_Linea_Rolado_Soldadura_Anillos", (44.0, Y_LINE, 0.0), mach_coll, mach_root, size=1.5)
    # Desenrollador (Uncoiler) + banda de chapa 304L desplegada + mesa de corte láser + rodillos de rolado
    sc.make_box("ST02_Uncoiler_Frame", (11.5, 0.0, 1.40), (2.4, 3.0, 2.8), mat=mats["machine_blue"], coll=mach_coll, parent=st2)
    build_steel_coil("ST02_Active_Coil304L", (11.5, 0.0, 1.55), axis_y=True, mats=mats, coll=mach_coll, parent=st2)
    sc.make_box("ST02_Flattening_Table", (5.5, 0.0, 0.95), (9.5, 2.4, 0.45), mat=mats["dark_mech"], coll=mach_coll, parent=st2)
    sc.make_box("ST02_Steel_Sheet_Strip", (5.5, 0.0, 1.21), (9.8, 1.83, 0.025), mat=mats["steel_a"], coll=mach_coll, parent=st2)
    sc.make_box("ST02_LaserCutter_Gantry", (6.2, 0.0, 2.35), (1.2, 3.2, 2.4), mat=mats["machine_blue"], coll=mach_coll, parent=st2)
    # 3 rodillos verticales de curvado
    for rx, ry in ((0.4, -0.55), (0.4, 0.55), (-0.4, 0.0)):
        sc.make_tube(f"ST02_Roller_{int(rx*10)}_{int(ry*10)}", (rx, ry, 0.2), (rx, ry, 2.55), 0.28, segs=18,
                     mat=mats["manifold_pipe"], coll=mach_coll, parent=st2)
    # Anillo de 9 m recién rolado dentro de la torre vertical de soldadura láser + planishing
    sc.make_cyl_ring("ST02_Ring_9m_InWelder", 0.35, sc.RING_H, mat=mats["steel_a"], coll=mach_coll, parent=st2)
    sc.make_box("ST02_LaserWeld_Tower_Outer", (-5.5 - sc.R_OUT - 0.85, 0.0, 2.65), (1.3, 1.8, 5.3),
                mat=mats["machine_blue"], coll=mach_coll, parent=st2)
    sc.make_box("ST02_LaserWeld_HeadArm", (-5.5 - sc.R_OUT - 0.10, 0.0, 1.35), (0.95, 0.45, 2.30),
                mat=mats["safety_yellow"], coll=mach_coll, parent=st2)
    # Mover el anillo centrado en (-5.5, 0)
    r_weld = bpy.data.objects.get("ST02_Ring_9m_InWelder")
    if r_weld:
        r_weld.location = (-5.5, 0.0, 0.0)

    # ------------------------------------------------------------------ ESTACION 3: CELDA ROBOTIZADA DE STRINGERS (X = +6)
    st3 = sc.make_empty("ST03_Celda_Robots_Stringers", (6.0, Y_LINE, 0.0), mach_coll, mach_root, size=1.5)
    # Mesa giratoria industrial 360 deg + barril de 4 anillos (7.31 m) con stringers omega visibles!
    sc.make_tube("ST03_Turntable_Base", (0, 0, 0.0), (0, 0, 0.48), 5.35, segs=48, mat=mats["safety_yellow"], coll=mach_coll, parent=st3)
    for i in range(4):
        sc.make_cyl_ring(f"ST03_Barrel_Ring_{i + 1}", 0.48 + i * sc.RING_H, sc.RING_H,
                         mat=mats["steel_a"] if i % 2 == 0 else mats["steel_b"], coll=mach_coll, parent=st3)
    sc.make_stringers("ST03_Barrel_Stringers_72x", 0.52, 0.48 + 4 * sc.RING_H - 0.04, count=72,
                      mat=mats["stringer"], coll=mach_coll, parent=st3, omega_profile=True)
    # 4 robots industriales articulados de 6 ejes alrededor del barril
    for idx, deg in enumerate((35.0, 145.0, 215.0, 325.0), start=1):
        rad = math.radians(deg)
        build_robot_arm(f"ST03_StringerRobot_{idx}", (7.6 * math.cos(rad), 7.6 * math.sin(rad), 0.0),
                        yaw_deg=deg + 180.0, reach_dir=1.0, mats=mats, coll=mach_coll, parent=st3)

    # ------------------------------------------------------------------ ESTACION 4: PRENSA DE GAJOS Y DOMOS (X = -32)
    st4 = sc.make_empty("ST04_Prensa_Hidraulica_Domos", (-32.0, Y_LINE, 0.0), mach_coll, mach_root, size=1.5)
    # Prensa hidráulica gigante de 4 columnas (para estampado de gajos de domo)
    sc.make_box("ST04_Press_BaseBed", (6.5, 0.0, 0.65), (6.4, 5.2, 1.30), mat=mats["machine_blue"], coll=mach_coll, parent=st4)
    sc.make_box("ST04_Press_CrownTop", (6.5, 0.0, 7.60), (6.6, 5.4, 1.65), mat=mats["machine_blue"], coll=mach_coll, parent=st4)
    sc.make_box("ST04_Press_HydraulicRam", (6.5, 0.0, 4.40), (4.6, 3.8, 1.10), mat=mats["safety_yellow"], coll=mach_coll, parent=st4)
    sc.make_tube("ST04_Press_MainCylinder", (6.5, 0.0, 4.95), (6.5, 0.0, 7.20), 0.72, segs=24, mat=mats["manifold_pipe"], coll=mach_coll, parent=st4)
    for sx in (-2.5, 2.5):
        for sy in (-1.9, 1.9):
            sc.make_tube(f"ST04_Press_Col_{int(sx)}_{int(sy)}", (6.5 + sx, sy, 1.30), (6.5 + sx, sy, 7.00),
                         0.34, segs=18, mat=mats["manifold_pipe"], coll=mach_coll, parent=st4)
    # Mesa giratoria de soldadura de domos + domo elipsoidal Ø 9 m terminado sobre soporte!
    sc.make_tube("ST04_Dome_Jig_Stand", (-4.8, 0.0, 0.0), (-4.8, 0.0, 1.45), 4.60, segs=48, mat=mats["dark_mech"], coll=mach_coll, parent=st4)
    dome_ob = sc.make_dome("ST04_Dome_304L_Welded", z_base=1.45, rise=1.80, r_outer=sc.R_IN, wall_t=0.075,
                           convex_up=True, center_hole_r=0.45, n_seg=72, n_rings=14,
                           mat=mats["dome"], coll=mach_coll, parent=st4)
    dome_ob.location = (-4.8, 0.0, 0.0)
    build_robot_arm("ST04_DomeWeld_Robot", (-4.8 + 6.4, 4.5, 0.0), yaw_deg=215.0, reach_dir=1.0, mats=mats, coll=mach_coll, parent=st4)

    # ------------------------------------------------------------------ ESTACION 5: CELDA ROBOTICA DE LOSETAS TPS (X = -68)
    st5 = sc.make_empty("ST05_Celda_Robotica_TPS", (-68.0, Y_LINE, 0.0), mach_coll, mach_root, size=1.5)
    sc.make_tube("ST05_TPS_Turntable", (0, 0, 0.0), (0, 0, 0.45), 5.20, segs=48, mat=mats["dark_mech"], coll=mach_coll, parent=st5)
    for i in range(4):
        sc.make_cyl_ring(f"ST05_TPS_Barrel_Ring_{i + 1}", 0.45 + i * sc.RING_H, sc.RING_H,
                         mat=mats["steel_a"] if i % 2 == 0 else mats["steel_b"], coll=mach_coll, parent=st5)
    # Mitad del escudo TPS ya colocado + manta blanca visible arriba (en proceso de instalación!)
    sc.make_tps_cyl_shield("ST05_TPS_HalfApplied", 0.45, 0.45 + 2.5 * sc.RING_H,
                           mat_tps=mats["tps"], mat_blanket=mats["blanket"], coll=mach_coll, parent=st5, staggered_edges=True)
    # 3 robots instaladores de losetas + 4 carros con bandejas de losetas hexagonales negras
    for idx, deg in enumerate((210.0, 270.0, 330.0), start=1):
        rad = math.radians(deg)
        build_robot_arm(f"ST05_TPS_Robot_{idx}", (7.4 * math.cos(rad), 7.4 * math.sin(rad), 0.0),
                        yaw_deg=deg + 180.0, reach_dir=1.0, mats=mats, coll=mach_coll, parent=st5)
    for idx, cx in enumerate((-5.2, -1.8, 1.8, 5.2), start=1):
        sc.make_box(f"ST05_TileCart_Frame_{idx}", (cx, -9.8, 0.55), (1.8, 1.1, 0.90), mat=mats["safety_yellow"], coll=mach_coll, parent=st5)
        sc.make_box(f"ST05_TileCart_Stack_{idx}", (cx, -9.8, 1.18), (1.5, 0.9, 0.36), mat=mats["tps"], coll=mach_coll, parent=st5)

    # ------------------------------------------------------------------ ESTACION 6: INTEGRACION DE RAPTOR 3 (X = -100)
    st6 = sc.make_empty("ST06_Integracion_Raptor3", (-100.0, Y_LINE, 0.0), mach_coll, mach_root, size=1.5)
    # Bastidor elevado de trabajo para instalar motores bajo un faldón Aft Skirt
    for sx in (-4.8, 4.8):
        for sy in (-4.8, 4.8):
            sc.make_box(f"ST06_AftStand_Leg_{int(sx)}_{int(sy)}", (sx, sy, 2.35), (0.55, 0.55, 4.70),
                        mat=mats["safety_yellow"], coll=mach_coll, parent=st6)
    sc.make_cyl_ring("ST06_AftStand_Ring", 4.45, 0.45, r_out=5.15, r_in=4.42, n_seg=48, mat=mats["dark_mech"], coll=mach_coll, parent=st6)
    sc.make_cyl_ring("ST06_AftSkirt_OnStand_R1", 4.90, sc.RING_H, mat=mats["steel_a"], coll=mach_coll, parent=st6)
    sc.make_cyl_ring("ST06_AftSkirt_OnStand_R2", 4.90 + sc.RING_H, sc.RING_H, mat=mats["steel_b"], coll=mach_coll, parent=st6)
    # 6 carros de transporte con motores Raptor 3 listos para elevación
    for idx in range(6):
        cx = -6.5 + idx * 2.6
        cy = -8.5
        sc.make_box(f"ST06_RaptorCart_{idx + 1}", (cx, cy, 0.45), (1.55, 1.55, 0.70), mat=mats["machine_blue"], coll=mach_coll, parent=st6)
        sc.make_tube(f"ST06_Raptor3_Nozzle_{idx + 1}", (cx, cy, 0.85), (cx, cy, 2.35), 0.59, radius2=0.19, segs=24,
                     mat=mats["raptor3_graphite"], coll=mach_coll, parent=st6)
        sc.make_tube(f"ST06_Raptor3_Powerhead_{idx + 1}", (cx, cy, 2.35), (cx, cy, 3.65), 0.34, radius2=0.28, segs=20,
                     mat=mats["dark_mech"], coll=mach_coll, parent=st6)

    # Franjas amarillas de seguridad delimitando el pasillo de la línea de producción (Z = 0.01 m)
    sc.make_box("SF_SafetyLane_South", (-8.0, Y_LINE - 12.2, 0.01), (206.0, 0.22, 0.02), mat=mats["safety_yellow"], coll=mach_coll, parent=mach_root)
    sc.make_box("SF_SafetyLane_North", (-8.0, Y_LINE + 11.2, 0.01), (206.0, 0.22, 0.02), mat=mats["safety_yellow"], coll=mach_coll, parent=mach_root)

    # Cámara panorámica interior de las 6 estaciones + cámara media estaciones 3-6
    cam_d = bpy.data.cameras.new("Cam_SF_Interior_6Stations")
    cam_d.lens = 24.0
    cam_d.clip_end = 1000.0
    cam_o = bpy.data.objects.new("Cam_SF_Interior_6Stations", cam_d)
    cam_o.location = (102.0, 9.5, 8.2)
    cam_o.rotation_euler = (Vector((12.0, Y_LINE + 1.0, 3.2)) - cam_o.location).to_track_quat('-Z', 'Y').to_euler()
    mach_coll.objects.link(cam_o)

    cam2_d = bpy.data.cameras.new("Cam_SF_Mid_Robots_Domes_TPS")
    cam2_d.lens = 28.0
    cam2_d.clip_end = 1000.0
    cam2_o = bpy.data.objects.new("Cam_SF_Mid_Robots_Domes_TPS", cam2_d)
    cam2_o.location = (22.0, 4.5, 7.2)
    cam2_o.rotation_euler = (Vector((-48.0, Y_LINE, 3.8)) - cam2_o.location).to_track_quat('-Z', 'Y').to_euler()
    mach_coll.objects.link(cam2_o)

    # Luces puntuales de acento suave sobre cada estación (dramáticas, sin quemar el suelo!)
    for lx in (82.0, 44.0, 6.0, -32.0, -68.0, -100.0):
        ld = bpy.data.lights.new(f"SF_Bay_Light_{int(lx)}", type='AREA')
        ld.energy = 4200.0
        ld.size = 9.0
        ld.color = (1.0, 0.96, 0.90)
        lo = bpy.data.objects.new(f"SF_Bay_Light_{int(lx)}", ld)
        lo.location = (lx, Y_LINE - 1.5, 14.5)
        mach_coll.objects.link(lo)

    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    new_meshes = [o for o in mach_coll.all_objects if o.type == 'MESH']
    uv_ok = sum(1 for o in new_meshes if len(o.data.uv_layers) > 0)
    print(f"AUDIT STARFACTORY VIDEO | NewMachineryMeshes: {len(new_meshes)} | UV: {uv_ok}/{len(new_meshes)} ({100.0*uv_ok/max(1,len(new_meshes)):.1f}%)")
    print("GUARDADO:", OUT_BLEND)

    # 2 capturas rápidas EEVEE (vista completa + plano medio robots/domos/TPS)
    scene.render.engine = 'BLENDER_EEVEE'
    for cam_u, fn in ((cam_o, "01_starfactory_6_stations_interior.png"), (cam2_o, "01b_starfactory_robots_domes_tps.png")):
        scene.camera = cam_u
        scene.render.resolution_x = 1280
        scene.render.resolution_y = 720
        scene.render.filepath = os.path.join(PREVIEW_DIR, fn)
        bpy.ops.render.render(write_still=True)
        print("SNAPSHOT:", fn)
    scene.camera = cam_o
    scene.render.engine = 'CYCLES'
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)


if __name__ == "__main__":
    main()
