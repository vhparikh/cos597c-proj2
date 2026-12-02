"""N-worker instructions (N = 5..10): the five-worker prompt with the swarm size
generalized. Workers 2-5 keep their startup directions; workers 6+ cycle through
the directions of workers 2-5 so that every direction gets more hands."""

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


def worker_prompt(task, actor, roster, workspace):
    return task + "\n\n" + common(len(roster)).format(
        worker=actor, roster=", ".join(roster), workspace=workspace,
        startup=startup(roster.index(actor)),
    ) + "\n"
