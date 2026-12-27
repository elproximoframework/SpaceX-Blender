# -*- coding: utf-8 -*-
"""Gigabay de Starbase (Mega Bay 3): monolito negro de integracion vertical.
Planta 82 m (X) x 78 m (Y), cornisa 116 m, peto/equipos hasta ~119.5 m.
Situada en X [-215, -133], Y [-72, 6]:
- Alineada en linea con la fachada frontal SE de la Starfactory (Y = -72, junto a la Highway 4).
- Separada 8 m del muro SW de la Starfactory (X = -125).
Dos ranuras verticales de puerta (22 x 97 m) en la fachada SE (Y = -72, hacia la Highway 4).
Franja horizontal alta rehundida (102.5-105.5 m) con estructura vista y remate superior saliente.
Coleccion: SF_Gigabay   Prefijo: GB_
"""
import os
exec(open(os.path.join(SF_DIR, "sf_common.py"), encoding="utf-8").read())

COLL = clear_coll("SF_Gigabay")
for n in ("SF_Cam_Gigabay",):
    o = bpy.data.objects.get(n)
    if o:
        bpy.data.objects.remove(o, do_unlink=True)
    c = bpy.data.cameras.get(n)
    if c and c.users == 0:
        bpy.data.cameras.remove(c)

# ------------------------------------------------------------------ PARAMETROS
X0, X1, Y0, Y1 = -215.0, -133.0, -72.0, 6.0
Z0 = -0.05
H_CORN = 116.0                      # cornisa (losa de cubierta)
Z_B0, Z_B1 = 102.5, 105.5           # franja alta rehundida
BREC = 1.8                          # profundidad del rehundido de la franja
CROWN_OUT = 0.35                    # vuelo del remate superior
DOOR_W, DOOR_H, REC = 22.0, 97.0, 4.5
PIER_END, PIER_MID = 11.0, 16.0
DOORS = [(X0 + PIER_END, X0 + PIER_END + DOOR_W),
         (X0 + PIER_END + DOOR_W + PIER_MID, X0 + PIER_END + 2 * DOOR_W + PIER_MID)]
YR = Y0 + REC                       # plano del fondo de las ranuras
XC, YC = (X0 + X1) / 2, (Y0 + Y1) / 2
LX, LY = X1 - X0, Y1 - Y0

# ------------------------------------------------------------------ MATERIALES
m_panel = mat_banded("GB_Panel_Negro", "#121417", "#25282C", period=7.25, width=0.14, axis='Z', rough=0.74, metal=0.06)
add_ribs(m_panel, axes='XY', period=1.2, strength=0.05)
m_crown = mat_banded("GB_Panel_Remate", "#16191C", "#272A2E", period=5.25, width=0.14, axis='Z', rough=0.7, metal=0.1)
m_band = mat_curtain_glass("GB_Franja_Vidrio", "#0D1117", su=4.1, sv=3.0, fw=0.12, refl=0.35,
                           frame='#1A1D21', transp_col='#20262C')
m_inner = mat_basic("GB_Interior_Oscuro", "#0B0C0E", rough=0.9)
m_acero = mat_basic("GB_Acero_Grafito", "#2F343B", rough=0.55, metal=0.55)
m_acero_cl = mat_basic("GB_Acero_Claro", "#8E959D", rough=0.45, metal=0.6)
m_remate = mat_basic("GB_Remate_Aluminio", "#2E3237", rough=0.45, metal=0.5)
m_porton = mat_banded("GB_Porton", "#1B1E22", "#101214", period=1.25, width=0.16, axis='Z', rough=0.6, metal=0.25)
m_zoc = mat_basic("GB_Zocalo_Hormigon", "#9EA2A5", rough=0.85)
m_losa = mat_basic("GB_Losa_Hormigon", "#A9A9A4", rough=0.9)
m_cub = mat_basic("GB_Cubierta", "#5A5F66", rough=0.75)
m_caseta = mat_basic("GB_Caseton", "#2A2D32", rough=0.5, metal=0.4)
add_ribs(m_caseta, axes='XY', period=0.35, strength=0.2)
m_hvac = mat_basic("GB_HVAC", "#C2C8CF", rough=0.45, metal=0.5)
m_fan = mat_basic("GB_Ventilador", "#202326", rough=0.4, metal=0.6)
m_baliza = mat_basic("GB_Baliza", "#FF2A1A", rough=0.3, emit="#FF2A1A", estr=8.0)
m_pdoor = mat_basic("GB_Puerta_Peatonal", "#2E3238", rough=0.45, metal=0.5)

# ------------------------------------------------------------------ 0. LOSAS DE HORMIGON (delantal hacia Highway 4)
bm = bmesh.new()
# delantal SE entre la fachada de puertas (Y = -72) y la Highway 4 (Y = -88)
bm_box(bm, ((X0 - 8.0 + X_SW) / 2, (-88.0 + Y0) / 2, -0.17), ((X_SW - (X0 - 8.0)), 16.0, 0.34))
mesh_from_bm("GB_Losa_Exterior", bm, COLL, m_losa)

# juntas de dilatacion pintadas en el delantal (cada 6 m)
bm = bmesh.new()
x = X0 - 6.0
while x < X_SW:
    bm_box(bm, (x, -80.0, 0.005), (0.08, 16.0, 0.01))
    x += 6.0
for y in (-84.0, -76.0):
    bm_box(bm, ((X0 - 8.0 + X_SW) / 2, y, 0.005), ((X_SW - (X0 - 8.0)), 0.08, 0.01))
mesh_from_bm("GB_Losa_Juntas", bm, COLL, mat_basic("GB_Junta_Losa", "#6F706C", rough=0.9))

# guia de rodadura SPMT pintada desde cada puerta hacia la carretera
bm = bmesh.new()
for (a, b) in DOORS:
    for xx in (a + 1.0, b - 1.0):
        bm_box(bm, (xx, (-88.0 + Y0) / 2, 0.01), (0.25, Y0 + 88.0, 0.02))
mesh_from_bm("GB_Marcas_SPMT", bm, COLL, mat_basic("GB_Pintura_Amarilla", "#D8B23A", rough=0.6))

# ------------------------------------------------------------------ 1. VOLUMEN Y CERRAMIENTO
box("GB_Volumen_Principal", X0, X1, YR, Y1, Z0, Z_B0, m_panel, COLL)
xs = [X0, DOORS[0][0], DOORS[0][1], DOORS[1][0], DOORS[1][1], X1]
for k, (a, b) in enumerate([(xs[0], xs[1]), (xs[2], xs[3]), (xs[4], xs[5])]):
    box("GB_Machon_SE_%d" % k, a, b, Y0, YR, Z0, Z_B0, m_panel, COLL)
for k, (a, b) in enumerate(DOORS):
    box("GB_Dintel_%d" % k, a, b, Y0, YR, DOOR_H, Z_B0, m_panel, COLL)
box("GB_Franja_Nucleo", X0 + BREC, X1 - BREC, Y0 + BREC, Y1 - BREC, Z_B0, Z_B1, m_inner, COLL)
box("GB_Remate_Superior", X0 - CROWN_OUT, X1 + CROWN_OUT, Y0 - CROWN_OUT, Y1 + CROWN_OUT, Z_B1, H_CORN, m_crown, COLL)

# vidrio de la franja (plano interior)
hb = Z_B1 - Z_B0
fr = [("SE", (X0 + BREC, Y0 + BREC - 0.02, Z_B0), (1, 0, 0), LX - 2 * BREC),
      ("NE", (X1 - BREC + 0.02, Y0 + BREC, Z_B0), (0, 1, 0), LY - 2 * BREC),
      ("NW", (X1 - BREC, Y1 - BREC + 0.02, Z_B0), (-1, 0, 0), LX - 2 * BREC),
      ("SW", (X0 + BREC - 0.02, Y1 - BREC, Z_B0), (0, -1, 0), LY - 2 * BREC)]
for tag, O, U, L in fr:
    plane_poly("GB_Franja_Vidrio_" + tag, [(0, 0), (L, 0), (L, hb), (0, hb)], O, U, (0, 0, 1), m_band, COLL)

# estructura vista en la franja: montantes, cruces y cordones
bm = bmesh.new()
inset = 0.6
ring = [((X0 + inset, Y0 + inset), (X1 - inset, Y0 + inset)), ((X1 - inset, Y0 + inset), (X1 - inset, Y1 - inset)),
        ((X1 - inset, Y1 - inset), (X0 + inset, Y1 - inset)), ((X0 + inset, Y1 - inset), (X0 + inset, Y0 + inset))]
for (p0, p1) in ring:
    a, b = Vector((p0[0], p0[1], 0)), Vector((p1[0], p1[1], 0))
    L = (b - a).length
    n = max(2, int(round(L / 4.1)))
    for zc in (Z_B0 + 0.35, Z_B1 - 0.35):
        bm_beam(bm, a + Vector((0, 0, zc)), b + Vector((0, 0, zc)), 0.45, 0.6)
    for k in range(n + 1):
        p = a.lerp(b, k / n)
        bm_beam(bm, (p.x, p.y, Z_B0), (p.x, p.y, Z_B1), 0.42, 0.42)
        if k < n:
            q = a.lerp(b, (k + 1) / n)
            bm_beam(bm, (p.x, p.y, Z_B0 + 0.6), (q.x, q.y, Z_B1 - 0.6), 0.16, 0.16)
            bm_beam(bm, (q.x, q.y, Z_B0 + 0.6), (p.x, p.y, Z_B1 - 0.6), 0.16, 0.16)
for y in (Y0 + 14, YC, Y1 - 14):
    bm_box(bm, (XC, y, Z_B1 - 2.0), (LX - 2 * BREC - 0.4, 0.8, 4.0))
mesh_from_bm("GB_Franja_Estructura", bm, COLL, m_acero)

# remates de aluminio: esquinas, bordes de franja, peto y jambas de las ranuras
bm = bmesh.new()
t = 0.12
for (x, y) in [(X0, Y0), (X1, Y0), (X0, Y1), (X1, Y1)]:
    sx = -1 if x == X0 else 1
    sy = -1 if y == Y0 else 1
    bm_box(bm, (x + sx * t / 2, y - sy * 0.4, (Z0 + Z_B0) / 2), (t, 0.8, Z_B0 - Z0))
    bm_box(bm, (x - sx * 0.4, y + sy * t / 2, (Z0 + Z_B0) / 2), (0.8, t, Z_B0 - Z0))
    xo, yo = x + sx * CROWN_OUT, y + sy * CROWN_OUT
    bm_box(bm, (xo + sx * t / 2, yo - sy * 0.4, (Z_B1 + H_CORN) / 2), (t, 0.8, H_CORN - Z_B1))
    bm_box(bm, (xo - sx * 0.4, yo + sy * t / 2, (Z_B1 + H_CORN) / 2), (0.8, t, H_CORN - Z_B1))
for z, o in ((Z_B0 + 0.08, 0.15), (Z_B1 - 0.08, CROWN_OUT + 0.1)):
    bm_box(bm, (XC, Y0 - o / 2 + 0.3, z), (LX + 2 * o, 0.6 + o, 0.16))
    bm_box(bm, (XC, Y1 + o / 2 - 0.3, z), (LX + 2 * o, 0.6 + o, 0.16))
    bm_box(bm, (X0 - o / 2 + 0.3, YC, z), (0.6 + o, LY + 2 * o, 0.16))
    bm_box(bm, (X1 + o / 2 - 0.3, YC, z), (0.6 + o, LY + 2 * o, 0.16))
for (a, b) in DOORS:
    for xx, s in ((a, 1), (b, -1)):
        bm_box(bm, (xx + s * 0.06, Y0 + REC / 2, (Z0 + DOOR_H) / 2), (0.12, REC, DOOR_H - Z0))
        bm_box(bm, (xx, Y0 - 0.06, (Z0 + DOOR_H) / 2), (0.5, 0.12, DOOR_H - Z0))
    bm_box(bm, ((a + b) / 2, Y0 + REC / 2, DOOR_H - 0.06), (b - a, REC, 0.12))
    bm_box(bm, ((a + b) / 2, Y0 - 0.06, DOOR_H), (b - a + 0.5, 0.12, 0.5))
mesh_from_bm("GB_Remates_Aluminio", bm, COLL, m_remate)

# zocalo de hormigon claro
bm = bmesh.new()
tz, hz = 0.2, 0.9
segs = [(X0 - tz, xs[1], Y0 - tz, Y0), (xs[2], xs[3], Y0 - tz, Y0), (xs[4], X1 + tz, Y0 - tz, Y0),
        (X0 - tz, X1 + tz, Y1, Y1 + tz), (X0 - tz, X0, Y0, Y1), (X1, X1 + tz, Y0, Y1)]
for (a, b, c, d) in segs:
    bm_box(bm, ((a + b) / 2, (c + d) / 2, Z0 + hz / 2), (b - a, d - c, hz))
mesh_from_bm("GB_Zocalo", bm, COLL, m_zoc)

bm = bmesh.new()
w = 2.5
for (a, b, c, d) in [(X0 - w, X1 + w, Y1, Y1 + w), (X0 - w, X0, Y0, Y1), (X1, X1 + w, Y0, Y1)]:
    bm_box(bm, ((a + b) / 2, (c + d) / 2, 0.06), (b - a, d - c, 0.16))
mesh_from_bm("GB_Acera", bm, COLL, m_zoc)

# ------------------------------------------------------------------ 2. RANURAS DE PUERTA (fachada SE)
TW, TD = 2.4, 3.0
bm = bmesh.new()
cs = [(-TW / 2, -TD / 2), (TW / 2, -TD / 2), (TW / 2, TD / 2), (-TW / 2, TD / 2)]
for (x, y) in cs:
    bm_beam(bm, (x, y, Z0), (x, y, DOOR_H), 0.32, 0.32)
z, k = 0.0, 0
step = 3.2
while z + step <= DOOR_H + 0.01:
    for i in range(4):
        a, b = cs[i], cs[(i + 1) % 4]
        bm_beam(bm, (a[0], a[1], z + step), (b[0], b[1], z + step), 0.18, 0.18)
        if k % 2 == 0:
            bm_beam(bm, (a[0], a[1], z), (b[0], b[1], z + step), 0.1, 0.1)
        else:
            bm_beam(bm, (b[0], b[1], z), (a[0], a[1], z + step), 0.1, 0.1)
    if k % 4 == 3:
        bm_box(bm, (0, 0, z + step + 0.12), (TW + 0.9, TD + 0.6, 0.12))
        bm_beam(bm, (-TW / 2 - 0.45, -TD / 2 - 0.3, z + step + 1.1), (TW / 2 + 0.45, -TD / 2 - 0.3, z + step + 1.1), 0.06, 0.06)
    z += step; k += 1
tsrc = mesh_from_bm("GB_Torre_Guia_SRC", bm, COLL, m_acero)
tsrc.hide_render = True
tsrc.hide_viewport = True
tsrc.location = (X0 - 300, 0, 0)

ti = 0
for di, (a, b) in enumerate(DOORS):
    xc = (a + b) / 2
    box("GB_Porton_%d" % di, a + 3.4, b - 3.4, YR - 0.35, YR - 0.05, Z0, DOOR_H - 3.2, m_porton, COLL)
    for xx in (a + TW / 2 + 0.25, b - TW / 2 - 0.25):
        instance(tsrc, "GB_Torre_Guia_%02d" % ti, (xx, YR - TD / 2 - 0.1, 0), COLL); ti += 1
    bm = bmesh.new()
    for xx in (a + TW + 0.75, b - TW - 0.75):
        bm_box(bm, (xx, YR - 0.9, (Z0 + DOOR_H) / 2), (0.55, 0.55, DOOR_H - Z0))
    mesh_from_bm("GB_Mastiles_Guia_%d" % di, bm, COLL, m_acero_cl)
    bm = bmesh.new()
    bm_box(bm, (xc, YR - 1.4, DOOR_H - 1.6), (DOOR_W - 0.4, 2.4, 3.2))
    zl = [Z0 + 0.4] + [9.6 * j for j in range(1, 10)] + [DOOR_H - 3.4]
    for zz in zl:
        bm_beam(bm, (a + TW + 0.5, YR - 1.9, zz), (b - TW - 0.5, YR - 1.9, zz), 0.35, 0.5)
    for za, zb in zip(zl[:-1], zl[1:]):
        bm_beam(bm, (a + TW + 0.5, YR - 1.9, za), (xc, YR - 1.9, zb), 0.14, 0.14)
        bm_beam(bm, (b - TW - 0.5, YR - 1.9, za), (xc, YR - 1.9, zb), 0.14, 0.14)
    bm_box(bm, (xc, YR - 0.6, Z0 + 0.12), (DOOR_W - 0.6, 0.6, 0.24))
    mesh_from_bm("GB_Marco_Porton_%d" % di, bm, COLL, m_acero)

# ------------------------------------------------------------------ 3. ACCESOS SECUNDARIOS EN PLANTA BAJA
bm = bmesh.new()
bmf = bmesh.new()
for y in (Y0 + 8, YC, Y1 - 8):
    bm_box(bm, (X1 + 0.06, y, 1.2), (0.12, 1.1, 2.4))
    bm_box(bmf, (X1 + 0.3, y, 2.75), (0.6, 2.2, 0.15))
    bm_box(bm, (X0 - 0.06, y, 1.2), (0.12, 1.1, 2.4))
    bm_box(bmf, (X0 - 0.3, y, 2.75), (0.6, 2.2, 0.15))
mesh_from_bm("GB_Puertas_Peatonales", bm, COLL, m_pdoor)
mesh_from_bm("GB_Tejadillos", bmf, COLL, m_remate)
pd = mat_banded("GB_Porton_Camion", "#3A3F46", "#2A2E33", period=0.6, width=0.08, axis='Z', rough=0.55, metal=0.3)
bm = bmesh.new()
bm_box(bm, (X1 + 0.08, YC - 20, 3.0), (0.16, 6.0, 6.0))
bm_box(bm, (X1 + 0.08, YC + 20, 3.0), (0.16, 6.0, 6.0))
bm_box(bm, (XC - 15, Y1 + 0.08, 3.5), (8.0, 0.16, 7.0))
bm_box(bm, (XC + 15, Y1 + 0.08, 3.5), (8.0, 0.16, 7.0))
mesh_from_bm("GB_Portones_Camion", bm, COLL, pd)

# ------------------------------------------------------------------ 4. CUBIERTA
zr = H_CORN
box("GB_Cubierta_Membrana", X0 + 0.2, X1 - 0.2, Y0 + 0.2, Y1 - 0.2, zr, zr + 0.05, m_cub, COLL)
bm = bmesh.new()
tp, hp = 0.4, 1.4
xa, xb, ya, yb = X0 - CROWN_OUT, X1 + CROWN_OUT, Y0 - CROWN_OUT, Y1 + CROWN_OUT
for (a, b, c, d) in [(xa, xb, ya, ya + tp), (xa, xb, yb - tp, yb), (xa, xa + tp, ya, yb), (xb - tp, xb, ya, yb)]:
    bm_box(bm, ((a + b) / 2, (c + d) / 2, zr + hp / 2), (b - a, d - c, hp))
mesh_from_bm("GB_Peto", bm, COLL, m_crown)
bm = bmesh.new()
for (a, b, c, d) in [(xa - 0.05, xb + 0.05, ya - 0.05, ya + tp + 0.05), (xa - 0.05, xb + 0.05, yb - tp - 0.05, yb + 0.05),
                     (xa - 0.05, xa + tp + 0.05, ya, yb), (xb - tp - 0.05, xb + 0.05, ya, yb)]:
    bm_box(bm, ((a + b) / 2, (c + d) / 2, zr + hp + 0.05), (b - a, d - c, 0.1))
mesh_from_bm("GB_Albardilla", bm, COLL, m_remate)
zc = zr + 0.05
for k, (a, b) in enumerate(DOORS):
    xc = (a + b) / 2
    box("GB_Caseton_Grua_%d" % k, xc - 8, xc + 8, Y0 + 6, Y0 + 20, zc, zr + 3.2, m_caseta, COLL)
    box("GB_Caseton_Grua_Remate_%d" % k, xc - 8.2, xc + 8.2, Y0 + 5.8, Y0 + 20.2, zr + 3.2, zr + 3.35, m_remate, COLL)
box("GB_Nucleo_Escalera_N", X1 - 14, X1 - 6, Y1 - 12, Y1 - 4, zc, zr + 3.8, m_caseta, COLL)
box("GB_Nucleo_Escalera_O", X0 + 6, X0 + 14, Y1 - 12, Y1 - 4, zc, zr + 3.8, m_caseta, COLL)

bm = bmesh.new()
bm_box(bm, (0, 0, 0.8), (6.0, 2.6, 1.6))
for k in (-1.5, 0, 1.5):
    bm_cyl(bm, (k * 1.3, 0, 1.62), 0.9, 0.08, segs=20)
bm_box(bm, (0, 0, 0.05), (6.2, 2.8, 0.1))
hsrc = mesh_from_bm("GB_HVAC_SRC", bm, COLL, [m_hvac])
hsrc.hide_render = True
hsrc.hide_viewport = True
hsrc.location = (X0 - 300, 20, 0)
k = 0
for x in (XC - 18, XC - 6, XC + 6, XC + 18):
    for y in (YC + 4, YC + 12):
        instance(hsrc, "GB_HVAC_%02d" % k, (x, y, zc), COLL); k += 1

bm = bmesh.new()
for x in (XC - 24, XC - 12, XC, XC + 12, XC + 24):
    for y in (Y1 - 20, Y0 + 30):
        bm_cyl(bm, (x, y, zc + 0.6), 0.7, 1.2, segs=16)
        bm_cyl(bm, (x, y, zc + 1.25), 0.95, 0.1, segs=16)
mesh_from_bm("GB_Extractores", bm, COLL, m_hvac)
bm = bmesh.new()
for x in (XC - 30, XC - 20, XC + 20, XC + 30):
    bm_box(bm, (x, YC - 6, zc + 0.5), (6.0, 3.0, 1.0))
mesh_from_bm("GB_Exutorios", bm, COLL, m_fan)

bm = bmesh.new()
bmb = bmesh.new()
for (x, y) in [(xa + 0.8, ya + 0.8), (xb - 0.8, ya + 0.8), (xa + 0.8, yb - 0.8), (xb - 0.8, yb - 0.8)]:
    bm_cyl(bm, (x, y, zr + 1.6), 0.08, 3.0, segs=8)
    bm_cyl(bmb, (x, y, zr + 3.25), 0.2, 0.35, segs=12)
bm_cyl(bm, (XC, YC, zr + 1.8), 0.1, 3.5, segs=8)
mesh_from_bm("GB_Mastiles", bm, COLL, m_acero_cl)
mesh_from_bm("GB_Balizas", bmb, COLL, m_baliza)

# ------------------------------------------------------------------ 5. CAMARA
cam_coll = get_coll("SF_Camaras")
cd = bpy.data.cameras.new("SF_Cam_Gigabay")
cd.lens = 24.0
cd.clip_end = 3000.0
cam = bpy.data.objects.new("SF_Cam_Gigabay", cd)
cam_coll.objects.link(cam)
cam.location = (-100.0, -215.0, 28.0)
tgt = Vector((-165.0, -15.0, 50.0))
cam.rotation_euler = (tgt - cam.location).to_track_quat('-Z', 'Y').to_euler()

print("Gigabay construida:", len(COLL.objects), "objetos")
