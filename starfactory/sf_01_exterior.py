# -*- coding: utf-8 -*-
"""PARTE 1: materiales + envolvente exterior (fachadas, portones, cubiertas) de la Starfactory."""
import os
exec(open(os.path.join(SF_DIR, "sf_common.py"), encoding="utf-8").read())

random.seed(7)
get_coll(ROOT, None)
C = clear_coll("SF_Exterior")
CR = clear_coll("SF_Cubiertas")

# ------------------------------------------------------------------ MATERIALES
m = mat_basic("SF_Panel_Blanco", "#E4E7EA", 0.45, 0.25); add_ribs(m, "XY", 0.5, 0.2)
mat_basic("SF_Panel_Negro", "#15181C", 0.32, 0.55)
mat_basic("SF_Zocalo_Blanco", "#EEF0F2", 0.6, 0.0)
mat_curtain_glass("SF_Vidrio_Fabrica", "#2A3440", 3.0, 3.0, 0.12, refl=0.15)
mat_curtain_glass("SF_Vidrio_Oficinas", "#1B222A", 1.6, 1.6, 0.07, refl=0.5,
                  slab_period=FLOOR_H, slab_w=0.75, transp_col="#9FB0BD")
mat_basic("SF_Cubierta_Blanca", "#F2F4F6", 0.85, 0.0)
m = mat_basic("SF_Cubierta_Gris", "#B8C0C8", 0.38, 0.75); add_ribs(m, "X", 0.45, 0.35)
mat_banded("SF_Lamas_Ventilacion", "#E4E7EA", "#2A2E33", 0.45, 0.22, "Z", 0.5, 0.3)
mat_banded("SF_Porton_Industrial", "#A4B4C4", "#76879A", 0.32, 0.07, "Z", 0.45, 0.4)
mat_basic("SF_HVAC", "#D5D9DD", 0.5, 0.3)
mat_basic("SF_Rejilla_Oscura", "#33383E", 0.6, 0.4)
mat_basic("SF_Hormigon_Pulido", "#C8CCD0", 0.28, 0.0)

W, K, PL = M("SF_Panel_Blanco"), M("SF_Panel_Negro"), M("SF_Zocalo_Blanco")
GF, LV, DR = M("SF_Vidrio_Fabrica"), M("SF_Lamas_Ventilacion"), M("SF_Porton_Industrial")
T = 0.4  # espesor muro

# ------------------------------------------------------------------ SOLERA
box("SF_Solera_Hormigon", X_SW, X_NE, Y_SE, Y_NW, -0.3, 0.02, M("SF_Hormigon_Pulido"), C)

# ================================================================== NAVE FRONTAL ALTA (Highway 4)
# --- Fachada SE (Y = -72): zocalo blanco + banda de ventanas + panel negro + gran ventanal SW
SE = dict(O=(0, Y_SE, 0), U=(1, 0, 0), V=(0, 0, 1))
X_PORT0, X_PORT1 = -110.0, -94.0
box("SF_SE_Zocalo_A", X_SW, X_PORT0, Y_SE, Y_SE + T, 0, 3.2, PL, C)
box("SF_SE_Zocalo_B", X_PORT1, X_OFF0, Y_SE, Y_SE + T, 0, 3.2, PL, C)
plane_poly("SF_SE_Banda_Ventanas", [(X_SW, 3.2), (X_OFF0, 3.2), (X_OFF0, 6.0), (X_SW, 6.0)],
           (0, Y_SE + 0.15, 0), SE["U"], SE["V"], GF, C)
plane_poly("SF_SE_Panel_Negro",
           [(-72, 6), (52, 6), (X_OFF0, H_FRONT), (X_SW, H_FRONT), (X_SW, 22.5), (-85, 22.5)],
           SE["O"], SE["U"], SE["V"], K, C, depth=T, N=(0, 1, 0))
plane_poly("SF_SE_Ventanal_Diagonal_SW", [(X_SW, 6), (-72, 6), (-85, 22.5), (X_SW, 22.5)],
           (0, Y_SE + 0.2, 0), SE["U"], SE["V"], GF, C)
# ventanal triangular diagonal junto a las oficinas (transicion fabrica-oficinas)
plane_poly("SF_SE_Ventanal_Diagonal_Oficinas", [(52, 6), (X_OFF0, 6), (X_OFF0, H_FRONT)],
           (0, Y_SE + 0.2, 0), SE["U"], SE["V"], GF, C)
# portico de acceso blanco retranqueado (bajo el ventanal SW)
plane_poly("SF_SE_Portico_Puertas", [(X_PORT0, 0), (X_PORT1, 0), (X_PORT1, 3.2), (X_PORT0, 3.2)],
           (0, Y_SE + 2.0, 0), SE["U"], SE["V"], GF, C)
box("SF_SE_Portico_Techo", X_PORT0 - 1.5, X_PORT1 + 1.5, Y_SE - 1.2, Y_SE + 2.0, 3.2, 3.9, PL, C)
for i, (xa, xb) in enumerate(((X_PORT0 - 1.5, X_PORT0), (X_PORT1, X_PORT1 + 1.5))):
    plane_poly(f"SF_SE_Portico_Jamba_{i}", [(Y_SE - 1.2, 3.2), (Y_SE + 2.0, 3.2), (Y_SE + 2.0, 0), (Y_SE + 0.6, 0)],
               (xa, 0, 0), (0, 1, 0), (0, 0, 1), PL, C, depth=xb - xa, N=(1, 0, 0))

# Helper M0.4: movable door leaf under named Empty controller CTRL_Door_<id>_OpenZ
def _make_door_ctrl(door_id, y0, y1, h, mat, coll):
    yc = 0.5 * (y0 + y1)
    ctrl = bpy.data.objects.new(f"CTRL_Door_{door_id}_OpenZ", None)
    ctrl.empty_display_type = 'PLAIN_AXES'
    ctrl.empty_display_size = 2.0
    ctrl.location = (X_SW - 0.125, yc, 0.0)
    ctrl["door_id"] = door_id
    ctrl["width_y_m"] = float(y1 - y0)
    ctrl["height_z_m"] = float(h)
    ctrl["range_z_m"] = [0.0, float(h)]
    coll.objects.link(ctrl)
    leaf = box(f"SF_Porton_{door_id}", -0.125, 0.125, -0.5 * (y1 - y0), 0.5 * (y1 - y0), 0.0, h, mat, coll)
    leaf.parent = ctrl
    leaf.location = (0.0, 0.0, 0.0)
    return ctrl, leaf

# --- Fachada SW de la nave frontal (X = -125): ventanal trapezoidal + vano real NC_DOOR (11.50 x 20.50 m, Y[-38.50,-27.00])
SWf = dict(O=(X_SW, 0, 0), U=(0, 1, 0), V=(0, 0, 1))
box("SF_SW_Frontal_Zocalo_A", X_SW, X_SW + T, Y_SE, -38.50, 0, 6.0, PL, C)
box("SF_SW_Frontal_Zocalo_B", X_SW, X_SW + T, -27.00, Y_FM, 0, 6.0, PL, C)
plane_poly("SF_SW_Frontal_Panel_Negro_W",
           [(-38.50, 6.0), (-38.50, H_FRONT), (Y_SE, H_FRONT), (Y_SE, 22.5), (-62.0, 22.5)],
           SWf["O"], SWf["U"], SWf["V"], K, C, depth=T, N=(1, 0, 0))
box("SF_SW_Frontal_Panel_Negro_Dintel", X_SW, X_SW + T, -38.50, -27.00, 20.50, H_FRONT, K, C)
box("SF_SW_Frontal_Panel_Negro_E", X_SW, X_SW + T, -27.00, Y_FM, 6.0, H_FRONT, K, C)
plane_poly("SF_SW_Frontal_Ventanal", [(Y_SE, 6.0), (-38.50, 6.0), (-62.0, 22.5), (Y_SE, 22.5)],
           (X_SW + 0.2, 0, 0), SWf["U"], SWf["V"], GF, C)
_make_door_ctrl("NC_DOOR", -38.50, -27.00, 20.50, DR, C)

# --- muro escalon (clerestorio) entre cubierta alta y media: lamas
box("SF_Escalon_Frontal_Lamas", X_SW, X_OFF0, Y_FM - 0.2, Y_FM + 0.2, H_MID, H_FRONT, LV, C)
box("SF_Cubierta_Frontal", X_SW, X_OFF0, Y_SE, Y_FM, H_FRONT - 0.5, H_FRONT, M("SF_Cubierta_Blanca"), CR)

# ================================================================== NAVE CENTRAL MEDIA (vano real DOOR_03: 12 x 14 m, Y[-14,-2])
box("SF_SW_Central_Muro_A", X_SW, X_SW + T, Y_FM, -14.0, 0, H_MID, W, C)
box("SF_SW_Central_Muro_Dintel", X_SW, X_SW + T, -14.0, -2.0, 14.0, H_MID, W, C)
box("SF_SW_Central_Muro_B", X_SW, X_SW + T, -2.0, Y_MR, 0, H_MID, W, C)
_make_door_ctrl("DOOR_03", -14.0, -2.0, 14.0, DR, C)
box("SF_NE_Central_Muro", X_NE - T, X_NE, Y_OFF_NW, Y_MR, 0, H_MID, W, C)
box("SF_Escalon_Central_Lamas", X_SW, X_NE, Y_MR - 0.2, Y_MR + 0.2, H_REAR, H_MID, LV, C)
box("SF_Cubierta_Central", X_SW, X_NE, Y_FM, Y_MR, H_MID - 0.5, H_MID, M("SF_Cubierta_Blanca"), CR)

# ================================================================== NAVE TRASERA BAJA (vanos reales SH_DOOR Y[30,42], SS_DOOR Y[54,66], 12 x 12 m)
box("SF_SW_Trasera_Muro_A", X_SW, X_SW + T, Y_MR, 30.0, 0, H_REAR, W, C)
box("SF_SW_Trasera_Muro_Dintel_SH", X_SW, X_SW + T, 30.0, 42.0, 12.0, H_REAR, W, C)
box("SF_SW_Trasera_Muro_B", X_SW, X_SW + T, 42.0, 54.0, 0, H_REAR, W, C)
box("SF_SW_Trasera_Muro_Dintel_SS", X_SW, X_SW + T, 54.0, 66.0, 12.0, H_REAR, W, C)
box("SF_SW_Trasera_Muro_C", X_SW, X_SW + T, 66.0, Y_NW, 0, H_REAR, W, C)
_make_door_ctrl("SH_DOOR", 30.0, 42.0, 12.0, DR, C)
_make_door_ctrl("SS_DOOR", 54.0, 66.0, 12.0, DR, C)
box("SF_NE_Trasera_Muro", X_NE - T, X_NE, Y_MR, Y_NW, 0, H_REAR, W, C)
for i, (ya, yb) in enumerate(((27, 35), (41, 49), (56, 64))):
    box(f"SF_Porton_NE_{i + 1}", X_NE, X_NE + 0.25, ya, yb, 0, 10.0, DR, C)
box("SF_NW_Muro_Trasero", X_SW, X_NE, Y_NW - T, Y_NW, 0, H_REAR, W, C)
# cubierta metalica gris a dos aguas (2 vanos) extruida en X
prof = [(Y_MR, H_REAR - 0.4), (Y_NW, H_REAR - 0.4), (Y_NW, H_REAR), (58, H_REAR + 0.9),
        (46, H_REAR), (34, H_REAR + 0.9), (Y_MR, H_REAR)]
plane_poly("SF_Cubierta_Trasera_Gris", prof, (X_SW, 0, 0), (0, 1, 0), (0, 0, 1),
           M("SF_Cubierta_Gris"), CR, depth=X_NE - X_SW, N=(1, 0, 0))
# aireadores longitudinales de cumbrera
bm = bmesh.new()
for yr in (34, 58):
    x = X_SW + 8
    while x + 26 < X_NE - 4:
        bm_box(bm, (x + 13, yr, H_REAR + 1.4), (26, 2.6, 1.1))
        x += 34
mesh_from_bm("SF_Aireadores_Cumbrera", bm, CR, M("SF_Rejilla_Oscura"))

# ------------------------------------------------------------------ HVAC en cubiertas blancas
bm = bmesh.new()
bm_box(bm, (0, 0, 0.8), (3.2, 2.4, 1.6))
mesh_from_bm("SF_HVAC_Unidad_SRC", bm, CR, M("SF_HVAC"))
src = bpy.data.objects["SF_HVAC_Unidad_SRC"]
src.location = (0, 0, -500); src.hide_render = True; src.hide_viewport = True
n = 0
for (xa, xb, ys, z) in ((X_SW + 8, X_OFF0 - 6, (-64, -50, -36), H_FRONT),
                        (X_SW + 8, X_NE - 6, (-18, -4, 10), H_MID)):
    for j, y in enumerate(ys):
        x = xa + (j % 2) * 7
        while x < xb:
            if random.random() > 0.22:
                instance(src, f"SF_HVAC_{n:03d}", (x, y, z), CR, rot_z=random.choice((0, math.pi / 2)))
                n += 1
            x += 14
print("Exterior OK; HVAC:", n)
