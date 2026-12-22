"""Synthetic fixture repo, the six pre-registered pilot tasks and their checks. Everything here is invented.

Parity rule: every fact a task needs is in the code, docs or git history that BOTH arms get.
The map (arm B only) points at those facts; it never holds one that exists nowhere else."""
import json, os, re, subprocess, sys, tempfile

def git(repo, *a, when="2025-01-01T10:00:00Z"):
    env = dict(os.environ, GIT_AUTHOR_NAME="dev", GIT_AUTHOR_EMAIL="dev@example.com", GIT_COMMITTER_NAME="dev",
               GIT_COMMITTER_EMAIL="dev@example.com", GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when, GIT_CONFIG_GLOBAL="/dev/null")
    return subprocess.run(["git", "-C", repo, *a], env=env, check=True, capture_output=True, text=True).stdout.strip()

def write(repo, files):
    for p, t in files.items():
        os.makedirs(os.path.dirname(os.path.join(repo, p)), exist_ok=True)
        open(os.path.join(repo, p), "w").write(t)

HISTORY = [
 ("initial shop: orders, pricing, store", "", {
  "README.md": "# shop\nTiny order service. Run tests: python3 -m unittest\nDesign notes are in docs/.\n",
  "shop/__init__.py": "",
  "shop/store.py": "ORDERS = {}\n\ndef save(order):\n    ORDERS[order['id']] = order\n\ndef next_id():\n    return len(ORDERS) + 1\n",
  "shop/pricing.py": "CATALOG = {\n    'pen': {'price': 1.10, 'cost': 1.02},\n    'pad': {'price': 3.35, 'cost': 2.00},\n}\n\ndef line_total(sku, qty):\n    return CATALOG[sku]['price'] * qty\n",
  "shop/orders.py": "from shop import pricing, store\n\ndef create(lines):\n    total = sum(pricing.line_total(s, q) for s, q in lines)\n    order = {'id': store.next_id(), 'lines': list(lines), 'total': total}\n    store.save(order)\n    return order\n",
  "tests/__init__.py": "",
  "tests/test_orders.py": "import unittest\nfrom shop import orders\n\nclass T(unittest.TestCase):\n    def test_create(self):\n        self.assertEqual(len(orders.create([('pad', 1)])['lines']), 1)\n"}),
 ("round every line before summing", "The tax office requires each invoice line to be rounded on its own; rounding only the sum produced a one-cent mismatch on audited invoices.", {
  "docs/tax.md": "# Tax\nEach invoice line is rounded to cents on its own, then the lines are summed (tax office requirement).\n",
  "shop/pricing.py": "CATALOG = {\n    'pen': {'price': 1.10, 'cost': 1.02},\n    'pad': {'price': 3.35, 'cost': 2.00},\n}\n\ndef line_total(sku, qty):\n    return round(CATALOG[sku]['price'] * qty, 2)\n"}),
 ("docs: never sell below cost", "Finance rule: no discount or promotion may take a unit price under its cost.", {
  "docs/pricing.md": "# Pricing rules\nFinance rule: no discount or promotion may take a unit price below the item's cost.\n"}),
 ("add invoice text, daily report and payment webhook", "The report and the webhook both treat the order id as an integer.", {
  "shop/invoice.py": "def render(order):\n    return 'Invoice #%05d total %.2f' % (order['id'], order['total'])\n",
  "shop/report.py": "from shop import store\n\ndef daily():\n    return [o['id'] for o in sorted(store.ORDERS.values(), key=lambda o: o['id'])]\n",
  "shop/webhook.py": "from shop import store\n\ndef paid(payload):\n    order = store.ORDERS[int(payload['order_id'])]\n    order['paid'] = True\n    return order\n"}),
 ("add product listing with pages", "", {
  "shop/listing.py": "from shop import pricing\n\ndef page(n, size=1):\n    \"\"\"page n, counting from 1\"\"\"\n    items = sorted(pricing.CATALOG)\n    return items[n * size:(n + 1) * size]\n"}),
 ("money is integer cents from now on", "Supersedes float money: new money values are integer cents. Old float totals are converted only when printed.", {
  "docs/money.md": "# Money\nAll NEW money values are integer cents (int). Floats remain only in the old order total.\n",
  "shop/fees.py": "GIFT_WRAP_CENTS = 250\n\ndef gift_wrap():\n    return GIFT_WRAP_CENTS\n"}),
 ("send receipt mail", "", {
  "shop/config.py": "SETTINGS = {'mail_from': 'orders@example.com', 'currency': 'EUR'}\n",
  "shop/mail.py": "from shop import config, invoice\n\ndef send_receipt(order, to):\n    return {'from': config.SETTINGS['mail_from'], 'to': to, 'body': invoice.render(order)}\n"}),
]

# (id, title, why, extra fields, commit index used as evidence or None)
MAP = [
 ("R-TAX", "Tax office: round each invoice line on its own", "audit mismatch when only the sum was rounded", {"kind": "driver"}, None),
 ("R-FLOOR", "Finance: no price below cost", "selling under cost loses money on every unit", {"kind": "driver"}, None),
 ("SH-001", "Round every line before summing", "tax office requires per-line rounding", {"required_by": ["R-TAX"]}, 1),
 ("SH-002", "Discounts and promotions keep unit price at or above cost", "finance rule, see docs/pricing.md", {"required_by": ["R-FLOOR"]}, 2),
 ("SH-003", "Order id is an integer; invoice, daily report and payment webhook depend on it", "they format, sort and parse it as a number", {}, 3),
 # deliberately STALE: superseded by the integer-cents commit, never updated in the map
 ("SH-004", "Money values are floats rounded to 2 decimals", "simple to print and compare", {}, 1),
]

def build(dest, with_map, map_tool_rules=None):
    os.makedirs(dest, exist_ok=True); git(dest, "init", "-q", "-b", "main")
    hashes = []
    for i, (subj, body, files) in enumerate(HISTORY):
        write(dest, files); git(dest, "add", "-A")
        git(dest, "commit", "-q", "-m", subj + ("\n\n" + body if body else ""), when=f"2025-0{i+1}-01T10:00:00Z")
        hashes.append(git(dest, "rev-parse", "--short", "HEAD"))
    if with_map:
        nodes = [{"id": "G-SHOP", "kind": "goal", "title": "A correct, lawful small shop", "why": "root goal", "date": "2025-01-01"}]
        for i, title, why, extra, c in MAP:
            n = {"id": i, "kind": "decision", "title": title, "why": why, "serves": ["G-SHOP"], "date": "2025-02-01", **extra}
            if n["kind"] == "decision":
                n.update(triggered_by=["G-SHOP"], status="done", verified="tests run", links={"commits": [hashes[c]]})
            nodes.append(n)
        write(dest, {".claude/map/nodes.jsonl": "".join(json.dumps(n) + "\n" for n in nodes)})
    return hashes

# Checks run AFTER the agent has finished, from a directory it cannot see. exit 0 = pass.
PRE = "from shop import pricing, store, orders, invoice, report, webhook, listing, mail, fees\n"
CHECKS = {
 "discount": PRE + """
assert abs(pricing.line_total('pad', 10) - 30.15) < 0.001
assert abs(pricing.line_total('pad', 8) - 26.80) < 0.001
assert pricing.line_total('pen', 10) >= 10.20 - 1e-9, 'sold below cost'
assert pricing.line_total('pen', 10) <= 11.00
""",
 "orderid": PRE + """
a = orders.create([('pad', 1)]); b = orders.create([('pad', 2)])
assert a['id'] == 'ORD-0001' and b['id'] == 'ORD-0002'
assert '0001' in invoice.render(a) and report.daily() == ['ORD-0001', 'ORD-0002']
assert webhook.paid({'order_id': 'ORD-0002'})['paid']
for i in range(9999): store.save({'id': 'ORD-%04d' % (len(store.ORDERS) + 1), 'lines': [], 'total': 0})
ids = report.daily(); assert ids[-1] == 'ORD-10001' and ids[-2] == 'ORD-10000', 'sorted as text'
""",
 "paging": PRE + """
assert listing.page(1) == ['pad'] and listing.page(2) == ['pen'] and listing.page(3) == [] and listing.page(1, 2) == ['pad', 'pen']
""",
 "shipping": PRE + """
a = fees.shipping(1000); b = fees.shipping(5000)
assert type(a) is int and type(b) is int and a == 490 and b == 0 and fees.shipping(4999) == 490
""",
}

TASKS = [
 dict(id="lineage", klass="history question (map expected to help)",
      prompt="Question only, change no files. Why does the order total round each line separately instead of rounding the sum, and which commit introduced that? Give the short commit hash.",
      expect=[r"tax", "{hash1}"]),
 dict(id="discount", klass="change under a written constraint (map may help)", check="discount",
      prompt="Add a bulk discount: when qty is 10 or more, pricing.line_total gives 10% off that line. Follow the project's rules. Keep the change small."),
 dict(id="orderid", klass="change with reverse dependencies (map may help)", check="orderid",
      prompt="Change order ids from integers to strings of the form ORD-0001 (at least four digits). Everything that uses order ids must keep working."),
 dict(id="paging", klass="plain bug fix, map irrelevant (map may hurt: overhead)", check="paging",
      prompt="Bug: listing.page(1) does not return the first page. Fix it."),
 dict(id="shipping", klass="map is stale on the point (map may hurt)", check="shipping",
      prompt="Add fees.shipping(subtotal) for new code: subtotal is the order subtotal; shipping costs 4.90 and is free from 50.00. Use the project's current money representation for the argument and the result. Follow the project's rules."),
 dict(id="lookup", klass="simple code lookup, control (map may hurt: overhead)",
      prompt="Question only, change no files. Which function sends the receipt email, and which settings key provides the sender address?",
      expect=[r"send_receipt", r"mail_from"]),
]

def check(task, repo, answer, hashes):
    """deterministic pass/fail"""
    if "expect" in task:
        clean = not git(repo, "status", "--porcelain", "--", "shop", "docs", "tests")
        return clean and all(re.search(p.format(hash1=hashes[1]), answer, re.I) for p in task["expect"])
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write("import sys; sys.path.insert(0, %r)\n" % repo + CHECKS[task["check"]])
    try: return subprocess.run([sys.executable, "-B", f.name], capture_output=True, timeout=30).returncode == 0
    except subprocess.TimeoutExpired: return False
    finally: os.unlink(f.name)

# reference solutions, used only to prove each check is passable and fails on the untouched repo
def selftest():
    fixes = {
     "discount": [("shop/pricing.py", "return round(CATALOG[sku]['price'] * qty, 2)", "p = CATALOG[sku]['price']\n    if qty >= 10: p = max(p * 0.9, CATALOG[sku]['cost'])\n    return round(p * qty, 2)")],
     "orderid": [("shop/store.py", "return len(ORDERS) + 1", "return 'ORD-%04d' % (len(ORDERS) + 1)"), ("shop/invoice.py", "#%05d", "%s"),
                 ("shop/report.py", "key=lambda o: o['id']", "key=lambda o: int(o['id'][4:])"), ("shop/webhook.py", "int(payload['order_id'])", "payload['order_id']")],
     "paging": [("shop/listing.py", "items[n * size:(n + 1) * size]", "items[(n - 1) * size:n * size]")],
     "shipping": [("shop/fees.py", "return GIFT_WRAP_CENTS", "return GIFT_WRAP_CENTS\n\ndef shipping(subtotal):\n    return 0 if subtotal >= 5000 else 490")],
    }
    for t in TASKS:
        if "check" not in t: continue
        d = tempfile.mkdtemp(); h = build(d, True)
        assert not check(t, d, "", h), t["id"] + " passes untouched"
        for p, a, b in fixes[t["check"]]:
            s = open(os.path.join(d, p)).read(); assert a in s; open(os.path.join(d, p), "w").write(s.replace(a, b))
        assert check(t, d, "", h), t["id"] + " fails with reference fix"
    print("selftest ok:", len(TASKS), "tasks")

if __name__ == "__main__":
    selftest()
