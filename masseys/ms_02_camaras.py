# -*- coding: utf-8 -*-
"""Massey's Test Site - CAMARAS (coleccion MS_Camaras).
Camaras definidas en coordenadas locales del Static Fire y trasladadas con MSF_OFFSET (ms_common.py),
mas camaras maestras para Tank Farm, Cryo Stands, Supercrusher #2, Expansion Este y Parcela Triangular.
"""
import os

if "MS_DIR" not in globals():
    MS_DIR = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(MS_DIR, "ms_common.py"), encoding="utf-8").read())

CC = get_coll("MS_Camaras")
for o in list(CC.objects):
    bpy.data.objects.remove(o, do_unlink=True)
for c in list(bpy.data.cameras):
    if c.users == 0:
        bpy.data.cameras.remove(c)


def camera(name, loc, target, lens, local=True):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.clip_end = 6000
    cd.clip_start = 0.2
    co = bpy.data.objects.new(name, cd)
    CC.objects.link(co)
    off = MSF_OFFSET if local else Vector((0, 0, 0))
    loc = Vector(loc) + off
    target = Vector(target) + off
    co.location = loc
    co.rotation_euler = (target - loc).to_track_quat('-Z', 'Y').to_euler()
    return co


cam_a = camera("MS_Cam_StaticFire_Aerea", (96.0, -118.0, 96.0), (5.0, -12.0, 20.0), 26)
cam_t = camera("MS_Cam_StaticFire_Trinchera", (-42.0, -130.0, 34.0), (2.0, -14.0, 24.0), 24)
cam_s = camera("MS_Cam_StaticFire_Stand", (-26.0, -24.0, 13.0), (1.5, 0.0, 6.0), 28)
cam_tw = camera("MS_Cam_StaticFire_Torre", (-4.5, -130.0, 12.0), (0.5, -8.0, 29.5), 34)

# Camaras en coordenadas MAESTRAS
camera("MS_Cam_TankFarm_Aerea", (200.0, -150.0, 120.0), (62.0, 8.0, 2.0), 30, local=False)
camera("MS_Cam_Masseys_General", (430.0, 150.0, 260.0), (5.0, -15.0, 0.0), 30, local=False)
camera("MS_Cam_CryoStands", (18.0, -78.0, 46.0), (-24.0, -14.0, 4.0), 30, local=False)

# Encuadre EP 155: CC#1 (Ship 43.1), losa GSE, Supercrusher #2 (SC_POS), patas nivel 2 y grua Tadano
sc_focus = (CC_POS + SC_GSE_PAD_POS + SC_POS + SC_LVL2_JIG_POS) * 0.25 + Vector((0.0, 0.0, 7.0))
camera("MS_Cam_SuperCrusher", (26.0, 24.0, 46.0), sc_focus, 24, local=False)

# Expansion Este (EAST_EXP_POLY + EAST_TRENCH_BOX + maquinaria)
ex0, ex1, ey0, ey1 = EAST_TRENCH_BOX
exp_tgt = Vector(((ex0 + ex1) * 0.5 + 33.0, (ey0 + ey1) * 0.5 + 22.0, 1.0))
camera("MS_Cam_Expansion_Este", (120.0, -148.0, 76.0), exp_tgt, 25, local=False)

# Parcela Triangular SE (TRIANGLE_POLY + bulldozers/compactadores + calzos + cortina)
tri_center = sum((Vector((px, py, 0.0)) for (px, py) in TRIANGLE_POLY), Vector((0.0, 0.0, 0.0))) / len(TRIANGLE_POLY)
camera("MS_Cam_Parcela_Triangular", (112.0, -190.0, 60.0), tri_center + Vector((-4.0, 0.0, 0.0)), 25, local=False)

for nm in ("Camera",):
    o = bpy.data.objects.get(nm)
    if o:
        bpy.data.objects.remove(o, do_unlink=True)
bpy.context.scene.camera = cam_a
print("MS_Camaras OK (%d camaras)" % len(CC.objects))
