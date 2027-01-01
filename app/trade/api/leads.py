"""Apex API: leads, their activities and the pipeline (core/leads.py holds the rules)."""
from core import leads

from api.base import StorageError, api_method, date, now_iso


class LeadsMixin:
    @api_method
    def list_leads(self):
        qb = self._quotes_by_id()
        rows = [leads.lead_row(d, qb) for d in self._store.load_docs("leads", None)[0]]
        rows.sort(key=lambda r: (r["stage"] in leads.CLOSED, r["next_date"] or "9999", r["company"].lower()))
        people = [u.get("name") for u in self._users.load() if u.get("active", True)]
        return {"rows": rows, "pipeline": leads.pipeline(rows), "people": people, **leads.options()}

    @api_method
    def get_lead(self, did):
        d = self._store.get_doc("leads", did)
        if not d:
            raise StorageError("That lead is not available.")
        return d

    @api_method
    def save_lead(self, d, expected_version=None):
        old = self._store.get_doc("leads", d["id"]) if d.get("id") else None
        d = self._v44_err(leads.clean_lead, d, old)
        for k in leads.KEPT:
            if old and old.get(k) is not None:
                d[k] = old[k]
            else:
                d.pop(k, None)
        d["owner"] = d.get("owner") or self._uname()
        notes = []
        if old and old.get("stage") != d["stage"]:
            notes.append({"at": now_iso(), "by": self._uname(), "stage": d["stage"], "from": old.get("stage")})
        d["history"] = (d.get("history") or []) + notes
        if old and (old.get("owner") or "") != d["owner"]:
            d["owner_since"] = date.today().isoformat()
        if not d.get("doc_no"):
            d["doc_no"] = self._allocate("lead", d.get("entity_id"), date.today().isoformat())
        return self._store.save_doc("leads", d, expected_version, False, "lead")

    @api_method
    def add_lead_activity(self, did, a):
        """Records a call, meeting, site visit, email, message or note, and what follows it. An entry is not changed afterwards."""
        entry = self._v44_err(leads.clean_activity, a, self._uname(), now_iso())
        with self._store.lock(f"lead-act-{did}"):                 # two people can record on the same lead
            d = self._store.get_doc("leads", did)
            if not d:
                raise StorageError("That lead is not available.")
            d["activities"] = (d.get("activities") or []) + [entry]
            if "next_action" in a:
                d["next_action"] = leads.text(a["next_action"], 300)
            if "next_date" in a:
                d["next_date"] = self._v44_err(leads.clean_date, a.get("next_date"), "Next action date")
            if d.get("stage") == "New" and entry["kind"] != "Note":
                d["history"] = (d.get("history") or []) + [{"at": now_iso(), "by": self._uname(), "stage": "Contacted", "from": "New"}]
                d["probability"] = max(d.get("probability") or 0, leads.STAGE_PCT["Contacted"])
                d["stage"] = "Contacted"
            return self._store.save_doc("leads", d, d.get("version"), False, "lead")

    @api_method
    def delete_lead(self, did):
        d = self._store.get_doc("leads", did)
        if d and d.get("quote_ids"):
            raise StorageError("This lead has a quotation: mark it Lost instead of deleting it.")
        if d:
            self._store.delete_doc("leads", did)
        return True

    @api_method
    def lead_to_quote(self, did, entity=""):
        with self._store.lock(f"to-quote-{did}"):
            return self._lead_to_quote(did, entity)

    def _lead_to_quote(self, did, entity):
        d = self._store.get_doc("leads", did)
        if not d:
            raise StorageError("That lead is not available.")
        if d.get("stage") in leads.CLOSED:
            raise StorageError(f"This lead is {d['stage'].lower()}. Change its stage before creating a quotation.")
        q = type(self).new_quote(self, entity or d.get("entity_id") or self._default_entity_id())
        if not q.get("ok"):
            raise StorageError(q.get("error") or "Could not start a quotation.")
        q = q["data"]
        q["customer"] = {**(q.get("customer") or {}), **self._known_customer(d.get("company")), "name": d.get("company") or "",
                         **{k: d[k] for k in ("contact", "phone", "email") if d.get(k)}}
        if d.get("gstin"):
            q["customer"] |= {"gstin": d["gstin"], "state_code": d["gstin"][:2]}
        q["subject"] = (d.get("requirement") or "")[:200]
        q["site_address"] = d.get("site_address") or q.get("site_address") or ""
        if d.get("sline"):
            q["sline"] = d["sline"]
        q["lead_id"] = d["id"]
        sq = type(self).save_quote(self, q)
        if not sq.get("ok"):
            raise StorageError(sq.get("error") or "Could not save the quotation.")
        q = sq["data"]
        d = self._store.get_doc("leads", did) or d               # what somebody else saved meanwhile stays
        new = {"quote_ids": (d.get("quote_ids") or []) + [q["id"]]}
        if d.get("stage") in ("New", "Contacted", "Qualified"):
            new |= {"history": (d.get("history") or []) + [{"at": now_iso(), "by": self._uname(), "stage": "Proposal", "from": d["stage"]}],
                    "stage": "Proposal", "probability": leads.STAGE_PCT["Proposal"]}
        self._store.touch_doc("leads", did, **new)
        return {"quote_id": q["id"], "quote_no": q.get("quote_no") or ""}
