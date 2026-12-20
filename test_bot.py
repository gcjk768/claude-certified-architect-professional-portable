"""Smallest check that fails if the quiz logic breaks: python test_bot.py"""
import os, tempfile
os.environ["DATA_DIR"] = os.environ.get("DATA_DIR", "data")
import bot
_pool = dict(bot.REAL); bot.REAL.clear()   # the bank tests below run without the real-format pool; it is tested at the end

assert len(bot.QUESTIONS) >= 611 and all(r["source"] for r in bot.QUESTIONS.values())
q = bot.QUESTIONS["CCAR-P-0001"]
assert q["answer"] == {"D", "E"} and q["letters"] == ["A", "B", "C", "D", "E"]
assert all(q["answer"] <= set(q["letters"]) for q in bot.QUESTIONS.values())
assert all(len(bot.question_text(q)) < 4096 for q in bot.QUESTIONS.values())
kb = bot.keyboard(q, {"D"})
assert kb.inline_keyboard[3][0].text.startswith("☑ D · ") and kb.inline_keyboard[5][0].text == "✅ Submit"
assert len(bot.keyboard(bot.QUESTIONS["CCAR-P-0006"]).inline_keyboard) == 4  # single answer: no Submit row
for q in bot.QUESTIONS.values():   # every option button reads differently (long shared starts are dropped)
    labels = [r[0].text for r in bot.keyboard(q).inline_keyboard if r[0].text != "✅ Submit"]
    assert len(set(labels)) == len(labels), (q["id"], labels)

state = {"ok": {}, "bad": {}}
seen = {bot.pick_question(state)["id"] for _ in range(50)}
assert len(seen) > 10
state["ok"] = {i: 1 for i in bot.QUESTIONS}
state["bad"] = {"CCAR-P-0012": 2}
assert bot.pick_question(state)["id"] == "CCAR-P-0012"          # wrong ones come back first
# spaced repetition shared with the portal: due reviews first, a right answer pushes the review out
from datetime import datetime as _dt
now = _dt(2026, 11, 10, 12, 0, tzinfo=bot.SGT)
s = {"ok": {}, "bad": {}, "last": {"id": "MP2-1.1"}, "srs": {"MP2-1.1": ["2026-11-01T09:00+08:00", 2], "MP2-1.2": ["2026-11-09T09:00+08:00", 1],
                                                            "MP2-1.3": ["2026-12-01T09:00+08:00", 3], "c:abcd1234": ["2026-11-01T09:00+08:00", 0]}}
assert bot.due_ids(s, now.isoformat(timespec="minutes")) == ["MP2-1.1", "MP2-1.2"]   # most overdue first; not-yet-due and flashcards left out
assert bot.pick_question(s, now)["id"] == "MP2-1.2"                                    # the one just answered is not repeated straight away
s["pending"] = "MP2-1.2"; assert bot.pick_question(s, now)["id"] == "MP2-1.1"; s["pending"] = None   # nor the one on screen
bot.schedule(s, "MP2-1.2", True, now); assert s["srs"]["MP2-1.2"] == ["2026-11-13T12:00+08:00", 2]    # rung 1 -> 2 = 3 days
bot.schedule(s, "MP2-1.2", False, now); assert s["srs"]["MP2-1.2"] == ["2026-11-10T12:10+08:00", 0]   # wrong: back in 10 min
bot.schedule(s, "MP2-9.9", True, now); assert s["srs"]["MP2-9.9"][1] == bot.FIRST_SURE                # right at first sight: 21 days
assert "PROGRESS" in bot.stats_text(state)
bot.STATE_PATH = bot.Path(tempfile.mkdtemp()) / "state.json"
bot.save_state(state); assert bot.load_state() == state

# diagrams renderer: official icons + Claude logo, and the import guard
src = '''from diagrams import Diagram, Edge
from diagrams.aws.compute import Lambda
from diagrams.aws.ml import Bedrock
from diagrams.custom import Custom
with Diagram("t", filename="out", show=False, direction="LR"):
    Lambda("fn") >> Edge(label="x") >> Bedrock("Bedrock") >> Custom("Claude", "claude.png")
'''
assert bot.diagrams_png(src).startswith(b"\x89PNG")
try:
    bot.diagrams_png("import os\n" + src)
    raise AssertionError("os import must be refused")
except ValueError:
    pass
print("ok")

# auto-quiz window
from datetime import datetime
assert bot.quiz_due(datetime(2026, 1, 1, 9, 0), {}) and bot.quiz_due(datetime(2026, 1, 1, 22, 59), {})
assert not bot.quiz_due(datetime(2026, 1, 1, 8, 59), {}) and not bot.quiz_due(datetime(2026, 1, 1, 23, 0), {})
assert not bot.quiz_due(datetime(2026, 1, 1, 12, 0), {"pending": "CCAR-P-0001"})
print("ok schedule")

# weekly report metrics: 3 first-try answers this week, 2 right; score weighted by domain
from datetime import datetime as _dt
now = _dt(2026, 10, 18, 22, 0)
ids = ["CCAR-P-0001", "CCAR-P-0006", "CCAR-P-0012"]
st = {"ok": {}, "bad": {}, "log": [{"t": "2026-10-17T10:00", "id": ids[0], "ok": True, "first": True},
                                   {"t": "2026-10-17T11:00", "id": ids[1], "ok": True, "first": True},
                                   {"t": "2026-10-18T09:00", "id": ids[2], "ok": False, "first": True},
                                   {"t": "2026-09-01T09:00", "id": ids[2], "ok": True, "first": False}]}
m = bot.metrics(st, now)
assert m["week_n"] == 3 and m["week_ok"] == 2 and m["first_n"] == 3 and m["first_ok"] == 2
assert 0 <= m["score"] <= 1000 and bot.verdict(m).startswith("⚪")
txt = bot.report_text(m, now)
assert "WEEKLY REPORT" in txt and "Predicted score" in txt and "READINESS" in txt
big = {**st, "log": [{"t": "2026-10-18T09:00", "id": i, "ok": True, "first": True} for i in list(bot.QUESTIONS)[::2]]}   # every other id: > 40% of the bank, all domains
big["ok"] = {i: 1 for i in list(bot.QUESTIONS)[::2]}
assert bot.verdict(bot.metrics(big, now)).startswith("🟢")
print("ok report")

# invented icon classes are swapped for the closest real one under the same name (no ImportError at render time)
fixed = bot.fix_icon_imports("from diagrams.aws.network import VPC, VPNGateway as GW, GwlbEndpoint\nfrom diagrams import Diagram")
assert fixed.startswith("from diagrams.aws.network import VPC, ") and " as GW" in fixed and " as GwlbEndpoint" in fixed, fixed
exec(fixed)
print("ok icon imports")


# Telegram Mermaid gets the portal's colours; the portal switches the tutor to Mermaid; the report names what to study next
t = bot.themed("flowchart LR\n  A([Start]) --> B{Ok?}\n  B --> C[(Store)]")
assert t.startswith("%%{init") and "class A term" in t and "class B dec" in t and "class C db" in t, t
assert bot.themed("sequenceDiagram\n  A->>B: hi") == "sequenceDiagram\n  A->>B: hi"
bot.PREFER_MERMAID = True
r = bot.diagram_rule('DIAGRAM: kind must be "diagrams" (x, y). Quote it.\n')
assert r.startswith('DIAGRAM: kind must be "mermaid"') and "Quote it." in r, r
assert bot.diagram_rule("").startswith('DIAGRAM: kind must be "mermaid"')
bot.PREFER_MERMAID = False
assert bot.diagram_rule("keep") == "keep"
nxt = bot.study_next({"by_dom": {"A": [1, 4], "B": [3, 3], "C": [0, 0]}})
assert "Study next" in nxt and "A · 25%" in nxt and "C · not started" in nxt and "B ·" not in nxt, nxt
print("ok diagrams + study next")

# previous question viewer: newest first, the pending question is not "previous"
st = {"ok": {}, "bad": {}, "pending": "CCAR-P-0006", "log": [{"id": "CCAR-P-0001", "ok": True}, {"id": "CCAR-P-0012", "ok": False}, {"id": "CCAR-P-0006", "ok": True}]}
assert [e["id"] for e in bot.answered(st)] == ["CCAR-P-0012", "CCAR-P-0001"]
text, kb = bot.previous_view(st, 1)
assert "CCAR-P-0012" in text and "MISSED" in text and "1 back" in text and len(text) <= 4000
assert [b.callback_data for b in kb.inline_keyboard[0]] == ["pv|2"] and bot.previous_view(st, 3) is None
print("ok previous")

# long explanations (the Udemy sets run past 4,000 chars) are cut at a break, so Telegram's 4096 limit holds
longest = max(bot.QUESTIONS.values(), key=lambda q: len(q["explanation"]))
assert len(bot.clip(longest["explanation"], 3700)) <= 3702 and bot.clip("short", 3700) == "short"
text, _ = bot.previous_view({"ok": {}, "bad": {longest["id"]: 1}, "log": [{"id": longest["id"], "ok": False}]}, 1)
assert len(text) <= 4000 and text.count("<code>") == text.count("</code>") and text.rstrip().endswith("…"), len(text)
print("ok long explanations")

import csv, scrape   # refresh skips reworded copies of original-author rows (Tutorials Dojo, Matthew Purcell v2)
orig = [scrape._words(r) for r in bot.QUESTIONS.values() if r["source"].startswith(scrape.ORIGINALS)]
gone = {r["id"]: r for r in csv.DictReader(open(scrape.OUT.with_name("removed_questions.csv"), encoding="utf-8"))}
assert all(scrape.near_td(gone[i], orig) for i in ("CM-0412", "TWD-3.10", "CODEH-5.5"))
assert not scrape.near_td(bot.QUESTIONS["CCAR-P-0001"], orig)
print("ok refresh skips copies of originals")

# error handler: a Telegram network blip is one WARNING line; any other error keeps its traceback
import asyncio, io, logging, types
from telegram.error import BadRequest, NetworkError, TimedOut
buf = io.StringIO(); bot.log.addHandler(logging.StreamHandler(buf))
def logged(err):
    buf.seek(0); buf.truncate()
    try:
        raise err
    except Exception as e:
        asyncio.run(bot.on_error(None, types.SimpleNamespace(error=e)))
    return buf.getvalue()
for e in (NetworkError("httpx.ReadError: "), TimedOut()):
    out = logged(e); assert out.count("\n") == 1 and "Traceback" not in out and "network error" in out, out
for e in (ValueError("boom"), BadRequest("can't parse entities")):
    out = logged(e); assert "Traceback" in out and str(e) in out, out
print("ok error handler")

# real-format pool (Telegram only): after due reviews, the next unseen item in scenario order; never part of QUESTIONS
_now = _dt(2026, 11, 10, 12, 0, tzinfo=bot.SGT)
_rf = {f"TG-T01-{n}": {"id": f"TG-T01-{n}", "domain": "Integration", "question": "Q?", "options": "A. one\nB. two\nC. three\nD. four",
                       "correct": "B", "explanation": "Option B.", "letters": list("ABCD"), "answer": {"B"}, "source": "Real-format pool",
                       "scenario": "A bank <runs> an agent. " * 40, "scenario_title": "Loan & review"} for n in (1, 2)}
bot.REAL.clear(); bot.REAL.update(_rf)
assert not set(bot.REAL) & set(bot.QUESTIONS)
assert bot.pick_question({"ok": {}, "bad": {}})["id"] == "TG-T01-1"
assert bot.pick_question({"ok": {}, "bad": {}, "pending": "TG-T01-1"})["id"] == "TG-T01-2"      # Next on an unanswered one: the following item
assert bot.pick_question({"ok": {"TG-T01-1": 1, "TG-T01-2": 1}, "bad": {}})["id"] in bot.QUESTIONS   # pool used up: back to the bank
assert bot.pick_question({"ok": {}, "bad": {}, "srs": {"MP2-1.2": ["2026-11-09T09:00+08:00", 1]}}, _now)["id"] == "TG-T01-1"   # unseen real-format items come before due reviews
assert bot.pick_question({"ok": {"TG-T01-1": 1, "TG-T01-2": 1}, "bad": {}, "srs": {"MP2-1.2": ["2026-11-09T09:00+08:00", 1]}}, _now)["id"] == "MP2-1.2"   # pool used up: due reviews
assert bot.pick_question({"ok": {"TG-T01-1": 1}, "bad": {"TG-T01-2": 1}, "srs": {"TG-T01-2": ["2026-11-01T09:00+08:00", 0]}}, _now)["id"] == "TG-T01-2"   # a missed real-format item comes back as a due review
_t = bot.question_text(_rf["TG-T01-1"])
assert "<blockquote expandable>A bank &lt;runs&gt;" in _t and "Loan &amp; review" in _t and "real format" in _t and len(_t) < 4096
assert "blockquote" not in bot.question_text(_rf["TG-T01-1"], False) and "blockquote" not in bot.question_text(q)
assert "blockquote" not in bot.question_text(dict(_rf["TG-T01-1"], scenario="x " * 2500))           # too long for one message: title only
_m = bot.metrics({"ok": {}, "bad": {}, "log": [{"id": "TG-T01-1", "ok": 1, "first": True, "t": _now.isoformat(timespec="minutes")}]}, _now)
assert _m["by_dom"]["Integration"] == [1, 1]                                                     # a real-format answer counts in the predicted score
assert bot.answered({"log": [{"id": "TG-T01-1", "ok": 1, "t": "x"}]}) and "Real format</b> · 1/2 seen" in bot.stats_text({"ok": {"TG-T01-1": 1}, "bad": {}})
bot.REAL.clear(); bot.REAL.update(_pool)
assert all('blockquote' in bot.question_text(q) and q['answer'] <= set(q['letters']) for q in bot.REAL.values())   # the shipped pool fits one message
print("ok real format")
