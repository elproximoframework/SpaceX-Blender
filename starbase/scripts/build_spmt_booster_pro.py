# -*- coding: utf-8 -*-
"""
build_spmt_booster_pro.py

Monta el Super Heavy Booster V3 (`superheavy_v3_modular.blend`) sobre:
  1. El convoy profesional SPMT TII Scheuerle C1 (`SPMT_U01_Booster_2x12`:
     2 trenes paralelos PPU Z390 + 6A + 6A = 24 lineas / 96 ruedas, rojo TII,
     separacion 7.00 m, cubierta Z = 1.50 m, centro util X = +2.465 m)
     importado directamente desde `Starfactory_SpaceX_autosave_20261119.blend`.
  2. El Booster Transport Stand profesional (`BTS_V3_Pro`) construido segun
     `INFORME_TECNICO_TRANSPORT_STANDS_STARBASE.md` y fotos reales
     (`01_booster_transport_stand_on_spmts_closeup.jpg`, `02_booster_transport_stand_20clamps_iso.png`):
       - 2 vigas cajon bolster longitudinales (Y = +-3.50 m, Z = 1.50..2.00 m)
         con rigidizadores cada 1.40 m y apoyos de elastomero.
       - Anillo inferior (Z = 2.00..2.38 m) y anillo superior cajon (Z = 4.05..4.50 m).
       - 20 pilares verticales H + 20 diagonales estructurales en celosia negra industrial.
       - 20 cajas de abrazaderas radiales hold-down (cada 18 deg) sujetando la falda del Booster.
       - 8 patas telescopicas de estacionamiento retraidas (Z = 0.48..2.00 m) en modo transporte.
       - Cadenas/tensores de trincaje al SPMT, armario hidraulico/purga y escalera de acceso.
  3. Super Heavy Booster V3 (`02_BOOSTER_V3_MODULAR`) apoyado a ras en Z = 4.50 m
     (toberas Raptor 3 colgadas limpiamente en Z = 2.40..4.50 m, +0.90 m sobre deck SPMT).

Renderiza 3 fotos de verificacion EXCLUSIVAMENTE en CPU (4 hilos, 0% GPU) para
no interferir con ningun render GPU activo.
"""

import math
import os
import shutil
import bpy
import bmesh
from mathutils import Vector, Matrix

SRC_SPMT_BLEND = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starfactory\Starfactory_SpaceX_autosave_20261119.blend"
SRC_BOOSTER    = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\superheavy_v3_modular.blend"
OUT_BLEND      = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\spmt_booster_pro_stand.blend"
OUT_DIR        = r"C:\Users\Francisco\.gemini\antigravity\brain\5cf6aa84-830b-41ed-bbdb-81b4e90b1972\capturas_spmt_booster_pro"
DOSSIER_DIR    = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\data\dossiers\superheavy_v3_modular\capturas_spmt_booster_pro"

os.makedirs(OUT_DIR, exist_ok=True)
os.makedirs(DOSSIER_DIR, exist_ok=True)


def hex_rgb(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    f = lambda v: v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return (f(c[0]), f(c[1]), f(c[2]))


def make_mat(name, col_hex, metallic=0.25, roughness=0.45):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    rgb = hex_rgb(col_hex)
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Metallic"].default_value = min(float(metallic), 0.50)
    bsdf.inputs["Roughness"].default_value = max(float(roughness), 0.35)
    m.diffuse_color = (*rgb, 1.0)
    return m


class MB:
    def __init__(self, base_mat):
        self.bm = bmesh.new()
        self.mats = [base_mat]

    def _idx(self, mat):
        if mat not in self.mats:
            self.mats.append(mat)
        return self.mats.index(mat)

    def _tag(self, verts, mat, smooth=False):
        idx = self._idx(mat)
        vset = set(verts)
        for f in {f for v in vset for f in v.link_faces}:
            if all(v in vset for v in f.verts):
                f.material_index = idx
                f.smooth = smooth

    def box(self, x0, x1, y0, y1, z0, z1, mat):
        x0, x1 = min(x0, x1), max(x0, x1)
        y0, y1 = min(y0, y1), max(y0, y1)
        z0, z1 = min(z0, z1), max(z0, z1)
        if x1 - x0 < 1e-4 or y1 - y0 < 1e-4 or z1 - z0 < 1e-4:
            return
        m = Matrix.Translation(((x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5)) @ Matrix.Diagonal((x1 - x0, y1 - y0, z1 - z0, 1.0))
        ret = bmesh.ops.create_cube(self.bm, size=1.0, matrix=m)
        self._tag(ret["verts"], mat)

    def boxc(self, c, s, mat, rot_z=0.0):
        m = Matrix.Translation(Vector(c)) @ Matrix.Rotation(rot_z, 4, 'Z') @ Matrix.Diagonal((s[0], s[1], s[2], 1.0))
        ret = bmesh.ops.create_cube(self.bm, size=1.0, matrix=m)
        self._tag(ret["verts"], mat)

    def beam(self, p0, p1, w, h, mat):
        v0, v1 = Vector(p0), Vector(p1)
        d = v1 - v0
        L = d.length
        if L < 1e-4:
            return
        mid = (v0 + v1) * 0.5
        z_ax = d.normalized()
        ref = Vector((0, 0, 1)) if abs(z_ax.z) < 0.95 else Vector((1, 0, 0))
        x_ax = ref.cross(z_ax).normalized()
        y_ax = z_ax.cross(x_ax).normalized()
        rm = Matrix((
            (x_ax.x, y_ax.x, z_ax.x, 0),
            (x_ax.y, y_ax.y, z_ax.y, 0),
            (x_ax.z, y_ax.z, z_ax.z, 0),
            (0, 0, 0, 1),
        ))
        m = Matrix.Translation(mid) @ rm @ Matrix.Diagonal((w, h, L, 1.0))
        ret = bmesh.ops.create_cube(self.bm, size=1.0, matrix=m)
        self._tag(ret["verts"], mat)

    def cyl(self, p0, p1, r, mat, segs=12):
        v0, v1 = Vector(p0), Vector(p1)
        d = v1 - v0
        L = d.length
        if L < 1e-4:
            return
        mid = (v0 + v1) * 0.5
        q = Vector((0, 0, 1)).rotation_difference(d.normalized())
        m = Matrix.Translation(mid) @ q.to_matrix().to_4x4()
        ret = bmesh.ops.create_cone(self.bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r, radius2=r, depth=L, matrix=m)
        self._tag(ret["verts"], mat, smooth=True)

    def ring_poly(self, z0, z1, r_in, r_out, n_seg, mat):
        """Anillo poligonal/circular cerrado de n_seg segmentos."""
        for k in range(n_seg):
            a0 = 2.0 * math.pi * k / n_seg
            a1 = 2.0 * math.pi * (k + 1) / n_seg
            vs = [
                self.bm.verts.new((r_in  * math.cos(a0), r_in  * math.sin(a0), z0)),
                self.bm.verts.new((r_out * math.cos(a0), r_out * math.sin(a0), z0)),
                self.bm.verts.new((r_out * math.cos(a1), r_out * math.sin(a1), z0)),
                self.bm.verts.new((r_in  * math.cos(a1), r_in  * math.sin(a1), z0)),
                self.bm.verts.new((r_in  * math.cos(a0), r_in  * math.sin(a0), z1)),
                self.bm.verts.new((r_out * math.cos(a0), r_out * math.sin(a0), z1)),
                self.bm.verts.new((r_out * math.cos(a1), r_out * math.sin(a1), z1)),
                self.bm.verts.new((r_in  * math.cos(a1), r_in  * math.sin(a1), z1)),
            ]
            idx = self._idx(mat)
            faces = [
                (0, 3, 2, 1), (4, 5, 6, 7),
                (0, 1, 5, 4), (2, 3, 7, 6),
                (1, 2, 6, 5), (3, 0, 4, 7),
            ]
            for f_ids in faces:
                f = self.bm.faces.new([vs[i] for i in f_ids])
                f.material_index = idx

    def to_obj(self, name, coll, parent=None, loc=(0, 0, 0)):
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        me = bpy.data.meshes.new(name)
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(m)
        ob = bpy.data.objects.new(name, me)
        ob.location = loc
        coll.objects.link(ob)
        if parent:
            ob.parent = parent
        return ob


def build_booster_transport_stand_pro(coll, parent, center_x, z_deck):
    """
    Construye el Booster Transport Stand profesional (negro industrial SpaceX,
    20 columnas + 20 diagonales + 20 clamps radiales + 2 vigas bolster en Y=+-3.50 m
    + 8 patas retraidas + cadenas de trincaje + escalera + armario hidraulico).
    Coordenadas locales relativas al centro del anillo en (center_x, 0, 0):
      - Apoyo inferior sobre cubierta SPMT: z = z_deck (1.50 m)
      - Plano superior de apoyo de falda Booster: z = 4.50 m (toberas Raptor 3 cuelgan en 2.40..4.50 m)
    """
    m_black  = make_mat("BTS_Steel_Black",    "#1A1E24", metallic=0.45, roughness=0.44)
    m_dark   = make_mat("BTS_Steel_Charcoal", "#2A3038", metallic=0.48, roughness=0.42)
    m_mach   = make_mat("BTS_Steel_Machined", "#7B848E", metallic=0.50, roughness=0.36)
    m_pad    = make_mat("BTS_Rubber_Pad",     "#111316", metallic=0.00, roughness=0.90)
    m_chain  = make_mat("BTS_Lashing_Rust",   "#5C3E2B", metallic=0.45, roughness=0.58)
    m_yel    = make_mat("BTS_Safety_Yellow",  "#E6B018", metallic=0.12, roughness=0.44)
    m_cab    = make_mat("BTS_Cabinet_Grey",   "#B8C0C8", metallic=0.25, roughness=0.42)

    root = bpy.data.objects.new("BTS_V3_Pro_Root", None)
    root.empty_display_type = 'PLAIN_AXES'
    root.empty_display_size = 1.8
    root.location = (center_x, 0.0, 0.0)
    coll.objects.link(root)
    root.parent = parent

    g = MB(m_black)

    # 1) Dos vigas cajon longitudinales (bolster beams) sobre ambos trenes SPMT en Y = +-3.50 m
    z_pad_top = z_deck + 0.05
    z_bol_top = z_pad_top + 0.48  # 2.03 m
    for sy in (-1.0, 1.0):
        yc = sy * 3.50
        # Patin de elastomero/madera de reparto sobre deck SPMT (z = 1.50..1.55)
        g.box(-5.65, 5.65, yc - 0.38, yc + 0.38, z_deck, z_pad_top, m_pad)
        # Viga cajon principal (11.40 m x 0.56 m x 0.48 m)
        g.box(-5.70, 5.70, yc - 0.28, yc + 0.28, z_pad_top, z_bol_top, m_black)
        # Alas superior e inferior (perfil H/cajon)
        g.box(-5.70, 5.70, yc - 0.34, yc + 0.34, z_pad_top, z_pad_top + 0.05, m_dark)
        g.box(-5.70, 5.70, yc - 0.34, yc + 0.34, z_bol_top - 0.05, z_bol_top, m_dark)
        # Nervios rigidizadores cada 1.40 m (coinciden con paso de ejes Scheuerle!)
        for k in range(-4, 5):
            xr = k * 1.40
            g.box(xr - 0.035, xr + 0.035, yc - 0.33, yc + 0.33, z_pad_top + 0.05, z_bol_top - 0.05, m_dark)

    # 2) Vigas transversales de cierre delantero y trasero uniendo ambos bolsters (despejando toberas!)
    for sx in (-1.0, 1.0):
        xc = sx * 4.85
        g.box(xc - 0.24, xc + 0.24, -3.84, 3.84, z_pad_top + 0.04, z_bol_top - 0.02, m_black)
        # Cartelas diagonales de esquina hacia el anillo inferior
        for sy in (-1.0, 1.0):
            g.beam((xc, sy * 3.50, z_bol_top - 0.20), (sx * 3.60, sy * 3.50, z_bol_top - 0.20), 0.32, 0.38, m_black)

    # 3) Anillo inferior (Z = 2.03..2.43 m) y Anillo superior cajon (Z = 4.02..4.50 m)
    z_low0, z_low1 = z_bol_top, z_bol_top + 0.40       # 2.03 -> 2.43 m
    z_up0,  z_up1  = 4.02, 4.50                        # 4.02 -> 4.50 m (plano apoyo falda Booster)
    r_mid = 4.68
    g.ring_poly(z_low0, z_low1, 4.42, 4.94, 20, m_black)
    g.ring_poly(z_up0,  z_up1,  4.36, 5.04, 20, m_black)
    # Brida superior mecanizada de asiento para la falda 304L
    g.ring_poly(z_up1 - 0.04, z_up1 + 0.005, 4.38, 4.72, 40, m_mach)
    # Aro de pasarela/reborde exterior bajo las cajas de clamps
    g.ring_poly(z_up0 - 0.08, z_up0, 4.94, 5.56, 20, m_dark)

    # 4) 20 columnas verticales H + 20 diagonales estructurales en V/K (fiel a foto 01_booster_transport_stand_on_spmts_closeup.jpg)
    n_col = 20
    for k in range(n_col):
        a0 = 2.0 * math.pi * k / n_col
        a1 = 2.0 * math.pi * (k + 1) / n_col
        c0, s0 = math.cos(a0), math.sin(a0)
        c1, s1 = math.cos(a1), math.sin(a1)
        # Columna vertical exterior (0.28 x 0.28 m)
        g.boxc((r_mid * c0, r_mid * s0, 0.5 * (z_low1 + z_up0)), (0.28, 0.28, z_up0 - z_low1 + 0.06), m_black, rot_z=a0)
        # Cartela exterior inferior uniendo columna al anillo inferior y bolster
        g.boxc(((r_mid + 0.22) * c0, (r_mid + 0.22) * s0, z_low1 + 0.16), (0.36, 0.10, 0.34), m_dark, rot_z=a0)
        # Diagonal en celosia alternada en K/chevron entre columnas adyacentes (secciones tubulares cuadradas gruesas)
        if k % 2 == 0:
            g.beam((r_mid * c0, r_mid * s0, z_low1), (r_mid * c1, r_mid * s1, z_up0), 0.20, 0.20, m_black)
        else:
            g.beam((r_mid * c0, r_mid * s0, z_up0), (r_mid * c1, r_mid * s1, z_low1), 0.20, 0.20, m_black)

    # Soportes de transferencia entre anillo inferior y bolsters en Y = +-3.50 m
    for k in range(n_col):
        a = 2.0 * math.pi * k / n_col
        px, py = r_mid * math.cos(a), r_mid * math.sin(a)
        if abs(abs(py) - 3.50) < 0.85:
            g.beam((px, py, z_low0 + 0.12), (px, math.copysign(3.50, py), z_bol_top - 0.18), 0.34, 0.34, m_dark)

    # 5) 20 Cajas de abrazaderas radiales hold-down (cada 18 deg, fiel a foto real y CAD 02)
    for k in range(n_col):
        a = 2.0 * math.pi * k / n_col
        ca, sa = math.cos(a), math.sin(a)
        # Cuerpo principal de caja de clamp (1.12 m radial x 0.44 m tangencial x 0.44 m alto)
        rc = 5.02
        g.boxc((rc * ca, rc * sa, z_up1 - 0.02), (1.12, 0.44, 0.44), m_black, rot_z=a)
        # Tapas/nervios laterales biselados y placa superior
        g.boxc(((rc + 0.12) * ca, (rc + 0.12) * sa, z_up1 + 0.23), (0.84, 0.38, 0.07), m_dark, rot_z=a)
        # Mordaza/una interior de retencion hacia el borde de la falda (R = 4.46 m)
        g.boxc((4.52 * ca, 4.52 * sa, z_up1 + 0.16), (0.34, 0.28, 0.26), m_mach, rot_z=a)
        # Pasador / actuador exterior de bloqueo
        g.boxc((5.58 * ca, 5.58 * sa, z_up1 + 0.04), (0.16, 0.26, 0.26), m_mach, rot_z=a)

    # 6) 8 Patas de estacionamiento telescopicas retraidas en modo transporte (Z = 0.48..2.05 m)
    for k in range(8):
        ang = math.radians(22.5 + 45.0 * k)
        rx, ry = 5.15 * math.cos(ang), 5.15 * math.sin(ang)
        # Solo fuera de las huellas de los trenes SPMT (Y en [-4.72, -2.28] y [2.28, 4.72])
        if abs(abs(ry) - 3.50) < 1.30:
            # Desplazar hacia el exterior lateral del SPMT (Y = +-5.15 m)
            ry = math.copysign(5.20, ry)
        # Consola de soporte desde el anillo inferior
        g.beam((4.75 * math.cos(ang), 4.75 * math.sin(ang), z_low0 + 0.22), (rx, ry, z_low0 + 0.15), 0.34, 0.34, m_black)
        # Camisa superior de pata (Z = 1.05..2.35 m)
        g.boxc((rx, ry, 1.70), (0.36, 0.36, 1.30), m_black, rot_z=ang)
        # Vastago inferior retraido (Z = 0.54..1.10 m)
        g.boxc((rx, ry, 0.82), (0.28, 0.28, 0.56), m_mach, rot_z=ang)
        # Zapata cuadrada plana suspendida a Z = 0.48 m sobre el suelo
        g.boxc((rx, ry, 0.51), (0.52, 0.52, 0.06), m_dark, rot_z=ang)

    # 7) Cadenas / eslingas pesadas de trincaje (lashing chains) desde el stand a los bolsillos del SPMT
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            # Anclaje superior en el anillo inferior -> bolsillo exterior del SPMT (z = 1.44 m)
            p_top = (sx * 3.45, sy * 3.45, z_low1 + 0.05)
            p_bot1 = (sx * 5.30, sy * 4.72, z_deck - 0.08)
            p_bot2 = (sx * 2.10, sy * 4.72, z_deck - 0.08)
            g.cyl(p_top, p_bot1, 0.032, m_chain, segs=8)
            g.cyl(p_top, p_bot2, 0.032, m_chain, segs=8)
            # Tensor mecanico en mitad del tirante
            mid1 = (Vector(p_top) + Vector(p_bot1)) * 0.5
            g.cyl(mid1 - Vector((0, 0, 0.15)), mid1 + Vector((0, 0, 0.15)), 0.055, m_mach, segs=8)

    # 8) Armario de control hidraulico/purga sobre el bolster + escalera de acceso lateral
    g.box(4.40, 5.50, -4.15, -3.35, z_bol_top, z_bol_top + 1.35, m_cab)
    g.box(4.46, 5.44, -4.17, -4.14, z_bol_top + 0.15, z_bol_top + 1.22, m_dark)
    # Escalera vertical de acceso en lado -Y
    lx, ly = 1.20, -5.25
    for dx in (-0.22, 0.22):
        g.cyl((lx + dx, ly, z_deck + 0.15), (lx + dx, ly, z_up1 + 0.35), 0.028, m_yel, segs=8)
    for k in range(10):
        zr = z_deck + 0.35 + k * 0.30
        g.cyl((lx - 0.22, ly, zr), (lx + 0.22, ly, zr), 0.018, m_yel, segs=6)

    stand_obj = g.to_obj("BTS_V3_Pro_Structure", coll, parent=root)
    return root, stand_obj, z_up1


def main():
    bpy.ops.wm.read_homefile(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0

    col_env = bpy.data.collections.new("00_Environment")
    col_spmt = bpy.data.collections.new("01_SPMT_Pro_C1")
    col_bts = bpy.data.collections.new("02_Booster_Transport_Stand_Pro")
    scene.collection.children.link(col_env)
    scene.collection.children.link(col_spmt)
    scene.collection.children.link(col_bts)

    # 1) Entorno limpio de Highway 4 / explanada de Starbase
    m_asphalt = make_mat("ENV_Asphalt",     "#292C31", metallic=0.0, roughness=0.86)
    m_concr   = make_mat("ENV_Concrete",    "#989B9E", metallic=0.0, roughness=0.82)
    m_sand    = make_mat("ENV_BocaSand",    "#8F7E64", metallic=0.0, roughness=0.94)
    m_line_y  = make_mat("ENV_Line_Yellow", "#E6B420", metallic=0.0, roughness=0.55)
    m_line_w  = make_mat("ENV_Line_White",  "#ECEFF2", metallic=0.0, roughness=0.55)

    ge = MB(m_sand)
    ge.box(-400.0, 400.0, -400.0, 400.0, -0.30, -0.05, m_sand)
    # Explanada / pista de rollout de hormigon + asfalto central de Highway 4
    ge.box(-200.0, 200.0, -45.0, 45.0, -0.05, -0.01, m_concr)
    ge.box(-200.0, 200.0, -10.5, 10.5, -0.01, 0.00, m_asphalt)
    # Lineas viales
    for y in (-0.16, 0.16):
        ge.box(-180.0, 180.0, y - 0.06, y + 0.06, 0.00, 0.004, m_line_y)
    for y in (-9.6, 9.6):
        ge.box(-180.0, 180.0, y - 0.08, y + 0.08, 0.00, 0.004, m_line_w)
    ge.to_obj("Starbase_Rollout_Road", col_env)

    # 2) Importar el convoy profesional SPMT_U01_Booster_2x12 desde Starfactory_SpaceX_autosave_20261119.blend
    before_objs = set(bpy.data.objects.keys())
    with bpy.data.libraries.load(SRC_SPMT_BLEND, link=False) as (data_from, data_to):
        target_objs = [n for n in data_from.objects if n.startswith("SPMT_U01")]
        assert target_objs, "No se encontraron objetos SPMT_U01 en Starfactory_SpaceX_autosave_20261119.blend"
        data_to.objects = target_objs

    spmt_objs = [bpy.data.objects[n] for n in bpy.data.objects.keys() if n not in before_objs]
    for o in spmt_objs:
        if o.name not in col_spmt.objects:
            col_spmt.objects.link(o)

    spmt_root = bpy.data.objects.get("SPMT_U01_Booster_2x12")
    assert spmt_root is not None, "SPMT_U01_Booster_2x12 no encontrado"
    # Colocar el convoy profesional en el origen de la carretera (suelo Z = 0.00 m)
    spmt_root.parent = None
    spmt_root.location = (0.0, 0.0, 0.0)
    spmt_root.rotation_euler = (0.0, 0.0, 0.0)
    bpy.context.view_layer.update()

    # Medir limites reales de los modulos de plataforma 6A del convoy C1
    deck_xs, deck_ys, deck_zs = [], [], []
    all_zs = []
    for o in spmt_root.children_recursive:
        if o.type == 'MESH' and len(o.data.vertices) > 0:
            pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
            all_zs.extend(v.z for v in pts)
            if "mod" in o.name.lower() or "m1" in o.name.lower() or "m2" in o.name.lower():
                deck_xs.extend(v.x for v in pts)
                deck_ys.extend(v.y for v in pts)
                deck_zs.extend(v.z for v in pts)
    min_tire_z = min(all_zs)
    if abs(min_tire_z) > 1e-3:
        spmt_root.location.z -= min_tire_z
        bpy.context.view_layer.update()
    # Recalcular cubierta y centro util de carga (excluyendo PPU y MediaBar)
    deck_xs, deck_zs = [], []
    for o in spmt_root.children_recursive:
        nl = o.name.lower()
        if o.type == 'MESH' and len(o.data.vertices) > 0 and ("mod" in nl) and ("ppu" not in nl) and ("media" not in nl):
            pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
            deck_xs.extend(v.x for v in pts)
            deck_zs.extend(v.z for v in pts)
    if not deck_xs:
        print("SPMT children sample:", [o.name for o in list(spmt_root.children_recursive)[:20]], flush=True)
        for o in spmt_root.children_recursive:
            nl = o.name.lower()
            if o.type == 'MESH' and len(o.data.vertices) > 0 and ("ppu" not in nl) and ("bogie" not in nl) and ("media" not in nl):
                pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
                deck_xs.extend(v.x for v in pts)
                deck_zs.extend(v.z for v in pts)
    z_deck = max(deck_zs) if deck_zs else 1.50
    x_center = 0.5 * (min(deck_xs) + max(deck_xs)) if deck_xs else 2.465
    x_lo = min(deck_xs) if deck_xs else -6.035
    x_hi = max(deck_xs) if deck_xs else 10.965
    print(f"PRO SPMT C1: {len(spmt_objs)} objs, z_deck={z_deck:.3f} m, x_load_center={x_center:.3f} m, X_mods=[{x_lo:.2f}, {x_hi:.2f}]", flush=True)

    # 3) Construir el Booster Transport Stand profesional directamente sobre el SPMT C1
    bts_root, bts_mesh, z_support = build_booster_transport_stand_pro(col_bts, spmt_root, x_center, z_deck)
    print(f"BTS_V3_Pro built: z_deck={z_deck:.3f} m -> z_support={z_support:.3f} m (verts={len(bts_mesh.data.vertices)})", flush=True)

    # 4) Importar Super Heavy Booster V3 (`02_BOOSTER_V3_MODULAR`)
    before_b = set(bpy.data.objects.keys())
    with bpy.data.libraries.load(SRC_BOOSTER, link=False) as (data_from, data_to):
        data_to.collections = ["02_BOOSTER_V3_MODULAR"]
    booster_col = bpy.data.collections["02_BOOSTER_V3_MODULAR"]
    scene.collection.children.link(booster_col)
    for c in bpy.data.collections:
        if "00_ASSET_LIBRARY" in c.name or "99_STUDIO" in c.name:
            c.hide_viewport = True
            c.hide_render = True

    new_b = [bpy.data.objects[n] for n in bpy.data.objects.keys() if n not in before_b]
    b_roots = [o for o in new_b if o.parent is None]

    # Montar Booster V3 centrado en BTS_V3_Pro_Root:
    # Falda trasera (Z_local = 2.10 m) apoyada a ras sobre z_support (4.50 m) -> Z_base_toberas = 2.40 m (+0.90 m sobre deck SPMT!)
    booster_anchor = bpy.data.objects.new("Booster_V3_On_BTS_Anchor", None)
    booster_anchor.empty_display_type = 'PLAIN_AXES'
    booster_anchor.empty_display_size = 2.0
    booster_col.objects.link(booster_anchor)
    booster_anchor.parent = bts_root
    booster_anchor.location = (0.0, 0.0, z_support - 2.10)
    booster_anchor.rotation_euler = (0.0, 0.0, math.radians(-25.0))
    for r in b_roots:
        r.parent = booster_anchor
    bpy.context.view_layer.update()

    b_zs = [(o.matrix_world @ Vector(c)).z for o in new_b if o.type == 'MESH' and len(o.data.vertices) > 0 for c in o.bound_box]
    print(f"BOOSTER V3 MOUNTED: world Z=[{min(b_zs):.2f}, {max(b_zs):.2f}] m (clearance above SPMT deck 1.50 m = {min(b_zs) - z_deck:.2f} m)", flush=True)

    # 5) Cielo diurno fisico Starbase
    world = bpy.data.worlds.new("Starbase_Day_World")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.42
    sky = nt.nodes.new("ShaderNodeTexSky")
    for st in ("MULTIPLE_SCATTERING", "NISHITA", "HOSEK_WILKIE"):
        try:
            sky.sky_type = st
            break
        except Exception:
            pass
    sky.sun_disc = True
    sky.sun_elevation = math.radians(30.0)
    sky.sun_rotation = math.radians(145.0)
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # 6) Camaras de encuadre profesional
    def make_cam(name, eye, target, lens=35.0):
        cd = bpy.data.cameras.new(name)
        cd.lens = lens
        cd.clip_start = 0.15
        cd.clip_end = 5000.0
        cam = bpy.data.objects.new(name, cd)
        scene.collection.objects.link(cam)
        cam.location = Vector(eye)
        cam.rotation_euler = (Vector(target) - Vector(eye)).to_track_quat('-Z', 'Y').to_euler()
        return cam

    # Cam 1: Vista completa vertical del Booster V3 + Stand + SPMT rojo TII Scheuerle (encuadre completo con margen)
    cam_full  = make_cam("Cam_Pro_Full",    eye=(x_center - 44.0, -52.0, 24.0), target=(x_center, 0.0, 36.5), lens=32.0)
    # Cam 2: Primer plano heroico desde el frente-lateral (PPU Z390 + ruedas Scheuerle + Stand negro 20 clamps + 33 Raptor 3)
    cam_front = make_cam("Cam_Pro_Front",   eye=(x_center - 19.5, -14.5, 4.2),  target=(x_center - 1.5, 0.0, 4.4), lens=34.0)
    # Cam 3: Primer plano trasero-lateral (detalle bogies/ruedas, barras de medios, patas retraidas, cadenas y toberas Raptor 3)
    cam_rear  = make_cam("Cam_Pro_Rear",    eye=(x_center + 16.5, -13.0, 3.8),  target=(x_center + 0.5, 0.0, 4.2), lens=36.0)

    # 7) Cycles SOLO CPU (4 de 12 hilos, 0% GPU / 0 MB VRAM!)
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.render.threads_mode = 'FIXED'
    scene.render.threads = 4
    scene.cycles.samples = 28
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025
    scene.cycles.use_denoising = True
    try:
        scene.cycles.denoiser = 'OPENIMAGEDENOISE'
    except Exception:
        pass
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.exposure = -0.35
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'

    scene.camera = cam_front
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    print("SAVED_BLEND:", OUT_BLEND, flush=True)

    shots = [
        (cam_full,  1080, 1320, "01_pro_spmt_booster_full.png"),
        (cam_front, 1440,  900, "02_pro_spmt_booster_closeup_front.png"),
        (cam_rear,  1440,  900, "03_pro_spmt_booster_closeup_rear.png"),
    ]
    for cam, rx, ry, fname in shots:
        scene.camera = cam
        scene.render.resolution_x = rx
        scene.render.resolution_y = ry
        p = os.path.join(OUT_DIR, fname)
        scene.render.filepath = p
        bpy.ops.render.render(write_still=True)
        shutil.copy2(p, os.path.join(DOSSIER_DIR, fname))
        print("SAVED_SHOT:", p, flush=True)


if __name__ == "__main__":
    main()
