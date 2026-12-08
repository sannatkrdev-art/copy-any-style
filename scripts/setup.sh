#!/bin/bash
# setup.sh: make <skill>/.venv for the study and check tools, and report what is optional.
#
#   setup.sh                 create .venv with numpy (required) and ask about the optional extras
#   setup.sh --with-speech   also install faster-whisper (about 100 MB; a model of 250 MB to 3 GB is downloaded
#                            the first time it is used, only after you allow it: see SKILL.md)
#   setup.sh --check-only    only report
#
# Nothing is installed into the system Python. study.py / check.py run with <skill>/.venv/bin/python, or with any
# python3 that has numpy (set COPYSTYLE_PYTHON).
set -u
SKILL="$(cd "$(dirname "$0")/.." && pwd)"
VENV="$SKILL/.venv"
mode="${1:-}"

report() {
  local py="${COPYSTYLE_PYTHON:-$VENV/bin/python}"
  [ -x "$py" ] || py="$(command -v python3)"
  echo "python     $py"
  "$py" -c "import numpy" 2>/dev/null && echo "numpy      ok (required)" || echo "numpy      MISSING (required: run scripts/setup.sh)"
  "$py" -c "import faster_whisper" 2>/dev/null && echo "speech     faster-whisper ok (voice speed and pauses)" \
    || echo "speech     faster-whisper not installed: voice words per second are skipped (setup.sh --with-speech)"
  command -v tesseract >/dev/null && echo "ocr        tesseract ok (caption words)" \
    || echo "ocr        tesseract not found: caption bands by a pixel heuristic only (macOS: brew install tesseract)"
}

[ "$mode" = "--check-only" ] && { report; exit 0; }
command -v python3 >/dev/null || { echo "python3 not found"; exit 1; }
if [ ! -x "$VENV/bin/python" ]; then
  echo "creating $VENV"
  python3 -m venv "$VENV" || exit 1
fi
"$VENV/bin/python" -m pip install -q --upgrade pip >/dev/null 2>&1
"$VENV/bin/python" -m pip install -q numpy || exit 1
if [ "$mode" = "--with-speech" ]; then
  "$VENV/bin/python" -m pip install -q faster-whisper || echo "faster-whisper failed to install; the voice numbers will be skipped"
fi
report
