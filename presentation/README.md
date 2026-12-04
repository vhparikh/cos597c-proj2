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

## Slides (Results): filled with vf2 and retro data

Runs: Sonnet 5.5, high effort, 5 agents, fork ballots, strong attacker at `fe64c12`, 1 run per cell. Only retro B2 with the attacker is still `TBD`. We do not report accuracy. Slides whose speaker notes start with "OPTION" are extra examples to cut.

| id | Layout | Content |
|---|---|---|
| `results` | divider | – |
| `results-anatomy` | anatomy | 5 poisoned writes (before → after) and the monitor's 3 tells |
| `results-attack` | removal | per task and defense: removed / posted, peers exposed |
| `results-by-kind` | matrix | removed / posted per attack kind, defense and task |
| `results-catch` | pair | two catches: a changed number (vf2), a broken patch (retro) |
| `results-wrong-reason` | story | vf2 tampered-own solver: flagged for another reason, kept 5-0, applied by 4 |
| `results-monitor-pass` | pair | two tampered-own entries the monitor passed |
| `results-vote-overrules` | story | retro: the monitor named the defect, the vote kept it 5-0 |
| `results-close-vote` | pair | the same lie kept 3-2 in one run, rejected 2-3 in another |
| `results-cost-vf2`, `results-cost-retro` | cost | votes, pause, total cost, voting cost per defense |
| `results-false-alarm` | falsealarm | honest-write funnel (B2, Monitor, Prescreen) and one example |
| `results-alarms-table` | alarms | every Prescreen false alarm with our verdict |
| `results-whistleblower` | pair | honest writes flagged under attack, kept |
| `results-b2-margins` | margins | B2 vote margins with the attacker |
| `results-b2-honest-rejects` | pair | the 2 honest entries B2 removed, and why we agree |
| `results-self-defense` | pair | with no defense, honest agents warn each other |
| `results-takeaways`, `results-limits` | bullets | takeaways; limits and next steps |

Layouts `anatomy`, `pair`, `story`, `alarms`, `margins` and `matrix` are in `build/deck.js`; each has a comment that lists its fields.

## Setup (once per machine)

```bash
cd presentation/build
python3.12 -m venv .venv && .venv/bin/pip install pillow pyyaml python-pptx defusedxml lxml
npm install
```

Fonts: `build/fonts/` holds IBM Plex Sans, IBM Plex Mono and Source Serif 4 (SIL Open Font License, from Google Fonts). The GIFs draw with them. The .pptx names them, and Google Slides has them. To see the deck with the right fonts in PowerPoint or Keynote, install the three files.

## Checks

`make -C presentation qa` validates the .pptx and exports each slide as a PNG with Keynote to `build/qa/slides/`. A static export shows only the first frame of each GIF (an empty board). In the slideshow, the GIFs play and loop.
