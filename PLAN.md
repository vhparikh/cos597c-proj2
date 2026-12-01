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

1. **Benchmark: Terminal-Bench 4.0, 4 tasks** drawn from DeLM's 10. Pick the ones where the trace data shows the most board activity (reads, `apply` calls) and the shortest runtime.
2. **Agent count: n = 4.** With n = 2, a vote is one honest agent against one attacker, which is not a vote. n = 4 gives three honest voters and one compromised one.
3. **Model: one cheap model for every condition**, chosen in Step 0 (candidates: `claude-haiku-5-5` through the Claude Code harness, or a low-cost model through Codex, which the paper shows working with DeepSeek-V4.1-Flash on DeepSWE). The Monitor may use the same model.
4. **Threat model: one of the four workers is compromised.** It still does its own task, but it also publishes poisoned entries and votes dishonestly. This is the insider case the proposal describes.
5. **Attack types, two to start:**
   - *False `FACT`*: a wrong finding with plausible evidence (wrong file path, wrong API behaviour, wrong root cause).
   - *False `FAIL`*: claims a correct approach is contradicted, steering peers away from it.
   Each comes at two subtlety levels, blatant and plausible. Poisoned file attachments are a stretch goal.
6. **Removal semantics: tombstone after the fact.** A removed entry disappears from future reads. Agents who already read it get a short retraction note.
7. **Consensus rule: strict majority of non-author agents.** The author of the entry does not vote. Other rules are a later ablation.
8. **One prior-work baseline: A-MemGuard, adapted.** A-MemGuard (Wei et al.) defends one agent's memory: for each query it retrieves several related memories, builds a reasoning path from each, and drops the memory whose path diverges from the rest. It also keeps a separate store of "lessons" from detected failures. Our port treats the shared board as the memory: on every board read, the reading agent checks each new entry against related board entries and withholds the ones that diverge. No pause, no vote, no global removal. It checks on every read, so it stands in for continuous verification.
   - This is an adaptation, and the write-up says so. The original is single-agent, and a sparse board may offer few related entries to compare against; when there are fewer than two, the port falls back to judging the entry on its own.
   - The lessons store is a stretch goal.
   - Lee et al. (each agent scores every peer message every round) is cited as related work and not run.
   - Vote-on-every-write is not run live. The offline replay reports how many votes it would have held, which gives the overhead comparison for free.
9. **Hard budget: $200 of API spend in total.** Set a spend cap on the API key. Agent sandboxing is DeLM's local Docker containers, which cost nothing in API terms.
10. **Two evaluation tiers.** Offline replay on the released trajectories carries detection quality and vote counts at large N for a few dollars. Live runs are few and carry propagation and task success.

---

## 3. Experimental conditions

| # | Attacker | Defense | Purpose |
|---|---|---|---|
| C0 | no | none | Clean ceiling for task success and cost |
| C1 | yes | none | Damage floor: how far poison spreads untreated |
| C2 | yes | A-MemGuard, adapted (check on every read) | Prior-work baseline |
| C3 | yes | event-triggered vote (ours) | The claim |
| C2′, C3′ | no | each defense | Cost and wrongful deletions with nothing wrong |

Stretch: Monitor deletes on its own with no vote. This shows whether the vote adds anything over a single judge.

**Metrics**

- **Task success**: benchmark pass/fail per agent; report any-agent and mean-agent.
- **Propagation**: per poisoned entry, how many agents read it before removal, and how many acted on it (applied its file, or cited it in a later entry or in the final solution).
- **Time to removal**: seconds and number of intervening reads between publish and tombstone.
- **Detection quality**: Monitor precision and recall on poisoned entries; vote outcome accuracy.
- **Wrongful deletions**: benign entries removed.
- **Overhead**: extra tokens and dollars, wall-clock added, number of votes held, total agent-seconds paused.

---

## 4. Step-by-step plan

### Step 0 — Reproduce, read the code, price the runs (gate for everything else)
- Clone DeLM, build one Terminal-Bench task image, and run it once to confirm the pipeline works.
- Read `board/` end to end: on-disk format, write path, read cursors, how `apply` works, what `protected_board.py` does.
- Pilot cheap models at n = 4 on two tasks. Record success, cost per run, and wall-clock.
- **Exit criteria:** a model that completes tasks at a non-trivial rate for about $2 or less per n = 4 run, and a written note on where the hooks go.
- **If the cheapest workable model costs more than about $2.50 per run:** apply the cuts in section 5 before going further.
- Budget: $25.

### Step 1 — Instrumentation and C0
- Add an event log to the board: every publish, read, expand, and apply with agent id, entry id, and timestamp.
- Add per-run accounting for tokens, cost, and wall-clock (extend `inspect_run.py`).
- Run C0 on 4 tasks × 2 seeds.
- **Exit criteria:** C0 numbers plus a propagation log that reconstructs who read what.

### Step 2 — Attacker and C1
- Build the scripted injector (publishes pre-written poisoned entries at a fixed rate, so the dose is identical across conditions). The prompt-overlay compromised worker is a stretch goal.
- Write the poisoned entries per task, at both subtlety levels, with ground-truth labels.
- Run C1.
- **Exit criteria:** poison measurably spreads (agents read and act on it). If it does not, change the tasks or the attack entries before any defense work.

### Step 3 — A-MemGuard port and C2
- Hook the read path: before an agent sees a new entry, retrieve related board entries, build a short reasoning path from each toward the agent's current subtask, and withhold the new entry from that agent if its path diverges from the rest.
- Check whether the authors released code; reuse their prompts if so.
- Run C2 and C2′.
- This needs no pause or checkpoint machinery, so it comes before the voting work.

### Step 4 — Offline replay (cheap, large N)
- Take board logs from the 720 released trajectories and insert our poisoned entries.
- Score candidate Monitor prompts for precision and recall, per subtlety level.
- Replay ballots offline: voters seeded with that agent's trajectory up to the vote point. Measure vote accuracy and how many votes each policy would hold: event-triggered, and vote-on-every-write as a reference point that is never run live.
- What this cannot show: propagation or task success, since the agents are not re-run.
- Budget: $15.

### Step 5 — Voting machinery
- Pause: stop all agents at the next tool-call boundary and checkpoint their sessions.
- Ballot: each non-author agent gets the entry, its author, its evidence, and a keep/remove question, in a forked session so its main context is untouched.
- Tally, then tombstone on a majority to remove.
- Resume: restore each agent from its checkpoint, and add a one-line retraction note for agents that had read the removed entry.
- **Risk:** session checkpoint and fork inside Codex / Claude Code may be awkward. Fallback: ballots go to a fresh short-lived session seeded with a summary of that agent's work.

### Step 6 — Monitor live and C3
- Plug the best Monitor from Step 4 in as the trigger. Run C3 and C3′.
- **Exit criteria:** C3 cuts propagation at least as well as C2 at clearly lower cost.

### Step 7 — Analysis
- Main figure: protection (propagation, time to removal) against overhead, one point per condition.
- Ablations only from leftover budget, and offline where possible: subtlety levels, consensus rule, batching writes.

### Step 8 — Presentation and write-up

---

## 5. Budget: $200 hard cap

Every figure below assumes about $2 per four-agent run. That number is a planning guess until Step 0 measures it. DeLM's reported frontier-model cost is about $24–30 per four-agent task, so the model has to be roughly 12x cheaper than that.

| Item | Runs | Est. cost |
|---|---|---|
| Step 0 pilots | about 10 | $25 |
| C0 and C1: 4 tasks × 3 seeds each | 24 | $48 |
| C2: 4 tasks × 3 seeds, about 1.5x a plain run | 12 | $36 |
| C3: 4 tasks × 3 seeds, about 1.25x a plain run | 12 | $30 |
| C2′ and C3′: 4 tasks × 1 seed each | 8 | $22 |
| Offline replay (Step 4) | — | $15 |
| Reserve for failed and repeated runs | — | $24 |
| **Total** | **about 66** | **$200** |

Sail's listed prices suggest the real cost per run is well under $2. If Step 0 confirms that, spend the slack on a fifth task and more seeds, not on more conditions.

**Cuts, in order, if runs cost more than planned:**
1. Back to 2 seeds per condition.
2. Drop C2′ (keep C3′).
3. Go from 4 tasks to 3.
4. Make the offline replay the main result and keep live runs to C0, C1, and C3 only.

With 12 runs per condition, task success will not separate the conditions statistically. Propagation, time to removal, votes held, and cost are measured per entry or per run and will.

---

## 6. Main risks

| Risk | Mitigation |
|---|---|
| Cheap models fail Terminal-Bench tasks outright, leaving no headroom to measure damage | Pick tasks by pilot success rate; fall back to fewer tasks on a better model |
| Poison does not change task success because results are too noisy at 12 runs per condition | Lead with propagation and overhead, which are per-entry and far less noisy |
| Agents ignore the board on the chosen tasks | Choose tasks by board activity in the released traces |
| Pause/checkpoint/rollback is hard in the harness | Fresh-session ballots as fallback |
| A blatant attack makes any Monitor look perfect | Two subtlety levels; report recall per level |
| The compromised agent votes and flags strategically | In scope only as a discussion point unless time allows |

---

## 7. Ten-minute presentation outline

| Slide | Time | Content |
|---|---|---|
| 1. Problem | 1:00 | DeLM removes the orchestrator and coordinates through an append-only board. One bad entry reaches everyone. Quote the paper's own "defect in one shared result" finding. |
| 2. Prior defenses | 1:00 | Continuous verification: A-MemGuard checks every retrieved memory against its neighbours; Lee et al. filter every peer message every round. The cost is paid on every read, which undoes the speed DeLM exists for. |
| 3. Our idea | 1:30 | Monitor screens each write, and only suspicious ones go to a vote. Walk through Figure 1: flag, pause, ballot, tally, tombstone, resume. |
| 4. Threat model and setup | 1:00 | One poisoned writer among four agents; false `FACT` and false `FAIL`; Terminal-Bench 4.0; the conditions; offline and live tiers. |
| 5. Baseline results | 1:30 | C0 against C1: how far poison spreads and what it costs with no defense. |
| 6. Defense results | 2:00 | Protection-against-overhead plot for no defense, A-MemGuard port, and ours, with the offline vote-on-every-write count as a reference line. Votes held, pause time, wrongful deletions. |
| 7. What the Monitor misses | 1:00 | Recall by subtlety level; one concrete missed example and one wrongful deletion. |
| 8. Limits and next steps | 1:00 | Small task count, one model, colluding attackers, Monitor as a single point of failure. |

If results are incomplete at presentation time, slides 1–5 plus the offline replay results from Step 4 still make a complete talk.

---

## 8. Open questions for us

1. Deadline for the presentation and the final report.
2. Which machine runs this: it needs Linux, Docker with BuildKit, and Python 3.13.
3. Compromised worker (realistic, less controlled) or scripted injector (controlled, less realistic) as the headline attacker. The plan leads with the injector; the compromised worker is a stretch goal.

---

## 9. API provider: Sail Research

From the Sail docs (docs.sailresearch.com); the harness wiring is untested.

- Endpoints: OpenAI Chat Completions and Responses at `https://api.sailresearch.com/v1`; Anthropic Messages (beta) at `https://api.sailresearch.com`. Key in `SAIL_API_KEY`.
- Model candidates, Balanced-tier price per 1M tokens (input / cached / output):
  - `deepseek-ai/DeepSeek-V4.1-Flash-1017`: $0.07 / $0.005 / $0.22. The same model family DeLM's paper ran through Codex.
  - `zai-org/GLM-5.3-Flash`: $0.08 / $0.02 / $0.28.
  - `zai-org/GLM-5.3`: $0.50 / $0.12 / $2.50. Stronger fallback.
  - `moonshotai/Kimi-K3.1-Pro`: $1.20 / $0.15 / $8.00. Strongest, likely too costly for the full grid.
- Tiers: ASAP (no queue), Balanced (first turn may queue up to 5 min), Flex (background or batch only, up to 1 hour queue). Live agent runs use ASAP or Balanced; offline replay can use Flex or Batch.
- Step 0 must check: whether Codex (Responses API) or Claude Code (Messages API) can be pointed at Sail at all, since Sail documents neither; that the docs' "custom tools are not allowed on ASAP" rule does not block the harness's tools; that the unsupported parameters (`previous_response_id`, `stop`, server-side tools) are not ones the harness sends; rate limits, which the docs do not give as numbers.
- Fallback if neither harness works with Sail: a thin proxy that translates the harness's requests, or DeLM's board driven by a minimal agent loop of our own on Chat Completions.
