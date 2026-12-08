#!/usr/bin/env python3
"""study.py: measure reference videos (or a folder of frames) and make contact sheets to look at.

  study.py <video> [video...] --out styles/<name>/
  study.py <folder of frames> --fps 30 --out styles/<name>/        frames of one clip, in name order
  study.py <folder of pictures> --out styles/<name>/                unrelated stills: colour, focus, captions only

Writes (everything that holds reference pictures or words goes under <out>/ref/, which git ignores):
  <out>/ref/measure.json          every number per reference and pooled, each group with a "how"
  <out>/ref/sheets/<ref>_shots_N.jpg   first / middle / last frame of every shot, two shots per row
  <out>/ref/sheets/<ref>_strip_N.jpg   frames every 0.5 s (fewer for long videos), with times
  <out>/profile.draft.json        targets and build numbers drafted from the pooled measurements
Options: --name NAME  --no-ocr  --no-whisper  --no-sheets  --strip-fps N
The reference files themselves are only read, never copied.
"""
import argparse, json, math, os, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import measure as M
import profile_spec as PS


def has_drawtext():
    r = subprocess.run([M.FFMPEG, "-hide_banner", "-filters"], capture_output=True, text=True)
    return " drawtext " in r.stdout


def font_file():
    for p in ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/System/Library/Fonts/Helvetica.ttc",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"):
        if os.path.exists(p):
            return p
    return None


def esc(t):
    return t.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\u2019").replace("%", "\\%")


def grab(src, frames, labels, tw, th, tmp, tag):
    """extract the given frame numbers as labelled thumbnails tmp/tag_0001.png ... (one decode)"""
    if not frames:
        return []
    sel = "+".join("eq(n\\,%d)" % f for f in frames)
    vf = ["select='%s'" % sel, "scale=%d:%d" % (tw, th)]
    font = font_file() if has_drawtext() else None
    if font:
        fs = max(11, th // 16)
        for k, lab in enumerate(labels):
            vf.append("drawtext=fontfile='%s':text='%s':x=4:y=4:fontsize=%d:fontcolor=yellow:borderw=2:bordercolor=black:"
                      "enable='eq(n\\,%d)'" % (font, esc(lab), fs, k))
    vf.append("pad=iw+4:ih+4:2:2:black")
    script = os.path.join(tmp, tag + "_filter.txt")
    with open(script, "w") as fh:
        fh.write(",".join(vf))
    out = os.path.join(tmp, tag + "_%05d.png")
    subprocess.run([M.FFMPEG, "-v", "error", "-nostdin", "-y"] + src.input +
                   ["-filter_script:v", script, "-fps_mode", "passthrough", "-an", out], check=True)
    got = sorted(f for f in os.listdir(tmp) if f.startswith(tag + "_") and f.endswith(".png"))
    return [os.path.join(tmp, f) for f in got]


def tile(files, cols, out_pattern, rows_max, tmp):
    """tile thumbnails into pages: out_pattern % page"""
    pages = []
    per = cols * rows_max
    for p in range(int(math.ceil(len(files) / float(per)))):
        chunk = files[p * per:(p + 1) * per]
        rows = int(math.ceil(len(chunk) / float(cols)))
        lst = os.path.join(tmp, "tile_%d.txt" % p)
        with open(lst, "w") as fh:
            for f in chunk:
                fh.write("file '%s'\n" % f)
        out = out_pattern % (p + 1)
        subprocess.run([M.FFMPEG, "-v", "error", "-nostdin", "-y", "-f", "concat", "-safe", "0", "-i", lst,
                        "-vf", "tile=%dx%d:color=black" % (cols, rows), "-frames:v", "1", "-q:v", "3", out], check=True)
        pages.append(out)
    return pages


def sheets(path, res, outdir, fps_arg, strip_fps):
    src = M.Source(path, fps_arg)
    tmp = tempfile.mkdtemp(prefix="copystyle-sheet-")
    base = os.path.splitext(src.name)[0][:40].replace(" ", "_")
    made = []
    try:
        vertical = src.h >= src.w
        if vertical:
            th = 300; tw = M.even(th * src.w / src.h); cols = 6
        else:
            tw = 320; th = M.even(tw * src.h / src.w); cols = 3
        if src.kind == "stills":
            files = grab(src, list(range(src.nframes)), ["%d" % (i + 1) for i in range(src.nframes)], tw, th, tmp, "s")
            made += tile(files, cols, os.path.join(outdir, base + "_stills_%d.jpg"), 5, tmp)
            return made
        fr, lab = [], []
        nmax = res.get("frames_decoded", src.nframes) - 1
        for s in res["shots"]:
            a, b = s["f0"], s["f1"]
            pick = [min(b, a + 2), (a + b) // 2, max(a, b - 2)]
            for k, f in enumerate(pick):
                fr.append(min(f, nmax)); lab.append("S%d %s %.1fs" % (s["n"], "abc"[k], f / src.fps))
        # in a very short shot two picks can be the same frame; select outputs each frame once, so grab unique
        # frames and reuse the thumbnail
        uniq = sorted(set(fr))
        ulab = {}
        for f, l in zip(fr, lab):
            ulab.setdefault(f, l)
        files = grab(src, uniq, [ulab[f] for f in uniq], tw, th, tmp, "s")
        bymap = dict(zip(uniq, files))
        files = [bymap[f] for f in fr]
        made += tile(files, cols, os.path.join(outdir, base + "_shots_%d.jpg"), 5, tmp)
        # strip: frames at strip_fps, at most 4 pages
        cols2 = 10 if vertical else 5
        rows2 = 6 if vertical else 8
        sfps = strip_fps
        if src.duration * sfps > 4 * cols2 * rows2:
            sfps = 4 * cols2 * rows2 / src.duration
        step = src.fps / sfps
        sf = [int(round(i * step)) for i in range(int(src.duration * sfps) + 1)]
        sf = sorted(set(min(f, nmax) for f in sf))
        stw = M.even(tw * 0.7); sth = M.even(th * 0.7)
        files = grab(src, sf, ["%.1fs" % (f / src.fps) for f in sf], stw, sth, tmp, "t")
        made += tile(files, cols2, os.path.join(outdir, base + "_strip_%d.jpg"), rows2, tmp)
        if sfps < strip_fps:
            print("note: strip for %s thinned to %.2f frames per second (long video)" % (src.name, sfps))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        src.cleanup()
    return made


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="*")
    ap.add_argument("--out", required=True)
    ap.add_argument("--name")
    ap.add_argument("--fps", type=float, help="frame rate of a folder of frames (omit for unrelated stills)")
    ap.add_argument("--no-ocr", action="store_true")
    ap.add_argument("--no-whisper", action="store_true")
    ap.add_argument("--no-sheets", action="store_true")
    ap.add_argument("--strip-fps", type=float, default=2.0)
    ap.add_argument("--repool", action="store_true", help="recompute pooled numbers and the draft from <out>/ref/measure.json")
    ap.add_argument("--add-detail", action="store_true", help="measure only the detail group of the given inputs and add it "
                    "to <out>/ref/measure.json (matched by file name), then repool")
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    name = a.name or os.path.basename(out.rstrip("/"))
    ref = os.path.join(out, "ref")
    shd = os.path.join(ref, "sheets")
    os.makedirs(shd, exist_ok=True)
    for p in a.inputs:
        rp = os.path.realpath(p)
        if os.path.commonpath([rp, os.path.realpath(out)]) == os.path.realpath(out) and not rp.startswith(os.path.realpath(ref)):
            print("note: %s lies inside the style folder; keep reference media under %s/ (git-ignored) or outside" % (p, ref))
    results, made = [], []
    if a.repool or a.add_detail:
        results = json.load(open(os.path.join(ref, "measure.json")))["references"]
        if a.add_detail:
            byname = {r["source"]: r for r in results}
            for p in a.inputs:
                r = byname.get(os.path.basename(p.rstrip("/")))
                if r is None:
                    print("note: %s is not in measure.json; skipped" % p)
                    continue
                r["detail"] = M.measure_detail(p, a.fps)
                print("detail %s: %s" % (r["source"], {k: v for k, v in r["detail"].items() if k != "how"}))
        a.inputs = []
    for p in a.inputs:
        r = M.measure(p, a.fps, ocr=not a.no_ocr, whisper=not a.no_whisper)
        results.append(r)
        if not a.no_sheets:
            made += sheets(p, r, shd, a.fps, a.strip_fps)
    pooled = M.pool(results)
    methods = {"captions": sorted(set(r["captions"]["method"] for r in results)),
               "speech": "faster-whisper" if any(r.get("audio", {}).get("words_per_s") for r in results) else "not measured"}
    doc = {"tool": "copy-any-style study", "name": name, "references": results, "pooled": pooled}
    with open(os.path.join(ref, "measure.json"), "w") as fh:
        json.dump(doc, fh, indent=1)
    draft = PS.draft_profile(name, pooled, results, methods)
    with open(os.path.join(out, "profile.draft.json"), "w") as fh:
        json.dump(draft, fh, indent=1)
    # short summary for the terminal
    print("\nstudied %d reference(s), %.1f s in all" % (len(results), sum(r["format"]["duration_s"] or 0 for r in results)))
    for r in results:
        pc = r.get("pacing", {})
        print("  %-30s %5.1f s  %s shots  median %s s  cuts/10s %s  captions %s" % (
            r["source"][:30], r["format"]["duration_s"] or 0, pc.get("shots", "-"), pc.get("shot_median_s", "-"),
            pc.get("cuts_per_10s", "-"), r["captions"].get("present_share")))
    print("measurements -> %s" % os.path.join(ref, "measure.json"))
    print("draft profile -> %s" % os.path.join(out, "profile.draft.json"))
    for m in made:
        print("sheet -> %s" % m)
    nm = draft["not_measured"]
    if nm:
        print("not measured:")
        for x in nm:
            print("  - " + x)


if __name__ == "__main__":
    main()
