"""route 1 kit: realistic 3D (path-traced people and objects, X-ray, macro), built from nothing.

  blender -b --factory-startup -P film.py -- shots | still <frame> <out.png> | render <a> <b> <dir>
  (normally through <skill>/scripts/film.sh, which holds the one-render-at-a-time lock)

Two sets, as in the finished films this kit was taken from:
  macro  EEVEE, Standard + Medium High Contrast: one glossy organic hero, a light rig that turns with the camera
         (key, two rims, top, fill), a glow card in the depth, floating motes. 1.5 to 3 s per frame on an Apple M4.
  day    Cycles 20 spp + denoise, AgX Punchy: daylight ground, sky, sun, fill, rim and a hero object. With
         ANIMSTYLE_CHARACTER=<folder of a Rocketbox avatar> (scripts/get_character.sh, only with the user's yes)
         a library person stands in the set. 3.5 to 5 s per frame.
The full worked examples (X-ray torso with a beating heart, travelling inside a vessel) are in recipes/.

How the profile drives it (profile.json next to this file or $ANIMSTYLE_PROFILE):
  build.palette   glow card and motes take the warmest / brightest colours; hero base colour = most saturated
  build.shots     shot lengths; build.camera: whip tau, move kinds, measured shake as rotation jitter
  build.focus     shallow focus when the references had a sharp centre (centre_border_sharpness >= 2)
env: PCT, SAMPLES, EXPO, KEYL / RIML / FILL (macro light gains), MB=0, NOSHAKE=1, FSTOP
"""
import bpy, bmesh, os, sys, math, random
from mathutils import Vector, noise
HERE = os.path.dirname(os.path.abspath(__file__))
for p in (HERE, os.path.join(HERE, "..", "common"), os.path.join(os.environ.get("ANIMSTYLE_HOME", ""), "kits", "common")):
    if os.path.exists(os.path.join(p, "animstyle_bpy.py")):
        sys.path.insert(0, p); break
import animstyle_bpy as A

P = A.Profile(HERE)
FPS = int(P.b["fps"])
SPEC = [("s01", "macro"), ("s02", "day")]
CUTS, TOTAL = A.voice_cuts(HERE, len(SPEC))          # narration line starts, when voice/timing.json exists
SHOTS = A.make_shots(SPEC, FPS, P, CUTS, TOTAL)
SHOT, FA, FB = A.parse(SHOTS)
scene, cam, rig = A.new_scene(P)
SN, SET, F0, F1, T = SHOT["name"], SHOT["set"], SHOT["f0"], SHOT["f1"], SHOT["T"]
A.log("BUILD shot %s set %s frames %d-%d" % (SN, SET, F0, F1))


def chroma(h):
    r, g, b = A.hex_rgb(h)
    return max(r, g, b) - min(r, g, b)


pal = P.palette()
HERO = max(pal, key=chroma)
GLOW = sorted(pal, key=lambda h: sum(A.hex_rgb(h)))           # dark -> light


def hero_mesh(name, r=0.5, seed=3):
    """an organic blob: icosphere pushed by smooth noise; stands in for an organ, a cell, a product"""
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=5, radius=r)
    for v in bm.verts:
        n = noise.noise(v.co * 2.2 + Vector((seed, 0, 0)))
        v.co *= 1.0 + 0.18 * n
        v.co.z *= 1.25
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for p in me.polygons:
        p.use_smooth = True
    return A.link(bpy.data.objects.new(name, me))


def motes(n, rmin, rmax, size, color, strength, seed=7):
    rnd = random.Random(seed); bm = bmesh.new()
    for _ in range(n):
        d = Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1))).normalized() * rnd.uniform(rmin, rmax)
        res = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=size * rnd.uniform(0.4, 1.6))
        for v in res["verts"]:
            v.co += d
    me = bpy.data.meshes.new("motes"); bm.to_mesh(me); bm.free()
    ob = A.link(bpy.data.objects.new("motes", me)); me.materials.append(A.emit_mat("mote", color, strength))
    ob.visible_shadow = False
    return ob


def build_macro():
    A.world_color(A.hex_lin(GLOW[0], 0.4), 1.0)
    h = hero_mesh("hero")
    h.data.materials.append(A.principled("hero", A.hex_lin(HERO), rough=0.28, sss=0.25, sss_radius=(1.0, 0.25, 0.15), coat=0.6))
    for f in range(FA - 1, FB + 2):                          # a slow beat: squeeze and rest, a function of film time
        t = (f - 1) / float(FPS); ph = (t * 1.2) % 1.0
        s = 1.0 - 0.06 * math.exp(-((ph - 0.2) / 0.08) ** 2)
        h.scale = (s, s, 1.0 / s ** 0.5); h.rotation_euler = (0, 0, 0.15 * t)
        A.key(h, "scale", f); A.key(h, "rotation_euler", f)
    A.macro_rig(rig, scale=1.0)
    A.glow_card(rig, [A.hex_lin(GLOW[0], 0.3), A.hex_lin(GLOW[len(GLOW) // 2], 0.6), A.hex_lin(GLOW[-1], 1.2)])
    motes(160, 1.2, 4.5, 0.012, A.hex_lin(GLOW[-1]), 6.0)
    return {"subj": Vector((0, 0, 0))}


def build_day():
    w = bpy.data.worlds.new("sky"); scene.world = w; w.use_nodes = True
    sky = w.node_tree.nodes.new("ShaderNodeTexSky")
    try:
        sky.sky_type = "MULTIPLE_SCATTERING"; sky.sun_disc = False; sky.sun_elevation = math.radians(28)
    except Exception as e:
        A.log("SKY fallback", e)
    w.node_tree.links.new(sky.outputs[0], w.node_tree.nodes["Background"].inputs["Color"])
    w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.6
    sd = bpy.data.lights.new("sun", "SUN"); sd.energy = 6.0; sd.color = (1.0, 0.9, 0.8); sd.angle = math.radians(2)
    so = A.link(bpy.data.objects.new("sun", sd)); so.rotation_euler = (math.radians(55), 0, math.radians(-35))
    for name, loc, watts, col, size in (("fill", (-4, -5, 3), 300, (0.85, 0.9, 1.0), 5), ("rim", (3.5, 4, 2.5), 1500, (1.0, 0.85, 0.7), 1.5)):
        ld = bpy.data.lights.new(name, "AREA"); ld.energy = watts; ld.color = col; ld.size = size
        o = A.link(bpy.data.objects.new(name, ld)); o.location = loc
        o.rotation_euler = (Vector(loc) - Vector((0, 0, 1))).to_track_quat("Z", "Y").to_euler()
    bpy.ops.mesh.primitive_plane_add(size=80)
    g = bpy.context.active_object
    g.data.materials.append(A.principled("ground", A.hex_lin(GLOW[len(GLOW) // 3]), rough=0.9))
    ch = os.environ.get("ANIMSTYLE_CHARACTER") or os.environ.get("CINE3D_CHARACTER")
    if ch and A.import_character(ch):
        return {"subj": Vector((0, 0, 1.2))}
    h = hero_mesh("hero", 0.45)
    h.location = (0, 0, 0.75)
    h.data.materials.append(A.principled("hero", A.hex_lin(HERO), rough=0.35, coat=0.5))
    bpy.ops.mesh.primitive_cylinder_add(radius=0.5, depth=0.3, location=(0, 0, 0.15))
    bpy.context.active_object.data.materials.append(A.principled("plinth", (0.6, 0.6, 0.62, 1), rough=0.5))
    return {"subj": Vector((0, 0, 0.8))}


STATE = {"macro": build_macro, "day": build_day}[SET]()
WP = P.whip_params()
KIND = P.move_kind(SHOT["i"])
shallow = (P.get("focus", "centre_border_sharpness", 2.0) or 2.0) >= 2.0
FST = float(os.environ.get("FSTOP", (2.0 if shallow else 5.6) if SET == "macro" else (2.8 if shallow else 8.0)))
A.log("CAMERA %s move=%s whip tau=%.3f f/%.1f" % (SN, KIND, WP["tau"], FST))


def camfn(t, _T, st):
    u = A.move(t / T, KIND, WP)
    c = st["subj"]
    if SET == "macro":
        pos = A.orbit(c, A.lerp(-70, -20, u), A.lerp(20, 8, u), A.lerp(7.5, 4.6, u)); lens = 50
    else:
        pos = A.orbit(c, A.lerp(-40, -20, u), A.lerp(12, 6, u), A.lerp(9.0, 6.0, u)); lens = 45
    return {"pos": pos, "aim": c, "lens": lens, "fstop": FST, "focus": c}


A.key_camera(cam, rig, camfn, range(FA - 1, FB + 2), F0, FPS, seed=SHOT["i"] + 9, profile=P, state=STATE)
cam.data.clip_start = 0.02; cam.data.clip_end = 500
if SET == "macro":
    A.colour("Standard", "Medium High Contrast", -0.55)
    A.setup_eevee(36)
    for m in bpy.data.materials:
        try:
            m.use_sss_translucency = True
        except Exception:
            pass
    A.bloom(threshold=2.0, strength=0.2, size=0.55)
else:
    A.colour("AgX", "AgX - Punchy", 0.0)
    A.setup_cycles(20)
A.run(FA, FB, SN)
