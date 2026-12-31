"""Apex API: Proformas, tax invoices, RA bills, credit notes, payments received.
Part of class Api (main.py); moved from main.py in v5.2.2 without changes to behaviour."""
from api.base import (_pdf_date, _valid_date, D, Decimal, StorageError, api_method, approvals, billing, billpdf, calc, copy, date,
    datetime, day_or_fail, fmt_pct, fy_folder, local_config_dir, now_iso, open_with_os, orders, os, re, safe_filename,
    timedelta, users, uuid, v43)  # noqa: F401


class BillingMixin:


    # ================================================================== v2.3 - billing
    BK = {"proforma": {"folder": "proforma", "pdf": "proforma_pdf", "label": "Proforma invoice"},
          "invoice": {"folder": "invoices", "pdf": "invoice_pdf", "label": "Tax invoice"},
          "ra_bill": {"folder": "invoices", "pdf": "invoice_pdf", "label": "RA bill"},
          "credit_note": {"folder": "invoices", "pdf": "invoice_pdf", "label": "Credit note"},
          "receipt": {"folder": "payments", "pdf": "receipt_pdf", "label": "Payment receipt"}}

    def _bk(self, kind):
        if kind not in self.BK:
            raise StorageError(f"Unknown billing document: {kind}")
        return self.BK[kind]

    def _of_kind(self, kind, did):
        """The document, or None. Three kinds are in one folder and have their own rights and approvals, so the kind that was asked for must be the kind it is."""
        d = self._store.get_doc(self._bk(kind)["folder"], did)
        if d and d.get("kind") != kind:
            raise StorageError("That is another kind of document. Nothing was changed.")
        return d

    def _all_bills(self):
        return [d for d in self._store.load_docs("invoices", None)[0] if d.get("kind") in billing.TAX_KINDS]

    def _all_receipts(self):
        return [d for d in self._store.load_docs("payments", None)[0] if d.get("kind") == "receipt"]

    def _einvoice_on(self, d):
        """Active in Settings, for the company or for its accounts."""
        return bool(self._entity(d.get("entity_id")).get("einvoice") or self._statutory().get("einvoice_on"))

    def _bill_totals(self, d):
        d["tax_mode"] = self._tax_mode(d)
        billing.line_discounts(d)
        if d.get("kind") in ("invoice", "credit_note"):
            self._discount_share(d)
        if d.get("kind") == "credit_note":
            d["credit_left"] = self._credit_left(d)
        res = calc.compute(d)
        d["totals"] = {k: res[k] for k in ("subtotal", "overall_discount", "taxable", "total_tax", "round_off",
                                           "grand_total")}
        return res

    def _discount_share(self, d):
        """What the other issued bills had of a discount in rupees: looked at on saving, and again when the bill is issued."""
        share = d.get("overall_discount_share")
        if share:
            share.update(billing.discount_given(share.get("of"), [b for b in self._all_bills() if b.get("id") != d.get("id")], self._store.get_doc("orders", d.get("so_id")) if d.get("so_id") else None))

    def _ra_context(self, d, exclude_self=True):
        """Mobilisation advance received / recovered and retention held before this RA bill."""
        bills = [b for b in self._all_bills() if not (exclude_self and b.get("id") == d.get("id"))]
        led = billing.ra_ledgers(d.get("so_id"), bills, self._all_receipts()) if d.get("so_id") else \
            {"retention_held": "0", "advance_received": "0", "advance_recovered": "0", "next_seq": 1,
             "value_billed": "0", "bills": 0}
        return led

    def _ra_compute(self, d):
        d["tax_mode"] = self._tax_mode(d)
        led = self._ra_context(d)
        d["abstract"] = billing.ra_abstract(d, d["tax_mode"], D(led["advance_received"]),
                                            D(led["advance_recovered"]), D(led["retention_held"]),
                                            D(led["value_billed"]) if d.get("so_id") else None)
        ab = d["abstract"]
        ab["retention_credited"] = led.get("retention_credited") or "0"
        d["totals"] = {"subtotal": ab["value_this"], "overall_discount": "0", "taxable": ab["value_this"],
                       "total_tax": ab["gst"], "round_off": ab["round_off"], "grand_total": ab["gross_rounded"]}
        return led

    def _bill_summary(self, d, recv=None):
        t = d.get("totals") or {}
        cu = d.get("customer") or {}
        r = recv or {}
        row = {"id": d["id"], "kind": d.get("kind"), "doc_no": d.get("doc_no") or "", "date": d.get("date") or "",
               "status": d.get("status") or "Draft", "entity_id": d.get("entity_id") or "", "status_by": d.get("status_by") or "", "status_at": d.get("status_at") or "", "approval": (d.get("approval") or {}).get("state") or "none",
               "customer": cu.get("name") or "", "gstin": cu.get("gstin") or "", "so_no": d.get("so_no") or "",
               "so_id": d.get("so_id") or "", "subject": d.get("subject") or "",
               "taxable": t.get("taxable") or "0", "tax": t.get("total_tax") or "0",
               "grand_total": t.get("grand_total") or "0", "pdf": d.get("pdf") or "",
               "updated_at": d.get("updated_at") or "", "created_by": d.get("created_by") or "",
               "duplicate_no": bool(d.get("_duplicate_no")), "conflict_copy": bool(d.get("_conflict_copy")),
               "tally_pending": bool(d.get("tally_pending") and d.get("status") == "Issued")}
        if d.get("kind") == "ra_bill":
            row["bill_seq"] = d.get("bill_seq") or 1
            row["net_payable"] = (d.get("abstract") or {}).get("net_payable") or "0"
        if d.get("kind") == "credit_note":
            row["inv_no"] = d.get("inv_no") or ""
            row["reason"] = d.get("reason") or ""
        if d.get("kind") == "proforma":
            row["valid_until"] = d.get("valid_until") or ""
            row["advance"] = str(billing.advance_payable(d, t.get("grand_total") or 0))
        if self._cancel_ask(d):
            row["approval"] = self._cancel_ask(d)["state"]
        if r:
            row.update({k: r[k] for k in ("balance", "pay_status", "due_date", "days_overdue", "received", "adjusted")})
        elif d.get("kind") in ("invoice", "ra_bill"):
            row["pay_status"] = d.get("status") or "Draft"
        return row

    @api_method
    def list_bills(self, kind):
        k = self._bk(kind)
        if kind == "receipt":
            return self._list_receipts()
        docs, issues = self._store.load_docs(k["folder"], "doc_no", k["label"].lower())
        docs = [d for d in docs if d.get("kind") == kind]
        recv = {}
        if kind in ("invoice", "ra_bill"):
            recv = {r["id"]: r for r in billing.receivables(self._all_bills(), self._all_receipts())}
        rcpts = self._all_receipts() if kind == "proforma" else []
        rows = []
        for d in docs:
            row = self._bill_summary(d, recv.get(d["id"]))
            if kind == "proforma":
                got = billing.pi_received(d["id"], rcpts)
                row["received"] = str(got)
                row["pay_status"] = ("Cancelled" if d.get("status") == "Cancelled" else
                                     "Advance received" if got >= D(row["advance"]) and got > 0 else
                                     "Partly received" if got > 0 else d.get("status") or "Draft")
            rows.append(row)
        rows.sort(key=lambda r: (r["date"], r["doc_no"]), reverse=True)
        return {"rows": rows, "issues": [i for i in issues if kind.split("_")[0] in str(i).lower() or True][:20]}

    @api_method
    def new_bill(self, kind, entity_id=None):
        self._bk(kind)
        eid = entity_id or self._local.get("last_entity") or "VA"
        if kind == "receipt":
            return self._blank_receipt(eid)
        d = billing.BLANK[kind](self._entity(eid), self._app_settings())
        d["terms"] = []
        return d

    def _order_or_fail(self, so_id):
        o = self._store.get_doc("orders", so_id)
        if not o:
            raise StorageError("Sales order not found.")
        if o.get("status") in ("Cancelled",):
            raise StorageError("This sales order is cancelled.")
        return o

    @api_method
    def order_lines_for_billing(self, so_id):
        """Order lines with what is left to bill (issued bills) and what is on draft bills."""
        o = self._order_or_fail(so_id)
        linked = self._linked_docs().get(so_id, [])
        st = orders.line_status(o, linked)
        drafts = billing.billed_by_line([b for b in linked if b.get("kind") in ("invoice", "ra_bill") and
                                         b.get("status") == "Draft"])
        rows = []
        for r in st["rows"]:
            if r["type"] != "item":
                continue
            it = next((x for x in o["items"] if x.get("line_id") == r["line_id"]), {})
            r = dict(r, hsn=it.get("hsn") or "", on_draft=orders._n(drafts.get(r["line_id"], Decimal(0))),
                     service=(it.get("hsn") or "").startswith("99"))
            r["to_bill"] = orders._n(max(D(r["balance"]) - D(r["on_draft"]), Decimal(0)))
            rows.append(r)
        led = billing.ra_ledgers(so_id, self._all_bills(), self._all_receipts())
        return {"order": {"id": o["id"], "doc_no": o.get("doc_no"), "customer": (o.get("customer") or {}).get("name"),
                          "billing_mode": o.get("billing_mode") or ""}, "rows": rows, "ra": led}

    @api_method
    def bill_from_order(self, kind, so_id, picks=None):
        o = self._order_or_fail(so_id)
        if not approvals.is_clear(o):
            raise StorageError(approvals.blocked_msg("order", o, "bill against it"))
        if kind in ("invoice", "ra_bill"):
            self._handoff_or_fail(o, "billing")
        if kind not in billing.BLANK:
            raise StorageError("Unknown kind of bill.")
        ent, app = self._entity(o.get("entity_id")), self._app_settings()
        d = billing.BLANK[kind](ent, app)
        d["terms"] = []
        if kind == "ra_bill":
            billing._copy_party(d, o)
            bills = self._all_bills()
            prev = [b for b in bills if b.get("so_id") == so_id]
            if any(b.get("kind") == "ra_bill" and b.get("status") == "Draft" for b in prev):
                raise StorageError("There is already a draft RA bill for this order. Issue or delete it first.")
            d["items"] = billing.ra_lines(o, prev)
            led = billing.ra_ledgers(so_id, bills, self._all_receipts())
            d["bill_seq"] = led["next_seq"]
            app_ret = app.get("ra_retention_pct", 5)
            app_mob = app.get("ra_mob_recovery_pct", 10)
            d["retention_pct"] = o.get("retention_pct") if o.get("retention_pct") not in (None, "") else str(app_ret)
            d["mob_adv_pct"] = o.get("mob_adv_pct") if o.get("mob_adv_pct") not in (None, "") else (
                str(app_mob) if D(led["advance_received"]) > 0 else "0")
            if prev:
                last = max(prev, key=lambda b: b.get("period_to") or b.get("date") or "")
                if _valid_date(last.get("period_to")):
                    d["period_from"] = (date.fromisoformat(last["period_to"][:10]) + timedelta(days=1)).isoformat()
            return d
        if not picks:
            picks = [{"line_id": r["line_id"], "qty": r["to_bill"]}
                     for r in type(self).order_lines_for_billing(self, so_id)["data"]["rows"]] if kind == "invoice" else \
                [{"line_id": it["line_id"], "qty": it.get("qty")} for it in o.get("items") or []
                 if it.get("type") != "section"]
        d = billing.from_order(d, o, picks)
        if kind == "invoice":
            self._discount_share(d)
        if kind == "invoice":
            d["due_date"] = billing.due_date(d["date"], d.get("pay_days"))
            cust = d.get("customer") or o.get("customer") or {}
            d["_advances"] = billing.available_advances(self._all_receipts(), self._all_bills(), customer_key=cust, so_id=so_id)
            d["_advance_lookalikes"] = billing.lookalike_advances(self._all_receipts(), self._all_bills(), cust)
        if kind == "proforma" and o.get("quote_id"):
            q = self._store.get_quote(o["quote_id"])
            d["quote_id"], d["quote_no"] = o["quote_id"], (q or {}).get("quote_no") or ""
        return d

    @api_method
    def bill_from_quote(self, qid):
        q = self._store.get_quote(qid)
        if not q:
            raise StorageError("Quotation not found.")
        d = billing.blank_proforma(self._entity(q.get("entity_id")), self._app_settings())
        d["terms"] = []
        return billing.from_quote(d, q)

    @api_method
    def invoice_from_proforma(self, pi_id):
        pi = self._store.get_doc("proforma", pi_id)
        if not pi:
            raise StorageError("Proforma invoice not found.")
        inv = billing.blank_invoice(self._entity(pi.get("entity_id")), self._app_settings())
        inv["terms"] = []
        inv = billing.invoice_from_proforma(inv, pi)
        if pi.get("so_id"):           # keep the order links so billed quantities are counted
            o = self._store.get_doc("orders", pi["so_id"])
            if o:
                by_desc = {}
                for it in o.get("items") or []:
                    if it.get("type") != "section":
                        by_desc.setdefault((it.get("desc") or "").strip(), it.get("line_id"))
                for it, src in zip(inv["items"], pi.get("items") or [], strict=False):
                    if it.get("type") != "section":
                        it["so_line"] = src.get("so_line") or by_desc.get((it.get("desc") or "").strip())
        self._discount_share(inv)
        inv["due_date"] = billing.due_date(inv["date"], inv.get("pay_days"))
        return inv

    @api_method
    def credit_note_from_invoice(self, inv_id):
        inv = self._store.get_doc("invoices", inv_id)
        if not inv or inv.get("kind") not in ("invoice", "ra_bill"):
            raise StorageError("Invoice not found.")
        if inv.get("status") != "Issued":
            raise StorageError("A credit note can only be raised against an issued invoice.")
        cn = billing.blank_credit_note(self._entity(inv.get("entity_id")), self._app_settings())
        cn["terms"] = []
        cn = billing.credit_note_from_invoice(cn, inv)
        for it, src in zip(cn["items"], inv.get("items") or [], strict=False):
            if it.get("type") != "section":
                it["so_line"] = src.get("so_line")
                it["inv_qty"] = src.get("qty")
        self._discount_share(cn)
        cn["credit_left"] = self._credit_left(cn)
        return cn

    @api_method
    def get_bill(self, kind, did):
        k = self._bk(kind)
        if kind == "receipt":
            return self._get_receipt(did)
        d = self._of_kind(kind, did)
        if not d:
            raise StorageError(f"{k['label']} not found (it may have been deleted by a colleague).")
        self._link_master(d, "customer", (d.get("status") or "Draft") == "Draft")
        return self._bill_context(d)

    def _bill_context(self, d):
        kind = d.get("kind")
        if kind == "invoice":
            d["_advances"] = billing.available_advances(self._all_receipts(), self._all_bills(), customer_key=d.get("customer") or {},
                                                        so_id=d.get("so_id") or None, exclude_inv=d.get("id"))
            if d.get("status") == "Draft":
                d["_advance_lookalikes"] = billing.lookalike_advances(self._all_receipts(), self._all_bills(), d.get("customer") or {},
                                                                     exclude_inv=d.get("id"))
        if kind == "ra_bill":
            d["_ra"] = self._ra_context(d)
        if kind in ("invoice", "ra_bill"):
            rec = {r["id"]: r for r in billing.receivables(self._all_bills(), self._all_receipts())}
            d["_receivable"] = rec.get(d.get("id"))
        if kind == "proforma":
            d["_received"] = str(billing.pi_received(d.get("id"), self._all_receipts()))
        d["_einvoice"] = self._einvoice_on(d)
        return d

    def _clean_bill(self, d):
        for k in [k for k in d if k.startswith("_")]:
            d.pop(k, None)
        return d

    @api_method
    def save_bill(self, kind, d, expected_version=None, force=False):
        k = self._bk(kind)
        if kind == "receipt":
            return self._save_receipt(d, expected_version, force)
        s = self._store
        d = self._clean_bill(copy.deepcopy(d))
        d["kind"] = kind
        if not str((d.get("customer") or {}).get("name") or "").strip():
            raise StorageError("Enter the customer name before saving.")
        if kind == "ra_bill" and (wrong := billing.wrong_pct(d)):
            raise StorageError(wrong)
        disk = s.get_doc(k["folder"], d["id"]) if d.get("id") else None
        if disk and disk.get("kind") != kind:
            raise StorageError("That is another kind of document. Nothing was changed.")
        # what only the steps for issuing and cancelling may set: taken from the main PC, never from the screen
        for f in ("doc_no", "fy", "tally", "irn", "ack_no", "ack_date", "signed_qr", "issued_on", "issued_by", "cancelled_on", "cancelled_by", "cancel_reason", "tally_history", "pdf", "rv_no"):
            d.pop(f, None)
            if disk and disk.get(f) not in (None, ""):
                d[f] = disk[f]
        d.setdefault("doc_no", "")
        if kind == "proforma" and disk and disk.get("status") == "Cancelled":
            raise StorageError("This proforma invoice is cancelled, so it cannot be changed. Create a new one.")
        if kind == "proforma" and disk and disk.get("status") == "Issued" and billing.pi_received(disk["id"], self._all_receipts()) > 0:
            raise StorageError("An advance is received against this proforma invoice, so it cannot be changed. Create a new one, or cancel the receipt first.")
        if kind != "proforma":
            d["status"] = (disk or {}).get("status") or "Draft"
        if d.get("id"):
            if disk and kind != "proforma" and disk.get("status") in ("Issued", "Cancelled"):
                raise StorageError(f"This {k['label'].lower()} is {disk['status'].lower()} and locked. Raise a credit "
                                   "note for a correction, or cancel it with a reason.")
            if disk:
                d["attachments"] = disk.get("attachments") or []
        if d.get("so_id"):
            o = s.get_doc("orders", d["so_id"])
            if o:
                d["entity_id"] = o.get("entity_id")          # the entity is fixed by the sales order
        self._stamp_project(d, disk)
        billing.ensure_line_ids(d)
        if kind == "ra_bill":
            self._ra_compute(d)
        else:
            self._bill_totals(d)
        if kind == "invoice":
            if not d.get("due_date"):
                d["due_date"] = billing.due_date(d.get("date"), d.get("pay_days"))
            adj = []
            for a in d.get("advance_adjustments") or []:
                if isinstance(a, dict) and a.get("receipt_id") and D(a.get("amount")) > 0:
                    adj.append({"receipt_id": a["receipt_id"], "receipt_no": a.get("receipt_no") or "",
                                "amount": str(orders.r2(D(a["amount"])))})
            d["advance_adjustments"] = adj
            self._check_advances(d)
        if kind == "credit_note" and d.get("inv_id"):
            self._check_credit(d)
        if kind == "proforma" and not d.get("doc_no"):
            d["doc_no"] = self._allocate("proforma", d.get("entity_id"), d.get("date") or date.today().isoformat())
            d["fy"] = calc.financial_year(d.get("date") or date.today().isoformat())
        if kind == "proforma":
            d["status"] = "Issued"          # a proforma is not a GST document: it is issued when it has a number
        d["created_uid"] = (disk or {}).get("created_uid") or ("" if disk else self._me["id"])
        if kind == "credit_note":
            approvals.apply("credit_note", d, disk, self._appr(), self._uname(), now_iso(), None, self._me["id"])
        saved = s.save_doc(k["folder"], d, expected_version, force, k["label"].lower())
        self._local.set(last_entity=saved.get("entity_id"))
        return self._bill_context(saved)

    def _check_advances(self, d):
        """Only this customer's (and this order's) advances, and per advance the total of all lines. Looked at on saving, and again when the bill is issued."""
        adj = d.get("advance_adjustments") or []
        if adj:
            avail = {x["receipt_id"]: D(x["available"]) for x in
                     billing.available_advances(self._all_receipts(), self._all_bills(), customer_key=d.get("customer") or {},
                                                so_id=d.get("so_id") or None, exclude_inv=d.get("id"))}
            want = {}
            for a in adj:
                want[a["receipt_id"]] = want.get(a["receipt_id"], Decimal(0)) + D(a["amount"])
            for rid, amt in want.items():
                no = next((a.get("receipt_no") for a in adj if a["receipt_id"] == rid), "") or ""
                if rid not in avail:
                    raise StorageError(f"Advance {no}: it is not an advance of this customer"
                                       f"{' and order' if d.get('so_id') else ''} available for adjustment.")
                if amt > avail[rid]:
                    raise StorageError(f"Advance {no}: only {calc.fmt_inr(avail[rid])} is available for adjustment.")
            if sum((D(a["amount"]) for a in adj), Decimal(0)) > D(d["totals"]["grand_total"]):
                raise StorageError("The advance adjusted is more than the invoice total.")

    def _credit_left(self, d):
        """The value of the invoice less its other issued credit notes. "" when it has no issued invoice."""
        inv = self._store.get_doc("invoices", d["inv_id"]) if d.get("inv_id") else None
        if not inv or inv.get("kind") not in ("invoice", "ra_bill") or inv.get("status") != "Issued":
            return ""
        done = sum((D((c.get("totals") or {}).get("grand_total")) for c in self._all_bills()
                    if c.get("kind") == "credit_note" and c.get("inv_id") == d["inv_id"] and
                    c.get("id") != d.get("id") and c.get("status") == "Issued"), Decimal(0))
        return str(D((inv.get("totals") or {}).get("grand_total")) - done)

    def _check_credit(self, d):
        """A credit note needs an issued invoice, and all of them together cannot pass its value. Looked at on saving, and again when it is issued."""
        left = self._credit_left(d)
        if not left:
            raise StorageError("The invoice of this credit note is not an issued one. Select another.")
        if D(d["totals"]["grand_total"]) > D(left):
            raise StorageError("The credit notes would be more than the value of the invoice.")

    @api_method
    def ra_preview(self, d):
        """Live abstract for the RA bill editor (nothing is saved)."""
        d = self._clean_bill(copy.deepcopy(d))
        d["kind"] = "ra_bill"
        if d.get("so_id"):
            o = self._store.get_doc("orders", d["so_id"])
            if o:
                d["entity_id"] = o.get("entity_id")
        led = self._ra_compute(d)
        return {"abstract": d["abstract"], "ledger": led, "tax_mode": d["tax_mode"]}

    @api_method
    def bill_checks(self, kind, d):
        d = copy.deepcopy(d)
        d["kind"] = kind
        o = self._store.get_doc("orders", d["so_id"]) if d.get("so_id") else None
        others = [b for b in self._all_bills() if b.get("so_id") == d.get("so_id") and b.get("id") != d.get("id")] \
            if o else []
        if kind == "ra_bill":
            self._ra_compute(d)
        res = billing.issue_checks(d, o, others, self._entity(d.get("entity_id")))
        if kind == "ra_bill":
            for ob in (d.get("abstract") or {}).get("over_boq") or []:
                res["warnings"].append(f"'{ob['desc'][:50]}': cumulative {ob['cum']} is more than the BoQ "
                                       f"quantity {ob['boq']}.")
            if self._only_release(d):                             # the work is all billed: this bill claims the retention, with no new supply and no GST
                res["errors"] = [e for e in res["errors"] if not e.startswith("There are no lines")]
                res["warnings"].append("No work is billed: this final bill only claims the retention held, without GST.")
            elif D((d.get("abstract") or {}).get("value_this")) <= 0:
                res["errors"].append("This bill has no quantity: enter 'This bill qty' for the work done.")
        if kind == "credit_note" and not d.get("inv_id"):
            res["errors"].append("Select the invoice this credit note is against.")
        return res

    @api_method
    def issue_bill(self, kind, did, tally=None):
        """Proforma: mark issued. Tax invoice / RA bill / credit note: Apex gives it the next number of its series, locks it
        and posts it to the accounts. The number is taken last, after every check, so none is ever skipped.
        `tally` keeps its Compass name: it holds the date, the IRN when there is one, and a note."""
        k = self._bk(kind)
        s = self._store
        with s.lock("issue"):                                    # one bill at a time, so two people cannot get the same number
            d = self._of_kind(kind, did)
            if not d:
                raise StorageError("Save the document first.")
            if kind == "proforma":
                if d.get("status") == "Cancelled":
                    raise StorageError("This proforma invoice is cancelled.")
                return self._bill_context(s.touch_doc(k["folder"], did, status="Issued", issued_on=datetime.now().isoformat(timespec="seconds")))
            if kind == "credit_note" and not approvals.is_clear(d):
                raise StorageError(approvals.blocked_msg("credit_note", d, "issue it"))
            if d.get("status") != "Draft":
                raise StorageError(f"This {k['label'].lower()} is already {d.get('status', '').lower()}.")
            t = self._clean_issue(kind, d, tally or {})
            d["date"] = t["date"]
            chk = type(self).bill_checks(self, kind, d)
            if not chk["ok"]:
                raise StorageError(chk["error"])
            if chk["data"]["errors"]:
                raise StorageError("Not issued: " + " ".join(chk["data"]["errors"]))
            if kind == "ra_bill":
                d["bill_seq"] = self._ra_context(d)["next_seq"]
                self._ra_compute(d)
            else:
                self._bill_totals(d)
            if kind == "invoice":
                self._check_advances(d)
            if kind == "credit_note":
                self._check_credit(d)
            total = (d.get("abstract") or {}).get("gross_rounded") if kind == "ra_bill" else d["totals"]["grand_total"]
            if D(total) <= 0 and not (kind == "ra_bill" and self._only_release(d)):
                raise StorageError("Not issued: the total is nil.")
            self._store_guard(k["folder"], "save", d, None)      # a closed month refuses here, before a number is used
            t.update(voucher_no=self._allocate(kind, d.get("entity_id"), t["date"]), amount=str(orders.r2(D(total))), difference="0.00")
            d["tally"], d["doc_no"] = t, t["voucher_no"]
            d["fy"] = calc.financial_year(t["date"])
            d["status"] = "Issued"
            d["issued_on"] = datetime.now().isoformat(timespec="seconds")
            d["issued_by"] = self._uname()
            if t.get("irn"):
                d["irn"], d["ack_no"], d["ack_date"] = t["irn"], t["ack_no"], t["ack_date"]
            d["signed_qr"] = t["signed_qr"]
            if kind == "invoice" and not d.get("due_date"):
                d["due_date"] = billing.due_date(d.get("date"), d.get("pay_days"))
            return self._bill_context(s.save_doc(k["folder"], d, None, True, k["label"].lower()))

    @staticmethod
    def _only_release(d):
        a = d.get("abstract") or {}
        return bool(d.get("final_bill")) and D(a.get("value_this")) == 0 and D(a.get("retention_release")) > 0 and D(a.get("net_payable")) == D(a.get("retention_release"))

    @staticmethod
    def _bill_numbers(b):
        return {((b.get("tally") or {}).get("voucher_no") or "").strip().lower()} - {""}

    def _clean_issue(self, kind, d, t):
        """The date and the e-invoice details. GST wants numbers to follow the dates, so a bill cannot be dated before the last one."""
        when = str(t.get("date") or d.get("date") or "").strip()
        if not _valid_date(when) or len(when) != 10:
            raise StorageError("Enter the date of the bill.")
        if when > date.today().isoformat():
            raise StorageError("The date cannot be after today.")
        kinds = ("credit_note",) if kind == "credit_note" else ("invoice", "ra_bill")
        last = max((b.get("date") or "" for b in self._all_bills() if b.get("kind") in kinds and b.get("status") in ("Issued", "Cancelled") and b.get("doc_no")
                    and b.get("entity_id") == d.get("entity_id") and _valid_date(b.get("date")) and calc.financial_year(b["date"]) == calc.financial_year(when)), default="")
        if when < last:
            raise StorageError(f"The last {'credit note' if kind == 'credit_note' else 'bill'} is dated {_pdf_date(last)}. Use that date or a later one, because numbers must follow the dates.")
        irn = str(t.get("irn") or "").strip()
        if irn and not re.fullmatch(r"[0-9a-fA-F]{64}", irn):
            raise StorageError("The IRN is a 64-character code (letters a-f and digits). Copy it from the e-invoice portal.")
        return {"voucher_no": "", "date": when, "irn": irn, "ack_no": str(t.get("ack_no") or "").strip(), "ack_date": t.get("ack_date") or "",
                "signed_qr": "".join(str(t.get("signed_qr") or "").split()), "note": str(t.get("note") or "").strip(),
                "recorded_by": self._uname(), "recorded_on": datetime.now().isoformat(timespec="seconds")}

    @api_method
    def update_irn(self, kind, did, tally):
        """The e-invoice details of an issued bill, added or corrected. Nothing else on it changes."""
        k = self._bk(kind)
        d = self._of_kind(kind, did)
        if not d or d.get("status") != "Issued" or kind == "proforma":
            raise StorageError("Only an issued bill has e-invoice details.")
        t = dict(d.get("tally") or {})
        n = self._clean_issue(kind, {**d, "date": date.today().isoformat()}, {**(tally or {}), "date": date.today().isoformat()})
        t.update({x: n[x] for x in ("irn", "ack_no", "ack_date", "signed_qr", "note")})
        return self._bill_context(self._store.touch_doc(k["folder"], did, tally=t, irn=t["irn"], ack_no=t["ack_no"], ack_date=t["ack_date"], signed_qr=t["signed_qr"],
                                                        tally_history=(d.get("tally_history") or []) + [d.get("tally") or {}]))

    def _can_cancel(self):
        """v2.9: decided by role (Admin, Approver, Accounts), no longer by the "Who may cancel" list of names."""
        return bool(self._me) and users.can(self._me.get("roles"), "cancel", "I")

    @api_method
    def cancel_bill(self, kind, did, reason):
        k = self._bk(kind)
        if not (reason or "").strip():
            raise StorageError("Enter the reason for cancelling.")
        if not self._can_cancel():
            raise StorageError("Only the Owner, an Admin or an Accountant can cancel "
                               "issued documents.")
        folder = k["folder"]
        with self._store.lock("issue"):                          # nothing is issued against it while it is being cancelled
            return self._cancel(kind, folder, did, reason)

    def _cancel(self, kind, folder, did, reason):
        d = self._store.get_doc(folder, did)
        if not d or d.get("kind") != kind:
            raise StorageError("Not found.")
        if d.get("status") == "Cancelled":
            raise StorageError("This is cancelled already.")
        if kind in ("invoice", "ra_bill"):
            paid = [r for r in self._all_receipts() if r.get("status") != "Cancelled" and
                    any(a.get("doc_id") == did for a in r.get("allocations") or [])]
            if paid:
                raise StorageError("Payments are recorded against this invoice (" +
                                   ", ".join(r.get("doc_no") or "" for r in paid) +
                                   "). Remove them from the receipt first.")
            cns = [c for c in self._all_bills() if c.get("kind") == "credit_note" and c.get("inv_id") == did and
                   c.get("status") == "Issued"]
            if cns:
                raise StorageError("Credit notes exist against this invoice; cancel them first.")
        if kind == "ra_bill" and d.get("status") == "Issued" and D((d.get("abstract") or {}).get("retention")) > 0:
            others = [b for b in self._all_bills() if b.get("id") != did]
            final = [b for b in others if b.get("kind") == "ra_bill" and b.get("status") == "Issued" and b.get("so_id") == d.get("so_id") and D((b.get("abstract") or {}).get("retention_release")) > 0]
            if final and D(billing.ra_ledgers(d.get("so_id"), others, self._all_receipts())["retention_held"]) < 0:
                raise StorageError(f"The retention of this bill is claimed in the final RA bill {final[-1].get('doc_no') or ''}. Cancel that bill first.")
        if kind == "ra_bill" and d.get("status") == "Issued" and d.get("so_id"):      # a later RA bill counts the quantities, recovery and retention of this one
            later = [b for b in self._all_bills() if b.get("kind") == "ra_bill" and b.get("status") == "Issued" and b.get("so_id") == d["so_id"] and D(b.get("bill_seq")) > D(d.get("bill_seq"))]
            if later:
                last = max(later, key=lambda b: D(b.get("bill_seq")))
                raise StorageError(f"Only the latest RA bill of an order can be cancelled, and that is {last.get('doc_no') or ''}. Cancel that bill first, or correct this one with a credit note or in the next RA bill.")
        if kind == "receipt":
            self._advance_stays(d, dict(d, amount="0", allocations=[], advance={}, so_id=""), "cancelled")
        ask = self._cancel_ask(d)
        if kind in ("invoice", "ra_bill") and d.get("status") == "Issued" and self._app_settings().get("appr_on", True):
            me = {"by": self._uname(), "uid": self._me["id"], "at": datetime.now().isoformat(timespec="seconds")}
            if not users.has(self._roles(), "approve_cancel"):
                if ask.get("state") == "pending":
                    raise StorageError(f"{ask.get('by')} has already requested this cancellation. It is pending approval.")
                return self._bill_context(self._store.touch_doc(folder, did, cancel_request={**me, "state": "pending", "reason": reason.strip()}))
            if ask.get("state") == "pending":
                if ask.get("uid") == self._me["id"]:
                    raise StorageError("You requested this cancellation, so a second person must approve it.")
                self._store.touch_doc(folder, did, cancel_request={**ask, "state": "approved", "approved_by": me["by"], "approved_at": me["at"]})
        return self._bill_context(self._store.touch_doc(
            folder, did, status="Cancelled", cancel_reason=reason.strip(), cancelled_by=self._uname(),
            cancelled_on=datetime.now().isoformat(timespec="seconds"))) if kind != "receipt" else \
            self._store.touch_doc(folder, did, status="Cancelled", cancel_reason=reason.strip(),
                                  cancelled_by=self._uname(), cancelled_on=datetime.now().isoformat(timespec="seconds"))

    @staticmethod
    def _cancel_ask(d):
        """The request to cancel an issued invoice or RA bill: pending, returned or approved."""
        r = d.get("cancel_request")
        return r if isinstance(r, dict) and d.get("kind") in ("invoice", "ra_bill") and d.get("status") == "Issued" else {}

    @api_method
    def return_cancel(self, kind, did, note=""):
        """The approver returns the request with a reason; the person who asked withdraws it. The invoice stays issued."""
        if kind not in ("invoice", "ra_bill"):
            raise StorageError("This document has no request to cancel.")
        with self._store.lock("issue"):
            d = self._store.get_doc(self._bk(kind)["folder"], did)
            ask = self._cancel_ask(d or {})
            if not ask or d.get("kind") != kind:
                raise StorageError("No request to cancel is pending on this document.")
            if ask.get("uid") == self._me["id"]:
                new = None
            elif not users.has(self._roles(), "approve_cancel"):
                raise StorageError("Your role is not authorised to approve or return this request.")
            elif ask.get("state") != "pending":
                raise StorageError("No request to cancel is pending on this document.")
            elif len((note or "").strip()) < 3:
                raise StorageError("Enter why the cancellation is not approved.")
            else:
                new = {**ask, "state": "rejected", "returned_by": self._uname(), "returned_at": datetime.now().isoformat(timespec="seconds"), "note": note.strip()}
            return self._bill_context(self._store.touch_doc(self._bk(kind)["folder"], did, cancel_request=new))

    def _voucher_stays(self, old, new):
        """A GST receipt voucher is a tax document: what it states does not change after it has its number."""
        say = lambda r: (r.get("date"), D(r.get("amount")), sorted((a.get("doc_id"), D(a.get("amount"))) for a in r.get("allocations") or []), billing.party_name_key((r.get("customer") or {}).get("name")),  # noqa: E731
                         *(D((r.get("advance") or {}).get(k)) for k in ("service_pct", "gst_pct")), (r.get("advance") or {}).get("type") or "", str((r.get("advance") or {}).get("sac") or "").strip(), r.get("entity_id") or "",
                         *(str((r.get("customer") or {}).get(k) or "").strip().upper() for k in ("gstin", "state_code")))
        if say(old) != say(new):
            raise StorageError(f"GST receipt voucher {old['rv_no']} is issued for this receipt, so its date, customer, amounts and advance cannot be changed. Cancel the receipt with a reason and record it again.")

    def _advance_used(self, r):
        issued = [b for b in self._all_bills() if b.get("status") == "Issued"]
        used = sum((D(a.get("amount")) for b in issued for a in b.get("advance_adjustments") or [] if a.get("receipt_id") == r.get("id")), Decimal(0)) + billing.REFUNDED(r.get("id"))
        if (r.get("advance") or {}).get("type") == "mobilisation" and r.get("so_id"):
            used += D(billing.ra_ledgers(r["so_id"], issued, [])["advance_recovered"])
        return used

    def _advance_stays(self, old, new, what):
        """An advance that a bill has already taken off cannot vanish from under it: the books would show money that was never received."""
        issued = [b for b in self._all_bills() if b.get("status") == "Issued"]
        free = lambda r: D(r.get("amount")) - sum((D(a.get("amount")) for a in r.get("allocations") or []), Decimal(0))   # noqa: E731
        kind, now_kind = (old.get("advance") or {}).get("type") or "", (new.get("advance") or {}).get("type") or ""
        used = sum((D(a.get("amount")) for b in issued for a in b.get("advance_adjustments") or [] if a.get("receipt_id") == old.get("id")), Decimal(0)) + billing.REFUNDED(old.get("id"))
        if used > 0 and (free(new) < used or now_kind == "mobilisation"):
            raise StorageError(f"{calc.fmt_inr(used)} of this advance is already adjusted or refunded, so this receipt cannot be {what}. Cancel that bill first.")
        back = billing.RECOVERED(old.get("id")) if kind == "mobilisation" else Decimal(0)
        if back > 0 and (free(new) < back + billing.REFUNDED(old.get("id")) or now_kind != kind or new.get("so_id") != old.get("so_id")):
            raise StorageError(f"{calc.fmt_inr(back)} of this mobilisation advance is already recovered in RA bills, so this receipt cannot be {what}. Cancel those bills first.")
        if kind == "mobilisation" and old.get("so_id"):
            led = billing.ra_ledgers(old["so_id"], issued, [r for r in self._all_receipts() if r.get("id") != old.get("id")])
            still = D(led["advance_received"]) + (free(new) if now_kind == "mobilisation" and new.get("so_id") == old["so_id"] else 0)
            if still < D(led["advance_recovered"]):
                raise StorageError(f"{calc.fmt_inr(D(led['advance_recovered']))} of the mobilisation advance is already recovered in RA bills, so this receipt cannot be {what}. Cancel those bills first.")

    @api_method
    def delete_bill(self, kind, did):
        k = self._bk(kind)
        d = self._of_kind(kind, did)
        if not d:
            return True
        if kind == "receipt":
            if d.get("rv_no") or d.get("doc_no"):
                raise StorageError("A numbered receipt cannot be deleted; cancel it with a reason.")
        elif kind == "proforma":
            if d.get("doc_no"):
                raise StorageError("A numbered proforma stays, so its number is explained. Cancel it with a reason instead.")
        elif d.get("status") != "Draft" or d.get("doc_no"):
            raise StorageError("An issued document cannot be deleted (its GST number stays used). Cancel it with "
                               "a reason instead.")
        self._store.delete_doc(k["folder"], did)
        return True

    # ---------------- billing PDFs
    def _bill_pdf(self, d, out):
        self._with_fonts(d)
        kind = d.get("kind")
        ent = self._entity(d.get("entity_id"))
        logo = self._store.p("logos", ent["logo"]) if ent.get("logo") else None
        sig = self._store.p("logos", ent["signature"]) if ent.get("signature") else None
        d["tax_mode"] = self._tax_mode(d)
        if kind == "receipt":
            allocs = []
            bills = {b["id"]: b for b in self._all_bills()}
            for a in d.get("allocations") or []:
                b = bills.get(a.get("doc_id")) or {}
                allocs.append(dict(a, doc_no=b.get("doc_no") or a.get("doc_no"), date=b.get("date") or ""))
            free = D(d.get("amount")) - sum((D(a.get("amount")) for a in d.get("allocations") or []), Decimal(0))
            voucher = billing.advance_gst(free, d.get("advance") or {}, d["tax_mode"]) if d.get("_voucher") and d.get("rv_no") else None      # as it was received
            return billpdf.receipt(d, ent, out, logo, sig, voucher, allocs)
        if kind == "ra_bill":
            if d.get("status") not in ("Issued", "Cancelled") or not d.get("abstract"):      # an issued bill prints as it was issued: later bills of the order would change what is "previous"
                self._ra_compute(d)
            o = self._store.get_doc("orders", d["so_id"]) if d.get("so_id") else None
            return billpdf.ra_bill(d, ent, out, logo, sig, {"_taxable": (o.get("totals") or {}).get("taxable")} if o else {})
        res = self._bill_totals(d)
        if kind == "proforma":
            label = f"{fmt_pct(d.get('adv_value'))}%" if d.get("adv_mode") != "amount" else ""
            return billpdf.proforma(d, ent, out, logo, sig, billing.advance_payable(d, res["grand_total"]), label)
        hs = billing.hsn_summary(d, d["tax_mode"])
        pay = None
        if kind == "invoice" and d.get("advance_adjustments"):
            g = D(res["grand_total"])
            adj = [(f"Less: advance adjusted ({a.get('receipt_no') or 'advance'})", D(a.get("amount")))
                   for a in d["advance_adjustments"]]
            pay = {"grand": g, "adjust": adj, "net": g - sum(x for _, x in adj)}
        if kind == "credit_note" and d.get("inv_id"):            # what the invoice was, and what earlier credit notes took off it
            inv = self._store.get_doc("invoices", d["inv_id"]) or {}
            before = [x for x in self._all_bills() if x.get("kind") == "credit_note" and x.get("inv_id") == d["inv_id"] and x.get("status") == "Issued" and x["id"] != d.get("id") and (d.get("status") == "Draft" or (x.get("issued_on") or "") < (d.get("issued_on") or ""))]
            d["_inv_total"] = (inv.get("totals") or {}).get("grand_total") if inv.get("kind") == "invoice" else None
            d["_inv_credited"] = sum((D((x.get("totals") or {}).get("grand_total")) for x in before), Decimal(0))
        return billpdf.tax_invoice(d, ent, out, logo, sig, hs, pay, credit=(kind == "credit_note"))

    def _bill_preview(self, d):
        folder = os.path.join(local_config_dir(), "preview", re.sub(r"[^A-Za-z0-9_-]", "_", str((self._me or {}).get("id") or "x")))
        os.makedirs(folder, exist_ok=True)
        out = os.path.join(folder, f"preview-{uuid.uuid4().hex[:8]}.pdf")
        d = copy.deepcopy(d)
        if not d.get("doc_no"):
            d["doc_no"] = "DRAFT"
        self._bill_pdf(d, out)
        return out

    @api_method
    def export_bill_pdf(self, kind, did, open_after=True, voucher=False):
        k = self._bk(kind)
        d = self._of_kind(kind, did)
        if not d:
            raise StorageError("Save the document first.")
        if voucher and not d.get("rv_no"):
            raise StorageError("This receipt has no GST receipt voucher: no part of it is an advance for services.")
        if kind in ("invoice", "ra_bill", "credit_note") and not (
                d.get("status") in ("Issued", "Cancelled") and
                (d.get("tally") or {}).get("voucher_no")):
            raise StorageError(f"The {k['label'].lower()} can be saved as a final PDF only after it is issued. Until then, Preview shows a draft.")
        if kind != "proforma" and kind != "receipt" and d.get("status") == "Issued" and (d.get("customer") or {}).get("gstin") and not d.get("irn") and self._einvoice_on(d):
            raise StorageError("E-invoicing is on, so this bill requires an IRN before it is issued to the customer. On the bill, use E-Invoice File, upload it on the e-invoice portal, then Import Portal Response.")
        no = (d.get("rv_no") if voucher else d.get("doc_no")) or "DRAFT"
        folder = self._store.p(k["pdf"], fy_folder(d.get("fy") or calc.financial_year(d.get("date"))))
        os.makedirs(folder, exist_ok=True)
        name = safe_filename(f"{no.replace('/', '-')} - {(d.get('customer') or {}).get('name', '')}") + ".pdf"
        out = os.path.join(folder, name)
        tmp = os.path.join(folder, f".~{uuid.uuid4().hex[:8]}.pdf")
        self._bill_pdf({**copy.deepcopy(d), "_voucher": bool(voucher)}, tmp)
        try:
            os.replace(tmp, out)
        except PermissionError:
            base, ext = os.path.splitext(out)
            out = f"{base} ({datetime.now().strftime('%H%M%S')}){ext}"
            os.replace(tmp, out)
        rel = os.path.relpath(out, self._store.root)
        key = "rv_pdf" if voucher else "pdf"
        if d.get(key) != rel:
            self._store.touch_doc(k["folder"], did, **{key: rel})
        if open_after:
            open_with_os(out)
        return {"path": out}

    # ---------------- payments received
    def _blank_receipt(self, eid):
        ent = self._entity(eid)
        return {"id": None, "kind": "receipt", "doc_no": "", "rv_no": "", "status": "Received", "entity_id": eid,
                "date": date.today().isoformat(), "customer": {"name": "", "address": "", "gstin": "",
                                                              "state_code": ent.get("state_code", "")},
                "amount": "", "mode": billing.PAY_MODES[0], "ref": "", "bank": "", "notes": "",
                "allocations": [], "so_id": "", "so_no": "",
                "advance": {"type": "", "pi_id": "", "pi_no": "", "service_pct": "0", "gst_pct": "18", "sac": "",
                            "desc": ""}, "version": 0}

    def _list_receipts(self):
        docs, issues = self._store.load_docs("payments", "doc_no", "receipt")
        bills = {b["id"]: b for b in self._all_bills()}
        invs = list(bills.values())
        rows = []
        for r in docs:
            if r.get("kind") != "receipt":
                continue
            alloc = sum((D(a.get("amount")) for a in r.get("allocations") or []), Decimal(0))
            tds = sum((D(a.get("tds")) for a in r.get("allocations") or []), Decimal(0))
            against = ", ".join((bills.get(a.get("doc_id")) or {}).get("doc_no") or "?" for a in r.get("allocations") or [])
            rows.append({"id": r["id"], "kind": "receipt", "doc_no": r.get("doc_no") or "", "rv_no": r.get("rv_no") or "",
                         "date": r.get("date") or "", "status": r.get("status") or "Received", "status_by": r.get("status_by") or "", "status_at": r.get("status_at") or "",
                         "customer": (r.get("customer") or {}).get("name") or "", "amount": str(D(r.get("amount"))),
                         "tds": str(tds), "mode": r.get("mode") or "", "ref": r.get("ref") or "",
                         "against": against, "so_no": r.get("so_no") or "",
                         "advance": str(orders.r2(D(r.get("amount")) - alloc)) if (r.get("advance") or {}).get("type") else "0",
                         "advance_left": str(billing.receipt_balance(r, invs)) if (r.get("advance") or {}).get("type") else "0",
                         "entity_id": r.get("entity_id") or "", "pdf": r.get("pdf") or "",
                         "tally_no": (r.get("tally") or {}).get("voucher_no") or "",
                         "updated_at": r.get("updated_at") or ""})
        rows.sort(key=lambda x: (x["date"], x["doc_no"]), reverse=True)
        return {"rows": rows, "issues": issues}

    def _get_receipt(self, did):
        r = self._store.get_doc("payments", did)
        if not r:
            raise StorageError("Receipt not found.")
        return self._receipt_context(r)

    def _receipt_context(self, r):
        r["_open"] = type(self).open_bills(self, (r.get("customer") or {}).get("name") or "", r.get("id"))["data"]
        r["_voucher"] = billing.receipt_voucher(r, self._all_bills())       # GST in a service advance: shown as a note
        if (r.get("advance") or {}).get("type"):
            r["_advance_left"] = str(billing.receipt_balance(r, self._all_bills()))
        return r

    @api_method
    def open_bills(self, customer, receipt_id=None):
        """Issued invoices / RA bills of a customer with a balance, for allocating a payment."""
        name = billing.party_name_key(customer)
        if not name:                                             # no name yet: nobody's bills, and not those of records without a name
            return {"bills": [], "orders": [], "proformas": []}
        who = {**self._known_customer(customer), "name": customer}
        same = lambda d: billing.party_name_key((d.get("customer") or {}).get("name")) == name or billing.same_party(d.get("customer"), who)      # by its GSTIN too, as its advances are  # noqa: E731
        rec, bills = [r for r in self._all_receipts() if r.get("id") != receipt_id], self._all_bills()
        rows, theirs = billing.receivables(bills, rec), {b["id"] for b in bills if same(b)}
        mine = self._store.get_doc("payments", receipt_id) if receipt_id else None
        mine_ids = {a.get("doc_id") for a in (mine or {}).get("allocations") or []}
        out = [r for r in rows if r["id"] in theirs and (D(r["balance"]) > 0 or r["id"] in mine_ids)]
        out.sort(key=lambda r: (r["date"], r["doc_no"]))
        orders_ = [{"id": o["id"], "doc_no": o.get("doc_no") or "", "subject": o.get("subject") or ""}
                   for o in self._store.load_docs("orders", None)[0]
                   if same(o) and o.get("status") != "Cancelled"]
        pis = [{"id": p["id"], "doc_no": p.get("doc_no") or "", "so_id": p.get("so_id") or "",
                "advance": str(billing.advance_payable(p, (p.get("totals") or {}).get("grand_total") or 0))}
               for p in self._store.load_docs("proforma", None)[0]
               if same(p) and p.get("status") != "Cancelled"]
        return {"bills": out, "orders": orders_, "proformas": pis}

    def _save_receipt(self, r, expected_version=None, force=False):
        with self._store.lock("issue"):                          # two receipts cannot settle the same balance
            return self._save_receipt_(r, expected_version, force)

    def _save_receipt_(self, r, expected_version, force):
        s = self._store
        r = self._clean_bill(copy.deepcopy(r))
        r["kind"] = "receipt"
        disk = s.get_doc("payments", r["id"]) if r.get("id") else None
        for f in ("doc_no", "rv_no", "pdf", "rv_pdf", "cancelled_by", "cancel_reason"):
            r[f] = (disk or {}).get(f) or ""
        r["status"] = (disk or {}).get("status") or "Received"
        if not str((r.get("customer") or {}).get("name") or "").strip():
            raise StorageError("Enter who the payment is from.")
        amt = D(r.get("amount"))
        if amt <= 0:
            raise StorageError("Enter the amount received.")
        if not disk or r.get("date") != disk.get("date"):
            r["date"] = day_or_fail(r.get("date"), "the date of the receipt")
        if r.get("id"):
            if disk and disk.get("status") == "Cancelled":
                raise StorageError("This receipt is cancelled.")

        allocs, set_ = [], {}
        open_ = {x["id"]: x for x in type(self).open_bills(self, r["customer"]["name"], r.get("id"))["data"]["bills"]}
        for a in r.get("allocations") or []:
            if D(a.get("amount")) < 0 or D(a.get("tds")) < 0:
                raise StorageError("Amounts against bills cannot be negative.")
            if D(a.get("amount")) <= 0 and D(a.get("tds")) <= 0:
                continue
            b = open_.get(a.get("doc_id"))
            if not b:
                raise StorageError("An invoice in the allocation is not open for this customer any more.")
            set_[b["id"]] = set_.get(b["id"], Decimal(0)) + D(a.get("amount")) + D(a.get("tds"))      # the same bill may be there twice
            if set_[b["id"]] > D(b["balance"]):
                raise StorageError(f"{b['doc_no']}: only {calc.fmt_inr(b['balance'])} is due.")
            if D(a.get("tds")) > 0 and D(b.get("tds_on_bill")) > 0:
                raise StorageError(f"{b['doc_no']}: TDS of {calc.fmt_inr(b['tds_on_bill'])} is already recorded on this RA bill, and its balance is net of it. Enter only the amount received. "
                                   "If the customer deducted a different amount, record the difference under Accounts, Day Book.")
            allocs.append({"doc_id": a["doc_id"], "doc_no": b["doc_no"], "amount": str(orders.r2(D(a.get("amount")))),
                           "tds": str(orders.r2(D(a.get("tds"))))})
        if sum((D(a["amount"]) for a in allocs), Decimal(0)) > amt:
            raise StorageError("More is allocated to invoices than was received.")
        r["allocations"] = allocs
        r["amount"] = str(orders.r2(amt))
        adv = r.get("advance") or {}
        unalloc = amt - sum((D(a["amount"]) for a in allocs), Decimal(0))
        if unalloc > 0 and not adv.get("type"):
            adv["type"] = "advance"             # money not against an invoice is an advance on account
        if unalloc <= 0:
            adv["type"] = ""
        if adv.get("pi_id"):
            p = s.get_doc("proforma", adv["pi_id"])
            if not p or p.get("status") == "Cancelled" or not billing.same_party(p.get("customer"), r.get("customer")):
                raise StorageError("That proforma invoice is not one of this customer's.")
            if p:
                adv["pi_no"] = p.get("doc_no") or ""
                r["so_id"] = r.get("so_id") or p.get("so_id") or ""
        for f, label in (("service_pct", "Part for services (%)"), ("gst_pct", "GST %")):
            v = str(adv.get(f) or "").strip()
            if v and (not re.fullmatch(r"\d{1,3}(\.\d{1,2})?", v) or D(v) > 100):
                raise StorageError(f"{label}: a number from 0 to 100.")
        r["advance"] = adv
        voucher = bool(disk and disk.get("rv_no"))
        if voucher:
            self._voucher_stays(disk, r)
        if r.get("id") and disk:
            self._advance_stays(disk, r, "changed like this")
        if r.get("so_id"):
            o = s.get_doc("orders", r["so_id"])
            payer = billing.party_name_key(r["customer"]["name"])
            new = not disk or (disk.get("so_id"), billing.party_name_key((disk.get("customer") or {}).get("name"))) != (r["so_id"], payer)      # one saved earlier can still get its notes
            if o and new and billing.party_name_key((o.get("customer") or {}).get("name")) != payer and not billing.same_party(o.get("customer"), r["customer"]):
                raise StorageError("That sales order is not one of this customer's.")
            if o:
                r["so_no"] = o.get("doc_no") or ""
                r["entity_id"] = o.get("entity_id")
                if not voucher and not (r.get("customer") or {}).get("gstin"):
                    r["customer"] = copy.deepcopy(o.get("customer") or r["customer"])
        if not voucher and not (r["customer"].get("gstin") or r["customer"].get("state_code")):      # the state decides between CGST with SGST and IGST on an advance
            r["customer"] = {**self._known_customer(r["customer"]["name"]), **{k: v for k, v in r["customer"].items() if v}}
        r["tax_mode"] = self._tax_mode(r)
        if voucher:                                              # the sales order linked now may be of another company
            self._voucher_stays(disk, r)
            r["tax_mode"] = disk.get("tax_mode") or r["tax_mode"]
        self._store_guard("payments", "save", r, disk)           # a closed month refuses here, before a number is used
        if not r.get("doc_no"):
            r["doc_no"] = self._allocate("receipt", r.get("entity_id"), r.get("date") or date.today().isoformat())
        if not r["rv_no"] and billing.advance_gst(max(unalloc, Decimal(0)), adv, r["tax_mode"]):      # section 31(3)(d): a numbered voucher for an advance on which GST is due
            if disk and disk.get("doc_no") and self._advance_used(disk) > 0:
                raise StorageError("Part of this advance is already adjusted or refunded, so its part for services cannot be entered now. Record the GST under Accounts, Day Book.")
            r["rv_no"] = self._allocate("receipt_voucher", r.get("entity_id"), r.get("date") or date.today().isoformat())
        r["fy"] = calc.financial_year(r.get("date") or date.today().isoformat())
        t = r.get("tally") or {}
        r["tally"] = {"voucher_no": (t.get("voucher_no") or "").strip(), "date": t.get("date") or "",
                      "voucher_type": (t.get("voucher_type") or "Receipt").strip()}
        saved = s.save_doc("payments", r, expected_version, force, "receipt")
        return self._receipt_context(saved)
