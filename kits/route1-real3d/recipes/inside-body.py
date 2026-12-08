"""inside-body: travelling inside a blood vessel. Whole scene from nothing.

blender -b --factory-startup -P film.py -- still <frame> <out.png>
blender -b --factory-startup -P film.py -- render <start> <end> <dir>
Paths may be relative to the folder you run from. Nothing is written anywhere else.
Optional env: SPP (samples, default 32), SCALE (resolution %), ENGINE (EEVEE default | CYCLES),
VIEW / LOOK / EXPO (colour management), NOVOL, NOMB, NOCOMP (switch a part off to find a problem).
Measured on an Apple M4: EEVEE 32 samples about 5 to 6.5 s per frame.
"""
import bpy, bmesh, sys, os, math, random
from mathutils import Vector, Quaternion, noise

FPS = 30
NFRAMES = 165           # 5.5 s
W, H = 720, 1280
SPP = int(os.environ.get("SPP", "32"))
SCALE = int(os.environ.get("SCALE", "100"))
ENGINE = os.environ.get("ENGINE", "EEVEE")

# ---- world constants (1 unit ~ 23 micrometres: vessel radius 1.0, RBC radius 0.17)
R_VESSEL = 1.0
R_RBC = 0.17
R_WBC = 0.27
Y0, Y1 = -3.0, 29.0           # wrap window of the flow
LWRAP = Y1 - Y0
VMAX = 1.7                    # centreline speed, units/s  (Poiseuille)
BLUNT = 0.93                  # v(r) = VMAX*(1-BLUNT*(r/R)^2): small slip so wall cells still creep
BPM = 70.0
HB = BPM / 60.0               # heartbeats per second
SURGE = 0.055                 # pulsatile flow: t_eff = t + SURGE*sin(2 pi HB t)
CAM_V = 0.45                  # camera drift, units/s
CAM_X, CAM_Z = 0.10, -0.16    # camera line (off-axis)
CLEAR = 0.50                  # no cell centre closer than this to the camera line
PULSE_AMP = 0.045             # wall radius change
PULSE_LAMBDA = 7.0            # wavelength of the travelling pulse wave (units)


def poiseuille(r):
    return VMAX * (1.0 - BLUNT * (r / R_VESSEL) ** 2)


def t_eff(t):
    return t + SURGE * math.sin(2 * math.pi * HB * t)


# ------------------------------------------------------------------ meshes
def rbc_mesh(name, rings=28, segs=56):
    """True biconcave disc, Evans & Fung (1972) profile:
    z(rho) = +-0.5*sqrt(1-rho^2)*(c0 + c1 rho^2 + c2 rho^4), rho=r/R,
    c0=0.81um c1=7.83um c2=-4.39um R=3.91um -> normalised by R."""
    c0, c1, c2 = 0.81 / 3.91, 7.83 / 3.91, -4.39 / 3.91
    bm = bmesh.new()
    top = bm.verts.new((0, 0, 0.5 * c0))
    bot = bm.verts.new((0, 0, -0.5 * c0))
    loops_t, loops_b = [], []
    for i in range(1, rings + 1):
        rho = math.sin(0.5 * math.pi * i / rings)      # dense near the rim
        z = 0.5 * math.sqrt(max(0.0, 1 - rho * rho)) * (c0 + c1 * rho ** 2 + c2 * rho ** 4)
        lt, lb = [], []
        for j in range(segs):
            a = 2 * math.pi * j / segs
            x, y = rho * math.cos(a), rho * math.sin(a)
            lt.append(bm.verts.new((x, y, z)))
            lb.append(lt[-1] if i == rings else bm.verts.new((x, y, -z)))
        loops_t.append(lt)
        loops_b.append(lb)
    for j in range(segs):
        k = (j + 1) % segs
        bm.faces.new((top, loops_t[0][j], loops_t[0][k]))
        bm.faces.new((bot, loops_b[0][k], loops_b[0][j]))
        for i in range(rings - 1):
            bm.faces.new((loops_t[i][j], loops_t[i + 1][j], loops_t[i + 1][k], loops_t[i][k]))
            bm.faces.new((loops_b[i][k], loops_b[i + 1][k], loops_b[i + 1][j], loops_b[i][j]))
    bm.normal_update()
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    # 'rho' = normalised radius, lets the shader deepen the dimple (thin centre)
    a = me.attributes.new('rho', 'FLOAT', 'POINT')
    a.data.foreach_set('value', [math.hypot(v.co.x, v.co.y) for v in me.vertices])
    return me


def wbc_mesh(name, seed=3):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=5, radius=1.0)
    off = Vector((seed * 7.1, seed * 3.3, seed * 1.7))
    for v in bm.verts:
        n = v.co.normalized()
        cell = noise.cell_vector(n * 3.0 + off) if False else None
        # bumpy / ruffled surface: voronoi-ish bumps + fine fbm
        d = noise.voronoi(n * 5.5 + off, distance_metric='DISTANCE')[0][0]
        bump = smooth(0.0, 0.5, max(0.0, 0.5 - d)) * 0.085   # soft rounded bumps
        fine = noise.fractal(n * 7.0 + off, 1.0, 2.0, 3) * 0.045
        lump = noise.noise(n * 1.3 + off) * 0.07
        v.co = n * (0.93 + bump + fine + lump)
    bm.normal_update()
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    return me


def wall_mesh(name, nth=128, dy=0.11):
    """Tube with baked static soft folds (normals face inward)."""
    ya, yb = Y0 - 3.0, Y1 + 1.0
    ny = int((yb - ya) / dy)
    bm = bmesh.new()
    rows = []
    for i in range(ny + 1):
        y = ya + (yb - ya) * i / ny
        row = []
        for j in range(nth):
            th = 2 * math.pi * j / nth
            c, s = math.cos(th), math.sin(th)
            # periodic-in-theta noise lookup on a cylinder
            p = Vector((c * 1.6, y * 0.33, s * 1.6))
            folds = noise.fractal(p, 1.0, 2.0, 3)                       # soft large folds
            ridg = math.sin(th * 5 + 1.2 * noise.noise(p * 0.7) * 3.0 + y * 0.25)  # lengthwise pleats
            rings = noise.noise(Vector((c * 0.5, y * 1.1, s * 0.5)))    # gentle ring bulges
            r = R_VESSEL * (1.06 + 0.09 * folds + 0.04 * ridg + 0.05 * rings)
            row.append(bm.verts.new((r * c, y, r * s)))
        rows.append(row)
    for i in range(ny):
        for j in range(nth):
            k = (j + 1) % nth
            bm.faces.new((rows[i][j], rows[i + 1][j], rows[i + 1][k], rows[i][k]))
    bm.normal_update()
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    # make sure normals face the axis
    f = me.polygons[0]
    if f.normal.dot(Vector((f.center.x, 0, f.center.z))) > 0:
        me.flip_normals()
    for p in me.polygons:
        p.use_smooth = True
    return me


# ------------------------------------------------------------------ materials
def nt(mat):
    mat.use_nodes = True
    t = mat.node_tree
    t.nodes.clear()
    return t, t.nodes, t.links


def mat_rbc(name, hero=False):
    m = bpy.data.materials.new(name)
    t, N, L = nt(m)
    out = N.new('ShaderNodeOutputMaterial')
    p = N.new('ShaderNodeBsdfPrincipled')
    p.subsurface_method = 'RANDOM_WALK'
    # per-instance variation (0..1) -> oxygenated bright scarlet .. darker crimson
    ramp = N.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.30, 0.004, 0.012, 1)
    ramp.color_ramp.elements[1].position = 1.0
    ramp.color_ramp.elements[1].color = (0.95, 0.075, 0.03, 1)
    e = ramp.color_ramp.elements.new(0.5)
    e.color = (0.68, 0.018, 0.02, 1)
    if hero:
        val = N.new('ShaderNodeValue')
        val.outputs[0].default_value = 0.86
        L.new(val.outputs[0], ramp.inputs['Fac'])
    else:
        at = N.new('ShaderNodeAttribute')
        at.attribute_type = 'INSTANCER'
        at.attribute_name = 'var'
        L.new(at.outputs['Fac'], ramp.inputs['Fac'])
    # faint mottling so the surface is not one flat red
    tc = N.new('ShaderNodeTexCoord')
    nz = N.new('ShaderNodeTexNoise')
    nz.inputs['Scale'].default_value = 2.2
    nz.inputs['Detail'].default_value = 1.0
    L.new(tc.outputs['Object'], nz.inputs['Vector'])
    mix = N.new('ShaderNodeMix')
    mix.data_type = 'RGBA'
    mix.blend_type = 'MULTIPLY'
    mapr = N.new('ShaderNodeMapRange')
    mapr.inputs['To Min'].default_value = 0.78
    mapr.inputs['To Max'].default_value = 1.1
    L.new(nz.outputs['Fac'], mapr.inputs['Value'])
    # dimple: darker, deeper red toward the thin centre
    rho = N.new('ShaderNodeAttribute')
    rho.attribute_name = 'rho'
    dm = N.new('ShaderNodeMapRange')
    dm.interpolation_type = 'SMOOTHSTEP'
    dm.inputs['From Min'].default_value = 0.05
    dm.inputs['From Max'].default_value = 0.62
    dm.inputs['To Min'].default_value = 0.5
    dm.inputs['To Max'].default_value = 1.0
    L.new(rho.outputs['Fac'], dm.inputs['Value'])
    mul = N.new('ShaderNodeMath')
    mul.operation = 'MULTIPLY'
    L.new(mapr.outputs['Result'], mul.inputs[0])
    L.new(dm.outputs['Result'], mul.inputs[1])
    mix.inputs['Factor'].default_value = 1.0
    L.new(ramp.outputs['Color'], mix.inputs['A'])
    L.new(mul.outputs[0], mix.inputs['B'])
    L.new(mix.outputs['Result'], p.inputs['Base Color'])
    p.inputs['Subsurface Weight'].default_value = 1.0
    p.inputs['Subsurface Radius'].default_value = (1.0, 0.16, 0.08)
    p.inputs['Subsurface Scale'].default_value = 0.022
    p.inputs['Subsurface Anisotropy'].default_value = 0.6
    p.inputs['Roughness'].default_value = 0.32
    p.inputs['Specular IOR Level'].default_value = 0.6
    p.inputs['Coat Weight'].default_value = 0.6
    p.inputs['Coat Roughness'].default_value = 0.12
    # micro bump for a soft membrane feel
    bump = N.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.06
    nz2 = N.new('ShaderNodeTexNoise')
    nz2.inputs['Scale'].default_value = 14.0
    L.new(tc.outputs['Object'], nz2.inputs['Vector'])
    L.new(nz2.outputs['Fac'], bump.inputs['Height'])
    L.new(p.outputs['BSDF'], out.inputs['Surface'])
    return m


def mat_wbc(name):
    m = bpy.data.materials.new(name)
    t, N, L = nt(m)
    out = N.new('ShaderNodeOutputMaterial')
    p = N.new('ShaderNodeBsdfPrincipled')
    p.subsurface_method = 'RANDOM_WALK'
    tc = N.new('ShaderNodeTexCoord')
    nz = N.new('ShaderNodeTexNoise')
    nz.inputs['Scale'].default_value = 2.5
    nz.inputs['Detail'].default_value = 4.0
    L.new(tc.outputs['Object'], nz.inputs['Vector'])
    ramp = N.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.3
    ramp.color_ramp.elements[0].color = (0.62, 0.42, 0.45, 1)
    ramp.color_ramp.elements[1].position = 0.75
    ramp.color_ramp.elements[1].color = (0.8, 0.67, 0.66, 1)
    L.new(nz.outputs['Fac'], ramp.inputs['Fac'])
    L.new(ramp.outputs['Color'], p.inputs['Base Color'])
    p.inputs['Subsurface Weight'].default_value = 1.0
    p.inputs['Subsurface Radius'].default_value = (1.0, 0.55, 0.4)
    p.inputs['Subsurface Scale'].default_value = 0.09
    p.inputs['Roughness'].default_value = 0.42
    p.inputs['Coat Weight'].default_value = 0.35
    p.inputs['Coat Roughness'].default_value = 0.2
    bump = N.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.25
    vo = N.new('ShaderNodeTexVoronoi')
    vo.inputs['Scale'].default_value = 9.0
    L.new(tc.outputs['Object'], vo.inputs['Vector'])
    L.new(vo.outputs['Distance'], bump.inputs['Height'])
    L.new(bump.outputs['Normal'], p.inputs['Normal'])
    L.new(p.outputs['BSDF'], out.inputs['Surface'])
    return m


def mat_wall(name):
    m = bpy.data.materials.new(name)
    t, N, L = nt(m)
    out = N.new('ShaderNodeOutputMaterial')
    p = N.new('ShaderNodeBsdfPrincipled')
    p.subsurface_method = 'BURLEY'          # open surface: no volume walk
    tc = N.new('ShaderNodeTexCoord')
    mp = N.new('ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (1.0, 0.35, 1.0)   # stretch along the vessel
    L.new(tc.outputs['Object'], mp.inputs['Vector'])
    nz = N.new('ShaderNodeTexNoise')
    nz.inputs['Scale'].default_value = 1.6
    nz.inputs['Detail'].default_value = 5.0
    nz.inputs['Roughness'].default_value = 0.55
    L.new(mp.outputs['Vector'], nz.inputs['Vector'])
    ramp = N.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.34
    ramp.color_ramp.elements[0].color = (0.2, 0.006, 0.04, 1)
    ramp.color_ramp.elements[1].position = 0.88
    ramp.color_ramp.elements[1].color = (0.95, 0.26, 0.30, 1)
    e = ramp.color_ramp.elements.new(0.58)
    e.color = (0.62, 0.04, 0.11, 1)
    L.new(nz.outputs['Fac'], ramp.inputs['Fac'])
    L.new(ramp.outputs['Color'], p.inputs['Base Color'])
    p.inputs['Subsurface Weight'].default_value = 0.8
    p.inputs['Subsurface Radius'].default_value = (1.0, 0.25, 0.15)
    p.inputs['Subsurface Scale'].default_value = 0.25
    p.inputs['Roughness'].default_value = 0.22
    p.inputs['Coat Weight'].default_value = 0.8
    p.inputs['Coat Roughness'].default_value = 0.08
    # fine wet bump: endothelial cell cobbles + stretched fibres
    vo = N.new('ShaderNodeTexVoronoi')
    vo.inputs['Scale'].default_value = 7.0
    L.new(mp.outputs['Vector'], vo.inputs['Vector'])
    nz2 = N.new('ShaderNodeTexNoise')
    nz2.inputs['Scale'].default_value = 5.0
    nz2.inputs['Detail'].default_value = 4.0
    L.new(mp.outputs['Vector'], nz2.inputs['Vector'])
    add = N.new('ShaderNodeMath')
    add.operation = 'ADD'
    L.new(vo.outputs['Distance'], add.inputs[0])
    L.new(nz2.outputs['Fac'], add.inputs[1])
    bump = N.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.35
    bump.inputs['Distance'].default_value = 0.05
    L.new(add.outputs[0], bump.inputs['Height'])
    L.new(bump.outputs['Normal'], p.inputs['Normal'])
    # translucency: outside lights shine through the tissue
    tr = N.new('ShaderNodeBsdfTranslucent')
    L.new(ramp.outputs['Color'], tr.inputs['Color'])
    L.new(bump.outputs['Normal'], tr.inputs['Normal'])
    mixs = N.new('ShaderNodeMixShader')
    mixs.inputs['Fac'].default_value = 0.14
    L.new(p.outputs['BSDF'], mixs.inputs[1])
    L.new(tr.outputs['BSDF'], mixs.inputs[2])
    # faint self glow = light diffusing through tissue from all around
    em = N.new('ShaderNodeEmission')
    L.new(ramp.outputs['Color'], em.inputs['Color'])
    em.inputs['Strength'].default_value = 0.03
    adds = N.new('ShaderNodeAddShader')
    L.new(mixs.outputs[0], adds.inputs[0])
    L.new(em.outputs[0], adds.inputs[1])
    L.new(adds.outputs[0], out.inputs['Surface'])
    return m


def mat_plasma(name):
    m = bpy.data.materials.new(name)
    t, N, L = nt(m)
    out = N.new('ShaderNodeOutputMaterial')
    v = N.new('ShaderNodeVolumePrincipled')
    v.inputs['Color'].default_value = (0.7, 0.3, 0.17, 1)
    v.inputs['Density'].default_value = 0.05
    v.inputs['Anisotropy'].default_value = 0.55
    v.inputs['Absorption Color'].default_value = (1.0, 0.55, 0.35, 1)
    v.inputs['Emission Strength'].default_value = 0.09
    v.inputs['Emission Color'].default_value = (1.0, 0.30, 0.05, 1)
    L.new(v.outputs['Volume'], out.inputs['Volume'])
    return m


# ------------------------------------------------------------------ geometry nodes
def flow_nodegroup(cell_ob):
    """Points carry: position=(x, y0, z), v (Poiseuille speed), axis, rate, phase, scl, var.
    y(t) = wrap(y0 + v * t_eff(t)); rotation = axis-angle(axis, phase + rate*t)."""
    g = bpy.data.node_groups.new('Flow_' + cell_ob.name, 'GeometryNodeTree')
    g.interface.new_socket('Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    g.interface.new_socket('Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    N, L = g.nodes, g.links
    gi, go = N.new('NodeGroupInput'), N.new('NodeGroupOutput')

    def math_(op, a, b=None):
        n = N.new('ShaderNodeMath')
        n.operation = op
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                L.new(v, n.inputs[i])
        return n.outputs[0]

    def attr(name, typ='FLOAT'):
        n = N.new('GeometryNodeInputNamedAttribute')
        n.data_type = typ
        n.inputs['Name'].default_value = name
        return n.outputs['Attribute']

    time = N.new('GeometryNodeInputSceneTime')
    t = math_('DIVIDE', time.outputs['Frame'], float(FPS))
    te = math_('ADD', t, math_('MULTIPLY', math_('SINE', math_('MULTIPLY', t, 2 * math.pi * HB)), SURGE))
    pos = N.new('GeometryNodeInputPosition')
    sep = N.new('ShaderNodeSeparateXYZ')
    L.new(pos.outputs[0], sep.inputs[0])
    y = math_('ADD', sep.outputs['Y'], math_('MULTIPLY', attr('v'), te))
    y = math_('ADD', math_('FLOORED_MODULO', math_('SUBTRACT', y, Y0), LWRAP), Y0)
    comb = N.new('ShaderNodeCombineXYZ')
    L.new(sep.outputs['X'], comb.inputs['X'])
    L.new(y, comb.inputs['Y'])
    L.new(sep.outputs['Z'], comb.inputs['Z'])
    sp = N.new('GeometryNodeSetPosition')
    L.new(gi.outputs['Geometry'], sp.inputs['Geometry'])
    L.new(comb.outputs[0], sp.inputs['Position'])
    ang = math_('ADD', attr('phase'), math_('MULTIPLY', attr('rate'), t))
    aa = N.new('FunctionNodeAxisAngleToRotation')
    L.new(attr('axis', 'FLOAT_VECTOR'), aa.inputs['Axis'])
    L.new(ang, aa.inputs['Angle'])
    oi = N.new('GeometryNodeObjectInfo')
    oi.inputs['As Instance'].default_value = True
    oi.inputs['Object'].default_value = cell_ob
    iop = N.new('GeometryNodeInstanceOnPoints')
    L.new(sp.outputs[0], iop.inputs['Points'])
    L.new(oi.outputs['Geometry'], iop.inputs['Instance'])
    L.new(aa.outputs[0], iop.inputs['Rotation'])
    sc = N.new('ShaderNodeCombineXYZ')
    s = attr('scl')
    for k in 'XYZ':
        L.new(s, sc.inputs[k])
    L.new(sc.outputs[0], iop.inputs['Scale'])
    L.new(iop.outputs[0], go.inputs[0])
    return g


def pulse_nodegroup():
    """Heartbeat as a travelling wave: radial scale = 1 + A*shape(2pi*(HB*t - y/lambda))."""
    g = bpy.data.node_groups.new('WallPulse', 'GeometryNodeTree')
    g.interface.new_socket('Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    g.interface.new_socket('Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    N, L = g.nodes, g.links
    gi, go = N.new('NodeGroupInput'), N.new('NodeGroupOutput')

    def math_(op, a, b=None):
        n = N.new('ShaderNodeMath')
        n.operation = op
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                L.new(v, n.inputs[i])
        return n.outputs[0]

    time = N.new('GeometryNodeInputSceneTime')
    t = math_('DIVIDE', time.outputs['Frame'], float(FPS))
    pos = N.new('GeometryNodeInputPosition')
    sep = N.new('ShaderNodeSeparateXYZ')
    L.new(pos.outputs[0], sep.inputs[0])
    ph = math_('MULTIPLY', math_('SUBTRACT', math_('MULTIPLY', t, HB), math_('DIVIDE', sep.outputs['Y'], PULSE_LAMBDA)), 2 * math.pi)
    s01 = math_('ADD', math_('MULTIPLY', math_('SINE', ph), 0.5), 0.5)
    shape = math_('POWER', s01, 2.5)                 # quick systolic swell, long relax
    k = math_('ADD', math_('MULTIPLY', shape, PULSE_AMP), 1.0 - PULSE_AMP * 0.3)
    comb = N.new('ShaderNodeCombineXYZ')
    L.new(math_('MULTIPLY', sep.outputs['X'], k), comb.inputs['X'])
    L.new(sep.outputs['Y'], comb.inputs['Y'])
    L.new(math_('MULTIPLY', sep.outputs['Z'], k), comb.inputs['Z'])
    sp = N.new('GeometryNodeSetPosition')
    L.new(gi.outputs[0], sp.inputs['Geometry'])
    L.new(comb.outputs[0], sp.inputs['Position'])
    L.new(sp.outputs[0], go.inputs[0])
    return g


def points_object(name, cells, coll):
    """cells: list of dicts with x,y,z,v,axis,rate,phase,scl,var."""
    me = bpy.data.meshes.new(name)
    me.from_pydata([(c['x'], c['y'], c['z']) for c in cells], [], [])
    for key, typ in (('v', 'FLOAT'), ('rate', 'FLOAT'), ('phase', 'FLOAT'), ('scl', 'FLOAT'), ('var', 'FLOAT')):
        a = me.attributes.new(key, typ, 'POINT')
        a.data.foreach_set('value', [c[key] for c in cells])
    a = me.attributes.new('axis', 'FLOAT_VECTOR', 'POINT')
    a.data.foreach_set('vector', [k for c in cells for k in c['axis']])
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    return ob


# ------------------------------------------------------------------ hero + camera paths (pure functions of time)
def cam_pos(t):
    return Vector((CAM_X, CAM_V * t, CAM_Z))


def smooth(a, b, x):
    x = min(1.0, max(0.0, (x - a) / (b - a)))
    return x * x * (3 - 2 * x)


def hero_pos(t):
    """Hero RBC rides a streamline inside the camera's clear lane, a little faster than the
    camera: slides in big and soft from the lower-left edge, settles in front of the lens."""
    c = cam_pos(t)
    u = min(1.0, max(0.0, t / 5.5))
    e = 1 - (1 - u) ** 2.2
    ahead = 0.45 + 0.78 * u + 0.25 * SURGE * math.sin(2 * math.pi * HB * t)
    return Vector((c.x - 0.30 + 0.36 * e, c.y + ahead, c.z - 0.34 + 0.52 * e))


def hero_rot(t):
    q0 = Quaternion(Vector((1, 0, 0)), math.radians(58))             # dimpled face toward the lens
    qz = Quaternion(Vector((0, 0, 1)), 0.75 * math.sin(0.75 * t - 0.6))  # slow rocking tumble
    qx = Quaternion(Vector((1, 0, 0)), 0.38 * math.sin(1.1 * t + 0.4))
    qy = Quaternion(Vector((0, 1, 0)), 0.35 * t - 0.6)               # roll about the flow axis
    return qy @ qz @ qx @ q0


def focus_pos(t):
    """Rack focus: mid-field cells first, then pull to the hero and stay on it."""
    c = cam_pos(t)
    far = c + Vector((0, 3.4, 0.0))
    k = smooth(1.15, 2.05, t)
    return far.lerp(hero_pos(t), k)


# ------------------------------------------------------------------ build
def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = FPS
    sc.frame_start, sc.frame_end = 1, NFRAMES
    coll = sc.collection
    rnd = random.Random(20261208)

    # ---- prototypes (hidden from render, only instanced)
    proto = bpy.data.collections.new('proto')
    sc.collection.children.link(proto)
    rbc = bpy.data.objects.new('RBC', rbc_mesh('RBC'))
    rbc.data.materials.append(mat_rbc('rbc'))
    wbc = bpy.data.objects.new('WBC', wbc_mesh('WBC'))
    wbc.data.materials.append(mat_wbc('wbc'))
    for o in (rbc, wbc):
        proto.objects.link(o)
        o.hide_render = True
        o.hide_viewport = True

    # ---- red cells: rejection-sample streamlines, Poiseuille speed from radius
    cells = []
    n_rbc = 400
    tries = 0
    while len(cells) < n_rbc and tries < 100000:
        tries += 1
        r = 0.80 * math.sqrt(rnd.random())
        th = rnd.random() * 2 * math.pi
        x, z = r * math.cos(th), r * math.sin(th)
        if math.hypot(x - CAM_X, z - CAM_Z) < CLEAR:     # keep the camera lane free: nothing can clip the lens
            continue
        y = Y0 + rnd.random() * LWRAP
        ax = Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1))).normalized()
        shear = 2 * VMAX * BLUNT * r / R_VESSEL ** 2      # |dv/dr|: tumbling rate follows local shear (Jeffery orbits)
        cells.append(dict(x=x, y=y, z=z,
                          v=poiseuille(r) * rnd.uniform(0.9, 1.1),
                          axis=tuple(ax),
                          rate=(0.35 + 0.5 * shear) * rnd.uniform(0.6, 1.5) * rnd.choice((-1, 1)),
                          phase=rnd.random() * 6.283,
                          scl=R_RBC * rnd.uniform(0.9, 1.1),
                          var=rnd.random()))
    pts = points_object('RBC_points', cells, coll)
    md = pts.modifiers.new('flow', 'NODES')
    md.node_group = flow_nodegroup(rbc)

    # ---- white cells: few, pale, near the wall, rolling slowly (marginated leukocytes)
    wcells = []
    wspec = [(0.66, 2.35, 4.4), (0.64, 0.55, 6.8), (0.67, 4.2, 8.5), (0.65, 1.3, 12.0), (0.66, 5.4, 16.0), (0.64, 3.1, 21.0)]
    for r, th, y in wspec:
        ax = Vector((-math.sin(th), 0.0, math.cos(th)))     # roll about the tangential axis
        v = poiseuille(r) * 0.55
        wcells.append(dict(x=r * math.cos(th), y=y, z=r * math.sin(th), v=v,
                           axis=tuple(ax), rate=v / R_WBC * 0.6, phase=rnd.random() * 6.28,
                           scl=R_WBC * rnd.uniform(0.92, 1.08), var=rnd.random()))
    wpts = points_object('WBC_points', wcells, coll)
    md = wpts.modifiers.new('flow', 'NODES')
    md.node_group = flow_nodegroup(wbc)

    # ---- hero red cell (own object, finer mesh)
    hero = bpy.data.objects.new('Hero', rbc_mesh('HeroRBC', 48, 96))
    hero.data.materials.append(mat_rbc('rbc_hero', hero=True))
    coll.objects.link(hero)
    hero.scale = (R_RBC * 1.06,) * 3
    hero.rotation_mode = 'QUATERNION'

    # ---- vessel wall
    wall = bpy.data.objects.new('Wall', wall_mesh('Wall'))
    wall.data.materials.append(mat_wall('wall'))
    coll.objects.link(wall)
    md = wall.modifiers.new('pulse', 'NODES')
    md.node_group = pulse_nodegroup()
    wall.visible_shadow = False        # tissue is back-lit: outside lights reach the cells

    # ---- plasma volume (fills the lumen, a bit larger than the wall so the wall bounds it visually)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=48, radius1=1.25, radius2=1.25, depth=LWRAP + 8)
    me = bpy.data.meshes.new('Plasma')
    bm.to_mesh(me)
    bm.free()
    plasma = bpy.data.objects.new('Plasma', me)
    plasma.rotation_euler = (math.radians(90), 0, 0)
    plasma.location = (0, (Y0 + Y1) / 2, 0)
    plasma.data.materials.append(mat_plasma('plasma'))
    coll.objects.link(plasma)
    plasma.visible_shadow = False

    # ---- camera rig
    rig = bpy.data.objects.new('Rig', None)
    coll.objects.link(rig)
    cam_d = bpy.data.cameras.new('Cam')
    cam = bpy.data.objects.new('Cam', cam_d)
    coll.objects.link(cam)
    cam.parent = rig
    cam_d.sensor_fit = 'VERTICAL'
    cam_d.sensor_height = 36.0
    cam_d.lens = 27.0
    cam_d.clip_start = 0.02
    cam_d.clip_end = 80
    cam.rotation_mode = 'XYZ'
    foc = bpy.data.objects.new('Focus', None)
    coll.objects.link(foc)
    cam_d.dof.use_dof = True
    cam_d.dof.focus_object = foc
    cam_d.dof.aperture_fstop = 0.42
    cam_d.dof.aperture_blades = 0
    sc.camera = cam

    # ---- lights (ride with the rig so the lighting composition holds through the move)
    def area(name, loc, target, size, power, color, sizey=None):
        ld = bpy.data.lights.new(name, 'AREA')
        ld.shape = 'RECTANGLE' if sizey else 'DISK'
        ld.size = size
        if sizey:
            ld.size_y = sizey
        ld.energy = 0.0 if name in os.environ.get('OFF', '').split(',') else power
        ld.color = color
        ld.volume_factor = 0.0   # lights do not scatter in plasma: cell shadow shafts read as dirty smudges at this spp
        o = bpy.data.objects.new(name, ld)
        coll.objects.link(o)
        o.parent = rig
        o.location = loc
        d = Vector(target) - Vector(loc)
        o.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
        if name == 'Back':
            o.visible_camera = False
        if name == 'Kick':
            ld.transmission_factor = 0.0
            ld.specular_factor = 0.35
        if name in ('RimL', 'RimR'):
            ld.transmission_factor = 0.3    # tissue glows where they sit, without a white hot spot
        if name in ('Key', 'Fill'):
            ld.use_shadow = False     # no cell shadows blotching the wall
            ld.transmission_factor = 0.0   # and no hot spot where it sits behind the translucent wall
        return o

    # back/rim lights outside the tissue, ahead of the lens, aimed back toward it
    area('RimL', (-2.6, 3.4, 1.6), (0.0, 0.9, -0.1), 1.6, 320, (1.0, 0.86, 0.74))
    area('RimR', (2.7, 4.6, -0.4), (0.0, 1.2, 0.0), 1.8, 210, (1.0, 0.70, 0.55))
    area('Back', (0.25, 13.0, 0.35), (0.0, 0.0, 0.0), 2.3, 160, (1.0, 0.45, 0.14))
    # soft cool-ish fill from behind the lens so faces are not black
    area('Fill', (0.9, -1.4, -0.9), (0.0, 1.2, -0.1), 1.6, 3, (1.0, 0.8, 0.8))
    area('Key', (-1.5, 0.75, 1.2), (0.0, 0.95, 0.0), 0.7, 62, (1.0, 0.95, 0.9))

    # kicker just behind the hero's resting spot: glowing rim on the focal cell
    area('Kick', (0.5, 2.0, 0.5), (0.05, 0.95, 0.05), 0.5, 16, (1.0, 0.78, 0.6))

    # ---- world: dim warm ambient
    w = bpy.data.worlds.new('W')
    sc.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes['Background']
    bg.inputs['Color'].default_value = (0.5, 0.08, 0.05, 1)
    bg.inputs['Strength'].default_value = 0.03

    # ---- animation: bake analytic paths as linear keys every frame (+1 each side for motion blur)
    for f in range(0, NFRAMES + 2):
        t = f / FPS
        rig.location = cam_pos(t)
        rig.keyframe_insert('location', frame=f)
        # gentle hand-of-the-current sway while aiming a little toward the axis
        cam.rotation_euler = (math.radians(90 + 4.5 + 0.7 * math.sin(0.8 * t)),
                              0.0,
                              math.radians(3.0 + 1.0 * math.sin(0.55 * t + 1.0)))
        cam.keyframe_insert('rotation_euler', frame=f)
        hero.location = hero_pos(t)
        hero.rotation_quaternion = hero_rot(t)
        hero.keyframe_insert('location', frame=f)
        hero.keyframe_insert('rotation_quaternion', frame=f)
        foc.location = focus_pos(t)
        foc.keyframe_insert('location', frame=f)
    for ob in (rig, cam, hero, foc):
        ad = ob.animation_data
        act = ad.action
        fcs = []
        try:
            fcs = list(act.fcurves)
        except Exception:
            for layer in act.layers:
                for strip in layer.strips:
                    for bag in strip.channelbags:
                        fcs += list(bag.fcurves)
        for fc in fcs:
            for kp in fc.keyframe_points:
                kp.interpolation = 'LINEAR'

    if os.environ.get('NOVOL'):
        plasma.hide_render = True
    setup_render(sc)
    if os.environ.get('NOMB'):
        sc.render.use_motion_blur = False
    if os.environ.get('NOCOMP'):
        sc.render.use_compositing = False
    return sc


def use_gpu(cycles):
    """Use the first GPU backend this machine has (Metal on a Mac, OptiX/CUDA/HIP/oneAPI elsewhere), else the CPU.
    Only Metal on an Apple M4 was measured; the others are untested."""
    try:
        prefs = bpy.context.preferences.addons['cycles'].preferences
    except Exception:
        cycles.device = 'CPU'; return 'CPU'
    for kind in ('METAL', 'OPTIX', 'CUDA', 'HIP', 'ONEAPI'):
        try:
            prefs.compute_device_type = kind
        except Exception:
            continue
        prefs.get_devices()
        if any(d.type == kind for d in prefs.devices):
            for d in prefs.devices:
                d.use = (d.type == kind)
            cycles.device = 'GPU'
            return kind
    cycles.device = 'CPU'
    return 'CPU'


def setup_render(sc):
    r = sc.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = W, H, SCALE
    r.image_settings.file_format = 'PNG'
    r.image_settings.color_mode = 'RGB'
    r.image_settings.compression = 30
    r.film_transparent = False
    sc.view_settings.view_transform = os.environ.get('VIEW', 'Standard')
    try:
        sc.view_settings.look = os.environ.get('LOOK', 'Medium High Contrast')
    except Exception as e:
        print('LOOK', e)
    sc.view_settings.exposure = float(os.environ.get('EXPO', '-0.55'))
    r.use_motion_blur = True
    r.motion_blur_shutter = 0.5
    if ENGINE == 'CYCLES':
        r.engine = 'CYCLES'
        c = sc.cycles
        use_gpu(c)
        c.samples = SPP
        c.use_adaptive_sampling = False
        c.use_denoising = True
        c.denoiser = 'OPENIMAGEDENOISE'
        c.denoising_input_passes = 'RGB_ALBEDO_NORMAL'
        c.denoising_prefilter = 'ACCURATE'
        try:
            c.denoising_use_gpu = True
        except Exception:
            pass
        c.max_bounces = 5
        c.diffuse_bounces = 2
        c.glossy_bounces = 3
        c.transmission_bounces = 3
        c.volume_bounces = 1
        c.caustics_reflective = False
        c.caustics_refractive = False
        c.sample_clamp_direct = 12.0
        c.sample_clamp_indirect = 4.0
        c.blur_glossy = 0.5
    else:
        r.engine = 'BLENDER_EEVEE'
        e = sc.eevee
        e.taa_render_samples = SPP
        e.use_raytracing = True
        e.ray_tracing_method = 'SCREEN'
        e.ray_tracing_options.resolution_scale = '1'
        e.ray_tracing_options.trace_max_roughness = 0.5
        e.use_fast_gi = True
        e.use_shadows = True
        e.shadow_ray_count = 2
        e.shadow_step_count = 6
        e.use_bokeh_jittered = True          # real aperture sampling, converges with TAA samples
        e.bokeh_overblur = 8.0
        e.bokeh_max_size = 200.0
        e.volumetric_tile_size = '2'
        e.volumetric_samples = 96
        e.use_volume_custom_range = True
        e.volumetric_start = 0.02
        e.volumetric_end = 36.0
        e.use_volumetric_shadows = False
        e.motion_blur_steps = int(os.environ.get('MBSTEPS', '1'))
        e.motion_blur_max = 48
        for m in bpy.data.materials:
            m.use_sss_translucency = True
    setup_comp(sc)


def setup_comp(sc):
    """Bloom on highlights in scene-linear + soft vignette."""
    try:
        g = bpy.data.node_groups.new('Comp', 'CompositorNodeTree')
        g.interface.new_socket('Image', in_out='OUTPUT', socket_type='NodeSocketColor')
        N, L = g.nodes, g.links
        rl = N.new('CompositorNodeRLayers')
        rl.scene = sc
        gl = N.new('CompositorNodeGlare')
        gl.inputs['Type'].default_value = 'Bloom'
        gl.inputs['Threshold'].default_value = 2.0
        gl.inputs['Strength'].default_value = 0.2
        gl.inputs['Size'].default_value = 0.55
        L.new(rl.outputs['Image'], gl.inputs['Image'])
        out = N.new('NodeGroupOutput')
        L.new(gl.outputs['Image'], out.inputs[0])
        sc.compositing_node_group = g
        sc.render.use_compositing = True
    except Exception as e:
        print('COMP FAILED', e)


def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    sc = build()
    if not argv:
        return
    if argv[0] == 'still':
        sc.frame_set(int(argv[1]))
        os.makedirs(os.path.dirname(os.path.abspath(argv[2])), exist_ok=True)
        sc.render.filepath = os.path.abspath(argv[2])
        bpy.ops.render.render(write_still=True)
    elif argv[0] == 'render':
        a, b, d = int(argv[1]), int(argv[2]), os.path.abspath(argv[3])
        os.makedirs(d, exist_ok=True)
        sc.frame_start, sc.frame_end = a, b
        sc.render.filepath = os.path.join(d, 'f_')
        bpy.ops.render.render(animation=True)
    elif argv[0] == 'save':
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(argv[1]))


main()
