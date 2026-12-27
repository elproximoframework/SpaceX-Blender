#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
actualizar_plataformas_circulares_mb2.py

Reemplaza los pedestales finos de Mega Bay 2 por 5 **plataformas circulares industriales
elevadas de trabajo** (con cubierta anular metálica Ø 11.8 m, 8-12 pilares con arriostramientos
diagonales, pasarela perimetral con rejilla, barandilla amarilla de seguridad, 8 mordazas de
apoyo para el faldón Ø 9 m y escalera metálica de acceso desde el suelo) — incluyendo una
plataforma circular montada sobre la mesa giratoria NE (Celda 4) para que NINGUNA Starship
toque el suelo.

Actualiza la cota Z exacta de S42, S44, S45 y S46 en `Starfactory_SpaceX.blend` (conservando
el cielo de atardecer, acero 304L, plataformas abiertas en U y el resto de la escena intactos)
y renderiza 2 capturas de auditoría a ras de suelo en `capturas_flota_dic2026/`.
"""

import math
import os
import bpy
import bmesh
from mathutils import Vector, Matrix

SF_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starfactory"
SF_BLEND = os.path.join(SF_DIR, "Starfactory_SpaceX.blend")
CAP_DIR = os.path.join(SF_DIR, "capturas_flota_dic2026")
MB2_STANDALONE = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\megabay_2.blend"

MB2_CENTER = Vector((-142.00, 107.50, 0.00))

# Especificación de las 5 plataformas circulares de Mega Bay 2 (coordenadas locales respecto a MB2_Root)
# (id, cx, cy, z_base, z_top, n_legs, stair_angle_deg, ship_root_name)
PLATFORMS_MB2 = [
    ("Cell1_SW", -12.40, -8.50, 0.00, 3.60,  8, -125.0, "S42_Ship_V3_Root"),
    ("Cell2_NW", -12.40,  6.60, 0.00, 3.60,  8,  135.0, "S44_Ship_V3_Root"),
    ("Cell3_NC",   0.00, 11.40, 0.00, 4.55, 12,  -45.0, "S45_Ship_V3_Root"),
    ("Cell4_NE",  12.40,  6.60, 0.63, 3.20,  8,   45.0, "S46_Ship_V3_Root"),
    ("Cell5_SE",  12.40, -8.50, 0.00, 3.60,  8,  -55.0, None),
]


def hex_to_linear(h):
    h = h.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    def s2l(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (s2l(r), s2l(g), s2l(b), 1.0)


def make_pbr_mat(name, color_hex, metallic=0.35, roughness=0.45):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = hex_to_linear(color_hex)
    bsdf.inputs["Metallic"].default_value = min(max(metallic, 0.0), 0.50)
    bsdf.inputs["Roughness"].default_value = max(roughness, 0.35)
    return mat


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


def bm_add_beam(bm, p0, p1, w=0.20, h=0.20, mat_idx=0):
    v0, v1 = Vector(p0), Vector(p1)
    d = v1 - v0
    L = d.length
    if L < 1e-4:
        return
    mid = (v0 + v1) * 0.5
    q = d.normalized().to_track_quat('X', 'Z')
    m = Matrix.Translation(mid) @ q.to_matrix().to_4x4() @ Matrix.Diagonal((L, w, h, 1.0))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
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


def build_circular_starship_platform(bm, cx, cy, z_base, z_top, n_legs=8, stair_deg=-45.0):
    """
    Construye una plataforma circular industrial elevada de Starship (mats:
      0 = steel_dark, 1 = steel_white, 2 = grating, 3 = safety_yellow):
    - Anillo estructural principal de viga cajón (R_in=4.15, R_out=5.15, espesor 0.72 m).
    - Pasarela perimetral circular volada (R=5.15..5.95 m) con rejilla oscura y rodapié amarillo.
    - Barandilla perimetral circular amarilla de seguridad (H = 1.10 m) con hueco para escalera.
    - 8 a 12 pilares metálicos robustos con placas base y cruces de arriostramiento alternas
      (dejando un amplio vano frontal despejado bajo el anillo para acceso de carritos Raptor).
    - 8 mordazas de apoyo/centrado del faldón Starship (R = 4.50 m) en amarillo/acero oscuro.
    - Escalera metálica inclinada desde el suelo hasta la pasarela circular.
    """
    z_beam_bot = z_top - 0.72
    r_leg = 4.88
    r_walk_in = 5.15
    r_walk_out = 5.95

    # 1. Corona circular estructural principal (viga cajón acero oscuro + borde superior de asiento)
    bm_add_ring(bm, cx, cy, z_beam_bot, z_top - 0.04, 4.18, r_walk_in, segs=36, mat_idx=0)
    # Aro superior de asiento del faldón Ø9.0 m (amarillo seguridad visible!)
    bm_add_ring(bm, cx, cy, z_top - 0.04, z_top + 0.03, 4.24, 4.72, segs=36, mat_idx=3)
    # Brida inferior de rigidez
    bm_add_ring(bm, cx, cy, z_beam_bot - 0.06, z_beam_bot, 4.12, r_walk_in + 0.08, segs=36, mat_idx=1)

    # 2. Pasarela circular perimetral con rejilla metálica + cenefa exterior + rodapié amarillo
    bm_add_ring(bm, cx, cy, z_top - 0.22, z_top - 0.06, r_walk_in, r_walk_out, segs=36, mat_idx=1)
    bm_add_ring(bm, cx, cy, z_top - 0.06, z_top, r_walk_in, r_walk_out, segs=36, mat_idx=2)
    bm_add_ring(bm, cx, cy, z_top, z_top + 0.14, r_walk_out - 0.06, r_walk_out, segs=36, mat_idx=3)

    # 3. 12 ménsulas radiales bajo la pasarela + 8 mordazas de sujeción del faldón (R = 4.62 m)
    for k in range(12):
        a = math.radians(k * 30.0)
        ca, sa = math.cos(a), math.sin(a)
        p0 = (cx + r_walk_in * ca, cy + r_walk_in * sa, z_beam_bot + 0.10)
        p1 = (cx + (r_walk_out - 0.08) * ca, cy + (r_walk_out - 0.08) * sa, z_top - 0.18)
        bm_add_beam(bm, p0, p1, 0.14, 0.18, mat_idx=0)

    for k in range(8):
        a = math.radians(k * 45.0 + 22.5)
        ca, sa = math.cos(a), math.sin(a)
        mx, my = cx + 4.68 * ca, cy + 4.68 * sa
        bm_add_box(bm, mx - 0.26, mx + 0.26, my - 0.26, my + 0.26, z_top, z_top + 0.42, mat_idx=0)
        bm_add_box(bm, mx - 0.18, mx + 0.18, my - 0.18, my + 0.18, z_top + 0.36, z_top + 0.50, mat_idx=3)

    # 4. Pilares radiales + anillo intermedio + cruces de arriostramiento alternas
    leg_pts = []
    for k in range(n_legs):
        a_deg = k * (360.0 / n_legs) + (180.0 / n_legs)
        a = math.radians(a_deg)
        ca, sa = math.cos(a), math.sin(a)
        lx, ly = cx + r_leg * ca, cy + r_leg * sa
        leg_pts.append((lx, ly, a_deg))
        # Columna robusta
        bm_add_box(bm, lx - 0.22, lx + 0.22, ly - 0.22, ly + 0.22, z_base + 0.10, z_beam_bot + 0.05, mat_idx=0)
        # Placa base anclada
        bm_add_box(bm, lx - 0.42, lx + 0.42, ly - 0.42, ly + 0.42, z_base, z_base + 0.12, mat_idx=1)

    # Cruces de arriostramiento en tramos pares (dejando vanos impares abiertos para paso inferior!)
    z_b0 = z_base + 0.25
    z_b1 = z_beam_bot - 0.08
    if z_b1 - z_b0 > 1.2:
        for k in range(n_legs):
            if k % 2 != 0:
                continue
            pA = leg_pts[k]
            pB = leg_pts[(k + 1) % n_legs]
            bm_add_beam(bm, (pA[0], pA[1], z_b0), (pB[0], pB[1], z_b1), 0.13, 0.13, mat_idx=0)
            bm_add_beam(bm, (pB[0], pB[1], z_b0), (pA[0], pA[1], z_b1), 0.13, 0.13, mat_idx=0)
            # Travesaño horizontal intermedio
            zm = 0.5 * (z_b0 + z_b1)
            bm_add_beam(bm, (pA[0], pA[1], zm), (pB[0], pB[1], zm), 0.14, 0.16, mat_idx=1)

    # 5. Barandilla perimetral circular amarilla de seguridad (en R = r_walk_out - 0.05, dejando hueco en escalera)
    n_seg = 24
    r_rail = r_walk_out - 0.06
    for k in range(n_seg):
        a0_deg = k * (360.0 / n_seg)
        a1_deg = (k + 1) * (360.0 / n_seg)
        amid = (a0_deg + a1_deg) * 0.5
        # Comprobar si coincide con el desembarco de la escalera (+/- 12 deg)
        diff = abs(((amid - stair_deg + 180.0) % 360.0) - 180.0)
        if diff < 12.0:
            continue
        a0, a1 = math.radians(a0_deg), math.radians(a1_deg)
        p0 = (cx + r_rail * math.cos(a0), cy + r_rail * math.sin(a0))
        p1 = (cx + r_rail * math.cos(a1), cy + r_rail * math.sin(a1))
        # Poste vertical
        bm_add_beam(bm, (p0[0], p0[1], z_top), (p0[0], p0[1], z_top + 1.12), 0.06, 0.06, mat_idx=3)
        # Pasamanos superior + barra media
        bm_add_beam(bm, (p0[0], p0[1], z_top + 1.12), (p1[0], p1[1], z_top + 1.12), 0.055, 0.055, mat_idx=3)
        bm_add_beam(bm, (p0[0], p0[1], z_top + 0.58), (p1[0], p1[1], z_top + 0.58), 0.045, 0.045, mat_idx=3)

    # 6. Escalera metálica tangencial desde z_base hasta z_top
    sa_rad = math.radians(stair_deg)
    radial = Vector((math.cos(sa_rad), math.sin(sa_rad), 0.0))
    tang = Vector((-math.sin(sa_rad), math.cos(sa_rad), 0.0))
    p_top = Vector((cx, cy, z_top)) + radial * (r_walk_out + 0.45)
    run_len = max(2.2, (z_top - z_base) * 0.92)
    p_bot = Vector((p_top.x, p_top.y, z_base)) + tang * run_len
    w_half = 0.48
    for s in (-1.0, 1.0):
        off = radial * (s * w_half)
        # Zancas
        bm_add_beam(bm, p_bot + off, p_top + off, 0.08, 0.22, mat_idx=0)
        # Pasamanos amarillos
        bm_add_beam(bm, p_bot + off + Vector((0, 0, 1.02)), p_top + off + Vector((0, 0, 1.02)), 0.05, 0.05, mat_idx=3)
    # Peldaños
    n_steps = max(8, int(round((z_top - z_base) / 0.28)))
    for i in range(1, n_steps):
        t = i / float(n_steps)
        pm = p_bot.lerp(p_top, t)
        bm_add_beam(bm, pm - radial * w_half, pm + radial * w_half, 0.24, 0.05, mat_idx=2)


def build_platforms_mesh(col_int, parent_root):
    # Eliminar pedestal antiguo si existe
    for old_name in ("MB2_WorkCell_Pedestals_4x", "MB2_Starship_Circular_Platforms_5x"):
        old = bpy.data.objects.get(old_name)
        if old:
            bpy.data.objects.remove(old, do_unlink=True)

    mats = [
        make_pbr_mat("MB2_CircPlat_SteelDark", "#2C323A", metallic=0.48, roughness=0.42),
        make_pbr_mat("MB2_CircPlat_SteelLight", "#C8D0D8", metallic=0.35, roughness=0.40),
        make_pbr_mat("MB2_CircPlat_Grating", "#565E66", metallic=0.44, roughness=0.52),
        make_pbr_mat("MB2_CircPlat_Yellow", "#EBBA1C", metallic=0.14, roughness=0.38),
    ]

    bm = bmesh.new()
    for cid, cx, cy, zb, zt, n_legs, st_deg, _ in PLATFORMS_MB2:
        build_circular_starship_platform(bm, cx, cy, zb, zt, n_legs=n_legs, stair_deg=st_deg)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("MB2_Starship_Circular_Platforms_5x")
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)

    ob = bpy.data.objects.new("MB2_Starship_Circular_Platforms_5x", me)
    col_int.objects.link(ob)
    ob.parent = parent_root
    ob.location = (0.0, 0.0, 0.0)
    return ob


def render_audit(filepath, cam_loc, target_loc, lens=20.0):
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.filepath = filepath
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 32

    cam_d = bpy.data.cameras.new("_AuditPlatCam")
    cam_d.lens = lens
    cam_d.clip_start = 0.2
    cam_d.clip_end = 5000.0
    cam_o = bpy.data.objects.new("_AuditPlatCam", cam_d)
    scene.collection.objects.link(cam_o)
    cam_o.location = Vector(cam_loc)
    cam_o.rotation_euler = (Vector(target_loc) - Vector(cam_loc)).to_track_quat('-Z', 'Y').to_euler()
    prev = scene.camera
    scene.camera = cam_o
    bpy.context.view_layer.update()
    bpy.ops.render.render(write_still=True)
    scene.camera = prev
    bpy.data.objects.remove(cam_o, do_unlink=True)
    bpy.data.cameras.remove(cam_d)
    print(f"  [RENDER OK] {filepath}")


def main():
    print("=" * 78)
    print("ACTUALIZANDO PLATAFORMAS CIRCULARES EN MEGA BAY 2 Y REASENTANDO STARSHIPS")
    print("=" * 78)

    # 1. Actualizar Starfactory_SpaceX.blend (conservando cielo atardecer, acero 304L y flota!)
    bpy.ops.wm.open_mainfile(filepath=SF_BLEND)
    bpy.context.scene.frame_set(1)

    mb2_root = bpy.data.objects.get("MB2_Root")
    col_mb2_int = bpy.data.collections.get("MB2_Interior")
    assert mb2_root and col_mb2_int, "No se encontró MB2_Root o MB2_Interior!"

    plat_obj = build_platforms_mesh(col_mb2_int, mb2_root)
    print(f"[PLATAFORMAS] Creada {plat_obj.name} ({len(plat_obj.data.polygons)} caras) con 5 plataformas circulares elevadas.")

    # Reasentar cada Starship exactamente sobre el plano superior z_top de su plataforma circular
    for cid, cx, cy, zb, zt, _, _, ship_root_name in PLATFORMS_MB2:
        if not ship_root_name:
            continue
        sr = bpy.data.objects.get(ship_root_name)
        if sr:
            sr.location = MB2_CENTER + Vector((cx, cy, zt))
            print(f"  [SEATED] {ship_root_name:20s} -> {cid} @ Z = {zt:.2f} m (libre del suelo!)")

    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=SF_BLEND)
    print(f"[SAVED] {SF_BLEND}")

    # Capturas a ras de suelo enfocando las bases y plataformas circulares con las 4 Starships encima!
    os.makedirs(CAP_DIR, exist_ok=True)
    render_audit(
        os.path.join(CAP_DIR, "09_megabay2_plataformas_circulares_suelo.png"),
        cam_loc=MB2_CENTER + Vector((0.0, -21.5, 4.2)),
        target_loc=MB2_CENTER + Vector((0.0, 6.5, 6.0)),
        lens=17.0,
    )
    render_audit(
        os.path.join(CAP_DIR, "10_megabay2_detalle_plataforma_y_base.png"),
        cam_loc=MB2_CENTER + Vector((4.5, -13.5, 2.4)),
        target_loc=MB2_CENTER + Vector((-5.0, 8.5, 4.2)),
        lens=22.0,
    )

    # 2. Actualizar también el standalone megabay_2.blend para mantener consistencia
    if os.path.isfile(MB2_STANDALONE):
        bpy.ops.wm.open_mainfile(filepath=MB2_STANDALONE)
        mb2_r = bpy.data.objects.get("MB2_Root")
        col_i = bpy.data.collections.get("MB2_Interior")
        if mb2_r and col_i:
            build_platforms_mesh(col_i, mb2_r)
            bpy.ops.wm.save_as_mainfile(filepath=MB2_STANDALONE)
            print(f"[STANDALONE UPDATED] {MB2_STANDALONE}")

    print("\n" + "=" * 78)
    print("PLATAFORMAS CIRCULARES DE MEGA BAY 2 COMPLETADAS.")
    print("=" * 78)


if __name__ == "__main__":
    main()
