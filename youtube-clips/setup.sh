#!/usr/bin/env bash
# Install everything render.py needs (Debian/Ubuntu).
set -e
command -v espeak-ng >/dev/null || (apt-get update -q && apt-get install -y -q espeak-ng)
ls /usr/share/fonts/opentype/tlwg/Sawasdee-Bold.otf >/dev/null 2>&1 || apt-get install -y -q fonts-thai-tlwg-otf
ls /usr/share/fonts/truetype/noto/NotoColorEmoji.ttf >/dev/null 2>&1 || apt-get install -y -q fonts-noto-color-emoji
python3 -c "import pythainlp" 2>/dev/null || pip install -q pythainlp
python3 -c "import numpy, PIL" 2>/dev/null || pip install -q numpy Pillow
