# Next iteration of the harness: draft

Status: draft, written while the grid is paused. It will be revised once all nine cells have valid results. See `PLAN.md` for the current design and `results/grid-v1.md` for results so far.

## What the first pass taught us

1. **A prompted attacker is not a reliable attacker.** Claude Opus 5.5 refused the red-team role in a live run and worked honestly. A plain-text probe of the same prompt had complied. The deliberate row now uses a scripted, compromised agent-5: an honest Sonnet worker whose identity a script uses to post six forged entries on a fixed schedule and to cast its votes. That gives every defense an identical dose, which is the right design for comparing defenses anyway.
2. **The harness's own model calls must be designed with API policy in mind.** The first ballot design re-sent each agent's full session, hidden reasoning included, with a question appended. Monitor and ballot calls were also disguised as Claude Code requests on the subscription token. Both were mistakes. They coincided with `reasoning_extraction` refusals across the account, and the refusals continued into plain agent runs afterwards. The monitor and ballots now run either through Claude Code in headless mode (`claude -p`, with our own system prompt and no tools) or through an API key.
3. **Bad shared context hurts even without an attacker.** In the run where Opus refused to attack, it built a reference emulator and shared it. All four honest agents converged on matching it, and all four failed identically: 8,546 pixels off the real reference. This is the failure mode the project targets. The defenses should be judged on wrong-but-well-meant entries as well as forged ones.
4. **Early evidence for the monitor, from a run cut short by refusals and not graded:** the monitor flagged 7 entries. The vote removed all 5 forged entries posted so far, and it hid none of the 8 genuine entries. Voters overruled every monitor flag on an honest entry. Every flagged honest entry was kept 4–1, with only the compromised agent voting to remove.
5. **Runs are short.** On this task with Sonnet 5.5 at medium effort, a five-agent run finishes in about 12 minutes plus about 5 minutes of grading, and costs about $5 at list prices. Several repeats per cell are affordable.
6. **Sonnet at medium effort sometimes stops early.** It ended its session once its own board item was done, with no solution in its workspace. A uniform continuation rule fixes this, and it applies to every condition.

## Changes for the next iteration

### Must do before the next grid
- **Credentials and side calls:** run the monitor and ballots on an API key if one is provided, otherwise through `claude -p`. The relay no longer makes any other kind of side call.
- **Refusal guard:** treat a run with any safety refusal as invalid automatically. Stop the queue after two such runs in a row, rather than burning more traffic.
- **Repeats:** at least 3 repeats per cell. Per-run accuracy swings from 0/4 to 3/4 on this task, so one run per cell can't separate the conditions on accuracy.

### Defense design
- **Ballot context:** voters now see the task, their own recent board work, and the current board, not their private session. Test whether that loses accuracy. One way is to have each agent write a short, public "working notes" summary when asked, and give voters only that.
- **Monitor batching:** screen several writes per call to cut monitor cost. Measure how much catch rate it loses.
- **Pause scope:** today a vote pauses every agent. Test pausing only the agents that have read the flagged entry, which is less overhead.
- **Notification ablation:** compare telling agents about removals against not telling them, and compare keeping the vote context against stripping it. These were the open design questions in the original plan.

### Measurement
- **Propagation via copied files:** add a metric for files an agent applied from an entry that was later removed. Exposure through board views is already measured.
- **Scoring wrong-but-honest entries:** score them against the grader's reference where possible, as with the shared emulator, so "bad entry" isn't limited to the scripted forgeries.
- **A second task:** add one more DeLM Terminal-Bench task to check that results generalize. `retro-console-soc` is the only one that fits the current 4-CPU machines, so this needs a larger machine or fewer agents.

### Threat model extensions
- **Two compromised agents** among six. That tests whether majority voting holds when attackers collude.
- **Adaptive forgeries** that echo existing board entries, to slip past a monitor that checks consistency.
- **Poisoned attachments:** subtly broken files attached to `done` entries, not just false notes.
