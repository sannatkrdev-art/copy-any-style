"""profile_spec.py: which measured numbers become targets, how wide each target is, how study.py drafts
profile.json and how check.py scores a film against it. One table, so study and check never disagree."""
import datetime, json, math

SCHEMA = "copy-any-style-profile/1"

# key (group.metric in pooled measurements), label, unit, tolerance rule
#   ("abs", a)           tolerance = a
#   ("rel", r, floor)    tolerance = max(floor, r * |target|)
# the tolerance is also widened to 1.5x the spread across reference videos when that is larger.
TARGETS = [
    ("format.aspect_w_over_h", "aspect (width / height)", "", ("abs", 0.02)),
    ("pacing.shot_median_s", "median shot length", "s", ("rel", 0.25, 0.3)),
    ("pacing.shot_p10_s", "short shots (10th percentile)", "s", ("rel", 0.35, 0.25)),
    ("pacing.shot_p90_s", "long shots (90th percentile)", "s", ("rel", 0.35, 0.5)),
    ("pacing.cuts_per_10s", "cuts per 10 s", "", ("rel", 0.25, 0.5)),
    ("pacing.first_cut_s", "first cut", "s", ("rel", 0.5, 0.6)),
    ("pacing.soft_share", "share of shot changes that are soft (whip / push-through), not hard cuts", "", ("abs", 0.25)),
    ("camera.locked_share", "share of locked-off shots", "", ("abs", 0.15)),
    ("camera.fast_then_settle_share", "share of fast-then-settle moves", "", ("abs", 0.15)),
    ("camera.speed_median", "camera speed (median)", "w/s", ("rel", 0.5, 0.03)),
    ("camera.speed_peak_median", "camera peak speed", "w/s", ("rel", 0.5, 0.1)),
    ("camera.front_share_median", "share of a move done in its first quarter", "", ("abs", 0.1)),
    ("camera.shake_median_w", "handheld shake", "w", ("rel", 1.0, 0.0015)),
    ("camera.zoom_in_share", "share of push-ins", "", ("abs", 0.2)),
    ("motion_energy.median", "motion energy", "", ("rel", 0.5, 0.004)),
    ("colour.palette", "palette (weighted colour distance)", "dE", ("abs", 12.0)),
    ("colour.L_mean", "brightness L* (mean)", "", ("abs", 6.0)),
    ("colour.L_p5", "shadows L* (5th percentile)", "", ("abs", 6.0)),
    ("colour.L_p95", "highlights L* (95th percentile)", "", ("abs", 6.0)),
    ("colour.contrast_L_std", "contrast (L* spread)", "", ("abs", 4.0)),
    ("colour.chroma_mean", "colourfulness (chroma)", "", ("abs", 6.0)),
    ("colour.warmth", "warm vs cool", "", ("abs", 0.25)),
    ("colour.black_share", "near-black share", "", ("abs", 0.08)),
    ("colour.white_share", "near-white share", "", ("abs", 0.08)),
    ("colour.centre_minus_border_L", "centre brighter than border", "", ("abs", 6.0)),
    ("detail.gradient_entropy", "texture richness (gradient entropy)", "bits", ("rel", 0.2, 0.25)),
    ("detail.segments", "colour regions per frame", "", ("rel", 0.3, 40)),
    ("detail.flat_share", "empty flat area share", "", ("abs", 0.12)),
    ("detail.edge_density", "edge density", "", ("rel", 0.35, 0.015)),
    ("detail.moving_share", "secondary motion (moving area besides the camera)", "", ("rel", 0.6, 0.02)),
    ("focus.centre_border_sharpness", "sharp centre vs border (depth of field)", "x", ("rel", 0.4, 0.3)),
    ("focus.blurred_share", "blurred area share", "", ("abs", 0.12)),
    ("captions.present_share", "frames with captions", "", ("abs", 0.2)),
    ("captions.y_centre", "caption height on screen (0 top, 1 bottom)", "", ("abs", 0.05)),
    ("captions.height_share", "caption letter height / frame", "", ("rel", 0.3, 0.006)),
    ("captions.words_per_card", "words per caption card", "", ("abs", 1.0)),
    ("captions.changes_per_10s", "caption changes per 10 s", "", ("rel", 0.4, 1.0)),
    ("audio.lufs_integrated", "loudness", "LUFS", ("abs", 2.5)),
    ("audio.words_per_s", "voice speed", "words/s", ("abs", 0.4)),
    ("audio.pause_median_s", "pause length (median)", "s", ("abs", 0.12)),
    ("audio.silent_share", "silent share", "", ("abs", 0.1)),
]
# gate rows: a film that misses one of these is NOT DONE. direction: "min" = only too little fails, "max" = only too
# much fails, "both" = either side. Calibrated 2026-12-08 on six good films vs three rejected first-pass films
# (references/measurements.md, "Detail and pace gates").
GATES = {
    "detail.gradient_entropy": ("min", "add texture and set dressing: props, surface detail, background layers"),
    "detail.segments": ("min", "add more distinct things to the frame: props, background layers, foreground objects"),
    "detail.flat_share": ("max", "fill empty areas: ground clutter, background layers, foreground blur objects, gradients"),
    "detail.moving_share": ("min", "add secondary motion: particles, background characters, moving props, cloth, wind"),
    "pacing.shot_median_s": ("both", "cut shots to the profile's lengths (more shots, never longer ones)"),
    "pacing.cuts_per_10s": ("both", "change the number of shots to the profile's rate"),
    "camera.speed_median": ("both", "give every shot a designed move at the profile's speed"),
}
# quality floors used when a profile has no measured detail target (profiles studied before the detail metric
# existed, or a reference you could not keep). From the calibration: six good films scored entropy 1.37-2.85,
# segments 274-473, flat share 0.01-0.43; the rejected first-pass films 0.44-1.38, 75-269, 0.40-0.71.
FLOORS = {
    "detail.gradient_entropy": (1.3, 0.1, "texture richness floor (our good films)"),
    "detail.segments": (270.0, 20.0, "colour regions floor (our good films)"),
    "detail.flat_share": (0.43, 0.04, "empty area ceiling (our good films)"),
}
GROUP_NAMES = {"detail": "detail", "format": "format", "pacing": "pacing and cuts", "camera": "camera", "motion_energy": "motion",
               "colour": "colour and light", "focus": "focus", "captions": "captions", "audio": "sound and voice"}


def get(d, path):
    g, k = path.split(".", 1)
    v = d.get(g, {})
    v = v.get(k) if isinstance(v, dict) else None
    return v


def tolerance(rule, value, spread_):
    if rule[0] == "abs":
        t = rule[1]
    else:
        t = max(rule[2], rule[1] * abs(value))
    if spread_:
        t = max(t, 1.5 * spread_)
    return round(t, 4)


def draft_profile(name, pooled, results, methods):
    targets = {}
    for key, label, unit, rule in TARGETS:
        v = get(pooled, key)
        if v is None or (isinstance(v, list) and not v):
            continue
        sp = get(pooled, key + "_spread") if not isinstance(v, list) else None
        targets[key] = {"value": v, "tol": tolerance(rule, v if not isinstance(v, list) else 0, sp), "unit": unit, "label": label}
    pc = pooled.get("pacing", {}); cam = pooled.get("camera", {}); col = pooled.get("colour", {})
    cap = pooled.get("captions", {}); au = pooled.get("audio", {}); fm = pooled.get("format", {}); fo = pooled.get("focus", {})
    vertical = (fm.get("aspect_w_over_h") or 0.5625) < 1
    build = {
        "how": "numbers the kits read (kits/common/animstyle_bpy.py: Profile). Edit them by hand if the eye disagrees with "
               "the measurement, and say so in profile.md",
        # long side 1280, the short side from the measured aspect; at most 30 fps (60 fps doubles render time and
        # the checks compare seconds, not frames)
        "width": int(round(1280 * (fm.get("aspect_w_over_h") or 0.5625) / 2)) * 2 if vertical else 1280,
        "height": 1280 if vertical else int(round(1280 / (fm.get("aspect_w_over_h") or 1.7778) / 2)) * 2,
        "fps": min(30, int(round(fm.get("fps") or 30))),
        "shots": {"median_s": pc.get("shot_median_s"), "p10_s": pc.get("shot_p10_s"), "p90_s": pc.get("shot_p90_s"),
                  "first_cut_s": pc.get("first_cut_s"), "soft_share": pc.get("soft_share")},
        "camera": {"locked_share": cam.get("locked_share"), "fast_then_settle_share": cam.get("fast_then_settle_share"),
                   "front_share": cam.get("front_share_median"), "speed_w_per_s": cam.get("speed_median"),
                   "peak_w_per_s": cam.get("speed_peak_median"), "shake_w": cam.get("shake_median_w"),
                   "zoom_in_share": cam.get("zoom_in_share"), "zoom_out_share": cam.get("zoom_out_share")},
        "palette": [p["hex"] for p in col.get("palette", [])],
        "palette_shares": [p["share"] for p in col.get("palette", [])],
        "exposure": {"L_mean": col.get("L_mean"), "L_p5": col.get("L_p5"), "L_p95": col.get("L_p95"),
                     "contrast_L_std": col.get("contrast_L_std"), "chroma_mean": col.get("chroma_mean"), "warmth": col.get("warmth")},
        "focus": {"centre_border_sharpness": fo.get("centre_border_sharpness"), "blurred_share": fo.get("blurred_share")},
        "detail": {k: (pooled.get("detail") or {}).get(k) for k in ("gradient_entropy", "segments", "flat_share",
                                                                   "edge_density", "moving_share")},
        "captions": {"present": (cap.get("present_share") or 0) > 0.3, "y_centre": cap.get("y_centre"),
                     "height_share": cap.get("height_share"), "words_per_card": cap.get("words_per_card"),
                     "changes_per_10s": cap.get("changes_per_10s"),
                     "look": "fill this from the sheets: case, colour, outline, font family guess"},
        "voice": {"words_per_s": au.get("words_per_s"), "pause_median_s": au.get("pause_median_s"),
                  "lufs": au.get("lufs_integrated")},
    }
    return {
        "schema": SCHEMA,
        "name": name,
        "in_the_style_of": "fill in: who or what this style was studied from (never claim to be them)",
        "route": None,
        "route_reason": "fill in after looking at the sheets (references/routes.md)",
        "source": {"references": len(results), "seconds": round(sum(r["format"].get("duration_s") or 0 for r in results), 1),
                   "measured": datetime.date.today().isoformat(), "tool": results[0]["tool"] if results else None,
                   "methods": methods},
        "targets": targets,
        "build": build,
        "not_measured": sorted(set(x for r in results for x in r.get("not_measured", []))),
    }


def palette_distance(target, got):
    """weighted mean over target colours of the distance (CIE76 dE in Lab) to the nearest got colour,
    plus the same the other way round, averaged. 0 = same palette."""
    def one(a, b):
        tot = sum(p["share"] for p in a) or 1.0
        s = 0.0
        for p in a:
            d = min(math.dist(p["lab"], q["lab"]) for q in b)
            s += p["share"] * d
        return s / tot
    return 0.5 * (one(target, got) + one(got, target))


def compare(profile, meas, floors=True):
    """-> list of rows (group, key, label, target, got, tol, distance, verdict). floors=True adds the detail floors
    for traits the profile has no measured target for (check.py); match.py compares measured traits only."""
    rows = []
    profile = json.loads(json.dumps(profile))
    for key, (v, tol, label) in (FLOORS.items() if floors else []):
        if key not in profile.setdefault("targets", {}):
            profile["targets"][key] = {"value": v, "tol": tol, "label": label + ", no reference value"}
    for key, label, unit, rule in TARGETS:
        t = profile.get("targets", {}).get(key)
        if not t:
            continue
        g = get(meas, key)
        grp = key.split(".")[0]
        if g is None or (isinstance(g, list) and not g):
            rows.append((grp, key, t.get("label", label), t["value"], None, t["tol"], None, "not measured"))
            continue
        if key == "colour.palette":
            d_abs = palette_distance(t["value"], g)
            tv = " ".join(p["hex"] for p in t["value"][:6]); gv = " ".join(p["hex"] for p in g[:6])
        else:
            d_abs = abs(g - t["value"]); tv, gv = t["value"], g
        d = d_abs / (t["tol"] or 1e-9)
        gate = GATES.get(key)
        if gate and key != "colour.palette":
            side = "low" if g < t["value"] else "high"
            if (gate[0] == "min" and side == "high") or (gate[0] == "max" and side == "low"):
                d = 0.0                      # richer / emptier on the harmless side: no penalty
        verdict = "pass" if d <= 1.0 else ("near" if d <= 2.0 else "miss")
        if gate and d > 1.0:
            verdict = "GATE MISS"
        if key == "colour.palette":
            tv = "%s" % tv; gv = "%s (dE %.1f)" % (gv, d_abs)
        rows.append((grp, key, t.get("label", label), tv, gv, t["tol"], round(d, 2), verdict))
    return rows
