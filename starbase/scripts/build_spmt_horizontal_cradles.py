#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_spmt_horizontal_cradles.py

Construye los dos SPMTs Scheuerle idénticos (3 filas paralelas x 6 ejes = 18 líneas / 72 ruedas
+ PPU SpaceX blanca frontal, cubierta Z = 1.50 m) y las dos plataformas horizontales reales
para el Super Heavy Booster dentro de la Gigabay (`gigabay.blend`):

  1. Cuna Delantera (`FWD` — `BOOSTER HORIZONTAL FORWARD CRADLE`, PN 02092000-501):
     Gran arco semicircular nervado en U (Ø interior 9.04 m, eje en Z = 9.05 m), con rótulo
     `FWD` en su cara frontal (-Y) y `AFT` en su cara posterior (+Y).
     Situada en el corredor Este en `(28.00, -20.00, 0.00)`.

  2. Plataforma Trasera Basculante (`AFT` — `BOOSTER HORIZONTAL AFT FRAME`, PN 02093000-501):
     Bastidor fijo inferior sobre el SPMT (bolster, pedestal giratorio trapezoidal con escala
     graduada, caja principal caminable con rótulo lateral `AFT`, balizas ámbar y pedestales de
     bisagra en `Z = 4.15 m`) + horquilla basculante articulada bajo `AFT_Breakover_Hinge_Pivot`
     (`rot_x = 0°` vertical -> `rot_x = +90°` horizontal) que sujeta directamente la base del
     Booster (`Bare_BA_OLM_Bottom_Collar`, Ø 9.0 m) mediante:
       - Cuna curva inferior con almohadillas de goma y mordazas secundarias a las 5 y 7 h.
       - Dos grandes brazos laterales en horquilla inclinados hacia afuera (`X = ±4.55 -> ±5.35 m`).
       - Dos mordazas/muñones mecanizados a las 3 y 9 h (`Z = 9.05 m`) agarrando el anillo AFT.
       - Dos celosías traseras de patas de apoyo vertical con zapatas planas que apoyan exactas
         en `Z = 1.60 m` sobre la cubierta/bolster del SPMT cuando `rot_x = 0°` (modo vertical).
     Situada en el corredor Este en `(28.00, +32.40, 0.00)` con bisagra en `(28.00, +32.65, 4.15)`.

Referencias visuales:
  - referencias/referencias_transport_stands/booster_horizontal_cradle_FWD.jpg
  - referencias/referencias_transport_stands/booster_horizontal_cradle_AFT.jpg (cara trasera de FWD)
  - referencias/referencias_transport_stands/booster_horizontal_aft_frame_02093000.jpg
  - referencias/referencias_spmts/INFORME_TECNICO_SPMTS_STARBASE.md
"""

import math
import os
import bpy
import bmesh
from mathutils import Vector, Matrix


# ==============================================================================
# CONSTANTES GEOMÉTRICAS CANÓNICAS (COMPARTIDAS CON ANIMACIONES Y BARCAZA)
# ==============================================================================

CORRIDOR_X = 28.00          # Corredor Este de la Gigabay
FWD_SPMT_Y = -20.00         # Centro del SPMT delantero (bajo sección CH4/LOX delantera)
AFT_SPMT_Y = 32.40          # Centro del SPMT trasero (bajo base del Booster y bisagra)
BOOSTER_PIVOT_Y = -31.00    # Y del Booster_Bare_Trunnion_Pivot en pose horizontal asentada
BOOSTER_AXIS_Z = 9.05       # Altura del eje central del Booster horizontal (R = 4.50 m -> fondo Z = 4.55 m)
BOOSTER_BASE_Y = 32.30      # Y del collar base AFT (BOOSTER_PIVOT_Y + 63.30 m)
AFT_HINGE_Y = 32.65         # Y mundial del eje de bisagra de basculación AFT (0.35 m tras collar AFT)
AFT_HINGE_Z = 4.15          # Z mundial del eje de bisagra de basculación AFT
AFT_HINGE_LOCAL_Y = AFT_HINGE_Y - AFT_SPMT_Y  # +0.25 m en espacio local de SPMT_Cradle_AFT_Root
AFT_BASE_LOCAL_Y = BOOSTER_BASE_Y - AFT_SPMT_Y  # -0.10 m en espacio local de SPMT_Cradle_AFT_Root


# ==============================================================================
# 1. UTILIDADES BMESH Y MATERIALES PBR (BLENDER 5.1.2, WEBGL-SAFE)
# ==============================================================================

def get_mat(name, base_color, metallic=0.0, roughness=0.5, emit=None, estr=0.0):
    m = bpy.data.materials.get(name)
    if m is None:
        m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = min(float(metallic), 0.50)
    bsdf.inputs["Roughness"].default_value = max(float(roughness), 0.35)
    if emit is not None and estr > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emit, 1.0)
        bsdf.inputs["Emission Strength"].default_value = float(estr)
    m.diffuse_color = (*base_color, 1.0)
    return m


def hex_rgb(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    f = lambda v: v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return (f(c[0]), f(c[1]), f(c[2]))


class MB:
    """Constructor BMesh multimaterial limpio."""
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

    def boxc(self, c, s, mat, rot3=None):
        m = Matrix.Translation(Vector(c))
        if rot3 is not None:
            m = m @ rot3.to_4x4()
        m = m @ Matrix.Diagonal((s[0], s[1], s[2], 1.0))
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

    def cyl(self, c, r, depth, axis, mat, segs=16, smooth=False):
        m = Matrix.Translation(Vector(c))
        if axis == 'X':
            m = m @ Matrix.Rotation(math.pi * 0.5, 4, 'Y')
        elif axis == 'Y':
            m = m @ Matrix.Rotation(math.pi * 0.5, 4, 'X')
        ret = bmesh.ops.create_cone(
            self.bm, cap_ends=True, cap_tris=False,
            segments=segs, radius1=r, radius2=r, depth=depth, matrix=m
        )
        self._tag(ret["verts"], mat, smooth=smooth)

    def tube(self, pts, radius, mat, segs=10):
        """Crea un tubo segmentado (ej. manguera umbilical) a lo largo de una polilínea."""
        for i in range(len(pts) - 1):
            v0, v1 = Vector(pts[i]), Vector(pts[i + 1])
            d = v1 - v0
            L = d.length
            if L < 1e-4:
                continue
            mid = (v0 + v1) * 0.5
            q = Vector((0, 0, 1)).rotation_difference(d.normalized())
            m = Matrix.Translation(mid) @ q.to_matrix().to_4x4()
            ret = bmesh.ops.create_cone(
                self.bm, cap_ends=True, cap_tris=False,
                segments=segs, radius1=radius, radius2=radius, depth=L + radius * 0.6, matrix=m
            )
            self._tag(ret["verts"], mat, smooth=True)

    def extrude_xz_polygon(self, pts_xz, y0, y1, mat):
        """Extruye un polígono 2D en plano (X, Z) desde y0 hasta y1."""
        v_front = [self.bm.verts.new((x, y0, z)) for (x, z) in pts_xz]
        v_back = [self.bm.verts.new((x, y1, z)) for (x, z) in pts_xz]
        idx = self._idx(mat)
        n = len(pts_xz)
        f1 = self.bm.faces.new(v_front)
        f2 = self.bm.faces.new(list(reversed(v_back)))
        f1.material_index = idx
        f2.material_index = idx
        for i in range(n):
            j = (i + 1) % n
            fs = self.bm.faces.new((v_front[i], v_front[j], v_back[j], v_back[i]))
            fs.material_index = idx

    def extrude_yz_polygon(self, pts_yz, x0, x1, mat):
        """Extruye un polígono 2D en plano (Y, Z) desde x0 hasta x1."""
        v_l = [self.bm.verts.new((x0, y, z)) for (y, z) in pts_yz]
        v_r = [self.bm.verts.new((x1, y, z)) for (y, z) in pts_yz]
        idx = self._idx(mat)
        n = len(pts_yz)
        f1 = self.bm.faces.new(list(reversed(v_l)))
        f2 = self.bm.faces.new(v_r)
        f1.material_index = idx
        f2.material_index = idx
        for i in range(n):
            j = (i + 1) % n
            fs = self.bm.faces.new((v_l[i], v_r[i], v_r[j], v_l[j]))
            fs.material_index = idx

    def transform(self, mat4):
        bmesh.ops.transform(self.bm, matrix=mat4, verts=self.bm.verts)

    def to_mesh(self, name):
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        me = bpy.data.meshes.new(name)
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(m)
        return me


def build_materials():
    return {
        # SPMT (fiel a sf_08_spmts.py y fotos reales)
        "spmt_dark":     get_mat("SPMT_HC_Chassis_Dark", hex_rgb("#2F343B"), metallic=0.42, roughness=0.46),
        "spmt_white":    get_mat("SPMT_HC_PPU_White",    hex_rgb("#DDE2E7"), metallic=0.18, roughness=0.40),
        "spmt_spine":    get_mat("SPMT_HC_Spine_Dark",   hex_rgb("#1E2227"), metallic=0.45, roughness=0.50),
        "spmt_alu":      get_mat("SPMT_HC_Alu_Rim",      hex_rgb("#AEB6BE"), metallic=0.50, roughness=0.38),
        "spmt_steel":    get_mat("SPMT_HC_Steel_Pin",    hex_rgb("#68707A"), metallic=0.50, roughness=0.40),
        "spmt_tire":     get_mat("SPMT_HC_Tire_Rubber",  hex_rgb("#141619"), metallic=0.00, roughness=0.88),
        "spmt_grille":   get_mat("SPMT_HC_Grille",       hex_rgb("#1B1E22"), metallic=0.35, roughness=0.62),
        "spmt_red":      get_mat("SPMT_HC_Reflect_Red",  hex_rgb("#C41E1E"), metallic=0.10, roughness=0.42),
        "spmt_warn":     get_mat("SPMT_HC_Safety_Yel",   hex_rgb("#E8B418"), metallic=0.10, roughness=0.45),
        "spmt_seat":     get_mat("SPMT_HC_Seat_Dark",    hex_rgb("#181A1D"), metallic=0.00, roughness=0.75),
        # Cunas Horizontales Booster (FWD y AFT Breakover Frame 02093000-501)
        "cradle_black":  get_mat("Cradle_Steel_Black",   hex_rgb("#14171B"), metallic=0.38, roughness=0.44),
        "cradle_steel":  get_mat("Cradle_Steel_Machined",hex_rgb("#5A626C"), metallic=0.50, roughness=0.38),
        "cradle_brass":  get_mat("Cradle_Pin_GoldSteel", hex_rgb("#9E885C"), metallic=0.50, roughness=0.38),
        "cradle_pad":    get_mat("Cradle_Rubber_Pad",    hex_rgb("#0E1012"), metallic=0.00, roughness=0.90),
        "cradle_white":  get_mat("Cradle_Stencil_White", hex_rgb("#F2F4F7"), metallic=0.00, roughness=0.42),
        "cradle_orange": get_mat("Cradle_Shackle_Orange",hex_rgb("#D94A1E"), metallic=0.25, roughness=0.42),
        "cradle_amber":  get_mat("Cradle_Marker_Amber",  hex_rgb("#F59E0B"), metallic=0.10, roughness=0.35, emit=hex_rgb("#FFAE1A"), estr=2.5),
        "cradle_hose":   get_mat("Cradle_Umbilical_Hose",hex_rgb("#424850"), metallic=0.15, roughness=0.72),
    }


# ==============================================================================
# 2. SPMT SCHEUERLE 3-FILE x 6A + PPU SPACEX (BASADO EN sf_08_spmts.py)
#    Construido una sola vez y duplicado (mallas compartidas) para FWD y AFT
# ==============================================================================

def create_spmt_shared_meshes(M):
    """
    Crea las 3 mallas maestras compartidas del SPMT Scheuerle Gen4 de Starbase
    (mismas dimensiones milimétricas que sf_08_spmts.py: W=2.43 m, pitch=1.40 m,
    deck=1.50 m, track=1.45 m, neumáticos 355/65-15 Ø 0.84 m).
    """
    W = 2.43
    pitch = 1.40
    deck = 1.50
    R = 0.42
    tw = 0.334
    gap = 0.286
    lug = 0.042
    hw = W * 0.5
    zr = deck - 0.26

    # --- A) Bogie Pendular Gemelo ---
    g = MB(M["spmt_spine"])
    zc = R
    yo = gap * 0.5 + tw * 0.5
    for s in (-1, 1):
        y = s * yo
        g.cyl((0, y, zc), R - lug, tw, 'Y', M["spmt_tire"], segs=20, smooth=True)
        g.cyl((0, y, zc), R - 0.012, tw * 0.72, 'Y', M["spmt_tire"], segs=20, smooth=True)
        for k in range(16):
            a = 2.0 * math.pi * k / 16.0
            rc = R - lug * 0.5
            g.boxc((rc * math.sin(a), y, zc + rc * math.cos(a)), (0.08, tw * 0.88, lug), M["spmt_tire"], Matrix.Rotation(a, 3, 'Y'))
        g.cyl((0, y, zc), R * 0.47, tw + 0.014, 'Y', M["spmt_alu"], segs=18)
        g.cyl((0, y, zc), R * 0.20, tw + 0.070, 'Y', M["spmt_steel"], segs=10)
    g.boxc((0, 0, zc), (0.34, gap + 0.02, 0.34), M["spmt_spine"])
    g.cyl((0, 0, zc), 0.14, gap + 0.10, 'Y', M["spmt_spine"], segs=12)
    for s in (-1, 1):
        g.beam((0.05, s * 0.07, zc), (-0.36, s * 0.07, zr - 0.22), 0.28, 0.06, M["spmt_spine"])
    g.box(-0.48, 0.18, -0.20, 0.20, zr - 0.30, zr - 0.12, M["spmt_spine"])
    g.cyl((0, 0, zr - 0.06), 0.29, 0.12, 'Z', M["spmt_spine"], segs=18)
    g.cyl((0.22, 0, (zc + zr) * 0.5), 0.075, zr - zc - 0.24, 'Z', M["spmt_steel"], segs=10)
    bogie_me = g.to_mesh("SPMT_HC_Bogie_Shared_Mesh")

    # --- B) Módulo de Plataforma 6A (8.40 m largo x 2.43 m ancho) ---
    L = 6 * pitch  # 8.40 m
    x0, x1 = -L * 0.5, L * 0.5
    xs = [-L * 0.5 + pitch * (k + 0.5) for k in range(6)]
    g = MB(M["spmt_dark"])
    g.box(x0, x1, -hw, hw, zr, deck - 0.05, M["spmt_dark"])
    for i in range(6):
        a, b = x0 + i * pitch + 0.015, x0 + (i + 1) * pitch - 0.015
        for ya, yb in ((-hw + 0.012, -0.015), (0.015, hw - 0.012)):
            g.box(a, b, ya, yb, deck - 0.05, deck, M["spmt_dark"])
        xm = (a + b) * 0.5
        for s in (-1, 1):
            g.box(xm - 0.12, xm + 0.12, s * (hw - 0.27), s * (hw - 0.13), deck - 0.004, deck + 0.004, M["spmt_spine"])
            for dx in (-0.42, 0.42):
                g.box(xm + dx - 0.06, xm + dx + 0.06, s * hw, s * (hw + 0.035), zr + 0.05, zr + 0.17, M["spmt_dark"])
    g.box(x0 + 0.10, x1 - 0.10, -0.22, 0.22, zr - 0.36, zr, M["spmt_spine"])
    for xa in xs:
        for s in (-1, 1):
            g.box(xa - 0.68, xa - 0.46, s * (hw - 0.07), s * (hw - 0.03), zr - 0.44, zr, M["spmt_alu"])
            g.box(xa - 0.62, xa - 0.52, s * (hw - 0.025), s * (hw - 0.018), zr - 0.20, zr - 0.09, M["spmt_warn"])
    for xe, e in ((x1, 1), (x0, -1)):
        g.box(xe, xe + e * 0.06, -hw + 0.05, hw - 0.05, zr, deck - 0.02, M["spmt_dark"])
        g.box(xe - e * 0.28, xe, -0.25, 0.25, zr - 0.56, zr, M["spmt_spine"])
        g.cyl((xe + e * 0.10, 0, zr - 0.36), 0.068, 0.54, 'Y', M["spmt_steel"], segs=12)
    mod6a_me = g.to_mesh("SPMT_HC_Mod6A_Shared_Mesh")

    # --- C) PPU Frontal Transversal SpaceX ---
    g = MB(M["spmt_white"])
    ppu_x = 6.90
    ppu_y = 1.65
    z_bot, z_top = 0.38, 1.44
    g.box(-ppu_x * 0.5, ppu_x * 0.5, -ppu_y, 0.0, z_bot, z_bot + 0.16, M["spmt_spine"])
    g.box(-ppu_x * 0.5 + 0.06, ppu_x * 0.5 - 0.06, -ppu_y + 0.04, -0.06, z_bot + 0.16, z_top - 0.06, M["spmt_white"])
    g.box(-ppu_x * 0.5, ppu_x * 0.5, -ppu_y, 0.0, z_top - 0.06, z_top, M["spmt_alu"])
    n_seg = 12
    dx_s = (ppu_x - 0.4) / n_seg
    for i in range(n_seg):
        sx0 = -(ppu_x - 0.4) * 0.5 + i * dx_s
        g.box(sx0, sx0 + dx_s - 0.01, -ppu_y - 0.04, -ppu_y + 0.02, z_bot + 0.02, z_bot + 0.15, M["spmt_red"] if i % 2 == 0 else M["spmt_white"])
    for sx in (-2.55, 2.55):
        g.box(sx - 0.65, sx + 0.65, -ppu_y - 0.02, -ppu_y + 0.06, z_bot + 0.24, z_top - 0.12, M["spmt_grille"])
    g.box(-0.75, 0.75, -ppu_y - 0.02, -ppu_y + 0.55, z_bot + 0.20, z_top - 0.08, M["spmt_spine"])
    g.box(-0.28, 0.28, -ppu_y + 0.05, -ppu_y + 0.50, z_bot + 0.42, z_bot + 0.54, M["spmt_seat"])
    g.box(-0.26, 0.26, -ppu_y + 0.40, -ppu_y + 0.52, z_bot + 0.54, z_bot + 1.05, M["spmt_seat"])
    g.cyl((0.0, -ppu_y + 0.28, z_bot + 0.30), 0.06, 0.24, 'Z', M["spmt_steel"], segs=10)
    for sx in (-ppu_x * 0.5 + 0.22, ppu_x * 0.5 - 0.22):
        g.box(sx - 0.10, sx + 0.10, -ppu_y - 0.03, -ppu_y + 0.02, z_top - 0.18, z_top - 0.08, M["spmt_warn"])
    ppu_me = g.to_mesh("SPMT_HC_PPU_SpaceX_Shared_Mesh")

    return bogie_me, mod6a_me, ppu_me


def attach_spmt_unit(prefix, parent, col, shared_meshes):
    """Instancia un conjunto completo de SPMT (3 módulos 6A = 7.29 m x 8.40 m, 72 ruedas + PPU -Y)."""
    bogie_me, mod6a_me, ppu_me = shared_meshes
    W = 2.43
    pitch = 1.40
    track = 1.45
    L = 6 * pitch  # 8.40 m
    ys_ax = [-L * 0.5 + pitch * (k + 0.5) for k in range(6)]

    spmt_root = bpy.data.objects.new(f"{prefix}_SPMT_Root", None)
    spmt_root.empty_display_type = 'PLAIN_AXES'
    spmt_root.empty_display_size = 1.2
    spmt_root.parent = parent
    col.objects.link(spmt_root)

    for idx, x_off in enumerate((-W, 0.0, W), start=1):
        mod = bpy.data.objects.new(f"{prefix}_SPMT_Mod6A_{idx}", mod6a_me)
        mod.location = (x_off, 0.0, 0.0)
        mod.rotation_euler = (0.0, 0.0, math.pi * 0.5)
        mod.parent = spmt_root
        col.objects.link(mod)

        for k, ya in enumerate(ys_ax, start=1):
            for s in (-1, 1):
                bog = bpy.data.objects.new(f"{prefix}_SPMT_M{idx}_Ax{k}_{'L' if s < 0 else 'R'}", bogie_me)
                bog.location = (x_off + s * track * 0.5, ya, 0.0)
                bog.rotation_euler = (0.0, 0.0, math.pi * 0.5)
                bog.parent = spmt_root
                col.objects.link(bog)

    ppu = bpy.data.objects.new(f"{prefix}_SPMT_PPU_Front", ppu_me)
    ppu.location = (0.0, -L * 0.5 - 0.10, 0.0)
    ppu.parent = spmt_root
    col.objects.link(ppu)

    return spmt_root


def create_text_mesh(name, text, size, mat, extrude=0.015):
    cu = bpy.data.curves.new(name, 'FONT')
    cu.body = text
    cu.size = size
    cu.extrude = extrude
    cu.align_x = 'CENTER'
    cu.align_y = 'CENTER'
    cu.materials.append(mat)
    ob = bpy.data.objects.new(name, cu)
    bpy.context.scene.collection.objects.link(ob)
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    bpy.data.objects.remove(ob, do_unlink=True)
    bpy.data.curves.remove(cu)
    me.name = name
    if not me.materials:
        me.materials.append(mat)
    return me


# ==============================================================================
# 3. CUNA DELANTERA SEMICIRCULAR (`FWD` — BOOSTER HORIZONTAL FORWARD CRADLE)
# ==============================================================================

def build_fwd_cradle_mesh(M):
    """
    Construye la cuna horizontal delantera (`BOOSTER HORIZONTAL FORWARD CRADLE`, PN 02092000-501)
    apoyada sobre Z = 1.50 m (cubierta SPMT), con eje Booster en Z = 9.05 m (R_in = 4.52 m).
    """
    g = MB(M["cradle_black"])
    m_blk = M["cradle_black"]
    m_stl = M["cradle_steel"]
    m_pad = M["cradle_pad"]
    m_wht = M["cradle_white"]
    m_org = M["cradle_orange"]

    # CAPA 1: Bastidor base bolster (Z = 1.50 -> 2.02 m)
    g.box(-4.35, 4.35, -1.65,  1.65, 1.50, 1.62, m_blk)
    g.box(-4.25, 4.25, -1.45, -0.95, 1.62, 1.98, m_blk)
    g.box(-4.25, 4.25,  0.95,  1.45, 1.62, 1.98, m_blk)
    g.box(-4.25, 4.25, -0.95,  0.95, 1.62, 1.92, m_blk)
    g.box(-4.35, 4.35, -1.52,  1.52, 1.94, 2.02, m_blk)
    for sx in (-4.10, -2.43, -1.20, 0.0, 1.20, 2.43, 4.10):
        g.box(sx - 0.07, sx + 0.07, -1.55, 1.55, 1.62, 1.96, m_blk)

    # CAPA 2: Pedestal giratorio trapezoidal + escala graduada blanca (Z = 2.02 -> 2.74 m)
    trap_pts = [(-3.95, 2.02), (3.95, 2.02), (3.45, 2.72), (-3.45, 2.72)]
    g.extrude_xz_polygon(trap_pts, -1.10, 1.10, m_blk)
    g.box(-3.65, 3.65, -1.22, 1.22, 2.62, 2.74, m_blk)
    g.cyl((0.0, -1.04, 2.34), 0.34, 0.24, 'Z', m_stl, segs=16)
    for side in (-1, 1):
        for k in range(7):
            mx = side * (1.25 + k * 0.34)
            for sy in (-1, 1):
                y0_t, y1_t = (-1.14, -1.08) if sy < 0 else (1.08, 1.14)
                g.box(mx - 0.015, mx + 0.015, y0_t, y1_t, 2.38, 2.58, m_wht)
                g.box(mx - 0.035, mx + 0.035, y0_t, y1_t, 2.54, 2.58, m_wht)
    for side in (-1, 1):
        for dy in (-0.95, 0.95):
            g.beam((side * 3.92, dy, 2.04), (side * 3.45, dy, 2.70), 0.12, 0.14, m_blk)

    # CAPA 3: Viga Cajón Principal con 2 ventanas ovaladas + panel FWD/AFT (Z = 2.74 -> 3.64 m)
    g.box(-4.35, 4.35, -0.68, 0.68, 2.74, 2.90, m_blk)
    g.box(-4.35, 4.35, -0.68, 0.68, 3.48, 3.64, m_blk)
    g.box(-1.25,  1.25, -0.62, 0.62, 2.90, 3.48, m_blk)
    g.box(-4.25, -2.10, -0.60, 0.60, 2.90, 3.48, m_blk)
    g.box( 2.10,  4.25, -0.60, 0.60, 2.90, 3.48, m_blk)
    for side in (-1, 1):
        g.cyl((side * 1.25, 0.0, 3.19), 0.10, 1.22, 'Y', m_blk, segs=12)
        g.cyl((side * 2.10, 0.0, 3.19), 0.10, 1.22, 'Y', m_blk, segs=12)
    for sx in (-4.25, -3.55, -2.15, 2.15, 3.55, 4.25):
        g.box(sx - 0.06, sx + 0.06, -0.68, 0.68, 2.88, 3.50, m_blk)
    for sx in (-3.10, -2.40, 2.40, 3.10):
        g.box(sx - 0.10, sx + 0.10, -0.05, 0.05, 3.64, 3.84, m_blk)
        g.cyl((sx, 0.0, 3.76), 0.045, 0.14, 'Y', m_stl, segs=10)

    # CAPA 4: Doble Muñón / Horquilla Basculante en X = ±3.55 m (Z = 3.64 -> 4.42 m)
    for side in (-1, 1):
        tx = side * 3.55
        g.box(tx - 0.42, tx + 0.42, -0.58, 0.58, 3.64, 3.74, m_blk)
        for dy in (-0.36, 0.36):
            g.box(tx - 0.32, tx + 0.32, dy - 0.11, dy + 0.11, 3.74, 4.24, m_blk)
            g.cyl((tx, dy, 4.18), 0.22, 0.22, 'Y', m_blk, segs=16)
        g.cyl((tx, 0.0, 4.18), 0.12, 1.08, 'Y', m_stl, segs=16)
        g.box(tx - 0.24, tx + 0.24, -0.22, 0.22, 4.05, 4.78, m_blk)

    # CAPA 5: GRAN CUNA SEMICIRCULAR NERVADA (R_in = 4.52 m, Z_axis = 9.05 m)
    z_axis = BOOSTER_AXIS_Z
    r_in = 4.52
    depth_y = 1.06
    hy = depth_y * 0.5
    web_hy = 0.09
    n_seg = 32
    thetas = [-math.radians(88.0) + i * math.radians(176.0) / n_seg for i in range(n_seg + 1)]

    def outer_point(th):
        s, c = math.sin(th), math.cos(th)
        a = abs(math.degrees(th))
        if a <= 48.0:
            t = 0.80 + 0.34 * ((a / 48.0) ** 1.6)
            r_out = r_in + t
            return (r_out * s, z_axis - r_out * c)
        elif a <= 68.0:
            frac = (a - 48.0) / 20.0
            x0, z0 = (r_in + 1.14) * math.sin(math.radians(48.0)), z_axis - (r_in + 1.14) * math.cos(math.radians(48.0))
            x1, z1 = 5.06, 5.45
            return (math.copysign(x0 + (x1 - x0) * frac, th), z0 + (z1 - z0) * frac)
        else:
            frac = (a - 68.0) / 20.0
            x = 5.06 - 0.14 * frac + 0.08 * (frac ** 3)
            z = 5.45 + (9.30 - 5.45) * (frac ** 0.92)
            return (math.copysign(x, th), z)

    in_pts = [(r_in * math.sin(th), z_axis - r_in * math.cos(th)) for th in thetas]
    out_pts = [outer_point(th) for th in thetas]

    for i in range(n_seg):
        g.extrude_xz_polygon([in_pts[i], in_pts[i + 1], out_pts[i + 1], out_pts[i]], -web_hy, web_hy, m_blk)
        p0, p1 = Vector((in_pts[i][0], 0.0, in_pts[i][1])), Vector((in_pts[i + 1][0], 0.0, in_pts[i + 1][1]))
        g.beam((p0.x, 0.0, p0.z), (p1.x, 0.0, p1.z), depth_y, 0.09, m_blk)
        t0, t1 = thetas[i], thetas[i + 1]
        r_p = r_in - 0.03
        g.beam((r_p * math.sin(t0), 0.0, z_axis - r_p * math.cos(t0)),
               (r_p * math.sin(t1), 0.0, z_axis - r_p * math.cos(t1)),
               depth_y * 0.88, 0.055, m_pad)
        o0, o1 = out_pts[i], out_pts[i + 1]
        g.beam((o0[0], 0.0, o0[1]), (o1[0], 0.0, o1[1]), depth_y, 0.10, m_blk)

    for side in (-1, 1):
        wing_pts = [(side * 3.20, 4.30), (side * 5.06, 4.30), (side * 5.06, 5.55), (side * 3.85, 5.55)]
        if side < 0:
            wing_pts.reverse()
        g.extrude_xz_polygon(wing_pts, -web_hy, web_hy, m_blk)
        g.box(min(side * 3.15, side * 5.08), max(side * 3.15, side * 5.08), -hy, hy, 4.24, 4.34, m_blk)
        g.box(side * 5.06 - 0.05, side * 5.06 + 0.05, -hy, hy, 4.28, 5.55, m_blk)

        horn_pts = [(side * 4.52, 8.90), (side * 4.98, 8.90), (side * 5.18, 9.50), (side * 4.78, 9.50)]
        if side < 0:
            horn_pts.reverse()
        g.extrude_xz_polygon(horn_pts, -hy * 0.72, hy * 0.72, m_blk)
        g.beam((side * 4.76, 0.0, 9.48), (side * 5.26, 0.0, 9.58), depth_y * 0.80, 0.08, m_blk)
        g.cyl((side * 4.96, -hy * 0.72, 8.65), 0.075, 0.14, 'Y', m_org, segs=10)
        g.cyl((side * 4.96,  hy * 0.72, 8.65), 0.075, 0.14, 'Y', m_org, segs=10)

    for i in range(1, n_seg):
        if abs(i - n_seg // 2) <= 1:
            continue
        if i <= 11 or i >= n_seg - 11 or i % 2 == 0:
            p_in, p_out = in_pts[i], out_pts[i]
            for sy in (-1, 1):
                y_mid = sy * (web_hy + (hy - web_hy) * 0.5)
                g.beam((p_in[0], y_mid, p_in[1]), (p_out[0], y_mid, p_out[1]), hy - web_hy, 0.065, m_blk)

    g.box(-0.95, 0.95, -hy + 0.04, hy - 0.04, 3.82, 4.46, m_blk)
    return g.to_mesh("Booster_Horizontal_Cradle_FWD_Mesh")


# ==============================================================================
# 4. PLATAFORMA TRASERA BASCULANTE REAL (`BOOSTER HORIZONTAL AFT FRAME`, PN 02093000-501)
#    Subconjunto A: Bastidor fijo inferior sobre el SPMT (`AFT_Breakover_Fixed_Base`)
#    Subconjunto B: Horquilla basculante articulada (`Booster_Horizontal_AFT_Frame_02093000`)
#                   hija de `AFT_Breakover_Hinge_Pivot` (rot_x: 0° vertical -> +90° horizontal)
# ==============================================================================

def build_aft_breakover_fixed_base_mesh(M):
    """
    Bastidor fijo inferior del conjunto AFT montado sobre la cubierta del SPMT (Z = 1.50 m).
    Fiel a Starship Gazer, B.M.Builders y foto WAI/Jordan Guidry:
      - Z = 1.50..2.02 m: Bolster base sobre los 3 módulos del SPMT + placas traseras de apoyo
                          vertical en Y_loc = +0.55..+4.18 m (Z = 1.50..1.60 m) donde aterrizan
                          las zapatas traseras de la horquilla cuando está vertical (0°).
      - Z = 2.02..2.74 m: Pedestal giratorio trapezoidal + escala graduada blanca en ambos lados.
      - Z = 2.74..3.72 m: Viga cajón principal caminable (donde se suben los técnicos), con
                          cartelas laterales inclinadas, balizas LED ámbar en esquinas y soporte
                          del rótulo lateral `AFT`.
      - Z = 3.72..4.58 m: Dos pedestales/horquillas de bisagra en X = ±4.55 m, Y_loc = +0.25 m,
                          alojando los bulones horizontales de pivote (`Z_hinge = 4.15 m`).
      - Z = 3.72..4.05 m: Topes frontales de asiento elastomérico donde descansa la horquilla
                          basculante cuando llega a 90° horizontal.
    """
    g = MB(M["cradle_black"])
    m_blk = M["cradle_black"]
    m_stl = M["cradle_steel"]
    m_pad = M["cradle_pad"]
    m_wht = M["cradle_white"]
    m_amb = M["cradle_amber"]

    yh = AFT_HINGE_LOCAL_Y  # +0.25 m
    zh = AFT_HINGE_Z        # 4.15 m

    # --- CAPA 1: Bastidor base bolster sobre SPMT (Z = 1.50 -> 2.02 m) ---
    g.box(-4.45, 4.45, -2.20,  2.10, 1.50, 1.62, m_blk)   # placa inferior bolster
    g.box(-4.35, 4.35, -2.05, -1.35, 1.62, 1.98, m_blk)   # viga transversal delantera
    g.box(-4.35, 4.35,  1.25,  1.95, 1.62, 1.98, m_blk)   # viga transversal trasera
    g.box(-4.35, 4.35, -1.35,  1.25, 1.62, 1.92, m_blk)   # núcleo central
    g.box(-4.45, 4.45, -2.10,  2.02, 1.94, 2.02, m_blk)   # ala superior bolster
    for sx in (-4.15, -2.43, -1.10, 0.0, 1.10, 2.43, 4.15):
        g.box(sx - 0.08, sx + 0.08, -2.05, 1.95, 1.62, 1.96, m_blk)

    # Placas traseras de aterrizaje vertical (Z = 1.50 -> 1.60 m) en Y_loc = +0.55..+4.18 m
    # En modo vertical (rot_x=0°), las zapatas traseras de la horquilla aterrizan en:
    #   - Zapata baja:  Y_loc = yh + 0.45 = +0.70 m, Z = 1.60 m (X = ±5.05 m -> ménsulas laterales)
    #   - Zapata alta:  Y_loc = yh + 3.65 = +3.90 m, Z = 1.60 m (X = ±5.05 m -> ménsulas laterales)
    for side in (-1, 1):
        # Larguero lateral de apoyo vertical sobre el borde exterior del SPMT (X = ±3.45..±5.35)
        g.box(min(side * 3.40, side * 5.38), max(side * 3.40, side * 5.38), 0.35, 4.18, 1.50, 1.60, m_blk)
        # Almohadillas cuadradas de acero mecanizado en las 2 zonas de contacto vertical
        for y_pad in (yh + 0.45, yh + 3.65):
            g.box(side * 5.05 - 0.28, side * 5.05 + 0.28, y_pad - 0.28, y_pad + 0.28, 1.58, 1.61, m_stl)
        # Cartelas de apoyo desde el larguero exterior hacia el chasis del SPMT (X = ±3.65)
        for y_rib in (0.70, 2.25, 3.90):
            g.beam((side * 3.60, y_rib, 1.32), (side * 5.25, y_rib, 1.54), 0.16, 0.14, m_blk)

    # --- CAPA 2: Pedestal giratorio trapezoidal + escala graduada blanca (Z = 2.02 -> 2.74 m) ---
    trap_pts = [(-4.05, 2.02), (4.05, 2.02), (3.60, 2.72), (-3.60, 2.72)]
    g.extrude_xz_polygon(trap_pts, -1.55, 1.55, m_blk)
    g.box(-3.80, 3.80, -1.68, 1.68, 2.62, 2.74, m_blk)
    # Escala graduada blanca visible en ambos laterales X = ±3.65..±3.85 (como en B.M.Builders & Starship Gazer)
    for side in (-1, 1):
        for k in range(8):
            my = -1.25 + k * 0.35
            g.box(side * 3.80 - 0.03, side * 3.80 + 0.03, my - 0.016, my + 0.016, 2.34, 2.58, m_wht)
            g.box(side * 3.80 - 0.03, side * 3.80 + 0.03, my - 0.04,  my + 0.04,  2.54, 2.58, m_wht)
        for k in range(6):
            mx = side * (1.20 + k * 0.36)
            for sy in (-1, 1):
                g.box(mx - 0.016, mx + 0.016, sy * 1.58 - 0.03, sy * 1.58 + 0.03, 2.34, 2.58, m_wht)

    # --- CAPA 3: Viga Cajón Principal Caminable (Z = 2.74 -> 3.72 m) ---
    # Gran plataforma rectangular negra sobre la que trabajan los técnicos (foto Starship Gazer #06)
    g.box(-4.65, 4.65, -1.65, 1.35, 2.74, 2.92, m_blk)   # ala inferior
    g.box(-4.65, 4.65, -1.65, 1.35, 3.56, 3.72, m_blk)   # cubierta superior caminable (Z = 3.72 m)
    g.box(-4.52, 4.52, -1.52, 1.22, 2.92, 3.56, m_blk)   # alma cajón maciza
    # Recortes visuales / refuerzos verticales en los costados + placas inclinadas centrales `AFT`
    for side in (-1, 1):
        # Ventana / rebaje frontal-trasero lateral
        for dy in (-1.45, -0.55, 0.35, 1.18):
            g.box(side * 4.52 - 0.08, side * 4.52 + 0.08, dy - 0.06, dy + 0.06, 2.90, 3.58, m_blk)
        # Baliza LED ámbar en esquina superior lateral (visible en B.M.Builders #04 y #12!)
        g.box(side * 4.63 - 0.05, side * 4.63 + 0.05, 1.05, 1.25, 3.30, 3.52, m_amb)
        g.box(side * 4.63 - 0.05, side * 4.63 + 0.05, -1.55, -1.35, 3.30, 3.52, m_amb)
        # Escalera pequeña lateral trasera para acceso de operarios a la plataforma Z = 3.72
        g.box(side * 3.85 - 0.25, side * 3.85 + 0.25, 1.34, 1.52, 2.02, 3.68, m_stl)

    # --- CAPA 4: Dos Pedestales de Bisagra (Clevis Pillow Blocks) en X = ±4.55 m, Y = yh (+0.25 m), Z = 4.15 m ---
    for side in (-1, 1):
        px = side * 4.55
        # Zócalo atornillado al techo de la caja principal (Z = 3.72 -> 3.86)
        g.box(px - 0.52, px + 0.52, yh - 0.68, yh + 0.68, 3.72, 3.86, m_blk)
        # Dos orejetas gruesas paralelas (izquierda/derecha del muñón en X) para alojar la horquilla basculante
        for dx_cheek in (-0.36, 0.36):
            cx = px + dx_cheek
            g.box(cx - 0.11, cx + 0.11, yh - 0.44, yh + 0.44, 3.86, zh + 0.05, m_blk)
            g.cyl((cx, yh, zh), 0.36, 0.22, 'X', m_blk, segs=20, smooth=True)
            # Cartelas inclinadas longitudinales de refuerzo del pedestal
            g.beam((cx, yh - 0.62, 3.84), (cx, yh - 0.30, zh + 0.18), 0.14, 0.16, m_blk)
            g.beam((cx, yh + 0.62, 3.84), (cx, yh + 0.30, zh + 0.18), 0.14, 0.16, m_blk)
        # Bulón horizontal principal de acero mecanizado (EJE DE BASCULACIÓN X!)
        g.cyl((px, yh, zh), 0.18, 1.14, 'X', m_stl, segs=20, smooth=True)
        # Tapas de retención con tornillos en ambos extremos del bulón
        for dx_cap in (-0.58, 0.58):
            g.cyl((px + dx_cap, yh, zh), 0.23, 0.05, 'X', m_blk, segs=16)

    # --- CAPA 5: Topes Frontales de Asiento Horizontal (Z = 3.72 -> 4.05 m) ---
    # Cuando la horquilla bascula a 90° horizontal, su viga curva inferior apoya sólidamente aquí!
    for side in (-1, 1):
        sx = side * 3.35
        g.box(sx - 0.48, sx + 0.48, -1.35, -0.35, 3.72, 3.98, m_blk)
        g.box(sx - 0.42, sx + 0.42, -1.28, -0.42, 3.98, 4.06, m_pad)
    # Tope central bajo la panza del arco
    g.box(-0.95, 0.95, -1.15, -0.25, 3.72, 3.96, m_blk)
    g.box(-0.85, 0.85, -1.08, -0.32, 3.96, 4.04, m_pad)

    return g.to_mesh("AFT_Breakover_Fixed_Base_Mesh")


def build_aft_breakover_tilting_frame_mesh(M):
    """
    Construye la horquilla basculante real `BOOSTER HORIZONTAL AFT FRAME` (PN 02093000-501).
    Se modela primero en coordenadas de la pose HORIZONTAL (respecto al origen de la bisagra
    H = (0, AFT_HINGE_LOCAL_Y, AFT_HINGE_Z)), y al final se rota -90° alrededor de X para
    guardarla en el espacio local de `AFT_Breakover_Hinge_Pivot`:
      -> Cuando `AFT_Breakover_Hinge_Pivot.rotation_euler.x == 0°`:  POSE VERTICAL (apoyada sobre zapatas en Z=1.60 m!)
      -> Cuando `AFT_Breakover_Hinge_Pivot.rotation_euler.x == 90°`: POSE HORIZONTAL (sujetando la base del Booster en Z_axis=9.05 m!)

    Sistema de coordenadas en pose HORIZONTAL (antes de rotar -90°):
      - Origen (0, 0, 0) = eje de bisagra H (mundo: X=28.0, Y=32.65, Z=4.15)
      - Plano del collar base del Booster (`Bare_BA_OLM_Bottom_Collar`): dy = -0.35 m
      - Eje central del Booster horizontal: dz = +4.90 m (Z = 4.15 + 4.90 = 9.05 m), R = 4.50 m
      - Borde inferior del Booster horizontal: dz = +0.40 m (Z = 4.55 m)
      - Patas traseras de modo vertical: dy = +2.55 m (al rotar -90°, dz' = -2.55 -> Z = 4.15 - 2.55 = 1.60 m!)
    """
    g = MB(M["cradle_black"])
    m_blk = M["cradle_black"]
    m_stl = M["cradle_steel"]
    m_brs = M["cradle_brass"]
    m_pad = M["cradle_pad"]
    m_wht = M["cradle_white"]
    m_org = M["cradle_orange"]
    m_hos = M["cradle_hose"]

    # Coordenadas relativas a la bisagra H en pose HORIZONTAL (90°):
    dy_base = AFT_BASE_LOCAL_Y - AFT_HINGE_LOCAL_Y  # -0.35 m (collar AFT del Booster)
    dz_axis = BOOSTER_AXIS_Z - AFT_HINGE_Z          # +4.90 m (centro del cilindro Ø 9.0 m)
    r_in = 4.52                                      # radio interior con 2 cm de holgura de goma

    # --- 1) CUNA CURVA INFERIOR BAJO LA FALDA AFT (-48° a +48° alrededor del eje Booster) ---
    # En plano X-Z, situada en dy ∈ [dy_base - 0.65, dy_base + 0.55] = [-1.00, +0.20]
    y_cradle_f = dy_base - 0.62   # -0.97 m (hacia el cuerpo del Booster)
    y_cradle_b = dy_base + 0.42   # +0.07 m (justo por delante del eje de bisagra)
    y_cradle_mid = 0.5 * (y_cradle_f + y_cradle_b)
    cradle_dy = y_cradle_b - y_cradle_f
    web_hy = 0.10

    n_seg = 18
    thetas = [-math.radians(48.0) + i * math.radians(96.0) / n_seg for i in range(n_seg + 1)]
    in_pts = [(r_in * math.sin(th), dz_axis - r_in * math.cos(th)) for th in thetas]
    out_pts = []
    for th in thetas:
        r_out = r_in + 0.52 + 0.20 * (abs(math.degrees(th)) / 48.0) ** 1.5
        out_pts.append((r_out * math.sin(th), max(-0.10, dz_axis - r_out * math.cos(th))))

    for i in range(n_seg):
        g.extrude_xz_polygon([in_pts[i], in_pts[i + 1], out_pts[i + 1], out_pts[i]],
                             y_cradle_mid - web_hy, y_cradle_mid + web_hy, m_blk)
        # Ala interior metálica + almohadilla elastomérica negra contra el collar del Booster
        g.beam((in_pts[i][0], y_cradle_mid, in_pts[i][1]),
               (in_pts[i + 1][0], y_cradle_mid, in_pts[i + 1][1]), cradle_dy, 0.09, m_blk)
        t0, t1 = thetas[i], thetas[i + 1]
        rp = r_in - 0.03
        g.beam((rp * math.sin(t0), y_cradle_mid, dz_axis - rp * math.cos(t0)),
               (rp * math.sin(t1), y_cradle_mid, dz_axis - rp * math.cos(t1)), cradle_dy * 0.85, 0.055, m_pad)
        # Ala exterior
        g.beam((out_pts[i][0], y_cradle_mid, out_pts[i][1]),
               (out_pts[i + 1][0], y_cradle_mid, out_pts[i + 1][1]), cradle_dy, 0.10, m_blk)
        # Costillas radiales cada 2 segmentos
        if i % 2 == 0:
            for sy in (-1, 1):
                ym = y_cradle_mid + sy * (web_hy + (cradle_dy * 0.5 - web_hy) * 0.5)
                g.beam((in_pts[i][0], ym, in_pts[i][1]), (out_pts[i][0], ym, out_pts[i][1]),
                       cradle_dy * 0.5 - web_hy, 0.06, m_blk)

    # Placa plana de asiento inferior (contacta los topes frontales en Z = 4.05 m -> dz = -0.10 m)
    g.box(-4.20, 4.20, -1.05, 0.15, -0.11, 0.05, m_blk)

    # --- 2) VIGA EN CELOSÍA TRANSVERSAL INFERIOR (WARREN TRUSS visible en modo vertical!) ---
    # Conecta ambos brazos principales a la altura de la bisagra / panza inferior
    g.box(-4.55, 4.55, -0.15, 0.25, -0.12, 0.20, m_blk)
    # Diagonales Warren truss bajo la panza del arco hacia las placas traseras (en dy = +0.25..+1.15)
    g.box(-4.95, 4.95, 0.85, 1.15, 0.25, 0.52, m_blk)
    truss_xs = [-4.40, -2.90, -1.45, 0.0, 1.45, 2.90, 4.40]
    for i in range(len(truss_xs) - 1):
        xa, xb = truss_xs[i], truss_xs[i + 1]
        g.beam((xa, 0.05, 0.05), (xb, 1.00, 0.38), 0.14, 0.14, m_blk)
        g.beam((xb, 0.05, 0.05), (xa, 1.00, 0.38), 0.14, 0.14, m_blk)

    # --- 3) DOS GRANDES BRAZOS LATERALES EN HORQUILLA INCLINADOS (`BOOSTER HORIZONTAL AFT FRAME`) ---
    # Fiel al milímetro a Starship Gazer #05/#06, B.M.Builders #04 y foto WAI/Jordan Guidry:
    #   - Parten del cubo de bisagra en X = ±4.55 m, dy = 0.0, dz = 0.0
    #   - Suben inclinados hacia afuera hasta X = ±5.35 m, dz = +5.45 m (Z = 9.60 m), inclinados
    #     ligeramente hacia adelante (-Y) en la parte superior para abrazar el anillo base del Booster.
    for side in (-1, 1):
        # 3.1 Cubo / horquilla inferior que envuelve el bulón de bisagra en (side*4.55, 0, 0)
        g.box(side * 4.55 - 0.24, side * 4.55 + 0.24, -0.45, 0.45, -0.35, 0.45, m_blk)
        g.cyl((side * 4.55, 0.0, 0.0), 0.34, 0.48, 'X', m_blk, segs=20, smooth=True)
        g.cyl((side * 4.55, 0.0, 0.0), 0.20, 0.54, 'X', m_stl, segs=16, smooth=True)

        # 3.2 Gran brazo principal cajón inclinado (sección cajón gruesa ~0.72 m ancho X x 0.92 m fondo Y)
        # De la base (X=±4.55, Y=+0.05, Z=+0.25) hasta cabeza superior (X=±5.35, Y=-0.28, Z=+5.45)
        p_bot = Vector((side * 4.55,  0.05, 0.20))
        p_mid = Vector((side * 4.98, -0.10, 2.80))
        p_top = Vector((side * 5.36, -0.25, 5.45))

        # Segmento inferior más ancho (hombro estructural con cartelas) + segmento superior estilizado
        g.beam(p_bot, p_mid, 0.72, 1.05, m_blk)
        g.beam(p_mid, p_top, 0.64, 0.88, m_blk)

        # Reborde/alas laterales sobresaliendo del cajón para definir el perfil en I/cajón real
        for dy_flange in (-0.48, 0.46):
            g.beam((side * 4.55, 0.05 + dy_flange, 0.20), (side * 5.36, -0.25 + dy_flange, 5.45), 0.74, 0.08, m_blk)

        # Hombro/cartela interior conectando el brazo principal con el extremo de la cuna curva inferior
        shoulder_pts = [
            (side * 3.35, 0.05),
            (side * 4.65, 0.05),
            (side * 4.95, 2.05),
            (side * 4.15, 2.05),
        ]
        if side < 0:
            shoulder_pts.reverse()
        g.extrude_xz_polygon(shoulder_pts, -0.78, 0.30, m_blk)

        # 3.3 MORDAZA / MUÑÓN SUPERIOR A LAS 3 Y 9 EN PUNTO (dz = dz_axis = +4.90 m, Z = 9.05 m!)
        # Agarra directamente el perímetro exterior del collar base del Booster (X = ±4.50 m, dy = dy_base = -0.35 m)
        z_cl = dz_axis  # +4.90 m
        # Cabezal superior tipo horquilla alcanzando desde X = ±5.36 hasta X = ±4.44 m
        g.box(min(side * 4.46, side * 5.58), max(side * 4.46, side * 5.58), dy_base - 0.42, dy_base + 0.48, z_cl - 0.34, z_cl + 0.44, m_blk)
        # Placa superior de remate de la torre lateral (dz = +5.34..+5.56)
        g.box(min(side * 4.88, side * 5.65), max(side * 4.88, side * 5.65), dy_base - 0.48, dy_base + 0.56, z_cl + 0.36, z_cl + 0.56, m_blk)
        # Mordaza/eje trunnion de acero dorado/mecanizado entrando en el borde del Booster (muy visible en foto Jordan Guidry!)
        g.cyl((side * 4.68, dy_base, z_cl), 0.24, 0.62, 'X', m_brs, segs=18, smooth=True)
        g.box(min(side * 4.42, side * 4.78), max(side * 4.42, side * 4.78), dy_base - 0.36, dy_base + 0.32, z_cl - 0.26, z_cl + 0.26, m_brs)
        # Abrazadera curva abrazando el collar AFT del Booster (±12° alrededor de 3h/9h)
        for k_ang in (-10.0, -5.0, 0.0, 5.0, 10.0):
            aa = math.radians(k_ang)
            cx = side * 4.54 * math.cos(aa)
            cz = z_cl + 4.54 * math.sin(aa)
            g.box(cx - 0.12, cx + 0.12, dy_base - 0.55, dy_base + 0.12, cz - 0.14, cz + 0.14, m_blk)
        # Perno/actuador exterior sobresaliendo hacia afuera en X = ±5.58 -> ±5.92 m (visible en foto Jordan Guidry!)
        g.cyl((side * 5.74, dy_base + 0.05, z_cl + 0.10), 0.12, 0.42, 'X', m_stl, segs=14, smooth=True)
        g.box(min(side * 5.55, side * 5.88), max(side * 5.55, side * 5.88), dy_base - 0.14, dy_base + 0.24, z_cl - 0.06, z_cl + 0.26, m_blk)
        # Grillete de izado naranja cerca de la cabeza superior
        g.cyl((side * 5.45, dy_base - 0.46, z_cl + 0.25), 0.075, 0.16, 'Y', m_org, segs=10)

        # 3.4 MORDAZAS SECUNDARIAS INFERIORES A LAS 5 Y 7 EN PUNTO (sujetando la base inferior del Booster!)
        ang_low = math.radians(38.0)
        lx = side * 4.56 * math.sin(ang_low)
        lz = dz_axis - 4.56 * math.cos(ang_low)  # ~+1.31 m (Z ≈ 5.46 m)
        g.box(lx - 0.28, lx + 0.28, dy_base - 0.48, dy_base + 0.35, lz - 0.24, lz + 0.24, m_blk)
        g.cyl((lx, dy_base - 0.08, lz), 0.14, 0.52, 'Y', m_stl, segs=14, smooth=True)

        # 3.5 CELOSÍA TRASERA DE PATAS DE APOYO EN MODO VERTICAL (¡SILUETA ICÓNICA DE STARSHIP GAZER #05/#06!)
        # En pose horizontal (90°), sobresale hacia atrás (+Y) hasta dy = +2.55 m desde la bisagra.
        # Al rotar -90° a modo vertical (0°):
        #   - Pata inferior (dy = +2.55, dz = +0.45) -> aterriza en Y_loc = yh + 0.45 (+0.70 m), Z = 4.15 - 2.55 = 1.60 m!
        #   - Pata superior (dy = +2.55, dz = +3.65) -> aterriza en Y_loc = yh + 3.65 (+3.90 m), Z = 4.15 - 2.55 = 1.60 m!
        tx = side * 5.05
        dy_foot = 2.55
        dz_low = 0.45
        dz_hi = 3.65

        # Viga horizontal trasera inferior (conecta base brazo -> zapata trasera inferior)
        g.beam((side * 4.62, 0.25, dz_low), (tx, dy_foot, dz_low), 0.26, 0.30, m_blk)
        # Zapata cuadrada plana de apoyo vertical inferior (perpendicular a Y en horizontal -> horizontal en vertical!)
        g.box(tx - 0.24, tx + 0.24, dy_foot - 0.08, dy_foot + 0.02, dz_low - 0.24, dz_low + 0.24, m_blk)
        g.box(tx - 0.22, tx + 0.22, dy_foot + 0.00, dy_foot + 0.04, dz_low - 0.22, dz_low + 0.22, m_stl)

        # Viga horizontal trasera superior (conecta zona superior brazo -> zapata trasera superior)
        g.beam((side * 5.15, -0.05, dz_hi), (tx, dy_foot, dz_hi), 0.26, 0.32, m_blk)
        # Zapata cuadrada plana de apoyo vertical superior
        g.box(tx - 0.24, tx + 0.24, dy_foot - 0.08, dy_foot + 0.02, dz_hi - 0.24, dz_hi + 0.24, m_blk)
        g.box(tx - 0.22, tx + 0.22, dy_foot + 0.00, dy_foot + 0.04, dz_hi - 0.22, dz_hi + 0.22, m_stl)

        # Tirante superior diagonal desde la cabeza del brazo (dz = +5.15) hasta la columna trasera superior!
        # (Forma la característica cartela superior triangular visible en Starship Gazer #05/#06 y foto Jordan Guidry!)
        g.beam((side * 5.34, 0.05, 5.18), (tx, dy_foot - 0.15, dz_hi + 0.12), 0.24, 0.28, m_blk)
        g.beam((side * 5.34, 0.10, 4.95), (tx, dy_foot - 0.85, dz_hi + 0.10), 0.18, 0.22, m_blk)

        # Columna vertical trasera de la celosía conectando pata inferior y superior (en dy = +1.85)
        dy_col = 1.88
        g.beam((tx, dy_col, dz_low), (tx, dy_col, dz_hi + 0.12), 0.22, 0.24, m_blk)
        # Arriostramiento en K/X dentro del bastidor trasero (exacto a foto Jordan Guidry y Starship Gazer!)
        dz_mid_truss = 0.5 * (dz_low + dz_hi)
        g.beam((side * 4.88, 0.28, dz_mid_truss), (tx, dy_col, dz_hi - 0.08), 0.16, 0.18, m_blk)
        g.beam((side * 4.88, 0.28, dz_mid_truss), (tx, dy_col, dz_low + 0.08), 0.16, 0.18, m_blk)
        g.beam((side * 4.78, 0.30, dz_low + 0.15), (tx, dy_col, dz_mid_truss), 0.14, 0.16, m_blk)

        # Placa de especificaciones blanca rasante sobre la cara exterior inclinada del brazo principal
        g.beam((side * 5.26, -0.04, 2.35), (side * 5.42, -0.11, 3.65), 0.03, 0.34, m_wht)

    # Rotar toda la malla -90° alrededor de X (en torno al origen de la bisagra H = (0,0,0))
    # de modo que en el espacio local de `AFT_Breakover_Hinge_Pivot`:
    #   - rot_x = 0°   -> POSE VERTICAL (zapatas traseras en Z = 1.60 m!)
    #   - rot_x = +90° -> POSE HORIZONTAL (sujetando la base del Booster en Z_axis = 9.05 m!)
    g.transform(Matrix.Rotation(-math.pi * 0.5, 4, 'X'))
    return g.to_mesh("Booster_Horizontal_AFT_Frame_02093000_Mesh")


# ==============================================================================
# 5. ENSAMBLAJE DE LAS DOS UNIDADES (`FWD` Y `AFT`)
# ==============================================================================

def spawn_fwd_cradle_unit(loc, rot_z, parent, col, shared_spmt_meshes, M):
    """Crea la unidad delantera [SPMT + Cuna Semicircular FWD] con rótulos FWD (-Y) y AFT (+Y)."""
    root_u = bpy.data.objects.new("SPMT_Cradle_FWD_Root", None)
    root_u.empty_display_type = 'ARROWS'
    root_u.empty_display_size = 2.5
    root_u.location = loc
    root_u.rotation_euler = (0.0, 0.0, rot_z)
    root_u.parent = parent
    col.objects.link(root_u)

    attach_spmt_unit("SPMT_FWD", root_u, col, shared_spmt_meshes)

    cradle_me = build_fwd_cradle_mesh(M)
    cradle_ob = bpy.data.objects.new("Booster_Horizontal_Cradle_FWD", cradle_me)
    cradle_ob.location = (0.0, 0.0, 0.0)
    cradle_ob.parent = root_u
    col.objects.link(cradle_ob)

    # Rótulos fieles a fotos reales: `FWD` mirando a proa (-Y), `AFT` mirando a popa (+Y)
    txt_fwd = create_text_mesh("Cradle_Label_FWD_Mesh", "FWD", 0.44, M["cradle_white"], extrude=0.014)
    txt_aft = create_text_mesh("Cradle_Label_FWD_BackAFT_Mesh", "AFT", 0.44, M["cradle_white"], extrude=0.014)
    for suf, me_t, y_pos, rz in (("Front", txt_fwd, -0.64, 0.0), ("Back", txt_aft, 0.64, math.pi)):
        tob = bpy.data.objects.new(f"Cradle_Label_FWD_{suf}", me_t)
        tob.location = (0.0, y_pos, 3.19)
        tob.rotation_euler = (math.pi * 0.5, 0.0, rz)
        tob.parent = cradle_ob
        col.objects.link(tob)

    return root_u


def spawn_aft_breakover_unit(loc, rot_z, parent, col, shared_spmt_meshes, M, initial_tilt_deg=90.0):
    """
    Crea la unidad trasera real [SPMT + Bastidor Fijo Inferior + Pivote Basculante +
    Horquilla BOOSTER HORIZONTAL AFT FRAME (PN 02093000-501)].
    `initial_tilt_deg = 90.0` deja la horquilla en pose horizontal; `0.0` en pose vertical.
    """
    root_u = bpy.data.objects.new("SPMT_Cradle_AFT_Root", None)
    root_u.empty_display_type = 'ARROWS'
    root_u.empty_display_size = 2.5
    root_u.location = loc
    root_u.rotation_euler = (0.0, 0.0, rot_z)
    root_u.parent = parent
    col.objects.link(root_u)

    # 1) Duplicado exacto del SPMT 3x6A (mallas compartidas)
    attach_spmt_unit("SPMT_AFT", root_u, col, shared_spmt_meshes)

    # 2) Bastidor fijo inferior sobre el SPMT (no bascula)
    base_me = build_aft_breakover_fixed_base_mesh(M)
    base_ob = bpy.data.objects.new("AFT_Breakover_Fixed_Base", base_me)
    base_ob.location = (0.0, 0.0, 0.0)
    base_ob.parent = root_u
    col.objects.link(base_ob)

    # Rótulos `AFT` blancos en ambos costados laterales de la caja principal (foto B.M.Builders #12!)
    txt_aft = create_text_mesh("AFT_Base_Label_Mesh", "AFT", 0.42, M["cradle_white"], extrude=0.014)
    for suf, x_pos, rz in (("L", -4.55, -math.pi * 0.5), ("R", 4.55, math.pi * 0.5)):
        tob = bpy.data.objects.new(f"AFT_Base_Label_{suf}", txt_aft)
        tob.location = (x_pos, -0.15, 3.24)
        tob.rotation_euler = (math.pi * 0.5, 0.0, rz)
        tob.parent = base_ob
        col.objects.link(tob)

    # 3) Pivote articulado de basculación (`AFT_Breakover_Hinge_Pivot`) en (0.0, +0.25, 4.15)
    hinge = bpy.data.objects.new("AFT_Breakover_Hinge_Pivot", None)
    hinge.empty_display_type = 'ARROWS'
    hinge.empty_display_size = 2.0
    hinge.location = (0.0, AFT_HINGE_LOCAL_Y, AFT_HINGE_Z)
    hinge.rotation_euler = (math.radians(initial_tilt_deg), 0.0, 0.0)
    hinge.parent = root_u
    col.objects.link(hinge)

    # 4) Horquilla basculante `BOOSTER HORIZONTAL AFT FRAME (PN 02093000-501)`
    frame_me = build_aft_breakover_tilting_frame_mesh(M)
    frame_ob = bpy.data.objects.new("Booster_Horizontal_AFT_Frame_02093000", frame_me)
    frame_ob.location = (0.0, 0.0, 0.0)
    frame_ob.parent = hinge
    col.objects.link(frame_ob)

    return root_u, hinge


# ==============================================================================
# 6. INTEGRACIÓN EN `gigabay.blend` (CORREDOR ESTE + BOOSTER ASENTADO)
# ==============================================================================

def ensure_adapter_extended_idempotent():
    """
    Asegura de forma idempotente que las eslingas inferiores del adaptador tengan
    `Booster_Trunnion_Attach_Point.location.z = -12.00 m` (holgura limpia de +1.00 m
    entre el HSR vertical y el balancín blanco en modo vertical 0°).
    """
    adapter_root = bpy.data.objects.get("Crane_Spreader_Adapter_Root")
    attach_pt = bpy.data.objects.get("Booster_Trunnion_Attach_Point")
    if not adapter_root or not attach_pt:
        return False

    if abs(attach_pt.location.z - (-12.00)) < 0.05:
        return False  # Ya alargadas previamente

    dz_extra = -12.00 - attach_pt.location.z  # típicamente -1.50 m
    attach_pt.location = (0.0, 0.0, -12.00)
    for obj in list(adapter_root.children):
        if "Sling_Lower_" in obj.name and obj.type == 'MESH':
            me = obj.data
            for v in me.vertices:
                if v.co.z < -5.2:
                    v.co.z += dz_extra
            me.update()
    print(f"[ADAPTER] Extended lower slings by {dz_extra:+.2f} m -> attach_pt Z = -12.00 m")
    return True


def add_to_gigabay():
    giga_path = r"D:\YoutubeElProximoFrameworkEnElEspacio\Noticias\SpaceX\Soporte\SimuladorStarship\Blender\starbase\gigabay.blend"
    if bpy.data.filepath != giga_path:
        bpy.ops.wm.open_mainfile(filepath=giga_path)

    root = bpy.data.objects["gigabay_Root"]

    # 1) Limpiar colección previa `09_SPMT_Horizontal_Cradles` y mallas huérfanas
    old = bpy.data.collections.get("09_SPMT_Horizontal_Cradles")
    if old:
        for o in list(old.all_objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(old)
    for me in list(bpy.data.meshes):
        if (
            me.name.startswith("SPMT_HC_")
            or me.name.startswith("Booster_Horizontal_Cradle_")
            or me.name.startswith("Booster_Horizontal_AFT_Frame_")
            or me.name.startswith("AFT_Breakover_")
            or me.name.startswith("Cradle_Label_")
            or me.name.startswith("AFT_Base_Label_")
        ) and me.users == 0:
            bpy.data.meshes.remove(me)

    col = bpy.data.collections.new("09_SPMT_Horizontal_Cradles")
    bpy.context.scene.collection.children.link(col)

    M = build_materials()
    shared_spmt = create_spmt_shared_meshes(M)

    # 2) Colocar ambas unidades en el CORREDOR ESTE (X = +28.0 m) bajo el Booster horizontal:
    #    - FWD en (28.0, -20.0, 0.0)
    #    - AFT en (28.0, +32.40, 0.0) con bisagra en (28.0, +32.65, 4.15) a 90° horizontal
    u_fwd = spawn_fwd_cradle_unit((CORRIDOR_X, FWD_SPMT_Y, 0.0), 0.0, root, col, shared_spmt, M)
    u_aft, hinge = spawn_aft_breakover_unit((CORRIDOR_X, AFT_SPMT_Y, 0.0), 0.0, root, col, shared_spmt, M, initial_tilt_deg=90.0)

    # 3) Alinear grúa Este y Booster en pose horizontal EXACTAMENTE asentada sobre FWD y AFT
    #    - Booster_Bare_Trunnion_Pivot en (28.0, -31.0, 9.05), rot_x = +90°
    #    - Base del Booster (Bare_BA_OLM_Bottom_Collar) en Y = +32.30 m (sujeta en el bastidor AFT!)
    ensure_adapter_extended_idempotent()
    bridge_e = bpy.data.objects.get("Crane_Bridge_400t_E")
    trolley_e = bpy.data.objects.get("Crane_Trolley_400t_E")
    hook_e = bpy.data.objects.get("Crane_Hook_400t_E")
    pivot = bpy.data.objects.get("Booster_Bare_Trunnion_Pivot")

    if bridge_e:
        bridge_e.location.y = BOOSTER_PIVOT_Y
    if trolley_e:
        trolley_e.location.x = 0.0
    if hook_e:
        # Z_trolley = 98.61; adapter = -2.38; attach_pt = -12.00 => HOOK_TO_PIVOT = 14.38
        # Z_hook_world = 9.05 + 14.38 = 23.43 => hook_e.location.z = 23.43 - 98.61 = -75.18
        hook_e.location.z = (BOOSTER_AXIS_Z + 14.38) - 98.61
    if pivot:
        pivot.location = (0.0, 0.0, 0.0)
        pivot.rotation_euler = (math.pi * 0.5, 0.0, 0.0)

    # Mantener abierto el portón Este (Z = 78.0 m) como estaba en gigabay.blend
    door_e = bpy.data.objects.get("Gigabay_Door_E")
    if door_e:
        door_e.location.z = 78.0

    # 4) Actualizar cámara dedicada `Cam_05_SPMT_Horizontal_Cradles` enfocando el nuevo bastidor AFT
    col_cam = bpy.data.collections.get("07_Cameras_Lights") or col
    old_c = bpy.data.objects.get("Cam_05_SPMT_Horizontal_Cradles")
    if old_c:
        bpy.data.objects.remove(old_c, do_unlink=True)
    cd = bpy.data.cameras.new("Cam_05_SPMT_Horizontal_Cradles")
    cd.lens = 28.0
    cd.clip_end = 1500.0
    cam5 = bpy.data.objects.new("Cam_05_SPMT_Horizontal_Cradles", cd)
    cam5.location = Vector((20.0, 44.0, 7.2))
    cam5.rotation_euler = (Vector((28.0, 32.3, 7.8)) - cam5.location).to_track_quat('-Z', 'Y').to_euler()
    col_cam.objects.link(cam5)

    bpy.context.scene.camera = cam5
    bpy.context.view_layer.update()

    # Verificación rápida de contacto Booster <-> AFT Frame
    if pivot:
        pw = pivot.matrix_world.translation
        aft_base_y = pw.y + 63.30
        hw = hinge.matrix_world.translation
        print(f"[SPMT_CRADLES] Booster Pivot world = {tuple(round(v, 3) for v in pw)} | Base AFT Y = {aft_base_y:.3f} m")
        print(f"[SPMT_CRADLES] AFT Hinge world     = {tuple(round(v, 3) for v in hw)} | Delta_Y = {hw.y - aft_base_y:+.3f} m")

    bpy.ops.wm.save_mainfile()
    print(f"[SPMT_CRADLES] Created FWD at {tuple(u_fwd.location)} and AFT Breakover at {tuple(u_aft.location)}")
    print(f"[SPMT_CRADLES] Collection 09_SPMT_Horizontal_Cradles: {len(col.all_objects)} objects")
    print(f"[SPMT_CRADLES] Saved -> {bpy.data.filepath}")


if __name__ == "__main__":
    add_to_gigabay()
