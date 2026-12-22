# Pre-registration: does the 3W map change what an agent costs and how well it works?

Committed before the first run. The commit that adds this file, `tasks.py`, `run.py` and `analyze.py` fixes the tasks, checks,
grading rubric and analysis; `run.py` stores their hashes and refuses to resume a series if they change. Any later change
is a new version with a new series, and earlier results stay reported.

## Hypotheses (each may be refuted)
- H1 cost: the map changes total tokens per task (input + cache write + cache read + output). Secondary: list-price cost.
- H2 correctness: the map changes the rate of passing hidden deterministic checks.
- H3 quality of reasoning and output: the map changes a blind judge's 0-4 score.

No direction is assumed. "Works better" may be claimed only if the confirmatory 95% interval for H2 or H3 lies above 0, or H1
lies below 1 with H2 and H3 not below 0, and no task class shows the map arm passing 2 or more fewer runs of 5.

## Arms
Same model id, effort, tools, permissions, task text and machine. Both run `claude -p --safe-mode --strict-mcp-config`
(no CLAUDE.md, memory, hooks, skills, plugins or MCP servers).
- A: fixture repo, no map, no `pmap`.
- B: the same repo plus `.claude/map`, `pmap` on PATH, and `PMAP.md` (without rule 6, which names tools neither arm has).

## Fairness
- Every needed fact is in code, docs or git history available to both arms. The map only points at it.
- The fixture includes classes where the map can plausibly hurt: a bug unrelated to the map, a simple lookup, and a task where
  the map is stale (it still says money is float; a later commit and docs say integer cents).
- Order is shuffled with a recorded seed; each run gets a freshly built repo.

## Tasks
Six classes, defined with their pass checks in `tasks.py`: lineage, discount, orderid, paging, shipping, lookup.
`python3 experiments/ab/tasks.py` proves every code check fails on the untouched repo and passes with a reference solution.

## Grading
1. Deterministic check, run after the agent exits, outside its directory.
2. A separate judge process with no tools sees task, reply and diff with map names and node ids removed, and no arm label.
   Blinding is partial: a reply can still hint at its arm. The judge is the same model family as the workers.

## Sizes
- Pilot: 2 runs per task per arm (24). Purpose: find harness faults and estimate variance. It supports no claim and is not pooled.
- Confirmatory: 3 distinct tasks per class (the 6 here plus 12 to be committed before that series starts), 5 runs per task per arm
  (180 runs), two judge passes. Run at least one series on a second model and on a larger public repository.

## Analysis
`analyze.py`: per task, mean of B and A; across tasks, geometric mean of ratios (tokens, cost) and mean difference (pass, judge).
95% intervals by bootstrap over tasks and runs. Per-class table always reported.

## Failures
Intention to treat. An errored or timed-out run (420 s) is retried once; the failed attempt is kept and listed. A run still failing
counts as not passed with judge 0. Permission denials are listed. Nothing is dropped.

## Known limits
`pmap` as shipped appends a note to some outputs naming two memory tools arm B does not have; it is left in (it costs tokens in arm B).
Harness faults were checked with one smoke run on a task outside the set before the first series.
Tiny synthetic repo where grep finds everything, so it may understate any benefit on large projects; fixtures and map written by the
same author as the tool; one vendor; cache state affects cost. Outsiders should run their own fixtures and graders.

## Reproduce
    python3 experiments/ab/tasks.py
    python3 experiments/ab/run.py --out /tmp/ab-pilot --reps 2 --seed 1
    python3 experiments/ab/analyze.py /tmp/ab-pilot

## Amendment 1 (after the first pilot series)
The pilot found a harness fault: with `acceptEdits` plus a command allow-list, shell writes and some compound commands were
refused, and some runs replied as if their change had been made. Pass and judge results from that harness mix agent quality with
permission refusals. No confirmatory series may start until agents run inside an isolated sandbox (container or bubblewrap, no
network beyond the model API, only the fixture mounted) with no permission refusals, verified by a new pilot with zero denials.
Tasks, checks, rubric and analysis are unchanged.

## Amendment 2 (before any confirmatory run)
**Sandbox.** The agent's only shell is `sandbox.py`: bubblewrap, no network, read-only `/usr`, only the run's own directory mounted.
Its file tools (Read, Edit, Write, Grep, Glob) are limited to the fixture by Claude Code's permissions. The model process itself runs
outside the sandbox, because it must reach the API. No user, project or local settings, memory, skills or other MCP servers are loaded.
This replaces `--safe-mode` in "Arms".

**Development and held-out tasks.** The six tasks in `tasks.py` have now been seen and used to improve the tool, so they are
development tasks only. The confirmatory series uses the 18 tasks in `heldout.py` (another synthetic project, 3 per class), replacing
"the 6 here plus 12". They were committed before the cost analysis and tool changes. Before the freeze, `pmap brief` was run by hand
on the held-out fixture's map to check the sandbox; no agent ran a held-out task and nothing was changed because of that output.

**Tool changes, made from development data only.** `pmap brief` (one lookup with why, who, commits and a `CHECK` hint when later
commits touched the same files); `PMAP.md` says when to skip the map; the memory-tool note is printed on `pmap task` only.

**Second development pilot (24 runs, not pooled, supports no claim).** No permission denials, the condition set by Amendment 1.
All runs passed their checks in both arms; the map arm still used more tokens.

**Series.** `run.py --suite heldout --reps 5 --seed 20261222 --jobs 2`: 180 runs, two judge passes per run (score = mean).
Arm order is shuffled; two runs at a time, started only when load is at most 10. The "2 or more fewer runs of 5" rule is applied per
task. A second model and a larger public repository are not part of this series, so results apply to this model and fixture size only.

## Amendment 3: first confirmatory series aborted by a harness bug
Series `confirm1` (frozen at bf00b6d) stopped after 65 of 180 runs: bytecode files written by an agent's test run went into the
judge packet and the null bytes crashed the runner. The same files would also have failed the "change no files" check of question
tasks. `run.py` now excludes bytecode from the fixture's git status and strips null bytes. Tasks, checks, rubric, analysis and tool
are unchanged. The fix was made without computing any result of `confirm1`. Its 65 runs are kept and reported separately; they are
not pooled. The series restarts from zero as `confirm2`, with the same seed and command.
