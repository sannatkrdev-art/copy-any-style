#!/usr/bin/env python3
"""xfade.py: turn hard cuts into soft transitions (crossfade or a whip-blur dissolve), for styles whose profile
measured a high pacing.soft_share (the studied 3D Shorts: 76-100 % soft).

  xfade.py in.mp4 out.mp4 --shots out/seq/shots.txt [--d 0.3] [--kind fade|whip] [--fps 30]
  xfade.py in.mp4 out.mp4 --shots out/seq/shots.txt --inplace     keep the length: a horizontal whip blur that
                                                                  peaks on the cut (narrated films stay in sync)

Each transition overlaps the two shots by --d seconds, so the film gets shorter by d per cut; re-time captions
afterwards (burn them on the output with film.sh encode-style drawtext, or build the caption list on output time).
'whip' adds a horizontal motion blur across the overlap (ffmpeg xfade 'hblur'), the nearest cheap stand-in for a
camera whip between two pictures. Video only; mux sound after.
"""
import argparse, subprocess, sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inp"); ap.add_argument("out"); ap.add_argument("--shots", required=True)
    ap.add_argument("--d", type=float, default=0.3); ap.add_argument("--kind", choices=("fade", "whip"), default="fade")
    ap.add_argument("--fps", type=float, default=30.0)
    ap.add_argument("--inplace", action="store_true")
    a = ap.parse_args()
    shots = []
    for ln in open(a.shots):
        p = ln.split()
        if p and p[0] == "SHOT":
            shots.append((int(p[3]), int(p[4])))
    if len(shots) < 2:
        raise SystemExit("need at least two shots")
    if a.inplace:
        # keep the length: each shot is held on its last frame for d seconds (tpad clone) and the next shot fades in
        # over that hold with a horizontal blur (xfade hblur), so every later shot starts on its original frame
        fc = []
        for i, (f0, f1) in enumerate(shots):
            pad = (",tpad=stop_mode=clone:stop_duration=%.3f" % a.d) if i + 1 < len(shots) else ""
            fc.append("[0:v]trim=start_frame=%d:end_frame=%d,setpts=PTS-STARTPTS%s[s%d]" % (f0 - 1, f1, pad, i))
        cur, length = "s0", (shots[0][1] - shots[0][0] + 1) / a.fps + a.d
        for i in range(1, len(shots)):
            off = length - a.d
            fc.append("[%s][s%d]xfade=transition=hblur:duration=%.3f:offset=%.3f[x%d]" % (cur, i, a.d, off, i))
            cur = "x%d" % i
            length = off + (shots[i][1] - shots[i][0] + 1) / a.fps + (a.d if i + 1 < len(shots) else 0.0)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", a.inp, "-filter_complex", ";".join(fc), "-map", "[%s]" % cur,
                        "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", a.out], check=True)
        print("wrote %s: %d soft transitions of %.2f s, length kept (%.2f s)" % (a.out, len(shots) - 1, a.d, length))
        return
    parts, fc = [], []
    for i, (f0, f1) in enumerate(shots):
        fc.append("[0:v]trim=start_frame=%d:end_frame=%d,setpts=PTS-STARTPTS[s%d]" % (f0 - 1, f1, i))
    trans = "fade" if a.kind == "fade" else "hblur"
    cur, length = "s0", (shots[0][1] - shots[0][0] + 1) / a.fps
    for i in range(1, len(shots)):
        off = length - a.d
        fc.append("[%s][s%d]xfade=transition=%s:duration=%.3f:offset=%.3f[x%d]" % (cur, i, trans, a.d, off, i))
        cur = "x%d" % i
        length = off + (shots[i][1] - shots[i][0] + 1) / a.fps
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", a.inp, "-filter_complex", ";".join(fc), "-map", "[%s]" % cur,
           "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", a.out]
    subprocess.run(cmd, check=True)
    print("wrote %s: %d shots, %d soft transitions of %.2f s, %.2f s long" % (a.out, len(shots), len(shots) - 1, a.d, length))


if __name__ == "__main__":
    main()
