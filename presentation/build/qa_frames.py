"""QA helper: a contact sheet of frames from one GIF.

  .venv/bin/python qa_frames.py g4_ours 1.0 5.5 7.8 10.5     (times in seconds)
  .venv/bin/python qa_frames.py g4_ours                        (6 evenly spaced frames)

Writes presentation/build/qa/<name>-sheet.png (2 columns, frames at half size, time stamped).
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw

from gifkit import FPS

HERE = Path(__file__).resolve().parent


def sheet(name, times):
    gif = Image.open(HERE.parent / "gifs" / f"{name}.gif")
    n = gif.n_frames
    if not times:
        times = [0.5, 2, 4, 6, 8, 10]
    starts, acc = [], 0
    for i in range(n):
        gif.seek(i)
        starts.append(acc)
        acc += gif.info.get("duration", 80)
    frames = []
    for t in times:
        idx = max(i for i, s in enumerate(starts) if s <= t * 1000)
        gif.seek(idx)
        f = gif.convert("RGB")
        f = f.resize((f.width // 2, f.height // 2), Image.LANCZOS)
        ImageDraw.Draw(f).text((8, f.height - 18), f"t={t:.1f}s", fill="#B8322A")
        frames.append(f)
    cols = 2
    rows = (len(frames) + 1) // 2
    w, h = frames[0].size
    out = Image.new("RGB", (cols * w + 12, rows * h + 6 * rows), "#888888")
    for i, f in enumerate(frames):
        out.paste(f, ((i % cols) * (w + 12), (i // cols) * (h + 6)))
    path = HERE / "qa" / f"{name}-sheet.png"
    path.parent.mkdir(exist_ok=True)
    out.save(path)
    print(path)


if __name__ == "__main__":
    sheet(sys.argv[1], [float(x) for x in sys.argv[2:]])
