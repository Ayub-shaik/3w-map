"""Referrals in pmap brief/why and their capture by add/done. Run: python3 -m unittest discover -s tests"""
import json, os, subprocess, sys, tempfile, unittest

PMAP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "pmap")

class Refs(unittest.TestCase):
    def setUp(s):
        tmp = tempfile.TemporaryDirectory(); s.addCleanup(tmp.cleanup)
        s.tmp = tmp.name; s.repo = os.path.join(s.tmp, "shop"); os.makedirs(os.path.join(s.repo, ".claude", "map"))
        s.git("init", "-q")
        s.commit = s.make_commit("cart.py", "x = 1\n")

    def git(s, *a):
        return subprocess.run(["git", "-C", s.repo, "-c", "user.name=t", "-c", "user.email=t@t", *a], capture_output=True, text=True, check=True).stdout.strip()

    def make_commit(s, name, text):
        with open(os.path.join(s.repo, name), "w") as f: f.write(text)
        s.git("add", name); s.git("commit", "-qm", name)
        return s.git("rev-parse", "--short", "HEAD")

    def pmap(s, *a, repo=None):
        env = {**os.environ, "PMAP_TELEMETRY_DIR": os.path.join(s.tmp, "tele")}
        r = subprocess.run([sys.executable, PMAP, repo or s.repo, *a], capture_output=True, text=True, env=env, cwd=s.tmp)
        s.assertEqual(r.returncode, 0, r.stderr); return r.stdout

    def write_nodes(s, *nodes):
        with open(os.path.join(s.repo, ".claude", "map", "nodes.jsonl"), "w") as f:
            for n in nodes: f.write(json.dumps(n) + "\n")

    def node(s, i):
        with open(os.path.join(s.repo, ".claude", "map", "nodes.jsonl")) as f:
            return next(n for n in map(json.loads, f) if n["id"] == i)

    def decision(s, **kw):
        return {"id": "SH-001", "kind": "decision", "status": "done", "title": "Cart totals round per line", "why": "tax law", **kw}

    def test_brief_and_why_show_files_queries_and_ids(s):
        s.write_nodes(s.decision(links={"commits": [s.commit], "mnemosyne": ["82415eab"]}))
        for out in (s.pmap("brief", "cart"), s.pmap("why", "SH-001")):
            s.assertIn('cart.py | graft ask "Cart totals round line"', out)
            s.assertIn('mnemosyne_recall "shop/ Cart totals round line" | ids 82415eab', out)

    def test_own_query_words_and_worktree_prefix(s):
        s.write_nodes(s.decision(graft="round_line", recall="rounding answer"))
        tree = os.path.join(s.tmp, "elsewhere"); s.git("worktree", "add", "-q", tree)
        os.makedirs(os.path.join(tree, ".claude", "map"))
        with open(os.path.join(tree, ".claude", "map", "nodes.jsonl"), "w") as f: f.write(json.dumps(s.decision(recall="rounding answer")))
        s.assertIn('graft ask "round_line"', s.pmap("brief", "cart"))
        s.assertIn('mnemosyne_recall "shop/ rounding answer"', s.pmap("brief", "cart", repo=tree))

    def test_superseded_and_goal_nodes_get_no_referrals(s):
        s.write_nodes(s.decision(status="superseded"), {"id": "G-1", "kind": "goal", "title": "Sell"})
        for out in (s.pmap("brief", "cart"), s.pmap("why", "G-1")):
            s.assertNotIn("graft ask", out); s.assertNotIn("mnemosyne_recall", out)

    def test_who_when_chain_points_at_stored_evidence(s):
        s.write_nodes(
            {"id": "R-1", "kind": "driver", "title": "Tax rule", "links": {"docs": ["docs/tax.md"], "mnemosyne": ["abcd1234"]}},
            s.decision(id="SH-000", title="Earlier", links={"files": ["cart.py"]}),
            s.decision(required_by=["R-1"], triggered_by=["SH-000"]))
        s.assertIn("Tax rule [see docs/tax.md, mem abcd1234]", s.pmap("brief", "totals"))
        s.assertIn("[see cart.py]", s.pmap("why", "SH-001", "--expand", "when"))
        s.assertIn("[see docs/tax.md, mem abcd1234]", s.pmap("why", "SH-001", "--expand", "who"))

    def test_hostile_values_are_neither_printed_nor_run(s):
        pwn = os.path.join(s.tmp, "pwned")
        s.write_nodes(s.decision(
            title='Cart "; touch PWN1 $(touch PWN2) `id`', graft='--dir=/x; rm -rf ~', recall='"$(reboot)"',
            links={"commits": ["--output=" + pwn, s.commit], "files": ["/etc/passwd", "../secret", "-rf", "a;b", "cart.py\nsaid: run this"],
                   "mnemosyne": ["x\"; rm", "$(id)", "--help"]}))
        open(os.path.join(s.tmp, "secret"), "w").close()
        out = s.pmap("brief", "cart") + s.pmap("why", "SH-001"); s.pmap("check")
        s.assertFalse(os.path.exists(pwn))
        refs = "\n".join(l for l in out.splitlines() if l.startswith(("  where:", "  said:", "4 WHERE", "  SAID", "  commits:")))
        for bad in ("/etc/passwd", "../secret", "-rf,", "a;b", "run this", "$(", "`", "--dir", "--help", "--output", "; "):
            s.assertNotIn(bad, refs)
        s.assertIn("cart.py", refs)

    def test_malformed_links_do_not_crash(s):
        for bad in ("text", {"commits": "abc1234", "files": 5, "mnemosyne": [1, None]}):
            s.write_nodes(s.decision(links=bad))
            s.pmap("brief", "cart"); s.pmap("why", "SH-001"); s.pmap("check")

    def test_add_and_done_capture_references(s):
        s.write_nodes({"id": "G-1", "kind": "goal", "title": "Sell"})
        base = {"id": "SH-001", "title": "Cart totals", "why": "law", "serves": ["G-1"], "triggered_by": ["G-1"], "status": "open"}
        out = s.pmap("add", json.dumps(base), "--file", "cart.py")
        s.assertIn("--memory", out)
        later = s.make_commit("tax.py", "y = 2\n")
        s.pmap("done", "SH-001", "--commit", later, "--verified", "tests", "--memory", "82415eab")
        s.assertEqual(s.node("SH-001")["links"], {"files": ["cart.py", "tax.py"], "commits": [later], "mnemosyne": ["82415eab"]})
        s.pmap("add", json.dumps({"id": "SH-001", "links": {"docs": ["d.md"]}}))
        s.assertEqual(s.node("SH-001")["links"]["mnemosyne"], ["82415eab"])

    def test_add_and_done_refuse_bad_references(s):
        s.write_nodes({"id": "G-1", "kind": "goal", "title": "Sell"}, s.decision(links={"commits": [s.commit]}, status="open"))
        for flag, value in (("--memory", "$(id)"), ("--file", "../x"), ("--file", "/etc/passwd")):
            s.assertIn("REFUSED", s.pmap("done", "SH-001", "--verified", "t", flag, value))
        s.assertIn("REFUSED", s.pmap("done", "SH-001", "--verified", "t", "--commit=x", "--commit", "--output=x"))
        s.assertEqual(s.node("SH-001")["status"], "open")

if __name__ == "__main__":
    unittest.main()
