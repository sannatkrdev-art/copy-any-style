#!/bin/bash
# new_film.sh: start a film project from a route kit and a style profile.
#
#   new_film.sh <route> <project_dir> [styles/<name>/profile.json]
#     route: route1-real3d | route2-sticker3d | route3-multiplane | route4-flat2d
#
# Copies the kit's film.py, the shared Blender library and the caption / sound tools into the project, and the
# profile as <project_dir>/profile.json (film.py reads it from there). Never writes inside the skill folder.
set -u
SKILL="$(cd "$(dirname "$0")/.." && pwd)"
die() { echo "new_film: $*" >&2; exit 1; }
[ $# -ge 2 ] || { sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'; exit 1; }
route="$1"; dir="$2"; prof="${3:-}"
[ -f "$SKILL/kits/$route/film.py" ] || die "no kit '$route' (see $SKILL/kits)"
case "$(cd "$(dirname "$dir")" 2>/dev/null && pwd)/" in "$SKILL"/*) die "make the project outside the skill folder" ;; esac
mkdir -p "$dir/tools" "$dir/out" "$dir/voice" || exit 1
[ -e "$dir/film.py" ] && die "$dir/film.py exists; not overwriting"
cp "$SKILL/kits/$route/film.py" "$dir/film.py"
cp "$SKILL/kits/common/animstyle_bpy.py" "$dir/animstyle_bpy.py"
cp "$SKILL/kits/common/captions.py" "$SKILL/kits/common/mix_audio.py" "$dir/tools/"
if [ -n "$prof" ]; then cp "$prof" "$dir/profile.json" || exit 1; fi
cat > "$dir/NOTES.md" <<EOF
# NOTES

Route: $route. Profile: ${prof:-none (kit defaults)}.
Made with the copy-any-style skill. In the style of: (fill in). Not affiliated with or endorsed by that channel.

## Shot table (fill in as you go: frames, picture, camera move, engine, seconds per frame)

## Checked by eye / not checked

## Known flaws
EOF
echo "project ready: $dir"
echo "  shots:   blender -b --factory-startup -P $dir/film.py -- shots"
echo "  still:   $SKILL/scripts/film.sh still $dir/film.py 40 $dir/out/look/f40.png"
