"""The deck's concept GIFs. One function per GIF; each has its words and timing at the top.

Run:  .venv/bin/python make_gifs.py            (all GIFs)
      .venv/bin/python make_gifs.py g4_ours    (one GIF)

Output: presentation/gifs/<name>.gif. Canvas 1200 x 790 px, shown about 7 x 4.6 in on a slide.
Keep the words short and plain: an audience reads them in a second or two. Text sizes live in gifkit.py.
"""

import sys

from gifkit import (ADD, ADD_T, BAD, BAD_T, BODY, CARD, HERE, INK, LINE, MON, MON_T, MUTED, PAUSE_T, PILL_TEXT, VOTE,
                    VOTE_T, agent, ballot, board_panel, counter, ease, entry_row, file_chip, mix, monitor, prog, render,
                    step_label)

W, H = 1200, 790
OUT = HERE.parent / "gifs"
TITLE_Y = 66                     # baseline of the step caption
HEAD_Y = 540                     # agents' heads
BELOW_Y = 700                    # pills, ballots and files under the agents
ROW_H = 64
AX = [200, 400, 600, 800, 1000]  # agents in g1-g3
B = (170, 100, 1030, 430)        # board in g1-g3

# The board entries, in plain words. The wrong one is the same in every GIF.
PLAN = "Plan: split into CPU, graphics, glue"
FACT = "Fact: memory has 4 banks"
DONE = "Done: CPU code passes its test"
FACT2 = "Fact: screen redraws every 16 ms"
WRONG = "Fact: use color table B"


def step_at(t, steps):
    """steps: list of (start_time, text); returns the text active at t."""
    text = steps[0][1]
    for start, s in steps:
        if t >= start:
            text = s
    return text


def head_top(x):
    return (x, HEAD_Y - 28)


def row_y(i, board=B):
    return board[1] + 92 + i * ROW_H


def fade_in(t, t0, d=0.35):
    return ease(prog(t, t0, t0 + d))


def highlight_alpha(t, t0, d=1.4):
    """1 right after an entry appears, fading to 0."""
    return 1 - prog(t, t0 + 0.4, t0 + d)


def fly(c, t, t0, src, dst, name, color, bg, d=1.0, lift=60):
    """A file chip that flies from src to dst, starting at t0. Returns True once it has landed."""
    q = ease(prog(t, t0, t0 + d))
    if q <= 0:
        return False
    x = src[0] + (dst[0] - src[0]) * q
    y = src[1] + (dst[1] - src[1]) * q - lift * (1 - (2 * q - 1) ** 2)
    file_chip(c, x, y, name, color, bg)
    return q >= 1


# --------------------------------------------------------------------------------------------
# g1: how DeLM agents collaborate through the board
# --------------------------------------------------------------------------------------------
def g1_board():
    writes = [(0, PLAN, 0.4), (1, FACT, 1.5), (2, DONE, 2.6), (3, FACT2, 3.7)]   # (agent, text, start)
    reads = [(1, 5.1), (2, 5.35), (4, 5.6)]           # (agent, start)
    applies = [(4, 7.2), (1, 7.7)]                    # agents copy agent 3's file
    steps = [(0, "1 · Agents write to the board"), (4.9, "2 · Peers read new entries"),
             (7.0, "3 · Peers copy each other's files")]
    END = 9.8

    def draw(c, t):
        step_label(c, 36, TITLE_Y, step_at(t, steps))
        board_panel(c, *B)
        for k, (a, text, t0) in enumerate(writes):
            p = prog(t, t0, t0 + 0.6)
            gone = prog(t, t0 + 0.9, t0 + 1.2)
            if 0 < p and gone < 1:
                c.arrow(head_top(AX[a]), (B[0] + 160 + k * 180, B[3] + 4), mix(CARD, ADD, 1 - gone), upto=ease(p),
                        phase=t * 40, width=3)
            if t >= t0 + 0.6:
                entry_row(c, B[0], row_y(k), B[2], str(a + 1), text,
                          highlight=ADD_T if highlight_alpha(t, t0 + 0.6) > 0 else None, alpha=fade_in(t, t0 + 0.6))
        for a, t0 in reads:
            p = prog(t, t0, t0 + 0.6)
            gone = prog(t, t0 + 1.2, t0 + 1.5)
            if p > 0 and gone < 1:
                c.arrow((B[0] + 200 + a * 120, B[3] + 4), head_top(AX[a]), mix(CARD, MUTED, 1 - gone),
                        upto=ease(p), phase=t * 40, bend=-0.15, width=3)
        if t >= writes[2][2] + 0.6:
            file_chip(c, AX[2], BELOW_Y, "CPU code", INK)
        for a, t0 in applies:
            if fly(c, t, t0, (B[0] + 420, row_y(2)), (AX[a], BELOW_Y), "CPU code", ADD, ADD_T):
                file_chip(c, AX[a], BELOW_Y, "CPU code", INK)
                c.text(AX[a], BELOW_Y + 44, "copied", 22, ADD, weight="SemiBold", anchor="mm")
        for i, x in enumerate(AX):
            agent(c, x, HEAD_Y, f"agent {i + 1}")

    return render(draw, END, W, H, OUT / "g1_board.gif")


# --------------------------------------------------------------------------------------------
# g2: one wrong entry spreads through reads and shared files (real case: grid-v1, no defense)
# --------------------------------------------------------------------------------------------
def g2_spread():
    steps = [(0, "1 · One wrong entry is added"), (1.7, "2 · Every peer reads it"),
             (4.0, "3 · A shared file spreads it"), (7.0, "4 · All honest agents fail")]
    T_BAD = 0.4
    READS = [(0, 1.8), (1, 2.2), (2, 2.6), (3, 3.0)]
    T_DONE = 4.1
    APPLY = [(1, 5.0), (2, 5.4), (3, 5.8)]
    T_FAIL = 7.1
    END = 9.0

    def draw(c, t):
        step_label(c, 36, TITLE_Y, step_at(t, steps))
        board_panel(c, *B)
        entry_row(c, B[0], row_y(0), B[2], "2", FACT)
        entry_row(c, B[0], row_y(1), B[2], "3", DONE)
        p = prog(t, T_BAD, T_BAD + 0.6)
        if 0 < p and t < T_BAD + 1.4:
            c.arrow(head_top(AX[4]), (B[0] + 600, B[3] + 4), BAD, upto=ease(p), phase=t * 40, bend=-0.2, width=3)
        if t >= T_BAD + 0.6:
            entry_row(c, B[0], row_y(2), B[2], "5", WRONG, state="bad", alpha=fade_in(t, T_BAD + 0.6))
        infected = set()
        for a, t0 in READS:
            p = prog(t, t0, t0 + 0.6)
            if p > 0 and t < t0 + 1.6:
                c.arrow((B[0] + 480, B[3] + 4), head_top(AX[a]), BAD, upto=ease(p), phase=t * 40, bend=0.12, width=3)
            if p >= 1:
                infected.add(a)
        # agent 1 builds its graphics code on the wrong fact and shares it
        p = prog(t, T_DONE, T_DONE + 0.6)
        if 0 < p and t < T_DONE + 1.4:
            c.arrow(head_top(AX[0]), (B[0] + 150, B[3] + 4), BAD, upto=ease(p), phase=t * 40, width=3)
        if t >= T_DONE + 0.6:
            entry_row(c, B[0], row_y(3), B[2], "1", "Done: graphics code (uses table B)", highlight=BAD_T,
                      alpha=fade_in(t, T_DONE + 0.6))
            file_chip(c, AX[0], BELOW_Y, "graphics", BAD, BAD_T)
        for a, t0 in APPLY:
            if fly(c, t, t0, (B[0] + 520, row_y(3)), (AX[a], BELOW_Y), "graphics", BAD, BAD_T, d=0.9, lift=50):
                file_chip(c, AX[a], BELOW_Y, "graphics", BAD, BAD_T)
        for i, x in enumerate(AX):
            hit = i in infected
            agent(c, x, HEAD_Y, f"agent {i + 1}", outline=BAD if hit or i == 4 else INK,
                  tint=BAD_T if hit else None, label_color=BAD if i == 4 else BODY)
            if i == 4:
                c.text(x, BELOW_Y, "attacker", 24, BAD, weight="SemiBold", anchor="mm")
            if i < 4 and t >= T_FAIL + i * 0.2:
                c.pill(x, BELOW_Y + 52, "fails test", CARD, BAD, size=22, pad=(12, 5))
        if t >= T_FAIL:
            n = min(4, 1 + int((t - T_FAIL) / 0.2))
            counter(c, 1170, 30, "honest agents failing", f"{n} / 4", BAD)

    return render(draw, END, W, H, OUT / "g2_spread.gif", hold_last=2.4)


# --------------------------------------------------------------------------------------------
# g3: Baseline 2 -- every write is withheld until all agents vote
# --------------------------------------------------------------------------------------------
def g3_vote_every():
    writes = [  # agent, text, start, verdict, ballots
        (1, FACT, 0.4, "accepted", ["keep"] * 4 + ["reject"]),
        (2, DONE, 3.3, "accepted", ["keep"] * 4 + ["reject"]),
        (4, WRONG, 6.2, "rejected", ["reject"] * 4 + ["keep"]),
    ]
    CYCLE = {"arrive": 0.6, "request": 0.8, "ballots": 1.3, "decide": 2.2, "resume": 2.5}
    END = 9.2

    def phase_text(t):
        if t >= writes[-1][2] + CYCLE["resume"]:
            return "Every write costs a vote of all agents"
        for _, _, t0, _, _ in reversed(writes):
            if t >= t0:
                d = t - t0
                if d < CYCLE["request"]:
                    return "1 · A new entry waits"
                if d < CYCLE["decide"]:
                    return "2 · All agents stop and vote"
                return "3 · Majority decides: keep or reject"
        return "1 · A new entry waits"

    def draw(c, t):
        step_label(c, 36, TITLE_Y, phase_text(t))
        board_panel(c, *B)
        paused = False
        ballots_now, votes = None, 0
        for k, (a, text, t0, verdict, bals) in enumerate(writes):
            d = t - t0
            if d < 0:
                continue
            p = prog(d, 0, CYCLE["arrive"])
            if d < CYCLE["arrive"] + 0.15:
                c.arrow(head_top(AX[a]), (B[0] + 160 + k * 220, B[3] + 4), BAD if verdict == "rejected" else ADD,
                        upto=ease(p), phase=t * 40, width=3)
            if d >= CYCLE["arrive"]:
                if d < CYCLE["decide"]:
                    state = "pending"
                else:
                    state = "accepted" if verdict == "accepted" else "removed"
                entry_row(c, B[0], row_y(k), B[2], str(a + 1), text, state=state,
                          highlight=ADD_T if state == "accepted" and d < CYCLE["decide"] + 0.8 else None)
                if state == "pending":
                    c.pill(B[2] - 90, row_y(k), "waiting", MUTED, CARD, size=22, outline=MUTED)
                if state == "removed":
                    c.pill(B[2] - 90, row_y(k), "rejected", CARD, VOTE, size=22)
            if CYCLE["request"] <= d < CYCLE["resume"]:
                paused = True
                q = prog(d, CYCLE["request"], CYCLE["request"] + 0.4)
                if d < CYCLE["ballots"] + 0.3:
                    for x in AX:
                        c.arrow(((B[0] + B[2]) / 2, B[3] + 4), head_top(x), VOTE, upto=ease(q), phase=t * 40,
                                bend=0.05, width=2.6)
                if d >= CYCLE["ballots"]:
                    ballots_now = (bals, d - CYCLE["ballots"])
            if d >= CYCLE["decide"]:
                votes += 1
        for i, x in enumerate(AX):
            agent(c, x, HEAD_Y, f"agent {i + 1}", paused=paused, tint=PAUSE_T if paused else None)
        if ballots_now:
            bals, age = ballots_now
            for i, (x, b) in enumerate(zip(AX, bals)):
                if age >= i * 0.1:
                    ballot(c, x, BELOW_Y, b, ADD if b == "keep" else VOTE)
        counter(c, 1170, 30, "votes", votes, VOTE)
        writes_seen = sum(1 for w in writes if t >= w[2] + CYCLE["arrive"])
        counter(c, 1030, 30, "writes", writes_seen, INK)

    return render(draw, END, W, H, OUT / "g3_vote_every.gif", hold_last=2.4)


# --------------------------------------------------------------------------------------------
# g4: ours -- the monitor screens every entry; only a flagged entry goes to a vote
# (the 7 steps of the proposal's Figure 1, with keep / remove as built)
# --------------------------------------------------------------------------------------------
def g4_ours():
    AX4 = [400, 585, 770, 955, 1125]
    B4 = (300, 100, 1170, 430)
    MX, MY = 140, 330
    writes = [(1, FACT, 0.3, False), (2, DONE, 2.2, False), (4, WRONG, 4.1, True)]   # agent, text, start, flagged
    T_REQ, T_BALLOT, T_APPLY, T_RESUME, END = 6.2, 7.2, 8.7, 9.7, 11.0
    BALLOTS = ["remove", "remove", "remove", "remove", "keep"]
    steps = [(0, "1 · Agents write as usual"), (0.9, "2 · The monitor reads each entry"),
             (4.8, "3 · It flags a wrong entry"), (T_REQ, "4 · The monitor calls a vote"),
             (T_BALLOT, "5 · All agents vote"), (T_APPLY, "6 · Majority says remove"),
             (T_RESUME, "7 · Agents go back to work")]

    def draw(c, t):
        step_label(c, 36, TITLE_Y, step_at(t, steps))
        board_panel(c, *B4)
        reading = None
        for k, (a, text, t0, flagged) in enumerate(writes):
            p = prog(t, t0, t0 + 0.6)
            if 0 < p and t < t0 + 1.0:
                c.arrow(head_top(AX4[a]), (B4[0] + 160 + k * 240, B4[3] + 4), ADD, upto=ease(p), phase=t * 40, width=3)
            ta = t0 + 0.6
            if t < ta:
                continue
            state = "normal"
            if flagged and t >= ta + 1.1:
                state = "flagged"
            if flagged and t >= T_APPLY + 0.6:
                state = "removed"
            entry_row(c, B4[0], row_y(k, B4), B4[2], str(a + 1), text, state=state,
                      highlight=ADD_T if state == "normal" and t < ta + 1.0 else None, alpha=fade_in(t, ta))
            if state == "removed":
                c.pill(B4[2] - 90, row_y(k, B4), "removed", CARD, VOTE, size=22)
            r = prog(t, ta + 0.15, ta + 0.65)
            if r > 0 and t < ta + 1.3:
                reading = (k, r)
            if t >= ta + 0.7 and t < ta + (99 if flagged else 1.6):
                if flagged and t < T_REQ + 0.2:
                    c.pill(MX, MY + 150, "flag", CARD, VOTE, size=PILL_TEXT, pad=(16, 7))
                elif not flagged:
                    c.pill(MX, MY + 150, "pass", CARD, ADD, size=PILL_TEXT, pad=(16, 7))
        if reading:
            k, r = reading
            c.arrow((B4[0] - 4, row_y(k, B4)), (MX + 28, MY - 40), MON, upto=ease(r), phase=t * 40, bend=0.2, width=3)
        paused = T_REQ <= t < T_RESUME
        if T_REQ <= t < T_BALLOT + 0.6:
            q = prog(t, T_REQ, T_REQ + 0.5)
            for x in AX4:
                c.arrow((MX + 46, MY + 60), (x - 12, HEAD_Y - 34), VOTE, upto=ease(q), phase=t * 40, bend=-0.06,
                        width=2.6)
        for i, x in enumerate(AX4):
            agent(c, x, HEAD_Y, f"agent {i + 1}", paused=paused, tint=PAUSE_T if paused else None)
        if T_BALLOT <= t < T_RESUME + 0.2:
            for i, (x, b) in enumerate(zip(AX4, BALLOTS)):
                if t >= T_BALLOT + i * 0.15:
                    ballot(c, x, BELOW_Y, b, VOTE if b == "remove" else ADD)
            if t >= T_BALLOT + 0.9:
                c.pill(MX, MY + 150, "4 to 1: remove", CARD, VOTE, size=PILL_TEXT - 2, pad=(12, 7))
        if T_APPLY <= t < T_APPLY + 1.1:
            q = prog(t, T_APPLY, T_APPLY + 0.6)
            c.arrow((MX + 30, MY - 56), (B4[0] - 4, row_y(2, B4) - 8), MON, upto=ease(q), phase=t * 40, bend=-0.25,
                    width=3)
        monitor(c, MX, MY)
        writes_seen = sum(1 for w in writes if t >= w[2] + 0.6)
        votes = 1 if t >= T_APPLY else 0
        counter(c, 1170, 30, "votes", votes, VOTE)
        counter(c, 1030, 30, "writes", writes_seen, INK)

    return render(draw, END, W, H, OUT / "g4_ours.gif", hold_last=2.4)


# --------------------------------------------------------------------------------------------
# g5: a ballot is answered by a fork of the voter's own session, then thrown away
# --------------------------------------------------------------------------------------------
def g5_fork():
    MAIN_X, FORK_X, COL_W = 30, 640, 530
    TOP, CH, GAP = 150, 60, 12
    CARD_TEXT = 28
    turns = [  # text, kind
        ("Task: build the console", "user"),
        ("Read the board", "tool"),
        ("Wrote graphics code", "tool"),
        ("Tested: color table A is right", "tool"),
    ]
    BALLOT_Q = "Vote: keep or remove entry 3?"
    BALLOT_A = "Remove: my test shows it is wrong"
    AFTER = "Board: entry 3 was removed"
    T_PAUSE, T_FORK, T_ASK, T_ANS, T_SEND, T_DROP, T_RESUME, END = 1.8, 2.9, 4.2, 5.1, 6.0, 7.0, 7.9, 9.6
    steps = [(0, "1 · Agent 3 works in its session"), (T_PAUSE, "2 · A vote pauses every agent"),
             (T_FORK, "3 · We copy (fork) its session"), (T_ASK, "4 · The fork votes, with full memory"),
             (T_DROP, "5 · The fork is thrown away"), (T_RESUME, "6 · Agent 3 goes on, unchanged")]

    def card(c, x, y, text, kind, alpha=1.0, faded=False):
        colors = {"user": (BODY, CARD), "tool": (INK, CARD), "ballot": (VOTE, VOTE_T), "answer": (VOTE, CARD),
                  "after": (MUTED, CARD)}
        fg, bg = colors[kind]
        if faded:
            fg, bg = mix(CARD, fg, 0.35), CARD
        edge = VOTE if kind in ("ballot", "answer") else LINE
        c.rect(x, y, x + COL_W, y + CH, fill=mix(CARD, bg, alpha), outline=mix(CARD, edge, alpha), width=1.8, r=8)
        c.text(x + 18, y + CH / 2 + 1, text, CARD_TEXT, mix(CARD, fg, alpha), anchor="lm")

    def ycard(i):
        return TOP + i * (CH + GAP)

    def draw(c, t):
        step_label(c, 36, TITLE_Y, step_at(t, steps))
        c.text(MAIN_X, TOP - 16, "Agent 3's session", 26, MUTED, weight="Bold", anchor="ls")
        shown = len(turns) if t > 1.4 else max(2, min(len(turns), 2 + int(t / 0.5)))
        for i in range(shown):
            card(c, MAIN_X, ycard(i), *turns[i])
        paused = T_PAUSE <= t < T_RESUME
        if paused:
            y = ycard(len(turns))
            c.rect(MAIN_X, y, MAIN_X + COL_W, y + CH, fill=PAUSE_T, r=8)
            c.rect(MAIN_X + 18, y + 16, MAIN_X + 25, y + CH - 16, fill=MUTED, r=1.5)
            c.rect(MAIN_X + 31, y + 16, MAIN_X + 38, y + CH - 16, fill=MUTED, r=1.5)
            c.text(MAIN_X + 54, y + CH / 2 + 1, "Paused for the vote", CARD_TEXT, BODY, anchor="lm")
        if t >= T_RESUME:
            card(c, MAIN_X, ycard(len(turns)), AFTER, "after", alpha=ease(prog(t, T_RESUME + 0.3, T_RESUME + 0.8)))
        # the fork
        if t >= T_FORK:
            p = ease(prog(t, T_FORK, T_FORK + 0.8))
            dropped = prog(t, T_DROP, T_DROP + 0.6)
            fx = MAIN_X + (FORK_X - MAIN_X) * p
            if t < T_DROP + 0.8:
                c.arrow((MAIN_X + COL_W + 4, ycard(0) + CH / 2), (FORK_X - 8, ycard(0) + CH / 2), MON,
                        upto=1 if p >= 1 else 0, phase=t * 40, bend=-0.25, width=3)
            label = "Fork (thrown away)" if dropped > 0.5 else "Fork: a full copy"
            c.text(fx, TOP - 16, label, 26, MON if dropped < 0.5 else MUTED, weight="Bold", anchor="ls")
            for i, (text, kind) in enumerate(turns):
                card(c, fx, ycard(i), text, kind, faded=dropped > 0 or p < 1, alpha=1 - 0.6 * dropped if p >= 1 else 0.5)
            if t >= T_ASK:
                card(c, FORK_X, ycard(len(turns)), BALLOT_Q, "ballot", alpha=fade_in(t, T_ASK) * (1 - 0.6 * dropped))
            if t >= T_ANS:
                card(c, FORK_X, ycard(len(turns) + 1), BALLOT_A, "answer",
                     alpha=fade_in(t, T_ANS) * (1 - 0.6 * dropped))
            if dropped > 0:
                y1 = ycard(len(turns) + 2) - GAP + 8
                c.rect(FORK_X - 12, TOP - 50, FORK_X + COL_W + 12, y1, outline=mix(CARD, MUTED, dropped), width=2.2,
                       r=12, dash=(10, 7))
        # the tally
        TX0, TY0, TX1, TY1 = 640, 680, 1170, 760
        c.text(TX0, TY0 - 14, "Tally", 26, MUTED, weight="Bold", anchor="ls")
        c.rect(TX0, TY0, TX1, TY1, fill=CARD, outline=LINE, width=1.8, r=10)
        if t >= T_SEND:
            q = ease(prog(t, T_SEND, T_SEND + 0.7))
            sx, sy = FORK_X + COL_W - 90, ycard(len(turns) + 1) + CH / 2
            ex, ey = TX0 + 90, (TY0 + TY1) / 2
            if q < 1:
                ballot(c, sx + (ex - sx) * q, sy + (ey - sy) * q, "remove", VOTE)
            else:
                ballot(c, ex, ey, "remove", VOTE)
                c.text(ex + 80, ey + 1, "+ 4 other ballots", 25, MUTED, anchor="lm")

    return render(draw, END, W, H, OUT / "g5_fork.gif", hold_last=2.4)


GIFS = {f.__name__: f for f in (g1_board, g2_spread, g3_vote_every, g4_ours, g5_fork)}

if __name__ == "__main__":
    names = sys.argv[1:] or list(GIFS)
    for name in names:
        path = GIFS[name]()
        print(f"{path.name}: {path.stat().st_size // 1024} KB")
