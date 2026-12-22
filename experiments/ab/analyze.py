#!/usr/bin/env python3
"""analyze.py DIR : effect sizes with 95% bootstrap intervals (tasks, then runs within task, resampled) and every failure."""
import json, math, random, sys

def mean(x): return sum(x) / len(x)

def effect(rows, key, ratio, n=10000):
    tasks = sorted({r["task"] for r in rows})
    data = {t: {a: [r[key] for r in rows if r["task"] == t and r["arm"] == a and r[key] is not None] for a in "AB"} for t in tasks}
    tasks = [t for t in tasks if data[t]["A"] and data[t]["B"]]
    def stat(sample):
        d = [math.log(mean(b) / mean(a)) if ratio else mean(b) - mean(a) for a, b in sample]
        return math.exp(mean(d)) if ratio else mean(d)
    point = stat([(data[t]["A"], data[t]["B"]) for t in tasks])
    rng = random.Random(7)
    boot = sorted(stat([tuple([rng.choice(data[t][arm]) for _ in data[t][arm]] for arm in "AB")
                        for t in (rng.choice(tasks) for _ in tasks)]) for _ in range(n))
    return point, boot[int(n * .025)], boot[int(n * .975)]

def main(d):
    rows = [json.loads(l) for l in open(d + "/runs.jsonl")]
    for r in rows:
        r["passed"] = int(r["passed"]); r["judge"] = r["judge"] if r["ok"] else 0
    print(f"{len(rows)} runs\n\n| task | arm | n | passed | judge mean | tokens mean | cost $ mean | tool calls | map reads |\n|---|---|---|---|---|---|---|---|---|")
    for t in sorted({r["task"] for r in rows}):
        for a in "AB":
            g = [r for r in rows if r["task"] == t and r["arm"] == a]
            if not g: continue
            j = [r["judge"] for r in g if r["judge"] is not None]
            print(f"| {t} | {a} | {len(g)} | {sum(r['passed'] for r in g)} | {mean(j) if j else float('nan'):.2f} | {mean([r['tokens'] or 0 for r in g]):.0f} | "
                  f"{mean([r['cost_usd'] or 0 for r in g]):.4f} | {mean([sum(x['tool_calls'] for x in r['agents']) for r in g]):.1f} | {mean([sum(x['map_reads'] for x in r['agents']) for r in g]):.1f} |")
    print("\n| class | arm | n | passed | judge mean | tokens mean | cost $ mean |\n|---|---|---|---|---|---|---|")
    for k in sorted({r["klass"] for r in rows}):
        for a in "AB":
            g = [r for r in rows if r["klass"] == k and r["arm"] == a]
            if g: print(f"| {k} | {a} | {len(g)} | {sum(r['passed'] for r in g)} | {mean([r['judge'] or 0 for r in g]):.2f} | {mean([r['tokens'] or 0 for r in g]):.0f} | {mean([r['cost_usd'] or 0 for r in g]):.4f} |")
    print("\nEffect of the map (B vs A):")
    for key, ratio, label in (("tokens", True, "total tokens, ratio B/A"), ("cost_usd", True, "cost, ratio B/A"),
                              ("passed", False, "pass rate, difference"), ("judge", False, "judge score 0-4, difference")):
        p, lo, hi = effect(rows, key, ratio)
        print(f"  {label}: {p:+.3f} [95% {lo:+.3f}, {hi:+.3f}]" if not ratio else f"  {label}: {p:.3f} [95% {lo:.3f}, {hi:.3f}]")
    bad = [r for r in rows if not r["ok"] or not r["passed"] or r.get("retried") or r["denials"] or r["judge"] is None]
    print(f"\nFailures, retries, denials ({len(bad)}):")
    for r in bad: print(f"  {r['run']}: ok={r['ok']} error={r['error']} passed={bool(r['passed'])} judge={r['judge']} retried={bool(r.get('retried'))} denials={r['denials']}")

if __name__ == "__main__":
    main(sys.argv[1])
