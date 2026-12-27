# -*- coding: utf-8 -*-
"""
Módulos superiores HERO de Starship Upper Stage Block 3 (V3 — Ship 39–42):
  - SHIP_MOD_04_CX (CX:3, Z = 20.117 -> 25.603 m): Common Dome aplanado + 4 salidas downcomer CH4 + TPS continuo
  - SHIP_MOD_05_FX (FX:4, Z = 25.603 -> 32.918 m): Tanque CH4 + Forward Dome + 2 bocas dorsales "nostrils" de
    repostaje orbital + 4 drogues IDSS + venteo CH4 + antenas Starlink planas + TPS continuo
  - SHIP_MOD_06_PL (PL:3, Z = 32.918 -> 38.405 m): Payload Bay con normales PEZ limpias (0 pinzamientos),
    actuadores/pestillos PEZ + 26 satélites Starlink V3 HERO individuales eyectables + TPS continuo
  - SHIP_MOD_07_NC (NC,   Z = 38.405 -> 52.105 m): Nosecone + Header Tanks detallados + racks aviónica/baterías
    + Catch Pins V3 integrados con rampas TPS + pods RCS proa + venteos + TPS cónico sin estiramiento + manta ablativa
"""
import math
import bpy
import bmesh
from mathutils import Vector, Matrix
import sys, os

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
import _ship_common as sc

RVAC_DEGS = (90.0, 210.0, 330.0)
R_RVAC_DOWNCOMER = 2.45


def _build_starlink_v3_hero_mesh(mats: dict) -> bpy.types.Mesh:
    """Data-block maestro detallado de 1 satélite Starlink V3 plegado (~4,5 m × 2,0 m × 0,16 m)
    con chasis central, 2 alas solares plegadas segmentadas, matriz phased-array y guías de eyección."""
    bm = bmesh.new()
    # Chasis principal plano con chaflán sutil
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((4.35, 1.92, 0.085, 1.0)))
    # 2 módulos de paneles solares plegados sobre el chasis (izquierda y derecha)
    for sx in (-1.15, 1.15):
        bmesh.ops.create_cube(
            bm, size=1.0,
            matrix=Matrix.Translation((sx, 0.0, 0.062)) @ Matrix.Diagonal((1.95, 1.72, 0.042, 1.0))
        )
    # 3 antenas phased-array cuadradas en la cara inferior + propulsores Hall
    for dx in (-1.30, 0.0, 1.30):
        bmesh.ops.create_cube(
            bm, size=1.0,
            matrix=Matrix.Translation((dx, 0.0, -0.055)) @ Matrix.Diagonal((0.88, 1.15, 0.030, 1.0))
        )
    # 4 topes/orejetas laterales de enganche al raíl eyector PEZ
    for sx in (-2.22, 2.22):
        for sy in (-0.72, 0.72):
            bmesh.ops.create_cube(
                bm, size=1.0,
                matrix=Matrix.Translation((sx, sy, 0.0)) @ Matrix.Diagonal((0.12, 0.16, 0.11, 1.0))
            )
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    sc.apply_box_uv(bm, scale=1.0)
    me = bpy.data.meshes.new("Starlink_V3_Hero_Master_Mesh")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mats["starlink"])
    return me


def _build_dorsal_transfer_nostril(name: str, deg: float, z_loc: float, mats: dict, coll, parent):
    """Boca circular dorsal ('nostril') de transferencia criogénica orbital Ship-to-Ship (verificada en Ship 42)."""
    rad = math.radians(deg)
    rot_m = Matrix.Rotation(rad, 4, 'Z')
    bm = bmesh.new()
    # Aro exterior biselado integrado al casco 304L
    M_ring = (rot_m
              @ Matrix.Translation((sc.R_OUT + 0.05, 0.0, z_loc))
              @ Matrix.Rotation(math.radians(90.0), 4, 'Y'))
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=28,
                          radius1=0.46, radius2=0.40, depth=0.14, matrix=M_ring)
    # Cavidad interior y válvula QD criogénica central
    M_qd = (rot_m
            @ Matrix.Translation((sc.R_OUT + 0.11, 0.0, z_loc))
            @ Matrix.Rotation(math.radians(90.0), 4, 'Y'))
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=20,
                          radius1=0.24, radius2=0.18, depth=0.08, matrix=M_qd)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return sc.link_mesh(name, bm, mats["sqd"], coll, parent, smooth=True, sharp_angle_deg=26.0)


def build_mod_04_cx(mats: dict, parent_coll, ship_root):
    """SHIP_MOD_04_CX — Common Dome Barrel (3 anillos R12-R14, Z=20.117->25.603m)
    con Common Dome aplanado + 4 tomas de downcomer CH4 + TPS continuo."""
    coll = sc.get_coll("SHIP_MOD_04_CX", parent_coll)
    root = sc.make_empty("SHIP_MOD_04_CX_Root", (0.0, 0.0, sc.Z_CX0), coll, ship_root, size=1.2)
    h_mod = sc.Z_CX1 - sc.Z_CX0  # 5.4864 m

    for i in range(3):
        zr0 = i * sc.RING_H
        r_num = i + 12
        mat_r = mats["steel_a"] if r_num % 2 == 0 else mats["steel_b"]
        sc.make_cyl_ring(f"CX_Ring_R{r_num:02d}", zr0, sc.RING_H, mat=mat_r, coll=coll, parent=root)
        sc.make_vertical_wave_weld(f"CX_WaveWeld_R{r_num:02d}", zr0, sc.RING_H, ang_deg=(15.0 + 137.5 * i) % 360.0,
                                   mat=mats["weld"], coll=coll, parent=root)
        if i > 0:
            sc.make_weld_band(f"CX_Weld_R{r_num - 1:02d}_R{r_num:02d}", zr0, mat=mats["weld"], coll=coll, parent=root)

    sc.make_stringers("CX_Internal_Stringers_64x", 0.04, h_mod - 0.04, count=64,
                      depth=0.085, width=0.055, mat=mats["stringer"], coll=coll, parent=root, omega_profile=True)

    # Common Dome aplanado + 4 salidas downcomer CH4 (1 central SL + 3 periféricas RVac)
    sc.make_dome("CX_Common_Dome_304L", z_base=0.95, rise=1.75, r_outer=sc.R_IN, wall_t=0.075,
                 convex_up=True, center_hole_r=0.36, n_seg=72, n_rings=16,
                 mat=mats["dome"], coll=coll, parent=root)
    sc.make_internal_frame_ring("CX_Common_Dome_YRing", 0.95, radial_depth=0.24, height=0.22,
                                mat=mats["dome"], coll=coll, parent=root)

    sc.make_tube("CX_CH4_Sump_CenterSL", (0.0, 0.0, 0.0), (0.0, 0.0, 2.75), 0.26, segs=24,
                 mat=mats["downcomer"], coll=coll, parent=root)
    sc.make_tube("CX_CH4_Sump_Bellmouth", (0.0, 0.0, 2.68), (0.0, 0.0, 2.95), 0.44, segs=24,
                 mat=mats["thrust_puck"], coll=coll, parent=root)
    for idx, deg in enumerate(RVAC_DEGS, start=1):
        rad = math.radians(deg)
        dx, dy = R_RVAC_DOWNCOMER * math.cos(rad), R_RVAC_DOWNCOMER * math.sin(rad)
        z_d = 0.95 + 1.75 * math.sqrt(max(0.0, 1.0 - (R_RVAC_DOWNCOMER / sc.R_IN) ** 2))
        sc.make_tube(f"CX_CH4_Downcomer_RVac_{idx}", (dx, dy, 0.0), (dx, dy, z_d + 0.12), 0.14, segs=18,
                     mat=mats["downcomer"], coll=coll, parent=root)
        sc.make_tube(f"CX_CH4_Bellmouth_RVac_{idx}", (dx, dy, z_d + 0.04), (dx, dy, z_d + 0.22), 0.24, segs=18,
                     mat=mats["thrust_puck"], coll=coll, parent=root)

    for lbl, deg in (("R", 78.0), ("L", 102.0)):
        sc.make_raceway_segment(f"CX_Raceway_Leeward_{lbl}", 0.0, h_mod, ang_deg=deg, width=0.28, depth=0.11,
                                mat=mats["raceway"], coll=coll, parent=root)

    tps = sc.make_tps_cyl_shield("CX_TPS_Shield", 0.000, h_mod,
                                 mat_tps=mats["tps"], mat_blanket=mats["blanket"],
                                 coll=coll, parent=root, staggered_edges=True)
    return root, tps


def build_mod_05_fx(mats: dict, parent_coll, ship_root):
    """SHIP_MOD_05_FX — Forward Dome Barrel (4 anillos R15-R18, Z=25.603->32.918m)
    con 2 bocas dorsales 'nostrils' de repostaje orbital, 4 drogues IDSS, antenas Starlink planas y TPS continuo."""
    coll = sc.get_coll("SHIP_MOD_05_FX", parent_coll)
    root = sc.make_empty("SHIP_MOD_05_FX_Root", (0.0, 0.0, sc.Z_FX0), coll, ship_root, size=1.2)
    h_mod = sc.Z_FX1 - sc.Z_FX0  # 7.3152 m

    for i in range(4):
        zr0 = i * sc.RING_H
        r_num = i + 15
        mat_r = mats["steel_a"] if r_num % 2 == 0 else mats["steel_b"]
        sc.make_cyl_ring(f"FX_Ring_R{r_num:02d}", zr0, sc.RING_H, mat=mat_r, coll=coll, parent=root)
        sc.make_vertical_wave_weld(f"FX_WaveWeld_R{r_num:02d}", zr0, sc.RING_H, ang_deg=(85.0 + 137.5 * i) % 360.0,
                                   mat=mats["weld"], coll=coll, parent=root)
        if i > 0:
            sc.make_weld_band(f"FX_Weld_R{r_num - 1:02d}_R{r_num:02d}", zr0, mat=mats["weld"], coll=coll, parent=root)

    sc.make_stringers("FX_Internal_Stringers_64x", 0.04, h_mod - 0.04, count=64,
                      depth=0.08, width=0.05, mat=mats["stringer"], coll=coll, parent=root, omega_profile=True)
    sc.make_perforated_slosh_baffle("FX_CH4_Slosh_Baffle", 2.40, radial_depth=0.34, height=0.08,
                                    mat=mats["dome"], coll=coll, parent=root)

    sc.make_dome("FX_Forward_Dome_304L", z_base=5.48, rise=1.70, r_outer=sc.R_IN, wall_t=0.07,
                 convex_up=True, center_hole_r=0.32, n_seg=72, n_rings=16,
                 mat=mats["dome"], coll=coll, parent=root)
    sc.make_internal_frame_ring("FX_Forward_Dome_YRing", 5.48, radial_depth=0.22, height=0.20,
                                mat=mats["dome"], coll=coll, parent=root)

    sc.make_tube("FX_GCH4_Center_Port", (0.0, 0.0, 6.95), (0.0, 0.0, 7.31), 0.28, segs=24,
                 mat=mats["thrust_puck"], coll=coll, parent=root)
    sc.make_tube("FX_Header_LOX_Feedthrough", (-0.85, -0.55, 6.50), (-0.95, -0.60, h_mod), 0.14, segs=16,
                 mat=mats["downcomer"], coll=coll, parent=root)
    sc.make_tube("FX_Header_CH4_Feedthrough", (0.85, -0.55, 6.50), (0.95, -0.60, h_mod), 0.14, segs=16,
                 mat=mats["copper"], coll=coll, parent=root)

    # Doble raceway paralelo en sotavento
    for lbl, deg in (("R", 78.0), ("L", 102.0)):
        sc.make_raceway_segment(f"FX_Raceway_Leeward_{lbl}", 0.0, h_mod, ang_deg=deg, width=0.26, depth=0.10,
                                mat=mats["raceway"], coll=coll, parent=root)

    # HARDWARE BLOCK 3 SHIP-TO-SHIP PROPELLANT TRANSFER (verificado en Ship 42!):
    # 2 bocas circulares dorsales ('nostrils') en acero desnudo bajo PL:3 (Z_total ~32.0 m -> Z_local = 6.35 m)
    _build_dorsal_transfer_nostril("FX_Orbital_Nostril_LOX", deg=83.0, z_loc=6.35, mats=mats, coll=coll, parent=root)
    _build_dorsal_transfer_nostril("FX_Orbital_Nostril_CH4", deg=97.0, z_loc=6.35, mats=mats, coll=coll, parent=root)

    # 4 drogues / guías cónicas IDSS de acoplamiento orbital espalda-con-espalda + 2 sensores RF
    for idx, (deg, zd) in enumerate(((70.0, 6.60), (110.0, 6.60), (70.0, 4.90), (110.0, 4.90)), start=1):
        rad = math.radians(deg)
        sc.make_tube(f"FX_IDSS_Docking_Drogue_{idx}",
                     ((sc.R_OUT - 0.02) * math.cos(rad), (sc.R_OUT - 0.02) * math.sin(rad), zd),
                     ((sc.R_OUT + 0.16) * math.cos(rad), (sc.R_OUT + 0.16) * math.sin(rad), zd),
                     0.15, radius2=0.10, segs=18, mat=mats["dark_mech"], coll=coll, parent=root)

    # Venteo criogénico CH4 + 2 antenas Starlink planas empotradas en sotavento
    sc.make_tube("FX_CH4_Cryo_Vent_Port", (0.0, sc.R_OUT - 0.02, 3.85), (0.0, sc.R_OUT + 0.14, 3.75),
                 0.10, segs=16, mat=mats["dark_mech"], coll=coll, parent=root)
    for lbl, deg in (("R", 62.0), ("L", 118.0)):
        rad = math.radians(deg)
        sc.make_box(f"FX_Starlink_Flat_Antenna_{lbl}",
                    center=((sc.R_OUT + 0.025) * math.cos(rad), (sc.R_OUT + 0.025) * math.sin(rad), 2.15),
                    dims=(0.04, 0.72, 0.52), rot_euler=(0.0, 0.0, rad),
                    mat=mats["blanket"], coll=coll, parent=root)

    tps = sc.make_tps_cyl_shield("FX_TPS_Shield", 0.000, h_mod,
                                 mat_tps=mats["tps"], mat_blanket=mats["blanket"],
                                 coll=coll, parent=root, staggered_edges=True)
    return root, tps


def build_mod_06_pl(mats: dict, parent_coll, ship_root):
    """SHIP_MOD_06_PL — Payload Bay (3 anillos R19-R21, Z=32.918->38.405m) con recorte PEZ sin pinzamientos,
    actuadores/pestillos de puerta + 26 satélites Starlink V3 HERO individuales eyectables + TPS continuo."""
    coll = sc.get_coll("SHIP_MOD_06_PL", parent_coll)
    root = sc.make_empty("SHIP_MOD_06_PL_Root", (0.0, 0.0, sc.Z_PL0), coll, ship_root, size=1.2)
    h_mod = sc.Z_PL1 - sc.Z_PL0  # 5.4864 m

    pez_ang = (math.radians(56.0), math.radians(124.0))
    pez_z = (1.35, 2.45)

    for i in range(3):
        zr0 = i * sc.RING_H
        r_num = i + 19
        mat_r = mats["steel_a"] if r_num % 2 == 0 else mats["steel_b"]
        sc.make_cyl_ring(f"PL_Ring_R{r_num:02d}", zr0, sc.RING_H, mat=mat_r, coll=coll, parent=root,
                         cutout_ang_range=pez_ang, cutout_z_range=pez_z)
        sc.make_vertical_wave_weld(f"PL_WaveWeld_R{r_num:02d}", zr0, sc.RING_H, ang_deg=(150.0 + 137.5 * i) % 360.0,
                                   mat=mats["weld"], coll=coll, parent=root)
        if i > 0:
            sc.make_weld_band(f"PL_Weld_R{r_num - 1:02d}_R{r_num:02d}", zr0, mat=mats["weld"], coll=coll, parent=root)

    sc.make_stringers("PL_Internal_Stringers", 0.04, h_mod - 0.04, count=64,
                      depth=0.09, width=0.055, mat=mats["stringer"], coll=coll, parent=root,
                      skip_ang_range=pez_ang, omega_profile=True)
    sc.make_internal_frame_ring("PL_Deck_Frame_Lower", 0.45, radial_depth=0.35, height=0.16,
                                mat=mats["starlink_fr"], coll=coll, parent=root)
    sc.make_internal_frame_ring("PL_Deck_Frame_Upper", h_mod - 0.40, radial_depth=0.35, height=0.16,
                                mat=mats["starlink_fr"], coll=coll, parent=root)

    # Marco estructural curvo de la puerta PEZ + pestillos
    def make_arc_bar(bname, zb0, zb1, a_start, a_end):
        bm_f = bmesh.new()
        n_a = 24
        ri_f, ro_f = sc.R_IN - 0.04, sc.R_OUT + 0.028
        for i in range(n_a):
            t0 = a_start + (a_end - a_start) * (i / n_a)
            t1 = a_start + (a_end - a_start) * ((i + 1) / n_a)
            c0, s0, c1, s1 = math.cos(t0), math.sin(t0), math.cos(t1), math.sin(t1)
            vo0, vo1 = bm_f.verts.new((ro_f * c0, ro_f * s0, zb0)), bm_f.verts.new((ro_f * c1, ro_f * s1, zb0))
            vo2, vo3 = bm_f.verts.new((ro_f * c1, ro_f * s1, zb1)), bm_f.verts.new((ro_f * c0, ro_f * s0, zb1))
            vi0, vi1 = bm_f.verts.new((ri_f * c0, ri_f * s0, zb0)), bm_f.verts.new((ri_f * c1, ri_f * s1, zb0))
            vi2, vi3 = bm_f.verts.new((ri_f * c1, ri_f * s1, zb1)), bm_f.verts.new((ri_f * c0, ri_f * s0, zb1))
            bm_f.faces.new((vo0, vo1, vo2, vo3))
            bm_f.faces.new((vi1, vi0, vi3, vi2))
            bm_f.faces.new((vo0, vi0, vi1, vo1))
            bm_f.faces.new((vo3, vo2, vi2, vi3))
            if i == 0:
                bm_f.faces.new((vi0, vo0, vo3, vi3))
            if i == n_a - 1:
                bm_f.faces.new((vo1, vi1, vi2, vo2))
        bmesh.ops.remove_doubles(bm_f, verts=bm_f.verts, dist=1e-4)
        bmesh.ops.recalc_face_normals(bm_f, faces=bm_f.faces)
        return sc.link_mesh(bname, bm_f, mats["dark_mech"], coll, root, smooth=True, auto_uv='CYL')

    make_arc_bar("PL_PEZ_Frame_Top",   pez_z[1], pez_z[1] + 0.14, pez_ang[0] - 0.03, pez_ang[1] + 0.03)
    make_arc_bar("PL_PEZ_Frame_Bot",   pez_z[0] - 0.14, pez_z[0], pez_ang[0] - 0.03, pez_ang[1] + 0.03)
    make_arc_bar("PL_PEZ_Frame_Left",  pez_z[0] - 0.14, pez_z[1] + 0.14, pez_ang[1], pez_ang[1] + 0.035)
    make_arc_bar("PL_PEZ_Frame_Right", pez_z[0] - 0.14, pez_z[1] + 0.14, pez_ang[0] - 0.035, pez_ang[0])

    # Puerta PEZ curva + 2 actuadores lineales internos + 4 bisagras superiores
    pez_pivot = sc.make_empty("PL_PEZ_Door_Pivot", (0.0, sc.R_OUT, pez_z[1]), coll, root, size=0.6)
    bm_d = bmesh.new()
    n_arc = 28
    r0, r1 = sc.R_IN + 0.01, sc.R_OUT + 0.02
    a0, a1 = pez_ang[0] + 0.01, pez_ang[1] - 0.01
    zd0, zd1 = pez_z[0] - pez_z[1], 0.0
    for i in range(n_arc):
        t0 = a0 + (a1 - a0) * (i / n_arc)
        t1 = a0 + (a1 - a0) * ((i + 1) / n_arc)
        c0, s0, c1, s1 = math.cos(t0), math.sin(t0), math.cos(t1), math.sin(t1)
        vo0, vo1 = bm_d.verts.new((r1 * c0, r1 * s0 - sc.R_OUT, zd0)), bm_d.verts.new((r1 * c1, r1 * s1 - sc.R_OUT, zd0))
        vo2, vo3 = bm_d.verts.new((r1 * c1, r1 * s1 - sc.R_OUT, zd1)), bm_d.verts.new((r1 * c0, r1 * s0 - sc.R_OUT, zd1))
        vi0, vi1 = bm_d.verts.new((r0 * c0, r0 * s0 - sc.R_OUT, zd0)), bm_d.verts.new((r0 * c1, r0 * s1 - sc.R_OUT, zd0))
        vi2, vi3 = bm_d.verts.new((r0 * c1, r0 * s1 - sc.R_OUT, zd1)), bm_d.verts.new((r0 * c0, r0 * s0 - sc.R_OUT, zd1))
        bm_d.faces.new((vo0, vo1, vo2, vo3))
        bm_d.faces.new((vi1, vi0, vi3, vi2))
        bm_d.faces.new((vo0, vi0, vi1, vo1))
        bm_d.faces.new((vo3, vo2, vi2, vi3))
    bmesh.ops.remove_doubles(bm_d, verts=bm_d.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm_d, faces=bm_d.faces)
    sc.apply_box_uv(bm_d, scale=1.0)
    sc.link_mesh("PL_PEZ_Door_Panel", bm_d, mats["steel_a"], coll, pez_pivot, smooth=True, auto_uv=None)

    for sx in (-1.95, 1.95):
        # En x = +-1.95 m, el radio interior del cilindro está en y = sqrt(R_IN^2 - 1.95^2) = 3.98 m
        sc.make_tube(f"PL_PEZ_Actuator_{'R' if sx > 0 else 'L'}",
                     (sx, 3.25, pez_z[1] + 0.35), (sx, 3.72, pez_z[0] + 0.35),
                     0.055, segs=12, mat=mats["actuator"], coll=coll, parent=root)

    # 26 SATÉLITES STARLINK V3 INDIVIDUALES INSTANCIADOS (listos para eyección uno por uno!)
    pez_rack = sc.make_empty("PL_PEZ_Dispenser_Root", (0.0, 0.25, 0.55), coll, root, size=0.8)
    for sx in (-2.35, 2.35):
        for sy in (-1.15, 1.15):
            sc.make_box(f"PL_PEZ_Post_{int(sx)}_{int(sy)}", (sx, sy, 2.15), (0.14, 0.14, 4.30),
                        mat=mats["starlink_fr"], coll=coll, parent=pez_rack)
    sc.make_box("PL_PEZ_Base_Deck", (0.0, 0.0, 0.08), (5.00, 2.60, 0.16),
                mat=mats["starlink_fr"], coll=coll, parent=pez_rack)
    sc.make_box("PL_PEZ_Ejector_Guide", (0.0, 1.55, 1.35), (4.70, 1.15, 0.12),
                mat=mats["dark_mech"], coll=coll, parent=pez_rack)

    starlink_mesh = _build_starlink_v3_hero_mesh(mats)
    sat_coll = sc.get_coll("PL_STARLINK_V3_SATELLITES_26X", coll)
    for k in range(26):
        zk = 0.26 + k * 0.158
        sat_ob = bpy.data.objects.new(f"PL_Starlink_V3_Sat_{k + 1:02d}", starlink_mesh)
        sat_ob.location = (0.0, 0.0, zk)
        sat_ob.parent = pez_rack
        sat_coll.objects.link(sat_ob)

    # Bajantes Header Tanks + doble raceway hasta base de puerta PEZ
    sc.make_tube("PL_Header_LOX_Downcomer", (-0.95, -0.60, 0.0), (-1.15, -2.10, h_mod), 0.14, segs=16,
                 mat=mats["downcomer"], coll=coll, parent=root)
    sc.make_tube("PL_Header_CH4_Downcomer", (0.95, -0.60, 0.0), (1.15, -2.10, h_mod), 0.14, segs=16,
                 mat=mats["copper"], coll=coll, parent=root)

    tps = sc.make_tps_cyl_shield("PL_TPS_Shield", 0.000, h_mod,
                                 mat_tps=mats["tps"], mat_blanket=mats["blanket"],
                                 coll=coll, parent=root, staggered_edges=True)
    return root, tps, pez_pivot


def build_mod_07_nc(mats: dict, parent_coll, ship_root):
    """SHIP_MOD_07_NC — Nosecone V3 (6 niveles cónicos + Cap, Z=38.405->52.105m) con:
    Header Tanks detallados, racks reales de baterías/aviónica, Catch Pins V3 integrados con rampas TPS,
    pods RCS de proa, venteos Header, y TPS cónico continuo CON manta ablativa y UV sin deformación."""
    coll = sc.get_coll("SHIP_MOD_07_NC", parent_coll)
    root = sc.make_empty("SHIP_MOD_07_NC_Root", (0.0, 0.0, sc.Z_NC0), coll, ship_root, size=1.2)
    h_nc = sc.NC_H  # 13.7002 m

    level_zs = [0.0, 2.20, 4.40, 6.60, 8.80, 10.90, 12.95, h_nc]
    for lv in range(len(level_zs) - 1):
        za, zb = level_zs[lv], level_zs[lv + 1]
        is_cap = (lv == len(level_zs) - 2)
        n_sub = 12 if is_cap else 6
        bm = bmesh.new()
        rows_out, rows_in = [], []
        for s_idx in range(n_sub + 1):
            z = za + (zb - za) * (s_idx / n_sub)
            r_o = sc.nosecone_radius(z)
            r_i = max(0.0, r_o - sc.WALL_T)
            if is_cap and s_idx == n_sub:
                r_o, r_i = 0.002, 0.001
            ro_row, ri_row = [], []
            for j in range(sc.N_SEG):
                ang = 2.0 * math.pi * j / sc.N_SEG
                c, s = math.cos(ang), math.sin(ang)
                ro_row.append(bm.verts.new((r_o * c, r_o * s, z)))
                ri_row.append(bm.verts.new((r_i * c, r_i * s, max(za, z - (0.04 if is_cap and s_idx == n_sub else 0.0)))))
            rows_out.append(ro_row)
            rows_in.append(ri_row)

        for s_idx in range(n_sub):
            for j in range(sc.N_SEG):
                jn = (j + 1) % sc.N_SEG
                bm.faces.new((rows_out[s_idx][j], rows_out[s_idx][jn], rows_out[s_idx + 1][jn], rows_out[s_idx + 1][j]))
                bm.faces.new((rows_in[s_idx][jn], rows_in[s_idx][j], rows_in[s_idx + 1][j], rows_in[s_idx + 1][jn]))

        for j in range(sc.N_SEG):
            jn = (j + 1) % sc.N_SEG
            bm.faces.new((rows_out[0][j], rows_in[0][j], rows_in[0][jn], rows_out[0][jn]))
            if not is_cap:
                bm.faces.new((rows_out[-1][j], rows_out[-1][jn], rows_in[-1][jn], rows_in[-1][j]))

        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        sc.apply_cylindrical_uv(bm, tile_scale_u=1.0, tile_scale_v=1.0)
        name_lv = "NC_Nose_Cap" if is_cap else f"NC_Cone_Course_0{lv + 1}"
        mat_lv = mats["steel_a"] if lv % 2 == 0 else mats["steel_b"]
        sc.link_mesh(name_lv, bm, mat_lv, coll, root, smooth=True, auto_uv=None)

        if lv > 0 and not is_cap:
            r_seam = sc.nosecone_radius(za)
            sc.make_weld_band(f"NC_Weld_Level_0{lv}", za, r=r_seam + 0.004, mat=mats["weld"], coll=coll, parent=root)
            if r_seam > 1.30:
                sc.make_internal_frame_ring(f"NC_Internal_Frame_0{lv}", za, r_in=r_seam - sc.WALL_T,
                                            radial_depth=0.22, height=0.14, n_seg=64,
                                            mat=mats["stringer"], coll=coll, parent=root)

    # 2. Header Tanks LOX & CH4 de alta resolución (48 segs + sumidero cónico + válvulas)
    def build_revolved_tank(tname, profile_zr, mat_t, n_p=48):
        bm_t = bmesh.new()
        rows = []
        for z, r in profile_zr:
            rows.append([bm_t.verts.new((r * math.cos(2 * math.pi * j / n_p),
                                         r * math.sin(2 * math.pi * j / n_p), z)) for j in range(n_p)])
        for ir in range(len(rows) - 1):
            for j in range(n_p):
                jn = (j + 1) % n_p
                bm_t.faces.new((rows[ir][j], rows[ir][jn], rows[ir + 1][jn], rows[ir + 1][j]))
        bmesh.ops.remove_doubles(bm_t, verts=bm_t.verts, dist=1e-4)
        bmesh.ops.recalc_face_normals(bm_t, faces=bm_t.faces)
        sc.apply_cylindrical_uv(bm_t, radius_ref=1.5)
        return sc.link_mesh(tname, bm_t, mat_t, coll, root, smooth=True, auto_uv=None)

    build_revolved_tank("NC_LOX_Header_Tank", [
        (9.35, 0.22), (9.65, 0.44), (10.05, 0.80), (10.55, 1.16), (11.05, 1.38),
        (11.55, 1.43), (11.98, 1.30), (12.35, 1.00), (12.60, 0.62), (12.75, 0.02)
    ], mats["header_lox"])
    build_revolved_tank("NC_CH4_Header_Tank", [
        (5.30, 0.25), (5.60, 0.88), (6.05, 1.48), (6.55, 1.84), (7.10, 1.93),
        (7.65, 1.86), (8.15, 1.56), (8.55, 1.05), (8.76, 0.55), (8.88, 0.02)
    ], mats["header_ch4"])

    for z_t, r_t, lbl in ((6.95, 1.90, "CH4"), (11.10, 1.36, "LOX")):
        r_wall = sc.nosecone_radius(z_t) - sc.WALL_T - 0.05
        for k in range(4):
            ang = math.radians(45.0 + 90.0 * k)
            sc.make_tube(f"NC_{lbl}_Header_Strut_{k + 1}",
                         (r_t * math.cos(ang), r_t * math.sin(ang), z_t),
                         (r_wall * math.cos(ang), r_wall * math.sin(ang), z_t - 0.40),
                         0.06, segs=10, mat=mats["stringer"], coll=coll, parent=root)

    sc.make_tube("NC_LOX_Header_Pipe_A", (0.0, 0.0, 9.35), (-1.15, -2.10, 6.20), 0.14, segs=16,
                 mat=mats["downcomer"], coll=coll, parent=root)
    sc.make_tube("NC_LOX_Header_Pipe_B", (-1.15, -2.10, 6.20), (-1.15, -2.10, 0.0), 0.14, segs=16,
                 mat=mats["downcomer"], coll=coll, parent=root)
    sc.make_tube("NC_CH4_Header_Pipe_A", (0.0, 0.0, 5.30), (1.15, -2.10, 3.20), 0.14, segs=16,
                 mat=mats["copper"], coll=coll, parent=root)
    sc.make_tube("NC_CH4_Header_Pipe_B", (1.15, -2.10, 3.20), (1.15, -2.10, 0.0), 0.14, segs=16,
                 mat=mats["copper"], coll=coll, parent=root)

    # 3. Racks reales de aviónica y packs de baterías Tesla (sustituye el cubo dorado único de 8 verts)
    bm_av = bmesh.new()
    for iy, x_r in enumerate((-0.65, 0.0, 0.65)):
        # 3 bastidores con 4 módulos de batería/aviónica apilados
        for iz_m in range(4):
            bmesh.ops.create_cube(
                bm_av, size=1.0,
                matrix=Matrix.Translation((x_r, 2.25, 2.55 + iz_m * 0.44)) @ Matrix.Diagonal((0.52, 0.62, 0.34, 1.0))
            )
    bmesh.ops.recalc_face_normals(bm_av, faces=bm_av.faces)
    sc.link_mesh("NC_Avionics_Battery_Racks", bm_av, mats["accent_gold"], coll, root, smooth=False)

    # 2 conjuntos detallados de actuadores internos de Forward Flaps V3
    for side, sx in (("R", 1.0), ("L", -1.0)):
        bm_fa = bmesh.new()
        bmesh.ops.create_cube(bm_fa, size=1.0, matrix=Matrix.Translation((sx * 2.25, 1.35, 5.20)) @ Matrix.Diagonal((0.58, 0.66, 1.05, 1.0)))
        for dz_m in (-0.30, 0.30):
            bmesh.ops.create_cone(bm_fa, cap_ends=True, cap_tris=False, segments=16,
                                  radius1=0.18, radius2=0.18, depth=0.62,
                                  matrix=Matrix.Translation((sx * 2.15, 1.10, 5.20 + dz_m)) @ Matrix.Rotation(math.radians(90.0), 4, 'Y'))
        bmesh.ops.recalc_face_normals(bm_fa, faces=bm_fa.faces)
        sc.link_mesh(f"NC_FwdFlap_ActuatorAsm_{side}", bm_fa, mats["dark_mech"], coll, root, smooth=True)

    # 4. CATCH PINS V3 HEROICOS (Z_local = 1.00 m -> Z_total = 39.40 m, con rampa aerotérmica y placa TPS integrada!)
    z_pin = 1.00
    r_pin = sc.nosecone_radius(z_pin)
    for side, sx in (("R", 1.0), ("L", -1.0)):
        bm_cp = bmesh.new()
        # Placa base trapezoidal biselada con rampa de entrada para Chopstick + pin reforzado con punta hemisférica
        bmesh.ops.create_cube(
            bm_cp, size=1.0,
            matrix=Matrix.Translation((sx * (r_pin + 0.04), 0.14, z_pin)) @ Matrix.Diagonal((0.14, 0.56, 0.92, 1.0))
        )
        # Rampa superior deflectora de plasma
        bmesh.ops.create_cone(
            bm_cp, cap_ends=True, cap_tris=False, segments=4,
            radius1=0.34, radius2=0.05, depth=0.45,
            matrix=Matrix.Translation((sx * (r_pin + 0.04), 0.14, z_pin + 0.64)) @ Matrix.Rotation(math.radians(45.0), 4, 'Z')
        )
        # Pin estructural cilíndrico-cónico de captura
        bmesh.ops.create_cone(
            bm_cp, cap_ends=True, cap_tris=False, segments=24,
            radius1=0.145 if sx > 0 else 0.115, radius2=0.115 if sx > 0 else 0.145, depth=0.46,
            matrix=Matrix.Translation((sx * (r_pin + 0.25), 0.14, z_pin)) @ Matrix.Rotation(math.radians(90.0), 4, 'Y')
        )
        # Collarín térmico en la raíz del pin
        bmesh.ops.create_cone(
            bm_cp, cap_ends=True, cap_tris=False, segments=24,
            radius1=0.22, radius2=0.20, depth=0.10,
            matrix=Matrix.Translation((sx * (r_pin + 0.09), 0.14, z_pin)) @ Matrix.Rotation(math.radians(90.0), 4, 'Y')
        )
        bmesh.ops.recalc_face_normals(bm_cp, faces=bm_cp.faces)
        sc.link_mesh(f"NC_V3_Catch_Pin_Hero_{side}", bm_cp, mats["thrust_puck"], coll, root, smooth=True, sharp_angle_deg=28.0)

    # 5. Pods RCS / Hot-Gas Thrusters de proa + venteo de Header Tanks en el Nosecone
    for lbl, deg, z_rcs in (("Fwd_R", 52.0, 9.10), ("Fwd_L", 128.0, 9.10), ("Mid_R", 64.0, 2.85), ("Mid_L", 116.0, 2.85)):
        r_s = sc.nosecone_radius(z_rcs)
        rad = math.radians(deg)
        rot_m = Matrix.Rotation(rad, 4, 'Z')
        bm_r = bmesh.new()
        bmesh.ops.create_cube(bm_r, size=1.0,
                              matrix=rot_m @ Matrix.Translation((r_s + 0.04, 0.0, z_rcs)) @ Matrix.Diagonal((0.10, 0.26, 0.40, 1.0)))
        for dz_n in (-0.09, 0.09):
            bmesh.ops.create_cone(bm_r, cap_ends=True, cap_tris=False, segments=14,
                                  radius1=0.044, radius2=0.024, depth=0.12,
                                  matrix=rot_m @ Matrix.Translation((r_s + 0.09, 0.0, z_rcs + dz_n)) @ Matrix.Rotation(math.radians(90.0), 4, 'Y'))
        bmesh.ops.recalc_face_normals(bm_r, faces=bm_r.faces)
        sc.link_mesh(f"NC_RCS_Thruster_{lbl}", bm_r, mats["dark_mech"], coll, root, smooth=True)

    # Venteo superior de Header Tanks en +Y (Z_local = 7.40 m)
    r_v = sc.nosecone_radius(7.40)
    sc.make_tube("NC_Header_Cryo_Vent", (0.0, r_v - 0.02, 7.40), (0.0, r_v + 0.14, 7.28),
                 0.09, segs=16, mat=mats["dark_mech"], coll=coll, parent=root)

    # 6. Escudo térmico TPS curvo CONTINUO del Nosecone (z = 0.000 -> h_nc - 0.02, 0 brecha con PL:3!)
    #    con UV métrico proporcional al radio local (cero deformación hacia la punta!) + MANTA ABLATIVA BLANCA!
    bm_tps = bmesh.new()
    bm_blk = bmesh.new()
    n_z, n_arc = 32, 48
    t_rows_o, t_rows_i = [], []
    b_rows_o, b_rows_i = [], []
    arc_len_acc = [0.0]
    zs_tps = [0.000 + (h_nc - 0.03) * (iz / n_z) for iz in range(n_z + 1)]
    for iz in range(1, n_z + 1):
        dz = zs_tps[iz] - zs_tps[iz - 1]
        dr = sc.nosecone_radius(zs_tps[iz]) - sc.nosecone_radius(zs_tps[iz - 1])
        arc_len_acc.append(arc_len_acc[-1] + math.hypot(dz, dr))

    for iz, z in enumerate(zs_tps):
        r_base = sc.nosecone_radius(z)
        r0 = r_base + 0.015
        r1 = r0 + 0.055
        rb0 = r_base + 0.002
        rb1 = r_base + 0.014
        # Borde lateral escalonado hexagonal + envoltura completa hacia la punta del Nosecone (como Ship 39/42!)
        wrap_extra = 18.0 * max(0.0, (z - 8.5) / (h_nc - 8.5))
        jitter = 0.55 if (iz % 2 == 0) else -0.55
        a0 = math.radians(182.0 - wrap_extra + jitter)
        a1 = math.radians(358.0 + wrap_extra - jitter)
        ro_r, ri_r, bo_r, bi_r = [], [], [], []
        for ia in range(n_arc + 1):
            ang = a0 + (a1 - a0) * (ia / n_arc)
            c, s = math.cos(ang), math.sin(ang)
            ro_r.append(bm_tps.verts.new((r1 * c, r1 * s, z)))
            ri_r.append(bm_tps.verts.new((r0 * c, r0 * s, z)))
            bo_r.append(bm_blk.verts.new((rb1 * c, rb1 * s, z)))
            bi_r.append(bm_blk.verts.new((rb0 * c, rb0 * s, z)))
        t_rows_o.append(ro_r)
        t_rows_i.append(ri_r)
        b_rows_o.append(bo_r)
        b_rows_i.append(bi_r)

    for iz in range(n_z):
        for ia in range(n_arc):
            bm_tps.faces.new((t_rows_o[iz][ia], t_rows_o[iz][ia + 1], t_rows_o[iz + 1][ia + 1], t_rows_o[iz + 1][ia]))
            bm_tps.faces.new((t_rows_i[iz][ia + 1], t_rows_i[iz][ia], t_rows_i[iz + 1][ia], t_rows_i[iz + 1][ia + 1]))
            bm_blk.faces.new((b_rows_o[iz][ia], b_rows_o[iz][ia + 1], b_rows_o[iz + 1][ia + 1], b_rows_o[iz + 1][ia]))
            bm_blk.faces.new((b_rows_i[iz][ia + 1], b_rows_i[iz][ia], b_rows_i[iz + 1][ia], b_rows_i[iz + 1][ia + 1]))
        bm_tps.faces.new((t_rows_i[iz][0], t_rows_o[iz][0], t_rows_o[iz + 1][0], t_rows_i[iz + 1][0]))
        bm_tps.faces.new((t_rows_o[iz][-1], t_rows_i[iz][-1], t_rows_i[iz + 1][-1], t_rows_o[iz + 1][-1]))
    for ia in range(n_arc):
        bm_tps.faces.new((t_rows_o[0][ia], t_rows_i[0][ia], t_rows_i[0][ia + 1], t_rows_o[0][ia + 1]))

    bmesh.ops.remove_doubles(bm_tps, verts=bm_tps.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm_tps, faces=bm_tps.faces)
    # UV cónico métrico verdadero (u = arco real a radio local, v = longitud de meridiano -> losetas sin deformación!)
    uv_l = bm_tps.loops.layers.uv.verify()
    for f in bm_tps.faces:
        for lp in f.loops:
            co = lp.vert.co
            r_xy = math.hypot(co.x, co.y)
            ang = math.atan2(co.y, co.x)
            # Centrado en barlovento (-Y = -pi/2)
            d_ang = ang + math.pi * 0.5
            while d_ang > math.pi:
                d_ang -= 2.0 * math.pi
            while d_ang < -math.pi:
                d_ang += 2.0 * math.pi
            u_m = d_ang * max(0.35, r_xy)
            # Longitud de arco aproximada en Z
            v_m = co.z * 1.06
            lp[uv_l].uv = (u_m, v_m)
    tps = sc.link_mesh("NC_TPS_Shield", bm_tps, mats["tps"], coll, root, smooth=True, auto_uv=None)

    bmesh.ops.remove_doubles(bm_blk, verts=bm_blk.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm_blk, faces=bm_blk.faces)
    sc.apply_cylindrical_uv(bm_blk)
    sc.link_mesh("NC_TPS_Shield_Blanket", bm_blk, mats["blanket"], coll, tps, smooth=True, auto_uv=None)
    return root, tps
