# -*- coding: utf-8 -*-
"""Can Crusher 1 (Structural Test Cage, ST-1) de Massey's + Ship 43.1 (EP 155).

Reutiliza los modelos canonicos existentes en CANONICAL_STARBASE_DIR:
  - `masseys_can_crusher_1.blend` (coleccion 'masseys_can_crusher_1', root 'masseys_can_crusher_1_Root')
  - `part_test_dome_s43_1.blend` (coleccion 'part_test_dome_s43_1', root 'part_test_dome_s43_1_Root')

La altura real de la cuna/labio interior del anillo de reaccion (`Base_Reaction_Ring`) en
`masseys_can_crusher_1.blend` es Z = 2.00 m (R = [4.46, 4.58] m, coincidente con el empty
`Slot_Masseys_Can_Crusher_1` en (0, 0, 2.0)). Con `part_test_dome_s43_1_Root` en
`CC_POS + Vector((0, 0, 2.0))`, Ship 43.1 abarca Z = [2.00, 7.40] m, apoyando limpio sobre el
anillo de reaccion, rodeando el pedestal central (Z <= 2.90, R <= 2.10) y muy por debajo de la
tapa superior de compresion (Z = [12.32, 15.53] m), reflejando 011_03m02s.jpg.

Anade ademas el skid/bastidor GSE azul-amarillo junto a la torre de escaleras y el contenedor
beige lateral (011_03m02s.jpg, 013_03m29s.jpg).
Coleccion: MS_CanCrusher   Prefijo de lo anadido aqui: MCC_
"""
import os
import math

if "MS_DIR" not in globals():
    MS_DIR = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(MS_DIR, "ms_common.py"), encoding="utf-8").read())

SRC_BLEND = os.path.join(CANONICAL_STARBASE_DIR, "masseys_can_crusher_1.blend")
S43_BLEND = os.path.join(CANONICAL_STARBASE_DIR, "part_test_dome_s43_1.blend")
SRC_COLL = "masseys_can_crusher_1"
S43_COLL = "part_test_dome_s43_1"
LINK = Vector((30.0, 74.5, 1.95))

COLL = clear_coll("MS_CanCrusher")


def _remove_coll_tree(coll_name):
    old = bpy.data.collections.get(coll_name)
    if old:
        for o in list(old.all_objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(old)


def _strip_mat_suffixes(objs):
    for o in objs:
        for s in getattr(o, "material_slots", []):
            mt = s.material
            if mt and "." in mt.name:
                base, tail = mt.name.rsplit(".", 1)
                if tail.isdigit() and base not in bpy.data.materials:
                    mt.name = base


# 1. Append de Can Crusher #1
_remove_coll_tree(SRC_COLL)
with bpy.data.libraries.load(SRC_BLEND, link=False) as (src, dst):
    dst.collections = [SRC_COLL]
cc = dst.collections[0]
COLL.children.link(cc)
_strip_mat_suffixes(cc.all_objects)

root = bpy.data.objects.get("masseys_can_crusher_1_Root")
root.location = CC_POS
root.rotation_euler = (0.0, 0.0, 0.0)

# 2. Append de Ship 43.1 (part_test_dome_s43_1) asentada dentro de Can Crusher #1 en Z = 2.0 m
_remove_coll_tree(S43_COLL)
with bpy.data.libraries.load(S43_BLEND, link=False) as (src, dst):
    dst.collections = [S43_COLL]
s43 = dst.collections[0]
COLL.children.link(s43)
_strip_mat_suffixes(s43.all_objects)

s43_root = bpy.data.objects.get("part_test_dome_s43_1_Root")
s43_root.location = CC_POS + Vector((0.0, 0.0, 2.0))
s43_root.rotation_euler = (0.0, 0.0, 0.0)

# 3. Conexion al Pipe Rack B
_mt = bpy.data.materials
m_frost = _mt.get("MTF_Cryo_Frost") or mat_basic("MCC_Cryo_Frost", "#EEF3F7", rough=0.75)
m_galv = _mt.get("MTF_Steel_Galv") or mat_basic("MCC_Steel_Galv", "#8A9199", rough=0.48, metal=0.8)
m_conc = _mt.get("MTF_Concrete_Pad") or mat_basic("MCC_Concrete", "#B5B1A8", rough=0.85)
m_blue = mat_basic("MCC_GSE_Blue", "#1F64A8", rough=0.42, metal=0.35)
m_yel = mat_basic("MCC_GSE_Yellow", "#E6B215", rough=0.38, metal=0.18)
m_dark = mat_basic("MCC_GSE_Dark", "#25292E", rough=0.52, metal=0.75)
m_inox = mat_basic("MCC_GSE_Inox", "#CBD1D6", rough=0.25, metal=0.92)
m_red = mat_basic("MCC_GSE_Red", "#C2271F", rough=0.38, metal=0.25)
m_beige = mat_banded("MCC_Contenedor_Beige", "#D6C5A7", "#BDAA8B", period=0.3, width=0.1, axis='X', rough=0.55, metal=0.35)
m_wood = mat_basic("MCC_Madera_Calzos", "#7D6244", rough=0.88)

tower_x = CC_POS.x
y_edge = CC_POS.y - 8.7
bm = bmesh.new()
for k, dz in enumerate((0.0, 0.55)):
    pts = [
        LINK + Vector((0, 0, dz)),
        Vector((tower_x - 0.6 + 0.6 * k, LINK.y, LINK.z + dz)),
        Vector((tower_x - 0.6 + 0.6 * k, y_edge, LINK.z + dz)),
        Vector((tower_x - 0.6 + 0.6 * k, y_edge, 4.0 + dz)),
    ]
    bm_pipe(bm, pts, 0.18 if k == 0 else 0.11, segs=12)
mesh_from_bm("MCC_Linea_Rack_B_CanCrusher", bm, COLL, m_frost)

bm = bmesh.new()
for (x, y) in ((33.0, LINK.y), (36.5, LINK.y), (tower_x, LINK.y + 0.3), (tower_x, 77.0)):
    bm_box(bm, (x, y, LINK.z / 2 - 0.1), (0.2, 0.2, LINK.z - 0.2))
    bm_box(bm, (x, y, LINK.z - 0.2), (0.25, 1.4, 0.18))
mesh_from_bm("MCC_Soportes_Linea", bm, COLL, m_galv)

bm = bmesh.new()
for (x, y) in ((33.0, LINK.y), (36.5, LINK.y), (tower_x, LINK.y + 0.3), (tower_x, 77.0)):
    bm_box(bm, (x, y, 0.1), (0.8, 0.8, 0.2))
mesh_from_bm("MCC_Dados_Hormigon", bm, COLL, m_conc)

# 4. Skid/bastidor GSE azul-amarillo con equipo junto a la torre de escaleras de CC#1 (011/013)
sk_c = Vector((CC_POS.x + 5.3, CC_POS.y - 11.2, 0.0))  # (45.1, 77.1, 0.0), libre entre torre y rack
sk_mats = [m_dark, m_blue, m_yel, m_inox, m_red, m_conc]
SK_DK, SK_BL, SK_YE, SK_IX, SK_RD, SK_CO = range(6)
bm = bmesh.new()


def _put_sk(mi, fn, *a, **kw):
    before = set(bm.faces)
    fn(bm, *a, **kw)
    for f in bm.faces:
        if f not in before:
            f.material_index = mi


# Basamento de acero / hormigon del skid GSE (5.4 x 3.8 m)
_put_sk(SK_CO, bm_box, (sk_c.x, sk_c.y, 0.08), (5.5, 3.8, 0.16))
_put_sk(SK_DK, bm_box, (sk_c.x, sk_c.y, 0.22), (5.2, 3.5, 0.14))

# Modulo hidraulico / compresor azul (sector oeste del skid)
bx, by = sk_c.x - 1.25, sk_c.y - 0.2
_put_sk(SK_BL, bm_box, (bx, by, 1.05), (2.5, 2.2, 1.5))
_put_sk(SK_DK, bm_cyl_dir, (bx - 0.9, by, 1.98), (bx + 0.9, by, 1.98), 0.24, 14)
_put_sk(SK_IX, bm_box, (bx + 0.7, by + 0.95, 1.15), (0.7, 0.4, 1.1))
_put_sk(SK_IX, bm_pipe, [(bx + 1.2, by, 1.2), (bx + 1.7, by, 1.2), (bx + 1.7, by + 0.4, 1.6)], 0.08, 8)

# Bastidor tubular amarillo con equipo de proceso y barandilla superior (sector este del skid)
yx, yy = sk_c.x + 1.35, sk_c.y - 0.05
hx_y, hy_y = 1.15, 1.3
zh_y = 2.15
for sx in (-1, 1):
    for sy in (-1, 1):
        _put_sk(SK_YE, bm_box, (yx + sx * hx_y, yy + sy * hy_y, 0.3 + (zh_y - 0.3) / 2), (0.14, 0.14, zh_y - 0.3))
for z in (1.25, zh_y):
    for sy in (-1, 1):
        _put_sk(SK_YE, bm_box, (yx, yy + sy * hy_y, z), (2 * hx_y + 0.14, 0.12, 0.14))
    for sx in (-1, 1):
        _put_sk(SK_YE, bm_box, (yx + sx * hx_y, yy, z), (0.12, 2 * hy_y + 0.14, 0.14))
_put_sk(SK_DK, bm_box, (yx, yy, zh_y + 0.06), (2 * hx_y, 2 * hy_y, 0.08))
for x0, y0, x1, y1 in (
    (yx - hx_y, yy - hy_y, yx + hx_y, yy - hy_y),
    (yx + hx_y, yy - hy_y, yx + hx_y, yy + hy_y),
    (yx + hx_y, yy + hy_y, yx - hx_y, yy + hy_y),
    (yx - hx_y, yy + hy_y, yx - hx_y, yy - hy_y),
):
    _put_sk(SK_YE, bm_beam, (x0, y0, zh_y + 1.05), (x1, y1, zh_y + 1.05), 0.045)
    _put_sk(SK_YE, bm_beam, (x0, y0, zh_y + 0.55), (x1, y1, zh_y + 0.55), 0.035)
    _put_sk(SK_YE, bm_box, (x0, y0, zh_y + 0.55), (0.05, 0.05, 1.05))
_put_sk(SK_IX, bm_cyl_dir, (yx - 0.6, yy, 1.1), (yx + 0.6, yy, 1.1), 0.28, 12)
_put_sk(SK_IX, bm_pipe, [(yx, yy - 0.6, 1.3), (yx, yy + 0.7, 1.3), (yx, yy + 0.7, 2.0)], 0.09, 8)

# Rack de 6 botellas rojas de gas junto a la cara norte del skid (013_03m29s.jpg)
rx, ry = sk_c.x - 1.9, sk_c.y + 1.25
_put_sk(SK_DK, bm_box, (rx, ry, 0.85), (1.3, 0.8, 0.08))
for ix in (-0.35, 0.0, 0.35):
    for iy in (-0.18, 0.18):
        _put_sk(SK_RD, bm_cyl, (rx + ix, ry + iy, 0.95), 0.13, 1.45, 'Z', 10)
mesh_from_bm("MCC_GSE_Skid_Azul_Amarillo", bm, COLL, sk_mats)

# 5. Contenedor beige lateral junto a la cara oeste de CC#1 y torre de escaleras (011_03m02s.jpg)
cont_c = Vector((27.4, 83.2, 0.0))
cont_rot = Matrix.Rotation(math.radians(32.0), 3, 'Z')
bm = bmesh.new()
before_w = set(bm.faces)
for sy in (-2.4, 2.4):
    bm_box(bm, cont_c + cont_rot @ Vector((0.0, sy, 0.08)), (2.8, 0.35, 0.16), cont_rot)
for f in bm.faces:
    if f not in before_w:
        f.material_index = 1
before_c = set(bm.faces)
bm_box(bm, cont_c + Vector((0.0, 0.0, 0.16 + 1.295)), (2.44, 6.06, 2.59), cont_rot)
for f in bm.faces:
    if f not in before_c:
        f.material_index = 0
mesh_from_bm("MCC_Contenedor_Beige", bm, COLL, [m_beige, m_wood])

print(
    "MS_CanCrusher OK: %d objetos (CC#1 %s + S43.1 en %s)"
    % (len(COLL.all_objects), os.path.basename(SRC_BLEND), tuple(s43_root.location))
)
