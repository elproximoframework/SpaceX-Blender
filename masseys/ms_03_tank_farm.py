# -*- coding: utf-8 -*-
"""Massey's Test Site - GRANJA DE TANQUES (estado 2025-2026).
Coleccion: MS_TankFarm (subcolecciones MS_TF_*)   Prefijo de objetos y materiales: MTF_
Fuente: referencias_masseys_tank_farm/INFORME_TECNICO_MASSEYS_TANK_FARM.md (+14 fotos).

Coordenadas MAESTRAS directas (origen = centro de la peninsula, +X Este, +Y Norte, Z = 0 losa).
Posiciones de la tabla 6 del informe, con estos AJUSTES documentados para evitar choques:
  - Megatanques LOX: paso 7.10 m (el informe da 6.65 m con O 6.8 m -> se solaparian), centrados en
    el mismo eje medio X = +51.6  ->  X = 37.4 / 44.5 / 51.6 / 58.7 / 65.8, Y = -4.9.
  - Bateria SE (LN2/LOX): desplazada 4 m al Oeste y 3 m al Norte para no invadir la escollera
    SE de la peninsula trazada en la ortofoto (X = 88.1 / 92.6 / 97.5).
  - Enclosed Flare System: en (-2.0, -180.0), vertice SE real de la explanada (la cota del informe,
    X = +20.8, cae fuera de la huella de la peninsula modelada).
  - Tanques secundarios CH4 y vaporizadores CH4 (sin cota en el informe): junto a los principales.
NO se duplican los 3 tanques de diluvio, el auxiliar ni la bateria GN2 / botellas HP N2 (ya estan en
MS_StaticFire / MS_SF_Diluvio con las mismas X maestras que MTF_Water_H01..H03 y MTF_HPN2_*).
Pipe rack A conecta con el empty MSF_Link_TankFarm del Static Fire (cruzando el muro Hesco en
puente alto); pipe rack B lleva LOX/LN2 hacia los futuros Cryo Stands (empty MTF_Link_CryoStands)
y un ramal al futuro Can Crusher (empty MTF_Link_CanCrusher). Ninguno de ellos se modela aqui.
"""
import os, random
exec(open(os.path.join(MS_DIR, "ms_common.py"), encoding="utf-8").read())
random.seed(23)

COLL = clear_coll("MS_TankFarm")
C_LOX = get_coll("MS_TF_LOX_LN2", "MS_TankFarm")
C_CH4 = get_coll("MS_TF_CH4", "MS_TankFarm")
C_PIP = get_coll("MS_TF_Pipes_Bunkers", "MS_TankFarm")
C_SRC = get_coll("MS_TF_Fuentes_Instancias", "MS_TankFarm")

# ------------------------------------------------------------------ MATERIALES (informe sec. 5)
m_white = mat_noisy("MTF_Tank_White", "#E6E8EB", "#D7DADD", scale=0.12, rough=0.32, metal=0.08, bump=0.0)
m_conc = mat_concrete("MTF_Concrete_Pad", "#B5B1A8", "#A29E95", joint="#8E8A82", period=6.0, jw=0.05)
m_cbk = mat_concrete("MTF_Concrete_Bunker", "#9E9B93", "#8E8B83", joint="#8A877F", period=3.2, jw=0.03)
m_dark = mat_basic("MTF_Steel_Dark", "#2C3035", rough=0.5, metal=0.78)
m_frost = mat_noisy("MTF_Cryo_Frost", "#F2F6FA", "#DCE4EA", scale=3.0, rough=0.78, metal=0.0, bump=0.4, bump_scale=12.0)
m_alu = mat_basic("MTF_Alu_Vaporizer", "#AEB5BC", rough=0.38, metal=0.85)
add_ribs(m_alu, axes='XY', period=0.08, strength=0.45)
m_black = mat_basic("MTF_Steel_Pipe_Black", "#23272B", rough=0.42, metal=0.75)
m_inox = mat_basic("MTF_Steel_Stainless", "#B8BFC6", rough=0.26, metal=0.92)
m_galv = mat_noisy("MTF_Steel_Galv", "#8A9199", "#7A8189", scale=0.5, rough=0.48, metal=0.8, bump=0.0)
m_yel = mat_basic("MTF_Safety_Yellow", "#E0A81B", rough=0.38, metal=0.1)
m_red = mat_basic("MTF_Valve_Red", "#B82925", rough=0.35, metal=0.2)
m_berm = mat_noisy("MTF_Gravel_Berm", "#8C7E6D", "#A39279", scale=0.15, rough=0.94, bump=0.6, bump_scale=2.0)
m_beacon = mat_basic("MTF_Beacon_Emit", "#FF3B2F", rough=0.2, emit="#FF3B2F", estr=8.0)
m_motor = mat_basic("MTF_Motor_Azul", "#2E4A6B", rough=0.4, metal=0.5)
m_cont = mat_banded("MTF_Contenedor", "#C9CDD1", "#A9AEB3", period=0.3, width=0.1, axis='X', rough=0.5, metal=0.4)
m_cont2 = mat_banded("MTF_Contenedor_Azul", "#2F5D8C", "#244A70", period=0.3, width=0.1, axis='Y', rough=0.5, metal=0.4)
m_panel = mat_basic("MTF_Panel_Caseta", "#E3E5E6", rough=0.5, metal=0.2)
m_hole = mat_basic("MTF_Hueco_Oscuro", "#0B0C0D", rough=0.9)
m_louv = mat_banded("MTF_Rejilla_Lamas", "#3A3E43", "#15171A", period=0.15, width=0.07, axis='Z', rough=0.5, metal=0.6)
m_grat = mat_mesh_grid("MTF_Grating_Galv", "#7E848A", "#4C5157", period=0.06, w=0.012, rough=0.5)
m_nave = mat_noisy("MTF_Nave_Metal_GrisClaro", "#C9CED3", "#B4BAC0", scale=0.3, rough=0.48, metal=0.62, bump=0.04, bump_scale=3.0)
add_ribs(m_nave, axes='X', period=0.35, strength=0.25)
m_nave_roof = mat_basic("MTF_Nave_Techo_Metal", "#D4D8DC", rough=0.42, metal=0.65)
m_ped_yel = mat_basic("MTF_Pedestal_Amarillo", "#E8A21C", rough=0.42, metal=0.15)
m_wood = mat_noisy("MTF_Madera_Calzos", "#856B4E", "#5E4933", scale=0.8, rough=0.88, bump=0.35, bump_scale=6.0)
m_tire = mat_basic("MTF_Neumatico_Oscuro", "#18191B", rough=0.85, metal=0.05)
m_cab_glass = mat_basic("MTF_Vidrio_Cabina", "#18222C", rough=0.08, metal=0.2)
MATS = [m_white, m_conc, m_dark, m_frost, m_galv, m_inox, m_yel, m_red, m_black, m_alu, m_motor, m_grat,
        m_nave, m_nave_roof, m_ped_yel, m_wood, m_tire, m_cab_glass]
W, CO, DK, FR, GV, IX, YE, RD, BK, AL, MO, GR, NV, NR, PY, WD, TR, GL = range(18)


class MB:
    """bmesh multi-material: asigna el indice de material a cada cara nueva (inmune a reuso de mempool)."""
    def __init__(self):
        self.bm = bmesh.new()

    def claim(self, mi):
        for f in self.bm.faces:
            if not f.tag:
                f.material_index = mi
                f.tag = True

    def put(self, mi, fn, *a, **k):
        fn(self.bm, *a, **k)
        self.claim(mi)

    def obj(self, name, coll, hidden=False):
        o = mesh_from_bm(name, self.bm, coll, MATS)
        if hidden:
            o.hide_render = True; o.hide_viewport = True
        return o


def ladder(mb, base, h, out, mi=GV, cage=True):
    """Escalera de gato vertical con aro quitamiedos. base=(x,y,z0); out=(dx,dy) hacia fuera."""
    b = Vector(base); o = Vector((out[0], out[1], 0)).normalized(); t = Vector((-o.y, o.x, 0))
    for s in (-0.22, 0.22):
        p = b + t * s
        mb.put(mi, bm_beam, p, p + Vector((0, 0, h)), 0.05)
    z = 0.3
    while z < h:
        mb.put(mi, bm_beam, b - t * 0.22 + Vector((0, 0, z)), b + t * 0.22 + Vector((0, 0, z)), 0.03)
        z += 0.3
    if cage:
        z = 2.4
        while z < h:
            pts = [b + t * (0.36 * math.cos(a)) + o * (0.36 * math.sin(a) + 0.02) + Vector((0, 0, z))
                   for a in [math.pi * k / 6 for k in range(7)]]
            for p0, p1 in zip(pts[:-1], pts[1:]):
                mb.put(mi, bm_beam, p0, p1, 0.03)
            z += 0.9
        for a in (0.0, math.pi / 2, math.pi):
            p = b + t * (0.36 * math.cos(a)) + o * (0.36 * math.sin(a) + 0.02)
            mb.put(mi, bm_beam, p + Vector((0, 0, 2.4)), p + Vector((0, 0, h)), 0.03)


def rail(mb, p0, p1, mi=YE, h=1.1):
    p0 = Vector(p0); p1 = Vector(p1)
    n = max(1, int((p1 - p0).length / 1.8))
    for j in range(n + 1):
        q = p0.lerp(p1, j / n)
        mb.put(mi, bm_box, (q.x, q.y, q.z + h / 2), (0.05, 0.05, h))
    for f in (1.0, 0.5):
        mb.put(mi, bm_beam, p0 + Vector((0, 0, h * f)), p1 + Vector((0, 0, h * f)), 0.04)


# ======================================================================================
# PROTOTIPOS (mallas compartidas, se instancian)
# ======================================================================================
def proto_tank_h(name, L, D, zc, n_saddles=4):
    """Tanque criogenico horizontal: barril + casquetes 2:1, anillos rigidizadores, cunas de
    hormigon + sillin de acero, arbol de valvulas/PRV, linea de llenado, escalera con jaula y
    plataforma superior en el testero de servicio (-Y)."""
    r = D / 2; mb = MB()
    mb.put(W, bm_tank_h, (0, 0, zc), L, r, 'Y', 32)
    body = L - 2 * r * 0.75
    n = max(2, int(body / 5.0))
    for i in range(n + 1):
        y = -body / 2 + body * i / n
        mb.put(W, bm_cyl_dir, (0, y - 0.09, zc), (0, y + 0.09, zc), r + 0.08, 32)
    ys = (-0.35 * L, -0.12 * L, 0.12 * L, 0.35 * L) if n_saddles == 4 else (-0.3 * L, 0.3 * L)
    for y in ys:
        h = zc - r * 0.82
        mb.put(CO, bm_box, (0, y, h / 2), (0.85 * D, 0.9, h))
        mb.put(DK, bm_box, (0, y, h + 0.12), (0.95 * D, 0.32, 0.5))
    ye = -L / 2                                                     # testero de servicio
    mb.put(DK, bm_box, (-r * 0.45, ye - 1.3, 0.7), (1.6, 1.3, 1.4))           # arbol de valvulas
    mb.put(RD, bm_cyl_dir, (-r * 0.45, ye - 1.3, 1.4), (-r * 0.45, ye - 1.3, 1.5), 0.3, 16)
    mb.put(FR, bm_pipe, [(-r * 0.45, ye + r * 0.3, zc - r * 0.55), (-r * 0.45, ye - 1.3, zc - r * 0.55),
                         (-r * 0.45, ye - 1.3, 1.4)], 0.16, 12)
    yv = ye + r * 0.75 + 0.8                                        # venteo / PRV en el lomo
    for dx in (-0.35, 0.35):
        mb.put(IX, bm_cyl_dir, (dx, yv, zc + r - 0.2), (dx, yv, zc + r + 1.4), 0.09, 10)
        mb.put(IX, bm_box, (dx, yv, zc + r + 1.5), (0.22, 0.22, 0.25))
    mb.put(IX, bm_pipe, [(0.0, yv + 1.2, zc + r - 0.1), (0.0, yv + 1.2, zc + r + 0.5), (r + 0.25, yv + 1.2, zc + r + 0.5),
                         (r + 0.25, yv + 1.2, 0.6)], 0.08, 10)
    lx = r * 0.45                                                    # escalera + plataforma superior
    ladder(mb, (lx, ye - 0.45, 0.0), zc + r + 1.15, (0, -1))
    yp0, yp1 = ye - 0.25, ye + r * 0.75 + 2.6
    zt = zc + r + 0.05
    mb.put(GR, bm_box, (lx * 0.5, (yp0 + yp1) / 2, zt), (1.3, yp1 - yp0, 0.08))
    for xx in (lx * 0.5 - 0.65, lx * 0.5 + 0.65):
        rail(mb, (xx, yp0, zt), (xx, yp1, zt), YE)
    for xx in (lx * 0.5 - 0.6, lx * 0.5 + 0.6):
        mb.put(GV, bm_beam, (xx, yp0 + 0.2, zt), (xx, ye + 0.3, zc + r * 0.3), 0.08)
    return mb.obj(name, C_SRC, hidden=True)


def proto_tank_v(name, D, H, skirt=2.2, ring_platform=None):
    """Tanque criogenico vertical: zapata, faldon con puerta, cuerpo, cupula 2:1, bajantes,
    escalera con jaula, plataforma superior y anillo de servicio opcional."""
    r = D / 2; mb = MB()
    mb.put(CO, bm_cyl, (0, 0, 0.2), r * 1.3, 0.4, 'Z', 8)
    z0 = 0.4; zs = z0 + skirt; zb = H - 0.25 * D
    mb.put(DK, bm_cyl, (0, 0, (z0 + zs) / 2), r * 0.98, skirt, 'Z', 28)
    mb.put(DK, bm_box, (0, -r, z0 + 0.9), (0.8, 0.12, 1.8))
    mb.put(W, bm_cyl, (0, 0, (zs + zb) / 2), r, zb - zs, 'Z', 32)
    res = bmesh.ops.create_uvsphere(mb.bm, u_segments=32, v_segments=12, radius=r)
    for v in res['verts']:
        if v.co.z < 0:
            v.co.z = 0
        v.co.z = v.co.z * 0.5 + zb
    mb.claim(W)
    for k in range(3):                                              # anillos
        z = zs + (zb - zs) * (k + 1) / 4
        mb.put(W, bm_cyl, (0, 0, z), r + 0.06, 0.15, 'Z', 32)
    for a in (-1.9, -1.25):                                         # bajantes
        x, y = (r + 0.2) * math.cos(a), (r + 0.2) * math.sin(a)
        mb.put(IX, bm_pipe, [(x, y, 0.6), (x, y, zb + 0.2), (x * 0.5, y * 0.5, H + 0.15)], 0.08, 10)
    ladder(mb, (r + 0.45, 0, z0), H - z0 + 0.9, (1, 0))
    mb.put(GR, bm_box, (r * 0.35, 0, H + 0.05), (1.6, 1.6, 0.08))
    for (a, b) in (((-0.45 + r * 0.35, -0.8), (0.45 + r * 0.35 + 0.6, -0.8)), ((-0.45 + r * 0.35, 0.8), (0.45 + r * 0.35 + 0.6, 0.8))):
        rail(mb, (a[0], a[1], H + 0.09), (b[0], b[1], H + 0.09), YE)
    if ring_platform:
        Rp, zr = ring_platform
        mb.put(GR, bm_ring, Rp, r, zr - 0.08, zr, 48)
        for k in range(16):
            a = 2 * math.pi * k / 16
            mb.put(YE, bm_box, (Rp * math.cos(a), Rp * math.sin(a), zr + 0.55), (0.05, 0.05, 1.1))
            mb.put(GV, bm_beam, (r * math.cos(a), r * math.sin(a), zr - 1.2), (Rp * math.cos(a), Rp * math.sin(a), zr - 0.08), 0.08)
        for k in range(48):
            a0 = 2 * math.pi * k / 48; a1 = 2 * math.pi * (k + 1) / 48
            mb.put(YE, bm_beam, (Rp * math.cos(a0), Rp * math.sin(a0), zr + 1.1), (Rp * math.cos(a1), Rp * math.sin(a1), zr + 1.1), 0.04)
    return mb.obj(name, C_SRC, hidden=True)


def proto_vaporizer(name, WX=2.9, WY=2.7, H=7.5, n=6):
    """Vaporizador ambiental: bastidor galvanizado + matriz n x n de tubos aleteados (4 placas
    cruzadas = 8 aletas por tubo), cabezales y base escarchada."""
    mb = MB()
    zb = 0.5; zt = H - 0.3
    for sx in (-1, 1):
        for sy in (-1, 1):
            mb.put(GV, bm_box, (sx * (WX / 2 - 0.06), sy * (WY / 2 - 0.06), H / 2), (0.12, 0.12, H))
    for z in (zb, zt + 0.1):
        for sy in (-1, 1):
            mb.put(GV, bm_box, (0, sy * (WY / 2 - 0.06), z), (WX, 0.1, 0.12))
        for sx in (-1, 1):
            mb.put(GV, bm_box, (sx * (WX / 2 - 0.06), 0, z), (0.1, WY, 0.12))
    px, py = (WX - 0.4) / n, (WY - 0.4) / n
    for i in range(n):
        for j in range(n):
            x = -WX / 2 + 0.2 + px * (i + 0.5); y = -WY / 2 + 0.2 + py * (j + 0.5)
            for (z0, z1, mi) in ((zb + 0.15, 1.9, FR), (1.9, zt, AL)):
                for k in range(4):
                    a = math.pi * k / 4
                    mb.put(mi, bm_box, (x, y, (z0 + z1) / 2), (min(px, py) * 0.88, 0.014, z1 - z0), Matrix.Rotation(a, 3, 'Z'))
    for j in range(n):
        y = -WY / 2 + 0.2 + py * (j + 0.5)
        mb.put(FR, bm_cyl_dir, (-WX / 2 + 0.1, y, zb + 0.1), (WX / 2 - 0.1, y, zb + 0.1), 0.08, 8)
        mb.put(AL, bm_cyl_dir, (-WX / 2 + 0.1, y, zt + 0.05), (WX / 2 - 0.1, y, zt + 0.05), 0.07, 8)
    mb.put(FR, bm_cyl_dir, (-WX / 2, WY / 2 - 0.15, zb + 0.1), (-WX / 2, WY / 2 + 0.8, zb + 0.1), 0.12, 10)
    return mb.obj(name, C_SRC, hidden=True)


def proto_pump_skid(name):
    mb = MB()
    for sx in (-1.85, 1.85):
        mb.put(DK, bm_box, (sx, 0, 0.15), (0.3, 8.0, 0.3))
    for y in (-3.6, -1.2, 1.2, 3.6):
        mb.put(DK, bm_box, (0, y, 0.15), (4.0, 0.25, 0.3))
    mb.put(GR, bm_box, (0, 0, 0.32), (4.0, 8.0, 0.05))
    for k, y in enumerate((-2.4, 0.0, 2.4)):
        mb.put(FR, bm_cyl_dir, (-1.3, y, 0.9), (0.1, y, 0.9), 0.38, 16)
        mb.put(MO, bm_cyl_dir, (0.15, y, 0.9), (1.4, y, 0.9), 0.33, 16)
        mb.put(DK, bm_box, (0.3, y, 0.55), (2.6, 0.7, 0.4))
        mb.put(FR, bm_pipe, [(-0.6, y, 1.25), (-0.6, y, 1.9), (-1.6, y, 1.9)], 0.12, 10)
        mb.put(RD, bm_cyl_dir, (-0.6, y + 0.15, 1.6), (-0.6, y + 0.25, 1.6), 0.18, 12)
    mb.put(FR, bm_cyl_dir, (-1.6, -3.4, 1.9), (-1.6, 3.4, 1.9), 0.22, 14)
    mb.put(FR, bm_cyl_dir, (-1.6, -3.4, 0.7), (-1.6, 3.4, 0.7), 0.25, 14)
    mb.put(DK, bm_box, (1.5, 3.4, 1.2), (0.6, 0.8, 1.8))
    for (a, b) in (((-2.0, -4.0), (2.0, -4.0)), ((2.0, -4.0), (2.0, 4.0)), ((2.0, 4.0), (-2.0, 4.0))):
        rail(mb, (a[0], a[1], 0.35), (b[0], b[1], 0.35), YE)
    return mb.obj(name, C_SRC, hidden=True)


def proto_subcooler(name, WX=2.9, LY=8.2, D=1.8, LC=6.0):
    mb = MB()
    for sx in (-1, 1):
        mb.put(DK, bm_box, (sx * (WX / 2 - 0.15), 0, 0.15), (0.3, LY, 0.3))
    mb.put(GR, bm_box, (0, 0, 0.32), (WX, LY, 0.05))
    zc = 0.35 + 0.5 + D / 2
    mb.put(W, bm_tank_h, (0, 0, zc), LC, D / 2, 'Y', 24)
    for y in (-LC * 0.3, LC * 0.3):
        mb.put(DK, bm_box, (0, y, 0.35 + 0.35), (D * 0.8, 0.3, 0.8))
    for y in (-2.0, 0.0, 2.0):
        mb.put(FR, bm_pipe, [(0, y, zc + D / 2 - 0.1), (0, y, zc + D / 2 + 0.6), (WX / 2 - 0.3, y, zc + D / 2 + 0.6),
                             (WX / 2 - 0.3, y, 0.6)], 0.1, 10)
        mb.put(RD, bm_cyl_dir, (WX / 2 - 0.3, y + 0.1, 1.6), (WX / 2 - 0.3, y + 0.2, 1.6), 0.16, 12)
    for (a, b) in (((-WX / 2, -LY / 2), (WX / 2, -LY / 2)), ((-WX / 2, LY / 2), (WX / 2, LY / 2))):
        rail(mb, (a[0], a[1], 0.35), (b[0], b[1], 0.35), YE)
    return mb.obj(name, C_SRC, hidden=True)


def proto_bay(name, width, h, levels=2):
    """Portico en H de pipe rack (ancho perpendicular a la traza = eje X local)."""
    mb = MB()
    for sx in (-1, 1):
        mb.put(GV, bm_box, (sx * width / 2, 0, h / 2), (0.25, 0.25, h))
        mb.put(CO, bm_box, (sx * width / 2, 0, 0.1), (0.6, 0.6, 0.2))
    mb.put(GV, bm_box, (0, 0, h), (width + 0.3, 0.25, 0.3))
    if levels > 1:
        mb.put(GV, bm_box, (0, 0, h * 0.55), (width + 0.3, 0.2, 0.22))
    for sx in (-1, 1):
        mb.put(GV, bm_beam, (sx * width / 2, 0, h * 0.75), (sx * (width / 2 - 0.7), 0, h - 0.1), 0.1)
    return mb.obj(name, C_SRC, hidden=True)


def proto_container(name, mat, L=6.06, Wd=2.44, Hh=2.59):
    bm = bmesh.new()
    bm_box(bm, (0, 0, Hh / 2), (L, Wd, Hh))
    o = mesh_from_bm(name, bm, C_SRC, mat)
    o.hide_render = True; o.hide_viewport = True
    return o


def proto_tank_h_ribbed(name, L, D, zc, n_ribs=14, n_saddles=4):
    """Tanque horizontal con aros/costillas rigidizadoras exteriores prominentes (011_03m02s.jpg)."""
    r = D / 2; mb = MB()
    mb.put(W, bm_tank_h, (0, 0, zc), L, r, 'Y', 32)
    body = L - 2 * r * 0.75
    for i in range(n_ribs):
        y = -body * 0.48 + body * 0.96 * i / max(1, n_ribs - 1)
        mb.put(W, bm_cyl_dir, (0, y - 0.11, zc), (0, y + 0.11, zc), r + 0.28, 32)
    ys = (-0.35 * L, -0.12 * L, 0.12 * L, 0.35 * L) if n_saddles == 4 else (-0.3 * L, 0.3 * L)
    for y in ys:
        h = zc - r * 0.82
        mb.put(CO, bm_box, (0, y, h / 2), (0.85 * D, 0.9, h))
        mb.put(DK, bm_box, (0, y, h + 0.12), (0.95 * D, 0.32, 0.5))
    ye = -L / 2
    mb.put(DK, bm_box, (-r * 0.45, ye - 1.3, 0.7), (1.6, 1.3, 1.4))
    mb.put(RD, bm_cyl_dir, (-r * 0.45, ye - 1.3, 1.4), (-r * 0.45, ye - 1.3, 1.5), 0.3, 16)
    mb.put(FR, bm_pipe, [(-r * 0.45, ye + r * 0.3, zc - r * 0.55), (-r * 0.45, ye - 1.3, zc - r * 0.55),
                         (-r * 0.45, ye - 1.3, 1.4)], 0.16, 12)
    yv = ye + r * 0.75 + 0.8
    for dx in (-0.35, 0.35):
        mb.put(IX, bm_cyl_dir, (dx, yv, zc + r - 0.2), (dx, yv, zc + r + 1.4), 0.09, 10)
        mb.put(IX, bm_box, (dx, yv, zc + r + 1.5), (0.22, 0.22, 0.25))
    lx = r * 0.45
    ladder(mb, (lx, ye - 0.45, 0.0), zc + r + 1.15, (0, -1))
    yp0, yp1 = ye - 0.25, ye + r * 0.75 + 2.6
    zt = zc + r + 0.05
    mb.put(GR, bm_box, (lx * 0.5, (yp0 + yp1) / 2, zt), (1.3, yp1 - yp0, 0.08))
    for xx in (lx * 0.5 - 0.65, lx * 0.5 + 0.65):
        rail(mb, (xx, yp0, zt), (xx, yp1, zt), YE)
    return mb.obj(name, C_SRC, hidden=True)


def proto_tank_sphere_v(name, D, H, skirt=2.6):
    """Deposito vertical/esferico sobre faldon y zapata de hormigon (sector sur Y~18..40, 009_02m29s.jpg)."""
    r = D / 2; mb = MB()
    mb.put(CO, bm_cyl, (0, 0, 0.22), r * 1.28, 0.44, 'Z', 8)
    z0 = 0.44; zs = z0 + skirt; zc = zs + (H - zs) * 0.52
    # Faldon cilindrico + patas de refuerzo
    mb.put(DK, bm_cyl, (0, 0, (z0 + zs) / 2), r * 0.84, skirt, 'Z', 24)
    for k in range(6):
        a = 2 * math.pi * k / 6
        mb.put(DK, bm_beam, (r * 0.92 * math.cos(a), r * 0.92 * math.sin(a), z0),
               (r * 0.88 * math.cos(a), r * 0.88 * math.sin(a), zc), 0.22)
    # Cuerpo esferico / elipsoidal ancho + anillo ecuatorial
    res = bmesh.ops.create_uvsphere(mb.bm, u_segments=32, v_segments=16, radius=r)
    rz_s = max(1.0, (H - zs) / D)
    bmesh.ops.transform(mb.bm, matrix=Matrix.Translation((0, 0, zc)) @ Matrix.Diagonal((1.0, 1.0, rz_s, 1.0)),
                        verts=res['verts'])
    mb.claim(W)
    mb.put(W, bm_cyl, (0, 0, zc), r + 0.1, 0.18, 'Z', 32)
    top_z = zc + r * rz_s
    for a in (-2.0, -1.3):
        x, y = (r + 0.2) * math.cos(a), (r + 0.2) * math.sin(a)
        mb.put(IX, bm_pipe, [(x, y, 0.6), (x, y, zc), (x * 0.45, y * 0.45, top_z + 0.2)], 0.09, 10)
    ladder(mb, (r + 0.35, 0, z0), top_z - z0 + 0.9, (1, 0))
    mb.put(GR, bm_box, (r * 0.35, 0, top_z + 0.06), (1.6, 1.6, 0.08))
    rail(mb, (r * 0.35 - 0.8, -0.8, top_z + 0.1), (r * 0.35 + 0.8, -0.8, top_z + 0.1), YE)
    rail(mb, (r * 0.35 - 0.8, 0.8, top_z + 0.1), (r * 0.35 + 0.8, 0.8, top_z + 0.1), YE)
    return mb.obj(name, C_SRC, hidden=True)


def proto_tanker_truck(name):
    """Camion cisterna criogenico (16.5 m largo, orientado -Y cabina / +Y boca de descarga)."""
    mb = MB()
    # Semirremolque cisterna (Y = -2.8 .. +8.2)
    mb.put(W, bm_tank_h, (0, 2.7, 2.15), 11.0, 1.15, 'Y', 24)
    mb.put(DK, bm_box, (0, 3.0, 0.92), (1.4, 9.6, 0.24))                   # bastidor
    mb.put(IX, bm_box, (0, 8.1, 1.45), (2.25, 0.65, 1.35))                 # armario trasero valvulas
    mb.put(RD, bm_cyl_dir, (-0.35, 8.45, 1.35), (-0.35, 8.58, 1.35), 0.12, 10)
    mb.put(RD, bm_cyl_dir, (0.35, 8.45, 1.35), (0.35, 8.58, 1.35), 0.12, 10)
    mb.put(YE, bm_box, (-1.18, 2.7, 1.75), (0.04, 8.5, 0.12))
    mb.put(YE, bm_box, (1.18, 2.7, 1.75), (0.04, 8.5, 0.12))
    for sx in (-0.8, 0.8):                                                 # patas de apoyo
        mb.put(DK, bm_box, (sx, -1.2, 0.52), (0.14, 0.14, 0.85))
    # Tractora (Y = -8.2 .. -2.6)
    mb.put(DK, bm_box, (0, -4.8, 0.85), (1.2, 5.4, 0.3))                   # chasis
    mb.put(W, bm_box, (0, -6.55, 1.85), (2.4, 2.2, 1.4))                   # morro + cabina
    mb.put(W, bm_box, (0, -5.65, 2.25), (2.4, 2.3, 2.1))                   # dormitorio / techo
    mb.put(GL, bm_box, (0, -6.78, 2.35), (2.1, 0.12, 0.72))                # parabrisas
    mb.put(IX, bm_box, (0, -7.68, 1.6), (1.5, 0.1, 0.95))                  # parrilla cromada
    mb.put(IX, bm_box, (0, -7.7, 0.75), (2.45, 0.22, 0.35))                # parachoques
    for sx in (-1.15, 1.15):                                               # escapes verticales
        mb.put(IX, bm_cyl_dir, (sx, -4.7, 1.2), (sx, -4.7, 3.65), 0.07, 10)
    for y in (-7.0, -4.4, -3.2, 5.8, 7.0):                                 # ejes con ruedas
        for sx in (-1.05, 1.05):
            mb.put(TR, bm_cyl, (sx, y, 0.52), 0.52, 0.32, 'X', 16)
            mb.put(IX, bm_cyl, (sx + (0.05 if sx > 0 else -0.05), y, 0.52), 0.26, 0.34, 'X', 12)
    return mb.obj(name, C_SRC, hidden=True)


# ======================================================================================
# 0. LOSAS DE HORMIGON BAJO LA GRANJA
# ======================================================================================
PAD_E = [(24.0, -44.0), (97.0, -44.0), (108.0, -20.0), (114.0, 10.0), (119.0, 40.0), (119.5, 88.0), (24.0, 88.0)]
plane_poly("MTF_Losa_Granja_LOX_LN2", PAD_E, (0, 0, 0.0), (1, 0, 0), (0, 1, 0), m_conc, COLL, depth=0.4, N=(0, 0, -1))
box("MTF_Losa_Bahia_Cisternas", 34.0, 68.0, -60.0, -44.0, -0.4, 0.0, m_conc, COLL)
box("MTF_Losa_Nave_SF", -51.5, -31.5, -107.5, -73.0, -0.35, 0.0, m_conc, COLL)
box("MTF_Losa_Granja_CH4", -16.0, 26.0, -118.0, -48.0, -0.4, 0.0, m_conc, COLL)
box("MTF_Losa_Antorcha", -6.0, 2.0, -184.0, -176.0, -0.4, 0.0, m_conc, COLL)

# ======================================================================================
# 1. SECTOR ESTE: MEGATANQUES LOX + BATERIAS SE/NE + SECTOR SUR Y~18..40 + CISTERNAS
# ======================================================================================
P_LOX = proto_tank_h("MTF_TankH_Proto_LOX", 50.5, 6.8, 4.2)
P_LN2_NE = proto_tank_h("MTF_TankH_Proto_NE_34", 34.0, 4.0, 2.8)
P_LN2_NE_RIB = proto_tank_h_ribbed("MTF_TankH_Proto_NE_29_Ribbed", 29.5, 4.4, 3.0, n_ribs=14)
P_SE38 = proto_tank_h("MTF_TankH_Proto_SE_38", 38.0, 4.1, 2.85)
LOX_X = (37.4, 44.5, 51.6, 58.7, 65.8); LOX_Y = -4.9
for i, x in enumerate(LOX_X):
    instance(P_LOX, "MTF_LOX_H%02d" % (i + 1), (x, LOX_Y, 0), C_LOX)

# Bloque NE (junto a Supercrusher #2, 011_03m02s.jpg): 3 blancos lisos + 1 exterior con aros/costillas prominentes
# Despejado > 10 m al Este de SC_POS (72.5, 83.5) y > 3 m al Norte de PipeRack B (Y = 39.5)
for i, x in enumerate((93.8, 100.2, 106.6)):
    instance(P_LN2_NE, "MTF_LN2_NE%02d" % (i + 1), (x, 59.5, 0), C_LOX)
instance(P_LN2_NE_RIB, "MTF_LN2_NE04_Ribbed", (113.8, 58.0, 0), C_LOX)

# Bloque E/SE (junto a resaca, 007_02m09s.jpg): 4 tanques horizontales paralelos (LN2 en reconversion a LOX)
# Estrictamente dentro de PAD_E sin invadir escollera ni TRIANGLE_POLY (Y = -24.0 .. +14.0)
SE = [("MTF_LN2_SE%02d" % (i + 1), P_SE38, x, -5.0, 38.0) for i, x in enumerate((83.5, 88.8, 94.1, 99.4))]
for nm, pr, x, y, L in SE:
    instance(pr, nm, (x, y, 0), C_LOX)

# Eliminados MTF_LN2_NC01..03 (corredor Y > 52 despejado para SC_LVL2_JIG_POS = (68.0, 62.0))
# Sector sur (Y ~ 18..40, 009_02m29s.jpg): dos depositos verticales/esfericos + pasillo de tuberias reales
P_SPH_S = proto_tank_sphere_v("MTF_TankSph_Proto_46x98", 4.6, 9.8, skirt=2.3)
P_SPH_L = proto_tank_sphere_v("MTF_TankSph_Proto_60x118", 6.0, 11.8, skirt=2.8)
instance(P_SPH_S, "MTF_LN2_SectorS_V01", (46.5, 30.5, 0), C_LOX)
instance(P_SPH_L, "MTF_LN2_SectorS_V02", (63.0, 29.5, 0), C_LOX, rot_z=math.pi * 0.5)

P_VAP = proto_vaporizer("MTF_Vaporizer_Unit")
k = 0
for y in (26.1, 21.7):
    for x in (92.3, 95.7, 99.2, 102.7):
        k += 1
        instance(P_VAP, "MTF_Vap_%02d" % k, (x, y, 0), C_LOX)
for (x, y) in ((107.1, 29.5), (107.3, 33.8)):
    k += 1
    instance(P_VAP, "MTF_Vap_%02d" % k, (x, y, 0), C_LOX)
P_V51 = proto_tank_v("MTF_TankV_Proto_51x13", 5.1, 13.0)
P_V38 = proto_tank_v("MTF_TankV_Proto_38x8", 3.8, 8.0, skirt=1.8)
instance(P_V51, "MTF_LN2_AuxV01", (94.7, 33.2, 0), C_LOX)
instance(P_V38, "MTF_LN2_AuxV02", (101.5, 33.2, 0), C_LOX, rot_z=math.pi)
# columnas verticales de proceso al oeste de la bateria LOX
P_COL = proto_tank_v("MTF_TankV_Proto_Columna_22x11", 2.2, 11.0, skirt=1.5)
instance(P_COL, "MTF_LOX_Columna_01", (30.0, 6.0, 0), C_LOX, rot_z=math.pi)
instance(P_COL, "MTF_LOX_Columna_02", (30.0, 10.5, 0), C_LOX, rot_z=math.pi)

# skids de bombas criogenicas
P_PUMP = proto_pump_skid("MTF_Pump_Skid_Proto")
for nm, (x, y, rz) in (("MTF_Pump_Skid_LOX_S", (31.0, -27.0, 0.0)), ("MTF_Pump_Skid_LOX_N", (31.5, 18.0, 0.0)),
                       ("MTF_Pump_Skid_LN2_C", (80.0, 29.0, math.pi / 2)), ("MTF_Pump_Skid_SE", (77.5, -30.0, 0.0)),
                       ("MTF_Pump_Skid_CH4", (-3.0, -82.0, 0.0))):
    instance(P_PUMP, nm, (x, y, 0), C_CH4 if "CH4" in nm else C_LOX, rot_z=rz)

# 2 camiones cisterna en bahia de descarga frente a los 5 tanques LOX (006_02m04s.jpg)
P_TRUCK = proto_tanker_truck("MTF_Cisterna_Proto")
instance(P_TRUCK, "MTF_Cisterna_LOX_01", (45.5, -47.8, 0), C_LOX)
instance(P_TRUCK, "MTF_Cisterna_LOX_02", (56.5, -48.8, 0), C_LOX)

# colectores frios de los megatanques LOX (norte y sur), bajantes NE/SE y mangueras de descarga
mb = MB()
for x in LOX_X:
    mb.put(FR, bm_pipe, [(x, 18.8, 2.2), (x, 23.0, 2.2)], 0.25, 14)
    mb.put(FR, bm_pipe, [(x, -28.4, 2.15), (x, -35.8, 2.15)], 0.25, 14)
mb.put(FR, bm_cyl_dir, (35.5, 23.0, 2.2), (67.5, 23.0, 2.2), 0.3, 16)
for x in (36.0, 41.0, 48.0, 55.0, 62.0, 67.0):
    mb.put(DK, bm_box, (x, 23.0, 0.95), (0.2, 0.2, 1.9)); mb.put(DK, bm_box, (x, 23.0, 1.9), (1.0, 0.3, 0.1))
for nm, pr, x, y, L in SE:
    yt = y - L / 2
    mb.put(FR, bm_pipe, [(x, yt + 1.0, 2.15), (x, -35.8, 2.15)], 0.18, 12)
    mb.put(FR, bm_pipe, [(x, y + L / 2 - 1.0, 2.15), (x, 20.5, 2.15)], 0.16, 12)
# Bajantes sur (Y=39.5) y colector norte (Y=77.5) del Bloque NE
for x, yc_ne, L_ne in ((93.8, 59.5, 34.0), (100.2, 59.5, 34.0), (106.6, 59.5, 34.0), (113.8, 58.0, 29.5)):
    yt = yc_ne - L_ne / 2
    yn = yc_ne + L_ne / 2
    mb.put(FR, bm_pipe, [(x, yt + 1.0, 2.15), (x, 40.8, 2.15)], 0.15, 12)
    mb.put(FR, bm_pipe, [(x, yn - 0.8, 2.15), (x, 77.6, 2.15)], 0.15, 12)
mb.put(FR, bm_cyl_dir, (90.0, 77.6, 2.15), (114.2, 77.6, 2.15), 0.2, 14)
mb.put(DK, bm_box, (88.5, 68.0, 0.9), (2.4, 6.0, 1.8))                    # skid auxiliar NE (despejado de SC_POS)
# colector de los vaporizadores hacia el rack B
mb.put(FR, bm_pipe, [(90.5, 28.6, 1.0), (104.5, 28.6, 1.0), (104.5, 37.6, 1.0), (104.5, 37.6, 2.15), (104.5, 38.2, 2.15)], 0.2, 12)
for x in (92.3, 95.7, 99.2, 102.7):
    mb.put(DK, bm_box, (x, 28.6, 0.4), (0.2, 0.3, 0.8))
# Mangueras flexibles de descarga de las cisternas hacia colector sur LOX
for x, yc in ((45.5, -39.4), (56.5, -40.4)):
    mb.put(IX, bm_pipe, [(x, yc, 1.35), (x, -38.4, 0.6), (x, -35.8, 2.15)], 0.08, 10)
mb.obj("MTF_Colectores_LOX_LN2", C_LOX)

# Tuberias del sistema generador de gas de oxigeno (O2 Gas Gen / reconversion LN2 -> LOX en bloque E/SE, 007_02m09s.jpg)
mb = MB()
# Cabezales paralelos sur (Y=-32.5..-35.8) y norte (Y=20.5) uniendo los 4 tanques SE al sistema LOX principal
mb.put(IX, bm_pipe, [(73.5, -32.2, 1.85), (100.5, -32.2, 1.85)], 0.16, 12)
mb.put(FR, bm_pipe, [(65.8, -33.4, 2.15), (100.5, -33.4, 2.15)], 0.20, 14)
mb.put(IX, bm_pipe, [(73.5, 20.5, 1.85), (100.5, 20.5, 1.85)], 0.15, 12)
for x in (83.5, 88.8, 94.1, 99.4):
    mb.put(IX, bm_pipe, [(x + 0.5, -24.0, 1.85), (x + 0.5, -32.2, 1.85)], 0.12, 10)
    mb.put(RD, bm_cyl_dir, (x + 0.5, -28.0, 1.85), (x + 0.5, -28.0, 2.45), 0.14, 12)
    mb.put(RD, bm_cyl_dir, (x, -29.5, 2.15), (x, -29.5, 2.75), 0.14, 12)
# Unidad generadora de gas O2 y colector vertical en pasillo entre LOX_H05 y SE01 (X=73.5..77.0)
mb.put(IX, bm_cyl, (75.2, -23.5, 2.1), 0.75, 3.8, 'Z', 18)                 # camara/tambor generador de gas O2
mb.put(DK, bm_box, (75.2, -23.5, 0.35), (2.2, 2.2, 0.7))
mb.put(IX, bm_pipe, [(75.2, -23.5, 3.9), (75.2, -23.5, 4.6), (74.0, -23.5, 4.6), (74.0, -32.2, 1.85)], 0.14, 12)
mb.put(FR, bm_pipe, [(73.6, -27.5, 1.4), (73.6, 20.5, 1.4), (73.6, 23.0, 2.2), (65.8, 23.0, 2.2)], 0.16, 12)
mb.put(IX, bm_pipe, [(74.4, -27.5, 1.75), (74.4, 20.5, 1.75)], 0.12, 10)
for yy in (-32.2, -24.0, -14.0, -4.0, 6.0, 16.0, 20.5):
    mb.put(DK, bm_box, (74.0, yy, 0.65), (1.8, 0.3, 1.3))
for xx in (79.0, 86.0, 92.0, 97.0):
    mb.put(DK, bm_box, (xx, -32.8, 0.9), (0.35, 2.0, 1.8))
mb.obj("MTF_O2_GasGen_Piping", C_LOX)

# Pasillos reales de tuberias en el sector sur (Y ~ 18..40, 009_02m29s.jpg) enlazando depositos esfericos, LOX y Rack B
mb = MB()
# Corredor longitudinal E-O a lo largo de Y = 35.8 (paralelo a PipeRack B) y enlaces a Y = 23.0 / 39.5
mb.put(FR, bm_pipe, [(33.0, 35.6, 2.05), (86.0, 35.6, 2.05)], 0.2, 14)
mb.put(IX, bm_pipe, [(33.0, 36.4, 2.05), (86.0, 36.4, 2.05)], 0.14, 12)
mb.put(FR, bm_pipe, [(46.5, 28.2, 1.5), (46.5, 23.0, 2.2)], 0.18, 12)
mb.put(IX, bm_pipe, [(47.2, 32.8, 1.5), (47.2, 36.4, 2.05)], 0.14, 12)
mb.put(FR, bm_pipe, [(63.0, 26.5, 1.5), (63.0, 23.0, 2.2)], 0.2, 12)
mb.put(IX, bm_pipe, [(63.8, 32.5, 1.5), (63.8, 36.4, 2.05)], 0.15, 12)
mb.put(FR, bm_pipe, [(63.0, 35.6, 2.05), (63.0, 39.5, 2.15)], 0.18, 12)
for xx in (36.0, 42.0, 48.0, 56.0, 64.0, 72.0, 80.0):
    mb.put(GV, bm_box, (xx, 36.0, 0.95), (0.22, 1.6, 1.9))
    mb.put(GV, bm_box, (xx, 36.0, 1.9), (0.24, 1.8, 0.18))
    mb.put(CO, bm_box, (xx, 36.0, 0.08), (0.5, 1.8, 0.16))
for (vx, vy) in ((46.5, 25.5), (63.0, 25.0), (47.2, 34.5), (63.8, 34.5)):
    mb.put(RD, bm_cyl_dir, (vx, vy, 1.7), (vx, vy, 2.3), 0.15, 12)
mb.obj("MTF_Pasillo_Tuberias_SectorS", C_LOX)

# ======================================================================================
# 2. SECTOR SUR-SURESTE: LCH4, SUBCOOLERS, VAPORIZADORES CH4 Y ANTORCHA
# ======================================================================================
P_CH4H = proto_tank_h("MTF_TankH_Proto_CH4_50", 49.6, 5.7, 3.6)
instance(P_CH4H, "MTF_CH4_H01", (17.6, -82.7, 0), C_CH4, rot_z=math.pi)
P_V45 = proto_tank_v("MTF_TankV_Proto_CH4_45x20", 4.5, 20.0, skirt=2.5, ring_platform=(4.6, 3.2))
instance(P_V45, "MTF_CH4_V01", (4.7, -99.6, 0), C_CH4)
instance(P_V45, "MTF_CH4_V02", (4.9, -110.8, 0), C_CH4)
P_V28 = proto_tank_v("MTF_TankV_Proto_CH4_28x135", 2.8, 13.5, skirt=1.8)
for i, y in enumerate((-96.0, -102.8, -109.6)):
    instance(P_V28, "MTF_CH4_V%02d_Sec" % (i + 3), (-4.5, y, 0), C_CH4, rot_z=math.pi)
P_SC1 = proto_subcooler("MTF_Subcooler_Proto_A", 2.9, 8.2, 1.8, 6.0)
P_SC2 = proto_subcooler("MTF_Subcooler_Proto_B", 2.3, 6.8, 1.5, 5.0)
instance(P_SC1, "MTF_CH4_Subcooler_01", (-12.3, -93.6, 0), C_CH4)
instance(P_SC2, "MTF_CH4_Subcooler_02", (-9.5, -93.7, 0), C_CH4)
P_VAPC = proto_vaporizer("MTF_Vaporizer_CH4_Unit", 2.5, 2.5, 7.0, 5)
k = 0
for x in (-0.2, 3.0):
    for y in (-68.6, -71.8):
        k += 1
        instance(P_VAPC, "MTF_CH4_Vap_%02d" % k, (x, y, 0), C_CH4)
# antorcha encapsulada (Enclosed Flare System)
FX, FY = -2.0, -180.0
mb = MB()
mb.put(CO, bm_box, (FX, FY, 0.2), (5.8, 5.8, 0.4))
mb.put(DK, bm_cyl, (FX, FY, 0.4 + 1.25), 2.15, 2.5, 'Z', 8)
mb.put(W, bm_cyl, (FX, FY, 2.9 + 15.1 / 2), 1.6, 15.1, 'Z', 32)
for z in (5.5, 9.0, 12.5, 16.0):
    mb.put(W, bm_cyl, (FX, FY, z), 1.72, 0.25, 'Z', 32)
mb.put(DK, bm_ring, 1.65, 1.35, 17.6, 18.3, 32, c=(FX, FY))
mb.put(DK, bm_cyl, (FX, FY, 17.7), 1.35, 0.2, 'Z', 24)
ladder(mb, (FX + 1.95, FY, 0.4), 17.6, (1, 0))
mb.put(GR, bm_ring, 2.6, 1.6, 17.0, 17.08, 32, c=(FX, FY))
for k in range(12):
    a = 2 * math.pi * k / 12
    mb.put(YE, bm_box, (FX + 2.55 * math.cos(a), FY + 2.55 * math.sin(a), 17.6), (0.05, 0.05, 1.1))
mb.put(BK, bm_pipe, [(FX, FY + 6.0, 0.8), (FX, FY + 2.6, 0.8), (FX, FY + 2.6, 1.4)], 0.18, 12)
mb.obj("MTF_Flare_Stack", C_CH4)
box("MTF_Flare_Stack_Rejillas", FX - 2.18, FX + 2.18, FY - 0.9, FY + 0.9, 0.7, 2.6, m_louv, C_CH4)
bm = bmesh.new(); bm_sphere(bm, (FX, FY, 18.45), 0.15)
mesh_from_bm("MTF_Flare_Baliza", bm, C_CH4, m_beacon)
# tuberias CH4: tanque horizontal / verticales -> rack A3; skid -> subcoolers; alimentacion antorcha
mb = MB()
mb.put(FR, bm_pipe, [(16.0, -80.0, 1.6), (13.5, -80.0, 1.6), (13.5, -80.0, 2.15), (12.6, -80.0, 2.15)], 0.2, 12)
mb.put(FR, bm_pipe, [(7.0, -99.6, 1.0), (12.3, -99.6, 1.0), (12.3, -99.6, 2.15)], 0.18, 12)
mb.put(FR, bm_pipe, [(7.1, -110.8, 1.0), (12.3, -110.8, 1.0), (12.3, -100.6, 1.0), (12.3, -100.6, 2.0)], 0.18, 12)
mb.put(FR, bm_pipe, [(-3.0, -86.2, 0.8), (-9.5, -86.2, 0.8), (-9.5, -89.6, 0.8)], 0.15, 10)
mb.put(FR, bm_pipe, [(-1.2, -86.2, 0.8), (-1.2, -94.0, 0.8), (-3.1, -96.0, 0.8)], 0.15, 10)
mb.put(FR, bm_pipe, [(0.0, -77.8, 0.8), (0.0, -74.4, 0.8)], 0.15, 10)
mb.put(BK, bm_pipe, [(-3.1, -110.8, 0.6), (-2.0, -112.0, 0.6), (FX, FY + 6.0, 0.6), (FX, FY + 6.0, 0.8)], 0.15, 10)
y = -120.0
while y > FY + 7.0:
    mb.put(CO, bm_box, (FX, y, 0.15), (0.6, 0.4, 0.3)); y -= 6.0
for (x, yy) in ((9.0, -99.6), (9.0, -110.8), (11.7, -105.5), (-6.5, -86.2), (-1.2, -90.0)):
    mb.put(CO, bm_box, (x, yy, 0.3), (0.4, 0.4, 0.6))
mb.obj("MTF_Tuberias_CH4", C_CH4)

# Muro cortafuegos lineal de metano (MTF_Muro_CH4) en borde Oeste de granja CH4 (008_02m19s.jpg)
mb = MB()
MW_X, MW_Y0, MW_Y1, MW_H = -17.5, -118.0, -54.0, 4.4
mb.put(CO, bm_box, (MW_X, (MW_Y0 + MW_Y1) / 2, MW_H / 2), (0.75, MW_Y1 - MW_Y0, MW_H))
mb.put(CO, bm_box, (MW_X, (MW_Y0 + MW_Y1) / 2, 0.18), (1.35, MW_Y1 - MW_Y0 + 0.6, 0.36))        # zapata corrida
mb.put(CO, bm_box, (MW_X, (MW_Y0 + MW_Y1) / 2, MW_H + 0.1), (0.92, MW_Y1 - MW_Y0 + 0.2, 0.2))    # albardilla
yy = MW_Y0 + 2.0
while yy <= MW_Y1 - 1.5:
    mb.put(CO, bm_box, (MW_X, yy, MW_H / 2), (1.1, 0.48, MW_H))                                 # contrafuertes
    yy += 4.0
mb.put(CO, bm_box, (-15.0, MW_Y0, MW_H / 2), (5.2, 0.75, MW_H))                                 # ala corta sur
mb.put(RD, bm_box, (-15.0, MW_Y0 - 1.2, 0.015), (6.5, 0.25, 0.03))                              # linea roja seguridad
mb.obj("MTF_Muro_CH4", C_CH4)

# Acopio exterior de 32 nuevos pedestales (cuadrados oscuros + placa sup. amarilla/naranja, 008_02m19s.jpg)
mb = MB()
ped_idx = 0
for ix, px in enumerate((-26.8, -24.5, -22.2, -19.9)):
    for iy in range(8):
        py = -105.5 + iy * 2.15
        ang = 0.04 * ((ix + iy) % 3 - 1)
        R = Matrix.Rotation(ang, 3, 'Z')
        mb.put(DK, bm_box, (px, py, 0.46), (1.24, 1.24, 0.92), R)
        mb.put(PY, bm_box, (px, py, 0.96), (1.04, 1.04, 0.08), R)
        mb.put(DK, bm_cyl, (px, py, 1.01), 0.22, 0.04, 'Z', 16)
        ped_idx += 1
# Tambores espaciadores cilindricos agrupados junto a la esquina SE de los pedestales
for (dx, dy) in ((-20.8, -107.6), (-19.8, -107.4), (-20.4, -108.5), (-19.4, -108.3), (-21.5, -108.2), (-20.0, -109.3)):
    mb.put(DK, bm_cyl, (dx, dy, 0.35), 0.34, 0.7, 'Z', 14)
mb.obj("MTF_Acopio_Pedestales_32", C_CH4)

# Acopio adyacente de tubos/pilotes blancos sobre durmientes (008_02m19s.jpg esquina inf. izq.)
mb = MB()
PC_ORI = Vector((-25.0, -115.5, 0.0))
PC_ROT = Matrix.Rotation(math.radians(18.0), 3, 'Z')
for ly in (-3.6, 0.0, 3.6):
    c = PC_ORI + (PC_ROT @ Vector((0.0, ly, 0.1)))
    mb.put(WD, bm_box, c, (3.2, 0.28, 0.2), PC_ROT)
for row_idx, (n_pipes, z_off) in enumerate(((5, 0.44), (3, 0.84))):
    for j in range(n_pipes):
        lx = -((n_pipes - 1) * 0.52) / 2 + j * 0.52
        p0 = PC_ORI + (PC_ROT @ Vector((lx, -5.6, z_off)))
        p1 = PC_ORI + (PC_ROT @ Vector((lx, 5.6, z_off)))
        mb.put(W, bm_cyl_dir, p0, p1, 0.22, 16)
        for p_end, p_out in ((p0, p0 - (p1 - p0).normalized() * 0.12), (p1, p1 + (p1 - p0).normalized() * 0.12)):
            mb.put(PY, bm_cyl_dir, p_end, p_out, 0.25, 16)
mb.obj("MTF_Acopio_Tubos_Blancos", C_CH4)

# ======================================================================================
# 3. PIPE RACKS + PLATAFORMA DENSA DE COLECTORES CRYO (010_02m46s.jpg)
# ======================================================================================
LINK = bpy.data.objects.get("MSF_Link_TankFarm")
LX = LINK.location.x if LINK else -70.9           # (location: matrix_world puede no estar evaluado)
RH = 1.8                                        # altura de traviesa del rack bajo


def offset_open(pts, d):
    """Desplaza una polilinea abierta d metros a la derecha de su sentido de avance (inglete)."""
    out = []
    n = len(pts)
    for i in range(n):
        p = Vector(pts[i])
        ns = []
        if i > 0:
            e = (p - Vector(pts[i - 1])).normalized(); ns.append(Vector((e.y, -e.x)))
        if i < n - 1:
            e = (Vector(pts[i + 1]) - p).normalized(); ns.append(Vector((e.y, -e.x)))
        nm = sum(ns, Vector((0, 0))).normalized()
        k = 1.0 / max(0.4, nm.dot(ns[0]))
        q = p + nm * d * k
        out.append((q.x, q.y))
    return out


def place_bays(route, src, prefix, coll, spacing=6.0, start=3.0):
    k = 0
    for a, b in zip(route[:-1], route[1:]):
        a = Vector(a); b = Vector(b); L = (b - a).length
        rz = math.atan2(b.y - a.y, b.x - a.x) - math.pi / 2
        s = start
        while s < L - 1.0:
            q = a.lerp(b, s / L)
            instance(src, "%s_%03d" % (prefix, k), (q.x, q.y, 0), coll, rot_z=rz); k += 1
            s += spacing
    return k


def route_pipes(mb, route, specs, zbase, prefix_pts=None):
    """specs: [(offset, radio, material_index)] -> tuberias paralelas sobre el rack."""
    for (d, r, mi) in specs:
        pts2 = offset_open(route, d)
        z = zbase + r
        pts = [(x, y, z) for (x, y) in pts2]
        if prefix_pts:
            pts = prefix_pts(d, r) + pts
        mb.put(mi, bm_pipe, pts, r, 14)


P_BAY = proto_bay("MTF_PipeRack_Bay", 4.6, RH)
P_BAYN = proto_bay("MTF_PipeRack_Bay_Estrecho", 2.4, RH)
P_BAYH = proto_bay("MTF_PipeRack_Bay_Alto", 4.6, 5.9)
ZP = RH + 0.15

# --- Rack A1: enlace Static Fire -> norte (puente alto sobre el muro Hesco) -> este por Y = -52
YHS0, YHS1 = -112.6, -105.6
RA1 = [(LX, YHS1), (LX, -52.0), (12.0, -52.0), (12.0, -100.0)]          # CH4 sigue al sur (A3)
RA2 = [(LX, YHS1), (LX, -52.0), (30.0, -52.0), (30.0, -37.5), (99.0, -37.5)]


def hesco_prefix(d, r):
    x = LX + d
    z0 = 1.2 if d < 0 else 1.1                  # cotas de los munones del Static Fire
    zb = 5.9 + 0.15 + r
    return [(x, -113.3, z0), (x, YHS0, z0), (x, YHS0, zb), (x, YHS1, zb)]


mb = MB()
# CH4: sigue a la derecha por Y = -52 y gira al Sur en X = 12 saltando por encima de las lineas N2
ch4 = [(x, y, ZP + 0.2) for (x, y) in offset_open(RA1, -0.3)]
jx, jy = ch4[2][0], ch4[2][1]
ch4 = hesco_prefix(-0.3, 0.2) + ch4[:2] + [(jx - 1.2, jy, ZP + 0.2), (jx - 1.2, jy, ZP + 1.1), (jx, jy, ZP + 1.1),
                                          (jx, jy - 3.4, ZP + 1.1), (jx, jy - 3.4, ZP + 0.2)] + ch4[3:]
mb.put(FR, bm_pipe, ch4, 0.2, 14)
route_pipes(mb, RA2, [(-1.7, 0.2, FR), (0.9, 0.11, IX), (1.7, 0.11, IX)], ZP, hesco_prefix)   # LOX + N2
mb.put(GV, bm_box, (LX + 3.2 - 0.0, (YHS0 + -113.3) / 2, 1.0), (0.6, 0.7, 0.25))
mb.obj("MTF_PipeRack_A_Tuberias", C_PIP)
n_a = place_bays([(LX, YHS1 + 1.0), (LX, -52.0), (30.0, -52.0), (30.0, -37.5), (99.0, -37.5)], P_BAY, "MTF_PipeRack_A_Bay", C_PIP, start=4.0)
n_a += place_bays([(12.0, -54.0), (12.0, -100.0)], P_BAYN, "MTF_PipeRack_A3_Bay", C_PIP, start=3.0)
for i, y in enumerate((YHS0 + 0.4, YHS1 - 0.4)):
    instance(P_BAYH, "MTF_PipeRack_A_PuenteHesco_%d" % i, (LX, y, 0), C_PIP)

# --- Rack B: granja Este -> Oeste por Y = 39.5 -> Sur por X = -10 hasta los Cryo Stands
YB = 39.5
RB = [(112.0, YB), (-10.0, YB), (-10.0, -15.0)]
SPEC_B = [(-1.5, 0.22, FR), (-0.9, 0.2, FR), (-0.3, 0.2, FR), (0.3, 0.16, IX), (0.9, 0.12, IX), (1.5, 0.2, FR)]
mb = MB()
route_pipes(mb, RB, SPEC_B, ZP)
RB2 = [(51.6, 23.0), (51.6, YB - 1.5)]
route_pipes(mb, RB2, [(-0.4, 0.25, FR), (0.4, 0.2, FR)], ZP)
RB3 = [(30.0, YB + 1.5), (30.0, 74.0)]
route_pipes(mb, RB3, [(-0.6, 0.2, FR), (0.0, 0.2, FR), (0.6, 0.12, IX)], ZP)
for (d, r, mi) in SPEC_B:                                              # bridas ciegas en los extremos
    p = offset_open(RB, d)[-1]
    mb.put(DK, bm_cyl_dir, (p[0], p[1] + 0.05, ZP + r), (p[0], p[1] - 0.1, ZP + r), r + 0.1, 14)
mb.obj("MTF_PipeRack_B_Tuberias", C_PIP)
n_b = place_bays(RB, P_BAY, "MTF_PipeRack_B_Bay", C_PIP)
n_b += place_bays(RB2, P_BAYN, "MTF_PipeRack_B2_Bay", C_PIP, start=3.0)
n_b += place_bays([(30.0, YB + 3.0), (30.0, 74.0)], P_BAYN, "MTF_PipeRack_B3_Bay", C_PIP, start=3.0)
# bucle de expansion termica en U (rack B, X ~ 40)
mb = MB()
for (d, r, mi) in SPEC_B[:3]:
    y0 = YB + d
    mb.put(mi, bm_pipe, [(43.0, y0, ZP + r), (43.0, y0, ZP + 3.2 + r), (37.0, y0, ZP + 3.2 + r), (37.0, y0, ZP + r)], r, 12)
mb.obj("MTF_PipeRack_B_Bucle_Expansion", C_PIP)

# empties de enlace para los modulos futuros (MANTENIDOS INTACTOS)
for nm, loc in (("MTF_Link_CryoStands", (-10.0, -15.5, ZP)), ("MTF_Link_CanCrusher", (30.0, 74.5, ZP))):
    e = bpy.data.objects.new(nm, None); e.empty_display_type = 'ARROWS'; e.empty_display_size = 2.0
    e.location = loc; C_PIP.objects.link(e)

# Losa + Plataforma metalica oscura densa de colectores Cryo Stands (010_02m46s.jpg)
box("MTF_Losa_Plataforma_Colectores", -9.0, 26.0, -29.0, 3.0, -0.35, 0.0, m_conc, COLL)
mb = MB()
PX0, PX1, PY0, PY1 = -7.5, 14.5, -27.0, 1.0
# Bastidor de acero oscuro, pilares, vigas y pasarelas de rejilla + escalera sur
for x in (-7.2, -2.0, 3.5, 9.0, 14.2):
    for y in (-26.7, -20.0, -13.0, -6.0, 0.7):
        mb.put(DK, bm_box, (x, y, 0.9), (0.24, 0.24, 1.8))
        mb.put(CO, bm_box, (x, y, 0.08), (0.55, 0.55, 0.16))
for y in (-26.7, -20.0, -13.0, -6.0, 0.7):
    mb.put(DK, bm_box, ((PX0 + PX1) / 2, y, 1.75), (PX1 - PX0, 0.24, 0.26))
    mb.put(DK, bm_box, ((PX0 + PX1) / 2, y, 3.15), (PX1 - PX0, 0.22, 0.24))
for x in (-7.2, -2.0, 3.5, 9.0, 14.2):
    mb.put(DK, bm_box, (x, (PY0 + PY1) / 2, 1.75), (0.24, PY1 - PY0, 0.26))
    mb.put(DK, bm_box, (x, (PY0 + PY1) / 2, 3.15), (0.22, PY1 - PY0, 0.24))
    for z in (1.75, 3.15):
        mb.put(DK, bm_box, (x, (PY0 + PY1) / 2, z), (0.18, PY1 - PY0, 0.18))
for y in (-26.7, 0.7):
    mb.put(GR, bm_box, ((PX0 + PX1) / 2, y, 1.88), (PX1 - PX0, 1.2, 0.06))
mb.put(GR, bm_box, (12.0, -27.6, 1.88), (1.8, 1.0, 0.06))                          # rellano escalera sur
for i in range(1, 8):
    t = i / 8
    mb.put(GR, bm_box, (12.0, -28.1 - 1.8 * t, 1.85 * (1.0 - t)), (1.1, 0.26, 0.05))
rail(mb, (PX0, PY0, 1.9), (11.1, PY0, 1.9), YE)
rail(mb, (PX0, PY1, 1.9), (PX1, PY1, 1.9), YE)

# Bahias Norte (Booster Cryo LOX/CH4) y Sur (LOX completado Booster Cryo / Ship Static Fire) con codos inox y actuadores rojos
for y_pair in ((-3.0, -0.8), (-23.5, -20.5)):
    for yy in y_pair:
        # Codos en U inox en extremo Oeste hacia Cryo Stands
        mb.put(IX, bm_pipe, [(-5.4, yy, 2.2), (-7.8, yy, 2.2), (-7.8, yy + 0.65, 2.2), (-5.4, yy + 0.65, 2.2)], 0.24, 14)
        mb.put(IX, bm_pipe, [(-7.8, yy, 2.2), (-10.0, yy, ZP + 0.2)], 0.20, 12)     # enlace al rack de Cryo Stands
        mb.put(IX, bm_cyl, (-4.1, yy + 0.3, 2.35), 0.56, 1.35, 'Z', 18)             # tambor filtro / strainer
        mb.put(DK, bm_cyl, (-4.1, yy + 0.3, 3.05), 0.62, 0.12, 'Z', 18)             # tapa embridada
        # Actuadores rojos prominentes en linea (010_02m46s.jpg)
        mb.put(DK, bm_box, (-2.6, yy + 0.3, 2.25), (0.65, 0.65, 0.65))
        mb.put(RD, bm_cyl_dir, (-2.2, yy + 0.3, 2.25), (-0.7, yy + 0.3, 2.25), 0.24, 14)
        mb.put(BK, bm_pipe, [(-0.7, yy + 0.3, 2.25), (13.8, yy + 0.3, 2.25)], 0.26, 14)
    # Colectores principales trasversales y enlace a la losa LOX/CH4
    mb.put(BK, bm_pipe, [(13.8, y_pair[0] + 0.3, 2.25), (13.8, y_pair[1] + 0.3, 2.25)], 0.28, 14)

# Bahia central densa de lineas de control/purga paralelas en inox y acero oscuro
for k in range(8):
    yy = -16.8 + k * 1.55
    mb.put(IX, bm_pipe, [(-7.2, yy, 2.15), (14.2, yy, 2.15)], 0.09, 10)
    mb.put(DK, bm_pipe, [(-6.5, yy + 0.45, 2.75), (13.8, yy + 0.45, 2.75)], 0.12, 10)
    mb.put(RD, bm_cyl_dir, (1.5, yy, 2.15), (1.5, yy, 2.65), 0.11, 10)

# Conexiones hacia PipeRack A (Ship Static Fire / CH4) y hacia puente secundario Este (LOX)
mb.put(FR, bm_pipe, [(9.0, -23.2, 2.25), (9.0, -52.0, ZP + 0.2)], 0.22, 14)       # LOX completado hacia SF
mb.put(FR, bm_pipe, [(10.2, -20.2, 2.25), (10.2, -52.0, ZP + 0.2)], 0.20, 14)     # CH4 hacia SF / Cryo
for yy_s in (-32.0, -38.0, -45.0):
    mb.put(DK, bm_box, (9.6, yy_s, 0.95), (2.4, 0.3, 1.9))
    mb.put(CO, bm_box, (9.6, yy_s, 0.08), (2.6, 0.5, 0.16))

# Puente de tuberias hacia skid secundario Este (X=18.5..24.5) y bombas LOX
mb.put(FR, bm_pipe, [(14.2, -16.0, 2.75), (30.5, -16.0, 2.75), (30.5, -24.0, 2.2)], 0.24, 14)
mb.put(IX, bm_pipe, [(14.2, -14.2, 2.75), (29.5, -14.2, 2.75), (29.5, 6.0, 2.2)], 0.18, 12)
for xx in (18.5, 24.0):
    mb.put(DK, bm_box, (xx, -15.1, 1.35), (0.3, 3.2, 2.7))
    mb.put(RD, bm_cyl_dir, (xx, -16.0, 2.75), (xx, -16.0, 3.35), 0.16, 12)
mb.obj("MTF_Plataforma_Colectores_Cryo", C_PIP)

# ======================================================================================
# 4. NAVE METALICA SF (DOS AGUAS + AUXILIAR), TANQUE EN ESPERA PARKING, BERMA Y CASETAS
# ======================================================================================
def _add_gable_hall(mb, cx, cy, wx, ly, h_wall, h_ridge, door_south=True):
    """Nave metalica gris claro con cubierta a dos aguas (eje de cumbrera paralelo a X)."""
    mb.put(NV, bm_box, (cx, cy, h_wall / 2), (wx, ly, h_wall))
    # Hastiales triangulares mediante envolvente convexa
    x0, x1 = cx - wx / 2, cx + wx / 2
    y0, y1 = cy - ly / 2, cy + ly / 2
    mb.put(NV, bm_hull, [(x0, y0, h_wall), (x1, y0, h_wall), (x1, y1, h_wall), (x0, y1, h_wall),
                         (x0, cy, h_ridge), (x1, cy, h_ridge)])
    # Dos faldones de cubierta metalica inclinada + cumbrera + zocalo oscuro
    ang = math.atan2(h_ridge - h_wall, ly / 2)
    slope_len = math.hypot(ly / 2, h_ridge - h_wall) + 0.55
    for sy in (-1, 1):
        R = Matrix.Rotation(-sy * ang, 3, 'X')
        dy = sy * (ly / 4 + 0.12)
        dz = (h_wall + h_ridge) / 2 + 0.08 - 0.12 * math.tan(ang)
        mb.put(NR, bm_box, (cx, cy + dy, dz), (wx + 0.7, slope_len, 0.14), R)
    mb.put(DK, bm_box, (cx, cy, h_ridge + 0.14), (wx + 0.75, 0.48, 0.16))         # remate cumbrera
    mb.put(DK, bm_box, (cx, cy, 0.16), (wx + 0.16, ly + 0.16, 0.32))              # zocalo perimetral
    if door_south:
        for dx in (-wx * 0.24, wx * 0.22):
            mb.put(DK, bm_box, (cx + dx, y0 - 0.06, 2.2), (3.8, 0.14, 4.4))       # portones enrollables
        mb.put(DK, bm_box, (x1 + 0.06, cy - ly * 0.25, 1.15), (0.12, 1.2, 2.3))   # puerta peatonal


# Reemplazo de antiguo bunker plano MTF_Bunker_SF por nave metalica gris claro a dos aguas + edificio auxiliar (009_02m29s.jpg)
BX, BY, BW, BL = -41.5, -95.5, 16.0, 21.0
mb = MB()
_add_gable_hall(mb, BX, BY, BW, BL, h_wall=5.6, h_ridge=7.8, door_south=True)
# Aireadores en cumbrera y equipos HVAC laterales
for dx in (-4.0, 0.0, 4.0):
    mb.put(IX, bm_box, (BX + dx, BY, 8.05), (1.4, 0.9, 0.55))
for dy in (-4.5, 2.5):
    mb.put(IX, bm_box, (BX + BW / 2 + 1.1, BY + dy, 0.9), (1.8, 2.8, 1.8))
mb.put(GV, bm_box, (BX + BW / 2 + 0.4, BY, 3.8), (0.2, 14.0, 0.25))
mb.obj("MTF_Bunker_SF", C_PIP)
box("MTF_Bunker_SF_Rejillas", BX + BW / 2 + 0.02, BX + BW / 2 + 0.08, BY + 4.0, BY + 8.5, 2.4, 3.8, m_louv, C_PIP)

mb = MB()
_add_gable_hall(mb, BX, -79.2, 12.0, 7.4, h_wall=4.2, h_ridge=5.4, door_south=False)
mb.put(DK, bm_box, (BX + 3.2, -79.2 - 3.76, 1.8), (2.8, 0.14, 3.6))
mb.obj("MTF_Nave_SF_Aux", C_PIP)

# Nuevo tanque criogenico horizontal blanco recien llegado sobre calzos junto al parking oeste (073_01m53s.jpg)
# Despejado al sur de PARKING_POS (Y = 49.0..87.0) y muy al norte de MSF (Y <= -100.2)
mb = MB()
PT_ORI = Vector((-50.0, 42.5, 0.0))
PT_ROT = Matrix.Rotation(math.radians(-12.0), 3, 'Z')
PT_L, PT_R, PT_ZC = 36.0, 2.0, 2.45
body_pt = PT_L - 2 * PT_R * 0.75
p_a = PT_ORI + (PT_ROT @ Vector((-body_pt / 2, 0.0, PT_ZC)))
p_b = PT_ORI + (PT_ROT @ Vector((body_pt / 2, 0.0, PT_ZC)))
mb.put(W, bm_cyl_dir, p_a, p_b, PT_R, 32)
for s, p_cap in ((-1, p_a), (1, p_b)):
    res = bmesh.ops.create_uvsphere(mb.bm, u_segments=32, v_segments=12, radius=PT_R)
    M_cap = Matrix.Translation(p_cap) @ PT_ROT.to_4x4() @ Matrix.Diagonal((0.75, 1.0, 1.0, 1.0))
    bmesh.ops.transform(mb.bm, matrix=M_cap, verts=res['verts'])
    mb.claim(W)
    # Orejetas superiores de izado y racores de testero visibles en 073_01m53s.jpg
    mb.put(W, bm_box, PT_ORI + (PT_ROT @ Vector((s * PT_L * 0.25, 0.0, PT_ZC + PT_R + 0.16))), (0.45, 0.16, 0.32), PT_ROT)
    for dz_n in (-0.35, 0.0, 0.35):
        p_n0 = PT_ORI + (PT_ROT @ Vector((s * (PT_L / 2 - 0.15), dz_n * 0.6, PT_ZC + dz_n * 0.3)))
        p_n1 = PT_ORI + (PT_ROT @ Vector((s * (PT_L / 2 + 0.18), dz_n * 0.6, PT_ZC + dz_n * 0.3)))
        mb.put(IX, bm_cyl_dir, p_n0, p_n1, 0.09, 10)
# Dos pilas de calzos de espera (madera + cunas de acero) en +-0.28 * L
for sx in (-0.28 * PT_L, 0.28 * PT_L):
    for ly in (-0.95, 0.95):
        mb.put(WD, bm_box, PT_ORI + (PT_ROT @ Vector((sx, ly, 0.25))), (1.6, 0.7, 0.5), PT_ROT)
    mb.put(DK, bm_box, PT_ORI + (PT_ROT @ Vector((sx, 0.0, 0.65))), (0.5, 3.0, 0.35), PT_ROT)
mb.obj("MTF_Tanque_Espera_Parking", C_PIP)

# berma oeste (pantalla acustica/antimetralla) junto a la resaca oeste
bm = bmesh.new()
bm_hull(bm, [(-119.0, -170.0, 0), (-105.0, -170.0, 0), (-105.0, -110.0, 0), (-119.0, -110.0, 0),
             (-114.0, -165.0, 4.0), (-110.0, -165.0, 4.0), (-110.0, -115.0, 4.0), (-114.0, -115.0, 4.0)])
mesh_from_bm("MTF_Berm_West", bm, C_PIP, m_berm)

# tanque vertical LN2/N2 del sistema de diluvio (vertice sur de la bateria de agua)
P_V38H = proto_tank_v("MTF_TankV_Proto_38x18", 3.8, 18.0)
instance(P_V38H, "MTF_Deluge_LN2_V01", (-30.5, -173.3, 0), C_PIP)

# casetas electricas y contenedores tecnicos
P_C1 = proto_container("MTF_Contenedor_Src", m_cont)
P_C2 = proto_container("MTF_Contenedor_Azul_Src", m_cont2)
for i, (src_, x, y, rz) in enumerate(((P_C1, 20.0, 30.0, 0.0), (P_C1, 20.0, 33.0, 0.0), (P_C2, 78.0, -18.0, math.pi / 2),
                                      (P_C1, -12.0, -70.0, math.pi / 2), (P_C2, -8.5, -70.0, math.pi / 2),
                                      (P_C1, 84.0, 34.0, 0.0), (P_C2, 112.0, 20.0, math.pi / 2), (P_C1, 6.0, -58.0, 0.0))):
    instance(src_, "MTF_Contenedor_%02d" % (i + 1), (x, y, 0), C_PIP, rot_z=rz)
mb = MB()
for (cx, cy, lx, ly) in ((10.0, 26.0, 12.0, 4.5), (-11.0, -60.0, 9.0, 4.0)):
    mb.put(W, bm_box, (cx, cy, 1.7), (lx, ly, 3.4))
    mb.put(DK, bm_box, (cx, cy, 3.45), (lx + 0.3, ly + 0.3, 0.12))
    for f in (-0.3, 0.2):
        mb.put(IX, bm_box, (cx + f * lx, cy, 3.9), (1.6, 1.6, 0.8))
    mb.put(DK, bm_box, (cx - lx / 2 + 1.5, cy - ly / 2 - 0.05, 1.1), (1.0, 0.1, 2.2))
mb.obj("MTF_Casetas_Electricas", C_PIP)

# mastiles de iluminacion de la granja
mb = MB()
for (x, y) in ((28.0, 36.0), (76.0, -42.5), (110.0, 0.0), (87.5, 88.5), (-14.0, -116.0), (24.0, -116.0)):
    mb.put(GV, bm_cyl_dir, (x, y, 0), (x, y, 16.0), 0.22, 12, r2=0.12)
    mb.put(CO, bm_box, (x, y, 0.25), (0.9, 0.9, 0.5))
    mb.put(GV, bm_box, (x, y, 16.0), (2.4, 0.12, 0.12))
mb.obj("MTF_Mastiles_Luz", C_PIP)

print("MS_TankFarm OK: %d objetos (bays A %d, B %d, pedestales %d)" % (len(COLL.all_objects), n_a, n_b, ped_idx))
