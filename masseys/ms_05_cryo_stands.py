# -*- coding: utf-8 -*-
"""Massey's Test Site - CRYO STANDS + SUPER CRUSHER #2 (estado EP 155).
Coleccion: MS_CryoStands (subcolecciones MS_CR_*)   Prefijo de objetos y materiales: MCR_

Cambios EP 155:
  1. MS_CR_Soportes_Moviles (hija de MS_CryoStands, desactivada/oculta por defecto):
     aloja MCR_CS2_Pedestal y MCR_CS2_Pasarela_Mangueras (en el EP 155 estaban sobre SPMTs
     regresando desde Sanchez, 009_02m29s.jpg y 028_07m35s.jpg).
  2. MS_CR_SuperCrusher (reemplaza por completo el antiguo portico negro de 4 columnas):
     construye la obra real circular de 5 patas blancas centrada en SC_POS (72.5, 83.5, 0.0):
       - relleno perimetral de grava compactada, foso central con 15 cabezas de pilotes y
         anillo base almenado gris (012_03m14s.jpg)
       - 5 patas blancas del 1.er nivel (cada 72 deg) con encofrados de madera para lechada
       - anillo superior blanco perforado (O ~18.0 m ext., O ~14.2 m int., rasante ~5.8 m)
         con doble hilera de orificios de anclaje y uniones de soldadura entre 5 sectores
       - vallado perimetral amarillo/naranja (011_03m02s.jpg)
       - nueva losa rectangular GSE (11 x 12 m) en SC_GSE_PAD_POS (55.5, 86.5, 0.0) con marcas
         de rodadura/fraguado (013_03m29s.jpg)
       - zona de pre-ensamblaje nivel 2 en SC_LVL2_JIG_POS (68.0, 62.0, 0.0): 2 patas blancas
         del 2.o nivel (banda superior de acero sin pintar/oxidado) sobre plantillas de
         alineacion + perfiles de acero oxidado acopiados al costado (011/014).
  3. Tuberias R_SC y soportes MCR_PipeRack_ST2_Bay redirigidos hacia SC_GSE_PAD_POS sin
     atravesar el nuevo anillo circular.
"""
import os
import math
import random

if "MS_DIR" not in globals():
    MS_DIR = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(MS_DIR, "ms_common.py"), encoding="utf-8").read())
random.seed(31)

COLL = clear_coll("MS_CryoStands")
C_CS = get_coll("MS_CR_CryoStations", "MS_CryoStands")
C_MOV = get_coll("MS_CR_Soportes_Moviles", "MS_CryoStands")
C_MOV.hide_viewport = True
C_MOV.hide_render = True
C_SC = get_coll("MS_CR_SuperCrusher", "MS_CryoStands")
C_PE = get_coll("MS_CR_Perimetro_Tuberias", "MS_CryoStands")
C_SRC = get_coll("MS_CR_Fuentes_Instancias", "MS_CryoStands")

CS_OFF = Vector((-30.0, -30.0, 0.0))        # local informe -> maestro (CS-1, CS-2, QD)
CS2 = Vector((0.0, 0.0, 0.0)) + CS_OFF
CS1 = Vector((4.0, 29.0, 0.0)) + CS_OFF
QD2 = Vector((10.5, 0.0, 0.0)) + CS_OFF
QD1 = Vector((14.2, 29.0, 0.0)) + CS_OFF
LINK_CR = Vector((-10.0, -15.5, 1.95))
LINK_CC = Vector((30.0, 74.5, 1.95))

# ------------------------------------------------------------------ MATERIALES
m_pad = mat_concrete("MCR_ConcretePad", "#A9A69F", "#97948D", joint="#7E7B75", period=6.0, jw=0.04)
m_cdark = mat_noisy("MCR_ConcreteDark", "#746F65", "#5C5850", scale=0.4, rough=0.92, bump=0.2, bump_scale=3.0)
m_cbase = mat_concrete("MCR_ConcreteBaseRing", "#98958E", "#83807A", period=0.0, rough=0.88, bump=0.18)
m_paint = mat_basic("MCR_PadPaint", "#D8D6CF", rough=0.78)
m_blk = mat_noisy("MCR_SteelBlack", "#1E2126", "#16181C", scale=0.6, rough=0.48, metal=0.82, bump=0.04, bump_scale=5.0)
m_weath = mat_noisy("MCR_SteelWeath", "#7A4F34", "#915E3C", scale=0.9, rough=0.72, metal=0.68, bump=0.22, bump_scale=6.0)
m_weld = mat_noisy("MCR_SteelWeldPrep", "#6E7378", "#50453C", scale=1.2, rough=0.46, metal=0.82, bump=0.14, bump_scale=7.0)
m_galv = mat_basic("MCR_SteelGalv", "#9AA2A8", rough=0.42, metal=0.85)
m_inox = mat_basic("MCR_CryoInox", "#CFD5DA", rough=0.24, metal=0.94)
m_frost = mat_noisy("MCR_CryoFrost", "#EEF4F8", "#DCE4EA", scale=3.0, rough=0.82, metal=0.05, bump=0.4, bump_scale=12.0)
m_white = mat_basic("MCR_TankWhite", "#E6E8EA", rough=0.34, metal=0.10)
m_orange = mat_basic("MCR_HydOrange", "#E87A00", rough=0.38, metal=0.25)
m_yel = mat_basic("MCR_SafetyYellow", "#E5B312", rough=0.40, metal=0.15)
m_blue = mat_basic("MCR_HVACBlue", "#2B6EA6", rough=0.45, metal=0.3)
m_cont = mat_banded("MCR_Container", "#6E7378", "#55595E", period=0.3, width=0.1, axis='X', rough=0.55, metal=0.45)
m_led = mat_basic("MCR_FloodLED", "#FFFFFF", rough=0.1, emit="#FFF4E0", estr=6.0)
m_red = mat_basic("MCR_BeaconRed", "#CC1818", rough=0.15, emit="#FF2222", estr=12.0)
m_grat = mat_mesh_grid("MCR_Grating", "#7E848A", "#4C5157", period=0.06, w=0.012, rough=0.5)
m_grat_d = mat_mesh_grid("MCR_Grating_Dark", "#2C2F33", "#17191C", period=0.06, w=0.012, rough=0.55)
m_hose = mat_banded("MCR_Manguera_Trenzada", "#C2C8CE", "#8E959C", period=0.05, width=0.02, axis='Z', rough=0.35, metal=0.9)
m_glass = mat_basic("MCR_Domo_Camara", "#F2F2F2", rough=0.15, metal=0.0)
m_wood = mat_noisy("MCR_WoodFormwork", "#96724D", "#6F5134", scale=1.4, rough=0.88, bump=0.32, bump_scale=6.0)
m_gravel = mat_noisy("MCR_GravelCompacted", "#8C8478", "#6C655B", scale=0.45, rough=0.95, bump=0.55, bump_scale=5.0)


def mat_gse_pad_stained(name):
    """Losa fresca de hormigon GSE con marcas oscuras de rodadura/fraguado (013_03m29s.jpg)."""
    m = mat_concrete(name, "#C7C5BE", "#B3B0A8", joint="#9E9B92", period=5.5, jw=0.03, rough=0.82, bump=0.14)
    nt = m.node_tree
    b = bsdf(m)
    base_out = b.inputs['Base Color'].links[0].from_socket
    tc, sep = _tc_obj(nt)
    n_blotch = _noise(nt, tc.outputs['Object'], 0.28, 6.0, 0.68)
    n_tire = _noise(nt, tc.outputs['Object'], 1.4, 5.0, 0.72)
    rx = _math(nt, 'DIVIDE', _math(nt, 'ABSOLUTE', sep.outputs['X']), v1=4.4)
    ry = _math(nt, 'DIVIDE', _math(nt, 'ABSOLUTE', sep.outputs['Y']), v1=4.8)
    r2 = _math(nt, 'MAXIMUM', rx, ry)
    center_mask = _math(nt, 'SUBTRACT', _math(nt, 'MINIMUM', _math(nt, 'ADD', _ramp_fac(nt, r2, 0.35, 0.98), v1=0.0), v1=1.0), v1=0.0)
    # invertir: 1 en centro, 0 en bordes
    inv = nt.nodes.new('ShaderNodeMath')
    inv.operation = 'SUBTRACT'
    inv.inputs[0].default_value = 1.0
    nt.links.new(center_mask, inv.inputs[1])
    stain_n = _ramp_fac(nt, _math(nt, 'ADD', _math(nt, 'MULTIPLY', n_blotch.outputs['Fac'], v1=0.65),
                                   _math(nt, 'MULTIPLY', n_tire.outputs['Fac'], v1=0.35)), 0.42, 0.74)
    msk = _math(nt, 'MULTIPLY', inv.outputs[0], stain_n)
    col = _mix_rgb(nt, _math(nt, 'MULTIPLY', msk, v1=0.72), base_out, "#5E5D59")
    nt.links.new(col, b.inputs['Base Color'])
    return m


m_gse_pad = mat_gse_pad_stained("MCR_GSE_Concrete_Stained")

MATS = [
    m_blk, m_pad, m_galv, m_inox, m_frost, m_yel, m_orange, m_blue,
    m_weath, m_grat, m_grat_d, m_white, m_red, m_hose, m_paint, m_led,
    m_cdark, m_cbase, m_weld, m_wood, m_gravel, m_gse_pad,
]
(BK, CO, GV, IX, FR, YE, OR, BL, WE, GR, GD, WH, RD, HS, PT, LD,
 DK, CB, WP, WD, GV_R, GP) = range(22)


class MB:
    def __init__(self):
        self.bm = bmesh.new()

    def put(self, mi, fn, *a, **k):
        before = set(self.bm.faces)
        fn(self.bm, *a, **k)
        for f in self.bm.faces:
            if f not in before:
                f.material_index = mi

    def obj(self, name, coll, hidden=False, loc=None):
        o = mesh_from_bm(name, self.bm, coll, MATS)
        if loc is not None:
            o.location = loc
        if hidden:
            o.hide_render = True
            o.hide_viewport = True
        return o


def rail(mb, p0, p1, mi=YE, h=1.1):
    p0 = Vector(p0)
    p1 = Vector(p1)
    n = max(1, int((p1 - p0).length / 1.8))
    for j in range(n + 1):
        q = p0.lerp(p1, j / n)
        mb.put(mi, bm_box, (q.x, q.y, q.z + h / 2), (0.05, 0.05, h))
    for f in (1.0, 0.5):
        mb.put(mi, bm_beam, p0 + Vector((0, 0, h * f)), p1 + Vector((0, 0, h * f)), 0.045)
    mb.put(mi, bm_beam, p0 + Vector((0, 0, 0.06)), p1 + Vector((0, 0, 0.06)), 0.02, 0.12)


def ring_rail(mb, R, z, n=48, mi=YE, h=1.1, gap=None):
    for k in range(n):
        a0 = 2 * math.pi * k / n
        a1 = 2 * math.pi * (k + 1) / n
        if gap and gap[0] <= (a0 + a1) / 2 <= gap[1]:
            continue
        p0 = Vector((R * math.cos(a0), R * math.sin(a0), z))
        p1 = Vector((R * math.cos(a1), R * math.sin(a1), z))
        mb.put(mi, bm_beam, p0 + Vector((0, 0, h)), p1 + Vector((0, 0, h)), 0.045)
        mb.put(mi, bm_beam, p0 + Vector((0, 0, h / 2)), p1 + Vector((0, 0, h / 2)), 0.035)
        if k % 2 == 0:
            mb.put(mi, bm_box, (p0.x, p0.y, z + h / 2), (0.05, 0.05, h))


def stair(mb, p_bot, p_top, w=1.1, mi=BK, rmi=YE):
    """Escalera recta inclinada de p_bot (suelo) a p_top (rellano); zancas, peldanos y pasamanos."""
    a = Vector(p_bot)
    b = Vector(p_top)
    d = b - a
    hor = Vector((d.x, d.y, 0))
    t = Vector((-hor.y, hor.x, 0)).normalized()
    for s in (-w / 2, w / 2):
        mb.put(mi, bm_beam, a + t * s, b + t * s, 0.07, 0.3)
        mb.put(rmi, bm_beam, a + t * s + Vector((0, 0, 1.0)), b + t * s + Vector((0, 0, 1.0)), 0.045)
        for f in (0.0, 0.33, 0.66, 1.0):
            q = a.lerp(b, f) + t * s
            mb.put(rmi, bm_box, (q.x, q.y, q.z + 0.5), (0.05, 0.05, 1.0))
    n = max(4, int(d.z / 0.2))
    ang = math.atan2(hor.y, hor.x)
    for i in range(1, n):
        q = a.lerp(b, i / n)
        mb.put(GR, bm_box, (q.x, q.y, q.z - 0.02), (0.26, w, 0.04), Matrix.Rotation(ang, 3, 'Z'))


def catenary(p0, p1, sag, n=10):
    p0 = Vector(p0)
    p1 = Vector(p1)
    return [p0.lerp(p1, i / n) - Vector((0, 0, sag * 4 * (i / n) * (1 - i / n))) for i in range(n + 1)]


def offset_open(pts, d):
    out = []
    n = len(pts)
    for i in range(n):
        p = Vector(pts[i])
        ns = []
        if i > 0:
            e = (p - Vector(pts[i - 1])).normalized()
            ns.append(Vector((e.y, -e.x)))
        if i < n - 1:
            e = (Vector(pts[i + 1]) - p).normalized()
            ns.append(Vector((e.y, -e.x)))
        nm = sum(ns, Vector((0, 0))).normalized()
        q = p + nm * d / max(0.4, nm.dot(ns[0]))
        out.append((q.x, q.y))
    return out


# ======================================================================================
# PROTOTIPO TORRE QD (acero negro, 3 pisos, panel QD hacia -X local, colectores y valvulas)
# ======================================================================================
def proto_qd_tower(name, wx, wy, h, levels, blue_block=False, stair_to=None):
    mb = MB()
    hx, hy = wx / 2, wy / 2
    C4 = [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)]
    for (x, y) in C4:
        mb.put(BK, bm_box, (x, y, h / 2), (0.3, 0.3, h))
        mb.put(CO, bm_box, (x, y, 0.1), (0.7, 0.7, 0.2))
    zl = [0.0] + list(levels)
    for i in range(len(zl) - 1):
        z0, z1 = zl[i] + 0.2, zl[i + 1] - 0.1
        for (a, b) in ((C4[1], C4[2]), (C4[0], C4[1]), (C4[2], C4[3])):
            mb.put(BK, bm_beam, (a[0], a[1], z0), (b[0], b[1], z1), 0.14)
            mb.put(BK, bm_beam, (b[0], b[1], z0), (a[0], a[1], z1), 0.14)
    for z in levels:
        for (a, b) in zip(C4, C4[1:] + C4[:1]):
            mb.put(BK, bm_beam, (a[0], a[1], z - 0.15), (b[0], b[1], z - 0.15), 0.25)
        mb.put(GD, bm_box, (0, 0, z), (wx, wy, 0.08))
        for (a, b) in ((C4[0], C4[1]), (C4[1], C4[2]), (C4[2], C4[3])):
            rail(mb, (a[0], a[1], z + 0.04), (b[0], b[1], z + 0.04), YE)
    zt = levels[-1]
    mb.put(BK, bm_box, (-hx - 0.35, 0, zt - 0.9), (0.5, wy * 0.7, 1.6))
    mb.put(IX, bm_box, (-hx - 0.62, 0, zt - 0.9), (0.06, wy * 0.6, 1.3))
    for y in (-0.8, 0.0, 0.8):
        mb.put(IX, bm_cyl_dir, (-hx - 0.6, y, zt - 0.9), (-hx - 1.0, y, zt - 0.9), 0.14, 12)
        mb.put(BK, bm_cyl_dir, (-hx - 0.95, y, zt - 0.9), (-hx - 1.05, y, zt - 0.9), 0.22, 12)
    for z in levels[:2]:
        mb.put(IX, bm_cyl_dir, (-hx + 0.3, -hy + 0.5, z + 0.5), (hx - 0.3, -hy + 0.5, z + 0.5), 0.18, 14)
        mb.put(IX, bm_cyl_dir, (-hx + 0.3, -hy + 1.1, z + 0.45), (hx - 0.3, -hy + 1.1, z + 0.45), 0.14, 14)
        for x in (-hx * 0.4, hx * 0.4):
            mb.put(IX, bm_box, (x, -hy + 0.5, z + 0.5), (0.45, 0.45, 0.45))
            mb.put(GV, bm_cyl_dir, (x, -hy + 0.5, z + 0.75), (x, -hy + 0.5, z + 1.35), 0.13, 12)
        mb.put(IX, bm_pipe, [(hx - 0.4, -hy + 0.5, z + 0.5), (hx - 0.4, -hy + 0.5, z + 1.8)], 0.07, 8)
    mb.put(FR, bm_pipe, [(hx - 0.3, -hy + 0.5, levels[0] + 0.5), (-hx + 0.2, -hy + 0.5, levels[0] + 0.5),
                         (-hx + 0.2, -hy + 0.5, zt - 0.9), (-hx - 0.4, -0.8, zt - 0.9)], 0.12, 10)
    if blue_block:
        mb.put(BL, bm_box, (0.2, hy * 0.3, levels[0] + 0.7), (1.8, 1.4, 1.3))
        mb.put(BK, bm_cyl, (0.2, hy * 0.3, levels[0] + 1.4), 0.45, 0.08, 'Z', 16)
    for y in (-hy + 0.5, -hy + 1.1):
        mb.put(IX, bm_pipe, [(hx + 0.9, y, 2.15), (hx - 0.25, y, 2.15), (hx - 0.25, y, levels[0] + 0.5)], 0.15, 12)
    if stair_to:
        zs, run = stair_to
        stair(mb, (hx + run - wx, -hy - 0.65, 0.0), (-hx + 0.3, -hy - 0.65, zs))
        mb.put(GD, bm_box, (-hx + 0.6, -hy - 0.65, zs), (1.2, 1.1, 0.08))
    mb.put(RD, bm_sphere, (hx, hy, h + 0.2), 0.15)
    mb.put(GV, bm_cyl_dir, (hx, hy, h), (hx, hy, h + 0.1), 0.06, 8)
    return mb.obj(name, C_SRC, hidden=True)


# ======================================================================================
# 0. LOSA DE CRYO STATIONS
# ======================================================================================
box("MCR_Losa_CryoStations", -44.0, -12.8, -44.0, 12.0, -0.35, 0.0, m_pad, COLL)

# ======================================================================================
# 1. CRYO STATION 1: losa de anclaje (circulo pintado + cruz), 4 bolardos, torre QD 3 niveles
# ======================================================================================
mb = MB()
mb.put(PT, bm_ring, 5.5, 4.9, 0.0, 0.008, 64, c=(0, 0))
mb.put(PT, bm_box, (0, 0, 0.004), (9.0, 0.35, 0.008))
mb.put(PT, bm_box, (0, 0, 0.004), (0.35, 9.0, 0.008))
for sx in (-1, 1):
    for sy in (-1, 1):
        x, y = sx * 4.6, sy * 4.6
        mb.put(BK, bm_cyl, (x, y, 0.04), 0.675, 0.08, 'Z', 24)
        mb.put(BK, bm_cyl, (x, y, 0.08 + 0.685), 0.5, 1.37, 'Z', 24)
        for k in range(8):
            a = 2 * math.pi * k / 8
            mb.put(BK, bm_hull, [(x + 0.5 * math.cos(a), y + 0.5 * math.sin(a), 0.08),
                                 (x + 0.66 * math.cos(a), y + 0.66 * math.sin(a), 0.08),
                                 (x + 0.5 * math.cos(a), y + 0.5 * math.sin(a), 0.75),
                                 (x + 0.5 * math.cos(a) + 0.03 * math.sin(a), y + 0.5 * math.sin(a) - 0.03 * math.cos(a), 0.08)])
        for k in range(14):
            a = 2 * math.pi * k / 14
            mb.put(IX, bm_cyl, (x + 0.38 * math.cos(a), y + 0.38 * math.sin(a), 1.5), 0.04, 0.12, 'Z', 6)
mb.obj("MCR_CS1_AnchorPad", C_CS, loc=CS1)
P_QD1 = proto_qd_tower("MCR_QDTower_Proto_CS1", 4.2, 3.8, 10.5, (3.5, 7.0, 10.0), stair_to=(7.0, 6.0))
instance(P_QD1, "MCR_CS1_QDTower", QD1, C_CS)
mb = MB()
for y in (-0.8, 0.0, 0.8):
    pts = catenary((QD1.x - 3.1, QD1.y + y, 9.1), (QD1.x - 3.0, QD1.y + y + 0.4, 3.6), 0.0, 6)
    pts = [(p.x - 0.5 * math.sin(math.pi * i / 6), p.y, p.z) for i, p in enumerate(pts)]
    mb.put(HS, bm_pipe, pts, 0.1, 10)
mb.obj("MCR_CS1_Mangueras_QD", C_CS)

# ======================================================================================
# 2. CRYO STATION 2: pedestal movil en MS_CR_Soportes_Moviles (oculto EP 155) + torre QD fija
# ======================================================================================
mb = MB()
for sx in (-1, 1):
    for sy in (-1, 1):
        d = Vector((sx, sy, 0)).normalized()
        t = Vector((-d.y, d.x, 0))
        cb = d * 9.4
        ct = d * 4.75
        bot = [cb + t * 0.9 + d * 0.7, cb - t * 0.9 + d * 0.7, cb - t * 0.9 - d * 0.7, cb + t * 0.9 - d * 0.7]
        top = [ct + t * 1.3 + d * 0.8, ct - t * 1.3 + d * 0.8, ct - t * 1.3 - d * 0.8, ct + t * 1.3 - d * 0.8]
        mb.put(BK, bm_hull, [(p.x, p.y, 0.25) for p in bot] + [(p.x, p.y, 5.3) for p in top])
        mb.put(BK, bm_box, (cb.x, cb.y, 0.12), (2.0, 2.0, 0.25), Matrix.Rotation(math.atan2(d.y, d.x), 3, 'Z'))
        for f in (-0.6, 0.6):
            for g in (-0.6, 0.6):
                q = cb + t * f + d * g
                mb.put(IX, bm_cyl, (q.x, q.y, 0.32), 0.05, 0.15, 'Z', 6)
        for f in (0.3, 0.6):
            q0 = cb.lerp(ct, f)
            mb.put(BK, bm_beam, (q0.x - t.x * 1.0, q0.y - t.y * 1.0, 0.25 + 5.05 * f),
                   (q0.x + t.x * 1.0, q0.y + t.y * 1.0, 0.25 + 5.05 * f), 0.12, 0.25)
mb.put(BK, bm_ring, 5.6, 3.8, 5.3, 6.9, 64, outer_poly=8)
for k in range(8):
    a = math.radians(22.5 + 45 * k)
    mb.put(BK, bm_beam, (3.8 * math.cos(a), 3.8 * math.sin(a), 5.6), (0.6 * math.cos(a), 0.6 * math.sin(a), 4.9), 0.3, 0.45)
mb.put(BK, bm_cyl, (0, 0, 2.65), 0.45, 5.3, 'Z', 20)
mb.put(WE, bm_cyl, (0, 0, 5.05), 3.0, 0.5, 'Z', 40)
for k in range(8):
    a = 2 * math.pi * k / 8
    mb.put(GV, bm_cyl, (2.3 * math.cos(a), 2.3 * math.sin(a), 5.65), 0.22, 0.7, 'Z', 14)
    mb.put(IX, bm_cyl, (2.3 * math.cos(a), 2.3 * math.sin(a), 6.15), 0.12, 0.35, 'Z', 10)
mb.put(BK, bm_ring, 4.85, 4.5, 6.9, 7.45, 64)
for k in range(12):
    a = 2 * math.pi * (k + 0.5) / 12
    c = Vector((5.15 * math.cos(a), 5.15 * math.sin(a), 7.2))
    mb.put(BK, bm_box, c, (0.55, 0.7, 0.6), Matrix.Rotation(a, 3, 'Z'))
    q = Vector((4.6 * math.cos(a), 4.6 * math.sin(a), 7.62))
    mb.put(OR, bm_box, q, (0.45, 0.4, 0.25), Matrix.Rotation(a, 3, 'Z'))
mb.put(GD, bm_ring, 6.0, 5.55, 6.82, 6.9, 64)
for k in range(16):
    a = 2 * math.pi * k / 16
    mb.put(BK, bm_beam, (5.6 * math.cos(a), 5.6 * math.sin(a), 6.2), (5.98 * math.cos(a), 5.98 * math.sin(a), 6.8), 0.1)
ring_rail(mb, 5.97, 6.9, 48, YE, gap=(math.radians(-8), math.radians(8)))
mb.put(IX, bm_box, (5.75, -1.2, 7.4), (0.4, 0.9, 0.7))
mb.put(IX, bm_box, (5.75, -2.2, 7.4), (0.4, 0.9, 0.7))
mb.obj("MCR_CS2_Pedestal", C_MOV, hidden=True, loc=CS2)

P_QD2 = proto_qd_tower("MCR_QDTower_Proto_CS2", 4.6, 4.2, 11.5, (3.5, 7.0, 9.5), stair_to=(7.0, 6.2))
instance(P_QD2, "MCR_CS2_QDTower", QD2, C_CS)

mb = MB()
mb.put(GD, bm_box, ((QD2.x - 2.3 + CS2.x + 5.9) / 2, CS2.y, 6.9), (QD2.x - 2.3 - CS2.x - 5.9, 1.0, 0.08))
for s in (-0.5, 0.5):
    rail(mb, (CS2.x + 5.95, CS2.y + s, 6.94), (QD2.x - 2.3, CS2.y + s, 6.94))
for y in (-0.8, 0.0, 0.8):
    mb.put(HS, bm_pipe, catenary((QD2.x - 3.4, QD2.y + y, 8.6), (CS2.x + 5.0, CS2.y + y * 1.6, 7.9), 0.9), 0.1, 10)
mb.put(BK, bm_beam, (QD2.x - 2.3, CS2.y, 6.85), (QD2.x - 2.3, CS2.y, 3.5), 0.2)
mb.obj("MCR_CS2_Pasarela_Mangueras", C_MOV, hidden=True)

# ======================================================================================
# 3. SUPER CRUSHER #2 (EP 155): obra circular de 5 patas blancas en SC_POS + losa GSE + nivel 2
# ======================================================================================
LEG_ANGLES = [math.radians(90.0 + 72.0 * k) for k in range(5)]


def _bm_tapered_leg(bm, rot_a, r_in_b, r_out_b, hw_b, z_b, r_in_t, r_out_t, hw_t, z_t):
    """Pata trapecial inclinada orientada radialmente segun rot_a."""
    R = Matrix.Rotation(rot_a, 3, 'Z')
    pts_b = [
        R @ Vector((r_in_b, -hw_b, z_b)),
        R @ Vector((r_out_b, -hw_b, z_b)),
        R @ Vector((r_out_b, hw_b, z_b)),
        R @ Vector((r_in_b, hw_b, z_b)),
    ]
    pts_t = [
        R @ Vector((r_in_t, -hw_t, z_t)),
        R @ Vector((r_out_t, -hw_t, z_t)),
        R @ Vector((r_out_t, hw_t, z_t)),
        R @ Vector((r_in_t, hw_t, z_t)),
    ]
    vb = [bm.verts.new(p) for p in pts_b]
    vt = [bm.verts.new(p) for p in pts_t]
    for k in range(4):
        j = (k + 1) % 4
        bm.faces.new((vb[k], vb[j], vt[j], vt[k]))
    bm.faces.new(list(reversed(vb)))
    bm.faces.new(vt)


# 3.1 Relleno perimetral de grava compactada alrededor de SC_POS (011/012)
bm = bmesh.new()
segs_g = 64
vi_b, vi_t, vo_t, vo_b = [], [], [], []
for k in range(segs_g):
    a = 2 * math.pi * k / segs_g
    ca, sa = math.cos(a), math.sin(a)
    vi_b.append(bm.verts.new((5.2 * ca, 5.2 * sa, -0.05)))
    vi_t.append(bm.verts.new((5.5 * ca, 5.5 * sa, 0.46)))
    vo_t.append(bm.verts.new((11.6 * ca, 11.6 * sa, 0.14)))
    vo_b.append(bm.verts.new((13.0 * ca, 13.0 * sa, -0.02)))
for k in range(segs_g):
    j = (k + 1) % segs_g
    bm.faces.new((vi_b[k], vi_t[k], vi_t[j], vi_b[j]))
    bm.faces.new((vi_t[k], vo_t[k], vo_t[j], vi_t[j]))
    bm.faces.new((vo_t[k], vo_b[k], vo_b[j], vo_t[j]))
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
o_grv = mesh_from_bm("MCR_SC2_Grava_Perimetral", bm, C_SC, m_gravel)
o_grv.location = SC_POS

# 3.2 Foso circular central con 15 cabezas de pilotes + anillo base almenado gris (012_03m14s.jpg)
mb = MB()
# Solera circular del foso (por encima de Z=0 para no quedar enterrada bajo MTF_Losa_Granja)
mb.put(DK, bm_cyl, (0.0, 0.0, 0.025), 4.38, 0.05, 'Z', 48)
# 15 cabezas de pilotes: 1 centro + 5 anillo interior + 9 anillo exterior
pile_pts = [(0.0, 0.0, False)]
for k in range(5):
    a = math.radians(54.0 + 72.0 * k)
    pile_pts.append((1.48 * math.cos(a), 1.48 * math.sin(a), k == 1))
for k in range(9):
    a = math.radians(15.0 + 40.0 * k)
    pile_pts.append((2.88 * math.cos(a), 2.88 * math.sin(a), False))
for px, py, capped in pile_pts:
    mb.put(WE, bm_cyl, (px, py, 0.19), 0.31, 0.30, 'Z', 16)
    mb.put(CB if capped else WE, bm_cyl, (px, py, 0.345), 0.28, 0.03, 'Z', 16)

# Anillo base almenado gris: corona principal + 15 almenas radiales (3 por sector) + dados de patas
mb.put(CB, bm_ring, 5.58, 4.26, 0.02, 0.58, 72)
for k in range(30):
    a = 2 * math.pi * k / 30
    mb.put(BK, bm_cyl, (4.92 * math.cos(a), 4.92 * math.sin(a), 0.582), 0.08, 0.02, 'Z', 10)
for leg_a in LEG_ANGLES:
    # 3 dientes almenados por cada sector de 72 deg entre patas
    for da_deg in (18.0, 36.0, 54.0):
        ta = leg_a + math.radians(da_deg)
        mb.put(CB, bm_box, (5.92 * math.cos(ta), 5.92 * math.sin(ta), 0.29),
               (0.92, 0.86, 0.54), Matrix.Rotation(ta, 3, 'Z'))
    # Plinto/dado de cimentacion bajo cada pata
    mb.put(CB, bm_box, (7.45 * math.cos(leg_a), 7.45 * math.sin(leg_a), 0.29),
           (3.8, 2.5, 0.54), Matrix.Rotation(leg_a, 3, 'Z'))
mb.obj("MCR_SC2_Foso_Anillo_Base", C_SC, loc=SC_POS)

# 3.3 5 patas blancas del 1.er nivel + encofrados de madera en base para inyeccion de lechada (012)
mb = MB()
for a in LEG_ANGLES:
    R = Matrix.Rotation(a, 3, 'Z')
    # Placa base metalica de anclaje
    mb.put(BK, bm_box, R @ Vector((8.20, 0.0, 0.60)), (2.15, 1.55, 0.08), R)
    # Encofrado de madera perimetral alrededor del pie de cada pata (012_03m14s.jpg)
    fw_cx = 8.20
    fw_z = 0.58
    for sx in (-1.22, 1.22):
        mb.put(WD, bm_box, R @ Vector((fw_cx + sx, 0.0, fw_z)), (0.10, 1.98, 0.48), R)
        for sy in (-0.75, 0.0, 0.75):
            mb.put(WD, bm_box, R @ Vector((fw_cx + sx * 1.08, sy, fw_z + 0.04)), (0.12, 0.12, 0.58), R)
    for sy in (-0.94, 0.94):
        mb.put(WD, bm_box, R @ Vector((fw_cx, sy, fw_z)), (2.34, 0.10, 0.48), R)
        for sx in (-0.75, 0.0, 0.75):
            mb.put(WD, bm_box, R @ Vector((fw_cx + sx, sy * 1.09, fw_z + 0.04)), (0.12, 0.12, 0.58), R)
    # Fuste blanco troncocajon de la pata (Z = 0.64..5.45) + banda superior de acoplamiento (5.45..5.82)
    mb.put(WH, _bm_tapered_leg, a, 7.25, 9.15, 0.68, 0.64, 7.18, 8.95, 0.58, 5.45)
    mb.put(WP, _bm_tapered_leg, a, 7.18, 8.95, 0.58, 5.45, 7.15, 8.92, 0.56, 5.82)
    # Cajon/bolsillo abierto oscuro en cabeza de pata atravesando el anillo superior
    mb.put(BK, bm_box, R @ Vector((8.05, 0.0, 5.65)), (1.42, 0.88, 0.40), R)
    mb.put(GD, bm_box, R @ Vector((8.05, 0.0, 5.86)), (1.26, 0.74, 0.04), R)
    # Consola/andamio pequeno de trabajo adosado al lateral de cabeza de pata
    mb.put(GR, bm_box, R @ Vector((6.70, 0.0, 4.95)), (0.85, 1.25, 0.08), R)
mb.obj("MCR_SC2_Patas_Nivel1", C_SC, loc=SC_POS)

# 3.4 Anillo superior blanco perforado (O ~18.0 m ext, O ~14.2 m int, rasante ~5.8 m)
mb = MB()
mb.put(WH, bm_ring, 9.0, 7.1, 4.65, 5.80, 120)
mb.put(WH, bm_ring, 9.08, 7.02, 5.71, 5.80, 120)     # ala superior
mb.put(WH, bm_ring, 9.08, 7.02, 4.65, 4.74, 120)     # ala inferior
# Doble hilera de orificios de anclaje en la cara superior (entre los 5 bolsillos de patas)
n_holes = 60
for k in range(n_holes):
    a = 2 * math.pi * k / n_holes
    near_leg = any(abs((a - la + math.pi) % (2 * math.pi) - math.pi) < math.radians(8.5) for la in LEG_ANGLES)
    if near_leg:
        continue
    mb.put(BK, bm_cyl, (8.62 * math.cos(a), 8.62 * math.sin(a), 5.802), 0.095, 0.025, 'Z', 10)
    if k % 2 == 0:
        mb.put(BK, bm_cyl, (7.48 * math.cos(a), 7.48 * math.sin(a), 5.802), 0.095, 0.025, 'Z', 10)
# Uniones de soldadura / empalme entre los 5 sectores (en los puntos medios a +36 deg)
for la in LEG_ANGLES:
    sa = la + math.radians(36.0)
    Rs = Matrix.Rotation(sa, 3, 'Z')
    mb.put(WP, bm_box, Rs @ Vector((8.05, 0.0, 5.23)), (2.08, 0.24, 1.18), Rs)
    mb.put(BK, bm_box, Rs @ Vector((8.05, 0.0, 5.825)), (2.06, 0.04, 0.02), Rs)
# Collaretes de acero visto/oxidado alrededor de las 5 cabezas de pata en la cara superior
for la in LEG_ANGLES:
    Rl = Matrix.Rotation(la, 3, 'Z')
    mb.put(WE, bm_box, Rl @ Vector((8.05, 0.0, 5.81)), (1.92, 1.24, 0.06), Rl)
mb.obj("MCR_SC2_Anillo_Superior", C_SC, loc=SC_POS)

# 3.5 Vallado perimetral amarillo/naranja alrededor de la obra (011_03m02s.jpg)
mb = MB()
R_FENCE = 12.15
n_f = 32
for k in range(n_f):
    a0 = 2 * math.pi * k / n_f
    a1 = 2 * math.pi * (k + 1) / n_f
    amid = 0.5 * (a0 + a1)
    adeg = math.degrees(amid) % 360.0
    # Dejar huecos abiertos donde entran los brazos de los JLG al Este y en frente a la losa GSE
    if adeg < 32.0 or adeg > 326.0 or (145.0 < adeg < 192.0):
        continue
    p0 = Vector((R_FENCE * math.cos(a0), R_FENCE * math.sin(a0), 0.02))
    p1 = Vector((R_FENCE * math.cos(a1), R_FENCE * math.sin(a1), 0.02))
    mi_f = YE if k % 3 != 0 else OR
    mb.put(mi_f, bm_beam, p0 + Vector((0, 0, 1.08)), p1 + Vector((0, 0, 1.08)), 0.04)
    mb.put(mi_f, bm_beam, p0 + Vector((0, 0, 0.22)), p1 + Vector((0, 0, 0.22)), 0.035)
    mb.put(mi_f, bm_box, (p0.x, p0.y, 0.56), (0.05, 0.05, 1.12))
    for t_bar in (0.25, 0.50, 0.75):
        qm = p0.lerp(p1, t_bar)
        mb.put(mi_f, bm_box, (qm.x, qm.y, 0.65), (0.025, 0.025, 0.85))
# Tramo de vallado sur junto a la esquina SE de la losa GSE (013_03m29s.jpg)
rail(mb, (SC_GSE_PAD_POS.x - SC_POS.x - 5.5, SC_GSE_PAD_POS.y - SC_POS.y - 7.4, 0.05),
     (SC_GSE_PAD_POS.x - SC_POS.x + 5.8, SC_GSE_PAD_POS.y - SC_POS.y - 7.4, 0.05), YE, h=1.08)
mb.obj("MCR_SC2_Vallado_Perimetral", C_SC, loc=SC_POS)

# 3.6 Nueva losa rectangular de hormigon GSE (11 x 12 m) en SC_GSE_PAD_POS (013_03m29s.jpg)
mb = MB()
# Collar de grava compactada bajo y alrededor de la losa GSE
mb.put(GV_R, bm_box, (0.0, 0.0, 0.005), (13.6, 14.6, 0.11))
# Losa rectangular 11 x 12 m con textura de hormigon fresco y marcas de rodadura/fraguado
mb.put(GP, bm_box, (0.0, 0.0, 0.035), (11.0, 12.0, 0.17))
# 4 placas cuadradas de empotramiento/anclaje en las esquinas de la losa (013_03m29s.jpg)
for sx in (-4.4, 4.4):
    for sy in (-4.9, 4.9):
        mb.put(GV, bm_box, (sx, sy, 0.125), (0.42, 0.42, 0.02))
mb.obj("MCR_SC2_Losa_GSE", C_SC, loc=SC_GSE_PAD_POS)

# 3.7 Zona de pre-ensamblaje nivel 2 en SC_LVL2_JIG_POS (011_03m02s.jpg, 014_03m49s.jpg)
mb = MB()
lvl2_specs = [
    (Vector((-1.5, -4.5, 0.0)), math.radians(-18.0)),
    (Vector((2.5, 4.0, 0.0)), math.radians(54.0)),
]
for offset_v, rot_a in lvl2_specs:
    R = Matrix.Rotation(rot_a, 3, 'Z')
    # Plantilla metalica de alineacion (jig) sobre calzos de madera
    for sy in (-0.95, 0.95):
        mb.put(WD, bm_box, offset_v + R @ Vector((0.0, sy, 0.06)), (3.3, 0.35, 0.12), R)
    mb.put(BK, bm_box, offset_v + Vector((0.0, 0.0, 0.19)), (3.2, 2.5, 0.14), R)
    for sx in (-1.35, 1.35):
        for sy in (-1.0, 1.0):
            mb.put(GV, bm_box, offset_v + R @ Vector((sx, sy, 0.34)), (0.25, 0.25, 0.18), R)
    # Pata blanca del 2.o nivel (altura ~7.4 m) con banda superior (~1.0 m) de acero sin pintar/oxidado
    before_v1 = set(mb.bm.verts)
    before_f1 = set(mb.bm.faces)
    _bm_tapered_leg(mb.bm, rot_a, -0.95, 0.95, 0.60, 0.26, -0.84, 0.84, 0.52, 6.65)
    bmesh.ops.translate(mb.bm, vec=offset_v, verts=[v for v in mb.bm.verts if v not in before_v1])
    for f in mb.bm.faces:
        if f not in before_f1:
            f.material_index = WH

    before_v2 = set(mb.bm.verts)
    before_f2 = set(mb.bm.faces)
    _bm_tapered_leg(mb.bm, rot_a, -0.84, 0.84, 0.52, 6.65, -0.82, 0.82, 0.50, 7.65)
    bmesh.ops.translate(mb.bm, vec=offset_v, verts=[v for v in mb.bm.verts if v not in before_v2])
    for f in mb.bm.faces:
        if f not in before_f2:
            f.material_index = WE

    # Cabezal abierto / borde de soldadura superior y ranura oscura bajo la banda oxidada
    mb.put(BK, bm_box, offset_v + R @ Vector((0.0, 0.0, 7.67)), (1.35, 0.78, 0.06), R)
    mb.put(WP, bm_box, offset_v + R @ Vector((0.0, 0.0, 6.60)), (1.72, 1.08, 0.08), R)
mb.obj("MCR_SC2_Patas_Nivel2", C_SC, loc=SC_LVL2_JIG_POS)

# Perfiles de acero estructural oxidado acopiados al costado oeste (011_03m02s.jpg, 013_03m29s.jpg)
mb = MB()
beam_rot = Matrix.Rotation(math.radians(-16.0), 3, 'Z')
beam_base = Vector((49.5, 67.5, 0.0))
for row_i, row_y in enumerate((-1.4, 0.2, 1.8)):
    for sx in (-4.2, 0.0, 4.2):
        mb.put(WD, bm_box, beam_base + beam_rot @ Vector((sx, row_y, 0.09)), (0.28, 1.3, 0.18), beam_rot)
    L_b = 11.5 if row_i < 2 else 8.8
    for tier in range(2 if row_i < 2 else 1):
        z_b = 0.42 + tier * 0.55
        # Ala inferior, alma, ala superior (viga I de acero oxidado)
        mb.put(WE, bm_box, beam_base + beam_rot @ Vector((0.0, row_y, z_b - 0.18)), (L_b, 0.48, 0.06), beam_rot)
        mb.put(WE, bm_box, beam_base + beam_rot @ Vector((0.0, row_y, z_b)), (L_b, 0.08, 0.34), beam_rot)
        mb.put(WE, bm_box, beam_base + beam_rot @ Vector((0.0, row_y, z_b + 0.18)), (L_b, 0.48, 0.06), beam_rot)
mb.obj("MCR_SC2_Perfiles_Acero", C_SC)

# ======================================================================================
# 4. TUBERIAS: rack B -> CS-2 / CS-1 y rack B3 -> losa GSE de Super Crusher #2
# ======================================================================================
bm = bmesh.new()
for sx in (-1, 1):
    bm_box(bm, (sx * 2.3, 0, 0.9), (0.25, 0.25, 1.8))
    bm_box(bm, (sx * 2.3, 0, 0.1), (0.6, 0.6, 0.2))
bm_box(bm, (0, 0, 1.8), (4.9, 0.25, 0.3))
bm_box(bm, (0, 0, 1.0), (4.9, 0.2, 0.22))
bay = mesh_from_bm("MCR_PipeRack_Bay_Src", bm, C_SRC, m_blk)
bay.hide_render = True
bay.hide_viewport = True

bm = bmesh.new()
for sx in (-1, 1):
    bm_box(bm, (sx * 1.0, 0, 0.9), (0.2, 0.2, 1.8))
    bm_box(bm, (sx * 1.0, 0, 0.1), (0.5, 0.5, 0.2))
bm_box(bm, (0, 0, 1.8), (2.3, 0.22, 0.25))
bayn = mesh_from_bm("MCR_PipeRack_BayN_Src", bm, C_SRC, m_blk)
bayn.hide_render = True
bayn.hide_viewport = True


def place_bays(route, src, prefix, coll, spacing=6.0, start=3.0):
    k = 0
    for a, b in zip(route[:-1], route[1:]):
        a = Vector(a)
        b = Vector(b)
        L = (b - a).length
        rz = math.atan2(b.y - a.y, b.x - a.x) - math.pi / 2
        s = start
        while s < L - 1.0:
            q = a.lerp(b, s / L)
            instance(src, "%s_%03d" % (prefix, k), (q.x, q.y, 0), coll, rot_z=rz)
            k += 1
            s += spacing
    return k


ZP = 1.95
SPEC = [(-1.5, 0.22, FR), (-0.9, 0.2, FR), (-0.3, 0.2, FR), (0.3, 0.16, IX), (0.9, 0.12, IX), (1.5, 0.2, FR)]
R_CS2 = [(LINK_CR.x, LINK_CR.y - 0.1), (LINK_CR.x, CS2.y), (QD2.x + 2.6, CS2.y)]
mb = MB()
for (d, r, mi) in SPEC:
    pts = [(x, y, ZP + r) for (x, y) in offset_open(R_CS2, d)]
    mb.put(mi, bm_pipe, pts, r, 14)
for i, y in enumerate((QD1.y - 1.4, QD1.y - 0.8)):
    mb.put(FR if i == 0 else IX, bm_pipe, [(LINK_CR.x - 1.5, y, ZP + 0.2), (QD1.x + 3.0, y, ZP + 0.2)], 0.15, 12)

# Ramal B3 -> nueva losa GSE de Supercrusher #2 (SC_GSE_PAD_POS) sin invadir SC_POS
R_SC = [(LINK_CC.x, 72.5), (SC_GSE_PAD_POS.x, 72.5), (SC_GSE_PAD_POS.x, SC_GSE_PAD_POS.y - 6.8)]
for (d, r, mi) in ((-0.4, 0.2, FR), (0.4, 0.15, IX)):
    pts = [(x, y, ZP + r) for (x, y) in offset_open(R_SC, d)]
    end_p = pts[-1]
    mb.put(mi, bm_pipe, pts + [(end_p[0], end_p[1] + 0.6, 3.4)], r, 12)
    mb.put(BK, bm_cyl_dir, (end_p[0], end_p[1] + 0.6, 3.35), (end_p[0], end_p[1] + 0.6, 3.50), r + 0.08, 12)
mb.obj("MCR_Tuberias_Criogenicas", C_PE)

nb = place_bays([(LINK_CR.x, LINK_CR.y - 1.0), (LINK_CR.x, CS2.y), (QD2.x + 2.6, CS2.y)], bay, "MCR_PipeRack_CS_Bay", C_PE, start=2.5)
nb += place_bays(R_SC, bayn, "MCR_PipeRack_ST2_Bay", C_PE, start=3.5)

# ======================================================================================
# 5. PERIMETRO: postes de focos/camaras, torres de luz portatiles, casetas, chillers, anillos
# ======================================================================================
bm = bmesh.new()
bm_cyl_dir(bm, (0, 0, 0), (0, 0, 14.0), 0.17, 12, r2=0.08)
bm_box(bm, (0, 0, 0.25), (0.8, 0.8, 0.5))
bm_box(bm, (0, 0, 14.0), (2.2, 0.1, 0.1))
pole = mesh_from_bm("MCR_LightPole_Src", bm, C_SRC, m_galv)
pole.hide_render = True
pole.hide_viewport = True
bm = bmesh.new()
for x in (-0.8, -0.27, 0.27, 0.8):
    bm_box(bm, (x, -0.08, 14.3), (0.45, 0.06, 0.35))
led = mesh_from_bm("MCR_LightPole_LED_Src", bm, C_SRC, m_led)
led.hide_render = True
led.hide_viewport = True
bm = bmesh.new()
bm_sphere(bm, (0, 0.0, 13.7), 0.16)
dome = mesh_from_bm("MCR_LightPole_PTZ_Src", bm, C_SRC, m_glass)
dome.hide_render = True
dome.hide_viewport = True

POLES = [(-43.0, -43.0, CS2), (-43.0, -12.0, CS2), (-43.0, 11.0, CS1), (-14.0, -43.0, CS2),
         (5.5, 105.0, SC_POS), (28.5, 105.0, SC_POS)]
for i, (x, y, tgt) in enumerate(POLES):
    rz = math.atan2(tgt.y - y, tgt.x - x) + math.pi / 2
    for src_, nm in ((pole, ""), (led, "_LED"), (dome, "_PTZ")):
        instance(src_, "MCR_LightPole_%02d%s" % (i + 1, nm), (x, y, 0), C_PE, rot_z=rz)

mb = MB()
for (x, y, rz) in ((-40.5, -28.0, 0.6), (-35.0, 8.5, -0.4), (5.5, 80.0, 0.3)):
    R = Matrix.Rotation(rz, 3, 'Z')
    mb.put(YE, bm_box, (x, y, 0.75), (1.6, 1.2, 1.0), R)
    for (dx, dy) in ((-0.9, -0.7), (0.9, -0.7), (-0.9, 0.7), (0.9, 0.7)):
        q = R @ Vector((dx, dy, 0))
        mb.put(BK, bm_beam, (x + q.x * 0.6, y + q.y * 0.6, 0.6), (x + q.x * 1.3, y + q.y * 1.3, 0.0), 0.08)
    mb.put(GV, bm_cyl_dir, (x, y, 1.25), (x, y, 8.0), 0.07, 8)
    q = R @ Vector((1.0, 0, 0))
    mb.put(GV, bm_beam, (x - q.x * 0.9, y - q.y * 0.9, 8.0), (x + q.x * 0.9, y + q.y * 0.9, 8.0), 0.08)
    for f in (-0.6, -0.2, 0.2, 0.6):
        mb.put(LD, bm_box, (x + q.x * f, y + q.y * f, 8.25), (0.35, 0.08, 0.3), R)
mb.obj("MCR_Torres_Luz_Portatiles", C_PE)

mb = MB()
cx, cy = -40.0, -4.0
mb.put(CO, bm_box, (cx, cy, 0.1), (3.0, 13.0, 0.2))
mb.obj("MCR_Caseta_Base", C_PE)
box("MCR_Caseta_Control_40ft", cx - 1.22, cx + 1.22, cy - 6.1, cy + 6.1, 0.2, 3.1, m_cont, C_PE)
mb = MB()
for k in range(4):
    y = -14.0 - 2.4 * k
    mb.put(GV, bm_box, (cx, y, 1.1), (2.2, 2.2, 2.2))
    for f in (-0.5, 0.5):
        mb.put(BL, bm_cyl, (cx + f, y, 2.25), 0.42, 0.1, 'Z', 16)
mb.put(BK, bm_box, (cx + 1.0, -2.0 - 4.8, 3.3), (0.3, 0.3, 0.4))
mb.obj("MCR_Chillers", C_PE)

mb = MB()
RC = (-33.5, -14.5)
for k in range(2):
    mb.put(WE, bm_ring, 4.7, 4.4, 1.8 * k, 1.8 * k + 0.3, 48, c=RC)
    mb.put(WE, bm_ring, 4.7, 4.4, 1.8 * k + 1.5, 1.8 * k + 1.8, 48, c=RC)
    for j in range(12):
        a = 2 * math.pi * j / 12
        mb.put(WE, bm_beam, (RC[0] + 4.55 * math.cos(a), RC[1] + 4.55 * math.sin(a), 1.8 * k + 0.3),
               (RC[0] + 4.55 * math.cos(a + 0.26), RC[1] + 4.55 * math.sin(a + 0.26), 1.8 * k + 1.5), 0.12)
mb.obj("MCR_Anillos_Auxiliares", C_PE)

print(
    "MS_CryoStands OK: %d objetos, bays %d | CS2 %s CS1 %s ST2 %s GSE %s"
    % (len(COLL.all_objects), nb, tuple(CS2), tuple(CS1), tuple(SC_POS), tuple(SC_GSE_PAD_POS))
)
