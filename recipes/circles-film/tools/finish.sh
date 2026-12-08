#!/bin/bash
# after all shots are rendered: gather frames, transitions, captions, sound, 2 fps contact sheet.
#   tools/finish.sh [--rm-seq]
# With profile.json next to film.py (copy-any-style), the profile drives the finish: soft transitions when
# build.shots.soft_share > 0.5 (a whip blur on each cut, length kept so the voice stays in sync), captions in the
# profile's case, size, position and style, loudness set to build.voice.lufs. CLASSIC=1 (or no profile) keeps the
# original finish: hard cuts, upper-case 70 px Arial Black with a heavy outline at 0.775, peak-normalised sound.
cd "$(dirname "$0")/.." || exit 1
SK="${COPYSTYLE_HOME:+$COPYSTYLE_HOME/scripts}"
if [ -z "$SK" ]; then for d in "../../scripts" "$HOME/.claude/skills/copy-any-style/scripts"; do
  [ -x "$d/film.sh" ] && { SK="$(cd "$d" && pwd)"; break; }; done; fi
[ -n "$SK" ] || { echo "set COPYSTYLE_HOME to the copy-any-style skill folder"; exit 1; }
PY="${COPYSTYLE_PYTHON:-python3}"
total=$(blender -b --factory-startup -P film.py -- shots 2>/dev/null | awk '/^TOTAL/{print $2}')
mkdir -p out/seq/all out/anim
blender -b --factory-startup -P film.py -- shots 2>/dev/null | grep -E '^(SHOT|TOTAL)' > out/anim/shots.txt
for d in out/seq/s??; do ln -f "$d"/f_*.png out/seq/all/ 2>/dev/null; done
n=$(ls out/seq/all | grep -c '^f_[0-9]*\.png$')
[ "$n" -eq "$total" ] || { echo "have $n frames, need $total"; exit 1; }
[ -f out/audio.wav ] || { echo "no out/audio.wav (run tools/mix_audio.py)"; exit 1; }
prof=profile.json; [ -n "${COPYSTYLE_PROFILE:-}" ] && prof="$COPYSTYLE_PROFILE"
if [ -f "$prof" ] && [ "${CLASSIC:-0}" != 1 ]; then
  get() { "$PY" -c "import json,sys;b=json.load(open('$prof')).get('build',{});v=b$1;print('' if v is None else v)" 2>/dev/null; }
  soft=$(get "['shots'].get('soft_share')"); lufs=$(get "['voice'].get('lufs')")
  bash "$SK/film.sh" encode out/seq/all out/raw.mp4 || exit 1
  if [ -n "$soft" ] && awk -v s="$soft" 'BEGIN{exit !(s>0.5)}'; then
    "$PY" "$SK/xfade.py" out/raw.mp4 out/soft.mp4 --shots out/anim/shots.txt --inplace || exit 1
  else cp out/raw.mp4 out/soft.mp4; fi
  opts=$("$PY" "$SK/../kits/common/captions.py" voice/timing.json --profile "$prof" --out out/captions.txt 2>&1 | sed -n 's/^encode options: //p')
  audio=out/audio.wav
  if [ -n "$lufs" ]; then ffmpeg -v error -y -i out/audio.wav -af "loudnorm=I=$lufs:TP=-1.0:LRA=11" -ar 48000 out/audio_norm.wav && audio=out/audio_norm.wav; fi
  bash "$SK/film.sh" encode out/soft.mp4 out/film.mp4 --captions-file out/captions.txt $opts --audio "$audio" || exit 1
  rm -f out/raw.mp4 out/soft.mp4 out/audio_norm.wav
else
  args=()
  while IFS= read -r c; do args+=(--caption "$c"); done < <(python3 tools/captions.py)
  bash "$SK/film.sh" encode out/seq/all out/video.mp4 "${args[@]}" --font "/System/Library/Fonts/Supplemental/Arial Black.ttf" --size 70 --y 0.8 || exit 1
  ffmpeg -v error -y -i out/video.mp4 -i out/audio.wav -c:v copy -c:a aac -b:a 192k -shortest -movflags +faststart out/film.mp4 || exit 1
  rm -f out/video.mp4
fi
bash "$SK/sheet.sh" out/sheet.jpg out/film.mp4 --fps 2
if [ "${1:-}" = "--rm-seq" ]; then rm -rf out/seq/all out/seq/s??; echo "removed the PNG sequences"; fi
echo "wrote out/film.mp4 and out/sheet.jpg"
