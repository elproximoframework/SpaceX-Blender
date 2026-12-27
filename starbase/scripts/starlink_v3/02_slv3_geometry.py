# -*- coding: utf-8 -*-
"""
02_slv3_geometry.py
===================
Construcción geométrica Hero 1:1 en bmesh del satélite Starlink V3 para Blender 5.1.2.

Convención de coordenadas (1 BU = 1,000 m, Z-up, Edit/Rest Pose = DESPLEGADO):
  - ±X ([-3.300, +3.300]): eje largo del bus y extremos ISL (3+3 láseres)
  - ±Y ([-1.400, +1.400]): dirección eyección PEZ (+Y) y despliegue simétrico alas solares
      * Wing_L (+Y): yugo +1.400..+2.800, 16 paneles +2.800..+21.800 (19.000 m)
      * Wing_R (-Y): yugo -1.400..-2.800, 16 paneles -2.800..-21.800 (19.000 m)
      * Envergadura total desplegada: 43.600 m (91.20 m² de manta solar)
  - -Z: cara nadir con 3× bahías Phased Array (6 sub-placas) y platos Backhaul
  - +Z: cara dorsal donde abaten y se pliegan las alas solares en configuración PEZ
"""
from __future__ import annotations

import math
import bpy
import bmesh
from mathutils import Vector, Matrix

# ---------------------------------------------------------------------------
# Constantes dimensionales Línea Base A (1:1 metros)
# ---------------------------------------------------------------------------
BUS_L = 6.600          # X: [-3.300, +3.300]
BUS_W = 2.800          # Y: [-1.400, +1.400]
BUS_Z_BOT = -0.0525    # Cara inferior estructural del bus
BUS_Z_TOP = +0.0325    # Cara superior estructural del bus (altura núcleo = 0.0850 m)
HINGE_Z = +0.0460      # Plano de bisagras de alas solares (13.5 mm sobre cubierta dorsal: manta plegada visible sin solape)

YOKE_LEN = 1.400       # Y: ±1.400 -> ±2.800
WING_LEN = 19.000      # Longitud oficial manta solar por ala
WING_CHORD = 2.400     # Cuerda nominal de manta solar (4 tiras × 0.60 m)
NUM_PANELS = 16        # 4 macro-grupos × 4 sub-pliegues
PANEL_LEN = WING_LEN / NUM_PANELS  # 1.1875 m exactos
PANEL_THICK = 0.0042   # 4.2 mm visual limpio sobre cubierta dorsal en plegado y desplegado

BACKHAUL_D = 1.000     # Diámetro reflector parabólico cuatribanda
BACKHAUL_Z = -0.0150   # Plano constante de despliegue backhaul

# Pivotes exactos Backhaul_Arm_01..04 (head) y centros de plato desplegado (0°)
BACKHAUL_SPECS = [
    # (idx, sx, sy, pivot_xyz, deployed_dish_center_xyz, stowed_deg)
    (1, +1, +1, (+2.270, +1.262, BACKHAUL_Z), (+2.850, +1.320, BACKHAUL_Z), -55.0),
    (2, -1, +1, (-2.270, +1.262, BACKHAUL_Z), (-2.850, +1.320, BACKHAUL_Z), +55.0),
    (3, -1, -1, (-2.270, -1.262, BACKHAUL_Z), (-2.850, -1.320, BACKHAUL_Z), -55.0),
    (4, +1, -1, (+2.270, -1.262, BACKHAUL_Z), (+2.850, -1.320, BACKHAUL_Z), +55.0),
]

ISL_Y_OFFSETS = (-0.850, 0.000, +0.850)
ISL_SPECS = [
    # (idx, x_pos, y_pos, dir_x) — montados a ras del borde corto (±3.19 m) para caber en 6.66 m plegado
    (1, +3.190, -0.850, +1),
    (2, +3.190,  0.000, +1),
    (3, +3.190, +0.850, +1),
    (4, -3.190, -0.850, -1),
    (5, -3.190,  0.000, -1),
    (6, -3.190, +0.850, -1),
]

PEZ_LATCH_SPECS = [
    (1, +3.300, +1.050, +1),
    (2, -3.300, +1.050, -1),
    (3, -3.300, -1.050, -1),
    (4, +3.300, -1.050, +1),
]

# Propulsores Hall de Argón montados en el extremo posterior (-X), disparando hacia -X
# (100% despejados de ambas alas solares, fiel a la foto orbital real de Flight 13!)
THRUSTER_SPECS = [
    (1, -3.220, -0.440, -0.015),
    (2, -3.220, +0.440, -0.015),
]


# ---------------------------------------------------------------------------
# Utilidades bmesh, UV (100 % cobertura) y materiales
# ---------------------------------------------------------------------------
def apply_box_uv(bm: bmesh.types.BMesh, scale: float = 1.0) -> None:
    """Proyección UV cúbica determinista (garantiza 100 % cobertura UV en toda malla)."""
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                u, v = co.x * scale, co.y * scale
            elif ax >= ay and ax >= az:
                u, v = co.y * scale, co.z * scale
            else:
                u, v = co.x * scale, co.z * scale
            loop[uv_layer].uv = (u, v)


def apply_smooth_shading(mesh: bpy.types.Mesh, smooth: bool = True) -> None:
    if len(mesh.polygons) > 0:
        mesh.polygons.foreach_set("use_smooth", [smooth] * len(mesh.polygons))
    mesh.update()


def create_mesh_obj(
    name: str,
    bm: bmesh.types.BMesh,
    materials: list[bpy.types.Material],
    coll: bpy.types.Collection,
    location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    smooth: bool = False,
    auto_uv: bool = True,
    uv_scale: float = 1.0,
) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if auto_uv:
        apply_box_uv(bm, scale=uv_scale)
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()
    for mat in materials:
        me.materials.append(mat)
    apply_smooth_shading(me, smooth=smooth)
    obj = bpy.data.objects.new(name, me)
    obj.location = location
    coll.objects.link(obj)
    return obj


def add_box(bm: bmesh.types.BMesh, center, size, mat_idx: int = 0, bevel_w: float = 0.0):
    M = Matrix.Translation(center) @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=M)
    verts = ret["verts"]
    faces = list({f for v in verts for f in v.link_faces})
    for f in faces:
        f.material_index = mat_idx
    if bevel_w > 0.0:
        edges = list({e for f in faces for e in f.edges})
        bev = bmesh.ops.bevel(
            bm, geom=edges, offset=bevel_w, segments=2,
            affect='EDGES', clamp_overlap=True
        )
        for f in bev.get("faces", []):
            f.material_index = mat_idx
        verts = [v for v in bev.get("verts", []) if v.is_valid]
    return verts


def add_cyl(
    bm: bmesh.types.BMesh,
    p0: Vector,
    p1: Vector,
    r1: float,
    r2: float | None = None,
    segs: int = 24,
    mat_idx: int = 0,
    cap_ends: bool = True,
):
    if r2 is None:
        r2 = r1
    p0 = Vector(p0)
    p1 = Vector(p1)
    vec = p1 - p0
    length = vec.length
    if length < 1e-6:
        return []
    mid = (p0 + p1) * 0.5
    rot = Vector((0, 0, 1)).rotation_difference(vec.normalized()).to_matrix().to_4x4()
    M = Matrix.Translation(mid) @ rot
    ret = bmesh.ops.create_cone(
        bm, cap_ends=cap_ends, cap_tris=False, segments=segs,
        radius1=r1, radius2=r2, depth=length, matrix=M
    )
    verts = ret["verts"]
    for f in {f for v in verts for f in v.link_faces}:
        f.material_index = mat_idx
    return verts


# ---------------------------------------------------------------------------
# 1. Chasis Principal (Bus_Main), 3× Phased Arrays, Radiadores, MLI, RWs
# ---------------------------------------------------------------------------
def build_bus_main_assembly(mats: dict, coll: bpy.types.Collection) -> dict[str, bpy.types.Object]:
    """Construye el chasis plano Hero 6.60 × 2.80 m con todos sus detalles estructurales."""
    objs: dict[str, bpy.types.Object] = {}

    # 1A. Núcleo estructural CFRP + nervaduras + rebajes reales de esquina para los 4 platos Backhaul
    # Materiales: 0=cfrp, 1=anodized, 2=mli, 3=radiator, 4=pez_steel
    bm = bmesh.new()
    # Cuerpo central macizo entre rebajes (-2.12..+2.12 en X, ancho completo 2.80 en Y)
    add_box(bm, (0.0, 0.0, -0.0100), (4.240, 2.800, 0.0850), mat_idx=0, bevel_w=0.008)
    # Quilla longitudinal central entre rebajes de esquina (-3.30..+3.30 en X, ancho 0.60 en Y -> libre de platos |Y|>=0.32)
    add_box(bm, (0.0, 0.0, -0.0100), (6.600, 0.580, 0.0850), mat_idx=0, bevel_w=0.006)
    # Cabeceros de extremo corto en ±X (-3.30..-3.18 y +3.18..+3.30) para anclar los 6 terminales ISL
    for sx in (-3.235, +3.235):
        add_box(bm, (sx, 0.0, -0.0100), (0.130, 2.400, 0.0850), mat_idx=0, bevel_w=0.006)
    # Cubierta dorsal superior delgada (Z = +0.024..+0.0325) que cierra el perfil flat-pack sin chocar con platos (Z=-0.015)
    add_box(bm, (0.0, 0.0, +0.0282), (6.580, 2.760, 0.0085), mat_idx=0, bevel_w=0.002)

    # Marcos perimetrales y vigas longitudinales/transversales anodizadas (visibles en CAD ortho/iso)
    for sy in (-1.385, 0.0, +1.385):
        add_box(bm, (0.0, sy, +0.0320), (6.580 if sy == 0 else 4.260, 0.045, 0.010), mat_idx=1)
    for sx in (-3.285, -2.100, -1.050, 0.0, +1.050, +2.100, +3.285):
        span_y = 2.400 if abs(sx) > 3.0 else 2.780
        add_box(bm, (sx, 0.0, +0.0318), (0.048, span_y, 0.010), mat_idx=1)

    # Bahías térmicas MLI Kapton oro empotradas en la cubierta dorsal (detalle espacial real)
    for sx in (-1.56, +1.56):
        for sy in (-0.68, +0.68):
            add_box(bm, (sx, sy, +0.0332), (0.86, 0.54, 0.005), mat_idx=2)

    # Placas radiadoras térmicas blancas dorsales (alrededor de las bahías de aviónica)
    for sx in (-2.64, -0.52, +0.52, +2.64):
        for sy in (-0.42, +0.42):
            add_box(bm, (sx, sy, +0.0338), (0.82, 0.44, 0.006), mat_idx=3)

    # 2× Rastreadores estelares (Star Trackers) con parasoles en ángulo (cara dorsal +Z)
    for sx in (-0.38, +0.38):
        p_base = Vector((sx, -1.16, +0.032))
        p_tip = Vector((sx + (0.05 if sx > 0 else -0.05), -1.24, +0.105))
        add_cyl(bm, p_base, p_tip, 0.032, 0.048, segs=16, mat_idx=1)
        add_cyl(bm, p_base, p_base + Vector((0, 0, 0.020)), 0.042, 0.042, segs=16, mat_idx=4)

    # 4× Ruedas de reacción internas (asomando sutilmente en el compartimento central con tapas)
    for sx in (-0.36, +0.36):
        for sy in (-0.36, +0.36):
            add_cyl(bm, Vector((sx, sy, -0.030)), Vector((sx, sy, +0.035)), 0.145, 0.145, segs=24, mat_idx=1)
            add_cyl(bm, Vector((sx, sy, +0.034)), Vector((sx, sy, +0.038)), 0.042, 0.042, segs=16, mat_idx=4)

    # Placas de interfaz PEZ ("C D A B") en acero inoxidable a lo largo de los cantos ±Y
    for sx in (-2.05, -0.75, +0.75, +2.05):
        add_box(bm, (sx, +1.404, -0.010), (0.28, 0.010, 0.056), mat_idx=4)
        add_box(bm, (sx, -1.404, -0.010), (0.28, 0.010, 0.056), mat_idx=4)

    objs["bus"] = create_mesh_obj(
        "SLV3_Bus_Chassis",
        bm,
        [mats["cfrp"], mats["anodized"], mats["mli"], mats["radiator"], mats["pez_steel"]],
        coll,
        smooth=False,
    )

    # 1B. Pod lateral desplegable de aviónica/radiador en -Y (confirmado en cad_ortho_0780 e iso_0000)
    # Bisagra en Y = -1.400, Z = +0.028 para poder abatir sobre +Z cuando está plegado en PEZ
    bm_pod = bmesh.new()
    add_box(bm_pod, (+1.18, -1.66, -0.002), (1.06, 0.50, 0.046), mat_idx=0, bevel_w=0.005)
    add_box(bm_pod, (+1.18, -1.66, +0.0225), (1.00, 0.44, 0.006), mat_idx=1)
    add_box(bm_pod, (+1.18, -1.66, -0.0265), (1.00, 0.44, 0.006), mat_idx=1)
    for hx in (+0.82, +1.54):
        add_cyl(bm_pod, Vector((hx - 0.04, -1.400, +0.028)), Vector((hx + 0.04, -1.400, +0.028)), 0.016, 0.016, segs=12, mat_idx=2)
    objs["side_pod"] = create_mesh_obj(
        "SLV3_Side_Radiator_Pod",
        bm_pod,
        [mats["cfrp"], mats["radiator"], mats["anodized"]],
        coll,
        smooth=False,
    )

    # 1C. 3× Bahías Phased Array Nadir (-Z), divididas en 6 sub-placas blancas satinadas
    # Referencia directa: webp_starlink_v3_scrub_callout_phased_arrays_0560.jpg y cad_iso_0000.jpg
    bm_pa = bmesh.new()
    bay_centers_x = (-2.04, 0.00, +2.04)
    bay_len_x = 1.84
    sub_plate_w_y = 1.18
    for idx_bay, bx in enumerate(bay_centers_x):
        # Las 3 bahías cubren la cara nadir en Z = -0.056..-0.074 (debajo del plano de los platos backhaul)
        plate_w = sub_plate_w_y
        plate_y_off = 0.65
        add_box(bm_pa, (bx, 0.0, -0.0565), (bay_len_x + 0.06, 2.66, 0.012), mat_idx=1)
        for sy in (-1, +1):
            add_box(
                bm_pa,
                (bx, sy * plate_y_off, -0.0665),
                (bay_len_x - 0.04, plate_w, 0.016),
                mat_idx=0,
                bevel_w=0.004,
            )
        # Nervio longitudinal central oscuro entre ambas sub-placas
        add_box(bm_pa, (bx, 0.0, -0.0660), (bay_len_x, 0.055, 0.018), mat_idx=1)

    # Dos canales transversales oscuros de separación entre las 3 bahías + marco lateral metálico
    for gx in (-1.02, +1.02):
        add_box(bm_pa, (gx, 0.0, -0.0620), (0.12, 2.66, 0.022), mat_idx=1)

    objs["phased_arrays"] = create_mesh_obj(
        "SLV3_PhasedArrays_3x",
        bm_pa,
        [mats["phased"], mats["cfrp"]],
        coll,
        smooth=False,
    )

    return objs


# ---------------------------------------------------------------------------
# 2. Alas Solares (SADA, Yugo en V, 16 Paneles articulados/ala, Barra Punta, Boom)
# ---------------------------------------------------------------------------
def build_solar_wing_assembly(
    side: str,
    mats: dict,
    coll: bpy.types.Collection,
) -> dict[str, object]:
    """
    Construye un ala solar completa (side = 'L' para +Y, 'R' para -Y):
      - Tambor rotatorio SADA en Y = ±1.400
      - Yugo en V de doble puntal (Y = ±1.400 -> ±2.800) + barra separadora raíz blanca
      - 16 paneles solares articulados (1.1875 × 2.400 m c/u -> 19.000 m total)
        con UVs continuas a lo largo de la manta de 19 m para la doble retícula 32×4
      - Barra tensora rígida blanca en la punta de Solar_Panel_16
      - Mástil telescópico/tijera dorsal (Scissor_Boom)
    """
    sgn = +1.0 if side == "L" else -1.0
    result: dict[str, object] = {"panels": []}

    # 2A. SADA Drive Assembly (enrasado en Y = sgn * 1.400, Z = HINGE_Z -> máx |Y| <= 1.445 m en plegado)
    bm_sada = bmesh.new()
    add_cyl(
        bm_sada,
        Vector((0.0, sgn * 1.28, HINGE_Z)),
        Vector((0.0, sgn * 1.41, HINGE_Z)),
        0.072, 0.068, segs=24, mat_idx=0
    )
    add_cyl(
        bm_sada,
        Vector((0.0, sgn * 1.40, HINGE_Z)),
        Vector((0.0, sgn * 1.445, HINGE_Z)),
        0.052, 0.052, segs=24, mat_idx=1
    )
    # Brida de anclaje al bus
    add_box(bm_sada, (0.0, sgn * 1.34, HINGE_Z), (0.34, 0.07, 0.052), mat_idx=0, bevel_w=0.005)
    result["sada"] = create_mesh_obj(
        f"SLV3_Wing_SADA_{side}", bm_sada, [mats["anodized"], mats["pez_steel"]], coll, smooth=True
    )

    # 2B. Yugo en V de doble puntal (Twin-Strut V-Yoke) + barra separadora raíz blanca
    bm_yoke = bmesh.new()
    y0 = sgn * 1.400
    y1 = sgn * (1.400 + YOKE_LEN)  # ±2.800
    for sx in (-1.0, +1.0):
        # Puntal principal V (X = ±0.85 en raíz -> X = ±0.45 en Y = ±2.800, tal como especifica el Informe)
        p_root = Vector((sx * 0.85, y0, HINGE_Z))
        p_tip = Vector((sx * 0.45, y1, HINGE_Z))
        add_cyl(bm_yoke, p_root, p_tip, 0.022, 0.018, segs=14, mat_idx=0)
        # Tirante secundario al eje SADA central
        add_cyl(bm_yoke, Vector((0.0, y0 + sgn * 0.12, HINGE_Z)), Vector((sx * 0.65, y0 + sgn * 0.72, HINGE_Z)), 0.014, 0.014, segs=12, mat_idx=0)
        # Articulaciones de raíz
        add_cyl(bm_yoke, Vector((sx * 0.85 - 0.04, y0, HINGE_Z)), Vector((sx * 0.85 + 0.04, y0, HINGE_Z)), 0.032, 0.032, segs=14, mat_idx=1)

    # Barra transversal raíz blanca (Root Spreader Bar) en Y = ±2.800
    add_box(bm_yoke, (0.0, y1 - sgn * 0.045, HINGE_Z), (WING_CHORD + 0.06, 0.090, 0.028), mat_idx=2, bevel_w=0.004)
    # 4 bisagras metálicas en la barra raíz hacia Solar_Panel_01
    for hx in (-1.05, -0.35, +0.35, +1.05):
        add_cyl(
            bm_yoke,
            Vector((hx - 0.045, y1, HINGE_Z)),
            Vector((hx + 0.045, y1, HINGE_Z)),
            0.014, 0.014, segs=12, mat_idx=1
        )
    result["yoke"] = create_mesh_obj(
        f"SLV3_Solar_Yoke_{side}",
        bm_yoke,
        [mats["anodized"], mats["pez_steel"], mats["radiator"]],
        coll,
        smooth=True,
    )

    # 2C. 16 Sub-paneles solares articulados (Solar_Panel_01..16_L/R)
    # Cada panel se crea en coordenadas globales de Rest Pose (desplegado),
    # extendiéndose de y_start a y_end (longitud 1.1875 m) con UVs continuas [0..1] en los 19 m!
    for k in range(1, NUM_PANELS + 1):
        y_start = sgn * (2.800 + (k - 1) * PANEL_LEN)
        y_end = sgn * (2.800 + k * PANEL_LEN)
        y_mid = 0.5 * (y_start + y_end)

        bm_p = bmesh.new()
        # Placa fotovoltaica principal: espesor escalonado sutil (k=1 ligeramente más grueso en Z
        # para evitar cualquier z-fighting entre los 16 pliegues cuando deploy_wings=0 en Cycles!)
        p_thick = PANEL_THICK + (0.0020 if k == 1 else (0.00012 * (NUM_PANELS - k)))
        M_p = Matrix.Translation((0.0, y_mid, HINGE_Z)) @ Matrix.Diagonal((WING_CHORD, PANEL_LEN - 0.004, p_thick, 1.0))
        ret = bmesh.ops.create_cube(bm_p, size=1.0, matrix=M_p)
        verts = ret["verts"]
        faces = list({f for v in verts for f in v.link_faces})
        bmesh.ops.recalc_face_normals(bm_p, faces=faces)

        uv_layer = bm_p.loops.layers.uv.verify()
        u0 = (k - 1) / float(NUM_PANELS)
        u1 = k / float(NUM_PANELS)

        for f in faces:
            # Cara superior (+Z) y cara inferior (-Z) muestran células fotovoltaicas; cantos en CFRP oscuro
            if abs(f.normal.z) > 0.5:
                f.material_index = 0
                for loop in f.loops:
                    co = loop.vert.co
                    # Mapear Y a lo largo de la longitud de la manta (u in [u0..u1]) y X a lo ancho (v in [0..1])
                    t_y = abs(co.y - y_start) / PANEL_LEN
                    u = u0 + t_y * (u1 - u0)
                    v = (co.x + WING_CHORD * 0.5) / WING_CHORD
                    loop[uv_layer].uv = (u, v)
            else:
                f.material_index = 1
                for loop in f.loops:
                    co = loop.vert.co
                    loop[uv_layer].uv = (co.x * 0.5, co.y * 0.5)

        # Micro-bisagras en el borde exterior (excepto en el último panel que lleva la barra blanca rígida de punta)
        if k < NUM_PANELS:
            for hx in (-1.08, 0.0, +1.08):
                h_verts = add_cyl(
                    bm_p,
                    Vector((hx - 0.032, y_end, HINGE_Z)),
                    Vector((hx + 0.032, y_end, HINGE_Z)),
                    0.0055, 0.0055, segs=10, mat_idx=1
                )
                for f in {f for v in h_verts for f in v.link_faces}:
                    for loop in f.loops:
                        loop[uv_layer].uv = (loop.vert.co.x, loop.vert.co.z)
        else:
            # Barra tensora rígida blanco-plata en la punta (Y = ±21.800 m, confirmada en foto real Vuelo 13)
            tip_verts = add_box(
                bm_p,
                (0.0, y_end - sgn * 0.055, HINGE_Z),
                (WING_CHORD + 0.06, 0.110, 0.026),
                mat_idx=2,
                bevel_w=0.004,
            )
            for f in {f for v in tip_verts for f in v.link_faces}:
                for loop in f.loops:
                    loop[uv_layer].uv = (loop.vert.co.x * 0.4, loop.vert.co.y * 0.4)

        me = bpy.data.meshes.new(f"SLV3_Solar_Panel_{k:02d}_{side}_Mesh")
        bm_p.to_mesh(me)
        bm_p.free()
        me.materials.append(mats["solar"])
        me.materials.append(mats["cfrp"])
        me.materials.append(mats["radiator"])
        apply_smooth_shading(me, smooth=False)

        p_obj = bpy.data.objects.new(f"SLV3_Solar_Panel_{k:02d}_{side}", me)
        coll.objects.link(p_obj)
        result["panels"].append(p_obj)

    # 2D. Mástil / Boom telescópico dorsal (Scissor_Boom_L/R)
    # Se construye desde (0, ±2.800, 0.025) hasta (0, ±21.800, 0.025)
    bm_boom = bmesh.new()
    y_b0 = sgn * 2.800
    y_b1 = sgn * 21.800
    # Dos rieles paralelos de fibra de carbono en el dorso de la manta
    for bx in (-0.36, +0.36):
        add_cyl(bm_boom, Vector((bx, y_b0, 0.0215)), Vector((bx, y_b1, 0.0215)), 0.0085, 0.0065, segs=10, mat_idx=0)
    # Travesaños cada 1.1875 m
    for k in range(0, NUM_PANELS + 1):
        yk = sgn * (2.800 + k * PANEL_LEN)
        add_cyl(bm_boom, Vector((-0.36, yk, 0.0215)), Vector((+0.36, yk, 0.0215)), 0.006, 0.006, segs=8, mat_idx=1)

    result["boom"] = create_mesh_obj(
        f"SLV3_Scissor_Boom_{side}",
        bm_boom,
        [mats["cfrp"], mats["anodized"]],
        coll,
        smooth=True,
    )
    return result


# ---------------------------------------------------------------------------
# 3. 4× Platos Parabólicos Backhaul Cuatribanda sobre Brazos Articulados
# ---------------------------------------------------------------------------
def build_backhaul_dishes(mats: dict, coll: bpy.types.Collection) -> list[bpy.types.Object]:
    """Construye los 4 ensamblajes Backhaul_Arm_01..04 + reflector parabólico D=1.00 m + subreflector."""
    objs: list[bpy.types.Object] = []
    radius = BACKHAUL_D * 0.50  # 0.500 m
    dish_depth = 0.095          # Concavidad parabólica elegante (orientada hacia nadir -Z)

    for idx, sx, sy, piv, dish_c, _stowed_deg in BACKHAUL_SPECS:
        bm = bmesh.new()
        p_piv = Vector(piv)
        p_dish = Vector(dish_c)

        # Bisagra en el bus
        add_cyl(bm, p_piv + Vector((0, 0, -0.024)), p_piv + Vector((0, 0, +0.024)), 0.042, 0.042, segs=16, mat_idx=1)

        # Brazo articulado plano en L (conecta p_piv -> p_dish en Z = -0.0150)
        arm_vec = p_dish - p_piv
        arm_len = arm_vec.length
        arm_mid = (p_piv + p_dish) * 0.5 + Vector((0, 0, +0.022))
        ang_z = math.atan2(arm_vec.y, arm_vec.x)
        M_arm = Matrix.Translation(arm_mid) @ Matrix.Rotation(ang_z, 4, 'Z') @ Matrix.Diagonal((arm_len, 0.068, 0.024, 1.0))
        ret = bmesh.ops.create_cube(bm, size=1.0, matrix=M_arm)
        for f in {f for v in ret["verts"] for f in v.link_faces}:
            f.material_index = 1

        # Reflector parabólico cóncavo orientado hacia -Z (nadir), con espesor de pared real
        n_ang = 36
        n_rad = 10
        thick = 0.014
        top_rings = []
        bot_rings = []
        for ir in range(n_rad + 1):
            t = ir / float(n_rad)
            r = max(0.008, t * radius)
            # Parábola: centro en z_apex (arriba), borde cae hacia -Z (nadir)
            z_front = p_dish.z + 0.020 - dish_depth * (t ** 2)
            z_back = z_front + thick
            ring_f = []
            ring_b = []
            for ia in range(n_ang):
                th = 2.0 * math.pi * ia / n_ang
                vx = p_dish.x + r * math.cos(th)
                vy = p_dish.y + r * math.sin(th)
                ring_f.append(bm.verts.new((vx, vy, z_front)))
                ring_b.append(bm.verts.new((vx, vy, z_back)))
            top_rings.append(ring_f)
            bot_rings.append(ring_b)

        for ir in range(n_rad):
            for ia in range(n_ang):
                ia_next = (ia + 1) % n_ang
                # Cara reflectora inferior (hacia -Z)
                f1 = bm.faces.new((top_rings[ir][ia], top_rings[ir + 1][ia], top_rings[ir + 1][ia_next], top_rings[ir][ia_next]))
                f1.material_index = 0
                # Cara trasera superior (+Z)
                f2 = bm.faces.new((bot_rings[ir][ia], bot_rings[ir][ia_next], bot_rings[ir + 1][ia_next], bot_rings[ir + 1][ia]))
                f2.material_index = 1
        # Borde perimetral del plato
        for ia in range(n_ang):
            ia_next = (ia + 1) % n_ang
            fr = bm.faces.new((top_rings[-1][ia], bot_rings[-1][ia], bot_rings[-1][ia_next], top_rings[-1][ia_next]))
            fr.material_index = 0
        # Tapas centrales
        fc1 = bm.faces.new(top_rings[0][::-1]); fc1.material_index = 0
        fc2 = bm.faces.new(bot_rings[0]); fc2.material_index = 1

        # Subreflector circular de bajo perfil + trípode de 3 puntales oscuros (como en web_sr_07_00_46_05)
        z_sub = p_dish.z - dish_depth - 0.010
        add_cyl(bm, Vector((p_dish.x, p_dish.y, z_sub)), Vector((p_dish.x, p_dish.y, z_sub + 0.022)), 0.095, 0.082, segs=20, mat_idx=1)
        # Bocina central (feed horn)
        add_cyl(bm, Vector((p_dish.x, p_dish.y, p_dish.z + 0.020)), Vector((p_dish.x, p_dish.y, p_dish.z - 0.032)), 0.040, 0.028, segs=16, mat_idx=1)
        for k_leg in range(3):
            th = math.radians(30.0 + 120.0 * k_leg)
            p_rim = Vector((p_dish.x + 0.42 * math.cos(th), p_dish.y + 0.42 * math.sin(th), p_dish.z + 0.020 - dish_depth * (0.84 ** 2)))
            p_hub = Vector((p_dish.x + 0.085 * math.cos(th), p_dish.y + 0.085 * math.sin(th), z_sub + 0.012))
            add_cyl(bm, p_rim, p_hub, 0.008, 0.007, segs=8, mat_idx=1)

        # Carcasa de montaje trasera sobre el dorso del plato
        add_cyl(bm, p_dish + Vector((0, 0, +0.028)), p_dish + Vector((0, 0, +0.056)), 0.12, 0.09, segs=18, mat_idx=1)

        obj = create_mesh_obj(
            f"SLV3_Backhaul_Dish_{idx:02d}",
            bm,
            [mats["dish"], mats["anodized"]],
            coll,
            smooth=True,
        )
        objs.append(obj)
    return objs


# ---------------------------------------------------------------------------
# 4. 6× Terminales Láser Ópticos ISL (3+3 en ±X, 2-DOF Azimut/Elevación)
# ---------------------------------------------------------------------------
def build_isl_terminals(mats: dict, coll: bpy.types.Collection) -> list[dict[str, bpy.types.Object]]:
    """Construye las 6 torretas ópticas ISL (yugo Azimut + barril Elevación + haz opcional)."""
    out: list[dict[str, bpy.types.Object]] = []
    for idx, x_pos, y_pos, dir_x in ISL_SPECS:
        # 4A. Yugo Azimut (ISL_Az_0i) en (x_pos, y_pos, +0.020)
        bm_az = bmesh.new()
        base = Vector((x_pos, y_pos, +0.020))
        add_cyl(bm_az, base - Vector((0, 0, 0.022)), base + Vector((0, 0, 0.018)), 0.068, 0.062, segs=20, mat_idx=0)
        # Brazos laterales de la horquilla gimbal
        for sy in (-0.058, +0.058):
            add_box(bm_az, (x_pos, y_pos + sy, +0.042), (0.042, 0.016, 0.058), mat_idx=0, bevel_w=0.003)
        az_obj = create_mesh_obj(f"SLV3_ISL_Az_{idx:02d}", bm_az, [mats["anodized"]], coll, smooth=True)

        # 4B. Barril óptico de Elevación (ISL_El_0i) en (x_pos, y_pos, +0.055) apuntando hacia dir_x
        bm_el = bmesh.new()
        piv = Vector((x_pos, y_pos, +0.055))
        p_rear = piv + Vector((-dir_x * 0.052, 0.0, 0.0))
        p_front = piv + Vector((+dir_x * 0.095, 0.0, 0.0))
        p_hood = piv + Vector((+dir_x * 0.125, 0.0, 0.0))
        # Cuerpo cilíndrico + parasol
        add_cyl(bm_el, p_rear, p_front, 0.042, 0.048, segs=24, mat_idx=0)
        add_cyl(bm_el, p_front, p_hood, 0.048, 0.052, segs=24, mat_idx=0, cap_ends=False)
        # Anillo biselado frontal en acero + lente óptica azul AR
        add_cyl(bm_el, p_front - Vector((dir_x * 0.004, 0, 0)), p_front + Vector((dir_x * 0.008, 0, 0)), 0.040, 0.040, segs=24, mat_idx=1)
        el_obj = create_mesh_obj(
            f"SLV3_ISL_El_{idx:02d}",
            bm_el,
            [mats["anodized"], mats["lens"]],
            coll,
            smooth=True,
        )

        # 4C. Haz láser óptico fino (cilindro delgado 5.5 m controlado por isl_active)
        bm_beam = bmesh.new()
        add_cyl(
            bm_beam,
            p_front + Vector((dir_x * 0.015, 0.0, 0.0)),
            p_front + Vector((dir_x * 5.500, 0.0, 0.0)),
            0.0065, 0.0030, segs=12, mat_idx=0, cap_ends=False
        )
        beam_obj = create_mesh_obj(f"SLV3_ISL_Beam_{idx:02d}", bm_beam, [mats["isl_beam"]], coll, smooth=True)
        beam_obj.visible_shadow = False

        out.append({"idx": idx, "az": az_obj, "el": el_obj, "beam": beam_obj})
    return out


# ---------------------------------------------------------------------------
# 5. 4× Pestillos / Patines PEZ (PEZ_Latch_01..04)
# ---------------------------------------------------------------------------
def build_pez_latches(mats: dict, coll: bpy.types.Collection) -> list[bpy.types.Object]:
    """Construye los 4 patines/orejetas laterales retráctiles de interfaz con el raíl PEZ."""
    objs: list[bpy.types.Object] = []
    for idx, x_pos, y_pos, dir_x in PEZ_LATCH_SPECS:
        bm = bmesh.new()
        # Orejeta principal en acero inoxidable (sobresale 60 mm hacia ±X en posición extendida)
        add_box(bm, (x_pos + dir_x * 0.020, y_pos, 0.0), (0.095, 0.180, 0.068), mat_idx=0, bevel_w=0.006)
        # Rodillo guía de contacto con el raíl PEZ
        add_cyl(
            bm,
            Vector((x_pos + dir_x * 0.056, y_pos - 0.055, 0.0)),
            Vector((x_pos + dir_x * 0.056, y_pos + 0.055, 0.0)),
            0.022, 0.022, segs=16, mat_idx=1,
        )
        obj = create_mesh_obj(
            f"SLV3_PEZ_Latch_{idx:02d}",
            bm,
            [mats["pez_steel"], mats["anodized"]],
            coll,
            smooth=False,
        )
        objs.append(obj)
    return objs


# ---------------------------------------------------------------------------
# 6. 2× Propulsores Eléctricos Hall de Argón + Plumas de Plasma
# ---------------------------------------------------------------------------
def build_hall_thrusters(mats: dict, coll: bpy.types.Collection) -> list[dict[str, bpy.types.Object]]:
    """Construye los 2 propulsores Hall de Argón en el canto posterior (-X), disparando hacia -X (libre de alas)."""
    out: list[dict[str, bpy.types.Object]] = []
    for idx, x_pos, y_pos, z_pos in THRUSTER_SPECS:
        bm_t = bmesh.new()
        p0 = Vector((x_pos + 0.08, y_pos, z_pos))
        p_exit = Vector((x_pos - 0.11, y_pos, z_pos))

        # Carcasa gimbal anodizada + anillos polares magnéticos (orientados a lo largo de -X)
        add_cyl(bm_t, p0, p_exit + Vector((0.02, 0, 0)), 0.095, 0.088, segs=28, mat_idx=0)
        # Canal cerámico anular blanco BN-SiO2 en la salida (-X)
        add_cyl(bm_t, p_exit + Vector((0.040, 0, 0)), p_exit, 0.072, 0.072, segs=28, mat_idx=1)
        # Polo magnético central oscuro + cátodo neutralizador lateral
        add_cyl(bm_t, p_exit + Vector((0.040, 0, 0)), p_exit - Vector((0.008, 0, 0)), 0.034, 0.030, segs=20, mat_idx=0)
        add_cyl(
            bm_t,
            Vector((x_pos - 0.02, y_pos + 0.095, z_pos + 0.025)),
            Vector((x_pos - 0.125, y_pos + 0.070, z_pos + 0.012)),
            0.012, 0.008, segs=12, mat_idx=2,
        )
        thr_obj = create_mesh_obj(
            f"SLV3_Hall_Thruster_{idx:02d}",
            bm_t,
            [mats["anodized"], mats["ceramic_bn"], mats["pez_steel"]],
            coll,
            smooth=True,
        )

        # Cono translúcido de pluma de plasma de Argón disparando hacia -X (UV.y = 0 en boquilla -> 1 en punta)
        bm_pl = bmesh.new()
        uv_layer = bm_pl.loops.layers.uv.verify()
        segs = 28
        rings = 8
        plume_len = 2.800
        ring_verts = []
        for ir in range(rings + 1):
            t = ir / float(rings)
            r = 0.060 + 0.34 * (t ** 1.2)
            x_loc = -t * plume_len
            ring = []
            for ia in range(segs):
                th = 2.0 * math.pi * ia / segs
                ring.append(bm_pl.verts.new((x_loc, r * math.cos(th), r * math.sin(th))))
            ring_verts.append(ring)
        for ir in range(rings):
            t0 = ir / float(rings)
            t1 = (ir + 1) / float(rings)
            for ia in range(segs):
                ia_n = (ia + 1) % segs
                f = bm_pl.faces.new((ring_verts[ir][ia], ring_verts[ir + 1][ia], ring_verts[ir + 1][ia_n], ring_verts[ir][ia_n]))
                f.material_index = 0
                for lp, uv_val in zip(f.loops, ((ia / segs, t0), (ia / segs, t1), ((ia + 1) / segs, t1), ((ia + 1) / segs, t0))):
                    lp[uv_layer].uv = uv_val

        # Núcleo interior más concentrado
        core_rings = []
        for ir in range(rings + 1):
            t = ir / float(rings)
            r = 0.032 + 0.11 * t
            x_loc = -t * (plume_len * 0.55)
            ring = [bm_pl.verts.new((x_loc, r * math.cos(2.0 * math.pi * ia / segs), r * math.sin(2.0 * math.pi * ia / segs))) for ia in range(segs)]
            core_rings.append(ring)
        for ir in range(rings):
            t0 = ir / float(rings)
            t1 = (ir + 1) / float(rings)
            for ia in range(segs):
                ia_n = (ia + 1) % segs
                f = bm_pl.faces.new((core_rings[ir][ia], core_rings[ir + 1][ia], core_rings[ir + 1][ia_n], core_rings[ir][ia_n]))
                f.material_index = 0
                for lp, uv_val in zip(f.loops, ((ia / segs, t0), (ia / segs, t1), ((ia + 1) / segs, t1), ((ia + 1) / segs, t0))):
                    lp[uv_layer].uv = uv_val

        plume_obj = create_mesh_obj(
            f"SLV3_Hall_Argon_Plume_{idx:02d}",
            bm_pl,
            [mats["argon_plume"]],
            coll,
            location=(p_exit.x, p_exit.y, p_exit.z),
            smooth=True,
            auto_uv=False,
        )
        plume_obj.visible_shadow = False

        out.append({"idx": idx, "thruster": thr_obj, "plume": plume_obj})
    return out


# ---------------------------------------------------------------------------
# 7. Variante Opcional Flight 13/14: Kit 4 Cámaras Inspección TPS (VOESTA-NFF0014)
# ---------------------------------------------------------------------------
def build_campod_f13_14_variant(mats: dict, coll: bpy.types.Collection) -> bpy.types.Object:
    """
    Sub-ensamblaje opcional ocultable (Variant_CamPod_F13_14 = 0 por defecto).
    4 cilindros metálicos acanalados 2×2 con biseles octogonales sobre soporte negro + arnés blanco.
    Referencia directa: db_HTpVwjtWsAA5pW5_f14_v3_onboard_looking_at_s41.jpg (4K).
    """
    bm = bmesh.new()
    cx, cy, cz = +2.600, 0.000, +0.040
    # Placa base estructural oscura (VOESTA-NFF0014)
    add_box(bm, (cx, cy, cz), (0.46, 0.44, 0.022), mat_idx=1, bevel_w=0.004)
    # 4 cilindros acanalados 2×2
    for dx in (-0.115, +0.115):
        for dy in (-0.110, +0.110):
            p0 = Vector((cx + dx, cy + dy, cz + 0.011))
            p1 = Vector((cx + dx, cy + dy, cz + 0.165))
            add_cyl(bm, p0, p1, 0.064, 0.064, segs=24, mat_idx=0)
            # Bisel octogonal superior + lente cámara
            add_cyl(bm, p1, p1 + Vector((0, 0, 0.022)), 0.068, 0.056, segs=8, mat_idx=0)
            add_cyl(bm, p1 + Vector((0, 0, 0.018)), p1 + Vector((0, 0, 0.024)), 0.036, 0.036, segs=16, mat_idx=3)
    # Arnés de cableado blanco con bridas negras
    add_cyl(bm, Vector((cx - 0.18, cy, cz + 0.028)), Vector((cx + 0.18, cy, cz + 0.028)), 0.012, 0.012, segs=10, mat_idx=2)
    add_cyl(bm, Vector((cx, cy - 0.18, cz + 0.028)), Vector((cx, cy + 0.18, cz + 0.028)), 0.012, 0.012, segs=10, mat_idx=2)

    obj = create_mesh_obj(
        "SLV3_CamPod_Test_Bracket_F13_14",
        bm,
        [mats["campod_al"], mats["cfrp"], mats["radiator"], mats["lens"]],
        coll,
        smooth=True,
    )
    return obj
