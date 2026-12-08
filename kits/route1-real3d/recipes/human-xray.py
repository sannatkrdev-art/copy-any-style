# film.py -- human-xray: one library human (Microsoft Rocketbox Male_Adult_01, MIT), daylight medium shot,
# the torso turns to glass and shows a beating heart. Everything except the character is built here.
# blender -b --factory-startup -P film.py -- still <frame> <out.png>
# blender -b --factory-startup -P film.py -- render <start> <end> <dir>
# The character is NOT in this repo. Get it once with <skill>/scripts/get_character.sh (about 90 MB), then either
# leave it in the default place (<skill>/assets/rocketbox/Male_Adult_01) or point at it:
#   CINE3D_CHARACTER=/path/to/Male_Adult_01 blender -b --factory-startup -P film.py -- still 100 out/x.png
# env: ENGINE=CYCLES|EEVEE  SAMPLES=n (default 20)  XRAY=0 (plain character shot)  RIBS=0  SUBD=1|2  MB=0 (no motion
#      blur)  DN=0 (no denoise)  SUN / SKY / RIM / FILL (light strengths)  LOOK  EXPO  PCT=resolution percentage
# Measured on an Apple M4: Cycles 20 samples + denoise, about 4.2 s per frame.
import bpy, bmesh, sys, os, math, random
from mathutils import Vector, Quaternion, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
def find_character():
    need = os.path.join("Export", "Male_Adult_01_facial.fbx")
    tried = []
    for d in (os.environ.get("ANIMSTYLE_CHARACTER"), os.environ.get("CINE3D_CHARACTER"),
              os.path.join(HERE, "assets", "rocketbox", "Male_Adult_01"),
              os.path.join(HERE, "..", "..", "assets", "rocketbox", "Male_Adult_01"),
              os.path.join("assets", "rocketbox", "Male_Adult_01")):
        if not d:
            continue
        d = os.path.abspath(os.path.expanduser(d)); tried.append(d)
        if os.path.exists(os.path.join(d, need)):
            return d + os.sep
    raise SystemExit("human-xray: character not found. Run <skill>/scripts/get_character.sh once, or set "
                     "CINE3D_CHARACTER to the Male_Adult_01 folder. Looked in:\n  " + "\n  ".join(tried))
ASSET = find_character()
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ["still", "100", os.path.join("out", "still.png")]
ENGINE = os.environ.get("ENGINE", "CYCLES")
SAMPLES = int(os.environ.get("SAMPLES", "20"))
XRAY_ON = os.environ.get("XRAY", "1") == "1"
PCT = int(os.environ.get("PCT", "100"))
FPS, NFRAMES = 30, 165
BODY_YAW = math.radians(20)          # body turned toward screen-right
rad = math.radians

# ------------------------------------------------------------------ helpers
def smooth(x):
    x = max(0.0, min(1.0, x)); return x * x * x * (x * (x * 6 - 15) + 10)
def ease(f, a, b):
    return smooth((f - a) / float(b - a))
def lerp(a, b, t): return a + (b - a) * t

def new_mat(name):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    return m, nt, nt.nodes, nt.links

def N(nodes, typ, **kw):
    n = nodes.new(typ)
    for k, v in kw.items(): setattr(n, k, v)
    return n

def math_node(nodes, links, op, a, b=None, clamp=False):
    n = nodes.new("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp
    for i, v in enumerate((a, b)):
        if v is None: continue
        if isinstance(v, (int, float)): n.inputs[i].default_value = v
        else: links.new(v, n.inputs[i])
    return n.outputs[0]

def maprange(nodes, links, v, a, b, c, d):
    n = nodes.new("ShaderNodeMapRange"); n.clamp = True
    links.new(v, n.inputs[0])
    for i, x in zip((1, 2, 3, 4), (a, b, c, d)): n.inputs[i].default_value = x
    return n.outputs[0]

# ------------------------------------------------------------------ scene reset
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = FPS
scene.frame_start, scene.frame_end = 1, NFRAMES
scene.render.resolution_x, scene.render.resolution_y = 720, 1280
scene.render.resolution_percentage = PCT

# ------------------------------------------------------------------ character import
bpy.ops.import_scene.fbx(filepath=ASSET + "Export/Male_Adult_01_facial.fbx")
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
body = next(o for o in bpy.data.objects if o.type == "MESH")
bones = arm.data.bones
for _o in (arm, body):                         # the FBX carries a take that would override our transforms
    _o.animation_data_clear()
for _a in list(bpy.data.actions): bpy.data.actions.remove(_a)
U = 1.0 / arm.scale.x                      # armature units per metre (100)

# character frame expressed in armature space: X = his left, Y = back, Z = up
fwd = Vector((0, 0, 0))
for _s in "LR":                                   # feet are splayed: average both toes for true forward
    _d = bones["Bip01 %s Toe0" % _s].head_local - bones["Bip01 %s Foot" % _s].head_local; _d.z = 0
    fwd += _d.normalized()
fwd.normalize()
up = Vector((0, 0, 1)); left = up.cross(fwd).normalized()
C2A = Matrix((left, -fwd, up)).transposed()          # columns = char axes in armature space
def cdir(x, y, z): return (C2A @ Vector((x, y, z))).normalized()
_pel = bones["Bip01 Pelvis"].head_local
bpy.context.view_layer.update()
_g = arm.matrix_world.inverted() @ Vector((0, 0, 0))
ORG = Vector((_pel.x, _pel.y, _g.z))             # armature-space point on the ground under the pelvis
def cpt(x, y, z): return ORG + C2A @ (Vector((x, y, z)) * U)   # char metres -> armature space point
# orient so the character faces world -Y, then add the body yaw
bpy.context.view_layer.update()
fw = arm.matrix_world.to_quaternion() @ fwd
arm.rotation_euler.z += math.atan2(-1.0, 0.0) - math.atan2(fw.y, fw.x)
bpy.context.view_layer.update()
fw = arm.matrix_world.to_quaternion() @ fwd
print("FORWARD(world) before yaw", tuple(round(c, 3) for c in fw))
arm.rotation_euler.z += BODY_YAW
bpy.context.view_layer.update()
A_W = arm.matrix_world.copy()
def char_to_world(x, y, z): return A_W @ cpt(x, y, z)

# ------------------------------------------------------------------ X-ray mask attribute + chest probe
me = body.data
gi = {g.index: g.name for g in body.vertex_groups}
TORSO = {"Bip01 Spine": 1.0, "Bip01 Spine1": 1.0, "Bip01 Spine2": 1.0, "Bip01 Pelvis": 1.0,
         "Bip01 L Clavicle": 1.0, "Bip01 R Clavicle": 1.0, "Bip01 Neck": 0.35,
         "Bip01 L UpperArm": 0.0, "Bip01 R UpperArm": 0.0}
attr = me.attributes.new("xmask", "FLOAT", "POINT")
M_body_to_arm = arm.matrix_world.inverted() @ body.matrix_world
A2C = C2A.inverted()
vchar = []
for v in me.vertices:
    w = sum(g.weight * TORSO.get(gi[g.group], 0.0) for g in v.groups)
    attr.data[v.index].value = min(1.0, w)
    vchar.append((A2C @ (M_body_to_arm @ v.co - ORG)) / U)
def chest_front(x0, z0, r=0.05):
    ys = [p.y for p in vchar if abs(p.x - x0) < r and abs(p.z - z0) < r and abs(p.x) < 0.2]
    return min(ys) if ys else -0.12
CHEST_Y = chest_front(-0.03, 1.30)
CHEST_Y_LOW = chest_front(-0.06, 1.21)
BACK_Y = max([p.y for p in vchar if abs(p.x) < 0.08 and abs(p.z - 1.33) < 0.05] or [0.12])
print("VCHAR bounds", [round(min(getattr(p,a) for p in vchar),3) for a in "xyz"], [round(max(getattr(p,a) for p in vchar),3) for a in "xyz"])
print("CHEST_Y", round(CHEST_Y, 3), "BACK_Y", round(BACK_Y, 3), "height", round(max(p.z for p in vchar), 3))
body["xray"] = 0.0

sub = body.modifiers.new("Subsurf", "SUBSURF")
sub.levels = 1; sub.render_levels = int(os.environ.get("SUBD", "1"))
for p in me.polygons: p.use_smooth = True

# ------------------------------------------------------------------ materials
def img(name, cs):
    im = bpy.data.images.load(ASSET + "Textures/" + name, check_existing=True)
    im.colorspace_settings.name = cs
    im.alpha_mode = "CHANNEL_PACKED"
    return im

def xray_wrap(nodes, links, surface_out):
    """mix a surface with the fresnel blue shell, driven by mesh attr xmask * object prop xray"""
    a1 = N(nodes, "ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name="xmask")
    a2 = N(nodes, "ShaderNodeAttribute", attribute_type="OBJECT", attribute_name="xray")
    # fade sweeps through the mask: fac = smoothstep((mask - (1 - xray*1.6)) / 0.6)
    d = math_node(nodes, links, "MULTIPLY", a1.outputs["Fac"], math_node(nodes, links, "MULTIPLY", a2.outputs["Fac"], 1.5))
    fac = maprange(nodes, links, d, 0.17, 0.47, 0.0, 1.0)      # torso weight >= 0.47 goes fully X-ray, <= 0.17 stays skin
    fac = math_node(nodes, links, "SMOOTHSTEP", fac, None) if False else fac
    lw = N(nodes, "ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.42
    rim = math_node(nodes, links, "POWER", lw.outputs["Facing"], 1.6)
    rimf = math_node(nodes, links, "ADD", math_node(nodes, links, "MULTIPLY", rim, 0.92), 0.05, clamp=True)
    tr = N(nodes, "ShaderNodeBsdfTransparent"); tr.inputs["Color"].default_value = (0.86, 0.95, 1.0, 1)
    em = N(nodes, "ShaderNodeEmission"); em.inputs["Color"].default_value = (0.10, 0.50, 1.0, 1)
    em.inputs["Strength"].default_value = 3.2
    shell = N(nodes, "ShaderNodeMixShader")
    links.new(rimf, shell.inputs[0]); links.new(tr.outputs[0], shell.inputs[1]); links.new(em.outputs[0], shell.inputs[2])
    mix = N(nodes, "ShaderNodeMixShader")
    links.new(fac, mix.inputs[0]); links.new(surface_out, mix.inputs[1]); links.new(shell.outputs[0], mix.inputs[2])
    return mix.outputs[0]

SSS_RADIUS = (1.0, 0.28, 0.14)
SSS_SCALE = 0.008      # metres; mean free path R = 8 mm, G = 2.2 mm, B = 1.1 mm

def build_skin_mat(old, kind):
    m, nt, nodes, links = new_mat("rb_" + kind)
    out = N(nodes, "ShaderNodeOutputMaterial")
    p = N(nodes, "ShaderNodeBsdfPrincipled")
    p.subsurface_method = "RANDOM_WALK_SKIN"
    uv = N(nodes, "ShaderNodeUVMap")
    tc = N(nodes, "ShaderNodeTexImage", image=img("m002_%s_color.tga" % kind, "sRGB"))
    tn = N(nodes, "ShaderNodeTexImage", image=img("m002_%s_normal.tga" % kind, "Non-Color"))
    ts = N(nodes, "ShaderNodeTexImage", image=img("m002_%s_specular.tga" % kind, "Non-Color"))
    for t in (tc, tn, ts): links.new(uv.outputs[0], t.inputs[0])
    sep = N(nodes, "ShaderNodeSeparateColor"); links.new(tc.outputs[0], sep.inputs[0])
    if kind == "body":
        # skin vs cloth: skin is the only strongly red-over-green area of this texture (linear R-G)
        rg = math_node(nodes, links, "SUBTRACT", sep.outputs[0], sep.outputs[1])
        skin = maprange(nodes, links, rg, 0.09, 0.20, 0.0, 1.0)
        eye = None
    else:
        # head texture: eyeball island u 0.19-0.36 v 0-0.16, mouth interior u 0-0.19 v 0-0.40
        su = N(nodes, "ShaderNodeSeparateXYZ"); links.new(uv.outputs[0], su.inputs[0])
        u, v = su.outputs[0], su.outputs[1]
        eye = math_node(nodes, links, "MULTIPLY",
                        math_node(nodes, links, "MULTIPLY", math_node(nodes, links, "GREATER_THAN", u, 0.19),
                                  math_node(nodes, links, "LESS_THAN", u, 0.37)),
                        math_node(nodes, links, "LESS_THAN", v, 0.165))
        mouth = math_node(nodes, links, "MULTIPLY", math_node(nodes, links, "LESS_THAN", u, 0.19),
                          math_node(nodes, links, "LESS_THAN", v, 0.42))
        notskin = math_node(nodes, links, "ADD", eye, mouth, clamp=True)
        # painted hair on the scalp is dark: lower SSS there
        lum = math_node(nodes, links, "MAXIMUM", sep.outputs[0], sep.outputs[1])
        haird = maprange(nodes, links, lum, 0.03, 0.14, 0.15, 1.0)
        skin = math_node(nodes, links, "MULTIPLY", math_node(nodes, links, "SUBTRACT", 1.0, notskin), haird)
    # colour: lift and warm the photo-sourced albedo a little (it is dark for a path tracer)
    hs = N(nodes, "ShaderNodeHueSaturation"); links.new(tc.outputs[0], hs.inputs["Color"])
    hs.inputs["Saturation"].default_value = 1.18 if kind == "head" else 1.0
    hs.inputs["Value"].default_value = 0.96 if kind == "head" else 1.06
    links.new(hs.outputs[0], p.inputs["Base Color"])
    links.new(math_node(nodes, links, "MULTIPLY", skin, 1.0), p.inputs["Subsurface Weight"])
    p.inputs["Subsurface Radius"].default_value = SSS_RADIUS
    p.inputs["Subsurface Scale"].default_value = SSS_SCALE
    p.inputs["Subsurface IOR"].default_value = 1.4
    p.inputs["Subsurface Anisotropy"].default_value = 0.0
    # roughness: spec map + fine noise breakup; cloth is rough, skin semi-gloss, eye wet
    noise = N(nodes, "ShaderNodeTexNoise"); noise.inputs["Scale"].default_value = 180.0
    noise.inputs["Detail"].default_value = 3.0
    oc = N(nodes, "ShaderNodeTexCoord"); links.new(oc.outputs["Object"], noise.inputs["Vector"])
    r_skin = maprange(nodes, links, ts.outputs[0], 0.0, 0.6, 0.50, 0.34)
    r_skin = math_node(nodes, links, "ADD", r_skin, maprange(nodes, links, noise.outputs[0], 0.3, 0.7, -0.05, 0.05))
    mixr = N(nodes, "ShaderNodeMix"); mixr.data_type = "FLOAT"
    links.new(skin, mixr.inputs[0]); mixr.inputs[2].default_value = 0.86; links.new(r_skin, mixr.inputs[3])
    rough = mixr.outputs[0]
    if eye is not None:
        mixe = N(nodes, "ShaderNodeMix"); mixe.data_type = "FLOAT"
        links.new(eye, mixe.inputs[0]); links.new(rough, mixe.inputs[2]); mixe.inputs[3].default_value = 0.04
        rough = mixe.outputs[0]
        links.new(eye, p.inputs["Coat Weight"]); p.inputs["Coat Roughness"].default_value = 0.02
    links.new(rough, p.inputs["Roughness"])
    p.inputs["Specular IOR Level"].default_value = 0.5
    # cloth sheen where not skin
    sh = math_node(nodes, links, "MULTIPLY", math_node(nodes, links, "SUBTRACT", 1.0, skin), 0.35 if kind == "body" else 0.0)
    links.new(sh, p.inputs["Sheen Weight"])
    nm = N(nodes, "ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = 0.55
    links.new(tn.outputs[0], nm.inputs["Color"]); links.new(nm.outputs[0], p.inputs["Normal"])
    surf = p.outputs[0]
    links.new(xray_wrap(nodes, links, surf) if XRAY_ON else surf, out.inputs[0])
    return m

def build_hair_mat():
    m, nt, nodes, links = new_mat("rb_hair")
    out = N(nodes, "ShaderNodeOutputMaterial")
    p = N(nodes, "ShaderNodeBsdfPrincipled")
    t = N(nodes, "ShaderNodeTexImage", image=img("m002_opacity_color.tga", "sRGB"))
    hs = N(nodes, "ShaderNodeHueSaturation"); links.new(t.outputs[0], hs.inputs["Color"])
    hs.inputs["Value"].default_value = 1.15
    links.new(hs.outputs[0], p.inputs["Base Color"])
    links.new(maprange(nodes, links, t.outputs["Alpha"], 0.08, 0.75, 0.0, 1.0), p.inputs["Alpha"])
    p.inputs["Roughness"].default_value = 0.42
    p.inputs["Specular IOR Level"].default_value = 0.35
    p.inputs["Anisotropic"].default_value = 0.5
    links.new(p.outputs[0], out.inputs[0])
    return m

for i, slot in enumerate(body.material_slots):
    nm_ = slot.material.name
    if "opacity" in nm_: slot.material = build_hair_mat()
    elif "head" in nm_: slot.material = build_skin_mat(slot.material, "head")
    else: slot.material = build_skin_mat(slot.material, "body")

# ------------------------------------------------------------------ rig maths (all in armature space)
REST = {b.name: b.matrix_local.to_quaternion() for b in bones}
HEAD = {b.name: b.head_local.copy() for b in bones}
ORDER = []
def _walk(b):
    ORDER.append(b.name)
    for c in b.children: _walk(c)
for b in bones:
    if b.parent is None: _walk(b)
def rdir(a, b): return (HEAD[b] - HEAD[a]).normalized()
def aim(Dp, rest_dir, d):
    return (Dp @ rest_dir).rotation_difference(d.normalized()) @ Dp

S = {}
for s in "LR":
    P = "Bip01 %s " % s
    S[s] = dict(
        up=P + "UpperArm", fo=P + "Forearm", ha=P + "Hand", cl=P + "Clavicle",
        d_up=rdir(P + "UpperArm", P + "Forearm"), d_fo=rdir(P + "Forearm", P + "Hand"),
        d_ha=rdir(P + "Hand", P + "Finger2"),
        L1=(HEAD[P + "Forearm"] - HEAD[P + "UpperArm"]).length, L2=(HEAD[P + "Hand"] - HEAD[P + "Forearm"]).length)
    n = (HEAD[P + "Finger1"] - HEAD[P + "Hand"]).cross(HEAD[P + "Finger4"] - HEAD[P + "Hand"]).normalized()
    if n.z > 0: n = -n                      # palm faces down in the A-pose
    S[s]["palm"] = n
    S[s]["fing"] = {}
    for k in range(5):
        chain = [P + "Finger%d" % k, P + "Finger%d1" % k, P + "Finger%d2" % k]
        for j, bn in enumerate(chain):
            nxt = chain[j + 1] if j < 2 else None
            d = rdir(bn, nxt) if nxt else rdir(chain[1], chain[2])
            S[s]["fing"][bn] = (k, j, d.cross(n).normalized())
print("ARM L1,L2 (cm)", round(S["R"]["L1"], 1), round(S["R"]["L2"], 1), "palm", tuple(round(c, 2) for c in S["R"]["palm"]))

AX_X, AX_Y, AX_Z = cdir(1, 0, 0), cdir(0, 1, 0), cdir(0, 0, 1)
def Q(axis, deg): return Quaternion(axis, rad(deg))

# hand-on-chest targets (char metres): wrist right of the sternum, hand lying up-left across the chest
WRIST_CHEST = cpt(-0.125, CHEST_Y_LOW - 0.030, 1.185)
HAND_DIR_CHEST = cdir(0.86, -0.06, 0.40)
POLE_CHEST = cdir(-0.75, 0.25, -0.60)
WRIST_MID = cpt(-0.34, CHEST_Y - 0.22, 1.04)

def two_bone(Sp, T, pole, L1, L2):
    v = T - Sp; d = min(v.length, (L1 + L2) * 0.999); n = v.normalized()
    a = (L1 * L1 - L2 * L2 + d * d) / (2 * d); h = math.sqrt(max(L1 * L1 - a * a, 0.0))
    pp = (pole - n * pole.dot(n)).normalized()
    return Sp + n * a + pp * h

def pose(f):
    """returns ({bone: local quaternion}, {shape key: value}, xray) -- pure function of the frame"""
    t = f / FPS
    w_eye = ease(f, 16, 34)
    w_neck = ease(f, 20, 50)
    w_head = ease(f, 23, 56)
    w_chest = ease(f, 26, 70)
    w_hand = ease(f, 40, 80)
    settle = ease(f, 74, 100)
    br = math.sin(2 * math.pi * t / 3.6 - 0.6)              # breathing, 3.6 s cycle
    br2 = math.sin(2 * math.pi * t / 3.6 - 1.0)             # shoulders lag the chest
    D, Pp, q = {}, {}, {}
    spec = {}
    spec["Bip01 Pelvis"] = lambda Dp, P: Q(AX_Y, 0.5 * math.sin(0.8 * t + 0.4)) @ Dp
    spec["Bip01 Spine"] = lambda Dp, P: Q(AX_X, -0.4 * br) @ Dp
    spec["Bip01 Spine1"] = lambda Dp, P: Q(AX_X, -0.9 * br) @ Q(AX_Z, -2.0 * w_chest) @ Dp
    spec["Bip01 Spine2"] = lambda Dp, P: Q(AX_X, -1.3 * br) @ Q(AX_Z, -3.0 * w_chest) @ Dp
    micro_yaw = 0.9 * math.sin(0.9 * t + 1.0) + 0.4 * math.sin(2.3 * t)
    micro_pit = 0.6 * math.sin(1.3 * t + 2.0) + 0.3 * math.sin(2.9 * t + 0.5)
    micro_rol = 0.5 * math.sin(0.7 * t + 0.3)
    yaw_n = lerp(8.0, -5.0, w_neck)
    yaw_h = lerp(14.0, -10.0, w_head) + micro_yaw
    dip = math.sin(math.pi * w_head) * 3.0                 # head dips through the turn (arc, not a pan)
    pit_h = lerp(-7.0, 1.5, w_head) + dip + micro_pit
    spec["Bip01 Neck"] = lambda Dp, P: Q(AX_Z, yaw_n) @ Q(AX_X, 2.0 * br + lerp(-2.0, 0.5, w_neck)) @ Dp
    spec["Bip01 Head"] = lambda Dp, P: Q(AX_Z, yaw_h) @ Q(AX_X, pit_h) @ Q(AX_Y, micro_rol + 2.0 * w_head) @ Dp
    eye_yaw = -22.0 * max(0.0, w_eye - w_head) + 1.2 * math.sin(1.7 * t)
    for e in ("Bip01 LEye", "Bip01 REye"):
        spec[e] = lambda Dp, P: Dp @ Q(AX_Z, eye_yaw) @ Q(AX_X, lerp(-3.0, 1.0, w_head))

    def arm_specs(s, sign, w):
        a = S[s]
        up_down = cdir(sign * 0.17, 0.05, -1.0); fo_down = cdir(sign * 0.10, -0.16, -1.0)
        spec[a["cl"]] = lambda Dp, P: Q(AX_Y, sign * (-5.5 + 1.0 * br2 + 2.5 * w)) @ Dp
        st = {}
        def f_up(Dp, P):
            Tdown = P + up_down * a["L1"] + fo_down * a["L2"]
            # quadratic bezier wrist path: side -> out in front -> chest
            b0 = Tdown.lerp(WRIST_MID, w); b1 = WRIST_MID.lerp(WRIST_CHEST, w)
            T = b0.lerp(b1, w) if w > 0 else Tdown
            T = T + AX_Z * (0.6 * br * w)                     # hand rides the breathing chest
            T = T + AX_Y * (-1.2 * math.sin(math.pi * settle) * w)   # tiny press-and-settle
            pole = cdir(0, 1, 0).lerp(POLE_CHEST, w).normalized() if w > 0 else cdir(0.0, 1.0, 0.0)
            E = two_bone(P, T, pole, a["L1"], a["L2"]) if w > 0 else P + up_down * a["L1"]
            st["T"] = T
            return aim(Dp, a["d_up"], E - P)
        def hand_chest(Dp):
            Dh = aim(Dp, a["d_ha"], HAND_DIR_CHEST)
            d = HAND_DIR_CHEST
            ncur = Dh @ a["palm"]; ncur = (ncur - d * ncur.dot(d)).normalized()
            nd = AX_Y - d * AX_Y.dot(d); nd.normalize()
            ang = math.atan2(d.dot(ncur.cross(nd)), ncur.dot(nd))
            return Quaternion(d, ang) @ Dh, ang
        def f_fo(Dp, P):
            Df = aim(Dp, a["d_fo"], st["T"] - P)
            if w > 0:
                _, ang = hand_chest(Df)
                fd = (st["T"] - P).normalized()
                Df = Quaternion(fd, 0.5 * ang * w) @ Df
            return Df
        def f_ha(Dp, P):
            if w <= 0: return Dp
            Dc, _ = hand_chest(Dp)
            loc = Dp.inverted() @ Dc
            return Dp @ Quaternion().slerp(loc, w)
        spec[a["up"]], spec[a["fo"]], spec[a["ha"]] = f_up, f_fo, f_ha
        for bn, (k, j, ax) in a["fing"].items():
            if k == 0:
                ang = lerp(6.0, 2.0, w)
            else:
                relaxed = (10.0, 20.0, 14.0)[j] + k * 2.0
                flat = (5.0, 8.0, 6.0)[j]
                ang = lerp(relaxed, flat, w) + (1.5 * math.sin(1.1 * t + k) if w < 1 else 0.0)
            spec[bn] = (lambda ax, ang: (lambda Dp, P: Dp @ Quaternion(ax, rad(ang))))(ax, ang)
    arm_specs("R", -1.0, w_hand)
    arm_specs("L", 1.0, 0.0)

    for bn in ORDER:
        b = bones[bn]
        if b.parent:
            Dp = D[b.parent.name]; Pp[bn] = Pp[b.parent.name] + Dp @ (HEAD[bn] - HEAD[b.parent.name])
        else:
            Dp = Quaternion(); Pp[bn] = HEAD[bn].copy()
        Db = spec[bn](Dp, Pp[bn]) if bn in spec else Dp
        D[bn] = Db
        if bn in spec:
            R = REST[bn]
            q[bn] = R.inverted() @ Dp.inverted() @ Db @ R
    # face
    sk = {}
    blink = 0.0
    for c, half in ((31, 3.2), (112, 3.0), (150, 3.0)):
        x = (f - c) / half
        blink = max(blink, math.exp(-x * x * 1.6) if x < 0 else math.exp(-x * x * 0.7))
    sk["AU_45_Blink"] = min(1.0, blink * 1.05)
    sk["AU_41_LidDroop"] = 0.14
    sk["AU_12_LipCornerPuller"] = lerp(0.10, 0.42, ease(f, 44, 76))
    sk["AU_06_CheekRaiser"] = lerp(0.0, 0.30, ease(f, 46, 78))
    sk["AU_02_OuterBrowRaiser"] = 0.25 * math.sin(math.pi * ease(f, 22, 60)) + 0.10 * ease(f, 84, 104)
    sk["AU_01_InnerBrowRaiser"] = 0.15 * ease(f, 84, 104)
    sk["HB_14_NosetrilInflated"] = max(0.0, br) * 0.5
    xr = ease(f, 86, 118) if XRAY_ON else 0.0
    return q, sk, xr, Pp, D

# ------------------------------------------------------------------ bake keys
bpy.context.view_layer.objects.active = arm
keys = body.data.shape_keys.key_blocks
for kb in keys: kb.value = 0.0
q0, sk0, _, P0, D0 = pose(1)
for bn in q0:
    arm.pose.bones[bn].rotation_mode = "QUATERNION"
for f in range(0, NFRAMES + 2):
    q, sk, xr, _, _ = pose(f)
    for bn, quat in q.items():
        pb = arm.pose.bones[bn]
        if f > 0 and pb.rotation_quaternion.dot(quat) < 0: quat = -quat      # keep hemisphere continuous
        pb.rotation_quaternion = quat
        pb.keyframe_insert("rotation_quaternion", frame=f)
    for k, v in sk.items():
        if k in keys:
            keys[k].value = v; keys[k].keyframe_insert("value", frame=f)
    body["xray"] = xr
    body.keyframe_insert('["xray"]', frame=f)
print("SHAPEKEYS missing:", [k for k in sk0 if k not in keys])

# ------------------------------------------------------------------ heart
def beat(f):
    """returns (scale factor, glow) at ~70 bpm (25.7 frames per beat): lub-dub"""
    ph = ((f / FPS) * 70.0 / 60.0) % 1.0
    lub = math.exp(-((ph - 0.10) / 0.055) ** 2)
    dub = math.exp(-((ph - 0.36) / 0.060) ** 2)
    return 1.0 - 0.085 * lub - 0.04 * dub + 0.02 * math.sin(2 * math.pi * ph), 0.45 + 1.0 * lub + 0.55 * dub

def build_heart():
    mb = bpy.data.metaballs.new("heart_mb"); mb.resolution = 0.035; mb.render_resolution = 0.035; mb.threshold = 0.6
    def ball(co, r, sx=1, sy=1, sz=1, rot=None):
        e = mb.elements.new(type="ELLIPSOID"); e.co = co; e.radius = r
        e.size_x, e.size_y, e.size_z = sx, sy, sz
        if rot: e.rotation = rot
    def tube(pts, r):
        for i in range(len(pts) - 1):
            a, b = Vector(pts[i]), Vector(pts[i + 1]); n = max(2, int((b - a).length / (r * 0.45)))
            for k in range(n + (1 if i == len(pts) - 2 else 0)):
                e = mb.elements.new(type="BALL"); e.co = a.lerp(b, k / n); e.radius = r
    tilt = Quaternion((0, 1, 0), rad(-28))
    ball((0.06, 0.0, -0.12), 0.72, 0.80, 0.72, 1.0, tilt)          # ventricles
    ball((0.27, -0.03, -0.52), 0.42)                                # apex
    ball((-0.20, -0.14, 0.00), 0.50, 0.9, 0.8, 1.0)                 # right ventricle
    ball((0.26, 0.10, 0.30), 0.40)                                  # left atrium
    ball((-0.34, 0.02, 0.30), 0.40)                                 # right atrium
    tube([(0.02, 0.02, 0.30), (-0.02, 0.02, 0.70), (0.10, 0.08, 0.90), (0.30, 0.16, 0.88), (0.42, 0.22, 0.70), (0.44, 0.26, 0.30)], 0.23)   # aorta
    tube([(-0.06, -0.14, 0.30), (0.06, -0.12, 0.56), (0.30, -0.04, 0.66), (0.52, 0.04, 0.62)], 0.19)        # pulmonary
    tube([(-0.36, 0.02, 0.40), (-0.36, 0.04, 0.80)], 0.19)          # vena cava
    tmp = bpy.data.objects.new("heart_tmp", mb); scene.collection.objects.link(tmp)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
    bpy.data.objects.remove(tmp)
    for p in mesh.polygons: p.use_smooth = True
    ob = bpy.data.objects.new("heart", mesh); scene.collection.objects.link(ob)
    sm = ob.modifiers.new("smooth", "SMOOTH"); sm.factor = 0.8; sm.iterations = 6
    ss = ob.modifiers.new("ss", "SUBSURF"); ss.levels = 1; ss.render_levels = 1
    m, nt, nodes, links = new_mat("heart")
    out = N(nodes, "ShaderNodeOutputMaterial"); p = N(nodes, "ShaderNodeBsdfPrincipled")
    tc = N(nodes, "ShaderNodeTexCoord")
    nz = N(nodes, "ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3.0; nz.inputs["Detail"].default_value = 4.0
    links.new(tc.outputs["Object"], nz.inputs["Vector"])
    vor = N(nodes, "ShaderNodeTexVoronoi"); vor.feature = "DISTANCE_TO_EDGE"; vor.inputs["Scale"].default_value = 3.2
    warp = N(nodes, "ShaderNodeMixRGB"); warp.inputs[0].default_value = 0.25
    links.new(tc.outputs["Object"], warp.inputs[1]); links.new(nz.outputs["Color"], warp.inputs[2])
    links.new(warp.outputs[0], vor.inputs["Vector"])
    vein = maprange(nodes, links, vor.outputs["Distance"], 0.0, 0.05, 1.0, 0.0)      # thin vessel lines
    ramp = N(nodes, "ShaderNodeMix"); ramp.data_type = "RGBA"
    ramp.inputs[6].default_value = (0.62, 0.035, 0.03, 1); ramp.inputs[7].default_value = (0.95, 0.16, 0.10, 1)
    links.new(nz.outputs[0], ramp.inputs[0])
    col = N(nodes, "ShaderNodeMix"); col.data_type = "RGBA"
    links.new(math_node(nodes, links, "MULTIPLY", vein, 0.7), col.inputs[0]); links.new(ramp.outputs[2], col.inputs[6])
    col.inputs[7].default_value = (0.30, 0.01, 0.03, 1)
    links.new(col.outputs[2], p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = 0.22; p.inputs["Coat Weight"].default_value = 0.6
    p.inputs["Coat Roughness"].default_value = 0.08
    p.inputs["Subsurface Weight"].default_value = 0.6; p.inputs["Subsurface Radius"].default_value = (1.0, 0.1, 0.05)
    p.inputs["Subsurface Scale"].default_value = 0.012
    bump = N(nodes, "ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.35; bump.inputs["Distance"].default_value = 0.02
    links.new(math_node(nodes, links, "ADD", nz.outputs[0], math_node(nodes, links, "MULTIPLY", vein, 0.6)), bump.inputs["Height"])
    links.new(bump.outputs[0], p.inputs["Normal"])
    lw = N(nodes, "ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.35
    glow = N(nodes, "ShaderNodeAttribute", attribute_type="OBJECT", attribute_name="glow")
    ecol = N(nodes, "ShaderNodeMix"); ecol.data_type = "RGBA"
    links.new(lw.outputs["Facing"], ecol.inputs[0])
    ecol.inputs[6].default_value = (1.0, 0.03, 0.02, 1); ecol.inputs[7].default_value = (1.0, 0.16, 0.06, 1)
    links.new(ecol.outputs[2], p.inputs["Emission Color"])
    links.new(math_node(nodes, links, "MULTIPLY", glow.outputs["Fac"], 1.0), p.inputs["Emission Strength"])
    links.new(p.outputs[0], out.inputs[0])
    mesh.materials.append(m)
    return ob

heart = build_heart()
anchor = bpy.data.objects.new("heart_anchor", None); scene.collection.objects.link(anchor)
anchor.parent = arm; anchor.parent_type = "BONE"; anchor.parent_bone = "Bip01 Spine2"
scene.frame_set(1); bpy.context.view_layer.update()
HEART_C = (0.035, lerp(CHEST_Y, BACK_Y, 0.40), 1.335)       # his left of centre, mid-depth
hw = char_to_world(*HEART_C)
rotw = Matrix.Rotation(BODY_YAW, 4, "Z") @ Matrix.Rotation(rad(180), 4, "Z")   # heart front (-Y local) toward his front
anchor.matrix_world = Matrix.Translation(hw) @ Matrix.Rotation(BODY_YAW, 4, "Z")
bpy.context.view_layer.update()
heart.parent = anchor
HS = 0.084
# halo: soft red glow sphere (centre-strong, fades to nothing at the silhouette)
bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=1.0)
halo = bpy.context.active_object; halo.name = "halo"; halo.parent = anchor
halo.location = (0, 0, 0.012); halo.scale = (0.085, 0.07, 0.10)
for p in halo.data.polygons: p.use_smooth = True
m, nt, nodes, links = new_mat("halo")
out = N(nodes, "ShaderNodeOutputMaterial"); lw = N(nodes, "ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.5
g = N(nodes, "ShaderNodeAttribute", attribute_type="OBJECT", attribute_name="glow")
fac = math_node(nodes, links, "POWER", math_node(nodes, links, "SUBTRACT", 1.0, lw.outputs["Facing"]), 2.4)
tr = N(nodes, "ShaderNodeBsdfTransparent"); em = N(nodes, "ShaderNodeEmission"); em.inputs["Color"].default_value = (1.0, 0.10, 0.05, 1)
links.new(math_node(nodes, links, "MULTIPLY", g.outputs["Fac"], 1.6), em.inputs["Strength"])
mx = N(nodes, "ShaderNodeMixShader"); links.new(math_node(nodes, links, "MULTIPLY", fac, 0.55), mx.inputs[0])
links.new(tr.outputs[0], mx.inputs[1]); links.new(em.outputs[0], mx.inputs[2]); links.new(mx.outputs[0], out.inputs[0])
halo.data.materials.append(m)
halo.visible_shadow = False
# small red light so the hand / inner chest pick up the glow
hl = bpy.data.lights.new("heart_light", "POINT"); hl.color = (1.0, 0.12, 0.06); hl.shadow_soft_size = 0.05
hlo = bpy.data.objects.new("heart_light", hl); scene.collection.objects.link(hlo); hlo.parent = anchor; hlo.location = (0, -0.02, 0)
for f in range(0, NFRAMES + 2):
    s, gl = beat(f)
    xr = pose(f)[2]
    heart.scale = (HS * s, HS * s, HS * (1.0 - (1.0 - s) * 0.5)); heart.keyframe_insert("scale", frame=f)
    for o in (heart, halo):
        o["glow"] = gl * (0.15 + 1.25 * xr); o.keyframe_insert('["glow"]', frame=f)
    hl.energy = 14.0 * gl * xr; hl.keyframe_insert("energy", frame=f)
# simple rib cage + spine so the cutaway reads as "inside the body"
def build_ribs():
    cu = bpy.data.curves.new("ribs", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = 0.0055; cu.bevel_resolution = 3
    yc = (CHEST_Y + BACK_Y) * 0.5; hd = (BACK_Y - CHEST_Y) * 0.5 - 0.022
    def poly(pts, cyc=False):
        sp = cu.splines.new("NURBS"); sp.points.add(len(pts) - 1)
        for p_, c in zip(sp.points, pts): p_.co = (c[0] - HEART_C[0], c[1] - HEART_C[1], c[2] - HEART_C[2], 1)
        sp.use_endpoint_u = True; sp.order_u = 4; sp.resolution_u = 6
    for i in range(8):
        z0 = 1.475 - i * 0.034
        a = 0.075 + 0.060 * math.sin(min(1.0, (i + 1.5) / 5.0) * math.pi / 2)
        b = hd * (0.72 + 0.28 * math.sin(min(1.0, (i + 1) / 4.0) * math.pi / 2))
        for sgn in (-1, 1):
            pts = []
            for k in range(13):
                th = rad(10 + (146 - max(0, i - 5) * 12) * k / 12.0)
                pts.append((sgn * a * math.sin(th), yc + b * math.cos(th) * (1.0 if math.cos(th) > 0 else 0.92), z0 - 0.085 * (1 - math.cos(th)) / 2 + 0.02 * math.sin(th)))
            poly(pts)
    
    
    ob = bpy.data.objects.new("ribs", cu); scene.collection.objects.link(ob); ob.parent = anchor
    m, nt, nodes, links = new_mat("ribs")
    out = N(nodes, "ShaderNodeOutputMaterial"); tr = N(nodes, "ShaderNodeBsdfTransparent"); em = N(nodes, "ShaderNodeEmission")
    em.inputs["Color"].default_value = (0.62, 0.86, 1.0, 1); em.inputs["Strength"].default_value = 1.6
    lw = N(nodes, "ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.5
    mx = N(nodes, "ShaderNodeMixShader")
    links.new(maprange(nodes, links, lw.outputs["Facing"], 0.0, 1.0, 0.12, 0.50), mx.inputs[0])
    links.new(tr.outputs[0], mx.inputs[1]); links.new(em.outputs[0], mx.inputs[2]); links.new(mx.outputs[0], out.inputs[0])
    cu.materials.append(m); ob.visible_shadow = False
    # sternum (flat bar) and spine (stack of vertebra beads)
    bm = bmesh.new()
    def blob(c, sc, seg=12):
        r = bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=8, radius=1.0)
        for v in r["verts"]:
            v.co = Vector((v.co.x * sc[0] + c[0] - HEART_C[0], v.co.y * sc[1] + c[1] - HEART_C[1], v.co.z * sc[2] + c[2] - HEART_C[2]))
    for k in range(17):
        zz = 1.52 - k * 0.034
        blob((0, yc + hd * (0.90 + 0.10 * math.sin((zz - 1.0) * 5.0)), zz), (0.019, 0.019, 0.0135))
    me2 = bpy.data.meshes.new("spine"); bm.to_mesh(me2); bm.free()
    for p_ in me2.polygons: p_.use_smooth = True
    o2 = bpy.data.objects.new("spine", me2); scene.collection.objects.link(o2); o2.parent = anchor
    me2.materials.append(m); o2.visible_shadow = False
    return ob
ribs = build_ribs() if os.environ.get("RIBS", "1") == "1" else None
if ribs: 
    for sp in ribs.data.splines[-2:]: pass
if not XRAY_ON:
    for o in (heart, halo, hlo, ribs): 
        if o: o.hide_render = True

# ------------------------------------------------------------------ environment
rng = random.Random(7)
def simple_mat(name, color, rough=0.8, noise_scale=None, color2=None, bump=0.0):
    m, nt, nodes, links = new_mat(name)
    out = N(nodes, "ShaderNodeOutputMaterial"); p = N(nodes, "ShaderNodeBsdfPrincipled")
    p.inputs["Roughness"].default_value = rough
    if noise_scale:
        tc = N(nodes, "ShaderNodeTexCoord")
        nz = N(nodes, "ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = noise_scale; nz.inputs["Detail"].default_value = 6.0
        links.new(tc.outputs["Object"], nz.inputs["Vector"])
        mx = N(nodes, "ShaderNodeMix"); mx.data_type = "RGBA"
        mx.inputs[6].default_value = color; mx.inputs[7].default_value = color2 or color
        links.new(maprange(nodes, links, nz.outputs[0], 0.3, 0.7, 0, 1), mx.inputs[0]); links.new(mx.outputs[2], p.inputs["Base Color"])
        if bump:
            b = N(nodes, "ShaderNodeBump"); b.inputs["Strength"].default_value = bump
            links.new(nz.outputs[0], b.inputs["Height"]); links.new(b.outputs[0], p.inputs["Normal"])
    else:
        p.inputs["Base Color"].default_value = color
    links.new(p.outputs[0], out.inputs[0])
    return m

bpy.ops.mesh.primitive_plane_add(size=600)
ground = bpy.context.active_object; ground.name = "ground"
ground.data.materials.append(simple_mat("grass", (0.07, 0.26, 0.035, 1), 0.9, 0.9, (0.18, 0.40, 0.06, 1), 0.3))
# a pale path crossing behind the subject for a believable park
bpy.ops.mesh.primitive_plane_add(size=1); path = bpy.context.active_object; path.name = "path"
path.scale = (60, 2.2, 1); path.location = (0, 9.0, 0.01); path.rotation_euler.z = rad(8)
path.data.materials.append(simple_mat("path", (0.62, 0.56, 0.46, 1), 0.9, 6.0, (0.50, 0.45, 0.38, 1)))

leaf = simple_mat("leaf", (0.05, 0.22, 0.03, 1), 0.7, 1.6, (0.16, 0.42, 0.06, 1), 0.6)
leaf.node_tree.nodes["Principled BSDF"].inputs["Subsurface Weight"].default_value = 0.0
bark = simple_mat("bark", (0.10, 0.065, 0.04, 1), 0.9)
def tree(x, y, h, r):
    bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.16 * h / 6, depth=h * 0.55, location=(x, y, h * 0.275))
    bpy.context.active_object.data.materials.append(bark)
    for i in range(5):
        bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
        ph = [rng.uniform(0, 6.28) for _ in range(6)]
        for v in bm.verts:
            c = v.co
            d = 1.0 + 0.16 * math.sin(3.1 * c.x + ph[0]) * math.sin(2.7 * c.y + ph[1]) + 0.12 * math.sin(5.3 * c.z + ph[2]) + 0.07 * math.sin(9 * c.x + ph[3]) * math.sin(8 * c.z + ph[4])
            v.co = c * d
        mesh = bpy.data.meshes.new("canopy"); bm.to_mesh(mesh); bm.free()
        for p in mesh.polygons: p.use_smooth = True
        o = bpy.data.objects.new("canopy", mesh); scene.collection.objects.link(o)
        rr = r * rng.uniform(0.55, 0.9)
        o.scale = (rr, rr, rr * rng.uniform(0.75, 0.95))
        o.location = (x + rng.uniform(-0.5, 0.5) * r, y + rng.uniform(-0.5, 0.5) * r, h * 0.62 + rng.uniform(0.0, 0.5) * r)
        mesh.materials.append(leaf)
for (x, y, h, r) in [(-6.5, 16, 7.0, 3.0), (-11.5, 24, 9.0, 3.8), (7.5, 19, 7.5, 3.2), (13, 30, 10.0, 4.2), (-3.0, 40, 9.0, 4.0),
                     (4.0, 46, 10.0, 4.4), (-19, 36, 10, 4.5), (21, 44, 11, 5.0), (-9, 58, 11, 5), (11, 62, 12, 5.5)]:
    tree(x, y, h, r)
# hedge line + far hills close the horizon
for i in range(26):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.0, location=(-65 + i * 5.2 + rng.uniform(-1, 1), 75 + rng.uniform(-4, 4), 1.2))
    o = bpy.context.active_object; o.scale = (rng.uniform(3, 4.5), 3.0, rng.uniform(2.0, 4.2)); o.data.materials.append(leaf)
    for p in o.data.polygons: p.use_smooth = True
hill = simple_mat("hill", (0.10, 0.27, 0.12, 1), 0.95, 0.05, (0.16, 0.36, 0.14, 1))
for (x, y, sx, sz) in [(-140, 420, 220, 34), (120, 460, 260, 46), (10, 520, 300, 28)]:
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=1.0, location=(x, y, -4))
    o = bpy.context.active_object; o.scale = (sx, 120, sz); o.data.materials.append(hill)
    for p in o.data.polygons: p.use_smooth = True

# ------------------------------------------------------------------ light
SUN_EL, SUN_AZ = rad(40), rad(-52)        # azimuth measured from -Y (camera side) toward +X (screen right)... see vector below
sun_dir = Vector((math.sin(rad(48)) * math.cos(SUN_EL), -math.cos(rad(48)) * math.cos(SUN_EL), math.sin(SUN_EL)))  # toward the sun
world = bpy.data.worlds.new("sky"); scene.world = world; world.use_nodes = True
wn, wl = world.node_tree.nodes, world.node_tree.links; wn.clear()
wo = wn.new("ShaderNodeOutputWorld"); bg = wn.new("ShaderNodeBackground"); sky = wn.new("ShaderNodeTexSky")
sky.sky_type = os.environ.get("SKYTYPE", "MULTIPLE_SCATTERING") if ENGINE == "CYCLES" else "HOSEK_WILKIE"
if sky.sky_type != "HOSEK_WILKIE":
    sky.sun_disc = False; sky.sun_elevation = SUN_EL
    sky.sun_rotation = math.atan2(sun_dir.x, sun_dir.y)
    sky.air_density = 1.0; sky.aerosol_density = 0.6; sky.ozone_density = 1.6
else:
    sky.sun_direction = sun_dir; sky.turbidity = 2.2
SKY_STRENGTH = float(os.environ.get("SKY", "0.11"))
bg.inputs["Strength"].default_value = SKY_STRENGTH
# deepen the sky toward a saturated "explainer" blue without touching its lighting much
hsv = wn.new("ShaderNodeHueSaturation"); hsv.inputs["Saturation"].default_value = 1.25
wl.new(sky.outputs[0], hsv.inputs["Color"]); wl.new(hsv.outputs[0], bg.inputs["Color"])
bg2 = wn.new("ShaderNodeBackground"); bg2.inputs["Strength"].default_value = SKY_STRENGTH * float(os.environ.get("SKYCAM", "1.5"))
h2 = wn.new("ShaderNodeHueSaturation"); h2.inputs["Saturation"].default_value = 1.9
tint = wn.new("ShaderNodeMixRGB"); tint.blend_type = "MULTIPLY"; tint.inputs[0].default_value = 1.0; tint.inputs[2].default_value = (0.62, 0.86, 1.25, 1)
wl.new(sky.outputs[0], h2.inputs["Color"]); wl.new(h2.outputs[0], tint.inputs[1]); wl.new(tint.outputs[0], bg2.inputs["Color"])
lp = wn.new("ShaderNodeLightPath"); mxw = wn.new("ShaderNodeMixShader")
wl.new(lp.outputs["Is Camera Ray"], mxw.inputs[0]); wl.new(bg.outputs[0], mxw.inputs[1]); wl.new(bg2.outputs[0], mxw.inputs[2])
wl.new(mxw.outputs[0], wo.inputs[0])

sun = bpy.data.lights.new("sun", "SUN"); sun.energy = float(os.environ.get("SUN", "6.0")); sun.angle = rad(2.5); sun.color = (1.0, 0.93, 0.82)
suno = bpy.data.objects.new("sun", sun); scene.collection.objects.link(suno)
suno.rotation_euler = sun_dir.to_track_quat("Z", "Y").to_euler()

head_w = A_W @ HEAD["Bip01 Head"]
def area(name, loc, target, size, power, color=(1, 1, 1), spec=1.0, diff=1.0):
    l = bpy.data.lights.new(name, "AREA"); l.size = size; l.energy = power; l.color = color
    l.specular_factor = spec; l.diffuse_factor = diff
    o = bpy.data.objects.new(name, l); scene.collection.objects.link(o); o.location = loc
    o.rotation_euler = (Vector(loc) - Vector(target)).to_track_quat("Z", "Y").to_euler()
    return o
rim = area("rim", (-1.5, 1.9, 2.25), head_w + Vector((0, 0, -0.25)), 1.0, float(os.environ.get("RIM", "1500")))
fill = area("fill", (-2.2, -2.2, 1.5), head_w, 2.5, float(os.environ.get("FILL", "22")), (0.80, 0.90, 1.0))
eyel = area("eye", (0.30, -2.2, 1.78), head_w, 0.7, 90, (1, 1, 1), spec=1.0, diff=0.0)

# ------------------------------------------------------------------ camera
cam = bpy.data.cameras.new("cam"); camo = bpy.data.objects.new("cam", cam); scene.collection.objects.link(camo)
scene.camera = camo
cam.lens = 85; cam.sensor_width = 36; cam.clip_start = 0.1; cam.clip_end = 2000
cam.dof.use_dof = True; cam.dof.aperture_fstop = 2.4; cam.dof.aperture_blades = 0
aim_pt = Vector((0.02, 0.0, 1.415))
for f in range(0, NFRAMES + 2):
    w = (f - 1) / (NFRAMES - 1.0); w = w * w * (3 - 2 * w) * 0.5 + w * 0.5       # gentle ease on a slow push
    pos = Vector((0.06, lerp(-2.62, -2.30, w), lerp(1.30, 1.32, w)))
    camo.location = pos
    camo.rotation_euler = (pos - aim_pt).to_track_quat("Z", "Y").to_euler()
    cam.dof.focus_distance = (Vector((head_w.x, head_w.y - 0.09, head_w.z + 0.06)) - pos).length
    camo.keyframe_insert("location", frame=f); camo.keyframe_insert("rotation_euler", frame=f)
    cam.keyframe_insert("dof.focus_distance", frame=f)

# ------------------------------------------------------------------ render settings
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

scene.view_settings.view_transform = "AgX"
try: scene.view_settings.look = os.environ.get("LOOK", "AgX - Punchy")
except Exception as e: print("LOOK fail", e)
scene.view_settings.exposure = float(os.environ.get("EXPO", "0.0"))
scene.render.image_settings.file_format = "PNG"
scene.render.use_motion_blur = os.environ.get("MB", "1") == "1"
scene.render.motion_blur_shutter = 0.5
if ENGINE == "CYCLES":
    scene.render.engine = "CYCLES"
    c = scene.cycles
    print("cycles device:", use_gpu(c))
    c.samples = SAMPLES; c.use_adaptive_sampling = True; c.adaptive_threshold = 0.03
    c.use_denoising = os.environ.get("DN", "1") == "1"; c.denoiser = "OPENIMAGEDENOISE"
    try:
        c.denoising_use_gpu = True; c.denoising_prefilter = "FAST"
        print("DENOISE gpu", c.denoising_use_gpu, c.denoising_prefilter, c.denoising_input_passes)
    except Exception as ex: print("DENOISE opt fail", ex)
    c.max_bounces = 6; c.diffuse_bounces = 2; c.glossy_bounces = 3; c.transparent_max_bounces = 16; c.transmission_bounces = 4
    c.sample_clamp_indirect = 6.0
    scene.render.use_persistent_data = True
else:
    scene.render.engine = "BLENDER_EEVEE"
    e = scene.eevee
    e.taa_render_samples = SAMPLES; e.use_raytracing = True; e.use_shadows = True
    for m in bpy.data.materials:
        try: m.surface_render_method = "DITHERED"; m.use_transparency_overlap = True
        except Exception: pass

# ------------------------------------------------------------------ go
mode = argv[0]
if mode == "still":
    os.makedirs(os.path.dirname(os.path.abspath(argv[2])), exist_ok=True)
    scene.frame_set(int(argv[1])); scene.render.filepath = os.path.abspath(argv[2])
    bpy.ops.render.render(write_still=True)
elif mode == "render":
    import time; _t0 = time.time(); _tl = [_t0]
    def _post(sc, *a):
        print("FRAMETIME %d %.1f" % (sc.frame_current, time.time() - _tl[0])); _tl[0] = time.time()
    bpy.app.handlers.render_post.append(_post)
    scene.frame_start, scene.frame_end = int(argv[1]), int(argv[2])
    os.makedirs(os.path.abspath(argv[3]), exist_ok=True)
    scene.render.filepath = os.path.join(os.path.abspath(argv[3]), "f_")
    bpy.ops.render.render(animation=True)
    print("ANIMTIME %.1f s for %d frames" % (time.time() - _t0, scene.frame_end - scene.frame_start + 1))
elif mode == "save":
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(argv[1]))
if os.environ.get("DEBUG"):
    Aq = A_W.to_quaternion()
    for f in (1, 100):
        Dd = pose(f)[4]
        scene.frame_set(f); bpy.context.view_layer.update()
        hb = arm.pose.bones["Bip01 Head"]
        real = (arm.matrix_world @ hb.matrix).to_quaternion() @ (REST["Bip01 Head"].inverted() @ fwd)
        print("DBG", f, "body fwd", tuple(round(c, 2) for c in Aq @ fwd), "head fwd calc", tuple(round(c, 2) for c in Aq @ (Dd["Bip01 Head"] @ fwd)), "real", tuple(round(c, 2) for c in real),
              "cam", tuple(round(c, 2) for c in camo.location))
