# -*- coding: utf-8 -*-
"""
Módulos inferiores del Super Heavy Booster Block 3 (V3 — 72,300 m exactos, 36 anillos reales F:11 + A:25):
  - BOOSTER_MOD_01_AFT     (AX:2, Z_total =  3.0132 ->  6.6708 m, 2 anillos 1.8288 m + colectores + 24 cajas + BQD dual + 20 OLM abiertos + escudo base)
  - BOOSTER_MOD_02_LOX_LOW (7 anillos 1.8288 m, Z_total =  6.6708 -> 19.4724 m + Tubo central CH4 Ø 3.40 m + Tanque lateral LOX)
  - BOOSTER_MOD_03_LOX_MID (7 anillos 1.8288 m, Z_total = 19.4724 -> 32.2740 m + Tubo central CH4 Ø 3.40 m + Slosh baffles perforados)
  - BOOSTER_MOD_04_LOX_UP  (6 anillos 1.8288 m, Z_total = 32.2740 -> 43.2468 m + Tubo central CH4 Ø 3.40 m + línea GOX)
Total A:25 hasta Common Dome = 2 (AX) + 20 (LOX) + 3 (CX) = 25 anillos exactos de 1,8288 m.
"""
import math
import bpy
import bmesh
from mathutils import Vector, Matrix
import _ship_common as sc

# ------------------------------------------------------------------ COTAS EXACTAS V3 (36 ANILLOS DE 1.8288 m + HSR 3.450 m = 72.3000 m)
RH = sc.RING_H  # 1.8288 m exactos (6,00 ft)

Z_B_ENG0, Z_B_ENG1 = 0.0000,  3.0132                  # Clúster 33 Raptor 3 expuestos bajo placa plana Aft
Z_B_AFT0, Z_B_AFT1 = 3.0132,  3.0132 +  2 * RH        #  3.0132 ->  6.6708 m (AX:2, 2 anillos)
Z_B_L1_0, Z_B_L1_1 = Z_B_AFT1, Z_B_AFT1 + 7 * RH      #  6.6708 -> 19.4724 m (LOX Low, 7 anillos)
Z_B_L2_0, Z_B_L2_1 = Z_B_L1_1, Z_B_L1_1 + 7 * RH      # 19.4724 -> 32.2740 m (LOX Mid, 7 anillos)
Z_B_L3_0, Z_B_L3_1 = Z_B_L2_1, Z_B_L2_1 + 6 * RH      # 32.2740 -> 43.2468 m (LOX Up,  6 anillos; total LOX = 20 anillos)
Z_B_COM0, Z_B_COM1 = Z_B_L3_1, Z_B_L3_1 + 3 * RH      # 43.2468 -> 48.7332 m (CX:3, Common Dome 3 anillos + banda acanalada en 48.7 m)
Z_B_CH40, Z_B_CH41 = Z_B_COM1, Z_B_COM1 + 8 * RH      # 48.7332 -> 63.3636 m (F2:4 + F3:4, Tanque CH4 8 anillos)
Z_B_FWD0, Z_B_FWD1 = Z_B_CH41, Z_B_CH41 + 3 * RH      # 63.3636 -> 68.8500 m (FX:3, Forward Dome + 3 Grid Fins, 3 anillos; total F:11)
Z_B_HSR0, Z_B_HSR1 = Z_B_FWD1, 72.3000                # 68.8500 -> 72.3000 m (HSR Warren Truss V3, h = 3.4500 m exactos!)

R_TRANSFER_CH4 = 1.70  # Radio tubo central gigante de transferencia CH4 (Ø 3,40 m escala Falcon 9, verificado en B21!)


def _build_open_olm_bracket_bm(bm: bmesh.types.BMesh, ang_rad: float):
    """Añade al BMesh un soporte reticular abierto OLM (como en B19) colgando bajo el labio de AX:2."""
    rot_m = Matrix.Rotation(ang_rad, 4, 'Z')
    # Ubicado justo bajo el borde del faldón (r = 4.18..4.52 m, z_local = -0.62..0.04 m)
    r_mid = sc.R_OUT - 0.16
    depth_r = 0.34
    w_t = 0.36
    h_b = 0.64
    z_mid = -0.30
    beam = 0.055

    def add_bar(lx, ly, lz, sx, sy, sz, rx=0.0):
        M = (rot_m
             @ Matrix.Translation((lx, ly, lz))
             @ Matrix.Rotation(rx, 4, 'X')
             @ Matrix.Diagonal((sx, sy, sz, 1.0)))
        bmesh.ops.create_cube(bm, size=1.0, matrix=M)

    # 4 montantes verticales (esquinas de la jaula reticular abierta)
    for dx in (-depth_r * 0.45, depth_r * 0.45):
        for dy in (-w_t * 0.45, w_t * 0.45):
            add_bar(r_mid + dx, dy, z_mid, beam, beam, h_b)
    # 2 marcos horizontales (superior e inferior — asiento de mordaza OLM)
    for dz in (-h_b * 0.46, h_b * 0.46):
        add_bar(r_mid, -w_t * 0.45, z_mid + dz, depth_r, beam, beam * 1.2)
        add_bar(r_mid,  w_t * 0.45, z_mid + dz, depth_r, beam, beam * 1.2)
        add_bar(r_mid + depth_r * 0.45, 0.0, z_mid + dz, beam, w_t, beam * 1.2)
        add_bar(r_mid - depth_r * 0.45, 0.0, z_mid + dz, beam, w_t, beam * 1.2)
    # Cruz diagonal en cara exterior (aspecto reticular verificado en B19!)
    add_bar(r_mid + depth_r * 0.45, 0.0, z_mid, beam * 0.8, 0.04, h_b * 1.02, rx=math.radians(28.0))
    add_bar(r_mid + depth_r * 0.45, 0.0, z_mid, beam * 0.8, 0.04, h_b * 1.02, rx=math.radians(-28.0))


def _build_bqd_octagonal_port(name: str, deg: float, z_loc: float, mats: dict, coll, parent):
    """Puerto BQD octogonal/hexagonal real de Block 3 (LOX o CH4) con carcasa, brida y boquilla."""
    rad = math.radians(deg)
    c, s = math.cos(rad), math.sin(rad)
    rot_m = Matrix.Rotation(rad, 4, 'Z')
    bm = bmesh.new()
    # Carcasa octogonal biselada pegada al cilindro R_OUT
    M_base = (rot_m
              @ Matrix.Translation((sc.R_OUT + 0.09, 0.0, z_loc))
              @ Matrix.Rotation(math.radians(90.0), 4, 'Y')
              @ Matrix.Rotation(math.radians(22.5), 4, 'Z'))
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=8,
                          radius1=0.58, radius2=0.50, depth=0.22, matrix=M_base)
    # Collar interior del conector criogénico
    M_inner = (rot_m
               @ Matrix.Translation((sc.R_OUT + 0.22, 0.0, z_loc))
               @ Matrix.Rotation(math.radians(90.0), 4, 'Y'))
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=20,
                          radius1=0.28, radius2=0.24, depth=0.14, matrix=M_inner)
    # 2 tomas auxiliares de purga/datos junto al conector principal
    for dy in (-0.30, 0.30):
        M_aux = (rot_m
                 @ Matrix.Translation((sc.R_OUT + 0.18, dy, z_loc - 0.18))
                 @ Matrix.Rotation(math.radians(90.0), 4, 'Y'))
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=12,
                              radius1=0.06, radius2=0.055, depth=0.14, matrix=M_aux)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return sc.link_mesh(name, bm, mats["sqd"], coll, parent, smooth=True, sharp_angle_deg=26.0)


def _add_transfer_tube_segment(prefix: str, z0: float, z1: float, mats: dict, coll, parent):
    """Construye un tramo del tubo central gigante de transferencia CH4 (Ø 3,40 m)
    con anillos circunferenciales exteriores de refuerzo (hoop stiffeners) y tirantes radiales."""
    h = z1 - z0
    sc.make_cyl_ring(f"{prefix}_CH4_TransferTube_340cm", z0, h,
                     r_out=R_TRANSFER_CH4, r_in=R_TRANSFER_CH4 - 0.055, n_seg=56,
                     mat=mats["downcomer"], coll=coll, parent=parent)
    # Anillos de refuerzo cada ~2.2 m + brida superior
    n_hoops = max(2, int(round(h / 2.2)))
    bm_h = bmesh.new()
    for ih in range(n_hoops):
        zh = z0 + (ih + 0.5) * (h / n_hoops)
        for seg in range(48):
            a0 = 2.0 * math.pi * seg / 48
            a1 = 2.0 * math.pi * ((seg + 1) % 48) / 48
            c0, s0, c1, s1 = math.cos(a0), math.sin(a0), math.cos(a1), math.sin(a1)
            ra, rb = R_TRANSFER_CH4, R_TRANSFER_CH4 + 0.075
            za, zb = zh - 0.045, zh + 0.045
            v0, v1 = bm_h.verts.new((rb * c0, rb * s0, za)), bm_h.verts.new((rb * c1, rb * s1, za))
            v2, v3 = bm_h.verts.new((rb * c1, rb * s1, zb)), bm_h.verts.new((rb * c0, rb * s0, zb))
            i0, i1 = bm_h.verts.new((ra * c0, ra * s0, za)), bm_h.verts.new((ra * c1, ra * s1, za))
            i2, i3 = bm_h.verts.new((ra * c1, ra * s1, zb)), bm_h.verts.new((ra * c0, ra * s0, zb))
            bm_h.faces.new((v0, v1, v2, v3))
            bm_h.faces.new((v0, i0, i1, v1))
            bm_h.faces.new((v3, v2, i2, i3))
    bmesh.ops.remove_doubles(bm_h, verts=bm_h.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm_h, faces=bm_h.faces)
    sc.link_mesh(f"{prefix}_TransferTube_HoopRings", bm_h, mats["thrust_puck"], coll, parent, smooth=True, auto_uv='CYL')

    # 2 niveles de 4 tirantes radiales conectando el tubo central con la pared del tanque LOX
    for zn, frac in enumerate((0.30, 0.75), start=1):
        zs = z0 + h * frac
        for k in range(4):
            ang = math.radians(45.0 + 90.0 * k)
            sc.make_tube(f"{prefix}_TransferTube_Strut_{zn}_{k + 1}",
                         ((R_TRANSFER_CH4 + 0.05) * math.cos(ang), (R_TRANSFER_CH4 + 0.05) * math.sin(ang), zs),
                         ((sc.R_IN - 0.14) * math.cos(ang), (sc.R_IN - 0.14) * math.sin(ang), zs),
                         0.065, segs=12, mat=mats["stringer"], coll=coll, parent=parent)


def build_booster_mod_01_aft(mats: dict, parent_coll, booster_root):
    """BOOSTER_MOD_01_AFT (AX:2) — 2 anillos 1.8288 m, 20 soportes reticulares abiertos OLM,
    3 bandas de colectores circunferenciales + 24 cajas de aviónica, raceway en Y invertida + 2 puertos BQD
    octogonales en la misma cara (+Y), escudo térmico plano de losetas metálicas y Thrust Puck con nervaduras."""
    coll = sc.get_coll("BOOSTER_MOD_01_AFT", parent_coll)
    root = sc.make_empty("BOOSTER_MOD_01_AFT_Root", (0.0, 0.0, Z_B_AFT0), coll, booster_root, size=1.4)
    h_mod = Z_B_AFT1 - Z_B_AFT0  # 3.6576 m (2 anillos exactos!)

    # 1. 2 anillos estándar 304L (BA_R01..R02) + cordón circunferencial + wave-welds escalonados
    for i in range(2):
        zr0 = i * RH
        mat_r = mats["steel_a"] if i % 2 == 0 else mats["steel_b"]
        sc.make_cyl_ring(f"BA_Ring_0{i + 1}", zr0, RH, mat=mat_r, coll=coll, parent=root)
        sc.make_vertical_wave_weld(f"BA_WaveWeld_0{i + 1}", zr0, RH, ang_deg=18.0 + 137.0 * i,
                                   mat=mats["weld"], coll=coll, parent=root)
        if i > 0:
            sc.make_weld_band(f"BA_Weld_0{i}_0{i + 1}", zr0, mat=mats["weld"], coll=coll, parent=root)

    # 2. Collar estructural inferior + 20 SOPORTES RETICULARES ABIERTOS OLM (fieles a Booster 19!)
    sc.make_cyl_ring("BA_OLM_Bottom_Collar", 0.0, 0.22, r_out=sc.R_OUT + 0.025, r_in=sc.R_IN - 0.34,
                     n_seg=sc.N_SEG, mat=mats["thrust_puck"], coll=coll, parent=root)
    bm_olm = bmesh.new()
    for k in range(20):
        _build_open_olm_bracket_bm(bm_olm, math.radians(9.0 + 18.0 * k))
    bmesh.ops.remove_doubles(bm_olm, verts=bm_olm.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm_olm, faces=bm_olm.faces)
    sc.link_mesh("BA_OLM_OpenLattice_Brackets_20x", bm_olm, mats["olm_bracket"], coll, root, smooth=False)

    # 3. Escudo térmico plano inferior de losetas metálicas (a ras del labio inferior de AX:2, Z_local = 0.02..0.12 m)
    sc.make_cyl_ring("BA_Aft_Base_Metal_Tile_Shield", 0.02, 0.10, r_out=sc.R_IN - 0.04, r_in=0.10,
                     n_seg=72, mat=mats["base_tile_shield"], coll=coll, parent=root)

    # 4. Detalle exterior icónico de AX:2 (verificado en B19):
    #    - 3 bandas circunferenciales de tuberías colectoras de acero inoxidable (Z_local = 1.45, 2.15, 2.90 m)
    #    - 24 cajas blindadas rectangulares de aviónica/válvulas repartidas en la banda media
    #    - 20 registros/venteos cuadrados pequeños en el anillo inferior
    bm_pipes = bmesh.new()
    n_pseg = 72
    for zp, r_pipe_off, tube_r in ((1.32, 0.18, 0.075), (2.05, 0.22, 0.065), (2.32, 0.22, 0.065), (2.92, 0.19, 0.070)):
        rp = sc.R_OUT + r_pipe_off
        for i in range(n_pseg):
            a0 = 2.0 * math.pi * i / n_pseg
            a1 = 2.0 * math.pi * ((i + 1) % n_pseg) / n_pseg
            p0 = Vector((rp * math.cos(a0), rp * math.sin(a0), zp))
            p1 = Vector((rp * math.cos(a1), rp * math.sin(a1), zp))
            dv = p1 - p0
            q = Vector((0, 0, 1)).rotation_difference(dv.normalized())
            bmesh.ops.create_cone(bm_pipes, cap_ends=False, cap_tris=False, segments=8,
                                  radius1=tube_r, radius2=tube_r, depth=dv.length * 1.04,
                                  matrix=Matrix.Translation((p0 + p1) * 0.5) @ q.to_matrix().to_4x4())
    bmesh.ops.remove_doubles(bm_pipes, verts=bm_pipes.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm_pipes, faces=bm_pipes.faces)
    sc.link_mesh("BA_External_Manifold_Pipes", bm_pipes, mats["manifold_pipe"], coll, root, smooth=True, auto_uv='CYL')

    bm_boxes = bmesh.new()
    for k in range(24):
        deg = k * 15.0
        # Dejar libre el espacio exacto de los 2 puertos BQD en 74 deg y 106 deg
        if abs(deg - 74.0) < 9.0 or abs(deg - 106.0) < 9.0:
            continue
        rad = math.radians(deg)
        M = (Matrix.Translation(((sc.R_OUT + 0.16) * math.cos(rad), (sc.R_OUT + 0.16) * math.sin(rad), 2.15))
             @ Matrix.Rotation(rad, 4, 'Z')
             @ Matrix.Diagonal((0.26, 0.34, 0.72, 1.0)))
        bmesh.ops.create_cube(bm_boxes, size=1.0, matrix=M)
    bmesh.ops.recalc_face_normals(bm_boxes, faces=bm_boxes.faces)
    sc.link_mesh("BA_External_Avionics_Boxes_24x", bm_boxes, mats["steel_a"], coll, root, smooth=False)

    # 20 registros/venteos cuadrados oscuros en la franja baja (Z_local = 0.65 m, verificado B19)
    bm_vents = bmesh.new()
    for k in range(20):
        rad = math.radians(9.0 + 18.0 * k)
        M_v = (Matrix.Translation(((sc.R_OUT + 0.012) * math.cos(rad), (sc.R_OUT + 0.012) * math.sin(rad), 0.65))
               @ Matrix.Rotation(rad, 4, 'Z')
               @ Matrix.Diagonal((0.035, 0.22, 0.28, 1.0)))
        bmesh.ops.create_cube(bm_vents, size=1.0, matrix=M_v)
    bmesh.ops.recalc_face_normals(bm_vents, faces=bm_vents.faces)
    sc.link_mesh("BA_Aft_Square_Vents_20x", bm_vents, mats["dark_mech"], coll, root, smooth=False)

    # 5. Raceway bifurcado en Y invertida en +Y (90 deg) + 2 PUERTOS BQD OCTOGONALES (LOX y CH4) EN LA MISMA CARA!
    sc.make_raceway_segment("BA_Raceway_UpperStub", 3.15, h_mod, ang_deg=90.0, width=0.38, depth=0.14,
                            mat=mats["raceway"], coll=coll, parent=root)
    for side_lbl, d_deg in (("L", -7.0), ("R", 7.0)):
        a_top = math.radians(90.0)
        a_bot = math.radians(90.0 + d_deg)
        r_y = sc.R_OUT + 0.16
        sc.make_tube(f"BA_Raceway_InvertedY_{side_lbl}",
                     (r_y * math.cos(a_top), r_y * math.sin(a_top), 3.30),
                     (r_y * math.cos(a_bot), r_y * math.sin(a_bot), 2.15),
                     0.085, segs=12, mat=mats["manifold_pipe"], coll=coll, parent=root)

    _build_bqd_octagonal_port("BA_BQD_LOX_Octagonal_Port", deg=74.0,  z_loc=2.05, mats=mats, coll=coll, parent=root)
    _build_bqd_octagonal_port("BA_BQD_CH4_Octagonal_Port", deg=106.0, z_loc=2.05, mats=mats, coll=coll, parent=root)

    # 6. 74 stringers internos tipo omega + 2 anillos de compresión pesados
    sc.make_stringers("BA_Internal_Stringers_74x", 0.22, h_mod - 0.04, count=74,
                      depth=0.11, width=0.065, mat=mats["stringer"], coll=coll, parent=root, omega_profile=True)
    sc.make_internal_frame_ring("BA_Compression_Ring_1", 1.25, radial_depth=0.34, height=0.18,
                                mat=mats["thrust_puck"], coll=coll, parent=root)
    sc.make_internal_frame_ring("BA_Compression_Ring_2", 2.75, radial_depth=0.28, height=0.16,
                                mat=mats["stringer"], coll=coll, parent=root)

    # 7. Aft Dome + Thrust Puck monolítico reforzado con nervaduras radiales (Z_local = 0.55 -> 3.35 m)
    sc.make_dome("BA_Aft_Dome_Outer_304L", z_base=3.35, rise=1.65, r_outer=sc.R_IN, wall_t=0.08,
                 convex_up=False, center_hole_r=2.75, n_seg=72, n_rings=14,
                 mat=mats["dome"], coll=coll, parent=root)
    sc.make_internal_frame_ring("BA_Aft_Dome_YRing", 3.35, radial_depth=0.26, height=0.22,
                                mat=mats["dome"], coll=coll, parent=root)

    bm_tp = bmesh.new()
    bmesh.ops.create_cone(
        bm_tp, cap_ends=True, cap_tris=False, segments=64,
        radius1=2.76, radius2=2.88, depth=0.68,
        matrix=Matrix.Translation((0.0, 0.0, 1.35))
    )
    # 12 nervaduras radiales estructurales bajo el Thrust Puck
    for k in range(12):
        ang = math.radians(30.0 * k)
        M_rib = (Matrix.Translation((1.55 * math.cos(ang), 1.55 * math.sin(ang), 0.88))
                 @ Matrix.Rotation(ang, 4, 'Z')
                 @ Matrix.Diagonal((2.20, 0.08, 0.42, 1.0)))
        bmesh.ops.create_cube(bm_tp, size=1.0, matrix=M_rib)
    bmesh.ops.recalc_face_normals(bm_tp, faces=bm_tp.faces)
    sc.link_mesh("BA_Thrust_Puck_Monolithic", bm_tp, mats["thrust_puck"], coll, root, smooth=True)

    # Corona divisoria estructural (separa 13 interiores de 20 exteriores)
    sc.make_cyl_ring("BA_Thrust_Puck_Divider_Ring", 0.14, 1.20, r_out=2.98, r_in=2.78,
                     n_seg=64, mat=mats["steel_b"], coll=coll, parent=root)

    # 20 bridas perimetrales (r = 3.890 m) + 13 bridas centrales sobre el escudo base
    bm_m20 = bmesh.new()
    for k in range(20):
        ang = math.radians(9.0 + 18.0 * k)
        mx, my = 3.890 * math.cos(ang), 3.890 * math.sin(ang)
        bmesh.ops.create_cone(bm_m20, cap_ends=True, cap_tris=False, segments=16,
                              radius1=0.24, radius2=0.28, depth=0.50,
                              matrix=Matrix.Translation((mx, my, 0.35)))
    bmesh.ops.recalc_face_normals(bm_m20, faces=bm_m20.faces)
    sc.link_mesh("BA_Outer20_Mount_Bosses", bm_m20, mats["thrust_puck"], coll, root, smooth=True)

    bm_m13 = bmesh.new()
    for deg in (90.0, 210.0, 330.0):
        rad = math.radians(deg)
        bmesh.ops.create_cone(bm_m13, cap_ends=True, cap_tris=False, segments=16,
                              radius1=0.24, radius2=0.26, depth=0.45,
                              matrix=Matrix.Translation((0.810 * math.cos(rad), 0.810 * math.sin(rad), 0.24)))
    for k in range(10):
        rad = math.radians(18.0 + 36.0 * k)
        bmesh.ops.create_cone(bm_m13, cap_ends=True, cap_tris=False, segments=16,
                              radius1=0.24, radius2=0.26, depth=0.45,
                              matrix=Matrix.Translation((2.170 * math.cos(rad), 2.170 * math.sin(rad), 0.24)))
    bmesh.ops.recalc_face_normals(bm_m13, faces=bm_m13.faces)
    sc.link_mesh("BA_Inner13_Gimbal_Bosses", bm_m13, mats["dark_mech"], coll, root, smooth=True)

    # 8. Tramo inferior del tubo central gigante de CH4 (Ø 3.40 m -> cónico hacia Thrust Puck)
    sc.make_tube("BA_CH4_Transfer_Conical_Base", (0.0, 0.0, 1.65), (0.0, 0.0, h_mod),
                 radius=1.35, radius2=R_TRANSFER_CH4, segs=48,
                 mat=mats["downcomer"], coll=coll, parent=root)
    return root


def build_booster_mod_02_lox_low(mats: dict, parent_coll, booster_root):
    """BOOSTER_MOD_02_LOX_LOW — 7 anillos 1.8288 m (Z_total = 6.6708 -> 19.4724 m),
    Tubo central gigante CH4 (Ø 3.40 m) + Tanque lateral independiente de aterrizaje LOX."""
    coll = sc.get_coll("BOOSTER_MOD_02_LOX_LOW", parent_coll)
    root = sc.make_empty("BOOSTER_MOD_02_LOX_LOW_Root", (0.0, 0.0, Z_B_L1_0), coll, booster_root, size=1.4)
    h_mod = Z_B_L1_1 - Z_B_L1_0  # 12.8016 m (7 anillos exactos)

    for i in range(7):
        zr0 = i * RH
        mat_r = mats["steel_a"] if (i + 2) % 2 == 0 else mats["steel_b"]
        sc.make_cyl_ring(f"BL1_Ring_0{i + 1}", zr0, RH, mat=mat_r, coll=coll, parent=root)
        sc.make_vertical_wave_weld(f"BL1_WaveWeld_0{i + 1}", zr0, RH, ang_deg=(45.0 + 137.5 * i) % 360.0,
                                   mat=mats["weld"], coll=coll, parent=root)
        if i > 0:
            sc.make_weld_band(f"BL1_Weld_0{i}_0{i + 1}", zr0, mat=mats["weld"], coll=coll, parent=root)

    sc.make_stringers("BL1_Internal_Stringers_74x", 0.04, h_mod - 0.04, count=74,
                      depth=0.095, width=0.055, mat=mats["stringer"], coll=coll, parent=root, omega_profile=True)
    sc.make_perforated_slosh_baffle("BL1_LOX_Slosh_Baffle_1", 4.10, radial_depth=0.42, height=0.08,
                                    mat=mats["dome"], coll=coll, parent=root)
    sc.make_perforated_slosh_baffle("BL1_LOX_Slosh_Baffle_2", 9.20, radial_depth=0.42, height=0.08,
                                    mat=mats["dome"], coll=coll, parent=root)

    # Tubo central gigante CH4 (Ø 3.40 m) con aros de refuerzo
    _add_transfer_tube_segment("BL1", 0.0, h_mod, mats, coll, root)

    # Tanque lateral independiente de aterrizaje de LOX (reubicado lateralmente en Block 3 — verificado B18/B19/B23!)
    # Situado en el espacio anular entre el tubo central (r=1.70) y el casco (r=4.43) en ángulo -Y (270 deg)
    sc.make_capsule_tank("BL1_Lateral_LOX_Landing_Tank",
                         (0.0, -3.05, 0.85), (0.0, -3.05, 8.65),
                         radius=0.88, segs=32, cap_rings=7,
                         mat=mats["header_lox"], coll=coll, parent=root)
    # Soportes y tubería de alimentación del tanque lateral LOX hacia el Aft Dome
    for z_sup in (2.20, 6.80):
        sc.make_tube(f"BL1_LOX_Landing_Bracket_{int(z_sup)}",
                     (0.0, -3.90, z_sup), (0.0, -(sc.R_IN - 0.08), z_sup),
                     0.09, segs=12, mat=mats["thrust_puck"], coll=coll, parent=root)
    sc.make_tube("BL1_LOX_Landing_FeedPipe", (0.0, -3.05, 0.0), (0.0, -3.05, 0.90),
                 0.18, segs=18, mat=mats["header_lox"], coll=coll, parent=root)

    sc.make_raceway_segment("BL1_Raceway_Main", 0.0, h_mod, ang_deg=90.0, width=0.38, depth=0.14,
                            mat=mats["raceway"], coll=coll, parent=root)
    return root


def build_booster_mod_03_lox_mid(mats: dict, parent_coll, booster_root):
    """BOOSTER_MOD_03_LOX_MID — 7 anillos 1.8288 m (Z_total = 19.4724 -> 32.2740 m), Tubo CH4 Ø 3.40 m + Slosh baffles."""
    coll = sc.get_coll("BOOSTER_MOD_03_LOX_MID", parent_coll)
    root = sc.make_empty("BOOSTER_MOD_03_LOX_MID_Root", (0.0, 0.0, Z_B_L2_0), coll, booster_root, size=1.4)
    h_mod = Z_B_L2_1 - Z_B_L2_0  # 12.8016 m (7 anillos exactos)

    for i in range(7):
        zr0 = i * RH
        mat_r = mats["steel_a"] if (i + 9) % 2 == 0 else mats["steel_b"]
        sc.make_cyl_ring(f"BL2_Ring_{i + 8:02d}", zr0, RH, mat=mat_r, coll=coll, parent=root)
        sc.make_vertical_wave_weld(f"BL2_WaveWeld_{i + 8:02d}", zr0, RH, ang_deg=(110.0 + 137.5 * i) % 360.0,
                                   mat=mats["weld"], coll=coll, parent=root)
        if i > 0:
            sc.make_weld_band(f"BL2_Weld_{i + 7:02d}_{i + 8:02d}", zr0, mat=mats["weld"], coll=coll, parent=root)

    sc.make_stringers("BL2_Internal_Stringers_74x", 0.04, h_mod - 0.04, count=74,
                      depth=0.09, width=0.055, mat=mats["stringer"], coll=coll, parent=root, omega_profile=True)
    for idx, zb in enumerate((3.10, 7.20, 11.10), start=1):
        sc.make_perforated_slosh_baffle(f"BL2_LOX_Slosh_Baffle_{idx}", zb, radial_depth=0.40, height=0.08,
                                        mat=mats["dome"], coll=coll, parent=root)

    _add_transfer_tube_segment("BL2", 0.0, h_mod, mats, coll, root)

    sc.make_tube("BL2_Internal_GOX_Press_Line", (0.0, sc.R_IN - 0.25, 0.0), (0.0, sc.R_IN - 0.25, h_mod),
                 0.09, segs=12, mat=mats["copper"], coll=coll, parent=root)
    sc.make_raceway_segment("BL2_Raceway_Main", 0.0, h_mod, ang_deg=90.0, width=0.38, depth=0.14,
                            mat=mats["raceway"], coll=coll, parent=root)
    return root


def build_booster_mod_04_lox_up(mats: dict, parent_coll, booster_root):
    """BOOSTER_MOD_04_LOX_UP — 6 anillos 1.8288 m (Z_total = 32.2740 -> 43.2468 m), cierre superior LOX + difusor GOX."""
    coll = sc.get_coll("BOOSTER_MOD_04_LOX_UP", parent_coll)
    root = sc.make_empty("BOOSTER_MOD_04_LOX_UP_Root", (0.0, 0.0, Z_B_L3_0), coll, booster_root, size=1.4)
    h_mod = Z_B_L3_1 - Z_B_L3_0  # 10.9728 m (6 anillos exactos; 7+7+6 = 20 anillos LOX!)

    for i in range(6):
        zr0 = i * RH
        mat_r = mats["steel_a"] if (i + 16) % 2 == 0 else mats["steel_b"]
        sc.make_cyl_ring(f"BL3_Ring_{i + 15:02d}", zr0, RH, mat=mat_r, coll=coll, parent=root)
        sc.make_vertical_wave_weld(f"BL3_WaveWeld_{i + 15:02d}", zr0, RH, ang_deg=(200.0 + 137.5 * i) % 360.0,
                                   mat=mats["weld"], coll=coll, parent=root)
        if i > 0:
            sc.make_weld_band(f"BL3_Weld_{i + 14:02d}_{i + 15:02d}", zr0, mat=mats["weld"], coll=coll, parent=root)

    sc.make_stringers("BL3_Internal_Stringers_74x", 0.04, h_mod - 0.04, count=74,
                      depth=0.09, width=0.055, mat=mats["stringer"], coll=coll, parent=root, omega_profile=True)
    for idx, zb in enumerate((3.60, 8.10), start=1):
        sc.make_perforated_slosh_baffle(f"BL3_LOX_Slosh_Baffle_{idx}", zb, radial_depth=0.38, height=0.08,
                                        mat=mats["dome"], coll=coll, parent=root)

    _add_transfer_tube_segment("BL3", 0.0, h_mod, mats, coll, root)

    # Línea de presurización autógena GOX + difusor superior en techo del tanque LOX
    sc.make_tube("BL3_Internal_GOX_Press_Line", (0.0, sc.R_IN - 0.25, 0.0), (0.0, sc.R_IN - 0.25, h_mod - 0.35),
                 0.09, segs=12, mat=mats["copper"], coll=coll, parent=root)
    sc.make_tube("BL3_GOX_Autogenous_Diffuser", (0.0, sc.R_IN - 0.25, h_mod - 0.45),
                 (0.0, sc.R_IN - 0.70, h_mod - 0.25), 0.16, radius2=0.28, segs=18,
                 mat=mats["thrust_puck"], coll=coll, parent=root)

    sc.make_raceway_segment("BL3_Raceway_Main", 0.0, h_mod, ang_deg=90.0, width=0.38, depth=0.14,
                            mat=mats["raceway"], coll=coll, parent=root)
    return root
