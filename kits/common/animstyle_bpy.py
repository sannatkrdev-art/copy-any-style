"""animstyle_bpy.py: the shared Blender side of every kit (Blender 5.x, runs inside Blender's own Python).

What is here, all ported from films that were finished with it and then generalised:
  Profile        reads profile.json "build" numbers (shot lengths, camera feel, palette, exposure, captions)
  shot table     make_shots(): names, sets and lengths, from narration cut times or from the profile's distribution
  easing         smooth, spring, whip (fast-then-settle), expo_io, back_out, shake
  camera         key_camera(): one function per set returns pos / aim / lens / focus per shot-local time;
                 focus distance is keyed every frame, one extra key each side for motion blur at the cut
  rig            RIG empty that sits on the subject and turns with the camera; macro_rig() lights + glow_card()
  materials      new_mat, N, emit_mat, principled, hex_lin
  flat shapes    circle / rounded_rect / poly / ring as filled 2D curves (routes 3 and 4)
  render         use_gpu, setup_cycles, setup_eevee, colour(), bloom()
  run()          the CLI every film.py shares:
                   shots                       print the shot table
                   still <frame> <out.png>     build only the shot that owns the frame, render it
                   render <a> <b> <dir>        frames a..b (inside one shot) as f_0001.png ...
Every film.py must be a pure function of the frame number: fixed seeds, no physics caches.
"""
import bpy, json, math, os, sys, time
from mathutils import Vector, Quaternion, Euler

rad = math.radians
ARGV = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ["shots"]
MODE = ARGV[0] if ARGV else "shots"


def log(*a):
    print(*a, flush=True)


# ============================================================== profile
DEFAULT_BUILD = {
    "width": 720, "height": 1280, "fps": 30,
    "shots": {"median_s": 2.2, "p10_s": 1.4, "p90_s": 3.0, "first_cut_s": 2.0},
    "camera": {"locked_share": 0.1, "fast_then_settle_share": 0.6, "front_share": 0.65, "shake_w": 0.004,
               "zoom_in_share": 0.5, "zoom_out_share": 0.2},
    "palette": ["#2b1a3d", "#e8505b", "#f9d56e", "#14b1ab", "#f3ecc2", "#0b0b14"],
    "exposure": {"L_mean": 45.0, "contrast_L_std": 20.0, "chroma_mean": 30.0, "warmth": 0.3},
    "captions": {"present": True, "y_centre": 0.78, "height_share": 0.045, "words_per_card": 2},
}


class Profile:
    """profile.json -> numbers for the build. Looks in $COPYSTYLE_PROFILE, then profile.json next to film.py."""

    def __init__(self, film_dir):
        self.path = None
        cands = [os.environ.get("COPYSTYLE_PROFILE"), os.path.join(film_dir, "profile.json")]
        self.data = {}
        for c in cands:
            if c and os.path.exists(c):
                self.path = os.path.abspath(c)
                self.data = json.load(open(c))
                break
        b = json.loads(json.dumps(DEFAULT_BUILD))
        for k, v in (self.data.get("build") or {}).items():
            if isinstance(v, dict) and isinstance(b.get(k), dict):
                b[k].update({kk: vv for kk, vv in v.items() if vv is not None})
            elif v is not None and v != []:
                b[k] = v
        self.b = b
        log("PROFILE %s" % (self.path or "none found: kit defaults (set COPYSTYLE_PROFILE or put profile.json next to film.py)"))

    def get(self, group, key, default=None):
        v = self.b.get(group, {})
        v = v.get(key) if isinstance(v, dict) else None
        return default if v is None else v

    # ---- colours
    def palette(self):
        return list(self.b.get("palette") or DEFAULT_BUILD["palette"])

    def col(self, i, strength=1.0):
        """palette entry i (wraps) as linear RGBA, for Blender colour sockets"""
        p = self.palette()
        return hex_lin(p[i % len(p)], strength)

    def darkest(self):
        return min(self.palette(), key=lambda h: sum(hex_rgb(h)))

    def lightest(self):
        return max(self.palette(), key=lambda h: sum(hex_rgb(h)))

    # ---- pacing
    def shot_lengths(self, n, seed=0):
        """n shot lengths (s) spread over the profile's 10/50/90 percentiles, deterministic"""
        p10, p50, p90 = (self.get("shots", "p10_s", 1.4), self.get("shots", "median_s", 2.2), self.get("shots", "p90_s", 3.0))

        def q(u):
            if u <= 0.5:
                return p10 + (p50 - p10) * (u - 0.1) / 0.4
            return p50 + (p90 - p50) * (u - 0.5) / 0.4
        return [max(0.5, q(0.05 + 0.9 * ((i * 0.6180339887 + 0.31 + seed * 0.137) % 1.0))) for i in range(n)]

    # ---- camera
    def whip_params(self):
        """tau for whip() so the share of a move done in its first quarter equals the profile's front_share"""
        f = min(0.95, max(0.3, self.get("camera", "front_share", 0.65)))
        best = (9, 0.07)
        for i in range(1, 120):
            tau = i * 0.005
            share = whip(0.25, tau) / whip(1.0, tau)
            best = min(best, (abs(share - f), tau))
        return {"tau": best[1], "creep": 0.18}

    def move_kind(self, i):
        """'locked' | 'whip' | 'steady' for shot i, in the proportions the profile measured (deterministic)"""
        lk = self.get("camera", "locked_share", 0.1)
        wh = self.get("camera", "fast_then_settle_share", 0.6)
        u = (i * 0.6180339887 + 0.5) % 1.0
        return "locked" if u < lk else ("whip" if u < lk + wh else "steady")

    def shake_angle(self, lens_mm, sensor=None):
        """profile shake (RMS, in frame widths) -> camera rotation jitter amplitude in radians. The camera uses
        Blender's default sensor (36 x 24 mm) with the fit on the long side of the frame."""
        w = self.get("camera", "shake_w", 0.004)
        W, H = float(self.b["width"]), float(self.b["height"])
        long_mm = sensor or (24.0 if H > W else 36.0)        # vertical fit uses sensor_height (24 mm)
        width_mm = long_mm * (W / H if H > W else 1.0)
        hfov = 2 * math.atan(width_mm / (2 * lens_mm))
        return w * hfov * 1.6

    # ---- captions (for tools/captions.py and encode; kept here so a film can also draw them itself)
    def caption_px(self, cap_ratio=0.72):
        return int(round(self.get("captions", "height_share", 0.045) * self.b["height"] / cap_ratio))


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def hex_lin(h, strength=1.0):
    def lin(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(c) * strength for c in hex_rgb(h))
    return (r, g, b, 1.0)


# ============================================================== shot table
def make_shots(spec, fps, profile=None, cut_times=None, total_s=None):
    """spec: list of (name, set) or (name, set, seconds). Lengths come, in this order, from:
    cut_times (list of start times in s, e.g. narration line starts minus 0.09 s), the seconds in the spec,
    or the profile's shot-length distribution. Returns dicts with name, set, f0, f1 (inclusive), T (s)."""
    n = len(spec)
    if cut_times:
        starts = list(cut_times)
        end = total_s if total_s else starts[-1] + (profile.get("shots", "median_s", 2.2) if profile else 2.2)
    else:
        lens = profile.shot_lengths(n) if profile else [2.2] * n
        lens = [s[2] if len(s) > 2 and s[2] else lens[i] for i, s in enumerate(spec)]
        starts = [sum(lens[:i]) for i in range(n)]
        end = sum(lens)
    shots = []
    for i, s in enumerate(spec):
        f0 = int(round(starts[i] * fps)) + 1
        f1 = int(round(starts[i + 1] * fps)) if i + 1 < n else int(round(end * fps))
        shots.append(dict(name=s[0], set=s[1], i=i, f0=f0, f1=f1, T=(f1 - f0 + 1) / float(fps)))
    return shots


def voice_cuts(film_dir, n):
    """cut times from voice/timing.json (one narration line per shot): each line start minus 0.09 s, so the picture
    changes just before the word. Returns (cut_times, total_s) or (None, None) when there is no timing file or the
    number of lines is not the number of shots."""
    p = os.path.join(film_dir, "voice", "timing.json")
    if not os.path.exists(p):
        return None, None
    t = json.load(open(p))
    lines = t.get("lines", [])
    if len(lines) != n:
        log("VOICE timing has %d lines for %d shots: lengths come from the profile instead" % (len(lines), n))
        return None, None
    starts = [0.0] + [max(0.0, ln["start"] - 0.09) for ln in lines[1:]]
    return starts, float(t.get("duration", starts[-1] + 2.0)) + 0.6


def shot_of(shots, frame):
    for s in shots:
        if s["f0"] <= frame <= s["f1"]:
            return s
    raise SystemExit("frame %d is outside the film (1..%d)" % (frame, shots[-1]["f1"]))


# ============================================================== easing: the camera language
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def lerp(a, b, t):
    return a + (b - a) * t


def smooth(x):
    x = clamp(x)
    return x * x * x * (x * (x * 6 - 15) + 10)


def ease(t, a, b):
    return smooth((t - a) / float(b - a))


def spring(u, tau=0.07, beta=1.25):
    """0 -> 1 fast with a small overshoot (about 8 %) and settle. tau is in units of u."""
    if u <= 0:
        return 0.0
    a = u / tau
    return 1.0 - math.exp(-a) * (math.cos(beta * a) + math.sin(beta * a) / beta)


def whip(u, tau=0.07, creep=0.18, beta=1.25):
    """whip move that settles: most of the distance in the first quarter, then a slow creep to 1 at u = 1."""
    u = max(0.0, u)
    return (1.0 - creep) * spring(u, tau, beta) + creep * min(u, 1.2)


def expo_io(u):
    u = clamp(u)
    return 0.5 * 2 ** (20 * u - 10) if u < 0.5 else 1 - 0.5 * 2 ** (-20 * u + 10)


def back_out(u, s=1.9):
    u = clamp(u) - 1.0
    return u * u * ((s + 1) * u + s) + 1.0


def shake(t, seed, amp):
    """deterministic handheld noise: sums of a few slow sines, amplitude amp"""
    if os.environ.get("NOSHAKE"):
        return Vector((0, 0, 0))
    s = seed * 1.713
    return Vector((math.sin(t * 5.1 + s) + 0.6 * math.sin(t * 8.7 + 2.1 * s) + 0.3 * math.sin(t * 13.3 + s * 0.7),
                   math.sin(t * 4.3 + 1.3 * s) + 0.6 * math.sin(t * 9.9 + 0.4 * s),
                   math.sin(t * 5.7 + 2.9 * s) + 0.6 * math.sin(t * 7.9 + 1.7 * s) + 0.3 * math.sin(t * 12.1 + s))) * (amp / 1.9)


def orbit(c, az, el, d):
    """point at distance d from c, azimuth az (deg, 0 = in front on -Y), elevation el (deg)"""
    return c + Vector((math.sin(rad(az)) * math.cos(rad(el)), -math.cos(rad(az)) * math.cos(rad(el)), math.sin(rad(el)))) * d


# ============================================================== scene
def new_scene(profile, pct=None):
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.lights, bpy.data.cameras, bpy.data.curves, bpy.data.worlds):
        for d in list(coll):
            coll.remove(d)
    scene = bpy.context.scene
    r = scene.render
    r.resolution_x, r.resolution_y = profile.b["width"], profile.b["height"]
    r.resolution_percentage = int(pct or os.environ.get("PCT", "100"))
    r.fps = int(profile.b["fps"])
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    r.image_settings.compression = 30
    try:
        bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
    except Exception:
        pass
    cd = bpy.data.cameras.new("cam")
    cd.sensor_fit = "VERTICAL" if profile.b["height"] > profile.b["width"] else "HORIZONTAL"
    cam = bpy.data.objects.new("cam", cd)
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.rotation_mode = "QUATERNION"
    rig = bpy.data.objects.new("rig", None)
    scene.collection.objects.link(rig)
    rig.rotation_mode = "QUATERNION"
    return scene, cam, rig


def link(ob):
    bpy.context.scene.collection.objects.link(ob)
    return ob


def key(ob, path, f):
    ob.keyframe_insert(path, frame=f)


# ============================================================== materials
def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    return m, nt, nt.nodes, nt.links


def N(nodes, typ, **kw):
    n = nodes.new(typ)
    for k, v in kw.items():
        setattr(n, k, v)
    return n


def sock(coll, ident):
    """a socket by identifier: ShaderNodeMix has several sockets with the same name (A_Color, B_Color,
    Factor_Float, Result_Color are the identifiers of the colour mode)"""
    for x in coll:
        if x.identifier == ident:
            return x
    raise KeyError(ident)


def math_node(nodes, links, op, a, b=None, clamp_=False):
    m = N(nodes, "ShaderNodeMath", operation=op)
    m.use_clamp = clamp_
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            m.inputs[i].default_value = v
        else:
            links.new(v, m.inputs[i])
    return m.outputs[0]


def maprange(nodes, links, v, a, b, c, d, smoothstep=False):
    m = N(nodes, "ShaderNodeMapRange")
    if smoothstep:
        m.interpolation_type = "SMOOTHSTEP"
    links.new(v, m.inputs["Value"])
    for k, x in zip(("From Min", "From Max", "To Min", "To Max"), (a, b, c, d)):
        m.inputs[k].default_value = x
    return m.outputs[0]


def emit_mat(name, color, strength=1.0):
    m, nt, nodes, links = new_mat(name)
    out = N(nodes, "ShaderNodeOutputMaterial")
    em = N(nodes, "ShaderNodeEmission")
    em.inputs["Color"].default_value = color
    em.inputs["Strength"].default_value = strength
    links.new(em.outputs[0], out.inputs[0])
    return m


def principled(name, color, rough=0.5, metal=0.0, sss=0.0, sss_radius=(1.0, 0.3, 0.2), coat=0.0, emission=None):
    m, nt, nodes, links = new_mat(name)
    out = N(nodes, "ShaderNodeOutputMaterial")
    b = N(nodes, "ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = color
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if sss:
        b.inputs["Subsurface Weight"].default_value = sss
        b.inputs["Subsurface Radius"].default_value = sss_radius
    if coat:
        b.inputs["Coat Weight"].default_value = coat
    if emission:
        b.inputs["Emission Color"].default_value = emission[0]
        b.inputs["Emission Strength"].default_value = emission[1]
    links.new(b.outputs[0], out.inputs[0])
    return m


def world_color(color, strength=1.0):
    w = bpy.data.worlds.new("W")
    bpy.context.scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = color
    bg.inputs["Strength"].default_value = strength
    return w


# ============================================================== lights that turn with the camera
def macro_rig(rig, scale=1.0, power=1.0, warm=(1.0, 0.86, 0.74)):
    """key / two rims / top / fill as children of the rig, which sits on the subject and copies the camera's
    rotation each frame, so every angle keeps a rim and a readable front. Rig space: x right, y up, z toward
    the camera. Watts are for a subject about 1 unit across; light power goes with the square of scale."""
    gk = float(os.environ.get("KEYL", "1")); gr = float(os.environ.get("RIML", "1")); gf = float(os.environ.get("FILL", "1"))

    def area(name, loc, size, watts, color, spec=1.0, shadow=True):
        ld = bpy.data.lights.new(name, "AREA")
        ld.shape = "DISK"; ld.size = size * scale; ld.energy = watts * power * scale * scale
        ld.color = color; ld.volume_factor = 0.0; ld.specular_factor = spec; ld.use_shadow = shadow
        o = link(bpy.data.objects.new(name, ld))
        o.parent = rig; o.location = Vector(loc) * scale
        o.rotation_euler = (-Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        return o
    area("RimL", (-3.0, 2.2, -3.4), 2.4, 900 * gr, warm)
    area("RimR", (3.2, 0.6, -3.0), 2.6, 620 * gr, (1.0, 0.70, 0.55))
    area("Top", (0.3, 4.2, -0.8), 3.0, 260 * gr, (1.0, 0.80, 0.70))
    area("Key", (-2.4, 1.8, 3.6), 2.6, 330 * gk, (1.0, 0.95, 0.90))
    area("Fill", (2.6, -1.2, 3.2), 3.5, 60 * gf, (1.0, 0.78, 0.80), spec=0.3, shadow=False)


def glow_card(rig, cols, at=(0.8, 0.6, -15.0), size=34.0, scale=1.0):
    """an emissive plane with a spherical gradient behind the subject on the camera-following rig: a coloured bloom
    in the depth so the background is never empty, at no render cost (no volume). cols = (dark, mid, bright) RGBA.
    Gotcha: Generated coordinates of a flat plane have z = 0, so the mapping uses scale (2, 2, 0)."""
    bpy.ops.mesh.primitive_plane_add(size=1)
    card = bpy.context.active_object
    card.name = "glowcard"; card.parent = rig
    card.location = Vector(at) * scale; card.scale = (size * scale, size * scale, 1)
    card.visible_shadow = False
    m, nt, nodes, links = new_mat("glowcard")
    out = N(nodes, "ShaderNodeOutputMaterial"); em = N(nodes, "ShaderNodeEmission"); tc = N(nodes, "ShaderNodeTexCoord")
    gr = N(nodes, "ShaderNodeTexGradient"); gr.gradient_type = "SPHERICAL"
    mp = N(nodes, "ShaderNodeMapping")
    mp.inputs["Location"].default_value = (-1, -1, 0); mp.inputs["Scale"].default_value = (2, 2, 0)
    links.new(tc.outputs["Generated"], mp.inputs["Vector"]); links.new(mp.outputs[0], gr.inputs["Vector"])
    nz = N(nodes, "ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3.0; nz.inputs["Detail"].default_value = 3.0
    links.new(tc.outputs["Generated"], nz.inputs["Vector"])
    f = math_node(nodes, links, "MULTIPLY", math_node(nodes, links, "POWER", gr.outputs["Fac"], 2.6),
                  maprange(nodes, links, nz.outputs[0], 0.25, 0.75, 0.55, 1.2))
    ramp = N(nodes, "ShaderNodeValToRGB"); cr = ramp.color_ramp
    cr.elements[0].position = 0.0; cr.elements[0].color = cols[0]
    cr.elements[1].position = 0.80; cr.elements[1].color = cols[2]
    e_ = cr.elements.new(0.28); e_.color = cols[1]
    links.new(f, ramp.inputs[0]); links.new(ramp.outputs[0], em.inputs["Color"])
    links.new(em.outputs[0], out.inputs[0])
    card.data.materials.append(m)
    return card


# ============================================================== camera keying
def key_camera(cam, rig, camfn, frames, f0, fps, seed=1, profile=None, state=None):
    """camfn(t, T, state) -> dict(pos, aim, lens, fstop, focus[, roll deg, amp metres, rig, rig_fixed]).
    t is shot-local time in seconds. Keys location, rotation, lens and focus distance on every frame given (pass one
    extra frame each side of the rendered range for motion blur). Shake: c['amp'] metres of positional noise, plus
    the profile's measured shake as rotation jitter."""
    cd = cam.data
    cd.dof.use_dof = True
    prevq = None
    for f in frames:
        tl = (f - f0) / float(fps)
        c = camfn(tl, None, state)
        amp = c.get("amp", 0.0)
        pos = c["pos"] + shake(tl, seed, amp)
        aim = c["aim"] + shake(tl, seed + 40, amp * 0.9)
        q = (pos - aim).to_track_quat("Z", "Y") @ Quaternion((0, 0, 1), rad(c.get("roll", 0.0)))
        if profile is not None and not c.get("locked"):
            ang = profile.shake_angle(c["lens"])
            j = shake(tl * 1.3, seed + 80, ang)
            q = q @ Euler((j.x, j.y, 0.0)).to_quaternion()
        if prevq is not None and prevq.dot(q) < 0:
            q = -q
        prevq = q.copy()
        cam.location = pos; cam.rotation_quaternion = q
        cd.lens = c["lens"]; cd.dof.aperture_fstop = c.get("fstop", 4.0)
        cd.dof.focus_distance = max(0.02, (c.get("focus", aim) - pos).dot((aim - pos).normalized()))
        key(cam, "location", f); key(cam, "rotation_quaternion", f)
        cd.keyframe_insert("lens", frame=f); cd.keyframe_insert("dof.focus_distance", frame=f)
        if rig is not None:
            rig.location = c.get("rig", c["aim"])
            rig.rotation_quaternion = Quaternion() if c.get("rig_fixed") else q
            key(rig, "location", f); key(rig, "rotation_quaternion", f)


def move(u, kind, wp):
    """0..1 progress of a camera move of the given kind ('whip' | 'steady' | 'locked') at shot fraction u"""
    if kind == "locked":
        return 0.0
    if kind == "steady":
        return smooth(u) * 0.3 + u * 0.7
    return whip(u, wp["tau"], wp["creep"])


# ============================================================== flat shapes (filled 2D curves)
def _curve_obj(name, splines, mat, z=0.0, bevel=0.0, extrude=0.0):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "2D"; cu.fill_mode = "BOTH"; cu.resolution_u = 24
    cu.extrude = extrude; cu.bevel_depth = bevel
    for pts, cyclic in splines:
        sp = cu.splines.new("POLY")
        sp.points.add(len(pts) - 1)
        for p, (x, y) in zip(sp.points, pts):
            p.co = (x, y, 0.0, 1.0)
        sp.use_cyclic_u = cyclic
    ob = link(bpy.data.objects.new(name, cu))
    ob.location.z = z
    if mat:
        cu.materials.append(mat)
    return ob


def circle_pts(r, n=96, cx=0.0, cy=0.0):
    return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def rounded_rect_pts(w, h, r, n=12):
    r = min(r, w / 2, h / 2)
    pts = []
    for cx, cy, a0 in ((w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90), (-w / 2 + r, -h / 2 + r, 180), (w / 2 - r, -h / 2 + r, 270)):
        for i in range(n + 1):
            a = rad(a0 + 90.0 * i / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def shape(name, pts, mat, z=0.0, holes=()):
    """filled polygon (and optional holes: a ring is a circle with a smaller circle as hole)"""
    return _curve_obj(name, [(pts, True)] + [(h, True) for h in holes], mat, z)


def outline_of(name, pts, width, mat, z=-0.001):
    """a slightly larger copy behind the shape: the ink outline of cut-out and sticker looks"""
    cx = sum(p[0] for p in pts) / len(pts); cy = sum(p[1] for p in pts) / len(pts)
    grown = []
    for (x, y) in pts:
        dx, dy = x - cx, y - cy
        d = math.hypot(dx, dy) or 1.0
        grown.append((x + dx / d * width, y + dy / d * width))
    return _curve_obj(name, [(grown, True)], mat, z)


def stroke(name, pts, width, mat, z=0.0):
    """an open line as a flat ribbon (bevel of a 2D curve with fill)"""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "2D"; cu.fill_mode = "BOTH"; cu.bevel_depth = width / 2; cu.bevel_resolution = 2
    cu.use_fill_caps = True
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for p, (x, y) in zip(sp.points, pts):
        p.co = (x, y, 0.0, 1.0)
    ob = link(bpy.data.objects.new(name, cu))
    ob.location.z = z
    cu.materials.append(mat)
    return ob


def text(body, size, mat, align="CENTER", extrude=0.0, font=None):
    cu = bpy.data.curves.new("txt", "FONT")
    cu.body = body; cu.size = size; cu.align_x = align; cu.align_y = "CENTER"; cu.extrude = extrude
    if font and os.path.exists(font):
        cu.font = bpy.data.fonts.load(font)
    ob = link(bpy.data.objects.new("txt", cu))
    cu.materials.append(mat)
    return ob


# ============================================================== library characters (Rocketbox, MIT)
def import_character(folder):
    """import a Microsoft Rocketbox avatar folder (Export/<name>_facial.fbx + Textures/). The FBX stores texture paths
    of the authors' machine, so images are relinked by file name into <folder>/Textures; the FBX take is removed
    (it would snap the pose back every frame). Returns (armature, mesh) or None."""
    name = os.path.basename(folder.rstrip("/"))
    fbx = None
    for cand in ("Export/%s_facial.fbx" % name, "Export/%s.fbx" % name):
        if os.path.exists(os.path.join(folder, cand)):
            fbx = os.path.join(folder, cand); break
    if not fbx:
        log("CHARACTER not found in %s" % folder)
        return None
    bpy.ops.import_scene.fbx(filepath=fbx)
    tex = os.path.join(folder, "Textures")
    for im in bpy.data.images:
        base = os.path.basename(im.filepath.replace("\\", "/"))
        cand = os.path.join(tex, base)
        if base and not os.path.exists(bpy.path.abspath(im.filepath)) and os.path.exists(cand):
            im.filepath = cand; im.reload()
            if "normal" in base or "specular" in base or "opacity" in base:
                im.colorspace_settings.name = "Non-Color"
            im.alpha_mode = "CHANNEL_PACKED"
    arm = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
    body = next((o for o in bpy.data.objects if o.type == "MESH" and o.parent == arm), None)
    for o in (arm, body):
        if o is not None:
            o.animation_data_clear()
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    for m in bpy.data.materials:                        # alpha-cut hair / lashes keep depth order in EEVEE
        try:
            m.surface_render_method = "DITHERED"
        except Exception:
            pass
    log("CHARACTER %s" % os.path.basename(fbx))
    return arm, body


# ============================================================== render settings
def use_gpu(cycles):
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
    except Exception:
        cycles.device = "CPU"
        return "CPU"
    for kind in ("METAL", "OPTIX", "CUDA", "HIP", "ONEAPI"):
        try:
            prefs.compute_device_type = kind
        except Exception:
            continue
        prefs.get_devices()
        if any(d.type == kind for d in prefs.devices):
            for d in prefs.devices:
                d.use = (d.type == kind)
            cycles.device = "GPU"
            return kind
    cycles.device = "CPU"
    return "CPU"


def colour(view="AgX", look="AgX - Punchy", exposure=0.0):
    """Standard + 'Medium High Contrast' keeps saturated reds (macro); AgX Punchy for sun, sky and skin;
    Standard + 'None' for flat and painted work, so a hex colour comes out as that hex colour."""
    s = bpy.context.scene
    s.view_settings.view_transform = view
    try:
        s.view_settings.look = look
    except Exception as e:
        log("LOOK fail", e)
    s.view_settings.exposure = float(os.environ.get("EXPO", exposure))


def setup_cycles(spp=20, motion_blur=True):
    s = bpy.context.scene; r = s.render
    r.engine = "CYCLES"; c = s.cycles
    log("cycles device:", use_gpu(c))
    c.samples = int(os.environ.get("SAMPLES", spp)); c.use_adaptive_sampling = True; c.adaptive_threshold = 0.03
    c.use_denoising = True; c.denoiser = "OPENIMAGEDENOISE"
    try:
        c.denoising_use_gpu = True; c.denoising_prefilter = "FAST"
    except Exception:
        pass
    c.max_bounces = 6; c.diffuse_bounces = 2; c.glossy_bounces = 3; c.transparent_max_bounces = 16
    c.transmission_bounces = 4; c.sample_clamp_indirect = 6.0
    r.use_persistent_data = True
    r.use_motion_blur = motion_blur and os.environ.get("MB", "1") == "1"; r.motion_blur_shutter = 0.5


def setup_eevee(spp=36, motion_blur=True, raytrace=True):
    s = bpy.context.scene; r = s.render
    r.engine = "BLENDER_EEVEE"; e = s.eevee
    e.taa_render_samples = int(os.environ.get("SAMPLES", spp))
    if raytrace:
        e.use_raytracing = True; e.ray_tracing_method = "SCREEN"
        e.ray_tracing_options.resolution_scale = "2"; e.ray_tracing_options.trace_max_roughness = 0.5
    e.use_fast_gi = raytrace; e.use_shadows = True
    try:
        e.shadow_ray_count = 2; e.shadow_step_count = 6
    except Exception:
        pass
    e.use_bokeh_jittered = True; e.bokeh_overblur = 8.0; e.bokeh_max_size = 200.0
    e.motion_blur_steps = int(os.environ.get("MBSTEPS", "1")); e.motion_blur_max = 64
    r.use_motion_blur = motion_blur and os.environ.get("MB", "1") == "1"; r.motion_blur_shutter = 0.5


def bloom(threshold=2.0, strength=0.2, size=0.55):
    """Blender 5.x compositor: a node group with an output socket, glare settings are input sockets"""
    s = bpy.context.scene
    try:
        g = bpy.data.node_groups.new("Comp", "CompositorNodeTree")
        g.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        rl = g.nodes.new("CompositorNodeRLayers"); rl.scene = s
        gl = g.nodes.new("CompositorNodeGlare"); gl.inputs["Type"].default_value = "Bloom"
        gl.inputs["Threshold"].default_value = threshold; gl.inputs["Strength"].default_value = strength
        gl.inputs["Size"].default_value = size
        g.links.new(rl.outputs["Image"], gl.inputs["Image"])
        out = g.nodes.new("NodeGroupOutput"); g.links.new(gl.outputs["Image"], out.inputs[0])
        s.compositing_node_group = g; s.render.use_compositing = True
    except Exception as ex:
        log("COMP FAILED", ex)


# ============================================================== the CLI
def parse(shots):
    """-> (shot, FA, FB) for still/render; prints and exits for 'shots'"""
    if MODE == "shots":
        for s in shots:
            log("SHOT %s %-8s %4d %4d  %.2f s" % (s["name"], s["set"], s["f0"], s["f1"], s["T"]))
        log("TOTAL %d frames %.2f s" % (shots[-1]["f1"], shots[-1]["f1"] / float(bpy.context.scene.render.fps or 30)))
        sys.exit(0)
    if MODE == "still":
        f = int(ARGV[1]); s = shot_of(shots, f)
        return s, f, f
    if MODE == "render":
        a, b = int(ARGV[1]), int(ARGV[2]); s = shot_of(shots, a)
        if b > s["f1"]:
            raise SystemExit("render range must stay inside one shot (%s ends at %d)" % (s["name"], s["f1"]))
        return s, a, b
    raise SystemExit("usage: film.py -- shots | still <frame> <out.png> | render <a> <b> <dir>")


def run(fa, fb, name="", apply=None):
    """render the still or the range. apply(frame) is called before each frame when given (python-driven
    animation: no motion blur, every frame rendered as a still); otherwise keyframes + one animation render."""
    s = bpy.context.scene; r = s.render
    if MODE == "still":
        out = os.path.abspath(ARGV[2]); os.makedirs(os.path.dirname(out), exist_ok=True)
        s.frame_set(fa)
        if apply:
            apply(fa)
        r.filepath = out; t = time.time()
        bpy.ops.render.render(write_still=True)
        log("FRAMETIME %d %.1f" % (fa, time.time() - t))
        return
    d = os.path.abspath(ARGV[3]); os.makedirs(d, exist_ok=True); ts = time.time()
    if apply:
        for f in range(fa, fb + 1):
            t = time.time(); s.frame_set(f); apply(f)
            r.filepath = os.path.join(d, "f_%04d.png" % f)
            bpy.ops.render.render(write_still=True)
            log("FRAMETIME %d %.1f" % (f, time.time() - t))
    else:
        tl = [time.time()]

        def post(sc, *a):
            log("FRAMETIME %d %.1f" % (sc.frame_current, time.time() - tl[0])); tl[0] = time.time()
        bpy.app.handlers.render_post.append(post)
        s.frame_start, s.frame_end = fa, fb
        r.filepath = os.path.join(d, "f_")
        bpy.ops.render.render(animation=True)
    log("ANIMTIME %s %.1f s for %d frames" % (name, time.time() - ts, fb - fa + 1))
