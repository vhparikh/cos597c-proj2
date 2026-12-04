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
