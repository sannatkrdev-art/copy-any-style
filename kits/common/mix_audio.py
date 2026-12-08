#!/usr/bin/env python3
"""mix_audio.py: sound for a film, all synthesised here (no downloads): the narration on top, short whooshes on the
cuts, an optional low drone bed, then loudness set to the profile's measured LUFS with ffmpeg loudnorm.

  mix_audio.py --shots out/seq/shots.txt --voice voice/voice.wav --profile profile.json --out out/audio.wav
               [--no-whoosh] [--bed 0.0..1.0] [--fps 30]

shots.txt is the output of `film.py -- shots` (film.sh render-all and animatic write it). Needs numpy and ffmpeg.
The model cannot hear: levels are measured and printed, but tone and timing must be checked by a person.
"""
import argparse, json, math, os, subprocess, sys, tempfile, wave
import numpy as np

SR = 48000


def read_audio(path):
    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                       capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32).astype(np.float64)


def write_wav(path, stereo):
    x = np.clip(stereo, -1, 1)
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((x * 32767).astype("<i2").tobytes())


def whoosh(rng, dur, f_a, f_b, q=1.6):
    """noise through a sweeping band-pass (state-variable filter), swell-and-fade envelope"""
    n = int(dur * SR); x = rng.standard_normal(n); y = np.zeros(n); lo = bp = 0.0
    for i in range(n):
        fc = f_a * (f_b / f_a) ** (i / n); f = 2 * math.sin(math.pi * fc / SR)
        hi = x[i] - lo - bp / q; bp += f * hi; lo += f * bp; y[i] = bp
    env = np.sin(np.pi * np.linspace(0, 1, n) ** 0.6) ** 2
    y *= env
    return y / (np.abs(y).max() + 1e-9)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", required=True); ap.add_argument("--voice"); ap.add_argument("--profile")
    ap.add_argument("--out", required=True); ap.add_argument("--fps", type=float, default=30)
    ap.add_argument("--no-whoosh", action="store_true"); ap.add_argument("--bed", type=float, default=0.0)
    a = ap.parse_args()
    shots = []
    for ln in open(a.shots):
        p = ln.split()
        if p and p[0] == "SHOT":
            shots.append(dict(name=p[1], set=p[2], f0=int(p[3]), f1=int(p[4])))
    N = int(shots[-1]["f1"] / a.fps * SR) + 1
    rng = np.random.default_rng(7)
    L = np.zeros(N); R = np.zeros(N)

    def add(y, t, gain, pan=0.0):
        i = int(t * SR)
        if i < 0 or i >= N:
            return
        y = y[:N - i]
        L[i:i + len(y)] += y * gain * (1 - 0.5 * max(0, pan)); R[i:i + len(y)] += y * gain * (1 - 0.5 * max(0, -pan))
    if not a.no_whoosh:
        for k, s in enumerate(shots[1:], 1):
            add(whoosh(rng, 0.34, 500, 2600), (s["f0"] - 1) / a.fps - 0.10, 0.085, pan=(-0.6 if k % 2 else 0.6))
    if a.bed > 0:
        t = np.arange(N) / SR
        bed = 0.5 * np.sin(2 * np.pi * 55 * t) + 0.3 * np.sin(2 * np.pi * 82.5 * t + 0.4) + 0.05 * rng.standard_normal(N)
        bed *= 0.5 + 0.5 * np.sin(2 * np.pi * t / 7.0) ** 2
        L += bed * 0.04 * a.bed; R += bed * 0.04 * a.bed
    v = np.zeros(N)
    if a.voice:
        vo = read_audio(a.voice)
        v[:min(N, len(vo))] = vo[:N]
        v = v / (np.abs(v).max() + 1e-9) * 0.89
    mix = np.stack([L + v, R + v], axis=1)
    pk = np.abs(mix).max()
    if pk > 0.98:
        mix *= 0.98 / pk
    lufs = -16.0
    if a.profile:
        lufs = (json.load(open(a.profile)).get("build", {}).get("voice", {}) or {}).get("lufs") or lufs
    tmp = tempfile.mktemp(suffix=".wav")
    write_wav(tmp, mix)
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", tmp, "-af", "loudnorm=I=%.1f:TP=-1.0:LRA=11" % lufs,
                    "-ar", str(SR), a.out], check=True)
    os.remove(tmp)

    def rms(x):
        return 20 * math.log10(np.sqrt((x ** 2).mean()) + 1e-9)
    print("audio: %.2f s, voice rms %.1f dB, effects rms %.1f dB, loudness set to %.1f LUFS -> %s"
          % (N / SR, rms(v), rms(L), lufs, a.out))


if __name__ == "__main__":
    main()
