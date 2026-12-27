# -*- coding: utf-8 -*-
"""Parking Garage de SpaceX Starbase (edificio de aparcamiento de 6 niveles con el Mural de Marte).
Orientado perpendicular a la Highway 4 (con la cara mas corta de 42 m hacia la carretera y la cara larga
de 102 m hacia el eje SE-NW), tal como se observa en las fotografias aereas de RGV y NSF:
- Planta: 42 m en X (X [-272, -230]) x 102 m en Y (Y [-72, 30]).
- Fachada corta SE (Y = -72, mirando a la Highway 4): 42 m de ancho, cerramiento negro con la gran
  aleta/contrafuerte trapezoidal blanca en la esquina SE-SW (X = -272, Y = -72) y el portico trapezoidal
  blanco de acceso en planta baja.
- Fachada larga SW (X = -272, de Y = -72 a Y = 30): 102 m de largo con el gran Mural de Marte
  ('Mars Base Alpha') mirando hacia el Suroeste.
- Cubierta con pergolas/marquesinas solares fotovoltaicas (#182332) longitudinales a lo largo de Y.
Coleccion: SF_ParkingGarage   Prefijo: PG_
"""
import os
import numpy as np
exec(open(os.path.join(SF_DIR, "sf_common.py"), encoding="utf-8").read())

COLL = clear_coll("SF_ParkingGarage")
for n in ("SF_Cam_ParkingGarage", "SF_Cam_Complejo_Completo"):
    o = bpy.data.objects.get(n)
    if o:
        bpy.data.objects.remove(o, do_unlink=True)
    c = bpy.data.cameras.get(n)
    if c and c.users == 0:
        bpy.data.cameras.remove(c)

# ------------------------------------------------------------------ PARAMETROS (ROTADO 90 GRADOS)
# Cara corta (42 m) paralela a la Highway 4 (eje X), cara larga (102 m) perpendicular a la carretera (eje Y)
X0, X1 = -272.0, -230.0             # 42.0 m de ancho (cara corta hacia la carretera, a 15 m al SW de la Gigabay)
Y0, Y1 = -72.0, 30.0                # 102.0 m de fondo (alineado en Y = -72 con la Gigabay y la Starfactory)
Z0 = 0.0
H_GARAGE = 19.0                     # coronacion del peto de nivel 6
H_SOLAR = 22.5                      # coronacion de pergolas solares en azotea
N_LEVELS = 6
FLOOR_DZ = 3.15
SLAB_T = 0.32
XC, YC = (X0 + X1) / 2, (Y0 + Y1) / 2
LX, LY = X1 - X0, Y1 - Y0           # LX = 42.0 m, LY = 102.0 m

# ------------------------------------------------------------------ TEXTURA DEL MURAL DE MARTE
REF_DIR = os.path.join(
    os.path.dirname(SF_DIR), "Soporte", "SimuladorStarship", "referencias", "referencias_bays_parking"
)
P_MURAL_01 = os.path.join(REF_DIR, "01_parking_garage_mars_mural_full.jpeg")
P_MURAL_11 = os.path.join(REF_DIR, "11_gigabay_aerial_and_parking_garage.jpg")
TEX_MURAL_OUT = os.path.join(SF_DIR, "tex_mars_mural.png")


def _ensure_mars_mural_texture():
    if os.path.exists(TEX_MURAL_OUT):
        return bpy.data.images.load(TEX_MURAL_OUT, check_existing=True)
    return bpy.data.images.load(P_MURAL_01, check_existing=True)


# ------------------------------------------------------------------ MATERIALES
m_conc = mat_basic("PG_Hormigon_Forjado", "#D0D4D8", rough=0.82, metal=0.0)
m_conc_dark = mat_basic("PG_Hormigon_Pilar", "#B8BEC4", rough=0.85, metal=0.0)
m_losa = mat_basic("PG_Losa_Exterior", "#A9ACAF", rough=0.88, metal=0.0)
m_asfalto = mat_basic("PG_Asfalto_Vial", "#2A2C30", rough=0.88, metal=0.0)
m_junta = mat_basic("PG_Junta_Losa", "#6F7275", rough=0.9, metal=0.0)
m_linea_bl = mat_basic("PG_Linea_Blanca", "#EAECEF", rough=0.6, metal=0.0)
m_linea_am = mat_basic("PG_Linea_Amarilla", "#E2B226", rough=0.6, metal=0.0)
m_cesped = mat_basic("PG_Cesped_Jardinera", "#486E2B", rough=0.9, metal=0.0)

m_black_louver = mat_banded("PG_Panel_Negro_Ranuras", "#15171A", "#090A0C", period=0.45, width=0.14, axis='Z', rough=0.52, metal=0.25)
add_ribs(m_black_louver, axes='XY', period=0.6, strength=0.15)
m_black_solid = mat_basic("PG_Panel_Negro_Liso", "#141619", rough=0.48, metal=0.22)
add_ribs(m_black_solid, axes='XY', period=0.9, strength=0.08)

m_white_fin = mat_basic("PG_Aleta_Blanca", "#F0F2F5", rough=0.35, metal=0.15)
add_ribs(m_white_fin, axes='Z', period=1.2, strength=0.06)
m_plafon = mat_basic("PG_Plafon_Negro", "#121417", rough=0.6, metal=0.2)
m_led_canopy = mat_basic("PG_LED_Portico", "#FFF6E5", rough=0.2, emit="#FFF5E0", estr=5.5)

m_solar = mat_curtain_glass("PG_Panel_Solar_PV", "#142030", su=1.05, sv=2.0, fw=0.035, refl=0.55,
                            frame='#8A9098', transp_col='#182332')
m_steel_galv = mat_basic("PG_Acero_Galvanizado", "#8A9098", rough=0.42, metal=0.72)
m_steel_dark = mat_basic("PG_Acero_Oscuro", "#282C32", rough=0.45, metal=0.65)
m_cable_mesh = mat_banded("PG_Barandilla_Malla", "#7A8088", "#22252A", period=0.18, width=0.06, axis='Z', rough=0.4, metal=0.7)
m_hvac = mat_basic("PG_HVAC_Cubierta", "#C2C8CF", rough=0.45, metal=0.45)

m_mural = new_mat("PG_Mural_Marte")
nt = m_mural.node_tree
b_mural = bsdf(m_mural)
b_mural.inputs['Roughness'].default_value = 0.62
b_mural.inputs['Metallic'].default_value = 0.05
uv_node = nt.nodes.new('ShaderNodeTexCoord')
uv_node.location = (-500, 0)
tex_main = nt.nodes.new('ShaderNodeTexImage')
tex_main.location = (-200, 120)
tex_main.image = _ensure_mars_mural_texture()
tex_main.extension = 'CLIP'
tex_detail = nt.nodes.new('ShaderNodeTexImage')
tex_detail.location = (-200, -160)
if os.path.exists(P_MURAL_01):
    tex_detail.image = bpy.data.images.load(P_MURAL_01, check_existing=True)
mix_mural = nt.nodes.new('ShaderNodeMix')
mix_mural.data_type = 'RGBA'
mix_mural.location = (80, 60)
mix_mural.inputs['Factor'].default_value = 0.06
nt.links.new(uv_node.outputs['UV'], tex_main.inputs['Vector'])
nt.links.new(uv_node.outputs['UV'], tex_detail.inputs['Vector'])
nt.links.new(tex_main.outputs['Color'], mix_mural.inputs['A'])
nt.links.new(tex_detail.outputs['Color'], mix_mural.inputs['B'])
nt.links.new(mix_mural.outputs['Result'], b_mural.inputs['Base Color'])
add_ribs(m_mural, axes='Z', period=3.15, strength=0.04)

m_car_dark = mat_basic("PG_Vehiculo_Oscuro", "#1E2228", rough=0.25, metal=0.6)
m_car_white = mat_basic("PG_Vehiculo_Blanco", "#E2E6EA", rough=0.25, metal=0.4)
m_car_silver = mat_basic("PG_Vehiculo_Plata", "#AEB4BA", rough=0.28, metal=0.85)
m_car_red = mat_basic("PG_Vehiculo_Rojo", "#9E2424", rough=0.28, metal=0.5)
m_car_glass = mat_basic("PG_Vehiculo_Vidrio", "#10151C", rough=0.08, metal=0.1)
m_car_tire = mat_basic("PG_Vehiculo_Rueda", "#121314", rough=0.8, metal=0.0)

# ------------------------------------------------------------------ 0. EXPLANADA Y APARCAMIENTO EXTERIOR
bm = bmesh.new()
bm_box(bm, ((-300.0 - 215.0) / 2, (-88.0 + 50.0) / 2, -0.185), (85.0, 138.0, 0.33))
mesh_from_bm("PG_Explanada_Hormigon", bm, COLL, m_losa)

bm = bmesh.new()
# Vial entre Highway 4 y fachada corta SE (Y [-87.8, -74.0])
bm_box(bm, ((-298.0 - 215.0) / 2, (-87.8 - 74.0) / 2, -0.012), (83.0, 13.8, 0.024))
# Vial corredor entre Parking Garage y Gigabay (X [-228.5, -216.5], Y [-87.8, 35.0])
bm_box(bm, ((-228.5 - 216.5) / 2, (-87.8 + 35.0) / 2, -0.012), (12.0, 122.8, 0.024))
# Vial lateral SW frente al mural (X [-296.0, -274.0], Y [-87.8, 35.0])
bm_box(bm, ((-296.0 - 274.0) / 2, (-87.8 + 35.0) / 2, -0.012), (22.0, 122.8, 0.024))
mesh_from_bm("PG_Viales_Asfalto", bm, COLL, m_asfalto)

bm = bmesh.new()
bm_box(bm, (XC, Y0 - 1.1, 0.06), (LX + 4.0, 2.2, 0.14))
bm_box(bm, (X1 + 1.1, YC, 0.06), (2.2, LY + 4.0, 0.14))
bm_box(bm, (X0 - 1.1, YC, 0.06), (2.2, LY + 4.0, 0.14))
mesh_from_bm("PG_Acera_Perimetral", bm, COLL, m_conc)

# Lineas de aparcamiento en el vial SW frente al mural
bm_w = bmesh.new()
y_p = -66.0
while y_p <= 26.0:
    bm_box(bm_w, (-280.0, y_p, 0.005), (5.0, 0.12, 0.01))
    y_p += 2.7
mesh_from_bm("PG_Lineas_Parking_Blancas", bm_w, COLL, m_linea_bl)

# ------------------------------------------------------------------ 1. ESTRUCTURA INTERNA: 6 FORJADOS, PILARES Y RAMPA
bm_slabs = bmesh.new()
bm_cols = bmesh.new()
bm_parapets = bmesh.new()
bm_rails = bmesh.new()

# Hueco interior para la rampa de circulacion a lo largo de Y (X [-255, -247], Y [-34, -8])
RX0, RX1, RY0, RY1 = -255.0, -247.0, -34.0, -8.0

for lv in range(N_LEVELS):
    zf = Z0 + lv * FLOOR_DZ
    if lv == 0:
        bm_box(bm_slabs, (XC, YC, zf + 0.10), (LX - 0.4, LY - 0.4, 0.20))
    else:
        bm_box(bm_slabs, ((X0 + RX0) / 2, YC, zf - SLAB_T / 2), (RX0 - X0 - 0.15, LY - 0.3, SLAB_T))
        bm_box(bm_slabs, ((RX1 + X1) / 2, YC, zf - SLAB_T / 2), (X1 - RX1 - 0.15, LY - 0.3, SLAB_T))
        bm_box(bm_slabs, ((RX0 + RX1) / 2, (Y0 + RY0) / 2, zf - SLAB_T / 2), (RX1 - RX0, RY0 - Y0 - 0.15, SLAB_T))
        bm_box(bm_slabs, ((RX0 + RX1) / 2, (RY1 + Y1) / 2, zf - SLAB_T / 2), (RX1 - RX0, Y1 - RY1 - 0.15, SLAB_T))

        for yb in [Y0 + 8.5 * k for k in range(1, 12)]:
            bm_box(bm_slabs, ((X0 + RX0) / 2, yb, zf - SLAB_T - 0.22), (RX0 - X0 - 0.6, 0.45, 0.44))
            bm_box(bm_slabs, ((RX1 + X1) / 2, yb, zf - SLAB_T - 0.22), (X1 - RX1 - 0.6, 0.45, 0.44))

    if lv < N_LEVELS - 1:
        z_next = Z0 + (lv + 1) * FLOOR_DZ
        bm_beam(bm_slabs, ((RX0 + XC) / 2, RY0, zf - 0.1), ((RX0 + XC) / 2, RY1, z_next - 0.1), 3.6, 0.28)
        bm_beam(bm_slabs, ((XC + RX1) / 2, RY1, zf - 0.1), ((XC + RX1) / 2, RY0, z_next - 0.1), 3.6, 0.28)
        bm_beam(bm_parapets, (XC, RY0, zf + 0.4), (XC, RY1, z_next + 0.4), 0.25, 0.9)

    # Antepechos de hormigon visto en fachada NE (hacia la Gigabay)
    if lv > 0:
        bm_box(bm_parapets, (X1 - 0.18, YC, zf + 0.55), (0.32, LY - 0.4, 1.10))
        bm_beam(bm_rails, (X1 - 0.1, Y0 + 0.5, zf + 1.35), (X1 - 0.1, Y1 - 0.5, zf + 1.35), 0.08, 0.45)

Z_ROOF_DECK = 17.8
bm_box(bm_slabs, (XC, YC, Z_ROOF_DECK - SLAB_T / 2), (LX - 0.3, LY - 0.3, SLAB_T))
bm_box(bm_parapets, (X1 - 0.2, YC, (Z_ROOF_DECK + H_GARAGE) / 2), (0.38, LY, H_GARAGE - Z_ROOF_DECK))

for yp in [Y0 + 0.8] + [Y0 + 8.5 * k for k in range(1, 12)] + [Y1 - 0.8]:
    for xp in (X0 + 1.2, X0 + 14.0, X1 - 14.0, X1 - 1.2):
        bm_box(bm_cols, (xp, yp, Z_ROOF_DECK / 2), (0.65, 0.65, Z_ROOF_DECK))

mesh_from_bm("PG_Forjados_Hormigon", bm_slabs, COLL, m_conc)
mesh_from_bm("PG_Pilares_Hormigon", bm_cols, COLL, m_conc_dark)
mesh_from_bm("PG_Antepechos_Hormigon", bm_parapets, COLL, m_conc)
mesh_from_bm("PG_Barandillas_Malla", bm_rails, COLL, m_cable_mesh)

# ------------------------------------------------------------------ 2. FACHADAS CORTAS NEGRAS (SE hacia carretera y NW trasera)
# La fachada corta SE (Y = Y0 = -72, 42 m de ancho) mira directamente a la Highway 4 (como en la foto RGV y foto 11).
# Los primeros 5.5 m de la fachada larga SW junto a la esquina SE (Y [-72, -66.5]) son negros antes de que empiece el mural.
Y_MURAL_START = Y0 + 5.5            # -66.5 m: el mural va de Y = -66.5 a Y = +30.0 (96.5 m)

bm_blk = bmesh.new()
bm_solid = bmesh.new()

# Cerramiento negro ranurado en la cara corta SE hacia la Highway 4 (Y = Y0, X [X0, X1])
bm_box(bm_blk, (XC, Y0 + 0.15, (3.2 + H_GARAGE) / 2), (LX - 0.2, 0.30, H_GARAGE - 3.2))
# Cerramiento negro ranurado en la cara corta trasera NW (Y = Y1, X [X0, X1])
bm_box(bm_blk, (XC, Y1 - 0.15, (3.2 + H_GARAGE) / 2), (LX - 0.2, 0.30, H_GARAGE - 3.2))
# Tramo negro de esquina en la cara larga SW junto a la carretera (X = X0, Y [Y0, Y_MURAL_START])
bm_box(bm_blk, (X0 + 0.15, (Y0 + Y_MURAL_START) / 2, (3.2 + H_GARAGE) / 2), (0.30, Y_MURAL_START - Y0, H_GARAGE - 3.2))

for x_m in [X0 + 3.5 * k for k in range(13)]:
    bm_box(bm_solid, (x_m, Y0 - 0.04, (3.2 + H_GARAGE) / 2), (0.38, 0.14, H_GARAGE - 3.2))
    bm_box(bm_solid, (x_m, Y1 + 0.04, (3.2 + H_GARAGE) / 2), (0.38, 0.14, H_GARAGE - 3.2))
for lv in range(1, N_LEVELS):
    zf = Z0 + lv * FLOOR_DZ
    bm_box(bm_solid, (XC, Y0 - 0.05, zf), (LX, 0.16, 0.55))
    bm_box(bm_solid, (XC, Y1 + 0.05, zf), (LX, 0.16, 0.55))
bm_box(bm_solid, (XC, Y0 - 0.06, H_GARAGE - 0.4), (LX + 0.1, 0.18, 0.8))
bm_box(bm_solid, (XC, Y1 + 0.06, H_GARAGE - 0.4), (LX + 0.1, 0.18, 0.8))

mesh_from_bm("PG_Fachadas_Negras_Ranuradas", bm_blk, COLL, m_black_louver)
mesh_from_bm("PG_Montantes_Negros", bm_solid, COLL, m_black_solid)

# ------------------------------------------------------------------ 3. GRAN MURAL DE MARTE EN LA FACHADA LARGA SW (X = X0)
MURAL_W = Y1 - Y_MURAL_START        # 96.5 m a lo largo de Y
MURAL_Z0 = 3.20
MURAL_Z1 = H_GARAGE                 # 19.0 m
MURAL_H = MURAL_Z1 - MURAL_Z0       # 15.8 m

box("PG_Soporte_Mural", X0 + 0.02, X0 + 0.28, Y_MURAL_START, Y1, MURAL_Z0, MURAL_Z1, m_conc, COLL)

# El mural mira hacia el SW (-X): U va de Y1 hacia Y_MURAL_START (-Y) para que las Starships queden junto a la esquina SE
plane_poly(
    "PG_Mural_Marte_Panel",
    [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)],
    (X0 - 0.03, Y1, MURAL_Z0),
    (0.0, -MURAL_W, 0.0),
    (0.0, 0.0, MURAL_H),
    m_mural,
    COLL,
)

bm_mframe = bmesh.new()
bm_box(bm_mframe, (X0 - 0.04, (Y_MURAL_START + Y1) / 2, MURAL_Z1 + 0.06), (0.14, MURAL_W + 0.2, 0.12))
bm_box(bm_mframe, (X0 - 0.04, (Y_MURAL_START + Y1) / 2, MURAL_Z0 - 0.05), (0.12, MURAL_W + 0.2, 0.10))
mesh_from_bm("PG_Marco_Mural", bm_mframe, COLL, m_steel_dark)

# ------------------------------------------------------------------ 4. ALETAS TRAPEZOIDALES BLANCAS Y PORTICO EN LA CARA CORTA SE
# En la foto RGV del usuario y en la foto 11:
# En la cara corta SE (Y = -72, hacia la Highway 4) se ve:
# - La gran aleta/contrafuerte trapezoidal blanca en la esquina derecha de la cara corta SE (cerca de X1 = -230, hacia la Gigabay),
#   subiendo hasta Z = 19.0 m.
# - El portico trapezoidal blanco de acceso en la esquina SW-SE (X0 = -272, Y0 = -72) doblando hacia el mural.

# Gran aleta trapezoidal blanca en la esquina SE-NE (X = X1, Y = Y0, mirando hacia la Gigabay / carretera)
fin_se_pts = [
    (0.0, 0.0),
    (7.8, 0.0),
    (2.4, H_GARAGE),
    (0.0, H_GARAGE),
]
plane_poly(
    "PG_Aleta_Trapezoidal_Blanca_SE",
    fin_se_pts,
    (X1 - 8.0, Y0 - 0.55, 0.0),
    (1.0, 0.0, 0.0),
    (0.0, 0.0, 1.0),
    m_white_fin,
    COLL,
    depth=0.9,
    N=(0.0, 1.0, 0.0),
)

# Segunda aleta trapezoidal blanca en la esquina NW-SW (X = X0, Y = Y1)
plane_poly(
    "PG_Aleta_Trapezoidal_Blanca_NW",
    fin_se_pts,
    (X0 - 0.45, Y1 - 7.8, 0.0),
    (0.0, 1.0, 0.0),
    (0.0, 0.0, 1.0),
    m_white_fin,
    COLL,
    depth=0.9,
    N=(1.0, 0.0, 0.0),
)

# Portico trapezoidal blanco de acceso en planta baja en la esquina SW-SE (bajo las Starships del mural y doblando por Y0)
CAN_Y0, CAN_Y1 = Y0 - 0.3, Y0 + 24.5
CAN_Z_TOP, CAN_Z_BOT = 3.25, 2.55
canopy_pts = [
    (0.0, CAN_Z_BOT),
    (22.0, CAN_Z_BOT),
    (23.8, 0.0),
    (25.0, 0.0),
    (22.6, CAN_Z_TOP),
    (0.0, CAN_Z_TOP),
]
plane_poly(
    "PG_Portico_Trapezoidal_Blanco",
    canopy_pts,
    (X0 - 1.5, CAN_Y0, 0.0),
    (0.0, 1.0, 0.0),
    (0.0, 0.0, 1.0),
    m_white_fin,
    COLL,
    depth=3.0,
    N=(1.0, 0.0, 0.0),
)
# Tramo del portico blanco que dobla por la cara corta SE hacia la carretera (Y = Y0)
plane_poly(
    "PG_Portico_Frontal_SE_Blanco",
    [(0.0, CAN_Z_BOT), (14.0, CAN_Z_BOT), (14.0, CAN_Z_TOP), (0.0, CAN_Z_TOP)],
    (X0 - 0.3, Y0 - 1.2, 0.0),
    (1.0, 0.0, 0.0),
    (0.0, 0.0, 1.0),
    m_white_fin,
    COLL,
    depth=1.4,
    N=(0.0, 1.0, 0.0),
)

# ------------------------------------------------------------------ 5. CUBIERTA CON PERGOLAS SOLARES LONGITUDINALES (EN Y)
box("PG_Nucleo_Ascensor_SE", X1 - 9.5, X1 - 2.0, Y0 + 2.5, Y0 + 10.5, Z_ROOF_DECK, 21.8, m_black_solid, COLL)
box("PG_Nucleo_Ascensor_NW", X1 - 9.5, X1 - 2.0, Y1 - 10.5, Y1 - 2.5, Z_ROOF_DECK, 21.8, m_black_solid, COLL)

bm_p_steel = bmesh.new()
CANOPY_LEN = 82.0
for yp in np.linspace(-CANOPY_LEN / 2, CANOPY_LEN / 2, 10):
    bm_beam(bm_p_steel, (0.0, yp, 0.0), (0.0, yp, 3.6), 0.26, 0.26)
    bm_beam(bm_p_steel, (-3.6, yp, 3.1), (3.6, yp, 4.2), 0.22, 0.30)
    bm_beam(bm_p_steel, (0.0, yp, 2.2), (-2.2, yp, 3.3), 0.16, 0.16)
    bm_beam(bm_p_steel, (0.0, yp, 2.2), (2.2, yp, 3.9), 0.16, 0.16)
for xp, zp in ((-3.0, 3.2), (0.0, 3.65), (3.0, 4.1)):
    bm_beam(bm_p_steel, (xp, -CANOPY_LEN / 2, zp), (xp, CANOPY_LEN / 2, zp), 0.18, 0.18)
psrc_steel = mesh_from_bm("PG_Pergola_Estructura_SRC", bm_p_steel, COLL, m_steel_galv)
psrc_steel.location = (X0 - 200.0, 0.0, 0.0)
psrc_steel.hide_render = True
psrc_steel.hide_viewport = True

psrc_pv = plane_poly(
    "PG_Pergola_PV_SRC",
    [(0.0, 0.0), (CANOPY_LEN, 0.0), (CANOPY_LEN, 7.4), (0.0, 7.4)],
    (-3.7, -CANOPY_LEN / 2, 3.15),
    (0.0, 1.0, 0.0),
    (0.985, 0.0, 0.172),
    m_solar,
    COLL,
    depth=0.10,
    N=(-0.172, 0.0, 0.985),
)
psrc_pv.location = (X0 - 200.0, 0.0, 0.0)
psrc_pv.hide_render = True
psrc_pv.hide_viewport = True

# 3 filas longitudinales de pergolas solares a lo largo de Y
for idx, xp in enumerate((X0 + 8.5, XC, X1 - 8.5)):
    instance(psrc_steel, f"PG_Pergola_Acero_{idx}", (xp, YC, Z_ROOF_DECK), COLL)
    instance(psrc_pv, f"PG_Pergola_Solar_{idx}", (xp, YC, Z_ROOF_DECK), COLL)

# ------------------------------------------------------------------ 6. VEHICULOS EN EL PARKING Y EXPLANADA
bm_c = bmesh.new()
v_low = bm_box(bm_c, (0.0, 0.0, 0.52), (4.6, 1.92, 0.68))
v_cab = bm_box(bm_c, (-0.15, 0.0, 1.12), (2.5, 1.68, 0.56))
for f in {f for v in v_cab for f in v.link_faces}:
    if abs(f.normal.z) < 0.4:
        f.material_index = 1
for xw in (-1.45, 1.45):
    for yw in (-0.88, 0.88):
        vt = bm_cyl(bm_c, (xw, yw, 0.36), 0.36, 0.26, 'Y', 12)
        for f in {f for v in vt for f in v.link_faces}:
            f.material_index = 2

car_srcs = []
for tag, mat_body in (("Dark", m_car_dark), ("White", m_car_white), ("Silver", m_car_silver), ("Red", m_car_red)):
    c_ob = mesh_from_bm(f"PG_Car_SRC_{tag}", bm_c.copy(), COLL, [mat_body, m_car_glass, m_car_tire])
    c_ob.location = (X0 - 220.0, 0.0, 0.0)
    c_ob.hide_render = True
    c_ob.hide_viewport = True
    car_srcs.append(c_ob)
bm_c.free()

random.seed(42)
car_idx = 0
for yp in range(-64, 24, 7):
    src_c = car_srcs[car_idx % len(car_srcs)]
    instance(src_c, f"PG_Vehiculo_Frente_{car_idx:02d}", (-280.0, yp, 0.0), COLL, 0.0)
    car_idx += 1

for lv in (1, 2, 3, 4, 5):
    zf = Z0 + lv * FLOOR_DZ
    for yp in range(-64, 24, 11):
        src_c = car_srcs[car_idx % len(car_srcs)]
        instance(src_c, f"PG_Vehiculo_Nivel_{car_idx:03d}", (X1 - 4.2, yp, zf), COLL, 0.0)
        car_idx += 1

# ------------------------------------------------------------------ 7. CAMARAS
cam_coll = get_coll("SF_Camaras")

cd_pg = bpy.data.cameras.new("SF_Cam_ParkingGarage")
cd_pg.lens = 21.0
cd_pg.clip_end = 4000.0
cam_pg = bpy.data.objects.new("SF_Cam_ParkingGarage", cd_pg)
cam_coll.objects.link(cam_pg)
cam_pg.location = (-365.0, -145.0, 14.0)
tgt_pg = Vector((-225.0, -25.0, 42.0))
cam_pg.rotation_euler = (tgt_pg - cam_pg.location).to_track_quat('-Z', 'Y').to_euler()

cd_all = bpy.data.cameras.new("SF_Cam_Complejo_Completo")
cd_all.lens = 28.0
cd_all.clip_end = 5000.0
cam_all = bpy.data.objects.new("SF_Cam_Complejo_Completo", cd_all)
cam_coll.objects.link(cam_all)
cam_all.location = (180.0, -350.0, 195.0)
tgt_all = Vector((-65.0, 0.0, 25.0))
cam_all.rotation_euler = (tgt_all - cam_all.location).to_track_quat('-Z', 'Y').to_euler()

print("Parking Garage construido (cara corta hacia Highway 4):", len(COLL.objects), "objetos")
