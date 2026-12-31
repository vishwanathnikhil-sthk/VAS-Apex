"""Apex API: Tenders and bank guarantees, leads, project cost, what is due (v4.4).
Part of class Api (main.py); moved from main.py in v5.2.2 without changes to behaviour."""
from api.base import (StorageError, api_method, copy, date, defaults, now_iso, storage_check_id, users, v44)  # noqa: F401
from core import leads, modules


class PresalesMixin:

    # ---------------------------------------------------------------- tenders and bank guarantees
    def _tenders(self):
        return [v44.tender_now(t) for t in self._store.load_docs("tenders", None)[0]]

    def _bgs(self):
        return self._store.load_docs("guarantees", None)[0]

    def _tender_row(self, t):
        return {"id": t["id"], "doc_no": t.get("doc_no") or "", "title": t.get("title") or "", "nit_no": t.get("nit_no") or "",
                "organisation": t.get("organisation") or "", "portal": t.get("portal") or "", "bid_due": t.get("bid_due") or "",
                "bid_time": t.get("bid_time") or "", "est_value": t.get("est_value") or "0", "emd_amount": t.get("emd_amount") or "0",
                "emd_mode": t.get("emd_mode") or "", "emd_status": t.get("emd_status") or "", "emd_refund_due": t.get("emd_refund_due") or "",
                "status": t.get("status") or "Preparing", "owner": t.get("owner") or t.get("created_by") or "",
                "quote_id": t.get("quote_id") or "", "lead_id": t.get("lead_id") or "", "so_no": t.get("so_no") or "",
                "flags": v44.tender_flags(t)}

    def _bg_row(self, g):
        return {"id": g["id"], "bg_no": g.get("bg_no") or "", "kind": g.get("kind") or "", "bank": g.get("bank") or "",
                "beneficiary": g.get("beneficiary") or "", "amount": g.get("amount") or "0", "issued_on": g.get("issued_on") or "",
                "expiry": g.get("expiry") or "", "claim_until": g.get("claim_until") or "", "release_due": g.get("release_due") or "",
                "status": g.get("status") or "", "so_no": g.get("so_no") or "", "tender_no": g.get("tender_no") or "",
                "margin_amount": g.get("margin_amount") or "0", "flags": v44.bg_flags(g), "extensions": len(g.get("extensions") or [])}

    @api_method
    def list_tenders(self):
        ts = self._tenders()
        rows = [self._tender_row(t) for t in ts]
        rows.sort(key=lambda r: (r["status"] not in ("Preparing", "Submitted", "Technical opened", "Financial opened"), r["bid_due"] or "9999"))
        bgs = self._bgs() if users.can(self._roles(), "receipt", "V") else []
        return {"rows": rows, "bgs": sorted((self._bg_row(g) for g in bgs), key=lambda r: (r["status"] != "Live", r["expiry"] or "9999")),
                "summary": v44.bg_summary(bgs, ts), "can_bg": users.can(self._roles(), "receipt", "V"),
                "lists": {"status": v44.TENDER_STATUSES, "emd_mode": v44.EMD_MODES, "emd_status": v44.EMD_STATUSES,
                          "portal": v44.PORTALS, "bg_kind": v44.BG_KINDS, "bg_status": v44.BG_STATUSES}}

    @api_method
    def get_tender(self, did):
        t = v44.tender_now(self._store.get_doc("tenders", did))
        if not t:
            raise StorageError("That tender is not available.")
        return t

    @api_method
    def save_tender(self, t, expected_version=None):
        t = self._v44_err(v44.clean_tender, t)
        old = v44.tender_now(self._store.get_doc("tenders", t["id"])) if t.get("id") else None
        if old:
            for k in ("doc_no", "quote_id", "lead_id", "so_id", "so_no", "history"):
                t[k] = old.get(k)
            if old.get("status") != t["status"] or old.get("emd_status") != t["emd_status"]:
                t["history"] = (old.get("history") or []) + [{"at": now_iso(), "by": self._uname(), "status": t["status"],
                                                             "emd_status": t["emd_status"]}]
        else:
            for k in ("doc_no", "quote_id", "so_id", "so_no", "history"):
                t.pop(k, None)
            t["history"] = [{"at": now_iso(), "by": self._uname(), "status": t["status"], "emd_status": t["emd_status"]}]
        if not t.get("doc_no"):
            t["doc_no"] = self._allocate("tender", t.get("entity_id"), date.today().isoformat())
        t.setdefault("owner", self._uname())
        return self._store.save_doc("tenders", t, expected_version, False, "tender")

    @api_method
    def delete_tender(self, did):
        t = v44.tender_now(self._store.get_doc("tenders", did))
        if not t:
            return True
        if t.get("emd_status") in ("Paid", "Refund due") or t.get("quote_id"):
            raise StorageError("This tender has an EMD paid or a quotation: mark it Cancelled / Not bidding instead of deleting it.")
        self._store.delete_doc("tenders", did)
        return True

    @api_method
    def get_bg(self, did):
        g = self._store.get_doc("guarantees", did)
        if not g:
            raise StorageError("That bank guarantee is not available.")
        return g

    @api_method
    def save_bg(self, bg, expected_version=None):
        g = self._v44_err(v44.clean_bg, bg)
        old = self._store.get_doc("guarantees", g["id"]) if g.get("id") else None
        if old:
            g["extensions"] = old.get("extensions") or []
            if old.get("status") in ("Released", "Invoked", "Cancelled") and old.get("status") != g["status"] and not users.has(self._roles(), "reopen"):
                raise StorageError(f"This BG is {old.get('status')}. Reopening it needs the 'Reopen finished documents' right.")
            if old.get("status") != g["status"]:
                g["history"] = (old.get("history") or []) + [{"at": now_iso(), "by": self._uname(), "status": g["status"]}]
        dup = [x for x in self._bgs() if x.get("id") != g.get("id") and g["bg_no"] and
               x.get("bg_no", "").upper() == g["bg_no"].upper() and x.get("bank", "").lower() == g["bank"].lower()]
        if dup:
            raise StorageError(f"BG {g['bg_no']} of {g['bank']} is already in the register.")
        g["doc_no"] = g["bg_no"] or "BG (requested)"
        return self._store.save_doc("guarantees", g, expected_version, False, "bank guarantee")

    @api_method
    def extend_bg(self, did, upto, until="", note=""):
        with self._store.lock("bg-" + storage_check_id(did)):         # two people extending it at once: the second sees the first
            return self._extend_bg(did, upto, until, note)

    def _extend_bg(self, did, upto, until, note):
        g = self._store.get_doc("guarantees", did)
        if not g:
            raise StorageError("That bank guarantee is not available.")
        if g.get("status") != "Live":
            raise StorageError("Only a live BG can be extended.")
        try:
            upto = v44.clean_date(upto, "New expiry date")
            until = v44.clean_date(until, "New claim period end")
        except ValueError as e:
            raise StorageError(str(e)) from e
        if not upto or upto <= (g.get("expiry") or ""):
            raise StorageError("The new expiry date must be after the current one.")
        g["extensions"] = (g.get("extensions") or []) + [{"from": g.get("expiry"), "to": upto, "claim_until": until,
                                                         "on": date.today().isoformat(), "by": self._uname(), "note": str(note or "")[:200]}]
        g["expiry"] = upto
        g["claim_until"] = until if until else (g.get("claim_until") if (g.get("claim_until") or "") > upto else "")
        return self._store.save_doc("guarantees", g, g.get("version"), False, "bank guarantee")

    @api_method
    def delete_bg(self, did):
        g = self._store.get_doc("guarantees", did)
        if g and g.get("status") != "Requested":
            raise StorageError("Only a requested BG (not yet issued by the bank) can be deleted. Mark it Released or Cancelled.")
        if g:
            self._store.delete_doc("guarantees", did)
        return True

    # ---------------------------------------------------------------- leads
    def _quotes_by_id(self):
        return {q["id"]: q for q in self._store.load_all_quotes()[0]}

    @api_method
    def tender_to_quote(self, did, entity=""):
        with self._store.lock(f"to-quote-{did}"):                # pressed twice, it still makes one quotation
            return self._tender_to_quote(did, entity)

    def _tender_to_quote(self, did, entity):
        t = v44.tender_now(self._store.get_doc("tenders", did))
        if not t:
            raise StorageError("That tender is not available.")
        if t.get("quote_id"):
            raise StorageError("This tender already has a quotation.")
        q = type(self).new_quote(self, entity or t.get("entity_id") or self._default_entity_id())
        if not q.get("ok"):
            raise StorageError(q.get("error") or "Could not start a quotation.")
        q = q["data"]
        q["customer"] = {**(q.get("customer") or {}), **self._known_customer(t.get("organisation")), "name": t.get("organisation") or ""}
        q["subject"] = (f"{t.get('nit_no')}: " if t.get("nit_no") else "") + (t.get("title") or "")[:180]
        q["tender_id"] = t["id"]
        sq = type(self).save_quote(self, q)
        if not sq.get("ok"):
            raise StorageError(sq.get("error") or "Could not save the quotation.")
        self._store.touch_doc("tenders", did, quote_id=sq["data"]["id"])      # only this: what somebody else saved meanwhile stays
        return {"quote_id": sq["data"]["id"], "quote_no": sq["data"].get("quote_no") or ""}

    def _default_entity_id(self):
        ents = self._store.read_setting("entities", None) or defaults.ENTITIES
        return (ents[0] if ents else {}).get("id") or ""

    # ---------------------------------------------------------------- project cost control
    def _proj_ctx(self):
        ctx = {"linked": self._linked_docs(), "vbills": self._all_vbills(), "dns": self._all_dns(),
               "bills": [b for b in self._all_bills() if b.get("status") == "Issued"]}
        # v5.0 (C4 G6): index once, so each order looks only at its own bills (was every bill for every order)
        vb_po, vb_so, dn_b, b_so = {}, {}, {}, {}
        for b in ctx["vbills"]:
            if b.get("po_id"):
                vb_po.setdefault(b["po_id"], []).append(b)
            if b.get("so_id"):
                vb_so.setdefault(b["so_id"], []).append(b)
        for n in ctx["dns"]:
            dn_b.setdefault(n.get("bill_id"), []).append(n)
        for b in ctx["bills"]:
            b_so.setdefault(b.get("so_id"), []).append(b)
        ctx.update(vb_po=vb_po, vb_so=vb_so, dn_b=dn_b, b_so=b_so)
        return ctx

    def _proj_view(self, o, ctx, proj=None):
        if proj is None:
            proj = self._store.get_doc("projects", o["id"]) or {}
        linked = ctx["linked"].get(o["id"], [])
        mine = {}
        for d in linked:
            if d.get("kind") == "vendor_po":
                for b in ctx["vb_po"].get(d["id"], []):
                    mine[b["id"]] = b
        for b in ctx["vb_so"].get(o["id"], []):
            mine[b["id"]] = b
        vbills = list(mine.values())
        dns = [n for b in vbills for n in ctx["dn_b"].get(b["id"], [])]
        return v44.project_view(o, proj, linked, vbills, dns, ctx["b_so"].get(o["id"], []))

    @api_method
    def project_list(self):
        if not self._see_margins():
            raise StorageError("Project cost needs the 'See purchase rates and margins' right.")
        return copy.deepcopy(self._project_rows())

    def _project_rows(self):
        """all orders' project cost rows, kept until a document changes; callers must not change them"""
        def build():
            ctx = self._proj_ctx()
            projs = {p["id"]: p for p in self._store.load_docs("projects", None)[0]}
            rows = []
            for o in self._store.load_docs("orders", None)[0]:
                if o.get("status") == "Cancelled":
                    continue
                v = self._proj_view(o, ctx, projs.get(o["id"], {}))
                v.pop("costs", None)
                v.pop("milestones", None)
                v["has_project"] = o["id"] in projs
                rows.append(v)
            rows.sort(key=lambda r: (r["status"] == "Closed", r["date"]), reverse=False)
            rows.sort(key=lambda r: r["status"] == "Closed")
            return rows
        self._store.notice_all()
        return self._gen_memo(("project_list", date.today().isoformat()), build, lambda v: v)

    @api_method
    def project_get(self, so_id):
        if not self._see_margins():
            raise StorageError("Project cost needs the 'See purchase rates and margins' right.")
        o = self._store.get_doc("orders", so_id)
        if not o:
            raise StorageError("That sales order is not available.")
        proj = self._store.get_doc("projects", so_id) or {"id": so_id, "so_id": so_id, "budget": {}, "costs": [], "milestones": [],
                                                           "contingency_pct": "0", "notes": ""}
        return {"project": proj, "view": self._proj_view(o, self._proj_ctx(), proj), "heads": v44.OTHER_HEADS,
                "ms_statuses": v44.MS_STATUSES, "can_edit": users.can(self._roles(), "so", "E")}

    @api_method
    def project_save(self, p, expected_version=None):
        if not self._see_margins():
            raise StorageError("Project cost needs the 'See purchase rates and margins' right.")
        so_id = str(p.get("so_id") or p.get("id") or "")
        o = self._store.get_doc("orders", so_id)
        if not o:
            raise StorageError("That sales order is not available.")
        old = self._store.get_doc("projects", so_id) or {}
        known = {c["id"]: c for c in old.get("costs") or []}
        for c in p.get("costs") or []:
            if isinstance(c, dict) and c.get("id") in known:
                c["by"], c["at"] = known[c["id"]].get("by"), known[c["id"]].get("at")
            elif isinstance(c, dict):
                c["by"], c["at"] = self._uname(), now_iso()
        p = self._v44_err(v44.clean_project, p)
        p.update({"id": so_id, "so_id": so_id, "so_no": o.get("doc_no") or "", "entity_id": o.get("entity_id") or "",
                  "customer": (o.get("customer") or {}).get("name") or "", "kind": "project"})
        saved = self._store.save_doc("projects", p, expected_version, False, "project cost sheet")
        return {"project": saved, "view": self._proj_view(o, self._proj_ctx(), saved)}

    # ---------------------------------------------------------------- what is due (Home, Follow-ups)
    @api_method
    def v44_due(self):
        out = {"bgs": [], "tenders": [], "leads": [], "projects": 0}
        r, off = self._roles(), modules.off()
        if users.can(r, "receipt", "V") and "tenders" not in off:
            out["bgs"] = [self._bg_row(g) for g in self._bgs() if v44.bg_flags(g)]
        if users.can(r, "quote", "V"):
            out["tenders"] = [] if "tenders" in off else [self._tender_row(t) for t in self._tenders() if v44.tender_flags(t)]
            qb = self._quotes_by_id()
            me = self._uname()
            out["leads"] = [x for x in (leads.lead_row(d, qb) for d in ([] if "leads" in off else self._store.load_docs("leads", None)[0]))
                            if x["overdue"] and (x["owner"] == me or users.has(r, "system"))]
        return out
