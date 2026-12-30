"""Apex API: Vendor bills and payments to vendors.
Part of class Api (main.py); moved from main.py in v5.2.2 without changes to behaviour."""
from api.base import (AP, D, Decimal, StorageError, gstin_or_fail, _b64decode, _storage, api_method, approvals, billing, calc, copy, date, day_or_fail,
    file_in, now_iso, open_with_os, orders, os, re, safe_filename, users, uuid)  # noqa: F401


class PayablesMixin:

    # ================================================================== v2.16 - payables (trade payables vendors)
    def _all_vbills(self):
        return [d for d in self._store.load_docs(AP.BILL_FOLDER, None)[0] if d.get("kind") == AP.KIND_BILL]

    def _all_grns(self):
        return [d for d in self._store.load_docs("grns", None)[0] if d.get("kind") == "goods_receipt"]

    def _all_vpays(self):
        return [d for d in self._store.load_docs(AP.PAY_FOLDER, None)[0] if d.get("kind") == AP.KIND_PAY]

    def _all_pos(self):
        return [d for d in self._store.load_docs("purchase", None)[0] if d.get("kind") == "vendor_po"]

    def _ap_days(self):
        return int(self._app_settings().get("ap_credit_days", 30) or 30)

    def _vbill_row(self, b, pay=None):
        t = b.get("totals") or {}
        r = {"id": b["id"], "doc_no": b.get("doc_no") or "", "inv_no": b.get("inv_no") or "", "inv_date": b.get("inv_date") or "",
             "date": b.get("date") or "", "vendor": (b.get("vendor") or {}).get("name") or "", "po_no": b.get("po_no") or "",
             "po_id": b.get("po_id") or "", "so_no": b.get("so_no") or "", "so_id": b.get("so_id") or "",
             "taxable": t.get("taxable") or "0", "gst": t.get("total_tax") or "0", "total": t.get("grand_total") or "0",
             "status": b.get("status") or "Draft", "approval": (b.get("approval") or {}).get("state") or "none",
             "due_date": b.get("due_date") or "", "entity_id": b.get("entity_id") or "",
             "tally_no": (b.get("tally") or {}).get("voucher_no") or "", "status_by": b.get("status_by") or "",
             "status_at": b.get("status_at") or "", "files": len(b.get("files") or []),
             "duplicate_no": bool(b.get("_duplicate_no")), "conflict_copy": bool(b.get("_conflict_copy"))}
        if pay:
            r.update({k: pay[k] for k in ("paid", "tds", "balance", "days_overdue", "pay_status")})
        else:
            r.update({"paid": "0", "tds": "0", "balance": "0", "days_overdue": 0,
                      "pay_status": "Cancelled" if r["status"] == "Cancelled" else "Not booked"})
        return r

    @api_method
    def list_vendor_bills(self):
        docs, issues = self._store.load_docs(AP.BILL_FOLDER, "doc_no", "vendor bill")
        docs = [d for d in docs if d.get("kind") == AP.KIND_BILL]
        pay = {r["id"]: r for r in AP.payables(docs, self._all_vpays(), debits=self._ap_debits())}
        rows = [self._vbill_row(d, pay.get(d["id"])) for d in docs]
        rows.sort(key=lambda r: (r["date"], r["doc_no"]), reverse=True)
        return {"rows": rows, "issues": issues, "summary": {k: v for k, v in AP.summary(docs, self._all_vpays(), debits=self._ap_debits()).items() if k != "rows"}}

    @api_method
    def payables_summary(self):
        res = AP.summary(self._all_vbills(), self._all_vpays(), debits=self._ap_debits())
        res["rows"] = sorted([r for r in res["rows"] if D(r["balance"]) > 0 and r["pay_status"] != "Paid"], key=lambda r: (r["due_date"] or "9999"))[:50]
        return res

    @api_method
    def pos_for_vendor_bill(self, bill_id=None):
        """vendor POs a bill can be booked against: issued or later, not cancelled, with what is left to bill"""
        bills = self._all_vbills()
        out = []
        for p in self._all_pos():
            if p.get("status") in ("Draft", "Cancelled", None, ""):
                continue
            left, used = AP.po_left(p, bills, bill_id)
            t = p.get("totals") or {}
            out.append({"id": p["id"], "doc_no": p.get("doc_no") or "", "vendor": (p.get("vendor") or {}).get("name") or "",
                        "gstin": (p.get("vendor") or {}).get("gstin") or "", "status": p.get("status") or "",
                        "date": p.get("date") or "", "taxable": t.get("taxable") or "0", "tax": t.get("total_tax") or "0",
                        "left": str(left), "billed": str(used), "work_type": p.get("work_type") or "", "retention_pct": p.get("retention_pct") or "", "so_no": p.get("so_no") or "",
                        "credit_days": AP.credit_days(p.get("payment_terms"), self._ap_days()),
                        "payment_terms": p.get("payment_terms") or "", "entity_id": p.get("entity_id") or ""})
        out.sort(key=lambda r: (r["vendor"].lower(), r["doc_no"]))
        return out

    def _blank_vbill(self, eid=""):
        ents = self._entities()
        return {"id": None, "kind": AP.KIND_BILL, "doc_no": "", "status": "Draft", "entity_id": eid or (ents[0]["id"] if ents else ""),
                "date": date.today().isoformat(), "vendor": {"name": "", "gstin": ""}, "inv_no": "", "inv_date": "",
                "po_id": "", "po_no": "", "so_id": "", "so_no": "", "taxable": "", "gst": "", "round_off": "0",
                "credit_days": "", "due_date": "", "notes": "", "files": [], "tally": {"voucher_no": "", "date": ""},
                "version": 0}

    def _vbill_context(self, b):
        po = self._store.get_doc("purchase", b["po_id"]) if b.get("po_id") else None
        bills = self._all_vbills()
        b["_match"] = AP.match(b, po, bills, self._appr().get("appr_vbill_tol_pct", 1), self._all_grns())
        if po:
            left, used = AP.po_left(po, bills, b.get("id"))
            if po.get("work_type"):
                b["_work"] = {"type": po["work_type"], "measured": str(AP.received_value(po, self._all_grns())[0]), "held": str(orders.r2(AP.held(b)))}
            b["_po"] = {"doc_no": po.get("doc_no") or "", "status": po.get("status") or "", "taxable": (po.get("totals") or {}).get("taxable") or "0",
                        "left": str(left), "billed": str(used), "payment_terms": po.get("payment_terms") or ""}
        pay = next((r for r in AP.payables([b], self._all_vpays(), debits=self._ap_debits()) if r["id"] == b.get("id")), None)
        b["_pay"] = pay
        b["_payments"] = [{"id": p["id"], "doc_no": p.get("doc_no") or "", "date": p.get("date") or "", "status": p.get("status"),
                           "amount": a.get("amount") or "0", "tds": a.get("tds") or "0"}
                          for p in self._all_vpays() for a in p.get("allocations") or [] if a.get("bill_id") == b.get("id")]
        self._link_master(b, "vendor", b.get("status") == "Draft")
        return b

    @api_method
    def new_vendor_bill(self, po_id=None):
        b = self._blank_vbill()
        if po_id:
            po = self._store.get_doc("purchase", po_id)
            if not po:
                raise StorageError("Vendor PO not found.")
            bills = self._all_vbills()
            left, used = AP.po_left(po, bills)
            if po.get("work_type"):                              # a subcontractor bills what was measured and is not billed yet
                left = min(left, AP.received_value(po, self._all_grns())[0] - used)
                b["retention_pct"] = po.get("retention_pct") or "0"
            t = po.get("totals") or {}
            ratio = D(t.get("total_tax")) / D(t.get("taxable")) if D(t.get("taxable")) else Decimal(0)
            b.update({"po_id": po["id"], "po_no": po.get("doc_no") or "", "so_id": po.get("so_id") or "", "so_no": po.get("so_no") or "",
                      "vendor": copy.deepcopy(po.get("vendor") or {"name": ""}), "entity_id": po.get("entity_id") or b["entity_id"],
                      "taxable": str(max(left, Decimal(0))), "gst": str(orders.r2(max(left, Decimal(0)) * ratio)),
                      "credit_days": str(AP.credit_days(po.get("payment_terms"), self._ap_days()))})
        return self._vbill_context(b)

    @api_method
    def get_vendor_bill(self, did):
        b = self._store.get_doc(AP.BILL_FOLDER, did)
        if not b:
            raise StorageError("Vendor bill not found.")
        return self._vbill_context(b)

    def _vbill_normalise(self, b, bills):
        b["kind"] = AP.KIND_BILL
        v = b.get("vendor") or {}
        b["vendor"] = {**v, "name": (v.get("name") or "").strip(), "gstin": (v.get("gstin") or "").strip().upper()}
        b["inv_no"] = (b.get("inv_no") or "").strip()
        if not b["vendor"]["name"]:
            raise StorageError("Enter the vendor.")
        gstin_or_fail(b["vendor"], "Vendor")
        for k in ("taxable", "gst", "round_off"):
            if str(b.get(k) or "").strip() and not re.fullmatch(r"-?[\d,]*\.?\d*", str(b[k]).strip()):
                raise StorageError("Amounts must be numbers.")
            b[k] = str(orders.r2(D(str(b.get(k) or "0").replace(",", ""))))
        if D(b["taxable"]) < 0 or D(b["gst"]) < 0:
            raise StorageError("Amounts cannot be negative. For a vendor's credit note, reduce the bill or cancel it.")
        if abs(D(b["round_off"])) > 1:
            raise StorageError("Round off is at most ₹ 1 either way.")
        po = None
        if b.get("po_id"):
            po = self._store.get_doc("purchase", b["po_id"])
            if (not po or po.get("status") in ("Cancelled",)) and b.get("status") not in ("Booked", "Disputed"):      # only the notes of a booked bill change
                raise StorageError("The vendor PO is cancelled or missing: choose another PO, or none.")
            if po:
                b.update({"po_no": po.get("doc_no") or "", "so_id": po.get("so_id") or "", "so_no": po.get("so_no") or "",
                          "entity_id": po.get("entity_id") or b.get("entity_id")})
            if po and not str(b.get("credit_days") or "").strip():
                b["credit_days"] = str(AP.credit_days(po.get("payment_terms"), self._ap_days()))
        else:
            b.update({"po_no": "", "so_id": "", "so_no": ""})
        cd = str(b.get("credit_days") or "").strip()
        if cd and not cd.isdigit():
            raise StorageError("Credit days must be a whole number.")
        b["credit_days"] = cd or str(self._ap_days())
        b["due_date"] = AP.due_date(b.get("inv_date") or b.get("date"), b["credit_days"])
        if b["inv_no"]:
            dup = next((x for x in bills if x.get("id") != b.get("id") and x.get("status") != "Cancelled" and
                        (x.get("inv_no") or "").strip().lower() == b["inv_no"].lower() and
                        ((x.get("vendor") or {}).get("name") or "").strip().lower() == b["vendor"]["name"].lower()), None)
            if dup:
                raise StorageError(f"{b['vendor']['name']} invoice {b['inv_no']} is already entered as {dup.get('doc_no') or 'a draft'}. "
                                   "A bill is booked once.")
        self._keep_retention(b, po)
        tot = AP.total(b)
        b["totals"] = {"taxable": b["taxable"], "total_tax": b["gst"], "round_off": b["round_off"], "grand_total": str(orders.r2(tot))}
        t = b.get("tally") or {}
        b["tally"] = {"voucher_no": (t.get("voucher_no") or "").strip(), "date": t.get("date") or ""}
        b["fy"] = calc.financial_year(b.get("date") or date.today().isoformat())
        return po

    def _keep_retention(self, b, po):
        """Retention of a subcontractor's bill: the amount typed, or the percentage of the work order on the value without GST. A bill for material has none."""
        if not po or not po.get("work_type"):
            for k in ("retention", "retention_pct", "retention_releases", "ra_no"):
                b.pop(k, None)
            return
        if b.get("status") != "Draft":                          # booked: only the release steps change its retention
            return
        b.pop("retention_releases", None)
        typed = str(b.get("retention") or "").replace(",", "").strip()
        if typed and not re.fullmatch(r"\d*\.?\d*", typed):
            raise StorageError("Retention must be a number.")
        b["retention_pct"] = str(po.get("retention_pct") or "0")
        b["retention"] = str(orders.r2(D(typed) if typed else D(b["taxable"]) * D(b["retention_pct"]) / 100))
        if D(b["retention"]) > D(b["taxable"]):
            raise StorageError("Retention cannot exceed the taxable value of the bill.")
        b["ra_no"] = self._next_ra(b)

    def _next_ra(self, b):
        """The RA bills of a work order are numbered in the order they are booked."""
        return 1 + max((int(D(x.get("ra_no"))) for x in self._all_vbills() if x.get("po_id") == b.get("po_id") and x.get("id") != b.get("id") and x.get("status") in AP.BOOKED), default=0)

    @api_method
    def release_retention(self, did, amount, when, note=""):
        """Releases retention of a subcontractor's booked bill, in full or in part. From then it is payable like the rest of the bill."""
        with self._store.lock("payables"):
            b = self._store.get_doc(AP.BILL_FOLDER, did)
            if not b or b.get("status") != "Booked":
                raise StorageError("Retention is released on a booked bill.")
            amt, kept = orders.r2(D(amount)), orders.r2(AP.held(b))
            if amt <= 0 or amt > kept:
                raise StorageError(f"Enter an amount up to the retention held, \u20b9 {calc.fmt_inr(kept)}.")
            when = day_or_fail(when, "the date of release", b.get("inv_date"), "Retention cannot be released before the date of the bill.")
            lock = self._period_lock()
            if lock and when <= lock:
                raise StorageError("That month is closed. Use a later date.")
            row = {"date": when, "amount": str(amt), "note": str(note or "").strip()[:300], "by": self._uname(), "at": now_iso()}
            return self._vbill_context(self._store.touch_doc(AP.BILL_FOLDER, did, retention_releases=[*(b.get("retention_releases") or []), row]))

    @api_method
    def cancel_retention_release(self, did):
        """Takes back the last release, while it is not paid."""
        with self._store.lock("payables"):
            b = self._store.get_doc(AP.BILL_FOLDER, did)
            gone = (b or {}).get("retention_releases") or []
            if not gone or b.get("status") != "Booked":
                raise StorageError("No retention release to cancel on this bill.")
            lock = self._period_lock()
            if lock and str(gone[-1].get("date") or "") <= lock:
                raise StorageError("This release is dated in a month that is closed. Ask the Owner to reopen the month.")
            row = next(r for r in AP.payables([b], self._all_vpays(), debits=self._ap_debits()) if r["id"] == did)
            if D(row["balance"]) < D(gone[-1]["amount"]):
                raise StorageError("This release is paid already. Cancel the payment first.")
            return self._vbill_context(self._store.touch_doc(AP.BILL_FOLDER, did, retention_releases=gone[:-1]))

    @api_method
    def save_vendor_bill(self, b, expected_version=None):
        s = self._store
        b = self._clean_bill(copy.deepcopy(b))
        old = s.get_doc(AP.BILL_FOLDER, b["id"]) if b.get("id") else None
        b["status"] = (old or {}).get("status") or "Draft"          # status changes only through set_vbill_status
        bills = self._all_vbills()
        if old and old.get("status") in ("Booked", "Disputed", "Cancelled"):
            keep = {k: old.get(k) for k in ("vendor", "inv_no", "inv_date", "po_id", "taxable", "gst", "round_off", "credit_days",
                                           "date", "entity_id", "cost_account", "sline", "retention", "retention_pct", "retention_releases", "ra_no")}

            def same(k, v, n):
                if k == "retention_releases":     # only its own steps change it
                    return True
                if k in ("taxable", "gst", "round_off", "retention", "retention_pct"):
                    return D(v) == D(n)
                if k == "vendor":                 # the name and GSTIN; the link to the vendor list may be added on reading
                    return [((v or {}).get(f) or "").strip().lower() for f in ("name", "gstin")] == \
                        [((n or {}).get(f) or "").strip().lower() for f in ("name", "gstin")]
                return str(v or "").strip() == str(n or "").strip()
            changed = [k for k, v in keep.items() if not same(k, v, b.get(k))]
            if old.get("status") == "Cancelled":
                raise StorageError("This vendor bill is cancelled.")
            if changed:
                raise StorageError("A booked bill's vendor, invoice, account head and amounts cannot be changed. You can change the "
                                   "notes. If the bill is incorrect, cancel it and book it again.")
            b.update(keep)
        po = self._vbill_normalise(b, bills)
        if po and not b.get("so_no"):
            b["so_no"] = po.get("so_no") or ""
        self._stamp_project(b, old)
        self._pre_save("vendor_bill", b, old, {"mismatch": AP.match(b, po, bills, self._appr().get("appr_vbill_tol_pct", 1), self._all_grns())})
        self._store_guard(AP.BILL_FOLDER, "save", b, old)        # a closed month refuses here, before a number is used
        if not b.get("doc_no"):
            b["doc_no"] = self._allocate("vendor_bill", b.get("entity_id"), b.get("date") or date.today().isoformat())
        saved = s.save_doc(AP.BILL_FOLDER, b, expected_version, False, "vendor bill")
        return self._vbill_context(saved)

    @api_method
    def set_vbill_status(self, did, status, note=""):
        with self._store.lock("payables"):                       # one at a time with the payments, so nothing is paid on a bill that is being cancelled
            return self._set_vbill_status(did, status, note)

    def _set_vbill_status(self, did, status, note):
        s = self._store
        b = s.get_doc(AP.BILL_FOLDER, did)
        if not b:
            raise StorageError("Vendor bill not found.")
        old = copy.deepcopy(b)
        note = (note or "").strip()
        if status == old.get("status"):
            return self._vbill_context(b)
        b["status"] = status
        bills = self._all_vbills()
        if status == "Booked":
            miss = [w for w, ok in (("the vendor's invoice number", b.get("inv_no")), ("the invoice date", b.get("inv_date")),
                                    ("the taxable value", D(b.get("taxable")) > 0)) if not ok]
            if miss:
                raise StorageError("To book the bill, enter " + ", ".join(miss) + ", and save.")
            if old.get("status") == "Draft":
                day_or_fail(b["inv_date"], "the invoice date")
            po = self._vbill_normalise(b, bills)
            self._pre_save("vendor_bill", b, old, {"mismatch": AP.match(b, po, bills, self._appr().get("appr_vbill_tol_pct", 1), self._all_grns())})
            if not approvals.is_clear(b):
                raise StorageError(approvals.blocked_msg("vendor_bill", b, "book it"))
            b["booked_on"] = b.get("booked_on") or date.today().isoformat()
            if old.get("status") == "Draft" and po and po.get("work_type"):
                b["ra_no"] = self._next_ra(b)
        else:
            msg = approvals.check_move("vendor_bill", old.get("status"), status, users.has(self._roles(), "reopen"))
            if msg:
                raise StorageError(msg)
            if status == "Disputed" and len(note) < 3:
                raise StorageError("Enter the reason for the dispute (for example: short supply, rate difference, incorrect GSTIN).")
            if status == "Cancelled":
                if old.get("status") in ("Booked", "Disputed") and not users.has(self._roles(), "cancel_issued"):
                    raise StorageError("Cancelling a booked bill needs the Cancel right (Owner, Admin or Accountant).")
                paid = [p.get("doc_no") for p in self._all_vpays() if p.get("status") == "Paid" and
                        any(a.get("bill_id") == did for a in p.get("allocations") or [])]
                if paid:
                    raise StorageError("Payments " + ", ".join(paid) + " are set against this bill. Cancel them first.")
                if b.get("retention_releases"):
                    raise StorageError("Retention of this bill has been released. Cancel the release first.")
                notes = [n.get("doc_no") for n in s.load_docs("vendor_debit_notes", None)[0] if n.get("status") == "Issued" and n.get("bill_id") == did]
                if notes:
                    raise StorageError("Debit note " + ", ".join(notes) + " is issued against this bill. Cancel it first.")
                if old.get("status") != "Draft" and len(note) < 3:
                    raise StorageError("Enter the reason for cancelling.")
        s._status_hist(old, b, note)
        saved = s.save_doc(AP.BILL_FOLDER, b, old.get("version"), False, "vendor bill")
        users.audit(s, self._me, "set_vbill_status", "vbill", f"{saved.get('doc_no')} {status}")
        return self._vbill_context(saved)

    @api_method
    def delete_vendor_bill(self, did):
        b = self._store.get_doc(AP.BILL_FOLDER, did)
        if not b:
            return True
        if b.get("status") != "Draft":
            raise StorageError("Only a draft can be deleted. Cancel a booked bill instead (its number stays used).")
        self._store.delete_doc(AP.BILL_FOLDER, did)
        return True

    @api_method
    def attach_vbill_file(self, did, filename, b64):
        b = self._store.get_doc(AP.BILL_FOLDER, did)
        if not b:
            raise StorageError("Save the bill first, then attach the vendor's invoice.")
        raw = _b64decode(b64.split(",")[-1])
        if len(raw) > 40 * 1024 * 1024:
            raise StorageError("File is larger than 40 MB.")
        folder = self._store.p("vbill_files", _storage.folder_name(b.get("doc_no") or did))
        os.makedirs(folder, exist_ok=True)
        base, ext = self._file_kind(filename or "invoice")
        base = safe_filename(f"Vendor invoice {b.get('inv_no') or ''} - {(b.get('vendor') or {}).get('name') or base}", 70)
        name, n = base + ext.lower(), 1
        while os.path.exists(os.path.join(folder, name)):
            n += 1
            name = f"{base} ({n}){ext.lower()}"
        tmp = os.path.join(folder, f".~{uuid.uuid4().hex[:6]}")
        with open(tmp, "wb") as f:
            f.write(raw)
        os.replace(tmp, os.path.join(folder, name))
        files = list(b.get("files") or []) + [{"name": name, "label": filename, "size": len(raw), "added_by": self._uname(),
                                               "added_at": now_iso()}]
        self._store.touch_doc(AP.BILL_FOLDER, did, files=files)
        return files

    @api_method
    def open_vbill_file(self, did, name):
        b = self._store.get_doc(AP.BILL_FOLDER, did) or {}
        p = file_in(self._store.p("vbill_files", _storage.folder_name(b.get("doc_no") or did)), name)
        if not p:
            raise StorageError("File not found on the main PC.")
        open_with_os(p)
        return True

    # ---------------- payments to vendors
    def _blank_vpay(self):
        ents = self._entities()
        return {"id": None, "kind": AP.KIND_PAY, "doc_no": "", "status": "Draft", "entity_id": ents[0]["id"] if ents else "",
                "date": date.today().isoformat(), "vendor": {"name": ""}, "amount": "", "mode": AP.PAY_MODES[0], "ref": "",
                "bank": "", "notes": "", "allocations": [], "tally": {"voucher_no": "", "date": ""}, "version": 0}

    def _vpay_context(self, p):
        p["_open"] = AP.open_bills((p.get("vendor") or {}).get("name"), self._all_vbills(), self._all_vpays(), p.get("id"), debits=self._ap_debits())
        held = {a.get("bill_id") for a in p.get("allocations") or []}
        if held:                         # bills this payment already settles stay listed even when now fully paid
            have = {r["id"] for r in p["_open"]}
            extra = [r for r in AP.payables(self._all_vbills(), self._all_vpays(), None, p.get("id"), self._ap_debits()) if r["id"] in held and r["id"] not in have]
            p["_open"] += extra
        p["_advance_left"] = str(AP.advance_left(p, self._all_vbills()))
        self._link_master(p, "vendor", p.get("status") == "Draft")
        return p

    @api_method
    def new_vendor_payment(self, vendor="", bill_id=None):
        p = self._blank_vpay()
        if bill_id:
            b = self._store.get_doc(AP.BILL_FOLDER, bill_id)
            if b:
                vendor = (b.get("vendor") or {}).get("name") or vendor
                p["entity_id"] = b.get("entity_id") or p["entity_id"]
        p["vendor"] = {"name": vendor or ""}
        p = self._vpay_context(p)
        if bill_id:
            r = next((x for x in p["_open"] if x["id"] == bill_id), None)
            if r:
                p["allocations"] = [{"bill_id": bill_id, "amount": r["balance"], "tds": "0"}]
                p["amount"] = r["balance"]
        return p

    @api_method
    def get_vendor_payment(self, did):
        p = self._store.get_doc(AP.PAY_FOLDER, did)
        if not p:
            raise StorageError("Payment not found.")
        return self._vpay_context(p)

    @api_method
    def vendor_open_bills(self, vendor, pay_id=None):
        return AP.open_bills(vendor, self._all_vbills(), self._all_vpays(), pay_id, debits=self._ap_debits())

    def _vpay_normalise(self, p):
        p["kind"] = AP.KIND_PAY
        p["vendor"] = {**(p.get("vendor") or {}), "name": ((p.get("vendor") or {}).get("name") or "").strip()}
        if not p["vendor"]["name"]:
            raise StorageError("Enter the vendor paid.")
        amt = D(str(p.get("amount") or "0").replace(",", ""))
        if amt <= 0:
            raise StorageError("Enter the amount paid.")
        p["amount"] = str(orders.r2(amt))
        if p.get("mode") not in AP.PAY_MODES:
            p["mode"] = AP.PAY_MODES[-1]
        open_ = {r["id"]: r for r in AP.payables(self._all_vbills(), self._all_vpays(), None, p.get("id"), self._ap_debits())}
        allocs, set_ = [], {}
        for a in p.get("allocations") or []:
            am, td = D(str(a.get("amount") or "0").replace(",", "")), D(str(a.get("tds") or "0").replace(",", ""))
            if am < 0 or td < 0:
                raise StorageError("Amounts against bills cannot be negative.")
            if am <= 0 and td <= 0:
                continue
            r = open_.get(a.get("bill_id"))
            if not r or not AP.same_party(r["vendor"], p["vendor"]["name"]):
                raise StorageError("A bill in the list is not an open bill of this vendor any more. Refresh the list.")
            if r["pay_status"] == "Disputed":
                raise StorageError(f"{r['doc_no']} is disputed: settle the dispute before paying it.")
            set_[r["id"]] = set_.get(r["id"], Decimal(0)) + am + td      # the same bill may be there twice
            if set_[r["id"]] > D(r["balance"]):
                raise StorageError(f"{r['doc_no']}: only ₹ {calc.fmt_inr(r['balance'])} is due.")
            allocs.append({"bill_id": r["id"], "doc_no": r["doc_no"], "inv_no": r["inv_no"],
                           "amount": str(orders.r2(am)), "tds": str(orders.r2(td))})
        if sum((D(a["amount"]) for a in allocs), Decimal(0)) > orders.r2(amt):
            raise StorageError("More is set against bills than was paid.")
        p["allocations"] = allocs
        self._vpay_tally(p)
        p["fy"] = calc.financial_year(p.get("date") or date.today().isoformat())

    @staticmethod
    def _vpay_tally(p):
        t = p.get("tally") or {}
        p["tally"] = {"voucher_no": (t.get("voucher_no") or "").strip(), "date": t.get("date") or ""}

    @api_method
    def save_vendor_payment(self, p, expected_version=None):
        s = self._store
        p = self._clean_bill(copy.deepcopy(p))
        old = s.get_doc(AP.PAY_FOLDER, p["id"]) if p.get("id") else None
        p["status"] = (old or {}).get("status") or "Draft"
        if old and old.get("status") == "Cancelled":
            raise StorageError("This payment is cancelled.")
        if old and old.get("status") == "Paid":
            keep = {k: old.get(k) for k in ("kind", "fy", "vendor", "amount", "allocations", "date", "mode", "entity_id")}
            p.update(keep)               # a paid payment keeps its money, whatever became of the bills since; only reference, Tally entry and notes change
            self._vpay_tally(p)
        else:
            self._vpay_normalise(p)
        self._pre_save("vendor_payment", p, old)
        self._store_guard(AP.PAY_FOLDER, "save", p, old)         # a closed month refuses here, before a number is used
        if not p.get("doc_no"):
            p["doc_no"] = self._allocate("vendor_payment", p.get("entity_id"), p.get("date") or date.today().isoformat())
        saved = s.save_doc(AP.PAY_FOLDER, p, expected_version, False, "payment")
        return self._vpay_context(saved)

    @api_method
    def set_vpay_status(self, did, status, note=""):
        with self._store.lock("payables"):                       # one at a time, so a bill is never paid twice
            return self._set_vpay_status(did, status, note)

    def _set_vpay_status(self, did, status, note):
        s = self._store
        p = s.get_doc(AP.PAY_FOLDER, did)
        if not p:
            raise StorageError("Payment not found.")
        old = copy.deepcopy(p)
        note = (note or "").strip()
        if status == old.get("status"):
            return self._vpay_context(p)
        msg = approvals.check_move("vendor_payment", old.get("status"), status)
        if msg:
            raise StorageError(msg)
        p["status"] = status
        if status == "Paid":
            self._vpay_normalise(p)
            day_or_fail(p.get("date"), "the date of the payment")
            self._pre_save("vendor_payment", p, old)
            if not approvals.is_clear(p):
                raise StorageError(approvals.blocked_msg("vendor_payment", p, "mark it Paid"))
            if not (p.get("ref") or "").strip() and p.get("mode") != "Cash":
                raise StorageError("Enter the UTR / cheque number before marking it Paid.")
            p["paid_on"] = date.today().isoformat()
        if status == "Cancelled":
            if old.get("status") == "Paid" and not users.has(self._roles(), "cancel_issued"):
                raise StorageError("Cancelling a paid payment needs the Cancel right (Owner, Admin or Accountant).")
            if old.get("status") == "Paid" and len(note) < 3:
                raise StorageError("Enter the reason for cancelling (for example: payment returned by the bank).")
        s._status_hist(old, p, note)
        saved = s.save_doc(AP.PAY_FOLDER, p, old.get("version"), False, "payment")
        users.audit(s, self._me, "set_vpay_status", "vpay", f"{saved.get('doc_no')} {status}")
        return self._vpay_context(saved)

    @api_method
    def delete_vendor_payment(self, did):
        p = self._store.get_doc(AP.PAY_FOLDER, did)
        if not p:
            return True
        if p.get("status") != "Draft":
            raise StorageError("Only a draft can be deleted. Cancel a paid payment instead (its number stays used).")
        self._store.delete_doc(AP.PAY_FOLDER, did)
        return True

    @api_method
    def list_vendor_payments(self):
        docs, issues = self._store.load_docs(AP.PAY_FOLDER, "doc_no", "payment")
        rows, bills_ = [], self._all_vbills()
        for p in docs:
            if p.get("kind") != AP.KIND_PAY:
                continue
            al = p.get("allocations") or []
            rows.append({"id": p["id"], "doc_no": p.get("doc_no") or "", "date": p.get("date") or "", "status": p.get("status") or "Draft",
                         "vendor": (p.get("vendor") or {}).get("name") or "", "amount": p.get("amount") or "0",
                         "tds": str(sum((D(a.get("tds")) for a in al), Decimal(0))), "mode": p.get("mode") or "",
                         "ref": p.get("ref") or "", "against": ", ".join(a.get("doc_no") or "" for a in al),
                         "advance": str(max(AP.advance_left(p, bills_), Decimal(0))), "entity_id": p.get("entity_id") or "",
                         "approval": (p.get("approval") or {}).get("state") or "none",
                         "tally_no": (p.get("tally") or {}).get("voucher_no") or "", "status_by": p.get("status_by") or "",
                         "status_at": p.get("status_at") or "", "duplicate_no": bool(p.get("_duplicate_no"))})
        rows.sort(key=lambda r: (r["date"], r["doc_no"]), reverse=True)
        return {"rows": rows, "issues": issues}
