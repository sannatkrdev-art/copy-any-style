"""draw.py - paints every layer of the doodle-history clip with PIL + numpy.
Run:  python3 draw.py <outdir> [all|chars|bg|nopreview]   (needs Pillow + numpy; film.py calls this for you)
Also writes flat 2D previews (<outdir>/_preview_wide.jpg, _preview_close.jpg) for art checks without Blender.
Writes <outdir>/*.png and <outdir>/meta.json (sprite bounds in scene units, rig offsets).
Everything is procedural and seeded; no external assets, no fonts.
"""
import sys, os, json, math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageChops

OUT = sys.argv[1] if len(sys.argv) > 1 else 'layers'
os.makedirs(OUT, exist_ok=True)
SS = 2                       # supersample for ink sprites
LW = 0.030                   # ink line weight in scene units
META = {'sprites': {}, 'layers': {}, 'rig': {}}

# ------------------------------------------------------------------ palette
INK = (46, 31, 28)
HEADW = (252, 246, 234)
RED = (203, 58, 44)
GOLD = (236, 180, 66)
BRONZE = (206, 150, 74)
LEATHER = (126, 80, 50)
HORSE = (182, 116, 68)
MANE = (78, 50, 40)
MUZ = (238, 216, 188)
WOOD = (156, 108, 64)
STEEL = (214, 212, 202)
SHF = (0.80, 0.72, 0.74)     # multiply tone for the single soft shadow

# ------------------------------------------------------------------ paths
def cr(pts, closed=True, n=14):
    P = [np.array(p, float) for p in pts]
    m = len(P); out = []
    rng = range(m) if closed else range(m - 1)
    for i in rng:
        if closed:
            p0, p1, p2, p3 = P[(i - 1) % m], P[i], P[(i + 1) % m], P[(i + 2) % m]
        else:
            p0, p1, p2, p3 = P[max(i - 1, 0)], P[i], P[i + 1], P[min(i + 2, m - 1)]
        for j in range(n):
            t = j / n
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    if not closed:
        out.append(P[-1])
    return [tuple(p) for p in out]

def resample(poly, step, closed):
    P = np.array(poly, float)
    if closed:
        P = np.vstack([P, P[:1]])
    d = np.hypot(*np.diff(P, axis=0).T)
    L = np.concatenate([[0], np.cumsum(d)])
    n = max(4, int(L[-1] / step))
    t = np.linspace(0, L[-1], n, endpoint=not closed)
    return list(zip(np.interp(t, L, P[:, 0]), np.interp(t, L, P[:, 1]))), L[-1]

def wobble(poly, amp, seed, closed, length):
    rng = np.random.default_rng(seed)
    P = np.array(poly, float); n = len(P)
    t = np.arange(n) / n
    k1 = max(1, round(length / 0.55)); k2 = max(2, round(length / 0.21))
    out = P.copy()
    for ax in (0, 1):
        ph = rng.random(2) * 6.283
        d = 0.65 * np.sin(6.283 * k1 * t + ph[0]) + 0.35 * np.sin(6.283 * k2 * t + ph[1])
        if not closed:                      # keep ends put
            d *= np.clip(np.minimum(t, 1 - t) * 8, 0, 1)
        out[:, ax] += amp * d
    return [tuple(p) for p in out]

def mk(pts, closed=True, smooth=True, wob=0.008, seed=1, step=0.010):
    p = cr(pts, closed) if smooth else list(pts)
    p, L = resample(p, step, closed)
    if wob:
        p = wobble(p, wob, seed, closed, L)
    return p

def ell(cx, cy, rx, ry, rot=0, a0=0, a1=360, n=72):
    out = []
    cr_, sr = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    for i in range(n + (0 if a1 - a0 >= 360 else 1)):
        a = math.radians(a0 + (a1 - a0) * i / n)
        x, y = rx * math.cos(a), ry * math.sin(a)
        out.append((cx + x * cr_ - y * sr, cy + x * sr + y * cr_))
    return out

def tr(pts, dx=0, dy=0, s=1.0, rot=0, ox=0, oy=0):
    c, si = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    return [(ox + dx + (x * c - y * si) * s, oy + dy + (x * si + y * c) * s) for x, y in pts]

def K(col):
    return tuple(int(round(v)) for v in col[:3]) + (255,)

# ------------------------------------------------------------------ ink sprite
class Sp:
    def __init__(s, name, x0, x1, y0, y1, S=360, ss=SS):
        s.name, s.x0, s.x1, s.y0, s.y1, s.S, s.ss = name, x0, x1, y0, y1, S, ss
        s.k = S * ss
        s.W, s.H = int(round((x1 - x0) * S)), int(round((y1 - y0) * S))
        s.im = Image.new('RGBA', (s.W * ss, s.H * ss), (0, 0, 0, 0))
        s.d = ImageDraw.Draw(s.im)

    def P(s, pts):
        return [((x - s.x0) * s.k, (s.y1 - y) * s.k) for x, y in pts]

    def fill(s, poly, col):
        s.d.polygon(s.P(poly), fill=K(col))

    def line(s, poly, w=LW, col=INK, closed=False):
        r = w * s.k / 2
        c = K(col)
        pp, _ = resample(poly, max(w / 3.5, 0.004), closed)
        for x, y in s.P(pp):
            s.d.ellipse((x - r, y - r, x + r, y + r), fill=c)

    def _m(s, poly):
        m = Image.new('L', s.im.size, 0)
        ImageDraw.Draw(m).polygon(s.P(poly), fill=255)
        return m

    def clip(s, maskpoly, poly, col):
        m = ImageChops.multiply(s._m(maskpoly), s._m(poly))
        s.im.paste(K(col), None, m)

    def shade(s, maskpoly, light=None, dark=None, f=SHF):
        m = s._m(maskpoly)
        if light is not None:
            m = ImageChops.multiply(m, ImageChops.invert(s._m(light)))
        if dark is not None:
            m = ImageChops.multiply(m, s._m(dark))
        a = np.asarray(s.im).astype(np.float32)
        mm = np.asarray(m).astype(np.float32)[..., None] / 255
        a[..., :3] *= 1 - (1 - np.array(f, np.float32)) * mm
        s.im.paste(Image.fromarray(a.astype(np.uint8), 'RGBA'))

    def blob(s, pts, col, w=LW, ink=INK, closed=True, smooth=True, wob=0.008, seed=1,
             light=None, dark=None, f=SHF):
        """filled inked shape with optional one-tone shadow. returns polygon"""
        poly = mk(pts, closed, smooth, wob, seed)
        s.fill(poly, col)
        if light is not None or dark is not None:
            s.shade(poly, light, dark, f)
        if w:
            s.line(poly, w, ink, closed=True)
        return poly

    def limb(s, pts, width, col, w=LW, ink=INK, smooth=True, seed=3):
        p = mk(pts, False, smooth, 0.004, seed)
        s.line(p, width + 2 * w, ink)
        s.line(p, width, col)
        return p

    def stroke(s, pts, w=LW, col=INK, smooth=True, seed=5, wob=0.005):
        p = mk(pts, False, smooth, wob, seed)
        s.line(p, w, col)

    def image(s):
        return s.im.convert('RGBa').resize((s.W, s.H), Image.LANCZOS).convert('RGBA')

    def save(s):
        s.image().save(os.path.join(OUT, s.name + '.png'))
        META['sprites'][s.name] = dict(x0=s.x0, x1=s.x1, y0=s.y0, y1=s.y1)

# ------------------------------------------------------------------ faces
FX = -0.035

def eye(sp, x, y, s, kind, far=False):
    rx, ry = (0.040, 0.074) if far else (0.047, 0.080)
    rx *= s; ry *= s
    if kind == 'dot':
        sp.fill(ell(x, y, rx, ry), INK)
    elif kind == 'blink':
        sp.stroke([(x - 0.06 * s, y + 0.005), (x, y - 0.03 * s), (x + 0.06 * s, y + 0.005)], 0.034 * s)
    elif kind == 'lid':
        sp.fill(ell(x, y - 0.012 * s, rx * 1.05, ry * 0.95), INK)
        sp.fill([(x - 0.09 * s, y + 0.012 * s), (x + 0.09 * s, y + 0.012 * s),
                 (x + 0.09 * s, y + 0.12 * s), (x - 0.09 * s, y + 0.12 * s)], HEADW)
        sp.stroke([(x - 0.075 * s, y + 0.018 * s), (x + 0.075 * s, y + 0.006 * s)], 0.034 * s, smooth=False)
    elif kind == 'wide':
        r = (0.078 if far else 0.09) * s
        p = mk(ell(x, y + 0.01 * s, r, r * 1.08), wob=0.003)
        sp.fill(p, (255, 255, 255)); sp.line(p, 0.027 * s, INK, True)
        sp.fill(ell(x + 0.02 * s, y - 0.005 * s, 0.026 * s, 0.03 * s), INK)
    elif kind == 'worry':
        sp.fill(ell(x, y, rx * 1.15, ry * 1.1), INK)
        sp.fill(ell(x + 0.014 * s, y + 0.032 * s, 0.015 * s, 0.017 * s), (255, 255, 255))

def brow(sp, pts, s, c):
    sp.stroke([(c[0] + (x + FX) * s, c[1] + y * s) for x, y in pts], 0.056 * s, smooth=len(pts) > 2)

def face(sp, c, s, expr, parts=('eyes', 'brows', 'mouth')):
    cx, cy = c
    e1 = (cx + (0.13 + FX) * s, cy - 0.06 * s); e2 = (cx + (0.355 + FX) * s, cy - 0.05 * s)
    def M(pts): return [(cx + (x + FX) * s, cy + y * s) for x, y in pts]
    ek = {'smug': 'lid', 'bored': 'lid', 'blink': 'blink', 'shock': 'wide', 'surprised': 'wide',
          'worry': 'worry', 'happy': 'dot', 'grumpy': 'dot'}[expr]
    if 'eyes' in parts:
        eye(sp, e1[0], e1[1], s, ek); eye(sp, e2[0], e2[1], s, ek, True)
    if 'brows' in parts:
        B = {'smug': ([(0.045, 0.055), (0.215, 0.035)], [(0.285, 0.105), (0.365, 0.15), (0.445, 0.115)]),
             'bored': ([(0.05, 0.06), (0.21, 0.06)], [(0.29, 0.07), (0.44, 0.07)]),
             'blink': ([(0.05, 0.06), (0.21, 0.06)], [(0.29, 0.07), (0.44, 0.07)]),
             'shock': ([(0.04, 0.105), (0.13, 0.15), (0.22, 0.115)], [(0.285, 0.125), (0.365, 0.165), (0.445, 0.13)]),
             'surprised': ([(0.04, 0.10), (0.13, 0.14), (0.22, 0.11)], [(0.285, 0.12), (0.365, 0.155), (0.445, 0.125)]),
             'worry': ([(0.035, 0.045), (0.205, 0.125)], [(0.295, 0.135), (0.455, 0.065)]),
             'happy': ([(0.045, 0.075), (0.13, 0.105), (0.215, 0.08)], [(0.29, 0.085), (0.365, 0.115), (0.44, 0.09)]),
             'grumpy': ([(0.04, 0.115), (0.21, 0.05)], [(0.295, 0.055), (0.45, 0.105)])}[expr]
        brow(sp, B[0], s, c); brow(sp, B[1], s, c)
    if 'mouth' in parts:
        w = 0.034 * s
        if expr == 'smug':
            sp.stroke(M([(0.12, -0.255), (0.22, -0.305), (0.33, -0.285), (0.405, -0.215)]), w)
            sp.stroke(M([(0.385, -0.18), (0.43, -0.235)]), w, smooth=False)
        elif expr == 'shock':
            p = mk(M(ell(0.25, -0.30, 0.075, 0.105)), wob=0.004)
            sp.fill(p, (120, 44, 40)); sp.line(p, 0.03 * s, INK, True)
        elif expr == 'worry':
            sp.stroke(M([(0.10, -0.275), (0.16, -0.245), (0.22, -0.285), (0.28, -0.245), (0.34, -0.285), (0.395, -0.255)]), w)
        elif expr in ('bored', 'blink'):
            sp.stroke(M([(0.16, -0.275), (0.345, -0.27)]), w, smooth=False)
        elif expr == 'happy':
            sp.stroke(M([(0.13, -0.225), (0.25, -0.315), (0.385, -0.225)]), w)
        elif expr == 'grumpy':
            sp.stroke(M([(0.14, -0.295), (0.26, -0.24), (0.38, -0.29)]), w)
        elif expr == 'surprised':
            p = mk(M(ell(0.26, -0.28, 0.045, 0.058)), wob=0.003)
            sp.fill(p, (120, 44, 40)); sp.line(p, 0.028 * s, INK, True)

def head_base(sp, c, s, metal, crest=True, seed=1):
    cx, cy = c
    rx, ry = 0.5 * s, 0.47 * s
    def M(pts): return [(cx + x * s, cy + y * s) for x, y in pts]
    if crest:   # short horsehair ridge, drawn behind the helmet
        p = sp.blob(M([(-0.43, 0.30), (-0.40, 0.60), (-0.16, 0.79), (0.14, 0.80), (0.38, 0.64), (0.45, 0.36),
                       (0.2, 0.40), (-0.2, 0.40)]), RED, seed=seed + 1,
                    light=M(ell(0.1, 0.38, 0.62, 0.38)))
        for a in (150, 125, 100, 75, 50):
            r = math.radians(a)
            sp.stroke(M([(0.02 + 0.50 * math.cos(r), 0.40 + 0.26 * math.sin(r)),
                         (0.02 + 0.56 * math.cos(r), 0.40 + 0.36 * math.sin(r))]), 0.018 * s, smooth=False)
    hp = mk(ell(cx, cy, rx, ry), wob=0.006, seed=seed)
    sp.fill(hp, HEADW)
    sp.shade(hp, light=ell(cx + 0.075 * s, cy + 0.065 * s, rx, ry), f=(0.90, 0.86, 0.84))
    sp.line(hp, LW, INK, True)
    # helmet
    arc = ell(0, 0, 0.535, 0.505, a0=24, a1=202, n=40)
    low = cr([arc[-1], (-0.64, -0.30), (-0.43, -0.27), (-0.34, -0.40), (-0.2, -0.43), (-0.12, -0.24),
              (-0.08, 0.04), (0.10, 0.15), (0.32, 0.215), arc[0]], closed=False, n=8)
    hel = mk(M(arc + low[1:-1]), smooth=False, wob=0.005, seed=seed + 2)
    sp.fill(hel, metal)
    sp.shade(hel, light=M(ell(0.10, 0.10, 0.50, 0.50)))
    sp.line(hel, LW, INK, True)
    sp.stroke(M([(-0.52, -0.10), (-0.34, -0.06), (-0.09, 0.115), (0.11, 0.22), (0.32, 0.285), (0.455, 0.30)]), 0.02 * s)
    sp.fill(ell(cx - 0.20 * s, cy - 0.20 * s, 0.028 * s, 0.028 * s), INK)       # rivet

def soldier_head(i, expr, tag):
    sp = Sp('s%d_head_%s' % (i, tag), -0.78, 0.72, -0.12, 1.42)
    c = (0.03, 0.47)
    head_base(sp, c, 1.0, BRONZE, seed=10 * i + 3)
    face(sp, c, 1.0, expr)
    sp.save()

# ------------------------------------------------------------------ soldier parts
def soldier_parts():
    for i, ex in enumerate(('bored', 'happy', 'grumpy')):
        soldier_head(i, ex, 'a'); soldier_head(i, 'blink', 'b'); soldier_head(i, 'surprised', 'c')
    # body (pivot = hip centre)
    sp = Sp('s_body', -0.45, 0.48, -0.25, 0.72)
    body = mk([(-0.23, 0.62), (0.0, 0.64), (0.25, 0.62), (0.31, 0.50), (0.27, 0.22), (0.30, 0.05), (0.35, -0.15),
               (0.0, -0.17), (-0.33, -0.15), (-0.28, 0.05), (-0.25, 0.22), (-0.30, 0.50)], seed=4)
    sp.fill(body, RED)
    sp.clip(body, [(-1, 0.26), (1, 0.26), (1, 1), (-1, 1)], BRONZE)
    sp.clip(body, [(-1, 0.26), (1, 0.26), (1, 0.17), (-1, 0.17)], LEATHER)
    sp.clip(body, [(-1, -0.08), (1, -0.08), (1, -1), (-1, -1)], GOLD)
    sp.shade(body, light=tr(body, dx=0.11, dy=0.03))
    for x in (-0.16, 0.0, 0.16):
        sp.stroke([(x * 0.95, 0.16), (x * 1.15, -0.08)], 0.016, smooth=False)
    sp.stroke([(-0.26, 0.262), (0.28, 0.262)], 0.018, smooth=False)
    sp.stroke([(-0.26, 0.17), (0.28, 0.17)], 0.018, smooth=False)
    sp.stroke([(-0.31, -0.08), (0.33, -0.08)], 0.018, smooth=False)
    sp.stroke([(-0.02, 0.50), (0.10, 0.42), (0.22, 0.50)], 0.018)
    sp.line(body, LW, INK, True)
    sp.save()
    # legs (pivot = hip)
    for nm, f in (('s_legf', None), ('s_legb', (0.84, 0.78, 0.78))):
        sp = Sp(nm, -0.22, 0.36, -0.60, 0.12)
        p = sp.blob([(-0.085, 0.06), (0.085, 0.06), (0.08, -0.36), (-0.08, -0.36)], HEADW, smooth=False, seed=6)
        b = sp.blob([(-0.10, -0.30), (0.10, -0.30), (0.115, -0.40), (0.24, -0.43), (0.27, -0.52), (-0.10, -0.52)],
                    LEATHER, seed=7, wob=0.004)
        sp.stroke([(-0.09, -0.36), (0.10, -0.36)], 0.016, smooth=False)
        if f:
            sp.shade(ell(0, -0.2, 1, 1), f=f)
        sp.save()
    # spear (pivot = grip)
    sp = Sp('s_spear', -0.16, 0.16, -0.85, 2.52)
    sp.blob([(-0.024, -0.78), (0.024, -0.78), (0.024, 2.08), (-0.024, 2.08)], WOOD, w=0.022, smooth=False, wob=0.003)
    sp.blob([(0, 2.46), (0.08, 2.22), (0.035, 2.06), (-0.035, 2.06), (-0.08, 2.22)], STEEL, w=0.024, smooth=False,
            wob=0.003, light=[(0, 2.5), (0.2, 2.5), (0.2, 2.0), (0, 2.0)])
    sp.stroke([(0, 2.40), (0, 2.10)], 0.012, smooth=False)
    sp.blob([(-0.04, 2.02), (0.04, 2.02), (0.04, 2.09), (-0.04, 2.09)], GOLD, w=0.02, smooth=False, wob=0.002)
    sp.save()
    # shield (pivot = centre)
    sp = Sp('s_shield', -0.42, 0.42, -0.60, 0.60)
    def sq(a, b, n=4.0, cnt=80):
        out = []
        for i in range(cnt):
            t = 6.2832 * i / cnt
            c_, s_ = math.cos(t), math.sin(t)
            out.append((a * math.copysign(abs(c_) ** (2 / n), c_), b * math.copysign(abs(s_) ** (2 / n), s_)))
        return out
    o = mk(sq(0.33, 0.52), smooth=False, wob=0.007, seed=8)
    inn = mk(sq(0.265, 0.455), smooth=False, wob=0.005, seed=9)
    sp.fill(o, GOLD); sp.fill(inn, RED)
    for a in (0, 90, 180, 270):               # sunburst rays
        L = 0.30 if a in (90, 270) else 0.19
        sp.fill(tr([(0.10, -0.035), (L, 0), (0.10, 0.035)], rot=a), GOLD)
    for a in (45, 135, 225, 315):
        sp.fill(tr([(0.10, -0.025), (0.17, 0), (0.10, 0.025)], rot=a), GOLD)
    sp.shade(o, light=tr(o, dx=0.10, dy=0.07))
    sp.line(inn, 0.018, INK, True)
    sp.line(o, LW, INK, True)
    sp.blob(ell(0, 0, 0.105, 0.105), GOLD, w=0.024, wob=0.003, light=ell(0.03, 0.03, 0.10, 0.10))
    sp.save()

# ------------------------------------------------------------------ general + horse
GC = (0.03, 0.53)      # general head centre relative to neck pivot
GS = 1.12

def general_parts():
    B = (-0.95, 0.85, -0.14, 1.30)
    sp = Sp('g_head', *B)
    head_base(sp, GC, GS, GOLD, crest=False, seed=41)
    sp.save()
    for part, exprs in (('eyes', ('smug', 'blink', 'shock', 'worry')), ('brows', ('smug', 'shock', 'worry')),
                        ('mouth', ('smug', 'shock', 'worry'))):
        for ex in exprs:
            sp = Sp('g_%s_%s' % (part, ex), *B)
            face(sp, GC, GS, ex, (part,))
            sp.save()
    # plume (pivot = top of helmet)
    sp = Sp('g_plume', -1.05, 0.62, -0.42, 0.62)
    p = sp.blob([(0.44, -0.14), (0.40, 0.20), (0.10, 0.47), (-0.34, 0.42), (-0.70, 0.16), (-0.90, -0.26),
                 (-0.66, -0.18), (-0.46, 0.0), (-0.25, -0.10), (0.2, -0.12)], RED, seed=12,
                light=tr(ell(0, 0, 1, 1), dx=0.0, dy=0.0, s=1) and
                mk([(0.5, -0.05), (0.42, 0.3), (0.10, 0.6), (-0.4, 0.55), (-0.82, 0.2), (-0.95, -0.2), (-0.74, -0.02),
                    (-0.5, 0.2), (-0.2, 0.26), (0.1, 0.2), (0.3, 0.0)], wob=0))
    for a, b in (((0.30, 0.10), (0.36, 0.22)), ((0.12, 0.26), (0.14, 0.40)), ((-0.12, 0.28), (-0.18, 0.41)),
                 ((-0.36, 0.20), (-0.46, 0.32)), ((-0.56, 0.04), (-0.68, 0.12)), ((-0.68, -0.12), (-0.80, -0.08))):
        sp.stroke([a, b], 0.018, smooth=False)
    sp.save()
    # sweat drop
    sp = Sp('g_sweat', -0.12, 0.12, -0.16, 0.20)
    sp.blob([(0, 0.15), (0.06, 0.0), (0.05, -0.08), (0, -0.11), (-0.05, -0.08), (-0.06, 0.0)], (190, 224, 232),
            w=0.022, wob=0.002, light=ell(0.03, 0.0, 0.07, 0.14))
    sp.save()
    # torso (pivot = seat)
    sp = Sp('g_torso', -0.55, 0.58, -0.30, 0.78)
    sk = sp.blob([(-0.27, 0.16), (0.29, 0.16), (0.42, -0.13), (0.05, -0.18), (-0.38, -0.14)], HEADW, seed=14)
    sp.clip(sk, [(-1, -0.04), (1, -0.04), (1, -1), (-1, -1)], RED)
    for x in (-0.2, -0.07, 0.07, 0.21):
        sp.stroke([(x, 0.14), (x * 1.45, -0.13)], 0.016, smooth=False)
    sp.line(sk, LW, INK, True)
    cu = mk([(-0.23, 0.63), (0.0, 0.66), (0.25, 0.63), (0.32, 0.50), (0.29, 0.13), (0.0, 0.10), (-0.27, 0.13),
             (-0.30, 0.50)], seed=15)
    sp.fill(cu, GOLD)
    sp.clip(cu, [(-1, 0.21), (1, 0.21), (1, 0.12), (-1, 0.12)], RED)
    sp.shade(cu, light=tr(cu, dx=0.12, dy=0.03))
    sp.stroke([(-0.27, 0.21), (0.30, 0.21)], 0.018, smooth=False)
    sp.stroke([(-0.12, 0.47), (-0.02, 0.40), (0.07, 0.46)], 0.018)
    sp.stroke([(0.09, 0.46), (0.18, 0.40), (0.26, 0.47)], 0.018)
    sp.stroke([(0.07, 0.38), (0.07, 0.25)], 0.016, smooth=False)
    sp.line(cu, LW, INK, True)
    sp.blob(ell(-0.2, 0.57, 0.065, 0.065), GOLD, w=0.022, wob=0.002)      # cape clasp
    sp.save()
    # near leg (pivot = hip)
    sp = Sp('g_leg', -0.2, 0.6, -0.78, 0.16)
    sp.limb([(0.0, 0.0), (0.20, -0.16), (0.21, -0.48)], 0.17, HEADW, seed=16)
    sp.blob([(0.10, -0.42), (0.32, -0.42), (0.33, -0.56), (0.47, -0.60), (0.49, -0.69), (0.10, -0.69)], LEATHER,
            seed=17, wob=0.004)
    sp.stroke([(0.11, -0.49), (0.32, -0.49)], 0.016, smooth=False)
    sp.save()
    # pointing arm (pivot = shoulder, drawn along +x)
    sp = Sp('g_arm_point', -0.2, 0.98, -0.22, 0.24)
    sp.limb([(0.62, 0.035), (0.84, 0.045)], 0.062, HEADW, smooth=False)
    sp.limb([(0.0, 0.0), (0.52, 0.0)], 0.135, HEADW, smooth=False)
    sp.blob(ell(0.585, 0.0, 0.098, 0.092), HEADW, wob=0.003, seed=18)
    sp.stroke([(0.56, 0.05), (0.60, 0.085), (0.645, 0.07)], 0.02)
    sp.stroke([(0.60, -0.02), (0.655, -0.02)], 0.016, smooth=False)
    sp.blob([(0.10, -0.085), (0.22, -0.085), (0.22, 0.085), (0.10, 0.085)], RED, w=0.022, smooth=False, wob=0.003)
    sp.blob(ell(0.0, 0.0, 0.125, 0.12), GOLD, wob=0.004, seed=19, light=ell(0.03, 0.03, 0.12, 0.12))
    sp.save()
    # worried arm (hand to mouth)
    sp = Sp('g_arm_worry', -0.2, 0.6, -0.36, 0.52)
    sp.limb([(0.0, 0.0), (0.27, -0.17), (0.31, 0.22)], 0.135, HEADW, smooth=False)
    sp.blob(ell(0.315, 0.29, 0.10, 0.095), HEADW, wob=0.003, seed=20)
    for x in (0.27, 0.315, 0.36):
        sp.stroke([(x, 0.385), (x, 0.33)], 0.016, smooth=False)
    sp.blob(ell(0.0, 0.0, 0.125, 0.12), GOLD, wob=0.004, seed=19, light=ell(0.03, 0.03, 0.12, 0.12))
    sp.save()
    # cape (pivot = clasp, streams to the left)
    sp = Sp('g_cape', -1.34, 0.14, -0.86, 0.22)
    cp = mk([(0.05, 0.07), (-0.32, 0.11), (-0.72, 0.04), (-1.13, -0.10), (-1.22, -0.28), (-1.08, -0.40),
             (-1.19, -0.60), (-1.0, -0.74), (-0.6, -0.66), (-0.25, -0.50), (0.03, -0.30)], seed=21)
    sp.fill(cp, RED)
    sp.shade(cp, dark=mk([(-0.05, -0.08), (-0.6, -0.14), (-1.15, -0.30), (-1.12, -0.42), (-0.6, -0.30), (-0.05, -0.20)], wob=0))
    sp.shade(cp, dark=mk([(0.05, -0.34), (-0.5, -0.50), (-1.1, -0.62), (-1.1, -0.9), (0.05, -0.9)], wob=0))
    sp.stroke([(-0.5, -0.02), (-0.9, -0.12)], 0.016)
    sp.stroke([(-0.4, -0.36), (-0.8, -0.46)], 0.016)
    sp.line(cp, LW, INK, True)
    sp.save()

    # ---------- horse
    sp = Sp('h_body', -1.0, 1.0, -0.52, 0.56)
    hb = mk([(-0.86, 0.08), (-0.72, 0.34), (-0.3, 0.39), (0.1, 0.34), (0.5, 0.40), (0.82, 0.24), (0.87, -0.06),
             (0.66, -0.32), (0.1, -0.39), (-0.5, -0.37), (-0.8, -0.2)], seed=23)
    sp.fill(hb, HORSE)
    sp.shade(hb, light=tr(hb, dx=0.04, dy=0.17))
    sp.line(hb, LW, INK, True)
    sc = mk([(-0.40, 0.42), (0.32, 0.40), (0.36, -0.03), (0.29, -0.12), (-0.38, -0.10), (-0.44, -0.01)], seed=24)
    sp.fill(sc, RED)
    sp.clip(sc, [(-1, -0.02), (1, -0.02), (1, -1), (-1, -1)], GOLD)
    sp.shade(sc, light=tr(sc, dx=0.10, dy=0.0))
    sp.stroke([(-0.42, -0.02), (0.35, -0.02)], 0.016, smooth=False)
    sp.line(sc, LW, INK, True)
    sp.stroke([(0.36, 0.22), (0.62, 0.05), (0.80, 0.10)], 0.02)
    sp.save()
    sp = Sp('h_neck', -0.5, 1.0, -0.4, 1.12)
    sp.blob([(-0.30, 0.0), (-0.36, 0.2), (-0.27, 0.22), (-0.30, 0.43), (-0.19, 0.43), (-0.18, 0.64), (-0.05, 0.63),
             (0.0, 0.83), (0.12, 0.78), (0.06, 0.6), (-0.06, 0.36), (-0.16, 0.0)], MANE, smooth=False, seed=25)
    sp.blob([(0.04, 0.72), (0.03, 1.0), (0.17, 0.80)], HORSE, smooth=False, seed=26, wob=0.004,
            f=(0.8, 0.74, 0.74), dark=ell(0, 0.8, 1, 1))
    sp.blob([(0.14, 0.74), (0.19, 1.02), (0.30, 0.78)], HORSE, smooth=False, seed=27, wob=0.004)
    nk = mk([(-0.26, 0.0), (-0.13, 0.38), (0.08, 0.72), (0.30, 0.76), (0.56, 0.54), (0.76, 0.36), (0.83, 0.19),
             (0.70, 0.05), (0.46, 0.15), (0.30, 0.10), (0.24, -0.22), (-0.08, -0.28)], seed=28)
    sp.fill(nk, HORSE)
    sp.clip(nk, ell(0.76, 0.17, 0.2, 0.21), MUZ)
    sp.shade(nk, light=tr(nk, dx=0.05, dy=0.13))
    sp.line(nk, LW, INK, True)
    sp.fill(ell(0.775, 0.245, 0.02, 0.028, rot=20), INK)
    sp.stroke([(0.63, 0.125), (0.70, 0.11), (0.775, 0.135)], 0.02)
    sp.fill(ell(0.39, 0.50, 0.036, 0.052), INK)
    sp.fill([(0.31, 0.515), (0.47, 0.50), (0.47, 0.60), (0.31, 0.60)], HORSE)
    sp.stroke([(0.325, 0.522), (0.455, 0.508)], 0.03, smooth=False)
    sp.stroke([(0.50, 0.585), (0.535, 0.40), (0.50, 0.185)], 0.03, col=RED)
    sp.blob([(0.18, 0.80), (0.33, 0.80), (0.45, 0.66), (0.33, 0.69), (0.24, 0.66)], MANE, seed=29, wob=0.004)
    sp.save()
    for nm, f in (('h_legn', None), ('h_legf', (0.74, 0.68, 0.70))):
        sp = Sp(nm, -0.22, 0.24, -0.76, 0.16)
        sp.blob([(-0.115, 0.09), (0.115, 0.09), (0.085, -0.5), (-0.085, -0.5)], HORSE, smooth=False, seed=30)
        sp.blob([(-0.10, -0.49), (0.10, -0.49), (0.135, -0.68), (-0.115, -0.68)], MANE, smooth=False, seed=31, wob=0.004)
        if f:
            sp.shade(ell(0, -0.3, 1, 1), f=f)
        sp.save()
    sp = Sp('h_tail', -0.66, 0.16, -0.92, 0.22)
    sp.blob([(0.04, 0.06), (-0.2, 0.11), (-0.43, -0.1), (-0.52, -0.45), (-0.44, -0.80), (-0.31, -0.5), (-0.2, -0.25),
             (0.0, -0.08)], MANE, seed=32)
    sp.stroke([(-0.18, 0.02), (-0.36, -0.2), (-0.42, -0.5)], 0.014, col=(120, 84, 62))
    sp.save()

# ------------------------------------------------------------------ props / fx
def props():
    for nm, head in (('arrow_fly', True), ('arrow_stuck', False)):
        sp = Sp(nm, -0.2, 0.2, -0.3, 1.36)
        sp.blob([(-0.017, 0.0), (0.017, 0.0), (0.017, 1.22), (-0.017, 1.22)], WOOD, w=0.02, smooth=False, wob=0.002)
        for sgn in (-1, 1):
            sp.blob([(sgn * 0.017, 0.90), (sgn * 0.11, 0.98), (sgn * 0.11, 1.24), (sgn * 0.017, 1.16)], RED, w=0.02,
                    smooth=False, wob=0.003)
            sp.stroke([(sgn * 0.03, 1.0), (sgn * 0.10, 1.07)], 0.012, smooth=False)
            sp.stroke([(sgn * 0.03, 1.08), (sgn * 0.10, 1.15)], 0.012, smooth=False)
        if head:
            sp.blob([(0, -0.24), (0.075, -0.03), (0, 0.02), (-0.075, -0.03)], STEEL, w=0.022, smooth=False, wob=0.002)
        sp.save()
    sp = Sp('mound', -0.4, 0.4, -0.16, 0.2)
    sp.blob([(-0.26, -0.06), (-0.16, 0.05), (-0.03, 0.09), (0.12, 0.06), (0.25, -0.05), (0.0, -0.09)], (188, 152, 104),
            w=0.022, ink=(96, 66, 46), seed=33, light=ell(0.05, 0.1, 0.3, 0.12))
    sp.stroke([(-0.36, -0.10), (-0.26, -0.065)], 0.016, col=(96, 66, 46), smooth=False)
    sp.stroke([(0.27, -0.06), (0.36, -0.11)], 0.016, col=(96, 66, 46), smooth=False)
    sp.save()
    for i in range(2):
        sp = Sp('puff%d' % i, -0.6, 0.6, -0.42, 0.5)
        rng = np.random.default_rng(50 + i)
        cs = [(-0.26, -0.06, 0.20), (0.0, 0.06, 0.28), (0.27, -0.04, 0.21), (-0.12, 0.17, 0.17), (0.15, 0.19, 0.16), (0.0, -0.12, 0.2)]
        cs = [(x + (rng.random() - .5) * .05, y + (rng.random() - .5) * .05, r * (0.9 + 0.2 * rng.random())) for x, y, r in cs]
        for x, y, r in cs:
            sp.fill(mk(ell(x, y, r + 0.024, r + 0.024), wob=0.004, seed=int(rng.integers(1e6))), (122, 88, 62))
        polys = [mk(ell(x, y, r, r), wob=0.004, seed=int(rng.integers(1e6))) for x, y, r in cs]
        for p in polys:
            sp.fill(p, (240, 224, 192))
        for p, (x, y, r) in zip(polys, cs):
            sp.shade(p, light=ell(0.03, 0.12, 0.62, 0.36), f=(0.87, 0.80, 0.74))
        sp.stroke([(-0.10, 0.02), (0.0, 0.07), (0.10, 0.02)], 0.02, col=(122, 88, 62))
        sp.save()
    sp = Sp('impact', -0.7, 0.7, -0.1, 0.7)
    for a, r0, r1 in ((25, 0.32, 0.52), (55, 0.36, 0.60), (88, 0.40, 0.64), (122, 0.36, 0.58), (155, 0.32, 0.5)):
        c, s_ = math.cos(math.radians(a)), math.sin(math.radians(a))
        sp.stroke([(r0 * c, r0 * s_), (r1 * c, r1 * s_)], 0.034, smooth=False)
    sp.save()
    sp = Sp('pebble', -0.08, 0.08, -0.08, 0.08)
    sp.blob(ell(0, 0, 0.03, 0.026), (170, 140, 104), w=0.02, ink=(96, 66, 46), wob=0.003)
    sp.save()
    # soft ground shadow
    S = 200
    w, h = int(2.6 * S), int(0.5 * S)
    yy, xx = np.mgrid[0:h, 0:w]
    d = ((xx - w / 2) / (w * 0.46)) ** 2 + ((yy - h / 2) / (h * 0.40)) ** 2
    a = np.clip(1.15 - d, 0, 1) ** 1.2 * 0.42
    arr = np.zeros((h, w, 4), np.uint8)
    arr[..., 0], arr[..., 1], arr[..., 2] = 70, 44, 30
    arr[..., 3] = (a * 255).astype(np.uint8)
    Image.fromarray(arr, 'RGBA').save(os.path.join(OUT, 'shadow.png'))
    META['sprites']['shadow'] = dict(x0=-1.3, x1=1.3, y0=-0.25, y1=0.25)
    # dust mote (soft warm dot)
    w = 64
    yy, xx = np.mgrid[0:w, 0:w]
    d = np.hypot(xx - w / 2 + .5, yy - w / 2 + .5) / (w / 2)
    a = np.clip(1 - d, 0, 1) ** 2
    arr = np.zeros((w, w, 4), np.uint8)
    arr[..., :3] = (255, 244, 214); arr[..., 3] = (a * 255).astype(np.uint8)
    Image.fromarray(arr, 'RGBA').save(os.path.join(OUT, 'mote.png'))
    META['sprites']['mote'] = dict(x0=-0.06, x1=0.06, y0=-0.06, y1=0.06)

# ------------------------------------------------------------------ hand lettering
GLY = {
 '2': (0.70, [([(0.06, 0.76), (0.2, 0.96), (0.47, 0.98), (0.6, 0.76), (0.40, 0.42), (0.06, 0.03)], 1), ([(0.06, 0.03), (0.66, 0.03)], 0)]),
 '6': (0.70, [([(0.58, 0.95), (0.30, 0.76), (0.10, 0.40), (0.16, 0.10), (0.38, 0.02), (0.58, 0.15), (0.58, 0.38), (0.40, 0.52), (0.16, 0.40)], 1)]),
 '4': (0.74, [([(0.50, 0.0), (0.50, 1.0), (0.04, 0.32), (0.70, 0.32)], 0)]),
 'B': (0.70, [([(0.09, 0), (0.09, 1)], 0), ([(0.09, 1), (0.42, 0.97), (0.54, 0.76), (0.40, 0.55), (0.09, 0.52)], 1),
              ([(0.09, 0.52), (0.48, 0.49), (0.62, 0.27), (0.48, 0.04), (0.09, 0)], 1)]),
 'C': (0.70, [([(0.62, 0.80), (0.42, 0.98), (0.17, 0.82), (0.07, 0.5), (0.17, 0.18), (0.42, 0.02), (0.63, 0.2)], 1)]),
 'T': (0.66, [([(0.0, 1), (0.66, 1)], 0), ([(0.33, 1), (0.33, 0)], 0)]),
 'H': (0.70, [([(0.09, 0), (0.09, 1)], 0), ([(0.60, 0), (0.60, 1)], 0), ([(0.09, 0.5), (0.60, 0.5)], 0)]),
 'E': (0.62, [([(0.58, 1), (0.09, 1), (0.09, 0), (0.58, 0)], 0), ([(0.09, 0.52), (0.48, 0.52)], 0)]),
 'M': (0.86, [([(0.07, 0), (0.11, 1), (0.43, 0.32), (0.75, 1), (0.79, 0)], 0)]),
 'A': (0.72, [([(0.04, 0), (0.36, 1), (0.68, 0)], 0), ([(0.17, 0.34), (0.55, 0.34)], 0)]),
 'R': (0.70, [([(0.09, 0), (0.09, 1)], 0), ([(0.09, 1), (0.46, 0.97), (0.58, 0.74), (0.44, 0.5), (0.09, 0.48)], 1),
              ([(0.30, 0.48), (0.62, 0)], 0)]),
 'U': (0.74, [([(0.09, 1), (0.09, 0.34), (0.2, 0.07), (0.37, 0.01), (0.54, 0.07), (0.65, 0.34), (0.65, 1)], 1)]),
 'O': (0.76, [([(0.38 + 0.30 * math.cos(a / 10 * 6.2832), 0.5 + 0.49 * math.sin(a / 10 * 6.2832)) for a in range(11)], 1)]),
 '-': (0.50, [([(0.08, 0.45), (0.42, 0.45)], 0)]),
 '!': (0.30, [([(0.15, 1), (0.15, 0.36)], 0), ([(0.15, 0.04), (0.151, 0.03)], 0)]),
 ' ': (0.34, []),
}

def lettering(sp, text, cx, base, H, fill, wf, ink=None, wi=0, seed=1, gap=0.16):
    rng = np.random.default_rng(seed)
    widths = [GLY[c][0] * H + gap * H for c in text]
    x = cx - (sum(widths) - gap * H) / 2
    strokes = []
    for c, wd in zip(text, widths):
        rot = (rng.random() - 0.5) * 7; dy = (rng.random() - 0.5) * 0.07 * H
        for pts, sm in GLY[c][1]:
            P = tr(pts, s=H, rot=rot, dx=x, dy=base + dy, ox=0, oy=0)
            P = [(px, py) for px, py in P]
            strokes.append(mk(P, False, bool(sm), 0.006, int(rng.integers(1e6)), 0.01))
        x += wd
    if ink is not None:
        for p in strokes:
            sp.line(p, wi, ink)
    for p in strokes:
        sp.line(p, wf, fill)

def texts():
    # date label on a paper ribbon
    sp = Sp('label', -1.55, 1.55, -0.56, 0.56, S=300)
    for sgn in (-1, 1):                       # folded tails
        sp.blob([(sgn * 0.98, -0.30), (sgn * 1.46, -0.42), (sgn * 1.30, -0.16), (sgn * 1.44, 0.10), (sgn * 0.98, 0.16)],
                (214, 186, 140), smooth=False, seed=60, wob=0.006)
    rb = sp.blob([(-1.14, 0.30), (0, 0.34), (1.14, 0.30), (1.16, -0.26), (0, -0.22), (-1.16, -0.26)], (247, 234, 204),
                 smooth=False, seed=61, wob=0.010, light=mk([(-1.3, 0.5), (1.3, 0.5), (1.3, -0.14), (0, -0.10), (-1.3, -0.14)], wob=0),
                 f=(0.9, 0.84, 0.76))
    for sgn in (-1, 1):
        sp.blob([(sgn * 0.98, 0.16), (sgn * 1.15, 0.30), (sgn * 1.155, 0.02)], (150, 116, 84), smooth=False, wob=0.003, w=0.022)
    lettering(sp, '264 BC', 0, -0.13, 0.36, (150, 40, 34), 0.074, seed=7)
    sp.save()
    for nm, t, seed in (('cap1', 'THE MARCH', 3), ('cap2', 'UH-OH!', 5)):
        sp = Sp(nm, -2.6, 2.6, -0.5, 0.5, S=300)
        lettering(sp, t, 0.035, -0.255, 0.44, (60, 38, 30), 0.15, seed=seed)       # drop shadow pass
        lettering(sp, t, 0, -0.22, 0.44, (255, 247, 226), 0.082, ink=INK, wi=0.165, seed=seed)
        sp.save()

# ================================================================== painted backgrounds
def noise(w, h, sx, sy, seed, octaves=3, pers=0.5):
    rng = np.random.default_rng(seed)
    out = np.zeros((h, w), np.float32); amp = 1.0; tot = 0.0
    for o in range(octaves):
        gw = max(2, int(w / sx * 2 ** o) + 2); gh = max(2, int(h / sy * 2 ** o) + 2)
        g = rng.random((gh, gw)).astype(np.float32)
        out += np.asarray(Image.fromarray(g, mode='F').resize((w, h), Image.BICUBIC)) * amp
        tot += amp; amp *= pers
    out /= tot
    return np.clip((out - out.mean()) / (out.std() + 1e-6) * 0.22 + 0.5, 0, 1)

def blurf(a, r):
    im = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8), 'L').filter(ImageFilter.GaussianBlur(r))
    return np.asarray(im).astype(np.float32) / 255

def sstep(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)

def C(c):
    return np.array(c, np.float32)

class Layer:
    def __init__(s, name, x0, x1, z0, z1, ppu, depth):
        s.name, s.x0, s.x1, s.z0, s.z1, s.ppu, s.depth = name, x0, x1, z0, z1, ppu, depth
        s.w, s.h = int((x1 - x0) * ppu), int((z1 - z0) * ppu)
        xs = x0 + (np.arange(s.w) + .5) / ppu; zs = z1 - (np.arange(s.h) + .5) / ppu
        s.X, s.Z = np.meshgrid(xs.astype(np.float32), zs.astype(np.float32))
        s.rgb = np.zeros((s.h, s.w, 3), np.float32); s.a = np.zeros((s.h, s.w), np.float32)

    def n(s, sx, sy, seed, octaves=3):          # noise with scale in units
        return noise(s.w, s.h, sx * s.ppu, sy * s.ppu, seed, octaves)

    def tint(s, col, m):                         # paint inside existing alpha
        s.rgb = s.rgb * (1 - m[..., None]) + C(col) * m[..., None]

    def over(s, col, m):                         # paint and extend the silhouette
        col = C(col) if not isinstance(col, np.ndarray) else col
        a2 = m + s.a * (1 - m)
        s.rgb = (col * m[..., None] + s.rgb * (s.a * (1 - m))[..., None]) / np.maximum(a2, 1e-5)[..., None]
        s.a = a2

    def comp(s, sp):                             # composite an Sp overlay (same bounds, S=ppu)
        im = np.asarray(sp.image().resize((s.w, s.h), Image.LANCZOS)).astype(np.float32)
        s.over(im[..., :3], im[..., 3] / 255)

    def overlay(s):
        return Sp('_', s.x0, s.x1, s.z0, s.z1, S=s.ppu, ss=2)

    def finish(s, brush=0.07, grain=0.035, seed=0):
        st = noise(s.w, s.h, 90, 9, 900 + seed, 3)           # long horizontal bristle streaks
        bl = noise(s.w, s.h, 60, 40, 901 + seed, 3)          # blotchy gouache pooling
        rng = np.random.default_rng(902 + seed)
        gr = rng.random((s.h, s.w)).astype(np.float32)
        gr = blurf(gr, 0.7)
        gr = (gr - gr.mean()) / gr.std()
        f = 1 + brush * ((st - 0.5) * 2.2 + (bl - 0.5) * 1.6) + grain * gr * 0.5
        rgb = np.clip(s.rgb * f[..., None], 0, 255)
        arr = np.dstack([rgb, np.clip(s.a, 0, 1) * 255]).astype(np.uint8)
        Image.fromarray(arr, 'RGBA').save(os.path.join(OUT, s.name + '.png'))
        META['layers'][s.name] = dict(x0=s.x0, x1=s.x1, z0=s.z0, z1=s.z1, depth=s.depth)

def ridge(L, prof, rough=0.05, soft=0.012, seed=1, nscale=0.25):
    """alpha mask below a ridge profile (array over x) with a dabbed, brush-like edge"""
    n1 = L.n(nscale, nscale * 0.6, seed, 3) - 0.5
    n2 = L.n(0.05, 0.04, seed + 1, 1) - 0.5
    return sstep((prof[None, :] + rough * 2 * n1 + rough * 0.5 * n2 - L.Z) / soft * 0.5 + 0.5)

def tones(L, field, stops, soft=0.03):
    """posterise a field into flat gouache tones with soft-ish noisy edges"""
    rgb = np.broadcast_to(C(stops[0][1]), L.rgb.shape).copy()
    for th, col in stops[1:]:
        m = sstep((field - th) / soft * 0.5 + 0.5)[..., None]
        rgb = rgb * (1 - m) + C(col) * m
    return rgb

def mixc(a, b, t):
    return tuple(a[i] * (1 - t) + b[i] * t for i in range(3))

HAZE = (240, 224, 190)
X0, X1 = -4.6, 5.8

# ---- vegetation helpers (painted, no ink) drawn on an Sp overlay
def cypress(sp, x, z, h, w, hz=0.0, seed=0):
    d, l = mixc((66, 92, 70), HAZE, hz), mixc((108, 128, 82), HAZE, hz)
    p = mk([(x, z + h), (x + w * .5, z + h * .55), (x + w * .42, z + h * .1), (x, z), (x - w * .42, z + h * .1),
            (x - w * .5, z + h * .55)], wob=w * 0.06, seed=seed, step=0.008)
    sp.fill(p, d)
    sp.clip(p, mk([(x + w * .08, z + h), (x + w, z + h), (x + w, z), (x + w * .16, z), (x + w * .02, z + h * .5)],
                  wob=w * 0.08, seed=seed + 1, step=0.008), l)

def olive(sp, x, z, r, hz=0.0, seed=0):
    rng = np.random.default_rng(seed)
    d, m, l = (mixc(c, HAZE, hz) for c in ((84, 104, 80), (116, 134, 94), (156, 164, 112)))
    tk = mixc((98, 72, 56), HAZE, hz)
    sp.line([(x, z), (x + r * 0.08, z + r * 0.9)], r * 0.16, tk)
    sp.line([(x + r * 0.05, z + r * 0.5), (x - r * 0.35, z + r * 0.95)], r * 0.09, tk)
    blobs = [(x + (rng.random() - .5) * r * 1.5, z + r * (1.1 + rng.random() * 0.7), r * (0.45 + 0.3 * rng.random()))
             for _ in range(6)]
    for bx, bz, br in blobs:
        sp.fill(mk(ell(bx - br * .12, bz - br * .14, br, br * .85), wob=br * .12, seed=int(rng.integers(1e6)), step=0.008), d)
    for bx, bz, br in blobs:
        sp.fill(mk(ell(bx, bz, br * .9, br * .76), wob=br * .12, seed=int(rng.integers(1e6)), step=0.008), m)
    for bx, bz, br in blobs[:4]:
        sp.fill(mk(ell(bx + br * .3, bz + br * .3, br * .42, br * .3), wob=br * .08, seed=int(rng.integers(1e6)), step=0.008), l)

def tuft(sp, x, z, h, cols, seed=0, n=5, spread=0.5):
    rng = np.random.default_rng(seed)
    for i in range(n):
        a = (i / (n - 1) - .5) * spread * 2 + (rng.random() - .5) * .2
        hh = h * (0.6 + 0.5 * rng.random()); bw = h * 0.11
        tip = (x + math.sin(a) * hh, z + math.cos(a) * hh)
        mid = (x + math.sin(a * .5) * hh * .55, z + math.cos(a * .5) * hh * .55)
        sp.fill(cr([(x - bw, z), (mid[0] - bw * .7, mid[1]), tip, (mid[0] + bw * .7, mid[1]), (x + bw, z)], True, 6),
                cols[int(rng.integers(len(cols)))])

def rock(sp, x, z, w, h, base, seed=0):
    rng = np.random.default_rng(seed)
    pts = [(x - w * .5, z), (x - w * .46, z + h * .45), (x - w * .22, z + h * (.85 + .15 * rng.random())),
           (x + w * .12, z + h), (x + w * .40, z + h * .62), (x + w * .5, z)]
    p = mk(pts, smooth=False, wob=w * 0.02, seed=seed, step=0.01)
    sp.fill(p, mixc(base, (40, 30, 30), 0.25))
    lit = [(x - w * .30, z + h * .52), (x - w * .2, z + h * .84), (x + w * .12, z + h * .98), (x + w * .38, z + h * .62),
           (x + w * .10, z + h * .50)]
    sp.clip(p, mk(lit, smooth=False, wob=w * 0.02, seed=seed + 1, step=0.01), mixc(base, (255, 236, 200), 0.38))
    sp.clip(p, mk([(x + w * .10, z + h * .50), (x + w * .38, z + h * .62), (x + w * .5, z), (x + w * .16, z)],
                  smooth=False, wob=w * 0.02, seed=seed + 2, step=0.01), base)

def dabs(ov, n, cols, zf, seed, wmin=0.15, wmax=0.6, lw=0.03):
    rng = np.random.default_rng(seed)
    for i in range(n):
        x = X0 + rng.random() * (X1 - X0); z = zf(x, rng.random()); w = wmin + (wmax - wmin) * rng.random()
        ov.line(mk([(x, z), (x + w * .5, z + (rng.random() - .5) * .03), (x + w, z + (rng.random() - .5) * .03)], False, True,
                   0.008, int(rng.integers(1e6))), lw * (0.6 + 0.8 * rng.random()), cols[int(rng.integers(len(cols)))])

def clumps(ov, n, cols, zf, seed, h0=0.12, h1=0.26):
    rng = np.random.default_rng(seed)
    for i in range(n):
        x = X0 + rng.random() * (X1 - X0); u = rng.random(); z = zf(x, u)
        big = h0 + (h1 - h0) * rng.random() ** 1.5
        for j in range(int(2 + rng.integers(5))):
            tuft(ov, x + (rng.random() - .5) * big * 2.4, z + (rng.random() - .5) * 0.05, big * (0.5 + 0.6 * rng.random()),
                 cols, int(rng.integers(1e6)), 5)

# ---- layers
def sky():
    L = Layer('sky', X0, X1, 1.8, 10.2, 110, 110)
    L.a[:] = 1
    t = (10.0 - L.Z) / (10.0 - 3.6)
    st = L.n(3.0, 0.22, 1, 3) - 0.5; bl = L.n(1.6, 1.0, 2, 3) - 0.5
    f = t + 0.10 * st + 0.06 * bl
    stops = [(0.0, (104, 152, 168)), (0.35, (150, 186, 186)), (0.62, (206, 214, 190)), (0.84, (243, 222, 180)),
             (1.05, (247, 206, 160))]
    rgb = np.zeros_like(L.rgb)
    for (t0, c0), (t1, c1) in zip(stops[:-1], stops[1:]):
        m = np.clip((f - t0) / (t1 - t0), 0, 1)[..., None]
        m = m * m * (3 - 2 * m)
        rgb = np.where(f[..., None] >= t0, C(c0) * (1 - m) + C(c1) * m, rgb)
    rgb = np.where(f[..., None] < 0, C(stops[0][1]), rgb)
    L.rgb = rgb
    # sun with posterised glow rings
    sx, sz = 2.35, 7.75
    d = np.hypot(L.X - sx, L.Z - sz) + 0.10 * (L.n(0.5, 0.5, 3, 2) - 0.5)
    for r, col, a in ((1.9, (250, 226, 180), 0.22), (1.25, (252, 232, 186), 0.30), (0.78, (254, 238, 196), 0.5)):
        L.tint(col, sstep((r - d) / 0.25 + 0.5) * a)
    L.tint((255, 248, 222), sstep((0.40 - np.hypot(L.X - sx, L.Z - sz)) / 0.02 + 0.5))
    L.finish(brush=0.045, grain=0.03, seed=1)

def cloud(name, w, h, seed, depth, ppu=130):
    L = Layer(name, -w / 2 - .3, w / 2 + .3, -0.3, h + .3, ppu, depth)
    rng = np.random.default_rng(seed)
    m = Image.new('L', (L.w, L.h), 0); d = ImageDraw.Draw(m)
    nb = max(4, int(w / 0.42))
    for i in range(nb):
        u = (i + .5) / nb
        bx = (u - .5) * w * 0.94; env = math.sin(u * math.pi) ** 0.7
        br = (0.22 + 0.24 * rng.random()) * h * (0.55 + env)
        bz = 0.10 * h + br * 0.8
        px, pz = (bx - L.x0) * ppu, (L.z1 - bz) * ppu
        d.ellipse((px - br * ppu * 1.15, pz - br * ppu, px + br * ppu * 1.15, pz + br * ppu), fill=255)
    d.rectangle(((0.3 + 0.03 * w) * ppu, (L.z1 - 0.26 * h) * ppu, (w + .3 - 0.03 * w) * ppu, (L.z1 - 0.06 * h) * ppu), fill=255)
    mm = np.asarray(m.filter(ImageFilter.GaussianBlur(ppu * 0.035))).astype(np.float32) / 255
    nz = L.n(0.22, 0.16, seed, 3) - 0.5
    L.a = sstep((mm + nz * 0.55 - 0.5) / 0.06 + 0.5)
    # flat underside
    L.a *= sstep((L.Z - 0.05 * h + 0.05 * (L.n(0.5, 0.1, seed + 3, 2) - .5)) / 0.02 + 0.5)
    f = (L.Z / h) + 0.40 * (L.n(0.5, 0.25, seed + 1, 3) - 0.5) + 0.10 * (L.X / w)
    L.rgb = tones(L, f, [(0, (214, 190, 178)), (0.30, (238, 220, 198)), (0.56, (253, 245, 228))], soft=0.05)
    L.finish(brush=0.035, grain=0.025, seed=seed)

def mountains():
    L = Layer('mountains', X0, X1, 2.4, 7.4, 130, 46)
    xs = L.X[0]
    def rng_prof(peaks, slope):
        P = np.stack([h - np.abs(xs - x) * sl for x, h, sl in peaks])
        return P.max(0), np.array([p[0] for p in peaks])[P.argmax(0)]
    for peaks, lit, shd, hz, sd in (
        ([(-4.2, 6.2, .55), (-2.9, 6.95, .62), (-1.7, 6.3, .5), (-0.5, 6.6, .7), (0.9, 6.1, .5), (2.4, 6.45, .6),
          (3.8, 6.9, .6), (5.2, 6.3, .5)], (196, 190, 190), (150, 160, 178), 0.72, 5),
        ([(-3.8, 5.55, .45), (-2.0, 5.95, .5), (-0.2, 5.5, .42), (1.5, 5.75, .5), (3.1, 5.45, .45), (4.6, 5.9, .5)],
         (176, 168, 160), (126, 138, 156), 0.55, 9)):
        prof, px = rng_prof(peaks, 0)
        prof = prof + 0.10 * (noise(L.w, 1, 60, 1, sd, 3)[0] - .5) * 2
        m = ridge(L, prof, rough=0.035, soft=0.012, seed=sd)
        dpt = prof[None, :] - L.Z
        xq = np.clip(((L.X + dpt * 0.55 - L.x0) * L.ppu).astype(int), 0, L.w - 1)     # slanted facet lookup
        shadow = (L.X + dpt * 0.55 + 0.25 * (L.n(0.4, 0.4, sd + 2, 2) - .5)) < px[xq]
        sh = blurf(shadow.astype(np.float32), 1.2)
        col = C(lit) * (1 - sh[..., None]) + C(shd) * sh[..., None]
        h = sstep(dpt / 2.4)[..., None] * hz                                           # haze toward the base
        col = col * (1 - h) + C(HAZE) * h
        L.over(col, m)
    L.finish(brush=0.05, grain=0.03, seed=2)

def farhills():
    L = Layer('farhills', X0, X1, 2.2, 5.9, 150, 26)
    xs = L.X[0]
    prof = 4.75 + 0.30 * np.sin(xs * 0.9 + 0.6) + 0.16 * np.sin(xs * 2.1 + 2.0) + 0.07 * np.sin(xs * 4.7)
    L.a = ridge(L, prof, rough=0.03, seed=11)
    dpt = prof[None, :] - L.Z
    f = dpt * 0.9 + 0.9 * (L.n(1.6, 0.35, 12, 3) - 0.5) + 0.25 * np.cos(L.X * 0.9 + 0.6)
    L.rgb = tones(L, f, [(0, (188, 190, 140)), (0.16, (160, 174, 132)), (0.55, (140, 158, 128)), (1.0, (170, 176, 134))], soft=0.06)
    hz = sstep(dpt / 2.0)[..., None] * 0.35
    L.rgb = L.rgb * (1 - hz) + C(HAZE) * hz
    ov = L.overlay(); rng = np.random.default_rng(13)
    for i in range(34):
        x = X0 + rng.random() * (X1 - X0); j = int((x - L.x0) * L.ppu)
        z = prof[min(j, L.w - 1)] - 0.05 - rng.random() * 0.7
        if rng.random() < 0.5:
            cypress(ov, x, z, 0.16 + 0.1 * rng.random(), 0.05, 0.35, int(rng.integers(1e6)))
        else:
            olive(ov, x, z, 0.06 + 0.04 * rng.random(), 0.35, int(rng.integers(1e6)))
    L.comp(ov)
    L.finish(seed=3)

TOWNX, TOWNZ = 1.75, 4.42

def town(sp):
    stone, shd, dark = (236, 216, 176), (200, 176, 148), (132, 100, 88)
    roof, roofs = (200, 110, 76), (164, 86, 66)
    ln = (140, 108, 90)
    rng = np.random.default_rng(77)
    def box(x, z, w, h, col=stone, sh=shd, lw=0.012, win=0, seed=0):
        p = mk([(x - w / 2, z), (x - w / 2, z + h), (x + w / 2, z + h), (x + w / 2, z)], smooth=False, wob=0.006, seed=seed, step=0.01)
        sp.fill(p, col)
        sp.clip(p, [(x - w, z - 1), (x - w / 2 + w * 0.32, z - 1), (x - w / 2 + w * 0.32, z + h + 1), (x - w, z + h + 1)], sh)
        for i in range(win):
            wx = x - w / 2 + w * (0.48 + 0.3 * i); wz = z + h * 0.55
            sp.fill([(wx - .014, wz - .03), (wx + .014, wz - .03), (wx + .014, wz + .03), (wx - .014, wz + .03)], dark)
        sp.line(p, lw, ln, True)
    def house(x, z, w, h, seed):
        box(x, z, w, h, win=1 + (w > 0.34), seed=seed)
        p = mk([(x - w * .58, z + h), (x - w * .25, z + h + w * .34), (x + w * .42, z + h + w * .34), (x + w * .58, z + h)],
               smooth=False, wob=0.006, seed=seed + 1, step=0.01)
        sp.fill(p, roof)
        sp.clip(p, [(x - w, z), (x - w * .25, z + h + w), (x - w * .1, z + h - .1)], roofs)
        sp.line(p, 0.012, ln, True)
    def crenel(x0, x1, z, n, hh=0.045):
        ww = (x1 - x0) / (2 * n - 1)
        for i in range(n):
            a = x0 + 2 * i * ww
            p = [(a, z - .005), (a, z + hh), (a + ww, z + hh), (a + ww, z - .005)]
            sp.fill(p, stone); sp.line(p + p[:1], 0.010, ln)
    def tower(x, z, w, h, seed):
        box(x, z, w, h, seed=seed)
        box(x, z + h, w * 1.25, 0.06, seed=seed + 1)
        crenel(x - w * .62, x + w * .62, z + h + 0.06, 3)
        sp.fill([(x - .015, z + h * .55), (x + .015, z + h * .55), (x + .015, z + h * .72), (x - .015, z + h * .72)], dark)
    cx, bz = TOWNX, TOWNZ
    # temple on the crown
    tx, tz = cx + 0.1, bz + 0.74
    box(tx, tz, 0.86, 0.06, seed=1)
    for i in range(6):
        box(tx - 0.36 + i * 0.144, tz + 0.06, 0.05, 0.28, lw=0.009, seed=2 + i)
    box(tx, tz + 0.34, 0.90, 0.055, seed=9)
    p = mk([(tx - 0.47, tz + 0.395), (tx, tz + 0.60), (tx + 0.47, tz + 0.395)], smooth=False, wob=0.005, seed=10, step=0.01)
    sp.fill(p, roof); sp.clip(p, [(tx - 1, tz), (tx, tz + 0.62), (tx - 0.1, tz)], roofs); sp.line(p, 0.012, ln, True)
    # houses climbing the hill (back rows first)
    rows = [(bz + 0.52, [(-0.95, .34, .2), (-0.52, .3, .24), (0.72, .36, .22), (1.08, .28, .18)]),
            (bz + 0.34, [(-1.15, .32, .2), (-0.74, .4, .22), (-0.28, .34, .26), (0.2, .44, .24), (0.66, .3, .22), (1.0, .38, .2)]),
            (bz + 0.16, [(-1.0, .4, .22), (-0.52, .34, .2), (-0.08, .42, .24), (0.44, .36, .22), (0.88, .42, .22)])]
    k = 0
    for rz, hs in rows:
        for dx, w, h in hs:
            house(cx + dx, rz, w, h, 100 + k); k += 1
        for dx in (-1.32, -0.34, 0.5, 1.26):
            if rng.random() < 0.75:
                cypress(sp, cx + dx + (rng.random() - .5) * 0.1, rz + 0.02, 0.34 + 0.12 * rng.random(), 0.085, 0.08, 200 + k)
    # curtain wall, towers, gate
    box(cx, bz - 0.02, 2.9, 0.30, seed=20)
    crenel(cx - 1.45, cx + 1.45, bz + 0.28, 24)
    for dx, w, h in ((-1.45, .24, .52), (-0.7, .2, .46), (1.45, .24, .52), (0.78, .2, .46)):
        tower(cx + dx, bz - 0.02, w, h, 30 + int(dx * 10))
    for dx in (-0.2, 0.2):
        tower(cx + dx, bz - 0.02, .2, .52, 40 + int(dx * 10))
    g = mk([(cx - .085, bz - 0.02)] + ell(cx, bz + 0.12, 0.085, 0.085, a0=180, a1=0, n=14) + [(cx + .085, bz - 0.02)],
           smooth=False, wob=0.003, step=0.01)
    sp.fill(g, dark)
    # little red banners
    for dx in (-0.2, 0.2):
        sp.line([(cx + dx, bz + 0.60), (cx + dx, bz + 0.78)], 0.010, ln)
        sp.fill([(cx + dx, bz + 0.78), (cx + dx + 0.10, bz + 0.745), (cx + dx, bz + 0.71)], (196, 66, 50))

def townhill():
    L = Layer('townhill', X0, X1, 0.6, 6.5, 190, 12)
    xs = L.X[0]
    prof = 3.55 + 0.95 * np.exp(-((xs - TOWNX) / 1.75) ** 2) + 0.22 * np.sin(xs * 1.3 + 1.0) + 0.10 * np.sin(xs * 2.9) \
        + 0.35 * np.exp(-((xs + 3.4) / 1.2) ** 2)
    L.a = ridge(L, prof, rough=0.03, seed=21)
    dpt = prof[None, :] - L.Z
    slope = np.gradient(prof, xs)
    f = 0.55 * np.clip(dpt, 0, 3) + 1.0 * (L.n(2.2, 0.45, 22, 3) - 0.5) - 0.5 * slope[None, :] * np.exp(-dpt * 1.2)
    L.rgb = tones(L, f, [(0, (206, 196, 126)), (0.14, (176, 178, 112)), (0.55, (148, 160, 100)), (1.05, (172, 170, 106)),
                         (1.55, (150, 158, 98))], soft=0.05)
    # field patches (striped ochre / green parallelograms)
    ov = L.overlay(); rng = np.random.default_rng(23)
    for (fx, fz, fw, fh, col, sk) in ((-2.6, 3.0, 1.3, 0.34, (220, 190, 110), 0.5), (-0.9, 2.55, 1.2, 0.36, (198, 184, 104), -0.4),
                                      (3.6, 3.15, 1.3, 0.3, (224, 196, 116), -0.5), (-3.6, 2.2, 1.2, 0.4, (160, 170, 96), 0.4),
                                      (0.2, 3.35, 0.9, 0.24, (214, 182, 108), 0.3), (4.4, 2.3, 1.2, 0.4, (166, 172, 98), -0.3),
                                      (-1.9, 3.7, 0.8, 0.2, (190, 186, 112), 0.4)):
        p = mk([(fx - fw / 2 + sk * fh, fz + fh / 2), (fx + fw / 2 + sk * fh, fz + fh / 2), (fx + fw / 2 - sk * fh, fz - fh / 2),
                (fx - fw / 2 - sk * fh, fz - fh / 2)], smooth=False, wob=0.03, seed=int(rng.integers(1e6)), step=0.02)
        ov.fill(p, col)
        for i in range(1, 6):
            u = i / 6
            a = (fx - fw / 2 + u * fw + sk * fh, fz + fh / 2); b = (fx - fw / 2 + u * fw - sk * fh, fz - fh / 2)
            ov.line(mk([a, b], False, False, 0.01, int(rng.integers(1e6))), 0.022, mixc(col, (120, 110, 60), 0.3))
    # road winding down from the gate
    cl = cr([(TOWNX, TOWNZ - 0.02), (TOWNX + 0.3, 4.05), (TOWNX - 0.55, 3.62), (TOWNX + 0.5, 3.1), (TOWNX - 0.35, 2.5),
             (TOWNX + 0.9, 1.8), (TOWNX + 0.3, 0.9)], False, 16)
    cl = np.array(cl); n = len(cl)
    wd = np.linspace(0.05, 0.42, n) ** 1.0
    tg = np.gradient(cl, axis=0); nr = np.stack([-tg[:, 1], tg[:, 0]], 1); nr /= np.hypot(*nr.T)[:, None] + 1e-6
    nr[:, 1] *= 0.35                                          # flatten: road seen at a grazing angle
    Lp = cl + nr * wd[:, None] / 2; Rp = cl - nr * wd[:, None] / 2
    rp = mk([tuple(p) for p in Lp] + [tuple(p) for p in Rp[::-1]], smooth=False, wob=0.012, seed=24, step=0.015)
    ov.fill(rp, (236, 212, 164))
    town(ov)
    for i in range(46):
        x = X0 + rng.random() * (X1 - X0); j = min(int((x - L.x0) * L.ppu), L.w - 1)
        z = prof[j] - 0.25 - rng.random() * 2.2
        if abs(x - TOWNX) < 1.7 and z > 4.1:
            continue
        if rng.random() < 0.4:
            cypress(ov, x, z, 0.34 + 0.22 * rng.random(), 0.09, 0.12, int(rng.integers(1e6)))
        else:
            olive(ov, x, z, 0.10 + 0.07 * rng.random(), 0.12, int(rng.integers(1e6)))
    L.comp(ov)
    L.finish(seed=4)

def nearhill():
    L = Layer('nearhill', X0, X1, -0.9, 4.2, 210, 4.0)
    xs = L.X[0]
    prof = 1.62 + 0.22 * np.sin(xs * 0.8 + 2.2) + 0.10 * np.sin(xs * 2.3 + 0.3) + 0.05 * np.sin(xs * 5.1)
    L.a = ridge(L, prof, rough=0.035, seed=31, nscale=0.18)
    dpt = prof[None, :] - L.Z
    f = 0.5 * dpt + 0.9 * (L.n(1.8, 0.3, 32, 3) - 0.5)
    L.rgb = tones(L, f, [(0, (198, 190, 108)), (0.10, (164, 170, 92)), (0.5, (134, 150, 84)), (0.95, (158, 160, 88)),
                         (1.4, (128, 142, 80))], soft=0.05)
    ov = L.overlay(); rng = np.random.default_rng(33)
    G = [(118, 138, 74), (96, 120, 68), (150, 160, 84)]
    for i in range(90):
        x = X0 + rng.random() * (X1 - X0); j = min(int((x - L.x0) * L.ppu), L.w - 1)
        tuft(ov, x, prof[j] - 0.04 - rng.random() * 0.1, 0.10 + 0.08 * rng.random(), G, int(rng.integers(1e6)), 4)
    for x, r in ((-3.9, 0.46), (-1.25, 0.20), (0.35, 0.24), (3.55, 0.50), (5.1, 0.34), (2.6, 0.16)):
        j = min(int((x - L.x0) * L.ppu), L.w - 1)
        olive(ov, x, prof[j] - 0.12, r, 0.0, int(rng.integers(1e6)))
    for x, w in ((-2.5, 0.5), (1.6, 0.36), (4.3, 0.44)):
        j = min(int((x - L.x0) * L.ppu), L.w - 1)
        rock(ov, x, prof[j] - 0.16, w, w * 0.55, (150, 132, 110), int(rng.integers(1e6)))
    for i in range(60):
        x = X0 + rng.random() * (X1 - X0); j = min(int((x - L.x0) * L.ppu), L.w - 1)
        tuft(ov, x, prof[j] - 0.3 - rng.random() * 1.0, 0.09 + 0.07 * rng.random(), G, int(rng.integers(1e6)), 4)
    L.comp(ov)
    L.finish(seed=5)

def ground():
    L = Layer('ground', X0, X1, -1.7, 0.95, 300, 0.0)
    xs = L.X[0]
    top = 0.50 + 0.05 * np.sin(xs * 1.7) + 0.03 * np.sin(xs * 4.1 + 1)
    L.a = ridge(L, top, rough=0.02, seed=41, nscale=0.12)
    f = (top[None, :] - L.Z) + 0.55 * (L.n(2.6, 0.10, 42, 3) - 0.5)
    L.rgb = tones(L, f, [(0, (206, 178, 124)), (0.10, (232, 208, 158)), (0.42, (224, 196, 142)), (0.70, (238, 214, 164)),
                         (1.05, (212, 182, 128)), (1.5, (190, 160, 110))], soft=0.05)
    ov = L.overlay(); rng = np.random.default_rng(43)
    for i in range(70):                                     # pebbles and hoof scuffs
        x = X0 + rng.random() * (X1 - X0); z = -1.2 + rng.random() * 1.55; r = 0.02 + 0.035 * rng.random()
        p = mk(ell(x, z, r * 1.5, r), wob=r * .15, seed=i, step=0.006)
        ov.fill(p, (170, 142, 104)); ov.clip(p, ell(x + r * .4, z + r * .5, r * 1.3, r * .8), (214, 190, 150))
    for i in range(40):
        x = X0 + rng.random() * (X1 - X0); z = -1.1 + rng.random() * 1.4; w = 0.2 + 0.5 * rng.random()
        ov.line(mk([(x, z), (x + w, z + (rng.random() - .5) * .03)], False, False, 0.006, i), 0.016, (188, 158, 110))
    G = [(120, 136, 70), (98, 118, 62), (152, 158, 80)]
    tz = lambda x, u: top[min(int((x - L.x0) * L.ppu), L.w - 1)] - 0.08 + u * 0.05
    clumps(ov, 46, G, tz, 44, 0.08, 0.2)
    dabs(ov, 60, [(240, 220, 172), (204, 176, 124), (228, 202, 150)], lambda x, u: -1.25 + u * 1.55, 45, 0.2, 0.9, 0.022)
    L.comp(ov)
    L.finish(brush=0.06, seed=6)

def verge():
    L = Layer('verge', X0, X1, -3.6, -0.3, 260, -0.6)
    xs = L.X[0]
    top = -0.86 + 0.07 * np.sin(xs * 1.3 + 1) + 0.04 * np.sin(xs * 3.7)
    L.a = ridge(L, top, rough=0.03, seed=51, nscale=0.14)
    f = (top[None, :] - L.Z) * 0.6 + 0.8 * (L.n(1.6, 0.25, 52, 3) - 0.5)
    L.rgb = tones(L, f, [(0, (176, 172, 92)), (0.12, (146, 154, 80)), (0.6, (120, 136, 72)), (1.1, (140, 146, 76)),
                         (1.6, (108, 124, 68))], soft=0.05)
    ov = L.overlay(); rng = np.random.default_rng(53)
    G = [(128, 144, 72), (100, 122, 62), (160, 164, 84), (84, 106, 58)]
    tz = lambda x, u: top[min(int((x - L.x0) * L.ppu), L.w - 1)] - 0.05 - (u ** 1.6) * 2.4
    dabs(ov, 110, [(160, 164, 86), (112, 130, 70), (186, 178, 96), (128, 142, 74)], tz, 54, 0.2, 0.8, 0.035)
    for i in range(9):                                       # dry earth patches
        x = X0 + rng.random() * (X1 - X0); z = -1.3 - rng.random() * 1.8; w = 0.5 + 0.6 * rng.random()
        ov.fill(mk(ell(x, z, w, w * 0.16), wob=0.03, seed=i, step=0.01), (196, 176, 112))
        ov.fill(mk(ell(x + 0.05, z + 0.02, w * 0.6, w * 0.08), wob=0.02, seed=i + 50, step=0.01), (214, 194, 130))
    clumps(ov, 60, G, tz, 55, 0.12, 0.30)
    for i in range(26):                                      # poppies
        x = X0 + rng.random() * (X1 - X0); j = min(int((x - L.x0) * L.ppu), L.w - 1)
        z = top[j] - 0.1 - rng.random() * 1.6
        ov.line([(x, z), (x + 0.01, z + 0.12)], 0.012, (96, 118, 60))
        ov.fill(mk(ell(x + 0.01, z + 0.14, 0.04, 0.034), wob=0.004, seed=i, step=0.006), (206, 62, 46))
        ov.fill(ell(x + 0.01, z + 0.135, 0.012, 0.012), (70, 40, 36))
    for x, z, w in ((-2.9, -1.5, 0.5), (0.9, -1.9, 0.38), (3.9, -1.4, 0.46)):
        rock(ov, x, z, w, w * 0.6, (156, 136, 112), int(rng.integers(1e6)))
    L.comp(ov)
    L.finish(seed=7)

def fg1():
    L = Layer('fg1', X0, X1, -5.6, -1.2, 200, -3.0)
    xs = L.X[0]
    top = -2.35 + 0.16 * np.sin(xs * 1.1 + 0.4) + 0.07 * np.sin(xs * 2.9)
    L.a = ridge(L, top, rough=0.04, seed=61, nscale=0.2)
    f = (top[None, :] - L.Z) * 0.5 + 0.8 * (L.n(1.4, 0.3, 62, 3) - 0.5)
    L.rgb = tones(L, f, [(0, (112, 122, 66)), (0.15, (88, 104, 58)), (0.7, (72, 88, 52)), (1.3, (60, 74, 48))], soft=0.05)
    ov = L.overlay(); rng = np.random.default_rng(63)
    G = [(92, 110, 58), (70, 90, 50), (122, 134, 68), (56, 72, 46)]
    for x, w in ((-3.3, 1.0), (-0.3, 0.6), (2.3, 1.2), (4.9, 0.8)):
        j = min(int((x - L.x0) * L.ppu), L.w - 1)
        rock(ov, x, top[j] - 0.15, w, w * 0.62, (122, 104, 90), int(rng.integers(1e6)))
    for i in range(170):
        x = X0 + rng.random() * (X1 - X0); j = min(int((x - L.x0) * L.ppu), L.w - 1)
        u = rng.random() ** 2
        tuft(ov, x, top[j] - 0.08 - u * 1.5, 0.22 + 0.22 * rng.random(), G, int(rng.integers(1e6)), 6)
    L.comp(ov)
    L.finish(seed=8)

def fg2():
    # two separate dark clumps that pass close to the lens
    for k, (w, h, seed) in enumerate(((2.6, 2.4, 71), (2.4, 2.0, 75))):
        L = Layer('fg2_%d' % k, -w / 2, w / 2, 0, h, 110, -3.5)
        ov = L.overlay(); rng = np.random.default_rng(seed)
        rock(ov, 0.1 if k == 0 else -0.2, 0.0, w * 0.62, h * 0.42, (84, 70, 62), seed)
        G = [(52, 66, 44), (66, 82, 48), (44, 54, 40)]
        for i in range(26):
            x = (rng.random() - .5) * w * 0.8
            tuft(ov, x, -0.02, h * (0.35 + 0.5 * rng.random()), G, int(rng.integers(1e6)), 6, spread=0.45)
        L.comp(ov)
        L.finish(brush=0.04, grain=0.0, seed=seed)

# ------------------------------------------------------------------ rig offsets shared with film.py
META['rig'] = dict(
    soldier=dict(hip=[0, 0.52], legb=[-0.075, 0.0], legf=[0.075, 0.0], body=[0, 0], spear=[0.30, 0.34], spear_rot=-7,
                 head=[0.02, 0.60], shield=[-0.07, 0.22], shield_rot=4),
    general=dict(hc=[0, 0.90], tail=[-0.84, 0.10], legf_far=[0.60, -0.22], legb_far=[-0.50, -0.22],
                 legf_near=[0.47, -0.22], legb_near=[-0.63, -0.22], neck=[0.62, 0.12], seat=[-0.08, 0.30],
                 cape=[-0.20, 0.57], leg=[0.07, 0.02], head=[0.03, 0.61], arm=[0.17, 0.49],
                 plume=[GC[0] + 0.02, GC[1] + 0.50 * GS], sweat=[-0.02, 0.44]),
    soldiers_x=[-2.78, -1.80, -0.82], general_x=1.42, arrow_x=3.0,
)

# ------------------------------------------------------------------ flat 2D preview (no parallax) for art checks
def preview():
    def load(n): return Image.open(os.path.join(OUT, n + '.png'))
    def comp(ppu, cx, cz, W=720, H=1280):
        can = Image.new('RGBA', (W, H), (0, 0, 0, 255))
        def put(n, x, z, rot=0, sc=1.0, layer=None):
            im = load(n)
            if layer:
                m = META['layers'][n]; x0, x1, y0, y1 = m['x0'], m['x1'], m['z0'], m['z1']
            else:
                m = META['sprites'][n]; x0, x1, y0, y1 = m['x0'], m['x1'], m['y0'], m['y1']
            S = im.width / (x1 - x0)
            if rot:
                # rotate around pivot: pad so pivot is centre
                px, py = -x0 * S, y1 * S
                R = int(max(px, im.width - px, py, im.height - py)) + 2
                big = Image.new('RGBA', (2 * R, 2 * R), (0, 0, 0, 0)); big.paste(im, (int(R - px), int(R - py)))
                im = big.rotate(rot, Image.BICUBIC); x0, y1 = -R / S, R / S
            f = ppu / S * sc
            im2 = im.resize((max(1, int(im.width * f)), max(1, int(im.height * f))), Image.LANCZOS)
            X = W / 2 + (x + x0 * sc - cx) * ppu; Y = H / 2 - (z + y1 * sc - cz) * ppu
            can.alpha_composite(im2, (int(X), int(Y))) if 0 <= int(X) and 0 <= int(Y) else can.paste(im2, (int(X), int(Y)), im2)
        for n in ('sky',):
            put(n, 0, 0, layer=1)
        put('cloud0', -1.6, 7.9, layer=1); put('cloud1', 2.6, 6.6, layer=1); put('cloud2', -2.9, 6.5, layer=1)
        for n in ('mountains', 'farhills', 'townhill', 'nearhill', 'ground'):
            put(n, 0, 0, layer=1)
        R = META['rig']; s = R['soldier']
        for i, sx in enumerate(R['soldiers_x']):
            hx, hz = sx + s['hip'][0], s['hip'][1]
            put('shadow', sx, 0.0, sc=0.5)
            put('s_spear', hx + s['spear'][0], hz + s['spear'][1], s['spear_rot'])
            put('s_legb', hx + s['legb'][0], hz, -18); put('s_legf', hx + s['legf'][0], hz, 18)
            put('s_body', hx, hz)
            put('s%d_head_a' % i, hx + s['head'][0], hz + s['head'][1])
            put('s_shield', hx + s['shield'][0], hz + s['shield'][1], s['shield_rot'])
        g = R['general']; gx = R['general_x']; hx, hz = gx + g['hc'][0], g['hc'][1]
        put('shadow', gx, 0.0, sc=0.85)
        put('h_tail', hx + g['tail'][0], hz + g['tail'][1])
        put('h_legf', hx + g['legf_far'][0], hz + g['legf_far'][1], 14); put('h_legf', hx + g['legb_far'][0], hz + g['legb_far'][1], -12)
        put('h_body', hx, hz)
        put('h_legn', hx + g['legf_near'][0], hz + g['legf_near'][1], -14); put('h_legn', hx + g['legb_near'][0], hz + g['legb_near'][1], 12)
        put('h_neck', hx + g['neck'][0], hz + g['neck'][1])
        sx_, sz_ = hx + g['seat'][0], hz + g['seat'][1]
        put('g_cape', sx_ + g['cape'][0], sz_ + g['cape'][1])
        put('g_torso', sx_, sz_); put('g_leg', sx_ + g['leg'][0], sz_ + g['leg'][1])
        hx2, hz2 = sx_ + g['head'][0], sz_ + g['head'][1]
        put('g_plume', hx2 + g['plume'][0], hz2 + g['plume'][1])
        put('g_head', hx2, hz2)
        ex = 'smug' if ppu < 150 else 'worry'
        for p in ('eyes', 'brows', 'mouth'):
            put('g_%s_%s' % (p, ex), hx2, hz2)
        if ex == 'smug':
            put('g_arm_point', sx_ + g['arm'][0], sz_ + g['arm'][1], 22)
        else:
            put('g_arm_worry', sx_ + g['arm'][0], sz_ + g['arm'][1])
            put('g_sweat', hx2 + g['sweat'][0], hz2 + g['sweat'][1])
            put('arrow_stuck', R['arrow_x'], -0.05, -14); put('mound', R['arrow_x'], -0.05)
            put('puff0', R['arrow_x'] - 0.4, 0.2, sc=0.8); put('puff1', R['arrow_x'] + 0.45, 0.3, sc=0.6)
        put('verge', 0, 0, layer=1); put('fg1', 0, 0, layer=1)
        if ppu < 150:
            put('fg2_0', -2.9, -4.3, layer=1)
            put('label', -1.55, 7.45, 4, sc=0.85); put('cap1', 0, -2.5, sc=0.85)
        else:
            put('cap2', cx, cz - 2.2, sc=0.55)
        return can.convert('RGB')
    comp(100, 0, 2.2).save(os.path.join(OUT, '_preview_wide.jpg'), quality=92)
    comp(212, META['rig']['general_x'] + 0.65, 1.5).save(os.path.join(OUT, '_preview_close.jpg'), quality=92)

if __name__ == '__main__':
    what = sys.argv[2] if len(sys.argv) > 2 else 'all'
    if what in ('all', 'chars'):
        soldier_parts(); general_parts(); props(); texts()
    if what in ('all', 'bg'):
        sky(); cloud('cloud0', 2.6, 0.8, 81, 80); cloud('cloud1', 2.0, 0.6, 82, 62); cloud('cloud2', 1.5, 0.45, 83, 62)
        mountains(); farhills(); townhill(); nearhill(); ground(); verge(); fg1(); fg2()
    mp = os.path.join(OUT, 'meta.json')
    if what != 'all' and os.path.exists(mp):
        old = json.load(open(mp))
        for k in ('sprites', 'layers'):
            old[k].update(META[k])
        old['rig'] = META['rig']; META.update(old)
    json.dump(META, open(mp, 'w'), indent=1)
    if what != 'nopreview':
        preview()
