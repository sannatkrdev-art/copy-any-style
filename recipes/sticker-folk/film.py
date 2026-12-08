# sticker-folk: villager hauls a bucket at a stone well, golden hour.
# Whole scene is built from nothing; every frame is a pure function of the frame number.
#   blender -b --factory-startup -P film.py -- still <frame> <out.png>
#   blender -b --factory-startup -P film.py -- render <start> <end> <dir>
#   blender -b --factory-startup -P film.py -- frames <dir> <f1> <f2> ...   (a list of frames for a contact sheet)
# Paths may be relative to the folder you run from.
# env: SF_ENGINE=CYCLES|EEVEE (default CYCLES)  SF_SAMPLES=<n> (default 16)  SF_VOLUME=0|1 (default 0, the volume
#      box doubled the render time and veiled the picture)  SF_SCALE=<percent>  SF_POST=0 (no bloom/vignette/caption)
#      SF_FONT=<path to a bold .ttf for the caption>  SF_TMP=<folder for the caption overlays; default a temp folder>
# Measured on an Apple M4: Cycles 16 samples + denoise, about 5 s per frame.
import bpy, bmesh, sys, os, math, time, tempfile, atexit, shutil
import numpy as np
from math import sin, cos, pi, radians, sqrt
from mathutils import Vector, Matrix, Euler, noise as mnoise

T0 = time.time()
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ["still", "85", os.path.join("out", "still.png")]
MODE = argv[0]
ENGINE = os.environ.get("SF_ENGINE", "CYCLES").upper()
SAMPLES = int(os.environ.get("SF_SAMPLES", "16"))
USE_VOLUME = os.environ.get("SF_VOLUME", "0") == "1"
SCALE = int(os.environ.get("SF_SCALE", "100"))
TMP = os.environ.get("SF_TMP")
if TMP:
    os.makedirs(TMP, exist_ok=True)
else:
    TMP = tempfile.mkdtemp(prefix="cine3d_sf_")
    atexit.register(shutil.rmtree, TMP, True)

FPS, NF, RW, RH = 30, 170, 720, 1280

# ---------------------------------------------------------------- scene reset
for blk in (bpy.data.objects, bpy.data.meshes, bpy.data.curves, bpy.data.lights, bpy.data.cameras, bpy.data.materials):
    for b in list(blk):
        blk.remove(b)
scene = bpy.context.scene
COL = scene.collection
RNG = np.random.default_rng(7)


def lerp(a, b, t): return a + (b - a) * t
def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def sstep(a, b, x):
    t = clamp((x - a) / (b - a)); return t * t * (3 - 2 * t)
def np_sstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)

# ---------------------------------------------------------------- layout constants
SUN_AZ, SUN_EL = radians(9.0), radians(8.5)
SUN_DIR = Vector((sin(SUN_AZ) * cos(SUN_EL), cos(SUN_AZ) * cos(SUN_EL), sin(SUN_EL)))   # towards the sun
HAZE_COL = (1.0, 0.56, 0.26)
HAZE_GAIN = 0.95
V = Vector((-0.32, -0.05, 0.0))            # villager feet
WC = Vector((0.62, 0.55, 0.0))             # well centre
DFWD = (WC - V).normalized()               # villager faces the well
DRIGHT = Vector((DFWD.y, -DFWD.x, 0.0))
PULLEY = Vector((WC.x, WC.y, 1.82))
PUL_R = 0.075
G_LOW = V + DFWD * 0.22 + Vector((0, 0, 0.74))
RDIR = (G_LOW - PULLEY).normalized()       # rope direction pulley -> hands
L_LOW = (G_LOW - PULLEY).length
STROKE = 0.40
L_HIGH = L_LOW - STROKE
SIDE_H = Vector((RDIR.x, RDIR.y, 0)).normalized()
HUT = Vector((-2.5, 6.4, 0.0))
TREE = Vector((5.0, 8.6, 0.0))
PATH = np.array([(-0.9, -9.0), (-0.55, -3.0), (0.1, -0.7), (0.15, 1.2), (-0.7, 3.0), (-1.75, 4.6)])
HEAVES = [22, 66, 110]
H_DUR, R_DUR = 24, 10
Z0 = 0.36                                  # bucket handle apex height at start
CAM0, CAM1 = Vector((0.20, -4.70, 0.50)), Vector((0.06, -3.95, 0.60))
AIM0, AIM1 = Vector((-0.02, 0.2, 1.0)), Vector((-0.04, 0.2, 1.06))


def dirt_mask(x, y):
    x = np.asarray(x, dtype=np.float64); y = np.asarray(y, dtype=np.float64)
    d = np.full(x.shape, 1e9)
    for i in range(len(PATH) - 1):
        a, b = PATH[i], PATH[i + 1]
        ab = b - a
        t = np.clip(((x - a[0]) * ab[0] + (y - a[1]) * ab[1]) / (ab @ ab), 0, 1)
        d = np.minimum(d, np.hypot(x - (a[0] + t * ab[0]), y - (a[1] + t * ab[1])))
    wob = 0.16 * np.sin(1.7 * x + 0.3) * np.sin(2.3 * y + 1.1) + 0.07 * np.sin(5.1 * x + 2) * np.sin(4.3 * y)
    m = np_sstep(0.95, 0.40, d + wob)
    m = np.maximum(m, np_sstep(1.75, 1.05, np.hypot(x - 0.25, y - 0.3) + wob))      # clearing round the well
    m = np.maximum(m, np_sstep(2.7, 2.0, np.hypot(x - HUT.x, y - HUT.y) + wob))      # apron round the hut
    return m


def ground_h(x, y):
    x = np.asarray(x, dtype=np.float64); y = np.asarray(y, dtype=np.float64)
    r = np.hypot(x, y)
    roll = 0.28 * np.sin(x * 0.21 + 1) * np.sin(y * 0.17 + 2) + 0.12 * np.sin(x * 0.5 + .5) * np.sin(y * .43)
    return roll * np_sstep(5.0, 16.0, r) + 0.02 * np.maximum(y - 14, 0)


# ---------------------------------------------------------------- materials
def _ident(sockets, ident):
    for s in sockets:
        if s.identifier == ident:
            return s
    raise KeyError(ident)


def new_mat(name):
    m = bpy.data.materials.new(name)
    try: m.use_nodes = True
    except Exception: pass
    m.node_tree.nodes.clear()
    return m, m.node_tree.nodes, m.node_tree.links


def add_haze(N, L, shader_socket, out):
    cd = N.new("ShaderNodeCameraData")
    mr = N.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 7.0
    mr.inputs["From Max"].default_value = 120.0
    mr.inputs["To Min"].default_value = 0.0
    mr.inputs["To Max"].default_value = 1.0
    L.new(cd.outputs["View Distance"], mr.inputs["Value"])
    pw = N.new("ShaderNodeMath"); pw.operation = 'POWER'; pw.inputs[1].default_value = 0.62
    L.new(mr.outputs[0], pw.inputs[0])
    mu = N.new("ShaderNodeMath"); mu.operation = 'MULTIPLY'; mu.inputs[1].default_value = 0.93
    L.new(pw.outputs[0], mu.inputs[0])
    em = N.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*HAZE_COL, 1); em.inputs["Strength"].default_value = HAZE_GAIN
    mx = N.new("ShaderNodeMixShader")
    L.new(mu.outputs[0], mx.inputs[0]); L.new(shader_socket, mx.inputs[1]); L.new(em.outputs[0], mx.inputs[2])
    L.new(mx.outputs[0], out.inputs["Surface"])


def painted(name, c1, c2, scale=4.0, rough=0.85, transl=0.0, transl_col=None, objrand=0.0, bump=0.25,
            attr=None, stretch=(1, 1, 1), spec=0.25, dab=0.14, haze=True, mask_attr=None, c3=None, c4=None, emit=0.0):
    """Painted-looking lit material: two tones mixed by large noise, fine 'dab' value noise, optional
    per-object variation, optional vertex-colour base, optional translucency, distance haze."""
    m, N, L = new_mat(name)
    out = N.new("ShaderNodeOutputMaterial")
    tc = N.new("ShaderNodeTexCoord")
    mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = stretch
    L.new(tc.outputs["Object"], mp.inputs["Vector"])
    n1 = N.new("ShaderNodeTexNoise"); n1.inputs["Scale"].default_value = scale; n1.inputs["Detail"].default_value = 4
    n2 = N.new("ShaderNodeTexNoise"); n2.inputs["Scale"].default_value = scale * 5.5; n2.inputs["Detail"].default_value = 3
    L.new(mp.outputs[0], n1.inputs["Vector"]); L.new(mp.outputs[0], n2.inputs["Vector"])
    rp = N.new("ShaderNodeValToRGB")
    rp.color_ramp.elements[0].position = 0.32; rp.color_ramp.elements[0].color = (*c1, 1)
    rp.color_ramp.elements[1].position = 0.68; rp.color_ramp.elements[1].color = (*c2, 1)
    L.new(n1.outputs[0], rp.inputs[0])
    col = rp.outputs[0]
    if mask_attr:      # second pair of tones selected by a vertex attribute (ground: dirt vs grass)
        rp2 = N.new("ShaderNodeValToRGB")
        rp2.color_ramp.elements[0].position = 0.32; rp2.color_ramp.elements[0].color = (*c3, 1)
        rp2.color_ramp.elements[1].position = 0.68; rp2.color_ramp.elements[1].color = (*c4, 1)
        L.new(n1.outputs[0], rp2.inputs[0])
        at = N.new("ShaderNodeAttribute"); at.attribute_name = mask_attr
        ad = N.new("ShaderNodeMath"); ad.operation = 'ADD'
        sc = N.new("ShaderNodeMath"); sc.operation = 'MULTIPLY_ADD'; sc.inputs[1].default_value = 0.5; sc.inputs[2].default_value = -0.25
        L.new(n2.outputs[0], sc.inputs[0]); L.new(at.outputs["Fac"], ad.inputs[0]); L.new(sc.outputs[0], ad.inputs[1])
        ss = N.new("ShaderNodeMapRange"); ss.interpolation_type = 'SMOOTHSTEP'
        ss.inputs["From Min"].default_value = 0.38; ss.inputs["From Max"].default_value = 0.62
        L.new(ad.outputs[0], ss.inputs["Value"])
        mxc = N.new("ShaderNodeMix"); mxc.data_type = 'RGBA'
        L.new(ss.outputs[0], _ident(mxc.inputs, "Factor_Float"))
        L.new(rp.outputs[0], _ident(mxc.inputs, "A_Color")); L.new(rp2.outputs[0], _ident(mxc.inputs, "B_Color"))
        col = _ident(mxc.outputs, "Result_Color")
    if attr:
        at = N.new("ShaderNodeAttribute"); at.attribute_name = attr
        mxc = N.new("ShaderNodeMix"); mxc.data_type = 'RGBA'; mxc.blend_type = 'MULTIPLY'
        _ident(mxc.inputs, "Factor_Float").default_value = 0.35
        L.new(at.outputs["Color"], _ident(mxc.inputs, "A_Color")); L.new(col, _ident(mxc.inputs, "B_Color"))
        col = _ident(mxc.outputs, "Result_Color")
    # value variation: fine dabs and per-object random
    val = N.new("ShaderNodeMath"); val.operation = 'MULTIPLY_ADD'
    val.inputs[1].default_value = 2 * dab; val.inputs[2].default_value = 1.0 - dab
    L.new(n2.outputs[0], val.inputs[0])
    vsock = val.outputs[0]
    hs = N.new("ShaderNodeHueSaturation")
    if objrand > 0:
        oi = N.new("ShaderNodeObjectInfo")
        ov = N.new("ShaderNodeMath"); ov.operation = 'MULTIPLY_ADD'
        ov.inputs[1].default_value = 2 * objrand; ov.inputs[2].default_value = 1.0 - objrand
        L.new(oi.outputs["Random"], ov.inputs[0])
        mm = N.new("ShaderNodeMath"); mm.operation = 'MULTIPLY'
        L.new(vsock, mm.inputs[0]); L.new(ov.outputs[0], mm.inputs[1]); vsock = mm.outputs[0]
        oh = N.new("ShaderNodeMath"); oh.operation = 'MULTIPLY_ADD'
        oh.inputs[1].default_value = 0.05; oh.inputs[2].default_value = 0.475
        L.new(oi.outputs["Random"], oh.inputs[0]); L.new(oh.outputs[0], hs.inputs["Hue"])
    L.new(vsock, hs.inputs["Value"]); L.new(col, hs.inputs["Color"])
    bs = N.new("ShaderNodeBsdfPrincipled")
    L.new(hs.outputs[0], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = rough
    try: bs.inputs["Specular IOR Level"].default_value = spec
    except Exception: pass
    if emit > 0:
        L.new(hs.outputs[0], bs.inputs["Emission Color"]); bs.inputs["Emission Strength"].default_value = emit
    if bump > 0:
        bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = bump; bp.inputs["Distance"].default_value = 0.02
        L.new(n2.outputs[0], bp.inputs["Height"]); L.new(bp.outputs[0], bs.inputs["Normal"])
    sh = bs.outputs[0]
    if transl > 0:
        tr = N.new("ShaderNodeBsdfTranslucent")
        if transl_col:
            tr.inputs["Color"].default_value = (*transl_col, 1)
        else:
            L.new(hs.outputs[0], tr.inputs["Color"])
        mx = N.new("ShaderNodeMixShader"); mx.inputs[0].default_value = transl
        L.new(bs.outputs[0], mx.inputs[1]); L.new(tr.outputs[0], mx.inputs[2]); sh = mx.outputs[0]
    if haze: add_haze(N, L, sh, out)
    else: L.new(sh, out.inputs["Surface"])
    return m


def flat(name, col, strength=1.0):
    m, N, L = new_mat(name)
    out = N.new("ShaderNodeOutputMaterial"); em = N.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*col, 1); em.inputs["Strength"].default_value = strength
    L.new(em.outputs[0], out.inputs["Surface"])
    return m


M = {}
M['ground'] = painted("ground", (0.10, 0.13, 0.035), (0.20, 0.21, 0.05), scale=1.3, rough=0.95, bump=0.5,
                      mask_attr="dirt", c3=(0.34, 0.19, 0.085), c4=(0.56, 0.35, 0.16), dab=0.2)
M['grass'] = painted("grass", (0.8, 0.8, 0.8), (1.1, 1.1, 1.0), scale=0.6, rough=0.7, transl=0.45, attr="col", bump=0, dab=0.05)
M['leaf'] = painted("leaf", (0.8, 0.8, 0.8), (1.1, 1.1, 1.0), scale=0.6, rough=0.65, transl=0.4, attr="col", bump=0, dab=0.05)
M['leafdark'] = painted("leafdark", (0.035, 0.07, 0.02), (0.08, 0.13, 0.03), scale=2.5, rough=0.9)
M['bush'] = painted("bush", (0.07, 0.12, 0.03), (0.17, 0.22, 0.05), scale=3.0, rough=0.9, transl=0.2)
M['wood'] = painted("wood", (0.16, 0.085, 0.04), (0.33, 0.19, 0.09), scale=5, stretch=(1, 1, 0.12), rough=0.8, objrand=0.15)
M['woodx'] = painted("woodx", (0.10, 0.055, 0.028), (0.24, 0.135, 0.065), scale=5, stretch=(0.12, 1, 1), rough=0.8, objrand=0.15)
M['crate'] = painted("crate", (0.36, 0.22, 0.10), (0.58, 0.39, 0.19), scale=6, stretch=(0.15, 1, 1), rough=0.75, objrand=0.2)
M['stone'] = painted("stone", (0.13, 0.115, 0.10), (0.33, 0.28, 0.23), scale=3.5, rough=0.9, objrand=0.28, bump=0.6, dab=0.2)
M['thatch'] = painted("thatch", (0.26, 0.16, 0.06), (0.62, 0.43, 0.17), scale=7, stretch=(1, 1, 0.1), rough=0.9, bump=0.8, dab=0.22, transl=0.12)
M['thatchroof'] = painted("thatchroof", (0.22, 0.13, 0.05), (0.66, 0.45, 0.17), scale=9, stretch=(1, 0.1, 0.1), rough=0.9, bump=0.9, dab=0.25, transl=0.1, haze=False)
M['wall'] = painted("wall", (0.52, 0.36, 0.22), (0.74, 0.58, 0.38), scale=1.6, rough=0.95, bump=0.4)
M['clay'] = painted("clay", (0.42, 0.15, 0.06), (0.66, 0.29, 0.12), scale=3, rough=0.45, spec=0.5, objrand=0.2)
M['sack'] = painted("sack", (0.40, 0.31, 0.18), (0.62, 0.50, 0.31), scale=9, rough=0.95, bump=0.6, objrand=0.15)
M['rope'] = painted("rope", (0.45, 0.32, 0.16), (0.70, 0.55, 0.30), scale=40, rough=0.9, bump=0.5, haze=False)
M['tunic'] = painted("tunic", (0.035, 0.17, 0.20), (0.07, 0.30, 0.31), scale=5, rough=0.85, bump=0.15, haze=False)
M['sash'] = painted("sash", (0.50, 0.10, 0.04), (0.72, 0.20, 0.07), scale=6, rough=0.8, haze=False)
M['scarf'] = painted("scarf", (0.70, 0.56, 0.36), (0.90, 0.78, 0.55), scale=6, rough=0.9, haze=False)
M['legs'] = painted("legs", (0.07, 0.04, 0.03), (0.13, 0.08, 0.05), scale=6, rough=0.8, haze=False)
M['straw'] = painted("straw", (0.50, 0.33, 0.10), (0.86, 0.66, 0.28), scale=14, stretch=(1, 1, 0.3), rough=0.8, bump=0.7, dab=0.2,
                     transl=0.3, haze=False)
M['hill'] = painted("hill", (0.07, 0.12, 0.035), (0.16, 0.20, 0.05), scale=0.08, rough=1.0, bump=0)
M['metal'] = painted("metal", (0.03, 0.03, 0.035), (0.08, 0.07, 0.07), scale=8, rough=0.45, spec=0.6, haze=False)
M['bwood'] = painted("bwood", (0.25, 0.13, 0.055), (0.46, 0.27, 0.12), scale=6, stretch=(1, 1, 0.12), rough=0.6, haze=False)
M['water'] = painted("water", (0.25, 0.42, 0.50), (0.45, 0.62, 0.66), scale=10, rough=0.08, spec=1.0, bump=0.1, haze=False, emit=0.25)
M['skin'] = flat("skin", (1.0, 0.93, 0.82), 5.0)
M['ink'] = flat("ink", (0.018, 0.012, 0.012), 1.0)
M['glow'] = flat("glow", (1.0, 0.50, 0.12), 9.0)
M['mote'] = flat("mote", (1.0, 0.80, 0.45), 5.0)
M['sun'] = flat("sun", (1.0, 0.78, 0.45), 90.0)
M['drop'] = flat("drop", (0.85, 0.95, 1.0), 2.2)


# ---------------------------------------------------------------- mesh helpers
def link(o, parent=None):
    COL.objects.link(o)
    if parent is not None: o.parent = parent
    return o


def finish_mesh(me, smooth=True, sharp=None):
    me.update()
    if smooth:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        if sharp:
            try: me.set_sharp_from_angle(angle=sharp)
            except Exception: pass
    return me


def obj_from(name, verts, faces, mat, smooth=True, parent=None):
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); finish_mesh(me, smooth)
    if mat: me.materials.append(mat)
    return link(bpy.data.objects.new(name, me), parent)


def lathe(profile, segs=32, wob=0.0, seed=0.0):
    verts, faces = [], []
    n = len(profile)
    for j, (r, z) in enumerate(profile):
        for i in range(segs):
            a = 2 * pi * i / segs
            rr = max(r, 1e-4) * (1 + wob * mnoise.noise(Vector((cos(a) * 1.5, sin(a) * 1.5, z * 2 + seed))))
            verts.append((rr * cos(a), rr * sin(a), z))
    for j in range(n - 1):
        for i in range(segs):
            a = j * segs + i; b = j * segs + (i + 1) % segs
            faces.append((a, b, b + segs, a + segs))
    return verts, faces


class MB:
    """bmesh accumulator of bevelled boxes / cylinders / blobs."""
    def __init__(self): self.bm = bmesh.new()

    def box(self, size, loc, rot=(0, 0, 0), bevel=0.012, jit=0.0):
        mtx = Matrix.Translation(loc) @ Euler(rot).to_matrix().to_4x4() @ Matrix.Diagonal((size[0], size[1], size[2], 1))
        r = bmesh.ops.create_cube(self.bm, size=1.0, matrix=mtx)
        vs = r['verts']
        if jit:
            for v in vs:
                v.co += Vector(mnoise.noise_vector(v.co * 3.1 + Vector((1.7, 2.9, 0.3)))) * jit
        if bevel > 0:
            es = list({e for v in vs for e in v.link_edges})
            bmesh.ops.bevel(self.bm, geom=es, offset=min(bevel, min(size) * 0.3), segments=2, affect='EDGES', profile=0.5)

    def cyl(self, r1, r2, depth, loc, rot=(0, 0, 0), segs=14):
        mtx = Matrix.Translation(loc) @ Euler(rot).to_matrix().to_4x4()
        bmesh.ops.create_cone(self.bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=depth, matrix=mtx)

    def blob(self, r, loc, scale=(1, 1, 1), sub=3, jit=0.0, freq=2.0, rot=(0, 0, 0)):
        mtx = Matrix.Translation(loc) @ Euler(rot).to_matrix().to_4x4() @ Matrix.Diagonal((scale[0], scale[1], scale[2], 1))
        r_ = bmesh.ops.create_icosphere(self.bm, subdivisions=sub, radius=r, matrix=mtx)
        if jit:
            c = Vector(loc)
            for v in r_['verts']:
                d = v.co - c
                v.co += d.normalized() * mnoise.noise(v.co * freq + Vector((3.3, 1.1, 7.7))) * jit

    def done(self, name, mat, smooth=True, sharp=radians(38), parent=None, subsurf=0):
        me = bpy.data.meshes.new(name); self.bm.to_mesh(me); self.bm.free()
        finish_mesh(me, smooth, sharp)
        me.materials.append(mat)
        o = link(bpy.data.objects.new(name, me), parent)
        if subsurf:
            md = o.modifiers.new("ss", "SUBSURF"); md.levels = subsurf; md.render_levels = subsurf
        return o


def poly_curve(name, pts, radius, mat, radii=None, res=6, parent=None, caps=True):
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'
    cu.bevel_depth = radius; cu.bevel_resolution = res; cu.use_fill_caps = caps
    sp = cu.splines.new('POLY'); sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        sp.points[i].co = (p[0], p[1], p[2], 1.0)
        if radii: sp.points[i].radius = radii[i]
    cu.materials.append(mat)
    return link(bpy.data.objects.new(name, cu), parent)


def set_curve(o, pts, spline=0):
    sp = o.data.splines[spline]
    for i, p in enumerate(pts):
        sp.points[i].co = (p[0], p[1], p[2], 1.0)


def fast_mesh(name, verts, quads, cols, mat, attr="col"):
    """numpy -> mesh. verts (n,3), quads (m,4) int, cols (n,3)."""
    me = bpy.data.meshes.new(name)
    n, m = len(verts), len(quads)
    me.vertices.add(n); me.loops.add(m * 4); me.polygons.add(m)
    me.vertices.foreach_set("co", verts.astype(np.float32).ravel())
    me.loops.foreach_set("vertex_index", quads.astype(np.int32).ravel())
    me.polygons.foreach_set("loop_start", np.arange(0, m * 4, 4, dtype=np.int32))
    try: me.polygons.foreach_set("loop_total", np.full(m, 4, dtype=np.int32))
    except Exception: pass
    me.update(calc_edges=True)
    me.validate()
    ca = me.color_attributes.new(attr, 'FLOAT_COLOR', 'POINT')
    rgba = np.ones((n, 4), dtype=np.float32); rgba[:, :3] = cols
    ca.data.foreach_set("color", rgba.ravel())
    me.polygons.foreach_set("use_smooth", [True] * m)
    me.materials.append(mat)
    return link(bpy.data.objects.new(name, me))


# ---------------------------------------------------------------- world, sun, sky
def build_world():
    w = bpy.data.worlds.new("sky"); scene.world = w
    try: w.use_nodes = True
    except Exception: pass
    N, L = w.node_tree.nodes, w.node_tree.links; N.clear()
    out = N.new("ShaderNodeOutputWorld"); bg = N.new("ShaderNodeBackground")
    tc = N.new("ShaderNodeTexCoord")
    nm = N.new("ShaderNodeVectorMath"); nm.operation = 'NORMALIZE'; L.new(tc.outputs["Generated"], nm.inputs[0])
    sx = N.new("ShaderNodeSeparateXYZ"); L.new(nm.outputs[0], sx.inputs[0])
    mr = N.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = -0.02; mr.inputs["From Max"].default_value = 0.75
    L.new(sx.outputs["Z"], mr.inputs["Value"])
    rp = N.new("ShaderNodeValToRGB"); e = rp.color_ramp.elements
    e[0].position = 0.0; e[0].color = (1.25, 0.62, 0.22, 1)
    e[1].position = 1.0; e[1].color = (0.04, 0.16, 0.42, 1)
    m1 = e.new(0.2); m1.color = (1.0, 0.50, 0.20, 1)
    m2 = e.new(0.5); m2.color = (0.20, 0.36, 0.56, 1)
    L.new(mr.outputs[0], rp.inputs[0])
    # streaky clouds: noise on the direction projected to a plane, strongest near the horizon
    dv = N.new("ShaderNodeMath"); dv.operation = 'MAXIMUM'; dv.inputs[1].default_value = 0.03; L.new(sx.outputs["Z"], dv.inputs[0])
    px = N.new("ShaderNodeMath"); px.operation = 'DIVIDE'; L.new(sx.outputs["X"], px.inputs[0]); L.new(dv.outputs[0], px.inputs[1])
    py = N.new("ShaderNodeMath"); py.operation = 'DIVIDE'; L.new(sx.outputs["Y"], py.inputs[0]); L.new(dv.outputs[0], py.inputs[1])
    cv = N.new("ShaderNodeCombineXYZ"); L.new(px.outputs[0], cv.inputs[0]); L.new(py.outputs[0], cv.inputs[1])
    cmp_ = N.new("ShaderNodeMapping"); cmp_.inputs["Scale"].default_value = (0.35, 1.3, 1.0); L.new(cv.outputs[0], cmp_.inputs["Vector"])
    cn = N.new("ShaderNodeTexNoise"); cn.inputs["Scale"].default_value = 1.0; cn.inputs["Detail"].default_value = 5
    L.new(cmp_.outputs[0], cn.inputs["Vector"])
    cr = N.new("ShaderNodeMapRange"); cr.interpolation_type = 'SMOOTHSTEP'
    cr.inputs["From Min"].default_value = 0.52; cr.inputs["From Max"].default_value = 0.74; L.new(cn.outputs[0], cr.inputs["Value"])
    ch = N.new("ShaderNodeMapRange"); ch.inputs["From Min"].default_value = 0.03; ch.inputs["From Max"].default_value = 0.14
    L.new(sx.outputs["Z"], ch.inputs["Value"])
    cf = N.new("ShaderNodeMath"); cf.operation = 'MULTIPLY'; L.new(cr.outputs[0], cf.inputs[0]); L.new(ch.outputs[0], cf.inputs[1])
    cf2 = N.new("ShaderNodeMath"); cf2.operation = 'MULTIPLY'; cf2.inputs[1].default_value = 0.9; L.new(cf.outputs[0], cf2.inputs[0])
    cmix = N.new("ShaderNodeMix"); cmix.data_type = 'RGBA'
    L.new(cf2.outputs[0], _ident(cmix.inputs, "Factor_Float")); L.new(rp.outputs[0], _ident(cmix.inputs, "A_Color"))
    _ident(cmix.inputs, "B_Color").default_value = (2.0, 1.05, 0.62, 1)
    # sun glow lobes
    dt = N.new("ShaderNodeVectorMath"); dt.operation = 'DOT_PRODUCT'; L.new(nm.outputs[0], dt.inputs[0]); dt.inputs[1].default_value = SUN_DIR
    mxz = N.new("ShaderNodeMath"); mxz.operation = 'MAXIMUM'; mxz.inputs[1].default_value = 0.0; L.new(dt.outputs["Value"], mxz.inputs[0])
    acc = _ident(cmix.outputs, "Result_Color")
    for pw_, colr in ((14.0, (1.3, 0.62, 0.22)), (160.0, (3.2, 1.9, 0.85)), (1500.0, (9.0, 6.0, 3.0))):
        p = N.new("ShaderNodeMath"); p.operation = 'POWER'; p.inputs[1].default_value = pw_; L.new(mxz.outputs[0], p.inputs[0])
        s = N.new("ShaderNodeVectorMath"); s.operation = 'SCALE'; s.inputs[0].default_value = colr; L.new(p.outputs[0], s.inputs["Scale"])
        a = N.new("ShaderNodeVectorMath"); a.operation = 'ADD'; L.new(acc, a.inputs[0]); L.new(s.outputs[0], a.inputs[1]); acc = a.outputs[0]
    L.new(acc, bg.inputs["Color"]); bg.inputs["Strength"].default_value = 1.0
    L.new(bg.outputs[0], out.inputs["Surface"])


def build_lights():
    sd = bpy.data.lights.new("sun", 'SUN'); sd.energy = 24.0; sd.color = (1.0, 0.56, 0.26); sd.angle = radians(3.5)
    try:
        sd.use_shadow_jitter = True; sd.shadow_jitter_overblur = 12; sd.shadow_filter_radius = 2.0
    except Exception: pass
    so = link(bpy.data.objects.new("sun", sd)); so.rotation_euler = SUN_DIR.to_track_quat('Z', 'Y').to_euler()
    # big soft warm fill from camera-left (stands in for bounce off the bright ground behind camera)
    fd = bpy.data.lights.new("fill", 'AREA'); fd.energy = 200; fd.color = (1.0, 0.80, 0.62); fd.size = 6.0
    try: fd.use_shadow_jitter = True
    except Exception: pass
    fo = link(bpy.data.objects.new("fill", fd)); fo.location = (-4.5, -6.0, 3.6)
    fo.rotation_euler = (fo.location - Vector((0.1, 0.2, 0.9))).to_track_quat('Z', 'Y').to_euler()
    # cool sky kicker from the right
    kd = bpy.data.lights.new("kick", 'AREA'); kd.energy = 90; kd.color = (0.55, 0.72, 1.0); kd.size = 5.0
    ko = link(bpy.data.objects.new("kick", kd)); ko.location = (5.0, -3.0, 4.5)
    ko.rotation_euler = (ko.location - Vector((0.1, 0.2, 0.9))).to_track_quat('Z', 'Y').to_euler()
    for l in (fd, kd):
        try: l.volume_factor = 0.0
        except Exception: pass
    # warm rim kicker from back-right: widens the sun's rim on the character and the well
    rd = bpy.data.lights.new("rim", 'AREA'); rd.energy = 900; rd.color = (1.0, 0.52, 0.22); rd.size = 1.6
    ro = link(bpy.data.objects.new("rim", rd)); ro.location = (4.2, 3.6, 2.3)
    ro.rotation_euler = (ro.location - Vector((-0.1, 0.1, 0.9))).to_track_quat('Z', 'Y').to_euler()
    try: rd.volume_factor = 0.3
    except Exception: pass
    # visible sun disc far away (camera only)
    bm = bmesh.new(); bmesh.ops.create_circle(bm, cap_ends=True, segments=48, radius=1.0)
    me = bpy.data.meshes.new("sundisc"); bm.to_mesh(me); bm.free(); me.materials.append(M['sun'])
    o = link(bpy.data.objects.new("sundisc", me)); D = 420.0
    o.location = SUN_DIR * D; o.scale = (D * math.tan(radians(1.15)),) * 3
    o.rotation_euler = SUN_DIR.to_track_quat('Z', 'Y').to_euler()
    for a in ("visible_diffuse", "visible_glossy", "visible_shadow", "visible_volume_scatter", "visible_transmission"):
        setattr(o, a, False)
    if USE_VOLUME:
        vb = MB(); vb.box((70, 80, 7), (0, 28, 3.0), bevel=0)
        vm, N, L = new_mat("air"); out = N.new("ShaderNodeOutputMaterial"); pv = N.new("ShaderNodeVolumePrincipled")
        pv.inputs["Density"].default_value = float(os.environ.get("SF_DENS", "0.0012")); pv.inputs["Anisotropy"].default_value = 0.72
        pv.inputs["Color"].default_value = (1.0, 0.86, 0.70, 1)
        L.new(pv.outputs[0], out.inputs["Volume"])
        vo = vb.done("air", vm, smooth=False)
        vo.visible_shadow = False


# ---------------------------------------------------------------- environment
def build_ground():
    xs = np.concatenate([np.arange(-40, -6, 0.9), np.arange(-6, 6, 0.075), np.arange(6, 40.01, 0.9)])
    ys = np.concatenate([np.arange(-9, -6.5, 0.4), np.arange(-6.5, 9.5, 0.075), np.arange(9.5, 95.01, 0.9)])
    X, Y = np.meshgrid(xs, ys)
    Z = ground_h(X, Y)
    nx, ny = len(xs), len(ys)
    verts = np.stack([X, Y, Z], -1).reshape(-1, 3)
    i = np.arange(ny - 1)[:, None] * nx + np.arange(nx - 1)[None, :]
    quads = np.stack([i, i + 1, i + nx + 1, i + nx], -1).reshape(-1, 4)
    dm = dirt_mask(X, Y).reshape(-1)
    o = fast_mesh("ground", verts, quads, np.stack([dm, dm, dm], -1), M['ground'], attr="dirt")
    return o


GRASS = []   # (mesh, base(n,3), amp(n), phase(n))


def build_grass(name, pts, heights, nb, seed, width=0.012, spread=0.045, lean=(0.12, 0.5)):
    rng = np.random.default_rng(seed)
    T = len(pts); B = T * nb
    base = np.repeat(pts, nb, axis=0).astype(np.float64)
    hh = np.repeat(heights, nb)
    base[:, :2] += rng.normal(0, 1, (B, 2)) * spread * (hh[:, None] / 0.4)
    ang = rng.uniform(0, 2 * pi, B)
    Hh = hh * rng.uniform(0.55, 1.15, B)
    ln = Hh * rng.uniform(lean[0], lean[1], B)
    Wd = width * (hh / 0.4) * rng.uniform(0.7, 1.4, B)
    dirv = np.stack([np.cos(ang), np.sin(ang), np.zeros(B)], -1)
    perp = np.stack([-np.sin(ang), np.cos(ang), np.zeros(B)], -1)
    ts = np.array([0.0, 0.36, 0.7, 1.0])
    wprof = np.array([1.0, 0.85, 0.5, 0.06])
    ctr = base[:, None, :] + dirv[:, None, :] * (ln[:, None] * ts[None, :] ** 2)[..., None]
    ctr[:, :, 2] += Hh[:, None] * ts[None, :]
    off = perp[:, None, :] * (Wd[:, None] * wprof[None, :])[..., None]
    verts = np.stack([ctr - off, ctr + off], 2).reshape(-1, 3)          # (B,4,2,3)
    vi = np.arange(B)[:, None] * 8 + np.arange(3)[None, :] * 2            # (B,3)
    quads = np.stack([vi, vi + 1, vi + 3, vi + 2], -1).reshape(-1, 4)
    root = np.array([0.045, 0.085, 0.018]); tipA = np.array([0.26, 0.42, 0.07]); tipB = np.array([0.62, 0.50, 0.12])
    mixv = rng.uniform(0, 1, B)[:, None]
    tip = tipA * (1 - mixv) + tipB * mixv
    tt = ts[None, :, None]
    cols = (root[None, None, :] * (1 - tt) + tip[:, None, :] * tt) * rng.uniform(0.75, 1.2, B)[:, None, None]
    cols = np.repeat(cols, 2, axis=1).reshape(-1, 3)
    o = fast_mesh(name, verts, quads, cols, M['grass'])
    amp = np.repeat((Hh[:, None] * ts[None, :] ** 2), 2, axis=1).reshape(-1)
    ph = np.repeat(np.repeat((base[:, 0] * 0.9 + base[:, 1] * 0.6 + rng.uniform(0, 1.2, B))[:, None], 4, 1), 2, axis=1).reshape(-1)
    GRASS.append((o.data, verts.astype(np.float32), amp.astype(np.float32), ph.astype(np.float32)))
    return o


def scatter_grass():
    rng = np.random.default_rng(11)
    # near field
    n = 26000
    x = rng.uniform(-6.5, 6.5, n); y = rng.uniform(-6.3, 13.5, n)
    clump = 0.55 + 0.45 * np.sin(x * 1.3 + 2 * np.sin(y * 0.7)) * np.sin(y * 1.1 + 1.0)
    keep = (dirt_mask(x, y) < 0.30) & (rng.uniform(0, 1, n) < 0.45 + 0.55 * clump)
    keep &= np.hypot(x - WC.x, y - WC.y) > 0.62
    keep &= np.hypot(x - HUT.x, y - HUT.y) > 1.8
    x, y = x[keep], y[keep]
    h = rng.uniform(0.16, 0.42, len(x)) * (0.8 + 0.5 * clump[keep])
    tall = rng.uniform(0, 1, len(x)) < 0.07
    h[tall] *= 1.7
    # keep the lens corridor clear of tall blades
    corridor = (np.abs(x - 0.1) < 0.9) & (y < -1.6)
    h[corridor] = np.minimum(h[corridor], 0.2)
    pts = np.stack([x, y, ground_h(x, y)], -1)
    build_grass("grass_near", pts, h, 7, 1)
    # far field: bigger tufts
    n = 9000
    x = rng.uniform(-30, 30, n); y = rng.uniform(13.5, 55, n)
    pts = np.stack([x, y, ground_h(x, y)], -1)
    build_grass("grass_far", pts, rng.uniform(0.5, 1.1, n), 5, 2, width=0.035, spread=0.12)
    # foreground: tall tufts close to the lens, left and right of the view axis
    fx, fy, fh = [], [], []
    for i in range(46):
        side = -1 if i % 2 else 1
        fx.append(0.2 + side * rng.uniform(0.3, 0.85)); fy.append(rng.uniform(-3.4, -1.9)); fh.append(rng.uniform(0.2, 0.36))
    fx, fy = np.array(fx), np.array(fy)
    build_grass("grass_fg", np.stack([fx, fy, np.zeros(len(fx))], -1), np.array(fh), 9, 3, width=0.014, spread=0.05, lean=(0.1, 0.4))
    # flowers
    n = 1500
    x = rng.uniform(-5, 5, n); y = rng.uniform(-3, 11, n)
    keep = (dirt_mask(x, y) < 0.25) & (np.hypot(x - WC.x, y - WC.y) > 0.7)
    x, y = x[keep][:420], y[keep][:420]
    F = len(x)
    hz = rng.uniform(0.16, 0.38, F); r = rng.uniform(0.016, 0.03, F)
    pal = np.array([(0.95, 0.90, 0.75), (1.0, 0.72, 0.12), (0.92, 0.22, 0.10), (0.95, 0.55, 0.65)])
    fc = pal[rng.integers(0, 4, F)] * 1.2
    ang = np.arange(4) * (pi / 2) + pi / 4
    ring = np.stack([np.cos(ang), np.sin(ang), np.zeros(4)], -1)
    ctr = np.stack([x, y, ground_h(x, y) + hz], -1)
    tilt = rng.normal(0, 0.25, (F, 2))
    hv = ring[None, :, :] * r[:, None, None]
    hv[:, :, 2] = hv[:, :, 0] * tilt[:, 0:1] + hv[:, :, 1] * tilt[:, 1:2]
    hverts = ctr[:, None, :] + hv
    sv = np.stack([ctr - [0.004, 0, 0], ctr + [0.004, 0, 0], ctr + [0.004, 0, 0], ctr - [0.004, 0, 0]], 1)
    sv[:, 2:, 2] -= hz[:, None]
    verts = np.concatenate([hverts.reshape(-1, 3), sv.reshape(-1, 3)])
    q1 = np.arange(F)[:, None] * 4 + np.arange(4)[None, :]
    quads = np.concatenate([q1, q1 + F * 4])
    cols = np.concatenate([np.repeat(fc, 4, 0), np.tile(np.array([0.1, 0.2, 0.04]), (F * 4, 1))])
    o = fast_mesh("flowers", verts, quads, cols, M['grass'])


def build_hills():
    for k, (D, Hm, dep, sd) in enumerate([(40, 3.4, 14, 1.3), (74, 7.6, 22, 4.1), (124, 15.0, 30, 8.7)]):
        xs = np.arange(-260, 260.1, 2.5)
        h = Hm * (0.56 + 0.22 * np.sin(xs * 0.021 + sd) + 0.13 * np.sin(xs * 0.047 + sd * 2.3) + 0.09 * np.sin(xs * 0.11 + sd * 5))
        rows = np.array([0, 0.25, 0.5, 0.75, 1.0]); prof = np.sin(rows * pi / 2) ** 0.8
        verts = np.zeros((len(rows), len(xs), 3))
        verts[:, :, 0] = xs[None, :]; verts[:, :, 1] = D + rows[:, None] * dep
        verts[:, :, 2] = h[None, :] * prof[:, None] + ground_h(xs, np.full(len(xs), 60.0))[None, :] * 0 - 0.3
        nx = len(xs)
        i = np.arange(len(rows) - 1)[:, None] * nx + np.arange(nx - 1)[None, :]
        quads = np.stack([i, i + 1, i + nx + 1, i + nx], -1).reshape(-1, 4)
        fast_mesh("hill%d" % k, verts.reshape(-1, 3), quads, np.ones((verts.size // 3, 3)), M['hill'])
    # far tree blobs (kept beyond 25 m so their long shadows never reach the set)
    rng = np.random.default_rng(5)
    mb = MB(); tb = MB()
    for i in range(34):
        x = rng.uniform(-22, 24); y = rng.uniform(26, 46); z = float(ground_h(x, y)); s = rng.uniform(1.6, 3.2)
        if y > 38: z += 1.0
        if abs(x - (0.3 + 0.158 * y)) < 5.0: continue      # never between the sun and the set
        tb.cyl(0.12 * s, 0.07 * s, 0.9 * s, (x, y, z + 0.4 * s), segs=6)
        for j in range(3):
            mb.blob(0.5 * s * rng.uniform(0.7, 1.1), (x + rng.normal(0, 0.25 * s), y + rng.normal(0, 0.25 * s), z + s * rng.uniform(0.9, 1.5)),
                    scale=(1, 1, 0.85), sub=2, jit=0.15 * s, freq=1.2 / s)
    mb.done("fartrees", M['bush']); tb.done("fartrunks", M['wood'])


def leaf_cards(clusters, n_per, size, seed, name, parent=None, palette=None):
    rng = np.random.default_rng(seed)
    V_, C_ = [], []
    pal = palette or np.array([(0.05, 0.12, 0.025), (0.13, 0.24, 0.04), (0.30, 0.36, 0.06), (0.55, 0.45, 0.09)])
    for (c, r) in clusters:
        c = np.array(c)
        d = rng.normal(0, 1, (n_per, 3)); d /= np.linalg.norm(d, axis=1)[:, None]
        rad = r * rng.uniform(0.62, 1.08, n_per)
        p = c + d * rad[:, None] * np.array([1, 1, 0.82])
        nrm = d + rng.normal(0, 0.55, (n_per, 3)); nrm /= np.linalg.norm(nrm, axis=1)[:, None]
        a = np.cross(nrm, rng.normal(0, 1, (n_per, 3))); a /= np.linalg.norm(a, axis=1)[:, None]
        b = np.cross(nrm, a)
        s = size * rng.uniform(0.7, 1.4, n_per)[:, None]
        V_.append(np.stack([p + a * s, p + b * s * 0.5, p - a * s, p - b * s * 0.5], 1))
        sunny = np.clip(d @ np.array(SUN_DIR) * 0.6 + d[:, 2] * 0.5 + 0.35 + rng.normal(0, 0.25, n_per), 0, 0.999)
        idx = sunny * (len(pal) - 1); i0 = idx.astype(int); f = (idx - i0)[:, None]
        C_.append(np.repeat(pal[i0] * (1 - f) + pal[np.minimum(i0 + 1, len(pal) - 1)] * f, 4, 0))
    verts = np.concatenate(V_).reshape(-1, 3); cols = np.concatenate(C_)
    quads = np.arange(len(verts)).reshape(-1, 4)
    o = fast_mesh(name, verts, quads, cols, M['leaf'])
    if parent is not None: o.parent = parent
    return o


SWAY = []    # (object, base_euler, amp, phase)


def build_tree():
    t = TREE
    cu = bpy.data.curves.new("trunk", 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = 1.0; cu.bevel_resolution = 4; cu.use_fill_caps = True
    def limb(pts, radii):
        sp = cu.splines.new('POLY'); sp.points.add(len(pts) - 1)
        for i, p in enumerate(pts):
            sp.points[i].co = (t.x + p[0], t.y + p[1], p[2], 1); sp.points[i].radius = radii[i]
    limb([(0, 0, -0.2), (0.05, 0, 0.8), (-0.1, 0.05, 1.7), (-0.25, 0, 2.6), (-0.3, 0.1, 3.6)], [0.42, 0.33, 0.27, 0.2, 0.1])
    limb([(-0.1, 0.05, 1.7), (-0.9, -0.2, 2.5), (-1.7, -0.4, 3.0)], [0.2, 0.14, 0.07])
    limb([(-0.25, 0, 2.6), (0.6, 0.3, 3.3), (1.3, 0.4, 3.9)], [0.17, 0.12, 0.06])
    limb([(-0.1, 0.05, 1.9), (-0.6, -0.9, 2.9), (-1.0, -1.5, 3.4)], [0.16, 0.11, 0.06])
    cu.materials.append(M['wood'])
    link(bpy.data.objects.new("trunk", cu))
    crown = link(bpy.data.objects.new("crown", None)); crown.location = (t.x, t.y, 2.2)
    cl = [((-0.3, 0.1, 2.3), 1.25), ((-1.7, -0.4, 1.4), 1.0), ((1.3, 0.4, 2.2), 1.05), ((-1.1, -1.5, 1.7), 0.95),
          ((0.5, -0.6, 1.5), 0.9), ((-0.9, 0.7, 2.0), 0.9), ((-2.3, -1.0, 0.9), 0.7), ((0.3, 0.2, 3.1), 0.8), ((-1.3, -0.5, 2.6), 0.85),
          ((-2.1, -1.9, 1.2), 0.6)]
    mb = MB()
    for c, r in cl:
        mb.blob(r * 0.8, c, scale=(1, 1, 0.82), sub=2, jit=0.2, freq=1.5)
    mb.done("crown_in", M['leafdark'], parent=crown)
    leaf_cards(cl, 520, 0.085, 21, "crown_leaves", parent=crown)
    SWAY.append((crown, (0, 0, 0), 0.012, 0.0))
    # foreground bough, top right, close to the lens
    bough = link(bpy.data.objects.new("bough", None)); bough.location = (1.25, -1.9, 2.55)
    bl = [((-0.35, 0.0, -0.45), 0.24), ((-0.62, 0.1, -0.62), 0.2), ((-0.15, -0.15, -0.3), 0.22), ((-0.82, 0.25, -0.5), 0.17),
          ((-0.5, -0.2, -0.82), 0.15), ((0.0, 0.1, -0.1), 0.25)]
    leaf_cards(bl, 110, 0.05, 33, "bough_leaves", parent=bough)
    poly_curve("bough_branch", [(0.3, 0.1, 0.2), (-0.1, 0.0, -0.2), (-0.5, 0.05, -0.55), (-0.85, 0.2, -0.6)], 1.0, M['wood'],
               radii=[0.035, 0.026, 0.016, 0.008], parent=bough)
    SWAY.append((bough, (0, 0, 0), 0.03, 1.3))
    # bushes along the fence
    mb = MB(); cls = []
    for (bx, by, s) in [(-5.0, 4.9, 0.75), (-0.3, 4.9, 0.6), (2.3, 5.1, 0.85), (3.4, 4.9, 0.6), (-6.2, 5.3, 0.9), (1.3, 9.5, 0.8), (-0.5, 11.5, 1.0)]:
        z = float(ground_h(bx, by))
        mb.blob(s * 0.75, (bx, by, z + s * 0.5), scale=(1.2, 1, 0.75), sub=2, jit=0.16, freq=2.0)
        cls.append(((bx, by, z + s * 0.52), s * 0.85))
    mb.done("bushes_in", M['leafdark'])
    leaf_cards(cls, 260, 0.06, 44, "bush_leaves")


def build_hut():
    hut = link(bpy.data.objects.new("hut", None)); hut.location = (HUT.x, HUT.y, float(ground_h(HUT.x, HUT.y)) - 0.05)
    dr = (Vector((PATH[-1][0], PATH[-1][1], 0)) - HUT).normalized()
    hut.rotation_euler = (0, 0, math.atan2(dr.x, -dr.y))
    v, f = lathe([(1.62, 0), (1.66, 0.5), (1.62, 1.2), (1.58, 1.85)], 40, wob=0.02)
    obj_from("hut_wall", v, f, M['wall'], parent=hut)
    # thatch tiers with ragged lower edges
    rng = np.random.default_rng(3)
    for k, (r0, z0, r1, z1) in enumerate([(2.35, 1.42, 1.25, 2.55), (1.62, 2.28, 0.68, 3.15), (0.95, 2.98, 0.02, 3.8)]):
        segs = 56; rows = 5; verts = []; faces = []
        for j in range(rows):
            u = j / (rows - 1)
            for i in range(segs):
                a = 2 * pi * i / segs
                r = lerp(r0, r1, u) * (1 + 0.035 * mnoise.noise(Vector((cos(a) * 3, sin(a) * 3, k * 3.0 + u))))
                z = lerp(z0, z1, u) + 0.06 * sin(u * pi)
                if j == 0:
                    r += rng.uniform(-0.05, 0.09); z += rng.uniform(-0.10, 0.05)
                verts.append((r * cos(a), r * sin(a), z))
        for j in range(rows - 1):
            for i in range(segs):
                a = j * segs + i; b = j * segs + (i + 1) % segs
                faces.append((a, b, b + segs, a + segs))
        o = obj_from("thatch%d" % k, verts, faces, M['thatch'], parent=hut)
        md = o.modifiers.new("s", "SOLIDIFY"); md.thickness = 0.2; md.offset = -1
    mb = MB()
    mb.box((0.11, 0.14, 1.5), (-0.44, -1.62, 0.75)); mb.box((0.11, 0.14, 1.5), (0.44, -1.62, 0.75)); mb.box((1.1, 0.16, 0.12), (0, -1.62, 1.52))
    for a in (62, 128, 200, 290):     # wall posts
        mb.box((0.12, 0.12, 1.85), (1.66 * sin(radians(a)), -1.66 * cos(radians(a)), 0.92), rot=(0, 0, radians(a)))
    mb.box((0.62, 0.1, 0.08), (1.66 * sin(radians(48)), -1.66 * cos(radians(48)), 0.86), rot=(0, 0, radians(48)))
    mb.done("hut_wood", M['wood'], parent=hut)
    mb = MB(); mb.box((0.8, 0.1, 1.45), (0, -1.585, 0.74), bevel=0)
    mb.done("hut_door", flat("doordark", (0.02, 0.012, 0.008), 1.0), parent=hut, smooth=False)
    mb = MB(); mb.box((0.5, 0.06, 0.42), (1.64 * sin(radians(48)), -1.64 * cos(radians(48)), 1.14), rot=(0, 0, radians(48)), bevel=0)
    mb.done("hut_window", M['glow'], parent=hut, smooth=False)
    # haystack and barrel beside the hut
    mb = MB(); mb.blob(0.75, (0.45, 6.1, 0.42), scale=(1.1, 1, 0.9), sub=3, jit=0.1, freq=2.5)
    mb.blob(0.5, (1.05, 6.5, 0.28), scale=(1.1, 1, 0.8), sub=3, jit=0.08, freq=3)
    mb.done("hay", M['thatch'])
    barrel((-4.45, 5.5, float(ground_h(-4.45, 5.5))), 1.15, "barrel_hut")


def barrel(loc, s, name):
    prof = [(0.0, 0.0), (0.24, 0.0), (0.29, 0.2), (0.31, 0.4), (0.29, 0.6), (0.24, 0.8), (0.21, 0.8), (0.2, 0.76), (0.0, 0.76)]
    v, f = lathe([(r * s, z * s) for r, z in prof], 20)
    o = obj_from(name, v, f, M['wood']); o.location = loc
    hoops = []
    for z, r in ((0.14, 0.283), (0.66, 0.283)):
        hoops += [(r + 0.0, z - 0.03), (r + 0.012, z - 0.03), (r + 0.012, z + 0.03), (r, z + 0.03)]
        v, f = lathe([(rr * s, zz * s) for rr, zz in hoops[-4:]], 20)
        obj_from(name + "_hoop", v, f, M['metal'], parent=o)
    return o


def pot(loc, s, name, lid=False):
    prof = [(0.0, 0.0), (0.10, 0.0), (0.19, 0.08), (0.235, 0.22), (0.22, 0.36), (0.14, 0.47), (0.115, 0.52), (0.15, 0.57),
            (0.13, 0.575), (0.095, 0.52), (0.09, 0.4), (0.0, 0.38)]
    v, f = lathe([(r * s, z * s) for r, z in prof], 28, wob=0.03, seed=loc[0])
    o = obj_from(name, v, f, M['clay']); o.location = loc
    md = o.modifiers.new("ss", "SUBSURF"); md.levels = 1; md.render_levels = 1
    return o


def crate(loc, s, rotz, name):
    mb = MB()
    mb.box((s * 0.94, s * 0.94, s * 0.94), (0, 0, s * 0.5), bevel=0.01)
    t = 0.035 * s / 0.5
    for sx in (-1, 1):
        for sy in (-1, 1):
            mb.box((t * 2, t * 2, s), (sx * (s * 0.5 - t * 0.6), sy * (s * 0.5 - t * 0.6), s * 0.5), bevel=0.008)
    for zz in (t, s - t):
        for sy in (-1, 1):
            mb.box((s, t * 1.4, t * 2), (0, sy * (s * 0.5 - t * 0.3), zz), bevel=0.008)
            mb.box((t * 1.4, s, t * 2), (sy * (s * 0.5 - t * 0.3), 0, zz), bevel=0.008)
    for sy in (-1, 1):
        mb.box((s * 1.25, t * 1.0, t * 1.7), (0, sy * (s * 0.5 - t * 0.15), s * 0.5), rot=(0, radians(-45) * sy, 0), bevel=0.006)
    o = mb.done(name, M['crate']); o.location = loc; o.rotation_euler = (0, 0, rotz)
    return o


def build_props():
    # fence behind the well, with a gap for the path
    mb = MB(); rng = np.random.default_rng(9)
    xs = np.arange(-9.0, 9.6, 1.15)
    prev = None
    for i, x in enumerate(xs):
        y = 4.55 + 0.25 * sin(x * 0.4) + 0.012 * x * x * 0.3
        z = float(ground_h(x, y))
        gap = -4.5 < x < -0.6
        if not gap:
            h = rng.uniform(0.85, 1.02)
            mb.box((0.10, 0.10, h), (x, y, z + h / 2 - 0.05), rot=(rng.normal(0, 0.05), rng.normal(0, 0.05), rng.uniform(0, 1)), bevel=0.02, jit=0.01)
        if prev is not None and not gap and not prev[3]:
            px, py, pz, _ = prev
            L_ = math.hypot(x - px, y - py); a = math.atan2(y - py, x - px)
            for hz in (0.38, 0.72):
                mb.box((L_ + 0.12, 0.035, 0.085), ((x + px) / 2, (y + py) / 2 - 0.05, (z + pz) / 2 + hz + rng.normal(0, 0.02)),
                       rot=(rng.normal(0, 0.03), rng.normal(0, 0.025), a), bevel=0.012)
        prev = (x, y, z, gap)
    # foreground post + broken rail, close to the lens (bottom-left)
    mb.box((0.11, 0.11, 0.56), (-0.20, -2.62, 0.25), rot=(0.06, -0.05, 0.4), bevel=0.025, jit=0.012)
    mb.box((0.9, 0.04, 0.085), (-0.62, -2.60, 0.34), rot=(0.02, 0.07, 0.05), bevel=0.012)
    mb.done("fence", M['woodx'])
    # crates, barrel, sacks to the right of the well
    crate((0.02, 2.35, 0), 0.56, 0.3, "crate1"); crate((0.0, 2.33, 0.56), 0.38, -0.25, "crate2"); crate((1.75, 1.6, 0), 0.5, 0.9, "crate3"); crate((-0.62, 2.7, 0), 0.44, 0.7, "crate4")
    barrel((1.25, 2.3, 0), 1.0, "barrel1")
    mb = MB()
    mb.blob(0.2, (0.80, -0.14, 0.14), scale=(1.0, 1.25, 0.75), sub=3, jit=0.03, freq=6, rot=(0.2, 0, 0.5))
    mb.blob(0.17, (1.06, -0.2, 0.12), scale=(1.2, 0.9, 0.75), sub=3, jit=0.03, freq=6)
    mb.blob(0.18, (0.92, -0.16, 0.32), scale=(1.1, 1.0, 0.6), sub=3, jit=0.03, freq=6, rot=(0.25, 0.1, 0))
    mb.done("sacks", M['sack'])
    # pots to the left of the villager
    pot((-1.02, 0.95, 0), 1.25, "pot1"); pot((-0.78, 0.42, 0), 0.8, "pot2"); pot((-1.32, 0.5, 0), 0.6, "pot3"); pot((0.52, -0.33, 0), 0.5, "pot4")
    pot((-1.15, 4.3, float(ground_h(-1.15, 4.3))), 1.3, "pot5")
    # rocks
    rng = np.random.default_rng(13)
    mb = MB()
    for i in range(60):
        x = rng.uniform(-4, 4); y = rng.uniform(-3.4, 8)
        dmv = float(dirt_mask(x, y))
        if not (0.15 < dmv < 0.9): continue
        if math.hypot(x - V.x, y - V.y) < 0.45 or math.hypot(x - WC.x, y - WC.y) < 0.65: continue
        s = rng.uniform(0.04, 0.13)
        mb.blob(s, (x, y, float(ground_h(x, y)) + s * 0.25), scale=(1.2, 1.0, 0.6), sub=2, jit=s * 0.3, freq=7, rot=(0, 0, rng.uniform(0, 3)))
    mb.done("rocks", M['stone'])
    # coil of rope on the ground
    pts = []
    for i in range(60):
        a = i * 0.42; r = 0.10 + 0.0012 * i
        pts.append((0.02 + r * cos(a), -0.06 + r * sin(a), 0.016 + 0.0009 * i))
    poly_curve("coil", pts, 0.013, M['rope'])


def build_well():
    rng = np.random.default_rng(17)
    n = 11
    for c in range(4):
        cap = (c == 3)
        for i in range(n):
            a = 2 * pi * (i + (0.5 if c % 2 else 0)) / n + rng.normal(0, 0.03)
            rr = 0.41 + rng.normal(0, 0.012) + (0.015 if cap else 0)
            hh = 0.09 if cap else 0.2
            mb = MB()
            mb.box((0.225 + rng.normal(0, 0.02) + (0.02 if cap else 0), 0.19 + (0.04 if cap else 0), hh + rng.normal(0, 0.012)), (0, 0, 0), bevel=0.03, jit=0.03)
            z = (0.1 + 0.2 * c) if not cap else 0.645
            o = mb.done("stone", M['stone'], subsurf=1)
            o.location = (WC.x + rr * cos(a), WC.y + rr * sin(a), z)
            o.rotation_euler = (rng.normal(0, 0.04), rng.normal(0, 0.04), a + pi / 2 + rng.normal(0, 0.06))
    mb = MB(); mb.cyl(0.33, 0.33, 0.6, (WC.x, WC.y, 0.3), segs=24)
    mb.done("well_in", flat("welldark", (0.012, 0.012, 0.014), 1.0), smooth=True)
    # frame: posts along an axis rotated 35 deg, beam, little thatched roof, pulley
    fr = link(bpy.data.objects.new("wellframe", None)); fr.location = (WC.x, WC.y, 0); fr.rotation_euler = (0, 0, radians(35))
    mb = MB()
    mb.box((0.10, 0.10, 2.05), (-0.48, 0, 1.02), rot=(0, 0.03, 0.2), bevel=0.02, jit=0.012)
    mb.box((0.10, 0.10, 2.05), (0.48, 0, 1.02), rot=(0, -0.03, -0.3), bevel=0.02, jit=0.012)
    mb.box((1.3, 0.09, 0.10), (0, 0, 2.0), bevel=0.02, jit=0.01)
    mb.box((0.08, 0.5, 0.06), (-0.5, 0, 2.08), bevel=0.012); mb.box((0.08, 0.5, 0.06), (0.5, 0, 2.08), bevel=0.012)
    mb.box((0.06, 0.07, 0.42), (-0.33, 0, 1.83), rot=(0, radians(42), 0), bevel=0.012)
    mb.box((0.06, 0.07, 0.42), (0.33, 0, 1.83), rot=(0, radians(-42), 0), bevel=0.012)
    mb.done("wellwood", M['wood'], parent=fr)
    mb = MB()
    for sy in (-1, 1):
        mb.box((1.32, 0.48, 0.085), (0, sy * 0.18, 2.2), rot=(radians(40) * sy, 0, 0), bevel=0.025, jit=0.03)
    mb.box((1.36, 0.1, 0.08), (0, 0, 2.36), bevel=0.025, jit=0.02)
    mb.done("wellroof", M['thatchroof'], parent=fr)
    # pulley wheel + strap
    ax = Vector((-SIDE_H.y, SIDE_H.x, 0))
    mb = MB()
    mtx = Matrix.Translation(PULLEY) @ ax.to_track_quat('Z', 'Y').to_matrix().to_4x4()
    bmesh.ops.create_cone(mb.bm, cap_ends=True, cap_tris=False, segments=20, radius1=PUL_R, radius2=PUL_R, depth=0.04, matrix=mtx)
    bmesh.ops.create_cone(mb.bm, cap_ends=True, cap_tris=False, segments=20, radius1=PUL_R + 0.02, radius2=PUL_R + 0.02, depth=0.008,
                          matrix=Matrix.Translation(PULLEY + ax * 0.024) @ ax.to_track_quat('Z', 'Y').to_matrix().to_4x4())
    bmesh.ops.create_cone(mb.bm, cap_ends=True, cap_tris=False, segments=20, radius1=PUL_R + 0.02, radius2=PUL_R + 0.02, depth=0.008,
                          matrix=Matrix.Translation(PULLEY - ax * 0.024) @ ax.to_track_quat('Z', 'Y').to_matrix().to_4x4())
    mb.box((0.02, 0.02, 0.2), PULLEY + ax * 0.034 + Vector((0, 0, 0.08)), bevel=0)
    mb.box((0.02, 0.02, 0.2), PULLEY - ax * 0.034 + Vector((0, 0, 0.08)), bevel=0)
    mb.done("pulley", M['bwood'])


# ---------------------------------------------------------------- character
CH = {}
R_HEAD = 0.36
HEAD_Z = 1.20
SH_Z = 0.775
SH_X = 0.112
ARM_L = 0.57


def stroke_verts(pts, hw, z=0.0, capn=5):
    """thick 2D polyline with round caps -> list of verts (fixed topology for fixed len(pts))."""
    n = len(pts); left, right = [], []
    for i in range(n):
        a = Vector(pts[max(i - 1, 0)]); b = Vector(pts[min(i + 1, n - 1)])
        t = (b - a).normalized(); nr = Vector((-t.y, t.x))
        p = Vector(pts[i]); left.append(p + nr * hw); right.append(p - nr * hw)
    t0 = (Vector(pts[1]) - Vector(pts[0])).normalized(); t1 = (Vector(pts[-1]) - Vector(pts[-2])).normalized()
    cap0, cap1 = [], []
    for k in range(1, capn + 1):
        a = pi * k / (capn + 1)
        n0 = Vector((-t0.y, t0.x)); cap0.append(Vector(pts[0]) + (n0 * cos(a) - t0 * sin(a)) * hw)
        n1 = Vector((-t1.y, t1.x)); cap1.append(Vector(pts[-1]) + (-n1 * cos(a) + t1 * sin(a)) * hw)
    out = left + right + cap0 + cap1
    return [(p.x, p.y, z) for p in out]


def stroke_faces(n, capn=5):
    f = [(i, n + i, n + i + 1, i + 1) for i in range(n - 1)]
    f.append(tuple([0] + [2 * n + k for k in range(capn)] + [n]))
    f.append(tuple([2 * n - 1] + [2 * n + capn + k for k in range(capn)] + [n - 1]))
    return f


def disc_obj(name, r, mat, segs=40, parent=None):
    bm = bmesh.new(); bmesh.ops.create_circle(bm, cap_ends=True, segments=segs, radius=r)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); me.materials.append(mat)
    o = link(bpy.data.objects.new(name, me), parent)
    o.visible_shadow = False
    return o


def sphere_obj(name, r, mat, parent=None, u=40, v=24):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=u, v_segments=v, radius=r)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); finish_mesh(me); me.materials.append(mat)
    o = link(bpy.data.objects.new(name, me), parent)
    o.visible_diffuse = False; o.visible_glossy = False
    return o


def build_character():
    root = link(bpy.data.objects.new("vil_root", None)); CH['root'] = root
    # robe
    prof = [(0.0, 0.17), (0.185, 0.15), (0.205, 0.145), (0.2, 0.19), (0.172, 0.4), (0.132, 0.6), (0.128, 0.68), (0.136, 0.75),
            (0.118, 0.81), (0.07, 0.855), (0.0, 0.865)]
    v, f = lathe(prof, 28, wob=0.02)
    o = obj_from("robe", v, f, M['tunic'], parent=root); md = o.modifiers.new("ss", "SUBSURF"); md.levels = 1; md.render_levels = 2
    v, f = lathe([(0.196, 0.155), (0.212, 0.16), (0.207, 0.215), (0.19, 0.21)], 28)
    obj_from("hem", v, f, M['scarf'], parent=root)
    v, f = lathe([(0.128, 0.565), (0.15, 0.575), (0.15, 0.63), (0.128, 0.64)], 28)
    o = obj_from("sash", v, f, M['sash'], parent=root); md = o.modifiers.new("ss", "SUBSURF"); md.levels = 1; md.render_levels = 1
    mb = MB(); mb.blob(0.035, (0.09, 0.115, 0.6), sub=2); mb.box((0.035, 0.02, 0.15), (0.1, 0.125, 0.51), rot=(0.1, 0.15, 0), bevel=0.006)
    mb.box((0.03, 0.02, 0.12), (0.07, 0.135, 0.52), rot=(0.12, -0.12, 0), bevel=0.006)
    mb.done("knot", M['sash'], parent=root)
    v, f = lathe([(0.06, 0.80), (0.125, 0.795), (0.14, 0.83), (0.11, 0.875), (0.05, 0.885)], 24, wob=0.04)
    o = obj_from("scarf", v, f, M['scarf'], parent=root); md = o.modifiers.new("ss", "SUBSURF"); md.levels = 1; md.render_levels = 1
    mb = MB()
    for sx in (-1, 1):
        mb.cyl(0.042, 0.048, 0.2, (sx * 0.07, 0, 0.11), segs=10)
        mb.blob(0.07, (sx * 0.075, 0.035, 0.035), scale=(0.85, 1.45, 0.55), sub=2)
    mb.done("legs", M['legs'], parent=root)
    # arms (world-space curves, rebuilt per frame)
    CH['arms'] = [poly_curve("arm%d" % i, [(0, 0, i)] * 12, 0.038, M['tunic'], res=5) for i in range(2)]
    CH['hands'] = []
    for i in range(2):
        h = sphere_obj("hand%d" % i, 0.052, M['skin'], u=20, v=12); ol = disc_obj("hand_ol%d" % i, 0.064, M['ink'], segs=24)
        CH['hands'].append((h, ol))
    # head: unshaded sphere + dark disc behind it = sticker with an outline
    CH['head'] = sphere_obj("head", R_HEAD, M['skin'])
    CH['outline'] = disc_obj("head_ol", R_HEAD * 1.07, M['ink'], segs=72)
    face = link(bpy.data.objects.new("face", None)); CH['face'] = face
    zf = R_HEAD + 0.006
    CH['eyes'] = [disc_obj("eye%d" % i, 0.030, M['ink'], segs=24, parent=face) for i in range(2)]
    CH['brows'] = []
    for i in range(2):
        vv = stroke_verts([(-0.05, 0), (0.05, 0)], 0.0165)
        b = obj_from("brow%d" % i, vv, stroke_faces(2), M['ink'], smooth=False, parent=face); b.visible_shadow = False
        CH['brows'].append(b)
    npt = 9
    vv = stroke_verts([(lerp(-0.05, 0.05, k / (npt - 1)), 0) for k in range(npt)], 0.0105)
    mo = obj_from("mouth", vv, stroke_faces(npt), M['ink'], smooth=False, parent=face); mo.visible_shadow = False
    mo.location = (0, -0.125, zf)
    CH['mouth'] = mo; CH['zf'] = zf; CH['npt'] = npt
    # straw hat
    hat = link(bpy.data.objects.new("hat", None)); CH['hat'] = hat
    hp = [(0.0, 0.455), (0.10, 0.45), (0.21, 0.42), (0.295, 0.35), (0.325, 0.25), (0.33, 0.185), (0.40, 0.165), (0.52, 0.14), (0.60, 0.125)]
    v, f = lathe(hp, 44, wob=0.035, seed=4.0)
    o = obj_from("hat_m", v, f, M['straw'], parent=hat)
    md = o.modifiers.new("s", "SOLIDIFY"); md.thickness = 0.022; md.offset = 1
    v, f = lathe([(0.334, 0.19), (0.345, 0.2), (0.34, 0.26), (0.326, 0.265)], 44)
    obj_from("hat_band", v, f, M['sash'], parent=hat)
    # rope + bucket
    CH['rope'] = poly_curve("rope", [(0, 0, i * 0.1) for i in range(20)], 0.0125, M['rope'], res=4)
    bk = link(bpy.data.objects.new("bucket", None)); CH['bucket'] = bk
    v, f = lathe([(0.0, -0.40), (0.098, -0.40), (0.112, -0.28), (0.126, -0.16), (0.110, -0.16), (0.09, -0.385), (0.0, -0.385)], 24)
    obj_from("bucket_m", v, f, M['bwood'], parent=bk)
    for z, r in ((-0.345, 0.106), (-0.215, 0.121)):
        v, f = lathe([(r, z - 0.014), (r + 0.007, z - 0.014), (r + 0.007, z + 0.014), (r, z + 0.014)], 24)
        obj_from("bucket_hoop", v, f, M['metal'], parent=bk)
    v, f = lathe([(0.0, -0.185), (0.112, -0.185)], 24)
    obj_from("bucket_water", v, f, M['water'], parent=bk)
    poly_curve("bucket_handle", [(0.12 * cos(a), 0, -0.165 + 0.165 * sin(a)) for a in np.linspace(0, pi, 14)], 0.008, M['metal'], parent=bk)
    # water drops
    CH['drops'] = []
    for i in range(10):
        bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.011)
        me = bpy.data.meshes.new("drop"); bm.to_mesh(me); bm.free(); finish_mesh(me); me.materials.append(M['drop'])
        CH['drops'].append(link(bpy.data.objects.new("drop%d" % i, me)))


MOTES = {}


def build_motes():
    rng = np.random.default_rng(23); n = 260
    c = np.stack([rng.uniform(-2.2, 3.0, n), rng.uniform(-3.4, 7.0, n), rng.uniform(0.15, 2.7, n)], -1)
    r = rng.uniform(0.0035, 0.008, n)
    octa = np.array([(1, 0, 0), (0, 1, 0), (-1, 0, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)], dtype=np.float64)
    off = octa[None, :, :] * r[:, None, None]
    tri = np.array([(0, 1, 4, 4), (1, 2, 4, 4), (2, 3, 4, 4), (3, 0, 4, 4), (1, 0, 5, 5), (2, 1, 5, 5), (3, 2, 5, 5), (0, 3, 5, 5)])
    me = bpy.data.meshes.new("motes")
    faces = [tuple(int(k) for k in (b * 6 + t[:3])) for b in range(n) for t in tri]
    me.from_pydata((c[:, None, :] + off).reshape(-1, 3).tolist(), [], faces); me.update(); me.materials.append(M['mote'])
    o = link(bpy.data.objects.new("motes", me)); o.visible_shadow = False
    MOTES.update(me=me, c=c, off=off, ph=rng.uniform(0, 6.28, (n, 3)), sp=rng.uniform(0.5, 1.4, (n, 3)))


# ---------------------------------------------------------------- animation (pure function of frame)
def ease(t):
    t = clamp(t); return t * t * (3 - 2 * t)


def heave_state(f):
    """returns g1, g2 (0 = hands high, 1 = hands low), rope pulled (m), effort 0..1"""
    g1 = g2 = 0.0; pulled = 0.0; eff = 0.0
    for k, hs in enumerate(HEAVES):
        if f < hs: break
        a = (f - hs) / H_DUR
        last = (k == len(HEAVES) - 1)
        if a <= 1.0:
            e = a * a * (3 - 2 * a) if a > 0 else 0.0
            e = lerp(e, 1 - (1 - a) ** 2.2, 0.5)            # fast start, heavy settle
            g1 = g2 = e; pulled = (k + e) * STROKE; eff = sin(pi * min(a * 1.15, 1.0)) ** 0.6
        else:
            pulled = (k + 1) * STROKE
            if last:
                g1 = g2 = 1.0; eff = 0.25 * max(0.0, 1 - (f - hs - H_DUR) / 14)
            else:
                g1 = 1 - ease((f - hs - H_DUR) / R_DUR)
                g2 = 1 - ease((f - hs - H_DUR - R_DUR) / R_DUR)
                eff = 0.0
    return g1, g2, pulled, eff


def track(f, keys):
    """piecewise smooth interpolation through (frame, value) keys"""
    if f <= keys[0][0]: return keys[0][1]
    for (fa, va), (fb, vb) in zip(keys, keys[1:]):
        if f <= fb: return lerp(va, vb, ease((f - fa) / (fb - fa)))
    return keys[-1][1]


def sway_sum(f, amp, period, decay, ph=0.0):
    s = 0.0
    for hs in HEAVES:
        for fk, a in ((hs, 1.0), (hs + H_DUR, 0.6)):
            if f > fk:
                d = f - fk; s += a * amp * math.exp(-d / decay) * sin(2 * pi * d / period + ph)
    return s


def cam_pose(f):
    u = (f - 1) / (NF - 1); u = lerp(u, ease(u), 0.45)
    loc = CAM0.lerp(CAM1, u) + Vector((0.012 * sin(f * 0.045), 0, 0.008 * sin(f * 0.06 + 1)))
    aim = AIM0.lerp(AIM1, u)
    return loc, aim


def apply(f):
    t = f / FPS
    cam = CH['cam']
    cloc, aim = cam_pose(f)
    cam.location = cloc
    cam.rotation_euler = (cloc - aim).to_track_quat('Z', 'Y').to_euler()
    g1, g2, pulled, eff = heave_state(f)
    gm = 0.5 * (g1 + g2)
    # body
    lean = radians(6.5 - 16.0 * gm + 1.2 * sin(f * 0.11))
    axis = Vector((-DFWD.y, DFWD.x, 0))
    yaw = math.atan2(-DFWD.x, DFWD.y)
    squash = 1 - 0.05 * eff
    Mroot = (Matrix.Translation(V) @ Matrix.Rotation(lean, 4, axis) @ Matrix.Rotation(yaw, 4, 'Z')
             @ Matrix.Diagonal((1 + 0.025 * eff, 1 + 0.025 * eff, squash, 1)))
    CH['root'].matrix_world = Mroot
    # hands on the rope line
    h1 = PULLEY + RDIR * (L_HIGH + g1 * STROKE)
    h2 = PULLEY + RDIR * (L_HIGH + g2 * STROKE + 0.125)
    lift1 = sin(pi * clamp(1 - g1)) if g1 < 1 and g2 >= 0.999 else 0.0     # hand off the rope while it slides up
    lift2 = sin(pi * clamp(1 - g2)) if 0 < g2 < 1 and g1 <= 0.001 else 0.0
    cam_right = cam.matrix_world.to_3x3() @ Vector((1, 0, 0))
    h1v = h1 - cam_right * 0.03 * lift1
    h2v = h2 - cam_right * 0.03 * lift2
    sh = [Mroot @ Vector((-SH_X, 0.01, SH_Z)), Mroot @ Vector((SH_X, 0.01, SH_Z))]
    for i, (S, Hd) in enumerate(((sh[0], h1v), (sh[1], h2v))):
        dvec = Hd - S; dist = dvec.length
        bend = sqrt(max(ARM_L ** 2 - dist ** 2, 0.0)) * 0.5
        side = (DRIGHT if i else -DRIGHT)
        ctrl = (S + Hd) * 0.5 + (Vector((0, 0, -1)) * 0.75 + side * 0.5 - DFWD * 0.2).normalized() * bend * 1.5
        pts = []
        for k in range(12):
            u = k / 11
            pts.append(S * (1 - u) ** 2 + ctrl * 2 * u * (1 - u) + Hd * u * u)
        set_curve(CH['arms'][i], pts)
    # head: position, camera-facing basis, face slide
    hbob = 0.012 * sin(f * 0.13) - 0.02 * eff
    hc = Mroot @ Vector((0, 0.0, HEAD_Z / squash)) + Vector((0, 0, hbob))
    tocam = (cloc - hc).normalized()
    Bq = tocam.to_track_quat('Z', 'Y')
    Bm = Matrix.Translation(hc) @ Bq.to_matrix().to_4x4()
    CH['head'].matrix_world = Matrix.Translation(hc)
    CH['outline'].matrix_world = Bm
    CH['focus'].location = hc + tocam * R_HEAD
    for (hd, ol), p in zip(CH['hands'], (h1v, h2v)):
        hd.matrix_world = Matrix.Translation(p)
        ol.matrix_world = Matrix.Translation(p) @ (cloc - p).to_track_quat('Z', 'Y').to_matrix().to_4x4()
    yawk = track(f, [(1, -0.10), (24, -0.06), (36, 0.50), (128, 0.56), (142, 0.50), (154, 0.10), (170, 0.06)])
    pitk = track(f, [(1, 0.0), (24, 0.0), (36, 0.14), (66, 0.10), (100, -0.06), (134, -0.24), (142, -0.22), (154, -0.02), (170, 0.0)])
    rollk = track(f, [(1, 0.03), (24, 0.0), (40, -0.07), (128, -0.05), (154, 0.06), (170, 0.05)]) - 0.05 * eff
    yawk += 0.03 * sin(f * 0.09)
    Fm = Bm @ Matrix.Rotation(yawk, 4, 'Y') @ Matrix.Rotation(pitk, 4, 'X') @ Matrix.Rotation(rollk, 4, 'Z')
    CH['face'].matrix_world = Fm
    zf = CH['zf']
    blink = 0.0
    for bf in (11, 58, 97, 149):
        blink = max(blink, 1 - abs(f - bf - 1) / 2.2)
    blink = clamp(blink)
    happy = track(f, [(1, 0.15), (128, 0.0), (148, 1.0), (170, 1.0)])
    curious = track(f, [(1, 0.0), (12, 0.0), (20, 1.0), (30, 0.0)])
    eye_sy = (1 - 0.9 * blink) * (1 - 0.3 * eff) * (1 - 0.12 * happy)
    for i, e in enumerate(CH['eyes']):
        sx = -1 if i == 0 else 1
        e.location = (sx * 0.064, -0.012, zf); e.scale = (1.0, max(eye_sy, 0.1), 1.0)
    relief = 0.0
    for hs in HEAVES[:-1]:
        relief = max(relief, sin(pi * clamp((f - hs - H_DUR) / (2 * R_DUR))) if f > hs + H_DUR else 0.0)
    b_ang = 0.42 * eff - 0.12 * relief - 0.16 * happy
    b_y = 0.088 - 0.016 * eff + 0.012 * relief + 0.026 * happy - 0.012 * blink
    for i, b in enumerate(CH['brows']):
        sx = -1 if i == 0 else 1
        extra = 0.03 * curious if i == 1 else -0.006 * curious
        b.location = (sx * 0.074, b_y + extra, zf); b.rotation_euler = (0, 0, sx * b_ang + (0.12 * curious if i == 1 else 0))
    mw = 0.036 + 0.012 * (1 - eff) + 0.016 * happy
    mc = 0.006 - 0.02 * eff + 0.006 * relief + 0.03 * happy
    npt = CH['npt']
    vv = stroke_verts([(lerp(-mw, mw, k / (npt - 1)), -mc * (1 - (lerp(-1, 1, k / (npt - 1))) ** 2)) for k in range(npt)], 0.0105)
    me = CH['mouth'].data
    me.vertices.foreach_set("co", np.array(vv, dtype=np.float32).ravel()); me.update()
    CH['mouth'].location = (0.004 * sin(f * 0.07), -0.122 - 0.006 * eff, zf)
    # hat
    cfh = Vector((tocam.x, tocam.y, 0)).normalized()
    Hm = (Matrix.Translation(hc) @ Matrix.Rotation(lean * 0.6, 4, axis) @ Matrix.Rotation(rollk * 1.3 + 0.03, 4, cfh)
          @ Matrix.Rotation(radians(-9) + pitk * 0.45, 4, cam_right) @ Matrix.Rotation(yawk * 0.8, 4, 'Z'))
    CH['hat'].matrix_world = Hm
    # bucket + rope
    apex_z = Z0 + pulled
    Pb = PULLEY - SIDE_H * PUL_R
    Lr = Pb.z - apex_z
    tha = sway_sum(f, 0.075, 46, 55) + 0.012 * sin(f * 0.21)
    thb = sway_sum(f, 0.04, 41, 60, 1.0) + 0.01 * sin(f * 0.17 + 2)
    lim = clamp((apex_z - 0.3) / 0.5, 0.25, 1.0)       # less swing while still down the shaft
    tha *= lim; thb *= lim
    lat = Vector((-SIDE_H.y, SIDE_H.x, 0))
    hang = (Vector((0, 0, -1)) + SIDE_H * math.tan(tha) + lat * math.tan(thb)).normalized()
    apex = Pb + hang * Lr
    spin = 0.5 * sin(f * 0.045) + 0.3
    CH['bucket'].matrix_world = Matrix.Translation(apex) @ (-hang).to_track_quat('Z', 'Y').to_matrix().to_4x4() @ Matrix.Rotation(spin, 4, 'Z')
    pts = [apex]
    for k in range(6):                                  # over the pulley wheel
        a = radians(lerp(0, 215 - 90, k / 5))
        pts.append(PULLEY + (-SIDE_H * cos(a) + Vector((0, 0, 1)) * sin(a)) * (PUL_R + 0.008))
    pts += [h1, h2]
    g_end = Vector((0.03, -0.05, 0.03)); ctl = Vector((h2.x, h2.y, 0.22)) - DFWD * 0.05
    for k in range(1, 12):
        u = k / 11
        pts.append(h2 * (1 - u) ** 2 + ctl * 2 * u * (1 - u) + g_end * u * u)
    pts = pts[:20]
    set_curve(CH['rope'], pts)
    # drops falling from the bucket once it is out of the well
    Bz = CH['bucket'].matrix_world
    for i, d in enumerate(CH['drops']):
        per = 19 + (i * 7) % 13; ph = (i * 11) % per
        tau = ((f + ph) % per) / FPS
        ang = i * 2.4; rr = 0.07 + 0.03 * ((i * 5) % 3) / 2
        p0 = Bz @ Vector((rr * cos(ang), rr * sin(ang), -0.405))
        z = p0.z - 0.5 * 9.81 * tau * tau * 0.7
        vis = (apex_z > 1.0) and z > 0.66 and tau > 0.03
        d.location = (p0.x, p0.y, z); s = 1.0 if vis else 0.0
        d.scale = (s, s, s * 1.8)
    # wind in the grass
    for me, base, amp, ph in GRASS:
        w = amp * (0.11 * np.sin(2 * pi * 0.55 * t + ph) + 0.045 * np.sin(2 * pi * 1.3 * t + ph * 2.3) + 0.06)
        co = base.copy(); co[:, 0] += w * 0.9; co[:, 1] -= w * 0.45
        me.vertices.foreach_set("co", co.ravel()); me.update()
    for o, be, amp, ph in SWAY:
        o.rotation_euler = (be[0] + amp * sin(2 * pi * 0.4 * t + ph), be[1] + amp * 0.7 * sin(2 * pi * 0.31 * t + ph + 1), be[2] + amp * 0.5 * sin(2 * pi * 0.23 * t + ph))
    # dust motes
    c = MOTES['c'].copy(); ph = MOTES['ph']; sp = MOTES['sp']
    c[:, 0] += 0.10 * t + 0.08 * np.sin(sp[:, 0] * t + ph[:, 0])
    c[:, 1] += -0.04 * t + 0.08 * np.sin(sp[:, 1] * t * 0.8 + ph[:, 1])
    c[:, 2] += 0.05 * np.sin(sp[:, 2] * t * 0.7 + ph[:, 2]) + 0.015 * t
    MOTES['me'].vertices.foreach_set("co", (c[:, None, :] + MOTES['off']).astype(np.float32).ravel()); MOTES['me'].update()
    # caption overlay
    ov = CH.get('ov_node')
    if ov is not None:
        key = 'cap1' if 8 <= f <= 82 else ('cap2' if 90 <= f <= NF else 'vig')
        ov.image = CH['ov_imgs'][key]
    bpy.context.view_layer.update()


# ---------------------------------------------------------------- camera, render settings, post
def build_camera():
    cd = bpy.data.cameras.new("cam"); cd.lens = 42; cd.sensor_fit = 'VERTICAL'; cd.sensor_height = 36
    cd.clip_start = 0.05; cd.clip_end = 1200
    cam = link(bpy.data.objects.new("cam", cd)); scene.camera = cam; CH['cam'] = cam
    foc = link(bpy.data.objects.new("focus", None)); CH['focus'] = foc
    cd.dof.use_dof = True; cd.dof.focus_object = foc; cd.dof.aperture_fstop = 1.0; cd.dof.aperture_blades = 0


def render_caption(text, path):
    sc = bpy.data.scenes.new("cap")
    sc.render.engine = 'BLENDER_EEVEE'; sc.render.resolution_x = RW; sc.render.resolution_y = 300
    sc.render.film_transparent = True; sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'
    sc.view_settings.view_transform = 'Standard'; sc.eevee.taa_render_samples = 16
    w = bpy.data.worlds.new("capw"); sc.world = w
    font = None
    # a bold system font if one is found (macOS, Linux, Windows); otherwise Blender's built-in font
    for fp in (os.environ.get("SF_FONT", ""),
               "/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf", "/System/Library/Fonts/Supplemental/Arial Black.ttf",
               "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
               "C:/Windows/Fonts/arialbd.ttf"):
        if fp and os.path.exists(fp):
            try: font = bpy.data.fonts.load(fp); break
            except Exception: pass
    objs = []
    for k, (off, mat, z) in enumerate(((0.0, flat("capw_m", (1, 1, 1), 1.0), 0.0), (0.075, flat("capk_m", (0.012, 0.008, 0.006), 1.0), -0.1))):
        cu = bpy.data.curves.new("capt%d" % k, 'FONT'); cu.body = text; cu.align_x = 'CENTER'; cu.align_y = 'CENTER'; cu.size = 1.0
        if font: cu.font = font
        cu.offset = off; cu.materials.append(mat)
        o = bpy.data.objects.new("capt%d" % k, cu); sc.collection.objects.link(o); o.location = (0, 0, z); objs.append(o)
    cd = bpy.data.cameras.new("capcam"); cd.type = 'ORTHO'
    co = bpy.data.objects.new("capcam", cd); sc.collection.objects.link(co); co.location = (0, 0, 5); sc.camera = co
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    sc.view_layers[0].update()
    wtxt = max(objs[0].dimensions.x, 0.1) + 0.3
    cd.ortho_scale = max(wtxt / 0.86, 1.0 / 0.115)        # cap height limited, width fitted
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True, scene=sc.name)
    img = bpy.data.images.load(path)
    a = np.empty(RW * 300 * 4, dtype=np.float32); img.pixels.foreach_get(a)
    a = a.reshape(300, RW, 4)
    bpy.data.images.remove(img); bpy.data.scenes.remove(sc)
    return a


def build_overlays():
    yy, xx = np.mgrid[0:RH, 0:RW].astype(np.float32)
    r = np.hypot((xx - RW / 2) / (RW * 0.72), (yy - RH * 0.52) / (RH * 0.62))
    va = 0.62 * np_sstep(0.62, 1.12, r)
    vig = np.zeros((RH, RW, 4), dtype=np.float32); vig[..., 3] = va
    imgs = {}
    def mk(name, arr):
        im = bpy.data.images.new(name, RW, RH, alpha=True, float_buffer=True)
        im.colorspace_settings.name = 'Non-Color'
        im.pixels.foreach_set(arr.ravel()); im.update()
        fp = os.path.join(TMP, name + ".exr"); im.filepath_raw = fp; im.file_format = 'OPEN_EXR'; im.save()
        im2 = bpy.data.images.load(fp); im2.colorspace_settings.name = 'Non-Color'
        return im2
    imgs['vig'] = mk("ov_vig", vig)
    for key, text in (('cap1', "EVERY EVENING"), ('cap2', "SAME WELL")):
        a = render_caption(text, os.path.join(TMP, key + ".png"))
        full = vig.copy(); y0 = int(RH * 0.205) - 150
        ca = a[..., 3:4]; rgb = (a[..., :3] ** 2.2) * 6.5
        reg = full[y0:y0 + 300]
        reg[..., :3] = rgb * ca + reg[..., :3] * (1 - ca)
        reg[..., 3:4] = ca + reg[..., 3:4] * (1 - ca)
        imgs[key] = mk("ov_" + key, full)
    CH['ov_imgs'] = imgs


def build_comp():
    ng = bpy.data.node_groups.new("comp", "CompositorNodeTree")
    ng.interface.new_socket(name="Image", in_out='OUTPUT', socket_type='NodeSocketColor')
    N, L = ng.nodes, ng.links
    rl = N.new("CompositorNodeRLayers"); rl.scene = scene
    gl = N.new("CompositorNodeGlare")
    gl.inputs["Type"].default_value = 'Bloom'; gl.inputs["Quality"].default_value = 'High'
    gl.inputs["Threshold"].default_value = 7.0; gl.inputs["Smoothness"].default_value = 0.4
    gl.inputs["Strength"].default_value = 0.55; gl.inputs["Size"].default_value = 0.62
    gl.inputs["Saturation"].default_value = 1.0
    L.new(rl.outputs["Image"], gl.inputs["Image"])
    im = N.new("CompositorNodeImage"); im.image = CH['ov_imgs']['vig']; CH['ov_node'] = im
    ao = N.new("CompositorNodeAlphaOver")
    L.new(gl.outputs["Image"], ao.inputs["Background"]); L.new(im.outputs["Image"], ao.inputs["Foreground"])
    out = N.new("NodeGroupOutput"); L.new(ao.outputs["Image"], out.inputs[0])
    scene.compositing_node_group = ng
    try: scene.render.use_compositing = True
    except Exception: pass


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


def setup_render():
    r = scene.render
    r.resolution_x = RW; r.resolution_y = RH; r.resolution_percentage = SCALE; r.fps = FPS
    r.image_settings.file_format = 'PNG'; r.image_settings.color_mode = 'RGB'; r.image_settings.compression = 30
    scene.frame_start = 1; scene.frame_end = NF
    vs = scene.view_settings
    vs.view_transform = 'AgX'; vs.look = 'AgX - Punchy'; vs.exposure = 0.4; vs.gamma = 1.0
    if ENGINE == 'CYCLES':
        r.engine = 'CYCLES'; c = scene.cycles
        print("cycles device:", use_gpu(c))
        c.samples = SAMPLES or 64; c.use_adaptive_sampling = True; c.adaptive_threshold = 0.04
        c.use_denoising = True
        try: c.denoiser = 'OPENIMAGEDENOISE'; c.denoising_use_gpu = True
        except Exception: pass
        c.max_bounces = 5; c.diffuse_bounces = 3; c.glossy_bounces = 2; c.transmission_bounces = 3; c.volume_bounces = 0
        c.transparent_max_bounces = 4; c.sample_clamp_indirect = 6.0; c.caustics_reflective = False; c.caustics_refractive = False
    else:
        r.engine = 'BLENDER_EEVEE'; e = scene.eevee
        e.taa_render_samples = SAMPLES or 48
        e.use_raytracing = True; e.ray_tracing_method = 'SCREEN'
        e.ray_tracing_options.resolution_scale = '2'; e.ray_tracing_options.trace_max_roughness = 0.6
        e.use_fast_gi = True; e.fast_gi_method = 'GLOBAL_ILLUMINATION'; e.fast_gi_distance = 4.0
        e.use_shadows = True; e.shadow_ray_count = 2; e.shadow_step_count = 6
        e.use_volumetric_shadows = True; e.volumetric_tile_size = '4'; e.volumetric_samples = 64
        e.volumetric_start = 0.3; e.volumetric_end = 110.0
        e.use_bokeh_jittered = True; e.bokeh_overblur = 8.0; e.bokeh_max_size = 100.0
        try: e.use_overscan = True; e.overscan_size = 5.0
        except Exception: pass


# ---------------------------------------------------------------- build
build_world(); build_lights(); build_ground(); scatter_grass(); build_hills(); build_tree(); build_hut(); build_props(); build_well()
build_character(); build_motes(); build_camera(); setup_render()
if os.environ.get("SF_POST", "1") == "1":
    build_overlays(); build_comp()
print("BUILD %.1fs" % (time.time() - T0))


def render_frame(f, path):
    path = os.path.abspath(path); os.makedirs(os.path.dirname(path), exist_ok=True)
    scene.frame_set(f); apply(f)
    scene.render.filepath = path
    t = time.time(); bpy.ops.render.render(write_still=True)
    print("FRAME %d %.2fs" % (f, time.time() - t)); sys.stdout.flush()


if MODE == "still":
    render_frame(int(argv[1]), argv[2])
elif MODE == "render":
    a, b, d = int(argv[1]), int(argv[2]), argv[3]
    os.makedirs(d, exist_ok=True)
    t = time.time()
    for f in range(a, b + 1):
        render_frame(f, os.path.join(d, "f_%04d.png" % f))
    print("TOTAL %.1fs for %d frames" % (time.time() - t, b - a + 1))
elif MODE == "frames":
    d = argv[1]; os.makedirs(d, exist_ok=True)
    for f in [int(x) for x in argv[2:]]:
        render_frame(f, os.path.join(d, "f_%04d.png" % f))
elif MODE == "save":
    scene.frame_set(int(argv[1])); apply(int(argv[1])); bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(argv[2]))
