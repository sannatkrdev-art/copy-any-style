#!/bin/bash
# new_film.sh: start a film project from a proven recipe (preferred) or a route kit, plus a style profile.
#
#   new_film.sh <recipe|kit> <project_dir> [styles/<name>/profile.json]
#     recipe: heart-film | circles-film | human-xray | inside-body | sticker-folk | doodle-history   (recipes/)
#     kit:    route1-real3d | route2-sticker3d | route3-multiplane | route4-flat2d   (fallback, low confidence)
#     toonshorts styles start with scripts/toonshorts.sh new <slug> <dir> instead.
#
# A recipe is copied whole (film.py, tools/, voice/timing.json as an example to replace, NOTES.md, FACTS.md as an
# example), plus the shared caption and sound tools; its CARD.md and sheet.jpg stay in the skill to compare against.
# The profile goes to <project_dir>/profile.json, where the recipes and kits read it. Never writes inside the skill.
set -u
SKILL="$(cd "$(dirname "$0")/.." && pwd)"
die() { echo "new_film: $*" >&2; exit 1; }
[ $# -ge 2 ] || { sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'; exit 1; }
src="$1"; dir="$2"; prof="${3:-}"
case "$(mkdir -p "$dir" && cd "$dir" && pwd)/" in "$SKILL"/*) die "make the project outside the skill folder" ;; esac
[ -e "$dir/film.py" ] && die "$dir/film.py exists; not overwriting"
mkdir -p "$dir/tools" "$dir/out" "$dir/voice" || exit 1
if [ -d "$SKILL/recipes/$src" ] && [ -f "$SKILL/recipes/$src/film.py" ]; then
  ( cd "$SKILL/recipes/$src" && tar --exclude CARD.md --exclude sheet.jpg --exclude profile.json --exclude __pycache__ -cf - . ) \
    | ( cd "$dir" && tar -xf - )
  kind="recipe $src (read $SKILL/recipes/$src/CARD.md and compare with its sheet.jpg)"
elif [ -f "$SKILL/kits/$src/film.py" ]; then
  cp "$SKILL/kits/$src/film.py" "$dir/film.py"
  cp "$SKILL/kits/common/animstyle_bpy.py" "$dir/animstyle_bpy.py"
  kind="kit $src (fallback: no proven recipe was close; expect many look rounds)"
else
  die "no recipe or kit '$src' (recipes: $(ls "$SKILL/recipes" | grep -vE 'README|index|toonshorts' | tr '\n' ' '))"
fi
cp "$SKILL/kits/common/captions.py" "$dir/tools/style_captions.py"
cp "$SKILL/kits/common/mix_audio.py" "$dir/tools/style_mix_audio.py"
if [ -n "$prof" ]; then cp "$prof" "$dir/profile.json" || exit 1; fi
[ -f "$dir/NOTES.md" ] && mv "$dir/NOTES.md" "$dir/RECIPE_NOTES.md"
cat > "$dir/NOTES.md" <<EOF
# NOTES

Started from: $kind. Profile: ${prof:-none}.
Made with the copy-any-style skill. In the style of: (fill in). Not affiliated with or endorsed by that channel.

## Shot list (per shot: props in view, background layers, foreground object, secondary motion, camera move)

## Look rounds (date, frames, what changed)

## Gates (check.py): detail / pace

## Checked by eye / not checked

## Known flaws
EOF
echo "project ready: $dir ($kind)"
echo "  shots:   blender -b --factory-startup -P $dir/film.py -- shots"
echo "  still:   $SKILL/scripts/film.sh still $dir/film.py <frame> $dir/out/look/f.png"
