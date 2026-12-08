"""measure.py: the one set of measurements that study.py runs on reference videos and check.py runs on your film.

Same code, same settings, both directions, so "target" and "got" are comparable. Needs only numpy and
ffmpeg/ffprobe. Optional extras (each one is skipped, and named under "not_measured", when missing):
  tesseract  (command line)     caption words and boxes by OCR; without it a pixel heuristic finds caption bands
  faster_whisper (python)       words per second and pauses of the voice; needs a model already on disk
Every group in the result carries a "how" string. Nothing that was not measured gets a number.
"""
import json, math, os, re, shutil, subprocess, sys, tempfile
import numpy as np

VERSION = 1
FFMPEG = os.environ.get("FFMPEG", "ffmpeg")
FFPROBE = os.environ.get("FFPROBE", "ffprobe")
SAMPLE_FPS = 2.0          # colour, focus and caption samples per second
MAX_SAMPLES = 600         # cap for long videos (spread evenly)
OCR_MAX = 120             # at most this many frames go through tesseract
DENSE_FPS = 6.0           # caption band samples per second (one-word cards last about 0.3 s)
DENSE_MAX_OCR = 900       # cap on OCR reads in the dense caption pass
P1_SHORT = 144            # pass-1 analysis size (short side, pixels): cuts and camera motion
P2_LONG = 640             # pass-2 analysis size (long side): colour, focus, captions


def log(*a):
    print("measure:", *a, file=sys.stderr, flush=True)


# ------------------------------------------------------------------ input: a video file or a folder of frames
IMG_EXT = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff")


class Source:
    """One thing to measure. kind = video | sequence (frames of one clip, fps given) | stills (unrelated pictures)."""

    def __init__(self, path, fps=None):
        self.path = os.path.abspath(path)
        self.name = os.path.basename(self.path.rstrip("/"))
        self.tmp = None
        self.has_audio = False
        if os.path.isdir(self.path):
            files = sorted(f for f in os.listdir(self.path) if f.lower().endswith(IMG_EXT))
            if not files:
                raise SystemExit("no pictures in %s" % path)
            self.files = [os.path.join(self.path, f) for f in files]
            self.kind = "sequence" if fps else "stills"
            self.fps = float(fps) if fps else 1.0
            self.tmp = tempfile.mkdtemp(prefix="copystyle-")
            lst = os.path.join(self.tmp, "list.txt")
            with open(lst, "w") as fh:
                for f in self.files:
                    fh.write("file '%s'\nduration %.6f\n" % (f.replace("'", "'\\''"), 1.0 / self.fps))
                fh.write("file '%s'\n" % self.files[-1].replace("'", "'\\''"))
            self.input = ["-f", "concat", "-safe", "0", "-i", lst]
            self.w, self.h = self._probe_size(self.files[0])
            self.nframes = len(self.files)
            self.duration = self.nframes / self.fps
        else:
            if not os.path.isfile(self.path):
                raise SystemExit("not found: %s" % path)
            self.kind = "video"
            self.input = ["-i", self.path]
            info = json.loads(subprocess.run([FFPROBE, "-v", "error", "-show_streams", "-show_format", "-of", "json", self.path],
                                             capture_output=True, text=True).stdout or "{}")
            vs = [s for s in info.get("streams", []) if s.get("codec_type") == "video"]
            if not vs:
                raise SystemExit("no video stream in %s" % path)
            v = vs[0]
            self.has_audio = any(s.get("codec_type") == "audio" for s in info.get("streams", []))
            self.w, self.h = int(v["width"]), int(v["height"])
            rot = 0
            for sd in v.get("side_data_list", []) or []:
                if "rotation" in sd:
                    rot = int(sd["rotation"])
            if abs(rot) in (90, 270):
                self.w, self.h = self.h, self.w
            num, den = (v.get("avg_frame_rate") or v.get("r_frame_rate") or "30/1").split("/")
            self.fps = float(num) / float(den) if float(den) else 30.0
            if fps:
                self.fps = float(fps)
            self.duration = float(v.get("duration") or info.get("format", {}).get("duration") or 0)
            nb = v.get("nb_frames")
            self.nframes = int(nb) if nb and nb.isdigit() else int(round(self.duration * self.fps))

    def _probe_size(self, f):
        o = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                            "-of", "csv=p=0", f], capture_output=True, text=True).stdout.strip().split(",")
        return int(o[0]), int(o[1])

    def cleanup(self):
        if self.tmp:
            shutil.rmtree(self.tmp, ignore_errors=True)

    def frames(self, w, h, pix="rgb24", vf_extra=None):
        """yield frames as uint8 arrays (h, w, c), decoded by ffmpeg at the given size"""
        c = 3 if pix == "rgb24" else 1
        vf = ([vf_extra] if vf_extra else []) + ["scale=%d:%d:flags=area" % (w, h), "format=%s" % ("rgb24" if c == 3 else "gray")]
        cmd = [FFMPEG, "-v", "error", "-nostdin"] + self.input + ["-vf", ",".join(vf), "-an", "-f", "rawvideo", "-"]
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
        n = w * h * c
        try:
            while True:
                b = p.stdout.read(n)
                if len(b) < n:
                    break
                a = np.frombuffer(b, np.uint8).reshape(h, w, c)
                yield a if c == 3 else a[:, :, 0]
        finally:
            p.stdout.close()
            p.wait()


def even(x):
    return max(2, int(round(x / 2.0)) * 2)


def size_short(src, short):
    if src.w <= src.h:
        return even(short), even(short * src.h / src.w)
    return even(short * src.w / src.h), even(short)


def size_long(src, long_):
    if src.h >= src.w:
        return even(long_ * src.w / src.h), even(long_)
    return even(long_), even(long_ * src.h / src.w)


def pct(a, q):
    return float(np.percentile(a, q)) if len(a) else None


def rnd(x, n=3):
    if x is None:
        return None
    if isinstance(x, (list, tuple)):
        return [rnd(v, n) for v in x]
    return float(round(float(x), n))


# ------------------------------------------------------------------ pass 1: every frame, small -> cuts and camera motion
def _hann(h, w):
    return np.outer(np.hanning(h), np.hanning(w)).astype(np.float32)


def phase_corr(a, b, win):
    """shift (dy, dx) that moves a onto b, and the peak height (0..1, higher = more trustworthy)"""
    A = np.fft.rfft2((a - a.mean()) * win)
    B = np.fft.rfft2((b - b.mean()) * win)
    R = B * np.conj(A)
    R /= np.abs(R) + 1e-6
    r = np.fft.irfft2(R, s=a.shape)
    i = int(np.argmax(r))
    py, px = divmod(i, r.shape[1])
    peak = float(r[py, px])
    h, w = r.shape

    def sub(c, m, n, axis):  # parabolic sub-pixel refinement
        if axis == 0:
            l, rr = r[(c - 1) % n, m], r[(c + 1) % n, m]
        else:
            l, rr = r[m, (c - 1) % n], r[m, (c + 1) % n]
        d = (l - 2 * r[py, px] + rr)
        return c + (0.5 * (l - rr) / d if abs(d) > 1e-9 else 0.0)
    dy = sub(py, px, h, 0)
    dx = sub(px, py, w, 1)
    if dy > h / 2:
        dy -= h
    if dx > w / 2:
        dx -= w
    return dy, dx, peak


class Motion:
    """global camera motion between two frames: translation from whole-frame phase correlation, then zoom and roll
    fitted to the residual shifts of a grid of blocks (least squares, weighted by block peak height)."""

    def __init__(self, h, w, block=32):
        self.h, self.w, self.bs = h, w, block
        self.win = _hann(h, w)
        self.bwin = _hann(block, block)
        ys = list(range(0, h - block + 1, block))
        xs = list(range(0, w - block + 1, block))
        self.blocks = [(y, x) for y in ys for x in xs]

    def __call__(self, a, b):
        dy, dx, peak = phase_corr(a, b, self.win)
        iy, ix = int(round(dy)), int(round(dx))
        bb = np.roll(np.roll(b, -iy, axis=0), -ix, axis=1)
        rows = []
        cy, cx = self.h / 2.0, self.w / 2.0
        for (y, x) in self.blocks:
            pa = a[y:y + self.bs, x:x + self.bs]
            if pa.std() < 4.0:          # flat block: nothing to lock on
                continue
            pb = bb[y:y + self.bs, x:x + self.bs]
            by, bx, bp = phase_corr(pa, pb, self.bwin)
            if bp < 0.12 or abs(by) > self.bs / 3 or abs(bx) > self.bs / 3:
                continue
            rows.append((x + self.bs / 2 - cx, y + self.bs / 2 - cy, bx, by, bp))
        zoom = roll = 0.0
        if len(rows) >= 6:
            R = np.array(rows)
            X, Y, BX, BY, Wt = R.T
            # residual model: bx = tx + z*X - r*Y ; by = ty + z*Y + r*X
            n = len(R)
            M = np.zeros((2 * n, 4))
            M[:n, 0] = 1; M[:n, 2] = X; M[:n, 3] = -Y
            M[n:, 1] = 1; M[n:, 2] = Y; M[n:, 3] = X
            v = np.concatenate([BX, BY])
            ww = np.sqrt(np.concatenate([Wt, Wt]))
            sol, *_ = np.linalg.lstsq(M * ww[:, None], v * ww, rcond=None)
            dx += sol[0]; dy += sol[1]; zoom = float(sol[2]); roll = float(sol[3])
        return dx / self.w, dy / self.w, zoom, roll, peak, len(rows)


def pass1(src):
    w, h = size_short(src, P1_SHORT)
    mot = Motion(h, w)
    feats = []
    prev = prevg = prevt = None
    for i, fr in enumerate(src.frames(w, h)):
        g = (fr[:, :, 0] * 0.299 + fr[:, :, 1] * 0.587 + fr[:, :, 2] * 0.114).astype(np.float32)
        q = (fr // 64).astype(np.int32)                          # 4x4x4 colour histogram
        hist = np.bincount((q[:, :, 0] * 16 + q[:, :, 1] * 4 + q[:, :, 2]).ravel(), minlength=64).astype(np.float32)
        hist /= hist.sum()
        t = g[:h // 4 * 4, :w // 4 * 4].reshape(h // 4, 4, w // 4, 4).mean(axis=(1, 3))
        tn = (t - t.mean()) / (t.std() + 1e-6)
        f = {"luma": float(g.mean() / 255.0), "th": tn[::2, ::2].astype(np.float16), "hist": hist}
        if prev is not None:
            f["dh"] = float(0.5 * np.abs(hist - prev).sum())
            f["dp"] = float(np.abs(t - prevt).mean() / 255.0)
            f["ncc"] = float((tn * prevtn).mean())
            mx, my, z, r, pk, nb = mot(prevg, g)
            f.update(tx=mx, ty=my, z=z, r=r, pk=pk, nb=nb)
            # secondary motion: what still changes after the camera's global shift is removed (8 px tiles)
            sh = np.roll(np.roll(prevg, int(round(my * w)), axis=0), int(round(mx * w)), axis=1)
            res = tile_mean(np.abs(g - sh)[8:-8, 8:-8], 8)
            f["mov"] = float((res > 10.0).mean())
        feats.append(f)
        prev, prevg, prevt, prevtn = hist, g, t, tn
        if i % 300 == 0 and i:
            log("%s: pass 1 frame %d" % (src.name, i))
    return feats, (w, h)


def find_cuts(feats, fps):
    """hard cuts: a frame whose change from the previous frame is a spike. One side of a cut is usually calm, the other
    side may be a fast whip, so the spike must be 2.5x the calmer side and 1.6x the busier side (two frames each way).
    A change that keeps the picture's layout (flash, exposure jump: thumbnail correlation > 0.85) is not a cut.
    Tested on two 30-40 s films with 28 known cuts: 28 found, 1 false (a sudden haze change inside a shot).
    Dissolves and fades are missed."""
    n = len(feats)
    s = np.zeros(n)
    for i in range(1, n):
        s[i] = 0.6 * feats[i]["dh"] + 0.4 * min(1.0, feats[i]["dp"] * 4.0)
    cuts = []
    min_gap = max(2, int(round(0.2 * fps)))
    for i in range(1, n):
        mb = max([s[j] for j in (i - 2, i - 1) if j >= 1] or [0.0])
        ma = max([s[j] for j in (i + 1, i + 2) if j < n] or [0.0])
        if s[i] > 0.12 and s[i] > 2.5 * min(mb, ma) + 0.03 and s[i] > 1.6 * max(mb, ma) and feats[i]["ncc"] < 0.85:
            if cuts and i - cuts[-1] < min_gap:
                if s[i] > s[cuts[-1]]:
                    cuts[-1] = i
                continue
            cuts.append(i)
    return cuts, s


def find_whips(feats, fps, cuts):
    """soft transitions: a burst of fast change over several frames (a whip pan, a fast push through the subject, a
    quick dissolve) after which the picture is a different picture. Burst = run of frames whose 3-frame mean change
    is above 0.12 with a peak of at least 0.2, at most 1.5 s long. Different picture = the frames just before and just
    after the burst have thumbnail correlation < 0.35 and colour-histogram distance > 0.2. Bursts within 0.3 s of a
    hard cut belong to that cut. Returns the frame of each burst's peak."""
    n = len(feats)
    s = np.zeros(n)
    for i in range(1, n):
        s[i] = 0.6 * feats[i]["dh"] + 0.4 * min(1.0, feats[i]["dp"] * 4.0)
    sm = np.convolve(s, np.ones(3) / 3, mode="same")
    near = int(round(0.3 * fps))
    out, i = [], 1
    while i < n:
        if sm[i] <= 0.12:
            i += 1
            continue
        a = i
        while i < n and sm[i] > 0.12:
            i += 1
        b = i - 1
        if (b - a + 1) > fps * 1.5 or s[a:b + 1].max() < 0.2:
            continue
        pa, pb = max(0, a - 2), min(n - 1, b + 2)
        ncc = float((feats[pa]["th"].astype(np.float32) * feats[pb]["th"].astype(np.float32)).mean())
        hd = float(0.5 * np.abs(feats[pa]["hist"] - feats[pb]["hist"]).sum())
        if ncc < 0.35 and hd > 0.2:
            pk = a + int(np.argmax(s[a:b + 1]))
            if not any(abs(pk - c) <= near or a - near <= c <= b + near for c in cuts):
                out.append(pk)
    return out


def shot_motion(feats, a, b, fps):
    """camera motion inside frames a..b-1 of one shot (pairs a+1..b-1, so the cut pair is never used)"""
    rows = [feats[i] for i in range(a + 1, b) if "tx" in feats[i]]
    if len(rows) < 3:
        return None
    tx = np.array([r["tx"] for r in rows]); ty = np.array([r["ty"] for r in rows])
    z = np.array([r["z"] for r in rows]); rr = np.array([r["r"] for r in rows])
    pk = np.array([r["pk"] for r in rows])
    # speed in frame widths per second; zoom counted as the speed of a point half a frame width from the centre
    sp = (np.hypot(tx, ty) + 0.5 * np.abs(z) * 1.0) * fps
    total = float(sp.sum() / fps)
    n = len(sp)
    q = max(1, int(round(n * 0.25)))
    front = float(sp[:q].sum() / (sp.sum() + 1e-9))
    back = float(sp[-q:].sum() / (sp.sum() + 1e-9))
    peak_at = float(np.argmax(sp) / max(1, n - 1))
    cx = np.cumsum(tx); cy = np.cumsum(ty)
    k = 9
    if n > k:
        ker = np.ones(k) / k
        sx = np.convolve(np.pad(cx, k // 2, mode="edge"), ker, mode="valid")
        sy = np.convolve(np.pad(cy, k // 2, mode="edge"), ker, mode="valid")
        shake = float(np.sqrt(((cx - sx) ** 2 + (cy - sy) ** 2).mean()))
    else:
        shake = 0.0
    med = float(np.median(sp))
    if total < 0.04 and med < 0.03:
        kind = "locked"
    elif front >= 0.5 and peak_at <= 0.35:
        kind = "fast-then-settle"
    elif back >= 0.5 and peak_at >= 0.65:
        kind = "accelerating"
    elif np.std(sp) / (sp.mean() + 1e-9) < 0.6:
        kind = "steady"
    else:
        kind = "varied"
    sx_, sy_, sz = float(tx.sum()), float(ty.sum()), float(z.sum())
    dirs = []
    if abs(sx_) > 0.05:
        dirs.append("content moves %s" % ("left" if sx_ < 0 else "right"))
    if abs(sy_) > 0.05:
        dirs.append("content moves %s" % ("up" if sy_ < 0 else "down"))
    if abs(sz) > 0.05:
        dirs.append("zoom %s" % ("in (push)" if sz > 0 else "out (pull)"))
    return {"kind": kind, "path_w": rnd(total), "speed_median": rnd(med), "speed_peak": rnd(float(sp.max())),
            "front_share": rnd(front), "peak_at": rnd(peak_at), "shake_w": rnd(shake, 4),
            "zoom_total": rnd(sz), "roll_total_deg": rnd(math.degrees(float(rr.sum())), 1),
            "direction": ", ".join(dirs) or "none", "confidence": rnd(float(np.median(pk)))}


# ------------------------------------------------------------------ pass 2: samples at 2 fps -> colour, focus, captions
def srgb_to_lab(rgb):
    c = rgb.astype(np.float32) / 255.0
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]], np.float32)
    xyz = lin @ M.T
    xyz /= np.array([0.95047, 1.0, 1.08883], np.float32)
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16.0 / 116.0)
    L = 116 * f[..., 1] - 16
    a = 500 * (f[..., 0] - f[..., 1])
    b = 200 * (f[..., 1] - f[..., 2])
    return np.stack([L, a, b], axis=-1)


def lab_to_hex(lab):
    L, a, b = lab
    fy = (L + 16) / 116.0
    fx, fz = fy + a / 500.0, fy - b / 200.0

    def inv(t):
        return t ** 3 if t ** 3 > 0.008856 else (t - 16.0 / 116.0) / 7.787
    X, Y, Z = inv(fx) * 0.95047, inv(fy), inv(fz) * 1.08883
    M = np.array([[3.2406, -1.5372, -0.4986], [-0.9689, 1.8758, 0.0415], [0.0557, -0.2040, 1.0570]])
    lin = M @ np.array([X, Y, Z])
    srgb = np.where(lin <= 0.0031308, 12.92 * lin, 1.055 * np.clip(lin, 0, None) ** (1 / 2.4) - 0.055)
    v = np.clip(np.round(srgb * 255), 0, 255).astype(int)
    return "#%02x%02x%02x" % tuple(v)


def kmeans(X, k, iters=20, seed=0):
    rng = np.random.default_rng(seed)
    C = [X[rng.integers(len(X))]]
    for _ in range(1, k):                                     # k-means++ start
        d = np.min(((X[:, None, :] - np.array(C)[None]) ** 2).sum(-1), axis=1)
        C.append(X[rng.choice(len(X), p=d / d.sum())] if d.sum() > 0 else X[rng.integers(len(X))])
    C = np.array(C)
    for _ in range(iters):
        lab = np.argmin(((X[:, None, :] - C[None]) ** 2).sum(-1), axis=1)
        newC = np.array([X[lab == j].mean(0) if np.any(lab == j) else C[j] for j in range(k)])
        if np.allclose(newC, C, atol=0.05):
            break
        C = newC
    lab = np.argmin(((X[:, None, :] - C[None]) ** 2).sum(-1), axis=1)
    share = np.bincount(lab, minlength=k) / float(len(X))
    return C, share


def laplace_energy(g):
    l = np.abs(4 * g[1:-1, 1:-1] - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:])
    return l


def tile_mean(a, t):
    h, w = a.shape[0] // t * t, a.shape[1] // t * t
    return a[:h, :w].reshape(h // t, t, w // t, t).mean(axis=(1, 3))


def _segments(q):
    """connected regions of equal quantised colour on a small grid (4-neighbour min-label propagation)"""
    h, w = q.shape
    lab = np.arange(h * w).reshape(h, w)
    for _ in range(200):
        old = lab
        m = lab.copy()
        same = q[1:, :] == q[:-1, :]
        m[1:, :] = np.where(same, np.minimum(m[1:, :], lab[:-1, :]), m[1:, :])
        m[:-1, :] = np.where(same, np.minimum(m[:-1, :], lab[1:, :]), m[:-1, :])
        same = q[:, 1:] == q[:, :-1]
        m[:, 1:] = np.where(same, np.minimum(m[:, 1:], lab[:, :-1]), m[:, 1:])
        m[:, :-1] = np.where(same, np.minimum(m[:, :-1], lab[:, 1:]), m[:, :-1])
        lab = m
        if np.array_equal(lab, old):
            break
    _, counts = np.unique(lab, return_counts=True)
    return int((counts >= 6).sum())


def detail_of(fr, g):
    """how much is in a frame: edge density, colour regions, gradient entropy, flat share (see DETAIL_HOW)"""
    gn = g / 255.0
    gx = np.abs(np.diff(gn, axis=1))[:-1, :]
    gy = np.abs(np.diff(gn, axis=0))[:, :-1]
    mag = np.hypot(gx, gy)
    edge = float((mag > 0.06).mean())
    hist, _ = np.histogram(np.clip(mag, 0, 0.4), bins=32, range=(0, 0.4))
    pr = hist / max(1, hist.sum())
    ent = float(-(pr[pr > 0] * np.log2(pr[pr > 0])).sum())
    std = tile_mean(gn * gn, 16) - tile_mean(gn, 16) ** 2
    flat = float((np.sqrt(np.clip(std, 0, None)) < 0.012).mean())
    h, w = g.shape
    small = fr[::max(1, h // 160), ::max(1, w // 160)][:160, :160]
    q = (small[:, :, 0] // 43) * 36 + (small[:, :, 1] // 43) * 6 + (small[:, :, 2] // 43)
    seg = _segments(q.astype(np.int32))
    bins = np.bincount(q.ravel(), minlength=216) / float(q.size)
    return {"d_edge": edge, "d_entropy": ent, "d_flat": flat, "d_segments": seg, "d_colours": int((bins >= 0.003).sum())}


DETAIL_HOW = ("per 2 fps sample at 640 px long side: edge_density = share of pixels with a brightness gradient above "
              "0.06; gradient_entropy = entropy (bits) of the gradient-strength histogram (32 bins), higher = more "
              "varied texture; flat_share = share of 16 px tiles with almost no variation (std < 0.012), i.e. empty "
              "areas; segments = connected regions of one quantised colour (216 colours) of at least 6 cells on a "
              "160 px grid; colours = quantised colours covering at least 0.3 %% of the frame; moving_share = share of "
              "8 px tiles that still change after the camera's global shift is removed (secondary motion), median over "
              "frames")


def caption_bands(g):
    """pixel heuristic for burned-in text: rows with many strong, short, alternating horizontal edges.
    Returns a list of (y0, y1) bands as fractions of frame height."""
    h, w = g.shape
    gx = np.abs(np.diff(g.astype(np.float32), axis=1)) / 255.0
    strong = gx > 0.35
    dens = strong.mean(axis=1)
    sm = np.convolve(dens, np.ones(5) / 5, mode="same")
    on = sm > max(0.06, float(np.median(sm)) * 4)
    bands, y = [], 0
    while y < h:
        if on[y]:
            y0 = y
            while y < h and on[y]:
                y += 1
            hh = (y - y0) / float(h)
            if 0.015 <= hh <= 0.2:
                bands.append((y0 / float(h), y / float(h)))
        y += 1
    return bands


def have_tesseract():
    return shutil.which(os.environ.get("TESSERACT", "tesseract")) is not None


def ocr_words(g, tmpdir, idx):
    """tesseract on one gray frame (and on a 'white text' mask of it). Returns words with boxes in frame fractions."""
    h, w = g.shape
    out = []
    for variant in ("gray", "white"):
        img = g if variant == "gray" else np.where(g > 200, 0, 255).astype(np.uint8)
        p = os.path.join(tmpdir, "o%d_%s.pgm" % (idx, variant))
        with open(p, "wb") as fh:
            fh.write(b"P5\n%d %d\n255\n" % (w, h))
            fh.write(np.ascontiguousarray(img).tobytes())
        r = subprocess.run([os.environ.get("TESSERACT", "tesseract"), p, "stdout", "--psm", "11", "-l", "eng", "tsv"],
                           capture_output=True, text=True)
        for line in r.stdout.splitlines()[1:]:
            c = line.split("\t")
            if len(c) < 12:
                continue
            txt = c[11].strip()
            try:
                conf = float(c[10])
            except ValueError:
                continue
            if conf < 70 or len(re.sub(r"[^A-Za-z0-9]", "", txt)) < 2:
                continue
            L, T, W, H = (int(c[6]), int(c[7]), int(c[8]), int(c[9]))
            if H < 0.015 * h:
                continue
            out.append({"t": txt, "x": L / w, "y": T / h, "w": W / w, "h": H / h, "conf": conf})
    # the same word found in both variants (or the gray variant boxing letters + outline): keep the tighter box,
    # so the height means letter height whichever variant read it
    def inside(o, u):
        cx, cy = o["x"] + o["w"] / 2, o["y"] + o["h"] / 2
        return u["x"] <= cx <= u["x"] + u["w"] and u["y"] <= cy <= u["y"] + u["h"]
    uniq = []
    for o in sorted(out, key=lambda o: o["h"]):
        if not any(inside(o, u) or inside(u, o) for u in uniq):
            uniq.append(o)
    return uniq


def group_lines(words):
    """words -> caption lines (words whose vertical centres are close)"""
    lines = []
    for wd in sorted(words, key=lambda o: o["y"] + o["h"] / 2):
        yc = wd["y"] + wd["h"] / 2
        for ln in lines:
            if abs(ln["yc"] - yc) < 0.6 * max(ln["h"], wd["h"]):
                ln["words"].append(wd)
                break
        else:
            lines.append({"yc": yc, "h": wd["h"], "words": [wd]})
    for ln in lines:
        ln["text"] = " ".join(w["t"] for w in sorted(ln["words"], key=lambda o: o["x"]))
        ln["h"] = float(np.median([w["h"] for w in ln["words"]]))
        ln["yc"] = float(np.median([w["y"] + w["h"] / 2 for w in ln["words"]]))
    return lines


def pass2(src, use_ocr):
    w, h = size_long(src, P2_LONG)
    step = 1.0 / SAMPLE_FPS
    if src.kind == "stills":
        vf = None
        n_est = src.nframes
    else:
        n_est = int(src.duration * SAMPLE_FPS) + 1
        rate = SAMPLE_FPS if n_est <= MAX_SAMPLES else MAX_SAMPLES / max(src.duration, 1e-3)
        step = 1.0 / rate
        vf = "fps=%.6f" % rate
    rng = np.random.default_rng(1)
    pix, per = [], []
    tmpdir = tempfile.mkdtemp(prefix="copystyle-ocr-")
    ocr_every = max(1, int(math.ceil(n_est / float(OCR_MAX))))
    try:
        for i, fr in enumerate(src.frames(w, h, vf_extra=vf)):
            t = i * step if src.kind != "stills" else float(i)
            lab = srgb_to_lab(fr)
            flat = lab.reshape(-1, 3)
            pix.append(flat[rng.integers(len(flat), size=min(len(flat), 600))])
            L = lab[..., 0]
            C = np.hypot(lab[..., 1], lab[..., 2])
            hue = np.degrees(np.arctan2(lab[..., 2], lab[..., 1]))
            col = C > 15
            warm = col & ((hue > -30) & (hue < 100))
            cool = col & ((hue > 150) | (hue < -100))
            hh, ww = L.shape
            cen = (slice(hh // 4, 3 * hh // 4), slice(ww // 4, 3 * ww // 4))
            border = np.ones_like(L, bool)
            border[hh // 7:6 * hh // 7, ww // 7:6 * ww // 7] = False
            g = (fr[:, :, 0] * 0.299 + fr[:, :, 1] * 0.587 + fr[:, :, 2] * 0.114).astype(np.float32)
            le = tile_mean(laplace_energy(g), 16)
            th, tw = le.shape
            ec = le[th // 4:3 * th // 4, tw // 4:3 * tw // 4]
            bmask = np.ones_like(le, bool)
            bmask[th // 7:6 * th // 7, tw // 7:6 * tw // 7] = False
            p90 = np.percentile(le, 90) + 1e-6
            rec = {"t": t, "L_mean": float(L.mean()), "L_p5": float(np.percentile(L, 5)), "L_p95": float(np.percentile(L, 95)),
                   "L_std": float(L.std()), "C_mean": float(C.mean()),
                   "warm": float(warm.mean()), "cool": float(cool.mean()),
                   "black": float((L < 8).mean()), "white": float((L > 95).mean()),
                   "dL_cb": float(L[cen].mean() - L[border].mean()), "dC_cb": float(C[cen].mean() - C[border].mean()),
                   "sharp_cb": float((np.median(ec) + 1e-3) / (np.median(le[bmask]) + 1e-3)),
                   "blur_share": float((le < 0.25 * p90).mean()),
                   "edge": float(le.mean()),
                   "bands": caption_bands(g.astype(np.uint8))}
            rec.update(detail_of(fr, g))
            if use_ocr and i % ocr_every == 0:
                rec["ocr"] = group_lines(ocr_words(g.astype(np.uint8), tmpdir, i))
            per.append(rec)
            if i % 60 == 0 and i:
                log("%s: pass 2 sample %d" % (src.name, i))
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    return per, np.concatenate(pix) if pix else np.zeros((0, 3)), step


# ------------------------------------------------------------------ audio
def audio_pcm(src, sr=16000):
    r = subprocess.run([FFMPEG, "-v", "error", "-nostdin", "-i", src.path, "-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                       capture_output=True)
    return np.frombuffer(r.stdout, np.float32)


def loudness(src):
    r = subprocess.run([FFMPEG, "-nostdin", "-hide_banner", "-i", src.path, "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True)
    txt = r.stderr[r.stderr.rfind("Summary:"):] if "Summary:" in r.stderr else ""
    out = {}
    for key, pat in (("lufs_integrated", r"I:\s+(-?[\d.]+) LUFS"), ("lra_lu", r"LRA:\s+(-?[\d.]+) LU"),
                     ("true_peak_dbfs", r"Peak:\s+(-?[\d.]+) dBFS")):
        m = re.search(pat, txt)
        if m:
            out[key] = float(m.group(1))
    return out


def whisper_words(src, pcm=None):
    """word times with faster-whisper, only from a model that is already on disk. Returns (words, note)."""
    try:
        from faster_whisper import WhisperModel
    except Exception:
        return None, "faster_whisper not installed"
    name = os.environ.get("COPYSTYLE_WHISPER", "small")
    try:
        m = WhisperModel(name, device="cpu", compute_type="int8", local_files_only=True)
    except Exception as e:
        return None, "whisper model '%s' not on disk (not downloaded automatically): %s" % (name, str(e)[:80])
    try:
        # 16 kHz mono float decoded by ffmpeg, so faster-whisper's own decoder (PyAV) is not needed
        segs, info = m.transcribe(pcm if pcm is not None else audio_pcm(src), word_timestamps=True, vad_filter=False)
        words = []
        for s in segs:
            for w in (s.words or []):
                words.append({"w": w.word.strip(), "s": float(w.start), "e": float(w.end), "p": float(w.probability)})
    except Exception as e:
        return None, "faster-whisper failed: %s" % str(e)[:100]
    return {"words": words, "language": info.language, "model": name}, None


def measure_audio(src, use_whisper=True):
    res = {"how": "loudness: ffmpeg ebur128 (EBU R128). Silence and pauses: 50 ms RMS of a 16 kHz mono mix. Voice: "
                  "faster-whisper word times (if installed and a model is on disk). Music/effects: a rough spectral "
                  "guess, see the 'guess' fields.", "not_measured": []}
    if not src.has_audio:
        res["present"] = False
        res["not_measured"].append("audio: the file has no sound track")
        return res
    res["present"] = True
    res.update({k: rnd(v, 1) for k, v in loudness(src).items()})
    x = audio_pcm(src)
    if len(x) < 1600:
        res["not_measured"].append("audio: too short to measure")
        return res
    sr, hop = 16000, 800
    nwin = len(x) // hop
    fr = x[:nwin * hop].reshape(nwin, hop)
    rms = 20 * np.log10(np.sqrt((fr ** 2).mean(1)) + 1e-9)
    res["silent_share"] = rnd(float((rms < -50).mean()))
    res["rms_p10_db"] = rnd(pct(rms, 10), 1)
    res["rms_p50_db"] = rnd(pct(rms, 50), 1)
    # spectral flux onsets: sudden broadband rises, a rough count of hits / effects / beats
    spec = np.abs(np.fft.rfft(fr * np.hanning(hop), axis=1))
    flux = np.maximum(0, np.diff(np.log(spec + 1e-6), axis=0)).mean(1)
    thr = np.median(flux) + 3 * np.std(flux)
    onsets = int(((flux[1:-1] > thr) & (flux[1:-1] >= flux[:-2]) & (flux[1:-1] >= flux[2:])).sum())
    res["onsets_per_10s_guess"] = rnd(onsets / (len(x) / sr) * 10, 1)
    ww, note = whisper_words(src, x) if use_whisper else (None, "speech-to-text switched off")
    if ww is None:
        res["not_measured"].append("voice words per second and pauses (%s)" % note)
        # without word times: pauses = runs of quiet windows (>= 0.15 s, 25 dB under the median)
        q = rms < (np.median(rms) - 25)
        runs, k = [], 0
        for v in q:
            if v:
                k += 1
            else:
                if k >= 3:
                    runs.append(k * hop / sr)
                k = 0
        res["quiet_gaps_per_10s"] = rnd(len(runs) / (len(x) / sr) * 10, 1)
        res["quiet_gap_median_s"] = rnd(pct(runs, 50), 2) if runs else None
        return res
    words = ww["words"]
    res["speech_language"] = ww["language"]
    res["speech_model"] = ww["model"]
    if len(words) < 3:
        res["speech"] = False
        return res
    res["speech"] = True
    span = words[-1]["e"] - words[0]["s"]
    res["words"] = len(words)
    res["words_per_s"] = rnd(len(words) / max(span, 1e-3), 2)
    res["first_word_s"] = rnd(words[0]["s"], 2)
    gaps = [words[i + 1]["s"] - words[i]["e"] for i in range(len(words) - 1)]
    pauses = [g for g in gaps if g >= 0.15]
    res["pause_median_s"] = rnd(pct(pauses, 50), 2) if pauses else 0.0
    res["pause_p90_s"] = rnd(pct(pauses, 90), 2) if pauses else 0.0
    res["pauses_per_10s"] = rnd(len(pauses) / max(span, 1e-3) * 10, 1)
    res["speech_share"] = rnd(sum(w["e"] - w["s"] for w in words) / (len(x) / sr))
    # music / ambience bed guess: level and tonality in the gaps between words (>= 0.25 s)
    gm = np.zeros(nwin, bool)
    for i, g in enumerate(gaps):
        if g >= 0.25:
            a, b = int((words[i]["e"] + 0.05) * sr / hop), int((words[i + 1]["s"] - 0.05) * sr / hop)
            gm[max(0, a):max(0, b)] = True
    sm = np.zeros(nwin, bool)
    for wd in words:
        sm[int(wd["s"] * sr / hop):int(wd["e"] * sr / hop) + 1] = True
    if gm.sum() >= 4 and sm.sum() >= 4:
        gap_db = float(np.median(rms[gm])); sp_db = float(np.median(rms[sm[:nwin]]))
        flat = spec[gm[:len(spec)]]
        sfm = float(np.exp(np.log(flat + 1e-9).mean(1)).mean() / (flat.mean(1).mean() + 1e-9))
        res["bed_level_db_under_voice"] = rnd(sp_db - gap_db, 1)
        bed = sp_db - gap_db < 22
        res["music_bed_guess"] = ("probably a continuous bed (music or ambience) under the voice" if bed else
                                  "probably little or nothing under the voice")
        res["bed_tonality_guess"] = ("tonal (more like music)" if sfm < 0.25 else "noisy (more like ambience or effects)") if bed else None
    else:
        res["not_measured"].append("music bed (not enough pauses between words to listen in)")
    res["_words"] = words
    return res


# ------------------------------------------------------------------ one source -> its measurements
def measure_detail(path, fps=None):
    """only the detail group (and secondary motion): for adding it to an older measure.json"""
    src = Source(path, fps)
    try:
        per, _, _ = pass2(src, False)
        d = {"how": DETAIL_HOW.replace("%%", "%")}
        for key, k in (("edge_density", "d_edge"), ("gradient_entropy", "d_entropy"), ("flat_share", "d_flat"),
                       ("segments", "d_segments"), ("colours", "d_colours")):
            d[key] = rnd(pct([p[k] for p in per], 50), 3)
        if src.kind != "stills":
            feats, _ = pass1(src)
            d["moving_share"] = rnd(pct([f["mov"] for f in feats if "mov" in f], 50), 4)
        return d
    finally:
        src.cleanup()


def measure(path, fps=None, ocr=True, whisper=True):
    src = Source(path, fps)
    try:
        return _measure(src, ocr, whisper)
    finally:
        src.cleanup()


def _measure(src, ocr, whisper):
    use_ocr = ocr and have_tesseract()
    out = {"source": src.name, "kind": src.kind, "tool": "copy-any-style measure v%d" % VERSION,
           "format": {"width": src.w, "height": src.h, "aspect_w_over_h": rnd(src.w / float(src.h), 4),
                      "fps": rnd(src.fps, 3), "duration_s": rnd(src.duration, 2), "frames": src.nframes,
                      "how": "ffprobe stream info" if src.kind == "video" else "picture size; fps as given (--fps)"},
           "not_measured": []}
    # ---- pass 1
    if src.kind != "stills":
        log("%s: pass 1 (cuts, camera)" % src.name)
        feats, p1 = pass1(src)
        n = len(feats)
        hard, score = find_cuts(feats, src.fps)
        whips = find_whips(feats, src.fps, hard)
        cuts = sorted(hard + whips)
        kinds_b = {c: ("hard cut" if c in hard else "soft transition") for c in cuts}
        starts = [0] + cuts
        ends = cuts + [n]
        shots = []
        for k, (a, b) in enumerate(zip(starts, ends)):
            m = shot_motion(feats, a, b, src.fps)
            shots.append({"n": k + 1, "f0": a, "f1": b - 1, "start_s": rnd(a / src.fps, 3), "len_s": rnd((b - a) / src.fps, 3),
                          "starts_with": kinds_b.get(a, "film start"), "camera": m})
        lens = np.array([s["len_s"] for s in shots])
        dur = n / src.fps
        out["frames_decoded"] = n
        out["pacing"] = {"how": "shots are split at hard cuts (one-frame spikes in colour-histogram + pixel change, pass 1 at "
                                "%dx%d) and at soft transitions (a burst of fast change up to 1.5 s long after which the picture "
                                "is a different picture: whip pans, fast pushes through the subject, quick dissolves). Slow "
                                "dissolves and fades are not counted" % p1,
                         "hard_cuts": len(hard), "soft_transitions": len(whips),
                         "soft_share": rnd(len(whips) / float(max(1, len(cuts)))),
                         "shots": len(shots), "cuts_per_10s": rnd(len(cuts) / dur * 10, 2),
                         "shot_median_s": rnd(pct(lens, 50), 2), "shot_mean_s": rnd(lens.mean(), 2),
                         "shot_p10_s": rnd(pct(lens, 10), 2), "shot_p90_s": rnd(pct(lens, 90), 2),
                         "first_cut_s": rnd(cuts[0] / src.fps, 2) if cuts else None,
                         "shot_lengths_s": [s["len_s"] for s in shots]}
        cams = [s["camera"] for s in shots if s["camera"]]
        kinds = {}
        for c in cams:
            kinds[c["kind"]] = kinds.get(c["kind"], 0) + 1
        out["camera"] = {"how": "global 2D image motion between frames: whole-frame phase correlation for the shift, "
                                "zoom and roll fitted to a 32 px block grid; speed in frame widths per second. A 3D "
                                "orbit or dolly with parallax shows up as a shift plus some zoom. Motion-blurred whips "
                                "lower the confidence",
                         "shots_measured": len(cams),
                         "kind_share": {k: rnd(v / float(len(cams))) for k, v in sorted(kinds.items())} if cams else {},
                         "locked_share": rnd(kinds.get("locked", 0) / float(len(cams))) if cams else None,
                         "fast_then_settle_share": rnd(kinds.get("fast-then-settle", 0) / float(len(cams))) if cams else None,
                         "speed_median": rnd(pct([c["speed_median"] for c in cams], 50)) if cams else None,
                         "speed_peak_median": rnd(pct([c["speed_peak"] for c in cams], 50)) if cams else None,
                         "front_share_median": rnd(pct([c["front_share"] for c in cams], 50)) if cams else None,
                         "shake_median_w": rnd(pct([c["shake_w"] for c in cams], 50), 4) if cams else None,
                         "zoom_in_share": rnd(sum(1 for c in cams if c["zoom_total"] > 0.05) / float(len(cams))) if cams else None,
                         "zoom_out_share": rnd(sum(1 for c in cams if c["zoom_total"] < -0.05) / float(len(cams))) if cams else None,
                         "confidence_median": rnd(pct([c["confidence"] for c in cams], 50)) if cams else None}
        dp = [feats[i]["dp"] for i in range(1, n) if i not in set(cuts)]
        out["motion_energy"] = {"how": "mean absolute pixel change between consecutive frames (0..1, 36x64-ish thumbnail), "
                                       "cut frames left out", "median": rnd(pct(dp, 50), 4), "p90": rnd(pct(dp, 90), 4)}
        out["shots"] = shots
    else:
        out["not_measured"] += ["cuts, shot lengths, camera motion, motion energy (unrelated stills, no time axis; pass --fps for a frame sequence)"]
    # ---- pass 2
    log("%s: pass 2 (colour, focus, captions%s)" % (src.name, ", OCR" if use_ocr else ""))
    per, pix, step = pass2(src, use_ocr)
    if len(pix):
        C, share = kmeans(pix.astype(np.float64), 6)
        order = np.argsort(-share)
        pal = [{"hex": lab_to_hex(C[j]), "share": rnd(share[j]), "lab": rnd(list(C[j]), 1)} for j in order]
    else:
        pal = []

    def agg(k, q=50):
        return rnd(pct([p[k] for p in per], q), 3)
    warm = float(np.mean([p["warm"] for p in per])); cool = float(np.mean([p["cool"] for p in per]))
    out["colour"] = {"how": "%d samples (every %.2f s) at %d px long side, CIE Lab (D65). Palette: k-means (k=6, seed 0) "
                            "on 600 random pixels per sample. L* 0..100; chroma C* = colourfulness. warmth = (warm - cool) / "
                            "(warm + cool) over pixels with C* > 15 (warm hue -30..100 deg, cool 150..260 deg). centre = middle "
                            "half of the frame, border = outer seventh" % (len(per), step, P2_LONG),
                     "palette": pal, "L_mean": agg("L_mean"), "L_p5": agg("L_p5"), "L_p95": agg("L_p95"),
                     "contrast_L_std": agg("L_std"), "chroma_mean": agg("C_mean"),
                     "warmth": rnd((warm - cool) / (warm + cool + 1e-6)), "coloured_share": rnd(warm + cool),
                     "black_share": agg("black"), "white_share": agg("white"),
                     "centre_minus_border_L": agg("dL_cb"), "centre_minus_border_chroma": agg("dC_cb")}
    out["detail"] = {"how": DETAIL_HOW.replace("%%", "%"),
                     "edge_density": agg("d_edge"), "gradient_entropy": agg("d_entropy"), "flat_share": agg("d_flat"),
                     "segments": agg("d_segments"), "colours": agg("d_colours")}
    if src.kind != "stills":
        out["detail"]["moving_share"] = rnd(pct([f["mov"] for f in feats if "mov" in f], 50), 4)
    out["focus"] = {"how": "Laplacian energy in 16 px tiles of each sample. centre_border_sharpness = centre tiles / border "
                           "tiles (above 1 = sharper middle, a depth-of-field hint). blurred_share = tiles under a quarter "
                           "of that frame's 90th-percentile tile. Depends on resolution and compression: compare only "
                           "videos measured by this same tool",
                    "centre_border_sharpness": agg("sharp_cb"), "blurred_share": agg("blur_share"), "edge_energy": agg("edge")}
    out["captions"] = captions_summary(per, step, use_ocr)
    cap = out["captions"]
    if use_ocr and src.kind != "stills" and cap.get("y_centre") and (cap.get("present_share") or 0) >= 0.15 \
            and os.environ.get("COPYSTYLE_DENSE", "1") == "1":
        log("%s: captions, dense pass" % src.name)
        d = caption_dense(src, cap["y_centre"], cap.get("height_share") or 0.04)
        if d:
            for k in ("words_per_card", "changes_per_10s"):
                if k in cap:
                    cap[k + "_sparse"] = cap[k]
            cap.update(d)
            cap["method"] = "ocr"
    if not use_ocr:
        out["not_measured"].append("caption words per card (tesseract not found; caption bands come from a pixel heuristic only)")
    # ---- audio
    if src.kind == "video":
        log("%s: audio" % src.name)
        a = measure_audio(src, whisper)
        out["not_measured"] += a.pop("not_measured", [])
        words = a.pop("_words", None)
        out["audio"] = a
        if words and out["captions"].get("words_per_card"):
            out["captions"]["note"] = "the voice has %d words" % len(words)
    else:
        out["not_measured"].append("audio (pictures only)")
    if src.kind != "stills":
        out["not_measured"].append("slow dissolves and fades (longer than 1.5 s) are not detected as transitions")
    out["not_measured"] += ["character design, model detail, materials, acting and story (look at the sheets)",
                            "the meaning of shots and the order of ideas (look at the sheets and listen)"]
    out["samples"] = [{k: (rnd(v, 3) if isinstance(v, float) else v) for k, v in p.items() if k not in ("bands",)} for p in per]
    return out


def _norm(t):
    return re.sub(r"[^A-Z0-9]", "", t.upper())


def caption_dense(src, yc, hshare, fps=DENSE_FPS):
    """captions only: the caption band (found by the 2 fps pass) at 6 frames per second, at 1280 px long side.
    The band is read by OCR only when its picture changed since the last read (mean change of a small thumbnail),
    so one-word cards that last a third of a second are seen. A new card = text that differs from the previous
    card (string similarity < 0.6, so small misreads of the same card do not count)."""
    import difflib
    w, h = size_long(src, 1280)
    half = max(2.6 * hshare, 0.05)
    y0 = max(0, int((yc - half) * h)) // 2 * 2
    y1 = min(h, int((yc + half) * h)) // 2 * 2
    bh = y1 - y0
    if bh < 8:
        return None
    vf = "fps=%.3f,scale=%d:%d:flags=area,crop=%d:%d:0:%d" % (fps, w, h, w, bh, y0)
    cmd = [FFMPEG, "-v", "error", "-nostdin"] + src.input + ["-vf", vf + ",format=gray", "-an", "-f", "rawvideo", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    tmpdir = tempfile.mkdtemp(prefix="copystyle-dense-")
    seq, last_thumb, last_txt, calls, i = [], None, "", 0, 0
    try:
        while True:
            b = p.stdout.read(w * bh)
            if len(b) < w * bh:
                break
            g = np.frombuffer(b, np.uint8).reshape(bh, w)
            th = g[: bh // 4 * 4, : w // 4 * 4].reshape(bh // 4, 4, w // 4, 4).mean(axis=(1, 3))
            if last_thumb is None or np.abs(th - last_thumb).mean() > 5.0:
                if calls < DENSE_MAX_OCR:
                    words = ocr_words(g, tmpdir, i)
                    # ocr_words filters by height relative to the crop; keep words of caption size only
                    words = [wd for wd in words if wd["h"] * bh >= 0.6 * hshare * h]
                    last_txt = " ".join(ln["text"] for ln in sorted(group_lines(words), key=lambda o: o["yc"]))
                    calls += 1
                last_thumb = th
            seq.append((i / fps, last_txt))
            i += 1
    finally:
        p.stdout.close(); p.wait()
        shutil.rmtree(tmpdir, ignore_errors=True)
    if not seq:
        return None
    cards = []                                     # (start, end, text)
    for t, txt in seq:
        n = _norm(txt)
        if not n:
            if cards and cards[-1][1] is None:
                cards[-1][1] = t
            continue
        if cards and cards[-1][1] is None and difflib.SequenceMatcher(None, _norm(cards[-1][2]), n).ratio() >= 0.6:
            continue
        if cards and cards[-1][1] is None:
            cards[-1][1] = t
        cards.append([t, None, txt])
    if cards and cards[-1][1] is None:
        cards[-1][1] = seq[-1][0] + 1.0 / fps
    dur = len(seq) / float(fps)
    if not cards:
        return {"dense_note": "no caption text read in the band at %.0f fps" % fps}
    lens = [c[1] - c[0] for c in cards]
    return {"words_per_card": rnd(pct([len(c[2].split()) for c in cards], 50), 1),
            "changes_per_10s": rnd(len(cards) / dur * 10, 2),
            "card_seconds_median": rnd(pct(lens, 50), 2),
            "cards": len(cards), "dense_ocr_reads": calls,
            "dense_how": "caption band %.2f-%.2f of the height, %d fps, OCR when the band changed (%d reads)" % (
                y0 / float(h), y1 / float(h), fps, calls),
            "examples": [c[2] for c in cards[:12]]}


def captions_summary(per, step, use_ocr):
    n = len(per)
    res = {"how": ("OCR: tesseract (psm 11) on up to %d samples, on the frame and on a white-text mask; words with "
                   "confidence >= 70 and at least 1.5%% of frame height, grouped into lines" % OCR_MAX) if use_ocr else
           "pixel heuristic: rows dense with strong short horizontal edges, 1.5-20% of frame height. It also fires on "
           "fine texture, so read it with the sheets", "method": "ocr" if use_ocr else "heuristic"}
    if use_ocr:
        sams = [p for p in per if "ocr" in p]
        withtxt = [p for p in sams if p["ocr"]]
        res["present_share"] = rnd(len(withtxt) / float(max(1, len(sams))))
        lines = [ln for p in withtxt for ln in p["ocr"]]
        if lines:
            # the caption band = the screen height where most words sit (0.04 bins). Text elsewhere (labels, counters,
            # signs in the picture) is counted apart as other_text_share and is not a caption card.
            hist = {}
            for ln in lines:
                b = int(ln["yc"] / 0.04)
                hist[b] = hist.get(b, 0) + len(ln["words"])
            yb = (max(hist, key=hist.get) + 0.5) * 0.04

            def incap(ln):
                return abs(ln["yc"] - yb) <= 0.07
            res["other_text_share"] = rnd(sum(1 for p in withtxt if any(not incap(l) for l in p["ocr"])) / float(max(1, len(sams))))
            for p in sams:
                p["ocr"] = [l for l in p["ocr"] if incap(l)]
            withtxt = [p for p in sams if p["ocr"]]
            res["present_share"] = rnd(len(withtxt) / float(max(1, len(sams))))
            lines = [ln for p in withtxt for ln in p["ocr"]]
        if lines:
            res["y_centre"] = rnd(pct([ln["yc"] for ln in lines], 50))
            res["height_share"] = rnd(pct([ln["h"] for ln in lines], 50), 4)
            cards = []
            for p in withtxt:
                txt = " / ".join(ln["text"] for ln in sorted(p["ocr"], key=lambda o: o["yc"]))
                cards.append((p["t"], txt, sum(len(ln["words"]) for ln in p["ocr"])))
            res["words_per_card"] = rnd(pct([c[2] for c in cards], 50), 1)
            res["lines_per_card"] = rnd(pct([len(p["ocr"]) for p in withtxt], 50), 1)
            changes = sum(1 for i in range(1, len(cards)) if cards[i][1] != cards[i - 1][1])
            span = (len(sams) * step * max(1, int(round(len(per) / max(1, len(sams)))))) or 1
            res["changes_per_10s"] = rnd(changes / span * 10, 2)
            res["examples"] = [c[1] for c in cards[:8]]
            res["note_changes"] = "counted between OCR samples, so faster changes than the sampling are undercounted"
    else:
        hit = [p for p in per if p["bands"]]
        res["present_share"] = rnd(len(hit) / float(max(1, n)))
        bs = [b for p in hit for b in p["bands"]]
        if bs:
            res["y_centre"] = rnd(pct([(b[0] + b[1]) / 2 for b in bs], 50))
            res["height_share"] = rnd(pct([b[1] - b[0] for b in bs], 50), 4)
    return res


# ------------------------------------------------------------------ pooling several references
def pool(results):
    """one set of numbers for several references: shot lengths are pooled shot by shot, the rest is a
    duration-weighted mean, with the spread across videos kept for tolerances."""
    vids = [r for r in results if r["kind"] != "stills"]
    out = {"how": "shot lengths and camera kinds pooled shot by shot over all videos; other numbers are duration-weighted "
                  "means of the per-video values; *_spread = standard deviation across videos (0 with one video)",
           "videos": len(results)}
    if vids:
        lens = np.array([l for r in vids for l in r["pacing"]["shot_lengths_s"]])
        dur = sum(r["format"]["duration_s"] for r in vids)
        cuts = sum(r["pacing"]["shots"] - 1 for r in vids)
        firsts = [r["pacing"]["first_cut_s"] for r in vids if r["pacing"]["first_cut_s"] is not None]
        out["pacing"] = {"shots": int(len(lens)), "cuts_per_10s": rnd(cuts / dur * 10, 2), "shot_median_s": rnd(pct(lens, 50), 2),
                         "shot_p10_s": rnd(pct(lens, 10), 2), "shot_p90_s": rnd(pct(lens, 90), 2),
                         "first_cut_s": rnd(pct(firsts, 50), 2) if firsts else None,
                         "shot_median_s_spread": spread(vids, "pacing", "shot_median_s"),
                         "cuts_per_10s_spread": spread(vids, "pacing", "cuts_per_10s"),
                         "soft_share": rnd(sum(r["pacing"].get("soft_transitions", 0) for r in vids) / float(max(1, cuts)))}
        cams = [s["camera"] for r in vids for s in r["shots"] if s["camera"]]
        if cams:
            kinds = {}
            for c in cams:
                kinds[c["kind"]] = kinds.get(c["kind"], 0) + 1
            out["camera"] = {"shots_measured": len(cams),
                             "kind_share": {k: rnd(v / float(len(cams))) for k, v in sorted(kinds.items())},
                             "locked_share": rnd(kinds.get("locked", 0) / float(len(cams))),
                             "fast_then_settle_share": rnd(kinds.get("fast-then-settle", 0) / float(len(cams))),
                             "speed_median": rnd(pct([c["speed_median"] for c in cams], 50)),
                             "speed_peak_median": rnd(pct([c["speed_peak"] for c in cams], 50)),
                             "front_share_median": rnd(pct([c["front_share"] for c in cams], 50)),
                             "shake_median_w": rnd(pct([c["shake_w"] for c in cams], 50), 4),
                             "zoom_in_share": rnd(sum(1 for c in cams if c["zoom_total"] > 0.05) / float(len(cams))),
                             "zoom_out_share": rnd(sum(1 for c in cams if c["zoom_total"] < -0.05) / float(len(cams)))}
        out["motion_energy"] = {"median": wmean(vids, "motion_energy", "median", 4)}
        fm = vids[0]["format"]
        out["format"] = {"aspect_w_over_h": fm["aspect_w_over_h"], "fps": fm["fps"],
                         "duration_s_median": rnd(pct([r["format"]["duration_s"] for r in vids], 50), 1)}
    for grp, keys in (("colour", ("L_mean", "L_p5", "L_p95", "contrast_L_std", "chroma_mean", "warmth", "coloured_share",
                                  "black_share", "white_share", "centre_minus_border_L", "centre_minus_border_chroma")),
                      ("focus", ("centre_border_sharpness", "blurred_share", "edge_energy")),
                      ("detail", ("edge_density", "gradient_entropy", "flat_share", "segments", "colours", "moving_share")),
                      ("captions", ("present_share", "y_centre", "height_share", "words_per_card", "changes_per_10s")),
                      ("audio", ("lufs_integrated", "words_per_s", "pause_median_s", "pauses_per_10s", "silent_share",
                                 "onsets_per_10s_guess", "bed_level_db_under_voice"))):
        g = {}
        for k in keys:
            v = wmean(results, grp, k, 4)
            if v is not None:
                g[k] = v
                sp = spread(results, grp, k)
                if sp is not None and len(results) > 1:
                    g[k + "_spread"] = sp
        if g:
            out[grp] = g
    # pooled palette: re-cluster the per-video palettes weighted by share and duration
    pts, wts = [], []
    for r in results:
        d = r["format"].get("duration_s") or 1.0
        for p in r["colour"]["palette"]:
            pts.append(p["lab"]); wts.append(p["share"] * d)
    if pts:
        P = np.array(pts, float); Wt = np.array(wts, float)
        k = min(6, len(P))
        rep = np.repeat(P, np.maximum(1, np.round(Wt / Wt.sum() * 600).astype(int)), axis=0)
        C, share = kmeans(rep, k)
        order = np.argsort(-share)
        out.setdefault("colour", {})["palette"] = [{"hex": lab_to_hex(C[j]), "share": rnd(share[j]), "lab": rnd(list(C[j]), 1)}
                                                   for j in order]
    return out


def _get(r, grp, k):
    v = r.get(grp, {}).get(k) if isinstance(r.get(grp), dict) else None
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def wmean(results, grp, k, n=3):
    vals = [(_get(r, grp, k), r["format"].get("duration_s") or 1.0) for r in results]
    vals = [(v, w) for v, w in vals if v is not None]
    if not vals:
        return None
    return rnd(sum(v * w for v, w in vals) / sum(w for _, w in vals), n)


def spread(results, grp, k):
    """spread across reference videos: standard deviation for 2 videos; from 3 on, the median absolute deviation
    x 1.4826 (the same scale for normal data, but one odd video, e.g. a single 37 s continuous shot among 2 s
    shots, does not blow the tolerance up)"""
    vals = [_get(r, grp, k) for r in results]
    vals = [v for v in vals if v is not None]
    if len(vals) < 2:
        return None
    if len(vals) == 2:
        return rnd(float(np.std(vals)), 4)
    med = float(np.median(vals))
    return rnd(1.4826 * float(np.median([abs(v - med) for v in vals])), 4)
