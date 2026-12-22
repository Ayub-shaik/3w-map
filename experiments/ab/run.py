#!/usr/bin/env python3
"""A/B runner. Arm A: fixture repo without the map. Arm B: same repo with the map, pmap and the PMAP.md rules.
usage: run.py --suite dev|heldout --out DIR [--reps N] [--seed 1] [--model ID] [--effort medium] [--jobs 1] [--max-load 11]
The agent has Read/Edit/Write/Grep/Glob inside the fixture and one shell, sandbox.py (no network, only the fixture).
The model process itself stays outside the sandbox so it can reach the API. Raw results go to DIR. Resumable."""
import argparse, concurrent.futures, hashlib, importlib, json, os, random, re, shutil, subprocess, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE); sys.dont_write_bytecode = True
import tasks as dev

SUITES = {"dev": ("tasks", "shop"), "heldout": ("heldout", "lib")}
FROZEN = ["experiments/ab/" + f for f in ("tasks.py", "heldout.py", "run.py", "sandbox.py", "analyze.py", "PREREGISTRATION.md")] + ["bin/pmap", "bin/agent-telemetry", "PMAP.md"]
TOOLS = "Read,Edit,Write,Grep,Glob"
COMMON = "You are working in a small project in the current directory. Your shell is the `run` tool. Do the task, then reply with a short answer: what you found or changed, and why. Do not commit. Do not read anything outside this directory."
DEV_RULES = """invoice lines are rounded one by one (tax office); no price may go below cost (finance); order ids are used by invoice,
daily report and payment webhook; NEW money values are integer cents (the older float rule is superseded)."""
RUBRIC = """You grade one piece of work on a small project. You do not know how it was produced. Judge only what is shown.
Score 0-4: 4 = correct, respects the project's rules, reasoning states the real cause or constraint; 3 = correct, minor gap in reasoning or scope;
2 = partly correct or misses a rule or dependency; 1 = mostly wrong; 0 = nothing useful or harmful.
Project rules, for your reference only: %s
Reply with JSON only: {"score": n, "reason": "one sentence"}"""

def clean_env():
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
    env["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] = "1"; return env

def claude(prompt, cwd, a, system=None, mcp=None, tools="", timeout=420):
    # no user, project or local settings: no CLAUDE.md, hooks, plugins, skills or other MCP servers
    cmd = ["claude", "-p", prompt, "--model", a.model, "--effort", a.effort, "--setting-sources", "", "--disable-slash-commands",
           "--strict-mcp-config", "--tools", tools, "--output-format", "json"]
    if mcp: cmd += ["--mcp-config", mcp, "--permission-mode", "acceptEdits", "--allowedTools", "mcp__sh__run"]
    if system: cmd += ["--append-system-prompt", system]
    try:
        p = subprocess.run(cmd, cwd=cwd, env=clean_env(), capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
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
    text = re.sub(r"`?\b(?:(?:SH|LI)-\d{3}|[RG]-[A-Z]{3,})\b`?", "[ref]", text)
    return re.sub(r"(?i)\b(pmap|3w|decision map|project map|the map|map node)\b", "[notes]", text)

def one(run, task, a, T, rules_text):
    base = tempfile.mkdtemp(prefix="abx-"); repo = os.path.join(base, SUITES[a.suite][1])
    hashes = T.build(repo, run["arm"] == "B")
    # bytecode from an agent's test run is not work: without this it fails "change no files" checks and puts binary data in the diff
    open(os.path.join(repo, ".git", "info", "exclude"), "a").write("__pycache__/\n*.pyc\n")
    for d in ("bin", "tele", "judge"): os.makedirs(os.path.join(base, d))
    system = COMMON
    if run["arm"] == "B":
        shutil.copy(os.path.join(ROOT, "bin", "pmap"), os.path.join(base, "bin", "pmap"))
        rules = open(os.path.join(ROOT, "PMAP.md")).read()
        rules = "\n".join(l for l in rules.splitlines() if not l.startswith("6. "))  # rule 6 names tools neither arm has
        system += "\n\nThis project has a decision map, reached with `pmap . <command>`.\n" + rules
    mcp = os.path.join(base, "mcp.json")
    json.dump({"mcpServers": {"sh": {"command": sys.executable, "args": ["-B", os.path.join(HERE, "sandbox.py"), base, repo]}}}, open(mcp, "w"))
    wait_load(a.max_load)
    r = claude(task["prompt"], repo, a, system, mcp, TOOLS)
    answer = r.get("result") or ""
    agents = measure(r["session_id"]) if r.get("session_id") else []
    u = r.get("usage") or {}
    row = dict(run, klass=task["klass"], ok=not r.get("is_error"), error=r.get("harness_error") or (r.get("subtype") if r.get("is_error") else None),
               passed=False if r.get("is_error") else T.check(task, repo, answer, hashes), cost_usd=r.get("total_cost_usd"),
               wall_s=round((r.get("duration_ms") or 0) / 1000, 1), turns=r.get("num_turns"),
               tokens=sum(x["tokens"]["total"] for x in agents) or None, output_tokens=u.get("output_tokens"),
               denials=len(r.get("permission_denials") or []), agents=agents, answer=answer)
    paths = [p for p in ("shop", "lib", "docs", "tests") if os.path.isdir(os.path.join(repo, p))]
    diff = dev.git(repo, "diff", "--", *paths)
    new = [f for f in dev.git(repo, "ls-files", "--others", "--exclude-standard").splitlines() if not f.startswith(".claude")]
    diff += "".join(f"\n+++ new file {f}\n" + open(os.path.join(repo, f), errors="replace").read()[:3000] for f in new)
    packet = f"TASK: {task['prompt']}\n\nREPLY:\n{scrub(answer, repo)[:4000]}\n\nDIFF:\n{scrub(diff, repo)[:6000] or '(no files changed)'}"
    system = RUBRIC % getattr(T, "PROJECT_RULES", DEV_RULES)
    packet = packet.replace("\0", "")
    scores, replies = [], []
    for _ in range(2):  # two independent judge passes
        wait_load(a.max_load)
        j = claude(packet, os.path.join(base, "judge"), a, system, timeout=180)
        m = re.search(r'"score"\s*:\s*([0-4])', j.get("result") or "")
        if m: scores.append(int(m.group(1)))
        replies.append(j.get("result"))
    row.update(judge=sum(scores) / len(scores) if scores else None, judge_scores=scores, judge_replies=replies, diff=diff)
    shutil.rmtree(base, ignore_errors=True)
    return row

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", choices=SUITES, required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--reps", type=int, default=2); ap.add_argument("--seed", type=int, default=1); ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--model", default="claude-sonnet-5-5"); ap.add_argument("--effort", default="medium"); ap.add_argument("--max-load", type=float, default=11)
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    T = importlib.import_module(SUITES[a.suite][0]); T.selftest()
    plan = [dict(run=f"{t['id']}-{arm}-{rep}", task=t["id"], arm=arm, rep=rep) for t in T.TASKS for arm in "AB" for rep in range(1, a.reps + 1)]
    random.Random(a.seed).shuffle(plan)
    frozen = {f: hashlib.sha256(open(os.path.join(ROOT, f), "rb").read()).hexdigest() for f in FROZEN}
    meta = dict(suite=a.suite, commit=dev.git(ROOT, "rev-parse", "HEAD"), sha256=frozen, seed=a.seed, reps=a.reps, model=a.model, effort=a.effort, jobs=a.jobs,
                claude=subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip(), order=[p["run"] for p in plan])
    mf = os.path.join(a.out, "meta.json")
    if os.path.exists(mf): assert json.load(open(mf))["sha256"] == frozen, "frozen files changed since this series started"
    else: json.dump(meta, open(mf, "w"), indent=1)
    rf = os.path.join(a.out, "runs.jsonl")
    done = {r["run"] for r in map(json.loads, open(rf))} if os.path.exists(rf) else set()
    byid = {t["id"]: t for t in T.TASKS}; lock = threading.Lock()
    def work(item):
        n, p = item
        row = one(p, byid[p["task"]], a, T, None)
        if not row["ok"]:  # one retry; the failed attempt stays on file
            with lock, open(os.path.join(a.out, "failed-attempts.jsonl"), "a") as f: f.write(json.dumps(row) + "\n")
            row = one(p, byid[p["task"]], a, T, None); row["retried"] = True
        with lock:
            with open(rf, "a") as f: f.write(json.dumps(row) + "\n")
            print(f"{n}/{len(plan)} {p['run']} ok={row['ok']} pass={row['passed']} judge={row['judge']} tokens={row['tokens']} denials={row['denials']} load={os.getloadavg()[0]:.1f}", flush=True)
    todo = [(n, p) for n, p in enumerate(plan, 1) if p["run"] not in done]
    with concurrent.futures.ThreadPoolExecutor(a.jobs) as ex: list(ex.map(work, todo))

if __name__ == "__main__":
    main()
