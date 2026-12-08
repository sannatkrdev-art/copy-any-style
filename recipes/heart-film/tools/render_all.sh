#!/bin/bash
# render every shot into its own numbered folder (out/seq/s01 ...), one at a time through the skill's wrapper (GPU lock).
# A finished shot is skipped, so a failed run can simply be started again.   tools/render_all.sh [shot names...]
cd "$(dirname "$0")/.." || exit 1
SK="${COPYSTYLE_HOME:+$COPYSTYLE_HOME/scripts}"          # the skill's scripts (film.sh holds the one-render lock)
if [ -z "$SK" ]; then for d in "../../scripts" "$HOME/.claude/skills/copy-any-style/scripts"; do
  [ -x "$d/film.sh" ] && { SK="$(cd "$d" && pwd)"; break; }; done; fi
[ -n "$SK" ] || { echo "set COPYSTYLE_HOME to the copy-any-style skill folder"; exit 1; }
export CINE3D_CHARACTER="${CINE3D_CHARACTER:-${COPYSTYLE_CHARACTER:-}}"   # Rocketbox Male_Adult_01 folder (scripts/get_character.sh)
mkdir -p out/seq out/anim
blender -b --factory-startup -P film.py -- shots 2>/dev/null | grep '^SHOT' > out/anim/shots.txt
want="$*"; t0=$(date +%s)
while read -r _ name set f0 f1 _; do
  if [ -n "$want" ] && ! echo " $want " | grep -q " $name "; then continue; fi
  n=$(ls "out/seq/$name" 2>/dev/null | grep -c '^f_[0-9]*\.png$'); need=$((f1 - f0 + 1))
  if [ "$n" -eq "$need" ] && [ -z "$want" ]; then echo "$name: already done ($n frames)"; continue; fi
  rm -rf "out/seq/$name"
  s=$(date +%s)
  bash "$SK/film.sh" render film.py "$f0" "$f1" "out/seq/$name" > "out/seq/$name.log" 2>&1 < /dev/null
  line=$(grep -E "^rendered|cine3d:" "out/seq/$name.log" | tail -1)
  echo "$name $set frames $f0-$f1 ($need): $(( $(date +%s) - s )) s wall. $line" | tee -a out/render_log.txt
done < out/anim/shots.txt
echo "ALL DONE in $(( $(date +%s) - t0 )) s" | tee -a out/render_log.txt
