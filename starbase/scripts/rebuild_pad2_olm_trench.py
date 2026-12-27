# -*- coding: utf-8 -*-
"""
rebuild_pad2_olm_trench.py
Reconstrucción arquitectónica e industrial limpia de Pad 2 OLM, búnker piramidal,
trinchera con rampas ascendentes de salida, deflector de llamas/agua bicameral,
2 conectores BQD a ~90° en caras adyacentes (+X y +Y), y limpieza del saliente +X
de Tower_Winch_Drum / Tower_Drawworks_House.

Compatible con Blender 5.1.2 (bmesh, normals hacia afuera, jerarquía glTF limpia).
NO renderiza nunca. NO toca los Chopsticks ni Tower_Hoist_Belt_Drop.
"""

import math
import bpy
import bmesh
from mathutils import Vector, Matrix


# =============================================================================
# MATERIALES PBR
# =============================================================================
def get_or_create_material(name, base_color, metallic=0.0, roughness=0.5):
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if bsdf is None:
        nt.nodes.clear()
        out = nt.nodes.new('ShaderNodeOutputMaterial')
        bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
        nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    bsdf.inputs['Base Color'].default_value = base_color
    bsdf.inputs['Metallic'].default_value = metallic
    bsdf.inputs['Roughness'].default_value = roughness
    return mat


def build_materials():
    return {
        'deck_silver': get_or_create_material(
            'Mat_OLM_Deck_Silver', (0.76, 0.78, 0.81, 1.0), metallic=0.82, roughness=0.30
        ),
        'clamp_silver': get_or_create_material(
            'Mat_Clamp_Silver', (0.74, 0.76, 0.79, 1.0), metallic=0.78, roughness=0.34
        ),
        'clamp_dark': get_or_create_material(
            'Mat_Clamp_Dark_Inner', (0.14, 0.15, 0.17, 1.0), metallic=0.55, roughness=0.45
        ),
        'bqd_armor': get_or_create_material(
            'Mat_BQD_Armor_Light', (0.62, 0.64, 0.68, 1.0), metallic=0.44, roughness=0.38
        ),
        'bqd_visor': get_or_create_material(
            'Mat_BQD_Visor_Mid', (0.42, 0.44, 0.48, 1.0), metallic=0.52, roughness=0.36
        ),
        'bunker_grey': get_or_create_material(
            'Mat_OLM_Bunker_Grey', (0.48, 0.50, 0.54, 1.0), metallic=0.06, roughness=0.70
        ),
        'bunker_dark': get_or_create_material(
            'Mat_OLM_Bunker_Dark', (0.28, 0.30, 0.34, 1.0), metallic=0.06, roughness=0.80
        ),
        'trench_floor': get_or_create_material(
            'Mat_Trench_Floor_Concrete', (0.39, 0.41, 0.44, 1.0), metallic=0.08, roughness=0.76
        ),
        'deflector_body': get_or_create_material(
            'Mat_Deflector_Body_Steel', (0.26, 0.28, 0.31, 1.0), metallic=0.65, roughness=0.42
        ),
        'deflector_pipe': get_or_create_material(
            'Mat_Deflector_Pipe_Steel', (0.48, 0.50, 0.54, 1.0), metallic=0.76, roughness=0.34
        ),
        'pad_base_white': get_or_create_material(
            'Mat_Pad_Base_White', (0.89, 0.90, 0.92, 1.0), metallic=0.02, roughness=0.72
        ),
    }


# =============================================================================
# UTILIDADES DE MALLA / BMESH
# =============================================================================
def finalize_bmesh_object(name, bm, materials, parent, collection, location=(0, 0, 0), rotation=(0, 0, 0), smooth=False):
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    for m in materials:
        mesh.materials.append(m)

    if smooth:
        for p in mesh.polygons:
            p.use_smooth = True
    else:
        for p in mesh.polygons:
            p.use_smooth = False

    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    obj.rotation_euler = rotation
    collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def add_loft_closed(bm, sections, mat_idx=0, cap_ends=True):
    """
    Crea un sólido cerrado conectando una secuencia de perfiles poligonales 2D/3D.
    Cada sección es una lista de tuplas (x, y, z) con el mismo número de puntos.
    """
    rings = []
    for sec in sections:
        rings.append([bm.verts.new(p) for p in sec])

    n_pts = len(rings[0])
    for i in range(len(rings) - 1):
        r0 = rings[i]
        r1 = rings[i + 1]
        for j in range(n_pts):
            jn = (j + 1) % n_pts
            try:
                f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
                f.material_index = mat_idx
            except ValueError:
                pass

    if cap_ends:
        try:
            f0 = bm.faces.new(list(reversed(rings[0])))
            f0.material_index = mat_idx
        except ValueError:
            pass
        try:
            f1 = bm.faces.new(rings[-1])
            f1.material_index = mat_idx
        except ValueError:
            pass
    return rings


def add_box(bm, xmin, xmax, ymin, ymax, zmin, zmax, mat_idx=0):
    v0 = bm.verts.new((xmin, ymin, zmin))
    v1 = bm.verts.new((xmax, ymin, zmin))
    v2 = bm.verts.new((xmax, ymax, zmin))
    v3 = bm.verts.new((xmin, ymax, zmin))
    v4 = bm.verts.new((xmin, ymin, zmax))
    v5 = bm.verts.new((xmax, ymin, zmax))
    v6 = bm.verts.new((xmax, ymax, zmax))
    v7 = bm.verts.new((xmin, ymax, zmax))
    faces = [
        (v0, v3, v2, v1),
        (v4, v5, v6, v7),
        (v0, v1, v5, v4),
        (v1, v2, v6, v5),
        (v2, v3, v7, v6),
        (v3, v0, v4, v7),
    ]
    for verts in faces:
        f = bm.faces.new(verts)
        f.material_index = mat_idx


def add_extruded_poly_z(bm, poly_xy, zmin, zmax, mat_idx=0):
    """Extruye un polígono 2D CCW/CW en Z de zmin a zmax."""
    bot = [bm.verts.new((x, y, zmin)) for x, y in poly_xy]
    top = [bm.verts.new((x, y, zmax)) for x, y in poly_xy]
    n = len(poly_xy)
    for i in range(n):
        inext = (i + 1) % n
        f = bm.faces.new((bot[i], bot[inext], top[inext], top[i]))
        f.material_index = mat_idx
    fb = bm.faces.new(list(reversed(bot)))
    fb.material_index = mat_idx
    ft = bm.faces.new(top)
    ft.material_index = mat_idx


# =============================================================================
# 1. MESA SUPERIOR OLM (OLM_Top_Deck) + ARO (OLM_Clamp_Ring) + 20 MORDAZAS
# =============================================================================
def build_olm_top_deck(mats, parent, col):
    bm = bmesh.new()
    n = 64  # 16 por lado, esquinas exactas en i = 0, 16, 32, 48
    r_hole = 5.10
    r_hole_bev = 5.24
    half_outer = 10.00
    half_bev = 9.72
    z_bot = 14.10
    z_top = 16.50
    z_hole_bev = 16.36
    z_out_bev = 16.22

    def sq_pt(ang, half):
        cx, sy = math.cos(ang), math.sin(ang)
        m = max(abs(cx), abs(sy))
        return half * cx / m, half * sy / m

    loops = [[] for _ in range(6)]
    for i in range(n):
        ang = (i / n) * 2.0 * math.pi + math.pi / 4.0
        cx, sy = math.cos(ang), math.sin(ang)
        bx, by = sq_pt(ang, half_bev)
        ox, oy = sq_pt(ang, half_outer)
        loops[0].append(bm.verts.new((r_hole * cx, r_hole * sy, z_bot)))
        loops[1].append(bm.verts.new((r_hole * cx, r_hole * sy, z_hole_bev)))
        loops[2].append(bm.verts.new((r_hole_bev * cx, r_hole_bev * sy, z_top)))
        loops[3].append(bm.verts.new((bx, by, z_top)))
        loops[4].append(bm.verts.new((ox, oy, z_out_bev)))
        loops[5].append(bm.verts.new((ox, oy, z_bot)))

    for k in range(6):
        kn = (k + 1) % 6
        l0, l1 = loops[k], loops[kn]
        mat_i = 1 if k == 5 else 0  # Cara inferior sobre la trinchera en acero estructural oscuro
        for i in range(n):
            inext = (i + 1) % n
            f = bm.faces.new((l0[i], l0[inext], l1[inext], l1[i]))
            f.material_index = mat_i

    return finalize_bmesh_object(
        "OLM_Top_Deck", bm, [mats['deck_silver'], mats['deflector_body']], parent, col, smooth=False
    )


def build_olm_clamp_ring(mats, parent, col):
    bm = bmesh.new()
    n = 64
    r_in = 5.10
    r_step = 5.28
    r_out = 6.20
    z_bot = 12.50
    z_mid = 14.08
    z_top = 16.44

    # Perfil cerrado de 6 vértices en el plano (R, Z)
    prof = [
        (r_in, z_bot, 1),
        (r_in, z_top, 0),
        (r_step, z_top, 0),
        (r_out, z_mid, 0),
        (r_out, z_bot, 1),
    ]
    rings = [[] for _ in range(len(prof))]
    for i in range(n):
        ang = (i / n) * 2.0 * math.pi
        cx, sy = math.cos(ang), math.sin(ang)
        for k, (r, z, _) in enumerate(prof):
            rings[k].append(bm.verts.new((r * cx, r * sy, z)))

    m = len(prof)
    for k in range(m):
        kn = (k + 1) % m
        mat_idx = prof[k][2]
        for i in range(n):
            inext = (i + 1) % n
            f = bm.faces.new((rings[k][i], rings[k][inext], rings[kn][inext], rings[kn][i]))
            f.material_index = mat_idx

    return finalize_bmesh_object(
        "OLM_Clamp_Ring", bm, [mats['clamp_silver'], mats['clamp_dark']], parent, col, smooth=False
    )


def build_holddown_clamps(mats, parent, col):
    ring_empty = bpy.data.objects.new("Pad2_HoldDown_Ring", None)
    ring_empty.empty_display_type = 'PLAIN_AXES'
    ring_empty.empty_display_size = 2.0
    ring_empty.location = (0.0, 0.0, 15.00)
    col.objects.link(ring_empty)
    ring_empty.parent = parent

    r_mount = 5.12
    for i in range(20):
        ang = (i + 0.5) * (2.0 * math.pi / 20.0)
        bm = bmesh.new()

        # Cuerpo principal en V cónico (local: +x hacia afuera/aro, -x apunta al centro del Booster)
        # Base trasera empotrada en R=5.12..5.42, punta en R=4.48 (x_local=-0.64)
        # Z local respecto a Pad2_HoldDown_Ring (Z=15.00): [-0.90, +1.45] -> mundo OLM [14.10, 16.45]
        # 2 paredes laterales convergentes + fondo en U (estilo ref_01_olm_top_bqd.png)
        for side in (-1.0, 1.0):
            # Aleta lateral cónica
            s0 = [
                (0.28, side * 0.14, -0.90),
                (0.28, side * 0.34, -0.90),
                (0.28, side * 0.34, 1.45),
                (0.28, side * 0.14, 1.45),
            ]
            s1 = [
                (-0.22, side * 0.11, -0.90),
                (-0.22, side * 0.30, -0.90),
                (-0.22, side * 0.28, 1.45),
                (-0.22, side * 0.11, 1.45),
            ]
            s2 = [
                (-0.62, side * 0.03, -0.78),
                (-0.62, side * 0.13, -0.78),
                (-0.62, side * 0.11, 1.38),
                (-0.62, side * 0.03, 1.38),
            ]
            if side < 0:
                s0, s1, s2 = [list(reversed(s)) for s in (s0, s1, s2)]
            add_loft_closed(bm, [s0, s1, s2], mat_idx=0, cap_ends=True)

        # Núcleo interior oscuro y nariz cónica frontal
        core_secs = [
            [(0.28, -0.15, -0.90), (0.28, 0.15, -0.90), (0.28, 0.15, 1.02), (0.28, -0.15, 1.02)],
            [(-0.22, -0.12, -0.90), (-0.22, 0.12, -0.90), (-0.22, 0.12, 1.02), (-0.22, -0.12, 1.02)],
            [(-0.64, -0.05, -0.78), (-0.64, 0.05, -0.78), (-0.64, 0.05, 1.25), (-0.64, -0.05, 1.25)],
        ]
        add_loft_closed(bm, core_secs, mat_idx=1, cap_ends=True)

        # Punta/nariz metálica superior que une ambas aletas en V
        tip_secs = [
            [(-0.46, -0.12, -0.82), (-0.46, 0.12, -0.82), (-0.46, 0.11, 1.38), (-0.46, -0.11, 1.38)],
            [(-0.66, -0.04, -0.74), (-0.66, 0.04, -0.74), (-0.66, 0.04, 1.34), (-0.66, -0.04, 1.34)],
        ]
        add_loft_closed(bm, tip_secs, mat_idx=0, cap_ends=True)

        cname = f"HoldDown_Clamp_{i+1:02d}"
        finalize_bmesh_object(
            cname,
            bm,
            [mats['clamp_silver'], mats['clamp_dark']],
            ring_empty,
            col,
            location=(r_mount * math.cos(ang), r_mount * math.sin(ang), 0.0),
            rotation=(0.0, 0.0, ang),
            smooth=False,
        )

    return ring_empty


# =============================================================================
# 2. DOS CONECTORES BQD A ~90° (Pad2_BQD_Hood_R en +X y Pad2_BQD_Hood_L en +Y)
# =============================================================================
def bunker_front_x(z_olm):
    """Ecuación exacta de la cara frontal +X del búnker: (11.40, 16.25) -> (21.50, 0.00)."""
    return 11.40 + (16.25 - z_olm) * (10.10 / 16.25)


def add_bqd_top_ribs(bm, x_start, x_end, y_half, z_start, z_end, n_ribs=13, mat_idx=1):
    """Añade las estrías/laminillas transversales sobre el techo del BQD (como ref_01_olm_top_bqd.png)."""
    dx = (x_end - x_start) / n_ribs
    rib_w = dx * 0.48
    for i in range(n_ribs):
        x0 = x_start + i * dx + dx * 0.15
        x1 = x0 + rib_w
        t0 = (x0 - x_start) / max(1e-6, (x_end - x_start))
        t1 = (x1 - x_start) / max(1e-6, (x_end - x_start))
        z0 = z_start + t0 * (z_end - z_start)
        z1 = z_start + t1 * (z_end - z_start)
        secs = [
            [(x0, -y_half, z0 - 0.03), (x0, y_half, z0 - 0.03), (x0, y_half - 0.04, z0 + 0.065), (x0, -y_half + 0.04, z0 + 0.065)],
            [(x1, -y_half, z1 - 0.03), (x1, y_half, z1 - 0.03), (x1, y_half - 0.04, z1 + 0.065), (x1, -y_half + 0.04, z1 + 0.065)],
        ]
        add_loft_closed(bm, secs, mat_idx=mat_idx, cap_ends=True)


def build_bqd_visor(name, tip_x_local, mats, parent_hood, col):
    """
    Construye la visera articulable hija de Pad2_BQD_Hood_R/L.
    Origen (pivote) en local (0.20, 0.0, 2.85) de la capota (= Z_olm 19.35).
    Apunta hacia -X local (hacia el centro del anillo OLM).
    """
    bm = bmesh.new()
    # Placa superior blindada biselada (Z local [-0.15, +0.22] -> Z_olm [19.20, 19.57])
    secs = [
        [(0.22, -1.24, -0.14), (0.22, 1.24, -0.14), (0.22, 1.18, 0.24), (0.22, -1.18, 0.24)],
        [(tip_x_local + 0.18, -1.24, -0.26), (tip_x_local + 0.18, 1.24, -0.26), (tip_x_local + 0.18, 1.16, 0.12), (tip_x_local + 0.18, -1.16, 0.12)],
        [(tip_x_local, -1.16, -0.34), (tip_x_local, 1.16, -0.34), (tip_x_local, 1.10, 0.04), (tip_x_local, -1.10, 0.04)],
    ]
    add_loft_closed(bm, secs, mat_idx=0, cap_ends=True)

    # Brazos laterales de bisagra bajando hacia el marco de acoplamiento (Z_olm ~18.90)
    for side in (-1.0, 1.0):
        y0 = side * 0.96
        y1 = side * 1.22
        if y0 > y1:
            y0, y1 = y1, y0
        add_box(bm, tip_x_local + 0.35, 0.18, y0, y1, -0.48, -0.10, mat_idx=1)

    # Placa interna de conector umbilical bajo la visera
    add_box(bm, tip_x_local + 0.25, 0.05, -0.82, 0.82, -0.45, -0.20, mat_idx=1)

    visor = finalize_bmesh_object(
        name,
        bm,
        [mats['bqd_visor'], mats['clamp_dark']],
        parent_hood,
        col,
        location=(0.20, 0.0, 2.85),
        rotation=(0.0, 0.0, 0.0),
        smooth=False,
    )
    visor.lock_rotation = (True, False, True)
    c = visor.constraints.new(type='LIMIT_ROTATION')
    c.name = f"Limit_{name}_Pitch"
    c.use_limit_y = True
    c.min_y = math.radians(-45.0)
    c.max_y = math.radians(15.0)
    c.owner_space = 'LOCAL'
    return visor


def build_bqd_hood_right(mats, parent, col):
    """
    Conector 1 — Pad2_BQD_Hood_R en el borde FRONTAL +X (ángulo 0°, centrado en Y = 0.0).
    Con faldón blindado inclinado descendiendo limpiamente por la cara +X del búnker
    exactamente entre los 2 nichos rectangulares (Y = ±3.8 m).
    """
    origin_x = 6.20
    origin_z = 16.50
    bm = bmesh.new()

    # 1) Capota principal sobre la mesa + quiebre facetado sobre el borde +X
    # Perfil octogonal-hexagonal facetado: base ancha ±1.70, hombro en z_h, techo ±1.32
    def hood_sec(x, z_bot, z_sh, z_top, w_bot, w_sh, w_top):
        return [
            (x, -w_bot, z_bot),
            (x,  w_bot, z_bot),
            (x,  w_sh,  z_sh),
            (x,  w_top, z_top),
            (x, -w_top, z_top),
            (x, -w_sh,  z_sh),
        ]

    # Z_olm=16.50 -> z_local=0.0; Z_olm_max=19.85 -> z_local=3.35
    s0 = hood_sec(0.00, -0.02, 2.35, 3.12, 1.66, 1.72, 1.30)  # Frente sobre anillo (X_olm=6.20)
    s1 = hood_sec(4.30, -0.02, 2.55, 3.35, 1.70, 1.76, 1.32)  # Borde de mesa (X_olm=10.50)
    s2 = hood_sec(5.60, -0.25, 1.85, 2.75, 1.68, 1.72, 1.28)  # Inicio faldón sobre búnker (X_olm=11.80)
    add_loft_closed(bm, [s0, s1, s2], mat_idx=0, cap_ends=True)

    # 2) Estrías transversales sobre el techo del capó (como ref_01_olm_top_bqd.png)
    add_bqd_top_ribs(bm, 0.25, 4.10, 1.26, 3.14, 3.34, n_ribs=13, mat_idx=1)

    # 3) Faldón inclinado descendiendo en paralelo a la rampa +X del búnker
    # Baja desde Z_olm=16.25 (z=-0.25) hasta Z_olm=5.60 (z=-10.90), sobresaliendo ~1.95 m del plano del búnker
    def skirt_sec(z_olm, depth_out, w_base, w_top):
        xb = bunker_front_x(z_olm) - origin_x
        z = z_olm - origin_z
        # Empotrado 0.55 m dentro del búnker para cero rendijas/flotación
        x_in = xb - 0.55
        x_out = xb + depth_out
        x_sh = xb + depth_out * 0.72
        return [
            (x_in,  -w_base, z),
            (x_in,   w_base, z),
            (x_sh,   w_base, z),
            (x_out,  w_top,  z),
            (x_out, -w_top,  z),
            (x_sh,  -w_base, z),
        ]

    # Transición superior del faldón conectando con s2
    # Baja limpiamente a media altura del búnker (Z=6.8 m) justo sobre el pilar central entre los 2 nichos (ref_02)
    sk0 = skirt_sec(16.25, 2.05, 1.68, 1.28)
    sk1 = skirt_sec(13.80, 1.95, 1.66, 1.26)
    sk2 = skirt_sec(8.20,  1.65, 1.56, 1.18)
    sk3 = skirt_sec(6.60,  0.10, 1.44, 1.08)  # Cierre en cuña limpia contra el plano frontal del búnker
    add_loft_closed(bm, [sk0, sk1, sk2, sk3], mat_idx=0, cap_ends=True)

    # Marco oscuro frontal donde articula la visera
    add_box(bm, -0.05, 0.35, -1.28, 1.28, 0.25, 2.75, mat_idx=2)

    hood_r = finalize_bmesh_object(
        "Pad2_BQD_Hood_R",
        bm,
        [mats['bqd_armor'], mats['bqd_visor'], mats['clamp_dark']],
        parent,
        col,
        location=(origin_x, 0.0, origin_z),
        rotation=(0.0, 0.0, 0.0),
        smooth=False,
    )
    visor_r = build_bqd_visor("Pad2_BQD_Visor_R", -1.80, mats, hood_r, col)
    return hood_r, visor_r


def build_bqd_hood_left(mats, parent, col):
    """
    Conector 2 — Pad2_BQD_Hood_L en el borde LATERAL +Y, a +90° del anterior!
    Ubicado en (X=+2.20, Y=+6.20, Z=16.50), rotado +90° en Z:
      - Su +X local apunta hacia +Y OLM (sobresaliendo sobre la boca +Y de la trinchera hasta Y=12.20)
      - Su visera (-X local) apunta hacia -Y OLM (directo hacia el Booster, R≈4.61 m)
      - Soporte inferior facetado en cuña enrasado al canto +Y de la mesa (Y=10.0, Z∈[14.1, 16.5]).
    """
    bm = bmesh.new()

    def hood_sec(x, z_bot, z_sh, z_top, w_bot, w_sh, w_top):
        return [
            (x, -w_bot, z_bot),
            (x,  w_bot, z_bot),
            (x,  w_sh,  z_sh),
            (x,  w_top, z_top),
            (x, -w_top, z_top),
            (x, -w_sh,  z_sh),
        ]

    # Cuerpo principal sobre la mesa (x_local 0.0..3.80 -> Y_olm 6.20..10.00)
    # y voladizo compacto sobre la boca +Y de la trinchera (x_local 3.80..6.00 -> Y_olm 10.00..12.20)
    s0 = hood_sec(0.00, -0.02, 2.35, 3.12, 1.66, 1.72, 1.30)  # Frente sobre anillo (Y_olm=6.20)
    s1 = hood_sec(3.85, -0.02, 2.55, 3.35, 1.70, 1.76, 1.32)  # Borde +Y de la mesa (Y_olm=10.05)
    s2 = hood_sec(5.85,  0.45, 1.60, 2.15, 1.56, 1.62, 1.20)  # Voladizo blindado inclinado (Y_olm=12.05)
    s3 = hood_sec(6.10,  0.65, 1.20, 1.55, 1.38, 1.44, 1.05)  # Nariz trasera facetada (Y_olm=12.30)
    add_loft_closed(bm, [s0, s1, s2, s3], mat_idx=0, cap_ends=True)

    # Estrías transversales en el techo (idénticas al conector +X)
    add_bqd_top_ribs(bm, 0.25, 3.70, 1.26, 3.14, 3.34, n_ribs=12, mat_idx=1)

    # Cuña/ménsula soporte inferior apoyada limpiamente contra el canto +Y de la mesa (x_local=3.80 -> Y_olm=10.00)
    c0 = [
        (3.45, -1.55, -2.35), (3.45, 1.55, -2.35),
        (3.45,  1.66,  0.02), (3.45, -1.66, 0.02),
    ]
    c1 = [
        (3.85, -1.55, -2.35), (3.85, 1.55, -2.35),
        (3.85,  1.66,  0.02), (3.85, -1.66, 0.02),
    ]
    c2 = [
        (5.65, -1.35,  0.30), (5.65, 1.35,  0.30),
        (5.65,  1.54,  0.55), (5.65, -1.54, 0.55),
    ]
    add_loft_closed(bm, [c0, c1, c2], mat_idx=0, cap_ends=True)

    # Marco oscuro frontal donde articula la visera
    add_box(bm, -0.05, 0.35, -1.28, 1.28, 0.25, 2.75, mat_idx=2)

    hood_l = finalize_bmesh_object(
        "Pad2_BQD_Hood_L",
        bm,
        [mats['bqd_armor'], mats['bqd_visor'], mats['clamp_dark']],
        parent,
        col,
        location=(2.20, 6.20, 16.50),
        rotation=(0.0, 0.0, math.pi / 2.0),
        smooth=False,
    )
    # Con origin=(2.20, 6.20), pivote en (2.20, 6.40) -> tip_x_local=-2.35 -> Y_olm=4.05 -> R=sqrt(2.2^2+4.05^2)=4.61 m
    visor_l = build_bqd_visor("Pad2_BQD_Visor_L", -2.35, mats, hood_l, col)
    return hood_l, visor_l


# =============================================================================
# 3. DEFLECTOR BICAMERAL SÓLIDO + TUBERÍAS REFRIGERADAS POR AGUA
# =============================================================================
def deflector_z(y):
    """
    Perfil bicameral simétrico en Y:
      - Cresta central nítida en Y=0, Z=+11.20 m
      - Curva cóncava suave tangenciando Z=-5.00 m en Y=±13.50 m
      - Plano en Z=-5.00 m para |Y| ∈ [13.50, 14.00]
    """
    ay = abs(y)
    if ay >= 13.50:
        return -5.00
    t = ay / 13.50
    return -5.00 + 16.20 * ((1.0 - t) ** 2.35)


def build_flame_deflector(mats, parent, col):
    # --- Cuerpo macizo bicameral (Flame_Deflector_Body) ---
    bm = bmesh.new()
    n_half = 28
    ys = [-14.00]
    for i in range(n_half, 0, -1):
        ys.append(-13.50 * (i / n_half))
    ys.append(0.0)
    for i in range(1, n_half + 1):
        ys.append(13.50 * (i / n_half))
    ys.append(14.00)

    # Perfil cerrado en YZ (curva superior + base plana Z=-5.06)
    prof_yz = [(y, deflector_z(y)) for y in ys]
    prof_yz.append((14.00, -5.06))
    prof_yz.append((-14.00, -5.06))

    # Extruido de X=-6.56 a X=+6.56 (penetra 6cm en los muros laterales X=±6.50 -> CERO huecos!)
    x0, x1 = -6.56, 6.56
    ring0 = [bm.verts.new((x0, y, z)) for y, z in prof_yz]
    ring1 = [bm.verts.new((x1, y, z)) for y, z in prof_yz]
    m = len(prof_yz)
    for i in range(m):
        inext = (i + 1) % m
        f = bm.faces.new((ring0[i], ring0[inext], ring1[inext], ring1[i]))
        f.material_index = 0
    f_l = bm.faces.new(list(reversed(ring0)))
    f_l.material_index = 0
    f_r = bm.faces.new(ring1)
    f_r.material_index = 0

    # Arista/cresta superior blindada en Y=0, Z=11.20 (muy visible desde arriba por el anillo OLM)
    crest_secs = [
        [(x0, -0.34, 10.65), (x0, 0.34, 10.65), (x0, 0.16, 11.28), (x0, -0.16, 11.28)],
        [(x1, -0.34, 10.65), (x1, 0.34, 10.65), (x1, 0.16, 11.28), (x1, -0.16, 11.28)],
    ]
    add_loft_closed(bm, crest_secs, mat_idx=1, cap_ends=True)

    body_obj = finalize_bmesh_object(
        "Flame_Deflector_Body",
        bm,
        [mats['deflector_body'], mats['deflector_pipe']],
        parent,
        col,
        smooth=False,
    )

    # --- Revestimiento denso de tuberías refrigeradas (Flame_Deflector_Pipes) ---
    bmp = bmesh.new()
    # 25 canales/tuberías paralelas a lo largo de X ∈ [-6.0, +6.0] siguiendo exactamente ambas curvas
    n_pipes = 25
    xs_pipes = [-6.00 + i * (12.00 / (n_pipes - 1)) for i in range(n_pipes)]
    n_seg = 22
    pipe_r = 0.16

    for side in (-1.0, 1.0):
        # Precalcular puntos y normales de la curva en este lado
        pts_yz = []
        nrm_yz = []
        for s in range(n_seg + 1):
            t = s / n_seg
            y = side * (0.28 + t * (13.30 - 0.28))
            z = deflector_z(y)
            # Derivada numérica
            eps = 0.02
            dz = (deflector_z(y + eps * side) - deflector_z(y - eps * side)) / (2.0 * eps * side)
            # Tangente hacia +side: (side, dz*side) -> normal hacia arriba/afuera
            ty, tz = side, dz * side
            # Normal perpendicular apuntando hacia Z positivo y side positivo
            ny, nz = -tz * side, ty * side  # espera: si side=+1, ty=+1, tz<0 -> (-tz, +1) apunta (+Y, +Z)!
            if side < 0:
                ny, nz = tz, -ty  # side=-1, ty=-1, tz<0 -> (tz<0 => -Y, -ty=+1 => +Z)!
            ln = math.hypot(ny, nz)
            ny, nz = ny / ln, nz / ln
            pts_yz.append((y, z))
            nrm_yz.append((ny, nz))

        # Construir cada tubo pegado a la cara curva (sección hexagonal semi-empotrada)
        for xp in xs_pipes:
            secs = []
            for (y, z), (ny, nz) in zip(pts_yz, nrm_yz):
                # Centro desplazado +0.05 a lo largo de la normal (base empotrada en Flame_Deflector_Body)
                cy = y + ny * 0.04
                cz = z + nz * 0.04
                sec = [
                    (xp - pipe_r,       cy - ny * 0.10, cz - nz * 0.10),
                    (xp + pipe_r,       cy - ny * 0.10, cz - nz * 0.10),
                    (xp + pipe_r * 0.9, cy + ny * 0.08, cz + nz * 0.08),
                    (xp + pipe_r * 0.5, cy + ny * 0.17, cz + nz * 0.17),
                    (xp - pipe_r * 0.5, cy + ny * 0.17, cz + nz * 0.17),
                    (xp - pipe_r * 0.9, cy + ny * 0.08, cz + nz * 0.08),
                ]
                if side < 0:
                    sec = list(reversed(sec))
                secs.append(sec)
            add_loft_closed(bmp, secs, mat_idx=0, cap_ends=True)

        # Colector/distribuidor cilíndrico horizontal en la base (Y = ±13.55, Z = -4.62)
        ym = side * 13.55
        zm = -4.62
        rm = 0.40
        n_c = 12
        sec_l = []
        sec_r = []
        for k in range(n_c):
            a = (k / n_c) * 2.0 * math.pi
            yy = ym + rm * math.cos(a)
            zz = zm + rm * math.sin(a)
            sec_l.append((-6.52, yy, zz))
            sec_r.append((6.52, yy, zz))
        add_loft_closed(bmp, [sec_l, sec_r], mat_idx=1, cap_ends=True)

        # 2 vigas transversales de sujeción de tuberías sobre la cara curva
        for s_bar in (6, 14):
            y, z = pts_yz[s_bar]
            ny, nz = nrm_yz[s_bar]
            b_secs = [
                [
                    (-6.50, y - 0.18 + ny * 0.00, z - 0.10 + nz * 0.00),
                    (-6.50, y + 0.18 + ny * 0.00, z + 0.10 + nz * 0.00),
                    (-6.50, y + 0.14 + ny * 0.24, z + 0.08 + nz * 0.24),
                    (-6.50, y - 0.14 + ny * 0.24, z - 0.08 + nz * 0.24),
                ],
                [
                    (6.50, y - 0.18 + ny * 0.00, z - 0.10 + nz * 0.00),
                    (6.50, y + 0.18 + ny * 0.00, z + 0.10 + nz * 0.00),
                    (6.50, y + 0.14 + ny * 0.24, z + 0.08 + nz * 0.24),
                    (6.50, y - 0.14 + ny * 0.24, z - 0.08 + nz * 0.24),
                ],
            ]
            add_loft_closed(bmp, b_secs, mat_idx=1, cap_ends=True)

    pipes_obj = finalize_bmesh_object(
        "Flame_Deflector_Pipes",
        bmp,
        [mats['deflector_pipe'], mats['clamp_dark']],
        parent,
        col,
        smooth=False,
    )
    return body_obj, pipes_obj


# =============================================================================
# 4. BÚNKER PIRAMIDAL SIMÉTRICO (OLM_Pyramid_Bunker) CON 2 NICHOS
# =============================================================================
def build_pyramid_bunker(mats, parent, col):
    """
    Búnker piramidal frontal +X perfectamente simétrico en Y:
      - 3 caras inclinadas trapezoidales matemáticamente planas
      - Cara frontal +X: (X=10.40, Z=16.25, Y=±7.20) -> (X=21.50, Z=0.00, Y=±9.60)
      - Flancos ±Y a ~45°: (10.40, ±7.20, 16.25)-(6.50, ±10.20, 16.25) -> (21.50, ±9.60, 0.00)-(12.92, ±16.20, 0.00)
      - 2 nichos rectangulares verticales simétricos en Y = ±3.80 m (ancho 2.20 m, Z ∈ [0.00, 4.80], prof. ~1.82 m)
      - Pared interior hacia la trinchera en X = +6.50 bajando hasta Z = -5.06 (cero huecos!).
    """
    bm = bmesh.new()

    z_top = 16.25
    z_niche = 4.80
    z_gnd = 0.00
    z_pit = -5.06

    x_top_f = 11.40
    x_gnd_f = 21.50
    x_niche_f = bunker_front_x(z_niche)  # ~18.517
    x_niche_back = x_niche_f - 1.85      # ~16.667

    y_top_f = 9.20
    y_gnd_f = 11.50
    y_niche_f = y_top_f + (z_top - z_niche) / z_top * (y_gnd_f - y_top_f)

    # Nichos: Y ∈ [-4.90, -2.70] y [+2.70, +4.90] (centros en ±3.80, ancho 2.20)
    n1_a, n1_b = -4.90, -2.70
    n2_a, n2_b = 2.70, 4.90

    # --- Vértices principales ---
    # Tapa superior (Z = 16.25): envuelve 100% las esquinas (+10.0, ±10.0) de OLM_Top_Deck!
    # Vector superior flanco = (-4.90, ±2.60); vector inferior flanco = 1.85 * (-4.90, ±2.60) = (-9.065, ±4.81) -> 100% PLANO!
    t_in_n = bm.verts.new((6.50, -11.80, z_top))
    t_fr_n = bm.verts.new((x_top_f, -y_top_f, z_top))
    t_fr_p = bm.verts.new((x_top_f,  y_top_f, z_top))
    t_in_p = bm.verts.new((6.50,  11.80, z_top))

    # Nivel dintel de nichos (Z = 4.80) sobre la cara frontal +X
    m_fl   = bm.verts.new((x_niche_f, -y_niche_f, z_niche))
    m_n1a  = bm.verts.new((x_niche_f, n1_a, z_niche))
    m_n1b  = bm.verts.new((x_niche_f, n1_b, z_niche))
    m_n2a  = bm.verts.new((x_niche_f, n2_a, z_niche))
    m_n2b  = bm.verts.new((x_niche_f, n2_b, z_niche))
    m_fr   = bm.verts.new((x_niche_f,  y_niche_f, z_niche))

    # Nivel suelo (Z = 0.00) sobre la cara frontal +X
    b_fl   = bm.verts.new((x_gnd_f, -y_gnd_f, z_gnd))
    b_n1a  = bm.verts.new((x_gnd_f, n1_a, z_gnd))
    b_n1b  = bm.verts.new((x_gnd_f, n1_b, z_gnd))
    b_n2a  = bm.verts.new((x_gnd_f, n2_a, z_gnd))
    b_n2b  = bm.verts.new((x_gnd_f, n2_b, z_gnd))
    b_fr   = bm.verts.new((x_gnd_f,  y_gnd_f, z_gnd))

    # Esquinas exteriores flancos a nivel suelo (Z = 0.00)
    b_out_n = bm.verts.new((12.435, -16.31, z_gnd))
    b_out_p = bm.verts.new((12.435,  16.31, z_gnd))
    b_in_n  = bm.verts.new((6.50,   -16.31, z_gnd))
    b_in_p  = bm.verts.new((6.50,    16.31, z_gnd))

    # Fondo de los 2 nichos (pared vertical en X = x_niche_back)
    k_n1a_t = bm.verts.new((x_niche_back, n1_a, z_niche))
    k_n1b_t = bm.verts.new((x_niche_back, n1_b, z_niche))
    k_n1a_b = bm.verts.new((x_niche_back, n1_a, z_gnd))
    k_n1b_b = bm.verts.new((x_niche_back, n1_b, z_gnd))

    k_n2a_t = bm.verts.new((x_niche_back, n2_a, z_niche))
    k_n2b_t = bm.verts.new((x_niche_back, n2_b, z_niche))
    k_n2a_b = bm.verts.new((x_niche_back, n2_a, z_gnd))
    k_n2b_b = bm.verts.new((x_niche_back, n2_b, z_gnd))

    # --- Caras del cuerpo superior del búnker (Z ∈ [0, 16.25]) ---
    def mkf(verts, mat_idx=0):
        f = bm.faces.new(verts)
        f.material_index = mat_idx
        return f

    # Tapa superior
    mkf((t_in_n, t_fr_n, t_fr_p, t_in_p), 0)

    # Cara frontal +X superior (Z = 4.80 .. 16.25) -> un polígono plano limpio dividido en quads/strip
    mkf((t_fr_n, m_fl, m_n1a, m_n1b, m_n2a, m_n2b, m_fr, t_fr_p), 0)

    # 3 pilares frontales en Z ∈ [0.00, 4.80] flanqueando los 2 nichos
    mkf((m_fl, b_fl, b_n1a, m_n1a), 0)    # Pilar -Y
    mkf((m_n1b, b_n1b, b_n2a, m_n2a), 0)  # Pilar central (bajo faldón BQD)
    mkf((m_n2b, b_n2b, b_fr, m_fr), 0)    # Pilar +Y

    # Nicho 1 (-Y: [-4.90, -2.70])
    mkf((m_n1a, b_n1a, k_n1a_b, k_n1a_t), 1)  # Pared lateral -Y
    mkf((m_n1b, k_n1b_t, k_n1b_b, b_n1b), 1)  # Pared lateral +Y
    mkf((m_n1a, k_n1a_t, k_n1b_t, m_n1b), 1)  # Techo horizontal
    mkf((k_n1a_t, k_n1a_b, k_n1b_b, k_n1b_t), 1)  # Fondo vertical

    # Nicho 2 (+Y: [+2.70, +4.90])
    mkf((m_n2a, b_n2a, k_n2a_b, k_n2a_t), 1)  # Pared lateral -Y
    mkf((m_n2b, k_n2b_t, k_n2b_b, b_n2b), 1)  # Pared lateral +Y
    mkf((m_n2a, k_n2a_t, k_n2b_t, m_n2b), 1)  # Techo horizontal
    mkf((k_n2a_t, k_n2a_b, k_n2b_b, k_n2b_t), 1)  # Fondo vertical

    # 2 Flancos inclinados achaflanados (100% planos, conectando también con m_fl / m_fr sin T-junctions!)
    mkf((t_in_n, b_out_n, b_fl, m_fl, t_fr_n), 0)  # Flanco -Y
    mkf((t_fr_p, m_fr, b_fr, b_out_p, t_in_p), 0)  # Flanco +Y

    # Cierres laterales hacia las bocas ±Y de la trinchera
    mkf((t_in_n, b_in_n, b_out_n), 0)
    mkf((t_in_p, b_out_p, b_in_p), 0)

    # Cara interior vertical contra la trinchera (X = 6.50, Z = 0..16.25)
    mkf((t_in_p, b_in_p, b_in_n, t_in_n), 0)

    # Cierre inferior del cuerpo superior en Z = 0.00 (evitando T-junctions)
    mkf((b_in_n, b_in_p, b_out_p, b_fr, b_n2b, k_n2b_b, k_n2a_b, b_n2a, b_n1b, k_n1b_b, k_n1a_b, b_n1a, b_fl, b_out_n), 0)

    # --- Zócalo subterráneo bajo el búnker (Z ∈ [-5.06, 0.00]) cerrando la pared +X del foso ---
    add_box(bm, 6.50, 12.40, -16.31, 16.31, z_pit, 0.02, mat_idx=0)

    return finalize_bmesh_object(
        "OLM_Pyramid_Bunker",
        bm,
        [mats['bunker_grey'], mats['bunker_dark']],
        parent,
        col,
        smooth=False,
    )


# =============================================================================
# 5. MUROS DE TRINCHERA (Trench_Wing_Walls) Y RAMPAS DE SALIDA (Trench_Floor_Liner)
# =============================================================================
def trench_floor_z(y):
    """
    Perfil longitudinal del suelo de la trinchera:
      - Plano en Z = -5.00 para |Y| <= 14.00
      - Transición curva suave y rampa ascendente de |Y| = 14.00 -> 31.00 hasta Z = 0.00
      - Labio horizontal de salida a Z = 0.00 en |Y| ∈ [31.00, 32.00]
    """
    ay = abs(y)
    if ay <= 14.00:
        return -5.00
    if ay >= 31.00:
        return 0.00
    # Smooth-start ramp: suave al pie (Y=14..16.5) y pendiente lineal limpia hasta Y=31.0
    t = (ay - 14.00) / (31.00 - 14.00)
    # Mezcla C1 suave al pie (t < 0.15) y lineal limpia en la rampa principal
    if t < 0.15:
        s = t / 0.15
        # Parabólica que empalma valor y pendiente con la recta en t=0.15
        # Pendiente recta: m = 1 / (1 - 0.075) = 1 / 0.925
        m = 1.0 / 0.925
        u = 0.5 * m * 0.15 * (s * s)
    else:
        m = 1.0 / 0.925
        u = 0.5 * m * 0.15 + m * (t - 0.15)
    return -5.00 + 5.00 * u


def build_trench_floor_liner(mats, parent, col):
    """
    Solera de la trinchera y rampas ascendentes simétricas en ±Y (X ∈ [-6.56, +6.56], Y ∈ [-31.50, +31.50]).
    Desemboca limpiamente a nivel Z = 0.00 en ambos extremos (SIN muro vertical ciego!).
    """
    bm = bmesh.new()
    # Muestreo denso en las transiciones de rampa
    ys = [-31.50, -31.00, -27.00, -23.00, -19.00, -16.80, -15.80, -15.00, -14.40, -14.00,
          0.00,
          14.00, 14.40, 15.00, 15.80, 16.80, 19.00, 23.00, 27.00, 31.00, 31.50]

    x_half = 6.56  # Penetra 6cm bajo los muros laterales X=±6.50 para CERO rendijas
    thick = 0.55

    sections = []
    for y in ys:
        zt = trench_floor_z(y)
        zb = zt - thick
        sections.append([
            (-x_half, y, zb),
            ( x_half, y, zb),
            ( x_half, y, zt),
            (-x_half, y, zt),
        ])

    add_loft_closed(bm, sections, mat_idx=0, cap_ends=True)
    return finalize_bmesh_object(
        "Trench_Floor_Liner",
        bm,
        [mats['trench_floor']],
        parent,
        col,
        smooth=False,
    )


def build_trench_wing_walls(mats, parent, col):
    """
    Muros laterales gruesos, macizos, 100% cerrados y con normales hacia afuera:
      - Lado -X (hacia la torre): muro estructural bajo la mesa + 2 espaldones inclinados
        bajando en dos tramos angulados limpios hasta el final de las rampas (Y = ±31.5 m),
        como ref_02_full_tower_olm.png.
      - Lado +X (costado de las rampas de salida): 2 muros macizos simétricos enlazando
        herméticamente con los flancos del búnker hasta Y = ±31.5 m.
      - Extremos Y = ±31.5 m abiertos al nivel de la plataforma (Z = 0.00).
    """
    bm = bmesh.new()
    z_bot = -5.12

    # --- 1) MURO COMPLETO LADO -X (Y = -31.50 .. +31.50) ---
    # Secciones en el plano XZ: (X_in=-6.50 vertical, X_out inclinado hacia la torre)
    # Bajo la mesa (Y ∈ [-10.0, +10.0]) llega a Z=14.12 bajo la losa metálica y sube a 16.22 en el canto -X
    def west_sec(y, x_out_bot, x_out_top, z_top_in, z_top_out):
        return [
            (-6.50,      y, z_bot),
            (x_out_bot,  y, z_bot),
            (x_out_bot,  y, 0.00),
            (x_out_top,  y, z_top_out),
            (-6.50,      y, z_top_in),
        ]

    # Dos alas anguladas simétricas en -X (Y <= -10.0 y Y >= +10.0) + cuerpo central bajo la mesa
    # Cuerpo central bajo la mesa (Y ∈ [-10.0, +10.0]) con talud frontal limpio hacia la torre
    # En Y = ±10.0, el borde exterior sube hasta Z=16.22 en X=-10.0 (enrasado con el bisel de la mesa)
    west_sections = [
        west_sec(-31.50,  -9.60,  -9.40,  0.55,  0.55),
        west_sec(-24.00, -10.40,  -9.60,  2.10,  2.10),
        west_sec(-18.20, -11.80,  -9.80,  4.60,  4.60),
        west_sec(-10.10, -15.40, -10.00, 16.22, 16.22),
        west_sec( -9.90, -15.40, -10.00, 14.12, 16.20),
        west_sec(  9.90, -15.40, -10.00, 14.12, 16.20),
        west_sec( 10.10, -15.40, -10.00, 16.22, 16.22),
        west_sec( 18.20, -11.80,  -9.80,  4.60,  4.60),
        west_sec( 24.00, -10.40,  -9.60,  2.10,  2.10),
        west_sec( 31.50,  -9.60,  -9.40,  0.55,  0.55),
    ]
    add_loft_closed(bm, west_sections, mat_idx=0, cap_ends=True)

    # --- 2) MUROS LATERALES LADO +X DE LAS RAMPAS DE SALIDA (+Y y -Y) ---
    # Enlazan limpiamente dentro del encuentro del búnker (|Y|=11.5..16.2) hasta |Y|=31.50
    def east_sec(y, x_out_bot, x_out_top, z_top):
        return [
            (6.50,      y, z_bot),
            (6.50,      y, z_top),
            (x_out_top, y, z_top),
            (x_out_bot, y, 0.00),
            (x_out_bot, y, z_bot),
        ]

    for sign in (-1.0, 1.0):
        e_secs = [
            east_sec(sign * 12.20, 10.20,  9.20, 12.00),  # Empotrado dentro del búnker
            east_sec(sign * 16.31, 12.40,  9.50,  5.00),  # Encuentro limpio con arista B3 del búnker
            east_sec(sign * 22.00, 10.80,  9.50,  2.50),
            east_sec(sign * 31.50,  9.60,  9.40,  0.55),  # Remate bajo en la boca de la rampa
        ]
        if sign < 0:
            e_secs = list(reversed(e_secs))
        add_loft_closed(bm, e_secs, mat_idx=0, cap_ends=True)

    return finalize_bmesh_object(
        "Trench_Wing_Walls",
        bm,
        [mats['bunker_grey']],
        parent,
        col,
        smooth=False,
    )


# =============================================================================
# 6. LOSA BASE POLIGONAL BISELADA (Pad_Base_Slab)
# =============================================================================
def build_pad_base_slab(mats, parent, col):
    """
    Losa perimetral blanca/hormigón claro con contorno poligonal biselado
    envolviendo la torre (-X), el búnker (+X) y las dos bocas ±Y de la trinchera,
    Z ∈ [-5.50, 0.00], SIN atravesar el canal de la trinchera (X ∈ [-6.50, +6.50], Y ∈ [-31.00, +31.00]).
    """
    bm = bmesh.new()
    z_bot = -5.50
    z_mid = -5.06
    z_top = -0.01  # -1cm respecto a Z=0.00 para cero z-fighting con la torre y labio de rampa

    # Contorno poligonal exterior completo (en sentido CCW)
    outer_poly = [
        (-62.50, -22.50),
        (-19.50, -22.50),
        (-13.50, -35.80),
        ( 12.80, -35.80),
        ( 16.20, -22.00),
        ( 26.20, -11.50),
        ( 26.20,  11.50),
        ( 16.20,  22.00),
        ( 12.80,  35.80),
        (-13.50,  35.80),
        (-19.50,  22.50),
        (-62.50,  22.50),
    ]

    # 1) Placa de cimentación continua bajo todo el conjunto (Z ∈ [-5.50, -5.08])
    add_extruded_poly_z(bm, outer_poly, z_bot, z_mid - 0.02, mat_idx=0)

    # 2) Paño Oeste (X <= -6.50): envuelve torre, drawworks y flancos -X de las rampas
    west_poly = [
        (-62.50, -22.50),
        (-19.50, -22.50),
        (-13.50, -35.80),
        ( -6.50, -35.80),
        ( -6.50,  35.80),
        (-13.50,  35.80),
        (-19.50,  22.50),
        (-62.50,  22.50),
    ]
    add_extruded_poly_z(bm, west_poly, z_mid, z_top, mat_idx=0)

    # 3) Paño Este (X >= +6.50): envuelve búnker piramidal +X y flancos +X de las rampas
    east_poly = [
        ( 6.50, -35.80),
        (12.80, -35.80),
        (16.20, -22.00),
        (26.20, -11.50),
        (26.20,  11.50),
        (16.20,  22.00),
        (12.80,  35.80),
        ( 6.50,  35.80),
    ]
    add_extruded_poly_z(bm, east_poly, z_mid, z_top, mat_idx=0)

    # 4) Paños Norte (+Y) y Sur (-Y) más allá de la salida de las rampas (|Y| ∈ [31.00, 35.80])
    # Enrasados con la salida de la rampa en Y = ±31.00, Z = 0.00!
    add_box(bm, -6.51, 6.51,  31.00,  35.80, z_mid + 0.01, z_top, mat_idx=0)
    add_box(bm, -6.51, 6.51, -35.80, -31.00, z_mid + 0.01, z_top, mat_idx=0)

    return finalize_bmesh_object(
        "Pad_Base_Slab",
        bm,
        [mats['pad_base_white']],
        parent,
        col,
        smooth=False,
    )


# =============================================================================
# 7. RECONSTRUCCIÓN COMPLETA DE pad2_olm_trench_Root
# =============================================================================
def rebuild_pad2_olm_trench(parent_assembly=None, root_location=(0.0, 0.0, 0.0), collection_name="pad2_olm_trench"):
    """
    Elimina la antigua sub-jerarquía de pad2_olm_trench_Root (si existe) y reconstruye
    toda la geometría limpia bajo un nuevo pad2_olm_trench_Root en root_location.
    """
    # Obtener o crear colección
    col = bpy.data.collections.get(collection_name)
    if col is None:
        col = bpy.data.collections.new(collection_name)
        bpy.context.scene.collection.children.link(col)

    # Eliminar objetos previos bajo pad2_olm_trench_Root (sin tocar nada fuera de él)
    old_root = bpy.data.objects.get("pad2_olm_trench_Root")
    if old_root is not None:
        to_delete = [old_root] + list(old_root.children_recursive)
        for obj in reversed(to_delete):
            mesh_data = obj.data if obj.type == 'MESH' else None
            bpy.data.objects.remove(obj, do_unlink=True)
            if mesh_data is not None and mesh_data.users == 0:
                bpy.data.meshes.remove(mesh_data)

    # Crear materiales
    mats = build_materials()

    # Crear Root Empty
    root = bpy.data.objects.new("pad2_olm_trench_Root", None)
    root.empty_display_type = 'PLAIN_AXES'
    root.empty_display_size = 3.0
    root.location = root_location
    col.objects.link(root)
    if parent_assembly is not None:
        root.parent = parent_assembly

    # Socket_Vehicle_Mount en (0, 0, 16.50)
    sock = bpy.data.objects.new("Socket_Vehicle_Mount", None)
    sock.empty_display_type = 'ARROWS'
    sock.empty_display_size = 2.5
    sock.location = (0.0, 0.0, 16.50)
    col.objects.link(sock)
    sock.parent = root

    # Construir toda la geometría
    build_olm_top_deck(mats, root, col)
    build_olm_clamp_ring(mats, root, col)
    build_holddown_clamps(mats, root, col)
    build_bqd_hood_right(mats, root, col)
    build_bqd_hood_left(mats, root, col)
    build_flame_deflector(mats, root, col)
    build_pyramid_bunker(mats, root, col)
    build_trench_floor_liner(mats, root, col)
    build_trench_wing_walls(mats, root, col)
    build_pad_base_slab(mats, root, col)

    return root


# =============================================================================
# 8. LIMPIEZA DEL SALIENTE +X DE Tower_Winch_Drum / Tower_Drawworks_House
# =============================================================================
def _get_connected_islands(bm):
    bm.verts.ensure_lookup_table()
    visited = set()
    islands = []
    for v in bm.verts:
        if v.index in visited:
            continue
        stack = [v]
        comp = []
        visited.add(v.index)
        while stack:
            curr = stack.pop()
            comp.append(curr)
            for e in curr.link_edges:
                ov = e.other_vert(curr)
                if ov.index not in visited:
                    visited.add(ov.index)
                    stack.append(ov)
        islands.append(comp)
    return islands


def clean_tower_winch_and_drawworks(prefix=""):
    """
    Limpia el saliente +X de la base de la torre (para Pad 2: prefix="", para Pad 1: prefix="pad1_"):
      1. Tower_Drawworks_House: elimina los cajones salientes con max(X) > -5.5 (Islands 4..11),
         dejando el edificio principal limpio en X ∈ [-28.0, -6.0] detrás de la torre.
      2. Tower_Winch_Drum: traslada el tambor y polea desde +X hacia el interior del edificio
         del drawworks (dx = -21.8 m -> X ∈ [-15.0, -11.0], 100% dentro de [-28.0, -6.5]).
      3. Tower_Hoist_Belt: elimina los tramos bajos salientes (max(X) > 7.9 o max(Z) < 12.0) que
         bajaban al antiguo tambor en +X, preservando 100% intacto el tramo vertical (Z=15..143)
         y SIN TOCAR NUNCA Tower_Hoist_Belt_Drop ni ningún Chopstick.
    """
    report = {}

    # 1. Drawworks House
    dw = bpy.data.objects.get(f"{prefix}Tower_Drawworks_House")
    if dw and dw.type == 'MESH':
        bm = bmesh.new()
        bm.from_mesh(dw.data)
        islands = _get_connected_islands(bm)
        to_del = []
        for comp in islands:
            xmax = max(v.co.x for v in comp)
            if xmax > -5.5:
                to_del.extend(comp)
        if to_del:
            bmesh.ops.delete(bm, geom=to_del, context='VERTS')
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            bm.to_mesh(dw.data)
            dw.data.update()
        xs = [v.co.x for v in bm.verts]
        report[dw.name] = (round(min(xs), 2), round(max(xs), 2), len(bm.verts)) if xs else None
        bm.free()

    # 2. Winch Drum
    wd = bpy.data.objects.get(f"{prefix}Tower_Winch_Drum")
    if wd and wd.type == 'MESH':
        bm = bmesh.new()
        bm.from_mesh(wd.data)
        xs = [v.co.x for v in bm.verts]
        if xs and max(xs) > 0.0:
            # Trasladar todo el conjunto del tambor dentro del edificio del drawworks (X ∈ [-28.0, -6.5])
            shift_x = -21.80
            for v in bm.verts:
                v.co.x += shift_x
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            bm.to_mesh(wd.data)
            wd.data.update()
        xs = [v.co.x for v in bm.verts]
        report[wd.name] = (round(min(xs), 2), round(max(xs), 2), len(bm.verts)) if xs else None
        bm.free()

    # 3. Hoist Belt (solo eliminar los bucles bajos del tambor en +X; NO tocar tramo vertical ni Belt_Drop)
    hb = bpy.data.objects.get(f"{prefix}Tower_Hoist_Belt")
    if hb and hb.type == 'MESH':
        bm = bmesh.new()
        bm.from_mesh(hb.data)
        islands = _get_connected_islands(bm)
        to_del = []
        for comp in islands:
            xmax = max(v.co.x for v in comp)
            zmax = max(v.co.z for v in comp)
            # Islands 0, 1 (Z <= 11.6, X hasta 10.48) y el codo bajo Island 2 (Z <= 15.3)
            if zmax < 15.5 or xmax > 8.2:
                to_del.extend(comp)
        if to_del:
            bmesh.ops.delete(bm, geom=to_del, context='VERTS')
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            bm.to_mesh(hb.data)
            hb.data.update()
        xs = [v.co.x for v in bm.verts]
        zs = [v.co.z for v in bm.verts]
        report[hb.name] = (round(min(xs), 2), round(max(xs), 2), round(min(zs), 2), round(max(zs), 2)) if xs else None
        bm.free()

    return report


# =============================================================================
# 9. RECORTE LIMPIO DEL TERRENO EN pad2_complex_assembly.blend SOBRE LA TRINCHERA
# =============================================================================
def cut_trench_hole_in_ground(olm_world_x=31.50, olm_world_y=0.0):
    """
    Abre un recorte booleano limpio en LS_Apron_Concrete y LS_Ground_Marsh únicamente
    en el rectángulo exacto del foso de la trinchera de Pad 2 (X_world ∈ [25.0, 38.0], Y ∈ [-31.0, +31.0])
    para que el terreno del Launch Site no atraviese la trinchera ni las rampas.
    """
    cutter_bm = bmesh.new()
    add_box(
        cutter_bm,
        olm_world_x - 7.40, olm_world_x + 7.40,
        olm_world_y - 31.80, olm_world_y + 31.80,
        -6.0, 2.0,
        mat_idx=0,
    )
    bmesh.ops.recalc_face_normals(cutter_bm, faces=cutter_bm.faces)
    cutter_mesh = bpy.data.meshes.new("_Temp_Trench_Cutter")
    cutter_bm.to_mesh(cutter_mesh)
    cutter_bm.free()
    cutter_obj = bpy.data.objects.new("_Temp_Trench_Cutter", cutter_mesh)
    bpy.context.scene.collection.objects.link(cutter_obj)

    results = []
    for gname in ("LS_Apron_Concrete", "LS_Ground_Marsh"):
        gobj = bpy.data.objects.get(gname)
        if not gobj or gobj.type != 'MESH':
            continue
        mod = gobj.modifiers.new(name="Cut_Pad2_Trench", type='BOOLEAN')
        mod.operation = 'DIFFERENCE'
        mod.solver = 'EXACT'
        mod.object = cutter_obj
        # Aplicar modificador de forma segura
        depsgraph = bpy.context.evaluated_depsgraph_get()
        eval_obj = gobj.evaluated_get(depsgraph)
        new_mesh = bpy.data.meshes.new_from_object(eval_obj)
        old_mesh = gobj.data
        gobj.modifiers.remove(mod)
        gobj.data = new_mesh
        if old_mesh.users == 0:
            bpy.data.meshes.remove(old_mesh)
        results.append((gname, len(gobj.data.vertices), len(gobj.data.polygons)))

    bpy.data.objects.remove(cutter_obj, do_unlink=True)
    bpy.data.meshes.remove(cutter_mesh)
    return results


if __name__ == "__main__":
    print("Cargado rebuild_pad2_olm_trench.py correctamente.")
