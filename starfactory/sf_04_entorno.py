# -*- coding: utf-8 -*-
"""PARTE 4: entorno (terreno, Highway 4, cesped con palmeras, plaza de oficinas, mastil con bandera,
Cybertrucks, explanadas), cielo, sol, camaras y ajustes de render."""
import os
exec(open(os.path.join(SF_DIR, "sf_common.py"), encoding="utf-8").read())

random.seed(5)
CE = clear_coll("SF_Entorno")
CC = clear_coll("SF_Camaras")

mat_basic("SF_Terreno", "#7A6A50", 0.95, 0.0)
mat_basic("SF_Cesped", "#4F7A2E", 0.9, 0.0)
mat_basic("SF_Asfalto", "#2E3034", 0.85, 0.0)
mat_basic("SF_Linea_Amarilla", "#E0B020", 0.6, 0.0)
mat_basic("SF_Linea_Blanca", "#E8E8E8", 0.6, 0.0)
mat_basic("SF_Acera", "#B9BBBE", 0.8, 0.0)
mat_basic("SF_Explanada", "#A9ACAF", 0.75, 0.0)
mat_basic("SF_Pavimento_Plaza", "#8E9196", 0.7, 0.0)
mat_basic("SF_Tronco_Palmera", "#6B5844", 0.9, 0.0)
mat_basic("SF_Hoja_Palmera", "#4C6A2B", 0.7, 0.0)
mat_basic("SF_Macetero", "#2A2C2F", 0.6, 0.2)
mat_basic("SF_Mastil", "#121314", 0.4, 0.7)
mat_basic("SF_Acero_Inox", "#B7BCC0", 0.28, 1.0)
mat_basic("SF_Neumatico", "#111111", 0.8, 0.0)
mat_basic("SF_Agua_Bahia", "#3F5560", 0.08, 0.0)
mat_basic("SF_Baliza_Luz", "#FFFFFF", 0.5, 0.0, emit="#FFF2DD", estr=6.0)
# bandera EE.UU. procedural por UV
fm = new_mat("SF_Bandera_USA"); nt = fm.node_tree; b = bsdf(fm)
sep = _pos_xyz(nt, use_uv=True)
stripe = _math(nt, 'FLOORED_MODULO', _math(nt, 'FLOOR', _math(nt, 'MULTIPLY', sep.outputs['Y'], v1=13.0)), v1=2.0)
canton = _math(nt, 'MULTIPLY', _math(nt, 'LESS_THAN', sep.outputs['X'], v1=0.4),
               _math(nt, 'GREATER_THAN', sep.outputs['Y'], v1=0.4615))
m1 = nt.nodes.new('ShaderNodeMix'); m1.data_type = 'RGBA'
nt.links.new(stripe, m1.inputs['Factor'])
m1.inputs['A'].default_value = hex2lin("#B22234"); m1.inputs['B'].default_value = hex2lin("#F4F4F4")
m2 = nt.nodes.new('ShaderNodeMix'); m2.data_type = 'RGBA'
nt.links.new(canton, m2.inputs['Factor']); nt.links.new(m1.outputs['Result'], m2.inputs['A'])
m2.inputs['B'].default_value = hex2lin("#3C3B6E")
nt.links.new(m2.outputs['Result'], b.inputs['Base Color'])
b.inputs['Roughness'].default_value = 0.8

# ------------------------------------------------------------------ SUELOS
box("SF_Terreno", -900, 900, -900, 900, -0.6, -0.35, M("SF_Terreno"), CE)
box("SF_Bahia_Agua", -900, 900, -900, -260, -0.45, -0.3, M("SF_Agua_Bahia"), CE)
box("SF_Cesped_Highway", -200, 260, -88, Y_SE - 2.5, -0.35, -0.05, M("SF_Cesped"), CE)
box("SF_Acera_Fachada", X_SW - 10, X_OFF1 + 5, Y_SE - 2.5, Y_SE, -0.35, 0.0, M("SF_Acera"), CE)
box("SF_Highway_4", -900, 900, -101, -88, -0.35, -0.02, M("SF_Asfalto"), CE)
box("SF_Arcen_SE", -900, 900, -112, -101, -0.36, -0.05, M("SF_Cesped"), CE)
for i, yy in enumerate((-94.4, -94.8)):
    box(f"SF_Linea_Central_{i}", -900, 900, yy - 0.08, yy + 0.08, -0.02, 0.0, M("SF_Linea_Amarilla"), CE)
for i, yy in enumerate((-88.4, -100.6)):
    box(f"SF_Linea_Borde_{i}", -900, 900, yy - 0.08, yy + 0.08, -0.02, 0.0, M("SF_Linea_Blanca"), CE)
box("SF_Explanada_SW", -230, X_SW, Y_SE, 140, -0.35, -0.02, M("SF_Explanada"), CE)
box("SF_Explanada_NW", X_SW, 230, Y_NW, 140, -0.35, -0.02, M("SF_Explanada"), CE)
box("SF_Explanada_NE", X_NE, 230, Y_OFF_NW, Y_NW, -0.35, -0.02, M("SF_Explanada"), CE)
box("SF_Plaza_Oficinas", X_OFF1, 205, Y_OFF_SE - 3, Y_OFF_NW, -0.35, 0.0, M("SF_Pavimento_Plaza"), CE)
box("SF_Plaza_Frontal_Oficinas", X_OFF0 - 4, X_OFF1, -87.5, Y_OFF_SE, -0.35, 0.01, M("SF_Pavimento_Plaza"), CE)
box("SF_Cesped_Plaza", 205, 240, Y_OFF_SE - 3, Y_OFF_NW, -0.35, 0.05, M("SF_Cesped"), CE)

# ------------------------------------------------------------------ PALMERA (malla base instanciada)
bm = bmesh.new()
segs, Ht = 10, 8.5
tv = bm_cyl(bm, (0, 0, Ht / 2), 0.34, Ht, 'Z', segs, r2=0.24)
for f in {f for v in tv for f in v.link_faces}:
    f.material_index = 0
NF = 15
for i in range(NF):
    a = 2 * math.pi * i / NF + random.uniform(-0.15, 0.15)
    droop = random.uniform(2.2, 3.4); rise = random.uniform(0.8, 1.6); Lf = random.uniform(3.8, 4.6)
    ca, sa = math.cos(a), math.sin(a)
    side = Vector((-sa, ca, 0))
    prev = None
    K = 8
    for k in range(K + 1):
        s = k / K
        c = Vector((ca * s * Lf, sa * s * Lf, Ht + rise * s - droop * s * s))
        w = 0.75 * math.sin(math.pi * (0.08 + 0.84 * s)) + 0.05
        vl = bm.verts.new(c + side * w + Vector((0, 0, -0.18 * w)))
        vc = bm.verts.new(c + Vector((0, 0, 0.05)))
        vr = bm.verts.new(c - side * w + Vector((0, 0, -0.18 * w)))
        if prev:
            for (p0, p1, q0, q1) in ((prev[0], prev[1], vl, vc), (prev[1], prev[2], vc, vr)):
                f = bm.faces.new((p0, p1, q1, q0)); f.material_index = 1
        prev = (vl, vc, vr)
palm = mesh_from_bm("SF_Palmera_SRC", bm, CE, [M("SF_Tronco_Palmera"), M("SF_Hoja_Palmera")])
palm.location = (0, 0, -1000); palm.hide_render = True; palm.hide_viewport = True

n = 0
x = X_SW - 4
while x < X_OFF1 + 30:                                   # hilera junto a la Highway 4
    if abs(x - 150.0) > 9:                               # deja libre el acceso bajo el logo
        instance(palm, f"SF_Palmera_Hwy_{n:02d}", (x, -80.5, 0), CE, random.uniform(0, 6.28), random.uniform(0.9, 1.1))
        n += 1
    x += 11
bm = bmesh.new()
for xp in (172.0, 184.0):                                # plaza NE: 2 hileras con maceteros
    for yp in [-68 + 7.0 * k for k in range(6)]:
        instance(palm, f"SF_Palmera_Plaza_{n:02d}", (xp, yp, 0.3), CE, random.uniform(0, 6.28), random.uniform(0.95, 1.1))
        bm_cyl(bm, (xp, yp, 0.3), 1.0, 0.7, 'Z', 20)
        n += 1
mesh_from_bm("SF_Maceteros_Plaza", bm, CE, M("SF_Macetero"))
bm = bmesh.new()
for xp in (178.0, 190.0):
    for yp in [-70 + 7.0 * k for k in range(7)]:
        bm_cyl(bm, (xp, yp, 0.45), 0.12, 0.9, 'Z', 8)
mesh_from_bm("SF_Balizas_Plaza", bm, CE, M("SF_Baliza_Luz"))

# ------------------------------------------------------------------ MASTIL + BANDERA
FX, FY = 152.0, -16.0                 # mastil junto al chaflan de oficinas / muro blanco NE
bm = bmesh.new()
bm_cyl(bm, (FX, FY, 11.0), 0.22, 22.0, 'Z', 12, r2=0.12)
bm_cyl(bm, (FX, FY, 22.1), 0.25, 0.25, 'Z', 12)
mesh_from_bm("SF_Mastil_Bandera", bm, CE, M("SF_Mastil"))
fl = plane_poly("SF_Bandera_USA", [(0, 0), (1, 0), (1, 1), (0, 1)], (FX + 0.1, FY, 18.2),
                (0.05, 1.0, 0), (0, 0, 1), M("SF_Bandera_USA"), CE)
for v in fl.data.vertices:            # escala real 6.5 x 3.6 m
    u = v.co.y - FY
    zz = v.co.z - 18.2
    v.co.y = FY + u * 6.5
    v.co.z = 18.2 + zz * 3.6

# ------------------------------------------------------------------ CYBERTRUCKS (low poly)
def cybertruck(name, loc, rz):
    prof = [(0, 0.45), (5.68, 0.45), (5.68, 1.15), (2.55, 1.92), (0.2, 1.12), (0, 1.0)]
    ob = plane_poly(name, prof, (0, -1.0, 0), (1, 0, 0), (0, 0, 1), M("SF_Acero_Inox"), CE, depth=2.0, N=(0, 1, 0))
    bmw = bmesh.new()
    for xw in (1.0, 4.65):
        for yw in (-0.9, 0.9):
            bm_cyl(bmw, (xw, yw, 0.43), 0.43, 0.32, 'Y', 16)
    w = mesh_from_bm(name + "_Ruedas", bmw, CE, M("SF_Neumatico"))
    for o in (ob, w):
        o.location = loc; o.rotation_euler = (0, 0, rz)
    return ob


for i, yy in enumerate((2.0, 6.5, 11.0, 15.5)):
    cybertruck(f"SF_Cybertruck_{i}", (X_NE + 9.5, yy, 0), math.pi)
cybertruck("SF_Cybertruck_4", (X_OFF1 + 26, -20.0, 0), math.pi / 2)

# ------------------------------------------------------------------ CIELO + SOL
sc = bpy.context.scene
wd = sc.world or bpy.data.worlds.new("World"); sc.world = wd
wd.use_nodes = True
wnt = wd.node_tree
for nd in list(wnt.nodes):
    wnt.nodes.remove(nd)
wo = wnt.nodes.new('ShaderNodeOutputWorld')
bg = wnt.nodes.new('ShaderNodeBackground')
sky = wnt.nodes.new('ShaderNodeTexSky')
try:
    sky.sky_type = 'NISHITA'
except Exception:
    pass
try:
    sky.sun_elevation = math.radians(38); sky.sun_rotation = math.radians(140)
except Exception:
    pass
bg.inputs['Strength'].default_value = 0.35
wnt.links.new(sky.outputs[0], bg.inputs[0]); wnt.links.new(bg.outputs[0], wo.inputs[0])

sun_d = bpy.data.lights.new("SF_Sol", 'SUN'); sun_d.energy = 4.0; sun_d.angle = math.radians(0.6)
sun = bpy.data.objects.new("SF_Sol", sun_d); CE.objects.link(sun)
sun.rotation_euler = (math.radians(52), 0, math.radians(140 - 90 + 180))
for nm in ("Light",):
    o = bpy.data.objects.get(nm)
    if o:
        bpy.data.objects.remove(o, do_unlink=True)


# ------------------------------------------------------------------ CAMARAS
def camera(name, loc, target, lens):
    cd = bpy.data.cameras.new(name); cd.lens = lens; cd.clip_end = 5000
    co = bpy.data.objects.new(name, cd); CC.objects.link(co)
    co.location = loc
    co.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    return co


cam_a = camera("SF_Cam_Aerea_Highway", (300, -330, 190), (10, -5, 0), 32)
camera("SF_Cam_Aerea_Referencia_NE", (330, -230, 170), (20, 5, 0), 32)
camera("SF_Cam_Oficinas_Plaza", (235, -130, 18), (140, -52, 12), 30)
camera("SF_Cam_Esquina_SW", (-200, -140, 22), (-110, -60, 11), 28)
camera("SF_Cam_Interior_Gruas", (-60, -62, 14), (-20, -40, 15), 20)
camera("SF_Cam_Cenital", (8, -1, 520), (8, 0, 0), 35)
for nm in ("Camera", "SF_Cam_Inspeccion"):
    o = bpy.data.objects.get(nm)
    if o:
        bpy.data.objects.remove(o, do_unlink=True)
sc.camera = cam_a

# ------------------------------------------------------------------ RENDER
r = sc.render
r.resolution_x, r.resolution_y = 1920, 1080
try:
    sc.eevee.use_raytracing = True
except Exception:
    pass
try:
    sc.eevee.use_shadows = True
except Exception:
    pass
sc.view_settings.view_transform = 'AgX' if 'AgX' in [i.identifier for i in
    bpy.types.ColorManagedViewSettings.bl_rna.properties['view_transform'].enum_items] else sc.view_settings.view_transform
print("Entorno OK")
sc.view_settings.exposure = -0.6
sun_d.energy = 3.5
try:
    sc.eevee.taa_render_samples = 48
except Exception:
    pass
