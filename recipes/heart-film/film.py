"""film.py -- "Why your heart never gets tired": one 38 s vertical film, 18 shots, every shot a function of time.

blender -b --factory-startup -P film.py -- shots                      print the shot table (frames come from voice/timing.json)
blender -b --factory-startup -P film.py -- still <frame> <out.png>    one film frame (the shot that owns it is built)
blender -b --factory-startup -P film.py -- render <a> <b> <dir>       frames a..b (must lie inside ONE shot) as f_0001.png
Normally run through <skill>/scripts/film.sh so only one render uses the GPU.

Four sets, built only when the shot needs them:
  human  (Cycles, AgX Punchy)   Rocketbox man in daylight, X-ray torso, heart inside       CINE3D_CHARACTER=/path/Male_Adult_01
  heart  (EEVEE, Standard)      hero heart with coronary arteries, odometer counter, squeeze/rest bar
  fibre  (EEVEE, Standard)      heart-muscle fibre packed with mitochondria + pale leg-muscle fibre
  vessel (EEVEE, Standard)      inside a coronary artery, red cells
env: PCT (resolution %), SPP_H (Cycles samples, 20), SPP_M (EEVEE samples, 24), EXPO_M, KEYL/RIML/FILL (macro light gain),
     MB=0 (no motion blur), NOSHAKE=1
"""
import bpy, bmesh, sys, os, math, random, json, time
import numpy as np
from mathutils import Vector, Quaternion, Matrix, noise
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ["shots"]
FPS, W, H = 30, 720, 1280
PCT = int(os.environ.get("PCT", "100"))
SPP_H = int(os.environ.get("SPP_H", "24"))
SPP_M = int(os.environ.get("SPP_M", "36"))
rad = math.radians
V = Vector
BPM = 70.0

# ============================================================== timing -> shot table
TIMING = json.load(open(os.path.join(HERE, "voice", "timing.json")))
def L(i): return TIMING["lines"][i - 1]["start"]
def Wd(i, k): return TIMING["lines"][i - 1]["words"][k]["start"]
DUR = TIMING["duration"]
NFR = int(DUR * FPS)
_cuts = [("s01", "human", 0.0), ("s02", "heart", L(2) - 0.09), ("s03", "human", L(3) - 0.09), ("s04", "fibre", L(4) - 0.09),
         ("s05", "heart", L(5) - 0.09), ("s06", "fibre", L(6) - 0.09), ("s07", "fibre", Wd(6, 5) - 0.07),
         ("s08", "fibre", L(7) - 0.09), ("s09", "fibre", Wd(7, 8) - 0.12), ("s10", "heart", L(8) - 0.09),
         ("s11", "heart", L(9) - 0.09), ("s12", "vessel", L(10) - 0.09), ("s13", "heart", L(11) - 0.09),
         ("s14", "human", L(12) - 0.09), ("s15", "heart", Wd(12, 4) - 0.12), ("s16", "human", L(13) - 0.09),
         ("s17", "heart", L(14) - 0.09), ("s18", "human", Wd(14, 5) - 0.10)]
SHOTS = []
for _i, (_n, _s, _t) in enumerate(_cuts):
    f0 = int(round(_t * FPS)) + 1
    f1 = (int(round(_cuts[_i + 1][2] * FPS)) if _i + 1 < len(_cuts) else NFR)
    SHOTS.append(dict(name=_n, set=_s, f0=f0, f1=f1, T=(f1 - f0 + 1) / FPS))
def shot_of(frame):
    for s in SHOTS:
        if s["f0"] <= frame <= s["f1"]: return s
    raise SystemExit("frame %d is outside the film (1..%d)" % (frame, NFR))

if argv[0] == "shots":
    for s in SHOTS:
        print("SHOT %s %-6s %4d %4d  %.2f s" % (s["name"], s["set"], s["f0"], s["f1"], s["T"]), flush=True)
    print("TOTAL %d frames %.2f s" % (NFR, NFR / FPS), flush=True)
    sys.exit(0)
if argv[0] == "still":
    SHOT = shot_of(int(argv[1])); FA = FB = int(argv[1])
else:
    SHOT = shot_of(int(argv[1])); FA, FB = int(argv[1]), int(argv[2])
    if FB > SHOT["f1"]: raise SystemExit("render range must stay inside one shot (%s ends at %d)" % (SHOT["name"], SHOT["f1"]))
SN, SET, F0, F1, T_SHOT = SHOT["name"], SHOT["set"], SHOT["f0"], SHOT["f1"], SHOT["T"]
KEY_FRAMES = range(FA - 1, FB + 2)          # one extra each side for motion blur
print("BUILD shot %s set %s frames %d-%d (rendering %d-%d)" % (SN, SET, F0, F1, FA, FB), flush=True)

# ============================================================== easing: the camera language of this film
def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def lerp(a, b, t): return a + (b - a) * t
def smooth(x):
    x = clamp(x); return x * x * x * (x * (x * 6 - 15) + 10)
def ease(t, a, b): return smooth((t - a) / float(b - a))
def spring(u, tau=0.07, beta=1.25):
    """0 -> 1 fast with a small overshoot (about 8 %) and settle. tau is in units of u."""
    if u <= 0: return 0.0
    a = u / tau
    return 1.0 - math.exp(-a) * (math.cos(beta * a) + math.sin(beta * a) / beta)
def whip(u, tau=0.07, creep=0.18, beta=1.25):
    """whip push that settles: most of the distance in the first third, then a slow creep to 1 at u=1."""
    u = max(0.0, u)
    return (1.0 - creep) * spring(u, tau, beta) + creep * min(u, 1.2)

# ---- camera shape from the style profile (copy-any-style). The film was made with front-loaded whips that settle
# (about 70 % of a move in its first quarter). The studied Zack D. Films Shorts spread each move over the shot
# (28 % in the first quarter). profile.json next to this file (or COPYSTYLE_PROFILE) with build.camera.front_share
# below 0.45 switches to "spread"; CAMERA=whip|spread overrides; no profile keeps the original whips.
def _camera_shape():
    if os.environ.get("CAMERA") in ("whip", "spread"):
        return os.environ["CAMERA"]
    for p in (os.environ.get("COPYSTYLE_PROFILE"), os.path.join(HERE, "profile.json")):
        if p and os.path.exists(p):
            fs = ((json.load(open(p)).get("build") or {}).get("camera") or {}).get("front_share")
            return "spread" if (fs is not None and fs < 0.45) else "whip"
    return "whip"
CAMERA_SHAPE = _camera_shape()
if CAMERA_SHAPE == "spread":
    _whip_original = whip
    def whip(u, tau=0.07, creep=0.18, beta=1.25):
        """the same start and end as the original whip, but the move is spread over the shot: an ease-in-out with a
        small late overshoot, so the speed sits in the middle of the shot and in the transition to the next one"""
        u = max(0.0, u)
        return smooth(min(u, 1.0)) * 0.97 + 0.03 * spring(u, 0.35, beta)
print("CAMERA shape %s" % CAMERA_SHAPE, flush=True)

def expo_io(u):
    u = clamp(u)
    return 0.5 * 2 ** (20 * u - 10) if u < 0.5 else 1 - 0.5 * 2 ** (-20 * u + 10)
def back_out(u, s=1.9):
    u = clamp(u) - 1.0; return u * u * ((s + 1) * u + s) + 1.0
def vlerp(a, b, t): return a + (b - a) * t
def shake(t, seed, amp):
    """deterministic handheld noise, a few slow sines"""
    if os.environ.get("NOSHAKE"): return Vector((0, 0, 0))
    s = seed * 1.713
    return Vector((math.sin(t * 5.1 + s) + 0.6 * math.sin(t * 8.7 + 2.1 * s) + 0.3 * math.sin(t * 13.3 + s * 0.7),
                   math.sin(t * 4.3 + 1.3 * s) + 0.6 * math.sin(t * 9.9 + 0.4 * s),
                   math.sin(t * 5.7 + 2.9 * s) + 0.6 * math.sin(t * 7.9 + 1.7 * s) + 0.3 * math.sin(t * 12.1 + s))) * (amp / 1.9)

# ============================================================== heartbeat (pure function of the beat clock)
def beat(tb):
    """tb seconds on the beat clock -> (squeeze, twist, atrial kick, glow, phase).
    phase 0.00-0.10 atria kick, 0.10-0.46 ventricles squeeze and twist, 0.46-1.00 REST (slow passive fill)."""
    ph = (tb * BPM / 60.0) % 1.0
    up = smooth((ph - 0.10) / 0.11); down = smooth((ph - 0.30) / 0.16)
    sq = up * (1.0 - down)
    fill = smooth((ph - 0.46) / 0.50) if ph >= 0.46 else (1.0 if ph < 0.10 else 1.0 - up)
    at = math.exp(-((ph - 0.05) / 0.035) ** 2) + math.exp(-((ph - 1.05) / 0.035) ** 2)
    tw = smooth((ph - 0.12) / 0.12) * (1.0 - smooth((ph - 0.32) / 0.16))
    return sq - 0.22 * fill * (1 - sq), tw, at, 0.25 + 0.9 * sq + 0.25 * at, ph
def beat_clock(f):
    t = (f - 1) / FPS
    if SN == "s13":                                   # slow motion: the squeeze lets go, then it just rests
        return (0.31 + 0.36 * (f - F0) / FPS) * 60.0 / BPM
    return t

# ============================================================== small helpers
def new_mat(name):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    return m, nt, nt.nodes, nt.links
def N(nodes, typ, **kw):
    n = nodes.new(typ)
    for k, v in kw.items(): setattr(n, k, v)
    return n
def math_node(nodes, links, op, a, b=None, clamp_=False):
    n = nodes.new("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp_
    for i, v in enumerate((a, b)):
        if v is None: continue
        if isinstance(v, (int, float)): n.inputs[i].default_value = v
        else: links.new(v, n.inputs[i])
    return n.outputs[0]
def maprange(nodes, links, v, a, b, c, d, smoothstep=False):
    n = nodes.new("ShaderNodeMapRange"); n.clamp = True
    if smoothstep: n.interpolation_type = "SMOOTHSTEP"
    links.new(v, n.inputs[0])
    for i, x in zip((1, 2, 3, 4), (a, b, c, d)): n.inputs[i].default_value = x
    return n.outputs[0]
def mixcol(nodes, links, fac, a, b, blend="MIX"):
    n = nodes.new("ShaderNodeMix"); n.data_type = "RGBA"; n.blend_type = blend
    for sock, v in ((n.inputs[0], fac), (n.inputs[6], a), (n.inputs[7], b)):
        if isinstance(v, (int, float)): sock.default_value = v
        elif isinstance(v, tuple): sock.default_value = v
        else: links.new(v, sock)
    return n.outputs[2]
def key(ob, path, f): ob.keyframe_insert(path, frame=f)
def link(ob):
    bpy.context.scene.collection.objects.link(ob); return ob
def mesh_obj(name, verts, faces, smooth_=True):
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(v) for v in verts], [], faces); me.update()
    if smooth_:
        for p in me.polygons: p.use_smooth = True
    return link(bpy.data.objects.new(name, me))
def emit_mat(name, color, strength):
    m, nt, nodes, links = new_mat(name)
    out = N(nodes, "ShaderNodeOutputMaterial"); em = N(nodes, "ShaderNodeEmission")
    em.inputs["Color"].default_value = color; em.inputs["Strength"].default_value = strength
    links.new(em.outputs[0], out.inputs[0]); return m
FONT = None
def text_obj(body, size, mat, extrude=0.02):
    global FONT
    if FONT is None:
        for p in ("/System/Library/Fonts/Supplemental/Arial Black.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"):
            if os.path.exists(p):
                try: FONT = bpy.data.fonts.load(p); break
                except Exception: pass
        if FONT is None: FONT = False
    cu = bpy.data.curves.new("txt", "FONT"); cu.body = body; cu.size = size; cu.extrude = extrude
    cu.align_x = "CENTER"; cu.align_y = "CENTER"
    if FONT: cu.font = FONT
    cu.materials.append(mat)
    ob = link(bpy.data.objects.new("txt_" + body, cu)); ob.rotation_euler = (rad(90), 0, 0)
    return ob

# ============================================================== scene reset
bpy.ops.wm.read_factory_settings(use_empty=True)
try: bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
except Exception as e: print("interp pref", e)
scene = bpy.context.scene
scene.render.fps = FPS
scene.frame_start, scene.frame_end = 1, NFR
scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = W, H, PCT
cam = bpy.data.cameras.new("cam"); camo = link(bpy.data.objects.new("cam", cam)); scene.camera = camo
cam.sensor_fit = "VERTICAL"; cam.sensor_height = 36.0
camo.rotation_mode = "QUATERNION"
cam.dof.use_dof = True; cam.dof.aperture_blades = 0
RIG = link(bpy.data.objects.new("rig", None)); RIG.rotation_mode = "QUATERNION"

# ============================================================== the heart (shared by the human set and the heart set)
H_B = Vector((-0.05, 0.0, 0.28))                  # centre of the base (valve plane)
H_AX = (Vector((0.30, -0.02, -0.62)) - H_B).normalized()   # long axis, base -> apex
_e1 = Vector((0, -1, 0)); _e1 = (_e1 - H_AX * _e1.dot(H_AX)).normalized()     # "front"
_e2 = H_AX.cross(_e1)
if _e2.x < 0: _e2 = -_e2                          # theta grows toward the viewer's right (the heart's left side)
COL = {0: (0.43, 0.024, 0.022), 1: (0.36, 0.022, 0.04), 2: (0.78, 0.17, 0.11), 3: (0.20, 0.27, 0.62), 4: (0.13, 0.19, 0.52)}

def beat_group(ctl, Lv):
    """Geometry nodes: squeeze toward the long axis, shorten base-to-apex, twist the apex, kick the atria.
    Reads the control empty's location = (squeeze, twist, atrial)."""
    g = bpy.data.node_groups.new("Beat", "GeometryNodeTree")
    g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nd, lk = g.nodes, g.links
    gi, go = nd.new("NodeGroupInput"), nd.new("NodeGroupOutput")
    def m(op, a, b=None): return math_node(nd, lk, op, a, b)
    def mr(v, a, b, c, d): return maprange(nd, lk, v, a, b, c, d, True)
    def vm(op, a, b=None, scale=None):
        n = nd.new("ShaderNodeVectorMath"); n.operation = op
        for i, v in enumerate((a, b)):
            if v is None: continue
            if isinstance(v, Vector): n.inputs[i].default_value = v
            else: lk.new(v, n.inputs[i])
        if scale is not None:
            if isinstance(scale, (int, float)): n.inputs["Scale"].default_value = scale
            else: lk.new(scale, n.inputs["Scale"])
        return n
    oi = nd.new("GeometryNodeObjectInfo"); oi.inputs["Object"].default_value = ctl; oi.transform_space = "ORIGINAL"
    sp3 = nd.new("ShaderNodeSeparateXYZ"); lk.new(oi.outputs["Location"], sp3.inputs[0])
    sq, tw, at = sp3.outputs[0], sp3.outputs[1], sp3.outputs[2]
    pos = nd.new("GeometryNodeInputPosition")
    d = vm("SUBTRACT", pos.outputs[0], H_B).outputs[0]
    h = vm("DOT_PRODUCT", d, H_AX).outputs["Value"]
    r = vm("SUBTRACT", d, vm("SCALE", H_AX, None, h).outputs[0]).outputs[0]
    wv = mr(h, 0.0, 0.28, 0.0, 1.0)                               # ventricles only
    bell = m("MULTIPLY", wv, mr(h, 0.75 * Lv, Lv, 1.0, 0.55))     # the apex squeezes less
    rot = nd.new("ShaderNodeVectorRotate"); rot.rotation_type = "AXIS_ANGLE"
    lk.new(r, rot.inputs["Vector"]); rot.inputs["Center"].default_value = (0, 0, 0); rot.inputs["Axis"].default_value = H_AX
    lk.new(m("MULTIPLY", tw, mr(h, 0.0, Lv, 0.0, 0.34)), rot.inputs["Angle"])
    atr = m("MULTIPLY", mr(h, 0.0, -0.22, 0.0, 1.0), mr(h, -0.42, -0.70, 1.0, 0.0))
    k = m("SUBTRACT", m("SUBTRACT", 1.0, m("MULTIPLY", m("MULTIPLY", sq, 0.17), bell)), m("MULTIPLY", m("MULTIPLY", at, 0.09), atr))
    r2 = vm("SCALE", rot.outputs[0], None, k).outputs[0]
    # the base is pulled toward the apex in systole; the great vessels above follow less and less
    sh = m("MULTIPLY", m("MULTIPLY", sq, 0.075 * Lv), m("MULTIPLY", mr(h, 0.0, Lv, 1.0, 0.0), mr(h, -0.2, -1.1, 1.0, 0.0)))
    h2 = m("ADD", h, sh)
    p2 = vm("ADD", vm("ADD", H_B, vm("SCALE", H_AX, None, h2).outputs[0]).outputs[0], r2).outputs[0]
    sp = nd.new("GeometryNodeSetPosition")
    lk.new(gi.outputs[0], sp.inputs["Geometry"]); lk.new(p2, sp.inputs["Position"]); lk.new(sp.outputs[0], go.inputs[0])
    return g

def tube_mesh(name, paths, segs=10):
    """paths: list of (points, radii, u0). Swept circles; attribute 'u' = distance along the artery from its root."""
    verts, faces, us = [], [], []
    for pts, radii, u0 in paths:
        n = len(pts); base = len(verts)
        tang = [(pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized() for i in range(n)]
        nrm = tang[0].orthogonal().normalized(); dist = u0
        for i in range(n):
            if i:
                dist += (pts[i] - pts[i - 1]).length
                nrm = (nrm - tang[i] * nrm.dot(tang[i])).normalized()
            bn = tang[i].cross(nrm)
            for j in range(segs):
                a = 2 * math.pi * j / segs
                verts.append(pts[i] + (nrm * math.cos(a) + bn * math.sin(a)) * radii[i]); us.append(dist)
        for i in range(n - 1):
            for j in range(segs):
                k = (j + 1) % segs
                faces.append((base + i * segs + j, base + i * segs + k, base + (i + 1) * segs + k, base + (i + 1) * segs + j))
        verts.append(pts[-1] + tang[-1] * radii[-1]); us.append(dist)
        for j in range(segs):
            faces.append((base + (n - 1) * segs + j, base + (n - 1) * segs + (j + 1) % segs, len(verts) - 1))
    ob = mesh_obj(name, verts, faces)
    a = ob.data.attributes.new("u", "FLOAT", "POINT"); a.data.foreach_set("value", us)
    return ob

def mat_heart(name, sss):
    m, nt, nodes, links = new_mat(name)
    out = N(nodes, "ShaderNodeOutputMaterial"); p = N(nodes, "ShaderNodeBsdfPrincipled")
    tc = N(nodes, "ShaderNodeTexCoord")
    col = N(nodes, "ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name="col")
    fat = N(nodes, "ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name="fat")
    nz = N(nodes, "ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 2.6; nz.inputs["Detail"].default_value = 5.0
    links.new(tc.outputs["Object"], nz.inputs["Vector"])
    # muscle-fibre streaks: noise stretched along the long axis
    mp = N(nodes, "ShaderNodeMapping"); mp.inputs["Scale"].default_value = (9.0, 9.0, 1.6); mp.inputs["Rotation"].default_value = (0, rad(-28), 0)
    links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nf = N(nodes, "ShaderNodeTexNoise"); nf.inputs["Scale"].default_value = 2.2; nf.inputs["Detail"].default_value = 3.0
    links.new(mp.outputs[0], nf.inputs["Vector"])
    shade = math_node(nodes, links, "MULTIPLY", maprange(nodes, links, nz.outputs[0], 0.25, 0.75, 0.70, 1.22), maprange(nodes, links, nf.outputs[0], 0.3, 0.7, 0.82, 1.12))
    base = mixcol(nodes, links, 1.0, col.outputs["Color"], shade, "MULTIPLY")
    # pale yellow fat along the grooves where the arteries run, broken up by noise
    nz2 = N(nodes, "ShaderNodeTexNoise"); nz2.inputs["Scale"].default_value = 11.0; nz2.inputs["Detail"].default_value = 4.0
    links.new(tc.outputs["Object"], nz2.inputs["Vector"])
    fm = math_node(nodes, links, "MULTIPLY", fat.outputs["Fac"], maprange(nodes, links, nz2.outputs[0], 0.30, 0.62, 0.25, 1.0), clamp_=True)
    base = mixcol(nodes, links, math_node(nodes, links, "MULTIPLY", fm, 0.78), base, (0.92, 0.60, 0.26, 1))
    links.new(base, p.inputs["Base Color"])
    p.inputs["Subsurface Weight"].default_value = 0.85; p.inputs["Subsurface Radius"].default_value = (1.0, 0.16, 0.08)
    p.inputs["Subsurface Scale"].default_value = sss
    p.inputs["Roughness"].default_value = 0.27; p.inputs["Coat Weight"].default_value = 0.75; p.inputs["Coat Roughness"].default_value = 0.07
    p.inputs["Specular IOR Level"].default_value = 0.6
    bump = N(nodes, "ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.30; bump.inputs["Distance"].default_value = 0.03
    links.new(math_node(nodes, links, "ADD", math_node(nodes, links, "ADD", nf.outputs[0], math_node(nodes, links, "MULTIPLY", nz.outputs[0], 0.6)),
                        math_node(nodes, links, "MULTIPLY", fm, 0.8)), bump.inputs["Height"])
    links.new(bump.outputs[0], p.inputs["Normal"])
    glow = N(nodes, "ShaderNodeAttribute", attribute_type="OBJECT", attribute_name="glow")
    lw = N(nodes, "ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.35
    links.new(mixcol(nodes, links, lw.outputs["Facing"], (1.0, 0.03, 0.02, 1), (1.0, 0.16, 0.06, 1)), p.inputs["Emission Color"])
    links.new(glow.outputs["Fac"], p.inputs["Emission Strength"])
    links.new(p.outputs[0], out.inputs[0])
    return m

def mat_artery(name, sss):
    """coronary arteries: glossy bright red, with a band of light that travels from the root (attribute u, property flow)"""
    m, nt, nodes, links = new_mat(name)
    out = N(nodes, "ShaderNodeOutputMaterial"); p = N(nodes, "ShaderNodeBsdfPrincipled")
    p.inputs["Base Color"].default_value = (0.86, 0.045, 0.03, 1)
    p.inputs["Subsurface Weight"].default_value = 0.5; p.inputs["Subsurface Radius"].default_value = (1.0, 0.2, 0.1); p.inputs["Subsurface Scale"].default_value = sss
    p.inputs["Roughness"].default_value = 0.22; p.inputs["Coat Weight"].default_value = 0.8; p.inputs["Coat Roughness"].default_value = 0.06
    u = N(nodes, "ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name="u")
    fl = N(nodes, "ShaderNodeAttribute", attribute_type="OBJECT", attribute_name="flow")
    vg = N(nodes, "ShaderNodeAttribute", attribute_type="OBJECT", attribute_name="vglow")
    ph = math_node(nodes, links, "SUBTRACT", math_node(nodes, links, "DIVIDE", u.outputs["Fac"], 1.15), fl.outputs["Fac"])
    band = math_node(nodes, links, "POWER", math_node(nodes, links, "ADD", math_node(nodes, links, "MULTIPLY", math_node(nodes, links, "COSINE", math_node(nodes, links, "MULTIPLY", ph, 2 * math.pi)), 0.5), 0.5), 5.0)
    p.inputs["Emission Color"].default_value = (1.0, 0.22, 0.05, 1)
    links.new(math_node(nodes, links, "MULTIPLY", vg.outputs["Fac"], math_node(nodes, links, "ADD", math_node(nodes, links, "MULTIPLY", band, 7.0), 0.35)), p.inputs["Emission Strength"])
    links.new(p.outputs[0], out.inputs[0])
    return m

def build_heart(sss_scale=1.0):
    """returns dict(ob, vessels, ctl, lad=[(point, normal)], Lv). Local frame: front = -Y, up = +Z, about 2.2 units tall."""
    mb = bpy.data.metaballs.new("heart_mb"); mb.resolution = 0.035; mb.render_resolution = 0.035; mb.threshold = 0.6
    els = []                                   # (centre, radius, part) for colouring
    def ball(co, r, sx=1, sy=1, sz=1, rot=None, part=0):
        e = mb.elements.new(type="ELLIPSOID"); e.co = co; e.radius = r
        e.size_x, e.size_y, e.size_z = sx, sy, sz
        if rot: e.rotation = rot
        els.append((co, r, part))
    def tube(pts, r, part, r_end=None):
        for i in range(len(pts) - 1):
            a, b = Vector(pts[i]), Vector(pts[i + 1]); n = max(2, int((b - a).length / (r * 0.45)))
            for k in range(n + (1 if i == len(pts) - 2 else 0)):
                e = mb.elements.new(type="BALL"); e.co = a.lerp(b, k / n); e.radius = r
                els.append((tuple(e.co), r, part))
    tilt = Quaternion((0, 1, 0), rad(-28))
    ball((0.06, 0.0, -0.12), 0.72, 0.80, 0.72, 1.0, tilt)              # left ventricle mass
    ball((0.27, -0.03, -0.52), 0.42)                                    # apex
    ball((-0.20, -0.14, 0.00), 0.50, 0.9, 0.8, 1.0)                     # right ventricle
    ball((-0.03, -0.20, -0.30), 0.40, 0.9, 0.7, 1.0, tilt)              # right ventricle running down the front
    ball((-0.04, -0.19, 0.20), 0.34)                                    # outflow cone under the pulmonary trunk
    ball((0.26, 0.10, 0.30), 0.40, part=1)                              # left atrium
    ball((-0.34, 0.02, 0.30), 0.42, part=1)                             # right atrium
    ball((-0.27, -0.20, 0.40), 0.22, 1.2, 0.8, 0.8, part=1)             # right auricle
    ball((0.40, -0.10, 0.36), 0.20, 0.8, 0.8, 1.1, part=1)              # left auricle
    tube([(0.02, 0.02, 0.30), (-0.02, 0.02, 0.70), (0.10, 0.08, 0.92), (0.30, 0.16, 0.90), (0.42, 0.22, 0.70), (0.44, 0.26, 0.30)], 0.23, 2)   # aorta + arch
    tube([(0.02, 0.05, 0.95), (-0.04, 0.05, 1.30)], 0.12, 2)            # three arch branches
    tube([(0.17, 0.11, 0.98), (0.17, 0.10, 1.36)], 0.11, 2)
    tube([(0.31, 0.18, 0.94), (0.37, 0.19, 1.28)], 0.11, 2)
    tube([(-0.06, -0.14, 0.30), (0.06, -0.12, 0.56), (0.30, -0.04, 0.66), (0.56, 0.06, 0.62)], 0.19, 3)       # pulmonary trunk, left branch
    tube([(0.10, -0.08, 0.60), (-0.10, 0.16, 0.62), (-0.40, 0.22, 0.58)], 0.14, 3)                              # right branch behind the aorta
    tube([(-0.36, 0.02, 0.40), (-0.36, 0.04, 0.95)], 0.19, 4)           # superior vena cava
    tube([(-0.36, 0.08, 0.20), (-0.38, 0.14, -0.22)], 0.16, 4)          # inferior vena cava stub
    tmp = link(bpy.data.objects.new("heart_tmp", mb))
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    raw = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
    bpy.data.objects.remove(tmp)
    ob = link(bpy.data.objects.new("heart", raw))
    sm = ob.modifiers.new("smooth", "SMOOTH"); sm.factor = 0.8; sm.iterations = 6
    bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))      # smoothing baked in
    ob.modifiers.clear(); ob.data = mesh; bpy.data.meshes.remove(raw)
    for p in mesh.polygons: p.use_smooth = True
    nv = len(mesh.vertices)
    P = np.zeros(nv * 3, np.float32); mesh.vertices.foreach_get("co", P); P = P.reshape(nv, 3)
    P[:, 0] *= 1.14; mesh.vertices.foreach_set("co", P.ravel()); mesh.update()      # a real heart is broader than the ball model
    # colour per vertex: blend of the nearest elements' part colours (muscle, atria, aorta red, pulmonary blue, veins blue)
    C = np.array([e[0] for e in els], np.float32); R = np.array([e[1] for e in els], np.float32)
    PC = np.array([COL[e[2]] for e in els], np.float32)
    Pn = P.copy(); Pn[:, 0] /= 1.14
    d = np.linalg.norm(Pn[:, None, :] - C[None, :, :], axis=2) / R[None, :]
    w = np.maximum(d, 0.05) ** -7.0; w /= w.sum(axis=1, keepdims=True)
    cols = np.concatenate([w @ PC, np.ones((nv, 1), np.float32)], axis=1)
    ca = mesh.attributes.new("col", "FLOAT_COLOR", "POINT"); ca.data.foreach_set("color", cols.ravel())
    ax = np.array(H_AX, np.float32); hb = np.array(H_B, np.float32)
    hh = (P - hb) @ ax
    vent = (w[:, [i for i, e in enumerate(els) if e[2] == 0]].sum(axis=1) > 0.5)
    Lv = float(hh[vent].max())
    print("HEART verts", nv, "bounds", P.min(axis=0).round(2), P.max(axis=0).round(2), "Lv %.3f" % Lv, flush=True)
    # ---- coronary arteries: paths in (fraction of the long axis, angle round it), ray-cast onto the surface
    bvh = BVHTree.FromPolygons([tuple(v) for v in P], [tuple(p.vertices) for p in mesh.polygons])
    def surf(hf, th):
        o = H_B + H_AX * (hf * Lv); dr = (_e1 * math.cos(rad(th)) + _e2 * math.sin(rad(th))).normalized()
        loc, nrm, idx, dist = bvh.ray_cast(o + dr * 4.0, -dr)
        if loc is None: return None, None
        return loc, nrm
    def path(ctrl, r0, r1, seed, n=70, wig=2.0):
        pts, nrms = [], []
        for i in range(n):
            x = i / (n - 1.0) * (len(ctrl) - 1); j = min(int(x), len(ctrl) - 2); f = x - j
            hf = lerp(ctrl[j][0], ctrl[j + 1][0], f); th = lerp(ctrl[j][1], ctrl[j + 1][1], f)
            th += wig * math.sin(i * 0.55 + seed) * min(1.0, i / 8.0); hf += 0.012 * math.sin(i * 0.4 + seed * 2) * min(1.0, i / 8.0)
            loc, nrm = surf(hf, th)
            if loc is None: continue
            pts.append(loc); nrms.append(nrm)
        for _ in range(3):
            pts = [pts[0]] + [(pts[i - 1] + pts[i] * 2 + pts[i + 1]) / 4 for i in range(1, len(pts) - 1)] + [pts[-1]]
        radii = [lerp(r0, r1, (i / (len(pts) - 1.0)) ** 0.8) for i in range(len(pts))]
        pts = [p + nn * (r * 0.45) for p, nn, r in zip(pts, nrms, radii)]
        return pts, radii, nrms
    def ulen(pts, k): return sum((pts[i] - pts[i - 1]).length for i in range(1, k + 1))
    arteries, veins, allpts = [], [], []
    lad, lad_r, lad_n = path([(-0.06, 26), (0.05, 22), (0.30, 16), (0.60, 12), (0.86, 10), (0.99, 8)], 0.050, 0.016, 1.0, 90)
    arteries.append((lad, lad_r, 0.0))
    for h0, hf1, th1, sd in ((0.26, 0.70, 62, 2.0), (0.46, 0.90, 46, 3.1), (0.18, 0.52, -22, 4.2), (0.62, 0.93, -14, 5.5)):
        k = min(range(len(lad)), key=lambda i: abs(((lad[i] - H_B).dot(H_AX)) / Lv - h0))
        th0 = math.degrees(math.atan2((lad[k] - H_B).dot(_e2), (lad[k] - H_B).dot(_e1)))
        pts, rr, _ = path([(h0, th0), (lerp(h0, hf1, 0.5), lerp(th0, th1, 0.65)), (hf1, th1)], 0.030, 0.010, sd, 40)
        arteries.append((pts, rr, ulen(lad, k)))
    cx, cx_r, _ = path([(-0.06, 26), (0.02, 48), (0.05, 85), (0.07, 125), (0.10, 165)], 0.042, 0.016, 6.0, 60, 2.0)
    arteries.append((cx, cx_r, 0.0))
    for kf, hf1, th1, sd in ((0.45, 0.80, 92, 7.0), (0.80, 0.70, 150, 8.0)):
        k = int(kf * (len(cx) - 1)); p0 = cx[k]
        th0 = math.degrees(math.atan2((p0 - H_B).dot(_e2), (p0 - H_B).dot(_e1))); h0 = (p0 - H_B).dot(H_AX) / Lv
        pts, rr, _ = path([(h0, th0), (lerp(h0, hf1, 0.5), lerp(th0, th1, 0.5)), (hf1, th1)], 0.028, 0.010, sd, 40)
        arteries.append((pts, rr, ulen(cx, k)))
    rca, rca_r, _ = path([(-0.05, -34), (0.02, -58), (0.05, -95), (0.07, -135), (0.10, -170)], 0.044, 0.016, 9.0, 60, 2.0)
    arteries.append((rca, rca_r, 0.0))
    for kf, hf1, th1, sd in ((0.30, 0.78, -50, 10.0), (0.62, 0.85, -98, 11.0), (0.95, 0.80, -160, 12.0)):
        k = int(kf * (len(rca) - 1)); p0 = rca[k]
        th0 = math.degrees(math.atan2((p0 - H_B).dot(_e2), (p0 - H_B).dot(_e1))); h0 = (p0 - H_B).dot(H_AX) / Lv
        pts, rr, _ = path([(h0, th0), (lerp(h0, hf1, 0.5), lerp(th0, th1, 0.5)), (hf1, th1)], 0.028, 0.010, sd, 40)
        arteries.append((pts, rr, ulen(rca, k)))
    gv, gv_r, _ = path([(0.02, 34), (0.30, 25), (0.60, 20), (0.90, 17)], 0.034, 0.014, 13.0, 60)   # a blue cardiac vein beside the LAD
    veins.append((gv, gv_r, 0.0))
    for a_ in arteries + veins: allpts += a_[0]
    A = np.array([tuple(p) for p in allpts], np.float32)
    dmin = np.full(nv, 9.0, np.float32)
    for i in range(0, len(A), 64):
        dmin = np.minimum(dmin, np.linalg.norm(P[:, None, :] - A[None, i:i + 64, :], axis=2).min(axis=1))
    fatv = 0.9 * np.exp(-(dmin / 0.05) ** 2) + 0.6 * np.exp(-(hh / 0.05) ** 2) * (np.linalg.norm((P - hb) - hh[:, None] * ax[None, :], axis=1) > 0.3)
    fa = mesh.attributes.new("fat", "FLOAT", "POINT"); fa.data.foreach_set("value", np.clip(fatv, 0, 1).astype(np.float32))
    ss = ob.modifiers.new("ss", "SUBSURF"); ss.levels = 1; ss.render_levels = 1
    mesh.materials.append(mat_heart("heart", 0.075 * sss_scale))
    art = tube_mesh("arteries", arteries); art.data.materials.append(mat_artery("artery", 0.03 * sss_scale))
    vein = tube_mesh("veins", veins)
    mv, nt, nodes, links = new_mat("vein")
    o_ = N(nodes, "ShaderNodeOutputMaterial"); p_ = N(nodes, "ShaderNodeBsdfPrincipled")
    p_.inputs["Base Color"].default_value = (0.10, 0.13, 0.50, 1); p_.inputs["Roughness"].default_value = 0.25; p_.inputs["Coat Weight"].default_value = 0.8
    links.new(p_.outputs[0], o_.inputs[0]); vein.data.materials.append(mv)
    ctl = link(bpy.data.objects.new("beat_ctl", None))
    grp = beat_group(ctl, Lv)
    for o in (ob, art, vein):
        md = o.modifiers.new("beat", "NODES"); md.node_group = grp
    for o in (art, vein): o.parent = ob
    ob["glow"] = 0.0; art["flow"] = 0.0; art["vglow"] = 0.0
    return dict(ob=ob, art=art, vein=vein, ctl=ctl, lad=list(zip(lad, lad_n)), Lv=Lv)

def key_heart(Hh, glow_fn, vglow_fn):
    for f in KEY_FRAMES:
        tb = beat_clock(f); sq, tw, at, gl, ph = beat(tb)
        Hh["ctl"].location = (sq, tw, at); key(Hh["ctl"], "location", f)
        Hh["ob"]["glow"] = glow_fn(f, gl); key(Hh["ob"], '["glow"]', f)
        Hh["art"]["flow"] = tb * BPM / 60.0 * 1.0; key(Hh["art"], '["flow"]', f)
        Hh["art"]["vglow"] = vglow_fn(f); key(Hh["art"], '["vglow"]', f)

# ============================================================== macro world, motes, light rig (heart + fibre sets)
def macro_world(strength=1.0, hue=0):
    w = bpy.data.worlds.new("W"); scene.world = w; w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.05, 0.004, 0.008, 1) if hue == 0 else (0.006, 0.008, 0.05, 1); bg.inputs["Strength"].default_value = strength

def build_motes(seed, n, rmin, rmax, size, color=(1.0, 0.45, 0.18, 1), strength=6.0, centre=(0, 0, 0)):
    rnd = random.Random(seed); bm = bmesh.new()
    for _ in range(n):
        d = Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1))).normalized() * rnd.uniform(rmin, rmax)
        r = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=size * rnd.uniform(0.4, 1.6))
        for v in r["verts"]: v.co += d + Vector(centre)
    me = bpy.data.meshes.new("motes"); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    ob = link(bpy.data.objects.new("motes", me)); me.materials.append(emit_mat("mote", color, strength)); ob.visible_shadow = False
    return ob

GK = float(os.environ.get("KEYL", "1")); GR = float(os.environ.get("RIML", "1")); GF = float(os.environ.get("FILL", "1"))
WARM = [(0.030, 0.002, 0.005, 1), (0.17, 0.012, 0.014, 1), (0.80, 0.21, 0.04, 1)]
BLUE = [(0.004, 0.006, 0.035, 1), (0.02, 0.04, 0.22, 1), (0.16, 0.34, 0.85, 1)]
def macro_rig(scale=1.0, power=1.0, glow_at=(0.8, 0.6, -15.0), glow_cols=WARM):
    """key / two rims / fill / kick as children of RIG, which sits on the subject and turns with the camera,
    so every angle keeps a wet rim and a readable front. Coordinates: x right, y up, z toward the camera."""
    def area(name, loc, size, watts, color, spec=1.0, shadow=True):
        ld = bpy.data.lights.new(name, "AREA"); ld.shape = "DISK"; ld.size = size * scale; ld.energy = watts * power * scale * scale
        ld.color = color; ld.volume_factor = 0.0; ld.specular_factor = spec; ld.use_shadow = shadow
        o = link(bpy.data.objects.new(name, ld)); o.parent = RIG; o.location = Vector(loc) * scale
        o.rotation_euler = (-Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        return o
    area("RimL", (-3.0, 2.2, -3.4), 2.4, 900 * GR, (1.0, 0.86, 0.74))
    area("RimR", (3.2, 0.6, -3.0), 2.6, 620 * GR, (1.0, 0.70, 0.55))
    area("Top", (0.3, 4.2, -0.8), 3.0, 260 * GR, (1.0, 0.80, 0.70))
    area("Key", (-2.4, 1.8, 3.6), 2.6, 330 * GK, (1.0, 0.95, 0.90))
    area("Fill", (2.6, -1.2, 3.2), 3.5, 60 * GF, (1.0, 0.78, 0.80), spec=0.3, shadow=False)
    # glow card: always behind the subject, a warm (or blue) bloom in the depth so the background is never empty
    bpy.ops.mesh.primitive_plane_add(size=1)
    card = bpy.context.active_object; card.name = "glowcard"; card.parent = RIG; card.location = Vector(glow_at) * scale; card.scale = (34 * scale, 34 * scale, 1)
    card.visible_shadow = False
    m, nt, nodes, links = new_mat("glowcard")
    out = N(nodes, "ShaderNodeOutputMaterial"); em = N(nodes, "ShaderNodeEmission"); tc = N(nodes, "ShaderNodeTexCoord")
    gr = N(nodes, "ShaderNodeTexGradient"); gr.gradient_type = "SPHERICAL"
    mp = N(nodes, "ShaderNodeMapping"); mp.inputs["Location"].default_value = (-1, -1, 0); mp.inputs["Scale"].default_value = (2, 2, 0)
    links.new(tc.outputs["Generated"], mp.inputs["Vector"]); links.new(mp.outputs[0], gr.inputs["Vector"])
    nz = N(nodes, "ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3.0; nz.inputs["Detail"].default_value = 3.0; links.new(tc.outputs["Generated"], nz.inputs["Vector"])
    f = math_node(nodes, links, "MULTIPLY", math_node(nodes, links, "POWER", gr.outputs["Fac"], 2.6), maprange(nodes, links, nz.outputs[0], 0.25, 0.75, 0.55, 1.2))
    ramp = N(nodes, "ShaderNodeValToRGB"); cr = ramp.color_ramp
    cr.elements[0].position = 0.0; cr.elements[0].color = glow_cols[0]; cr.elements[1].position = 0.80; cr.elements[1].color = glow_cols[2]
    e_ = cr.elements.new(0.28); e_.color = glow_cols[1]
    links.new(f, ramp.inputs[0]); links.new(ramp.outputs[0], em.inputs["Color"]); em.inputs["Strength"].default_value = 1.0
    links.new(em.outputs[0], out.inputs[0]); card.data.materials.append(m)

# ============================================================== SET: heart (hero heart, counter, squeeze/rest bar)
def build_heart_set():
    Hh = build_heart()
    macro_world(1.0, 1 if SN in ("s13", "s15", "s17") else 0)
    build_motes(11, 260, 3.0, 11.0, 0.035)
    macro_rig(1.0, glow_cols=BLUE if SN in ("s13", "s15", "s17") else WARM)
    objs = dict(heart=Hh)
    def near_point(cpos, caim, depth, dy, lens):
        """a point `depth` in front of a camera, dy frame-heights below centre; returns (point, frame height there)"""
        fw_ = (caim - cpos).normalized(); rt = fw_.cross(Vector((0, 0, 1))).normalized(); upv = rt.cross(fw_)
        fh = 2 * depth * 18.0 / lens
        return cpos + fw_ * depth - upv * (dy * fh), fh
    # ---- odometer: six digit drums that roll to 100,000. Small and close to the lens, so the heart stays big behind it.
    if SN in ("s02", "s17"):
        cpt_, fh = near_point(V(S02_END[0]), V(S02_END[1]), 2.9, 0.150, 50)
        Rd, pitch = 0.90, 0.47
        kk = 0.88 * fh * 0.5625 / (6 * pitch + 0.14)
        root = link(bpy.data.objects.new("counter", None)); root.location = cpt_; root.scale = (kk, kk, kk)
        objs["counter"] = (cpt_, kk)
        dmat, nt, nodes, links = new_mat("digit")      # digits only show while they face the front, so one row reads
        o_ = N(nodes, "ShaderNodeOutputMaterial"); em_ = N(nodes, "ShaderNodeEmission"); tr_ = N(nodes, "ShaderNodeBsdfTransparent"); mx_ = N(nodes, "ShaderNodeMixShader")
        em_.inputs["Color"].default_value = (1.0, 0.93, 0.80, 1); em_.inputs["Strength"].default_value = 3.4
        ge_ = N(nodes, "ShaderNodeNewGeometry"); dot_ = N(nodes, "ShaderNodeVectorMath"); dot_.operation = "DOT_PRODUCT"
        links.new(ge_.outputs["True Normal"], dot_.inputs[0]); dot_.inputs[1].default_value = (0, -1, 0)
        links.new(maprange(nodes, links, dot_.outputs["Value"], 0.86, 0.97, 0.0, 1.0, True), mx_.inputs[0])
        links.new(tr_.outputs[0], mx_.inputs[1]); links.new(em_.outputs[0], mx_.inputs[2]); links.new(mx_.outputs[0], o_.inputs[0])
        drum_m, nt, nodes, links = new_mat("drum")
        o_ = N(nodes, "ShaderNodeOutputMaterial"); p_ = N(nodes, "ShaderNodeBsdfPrincipled")
        p_.inputs["Base Color"].default_value = (0.03, 0.004, 0.006, 1); p_.inputs["Roughness"].default_value = 0.25; p_.inputs["Metallic"].default_value = 0.5
        links.new(p_.outputs[0], o_.inputs[0])
        drums = []
        for k in range(6):                              # k = 0 is the left-most (hundred-thousands) wheel
            x = (k - 2.5) * pitch + (0.07 if k >= 3 else -0.07)
            dr = link(bpy.data.objects.new("drum%d" % k, None)); dr.parent = root; dr.location = (x, Rd, 0)
            bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=Rd - 0.03, depth=pitch - 0.04)
            cy = bpy.context.active_object; cy.rotation_euler = (0, rad(90), 0); cy.parent = dr; cy.data.materials.append(drum_m)
            for p in cy.data.polygons: p.use_smooth = True
            for dgt in range(10):
                ph = dgt * rad(36)
                tx = text_obj(str(dgt), 0.62, dmat, 0.0); tx.parent = dr
                tx.location = (0, -Rd * math.cos(ph), Rd * math.sin(ph)); tx.rotation_euler = (rad(90) - ph, 0, 0)
            drums.append(dr)
        plate_m, nt, nodes, links = new_mat("plate")
        o_ = N(nodes, "ShaderNodeOutputMaterial"); p_ = N(nodes, "ShaderNodeBsdfPrincipled")
        p_.inputs["Base Color"].default_value = (0.045, 0.006, 0.008, 1); p_.inputs["Roughness"].default_value = 0.55; p_.inputs["Metallic"].default_value = 0.3
        links.new(p_.outputs[0], o_.inputs[0])
        edge_m = emit_mat("edge", (1.0, 0.25, 0.08, 1) if SN == "s02" else (0.2, 0.5, 1.0, 1), 5.0)
        WIN = 0.31
        for sgn in (1, -1):                              # two bars leave a window on the front row of digits
            bpy.ops.mesh.primitive_cube_add(size=1)
            b = bpy.context.active_object; b.parent = root; b.scale = (3.30, 0.30, 0.10); b.location = (0, 0.05, sgn * (WIN + 0.10)); b.data.materials.append(plate_m)
            bpy.ops.mesh.primitive_cube_add(size=1)
            e = bpy.context.active_object; e.parent = root; e.scale = (3.30, 0.03, 0.022); e.location = (0, -0.115, sgn * (WIN + 0.10)); e.data.materials.append(edge_m)
        revs = [0, 2, 3, 5, 7, 10]
        for f in KEY_FRAMES:
            tl = (f - F0) / FPS
            for k, dr in enumerate(drums):
                if SN == "s02":
                    g = back_out((tl - 0.10 - 0.035 * (5 - k)) / (T_SHOT * 0.60), 0.35 if k else 1.4)
                    ang = (1.0 * g if k == 0 else revs[k] * 10.0 * g) * rad(36)
                else:                                    # s17: 099,99x clicks over to 100,000
                    g = back_out((tl - 0.08 - 0.02 * (5 - k)) / 0.42, 1.6)
                    ang = (g if k == 0 else g - 1.0) * rad(36)
                dr.rotation_euler = (ang, 0, 0); key(dr, "rotation_euler", f)
    # ---- squeeze / rest bar: the playhead runs with the beat
    if SN == "s15":
        cpt_, fh = near_point(V(S15_END[0]), V(S15_END[1]), 2.9, 0.155, 50)
        BW = 3.0; frac = 0.36
        kk = 0.86 * fh * 0.5625 / BW
        root = link(bpy.data.objects.new("bar", None)); root.location = cpt_; root.scale = (kk, kk, kk)
        root.rotation_euler = (0, 0, math.atan2(-(S15_END[0][0] - cpt_.x), -(S15_END[0][1] - cpt_.y)))
        for x0, x1, colr, st in ((0, frac, (1.0, 0.10, 0.04, 1), 3.0), (frac, 1.0, (0.10, 0.42, 1.0, 1), 2.4)):
            bpy.ops.mesh.primitive_cube_add(size=1)
            b = bpy.context.active_object; b.parent = root; b.scale = ((x1 - x0) * BW - 0.03, 0.06, 0.30); b.location = (-BW / 2 + (x0 + x1) / 2 * BW, 0, 0)
            b.data.materials.append(emit_mat("seg", colr, st))
        white = emit_mat("white", (1, 1, 1, 1), 5.0)
        t1 = text_obj("SQUEEZE", 0.215, white, 0.01); t1.parent = root; t1.location = (-BW / 2 + frac / 2 * BW, 0, 0.36)
        t2 = text_obj("REST", 0.38, white, 0.01); t2.parent = root; t2.location = (-BW / 2 + (frac + 1) / 2 * BW, 0, 0.43)
        bpy.ops.mesh.primitive_cube_add(size=1)
        ph_o = bpy.context.active_object; ph_o.parent = root; ph_o.scale = (0.05, 0.10, 0.52); ph_o.data.materials.append(white)
        for f in KEY_FRAMES:
            ph = beat(beat_clock(f))[4]; bc = (ph - 0.10) % 1.0
            ph_o.location = (-BW / 2 + bc * BW, -0.05, 0); key(ph_o, "location", f)
    def glow_fn(f, gl):
        return {"s10": 0.03, "s11": 0.03, "s13": 0.10 * gl}.get(SN, 0.16 * gl)
    def vglow_fn(f):
        return {"s10": 1.0, "s11": 1.0}.get(SN, 0.12)
    key_heart(Hh, glow_fn, vglow_fn)
    return objs

HC = Vector((0.05, 0.0, 0.18))
S02_END = ((0.15, -6.5, 0.0), (0.0, 0.0, -0.78))        # end camera position / aim of the counter shot
S15_END = ((-0.75, -6.2, -0.15), (0.0, 0.0, -0.72))
def orbit(c, az, el, d): return c + Vector((math.sin(rad(az)) * math.cos(rad(el)), -math.cos(rad(az)) * math.cos(rad(el)), math.sin(rad(el)))) * d
def cam_heart(t, T, S):
    u = t / T
    if SN == "s02":      # whip push onto the counter, heart beating above it
        w = whip(u, 0.075, 0.12)
        return dict(pos=vlerp(V((2.6, -14.0, 2.2)), V(S02_END[0]), w), aim=vlerp(V((0, 0, 0.3)), V(S02_END[1]), w), lens=50, fstop=8.0,
                    focus=S["counter"][0], amp=0.008)
    if SN == "s05":      # quick orbit that lands on the front of the heart
        w = whip(u, 0.085, 0.16)
        return dict(pos=orbit(HC, lerp(-64, 12, w), lerp(26, 5, w), lerp(7.0, 4.25, w)), aim=HC + V((0, 0, 0.14)), lens=50, fstop=1.8, focus=HC + V((0, -0.55, 0)), amp=0.010)
    if SN == "s10":      # low angle crash-in, arteries lit
        w = whip(u, 0.09, 0.16)
        return dict(pos=orbit(HC, lerp(74, 26, w), lerp(-36, -12, w), lerp(8.0, 4.0, w)), aim=HC + V((0.05, 0, 0.0)), lens=40, fstop=1.8, focus=HC + V((0.2, -0.5, -0.1)), amp=0.010,
                    roll=lerp(-14, -3, w))
    if SN == "s11":      # whip to where the artery leaves the root, then ride down it with the flow
        lad = S["heart"]["lad"]; n = len(lad)
        def along(s):
            x = clamp(s) * (n - 1); i = min(int(x), n - 2); f = x - i
            return lad[i][0].lerp(lad[i + 1][0], f), lad[i][1].lerp(lad[i + 1][1], f).normalized()
        a = whip(u / 0.36, 0.15, 0.06)
        s = 0.04 + 0.58 * clamp((u - 0.36) / 0.64) ** 1.6
        p, nn = along(s); pa, _ = along(s + 0.06)
        dv = (nn * 0.5 + V((0.12, -1.0, 0.10))).normalized()
        close = p + dv * lerp(1.75, 1.35, clamp((u - 0.36) / 0.64)) + V((0.0, 0, 0.12))
        return dict(pos=vlerp(HC + V((2.6, -6.4, 2.8)), close, a), aim=vlerp(HC + V((0, 0, 0.5)), pa, a), lens=40, fstop=2.0, focus=p, amp=0.007, roll=lerp(12, 0, a))
    if SN == "s13":      # from under the apex, pulling back: it lets go and rests
        w = whip(u, 0.10, 0.20)
        return dict(pos=vlerp(HC + V((0.55, -1.7, -1.55)), HC + V((1.0, -3.2, -2.35)), w), aim=vlerp(HC + V((0.2, 0, -0.35)), HC + V((0.05, 0, 0.05)), w), lens=35, fstop=2.0,
                    focus=HC + V((0.25, -0.4, -0.5)), amp=0.006, roll=lerp(14, 5, w))
    if SN == "s15":      # push onto heart + bar
        w = whip(u, 0.08, 0.12)
        return dict(pos=vlerp(V((-3.6, -12.5, 2.4)), V(S15_END[0]), w), aim=vlerp(V((0, 0, 0.3)), V(S15_END[1]), w), lens=50, fstop=8.0,
                    focus=V((-0.3, -3.3, -0.6)), amp=0.008)
    if SN == "s17":      # low, close, tracking along the numerals
        w = whip(u, 0.09, 0.16); c0, kk = S["counter"]
        return dict(pos=c0 + vlerp(V((-4.4, -2.3, -0.75)), V((-2.6, -3.5, -0.50)), w) * kk, aim=c0 + vlerp(V((-1.2, 0.1, 0.0)), V((-0.15, 0.1, 0.10)), w) * kk, lens=35, fstop=64.0,
                    focus=c0 + V((-0.6, 0, 0)) * kk, amp=0.004, roll=lerp(-10, -4, w))

# ============================================================== SET: fibre (heart muscle vs leg muscle)
FIB_LEN, BARE = 10.0, 3.4
SK = Vector((0.0, 0.0, 2.45))                    # the leg-muscle fibre sits above the heart-muscle fibre
def mito_proto():
    """bean-shaped mitochondrion, top sliced open to show the inner folds (cristae)."""
    R, HL, segs, rings = 0.095, 0.115, 28, 10
    verts, faces = [], []
    prof = []                                      # (y, radius) capsule profile
    for i in range(rings + 1):
        a = math.pi / 2 * i / rings; prof.append((-HL - R * math.cos(a), R * math.sin(a)))
    for i in range(1, 6): prof.append((-HL + 2 * HL * i / 6.0, R))
    for i in range(rings + 1):
        a = math.pi / 2 * (1 - i / rings); prof.append((HL + R * math.cos(a), R * math.sin(a)))
    ZC = 0.030
    for (y, r) in prof:
        for j in range(segs):
            a = 2 * math.pi * j / segs
            x, z = r * math.cos(a), r * math.sin(a)
            z = min(z, ZC)                         # slice the top off
            verts.append(Vector((x, y, z + 0.16 * y * y / (HL + R))))   # gentle bean bend
    n = len(prof)
    for i in range(n - 1):
        for j in range(segs):
            k = (j + 1) % segs
            faces.append((i * segs + j, (i + 1) * segs + j, (i + 1) * segs + k, i * segs + k))
    nshell = len(faces)
    def box(c, sx, sy, sz):
        b = len(verts)
        for dx in (-1, 1):
            for dy in (-1, 1):
                for dz in (-1, 1): verts.append(Vector((c[0] + dx * sx, c[1] + dy * sy, c[2] + dz * sz + 0.16 * c[1] * c[1] / (HL + R))))
        for q in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)): faces.append(tuple(b + i for i in q))
    for i in range(8):                              # cristae: shelves reaching in from alternate sides
        y = -HL - 0.03 + (2 * HL + 0.06) * i / 7.0; side = 1 if i % 2 else -1
        wr = R * (0.86 if abs(y) < HL else 0.62)
        box((side * wr * 0.28, y, ZC + 0.004), wr * 0.66, 0.0085, 0.014)
    ob = mesh_obj("mito", verts, faces); ob.data.polygons.foreach_set("use_smooth", [i < nshell for i in range(len(faces))])
    zc = ob.data.attributes.new("cut", "FLOAT", "POINT")
    zc.data.foreach_set("value", [1.0 if (v.co.z - 0.16 * v.co.y ** 2 / (HL + R)) > ZC - 0.002 else 0.0 for v in ob.data.vertices])
    ob.data.materials.append(None); ob.data.materials.append(None)
    for i, p in enumerate(ob.data.polygons): p.material_index = 0 if i < nshell else 1
    ob.hide_render = True; ob.hide_viewport = True
    return ob

def mito_mats(tag, shell_col, inner_col, glow_col, glow):
    m, nt, nodes, links = new_mat("mito_shell_" + tag)
    out = N(nodes, "ShaderNodeOutputMaterial"); p = N(nodes, "ShaderNodeBsdfPrincipled")
    cut = N(nodes, "ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name="cut")
    var = N(nodes, "ShaderNodeAttribute", attribute_type="INSTANCER", attribute_name="var")
    gv = N(nodes, "ShaderNodeValue"); gv.name = "glowv"; gv.outputs[0].default_value = glow
    base = mixcol(nodes, links, cut.outputs["Fac"], shell_col, inner_col)
    links.new(base, p.inputs["Base Color"])
    p.inputs["Subsurface Weight"].default_value = 0.6; p.inputs["Subsurface Radius"].default_value = (1.0, 0.4, 0.1); p.inputs["Subsurface Scale"].default_value = 0.03
    p.inputs["Roughness"].default_value = 0.25; p.inputs["Coat Weight"].default_value = 0.7; p.inputs["Coat Roughness"].default_value = 0.08
    p.inputs["Emission Color"].default_value = glow_col
    pulse = maprange(nodes, links, var.outputs["Fac"], 0.0, 1.0, 0.55, 1.25)
    links.new(math_node(nodes, links, "MULTIPLY", math_node(nodes, links, "MULTIPLY", gv.outputs[0], pulse), 0.22), p.inputs["Emission Strength"])
    links.new(p.outputs[0], out.inputs[0])
    m2, nt2, nodes2, links2 = new_mat("mito_crista_" + tag)
    out2 = N(nodes2, "ShaderNodeOutputMaterial"); p2 = N(nodes2, "ShaderNodeBsdfPrincipled")
    gv2 = N(nodes2, "ShaderNodeValue"); gv2.name = "glowv"; gv2.outputs[0].default_value = glow
    p2.inputs["Base Color"].default_value = shell_col; p2.inputs["Roughness"].default_value = 0.3
    p2.inputs["Emission Color"].default_value = (1.0, 0.60, 0.14, 1)
    links2.new(math_node(nodes2, links2, "MULTIPLY", gv2.outputs[0], 1.25), p2.inputs["Emission Strength"])
    links2.new(p2.outputs[0], out2.inputs[0])
    return m, m2

def mat_fibril(tag, c_dark, c_light, c_z):
    """myofibril with sarcomere stripes along Y: dark A band, light I band, thin dark Z line."""
    m, nt, nodes, links = new_mat("fibril_" + tag)
    out = N(nodes, "ShaderNodeOutputMaterial"); p = N(nodes, "ShaderNodeBsdfPrincipled")
    tc = N(nodes, "ShaderNodeTexCoord"); sp = N(nodes, "ShaderNodeSeparateXYZ"); links.new(tc.outputs["Object"], sp.inputs[0])
    ph = math_node(nodes, links, "FRACT", math_node(nodes, links, "MULTIPLY", sp.outputs["Y"], 1.0 / 0.46))
    a_band = maprange(nodes, links, math_node(nodes, links, "ABSOLUTE", math_node(nodes, links, "SUBTRACT", ph, 0.5)), 0.22, 0.30, 1.0, 0.0, True)
    z_line = maprange(nodes, links, math_node(nodes, links, "ABSOLUTE", math_node(nodes, links, "SUBTRACT", ph, 0.5)), 0.455, 0.485, 0.0, 1.0, True)
    col = mixcol(nodes, links, a_band, c_light, c_dark); col = mixcol(nodes, links, z_line, col, c_z)
    nz = N(nodes, "ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 6.0; nz.inputs["Detail"].default_value = 3.0
    links.new(tc.outputs["Object"], nz.inputs["Vector"])
    col = mixcol(nodes, links, 1.0, col, maprange(nodes, links, nz.outputs[0], 0.3, 0.7, 0.8, 1.15), "MULTIPLY")
    links.new(col, p.inputs["Base Color"])
    p.inputs["Subsurface Weight"].default_value = 0.6; p.inputs["Subsurface Radius"].default_value = (1.0, 0.3, 0.15); p.inputs["Subsurface Scale"].default_value = 0.04
    p.inputs["Roughness"].default_value = 0.30; p.inputs["Coat Weight"].default_value = 0.6; p.inputs["Coat Roughness"].default_value = 0.1
    bump = N(nodes, "ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.4; bump.inputs["Distance"].default_value = 0.02
    links.new(math_node(nodes, links, "ADD", a_band, math_node(nodes, links, "MULTIPLY", z_line, -1.0)), bump.inputs["Height"]); links.new(bump.outputs[0], p.inputs["Normal"])
    links.new(p.outputs[0], out.inputs[0])
    return m

def inst_group(proto):
    g = bpy.data.node_groups.new("MitoInst", "GeometryNodeTree")
    g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nd, lk = g.nodes, g.links
    gi, go = nd.new("NodeGroupInput"), nd.new("NodeGroupOutput")
    def attr(name, typ="FLOAT"):
        n = nd.new("GeometryNodeInputNamedAttribute"); n.data_type = typ; n.inputs["Name"].default_value = name
        return n.outputs["Attribute"]
    aa = nd.new("FunctionNodeAxisAngleToRotation"); lk.new(attr("axis", "FLOAT_VECTOR"), aa.inputs["Axis"]); lk.new(attr("ang"), aa.inputs["Angle"])
    oi = nd.new("GeometryNodeObjectInfo"); oi.inputs["As Instance"].default_value = True; oi.inputs["Object"].default_value = proto
    iop = nd.new("GeometryNodeInstanceOnPoints")
    lk.new(gi.outputs[0], iop.inputs["Points"]); lk.new(oi.outputs["Geometry"], iop.inputs["Instance"]); lk.new(aa.outputs[0], iop.inputs["Rotation"])
    sc = nd.new("ShaderNodeCombineXYZ"); s = attr("scl")
    for k in "XYZ": lk.new(s, sc.inputs[k])
    lk.new(sc.outputs[0], iop.inputs["Scale"]); lk.new(iop.outputs[0], go.inputs[0])
    return g

def build_fibre(tag, origin, cardiac, proto, seed):
    rnd = random.Random(seed)
    sp, fr = (0.44, 0.150) if cardiac else (0.44, 0.196)
    sites = []
    for i in range(-3, 4):
        for j in range(-3, 4):
            x = sp * (i + 0.5 * j); z = sp * j * math.sqrt(3) / 2
            if math.hypot(x, z) < 0.90: sites.append((x, z))
    verts, faces = [], []
    segs = 20
    for (x, z) in sites:                           # myofibrils: capped cylinders along +Y
        b = len(verts); y0 = rnd.uniform(-0.03, 0.03)
        for y in (y0, FIB_LEN):
            for k in range(segs):
                a = 2 * math.pi * k / segs; verts.append((x + fr * math.cos(a), y, z + fr * math.sin(a)))
        for k in range(segs):
            faces.append((b + k, b + (k + 1) % segs, b + segs + (k + 1) % segs, b + segs + k))
        faces.append(tuple(b + k for k in range(segs))[::-1])
    fib = mesh_obj("fibrils_" + tag, verts, faces, False)
    for p in fib.data.polygons: p.use_smooth = len(p.vertices) == 4
    if cardiac: fib.data.materials.append(mat_fibril(tag, (0.52, 0.035, 0.05, 1), (0.92, 0.30, 0.30, 1), (0.25, 0.01, 0.03, 1)))
    else: fib.data.materials.append(mat_fibril(tag, (0.52, 0.30, 0.30, 1), (0.84, 0.62, 0.58, 1), (0.36, 0.20, 0.22, 1)))
    # sheath (sarcolemma) over the back part, ragged front edge
    nth = 72; sv, sf = [], []
    ys = [BARE + i * 0.3 for i in range(int((FIB_LEN - BARE) / 0.3) + 1)]
    for i, y in enumerate(ys):
        for k in range(nth):
            a = 2 * math.pi * k / nth
            yy = y + (0.35 * math.sin(a * 3 + seed) + 0.18 * math.sin(a * 7 + 1.3 * seed) if i == 0 else 0.0)
            r = 1.07 + 0.02 * math.sin(a * 5 + y * 2.0)
            sv.append((r * math.cos(a), yy, r * math.sin(a)))
    for i in range(len(ys) - 1):
        for k in range(nth): sf.append((i * nth + k, i * nth + (k + 1) % nth, (i + 1) * nth + (k + 1) % nth, (i + 1) * nth + k))
    sh = mesh_obj("sheath_" + tag, sv, sf)
    so = sh.modifiers.new("sol", "SOLIDIFY"); so.thickness = 0.05
    ms, nt, nodes, links = new_mat("sheath_" + tag)
    o_ = N(nodes, "ShaderNodeOutputMaterial"); p_ = N(nodes, "ShaderNodeBsdfPrincipled")
    p_.inputs["Base Color"].default_value = (0.62, 0.07, 0.10, 1) if cardiac else (0.66, 0.50, 0.48, 1)
    p_.inputs["Subsurface Weight"].default_value = 0.7; p_.inputs["Subsurface Radius"].default_value = (1.0, 0.3, 0.2); p_.inputs["Subsurface Scale"].default_value = 0.08
    p_.inputs["Roughness"].default_value = 0.24; p_.inputs["Coat Weight"].default_value = 0.8
    tc = N(nodes, "ShaderNodeTexCoord"); nz = N(nodes, "ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 4.0; nz.inputs["Detail"].default_value = 4.0
    links.new(tc.outputs["Object"], nz.inputs["Vector"])
    bp = N(nodes, "ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.3; links.new(nz.outputs[0], bp.inputs["Height"]); links.new(bp.outputs[0], p_.inputs["Normal"])
    links.new(p_.outputs[0], o_.inputs[0]); sh.data.materials.append(ms)
    # mitochondria: rows in the gaps between myofibrils + a ring under the membrane
    gaps = set()
    for (x, z) in sites:
        for sgn in (1, -1):
            gx, gz = x + sp / 2, z + sgn * sp / (2 * math.sqrt(3))
            if math.hypot(gx, gz) < 0.92: gaps.add((round(gx, 4), round(gz, 4)))
    ring = [(0.99 * math.cos(a), 0.99 * math.sin(a)) for a in [2 * math.pi * (k + 0.5) / 22 for k in range(22)]]
    pts = []
    for (gx, gz), outer in [(g, False) for g in sorted(gaps)] + [(g, True) for g in ring]:
        y = 0.16 + rnd.uniform(0.0, 0.3)
        while y < FIB_LEN - 0.3:
            keep = True if cardiac else (rnd.random() < (0.16 if not outer else 0.10))
            if keep and (y < BARE + 0.4 or not outer or True):
                ang = math.atan2(gx, gz) + rnd.uniform(-0.5, 0.5) if (outer or math.hypot(gx, gz) > 0.6) else rnd.uniform(0, 6.283)
                ax = Vector((rnd.uniform(-0.10, 0.10), 1.0, rnd.uniform(-0.10, 0.10))).normalized()
                scl = (rnd.uniform(0.92, 1.06) if cardiac else rnd.uniform(0.55, 0.72)) * (0.86 if outer else 1.0)
                rr = 1.0 if not outer else (0.955 if cardiac else 1.0)
                pts.append((gx * rr, y, gz * rr, ax, ang, scl, rnd.random()))
            y += rnd.uniform(0.445, 0.50) if cardiac else rnd.uniform(0.5, 0.9)
    me = bpy.data.meshes.new("mitopts_" + tag); me.from_pydata([(p[0], p[1], p[2]) for p in pts], [], [])
    for nm, idx in (("ang", 4), ("scl", 5), ("var", 6)):
        a = me.attributes.new(nm, "FLOAT", "POINT"); a.data.foreach_set("value", [p[idx] for p in pts])
    a = me.attributes.new("axis", "FLOAT_VECTOR", "POINT"); a.data.foreach_set("vector", [c for p in pts for c in p[3]])
    mp = link(bpy.data.objects.new("mitopts_" + tag, me))
    # each fibre needs its own prototype copy (different materials)
    pr = proto.copy(); pr.data = proto.data.copy(); link(pr); pr.hide_render = True
    if cardiac: m1, m2 = mito_mats(tag, (0.95, 0.30, 0.04, 1), (0.50, 0.06, 0.02, 1), (1.0, 0.36, 0.05, 1), 1.0)
    else: m1, m2 = mito_mats(tag, (0.62, 0.42, 0.30, 1), (0.36, 0.22, 0.18, 1), (1.0, 0.5, 0.2, 1), 1.0)
    pr.data.materials[0] = m1; pr.data.materials[1] = m2
    md = mp.modifiers.new("inst", "NODES"); md.node_group = inst_group(pr)
    root = link(bpy.data.objects.new("fibre_" + tag, None)); root.location = origin
    for o in (fib, sh, mp): o.parent = root
    print("FIBRE", tag, "fibrils", len(sites), "mitochondria", len(pts), flush=True)
    return dict(root=root, parts=(fib, sh, mp), mats=(m1, m2))

def build_fibre_set():
    macro_world(0.9)
    macro_rig(1.0, 0.8)
    proto = mito_proto(); link(proto) if proto.name not in scene.collection.objects else None
    S = {}
    want_card = SN != "s04"; want_skel = SN in ("s04", "s09")
    if want_card: S["card"] = build_fibre("card", Vector((0, 0, 0)), True, proto, 5)
    if want_skel: S["skel"] = build_fibre("skel", SK.copy(), False, proto, 9)
    build_motes(23, 200, 2.5, 9.0, 0.03, centre=(0, 1.5, 1.2))
    white = emit_mat("white", (1, 1, 1, 1), 5.0)
    if SN == "s09":
        t1 = text_obj("LEG MUSCLE", 0.36, white, 0.012); t1.location = (0, -0.25, SK.z + 1.22)
        t2 = text_obj("HEART MUSCLE", 0.36, white, 0.012); t2.location = (0, -0.25, 1.20)
    for f in KEY_FRAMES:
        tl = (f - F0) / FPS; t = (f - 1) / FPS
        if want_card:
            g = 1.0 + 0.35 * math.sin(2 * math.pi * 1.6 * t)
            if SN == "s07": g = 1.15 + 0.55 * math.sin(2 * math.pi * 1.9 * t) ** 2
            for m in S["card"]["mats"]:
                v = m.node_tree.nodes["glowv"].outputs[0]; v.default_value = g; v.keyframe_insert("default_value", frame=f)
        if want_skel:
            g = lerp(0.75, 0.05, ease(tl, 0.5, 1.9)) if SN == "s04" else 0.10
            g *= 1.0 + (0.5 * math.sin(41 * tl) * math.sin(13 * tl) if SN == "s04" else 0.0)      # flicker as it runs down
            for m in S["skel"]["mats"]:
                v = m.node_tree.nodes["glowv"].outputs[0]; v.default_value = max(0.0, g); v.keyframe_insert("default_value", frame=f)
            if SN == "s04":                                # a tired tremor that grows
                amp = 0.012 * ease(tl, 0.3, 1.6)
                S["skel"]["root"].location = SK + Vector((math.sin(tl * 47) * amp, 0, math.sin(tl * 61 + 1) * amp)); key(S["skel"]["root"], "location", f)
    return S

def cam_fibre(t, T, S):
    u = t / T
    if SN == "s04":      # fast truck along the pale leg fibre, landing on its bare end
        w = whip(u, 0.085, 0.16)
        return dict(pos=vlerp(SK + V((6.0, -1.0, 2.6)), SK + V((2.7, -2.3, 1.1)), w), aim=vlerp(SK + V((0, 5.0, 0)), SK + V((0.0, 1.1, -0.05)), w), lens=35, fstop=2.0,
                    focus=SK + V((0.75, 0.9, 0.5)), amp=0.010, roll=lerp(-9, 0, w))
    if SN == "s06":      # crash dive at the heart fibre's side
        w = whip(u, 0.10, 0.14)
        return dict(pos=vlerp(V((6.5, -5.5, 4.2)), V((2.25, -1.25, 1.25)), w), aim=vlerp(V((0, 2.5, 0)), V((0.2, 1.5, 0.15)), w), lens=35, fstop=2.0,
                    focus=V((0.75, 1.2, 0.6)), amp=0.012, roll=lerp(12, 0, w))
    if SN == "s07":      # macro glide between the mitochondria
        w = whip(u, 0.09, 0.22)
        p = vlerp(V((1.25, -0.55, 1.30)), V((1.12, 1.15, 1.02)), w)
        a = vlerp(V((0.60, 0.9, 0.62)), V((0.60, 2.05, 0.66)), w)
        return dict(pos=p, aim=a, lens=50, fstop=2.8, focus=a + V((0.08, -0.1, 0.10)), amp=0.004)
    if SN == "s08":      # push onto the cut end: about a third of it is mitochondria
        w = whip(u, 0.085, 0.15)
        return dict(pos=vlerp(V((3.4, -9.5, 3.6)), V((0.70, -4.75, 1.20)), w), aim=vlerp(V((0, 1, 0)), V((0, 0, -0.12)), w), lens=50, fstop=2.8, focus=V((0, 0, 0)), amp=0.008,
                    roll=lerp(8, 0, w))
    if SN == "s09":      # pull out from the pale end to the two fibres, one above the other
        w = whip(u, 0.085, 0.14)
        return dict(pos=vlerp(SK + V((0.4, -4.4, 0.3)), V((0.50, -9.3, 1.25)), w), aim=vlerp(SK.copy(), V((0, 0, 0.66)), w), lens=50, fstop=4.0, focus=V((0, 0, 1.3)), amp=0.008)

# ============================================================== SET: vessel (inside a coronary artery; adapted from the skill's inside-body example)
R_VESSEL, R_RBC, R_WBC = 1.0, 0.17, 0.27
Y0, Y1 = -3.0, 29.0
LWRAP = Y1 - Y0
VMAX, BLUNT, SURGE, HBV = 1.7, 0.93, 0.055, BPM / 60.0
CAM_X, CAM_Z, CLEAR = 0.10, -0.16, 0.50
def v_cam_y(t, T):
    u = t / T
    return 0.4 + 7.4 * whip(u, 0.085, 0.20, 1.0)
def v_hero(t, T):
    yc = v_cam_y(T, T) + 1.02 + 0.06 * math.sin(2 * math.pi * HBV * t)
    drift = 0.55 * (T - t)                                            # it is still being carried along
    return Vector((CAM_X + 0.05, yc - drift * 0.35, CAM_Z + 0.16 + 0.03 * math.sin(t * 2.2)))

def build_vessel_set():
    rnd = random.Random(20261208)
    def smooth2(a, b, x):
        x = min(1.0, max(0.0, (x - a) / (b - a))); return x * x * (3 - 2 * x)
    def rbc_mesh(name, rings=28, segs=56):
        c0, c1, c2 = 0.81 / 3.91, 7.83 / 3.91, -4.39 / 3.91            # Evans & Fung biconcave profile
        bm = bmesh.new(); top = bm.verts.new((0, 0, 0.5 * c0)); bot = bm.verts.new((0, 0, -0.5 * c0)); lt_, lb_ = [], []
        for i in range(1, rings + 1):
            rho = math.sin(0.5 * math.pi * i / rings); z = 0.5 * math.sqrt(max(0.0, 1 - rho * rho)) * (c0 + c1 * rho ** 2 + c2 * rho ** 4)
            lt, lb = [], []
            for j in range(segs):
                a = 2 * math.pi * j / segs; x, y = rho * math.cos(a), rho * math.sin(a)
                lt.append(bm.verts.new((x, y, z))); lb.append(lt[-1] if i == rings else bm.verts.new((x, y, -z)))
            lt_.append(lt); lb_.append(lb)
        for j in range(segs):
            k = (j + 1) % segs
            bm.faces.new((top, lt_[0][j], lt_[0][k])); bm.faces.new((bot, lb_[0][k], lb_[0][j]))
            for i in range(rings - 1):
                bm.faces.new((lt_[i][j], lt_[i + 1][j], lt_[i + 1][k], lt_[i][k])); bm.faces.new((lb_[i][k], lb_[i + 1][k], lb_[i + 1][j], lb_[i][j]))
        bm.normal_update(); me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        for p in me.polygons: p.use_smooth = True
        a = me.attributes.new("rho", "FLOAT", "POINT"); a.data.foreach_set("value", [math.hypot(v.co.x, v.co.y) for v in me.vertices])
        return me
    def wall_mesh(name, nth=128, dy=0.11):
        ya, yb = Y0 - 3.0, Y1 + 1.0; ny = int((yb - ya) / dy); bm = bmesh.new(); rows = []
        for i in range(ny + 1):
            y = ya + (yb - ya) * i / ny; row = []
            for j in range(nth):
                th = 2 * math.pi * j / nth; c, s = math.cos(th), math.sin(th); p = Vector((c * 1.6, y * 0.33, s * 1.6))
                folds = noise.fractal(p, 1.0, 2.0, 3); ridg = math.sin(th * 5 + 1.2 * noise.noise(p * 0.7) * 3.0 + y * 0.25)
                rings = noise.noise(Vector((c * 0.5, y * 1.1, s * 0.5)))
                r = R_VESSEL * (1.06 + 0.09 * folds + 0.04 * ridg + 0.05 * rings); row.append(bm.verts.new((r * c, y, r * s)))
            rows.append(row)
        for i in range(ny):
            for j in range(nth):
                k = (j + 1) % nth; bm.faces.new((rows[i][j], rows[i + 1][j], rows[i + 1][k], rows[i][k]))
        bm.normal_update(); me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        f = me.polygons[0]
        if f.normal.dot(Vector((f.center.x, 0, f.center.z))) > 0: me.flip_normals()
        for p in me.polygons: p.use_smooth = True
        return me
    def mat_rbc(name, hero=False):
        m, nt, nodes, links = new_mat(name)
        out = N(nodes, "ShaderNodeOutputMaterial"); p = N(nodes, "ShaderNodeBsdfPrincipled"); p.subsurface_method = "RANDOM_WALK"
        ramp = N(nodes, "ShaderNodeValToRGB"); cr = ramp.color_ramp
        cr.elements[0].position = 0.0; cr.elements[0].color = (0.30, 0.004, 0.012, 1); cr.elements[1].position = 1.0; cr.elements[1].color = (0.95, 0.075, 0.03, 1)
        e = cr.elements.new(0.5); e.color = (0.68, 0.018, 0.02, 1)
        if hero:
            val = N(nodes, "ShaderNodeValue"); val.outputs[0].default_value = 0.86; links.new(val.outputs[0], ramp.inputs["Fac"])
        else:
            at = N(nodes, "ShaderNodeAttribute", attribute_type="INSTANCER", attribute_name="var"); links.new(at.outputs["Fac"], ramp.inputs["Fac"])
        tc = N(nodes, "ShaderNodeTexCoord"); nz = N(nodes, "ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 2.2; nz.inputs["Detail"].default_value = 1.0
        links.new(tc.outputs["Object"], nz.inputs["Vector"])
        rho = N(nodes, "ShaderNodeAttribute", attribute_name="rho")
        dm = maprange(nodes, links, rho.outputs["Fac"], 0.05, 0.62, 0.5, 1.0, True)
        mul = math_node(nodes, links, "MULTIPLY", maprange(nodes, links, nz.outputs["Fac"], 0.0, 1.0, 0.78, 1.1), dm)
        links.new(mixcol(nodes, links, 1.0, ramp.outputs["Color"], mul, "MULTIPLY"), p.inputs["Base Color"])
        p.inputs["Subsurface Weight"].default_value = 1.0; p.inputs["Subsurface Radius"].default_value = (1.0, 0.16, 0.08); p.inputs["Subsurface Scale"].default_value = 0.022
        p.inputs["Subsurface Anisotropy"].default_value = 0.6; p.inputs["Roughness"].default_value = 0.32; p.inputs["Specular IOR Level"].default_value = 0.6
        p.inputs["Coat Weight"].default_value = 0.6; p.inputs["Coat Roughness"].default_value = 0.12
        links.new(p.outputs["BSDF"], out.inputs["Surface"]); return m
    def mat_wall(name):
        m, nt, nodes, links = new_mat(name)
        out = N(nodes, "ShaderNodeOutputMaterial"); p = N(nodes, "ShaderNodeBsdfPrincipled"); p.subsurface_method = "BURLEY"
        tc = N(nodes, "ShaderNodeTexCoord"); mp = N(nodes, "ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1.0, 0.35, 1.0)
        links.new(tc.outputs["Object"], mp.inputs["Vector"])
        nz = N(nodes, "ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 1.6; nz.inputs["Detail"].default_value = 5.0; nz.inputs["Roughness"].default_value = 0.55
        links.new(mp.outputs["Vector"], nz.inputs["Vector"])
        ramp = N(nodes, "ShaderNodeValToRGB"); cr = ramp.color_ramp
        cr.elements[0].position = 0.34; cr.elements[0].color = (0.2, 0.006, 0.04, 1); cr.elements[1].position = 0.88; cr.elements[1].color = (0.95, 0.26, 0.30, 1)
        e = cr.elements.new(0.58); e.color = (0.62, 0.04, 0.11, 1)
        links.new(nz.outputs["Fac"], ramp.inputs["Fac"]); links.new(ramp.outputs["Color"], p.inputs["Base Color"])
        p.inputs["Subsurface Weight"].default_value = 0.8; p.inputs["Subsurface Radius"].default_value = (1.0, 0.25, 0.15); p.inputs["Subsurface Scale"].default_value = 0.25
        p.inputs["Roughness"].default_value = 0.22; p.inputs["Coat Weight"].default_value = 0.8; p.inputs["Coat Roughness"].default_value = 0.08
        vo = N(nodes, "ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 7.0; links.new(mp.outputs["Vector"], vo.inputs["Vector"])
        nz2 = N(nodes, "ShaderNodeTexNoise"); nz2.inputs["Scale"].default_value = 5.0; nz2.inputs["Detail"].default_value = 4.0; links.new(mp.outputs["Vector"], nz2.inputs["Vector"])
        bump = N(nodes, "ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.35; bump.inputs["Distance"].default_value = 0.05
        links.new(math_node(nodes, links, "ADD", vo.outputs["Distance"], nz2.outputs["Fac"]), bump.inputs["Height"]); links.new(bump.outputs["Normal"], p.inputs["Normal"])
        tr = N(nodes, "ShaderNodeBsdfTranslucent"); links.new(ramp.outputs["Color"], tr.inputs["Color"]); links.new(bump.outputs["Normal"], tr.inputs["Normal"])
        mixs = N(nodes, "ShaderNodeMixShader"); mixs.inputs["Fac"].default_value = 0.14; links.new(p.outputs["BSDF"], mixs.inputs[1]); links.new(tr.outputs["BSDF"], mixs.inputs[2])
        em = N(nodes, "ShaderNodeEmission"); links.new(ramp.outputs["Color"], em.inputs["Color"]); em.inputs["Strength"].default_value = 0.03
        adds = N(nodes, "ShaderNodeAddShader"); links.new(mixs.outputs[0], adds.inputs[0]); links.new(em.outputs[0], adds.inputs[1])
        links.new(adds.outputs[0], out.inputs["Surface"]); return m
    def flow_group(cell_ob):
        g = bpy.data.node_groups.new("Flow", "GeometryNodeTree")
        g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry"); g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        nd, lk = g.nodes, g.links; gi, go = nd.new("NodeGroupInput"), nd.new("NodeGroupOutput")
        def m(op, a, b=None): return math_node(nd, lk, op, a, b)
        def attr(name, typ="FLOAT"):
            n = nd.new("GeometryNodeInputNamedAttribute"); n.data_type = typ; n.inputs["Name"].default_value = name; return n.outputs["Attribute"]
        tm = nd.new("GeometryNodeInputSceneTime"); t = m("DIVIDE", m("SUBTRACT", tm.outputs["Frame"], float(F0)), float(FPS))
        te = m("ADD", t, m("MULTIPLY", m("SINE", m("MULTIPLY", t, 2 * math.pi * HBV)), SURGE))
        pos = nd.new("GeometryNodeInputPosition"); sep = nd.new("ShaderNodeSeparateXYZ"); lk.new(pos.outputs[0], sep.inputs[0])
        y = m("ADD", sep.outputs["Y"], m("MULTIPLY", attr("v"), te)); y = m("ADD", m("FLOORED_MODULO", m("SUBTRACT", y, Y0), LWRAP), Y0)
        comb = nd.new("ShaderNodeCombineXYZ"); lk.new(sep.outputs["X"], comb.inputs["X"]); lk.new(y, comb.inputs["Y"]); lk.new(sep.outputs["Z"], comb.inputs["Z"])
        sp = nd.new("GeometryNodeSetPosition"); lk.new(gi.outputs["Geometry"], sp.inputs["Geometry"]); lk.new(comb.outputs[0], sp.inputs["Position"])
        aa = nd.new("FunctionNodeAxisAngleToRotation"); lk.new(attr("axis", "FLOAT_VECTOR"), aa.inputs["Axis"]); lk.new(m("ADD", attr("phase"), m("MULTIPLY", attr("rate"), t)), aa.inputs["Angle"])
        oi = nd.new("GeometryNodeObjectInfo"); oi.inputs["As Instance"].default_value = True; oi.inputs["Object"].default_value = cell_ob
        iop = nd.new("GeometryNodeInstanceOnPoints"); lk.new(sp.outputs[0], iop.inputs["Points"]); lk.new(oi.outputs["Geometry"], iop.inputs["Instance"]); lk.new(aa.outputs[0], iop.inputs["Rotation"])
        sc = nd.new("ShaderNodeCombineXYZ"); s = attr("scl")
        for k in "XYZ": lk.new(s, sc.inputs[k])
        lk.new(sc.outputs[0], iop.inputs["Scale"]); lk.new(iop.outputs[0], go.inputs[0]); return g
    rbc = link(bpy.data.objects.new("RBC", rbc_mesh("RBC"))); rbc.data.materials.append(mat_rbc("rbc")); rbc.hide_render = True
    cells = []; tries = 0
    while len(cells) < 430 and tries < 100000:
        tries += 1
        r = 0.80 * math.sqrt(rnd.random()); th = rnd.random() * 2 * math.pi; x, z = r * math.cos(th), r * math.sin(th)
        if math.hypot(x - CAM_X, z - CAM_Z) < CLEAR: continue
        ax = Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1))).normalized(); shear = 2 * VMAX * BLUNT * r
        cells.append(dict(x=x, y=Y0 + rnd.random() * LWRAP, z=z, v=VMAX * (1 - BLUNT * r * r) * rnd.uniform(0.9, 1.1), axis=tuple(ax),
                          rate=(0.35 + 0.5 * shear) * rnd.uniform(0.6, 1.5) * rnd.choice((-1, 1)), phase=rnd.random() * 6.283, scl=R_RBC * rnd.uniform(0.9, 1.1), var=rnd.random()))
    me = bpy.data.meshes.new("rbc_pts"); me.from_pydata([(c["x"], c["y"], c["z"]) for c in cells], [], [])
    for k_ in ("v", "rate", "phase", "scl", "var"):
        a = me.attributes.new(k_, "FLOAT", "POINT"); a.data.foreach_set("value", [c[k_] for c in cells])
    a = me.attributes.new("axis", "FLOAT_VECTOR", "POINT"); a.data.foreach_set("vector", [k_ for c in cells for k_ in c["axis"]])
    pts = link(bpy.data.objects.new("rbc_pts", me)); md = pts.modifiers.new("flow", "NODES"); md.node_group = flow_group(rbc)
    hero = link(bpy.data.objects.new("Hero", rbc_mesh("HeroRBC", 48, 96))); hero.data.materials.append(mat_rbc("rbc_hero", True))
    hero.scale = (R_RBC * 1.06,) * 3; hero.rotation_mode = "QUATERNION"
    wall = link(bpy.data.objects.new("Wall", wall_mesh("Wall"))); wall.data.materials.append(mat_wall("wall")); wall.visible_shadow = False
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=48, radius1=1.25, radius2=1.25, depth=LWRAP + 8)
    pm = bpy.data.meshes.new("Plasma"); bm.to_mesh(pm); bm.free()
    plasma = link(bpy.data.objects.new("Plasma", pm)); plasma.rotation_euler = (rad(90), 0, 0); plasma.location = (0, (Y0 + Y1) / 2, 0); plasma.visible_shadow = False
    mvol, nt, nodes, links = new_mat("plasma")
    out = N(nodes, "ShaderNodeOutputMaterial"); vv = N(nodes, "ShaderNodeVolumePrincipled")
    vv.inputs["Color"].default_value = (0.7, 0.3, 0.17, 1); vv.inputs["Density"].default_value = 0.05; vv.inputs["Anisotropy"].default_value = 0.55
    vv.inputs["Absorption Color"].default_value = (1.0, 0.55, 0.35, 1); vv.inputs["Emission Strength"].default_value = 0.09; vv.inputs["Emission Color"].default_value = (1.0, 0.30, 0.05, 1)
    links.new(vv.outputs["Volume"], out.inputs["Volume"]); pm.materials.append(mvol)
    def area(name, loc, target, size, power, color):
        ld = bpy.data.lights.new(name, "AREA"); ld.shape = "DISK"; ld.size = size; ld.energy = power; ld.color = color; ld.volume_factor = 0.0
        o = link(bpy.data.objects.new(name, ld)); o.parent = RIG; o.location = loc
        o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        if name == "Back": o.visible_camera = False
        if name == "Kick": ld.transmission_factor = 0.0; ld.specular_factor = 0.35
        if name in ("RimL", "RimR"): ld.transmission_factor = 0.3
        if name in ("Key", "Fill"): ld.use_shadow = False; ld.transmission_factor = 0.0
    area("RimL", (-2.6, 3.4, 1.6), (0.0, 0.9, -0.1), 1.6, 320, (1.0, 0.86, 0.74)); area("RimR", (2.7, 4.6, -0.4), (0.0, 1.2, 0.0), 1.8, 210, (1.0, 0.70, 0.55))
    area("Back", (0.25, 13.0, 0.35), (0.0, 0.0, 0.0), 2.3, 160, (1.0, 0.45, 0.14)); area("Fill", (0.9, -1.4, -0.9), (0.0, 1.2, -0.1), 1.6, 3, (1.0, 0.8, 0.8))
    area("Key", (-1.5, 0.75, 1.2), (0.0, 0.95, 0.0), 0.7, 62, (1.0, 0.95, 0.9)); area("Kick", (0.5, 2.0, 0.5), (0.05, 0.95, 0.05), 0.5, 16, (1.0, 0.78, 0.6))
    w = bpy.data.worlds.new("W"); scene.world = w; w.use_nodes = True
    w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.5, 0.08, 0.05, 1); w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.03
    for f in KEY_FRAMES:
        tl = (f - F0) / FPS
        hero.location = v_hero(tl, T_SHOT); key(hero, "location", f)
        q = Quaternion((0, 1, 0), 0.35 * tl - 0.6) @ Quaternion((0, 0, 1), 0.75 * math.sin(0.75 * tl + 2.2)) @ Quaternion((1, 0, 0), 0.38 * math.sin(1.1 * tl + 1.4)) @ Quaternion((1, 0, 0), rad(58))
        hero.rotation_quaternion = q; key(hero, "rotation_quaternion", f)
    return dict(hero=hero)

def cam_vessel(t, T, S):
    y = v_cam_y(t, T); pos = V((CAM_X, y, CAM_Z))
    hp = v_hero(t, T)
    aim = pos + V((0.05 + 0.02 * math.sin(0.9 * t), 1.0, 0.08 + 0.012 * math.sin(1.3 * t)))
    return dict(pos=pos, aim=aim, lens=27, fstop=0.42, focus=hp, amp=0.004, rig=pos, rig_fixed=True, roll=lerp(7, 0, whip(t / T, 0.1, 0.1)))

# ============================================================== SET: human (adapted from the skill's human-xray example)
def find_character():
    need = os.path.join("Export", "Male_Adult_01_facial.fbx"); tried = []
    for d in (os.environ.get("CINE3D_CHARACTER"), os.environ.get("COPYSTYLE_CHARACTER"), os.path.join(HERE, "..", "assets", "rocketbox", "Male_Adult_01"),
              os.path.join(HERE, "assets", "rocketbox", "Male_Adult_01")):
        if not d: continue
        d = os.path.abspath(os.path.expanduser(d)); tried.append(d)
        if os.path.exists(os.path.join(d, need)): return d + os.sep
    raise SystemExit("character not found; set CINE3D_CHARACTER to the Male_Adult_01 folder. Looked in:\n  " + "\n  ".join(tried))
BODY_YAW = rad(20)
JOG_HZ = 1.45

def human_ctl(f):
    """what the man does, as a function of the film frame: jog amount, hand on chest, x-ray, smile, breath out"""
    t = (f - 1) / FPS; tl = (f - F0) / FPS
    c = dict(jog=0.0, hand=0.0, xr=0.0, smile=0.22, cheek=0.15, exhale=0.0, blink=())
    if SN == "s01":
        c.update(jog=1.0 - ease(t, 0.86, 1.22), hand=ease(t, 0.92, 1.50), xr=ease(t, 1.38, 1.92), smile=0.06 + 0.2 * ease(t, 1.2, 1.8), blink=(1.02,))
    elif SN in ("s03", "s14"):
        c.update(xr=1.0)
    elif SN == "s16":
        c.update(xr=1.0 - ease(tl, 0.25, 1.15), smile=0.30, blink=(0.9,))
    elif SN == "s18":
        c.update(hand=1.0, smile=lerp(0.30, 0.62, ease(tl, 0.2, 1.2)), cheek=lerp(0.2, 0.45, ease(tl, 0.2, 1.2)),
                 exhale=math.sin(math.pi * clamp((tl - 0.35) / 1.5)) ** 1.5, blink=(0.55, 1.75))
    return c

def build_human_set():
    ASSET = find_character()
    bpy.ops.import_scene.fbx(filepath=ASSET + "Export/Male_Adult_01_facial.fbx")
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    body = next(o for o in bpy.data.objects if o.type == "MESH" and o.data.shape_keys)
    bones = arm.data.bones
    for _o in (arm, body): _o.animation_data_clear()
    for _a in list(bpy.data.actions): bpy.data.actions.remove(_a)
    U = 1.0 / arm.scale.x
    fwd = Vector((0, 0, 0))
    for _s in "LR":
        _d = bones["Bip01 %s Toe0" % _s].head_local - bones["Bip01 %s Foot" % _s].head_local; _d.z = 0; fwd += _d.normalized()
    fwd.normalize()
    up = Vector((0, 0, 1)); left = up.cross(fwd).normalized()
    C2A = Matrix((left, -fwd, up)).transposed()
    def cdir(x, y, z): return (C2A @ Vector((x, y, z))).normalized()
    _pel = bones["Bip01 Pelvis"].head_local
    bpy.context.view_layer.update()
    _g = arm.matrix_world.inverted() @ Vector((0, 0, 0))
    ORG = Vector((_pel.x, _pel.y, _g.z))
    def cpt(x, y, z): return ORG + C2A @ (Vector((x, y, z)) * U)
    fw = arm.matrix_world.to_quaternion() @ fwd
    arm.rotation_euler.z += math.atan2(-1.0, 0.0) - math.atan2(fw.y, fw.x)
    arm.rotation_euler.z += BODY_YAW
    bpy.context.view_layer.update()
    A_W = arm.matrix_world.copy(); ARM_LOC = arm.location.copy()
    def char_to_world(x, y, z): return A_W @ cpt(x, y, z)
    me = body.data
    gi = {g.index: g.name for g in body.vertex_groups}
    TORSO = {"Bip01 Spine": 1.0, "Bip01 Spine1": 1.0, "Bip01 Spine2": 1.0, "Bip01 Pelvis": 1.0, "Bip01 L Clavicle": 1.0, "Bip01 R Clavicle": 1.0, "Bip01 Neck": 0.35}
    attr = me.attributes.new("xmask", "FLOAT", "POINT")
    M_b2a = arm.matrix_world.inverted() @ body.matrix_world; A2C = C2A.inverted(); vchar = []
    for v in me.vertices:
        attr.data[v.index].value = min(1.0, sum(g.weight * TORSO.get(gi[g.group], 0.0) for g in v.groups))
        vchar.append((A2C @ (M_b2a @ v.co - ORG)) / U)
    def chest_front(x0, z0, r=0.05):
        ys = [p.y for p in vchar if abs(p.x - x0) < r and abs(p.z - z0) < r and abs(p.x) < 0.2]
        return min(ys) if ys else -0.12
    CHEST_Y = chest_front(-0.03, 1.30); CHEST_Y_LOW = chest_front(-0.06, 1.21)
    BACK_Y = max([p.y for p in vchar if abs(p.x) < 0.08 and abs(p.z - 1.33) < 0.05] or [0.12])
    body["xray"] = 0.0
    sub = body.modifiers.new("Subsurf", "SUBSURF"); sub.levels = 1; sub.render_levels = 1
    for p in me.polygons: p.use_smooth = True
    # ---------------- materials (skin, x-ray shell, hair): values from the example
    def img(name, cs):
        im = bpy.data.images.load(ASSET + "Textures/" + name, check_existing=True); im.colorspace_settings.name = cs; im.alpha_mode = "CHANNEL_PACKED"; return im
    def xray_wrap(nodes, links, surface_out):
        a1 = N(nodes, "ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name="xmask")
        a2 = N(nodes, "ShaderNodeAttribute", attribute_type="OBJECT", attribute_name="xray")
        d = math_node(nodes, links, "MULTIPLY", a1.outputs["Fac"], math_node(nodes, links, "MULTIPLY", a2.outputs["Fac"], 1.5))
        fac = maprange(nodes, links, d, 0.17, 0.47, 0.0, 1.0)
        lw = N(nodes, "ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.42
        rimf = math_node(nodes, links, "ADD", math_node(nodes, links, "MULTIPLY", math_node(nodes, links, "POWER", lw.outputs["Facing"], 1.6), 0.92), 0.05, clamp_=True)
        cd = N(nodes, "ShaderNodeCameraData")       # the glass clears right in front of the lens, so a dive through the chest is not veiled
        rimf = math_node(nodes, links, "MULTIPLY", rimf, maprange(nodes, links, cd.outputs["View Distance"], 0.16, 0.50, 0.0, 1.0, True))
        tr = N(nodes, "ShaderNodeBsdfTransparent"); tr.inputs["Color"].default_value = (0.86, 0.95, 1.0, 1)
        em = N(nodes, "ShaderNodeEmission"); em.inputs["Color"].default_value = (0.10, 0.50, 1.0, 1); em.inputs["Strength"].default_value = 3.2
        shell = N(nodes, "ShaderNodeMixShader"); links.new(rimf, shell.inputs[0]); links.new(tr.outputs[0], shell.inputs[1]); links.new(em.outputs[0], shell.inputs[2])
        mix = N(nodes, "ShaderNodeMixShader"); links.new(fac, mix.inputs[0]); links.new(surface_out, mix.inputs[1]); links.new(shell.outputs[0], mix.inputs[2])
        return mix.outputs[0]
    def build_skin_mat(kind):
        m, nt, nodes, links = new_mat("rb_" + kind)
        out = N(nodes, "ShaderNodeOutputMaterial"); p = N(nodes, "ShaderNodeBsdfPrincipled"); p.subsurface_method = "RANDOM_WALK_SKIN"
        uv = N(nodes, "ShaderNodeUVMap")
        tcl = N(nodes, "ShaderNodeTexImage", image=img("m002_%s_color.tga" % kind, "sRGB"))
        tn = N(nodes, "ShaderNodeTexImage", image=img("m002_%s_normal.tga" % kind, "Non-Color"))
        ts = N(nodes, "ShaderNodeTexImage", image=img("m002_%s_specular.tga" % kind, "Non-Color"))
        for t_ in (tcl, tn, ts): links.new(uv.outputs[0], t_.inputs[0])
        sep = N(nodes, "ShaderNodeSeparateColor"); links.new(tcl.outputs[0], sep.inputs[0])
        if kind == "body":
            skin = maprange(nodes, links, math_node(nodes, links, "SUBTRACT", sep.outputs[0], sep.outputs[1]), 0.09, 0.20, 0.0, 1.0); eye = None
        else:
            su = N(nodes, "ShaderNodeSeparateXYZ"); links.new(uv.outputs[0], su.inputs[0]); u_, v_ = su.outputs[0], su.outputs[1]
            eye = math_node(nodes, links, "MULTIPLY", math_node(nodes, links, "MULTIPLY", math_node(nodes, links, "GREATER_THAN", u_, 0.19), math_node(nodes, links, "LESS_THAN", u_, 0.37)), math_node(nodes, links, "LESS_THAN", v_, 0.165))
            mouth = math_node(nodes, links, "MULTIPLY", math_node(nodes, links, "LESS_THAN", u_, 0.19), math_node(nodes, links, "LESS_THAN", v_, 0.42))
            notskin = math_node(nodes, links, "ADD", eye, mouth, clamp_=True)
            haird = maprange(nodes, links, math_node(nodes, links, "MAXIMUM", sep.outputs[0], sep.outputs[1]), 0.03, 0.14, 0.15, 1.0)
            skin = math_node(nodes, links, "MULTIPLY", math_node(nodes, links, "SUBTRACT", 1.0, notskin), haird)
        hs = N(nodes, "ShaderNodeHueSaturation"); links.new(tcl.outputs[0], hs.inputs["Color"])
        hs.inputs["Saturation"].default_value = 1.18 if kind == "head" else 1.0; hs.inputs["Value"].default_value = 0.96 if kind == "head" else 1.06
        links.new(hs.outputs[0], p.inputs["Base Color"]); links.new(skin, p.inputs["Subsurface Weight"])
        p.inputs["Subsurface Radius"].default_value = (1.0, 0.28, 0.14); p.inputs["Subsurface Scale"].default_value = 0.008; p.inputs["Subsurface IOR"].default_value = 1.4
        nzz = N(nodes, "ShaderNodeTexNoise"); nzz.inputs["Scale"].default_value = 180.0; nzz.inputs["Detail"].default_value = 3.0
        oc = N(nodes, "ShaderNodeTexCoord"); links.new(oc.outputs["Object"], nzz.inputs["Vector"])
        r_skin = math_node(nodes, links, "ADD", maprange(nodes, links, ts.outputs[0], 0.0, 0.6, 0.50, 0.34), maprange(nodes, links, nzz.outputs[0], 0.3, 0.7, -0.05, 0.05))
        mixr = N(nodes, "ShaderNodeMix"); mixr.data_type = "FLOAT"; links.new(skin, mixr.inputs[0]); mixr.inputs[2].default_value = 0.86; links.new(r_skin, mixr.inputs[3])
        rough = mixr.outputs[0]
        if eye is not None:
            mixe = N(nodes, "ShaderNodeMix"); mixe.data_type = "FLOAT"; links.new(eye, mixe.inputs[0]); links.new(rough, mixe.inputs[2]); mixe.inputs[3].default_value = 0.04
            rough = mixe.outputs[0]; links.new(eye, p.inputs["Coat Weight"]); p.inputs["Coat Roughness"].default_value = 0.02
        links.new(rough, p.inputs["Roughness"])
        links.new(math_node(nodes, links, "MULTIPLY", math_node(nodes, links, "SUBTRACT", 1.0, skin), 0.35 if kind == "body" else 0.0), p.inputs["Sheen Weight"])
        nm = N(nodes, "ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = 0.55; links.new(tn.outputs[0], nm.inputs["Color"]); links.new(nm.outputs[0], p.inputs["Normal"])
        links.new(xray_wrap(nodes, links, p.outputs[0]), out.inputs[0]); return m
    def build_hair_mat():
        m, nt, nodes, links = new_mat("rb_hair")
        out = N(nodes, "ShaderNodeOutputMaterial"); p = N(nodes, "ShaderNodeBsdfPrincipled")
        t_ = N(nodes, "ShaderNodeTexImage", image=img("m002_opacity_color.tga", "sRGB"))
        hs = N(nodes, "ShaderNodeHueSaturation"); links.new(t_.outputs[0], hs.inputs["Color"]); hs.inputs["Value"].default_value = 1.15
        links.new(hs.outputs[0], p.inputs["Base Color"]); links.new(maprange(nodes, links, t_.outputs["Alpha"], 0.08, 0.75, 0.0, 1.0), p.inputs["Alpha"])
        p.inputs["Roughness"].default_value = 0.42; p.inputs["Specular IOR Level"].default_value = 0.35
        links.new(p.outputs[0], out.inputs[0]); return m
    for slot in body.material_slots:
        nm_ = slot.material.name
        slot.material = build_hair_mat() if "opacity" in nm_ else build_skin_mat("head" if "head" in nm_ else "body")
    # ---------------- rig maths in armature space (rotation deltas, as in the example)
    REST = {b.name: b.matrix_local.to_quaternion() for b in bones}
    HEAD = {b.name: b.head_local.copy() for b in bones}
    ORDER = []
    def _walk(b):
        ORDER.append(b.name)
        for c in b.children: _walk(c)
    for b in bones:
        if b.parent is None: _walk(b)
    def rdir(a, b): return (HEAD[b] - HEAD[a]).normalized()
    def aim(Dp, rest_dir, d): return (Dp @ rest_dir).rotation_difference(d.normalized()) @ Dp
    S = {}
    for s in "LR":
        P = "Bip01 %s " % s
        S[s] = dict(up=P + "UpperArm", fo=P + "Forearm", ha=P + "Hand", cl=P + "Clavicle", d_up=rdir(P + "UpperArm", P + "Forearm"), d_fo=rdir(P + "Forearm", P + "Hand"),
                    d_ha=rdir(P + "Hand", P + "Finger2"), L1=(HEAD[P + "Forearm"] - HEAD[P + "UpperArm"]).length, L2=(HEAD[P + "Hand"] - HEAD[P + "Forearm"]).length)
        n = (HEAD[P + "Finger1"] - HEAD[P + "Hand"]).cross(HEAD[P + "Finger4"] - HEAD[P + "Hand"]).normalized()
        if n.z > 0: n = -n
        S[s]["palm"] = n; S[s]["fing"] = {}
        for k in range(5):
            chain = [P + "Finger%d" % k, P + "Finger%d1" % k, P + "Finger%d2" % k]
            for j, bn in enumerate(chain):
                d = rdir(bn, chain[j + 1]) if j < 2 else rdir(chain[1], chain[2])
                S[s]["fing"][bn] = (k, j, d.cross(n).normalized())
    AX_X, AX_Y, AX_Z = cdir(1, 0, 0), cdir(0, 1, 0), cdir(0, 0, 1)
    def Q(axis, deg): return Quaternion(axis, rad(deg))
    WRIST_CHEST = cpt(-0.125, CHEST_Y_LOW - 0.030, 1.185); HAND_DIR_CHEST = cdir(0.86, -0.06, 0.40); POLE_CHEST = cdir(-0.75, 0.25, -0.60)
    WRIST_MID = cpt(-0.34, CHEST_Y - 0.22, 1.04)
    def two_bone(Sp, T_, pole, L1, L2):
        v = T_ - Sp; d = min(v.length, (L1 + L2) * 0.999); n = v.normalized()
        a = (L1 * L1 - L2 * L2 + d * d) / (2 * d); h = math.sqrt(max(L1 * L1 - a * a, 0.0))
        pp = (pole - n * pole.dot(n)).normalized(); return Sp + n * a + pp * h
    def pose(f):
        c = human_ctl(f)
        t = (f - 1) / FPS; tl = (f - F0) / FPS
        J = c["jog"]; ex = c["exhale"]
        phj = 2 * math.pi * JOG_HZ * t
        br = math.sin(2 * math.pi * t / 3.6 - 0.6) * (1 - 0.7 * ex) - 1.6 * ex
        br2 = math.sin(2 * math.pi * t / 3.6 - 1.0) - 2.2 * ex
        D, Pp, q, spec = {}, {}, {}, {}
        spec["Bip01 Pelvis"] = lambda Dp, P: Q(AX_Y, 0.5 * math.sin(0.8 * t + 0.4) + J * 3.0 * math.sin(phj)) @ Q(AX_Z, J * 5.0 * math.sin(phj)) @ Dp
        spec["Bip01 Spine"] = lambda Dp, P: Q(AX_X, -0.4 * br + J * 4.0) @ Dp
        spec["Bip01 Spine1"] = lambda Dp, P: Q(AX_X, -0.9 * br + J * 3.0) @ Q(AX_Z, -2.0 - J * 6.0 * math.sin(phj)) @ Dp
        spec["Bip01 Spine2"] = lambda Dp, P: Q(AX_X, -1.3 * br) @ Q(AX_Z, -3.0 - J * 5.0 * math.sin(phj)) @ Dp
        micro_yaw = 0.9 * math.sin(0.9 * t + 1.0) + 0.4 * math.sin(2.3 * t)
        micro_pit = 0.6 * math.sin(1.3 * t + 2.0) + 0.3 * math.sin(2.9 * t + 0.5)
        look_dn = 9.0 * ease(t, 0.95, 1.5) * (1 - ease(t, 2.0, 2.4)) if SN == "s01" else 0.0      # he glances at his chest
        spec["Bip01 Neck"] = lambda Dp, P: Q(AX_Z, -5.0 + J * 4.0 * math.sin(phj)) @ Q(AX_X, 2.0 * br + 0.5 - J * 5.0 + 0.4 * look_dn) @ Dp
        spec["Bip01 Head"] = lambda Dp, P: Q(AX_Z, -10.0 + micro_yaw + J * 5.0 * math.sin(phj)) @ Q(AX_X, 1.5 + micro_pit - J * 4.0 + 0.6 * look_dn - 3.0 * ex) @ Q(AX_Y, 2.0 + 0.5 * math.sin(0.7 * t + 0.3)) @ Dp
        for e_ in ("Bip01 LEye", "Bip01 REye"):
            spec[e_] = lambda Dp, P: Dp @ Q(AX_Z, 1.2 * math.sin(1.7 * t)) @ Q(AX_X, 1.0 + 0.8 * look_dn)
        for s, phs in (("L", 0.0), ("R", math.pi)):          # jog on the spot: thigh lifts, knee folds, the other leg carries
            lift = J * max(0.0, math.sin(phj + phs)) ** 0.8 * 46.0
            bend = J * max(0.0, math.sin(phj + phs - 0.35)) ** 0.8 * 78.0
            P_ = "Bip01 %s " % s
            spec[P_ + "Thigh"] = (lambda a_: (lambda Dp, P: Q(AX_X, -a_) @ Dp))(lift)
            spec[P_ + "Calf"] = (lambda a_: (lambda Dp, P: Q(AX_X, a_) @ Dp))(bend)
            spec[P_ + "Foot"] = (lambda a_: (lambda Dp, P: Q(AX_X, a_) @ Dp))(0.25 * bend)
        def arm_specs(s, sign, w, swing):
            a = S[s]
            up_down = cdir(sign * 0.17, 0.05 - J * 0.42 * swing + J * 0.10, -1.0)
            fo_down = cdir(sign * 0.10, -0.16, -1.0).lerp(cdir(-sign * 0.10, -1.0 - 0.3 * swing, 0.25 - 0.5 * swing), J * 0.85).normalized()
            spec[a["cl"]] = lambda Dp, P: Q(AX_Y, sign * (-5.5 + 1.0 * br2 + 2.5 * w)) @ Dp
            st = {}
            def f_up(Dp, P):
                Tdown = P + up_down * a["L1"] + fo_down * a["L2"]
                b0 = Tdown.lerp(WRIST_MID, w); b1 = WRIST_MID.lerp(WRIST_CHEST, w)
                T_ = b0.lerp(b1, w) if w > 0 else Tdown
                T_ = T_ + AX_Z * (0.6 * br * w)
                pole = cdir(0, 1, 0).lerp(POLE_CHEST, w).normalized() if w > 0 else cdir(0.0, 1.0, 0.0)
                E = two_bone(P, T_, pole, a["L1"], a["L2"]) if w > 0 else P + up_down * a["L1"]
                st["T"] = T_; return aim(Dp, a["d_up"], E - P)
            def hand_chest(Dp):
                Dh = aim(Dp, a["d_ha"], HAND_DIR_CHEST); d = HAND_DIR_CHEST
                ncur = Dh @ a["palm"]; ncur = (ncur - d * ncur.dot(d)).normalized()
                nd = AX_Y - d * AX_Y.dot(d); nd.normalize()
                ang = math.atan2(d.dot(ncur.cross(nd)), ncur.dot(nd)); return Quaternion(d, ang) @ Dh, ang
            def f_fo(Dp, P):
                Df = aim(Dp, a["d_fo"], st["T"] - P)
                if w > 0:
                    _, ang = hand_chest(Df); Df = Quaternion((st["T"] - P).normalized(), 0.5 * ang * w) @ Df
                return Df
            def f_ha(Dp, P):
                if w <= 0: return Dp
                Dc, _ = hand_chest(Dp); return Dp @ Quaternion().slerp(Dp.inverted() @ Dc, w)
            spec[a["up"]], spec[a["fo"]], spec[a["ha"]] = f_up, f_fo, f_ha
            for bn, (k, j, ax) in a["fing"].items():
                if k == 0: ang = lerp(6.0, 2.0, w)
                else: ang = lerp((10.0, 20.0, 14.0)[j] + k * 2.0 + J * 30.0, (5.0, 8.0, 6.0)[j], w)
                spec[bn] = (lambda ax, ang: (lambda Dp, P: Dp @ Quaternion(ax, rad(ang))))(ax, ang)
        arm_specs("R", -1.0, c["hand"], math.sin(phj))                 # each arm swings against its own leg
        arm_specs("L", 1.0, 0.0, -math.sin(phj))
        for bn in ORDER:
            b = bones[bn]
            if b.parent:
                Dp = D[b.parent.name]; Pp[bn] = Pp[b.parent.name] + Dp @ (HEAD[bn] - HEAD[b.parent.name])
            else:
                Dp = Quaternion(); Pp[bn] = HEAD[bn].copy()
            Db = spec[bn](Dp, Pp[bn]) if bn in spec else Dp
            D[bn] = Db
            if bn in spec:
                R = REST[bn]; q[bn] = R.inverted() @ Dp.inverted() @ Db @ R
        sk = {}; blink = 0.0
        for cb in c["blink"]:
            x = (tl - cb) * FPS / 3.1
            blink = max(blink, math.exp(-x * x * 1.6) if x < 0 else math.exp(-x * x * 0.7))
        sk["AU_45_Blink"] = min(1.0, blink * 1.05); sk["AU_41_LidDroop"] = 0.14
        sk["AU_12_LipCornerPuller"] = c["smile"]; sk["AU_06_CheekRaiser"] = c["cheek"]
        sk["AU_25_LipsPart"] = 0.55 * ex + 0.25 * J; sk["AU_18_LipPuckerer"] = 0.22 * ex; sk["AU_26_JawDrop"] = 0.10 * ex + 0.10 * J
        sk["AU_01_InnerBrowRaiser"] = 0.12 + 0.25 * J; sk["AU_02_OuterBrowRaiser"] = 0.10
        sk["HB_14_NosetrilInflated"] = max(0.0, br) * 0.5
        bob = J * 0.028 * abs(math.sin(phj))
        return q, sk, c["xr"], bob
    # ---------------- heart in the chest: anchor on the rest pose, before any keys
    Hh = build_heart(0.084)
    anchor = link(bpy.data.objects.new("heart_anchor", None))
    anchor.parent = arm; anchor.parent_type = "BONE"; anchor.parent_bone = "Bip01 Spine2"
    bpy.context.view_layer.update()
    HEART_C = (0.035, lerp(CHEST_Y, BACK_Y, 0.40), 1.335)
    hw = char_to_world(*HEART_C)
    anchor.matrix_world = Matrix.Translation(hw) @ Matrix.Rotation(BODY_YAW, 4, "Z")
    bpy.context.view_layer.update()
    HS = 0.084
    heart = Hh["ob"]; heart.parent = anchor; heart.scale = (HS, HS, HS); heart.location = (0.004, 0, -0.012)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=1.0)
    halo = bpy.context.active_object; halo.name = "halo"; halo.parent = anchor; halo.location = (0, 0, 0.012); halo.scale = (0.085, 0.07, 0.10)
    for p in halo.data.polygons: p.use_smooth = True
    m, nt, nodes, links = new_mat("halo")
    out = N(nodes, "ShaderNodeOutputMaterial"); lw = N(nodes, "ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.5
    g = N(nodes, "ShaderNodeAttribute", attribute_type="OBJECT", attribute_name="glow")
    fac = math_node(nodes, links, "POWER", math_node(nodes, links, "SUBTRACT", 1.0, lw.outputs["Facing"]), 2.4)
    tr = N(nodes, "ShaderNodeBsdfTransparent"); em = N(nodes, "ShaderNodeEmission"); em.inputs["Color"].default_value = (1.0, 0.10, 0.05, 1)
    links.new(math_node(nodes, links, "MULTIPLY", g.outputs["Fac"], 1.6), em.inputs["Strength"])
    mx = N(nodes, "ShaderNodeMixShader"); links.new(math_node(nodes, links, "MULTIPLY", fac, 0.55), mx.inputs[0])
    links.new(tr.outputs[0], mx.inputs[1]); links.new(em.outputs[0], mx.inputs[2]); links.new(mx.outputs[0], out.inputs[0])
    halo.data.materials.append(m); halo.visible_shadow = False; halo["glow"] = 0.0
    hl = bpy.data.lights.new("heart_light", "POINT"); hl.color = (1.0, 0.12, 0.06); hl.shadow_soft_size = 0.05
    hlo = link(bpy.data.objects.new("heart_light", hl)); hlo.parent = anchor; hlo.location = (0, -0.02, 0)
    # ribs + spine (from the example)
    cu = bpy.data.curves.new("ribs", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = 0.0055; cu.bevel_resolution = 3
    yc = (CHEST_Y + BACK_Y) * 0.5; hd = (BACK_Y - CHEST_Y) * 0.5 - 0.022
    for i in range(8):
        z0 = 1.475 - i * 0.034
        a = 0.075 + 0.060 * math.sin(min(1.0, (i + 1.5) / 5.0) * math.pi / 2); b = hd * (0.72 + 0.28 * math.sin(min(1.0, (i + 1) / 4.0) * math.pi / 2))
        for sgn in (-1, 1):
            pts = []
            for k in range(13):
                th = rad(10 + (146 - max(0, i - 5) * 12) * k / 12.0)
                pts.append((sgn * a * math.sin(th), yc + b * math.cos(th) * (1.0 if math.cos(th) > 0 else 0.92), z0 - 0.085 * (1 - math.cos(th)) / 2 + 0.02 * math.sin(th)))
            sp_ = cu.splines.new("NURBS"); sp_.points.add(len(pts) - 1)
            for p_, c_ in zip(sp_.points, pts): p_.co = (c_[0] - HEART_C[0], c_[1] - HEART_C[1], c_[2] - HEART_C[2], 1)
            sp_.use_endpoint_u = True; sp_.order_u = 4; sp_.resolution_u = 6
    ribs = link(bpy.data.objects.new("ribs", cu)); ribs.parent = anchor
    m, nt, nodes, links = new_mat("ribs")
    out = N(nodes, "ShaderNodeOutputMaterial"); tr = N(nodes, "ShaderNodeBsdfTransparent"); em = N(nodes, "ShaderNodeEmission")
    em.inputs["Color"].default_value = (0.62, 0.86, 1.0, 1); em.inputs["Strength"].default_value = 1.6
    lw = N(nodes, "ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.5; mx = N(nodes, "ShaderNodeMixShader")
    links.new(maprange(nodes, links, lw.outputs["Facing"], 0.0, 1.0, 0.12, 0.50), mx.inputs[0]); links.new(tr.outputs[0], mx.inputs[1]); links.new(em.outputs[0], mx.inputs[2]); links.new(mx.outputs[0], out.inputs[0])
    cu.materials.append(m); ribs.visible_shadow = False
    bm = bmesh.new()
    for k in range(17):
        zz = 1.52 - k * 0.034; cc = (0, yc + hd * (0.90 + 0.10 * math.sin((zz - 1.0) * 5.0)), zz)
        r_ = bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=1.0)
        for v in r_["verts"]: v.co = Vector((v.co.x * 0.019 + cc[0] - HEART_C[0], v.co.y * 0.019 + cc[1] - HEART_C[1], v.co.z * 0.0135 + cc[2] - HEART_C[2]))
    me2 = bpy.data.meshes.new("spine"); bm.to_mesh(me2); bm.free()
    for p_ in me2.polygons: p_.use_smooth = True
    o2 = link(bpy.data.objects.new("spine", me2)); o2.parent = anchor; me2.materials.append(m); o2.visible_shadow = False
    # ---------------- bake keys for this shot only
    bpy.context.view_layer.objects.active = arm
    keys = body.data.shape_keys.key_blocks
    for kb in keys: kb.value = 0.0
    q0 = pose(F0)[0]
    for bn in q0: arm.pose.bones[bn].rotation_mode = "QUATERNION"
    first = True
    for f in KEY_FRAMES:
        q, sk, xr, bob = pose(f)
        for bn, quat in q.items():
            pb = arm.pose.bones[bn]
            if not first and pb.rotation_quaternion.dot(quat) < 0: quat = -quat
            pb.rotation_quaternion = quat; pb.keyframe_insert("rotation_quaternion", frame=f)
        for k, v in sk.items():
            if k in keys: keys[k].value = v; keys[k].keyframe_insert("value", frame=f)
        body["xray"] = xr; body.keyframe_insert('["xray"]', frame=f)
        arm.location = ARM_LOC + Vector((0, 0, bob)); arm.keyframe_insert("location", frame=f)
        sq, tw, at, gl, ph = beat(beat_clock(f))
        halo["glow"] = gl * (0.15 + 1.25 * xr) * ((1.0 - ease((f - F0) / FPS / T_SHOT, 0.28, 0.55)) if SN == "s03" else 1.0); halo.keyframe_insert('["glow"]', frame=f)
        hl.energy = 14.0 * gl * xr; hl.keyframe_insert("energy", frame=f)
        first = False
    key_heart(Hh, lambda f, gl: gl * (0.15 + 1.25 * pose(f)[2]) * (0.10 if SN == "s03" else 1.0), lambda f: 0.25)
    # ---------------- park (from the example)
    rng = random.Random(7)
    def simple_mat(name, color, rough=0.8, noise_scale=None, color2=None, bump=0.0):
        m, nt, nodes, links = new_mat(name)
        out = N(nodes, "ShaderNodeOutputMaterial"); p = N(nodes, "ShaderNodeBsdfPrincipled"); p.inputs["Roughness"].default_value = rough
        if noise_scale:
            tc = N(nodes, "ShaderNodeTexCoord"); nz = N(nodes, "ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = noise_scale; nz.inputs["Detail"].default_value = 6.0
            links.new(tc.outputs["Object"], nz.inputs["Vector"])
            links.new(mixcol(nodes, links, maprange(nodes, links, nz.outputs[0], 0.3, 0.7, 0, 1), color, color2 or color), p.inputs["Base Color"])
            if bump:
                b = N(nodes, "ShaderNodeBump"); b.inputs["Strength"].default_value = bump; links.new(nz.outputs[0], b.inputs["Height"]); links.new(b.outputs[0], p.inputs["Normal"])
        else: p.inputs["Base Color"].default_value = color
        links.new(p.outputs[0], out.inputs[0]); return m
    bpy.ops.mesh.primitive_plane_add(size=600); bpy.context.active_object.data.materials.append(simple_mat("grass", (0.07, 0.26, 0.035, 1), 0.9, 0.9, (0.18, 0.40, 0.06, 1), 0.3))
    bpy.ops.mesh.primitive_plane_add(size=1); pth = bpy.context.active_object; pth.scale = (60, 2.2, 1); pth.location = (0, 9.0, 0.01); pth.rotation_euler.z = rad(8)
    pth.data.materials.append(simple_mat("path", (0.62, 0.56, 0.46, 1), 0.9, 6.0, (0.50, 0.45, 0.38, 1)))
    leaf = simple_mat("leaf", (0.05, 0.22, 0.03, 1), 0.7, 1.6, (0.16, 0.42, 0.06, 1), 0.6); bark = simple_mat("bark", (0.10, 0.065, 0.04, 1), 0.9)
    for (x, y, h, r) in [(-6.5, 16, 7.0, 3.0), (-11.5, 24, 9.0, 3.8), (7.5, 19, 7.5, 3.2), (13, 30, 10.0, 4.2), (-3.0, 40, 9.0, 4.0), (4.0, 46, 10.0, 4.4), (-19, 36, 10, 4.5), (21, 44, 11, 5.0), (-9, 58, 11, 5), (11, 62, 12, 5.5)]:
        bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.16 * h / 6, depth=h * 0.55, location=(x, y, h * 0.275)); bpy.context.active_object.data.materials.append(bark)
        for i in range(5):
            bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0); ph_ = [rng.uniform(0, 6.28) for _ in range(6)]
            for v in bm.verts:
                c_ = v.co
                v.co = c_ * (1.0 + 0.16 * math.sin(3.1 * c_.x + ph_[0]) * math.sin(2.7 * c_.y + ph_[1]) + 0.12 * math.sin(5.3 * c_.z + ph_[2]) + 0.07 * math.sin(9 * c_.x + ph_[3]) * math.sin(8 * c_.z + ph_[4]))
            mesh = bpy.data.meshes.new("canopy"); bm.to_mesh(mesh); bm.free()
            for p in mesh.polygons: p.use_smooth = True
            o = link(bpy.data.objects.new("canopy", mesh)); rr = r * rng.uniform(0.55, 0.9)
            o.scale = (rr, rr, rr * rng.uniform(0.75, 0.95)); o.location = (x + rng.uniform(-0.5, 0.5) * r, y + rng.uniform(-0.5, 0.5) * r, h * 0.62 + rng.uniform(0.0, 0.5) * r)
            mesh.materials.append(leaf)
    for i in range(26):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.0, location=(-65 + i * 5.2 + rng.uniform(-1, 1), 75 + rng.uniform(-4, 4), 1.2))
        o = bpy.context.active_object; o.scale = (rng.uniform(3, 4.5), 3.0, rng.uniform(2.0, 4.2)); o.data.materials.append(leaf)
        for p in o.data.polygons: p.use_smooth = True
    hill = simple_mat("hill", (0.10, 0.27, 0.12, 1), 0.95, 0.05, (0.16, 0.36, 0.14, 1))
    for (x, y, sx, sz) in [(-140, 420, 220, 34), (120, 460, 260, 46), (10, 520, 300, 28)]:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=1.0, location=(x, y, -4))
        o = bpy.context.active_object; o.scale = (sx, 120, sz); o.data.materials.append(hill)
        for p in o.data.polygons: p.use_smooth = True
    # ---------------- daylight (from the example)
    SUN_EL = rad(40)
    sun_dir = Vector((math.sin(rad(48)) * math.cos(SUN_EL), -math.cos(rad(48)) * math.cos(SUN_EL), math.sin(SUN_EL)))
    world = bpy.data.worlds.new("sky"); scene.world = world; world.use_nodes = True
    wn, wl = world.node_tree.nodes, world.node_tree.links; wn.clear()
    wo = wn.new("ShaderNodeOutputWorld"); bg = wn.new("ShaderNodeBackground"); sky = wn.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"; sky.sun_disc = False; sky.sun_elevation = SUN_EL; sky.sun_rotation = math.atan2(sun_dir.x, sun_dir.y)
    sky.air_density = 1.0; sky.aerosol_density = 0.6; sky.ozone_density = 1.6
    SKY = float(os.environ.get("SKY", "0.11")); bg.inputs["Strength"].default_value = SKY
    hsv = wn.new("ShaderNodeHueSaturation"); hsv.inputs["Saturation"].default_value = 1.25; wl.new(sky.outputs[0], hsv.inputs["Color"]); wl.new(hsv.outputs[0], bg.inputs["Color"])
    bg2 = wn.new("ShaderNodeBackground"); bg2.inputs["Strength"].default_value = SKY * 1.5
    h2 = wn.new("ShaderNodeHueSaturation"); h2.inputs["Saturation"].default_value = 1.9
    tint = wn.new("ShaderNodeMixRGB"); tint.blend_type = "MULTIPLY"; tint.inputs[0].default_value = 1.0; tint.inputs[2].default_value = (0.62, 0.86, 1.25, 1)
    wl.new(sky.outputs[0], h2.inputs["Color"]); wl.new(h2.outputs[0], tint.inputs[1]); wl.new(tint.outputs[0], bg2.inputs["Color"])
    lp = wn.new("ShaderNodeLightPath"); mxw = wn.new("ShaderNodeMixShader")
    wl.new(lp.outputs["Is Camera Ray"], mxw.inputs[0]); wl.new(bg.outputs[0], mxw.inputs[1]); wl.new(bg2.outputs[0], mxw.inputs[2]); wl.new(mxw.outputs[0], wo.inputs[0])
    sun = bpy.data.lights.new("sun", "SUN"); sun.energy = float(os.environ.get("SUN", "6.0")); sun.angle = rad(2.5); sun.color = (1.0, 0.93, 0.82)
    suno = link(bpy.data.objects.new("sun", sun)); suno.rotation_euler = sun_dir.to_track_quat("Z", "Y").to_euler()
    head_w = A_W @ HEAD["Bip01 Head"]
    def area(name, loc, target, size, power, color=(1, 1, 1), spec=1.0, diff=1.0):
        l = bpy.data.lights.new(name, "AREA"); l.size = size; l.energy = power; l.color = color; l.specular_factor = spec; l.diffuse_factor = diff
        o = link(bpy.data.objects.new(name, l)); o.location = loc; o.rotation_euler = (Vector(loc) - Vector(target)).to_track_quat("Z", "Y").to_euler(); return o
    area("rim", (-1.5, 1.9, 2.25), head_w + Vector((0, 0, -0.25)), 1.0, 1500)
    area("fill", (-2.2, -2.2, 1.5), head_w, 2.5, 22, (0.80, 0.90, 1.0))
    area("eye", (0.30, -2.2, 1.78), head_w, 0.7, 90, (1, 1, 1), spec=1.0, diff=0.0)
    print("HUMAN heart world", tuple(round(c, 3) for c in hw), "head", tuple(round(c, 3) for c in head_w), flush=True)
    return dict(hw=Vector(hw), head=Vector(head_w))

def cam_human(t, T, S):
    u = t / T; hw = S["hw"]; head = S["head"]
    if SN == "s01":      # whip onto the jogging legs, then whip up to the chest as the hand lands and the torso turns to glass
        a = whip(t / 1.02, 0.11, 0.10)
        b = whip((t - 1.02) / (T - 1.02), 0.10, 0.10) if t > 1.02 else 0.0
        p = vlerp(vlerp(V((1.0, -4.1, 1.15)), V((0.50, -2.30, 0.52)), a), V((0.20, -1.72, 1.40)), b)
        m = vlerp(vlerp(V((0, 0, 0.95)), V((0.0, 0, 0.50)), a), V((0.03, 0.0, 1.385)), b)
        return dict(pos=p, aim=m, lens=50, fstop=2.8, focus=vlerp(V((0, -0.1, 0.5)), hw + V((0, -0.12, 0)), b), amp=0.006)
    if SN == "s03":      # settle on the glass torso, then crash dive through the chest into the heart
        k1 = spring(u / 0.30, 0.25, 1.1); k2 = expo_io((u - 0.30) / 0.52)
        d = lerp(lerp(1.95, 1.55, k1), 0.245, k2) - 0.02 * clamp((u - 0.82) / 0.18)
        dr = vlerp(vlerp(V((-0.62, -1.0, 0.16)), V((-0.34, -1.0, 0.10)), k1), V((0.10, -1.0, 0.03)), k2).normalized()
        return dict(pos=hw + dr * d, aim=hw + V((0, 0, lerp(0.10, 0.004, k2))), lens=35, fstop=lerp(2.0, 6.5, k2), focus=hw + dr * 0.04, amp=0.004 * (1 - 0.8 * k2), roll=lerp(-8, 0, k1) + 14 * math.sin(math.pi * k2) )
    if SN == "s14":      # quick orbit round the glass torso
        w = whip(u, 0.10, 0.18)
        c = V((0.0, 0.0, 1.40))
        return dict(pos=orbit(c, lerp(46, 16, w), lerp(8, 1, w), lerp(2.75, 2.28, w)) + V((0, 0, -0.04)), aim=c, lens=85, fstop=2.4, focus=hw + V((0, -0.1, 0)), amp=0.005)
    if SN == "s16":      # whip pull-out from the chest while the glass turns back into a man
        w = whip(u, 0.10, 0.14)
        return dict(pos=vlerp(hw + V((0.10, -0.62, 0.02)), V((-0.36, -2.30, 1.48)), w), aim=vlerp(hw.copy(), V((0.0, 0.0, 1.40)), w), lens=50, fstop=2.8,
                    focus=vlerp(hw, head + V((0, -0.09, 0.05)), clamp(w)), amp=0.006)
    if SN == "s18":      # push-in that settles on him breathing out, smiling
        w = whip(u, 0.085, 0.16)
        return dict(pos=vlerp(V((0.95, -3.9, 1.52)), V((0.16, -2.18, 1.40)), w), aim=vlerp(V((0, 0, 1.30)), V((0.0, 0.0, 1.455)), w), lens=85, fstop=2.4,
                    focus=head + V((0, -0.09, 0.05)), amp=0.004)

# ============================================================== build the set of this shot, then the camera
BUILD = {"human": build_human_set, "heart": build_heart_set, "fibre": build_fibre_set, "vessel": build_vessel_set}
CAMFN = {"human": cam_human, "heart": cam_heart, "fibre": cam_fibre, "vessel": cam_vessel}
_t0 = time.time()
STATE = BUILD[SET]()
SEED = int(SN[1:])
prevq = None
for f in KEY_FRAMES:
    tl = (f - F0) / FPS
    c = CAMFN[SET](tl, T_SHOT, STATE)
    amp = c.get("amp", 0.0)
    pos = c["pos"] + shake(tl, SEED, amp); aim_ = c["aim"] + shake(tl, SEED + 40, amp * 0.9)
    qd = (pos - aim_).to_track_quat("Z", "Y") @ Quaternion((0, 0, 1), rad(c.get("roll", 0.0)))
    if prevq is not None and prevq.dot(qd) < 0: qd = -qd
    prevq = qd.copy()
    camo.location = pos; camo.rotation_quaternion = qd
    cam.lens = c["lens"]; cam.dof.aperture_fstop = c["fstop"]; cam.dof.focus_distance = max(0.02, (c["focus"] - pos).dot((aim_ - pos).normalized()))
    key(camo, "location", f); key(camo, "rotation_quaternion", f)
    cam.keyframe_insert("lens", frame=f); cam.keyframe_insert("dof.focus_distance", frame=f)
    RIG.location = c.get("rig", c["aim"]); RIG.rotation_quaternion = Quaternion() if c.get("rig_fixed") else qd
    key(RIG, "location", f); key(RIG, "rotation_quaternion", f)
cam.clip_start = 0.01 if SET == "human" else 0.02; cam.clip_end = 2000 if SET == "human" else 120

# ============================================================== render settings per look
def use_gpu(cycles):
    try: prefs = bpy.context.preferences.addons["cycles"].preferences
    except Exception: cycles.device = "CPU"; return "CPU"
    for kind in ("METAL", "OPTIX", "CUDA", "HIP", "ONEAPI"):
        try: prefs.compute_device_type = kind
        except Exception: continue
        prefs.get_devices()
        if any(d.type == kind for d in prefs.devices):
            for d in prefs.devices: d.use = (d.type == kind)
            cycles.device = "GPU"; return kind
    cycles.device = "CPU"; return "CPU"
r = scene.render
r.image_settings.file_format = "PNG"; r.image_settings.color_mode = "RGB"; r.image_settings.compression = 30
r.use_motion_blur = os.environ.get("MB", "1") == "1"; r.motion_blur_shutter = 0.5
if SET == "human":
    scene.view_settings.view_transform = "AgX"
    try: scene.view_settings.look = "AgX - Punchy"
    except Exception as e: print("LOOK fail", e)
    scene.view_settings.exposure = float(os.environ.get("EXPO_H", "0.0"))
    r.engine = "CYCLES"; c = scene.cycles; print("cycles device:", use_gpu(c), flush=True)
    c.samples = SPP_H; c.use_adaptive_sampling = True; c.adaptive_threshold = 0.03; c.use_denoising = True; c.denoiser = "OPENIMAGEDENOISE"
    try: c.denoising_use_gpu = True; c.denoising_prefilter = "FAST"
    except Exception as ex: print("DENOISE opt fail", ex)
    c.max_bounces = 6; c.diffuse_bounces = 2; c.glossy_bounces = 3; c.transparent_max_bounces = 16; c.transmission_bounces = 4; c.sample_clamp_indirect = 6.0
    r.use_persistent_data = True
else:
    scene.view_settings.view_transform = "Standard"
    try: scene.view_settings.look = "Medium High Contrast"
    except Exception as e: print("LOOK fail", e)
    scene.view_settings.exposure = float(os.environ.get("EXPO_M", "-0.55"))
    r.engine = "BLENDER_EEVEE"; e = scene.eevee
    e.taa_render_samples = min(SPP_M, 32) if SET == "vessel" else SPP_M; e.use_raytracing = True; e.ray_tracing_method = "SCREEN"
    e.ray_tracing_options.resolution_scale = "1" if SET == "vessel" else "2"; e.ray_tracing_options.trace_max_roughness = 0.5
    e.use_fast_gi = True; e.use_shadows = True; e.shadow_ray_count = 2; e.shadow_step_count = 6
    e.use_bokeh_jittered = True; e.bokeh_overblur = 8.0; e.bokeh_max_size = 200.0
    if SET == "vessel":
        e.volumetric_tile_size = "2"; e.volumetric_samples = 96; e.use_volume_custom_range = True; e.volumetric_start = 0.02; e.volumetric_end = 36.0; e.use_volumetric_shadows = False
    e.motion_blur_steps = int(os.environ.get("MBSTEPS", "1")); e.motion_blur_max = 64
    for m_ in bpy.data.materials:
        try: m_.use_sss_translucency = True
        except Exception: pass
    try:
        g = bpy.data.node_groups.new("Comp", "CompositorNodeTree")
        g.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        rl = g.nodes.new("CompositorNodeRLayers"); rl.scene = scene
        gl = g.nodes.new("CompositorNodeGlare"); gl.inputs["Type"].default_value = "Bloom"
        gl.inputs["Threshold"].default_value = 2.0; gl.inputs["Strength"].default_value = 0.2; gl.inputs["Size"].default_value = 0.55
        g.links.new(rl.outputs["Image"], gl.inputs["Image"]); out = g.nodes.new("NodeGroupOutput"); g.links.new(gl.outputs["Image"], out.inputs[0])
        scene.compositing_node_group = g; r.use_compositing = True
    except Exception as ex: print("COMP FAILED", ex)
print("BUILD done in %.1f s" % (time.time() - _t0), flush=True)

# ============================================================== go
if argv[0] == "still":
    os.makedirs(os.path.dirname(os.path.abspath(argv[2])), exist_ok=True)
    scene.frame_set(FA); r.filepath = os.path.abspath(argv[2]); _t = time.time()
    bpy.ops.render.render(write_still=True)
    print("FRAMETIME %d %.1f" % (FA, time.time() - _t), flush=True)
elif argv[0] == "render":
    _tl = [time.time()]; _ts = time.time()
    def _post(sc, *a):
        print("FRAMETIME %d %.1f" % (sc.frame_current, time.time() - _tl[0]), flush=True); _tl[0] = time.time()
    bpy.app.handlers.render_post.append(_post)
    scene.frame_start, scene.frame_end = FA, FB
    os.makedirs(os.path.abspath(argv[3]), exist_ok=True); r.filepath = os.path.join(os.path.abspath(argv[3]), "f_")
    bpy.ops.render.render(animation=True)
    print("ANIMTIME %s %.1f s for %d frames" % (SN, time.time() - _ts, FB - FA + 1), flush=True)
