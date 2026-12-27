# -*- coding: utf-8 -*-
"""
Native CAD BMesh builders for SpaceX Raptor 3 Block 3 engines (Profile B Cinema Hero):
  - build_raptor3_sl_cad(mats, coll=None, name="Raptor_3_SL_CAD") -> bpy.types.Object
  - build_raptor3_rvac_cad(mats, coll=None, name="Raptor_3_RVac_CAD") -> bpy.types.Object

Both engines return a single unified multi-material MESH object with origin (0, 0, 0)
at the top gimbal/mount interface and geometry extending along -Z, 100% non-degenerate UVs,
0 non-manifold edges (pre-split), 0 loose vertices, and 0 '.001' materials.
"""
import importlib.util
import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

if "_ship_common" in sys.modules:
    sc = sys.modules["_ship_common"]
else:
    _common_path = os.path.join(SCRIPT_DIR, "02_ship_common_materials.py")
    _spec = importlib.util.spec_from_file_location("_ship_common", _common_path)
    sc = importlib.util.module_from_spec(_spec)
    sys.modules["_ship_common"] = sc
    _spec.loader.exec_module(sc)


# ------------------------------------------------------------------ INTERNAL BMESH HELPERS

def _get_slot_fn(mat_list):
    def _slot(mat):
        if mat is None:
            return 0
        for idx, ex in enumerate(mat_list):
            if ex is mat:
                return idx
        mat_list.append(mat)
        return len(mat_list) - 1
    return _slot


def _assign_cyl_uv_faces(faces, uv_l, radius_ref: float = 0.25):
    circ = max(1e-4, 2.0 * math.pi * radius_ref)
    for f in faces:
        angs = []
        for loop in f.loops:
            v = loop.vert.co
            a = math.atan2(v.y, v.x)
            if a < 0.0:
                a += 2.0 * math.pi
            angs.append(a)
        if angs and (max(angs) - min(angs) > math.pi):
            angs = [a + 2.0 * math.pi if a < math.pi else a for a in angs]
        for loop, a in zip(f.loops, angs):
            loop[uv_l].uv = ((a / (2.0 * math.pi)) * circ, loop.vert.co.z)
        if sc._face_uv_area(f, uv_l) < 1e-10:
            sc._assign_face_box_uv(f, uv_l, scale=1.0)


def _add_closed_lathe(bm, uv_l, mat_slot: int, profile_rz, n_seg: int = 32, cyl_r_ref: float = 0.25):
    """Creates a closed manifold solid of revolution from a closed loop of (r, z) points (r > 0)."""
    n_p = len(profile_rz)
    rings = []
    for rp, zp in profile_rz:
        row = []
        for ia in range(n_seg):
            ang = 2.0 * math.pi * ia / n_seg
            row.append(bm.verts.new((rp * math.cos(ang), rp * math.sin(ang), zp)))
        rings.append(row)

    created = []
    for ip in range(n_p):
        ipn = (ip + 1) % n_p
        for ia in range(n_seg):
            jn = (ia + 1) % n_seg
            f = bm.faces.new((rings[ip][ia], rings[ip][jn], rings[ipn][jn], rings[ipn][ia]))
            f.material_index = mat_slot
            created.append(f)
    _assign_cyl_uv_faces(created, uv_l, radius_ref=cyl_r_ref)
    return created


def _add_cone_solid(bm, uv_l, mat_slot: int, r1: float, r2: float, depth: float,
                    segs: int = 24, xform: Matrix = None):
    ret = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=r1, radius2=r2, depth=depth,
        matrix=xform if xform is not None else Matrix.Identity(4),
    )
    faces = set()
    for v in ret["verts"]:
        for f in v.link_faces:
            faces.add(f)
    for f in faces:
        f.material_index = mat_slot
        sc._assign_face_box_uv(f, uv_l, scale=1.0)
    return faces


def _add_box_solid(bm, uv_l, mat_slot: int, dims, xform: Matrix):
    M = xform @ Matrix.Diagonal((dims[0], dims[1], dims[2], 1.0))
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=M)
    faces = set()
    for v in ret["verts"]:
        for f in v.link_faces:
            faces.add(f)
    for f in faces:
        f.material_index = mat_slot
        sc._assign_face_box_uv(f, uv_l, scale=1.0)
    return faces


def _add_tube_solid(bm, uv_l, mat_slot: int, p0, p1, r1: float, r2: float = None, segs: int = 16):
    v0, v1 = Vector(p0), Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-5:
        return set()
    rr2 = r1 if r2 is None else r2
    mid = (v0 + v1) * 0.5
    q = Vector((0.0, 0.0, 1.0)).rotation_difference(dv.normalized())
    return _add_cone_solid(
        bm, uv_l, mat_slot, r1, rr2, length, segs=segs,
        xform=Matrix.Translation(mid) @ q.to_matrix().to_4x4(),
    )


def _add_bellows_solid(bm, uv_l, mat_slot: int, z_top: float, z_bot: float, r_base: float,
                       n_waves: int = 4, amp: float = 0.018, segs: int = 24):
    """Builds a watertight closed bellows cylinder between z_top and z_bot."""
    n_steps = max(8, 6 * n_waves)
    rings = []
    for iz in range(n_steps + 1):
        t = iz / n_steps
        zv = z_top + (z_bot - z_top) * t
        env = math.sin(math.pi * min(1.0, max(0.0, t))) ** 0.35
        dr = amp * env * 0.5 * (1.0 - math.cos(2.0 * math.pi * n_waves * t))
        rv = r_base + dr
        row = []
        for ia in range(segs):
            ang = 2.0 * math.pi * ia / segs
            row.append(bm.verts.new((rv * math.cos(ang), rv * math.sin(ang), zv)))
        rings.append(row)

    circ = 2.0 * math.pi * r_base
    created = []
    for iz in range(n_steps):
        za = rings[iz][0].co.z
        zb = rings[iz + 1][0].co.z
        for ia in range(segs):
            jn = (ia + 1) % segs
            a0 = 2.0 * math.pi * ia / segs
            a1 = 2.0 * math.pi * (ia + 1) / segs
            f = bm.faces.new((rings[iz][ia], rings[iz + 1][ia], rings[iz + 1][jn], rings[iz][jn]))
            f.material_index = mat_slot
            f.loops[0][uv_l].uv = ((a0 / (2.0 * math.pi)) * circ, za)
            f.loops[1][uv_l].uv = ((a0 / (2.0 * math.pi)) * circ, zb)
            f.loops[2][uv_l].uv = ((a1 / (2.0 * math.pi)) * circ, zb)
            f.loops[3][uv_l].uv = ((a1 / (2.0 * math.pi)) * circ, za)
            created.append(f)

    ft = bm.faces.new(rings[0])
    ft.material_index = mat_slot
    sc._assign_face_box_uv(ft, uv_l, scale=1.0)
    fb = bm.faces.new(rings[-1][::-1])
    fb.material_index = mat_slot
    sc._assign_face_box_uv(fb, uv_l, scale=1.0)
    return created


def _add_polyline_pipe_solid(bm, uv_l, mat_slot: int, points, radius: float,
                             segs: int = 14, fillet_r: float = 0.08, elbow_segs: int = 5):
    """Watertight Bishop-frame curved pipe along a 3D polyline with circular fillets."""
    pts_in = [Vector(p) for p in points]
    if len(pts_in) < 2:
        return []

    filleted = [pts_in[0]]
    for idx in range(1, len(pts_in) - 1):
        p_prev, p_curr, p_next = pts_in[idx - 1], pts_in[idx], pts_in[idx + 1]
        v_in = p_curr - p_prev
        v_out = p_next - p_curr
        l_in, l_out = v_in.length, v_out.length
        if l_in < 1e-5 or l_out < 1e-5:
            continue
        t_in = v_in / l_in
        t_out = v_out / l_out
        dot_t = max(-0.9999, min(0.9999, t_in.dot(t_out)))
        if dot_t > 0.9995:
            filleted.append(p_curr)
            continue
        ang = math.acos(dot_t)
        tan_half = math.tan(ang * 0.5)
        max_trim = 0.42 * min(l_in, l_out)
        r_eff = min(fillet_r, max_trim / max(1e-5, tan_half))
        trim = r_eff * tan_half
        p_start = p_curr - t_in * trim
        p_end = p_curr + t_out * trim
        bis = t_out - t_in
        if bis.length < 1e-6:
            filleted.append(p_curr)
            continue
        bis.normalize()
        dist_c = r_eff / max(1e-5, math.cos(ang * 0.5))
        center = p_curr + bis * dist_c
        v_a = p_start - center
        v_b = p_end - center
        q_rot = v_a.rotation_difference(v_b)
        axis_q, angle_q = q_rot.to_axis_angle()
        n_arc = max(2, int(elbow_segs))
        for k in range(n_arc + 1):
            rot_m = Matrix.Rotation(angle_q * (k / n_arc), 3, axis_q)
            filleted.append(center + rot_m @ v_a)
    filleted.append(pts_in[-1])

    clean_pts = [filleted[0]]
    for p in filleted[1:]:
        if (p - clean_pts[-1]).length > 1e-4:
            clean_pts.append(p)
    if len(clean_pts) < 2:
        return []

    cum_s = [0.0]
    for i in range(1, len(clean_pts)):
        cum_s.append(cum_s[-1] + (clean_pts[i] - clean_pts[i - 1]).length)

    tangents = []
    for i in range(len(clean_pts)):
        if i == 0:
            tv = (clean_pts[1] - clean_pts[0]).normalized()
        elif i == len(clean_pts) - 1:
            tv = (clean_pts[-1] - clean_pts[-2]).normalized()
        else:
            tv = clean_pts[i + 1] - clean_pts[i - 1]
            tv = tv.normalized() if tv.length > 1e-7 else tangents[-1]
        tangents.append(tv)

    t0 = tangents[0]
    ref = Vector((1.0, 0.0, 0.0)) if abs(t0.x) < 0.85 else Vector((0.0, 1.0, 0.0))
    n_curr = (ref - t0 * ref.dot(t0)).normalized()
    rings = []
    for i, tv in enumerate(tangents):
        if i > 0:
            q = tangents[i - 1].rotation_difference(tv)
            n_curr = (q @ n_curr).normalized()
        b_curr = tv.cross(n_curr).normalized()
        pc = clean_pts[i]
        row = []
        for ia in range(segs):
            ang = 2.0 * math.pi * ia / segs
            row.append(bm.verts.new(pc + (n_curr * math.cos(ang) + b_curr * math.sin(ang)) * radius))
        rings.append(row)

    created = []
    for i in range(len(rings) - 1):
        sa, sb = cum_s[i], cum_s[i + 1]
        for ia in range(segs):
            jn = (ia + 1) % segs
            a0 = 2.0 * math.pi * ia / segs
            a1 = 2.0 * math.pi * (ia + 1) / segs
            f = bm.faces.new((rings[i][ia], rings[i][jn], rings[i + 1][jn], rings[i + 1][ia]))
            f.material_index = mat_slot
            f.loops[0][uv_l].uv = (a0 * radius, sa)
            f.loops[1][uv_l].uv = (a1 * radius, sa)
            f.loops[2][uv_l].uv = (a1 * radius, sb)
            f.loops[3][uv_l].uv = (a0 * radius, sb)
            created.append(f)

    f0 = bm.faces.new(rings[0][::-1])
    f0.material_index = mat_slot
    sc._assign_face_box_uv(f0, uv_l, scale=1.0)
    f1 = bm.faces.new(rings[-1])
    f1.material_index = mat_slot
    sc._assign_face_box_uv(f1, uv_l, scale=1.0)
    created.extend((f0, f1))
    return created


def _ensure_all_face_uvs(bm, uv_l):
    for f in bm.faces:
        if sc._face_uv_area(f, uv_l) < 1e-10:
            sc._assign_face_box_uv(f, uv_l, scale=1.0)


def _merge_object_into_bm(bm_dst, uv_l_dst, mat_list, src_ob):
    """Absorbs src_ob.data into bm_dst with remapped material indices, welds split edges on
    imported vertices so bm_dst remains watertight, and deletes src_ob and its temporary mesh."""
    slot_fn = _get_slot_fn(mat_list)
    src_me = src_ob.data
    slot_map = {idx: slot_fn(m) for idx, m in enumerate(src_me.materials)}

    bm_src = bmesh.new()
    bm_src.from_mesh(src_me)
    src_uv = bm_src.loops.layers.uv.active

    v_map = {}
    new_verts = []
    for v in bm_src.verts:
        nv = bm_dst.verts.new(v.co)
        v_map[v] = nv
        new_verts.append(nv)

    for f in bm_src.faces:
        try:
            nf = bm_dst.faces.new([v_map[v] for v in f.verts])
        except ValueError:
            continue
        nf.material_index = slot_map.get(f.material_index, 0)
        if src_uv is not None:
            for l_src, l_dst in zip(f.loops, nf.loops):
                l_dst[uv_l_dst].uv = l_src[src_uv].uv
        if sc._face_uv_area(nf, uv_l_dst) < 1e-10:
            sc._assign_face_box_uv(nf, uv_l_dst, scale=1.0)

    bm_src.free()
    if new_verts:
        bmesh.ops.remove_doubles(bm_dst, verts=new_verts, dist=1e-5)

    bpy.data.objects.remove(src_ob, do_unlink=True)
    if src_me.users == 0:
        bpy.data.meshes.remove(src_me, do_unlink=True)


# ------------------------------------------------------------------ PUBLIC BUILDERS

def build_raptor3_sl_cad(mats: dict = None, coll=None, name: str = "Raptor_3_SL_CAD"):
    """Builds native CAD SpaceX Raptor 3 Sea-Level (SL) engine:
      - Origin (0, 0, 0) at gimbal mount top, pointing -Z (Z in [-3.100, 0.000] m)
      - Exit diameter Ø 1.300 m (r_exit = 0.650 m)
      - Naked Block 3 architecture: gimbal collar, 4-wave cryo flex bellows, close-coupled
        LOX/CH4 turbopumps & preburners, manifolds, ETVC clevis lugs at (±45°, r=0.34, Z=-0.82),
        and dark regenerative Inconel/graphite nozzle (~9,000 tris).
    """
    if mats is None:
        mats = sc.build_materials()

    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.verify()
    mat_list = []
    slot = _get_slot_fn(mat_list)

    s_inconel = slot(mats["raptor_inconel"])
    s_graphite = slot(mats["raptor3_graphite"])
    s_dark = slot(mats["dark_mech"])
    s_act = slot(mats["actuator"])
    s_puck = slot(mats["thrust_puck"])
    s_pipe = slot(mats["manifold_pipe"])
    s_vac = slot(mats["vacuum_jacket"])
    s_copper = slot(mats["copper"])

    # 1. Gimbal Mount Collar & Spherical Gimbal Housing (Z = 0.00 -> -0.22 m, r <= 0.26 m)
    _add_closed_lathe(bm, uv_l, s_act, [
        (0.145, 0.000), (0.255, 0.000), (0.255, -0.065),
        (0.225, -0.110), (0.220, -0.175), (0.190, -0.220),
        (0.140, -0.220), (0.140, -0.030),
    ], n_seg=32, cyl_r_ref=0.22)
    _add_cone_solid(bm, uv_l, s_puck, 0.240, 0.240, 0.036, segs=32,
                    xform=Matrix.Translation((0.0, 0.0, -0.018)))
    for kb in range(8):
        ang = 2.0 * math.pi * kb / 8
        _add_cone_solid(
            bm, uv_l, s_pipe, 0.014, 0.014, 0.030, segs=8,
            xform=Matrix.Translation((0.215 * math.cos(ang), 0.215 * math.sin(ang), -0.045)),
        )

    # 2. 4-Wave Cryogenic Gimbal Flex Bellows (Z = -0.22 -> -0.44 m)
    _add_bellows_solid(bm, uv_l, s_vac, z_top=-0.220, z_bot=-0.440, r_base=0.136, n_waves=4, amp=0.024, segs=28)
    _add_cone_solid(bm, uv_l, s_pipe, 0.168, 0.168, 0.026, segs=24,
                    xform=Matrix.Translation((0.0, 0.0, -0.225)))
    _add_cone_solid(bm, uv_l, s_pipe, 0.175, 0.175, 0.026, segs=24,
                    xform=Matrix.Translation((0.0, 0.0, -0.435)))

    # 3. Naked Block 3 Main Combustion Chamber (MCC) & Converging Throat (Z = -0.44 -> -1.52 m)
    _add_closed_lathe(bm, uv_l, s_dark, [
        (0.110, -0.435), (0.190, -0.440), (0.245, -0.540), (0.252, -0.680),
        (0.244, -1.040), (0.232, -1.160), (0.176, -1.460), (0.175, -1.525),
        (0.145, -1.525), (0.145, -1.450), (0.195, -1.150), (0.195, -0.520),
        (0.110, -0.480),
    ], n_seg=36, cyl_r_ref=0.22)

    for z_ring, r_ring in ((-0.60, 0.258), (-0.78, 0.254), (-0.98, 0.250), (-1.16, 0.240)):
        _add_cone_solid(bm, uv_l, s_puck, r_ring, r_ring, 0.032, segs=32,
                        xform=Matrix.Translation((0.0, 0.0, z_ring)))

    # 4. Close-Coupled LOX & CH4 Turbopumps / Preburners & Primary Manifolds (away from ±45° ETVC clear zones)
    # 4a. LOX Turbopump & Preburner assembly on +X (0 deg)
    _add_cone_solid(bm, uv_l, s_puck, 0.112, 0.095, 0.240, segs=20,
                    xform=Matrix.Translation((0.285, 0.0, -0.64)))
    _add_cone_solid(bm, uv_l, s_dark, 0.125, 0.125, 0.105, segs=20,
                    xform=Matrix.Translation((0.285, 0.0, -0.74)) @ Matrix.Rotation(math.radians(90.0), 4, 'Y'))
    _add_polyline_pipe_solid(
        bm, uv_l, s_pipe,
        [(0.285, 0.0, -0.52), (0.260, 0.0, -0.44), (0.155, 0.0, -0.47)],
        radius=0.056, segs=14, fillet_r=0.05, elbow_segs=5,
    )
    _add_polyline_pipe_solid(
        bm, uv_l, s_pipe,
        [(0.290, 0.02, -0.80), (0.285, 0.03, -1.24), (0.235, 0.02, -1.56)],
        radius=0.044, segs=12, fillet_r=0.08, elbow_segs=5,
    )

    # 4b. CH4 Turbopump & Preburner assembly on -X (180 deg)
    _add_cone_solid(bm, uv_l, s_puck, 0.105, 0.088, 0.230, segs=20,
                    xform=Matrix.Translation((-0.280, 0.0, -0.68)))
    _add_cone_solid(bm, uv_l, s_dark, 0.118, 0.118, 0.098, segs=20,
                    xform=Matrix.Translation((-0.280, 0.0, -0.78)) @ Matrix.Rotation(math.radians(90.0), 4, 'Y'))
    _add_polyline_pipe_solid(
        bm, uv_l, s_pipe,
        [(-0.280, 0.0, -0.56), (-0.250, 0.0, -0.46), (-0.155, 0.0, -0.48)],
        radius=0.052, segs=14, fillet_r=0.05, elbow_segs=5,
    )
    _add_polyline_pipe_solid(
        bm, uv_l, s_pipe,
        [(-0.285, -0.02, -0.84), (-0.280, -0.03, -1.26), (-0.235, -0.02, -1.56)],
        radius=0.042, segs=12, fillet_r=0.08, elbow_segs=5,
    )

    # 4c. Compact +/-Y crossover & regen supply manifolds (kept <= 0.34 m radius)
    for sy in (1.0, -1.0):
        _add_polyline_pipe_solid(
            bm, uv_l, s_pipe,
            [(0.06 * sy, 0.26 * sy, -0.54), (0.04 * sy, 0.29 * sy, -0.92), (0.0, 0.24 * sy, -1.56)],
            radius=0.036, segs=12, fillet_r=0.08, elbow_segs=5,
        )
        # Secondary copper instrumentation / purge line
        _add_polyline_pipe_solid(
            bm, uv_l, s_copper,
            [(-0.08 * sy, 0.24 * sy, -0.52), (-0.10 * sy, 0.27 * sy, -0.88), (-0.08 * sy, 0.25 * sy, -1.36)],
            radius=0.015, segs=10, fillet_r=0.05, elbow_segs=4,
        )

    # 5. ETVC Actuator Twin-Ear Clevis Lug Brackets at ±45° (straddling rod end at r=0.34, Z=-0.82 cleanly)
    for sgn in (1.0, -1.0):
        aa = math.radians(45.0 * sgn)
        rot_lug = Matrix.Rotation(aa, 4, 'Z')
        _add_box_solid(
            bm, uv_l, s_act, (0.070, 0.115, 0.088),
            rot_lug @ Matrix.Translation((0.265, 0.0, -0.825)),
        )
        for y_ear in (-0.052, 0.052):
            _add_box_solid(
                bm, uv_l, s_puck, (0.085, 0.022, 0.078),
                rot_lug @ Matrix.Translation((0.330, y_ear, -0.820)),
            )

    # 6. Regenerative Sea-Level Nozzle (Z = -1.52 -> -3.100 m, r_top = 0.175 -> r_exit = 0.650 m, Ø 1.300 m)
    z_bell_top = -1.520
    z_bell_bot = -3.100
    r_bell_top = 0.175
    r_bell_exit = 0.650
    wall_t = 0.024
    n_ax = 14
    n_seg_bell = 48

    bell_profile = []
    # Outer wall top -> exit
    for ia in range(n_ax + 1):
        t = ia / n_ax
        zv = z_bell_top + (z_bell_bot - z_bell_top) * t
        rv = r_bell_top + (r_bell_exit - r_bell_top) * (1.0 - (1.0 - t) ** 1.55)
        bell_profile.append((rv, zv))
    # Inner wall exit -> top
    for ia in range(n_ax, -1, -1):
        t = ia / n_ax
        zv = z_bell_top + (z_bell_bot - z_bell_top) * t
        rv = r_bell_top + (r_bell_exit - r_bell_top) * (1.0 - (1.0 - t) ** 1.55) - wall_t
        bell_profile.append((max(0.08, rv), zv))

    _add_closed_lathe(bm, uv_l, s_inconel, bell_profile, n_seg=n_seg_bell, cyl_r_ref=0.45)

    # Upper regen manifold torus collar & lower exit stiffening band
    _add_closed_lathe(bm, uv_l, s_puck, [
        (0.185, -1.535), (0.245, -1.535), (0.255, -1.585), (0.245, -1.625), (0.185, -1.625),
    ], n_seg=36, cyl_r_ref=0.25)
    _add_closed_lathe(bm, uv_l, s_graphite, [
        (0.620, -3.045), (0.650, -3.045), (0.650, -3.095), (0.620, -3.095),
    ], n_seg=48, cyl_r_ref=0.65)
    # Mid bell subtle reinforcing hoop
    _add_closed_lathe(bm, uv_l, s_puck, [
        (0.495, -2.350), (0.518, -2.350), (0.518, -2.390), (0.495, -2.390),
    ], n_seg=40, cyl_r_ref=0.51)

    _ensure_all_face_uvs(bm, uv_l)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return sc.link_mesh(name, bm, mat_list, coll, smooth=True, sharp_angle_deg=34.0, auto_uv=None)


def build_raptor3_rvac_cad(mats: dict = None, coll=None, name: str = "Raptor_3_RVac_CAD"):
    """Builds native CAD SpaceX Raptor 3 Vacuum (RVac) engine:
      - Origin (0, 0, 0) at structural mount top, pointing -Z (Z in [-4.350, 0.000] m)
      - Exit diameter Ø ~2.30-2.33 m (r_exit = 1.135 m + 0.008 corr + 0.022 stiffener)
      - Top mount flange, top LOX inlet, +X-inward CH4 lateral feed elbow, naked Block 3 powerhead,
        4 external regen cooling transfer ducts hugging upper bell, and corrugated bronze bell
        with 4 external stiffener rings via sc.make_bell_corrugated (~21,000 tris).
    """
    if mats is None:
        mats = sc.build_materials()

    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.verify()
    mat_list = []
    slot = _get_slot_fn(mat_list)

    s_puck = slot(mats["thrust_puck"])
    s_dark = slot(mats["dark_mech"])
    s_inconel = slot(mats["raptor_inconel"])
    s_pipe = slot(mats["manifold_pipe"])
    s_vac = slot(mats["vacuum_jacket"])
    s_down = slot(mats["downcomer"])
    s_copper = slot(mats["copper"])

    # 1. Top Structural Mount Flange & LOX Inlet Neck (Z = 0.00 -> -0.16 m)
    _add_closed_lathe(bm, uv_l, s_puck, [
        (0.165, 0.000), (0.355, 0.000), (0.355, -0.055),
        (0.325, -0.085), (0.325, -0.145), (0.165, -0.145),
    ], n_seg=36, cyl_r_ref=0.33)
    for kb in range(12):
        ang = 2.0 * math.pi * kb / 12
        _add_cone_solid(
            bm, uv_l, s_pipe, 0.016, 0.016, 0.045, segs=8,
            xform=Matrix.Translation((0.315 * math.cos(ang), 0.315 * math.sin(ang), -0.032)),
        )
    # Central top LOX inlet neck
    _add_cone_solid(bm, uv_l, s_down, 0.132, 0.132, 0.240, segs=24,
                    xform=Matrix.Translation((0.0, 0.0, -0.120)))

    # 2. +X-Inward CH4 Lateral Feed Elbow (local +X points radially inward toward Ship centerline)
    _add_polyline_pipe_solid(
        bm, uv_l, s_pipe,
        [(0.345, 0.0, -0.180), (0.260, 0.0, -0.240), (0.215, 0.0, -0.560)],
        radius=0.112, segs=18, fillet_r=0.10, elbow_segs=6,
    )
    _add_cone_solid(
        bm, uv_l, s_puck, 0.148, 0.148, 0.042, segs=20,
        xform=Matrix.Translation((0.345, 0.0, -0.180)) @ Matrix.Rotation(math.radians(90.0), 4, 'Y'),
    )

    # 3. Upper Manifold Torus & Naked Block 3 Powerhead / MCC / Throat (Z = -0.22 -> -1.46 m)
    _add_closed_lathe(bm, uv_l, s_puck, [
        (0.140, -0.220), (0.285, -0.220), (0.295, -0.310),
        (0.285, -0.420), (0.140, -0.420),
    ], n_seg=32, cyl_r_ref=0.28)

    _add_closed_lathe(bm, uv_l, s_dark, [
        (0.150, -0.415), (0.255, -0.420), (0.270, -0.620), (0.262, -1.020),
        (0.244, -1.240), (0.242, -1.460), (0.205, -1.460), (0.205, -1.100),
        (0.210, -0.500), (0.150, -0.460),
    ], n_seg=36, cyl_r_ref=0.25)

    for z_ring, r_ring in ((-0.58, 0.278), (-0.82, 0.272), (-1.12, 0.258)):
        _add_cone_solid(bm, uv_l, s_puck, r_ring, r_ring, 0.036, segs=32,
                        xform=Matrix.Translation((0.0, 0.0, z_ring)))

    # Close-coupled turbopumps & preburners on -X and ±Y sides
    for deg, r_off, z_off, r_tp in ((180.0, 0.305, -0.68, 0.125), (90.0, 0.295, -0.74, 0.112), (270.0, 0.295, -0.74, 0.112)):
        rad = math.radians(deg)
        cx, cy = r_off * math.cos(rad), r_off * math.sin(rad)
        _add_cone_solid(bm, uv_l, s_puck, r_tp, r_tp * 0.85, 0.260, segs=18,
                        xform=Matrix.Translation((cx, cy, z_off)))
        _add_cone_solid(
            bm, uv_l, s_dark, r_tp * 1.08, r_tp * 1.08, 0.110, segs=18,
            xform=Matrix.Translation((cx, cy, z_off - 0.10))
            @ Matrix.Rotation(rad, 4, 'Z')
            @ Matrix.Rotation(math.radians(90.0), 4, 'Y'),
        )
        _add_polyline_pipe_solid(
            bm, uv_l, s_pipe,
            [(cx, cy, z_off + 0.12), (0.22 * math.cos(rad), 0.22 * math.sin(rad), -0.44),
             (0.16 * math.cos(rad), 0.16 * math.sin(rad), -0.36)],
            radius=0.052, segs=12, fillet_r=0.06, elbow_segs=4,
        )

    # 4 External Regenerative Cooling Transfer Ducts hugging upper bell (45, 135, 225, 315 deg)
    for deg in (45.0, 135.0, 225.0, 315.0):
        rad = math.radians(deg)
        c, s = math.cos(rad), math.sin(rad)
        _add_polyline_pipe_solid(
            bm, uv_l, s_vac,
            [(0.285 * c, 0.285 * s, -0.60),
             (0.325 * c, 0.325 * s, -0.98),
             (0.305 * c, 0.305 * s, -1.42),
             (0.335 * c, 0.335 * s, -1.62)],
            radius=0.032, segs=10, fillet_r=0.08, elbow_segs=4,
        )

    # Secondary copper purge / sensor lines
    for deg in (25.0, 205.0):
        rad = math.radians(deg)
        c, s = math.cos(rad), math.sin(rad)
        _add_polyline_pipe_solid(
            bm, uv_l, s_copper,
            [(0.275 * c, 0.275 * s, -0.46),
             (0.300 * c, 0.300 * s, -0.90),
             (0.265 * c, 0.265 * s, -1.35)],
            radius=0.016, segs=8, fillet_r=0.05, elbow_segs=4,
        )

    # 4. Corrugated Regenerative Bronze Bell (Z = -1.45 -> -4.35 m, Ø ~2.32 m)
    bell_ob = sc.make_bell_corrugated(
        f"{name}_TempBell",
        z_top=-1.45,
        z_bot=-4.35,
        r_top=0.24,
        r_exit=1.135,
        wall_t=0.030,
        n_axial=16,
        n_corrugations=48,
        segs_per_corr=4,
        corrugation_depth=0.008,
        stiffener_fracs=(0.34, 0.58, 0.79, 0.96),
        stiffener_radial=0.022,
        stiffener_height=0.052,
        mat_outer=mats["raptor_rvac_bronze"],
        mat_inner=mats["raptor_inconel"],
        mat_stiffener=mats["raptor_rvac_bronze"],
        coll=coll,
    )
    _merge_object_into_bm(bm, uv_l, mat_list, bell_ob)

    _ensure_all_face_uvs(bm, uv_l)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return sc.link_mesh(name, bm, mat_list, coll, smooth=True, sharp_angle_deg=34.0, auto_uv=None)
