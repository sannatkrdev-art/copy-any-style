"""route 4 kit: flat 2D vector motion graphics (shapes, icons, gradients, glows), built from nothing in Blender.

  blender -b --factory-startup -P film.py -- shots | still <frame> <out.png> | render <a> <b> <dir>
  (normally through <skill>/scripts/film.sh, which holds the one-render-at-a-time lock)

Why Blender for flat work: the same shot table, camera language, render wrapper, captions, sound mix and check loop as
the 3D routes; emission-only shapes under the Standard view transform come out as the exact hex colours; glow,
blur and a little 3D tilt are free. A browser/SVG tool would be lighter, but would be a second pipeline to keep.

How the profile drives it (profile.json next to this file or $ANIMSTYLE_PROFILE):
  build.palette        background gradient = darkest colour -> second colour, shapes take the rest in order
  build.shots          shot lengths when SHOTS gives none (p10 / median / p90)
  build.camera         whip tau from front_share, locked / whip / steady per shot from the measured shares,
                       measured shake as rotation jitter
  build.exposure       not used for emission shapes (they are exact); check colour with scripts/still_stats.py
Replace the three demo sets (title, chart, icon) with your own; keep the structure.
env: PCT (resolution %), SAMPLES (EEVEE, default 16), MB=0, NOSHAKE=1, GLOW (bloom strength, default 0.35)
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
# ------------------------------------------------------------------ shot table: (name, set[, seconds])
SPEC = [("s01", "title"), ("s02", "chart"), ("s03", "icon")]
CUTS, TOTAL = A.voice_cuts(HERE, len(SPEC))          # narration line starts, when voice/timing.json exists
SHOTS = A.make_shots(SPEC, FPS, P, CUTS, TOTAL)
SHOT, FA, FB = A.parse(SHOTS)
scene, cam, rig = A.new_scene(P)
SN, SET, F0, F1, T = SHOT["name"], SHOT["set"], SHOT["f0"], SHOT["f1"], SHOT["T"]
A.log("BUILD shot %s set %s frames %d-%d" % (SN, SET, F0, F1))

# orthographic camera looking down -Y at the XZ plane; 1 unit = 1/10 of the frame height
cam.data.type = "ORTHO"
H_UNITS = 10.0
cam.data.ortho_scale = H_UNITS  # with vertical sensor fit this is the frame height
ASPECT = P.b["width"] / float(P.b["height"])
W_UNITS = H_UNITS * ASPECT
pal = P.palette()
dark = P.darkest()
# shape colours: the other palette entries, the ones that stand out most from the background first
rest = sorted([c for c in pal if c != dark] or pal,
              key=lambda h: -sum(abs(a - b) for a, b in zip(A.hex_rgb(h), A.hex_rgb(dark))))


def em(name, hexcol, strength=1.0):
    return A.emit_mat(name, A.hex_lin(hexcol), strength)


def place(ob, x, z, depth=0.0):
    """design space: x right, z up, depth toward the camera (draw order)"""
    ob.rotation_euler = (math.radians(90), 0, 0)  # curves live in XY; stand them up into XZ, facing -Y
    ob.location = (x, -depth, z)
    return ob


def background():
    bpy.ops.mesh.primitive_plane_add(size=1)
    bg = bpy.context.active_object
    bg.rotation_euler = (math.radians(90), 0, 0); bg.location = (0, 5, 0); bg.scale = (W_UNITS * 1.6, H_UNITS * 1.6, 1)
    m, nt, nodes, links = A.new_mat("bg")
    out = A.N(nodes, "ShaderNodeOutputMaterial"); e = A.N(nodes, "ShaderNodeEmission"); tc = A.N(nodes, "ShaderNodeTexCoord")
    sep = A.N(nodes, "ShaderNodeSeparateXYZ"); links.new(tc.outputs["Generated"], sep.inputs[0])
    ramp = A.N(nodes, "ShaderNodeValToRGB"); cr = ramp.color_ramp
    cr.elements[0].color = A.hex_lin(dark); cr.elements[1].color = A.hex_lin(rest[0], 0.55)
    # soft radial vignette on top of the vertical gradient
    d = A.math_node(nodes, links, "ADD", A.math_node(nodes, links, "POWER", A.math_node(nodes, links, "SUBTRACT", sep.outputs[0], 0.5), 2.0),
                    A.math_node(nodes, links, "POWER", A.math_node(nodes, links, "SUBTRACT", sep.outputs[1], 0.55), 2.0))
    f = A.math_node(nodes, links, "SUBTRACT", 1.0, A.math_node(nodes, links, "MULTIPLY", d, 2.4), clamp_=True)
    links.new(f, ramp.inputs[0]); links.new(ramp.outputs[0], e.inputs["Color"]); links.new(e.outputs[0], out.inputs[0])
    bg.data.materials.append(m)


def pop(ob, f_in, dur=0.35, s_final=1.0):
    """scale from 0 with an overshoot (back_out), keyed every frame so it is a pure function of the frame"""
    for f in range(F0 - 1, F1 + 2):
        u = (f - f_in) / (dur * FPS)
        s = 0.0 if u <= 0 else A.back_out(min(u, 1.0)) * s_final
        ob.scale = (max(s, 1e-4),) * 3
        A.key(ob, "scale", f)


def shadow_of(ob, dx=0.12, dz=-0.14):
    """flat drop shadow: a dark copy, offset, behind"""
    sh = ob.copy(); sh.data = ob.data.copy(); A.link(sh)
    sh.data.materials.clear(); sh.data.materials.append(em("shadow", dark, 0.6))
    sh.parent = ob; sh.location = (dx, dz, -0.01)      # parent space: x right, y up, -z = behind
    return sh


def build_title():
    sun = place(A.shape("sun", A.circle_pts(1.3), em("c0", rest[0 % len(rest)], 1.4)), 0, 1.2, 0.1)
    ring = place(A.shape("ring", A.circle_pts(1.85), em("c1", rest[1 % len(rest)]), holes=[A.circle_pts(1.62)]), 0, 1.2, 0.05)
    rays = []
    for k in range(12):
        a = 2 * math.pi * k / 12
        r = place(A.shape("ray%d" % k, A.rounded_rect_pts(0.18, 0.55, 0.09), em("c2", rest[2 % len(rest)])),
                  2.3 * math.cos(a), 1.2 + 2.3 * math.sin(a), 0.04)
        r.rotation_euler = (math.radians(90), -a + math.pi / 2, 0)
        rays.append(r)
    card = place(A.shape("card", A.rounded_rect_pts(4.4, 1.1, 0.3), em("c3", rest[3 % len(rest)])), 0, -2.6, 0.1)
    shadow_of(card)
    pop(sun, F0 + 3); pop(ring, F0 + 6)
    for k, r in enumerate(rays):
        pop(r, F0 + 8 + k)
    pop(card, F0 + 14)
    return {"focus": Vector((0, 0, 0.6))}


def build_chart():
    base = place(A.shape("axis", A.rounded_rect_pts(5.6, 0.12, 0.06), em("axis", P.lightest())), 0, -2.8, 0.05)
    vals = [0.35, 0.55, 0.8, 1.0]
    for i, v in enumerate(vals):
        x = -2.1 + i * 1.4
        bar = place(A.shape("bar%d" % i, A.rounded_rect_pts(1.0, 1.0, 0.18), em("b%d" % i, rest[i % len(rest)])), x, -2.8, 0.1)
        h = 5.0 * v
        for f in range(F0 - 1, F1 + 2):           # bars grow from the axis, one after another
            u = A.clamp((f - F0 - 4 - 4 * i) / (0.45 * FPS))
            s = max(1e-3, A.back_out(u, 1.2) * h)
            bar.scale = (1, s, 1); bar.location.z = -2.8 + s / 2
            A.key(bar, "scale", f); A.key(bar, "location", f)
        dot = place(A.shape("dot%d" % i, A.circle_pts(0.28), em("d", P.lightest(), 1.2)), x, -2.8 + h + 0.55, 0.12)
        pop(dot, F0 + 14 + 4 * i)
    return {"focus": Vector((0, 0, -0.5))}


def build_icon():
    body = place(A.shape("phone", A.rounded_rect_pts(3.0, 5.6, 0.5), em("ph", rest[0])), 0, 0, 0.1)
    shadow_of(body, 0.18, -0.2)
    screen = place(A.shape("screen", A.rounded_rect_pts(2.6, 4.6, 0.3), em("sc", dark, 1.0)), 0, 0.1, 0.12)
    bell = place(A.shape("glow", A.circle_pts(0.9), em("gl", rest[1 % len(rest)], 4.0)), 0, 0.6, 0.14)
    for k in range(3):
        line = place(A.shape("ln%d" % k, A.rounded_rect_pts(1.8 - 0.4 * k, 0.22, 0.11), em("ln", P.lightest())),
                     0, -1.0 - 0.5 * k, 0.14)
        pop(line, F0 + 10 + 3 * k)
    pop(body, F0 + 2); pop(screen, F0 + 4); pop(bell, F0 + 8)
    return {"focus": Vector((0, 0, 0))}


BUILD = {"title": build_title, "chart": build_chart, "icon": build_icon}
background()
STATE = BUILD[SET]()

# ------------------------------------------------------------------ camera: ortho pan + zoom with the profile's move
WP = P.whip_params()
KIND = P.move_kind(SHOT["i"])
zin = P.get("camera", "zoom_in_share", 0.5) >= P.get("camera", "zoom_out_share", 0.2)
A.log("CAMERA %s move=%s whip tau=%.3f zoom %s" % (SN, KIND, WP["tau"], "in" if zin else "out"))


def camfn(t, _T, st):
    u = A.move(t / T, KIND, WP)
    f = st["focus"]
    s0, s1 = (1.18, 1.0) if zin else (0.92, 1.06)
    scale = A.lerp(s0, s1, u)
    off = Vector((A.lerp(0.6, 0.0, u), 0, A.lerp(-0.4, 0.0, u))) if KIND != "locked" else Vector()
    pos = Vector((f.x, -20.0, f.z)) + off
    cam.data.ortho_scale = H_UNITS * scale
    cam.data.keyframe_insert("ortho_scale", frame=int(round(t * FPS)) + F0)
    # an ortho camera shakes by moving, not turning: the profile's shake (frame widths) as position noise
    amp = 0.0 if KIND == "locked" else P.get("camera", "shake_w", 0.004) * W_UNITS
    return {"pos": pos, "aim": pos + Vector((0, 20, 0)), "lens": 50, "fstop": 64, "locked": True, "amp": amp}


A.key_camera(cam, None, camfn, range(FA - 1, FB + 2), F0, FPS, seed=SHOT["i"] + 1, profile=P, state=STATE)
cam.data.dof.use_dof = False

# ------------------------------------------------------------------ render: EEVEE, Standard / None = exact colours
A.colour("Standard", "None", 0.0)
A.setup_eevee(16, motion_blur=True, raytrace=False)
A.bloom(threshold=1.2, strength=float(os.environ.get("GLOW", "0.35")), size=0.6)
A.run(FA, FB, SN)
