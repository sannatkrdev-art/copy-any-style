#!/bin/bash
# sheet.sh: a contact sheet (frames in one JPEG) so a clip can be judged in one look.
#
#   sheet.sh <out.jpg> <clip.mp4> [count=6]     evenly spaced frames from a video, one row
#   sheet.sh <out.jpg> <clip.mp4> --fps 2       a grid of the whole film at 2 frames per second (SHEET_COLS, default 10)
#   sheet.sh <out.jpg> a.png b.png c.png ...    exactly these pictures, in this order (SHEET_COLS per row, default all)
#
# SHEET_H=320 sets the height of one picture in pixels.
set -u
die() { echo "sheet: $*" >&2; exit 1; }
[ $# -ge 2 ] || { sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 1; }
command -v ffmpeg >/dev/null || die "ffmpeg not found"
out="$1"; shift
H="${SHEET_H:-320}"
mkdir -p "$(dirname "$out")"
is_video() { [ -f "$1" ] && ffprobe -v error -select_streams v:0 -show_entries stream=nb_frames -of csv=p=0 "$1" 2>/dev/null | grep -qE '^[0-9]+$' \
             && [ "$(ffprobe -v error -select_streams v:0 -show_entries stream=nb_frames -of csv=p=0 "$1")" -gt 1 ]; }

if is_video "$1" && [ "${2:-}" = "--fps" ]; then
  cols="${SHEET_COLS:-10}"; rate="$3"
  dur=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$1")
  n=$(awk -v d="$dur" -v r="$rate" 'BEGIN{printf "%d", d*r+0.999}'); rows=$(( (n + cols - 1) / cols ))
  ffmpeg -v error -y -i "$1" -vf "fps=$rate,scale=-2:$H,tile=${cols}x${rows}:color=black" -frames:v 1 -q:v 3 "$out" || die "ffmpeg failed"
  echo "sheet: $n frames at $rate fps -> $out"; exit 0
fi
if is_video "$1" && [ $# -le 2 ]; then
  n="${2:-6}"; total=$(ffprobe -v error -select_streams v:0 -show_entries stream=nb_frames -of csv=p=0 "$1")
  [ "$n" -gt "$total" ] && n=$total
  sel=""; i=0; while [ $i -lt "$n" ]; do
    if [ "$n" -eq 1 ]; then k=$(( total / 2 ))
    elif [ "$total" -lt $(( n + 6 )) ]; then k=$(( i * (total - 1) / (n - 1) ))
    else k=$(( 2 + i * (total - 5) / (n - 1) )); fi
    sel="${sel}eq(n\\,$k)+"; i=$(( i + 1 ))
  done
  cols=$n; [ "$n" -gt 6 ] && cols=6; rows=$(( (n + cols - 1) / cols ))
  ffmpeg -v error -y -i "$1" -vf "select='${sel%+}',scale=-2:$H,tile=${cols}x${rows}:color=black" -frames:v 1 -q:v 3 "$out" || die "ffmpeg failed"
  echo "sheet: $n frames of $total -> $out"; exit 0
fi
files=("$@"); n=${#files[@]}
cols="${SHEET_COLS:-$n}"; rows=$(( (n + cols - 1) / cols ))
lst="$(mktemp "${TMPDIR:-/tmp}/animstyle-sheet.XXXXXX")"
for f in "${files[@]}"; do [ -f "$f" ] || die "no such file: $f"; echo "file '$(cd "$(dirname "$f")" && pwd)/$(basename "$f")'" >> "$lst"; done
ffmpeg -v error -y -f concat -safe 0 -i "$lst" -vf "scale=-2:$H,tile=${cols}x${rows}:color=black" -frames:v 1 -q:v 3 "$out" || { rm -f "$lst"; die "ffmpeg failed"; }
rm -f "$lst"
echo "sheet: $n pictures -> $out"
