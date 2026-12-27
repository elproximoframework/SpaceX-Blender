# -*- coding: utf-8 -*-
"""SPMTs de Starbase (Self-Propelled Modular Transporters) - zona de exposicion para revision.
Basado en referencias_spmts/INFORME_TECNICO_SPMTS_STARBASE.md (sin bases / transport stands).

Todos los conjuntos se agrupan en la explanada NW, detras de la Starfactory (X [-25, 90], Y [78, 112]).
Cada unidad cuelga de un Empty (SPMT_U..) para poder moverla entera.

Fila trasera (convoyes, Y = 86):
  C1  Booster: 2 trenes paralelos (PPU Z390 + 6A + 6A) = 24 lineas / 96 ruedas, rojo TII
  C2  Ship:    2 trenes paralelos (PPU Z390 + 6A)      = 12 lineas / 48 ruedas, azul Roll-Lift
  C3  2 unidos lado a lado (2-file, 4.86 m) 2 x (PPU Z390 + 6A), blanco SpaceX
Fila delantera (unidades, Y = 106):
  U4 6A + PPU Z350 (Mammoet rojo)  U5 4A + PPU Z390 (SpaceX)  U6 3A solo (TII)
  U7 SPMT Light 4A (PPU integrada)  U8 KAMAG K24 4A + Z350 (direccion girada 30 grados)
  U9 Goldhofer PST/SL-E 6A (3.0 m)  U10 Cometto MSPE 6A (verde)

Sistema local de cada modulo: largo en X, ancho en Y, suelo en z = 0, cubierta en z = deck (1.50 m).
Coleccion: SF_SPMTs   Prefijo: SPMT_
"""
import os
exec(open(os.path.join(SF_DIR, "sf_common.py"), encoding="utf-8").read())

COLL = clear_coll("SF_SPMTs")
for n in ("SF_Cam_SPMTs",):
    o = bpy.data.objects.get(n)
    if o:
        bpy.data.objects.remove(o, do_unlink=True)
    c = bpy.data.cameras.get(n)
    if c and c.users == 0:
        bpy.data.cameras.remove(c)
for me in list(bpy.data.meshes):
    if me.name.startswith("SPMT_") and me.users == 0:
        bpy.data.meshes.remove(me)

Z0 = -0.02                          # cota superior de SF_Explanada_NW
GAP = 0.20                          # holgura entre modulos acoplados en tren (cabezales lamelares)

# ------------------------------------------------------------------ MATERIALES
LIV = {
    'rojo':     mat_basic("SPMT_Chasis_Rojo_TII", "#C41E1E", rough=0.38, metal=0.25),
    'azul':     mat_basic("SPMT_Chasis_Azul_RollLift", "#185494", rough=0.38, metal=0.25),
    'blanco':   mat_basic("SPMT_Chasis_Blanco_SpaceX", "#DFE3E8", rough=0.36, metal=0.20),
    'amarillo': mat_basic("SPMT_Chasis_Amarillo_Ind", "#E2A814", rough=0.40, metal=0.22),
    'gris':     mat_basic("SPMT_Chasis_Antracita_Goldhofer", "#3A3F46", rough=0.42, metal=0.45),
    'verde':    mat_basic("SPMT_Chasis_Verde_Cometto", "#1E6B47", rough=0.38, metal=0.25),
}
m_dark = mat_basic("SPMT_Espina_Antracita", "#2B3036", rough=0.48, metal=0.62)
m_steel = mat_basic("SPMT_Acero_Pernos", "#5A6068", rough=0.40, metal=0.80)
m_alu = mat_basic("SPMT_Aluminio_Puertas", "#B8BFC6", rough=0.34, metal=0.78)
m_inox = mat_basic("SPMT_Acero_Inox_Ctrl", "#C8CFD6", rough=0.26, metal=0.88)
m_chrome = mat_basic("SPMT_Cromo_Vastago", "#D8DDE2", rough=0.12, metal=0.98)
m_grille = mat_banded("SPMT_Rejilla_Radiador", "#2A2E33", "#0B0C0E", period=0.035, width=0.018, axis='Z', rough=0.65, metal=0.45)
m_louver = mat_banded("SPMT_Puerta_Lamas", "#B8BFC6", "#6E757C", period=0.07, width=0.025, axis='Z', rough=0.35, metal=0.75)
m_tire = mat_basic("SPMT_Neumatico_Caucho", "#17191C", rough=0.86, metal=0.0)
m_hose = mat_basic("SPMT_Manguera_Hidr", "#0F1113", rough=0.52, metal=0.05)
m_bronze = mat_basic("SPMT_Bronce_Acoplador", "#B8943C", rough=0.32, metal=0.85)
m_elec = mat_basic("SPMT_Conector_Electrico", "#1F4FA8", rough=0.40, metal=0.30)
m_warn = mat_basic("SPMT_Aviso_Amarillo", "#F0BC18", rough=0.42, metal=0.05)
m_reflect = mat_banded("SPMT_Reflectante_RojoBlanco", "#E8E8E8", "#C01818", period=0.30, width=0.15, axis='Y', rough=0.30, metal=0.0)
m_beacon = mat_basic("SPMT_Baliza_Ambar", "#FF9E00", rough=0.15, emit="#FFA200", estr=6.5)
m_led = mat_basic("SPMT_LED_Trabajo", "#F4F8FF", rough=0.15, emit="#F2F7FF", estr=4.5)
m_logo_w = mat_basic("SPMT_Logo_Blanco", "#F4F5F6", rough=0.40, metal=0.0)
m_logo_d = mat_basic("SPMT_Logo_Oscuro", "#1A1D21", rough=0.45, metal=0.0)
m_label = mat_basic("SPMT_Rotulo_Suelo", "#F2F2F2", rough=0.6, emit="#FFFFFF", estr=0.4)
m_label_y = mat_basic("SPMT_Rotulo_Suelo_Amarillo", "#F0C020", rough=0.6, emit="#F0C020", estr=0.3)


# ------------------------------------------------------------------ CONSTRUCTOR BMESH MULTIMATERIAL
class GB:
    def __init__(self, base):
        self.bm = bmesh.new()
        self.mats = [base]

    def tag(self, verts, m, smooth=False):
        if m not in self.mats:
            self.mats.append(m)
        i = self.mats.index(m)
        for f in {f for v in verts for f in v.link_faces}:
            f.material_index = i
            f.smooth = smooth

    def box(self, x0, x1, y0, y1, z0, z1, m):
        x0, x1 = min(x0, x1), max(x0, x1)
        y0, y1 = min(y0, y1), max(y0, y1)
        vs = bm_box(self.bm, ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), (x1 - x0, y1 - y0, z1 - z0))
        self.tag(vs, m)

    def boxc(self, c, s, m, rot=None):
        self.tag(bm_box(self.bm, c, s, rot), m)

    def beam(self, p0, p1, w, h, m):
        self.tag(bm_beam(self.bm, p0, p1, w, h), m)

    def cyl(self, c, r, d, axis, m, segs=16, smooth=False):
        self.tag(bm_cyl(self.bm, c, r, d, axis=axis, segs=segs), m, smooth)

    def mesh(self, name):
        me = bpy.data.meshes.new(name)
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(m)
        return me


# ------------------------------------------------------------------ ESPECIFICACIONES POR FABRICANTE
SPEC = {
    # Scheuerle SPMT Gen4 / KAMAG K24: 2.43 m, paso 1.40, cubierta 1.50, neumatico 355/65-15 (D 0.84)
    'TII':       dict(W=2.43, pitch=1.40, deck=1.50, track=1.45, R=0.42, tw=0.334, gap=0.286, rim=0.47, lug=0.045),
    # Cometto MSPE: 2.43 m, paso 1.50
    'COMETTO':   dict(W=2.43, pitch=1.50, deck=1.50, track=1.45, R=0.42, tw=0.334, gap=0.286, rim=0.47, lug=0.045),
    # Goldhofer PST/SL-E: 3.00 m, paso 1.50, cubierta 1.30, neumatico 215/75 R17.5 (D 0.77)
    'GOLDHOFER': dict(W=3.00, pitch=1.50, deck=1.30, track=1.80, R=0.385, tw=0.215, gap=0.12, rim=0.58, lug=0.022),
}
for k, s in SPEC.items():
    s['name'] = k

_cache = {}


# ------------------------------------------------------------------ BOGIE PENDULAR (fuente instanciada)
def bogie_mesh(sp):
    key = ('bogie', sp['name'])
    if key in _cache:
        return _cache[key]
    R, tw, gap, deck = sp['R'], sp['tw'], sp['gap'], sp['deck']
    top = deck - 0.26                 # cara inferior del cajon de la plataforma
    g = GB(m_dark)
    zc = R
    yo = gap / 2 + tw / 2
    for s in (-1, 1):
        y = s * yo
        g.cyl((0, y, zc), R - sp['lug'], tw, 'Y', m_tire, segs=28, smooth=True)
        g.cyl((0, y, zc), R - 0.012, tw * 0.70, 'Y', m_tire, segs=28, smooth=True)
        NL = 22
        for k in range(NL):
            for side, off in ((-1, 0.0), (1, 0.5)):
                a = 2 * math.pi * (k + off) / NL
                rc = R - sp['lug'] / 2
                c = (rc * math.sin(a), y + side * tw * 0.25, zc + rc * math.cos(a))
                g.boxc(c, (0.085, tw * 0.46, sp['lug']), m_tire, Matrix.Rotation(a, 3, 'Y'))
        g.cyl((0, y, zc), R * sp['rim'], tw + 0.012, 'Y', m_alu, segs=24)
        g.cyl((0, y, zc), R * 0.20, tw + 0.07, 'Y', m_steel, segs=12)
        for k in range(10):
            a = 2 * math.pi * k / 10
            g.cyl((R * 0.31 * math.sin(a), y, zc + R * 0.31 * math.cos(a)), 0.016, tw + 0.04, 'Y', m_chrome, segs=6)
    # motor hidrostatico / cubo central entre gemelas
    g.boxc((0, 0, zc), (0.34, gap + 0.02, 0.34), m_dark)
    g.cyl((0, 0, zc), 0.15, gap + 0.10, 'Y', m_dark, segs=16)
    # brazo pendular inclinado (2 placas)
    for s in (-1, 1):
        g.beam((0.05, s * 0.07 * (gap / 0.286), zc), (-0.38, s * 0.07 * (gap / 0.286), top - 0.22), 0.30, 0.06, m_dark)
    # cabeza del bogie (yugo) + corona de giro
    g.box(-0.50, 0.20, -0.20, 0.20, top - 0.30, top - 0.12, m_dark)
    g.cyl((0, 0, top - 0.06), 0.29, 0.12, 'Z', m_dark, segs=24)
    g.cyl((0, 0, top - 0.125), 0.33, 0.03, 'Z', m_steel, segs=24)
    # cilindro hidraulico de suspension (camisa + vastago cromado)
    zb, zt = zc + 0.17, top - 0.12
    zm = (zb + zt) / 2
    g.cyl((0.22, 0, (zm + zt) / 2), 0.085, zt - zm, 'Z', m_dark, segs=12)
    g.cyl((0.22, 0, (zb + zm) / 2), 0.05, zm - zb, 'Z', m_chrome, segs=12, smooth=True)
    # pegatina de aviso
    for s in (-1, 1):
        g.boxc((-0.15, s * 0.203, top - 0.21), (0.12, 0.006, 0.10), m_warn)
    me = g.mesh("SPMT_SRC_Bogie_" + sp['name'])
    _cache[key] = me
    return me


# ------------------------------------------------------------------ CABEZALES DE ACOPLAMIENTO
def coupling_head(g, xe, e, sp, liv):
    """e = +1 extremo delantero (+X), e = -1 extremo trasero (-X). xe = cara del cajon."""
    W, deck = sp['W'], sp['deck']
    hw, zr = W / 2, deck - 0.26
    g.box(xe, xe + e * 0.06, -hw + 0.05, hw - 0.05, zr, deck - 0.02, liv)          # placa frontal
    for y in (-0.75, -0.35, 0.35, 0.75):                                              # 4 tuercas grandes
        g.cyl((xe + e * 0.085, y, deck - 0.13), 0.06, 0.05, 'X', m_steel, segs=6)
    g.box(xe - e * 0.30, xe, -0.25, 0.25, zr - 0.60, zr, m_dark)                      # bloque al larguero
    ys = (-0.2, -0.1, 0.0, 0.1, 0.2) if e > 0 else (-0.15, -0.05, 0.05, 0.15)         # lamelas intercaladas
    for y in ys:
        g.box(xe, xe + e * 0.22, y - 0.022, y + 0.022, zr - 0.60, zr - 0.15, m_dark)
    g.cyl((xe + e * 0.10, 0, zr - 0.37), 0.07 if e > 0 else 0.064, 0.56 if e > 0 else 0.50, 'Y', m_chrome, segs=16)
    # panel de acopladores rapidos hidraulicos / electricos
    yp = e * (hw - 0.37)
    g.box(xe, xe + e * 0.04, yp - 0.17, yp + 0.17, zr - 0.50, zr + 0.05, m_alu)
    for zz in (zr - 0.42, zr - 0.30, zr - 0.18):
        for dy in (-0.075, 0.075):
            g.cyl((xe + e * 0.09, yp + dy, zz), 0.036, 0.11, 'X', m_bronze, segs=10)
    for dy in (-0.075, 0.075):
        g.cyl((xe + e * 0.09, yp + dy, zr - 0.05), 0.045, 0.11, 'X', m_elec, segs=10)
    # mensula de esquina y LEDs
    yb = -e * (hw - 0.27)
    g.box(xe, xe + e * 0.05, yb - 0.04, yb + 0.04, zr - 0.45, zr + 0.02, m_dark)
    for y in (-(hw - 0.15), hw - 0.15):
        g.box(xe + e * 0.06, xe + e * 0.075, y - 0.07, y + 0.07, deck - 0.11, deck - 0.05, m_led)


# ------------------------------------------------------------------ MODULO DE PLATAFORMA
def axle_xs(n, sp, light=False):
    p = sp['pitch']
    if light:
        L = 9.03
        return [-L / 2 + 0.55 + p * (k + 0.5) for k in range(n)]
    L = n * p
    return [-L / 2 + p * (k + 0.5) for k in range(n)]


def module_len(n, sp, light=False):
    return 9.03 if light else n * sp['pitch']


def module_mesh(n, liv_key, sp, light=False):
    key = ('mod', n, liv_key, sp['name'], light)
    if key in _cache:
        return _cache[key]
    liv = LIV[liv_key]
    W, p, deck = sp['W'], sp['pitch'], sp['deck']
    hw, zr = W / 2, deck - 0.26
    L = module_len(n, sp, light)
    x0, x1 = -L / 2, L / 2
    xs = axle_xs(n, sp, light)
    g = GB(liv)
    # cajon principal + paneles superiores con juntas
    g.box(x0, x1, -hw, hw, zr, deck - 0.05, liv)
    nseg = max(1, round(L / 1.4))
    segL = L / nseg
    for i in range(nseg):
        a, b = x0 + i * segL + 0.015, x0 + (i + 1) * segL - 0.015
        for ya, yb in ((-hw + 0.012, -0.015), (0.015, hw - 0.012)):
            g.box(a, b, ya, yb, deck - 0.05, deck, liv)
        xm = (a + b) / 2
        for s in (-1, 1):
            # bolsillos de trincaje en cubierta
            g.box(xm - 0.12, xm + 0.12, s * (hw - 0.27), s * (hw - 0.13), deck - 0.004, deck + 0.003, m_dark)
            # orejetas de acoplamiento lateral con taladro
            for dx in (-0.42, 0.42):
                g.box(xm + dx - 0.06, xm + dx + 0.06, s * hw, s * (hw + 0.035), zr + 0.05, zr + 0.17, liv)
                g.cyl((xm + dx, s * (hw + 0.018), zr + 0.11), 0.026, 0.045, 'Y', m_dark, segs=8)
        if i > 0:
            xb = x0 + i * segL
            for s in (-1, 1):
                g.box(xb - 0.03, xb + 0.03, s * hw, s * (hw + 0.022), zr, deck - 0.01, liv)
    # larguero central (espina) y tuberias
    sx0, sx1 = (x0 + 0.1, x0 + 6.4) if light else (x0 + 0.1, x1 - 0.1)
    g.box(sx0, sx1, -0.22, 0.22, zr - 0.36, zr, m_dark)
    for y in (-0.26, 0.26):
        g.cyl(((sx0 + sx1) / 2, y, zr - 0.10), 0.03, sx1 - sx0 - 0.2, 'X', m_hose, segs=8)
    g.cyl(((sx0 + sx1) / 2, 0.30, zr - 0.20), 0.022, sx1 - sx0 - 0.2, 'X', m_steel, segs=8)
    # por linea de eje: placas protectoras plateadas, bloques de valvulas, travesanos
    for xa in xs:
        for s in (-1, 1):
            yo = s * sp['track'] / 2
            g.box(xa - 0.70, xa - 0.46, s * (hw - 0.07), s * (hw - 0.03), zr - 0.45, zr, m_alu)
            g.box(xa - 0.64, xa - 0.52, s * (hw - 0.025), s * (hw - 0.02), zr - 0.20, zr - 0.09, m_warn)
            g.box(xa + 0.40, xa + 0.62, yo - 0.20, yo + 0.20, zr - 0.28, zr, liv)
            for dz in (0.08, 0.18):
                g.cyl((xa + 0.51, yo + s * 0.21, zr - dz), 0.025, 0.05, 'Y', m_chrome, segs=8)
            g.box(xa - 0.08, xa + 0.08, s * 0.22, s * (abs(yo) - 0.30), zr - 0.18, zr, m_dark)
    # cabezales en ambos extremos
    coupling_head(g, x1, +1, sp, liv)
    coupling_head(g, x0, -1, sp, liv)
    if light:
        # power pack integrado bajo la cubierta (extremo +X)
        px0, px1 = x0 + 6.55, x1 - 0.08
        g.box(px0, px1, -hw + 0.06, hw - 0.06, 0.40, zr, liv)
        g.box(px0, px1, -hw + 0.06, hw - 0.06, 0.32, 0.40, m_dark)
        for s in (-1, 1):
            g.box(px0 + 0.15, px0 + 1.15, s * (hw - 0.07), s * (hw - 0.04), 0.52, zr - 0.08, m_grille)
            g.box(px0 + 1.30, px1 - 0.20, s * (hw - 0.07), s * (hw - 0.04), 0.52, zr - 0.08, m_louver)
        g.box(px1, px1 + 0.03, -0.8, 0.5, 0.50, zr - 0.08, m_grille)
        g.box(px1, px1 + 0.06, -hw + 0.06, hw - 0.06, 0.32, 0.44, m_reflect)
        g.cyl((px0 + 2.0, hw - 0.30, deck + 0.10), 0.06, 0.25, 'Z', m_inox, segs=12)
        g.cyl((px1 - 0.25, -(hw - 0.25), deck + 0.15), 0.02, 0.30, 'Z', m_dark, segs=8)
        g.cyl((px1 - 0.25, -(hw - 0.25), deck + 0.36), 0.065, 0.12, 'Z', m_beacon, segs=12)
    tag = "Light" if light else f"{n}A"
    me = module_mesh_name = g.mesh(f"SPMT_SRC_Mod{tag}_{sp['name']}_{liv_key}")
    _cache[key] = me
    return me


# ------------------------------------------------------------------ POWER PACK UNIT (PPU)
def ppu_mesh(liv_key, sp, L=4.73, W=2.34):
    """Origen en el punto de acople (bulon). El cuerpo se extiende hacia -X."""
    key = ('ppu', liv_key, sp['name'], L, W)
    if key in _cache:
        return _cache[key]
    liv = LIV[liv_key]
    deck = sp['deck']
    zr = deck - 0.26
    hw = W / 2
    xb0, xb1 = -L, -0.15
    zb0, zt = 0.35, deck - 0.05
    g = GB(liv)
    g.box(xb0, xb1, -hw, hw, zb0, zb0 + 0.18, m_dark)                       # bastidor inferior
    g.box(xb0, xb1, -hw + 0.02, hw - 0.02, zb0 + 0.18, zt - 0.06, liv)     # cuerpo
    g.box(xb0 + 0.02, xb1 - 0.02, -hw, hw, zt - 0.06, zt, liv)             # tapa superior
    nd = 4
    dl = (L - 0.15 - 0.9) / nd
    for s in (-1, 1):
        for i in range(nd):
            a = xb0 + 0.30 + i * dl + 0.04
            b = a + dl - 0.08
            g.box(a, b, s * (hw - 0.01), s * (hw + 0.015), zb0 + 0.26, zt - 0.12, m_louver)
            g.box(b - 0.12, b - 0.06, s * (hw + 0.015), s * (hw + 0.03), zb0 + 0.55, zb0 + 0.65, m_dark)
    # armario electrico inox junto al acople
    g.box(xb1 - 0.55, xb1 - 0.12, hw - 0.01, hw + 0.06, zb0 + 0.28, zt - 0.14, m_inox)
    g.box(xb1 - 0.47, xb1 - 0.20, hw + 0.06, hw + 0.065, zb0 + 0.55, zb0 + 0.72, m_hose)
    # frontal: radiador, panel de servicio, parachoques reflectante, faros
    g.box(xb0 - 0.03, xb0 + 0.01, -hw + 0.22, 0.35, zb0 + 0.25, zt - 0.12, m_grille)
    g.box(xb0 - 0.02, xb0 + 0.01, 0.50, hw - 0.15, zb0 + 0.25, zt - 0.12, m_alu)
    g.box(xb0 - 0.08, xb0, -hw, hw, zb0, zb0 + 0.18, m_reflect)
    for y in (-(hw - 0.12), hw - 0.12):
        g.box(xb0 - 0.03, xb0, y - 0.07, y + 0.07, zt - 0.12, zt - 0.04, m_led)
    # cubierta: rejillas, escape, cancamos, tapones, baliza
    g.box(xb0 + 0.45, xb0 + 1.85, -0.95, 0.95, zt, zt + 0.015, m_grille)
    g.box(xb0 + 2.10, xb0 + 3.00, -0.95, 0.20, zt, zt + 0.015, m_grille)
    g.cyl((xb0 + 3.45, -0.60, zt + 0.15), 0.075, 0.30, 'Z', m_inox, segs=12)
    g.cyl((xb0 + 3.45, -0.60, zt + 0.31), 0.095, 0.03, 'Z', m_dark, segs=12)
    for x in (xb0 + 0.12, xb1 - 0.15):
        for y in (-(hw - 0.12), hw - 0.12):
            g.box(x - 0.05, x + 0.05, y - 0.02, y + 0.02, zt, zt + 0.07, m_dark)
    for x in (xb0 + 3.0, xb0 + 3.3):
        g.cyl((x, 0.75, zt + 0.02), 0.07, 0.04, 'Z', m_steel, segs=12)
    g.cyl((xb0 + 0.25, hw - 0.25, zt + 0.125), 0.025, 0.25, 'Z', m_dark, segs=8)
    g.cyl((xb0 + 0.25, hw - 0.25, zt + 0.31), 0.07, 0.12, 'Z', m_beacon, segs=12)
    # acople: lamelas intercaladas con las del modulo, bulon y cilindros superiores de inclinacion
    g.box(xb1 - 0.30, xb1, -0.30, 0.30, zr - 0.60, zr - 0.10, m_dark)
    for y in (-0.2, -0.1, 0.0, 0.1, 0.2):
        g.box(xb1, 0.20, y - 0.022, y + 0.022, zr - 0.60, zr - 0.15, m_dark)
    for s in (-1, 1):
        g.beam((xb1 - 0.25, s * 0.62, zt - 0.22), (-0.02, s * 0.62, deck - 0.20), 0.13, 0.13, m_dark)
        g.beam((-0.04, s * 0.62, deck - 0.205), (0.13, s * 0.62, deck - 0.20), 0.07, 0.07, m_chrome)
    # mangueras umbilicales hacia el panel de acopladores del modulo (lado -Y)
    for y in (-0.80, -0.88, -0.96):
        p0 = (xb1 - 0.25, y, zt - 0.15)
        p1 = (-0.05, y, deck + 0.10)
        p2 = (0.12, y, zr - 0.25)
        g.beam(p0, p1, 0.05, 0.05, m_hose)
        g.beam(p1, p2, 0.05, 0.05, m_hose)
    me = g.mesh(f"SPMT_SRC_PPU_{L:.2f}_{sp['name']}_{liv_key}")
    _cache[key] = me
    return me


# ------------------------------------------------------------------ TEXTOS (logos y rotulos)
def text_mesh(name, body, size, mat, extrude=0.004):
    key = ('txt', body, size, mat.name)
    if key in _cache:
        return _cache[key]
    cu = bpy.data.curves.new(name, 'FONT')
    cu.body = body
    cu.size = size
    cu.extrude = extrude
    cu.align_x = 'CENTER'
    cu.align_y = 'CENTER'
    cu.materials.append(mat)
    ob = bpy.data.objects.new(name, cu)
    COLL.objects.link(ob)
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    bpy.data.objects.remove(ob, do_unlink=True)
    bpy.data.curves.remove(cu)
    me.name = name
    if not me.materials:
        me.materials.append(mat)
    _cache[key] = me
    return me


# ------------------------------------------------------------------ COLOCACION
def unit_empty(name, x, y, rz=0.0):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = 'ARROWS'
    e.empty_display_size = 2.0
    e.location = (x, y, Z0)
    e.rotation_euler = (0, 0, rz)
    COLL.objects.link(e)
    return e


def child(me, name, parent, loc, rz=0.0, rx=0.0):
    ob = bpy.data.objects.new(name, me)
    COLL.objects.link(ob)
    ob.parent = parent
    ob.location = loc
    ob.rotation_euler = (rx, 0, rz)
    return ob


def side_logos(prefix, parent, xc, yc, sp, brand, liv_key, size=0.17):
    mat = m_logo_d if liv_key in ('blanco', 'amarillo') else m_logo_w
    me = text_mesh(f"SPMT_SRC_Logo_{brand}_{mat.name[-6:]}", brand, size, mat)
    off = sp['W'] / 2 + 0.042          # por delante de orejetas y costillas laterales
    zl = sp['deck'] - 0.135
    child(me, f"{prefix}_Logo_D", parent, (xc, yc - off, zl), rz=0.0, rx=math.pi / 2)
    child(me, f"{prefix}_Logo_I", parent, (xc, yc + off, zl), rz=math.pi, rx=math.pi / 2)


def train(prefix, parent, y_off, mods, sp, liv_key, brand, ppu_L=4.73, ppu=True, steer=0.0, light=False):
    """Tren longitudinal: [PPU] + modulos. Centrado en X del Empty. Devuelve longitud total."""
    lens = [module_len(n, sp, light) for n in mods]
    total = sum(lens) + GAP * (len(mods) - 1)
    ppu_len = (ppu_L + GAP) if ppu else 0.0
    start = -(total + ppu_len) / 2 + ppu_len
    bog = bogie_mesh(sp)
    x = start
    for i, n in enumerate(mods):
        L = lens[i]
        xc = x + L / 2
        tag = "Light" if light else f"{n}A"
        child(module_mesh(n, liv_key, sp, light), f"{prefix}_Mod{i + 1}_{tag}", parent, (xc, y_off, 0))
        for k, xa in enumerate(axle_xs(n, sp, light)):
            for s in (-1, 1):
                lado = 'I' if s > 0 else 'D'
                child(bog, f"{prefix}_Mod{i + 1}_Eje{k + 1}_{lado}", parent,
                      (xc + xa, y_off + s * sp['track'] / 2, 0), rz=steer)
        side_logos(f"{prefix}_Mod{i + 1}", parent, xc, y_off, sp, brand, liv_key)
        x += L + GAP
    if ppu:
        Wp = min(sp['W'] - 0.09, 2.91)
        child(ppu_mesh(liv_key, sp, L=ppu_L, W=Wp), f"{prefix}_PPU", parent, (start - GAP, y_off, 0))
    return total + ppu_len


def media_bars(prefix, parent, x_list, y_a, y_b, sp):
    """Barras transversales entre dos trenes paralelos separados (mangueras/datos)."""
    hw = sp['W'] / 2
    zr = sp['deck'] - 0.26
    for j, x in enumerate(x_list):
        g = GB(m_dark)
        ya, yb = y_a + hw, y_b - hw
        g.box(x - 0.12, x + 0.12, ya, yb, zr - 0.25, zr - 0.02, m_dark)
        g.cyl((x, (ya + yb) / 2, zr - 0.30), 0.04, yb - ya, 'Y', m_hose, segs=8)
        g.cyl((x + 0.06, (ya + yb) / 2, zr - 0.33), 0.03, yb - ya, 'Y', m_elec, segs=8)
        child(g.mesh(f"{prefix}_MediaBar_{j + 1}"), f"{prefix}_MediaBar_{j + 1}", parent, (0, 0, 0))


def side_plates(prefix, parent, x0, x1, sp):
    """Placas de union lateral para 2 modulos acoplados costado con costado (y = 0 entre ambos)."""
    zr = sp['deck'] - 0.26
    g = GB(m_dark)
    n = int((x1 - x0) / 2.8)
    for i in range(n + 1):
        x = x0 + 0.7 + i * 2.8
        if x > x1 - 0.5:
            break
        g.box(x - 0.18, x + 0.18, -0.06, 0.06, zr + 0.02, zr + 0.20, m_dark)
        for y in (-0.035, 0.035):
            g.cyl((x, y, zr + 0.22), 0.03, 0.05, 'Z', m_steel, segs=6)
    child(g.mesh(f"{prefix}_PlacasUnion"), f"{prefix}_PlacasUnion", parent, (0, 0, 0))


def ground_label(name, x, y, line1, line2):
    me1 = text_mesh(f"SPMT_Rotulo_{name}_1", line1, 1.05, m_label_y, extrude=0.0)
    me2 = text_mesh(f"SPMT_Rotulo_{name}_2", line2, 0.62, m_label, extrude=0.0)
    for me, dy in ((me1, 0.0), (me2, 1.25)):
        ob = bpy.data.objects.new(me.name, me)
        COLL.objects.link(ob)
        # legible desde +Y (camara de revision al NW): girado 180 grados
        ob.location = (x, y - dy, Z0 + 0.01)
        ob.rotation_euler = (0, 0, math.pi)


TII, GOLD, COM = SPEC['TII'], SPEC['GOLDHOFER'], SPEC['COMETTO']
Y_BACK, Y_FRONT = 86.0, 106.0

# ------------------------------------------------------------------ FILA TRASERA: CONVOYES
# C1 Booster: 2 trenes paralelos (PPU Z390 + 6A + 6A), separacion entre ejes 7.0 m
SP_C1 = 7.0
e = unit_empty("SPMT_U01_Booster_2x12", -5.0, Y_BACK)
for j, yo in enumerate((-SP_C1 / 2, SP_C1 / 2)):
    train(f"SPMT_U01_T{j + 1}", e, yo, [6, 6], TII, 'rojo', "TII SCHEUERLE")
media_bars("SPMT_U01", e, (-6.5, 9.5), -SP_C1 / 2, SP_C1 / 2, TII)
ground_label("U01", -5.0, Y_BACK + SP_C1 / 2 + 3.4, "C1  BOOSTER  2 x (PPU Z390 + 6A + 6A)",
             "2 trenes paralelos - 24 lineas de eje - 96 ruedas - separacion 7.0 m")

# C2 Ship: 2 trenes paralelos (PPU Z390 + 6A), separacion 6.5 m, Roll-Lift
SP_C2 = 6.5
e = unit_empty("SPMT_U02_Ship_2x6", 24.0, Y_BACK)
for j, yo in enumerate((-SP_C2 / 2, SP_C2 / 2)):
    train(f"SPMT_U02_T{j + 1}", e, yo, [6], TII, 'azul', "ROLL-LIFT")
media_bars("SPMT_U02", e, (-1.0, 5.5), -SP_C2 / 2, SP_C2 / 2, TII)
ground_label("U02", 24.0, Y_BACK + SP_C2 / 2 + 3.4, "C2  SHIP  2 x (PPU Z390 + 6A)",
             "2 trenes paralelos - 12 lineas - 48 ruedas - Roll-Lift")

# C3 2 unidos costado con costado (2-file, 4.86 m), SpaceX
e = unit_empty("SPMT_U03_2File_2x6", 48.0, Y_BACK)
for j, yo in enumerate((-TII['W'] / 2, TII['W'] / 2)):
    Ltot = train(f"SPMT_U03_T{j + 1}", e, yo, [6], TII, 'blanco', "SPACEX")
side_plates("SPMT_U03", e, -Ltot / 2 + 4.93, Ltot / 2, TII)
ground_label("U03", 48.0, Y_BACK + TII['W'] + 3.4, "C3  2 UNIDOS LADO A LADO  2 x (PPU + 6A)",
             "2-file side-by-side - ancho 4.86 m - flota SpaceX")

# ------------------------------------------------------------------ FILA DELANTERA: UNIDADES
e = unit_empty("SPMT_U04_6A_Z350_Mammoet", -13.5, Y_FRONT)
train("SPMT_U04", e, 0.0, [6], TII, 'rojo', "MAMMOET", ppu_L=4.35)
ground_label("U04", -13.5, Y_FRONT + 3.6, "U4  6A + PPU Z350", "Scheuerle - Mammoet - 8.40 m")

e = unit_empty("SPMT_U05_4A_Z390_SpaceX", 3.3, Y_FRONT)
train("SPMT_U05", e, 0.0, [4], TII, 'blanco', "SPACEX")
ground_label("U05", 3.3, Y_FRONT + 3.6, "U5  4A + PPU Z390", "Scheuerle - SpaceX - 5.60 m")

e = unit_empty("SPMT_U06_3A_TII", 15.6, Y_FRONT)
train("SPMT_U06", e, 0.0, [3], TII, 'rojo', "TII SCHEUERLE", ppu=False)
ground_label("U06", 15.6, Y_FRONT + 3.6, "U6  3A SOLO", "Scheuerle - 4.20 m")

e = unit_empty("SPMT_U07_Light_4A", 27.2, Y_FRONT)
train("SPMT_U07", e, 0.0, [4], dict(TII, pitch=1.50, name='TII'), 'rojo', "SPMT LIGHT", ppu=False, light=True)
ground_label("U07", 27.2, Y_FRONT + 3.6, "U7  SPMT LIGHT 4A", "PPU integrada - 9.03 m")

e = unit_empty("SPMT_U08_Kamag_K24_4A", 41.8, Y_FRONT)
train("SPMT_U08", e, 0.0, [4], TII, 'amarillo', "KAMAG K24", ppu_L=4.35, steer=math.radians(30))
ground_label("U08", 41.8, Y_FRONT + 3.6, "U8  KAMAG K24 4A + Z350", "direccion girada 30 grados (crab)")

e = unit_empty("SPMT_U09_Goldhofer_PST_6A", 58.8, Y_FRONT)
train("SPMT_U09", e, 0.0, [6], GOLD, 'gris', "GOLDHOFER", ppu_L=4.40)
ground_label("U09", 58.8, Y_FRONT + 3.9, "U9  GOLDHOFER PST/SL-E 6A", "ancho 3.00 m - paso 1.50 m - 215/75 R17.5")

e = unit_empty("SPMT_U10_Cometto_MSPE_6A", 77.6, Y_FRONT)
train("SPMT_U10", e, 0.0, [6], COM, 'verde', "COMETTO")
ground_label("U10", 77.6, Y_FRONT + 3.6, "U10  COMETTO MSPE 6A", "ancho 2.43 m - paso 1.50 m")

# ------------------------------------------------------------------ CAMARA DE REVISION
cam_coll = get_coll("SF_Camaras")
cd = bpy.data.cameras.new("SF_Cam_SPMTs")
cd.lens = 22
cd.clip_end = 3000
cam = bpy.data.objects.new("SF_Cam_SPMTs", cd)
cam_coll.objects.link(cam)
cam.location = (32.0, 148.0, 34.0)
tgt = Vector((32.0, 84.0, 0.0))
cam.rotation_euler = (tgt - cam.location).to_track_quat('-Z', 'Y').to_euler()

print("SPMTs:", len(COLL.objects), "objetos")
