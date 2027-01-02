"""Apex API: Apex Desk (v5.0).
Part of class Api (main.py); moved from main.py in v5.2.2 without changes to behaviour."""
from api.base import (AP, D, Decimal, api_method, billing, calc, date, log_error, logistics, users, v43, v5)  # noqa: F401
from datetime import timedelta
from types import SimpleNamespace

from core.leads import CLOSED

NAME_OF = {"quote": "quotation", "order": "sales order", "vendor_po": "vendor PO", "vendor_quote": "RFQ award", "vendor_bill": "vendor bill", "vendor_payment": "payment", "invoice": "tax invoice", "ra_bill": "RA bill", "credit_note": "credit note", "letter": "letter"}


class DeskMixin:

    # ================================================================== v5.0 Apex Desk
    def _desk_list(self):
        r = self._roles()
        return v5.desks_for(lambda a, l="V": users.can(r, a, l), lambda f: users.has(r, f), r)

    @api_method
    def desk_home(self, desk=""):
        r = self._roles()
        allowed = self._desk_list()
        desk = desk if desk in allowed else v5.default_desk(r, allowed)
        self._store.notice_all()
        return self._gen_memo(("desk_home", self._uname(), tuple(r), desk, date.today().isoformat()), lambda: self._desk_build(desk, allowed))

    def _desk_build(self, desk, allowed):
        r = self._roles()
        can = lambda a, l="V": users.can(r, a, l)   # noqa: E731
        has = lambda f: users.has(r, f)   # noqa: E731
        today = date.today()
        tiso = today.isoformat()
        T, W = [], []
        data = self._report_data()
        dash = self._dash_raw()
        kpi = {k["key"]: k for k in dash.get("kpis", [])}

        def safe(fn, *a):
            try:
                res = fn(*a)
                return res["data"] if isinstance(res, dict) and "ok" in res else res
            except Exception as e:     # noqa - one missing source never blanks the desk
                log_error(e)
                return None
        _ctx = SimpleNamespace(T=T, W=W, allowed=allowed, can=can, dash=dash, data=data, desk=desk, has=has, kpi=kpi, safe=safe, tiso=tiso, today=today)
        self._desk_build_approvals_waiting_for_me(_ctx)
        self._desk_build_customers_overdue_proforma_advances_(_ctx)
        self._desk_build_buying(_ctx)
        self._desk_build_payables(_ctx)
        self._desk_build_delivery(_ctx)
        self._desk_build_quotations_to_follow_up(_ctx)
        self._desk_build_leads_tenders_and_bank_guarantees_th(_ctx)
        self._desk_build_this_week_bids_due_and_lead_follow_u(_ctx)
        self._desk_build_this_week_bank_guarantees_expiring(_ctx)
        self._desk_build_projects_and_milestones(_ctx)
        self._desk_build_accounts_housekeeping(_ctx)
        self._desk_build_admin(_ctx)
        return self._desk_build_rings(_ctx)

    def _desk_build_approvals_waiting_for_me(self, _ctx):
        """_desk_build: approvals waiting for me."""
        # ---- approvals waiting for me
        for a in _ctx.safe(type(self).approvals_pending, self) or []:
            if a.get("can_approve"):
                _ctx.T.append(v5.task("red", f"Approve the {NAME_OF.get(a['kind'], 'document')} for {a['party']}", "; ".join([a["doc_no"] or "Draft", *(a.get("reasons") or [])])[:160],
                                 a.get("value"), open_={"kind": a["kind"], "id": a["id"]}, action="Review",
                                 desks=(v5.default_desk(self._roles(), _ctx.allowed),), key="ap" + a["id"]))

    def _desk_build_customers_overdue_proforma_advances_(self, _ctx):
        """_desk_build: customers: overdue, proforma advances, bills pending issue."""
        # ---- customers: overdue, proforma advances, bills pending issue
        _ctx.rec = billing.receivables(_ctx.data["bills"], _ctx.data["receipts"], _ctx.tiso) if _ctx.can("invoice") or _ctx.can("receipt") else []
        _ctx.by_cust = {}
        for x in _ctx.rec:
            if x["pay_status"] == "Overdue" and D(x["balance"]) > 0:
                c = _ctx.by_cust.setdefault(x["customer"], {"amt": Decimal(0), "n": 0, "days": 0, "id": x["id"], "kind": x["kind"]})
                c["amt"] += D(x["balance"])
                c["n"] += 1
                if x["days_overdue"] > c["days"]:
                    c.update(days=x["days_overdue"], id=x["id"], kind=x["kind"])
        for cu, c in sorted(_ctx.by_cust.items(), key=lambda kv: -kv[1]["amt"])[:4]:
            _ctx.T.append(v5.task("red" if c["days"] > 30 else "amber", f"Collect from {cu}",
                             f"{c['n']} bill{'s' if c['n'] > 1 else ''} overdue · oldest {c['days']} days late", c["amt"],
                             open_={"kind": c["kind"], "id": c["id"]}, action="Send reminder", desks=("accounts",),
                             key="col" + cu, late=True))
        for x in _ctx.rec:
            if D(x["balance"]) > 0 and x["pay_status"] != "Overdue" and v5.in_week(x.get("due_date"), _ctx.today):
                _ctx.W.append(v5.week_item(x["due_date"], f"Collect {v5.money_short(x['balance'])} · {x['customer']}", x.get("doc_no") or "",
                                      "blue", open_={"kind": x["kind"], "id": x["id"]}, desks=("accounts", "sales")))
        tp = int(D((_ctx.kpi.get("tally") or {}).get("value")))
        if tp and _ctx.has("settings_tally") or (tp and _ctx.can("invoice", "I")):
            _ctx.T.append(v5.task("amber", f"Issue {tp} bill{'s' if tp > 1 else ''}", "Prepared: not numbered and not posted to the accounts",
                             "", go="#rep:tally", action="See them", desks=("accounts",), key="tally"))
        for p in (_ctx.dash.get("pi_due") or [])[:3] if _ctx.can("proforma") else []:
            _ctx.T.append(v5.task("blue", f"Advance awaited · {p['customer']}", f"Proforma {p['doc_no']}", p["due"],
                             open_={"kind": "proforma", "id": p["id"]}, desks=("accounts", "sales"), key="pi" + p["id"]))

    def _desk_build_buying(self, _ctx):
        """_desk_build: buying."""
        # ---- buying
        if _ctx.can("po", "E"):
            for o in (_ctx.dash.get("to_buy") or [])[:4]:
                _ctx.T.append(v5.task("amber", f"Purchase for {o['customer']}", f"{o['doc_no']}, {o['lines']} line{'s' if o['lines'] > 1 else ''} pending purchase",
                                 "", open_={"kind": "order", "id": o["id"]}, action="Raise PO", desks=("purchase",), key="buy" + o["id"]))
            for p in (_ctx.dash.get("po_drafts") or [])[:3]:
                _ctx.T.append(v5.task("blue", f"Finish the PO to {p['vendor']}", "Draft vendor PO", "",
                                 open_={"kind": "vendor_po", "id": p["id"]}, desks=("purchase",), key="pod" + p["id"]))
        if _ctx.can("po"):
            pos = self._all_pos()
            for p in v43.late_pos(pos, _ctx.today)[:5]:
                _ctx.T.append(v5.task("red" if p["days_late"] > 7 else "amber", f"Follow up the delivery of {p['vendor']}",
                                 f"PO {p['doc_no']}, {p['days_late']} days past its delivery date" + (f" · for {p['so_no']}" if p["so_no"] else ""), "",
                                 open_={"kind": "vendor_po", "id": p["id"]}, action="Follow up", desks=("purchase",), key="late" + p["id"], late=True))
            for p in pos:
                if p.get("status") in ("Issued", "Accepted", "Partly delivered") and v5.in_week(p.get("delivery_date"), _ctx.today):
                    _ctx.W.append(v5.week_item(p["delivery_date"], f"Material due · {(p.get('vendor') or {}).get('name') or ''}", f"PO {p.get('doc_no') or ''}",
                                          "blue", open_={"kind": "vendor_po", "id": p["id"]}, desks=("purchase", "stores")))
            if _ctx.can("po", "E"):
                for p in (_ctx.safe(type(self).pos_to_receive, self) or [])[:4]:
                    _ctx.T.append(v5.task("blue", f"Receive material · {p['vendor']}", f"PO {p['doc_no']} · {p['left']} pending delivery", "",
                                     go="grns", action="Receive", desks=("stores", *(("projects",) if "stores" not in _ctx.allowed else ())), key="rcv" + p["id"]))

    def _desk_build_payables(self, _ctx):
        """_desk_build: payables."""
        # ---- payables
        if _ctx.can("vbill") or _ctx.can("vpay"):
            for x in AP.payables(self._all_vbills(), self._all_vpays(), _ctx.today, debits=self._ap_debits()):
                if x["pay_status"] == "Overdue" and D(x["balance"]) > 0:
                    _ctx.T.append(v5.task("amber", f"Pay {x['vendor']}", f"Bill {x['inv_no'] or x['doc_no']}, {x['days_overdue']} days overdue",
                                     x["balance"], open_={"kind": "vendor_bill", "id": x["id"]}, action="Pay", desks=("accounts",),
                                     key="vb" + x["id"], late=True))
                elif D(x["balance"]) > 0 and v5.in_week(x.get("due_date"), _ctx.today):
                    _ctx.W.append(v5.week_item(x["due_date"], f"Pay {v5.money_short(x['balance'])} · {x['vendor']}", x["inv_no"] or x["doc_no"],
                                          "blue", open_={"kind": "vendor_bill", "id": x["id"]}, desks=("accounts", "purchase")))

    def _desk_build_delivery(self, _ctx):
        """_desk_build: delivery."""
        # ---- delivery
        if _ctx.can("so"):
            for d in self._dc_list_all():
                st = d.get("status") or "Draft"
                if st == "Draft" and _ctx.can("so", "E"):
                    _ctx.T.append(v5.task("amber", f"Issue the challan for {(d.get('customer') or {}).get('name') or ''}",
                                     "Draft delivery challan", d.get("total_value"), open_={"kind": "delivery_challan", "id": d["id"]},
                                     action="Issue", desks=("stores",), key="dc" + d["id"]))
                elif st == "Issued" and str(d.get("date") or _ctx.tiso)[:10] < (_ctx.today - timedelta(days=3)).isoformat():
                    _ctx.T.append(v5.task("blue", f"Obtain the signed challan from {(d.get('customer') or {}).get('name') or ''}", f"{d.get('doc_no') or ''}, sent {v43.fmt_date(d.get('date'))}",
                                     "", open_={"kind": "delivery_challan", "id": d["id"]}, action="Mark delivered", desks=("stores",),
                                     key="dcs" + d["id"]))

            for m in self._mirs():
                if m.get("status") == "Issued" and str(m.get("inspect_on") or "9") < _ctx.tiso:
                    _ctx.T.append(v5.task("amber", f"Record the inspection result for {(m.get('customer') or {}).get('name') or ''}", f"{m.get('doc_no') or ''}, inspection on {v43.fmt_date(m.get('inspect_on'))}", "", open_={"kind": "mir", "id": m["id"]},
                                          action="Record result", desks=("projects",), key="mir" + m["id"], late=True))

    def _desk_build_quotations_to_follow_up(self, _ctx):
        """_desk_build: quotations to follow up."""
        # ---- quotations to follow up
        if _ctx.can("quote"):
            fu = _ctx.safe(type(self).follow_up_list, self) or {}
            me_ = self._uname()
            for q in [x for x in fu.get("quotes") or [] if (x.get("owner") == me_ or _ctx.has("all_reports")) and (x.get("follow_up") or "") <= _ctx.tiso][:6]:
                if (q.get("follow_up") or "") <= _ctx.tiso:
                    _ctx.T.append(v5.task("amber", f"Follow up the quotation to {q.get('customer') or ''}",
                                     ", ".join(x for x in (q.get("quote_no"), q.get("why") or q.get("note") or "Follow-up due") if x), q.get("value") or "",
                                     open_={"kind": "quote", "id": q.get("id")}, action="Follow up", desks=("sales",), key="fu" + str(q.get("id")), late=bool(q.get("follow_up")) and q["follow_up"] < _ctx.tiso))

    def _desk_build_leads_tenders_and_bank_guarantees_th(self, _ctx):
        """_desk_build: leads, tenders and bank guarantees that need action."""
        # ---- leads, tenders and bank guarantees that need action
        due = _ctx.safe(type(self).v44_due, self) or {}
        for l_ in due.get("leads") or []:
            _ctx.T.append(v5.task("amber", f"{l_['next_action'] or 'Next step'} · {l_['company']}", f"Lead {l_['doc_no']} · was due {v43.fmt_date(l_['next_date'])}",
                             l_.get("est_value"), open_={"kind": "lead", "id": l_["id"]}, action="Open lead", desks=("sales",), key="ld" + l_["id"], late=(l_["next_date"] or "9999") < _ctx.tiso))
        for t in due.get("tenders") or []:
            for tone, text in t.get("flags") or []:
                _ctx.T.append(v5.task("red" if tone == "bad" else "amber", f"{text} · {t['title'] or t['nit_no']}", t["organisation"],
                                 t["emd_amount"] if "EMD" in text else t["est_value"], go="tenders", action="Open tender",
                                 desks=("sales", "accounts") if "EMD" in text else ("sales",), key="td" + t["id"] + text))
        for g in due.get("bgs") or []:
            for tone, text in g.get("flags") or []:
                _ctx.T.append(v5.task("red" if tone == "bad" else "amber", f"BG {g['bg_no']} · {g['beneficiary']}", text, g["amount"], go="tenders",
                                 action="Open", desks=("accounts", "management"), key="bg" + g["id"]))

    def _desk_build_this_week_bids_due_and_lead_follow_u(self, _ctx):
        """_desk_build: this week: bids due and lead follow-ups."""
        # ---- this week: bids due and lead follow-ups
        if _ctx.can("quote"):
            for t in self._tenders():
                if t.get("status") == "Preparing" and v5.in_week(t.get("bid_due"), _ctx.today):
                    _ctx.W.append(v5.week_item(t["bid_due"], f"Bid due · {t.get('title') or t.get('nit_no')}", (t.get("bid_time") or "") + " " + (t.get("organisation") or ""),
                                          "amber", go="tenders", desks=("sales",)))
            me = self._uname()
            for d in self._store.load_docs("leads", None)[0]:
                if d.get("stage") not in CLOSED and (d.get("owner") or d.get("created_by")) == me and v5.in_week(d.get("next_date"), _ctx.today):
                    _ctx.W.append(v5.week_item(d["next_date"], f"{d.get('next_action') or 'Follow up'} · {d.get('company')}", f"Lead {d.get('doc_no')}",
                                          "blue", go="leads", desks=("sales",)))

    def _desk_build_this_week_bank_guarantees_expiring(self, _ctx):
        """_desk_build: this week: bank guarantees expiring."""
        # ---- this week: bank guarantees expiring
        if _ctx.can("receipt"):
            for g in self._bgs():
                if g.get("status") == "Live" and v5.in_week(g.get("expiry"), _ctx.today):
                    _ctx.W.append(v5.week_item(g["expiry"], f"BG expires · {g.get('bg_no')}", g.get("beneficiary") or "", "red", go="tenders",
                                          desks=("accounts", "management")))

    def _desk_build_projects_and_milestones(self, _ctx):
        """_desk_build: projects and milestones."""
        # ---- projects and milestones
        if _ctx.has("see_margins") and _ctx.can("so"):
            no_cost = []
            for p in self._project_rows():
                if p.get("status") == "Closed":
                    continue
                if p.get("no_cost"):         # nothing to compare with: "against 100% quoted" would only mislead
                    no_cost.append(p)
                elif D(p.get("variance")) < 0:
                    _ctx.T.append(v5.task("red" if D(p["variance"]) < -50000 else "amber", f"{p['doc_no']} · {p['customer']} below plan",
                                     f"Margin {p.get('fc_pct') or '—'}% against {p.get('plan_pct') or '—'}% quoted" +
                                     (f" · over budget: {', '.join(p['over_budget'])}" if p.get("over_budget") else ""),
                                     -D(p["variance"]), go="projects", action="Open cost sheet", desks=("management",), key="pj" + p["so_id"]))
            if no_cost:                      # one line for all of them, so the desk is not filled with the same message
                n = len(no_cost)
                _ctx.T.append(v5.task("amber", f"{n} open order{'s have' if n > 1 else ' has'} no quoted cost",
                                 "Margin cannot be checked against a plan: " + ", ".join(p["doc_no"] for p in no_cost[:3]) + (f" and {n - 3} more" if n > 3 else ""),
                                 None, go="projects", action="Open cost sheets", desks=("management",), key="pj-no-cost"))
            for pr in self._store.load_docs("projects", None)[0]:
                for m in pr.get("milestones") or []:
                    if m.get("status") != "Planned" or not m.get("due"):
                        continue
                    if m["due"] < _ctx.tiso:
                        _ctx.T.append(v5.task("amber", f"Milestone overdue · {m['name']}", f"{pr.get('so_no')} · {pr.get('customer')} · due {v43.fmt_date(m['due'])}",
                                         m.get("amount"), go="projects", action="Update", desks=("management", "projects"), key="ms" + pr["id"] + m["id"], late=True))
                    elif v5.in_week(m["due"], _ctx.today):
                        _ctx.W.append(v5.week_item(m["due"], f"Milestone · {m['name']}", f"{pr.get('so_no')} · {pr.get('customer')}", "blue",
                                              go="projects", desks=("management", "projects")))

    def _desk_build_accounts_housekeeping(self, _ctx):
        """_desk_build: accounts housekeeping."""
        # ---- accounts housekeeping
        if _ctx.has("close_period"):
            ps = _ctx.safe(type(self).period_status, self) or {}
            if ps and (not ps.get("lock_upto") or ps["lock_upto"] < ps["suggest"]):
                _ctx.T.append(v5.task("blue", f"Close the books up to {v43.fmt_date(ps['suggest'])}", "Once the GST return for the month is filed",
                                 "", go="apex:/accounts/close", action="Month close", desks=("accounts",), key="period"))
            _ctx.W += v5.gst_dates(_ctx.today)
        if _ctx.can("receipt"):
            for b in _ctx.safe(type(self).bank_list, self) or []:
                un = b["lines"] - b["matched"]
                if un:
                    _ctx.T.append(v5.task("blue", f"Match {un} bank line{'s' if un > 1 else ''} · {b['name']}", f"{v43.fmt_date(b['from'])} to {v43.fmt_date(b['to'])}",
                                     "", go="apex:/accounts/bank", action="Reconcile", desks=("accounts",), key="bank" + b["id"]))

    def _desk_build_admin(self, _ctx):
        """_desk_build: Admin."""
        # ---- Admin
        if _ctx.has("system"):
            ar = _ctx.safe(type(self).access_review, self) or {}
            if ar.get("due"):
                _ctx.T.append(v5.task("blue", "Quarterly access review", "Check who can use Apex, and with which role", "",
                                 go="settings:controls", action="Review", desks=("management",), key="access"))
            er = _ctx.safe(type(self).error_log, self) or {}
            if er.get("due") and er.get("new"):
                _ctx.T.append(v5.task("blue", f"{er['new']} error{'s' if er['new'] > 1 else ''} to review", "An error was reported by a user", "",
                                 go="settings:controls", action="Review", desks=("management",), key="errors"))
        _ctx.tasks = v5.sort_tasks([t for t in _ctx.T if _ctx.desk in t["desks"]])
        _ctx.week = sorted([w for w in _ctx.W if _ctx.desk in w["desks"]], key=lambda w: w["date"])[:8]

    def _desk_build_rings(self, _ctx):
        """_desk_build: rings."""
        # ---- rings
        rings = self._desk_rings(_ctx.desk, _ctx.data, _ctx.dash, _ctx.kpi, _ctx.rec, _ctx.today)
        return {"desk": _ctx.desk, "desks": [{"key": k, "label": v5.DESK_LABEL[k]} for k in _ctx.allowed], "tasks": _ctx.tasks[:30], "more": max(0, len(_ctx.tasks) - 30),
                "where": v5.where_waiting(_ctx.tasks), "late": sum(t["late"] for t in _ctx.tasks),
                "week": _ctx.week, "rings": rings, "insight": self._desk_insight(_ctx.desk, _ctx.tasks, _ctx.by_cust), "date": _ctx.tiso,
                "name": (self._me or {}).get("name") or ""}

    def _desk_rings(self, desk, data, dash, kpi, rec, today):
        """the desk's three rings: how its work is going, each a share with a short note"""
        f = self._ring_facts(desk, data, kpi, today)
        per_desk = {"sales": self._rings_sales, "purchase": self._rings_purchase, "stores": self._rings_stores,
                    "accounts": self._rings_accounts}
        out = per_desk.get(desk, self._rings_management)(f, data, dash, today)
        if len(out) < 3:
            out.append(self._ring_po_on_time(f))
        return out[:3]

    def _ring_facts(self, desk, data, kpi, today):
        """the figures several desks' rings share"""
        f = SimpleNamespace()
        roles = self._roles()
        f.money_in = users.can(roles, "invoice") or users.can(roles, "receipt")      # who may see what customers paid
        f.got_m = D((kpi.get("received_month") or {}).get("value"))
        f.overdue = D((kpi.get("overdue") or {}).get("value"))
        f.cash = (f.got_m / (f.got_m + f.overdue)) if (f.got_m + f.overdue) else None
        f.tally_p = int(D((kpi.get("tally") or {}).get("value")))
        f.open_o = [o for o in data["orders"] if o.get("status") not in ("Cancelled", "Closed")]

        def deliv_sum():
            a = b = Decimal(0)
            for o in f.open_o:
                st = {x["key"]: x for x in logistics.order_progress(o, data["linked"].get(o["id"], []))}
                a += D(st["ordered"]["value"])
                b += D(st["delivered"]["value"])
            return a, b
        f.ordv, f.delv = self._gen_memo(("desk_deliv",), deliv_sum, lambda v: v) if desk in ("sales", "stores", "management") \
            else (Decimal(0), Decimal(0))
        f.deliv = (f.delv / f.ordv) if f.ordv else None
        pos = [p for p in data["pos"] if p.get("status") in ("Issued", "Accepted", "Partly delivered", "Delivered") and p.get("delivery_date")]
        f.late = v43.late_pos(data["pos"], today)
        f.po_on = (1 - len(f.late) / len(pos)) if pos else None
        return f

    @staticmethod
    def _ring_po_on_time(f):
        return v5.ring("POs on time", f.po_on, f"{len(f.late)} past their delivery date", v5.tone_for(f.po_on))

    @staticmethod
    def _ring_delivered(f):
        return v5.ring("Open orders delivered", f.deliv, f"{v5.money_short(f.delv)} of {v5.money_short(f.ordv)}", "blue")

    @staticmethod
    def _ring_collected(f):
        return v5.ring("Collected this month", f.cash, f"{v5.money_short(f.got_m)} received · {v5.money_short(f.overdue)} overdue",
                       v5.tone_for(f.cash, .8, .5))

    def _rings_sales(self, f, data, dash, today):
        fy = calc.financial_year(today.isoformat())
        dec = [x for x in data["quotes"] if x.get("status") in ("Won", "Lost")
               and calc.financial_year((x.get("date") or "")[:10] or today.isoformat()) == fy]
        won = sum(1 for x in dec if x.get("status") == "Won")
        wr = won / len(dec) if dec else None
        leads = [x for x in self._store.load_docs("leads", None)[0] if x.get("stage") not in CLOSED]
        ontime = [x for x in leads if not x.get("next_date") or x["next_date"] >= today.isoformat()]
        lp = len(ontime) / len(leads) if leads else None
        late_n = len(leads) - len(ontime)
        return [v5.ring("Win rate this FY", wr, f"{won} won of {len(dec)} decided", v5.tone_for(wr, .4, .25)),
                v5.ring("Leads followed up on time", lp, f"{late_n} next action{'s' if late_n != 1 else ''} overdue", v5.tone_for(lp)),
                self._ring_delivered(f)]

    def _rings_purchase(self, f, data, dash, today):
        ap = AP.payables(self._all_vbills(), self._all_vpays(), today, debits=self._ap_debits())
        owed = sum((D(x["balance"]) for x in ap), Decimal(0))
        od = sum((D(x["balance"]) for x in ap if x["pay_status"] == "Overdue"), Decimal(0))
        pp = (1 - od / owed) if owed else None
        n_tb = len(dash.get("to_buy") or [])
        return [self._ring_po_on_time(f),
                v5.ring("Vendor bills paid on time", pp, f"{v5.money_short(od)} overdue of {v5.money_short(owed)} payable", v5.tone_for(pp)),
                v5.ring("Orders fully purchased", (1 - n_tb / len(f.open_o)) if f.open_o else None,
                        f"{n_tb} order{'s' if n_tb != 1 else ''} with lines to be purchased", "blue")]

    def _rings_stores(self, f, data, dash, today):
        dcs = [d for d in self._dc_list_all() if d.get("status") in ("Issued", "Delivered")]
        sg = sum(1 for d in dcs if d.get("status") == "Delivered")
        sp = sg / len(dcs) if dcs else None
        return [self._ring_po_on_time(f), self._ring_delivered(f),
                v5.ring("Signed challans received", sp, f"{len(dcs) - sg} pending signed copy", v5.tone_for(sp))]

    def _rings_accounts(self, f, data, dash, today):
        out = [self._ring_collected(f)] if f.money_in else []
        fy_now = calc.financial_year(today.isoformat())
        issued_fy = sum(1 for b in list(data["bills"]) + list(data["receipts"]) + list(self._all_vbills()) + list(self._all_vpays())
                        if b.get("status") not in ("Draft", "Cancelled", "Revised")
                        and calc.financial_year((b.get("date") or "")[:10] or today.isoformat()) == fy_now)
        tpct = (1 - f.tally_p / max(issued_fy, f.tally_p)) if (issued_fy or f.tally_p) else None
        out.append(v5.ring("Bills issued", tpct, f"{f.tally_p} pending issue", v5.tone_for(tpct, .95, .8)))
        lock = self._period_lock()
        fy_start = date(today.year if today.month >= 4 else today.year - 1, 4, 1)
        closed = 0
        if lock and lock >= fy_start.isoformat():
            ld = date.fromisoformat(lock[:10])
            closed = (ld.year - fy_start.year) * 12 + ld.month - 3
        elapsed = (today.year - fy_start.year) * 12 + today.month - 4
        out.append(v5.ring("Books closed", closed / 12, f"{closed} of {elapsed} finished month{'s' if elapsed != 1 else ''} closed",
                           "green" if closed >= elapsed - 1 else "amber", value_text=(v43.fmt_date(lock)[3:6] if lock else "None")))
        return out

    def _rings_management(self, f, data, dash, today):
        out = []
        if users.has(self._roles(), "see_margins"):
            rows = [x for x in self._project_rows() if x.get("status") != "Closed" and not x.get("no_cost")]
            plan = sum((D(x["plan_margin"]) for x in rows), Decimal(0))
            fc = sum((D(x["fc_margin"]) for x in rows), Decimal(0))
            mp = (fc / plan) if plan > 0 else None
            out.append(v5.ring("Margin against plan", mp, f"{v5.money_short(fc)} forecast of {v5.money_short(plan)} planned" if rows else "No open order has a quoted cost", v5.tone_for(mp, .95, .85)))
        if f.money_in:
            out.append(self._ring_collected(f))
        out.append(self._ring_delivered(f))
        return out

    def _desk_insight(self, desk, tasks, by_cust):
        if desk in ("accounts", "management") and by_cust:
            cu, c = max(by_cust.items(), key=lambda kv: kv[1]["amt"])
            return {"title": "Largest overdue receivable", "text": f"{cu}: {v5.money_short(c['amt'])} outstanding on {c['n']} overdue bill{'s' if c['n'] > 1 else ''}, "
                    f"the oldest {c['days']} days overdue. A call from management, supported by the statement of account, is recommended.",
                    "go": "#rep:receivables"}
        red = [t for t in tasks if t["tone"] == "red" or t["late"]]
        if red:
            t = red[0]
            return {"title": "Start here", "text": f"{t['title']}: {t['sub']}." if t["sub"] else t["title"], "go": t["go"], "open": t["open"]}
        if tasks:
            return {"title": "No urgent items", "text": f"{len(tasks)} item{'s' if len(tasks) > 1 else ''} on your desk, none overdue.", "go": ""}
        return {"title": "No pending items", "text": "No pending actions. All items due have been completed.", "go": ""}
