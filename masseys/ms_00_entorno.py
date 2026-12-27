# -*- coding: utf-8 -*-
"""Massey's Test Site - ENTORNO + EXPANSION (colecciones MS_Entorno y MS_Expansion).

Terreno y entorno de la peninsula de Massey's en coordenadas MAESTRAS (ver ms_common.py):
  - MS_Terreno: malla 2000 x 1900 m (celda 5 m) con alturas por campo de distancias (numpy):
      vegetacion de ribera (mezquite/ebano denso) a Z ~ -0.45, orillas en talud hasta -3.6,
      nivelacion suave en EAST_EXP_POLY (Z ~ -0.05) y excavacion de EAST_TRENCH_BOX (Z ~ -3.2).
  - MS_Agua: lamina del Rio Grande + resaca en herradura (Z = -2.5).
  - MS_Peninsula_Explanada: explanada de caliche/grava compactada (Z = -0.05) ampliada en su borde SE
      para incluir la parcela triangular (land swap). Lleva modificadores Boolean vivos para la
      trinchera de llamas (MS_Corte_Trinchera) y la balsa de retencion SW (MS_Corte_Balsa).
  - MS_Escollera, MS_Terraplen_Acceso, MS_Vegetacion (despejada en EAST_EXP_POLY + 6 m margen).
  - Nuevos elementos EP 155 en MS_Entorno:
      * Parche de Parcela Triangular SE (tierra oscura, cuna arena, ~16 calzos, cortina naranja)
      * Balsa de retencion SW junto al Static Fire
      * Nave/carpa blanca de techo arqueado (Norte) en NORTH_TENT_POS
      * Aparcamiento pavimentado O/NO en PARKING_POS (asfalto, plazas, zona NO PARKING roja/blanca)
  - Nueva subcoleccion MS_Expansion (hija directa de MASSEYS):
      * Explanada oeste compactada de EAST_EXP_POLY, franja deep soil mixing, tierra marron y valla
      * Zanja principal de suministros criogenicos en EAST_TRENCH_BOX (taludes, solera humeda,
        dos muros longitudinales de encofrado/hormigon, tablones y mangueras azules de achique)
"""
import os
import math
import random

if "MS_DIR" not in globals():
    MS_DIR = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(MS_DIR, "ms_common.py"), encoding="utf-8").read())

COLL = clear_coll("MS_Entorno")
CV = get_coll("MS_Vegetacion", "MS_Entorno")
CE = clear_coll("MS_Expansion")          # hija directa de MASSEYS
random.seed(7)


# ------------------------------------------------------------------ MATERIALES
m_veg = mat_noisy("MS_Vegetacion_Suelo", "#3C4A26", "#59643A", scale=0.035, rough=0.95, bump=0.6, bump_scale=0.6)
m_bank = mat_noisy("MS_Orilla_Limo", "#7A6B52", "#5A5040", scale=0.08, rough=0.9, bump=0.3)


def mat_caliche(name):
    """Caliche/grava compactada de Boca Chica: tono arenoso con manchas grandes y medias,
    rodadas oscuras de maquinaria (bandas de Wave distorsionadas, enmascaradas) y grano fino."""
    m = new_mat(name); nt = m.node_tree; b = bsdf(m)
    geo = nt.nodes.new('ShaderNodeNewGeometry'); P = geo.outputs['Position']
    n1 = _noise(nt, P, 0.012, 5.0, 0.55)
    col = _mix_rgb(nt, _ramp_fac(nt, n1.outputs['Fac'], 0.38, 0.66), "#B9A887", "#A08C69")
    n2 = _noise(nt, P, 0.09, 6.0, 0.62)
    col = _mix_rgb(nt, _math(nt, 'MULTIPLY', _ramp_fac(nt, n2.outputs['Fac'], 0.55, 0.75), v1=0.55), col, "#8E7A5B")
    n3 = _noise(nt, P, 0.05, 3.0, 0.5)
    col = _mix_rgb(nt, _math(nt, 'MULTIPLY', _ramp_fac(nt, n3.outputs['Fac'], 0.62, 0.78), v1=0.5), col, "#CBBEA2")
    tr = None
    for ax, rot in (('X', 0.0), ('Y', 1.5708)):
        mp = nt.nodes.new('ShaderNodeMapping'); mp.inputs['Rotation'].default_value = (0, 0, rot + 0.12)
        nt.links.new(P, mp.inputs['Vector'])
        wv = nt.nodes.new('ShaderNodeTexWave')
        wv.inputs['Scale'].default_value = 0.07
        wv.inputs['Distortion'].default_value = 2.5
        wv.inputs['Detail'].default_value = 1.0
        nt.links.new(mp.outputs['Vector'], wv.inputs['Vector'])
        band = _ramp_fac(nt, wv.outputs['Fac'], 0.9, 0.985)
        msk = _ramp_fac(nt, _noise(nt, P, 0.008 if ax == 'X' else 0.011, 2.0, 0.5).outputs['Fac'], 0.63, 0.7)
        t_ = _math(nt, 'MULTIPLY', band, msk)
        tr = t_ if tr is None else _math(nt, 'MAXIMUM', tr, t_)
    col = _mix_rgb(nt, _math(nt, 'MULTIPLY', tr, v1=0.18), col, "#7D6B50")
    nt.links.new(col, b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = 0.94
    n4 = _noise(nt, P, 6.0, 8.0, 0.75)
    bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.35
    bp.inputs['Distance'].default_value = 0.05
    nt.links.new(n4.outputs['Fac'], bp.inputs['Height'])
    nt.links.new(bp.outputs['Normal'], b.inputs['Normal'])
    m.diffuse_color = hex2lin("#AE9C7B")
    return m


m_pad = mat_caliche("MS_Caliche_Explanada")
m_rip = mat_noisy("MS_Escollera_RipRap", "#7C7569", "#58524A", scale=1.6, rough=0.95, bump=1.0, bump_scale=1.2, lo=0.3, hi=0.7)
m_road = mat_noisy("MS_Terraplen_Grava", "#BDB4A0", "#A39A86", scale=0.2, rough=0.95, bump=0.3)
m_water = mat_water("MS_Agua_RioGrande", "#4F5A45")
m_bush = mat_noisy("MS_Copa_Mezquite", "#34431F", "#55602F", scale=0.4, rough=0.95, bump=0.8, bump_scale=3.0)
m_bush2 = mat_noisy("MS_Copa_Ebano", "#2A3819", "#45512A", scale=0.5, rough=0.95, bump=0.8, bump_scale=3.0)

# Materiales EP 155 (parcela triangular, balsa, carpa norte, parking, expansion Este)
m_soil_dark = mat_noisy("MS_Tierra_Oscura", "#4E3E2E", "#33271C", scale=0.14, rough=0.95, bump=0.45, bump_scale=2.2)
m_sand_light = mat_noisy("MS_Arena_Compactada", "#CCBFA4", "#B3A285", scale=0.12, rough=0.92, bump=0.28, bump_scale=3.0)
m_wood = mat_noisy("MS_Madera_Calzos", "#856B4E", "#5E4933", scale=0.8, rough=0.88, bump=0.35, bump_scale=6.0)
m_boom_orange = mat_basic("MS_Barrera_Naranja", "#E8580C", rough=0.48, metal=0.05)
m_liner = mat_noisy("MS_Balsa_Liner", "#5A6268", "#434A50", scale=0.25, rough=0.72, bump=0.18, bump_scale=3.0)
m_pond_water = mat_water("MS_Agua_Balsa", "#3C4C4B")
m_conc_curb = mat_concrete("MS_Hormigon_Borde", "#B0ACA4", "#969188", period=4.0, jw=0.04, rough=0.86, world=True)
m_tent_white = mat_noisy("MS_Carpa_Blanca_Lona", "#EDEFF2", "#DCE0E5", scale=0.35, rough=0.58, bump=0.08, bump_scale=2.0)
m_tent_trim = mat_basic("MS_Carpa_Acero_Gris", "#484D54", rough=0.45, metal=0.65)
m_asphalt = mat_noisy("MS_Asfalto_Parking", "#2F3237", "#3D4148", scale=0.22, rough=0.84, bump=0.22, bump_scale=5.0)
m_line_white = mat_basic("MS_Pintura_Blanca", "#EAECEF", rough=0.65)
m_line_red = mat_basic("MS_Pintura_Roja", "#B82824", rough=0.65)
m_exp_caliche = mat_noisy("MS_Exp_Caliche_Claro", "#CBC6BC", "#B6B0A4", scale=0.08, rough=0.92, bump=0.25, bump_scale=2.5)
m_exp_dsm = mat_noisy("MS_Exp_DeepSoilMix", "#36383D", "#4D5057", scale=0.16, rough=0.68, bump=0.35, bump_scale=3.5)
m_exp_wet_conc = mat_concrete("MS_Exp_Solera_Humeda", "#5B5850", "#45423C", period=4.0, jw=0.03, rough=0.42, world=True)
m_fence_post = mat_basic("MS_Valla_Poste", "#4A4F55", rough=0.55, metal=0.7)
m_flag_yellow = mat_basic("MS_Banderin_Amarillo", "#F0C419", rough=0.52)
m_hose_blue = mat_basic("MS_Manguera_Achique_Azul", "#1B66C2", rough=0.42, metal=0.05)


# ------------------------------------------------------------------ TERRENO (numpy)
X0, X1, Y0, Y1, CELL = -1000.0, 1000.0, -1000.0, 900.0, 5.0
nx = int((X1 - X0) / CELL) + 1
ny = int((Y1 - Y0) / CELL) + 1
xs = np.linspace(X0, X1, nx); ys = np.linspace(Y0, Y1, ny)
GX, GY = np.meshgrid(xs, ys)
P = np.column_stack([GX.ravel(), GY.ravel()])

dw = water_signed(P)
ins = np_inside(P, PENINSULA)
dpen = np_poly_dist(P, PENINSULA)
z_land = -0.45 + 0.18 * np.sin(P[:, 0] / 37.0) * np.cos(P[:, 1] / 29.0) + 0.1 * np.sin(P[:, 0] / 11.0 + P[:, 1] / 13.0)
t = np.clip((dw + 5.0) / 9.0, 0.0, 1.0); t = t * t * (3 - 2 * t)
Z = -3.6 + (z_land + 3.6) * t
band = (~ins) & (dpen < 7.0)
Z = np.where(band, np.where(dw < 10.0, np.minimum(Z, -3.4), np.minimum(Z, -0.8)), Z)
Z = np.where(ins, -1.6, Z)

# Hueco bajo la trinchera de llamas del Static Fire (local X +-6.35, Y -40..+6.6) -> maestras
tx0, tx1 = MSF_OFFSET.x - 6.35 - 5.0, MSF_OFFSET.x + 6.35 + 5.0
ty0, ty1 = MSF_OFFSET.y - 40.0 - 5.0, MSF_OFFSET.y + 6.6 + 5.0
trench = (P[:, 0] > tx0) & (P[:, 0] < tx1) & (P[:, 1] > ty0) & (P[:, 1] < ty1)
Z = np.where(trench, -9.0, Z)

# Hueco bajo la balsa de retencion SW junto al Static Fire
BALSA_BOX = (-117.0, -98.0, -105.5, -89.5)
balsa_cut = (P[:, 0] > BALSA_BOX[0] - 1.5) & (P[:, 0] < BALSA_BOX[1] + 1.5) & (P[:, 1] > BALSA_BOX[2] - 1.5) & (P[:, 1] < BALSA_BOX[3] + 1.5)
Z = np.where(balsa_cut, -2.5, Z)

# Nivelacion/relleno suave dentro de EAST_EXP_POLY (Z ~ -0.05) + excavacion de EAST_TRENCH_BOX (Z ~ -3.2)
in_east = np_inside(P, EAST_EXP_POLY)
deast = np_poly_dist(P, EAST_EXP_POLY)
te = np.where(in_east, 1.0, np.clip(1.0 - deast / 7.0, 0.0, 1.0))
te = te * te * (3.0 - 2.0 * te)
te = np.where((~in_east) & (dw < 2.0), 0.0, te)
Z = np.where(te > 0.0, Z + (-0.05 - Z) * te, Z)

ex0, ex1, ey0, ey1 = EAST_TRENCH_BOX
d_etr = np.minimum(np.minimum(P[:, 0] - ex0, ex1 - P[:, 0]), np.minimum(P[:, 1] - ey0, ey1 - P[:, 1]))
in_etrench = d_etr > 0.0
tr_t = np.clip(d_etr / 3.2, 0.0, 1.0)
tr_t = tr_t * tr_t * (3.0 - 2.0 * tr_t)
Z = np.where(in_etrench, -0.05 + (-3.25 - (-0.05)) * tr_t, Z)

verts = np.column_stack([P, Z])
ii = np.arange(nx * ny).reshape(ny, nx)
a = ii[:-1, :-1].ravel(); b = ii[:-1, 1:].ravel(); c = ii[1:, 1:].ravel(); d = ii[1:, :-1].ravel()
faces = np.column_stack([a, b, c, d])
me = bpy.data.meshes.new("MS_Terreno")
me.from_pydata(verts.tolist(), [], faces.tolist())
me.update()
zc = Z[faces].mean(axis=1)
ec = in_east[faces].all(axis=1)
mi = np.where((zc < -1.2) | ec, 1, 0).astype(np.int32)
me.polygons.foreach_set("material_index", mi)
ob_t = _obj("MS_Terreno", me, COLL, [m_veg, m_bank])


# ------------------------------------------------------------------ AGUA
box("MS_Agua", X0, X1, Y0, Y1, Z_WATER - 0.02, Z_WATER, m_water, COLL)

# Anillo lejano de llanura costera hasta el horizonte (15 km), rodeando la malla de terreno
RF = 15000.0
bm = bmesh.new()
inner = [bm.verts.new(p) for p in ((X0, Y0, -0.45), (X1, Y0, -0.45), (X1, Y1, -0.45), (X0, Y1, -0.45))]
outer = [bm.verts.new(p) for p in ((-RF, -RF, -0.6), (RF, -RF, -0.6), (RF, RF, -0.6), (-RF, RF, -0.6))]
for k in range(4):
    j = (k + 1) % 4
    bm.faces.new((inner[k], outer[k], outer[j], inner[j]))
mesh_from_bm("MS_Llanura_Horizonte", bm, COLL, m_veg)


# ------------------------------------------------------------------ EXPLANADA + ESCOLLERA
pen = PENINSULA
pad = plane_poly("MS_Peninsula_Explanada", pen, (0, 0, -0.05), (1, 0, 0), (0, 1, 0), m_pad, COLL,
                 depth=1.4, N=(0, 0, -1))
cut = box("MS_Corte_Trinchera", MSF_OFFSET.x - 6.35, MSF_OFFSET.x + 6.35, MSF_OFFSET.y - 40.0,
          MSF_OFFSET.y + 6.6, -3.0, 1.0, None, COLL)
cut.display_type = 'WIRE'; cut.hide_render = True; cut.hide_viewport = True

cut_balsa = box("MS_Corte_Balsa", -115.8, -99.2, -104.3, -90.7, -2.2, 1.0, None, COLL)
cut_balsa.display_type = 'WIRE'; cut_balsa.hide_render = True; cut_balsa.hide_viewport = True

cut_etrench = box("MS_Corte_Zanja_Este", ex0 + 0.5, ex1 - 0.5, ey0 + 0.5, ey1 - 0.5, -3.6, 1.0, None, COLL)
cut_etrench.display_type = 'WIRE'; cut_etrench.hide_render = True; cut_etrench.hide_viewport = True

for tgt, mname, cobj in (
    (pad, "Hueco_Trinchera", cut),
    (bpy.data.objects["MS_Agua"], "Hueco_Trinchera", cut),
    (pad, "Hueco_Balsa", cut_balsa),
    (bpy.data.objects["MS_Agua"], "Hueco_Zanja_Este", cut_etrench),
):
    mod = tgt.modifiers.new(mname, 'BOOLEAN')
    mod.operation = 'DIFFERENCE'; mod.object = cobj
    try:
        mod.solver = 'EXACT'
    except Exception:
        pass


def resample(poly, step):
    out = []
    n = len(poly)
    for i in range(n):
        p0 = Vector(poly[i]); p1 = Vector(poly[(i + 1) % n])
        k = max(1, int((p1 - p0).length / step))
        for j in range(k):
            q = p0.lerp(p1, j / k)
            out.append((q.x, q.y))
    return out


pr = resample(pen, 3.0)
po = offset_poly(pr, 5.5)
dwo = water_signed(np.array(po))
t_rip = np.clip((dwo - 4.0) / 8.0, 0.0, 1.0)
t_rip = t_rip * t_rip * (3.0 - 2.0 * t_rip)
bm = bmesh.new()
vi = [bm.verts.new((x, y, -0.05)) for (x, y) in pr]
vo = [bm.verts.new((x, y, float(-3.0 + (-0.55 - (-3.0)) * t_rip[k]))) for k, (x, y) in enumerate(po)]
n = len(pr)
for k in range(n):
    j = (k + 1) % n
    bm.faces.new((vi[k], vo[k], vo[j], vi[j]))
mesh_from_bm("MS_Escollera", bm, COLL, m_rip)

bm = bmesh.new()
bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.6)
for v in bm.verts:
    v.co.x *= random.uniform(0.8, 1.3); v.co.z *= 0.6
rock = mesh_from_bm("MS_Roca_Src", bm, COLL, m_rip)
rock.hide_render = True; rock.hide_viewport = True
kk = 0
for k in range(0, n, 2):
    if dwo[k] < 8.0:
        p = Vector(pr[k]).lerp(Vector(po[k]), random.uniform(0.55, 0.95))
        instance(rock, "MS_Roca_%03d" % kk, (p.x, p.y, -2.3 + random.uniform(-0.2, 0.3)), COLL,
                 rot_z=random.uniform(0, 6.28), scale=random.uniform(0.7, 1.6))
        kk += 1


# ------------------------------------------------------------------ TERRAPLEN DE ACCESO (Massey Way)
road = [px2m(*q) for q in [(1005, 152), (960, 60), (905, -50), (860, -300), (830, -700), (810, -1000)]]
bm = bmesh.new()
sec = [(-12.0, -3.4), (-5.5, 0.0), (5.5, 0.0), (12.0, -3.4)]
rings = []
for i, p in enumerate(road):
    p = Vector(p)
    tdir = (Vector(road[min(i + 1, len(road) - 1)]) - Vector(road[max(i - 1, 0)])).normalized()
    nrm = Vector((tdir.y, -tdir.x))
    zz = 0.0 if i < 3 else -0.25
    rings.append([bm.verts.new((p.x + nrm.x * s, p.y + nrm.y * s, zz + h)) for (s, h) in sec])
for r0, r1 in zip(rings[:-1], rings[1:]):
    for k in range(3):
        bm.faces.new((r0[k], r0[k + 1], r1[k + 1], r1[k]))
mesh_from_bm("MS_Terraplen_Acceso", bm, COLL, m_road)


# ------------------------------------------------------------------ VEGETACION DE RIBERA (despejada en EAST_EXP_POLY + 6 m)
srcs = []
for k, (mm, sub) in enumerate(((m_bush, 2), (m_bush2, 2), (m_bush, 1))):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1.0)
    for v in bm.verts:
        f = random.uniform(0.82, 1.18)
        v.co *= f
        if v.co.z < -0.3:
            v.co.z = -0.3 + (v.co.z + 0.3) * 0.3
    o = mesh_from_bm("MS_Arbusto_Src_%d" % k, bm, CV, mm)
    o.hide_render = True; o.hide_viewport = True
    srcs.append(o)

cand = []
SFX, SFY = MSF_OFFSET.x, MSF_OFFSET.y
for i in range(16000):
    if i < 5000:
        x = SFX + random.uniform(-380, 380); y = SFY + random.uniform(-260, 330)
    else:
        x = random.uniform(-750, 750); y = random.uniform(-750, 700)
    cand.append((x, y))
C = np.array(cand)
okw = water_signed(C) > 3.0
okp = (~np_inside(C, PENINSULA)) & (np_poly_dist(C, PENINSULA) > 8.0)
okr = np_polyline_dist(C, road) > 14.0
oke = (~np_inside(C, EAST_EXP_POLY)) & (np_poly_dist(C, EAST_EXP_POLY) > 6.0)
sel = C[okw & okp & okr & oke]
for k, (x, y) in enumerate(sel[:8000]):
    s = random.uniform(2.2, 4.6)
    ob = instance(srcs[k % 3], "MS_Arbusto_%04d" % k, (x, y, -0.45 + s * 0.25), CV,
                  rot_z=random.uniform(0, 6.28), scale=s)
    ob.scale = (s * random.uniform(0.9, 1.3), s * random.uniform(0.9, 1.3), s * random.uniform(0.55, 0.85))


# ------------------------------------------------------------------ 1. PARCHE PARCELA TRIANGULAR SE (006_02m04s.jpg)
plane_poly("MS_Parcela_Triangular_Tierra", TRIANGLE_POLY, (0, 0, -0.03), (1, 0, 0), (0, 1, 0),
           m_soil_dark, COLL, depth=0.35, N=(0, 0, -1))

SAND_WEDGE = [(64.0, -98.0), (101.2, -47.2), (94.6, -86.0), (79.8, -117.5), (73.0, -126.5)]
plane_poly("MS_Parcela_Triangular_Arena", SAND_WEDGE, (0, 0, -0.015), (1, 0, 0), (0, 1, 0),
           m_sand_light, COLL, depth=0.15, N=(0, 0, -1))

# ~16 tableros/calzos de madera rectangulares al borde oeste del vertice este para rodar el tanque
bm = bmesh.new()
crib_pts = [
    (73.2, -108.0, 0.48), (75.5, -104.5, 0.45), (77.8, -100.8, 0.50), (80.0, -97.0, 0.47),
    (82.2, -93.0, 0.46), (84.4, -89.0, 0.48), (86.5, -84.8, 0.45), (88.4, -80.4, 0.42),
    (90.2, -75.8, 0.40), (92.0, -71.2, 0.38), (93.8, -66.5, 0.40), (95.4, -61.8, 0.36),
    (78.6, -105.2, 0.52), (82.8, -98.2, 0.48), (87.2, -90.4, 0.46), (91.4, -81.8, 0.42),
]
for idx, (cx, cy, ang) in enumerate(crib_pts):
    jitter = ((idx % 3) - 1) * 0.04
    bm_box(bm, (cx, cy, 0.065), (2.45, 1.15, 0.16), Matrix.Rotation(ang + jitter, 3, 'Z'))
mesh_from_bm("MS_Parcela_Triangular_Calzos", bm, COLL, m_wood)

# Barrera flotante naranja (turbidity curtain) en el agua bordeando la parcela
bm = bmesh.new()
curtain_segs = [
    [(12.0, -206.0), (40.0, -205.5), (68.0, -205.0), (84.0, -203.0)],
    [(103.5, -158.0), (107.0, -138.0), (114.0, -110.0), (123.5, -76.0), (132.5, -40.0)],
]
for line in curtain_segs:
    pts3 = [(x, y, Z_WATER + 0.05) for (x, y) in line]
    bm_pipe(bm, pts3, 0.18, segs=10, elbows=True)
    # Faldon sumergido y boyas flotantes cada ~2.6 m
    for a, b in zip(line[:-1], line[1:]):
        va, vb = Vector(a), Vector(b)
        L = (vb - va).length
        tdir = (vb - va).normalized()
        rz = math.atan2(tdir.y, tdir.x)
        mid = (va + vb) * 0.5
        bm_box(bm, (mid.x, mid.y, Z_WATER - 0.18), (L, 0.07, 0.44), Matrix.Rotation(rz, 3, 'Z'))
        n_fl = max(1, int(L / 2.6))
        for j in range(n_fl + 1):
            q = va.lerp(vb, j / max(1, n_fl))
            bm_cyl_dir(bm, (q.x - tdir.x * 0.55, q.y - tdir.y * 0.55, Z_WATER + 0.10),
                       (q.x + tdir.x * 0.55, q.y + tdir.y * 0.55, Z_WATER + 0.10), 0.28, segs=10)
mesh_from_bm("MS_Parcela_Triangular_Cortina_Turbidez", bm, COLL, m_boom_orange)


# ------------------------------------------------------------------ 2. BALSA DE RETENCION SW (009_02m29s.jpg)
bx0, bx1, by0, by1 = BALSA_BOX
bxi0, bxi1, byi0, byi1 = -115.8, -99.2, -104.3, -90.7
bxf0, bxf1, byf0, byf1 = -113.0, -102.0, -101.8, -93.2

bm = bmesh.new()
# Bordillo/berma perimetral alrededor de la cubeta
bm_box(bm, ((bx0 + bx1) / 2, (by0 + byi0) / 2, 0.08), (bx1 - bx0, byi0 - by0, 0.36))
bm_box(bm, ((bx0 + bx1) / 2, (byi1 + by1) / 2, 0.08), (bx1 - bx0, by1 - byi1, 0.36))
bm_box(bm, ((bx0 + bxi0) / 2, (byi0 + byi1) / 2, 0.08), (bxi0 - bx0, byi1 - byi0, 0.36))
bm_box(bm, ((bxi1 + bx1) / 2, (byi0 + byi1) / 2, 0.08), (bx1 - bxi1, byi1 - byi0, 0.36))
# Taludes revestidos + solera de la balsa
top_ring = [(bxi0, byi0, -0.05), (bxi1, byi0, -0.05), (bxi1, byi1, -0.05), (bxi0, byi1, -0.05)]
bot_ring = [(bxf0, byf0, -1.55), (bxf1, byf0, -1.55), (bxf1, byf1, -1.55), (bxf0, byf1, -1.55)]
vt = [bm.verts.new(p) for p in top_ring]
vb = [bm.verts.new(p) for p in bot_ring]
for k in range(4):
    j = (k + 1) % 4
    bm.faces.new((vt[k], vb[k], vb[j], vt[j]))
bm.faces.new((vb[0], vb[3], vb[2], vb[1]))
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
mesh_from_bm("MS_Balsa_Retencion_Cubeta", bm, COLL, m_liner)

box("MS_Balsa_Retencion_Agua", -114.4, -100.6, -103.1, -91.9, -0.82, -0.75, m_pond_water, COLL)
box("MS_Balsa_Retencion_Canal_Entrada", -98.5, -95.2, -100.5, -94.5, -0.14, 0.01, m_conc_curb, COLL)


# ------------------------------------------------------------------ 3. NAVE/CARPA BLANCA ARQUEADA NORTE (NORTH_TENT_POS)
NTX, NTY, NTZ = NORTH_TENT_POS
NT_ROT = Matrix.Rotation(math.radians(18.0), 3, 'Z')
NT_W, NT_L, NT_WALL_H, NT_PEAK_H = 18.0, 30.0, 4.2, 11.0


def _nt_pt(lx, ly, lz):
    p = NT_ROT @ Vector((lx, ly, lz))
    return (NTX + p.x, NTY + p.y, NTZ + p.z)


# Losa de hormigon bajo la carpa
bm = bmesh.new()
bm_box(bm, (NTX, NTY, -0.04), (19.6, 31.6, 0.24), NT_ROT)
mesh_from_bm("MS_Carpa_Norte_Losa", bm, COLL, m_conc_curb)

# Estructura arqueada multimaterial (0: lona blanca, 1: carpinteria/puertas acero gris)
bm = bmesh.new()
arch_profile = []
hw = NT_W * 0.5
n_arc = 14
arch_profile.append((-hw, 0.08))
for i in range(n_arc + 1):
    th = math.pi * (1.0 - i / n_arc)  # de pi (-hw) a 0 (+hw)
    ax = hw * math.cos(th)
    az = NT_WALL_H + (NT_PEAK_H - NT_WALL_H) * math.sin(th)
    arch_profile.append((ax, az))
arch_profile.append((hw, 0.08))

n_bays = 10
y_vals = [-NT_L * 0.5 + NT_L * i / n_bays for i in range(n_bays + 1)]
rings_nt = [[bm.verts.new(_nt_pt(px, yy, pz)) for (px, pz) in arch_profile] for yy in y_vals]
for r0, r1 in zip(rings_nt[:-1], rings_nt[1:]):
    for k in range(len(arch_profile) - 1):
        f = bm.faces.new((r0[k], r0[k + 1], r1[k + 1], r1[k]))
        f.material_index = 0
# Hastiales cerrados en ambos extremos
for end_i, r_end in ((0, rings_nt[0]), (1, rings_nt[-1])):
    verts_end = r_end if end_i == 0 else list(reversed(r_end))
    f = bm.faces.new(verts_end)
    f.material_index = 0
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

# Arcos/costillas tensoras exteriores sobre la lona + faldones y portones en hastiales
n0 = len(bm.faces)
for yy in y_vals:
    for p0, p1 in zip(arch_profile[:-1], arch_profile[1:]):
        q0 = _nt_pt(p0[0] * 1.006, yy, p0[1] + 0.03)
        q1 = _nt_pt(p1[0] * 1.006, yy, p1[1] + 0.03)
        bm_cyl_dir(bm, q0, q1, 0.08, segs=6)
bm.faces.ensure_lookup_table()
for fi in range(n0, len(bm.faces)):
    bm.faces[fi].material_index = 0

n1 = len(bm.faces)
for sy in (-1, 1):
    # Porton industrial central + dintel + puerta peatonal
    bm_box(bm, _nt_pt(0.0, sy * (NT_L * 0.5 + 0.06), 2.8), (6.4, 0.16, 5.4), NT_ROT)
    bm_box(bm, _nt_pt(5.2, sy * (NT_L * 0.5 + 0.06), 1.15), (1.1, 0.14, 2.2), NT_ROT)
# Zocalo metalico lateral y equipo HVAC lateral
for sx in (-1, 1):
    bm_box(bm, _nt_pt(sx * (hw + 0.04), 0.0, 0.28), (0.14, NT_L + 0.2, 0.42), NT_ROT)
bm_box(bm, _nt_pt(-hw - 1.1, -4.0, 1.0), (1.8, 3.2, 1.8), NT_ROT)
bm.faces.ensure_lookup_table()
for fi in range(n1, len(bm.faces)):
    bm.faces[fi].material_index = 1

mesh_from_bm("MS_Carpa_Norte_Nave", bm, COLL, [m_tent_white, m_tent_trim])


# ------------------------------------------------------------------ 4. APARCAMIENTO PAVIMENTADO O/NO (PARKING_POS, 073_01m53s.jpg)
PKX, PKY, PKZ = PARKING_POS
PK_W, PK_D = 45.0, 38.0
pkx0, pkx1 = PKX - PK_W * 0.5, PKX + PK_W * 0.5
pky0, pky1 = PKY - PK_D * 0.5, PKY + PK_D * 0.5

box("MS_Parking_Asfalto", pkx0, pkx1, pky0, pky1, -0.05, 0.01, m_asphalt, COLL)

# Bordillos de hormigon en lados O, N y E (dejando el frente sur abierto al corredor de transporte)
bm = bmesh.new()
bm_box(bm, (pkx0 + 0.15, PKY, 0.06), (0.3, PK_D, 0.12))
bm_box(bm, (pkx1 - 0.15, PKY, 0.06), (0.3, PK_D, 0.12))
bm_box(bm, (PKX, pky1 - 0.15, 0.06), (PK_W, 0.3, 0.12))
mesh_from_bm("MS_Parking_Bordillos", bm, COLL, m_conc_curb)

# Lineas blancas de plazas (3 filas de aparcamiento en paralelo con pasillos de circulacion)
bm = bmesh.new()
stall_w = 2.8
stall_d = 5.4
n_stalls = 14
xs_start = pkx0 + 2.8
# Fila norte (mirando al sur), fila central doble (mirando N y S)
for row_y, dir_s in ((pky1 - 1.0 - stall_d * 0.5, -1), (PKY + 3.2, 1), (PKY - 2.6, -1)):
    # linea de cabecera de fila
    bm_box(bm, (xs_start + (n_stalls - 1) * stall_w * 0.5, row_y + dir_s * (-stall_d * 0.5), 0.014),
           (n_stalls * stall_w, 0.12, 0.008))
    for i in range(n_stalls + 1):
        lx = xs_start + i * stall_w - stall_w * 0.5
        bm_box(bm, (lx, row_y, 0.014), (0.12, stall_d, 0.008), Matrix.Rotation(math.radians(12.0), 3, 'Z'))
mesh_from_bm("MS_Parking_Lineas_Blancas", bm, COLL, m_line_white)

# Zona rayada roja/blanca NO PARKING ON TRANSPORT DAYS en borde sur (073_01m53s.jpg)
bm = bmesh.new()
npx0, npx1 = pkx0 + 1.5, pkx1 - 1.5
npy0, npy1 = pky0 + 0.8, pky0 + 5.2
# Marco rojo longitudinal y barras diagonales rojas
for yy in (npy0, npy1):
    n0 = len(bm.faces)
    bm_box(bm, ((npx0 + npx1) * 0.5, yy, 0.016), (npx1 - npx0, 0.20, 0.008))
    bm.faces.ensure_lookup_table()
    for fi in range(n0, len(bm.faces)):
        bm.faces[fi].material_index = 0
for xx in (npx0, npx1):
    n0 = len(bm.faces)
    bm_box(bm, (xx, (npy0 + npy1) * 0.5, 0.016), (0.20, npy1 - npy0, 0.008))
    bm.faces.ensure_lookup_table()
    for fi in range(n0, len(bm.faces)):
        bm.faces[fi].material_index = 0

x_bar = npx0 + 1.8
while x_bar < npx1 - 1.4:
    n0 = len(bm.faces)
    bm_box(bm, (x_bar, (npy0 + npy1) * 0.5, 0.016), (0.28, 5.4, 0.008), Matrix.Rotation(math.radians(42.0), 3, 'Z'))
    bm.faces.ensure_lookup_table()
    for fi in range(n0, len(bm.faces)):
        bm.faces[fi].material_index = 0
    x_bar += 2.6

# Bloques/bandas blancas de señalizacion pintada en pavimento ("NO PARKING ON TRANSPORT DAYS")
for wx in (pkx0 + 9.0, PKX, pkx1 - 9.0):
    n0 = len(bm.faces)
    bm_box(bm, (wx, npy0 + 1.2, 0.017), (3.6, 0.42, 0.008))
    bm_box(bm, (wx, npy1 - 1.2, 0.017), (4.4, 0.42, 0.008))
    bm.faces.ensure_lookup_table()
    for fi in range(n0, len(bm.faces)):
        bm.faces[fi].material_index = 1
mesh_from_bm("MS_Parking_Zona_No_Parking", bm, COLL, [m_line_red, m_line_white])


# ------------------------------------------------------------------ 5. MS_Expansion (hija directa de MASSEYS, 015/016)
# Explanada oeste compactada (rodeando EAST_TRENCH_BOX sin solapamiento)
EXP_WEST_MAIN = [
    (168.0, -70.0),
    (170.0, -55.0),
    (182.0, 5.0),
    (205.0, 35.0),
    (218.0, 34.0),
    (218.0, -118.0),
    (186.0, -118.0),
    (186.0, -70.0),
]
EXP_WEST_RIM = [(168.0, -118.0), (168.0, -70.0), (172.0, -70.0), (172.0, -118.0)]
plane_poly("MS_Exp_Explanada_Oeste", EXP_WEST_MAIN, (0, 0, 0.04), (1, 0, 0), (0, 1, 0),
           m_exp_caliche, CE, depth=0.90, N=(0, 0, -1))
plane_poly("MS_Exp_Explanada_Oeste_Borde", EXP_WEST_RIM, (0, 0, 0.04), (1, 0, 0), (0, 1, 0),
           m_exp_caliche, CE, depth=0.90, N=(0, 0, -1))

# Franja longitudinal oscura de deep soil mixing (015_04m03s.jpg)
EXP_DSM = [(218.0, -135.0), (218.0, 34.0), (260.0, 31.5), (258.0, -138.0)]
EXP_DSM_S = [(186.0, -134.0), (186.0, -118.0), (218.0, -118.0), (218.0, -135.0)]
plane_poly("MS_Exp_DeepSoilMixing", EXP_DSM, (0, 0, 0.055), (1, 0, 0), (0, 1, 0),
           m_exp_dsm, CE, depth=0.90, N=(0, 0, -1))
plane_poly("MS_Exp_DeepSoilMixing_Sur", EXP_DSM_S, (0, 0, 0.050), (1, 0, 0), (0, 1, 0),
           m_exp_dsm, CE, depth=0.90, N=(0, 0, -1))

# Area excavada de tierra marron hacia el Rio Grande / Este
EXP_EAST_BROWN = [(258.0, -168.0), (258.0, 31.5), (315.0, 28.0), (310.0, -148.0)]
EXP_SOUTH_BROWN = [(168.0, -150.0), (168.0, -118.0), (186.0, -118.0), (186.0, -134.0), (258.0, -138.0), (258.0, -168.0), (195.0, -168.0)]
plane_poly("MS_Exp_Tierra_Excavada_Este", EXP_EAST_BROWN, (0, 0, 0.03), (1, 0, 0), (0, 1, 0),
           m_soil_dark, CE, depth=0.90, N=(0, 0, -1))
plane_poly("MS_Exp_Tierra_Excavada_Sur", EXP_SOUTH_BROWN, (0, 0, 0.03), (1, 0, 0), (0, 1, 0),
           m_soil_dark, CE, depth=0.90, N=(0, 0, -1))

# Valla / barrera perimetral de seguridad con banderines amarillos (015_04m03s.jpg, 017_04m44s.jpg)
bm = bmesh.new()
fence_pts = [
    (169.5, -118.0), (169.5, -70.0), (171.2, -52.0), (183.0, 4.0),
    (205.5, 33.5), (258.0, 30.2),
]
fence_pts_s = [(170.0, -121.0), (218.0, -124.0), (258.0, -138.0)]
for route in (fence_pts, fence_pts_s):
    for a, b in zip(route[:-1], route[1:]):
        va, vb = Vector(a), Vector(b)
        L = (vb - va).length
        n_seg = max(1, int(L / 4.0))
        # cable superior e intermedio
        n0 = len(bm.faces)
        bm_cyl_dir(bm, (va.x, va.y, 1.05), (vb.x, vb.y, 1.05), 0.025, segs=6)
        bm_cyl_dir(bm, (va.x, va.y, 0.58), (vb.x, vb.y, 0.58), 0.02, segs=6)
        bm.faces.ensure_lookup_table()
        for fi in range(n0, len(bm.faces)):
            bm.faces[fi].material_index = 0
        for j in range(n_seg + 1):
            q = va.lerp(vb, j / n_seg)
            n0 = len(bm.faces)
            bm_cyl_dir(bm, (q.x, q.y, -0.02), (q.x, q.y, 1.18), 0.04, segs=6)
            bm.faces.ensure_lookup_table()
            for fi in range(n0, len(bm.faces)):
                bm.faces[fi].material_index = 0
            if j < n_seg:
                qm = va.lerp(vb, (j + 0.5) / n_seg)
                ang = math.atan2(vb.y - va.y, vb.x - va.x)
                n1 = len(bm.faces)
                bm_box(bm, (qm.x, qm.y, 0.96), (0.36, 0.04, 0.26), Matrix.Rotation(ang, 3, 'Z'))
                bm.faces.ensure_lookup_table()
                for fi in range(n1, len(bm.faces)):
                    bm.faces[fi].material_index = 1
mesh_from_bm("MS_Exp_Valla_Seguridad", bm, CE, [m_fence_post, m_flag_yellow])


# ------------------------------------------------------------------ ZANJA CRIOGENICA ESTE (EAST_TRENCH_BOX, 016_04m22s.jpg)
zx0, zx1, zy0, zy1 = EAST_TRENCH_BOX
zxi0, zxi1, zyi0, zyi1 = zx0 + 3.0, zx1 - 3.0, zy0 + 3.0, zy1 - 3.0
Z_FLOOR = -3.05

# Taludes excavados en tierra marron
bm = bmesh.new()
t_top = [(zx0, zy0, 0.04), (zx1, zy0, 0.04), (zx1, zy1, 0.04), (zx0, zy1, 0.04)]
t_bot = [(zxi0, zyi0, Z_FLOOR), (zxi1, zyi0, Z_FLOOR), (zxi1, zyi1, Z_FLOOR), (zxi0, zyi1, Z_FLOOR)]
v_top = [bm.verts.new(p) for p in t_top]
v_bot = [bm.verts.new(p) for p in t_bot]
for k in range(4):
    j = (k + 1) % 4
    bm.faces.new((v_top[k], v_bot[k], v_bot[j], v_top[j]))
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
mesh_from_bm("MS_Exp_Zanja_Talud", bm, CE, m_soil_dark)

# Solera humeda de hormigon/tierra + charco de achique en extremo sur
box("MS_Exp_Zanja_Solera", zxi0, zxi1, zyi0, zyi1, Z_FLOOR - 0.15, Z_FLOOR + 0.08, m_exp_wet_conc, CE)
box("MS_Exp_Zanja_Charco_Sur", zxi0 + 0.4, zxi1 - 0.4, zyi0 + 0.5, zyi0 + 9.0, Z_FLOOR + 0.06, Z_FLOOR + 0.12, m_pond_water, CE)

# Dos muros longitudinales bajos de encofrado/hormigon + costillas de madera
bm = bmesh.new()
wy_len = (zyi1 - 1.2) - (zyi0 + 1.5)
wy_mid = 0.5 * ((zyi0 + 1.5) + (zyi1 - 1.2))
for wx, out_dir in ((176.85, -1.0), (181.15, 1.0)):
    n0 = len(bm.faces)
    bm_box(bm, (wx, wy_mid, Z_FLOOR + 0.42), (0.36, wy_len, 0.68))
    bm.faces.ensure_lookup_table()
    for fi in range(n0, len(bm.faces)):
        bm.faces[fi].material_index = 0
    # Estacas / costillas de encofrado cada 2.0 m por la cara exterior
    yy = zyi0 + 2.0
    while yy < zyi1 - 1.8:
        n1 = len(bm.faces)
        bm_box(bm, (wx + out_dir * 0.26, yy, Z_FLOOR + 0.42), (0.14, 0.12, 0.72))
        bm_beam(bm, (wx + out_dir * 0.28, yy, Z_FLOOR + 0.58), (wx + out_dir * 0.68, yy, Z_FLOOR + 0.08), 0.08)
        bm.faces.ensure_lookup_table()
        for fi in range(n1, len(bm.faces)):
            bm.faces[fi].material_index = 1
        yy += 2.0
mesh_from_bm("MS_Exp_Zanja_Muros_Encofrado", bm, CE, [m_conc_curb, m_wood])

# Tablones de madera acopiados dentro de la zanja y en el borde este (fuera de EAST_TRENCH_BOX, X>=186)
bm = bmesh.new()
for k in range(6):
    bm_box(bm, (180.0 + (k % 2) * 0.28, -83.5, Z_FLOOR + 0.16 + (k // 2) * 0.14), (0.22, 4.8, 0.10),
           Matrix.Rotation(0.04 * (k - 2), 3, 'Z'))
for k in range(5):
    bm_box(bm, (187.4 + (k % 2) * 0.26, -96.0, 0.09 + (k // 2) * 0.12), (0.22, 4.4, 0.10),
           Matrix.Rotation(0.08, 3, 'Z'))
mesh_from_bm("MS_Exp_Zanja_Tablones", bm, CE, m_wood)

# Bomba de achique y mangueras azules bombeando agua hacia el extremo sur/laguna (016_04m22s.jpg)
bm = bmesh.new()
n0 = len(bm.faces)
bm_box(bm, (178.9, zyi0 + 2.2, Z_FLOOR + 0.40), (1.1, 1.4, 0.65))
bm.faces.ensure_lookup_table()
for fi in range(n0, len(bm.faces)):
    bm.faces[fi].material_index = 0
n1 = len(bm.faces)


def _ground_z(gx, gy, fallback):
    ok, loc, _, _ = ob_t.ray_cast(Vector((gx, gy, 5.0)), Vector((0.0, 0.0, -1.0)))
    z_base = max(loc.z, Z_WATER - 0.10) if ok else fallback
    if point_in_poly(gx, gy, EXP_SOUTH_BROWN):
        z_base = max(z_base, 0.03)
    return z_base


_bank_xy = [(172.0, -119.5), (168.0, -120.4), (162.0, -121.5), (156.0, -122.5), (150.0, -123.5), (144.0, -124.2), (138.0, -124.8)]
_bank_z = [_ground_z(px, py, -0.4) + 0.12 for (px, py) in _bank_xy]
hose_routes = [
    [(178.6, zyi0 + 2.2, Z_FLOOR + 0.45), (175.8, zyi0 - 1.2, Z_FLOOR + 1.50), (174.5, -118.2, 0.16)]
    + [(px, py, pz) for (px, py), pz in zip(_bank_xy, _bank_z)]
    + [(135.5, -125.0, Z_WATER - 0.02)],
    [(179.2, zyi0 + 2.2, Z_FLOOR + 0.45), (176.4, zyi0 - 1.4, Z_FLOOR + 1.45), (175.1, -118.6, 0.16)]
    + [(px, py - 0.55, pz) for (px, py), pz in zip(_bank_xy, _bank_z)]
    + [(136.0, -125.6, Z_WATER - 0.02)],
]
for hpts in hose_routes:
    bm_pipe(bm, hpts, 0.085, segs=10, elbows=True)
bm.faces.ensure_lookup_table()
for fi in range(n1, len(bm.faces)):
    bm.faces[fi].material_index = 1
mesh_from_bm("MS_Exp_Zanja_Mangueras_Azules", bm, CE, [m_tent_trim, m_hose_blue])


# ------------------------------------------------------------------ CIELO + SOL (costa de Texas, tarde)
sc = bpy.context.scene
wd = sc.world or bpy.data.worlds.new("MS_World"); sc.world = wd
wd.use_nodes = True
wnt = wd.node_tree
for nd in list(wnt.nodes):
    wnt.nodes.remove(nd)
wo = wnt.nodes.new('ShaderNodeOutputWorld')
bg = wnt.nodes.new('ShaderNodeBackground')
sky = wnt.nodes.new('ShaderNodeTexSky')
types = [i.identifier for i in bpy.types.ShaderNodeTexSky.bl_rna.properties['sky_type'].enum_items]
for tname in ('MULTIPLE_SCATTERING', 'NISHITA', 'SINGLE_SCATTERING', 'HOSEK_WILKIE'):
    if tname in types:
        sky.sky_type = tname
        break
SUN_EL, SUN_AZ = 34.0, 235.0
try:
    sky.sun_elevation = math.radians(SUN_EL)
    sky.sun_rotation = math.radians(90.0 - SUN_AZ)
    sky.altitude = 10.0
    sky.air_density = 1.0
    sky.aerosol_density = 0.7
    sky.ozone_density = 1.2
except Exception as e:
    print("sky", e)
bg.inputs['Strength'].default_value = 0.3
wnt.links.new(sky.outputs[0], bg.inputs[0]); wnt.links.new(bg.outputs[0], wo.inputs[0])

sun_d = bpy.data.lights.new("MS_Sol", 'SUN'); sun_d.energy = 3.6; sun_d.angle = math.radians(0.6)
sun_d.color = (1.0, 0.96, 0.9)
sun = bpy.data.objects.new("MS_Sol", sun_d); COLL.objects.link(sun)
az = math.radians(SUN_AZ); el = math.radians(SUN_EL)
to_sun = Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)))
sun.rotation_euler = (-to_sun).to_track_quat('-Z', 'Y').to_euler()
sun.location = (MSF_OFFSET.x, MSF_OFFSET.y, 80)


# ------------------------------------------------------------------ RENDER
r = sc.render
r.resolution_x, r.resolution_y = 1920, 1080
try:
    sc.render.engine = 'BLENDER_EEVEE'
except TypeError as e:
    print(e)
for attr, val in (("use_raytracing", True), ("use_shadows", True), ("taa_render_samples", 48),
                  ("shadow_resolution_scale", 1.0)):
    try:
        setattr(sc.eevee, attr, val)
    except Exception:
        pass
vt = [i.identifier for i in bpy.types.ColorManagedViewSettings.bl_rna.properties['view_transform'].enum_items]
if 'AgX' in vt:
    sc.view_settings.view_transform = 'AgX'
sc.view_settings.exposure = -0.85
for lk in ("AgX - Medium High Contrast", "Medium High Contrast", "AgX - Punchy"):
    try:
        sc.view_settings.look = lk
        break
    except Exception:
        pass
sc.unit_settings.system = 'METRIC'; sc.unit_settings.scale_length = 1.0
print("MS_Entorno OK  terreno %d v, vegetacion %d, expansion %d objs" % (len(verts), min(len(sel), 8000), len(CE.all_objects)))
