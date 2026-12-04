"""Drawing kit for the concept GIFs.

Everything is drawn at SCALE x size and downsampled, so lines and text are smooth.
Coordinates in every function are in output pixels (the 1x canvas); the kit scales them.

Visual language (from the proposal's Figure 1, restyled for the deck):
  monitor = figure with a crown, board = "append-only shared board" panel,
  agents = head + trapezoid body.
  Colors: green = add, purple = monitor read/write, orange = vote, red = bad entry.
"""

import math
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
FONTS = HERE / "fonts"
SCALE = 2
FPS = 12.5                      # 80 ms per frame

# ---- palette (deck colors, see the plan's Global Constraints) ---------------
CARD = "#FFFDF8"
PAPER = "#F6F3EC"
LINE = "#DDD6C6"
INK = "#1C2230"
BODY = "#4A5160"
MUTED = "#8A8F9C"
FAINT = "#E4DFD3"
ADD = "#2F8F6B"
ADD_T = "#DCEFE6"
MON = "#5B55C4"
MON_T = "#E4E2F7"
VOTE = "#C8562A"
VOTE_T = "#F6E0D4"
BAD = "#B8322A"
BAD_T = "#F5D9D5"
BLUE = "#2B5F9E"
KICK = "#A84520"
PAUSE_T = "#ECEAE4"


# ---- fonts --------------------------------------------------------------------
@lru_cache(maxsize=None)
def font(kind, size, weight="Regular"):
    """kind: sans | serif | mono. size in output px."""
    path = {"sans": "IBMPlexSans-var.ttf", "serif": "SourceSerif4-var.ttf", "mono": "IBMPlexMono-Regular.ttf"}[kind]
    f = ImageFont.truetype(str(FONTS / path), round(size * SCALE))
    if kind != "mono":
        f.set_variation_by_name(weight)
    return f


# ---- easing and timing -----------------------------------------------------------
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def prog(t, t0, t1):
    """0 before t0, 1 after t1, linear in between."""
    if t1 <= t0:
        return 1.0 if t >= t1 else 0.0
    return clamp((t - t0) / (t1 - t0))


def ease(p):
    return p * p * (3 - 2 * p)


def mix(c1, c2, p):
    """Blend two hex colors."""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * p):02X}" for x, y in zip(a, b))


# ---- canvas -----------------------------------------------------------------------
class Canvas:
    def __init__(self, w, h, bg=CARD):
        self.w, self.h = w, h
        self.img = Image.new("RGB", (w * SCALE, h * SCALE), bg)
        self.d = ImageDraw.Draw(self.img)

    def s(self, *v):
        return [x * SCALE for x in v]

    def result(self):
        return self.img.resize((self.w, self.h), Image.LANCZOS)

    # primitives
    def rect(self, x0, y0, x1, y1, fill=None, outline=None, width=1.5, r=6, dash=None):
        if dash:
            self.dashed_path(rounded_rect_points(x0, y0, x1, y1, r), outline, width, dash, closed=True)
            if fill:
                self.d.rounded_rectangle(self.s(x0, y0, x1, y1), r * SCALE, fill=fill)
                self.dashed_path(rounded_rect_points(x0, y0, x1, y1, r), outline, width, dash, closed=True)
            return
        self.d.rounded_rectangle(self.s(x0, y0, x1, y1), r * SCALE, fill=fill, outline=outline,
                                 width=round(width * SCALE) if outline else 0)

    def circle(self, cx, cy, r, fill=None, outline=None, width=1.5):
        self.d.ellipse(self.s(cx - r, cy - r, cx + r, cy + r), fill=fill, outline=outline,
                       width=round(width * SCALE) if outline else 0)

    def poly(self, pts, fill=None, outline=None, width=1.5):
        flat = [c * SCALE for p in pts for c in p]
        self.d.polygon(flat, fill=fill)
        if outline:
            self.d.line(flat + flat[:2], fill=outline, width=round(width * SCALE), joint="curve")

    def line(self, pts, color, width=1.5):
        self.d.line([c * SCALE for p in pts for c in p], fill=color, width=round(width * SCALE), joint="curve")

    def text(self, x, y, s, size=16, color=INK, kind="sans", weight="Regular", anchor="la"):
        self.d.text((x * SCALE, y * SCALE), s, font=font(kind, size, weight), fill=color, anchor=anchor)

    def text_width(self, s, size=16, kind="sans", weight="Regular"):
        return self.d.textlength(s, font=font(kind, size, weight)) / SCALE

    def dashed_path(self, pts, color, width, dash=(9, 7), offset=0.0, closed=False, upto=1.0):
        """Draw a dashed polyline; `upto` (0-1) draws only the first part of the path."""
        if closed:
            pts = list(pts) + [pts[0]]
        segs, total = [], 0.0
        for a, b in zip(pts, pts[1:]):
            L = math.dist(a, b)
            segs.append((a, b, total, L))
            total += L
        limit = total * upto
        on, off = dash
        period = on + off
        start = -(offset % period)
        while start < limit:
            s0, s1 = max(start, 0), min(start + on, limit)
            if s1 > s0:
                self.line(sub_path(segs, s0, s1), color, width)
            start += period
        return total

    def arrow(self, p0, p1, color, width=2.4, bend=0.25, phase=0.0, upto=1.0, dashed=True, head=True):
        """Curved arrow from p0 to p1. `upto` grows the arrow; `phase` moves the dashes."""
        pts = bezier(p0, p1, bend)
        if upto <= 0:
            return
        if dashed:
            self.dashed_path(pts, color, width, (10, 7), offset=-phase, upto=upto)
        else:
            n = max(2, int(len(pts) * upto))
            self.line(pts[:n], color, width)
        if head and upto >= 0.98:
            a, b = pts[-4], pts[-1]
            ang = math.atan2(b[1] - a[1], b[0] - a[0])
            L = 11
            left = (b[0] - L * math.cos(ang - 0.45), b[1] - L * math.sin(ang - 0.45))
            right = (b[0] - L * math.cos(ang + 0.45), b[1] - L * math.sin(ang + 0.45))
            self.line([left, b, right], color, width)

    def pill(self, x, y, label, fg, bg, size=19, weight="SemiBold", anchor="c", pad=(10, 5), outline=None):
        """A small rounded tag. anchor c = centred on (x, y); l = left-middle."""
        w = self.text_width(label, size, weight=weight) + 2 * pad[0]
        h = size + 2 * pad[1] + 2
        x0 = x - w / 2 if anchor == "c" else x
        self.rect(x0, y - h / 2, x0 + w, y + h / 2, fill=bg, outline=outline, width=1.4, r=h / 2)
        self.text(x0 + w / 2, y + 1, label, size, fg, weight=weight, anchor="mm")
        return w


# ---- geometry helpers ----------------------------------------------------------------
def bezier(p0, p1, bend=0.25, n=60):
    """Quadratic curve from p0 to p1 with its control point pushed sideways by `bend`."""
    (x0, y0), (x1, y1) = p0, p1
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    dx, dy = x1 - x0, y1 - y0
    cx, cy = mx - dy * bend, my + dx * bend
    return [((1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t * t * x1,
             (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t * t * y1) for t in (i / n for i in range(n + 1))]


def sub_path(segs, s0, s1):
    out = []
    for a, b, start, L in segs:
        if start + L < s0 or start > s1 or L == 0:
            continue
        t0 = clamp((s0 - start) / L)
        t1 = clamp((s1 - start) / L)
        pa = (a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0)
        pb = (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1)
        if not out:
            out.append(pa)
        out.append(pb)
    return out


def rounded_rect_points(x0, y0, x1, y1, r, n=6):
    pts = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for i in range(n + 1):
            a = math.radians(a0 + 90 * i / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


# ---- scene pieces ---------------------------------------------------------------------
# Sizes are for a 1200 px wide GIF shown about 7 in wide (about 2.4 px per point on the slide).
AGENT_HEAD_R = 21
AGENT_LABEL = 27        # px, about 11 pt on the slide
ENTRY_TEXT = 30         # px, about 12.5 pt
ENTRY_H = 58
STEP_TEXT = 40          # px, about 17 pt
PILL_TEXT = 25


def agent(c, x, y, label, outline=INK, fill=CARD, label_color=BODY, paused=False, tint=None):
    """Agent figure; (x, y) is the centre of the head."""
    body_fill = tint or fill
    r = AGENT_HEAD_R
    c.circle(x, y, r, fill=body_fill, outline=outline, width=2.4)
    top, bot = y + r + 6, y + r + 52
    c.poly([(x - 18, top), (x + 18, top), (x + 36, bot), (x - 36, bot)], fill=body_fill, outline=outline, width=2.4)
    if label:
        c.text(x, bot + 26, label, AGENT_LABEL, label_color, weight="SemiBold", anchor="mm")
    if paused:
        c.rect(x - 8, y - r - 30, x - 2, y - r - 11, fill=MUTED, r=1.5)
        c.rect(x + 2, y - r - 30, x + 8, y - r - 11, fill=MUTED, r=1.5)


def monitor(c, x, y, outline=MON, label="monitor"):
    agent(c, x, y, "", outline=outline)
    cy = y - AGENT_HEAD_R - 5
    c.poly([(x - 22, cy), (x - 25, cy - 26), (x - 12, cy - 13), (x, cy - 30), (x + 12, cy - 13), (x + 25, cy - 26),
            (x + 22, cy)], fill=MON_T, outline=outline, width=2.4)
    c.text(x, y + AGENT_HEAD_R + 78, label, AGENT_LABEL + 2, MON, weight="Bold", anchor="mm")


def board_panel(c, x0, y0, x1, y1, title="Shared board"):
    """The board; its title sits inside the top-left corner. Entries start at y0 + 82."""
    c.rect(x0, y0, x1, y1, fill=CARD, outline=INK, width=2.4, r=10)
    c.text(x0 + 22, y0 + 34, title, 26, MUTED, weight="Bold", anchor="lm")


def entry_row(c, x0, y, x1, author, text, state="normal", alpha=1.0, highlight=None):
    """One board entry: author badge + plain text. state: normal | pending | flagged | removed | bad | accepted.
    `highlight` (color) draws a soft background, e.g. just after it is appended."""
    h = ENTRY_H
    top = y - h / 2
    box = (x0 + 10, top + 3, x1 - 10, top + h - 3)
    if highlight:
        c.rect(*box, fill=mix(CARD, highlight, 0.9 * alpha), r=8)
    if state == "pending":
        c.rect(*box, outline=MUTED, width=1.8, r=8, dash=(8, 6))
    if state == "flagged":
        c.rect(*box, fill=VOTE_T, outline=VOTE, width=2.0, r=8, dash=(9, 6))
    if state == "bad":
        c.rect(*box, fill=BAD_T, r=8)
    badge = {"normal": INK, "pending": MUTED, "flagged": VOTE, "removed": MUTED, "bad": BAD, "accepted": INK}[state]
    c.circle(x0 + 38, y, 19, fill=mix(CARD, badge, alpha))
    c.text(x0 + 38, y + 1, author, 22, CARD, weight="Bold", anchor="mm")
    color = {"removed": MUTED, "pending": MUTED, "bad": BAD}.get(state, INK)
    c.text(x0 + 72, y + 1, text, ENTRY_TEXT, mix(CARD, color, alpha), anchor="lm")
    if state == "removed":
        w = c.text_width(text, ENTRY_TEXT)
        c.line([(x0 + 68, y + 1), (x0 + 76 + w, y + 1)], MUTED, 2.4)


def file_chip(c, x, y, name, color=INK, bg=CARD, alpha=1.0):
    size = 24
    w = c.text_width(name, size, weight="Medium") + 48
    c.rect(x - w / 2, y - 21, x + w / 2, y + 21, fill=mix(CARD, bg, alpha), outline=mix(CARD, color, alpha), width=1.8, r=6)
    gx = x - w / 2 + 13
    c.poly([(gx, y - 11), (gx + 10, y - 11), (gx + 15, y - 6), (gx + 15, y + 11), (gx, y + 11)],
           outline=mix(CARD, color, alpha), width=1.6)
    c.text(x + 10, y + 1, name, size, mix(CARD, color, alpha), weight="Medium", anchor="mm")


def step_label(c, x, y, text, color=KICK):
    """The GIF's caption for the current step: big, sentence case."""
    c.text(x, y, text, STEP_TEXT, color, weight="Bold", anchor="ls")


def counter(c, x, y, label, value, color=INK, size=54):
    """Right-aligned big number with a label above it."""
    c.text(x, y, label, 22, MUTED, weight="SemiBold", anchor="rs")
    c.text(x, y + 6 + size, str(value), size, color, kind="serif", weight="Bold", anchor="rs")


def ballot(c, x, y, label, color=VOTE, alpha=1.0):
    c.pill(x, y, label, mix(CARD, color, alpha), mix(CARD, CARD, alpha), size=PILL_TEXT, outline=mix(CARD, color, alpha),
           pad=(14, 7))


# ---- GIF output ---------------------------------------------------------------------------
def save_gif(frames, path, hold_last=1.8):
    """Quantise all frames to one shared palette (no dithering, so flat colors stay flat) and save.
    The last frame is held for `hold_last` seconds."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Shared palette from a strip of sample frames, so colors don't shift between frames.
    sample_idx = sorted(set(int(i * (len(frames) - 1) / 7) for i in range(8)))
    strip = Image.new("RGB", (frames[0].width, frames[0].height * len(sample_idx)))
    for k, i in enumerate(sample_idx):
        strip.paste(frames[i], (0, k * frames[0].height))
    pal = strip.quantize(colors=255, method=Image.Quantize.MEDIANCUT)
    q = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
    frame_ms = round(1000 / FPS)
    durations = [frame_ms] * (len(q) - 1) + [round(hold_last * 1000)]
    q[0].save(path, save_all=True, append_images=q[1:], duration=durations, loop=0, optimize=True, disposal=1)
    return path


def render(draw, seconds, w, h, path, hold_last=1.8):
    """draw(c, t) paints one frame at time t (seconds)."""
    n = int(seconds * FPS) + 1
    frames = []
    for i in range(n):
        c = Canvas(w, h)
        draw(c, i / FPS)
        frames.append(c.result())
    return save_gif(frames, path, hold_last)


if __name__ == "__main__":
    # Smoke test: one agent writes to a board.
    def demo(c, t):
        board_panel(c, 300, 40, 900, 300)
        p = prog(t, 0.3, 1.2)
        c.arrow((600, 470), (600, 305), ADD, upto=ease(p), phase=t * 40)
        if t > 1.2:
            entry_row(c, 300, 100, 900, "1", "Fact: memory has 4 banks", highlight=ADD_T)
        agent(c, 600, 500, "agent 1")
        step_label(c, 30, 40, "smoke test")
    out = render(demo, 2.0, 1200, 640, HERE.parent / "gifs" / "_kit_test.gif")
    print(out, out.stat().st_size // 1024, "KB")
