# -*- coding: utf-8 -*-
"""
launch_site_gse.py  —  Área de Lanzamiento de Starbase (Nov 2026) excepto Torres y OLMs.

Construye en la escena de `pad2_complex_assembly.blend` (Torre 2 en el origen, OLM-2 en +X 31.5 m)
todos los elementos inventariados en docs/ELEMENTOS_AREA_LANZAMIENTO_Y_TANK_FARMS.md:
granja criogénica (LOX/LN2/LCH4), bombas, subcoolers, vaporizadores, pipe rack, estaciones
drive-thru, parque de diluvio, ASU, edificios, balsas, Starhopper, viales y explanadas.

Posiciones: medidas sobre mosaicos satelitales 2026 (píxeles de tesela Web-Mercator) y
convertidas a ENU (m) relativas a la base de la Torre 2.  La raíz `LS_Root` gira el marco ENU
para alinearlo con el marco local del ensamblaje (Torre->OLM = +X).

Ejecutar desde Blender (MCP):
    exec(open(r'<ruta>/launch_site_gse.py', encoding='utf-8').read(), {'__name__': 'ls'})
"""
import bpy, bmesh, math
from mathutils import Vector, Matrix

COLL_NAME = "launch_site_gse"
R_EARTH = 6378137.0
THETA_DEG = 105.0          # rotación ENU -> marco del ensamblaje (rumbo Torre->OLM = THETA+90)
SITE_BEARING = 11.5        # rumbo del eje largo de los tanques (perpendicular a Highway 4)
TOWER_OLM = 31.5           # distancia Torre->OLM en el ensamblaje

# ---------------------------------------------------------------- georreferencia
def d2n(lat, lon, z):
    n = 2.0 ** z
    return ((lon + 180) / 360 * n,
            (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)

def _tile0(lat, lon, z):
    x, y = d2n(lat, lon, z)
    return (int(x), int(y), z)

IMG = {
    "S":    (120646, 222910, 19),                 # mosaico general z19 (site_z19_clean)
    "W20":  _tile0(25.9982, -97.1592, 20),        # Pad 2 z20
    "N20":  _tile0(25.9986, -97.1582, 20),        # Starhopper / norte Highway 4
    "E20":  _tile0(25.9974, -97.1558, 20),        # tanques este
    "A20":  _tile0(25.9978, -97.1538, 20),        # rotonda / ASU sur
    "ASU":  (241308, 445816, 20),                 # ASU z20
    "ESRI": _tile0(25.9980, -97.1585, 19),        # Esri oeste z19
}

def px2ll(img, px, py):
    tx, ty, z = IMG[img]
    n = 2.0 ** z
    X = tx + px / 256.0
    Y = ty + py / 256.0
    lon = X / n * 360.0 - 180.0
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * Y / n))))
    return lat, lon

OLM_LAT, OLM_LON = px2ll("W20", 955, 1405)     # centro OLM-2 (corregido parallax)

def ll2enu(lat, lon):
    e = math.radians(lon - OLM_LON) * R_EARTH * math.cos(math.radians(OLM_LAT))
    n = math.radians(lat - OLM_LAT) * R_EARTH
    return e, n

_b = math.radians(THETA_DEG + 90.0)              # rumbo Torre->OLM
TOWER_ENU = (-TOWER_OLM * math.sin(_b), -TOWER_OLM * math.cos(_b))

def P(img, px, py, z=0.0):
    """Píxel de imagen -> Vector ENU relativo a la base de la Torre 2."""
    e, n = ll2enu(*px2ll(img, px, py))
    return Vector((e - TOWER_ENU[0], n - TOWER_ENU[1], z))

ROT = math.radians(-SITE_BEARING)                # giro local de objetos alineados al sitio
U = Vector((math.cos(ROT), math.sin(ROT), 0))    # eje a lo largo de Highway 4 (rumbo 101.5)
V = Vector((-math.sin(ROT), math.cos(ROT), 0))   # eje de los tanques (rumbo 11.5)

# ---------------------------------------------------------------- utilidades escena
def get_coll(name, parent=None):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        (parent or bpy.context.scene.collection).children.link(c)
    return c

def clear_coll(c):
    for ch in list(c.children):
        clear_coll(ch)
        bpy.data.collections.remove(ch)
    for o in list(c.objects):
        bpy.data.objects.remove(o, do_unlink=True)

MATS = {}
def mat(name, col, metal=0.0, rough=0.6, emit=None):
    key = "LS_" + name
    m = bpy.data.materials.get(key) or bpy.data.materials.new(key)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*col, 1.0)
    b.inputs["Metallic"].default_value = min(metal, 0.5)
    b.inputs["Roughness"].default_value = max(rough, 0.35)
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1.0)
        b.inputs["Emission Strength"].default_value = 3.0
    m.diffuse_color = (*col, 1.0)
    MATS[name] = m
    return m

def build_materials():
    mat("tank_cream", (0.86, 0.82, 0.71), 0.0, 0.5)
    mat("tank_ln2", (0.90, 0.88, 0.80), 0.0, 0.5)
    mat("tank_white", (0.93, 0.93, 0.91), 0.0, 0.45)
    mat("tank_beige", (0.76, 0.67, 0.52), 0.0, 0.6)
    mat("steel_dark", (0.10, 0.11, 0.12), 0.5, 0.45)
    mat("galv", (0.52, 0.54, 0.55), 0.5, 0.42)
    mat("stainless", (0.74, 0.75, 0.77), 0.5, 0.35)
    mat("alu_fins", (0.80, 0.81, 0.82), 0.5, 0.4)
    mat("concrete", (0.66, 0.64, 0.60), 0.0, 0.9)
    mat("concrete_dark", (0.47, 0.46, 0.44), 0.0, 0.9)
    mat("apron", (0.70, 0.68, 0.64), 0.0, 0.92)
    mat("asphalt", (0.17, 0.17, 0.18), 0.0, 0.85)
    mat("road_line", (0.90, 0.88, 0.80), 0.0, 0.7)
    mat("dirt", (0.66, 0.57, 0.43), 0.0, 1.0)
    mat("marsh", (0.40, 0.40, 0.30), 0.0, 1.0)
    mat("water", (0.16, 0.33, 0.30), 0.0, 0.35)
    mat("roof_white", (0.90, 0.90, 0.88), 0.0, 0.6)
    mat("roof_gray", (0.33, 0.35, 0.38), 0.3, 0.5)
    mat("wall_gray", (0.55, 0.56, 0.57), 0.0, 0.7)
    mat("glass", (0.08, 0.10, 0.12), 0.3, 0.35)
    mat("red", (0.62, 0.08, 0.06), 0.0, 0.5)
    mat("yellow", (0.88, 0.66, 0.08), 0.0, 0.5)
    mat("blue", (0.10, 0.25, 0.55), 0.0, 0.5)
    mat("insul", (0.92, 0.92, 0.92), 0.0, 0.7)
    mat("starhopper", (0.58, 0.55, 0.50), 0.5, 0.45)
    mat("rubber", (0.05, 0.05, 0.05), 0.0, 0.8)
    mat("light", (1.0, 0.95, 0.85), 0.0, 0.4, emit=(1.0, 0.95, 0.85))

# ---------------------------------------------------------------- constructor de mallas
ZUP = Vector((0, 0, 1))

class MB:
    def __init__(self):
        self.bm = bmesh.new()
        self.mats = []

    def _mi(self, m):
        if m not in self.mats:
            self.mats.append(m)
        return self.mats.index(m)

    def _tag(self, verts, m, smooth=False):
        idx = self._mi(MATS[m])
        for f in {f for v in verts for f in v.link_faces}:
            f.material_index = idx
            if smooth and len(f.verts) == 4:
                f.smooth = True

    def box(self, c, s, m, rz=0.0, rx=0.0, ry=0.0):
        M = (Matrix.Translation(Vector(c)) @ Matrix.Rotation(rz, 4, 'Z') @ Matrix.Rotation(ry, 4, 'Y')
             @ Matrix.Rotation(rx, 4, 'X') @ Matrix.Diagonal((s[0], s[1], s[2], 1.0)))
        r = bmesh.ops.create_cube(self.bm, size=1.0, matrix=M)
        self._tag(r["verts"], m)

    def cyl(self, c, r, h, m, axis=(0, 0, 1), segs=16, r2=None, caps=True, smooth=True):
        ax = Vector(axis).normalized()
        M = Matrix.Translation(Vector(c)) @ ZUP.rotation_difference(ax).to_matrix().to_4x4()
        res = bmesh.ops.create_cone(self.bm, cap_ends=caps, cap_tris=False, segments=segs,
                                    radius1=r, radius2=(r if r2 is None else r2), depth=h, matrix=M)
        self._tag(res["verts"], m, smooth)

    def seg(self, a, b, r, m, segs=8):
        a, b = Vector(a), Vector(b)
        d = b - a
        if d.length < 1e-4:
            return
        self.cyl((a + b) / 2, r, d.length, m, axis=d, segs=segs)

    def pipe(self, pts, r, m, segs=8):
        for i in range(len(pts) - 1):
            self.seg(pts[i], pts[i + 1], r, m, segs)
        for p in pts[1:-1]:
            self.sphere(p, r, m, segs=segs, rings=4)

    def sphere(self, c, r, m, scale=(1, 1, 1), segs=16, rings=8):
        M = Matrix.Translation(Vector(c)) @ Matrix.Diagonal((scale[0], scale[1], scale[2], 1.0))
        res = bmesh.ops.create_uvsphere(self.bm, u_segments=segs, v_segments=rings, radius=r, matrix=M)
        self._tag(res["verts"], m, True)

    def htank(self, c, L, R, m, segs=24, head=0.55):
        """Tanque horizontal: eje local Y, cabezas elipsoidales."""
        c = Vector(c)
        self.cyl(c, R, L, m, axis=(0, 1, 0), segs=segs, caps=False)
        for sgn in (-1, 1):
            self.sphere(c + Vector((0, sgn * L / 2, 0)), R, m, scale=(1, head, 1), segs=segs, rings=10)

    def vtank(self, c, H, R, m, segs=20, head=0.5, skirt="galv"):
        """Tanque vertical sobre faldón; c = centro de la base."""
        c = Vector(c)
        sk = min(2.0, H * 0.15)
        self.cyl(c + Vector((0, 0, sk / 2)), R * 0.92, sk, skirt, segs=segs)
        body = H - sk - R * head * 2
        self.cyl(c + Vector((0, 0, sk + R * head + body / 2)), R, body, m, segs=segs, caps=False)
        self.sphere(c + Vector((0, 0, sk + R * head)), R, m, scale=(1, 1, head), segs=segs, rings=8)
        self.sphere(c + Vector((0, 0, sk + R * head + body)), R, m, scale=(1, 1, head), segs=segs, rings=8)

    def poly_slab(self, pts2d, z0, z1, m):
        """Prisma a partir de un polígono 2D (lista de Vector/tuplas)."""
        vb = [self.bm.verts.new((p[0], p[1], z0)) for p in pts2d]
        vt = [self.bm.verts.new((p[0], p[1], z1)) for p in pts2d]
        faces = [self.bm.faces.new(vt)]
        try:
            faces.append(self.bm.faces.new(list(reversed(vb))))
        except ValueError:
            pass
        n = len(pts2d)
        for i in range(n):
            j = (i + 1) % n
            faces.append(self.bm.faces.new((vb[i], vb[j], vt[j], vt[i])))
        idx = self._mi(MATS[m])
        for f in faces:
            f.material_index = idx

    def wall(self, a, b, h, t, m, z0=0.0):
        a, b = Vector(a), Vector(b)
        d = b - a
        ang = math.atan2(d.y, d.x)
        self.box(((a.x + b.x) / 2, (a.y + b.y) / 2, z0 + h / 2), (d.length, t, h), m, rz=ang)

    def mesh(self, name):
        me = bpy.data.meshes.new(name)
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(m)
        return me

ROOT = None
def obj(name, me, coll, loc=(0, 0, 0), rz=0.0, parent=None):
    o = bpy.data.objects.new(name, me)
    o.location = Vector(loc)
    o.rotation_euler = (0, 0, rz)
    o.parent = parent or ROOT
    coll.objects.link(o)
    return o

def site_obj(name, mb_or_me, coll, at, rz_extra=0.0):
    me = mb_or_me.mesh(name) if isinstance(mb_or_me, MB) else mb_or_me
    return obj(name, me, coll, at, ROT + rz_extra)

def to_site(p_enu, origin):
    """Convierte ENU (Vector) a coordenadas locales (u, v) de un objeto alineado al sitio."""
    d = p_enu - origin
    return Vector((d.dot(U), d.dot(V), p_enu.z))

# ================================================================ PROTOTIPOS
def proto_htank(name, L, R, m, rings=None, ring_mat="galv", saddle_h=1.3, walkway=True):
    mb = MB()
    zc = saddle_h + R
    mb.htank((0, 0, zc), L, R, m)
    n_sad = 3 if L > 30 else 2
    for i in range(n_sad):
        y = -L * 0.36 + i * (L * 0.72 / (n_sad - 1))
        mb.box((0, y, saddle_h * 0.5 + 0.25), (R * 1.7, 1.6, saddle_h + 0.5), "concrete")
        mb.box((0, y, saddle_h + 0.35), (R * 1.75, 0.5, 0.7), "steel_dark")
    if rings:
        for i in range(rings):
            y = -L / 2 + L * (i + 0.5) / rings
            mb.cyl((0, y, zc), R * 1.012, 0.35, ring_mat, axis=(0, 1, 0), segs=24, caps=False)
    if walkway:   # pasarela superior y cabezal de válvulas en el extremo norte
        mb.box((0, L * 0.05, zc + R + 0.08), (0.9, L * 0.8, 0.12), "galv")
        for s in (-1, 1):
            mb.box((s * 0.45, L * 0.05, zc + R + 0.6), (0.05, L * 0.8, 0.05), "yellow")
        yN = L / 2 + R * 0.55
        mb.box((0, yN + 1.2, zc + R * 0.4), (2.2, 1.6, 2.4), "stainless")
        mb.seg((0, yN + 1.2, zc + R * 0.4 + 1.2), (0, yN + 1.2, zc + R + 2.5), 0.22, "stainless")
        mb.pipe([(0.8, yN + 0.4, zc), (0.8, yN + 2.4, zc), (0.8, yN + 2.4, 6.0)], 0.28, "stainless")
        mb.box((0, yN + 2.0, 0.6), (3.0, 3.0, 1.2), "concrete")
    return mb.mesh(name)

def proto_vtank(name, H, R, m, vent=False, ladder=True):
    mb = MB()
    mb.box((0, 0, 0.2), (R * 2.6, R * 2.6, 0.4), "concrete")
    mb.vtank((0, 0, 0.4), H, R, m)
    if vent:
        mb.seg((R * 0.4, 0, H), (R * 0.4, 0, H + 4.0), 0.18, "stainless")
        mb.cyl((R * 0.4, 0, H + 4.1), 0.3, 0.3, "stainless", segs=8)
    if ladder:
        mb.box((R + 0.35, 0, H * 0.5 + 0.4), (0.5, 0.6, H * 0.95), "galv")
    mb.pipe([(0, -R * 0.6, 1.2), (0, -R - 1.5, 1.2), (0, -R - 1.5, 6.0)], 0.2, "stainless")
    return mb.mesh(name)

def proto_rack_bent(name, w=5.6, h=6.0, npipes=6, pipe_mat="stainless", pitch=8.0):
    """Pórtico de pipe-rack + tramo de tuberías de longitud `pitch` (eje local X)."""
    mb = MB()
    for s in (-1, 1):
        mb.box((0, s * w / 2, h / 2), (0.35, 0.35, h), "galv")
        mb.box((0, s * w / 2, 0.25), (0.9, 0.9, 0.5), "concrete")
    mb.box((0, 0, h), (0.35, w + 0.4, 0.4), "galv")
    mb.box((0, 0, h * 0.62), (0.3, w + 0.4, 0.3), "galv")
    for s in (-1, 1):
        mb.box((0, s * w / 2, h), (pitch, 0.25, 0.3), "steel_dark")
    for i in range(npipes):
        y = -w / 2 + 0.6 + i * (w - 1.2) / max(1, npipes - 1)
        r = 0.32 if i % 2 == 0 else 0.22
        mb.cyl((0, y, h + 0.2 + r), r, pitch, pipe_mat if i % 3 else "insul", axis=(1, 0, 0), segs=10)
    for i in range(npipes // 2):
        y = -w / 2 + 0.8 + i * (w - 1.6) / max(1, npipes // 2 - 1)
        mb.cyl((0, y, h * 0.62 + 0.4), 0.2, pitch, "galv", axis=(1, 0, 0), segs=8)
    return mb.mesh(name)

def proto_pump_bay(name, w=4.8, d=17.0, h=5.0):
    """Bahía de bombeo criogénico: eje local Y = profundidad del banco."""
    mb = MB()
    mb.box((0, 0, 0.15), (w, d, 0.3), "concrete")
    for x in (-w / 2 + 0.2, w / 2 - 0.2):
        for y in (-d / 2 + 0.3, 0, d / 2 - 0.3):
            mb.box((x, y, h / 2), (0.3, 0.3, h), "steel_dark")
    for y in (-d / 2 + 0.3, 0, d / 2 - 0.3):
        mb.box((0, y, h), (w, 0.3, 0.35), "steel_dark")
    for x in (-w / 2 + 0.2, w / 2 - 0.2):
        mb.box((x, 0, h), (0.3, d, 0.35), "steel_dark")
    mb.box((0, 0, h + 0.25), (w * 0.9, d * 0.95, 0.12), "roof_gray")
    # motor + bomba vertical + pot de vacío
    mb.cyl((0, -2.0, 1.4), 0.75, 2.6, "blue", axis=(0, 1, 0), segs=14)
    mb.cyl((0, 0.2, 1.6), 0.55, 3.0, "stainless", segs=14)
    mb.cyl((0, 0.2, 3.3), 0.75, 0.4, "stainless", segs=14)
    mb.box((1.4, -5.5, 1.2), (1.2, 2.0, 2.2), "wall_gray")    # armario eléctrico
    # tuberías de succión / impulsión
    mb.pipe([(0, 0.2, 0.9), (0, 4.0, 0.9), (0, 4.0, 3.6), (0, d / 2, 3.6)], 0.3, "insul")
    mb.pipe([(-0.9, 0.2, 2.4), (-0.9, -d / 2 + 1.0, 2.4), (-0.9, -d / 2 + 1.0, 4.2)], 0.24, "stainless")
    mb.box((0.6, 6.5, 2.0), (0.8, 0.8, 0.8), "red")            # actuador válvula
    return mb.mesh(name)

def proto_vaporizer(name, w=2.4, h=10.0, n=5):
    mb = MB()
    mb.box((0, 0, 0.3), (w + 0.6, w + 0.6, 0.6), "concrete")
    step = w / n
    for i in range(n):
        for j in range(n):
            x = -w / 2 + step * (i + 0.5)
            y = -w / 2 + step * (j + 0.5)
            mb.cyl((x, y, 0.6 + h / 2), step * 0.42, h, "alu_fins", segs=6)
    mb.box((0, 0, 0.6 + h + 0.2), (w + 0.2, w + 0.2, 0.35), "galv")
    mb.box((0, 0, 0.9), (w + 0.2, w + 0.2, 0.35), "galv")
    return mb.mesh(name)

def proto_frame_bay(name, w=9.0, d=8.0, levels=(4.5, 9.0)):
    mb = MB()
    for x in (-w / 2, w / 2):
        for y in (-d / 2, d / 2):
            mb.box((x, y, levels[-1] / 2), (0.4, 0.4, levels[-1]), "steel_dark")
    for z in levels:
        for x in (-w / 2, w / 2):
            mb.box((x, 0, z), (0.35, d, 0.45), "steel_dark")
        for y in (-d / 2, d / 2):
            mb.box((0, y, z), (w, 0.35, 0.45), "steel_dark")
        mb.box((0, 0, z + 0.25), (w * 0.95, d * 0.95, 0.06), "galv")
    return mb.mesh(name)

def proto_offload(name):
    mb = MB()
    mb.box((0, 0, 0.1), (5.0, 22.0, 0.2), "concrete_dark")
    mb.box((3.0, 0, 0.6), (0.5, 22.0, 1.2), "concrete")                 # muro bajo
    for y in (-11.5, 11.5):                                              # cuñas antiimpacto
        mb.poly_slab([(2.5, y - 0.0), (4.0, y - 2.5 * (1 if y < 0 else -1)), (2.5, y - 2.5 * (1 if y < 0 else -1))], 0, 1.4, "concrete")
    mb.box((3.6, 0, 1.6), (0.6, 0.6, 3.2), "galv")
    mb.pipe([(3.6, 0, 3.0), (4.6, 0, 3.0), (4.6, 0, 6.0)], 0.18, "stainless")
    mb.pipe([(3.3, 0.6, 1.4), (2.0, 1.2, 1.0), (1.2, 1.2, 0.5)], 0.08, "rubber")
    mb.box((3.6, -1.6, 1.0), (0.6, 0.8, 2.0), "yellow")
    return mb.mesh(name)

def proto_mast(name, h=22.0):
    mb = MB()
    mb.box((0, 0, 0.4), (1.4, 1.4, 0.8), "concrete")
    mb.cyl((0, 0, 0.8 + h / 2), 0.25, h, "galv", r2=0.14, segs=8)
    mb.box((0, 0, h + 0.8), (2.4, 0.3, 0.3), "galv")
    for x in (-0.9, -0.3, 0.3, 0.9):
        mb.box((x, 0.25, h + 0.6), (0.5, 0.2, 0.4), "light")
    return mb.mesh(name)

# ================================================================ CONSTRUCCIÓN
def build():
    global ROOT
    build_materials()
    sc = bpy.context.scene
    top = get_coll(COLL_NAME)
    clear_coll(top)
    C = {k: get_coll(f"ls_{k}", top) for k in
         ("ground", "tankfarm", "pumps_subcoolers", "vaporizers_rack", "deluge", "asu",
          "buildings", "water", "perimeter", "starhopper")}

    ROOT = bpy.data.objects.new("LS_Root", None)
    ROOT.empty_display_type = 'ARROWS'
    ROOT.empty_display_size = 10
    ROOT.rotation_euler = (0, 0, math.radians(THETA_DEG))
    top.objects.link(ROOT)
    ROOT["note"] = "Hijos en ENU (X=Este, Y=Norte) relativos a la base de Torre 2"

    # -------------------------------------------------- GROUND
    mb = MB()
    s = 1400
    mb.box((300, -50, -0.45), (s, s, 0.6), "marsh")
    site_obj("LS_Ground_Marsh", mb, C["ground"], Vector((0, 0, 0)), -ROT)

    apron = [P("S", *q) for q in [(110, 255), (700, 262), (1300, 400), (1900, 515), (2230, 590),
                                   (2230, 870), (1500, 815), (1150, 740), (900, 690), (700, 700),
                                   (470, 880), (330, 1040), (150, 1040), (60, 700), (40, 300)]]
    mb = MB(); mb.poly_slab([(p.x, p.y) for p in apron], -0.35, -0.03, "apron")
    obj("LS_Apron_Concrete", mb.mesh("LS_Apron_Concrete"), C["ground"])

    exp = [P("S", *q) for q in [(330, 1040), (470, 880), (700, 700), (900, 690), (1150, 740),
                                 (1500, 815), (2230, 870), (2250, 1100), (2050, 1350), (900, 1420),
                                 (380, 1300), (250, 1150)]]
    mb = MB(); mb.poly_slab([(p.x, p.y) for p in exp], -0.4, -0.08, "dirt")
    obj("LS_Expansion_Area_Sur", mb.mesh("LS_Expansion_Area_Sur"), C["ground"])

    # Highway 4 + rotonda + aparcamiento en arcén
    hw = [P("S", *q) for q in [(-200, 212), (0, 215), (400, 225), (650, 262), (1000, 330),
                                (1300, 405), (1900, 512), (2310, 600)]]
    mb = MB()
    for a, b in zip(hw[:-1], hw[1:]):
        d = b - a; n = Vector((-d.y, d.x, 0)).normalized()
        mb.poly_slab([(a + n * 6).xy, (b + n * 6).xy, (b - n * 6).xy, (a - n * 6).xy], -0.3, 0.02, "asphalt")
        mb.poly_slab([(a + n * 0.12).xy, (b + n * 0.12).xy, (b - n * 0.12).xy, (a - n * 0.12).xy], 0.02, 0.04, "road_line")
        mb.poly_slab([(a + n * 15).xy, (b + n * 15).xy, (b + n * 6).xy, (a + n * 6).xy], -0.3, -0.05, "dirt")
    rc = P("S", 2310, 640)
    mb.cyl((rc.x, rc.y, -0.13), 17, 0.3, "asphalt", segs=40, smooth=False)
    mb.cyl((rc.x, rc.y, 0.1), 7, 0.4, "marsh", segs=32, smooth=False)
    mb.cyl((rc.x, rc.y, 0.32), 7.2, 0.12, "concrete", segs=32, smooth=False)
    beach = P("A20", 1400, 900)
    mb.wall(rc, beach, 0.3, 11, "asphalt", z0=-0.28)
    obj("LS_Highway4_Rotonda", mb.mesh("LS_Highway4_Rotonda"), C["ground"])

    # -------------------------------------------------- GRANJA CRIOGÉNICA
    me_main_lox = proto_htank("LS_P_TankH_LOX_45m", 45.0, 3.1, "tank_cream")
    me_main_ln2 = proto_htank("LS_P_TankH_LN2_45m", 45.0, 3.1, "tank_ln2")
    t1 = P("S", 1170, 635)
    pv = P("S", 1170 + 25.1, 635 + 5.0) - t1
    for i in range(12):
        nm = f"LS_TF_LOX_H{i + 1:02d}" if i < 8 else f"LS_TF_LN2_H{i - 7:02d}"
        site_obj(nm, me_main_lox if i < 8 else me_main_ln2, C["tankfarm"], t1 + pv * i)

    me_beige = proto_htank("LS_P_TankH_Beige_48m", 48.0, 3.2, "tank_beige", rings=8)
    for i, q in enumerate([(1627, 723), (1652, 730)]):
        site_obj(f"LS_TF_Cryo_Beige_H{i + 1:02d}", me_beige, C["tankfarm"], P("S", *q))

    me_ch4 = proto_htank("LS_P_TankH_LCH4_50m", 50.0, 3.6, "tank_white")
    c4 = P("S", 1778, 754)
    for k in range(4):
        site_obj(f"LS_TF_LCH4_H{k + 1:02d}", me_ch4, C["tankfarm"], c4 + U * ((k - 1.5) * 8.0))

    me_wide = proto_htank("LS_P_TankH_Wide_33m", 33.0, 4.2, "tank_white", saddle_h=1.0)
    c2 = P("S", 1907, 738)
    for k in range(2):
        site_obj(f"LS_TF_Wide_H{k + 1:02d}", me_wide, C["tankfarm"], c2 + U * ((k - 0.5) * 9.5))
    site_obj("LS_TF_Aux_Small_H01", proto_htank("LS_P_TankH_Small_11m", 11.0, 2.0, "tank_white",
             walkway=False, saddle_h=0.9), C["tankfarm"], P("S", 1958, 758))

    me_ln2v = proto_vtank("LS_P_TankV_LN2_17m", 17.0, 1.7, "tank_white", vent=True)
    for i, q in enumerate([(1187, 500), (1247, 515)]):
        site_obj(f"LS_TF_LN2_V{i + 1:02d}_Subcooling", me_ln2v, C["tankfarm"], P("S", *q))

    # Zona de expansión central (antiguos 5+1 CH4): zapatas nuevas
    mb = MB()
    cz = P("S", 1530, 700)
    for i in range(5):
        for j in range(3):
            mb.box((-14 + i * 7, -14 + j * 14, 0.5), (3.0, 1.8, 1.0), "concrete")
    site_obj("LS_TF_Expansion_Zapatas", mb, C["tankfarm"], cz)

    # Muro sur de la granja + colector de recuperación de metano + cañón LOX residual
    mb = MB()
    wpts = [P("S", *q) for q in [(900, 672), (1150, 728), (1480, 795)]]
    for a, b in zip(wpts[:-1], wpts[1:]):
        mb.wall(a, b, 4.8, 0.6, "concrete")
    a, b = P("S", 950, 686), P("S", 1130, 726)
    n = (b - a).normalized(); off = Vector((-n.y, n.x, 0)) * 1.2
    mb.seg(a + off + Vector((0, 0, 1.6)), b + off + Vector((0, 0, 1.6)), 0.45, "galv", 12)
    for k in range(6):
        p = a.lerp(b, (k + 0.5) / 6) + off
        mb.seg(p + Vector((0, 0, 1.6)), p + Vector((0, 0, 8.0)), 0.25, "galv")
    cn = P("S", 1215, 748)
    mb.box(cn + Vector((0, 0, 0.5)), (2.5, 2.5, 1.0), "concrete")
    mb.seg(cn + Vector((0, 0, 1.0)), cn + Vector((0, -3.0, 7.0)), 0.5, "stainless", 12)
    mb.cyl(cn + Vector((0, -3.05, 7.1)), 0.55, 0.2, "red", axis=(0, -0.45, 0.9), segs=12)
    obj("LS_TF_Muro_Sur_Colector_CH4", mb.mesh("LS_TF_Muro_Sur_Colector_CH4"), C["tankfarm"])

    # -------------------------------------------------- BOMBAS Y SUBCOOLERS
    me_bay_lox = proto_pump_bay("LS_P_PumpBay_LOX", w=4.8, d=17.0)
    me_bay_ch4 = proto_pump_bay("LS_P_PumpBay_CH4", w=4.2, d=15.5)
    cl = P("S", 1022, 472); cc = P("S", 967, 590)
    for i in range(8):
        site_obj(f"LS_GSE_LOX_Pump_{i + 1:02d}", me_bay_lox, C["pumps_subcoolers"], cl + U * ((i - 3.5) * 4.9))
        site_obj(f"LS_GSE_CH4_Pump_{i + 1:02d}", me_bay_ch4, C["pumps_subcoolers"], cc + U * ((i - 3.5) * 4.3))
    for nm, c, L, w in (("LOX", cl, 40.0, 17.0), ("CH4", cc, 35.0, 15.5)):
        mb = MB()
        for s in (-1, 1):
            mb.cyl((0, s * (w / 2 + 0.8), 3.8), 0.55, L, "insul", axis=(1, 0, 0), segs=14)
            mb.box((0, s * (w / 2 + 0.8), 1.8), (L, 0.3, 0.3), "galv")
            for k in range(6):
                mb.box((-L / 2 + k * L / 5, s * (w / 2 + 0.8), 1.7), (0.3, 0.3, 3.4), "galv")
        site_obj(f"LS_GSE_{nm}_Manifolds", mb, C["pumps_subcoolers"], c)

    mb = MB()   # subcooler LOX
    mb.box((0, 0, 0.2), (22, 18, 0.4), "concrete")
    for k in range(3):
        mb.htank((-6 + k * 6, 0, 2.4), 12.0, 1.4, "insul", segs=16)
        for y in (-4, 4):
            mb.box((-6 + k * 6, y, 0.9), (2.2, 0.8, 1.0), "steel_dark")
    mb.box((8.5, 0, 3.0), (4.0, 14.0, 6.0), "wall_gray")
    mb.pipe([(-9, 7, 2.4), (-9, 8.5, 5.5), (9, 8.5, 5.5), (9, 6, 5.5)], 0.35, "stainless")
    mb.pipe([(-9, -7, 2.4), (-9, -8.5, 4.5), (6, -8.5, 4.5)], 0.3, "insul")
    for x in (-10.5, 10.5):
        for y in (-8.5, 8.5):
            mb.box((x, y, 3.0), (0.3, 0.3, 6.0), "galv")
    site_obj("LS_GSE_LOX_Subcooler", mb, C["pumps_subcoolers"], P("S", 1105, 525))
    me_col = proto_vtank("LS_P_TankV_Column_11m", 11.0, 1.1, "insul", vent=True)
    for i, q in enumerate([(1110, 482), (1126, 486)]):
        site_obj(f"LS_GSE_LOX_Subcooler_Column_{i + 1}", me_col, C["pumps_subcoolers"], P("S", *q))
    mb = MB()
    for k in range(4):
        mb.htank((k * 2.0 - 3.0, 0, 1.6), 7.0, 0.8, "insul", segs=12)
    mb.box((0, 0, 0.4), (9, 9, 0.8), "galv")
    site_obj("LS_GSE_LOX_Subcooler_Headers", mb, C["pumps_subcoolers"], P("S", 1112, 468))

    mb = MB()   # subcooler CH4 (4 tubos)
    mb.box((0, 0, 0.2), (16, 16, 0.4), "concrete")
    for k in range(4):
        mb.htank((-4.5 + k * 3.0, 0, 2.2), 11.0, 0.7, "stainless", segs=14)
        for y in (-3.5, 3.5):
            mb.box((-4.5 + k * 3.0, y, 0.95), (1.2, 0.5, 1.1), "steel_dark")
    for x in (-7, 7):
        mb.cyl((x, 0, 3.6), 0.45, 14, "insul", axis=(0, 1, 0), segs=12)
    mb.box((0, -7, 2.5), (14, 0.3, 0.3), "galv")
    site_obj("LS_GSE_CH4_Subcooler", mb, C["pumps_subcoolers"], P("S", 1111, 603))
    me_buf = proto_vtank("LS_P_TankV_Buffer_11m", 11.5, 1.55, "tank_cream")
    for i, q in enumerate([(1032, 685), (1052, 687)]):
        site_obj(f"LS_GSE_CH4_Buffer_V{i + 1}", me_buf, C["pumps_subcoolers"], P("S", *q))
    site_obj("LS_GSE_LOX_Aux_V01", proto_vtank("LS_P_TankV_Aux_10m", 10.0, 1.5, "tank_white"),
             C["pumps_subcoolers"], P("S", 1050, 439))

    # -------------------------------------------------- VAPORIZADORES / PIPE RACK / DRIVE-THRU
    me_vap = proto_vaporizer("LS_P_Vaporizer_Tall", 2.5, 10.5)
    base = P("S", 1270, 498)
    for k in range(8):
        site_obj(f"LS_VAP_CH4_Tower_{k + 1:02d}", me_vap, C["vaporizers_rack"], base + U * (k * 3.4) + V * 3.0)
    me_vap_s = proto_vaporizer("LS_P_Vaporizer_Bank", 2.0, 6.5, n=4)
    for b_i, q in enumerate([(1480, 562), (1560, 578)]):
        c = P("S", *q)
        for i in range(4):
            for j in range(2):
                site_obj(f"LS_VAP_LOX_LN2_B{b_i + 1}_{i}{j}", me_vap_s, C["vaporizers_rack"],
                         c + U * ((i - 1.5) * 2.8) + V * ((j - 0.5) * 2.8))

    me_bent = proto_rack_bent("LS_P_PipeRack_Bent", w=5.6, h=6.0, npipes=7, pitch=8.0)
    rack_pts = [P("S", *q) for q in [(1130, 495), (1520, 568), (1900, 640), (2010, 662)]]
    k = 0
    for a, b in zip(rack_pts[:-1], rack_pts[1:]):
        d = b - a; L = d.length; ang = math.atan2(d.y, d.x)
        for t in range(int(L // 8.0)):
            p = a + d.normalized() * (4.0 + t * 8.0)
            obj(f"LS_RACK_Main_{k:03d}", me_bent, C["vaporizers_rack"], p, ang); k += 1
    me_bent_w = proto_rack_bent("LS_P_PipeRack_Bent_Low", w=4.0, h=4.2, npipes=5, pitch=8.0)
    a, b = P("S", 1137, 500), P("S", 1150, 718)
    d = b - a; ang = math.atan2(d.y, d.x)
    for t in range(int(d.length // 8.0)):
        obj(f"LS_RACK_West_{t:02d}", me_bent_w, C["vaporizers_rack"], a + d.normalized() * (4 + t * 8), ang)
    # ramales rack -> cabezales de tanques
    mb = MB()
    for i in range(12):
        tn = t1 + pv * i + V * (22.5 + 3.6)
        mb.pipe([tn + Vector((0, 0, 3.0)), tn + V * 3.0 + Vector((0, 0, 3.0)),
                 tn + V * 3.0 + Vector((0, 0, 6.3))], 0.25, "stainless")
    obj("LS_RACK_Tank_Laterals", mb.mesh("LS_RACK_Tank_Laterals"), C["vaporizers_rack"])

    me_off = proto_offload("LS_P_Offload_Station")
    a, b = P("S", 1465, 482), P("S", 1735, 547)
    d = b - a; ang = math.atan2(d.y, d.x)
    for k in range(8):
        obj(f"LS_OFFLOAD_DriveThru_{k + 1:02d}", me_off, C["vaporizers_rack"], a.lerp(b, k / 7), ang + math.pi / 2)

    # -------------------------------------------------- PARQUE DE DILUVIO
    me_dl = proto_htank("LS_P_TankH_Deluge_40m", 40.0, 2.2, "tank_white", saddle_h=1.0)
    me_dm = proto_htank("LS_P_TankH_Deluge_27m", 27.0, 2.2, "tank_white", saddle_h=1.0)
    d0 = P("S", 525, 560); m0 = P("S", 615, 592)
    mb = MB()
    for k in range(5):
        c = d0 + U * (k * 5.4)
        site_obj(f"LS_DLG_Water_Long_{k + 1:02d}", me_dl, C["deluge"], c)
        s_end = c - V * 21.5
        mb.pipe([s_end + Vector((0, 0, 3.2)), s_end - V * 2.0 + Vector((0, 0, 3.2)) + U * 1.5,
                 s_end - V * 4.0 + U * 1.5 + Vector((0, 0, 1.0)), s_end - V * 5.5 + U * 1.5 + Vector((0, 0, -1.0))],
                0.65, "tank_white", segs=12)
    for k in range(6):
        c = m0 + U * (k * 5.0)
        site_obj(f"LS_DLG_Water_Med_{k + 1:02d}", me_dm, C["deluge"], c)
        n_end = c + V * 15.0
        mb.pipe([n_end + Vector((0, 0, 3.2)), n_end + V * 2.5 + Vector((0, 0, 3.2)),
                 n_end + V * 2.5 + Vector((0, 0, 6.0))], 0.35, "stainless")
    hdr_a = m0 + V * 17.5 + Vector((0, 0, 6.0)) - U * 2.0
    mb.seg(hdr_a, hdr_a + U * 29.0, 0.5, "stainless", 12)
    obj("LS_DLG_Discharge_Pipes", mb.mesh("LS_DLG_Discharge_Pipes"), C["deluge"])

    me_dv = proto_vtank("LS_P_TankV_Deluge_15m", 15.0, 1.4, "tank_white", vent=True)
    for i, q in enumerate([(612, 470), (635, 470), (695, 485), (718, 488)]):
        site_obj(f"LS_DLG_Press_V{i + 1:02d}", me_dv, C["deluge"], P("S", *q))
    me_dv2 = proto_vtank("LS_P_TankV_Deluge_12m", 12.0, 1.25, "tank_white")
    for i, q in enumerate([(440, 610), (457, 613)]):
        site_obj(f"LS_DLG_SW_V{i + 1:02d}", me_dv2, C["deluge"], P("S", *q))
    mb = MB()   # racks horizontales de gas (botellas)
    for j in (-1.6, 1.6):
        mb.box((0, j, 0.3), (22, 2.4, 0.6), "concrete")
        mb.box((0, j, 1.6), (22.4, 2.4, 2.4), "galv")
        for r in range(3):
            for c_ in range(2):
                mb.cyl((0, j - 0.6 + c_ * 1.2, 0.9 + r * 0.7), 0.3, 21.5, "tank_white", axis=(1, 0, 0), segs=10)
    site_obj("LS_DLG_Gas_Racks", mb, C["deluge"], P("S", 590, 455))

    me_fb = proto_frame_bay("LS_P_Deluge_FrameBay", 9.0, 8.0, (4.5, 9.0))
    for r_i, q in enumerate([(412, 488), (472, 488)]):
        c = P("S", *q)
        for k in range(5):
            site_obj(f"LS_DLG_GG_Rack{r_i + 1}_Bay{k + 1}", me_fb, C["deluge"], c + V * ((k - 2) * 8.0))
    mb = MB()   # generadores de gas + colectores + escalera
    for r_i, q in enumerate([(412, 488), (472, 488)]):
        c = to_site(P("S", *q), P("S", 442, 488))
        for k in range(3):
            g = c + Vector((0, (k - 1) * 10.0, 5.0))
            mb.cyl(g, 1.2, 3.0, "steel_dark", axis=(0, 1, 0), segs=16)
            mb.cyl(g + Vector((0, 2.2, 0)), 1.2, 1.4, "steel_dark", axis=(0, 1, 0), r2=0.5, segs=16)
            mb.cyl(g + Vector((0, -1.8, 0)), 1.25, 0.6, "galv", axis=(0, 1, 0), segs=16)
        mb.cyl(c + Vector((3.8, 0, 2.0)), 0.7, 40, "tank_white", axis=(0, 1, 0), segs=14)
        mb.cyl(c + Vector((-3.8, 0, 7.0)), 0.4, 40, "stainless", axis=(0, 1, 0), segs=12)
    st = to_site(P("S", 395, 572), P("S", 442, 488))
    mb.cyl(st + Vector((0, 0, 4.5)), 1.6, 9.0, "galv", segs=12)
    mb.cyl(st + Vector((0, 0, 4.5)), 0.2, 9.0, "steel_dark", segs=8)
    site_obj("LS_DLG_GasGenerators_Pipes", mb, C["deluge"], P("S", 442, 488))

    mb = MB()   # muro blindado del diluvio
    a, b = P("S", 400, 597), P("S", 692, 677)
    w0 = P("S", 388, 560)
    for p, q in ((w0, a), (a, b)):
        mb.wall(p, q, 5.6, 0.9, "concrete")
        mb.wall(p, q, 0.9, 1.1, "steel_dark", z0=5.6)
    obj("LS_DLG_Blast_Wall", mb.mesh("LS_DLG_Blast_Wall"), C["deluge"])

    # Zanja de diluvio hacia Pad 1
    mb = MB()
    a, b = P("S", 700, 703), P("S", 1480, 832)
    d = b - a; nrm = Vector((-d.y, d.x, 0)).normalized()
    mb.poly_slab([(a + nrm * 3).xy, (b + nrm * 3).xy, (b - nrm * 3).xy, (a - nrm * 3).xy], -0.02, 0.02, "concrete_dark")
    for s in (-3.1, 3.1):
        mb.wall(a + nrm * s, b + nrm * s, 0.9, 0.25, "galv", z0=-0.4)
    for s in (-1.2, 1.2):
        mb.seg(a + nrm * s + Vector((0, 0, 0.6)), b + nrm * s + Vector((0, 0, 0.6)), 0.6, "tank_white", 12)
    obj("LS_DLG_Zanja_Pad1", mb.mesh("LS_DLG_Zanja_Pad1"), C["deluge"])

    # -------------------------------------------------- EDIFICIOS
    def building(name, center, L, W, H, roof="roof_gray", wallm="wall_gray", hvac=0, rz=0.0, coll=None):
        mb = MB()
        mb.box((0, 0, H / 2), (L, W, H), wallm)
        mb.box((0, 0, H + 0.15), (L + 0.4, W + 0.4, 0.3), roof)
        mb.box((0, -W / 2 - 0.02, H * 0.35), (L * 0.6, 0.06, 0.9), "glass")
        for k in range(hvac):
            mb.box((-L / 2 + (k + 0.5) * L / hvac, W / 2 - 1.5, H + 0.9), (2.4, 1.8, 1.2), "galv")
        return site_obj(name, mb, coll or C["buildings"], center, rz)

    mb = MB()   # New GSE Bunker
    mb.box((0, 0, 3.5), (51, 18, 7.0), "concrete")
    mb.box((0, 0, 7.2), (51.6, 18.6, 0.4), "roof_white")
    mb.poly_slab([(-6, -9.0), (6, -9.0), (4, -12.0), (-4, -12.0)], 0, 6.0, "concrete_dark")
    mb.box((0, -12.05, 2.0), (3.2, 0.2, 3.6), "steel_dark")
    for x in (-18, 18):
        mb.box((x, -9.1, 1.6), (2.4, 0.2, 3.0), "steel_dark")
        mb.box((x, 9.6, 1.2), (3, 1.4, 2.2), "galv")
    site_obj("LS_BLD_New_GSE_Bunker", mb, C["buildings"], P("S", 826, 366))

    building("LS_BLD_PowerComms_Pad2", P("S", 640, 312), 35, 12, 6.0, hvac=8)
    building("LS_BLD_PowerComms_Pad2_Annex", P("S", 655, 405), 31, 11, 5.0, roof="roof_white", rz=math.radians(-3))
    building("LS_BLD_Shed_Pad2", P("S", 530, 298), 15, 10, 4.0)
    building("LS_BLD_GSE_Control_North", P("S", 1217, 437), 32, 14, 6.0, hvac=5)
    building("LS_BLD_PowerComms_Pad1", P("S", 2148, 733), 40, 9, 6.0, hvac=4, rz=math.pi / 2)
    building("LS_BLD_Wash_Station", P("S", 180, 380), 22, 12, 7.0, roof="roof_white")

    mb = MB()   # transformadores Pad 2
    for i in range(2):
        for j in range(2):
            x, y = (i - 0.5) * 10, (j - 0.5) * 10
            mb.box((x, y, 0.2), (7, 7, 0.4), "concrete")
            mb.box((x, y, 2.3), (3.6, 2.6, 3.8), "wall_gray")
            for s in (-1, 1):
                mb.box((x + s * 2.1, y, 2.0), (0.5, 2.4, 3.0), "galv")
            for k in range(3):
                mb.cyl((x - 1 + k, y, 4.6), 0.15, 1.0, "wall_gray", segs=6)
    mb.box((16, 0, 1.5), (5, 3, 3), "wall_gray")
    mb.box((16, 6, 1.5), (5, 3, 3), "wall_gray")
    site_obj("LS_BLD_Transformers_Pad2", mb, C["buildings"], P("S", 515, 360))

    mb = MB()   # recinto blindado Pad 1
    pts = [Vector(q) for q in [(-18, 11), (-18, -11), (8, -11), (18, 0)]]
    for a, b in zip(pts[:-1], pts[1:]):
        mb.wall(a, b, 4.0, 0.8, "concrete")
    for k in range(3):
        mb.box((-10 + k * 7, 0, 1.3), (6.0, 2.4, 2.6), ("wall_gray", "red", "blue")[k])
    mb.box((5, 4, 1.4), (4, 2.2, 2.8), "yellow")
    site_obj("LS_BLD_Pad1_Recinto_Blindado", mb, C["buildings"], P("S", 2025, 906))

    tri = [P("S", *q) for q in [(1060, 992), (1167, 1020), (1145, 1095)]]
    mb = MB()
    mb.poly_slab([p.xy for p in tri], 0, 4.6, "wall_gray")
    cen = (tri[0] + tri[1] + tri[2]) / 3
    big = [cen + (p - cen) * 1.06 for p in tri]
    mb.poly_slab([p.xy for p in big], 4.6, 5.0, "roof_white")
    ter = P("S", 1067, 1032)
    mb.box(ter + Vector((0, 0, 0.1)), (15, 15, 0.2), "concrete_dark")
    for k in range(5):
        p = ter + Vector((-4.5 + (k % 3) * 4.5, -3 + (k // 3) * 6, 0))
        mb.cyl(p + Vector((0, 0, 1.2)), 0.05, 2.4, "galv", segs=6)
        mb.cyl(p + Vector((0, 0, 2.5)), 1.4, 0.3, "roof_white", r2=0.05, segs=12)
        mb.cyl(p + Vector((0, 0, 0.4)), 0.6, 0.8, "wall_gray", segs=10)
    pk = [P("S", *q) for q in [(1020, 922), (1275, 905), (1280, 985), (1025, 1000)]]
    mb.poly_slab([p.xy for p in pk], -0.05, 0.03, "concrete_dark")
    obj("LS_BLD_Aseos_Descanso_Triangular", mb.mesh("LS_BLD_Aseos_Descanso_Triangular"), C["buildings"])

    mb = MB()   # carpas / almacén temporal
    for k in range(2):
        mb.box((k * 7, 0, 2.5), (6, 14, 5), "roof_white")
    site_obj("LS_BLD_Carpas_Acopio", mb, C["buildings"], P("S", 1325, 970))

    # -------------------------------------------------- AGUA / BALSAS
    def pond(name, pts, depth=2.5):
        mb = MB()
        c = sum(pts, Vector()) / len(pts)
        # la losa del apron ocupa z∈[-0.35,-0.03]: la lámina de agua queda justo por encima
        mb.poly_slab([p.xy for p in pts], -0.3, 0.015, "water")
        outer = [c + (p - c) * 1.06 for p in pts]
        for a, b in zip(outer, outer[1:] + outer[:1]):
            mb.wall(a, b, 0.75, 0.5, "concrete", z0=-0.3)
        return obj(name, mb.mesh(name), C["water"])
    pond("LS_WTR_Balsa_SW_Pad2", [P("ESRI", *q) for q in [(195, 735), (322, 788), (312, 842), (215, 846)]])
    pond("LS_WTR_Balsa_Central_Sur", [P("S", *q) for q in [(925, 758), (1070, 800), (1060, 850), (940, 845)]])
    pond("LS_WTR_Poza_Sur_Pad1", [P("S", *q) for q in [(1145, 1100), (1215, 1110), (1210, 1145), (1150, 1140)]])

    # -------------------------------------------------- PERÍMETRO
    mb = MB()
    fence = [P("S", *q) for q in [(115, 250), (520, 250), (700, 285), (1000, 345), (1300, 418),
                                   (1900, 528), (2230, 600)]]
    for a, b in zip(fence[:-1], fence[1:]):
        mb.wall(a, b, 1.1, 0.6, "concrete")
        mb.wall(a, b, 1.6, 0.06, "galv", z0=1.1)
    west = [P("S", *q) for q in [(115, 250), (60, 700), (150, 1040)]]
    for a, b in zip(west[:-1], west[1:]):
        mb.wall(a, b, 2.4, 0.08, "galv")
    obj("LS_PER_Vallado_Highway4", mb.mesh("LS_PER_Vallado_Highway4"), C["perimeter"])

    me_mast = proto_mast("LS_P_Light_Mast")
    for i, q in enumerate([(130, 300), (380, 640), (700, 690), (900, 700), (1160, 745), (1500, 820),
                           (2200, 860), (2200, 620), (1000, 340), (330, 1020)]):
        obj(f"LS_PER_Mast_{i + 1:02d}", me_mast, C["perimeter"], P("S", *q))

    mb = MB()   # skids de válvulas en jaula para Pad 1
    for k in range(3):
        x = k * 8.0
        for zz in (0, 2.5):
            mb.box((x, 0, zz + 0.1), (6, 4, 0.2), "galv")
        for cx in (-3, 3):
            for cy in (-2, 2):
                mb.box((x + cx, cy, 2.5), (0.2, 0.2, 5.0), "yellow")
        mb.pipe([(x - 2.5, 0, 1.0), (x + 2.5, 0, 1.0), (x + 2.5, 0, 3.5)], 0.3, "stainless")
        mb.box((x, 1.0, 3.2), (0.8, 0.8, 0.8), "red")
    site_obj("LS_PER_Cryo_Valve_Skids_Pad1", mb, C["perimeter"], P("S", 1600, 840))

    # -------------------------------------------------- ASU
    asu_rot = math.radians(-40.0)
    mb = MB()
    enc = [P("ASU", *q) for q in [(660, 1565), (1010, 1850), (830, 2140), (480, 1850)]]
    mb.poly_slab([p.xy for p in enc], -0.3, 0.05, "concrete")
    for a, b in zip(enc, enc[1:] + enc[:1]):
        mb.wall(a, b, 3.0, 0.5, "concrete")
    sub = [P("ASU", *q) for q in [(100, 1480), (265, 1600), (150, 1760), (-20, 1640)]]
    mb.poly_slab([p.xy for p in sub], -0.3, 0.05, "concrete")
    for a, b in zip(sub, sub[1:] + sub[:1]):
        mb.wall(a, b, 2.5, 0.4, "concrete")
    obj("LS_ASU_Plataformas_Muros", mb.mesh("LS_ASU_Plataformas_Muros"), C["asu"])

    mb = MB()   # cold box
    mb.box((0, 0, 20), (9, 9, 40), "roof_white")
    for z in range(5, 40, 5):
        mb.box((0, -4.7, z), (9.6, 1.2, 0.2), "galv")
    mb.box((5.3, 0, 20), (1.4, 2.0, 40), "galv")
    mb.box((-6.5, 0, 4), (4, 8, 8), "wall_gray")
    for k in range(3):
        mb.cyl((-3 + k * 3, 6.5, 12), 0.5, 24, "insul", segs=10)
    site_obj("LS_ASU_Cold_Box", mb, C["asu"], P("ASU", 830, 1900), asu_rot + math.radians(11.5))
    mb = MB()   # torre de refrigeración
    mb.box((0, 0, 3.0), (24, 16, 6.0), "concrete")
    mb.box((0, 0, 6.6), (24, 16, 1.2), "concrete_dark")
    mb.box((0, 0, 9.0), (24, 16, 0.4), "galv")
    for i in range(3):
        for j in range(2):
            mb.cyl((-8 + i * 8, -4 + j * 8, 10.4), 3.0, 2.6, "galv", segs=20, caps=False)
            mb.cyl((-8 + i * 8, -4 + j * 8, 9.3), 3.0, 0.2, "steel_dark", segs=20)
    for x in (-11, 11):
        for y in (-7, 7):
            mb.box((x, y, 8.0), (0.4, 0.4, 2.2), "galv")
    site_obj("LS_ASU_Cooling_Tower", mb, C["asu"], P("ASU", 700, 1720), asu_rot + math.radians(11.5))
    mb = MB()   # nave de compresores y control
    mb.box((0, 0, 5.5), (28, 18, 11), "wall_gray")
    mb.box((0, 0, 11.2), (28.4, 18.4, 0.4), "roof_gray")
    for k in range(3):
        mb.box((-8 + k * 8, 9.02, 6.0), (3.2, 0.06, 1.6), "glass")
    mb.box((10, 9.05, 2.2), (3.0, 0.1, 4.4), "steel_dark")
    for k in range(2):
        mb.box((-6 + k * 12, -11.5, 4.0), (6, 5, 8), "galv")
        mb.box((-6 + k * 12, -14.2, 4.0), (6.4, 0.4, 6.0), "alu_fins")
    site_obj("LS_ASU_Compressor_Hall", mb, C["asu"], P("ASU", 300, 1830), asu_rot + math.radians(11.5))
    site_obj("LS_ASU_LN2_Tank_Cebado", proto_vtank("LS_P_TankV_ASU_14m", 14.0, 1.5, "tank_white", vent=True),
             C["asu"], P("ASU", 960, 1980))
    site_obj("LS_ASU_LN2_Vaporizer", proto_vaporizer("LS_P_Vaporizer_ASU", 2.0, 6.0, n=4),
             C["asu"], P("ASU", 1000, 1960))
    mb = MB()   # subestación
    for i in range(3):
        mb.box((i * 7 - 7, 0, 2.0), (4, 3, 3.6), "wall_gray")
        for s in (-1, 1):
            mb.box((i * 7 - 7 + s * 2.3, 0, 1.8), (0.5, 2.6, 2.8), "galv")
    mb.box((0, 7, 1.6), (18, 3, 3.2), "wall_gray")
    site_obj("LS_ASU_Subestacion", mb, C["asu"], P("ASU", 125, 1620), asu_rot + math.radians(11.5))
    mb = MB()   # puente de tuberías ASU -> granja (pasa bajo la rotonda en zanja)
    br = [P("ASU", 270, 1750), P("ASU", 540, 1960)]
    d = br[1] - br[0]; ang = math.atan2(d.y, d.x)
    for t in range(int(d.length // 6)):
        p = br[0] + d.normalized() * (3 + t * 6)
        for s in (-1.5, 1.5):
            mb.box(p + Vector((-math.sin(ang) * s, math.cos(ang) * s, 3.0)), (0.3, 0.3, 6.0), "steel_dark")
    for s in (-1.0, 0.0, 1.0):
        off = Vector((-math.sin(ang) * s, math.cos(ang) * s, 0))
        mb.seg(br[0] + off + Vector((0, 0, 6.3)), br[1] + off + Vector((0, 0, 6.3)), 0.35, "insul", 10)
    tr = [P("S", 2010, 662), P("S", 2200, 640), rc + Vector((8, 8, 0)), P("ASU", 540, 1960)]
    for a, b in zip(tr[:-1], tr[1:]):
        mb.seg(a + Vector((0, 0, -0.2)), b + Vector((0, 0, -0.2)), 0.5, "concrete_dark", 8)
    obj("LS_ASU_Pipe_Bridge_Interconnect", mb.mesh("LS_ASU_Pipe_Bridge_Interconnect"), C["asu"])

    # -------------------------------------------------- STARHOPPER
    sh = P("N20", 690, 215)
    pad = [P("N20", *q) for q in [(380, -120), (740, -120), (740, 225), (380, 225)]]
    mb = MB()
    mb.poly_slab([p.xy for p in pad], -0.3, 0.05, "concrete")
    acc = [P("N20", 470, 225), P("N20", 560, 225), P("N20", 560, 420), P("N20", 470, 420)]
    mb.poly_slab([p.xy for p in acc], -0.3, 0.03, "asphalt")
    obj("LS_SH_Explanada", mb.mesh("LS_SH_Explanada"), C["starhopper"])
    mb = MB()
    for k in range(3):
        a = math.radians(90 + k * 120)
        foot = Vector((math.cos(a) * 6.0, math.sin(a) * 6.0, 0))
        top = Vector((math.cos(a) * 3.8, math.sin(a) * 3.8, 6.5))
        mb.seg(foot + Vector((0, 0, 0.3)), top, 0.45, "starhopper", 10)
        mb.cyl(foot + Vector((0, 0, 0.15)), 1.0, 0.3, "steel_dark", segs=12)
        mb.box(foot + Vector((0, 0, 0.4)), (2.4, 2.4, 0.8), "concrete")
    mb.cyl((0, 0, 6.0 + 8.0), 4.5, 16.0, "starhopper", segs=32, caps=False)
    mb.sphere((0, 0, 22.0), 4.5, "starhopper", scale=(1, 1, 0.55), segs=32, rings=10)
    mb.sphere((0, 0, 6.0), 4.5, "starhopper", scale=(1, 1, 0.3), segs=32, rings=8)
    mb.cyl((0, 0, 4.0), 1.3, 2.2, "steel_dark", r2=0.8, segs=16)
    for z in (9.0, 18.0):
        mb.cyl((0, 0, z), 4.55, 0.15, "steel_dark", segs=32, caps=False)
    mb.seg((0, 0, 24.4), (0, 0, 29.0), 0.12, "galv")
    mb.sphere((2.0, 0, 24.8), 0.9, "roof_white")
    mb.box((-2.2, 1.5, 24.4), (0.4, 1.8, 1.2), "galv")
    mb.box((0, -4.7, 15), (0.5, 0.5, 2), "steel_dark")
    obj("LS_SH_Starhopper", mb.mesh("LS_SH_Starhopper"), C["starhopper"], sh)
    building("LS_SH_Caseta_Control", P("N20", 450, 150), 10, 6, 3.5, coll=C["starhopper"])

    # -------------------------------------------------- marcadores
    for nm, p in (("LS_Slot_Pad1_OLM1", P("S", 1640, 1010)), ("LS_Slot_OLM2_check", P("W20", 955, 1405))):
        e = bpy.data.objects.new(nm, None); e.empty_display_type = 'PLAIN_AXES'; e.empty_display_size = 8
        e.location = p; e.parent = ROOT; C["perimeter"].objects.link(e)

    n_obj = sum(len(c.objects) for c in C.values()) + 1
    print(f"[launch_site_gse] objetos creados: {n_obj}")
    print("TOWER_ENU", TOWER_ENU, "OLM check (debe ~ (31.5,0)):",
          (ROOT.matrix_world @ P('W20', 955, 1405)).xy if False else None)
    return top

if __name__ in ("__main__", "ls"):
    build()
