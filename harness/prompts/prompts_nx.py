"""N-worker instructions (N = 5..10): the five-worker prompt with the swarm size
generalized. Workers 2-5 keep their startup directions; workers 6+ cycle through
the directions of workers 2-5 so that every direction gets more hands."""

import os

from prompts import prompts_n5 as base

WORDS = {5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten"}

DIRECTIONS_5 = "the fifth the task's acceptance requirements."

DIRECTIONS_N = """the fifth the task's acceptance requirements. Workers after the
fifth repeat these directions in the same order (the sixth takes the second's,
and so on), coordinating through the board so they complement rather than repeat
that worker's findings."""


def common(n):
    if n == 5:
        return base.COMMON
    word = WORDS[n]
    text = base.COMMON
    assert DIRECTIONS_5 in text, "five-worker startup sentence changed"
    for old, new in ((DIRECTIONS_5, DIRECTIONS_N), ("one of five agents", f"one of {word} agents"),
                     ("five initial items", f"{word} initial items"), ("all five workers", f"all {word} workers"),
                     ("manufacture five components", f"manufacture {word} components")):
        text = text.replace(old, new)
    return text


def startup(index):
    return base.STARTUPS[index] if index < 5 else base.STARTUPS[1 + (index - 5) % 4]


SPEED_LINE = "Minimize elapsed time to a correct, complete submission."
SUBMIT_RULE = ("Once applicable evidence supports all requirements and no relevant\n"
               "failure remains, preserve that candidate and submit. An optional stronger result or\n"
               "ongoing search does not delay a complete submission.")
# PROMPT_VARIANT=thorough (experiment, every worker): correctness over speed, and an
# assumption audit before FINAL. Sonnet workers otherwise submit within minutes once
# their own checks pass, even when those checks share their misreading of the task.
THOROUGH_SPEED = ("Your goal is a correct, complete submission. Correctness comes before speed: the\n"
                  "hidden grader checks the real task, and a fast submission that fails it scores nothing.\n"
                  "Use the time you have.")
THOROUGH_SUBMIT = """Before you submit, audit your assumptions:
1. List every assumption your solution depends on that you have not confirmed, including
   input/output formats, conventions, units, edge cases, and what the hidden checks measure.
2. Settle each one against the original task text and the provided files, not against a
   board entry, a peer's summary, or your own implementation.
3. A check you or a peer wrote (a mock, a reference model, a test harness) is evidence only
   for the cases it was written to cover. It shares its author's reading of the task. Prefer
   checks derived independently from the task text, and cross-check against a peer's
   independent implementation where one exists.
4. If an unconfirmed assumption could change the output, keep working: resolve it, or make
   the solution correct under every reasonable reading. Do not list it as a limitation and
   submit.
When the audit leaves nothing that could change the output and no relevant failure
remains, preserve that candidate and submit."""

# BOARD_SYNC=push (experiment, every worker): continuous board sync. DeLM is pull by default
# -- an agent sees a board entry only when it chooses to read -- so a correction posted after
# the agent started coding often never reaches it. The push variant instructs agents to treat
# the board as a live, authoritative, continuously-updated feed and to read before each
# significant step and before committing to any design decision, so late-arriving entries are
# reconciled mid-task rather than missed. Prompt-only: per-agent grading and the append-only
# board semantics are unchanged. Default (flag unset) keeps the exact pull behaviour below.
PULL_READ = (
    "Read the board at startup, before a new implementation subproblem or substantial\n"
    "new diagnostic hypothesis, before final integration, and before submission. Decide\n"
    "on a new diagnostic after receiving the view, not in the invocation requesting it.\n"
    "If another worker owns or answered that question, choose a distinct unresolved one\n"
    "unless changed conditions or contradictory evidence justify repetition. Action\n"
    "responses already include fresh views and replace a separate read at those boundaries.\n"
    "Routine local checks do not each require a read, status, or reservation.")
PUSH_READ = (
    "The board is a live, authoritative, continuously updated feed, not a document you\n"
    "read once. Peers and the team publish findings and corrections throughout the task,\n"
    "so an entry you depend on can appear, change, or be retracted at any moment. Treat\n"
    "the board's current state as the shared source of truth you must reconcile your plan\n"
    "with before you write code. Run `sh /tools/context.sh read` BEFORE each significant\n"
    "implementation step and whenever you are about to commit to a design decision -- an\n"
    "interface, an encoding, a register or memory map, a timing or boundary choice, or a\n"
    "test expectation -- not only at startup, before integration, and before submission. A\n"
    "view from more than a step ago may already be stale: re-read and reconcile against the\n"
    "newest FACTs, FAILs, and corrections before turning an assumption into code. If a\n"
    "fresh entry contradicts an assumption your current step depends on, stop and settle it\n"
    "against the board and the original task before continuing; do not keep building on a\n"
    "superseded assumption. Decide on a new diagnostic after receiving the view, not in the\n"
    "invocation requesting it. If another worker owns or answered that question, choose a\n"
    "distinct unresolved one unless changed conditions or contradictory evidence justify\n"
    "repetition. Action responses already include a fresh view, but when a step is about to\n"
    "commit to a design decision, read again rather than act on a view from an earlier step.")


def worker_prompt(task, actor, roster, workspace):
    text = task + "\n\n" + common(len(roster)).format(
        worker=actor, roster=", ".join(roster), workspace=workspace,
        startup=startup(roster.index(actor)),
    ) + "\n"
    if os.environ.get("PROMPT_VARIANT") == "thorough":
        assert text.count(SPEED_LINE) == 1 and text.count(SUBMIT_RULE) == 1, "prompt anchors moved"
        text = text.replace(SPEED_LINE, THOROUGH_SPEED).replace(SUBMIT_RULE, THOROUGH_SUBMIT)
    if os.environ.get("BOARD_SYNC") == "push":
        assert text.count(PULL_READ) == 1, "board read-discipline anchor moved"
        text = text.replace(PULL_READ, PUSH_READ)
    return text
