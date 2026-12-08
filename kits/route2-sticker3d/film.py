"""route 2 kit: stylised 3D world (path-traced, warm, soft) with flat sticker characters, built from nothing.

  blender -b --factory-startup -P film.py -- shots | still <frame> <out.png> | render <a> <b> <dir>
  (normally through <skill>/scripts/film.sh, which holds the one-render-at-a-time lock)

The world is lit and shaded like a toy diorama (Cycles, AgX Punchy, sun + fill + rim, depth of field); the people
are flat: an unshaded white disc head with an ink outline and an ink face that always turns to the camera, on a
simple rounded body. The full worked example of this look (grass, well, hut, bucket, acting) is
recipes/sticker-folk.py; this file is the short, profile-driven starting point.

How the profile drives it (profile.json next to this file or $ANIMSTYLE_PROFILE):
  build.palette   ground / props / clothes take palette colours (the sky stays a lit gradient: AgX needs light,
                  not flat hex, so check the colour of stills with scripts/still_stats.py, then tune EXPO)
  build.shots     shot lengths; build.camera: whip tau, move kinds, measured shake as rotation jitter
  build.focus     centre_border_sharpness: shallow focus (f/1.8) when the references had a sharp centre
env: PCT, SAMPLES (Cycles, default 16), EXPO (default 0.3), SUN (default 9), MB=0, NOSHAKE=1, FSTOP
"""
import bpy, bmesh, os, sys, math
from mathutils import Vector
HERE = os.path.dirname(os.path.abspath(__file__))
for p in (HERE, os.path.join(HERE, "..", "common"), os.path.join(os.environ.get("ANIMSTYLE_HOME", ""), "kits", "common")):
    if os.path.exists(os.path.join(p, "animstyle_bpy.py")):
        sys.path.insert(0, p); break
import animstyle_bpy as A

P = A.Profile(HERE)
FPS = int(P.b["fps"])
SPEC = [("s01", "wide"), ("s02", "close")]
CUTS, TOTAL = A.voice_cuts(HERE, len(SPEC))          # narration line starts, when voice/timing.json exists
SHOTS = A.make_shots(SPEC, FPS, P, CUTS, TOTAL)
SHOT, FA, FB = A.parse(SHOTS)
scene, cam, rig = A.new_scene(P)
SN, SET, F0, F1, T = SHOT["name"], SHOT["set"], SHOT["f0"], SHOT["f1"], SHOT["T"]
A.log("BUILD shot %s set %s frames %d-%d" % (SN, SET, F0, F1))
pal = sorted(P.palette(), key=lambda h: sum(A.hex_rgb(h)))      # dark -> light
INK = A.emit_mat("ink", (0.015, 0.012, 0.012, 1), 1.0)
SKIN = A.emit_mat("sticker", (1.0, 0.95, 0.86, 1), 5.0)          # AgX: a 'white' emitter needs about 5
SUN_DIR = Vector((-0.55, 0.75, 0.32)).normalized()


def painted(name, hex1, hex2, scale=3.0, rough=0.85, bump=0.3):
    """lit, painted-looking: two palette tones mixed by large noise, fine dab noise, a little bump"""
    m, nt, nodes, links = A.new_mat(name)
    out = A.N(nodes, "ShaderNodeOutputMaterial"); b = A.N(nodes, "ShaderNodeBsdfPrincipled")
    b.inputs["Roughness"].default_value = rough
    tc = A.N(nodes, "ShaderNodeTexCoord")
    n1 = A.N(nodes, "ShaderNodeTexNoise"); n1.inputs["Scale"].default_value = scale; n1.inputs["Detail"].default_value = 4
    links.new(tc.outputs["Object"], n1.inputs["Vector"])
    ramp = A.N(nodes, "ShaderNodeValToRGB"); cr = ramp.color_ramp
    cr.elements[0].position = 0.35; cr.elements[0].color = A.hex_lin(hex1)
    cr.elements[1].position = 0.65; cr.elements[1].color = A.hex_lin(hex2)
    links.new(n1.outputs["Fac"], ramp.inputs[0]); links.new(ramp.outputs[0], b.inputs["Base Color"])
    n2 = A.N(nodes, "ShaderNodeTexNoise"); n2.inputs["Scale"].default_value = scale * 12
    links.new(tc.outputs["Object"], n2.inputs["Vector"])
    bp = A.N(nodes, "ShaderNodeBump"); bp.inputs["Strength"].default_value = bump
    links.new(n2.outputs["Fac"], bp.inputs["Height"]); links.new(bp.outputs[0], b.inputs["Normal"])
    links.new(b.outputs[0], out.inputs[0])
    return m


def obj(name, me, mat, loc=(0, 0, 0), parent=None, smooth=True):
    o = A.link(bpy.data.objects.new(name, me))
    o.location = loc
    if parent:
        o.parent = parent
    me.materials.append(mat)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    return o


def blob(name, r, scale, mat, loc, parent=None, sub=3):
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)
    for v in bm.verts:
        v.co = Vector((v.co.x * scale[0], v.co.y * scale[1], v.co.z * scale[2]))
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    return obj(name, me, mat, loc, parent)


def lathe(name, prof, mat, loc=(0, 0, 0), parent=None, segs=32):
    bm = bmesh.new(); rings = []
    for (r, z) in prof:
        rings.append([bm.verts.new((r * math.cos(2 * math.pi * k / segs), r * math.sin(2 * math.pi * k / segs), z)) for k in range(segs)])
    for a, b in zip(rings[:-1], rings[1:]):
        for k in range(segs):
            bm.faces.new((a[k], a[(k + 1) % segs], b[(k + 1) % segs], b[k]))
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = obj(name, me, mat, loc, parent)
    o.modifiers.new("ss", "SUBSURF").levels = 1
    return o


def disc(name, r, mat, parent, loc=(0, 0, 0), segs=48):
    bm = bmesh.new(); bmesh.ops.create_circle(bm, cap_ends=True, segments=segs, radius=r)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = obj(name, me, mat, loc, parent, smooth=False)
    o.visible_shadow = False
    return o


def sky():
    w = bpy.data.worlds.new("sky"); scene.world = w; w.use_nodes = True
    nodes, links = w.node_tree.nodes, w.node_tree.links; nodes.clear()
    out = A.N(nodes, "ShaderNodeOutputWorld"); bg = A.N(nodes, "ShaderNodeBackground")
    tc = A.N(nodes, "ShaderNodeTexCoord"); nm = A.N(nodes, "ShaderNodeVectorMath", operation="NORMALIZE")
    links.new(tc.outputs["Generated"], nm.inputs[0])
    sx = A.N(nodes, "ShaderNodeSeparateXYZ"); links.new(nm.outputs[0], sx.inputs[0])
    rp = A.N(nodes, "ShaderNodeValToRGB"); e = rp.color_ramp.elements
    e[0].position = 0.0; e[0].color = (1.2, 0.62, 0.25, 1)          # warm horizon
    e[1].position = 0.6; e[1].color = (0.05, 0.18, 0.45, 1)         # saturated zenith (AgX greys a plain sky)
    links.new(sx.outputs["Z"], rp.inputs[0]); links.new(rp.outputs[0], bg.inputs["Color"])
    links.new(bg.outputs[0], out.inputs[0])


def lights():
    sd = bpy.data.lights.new("sun", "SUN"); sd.energy = float(os.environ.get("SUN", "9")); sd.color = (1.0, 0.62, 0.34)
    sd.angle = math.radians(3.5)
    so = A.link(bpy.data.objects.new("sun", sd)); so.rotation_euler = SUN_DIR.to_track_quat("Z", "Y").to_euler()
    for name, loc, watts, col, size in (("fill", (-4.5, -6.0, 3.6), 220, (1.0, 0.82, 0.66), 6.0),
                                        ("rim", (4.2, 3.6, 2.3), 1200, (1.0, 0.55, 0.25), 1.6)):
        ld = bpy.data.lights.new(name, "AREA"); ld.energy = watts; ld.color = col; ld.size = size
        o = A.link(bpy.data.objects.new(name, ld)); o.location = loc
        o.rotation_euler = (Vector(loc) - Vector((0, 0, 0.9))).to_track_quat("Z", "Y").to_euler()


def ground_and_props():
    me = bpy.data.meshes.new("ground")
    bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=60, y_segments=60, size=30)
    for v in bm.verts:
        d = math.hypot(v.co.x, v.co.y - 8)
        v.co.z = 0.25 * math.sin(v.co.x * 0.35) * math.sin(v.co.y * 0.3) * min(1.0, d / 6.0) + max(0, (v.co.y - 10) * 0.12)
    bm.to_mesh(me); bm.free()
    obj("ground", me, painted("ground", pal[1 % len(pal)], pal[2 % len(pal)], scale=0.8, bump=0.4))
    wood = painted("prop", pal[0], pal[min(3, len(pal) - 1)], scale=6.0)
    leaf = painted("leaf", pal[1 % len(pal)], pal[min(4, len(pal) - 1)], scale=2.0, bump=0.6)
    for i, (x, y, h) in enumerate(((-2.6, 3.5, 2.4), (2.4, 5.5, 3.0), (-4.5, 9.0, 3.4), (4.8, 11.0, 2.8), (0.6, 14, 3.6))):
        lathe("trunk%d" % i, [(0.12, 0), (0.1, h * 0.5), (0.07, h * 0.7)], wood, (x, y, 0))
        blob("crown%d" % i, 0.8, (1.0, 1.0, 1.25), leaf, (x, y, h * 0.75))
    for i, (x, y) in enumerate(((1.1, 1.6), (-1.3, 2.2), (1.8, 3.0))):
        blob("rock%d" % i, 0.28, (1.3, 1.0, 0.7), wood, (x, y, 0.08), sub=2)


def sticker_person(loc, cloth):
    """flat sticker person: lathed robe, white unshaded head + ink outline disc + ink face, all facing the camera"""
    root = A.link(bpy.data.objects.new("person", None)); root.location = loc
    lathe("robe", [(0.0, 0.05), (0.22, 0.06), (0.2, 0.35), (0.15, 0.7), (0.13, 0.82), (0.06, 0.9), (0.0, 0.91)],
          painted("cloth", cloth, pal[0], scale=5.0), parent=root)
    head = A.link(bpy.data.objects.new("head", None)); head.parent = root; head.location = (0, 0, 1.18)
    c = head.constraints.new("TRACK_TO"); c.target = cam; c.track_axis = "TRACK_Z"; c.up_axis = "UP_Y"
    disc("face", 0.26, SKIN, head)
    disc("outline", 0.285, INK, head, loc=(0, 0, -0.01))
    for sx in (-1, 1):
        disc("eye", 0.032, INK, head, loc=(sx * 0.085, 0.03, 0.01), segs=20)
    mouth = disc("mouth", 0.05, INK, head, loc=(0, -0.09, 0.01), segs=20)
    mouth.scale = (1.0, 0.35, 1.0)
    return root, head


sky()
lights()
ground_and_props()
person, head = sticker_person((0.0, 2.0, 0.0), pal[-2 % len(pal)])
for f in range(FA - 1, FB + 2):                       # walk forward and bob: a pure function of the frame
    t = (f - 1) / float(FPS)
    person.location = (0.25 * math.sin(t * 0.7), 2.0 - 0.35 * t, 0.03 * abs(math.sin(t * 2 * math.pi * 1.5)))
    person.rotation_euler = (0, 0, math.radians(6) * math.sin(t * 2 * math.pi * 0.75))
    A.key(person, "location", f); A.key(person, "rotation_euler", f)

# ------------------------------------------------------------------ camera
WP = P.whip_params()
KIND = P.move_kind(SHOT["i"])
shallow = (P.get("focus", "centre_border_sharpness", 2.0) or 2.0) >= 2.0
FST = float(os.environ.get("FSTOP", 1.8 if shallow else 5.6))
A.log("CAMERA %s move=%s whip tau=%.3f f/%.1f" % (SN, KIND, WP["tau"], FST))


def camfn(t, _T, st):
    u = A.move(t / T, KIND, WP)
    tt = (F0 - 1) / float(FPS) + t
    subj = Vector((0.25 * math.sin(tt * 0.7), 2.0 - 0.35 * tt, 1.0))
    if SET == "wide":
        pos = A.orbit(subj, A.lerp(-35, -15, u), A.lerp(22, 12, u), A.lerp(9.0, 6.0, u)); lens = 35
    else:
        pos = A.orbit(subj + Vector((0, 0, 0.15)), A.lerp(25, 10, u), A.lerp(6, 3, u), A.lerp(3.4, 2.4, u)); lens = 50
    return {"pos": pos, "aim": subj + Vector((0, 0, 0.1)), "lens": lens, "fstop": FST, "focus": subj + Vector((0, 0, 0.18))}


A.key_camera(cam, None, camfn, range(FA - 1, FB + 2), F0, FPS, seed=SHOT["i"] + 5, profile=P)
cam.data.clip_start = 0.05; cam.data.clip_end = 300
A.colour("AgX", "AgX - Punchy", 0.3)
A.setup_cycles(16)
A.bloom(threshold=7.0, strength=0.25, size=0.6)
A.run(FA, FB, SN)
