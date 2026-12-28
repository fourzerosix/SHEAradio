#!/usr/bin/env bash
# Builds the GitHub Pages site into the directory given as $1 (default: public).
# Needs pandoc, Pillow, numpy, scipy and ffmpeg. Used by .github/workflows/static.yml; also runnable locally: make site
set -euo pipefail
OUT="${1:-public}"
cd "$(dirname "$0")/.."

VERSION="$(python3 -c 'import re; print(re.search(r"__version__ = \"(.+?)\"", open("shearadio/__init__.py").read()).group(1))')"
rm -rf "$OUT"
mkdir -p "$OUT"

cp site/style.css site/radio.js site/world.js site/map.js site/rolodex.js "$OUT/"
python3 site/stations.py "$OUT"                    # the station book: today's, or the snapshot when the directory is not reachable
python3 site/gallery.py "$OUT"                     # web-sized copies of assets/shea, and cards.js
mkdir -p "$OUT/assets/dj" "$OUT/assets/art"
cp shearadio/data/dj/*.mp3 "$OUT/assets/dj/"
python3 -m shearadio.jams "$OUT/assets/jams"       # Shea FM's house band
cp assets/art/*.jpg "$OUT/assets/art/"
python3 - "$OUT" <<'PY'
import json, sys
from pathlib import Path
from PIL import Image
from shearadio.dj import CLIPS
from shearadio.jams import JAMS
out = Path(sys.argv[1])
talk = [k for k in CLIPS if k.rstrip("0123456789") in ("id", "love", "montana", "radio", "shout")]
(out / "fm.js").write_text(f"const FMJAMS={json.dumps([[k, 'The Sled Dogs, ' + v[0]] for k, v in JAMS.items()])};\nconst FMTALK={json.dumps(talk)};\n", encoding="utf-8")
for p in (out / "assets" / "art").glob("*.jpg"):
    im = Image.open(p)
    im.thumbnail((900, 1200), Image.LANCZOS)
    im.save(p.with_suffix(".webp"), quality=84)
PY

# images: copy the logo and screenshots, and build the gallery on the landing page
mkdir -p "$OUT/assets/images"
shopt -s nullglob
for f in assets/images/*.png assets/images/*.jpg; do cp "$f" "$OUT/assets/images/"; done
GALLERY="$(for f in assets/images/screenshot-*.png; do
  b="$(basename "$f")"
  printf '<a href="assets/images/%s"><img loading="lazy" src="assets/images/%s" alt="SHEAradio in a terminal: %s"></a>\n' "$b" "$b" "$(basename "${b#screenshot-}" .png)"
done)"
python3 - "$VERSION" "$GALLERY" "$OUT" <<'PY'
import sys
version, gallery, out = sys.argv[1:4]
s = open("site/index.html", encoding="utf-8").read()
open(f"{out}/index.html", "w", encoding="utf-8").write(s.replace("@VERSION@", version).replace("@GALLERY@", gallery))
PY

pandoc README.md -f gfm -s --toc --toc-depth=2 \
  --metadata title="SHEAradio documentation" --metadata lang=en \
  -c style.css -B site/nav.html -o "$OUT/docs.html"
pandoc CHANGELOG.md -f gfm -s \
  --metadata title="SHEAradio changelog" --metadata lang=en \
  -c style.css -B site/nav.html -o "$OUT/changelog.html"

cp LICENSE "$OUT/LICENSE.txt"
touch "$OUT/.nojekyll"
echo "Built site for SHEAradio ${VERSION} in ${OUT}/"
