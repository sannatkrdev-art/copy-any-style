#!/bin/bash
# get_character.sh: downloads one library person (route 1: realistic people, X-ray).
# Run it only after the user said yes to this download. Nothing else in this skill downloads anything.
#
#   get_character.sh                 into <skill>/assets/rocketbox/Male_Adult_01 (kept out of git)
#   get_character.sh <folder>        into <folder>/Male_Adult_01
#   get_character.sh --list          print what would be downloaded and stop
#   get_character.sh --all [folder]  also the three files the example does not use (plain FBX, idle clip, preview)
#
# Source: Microsoft Rocketbox avatar library, https://github.com/microsoft/Microsoft-Rocketbox (MIT licence).
set -u
SKILL="$(cd "$(dirname "$0")/.." && pwd)"
BASE="https://raw.githubusercontent.com/microsoft/Microsoft-Rocketbox/master"
AV="Assets/Avatars/Adults/Male_Adult_01"

# bytes | path in the Rocketbox repo | path under Male_Adult_01/
NEEDED="1962256|$AV/Export/Male_Adult_01_facial.fbx|Export/Male_Adult_01_facial.fbx
12582956|$AV/Textures/m002_body_color.tga|Textures/m002_body_color.tga
12582956|$AV/Textures/m002_body_normal.tga|Textures/m002_body_normal.tga
12582956|$AV/Textures/m002_body_specular.tga|Textures/m002_body_specular.tga
12582956|$AV/Textures/m002_head_color.tga|Textures/m002_head_color.tga
12582956|$AV/Textures/m002_head_normal.tga|Textures/m002_head_normal.tga
12582956|$AV/Textures/m002_head_specular.tga|Textures/m002_head_specular.tga
16777260|$AV/Textures/m002_opacity_color.tga|Textures/m002_opacity_color.tga
1066|LICENSE.md|LICENSE.md"
EXTRA="521472|$AV/Export/Male_Adult_01.fbx|Export/Male_Adult_01.fbx
450889|$AV/Male_Adult_01.png|Male_Adult_01.png
1397280|Assets/Animations/all_animations_max_motextr_static/m_idle_breathe_01.max.fbx|Animations/m_idle_breathe_01.max.fbx"

LIST="$NEEDED"; ONLY_LIST=0; DEST=""
while [ $# -gt 0 ]; do
  case "$1" in
    --all) LIST="$NEEDED
$EXTRA" ;;
    --list) ONLY_LIST=1 ;;
    -h|--help) sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) DEST="$1" ;;
  esac
  shift
done
if [ -n "$DEST" ]; then DEST="$DEST/Male_Adult_01"; else DEST="$SKILL/assets/rocketbox/Male_Adult_01"; fi

TOTAL=$(echo "$LIST" | awk -F'|' '{s+=$1} END{print s}')
COUNT=$(echo "$LIST" | wc -l | tr -d ' ')
cat <<NOTE
Character: Male_Adult_01 from the Microsoft Rocketbox avatar library
Source:    https://github.com/microsoft/Microsoft-Rocketbox (branch master)
Licence:   MIT, Copyright (c) 2020 Microsoft. The licence file is downloaded next to the
           character; keep it with the files and keep the credit if you pass them on.
           This skill is not made or endorsed by Microsoft.
Download:  $COUNT files, $TOTAL bytes ($(awk -v t="$TOTAL" 'BEGIN{printf "%.1f", t/1048576}') MB)
Into:      $DEST

NOTE
echo "$LIST" | awk -F'|' '{printf "  %10d  %s\n", $1, $3}'
echo
[ $ONLY_LIST = 1 ] && exit 0
command -v curl >/dev/null || { echo "curl not found" >&2; exit 1; }

size_of() { wc -c < "$1" | tr -d ' '; }
FAIL=0
while IFS='|' read -r bytes src rel; do
  out="$DEST/$rel"; mkdir -p "$(dirname "$out")"
  if [ -f "$out" ] && [ "$(size_of "$out")" = "$bytes" ]; then echo "have  $rel"; continue; fi
  echo "get   $rel"
  if ! curl -fL --retry 3 -sS -o "$out.part" "$BASE/$src"; then echo "      download failed" >&2; rm -f "$out.part"; FAIL=1; continue; fi
  got=$(size_of "$out.part")
  if [ "$got" != "$bytes" ]; then
    echo "      wrong size: got $got bytes, expected $bytes (the file may have changed upstream); not kept" >&2
    rm -f "$out.part"; FAIL=1; continue
  fi
  mv "$out.part" "$out"
done <<LISTEND
$LIST
LISTEND

cat > "$DEST/SOURCE.md" <<SRC
# Source

Microsoft Rocketbox avatar library, https://github.com/microsoft/Microsoft-Rocketbox (branch master),
MIT licence (see LICENSE.md in this folder). Avatar: Male_Adult_01. Downloaded by copy-any-style get_character.sh.

$(echo "$LIST" | awk -F'|' -v b="$BASE" '{printf "- %s bytes, %s/%s\n", $1, b, $2}')
SRC

if [ $FAIL = 1 ]; then echo; echo "Some files are missing. Run the script again." >&2; exit 1; fi
echo
echo "Done. Use it with: COPYSTYLE_CHARACTER=\"$DEST\" (the route-1 recipes also read CINE3D_CHARACTER)"
