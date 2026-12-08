#!/bin/bash
# animatic: three half-size check stills per shot (start+0.2 s, +0.6 s, end) and one contact sheet, shots in rows.
#   tools/animatic.sh [shot names...]     default: all shots. Stills land in out/anim/<shot>_{a,b,c}.png, sheet in out/animatic.jpg
cd "$(dirname "$0")/.." || exit 1
SK="${COPYSTYLE_HOME:+$COPYSTYLE_HOME/scripts}"          # the skill's scripts (film.sh holds the one-render lock)
if [ -z "$SK" ]; then for d in "../../scripts" "$HOME/.claude/skills/copy-any-style/scripts"; do
  [ -x "$d/film.sh" ] && { SK="$(cd "$d" && pwd)"; break; }; done; fi
[ -n "$SK" ] || { echo "set COPYSTYLE_HOME to the copy-any-style skill folder"; exit 1; }
export CINE3D_CHARACTER="${CINE3D_CHARACTER:-${COPYSTYLE_CHARACTER:-}}"   # Rocketbox Male_Adult_01 folder (scripts/get_character.sh)
export PCT="${PCT:-50}"
mkdir -p out/anim
blender -b --factory-startup -P film.py -- shots 2>/dev/null | grep '^SHOT' > out/anim/shots.txt
want="$*"
while read -r _ name set f0 f1 _; do
  if [ -n "$want" ] && ! echo " $want " | grep -q " $name "; then continue; fi
  i=0
  for f in $((f0 + 6)) $((f0 + 18)) "$f1"; do
    tag=$(echo abc | cut -c$((i + 1))); i=$((i + 1))
    "$SK/film.sh" still film.py "$f" "out/anim/${name}_$tag.png" 2>&1 | grep -E "frame|Error|Traceback|File" 
  done
done < out/anim/shots.txt
# sheet: each shot = 3 stills side by side with its name; 3 shots per sheet row
rows=()
for n in $(awk '{print $2}' out/anim/shots.txt); do
  [ -f "out/anim/${n}_c.png" ] || continue
  ffmpeg -v error -y -i "out/anim/${n}_a.png" -i "out/anim/${n}_b.png" -i "out/anim/${n}_c.png" -filter_complex \
    "[0:v]scale=180:320[a];[1:v]scale=180:320[b];[2:v]scale=180:320[c];[a][b][c]hstack=inputs=3,drawtext=text='$n':fontcolor=yellow:fontsize=22:x=6:y=6:borderw=2:bordercolor=black,pad=iw+8:ih+8:4:4:black" \
    -frames:v 1 "out/anim/row_$n.png"
  rows+=("out/anim/row_$n.png")
done
n=${#rows[@]}; [ "$n" -gt 0 ] || exit 0
ins=(); for r in "${rows[@]}"; do ins+=(-i "$r"); done
cols=3; r=$(( (n + cols - 1) / cols ))
if [ "$n" -eq 1 ]; then cp "${rows[0]}" out/animatic_part.png; ffmpeg -v error -y -i "${rows[0]}" -q:v 3 out/animatic.jpg
else
  lab=""; for ((k=0;k<n;k++)); do lab="$lab[$k:v]"; done
  ffmpeg -v error -y "${ins[@]}" -filter_complex "${lab}concat=n=$n:v=1:a=0,tile=${cols}x${r}" -frames:v 1 -q:v 3 out/animatic.jpg
fi
rm -f out/anim/row_*.png
echo "animatic sheet -> out/animatic.jpg ($n shots)"
