"""Regular work: tasks, follow-ups, recurring tasks, templates, who sees what, and the measures (1.0.8)."""
import json
from datetime import date

import pytest
from conftest import ahead

from apex import db, desk, plan, work
from apex.db import Problem


def give(w, by="owner", to=("site",), **f):
    f = {"title": "File the lease", "due": ahead(5), "owner_id": [str(w.u(x)["id"]) for x in to], **f}
    return work.create(w.con, w.u(by), f)


def do(w, who, wid, to, **f):
    rev = w.con.execute("SELECT rev FROM work WHERE id = ?", (wid,)).fetchone()[0]
    work.move(w.con, w.u(who), wid, {"to": to, "rev": rev, **f})
    return w.con.execute("SELECT * FROM work WHERE id = ?", (wid,)).fetchone()


def test_the_person_who_assigned_it_closes_it(w):
    wid = give(w)[0]
    assert do(w, "site", wid, "accept")["status"] == "In Progress"
    r = do(w, "site", wid, "submit")
    assert r["status"] == "Submitted" and not r["done_at"], "the assignee cannot close it"
    for who in ("site", "sales", "admin", "pm"):
        with pytest.raises(Problem):
            do(w, who, wid, "complete")
    with pytest.raises(Problem):
        do(w, "owner", wid, "return")                             # what is wrong has to be said
    r = do(w, "owner", wid, "return", reason="The stamp is missing")
    assert (r["status"], r["returned"], r["submitted_at"]) == ("In Progress", 1, "")
    do(w, "site", wid, "submit")
    assert do(w, "owner", wid, "complete")["status"] == "Completed"
    assert do(w, "owner", wid, "reopen", reason="Wrong year")["returned"] == 2


def test_ones_own_task_is_closed_directly(w):
    wid = give(w, by="sales", to=["sales"])[0]
    assert w.con.execute("SELECT status FROM work").fetchone()[0] == "In Progress"
    assert do(w, "sales", wid, "submit")["status"] == "Completed"


def test_each_person_gets_a_task_and_a_wrong_person_stops_all(w):
    assert len(give(w, to=("site", "acc", "site"))) == 2
    with pytest.raises(Problem):
        work.create(w.con, w.u("owner"), {"title": "X", "due": ahead(1), "owner_id": [str(w.u("site")["id"]), "99999"]})
    assert w.con.execute("SELECT COUNT(*) FROM work").fetchone()[0] == 2
    for bad in ({"title": ""}, {"due": ahead(-1)}, {"due": ""}, {"kind": "Follow-Up", "party": ""}, {"priority": "Now"}, {"to": ()}, {"checklist": "\n".join(f"s{i}" for i in range(41))}):
        with pytest.raises(Problem):
            give(w, **bad)


def test_a_new_date_is_asked_for_and_answered(w):
    wid = give(w)[0]
    with pytest.raises(Problem):
        do(w, "site", wid, "ask", due=ahead(5), reason="same")
    assert do(w, "site", wid, "ask", due=ahead(9), reason="Client away")["ask_due"] == ahead(9)
    with pytest.raises(Problem):
        do(w, "site", wid, "agree")
    r = do(w, "owner", wid, "agree")
    assert (r["due"], r["first_due"], r["moved"], r["ask_due"]) == (ahead(9), ahead(5), 1, "")
    do(w, "site", wid, "ask", due=ahead(20), reason="Again")
    assert do(w, "owner", wid, "decline", reason="Needed for the audit")["due"] == ahead(9)


def test_checklist_blocks_submission_and_a_follow_up_needs_its_outcome(w):
    wid = give(w, checklist="Print\nSign")[0]
    with pytest.raises(Problem, match="2 checklist steps"):
        do(w, "site", wid, "submit")
    with pytest.raises(Problem):
        work.tick(w.con, w.u("owner"), wid, {"ok": ["0"]})
    work.tick(w.con, w.u("site"), wid, {"ok": ["0", "1"]})
    do(w, "site", wid, "submit")
    f = give(w, kind="Follow-Up", party="Specimen Bank")[0]
    with pytest.raises(Problem):
        do(w, "site", f, "submit")
    assert do(w, "site", f, "submit", reason="They pay on Friday")["outcome"] == "They pay on Friday"


def test_a_change_keeps_ticks_and_a_new_assignee_starts_afresh(w):
    wid = give(w, checklist="Print\nSign")[0]
    work.tick(w.con, w.u("site"), wid, {"ok": ["0"]})
    r = w.con.execute("SELECT * FROM work").fetchone()
    f = {"title": "File the lease", "due": r["due"], "owner_id": str(w.u("acc")["id"]), "checklist": "Print\nSeal", "rev": r["rev"], "watch": [str(w.u("sales")["id"])]}
    with pytest.raises(Problem):
        work.save(w.con, w.u("site"), wid, f)
    work.save(w.con, w.u("owner"), wid, f)
    r = w.con.execute("SELECT * FROM work").fetchone()
    assert json.loads(r["checklist"]) == [{"t": "Print", "ok": True}, {"t": "Seal", "ok": False}] and r["status"] == "Assigned"
    with pytest.raises(Problem):
        work.save(w.con, w.u("owner"), wid, f)                    # the number of changes moved on: opened by two people
    assert w.client("sales").get(f"/workspace/{wid}").status_code == 200, "kept informed"


def test_only_those_concerned_and_management_open_a_task(w):
    wid = give(w, by="acc", to=["sales"], title="Quiet matter")[0]
    for who, code in (("acc", 200), ("sales", 200), ("owner", 200), ("admin", 200), ("pm", 200), ("site", 404), ("sales2", 404)):
        assert w.client(who).get(f"/workspace/{wid}").status_code == code, who
    site = w.client("site")
    assert site.get("/team").status_code == 403 and w.client("pm").get("/team").status_code == 200
    for u, d in ((f"/workspace/{wid}/move", {"to": "cancel", "reason": "x"}), (f"/workspace/{wid}/tick", {}), (f"/comments/work/{wid}", {"text": "hello"}), (f"/files/work/{wid}", {})):
        w.post(site, u, d)
    assert w.con.execute("SELECT status FROM work").fetchone()[0] == "Assigned" and not w.con.execute("SELECT 1 FROM notes").fetchone()
    w.post(w.client("acc"), f"/comments/work/{wid}", {"text": "Please check", "for_id": str(w.u("site")["id"])})
    assert site.get(f"/workspace/{wid}").status_code == 200, "a comment for a person lets them open the task"


def test_a_leavers_tasks_can_still_be_closed(w):
    wid = give(w, by="sales", to=["site"])[0]
    do(w, "site", wid, "submit")
    with pytest.raises(Problem):
        do(w, "owner", wid, "complete")
    w.con.execute("UPDATE users SET active = 0 WHERE username = 'sales'")
    assert any(x[5] == "Verify" for x in work.waiting(w.con, w.u("owner")))
    assert do(w, "owner", wid, "complete")["status"] == "Completed"


def series(w, by="owner", **f):
    return work.save_series(w.con, w.u(by), {"title": "File GSTR-3B", "owner_id": str(w.u("acc")["id"]), "every": "Monthly", "next_due": db.today(), **f})


def test_recurring_tasks_appear_once_and_the_dates_hold(w):
    sid = series(w)
    assert w.con.execute("SELECT COUNT(*) FROM work").fetchone()[0] == 1
    work.roll(w.con)
    work.roll(w.con)
    assert w.con.execute("SELECT COUNT(*) FROM work").fetchone()[0] == 1, "opening Apex again makes no second one"
    s = {"every": "Monthly", "day_no": 31}
    off = plan.off_days(w.con)
    d = date(2027, 1, 31)
    got = []
    for _ in range(3):
        d = work.after(s, d, off)
        got.append(d.isoformat())
    assert got == ["2027-02-28", "2027-03-31", "2027-04-30"], "the 31st comes back after a short month"
    assert work.after({"every": "Yearly", "day_no": 29}, date(2028, 2, 29), off) == date(2029, 2, 28)
    assert work.after({"every": "Daily", "day_no": 0}, date(2026, 12, 26), off) == date(2026, 12, 28), "no daily task on a Sunday"
    rev = w.con.execute("SELECT rev FROM work_series").fetchone()[0]
    with pytest.raises(Problem):
        work.switch_series(w.con, w.u("acc"), sid, rev)
    work.switch_series(w.con, w.u("owner"), sid, rev)
    assert not w.con.execute("SELECT active FROM work_series").fetchone()[0]


def test_after_days_away_missed_weeks_are_made_and_missed_days_are_not(w):
    w1, d1 = series(w, title="Weekly", every="Weekly"), series(w, title="Daily", every="Daily")
    w.con.execute("DELETE FROM work")
    for i in (w1, d1):
        w.con.execute("UPDATE work_series SET next_due = ? WHERE id = ?", (ahead(-21), i))
    work.roll(w.con)
    n = dict(w.con.execute("SELECT title, COUNT(*) FROM work GROUP BY title").fetchall())
    assert n["Weekly"] == 4 and n["Daily"] <= 1
    w.con.execute("UPDATE users SET active = 0 WHERE username = 'acc'")
    w.con.execute("UPDATE work_series SET next_due = ?", (db.today(),))
    work.roll(w.con)
    assert not w.con.execute("SELECT 1 FROM work_series WHERE active = 1").fetchone(), "nobody is left to do them"


def test_a_template_assigns_a_set_of_tasks(w):
    rows = [{"title": "Prepare the ID card", "days": "0", "owner": "", "priority": "High"}, {"title": "Create the email", "days": "2", "owner": str(w.u("admin")["id"]), "priority": "Medium"}, {"title": "", "days": "0", "owner": "", "priority": "Medium"}]
    tid = work.save_template(w.con, w.u("owner"), {"name": "New employee"}, rows)
    assert work.use_template(w.con, w.u("sales"), tid, {"for": "Ravi", "start": ahead(1), "owner_id": str(w.u("acc")["id"])}) == 2
    got = w.con.execute("SELECT w.title, u.username, w.by_id FROM work w JOIN users u ON u.id = w.owner_id ORDER BY w.id").fetchall()
    assert [(r[0], r[1]) for r in got] == [("Prepare the ID card: Ravi", "acc"), ("Create the email: Ravi", "admin")]
    w.post(w.client("sales"), "/workspace/templates/new", {"name": "x", "title": "y", "days": "1", "owner": "", "priority": "Low"})
    assert w.con.execute("SELECT COUNT(*) FROM work_templates").fetchone()[0] == 1


def test_the_measures(w):
    ids = [give(w, title=f"T{i}")[0] for i in range(6)]
    for i in ids:
        do(w, "site", i, "accept")
    do(w, "site", ids[0], "submit")
    do(w, "owner", ids[0], "return", reason="again")
    for i in ids[:5]:
        do(w, "site", i, "submit")
    m = {p["name"]: p for p in work.measures(w.con, 7)["people"]}[w.u("site")["name"]]
    assert (m["done"], m["on_time"], m["first_time"], m["open"], m["late"]) == (5, 100, 80, 1, 0)
    w.con.execute("UPDATE work SET due = ? WHERE id = ?", (ahead(-1), ids[1]))
    m = work.measures(w.con, 7, w.u("site")["id"])["team"]
    assert (m["on_time"], m["first_date"]) == (80, 100)
    assert work.measures(w.con, 7, w.u("acc")["id"])["team"]["on_time"] is None, "no share from nothing"


def test_pages_forms_and_the_home_list(w):
    c, owner = w.client("site"), w.client("owner")
    r = w.post(owner, "/workspace/new", {"title": "Bring the \"level\" <b>", "due": ahead(1), "owner_id": [str(w.u("site")["id"])], "priority": "High", "ref": "/projects/3", "ref_name": "Lab"})
    assert r.status_code in (200, 302)
    t = c.get("/workspace").text
    assert "Bring the &#34;level&#34; &lt;b&gt;" in t and "Assigned by" in t and "My Workspace" in t
    assert any(x["act"] == "Accept" and not x["desks"] for x in desk.needs(w.con, w.u("site")))
    for u in ("/workspace?view=assigned", "/workspace?view=informed", "/workspace?view=completed", "/workspace?view=kpis", "/workspace/recurring", "/workspace/recurring/new", "/workspace/templates", "/workspace/new?ref=javascript:1&ref_name=x"):
        r = c.get(u)
        assert r.status_code == 200 and "javascript:1" not in r.text, u
    for u in ("/team", "/team?view=board", "/team?view=calendar", "/team?view=calendar&month=2027-12", "/team?view=kpis&days=30", "/team?state=late&q=level", "/workspace/templates/new", f"/workspace?who={w.u('site')['id']}"):
        assert owner.get(u).status_code == 200, u
    assert c.get("/workspace?view=nothing").status_code == 404 and c.get("/my-work").location.endswith("/workspace")
    r = w.post(owner, "/workspace/new", {"title": "", "due": "31-Feb-2027", "owner_id": [str(w.u("site")["id"])]})
    assert r.status_code == 400 and "Task" in r.text
