# -*- coding: utf-8 -*-
"""Utilidades comunes para construir la Starfactory de SpaceX en Blender.
Sistema de coordenadas (1 u = 1 m):
  +X = Noreste (NE)   -X = Suroeste (SW)
  -Y = Sureste (SE, fachada Highway 4)   +Y = Noroeste (NW, Mega Bays)
"""
import bpy, bmesh, math, random
from mathutils import Vector, Matrix

# ------------------------------------------------------------------ PARAMETROS
X_SW, X_NE = -125.0, 141.0          # extremos de la fabrica
X_OFF0, X_OFF1 = 90.0, 162.0        # edificio de oficinas (eje X): sobresale 21 m del muro NE
Y_SE, Y_FM, Y_MR, Y_NW = -72.0, -26.0, 22.0, 70.0
Y_OFF_SE = -75.0                    # fachada SE de oficinas (adelantada 3 m respecto a la fabrica)
Y_OFF_NW = Y_FM                     # cara NW del edificio de oficinas
# planta poligonal de oficinas (CCW) con chaflan en la esquina N
OFFICE_PLAN = [(X_OFF0, Y_OFF_SE), (X_OFF1, Y_OFF_SE), (X_OFF1, -42.0), (146.0, Y_OFF_NW), (X_OFF0, Y_OFF_NW)]
H_FRONT, H_MID, H_REAR = 24.0, 18.3, 14.5
H_OFFICE = 24.0
FLOOR_H = 4.8
BAY = 11.0                          # modulacion de porticos en X

ROOT = "STARFACTORY"


# ------------------------------------------------------------------ COLECCIONES
def get_coll(name, parent_name=ROOT):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        if name == ROOT or not parent_name:
            bpy.context.scene.collection.children.link(c)
        else:
            get_coll(parent_name).children.link(c)
    return c


def clear_coll(name):
    c = bpy.data.collections.get(name)
    if c:
        for o in list(c.all_objects):
            bpy.data.objects.remove(o, do_unlink=True)
    for blk in (bpy.data.meshes, bpy.data.curves, bpy.data.lights):
        for d in list(blk):
            if d.users == 0:
                blk.remove(d)
    return get_coll(name)


# ------------------------------------------------------------------ MATERIALES
def hex2lin(h):
    h = h.lstrip('#')
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    f = lambda v: v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return (f(c[0]), f(c[1]), f(c[2]), 1.0)


def new_mat(name):
    m = bpy.data.materials.get(name)
    if m is None:
        m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new('ShaderNodeOutputMaterial'); out.location = (600, 0)
    b = nt.nodes.new('ShaderNodeBsdfPrincipled'); b.location = (300, 0)
    nt.links.new(b.outputs[0], out.inputs['Surface'])
    return m


def bsdf(m):
    return next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')


def out_node(m):
    return next(n for n in m.node_tree.nodes if n.type == 'OUTPUT_MATERIAL')


def mat_basic(name, col, rough=0.5, metal=0.0, emit=None, estr=0.0):
    m = new_mat(name)
    b = bsdf(m)
    b.inputs['Base Color'].default_value = hex2lin(col)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    if emit:
        b.inputs['Emission Color'].default_value = hex2lin(emit)
        b.inputs['Emission Strength'].default_value = estr
    m.diffuse_color = hex2lin(col)
    return m


def _math(nt, op, a=None, b=None, v1=None):
    n = nt.nodes.new('ShaderNodeMath'); n.operation = op
    if v1 is not None:
        n.inputs[1].default_value = v1
    if a is not None:
        nt.links.new(a, n.inputs[0])
    if b is not None:
        nt.links.new(b, n.inputs[1])
    return n.outputs[0]


def _pos_xyz(nt, use_uv=False):
    if use_uv:
        src = nt.nodes.new('ShaderNodeTexCoord').outputs['UV']
    else:
        src = nt.nodes.new('ShaderNodeNewGeometry').outputs['Position']
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    nt.links.new(src, sep.inputs[0])
    return sep


def add_ribs(m, axes='XY', period=0.6, strength=0.25):
    """Nervaduras de panel metalico (bump procedural en coordenadas de mundo)."""
    nt = m.node_tree
    sep = _pos_xyz(nt)
    h = None
    for a in axes:
        s = _math(nt, 'SINE', _math(nt, 'MULTIPLY', sep.outputs[a], v1=2 * math.pi / period))
        h = s if h is None else _math(nt, 'ADD', h, s)
    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = strength
    bump.inputs['Distance'].default_value = 0.03
    nt.links.new(h, bump.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], bsdf(m).inputs['Normal'])


def band_mask(nt, comp, period, width):
    """1 donde floored_mod(comp, period) < width."""
    md = _math(nt, 'FLOORED_MODULO', comp, v1=period)
    return _math(nt, 'LESS_THAN', md, v1=width)


def mat_banded(name, base, dark, period, width, axis='Z', rough=0.5, metal=0.2):
    """Material con bandas (lamas, portones nervados)."""
    m = new_mat(name); nt = m.node_tree; b = bsdf(m)
    sep = _pos_xyz(nt)
    msk = band_mask(nt, sep.outputs[axis], period, width)
    mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'
    nt.links.new(msk, mix.inputs['Factor'])
    mix.inputs['A'].default_value = hex2lin(base)
    mix.inputs['B'].default_value = hex2lin(dark)
    nt.links.new(mix.outputs['Result'], b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    m.diffuse_color = hex2lin(base)
    return m


def mat_curtain_glass(name, tint, su, sv, fw, refl=0.45, slab_period=0.0, slab_w=0.0,
                      frame='#0E1013', transp_col='#C9D4DC'):
    """Muro cortina: vidrio fino (transparente + reflejo) con perfileria procedural por UV (metros)."""
    m = new_mat(name); nt = m.node_tree
    out = out_node(m); b = bsdf(m)
    b.inputs['Base Color'].default_value = hex2lin(tint)
    b.inputs['Roughness'].default_value = 0.03
    b.inputs['Metallic'].default_value = 0.0
    b.inputs['Specular IOR Level'].default_value = 1.0
    tr = nt.nodes.new('ShaderNodeBsdfTransparent')
    tr.inputs['Color'].default_value = hex2lin(transp_col)
    lw = nt.nodes.new('ShaderNodeLayerWeight'); lw.inputs['Blend'].default_value = 0.35
    fac = _math(nt, 'ADD', lw.outputs['Fresnel'], v1=refl)
    fac = _math(nt, 'MINIMUM', fac, v1=1.0)
    mg = nt.nodes.new('ShaderNodeMixShader')
    nt.links.new(fac, mg.inputs[0]); nt.links.new(tr.outputs[0], mg.inputs[1]); nt.links.new(b.outputs[0], mg.inputs[2])
    # perfileria
    fr = nt.nodes.new('ShaderNodeBsdfPrincipled')
    fr.inputs['Base Color'].default_value = hex2lin(frame)
    fr.inputs['Roughness'].default_value = 0.35; fr.inputs['Metallic'].default_value = 0.7
    sep = _pos_xyz(nt, use_uv=True)
    mu = band_mask(nt, _math(nt, 'ADD', sep.outputs['X'], v1=fw / 2), su, fw)
    mv = band_mask(nt, _math(nt, 'ADD', sep.outputs['Y'], v1=fw / 2), sv, fw)
    mask = _math(nt, 'MAXIMUM', mu, mv)
    if slab_period > 0:
        ms = band_mask(nt, sep.outputs['Y'], slab_period, slab_w)
        mask = _math(nt, 'MAXIMUM', mask, ms)
    mf = nt.nodes.new('ShaderNodeMixShader')
    nt.links.new(mask, mf.inputs[0]); nt.links.new(mg.outputs[0], mf.inputs[1]); nt.links.new(fr.outputs[0], mf.inputs[2])
    nt.links.new(mf.outputs[0], out.inputs['Surface'])
    try:
        m.surface_render_method = 'DITHERED'
    except Exception:
        pass
    m.diffuse_color = (*hex2lin(tint)[:3], 0.5)
    return m


def M(name):
    return bpy.data.materials[name]


# ------------------------------------------------------------------ GEOMETRIA
def _obj(name, me, coll, mat=None):
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    if mat is not None:
        if isinstance(mat, (list, tuple)):
            for mm in mat:
                me.materials.append(mm)
        else:
            me.materials.append(mat)
    return ob


def box(name, x0, x1, y0, y1, z0, z1, mat, coll):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x = x0 + (v.co.x + 0.5) * (x1 - x0)
        v.co.y = y0 + (v.co.y + 0.5) * (y1 - y0)
        v.co.z = z0 + (v.co.z + 0.5) * (z1 - z0)
    bm.to_mesh(me); bm.free()
    return _obj(name, me, coll, mat)


def bm_box(bm, c, size, rot=None):
    """Anade a bm una caja centrada en c con tamano size (sx,sy,sz) y rotacion Matrix opcional."""
    r = bmesh.ops.create_cube(bm, size=1.0)
    vs = r['verts']
    S = Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    T = Matrix.Translation(Vector(c))
    R = rot.to_4x4() if rot is not None else Matrix.Identity(4)
    bmesh.ops.transform(bm, matrix=T @ R @ S, verts=vs)
    return vs


def bm_beam(bm, p0, p1, w, h=None):
    """Barra de seccion rectangular entre p0 y p1."""
    h = h or w
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    L = d.length
    q = Vector((0, 0, 1)).rotation_difference(d.normalized())
    return bm_box(bm, (p0 + p1) / 2, (w, h, L), q.to_matrix())


def bm_cyl(bm, c, r, depth, axis='Z', segs=16, r2=None):
    rot = {'Z': Matrix.Identity(3),
           'X': Matrix.Rotation(math.radians(90), 3, 'Y'),
           'Y': Matrix.Rotation(math.radians(90), 3, 'X')}[axis]
    res = bmesh.ops.create_cone(bm, cap_ends=True, segments=segs, radius1=r,
                                radius2=r if r2 is None else r2, depth=depth)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(Vector(c)) @ rot.to_4x4(), verts=res['verts'])
    return res['verts']


def mesh_from_bm(name, bm, coll, mat=None):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    return _obj(name, me, coll, mat)


def plane_poly(name, pts2d, O, U, V, mat, coll, depth=0.0, N=None):
    """Poligono plano en el marco (O,U,V) con UV en metros. Si depth>0 se extruye segun N."""
    O, U, V = Vector(O), Vector(U), Vector(V)
    N = Vector(N) if N is not None else U.cross(V)
    pts3 = [O + u * U + v * V for (u, v) in pts2d]
    n = len(pts3)
    verts = list(pts3)
    faces = [list(range(n))]
    if depth > 0:
        verts += [p + N * depth for p in pts3]
        faces = [list(reversed(range(n))), list(range(n, 2 * n))]
        for i in range(n):
            j = (i + 1) % n
            faces.append([i, j, n + j, n + i])
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.update()
    uvl = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        for li in poly.loop_indices:
            vi = me.loops[li].vertex_index
            u, v = pts2d[vi % n]
            uvl.data[li].uv = (u, v)
    return _obj(name, me, coll, mat)


def instance(src, name, loc, coll, rot_z=0.0, scale=1.0):
    ob = bpy.data.objects.new(name, src.data)
    ob.location = loc
    ob.rotation_euler = (0, 0, rot_z)
    ob.scale = (scale, scale, scale)
    coll.objects.link(ob)
    return ob
