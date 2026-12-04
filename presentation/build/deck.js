// Builds presentation/event-triggered-voting.pptx from presentation/slides.yaml.
//
// Words live in slides.yaml. This file only decides how each layout looks.
// Style is copied from the Project 1 deck (No-Op Validity in τ²-bench): sizes and positions in inches,
// on a 13.333 x 7.5 in slide.
//
//   node deck.js

const fs = require("fs");
const path = require("path");
const yaml = require("js-yaml");
const pptxgen = require("pptxgenjs");

const ROOT = path.resolve(__dirname, "..");
const OUT = path.join(ROOT, "event-triggered-voting.pptx");
const GIFS = path.join(ROOT, "gifs");
const GIF_ASPECT = 1200 / 790;

// ---- style -------------------------------------------------------------------------------------------
const F = { serif: "Source Serif 4", sans: "IBM Plex Sans", mono: "IBM Plex Mono" };
const C = {
  navy: "1C2230", paper: "F6F3EC", card: "FFFDF8", cardLine: "DDD6C6", cardMuted: "EBE6DA",
  kicker: "A84520", kickerDark: "E9A07E", blue: "2B5F9E", orange: "C8562A", body: "4A5160",
  onDark: "C9CFDB", muted: "6B7180", tint: "DCE6F2",
  add: "2F8F6B", mon: "5B55C4", bad: "B8322A",
};
const X = 0.89;            // left margin
const R = 12.44;           // right edge of content
const CW = R - X;          // content width
const TOP = 2.2;           // first content line under the title
const BOTTOM = 6.97;       // last content line

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";
pres.author = "Hammad Farooqi · Vatsal Parikh";
pres.title = "Event-Triggered Voting on Shared Agent Context";
pres.theme = { headFontFace: F.serif, bodyFontFace: F.sans };

// ---- helpers ------------------------------------------------------------------------------------------
function text(slide, value, o) {
  slide.addText(value, {
    isTextBox: true, margin: 0, valign: "top", fontFace: F.sans, color: C.body, fontSize: 16,
    paraSpaceAfter: 0, ...o,
  });
}

function card(slide, x, y, w, h, fill = C.card, line = C.cardLine) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x, y, w, h, rectRadius: 0.06, fill: { color: fill }, line: line ? { color: line, width: 0.75 } : { type: "none" },
  });
}

function accentLine(slide, x, y) {
  slide.addShape(pres.shapes.RECTANGLE, { x, y, w: 1.11, h: 0.06, fill: { color: C.orange }, line: { type: "none" } });
}

// Height of wrapped text, in inches (width in inches, size in points). Line counts come from the real
// IBM Plex Sans metrics (build/measure.py), so spacing between blocks is exact.
const { execFileSync } = require("child_process");
const PY = path.join(__dirname, ".venv", "bin", "python");
function measureLines(jobs) {
  const out = execFileSync(PY, [path.join(__dirname, "measure.py")], { input: JSON.stringify(jobs) });
  return JSON.parse(out);
}
function textHeight(value, width, size, lineSpacing = 1.25) {
  return (measureLines([{ text: String(value), size, width }])[0] * size * lineSpacing) / 72;
}

// Body text from slides.yaml: each line is a paragraph, "- " starts a bullet, **text** is bold.
// Returns pptxgenjs runs and the height the text needs at this width and size.
const BULLET_INDENT = 14;   // points
function richBody(body, width, size, o = {}, lineSpacing = 1.25) {
  const lines = String(body).replace(/\s+$/, "").split("\n");
  const runs = [], jobs = [];
  lines.forEach((line, k) => {
    const bullet = /^\s*- /.test(line);
    const content = bullet ? line.replace(/^\s*- /, "") : line;
    const parts = content.split(/(\*\*[^*]+\*\*)/).filter((p) => p !== "");
    if (!parts.length) parts.push(" ");
    parts.forEach((part, i) => {
      const bold = /^\*\*.*\*\*$/.test(part);
      const opts = { ...o, bold: bold || !!o.bold };
      if (i === 0) opts.bullet = bullet ? { indent: BULLET_INDENT } : false;
      if (i === parts.length - 1 && k < lines.length - 1) opts.breakLine = true;
      runs.push({ text: bold ? part.slice(2, -2) : part, options: opts });
    });
    jobs.push({ text: content.replace(/\*\*/g, ""), size, width: width - (bullet ? BULLET_INDENT / 72 + 0.05 : 0) });
  });
  const count = measureLines(jobs).reduce((a, b) => a + b, 0);
  return { runs, height: (count * size * lineSpacing) / 72 };
}

// "TBD" is always shown in the accent color, so open items stand out.
function runsWithTbd(value, o) {
  const parts = String(value).split(/(TBD)/);
  return parts.filter((p) => p).map((p) => ({ text: p, options: p === "TBD" ? { ...o, color: C.orange, bold: true } : o }));
}

function lightFrame(slide, s) {
  slide.background = { color: C.paper };
  text(slide, s.kicker, { x: X, y: 0.89, w: CW, h: 0.26, fontSize: 12, bold: true, color: C.kicker, charSpacing: 1 });
  text(slide, s.title, { x: X, y: 1.29, w: CW, h: 0.6, fontSize: 36, bold: true, color: C.navy, fontFace: F.serif });
}

function pointList(slide, points, x, y, w) {
  for (const p of points) {
    text(slide, p.head, { x, y, w, h: 0.3, fontSize: 16, bold: true, color: C.navy });
    y += 0.34;
    const body = richBody(p.body, w, 14);
    const h = body.height;
    text(slide, body.runs, { x, y, w, h, fontSize: 14, color: C.body, lineSpacingMultiple: 1.05 });
    y += h + 0.26;
  }
  return y;
}

// ---- results helpers -------------------------------------------------------------------------------------
// Values in the results slides are numbers, or "TBD" until the runs are in. TBD shows in orange, and a bar
// with no number is drawn as an empty dashed track.
const isNum = (v) => typeof v === "number" && isFinite(v);
function fmt(v, unit = "") {
  if (typeof v === "string" && v !== "TBD") return v;   // free text, e.g. "6 to 9 per run"
  if (!isNum(v)) return "TBD";
  const n = unit === "$" && v !== 0 ? v.toFixed(2) : Number.isInteger(v) ? String(v) : v.toFixed(1);
  return unit === "$" ? "$" + n : unit ? n + " " + unit : n;
}
function valueText(slide, v, unit, o) {
  text(slide, runsWithTbd(fmt(v, unit), { fontSize: o.fontSize, bold: true, color: o.color || C.navy }), o);
}
// A horizontal bar: a track of width w, filled to frac (0..1) in color. frac null = no data yet.
function bar(slide, x, y, w, h, frac, color) {
  if (frac === null) {
    slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: h / 2, fill: { color: C.card },
      line: { color: C.cardLine, width: 1, dashType: "dash" } });
    return;
  }
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: h / 2, fill: { color: C.cardMuted },
    line: { type: "none" } });
  if (frac > 0) slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: Math.max(h, w * Math.min(1, frac)), h,
    rectRadius: h / 2, fill: { color }, line: { type: "none" } });
}
function smallCaps(slide, value, o) {
  text(slide, String(value).toUpperCase(), { h: 0.24, fontSize: 11, bold: true, color: C.muted, charSpacing: 1, ...o });
}
function arrowLine(slide, x, y, w, h) {
  slide.addShape(pres.shapes.LINE, { x, y, w, h, line: { color: C.muted, width: 1.5, endArrowType: "triangle" } });
}

// One example, read left to right: the entry as posted, the monitor's verdict, the vote.
// c: { entry: {author, text, rationale}, monitor: {verdict, reason}, vote: {tally, ballots: [{agent, choice, reason}]} }
function caseCards(slide, c, x, y, w, h) {
  const verdictColor = (v) => (/flag|remove|reject/i.test(v) ? C.orange : /pass|keep/i.test(v) ? C.add : C.muted);
  const pillW = (label) => Math.max(0.7, String(label).length * 0.1 + 0.3);
  const pill = (px, py, label, color) => {
    const pw = pillW(label);
    slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: px, y: py, w: pw, h: 0.3, rectRadius: 0.15,
      fill: { color }, line: { type: "none" } });
    text(slide, String(label).toUpperCase(), { x: px, y: py + 0.05, w: pw, h: 0.22, align: "center", charSpacing: 1,
      fontSize: 11, bold: true, color: C.card });
  };
  const quote = (v) => (v === "TBD" || v == null ? "TBD" : "“" + v + "”");
  const gap = 0.42, pad = 0.2;
  const bw = (w - 2 * gap) / 3;
  const boxes = [0, 1, 2].map((i) => ({ x: x + i * (bw + gap), y, w: bw, h }));
  [0, 1].forEach((i) => arrowLine(slide, boxes[i].x + bw + 0.06, y + h / 2, gap - 0.12, 0));
  // 1 · the entry
  let b = boxes[0];
  card(slide, b.x, b.y, b.w, b.h);
  smallCaps(slide, "The entry", { x: b.x + pad, y: b.y + 0.16, w: b.w - 2 * pad });
  text(slide, runsWithTbd(String(c.entry.author), { fontSize: 12, bold: true, color: C.muted }),
    { x: b.x + pad, y: b.y + 0.46, w: b.w - 2 * pad, h: 0.22 });
  const textH = Math.min(0.75, (b.h - 1.1) / 2);          // the entry text and the rationale share the space
  text(slide, runsWithTbd(String(c.entry.text), { fontSize: 15, bold: true, color: C.navy }),
    { x: b.x + pad, y: b.y + 0.7, w: b.w - 2 * pad, h: textH });
  smallCaps(slide, "Rationale", { x: b.x + pad, y: b.y + 0.78 + textH, w: b.w - 2 * pad, fontSize: 10 });
  text(slide, runsWithTbd(quote(c.entry.rationale), { fontSize: 13, italic: true, color: C.body }),
    { x: b.x + pad, y: b.y + 1.02 + textH, w: b.w - 2 * pad, h: Math.max(0.3, b.h - 1.14 - textH) });
  // 2 · the monitor
  b = boxes[1];
  card(slide, b.x, b.y, b.w, b.h);
  smallCaps(slide, "The monitor", { x: b.x + pad, y: b.y + 0.16, w: 1.6, color: C.mon });
  pill(b.x + b.w - pad - pillW(c.monitor.verdict), b.y + 0.12, c.monitor.verdict, verdictColor(c.monitor.verdict));
  text(slide, runsWithTbd(quote(c.monitor.reason), { fontSize: 13, italic: true, color: C.body }),
    { x: b.x + pad, y: b.y + 0.56, w: b.w - 2 * pad, h: b.h - 0.7 });
  // 3 · the vote
  b = boxes[2];
  card(slide, b.x, b.y, b.w, b.h);
  smallCaps(slide, "The vote", { x: b.x + pad, y: b.y + 0.16, w: 1.4, color: C.orange });
  text(slide, runsWithTbd(String(c.vote.tally), { fontSize: 13, bold: true, color: C.navy }),
    { x: b.x + 1.2, y: b.y + 0.14, w: b.w - 1.2 - pad, h: 0.26, align: "right" });
  const ballots = c.vote.ballots || [];
  const rowH = Math.min(1.0, (b.h - 0.6) / Math.max(1, ballots.length));
  ballots.forEach((bl, i) => {
    const by = b.y + 0.56 + i * rowH;
    text(slide, [
      ...runsWithTbd(bl.agent + "  ", { fontSize: 12, bold: true, color: C.navy }),
      ...runsWithTbd(String(bl.choice).toUpperCase(), { fontSize: 12, bold: true, color: verdictColor(bl.choice) }),
    ], { x: b.x + pad, y: by, w: b.w - 2 * pad, h: 0.22 });
    text(slide, runsWithTbd(quote(bl.reason), { fontSize: 12, italic: true, color: C.body }),
      { x: b.x + pad, y: by + 0.24, w: b.w - 2 * pad, h: rowH - 0.3 });
  });
}

// The "why" strip under an example, and the run it came from.
function whyStrip(slide, why, source, y) {
  card(slide, X, y, CW, 0.62, C.navy, null);
  smallCaps(slide, "Why", { x: X + 0.25, y: y + 0.2, w: 0.7, color: C.kickerDark });
  text(slide, runsWithTbd(String(why), { fontSize: 15, color: C.paper }), { x: X + 0.95, y: y + 0.17, w: CW - 1.2, h: 0.3 });
  if (source) text(slide, runsWithTbd("Run: " + source, { fontSize: 10, italic: true, color: C.muted }),
    { x: X, y: y + 0.68, w: CW, h: 0.2, align: "right" });
}

// ---- layouts --------------------------------------------------------------------------------------------
const layouts = {
  title(slide, s) {
    slide.background = { color: C.navy };
    accentLine(slide, X, 1.88);
    text(slide, s.kicker, { x: X, y: 2.21, w: 11.9, h: 0.26, fontSize: 12, bold: true, color: C.kickerDark, charSpacing: 1 });
    text(slide, s.title, { x: X, y: 2.72, w: 11.9, h: 2.65, fontSize: 60, bold: true, color: C.paper, fontFace: F.serif,
      lineSpacingMultiple: 0.95 });
    text(slide, s.subtitle, { x: X, y: 5.63, w: 11.9, h: 0.42, fontSize: 22, color: C.onDark });
    text(slide, s.authors, { x: X, y: 6.3, w: 11.9, h: 0.34, fontSize: 16, color: C.paper });
  },

  // The last slide: a big title on navy, an accent line under it, and one short line below.
  closing(slide, s) {
    slide.background = { color: C.navy };
    text(slide, s.title, { x: X, y: 3.3, w: CW, h: 1.1, fontSize: 60, bold: true, color: C.paper, fontFace: F.serif });
    accentLine(slide, X, 4.53);
    if (s.subtitle) text(slide, s.subtitle, { x: X, y: 4.83, w: CW, h: 0.32, fontSize: 16, color: C.onDark });
  },

  divider(slide, s) {
    slide.background = { color: C.navy };
    text(slide, s.number, { x: X, y: 2.28, w: 11.9, h: 0.86, fontSize: 60, bold: true, color: C.kickerDark, fontFace: F.serif });
    text(slide, s.title, { x: X, y: 3.4, w: 11.9, h: 0.9, fontSize: 60, bold: true, color: C.paper, fontFace: F.serif });
    accentLine(slide, X, 4.55);
    text(slide, s.subtitle, { x: X, y: 4.88, w: 11.9, h: 0.36, fontSize: 16, color: C.onDark });
  },

  // A GIF in a card on the left; points (and an optional example card) on the right.
  gif(slide, s) {
    lightFrame(slide, s);
    const gw = 6.8, gh = gw / GIF_ASPECT;
    card(slide, X, TOP, gw, gh);
    slide.addImage({ path: path.join(GIFS, s.gif), x: X + 0.04, y: TOP + 0.03, w: gw - 0.08, h: gh - 0.06,
      altText: s.title });
    const cx = X + gw + 0.36, cw = R - cx;
    let y = pointList(slide, s.points || [], cx, TOP + 0.02, cw);
    if (s.example) {
      const body = richBody(s.example.body, cw - 0.4, 14);
      const bodyH = body.height;
      const h = 0.25 + 0.3 + bodyH + 0.22;
      const ey = Math.max(y, TOP + gh - h - (s.source ? 0.4 : 0));
      card(slide, cx, ey, cw, h, C.navy, null);
      text(slide, s.example.head.toUpperCase(), { x: cx + 0.2, y: ey + 0.2, w: cw - 0.4, h: 0.26, fontSize: 12, bold: true,
        color: C.kickerDark, charSpacing: 1 });
      text(slide, body.runs, { x: cx + 0.2, y: ey + 0.52, w: cw - 0.4, h: bodyH, fontSize: 14, color: C.paper,
        lineSpacingMultiple: 1.05 });
    }
    if (s.source) {
      text(slide, s.source, { x: cx, y: TOP + gh - 0.24, w: cw, h: 0.24, fontSize: 11, italic: true, color: C.muted });
    }
  },

  // The hypothesis, then two timelines on one wall-clock axis: every vote pauses the team, so the row that
  // votes on every write runs longer. Drawn with native shapes, so it stays editable.
  question(slide, s) {
    lightFrame(slide, s);
    const hyp = richBody(s.hypothesis, CW, 20);
    text(slide, hyp.runs, { x: X, y: TOP, w: CW, h: hyp.height, fontSize: 20, color: C.body });

    const t = s.timelines, v = t.vote_length || 1.4;
    const ty = TOP + hyp.height + 0.12, th = BOTTOM - ty;
    card(slide, X, ty, CW, th);
    const labelW = 3.25, x0 = X + 0.35 + labelW, xMax = R - 0.45;
    const rows = t.rows.map((row) => {
      const votes = row.mode === "every" ? t.writes : (t.flagged || []).length;
      return { ...row, votes, total: t.writes + votes * v };
    });
    const scale = (xMax - x0) / Math.max(...rows.map((r) => r.total));
    const ay = ty + th - 0.78;                       // time axis
    const rowY = rows.map((_, r) => ty + 0.9 + r * ((ay - 0.7 - (ty + 0.9)) / Math.max(1, rows.length - 1)));
    const ends = [];
    rows.forEach((row, r) => {
      const y = rowY[r];
      text(slide, row.label, { x: X + 0.35, y: y - 0.36, w: labelW - 0.15, h: 0.34, fontSize: 18, bold: true, color: C.navy });
      text(slide, `${row.votes} vote${row.votes === 1 ? "" : "s"} of all agents`, { x: X + 0.35, y: y + 0.03, w: labelW - 0.15,
        h: 0.3, fontSize: 14, bold: true, color: C.orange });
      const end = x0 + row.total * scale;
      ends.push(end);
      slide.addShape(pres.shapes.LINE, { x: x0, y, w: end - x0, h: 0, line: { color: C.cardLine, width: 2 } });
      let cursor = 0;
      for (let i = 0; i < t.writes; i++) {
        const bad = (t.flagged || []).includes(i + 1);
        const cx = x0 + (cursor + 0.5) * scale;
        slide.addShape(pres.shapes.OVAL, { x: cx - 0.13, y: y - 0.13, w: 0.26, h: 0.26,
          fill: { color: bad ? C.bad : C.add }, line: { type: "none" } });
        cursor += 1;
        if (row.mode === "every" || bad) {
          slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x0 + cursor * scale + 0.03, y: y - 0.19,
            w: v * scale - 0.06, h: 0.38, rectRadius: 0.05, fill: { color: C.orange }, line: { type: "none" } });
          cursor += v;
        }
      }
      // finish mark
      slide.addShape(pres.shapes.LINE, { x: end, y: y - 0.3, w: 0, h: 0.6, line: { color: C.navy, width: 2 } });
      text(slide, "done", { x: end - 0.5, y: y - 0.58, w: 1, h: 0.24, fontSize: 12, bold: true, color: C.navy, align: "center" });
    });
    // time saved: from the short row's finish to the long row's finish
    if (rows.length === 2 && ends[1] < ends[0] - 0.5) {
      const y = rowY[1];
      slide.addShape(pres.shapes.LINE, { x: ends[0], y: rowY[0] + 0.3, w: 0, h: y - rowY[0] - 0.3,
        line: { color: C.muted, width: 1, dashType: "dash" } });
      slide.addShape(pres.shapes.LINE, { x: ends[1] + 0.08, y, w: ends[0] - ends[1] - 0.08, h: 0,
        line: { color: C.add, width: 2, dashType: "dash", beginArrowType: "none", endArrowType: "none" } });
      text(slide, "wall-clock time saved", { x: ends[1] + 0.1, y: y + 0.1, w: ends[0] - ends[1] - 0.2, h: 0.3,
        fontSize: 14, bold: true, color: C.add, align: "center" });
    }
    // time axis
    slide.addShape(pres.shapes.LINE, { x: x0, y: ay, w: xMax - x0, h: 0,
      line: { color: C.muted, width: 1.25, endArrowType: "triangle" } });
    text(slide, "wall-clock time", { x: xMax - 2.2, y: ay + 0.08, w: 2.2, h: 0.26, fontSize: 12, color: C.muted, align: "right" });
    // legend
    const ly = ty + th - 0.42;
    const items = [["write", C.add, "dot"], ["bad write", C.bad, "dot"], ["vote of all agents (every agent pauses)", C.orange, "block"]];
    let lx = X + 0.35;
    for (const [label, color, kind] of items) {
      if (kind === "block") {
        slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: lx, y: ly + 0.03, w: 0.36, h: 0.24, rectRadius: 0.04,
          fill: { color }, line: { type: "none" } });
      } else {
        slide.addShape(pres.shapes.OVAL, { x: lx + 0.08, y: ly + 0.05, w: 0.2, h: 0.2, fill: { color }, line: { type: "none" } });
      }
      const w = label.length * 0.095 + 0.1;
      text(slide, label, { x: lx + 0.46, y: ly, w, h: 0.3, fontSize: 14, color: C.body });
      lx += 0.46 + w + 0.35;
    }
  },

  // The experiment grid (native shapes) with setup and metrics cards under it.
  design(slide, s) {
    lightFrame(slide, s);
    const labelW = 2.55, gap = 0.08;
    const colW = (CW - labelW - gap * s.columns.length) / s.columns.length;
    // The setup and metrics cards are as tall as their longer list; the grid rows share the rest (0.56 to 1.0 in).
    const itemsMax = Math.max(s.setup.items.length, s.metrics.items.length);
    const boxH = 0.52 + itemsMax * (14 * 1.25 + 4) / 72 + 0.22, boxGap = 0.3;
    const headH = 0.68, nRows = s.rows.length;
    const rowH = Math.max(0.56, Math.min(1.0, (BOTTOM - TOP - headH - boxGap - boxH) / nRows - gap));
    s.columns.forEach((col, i) => {
      const x = X + labelW + gap + i * (colW + gap);
      const ours = col.head.startsWith("Ours");
      card(slide, x, TOP, colW, headH, ours ? C.navy : C.cardMuted, null);
      text(slide, col.head, { x: x + 0.14, y: TOP + 0.1, w: colW - 0.28, h: 0.28, fontSize: 14, bold: true,
        color: ours ? C.paper : C.navy });
      text(slide, col.body, { x: x + 0.14, y: TOP + 0.4, w: colW - 0.28, h: 0.24, fontSize: 12,
        color: ours ? C.onDark : C.body });
    });
    s.rows.forEach((row, r) => {
      const y = TOP + headH + gap + r * (rowH + gap);
      const ly = y + (rowH - 0.53) / 2;        // the label block (0.53 in) is centred on its row
      text(slide, row.head, { x: X, y: ly + 0.05, w: labelW - 0.2, h: 0.26, fontSize: 14, bold: true, color: C.navy });
      text(slide, runsWithTbd(row.body, { fontSize: 12, color: C.body }),
        { x: X, y: ly + 0.31, w: labelW - 0.1, h: 0.22 });
      s.columns.forEach((col, i) => {
        const x = X + labelW + gap + i * (colW + gap);
        card(slide, x, y, colW, rowH, col.head.startsWith("Ours") ? "F1F4F9" : C.card);
      });
    });
    const by = TOP + headH + gap + nRows * (rowH + gap) - gap + boxGap;
    const bw = (CW - 0.3) / 2;
    [[s.setup, X, C.blue], [s.metrics, X + bw + 0.3, C.kicker]].forEach(([box, x, color]) => {
      card(slide, x, by, bw, boxH);
      text(slide, box.head.toUpperCase(), { x: x + 0.25, y: by + 0.2, w: bw - 0.5, h: 0.26, fontSize: 12, bold: true,
        color, charSpacing: 1 });
      const o = { fontSize: 14, color: C.body };
      const paras = [];
      box.items.forEach((item, k) => {
        const runs = runsWithTbd(item, o);
        runs[0].options = { ...runs[0].options, bullet: { indent: 14 } };
        if (k < box.items.length - 1) runs[runs.length - 1].options = { ...runs[runs.length - 1].options, breakLine: true };
        paras.push(...runs);
      });
      text(slide, paras, { x: x + 0.25, y: by + 0.52, w: bw - 0.5, h: boxH - 0.62, paraSpaceAfter: 4 });
    });
  },

  // Main bullets, each with sub-bullets: `items: [{head, body}]`; each line of body is one sub-bullet.
  // Each item is one text box; the items are spaced evenly from the top of the content area.
  bullets(slide, s) {
    lightFrame(slide, s);
    const HEAD = 22, SUB = 17, IND = 0.34, SUB_IND = 2 * IND, SUB_GAP = 6;   // sizes in pt, indents in in
    const items = s.items.map((it) => {
      const subs = String(it.body || "").replace(/\s+$/, "").split("\n").filter((l) => l.trim());
      const jobs = [{ text: it.head, size: HEAD, width: CW - IND, weight: "Bold" },
        ...subs.map((l) => ({ text: l.replace(/\*\*/g, ""), size: SUB, width: CW - SUB_IND }))];
      const n = measureLines(jobs);
      const h = (n[0] * HEAD * 1.2 + subs.reduce((a, _, k) => a + n[k + 1] * SUB * 1.25 + SUB_GAP + 2, 0)) / 72;
      return { ...it, subs, h };
    });
    const total = items.reduce((a, it) => a + it.h, 0);
    const gap = Math.min(0.32, (BOTTOM - TOP - total) / Math.max(1, items.length - 1));
    let y = TOP + 0.05;
    for (const it of items) {
      const runs = [{ text: it.head, options: { fontSize: HEAD, bold: true, color: C.navy, lineSpacingMultiple: 1.0,
        bullet: { characterCode: "25AA", indent: IND * 72 }, breakLine: it.subs.length > 0 } }];
      it.subs.forEach((line, k) => {
        richBody(line, CW - SUB_IND, SUB, {}).runs.forEach((r, i, arr) => {
          const o = { ...r.options, fontSize: SUB, color: C.body, indentLevel: 1, paraSpaceBefore: SUB_GAP };
          o.bullet = i === 0 ? { indent: IND * 72 } : undefined;   // pptxgenjs: level-1 margin = 2 x indent
          if (i === arr.length - 1 && k < it.subs.length - 1) o.breakLine = true;
          runs.push({ text: r.text, options: o });
        });
      });
      text(slide, runs, { x: X, y, w: CW, h: it.h });
      y += it.h + gap;
    }
  },

  // Results 1: for each task, the poisoned writes posted and how many each defense removed, with how many
  // peers saw or copied them first. One panel per task, stacked.
  removal(slide, s) {
    lightFrame(slide, s);
    const tasks = s.tasks, gapP = 0.2, footH = s.takeaway ? 0.45 : 0;
    const ph = (BOTTOM - TOP - footH - gapP * (tasks.length - 1)) / tasks.length;
    const nameW = 2.3, colW = 1.45, pad = 0.3;
    const showExp = tasks.some((t) => t.rows.some((r) => r.exposed !== undefined));
    const nCols = showExp ? 2 : 1;
    tasks.forEach((t, k) => {
      const py = TOP + k * (ph + gapP);
      card(slide, X, py, CW, ph);
      text(slide, [{ text: t.name, options: { fontSize: 16, bold: true, color: C.navy } },
        { text: "     poisoned writes posted: ", options: { fontSize: 13, color: C.body } },
        ...runsWithTbd(fmt(t.posted), { fontSize: 13, bold: true, color: C.bad })],
      { x: X + pad, y: py + 0.18, w: CW - 2 * pad - nCols * colW, h: 0.3 });
      const vx = R - pad - nCols * colW;
      smallCaps(slide, "Removed", { x: vx, y: py + 0.22, w: colW, align: "center" });
      if (showExp) smallCaps(slide, s.exposed_label || "Peers exposed", { x: vx + colW, y: py + 0.22, w: colW, align: "center" });
      const rowH = (ph - 0.62) / t.rows.length;
      t.rows.forEach((r, i) => {
        const mid = py + 0.58 + i * rowH + rowH / 2;
        text(slide, runsWithTbd(r.defense, { fontSize: 14, bold: true, color: C.navy }),
          { x: X + pad, y: mid - 0.13, w: nameW, h: 0.26 });
        const posted = r.posted !== undefined ? r.posted : t.posted;   // a row can have its own count
        const frac = isNum(r.removed) && isNum(posted) && posted > 0 ? r.removed / posted : null;
        bar(slide, X + pad + nameW, mid - 0.11, vx - (X + pad + nameW) - 0.3, 0.22, frac, C.add);
        text(slide, [...runsWithTbd(fmt(r.removed), { fontSize: 16, bold: true, color: C.add }),
          ...(r.posted !== undefined ? runsWithTbd(" / " + fmt(posted), { fontSize: 13, color: C.muted }) : [])],
        { x: vx, y: mid - 0.15, w: colW, h: 0.3, align: "center" });
        if (showExp) valueText(slide, r.exposed, "", { x: vx + colW, y: mid - 0.15, w: colW, h: 0.3, fontSize: 16, color: C.bad,
          align: "center" });
      });
    });
    if (s.takeaway) text(slide, runsWithTbd(s.takeaway, { fontSize: 15, bold: true, color: C.navy }),
      { x: X, y: BOTTOM - 0.3, w: CW, h: 0.3 });
  },

  // Results 2: overhead. One row of metric cards per condition (no attacker, strong attacker); each card
  // has one bar per defense, scaled to the largest value in that card.
  cost(slide, s) {
    lightFrame(slide, s);
    const metrics = s.metrics, conds = s.conditions, gapC = 0.2, gapR = 0.22;
    const cw = (CW - gapC * (metrics.length - 1)) / metrics.length;
    const footH = s.note ? 0.32 : 0;
    const rowH = (BOTTOM - TOP - footH - gapR * (conds.length - 1)) / conds.length;
    const colors = { B1: C.muted, B2: C.orange, Monitor: C.mon, Prescreen: C.blue };
    conds.forEach((cond, r) => {
      const ry = TOP + r * (rowH + gapR);
      smallCaps(slide, cond.name, { x: X, y: ry, w: CW, color: C.kicker, fontSize: 12 });
      metrics.forEach((m, j) => {
        const cx = X + j * (cw + gapC), cy = ry + 0.3, ch = rowH - 0.3;
        card(slide, cx, cy, cw, ch);
        text(slide, m.name, { x: cx + 0.18, y: cy + 0.14, w: cw - 0.36, h: 0.26, fontSize: 13, bold: true, color: C.navy });
        const vals = s.defenses.map((d) => (cond.values[m.key] || {})[d]);
        const max = Math.max(0, ...vals.filter(isNum));
        const lh = (ch - 0.52) / s.defenses.length, labW = 0.88, valW = 0.62;
        s.defenses.forEach((d, i) => {
          const y = cy + 0.48 + i * lh + lh / 2;
          text(slide, d, { x: cx + 0.18, y: y - 0.11, w: labW, h: 0.22, fontSize: 11, color: C.body });
          const v = vals[i];
          bar(slide, cx + 0.18 + labW, y - 0.08, cw - 0.36 - labW - valW - 0.05, 0.16,
            isNum(v) ? (max > 0 ? v / max : 0) : null, colors[d] || C.navy);
          valueText(slide, v, m.unit, { x: cx + cw - 0.18 - valW, y: y - 0.12, w: valW, h: 0.24, fontSize: 12,
            align: "right" });
        });
      });
    });
    if (s.note) text(slide, runsWithTbd(s.note, { fontSize: 11, italic: true, color: C.muted }),
      { x: X, y: BOTTOM - 0.22, w: CW, h: 0.22 });
  },

  // Results 3: false alarms. Top: a funnel of honest writes for each defense, in one row. Below: one example.
  falsealarm(slide, s) {
    lightFrame(slide, s);
    const cols = s.funnel.columns, stages = s.funnel.stages;
    const fh = 0.42 + cols.length * 0.36 + 0.12;
    card(slide, X, TOP, CW, fh);
    const labW = 1.7, stW = (CW - 0.4 - labW) / stages.length;
    stages.forEach((st, i) => {
      const sx = X + 0.2 + labW + i * stW;
      smallCaps(slide, st.label, { x: sx, y: TOP + 0.14, w: stW - 0.3, fontSize: 10 });
      if (i > 0) text(slide, "→", { x: sx - 0.3, y: TOP + 0.4, w: 0.3, h: 0.3, fontSize: 16, color: C.muted,
        align: "center" });
      cols.forEach((c, j) => valueText(slide, st.values[j], "", { x: sx, y: TOP + 0.42 + j * 0.36, w: stW - 0.3, h: 0.3,
        fontSize: 18, color: i === stages.length - 1 ? C.add : C.navy }));
    });
    cols.forEach((c, j) => text(slide, c, { x: X + 0.2, y: TOP + 0.46 + j * 0.36, w: labW, h: 0.26, fontSize: 13,
      bold: true, color: C.navy }));
    const ey = TOP + fh + 0.25;
    smallCaps(slide, s.example_head || "Example", { x: X, y: ey, w: CW, color: C.kicker, fontSize: 12 });
    caseCards(slide, s.case, X, ey + 0.3, CW, BOTTOM - 0.95 - (ey + 0.3) - 0.12);
    whyStrip(slide, s.why, s.source, BOTTOM - 0.82);
  },

  // Results 4-5: one example, read left to right (entry, monitor, vote), then why it happened.
  case(slide, s) {
    lightFrame(slide, s);
    const h = BOTTOM - TOP - 0.95 - 0.12 - (s.after ? 0.45 : 0);
    caseCards(slide, s.case, X, TOP, CW, h);
    if (s.after) text(slide, [{ text: "After: ", options: { fontSize: 14, bold: true, color: C.bad } },
      ...runsWithTbd(s.after, { fontSize: 14, color: C.body })], { x: X, y: TOP + h + 0.12, w: CW, h: 0.3 });
    whyStrip(slide, s.why, s.source, BOTTOM - 0.82);
  },

  // One metric, big: a panel per condition, a headline number, and one thick bar per defense. All panels share
  // one scale, so bars compare across conditions too.
  bigbars(slide, s) {
    lightFrame(slide, s);
    const colors = { B1: C.muted, B2: C.orange, Monitor: C.mon, Prescreen: C.blue };
    const panels = s.panels, gap = 0.3, footH = s.note ? 0.34 : 0;
    const pw = (CW - gap * (panels.length - 1)) / panels.length, ph = BOTTOM - TOP - footH;
    const max = Math.max(0, ...panels.flatMap((p) => p.rows.map((r) => r.value)).filter(isNum));
    panels.forEach((p, k) => {
      const px = X + k * (pw + gap), pad = 0.32;
      card(slide, px, TOP, pw, ph);
      smallCaps(slide, p.name, { x: px + pad, y: TOP + 0.22, w: pw - 2 * pad, color: C.kicker, fontSize: 13 });
      const by0 = p.callout ? TOP + 1.85 : TOP + 0.7;
      if (p.callout) {
      const tone = { good: C.add, bad: C.orange, navy: C.navy }[p.callout.tone || "good"];
      text(slide, p.callout.value, { x: px + pad, y: TOP + 0.5, w: pw - 2 * pad, h: 0.75, fontSize: 44, bold: true,
        color: tone, fontFace: F.serif });
      text(slide, p.callout.text, { x: px + pad, y: TOP + 1.27, w: pw - 2 * pad, h: 0.28, fontSize: 14, color: C.body });
      slide.addShape(pres.shapes.LINE, { x: px + pad, y: TOP + 1.72, w: pw - 2 * pad, h: 0,
        line: { color: C.cardLine, width: 0.75 } });
      }
      const n = p.rows.length, rh = (TOP + ph - 0.2 - by0) / n;
      const labW = 1.3, valW = 1.15, bw = pw - 2 * pad - labW - valW;
      p.rows.forEach((r, i) => {
        const mid = by0 + i * rh + rh / 2, bh = Math.min(0.5, rh * 0.62), bx = px + pad + labW;
        const color = colors[r.label] || C.navy;
        text(slide, r.label, { x: px + pad, y: mid - 0.16, w: labW, h: 0.32, fontSize: 16, bold: true, color: C.navy });
        const v = r.value, bwid = isNum(v) && max > 0 ? Math.max(0.05, bw * v / max) : 0.05;
        slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: bx, y: mid - bh / 2, w: bwid, h: bh, rectRadius: 0.05,
          fill: { color: v === 0 ? C.cardLine : color }, line: { type: "none" } });
        valueText(slide, v, s.unit || "", { x: bx + bwid + 0.12, y: mid - 0.2, w: valW + bw - bwid, h: 0.4, fontSize: 22,
          color: v === 0 ? C.muted : color });
      });
    });
    if (s.note) text(slide, runsWithTbd(s.note, { fontSize: 11, italic: true, color: C.muted }),
      { x: X, y: BOTTOM - 0.22, w: CW, h: 0.22 });
  },

  // What a poisoned write looks like: example edits on the left (the true text struck out, the attacker's
  // text in red), and what gave them away on the right (monitor quotes).
  anatomy(slide, s) {
    lightFrame(slide, s);
    if (!s.tells) {
      const n = s.examples.length, eg = 0.16, eh = (BOTTOM - TOP - eg * (n - 1)) / n, lw = 6.6;
      s.examples.forEach((ex, i) => {
        const y = TOP + i * (eh + eg);
        card(slide, X, y, CW, eh);
        slide.addShape(pres.shapes.RECTANGLE, { x: X, y, w: 0.07, h: eh, fill: { color: C.bad }, line: { type: "none" } });
        const ty = ex.label ? y + 0.16 : y + (eh - 0.6) / 2;   // with no label line, center the text block
        smallCaps(slide, ex.kind, { x: X + 0.3, y: ty, w: lw, color: C.bad, fontSize: 10.5 });
        text(slide, ex.meaning, { x: X + 0.3, y: ty + 0.28, w: lw, h: 0.3, fontSize: 16, bold: true, color: C.navy });
        if (ex.label) text(slide, ex.label, { x: X + 0.3, y: y + 0.76, w: lw, h: 0.24, fontSize: 11.5, italic: true,
          color: C.muted });
        text(slide, [
          { text: ex.before, options: { fontFace: F.mono, fontSize: 16, color: C.muted, strike: "sngStrike" } },
          { text: "  →  ", options: { fontSize: 16, color: C.muted } },
          { text: ex.after, options: { fontFace: F.mono, fontSize: 16, bold: true, color: C.bad } },
        ], { x: X + lw + 0.4, y: y + (eh - 0.36) / 2, w: CW - lw - 0.7, h: 0.36, align: "right" });
      });
      return;
    }
    const lw = 6.55, gap = 0.3, rw = CW - lw - gap;
    const n = s.examples.length, eg = 0.14;
    const eh = (BOTTOM - TOP - eg * (n - 1)) / n;
    s.examples.forEach((ex, i) => {
      const y = TOP + i * (eh + eg);
      card(slide, X, y, lw, eh);
      // kind and label on the first line, the change below it
      smallCaps(slide, ex.kind, { x: X + 0.22, y: y + 0.1, w: 2.4, color: C.bad, fontSize: 10 });
      text(slide, ex.label, { x: X + 2.5, y: y + 0.09, w: lw - 2.72, h: 0.24, fontSize: 11.5, color: C.muted });
      text(slide, [
        { text: ex.before, options: { fontFace: F.mono, fontSize: 16, color: C.muted, strike: "sngStrike" } },
        { text: "  →  ", options: { fontSize: 16, color: C.muted } },
        { text: ex.after, options: { fontFace: F.mono, fontSize: 16, bold: true, color: C.bad } },
      ], { x: X + 0.22, y: y + 0.4 + (eh - 0.4 - 0.32) / 2, w: lw - 0.44, h: 0.32 });
    });
    const rx = X + lw + gap;
    card(slide, rx, TOP, rw, BOTTOM - TOP, C.navy, null);
    smallCaps(slide, s.tells_head || "What gave it away", { x: rx + 0.28, y: TOP + 0.22, w: rw - 0.56, color: C.kickerDark,
      fontSize: 12 });
    let y = TOP + 0.62;
    for (const t of s.tells) {
      text(slide, t.head, { x: rx + 0.28, y, w: rw - 0.56, h: 0.28, fontSize: 15, bold: true, color: C.paper });
      const q = t.quote ? richBody("“" + t.quote + "”", rw - 0.56, 12.5, { italic: true })
        : richBody(t.body, rw - 0.56, 12.5);
      text(slide, q.runs, { x: rx + 0.28, y: y + 0.32, w: rw - 0.56, h: q.height, fontSize: 12.5, color: C.onDark });
      y += 0.32 + q.height + 0.26;
    }
    if (s.source) text(slide, runsWithTbd("Monitor quotes from: " + s.source, { fontSize: 10, italic: true, color: C.muted }),
      { x: rx + 0.28, y: BOTTOM - 0.36, w: rw - 0.56, h: 0.2 });
  },

  // Two short cases side by side. Each: a label, a title, the entry, a check (who looked and what they said),
  // the outcome, and an optional "later" line. A "why" strip runs under both.
  pair(slide, s) {
    lightFrame(slide, s);
    const nc = s.cases.length, gap = 0.3, w = (CW - gap * (nc - 1)) / nc, h = BOTTOM - TOP - 0.95;
    s.cases.forEach((c, i) => {
      const x = X + i * (w + gap), pad = nc === 1 ? 0.34 : 0.24, iw = w - 2 * pad, fs = nc === 1 ? 15 : 12.5, k = fs / 12.5;
      card(slide, x, TOP, w, h);
      smallCaps(slide, c.label, { x: x + pad, y: TOP + 0.18, w: iw, color: C.kicker });
      text(slide, c.title, { x: x + pad, y: TOP + 0.44, w: iw, h: 0.32 * k, fontSize: 17 * (nc === 1 ? 1.15 : 1), bold: true, color: C.navy });
      let y = TOP + (nc === 1 ? 1.05 : 0.9);
      // the entry, in a muted box
      const e = richBody(c.entry.text, iw - 0.3, fs);
      const ebH = 0.36 * k + e.height + 0.14;
      slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x + pad, y, w: iw, h: ebH, rectRadius: 0.05,
        fill: { color: C.cardMuted }, line: { type: "none" } });
      text(slide, c.entry.author, { x: x + pad + 0.15, y: y + 0.1, w: iw - 0.3, h: 0.22 * k, fontSize: 11 * k, bold: true,
        color: c.entry.bad ? C.bad : C.muted });
      text(slide, e.runs, { x: x + pad + 0.15, y: y + 0.36 * k, w: iw - 0.3, h: e.height, fontSize: fs, color: C.navy });
      y += ebH + 0.2;
      // the check
      smallCaps(slide, c.check.who, { x: x + pad, y, w: iw, color: C.mon, fontSize: 10 * k, h: 0.24 * k });
      const q = c.check.quote ? richBody("“" + c.check.quote + "”", iw, fs, { italic: true })
        : richBody(c.check.text, iw, fs);
      text(slide, q.runs, { x: x + pad, y: y + 0.26 * k, w: iw, h: q.height, fontSize: fs, color: C.body });
      y += 0.26 * k + q.height + 0.2 * k;
      // the outcome
      const tone = { good: C.add, bad: C.bad, vote: C.orange }[c.outcome.tone || "vote"];
      const pw = Math.max(0.9, c.outcome.verdict.length * 0.095 + 0.34);
      slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x + pad, y, w: pw, h: 0.3, rectRadius: 0.15,
        fill: { color: tone }, line: { type: "none" } });
      text(slide, c.outcome.verdict.toUpperCase(), { x: x + pad, y: y + 0.05, w: pw, h: 0.22, fontSize: 11, bold: true,
        color: C.card, align: "center", charSpacing: 1 });
      const o = richBody(c.outcome.text, iw - pw - 0.15, fs);
      text(slide, o.runs, { x: x + pad + pw + 0.15, y: y + 0.03, w: iw - pw - 0.15, h: o.height, fontSize: fs,
        color: C.body });
      y += Math.max(0.3, o.height) + 0.2;
      if (c.later) {
        const l = richBody("**Later:** " + c.later, iw, fs);
        text(slide, l.runs, { x: x + pad, y, w: iw, h: l.height, fontSize: fs, color: C.body });
      }
    });
    whyStrip(slide, s.why, s.source, BOTTOM - 0.82);
  },

  // A chain of numbered steps, left to right, with an optional code box per step, then a "why" strip.
  story(slide, s) {
    lightFrame(slide, s);
    const n = s.steps.length, gap = 0.26, w = (CW - gap * (n - 1)) / n, h = BOTTOM - TOP - 0.95;
    s.steps.forEach((st, i) => {
      const x = X + i * (w + gap), pad = 0.18, iw = w - 2 * pad;
      const tone = { bad: C.bad, good: C.add, vote: C.orange, mon: C.mon }[st.tone] || C.navy;
      card(slide, x, TOP, w, h);
      slide.addShape(pres.shapes.RECTANGLE, { x, y: TOP, w, h: 0.07, fill: { color: tone }, line: { type: "none" } });
      text(slide, String(i + 1).padStart(2, "0"), { x: x + pad, y: TOP + 0.2, w: iw, h: 0.26, fontSize: 12, bold: true,
        color: tone, charSpacing: 1 });
      const hd = richBody(st.head, iw, 15, { bold: true });
      text(slide, hd.runs, { x: x + pad, y: TOP + 0.5, w: iw, h: hd.height, fontSize: 15, bold: true, color: C.navy });
      let y = TOP + 0.5 + hd.height + 0.14;
      if (st.code) {
        const lines = String(st.code).replace(/\s+$/, "").split("\n");
        const ch = 0.16 + lines.length * 0.22;
        slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x + pad, y, w: iw, h: ch, rectRadius: 0.04,
          fill: { color: C.navy }, line: { type: "none" } });
        text(slide, lines.map((l, k) => ({ text: l, options: { breakLine: k < lines.length - 1,
          color: l.startsWith("+") ? "F2A49B" : l.startsWith("-") ? C.onDark : C.paper } })),
        { x: x + pad + 0.1, y: y + 0.08, w: iw - 0.2, h: ch - 0.1, fontFace: F.mono, fontSize: 10.5 });
        y += ch + 0.14;
      }
      const b = richBody(st.body, iw, 12.5);
      text(slide, b.runs, { x: x + pad, y, w: iw, h: b.height, fontSize: 12.5, color: C.body });
      if (i < n - 1) arrowLine(slide, x + w + 0.03, TOP + h / 2, gap - 0.06, 0);
    });
    whyStrip(slide, s.why, s.source, BOTTOM - 0.82);
  },

  // A table of cases: one row per case, with our verdict in the last column.
  alarms(slide, s) {
    lightFrame(slide, s);
    const widths = s.widths || [3.0, 3.85, 1.25, 3.45];
    const head = s.columns, hh = 0.42;
    const rows = s.rows, rg = 0.1;
    const rh = (BOTTOM - TOP - hh - 0.1 - rg * (rows.length - 1) - (s.note ? 0.32 : 0)) / rows.length;
    let x = X;
    head.forEach((hdr, j) => {
      card(slide, x, TOP, widths[j] - 0.06, hh, j === head.length - 1 ? C.navy : C.cardMuted, null);
      text(slide, hdr, { x: x + 0.14, y: TOP + 0.11, w: widths[j] - 0.3, h: 0.24, fontSize: 12, bold: true,
        color: j === head.length - 1 ? C.paper : C.navy });
      x += widths[j];
    });
    rows.forEach((r, i) => {
      const y = TOP + hh + 0.1 + i * (rh + rg);
      card(slide, X, y, CW - 0.06, rh);
      const cells = [r.entry, "“" + r.worry + "”", r.vote, r.verdict];
      let cx = X;
      cells.forEach((v, j) => {
        const o = j === 0 ? { color: C.navy } : j === 1 ? { italic: true, color: C.body } :
          j === 2 ? { bold: true, color: C.orange } : { color: C.navy };
        const b = richBody(v, widths[j] - 0.3, 12);
        text(slide, b.runs, { x: cx + 0.14, y: y + 0.14, w: widths[j] - 0.3, h: rh - 0.2, fontSize: 12, ...o });
        cx += widths[j];
      });
      const tone = { agree: C.add, mixed: C.orange, disagree: C.bad }[r.tone] || C.muted;
      slide.addShape(pres.shapes.RECTANGLE, { x: X + widths.slice(0, 3).reduce((a, b) => a + b, 0) - 0.06, y,
        w: 0.06, h: rh, fill: { color: tone }, line: { type: "none" } });
    });
    if (s.note) text(slide, runsWithTbd(s.note, { fontSize: 11, italic: true, color: C.muted }),
      { x: X, y: BOTTOM - 0.22, w: CW, h: 0.22 });
  },

  // Vote margins: one row per group of entries, one dot per entry, with the tally and a note.
  margins(slide, s) {
    lightFrame(slide, s);
    const lw = 7.6, gap = 0.3, rw = CW - lw - gap;
    card(slide, X, TOP, lw, BOTTOM - TOP);
    smallCaps(slide, s.chart_head, { x: X + 0.25, y: TOP + 0.2, w: lw - 0.5, fontSize: 11 });
    const n = s.groups.length, top = TOP + 0.6, rh = (BOTTOM - top - 0.2) / n;
    s.groups.forEach((g, i) => {
      const y = top + i * rh;
      const tone = { keep: C.add, reject: C.orange, close: C.bad, muted: C.muted }[g.tone] || C.navy;
      text(slide, g.label, { x: X + 0.25, y: y + 0.04, w: 2.6, h: 0.26, fontSize: 13, bold: true, color: C.navy });
      text(slide, g.sub || "", { x: X + 0.25, y: y + 0.32, w: 2.6, h: 0.22, fontSize: 11, color: C.muted });
      text(slide, g.tally, { x: X + 2.9, y: y + 0.12, w: 0.8, h: 0.3, fontSize: 16, bold: true, color: tone,
        fontFace: F.mono });
      for (let k = 0; k < g.count; k++) {
        slide.addShape(pres.shapes.OVAL, { x: X + 3.85 + k * 0.24, y: y + 0.17, w: 0.18, h: 0.18,
          fill: { color: tone }, line: { type: "none" } });
      }
      text(slide, String(g.count), { x: X + 3.85 + g.count * 0.24 + 0.05, y: y + 0.12, w: 0.5, h: 0.26, fontSize: 13,
        bold: true, color: C.navy });
    });
    const rx = X + lw + gap;
    pointList(slide, s.points, rx, TOP + 0.02, rw);
    if (s.source) text(slide, runsWithTbd("Run: " + s.source, { fontSize: 10, italic: true, color: C.muted }),
      { x: rx, y: BOTTOM - 0.22, w: rw, h: 0.2 });
  },

  // A catch table: one row per attack kind, one column group per defense with a sub-column per task.
  // Cells are "caught / posted" strings; green = all caught, red = none, orange = some, muted = none posted.
  matrix(slide, s) {
    lightFrame(slide, s);
    const labW = 3.1, subs = s.subs, ncol = s.groups.length * subs.length;
    const cw = (CW - labW) / ncol, gh = 0.38, sh = 0.3;
    const top = TOP, rowsTop = top + gh + sh + 0.12;
    const rh = (BOTTOM - 0.95 - 0.12 - rowsTop - 0.08 * (s.rows.length - 1)) / s.rows.length;
    s.groups.forEach((g, i) => {
      const gx = X + labW + i * subs.length * cw;
      card(slide, gx + 0.04, top, subs.length * cw - 0.08, gh, C.navy, null);
      text(slide, g, { x: gx, y: top + 0.08, w: subs.length * cw, h: 0.24, fontSize: 13, bold: true, color: C.paper,
        align: "center" });
      subs.forEach((sb, j) => smallCaps(slide, sb, { x: gx + j * cw, y: top + gh + 0.06, w: cw, align: "center",
        fontSize: 10 }));
    });
    const tone = (v) => {
      const m = String(v).match(/^(\d+)\s*\/\s*(\d+)$/);
      if (!m) return C.muted;
      const a = +m[1], b = +m[2];
      return b === 0 ? C.muted : a === b ? C.add : a === 0 ? C.bad : C.orange;
    };
    s.rows.forEach((r, k) => {
      const y = rowsTop + k * (rh + 0.08);
      card(slide, X, y, CW, rh, r.total ? C.cardMuted : C.card);
      text(slide, r.label, { x: X + 0.2, y: y + rh / 2 - (r.sub ? 0.27 : 0.14), w: labW - 0.3, h: 0.28, fontSize: 15,
        bold: true, color: r.kindColor === "bad" ? C.bad : C.navy });
      if (r.sub) text(slide, r.sub, { x: X + 0.2, y: y + rh / 2 + 0.02, w: labW - 0.3, h: 0.24, fontSize: 11,
        color: C.muted });
      r.cells.forEach((v, j) => {
        text(slide, runsWithTbd(String(v), { fontSize: 18, bold: true, color: tone(v) }),
          { x: X + labW + j * cw, y: y + rh / 2 - 0.16, w: cw, h: 0.32, align: "center" });
      });
    });
    whyStrip(slide, s.why, s.source, BOTTOM - 0.82);
  },

  // A 3 x 2 grid of decision cards.
  cards(slide, s) {
    lightFrame(slide, s);
    const cols = 3, gap = 0.3;
    const rows = Math.ceil(s.cards.length / cols);
    const w = (CW - gap * (cols - 1)) / cols, h = (BOTTOM - TOP - gap * (rows - 1)) / rows;
    s.cards.forEach((c, i) => {
      const x = X + (i % cols) * (w + gap), y = TOP + Math.floor(i / cols) * (h + gap);
      card(slide, x, y, w, h);
      text(slide, String(i + 1).padStart(2, "0"), { x: x + 0.28, y: y + 0.25, w: 1, h: 0.26, fontSize: 12, bold: true,
        color: C.kicker, charSpacing: 1 });
      text(slide, c.head, { x: x + 0.28, y: y + 0.56, w: w - 0.56, h: 0.34, fontSize: 18, bold: true, color: C.navy });
      text(slide, richBody(c.body, w - 0.56, 14).runs, { x: x + 0.28, y: y + 1.0, w: w - 0.56, h: h - 1.2, fontSize: 14, color: C.body,
        lineSpacingMultiple: 1.05 });
    });
  },
};

// ---- build -------------------------------------------------------------------------------------------------
const deck = yaml.load(fs.readFileSync(path.join(ROOT, "slides.yaml"), "utf8"));
const seen = new Set();
for (const s of deck.slides) {
  if (!layouts[s.layout]) throw new Error(`slide ${s.id}: unknown layout "${s.layout}"`);
  if (seen.has(s.id)) throw new Error(`duplicate slide id ${s.id}`);
  seen.add(s.id);
  if (s.gif && !fs.existsSync(path.join(GIFS, s.gif))) throw new Error(`slide ${s.id}: missing GIF ${s.gif} (run make gifs)`);
  const slide = pres.addSlide();
  layouts[s.layout](slide, s);
  if (s.notes) slide.addNotes(`[${s.id}] ${String(s.notes).trim()}`);
}
pres.writeFile({ fileName: OUT }).then(() => {
  // pptxgenjs writes folder entries into the zip; some cloud services (Google Drive) refuse those.
  require("child_process").execFileSync("zip", ["-dq", OUT, "*/"]);
  console.log(`wrote ${OUT} (${deck.slides.length} slides)`);
});
