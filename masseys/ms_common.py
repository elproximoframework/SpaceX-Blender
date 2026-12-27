# -*- coding: utf-8 -*-
"""Utilidades comunes para la escena de MASSEY'S TEST SITE (Starbase) en Blender 5.1.

Reutiliza integramente `Blender/starfactory/sf_common.py` (exec, sin modificarlo) y sobrescribe
lo especifico de Massey's: coleccion raiz `MASSEYS`, constantes del sistema maestro y helpers extra
(tuberias en polilinea, anillos, materiales de hormigon con juntas/hollin, agua, vegetacion).

SISTEMA DE COORDENADAS MAESTRO (INFORME_TECNICO_MASSEYS_TANK_FARM.md, sec. 6), 1 u = 1 m:
  Origen (0,0,0) = centro geometrico del recinto original de Massey's (25.95100 N, -97.25000 W)
  +X = Este   -X = Oeste   +Y = Norte (Massey Way / TX-4)   -Y = Sur (Rio Grande)
  Z = 0.0  cota de la losa de hormigon   |   Z = -2.5  lamina de agua (resaca y Rio Grande)

Desplazamiento del conjunto Static Fire (coordenadas locales del informe de Static Fire, origen en
el eje del stand) -> maestras:  MSF_OFFSET = (-71.4, -138.2, 0.0).
  Se elige para que los 3 tanques de diluvio locales (X = 18.3 / 22.6 / 27.0) caigan exactamente en
  las X maestras de MTF_Water_H01..H03 (-53.1 / -48.8 / -44.4) y la trinchera (eje X maestro -68.5
  del informe de Tank Farm, +2.9 m de diferencia) desemboque a ~25 m de la ribera del Rio Grande.
"""
import os
if "MS_DIR" not in globals():
    MS_DIR = (
        os.path.dirname(os.path.abspath(__file__))
        if "__file__" in globals()
        else r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\masseys"
    )
if "SF_DIR" not in globals():
    for _cand in (
        MS_DIR,
        os.path.abspath(os.path.join(MS_DIR, "..", "starfactory")),
        r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starfactory",
    ):
        if os.path.isfile(os.path.join(_cand, "sf_common.py")):
            SF_DIR = _cand
            break
    else:
        raise FileNotFoundError("No se encontro sf_common.py en ninguno de los candidatos de SF_DIR")
exec(open(os.path.join(SF_DIR, "sf_common.py"), encoding="utf-8").read())
import numpy as np

ROOT = "MASSEYS"
MSF_OFFSET = Vector((-71.4, -138.2, 0.0))
Z_WATER = -2.5

# Constantes maestras compartidas para ms_00..ms_06 (coordenadas maestras en metros, Z-up)
CANONICAL_STARBASE_DIR = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase"
CC_POS = Vector((39.8, 88.3, 0.0))
SC_GSE_PAD_POS = Vector((55.5, 86.5, 0.0))
SC_POS = Vector((72.5, 83.5, 0.0))
SC_LVL2_JIG_POS = Vector((68.0, 62.0, 0.0))

# Huella de la parcela triangular SE (land swap, orden horario para plane_poly con N=(0,0,-1))
TRIANGLE_POLY = [
    (18.0, -158.0),
    (102.0, -46.0),
    (95.0, -86.0),
    (80.0, -118.0),
    (62.0, -142.0),
    (42.0, -158.0),
]

# Huella de la expansion Este al otro lado de la resaca/laguna (orden horario)
EAST_EXP_POLY = [
    (168.0, -118.0),
    (170.0, -55.0),
    (182.0, 5.0),
    (205.0, 35.0),
    (315.0, 28.0),
    (310.0, -148.0),
    (255.0, -168.0),
    (195.0, -168.0),
    (168.0, -150.0),
]
EAST_TRENCH_BOX = (172.0, 186.0, -118.0, -70.0)
NORTH_TENT_POS = (78.0, 145.0, 0.0)
PARKING_POS = (-48.0, 68.0, 0.0)

# Huella original de la peninsula (trazada sobre la ortofoto Airbus Pleiades 01, escala 0.53 m/px,
# centrada en el origen maestro). Coordenadas maestras (m).
_PX_PEN = [(1010, 150), (965, 158), (920, 175), (870, 210), (840, 260), (820, 320), (805, 400),
           (795, 500), (790, 600), (780, 700), (770, 780), (755, 860), (748, 925), (790, 935),
           (860, 928), (940, 920), (1000, 912), (1030, 892), (1055, 850), (1095, 785), (1140, 722),
           (1185, 668), (1213, 622), (1232, 560), (1245, 480), (1250, 400), (1245, 320),
           (1228, 250), (1200, 200), (1150, 165), (1090, 148)]
_S, _CX, _CY = 0.53, 1017.0, 545.0


def px2m(px, py):
    return ((px - _CX) * _S, -(py - _CY) * _S)


PENINSULA = [px2m(*p) for p in _PX_PEN]
PENINSULA.reverse()
# Ampliacion del borde SE para abarcar la parcela triangular (land swap) sin invadir RIVER ni RESACA
PENINSULA = (
    PENINSULA[:9]
    + [(102.5, -45.5), (97.5, -86.0), (83.0, -119.5), (64.5, -144.0), (43.0, -160.0)]
    + PENINSULA[12:]
)

# Ejes de agua (polilineas maestras + semiancho)
RIVER = [px2m(*p) for p in [(-1200, 870), (-400, 880), (100, 915), (400, 950), (700, 985), (1000, 1000),
                              (1300, 990), (1600, 930), (1800, 880), (1900, 800), (1960, 600),
                              (1975, 300), (1985, 0), (2000, -800), (2050, -1600)]]
RIVER_HW = 37.0
RESACA = [px2m(*p) for p in [(712, 975), (722, 880), (738, 780), (745, 600), (752, 420), (765, 300),
                               (800, 200), (850, 110), (920, 62), (1010, 48), (1100, 66), (1200, 100),
                               (1280, 160), (1312, 250), (1320, 400), (1302, 550), (1272, 680),
                               (1245, 780), (1228, 835)]]
RESACA_N = [px2m(*p) for p in [(1200, 100), (1230, 0), (1260, -300), (1300, -900)]]
RESACA_W = [px2m(*p) for p in [(850, 110), (830, 0), (790, -300), (720, -900)]]
RESACA_HW = 19.0


def get_coll(name, parent_name=None):
    """Igual que sf_common.get_coll pero con raiz MASSEYS."""
    if parent_name is None:
        parent_name = ROOT
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        if name == ROOT or not parent_name:
            bpy.context.scene.collection.children.link(c)
        else:
            get_coll(parent_name).children.link(c)
    return c


def clear_coll(name, parent_name=None):
    c = bpy.data.collections.get(name)
    if c:
        for o in list(c.all_objects):
            bpy.data.objects.remove(o, do_unlink=True)
    for blk in (bpy.data.meshes, bpy.data.curves, bpy.data.lights, bpy.data.cameras):
        for d in list(blk):
            if d.users == 0:
                blk.remove(d)
    return get_coll(name, parent_name)


def shift_coll(coll, off):
    """Traslada todos los objetos raiz de la coleccion (y subcolecciones) de locales a maestras."""
    for o in coll.all_objects:
        if o.parent is None:
            o.location = o.location + Vector(off)


# ------------------------------------------------------------------ GEOMETRIA EXTRA
def bm_cyl_dir(bm, p0, p1, r, segs=12, r2=None, caps=True):
    """Cilindro (o tronco de cono) entre dos puntos arbitrarios."""
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    L = d.length
    if L < 1e-6:
        return []
    q = Vector((0, 0, 1)).rotation_difference(d.normalized())
    res = bmesh.ops.create_cone(bm, cap_ends=caps, segments=segs, radius1=r,
                                radius2=r if r2 is None else r2, depth=L)
    M4 = Matrix.Translation((p0 + p1) / 2) @ q.to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=M4, verts=res['verts'])
    return res['verts']


def bm_sphere(bm, c, r, segs=10, rings=6):
    res = bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=r)
    bmesh.ops.translate(bm, vec=Vector(c), verts=res['verts'])
    return res['verts']


def bm_pipe(bm, pts, r, segs=12, elbows=True):
    """Tuberia en polilinea: tramos cilindricos + codos esfericos."""
    for a, b in zip(pts[:-1], pts[1:]):
        bm_cyl_dir(bm, a, b, r, segs)
    if elbows:
        for p in pts[1:-1]:
            bm_sphere(bm, p, r * 1.04, segs, max(4, segs // 2))


def bm_ring(bm, r_out, r_in, z0, z1, segs=48, outer_poly=0, c=(0.0, 0.0)):
    """Anillo (corona) cerrado. outer_poly>0: el contorno exterior es un poligono regular
    de ese numero de lados (inradio r_out); el interior siempre es circular."""
    vo, vi = [], []
    for k in range(segs):
        a = 2 * math.pi * k / segs
        if outer_poly:
            sector = 2 * math.pi / outer_poly
            aa = (a + sector / 2) % sector - sector / 2
            ro = r_out / math.cos(aa)
        else:
            ro = r_out
        vo.append((bm.verts.new((c[0] + ro * math.cos(a), c[1] + ro * math.sin(a), z0)),
                   bm.verts.new((c[0] + ro * math.cos(a), c[1] + ro * math.sin(a), z1))))
        vi.append((bm.verts.new((c[0] + r_in * math.cos(a), c[1] + r_in * math.sin(a), z0)),
                   bm.verts.new((c[0] + r_in * math.cos(a), c[1] + r_in * math.sin(a), z1))))
    for k in range(segs):
        j = (k + 1) % segs
        bm.faces.new((vo[k][0], vo[j][0], vo[j][1], vo[k][1]))       # exterior
        bm.faces.new((vi[j][0], vi[k][0], vi[k][1], vi[j][1]))       # interior
        bm.faces.new((vo[k][1], vo[j][1], vi[j][1], vi[k][1]))       # tapa sup
        bm.faces.new((vi[k][0], vi[j][0], vo[j][0], vo[k][0]))       # tapa inf


def bm_hull(bm, pts):
    vs = [bm.verts.new(p) for p in pts]
    bmesh.ops.convex_hull(bm, input=vs)
    return vs


def bm_tank_h(bm, c, L, r, axis='Y', segs=28):
    """Tanque horizontal con casquetes semiesfericos. L = longitud total incluidos casquetes."""
    c = Vector(c)
    body = max(L - 2 * r * 0.75, 0.1)
    ax = Vector((0, 1, 0)) if axis == 'Y' else Vector((1, 0, 0))
    bm_cyl_dir(bm, c - ax * body / 2, c + ax * body / 2, r, segs)
    for s in (-1, 1):
        res = bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=12, radius=r)
        S = Matrix.Diagonal((1, 1, 1, 1))
        if axis == 'Y':
            S = Matrix.Diagonal((1.0, 0.75, 1.0, 1.0))
        else:
            S = Matrix.Diagonal((0.75, 1.0, 1.0, 1.0))
        bmesh.ops.transform(bm, matrix=Matrix.Translation(c + ax * s * body / 2) @ S, verts=res['verts'])


def offset_poly(pts, d):
    """Desplaza un poligono antihorario hacia fuera una distancia d (inglete limitado)."""
    n = len(pts)
    out = []
    for i in range(n):
        p0, p1, p2 = Vector(pts[i - 1]), Vector(pts[i]), Vector(pts[(i + 1) % n])
        e1 = (p1 - p0).normalized(); e2 = (p2 - p1).normalized()
        n1 = Vector((e1.y, -e1.x)); n2 = Vector((e2.y, -e2.x))
        nm = (n1 + n2)
        if nm.length < 1e-6:
            nm = n1
        nm.normalize()
        k = 1.0 / max(0.35, nm.dot(n1))
        q = p1 + nm * d * k
        out.append((q.x, q.y))
    return out


# ------------------------------------------------------------------ CAMPOS 2D (numpy)
def np_seg_dist(P, A, B):
    """Distancia minima de los puntos P (N,2) a la polilinea A->B (segmentos)."""
    best = np.full(P.shape[0], 1e12)
    for a, b in zip(A, B):
        a = np.array(a); b = np.array(b)
        ab = b - a
        t = np.clip(((P - a) @ ab) / max(ab @ ab, 1e-9), 0.0, 1.0)
        q = a + t[:, None] * ab
        best = np.minimum(best, np.hypot(*(P - q).T))
    return best


def np_polyline_dist(P, pts):
    return np_seg_dist(P, pts[:-1], pts[1:])


def np_poly_dist(P, poly):
    return np_seg_dist(P, poly, poly[1:] + poly[:1])


def np_inside(P, poly):
    x, y = P[:, 0], P[:, 1]
    ins = np.zeros(P.shape[0], dtype=bool)
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]; x2, y2 = poly[(i + 1) % n]
        cond = ((y1 > y) != (y2 > y))
        xint = (x2 - x1) * (y - y1) / ((y2 - y1) if y2 != y1 else 1e-9) + x1
        ins ^= cond & (x < xint)
    return ins


def point_in_poly(x, y, poly):
    """Comprueba si un punto 2D (x, y) pertenece al interior del poligono poly."""
    ins = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xint = (x2 - x1) * (y - y1) / ((y2 - y1) if y2 != y1 else 1e-9) + x1
            if x < xint:
                ins = not ins
    return ins


def water_signed(P):
    """<0 dentro del agua (Rio Grande o resaca), >0 en tierra (m hasta la orilla)."""
    d = np_polyline_dist(P, RIVER) - RIVER_HW
    for line in (RESACA, RESACA_N, RESACA_W):
        d = np.minimum(d, np_polyline_dist(P, line) - RESACA_HW)
    return d


# ------------------------------------------------------------------ MATERIALES EXTRA
def _tc_obj(nt):
    """Coordenadas de objeto (= coordenadas locales del informe en objetos MSF_)."""
    tc = nt.nodes.new('ShaderNodeTexCoord')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    nt.links.new(tc.outputs['Object'], sep.inputs[0])
    return tc, sep


def _noise(nt, vec_out, scale, detail=4.0, rough=0.6):
    n = nt.nodes.new('ShaderNodeTexNoise')
    n.inputs['Scale'].default_value = scale
    n.inputs['Detail'].default_value = detail
    n.inputs['Roughness'].default_value = rough
    if vec_out is not None:
        nt.links.new(vec_out, n.inputs['Vector'])
    return n


def _mix_rgb(nt, fac, a, b):
    mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'
    if isinstance(fac, float):
        mx.inputs['Factor'].default_value = fac
    else:
        nt.links.new(fac, mx.inputs['Factor'])
    for sock, v in (('A', a), ('B', b)):
        if isinstance(v, str):
            mx.inputs[sock].default_value = hex2lin(v)
        else:
            nt.links.new(v, mx.inputs[sock])
    return mx.outputs['Result']


def _ramp_fac(nt, x, lo, hi):
    """smooth 0..1 de x entre lo y hi (Map Range smoothstep)."""
    mr = nt.nodes.new('ShaderNodeMapRange')
    mr.interpolation_type = 'SMOOTHSTEP'
    mr.inputs['From Min'].default_value = lo
    mr.inputs['From Max'].default_value = hi
    nt.links.new(x, mr.inputs['Value'])
    return mr.outputs['Result']


def mat_concrete(name, base, dark, joint='#8E8A82', period=6.0, jw=0.05, rough=0.85,
                 noise_scale=0.35, var=0.35, bump=0.12, world=False):
    """Hormigon industrial: variacion de ruido, juntas de dilatacion en cuadricula X/Y y bump."""
    m = new_mat(name); nt = m.node_tree; b = bsdf(m)
    if world:
        sep = _pos_xyz(nt)
        tc = nt.nodes.new('ShaderNodeNewGeometry'); vec = tc.outputs['Position']
    else:
        tc, sep = _tc_obj(nt); vec = tc.outputs['Object']
    n1 = _noise(nt, vec, noise_scale, 6.0, 0.62)
    f = _ramp_fac(nt, n1.outputs['Fac'], 0.5 - var / 2, 0.5 + var / 2)
    col = _mix_rgb(nt, f, base, dark)
    if period > 0:
        mj = _math(nt, 'MAXIMUM', band_mask(nt, _math(nt, 'ADD', sep.outputs['X'], v1=jw / 2), period, jw),
                   band_mask(nt, _math(nt, 'ADD', sep.outputs['Y'], v1=jw / 2), period, jw))
        col = _mix_rgb(nt, mj, col, joint)
    nt.links.new(col, b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = rough
    n2 = _noise(nt, vec, 9.0, 8.0, 0.7)
    bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = bump
    bp.inputs['Distance'].default_value = 0.02
    nt.links.new(n2.outputs['Fac'], bp.inputs['Height'])
    nt.links.new(bp.outputs['Normal'], b.inputs['Normal'])
    m.diffuse_color = hex2lin(base)
    return m


def mat_scorched(name, base='#4A4642', soot='#2B2826', z_lo=-5.0, z_hi=-1.0, rough=0.9, wet=0.0):
    """Hormigon chamuscado: mas oscuro (hollin) cuanto mas profundo (Z objeto) + manchas."""
    m = new_mat(name); nt = m.node_tree; b = bsdf(m)
    tc, sep = _tc_obj(nt)
    n1 = _noise(nt, tc.outputs['Object'], 0.25, 6.0, 0.65)
    fz = _ramp_fac(nt, sep.outputs['Z'], z_hi, z_lo)
    fn = _ramp_fac(nt, n1.outputs['Fac'], 0.35, 0.7)
    f = _math(nt, 'MINIMUM', _math(nt, 'ADD', _math(nt, 'MULTIPLY', fz, v1=0.75), _math(nt, 'MULTIPLY', fn, v1=0.45)), v1=1.0)
    col = _mix_rgb(nt, f, base, soot)
    nt.links.new(col, b.inputs['Base Color'])
    sub = nt.nodes.new('ShaderNodeMath'); sub.operation = 'SUBTRACT'
    sub.inputs[0].default_value = rough
    nt.links.new(_math(nt, 'MULTIPLY', fz, v1=wet), sub.inputs[1])
    nt.links.new(sub.outputs[0], b.inputs['Roughness'])
    n2 = _noise(nt, tc.outputs['Object'], 6.0, 8.0, 0.7)
    bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.2
    bp.inputs['Distance'].default_value = 0.03
    nt.links.new(n2.outputs['Fac'], bp.inputs['Height'])
    nt.links.new(bp.outputs['Normal'], b.inputs['Normal'])
    m.diffuse_color = hex2lin(base)
    return m


def mat_noisy(name, a, b_col, scale=0.08, rough=0.9, metal=0.0, bump=0.3, bump_scale=2.0, lo=0.35, hi=0.65):
    """Material generico con mezcla de dos colores por ruido (tierra, vegetacion, escollera)."""
    m = new_mat(name); nt = m.node_tree; b = bsdf(m)
    geo = nt.nodes.new('ShaderNodeNewGeometry')
    n1 = _noise(nt, geo.outputs['Position'], scale, 6.0, 0.6)
    col = _mix_rgb(nt, _ramp_fac(nt, n1.outputs['Fac'], lo, hi), a, b_col)
    nt.links.new(col, b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    if bump > 0:
        n2 = _noise(nt, geo.outputs['Position'], bump_scale, 8.0, 0.7)
        bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = bump
        bp.inputs['Distance'].default_value = 0.1
        nt.links.new(n2.outputs['Fac'], bp.inputs['Height'])
        nt.links.new(bp.outputs['Normal'], b.inputs['Normal'])
    m.diffuse_color = hex2lin(a)
    return m


def mat_water(name, col='#4F5A45'):
    m = new_mat(name); nt = m.node_tree; b = bsdf(m)
    b.inputs['Base Color'].default_value = hex2lin(col)
    b.inputs['Roughness'].default_value = 0.12
    b.inputs['Specular IOR Level'].default_value = 0.5
    geo = nt.nodes.new('ShaderNodeNewGeometry')
    mp = nt.nodes.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (1.0, 3.0, 1.0)
    nt.links.new(geo.outputs['Position'], mp.inputs['Vector'])
    n = _noise(nt, mp.outputs['Vector'], 0.6, 4.0, 0.55)
    bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.12
    bp.inputs['Distance'].default_value = 0.05
    nt.links.new(n.outputs['Fac'], bp.inputs['Height'])
    nt.links.new(bp.outputs['Normal'], b.inputs['Normal'])
    m.diffuse_color = hex2lin(col)
    return m


def mat_mesh_grid(name, base, wire, period=0.08, w=0.012, rough=0.85):
    """Malla metalica (Hesco / rejilla tramex) procedural en coordenadas de objeto, 3 ejes."""
    m = new_mat(name); nt = m.node_tree; b = bsdf(m)
    tc, sep = _tc_obj(nt)
    mk = None
    for a in 'XYZ':
        bm_ = band_mask(nt, sep.outputs[a], period, w)
        mk = bm_ if mk is None else _math(nt, 'MAXIMUM', mk, bm_)
    col = _mix_rgb(nt, mk, base, wire)
    nt.links.new(col, b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = 0.0
    m.diffuse_color = hex2lin(base)
    return m
