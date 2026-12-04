"""Count wrapped lines with the real IBM Plex Sans metrics, for deck.js.

stdin: JSON list of {"text": str, "size": points, "width": inches, "weight": "Regular" | "Bold"}
stdout: JSON list of line counts.
"""

import json
import sys
from pathlib import Path

from PIL import ImageFont

FONT = Path(__file__).resolve().parent / "fonts" / "IBMPlexSans-var.ttf"
_cache = {}


def font(size, weight):
    key = (size, weight)
    if key not in _cache:
        f = ImageFont.truetype(str(FONT), size * 10)       # 10 px per point, for precision
        f.set_variation_by_name(weight)
        _cache[key] = f
    return _cache[key]


def lines(text, size, width, weight="Regular"):
    f = font(size, weight)
    limit = width * 72 * 10 * 0.97                          # small safety margin for renderer differences
    count = 0
    for para in str(text).split("\n"):
        count += 1
        line = ""
        for word in para.split():
            trial = f"{line} {word}".strip()
            if f.getlength(trial) <= limit:
                line = trial
            else:
                count += 1 if line else 0
                line = word
    return count


if __name__ == "__main__":
    jobs = json.load(sys.stdin)
    print(json.dumps([lines(j["text"], j["size"], j["width"], j.get("weight", "Regular")) for j in jobs]))
