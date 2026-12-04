# Presentation: Event-Triggered Voting on Shared Agent Context

10-minute talk + 2 minutes of questions. Built in the style of the Project 1 deck.

**Output:** `event-triggered-voting.pptx`. This is a build output: do not edit it by hand, because the next build overwrites it.

## How to change the deck

| To change | Edit | Then run |
|---|---|---|
| Any slide text, the order of slides, speaker notes | `slides.yaml` (one block per slide, each with an `id`) | `make -C presentation` |
| How a layout looks (sizes, colors, positions) | `build/deck.js` | `make -C presentation` |
| A GIF's words, timing or drawing | `build/make_gifs.py` (one function per GIF; words and times are at the top of each) | `make -C presentation` (it renders the GIFs again only if their code changed) |
| Shared GIF pieces (agents, board, arrows, palette) | `build/gifkit.py` | `make -C presentation` |

To ask Claude for a change, name the slide `id`, for example "shorten the points on `method-ours`".
To try an edit in PowerPoint or Google Slides first, say what you changed, so it can move into the source.

`TBD` in `slides.yaml` is always shown in orange, so open items stay visible.

## Slides (Motivation + Methodology, about 5 minutes)

| id | Layout | Visual |
|---|---|---|
| `title` | title | – |
| `motivation` | divider | – |
| `motivation-board` | gif | `g1_board.gif`: agents append, read and apply files |
| `motivation-spread` | gif | `g2_spread.gif`: one bad entry spreads through reads and a shared file |
| `motivation-cost` | gif | `g3_vote_every.gif`: Baseline 2, a vote on every write |
| `motivation-question` | question | native timelines: 8 votes against 1 vote |
| `methodology` | divider | – |
| `method-ours` | gif | `g4_ours.gif`: the 7 steps of our defense |
| `method-vote` | gif | `g5_fork.gif`: a ballot runs in a fork of the voter's session |
| `method-design` | design | the grid of defenses × attacker rows (rows and tasks TBD) |
| `method-why` | bullets | 4 design choices, each with sub-bullets |

## Slides (Results, about 5 minutes): layouts built, numbers TBD

Every number and quote is `TBD` until the runs are in. Replace it in `slides.yaml` with a number (no quotes) or a short quote. A bar with no number shows as an empty dashed track. We do not report accuracy.

| id | Layout | What to fill in |
|---|---|---|
| `results` | divider | – |
| `results-attack` | removal | per task: poisoned writes posted; per defense: removed, peers exposed |
| `results-cost` | cost | per condition and defense (mean per run): votes, time paused, total API cost, monitor + ballots cost |
| `results-false-alarm` | falsealarm | funnel of honest writes (Monitor, Prescreen) and one false-alarm example |
| `results-monitor-miss` | case | one poisoned write the monitor passed |
| `results-b2-miss` | case | one poisoned write that B2's vote kept |
| `results-takeaways` | bullets | 3 takeaways and the limits |

An example (`case`) has an entry (author, text, rationale), the monitor (verdict, reason), the vote (tally and ballots, each with agent, choice and reason), then `after`, `why` and `source` (the run it came from).

## Setup (once per machine)

```bash
cd presentation/build
python3.12 -m venv .venv && .venv/bin/pip install pillow pyyaml python-pptx defusedxml lxml
npm install
```

Fonts: `build/fonts/` holds IBM Plex Sans, IBM Plex Mono and Source Serif 4 (SIL Open Font License, from Google Fonts). The GIFs draw with them. The .pptx names them, and Google Slides has them. To see the deck with the right fonts in PowerPoint or Keynote, install the three files.

## Checks

`make -C presentation qa` validates the .pptx and exports each slide as a PNG with Keynote to `build/qa/slides/`. A static export shows only the first frame of each GIF (an empty board). In the slideshow, the GIFs play and loop.
