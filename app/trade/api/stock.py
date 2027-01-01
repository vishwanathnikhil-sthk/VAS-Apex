"""Apex API: Serial numbers and vendor debit notes (v4.4).
Part of class Api (main.py); moved from main.py in v5.2.2 without changes to behaviour."""
from api.base import (AP, StorageError, api_method, calc, date, day_or_fail, logipdf, now_iso, open_with_os, os, users, v44)  # noqa: F401


class StockMixin:

    # ================================================================== v4.4: serials, tenders & BGs, debit notes, leads, project cost
    def _v44_err(self, fn, *a):
        try:
            return fn(*a)
        except ValueError as e:
            raise StorageError(str(e)) from e

    def _see_margins(self):
        return users.has(self._roles(), "see_margins")

    def _products(self):
        return self._store.load_docs("masters/products", None)[0]

    # ---------------------------------------------------------------- serial numbers
    def _all_dns(self):
        return [d for d in self._store.load_docs("vendor_debit_notes", None)[0] if d.get("kind") == "vendor_debit_note"]

    def _serial_idx(self):
        return v44.serial_index(self._grn_all(), self._dc_list_all(), self._all_dns())

    def _serial_check(self, kind, doc, what):
        listed = [] if doc.get("work") else self._products()          # the measured work of a subcontractor is not material received, though it names the product it installs
        issues = v44.serial_line_issues([i for i in doc.get("items") or [] if i.get("type") != "section"], listed, what)
        issues += v44.serial_conflicts(kind, doc, self._serial_idx())
        return issues

    @api_method
    def serial_list(self, find=""):
        if not (users.can(self._roles(), "so", "V") or users.can(self._roles(), "po", "V")):
            raise StorageError("You do not have access to serial numbers.")
        idx = self._serial_idx()
        rows = v44.serial_rows(idx, find)
        return {"rows": rows, "total": len(idx), "in_stock": sum(1 for r in v44.serial_rows(idx, "", 10 ** 6) if r["state"] == "In stock")}

    # ---------------------------------------------------------------- vendor debit notes
    def _ap_debits(self):
        return v44.debits_by_bill(self._all_dns())

    def _dn_get(self, did):
        n = self._store.get_doc("vendor_debit_notes", did)
        if not n or n.get("kind") != "vendor_debit_note":
            raise StorageError("That debit note is not available.")
        return n

    @api_method
    def list_debit_notes(self):
        rows = []
        for n in self._all_dns():
            rows.append({"id": n["id"], "doc_no": n.get("doc_no") or "", "date": n.get("date") or "", "vendor": (n.get("vendor") or {}).get("name") or "",
                         "bill_no": n.get("bill_no") or "", "inv_no": n.get("inv_no") or "", "po_no": n.get("po_no") or "",
                         "so_no": n.get("so_no") or "", "reason": n.get("reason") or "", "taxable": n.get("taxable") or "0",
                         "total": n.get("total") or "0", "status": n.get("status") or "Draft",
                         "serials": sum(len(i.get("serials") or []) for i in n.get("items") or [])})
        rows.sort(key=lambda r: (r["date"], r["doc_no"]), reverse=True)
        return rows

    @api_method
    def debit_note_bills(self):
        """booked vendor bills a debit note can be raised against, with what is still receivable"""
        pay = {r["id"]: r for r in AP.payables(self._all_vbills(), self._all_vpays(), debits=self._ap_debits())}
        out = []
        for b in self._all_vbills():
            if b.get("status") not in ("Booked", "Disputed"):
                continue
            r = pay.get(b["id"]) or {}
            out.append({"id": b["id"], "doc_no": b.get("doc_no") or "", "vendor": (b.get("vendor") or {}).get("name") or "",
                        "inv_no": b.get("inv_no") or "", "inv_date": b.get("inv_date") or "", "po_no": b.get("po_no") or "",
                        "total": r.get("total") or "0", "balance": r.get("balance") or "0"})
        out.sort(key=lambda r: r["inv_date"], reverse=True)
        return out

    @api_method
    def new_debit_note(self, bill_id):
        b = self._store.get_doc(AP.BILL_FOLDER, bill_id)
        if not b or b.get("kind") != AP.KIND_BILL:
            raise StorageError("That vendor bill is not available.")
        if b.get("status") not in ("Booked", "Disputed"):
            raise StorageError("A debit note is raised against a booked vendor bill.")
        po = self._store.get_doc("purchase", b.get("po_id")) if b.get("po_id") else None
        items = []
        for it in (po or {}).get("items") or []:
            if it.get("type") == "section":
                continue
            items.append({"desc": it.get("desc") or "", "make": it.get("make") or "", "model": it.get("model") or "",
                          "hsn": it.get("hsn") or "", "unit": it.get("unit") or "Nos", "qty": "0", "rate": it.get("rate") or "0",
                          "gst_pct": it.get("gst_pct") or "18", "serials": [], "po_line": it.get("line_id") or ""})
        if not items:
            items = [{"desc": "", "qty": "1", "rate": "0", "gst_pct": "18", "unit": "Nos", "serials": []}]
        if not v44.D(b.get("gst")):
            items = [{**x, "gst_pct": "0"} for x in items]
        return {"kind": "vendor_debit_note", "status": "Draft", "date": date.today().isoformat(), "reason": "Goods returned",
                "bill_id": b["id"], "bill_no": b.get("doc_no") or "", "inv_no": b.get("inv_no") or "", "inv_date": b.get("inv_date") or "",
                "vendor": b.get("vendor") or {}, "po_id": b.get("po_id") or "", "po_no": b.get("po_no") or "",
                "so_id": b.get("so_id") or (po or {}).get("so_id") or "", "so_no": b.get("so_no") or (po or {}).get("so_no") or "",
                "entity_id": b.get("entity_id") or "", "items": items, "notes": ""}

    @api_method
    def get_debit_note(self, did):
        return self._dn_get(did)

    @api_method
    def save_debit_note(self, dn, expected_version=None):
        b = self._store.get_doc(AP.BILL_FOLDER, dn.get("bill_id")) if isinstance(dn, dict) and dn.get("bill_id") else None
        if b and not v44.D(b.get("gst")):                       # no GST was charged on the bill, so none can come back
            dn = {**dn, "items": [{**x, "gst_pct": "0"} if isinstance(x, dict) else x for x in dn.get("items") or []]}
        n = self._v44_err(v44.clean_dn, dn)
        old = self._store.get_doc("vendor_debit_notes", n["id"]) if n.get("id") else None
        if old and old.get("status") != "Draft":
            raise StorageError(f"This debit note is {old.get('status')}: it cannot be changed.")
        if not b or b.get("kind") != AP.KIND_BILL:
            raise StorageError("Choose the vendor bill this debit note is against.")
        for k in ("doc_no", "fy", "issued_by", "issued_at", "pdf"):
            n.pop(k, None)
            if old and old.get(k):
                n[k] = old[k]
        n.update({"kind": "vendor_debit_note", "status": "Draft", "vendor": b.get("vendor") or {}, "bill_no": b.get("doc_no") or "",
                  "inv_no": b.get("inv_no") or "", "inv_date": b.get("inv_date") or "", "po_id": b.get("po_id") or "",
                  "po_no": b.get("po_no") or "", "entity_id": b.get("entity_id") or n.get("entity_id") or "",
                  "so_id": b.get("so_id") or n.get("so_id") or "", "so_no": b.get("so_no") or n.get("so_no") or ""})
        return self._store.save_doc("vendor_debit_notes", n, expected_version, False, "debit note")

    @api_method
    def issue_debit_note(self, did):
        # "payables" first, then "issue", everywhere: the bill is not cancelled or paid meanwhile, and no serial number is returned twice
        with self._store.lock("payables"), self._store.lock("issue"):
            return self._issue_debit_note(did)

    def _issue_debit_note(self, did):
        n = self._dn_get(did)
        if n.get("status") != "Draft":
            raise StorageError(f"This debit note is already {n.get('status')}.")
        if v44.dn_total(n) <= 0:
            raise StorageError("Enter a quantity and rate on at least one line.")
        day_or_fail(n.get("date"), "the date of the debit note", n.get("inv_date"), "A debit note cannot be dated before the vendor's invoice.")
        pay = {r["id"]: r for r in AP.payables(self._all_vbills(), self._all_vpays(), debits=v44.debits_by_bill(self._all_dns(), did))}
        r = pay.get(n.get("bill_id"))
        if not r:
            raise StorageError("The vendor bill is no longer booked: a debit note needs a booked bill.")
        if v44.dn_total(n) > v44.D(r["total"]) - v44.D(r.get("debited")) + 1:
            raise StorageError(f"The debit note (₹ {v44.dn_total(n):,.2f}) exceeds the balance of the bill after earlier debit notes "
                               f"(₹ {v44.D(r['total']) - v44.D(r.get('debited')):,.2f}).")
        if v44.D(r.get("retention")) > 0 and v44.dn_total(n) > v44.D(r["balance"]):
            raise StorageError(f"Only ₹ {v44.D(r['balance']):,.2f} is payable on this bill now, because retention is held. Release the retention first, then issue the debit note.")
        if n.get("reason") == "Goods returned":
            issues = self._serial_check("debit_note", n, "debit note")
            if issues:
                raise StorageError("This debit note cannot be issued yet: " + " ".join(issues))
        self._store_guard("vendor_debit_notes", "save", n, n)    # a closed month refuses here, before a number is used
        if not n.get("doc_no"):                                  # a draft has no number, so a deleted draft leaves no gap
            n["doc_no"] = self._allocate("vendor_debit_note", n.get("entity_id"), n.get("date") or date.today().isoformat())
            n["fy"] = calc.financial_year(n.get("date") or date.today().isoformat())
        n["status"] = "Issued"
        n["issued_by"], n["issued_at"] = self._uname(), now_iso()
        saved = self._store.save_doc("vendor_debit_notes", n, n.get("version"), False, "debit note")
        if v44.D(r["balance"]) < v44.dn_total(n):
            saved["_note"] = ("The bill was already paid down to less than this debit note: the difference is recoverable from the "
                              "vendor (adjust it against the next bill, or claim a refund).")
        return saved

    @api_method
    def cancel_debit_note(self, did, reason=""):
        with self._store.lock("payables"), self._store.lock("issue"):
            return self._cancel_debit_note(did, reason)

    def _cancel_debit_note(self, did, reason):
        n = self._dn_get(did)
        if n.get("status") == "Draft":
            self._store.delete_doc("vendor_debit_notes", did)
            return {"deleted": True}
        if n.get("status") == "Cancelled":
            return n
        if not users.has(self._roles(), "cancel_issued"):
            raise StorageError("Cancelling an issued debit note needs the 'Cancel issued documents' right.")
        if len(str(reason or "").strip()) < 3:
            raise StorageError("Enter the reason for cancelling.")
        n["status"], n["cancel_reason"] = "Cancelled", str(reason).strip()[:300]
        n["cancelled_by"], n["cancelled_at"] = self._uname(), now_iso()
        return self._store.save_doc("vendor_debit_notes", n, n.get("version"), False, "debit note")

    @api_method
    def export_debit_note_pdf(self, did, open_after=True):
        n = self._dn_get(did)
        bill = self._store.get_doc(AP.BILL_FOLDER, n["bill_id"]) if n.get("bill_id") else None
        if bill:                                                 # the vendor's invoice, less earlier debit notes and this one
            n["_inv_total"] = AP.total(bill)
            n["_inv_debited"] = v44.debits_by_bill([x for x in self._all_dns() if n.get("status") == "Draft" or (x.get("issued_at") or "") < (n.get("issued_at") or "")], did).get(bill["id"], 0)
        out = self._v4_pdf("dn_pdf", n, "Debit Note", (n.get("vendor") or {}).get("name", ""),
                           lambda doc, ent, p, lg, sg: logipdf.debit_note(doc, ent, p, lg, sg))
        self._store.touch_doc("vendor_debit_notes", did, pdf=os.path.relpath(out, self._store.root))
        if open_after:
            open_with_os(out)
        return {"path": out}
