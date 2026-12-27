# -*- coding: utf-8 -*-
"""Massey's Test Site - SHIP STATIC FIRE STAND + TRINCHERA DE LLAMAS (configuracion vigente 2025-2026).
Coleccion: MS_StaticFire (subcolecciones MS_SF_*)   Prefijo de objetos y materiales: MSF_

Fuente: referencias_masseys_static_fire/INFORME_TECNICO_MASSEYS_STATIC_FIRE_TRENCH.md (+13 fotos).

COORDENADAS
  Todo se modela en las coordenadas LOCALES del informe de Static Fire (origen = eje del stand en la
  rasante Z = 0, +X Este, +Y Norte, -Y Sur/Rio Grande) y al final se traslada cada objeto con
      MSF_OFFSET = (-71.4, -138.2, 0.0)   (local -> MAESTRO de Massey's, definido en ms_common.py)
  de modo que el stand queda en (-71.4, -138.2) maestro, la boca de la trinchera (Y local -40) en
  Y maestro -178.2 y la losa de escape (Y local -58) en -196.2, a ~8 m de la escollera del Rio Grande.
  Los tanques de diluvio usan las X maestras de MTF_Water_H01..H03 (-53.1/-48.8/-44.4 -> local
  18.3/22.6/27.0). Los objetos usan su origen en (0,0,0) local, por lo que las coordenadas de objeto
  (Object texture coords) siguen siendo las locales del informe.

INTERFAZ FUTURA CON MS_TankFarm: empty MSF_Link_TankFarm en la cara trasera del bunker
  (local Y = +24.0 -> maestro Y = -114.2), con los muñones de LOX (X -1.2), CH4 (X +0.2),
  purgas N2 (X +1.4/+2.2) y bandeja electrica (X +3.2) terminados en bridas ciegas.
NO incluye ninguna Starship ni piezas del vehiculo.
"""
import os, random
exec(open(os.path.join(MS_DIR, "ms_common.py"), encoding="utf-8").read())
random.seed(11)

COLL = clear_coll("MS_StaticFire")
C_TR = get_coll("MS_SF_Trinchera", "MS_StaticFire")
C_ST = get_coll("MS_SF_Stand", "MS_StaticFire")
C_TW = get_coll("MS_SF_Torre", "MS_StaticFire")
C_DL = get_coll("MS_SF_Diluvio", "MS_StaticFire")
C_CR = get_coll("MS_SF_Crio_Bunker", "MS_StaticFire")
C_PE = get_coll("MS_SF_Perimetro", "MS_StaticFire")
C_SRC = get_coll("MS_SF_Fuentes_Instancias", "MS_StaticFire")

# ------------------------------------------------------------------ PARAMETROS (informe sec. 2 y 6)
TR_W = 5.25          # semiancho libre interior de la trinchera (10.5 m)
WALL = 1.1           # espesor muros laterales
TR_WO = TR_W + WALL  # 6.35
PIT_N, PIT_Z = 5.5, -6.5            # muro norte del foso / fondo
RAMP_N = -16.5                      # inicio de la rampa ascendente (trinchera abierta de par en par)
RAMP_S = -40.0                      # boca de salida de la rampa (Z = 0)
PAD_X0, PAD_X1, PAD_Y0, PAD_Y1 = -24.0, 48.0, -58.0, 38.0
ST_H = 8.2                          # plano de apoyo de la nave
# Portico exoesqueletico ancho cabalgando sobre la trinchera abierta
GW_X = 8.8                          # eje columnas Oeste/Este (ancho total = 17.6 m)
GW_YN, GW_YS = -3.8, -12.6          # ejes columnas Norte (cara abierta) / Sur (sobre trinchera)
GW_H = 54.0                         # cota puente superior (actuadores hasta 59.2 m)
GW_Z_SIDE = (0.0, 12.0, 23.0, 34.0, 44.5, GW_H)
GW_Z_SOUTH = (12.5, 23.0, 34.0, 44.5, GW_H)
TANK_X = (18.3, 22.6, 27.0); TANK_Y0, TANK_Y1, TANK_R, TANK_Z = -34.0, -6.0, 1.7, 2.3

# ------------------------------------------------------------------ MATERIALES
m_con = mat_concrete("MSF_Concrete_Clean", "#B5B1A8", "#A39E94", joint="#8E8A82", period=6.0, jw=0.05)
m_con_bk = mat_concrete("MSF_Concrete_Bunker", "#BEB9AF", "#A8A398", joint="#A09B91", period=2.4, jw=0.03, var=0.45)
m_scorch = mat_scorched("MSF_Concrete_Scorched", base="#6A655E", soot="#24211F", z_lo=-4.5, z_hi=0.6, wet=0.45)
m_wet = mat_basic("MSF_Concrete_Wet", "#3A3734", rough=0.5)
m_steel = mat_noisy("MSF_Steel_StandDark", "#23262A", "#1A1C1F", scale=0.6, rough=0.5, metal=0.8, bump=0.05, bump_scale=5.0)
m_galv = mat_noisy("MSF_Steel_GalvTower", "#8C9298", "#7A8087", scale=0.5, rough=0.42, metal=0.78, bump=0.03)
m_tower_main = mat_noisy("MSF_Steel_TowerMain", "#42525E", "#344350", scale=0.45, rough=0.44, metal=0.74, bump=0.04, bump_scale=4.0)
m_tower_blue = mat_noisy("MSF_Steel_TowerBlue", "#2B3B48", "#202D38", scale=0.45, rough=0.40, metal=0.76, bump=0.04, bump_scale=4.0)
m_hyd_red = mat_basic("MSF_Pipe_HydRed", "#B82420", rough=0.34, metal=0.25)
m_plate = mat_noisy("MSF_Steel_BlastPlate", "#3E3A36", "#5E4634", scale=0.9, rough=0.62, metal=0.75, bump=0.25, bump_scale=6.0)
m_tank = mat_noisy("MSF_Pipe_WhiteTank", "#E8EAEC", "#D4D6D6", scale=0.25, rough=0.32, metal=0.08, bump=0.0)
m_black = mat_basic("MSF_Pipe_BlackDeluge", "#1E2124", rough=0.4, metal=0.65)
m_inox = mat_basic("MSF_Pipe_CryoInox", "#C8CED4", rough=0.26, metal=0.88)
m_frost = mat_noisy("MSF_Pipe_CryoFrost", "#F0F5F8", "#DDE5EA", scale=3.0, rough=0.72, metal=0.05, bump=0.4, bump_scale=12.0)
m_yel = mat_basic("MSF_Safety_Yellow", "#E5B41E", rough=0.38, metal=0.15)
m_hesco = mat_mesh_grid("MSF_Hesco_Earth", "#A48F72", "#77746C", period=0.16, w=0.018, rough=0.94)
m_earth = mat_noisy("MSF_Hesco_Relleno", "#8F7B60", "#A48F72", scale=1.5, rough=0.95, bump=0.5)
m_led = mat_basic("MSF_LED_WorkLight", "#FFF6E5", rough=0.1, emit="#FFF6E5", estr=6.0)
m_red = mat_basic("MSF_Baliza_Roja", "#FF2211", rough=0.3, emit="#FF2211", estr=15.0)
m_grat = mat_mesh_grid("MSF_Grating_Galv", "#7E848A", "#4C5157", period=0.06, w=0.012, rough=0.5)
m_grat_d = mat_mesh_grid("MSF_Grating_Dark", "#2C2F33", "#17191C", period=0.06, w=0.012, rough=0.55)
m_dark = mat_basic("MSF_Hueco_Oscuro", "#0B0C0D", rough=0.9)
m_rust = mat_basic("MSF_Acero_Oxido", "#5A3F2C", rough=0.7, metal=0.5)
m_box = mat_basic("MSF_Armario_Gris", "#B9BEC2", rough=0.45, metal=0.3)
m_glass = mat_basic("MSF_Lente_Camara", "#101820", rough=0.05, metal=0.2)


def _csub(nt, c, x):
    """c - x (c constante, x socket)."""
    n = nt.nodes.new('ShaderNodeMath'); n.operation = 'SUBTRACT'
    n.inputs[0].default_value = c
    nt.links.new(x, n.inputs[1])
    return n.outputs[0]


def mat_apron(name):
    """Losa de escape: hormigon con abanico de hollin/humedad saliendo de la boca (Y < -40)."""
    m = mat_concrete(name, "#B1ADA4", "#9F9A90", joint="#8E8A82", period=6.0, jw=0.05)
    nt = m.node_tree; b = bsdf(m)
    base_out = b.inputs['Base Color'].links[0].from_socket
    tc, sep = _tc_obj(nt)
    d = _math(nt, 'MAXIMUM', _csub(nt, RAMP_S, sep.outputs['Y']), v1=0.0)       # d = max(0, -40 - y)
    width = _math(nt, 'ADD', _math(nt, 'MULTIPLY', d, v1=0.55), v1=6.5)
    ax = _math(nt, 'ABSOLUTE', sep.outputs['X'])
    fan = _csub(nt, 1.0, _ramp_fac(nt, _math(nt, 'DIVIDE', ax, width), 0.55, 1.0))
    fade = _csub(nt, 1.0, _ramp_fac(nt, d, 2.0, 24.0))
    n = _noise(nt, tc.outputs['Object'], 0.18, 6.0, 0.65)
    nn = _ramp_fac(nt, n.outputs['Fac'], 0.3, 0.7)
    msk = _math(nt, 'MULTIPLY', _math(nt, 'MULTIPLY', fan, fade), _math(nt, 'ADD', _math(nt, 'MULTIPLY', nn, v1=0.6), v1=0.4))
    col = _mix_rgb(nt, msk, base_out, "#3B3732")
    nt.links.new(col, b.inputs['Base Color'])
    nt.links.new(_csub(nt, 0.85, _math(nt, 'MULTIPLY', msk, v1=0.45)), b.inputs['Roughness'])
    return m


m_apron = mat_apron("MSF_Concrete_Apron")


def src(name, bm, mat):
    o = mesh_from_bm(name, bm, C_SRC, mat)
    o.hide_render = True; o.hide_viewport = True
    return o


# ======================================================================================
# 1. EXPLANADA DE HORMIGON (MSF_Pad_Concrete) con hueco para foso + rampa
# ======================================================================================
PZ0 = -0.45
box("MSF_Pad_Concrete_W", PAD_X0, -TR_WO, RAMP_S, PAD_Y1, PZ0, 0.0, m_con, COLL)
box("MSF_Pad_Concrete_E", TR_WO, PAD_X1, RAMP_S, PAD_Y1, PZ0, 0.0, m_con, COLL)
box("MSF_Pad_Concrete_N", -TR_WO, TR_WO, PIT_N + WALL, PAD_Y1, PZ0, 0.0, m_con, COLL)
box("MSF_EscapeApron_South", PAD_X0, PAD_X1, PAD_Y0, RAMP_S, PZ0, 0.0, m_apron, COLL)
# bordillo/cantonera de la losa de escape y canal de drenaje hacia la escollera
bm = bmesh.new()
bm_box(bm, ((PAD_X0 + PAD_X1) / 2, PAD_Y0 + 0.6, -0.02), (PAD_X1 - PAD_X0, 0.5, 0.06))
mesh_from_bm("MSF_Apron_Canal_Drenaje", bm, COLL, mat_basic("MSF_Rejilla_Drenaje", "#3A3C3E", rough=0.6, metal=0.6))

# ======================================================================================
# 2. TRINCHERA DE LLAMAS ABIERTA DE PAR EN PAR (sin puente ni plato deflector)
# ======================================================================================
# fondo del foso + rampa inclinada (perfil YZ extruido en X, abierto desde PIT_N=+5.5 hasta RAMP_S=-40.0)
prof = [(PIT_N, PIT_Z - 0.8), (PIT_N, PIT_Z), (RAMP_N, PIT_Z), (RAMP_S, 0.0), (RAMP_S, PIT_Z - 0.8)]
plane_poly("MSF_Trench_Floor_Ramp", prof, (-TR_W, 0, 0), (0, 1, 0), (0, 0, 1), m_scorch, C_TR,
           depth=2 * TR_W, N=(1, 0, 0))
# muros laterales y muro norte del foso (hasta enrasar a Z = 0)
box("MSF_Trench_Wall_E", TR_W, TR_WO, RAMP_S, PIT_N + WALL, PIT_Z - 0.8, 0.0, m_scorch, C_TR)
box("MSF_Trench_Wall_W", -TR_WO, -TR_W, RAMP_S, PIT_N + WALL, PIT_Z - 0.8, 0.0, m_scorch, C_TR)
box("MSF_Trench_Wall_N", -TR_WO, TR_WO, PIT_N, PIT_N + WALL, PIT_Z - 0.8, 0.0, m_scorch, C_TR)
# angular de acero en la coronacion de los muros + juntas verticales de hormigonado
bm = bmesh.new()
for s in (-1, 1):
    bm_box(bm, (s * (TR_W + 0.06), (RAMP_S + PIT_N) / 2, -0.06), (0.14, PIT_N - RAMP_S, 0.14))
bm_box(bm, (0.0, PIT_N + 0.06, -0.06), (2 * TR_W + 0.24, 0.14, 0.14))
mesh_from_bm("MSF_Trench_Wall_Cantonera", bm, C_TR, m_steel)
bm = bmesh.new()
y = RAMP_S + 6.0
while y < PIT_N:
    for s in (-1, 1):
        zb = PIT_Z if y > RAMP_N else PIT_Z * (y - RAMP_S) / (RAMP_N - RAMP_S)
        bm_box(bm, (s * (TR_W - 0.01), y, zb / 2), (0.04, 0.06, -zb))
    y += 6.0
mesh_from_bm("MSF_Trench_Juntas", bm, C_TR, mat_basic("MSF_Junta_Oscura", "#2A2725", rough=0.9))
# lamina de agua de diluvio encharcada en el fondo del foso
box("MSF_Trench_Charco", -TR_W + 0.02, TR_W - 0.02, RAMP_N + 0.5, PIT_N - 0.02, PIT_Z, PIT_Z + 0.04, m_wet, C_TR)

# sistema de diluvio en el foso: colectores, bajantes y boquillas
bm = bmesh.new()
for s in (-1, 1):
    x = s * (TR_W - 0.35)
    bm_pipe(bm, [(x, -6.4, -0.9), (x, -6.4, -5.6), (x, 4.9, -5.6)], 0.22, 14)
zr = PIT_Z * ((RAMP_N - 1.0) - RAMP_S) / (RAMP_N - RAMP_S) + 0.35      # cota de la rampa al sur del foso plano
bm_pipe(bm, [(-TR_W + 0.1, RAMP_N - 1.0, zr), (TR_W - 0.1, RAMP_N - 1.0, zr)], 0.2, 14)
mesh_from_bm("MSF_Deluge_Colectores_Foso", bm, C_TR, m_black)
bm = bmesh.new()
bm_cyl_dir(bm, (0, 0, 0), (-0.35, 0, -0.12), 0.07, 10)
bm_cyl_dir(bm, (-0.3, 0, -0.1), (-0.42, 0, -0.14), 0.1, 10, r2=0.05)
noz = src("MSF_Deluge_Boquilla_Src", bm, m_steel)
k = 0
for s, rz in ((1, 0.0), (-1, math.pi)):
    y = -6.0
    while y < 4.8:
        instance(noz, "MSF_Deluge_Boquilla_%03d" % k, (s * (TR_W - 0.55), y, -5.6), C_TR, rot_z=rz); k += 1
        y += 0.9
x = -TR_W + 0.6
while x < TR_W - 0.5:
    instance(noz, "MSF_Deluge_Boquilla_%03d" % k, (x, RAMP_N - 1.0 - 0.25, zr), C_TR, rot_z=-math.pi / 2); k += 1
    x += 0.9

# barandillas perimetrales de la trinchera (postes cada 2 m, 1.15 m, abiertas al sur del stand)
bm = bmesh.new()
bm_box(bm, (0, 0, 0.575), (0.06, 0.06, 1.15))
bm_box(bm, (0, 1.0, 1.125), (0.05, 2.0, 0.05))
bm_box(bm, (0, 1.0, 0.6), (0.04, 2.0, 0.04))
bm_box(bm, (0, 1.0, 0.075), (0.02, 2.0, 0.15))
rail = src("MSF_Rail_Src", bm, m_galv)
bm = bmesh.new()
bm_box(bm, (0, 0, 0.575), (0.06, 0.06, 1.15))
post = src("MSF_RailPost_Src", bm, m_galv)
k = 0
for s in (-1, 1):
    y = RAMP_S
    while y < -8.0 - 0.1:
        instance(rail, "MSF_Trench_Rail_%03d" % k, (s * (TR_W + 0.55), y, 0.0), C_TR); k += 1
        y += 2.0
    instance(post, "MSF_Trench_RailPost_%d" % s, (s * (TR_W + 0.55), y, 0.0), C_TR)

# ======================================================================================
# 3. SHIP STATIC FIRE STAND (acero negro): marco base, 4 patas, corona, pasarela, escalera
# ======================================================================================
BB = 1.8; BH = 1.6; SB = 7.25
bm = bmesh.new()
for s in (-1, 1):
    bm_box(bm, (s * (SB - BB / 2), 0, BH / 2), (BB, 2 * SB, BH))                 # vigas N-S
    bm_box(bm, (0, s * (SB - BB / 2), BH / 2), (2 * (SB - BB), BB, BH))          # vigas E-O
    for zz in (0.05, BH - 0.05):                                                # alas sobresalientes
        bm_box(bm, (s * (SB - BB / 2), 0, zz), (BB + 0.16, 2 * SB + 0.16, 0.1))
        bm_box(bm, (0, s * (SB - BB / 2), zz), (2 * SB, BB + 0.16, 0.1))
mesh_from_bm("MSF_Stand_BaseBeams", bm, C_ST, m_steel)
# rigidizadores verticales (grupos cada 0.45 m, como en la foto 03)
bm = bmesh.new()
for s in (-1, 1):
    for g in (-3.6, 3.6):
        for i in range(-3, 4):
            t = g + i * 0.45
            bm_box(bm, (s * (SB + 0.11), t, BH / 2), (0.22, 0.05, BH - 0.2))     # caras E/O
            bm_box(bm, (t, s * (SB + 0.11), BH / 2), (0.05, 0.22, BH - 0.2))     # caras N/S
mesh_from_bm("MSF_Stand_BaseBeams_Rigidizadores", bm, C_ST, m_steel)

# 4 patas macizas inclinadas (cajon trapecial, envolvente convexa) - abertura 7.8 x 5.2 m
ZL0, ZL1 = BH, 6.8
for sx in (-1, 1):
    for sy in (-1, 1):
        bot = [(3.9, 7.25), (7.25, 7.25), (7.25, 3.9), (5.1, 5.1)]
        top = [(1.6, 5.3), (3.75, 3.75), (5.3, 1.6), (3.3, 3.3)]
        pts = [(sx * x, sy * y, ZL0) for (x, y) in bot] + [(sx * x, sy * y, ZL1) for (x, y) in top]
        bm = bmesh.new(); bm_hull(bm, pts)
        mesh_from_bm("MSF_Stand_Leg_%s%s" % ("N" if sy > 0 else "S", "E" if sx > 0 else "W"), bm, C_ST, m_steel)
# vigas de atado bajo la corona en cada cara (dintel de la abertura)
bm = bmesh.new()
for s in (-1, 1):
    bm_box(bm, (0, s * 4.9, 6.5), (3.6, 0.9, 0.6))
    bm_box(bm, (s * 4.9, 0, 6.5), (0.9, 3.6, 0.6))
mesh_from_bm("MSF_Stand_Dinteles", bm, C_ST, m_steel)

# corona octogonal (R ext 5.3 inradio / R int 4.4, Z 6.8-8.2) + bastidor interior octogonal
bm = bmesh.new()
bm_ring(bm, 5.3, 4.4, ZL1, ST_H, 64, outer_poly=8)
mesh_from_bm("MSF_Stand_TopRing", bm, C_ST, m_steel)
bm = bmesh.new()
bm_ring(bm, 4.3, 3.95, 6.95, 7.45, 32, outer_poly=8)
for k in range(8):
    a = math.radians(22.5 + 45 * k)
    bm_beam(bm, (3.95 * math.cos(a), 3.95 * math.sin(a), 7.2), (5.0 * math.cos(a), 5.0 * math.sin(a), 7.2), 0.35, 0.45)
mesh_from_bm("MSF_Stand_Bastidor_Interior", bm, C_ST, m_steel)
bm = bmesh.new()                                                     # rigidizadores en caras del octogono
for k in range(8):
    a = math.radians(45 * k)
    for t in (-1.4, 0.0, 1.4):
        c = Vector((5.36 * math.cos(a) - t * math.sin(a), 5.36 * math.sin(a) + t * math.cos(a), (ZL1 + ST_H) / 2))
        bm_box(bm, c, (0.12, 0.08, ST_H - ZL1 - 0.1), Matrix.Rotation(a, 3, 'Z'))
mesh_from_bm("MSF_Stand_TopRing_Rigidizadores", bm, C_ST, m_box)

# 6 abrazaderas hold-down con actuador hidraulico y escudo termico (instancias cada 60 deg)
bm = bmesh.new()
bm_box(bm, (4.7, 0, 7.9), (0.7, 1.3, 1.2))                              # carcasa blindada
bm_box(bm, (4.25, 0, 8.42), (0.4, 0.6, 0.35))                           # mordaza
bm_box(bm, (4.55, 0, 8.6), (0.9, 0.7, 0.1))                             # tapa
bm_cyl_dir(bm, (3.95, 0, 6.2), (4.45, 0, 7.5), 0.16, 14)                # cilindro hidraulico
bm_cyl_dir(bm, (4.45, 0, 7.5), (4.6, 0, 7.9), 0.07, 10)                 # vastago
clamp_src = src("MSF_Stand_Clamp_Src", bm, m_steel)
bm = bmesh.new()
bm_box(bm, (3.82, 0, 6.85), (0.05, 1.4, 1.3))
shield_src = src("MSF_Stand_ClampShield_Src", bm, m_plate)
for k in range(6):
    a = math.radians(30 + 60 * k)
    instance(clamp_src, "MSF_Stand_Clamp_%d" % (k + 1), (0, 0, 0), C_ST, rot_z=a)
    instance(shield_src, "MSF_Stand_ClampShield_%d" % (k + 1), (0, 0, 0), C_ST, rot_z=a)

# pasarela perimetral en voladizo (16 lados, R 5.3-6.2) con rejilla, rodapie, mensulas y barandilla
WZ = ST_H - 0.05
bm = bmesh.new(); bm_ring(bm, 6.2, 5.25, WZ - 0.1, WZ, 64, outer_poly=16)
mesh_from_bm("MSF_Stand_Walkway", bm, C_ST, m_grat_d)
bm = bmesh.new(); bm_ring(bm, 6.22, 6.15, WZ, WZ + 0.15, 64, outer_poly=16)
for k in range(16):
    a = math.radians(22.5 * k)
    bm_beam(bm, (5.3 * math.cos(a), 5.3 * math.sin(a), 7.0), (6.1 * math.cos(a), 6.1 * math.sin(a), WZ - 0.12), 0.12, 0.2)
    bm_beam(bm, (5.3 * math.cos(a), 5.3 * math.sin(a), WZ - 0.12), (6.15 * math.cos(a), 6.15 * math.sin(a), WZ - 0.12), 0.12, 0.2)
mesh_from_bm("MSF_Stand_Walkway_Mensulas", bm, C_ST, m_steel)
RR = 6.15 / math.cos(math.radians(11.25))
vtx = [(RR * math.cos(math.radians(11.25 + 22.5 * k)), RR * math.sin(math.radians(11.25 + 22.5 * k))) for k in range(16)]
bm = bmesh.new()
for k in range(16):
    p0 = Vector(vtx[k]); p1 = Vector(vtx[(k + 1) % 16])
    mid_a = math.degrees(math.atan2((p0 + p1).y, (p0 + p1).x)) % 360
    if abs(mid_a - 180.0) < 1.0:          # cara Oeste: llegada de la escalera (puerta amarilla aparte)
        continue
    for t in (0.0, 0.5):
        pp = p0.lerp(p1, t)
        bm_box(bm, (pp.x, pp.y, WZ + 0.575), (0.06, 0.06, 1.15))
    for zz, w in ((WZ + 1.15, 0.05), (WZ + 0.6, 0.04)):
        bm_beam(bm, (p0.x, p0.y, zz), (p1.x, p1.y, zz), w)
mesh_from_bm("MSF_Stand_Walkway_Barandilla", bm, C_ST, m_galv)

# escalera inclinada (~52 deg) adosada al lado Oeste + rellano superior + puerta amarilla
SX0, SX1, SYB, SYT = -8.55, -7.65, 6.2, -0.2
NST = 28; rise = WZ / NST; run = (SYB - SYT) / NST
bm = bmesh.new()
for s_x in (SX0, SX1):
    bm_beam(bm, (s_x, SYB + 0.25, 0.0), (s_x, SYT, WZ - 0.1), 0.08, 0.35)
    bm_beam(bm, (s_x, SYB + 0.25, 1.0), (s_x, SYT, WZ + 1.0), 0.05)
    for i in range(0, NST + 1, 5):
        yy = SYB - i * run; zz = i * rise
        bm_box(bm, (s_x, yy, zz + 0.5), (0.05, 0.05, 1.0))
for i in range(1, NST):
    bm_box(bm, ((SX0 + SX1) / 2, SYB - i * run, i * rise - 0.03), (SX1 - SX0, 0.27, 0.05))
bm_box(bm, ((SX0 - 6.1) / 2, -0.75, WZ - 0.05), (abs(SX0) - 6.1, 1.1, 0.1))          # rellano
for (px, py) in ((SX0, -1.25), (SX0, -0.25), (-6.4, -1.25)):
    bm_box(bm, (px, py, WZ / 2), (0.14, 0.14, WZ))                                   # pies del rellano
bm_beam(bm, (SX0, -1.3, WZ + 1.15), (-6.15, -1.3, WZ + 1.15), 0.05)
bm_beam(bm, (SX0, -1.3, WZ + 0.6), (-6.15, -1.3, WZ + 0.6), 0.04)
bm_beam(bm, (SX0, -1.3, WZ + 1.15), (SX0, -0.2, WZ + 1.15), 0.05)
bm_beam(bm, (SX1, -0.2, WZ + 1.15), (-6.15, -0.2, WZ + 1.15), 0.05)
mesh_from_bm("MSF_Stand_Stairs", bm, C_ST, m_steel)
bm = bmesh.new()
for yy in (-0.2, 1.2):
    bm_box(bm, (-6.18, yy, WZ + 0.575), (0.07, 0.07, 1.15))
bm_beam(bm, (-6.18, -0.2, WZ + 1.1), (-6.18, 1.2, WZ + 1.1), 0.06)
bm_beam(bm, (-6.18, -0.2, WZ + 0.55), (-6.18, 1.2, WZ + 0.55), 0.05)
bm_box(bm, ((SX0 + SX1) / 2, -0.2, WZ + 0.9), (0.9, 0.05, 0.05))
mesh_from_bm("MSF_Stand_Puerta_Amarilla", bm, C_ST, m_yel)

# ======================================================================================
# 4. PORTICO EXOESQUELETICO ANCHO SOBRE LA TRINCHERA (54..59.2 m) + PLATAFORMAS EP 155
# ======================================================================================
C4_GW = [(-GW_X, GW_YN), (GW_X, GW_YN), (GW_X, GW_YS), (-GW_X, GW_YS)]


def rail_poly(bm, pts, z, closed=False, h=1.15):
    n = len(pts)
    rng = range(n) if closed else range(n - 1)
    for i in rng:
        p0 = Vector((pts[i][0], pts[i][1], z)); p1 = Vector((pts[(i + 1) % n][0], pts[(i + 1) % n][1], z))
        L = (p1 - p0).length; m = max(1, int(L / 1.8))
        for j in range(m + 1):
            q = p0.lerp(p1, j / m)
            bm_box(bm, (q.x, q.y, z + h / 2), (0.05, 0.05, h))
        bm_beam(bm, p0 + Vector((0, 0, h)), p1 + Vector((0, 0, h)), 0.045)
        bm_beam(bm, p0 + Vector((0, 0, h * 0.52)), p1 + Vector((0, 0, h * 0.52)), 0.035)


# Zapatas de hormigon + placas de anclaje y cartelas de base sobre explanadas E/O (fuera de trinchera y stand)
bm = bmesh.new()
for (x, y) in C4_GW:
    bm_box(bm, (x, y, 0.15), (1.30, 1.30, 0.30))
mesh_from_bm("MSF_Tower_Zapatas", bm, C_TW, m_con)

bm = bmesh.new()
for (x, y) in C4_GW:
    bm_box(bm, (x, y, 0.34), (0.98, 0.98, 0.08))
    bm_box(bm, (x, y, 0.65), (0.94, 0.12, 0.55))
    bm_box(bm, (x, y, 0.65), (0.12, 0.94, 0.55))
mesh_from_bm("MSF_Tower_Placas_Base", bm, C_TW, m_tower_main)

# Portico exoesqueletico principal (acero gris-azulado industrial):
#   - 4 columnas principales Z=0.35..54.0 m
#   - Caras laterales Este (X=+8.8) y Oeste (X=-8.8): 5 modulos con cruces en X (0->12->23->34->44.5->54)
#   - Cara Sur (Y=-12.6, sobre trinchera): vano Z<11.2 despejado + viga cajon/celosia 11.2..12.5 + 4 cruces X
#   - Cara Norte (Y=-3.8, lado nave): COMPLETAMENTE ABIERTA de Z=0 a 53.0 m
bm = bmesh.new()
for (x, y) in C4_GW:
    bm_box(bm, (x, y, (0.35 + GW_H) / 2), (0.72, 0.72, GW_H - 0.35))
    for zz in GW_Z_SIDE[1:]:
        bm_box(bm, (x, y, zz), (0.84, 0.84, 0.18))

# Caras laterales Este (+GW_X) y Oeste (-GW_X): 5 modulos arriostrados en X
for sx in (-1, 1):
    x = sx * GW_X
    for zz in GW_Z_SIDE[1:]:
        bm_beam(bm, (x, GW_YS, zz), (x, GW_YN, zz), 0.38, 0.44)
    for z0, z1 in zip(GW_Z_SIDE[:-1], GW_Z_SIDE[1:]):
        z_lo = 0.55 if z0 == 0.0 else z0 + 0.22
        z_hi = z1 - 0.22
        bm_beam(bm, (x, GW_YS, z_lo), (x, GW_YN, z_hi), 0.28, 0.28)
        bm_beam(bm, (x, GW_YN, z_lo), (x, GW_YS, z_hi), 0.28, 0.28)
        bm_box(bm, (x, (GW_YS + GW_YN) / 2, (z_lo + z_hi) / 2), (0.36, 0.76, 0.76))

# Cara Sur (Y=-12.6): viga cajon/celosia horizontal inferior (Z=11.2..12.5) con tornapuntas de esquina
Z_G0, Z_G1 = 11.2, 12.5
bm_beam(bm, (-GW_X, GW_YS, Z_G0), (GW_X, GW_YS, Z_G0), 0.46, 0.46)
bm_beam(bm, (-GW_X, GW_YS, Z_G1), (GW_X, GW_YS, Z_G1), 0.46, 0.46)
for sx in (-1, 1):
    bm_beam(bm, (sx * GW_X, GW_YS, 8.2), (sx * 5.6, GW_YS, Z_G0), 0.38, 0.42)
    bm_box(bm, (sx * GW_X, GW_YS, 8.2), (0.80, 0.46, 0.80))
    bm_box(bm, (sx * 5.6, GW_YS, Z_G0), (0.75, 0.46, 0.55))
n_web = 8
dx_web = (2 * GW_X) / n_web
for i in range(1, n_web):
    xx = -GW_X + i * dx_web
    bm_beam(bm, (xx, GW_YS, Z_G0), (xx, GW_YS, Z_G1), 0.26, 0.34)
for i in range(n_web):
    xa = -GW_X + i * dx_web; xb = xa + dx_web
    if i % 2 == 0:
        bm_beam(bm, (xa, GW_YS, Z_G0), (xb, GW_YS, Z_G1), 0.22, 0.24)
    else:
        bm_beam(bm, (xa, GW_YS, Z_G1), (xb, GW_YS, Z_G0), 0.22, 0.24)

# Cara Sur (Y=-12.6): 4 modulos monumentales con cruces en X a todo el ancho (17.6 m)
for zz in GW_Z_SOUTH[1:]:
    bm_beam(bm, (-GW_X, GW_YS, zz), (GW_X, GW_YS, zz), 0.42, 0.48)
for z0, z1 in zip(GW_Z_SOUTH[:-1], GW_Z_SOUTH[1:]):
    bm_beam(bm, (-GW_X, GW_YS, z0 + 0.25), (GW_X, GW_YS, z1 - 0.25), 0.34, 0.36)
    bm_beam(bm, (GW_X, GW_YS, z0 + 0.25), (-GW_X, GW_YS, z1 - 0.25), 0.34, 0.36)
    zm = (z0 + z1) / 2
    # Cartelas y montantes nodales en cruce central de cada X y en encuentros con vigas
    bm_box(bm, (0.0, GW_YS, zm), (1.25, 0.44, 1.00))
    bm_box(bm, (0.0, GW_YS, zm), (0.24, 0.50, 1.45))
    bm_box(bm, (0.0, GW_YS, z1), (0.95, 0.46, 0.62))
    for sx in (-1, 1):
        bm_box(bm, (sx * GW_X, GW_YS, z0), (0.85, 0.46, 0.85))
        bm_box(bm, (sx * GW_X, GW_YS, z1), (0.85, 0.46, 0.85))
mesh_from_bm("MSF_Tower_Portico_Principal", bm, C_TW, m_tower_main)

# Plataforma inferior de servicio (Z=11.45) + brazo/placa QD de Ship desde el costado Este (Z~10.6..11.5)
Z_LOW = 11.45
bm = bmesh.new()
bm_box(bm, (0.0, -11.75, Z_LOW), (2 * GW_X - 0.2, 1.7, 0.09))           # pasarela tras viga cajon Sur
bm_box(bm, (7.95, (GW_YS + GW_YN) / 2, Z_LOW), (1.7, GW_YN - GW_YS, 0.09))  # pasarela lateral Este
bm_box(bm, (6.3, -2.9, Z_LOW), (2.4, 2.2, 0.09))                        # plataforma acceso QD Ship
mesh_from_bm("MSF_Tower_Plataforma_Inferior_Rejilla", bm, C_TW, m_grat_d)

bm = bmesh.new()
bm_beam(bm, (-GW_X + 0.2, -10.9, Z_LOW - 0.14), (7.1, -10.9, Z_LOW - 0.14), 0.20, 0.24)
bm_beam(bm, (7.1, -12.4, Z_LOW - 0.14), (7.1, -3.6, Z_LOW - 0.14), 0.22, 0.26)
for yy in (-10.8, -8.5, -6.2, -3.8):
    bm_beam(bm, (7.1, yy, Z_LOW - 0.14), (GW_X, yy, Z_LOW - 0.14), 0.18, 0.22)
# Brazo voladizo de soporte hacia QD de Ship (R = 5.2 m > 4.5 m, Z = 10.9..11.4 > 9.3 m stand, despejado de cryo Z<=10.8)
bm_beam(bm, (7.3, -4.0, Z_LOW - 0.14), (5.05, -2.05, 11.15), 0.24, 0.22)
bm_beam(bm, (7.3, -1.8, Z_LOW - 0.14), (5.05, -1.75, 11.15), 0.20, 0.22)
bm_beam(bm, (GW_X, -4.2, 8.2), (7.1, -4.0, Z_LOW - 0.16), 0.22)
bm_beam(bm, (GW_X, -6.4, 8.2), (6.0, -4.0, Z_LOW - 0.16), 0.22)
rail_poly(bm, [(-GW_X + 0.3, -10.9), (7.1, -10.9), (7.1, -4.0), (5.1, -4.0), (5.1, -1.8), (7.5, -1.8), (7.5, -3.6), (GW_X, -3.6)], Z_LOW + 0.04)
mesh_from_bm("MSF_Tower_Plataforma_Inferior_Estructura", bm, C_TW, m_tower_main)

bm = bmesh.new()
qd_rot = Matrix.Rotation(math.atan2(-1.9, 4.85), 3, 'Z')
bm_box(bm, (5.05, -1.95, 10.6), (0.85, 1.5, 1.5), qd_rot)
bm_box(bm, (4.68, -1.82, 10.55), (0.14, 1.15, 1.10), qd_rot)
mesh_from_bm("MSF_Tower_QD_Ship", bm, C_TW, m_box)

# Plataformas medias-altas (Z = 44.5 m): pasarela Sur + alas laterales envolventes E y O
Z_MID = 44.5
bm = bmesh.new()
bm_box(bm, (0.0, -11.85, Z_MID), (2 * GW_X + 0.1, 1.7, 0.09))           # pasarela de rejilla cara Sur
bm_box(bm, (8.0, (GW_YS + GW_YN) / 2, Z_MID), (1.8, GW_YN - GW_YS + 0.2, 0.09))   # ala lateral Este
bm_box(bm, (-8.15, (GW_YS + GW_YN) / 2, Z_MID), (1.5, GW_YN - GW_YS + 0.2, 0.09)) # ala lateral Oeste
bm_box(bm, (6.45, -6.0, Z_MID), (1.5, 3.6, 0.09))                       # ensanche interno Este hacia nave
bm_box(bm, (-8.7, -3.5, Z_MID - 0.05), (1.8, 1.4, 0.09))                # balcon esquina NW (005_01m41s.jpg)
mesh_from_bm("MSF_Tower_Plataforma_Media_Rejilla", bm, C_TW, m_grat_d)

bm = bmesh.new()
bm_beam(bm, (-GW_X, -11.0, Z_MID - 0.14), (GW_X, -11.0, Z_MID - 0.14), 0.22, 0.26)
bm_beam(bm, (-7.4, -11.0, Z_MID - 0.14), (-7.4, -3.6, Z_MID - 0.14), 0.20, 0.24)
bm_beam(bm, (-GW_X, GW_YN, Z_MID - 2.6), (-7.5, -4.0, Z_MID - 0.16), 0.20)
bm_beam(bm, (7.1, -11.0, Z_MID - 0.14), (7.1, -3.6, Z_MID - 0.14), 0.22, 0.26)
bm_beam(bm, (5.7, -7.8, Z_MID - 0.14), (5.7, -4.2, Z_MID - 0.14), 0.20, 0.24)
for yy in (-7.8, -4.2):
    bm_beam(bm, (5.7, yy, Z_MID - 0.14), (7.1, yy, Z_MID - 0.14), 0.18, 0.22)
bm_beam(bm, (GW_X, GW_YN, Z_MID - 2.9), (5.8, -4.4, Z_MID - 0.16), 0.22)
bm_beam(bm, (GW_X, -7.8, Z_MID - 2.9), (5.8, -7.6, Z_MID - 0.16), 0.22)
bm_beam(bm, (-9.6, -2.8, Z_MID - 0.16), (-7.8, -2.8, Z_MID - 0.16), 0.14, 0.18)
bm_beam(bm, (-9.6, -4.2, Z_MID - 0.16), (-9.6, -2.8, Z_MID - 0.16), 0.14, 0.18)
bm_beam(bm, (-GW_X, GW_YN, Z_MID - 1.8), (-9.5, -3.0, Z_MID - 0.16), 0.16)
rail_poly(bm, [(-7.4, -11.0), (7.1, -11.0)], Z_MID + 0.04)
rail_poly(bm, [(7.1, -11.0), (7.1, -7.8), (5.7, -7.8), (5.7, -4.2), (8.9, -4.2), (8.9, -6.2)], Z_MID + 0.04)
rail_poly(bm, [(-7.4, -11.0), (-7.4, -4.2), (-7.8, -4.2), (-7.8, -2.8), (-9.6, -2.8), (-9.6, -4.2), (-8.9, -4.2), (-8.9, -12.7), (8.9, -12.7), (8.9, -10.8)], Z_MID + 0.04)
mesh_from_bm("MSF_Tower_Plataforma_Media_Estructura", bm, C_TW, m_tower_blue)

# Nueva plataforma EP 155 de actuador de flaps delanteros (Z = 47.0 m) EN UN SOLO LADO (Este +X, lado escalera)
# Recuadro rojo en 005_01m41s.jpg; lado opuesto (-X) conserva solo mensulas de anclaje en espera.
Z_NP = 47.0
NP_ORI = Vector((8.6, -5.0, Z_NP))
NP_ROT = Matrix.Rotation(math.radians(-32.0), 3, 'Z') @ Matrix.Rotation(math.radians(-4.0), 3, 'Y')


def _np_pt(lx, ly, lz):
    return NP_ORI + (NP_ROT @ Vector((lx, ly, lz)))


bm = bmesh.new()
bm_box(bm, _np_pt(-1.4, 0.0, 0.0), (2.8, 2.2, 0.09), NP_ROT)
for i in range(1, 7):
    t = i / 7
    bm_box(bm, (8.05, -8.3 + 2.4 * t, Z_MID + (Z_NP - Z_MID) * t), (0.95, 0.26, 0.045))
mesh_from_bm("MSF_Tower_Plataforma_Actuador_Rejilla", bm, C_TW, m_grat_d)

bm = bmesh.new()
corners_np = [(-2.8, -1.1), (0.0, -1.1), (0.0, 1.1), (-2.8, 1.1)]
for i in range(4):
    a, b = corners_np[i], corners_np[(i + 1) % 4]
    bm_beam(bm, _np_pt(a[0], a[1], -0.14), _np_pt(b[0], b[1], -0.14), 0.18, 0.24)
bm_beam(bm, _np_pt(-1.4, -1.1, -0.14), _np_pt(-1.4, 1.1, -0.14), 0.14, 0.2)
bm_beam(bm, _np_pt(-2.8, 0.0, -0.14), _np_pt(0.0, 0.0, -0.14), 0.14, 0.2)
bm_beam(bm, (GW_X, GW_YN, Z_MID - 0.6), _np_pt(-2.4, 0.8, -0.18), 0.22)
bm_beam(bm, (GW_X, -7.0, Z_MID - 0.6), _np_pt(-2.4, -0.8, -0.18), 0.22)
for xx in (7.55, 8.55):
    bm_beam(bm, (xx, -8.3, Z_MID), (xx, -5.9, Z_NP), 0.07, 0.20)
    bm_beam(bm, (xx, -8.3, Z_MID + 1.05), (xx, -5.9, Z_NP + 1.05), 0.045)
for i in (0, 2, 3):
    a, b = corners_np[i], corners_np[(i + 1) % 4]
    pa = _np_pt(a[0], a[1], 0.04); pb = _np_pt(b[0], b[1], 0.04)
    for t in (0.0, 0.5, 1.0):
        q = pa.lerp(pb, t)
        bm_beam(bm, q, q + Vector((0, 0, 1.15)), 0.05)
    bm_beam(bm, pa + Vector((0, 0, 1.15)), pb + Vector((0, 0, 1.15)), 0.045)
    bm_beam(bm, pa + Vector((0, 0, 0.6)), pb + Vector((0, 0, 0.6)), 0.035)
mesh_from_bm("MSF_Tower_Plataforma_Actuador_Nva", bm, C_TW, m_tower_blue)

# Lado opuesto (-X): unicamente mensulas y orejetas de espera soldadas a la columna NW (sin plataforma)
bm = bmesh.new()
bm_box(bm, (-GW_X + 0.42, GW_YN - 0.15, Z_NP - 0.14), (0.32, 0.30, 0.34))
bm_box(bm, (-GW_X + 0.42, GW_YN + 0.22, Z_NP - 0.14), (0.32, 0.24, 0.34))
bm_box(bm, (-GW_X + 0.42, GW_YN - 0.15, Z_MID + 0.3), (0.38, 0.26, 0.42))
bm_beam(bm, (-GW_X + 0.42, GW_YN - 0.15, Z_MID + 0.3), (-GW_X + 0.42, GW_YN - 0.15, Z_NP - 0.14), 0.14)
mesh_from_bm("MSF_Tower_Soporte_Opuesto_Pendiente", bm, C_TW, m_rust)

# Gran puente superior de coronacion (X=-9.6..+9.6, Y=-12.8..-3.6, Z=54.0 m) en gris-azulado oscuro
Z_BR = GW_H
bm = bmesh.new()
# Vigas principales longitudinales (E-O), transversales (N-S), arriostramiento en planta y mensulas de voladizo
for yy in (-12.6, -10.8, -8.2, -5.8, -3.8):
    bm_beam(bm, (-9.6, yy, Z_BR - 0.35), (9.6, yy, Z_BR - 0.35), 0.32, 0.55)
for xx in (-9.6, -8.8, -4.5, 0.0, 4.5, 8.8, 9.6):
    bm_beam(bm, (xx, -12.8, Z_BR - 0.35), (xx, -3.6, Z_BR - 0.35), 0.30, 0.52)
for xa, xb in ((-8.8, -4.5), (-4.5, 0.0), (0.0, 4.5), (4.5, 8.8)):
    bm_beam(bm, (xa, -12.6, Z_BR - 0.35), (xb, -3.8, Z_BR - 0.35), 0.24)
    bm_beam(bm, (xb, -12.6, Z_BR - 0.35), (xa, -3.8, Z_BR - 0.35), 0.24)
for sx in (-1, 1):
    for yy in (GW_YS, GW_YN):
        bm_beam(bm, (sx * GW_X, yy, Z_BR - 2.3), (sx * 9.5, yy, Z_BR - 0.38), 0.24)
# Bastidor bajo las dos cestas frontales de inspeccion en borde Norte (-3.6..-2.1)
for sx in (-4.5, 4.5):
    bm_beam(bm, (sx - 0.85, -3.6, Z_BR - 0.18), (sx - 0.85, -2.1, Z_BR - 0.18), 0.12)
    bm_beam(bm, (sx + 0.85, -3.6, Z_BR - 0.18), (sx + 0.85, -2.1, Z_BR - 0.18), 0.12)
    bm_beam(bm, (sx - 0.85, -2.1, Z_BR - 0.18), (sx + 0.85, -2.1, Z_BR - 0.18), 0.12)
    bm_beam(bm, (sx, -3.8, Z_BR - 1.25), (sx, -2.2, Z_BR - 0.18), 0.14)
mesh_from_bm("MSF_Tower_Vigas_Refuerzo", bm, C_TW, m_tower_blue)

# Doble pasarela de rejilla oscura + cubierta central de equipos + pasillos extremos + cestas frontales
bm = bmesh.new()
bm_box(bm, (0.0, -11.75, Z_BR), (19.2, 1.9, 0.10))                  # pasarela Sur
bm_box(bm, (0.0, -4.55, Z_BR), (19.2, 1.9, 0.10))                   # pasarela Norte
bm_box(bm, (0.0, -7.75, Z_BR), (13.4, 3.0, 0.10))                   # plataforma central equipos/actuadores
bm_box(bm, (-8.7, -8.2, Z_BR), (1.8, 9.2, 0.10))                    # enlace extremo Oeste
bm_box(bm, (8.7, -8.2, Z_BR), (1.8, 9.2, 0.10))                     # enlace extremo Este (llegada escalera)
for sx in (-4.5, 4.5):
    bm_box(bm, (sx, -2.85, Z_BR - 0.10), (1.7, 1.5, 0.08))          # cestas frontales bajo actuadores
mesh_from_bm("MSF_Tower_Plataformas_Superiores", bm, C_TW, m_grat_d)

# Barandillas del puente superior y cestas
bm = bmesh.new()
rail_poly(bm, [(-9.6, -12.7), (9.6, -12.7), (9.6, -10.8)], Z_BR + 0.05)
rail_poly(bm, [(9.6, -6.2), (9.6, -3.6), (-9.6, -3.6), (-9.6, -12.7)], Z_BR + 0.05)
rail_poly(bm, [(-7.8, -10.8), (7.8, -10.8)], Z_BR + 0.05)
rail_poly(bm, [(-7.8, -5.5), (7.8, -5.5)], Z_BR + 0.05)
for sx in (-4.5, 4.5):
    rail_poly(bm, [(sx - 0.85, -3.6), (sx - 0.85, -2.1), (sx + 0.85, -2.1), (sx + 0.85, -3.6)], Z_BR - 0.06, h=1.05)
mesh_from_bm("MSF_Tower_Barandillas_Superiores", bm, C_TW, m_tower_blue)

# Andamiaje tubular de acceso en ambos extremos del puente superior (005_01m41s.jpg)
bm = bmesh.new()
for sx in (-1, 1):
    x0 = sx * 9.0; x1 = sx * 10.1
    for yy in (-12.5, -10.5, -8.5, -6.0, -3.8):
        bm_cyl_dir(bm, (x1, yy, Z_BR - 1.2), (x1, yy, Z_BR + 2.3), 0.035, 8)
        bm_cyl_dir(bm, (x0, yy, Z_BR), (x0, yy, Z_BR + 2.3), 0.035, 8)
        for zz in (Z_BR - 0.2, Z_BR + 1.05, Z_BR + 2.15):
            bm_cyl_dir(bm, (x0, yy, zz), (x1, yy, zz), 0.03, 6)
    for zz in (Z_BR + 0.05, Z_BR + 1.05, Z_BR + 2.15):
        bm_cyl_dir(bm, (x1, -12.5, zz), (x1, -3.8, zz), 0.03, 6)
mesh_from_bm("MSF_Tower_Andamiaje_Extremos", bm, C_TW, m_galv)

# Dos porticos oscuros de actuadores hidraulicos de flaps delanteros (X=+-4.5, Z=54.0..59.0 m)
bm = bmesh.new()
for sx in (-4.5, 4.5):
    for dx in (-0.95, 0.95):
        bm_beam(bm, (sx + dx, -8.5, Z_BR), (sx + dx * 0.82, -7.5, Z_BR + 4.7), 0.28)
        bm_beam(bm, (sx + dx, -4.5, Z_BR), (sx + dx * 0.82, -5.3, Z_BR + 4.7), 0.28)
        bm_beam(bm, (sx + dx, -8.3, Z_BR + 2.1), (sx + dx, -4.7, Z_BR + 2.1), 0.18)
    bm_beam(bm, (sx - 0.85, -6.4, Z_BR + 4.7), (sx + 0.85, -6.4, Z_BR + 4.7), 0.34)
    bm_beam(bm, (sx, -7.6, Z_BR + 4.6), (sx, -5.0, Z_BR + 4.6), 0.24)
    # Brazos inferiores de retencion hacia el flap delantero
    bm_beam(bm, (sx, -5.0, Z_BR + 0.45), (sx, -2.5, Z_BR + 0.45), 0.22)
    bm_beam(bm, (sx, -4.2, Z_BR + 0.45), (sx, -2.6, Z_BR + 1.4), 0.16)
# Bastidor central uniendo ambos porticos (X=-4.5..+4.5)
bm_beam(bm, (-4.5, -7.8, Z_BR + 1.6), (4.5, -7.8, Z_BR + 1.6), 0.22)
bm_beam(bm, (-4.5, -6.5, Z_BR + 2.6), (4.5, -6.5, Z_BR + 2.6), 0.20)
for xx in (-2.2, 0.0, 2.2):
    bm_beam(bm, (xx, -7.8, Z_BR), (xx, -7.8, Z_BR + 1.6), 0.16)
mesh_from_bm("MSF_Tower_Portico_Flaps", bm, C_TW, m_tower_blue)

# Cilindros actuadores hidraulicos + placas de empuje sobre flaps delanteros
bm = bmesh.new()
for sx in (-4.5, 4.5):
    bm_cyl_dir(bm, (sx, -6.2, Z_BR + 4.3), (sx, -3.5, Z_BR + 1.5), 0.15, 14)
    bm_box(bm, (sx, -2.4, Z_BR + 0.35), (0.72, 0.56, 0.26))
mesh_from_bm("MSF_Tower_Actuadores_Flaps", bm, C_TW, m_steel)

# Vastagos cromados, lineas hidraulicas inox y tanque acumulador cilindrico vertical central
bm = bmesh.new()
for sx in (-4.5, 4.5):
    bm_cyl_dir(bm, (sx, -3.5, Z_BR + 1.5), (sx, -2.5, Z_BR + 0.45), 0.085, 12)
for zz in (Z_BR + 0.65, Z_BR + 1.10):
    bm_pipe(bm, [(-4.45, -7.45, zz), (4.45, -7.45, zz)], 0.04, 10)
bm_cyl_dir(bm, (-0.35, -7.25, Z_BR + 0.15), (-0.35, -7.25, Z_BR + 2.25), 0.34, 18)   # acumulador vertical
mesh_from_bm("MSF_Tower_Hyd_Inox", bm, C_TW, m_inox)

# Lineas hidraulicas rojas alimentando ambos actuadores de flaps
bm = bmesh.new()
bm_pipe(bm, [(-4.5, -7.35, Z_BR + 2.3), (-4.5, -7.35, Z_BR + 0.9), (4.5, -7.35, Z_BR + 0.9), (4.5, -7.35, Z_BR + 2.3)], 0.045, 10)
for sx in (-4.5, 4.5):
    bm_pipe(bm, [(sx, -7.2, Z_BR + 3.4), (sx, -5.8, Z_BR + 3.4), (sx, -4.8, Z_BR + 2.1)], 0.038, 10)
mesh_from_bm("MSF_Tower_Hyd_Roja", bm, C_TW, m_hyd_red)

# Armarios electricos grises y blancos en el puente central (005_01m41s.jpg)
bm = bmesh.new()
for xx, sz in ((-1.7, (0.70, 0.48, 0.95)), (1.35, (0.68, 0.48, 0.85))):
    bm_box(bm, (xx, -7.65, Z_BR + sz[2] / 2 + 0.1), sz)
mesh_from_bm("MSF_Tower_Cajas_Control", bm, C_TW, m_box)

bm = bmesh.new()
for xx, sz in ((0.45, (0.65, 0.45, 0.85)), (2.25, (0.55, 0.45, 0.72))):
    bm_box(bm, (xx, -7.65, Z_BR + sz[2] / 2 + 0.1), sz)
mesh_from_bm("MSF_Tower_Armarios_Blancos", bm, C_TW, m_tank)

# 4 balizas rojas de aviso aeronautico en las esquinas superiores del puente
bm = bmesh.new()
for sx in (-9.45, 9.45):
    for yy in (-12.6, -3.8):
        bm_sphere(bm, (sx, yy, Z_BR + 1.85), 0.18)
mesh_from_bm("MSF_Tower_Balizas", bm, C_TW, m_red)

# Escalera exterior en zigzag adosada a cara Este (+X): X = +8.8..+12.0 m, Y = -10.8..-6.2 m
# 14 tramos/descansillos desde Z=0 hasta Z=54.0 m (> 4.5 m libres hasta tanque de diluvio 1 en X=16.6)
SX, SY = 10.5, -8.5
NFL = 14; FH = GW_H / NFL
bm = bmesh.new()
# Columnas, zancas y barandillas en m_tower_main (indice 0); peldanos y rellanos en m_grat_d (indice 1)
for (dx, dy) in ((-1.45, -2.25), (1.45, -2.25), (1.45, 2.25), (-1.45, 2.25), (-1.45, 0.0), (1.45, 0.0)):
    bm_box(bm, (dx, dy, FH / 2), (0.12, 0.12, FH))
for s, (ya, yb, z0) in ((-1, (-1.25, 1.25, 0.0)), (1, (1.25, -1.25, FH / 2))):
    xc = 0.68 * s
    for xx in (xc - 0.52, xc + 0.52):
        bm_beam(bm, (xx, ya, z0), (xx, yb, z0 + FH / 2), 0.06, 0.22)
        bm_beam(bm, (xx, ya, z0 + 1.05), (xx, yb, z0 + FH / 2 + 1.05), 0.04)
for (a, b) in (((-1.45, -2.25), (1.45, -2.25)), ((1.45, -2.25), (1.45, 2.25)), ((1.45, 2.25), (-1.45, 2.25)), ((-1.45, 2.25), (-1.45, -2.25))):
    bm_beam(bm, (a[0], a[1], FH - 0.05), (b[0], b[1], FH - 0.05), 0.09)
    bm_beam(bm, (a[0], a[1], FH * 0.5 + 1.05), (b[0], b[1], FH * 0.5 + 1.05), 0.04)
    bm_beam(bm, (a[0], a[1], FH + 1.05), (b[0], b[1], FH + 1.05), 0.045)
n_main = len(bm.faces)
for s, (ya, yb, z0) in ((-1, (-1.25, 1.25, 0.0)), (1, (1.25, -1.25, FH / 2))):
    xc = 0.68 * s
    for i in range(1, 10):
        t = i / 10
        bm_box(bm, (xc, ya + (yb - ya) * t, z0 + FH / 2 * t - 0.02), (1.04, 0.26, 0.04))
bm_box(bm, (0.0, 1.75, FH / 2 - 0.04), (2.90, 1.00, 0.08))
bm_box(bm, (0.0, -1.75, FH - 0.04), (2.90, 1.00, 0.08))
bm.faces.ensure_lookup_table()
for fi in range(n_main, len(bm.faces)):
    bm.faces[fi].material_index = 1
stair_src = mesh_from_bm("MSF_Tower_Escalera_Src", bm, C_SRC, [m_tower_main, m_grat_d])
stair_src.hide_render = True; stair_src.hide_viewport = True
for k in range(NFL):
    instance(stair_src, "MSF_Tower_Stairs_%02d" % (k + 1), (SX, SY, k * FH), C_TW)

# Puentes de enlace entre escalera exterior y plataformas del portico (Z=11.45, 44.5, 47.0, 54.0 m)
bm = bmesh.new()
bm_box(bm, (8.95, -9.8, Z_LOW), (0.6, 1.4, 0.08))
bm_box(bm, (8.95, -7.2, Z_MID), (0.6, 1.6, 0.08))
bm_box(bm, (10.5, -8.5, Z_BR), (3.0, 4.5, 0.09))
bm_box(bm, (8.95, -8.5, Z_BR), (0.6, 4.5, 0.09))
mesh_from_bm("MSF_Tower_Stairs_Enlaces_Rejilla", bm, C_TW, m_grat_d)

bm = bmesh.new()
# Barandilla de coronacion sobre el desembarco superior de la escalera (Z = 54.0 m)
rail_poly(bm, [(SX - 1.45, SY - 2.25), (SX + 1.45, SY - 2.25), (SX + 1.45, SY + 2.25), (SX - 1.45, SY + 2.25)], Z_BR + 0.04)
mesh_from_bm("MSF_Tower_Stairs_Coronacion", bm, C_TW, m_tower_main)

# ======================================================================================
# 5. BUNKER PROTECTOR EN TALUD + LINEAS CRIOGENICAS + INTERFAZ CON MS_TankFarm
# ======================================================================================
BKX0, BKX1, BKY0, BKY1, BKH = -10.0, 6.0, 13.0, 24.0, 5.2
bm = bmesh.new()
bm_hull(bm, [(BKX0, BKY0, 0), (BKX1, BKY0, 0), (BKX1, BKY1, 0), (BKX0, BKY1, 0),
             (BKX0 + 4.4, BKY0 + 4.5, BKH), (BKX1 - 4.4, BKY0 + 4.5, BKH), (BKX1 - 4.4, BKY1, BKH), (BKX0 + 4.4, BKY1, BKH)])
mesh_from_bm("MSF_CryoBunker", bm, C_CR, m_con_bk)
# muro frontal de embocadura con boca oscura por donde salen los colectores
box("MSF_CryoBunker_Embocadura", -2.6, 3.4, BKY0 - 0.9, BKY0 + 1.4, 0.0, 2.3, m_con_bk, C_CR)
box("MSF_CryoBunker_Boca", -2.2, 3.0, BKY0 - 0.95, BKY0 - 0.85, 0.25, 1.95, m_dark, C_CR)
# casetas/equipos sobre la cubierta del bunker
box("MSF_CryoBunker_Equipo_1", -3.2, -0.8, 19.5, 22.5, BKH, BKH + 1.6, m_box, C_CR)
box("MSF_CryoBunker_Equipo_2", -0.2, 0.6, 20.0, 23.2, BKH, BKH + 1.1, m_box, C_CR)

YE = BKY0 - 0.9
LOX = [(-1.2, YE, 1.2), (-1.2, 9.6, 1.2), (8.45, 9.6, 1.2), (8.45, -3.0, 1.2), (8.45, -3.0, 10.60),
       (6.5, -2.7, 10.60), (5.05, -1.90, 10.60)]
CH4 = [(0.2, YE, 1.2), (0.2, 10.4, 1.2), (9.20, 10.4, 1.2), (9.20, -3.0, 1.2), (9.20, -3.0, 10.05),
       (6.5, -3.1, 10.05), (5.05, -2.15, 10.05), (4.95, -2.05, 10.40)]
bm = bmesh.new()
bm_pipe(bm, LOX, 0.2, 16); bm_pipe(bm, CH4, 0.2, 16)
mesh_from_bm("MSF_Cryo_Pipes_LOX_CH4", bm, C_CR, m_frost)
bm = bmesh.new()
for x in (1.4, 2.2):
    bm_pipe(bm, [(x, YE, 1.1), (x, YE - 0.6, 0.6), (x, 8.3, 0.6), (x, 7.9, 0.75)], 0.1, 10)
mesh_from_bm("MSF_Cryo_Pipes_Purga_N2", bm, C_CR, m_inox)
bm = bmesh.new()                                                      # bridas y valvulas
for pts, r in ((LOX, 0.2), (CH4, 0.2)):
    for (a, b) in zip(pts[:-1], pts[1:]):
        a = Vector(a); b = Vector(b)
        if (b - a).length > 3.0:
            m_ = a.lerp(b, 0.5)
            bm_cyl_dir(bm, m_ - (b - a).normalized() * 0.06, m_ + (b - a).normalized() * 0.06, r + 0.09, 16)
bm_box(bm, (1.8, 7.65, 0.575), (1.4, 0.5, 1.15))
for x in (1.4, 2.2):                                                   # durmientes de las purgas
    for yy in (10.6, 8.8):
        bm_box(bm, (x, yy, 0.25), (0.35, 0.3, 0.5))
mesh_from_bm("MSF_Cryo_Bridas_Valvulas", bm, C_CR, m_steel)
# soportes bajos en T (instancias)
bm = bmesh.new()
bm_box(bm, (0, 0, 0.5), (0.15, 0.15, 1.0)); bm_box(bm, (0, 0, 0.98), (0.8, 0.2, 0.08))
bm_box(bm, (0, 0, 0.03), (0.5, 0.5, 0.06))
sup = src("MSF_Cryo_Soporte_Src", bm, m_steel)
k = 0
for pts in (LOX, CH4):
    for (a, b) in zip(pts[:3], pts[1:4]):
        a = Vector(a); b = Vector(b)
        L = (b - a).length; n_ = int(L / 3.0)
        rz = math.atan2(b.y - a.y, b.x - a.x) + math.pi / 2
        for j in range(1, n_ + 1):
            q = a.lerp(b, (j - 0.5) / n_)
            instance(sup, "MSF_Cryo_Soporte_%02d" % k, (q.x, q.y, 0.0), C_CR, rot_z=rz); k += 1
# subida vertical adosada a la columna NE del nuevo portico (X=+8.8, Y=-3.8): abrazaderas
bm = bmesh.new()
for zz in (3.0, 5.5, 8.0, 10.0):
    bm_beam(bm, (8.15, -3.35, zz), (9.50, -3.35, zz), 0.12)
    for x in (8.45, 9.20):
        bm_beam(bm, (x, -3.55, zz), (x, -2.75, zz), 0.10)
mesh_from_bm("MSF_Cryo_Abrazaderas_Torre", bm, C_CR, m_galv)

# interfaz con MS_TankFarm (cara trasera del bunker, Y = +24.0): munones con brida ciega
bm = bmesh.new()
for (x, z, r) in ((-1.2, 1.2, 0.2), (0.2, 1.2, 0.2), (1.4, 1.1, 0.11), (2.2, 1.1, 0.11)):
    bm_cyl_dir(bm, (x, BKY1 - 0.2, z), (x, BKY1 + 0.8, z), r, 16)
    bm_cyl_dir(bm, (x, BKY1 + 0.8, z), (x, BKY1 + 0.9, z), r + 0.1, 16)
bm_box(bm, (3.2, BKY1 + 0.35, 1.0), (0.6, 1.1, 0.25))
mesh_from_bm("MSF_Link_TankFarm_Munones", bm, C_CR, m_inox)
emp = bpy.data.objects.new("MSF_Link_TankFarm", None)
emp.empty_display_type = 'ARROWS'; emp.empty_display_size = 2.0
emp.location = (0.5, BKY1, 1.2); C_CR.objects.link(emp)

# ======================================================================================
# 6. SISTEMA DE DILUVIO: 3 tanques de agua + auxiliar + botellas GN2 + colectores negros
# ======================================================================================
TL = TANK_Y1 - TANK_Y0; TYC = (TANK_Y0 + TANK_Y1) / 2
bm = bmesh.new()
bm_tank_h(bm, (0, 0, 0), TL, TANK_R, 'Y', 32)
tank_src = src("MSF_Deluge_Tank_Src", bm, m_tank)
bm = bmesh.new()                                                      # cunas de hormigon (4 por tanque)
for x in TANK_X:
    for yy in (-30.5, -24.0, -16.0, -9.5):
        bm_box(bm, (x, yy, 0.45), (2.7, 0.9, 0.9))
        bm_box(bm, (x, yy, 0.95), (2.0, 0.6, 0.25))
mesh_from_bm("MSF_Deluge_Cunas", bm, C_DL, m_con)
for i, x in enumerate(TANK_X):
    instance(tank_src, "MSF_Deluge_Tank_%d" % (i + 1), (x, TYC, TANK_Z), C_DL)
# cuellos de cisne negros en U sobre el lomo + colector longitudinal
bm = bmesh.new()
zt = TANK_Z + TANK_R
bm_pipe(bm, [(0, 0, zt - 0.2), (0, 0, zt + 1.0), (2.15, 0, zt + 1.0), (2.15, 0, TANK_Z + 0.7)], 0.25, 14)
bm_cyl_dir(bm, (0, 0, zt - 0.05), (0, 0, zt + 0.1), 0.42, 16)
gn_src = src("MSF_Deluge_CuelloCisne_Src", bm, m_black)
k = 0
for x in TANK_X:
    for yy in (-12.0, -16.5):
        instance(gn_src, "MSF_Deluge_CuelloCisne_%d" % k, (x, yy, 0), C_DL); k += 1
bm = bmesh.new()
for x in TANK_X:
    bm_pipe(bm, [(x + 2.15, -18.0, TANK_Z + 0.7), (x + 2.15, -9.0, TANK_Z + 0.7)], 0.22, 12)
mesh_from_bm("MSF_Deluge_Colector_Superior", bm, C_DL, m_black)
# colectores principales de salida hacia el foso: pasan entre columna NE (Y=-3.8) y escalera (Y<=-6.2)
YK = (-5.85, -5.18, -4.51)
bm = bmesh.new()
for x, yk in zip(TANK_X, YK):
    bm_pipe(bm, [(x, TANK_Y1 - 1.4, 1.25), (x, yk, 1.25), (x, yk, 0.65), (7.8, yk, 0.65), (7.8, yk, -1.0)], 0.31, 18)
mesh_from_bm("MSF_Deluge_Pipes", bm, C_DL, m_black)
bm = bmesh.new()
for x, yk in zip(TANK_X, YK):
    bm_box(bm, (14.2, yk, 0.65), (0.9, 0.62, 0.85))                    # valvulas de mariposa (despejadas de escalera y tanque 1)
    bm_cyl_dir(bm, (14.2, yk, 1.08), (14.2, yk, 1.55), 0.06, 8)
    bm_cyl_dir(bm, (14.2, yk, 1.55), (14.2, yk, 1.60), 0.38, 20)        # volante
    for xx in (10.2, 13.0, 15.8):
        bm_box(bm, (xx, yk, 0.17), (0.5, 0.56, 0.34))                   # durmientes
mesh_from_bm("MSF_Deluge_Valvulas", bm, C_DL, m_steel)
box("MSF_Deluge_Arqueta", 7.2, 8.3, -6.3, -4.0, 0.0, 0.25, m_con, C_DL)
# tanque auxiliar de agua (14.5 x O 2.6) y bateria de presurizadores GN2 (O 1.6 x 9.0)
bm = bmesh.new(); bm_tank_h(bm, (34.4, -1.2, 1.9), 14.5, 1.3, 'Y', 28)
for yy in (-6.0, -1.2, 3.6):
    bm_box(bm, (34.4, yy, 0.4), (2.0, 0.7, 0.8))
mesh_from_bm("MSF_Deluge_Tank_Aux", bm, C_DL, m_tank)
bm = bmesh.new(); bm_tank_h(bm, (0, 0, 0), 9.0, 0.8, 'Y', 24)
gn2_src = src("MSF_Deluge_GN2_Src", bm, m_tank)
GN2X = (34.0, 36.2, 38.4, 40.6)
for i, x in enumerate(GN2X):
    instance(gn2_src, "MSF_Deluge_GN2_%d" % (i + 1), (x, -21.3, 1.5), C_DL)
bm = bmesh.new()
for x in GN2X:
    for yy in (-24.3, -18.3):
        bm_box(bm, (x, yy, 0.35), (1.4, 0.5, 0.7))
mesh_from_bm("MSF_Deluge_GN2_Cunas", bm, C_DL, m_con)
bm = bmesh.new()
for x in GN2X:
    bm_pipe(bm, [(x, -16.9, 1.5), (x, -16.2, 1.5), (x, -16.2, 1.9)], 0.12, 10)
bm_pipe(bm, [(GN2X[-1], -16.2, 1.9), (28.4, -16.2, 1.9)], 0.18, 12)
bm_pipe(bm, [(34.4, -7.6, 1.0), (34.4, -9.0, 1.0), (29.2, -9.0, 1.0), (28.3, -9.0, 1.6)], 0.2, 12)
bm_pipe(bm, [(34.4, 5.4, 1.0), (34.4, 7.0, 0.5), (34.4, 25.0, 0.5)], 0.125, 12)
mesh_from_bm("MSF_Deluge_Tuberias_GN2_Reposicion", bm, C_DL, m_black)
bm = bmesh.new()
for yy in (9.0, 12.0, 15.0, 18.0, 21.0, 24.0):
    bm_box(bm, (34.4, yy, 0.19), (0.5, 0.4, 0.38))
bm_box(bm, (31.5, -9.0, 0.4), (0.5, 0.5, 0.8))
for x in GN2X:
    bm_box(bm, (x, -16.2, 0.3), (0.3, 0.3, 0.6))
mesh_from_bm("MSF_Deluge_Durmientes", bm, C_DL, m_con)

# ======================================================================================
# 7. PERIMETRO: muros Hesco, mastiles de focos, pararrayos, camaras, bolardos
# ======================================================================================
bm = bmesh.new()
bmesh.ops.create_cube(bm, size=1.0)
for v in bm.verts:
    v.co.x *= 2.15; v.co.y *= 2.15; v.co.z = (v.co.z + 0.5) * 2.08
hesco_src = src("MSF_Hesco_Src", bm, m_hesco)
k = 0
for row in range(2):
    x = -12.0 + 1.1
    while x < 21.0:
        instance(hesco_src, "MSF_Hesco_%03d" % k, (x, 29.0, row * 2.1), C_PE); k += 1
        x += 2.2
    y = 29.0 + 2.2
    while y < 37.5:
        instance(hesco_src, "MSF_Hesco_%03d" % k, (-13.1, y, row * 2.1), C_PE); k += 1
        y += 2.2
bm = bmesh.new()
bm_box(bm, ((-12.0 + 21.0) / 2 - 0.55, 29.0, 4.2), (33.0, 2.0, 0.08))
bm_box(bm, (-13.1, (30.1 + 37.9) / 2, 4.2), (2.0, 7.8, 0.08))
mesh_from_bm("MSF_Hesco_Relleno_Superior", bm, C_PE, m_earth)

# mastiles de iluminacion (~15 m) con bancos de focos LED orientados al stand
bm = bmesh.new()
bm_cyl_dir(bm, (0, 0, 0), (0, 0, 15.0), 0.22, 12, r2=0.12)
bm_box(bm, (0, 0, 0.25), (0.9, 0.9, 0.5))
bm_box(bm, (0.0, 0.0, 15.0), (2.6, 0.12, 0.12))
bm_box(bm, (0.0, 0.0, 15.9), (2.6, 0.12, 0.12))
mast_src = src("MSF_LightMast_Src", bm, m_galv)
bm = bmesh.new()
for xx in (-0.95, -0.32, 0.32, 0.95):
    for zz in (15.25, 15.75):
        bm_box(bm, (xx, -0.1, zz), (0.55, 0.06, 0.4))
led_src = src("MSF_LightMast_LED_Src", bm, m_led)
for i, (x, y) in enumerate(((-19.0, 6.0), (-19.0, -46.0), (42.0, -50.0))):
    rz = math.atan2(-y, -x) + math.pi / 2
    instance(mast_src, "MSF_LightMast_%d" % (i + 1), (x, y, 0), C_PE, rot_z=rz)
    instance(led_src, "MSF_LightMast_LED_%d" % (i + 1), (x, y, 0), C_PE, rot_z=rz)
# pararrayos alto (~25 m) en celosia triangular junto al borde suroeste
bm = bmesh.new()
tri = [(0.45 * math.cos(a), 0.45 * math.sin(a)) for a in (0, 2.094, 4.189)]
for (x, y) in tri:
    bm_cyl_dir(bm, (x, y, 0), (x * 0.5, y * 0.5, 24.0), 0.04, 6)
for j in range(24):
    a0 = tri[j % 3]; a1 = tri[(j + 1) % 3]
    f0 = 1 - 0.5 * j / 24; f1 = 1 - 0.5 * (j + 1) / 24
    bm_cyl_dir(bm, (a0[0] * f0, a0[1] * f0, j), (a1[0] * f1, a1[1] * f1, j + 1), 0.02, 5)
bm_cyl_dir(bm, (0, 0, 24.0), (0, 0, 27.0), 0.03, 6)
ob = mesh_from_bm("MSF_Pararrayos", bm, C_PE, m_galv); ob.location = (-22.0, -36.0, 0)
bm = bmesh.new(); bm_sphere(bm, (-22.0, -36.0, 24.3), 0.12)
mesh_from_bm("MSF_Pararrayos_Baliza", bm, C_PE, m_red)
# postes de camaras de seguimiento (cajas blindadas)
bm = bmesh.new()
bm_cyl_dir(bm, (0, 0, 0), (0, 0, 3.0), 0.08, 10)
bm_box(bm, (0, 0, 0.2), (0.6, 0.6, 0.4))
bm_box(bm, (0, -0.1, 3.25), (0.45, 0.65, 0.4))
cam_src = src("MSF_CamPost_Src", bm, m_box)
bm = bmesh.new(); bm_cyl_dir(bm, (0, -0.43, 3.25), (0, -0.5, 3.25), 0.12, 12)
lens_src = src("MSF_CamPost_Lente_Src", bm, m_glass)
for i, (x, y) in enumerate(((-14.0, -48.0), (16.0, -52.0), (-16.0, 16.0), (30.0, 6.0), (-20.0, -20.0))):
    rz = math.atan2(-y, -x) + math.pi / 2
    instance(cam_src, "MSF_CamTower_%d" % (i + 1), (x, y, 0), C_PE, rot_z=rz)
    instance(lens_src, "MSF_CamTower_Lente_%d" % (i + 1), (x, y, 0), C_PE, rot_z=rz)
# bolardos amarillos y armarios electricos junto al pie de la escalera
bm = bmesh.new()
for (x, y) in ((-9.5, 8.5), (-9.5, 4.0), (-9.5, -0.5), (-10.2, -3.8)):
    bm_cyl_dir(bm, (x, y, 0), (x, y, 1.1), 0.12, 12)
mesh_from_bm("MSF_Bolardos", bm, C_PE, m_yel)
box("MSF_Armario_Electrico_1", -12.5, -11.0, 9.0, 10.0, 0.0, 2.0, m_box, C_PE)
box("MSF_Armario_Electrico_2", 12.0, 13.6, 8.2, 9.2, 0.0, 2.0, m_box, C_PE)

# ======================================================================================
# 8. LOCAL -> MAESTRO
# ======================================================================================
shift_coll(COLL, MSF_OFFSET)
n_obj = len(COLL.all_objects)
print("MS_StaticFire OK: %d objetos, offset %s" % (n_obj, tuple(MSF_OFFSET)))
