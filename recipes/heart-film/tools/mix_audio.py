#!/usr/bin/env python3
"""Sound for the film, all synthesised here (no downloads): narration on top, short whooshes on the cuts and the
fastest camera moves, a soft lub-dub under the heart shots. Reads voice/voice_final.wav + voice/timing.json + the
shot table (out/anim/shots.txt, written by `film.py -- shots`). Writes out/audio.wav (48 kHz stereo).
  python3 tools/mix_audio.py    (a python with numpy and soundfile)
"""
import json, math, os, sys
import numpy as np, soundfile as sf
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SR, FPS, BPM = 48000, 30, 70.0
voice, sr = sf.read(os.path.join(HERE, "voice", "voice_final.wav")); assert sr == SR
if voice.ndim > 1: voice = voice.mean(axis=1)
shots = []
for ln in open(os.path.join(HERE, "out", "anim", "shots.txt")):
    p = ln.split(); shots.append(dict(name=p[1], set=p[2], f0=int(p[3]), f1=int(p[4])))
N = int(shots[-1]["f1"] / FPS * SR) + 1
rng = np.random.default_rng(7)

def whoosh(dur, f_a, f_b, q=1.6):
    """noise through a sweeping band-pass (state-variable filter), swell-and-fade envelope"""
    n = int(dur * SR); x = rng.standard_normal(n); y = np.zeros(n); lo = bp = 0.0
    for i in range(n):
        u = i / n; fc = f_a * (f_b / f_a) ** u; f = 2 * math.sin(math.pi * fc / SR)
        hi = x[i] - lo - bp / q; bp += f * hi; lo += f * bp; y[i] = bp
    u = np.linspace(0, 1, n); env = np.sin(np.pi * u ** 0.6) ** 2
    y *= env; return y / (np.abs(y).max() + 1e-9)

def thump(f0, dur, click=0.0):
    n = int(dur * SR); t = np.arange(n) / SR
    f = f0 * np.exp(-t * 9.0) + f0 * 0.55
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / (dur * 0.28)) * np.minimum(1.0, t / 0.004)
    return y

L = np.zeros(N); R = np.zeros(N)
def add(y, t, gain, pan=0.0):
    i = int(t * SR)
    if i >= N or i < 0: return
    y = y[:N - i]
    L[i:i + len(y)] += y * gain * (1 - 0.5 * max(0, pan)); R[i:i + len(y)] += y * gain * (1 - 0.5 * max(0, -pan))

# whooshes: one on every cut (leading the cut a little), bigger ones on the designed crash moves
for k, s in enumerate(shots):
    t0 = (s["f0"] - 1) / FPS; T = (s["f1"] - s["f0"] + 1) / FPS
    if k: add(whoosh(0.34, 500, 2600), t0 - 0.10, 0.085, pan=(-0.6 if k % 2 else 0.6))
    if s["name"] == "s01":
        add(whoosh(0.40, 400, 2200), 0.0, 0.08); add(whoosh(0.42, 700, 3200), 1.00, 0.10)          # whip to legs, whip up to chest
    if s["name"] == "s03": add(whoosh(1.15, 220, 1800, 1.2), t0 + 0.30 * T - 0.05, 0.14)             # the dive
    if s["name"] == "s11": add(whoosh(1.5, 300, 1500, 1.2), t0 + 0.36 * T, 0.08)                     # ride down the artery
    if s["name"] == "s12": add(whoosh(0.9, 1800, 350, 1.2), t0, 0.10)                                # rush into the vessel, slowing
# heartbeat under the shots where a heart is beating in frame
lub, dub = thump(62, 0.20), thump(82, 0.15)
beat_T = 60.0 / BPM
for s in shots:
    if s["name"] not in ("s01", "s02", "s03", "s05", "s10", "s11", "s13", "s14", "s15", "s16"): continue
    t0 = (s["f0"] - 1) / FPS; t1 = s["f1"] / FPS
    if s["name"] == "s01": t0 = 1.45                              # only once the torso has turned to glass
    g = 0.30 if s["name"] in ("s05", "s13", "s15", "s03") else 0.22
    if s["name"] == "s13":                                         # slow motion: one let-go, then quiet
        add(dub, t0 + (0.46 - 0.31) / 0.36, 0.26); continue
    n = int(t0 / beat_T) - 1
    while n * beat_T < t1:
        for ph, y, gg in ((0.10, lub, 1.0), (0.46, dub, 0.7)):
            t = (n + ph) * beat_T
            if t0 <= t <= t1 - 0.12: add(y, t, g * gg)
        n += 1
sfx = np.stack([L, R], axis=1)
v = np.zeros(N); v[:min(N, len(voice))] = voice[:N]
v = v / (np.abs(v).max() + 1e-9) * 0.89
mix = sfx + v[:, None]
pk = np.abs(mix).max()
if pk > 0.98: mix *= 0.98 / pk
sf.write(os.path.join(HERE, "out", "audio.wav"), mix, SR, subtype="PCM_16")
def rms(x): return 20 * math.log10(np.sqrt((x ** 2).mean()) + 1e-9)
print("audio: %.2f s, voice rms %.1f dB, effects rms %.1f dB, peak %.2f" % (N / SR, rms(v), rms(sfx), np.abs(mix).max()))
