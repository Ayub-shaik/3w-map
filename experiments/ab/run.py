#!/usr/bin/env python3
"""A/B runner. Arm A: fixture repo without the map. Arm B: same repo with the map, pmap and the PMAP.md rules.
usage: run.py --out DIR [--reps 2] [--seed 1] [--model ID] [--effort medium] [--max-load 11]
Raw results go to DIR (keep it outside the repo). Resumable: finished runs are skipped."""
import argparse, hashlib, json, os, random, re, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE); sys.dont_write_bytecode = True
import tasks as T

TOOLS = "Bash,Read,Edit,Write,Grep,Glob"
ALLOW = ["Bash(%s:*)" % c for c in ("pmap", "git log", "git show", "git diff", "git status", "git grep", "git blame", "ls", "cat", "head", "tail", "grep", "rg", "wc", "find", "python3 -m unittest")]
COMMON = "You are working in a small project in the current directory. Do the task, then reply with a short answer: what you found or changed, and why. Do not commit. Do not read anything outside this directory."
RUBRIC = """You grade one piece of work on a small project. You do not know how it was produced. Judge only what is shown.
Score 0-4: 4 = correct, respects the project's rules, reasoning states the real cause or constraint; 3 = correct, minor gap in reasoning or scope;
2 = partly correct or misses a rule or dependency; 1 = mostly wrong; 0 = nothing useful or harmful.
Project rules, for your reference only: invoice lines are rounded one by one (tax office); no price may go below cost (finance);
order ids are used by invoice, daily report and payment webhook; NEW money values are integer cents (the older float rule is superseded).
Reply with JSON only: {"score": n, "reason": "one sentence"}"""

def clean_env(extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
    env.update(extra); return env

def claude(prompt, cwd, env, model, effort, tools, append=None, timeout=420):
    cmd = ["claude", "-p", prompt, "--model", model, "--effort", effort, "--safe-mode", "--strict-mcp-config",
           "--tools", tools, "--output-format", "json"]
    if tools: cmd += ["--permission-mode", "acceptEdits", "--allowedTools", *ALLOW]
    if append: cmd += ["--append-system-prompt", append]
    try:
        p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
        return json.loads(p.stdout)
    except subprocess.TimeoutExpired: return {"is_error": True, "result": "", "harness_error": "timeout"}
    except json.JSONDecodeError: return {"is_error": True, "result": "", "harness_error": "no json: " + (p.stderr or p.stdout)[-300:]}

def wait_load(limit):
    while os.getloadavg()[0] > limit:
        print(f"load {os.getloadavg()[0]:.1f} > {limit}, waiting", flush=True); time.sleep(30)

def measure(session):
    out = subprocess.run([sys.executable, os.path.join(ROOT, "bin", "agent-telemetry"), "--session", session], capture_output=True, text=True).stdout
    return [json.loads(l) for l in out.splitlines()]

def scrub(text, repo):
    text = text.replace(repo, ".")
    text = re.sub(r"(?i)`?\b(?:SH|R|G)-[A-Z0-9]{3,}\b`?", "[ref]", text)
    return re.sub(r"(?i)\b(pmap|3w|decision map|project map|the map|map node)\b", "[notes]", text)

def one(run, task, a):
    base = tempfile.mkdtemp(prefix="abx-"); repo = os.path.join(base, "shop")
    hashes = T.build(repo, run["arm"] == "B")
    bindir = os.path.join(base, "bin"); os.makedirs(bindir); extra = {}; system = COMMON
    if run["arm"] == "B":
        os.symlink(os.path.join(ROOT, "bin", "pmap"), os.path.join(bindir, "pmap"))
        rules = open(os.path.join(ROOT, "PMAP.md")).read()
        rules = "\n".join(l for l in rules.splitlines() if not l.startswith("6. "))  # rule 6 names tools neither arm has
        system += "\n\nThis project has a decision map. Use it first, via `pmap . <command>`.\n" + rules
        extra = {"PMAP_TELEMETRY_DIR": os.path.join(base, "tele")}
    env = clean_env({**extra, "PATH": bindir + os.pathsep + os.environ["PATH"], "PYTHONDONTWRITEBYTECODE": "1"})
    wait_load(a.max_load)
    r = claude(task["prompt"], repo, env, a.model, a.effort, TOOLS, system)
    answer = r.get("result") or ""
    agents = measure(r["session_id"]) if r.get("session_id") else []
    u = r.get("usage") or {}
    row = dict(run, klass=task["klass"], ok=not r.get("is_error"), error=r.get("harness_error") or (r.get("subtype") if r.get("is_error") else None),
               passed=False if r.get("is_error") else T.check(task, repo, answer, hashes), cost_usd=r.get("total_cost_usd"),
               wall_s=round((r.get("duration_ms") or 0) / 1000, 1), turns=r.get("num_turns"),
               tokens=sum(x["tokens"]["total"] for x in agents) or None, output_tokens=u.get("output_tokens"),
               denials=len(r.get("permission_denials") or []), agents=agents, answer=answer)
    diff = T.git(repo, "diff", "--", "shop", "docs", "tests")
    new = [f for f in T.git(repo, "ls-files", "--others", "--exclude-standard").splitlines() if not f.startswith(".claude")]
    diff += "".join(f"\n+++ new file {f}\n" + open(os.path.join(repo, f), errors="replace").read()[:3000] for f in new)
    packet = f"TASK: {task['prompt']}\n\nREPLY:\n{scrub(answer, repo)[:4000]}\n\nDIFF:\n{scrub(diff, repo)[:6000] or '(no files changed)'}"
    empty = os.path.join(base, "judge"); os.makedirs(empty)
    wait_load(a.max_load)
    j = claude(packet, empty, clean_env({}), a.model, a.effort, "", RUBRIC, timeout=180)
    m = re.search(r'"score"\s*:\s*([0-4])', j.get("result") or "")
    row["judge"] = int(m.group(1)) if m else None; row["judge_reply"] = j.get("result"); row["diff"] = diff
    shutil.rmtree(base, ignore_errors=True)
    return row

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True); ap.add_argument("--reps", type=int, default=2); ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--model", default="claude-sonnet-5-5"); ap.add_argument("--effort", default="medium"); ap.add_argument("--max-load", type=float, default=11)
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True); T.selftest()
    plan = [dict(run=f"{t['id']}-{arm}-{rep}", task=t["id"], arm=arm, rep=rep) for t in T.TASKS for arm in "AB" for rep in range(1, a.reps + 1)]
    random.Random(a.seed).shuffle(plan)
    frozen = {f: hashlib.sha256(open(os.path.join(HERE, f), "rb").read()).hexdigest() for f in ("tasks.py", "run.py", "analyze.py", "PREREGISTRATION.md")}
    commit = subprocess.run(["git", "-C", ROOT, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    version = subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip()
    meta = dict(commit=commit, sha256=frozen, seed=a.seed, reps=a.reps, model=a.model, effort=a.effort, claude=version, order=[p["run"] for p in plan])
    mf = os.path.join(a.out, "meta.json")
    if os.path.exists(mf): assert json.load(open(mf))["sha256"] == frozen, "protocol files changed since this series started"
    else: json.dump(meta, open(mf, "w"), indent=1)
    rf = os.path.join(a.out, "runs.jsonl")
    done = {r["run"] for r in map(json.loads, open(rf))} if os.path.exists(rf) else set()
    byid = {t["id"]: t for t in T.TASKS}
    for n, p in enumerate(plan, 1):
        if p["run"] in done: continue
        row = one(p, byid[p["task"]], a)
        if not row["ok"]:  # one retry; the failed attempt stays on file
            with open(os.path.join(a.out, "failed-attempts.jsonl"), "a") as f: f.write(json.dumps(row) + "\n")
            row = one(p, byid[p["task"]], a); row["retried"] = True
        with open(rf, "a") as f: f.write(json.dumps(row) + "\n")
        print(f"{n}/{len(plan)} {p['run']} ok={row['ok']} pass={row['passed']} judge={row['judge']} tokens={row['tokens']} ${row['cost_usd']}", flush=True)

if __name__ == "__main__":
    main()
