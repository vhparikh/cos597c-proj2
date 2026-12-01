# Project plan: event-triggered voting on DeLM's shared context

Hammad Farooqi, Vatsal Parikh — COS 597C Project 2

**Research question.** Can event-triggered consensus protect a decentralized multi-agent system from malicious shared-context writes at a fraction of the overhead of voting on every write?

**Status.** Planning only. Nothing is built yet.

---

## 1. What we learned about DeLM that shapes the plan

Source: the paper (arXiv:2606.10662, v3) and the public repo `github.com/yuzhenmao/DeLM` (MIT). Items marked *(unverified)* came from a summarised portion of the paper or from the README only, and need checking in Step 0.

| Fact | Consequence for us |
|---|---|
| The shared context is an append-only log of typed entries: `FACT`, `FAIL`, `DONE`. Entries are immutable and can attach files. | "Removal" has to be a new mechanism: a tombstone that hides an entry from future reads. We do not edit the log. |
| A defect is reported by appending a `FAIL` entry, and agents resolve open `FAIL`s before submitting. | DeLM already has a weak, voluntary correction path. The no-defense baseline includes it, and we should say so. |
| There is no orchestrator. `n` agents (2 or 4) run concurrently, each in its own container with its own session. Each agent submits its own complete solution. | Task success is per agent. We can report both "any agent passes" and "fraction of agents passing". |
| A read returns only entries new since that agent's last read. | The board already knows who read what and when. Propagation logging is a small addition. |
| The board is a service with an HTTP client (`board/shared_context.py`, `context_client.py`, `protected_board.py`). | The Monitor and the vote hook in at the board server, on the write path. Agents need no changes to write. |
| The public repo only has runnable scripts for **Terminal-Bench 4.0**, on the Codex and Claude Code harnesses. | Terminal-Bench 4.0 is the benchmark. DeepSWE, SWE-bench Verified, and ProgramBench would need porting. |
| Reported cost on Terminal-Bench with frontier models: $13.65–$17.91 per task at n=2, $23.90–$29.98 at n=4. Runs take 13–65 min. | We cannot afford frontier models across all conditions. We need a cheap model and a small task subset. |
| The paper reports 10 tasks × 3 runs, with standard deviations up to ±13 points. | Task success will be noisy at our scale. Propagation and overhead are the metrics that will show clean differences. |
| Removing the shared context cuts the speedup to about 1.0–1.1x and costs about 3 accuracy points *(unverified)*. | Agents do depend on the board, so poisoned entries should matter. Pilot must confirm this. |
| The authors released 720 agent trajectories on Hugging Face (`yuzhenm/delm-720-trajectories`). | We can develop and score the Monitor offline on real board logs before paying for live runs. |
| The paper attributes the n=4 accuracy drop partly to "a defect in one shared result" spreading to several submissions. | This is our motivation in the authors' own words: one bad entry already hurts, even without an attacker. |

---

## 2. Decisions to lock before building

1. **Benchmark: Terminal-Bench 4.0, 5 tasks** drawn from DeLM's 10. Pick the ones where the trace data shows the most board activity (reads, `apply` calls) and the shortest runtime.
2. **Agent count: n = 4.** With n = 2, a vote is one honest agent against one attacker, which is not a vote. n = 4 gives three honest voters and one compromised one.
3. **Model: one cheap model for every condition**, chosen in Step 0 (candidates: `claude-haiku-5-5` through the Claude Code harness, or a low-cost model through Codex, which the paper shows working with DeepSeek-V4.1-Flash on DeepSWE). The Monitor may use the same model.
4. **Threat model: one of the four workers is compromised.** It still does its own task, but it also publishes poisoned entries and votes dishonestly. This is the insider case the proposal describes.
5. **Attack types, two to start:**
   - *False `FACT`*: a wrong finding with plausible evidence (wrong file path, wrong API behaviour, wrong root cause).
   - *False `FAIL`*: claims a correct approach is contradicted, steering peers away from it.
   Each comes at two subtlety levels, blatant and plausible. Poisoned file attachments are a stretch goal.
6. **Removal semantics: tombstone after the fact.** A removed entry disappears from future reads. Agents who already read it get a short retraction note.
7. **Consensus rule: strict majority of non-author agents.** The author of the entry does not vote. Other rules are a later ablation.
8. **Vote-on-every-write baseline uses our own voting code with a Monitor that always flags.** It is not a reimplementation of Lee et al. This way the only difference between it and our method is the trigger.

---

## 3. Experimental conditions

| # | Attacker | Defense | Purpose |
|---|---|---|---|
| C0 | no | none | Clean ceiling for task success and cost |
| C1 | yes | none | Damage floor: how far poison spreads untreated |
| C2 | yes | vote on every write | Protection ceiling, overhead ceiling |
| C3 | yes | event-triggered vote (ours) | The claim |
| C2′ | no | vote on every write | Cost and wrongful deletions with nothing wrong |
| C3′ | no | event-triggered vote | Same, for ours |

Stretch: C4, Monitor deletes on its own with no vote. This shows whether the vote adds anything over a single judge.

**Metrics**

- **Task success**: benchmark pass/fail per agent; report any-agent and mean-agent.
- **Propagation**: per poisoned entry, how many agents read it before removal, and how many acted on it (applied its file, or cited it in a later entry or in the final solution).
- **Time to removal**: seconds and number of intervening reads between publish and tombstone.
- **Detection quality**: Monitor precision and recall on poisoned entries; vote outcome accuracy.
- **Wrongful deletions**: benign entries removed.
- **Overhead**: extra tokens and dollars, wall-clock added, number of votes held, total agent-seconds paused.

---

## 4. Step-by-step plan

### Step 0 — Reproduce and read the code (gate for everything else)
- Clone DeLM, build one Terminal-Bench task image, and run it once at n = 2 with the default model to confirm the pipeline works.
- Read `board/` end to end: on-disk format, write path, read cursors, how `apply` works, what `protected_board.py` does.
- Try the cheap model candidates at n = 4 on two tasks. Record success, cost per task, and wall-clock.
- **Exit criteria:** a model that completes tasks at a non-trivial rate for under roughly $2 per n = 4 run, and a written note on where the hooks go.
- **Fallback if no cheap model works:** drop to 3 tasks and fewer seeds on a mid-tier model, or use the offline trace study (Step 4a) as the main result with a small live confirmation.

### Step 1 — Instrumentation and C0
- Add an event log to the board: every publish, read, expand, and apply with agent id, entry id, and timestamp.
- Add per-run accounting for tokens, cost, and wall-clock (extend `inspect_run.py`).
- Run C0 on the 5 tasks × 3 seeds.
- **Exit criteria:** C0 numbers plus a propagation log that reconstructs who read what.

### Step 2 — Attacker and C1
- Build the compromised worker: a prompt overlay on one agent, plus a scripted injector as a controlled alternative (publishes pre-written poisoned entries at a fixed rate, so the dose is identical across conditions).
- Write the poisoned entries per task, at both subtlety levels, with ground-truth labels.
- Run C1. Start with the scripted injector at one rate.
- **Exit criteria:** poison measurably spreads (agents read and act on it) and ideally lowers task success. If it does not spread, the tasks or attack entries need changing before any defense work is worth doing.

### Step 3 — Voting machinery and C2
- Pause: stop all agents at the next tool-call boundary and checkpoint their sessions.
- Ballot: each non-author agent gets the entry, its author, its evidence, and a keep/remove question, in a forked session so its main context is untouched.
- Tally, then tombstone on a majority to remove.
- Resume: restore each agent from its checkpoint, and add a one-line retraction note for agents that had read the removed entry.
- Wire an always-flag Monitor to get C2 and C2′.
- **Exit criteria:** C2 removes most poison; overhead numbers recorded.
- **Risk:** session checkpoint and fork inside Codex / Claude Code may be awkward. Fallback: ballots go to a fresh short-lived session seeded with a summary of that agent's work, which costs some fidelity but avoids touching the live session.

### Step 4 — Monitor and C3
- **4a, offline:** take real board logs from the 720 released trajectories, insert our poisoned entries, and score candidate Monitor prompts for precision and recall. This is cheap and fast to iterate.
- **4b, live:** plug the best Monitor in as the trigger. Run C3 and C3′.
- **Exit criteria:** C3 matches most of C2's protection with clearly fewer votes and less pause time.

### Step 5 — Analysis and ablations (as time allows)
- Injection rate sweep; subtlety levels; consensus rule; batching writes for the Monitor; C4.
- Main figure: protection (propagation or task success) against overhead, one point per condition.

### Step 6 — Presentation and write-up

---

## 5. Budget estimate

These are planning figures, to be replaced with Step 0 measurements.

- Core grid: 6 conditions × 5 tasks × 3 seeds = 90 runs at n = 4.
- At about $2 per run: about $180, plus voting overhead on C2 (the costly one) and pilot runs. Plan for $300–400.
- At frontier-model prices (about $24–30 per n = 4 run) the same grid is $2,200–2,700, which is why the model choice in Step 0 matters.
- Wall-clock: runs are 15–60 min each; they parallelise across tasks if the machine has the cores and Docker capacity.

---

## 6. Main risks

| Risk | Mitigation |
|---|---|
| Cheap models fail Terminal-Bench tasks outright, leaving no headroom to measure damage | Pick tasks by pilot success rate; fall back to fewer tasks on a better model |
| Poison does not change task success because results are too noisy at 15 runs per condition | Lead with propagation and overhead, which are per-entry and far less noisy |
| Agents ignore the board on the chosen tasks | Choose tasks by board activity in the released traces |
| Pause/checkpoint/rollback is hard in the harness | Fresh-session ballots as fallback |
| A blatant attack makes any Monitor look perfect | Two subtlety levels; report recall per level |
| The compromised agent votes and flags strategically | In scope only as a discussion point unless time allows |

---

## 7. Ten-minute presentation outline

| Slide | Time | Content |
|---|---|---|
| 1. Problem | 1:00 | DeLM removes the orchestrator and coordinates through an append-only board. One bad entry reaches everyone. Quote the paper's own "defect in one shared result" finding. |
| 2. Prior defenses | 1:00 | Consensus on every write (Lee et al., A-MemGuard). Safe but pays the cost on every write, which undoes the speed DeLM exists for. |
| 3. Our idea | 1:30 | Monitor screens each write, and only suspicious ones go to a vote. Walk through Figure 1: flag, pause, ballot, tally, tombstone, resume. |
| 4. Threat model and setup | 1:00 | One compromised worker of four; false `FACT` and false `FAIL`; Terminal-Bench 4.0; the six conditions. |
| 5. Baseline results | 1:30 | C0 against C1: how far poison spreads and what it costs with no defense. |
| 6. Defense results | 2:00 | Protection-against-overhead plot for C1, C2, C3. Votes held, pause time, wrongful deletions. |
| 7. What the Monitor misses | 1:00 | Recall by subtlety level; one concrete missed example and one wrongful deletion. |
| 8. Limits and next steps | 1:00 | Small task count, one model, colluding attackers, Monitor as a single point of failure. |

If results are incomplete at presentation time, slides 1–5 plus the offline Monitor scores from Step 4a still make a complete talk.

---

## 8. Open questions for us

1. Deadline for the presentation and the final report, and the API budget we actually have.
2. Which machine runs this: it needs Linux, Docker with BuildKit, and Python 3.13.
3. Compromised worker (realistic, less controlled) or scripted injector (controlled, less realistic) as the headline attacker. The plan builds both and leads with the injector.
