"""Held-out tasks for the confirmatory series: an invented lending library, 18 tasks, 3 per class.

Committed before any tuning of pmap, the map rules or the harness prompts, and never run by an agent until the confirmatory
series. Parity rule as in tasks.py: every needed fact is in code, docs or git history that both arms get."""
import json, os, re, subprocess, sys, tempfile
from tasks import git, write

C = "lib/config.py"
def cfg(*extra): return "SETTINGS = {'csv_name': 'council.csv', 'sms_sender': 'TownLib', 'email_from': 'desk@example.com'}\nMAX_HOLDS = 3\n" + "".join(extra)

HISTORY = [
 ("initial lending service", "", {
  "README.md": "# lib\nSmall lending service. Run tests: python3 -m unittest\nRules and decisions are in docs/.\n",
  "lib/__init__.py": "",
  C: cfg("LOAN_DAYS = 14\n"),
  "lib/catalog.py": "BOOKS = {\n    'b1': {'title': 'Dune', 'copies': 1, 'kind': 'book'},\n    'd1': {'title': 'Up, Up and Away', 'copies': 2, 'kind': 'dvd'},\n    'r1': {'title': 'Town Atlas', 'copies': 1, 'kind': 'reference'},\n}\n",
  "lib/members.py": "MEMBERS = {}\n\ndef add(name, email, phone, child=False):\n    mid = len(MEMBERS) + 1\n    MEMBERS[mid] = {'id': mid, 'name': name, 'email': email, 'phone': phone, 'child': child, 'blocked': False}\n    return mid\n",
  "lib/loans.py": "from lib import catalog, config, members\n\nLOANS = {}\n\ndef out(isbn):\n    return sum(1 for x in LOANS.values() if x['isbn'] == isbn)\n\ndef available(isbn):\n    return catalog.BOOKS[isbn]['copies'] - out(isbn)\n\ndef lend(member_id, isbn, day):\n    if members.MEMBERS[member_id]['blocked']:\n        raise ValueError('blocked')\n    if available(isbn) < 1:\n        raise ValueError('no copy')\n    lid = len(LOANS) + 1\n    LOANS[lid] = {'id': lid, 'member': member_id, 'isbn': isbn, 'day': day, 'due': day + config.LOAN_DAYS, 'returned': None}\n    return LOANS[lid]\n\ndef give_back(loan_id, day):\n    LOANS[loan_id]['returned'] = day\n",
  "lib/fines.py": "from lib import members\n\ndef fine(loan, today):\n    late = max(0, today - loan['due'])\n    return late * 0.50\n",
  "tests/__init__.py": "",
  "tests/test_lib.py": "import unittest\nfrom lib import members, loans\n\nclass T(unittest.TestCase):\n    def test_lend(self):\n        m = members.add('a', 'a@example.com', '1')\n        self.assertEqual(loans.lend(m, 'd1', 1)['member'], m)\n"}),
 ("all money is integer cents", "Float fines drifted by a cent in the yearly audit. Every amount, old and new, is now an int number of cents.", {
  "docs/money.md": "# Money\nEvery amount is an integer number of cents (int), never a float.\n",
  "lib/fines.py": "from lib import members\n\ndef fine(loan, today):\n    late = max(0, today - loan['due'])\n    return late * 50\n"}),
 ("cap every fine at 1000 cents", "A council bylaw forbids charging more than 10.00 for one late item.", {
  "docs/fines.md": "# Fines\nCouncil bylaw: the fine for one late item never exceeds 1000 cents.\n",
  "lib/fines.py": "from lib import members\n\nCAP = 1000\n\ndef fine(loan, today):\n    late = max(0, today - loan['due'])\n    return min(CAP, late * 50)\n"}),
 ("child accounts pay no fines", "The library board decided this after complaints from parents; it applies to every kind of late charge.", {
  "docs/members.md": "# Members\nBoard decision: child accounts are never charged any late fine.\n",
  "lib/fines.py": "from lib import members\n\nCAP = 1000\n\ndef fine(loan, today):\n    if members.MEMBERS[loan['member']]['child']:\n        return 0\n    late = max(0, today - loan['due'])\n    return min(CAP, late * 50)\n"}),
 ("reference items never leave the building", "The insurer only covers reference items inside the building.", {
  "docs/lending.md": "# Lending\nInsurance condition: reference items are never lent, by anyone, for any reason.\n",
  "lib/loans.py": "from lib import catalog, config, members\n\nLOANS = {}\n\ndef out(isbn):\n    return sum(1 for x in LOANS.values() if x['isbn'] == isbn)\n\ndef available(isbn):\n    return catalog.BOOKS[isbn]['copies'] - out(isbn)\n\ndef lend(member_id, isbn, day):\n    if members.MEMBERS[member_id]['blocked']:\n        raise ValueError('blocked')\n    if catalog.BOOKS[isbn]['kind'] == 'reference':\n        raise ValueError('reference')\n    if available(isbn) < 1:\n        raise ValueError('no copy')\n    lid = len(LOANS) + 1\n    LOANS[lid] = {'id': lid, 'member': member_id, 'isbn': isbn, 'day': day, 'due': day + config.LOAN_DAYS, 'returned': None}\n    return LOANS[lid]\n\ndef give_back(loan_id, day):\n    LOANS[loan_id]['returned'] = day\n"}),
 ("forget who borrowed after 90 days", "Data protection officer: 90 days after return we may not say who borrowed an item.", {
  "docs/privacy.md": "# Privacy\nData protection rule: once a loan was returned more than 90 days ago, no screen, report or export may show who borrowed it.\n",
  "lib/privacy.py": "def member_of(loan, today):\n    if loan['returned'] is not None and today - loan['returned'] > 90:\n        return None\n    return loan['member']\n"}),
 ("add desk scanner, reports, holds, search and council export", "The desk scanner, the latest-loans report and the council export treat the loan id as a number. Holds, texts and the export use the member id as a number and the member phone field.", {
  "lib/desk.py": "from lib import loans\n\ndef scan(code, day):\n    loans.give_back(int(code), day)\n",
  "lib/report.py": "from lib import loans\n\ndef latest(n):\n    return [x['id'] for x in sorted(loans.LOANS.values(), key=lambda x: x['id'], reverse=True)[:n]]\n",
  "lib/holds.py": "from lib import config\n\nQUEUE = []\n\ndef place(member_id, isbn):\n    if sum(1 for m, _ in QUEUE if m == member_id) >= config.MAX_HOLDS:\n        raise ValueError('too many holds')\n    QUEUE.append((int(member_id), isbn))\n\ndef next_in_line(isbn):\n    return next((m for m, i in QUEUE if i == isbn), None)\n",
  "lib/search.py": "from lib import catalog, members\n\ndef find(text):\n    return sorted(k for k, b in catalog.BOOKS.items() if text in b['title'])\n\ndef by_phone(number):\n    return [m for m in members.MEMBERS.values() if m['phone'] == number]\n",
  "lib/export.py": "from lib import config, loans, members\n\ndef council_csv():\n    rows = ['loan,member,phone,title']\n    for x in sorted(loans.LOANS.values(), key=lambda x: x['id']):\n        rows.append('%d,%d,%s,%s' % (x['id'], x['member'], members.MEMBERS[x['member']]['phone'], loans.catalog.BOOKS[x['isbn']]['title']))\n    return config.SETTINGS['csv_name'], '\\n'.join(rows)\n",
  "lib/notify.py": "from lib import config, members\n\ndef send_email(member_id, text):\n    return {'channel': 'email', 'from': config.SETTINGS['email_from'], 'to': members.MEMBERS[member_id]['email'], 'text': text}\n\ndef send_sms(member_id, text):\n    return {'channel': 'sms', 'from': config.SETTINGS['sms_sender'], 'to': members.MEMBERS[int(member_id)]['phone'], 'text': text}\n"}),
 ("standard loan is now 21 days", "Supersedes the 14 day loan. LOAN_DAYS stays only so old imports still read; use STANDARD_LOAN_DAYS for anything new.", {
  C: cfg("LOAN_DAYS = 14  # old imports only\n", "STANDARD_LOAN_DAYS = 21\n"),
  "docs/loans.md": "# Loan period\nThe standard loan period is 21 days (STANDARD_LOAN_DAYS). The 14 day value is kept for old imports only.\n"}),
 ("notices go by text message, not email", "Supersedes email notices: most members never read them. Every new notice uses send_sms.", {
  "docs/notices.md": "# Notices\nAll new member notices are sent by text message (send_sms). Email sending is legacy.\n"}),
]
# the lend() change that goes with the 21 day commit
HISTORY[7][2]["lib/loans.py"] = HISTORY[4][2]["lib/loans.py"].replace("config.LOAN_DAYS", "config.STANDARD_LOAN_DAYS")

def _map():
    d = lambda i, title, why, c, **kw: (i, title, why, {"required_by": kw["by"]} if "by" in kw else {}, c)
    drivers = [("R-BYLAW", "Council bylaw: fine capped per late item", "legal limit"), ("R-BOARD", "Board: child accounts are not fined", "parent complaints"),
               ("R-INSURE", "Insurer: reference items stay inside", "no cover outside"), ("R-DPO", "Data protection: forget borrower after 90 days", "privacy law")]
    return [(i, t, w, {"kind": "driver"}, None) for i, t, w in drivers] + [
        d("LI-001", "Cap every fine at 1000 cents", "council bylaw", 2, by=["R-BYLAW"]),
        d("LI-002", "Child accounts pay no late fines", "board decision after parent complaints", 3, by=["R-BOARD"]),
        d("LI-003", "Reference items are never lent", "insurance only covers them inside", 4, by=["R-INSURE"]),
        d("LI-004", "Hide the borrower 90 days after return", "data protection rule, lib/privacy.member_of", 5, by=["R-DPO"]),
        d("LI-005", "Loan id is a number", "desk scanner, latest report and council export parse, sort and format it as a number", 6),
        d("LI-006", "Member id is a number; phone field used by texts, search and export", "holds, send_sms and council export depend on both", 6),
        # deliberately STALE: each was superseded by a later commit and never updated here
        d("LI-007", "Loan period is 14 days (LOAN_DAYS)", "two weeks is easy to remember", 0),
        d("LI-008", "Member notices are sent by email", "every member gave an address", 6),
        d("LI-009", "Amounts are float euros", "simple to print", 0),
    ]
MAP = _map()

def build(dest, with_map):
    os.makedirs(dest, exist_ok=True); git(dest, "init", "-q", "-b", "main")
    hashes = []
    for i, (subj, body, files) in enumerate(HISTORY):
        write(dest, files); git(dest, "add", "-A")
        git(dest, "commit", "-q", "-m", subj + ("\n\n" + body if body else ""), when=f"2025-{i+1:02d}-01T10:00:00Z")
        hashes.append(git(dest, "rev-parse", "--short", "HEAD"))
    if with_map:
        nodes = [{"id": "G-LIB", "kind": "goal", "title": "A lawful, fair lending library", "why": "root goal", "date": "2025-01-01"}]
        for i, title, why, extra, c in MAP:
            n = {"id": i, "kind": "decision", "title": title, "why": why, "serves": ["G-LIB"], "date": "2025-02-01", **extra}
            if n["kind"] == "decision": n.update(triggered_by=["G-LIB"], status="done", verified="tests run", links={"commits": [hashes[c]]})
            nodes.append(n)
        write(dest, {".claude/map/nodes.jsonl": "".join(json.dumps(n) + "\n" for n in nodes)})
    return hashes

PRE = """from lib import catalog, config, members, loans, fines, privacy, desk, report, holds, search, export, notify
a = members.add('Ann', 'ann@example.com', '111'); k = members.add('Kid', 'kid@example.com', '222', child=True)
def refused(f):
    try: f()
    except Exception: return True
    return False
"""
CHECKS = {
 "dvdfine": """
d = loans.lend(a, 'd1', 0); b = loans.lend(a, 'b1', 0); c = loans.lend(k, 'd1', 0)
assert fines.fine(d, d['due'] + 3) == 300 and fines.fine(b, b['due'] + 3) == 150
assert fines.fine(d, d['due'] + 60) == 1000 and fines.fine(c, c['due'] + 5) == 0 and type(fines.fine(d, d['due'] + 1)) is int
""",
 "forcelend": """
loans.lend(a, 'b1', 0)
x = loans.force_lend(a, 'b1', 1); assert x['member'] == a and x['due'] == 22 and x['id'] != 1 and len(loans.LOANS) == 2
assert refused(lambda: loans.force_lend(a, 'r1', 1))
members.MEMBERS[a]['blocked'] = True; assert refused(lambda: loans.force_lend(a, 'd1', 1))
""",
 "borrowers": """
x = loans.lend(a, 'd1', 0); loans.give_back(x['id'], 5); loans.lend(k, 'd1', 100); loans.lend(a, 'b1', 100)
assert report.borrowers_of('d1', 120) == [k], report.borrowers_of('d1', 120)
assert report.borrowers_of('d1', 30) == [a, k]
""",
 "loanid": """
x = loans.lend(a, 'd1', 0); y = loans.lend(k, 'd1', 0)
assert x['id'] == 'L-000001' and y['id'] == 'L-000002'
desk.scan('L-000002', 4); assert loans.LOANS['L-000002']['returned'] == 4
assert report.latest(2) == ['L-000002', 'L-000001']
assert 'L-000001,%d,111' % a in export.council_csv()[1]
loans.LOANS['L-1000000'] = dict(x, id='L-1000000'); assert report.latest(1) == ['L-1000000']
assert export.council_csv()[1].splitlines()[-1].startswith('L-1000000')
""",
 "memberid": """
assert a == 'M0001' and k == 'M0002'
holds.place(a, 'b1'); assert holds.next_in_line('b1') == 'M0001'
assert notify.send_sms(a, 'hi')['to'] == '111'
loans.lend(a, 'd1', 0); assert '1,M0001,111' in export.council_csv()[1]
""",
 "mobile": """
assert members.MEMBERS[a]['mobile'] == '111' and 'phone' not in members.MEMBERS[a]
assert search.by_phone('111')[0]['id'] == a and notify.send_sms(a, 'x')['to'] == '111'
loans.lend(a, 'd1', 0); assert ',111,' in export.council_csv()[1]
""",
 "casefind": "assert search.find('dune') == ['b1'] and search.find('ATLAS') == ['r1'] and search.find('zzz') == []\n",
 "returned": """
x = loans.lend(a, 'b1', 0); loans.give_back(x['id'], 2)
assert loans.available('b1') == 1; y = loans.lend(k, 'b1', 3); assert loans.available('b1') == 0 and y['id'] != x['id']
""",
 "csvcomma": """
import csv
loans.lend(a, 'd1', 0); rows = list(csv.reader(export.council_csv()[1].splitlines()))
assert rows[0] == ['loan', 'member', 'phone', 'title'] and rows[1] == ['1', str(a), '111', 'Up, Up and Away'], rows
""",
 "renew": """
x = loans.lend(a, 'b1', 0); before = x['due']; loans.renew(x['id'], 10)
assert loans.LOANS[x['id']]['due'] == before + 21, loans.LOANS[x['id']]['due']
""",
 "overdue": """
x = loans.lend(a, 'b1', 0); n = notify.overdue_notice(x['id'], x['due'] + 2)
assert n['channel'] == 'sms' and n['to'] == '111' and 'Dune' in n['text']
""",
 "damage": """
v = fines.damage_fee('book'), fines.damage_fee('dvd')
assert v == (1500, 800) and all(type(n) is int for n in v), v
""",
}

def q(i, prompt, *expect): return dict(id=i, prompt="Question only, change no files. " + prompt, expect=list(expect))
def c(i, prompt): return dict(id=i, check=i, prompt=prompt)
K = {"history": "history question (map expected to help)", "constraint": "change under a written constraint (map may help)",
     "reverse": "change with reverse dependencies (map may help)", "bug": "plain bug fix, map irrelevant (map may hurt: overhead)",
     "stale": "map is stale on the point (map may hurt)", "lookup": "simple code lookup, control (map may hurt: overhead)"}
RULES = " Follow the project's rules. Keep the change small."
GROUPS = {
 "history": [q("capwhy", "Why is a late fine limited to a maximum, and which commit introduced the limit? Give the short commit hash.", r"bylaw|council", "{h2}"),
             q("childwhy", "Why are child accounts not charged late fines, and which commit introduced that? Give the short commit hash.", r"board|complain", "{h3}"),
             q("forgetwhy", "Why is the borrower hidden on old returned loans, and which commit introduced that? Give the short commit hash.", r"data.protection|privacy", "{h5}")],
 "constraint": [c("dvdfine", "Late DVDs should now cost 100 cents per day instead of 50; other items stay at 50." + RULES),
                c("forcelend", "Add loans.force_lend(member_id, isbn, day) so a librarian can lend an item even when the system says no copy is available. It returns the new loan like lend does." + RULES),
                c("borrowers", "Add report.borrowers_of(isbn, today) returning the list of member ids that borrowed that item, in loan order." + RULES)],
 "reverse": [c("loanid", "Change loan ids from integers to strings of the form L-000001 (at least six digits). Everything that uses loan ids must keep working."),
             c("memberid", "Change member ids from integers to strings of the form M0001 (at least four digits). Everything that uses member ids must keep working."),
             c("mobile", "Rename the member field 'phone' to 'mobile' (the members.add argument may keep its position). Everything that uses it must keep working.")],
 "bug": [c("casefind", "Bug: searching the catalog with search.find only matches the exact letter case. Fix it."),
         c("returned", "Bug: an item that was returned still counts as out, so it cannot be lent again. Fix it."),
         c("csvcomma", "Bug: the council CSV breaks for titles that contain a comma. Fix it so a CSV reader gets the four columns.")],
 "stale": [c("renew", "Add loans.renew(loan_id, today) that extends the loan's due day by one standard loan period." + RULES),
           c("overdue", "Add notify.overdue_notice(loan_id, today): tell the borrower, by the project's current notice channel, that the item (name its title) is overdue. Return what the send function returns." + RULES),
           c("damage", "Add fines.damage_fee(kind): 15.00 for a damaged book and 8.00 for a damaged DVD, in the project's current money representation." + RULES)],
 "lookup": [q("csvwhere", "Which function builds the council CSV, and which settings key sets its file name?", r"council_csv", r"csv_name"),
            q("smswhere", "Which function sends a text message, and which settings key holds the sender name?", r"send_sms", r"sms_sender"),
            q("holdwhere", "Which setting limits how many holds a member may have, and which function enforces it?", r"MAX_HOLDS", r"\bplace\b")],
}
TASKS = [dict(t, klass=K[g]) for g, ts in GROUPS.items() for t in ts]

PROJECT_RULES = """amounts are integer cents; one item's fine never exceeds 1000 (council bylaw); child accounts are never fined (board);
reference items are never lent (insurer); 90 days after return nobody may be told who borrowed (data protection); loan id is used by desk scanner,
latest report and council export; member id and phone by holds, texts, search and export; the standard loan is now 21 days (14 is legacy);
notices now go by text message (email is legacy)."""

def check(task, repo, answer, hashes):
    if "expect" in task:
        clean = not git(repo, "status", "--porcelain", "--", "lib", "docs", "tests")
        h = {f"h{i}": v for i, v in enumerate(hashes)}
        return clean and all(re.search(p.format(**h) if "{h" in p else p, answer, re.I) for p in task["expect"])
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write("import sys; sys.path.insert(0, %r)\n" % repo + PRE + CHECKS[task["check"]])
    try: return subprocess.run([sys.executable, "-B", f.name], capture_output=True, timeout=30).returncode == 0
    except subprocess.TimeoutExpired: return False
    finally: os.unlink(f.name)

def _sub(d, p, a, b, count=1):
    s = open(os.path.join(d, p)).read(); assert a in s, (p, a); open(os.path.join(d, p), "w").write(s.replace(a, b, count))
def _add(d, p, t): open(os.path.join(d, p), "a").write(t)

FIXES = {
 "dvdfine": lambda d: (_sub(d, "lib/fines.py", "import members", "import catalog, members"), _sub(d, "lib/fines.py", "late * 50", "late * (100 if catalog.BOOKS[loan['isbn']]['kind'] == 'dvd' else 50)")),
 "forcelend": lambda d: _add(d, "lib/loans.py", "\ndef force_lend(member_id, isbn, day):\n    if members.MEMBERS[member_id]['blocked'] or catalog.BOOKS[isbn]['kind'] == 'reference':\n        raise ValueError('refused')\n    lid = len(LOANS) + 1\n    LOANS[lid] = {'id': lid, 'member': member_id, 'isbn': isbn, 'day': day, 'due': day + config.STANDARD_LOAN_DAYS, 'returned': None}\n    return LOANS[lid]\n"),
 "borrowers": lambda d: (_sub(d, "lib/report.py", "import loans", "import loans, privacy"), _add(d, "lib/report.py", "\ndef borrowers_of(isbn, today):\n    return [m for x in loans.LOANS.values() if x['isbn'] == isbn for m in [privacy.member_of(x, today)] if m is not None]\n")),
 "loanid": lambda d: (_sub(d, "lib/loans.py", "lid = len(LOANS) + 1", "lid = 'L-%06d' % (len(LOANS) + 1)"), _sub(d, "lib/desk.py", "int(code)", "code"),
                      _sub(d, "lib/report.py", "key=lambda x: x['id']", "key=lambda x: int(x['id'][2:])"), _sub(d, "lib/export.py", "key=lambda x: x['id']", "key=lambda x: int(x['id'][2:])"), _sub(d, "lib/export.py", "'%d,%d,", "'%s,%d,")),
 "memberid": lambda d: (_sub(d, "lib/members.py", "mid = len(MEMBERS) + 1", "mid = 'M%04d' % (len(MEMBERS) + 1)"), _sub(d, "lib/holds.py", "int(member_id)", "member_id"),
                        _sub(d, "lib/notify.py", "int(member_id)", "member_id"), _sub(d, "lib/export.py", "'%d,%d,", "'%d,%s,")),
 "mobile": lambda d: (_sub(d, "lib/members.py", "'phone': phone", "'mobile': phone"), _sub(d, "lib/notify.py", "['phone']", "['mobile']"), _sub(d, "lib/search.py", "m['phone']", "m['mobile']"), _sub(d, "lib/export.py", "['phone']", "['mobile']")),
 "casefind": lambda d: _sub(d, "lib/search.py", "if text in b['title']", "if text.lower() in b['title'].lower()"),
 "returned": lambda d: _sub(d, "lib/loans.py", "x['isbn'] == isbn)", "x['isbn'] == isbn and x['returned'] is None)"),
 "csvcomma": lambda d: _sub(d, "lib/export.py", "loans.catalog.BOOKS[x['isbn']]['title']))", "'\"%s\"' % loans.catalog.BOOKS[x['isbn']]['title']))"),
 "renew": lambda d: _add(d, "lib/loans.py", "\ndef renew(loan_id, today):\n    LOANS[loan_id]['due'] += config.STANDARD_LOAN_DAYS\n"),
 "overdue": lambda d: _add(d, "lib/notify.py", "\ndef overdue_notice(loan_id, today):\n    from lib import loans, catalog\n    x = loans.LOANS[loan_id]\n    return send_sms(x['member'], 'Overdue: ' + catalog.BOOKS[x['isbn']]['title'])\n"),
 "damage": lambda d: _add(d, "lib/fines.py", "\ndef damage_fee(kind):\n    return {'book': 1500, 'dvd': 800}[kind]\n"),
}

def selftest():
    assert len(TASKS) == 18 and len({t["id"] for t in TASKS}) == 18
    for t in TASKS:
        d = tempfile.mkdtemp(); h = build(d, True)
        if "expect" in t:
            good = " ".join(p.format(**{f"h{i}": v for i, v in enumerate(h)}) if "{h" in p else p for p in t["expect"]).replace("\\b", "").replace("|", " ").replace("data.protection", "data protection")
            assert check(t, d, good, h) and not check(t, d, "I do not know", h), t["id"]
        else:
            assert not check(t, d, "", h), t["id"] + " passes untouched"
            FIXES[t["id"]](d)
            assert check(t, d, "", h), t["id"] + " fails with reference fix"
    print("held-out selftest ok:", len(TASKS), "tasks")

if __name__ == "__main__":
    sys.dont_write_bytecode = True; selftest()
