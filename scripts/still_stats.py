#!/usr/bin/env python3
"""still_stats.py: colour and light of test stills against the profile, before anything is animated.

  still_stats.py still1.png [still2.png ...] --profile styles/<name>/profile.json

Prints brightness (L*), shadows, highlights, contrast, colourfulness, warmth, centre-vs-border and the palette
distance, each next to its target, and an exposure hint for the EXPO variable. The same functions as study.py and
check.py, so a still that matches here is on the way to a film that matches there. A hint, not a rule: if the
still looks right to the eye and the number disagrees, trust the eye and say so.
"""
import argparse, json, math, os, subprocess, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import measure as M
import profile_spec as PS


def load(path):
    w, h = map(int, subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                                    "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip().split(","))
    if h >= w:
        tw, th = M.even(M.P2_LONG * w / h), M.P2_LONG
    else:
        tw, th = M.P2_LONG, M.even(M.P2_LONG * h / w)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", "scale=%d:%d:flags=area,format=rgb24" % (tw, th),
                          "-f", "rawvideo", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(th, tw, 3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stills", nargs="+"); ap.add_argument("--profile", required=True)
    a = ap.parse_args()
    prof = json.load(open(a.profile))
    tg = prof.get("targets", {})
    labs = [M.srgb_to_lab(load(p)) for p in a.stills]
    L = np.concatenate([l[..., 0].ravel() for l in labs])
    C = np.concatenate([np.hypot(l[..., 1], l[..., 2]).ravel() for l in labs])
    hue = np.concatenate([np.degrees(np.arctan2(l[..., 2], l[..., 1])).ravel() for l in labs])
    col = C > 15
    warm = (col & (hue > -30) & (hue < 100)).mean(); cool = (col & ((hue > 150) | (hue < -100))).mean()
    cb = []
    for l in labs:
        hh, ww = l.shape[:2]
        border = np.ones((hh, ww), bool); border[hh // 7:6 * hh // 7, ww // 7:6 * ww // 7] = False
        cb.append(l[hh // 4:3 * hh // 4, ww // 4:3 * ww // 4, 0].mean() - l[..., 0][border].mean())
    got = {"colour.L_mean": float(L.mean()), "colour.L_p5": float(np.percentile(L, 5)), "colour.L_p95": float(np.percentile(L, 95)),
           "colour.contrast_L_std": float(L.std()), "colour.chroma_mean": float(C.mean()),
           "colour.warmth": float((warm - cool) / (warm + cool + 1e-6)), "colour.centre_minus_border_L": float(np.mean(cb))}
    pix = np.concatenate([l.reshape(-1, 3)[np.random.default_rng(1).integers(l.shape[0] * l.shape[1], size=3000)] for l in labs])
    Cc, share = M.kmeans(pix.astype(np.float64), 6)
    pal = [{"hex": M.lab_to_hex(Cc[j]), "share": float(share[j]), "lab": list(Cc[j])} for j in np.argsort(-share)]
    print("%-34s %10s %10s %8s  %s" % ("trait", "target", "still", "dist", "verdict"))
    for key, v in got.items():
        t = tg.get(key)
        if not t:
            continue
        d = abs(v - t["value"]) / t["tol"]
        print("%-34s %10.2f %10.2f %8.2f  %s" % (t["label"][:34], t["value"], v, d, "pass" if d <= 1 else ("near" if d <= 2 else "miss")))
    if tg.get("colour.palette"):
        dE = PS.palette_distance(tg["colour.palette"]["value"], pal)
        print("%-34s %10s %10.1f %8.2f  %s" % ("palette distance (dE)", "0", dE, dE / tg["colour.palette"]["tol"],
                                               "pass" if dE <= tg["colour.palette"]["tol"] else "miss"))
        print("  target palette: " + " ".join(p["hex"] for p in tg["colour.palette"]["value"]))
        print("  still palette:  " + " ".join(p["hex"] for p in pal))
    if tg.get("colour.L_mean"):
        # L* ~ 116 Y^(1/3) - 16, so one stop (Y x2) moves (L+16) by 2^(1/3)
        stops = 3 * math.log2((tg["colour.L_mean"]["value"] + 16) / (got["colour.L_mean"] + 16))
        print("exposure hint: about %+.2f stops (EXPO += %.2f) to reach the target brightness" % (stops, stops))


if __name__ == "__main__":
    main()
