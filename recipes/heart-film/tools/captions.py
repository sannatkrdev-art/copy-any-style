#!/usr/bin/env python3
"""Two-word captions from the word timestamps -> one `--caption "TEXT@from-to"` argument per line (frames, 30 fps),
for <skill>/scripts/cine3d.sh encode. A pair that would be wider than the frame is shown one word at a time."""
import json, os, re, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = json.load(open(os.path.join(HERE, "voice", "timing.json")))
FPS, MAXC = 30, 13
out = []
for ln in T["lines"]:
    ws = [(re.sub(r"[.,]", "", w["w"]).upper(), w["start"], w["end"]) for w in ln["words"]]
    chunks, i = [], 0
    while i < len(ws):
        if i + 1 < len(ws) and len(ws[i][0]) + len(ws[i + 1][0]) + 1 <= MAXC and not ln["words"][i]["w"].endswith((".", ",", "?")):
            chunks.append((ws[i][0] + " " + ws[i + 1][0], ws[i][1], ws[i + 1][2])); i += 2
        else:
            chunks.append((ws[i][0], ws[i][1], ws[i][2])); i += 1
    for k, (txt, a, b) in enumerate(chunks):
        end = min(chunks[k + 1][1], b + 0.22) if k + 1 < len(chunks) else b + 0.18
        out.append((txt, int(round(a * FPS)) + 1, int(round(end * FPS))))
for k in range(len(out) - 1):                       # never two captions on one frame
    if out[k][2] >= out[k + 1][1]: out[k] = (out[k][0], out[k][1], out[k + 1][1] - 1)
for txt, a, b in out: print("%s@%d-%d" % (txt, a, max(a, b)))
