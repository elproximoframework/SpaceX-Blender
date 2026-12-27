# -*- coding: utf-8 -*-
"""Massey's Test Site - OBRA Y MAQUINARIA TEMPORAL EP 155 (coleccion MS_Obra_EP155).
Coleccion: MS_Obra_EP155 (hija directa de MASSEYS; desactivable con un clic).
Prefijo de objetos y materiales: MOE_

Incluye:
  1. Restos del Booster LOX Landing Tank + bastidores de la antigua jaula de cofias (072_01m21s.jpg)
  2. Zona Supercrusher #2: grua Tadano azul, carpa blanca 3x3 m y 3 elevadores JLG (011/012/014)
  3. Zona Static Fire: grua movil azul al pie de la torre y pickup blanca (005_01m41s.jpg)
  4. Parcela Triangular SE: 2 bulldozers/compactadores amarillos (006_02m04s.jpg)
  5. Expansion Este y Zanja Criogenica: cuchara bivalva naranja/gris, perforadora CFA con mastil
     abatido + jaulas de ferralla, grua sobre orugas, 2 cargadoras frontales amarillas,
     3 contenedores de obra, 2 excavadoras (naranja y amarilla) y 1 minicargadora en la zanja (015/016).
"""
import os
import math

if "MS_DIR" not in globals():
    MS_DIR = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(MS_DIR, "ms_common.py"), encoding="utf-8").read())

COLL = clear_coll("MS_Obra_EP155")
C_SRC = get_coll("MS_Obra_EP155_Fuentes", "MS_Obra_EP155")

# ------------------------------------------------------------------ MATERIALES
m_blk = mat_basic("MOE_Acero_Negro", "#1D2024", rough=0.52, metal=0.72)
m_dark = mat_basic("MOE_Goma_Oruga", "#141618", rough=0.86, metal=0.05)
m_grey = mat_basic("MOE_Gris_Maquina", "#6F767D", rough=0.44, metal=0.65)
m_inox = mat_basic("MOE_Inox", "#CDD3D8", rough=0.24, metal=0.93)
m_white = mat_basic("MOE_Blanco", "#ECEDEF", rough=0.35, metal=0.10)
m_tent = mat_basic("MOE_Carpa_Blanca", "#F2F4F6", rough=0.62, metal=0.02)
m_blue_tad = mat_basic("MOE_Azul_Tadano", "#134C9E", rough=0.36, metal=0.35)
m_blue_jlg = mat_basic("MOE_Azul_JLG", "#2265AD", rough=0.38, metal=0.30)
m_yel_cat = mat_basic("MOE_Amarillo_Obra", "#E8AD14", rough=0.38, metal=0.22)
m_org_hit = mat_basic("MOE_Naranja_Maquina", "#DF4B14", rough=0.38, metal=0.22)
m_red_jlg = mat_basic("MOE_Rojo_JLG", "#C7261D", rough=0.38, metal=0.22)
m_cream = mat_basic("MOE_Crema_Brazo", "#D9CEB4", rough=0.42, metal=0.20)
m_glass = mat_basic("MOE_Cristal_Cabina", "#18222B", rough=0.08, metal=0.15)
m_rust = mat_noisy("MOE_Acero_Oxidado", "#6A4834", "#4A3427", scale=1.2, rough=0.72, metal=0.70, bump=0.2, bump_scale=5.0)
m_grat = mat_mesh_grid("MOE_Rejilla_Grating", "#6A7076", "#35393D", period=0.06, w=0.012, rough=0.55)
m_cont_cr = mat_banded("MOE_Cont_Crema", "#D9CCB2", "#C0B296", period=0.3, width=0.1, axis='X', rough=0.55, metal=0.35)
m_cont_bl = mat_banded("MOE_Cont_GrisAzul", "#5F788C", "#495F70", period=0.3, width=0.1, axis='X', rough=0.55, metal=0.40)
m_cont_or = mat_banded("MOE_Cont_Naranja", "#D97F1E", "#B56614", period=0.3, width=0.1, axis='X', rough=0.52, metal=0.35)

MATS = [
    m_blk, m_dark, m_grey, m_inox, m_white, m_tent, m_blue_tad, m_blue_jlg,
    m_yel_cat, m_org_hit, m_red_jlg, m_cream, m_glass, m_rust, m_grat,
]
(BK, TR, GY, IX, WH, TN, BT, BJ, YE, OR, RD, CR, GL, RS, GR) = range(15)


class MB:
    def __init__(self):
        self.bm = bmesh.new()

    def put(self, mi, fn, *a, **kw):
        before = set(self.bm.faces)
        fn(self.bm, *a, **kw)
        for f in self.bm.faces:
            if f not in before:
                f.material_index = mi

    def obj(self, name, coll, loc=(0, 0, 0), rot_z=0.0, hidden=False):
        ob = mesh_from_bm(name, self.bm, coll, MATS)
        ob.location = loc
        ob.rotation_euler = (0.0, 0.0, rot_z)
        if hidden:
            ob.hide_viewport = True
            ob.hide_render = True
        return ob


def _add_tracks(mb, length, span_x, track_w=0.65, track_h=0.85):
    """Par de orugas con rodillos extremos y viga puente central."""
    z_c = track_h * 0.5
    r_w = track_h * 0.48
    hl = max(0.3, length * 0.5 - r_w)
    for sx in (-1, 1):
        cx = sx * span_x * 0.5
        mb.put(TR, bm_box, (cx, 0.0, z_c), (track_w, 2.0 * hl, track_h * 0.92))
        for sy in (-hl, hl):
            mb.put(TR, bm_cyl, (cx, sy, z_c), r_w, track_w, 'X', 12)
        mb.put(BK, bm_box, (cx, 0.0, z_c), (track_w * 1.04, 1.5 * hl, track_h * 0.28))
    mb.put(BK, bm_box, (0.0, 0.0, z_c + 0.12), (span_x, length * 0.36, 0.36))


def _add_wheels_4(mb, wheelbase, track_w, r_w=0.52, w_t=0.38):
    """Cuatro neumaticos + ejes (x = transversal, y = longitudinal)."""
    hx = track_w * 0.5
    hy = wheelbase * 0.5
    for sy in (-hy, hy):
        mb.put(BK, bm_cyl_dir, (-hx, sy, r_w), (hx, sy, r_w), 0.10, 8)
        for sx in (-hx, hx):
            mb.put(TR, bm_cyl, (sx, sy, r_w), r_w, w_t, 'X', 14)
            mb.put(GY, bm_cyl, (sx, sy, r_w), r_w * 0.52, w_t + 0.03, 'X', 10)


def _add_lattice_boom(mb, p0, p1, w=0.85, mi=BK):
    """Pluma en celosia cuadrada entre p0 y p1."""
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    L = d.length
    if L < 0.2:
        return
    u = d.normalized()
    ref = Vector((0, 0, 1)) if abs(u.z) < 0.9 else Vector((1, 0, 0))
    rx = u.cross(ref).normalized() * (w * 0.5)
    ry = rx.cross(u).normalized() * (w * 0.5)
    c4 = [rx + ry, -rx + ry, -rx - ry, rx - ry]
    for c in c4:
        mb.put(mi, bm_beam, p0 + c, p1 + c, 0.07)
    n_bays = max(3, int(L / 1.4))
    for i in range(n_bays):
        f0, f1 = i / n_bays, (i + 1) / n_bays
        q0, q1 = p0.lerp(p1, f0), p0.lerp(p1, f1)
        for k in range(4):
            c_a, c_b = c4[k], c4[(k + 1) % 4]
            mb.put(mi, bm_beam, q0 + c_a, q1 + c_b, 0.04)
            mb.put(mi, bm_beam, q0 + c_a, q0 + c_b, 0.04)


# ======================================================================================
# 1. RESTOS DEL BOOSTER LOX LANDING TANK + BASTIDORES JAULA DE COFIAS (072_01m21s.jpg)
# ======================================================================================
def build_booster_lox_tank_wreckage():
    base = Vector((-14.5, -135.0, -0.05))
    rot_m = Matrix.Rotation(math.radians(32.0), 3, 'Z')
    mb = MB()

    def P(x, y, z):
        return base + rot_m @ Vector((x, y, z))

    # Bastidor metalico de la antigua jaula de cofias (plataforma con rejilla, vigas y tuberias)
    mb.put(BK, bm_box, P(0.0, 0.0, 0.35), (11.5, 8.2, 0.70), rot_m)
    mb.put(GR, bm_box, P(0.0, 0.0, 0.72), (11.2, 7.9, 0.06), rot_m)
    for sx in (-5.4, 0.0, 5.4):
        for sy in (-3.8, 0.0, 3.8):
            mb.put(BK, bm_box, P(sx, sy, 1.35), (0.24, 0.24, 1.30), rot_m)
    # Colectores grises curvos y cajas rojas/amarillas en el lateral SE (072_01m21s.jpg)
    for py in (-1.8, 1.8):
        pts = [P(-3.8, py, 1.1), P(-1.2, py, 1.1), P(1.2, py + 0.8, 1.1), P(3.6, py + 0.8, 1.5)]
        mb.put(GY, bm_pipe, pts, 0.28, 10)
    mb.put(GY, bm_cyl, P(2.2, -1.6, 1.25), 0.75, 0.55, 'Z', 16)
    mb.put(RD, bm_box, P(4.2, -2.5, 1.05), (0.9, 0.7, 0.65), rot_m)
    mb.put(YE, bm_box, P(4.2, -1.5, 1.05), (0.8, 0.7, 0.65), rot_m)

    # Cilindro negro/inox con parches blancos tumbado sobre cunas en la cara oeste (072_01m21s.jpg)
    tc_0 = Vector((-1.4, -3.5, 2.55))
    tc_1 = Vector((-1.4, 6.2, 2.75))
    axis = (tc_1 - tc_0).normalized()
    # Cunas de apoyo bajo el tanque
    for f in (0.18, 0.78):
        cp = tc_0.lerp(tc_1, f)
        mb.put(BK, bm_box, P(cp.x, cp.y, 1.05), (3.2, 0.7, 0.70), rot_m)

    # Tramo trasero inoxidable (2.4 m), cuerpo negro central (5.8 m) y faldon acampanado (1.6 m)
    p_a = P(*tc_0)
    p_b = P(*(tc_0 + axis * 2.4))
    p_c = P(*(tc_0 + axis * 8.2))
    p_d = P(*tc_1)
    before_tank = set(mb.bm.faces)
    mb.put(IX, bm_cyl_dir, p_a, p_b, 1.78, 40)
    mb.put(BK, bm_cyl_dir, p_a - axis * 0.04, p_a + axis * 0.15, 1.48, 32)
    mb.put(BK, bm_cyl_dir, p_b, p_c, 1.80, 40)
    for f in mb.bm.faces:
        if f not in before_tank:
            f.smooth = True
    mb.put(BK, bm_cyl_dir, p_c, p_d, 1.82, 12, r2=2.32)
    # Nervios inoxidables en la garganta del faldon acampanado
    for k in range(12):
        ang = 2 * math.pi * k / 12
        rx = rot_m @ Vector((math.cos(ang), 0.0, math.sin(ang)))
        mb.put(IX, bm_beam, p_c + rx * 1.84, p_c + axis * 0.7 + rx * 2.02, 0.08)

    # Parches blancos caracteristicos sobre la cara superior y lateral del cilindro negro (072)
    for f, ang_off, sz in ((0.42, 0.15, (1.55, 1.30, 0.03)), (0.64, -0.35, (1.25, 1.10, 0.03)), (0.52, 1.35, (1.35, 1.20, 0.03))):
        cp = tc_0.lerp(tc_1, f)
        nrm_l = Vector((math.sin(ang_off), 0.0, math.cos(ang_off)))
        patch_rot = rot_m @ Matrix.Rotation(ang_off, 3, 'Y')
        mb.put(WH, bm_box, P(cp.x + nrm_l.x * 1.80, cp.y, cp.z + nrm_l.z * 1.80), sz, patch_rot)

    # Domo / fondo deformado reposando a un lado sobre la losa (072_01m21s.jpg derecha)
    dc = base + rot_m @ Vector((6.5, 5.2, 1.25))
    before_dome = set(mb.bm.faces)
    res = bmesh.ops.create_uvsphere(mb.bm, u_segments=32, v_segments=16, radius=1.85)
    for v in res['verts']:
        if v.co.z < -0.25:
            v.co.z = -0.25
        # Deformacion determinista de abolladura/aplastamiento
        a = math.atan2(v.co.y, v.co.x)
        r_xy = math.hypot(v.co.x, v.co.y)
        buckle = 0.26 * math.sin(5.0 * a + v.co.z * 2.4) + 0.18 * math.cos(3.0 * a - r_xy * 1.8)
        v.co.x *= (1.0 + 0.18 * buckle)
        v.co.y *= (0.82 - 0.12 * buckle)
        v.co.z = v.co.z * 0.72 + 0.15 * abs(buckle)
    dome_rot = rot_m @ Matrix.Rotation(math.radians(68.0), 3, 'X') @ Matrix.Rotation(math.radians(-22.0), 3, 'Z')
    bmesh.ops.transform(mb.bm, matrix=Matrix.Translation(dc) @ dome_rot.to_4x4(), verts=res['verts'])
    for f in mb.bm.faces:
        if f not in before_dome:
            f.material_index = IX
            f.smooth = True

    # Eslinga roja de izado tendida junto al tanque
    mb.put(RD, bm_cyl_dir, P(1.2, -0.5, 0.80), P(3.4, 2.8, 0.80), 0.055, 8)
    mb.obj("MOE_Booster_LOX_Tank_Restos", COLL)


# ======================================================================================
# 2. GRUAS MOVILES TADANO (SC#2 Y STATIC FIRE) + CARPA 3x3 + ELEVADORES JLG
# ======================================================================================
def build_mobile_crane(name, loc, rot_z, boom_elev_deg=38.0, boom_len=19.5, boom_mat=WH, hook_drop=6.5):
    """Grua movil todo terreno (Tadano azul) con estabilizadores extendidos y pluma telescopica."""
    mb = MB()
    # Chasis portador 4 ejes negro + 8 ruedas + 4 estabilizadores extendidos
    mb.put(BK, bm_box, (0.0, 0.0, 1.05), (2.8, 11.4, 0.75))
    mb.put(WH, bm_box, (0.0, 4.9, 1.75), (2.5, 1.6, 1.25))     # cabina de conduccion frontal
    mb.put(GL, bm_box, (0.0, 5.72, 1.90), (2.2, 0.08, 0.75))
    for sy in (-4.4, -1.6, 1.6, 4.0):
        mb.put(BK, bm_cyl_dir, (-1.35, sy, 0.62), (1.35, sy, 0.62), 0.12, 8)
        for sx in (-1.35, 1.35):
            mb.put(TR, bm_cyl, (sx, sy, 0.62), 0.60, 0.42, 'X', 14)
            mb.put(GY, bm_cyl, (sx, sy, 0.62), 0.30, 0.45, 'X', 10)
    for sy in (-3.2, 3.0):
        mb.put(BK, bm_beam, (-3.6, sy, 0.85), (3.6, sy, 0.85), 0.24)
        for sx in (-3.6, 3.6):
            mb.put(BK, bm_cyl_dir, (sx, sy, 0.85), (sx, sy, 0.08), 0.14, 8)
            mb.put(YE, bm_cyl, (sx, sy, 0.06), 0.62, 0.12, 'Z', 16)
            mb.put(BK, bm_cyl, (sx, sy, 0.13), 0.46, 0.04, 'Z', 14)

    # Torretas azules, contrapeso, cabina operador blanca, pluma telescopica y gancho
    mb.put(BT, bm_box, (0.0, -0.8, 2.25), (2.7, 5.2, 1.50))
    mb.put(BT, bm_box, (0.0, -3.9, 2.35), (2.9, 1.4, 1.70))     # contrapeso trasero
    mb.put(WH, bm_box, (1.15, 0.9, 2.35), (0.95, 1.75, 1.45))   # cabina gruista blanca
    mb.put(GL, bm_box, (1.15, 1.80, 2.45), (0.80, 0.08, 1.00))

    piv = Vector((0.0, -1.6, 2.85))
    el = math.radians(boom_elev_deg)
    bdir = Vector((0.0, math.cos(el), math.sin(el)))
    # 3 tramos telescopicos
    p_mid1 = piv + bdir * (boom_len * 0.42)
    p_mid2 = piv + bdir * (boom_len * 0.74)
    p_tip = piv + bdir * boom_len
    mb.put(BT, bm_cyl_dir, piv, p_mid1, 0.52, 8)
    mb.put(boom_mat, bm_cyl_dir, p_mid1, p_mid2, 0.42, 8)
    mb.put(boom_mat, bm_cyl_dir, p_mid2, p_tip, 0.34, 8)
    mb.put(WH, bm_box, p_tip, (0.75, 0.95, 0.75), Matrix.Rotation(el, 3, 'X'))
    # Piston hidraulico de elevacion
    mb.put(BK, bm_cyl_dir, (0.0, 0.4, 1.95), piv + bdir * (boom_len * 0.25), 0.18, 10)
    # Celosia auxiliar plegada lateralmente (014_03m49s.jpg)
    _add_lattice_boom(mb, piv + Vector((-0.7, 0.2, 0.2)), piv + bdir * 8.0 + Vector((-0.7, 0.2, 0.2)), w=0.55, mi=BT)

    if hook_drop > 0.2:
        hook_p = p_tip - Vector((0.0, 0.0, hook_drop))
        for dx in (-0.12, 0.12):
            mb.put(BK, bm_cyl_dir, p_tip + Vector((dx, 0, -0.2)), hook_p + Vector((dx, 0, 0.3)), 0.025, 6)
        mb.put(BT, bm_box, hook_p, (0.50, 0.35, 0.65))
        mb.put(RD, bm_cyl_dir, hook_p - Vector((0, 0, 0.35)), hook_p - Vector((0.5, 0, 2.2)), 0.03, 6)
        mb.put(RD, bm_cyl_dir, hook_p - Vector((0, 0, 0.35)), hook_p - Vector((-0.5, 0, 2.2)), 0.03, 6)

    mb.obj(name, COLL, loc=loc, rot_z=rot_z)


def build_popup_tent(name, loc, size=3.0):
    mb = MB()
    h = 2.25
    hs = size * 0.5
    for sx in (-hs, hs):
        for sy in (-hs, hs):
            mb.put(GY, bm_cyl_dir, (sx, sy, 0.0), (sx, sy, h), 0.035, 6)
    pts_eave = [(-hs, -hs, h), (hs, -hs, h), (hs, hs, h), (-hs, hs, h)]
    peak = (0.0, 0.0, h + 0.95)
    vb = [mb.bm.verts.new(p) for p in pts_eave]
    vp = mb.bm.verts.new(peak)
    before_roof = set(mb.bm.faces)
    for k in range(4):
        j = (k + 1) % 4
        mb.bm.faces.new((vb[k], vb[j], vp))
    for f in mb.bm.faces:
        if f not in before_roof:
            f.material_index = TN
    for k in range(4):
        p0, p1 = pts_eave[k], pts_eave[(k + 1) % 4]
        mid = ((p0[0] + p1[0]) * 0.5, (p0[1] + p1[1]) * 0.5, h - 0.16)
        ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
        mb.put(TN, bm_box, mid, (size, 0.04, 0.32), Matrix.Rotation(ang, 3, 'Z'))
    mb.obj(name, COLL, loc=loc)


def build_jlg_lift(name, loc, target_pt, body_mi, boom_mi):
    """Elevador telescopico JLG apuntando su pluma y cesta hacia target_pt."""
    loc = Vector(loc)
    tgt = Vector(target_pt)
    d = tgt - loc
    yaw = math.atan2(d.y, d.x) - math.pi / 2  # +Y local apunta al objetivo
    hor = math.hypot(d.x, d.y)
    dz = tgt.z - 1.55
    boom_len = max(6.0, math.hypot(hor, dz) - 0.8)
    el = math.atan2(dz, hor)

    mb = MB()
    _add_wheels_4(mb, 2.7, 2.2, r_w=0.48, w_t=0.38)
    mb.put(BK, bm_box, (0.0, 0.0, 0.62), (1.75, 3.3, 0.42))
    mb.put(body_mi, bm_box, (0.0, -0.35, 1.25), (1.85, 2.55, 0.88))
    piv = Vector((0.0, -0.6, 1.55))
    bdir = Vector((0.0, math.cos(el), math.sin(el)))
    p_mid = piv + bdir * (boom_len * 0.55)
    p_end = piv + bdir * boom_len
    mb.put(boom_mi, bm_box, (piv + p_mid) * 0.5, (0.36, (p_mid - piv).length, 0.38), Matrix.Rotation(el, 3, 'X'))
    mb.put(boom_mi, bm_box, (p_mid + p_end) * 0.5, (0.28, (p_end - p_mid).length, 0.30), Matrix.Rotation(el, 3, 'X'))
    mb.put(BK, bm_cyl_dir, (0.0, 0.5, 1.0), piv + bdir * (boom_len * 0.25), 0.09, 8)
    # Cesta de operarios al final de la pluma
    bk_c = p_end + Vector((0.0, 0.65, -0.15))
    mb.put(GY, bm_box, bk_c, (1.8, 0.95, 0.14))
    for sx in (-0.85, 0.85):
        for sy in (-0.42, 0.42):
            mb.put(GY, bm_box, bk_c + Vector((sx, sy, 0.55)), (0.05, 0.05, 1.10))
    for p0, p1 in (
        ((-0.85, -0.42), (0.85, -0.42)),
        ((0.85, -0.42), (0.85, 0.42)),
        ((0.85, 0.42), (-0.85, 0.42)),
        ((-0.85, 0.42), (-0.85, -0.42)),
    ):
        mb.put(GY, bm_beam, bk_c + Vector((p0[0], p0[1], 1.08)), bk_c + Vector((p1[0], p1[1], 1.08)), 0.04)
    mb.obj(name, COLL, loc=loc, rot_z=yaw)


# ======================================================================================
# 3. CAMIONETA PICKUP BLANCA + BULLDOZER + COMPACTADOR + MAQUINARIA EXPANSION ESTE
# ======================================================================================
def build_pickup_truck(name, loc, rot_z):
    mb = MB()
    _add_wheels_4(mb, 3.55, 1.85, r_w=0.40, w_t=0.26)
    mb.put(BK, bm_box, (0.0, 0.0, 0.46), (1.75, 5.4, 0.22))
    mb.put(WH, bm_box, (0.0, 1.75, 0.86), (1.96, 1.85, 0.65))    # capo
    mb.put(WH, bm_box, (0.0, 0.15, 1.22), (1.94, 2.15, 1.32))    # cabina doble
    mb.put(GL, bm_box, (0.0, 0.15, 1.48), (1.96, 1.82, 0.55))    # acristalamiento
    # Caja abierta trasera (bed)
    mb.put(WH, bm_box, (0.0, -1.85, 0.66), (1.94, 1.95, 0.22))
    for sx in (-0.90, 0.90):
        mb.put(WH, bm_box, (sx, -1.85, 0.98), (0.12, 1.95, 0.46))
    mb.put(WH, bm_box, (0.0, -2.78, 0.98), (1.92, 0.12, 0.46))
    mb.obj(name, COLL, loc=loc, rot_z=rot_z)


def build_bulldozer(name, loc, rot_z):
    mb = MB()
    _add_tracks(mb, 3.8, 2.1, track_w=0.58, track_h=0.82)
    mb.put(YE, bm_box, (0.0, 0.2, 1.25), (1.55, 2.7, 0.95))
    mb.put(YE, bm_box, (0.0, -0.55, 2.20), (1.45, 1.35, 1.05))
    mb.put(GL, bm_box, (0.0, -0.55, 2.25), (1.36, 1.15, 0.65))
    # Brazos laterales y hoja dozer frontal
    for sx in (-1.15, 1.15):
        mb.put(YE, bm_beam, (sx, -0.3, 0.65), (sx, 2.35, 0.55), 0.16)
    mb.put(YE, bm_box, (0.0, 2.50, 0.65), (3.4, 0.35, 1.18))
    mb.put(BK, bm_box, (0.0, 2.66, 0.15), (3.45, 0.12, 0.22))
    mb.obj(name, COLL, loc=loc, rot_z=rot_z)


def build_soil_compactor(name, loc, rot_z):
    mb = MB()
    # Eje trasero con 2 ruedas + motor/cabina
    mb.put(BK, bm_cyl_dir, (-0.95, -1.5, 0.68), (0.95, -1.5, 0.68), 0.12, 8)
    for sx in (-0.95, 0.95):
        mb.put(TR, bm_cyl, (sx, -1.5, 0.68), 0.68, 0.45, 'X', 14)
    mb.put(YE, bm_box, (0.0, -1.5, 1.45), (1.75, 2.1, 0.95))
    mb.put(YE, bm_box, (0.0, -0.8, 2.35), (1.45, 1.25, 1.0))
    mb.put(GL, bm_box, (0.0, -0.8, 2.40), (1.36, 1.05, 0.65))
    # Horquilla articulada y rodillo compactador frontal
    mb.put(YE, bm_box, (0.0, 0.4, 1.05), (1.2, 1.8, 0.35))
    mb.put(YE, bm_cyl, (0.0, 1.65, 0.72), 0.72, 2.15, 'X', 18)
    mb.put(BK, bm_box, (0.0, 1.65, 1.52), (2.35, 0.35, 0.18))
    mb.obj(name, COLL, loc=loc, rot_z=rot_z)


def build_clamshell_rig(name, loc, rot_z):
    """Maquina naranja/gris de cuchara bivalva sobre orugas para muros pantalla (015_04m03s.jpg)."""
    mb = MB()
    _add_tracks(mb, 6.2, 3.6, track_w=0.85, track_h=1.05)
    mb.put(OR, bm_box, (0.0, -0.4, 2.05), (3.1, 5.2, 1.65))
    mb.put(GY, bm_box, (0.0, -2.9, 2.10), (3.1, 1.2, 1.70))     # contrapeso gris trasero
    mb.put(WH, bm_box, (1.15, 1.4, 2.25), (0.95, 1.5, 1.40))     # cabina lateral
    mb.put(GL, bm_box, (1.15, 2.16, 2.30), (0.82, 0.08, 0.95))
    # Pluma en celosia + guia vertical de cuchara bivalva suspendida
    piv = Vector((0.0, 1.2, 2.4))
    tip = Vector((0.0, 7.6, 17.5))
    _add_lattice_boom(mb, piv, tip, w=0.95, mi=GY)
    _add_lattice_boom(mb, (0.0, -2.5, 2.85), (0.0, -2.5, 8.2), w=0.65, mi=GY)
    mb.put(BK, bm_cyl_dir, (0.0, -2.5, 8.2), tip, 0.04, 6)
    # Cuchara bivalva colgando bajo la punta
    grab = Vector((0.0, 7.6, 8.5))
    mb.put(BK, bm_cyl_dir, tip, grab + Vector((0, 0, 2.2)), 0.045, 6)
    mb.put(OR, bm_box, grab + Vector((0, 0, 1.1)), (0.85, 0.45, 2.2))
    mb.put(BK, bm_box, grab, (1.45, 0.55, 1.15))
    mb.obj(name, COLL, loc=loc, rot_z=rot_z)


def build_cfa_drill_rig(name, loc, rot_z):
    """Perforadora CFA sobre orugas con mastil abatido/replegado horizontal (015_04m03s.jpg)."""
    mb = MB()
    _add_tracks(mb, 5.4, 3.0, track_w=0.75, track_h=0.95)
    mb.put(YE, bm_box, (0.0, -0.3, 1.85), (2.7, 4.6, 1.45))
    mb.put(BK, bm_box, (0.0, -2.5, 1.90), (2.7, 1.0, 1.45))
    mb.put(GL, bm_box, (0.95, 1.1, 2.05), (0.85, 1.2, 1.35))
    # Mastil guia largo abatido casi en horizontal hacia delante (+Y) sobre soporte
    mb.put(BK, bm_box, (0.0, 2.3, 2.15), (0.95, 0.4, 0.9))
    _add_lattice_boom(mb, (0.0, -3.5, 3.25), (0.0, 8.6, 3.05), w=0.82, mi=YE)
    # Cabeza rotaria + helice de barrena continua replegada junto al mastil
    mb.put(BK, bm_box, (0.0, 4.8, 3.15), (1.05, 1.2, 1.05))
    mb.put(GY, bm_cyl_dir, (0.0, -2.5, 2.65), (0.0, 8.2, 2.50), 0.28, 12)
    mb.obj(name, COLL, loc=loc, rot_z=rot_z)


def proto_rebar_cage(name, L=9.5, r=0.52):
    """Jaula cilindrica de ferralla acopiada."""
    mb = MB()
    n_rings = 10
    for i in range(n_rings + 1):
        y = -L * 0.5 + L * i / n_rings
        for k in range(12):
            a0, a1 = 2 * math.pi * k / 12, 2 * math.pi * (k + 1) / 12
            mb.put(RS, bm_beam, (r * math.cos(a0), y, r * math.sin(a0)),
                   (r * math.cos(a1), y, r * math.sin(a1)), 0.03)
    for k in range(10):
        a = 2 * math.pi * k / 10
        mb.put(RS, bm_beam, (r * math.cos(a), -L * 0.5, r * math.sin(a)),
               (r * math.cos(a), L * 0.5, r * math.sin(a)), 0.032)
    return mb.obj(name, C_SRC, hidden=True)


def build_crawler_crane(name, loc, rot_z):
    mb = MB()
    _add_tracks(mb, 5.8, 3.4, track_w=0.80, track_h=1.0)
    mb.put(YE, bm_box, (0.0, -0.4, 1.95), (2.9, 4.8, 1.50))
    mb.put(BK, bm_box, (0.0, -2.7, 2.0), (2.9, 1.1, 1.55))
    mb.put(GL, bm_box, (1.05, 1.3, 2.15), (0.90, 1.35, 1.35))
    piv = Vector((0.0, 1.1, 2.3))
    tip = Vector((0.0, 11.5, 19.5))
    _add_lattice_boom(mb, piv, tip, w=0.88, mi=BK)
    _add_lattice_boom(mb, (0.0, -2.3, 2.8), (0.0, -2.3, 8.0), w=0.60, mi=BK)
    mb.put(BK, bm_cyl_dir, (0.0, -2.3, 8.0), tip, 0.035, 6)
    mb.put(BK, bm_cyl_dir, tip, tip - Vector((0, 0, 7.5)), 0.035, 6)
    mb.put(YE, bm_box, tip - Vector((0, 0, 7.6)), (0.45, 0.35, 0.55))
    mb.obj(name, COLL, loc=loc, rot_z=rot_z)


def proto_wheel_loader(name):
    mb = MB()
    _add_wheels_4(mb, 3.1, 2.1, r_w=0.72, w_t=0.52)
    mb.put(YE, bm_box, (0.0, -1.3, 1.55), (2.15, 2.5, 1.35))
    mb.put(BK, bm_box, (0.0, -2.55, 1.45), (2.15, 0.45, 1.15))
    mb.put(YE, bm_box, (0.0, 0.25, 2.35), (1.55, 1.45, 1.25))
    mb.put(GL, bm_box, (0.0, 0.25, 2.45), (1.46, 1.25, 0.85))
    for sx in (-0.82, 0.82):
        mb.put(YE, bm_beam, (sx, 0.4, 1.45), (sx, 2.75, 0.72), 0.16)
    mb.put(BK, bm_box, (0.0, 3.05, 0.62), (2.75, 1.15, 0.95))
    return mb.obj(name, C_SRC, hidden=True)


def build_excavator(name, loc, rot_z, body_mi):
    mb = MB()
    _add_tracks(mb, 4.4, 2.5, track_w=0.65, track_h=0.88)
    mb.put(body_mi, bm_box, (0.0, -0.3, 1.65), (2.55, 3.4, 1.15))
    mb.put(BK, bm_box, (0.0, -1.95, 1.65), (2.55, 0.55, 1.15))
    mb.put(body_mi, bm_box, (-0.75, 0.65, 2.35), (0.95, 1.45, 1.25))
    mb.put(GL, bm_box, (-0.75, 0.65, 2.42), (0.86, 1.25, 0.88))
    # Pluma articulada + brazo + cazo apuntando hacia delante (+Y)
    p0 = Vector((0.35, 0.9, 1.75))
    p1 = Vector((0.35, 3.6, 4.35))
    p2 = Vector((0.35, 5.5, 1.45))
    mb.put(body_mi, bm_beam, p0, p1, 0.34, 0.48)
    mb.put(body_mi, bm_beam, p1, p2, 0.26, 0.38)
    mb.put(BK, bm_box, p2 + Vector((0.0, 0.25, -0.45)), (1.15, 0.95, 0.90))
    mb.obj(name, COLL, loc=loc, rot_z=rot_z)


def build_skid_steer(name, loc, rot_z):
    mb = MB()
    _add_tracks(mb, 2.1, 1.42, track_w=0.36, track_h=0.52)
    mb.put(WH, bm_box, (0.0, -0.25, 1.05), (1.32, 1.85, 0.85))
    mb.put(BK, bm_box, (0.0, 0.05, 1.55), (1.15, 1.15, 0.85))
    mb.put(GL, bm_box, (0.0, 0.10, 1.60), (1.06, 0.98, 0.58))
    for sx in (-0.68, 0.68):
        mb.put(BK, bm_beam, (sx, -0.5, 1.15), (sx, 1.35, 0.45), 0.11)
    mb.put(BK, bm_box, (0.0, 1.55, 0.40), (1.68, 0.72, 0.62))
    mb.obj(name, COLL, loc=loc, rot_z=rot_z)


def proto_container(name, mat):
    bm = bmesh.new()
    bm_box(bm, (0.0, 0.0, 1.295), (6.06, 2.44, 2.59))
    o = mesh_from_bm(name, bm, C_SRC, mat)
    o.hide_viewport = True
    o.hide_render = True
    return o


# ======================================================================================
# INSTANCIACION Y COLOCACION EN LAS 5 ZONAS DEL EP 155
# ======================================================================================

# 1. Restos del Booster LOX Landing Tank (072_01m21s.jpg) al Sur junto a Tank Farm / Static Fire
build_booster_lox_tank_wreckage()

# 2. Zona Supercrusher #2 (011/012/014)
build_mobile_crane("MOE_SC2_Grua_Tadano_Azul", (59.0, 62.5, 0.0), rot_z=math.radians(-123.7),
                   boom_elev_deg=43.0, boom_len=14.5, boom_mat=WH, hook_drop=2.65)
build_popup_tent("MOE_SC2_Carpa_Blanca_3x3", (61.5, 53.8, 0.0), size=3.0)
build_jlg_lift("MOE_SC2_JLG_BlancoNegro", (85.5, 92.5, 0.0), SC_POS + Vector((3.0, 6.0, 6.2)), BK, WH)
build_jlg_lift("MOE_SC2_JLG_Azul", (88.5, 87.5, 0.0), SC_POS + Vector((7.5, 2.5, 6.2)), BJ, BJ)
build_jlg_lift("MOE_SC2_JLG_Rojo", (87.5, 80.5, 0.0), SC_POS + Vector((2.0, -4.0, 5.5)), RD, CR)

# 3. Zona Static Fire (005_01m41s.jpg): despejadas de columnas (+-8.8), escalera (+8.8..+12.0) y tanques (16.6..28.7)
build_mobile_crane("MOE_SF_Grua_Movil_Azul", MSF_OFFSET + Vector((19.8, 4.2, 0.0)), rot_z=math.radians(115.0),
                   boom_elev_deg=56.0, boom_len=16.5, boom_mat=BT, hook_drop=3.5)
build_pickup_truck("MOE_SF_Pickup_Blanca", MSF_OFFSET + Vector((-14.5, 2.0, 0.0)), rot_z=math.radians(-72.0))

# 4. Parcela Triangular SE (006_02m04s.jpg)
build_bulldozer("MOE_Triangulo_Bulldozer_01", (50.0, -124.0, -0.03), rot_z=math.radians(-78.0))
build_soil_compactor("MOE_Triangulo_Compactador_02", (54.5, -129.0, -0.03), rot_z=math.radians(-115.0))

# 5. Expansion Este y Zanja Criogenica (015_04m03s.jpg, 016_04m22s.jpg)
build_clamshell_rig("MOE_Exp_Cuchara_Bivalva", (242.0, -72.0, 0.055), rot_z=math.radians(180.0))
build_cfa_drill_rig("MOE_Exp_Perforadora_CFA", (236.0, -24.0, 0.055), rot_z=math.radians(176.0))
P_CAGE = proto_rebar_cage("MOE_Ferralla_Src", L=9.2, r=0.52)
for k, (cx, cy, cz) in enumerate(((225.2, -24.5, 0.58), (226.4, -24.5, 0.58), (227.6, -24.5, 0.58),
                                  (225.8, -24.5, 1.50), (227.0, -24.5, 1.50))):
    instance(P_CAGE, "MOE_Exp_Ferralla_%02d" % (k + 1), (cx, cy, cz), COLL, rot_z=math.radians(5.0))
build_crawler_crane("MOE_Exp_Grua_Orugas", (228.0, -48.0, 0.055), rot_z=math.radians(165.0))

P_LDR = proto_wheel_loader("MOE_Cargadora_Src")
instance(P_LDR, "MOE_Exp_Cargadora_01", (190.0, -62.0, 0.04), COLL, rot_z=math.radians(-12.0))
instance(P_LDR, "MOE_Exp_Cargadora_02", (190.0, -38.0, 0.04), COLL, rot_z=math.radians(172.0))

for nm, mat, pos, rz in (
    ("MOE_Exp_Contenedor_01", m_cont_cr, (211.0, -64.0, 0.04), 0.0),
    ("MOE_Exp_Contenedor_02", m_cont_bl, (214.0, -40.0, 0.04), math.radians(3.0)),
    ("MOE_Exp_Contenedor_03", m_cont_or, (214.0, -33.0, 0.04), math.radians(-2.0)),
):
    c_src = proto_container(nm + "_Src", mat)
    instance(c_src, nm, pos, COLL, rot_z=rz)

build_excavator("MOE_Exp_Excavadora_Naranja", (190.5, -75.0, 0.04), rot_z=math.radians(82.0), body_mi=OR)
build_excavator("MOE_Exp_Excavadora_Amarilla", (192.0, -83.5, 0.04), rot_z=math.radians(118.0), body_mi=YE)
build_skid_steer("MOE_Exp_Zanja_Minicargadora", (179.0, -76.5, -2.97), rot_z=math.radians(175.0))

print("MS_Obra_EP155 OK: %d objetos" % len(COLL.all_objects))
