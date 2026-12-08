"""film.py - 2.5D multiplane cut-out history clip, built from nothing.
  blender -b --factory-startup -P film.py -- still <frame> <out.png>
  blender -b --factory-startup -P film.py -- render <start> <end> <dir>
Layers are painted by draw.py (Pillow pre-step, run automatically when layers/ is missing or older than draw.py).
Blender's own Python has numpy but no Pillow, so draw.py runs with a normal Python that has both:
set CINE3D_PYTHON=/path/to/python3 if the one on PATH has no Pillow (pip install pillow numpy).
CINE3D_LAYERS=<folder> moves the painted layers (default: layers/ next to this file, about 16 MB).
Measured on an Apple M4: about 1.1 s per frame (two EEVEE passes + numpy post); painting takes about 25 s once.
Every transform is a pure function of the frame number (see apply()).
"""
import bpy, sys, os, json, math, subprocess
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
LAY = os.path.abspath(os.environ.get('CINE3D_LAYERS') or os.path.join(HERE, 'layers'))
argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else ['still', '1', os.path.join('out', 'still.png')]

# ------------------------------------------------------------------ paint layers if needed
def ensure_layers():
    meta = os.path.join(LAY, 'meta.json'); src = os.path.join(HERE, 'draw.py')
    if os.path.exists(meta) and os.path.getmtime(meta) >= os.path.getmtime(src):
        return
    for py in (os.environ.get('CINE3D_PYTHON'), 'python3', 'python', '/usr/local/bin/python3', '/opt/homebrew/bin/python3',
               '/usr/bin/python3'):
        if not py:
            continue
        try:
            if subprocess.run([py, '-c', 'import PIL, numpy'], capture_output=True).returncode == 0:
                subprocess.run([py, src, LAY, 'all'], check=True)
                return
        except FileNotFoundError:
            pass
    raise SystemExit('doodle-history: no Python with Pillow + numpy found for draw.py. '
                     'Run "python3 -m pip install pillow numpy" or set CINE3D_PYTHON=/path/to/python3')

ensure_layers()
META = json.load(open(os.path.join(LAY, 'meta.json')))
RIG = META['rig']

# ------------------------------------------------------------------ constants
W, H, FPS, NF = 720, 1280, 30, 170
D0 = 12.0                 # camera distance to the character plane in the wide shot
CX0, CZ0 = 0.0, 2.7       # design-space centre of the wide shot
D1, PUSHX, CZ1 = 5.67, 2.25, 1.72
F_PUSH0, F_PUSH1 = 72, 112
F_HIT = 104               # arrow thunk
F_WORRY = 122
SAMPLES = 64
FSTOP = 0.55

# ------------------------------------------------------------------ scene
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = 'BLENDER_EEVEE'
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = W, H, 100
sc.render.fps = FPS
sc.frame_start, sc.frame_end = 1, NF
sc.view_settings.view_transform = 'Standard'
sc.view_settings.look = 'None'
sc.render.image_settings.file_format = 'PNG'
sc.render.image_settings.color_mode = 'RGBA'
sc.eevee.taa_render_samples = SAMPLES
sc.render.use_motion_blur = False
world = bpy.data.worlds.new('w'); sc.world = world
world.use_nodes = True
world.node_tree.nodes['Background'].inputs[0].default_value = (0, 0, 0, 1)

col_world = bpy.data.collections.new('world'); sc.collection.children.link(col_world)
col_ov = bpy.data.collections.new('overlay'); sc.collection.children.link(col_ov)

MATS = {}
def material(name):
    if name in MATS:
        return MATS[name]
    img = bpy.data.images.load(os.path.join(LAY, name + '.png'))
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    tex = nt.nodes.new('ShaderNodeTexImage'); tex.image = img; tex.extension = 'CLIP'
    em = nt.nodes.new('ShaderNodeEmission')
    tr = nt.nodes.new('ShaderNodeBsdfTransparent')
    mix = nt.nodes.new('ShaderNodeMixShader')
    oi = nt.nodes.new('ShaderNodeObjectInfo')
    mul = nt.nodes.new('ShaderNodeMath'); mul.operation = 'MULTIPLY'
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    nt.links.new(tex.outputs['Color'], em.inputs['Color'])
    nt.links.new(tex.outputs['Alpha'], mul.inputs[0]); nt.links.new(oi.outputs['Alpha'], mul.inputs[1])
    nt.links.new(mul.outputs[0], mix.inputs[0])
    nt.links.new(tr.outputs[0], mix.inputs[1]); nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs['Surface'])
    m.surface_render_method = 'DITHERED'
    m.use_backface_culling = False
    MATS[name] = m
    return m

def plane(name, tex, b, coll, nx=1, nz=1):
    """quad (or grid) in the XZ plane; b = (x0,x1,z0,z1) relative to the pivot"""
    x0, x1, z0, z1 = b
    verts, uvs, faces = [], [], []
    for j in range(nz + 1):
        for i in range(nx + 1):
            u, v = i / nx, j / nz
            verts.append((x0 + (x1 - x0) * u, 0, z0 + (z1 - z0) * v)); uvs.append((u, v))
    for j in range(nz):
        for i in range(nx):
            a = j * (nx + 1) + i
            faces.append((a, a + 1, a + nx + 2, a + nx + 1))
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces)
    uv = me.uv_layers.new()
    for poly in me.polygons:
        for li, vi in zip(poly.loop_indices, poly.vertices):
            uv.data[li].uv = uvs[vi]
    me.materials.append(material(tex))
    ob = bpy.data.objects.new(name, me); coll.objects.link(ob)
    return ob

def empty(name, coll, parent=None):
    ob = bpy.data.objects.new(name, None); coll.objects.link(ob)
    if parent: ob.parent = parent
    return ob

_zc = [0]
def sprite(name, tex=None, parent=None, coll=None, nx=1, nz=1):
    """cut-out piece; each new piece sits 3 mm nearer the lens than the previous one"""
    tex = tex or name
    m = META['sprites'][tex]
    ob = plane(name, tex, (m['x0'], m['x1'], m['y0'], m['y1']), coll or col_world, nx, nz)
    if parent: ob.parent = parent
    _zc[0] += 1
    ob.location.y = -0.003 * _zc[0]
    return ob

def P(ob, x=None, z=None, rot=None, sx=None, sz=None, a=None, show=None):
    if x is not None: ob.location.x = x
    if z is not None: ob.location.z = z
    if rot is not None: ob.rotation_euler.y = -math.radians(rot)     # +rot = counter-clockwise on screen
    if sx is not None: ob.scale.x = sx
    if sz is not None: ob.scale.z = sz
    if a is not None: ob.color = (1, 1, 1, a)
    if show is not None:
        ob.hide_render = not show; ob.hide_viewport = not show

# ------------------------------------------------------------------ background / foreground layers
BG = {}
def layer(name, depth=None, x=0.0, z=0.0):
    m = META['layers'][name]
    depth = m['depth'] if depth is None else depth
    ob = plane(name, name, (m['x0'], m['x1'], m['z0'], m['z1']), col_world)
    k = (D0 + depth) / D0                       # scale so the wide shot matches the 2D design
    ob.scale = (k, 1, k)
    ob['k'] = k; ob['dx'] = x; ob['dz'] = z
    ob.location = (CX0 + (x - CX0) * k, depth, CZ0 + (z - CZ0) * k)
    BG[name] = ob
    return ob

def place(ob, x, z):                            # design-space position of a layer's own origin
    k = ob['k']
    ob.location.x = CX0 + (x - CX0) * k; ob.location.z = CZ0 + (z - CZ0) * k

layer('sky')
layer('cloud0', x=-1.7, z=8.35); layer('cloud1', x=2.7, z=7.0); layer('cloud2', x=-3.0, z=6.9)
for n in ('mountains', 'farhills', 'townhill', 'nearhill', 'ground', 'verge', 'fg1'):
    layer(n)
layer('fg2_0', depth=-7.0, x=-2.5, z=-3.9); layer('fg2_1', depth=-7.0, x=3.6, z=-4.25)
def layer_copy(name, src, depth, x, z):
    META['layers'][name] = dict(META['layers'][src]); MATS[name] = material(src)
    return layer(name, depth=depth, x=x, z=z)
layer_copy('fg2_2', 'fg2_0', -6.0, 7.6, -4.1)

# ------------------------------------------------------------------ characters
group = empty('group', col_world)               # everything that marches
SOL = []
for i in (2, 1, 0):                             # leftmost soldier is nearest so no helmet hides a face
    s = RIG['soldier']; d = {}
    d['root'] = empty('s%d_root' % i, col_world, group)
    d['root'].location = (RIG['soldiers_x'][i], -0.05 * (3 - i) - 0.02, 0)
    d['shadow'] = sprite('s%d_shadow' % i, 'shadow', d['root'])
    d['hip'] = empty('s%d_hip' % i, col_world, d['root'])
    d['spear'] = sprite('s%d_spear' % i, 's_spear', d['hip'])
    d['legb'] = sprite('s%d_legb' % i, 's_legb', d['hip'])
    d['legf'] = sprite('s%d_legf' % i, 's_legf', d['hip'])
    d['body'] = sprite('s%d_body' % i, 's_body', d['hip'])
    d['headp'] = empty('s%d_headp' % i, col_world, d['hip'])
    d['heads'] = [sprite('s%d_head_%s' % (i, t), None, d['headp']) for t in 'abc']
    d['shield'] = sprite('s%d_shield' % i, 's_shield', d['hip'])
    d['i'] = i
    SOL.append(d)

G = {}
g = RIG['general']
G['root'] = empty('g_root', col_world, group); G['root'].location = (RIG['general_x'], 0.04, 0)
G['shadow'] = sprite('g_shadow', 'shadow', G['root'])
G['hc'] = empty('h_c', col_world, G['root'])
G['tail'] = sprite('h_tail', None, G['hc'])
G['lff'] = sprite('h_lff', 'h_legf', G['hc']); G['lbf'] = sprite('h_lbf', 'h_legf', G['hc'])
G['cape'] = None
G['body'] = sprite('h_body', None, G['hc'])
G['lfn'] = sprite('h_lfn', 'h_legn', G['hc']); G['lbn'] = sprite('h_lbn', 'h_legn', G['hc'])
G['neck'] = sprite('h_neck', None, G['hc'])
G['seat'] = empty('g_seat', col_world, G['hc'])
G['cape'] = sprite('g_cape', None, G['seat'], nx=16, nz=5)
G['torso'] = sprite('g_torso', None, G['seat'])
G['leg'] = sprite('g_leg', None, G['seat'])
G['headp'] = empty('g_headp', col_world, G['seat'])
G['plume'] = sprite('g_plume', None, G['headp'])
G['head'] = sprite('g_head', None, G['headp'])
G['eyes'] = {e: sprite('g_eyes_' + e, None, G['headp']) for e in ('smug', 'blink', 'shock', 'worry')}
G['brows'] = {e: sprite('g_brows_' + e, None, G['headp']) for e in ('smug', 'shock', 'worry')}
G['mouth'] = {e: sprite('g_mouth_' + e, None, G['headp']) for e in ('smug', 'shock', 'worry')}
G['sweat'] = sprite('g_sweat', None, G['headp'])
G['arm_point'] = sprite('g_arm_point', None, G['seat'])
G['arm_worry'] = sprite('g_arm_worry', None, G['seat'])
CAPE_CO = np.array([v.co[:] for v in G['cape'].data.vertices], np.float32)

# props / fx (world space, in front of the general's plane)
FX = {}
FX['arrow_fly'] = sprite('arrow_fly'); FX['arrow_stuck'] = sprite('arrow_stuck'); FX['mound'] = sprite('mound')
FX['impact'] = sprite('impact')
FX['puffs'] = [sprite('puff%d' % k, 'puff%d' % (k % 2)) for k in range(5)]
FX['pebbles'] = [sprite('pebble%d' % k, 'pebble') for k in range(4)]
for o in [FX['arrow_fly'], FX['arrow_stuck'], FX['mound'], FX['impact']] + FX['puffs'] + FX['pebbles']:
    o.location.y -= 0.05
rng = np.random.default_rng(5)
MOTES = []
for k in range(0):
    o = plane('mote%d' % k, 'mote', (-0.06, 0.06, -0.06, 0.06), col_world)
    o['p'] = [float(v) for v in rng.random(5)]
    MOTES.append(o)

# ------------------------------------------------------------------ camera + screen-space overlay
cam_d = bpy.data.cameras.new('cam'); cam = bpy.data.objects.new('cam', cam_d); sc.collection.objects.link(cam)
sc.camera = cam
cam_d.sensor_fit = 'VERTICAL'; cam_d.sensor_height = 36.0
cam_d.lens = 18.0 / (6.4 / D0)                 # 33.75 mm: the wide frame is 7.2 x 12.8 units at D0
cam_d.clip_start, cam_d.clip_end = 0.05, 3000
cam.rotation_euler = (math.radians(90), 0, 0)
cam_d.dof.aperture_fstop = FSTOP
cam_d.dof.aperture_blades = 0
OVD = 10.0                                      # overlay planes ride 10 units in front of the lens
ovroot = empty('ovroot', col_ov, cam); ovroot.location = (0, 0, -OVD)
ovroot.rotation_euler = (math.radians(-90), 0, 0)   # back to XZ-plane convention
ovroot.scale = (OVD / D0,) * 3
OV = {n: sprite(n, None, ovroot, col_ov) for n in ('label', 'cap1', 'cap2')}

# ------------------------------------------------------------------ timing helpers
def sm(x):
    x = min(max(x, 0.0), 1.0); return x * x * (3 - 2 * x)
def smr(x):
    x = min(max(x, 0.0), 1.0); return x * x * x * (x * (6 * x - 15) + 10)
def backout(x, s=2.2):
    x = min(max(x, 0.0), 1.0) - 1; return x * x * ((s + 1) * x + s) + 1
def travel(f):
    v = 0.010
    if f <= 94: return v * f
    u = min(f - 94, 8.0)
    return v * 94 + v * (u - u * u / 16)
def walk_amp(f):
    return 1 - sm((f - 93) / 9.0)
def pop(u, a=0.22, sq=0.12):
    """squash on the hit frame, then a damped stretch"""
    if u < 0: return 1.0
    return 1 - sq * math.exp(-u / 1.5) + a * math.exp(-u / 6.0) * math.sin(u * 0.7)

SBLINK = {0: (44, 131), 1: (20, 88, 150), 2: (63, 140)}

def apply(f):
    f = float(f)
    T = travel(f); Wk = walk_amp(f)
    ph = 2 * math.pi * f / 16.0
    group.location.x = T
    u = f - F_HIT
    # ---------------- soldiers
    s = RIG['soldier']
    for d in SOL:
        i = d['i']; p = ph + i * 1.9
        bump = F_HIT + 2 + (2 - i) * 4                    # chain-reaction halt
        ub = f - bump
        lurch = 0.10 * math.exp(-ub / 5.0) * math.sin(ub * 0.6) if ub >= 0 else 0.0
        sy = pop(ub, 0.12, 0.10)
        d['root'].location.x = RIG['soldiers_x'][i] + lurch + (0.0 if i == 2 else 0.0)
        d['root'].scale = (1 / math.sqrt(sy), 1, sy)
        bob = 0.045 * abs(math.sin(p)) * Wk
        P(d['hip'], s['hip'][0], s['hip'][1] + bob, rot=-2.0 * Wk + 1.5 * math.sin(p) * Wk - 14 * lurch)
        P(d['legf'], s['legf'][0], 0, rot=27 * math.sin(p) * Wk)
        P(d['legb'], s['legb'][0], 0, rot=-27 * math.sin(p) * Wk)
        P(d['body'], 0, 0)
        P(d['spear'], s['spear'][0], s['spear'][1] + 0.02 * math.sin(p - 0.9) * Wk,
          rot=s['spear_rot'] + 3.0 * math.sin(p - 0.9) * Wk - 60 * lurch)
        P(d['headp'], s['head'][0], s['head'][1] + 0.022 * abs(math.sin(p - 0.5)) * Wk,
          rot=2.5 * math.sin(p - 0.7) * Wk - 30 * lurch)
        P(d['shield'], s['shield'][0], s['shield'][1] + 0.018 * math.sin(2 * p - 1.0) * Wk,
          rot=s['shield_rot'] + 1.8 * math.sin(p - 1.0) * Wk)
        blink = any(b <= f < b + 3 for b in SBLINK[i])
        st = 2 if ub >= 0 else (1 if blink else 0)
        for k, h in enumerate(d['heads']):
            P(h, show=(k == st))
        P(d['shadow'], 0.02, 0.0, sx=0.46 - 0.3 * bob, sz=0.5)
    # ---------------- horse + general
    sy = pop(u)
    G['root'].scale = (1 / math.sqrt(sy), 1, sy)
    hb = 0.035 * abs(math.sin(ph + 0.4)) * Wk
    rear = 7.0 * math.exp(-u / 7.0) * math.sin(u * 0.55) if u >= 0 else 0.0
    P(G['hc'], g['hc'][0], g['hc'][1] + hb, rot=1.2 * math.sin(ph) * Wk + rear * 0.5)
    lg = 24 * Wk
    br = 1 - Wk                                        # braced stance once halted
    P(G['lfn'], *g['legf_near'], rot=lg * math.sin(ph) + 12 * br); P(G['lbn'], *g['legb_near'], rot=-lg * math.sin(ph) - 7 * br)
    P(G['lff'], *g['legf_far'], rot=-lg * math.sin(ph) + 5 * br); P(G['lbf'], *g['legb_far'], rot=lg * math.sin(ph) - 13 * br)
    P(G['neck'], *g['neck'], rot=3.5 * math.sin(ph - 0.6) * Wk + rear * 1.6)
    P(G['tail'], *g['tail'], rot=7 * math.sin(ph * 0.5 + 1) + 5 * math.sin(ph - 1.2) * Wk - rear * 2)
    P(G['body'], 0, 0)
    P(G['seat'], g['seat'][0], g['seat'][1] + 0.02 * abs(math.sin(ph - 0.3)) * Wk, rot=1.5 * math.sin(ph - 0.5) * Wk - rear * 0.8)
    P(G['torso'], 0, 0); P(G['leg'], *g['leg'], rot=5 * math.sin(ph - 0.8) * Wk + rear)
    shiver = 0.007 * math.sin(f * 2.4) * sm((f - F_WORRY) / 6.0)
    hpop = 0.10 * math.exp(-u / 5.0) * abs(math.sin(u * 0.6)) if u >= 0 else 0.0
    P(G['headp'], g['head'][0] + shiver, g['head'][1] + 0.025 * abs(math.sin(ph - 0.8)) * Wk + hpop,
      rot=3.0 * math.sin(ph - 1.0) * Wk + 4.0 * (1 - sm(u / 4.0)) - rear * 0.6 - 3.0 * sm((f - F_WORRY) / 8.0))
    P(G['plume'], *g['plume'], rot=5 * math.sin(ph - 1.6) * Wk + 2 * math.sin(f * 0.21) - rear * 3.2)
    if f < F_HIT + 1: ex = 'smug'
    elif f < F_WORRY: ex = 'shock'
    else: ex = 'worry'
    blink = (38 <= f < 41) or (146 <= f < 149)
    fs = 1 + 0.10 * math.exp(-(f - F_WORRY) / 3.0) if f >= F_WORRY else (1 + 0.14 * math.exp(-u / 3.0) if u >= 1 else 1)
    for e, o in G['eyes'].items():
        P(o, show=(e == ('blink' if blink else ex)))
    for e, o in G['brows'].items():
        P(o, z=(0.035 * math.exp(-u / 4.0) if (ex == 'shock') else 0.0) + (0.012 * math.sin(f * 0.5) if ex == 'worry' else 0),
          show=(e == ex))
    for e, o in G['mouth'].items():
        P(o, show=(e == ex), sz=fs if ex == 'shock' else 1.0)
    P(G['sweat'], g['sweat'][0], g['sweat'][1] - 0.10 * sm((f - F_WORRY - 4) / 36.0), show=f >= F_WORRY + 4,
      sx=0.85 * backout((f - F_WORRY - 4) / 6.0), sz=0.85 * backout((f - F_WORRY - 4) / 6.0))
    if f < F_WORRY:
        fl = (-62 * backout(u / 5.0, 3.0) + 7 * math.sin(u * 1.3) * math.exp(-u / 7.0)) if u >= 0 else 0.0
        P(G['arm_point'], *g['arm'], rot=24 + 3 * math.sin(ph - 1.2) * Wk + fl, show=True)
        P(G['arm_worry'], show=False)
    else:
        k = backout((f - F_WORRY) / 6.0)
        P(G['arm_point'], show=False)
        P(G['arm_worry'], g['arm'][0], g['arm'][1], rot=-22 * (1 - k) + 1.5 * math.sin(f * 2.4), sx=k * 0.3 + 0.7, sz=k * 0.3 + 0.7, show=True)
    # cape: travelling sine wave on the mesh, droops when the march stops
    co = CAPE_CO.copy()
    dd = np.clip(-co[:, 0], 0, None)
    amp = 0.045 + 0.055 * Wk
    co[:, 2] += amp * dd ** 1.3 * np.sin(5.2 * dd - 0.62 * f) + 0.02 * dd * np.sin(9.0 * dd - 0.9 * f + 1.0)
    G['cape'].data.vertices.foreach_set('co', co.ravel()); G['cape'].data.update()
    swing = (-16 * math.exp(-u / 6.0) * math.cos(u * 0.5)) if u >= 0 else 0.0
    P(G['cape'], *g['cape'], rot=-6 + 4 * math.sin(ph - 2.0) * Wk + 22 * (1 - Wk) + swing)
    P(G['shadow'], 0.05, 0.0, sx=0.86, sz=0.6)
    # ---------------- arrow, dust, pebbles
    ax = travel(200) + RIG['arrow_x']; az = -0.04
    ang = -13.0
    fly = F_HIT - 6 <= f < F_HIT
    if fly:
        t = (F_HIT - f) / 6.0
        dx, dz = math.sin(math.radians(-ang)), math.cos(math.radians(-ang))
        P(FX['arrow_fly'], ax + dx * 6.6 * t, az + dz * 6.6 * t, rot=ang, sz=1.5, show=True)
    else:
        P(FX['arrow_fly'], show=False)
    stuck = f >= F_HIT
    P(FX['arrow_stuck'], ax, az, rot=ang + (9 * math.exp(-u / 7.0) * math.sin(u * 1.9) if stuck else 0), show=stuck)
    P(FX['mound'], ax - 0.02, az + 0.0, sx=backout(u / 4.0) if stuck else 0, sz=backout(u / 4.0) if stuck else 0, show=stuck)
    P(FX['impact'], ax, az + 0.05, sx=0.7 + 0.12 * u, sz=0.7 + 0.12 * u, show=0 <= u < 5)
    for k, o in enumerate(FX['puffs']):
        uu = (u - k * 0.7) / 26.0
        if 0 <= uu < 1:
            e = 1 - (1 - uu) ** 3
            dirx = (-0.42, 0.62, -0.2, 0.36, 0.08)[k]; dirz = (0.22, 0.25, 0.62, 0.58, 0.85)[k]
            sz_ = (0.35 + 0.75 * e) * (1.0, 0.9, 0.75, 0.7, 0.6)[k]
            P(o, ax + dirx * e, az + 0.08 + dirz * e, rot=20 * e * (1 if k % 2 else -1), sx=sz_, sz=sz_,
              a=1 - sm((uu - 0.45) / 0.55), show=True)
        else:
            P(o, show=False)
    for k, o in enumerate(FX['pebbles']):
        if 0 <= u < 20:
            vx = (-0.055, 0.05, -0.025, 0.03)[k]; vz = (0.085, 0.095, 0.12, 0.11)[k]
            z = az + 0.05 + vz * u - 0.006 * u * u
            P(o, ax + vx * u, max(z, az - 0.02), rot=40 * u, show=z > az - 0.03)
        else:
            P(o, show=False)
    # ---------------- sky life
    place(BG['cloud0'], -1.7 + 0.0028 * f, 8.35); place(BG['cloud1'], 2.7 + 0.004 * f, 7.0); place(BG['cloud2'], -3.0 + 0.004 * f, 6.9)
    # ---------------- camera
    e = smr((f - F_PUSH0) / (F_PUSH1 - F_PUSH0))
    creep = 0.45 * (1 - f / F_PUSH0) if f < F_PUSH0 else 0.0
    D = D0 + creep + (D1 - D0) * e
    shake = math.exp(-u / 4.0) if u >= 0 else 0.0
    cx = CX0 - 0.12 + T + PUSHX * e + 0.02 * math.sin(f * 0.07) + 0.035 * shake * math.sin(u * 2.6)
    cz = CZ0 + (CZ1 - CZ0) * e + 0.015 * math.sin(f * 0.05 + 1) - 0.05 * shake * math.cos(u * 2.1)
    cam.location = (cx, -D, cz)
    cam_d.dof.focus_distance = D + 0.05
    # dust motes drifting in the light (design-ish space around the camera path)
    for o in MOTES:
        p = o['p']
        dep = -2.5 - 3.0 * p[0]
        o.location = (-3 + 9 * p[1] + 0.004 * f + 0.15 * math.sin(f * 0.03 + 6 * p[3]), dep,
                      0.2 + 4.5 * p[2] + 0.003 * f + 0.1 * math.sin(f * 0.04 + 6 * p[4]))
        sc_ = 0.5 + 0.9 * p[3]
        o.scale = (sc_, 1, sc_); o.color = (1, 1, 1, 0.32)
    # ---------------- overlay lettering (screen units: frame = 7.2 x 12.8)
    k = backout((f - 10) / 9.0)
    P(OV['label'], -1.42, 4.95, rot=4 + 1.2 * math.sin(f * 0.09), sx=0.9 * k, sz=0.9 * k, show=f >= 10)
    k = backout((f - 22) / 8.0) * (1 - sm((f - 96) / 5.0))
    P(OV['cap1'], 0, -4.6, rot=-1.5, sx=0.95 * k, sz=0.95 * k, show=22 <= f < 101)
    k = backout((f - F_HIT - 3) / 7.0, 3.0)
    P(OV['cap2'], 0, -4.6, rot=2 + 5 * math.exp(-(f - F_HIT - 3) / 5.0) * math.sin(f * 1.7), sx=1.15 * k, sz=1.15 * k, show=f >= F_HIT + 3)

# ------------------------------------------------------------------ post (numpy, inside Blender)
_post = {}
def post_maps():
    if _post: return _post
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u = (xx / W - 0.5) * 2; v = (yy / H - 0.5) * 2            # v=+1 is the top row (Blender rows go bottom-up)
    r = np.sqrt((u * 0.95) ** 2 + (v * 0.80) ** 2)
    vig = 1 - 0.34 * np.clip((r - 0.62) / 0.62, 0, 1) ** 1.6
    _post['vig'] = np.dstack([vig, vig ** 1.12, vig ** 1.3])   # vignette falls to a warm brown, not grey
    dl = np.sqrt((u - 0.75) ** 2 + ((v - 0.80) * 1.25) ** 2)
    _post['leak'] = (np.clip(1 - dl / 1.7, 0, 1) ** 2 * 0.20)[..., None] * np.array([1.0, 0.86, 0.60], np.float32)
    rng = np.random.default_rng(11)
    fine = rng.normal(0, 1, (H, W)).astype(np.float32)
    fine = (fine + np.roll(fine, 1, 0) + np.roll(fine, 1, 1)) / 1.8
    coarse = rng.normal(0, 1, (H // 6 + 1, W // 6 + 1)).astype(np.float32)
    coarse = np.kron(coarse, np.ones((6, 6), np.float32))[:H, :W]
    coarse = (coarse + np.roll(coarse, 3, 0) + np.roll(coarse, 3, 1) + np.roll(coarse, (3, 3), (0, 1))) / 4
    fib = rng.normal(0, 1, (H, W // 24 + 1)).astype(np.float32)
    fib = np.kron(fib, np.ones((1, 24), np.float32))[:, :W]
    _post['paper'] = (1 + 0.020 * fine + 0.016 * coarse + 0.005 * fib)[..., None]
    return _post

def read_px(path):
    im = bpy.data.images.load(path)
    a = np.empty(W * H * 4, np.float32); im.pixels.foreach_get(a)
    bpy.data.images.remove(im)
    return a.reshape(H, W, 4)

def write_px(arr, path):
    im = bpy.data.images.new('out', W, H, alpha=False)
    out = np.ones((H, W, 4), np.float32); out[..., :3] = np.clip(arr, 0, 1)
    im.pixels.foreach_set(out.ravel())
    im.filepath_raw = path; im.file_format = 'PNG'; im.save()
    bpy.data.images.remove(im)

def render_frame(f, out):
    sc.frame_set(int(f)); apply(f)
    tmp = os.path.join(os.path.dirname(out), '_tmp_%s' % os.path.basename(out))
    # pass A: the multiplane world through the real lens (depth of field on)
    col_world.hide_render = False; col_ov.hide_render = True
    sc.render.film_transparent = False; cam_d.dof.use_dof = True
    sc.eevee.taa_render_samples = SAMPLES
    sc.render.filepath = tmp + '_a.png'; bpy.ops.render.render(write_still=True)
    # pass B: screen-space lettering, sharp, on a transparent film
    col_world.hide_render = True; col_ov.hide_render = False
    sc.render.film_transparent = True; cam_d.dof.use_dof = False
    sc.eevee.taa_render_samples = 16
    sc.render.filepath = tmp + '_b.png'; bpy.ops.render.render(write_still=True)
    A = read_px(tmp + '_a.png'); B = read_px(tmp + '_b.png')
    pm = post_maps()
    img = A[..., :3]
    img = 1 - (1 - img) * (1 - pm['leak'])            # warm light leak from the sun corner (screen)
    img = img * pm['vig']
    a = B[..., 3:4]
    img = B[..., :3] * a + img * (1 - a)
    img = img * pm['paper']
    write_px(img, out)
    os.remove(tmp + '_a.png'); os.remove(tmp + '_b.png')

if __name__ == '__main__':
    mode = argv[0]
    if mode == 'still':
        os.makedirs(os.path.dirname(os.path.abspath(argv[2])), exist_ok=True)
        render_frame(int(argv[1]), os.path.abspath(argv[2]))
    elif mode == 'render':
        a, b, d = int(argv[1]), int(argv[2]), os.path.abspath(argv[3])
        os.makedirs(d, exist_ok=True)
        import time
        t0 = time.time()
        for f in range(a, b + 1):
            render_frame(f, os.path.join(d, 'f_%04d.png' % f))
        print('RENDERED %d frames, %.2f s/frame' % (b - a + 1, (time.time() - t0) / (b - a + 1)), flush=True)
