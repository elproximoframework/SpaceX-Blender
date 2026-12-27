# -*- coding: utf-8 -*-
"""Mega Bay 1 y Mega Bay 2 de Starbase (torres gemelas de integracion vertical).
Planta 38 m (X) x 40 m (Y), cornisa 81.5 m, equipos de cubierta hasta ~83 m.
Segun la fotografia aerea actual de RGV Aerial Photography:
- Mega Bay 1 (MB1_): situada detras de la Gigabay (al NW de la Gigabay), en X [-182, -144], Y [18, 58].
  Su gran portón vertical (16 x 68 m) mira hacia el NE (X = -144, hacia el patio central / Mega Bay 2).
- Mega Bay 2 (MB_): situada en la esquina trasera SW de la Starfactory (X [-118, -80], Y [70.5, 110.5]),
  adosada al muro trasero NW de la Starfactory (Y = 70). Su gran portón vertical (16 x 68 m) mira hacia
  el SW (X = -118, enfrentado al portón de la Mega Bay 1 a traves del patio de maniobras de 26 m).
Coleccion: SF_MegaBay   Prefijos: MB_ (Mega Bay 2) y MB1_ (Mega Bay 1)
"""
import os
exec(open(os.path.join(SF_DIR, "sf_common.py"), encoding="utf-8").read())

COLL = clear_coll("SF_MegaBay")
for n in ("SF_Cam_MegaBay",):
    o = bpy.data.objects.get(n)
    if o:
        bpy.data.objects.remove(o, do_unlink=True)
    c = bpy.data.cameras.get(n)
    if c and c.users == 0:
        bpy.data.cameras.remove(c)

# ------------------------------------------------------------------ MATERIALES COMPARTIDOS
m_chapa = mat_basic("MB_Chapa_Antracita", "#2C2F36", rough=0.42, metal=0.55)
add_ribs(m_chapa, axes='XY', period=0.45, strength=0.35)
m_zoc = mat_basic("MB_Zocalo", "#1E2024", rough=0.55, metal=0.4)
m_acero = mat_basic("MB_Acero_Grafito", "#363B44", rough=0.5, metal=0.65)
m_porton = mat_banded("MB_Porton", "#5E6570", "#454B54", period=1.4, width=0.18, axis='Z', rough=0.6, metal=0.15)
m_vidrio = mat_curtain_glass("MB_Vidrio_Lounge", "#18222C", su=1.85, sv=4.3, fw=0.09, refl=0.42,
                             frame='#0F1114', transp_col='#B8C4CE')
m_suelo = mat_basic("MB_Suelo_Lounge", "#9A9C9E", rough=0.22, metal=0.0)
m_techo = mat_basic("MB_Techo_Lounge", "#E8E2D8", rough=0.6, emit="#FFD9A8", estr=2.2)
m_core = mat_basic("MB_Nucleo_Lounge", "#3B4048", rough=0.5)
m_mueble = mat_basic("MB_Mobiliario", "#C9C2B6", rough=0.5)
m_cub = mat_basic("MB_Cubierta", "#5A5F66", rough=0.75)
m_caseta = mat_basic("MB_Caseton", "#474C54", rough=0.5, metal=0.4)
add_ribs(m_caseta, axes='XY', period=0.35, strength=0.2)
m_hvac = mat_basic("MB_HVAC", "#C2C8CF", rough=0.45, metal=0.5)
m_fan = mat_basic("MB_Ventilador", "#202326", rough=0.4, metal=0.6)
m_baliza = mat_basic("MB_Baliza", "#FF2A1A", rough=0.3, emit="#FF2A1A", estr=8.0)

# ------------------------------------------------------------------ GEOMETRIAS FUENTE COMPARTIDAS (MENSULA Y HVAC)
ARM = 3.6                # voladizo de las mensulas
bm = bmesh.new()
bm_beam(bm, (0, 0, 0), (ARM + 0.2, 0, 0), 0.42, 0.55)                 # brazo superior (+X local)
bm_beam(bm, (ARM, 0, 0), (0.0, 0, -3.4), 0.36, 0.36)                  # tornapunta
bm_beam(bm, (ARM * 0.5, 0, 0), (ARM * 0.5, 0, -1.7), 0.22, 0.22)      # montante intermedio
bm_beam(bm, (ARM * 0.5, 0, 0), (0.0, 0, -1.9), 0.18, 0.18)            # diagonal secundaria
bm_beam(bm, (ARM, 0, 0), (ARM, 0, -0.6), 0.3, 0.3)                    # nudo de punta
bm_box(bm, (0.15, 0, -1.6), (0.3, 0.9, 4.0))                          # placa de anclaje
src_mensula = mesh_from_bm("MB_Mensula_SRC", bm, COLL, m_acero)
src_mensula.hide_render = True
src_mensula.hide_viewport = True
src_mensula.location = (-420.0, 0, 0)

bm = bmesh.new()
bm_box(bm, (0, 0, 0.7), (4.6, 2.4, 1.4))
for k in (-1, 1):
    bm_cyl(bm, (k * 1.15, 0, 1.42), 0.85, 0.08, segs=20)
bm_box(bm, (0, 0, 0.05), (4.8, 2.6, 0.1))
hsrc = mesh_from_bm("MB_HVAC_SRC", bm, COLL, [m_hvac])
me = hsrc.data
me.materials.append(m_fan)
for p in me.polygons:
    if p.center.z > 1.41 and abs(p.normal.z) > 0.9 and (abs(p.center.x) > 0.2):
        if (Vector((p.center.x, p.center.y)) - Vector((math.copysign(1.15, p.center.x), 0))).length < 0.86:
            p.material_index = 1
hsrc.hide_render = True
hsrc.hide_viewport = True
hsrc.location = (-420.0, 10, 0)


def build_megabay(prefix, X0, X1, Y0, Y1, door_side='SW', has_lounge=True, has_mcc=False):
    """Construye una torre Mega Bay en [X0, X1] x [Y0, Y1].
    door_side:
      - 'SW' (portón en X0 mirando a -X), ménsulas en SE (Y0) y NW (Y1)
      - 'NE' (portón en X1 mirando a +X), ménsulas en SE (Y0) y NW (Y1)
      - 'SE' (portón en Y0 mirando a -Y, hacia la Gigabay), ménsulas en SW (X0) y NE (X1)
      - 'NW' (portón en Y1 mirando a +Y), ménsulas en SW (X0) y NE (X1)
    """
    Z0 = -0.05
    H_CORN = 81.5
    Z_LNG0, Z_LNG1 = 76.0, 81.0
    WI = 0.6
    WX0, WX1, WY0, WY1 = X0 + WI, X1 - WI, Y0 + WI, Y1 - WI
    XC, YC = (X0 + X1) / 2, (Y0 + Y1) / 2
    LX, LY = WX1 - WX0, WY1 - WY0
    DOOR_W, DOOR_H, REC = 16.0, 68.0, 3.0
    XD0, XD1 = XC - DOOR_W / 2, XC + DOOR_W / 2
    YD0, YD1 = YC - DOOR_W / 2, YC + DOOR_W / 2
    CHORDS = [12.5 * k for k in range(1, 7)]
    EXO_OFF = 0.32
    door_on_x = door_side in ('SW', 'NE')

    # 1. VOLUMEN Y CERRAMIENTO
    if door_side == 'SW':
        XR = WX0 + REC
        box(f"{prefix}Volumen_Principal", XR, WX1, WY0, WY1, Z0, Z_LNG0, m_chapa, COLL)
        box(f"{prefix}Machon_Puerta_SE", WX0, XR, WY0, YD0, Z0, Z_LNG0, m_chapa, COLL)
        box(f"{prefix}Machon_Puerta_NW", WX0, XR, YD1, WY1, Z0, Z_LNG0, m_chapa, COLL)
        box(f"{prefix}Dintel_Puerta", WX0, XR, YD0, YD1, DOOR_H, Z_LNG0, m_chapa, COLL)
    elif door_side == 'NE':
        XR = WX1 - REC
        box(f"{prefix}Volumen_Principal", WX0, XR, WY0, WY1, Z0, Z_LNG0, m_chapa, COLL)
        box(f"{prefix}Machon_Puerta_SE", XR, WX1, WY0, YD0, Z0, Z_LNG0, m_chapa, COLL)
        box(f"{prefix}Machon_Puerta_NW", XR, WX1, YD1, WY1, Z0, Z_LNG0, m_chapa, COLL)
        box(f"{prefix}Dintel_Puerta", XR, WX1, YD0, YD1, DOOR_H, Z_LNG0, m_chapa, COLL)
    elif door_side == 'SE':
        YR = WY0 + REC
        box(f"{prefix}Volumen_Principal", WX0, WX1, YR, WY1, Z0, Z_LNG0, m_chapa, COLL)
        box(f"{prefix}Machon_Puerta_SW", WX0, XD0, WY0, YR, Z0, Z_LNG0, m_chapa, COLL)
        box(f"{prefix}Machon_Puerta_NE", XD1, WX1, WY0, YR, Z0, Z_LNG0, m_chapa, COLL)
        box(f"{prefix}Dintel_Puerta", XD0, XD1, WY0, YR, DOOR_H, Z_LNG0, m_chapa, COLL)
    else:  # 'NW'
        YR = WY1 - REC
        box(f"{prefix}Volumen_Principal", WX0, WX1, WY0, YR, Z0, Z_LNG0, m_chapa, COLL)
        box(f"{prefix}Machon_Puerta_SW", WX0, XD0, YR, WY1, Z0, Z_LNG0, m_chapa, COLL)
        box(f"{prefix}Machon_Puerta_NE", XD1, WX1, YR, WY1, Z0, Z_LNG0, m_chapa, COLL)
        box(f"{prefix}Dintel_Puerta", XD0, XD1, YR, WY1, DOOR_H, Z_LNG0, m_chapa, COLL)

    bm = bmesh.new()
    t, hz = 0.18, 2.6
    if door_on_x:
        bm_box(bm, (XC, WY0 - t / 2, Z0 + hz / 2), (LX + 2 * t, t, hz))
        bm_box(bm, (XC, WY1 + t / 2, Z0 + hz / 2), (LX + 2 * t, t, hz))
        if door_side == 'SW':
            bm_box(bm, (WX1 + t / 2, YC, Z0 + hz / 2), (t, LY + 2 * t, hz))
            bm_box(bm, (WX0 - t / 2, (WY0 + YD0) / 2, Z0 + hz / 2), (t, YD0 - WY0, hz))
            bm_box(bm, (WX0 - t / 2, (YD1 + WY1) / 2, Z0 + hz / 2), (t, WY1 - YD1, hz))
        else:
            # M0.3: Carve Rear_Service_Door (4.5 m wide, Y in [YC-2.25, YC+2.25], Z <= 6.0 m) on -X plinth for MB1_
            if prefix == "MB1_":
                bm_box(bm, (WX0 - t / 2, (WY0 - t + (YC - 2.25)) / 2, Z0 + hz / 2), (t, (YC - 2.25) - (WY0 - t), hz))
                bm_box(bm, (WX0 - t / 2, ((YC + 2.25) + WY1 + t) / 2, Z0 + hz / 2), (t, (WY1 + t) - (YC + 2.25), hz))
            else:
                bm_box(bm, (WX0 - t / 2, YC, Z0 + hz / 2), (t, LY + 2 * t, hz))
            bm_box(bm, (WX1 + t / 2, (WY0 + YD0) / 2, Z0 + hz / 2), (t, YD0 - WY0, hz))
            bm_box(bm, (WX1 + t / 2, (YD1 + WY1) / 2, Z0 + hz / 2), (t, WY1 - YD1, hz))
    else:
        bm_box(bm, (WX0 - t / 2, YC, Z0 + hz / 2), (t, LY + 2 * t, hz))
        bm_box(bm, (WX1 + t / 2, YC, Z0 + hz / 2), (t, LY + 2 * t, hz))
        if door_side == 'SE':
            bm_box(bm, (XC, WY1 + t / 2, Z0 + hz / 2), (LX + 2 * t, t, hz))
            bm_box(bm, ((WX0 + XD0) / 2, WY0 - t / 2, Z0 + hz / 2), (XD0 - WX0, t, hz))
            bm_box(bm, ((XD1 + WX1) / 2, WY0 - t / 2, Z0 + hz / 2), (WX1 - XD1, t, hz))
        else:
            bm_box(bm, (XC, WY0 - t / 2, Z0 + hz / 2), (LX + 2 * t, t, hz))
            bm_box(bm, ((WX0 + XD0) / 2, WY1 + t / 2, Z0 + hz / 2), (XD0 - WX0, t, hz))
            bm_box(bm, ((XD1 + WX1) / 2, WY1 + t / 2, Z0 + hz / 2), (WX1 - XD1, t, hz))
    for (x, y) in [(WX0, WY0), (WX1, WY0), (WX0, WY1), (WX1, WY1)]:
        bm_box(bm, (x, y, (Z0 + Z_LNG0) / 2), (0.7, 0.7, Z_LNG0 - Z0))
    mesh_from_bm(f"{prefix}Zocalo_Remates", bm, COLL, m_zoc)

    # 2. PORTON GIGANTE
    bm = bmesh.new()
    if door_on_x:
        if door_side == 'SW':
            box(f"{prefix}Porton_Enrollable", XR - 0.25, XR + 0.05, YD0 + 0.6, YD1 - 0.6, Z0, DOOR_H - 1.6, m_porton, COLL)
            x_g, x_m = XR - 0.45, WX0 - 0.35
        else:
            box(f"{prefix}Porton_Enrollable", XR - 0.05, XR + 0.25, YD0 + 0.6, YD1 - 0.6, Z0, DOOR_H - 1.6, m_porton, COLL)
            x_g, x_m = XR + 0.45, WX1 + 0.35
        for y in (YD0 + 0.35, YD1 - 0.35):
            bm_box(bm, (x_g, y, DOOR_H / 2), (0.9, 0.7, DOOR_H))
        bm_box(bm, (x_g, YC, DOOR_H - 0.8), (1.8, DOOR_W, 1.6))
        for y in (YD0 - 0.55, YD1 + 0.55):
            bm_box(bm, (x_m, y, (Z0 + Z_LNG0) / 2), (0.7, 1.1, Z_LNG0 - Z0))
        bm_box(bm, (x_m, YC, DOOR_H + 0.7), (0.7, DOOR_W + 2.2, 1.4))
    else:
        if door_side == 'SE':
            box(f"{prefix}Porton_Enrollable", XD0 + 0.6, XD1 - 0.6, YR - 0.25, YR + 0.05, Z0, DOOR_H - 1.6, m_porton, COLL)
            y_g, y_m = YR - 0.45, WY0 - 0.35
        else:
            box(f"{prefix}Porton_Enrollable", XD0 + 0.6, XD1 - 0.6, YR - 0.05, YR + 0.25, Z0, DOOR_H - 1.6, m_porton, COLL)
            y_g, y_m = YR + 0.45, WY1 + 0.35
        for x in (XD0 + 0.35, XD1 - 0.35):
            bm_box(bm, (x, y_g, DOOR_H / 2), (0.7, 0.9, DOOR_H))
        bm_box(bm, (XC, y_g, DOOR_H - 0.8), (DOOR_W, 1.8, 1.6))
        for x in (XD0 - 0.55, XD1 + 0.55):
            bm_box(bm, (x, y_m, (Z0 + Z_LNG0) / 2), (1.1, 0.7, Z_LNG0 - Z0))
        bm_box(bm, (XC, y_m, DOOR_H + 0.7), (DOOR_W + 2.2, 0.7, 1.4))
    mesh_from_bm(f"{prefix}Porton_Marcos_Guias", bm, COLL, m_acero)

    # 3. EXOESQUELETO
    W_COL, W_CH, W_DG, W_PS = 1.25, 0.62, 0.28, 0.45
    bm = bmesh.new()
    for (x, y) in [(X0 + W_COL / 2, Y0 + W_COL / 2), (X1 - W_COL / 2, Y0 + W_COL / 2),
                   (X0 + W_COL / 2, Y1 - W_COL / 2), (X1 - W_COL / 2, Y1 - W_COL / 2)]:
        bm_box(bm, (x, y, (Z0 + 82.4) / 2), (W_COL, W_COL, 82.4 - Z0))
        bm_box(bm, (x, y, Z0 + 0.4), (W_COL + 0.6, W_COL + 0.6, 0.8))

    def face_frame(bm, P, U, L, N, posts, chords, pattern, z_base=Z0, skip=None, skip_bottom=None):
        P, U, N = Vector(P), Vector(U), Vector(N)
        o = N * EXO_OFF

        def pt(u, z):
            return P + U * u + o + Vector((0, 0, z))

        def ok(u0, u1):
            return skip is None or not (u1 > skip[0] and u0 < skip[1])

        def ok_bot(u0, u1, za):
            if skip_bottom is not None and za <= skip_bottom[2] and (u1 > skip_bottom[0] and u0 < skip_bottom[1]):
                return False
            return True

        levels = [z_base + 2.6] + chords
        for z in chords:
            for a, b in zip(posts[:-1], posts[1:]):
                if ok(a, b):
                    bm_beam(bm, pt(a, z), pt(b, z), W_CH, W_CH)
        for u in posts[1:-1]:
            bm_beam(bm, pt(u, z_base + 2.6), pt(u, chords[-1]), W_PS, W_PS)
        for za, zb in zip(levels[:-1], levels[1:]):
            for a, b in zip(posts[:-1], posts[1:]):
                if not ok(a, b) or not ok_bot(a, b, za):
                    continue
                m = (a + b) / 2
                if pattern == 'N':
                    continue
                if pattern == 'K':
                    bm_beam(bm, pt(a, za), pt(m, zb), W_DG, W_DG)
                    bm_beam(bm, pt(b, za), pt(m, zb), W_DG, W_DG)
                else:
                    bm_beam(bm, pt(a, za), pt(b, zb), W_DG, W_DG)
                    bm_beam(bm, pt(b, za), pt(a, zb), W_DG, W_DG)

    posts_x = [0.0, LX * 0.25, LX * 0.5, LX * 0.75, LX]
    posts_y = [0.0, LY * 0.25, LY * 0.5, LY * 0.75, LY]
    if door_on_x:
        # Fachadas laterales SE (Y0) y NW (Y1): celosia en K + mensulas en voladizo
        face_frame(bm, (WX0, WY0, 0), (1, 0, 0), LX, (0, -1, 0), posts_x, CHORDS, 'K')
        face_frame(bm, (WX0, WY1, 0), (1, 0, 0), LX, (0, 1, 0), posts_x, CHORDS, 'K')
        u_d0, u_d1 = YD0 - 1.1 - WY0, YD1 + 1.1 - WY0
        door_posts = [0.0, u_d0 * 0.5, u_d0, u_d1, u_d1 + (LY - u_d1) * 0.5, LY]
        if door_side == 'SW':
            face_frame(bm, (WX0, WY0, 0), (0, 1, 0), LY, (-1, 0, 0), door_posts, CHORDS, 'N', skip=(u_d0, u_d1))
            face_frame(bm, (WX1, WY0, 0), (0, 1, 0), LY, (1, 0, 0), posts_y, CHORDS, 'X')
        else:
            face_frame(bm, (WX1, WY0, 0), (0, 1, 0), LY, (1, 0, 0), door_posts, CHORDS, 'N', skip=(u_d0, u_d1))
            if prefix == "MB1_":
                # M0.3: Split central -X exoskeleton column into jambs at Y_loc = +/- 2.60 m for Rear_Service_Door
                u_r0, u_r1 = LY * 0.5 - 2.60, LY * 0.5 + 2.60
                rear_posts_y = [0.0, LY * 0.25, u_r0, u_r1, LY * 0.75, LY]
                face_frame(bm, (WX0, WY0, 0), (0, 1, 0), LY, (-1, 0, 0), rear_posts_y, CHORDS, 'X', skip_bottom=(u_r0, u_r1, 6.5))
                bm_beam(bm, (WX0 - EXO_OFF, WY0 + u_r0, 6.5), (WX0 - EXO_OFF, WY0 + u_r1, 6.5), W_CH, W_CH)
                bm_beam(bm, (WX0 - EXO_OFF, WY0 + u_r0, Z0), (WX0 - EXO_OFF, WY0 + u_r0, 6.5), W_PS, W_PS)
                bm_beam(bm, (WX0 - EXO_OFF, WY0 + u_r1, Z0), (WX0 - EXO_OFF, WY0 + u_r1, 6.5), W_PS, W_PS)
            else:
                face_frame(bm, (WX0, WY0, 0), (0, 1, 0), LY, (-1, 0, 0), posts_y, CHORDS, 'X')
    else:
        # Fachadas laterales SW (X0) y NE (X1): celosia en K + mensulas en voladizo
        face_frame(bm, (WX0, WY0, 0), (0, 1, 0), LY, (-1, 0, 0), posts_y, CHORDS, 'K')
        face_frame(bm, (WX1, WY0, 0), (0, 1, 0), LY, (1, 0, 0), posts_y, CHORDS, 'K')
        u_d0, u_d1 = XD0 - 1.1 - WX0, XD1 + 1.1 - WX0
        door_posts = [0.0, u_d0 * 0.5, u_d0, u_d1, u_d1 + (LX - u_d1) * 0.5, LX]
        if door_side == 'SE':
            face_frame(bm, (WX0, WY0, 0), (1, 0, 0), LX, (0, -1, 0), door_posts, CHORDS, 'N', skip=(u_d0, u_d1))
            face_frame(bm, (WX0, WY1, 0), (1, 0, 0), LX, (0, 1, 0), posts_x, CHORDS, 'X')
        else:
            face_frame(bm, (WX0, WY1, 0), (1, 0, 0), LX, (0, 1, 0), door_posts, CHORDS, 'N', skip=(u_d0, u_d1))
            face_frame(bm, (WX0, WY0, 0), (1, 0, 0), LX, (0, -1, 0), posts_x, CHORDS, 'X')

    # Cordon perimetral superior bajo el mirador
    for (p0, p1) in [((WX0 - EXO_OFF, WY0 - EXO_OFF), (WX1 + EXO_OFF, WY0 - EXO_OFF)),
                     ((WX0 - EXO_OFF, WY0 - EXO_OFF), (WX0 - EXO_OFF, WY1 + EXO_OFF)),
                     ((WX1 + EXO_OFF, WY0 - EXO_OFF), (WX1 + EXO_OFF, WY1 + EXO_OFF)),
                     ((WX0 - EXO_OFF, WY1 + EXO_OFF), (WX1 + EXO_OFF, WY1 + EXO_OFF))]:
        bm_beam(bm, (p0[0], p0[1], Z_LNG0 - 0.1), (p1[0], p1[1], Z_LNG0 - 0.1), 0.7, 0.7)

    # Barandillas de galeria en las puntas de las mensulas
    if door_on_x:
        for sy, yw in ((-1, WY0), (1, WY1)):
            yr = yw + sy * ARM
            for z in CHORDS:
                bm_beam(bm, (WX0 - 0.2, yr, z), (WX1 + 0.2, yr, z), 0.4, 0.5)
                bm_beam(bm, (WX0 - 0.2, yr, z + 1.1), (WX1 + 0.2, yr, z + 1.1), 0.08, 0.08)
                bm_beam(bm, (WX0, yw + sy * ARM * 0.5, z - 0.05), (WX1, yw + sy * ARM * 0.5, z - 0.05), 0.25, 0.3)
    else:
        for sx, xw in ((-1, WX0), (1, WX1)):
            xr = xw + sx * ARM
            for z in CHORDS:
                bm_beam(bm, (xr, WY0 - 0.2, z), (xr, WY1 + 0.2, z), 0.4, 0.5)
                bm_beam(bm, (xr, WY0 - 0.2, z + 1.1), (xr, WY1 + 0.2, z + 1.1), 0.08, 0.08)
                bm_beam(bm, (xw + sx * ARM * 0.5, WY0, z - 0.05), (xw + sx * ARM * 0.5, WY1, z - 0.05), 0.25, 0.3)
    mesh_from_bm(f"{prefix}Exoesqueleto", bm, COLL, m_acero)

    # Instancias de mensulas en las dos fachadas laterales perpendiculares al porton
    i = 0
    if door_on_x:
        for z in CHORDS:
            for u in posts_x:
                x = WX0 + u
                instance(src_mensula, f"{prefix}Mensula_{i:02d}", (x, WY1, z), COLL, math.pi / 2); i += 1
                instance(src_mensula, f"{prefix}Mensula_{i:02d}", (x, WY0, z), COLL, -math.pi / 2); i += 1
    else:
        for z in CHORDS:
            for u in posts_y:
                y = WY0 + u
                instance(src_mensula, f"{prefix}Mensula_{i:02d}", (WX1, y, z), COLL, 0.0); i += 1
                instance(src_mensula, f"{prefix}Mensula_{i:02d}", (WX0, y, z), COLL, math.pi); i += 1

    # 4. CORONACION / MIRADOR SUPERIOR (76 - 81.5 m)
    bm = bmesh.new()
    bm_box(bm, (XC, YC, Z_LNG0 + 0.3), (LX + 0.3, LY + 0.3, 0.6))
    mesh_from_bm(f"{prefix}Lounge_Canto_Forjado", bm, COLL, m_zoc)
    box(f"{prefix}Losa_Cubierta", WX0 - 0.15, WX1 + 0.15, WY0 - 0.15, WY1 + 0.15, Z_LNG1, H_CORN, m_zoc, COLL)

    hg = Z_LNG1 - (Z_LNG0 + 0.6)
    zg = Z_LNG0 + 0.6
    if has_lounge:
        box(f"{prefix}Lounge_Pavimento", WX0 + 0.1, WX1 - 0.1, WY0 + 0.1, WY1 - 0.1, zg, zg + 0.05, m_suelo, COLL)
        box(f"{prefix}Lounge_Techo", WX0 + 0.1, WX1 - 0.1, WY0 + 0.1, WY1 - 0.1, Z_LNG1 - 0.05, Z_LNG1, m_techo, COLL)
        faces = [("SE", (WX0, WY0, zg), (1, 0, 0), LX), ("NE", (WX1, WY0, zg), (0, 1, 0), LY),
                 ("NW", (WX1, WY1, zg), (-1, 0, 0), LX), ("SW", (WX0, WY1, zg), (0, -1, 0), LY)]
        for tag, O, U, L in faces:
            plane_poly(f"{prefix}Lounge_Vidrio_" + tag, [(0, 0), (L, 0), (L, hg), (0, hg)], O, U, (0, 0, 1), m_vidrio, COLL)
        bm = bmesh.new()
        for tag, O, U, L in faces:
            O, U = Vector(O), Vector(U)
            n = int(round(L / 4.75))
            for k in range(1, n):
                p = O + U * (L * k / n)
                bm_box(bm, (p.x, p.y, zg + hg / 2), (0.22, 0.22, hg))
        mesh_from_bm(f"{prefix}Lounge_Montantes", bm, COLL, m_acero)
        box(f"{prefix}Lounge_Nucleo", XC - 6, XC + 6, WY0 + 12, WY0 + 20, zg, Z_LNG1 - 0.05, m_core, COLL)
        for k, (x, y) in enumerate([(XC - 9, WY0 + 6), (XC + 9, WY0 + 6), (XC - 9, WY1 - 9), (XC + 9, WY1 - 9)]):
            ld = bpy.data.lights.new(f"{prefix}Luz_Lounge_{k}", 'POINT')
            ld.energy = 900.0
            ld.color = (1.0, 0.78, 0.55)
            ld.shadow_soft_size = 1.5
            lo = bpy.data.objects.new(f"{prefix}Luz_Lounge_{k}", ld)
            lo.location = (x, y, Z_LNG1 - 0.8)
            COLL.objects.link(lo)
    elif has_mcc:
        # M0.6: MB1_Mission_Control_Center glazing band hollowing MB1_Coronacion_Chapa (Z = [76.60, 81.00])
        faces = [("SE", (WX0, WY0, zg), (1, 0, 0), LX), ("NE", (WX1, WY0, zg), (0, 1, 0), LY),
                 ("NW", (WX1, WY1, zg), (-1, 0, 0), LX), ("SW", (WX0, WY1, zg), (0, -1, 0), LY)]
        bm_gb = bmesh.new()
        for tag, O, U, L in faces:
            O, U = Vector(O), Vector(U)
            # Thin outer glazing perimeter strip (leaves MCC interior open)
            if abs(U.x) > 0.5:
                y_off = -0.10 if U.x > 0 else 0.10
                bm_box(bm_gb, (O.x + U.x * L * 0.5, O.y + y_off, zg + hg * 0.5), (L, 0.08, hg))
            else:
                x_off = 0.10 if U.y > 0 else -0.10
                bm_box(bm_gb, (O.x + x_off, O.y + U.y * L * 0.5, zg + hg * 0.5), (0.08, L, hg))
        mesh_from_bm(f"{prefix}MCC_Glazing_Band", bm_gb, COLL, m_vidrio)
        bm_m = bmesh.new()
        for tag, O, U, L in faces:
            O, U = Vector(O), Vector(U)
            n = int(round(L / 4.75))
            for k in range(n + 1):
                p = O + U * (L * k / n)
                bm_box(bm_m, (p.x, p.y, zg + hg / 2), (0.24, 0.24, hg))
        mesh_from_bm(f"{prefix}MCC_Glazing_Mullions", bm_m, COLL, m_acero)
    else:
        # Mega Bay 1 tiene coronacion de chapa lisa gris/clara (sin mirador acristalado, como se ve en la foto RGV)
        box(f"{prefix}Coronacion_Chapa", WX0, WX1, WY0, WY1, zg, Z_LNG1, m_caseta, COLL)

    # 5. CUBIERTA
    box(f"{prefix}Cubierta_Membrana", WX0 + 0.3, WX1 - 0.3, WY0 + 0.3, WY1 - 0.3, H_CORN, H_CORN + 0.05, m_cub, COLL)
    bm = bmesh.new()
    tp, hp = 0.3, 0.9
    for (a, b, c, d) in [(WX0 - 0.15, WX1 + 0.15, WY0 - 0.15, WY0 + tp - 0.15),
                         (WX0 - 0.15, WX1 + 0.15, WY1 - tp + 0.15, WY1 + 0.15),
                         (WX0 - 0.15, WX0 + tp - 0.15, WY0, WY1),
                         (WX1 - tp + 0.15, WX1 + 0.15, WY0, WY1)]:
        bm_box(bm, ((a + b) / 2, (c + d) / 2, H_CORN + hp / 2), (b - a, d - c, hp))
    mesh_from_bm(f"{prefix}Peto", bm, COLL, m_zoc)

    zc = H_CORN + 0.05
    for k, (x, y) in enumerate([(WX0 + 6, WY0 + 6), (WX1 - 6, WY0 + 6), (WX0 + 6, WY1 - 6), (WX1 - 6, WY1 - 6)]):
        instance(hsrc, f"{prefix}HVAC_{k}", (x, y, zc), COLL, 0.0)

    bm = bmesh.new()
    for (x, y) in [(WX0 + 0.4, WY0 + 0.4), (WX1 - 0.4, WY0 + 0.4), (WX0 + 0.4, WY1 - 0.4), (WX1 - 0.4, WY1 - 0.4)]:
        bm_cyl(bm, (x, y, H_CORN + 2.4), 0.18, 0.3, segs=12)
    mesh_from_bm(f"{prefix}Balizas", bm, COLL, m_baliza)


# ------------------------------------------------------------------ CONSTRUCCION DE MEGA BAY 2 Y MEGA BAY 1
# Mega Bay 2: mas hacia la derecha (en linea con la mitad NE de la Gigabay, X [-162, -122], Y [88.5, 126.5]),
# con mirador Starbase Lounge y portón orientado hacia la Gigabay (door_side='SE', mirando a -Y)
build_megabay("MB_", -162.0, -122.0, 88.5, 126.5, door_side='SE', has_lounge=True)

# Mega Bay 1: un poco mas hacia atras y en linea con la Gigabay (X [-205, -167], Y [44.0, 84.0]),
# sin cambiar la orientacion (door_side='NE', portón mirando a +X), con Mission Control Center (M0.6)
build_megabay("MB1_", -205.0, -167.0, 44.0, 84.0, door_side='NE', has_lounge=False, has_mcc=True)

# ------------------------------------------------------------------ CAMARA
cam_coll = get_coll("SF_Camaras")
cd = bpy.data.cameras.new("SF_Cam_MegaBay")
cd.lens = 28.0
cd.clip_end = 3000.0
cam = bpy.data.objects.new("SF_Cam_MegaBay", cd)
cam_coll.objects.link(cam)
cam.location = (-35.0, -145.0, 225.0)
tgt = Vector((-145.0, 20.0, 42.0))
cam.rotation_euler = (tgt - cam.location).to_track_quat('-Z', 'Y').to_euler()

print("Mega Bay 1 y Mega Bay 2 construidas:", len(COLL.objects), "objetos")
