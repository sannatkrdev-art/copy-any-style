#!/usr/bin/env python3
"""check.py: measure your film with the same code as study.py and compare it with a style profile.

  check.py film.mp4 --profile styles/<name>/profile.json [--out report_dir] [--no-ocr] [--no-whisper]

Prints a table (trait, target, got, tolerance, distance, pass / near / miss) and a short summary, and writes
<film>.check.md and <film>.check.json next to the film (or into --out). distance = |got - target| / tolerance:
pass <= 1, near <= 2, miss > 2. The numbers say only that the statistics are similar; likeness needs an eye too.
"""
import argparse, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import measure as M
import profile_spec as PS


def fmt(v):
    if v is None:
        return "-"
    if isinstance(v, float):
        return ("%.3f" % v).rstrip("0").rstrip(".") if abs(v) < 100 else "%.1f" % v
    return str(v)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("film")
    ap.add_argument("--profile", required=True)
    ap.add_argument("--out")
    ap.add_argument("--no-ocr", action="store_true")
    ap.add_argument("--no-whisper", action="store_true")
    ap.add_argument("--measure", help="reuse a measure.json written by an earlier check (skips measuring)")
    a = ap.parse_args()
    prof = json.load(open(a.profile))
    if a.measure:
        meas = json.load(open(a.measure))
        meas = meas.get("measure", meas)          # a .check.json holds the measurements under "measure"
    else:
        meas = M.measure(a.film, ocr=not a.no_ocr, whisper=not a.no_whisper)
    rows = PS.compare(prof, meas)
    # a trait measured one way in the profile and another way now is not comparable
    pm = (prof.get("source", {}).get("methods") or {})
    notes = []
    if "captions" in pm and meas.get("captions", {}).get("method") not in (pm["captions"] or []):
        notes.append("captions were measured by %s in the profile and by %s now: caption rows are not comparable"
                     % ("/".join(pm["captions"]), meas["captions"]["method"]))
        rows = [r if r[0] != "captions" else r[:6] + (None, "not comparable") for r in rows]
    if pm.get("speech") == "faster-whisper" and not meas.get("audio", {}).get("words_per_s"):
        notes.append("voice speed was measured in the profile but cannot be measured here (no speech-to-text)")

    lines = []
    w = lines.append
    w("# Style check: %s" % os.path.basename(a.film))
    w("")
    w("Profile: `%s` (%s). %s" % (prof.get("name"), prof.get("in_the_style_of", ""), "Route %s." % prof["route"] if prof.get("route") else ""))
    w("Film: %.1f s, %sx%s, %s shots." % (meas["format"]["duration_s"] or 0, meas["format"]["width"], meas["format"]["height"],
                                          meas.get("pacing", {}).get("shots", "-")))
    w("")
    w("| trait | target | got | tolerance | distance | verdict |")
    w("|---|---|---|---|---|---|")
    cur = None
    for grp, key, label, tv, gv, tol, d, verdict in rows:
        if grp != cur:
            w("| **%s** | | | | | |" % PS.GROUP_NAMES.get(grp, grp)); cur = grp
        w("| %s | %s | %s | %s | %s | %s |" % (label, fmt(tv), fmt(gv), fmt(tol), fmt(d), verdict))
    scored = [r for r in rows if r[7] in ("pass", "near", "miss", "GATE MISS")]
    gates = [r for r in rows if r[1] in PS.GATES]
    gate_miss = [r for r in gates if r[7] == "GATE MISS"]
    n_pass = sum(1 for r in scored if r[7] == "pass"); n_near = sum(1 for r in scored if r[7] == "near")
    n_miss = sum(1 for r in scored if r[7] in ("miss", "GATE MISS"))
    groups = {}
    for r in scored:
        groups.setdefault(r[0], []).append(r[6])
    gscore = {g: sum(min(v, 3.0) for v in vs) / len(vs) for g, vs in groups.items()}
    w("")
    w("## Summary")
    w("")
    w("**Gates (detail and pace): %s.**" % ("NOT DONE: %d of %d gates missed" % (len(gate_miss), len(gates)) if gate_miss
                                          else "all %d passed" % len(gates) if gates else "no gate targets in this profile"))
    for r in gate_miss:
        w("- NOT DONE: %s is %s, target %s (tolerance %s). Fix: %s." % (r[2], fmt(r[4]), fmt(r[3]), fmt(r[5]), PS.GATES[r[1]][1]))
    if gate_miss:
        w("A film with a missed gate is not finished. Fix it and check again; do not stop because the rest is craft.")
    w("")
    w("%d traits compared: %d pass, %d near, %d miss." % (len(scored), n_pass, n_near, n_miss))
    if gscore:
        good = [PS.GROUP_NAMES.get(g, g) for g, s in sorted(gscore.items(), key=lambda x: x[1]) if s <= 1.0]
        bad = [PS.GROUP_NAMES.get(g, g) for g, s in sorted(gscore.items(), key=lambda x: -x[1]) if s > 2.0]
        if good:
            w("Closest groups: %s." % ", ".join(good))
        if bad:
            w("Furthest groups: %s." % ", ".join(bad))
    worst = sorted(scored, key=lambda r: -r[6])[:5]
    if worst and worst[0][6] > 1:
        w("Largest misses (fix these first, if they matter for the look):")
        for r in worst:
            if r[6] > 1:
                w("- %s: target %s, got %s (distance %s)" % (r[2], fmt(r[3]), fmt(r[4]), fmt(r[6])))
    w("")
    w("What this means: these are similar or different *statistics* (cut rhythm, camera speed, colour spread, "
      "caption position, loudness). A film can pass every row and still not look like the style, or miss rows and "
      "still feel right. Likeness also needs a human eye: compare the contact sheets side by side, and watch and "
      "listen to the film.")
    nm = sorted(set(meas.get("not_measured", []) + prof.get("not_measured", [])))
    nm += [("%s (target exists, nothing measured in this film)" % r[2]) for r in rows if r[7] == "not measured"]
    if nm or notes:
        w("")
        w("Not measured or not comparable:")
        for x in notes + nm:
            w("- " + x)
    txt = "\n".join(lines)
    print(txt)
    out = a.out or os.path.dirname(os.path.abspath(a.film))
    os.makedirs(out, exist_ok=True)
    base = os.path.join(out, os.path.splitext(os.path.basename(a.film))[0])
    with open(base + ".check.md", "w") as fh:
        fh.write(txt + "\n")
    with open(base + ".check.json", "w") as fh:
        json.dump({"profile": prof.get("name"), "rows": [dict(zip(("group", "key", "label", "target", "got", "tol", "distance",
                                                                  "verdict"), r)) for r in rows],
                   "pass": n_pass, "near": n_near, "miss": n_miss, "gates_missed": [r[1] for r in gate_miss],
                   "done": not gate_miss, "notes": notes, "measure": meas}, fh, indent=1)
    print("\nreport -> %s.check.md (and .check.json with the full measurements)" % base, file=sys.stderr)


if __name__ == "__main__":
    main()
