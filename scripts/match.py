#!/usr/bin/env python3
"""match.py: rank every proven recipe (Blender recipes and the toonshorts styles) against a studied style.

  match.py styles/<name>/profile.json --dim 3d|2d --chars realistic|sticker|drawn|simple|none
           [--line ink|none] [--surface render|painted|vector|paper|clay|pencil|text|pixel] [--top 2]

Step 1 is the eye: look at the reference sheets and say what kind of picture it is (--dim, --chars, --line,
--surface). Recipes of another kind get a large penalty, because no amount of number tuning turns a vector style into
a path-traced one. Step 2 is the numbers: the recipe's own measured profile (recipes/index.json, measured from our
finished outputs) is compared with the reference on colour, detail, pacing and camera, trait by trait.
Prints the ranking, the top picks with the reasons, the list of things to change (largest differences first), and a
confidence. Low confidence (score above 1.6 or a kind mismatch) means: no recipe is close; use the nearest route kit
and say so to the user.
"""
import argparse, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import profile_spec as PS

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYS = ["colour.palette", "colour.L_mean", "colour.contrast_L_std", "colour.chroma_mean", "colour.warmth",
        "detail.gradient_entropy", "detail.segments", "detail.flat_share", "pacing.shot_median_s", "pacing.cuts_per_10s",
        "pacing.soft_share", "camera.speed_median", "camera.front_share_median", "camera.locked_share",
        "focus.centre_border_sharpness"]
ADAPT = {"colour": "palette and light mood", "detail": "set dressing / texture / layers", "pacing": "shot lengths and transitions",
         "camera": "camera moves", "focus": "depth of field"}


def as_meas(recipe_profile):
    m = {}
    for k, t in recipe_profile.get("targets", {}).items():
        g, kk = k.split(".", 1)
        m.setdefault(g, {})[kk] = t["value"]
    return m


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("profile")
    ap.add_argument("--dim", choices=("3d", "2d"))
    ap.add_argument("--chars", choices=("realistic", "sticker", "drawn", "simple", "none"))
    ap.add_argument("--line", choices=("ink", "none"))
    ap.add_argument("--surface")
    ap.add_argument("--top", type=int, default=2)
    a = ap.parse_args()
    ref = json.load(open(a.profile))
    index = json.load(open(os.path.join(SKILL, "recipes", "index.json")))
    want = {"dim": a.dim, "chars": a.chars, "line": a.line, "surface": a.surface}
    rows = []
    for r in index["recipes"]:
        tags = r["tags"]
        kind_pen, kind_miss = 0.0, []
        for k, v in want.items():
            if v and tags.get(k) and v not in str(tags[k]).split("|"):
                kind_pen += {"dim": 3.0, "chars": 1.5, "line": 0.8, "surface": 1.0}[k]
                kind_miss.append("%s %s vs %s" % (k, tags[k], v))
        rp = os.path.join(SKILL, "recipes", r["profile"]) if r.get("profile") else None
        if rp and os.path.exists(rp):
            prof = json.load(open(rp))
            cmp = [x for x in PS.compare({"targets": {k: v for k, v in ref.get("targets", {}).items() if k in KEYS}},
                                         as_meas(prof), floors=False) if x[1] in KEYS and x[6] is not None]
            num = sum(min(x[6], 3.0) for x in cmp) / len(cmp) if cmp else 2.0
            close = [x for x in sorted(cmp, key=lambda x: x[6]) if x[6] <= 1.0][:4]
            far = sorted([x for x in cmp if x[6] > 1.0], key=lambda x: -x[6])
        else:
            num, close, far = 2.0, [], []
        rows.append({"r": r, "score": round(num + kind_pen, 2), "num": round(num, 2), "kind_miss": kind_miss,
                     "close": close, "far": far, "measured": bool(rp and os.path.exists(rp))})
    rows.sort(key=lambda x: x["score"])
    print("rank  score  numbers  recipe                      engine        kind mismatch")
    for i, x in enumerate(rows):
        print("%4d  %5.2f  %7.2f  %-27s %-13s %s%s" % (i + 1, x["score"], x["num"], x["r"]["name"], x["r"]["engine"],
                                                     ", ".join(x["kind_miss"]) or "-", "" if x["measured"] else "  (not measured)"))
    print()
    for x in rows[:a.top]:
        r = x["r"]
        print("== %s (%s, %s): score %.2f" % (r["name"], r["route"], r["engine"], x["score"]))
        print("   looks like: %s" % r["looks"])
        if x["close"]:
            print("   close on: " + "; ".join("%s (distance %.2f)" % (c[2], c[6]) for c in x["close"]))
        if x["far"]:
            print("   change (largest first):")
            for c in x["far"][:6]:
                g = c[1].split(".")[0]
                print("     - %s: recipe %s, reference %s -> adapt %s" % (c[2], _f(c[4]), _f(c[3]), ADAPT.get(g, g)))
        if x["kind_miss"]:
            print("   kind mismatch: " + ", ".join(x["kind_miss"]))
    best = rows[0]
    low = best["score"] > 1.6 or bool(best["kind_miss"])
    print()
    print("confidence: %s" % ("LOW: no proven recipe is close. Use the nearest route kit, flag the film as low "
                              "confidence, and tell the user what will be missing." if low else
                              "ok: start from %s and adapt it with the change list" % best["r"]["name"]))


def _f(v):
    if isinstance(v, list):
        return " ".join(p["hex"] for p in v[:4]) if v and isinstance(v[0], dict) else str(v)
    if isinstance(v, float):
        return "%.3g" % v
    return str(v)


if __name__ == "__main__":
    main()
