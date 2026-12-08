"""film.py -- "Why lost people walk in circles": one ~29 s vertical film, 12 shots, people walking in every shot.

blender -b --factory-startup -P film.py -- shots                      print the shot table (frames come from voice/timing.json)
blender -b --factory-startup -P film.py -- still <frame> <out.png>    one film frame (the shot that owns it is built)
blender -b --factory-startup -P film.py -- render <a> <b> <dir>       frames a..b (inside ONE shot) as f_0001.png
Run through <skill>/scripts/film.sh so only one render uses the GPU (COPYSTYLE_LOCK names the shared lock folder).

People: three Microsoft Rocketbox avatars (MIT) moved by Rocketbox motion clips that tools/bake_clips.py turned into
clips.npz. A clip is put on an avatar by copying each bone's WORLD orientation down the hierarchy; the root moves by the
clip's own extracted root motion, bent along a curvature function kappa(s). The same integration gives the glowing path
line, the footprints and the footstep sound frames, so line, feet and sound are the same motion.
Two sets: forest (weather value sun 0..1: overcast grey fog <-> warm sun with shafts) and field (the experiment + map).
env: PCT (resolution %), SPP (Cycles samples), EXPO, MB=0, NOSHAKE=1, NOTREES=1 (fast pose checks)
"""
import bpy, bmesh, sys, os, math, random, json, time, glob
import numpy as np
from mathutils import Vector, Quaternion, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.abspath(os.environ.get("CINE3D_ASSETS") or os.environ.get("COPYSTYLE_ASSETS") or os.path.join(HERE, "..", "assets", "rocketbox"))
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ["shots"]
FPS, W, H = 30, 720, 1280
PCT = int(os.environ.get("PCT", "100"))
SPP = int(os.environ.get("SPP", "20"))
rad = math.radians
V = Vector

# ============================================================== timing -> shot table
TIMING = json.load(open(os.path.join(HERE, "voice", "timing.json")))
def L(i): return TIMING["lines"][i - 1]["start"]
def Wd(i, k): return TIMING["lines"][i - 1]["words"][k]["start"]
DUR = TIMING["duration"]
NFR = int(DUR * FPS)
_cuts = [("s01", "forest", 0.0),            # Lost people really do walk in circles.
         ("s02", "forest", L(2) - 0.09),    # Picture a hiker, sure he's walking straight.
         ("s03", "forest", L(3) - 0.09),    # Then clouds swallow the sun.
         ("s04", "forest", L(4) - 0.09),    # Later, the same tree again.
         ("s05", "forest", L(5) - 0.09),    # And footprints. His own.
         ("s06", "field", L(6) - 0.09),     # Scientists in Germany tested it.
         ("s07", "field", L(7) - 0.09),     # Blindfolded walkers, told to go straight,
         ("s08", "field", Wd(7, 6) - 0.09), # curled into circles. Some under twenty metres wide.
         ("s09", "field", L(9) - 0.09),     # It's not a shorter leg.
         ("s10", "field", L(10) - 0.09),    # Tiny errors in your sense of straight ahead just pile up.
         ("s11", "forest", L(11) - 0.09),   # With the sun out, walkers held their line.
         ("s12", "forest", L(12) - 0.09)]   # So pick a landmark. The sun was his compass.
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
SHOT = shot_of(int(argv[1])); FA = int(argv[1]); FB = FA if argv[0] in ("still", "check") else int(argv[2])
if FB > SHOT["f1"]: raise SystemExit("render range must stay inside one shot (%s ends at %d)" % (SHOT["name"], SHOT["f1"]))
SN, SET, F0, F1, T_SHOT = SHOT["name"], SHOT["set"], SHOT["f0"], SHOT["f1"], SHOT["T"]
KEY_FRAMES = range(FA - 1, FB + 2)          # one extra each side for motion blur
print("BUILD shot %s set %s frames %d-%d (rendering %d-%d)" % (SN, SET, F0, F1, FA, FB), flush=True)

# ============================================================== easing: the camera language (from heart-film)
def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def lerp(a, b, t): return a + (b - a) * t
def smooth(x):
    x = clamp(x); return x * x * x * (x * (x * 6 - 15) + 10)
def ease(t, a, b): return smooth((t - a) / float(b - a))
def spring(u, tau=0.07, beta=1.25):
    if u <= 0: return 0.0
    a = u / tau
    return 1.0 - math.exp(-a) * (math.cos(beta * a) + math.sin(beta * a) / beta)
def whip(u, tau=0.07, creep=0.18, beta=1.25):
    """whip that settles: most of the distance in the first third (8 % overshoot), then a slow creep to 1 at u=1."""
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
def vlerp(a, b, t): return a + (b - a) * t
def shake(t, seed, amp):
    if os.environ.get("NOSHAKE"): return Vector((0, 0, 0))
    s = seed * 1.713
    return Vector((math.sin(t * 5.1 + s) + 0.6 * math.sin(t * 8.7 + 2.1 * s) + 0.3 * math.sin(t * 13.3 + s * 0.7),
                   math.sin(t * 4.3 + 1.3 * s) + 0.6 * math.sin(t * 9.9 + 0.4 * s),
                   math.sin(t * 5.7 + 2.9 * s) + 0.6 * math.sin(t * 7.9 + 1.7 * s) + 0.3 * math.sin(t * 12.1 + s))) * (amp / 1.9)
def Qz(a): return Quaternion((0, 0, 1), a)
def fwd_of(yaw): return Vector((math.sin(yaw), -math.cos(yaw), 0.0))       # yaw 0 faces -Y
def left_of(yaw): return Vector((math.cos(yaw), math.sin(yaw), 0.0))

# ============================================================== small helpers (from heart-film)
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
    for i, x in zip((1, 2, 3, 4), (a, b, c, d)):
        if isinstance(x, (int, float)): n.inputs[i].default_value = x
        else: links.new(x, n.inputs[i])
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
def mesh_obj(name, verts, faces, smooth_=True, mat=None):
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(v) for v in verts], [], faces); me.update()
    if smooth_:
        for p in me.polygons: p.use_smooth = True
    if mat: me.materials.append(mat)
    return link(bpy.data.objects.new(name, me))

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

# weather: one value 0 (overcast) .. 1 (sun), read by every outdoor material, the world and the lights
WG = bpy.data.node_groups.new("Weather", "ShaderNodeTree")
WG.interface.new_socket("Sun", in_out="OUTPUT", socket_type="NodeSocketFloat")
_wv = WG.nodes.new("ShaderNodeValue"); _wv.name = "sunv"; _wo = WG.nodes.new("NodeGroupOutput"); WG.links.new(_wv.outputs[0], _wo.inputs[0])
def weather(nodes):
    g = nodes.new("ShaderNodeGroup"); g.node_tree = WG; return g.outputs[0]
FOG = dict(near0=5.0, far0=42.0, near1=12.0, far1=110.0, max0=0.93, max1=0.66)
def fog_wrap(nodes, links, shader, amount=1.0):
    """distance haze in the material (no volume): mix toward the haze colour by view distance; overcast = close and grey"""
    sun = weather(nodes); cd = N(nodes, "ShaderNodeCameraData")
    near = maprange(nodes, links, sun, 0, 1, FOG["near0"], FOG["near1"]); far = maprange(nodes, links, sun, 0, 1, FOG["far0"], FOG["far1"])
    n = nodes.new("ShaderNodeMapRange"); n.clamp = True; links.new(cd.outputs["View Distance"], n.inputs[0]); links.new(near, n.inputs[1]); links.new(far, n.inputs[2])
    n.inputs[3].default_value = 0.0; n.inputs[4].default_value = 1.0
    fac = math_node(nodes, links, "MULTIPLY", math_node(nodes, links, "POWER", n.outputs[0], 0.75), maprange(nodes, links, sun, 0, 1, FOG["max0"] * amount, FOG["max1"] * amount))
    col = mixcol(nodes, links, sun, (0.52, 0.57, 0.60, 1), (0.92, 0.80, 0.56, 1))
    em = N(nodes, "ShaderNodeEmission"); links.new(col, em.inputs["Color"]); links.new(maprange(nodes, links, sun, 0, 1, 0.62, 0.95), em.inputs["Strength"])
    mx = N(nodes, "ShaderNodeMixShader"); links.new(fac, mx.inputs[0]); links.new(shader, mx.inputs[1]); links.new(em.outputs[0], mx.inputs[2])
    return mx.outputs[0]
def env_mat(name, c1, c2=None, scale=1.0, rough=0.9, bump=0.0, fog=1.0, detail=6.0, c3=None, scale3=0.2):
    m, nt, nodes, links = new_mat(name)
    out = N(nodes, "ShaderNodeOutputMaterial"); p = N(nodes, "ShaderNodeBsdfPrincipled"); p.inputs["Roughness"].default_value = rough
    if c2:
        tc = N(nodes, "ShaderNodeTexCoord"); nz = N(nodes, "ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = scale; nz.inputs["Detail"].default_value = detail
        links.new(tc.outputs["Object"], nz.inputs["Vector"])
        col = mixcol(nodes, links, maprange(nodes, links, nz.outputs[0], 0.32, 0.68, 0, 1), c1, c2)
        if c3:
            n3 = N(nodes, "ShaderNodeTexNoise"); n3.inputs["Scale"].default_value = scale3; n3.inputs["Detail"].default_value = 3.0; links.new(tc.outputs["Object"], n3.inputs["Vector"])
            col = mixcol(nodes, links, maprange(nodes, links, n3.outputs[0], 0.42, 0.62, 0, 1), col, c3)
        links.new(col, p.inputs["Base Color"])
        if bump:
            b = N(nodes, "ShaderNodeBump"); b.inputs["Strength"].default_value = bump; links.new(nz.outputs[0], b.inputs["Height"]); links.new(b.outputs[0], p.inputs["Normal"])
    else: p.inputs["Base Color"].default_value = c1
    links.new(fog_wrap(nodes, links, p.outputs[0], fog) if fog else p.outputs[0], out.inputs[0]); return m
def glow_mat(name, color, strength, alpha=1.0):
    m, nt, nodes, links = new_mat(name)
    out = N(nodes, "ShaderNodeOutputMaterial"); em = N(nodes, "ShaderNodeEmission")
    em.inputs["Color"].default_value = color; em.inputs["Strength"].default_value = strength
    if alpha < 1.0:
        tr = N(nodes, "ShaderNodeBsdfTransparent"); mx = N(nodes, "ShaderNodeMixShader"); mx.inputs[0].default_value = alpha
        links.new(tr.outputs[0], mx.inputs[1]); links.new(em.outputs[0], mx.inputs[2]); links.new(mx.outputs[0], out.inputs[0])
    else: links.new(em.outputs[0], out.inputs[0])
    return m

# ============================================================== motion clips
CL = np.load(os.path.join(HERE, "clips.npz"))
class Clip:
    def __init__(s, name, loop=False):
        s.name = name; s.q = CL[name + "|q"].astype(np.float64); s.pel = CL[name + "|pel"].astype(np.float64); s.root = CL[name + "|root"].astype(np.float64)
        s.feet = CL[name + "|feet"]; s.names = [str(x) for x in CL[name + "|names"]]; s.idx = {n: i for i, n in enumerate(s.names)}
        s.n = len(s.q); s.loop = loop
        s.stand = 0.919 if name.startswith("f_") else 0.895          # pelvis height of the clip's own skeleton
        s.ank = float(min(s.feet[:, 0, 2].min(), s.feet[:, 2, 2].min()))
        for i in range(1, s.n):                                       # keep quaternion signs continuous along time
            d = (s.q[i] * s.q[i - 1]).sum(axis=1) < 0; s.q[i][d] *= -1
    def _ij(s, t):
        if s.loop: t = t % (s.n - 1)
        t = clamp(t, 0.0, s.n - 1.0); i = min(int(t), s.n - 2); return i, i + 1, t - i
    def sample(s, t):
        i, j, u = s._ij(t)
        q = s.q[i] * (1 - u) + s.q[j] * u
        return q, s.pel[i] * (1 - u) + s.pel[j] * u
    def root_at(s, t):
        cyc = math.floor(t / (s.n - 1)) if s.loop else 0
        i, j, u = s._ij(t)
        return s.root[i] * (1 - u) + s.root[j] * u + s.root[-1] * cyc
    def root_delta(s, ta, tb):
        """root motion between clip times ta and tb, in the character's own frame: (dx, dy, dyaw)"""
        a = s.root_at(ta); b = s.root_at(tb); c, sn = math.cos(-a[2]), math.sin(-a[2]); dx, dy = b[0] - a[0], b[1] - a[1]
        return np.array((c * dx - sn * dy, sn * dx + c * dy, b[2] - a[2]))
_CLIPS = {}
def clip(name, loop=False):
    if name not in _CLIPS: _CLIPS[name] = Clip(name, loop)
    return _CLIPS[name]

def seg_state(segs, tl):
    k = 0
    for i, sg in enumerate(segs):
        if sg["at"] <= tl: k = i
    cur = segs[k]; r = cur.get("rate", 1.0); ct = cur.get("t0", 0.0) + (tl - cur["at"]) * FPS * r
    xf = cur.get("xf", 0.3)
    if k > 0 and tl - cur["at"] < xf:
        pv = segs[k - 1]; rp = pv.get("rate", 1.0); pt = pv.get("t0", 0.0) + (tl - pv["at"]) * FPS * rp; w = smooth((tl - cur["at"]) / xf)
        return [(pv, pt, rp, 1 - w), (cur, ct, r, w)]
    return [(cur, ct, r, 1.0)]

class Track:
    """what one person does in this shot: per frame the blended clip pose, the pelvis offset and the root (x, y, yaw)"""
    def __init__(s, segs, init, pre=0, kappa=None, mult=None, hs=1.0, ank=0.102):
        s.fa = F0 - 1 - pre; s.fb = F1 + 1; s.Q = []; s.pel = []; s.root = []; s.dist = []; s.poly = []; s.mult = []
        x, y, yaw = init; dist = 0.0; s.poly.append((x, y, 0.0, s.fa))
        for f in range(s.fa, s.fb + 1):
            tl = (f - F0) / FPS; st = seg_state(segs, tl)
            m = mult(tl) if mult else 1.0
            if f > s.fa:
                d = np.zeros(3)
                for sg, ct, r, w in st: d += w * clip(sg["clip"], sg.get("loop", False)).root_delta(ct - r, ct)
                nsub = max(1, int(math.ceil(m)))
                for _ in range(nsub):
                    dx, dy = d[0] * hs * m / nsub, d[1] * hs * m / nsub; step = math.hypot(dx, dy)
                    yaw += d[2] / nsub + (kappa(dist) * step if kappa else 0.0)
                    c, sn = math.cos(yaw), math.sin(yaw); x += c * dx - sn * dy; y += sn * dx + c * dy; dist += step
                    s.poly.append((x, y, dist, f))
            q = None; pel = np.zeros(3)
            for sg, ct, r, w in st:
                c_ = clip(sg["clip"], sg.get("loop", False)); qq, pp = c_.sample(ct)
                pp = np.array((pp[0] * hs, pp[1] * hs, ank + (pp[2] - c_.ank) * hs))
                if q is None: q = qq * w; qref = qq
                else:
                    sgn = np.where((qq * qref).sum(axis=1) < 0, -1.0, 1.0)[:, None]; q = q + qq * sgn * w
                pel += pp * w
            s.Q.append(q); s.pel.append(pel); s.root.append((x, y, yaw)); s.dist.append(dist); s.mult.append(m)
        s.root = np.array(s.root); s.names = clip(segs[0]["clip"]).names
    def _i(s, tl):
        t = clamp(F0 + tl * FPS - s.fa, 0.0, len(s.root) - 1.0); i = min(int(t), len(s.root) - 2); return i, t - i
    def pos(s, tl, z=0.0):
        i, u = s._i(tl); r = s.root[i] * (1 - u) + s.root[i + 1] * u; return Vector((r[0], r[1], z))
    def yaw(s, tl):
        i, u = s._i(tl); return float(s.root[i][2] * (1 - u) + s.root[i + 1][2] * u)
    def fwd(s, tl): return fwd_of(s.yaw(tl))
    def left(s, tl): return left_of(s.yaw(tl))
    def at(s, tl, f=0.0, l=0.0, z=0.0):
        """a point in the walker's own frame: f metres ahead, l metres to the left, z up"""
        return s.pos(tl, z) + s.fwd(tl) * f + s.left(tl) * l

# ============================================================== avatars
def skin_mats(folder, prefix, tint=None, sat=1.0, val=1.0):
    def img(name, cs):
        im = bpy.data.images.load(os.path.join(folder, "Textures", name), check_existing=True); im.colorspace_settings.name = cs; im.alpha_mode = "CHANNEL_PACKED"; return im
    def build(kind):
        m, nt, nodes, links = new_mat("rb_%s_%s" % (prefix, kind))
        out = N(nodes, "ShaderNodeOutputMaterial"); p = N(nodes, "ShaderNodeBsdfPrincipled"); p.subsurface_method = "RANDOM_WALK_SKIN"
        uv = N(nodes, "ShaderNodeUVMap")
        tcl = N(nodes, "ShaderNodeTexImage", image=img("%s_%s_color.tga" % (prefix, kind), "sRGB"))
        tn = N(nodes, "ShaderNodeTexImage", image=img("%s_%s_normal.tga" % (prefix, kind), "Non-Color"))
        ts = N(nodes, "ShaderNodeTexImage", image=img("%s_%s_specular.tga" % (prefix, kind), "Non-Color"))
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
        hs_ = N(nodes, "ShaderNodeHueSaturation"); links.new(tcl.outputs[0], hs_.inputs["Color"])
        hs_.inputs["Saturation"].default_value = 1.18 if kind == "head" else 1.0; hs_.inputs["Value"].default_value = 0.96 if kind == "head" else 1.06
        col = hs_.outputs[0]
        if kind == "body" and (tint or sat != 1.0 or val != 1.0):       # clothes only: the skin mask keeps hands and neck
            h2 = N(nodes, "ShaderNodeHueSaturation"); links.new(col, h2.inputs["Color"]); h2.inputs["Saturation"].default_value = sat; h2.inputs["Value"].default_value = val
            c2 = mixcol(nodes, links, 1.0, h2.outputs[0], tuple(tint) + (1,), "MULTIPLY") if tint else h2.outputs[0]
            col = mixcol(nodes, links, maprange(nodes, links, math_node(nodes, links, "SUBTRACT", sep.outputs[0], sep.outputs[1]), 0.15, 0.24, 1.0, 0.0), col, c2)
        links.new(col, p.inputs["Base Color"]); links.new(math_node(nodes, links, "MULTIPLY", skin, 0.8), p.inputs["Subsurface Weight"])
        p.inputs["Subsurface Radius"].default_value = (1.0, 0.28, 0.14); p.inputs["Subsurface Scale"].default_value = 0.008; p.inputs["Subsurface IOR"].default_value = 1.4
        r_skin = maprange(nodes, links, ts.outputs[0], 0.0, 0.6, 0.52, 0.36)
        mixr = N(nodes, "ShaderNodeMix"); mixr.data_type = "FLOAT"; links.new(skin, mixr.inputs[0]); mixr.inputs[2].default_value = 0.86; links.new(r_skin, mixr.inputs[3])
        rough = mixr.outputs[0]
        if eye is not None:
            mixe = N(nodes, "ShaderNodeMix"); mixe.data_type = "FLOAT"; links.new(eye, mixe.inputs[0]); links.new(rough, mixe.inputs[2]); mixe.inputs[3].default_value = 0.04
            rough = mixe.outputs[0]; links.new(eye, p.inputs["Coat Weight"]); p.inputs["Coat Roughness"].default_value = 0.02
        links.new(rough, p.inputs["Roughness"])
        links.new(math_node(nodes, links, "MULTIPLY", math_node(nodes, links, "SUBTRACT", 1.0, skin), 0.35 if kind == "body" else 0.0), p.inputs["Sheen Weight"])
        nm = N(nodes, "ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = 0.55; links.new(tn.outputs[0], nm.inputs["Color"]); links.new(nm.outputs[0], p.inputs["Normal"])
        links.new(p.outputs[0], out.inputs[0]); return m
    def hair():
        m, nt, nodes, links = new_mat("rb_%s_hair" % prefix)
        out = N(nodes, "ShaderNodeOutputMaterial"); p = N(nodes, "ShaderNodeBsdfPrincipled")
        t_ = N(nodes, "ShaderNodeTexImage", image=img("%s_opacity_color.tga" % prefix, "sRGB"))
        hs_ = N(nodes, "ShaderNodeHueSaturation"); links.new(t_.outputs[0], hs_.inputs["Color"]); hs_.inputs["Value"].default_value = 1.15
        links.new(hs_.outputs[0], p.inputs["Base Color"]); links.new(maprange(nodes, links, t_.outputs["Alpha"], 0.08, 0.75, 0.0, 1.0), p.inputs["Alpha"])
        p.inputs["Roughness"].default_value = 0.42; p.inputs["Specular IOR Level"].default_value = 0.35
        links.new(p.outputs[0], out.inputs[0]); return m
    return build, hair

class Actor:
    def __init__(s, avatar, tint=None, sat=1.0, val=1.0):
        folder = os.path.join(ASSETS, avatar)
        fbx = os.path.join(folder, "Export", avatar + "_facial.fbx")
        if not os.path.exists(fbx): raise SystemExit("avatar not found: " + fbx)
        before = set(bpy.data.objects); acts = set(bpy.data.actions)
        bpy.ops.import_scene.fbx(filepath=fbx)
        new = [o for o in bpy.data.objects if o not in before]
        s.arm = arm = next(o for o in new if o.type == "ARMATURE"); s.body = body = next(o for o in new if o.type == "MESH")
        for o in new: o.animation_data_clear()
        for a in list(bpy.data.actions):
            if a not in acts: bpy.data.actions.remove(a)
        prefix = os.path.basename(glob.glob(os.path.join(folder, "Textures", "*_body_color.tga"))[0]).split("_")[0]
        build, hair = skin_mats(folder, prefix, tint, sat, val)
        for slot in body.material_slots:
            nm_ = slot.material.name
            slot.material = hair() if "opacity" in nm_ else build("head" if "head" in nm_ else "body")
        sub = body.modifiers.new("Subsurf", "SUBSURF"); sub.levels = 0; sub.render_levels = 1
        for p in body.data.polygons: p.use_smooth = True
        bpy.context.view_layer.update()
        bones = arm.data.bones
        s.M0 = arm.matrix_world.copy(); s.z0 = arm.rotation_euler.z; A0 = s.M0.to_quaternion()
        s.GR = {b.name: (A0 @ b.matrix_local.to_quaternion()) for b in bones}
        s.HR = {b.name: (s.M0 @ b.head_local) for b in bones}
        s.PAR = {b.name: (b.parent.name if b.parent else None) for b in bones}
        s.ORDER = []
        def _walk(b):
            s.ORDER.append(b.name)
            for c in b.children: _walk(c)
        for b in bones:
            if b.parent is None: _walk(b)
        s.ank = s.HR["Bip01 L Foot"].z; s.pelvis_h = s.HR["Bip01 Pelvis"].z
        s.female = avatar.startswith("Female"); s.hs = (s.pelvis_h - s.ank) / ((0.919 if s.female else 0.895) - 0.102)
        s.t0 = s.M0.translation.copy()
        for bn in s.ORDER: arm.pose.bones[bn].rotation_mode = "QUATERNION"
        s.keys = body.data.shape_keys.key_blocks if body.data.shape_keys else {}
        s.extra = None; s.track = None; s.prev = {}
        print("ACTOR %s pelvis %.3f ankle %.3f hs %.3f" % (avatar, s.pelvis_h, s.ank, s.hs), flush=True)
    def rest_dir(s, a, b): return (s.HR[b] - s.HR[a]).normalized()
    def solve(s, i, extra=None, only=None):
        """pose index i of the track -> rotation deltas E (heading-0 world) and bone head positions P (heading-0 world)"""
        tr = s.track; Qn = tr.Q[i]; idx = clip(tr_first(tr)).idx
        E, Ec, P = {}, {}, {}
        for bn in (only or s.ORDER):
            par = s.PAR[bn]; ci = idx.get(bn)
            if ci is not None:
                qq = Qn[ci]; G = Quaternion((qq[0], qq[1], qq[2], qq[3])); G.normalize(); ec = G @ s.GR[bn].inverted()
            else: ec = Ec[par]
            if par is None: eb = ec; P[bn] = Vector(tr.pel[i])
            else:
                eb = E[par] @ (Ec[par].inverted() @ ec); P[bn] = P[par] + E[par] @ (s.HR[bn] - s.HR[par])
            Ec[bn] = ec
            if extra and bn in extra: eb = extra[bn](eb, P[bn])
            E[bn] = eb
        return E, P
    def world(s, i, p):
        x, y, yaw = s.track.root[i]; return Vector((x, y, 0)) + Qz(yaw) @ p
    def apply(s, f):
        tr = s.track; i = f - tr.fa
        ex = s.extra((f - F0) / FPS) if s.extra else None
        E, P = s.solve(i, ex)
        for bn in s.ORDER:
            par = s.PAR[bn]; GR = s.GR[bn]
            q = GR.inverted() @ (E[par].inverted() @ E[bn] if par else E[bn]) @ GR
            if bn in s.prev and s.prev[bn].dot(q) < 0: q = -q
            s.prev[bn] = q.copy(); pb = s.arm.pose.bones[bn]; pb.rotation_quaternion = q; pb.keyframe_insert("rotation_quaternion", frame=f)
        x, y, yaw = tr.root[i]
        s.arm.location = Vector((x, y, 0)) + Qz(yaw) @ (s.t0 + P["Bip01 Pelvis"] - s.HR["Bip01 Pelvis"]); s.arm.rotation_euler.z = s.z0 + yaw
        s.arm.keyframe_insert("location", frame=f); s.arm.keyframe_insert("rotation_euler", frame=f)
    LEGS = ["Bip01 Pelvis", "Bip01 Spine", "Bip01 L Thigh", "Bip01 L Calf", "Bip01 L Foot", "Bip01 L Toe0", "Bip01 R Thigh", "Bip01 R Calf", "Bip01 R Foot", "Bip01 R Toe0"]
    def plants(s, f_from=None):
        """frames where a foot lands: [(frame, 'L'|'R', world xy of the sole centre, yaw of the foot)]"""
        tr = s.track; out = []; on = {"L": True, "R": True}; f_from = max(tr.fa, f_from if f_from is not None else tr.fa)
        for f in range(f_from, tr.fb + 1):
            i = f - tr.fa
            if tr.mult[i] > 1.5: continue
            E, P = s.solve(i, None, s.LEGS)
            for sd in "LR":
                a = s.world(i, P["Bip01 %s Foot" % sd]); b = s.world(i, P["Bip01 %s Toe0" % sd])
                down = a.z < s.ank + 0.035 and b.z < 0.035
                if down and not on[sd] and f > f_from:
                    d = (b - a); out.append((f, sd, (a.x + 0.42 * d.x, a.y + 0.42 * d.y), math.atan2(d.x, -d.y)))
                on[sd] = down
        return out
def tr_first(tr): return TR_CLIP0[id(tr)]
TR_CLIP0 = {}
def make_track(actor, segs, init, pre=0, kappa=None, mult=None):
    tr = Track(segs, init, pre, kappa, mult, actor.hs, actor.ank); TR_CLIP0[id(tr)] = segs[0]["clip"]; actor.track = tr; return tr

# pose layers: functions (E, P) -> E in the heading-0 world (the character faces -Y, left is +X, up is +Z)
def turn(axis, deg):
    q = Quaternion(axis, rad(deg)); return lambda E, P: q @ E
def aim_layer(rest_dir, target_dir, w):
    def fn(E, P):
        cur = E @ rest_dir; return Quaternion().slerp(cur.rotation_difference(target_dir.normalized()), w) @ E
    return fn
AX_L, AX_F, AX_U = Vector((1, 0, 0)), Vector((0, -1, 0)), Vector((0, 0, 1))
def head_look(yaw_deg, pitch_deg, share=0.45):
    """turn the head (and the neck a little): yaw + = to his left, pitch + = down"""
    return {"Bip01 Neck": (lambda E, P: Qz(rad(yaw_deg * share)) @ Quaternion(AX_L, rad(pitch_deg * share)) @ E),
            "Bip01 Head": (lambda E, P: Qz(rad(yaw_deg * (1 - share))) @ Quaternion(AX_L, rad(pitch_deg * (1 - share))) @ E)}
def point_arm(actor, side, direction, w, bend=0.12):
    """raise one arm so the forearm and hand point along `direction` (heading-0 world), weight w"""
    P_ = "Bip01 %s " % side; d = direction.normalized(); up_d = (d + Vector((0, 0, -bend)) + (AX_L if side == "L" else -AX_L) * 0.10).normalized()
    ex = {P_ + "UpperArm": aim_layer(actor.rest_dir(P_ + "UpperArm", P_ + "Forearm"), up_d, w),
          P_ + "Forearm": aim_layer(actor.rest_dir(P_ + "Forearm", P_ + "Hand"), d, w),
          P_ + "Hand": aim_layer(actor.rest_dir(P_ + "Hand", P_ + "Finger2"), d, w)}
    return ex

# ============================================================== props that ride on a person
def blindfold(actor, color=(0.42, 0.025, 0.03, 1)):
    """a cloth band fitted round the head at eye height (from the rest mesh), with two knot tails; parented to the head bone"""
    arm, body = actor.arm, actor.body; me = body.data
    ez = 0.5 * (actor.HR["Bip01 LEye"].z + actor.HR["Bip01 REye"].z) if "Bip01 LEye" in actor.HR else actor.HR["Bip01 Head"].z + 0.09
    Mb = body.matrix_world; pts = [Mb @ v.co for v in me.vertices]
    ring = [p for p in pts if abs(p.z - ez) < 0.03]
    cx = sum(p.x for p in ring) / len(ring); cy = sum(p.y for p in ring) / len(ring)
    NA = 40; rr = [0.0] * NA
    for p in ring:
        if (p.x - cx) ** 2 + (p.y - cy) ** 2 > 0.14 ** 2: continue
        k = int((math.atan2(p.y - cy, p.x - cx) + math.pi) / (2 * math.pi) * NA) % NA
        rr[k] = max(rr[k], math.hypot(p.x - cx, p.y - cy))
    mean = sum(r for r in rr if r > 0) / max(1, sum(1 for r in rr if r > 0))
    rr = [r if r > 0 else mean for r in rr]
    rr = [max(rr[k], 0.5 * (rr[k - 1] + rr[(k + 1) % NA])) + 0.007 for k in range(NA)]
    verts, faces = [], []
    for k in range(NA):
        a = -math.pi + (k + 0.5) / NA * 2 * math.pi
        for dz, bulge in ((-0.030, 0.0), (0.0, 0.003), (0.030, 0.0)):
            verts.append((cx + (rr[k] + bulge) * math.cos(a), cy + (rr[k] + bulge) * math.sin(a), ez + dz))
    for k in range(NA):
        a = k * 3; b = ((k + 1) % NA) * 3
        faces += [(a, b, b + 1, a + 1), (a + 1, b + 1, b + 2, a + 2)]
    n0 = len(verts); back = cy + max(rr) * 0.98                       # knot tails at the back of the head (+Y)
    for sx in (-1, 1):
        base = len(verts)
        for j in range(5):
            u = j / 4.0
            for wdt in (-0.016, 0.016):
                verts.append((cx + sx * (0.012 + 0.05 * u) + wdt * 0.8, back + 0.012 + 0.03 * math.sin(u * 2.2), ez + wdt * 0.5 - 0.13 * u ** 1.3))
        for j in range(4): faces.append((base + 2 * j, base + 2 * j + 1, base + 2 * j + 3, base + 2 * j + 2))
    m, nt, nodes, links = new_mat("blindfold"); out = N(nodes, "ShaderNodeOutputMaterial"); p = N(nodes, "ShaderNodeBsdfPrincipled")
    p.inputs["Base Color"].default_value = color; p.inputs["Roughness"].default_value = 0.85; p.inputs["Sheen Weight"].default_value = 0.6; links.new(p.outputs[0], out.inputs[0])
    ob = mesh_obj("blindfold", verts, faces, True, m)
    sol = ob.modifiers.new("solid", "SOLIDIFY"); sol.thickness = 0.004; sol.offset = 1.0
    ob.parent = arm; ob.parent_type = "BONE"; ob.parent_bone = "Bip01 Head"; bpy.context.view_layer.update(); ob.matrix_world = Matrix.Identity(4)
    return ob
def hand_prop(actor, side, size, color, offset=(0.0, 0.09, 0.0), name="prop", paper=False):
    """a flat box in a hand: built on the rest pose (long side along the fingers), parented to the hand bone"""
    P_ = "Bip01 %s " % side; h = actor.HR[P_ + "Hand"]; d = actor.rest_dir(P_ + "Hand", P_ + "Finger2")
    n = (actor.HR[P_ + "Finger1"] - h).cross(actor.HR[P_ + "Finger4"] - h).normalized()
    if n.z > 0: n = -n                                                # palm side
    sdir = d.cross(n).normalized()
    c = h + d * offset[1] + n * (offset[2] + size[2] * 0.5 + 0.012) + sdir * offset[0]
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts: v.co = c + sdir * (v.co.x * size[0]) + d * (v.co.y * size[1]) + n * (v.co.z * size[2])
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    m, nt, nodes, links = new_mat(name); out = N(nodes, "ShaderNodeOutputMaterial"); p = N(nodes, "ShaderNodeBsdfPrincipled")
    p.inputs["Base Color"].default_value = color; p.inputs["Roughness"].default_value = 0.6; links.new(p.outputs[0], out.inputs[0]); me.materials.append(m)
    ob = link(bpy.data.objects.new(name, me))
    if paper:
        bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts: v.co = c - n * (size[2] * 0.5 + 0.002) * (1 if True else 0) + sdir * (v.co.x * size[0] * 0.88) + d * (v.co.y * size[1] * 0.86 - 0.01) + n * (v.co.z * 0.002) - n * 0.0
        me2 = bpy.data.meshes.new(name + "_paper"); bm.to_mesh(me2); bm.free()
        m2, nt, nodes, links = new_mat(name + "_paper"); out = N(nodes, "ShaderNodeOutputMaterial"); p = N(nodes, "ShaderNodeBsdfPrincipled")
        p.inputs["Base Color"].default_value = (0.92, 0.92, 0.88, 1); p.inputs["Roughness"].default_value = 0.7; links.new(p.outputs[0], out.inputs[0]); me2.materials.append(m2)
        o2 = link(bpy.data.objects.new(name + "_paper", me2)); o2.parent = ob
    ob.parent = actor.arm; ob.parent_type = "BONE"; ob.parent_bone = P_ + "Hand"; bpy.context.view_layer.update(); ob.matrix_world = Matrix.Identity(4)
    return ob

# ============================================================== path line, footprints (driven by the tracks)
def ribbon(name, poly, width, color, strength, z=0.03, reveal=True, s_from=None):
    """a flat strip along a walked path. Attribute s = distance walked; the object property `head` (keyed) reveals it."""
    pts = [p for p in poly if s_from is None or p[2] >= s_from]
    if len(pts) < 2: return None
    keep = [pts[0]]
    for p in pts[1:]:
        if math.hypot(p[0] - keep[-1][0], p[1] - keep[-1][1]) > 0.06: keep.append(p)
    pts = keep; verts, faces, ss = [], [], []
    for i, p in enumerate(pts):
        a = pts[max(0, i - 1)]; b = pts[min(len(pts) - 1, i + 1)]; t = Vector((b[0] - a[0], b[1] - a[1], 0)); t = t.normalized() if t.length > 1e-6 else Vector((0, -1, 0))
        nrm = Vector((-t.y, t.x, 0)) * (width * 0.5)
        verts += [(p[0] + nrm.x, p[1] + nrm.y, z + 0.0004 * (i % 50)), (p[0] - nrm.x, p[1] - nrm.y, z + 0.0004 * (i % 50))]; ss += [p[2], p[2]]
        if i: faces.append((2 * i - 2, 2 * i - 1, 2 * i + 1, 2 * i))
    m, nt, nodes, links = new_mat(name); out = N(nodes, "ShaderNodeOutputMaterial")
    em = N(nodes, "ShaderNodeEmission"); em.inputs["Color"].default_value = color; em.inputs["Strength"].default_value = strength
    tr = N(nodes, "ShaderNodeBsdfTransparent"); mx = N(nodes, "ShaderNodeMixShader")
    a1 = N(nodes, "ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name="s"); a2 = N(nodes, "ShaderNodeAttribute", attribute_type="OBJECT", attribute_name="head")
    a3 = N(nodes, "ShaderNodeAttribute", attribute_type="OBJECT", attribute_name="gain")
    links.new(math_node(nodes, links, "MULTIPLY", a3.outputs["Fac"], strength), em.inputs["Strength"])
    links.new(math_node(nodes, links, "MULTIPLY", math_node(nodes, links, "LESS_THAN", a1.outputs["Fac"], a2.outputs["Fac"]), math_node(nodes, links, "MULTIPLY", a3.outputs["Fac"], 4.0, clamp_=True)), mx.inputs[0]); links.new(tr.outputs[0], mx.inputs[1]); links.new(em.outputs[0], mx.inputs[2])
    links.new(mx.outputs[0], out.inputs[0])
    ob = mesh_obj(name, verts, faces, False, m); at = ob.data.attributes.new("s", "FLOAT", "POINT")
    for i, v in enumerate(ss): at.data[i].value = v
    ob.visible_shadow = False; ob["head"] = 1e9; ob["gain"] = 1.0
    return ob
def key_ribbon(ob, track, lead=0.0):
    for f in KEY_FRAMES:
        ob["head"] = track.dist[clamp(f - track.fa, 0, len(track.dist) - 1).__int__()] + lead; ob.keyframe_insert('["head"]', frame=f)
_SOLE = None
def sole_mesh():
    global _SOLE
    if _SOLE: return _SOLE
    verts = [(0, 0, 0)]; n = 20
    for k in range(n):
        a = 2 * math.pi * k / n; y = math.cos(a); x = math.sin(a)
        wdt = 0.050 if y > 0.1 else (0.036 if y > -0.45 else 0.041)       # ball, waist, heel
        verts.append((x * wdt, -y * 0.145, 0))
    faces = [(0, 1 + k, 1 + (k + 1) % n) for k in range(n)]
    me = bpy.data.meshes.new("sole"); me.from_pydata(verts, [], faces); me.update(); _SOLE = me; return me
def footprints(plants, mat, f_show_from=None):
    """one dark sole mark per foot plant, appearing two frames after the foot lands"""
    obs = []
    for (f, sd, xy, yaw) in plants:
        ob = link(bpy.data.objects.new("print", sole_mesh())); ob.location = (xy[0], xy[1], 0.006 + 0.0002 * (len(obs) % 7)); ob.rotation_euler.z = yaw
        if not ob.data.materials: ob.data.materials.append(mat)
        ob.visible_shadow = False
        if f + 2 >= FA - 1:
            for ff in KEY_FRAMES:
                sc = 1.0 if ff >= f + 2 else 0.0; ob.scale = (sc, sc, sc); ob.keyframe_insert("scale", frame=ff)
        obs.append(ob)
    return obs
def print_mat(name, color=(0.030, 0.022, 0.016, 1)):
    m, nt, nodes, links = new_mat(name); out = N(nodes, "ShaderNodeOutputMaterial"); p = N(nodes, "ShaderNodeBsdfPrincipled")
    p.inputs["Base Color"].default_value = color; p.inputs["Roughness"].default_value = 0.7
    tc = N(nodes, "ShaderNodeTexCoord"); gr = N(nodes, "ShaderNodeTexGradient"); gr.gradient_type = "SPHERICAL"; mp = N(nodes, "ShaderNodeMapping"); mp.inputs["Scale"].default_value = (9.0, 3.4, 0.0)
    links.new(tc.outputs["Object"], mp.inputs["Vector"]); links.new(mp.outputs[0], gr.inputs["Vector"])
    tr = N(nodes, "ShaderNodeBsdfTransparent"); mx = N(nodes, "ShaderNodeMixShader")
    links.new(maprange(nodes, links, gr.outputs["Fac"], 0.0, 0.45, 0.0, 0.93, True), mx.inputs[0]); links.new(tr.outputs[0], mx.inputs[1]); links.new(p.outputs[0], mx.inputs[2]); links.new(mx.outputs[0], out.inputs[0])
    return m
def trail_of_prints(x0, y0, yaw, kappa, n, mat, stride=0.72, halfw=0.09, scale=1.0):
    """an OLD trail of footprints along an arc (his earlier lap): same sole marks, placed by stepping"""
    x, y = x0, y0
    for k in range(n):
        sd = 1 if k % 2 else -1; lf = left_of(yaw)
        ob = link(bpy.data.objects.new("oldprint", sole_mesh())); ob.location = (x + lf.x * halfw * sd, y + lf.y * halfw * sd, 0.005); ob.rotation_euler.z = yaw + sd * rad(-7); ob.scale = (scale, scale, 1)
        ob.data = ob.data.copy(); ob.data.materials.clear(); ob.data.materials.append(mat)
        ob.visible_shadow = False
        fw = fwd_of(yaw); x += fw.x * stride; y += fw.y * stride; yaw += kappa * stride

# ============================================================== SET pieces: trees, ferns, rocks
def pine_mesh(seed, bark, needles):
    rng = random.Random(seed); verts, faces, mats = [], [], []
    def ring(z, r, n, jit=0.0, drop=0.0):
        base = len(verts)
        for k in range(n):
            a = 2 * math.pi * k / n; rr = r * (1 + rng.uniform(-jit, jit)); verts.append((rr * math.cos(a), rr * math.sin(a), z - rng.uniform(0, drop)))
        return base
    n = 8; a = ring(0.0, 0.034, n); b = ring(0.45, 0.024, n); c = ring(1.0, 0.004, n)
    for k in range(n):
        faces.append((a + k, a + (k + 1) % n, b + (k + 1) % n, b + k)); mats.append(0)
        faces.append((b + k, b + (k + 1) % n, c + (k + 1) % n, c + k)); mats.append(0)
    for st in range(5):                                               # dead branch stubs on the bare lower trunk
        z = rng.uniform(0.16, 0.40); ang = rng.uniform(0, 6.28); ln = rng.uniform(0.04, 0.10); base = len(verts)
        dx, dy = math.cos(ang), math.sin(ang)
        verts += [(dx * 0.02, dy * 0.02, z - 0.006), (dx * 0.02, dy * 0.02, z + 0.006), (dx * (0.02 + ln), dy * (0.02 + ln), z + 0.012 - 0.03 * ln)]
        faces.append((base, base + 1, base + 2)); mats.append(0)
    layers = 15; z0 = rng.uniform(0.36, 0.46)
    for i in range(layers):
        u = i / (layers - 1.0); zb = lerp(z0, 0.95, u); r = lerp(0.160, 0.022, u ** 0.8) * rng.uniform(0.80, 1.15); hgt = lerp(0.13, 0.07, u)
        m_ = 16; base = len(verts); ph = rng.uniform(0, 6.28)
        for k in range(m_):                                           # a whorl of branches: long drooping tips, short gaps between
            a_ = ph + 2 * math.pi * k / m_; tipk = k % 2 == 0; rr = r * (rng.uniform(0.80, 1.25) if tipk else rng.uniform(0.30, 0.50))
            verts.append((rr * math.cos(a_), rr * math.sin(a_), zb - (rng.uniform(0.020, 0.050) if tipk else -0.012)))
        tip = len(verts); verts.append((rng.uniform(-0.006, 0.006), rng.uniform(-0.006, 0.006), zb + hgt))
        under = len(verts); verts.append((0, 0, zb + 0.012))
        for k in range(m_):
            faces.append((base + k, base + (k + 1) % m_, tip)); mats.append(1)
            faces.append((base + (k + 1) % m_, base + k, under)); mats.append(1)
    me = bpy.data.meshes.new("pine%d" % seed); me.from_pydata(verts, [], faces); me.update()
    me.materials.append(bark); me.materials.append(needles)
    for p, mi in zip(me.polygons, mats): p.material_index = mi; p.use_smooth = mi == 0
    return me
def fern_mesh(seed, mat):
    rng = random.Random(seed); verts, faces = [], []
    for fr in range(9):
        ang = fr / 9.0 * 2 * math.pi + rng.uniform(-0.3, 0.3); ln = rng.uniform(0.45, 0.80); lift = rng.uniform(0.35, 0.62); base = len(verts); S_ = 6
        dx, dy = math.cos(ang), math.sin(ang)
        for j in range(S_ + 1):
            u = j / S_; r = ln * u; z = lift * math.sin(u * 2.2) * 0.9 * ln + 0.02; wdt = 0.11 * math.sin(math.pi * (0.12 + 0.88 * u)) ** 0.8 * (1.05 - 0.4 * u)
            verts += [(dx * r - dy * wdt, dy * r + dx * wdt, z - 0.03), (dx * r, dy * r, z), (dx * r + dy * wdt, dy * r - dx * wdt, z - 0.03)]
        for j in range(S_):
            a = base + 3 * j; faces += [(a, a + 1, a + 4, a + 3), (a + 1, a + 2, a + 5, a + 4)]
    me = bpy.data.meshes.new("fern%d" % seed); me.from_pydata(verts, [], faces); me.update(); me.materials.append(mat)
    for p in me.polygons: p.use_smooth = True
    return me
def rock_mesh(seed, mat):
    rng = random.Random(seed); bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0); ph = [rng.uniform(0, 6.28) for _ in range(5)]
    for v in bm.verts:
        c_ = v.co; v.co = c_ * (1.0 + 0.22 * math.sin(2.3 * c_.x + ph[0]) * math.sin(2.9 * c_.y + ph[1]) + 0.14 * math.sin(4.1 * c_.z + ph[2])); v.co.z *= 0.6
    me = bpy.data.meshes.new("rock%d" % seed); bm.to_mesh(me); bm.free(); me.materials.append(mat)
    for p in me.polygons: p.use_smooth = True
    return me
def seg_dist(p, a, b):
    ab = (b[0] - a[0], b[1] - a[1]); ap = (p[0] - a[0], p[1] - a[1]); d = ab[0] * ab[0] + ab[1] * ab[1]
    t = 0.0 if d < 1e-9 else clamp((ap[0] * ab[0] + ap[1] * ab[1]) / d)
    return math.hypot(ap[0] - t * ab[0], ap[1] - t * ab[1])

def build_forest(centre, lanes, sights, discs, sun_az, landmark=None, n_trees=430, radius=70.0, gap=None):
    """pines scattered round `centre`, kept off the walked lanes (points, clearance), the camera sightlines
    (segments, clearance) and the discs (x, y, r). Ferns, rocks, logs near the action. Returns the fixed objects."""
    rng = random.Random(11)
    bark = env_mat("bark", (0.085, 0.060, 0.045, 1), (0.16, 0.12, 0.09, 1), 14.0, 0.95, 0.5, detail=8.0)
    needles = env_mat("needles", (0.018, 0.060, 0.026, 1), (0.050, 0.115, 0.040, 1), 2.2, 0.75, 0.3)
    fernm = env_mat("fern", (0.030, 0.105, 0.022, 1), (0.085, 0.20, 0.04, 1), 5.0, 0.6, 0.0)
    rockm = env_mat("rock", (0.16, 0.16, 0.15, 1), (0.07, 0.10, 0.06, 1), 2.0, 0.9, 0.6)
    ground = env_mat("floor", (0.085, 0.060, 0.038, 1), (0.13, 0.095, 0.055, 1), 3.5, 0.92, 0.45, c3=(0.05, 0.12, 0.035, 1), scale3=0.35)
    bpy.ops.mesh.primitive_plane_add(size=900, location=(centre[0], centre[1], 0)); bpy.context.active_object.data.materials.append(ground)
    if os.environ.get("NOTREES"): return
    def blocked(x, y, r_tree):
        for (px, py, cl) in lanes:
            if (x - px) ** 2 + (y - py) ** 2 < (cl + r_tree) ** 2: return True
        for (a, b, cl) in sights:
            if seg_dist((x, y), a, b) < cl + r_tree: return True
        for (dx, dy, dr) in discs:
            if (x - dx) ** 2 + (y - dy) ** 2 < dr * dr: return True
        if gap and seg_dist((x, y), gap[0], gap[1]) < gap[2]: return True
        return False
    pines = [pine_mesh(s_, bark, needles) for s_ in (1, 2, 3, 4)]
    placed = []; tries = 0
    while len(placed) < n_trees and tries < 20000:
        tries += 1
        r = radius * math.sqrt(rng.random()); a = rng.uniform(0, 2 * math.pi); x = centre[0] + r * math.cos(a); y = centre[1] + r * math.sin(a)
        h = rng.uniform(11.0, 19.0); wdt = h * rng.uniform(0.85, 1.2)
        if blocked(x, y, 0.035 * wdt + 0.25): continue
        if any((x - p[0]) ** 2 + (y - p[1]) ** 2 < 2.6 ** 2 for p in placed): continue
        placed.append((x, y)); ob = link(bpy.data.objects.new("pine", pines[len(placed) % 4])); ob.location = (x, y, -0.1); ob.scale = (wdt, wdt, h); ob.rotation_euler = (rng.uniform(-0.03, 0.03), rng.uniform(-0.03, 0.03), rng.uniform(0, 6.28))
    ferns = [fern_mesh(s_, fernm) for s_ in (1, 2, 3)]; nf = 0; tries = 0
    while nf < 400 and tries < 8000:
        tries += 1
        r = 26.0 * rng.random() ** 0.8; a = rng.uniform(0, 2 * math.pi); x = centre[0] + r * math.cos(a); y = centre[1] + r * math.sin(a)
        if any((x - px) ** 2 + (y - py) ** 2 < 0.75 ** 2 for (px, py, cl) in lanes): continue
        if any(seg_dist((x, y), a_, b_) < 0.75 for (a_, b_, cl) in sights): continue
        if any((x - cx_) ** 2 + (y - cy_) ** 2 < 1.5 ** 2 for (cx_, cy_) in CAMXY): continue
        nf += 1; ob = link(bpy.data.objects.new("fern", ferns[nf % 3])); sc = rng.uniform(0.38, 0.95); ob.location = (x, y, 0); ob.scale = (sc, sc, sc * rng.uniform(0.8, 1.2)); ob.rotation_euler.z = rng.uniform(0, 6.28)
    rocks = [rock_mesh(s_, rockm) for s_ in (1, 2)]; nr = 0; tries = 0
    while nr < 40 and tries < 2000:
        tries += 1
        r = 30.0 * rng.random() ** 0.7; a = rng.uniform(0, 2 * math.pi); x = centre[0] + r * math.cos(a); y = centre[1] + r * math.sin(a)
        if blocked(x, y, 0.9): continue
        nr += 1; ob = link(bpy.data.objects.new("rock", rocks[nr % 2])); sc = rng.uniform(0.25, 0.9); ob.location = (x, y, -0.05); ob.scale = (sc, sc * rng.uniform(0.7, 1.3), sc); ob.rotation_euler.z = rng.uniform(0, 6.28)
    for i in range(14):                                               # fallen logs
        r = 28.0 * rng.random() ** 0.7; a = rng.uniform(0, 2 * math.pi); x = centre[0] + r * math.cos(a); y = centre[1] + r * math.sin(a)
        if blocked(x, y, 2.6): continue
        bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=rng.uniform(0.12, 0.22), depth=rng.uniform(3, 6), location=(x, y, 0.12), rotation=(rad(90), 0, rng.uniform(0, 3.14)))
        bpy.context.active_object.data.materials.append(bark)
    # sun shafts: crossed emissive cards along the sun direction, strength = weather sun
    sd = Vector((math.sin(rad(sun_az)) * math.cos(rad(SUN_EL)), -math.cos(rad(sun_az)) * math.cos(rad(SUN_EL)), math.sin(rad(SUN_EL))))
    m, nt, nodes, links = new_mat("shaft"); out = N(nodes, "ShaderNodeOutputMaterial"); em = N(nodes, "ShaderNodeEmission"); em.inputs["Color"].default_value = (1.0, 0.80, 0.50, 1)
    tc = N(nodes, "ShaderNodeTexCoord"); sx = N(nodes, "ShaderNodeSeparateXYZ"); links.new(tc.outputs["Generated"], sx.inputs[0])
    edge = math_node(nodes, links, "MULTIPLY", math_node(nodes, links, "SINE", math_node(nodes, links, "MULTIPLY", sx.outputs[0], math.pi)), math_node(nodes, links, "SINE", math_node(nodes, links, "MULTIPLY", sx.outputs[1], math.pi)))
    fac = math_node(nodes, links, "MULTIPLY", math_node(nodes, links, "MULTIPLY", math_node(nodes, links, "POWER", edge, 1.6), weather(nodes)), float(os.environ.get("SHAFT", "0.10")))
    lp = N(nodes, "ShaderNodeLightPath"); fac = math_node(nodes, links, "MULTIPLY", fac, lp.outputs["Is Camera Ray"])
    tr = N(nodes, "ShaderNodeBsdfTransparent"); mx = N(nodes, "ShaderNodeMixShader"); em.inputs["Strength"].default_value = 4.0
    links.new(fac, mx.inputs[0]); links.new(tr.outputs[0], mx.inputs[1]); links.new(em.outputs[0], mx.inputs[2]); links.new(mx.outputs[0], out.inputs[0])
    qsun = sd.to_track_quat("Y", "Z")
    for i in range(26):
        r = rng.uniform(4.0, 26.0); a = rng.uniform(0, 2 * math.pi); x = centre[0] + r * math.cos(a); y = centre[1] + r * math.sin(a); wdt = rng.uniform(0.5, 1.6); ln = 26.0
        for rot in (0.0, math.pi / 2):
            bpy.ops.mesh.primitive_plane_add(size=1.0); ob = bpy.context.active_object; ob.scale = (wdt, ln, 1); ob.rotation_mode = "QUATERNION"
            ob.rotation_quaternion = qsun @ Quaternion((0, 1, 0), rot + rng.uniform(-0.3, 0.3)); ob.location = Vector((x, y, 0)) + sd * (ln * 0.5 - 1.0)
            ob.data.materials.append(m); ob.visible_shadow = False; ob.visible_diffuse = False; ob.visible_glossy = False
    if landmark is not None: build_landmark_tree(landmark)
    print("FOREST %d pines, %d ferns, %d rocks" % (len(placed), nf, nr), flush=True)
def build_landmark_tree(at):
    """the tree he passes twice: a pale twin-trunk birch snag with an orange trail blaze"""
    x, y, rot = at
    m, nt, nodes, links = new_mat("birch"); out = N(nodes, "ShaderNodeOutputMaterial"); p = N(nodes, "ShaderNodeBsdfPrincipled"); p.inputs["Roughness"].default_value = 0.8
    tc = N(nodes, "ShaderNodeTexCoord"); mp = N(nodes, "ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1.0, 1.0, 9.0); links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nz = N(nodes, "ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3.0; nz.inputs["Detail"].default_value = 5.0; links.new(mp.outputs[0], nz.inputs["Vector"])
    sz = N(nodes, "ShaderNodeSeparateXYZ"); links.new(tc.outputs["Object"], sz.inputs[0])
    col = mixcol(nodes, links, maprange(nodes, links, nz.outputs[0], 0.60, 0.68, 0, 1), (0.80, 0.78, 0.72, 1), (0.05, 0.045, 0.04, 1))
    band = math_node(nodes, links, "MULTIPLY", math_node(nodes, links, "GREATER_THAN", sz.outputs[2], 1.22), math_node(nodes, links, "LESS_THAN", sz.outputs[2], 1.62))
    col = mixcol(nodes, links, band, col, (1.0, 0.22, 0.01, 1)); links.new(col, p.inputs["Base Color"])
    links.new(fog_wrap(nodes, links, p.outputs[0]), out.inputs[0])
    root = link(bpy.data.objects.new("landmark", None)); root.location = (x, y, 0); root.rotation_euler.z = rot
    for (lean, rr, hh, off) in ((0.10, 0.19, 9.5, -0.16), (-0.17, 0.14, 7.5, 0.20)):
        bpy.ops.mesh.primitive_cone_add(vertices=14, radius1=rr, radius2=rr * 0.35, depth=hh, location=(off, 0, hh * 0.5 - 0.1)); ob = bpy.context.active_object
        me = ob.data; me.transform(Matrix.Translation((0, 0, hh * 0.5))); ob.location = (off, 0, -0.1); ob.rotation_euler = (0.03, lean, 0); ob.parent = root; me.materials.append(m)
        for pl in me.polygons: pl.use_smooth = True
    return root

SUN_EL = 30.0
def build_sky(sun_az, sun_fn, sun_energy=5.0, sky_sun=0.13, sky_grey=0.85):
    sd = Vector((math.sin(rad(sun_az)) * math.cos(rad(SUN_EL)), -math.cos(rad(sun_az)) * math.cos(rad(SUN_EL)), math.sin(rad(SUN_EL))))
    world = bpy.data.worlds.new("sky"); scene.world = world; world.use_nodes = True
    wn, wl = world.node_tree.nodes, world.node_tree.links; wn.clear()
    wo = wn.new("ShaderNodeOutputWorld"); sky = wn.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"; sky.sun_disc = False; sky.sun_elevation = rad(SUN_EL); sky.sun_rotation = math.atan2(sd.x, sd.y)
    sky.air_density = 1.0; sky.aerosol_density = 1.2; sky.ozone_density = 1.6
    sunv = weather(wn)
    bgs = wn.new("ShaderNodeBackground"); bgs.inputs["Strength"].default_value = sky_sun
    hsv = wn.new("ShaderNodeHueSaturation"); hsv.inputs["Saturation"].default_value = 1.3; wl.new(sky.outputs[0], hsv.inputs["Color"]); wl.new(hsv.outputs[0], bgs.inputs["Color"])
    tc = wn.new("ShaderNodeTexCoord"); sx = wn.new("ShaderNodeSeparateXYZ"); wl.new(tc.outputs["Generated"], sx.inputs[0])
    gr = wn.new("ShaderNodeMapRange"); wl.new(sx.outputs[2], gr.inputs[0]); gr.inputs[1].default_value = -0.05; gr.inputs[2].default_value = 0.7; gr.inputs[3].default_value = 0.72; gr.inputs[4].default_value = 1.15
    bgg = wn.new("ShaderNodeBackground"); bgg.inputs["Color"].default_value = (0.60, 0.65, 0.70, 1)
    mg = wn.new("ShaderNodeMath"); mg.operation = "MULTIPLY"; wl.new(gr.outputs[0], mg.inputs[0]); mg.inputs[1].default_value = sky_grey; wl.new(mg.outputs[0], bgg.inputs["Strength"])
    mxw = wn.new("ShaderNodeMixShader"); wl.new(sunv, mxw.inputs[0]); wl.new(bgg.outputs[0], mxw.inputs[1]); wl.new(bgs.outputs[0], mxw.inputs[2]); wl.new(mxw.outputs[0], wo.inputs[0])
    sun = bpy.data.lights.new("sun", "SUN"); sun.angle = rad(3.0); sun.color = (1.0, 0.86, 0.66)
    suno = link(bpy.data.objects.new("sun", sun)); suno.rotation_euler = sd.to_track_quat("Z", "Y").to_euler()
    for f in KEY_FRAMES:
        v = sun_fn((f - F0) / FPS); _wv.outputs[0].default_value = v; _wv.outputs[0].keyframe_insert("default_value", frame=f)
        sun.energy = sun_energy * v; sun.keyframe_insert("energy", frame=f)
    return sd
def rig_lights(rim_w, fill_w, rim_col=(0.80, 0.90, 1.0), fill_col=(1.0, 0.96, 0.90)):
    """rim and fill that follow the subject and turn with the camera's yaw (heart-film lesson)"""
    def area(name, loc, size, power, color):
        l = bpy.data.lights.new(name, "AREA"); l.size = size; l.energy = power; l.color = color
        o = link(bpy.data.objects.new(name, l)); o.parent = RIG; o.location = loc; o.rotation_euler = (Vector(loc) - Vector((0, 0, 1.2))).to_track_quat("Z", "Y").to_euler(); return o
    if rim_w: area("rim", (-1.7, 2.3, 2.9), 1.2, rim_w, rim_col)
    if fill_w: area("fill", (1.6, -3.2, 1.7), 2.5, fill_w, fill_col)

# ============================================================== the shots
HIKER, WOMAN, RES1 = "Male_Adult_05", "Female_Adult_08", "Male_Adult_01"
def kap_const(k): return lambda s: k
def blink_keys(actor, times):
    ks = actor.keys
    if "AU_41_LidDroop" in ks: ks["AU_41_LidDroop"].value = 0.14
    if "AU_45_Blink" not in ks: return
    for f in KEY_FRAMES:
        tl = (f - F0) / FPS; b = 0.0
        for cb in times:
            x = (tl - cb) * FPS / 3.1; b = max(b, math.exp(-x * x * (1.6 if x < 0 else 0.7)))
        ks["AU_45_Blink"].value = min(1.0, b); ks["AU_45_Blink"].keyframe_insert("value", frame=f)

def setup():
    """build the people of this shot and their tracks; return camera function, weather, set description"""
    T = T_SHOT; S = dict(actors=[], steps=[], ribbons=[], sun=lambda tl: 0.0, sun_az=200.0, rim=420.0, fill=45.0, discs=[], landmark=None, gap=None, sight=1.3, prints=[])
    walk = dict(clip="m_walk_neutral", loop=True, at=-99, t0=0.0)
    if SN == "s01":      # hook: lost in the grey forest; the camera booms up and his glowing path is a circle
        h = Actor(HIKER); R = 6.2
        tr = make_track(h, [dict(clip="m_walk_neutral", loop=True, at=-99, t0=7.0)], (R, 0.0, math.pi), pre=int(2 * math.pi * R * 0.97 / 1.496 * 32), kappa=kap_const(1.0 / R))
        h.extra = lambda tl: head_look(38 * math.sin(2.1 * tl + 0.4), 4 - 3 * math.sin(4.2 * tl))
        S["actors"] = [h]; S["ribbons"] = [(tr, 0.16, (1.0, 0.55, 0.12, 1), 9.0)]; S["discs"] = [(0.0, 0.0, R - 1.3)]; S["prints"] = [h]
        def camf(tl):
            a = whip(tl / 0.95, 0.10, 0.12); b = expo_io((tl - 0.80) / 1.25)
            p0 = tr.at(tl, 5.2, 1.6, 0.75); p1 = tr.at(tl, 2.6, 0.5, 1.05)
            p = vlerp(vlerp(p0, p1, a), Vector((-0.6 * R, -1.5 * R, 12.5)), b)
            m = vlerp(tr.pos(tl, 1.25), Vector((0.1 * R, 0.0, 0.0)), b)
            return dict(pos=p, aim=m, lens=lerp(32, 22, b), fstop=lerp(2.8, 8, b), focus=tr.pos(tl, 1.3), amp=0.007, subj=tr.pos(tl, 1.0))
        S["cam"] = camf; S["blink"] = (h, (0.5,))
    elif SN == "s02":    # sunny: low beside his boots (prints stamping), whip up to a confident profile; the blazed birch passes behind
        h = Actor(HIKER)
        tr = make_track(h, [walk], (0.0, 6.0, 0.0), pre=200)
        S["actors"] = [h]; S["sun"] = lambda tl: 1.0; S["sun_az"] = 115.0; S["rim"] = 500; S["fill"] = 70; S["rimcol"] = (1.0, 0.82, 0.6)
        S["landmark"] = (-2.1, -4.9, 0.4); S["prints"] = [h]; S["sight"] = 0.8
        def camf(tl):
            b = whip((tl - 0.85) / (T - 0.85), 0.11, 0.14) if tl > 0.85 else 0.0; a = whip(tl / 0.85, 0.12, 0.2)
            p0 = tr.at(tl, lerp(1.9, 0.75, a), -1.75, 0.16); p1 = tr.at(tl, 1.25, -4.3, 1.28)
            m0 = tr.at(tl, 0.10, 0, 0.13); m1 = tr.at(tl, 0.25, 0, 1.12)
            return dict(pos=vlerp(p0, p1, b), aim=vlerp(m0, m1, b), lens=lerp(30, 44, b), fstop=2.8, focus=tr.pos(tl, 0.8), amp=0.008, subj=tr.pos(tl, 1.0))
        S["cam"] = camf; S["blink"] = (h, (1.6,))
    elif SN == "s03":    # the clouds close: behind him, the camera sinks and tilts up into the trees while the light dies
        h = Actor(HIKER)
        tr = make_track(h, [walk], (0.0, 4.0, 0.0), pre=120)
        h.extra = lambda tl: head_look(-8 * ease(tl, 0.5, 1.2), -22 * ease(tl, 0.45, 1.1))
        S["actors"] = [h]; S["sun"] = lambda tl: 1.0 - ease(tl, 0.30, 1.15); S["sun_az"] = 15.0; S["rim"] = 300; S["fill"] = 120; S["prints"] = [h]
        def camf(tl):
            a = whip(tl / T, 0.10, 0.25)
            p = tr.at(tl, lerp(-4.6, -2.7, a), lerp(1.2, 0.5, a), lerp(1.9, 0.55, a))
            m = tr.at(tl, lerp(0.5, 2.5, a), 0.0, lerp(1.2, 3.3, a))
            return dict(pos=p, aim=m, lens=lerp(30, 21, a), fstop=4.0, focus=tr.pos(tl, 1.2), amp=0.007, subj=tr.pos(tl, 1.0))
        S["cam"] = camf
    elif SN == "s04":    # overcast: he walks up to the blazed birch again and stops dead
        h = Actor(HIKER)
        tr = make_track(h, [dict(clip="m_walk_neutral", loop=True, at=-99, t0=3.0), dict(clip="m_walk_stop", at=-0.25, t0=0.0, xf=0.25)], (0.0, 4.2, 0.0), pre=150)
        h.extra = lambda tl: head_look(-24 * ease(tl, 0.35, 0.9), -4 * ease(tl, 0.3, 0.9))
        end = tr.pos(T); S["actors"] = [h]; S["landmark"] = (end.x - 1.25, end.y - 2.1, 0.4); S["prints"] = [h]
        def camf(tl):
            a = whip(tl / T, 0.09, 0.16); lm = Vector((S["landmark"][0], S["landmark"][1], 0))
            p = vlerp(lm + Vector((-0.6, -4.6, 0.8)), lm + Vector((0.50, -2.7, 1.40)), a)
            m = vlerp(lm + Vector((0.2, 0.0, 1.7)), vlerp(lm + Vector((0, 0, 1.45)), tr.pos(tl, 1.35), 0.55), a)
            return dict(pos=p, aim=m, lens=lerp(24, 32, a), fstop=4.0, focus=tr.pos(tl, 1.4), amp=0.006, subj=tr.pos(tl, 1.0))
        S["cam"] = camf; S["blink"] = (h, (0.75,))
    elif SN == "s05":    # footprints on the ground, his own: he points down at them, the camera swings low round him
        h = Actor(HIKER)
        tr = make_track(h, [dict(clip="m_idle_look_around_01", at=-99, t0=20.0)], (0.0, 0.0, rad(6)))
        pdir = Vector((-0.16, -0.85, -0.52))
        def ex(tl):
            w = ease(tl, 0.10, 0.55); e = head_look(-6 * w, 34 * w); e.update(point_arm(h, "R", pdir, w)); return e
        h.extra = ex; S["actors"] = [h]; S["landmark"] = (-1.9, 1.6, 0.4); S["old_trail"] = (-2.9, -1.55, rad(97), 0.06, 9); S["prints"] = []
        def camf(tl):
            a = whip(tl / T, 0.12, 0.22); c = Vector((0.15, -0.9, 0.0)); az = rad(lerp(-62, 8, a)); d = lerp(3.3, 2.5, a)
            p = c + Vector((math.sin(az) * d, -math.cos(az) * d, lerp(0.22, 0.62, a)))
            return dict(pos=p, aim=vlerp(Vector((0.1, -0.9, 0.15)), Vector((0.05, -0.35, 0.95)), a), lens=24, fstop=5.6, focus=Vector((0.1, -0.7, 0.4)), amp=0.006, subj=tr.pos(tl, 1.0))
        S["cam"] = camf; S["blink"] = (h, (1.2,))
    elif SN in ("s06", "s07", "s08", "s09", "s10"):
        w = Actor(WOMAN); bf = blindfold(w)
        arms = lambda tl: {"Bip01 L UpperArm": turn(AX_L, 16), "Bip01 R UpperArm": turn(AX_L, 16), "Bip01 L Forearm": turn(AX_L, 26), "Bip01 R Forearm": turn(AX_L, 26)}
        wwalk = dict(clip="f_walk_slow_01", loop=True, at=-99, t0=0.0)
        S["sun"] = lambda tl: 1.0; S["sun_az"] = 120.0; S["rim"] = 0; S["fill"] = 0; S["start"] = (0.0, 1.9) if SN == "s06" else ((0.0, 60.0) if SN == "s10" else (0.0, 0.0))
        if SN == "s06":      # the experiment: two researchers watch, clipboard and GPS; she sets off blindfolded
            tr = make_track(w, [dict(clip="f_idle_breathe_01", at=-99, t0=0.0), dict(clip="f_walk_slow_01", loop=True, at=0.55, t0=6.0, xf=0.45)], (0.0, 1.6, 0.0))
            w.extra = arms
            r1 = Actor(RES1); t1 = make_track(r1, [dict(clip="m_documents_note", at=-99, t0=40.0)], (-0.55, 5.4, rad(8)))
            hand_prop(r1, "L", (0.23, 0.31, 0.012), (0.20, 0.13, 0.07, 1), (0.02, 0.06, 0.0), "clipboard", paper=True)
            r2 = Actor(HIKER, tint=(0.35, 0.55, 0.95), sat=0.5, val=0.8); t2 = make_track(r2, [dict(clip="m_idle_neutral_01", at=-99, t0=30.0)], (0.62, 5.1, rad(-10)))
            hand_prop(r2, "R", (0.07, 0.15, 0.03), (0.95, 0.75, 0.05, 1), (0.0, 0.05, 0.0), "gps")
            r2.extra = lambda tl: point_arm(r2, "R", Vector((0.25, -0.55, -0.80)), 0.85)
            S["actors"] = [w, r1, r2]
            def camf(tl):
                a = whip(tl / T, 0.09, 0.2)
                p = vlerp(Vector((3.6, 13.5, 4.6)), Vector((0.15, 9.3, 1.72)), a); m = vlerp(Vector((0, 2.0, 1.0)), vlerp(tr.pos(tl, 1.25), Vector((0, 5, 1.3)), 0.5), a)
                return dict(pos=p, aim=m, lens=lerp(24, 34, a), fstop=5.6, focus=Vector((0, 5.0, 1.4)), amp=0.006, subj=Vector((0, 4, 1.0)))
            S["cam"] = camf
        elif SN == "s07":    # low beside her feet, then whip up: the blindfold in profile
            tr = make_track(w, [wwalk], (0.0, -3.0, 0.0), pre=30); w.extra = arms; S["actors"] = [w]; S["prints"] = [w]
            def camf(tl):
                b = whip((tl - 0.75) / (T - 0.75), 0.10, 0.14) if tl > 0.75 else 0.0; a = whip(tl / 0.75, 0.13, 0.2)
                p0 = tr.at(tl, lerp(1.7, 0.6, a), 1.5, 0.24); p1 = tr.at(tl, 0.95, 2.45, 1.42)
                return dict(pos=vlerp(p0, p1, b), aim=vlerp(tr.at(tl, 0.1, 0, 0.14), tr.at(tl, 0.12, 0, 1.36), b), lens=lerp(30, 50, b), fstop=2.8, focus=tr.pos(tl, 0.9), amp=0.008, subj=tr.pos(tl, 1.0))
            S["cam"] = camf
        elif SN == "s08":    # crane up behind her into the map: time speeds up, her path draws itself and curls into loops
            def kap(s):
                k = 0.022 * math.sin(0.21 * s + 0.6) + 0.016 * math.sin(0.093 * s + 2.0)
                return k + ease(s, 16.0, 34.0) * (1.0 / 8.6 + 0.022 * math.sin(0.13 * s))
            mult = lambda tl: 9.0 if tl < -0.02 else 1.0 + 40.0 * ease(tl, 0.35, 1.5)
            tr = make_track(w, [wwalk], (0.0, 0.0, 0.0), pre=46, kappa=kap, mult=mult); w.extra = arms; S["actors"] = [w]
            S["ribbons"] = [(tr, 0.10, (1.0, 0.62, 0.10, 1), 9.0), (tr, 0.42, (1.0, 0.62, 0.10, 1), 14.0)]; S["map"] = True
            S["gains"] = [lambda tl: 1.0 - ease(tl, 0.55, 1.0), lambda tl: ease(tl, 0.55, 1.0)]
            xs = [p[0] for p in tr.poly]; ys = [p[1] for p in tr.poly]; cx = 0.5 * (min(xs) + max(xs)); cy = 0.5 * (min(ys) + max(ys)); span = max(max(xs) - min(xs), (max(ys) - min(ys)) * 0.6)
            S["mapc"] = (cx, cy, span); print("MAP path length %.1f m, x %.1f..%.1f, y %.1f..%.1f" % (tr.dist[-1], min(xs), max(xs), min(ys), max(ys)), flush=True)
            def camf(tl):
                b = expo_io(tl / 1.9) if tl < 1.9 else 1.0; c = whip(tl / 0.5, 0.2, 0.2)
                hgt = max(46.0, span * 1.55 + 8)
                p0 = tr.at(tl, lerp(-2.2, -3.4, c), 0.5, lerp(1.5, 2.6, c)); p1 = Vector((cx, cy + 3.0 + 4.0 * (1 - ease(tl, 1.9, T)), hgt))
                m = vlerp(tr.pos(tl, 1.1), Vector((cx, cy - 2.0, 0)), b)
                return dict(pos=vlerp(p0, p1, b), aim=m, lens=lerp(30, 26, b), fstop=8, focus=vlerp(tr.pos(tl, 1.0), Vector((cx, cy, 0)), b), amp=0.006 * (1 - b), subj=tr.pos(tl, 1.0))
            S["cam"] = camf
        elif SN == "s09":    # not a shorter leg: close and low in front of her walking legs
            tr = make_track(w, [dict(clip="f_walk_neutral", loop=True, at=-99, t0=4.0)], (0.0, -2.0, 0.0), pre=40); w.extra = arms; S["actors"] = [w]; S["prints"] = [w]
            def camf(tl):
                a = whip(tl / T, 0.10, 0.2)
                p = tr.at(tl, lerp(3.4, 2.05, a), lerp(-1.0, -0.5, a), lerp(0.50, 0.27, a))
                return dict(pos=p, aim=tr.at(tl, 0.0, 0.0, lerp(0.60, 0.44, a)), lens=58, fstop=2.8, focus=tr.pos(tl, 0.5), amp=0.007, subj=tr.pos(tl, 0.5))
            S["cam"] = camf
        else:                # s10: her "straight ahead" (the arrow) drifts off the true line; small errors add up
            def kap(s): return ease(s, 0.3, 2.6) * (1.0 / 6.4) + 0.10 * math.sin(2.4 * s) * ease(s, 0.0, 1.0)
            tr = make_track(w, [wwalk], (0.0, 0.0, 0.0), pre=75, kappa=kap); w.extra = arms; S["actors"] = [w]
            s0 = tr.dist[F0 - tr.fa]; p0 = tr.pos(0.0); y0 = tr.yaw(0.0)
            tr2 = tr; S["ribbons"] = [(tr, 0.11, (1.0, 0.62, 0.10, 1), 9.0)]; S["arrow"] = (tr, p0, y0)
            # shift the curvature so the curl starts when the shot starts
            def camf(tl):
                a = whip(tl / T, 0.08, 0.3); base = p0 + fwd_of(y0) * (1.15 * tl)
                p = base - fwd_of(y0) * lerp(6.5, 4.4, a) + left_of(y0) * lerp(2.2, 0.9, a) + Vector((0, 0, lerp(2.2, 3.9, a)))
                m = vlerp(tr.pos(tl, 0.9), base + fwd_of(y0) * 2.5, 0.45)
                return dict(pos=p, aim=m, lens=lerp(26, 30, a), fstop=5.6, focus=tr.pos(tl, 1.0), amp=0.006, subj=tr.pos(tl, 1.0))
            S["cam"] = camf
    elif SN == "s11":    # sun out: he holds a straight line toward the light; crane down behind him
        h = Actor(HIKER)
        tr = make_track(h, [walk], (0.0, 6.0, 0.0), pre=260)
        S["actors"] = [h]; S["sun"] = lambda tl: 1.0; S["sun_az"] = 48.0; S["rim"] = 500; S["fill"] = 170; S["rimcol"] = (1.0, 0.82, 0.6); S["prints"] = [h]
        S["ribbons"] = [(tr, 0.14, (1.0, 0.62, 0.10, 1), 9.0)]; S["sight"] = 1.6
        def camf(tl):
            a = whip(tl / T, 0.10, 0.2)
            p = tr.at(tl, lerp(-9.0, -3.6, a), lerp(2.6, 0.75, a), lerp(6.5, 1.75, a))
            return dict(pos=p, aim=tr.at(tl, lerp(0.0, 2.2, a), 0, lerp(0.6, 1.5, a)), lens=lerp(24, 35, a), fstop=4.0, focus=tr.pos(tl, 1.2), amp=0.007, subj=tr.pos(tl, 1.0))
        S["cam"] = camf
    elif SN == "s12":    # pay-off: he stops, points at a far peak; the camera swings round and the sun comes through the trees
        h = Actor(HIKER)
        tr = make_track(h, [dict(clip="m_walk_neutral", loop=True, at=-99, t0=5.0), dict(clip="m_walk_stop", at=0.0, t0=0.0, xf=0.25)], (0.0, 2.2, 0.0), pre=140)
        pd = Vector((0.30, -1.0, 0.24))
        def ex(tl):
            w_ = ease(tl, 1.15, 1.85); e = head_look(8 * w_, -6 * w_); e.update(point_arm(h, "L", pd, w_, bend=0.02)); return e
        h.extra = ex; S["actors"] = [h]; S["sun"] = lambda tl: 1.0; S["sun_az"] = 22.0; S["rim"] = 400; S["fill"] = 150; S["rimcol"] = (1.0, 0.82, 0.6); S["prints"] = [h]
        end = tr.pos(T); S["peak"] = (end.x + 66.0, end.y - 225.0); S["gap"] = ((end.x + 1.0, end.y - 3.5), (end.x + 44.0, end.y - 150.0), 5.5)
        S["ribbons"] = [(tr, 0.14, (1.0, 0.62, 0.10, 1), 9.0)]
        def camf(tl):
            a = whip(tl / T, 0.085, 0.22); c = end + Vector((0, 0, 1.3)); az = rad(lerp(226, 164, a)); d = lerp(5.2, 3.3, a)
            p = c + Vector((math.sin(az) * d, -math.cos(az) * d, lerp(1.6, 0.35, a)))
            return dict(pos=p, aim=vlerp(tr.pos(tl, 1.2), end + Vector((1.0, -3.0, 1.75)), 0.3 + 0.25 * a), lens=lerp(28, 35, a), fstop=4.0, focus=tr.pos(tl, 1.3), amp=0.006, subj=tr.pos(tl, 1.0))
        S["cam"] = camf; S["blink"] = (h, (1.0, 2.6))
    S["T"] = T
    return S

_t0 = time.time()
S = setup()
SEED = int(SN[1:])
# ---------------- camera: evaluated for every frame of the shot first (the forest keeps its sightlines clear)
def cam_eval(f):
    tl = (f - F0) / FPS; c = S["cam"](tl); amp = c.get("amp", 0.0)
    pos = c["pos"] + shake(tl, SEED, amp); aim_ = c["aim"] + shake(tl, SEED + 40, amp * 0.9)
    return c, pos, aim_
lanes, sights, CAMXY = [], [], []
for a in S["actors"]:
    r = a.track.root; step = max(1, len(r) // 400)
    for i in range(0, len(r), step): lanes.append((r[i][0], r[i][1], 1.15))
for f in range(F0, F1 + 1, 2):
    c, pos, aim_ = cam_eval(f); lanes.append((pos.x, pos.y, 1.0 if pos.z < 9 else 3.0)); CAMXY.append((pos.x, pos.y))
    sj = c.get("subj", aim_); sights.append(((pos.x, pos.y), (sj.x, sj.y), S["sight"]))
# ---------------- the set
if SET == "forest":
    c0 = S["actors"][0].track.pos(T_SHOT * 0.5)
    FOG.update(near0=5.0, far0=42.0)
    build_sky(S["sun_az"], S["sun"])
    build_forest((c0.x, c0.y), lanes, sights, S["discs"], S["sun_az"], S["landmark"], gap=S["gap"])
    if S.get("peak"):
        px, py = S["peak"]; m = env_mat("peak", (0.30, 0.36, 0.46, 1), (0.42, 0.47, 0.55, 1), 0.02, 0.95, 0.0, fog=0.55)
        bpy.ops.mesh.primitive_cone_add(vertices=7, radius1=70, radius2=4, depth=95, location=(px, py, 40)); o = bpy.context.active_object; o.data.materials.append(m); o.rotation_euler = (0.05, 0.08, 0.5)
        bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=60, radius2=6, depth=60, location=(px - 55, py + 10, 24)); bpy.context.active_object.data.materials.append(m)
    pm = print_mat("print")
else:
    FOG.update(near1=60.0, far1=420.0, max1=0.75)
    build_sky(S["sun_az"], S["sun"], sun_energy=4.5, sky_sun=0.15)
    grass = env_mat("grass", (0.10, 0.22, 0.035, 1), (0.20, 0.32, 0.06, 1), 0.7, 0.9, 0.3, c3=(0.30, 0.33, 0.10, 1), scale3=0.06)
    bpy.ops.mesh.primitive_plane_add(size=2400); bpy.context.active_object.data.materials.append(grass)
    rng = random.Random(5)
    bark = env_mat("bark", (0.085, 0.060, 0.045, 1)); needles = env_mat("needles", (0.018, 0.060, 0.026, 1), (0.050, 0.115, 0.040, 1), 2.2, 0.75, 0.3)
    pines = [pine_mesh(s_, bark, needles) for s_ in (1, 2)]
    for i in range(190):                                              # far tree line all round the field
        a = rng.uniform(0, 2 * math.pi); r = rng.uniform(170, 260); hgt = rng.uniform(16, 26)
        ob = link(bpy.data.objects.new("pine", pines[i % 2])); ob.location = (r * math.cos(a), r * math.sin(a), -0.3); ob.scale = (hgt, hgt, hgt); ob.rotation_euler.z = rng.uniform(0, 6.28)
    hill = env_mat("hill", (0.10, 0.20, 0.10, 1), (0.15, 0.26, 0.11, 1), 0.02, 0.95, 0.0, fog=0.9)
    for (x, y, sx, sz) in [(-300, -640, 420, 60), (360, -700, 520, 85), (40, 760, 600, 70), (-700, 200, 500, 60), (720, 100, 480, 75)]:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=1.0, location=(x, y, -6)); o = bpy.context.active_object; o.scale = (sx, 220, sz); o.data.materials.append(hill)
        for p in o.data.polygons: p.use_smooth = True
    # grass tufts near the people (only where a low camera can see them)
    if not S.get("map"):
        tm = env_mat("tuft", (0.09, 0.24, 0.03, 1), (0.22, 0.36, 0.07, 1), 3.0, 0.7, 0.0); verts, faces = [], []; r2 = random.Random(3)
        for b in range(16):
            ang = r2.uniform(0, 6.28); ln = r2.uniform(0.07, 0.19); lean = r2.uniform(0.02, 0.08); ox, oy = r2.uniform(-0.09, 0.09), r2.uniform(-0.09, 0.09); wd = 0.012; base = len(verts)
            dx, dy = math.cos(ang), math.sin(ang)
            verts += [(ox - dy * wd, oy + dx * wd, 0), (ox + dy * wd, oy - dx * wd, 0), (ox + dx * lean * 0.5, oy + dy * lean * 0.5, ln * 0.6), (ox + dx * lean, oy + dy * lean, ln)]
            faces += [(base, base + 1, base + 2), (base, base + 2, base + 3)]
        tme = bpy.data.meshes.new("tuft"); tme.from_pydata(verts, [], faces); tme.update(); tme.materials.append(tm)
        cpos = [cam_eval(f)[1] for f in range(F0, F1 + 1, 6)]; n = 0
        for i in range(5200):
            cp = cpos[i % len(cpos)]; r = 9.0 * r2.random() ** 0.9 + 0.3; a = r2.uniform(0, 6.28); x = cp.x + r * math.cos(a); y = cp.y + r * math.sin(a)
            if any((x - cx_) ** 2 + (y - cy_) ** 2 < 0.9 ** 2 for (cx_, cy_) in CAMXY): continue
            if any(seg_dist((x, y), a_, b_) < 0.45 for (a_, b_, cl) in sights): continue
            ob = link(bpy.data.objects.new("tuft", tme)); sc = r2.uniform(0.7, 1.7); ob.location = (x, y, 0); ob.scale = (sc, sc, sc * r2.uniform(0.6, 1.3)); ob.rotation_euler.z = r2.uniform(0, 6.28)
    # the start flag
    fm = glow_mat("flag", (1.0, 0.16, 0.02, 1), 1.6); pm_ = env_mat("pole", (0.8, 0.8, 0.8, 1), fog=0)
    sx_, sy_ = S["start"]
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.02, depth=1.9, location=(sx_ + 0.9, sy_ + 0.6, 0.95)); bpy.context.active_object.data.materials.append(pm_)
    fl = mesh_obj("flag", [(sx_ + 0.92, sy_ + 0.6, 1.9), (sx_ + 0.92, sy_ + 0.6, 1.55), (sx_ + 1.45, sy_ + 0.62, 1.72)], [(0, 1, 2)], False, fm)
    pm = print_mat("print", (0.035, 0.075, 0.015, 1))
    if S.get("map"):                                                  # scale bar + label for the top-down map, and the watchers as dots
        cx, cy, span = S["mapc"]; wm = glow_mat("white", (1, 1, 1, 1), 6.0)
        hgt_ = max(46.0, span * 1.55 + 8); by = cy - 2.0 + 0.17 * hgt_; bx = cx + 0.15 * hgt_
        bar = mesh_obj("bar", [(-10, -0.22, 0.05), (10, -0.22, 0.05), (10, 0.22, 0.05), (-10, 0.22, 0.05), (-10.2, -1.0, 0.05), (-9.8, -1.0, 0.05), (-9.8, 1.0, 0.05), (-10.2, 1.0, 0.05), (9.8, -1.0, 0.05), (10.2, -1.0, 0.05), (10.2, 1.0, 0.05), (9.8, 1.0, 0.05)], [(0, 1, 2, 3), (4, 5, 6, 7), (8, 9, 10, 11)], False, wm)
        bar.location = (bx, by, 0); bar.visible_shadow = False
        cu = bpy.data.curves.new("txt", "FONT"); cu.body = "20 m"; cu.size = 3.4; cu.align_x = "CENTER"; cu.align_y = "CENTER"
        for p in ("/System/Library/Fonts/Supplemental/Arial Black.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"):
            if os.path.exists(p):
                try: cu.font = bpy.data.fonts.load(p); break
                except Exception: pass
        cu.materials.append(wm); tx = link(bpy.data.objects.new("txt", cu)); tx.location = (bx, by + 3.2, 0.05); tx.rotation_euler = (0, 0, math.pi); tx.visible_shadow = False
        for ob in (bar, tx):
            for f in KEY_FRAMES:
                sc = spring(((f - F0) / FPS - 1.75) / 0.5, 0.25, 1.1); ob.scale = (sc, sc, sc); ob.keyframe_insert("scale", frame=f)
        bpy.ops.mesh.primitive_circle_add(vertices=24, radius=0.75, fill_type="NGON"); dot = bpy.context.active_object; dot.data.materials.append(wm); dot.visible_shadow = False
        trm = S["actors"][0].track
        for f in KEY_FRAMES:
            tl = (f - F0) / FPS; sc = ease(tl, 0.8, 1.3); dot.location = trm.pos(tl, 2.2); dot.scale = (sc, sc, sc); dot.keyframe_insert("location", frame=f); dot.keyframe_insert("scale", frame=f)
    if S.get("arrow"):                                                # s10: the true straight line (dashes) and her felt straight-ahead (arrow)
        tr, p0, y0 = S["arrow"]; dm = glow_mat("dash", (0.85, 0.95, 1.0, 1), 3.0); am = glow_mat("arrow", (0.15, 0.75, 1.0, 1), 7.0)
        fw = fwd_of(y0); lf = left_of(y0); verts, faces = [], []
        for k in range(-8, 60):
            a = p0 + fw * (k * 1.0); b = a + fw * 0.55; base = len(verts)
            verts += [a + lf * 0.045 + Vector((0, 0, 0.02)), a - lf * 0.045 + Vector((0, 0, 0.02)), b - lf * 0.045 + Vector((0, 0, 0.02)), b + lf * 0.045 + Vector((0, 0, 0.02))]; faces.append((base, base + 1, base + 2, base + 3))
        dd = mesh_obj("dashes", verts, faces, False, dm); dd.visible_shadow = False
        Ln = 3.4; av = [(-0.07, -0.55), (0.07, -0.55), (0.07, -Ln), (0.26, -Ln), (0.0, -Ln - 0.62), (-0.26, -Ln), (-0.07, -Ln)]
        ar = mesh_obj("arrow", [(x, y, 0.04) for x, y in av], [(0, 1, 2, 6), (3, 4, 5)], False, am); ar.visible_shadow = False
        for f in KEY_FRAMES:
            tl = (f - F0) / FPS; ar.location = tr.pos(tl, 0.0); jit = rad(5.0) * (math.sin(7.3 * tl) * 0.6 + math.sin(12.9 * tl + 1.0) * 0.4)
            ar.rotation_euler.z = tr.yaw(tl) + jit; ar.keyframe_insert("location", frame=f); ar.keyframe_insert("rotation_euler", frame=f)
# ---------------- people: keys for the frames we render, footprints, footstep frames for the sound
steps = []
for a in S["actors"]:
    for f in KEY_FRAMES: a.apply(f)
    if os.environ.get("DEBUG"):
        E, P = a.solve(FA - a.track.fa, a.extra((FA - F0) / FPS) if a.extra else None)
        for sd in "LR":
            print("BUILD dbg %s arm: upper %s fore %s hand %s" % (sd, tuple(round(x, 2) for x in (P["Bip01 %s Forearm" % sd] - P["Bip01 %s UpperArm" % sd]).normalized()), tuple(round(x, 2) for x in (P["Bip01 %s Hand" % sd] - P["Bip01 %s Forearm" % sd]).normalized()), tuple(round(x, 2) for x in P["Bip01 %s Hand" % sd])), flush=True)
for a in S.get("prints", []):
    pl = a.plants(F0 - 230); footprints(pl, pm)
    steps += [(f, sd) for (f, sd, xy, yw) in pl if F0 <= f <= F1]
if SN in ("s04",):   # the stop: count the last plants too (prints list covers it)
    pass
if S.get("old_trail"):
    gm, nt, nodes, links = new_mat("oldprint"); out = N(nodes, "ShaderNodeOutputMaterial"); p = N(nodes, "ShaderNodeBsdfPrincipled")
    p.inputs["Base Color"].default_value = (0.02, 0.012, 0.008, 1); p.inputs["Roughness"].default_value = 0.5
    p.inputs["Emission Color"].default_value = (1.0, 0.45, 0.08, 1); p.inputs["Emission Strength"].default_value = float(os.environ.get("PRINTGLOW", "0.9")); links.new(p.outputs[0], out.inputs[0])
    trail_of_prints(*S["old_trail"], gm, scale=1.15)
if S.get("blink"): blink_keys(*S["blink"])
for k, (tr, wdt, col, st) in enumerate(S["ribbons"]):
    rb = ribbon("path%d" % k, tr.poly, wdt, col, st, z=0.03 + 0.02 * k)
    if rb:
        key_ribbon(rb, tr)
        if S.get("gains"):
            for f in KEY_FRAMES: rb["gain"] = S["gains"][k]((f - F0) / FPS); rb.keyframe_insert('["gain"]', frame=f)
if argv[0] == "check":   # foot-slide numbers, no render: how far does a planted foot drift over the ground while it is down?
    for a in S["actors"]:
        tr = a.track; worst = 0.0; tot = 0.0; nst = 0
        for sd in "LR":
            start = None; run = []
            for f in range(F0, F1 + 1):
                i = f - tr.fa; E, P = a.solve(i, None, a.LEGS)
                p = a.world(i, P["Bip01 %s Foot" % sd]); t_ = a.world(i, P["Bip01 %s Toe0" % sd])
                flat = p.z < a.ank + 0.012 and t_.z < 0.012 and tr.mult[i] < 1.5
                if flat: run.append(p.copy())
                if (not flat or f == F1) and run:
                    if len(run) >= 3:
                        d = max((q - run[0]).length for q in run); worst = max(worst, d); tot += d; nst += 1
                    run = []
        print("CHECK %s %s: %d flat-foot stances, ankle drift while flat: mean %.1f cm, worst %.1f cm" % (SN, a.arm.name, nst, 100 * tot / max(1, nst), 100 * worst), flush=True)
    sys.exit(0)
os.makedirs(os.path.join(HERE, "out", "anim"), exist_ok=True)
json.dump(dict(shot=SN, f0=F0, f1=F1, steps=sorted(steps)), open(os.path.join(HERE, "out", "anim", "steps_%s.json" % SN), "w"))
rig_lights(S["rim"], S["fill"], S.get("rimcol", (0.80, 0.90, 1.0)))
# ---------------- camera keys
prevq = None
for f in KEY_FRAMES:
    c, pos, aim_ = cam_eval(f)
    qd = (pos - aim_).to_track_quat("Z", "Y") @ Quaternion((0, 0, 1), rad(c.get("roll", 0.0)))
    if prevq is not None and prevq.dot(qd) < 0: qd = -qd
    prevq = qd.copy()
    camo.location = pos; camo.rotation_quaternion = qd
    cam.lens = c["lens"]; cam.dof.aperture_fstop = c["fstop"]; cam.dof.focus_distance = max(0.05, (c["focus"] - pos).dot((aim_ - pos).normalized()))
    key(camo, "location", f); key(camo, "rotation_quaternion", f)
    cam.keyframe_insert("lens", frame=f); cam.keyframe_insert("dof.focus_distance", frame=f); cam.dof.keyframe_insert("aperture_fstop", frame=f)
    sj = c.get("subj", aim_); d = Vector((sj.x - pos.x, sj.y - pos.y, 0)); yawc = math.atan2(d.x, -d.y) if d.length > 1e-4 else 0.0
    RIG.location = sj; RIG.rotation_quaternion = Qz(yawc + math.pi)      # rig +Y points away from the camera
    key(RIG, "location", f); key(RIG, "rotation_quaternion", f)
cam.clip_start = 0.03; cam.clip_end = 3000

# ============================================================== render settings (Cycles, AgX Punchy: the human-xray look)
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
scene.view_settings.view_transform = "AgX"
try: scene.view_settings.look = "AgX - Punchy"
except Exception as e: print("LOOK fail", e)
scene.view_settings.exposure = float(os.environ.get("EXPO", "0.0"))
r.engine = "CYCLES"; c = scene.cycles; print("cycles device:", use_gpu(c), flush=True)
c.samples = SPP; c.use_adaptive_sampling = True; c.adaptive_threshold = 0.03; c.use_denoising = True; c.denoiser = "OPENIMAGEDENOISE"
try: c.denoising_use_gpu = True; c.denoising_prefilter = "FAST"
except Exception as ex: print("DENOISE opt fail", ex)
c.max_bounces = 5; c.diffuse_bounces = 2; c.glossy_bounces = 2; c.transparent_max_bounces = 12; c.transmission_bounces = 2; c.sample_clamp_indirect = 6.0
r.use_persistent_data = True
if os.environ.get("BLOOM", "1") == "1":
    try:
        g = bpy.data.node_groups.new("Comp", "CompositorNodeTree")
        g.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        rl = g.nodes.new("CompositorNodeRLayers"); rl.scene = scene
        gl = g.nodes.new("CompositorNodeGlare"); gl.inputs["Type"].default_value = "Bloom"
        gl.inputs["Threshold"].default_value = 6.0; gl.inputs["Strength"].default_value = 0.35; gl.inputs["Size"].default_value = 0.5
        g.links.new(rl.outputs["Image"], gl.inputs["Image"]); out = g.nodes.new("NodeGroupOutput"); g.links.new(gl.outputs["Image"], out.inputs[0])
        scene.compositing_node_group = g; r.use_compositing = True
    except Exception as ex: print("COMP FAILED", ex)
print("BUILD done in %.1f s, %d objects" % (time.time() - _t0, len(bpy.data.objects)), flush=True)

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
