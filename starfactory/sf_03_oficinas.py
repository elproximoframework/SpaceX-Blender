# -*- coding: utf-8 -*-
"""PARTE 3: edificio de oficinas 'SpaceX Starbase Office' (5 plantas, muro cortina, voladizo,
logotipo X iluminado, marquesina de acceso). El bloque SOBRESALE de la fabrica: 21 m mas alla del
muro NE y 3 m por delante de la fachada de la Highway 4, con chaflan en la esquina norte."""
import os
exec(open(os.path.join(SF_DIR, "sf_common.py"), encoding="utf-8").read())

random.seed(3)
CO = clear_coll("SF_Edificio_Oficinas")

mat_basic("SF_Forjado_Oscuro", "#2B2E33", 0.6, 0.1)
mat_basic("SF_Techo_Oficina_Luz", "#FFF6E8", 0.6, 0.0, emit="#FFF3E0", estr=4.0)
mat_basic("SF_Marquesina_Gris", "#3A3D42", 0.35, 0.7)
mat_basic("SF_Logo_X", "#FFFFFF", 0.3, 0.0, emit="#E6F1FF", estr=14.0)
mat_basic("SF_Pilar_Oficina", "#1E2125", 0.4, 0.5)
GO, W, K = M("SF_Vidrio_Oficinas"), M("SF_Panel_Blanco"), M("SF_Panel_Negro")
SL, MG = M("SF_Forjado_Oscuro"), M("SF_Marquesina_Gris")

P = OFFICE_PLAN
REC = 4.0                                            # retranqueo planta baja (voladizo)
# planta baja retranqueada en fachadas SE y NE (el chaflan sigue la recta x + y = 120)
G = [(X_OFF0, Y_OFF_SE + REC), (X_OFF1 - REC, Y_OFF_SE + REC), (X_OFF1 - REC, 120.0 - (X_OFF1 - REC)),
     (146.0, Y_OFF_NW), (X_OFF0, Y_OFF_NW)]
HZ = dict(U=(1, 0, 0), V=(0, 1, 0), N=(0, 0, 1))
# aristas exteriores (planta tipo y planta baja)
EXT = [("SE", P[0], P[1]), ("NE", P[1], P[2]), ("Chaflan", P[2], P[3]), ("NW_Saliente", P[3], (X_NE, Y_OFF_NW))]
EXT_PB = [("SE", G[0], G[1]), ("NE", G[1], G[2]), ("Chaflan", G[2], G[3])]


def slab(name, poly, z0, z1, mat):
    return plane_poly(name, poly, (0, 0, z0), HZ["U"], HZ["V"], mat, CO, depth=z1 - z0, N=HZ["N"])


def shrink(poly, d):
    cx = sum(p[0] for p in poly) / len(poly); cy = sum(p[1] for p in poly) / len(poly)
    out = []
    for (x, y) in poly:
        v = Vector((x - cx, y - cy)); L = v.length
        out.append((cx + v.x * (L - d) / L, cy + v.y * (L - d) / L))
    return out


def edge_panel(name, p0, p1, z0, z1, mat, off=0.0, depth=0.0):
    p0, p1 = Vector((*p0, 0)), Vector((*p1, 0))
    d = (p1 - p0); L = d.length; d.normalize()
    nrm = Vector((d.y, -d.x, 0))                      # normal exterior (planta CCW)
    O = p0 + nrm * off
    return plane_poly(name, [(0, z0), (L, z0), (L, z1), (0, z1)], O, d, (0, 0, 1), mat, CO,
                      depth=depth, N=nrm if depth else None)


# ------------------------------------------------------------------ FORJADOS + TECHOS LUMINOSOS
slab("SF_Of_Forjado_PB", G, -0.2, 0.05, SL)
for k in range(1, 6):
    z = k * FLOOR_H
    if k < 5:
        slab(f"SF_Of_Forjado_{k}", shrink(P, 0.3), z - 0.55, z, SL)
    slab(f"SF_Of_Techo_Luz_{k}", shrink(P, 1.0), z - 0.6, z - 0.55, M("SF_Techo_Oficina_Luz"))
slab("SF_Of_Cubierta", P, H_OFFICE - 0.5, H_OFFICE, M("SF_Cubierta_Blanca"))
# sofito del voladizo
box("SF_Of_Sofito_SE", X_OFF0, X_OFF1, Y_OFF_SE, Y_OFF_SE + REC, FLOOR_H - 0.55, FLOOR_H, MG, CO)
box("SF_Of_Sofito_NE", X_OFF1 - REC, X_OFF1, Y_OFF_SE, -42.0, FLOOR_H - 0.55, FLOOR_H, MG, CO)

# pilares interiores (visibles tras el vidrio)
bm = bmesh.new()
for x in range(96, 160, 8):
    for y in range(-70, -27, 8):
        if x + y <= 116 and x < X_OFF1 - REC - 1:
            bm_cyl(bm, (x, y, H_OFFICE / 2), 0.3, H_OFFICE, 'Z', 12)
mesh_from_bm("SF_Of_Pilares", bm, CO, M("SF_Pilar_Oficina"))

# ------------------------------------------------------------------ MURO CORTINA
for nm, a, b in EXT:
    edge_panel(f"SF_Of_Vidrio_{nm}", a, b, FLOOR_H, H_OFFICE, GO)
for nm, a, b in EXT_PB:
    edge_panel(f"SF_Of_Vidrio_{nm}_PB", a, b, 0.0, FLOOR_H, GO)
edge_panel("SF_Of_Vidrio_NW_Saliente_PB", G[3], (X_NE, Y_OFF_NW), 0.0, FLOOR_H, GO)
# muros opacos hacia la fabrica
box("SF_Of_Muro_SW", X_OFF0, X_OFF0 + 0.4, Y_OFF_SE, Y_OFF_NW, 0, H_OFFICE, W, CO)
box("SF_Of_Muro_NW", X_OFF0, X_NE, Y_OFF_NW - 0.4, Y_OFF_NW, 0, H_OFFICE, W, CO)
# cornisa negra superior + esquineros
for nm, a, b in EXT:
    edge_panel(f"SF_Of_Cornisa_{nm}", a, b, H_OFFICE - 1.0, H_OFFICE + 0.25, K, depth=0.35)
bm = bmesh.new()
for (x, y) in P[1:4]:
    bm_box(bm, (x, y, (FLOOR_H + H_OFFICE) / 2), (0.45, 0.45, H_OFFICE - FLOOR_H))
bm_box(bm, (X_OFF0 + 0.2, Y_OFF_SE, H_OFFICE / 2), (0.45, 0.45, H_OFFICE))
mesh_from_bm("SF_Of_Esquineros", bm, CO, K)

# ------------------------------------------------------------------ LOGOTIPO "X" ILUMINADO (fachada SE, extremo NE)
s, U0, V0 = 0.62, 140.5, 15.6
mp = lambda u, v: (U0 + (u + 43.3) * s, V0 + (v - 14.4) * s)
LO = (0, Y_OFF_SE - 0.4, 0)
plane_poly("SF_Of_Logo_X_Trazo", [mp(-43.0, 21.6), mp(-40.7, 21.6), mp(-33.9, 14.4), mp(-36.2, 14.4)],
           LO, (1, 0, 0), (0, 0, 1), M("SF_Logo_X"), CO)
S, Cc, E = Vector((-43.3, 14.4)), Vector((-33.0, 20.4)), Vector((-12.0, 23.0))
left, right = [], []
N_ = 48
for i in range(N_ + 1):
    t = i / N_
    p = (1 - t) ** 2 * S + 2 * (1 - t) * t * Cc + t ** 2 * E
    d = (2 * (1 - t) * (Cc - S) + 2 * t * (E - Cc)).normalized()
    nrm = Vector((-d.y, d.x))
    w = (1.15 if t < 0.28 else 1.15 * (1 - (t - 0.28) / 0.72) ** 1.1) + 0.06
    q1, q2 = p + nrm * w, p - nrm * w
    left.append(mp(q1.x, q1.y)); right.append(mp(q2.x, q2.y))
plane_poly("SF_Of_Logo_X_Swoosh", left + list(reversed(right)), LO, (1, 0, 0), (0, 0, 1), M("SF_Logo_X"), CO)

# ------------------------------------------------------------------ MARQUESINA DE ACCESO (bajo el logo)
xc = 150.0
yg = Y_OFF_SE + REC
for nm, poly in (("Techo", [(xc - 5.6, 4.0), (xc + 5.6, 4.0), (xc + 5.6, 4.5), (xc - 5.6, 4.5)]),
                 ("Lateral_A", [(xc - 7.0, 0), (xc - 6.2, 0), (xc - 4.8, 4.0), (xc - 5.6, 4.0)]),
                 ("Lateral_B", [(xc + 6.2, 0), (xc + 7.0, 0), (xc + 5.6, 4.0), (xc + 4.8, 4.0)])):
    plane_poly(f"SF_Of_Marquesina_{nm}", poly, (0, yg, 0), (1, 0, 0), (0, 0, 1), MG, CO,
               depth=REC + 3.0, N=(0, -1, 0))
print("Oficinas OK")
