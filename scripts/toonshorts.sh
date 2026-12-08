#!/bin/bash
# toonshorts.sh: route 5, the 17 code-drawn styles of the companion skill "toonshorts" (MIT, same author).
# copy-any-style does not copy toonshorts; it drives it. The styles, their render tools (node + Chrome) and
# their build guides stay in that skill.
#
#   toonshorts.sh where                      print the toonshorts folder, or say it is not installed
#   toonshorts.sh fetch                      git clone the public repo into ~/.claude/skills/toonshorts
#                                            (ONLY after the user said yes: about 9 MB, then setup installs node
#                                            packages and may download a Chrome for Testing)
#   toonshorts.sh setup                      run its scripts/setup.sh (checks ffmpeg, Node 18+, Chrome)
#   toonshorts.sh list                       the style slugs
#   toonshorts.sh guide <slug>               print the path of the style's build guide (read it fully)
#   toonshorts.sh new <slug> <project dir> [seconds]   start a project from the style's working example
#
# Inside a project the toonshorts tools do the work (see its SKILL.md): node tools/still.js film.html <t>
# out/still.jpg 0.5, node tools/shoot.js film.html out/review.jpg auto, node tools/bench.js film.html,
# node tools/render.js film.html out/film.mp4 [audio.wav]. Then measure with copy-any-style's check.py.
set -u
REPO="https://github.com/sannatkrdev-art/toonshorts-skill.git"
find_ts() {
  for d in "${COPYSTYLE_TOONSHORTS:-}" "$HOME/.claude/skills/toonshorts" "$HOME/toonshorts-skill"; do
    [ -n "$d" ] && [ -f "$d/SKILL.md" ] && [ -x "$d/scripts/new_project.sh" ] && { echo "$d"; return 0; }
  done
  return 1
}
cmd="${1:-where}"; [ $# -gt 0 ] && shift
case "$cmd" in
  where) find_ts || { echo "toonshorts is not installed. Ask the user, then: $0 fetch"; exit 1; } ;;
  fetch)
    if d=$(find_ts); then echo "already installed: $d"; exit 0; fi
    command -v git >/dev/null || { echo "git not found"; exit 1; }
    git clone --depth 1 "$REPO" "$HOME/.claude/skills/toonshorts" && echo "installed. Next: $0 setup" ;;
  setup) d=$(find_ts) || { echo "not installed"; exit 1; }; "$d/scripts/setup.sh" ;;
  list) d=$(find_ts) || { echo "not installed"; exit 1; }; ls "$d/examples" | grep -vE '^(music|narrated)$' ;;
  guide) d=$(find_ts) || { echo "not installed"; exit 1; }; f="$d/references/styles/${1:?slug}.md"
         [ -f "$f" ] && echo "$f" || { echo "no guide for ${1}"; exit 1; } ;;
  new) d=$(find_ts) || { echo "not installed"; exit 1; }; "$d/scripts/new_project.sh" "$@" ;;
  *) sed -n '2,19p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
