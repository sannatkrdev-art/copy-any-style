#!/usr/bin/env python3
"""Sound for the film, all synthesised here (no downloads, no music): narration on top, footsteps on the frames where
film.py found a foot landing (out/anim/steps_sNN.json, written whenever a shot is built), soft forest / open-field
air, short whooshes on the cuts and on the fastest camera moves.
  python3 tools/mix_audio.py    (a python with numpy and soundfile)      -> out/audio.wav (48 kHz stereo)
"""
import json, math, os, glob
import numpy as np, soundfile as sf
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SR, FPS = 48000, 30
voice, sr = sf.read(os.path.join(HERE, "voice", "voice_final.wav")); assert sr == SR
if voice.ndim > 1: voice = voice.mean(axis=1)
shots = []
for ln in open(os.path.join(HERE, "out", "anim", "shots.txt")):
    p = ln.split(); shots.append(dict(name=p[1], set=p[2], f0=int(p[3]), f1=int(p[4])))
N = int(shots[-1]["f1"] / FPS * SR) + 1
rng = np.random.default_rng(11)

def onepole_lp(x, fc):
    a = math.exp(-2 * math.pi * fc / SR); y = np.empty_like(x); z = 0.0
    for i in range(len(x)): z = (1 - a) * x[i] + a * z; y[i] = z
    return y
def bandpass(x, f_lo, f_hi): return onepole_lp(x, f_hi) - onepole_lp(x, f_lo)
def whoosh(dur, f_a, f_b, q=1.6):
    n = int(dur * SR); x = rng.standard_normal(n); y = np.zeros(n); lo = bp = 0.0
    for i in range(n):
        u = i / n; fc = f_a * (f_b / f_a) ** u; f = 2 * math.sin(math.pi * fc / SR)
        hi = x[i] - lo - bp / q; bp += f * hi; lo += f * bp; y[i] = bp
    u = np.linspace(0, 1, n); y *= np.sin(np.pi * u ** 0.6) ** 2
    return y / (np.abs(y).max() + 1e-9)
def step(kind, heavy=1.0):
    """one footfall: a low heel thud, then a short crunch (forest litter) or a soft swish (grass)"""
    n = int(0.16 * SR); t = np.arange(n) / SR
    thud = np.sin(2 * np.pi * (70 + 50 * np.exp(-t * 40)) * t) * np.exp(-t / 0.028) * np.minimum(1, t / 0.002)
    nz = rng.standard_normal(n)
    if kind == "forest":
        cr = bandpass(nz, 900, 5200) * np.exp(-np.maximum(0, t - 0.012) / 0.030) * np.minimum(1, t / 0.006)
        cr *= 0.6 + 0.4 * (rng.random(n) > 0.55)                      # grainy: twigs and needles
        y = 0.75 * thud * heavy + 0.55 * cr
    else:
        sw = bandpass(nz, 1500, 7000) * np.exp(-np.maximum(0, t - 0.02) / 0.045) * np.minimum(1, t / 0.015)
        y = 0.55 * thud * heavy + 0.40 * sw
    return y / (np.abs(y).max() + 1e-9)
L = np.zeros(N); R = np.zeros(N)
def add(y, t, gain, pan=0.0):
    i = int(t * SR)
    if i >= N: return
    if i < 0: y = y[-i:]; i = 0
    y = y[:N - i]
    L[i:i + len(y)] += y * gain * (1 - 0.5 * max(0, pan)); R[i:i + len(y)] += y * gain * (1 - 0.5 * max(0, -pan))

# air: wind in needles (forest, darker and closer when overcast) / open air (field). Slow swells, different left and right.
t_all = np.arange(N) / SR
def air(seed, lo, hi, rate):
    r = np.random.default_rng(seed); x = bandpass(r.standard_normal(N), lo, hi)
    sw = 0.6 + 0.25 * np.sin(2 * np.pi * rate * t_all + seed) + 0.15 * np.sin(2 * np.pi * rate * 2.7 * t_all + 2 * seed)
    return x / (np.abs(x).max() + 1e-9) * sw
forest_L, forest_R = air(1, 180, 1400, 0.11), air(2, 180, 1400, 0.09)
field_L, field_R = air(3, 300, 2600, 0.07), air(4, 300, 2600, 0.06)
env_f = np.zeros(N); env_o = np.zeros(N)
for s in shots:
    a = int((s["f0"] - 1) / FPS * SR); b = min(N, int(s["f1"] / FPS * SR))
    (env_f if s["set"] == "forest" else env_o)[a:b] = 1.0
k = int(0.12 * SR); ker = np.hanning(2 * k); ker /= ker.sum()
env_f = np.convolve(env_f, ker, "same"); env_o = np.convolve(env_o, ker, "same")
L += 0.060 * forest_L * env_f + 0.045 * field_L * env_o; R += 0.060 * forest_R * env_f + 0.045 * field_R * env_o
# a few far bird chirps in the sunny forest shots only (sine chirps, very low)
def chirp(f0, f1, dur):
    n = int(dur * SR); t = np.arange(n) / SR; f = f0 + (f1 - f0) * (t / dur); return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * t / dur) ** 2
for s in shots:
    if s["name"] in ("s02", "s11", "s12"):
        t0 = (s["f0"] - 1) / FPS; T = (s["f1"] - s["f0"] + 1) / FPS
        for j in range(int(T * 1.6)):
            tt = t0 + rng.uniform(0.1, T - 0.3); f0 = rng.uniform(3200, 4600)
            for q in range(int(rng.integers(2, 4))): add(chirp(f0, f0 * rng.uniform(1.1, 1.35), 0.07), tt + q * 0.11, 0.022, pan=rng.uniform(-0.8, 0.8))
# footsteps
nsteps = 0
for s in shots:
    p = os.path.join(HERE, "out", "anim", "steps_%s.json" % s["name"])
    if not os.path.exists(p): print("no step file for", s["name"]); continue
    close = {"s02": 0.30, "s07": 0.26, "s09": 0.30, "s03": 0.18, "s04": 0.20, "s01": 0.20, "s11": 0.16, "s12": 0.20}.get(s["name"], 0.12)
    for f, sd in json.load(open(p))["steps"]:
        add(step(s["set"], rng.uniform(0.85, 1.1)), (f - 1) / FPS - 0.012, close * rng.uniform(0.85, 1.1), pan=(-0.25 if sd == "L" else 0.25)); nsteps += 1
# whooshes: one on every cut, bigger ones on the designed fast moves
for k_, s in enumerate(shots):
    t0 = (s["f0"] - 1) / FPS; T = (s["f1"] - s["f0"] + 1) / FPS
    if k_: add(whoosh(0.32, 500, 2400), t0 - 0.10, 0.075, pan=(-0.6 if k_ % 2 else 0.6))
    if s["name"] == "s01": add(whoosh(0.40, 400, 2000), 0.0, 0.07); add(whoosh(1.05, 260, 1500, 1.2), 0.85, 0.11)     # whip in, then the boom up
    if s["name"] == "s02": add(whoosh(0.45, 600, 2800), t0 + 0.80, 0.09)                                                # feet -> profile
    if s["name"] == "s07": add(whoosh(0.45, 600, 2800), t0 + 0.70, 0.09)
    if s["name"] == "s08": add(whoosh(1.7, 220, 1700, 1.2), t0 + 0.25, 0.12)                                            # crane up into the map
    if s["name"] == "s11": add(whoosh(0.6, 1800, 400, 1.2), t0, 0.08)                                                   # crane down
sfx = np.stack([L, R], axis=1)
v = np.zeros(N); v[:min(N, len(voice))] = voice[:N]
v = v / (np.abs(v).max() + 1e-9) * 0.89
mix = sfx + v[:, None]
pk = np.abs(mix).max()
if pk > 0.98: mix *= 0.98 / pk
sf.write(os.path.join(HERE, "out", "audio.wav"), mix, SR, subtype="PCM_16")
def rms(x): return 20 * math.log10(np.sqrt((x ** 2).mean()) + 1e-9)
print("audio: %.2f s, %d footsteps, voice rms %.1f dB, effects rms %.1f dB, peak %.2f" % (N / SR, nsteps, rms(v), rms(sfx), np.abs(mix).max()))
