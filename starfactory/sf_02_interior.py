# -*- coding: utf-8 -*-
"""PARTE 2: estructura interior - pilares en celosia blancos, vigas carrileras marron rojizo,
puentes grua amarillos de doble viga, porticos de cubierta, correas y luminarias."""
import os
exec(open(os.path.join(SF_DIR, "sf_common.py"), encoding="utf-8").read())

random.seed(11)
CS = clear_coll("SF_Estructura_Interior")
CG = clear_coll("SF_Puentes_Grua")
CL = clear_coll("SF_Iluminacion_Interior")

mat_basic("SF_Acero_Blanco", "#EEF0F2", 0.42, 0.25)
mat_basic("SF_Viga_Carrilera", "#6E3B2B", 0.5, 0.35)
mat_basic("SF_Grua_Amarillo", "#E5A910", 0.38, 0.2)
mat_basic("SF_Grua_Negro", "#141516", 0.45, 0.5)
mat_basic("SF_Cable_Acero", "#8A8F94", 0.3, 0.9)
mat_basic("SF_Luminaria_Cobre", "#7A4A2A", 0.35, 0.8)
mat_basic("SF_Luminaria_Emisor", "#FFF2DD", 0.5, 0.0, emit="#FFF0D8", estr=25.0)
WS, RB = M("SF_Acero_Blanco"), M("SF_Viga_Carrilera")
YL, BK, CB = M("SF_Grua_Amarillo"), M("SF_Grua_Negro"), M("SF_Cable_Acero")

ROOF_T = 0.5      # espesor cubierta
CH = 0.45         # semiseparacion de cordones del pilar (eje Y)


def tag(vs, idx):
    for f in {f for v in vs for f in v.link_faces}:
        f.material_index = idx


# ------------------------------------------------------------------ PILAR EN CELOSIA
def lattice_column(name, H):
    bm = bmesh.new()
    for s in (-1, 1):
        bm_box(bm, (0, s * CH, H / 2), (0.36, 0.36, H))                 # cordones
    bm_box(bm, (0, 0, 0.03), (0.9, 1.6, 0.06))                         # placa base
    step = 1.6
    z = 0.4
    k = 0
    while z + step <= H - 0.2:
        bm_box(bm, (0, 0, z), (0.14, 2 * CH, 0.14))                    # montante horizontal
        s = 1 if k % 2 == 0 else -1
        bm_beam(bm, (0, -s * CH, z), (0, s * CH, z + step), 0.12)       # diagonal zig-zag
        z += step; k += 1
    bm_box(bm, (0, 0, z), (0.14, 2 * CH, 0.14))
    bm_box(bm, (0, 0, H - 0.15), (0.5, 2 * CH + 0.5, 0.3))             # capitel
    ob = mesh_from_bm(name, bm, CS, WS)
    ob.location = (0, 0, -1000); ob.hide_render = True; ob.hide_viewport = True
    return ob


COL_SRC = {h: lattice_column(f"SF_Pilar_Celosia_SRC_{int(h * 10)}", h - ROOF_T - 1.2)
           for h in (H_FRONT, H_MID, H_REAR)}

ROWS = [(-70.9, H_FRONT), (-49.0, H_FRONT), (Y_FM, H_FRONT), (-2.0, H_MID),
        (Y_MR, H_MID), (46.0, H_REAR), (68.9, H_REAR)]
XS = [X_SW + 1.0 + BAY * k for k in range(25) if X_SW + 1.0 + BAY * k < X_NE - 0.8]
n = 0
for (y, h) in ROWS:
    for x in XS:
        if y < Y_OFF_NW and x > X_OFF0 - 1.0:
            continue                                                    # zona del edificio de oficinas
        instance(COL_SRC[h], f"SF_Pilar_{n:03d}", (x, y, 0), CS)
        n += 1
print("pilares:", n)

# ------------------------------------------------------------------ VIGAS CARRILERAS
# (y_a, y_b, cota carril, x_max)
SPANS = [(-70.9, -49.0, 19.0, X_OFF0), (-49.0, Y_FM, 19.0, X_OFF0),
         (Y_FM, -2.0, 13.8, X_NE - 0.4), (-2.0, Y_MR, 13.8, X_NE - 0.4),
         (Y_MR, 46.0, 10.3, X_NE - 0.4), (46.0, 68.9, 10.3, X_NE - 0.4)]
bm = bmesh.new()
for (ya, yb, zr, xm) in SPANS:
    for y in (ya + CH + 0.43, yb - CH - 0.43):
        L = xm - (X_SW + 0.4)
        cx = (xm + X_SW + 0.4) / 2
        bm_box(bm, (cx, y, zr - 0.5), (L, 0.16, 1.0))                  # alma
        bm_box(bm, (cx, y, zr - 0.04), (L, 0.5, 0.08))                 # ala sup.
        bm_box(bm, (cx, y, zr - 0.96), (L, 0.5, 0.08))                 # ala inf.
        for x in XS:                                                    # mensulas sobre pilares
            if x < xm:
                bm_box(bm, (x, y - math.copysign(0.2, y - (ya + yb) / 2), zr - 1.3), (0.5, 0.6, 0.6))
mesh_from_bm("SF_Vigas_Carrileras", bm, CS, RB)

# ------------------------------------------------------------------ PORTICOS Y CORREAS DE CUBIERTA
SECTIONS = [  # (y0, y1, h, x_max)
    (Y_SE, Y_FM, H_FRONT, X_OFF0), (Y_FM, Y_MR, H_MID, X_NE),
    (Y_MR, Y_NW, H_REAR, X_NE)]
bm = bmesh.new()
for (y0, y1, h, xm) in SECTIONS:
    zt = h - ROOF_T
    for x in XS:
        if x < xm - 0.5:
            bm_box(bm, (x, (y0 + y1) / 2, zt - 0.6), (0.18, y1 - y0, 1.2))    # alma viga principal
            bm_box(bm, (x, (y0 + y1) / 2, zt - 1.17), (0.45, y1 - y0, 0.06))  # ala inferior
    y = y0 + 1.5
    while y < y1 - 0.5:
        bm_box(bm, ((X_SW + xm) / 2, y, zt - 0.18), (xm - X_SW, 0.14, 0.36))  # correas
        y += 3.0
mesh_from_bm("SF_Porticos_y_Correas_Cubierta", bm, CS, WS)

# ------------------------------------------------------------------ PUENTES GRUA DOBLE VIGA
def crane_mesh(name, L, drop):
    """Grua en coordenadas locales: carriles en y=0 e y=L (cota 0 = cabeza de carril)."""
    bm = bmesh.new()
    for y in (0.0, L):                                                  # testeros
        tag(bm_box(bm, (0, y, 0.5), (5.2, 0.9, 1.0)), 0)
        for sx in (-1, 1):
            tag(bm_cyl(bm, (sx * 2.75, y, 0.5), 0.22, 0.3, 'X', 10), 1)        # topes
            tag(bm_cyl(bm, (sx * 1.8, y, 0.1), 0.35, 0.3, 'Y', 12), 1)          # ruedas
    for sx in (-1, 1):                                                  # doble viga cajon
        tag(bm_box(bm, (sx * 1.15, L / 2, 1.9), (0.85, L + 0.6, 1.8)), 0)
        tag(bm_box(bm, (sx * 1.15, L / 2, 2.83), (0.95, L + 0.6, 0.06)), 0)     # ala nervada
        tag(bm_box(bm, (sx * 1.15, L / 2, 2.9), (0.12, L, 0.1)), 1)              # carril carro
        for k in range(1, int(L // 2.5)):                               # rigidizadores
            tag(bm_box(bm, (sx * (1.15 + 0.44), k * 2.5, 1.9), (0.04, 0.1, 1.7)), 0)
    t = L * 0.42                                                        # carro polipasto
    tag(bm_box(bm, (0, t, 3.15), (3.4, 3.3, 0.45)), 1)
    for sy in (-1, 1):
        tag(bm_box(bm, (0, t + sy * 1.6, 3.7), (3.4, 0.14, 1.25)), 0)           # chapas laterales amarillas
        tag(bm_cyl(bm, (0, t + sy * 0.72, 3.85), 0.55, 2.7, 'X', 20), 1)        # tambores negros
    tag(bm_box(bm, (2.15, t, 3.75), (0.9, 1.6, 1.0)), 0)                        # motor
    for sx in (-0.22, 0.22):                                            # cables
        for sy in (-0.22, 0.22):
            tag(bm_cyl(bm, (sx, t + sy, (3.0 - drop) / 2), 0.025, 3.0 + drop, 'Z', 6), 2)
    zb = -drop
    tag(bm_box(bm, (0, t, zb - 0.55), (0.75, 0.95, 1.2)), 0)                    # aparejo amarillo
    tag(bm_cyl(bm, (0, t, zb - 0.4), 0.42, 0.8, 'X', 16), 1)                    # poleas negras
    tag(bm_box(bm, (0, t, zb - 1.4), (0.22, 0.22, 0.6)), 1)                     # vastago
    pts = [(0.38 * math.cos(a), 0.38 * math.sin(a)) for a in
           [math.radians(d) for d in range(90, -200, -36)]]
    pts = [(0, t + p[0], zb - 2.1 + p[1]) for p in pts]
    for a, b in zip(pts[:-1], pts[1:]):
        tag(bm_beam(bm, a, b, 0.17), 1)                                          # gancho
    ob = mesh_from_bm(name, bm, CG, [YL, BK, CB])
    ob.location = (0, 0, -1000); ob.hide_render = True; ob.hide_viewport = True
    return ob


n = 0
for i, (ya, yb, zr, xm) in enumerate(SPANS):
    y0, y1 = ya + CH + 0.43, yb - CH - 0.43
    src = crane_mesh(f"SF_Grua_SRC_{i}", y1 - y0, drop=random.uniform(4.0, 8.0))
    xs = random.sample([x for x in XS[1:-1] if x < xm - 15], 2)
    for x in xs:
        instance(src, f"SF_Puente_Grua_{n:02d}", (x + BAY / 2, y0, zr), CG)
        n += 1
print("gruas:", n)

# ------------------------------------------------------------------ LUMINARIAS COLGANTES
bm = bmesh.new()
tag(bmesh.ops.create_cone(bm, cap_ends=True, segments=4, radius1=0.9, radius2=0.35, depth=0.45)['verts'], 0)
bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(45), 3, 'Z'))
tag(bm_box(bm, (0, 0, -0.26), (1.1, 0.25, 0.08)), 1)
tag(bm_cyl(bm, (0, 0, 1.0), 0.02, 1.6, 'Z', 6), 0)
lsrc = mesh_from_bm("SF_Luminaria_SRC", bm, CL, [M("SF_Luminaria_Cobre"), M("SF_Luminaria_Emisor")])
lsrc.location = (0, 0, -1000); lsrc.hide_render = True; lsrc.hide_viewport = True
n = 0
for (y0, y1, h, xm) in SECTIONS:
    ny = max(2, int((y1 - y0) // 7.5))
    for j in range(ny):
        y = y0 + (j + 0.5) * (y1 - y0) / ny
        for x in XS:
            if x + BAY / 2 < xm - 1:
                instance(lsrc, f"SF_Luminaria_{n:03d}", (x + BAY / 2, y, h - ROOF_T - 2.8), CL)
                n += 1
print("luminarias:", n)

# luces de area interiores (iluminacion general de nave)
for i, (y0, y1, h, xm) in enumerate(SECTIONS):
    ld = bpy.data.lights.new(f"SF_Luz_Nave_{i}", 'AREA')
    ld.shape = 'RECTANGLE'; ld.size = xm - X_SW - 4; ld.size_y = y1 - y0 - 2
    ld.energy = 18.0 * (xm - X_SW) * (y1 - y0)
    ld.color = (1.0, 0.96, 0.9)
    lo = bpy.data.objects.new(f"SF_Luz_Nave_{i}", ld)
    lo.location = ((X_SW + xm) / 2, (y0 + y1) / 2, h - ROOF_T - 3.2)
    CL.objects.link(lo)
print("Interior OK")
