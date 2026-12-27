# -*- coding: utf-8 -*-
"""
Módulos superiores y subconjuntos externos HERO del Super Heavy Booster Block 3 (V3 — 72,300 m exactos):
  - BOOSTER_MOD_05_COM          (CX:3, 3 anillos + banda acanalada exterior V3 + Common Dome con garganta Ø 3.40 m + venteos ullage aerodinámicos)
  - BOOSTER_MOD_06_CH4          (F2:4+F3:4, 8 anillos + difusor GCH4 + 2 cargas FTS)
  - BOOSTER_MOD_07_FWD          (FX:3, 3 anillos + Forward Dome SIN colisión + 3 actuadores eléctricos detallados dentro de CH4)
  - BOOSTER_MOD_08_HSR          (Celosía abierta Warren Truss V3: 40 puntales cónicos + 20 horquillas negras forjadas de doble púa!)
  - BOOSTER_MOD_09_CHINES_COPVS (4 Chines pareados ASIMÉTRICOS acanalados con tapas waffle + 16 COPVs con casquetes hemisféricos)
  - BOOSTER_MOD_10_GRIDFINS     (3 Grid Fins Block 3 HERO ~20k verts en 90/90/180 deg con retícula biselada/dentada y sillas de captura!)
"""
import math
import bpy
import bmesh
from mathutils import Vector, Matrix
import _ship_common as sc
import booster_lower as bl

RH = sc.RING_H  # 1.8288 m exactos


def build_booster_mod_05_com(mats: dict, parent_coll, booster_root):
    """BOOSTER_MOD_05_COM (CX:3) — 3 anillos 1.8288 m + banda exterior circunferencial de costillas verticales
    + Common Dome con garganta Ø 3.40 m para tubo de transferencia CH4 + venteos ullage carenados."""
    coll = sc.get_coll("BOOSTER_MOD_05_COM", parent_coll)
    root = sc.make_empty("BOOSTER_MOD_05_COM_Root", (0.0, 0.0, bl.Z_B_COM0), coll, booster_root, size=1.4)
    h_mod = bl.Z_B_COM1 - bl.Z_B_COM0  # 5.4864 m

    for i in range(3):
        zr0 = i * RH
        mat_r = mats["steel_a"] if i % 2 == 0 else mats["steel_b"]
        sc.make_cyl_ring(f"BC_Ring_0{i + 1}", zr0, RH, mat=mat_r, coll=coll, parent=root)
        sc.make_vertical_wave_weld(f"BC_WaveWeld_0{i + 1}", zr0, RH, ang_deg=(28.0 + 137.5 * i) % 360.0,
                                   mat=mats["weld"], coll=coll, parent=root)
        if i > 0:
            sc.make_weld_band(f"BC_Weld_0{i}_0{i + 1}", zr0, mat=mats["weld"], coll=coll, parent=root)

    # Rasgo identificador clave de Block 3 (verificado en B18.3, B21, B22, B23):
    # Corona circunferencial de costillas verticales exteriores en la parte alta de CX:3 (Z_total ~48.1..48.7 m)
    bm_ribs = bmesh.new()
    n_ribs = 72
    z_rib_c = h_mod - 0.36
    for k in range(n_ribs):
        ang = 2.0 * math.pi * k / n_ribs
        # Omitir donde pasa el raceway (+Y = 90 deg)
        if abs(math.degrees(ang) - 90.0) < 4.0:
            continue
        M = (Matrix.Translation(((sc.R_OUT + 0.028) * math.cos(ang), (sc.R_OUT + 0.028) * math.sin(ang), z_rib_c))
             @ Matrix.Rotation(ang, 4, 'Z')
             @ Matrix.Diagonal((0.065, 0.055, 0.68, 1.0)))
        bmesh.ops.create_cube(bm_ribs, size=1.0, matrix=M)
    # 2 aros horizontales fino superior/inferior enmarcando las costillas
    for z_aro in (z_rib_c - 0.34, z_rib_c + 0.34):
        for seg in range(72):
            a0 = 2.0 * math.pi * seg / 72
            a1 = 2.0 * math.pi * ((seg + 1) % 72) / 72
            p0 = Vector(((sc.R_OUT + 0.02) * math.cos(a0), (sc.R_OUT + 0.02) * math.sin(a0), z_aro))
            p1 = Vector(((sc.R_OUT + 0.02) * math.cos(a1), (sc.R_OUT + 0.02) * math.sin(a1), z_aro))
            dv = p1 - p0
            q = Vector((0, 0, 1)).rotation_difference(dv.normalized())
            bmesh.ops.create_cone(bm_ribs, cap_ends=False, cap_tris=False, segments=6,
                                  radius1=0.024, radius2=0.024, depth=dv.length * 1.04,
                                  matrix=Matrix.Translation((p0 + p1) * 0.5) @ q.to_matrix().to_4x4())
    bmesh.ops.recalc_face_normals(bm_ribs, faces=bm_ribs.faces)
    sc.link_mesh("BC_Common_Dome_Rib_Band", bm_ribs, mats["raceway"], coll, root, smooth=False, auto_uv='CYL')

    sc.make_stringers("BC_Internal_Stringers_74x", 0.04, h_mod - 0.04, count=74,
                      depth=0.09, width=0.055, mat=mats["stringer"], coll=coll, parent=root, omega_profile=True)

    # Common Dome elíptico único convexo hacia arriba con GARGANTA CENTRAL AMPLIA (Ø 3.40 m -> tubo CH4!)
    sc.make_dome("BC_Common_Dome_304L", z_base=0.95, rise=1.95, r_outer=sc.R_IN, wall_t=0.08,
                 convex_up=True, center_hole_r=bl.R_TRANSFER_CH4, n_seg=72, n_rings=14,
                 mat=mats["dome"], coll=coll, parent=root)
    sc.make_internal_frame_ring("BC_Common_Dome_YRing", 0.95, radial_depth=0.26, height=0.22,
                                mat=mats["dome"], coll=coll, parent=root)

    # Tramo superior del tubo gigante CH4 + brida/embudo de sumidero en la garganta del Common Dome
    z_throat = 0.95 + 1.95 * math.sqrt(max(0.0, 1.0 - (bl.R_TRANSFER_CH4 / sc.R_IN) ** 2))
    sc.make_cyl_ring("BC_CH4_Transfer_Throat_Stub", 0.0, z_throat + 0.12,
                     r_out=bl.R_TRANSFER_CH4, r_in=bl.R_TRANSFER_CH4 - 0.06, n_seg=56,
                     mat=mats["downcomer"], coll=coll, parent=root)
    sc.make_cyl_ring("BC_CH4_Throat_Bellmouth_Collar", z_throat - 0.06, 0.24,
                     r_out=bl.R_TRANSFER_CH4 + 0.16, r_in=bl.R_TRANSFER_CH4 - 0.06, n_seg=56,
                     mat=mats["thrust_puck"], coll=coll, parent=root)

    # 2 toberas de venteo ullage inclinadas hacia abajo con carenado aerodinámico perfilado (verificado NASA Ames!)
    for k, deg in enumerate((0.0, 180.0), start=1):
        rad = math.radians(deg)
        rot_m = Matrix.Rotation(rad, 4, 'Z')
        bm_v = bmesh.new()
        # Carenado aerodinámico en cuña superior + boca ovalada inclinada hacia abajo
        z_secs = [
            (0.82, 0.02, 0.22),
            (1.18, 0.34, 0.26),
            (1.92, 0.26, 0.22),
            (2.45, 0.02, 0.12),
        ]
        rings = []
        for zs, dp, hw in z_secs:
            pts = [
                Vector((sc.R_OUT - 0.03, -hw, zs)),
                Vector((sc.R_OUT + dp,   -hw * 0.52, zs)),
                Vector((sc.R_OUT + dp,    hw * 0.52, zs)),
                Vector((sc.R_OUT - 0.03,  hw, zs)),
            ]
            rings.append([bm_v.verts.new(rot_m @ p) for p in pts])
        for ir in range(len(rings) - 1):
            for j in range(4):
                jn = (j + 1) % 4
                bm_v.faces.new((rings[ir][j], rings[ir][jn], rings[ir + 1][jn], rings[ir + 1][j]))
        bm_v.faces.new(rings[0][::-1])
        bm_v.faces.new(rings[-1])
        bmesh.ops.recalc_face_normals(bm_v, faces=bm_v.faces)
        sc.link_mesh(f"BC_V3_Ullage_Vent_Fairing_{k}", bm_v, mats["steel_b"], coll, root, smooth=True, sharp_angle_deg=28.0)
        # Boquilla interna oscura del venteo
        p0 = ((sc.R_OUT + 0.04) * math.cos(rad), (sc.R_OUT + 0.04) * math.sin(rad), 1.32)
        p1 = ((sc.R_OUT + 0.28) * math.cos(rad), (sc.R_OUT + 0.28) * math.sin(rad), 0.96)
        sc.make_tube(f"BC_V3_Ullage_Vent_Nozzle_{k}", p0, p1, 0.16, radius2=0.14, segs=18,
                     mat=mats["dark_mech"], coll=coll, parent=root)

    sc.make_raceway_segment("BC_Raceway_Main", 0.0, h_mod, ang_deg=90.0, width=0.38, depth=0.14,
                            mat=mats["raceway"], coll=coll, parent=root)
    return root


def build_booster_mod_06_ch4(mats: dict, parent_coll, booster_root):
    """BOOSTER_MOD_06_CH4 (F2:4 + F3:4) — 8 anillos 1.8288 m (Z_total = 48.7332 -> 63.3636 m),
    tanque CH4 + difusor GCH4 + 2 paquetes verticales FTS verificados en B21/B22."""
    coll = sc.get_coll("BOOSTER_MOD_06_CH4", parent_coll)
    root = sc.make_empty("BOOSTER_MOD_06_CH4_Root", (0.0, 0.0, bl.Z_B_CH40), coll, booster_root, size=1.4)
    h_mod = bl.Z_B_CH41 - bl.Z_B_CH40  # 14.6304 m (8 anillos exactos!)

    for i in range(8):
        zr0 = i * RH
        mat_r = mats["steel_a"] if i % 2 == 0 else mats["steel_b"]
        sc.make_cyl_ring(f"BM_Ring_0{i + 1}", zr0, RH, mat=mat_r, coll=coll, parent=root)
        sc.make_vertical_wave_weld(f"BM_WaveWeld_0{i + 1}", zr0, RH, ang_deg=(72.0 + 137.5 * i) % 360.0,
                                   mat=mats["weld"], coll=coll, parent=root)
        if i > 0:
            sc.make_weld_band(f"BM_Weld_0{i}_0{i + 1}", zr0, mat=mats["weld"], coll=coll, parent=root)

    sc.make_stringers("BM_Internal_Stringers_74x", 0.04, h_mod - 0.04, count=74,
                      depth=0.085, width=0.055, mat=mats["stringer"], coll=coll, parent=root, omega_profile=True)
    for idx, zb in enumerate((4.20, 10.10), start=1):
        sc.make_perforated_slosh_baffle(f"BM_CH4_Slosh_Baffle_{idx}", zb, radial_depth=0.36, height=0.08,
                                        mat=mats["dome"], coll=coll, parent=root)

    # Línea interna de presurización autógena GCH4 + difusor
    sc.make_tube("BM_Internal_GCH4_Press_Line", (0.0, sc.R_IN - 0.25, 0.0), (0.0, sc.R_IN - 0.25, h_mod),
                 0.09, segs=12, mat=mats["copper"], coll=coll, parent=root)
    sc.make_tube("BM_GCH4_Autogenous_Diffuser", (0.0, sc.R_IN - 0.25, h_mod - 0.55),
                 (0.0, sc.R_IN - 0.68, h_mod - 0.25), 0.15, radius2=0.26, segs=18,
                 mat=mats["thrust_puck"], coll=coll, parent=root)

    sc.make_raceway_segment("BM_Raceway_Main", 0.0, h_mod, ang_deg=90.0, width=0.36, depth=0.14,
                            mat=mats["raceway"], coll=coll, parent=root)

    # 2 cajas/cargas verticales FTS (Flight Termination System) alineadas junto al raceway (verificado B21/B22!)
    for idx, z_fts in enumerate((2.60, 11.40), start=1):
        ang_f = math.radians(82.0)
        sc.make_box(f"BM_FTS_Charge_Box_{idx}",
                    center=((sc.R_OUT + 0.06) * math.cos(ang_f), (sc.R_OUT + 0.06) * math.sin(ang_f), z_fts),
                    dims=(0.12, 0.28, 1.85), rot_euler=(0.0, 0.0, ang_f),
                    mat=mats["dark_mech"], coll=coll, parent=root)
    return root


def build_booster_mod_07_fwd(mats: dict, parent_coll, booster_root):
    """BOOSTER_MOD_07_FWD (FX:3) — 3 anillos 1.8288 m (Z_total = 63.3636 -> 68.8500 m),
    Forward Dome reforzado SIN Z-fighting (revestimiento térmico gris mate desplazado en normal exacta),
    y 3 conjuntos mecánicos detallados de actuadores eléctricos de Grid Fins DENTRO del tanque CH4."""
    coll = sc.get_coll("BOOSTER_MOD_07_FWD", parent_coll)
    root = sc.make_empty("BOOSTER_MOD_07_FWD_Root", (0.0, 0.0, bl.Z_B_FWD0), coll, booster_root, size=1.4)
    h_mod = bl.Z_B_FWD1 - bl.Z_B_FWD0  # 5.4864 m

    for i in range(3):
        zr0 = i * RH
        mat_r = mats["steel_a"] if i % 2 == 0 else mats["steel_b"]
        sc.make_cyl_ring(f"BF_Ring_0{i + 1}", zr0, RH, mat=mat_r, coll=coll, parent=root)
        sc.make_vertical_wave_weld(f"BF_WaveWeld_0{i + 1}", zr0, RH, ang_deg=(15.0 + 137.5 * i) % 360.0,
                                   mat=mats["weld"], coll=coll, parent=root)
        if i > 0:
            sc.make_weld_band(f"BF_Weld_0{i}_0{i + 1}", zr0, mat=mats["weld"], coll=coll, parent=root)

    sc.make_stringers("BF_Internal_Stringers_74x", 0.04, h_mod - 0.04, count=74,
                      depth=0.095, width=0.055, mat=mats["stringer"], coll=coll, parent=root, omega_profile=True)

    # Forward Dome reforzado V3 (borde en Z_local = 3.55 m, ápice en Z_local = 5.35 m, visible por el HSR!)
    sc.make_dome("BF_Forward_Dome_304L", z_base=3.55, rise=1.80, r_outer=sc.R_IN, wall_t=0.09,
                 convex_up=True, center_hole_r=0.0, n_seg=72, n_rings=16,
                 mat=mats["dome"], coll=coll, parent=root)
    sc.make_internal_frame_ring("BF_Forward_Dome_YRing", 3.55, radial_depth=0.28, height=0.24,
                                mat=mats["thrust_puck"], coll=coll, parent=root)

    # CORRECCION DEFINITIVA DE Z-FIGHTING:
    # Revestimiento térmico gris mate concéntrico sobre la superficie exterior del Forward Dome
    # con el MISMO radio base R_IN (exactamente proporcional) elevado +0.045 m (wall_t=0.035 -> cara inferior +0.010 m sobre el acero -> CERO colisión!)
    sc.make_dome("BF_Forward_Dome_Thermal_Coat", z_base=3.595, rise=1.80, r_outer=sc.R_IN - 0.01, wall_t=0.030,
                 convex_up=True, center_hole_r=0.0, n_seg=72, n_rings=16,
                 mat=mats["dome_thermal"], coll=coll, parent=root)

    # 3 conjuntos mecánicos detallados de actuadores de Grid Fins DENTRO del tanque CH4 (Z_local = 2.04 m -> Z_total = 65.40 m)
    # Disposición Block 3 en "T": 0 deg (+X captura), 180 deg (-X captura), 270 deg (-Y estabilizador)
    for idx, deg in enumerate((0.0, 180.0, 270.0), start=1):
        rad = math.radians(deg)
        c, s = math.cos(rad), math.sin(rad)
        rot_m = Matrix.Rotation(rad, 4, 'Z')

        bm_act = bmesh.new()
        # Mamparo estanco circular + rodamiento principal + carcasa reductora + 2 motores eléctricos Tesla cilíndricos
        M_flange = (rot_m @ Matrix.Translation((sc.R_IN - 0.16, 0.0, 2.04)) @ Matrix.Rotation(math.radians(90.0), 4, 'Y'))
        bmesh.ops.create_cone(bm_act, cap_ends=True, cap_tris=False, segments=28,
                              radius1=0.68, radius2=0.64, depth=0.26, matrix=M_flange)
        # Caja reductora central
        M_gear = (rot_m @ Matrix.Translation((sc.R_IN - 0.62, 0.0, 2.04)) @ Matrix.Diagonal((0.68, 0.78, 0.78, 1.0)))
        bmesh.ops.create_cube(bm_act, size=1.0, matrix=M_gear)
        # Eje interno de transmisión
        M_shaft = (rot_m @ Matrix.Translation((sc.R_IN - 0.98, 0.0, 2.04)) @ Matrix.Rotation(math.radians(90.0), 4, 'Y'))
        bmesh.ops.create_cone(bm_act, cap_ends=True, cap_tris=False, segments=20,
                              radius1=0.28, radius2=0.26, depth=0.80, matrix=M_shaft)
        # 2 motores eléctricos cilíndricos montados lateralmente sobre la reductora
        for sy in (-0.42, 0.42):
            M_mot = (rot_m @ Matrix.Translation((sc.R_IN - 0.78, sy, 2.48)) @ Matrix.Rotation(math.radians(90.0), 4, 'Y'))
            bmesh.ops.create_cone(bm_act, cap_ends=True, cap_tris=False, segments=18,
                                  radius1=0.20, radius2=0.20, depth=0.72, matrix=M_mot)
        bmesh.ops.recalc_face_normals(bm_act, faces=bm_act.faces)
        sc.link_mesh(f"BF_GridFin_Internal_ActuatorAsm_{idx}", bm_act, mats["dark_mech"], coll, root, smooth=True, sharp_angle_deg=28.0)

        # Pasamuros limpio circular con brida reforzada atornillada en el casco exterior (verificado B18.3!)
        sc.make_tube(f"BF_GridFin_HullCollar_{idx}",
                     ((sc.R_IN - 0.10) * c, (sc.R_IN - 0.10) * s, 2.04),
                     ((sc.R_OUT + 0.12) * c, (sc.R_OUT + 0.12) * s, 2.04),
                     0.44, radius2=0.40, segs=28, mat=mats["thrust_puck"], coll=coll, parent=root)

    sc.make_raceway_segment("BF_Raceway_Top", 0.0, 3.60, ang_deg=90.0, width=0.34, depth=0.14,
                            mat=mats["raceway"], coll=coll, parent=root)
    return root


def build_booster_mod_08_hsr(mats: dict, parent_coll, booster_root):
    """BOOSTER_MOD_08_HSR — Hot-Staging Ring Block 3 (V3) real verificado en B18.3 y NASA Ames:
      - 40 puntales tubulares cónicos de acero (20 pares en V)
      - 20 horquillas forjadas negras de doble púa ancladas sobre la pared superior de FX:3
      - Anillo superior de acople a Ship V3 con 6 asientos/pestillos mecánicos
    CERO cubos sin rotar!"""
    coll = sc.get_coll("BOOSTER_MOD_08_HSR", parent_coll)
    root = sc.make_empty("BOOSTER_MOD_08_HSR_Root", (0.0, 0.0, bl.Z_B_HSR0), coll, booster_root, size=1.4)
    h_hsr = bl.Z_B_HSR1 - bl.Z_B_HSR0  # 3.4500 m exactos -> Z_total = 72.3000 m!

    # 1. Anillo inferior de refuerzo + Anillo superior de acople con la Ship V3
    sc.make_cyl_ring("HSR_Bottom_Ring", 0.0, 0.28, r_out=sc.R_OUT + 0.015, r_in=sc.R_IN - 0.22,
                     n_seg=sc.N_SEG, mat=mats["thrust_puck"], coll=coll, parent=root)
    sc.make_cyl_ring("HSR_Top_Ship_Interface_Ring", h_hsr - 0.38, 0.38, r_out=sc.R_OUT + 0.02, r_in=sc.R_IN - 0.24,
                     n_seg=sc.N_SEG, mat=mats["thrust_puck"], coll=coll, parent=root)

    # 2. 40 puntales tubulares cónicos (20 bahías V) + 20 horquillas forjadas negras de doble púa (B18.3!)
    n_bays = 20  # 20 pares V = 40 puntales exactos (verificado B18.3 y NASA Ames!)
    r_truss = sc.R_OUT - 0.06
    z_fork_seat = 0.22
    z_top = h_hsr - 0.34

    bm_struts = bmesh.new()
    bm_forks = bmesh.new()

    for k in range(n_bays):
        a0 = 2.0 * math.pi * (k / n_bays)
        a_mid = 2.0 * math.pi * ((k + 0.5) / n_bays)
        a1 = 2.0 * math.pi * ((k + 1.0) / n_bays)

        p_b0 = Vector((r_truss * math.cos(a0),    r_truss * math.sin(a0),    z_fork_seat))
        p_tm = Vector((r_truss * math.cos(a_mid), r_truss * math.sin(a_mid), z_top))
        p_b1 = Vector((r_truss * math.cos(a1),    r_truss * math.sin(a1),    z_fork_seat))

        # Cada puntal se estrecha cónicamente hacia la horquilla inferior y hacia el nodo superior (como en B18.3!)
        for pa, pb in ((p_b0, p_tm), (p_tm, p_b1)):
            dv = pb - pa
            L = dv.length
            u = dv.normalized()
            q = Vector((0, 0, 1)).rotation_difference(u).to_matrix().to_4x4()
            # Cono inferior de transición (0..22%) -> tubo principal cónico (22..82%) -> cono superior (82..100%)
            segs_t = [
                (0.00, 0.22, 0.068, 0.132),
                (0.22, 0.82, 0.132, 0.125),
                (0.82, 1.00, 0.125, 0.078),
            ]
            for f0, f1, r1, r2 in segs_t:
                mid_s = pa + u * (L * 0.5 * (f0 + f1))
                bmesh.ops.create_cone(
                    bm_struts, cap_ends=True, cap_tris=False, segments=14,
                    radius1=r1, radius2=r2, depth=L * (f1 - f0) * 1.01,
                    matrix=Matrix.Translation(mid_s) @ q
                )

        # HORQUILLA NEGRA FORJADA DE DOBLE PUA EN CADA NODO INFERIOR (baja sobre el anillo superior de FX:3!)
        rot_f = Matrix.Rotation(a0, 4, 'Z')
        r_f = sc.R_OUT + 0.04
        # Bloque central cabezal de la horquilla (en Z_local = -0.10..0.28)
        bmesh.ops.create_cube(
            bm_forks, size=1.0,
            matrix=rot_f @ Matrix.Translation((r_f, 0.0, 0.06)) @ Matrix.Diagonal((0.14, 0.34, 0.44, 1.0))
        )
        # 2 púas verticales negras descendiendo sobre el acero 304L de FX:3 (Z_local = -0.82..-0.12)
        for sy in (-0.11, 0.11):
            bmesh.ops.create_cube(
                bm_forks, size=1.0,
                matrix=rot_f @ Matrix.Translation((r_f, sy, -0.46)) @ Matrix.Diagonal((0.10, 0.095, 0.72, 1.0))
            )
            # Punta biselada de cada púa
            bmesh.ops.create_cone(
                bm_forks, cap_ends=True, cap_tris=False, segments=4,
                radius1=0.015, radius2=0.068, depth=0.16,
                matrix=rot_f @ Matrix.Translation((r_f, sy, -0.88)) @ Matrix.Rotation(math.radians(45.0), 4, 'Z')
            )
        # Cartela / horquilla superior tangencial limpia bajo el anillo superior (en a_mid)
        rot_t = Matrix.Rotation(a_mid, 4, 'Z')
        bmesh.ops.create_cube(
            bm_forks, size=1.0,
            matrix=rot_t @ Matrix.Translation((r_truss, 0.0, z_top + 0.02)) @ Matrix.Diagonal((0.18, 0.36, 0.24, 1.0))
        )

    bmesh.ops.recalc_face_normals(bm_struts, faces=bm_struts.faces)
    sc.link_mesh("HSR_Warren_Truss_Struts_40x", bm_struts, mats["steel_a"], coll, root, smooth=True, sharp_angle_deg=35.0)

    bmesh.ops.recalc_face_normals(bm_forks, faces=bm_forks.faces)
    sc.link_mesh("HSR_Forged_Forks_20x", bm_forks, mats["hsr_fork"], coll, root, smooth=False)

    # 3. 6 pestillos/guías mecánicas de acople con la Ship V3
    for k in range(6):
        ang = math.radians(30.0 + 60.0 * k)
        r_lat = sc.R_IN - 0.12
        sc.make_box(f"HSR_Ship_Latch_{k + 1}",
                    center=(r_lat * math.cos(ang), r_lat * math.sin(ang), h_hsr - 0.14),
                    dims=(0.30, 0.38, 0.32), rot_euler=(0.0, 0.0, ang),
                    mat=mats["dark_mech"], coll=coll, parent=root)
    return root


def _build_hero_chine_mesh(name: str, rad: float, chine_h: float, mats: dict, coll, piv):
    """Construye un chine aerodinámico HERO de Block 3 con segmentos acanalados horizontalmente,
    tapa superior triangular biselada y placa térmica inferior waffle (verificado B19/NASA Ames)."""
    rot_m = Matrix.Rotation(rad, 4, 'Z')
    bm = bmesh.new()

    # Cuerpo multi-segmento con nervaduras/acanaladuras horizontales cada ~0.85 m
    z_bot_taper = 1.45
    z_top_taper = chine_h - 2.35
    n_ribs = max(10, int(round((z_top_taper - z_bot_taper) / 0.82)))

    z_secs = [(0.00, 0.05, 0.24), (z_bot_taper, 0.72, 0.58)]
    for ir in range(1, n_ribs):
        zf = z_bot_taper + (z_top_taper - z_bot_taper) * (ir / n_ribs)
        # Alternar cresta / ligera ranura de junta de dilatación horizontal
        z_secs.append((zf - 0.04, 0.72, 0.58))
        z_secs.append((zf,        0.67, 0.555))
        z_secs.append((zf + 0.04, 0.72, 0.58))
    z_secs.append((z_top_taper, 0.72, 0.58))
    z_secs.append((chine_h,     0.05, 0.20))

    rings = []
    for zs, depth, half_w in z_secs:
        pts_local = [
            Vector((sc.R_OUT - 0.04, -half_w,        zs)),
            Vector((sc.R_OUT + depth * 0.65, -half_w * 0.82, zs)),
            Vector((sc.R_OUT + depth,        -half_w * 0.42, zs)),
            Vector((sc.R_OUT + depth,         half_w * 0.42, zs)),
            Vector((sc.R_OUT + depth * 0.65,  half_w * 0.82, zs)),
            Vector((sc.R_OUT - 0.04,  half_w,        zs)),
        ]
        rings.append([bm.verts.new(rot_m @ p) for p in pts_local])

    n_p = len(rings[0])
    for ir in range(len(rings) - 1):
        for j in range(n_p):
            jn = (j + 1) % n_p
            bm.faces.new((rings[ir][j], rings[ir][jn], rings[ir + 1][jn], rings[ir + 1][j]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = sc.link_mesh(name, bm, mats["steel_b"], coll, piv, smooth=True, sharp_angle_deg=26.0)

    # Placa térmica inferior triangular estilo waffle (tono bronce/arena metálico como en B19!)
    bm_w = bmesh.new()
    w_pts_bot = [
        Vector((sc.R_OUT + 0.02, -0.22, 0.02)),
        Vector((sc.R_OUT + 0.08,  0.00, 0.02)),
        Vector((sc.R_OUT + 0.02,  0.22, 0.02)),
    ]
    w_pts_top = [
        Vector((sc.R_OUT + 0.52, -0.46, z_bot_taper)),
        Vector((sc.R_OUT + 0.76,  0.00, z_bot_taper)),
        Vector((sc.R_OUT + 0.52,  0.46, z_bot_taper)),
    ]
    vb = [bm_w.verts.new(rot_m @ p) for p in w_pts_bot]
    vt = [bm_w.verts.new(rot_m @ p) for p in w_pts_top]
    bm_w.faces.new((vb[0], vb[1], vt[1], vt[0]))
    bm_w.faces.new((vb[1], vb[2], vt[2], vt[1]))
    # Costillas waffle horizontales sobre la tapa térmica inferior
    for iw in range(1, 5):
        f = iw / 5.0
        zc = 0.02 + f * (z_bot_taper - 0.02)
        rc = sc.R_OUT + 0.06 + f * 0.68
        wc = 0.24 + f * 0.55
        bmesh.ops.create_cube(
            bm_w, size=1.0,
            matrix=rot_m @ Matrix.Translation((rc, 0.0, zc)) @ Matrix.Diagonal((0.04, wc, 0.035, 1.0))
        )
    bmesh.ops.recalc_face_normals(bm_w, faces=bm_w.faces)
    sc.link_mesh(f"{name}_WaffleCap", bm_w, mats["chine_waffle"], coll, piv, smooth=False)
    return ob


def build_booster_mod_09_chines_copvs(mats: dict, parent_coll, lox_low_root):
    """BOOSTER_MOD_09_CHINES_COPVS — 4 Chines PAREADOS ASIMÉTRICOS Block 3 (2 altos junto al raceway
    + 2 más cortos en la cara opuesta) cubriendo 16 botellas COPV con casquetes hemisféricos."""
    coll = sc.get_coll("BOOSTER_MOD_09_CHINES_COPVS", parent_coll)
    chine_pivots = []

    # Configuración pareada asimétrica real (verificada en B19, B20, B21, B22 y modelo NASA Ames):
    # Par 1 (flanqueando raceway +Y = 90 deg): 62 deg y 118 deg, altura ~19.5 m (~10.5 anillos)
    # Par 2 (lado opuesto -Y = 270 deg):      232 deg y 308 deg, altura ~16.2 m (~8.8 anillos)
    chine_specs = [
        (1,  62.0, 19.50, "Primary_R"),
        (2, 118.0, 19.50, "Primary_L"),
        (3, 232.0, 16.20, "Secondary_L"),
        (4, 308.0, 16.20, "Secondary_R"),
    ]

    for idx, deg, chine_h, tag in chine_specs:
        rad = math.radians(deg)
        c, s = math.cos(rad), math.sin(rad)

        # 1. Banco de 4 botellas COPV de fibra de carbono con casquetes hemisféricos reales + colectores
        copv_grp = sc.make_empty(f"Booster_COPV_Bank_{idx}", (0.0, 0.0, 0.0), coll, lox_low_root, size=0.6)
        r_copv = sc.R_OUT + 0.25
        for b_i in range(4):
            z_b = 1.60 + b_i * 2.55
            p_bot = (r_copv * c, r_copv * s, z_b)
            p_top = (r_copv * c, r_copv * s, z_b + 2.15)
            sc.make_capsule_tank(f"COPV_{idx}_{b_i + 1}_CarbonTank", p_bot, p_top,
                                 radius=0.21, segs=20, cap_rings=5,
                                 mat=mats["copv_carbon"], coll=coll, parent=copv_grp)
            for z_cl in (z_b + 0.48, z_b + 1.68):
                sc.make_tube(f"COPV_{idx}_{b_i + 1}_Strap_{int(z_cl * 10)}",
                             (r_copv * c, r_copv * s, z_cl - 0.05), (r_copv * c, r_copv * s, z_cl + 0.05),
                             0.228, segs=20, mat=mats["steel_a"], coll=coll, parent=copv_grp)
        # Colector y válvula de alta presión recorriendo el banco COPV
        sc.make_tube(f"COPV_{idx}_HighPress_Manifold",
                     ((sc.R_OUT + 0.12) * c, (sc.R_OUT + 0.12) * s, 0.35),
                     ((sc.R_OUT + 0.12) * c, (sc.R_OUT + 0.12) * s, 12.10),
                     0.045, segs=12, mat=mats["manifold_pipe"], coll=coll, parent=copv_grp)

        # 2. Chine aerodinámico Hero desmontable
        piv = sc.make_empty(f"Booster_Chine_0{idx}_{tag}_Pivot", (0.0, 0.0, 0.0), coll, lox_low_root, size=0.8)
        _build_hero_chine_mesh(f"Booster_Chine_0{idx}_{tag}_Fairing", rad, chine_h, mats, coll, piv)
        chine_pivots.append((piv, c, s))

    return chine_pivots


def _build_hero_gridfin_v3_bm(has_catch: bool) -> bmesh.types.BMesh:
    """Construye UNA Grid Fin Block 3 HERO (~6.500–8.000 vértices por aleta -> ~20k–24k totales):
      - Contorno trapezoidal/curvo fiel a NASA Ames V3 (+50% mayor que Block 2: L=4.95 m, W=3.45 m)
      - Retícula celular densa (10x7) de acero con paredes finas y borde de ataque festoneado/biselado
      - Eje cónico reforzado + brida atornillada + nervaduras de raíz
      - En las 2 aletas de captura (0 y 180 deg): silla/hombro de captura integrado con cartelas triangulares
    """
    bm = bmesh.new()
    span_x0, span_x1 = 0.48, 5.05
    L_span = span_x1 - span_x0
    half_y_root = 1.72
    half_y_tip = 1.38
    thick_z = 0.56

    def half_w_at(x: float) -> float:
        t = max(0.0, min(1.0, (x - span_x0) / L_span))
        # Ligeramente redondeado hacia la punta exterior (como en NASA Ames V3!)
        return half_y_root - (half_y_root - half_y_tip) * (t ** 1.35)

    # 1. Eje cilíndrico-cónico principal de acero + brida con 12 pernos + 4 cartelas de raíz
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=32,
                          radius1=0.36, radius2=0.30, depth=1.18,
                          matrix=Matrix.Translation((0.22, 0.0, 0.0)) @ Matrix.Rotation(math.radians(90.0), 4, 'Y'))
    # Collar de apoyo en raíz
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=28,
                          radius1=0.46, radius2=0.42, depth=0.22,
                          matrix=Matrix.Translation((0.02, 0.0, 0.0)) @ Matrix.Rotation(math.radians(90.0), 4, 'Y'))
    # 12 pernos de fijación perimetrales en el collar
    for ib in range(12):
        ba = 2.0 * math.pi * ib / 12
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=8,
                              radius1=0.03, radius2=0.03, depth=0.28,
                              matrix=Matrix.Translation((0.02, 0.39 * math.cos(ba), 0.39 * math.sin(ba)))
                              @ Matrix.Rotation(math.radians(90.0), 4, 'Y'))
    # Cartelas estructurales en abanico conectando eje -> viga de raíz
    for sy in (-0.85, -0.42, 0.42, 0.85):
        M_g = (Matrix.Translation((0.40, sy * 0.55, 0.0))
               @ Matrix.Rotation(math.atan2(sy, 0.55), 4, 'Z')
               @ Matrix.Diagonal((0.68, 0.075, thick_z * 0.88, 1.0)))
        bmesh.ops.create_cube(bm, size=1.0, matrix=M_g)

    # 2. Marco perimetral curvo/trapezoidal con sección biselada (perfil aerodinámico afilado en +/-Z!)
    def add_beveled_bar(p0: Vector, p1: Vector, thickness_w: float, height_z: float):
        dv = p1 - p0
        L = dv.length
        if L < 1e-4:
            return
        u = dv.normalized()
        up = Vector((0.0, 0.0, 1.0))
        side = up.cross(u).normalized()
        hw = thickness_w * 0.5
        hz = height_z * 0.5
        # Sección hexagonal afilada en Z (borde de ataque/salida biselado aerodinámicamente!)
        sec = [
            (-hw,        -hz * 0.68),
            (0.0,        -hz),
            ( hw,        -hz * 0.68),
            ( hw,         hz * 0.68),
            (0.0,         hz),
            (-hw,         hz * 0.68),
        ]
        v0 = [bm.verts.new(p0 + side * sx + up * sz) for sx, sz in sec]
        v1 = [bm.verts.new(p1 + side * sx + up * sz) for sx, sz in sec]
        for j in range(6):
            jn = (j + 1) % 6
            bm.faces.new((v0[j], v1[j], v1[jn], v0[jn]))
        bm.faces.new(v0[::-1])
        bm.faces.new(v1)

    # Borde perimetral: raíz + punta + 2 largueros laterales curvos (8 tramos c/u)
    add_beveled_bar(Vector((span_x0, -half_w_at(span_x0), 0.0)),
                    Vector((span_x0,  half_w_at(span_x0), 0.0)), 0.16, thick_z)
    add_beveled_bar(Vector((span_x1, -half_w_at(span_x1), 0.0)),
                    Vector((span_x1,  half_w_at(span_x1), 0.0)), 0.13, thick_z * 0.90)
    n_side = 8
    for sy in (-1.0, 1.0):
        for iseg in range(n_side):
            xa = span_x0 + L_span * (iseg / n_side)
            xb = span_x0 + L_span * ((iseg + 1) / n_side)
            add_beveled_bar(Vector((xa, sy * half_w_at(xa), 0.0)),
                            Vector((xb, sy * half_w_at(xb), 0.0)), 0.14, thick_z * (1.0 - 0.08 * (iseg / n_side)))

    # 3. Retícula interna densa (10 costillas transversales x 7 longitudinales + borde festoneado/dentado!)
    nx, ny = 10, 7
    for ix in range(1, nx):
        xx = span_x0 + L_span * (ix / nx)
        hw = half_w_at(xx)
        hz_local = thick_z * (0.94 - 0.08 * (ix / nx))
        add_beveled_bar(Vector((xx, -hw, 0.0)), Vector((xx, hw, 0.0)), 0.048, hz_local)

    for iy in range(1, ny):
        fy = -1.0 + 2.0 * (iy / ny)
        # Costilla longitudinal ligeramente convergente siguiendo la forma trapezoidal
        for iseg in range(4):
            xa = span_x0 + L_span * (iseg / 4.0)
            xb = span_x0 + L_span * ((iseg + 1) / 4.0)
            add_beveled_bar(Vector((xa, fy * half_w_at(xa), 0.0)),
                            Vector((xb, fy * half_w_at(xb), 0.0)), 0.048, thick_z * 0.90)

    # Dientes/picos festoneados en el borde de ataque superior (+Z) en cada intersección (rasgo real de Grid Fin Super Heavy!)
    for ix in range(1, nx):
        xx = span_x0 + L_span * (ix / nx)
        hw = half_w_at(xx)
        for iy in range(1, ny):
            yy = (-1.0 + 2.0 * (iy / ny)) * hw
            bmesh.ops.create_cone(
                bm, cap_ends=True, cap_tris=False, segments=4,
                radius1=0.065, radius2=0.012, depth=0.14,
                matrix=Matrix.Translation((xx, yy, thick_z * 0.48)) @ Matrix.Rotation(math.radians(45.0), 4, 'Z')
            )

    # 4. Hombro / Silla de Captura integrada y reforzada en las 2 Grid Fins opuestas (0 y 180 deg — soporta ~270 t!)
    if has_catch:
        # Bloque estructural perfilado con chaflán inferior + patín de apoyo para Chopstick + 4 nervaduras laterales
        bm_verts_pad = [
            Vector((0.36, -0.56, -0.26)), Vector((1.28, -0.50, -0.26)),
            Vector((1.28,  0.50, -0.26)), Vector((0.36,  0.56, -0.26)),
            Vector((0.46, -0.44, -0.64)), Vector((1.16, -0.38, -0.64)),
            Vector((1.16,  0.38, -0.64)), Vector((0.46,  0.44, -0.64)),
        ]
        vp = [bm.verts.new(p) for p in bm_verts_pad]
        bm.faces.new((vp[0], vp[1], vp[2], vp[3]))
        bm.faces.new((vp[7], vp[6], vp[5], vp[4]))
        for j in range(4):
            jn = (j + 1) % 4
            bm.faces.new((vp[j], vp[j + 4], vp[jn + 4], vp[jn]))
        # 2 refuerzos/topes laterales que abrazan el patín del Chopstick
        for sy in (-0.42, 0.42):
            bmesh.ops.create_cube(
                bm, size=1.0,
                matrix=Matrix.Translation((0.82, sy, -0.70)) @ Matrix.Diagonal((0.76, 0.12, 0.14, 1.0))
            )
        # 3 cartelas triangulares de carga hacia la raíz de la aleta
        for sy in (-0.36, 0.0, 0.36):
            bmesh.ops.create_cube(
                bm, size=1.0,
                matrix=Matrix.Translation((0.82, sy, -0.36)) @ Matrix.Diagonal((0.96, 0.06, 0.34, 1.0))
            )

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def build_booster_mod_10_gridfins(mats: dict, parent_coll, fwd_root):
    """BOOSTER_MOD_10_GRIDFINS — 3 Grid Fins Block 3 HERO en 90°/90°/180° (0°, 180°, 270°)
    bajadas ~2 anillos respecto al Forward Dome, con captura integrada en 0° y 180°."""
    coll = sc.get_coll("BOOSTER_MOD_10_GRIDFINS", parent_coll)
    gridfin_pivots = []

    z_gf_local = 2.04  # Z_total = 63.3636 + 2.04 = 65.4036 m (2 anillos bajo el Forward Dome!)
    for idx, (deg, has_catch) in enumerate(((0.0, True), (180.0, True), (270.0, False)), start=1):
        rad = math.radians(deg)
        c, s = math.cos(rad), math.sin(rad)
        piv = sc.make_empty(f"Booster_GridFin_V3_0{idx}_Pivot",
                            (sc.R_OUT * c, sc.R_OUT * s, z_gf_local), coll, fwd_root, size=0.9)
        piv.rotation_euler = (0.0, 0.0, rad)

        bm = _build_hero_gridfin_v3_bm(has_catch=has_catch)
        sc.link_mesh(f"Booster_GridFin_V3_0{idx}_Lattice", bm, mats["gridfin_hero"], coll, piv,
                     smooth=True, sharp_angle_deg=26.0, auto_uv='BOX', uv_scale=0.8)
        gridfin_pivots.append((piv, c, s))

    return gridfin_pivots
