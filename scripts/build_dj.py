#!/usr/bin/env python3
"""Record DJ Shea's stock lines into shearadio/data/dj. Needs `pip install kokoro-onnx`, the kokoro model (shearadio voice install) and ffmpeg."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from shearadio.dj import CLIPS, Kokoro, broadcast, spell  # noqa: E402
from shearadio.dsp import RATE  # noqa: E402

out = ROOT / "shearadio" / "data" / "dj"
out.mkdir(exist_ok=True)
v = Kokoro()
for f in out.glob("*.mp3"):
    if f.stem not in CLIPS:
        f.unlink()
for name, text in CLIPS.items():
    if (out / f"{name}.mp3").exists() if sys.argv[1:] == ["new"] else sys.argv[1:] and name.rstrip("0123456789") not in sys.argv[1:]:
        continue
    x = broadcast(*v(spell(text)))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(RATE), "-ac", "1", "-i", "-", "-ar", "24000", "-b:a", "40k", str(out / f"{name}.mp3")], input=x.tobytes(), check=True)
    print(name, f"{len(x) / RATE:.1f}s")
