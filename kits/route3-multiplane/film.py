"""route 3 kit: 2.5D multiplane of drawn layers (cut-out animation over painted backgrounds), built from nothing.

  blender -b --factory-startup -P film.py -- shots | still <frame> <out.png> | render <a> <b> <dir>
  (normally through <skill>/scripts/film.sh, which holds the one-render-at-a-time lock)

Flat painted layers (filled curves with a brush-grain emission material and an ink outline) stand at different
depths; a perspective camera trucks across them, so near layers slide faster than far ones (parallax), and depth
of field softens what is not the subject. The character is a cut-out puppet: flat parts on pivots, keyed rotations.
No image files and no Pillow are needed. For hand-painted texture layers see recipes/doodle-history (Pillow pre-step).

How the profile drives it (profile.json next to this file or $ANIMSTYLE_PROFILE):
  build.palette   sky = lightest, far layers = mid colours, near layers and ink = darkest
  build.shots     shot lengths; build.camera: whip tau, move kinds, measured shake as rotation jitter
  build.focus     centre_border_sharpness > 2 means shallow focus: the f-stop opens up
env: PCT, SAMPLES (EEVEE, default 24), MB=0, NOSHAKE=1, GRAIN (paint grain, default 0.10), FSTOP
"""
import bpy, os, sys, math
from mathutils import Vector
HERE = os.path.dirname(os.path.abspath(__file__))
for p in (HERE, os.path.join(HERE, "..", "common"), os.path.join(os.environ.get("ANIMSTYLE_HOME", ""), "kits", "common")):
    if os.path.exists(os.path.join(p, "animstyle_bpy.py")):
        sys.path.insert(0, p); break
import animstyle_bpy as A

P = A.Profile(HERE)
FPS = int(P.b["fps"])
SPEC = [("s01", "valley"), ("s02", "walker")]
CUTS, TOTAL = A.voice_cuts(HERE, len(SPEC))          # narration line starts, when voice/timing.json exists
SHOTS = A.make_shots(SPEC, FPS, P, CUTS, TOTAL)
SHOT, FA, FB = A.parse(SHOTS)
scene, cam, rig = A.new_scene(P)
SN, SET, F0, F1, T = SHOT["name"], SHOT["set"], SHOT["f0"], SHOT["f1"], SHOT["T"]
A.log("BUILD shot %s set %s frames %d-%d" % (SN, SET, F0, F1))
GRAIN = float(os.environ.get("GRAIN", "0.10"))

pal = sorted(P.palette(), key=lambda h: sum(A.hex_rgb(h)))      # dark -> light
INK = pal[0]
SKY = pal[-1]
MIDS = pal[1:-1] or pal


def painted(name, hexcol, grain=GRAIN, streak=8.0, seed=0.0):
    """flat emission colour with brush grain: two noises, one stretched into strokes, multiply the colour by
    1 +- grain. Under Standard / None the base colour comes out as the hex value."""
    m, nt, nodes, links = A.new_mat(name)
    out = A.N(nodes, "ShaderNodeOutputMaterial"); e = A.N(nodes, "ShaderNodeEmission")
    tc = A.N(nodes, "ShaderNodeTexCoord"); mp = A.N(nodes, "ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, streak, 1.0); mp.inputs["Location"].default_value = (seed, seed * 2, 0)
    links.new(tc.outputs["Object"], mp.inputs["Vector"])
    n1 = A.N(nodes, "ShaderNodeTexNoise"); n1.inputs["Scale"].default_value = 2.2; n1.inputs["Detail"].default_value = 6.0
    n1.inputs["Distortion"].default_value = 0.6; links.new(mp.outputs[0], n1.inputs["Vector"])
    n2 = A.N(nodes, "ShaderNodeTexNoise"); n2.inputs["Scale"].default_value = 40.0; n2.inputs["Detail"].default_value = 2.0
    links.new(tc.outputs["Object"], n2.inputs["Vector"])
    g = A.math_node(nodes, links, "ADD", A.math_node(nodes, links, "MULTIPLY", n1.outputs["Fac"], 0.7),
                    A.math_node(nodes, links, "MULTIPLY", n2.outputs["Fac"], 0.3))
    k = A.maprange(nodes, links, g, 0.3, 0.7, 1.0 - grain, 1.0 + grain)
    mix = A.N(nodes, "ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"
    A.sock(mix.inputs, "Factor_Float").default_value = 1.0
    A.sock(mix.inputs, "A_Color").default_value = A.hex_lin(hexcol)
    links.new(k, A.sock(mix.inputs, "B_Color"))
    links.new(A.sock(mix.outputs, "Result_Color"), e.inputs["Color"]); links.new(e.outputs[0], out.inputs[0])
    return m


INKM = A.emit_mat("ink", A.hex_lin(INK))


def layer(name, pts, hexcol, depth, outline=0.06, seed=0.0, parent=None):
    """one cut-out on the multiplane: XZ plane at y = depth (bigger = farther), ink outline behind it"""
    ob = A.shape(name, pts, painted(name, hexcol, seed=seed))
    ob.rotation_euler = (math.radians(90), 0, 0)
    ob.location = (0, depth, 0)
    if outline:
        o = A.outline_of(name + "_ink", pts, outline, INKM, z=-0.004)
        o.parent = ob
    if parent:
        ob.parent = parent
    return ob


def hills(n, w, base, amp, seed):
    pts = [(-w / 2, base - 20)]
    for i in range(n + 1):
        x = -w / 2 + w * i / n
        y = base + amp * (0.6 * math.sin(i * 0.9 + seed) + 0.4 * math.sin(i * 2.3 + seed * 1.7))
        pts.append((x, y))
    pts.append((w / 2, base - 20))
    return pts


def tree(x, base, h, col, depth, seed):
    trunk = layer("trunk%d" % seed, A.rounded_rect_pts(0.12 * h, 0.5 * h, 0.04 * h), INK, depth, outline=0)
    trunk.location = (x, depth, base + 0.25 * h)
    crown = layer("crown%d" % seed, [(math.cos(a) * 0.32 * h * (1 + 0.12 * math.sin(5 * a + seed)),
                                      math.sin(a) * 0.4 * h * (1 + 0.12 * math.sin(5 * a + seed)))
                                     for a in [2 * math.pi * i / 40 for i in range(40)]], col, depth - 0.01, 0.05, seed)
    crown.location = (x, depth - 0.01, base + 0.75 * h)


def backdrop():
    sky = layer("sky", A.rounded_rect_pts(60, 40, 0.1), SKY, 30.0, outline=0, seed=1.0)
    sky.location.z = 6
    sun = layer("sun", A.circle_pts(1.6), MIDS[-1], 29.0, outline=0)
    sun.location = (3.5, 29.0, 9.0)
    layer("far", hills(24, 70, 2.5, 1.2, 0.3), MIDS[-1 % len(MIDS)], 22.0, outline=0.08, seed=2.0)
    layer("mid", hills(18, 50, 0.6, 0.8, 1.9), MIDS[len(MIDS) // 2], 12.0, outline=0.06, seed=3.0)
    for i, x in enumerate((-6.0, -3.2, 2.6, 5.4, 8.0)):
        tree(x, 0.4, 2.2 + 0.5 * math.sin(i * 1.7), MIDS[0], 11.5, i + 1)
    layer("near", hills(12, 30, -1.4, 0.35, 4.1), MIDS[0], 5.0, outline=0.05, seed=4.0)
    fg = layer("fg", hills(10, 16, -3.0, 0.5, 6.0), INK, 1.2, outline=0, seed=5.0)


def puppet(x, base, s=1.0):
    """cut-out walker: parts on pivots (empties), keyed per frame. Returns the root empty."""
    root = A.link(bpy.data.objects.new("puppet", None)); root.location = (x, 3.0, base)

    def part(name, pts, col, pivot, parent, z=0.0):
        piv = A.link(bpy.data.objects.new(name + "_pivot", None)); piv.parent = parent; piv.location = pivot
        ob = A.shape(name, pts, painted(name, col, grain=0.05))
        ob.rotation_euler = (math.radians(90), 0, 0); ob.location = (0, -z, 0); ob.parent = piv
        o = A.outline_of(name + "_ink", pts, 0.03 * s, INKM, z=-0.004); o.parent = ob
        return piv
    legL = part("legL", A.rounded_rect_pts(0.16 * s, 0.7 * s, 0.07 * s), INK, (0, 0, 0.75 * s), root, z=-0.02)
    legR = part("legR", A.rounded_rect_pts(0.16 * s, 0.7 * s, 0.07 * s), INK, (0, 0, 0.75 * s), root, z=0.02)
    for lg in (legL, legR):
        lg.children[0].location.z = -0.33 * s
    body = part("body", A.rounded_rect_pts(0.5 * s, 0.8 * s, 0.2 * s), MIDS[len(MIDS) // 2], (0, 0, 1.1 * s), root)
    head = part("head", A.circle_pts(0.24 * s), SKY, (0, 0, 0.62 * s), body, z=0.01)
    arm = part("arm", A.rounded_rect_pts(0.13 * s, 0.6 * s, 0.06 * s), MIDS[0], (0.05 * s, 0, 0.3 * s), body, z=0.03)
    arm.children[0].location.z = -0.27 * s
    return root, legL, legR, body, head, arm


backdrop()
STATE = {}
if SET == "walker":
    STATE["puppet"] = puppet(-1.0, -0.9, 1.0)
    root, legL, legR, body, head, arm = STATE["puppet"]
    for f in range(FA - 1, FB + 2):                  # walk cycle, a pure function of the frame
        t = (f - F0) / float(FPS); ph = t * 2 * math.pi * 1.6
        root.location.x = -1.0 + 0.9 * t
        root.location.z = -0.9 + 0.04 * abs(math.sin(ph))
        legL.rotation_euler = (0, math.radians(28) * math.sin(ph), 0)
        legR.rotation_euler = (0, -math.radians(28) * math.sin(ph), 0)
        arm.rotation_euler = (0, -math.radians(24) * math.sin(ph), 0)
        head.rotation_euler = (0, math.radians(4) * math.sin(ph * 0.5), 0)
        for o, pth in ((root, "location"), (legL, "rotation_euler"), (legR, "rotation_euler"), (arm, "rotation_euler"),
                       (head, "rotation_euler")):
            A.key(o, pth, f)

# ------------------------------------------------------------------ camera: perspective truck across the planes
WP = P.whip_params()
KIND = P.move_kind(SHOT["i"])
dof_deep = (P.get("focus", "centre_border_sharpness", 2.0) or 2.0) < 2.0
FST = float(os.environ.get("FSTOP", 11.0 if dof_deep else 2.8))
A.log("CAMERA %s move=%s whip tau=%.3f f/%.1f" % (SN, KIND, WP["tau"], FST))


def camfn(t, _T, st):
    u = A.move(t / T, KIND, WP)
    if SET == "valley":
        pos = Vector((A.lerp(-3.0, 1.5, u), -9.0, A.lerp(1.6, 0.9, u))); aim = pos + Vector((0.6, 12.0, 0.4)); focus = Vector((0, 12, 0))
    else:
        px = st["puppet"][0].location.x if st else 0.0
        pos = Vector((A.lerp(-2.2, 0.2, u), A.lerp(-4.6, -3.6, u), 0.2)); aim = Vector((A.lerp(-1.2, 0.0, u), 3.0, 0.1)); focus = Vector((0, 3.0, 0))
    return {"pos": pos, "aim": aim, "lens": 40, "fstop": FST, "focus": focus}


A.key_camera(cam, None, camfn, range(FA - 1, FB + 2), F0, FPS, seed=SHOT["i"] + 3, profile=P, state=STATE)
cam.data.clip_end = 200
A.colour("Standard", "None", 0.0)
A.setup_eevee(24, motion_blur=True, raytrace=False)
A.bloom(threshold=1.5, strength=0.15, size=0.6)
A.run(FA, FB, SN)
