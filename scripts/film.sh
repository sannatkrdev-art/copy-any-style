#!/bin/bash
# film.sh: one wrapper for stills, the animatic, the render and the encode. One render at a time.
#
#   film.sh check                                         Blender / ffmpeg / python extras present?
#   film.sh still   <film.py> <frame> [out.png]           one frame, prints the seconds it took
#   film.sh stills  <film.py> <outdir> <frame> [frame...] several frames + <outdir>/sheet.jpg
#   film.sh animatic <film.py> [outdir] [shot...]         3 half-size stills per shot (+0.2 s, +0.6 s, end), shots in rows
#   film.sh render  <film.py> <start> <end> <seqdir>      PNG sequence f_0001.png ... (range inside one shot)
#   film.sh render-all <film.py> [seqroot]                every shot into <seqroot>/<shot>/, resumable
#   film.sh encode  <seqdir|in.mp4> <out.mp4> [--caption "TEXT@from-to"]... [--captions-file f] [--audio a.wav]
#                   [--font f.ttf] [--fps 30] [--size px] [--y 0.77] [--caption-style outline|shadow] [--rm-seq]
#
# Environment variables in front of the command reach film.py (SAMPLES=20 PCT=50 film.sh still ...).
# BLENDER=/path/to/blender      if blender is not on PATH
# COPYSTYLE_LOCK=/path/to/dir   the lock folder (default: a folder in the system temp dir). Every render takes it
#                               first, so two renders never fight for the GPU. Point every tool on the machine that
#                               renders at the SAME folder, or they do not exclude each other. COPYSTYLE_LOCK=none: off.
# COPYSTYLE_GREP=pattern        extra log lines to show (the full Blender log is kept only on failure)
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
die() { echo "film: $*" >&2; exit 1; }

find_blender() {
  if [ -n "${BLENDER:-}" ]; then echo "$BLENDER"; return; fi
  command -v blender 2>/dev/null && return
  for p in /Applications/Blender.app/Contents/MacOS/Blender "$HOME/Applications/Blender.app/Contents/MacOS/Blender"; do
    [ -x "$p" ] && { echo "$p"; return; }
  done
  return 1
}

LOCK="${COPYSTYLE_LOCK:-${TMPDIR:-/tmp}/copystyle-gpu.lock}"
HELD=0
unlock() {
  if [ "$HELD" = 1 ]; then rm -f "$LOCK/pid" 2>/dev/null; rmdir "$LOCK" 2>/dev/null; HELD=0; sleep 1; fi
}
lock() {
  [ "$LOCK" = none ] && return
  local said=0
  until mkdir "$LOCK" 2>/dev/null; do
    if [ -f "$LOCK/pid" ] && ! kill -0 "$(cat "$LOCK/pid" 2>/dev/null)" 2>/dev/null; then
      rm -f "$LOCK/pid"; rmdir "$LOCK" 2>/dev/null; continue          # left by a killed run
    fi
    [ $said = 0 ] && { echo "film: another render holds $LOCK, waiting..." >&2; said=1; }
    sleep 3
  done
  HELD=1; echo $$ > "$LOCK/pid"
  trap unlock EXIT; trap 'unlock; exit 130' INT TERM
}

# run_blender <film.py> <args...>: full log to a file; errors, timings and COPYSTYLE_GREP lines live on screen
run_blender() {
  local film="$1"; shift
  [ -f "$film" ] || die "no such file: $film"
  local b; b="$(find_blender)" || die "Blender not found. Install Blender 5.x or set BLENDER=/path/to/blender"
  LOG="$(mktemp "${TMPDIR:-/tmp}/copystyle-log.XXXXXX")"
  local pat="Traceback|^ +File \"|Error|Exception|FAILED|SystemExit|not found|FRAMETIME|ANIMTIME|BUILD |PROFILE|CAMERA"
  [ -n "${COPYSTYLE_GREP:-}" ] && pat="$pat|$COPYSTYLE_GREP"
  "$b" -b --factory-startup -P "$film" -- "$@" 2>&1 | tee "$LOG" | grep --line-buffered -E "$pat" | grep --line-buffered -vE "Deprecat|User property type"
  return "${PIPESTATUS[0]}"
}

shots_of() {   # prints "SHOT name set f0 f1 ..." lines of a film.py
  local b; b="$(find_blender)" || die "Blender not found"
  "$b" -b --factory-startup -P "$1" -- shots 2>/dev/null | grep -E '^(SHOT|TOTAL)'
}

cmd="${1:-}"; [ $# -gt 0 ] && shift
case "$cmd" in
  check)
    ok=1
    if b="$(find_blender)"; then echo "blender    ok ($("$b" --version 2>/dev/null | head -1))"; else ok=0; echo "blender    MISSING (need Blender 5.x: https://www.blender.org/download/)"; fi
    if command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null; then
      echo "ffmpeg     ok"
      ffmpeg -hide_banner -filters 2>/dev/null | grep -q " drawtext " || echo "           note: no drawtext filter: captions and sheet labels are skipped"
    else ok=0; echo "ffmpeg     MISSING (macOS: brew install ffmpeg, Linux: sudo apt install ffmpeg)"; fi
    "$HERE/setup.sh" --check-only
    [ $ok = 1 ] || exit 1 ;;

  still)
    [ $# -ge 2 ] || die "usage: film.sh still <film.py> <frame> [out.png]"
    film="$1"; f="$2"; out="${3:-out/still_$(printf %04d "$f").png}"
    lock; s=$(date +%s)
    run_blender "$film" still "$f" "$out"; rc=$?
    unlock
    [ -s "$out" ] || { echo "--- last lines of the Blender log ($LOG)"; tail -30 "$LOG"; die "frame $f was not written (exit $rc)"; }
    rm -f "$LOG"
    echo "frame $f: $(( $(date +%s) - s )) s -> $out" ;;

  stills)
    [ $# -ge 3 ] || die "usage: film.sh stills <film.py> <outdir> <frame> [frame...]"
    film="$1"; dir="$2"; shift 2; mkdir -p "$dir"; files=()
    for f in "$@"; do
      out="$dir/still_$(printf %04d "$f").png"
      "$0" still "$film" "$f" "$out" || exit 1
      files+=("$out")
    done
    "$HERE/sheet.sh" "$dir/sheet.jpg" "${files[@]}" ;;

  animatic)
    [ $# -ge 1 ] || die "usage: film.sh animatic <film.py> [outdir] [shot...]"
    film="$1"; dir="${2:-out/anim}"; [ $# -ge 2 ] && shift 2 || shift 1; want="$*"
    mkdir -p "$dir"; shots_of "$film" | grep '^SHOT' > "$dir/shots.txt"
    fps=$(awk '/^TOTAL/{print $2/$4}' <(shots_of "$film") 2>/dev/null); fps=${fps:-30}
    rows=()
    while read -r _ name set f0 f1 _; do
      if [ -n "$want" ] && ! echo " $want " | grep -q " $name "; then continue; fi
      i=0
      for f in $((f0 + 6)) $((f0 + 18)) "$f1"; do
        [ "$f" -gt "$f1" ] && f=$f1
        tag=$(echo abc | cut -c$((i + 1))); i=$((i + 1))
        PCT="${PCT:-50}" "$0" still "$film" "$f" "$dir/${name}_$tag.png" 2>&1 | grep -E "^frame|Error|Traceback" || true
      done
    done < "$dir/shots.txt"
    for n in $(awk '{print $2}' "$dir/shots.txt"); do
      [ -f "$dir/${n}_c.png" ] && rows+=("$dir/${n}_a.png" "$dir/${n}_b.png" "$dir/${n}_c.png")
    done
    [ ${#rows[@]} -gt 0 ] || die "no animatic stills were written"
    SHEET_COLS=6 "$HERE/sheet.sh" "$dir/animatic.jpg" "${rows[@]}" ;;

  render)
    [ $# -ge 4 ] || die "usage: film.sh render <film.py> <start> <end> <seqdir>"
    film="$1"; a="$2"; b="$3"; dir="$4"; mkdir -p "$dir"
    lock; s=$(date +%s)
    run_blender "$film" render "$a" "$b" "$dir"; rc=$?
    unlock
    n=$(ls "$dir" 2>/dev/null | grep -c '^f_[0-9]*\.png$'); want=$(( b - a + 1 )); t=$(( $(date +%s) - s ))
    if [ "$n" -lt "$want" ] || [ $rc -ne 0 ]; then
      echo "--- last lines of the Blender log ($LOG)"; tail -30 "$LOG"; die "render stopped: $n frames in $dir, wanted $want (exit $rc)"
    fi
    rm -f "$LOG"
    echo "rendered $want frames in $t s = $(awk -v t="$t" -v n="$want" 'BEGIN{printf "%.1f", t/n}') s per frame -> $dir" ;;

  render-all)
    [ $# -ge 1 ] || die "usage: film.sh render-all <film.py> [seqroot]"
    film="$1"; root="${2:-out/seq}"; mkdir -p "$root"
    shots_of "$film" | grep '^SHOT' > "$root/shots.txt"; t0=$(date +%s)
    while read -r _ name set f0 f1 _; do
      n=$(ls "$root/$name" 2>/dev/null | grep -c '^f_[0-9]*\.png$'); need=$((f1 - f0 + 1))
      if [ "$n" -eq "$need" ]; then echo "$name: already done ($n frames)"; continue; fi
      rm -rf "${root:?}/$name"; s=$(date +%s)
      "$0" render "$film" "$f0" "$f1" "$root/$name" > "$root/$name.log" 2>&1 < /dev/null
      echo "$name $set frames $f0-$f1 ($need): $(( $(date +%s) - s )) s. $(grep -E '^rendered|film:' "$root/$name.log" | tail -1)" | tee -a "$root/render_log.txt"
    done < "$root/shots.txt"
    mkdir -p "$root/all"
    while read -r _ name _; do ln -f "$root/$name"/f_*.png "$root/all/" 2>/dev/null; done < "$root/shots.txt"
    echo "ALL DONE in $(( $(date +%s) - t0 )) s; frames gathered in $root/all" | tee -a "$root/render_log.txt" ;;

  encode)
    [ $# -ge 2 ] || die "usage: film.sh encode <seqdir> <out.mp4> [options]"
    dir="$1"; out="$2"; shift 2
    fps=30; font="${COPYSTYLE_FONT:-}"; size=""; ypos=0.77; rmseq=0; caps=(); audio=""; cstyle=outline
    while [ $# -gt 0 ]; do
      case "$1" in
        --caption) caps+=("$2"); shift 2 ;;
        --captions-file) while IFS= read -r c; do [ -n "$c" ] && caps+=("$c"); done < "$2"; shift 2 ;;
        --audio) audio="$2"; shift 2 ;;
        --font) font="$2"; shift 2 ;;
        --fps) fps="$2"; shift 2 ;;
        --size) size="$2"; shift 2 ;;
        --y) ypos="$2"; shift 2 ;;
        --caption-style) cstyle="$2"; shift 2 ;;
        --rm-seq) rmseq=1; shift ;;
        *) die "unknown option $1" ;;
      esac
    done
    if [ -f "$dir" ]; then            # an existing video (e.g. after xfade.py): burn captions / add sound on it
      input=(-i "$dir"); start=1
      width=$(ffprobe -v error -select_streams v:0 -show_entries stream=width -of csv=p=0 "$dir")
    else
      first="$(ls "$dir" 2>/dev/null | grep '^f_[0-9]*\.png$' | sort | head -1)"
      [ -n "$first" ] || die "no f_0001.png style frames in $dir"
      start=$(echo "$first" | sed 's/^f_0*\([0-9]\)/\1/; s/\.png$//')
      digits=$(echo "$first" | sed 's/^f_//; s/\.png$//' | awk '{print length($0)}')
      width=$(ffprobe -v error -select_streams v:0 -show_entries stream=width -of csv=p=0 "$dir/$first")
      input=(-framerate "$fps" -start_number "$start" -i "$dir/f_%0${digits}d.png")
    fi
    [ -n "$size" ] || size=$(( width * 74 / 720 ))
    if [ ${#caps[@]} -gt 0 ] && [ -z "$font" ]; then
      for p in "/System/Library/Fonts/Supplemental/Arial Black.ttf" "/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf" \
               /usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf /usr/share/fonts/dejavu/DejaVuSans-Bold.ttf \
               /usr/share/fonts/TTF/DejaVuSans-Bold.ttf "C:/Windows/Fonts/arialbd.ttf"; do
        [ -f "$p" ] && { font="$p"; break; }
      done
      [ -n "$font" ] || die "no bold font found for the captions; pass --font /path/to/font.ttf"
    fi
    tmp="$(mktemp -d "${TMPDIR:-/tmp}/copystyle-enc.XXXXXX")"
    vf=""; i=0; maxc=$(( width * 13 / 720 * 70 / size ))
    [ ${#caps[@]} -gt 0 ] && cp "$font" "$tmp/font.ttf"
    for c in ${caps[@]+"${caps[@]}"}; do
      text="$c"; en=""
      if echo "$c" | grep -qE '@[0-9]+-[0-9]+$'; then
        range="${c##*@}"; text="${c%@*}"; en=":enable='between(n,$(( ${range%-*} - start )),$(( ${range#*-} - start )))'"
      fi
      [ ${#text} -gt "$maxc" ] && echo "film: warning: caption \"$text\" may be wider than the frame (about $maxc characters fit)" >&2
      printf '%s' "$text" > "$tmp/cap$i.txt"
      if [ "$cstyle" = shadow ]; then   # thin dark edge + soft offset shadow, no heavy outline
        look="borderw=$(( size / 28 + 1 )):bordercolor=black@0.35:shadowcolor=black@0.6:shadowx=$(( size / 18 + 1 )):shadowy=$(( size / 14 + 1 ))"
      else                                # white, thick dark outline, soft drop shadow
        look="borderw=$(( size / 10 )):bordercolor=black@0.92:shadowcolor=black@0.45:shadowx=0:shadowy=$(( size / 15 ))"
      fi
      vf="${vf}drawtext=fontfile='$tmp/font.ttf':textfile='$tmp/cap$i.txt':expansion=none:fontcolor=white:fontsize=$size:$look:x=(w-text_w)/2:y=h*$ypos-text_h/2$en,"
      i=$(( i + 1 ))
    done
    mkdir -p "$(dirname "$out")"
    if [ -n "$audio" ]; then
      ffmpeg -v error -y "${input[@]}" -i "$audio" -map 0:v -map 1:a -vf "${vf}format=yuv420p" \
        -c:v libx264 -crf 18 -preset slow -c:a aac -b:a 192k -shortest -movflags +faststart "$out" || { rm -rf "$tmp"; die "ffmpeg failed"; }
    else
      ffmpeg -v error -y "${input[@]}" -an -vf "${vf}format=yuv420p" \
        -c:v libx264 -crf 18 -preset slow -movflags +faststart "$out" || { rm -rf "$tmp"; die "ffmpeg failed"; }
    fi
    rm -rf "$tmp"
    ffprobe -v error -show_entries stream=codec_name,width,height,r_frame_rate,nb_frames,pix_fmt -of csv=p=0 "$out"
    "$HERE/sheet.sh" "${out%.*}_sheet.jpg" "$out" 12
    [ $rmseq = 1 ] && [ -d "$dir" ] && { rm -f "$dir"/f_*.png; rmdir "$dir" 2>/dev/null; echo "removed the PNG sequence"; }
    echo "wrote $out" ;;

  *) sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
