#!/usr/bin/env python3
"""captions.py: caption cards from the narration's word times, sized and placed by the style profile.

  captions.py voice/timing.json --profile profile.json [--fps 30] [--out captions.txt]

Writes one "TEXT@from-to" line per card (film frames, 1-based) for `film.sh encode --captions-file`, and prints the
matching encode options (--size and --y) from build.captions: words_per_card, height_share (letter height as a share
of the frame) and y_centre (0 top, 1 bottom). timing.json is either {"lines": [{"words": [{"w","start","end"}]}]}
(the format of scripts/word_times.py) or a flat list of such words. Plain Python, no extra packages.
"""
import argparse, json, re, sys


def load_words(path):
    d = json.load(open(path))
    lines = d["lines"] if isinstance(d, dict) and "lines" in d else [{"words": d if isinstance(d, list) else d.get("words", [])}]
    return [[(w.get("w") or w.get("word"), float(w["start"]), float(w["end"])) for w in ln["words"]] for ln in lines]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("timing"); ap.add_argument("--profile"); ap.add_argument("--fps", type=float, default=30)
    ap.add_argument("--out"); ap.add_argument("--case", choices=("upper", "lower", "as-is"))
    ap.add_argument("--width", type=int, default=720); ap.add_argument("--height", type=int, default=1280)
    a = ap.parse_args()
    cap = {}
    if a.profile:
        b = json.load(open(a.profile)).get("build", {})
        cap = b.get("captions", {}) or {}
        a.width, a.height = b.get("width", a.width), b.get("height", a.height)
        a.fps = b.get("fps", a.fps)
    per = max(1, int(round(cap.get("words_per_card") or 2)))
    size = int(round((cap.get("height_share") or 0.045) * a.height / 0.72))   # letter (cap) height ~ 0.72 em
    y = cap.get("y_centre") or 0.78
    case = a.case or cap.get("case") or "upper"
    if case not in ("upper", "lower"):
        case = "as-is"
    maxc = int(a.width * 0.92 / (size * 0.62))                                 # bold sans: ~0.62 em per character
    cards = []
    for ln in load_words(a.timing):
        ws = [(re.sub(r"[.,;:!?\"]+$", "", w), s, e, w.endswith((".", ",", "?", "!", ";", ":"))) for w, s, e in ln]
        i = 0
        while i < len(ws):
            group = [ws[i]]
            while (len(group) < per and i + len(group) < len(ws) and not group[-1][3]
                   and len(" ".join(g[0] for g in group + [ws[i + len(group)]])) <= maxc):
                group.append(ws[i + len(group)])
            txt = " ".join(g[0] for g in group)
            txt = txt.upper() if case == "upper" else (txt.lower() if case == "lower" else txt)
            cards.append([txt, group[0][1], group[-1][2]])
            i += len(group)
    out = []
    for k, (txt, s, e) in enumerate(cards):
        end = min(cards[k + 1][1], e + 0.22) if k + 1 < len(cards) else e + 0.3
        out.append([txt, int(round(s * a.fps)) + 1, int(round(end * a.fps))])
    for k in range(len(out) - 1):                       # never two cards on one frame
        if out[k][2] >= out[k + 1][1]:
            out[k][2] = out[k + 1][1] - 1
    text = "\n".join("%s@%d-%d" % (t, f0, max(f0, f1)) for t, f0, f1 in out)
    if a.out:
        open(a.out, "w").write(text + "\n")
    else:
        print(text)
    print("cards: %d, %d words per card, %d px letters, centre at %.2f of the height" % (len(out), per, size, y), file=sys.stderr)
    print("encode options: --size %d --y %.3f --caption-style %s" % (size, y, cap.get("style") or "outline"), file=sys.stderr)


if __name__ == "__main__":
    main()
