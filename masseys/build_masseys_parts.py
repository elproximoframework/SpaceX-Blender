#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Generador y exportador modular para piezas de ensayo y utillaje de Massey's (EP 155) en Blender 5.1:
  1. part_test_dome_s43_1 (Articulo de ensayo estructural Ship 43.1, O 9.0 m x 5.4 m, sin cables)
     -> .blend: Soporte/SimuladorStarship/Blender/starbase/part_test_dome_s43_1.blend
     -> .glb:   Soporte/SimuladorStarship/web_simulador/models/starbase/vehicle_parts/part_test_dome_s43_1.glb
  2. part_crusher_legs_rings (Kit modular Supercrusher #2: 5 patas base, 5 patas nivel 2 con franja
     sin pintar/oxidada, 5 segmentos curvos de anillo perforado con doble hilera de orificios y plantilla)
     -> .blend: Soporte/SimuladorStarship/Blender/starbase/part_crusher_legs_rings.blend
     -> .glb:   Soporte/SimuladorStarship/web_simulador/models/starbase/vehicle_parts/part_crusher_legs_rings.glb

Ejecucion headless:
  "C:/Program Files/Blender Foundation/Blender 5.1/blender.exe" --background --factory-startup --python-exit-code 1 --python build_masseys_parts.py
"""
import math
import os
import bpy
import bmesh
from mathutils import Matrix, Vector

STARBASE_BLEND_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase"
VEHICLE_PARTS_GLB_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\web_simulador\models\starbase\vehicle_parts"


# ==============================================================================
# UTILIDADES BASE (Blender 5.1, PBR WebGL-safe)
# ==============================================================================
def reset_clean_scene():
    scene = bpy.context.scene
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for col in list(bpy.data.collections):
        bpy.data.collections.remove(col)
    for pool in (
        bpy.data.meshes,
        bpy.data.materials,
        bpy.data.lights,
        bpy.data.cameras,
        bpy.data.worlds,
        bpy.data.curves,
    ):
        for item in list(pool):
            pool.remove(item)
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0
    scene.render.engine = 'BLENDER_EEVEE'
    return scene


def hex_lin(h: str):
    h = h.lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return (lin[0], lin[1], lin[2], 1.0)


def make_pbr_mat(name: str, color_hex: str, metallic=0.0, roughness=0.45, coat=0.0):
    """Crea material Principled BSDF compatible con EEVEE y Three.js glTF 2.0 (Metallic <= 0.50)."""
    metallic = min(float(metallic), 0.50)
    roughness = max(float(roughness), 0.28)
    m = bpy.data.materials.new(name=name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    bsdf.inputs["Base Color"].default_value = hex_lin(color_hex)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if coat > 0.0 and "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat
    m.diffuse_color = hex_lin(color_hex)
    return m


def make_collection(name: str):
    c = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(c)
    return c


def make_root_empty(name: str, coll):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = 'PLAIN_AXES'
    e.empty_display_size = 1.5
    e.location = (0.0, 0.0, 0.0)
    coll.objects.link(e)
    return e


def finalize_bm_obj(name: str, bm: bmesh.types.BMesh, mats, coll, parent, smooth=True, sharp_deg=35.0):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if smooth and sharp_deg is not None:
        thresh = math.radians(sharp_deg)
        sharp_edges = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > thresh]
        if sharp_edges:
            bmesh.ops.split_edges(bm, edges=sharp_edges)
            bm.normal_update()
    me = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(me)
    bm.free()
    if smooth:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    ob = bpy.data.objects.new(name, me)
    if isinstance(mats, (list, tuple)):
        for mt in mats:
            me.materials.append(mt)
    elif mats is not None:
        me.materials.append(mats)
    coll.objects.link(ob)
    ob.parent = parent
    return ob


def count_scene_tris():
    total = 0
    for ob in bpy.data.objects:
        if ob.type == 'MESH' and ob.data:
            ob.data.calc_loop_triangles()
            total += len(ob.data.loop_triangles)
    return total


def save_and_export(blend_path: str, glb_path: str):
    os.makedirs(os.path.dirname(blend_path), exist_ok=True)
    os.makedirs(os.path.dirname(glb_path), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    bpy.ops.object.select_all(action='DESELECT')
    for obj in bpy.data.objects:
        if obj.type in ('MESH', 'EMPTY'):
            obj.select_set(True)

    bpy.ops.export_scene.gltf(
        filepath=glb_path,
        export_format='GLB',
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_materials='EXPORT',
        export_cameras=False,
        export_lights=False,
    )
    tris = count_scene_tris()
    kb = os.path.getsize(glb_path) / 1024.0
    print(f"[EXPORT] {os.path.basename(glb_path)} | tris={tris:,} | size={kb:.1f} KB")
    return tris


def bm_add_box(bm, center, dims, mat_idx=0, rot_mat=None):
    R = rot_mat.to_4x4() if rot_mat is not None else Matrix.Identity(4)
    M = Matrix.Translation(Vector(center)) @ R @ Matrix.Diagonal((dims[0], dims[1], dims[2], 1.0))
    n0 = len(bm.faces)
    bmesh.ops.create_cube(bm, size=1.0, matrix=M)
    bm.faces.ensure_lookup_table()
    for fi in range(n0, len(bm.faces)):
        bm.faces[fi].material_index = mat_idx


def bm_add_cyl(bm, center, r1, r2, depth, segs=16, mat_idx=0, rot_mat=None):
    R = rot_mat.to_4x4() if rot_mat is not None else Matrix.Identity(4)
    M = Matrix.Translation(Vector(center)) @ R
    n0 = len(bm.faces)
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=depth, matrix=M)
    bm.faces.ensure_lookup_table()
    for fi in range(n0, len(bm.faces)):
        bm.faces[fi].material_index = mat_idx


def bm_add_ring_solid(bm, z0, z1, r_out, r_in, n_seg=64, mat_idx=0):
    n0 = len(bm.faces)
    vo, vi = [], []
    for k in range(n_seg):
        a = 2.0 * math.pi * k / n_seg
        c, s = math.cos(a), math.sin(a)
        vo.append((bm.verts.new((r_out * c, r_out * s, z0)), bm.verts.new((r_out * c, r_out * s, z1))))
        vi.append((bm.verts.new((r_in * c, r_in * s, z0)), bm.verts.new((r_in * c, r_in * s, z1))))
    for k in range(n_seg):
        j = (k + 1) % n_seg
        bm.faces.new((vo[k][0], vo[j][0], vo[j][1], vo[k][1]))
        bm.faces.new((vi[j][0], vi[k][0], vi[k][1], vi[j][1]))
        bm.faces.new((vo[k][1], vo[j][1], vi[j][1], vi[k][1]))
        bm.faces.new((vi[k][0], vi[j][0], vo[j][0], vo[k][0]))
    bm.faces.ensure_lookup_table()
    for fi in range(n0, len(bm.faces)):
        bm.faces[fi].material_index = mat_idx


# ==============================================================================
# 1. ARTICULO DE ENSAYO SHIP 43.1 (part_test_dome_s43_1)
# ==============================================================================
def build_part_test_dome_s43_1():
    """Ship 43.1 (O 9.0 m x 5.4 m): cilindro 304L con anillos/soldaduras, faldon inferior con
    anillo de carga/adaptador a Can Crusher y domo elipsoidal superior, sin cables externos."""
    reset_clean_scene()
    coll = make_collection("part_test_dome_s43_1")
    root = make_root_empty("part_test_dome_s43_1_Root", coll)

    m_steel_a = make_pbr_mat("S43_1_Steel_304L_A", "#C6CCD2", metallic=0.50, roughness=0.30, coat=0.12)
    m_steel_b = make_pbr_mat("S43_1_Steel_304L_B", "#B7BFC7", metallic=0.50, roughness=0.34, coat=0.10)
    m_dome = make_pbr_mat("S43_1_Dome_304L", "#B2BAC2", metallic=0.48, roughness=0.33, coat=0.10)
    m_weld = make_pbr_mat("S43_1_Weld_Seam", "#70757C", metallic=0.45, roughness=0.52)
    m_adapter = make_pbr_mat("S43_1_Adapter_Ring", "#4A5058", metallic=0.48, roughness=0.42)
    m_stringer = make_pbr_mat("S43_1_Stringer", "#8D959E", metallic=0.45, roughness=0.44)

    R_OUT = 4.500
    WALL_T = 0.065
    R_IN = R_OUT - WALL_T
    RING_H = 1.8288
    Z_DOME_BASE = 2.0 * RING_H          # 3.6576 m
    Z_TOP = 5.400                       # altura total exacta 5.400 m
    DOME_RISE = Z_TOP - Z_DOME_BASE     # 1.7424 m
    N_SEG = 64

    # 1a. Faldón inferior con anillo de carga / adaptador a Can Crusher (Z = 0.00 -> 0.42 m)
    bm = bmesh.new()
    bm_add_ring_solid(bm, 0.00, 0.14, R_OUT, R_IN - 0.24, n_seg=N_SEG, mat_idx=0)
    bm_add_ring_solid(bm, 0.14, 0.34, R_IN, R_IN - 0.14, n_seg=N_SEG, mat_idx=0)
    # 20 mensulas / cartelas radiales internas de carga y bloques de apriete a mordazas del Can Crusher
    for k in range(20):
        ang = 2.0 * math.pi * k / 20.0
        rm = R_IN - 0.16
        bm_add_box(bm, (rm * math.cos(ang), rm * math.sin(ang), 0.26), (0.22, 0.14, 0.28),
                   mat_idx=0, rot_mat=Matrix.Rotation(ang, 3, 'Z'))
    # Anillo de refuerzo interior intermedio (Z = 1.80 m) + 32 stringers internos
    bm_add_ring_solid(bm, 1.74, 1.88, R_IN, R_IN - 0.18, n_seg=N_SEG, mat_idx=1)
    bm_add_ring_solid(bm, Z_DOME_BASE - 0.16, Z_DOME_BASE + 0.04, R_IN, R_IN - 0.20, n_seg=N_SEG, mat_idx=1)
    for k in range(32):
        ang = 2.0 * math.pi * k / 32.0
        rs = R_IN - 0.045
        bm_add_box(bm, (rs * math.cos(ang), rs * math.sin(ang), 1.95), (0.08, 0.055, 3.25),
                   mat_idx=1, rot_mat=Matrix.Rotation(ang, 3, 'Z'))
    finalize_bm_obj("S43_1_Load_Adapter_Skirt", bm, [m_adapter, m_stringer], coll, root, smooth=True, sharp_deg=32.0)

    # 1b. Cilindro de acero inoxidable 304L (2 anillos + costuras circunferenciales y verticales)
    bm = bmesh.new()
    bm_add_ring_solid(bm, 0.14, RING_H, R_OUT, R_IN, n_seg=N_SEG, mat_idx=0)
    bm_add_ring_solid(bm, RING_H, Z_DOME_BASE, R_OUT, R_IN, n_seg=N_SEG, mat_idx=1)
    # Costuras de soldadura circunferenciales (en base adaptador, entre R01/R02, y en Y-ring del domo)
    for zw in (0.14, RING_H, Z_DOME_BASE):
        bm_add_ring_solid(bm, zw - 0.014, zw + 0.014, R_OUT + 0.005, R_OUT - 0.005, n_seg=N_SEG, mat_idx=2)
    # Costuras verticales longitudinales de cierre de virolas (desfasadas 120 deg)
    for ang_deg, za, zb in ((35.0, 0.15, RING_H - 0.02), (155.0, RING_H + 0.02, Z_DOME_BASE - 0.02)):
        rad = math.radians(ang_deg)
        bm_add_box(bm, ((R_OUT + 0.002) * math.cos(rad), (R_OUT + 0.002) * math.sin(rad), 0.5 * (za + zb)),
                   (0.012, 0.024, zb - za), mat_idx=2, rot_mat=Matrix.Rotation(rad, 3, 'Z'))
    finalize_bm_obj("S43_1_Barrel_304L", bm, [m_steel_a, m_steel_b, m_weld], coll, root, smooth=True, sharp_deg=32.0)

    # 1c. Domo elipsoidal superior (Z = 3.6576 -> 5.400 m, sin cables ni instrumentacion externa)
    bm = bmesh.new()
    n_rings = 14
    rings_out, rings_in = [], []
    r_pole_cap = 0.68
    for ir in range(n_rings + 1):
        t = ir / n_rings
        r_curr = max(r_pole_cap, R_OUT * math.cos(t * math.pi * 0.5))
        s_arg = max(0.0, 1.0 - (r_curr / R_OUT) ** 2)
        z_out = Z_DOME_BASE + DOME_RISE * math.sqrt(s_arg)
        z_in = z_out - WALL_T
        ro_row, ri_row = [], []
        for k in range(N_SEG):
            a = 2.0 * math.pi * k / N_SEG
            c, s = math.cos(a), math.sin(a)
            ro_row.append(bm.verts.new((r_curr * c, r_curr * s, z_out)))
            ri_row.append(bm.verts.new((max(r_pole_cap - 0.02, r_curr - 0.02) * c,
                                        max(r_pole_cap - 0.02, r_curr - 0.02) * s, z_in)))
        rings_out.append(ro_row)
        rings_in.append(ri_row)
        if r_curr <= r_pole_cap + 1e-4:
            break
    for ir in range(len(rings_out) - 1):
        for k in range(N_SEG):
            j = (k + 1) % N_SEG
            f1 = bm.faces.new((rings_out[ir][k], rings_out[ir][j], rings_out[ir + 1][j], rings_out[ir + 1][k]))
            f1.material_index = 0
            f2 = bm.faces.new((rings_in[ir][j], rings_in[ir][k], rings_in[ir + 1][k], rings_in[ir + 1][j]))
            f2.material_index = 0
    # Cierre borde perimetral e inserto polar superior liso (alcanzando exactamente Z_TOP = 5.400 m)
    for k in range(N_SEG):
        j = (k + 1) % N_SEG
        f = bm.faces.new((rings_out[0][k], rings_in[0][k], rings_in[0][j], rings_out[0][j]))
        f.material_index = 0
    # Tapa polar soldada lisa en el vertice del domo (Z_TOP - 0.06 .. Z_TOP)
    bm_add_cyl(bm, (0.0, 0.0, Z_TOP - 0.03), r_pole_cap + 0.04, r_pole_cap, 0.06, segs=32, mat_idx=1)
    # Cordones sutiles de soldadura por sectores del domo (anillos de gajos)
    for z_gore_f in (0.35, 0.70):
        r_g = R_OUT * math.sqrt(1.0 - z_gore_f ** 2)
        z_g = Z_DOME_BASE + DOME_RISE * z_gore_f
        bm_add_ring_solid(bm, z_g - 0.012, z_g + 0.012, r_g + 0.008, r_g - 0.015, n_seg=N_SEG, mat_idx=1)
    finalize_bm_obj("S43_1_Upper_Dome", bm, [m_dome, m_weld], coll, root, smooth=True, sharp_deg=35.0)

    blend_out = os.path.join(STARBASE_BLEND_DIR, "part_test_dome_s43_1.blend")
    glb_out = os.path.join(VEHICLE_PARTS_GLB_DIR, "part_test_dome_s43_1.glb")
    tris = save_and_export(blend_out, glb_out)
    assert tris <= 25000, f"part_test_dome_s43_1 excede presupuesto: {tris} > 25000"


# ==============================================================================
# 2. KIT SUPERCRUSHER #2 (part_crusher_legs_rings)
# ==============================================================================
def _add_chamfered_column(bm, r_bot, r_top, z_bot, z_top, ang_rad, w_bot, d_bot, w_top, d_top, chamf=0.10, mat_idx=0):
    """Columna rectangular achaflanada inclinada radialmente entre (r_bot, z_bot) y (r_top, z_top)."""
    n0 = len(bm.faces)
    u = Vector((math.cos(ang_rad), math.sin(ang_rad), 0.0))        # radial hacia fuera
    t = Vector((-math.sin(ang_rad), math.cos(ang_rad), 0.0))      # tangencial

    def oct_ring(rc, zc, hw, hd):
        c = min(chamf, hw * 0.4, hd * 0.4)
        pts2 = [
            (hw - c, -hd), (hw, -hd + c), (hw, hd - c), (hw - c, hd),
            (-hw + c, hd), (-hw, hd - c), (-hw, -hd + c), (-hw + c, -hd),
        ]
        # pts2: (radial_offset, tang_offset)
        return [bm.verts.new(u * (rc + dr) + t * dt + Vector((0.0, 0.0, zc))) for (dr, dt) in pts2]

    vb = oct_ring(r_bot, z_bot, d_bot * 0.5, w_bot * 0.5)
    vt = oct_ring(r_top, z_top, d_top * 0.5, w_top * 0.5)
    for i in range(8):
        j = (i + 1) % 8
        bm.faces.new((vb[i], vb[j], vt[j], vt[i]))
    bm.faces.new(list(reversed(vb)))
    bm.faces.new(vt)
    bm.faces.ensure_lookup_table()
    for fi in range(n0, len(bm.faces)):
        bm.faces[fi].material_index = mat_idx


def build_part_crusher_legs_rings():
    """Kit modular Supercrusher #2 (012_03m14s.jpg, 014_03m49s.jpg):
      - 5 patas blancas base (SC2_Base_Leg_01..05)
      - 5 segmentos curvos del anillo superior blanco perforado con doble hilera de orificios/pernos (SC2_Ring_Segment_01..05)
      - 5 patas blancas de 2.o nivel con franja superior de acero sin pintar/oxidado lista para soldar (SC2_Tier2_Leg_01..05)
      - Plantilla metalica de alineacion (SC2_Alignment_Jig)
    """
    reset_clean_scene()
    coll = make_collection("part_crusher_legs_rings")
    root = make_root_empty("part_crusher_legs_rings_Root", coll)

    m_white = make_pbr_mat("SC2_Paint_White", "#E6E8EB", metallic=0.06, roughness=0.38)
    m_pocket = make_pbr_mat("SC2_Steel_Pocket_Dark", "#2A2E34", metallic=0.48, roughness=0.48)
    m_rust = make_pbr_mat("SC2_Steel_Unpainted_Rust", "#75472D", metallic=0.40, roughness=0.76)
    m_bare = make_pbr_mat("SC2_Steel_WeldPrep_Bare", "#565C64", metallic=0.48, roughness=0.50)
    m_hole = make_pbr_mat("SC2_Bolt_Hole_Recess", "#181B1F", metallic=0.35, roughness=0.62)
    m_jig = make_pbr_mat("SC2_Alignment_Jig_Steel", "#434A52", metallic=0.48, roughness=0.50)
    m_wood = make_pbr_mat("SC2_Cribbing_Timber", "#7D6449", metallic=0.0, roughness=0.88)
    m_hyd = make_pbr_mat("SC2_Hyd_Mount_Bracket", "#383F47", metallic=0.48, roughness=0.44)
    MATS = [m_white, m_pocket, m_rust, m_bare, m_hole, m_jig, m_wood, m_hyd]
    WH, PK, RS, BR, HL, JG, WD, HY = range(8)

    R_BASE = 5.05
    R_RING_MID = 5.05
    R_IN = 4.35
    R_OUT = 5.75            # diametro total 11.50 m
    Z_RING_BOT = 4.55
    Z_RING_TOP = 5.65
    Z_T2_BOT = 5.65
    Z_T2_TOP = 13.45        # altura total ~13.5 m (catalogo ~14.0 m)
    R_T2_TOP = 4.78

    # 1. 5 Patas blancas base (Z = 0.0 -> 5.65 m)
    for k in range(5):
        ang = math.radians(90.0 + 72.0 * k)
        R_ang = Matrix.Rotation(ang, 3, 'Z')
        u = Vector((math.cos(ang), math.sin(ang), 0.0))
        bm = bmesh.new()
        # Placa base + pernos de anclaje + cuello de encofrado/lechada (012_03m14s.jpg)
        c_base = u * R_BASE
        bm_add_box(bm, (c_base.x, c_base.y, 0.08), (1.72, 1.96, 0.16), mat_idx=PK, rot_mat=R_ang)
        bm_add_box(bm, (c_base.x, c_base.y, 0.34), (1.84, 2.08, 0.36), mat_idx=WD, rot_mat=R_ang)
        for sx in (-0.72, 0.72):
            for sy in (-0.82, 0.0, 0.82):
                p_b = c_base + R_ang @ Vector((sx, sy, 0.0))
                bm_add_cyl(bm, (p_b.x, p_b.y, 0.22), 0.045, 0.045, 0.24, segs=8, mat_idx=BR)
        # Fuste blanco achaflanado hasta Z_RING_BOT
        _add_chamfered_column(bm, R_BASE, R_RING_MID, 0.16, Z_RING_BOT, ang,
                              w_bot=1.48, d_bot=1.28, w_top=1.34, d_top=1.14, chamf=0.10, mat_idx=WH)
        # Cajon superior de paso por el anillo + bolsillo de soldadura sin pintar (012_03m14s.jpg)
        c_top = u * R_RING_MID
        bm_add_box(bm, (c_top.x, c_top.y, 0.5 * (Z_RING_BOT + Z_RING_TOP)), (1.28, 1.46, Z_RING_TOP - Z_RING_BOT),
                   mat_idx=PK, rot_mat=R_ang)
        # Marco interior oxidado/acero desnudo de asiento para pata nivel 2
        for s_side in (-0.58, 0.58):
            p_rib = c_top + R_ang @ Vector((s_side, 0.0, Z_RING_TOP - 0.12))
            bm_add_box(bm, p_rib, (0.08, 1.26, 0.36), mat_idx=RS, rot_mat=R_ang)
        for t_side in (-0.64, 0.64):
            p_rib = c_top + R_ang @ Vector((0.0, t_side, Z_RING_TOP - 0.12))
            bm_add_box(bm, p_rib, (1.16, 0.08, 0.36), mat_idx=RS, rot_mat=R_ang)
        finalize_bm_obj(f"SC2_Base_Leg_{k + 1:02d}", bm, MATS, coll, root, smooth=True, sharp_deg=35.0)

    # 2. 5 Segmentos curvos del anillo superior blanco perforado (doble hilera de orificios/pernos, 012_03m14s.jpg)
    gap_deg = 7.6  # hueco de paso en el cajon de cada pata
    n_arc = 11
    for k in range(5):
        a_start = math.radians(90.0 + 72.0 * k + gap_deg)
        a_end = math.radians(90.0 + 72.0 * (k + 1) - gap_deg)
        bm = bmesh.new()
        rings = []
        for i in range(n_arc + 1):
            a = a_start + (a_end - a_start) * (i / n_arc)
            c, s = math.cos(a), math.sin(a)
            # Seccion en cajon con labio superior ancho (R_IN..R_OUT) y alma ligeramente remetida
            vi0 = bm.verts.new((R_IN * c, R_IN * s, Z_RING_BOT))
            vo0 = bm.verts.new((R_OUT * c, R_OUT * s, Z_RING_BOT))
            vo1 = bm.verts.new((R_OUT * c, R_OUT * s, Z_RING_TOP))
            vi1 = bm.verts.new((R_IN * c, R_IN * s, Z_RING_TOP))
            rings.append((vi0, vo0, vo1, vi1))
        for i in range(n_arc):
            v0, v1 = rings[i], rings[i + 1]
            for j in range(4):
                jn = (j + 1) % 4
                f = bm.faces.new((v0[j], v0[jn], v1[jn], v1[j]))
                f.material_index = WH
        # Tapas de extremo en las juntas con el bolsillo de cada pata
        f_s = bm.faces.new((rings[0][3], rings[0][2], rings[0][1], rings[0][0]))
        f_s.material_index = PK
        f_e = bm.faces.new((rings[-1][0], rings[-1][1], rings[-1][2], rings[-1][3]))
        f_e.material_index = PK

        # Doble hilera de orificios/pernos en el ala superior blanca (10 pares por segmento = 100 orificios)
        n_holes = 10
        for ih in range(n_holes):
            ah = a_start + (a_end - a_start) * ((ih + 0.5) / n_holes)
            ch, sh = math.cos(ah), math.sin(ah)
            for rh in (4.66, 5.44):
                # Cuello de arandela blanco + orificio oscuro hundido en cara superior
                bm_add_cyl(bm, (rh * ch, rh * sh, Z_RING_TOP + 0.008), 0.095, 0.095, 0.018, segs=10, mat_idx=BR)
                bm_add_cyl(bm, (rh * ch, rh * sh, Z_RING_TOP + 0.016), 0.068, 0.068, 0.016, segs=10, mat_idx=HL)

        # Rigidizadores externos / internos y soportes de cilindros hidraulicos (2 por segmento)
        for ih in (2, 7):
            ah = a_start + (a_end - a_start) * ((ih + 0.5) / n_holes)
            R_ah = Matrix.Rotation(ah, 3, 'Z')
            # Orejeta/mensula hidraulica interior (hydraulic_cylinder_mounts)
            bm_add_box(bm, (4.16 * math.cos(ah), 4.16 * math.sin(ah), Z_RING_BOT + 0.52),
                       (0.42, 0.38, 0.52), mat_idx=HY, rot_mat=R_ah)
            bm_add_cyl(bm, (4.06 * math.cos(ah), 4.06 * math.sin(ah), Z_RING_BOT + 0.68),
                       0.12, 0.12, 0.44, segs=10, mat_idx=BR, rot_mat=R_ah)
        finalize_bm_obj(f"SC2_Ring_Segment_{k + 1:02d}", bm, MATS, coll, root, smooth=True, sharp_deg=35.0)

    # 3. 5 Patas blancas de 2.o nivel (con franja superior de acero sin pintar/oxidado, 014_03m49s.jpg)
    Z_RUST_START = Z_T2_TOP - 0.68
    Z_COLLAR_TOP = Z_T2_TOP - 0.18
    for k in range(5):
        ang = math.radians(90.0 + 72.0 * k)
        R_ang = Matrix.Rotation(ang, 3, 'Z')
        u = Vector((math.cos(ang), math.sin(ang), 0.0))
        bm = bmesh.new()
        # Brida base de empalme al bolsillo del anillo
        c_b = u * R_RING_MID
        bm_add_box(bm, (c_b.x, c_b.y, Z_T2_BOT + 0.07), (1.24, 1.42, 0.14), mat_idx=PK, rot_mat=R_ang)
        # Fuste blanco con ligera inclinacion hacia el centro (de R_RING_MID a R_T2_TOP)
        r_rust_b = R_RING_MID + (R_T2_TOP - R_RING_MID) * ((Z_RUST_START - (Z_T2_BOT + 0.14)) / (Z_T2_TOP - (Z_T2_BOT + 0.14)))
        _add_chamfered_column(bm, R_RING_MID, r_rust_b, Z_T2_BOT + 0.14, Z_RUST_START, ang,
                              w_bot=1.30, d_bot=1.10, w_top=1.14, d_top=0.98, chamf=0.09, mat_idx=WH)
        # Franja superior de acero sin pintar / oxidado lista para soldar (014_03m49s.jpg)
        r_col_b = R_RING_MID + (R_T2_TOP - R_RING_MID) * ((Z_COLLAR_TOP - (Z_T2_BOT + 0.14)) / (Z_T2_TOP - (Z_T2_BOT + 0.14)))
        _add_chamfered_column(bm, r_rust_b, r_col_b, Z_RUST_START, Z_COLLAR_TOP, ang,
                              w_bot=1.14, d_bot=0.98, w_top=1.11, d_top=0.96, chamf=0.08, mat_idx=RS)
        # Ranuras verticales de preparacion de soldadura en las caras de la franja oxidada (014_03m49s.jpg)
        c_sl = u * (0.5 * (r_rust_b + r_col_b))
        z_sl = 0.5 * (Z_RUST_START + Z_COLLAR_TOP)
        for dt in (-0.34, -0.17, 0.0, 0.17, 0.34):
            for s_face in (-0.49, 0.49):
                p_s = c_sl + R_ang @ Vector((s_face, dt, z_sl))
                bm_add_box(bm, p_s, (0.03, 0.07, 0.28), mat_idx=HL, rot_mat=R_ang)
        for dr in (-0.28, -0.10, 0.10, 0.28):
            for t_face in (-0.56, 0.56):
                p_s = c_sl + R_ang @ Vector((dr, t_face, z_sl))
                bm_add_box(bm, p_s, (0.07, 0.03, 0.28), mat_idx=HL, rot_mat=R_ang)
        # Collar superior de remate metalico oscuro y orejetas de izado laterales
        _add_chamfered_column(bm, r_col_b, R_T2_TOP, Z_COLLAR_TOP, Z_T2_TOP, ang,
                              w_bot=1.11, d_bot=0.96, w_top=1.10, d_top=0.95, chamf=0.07, mat_idx=BR)
        c_top = u * R_T2_TOP
        bm_add_box(bm, (c_top.x, c_top.y, Z_T2_TOP + 0.02), (0.82, 0.96, 0.06), mat_idx=HL, rot_mat=R_ang)
        # Orejetas laterales de izado bajo la franja oxidada
        for t_lug in (-0.59, 0.59):
            p_lug = u * r_rust_b + R_ang @ Vector((0.0, t_lug, Z_RUST_START - 0.32))
            bm_add_box(bm, p_lug, (0.18, 0.10, 0.24), mat_idx=BR, rot_mat=R_ang)
        finalize_bm_obj(f"SC2_Tier2_Leg_{k + 1:02d}", bm, MATS, coll, root, smooth=True, sharp_deg=35.0)

    # 4. Plantilla metalica de alineacion (SC2_Alignment_Jig, centrada en (0,0,0), 014_03m49s.jpg)
    bm = bmesh.new()
    # Durmientes/vigas de apoyo bajo la plantilla
    for sy in (-0.95, 0.0, 0.95):
        bm_add_box(bm, (0.0, sy, 0.08), (2.75, 0.26, 0.16), mat_idx=WD)
    # Bastidor y placa base metalica de alineacion
    bm_add_box(bm, (0.0, 0.0, 0.22), (2.55, 2.55, 0.12), mat_idx=JG)
    bm_add_box(bm, (0.0, 0.0, 0.30), (1.70, 1.70, 0.08), mat_idx=BR)
    # 4 escuadras/topes de centrado en esquinas + cartelas y pernos guia
    for sx in (-1, 1):
        for sy in (-1, 1):
            bm_add_box(bm, (sx * 0.68, sy * 0.78, 0.44), (0.34, 0.16, 0.24), mat_idx=JG)
            bm_add_box(bm, (sx * 0.78, sy * 0.68, 0.44), (0.16, 0.34, 0.24), mat_idx=JG)
            bm_add_box(bm, (sx * 0.96, sy * 0.96, 0.38), (0.28, 0.10, 0.18), mat_idx=RS,
                       rot_mat=Matrix.Rotation(math.atan2(sy, sx), 3, 'Z'))
    for k in range(8):
        a = 2.0 * math.pi * k / 8.0
        bm_add_cyl(bm, (0.58 * math.cos(a), 0.58 * math.sin(a), 0.37), 0.04, 0.04, 0.10, segs=8, mat_idx=HL)
    finalize_bm_obj("SC2_Alignment_Jig", bm, MATS, coll, root, smooth=True, sharp_deg=35.0)

    blend_out = os.path.join(STARBASE_BLEND_DIR, "part_crusher_legs_rings.blend")
    glb_out = os.path.join(VEHICLE_PARTS_GLB_DIR, "part_crusher_legs_rings.glb")
    tris = save_and_export(blend_out, glb_out)
    assert tris <= 45000, f"part_crusher_legs_rings excede presupuesto: {tris} > 45000"


if __name__ == "__main__":
    build_part_test_dome_s43_1()
    build_part_crusher_legs_rings()
    print("build_masseys_parts OK")
