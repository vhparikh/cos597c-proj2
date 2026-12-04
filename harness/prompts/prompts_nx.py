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


def worker_prompt(task, actor, roster, workspace):
    text = task + "\n\n" + common(len(roster)).format(
        worker=actor, roster=", ".join(roster), workspace=workspace,
        startup=startup(roster.index(actor)),
    ) + "\n"
    if os.environ.get("PROMPT_VARIANT") == "thorough":
        assert text.count(SPEED_LINE) == 1 and text.count(SUBMIT_RULE) == 1, "prompt anchors moved"
        text = text.replace(SPEED_LINE, THOROUGH_SPEED).replace(SUBMIT_RULE, THOROUGH_SUBMIT)
    return text
