# PMAP: the rulebook (read this first, it is short)

`pmap` keeps a small decision map for a repo: **why** something was done, **who** required it, **when** (what caused it). The map is an index of intent, not the truth: code, docs and newer commits win over it.

## When to look, when to skip
- **Look** (one call, `pmap . brief <words>`) when the task asks why or who, changes behaviour a rule may limit, or changes something other code depends on. In the same shell command, also read the files you need.
- **Skip** the map for a plain bug or lookup that the code answers by itself.
- `where:` lists the node's files and a `graft ask` to run; `said:` is a `mnemosyne_recall` to make (plus stored ids). Follow only the one you need.
- One `brief` is usually enough. Use `why <id>` or `effects <id>` only when it leaves a real question. If it says nothing is recorded, do not search the map again.
- A `CHECK:` line means the note may be out of date: verify it before relying on it.

## Rules for recording
1. **Record a node only if it changes this repo's code or plan, or is pending for it**, and someone would later ask "why is it like this?". Otherwise the commit message is enough.
2. **Link to what really caused it.** `triggered_by` is required (the real cause); `serves` is a goal; `required_by` only when a rule, spec or owner brief demands it.
3. **If nothing in this repo changes because of it, do not record it.**
4. **A good idea with no fitting branch** becomes a pending node (`"status":"open"`) under the right goal.
5. **Look before you add:** `brief` first; `pmap <repo> open` lists pending items.
6. **Use all three stores, not only the map:** the map says *why*; `mnemosyne_recall` says what the owner said or corrected; `graft ask/grep` says where the code lives. Call recall and graft before any wide read, pass the absolute repo path to pmap, and finish with `mnemosyne_remember` plus a committed node.

## Commands you need
```bash
pmap <repo> brief <words>         # matches with why, who, commits, where, said, staleness
pmap <repo> why <id>              # the full chain for one node
pmap <repo> open                  # pending items
pmap <repo> add '{"title":"...","why":"...","serves":["G-X"],"triggered_by":["ID"],"status":"open"}'
pmap <repo> done <id> --commit <hash> --verified "how you checked" --memory <mnemosyne-id>
pmap <repo> check                 # links resolve, new nodes have a trigger and a goal
```
`add` and `done` take `--memory <id>` and `--file <path>` (repeatable); files of linked commits are stored automatically. `add` refuses a decision with no title, why, goal or trigger, or with an unknown id.

## Proof is per repo
Telemetry is read per repo and per task family, never pooled across repos. The first mapping of a repo is a one-time setup cost, shown separately. Nodes created before these rules are grandfathered (`PMAP_STRICT_FROM`, default 2026-11-15).
