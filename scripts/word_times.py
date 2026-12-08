#!/usr/bin/env python3
"""word_times.py: word start/end times of a narration file, for the shot table and the captions.

  word_times.py voice.wav [--script script.txt] [--out voice/timing.json]

Uses faster-whisper with a model that is already on disk (ANIMSTYLE_WHISPER, default "small"); it never downloads
one by itself. With --script, each line of the script becomes one "line" in the output (words are matched in
order), so a film can cut on line starts. Output: {"duration": s, "lines": [{"text", "start", "words": [{"w",
"start", "end"}]}]}. If your voice tool already gives word times (ElevenLabs alignment, for example), write them
in this format instead and skip this script.
"""
import argparse, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import measure as M


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("voice"); ap.add_argument("--script"); ap.add_argument("--out", default="voice/timing.json")
    a = ap.parse_args()
    src = M.Source(a.voice)
    src.has_audio = True
    pcm = M.audio_pcm(src)
    ww, note = M.whisper_words(src, pcm)
    if ww is None:
        raise SystemExit("no word times: %s" % note)
    words = [{"w": w["w"], "start": round(w["s"], 3), "end": round(w["e"], 3)} for w in ww["words"]]
    lines = []
    if a.script:
        k = 0
        for ln in open(a.script):
            n = len(re.findall(r"[\w'’-]+", ln))
            if not n:
                continue
            chunk = words[k:k + n]; k += n
            if chunk:
                lines.append({"text": ln.strip(), "start": chunk[0]["start"], "words": chunk})
        if k != len(words):
            print("note: the script has %d words, the recognizer heard %d; check the line split" % (k, len(words)), file=sys.stderr)
    else:
        lines = [{"text": " ".join(w["w"] for w in words), "start": words[0]["start"] if words else 0.0, "words": words}]
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump({"duration": round(len(pcm) / 16000.0, 3), "language": ww["language"], "lines": lines}, open(a.out, "w"), indent=1)
    print("%d words, %d lines, %.2f s -> %s" % (len(words), len(lines), len(pcm) / 16000.0, a.out))


if __name__ == "__main__":
    main()
