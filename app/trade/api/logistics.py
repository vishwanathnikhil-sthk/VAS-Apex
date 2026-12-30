"""Apex API: Delivery challans, goods received, PDF copies, follow-ups, customer view.
Part of class Api (main.py); moved from main.py in v5.2.2 without changes to behaviour."""
import copy
import hashlib
import json

from api.base import (ConflictError, D, Decimal, StorageError, gstin_or_fail, _full_path, _valid_date, api_method, atomic_write_json, billing,
    calc, csvsafe, date, datetime, day_or_fail, fy_folder, local_config_dir, log_error, logipdf, logistics, masters, measurement, now_iso,
    open_with_os, orders, os, purchase, re, read_json, reports, safe_filename, users, uuid, v43, v4extra, zipfile)  # noqa: F401
from core import payables as AP


class LogisticsMixin:

    # ================================================================== v4.0
    # ---------------- delivery challans (Sales > Sales Orders > Delivery Challans)
    def _dc_list_all(self):
        return [d for d in self._store.load_docs("dcs", None)[0] if d.get("kind") == "delivery_challan"]

    def _dc_others(self, so_id, exclude=None):
        return [d for d in self._dc_list_all() if so_id and d.get("so_id") == so_id and d.get("id") != exclude]

    @api_method
    def list_dcs(self):
        rows = []
        for d in self._dc_list_all():
            rows.append({"id": d["id"], "doc_no": d.get("doc_no") or "", "date": d.get("date") or "",
                         "status": d.get("status") or "Draft", "so_no": d.get("so_no") or "", "so_id": d.get("so_id") or "",
                         "customer": (d.get("customer") or {}).get("name") or "", "purpose": d.get("purpose") or "Supply",
                         "vehicle_no": d.get("vehicle_no") or "", "total_qty": d.get("total_qty") or "0",
                         "total_value": d.get("total_value") or "0", "entity_id": d.get("entity_id") or "",
                         "received_by": d.get("received_by") or "", "updated_at": d.get("updated_at") or ""})
        rows.sort(key=lambda r: (r["date"], r["doc_no"]), reverse=True)
        return rows

    @api_method
    def new_dc(self, so_id=""):
        if so_id:
            o = self._must(self._store.get_doc("orders", so_id), "sales order")
            return logistics.dc_from_order(o, self._entity(o.get("entity_id")), self._dc_others(so_id))
        return logistics.blank_dc(self._entity(None))

    @api_method
    def get_dc(self, did):
        return self._must(self._store.get_doc("dcs", did), "delivery challan")

    @api_method
    def dc_lines(self, so_id, did=""):
        o = self._must(self._store.get_doc("orders", so_id), "sales order")
        return logistics.order_lines_for_dc(o, self._dc_others(so_id), exclude_id=did or None)

    @api_method
    def save_dc(self, d, expected_version=None):
        d = logistics.clean_dc(dict(d))
        d["kind"] = "delivery_challan"
        disk = self._store.get_doc("dcs", d["id"]) if d.get("id") else None
        for k in ("status", "doc_no", "fy", "issued_on", "received_by", "received_on", "cancel_reason", "pdf"):      # moved on by its own steps only
            d.pop(k, None)
            if disk and disk.get(k):
                d[k] = disk[k]
        d.setdefault("status", "Draft")
        if disk and (disk.get("status") or "Draft") != "Draft":
            for k in ("status", "status_history", "doc_no", "items", "so_id", "so_no", "customer", "entity_id", "date", "purpose", "project_id"):      # sent: only the transport details change
                if k in disk:
                    d[k] = disk[k]
                else:
                    d.pop(k, None)
            d = logistics.clean_dc(d)
        if not str(d["customer"].get("name") or "").strip():
            raise StorageError("Enter the customer before saving the challan.")
        gstin_or_fail(d.get("customer"), "Customer")
        if d.get("so_id"):
            o = self._store.get_doc("orders", d["so_id"])
            if o:
                d["entity_id"] = o.get("entity_id") or d.get("entity_id")
                d["so_no"] = o.get("doc_no") or d.get("so_no")
        if not d.get("entity_id"):
            d["entity_id"] = self._entity(None).get("id")
        if d.get("id") and not disk and expected_version:        # refused here, before a number is used
            raise ConflictError("This delivery challan was deleted by another user after you opened it. Copy the required details into a new one.", other={})
        self._store_guard("dcs", "save", d, disk)
        if not d.get("doc_no"):
            d["doc_no"] = self._allocate("delivery_challan", d.get("entity_id"), d.get("date") or date.today().isoformat())
            d["fy"] = calc.financial_year(d.get("date") or date.today().isoformat())
        return self._store.save_doc("dcs", d, expected_version, False, "delivery challan")

    @api_method
    def set_dc_status(self, did, status, info=None):
        with self._store.lock("delivery"):                       # one at a time, so two challans cannot send the same material
            return self._dc_status(did, status, info)

    def _dc_status(self, did, status, info):
        d = self._must(self._store.get_doc("dcs", did), "delivery challan")
        cur = d.get("status") or "Draft"
        moves = {"Draft": {"Issued", "Cancelled"}, "Issued": {"Delivered", "Cancelled"}, "Delivered": {"Issued"}}
        if status not in moves.get(cur, set()):
            raise StorageError(f"A challan that is {cur} cannot be marked {status}.")
        info = info if isinstance(info, dict) else {}
        if status == "Issued" and cur == "Draft":
            o = self._store.get_doc("orders", d["so_id"]) if d.get("so_id") else None
            issues = logistics.dc_checks(d, o, self._dc_others(d.get("so_id"), did))
            blk = v43.eway_block(d, self._statutory())             # v4.2 (C4 P9)
            if blk:
                issues.append(blk)
            issues += self._serial_check("dc", d, "challan")                  # v4.4
            if issues:
                raise StorageError("This challan cannot be issued yet: " + " ".join(issues))
            d["issued_on"] = date.today().isoformat()
        if status == "Delivered":
            d["received_by"] = str(info.get("received_by") or "").strip()[:120]
            d["received_on"] = day_or_fail(info.get("received_on") or date.today().isoformat(), "the date of delivery", d.get("date"), "The material cannot be delivered before the date of the challan.")
            if not d["received_by"]:
                raise StorageError("Enter who received the material.")
        if status == "Cancelled":
            d["cancel_reason"] = str(info.get("reason") or "").strip()[:300]
            if cur != "Draft":
                self._may_cancel(d["cancel_reason"], "challan")
                self._not_inspected(did)
        d["status"] = status
        return self._store.save_doc("dcs", d, None, True, "delivery challan")

    def _not_inspected(self, did):
        """A challan stays while an inspection request offers its material, or has it accepted. Rejected material may go back."""
        nos = [m.get("doc_no") or "" for m in self._mirs(did) if m.get("status") in ("Issued", "Inspected") and any(D(i.get("qty")) > 0 and i.get("result") != "Rejected" for i in m.get("items") or [])]
        if nos:
            raise StorageError(f"The material on this challan is on inspection request {', '.join(nos)}. Cancel the request first, then the challan.")

    def _may_cancel(self, reason, what):
        """Something already sent or received is cancelled only by those who may, and with a reason."""
        if not users.has(self._roles(), "cancel_issued"):
            raise StorageError(f"Cancelling an issued {what} needs the Cancel right (Owner, Admin or Accountant).")
        if len(str(reason or "").strip()) < 3:
            raise StorageError("Enter the reason for cancelling.")

    @api_method
    def delete_dc(self, did):
        d = self._must(self._store.get_doc("dcs", did), "delivery challan")
        if (d.get("status") or "Draft") != "Draft":
            raise StorageError("Only a draft challan can be deleted. Cancel an issued one instead (its number stays used).")
        self._store.delete_doc("dcs", did)
        return True

    def _v4_pdf(self, folder_key, d, label, party, build):
        ent = self._entity(d.get("entity_id"))
        logo = self._store.p("logos", ent["logo"]) if ent.get("logo") else None
        sig = self._store.p("logos", ent["signature"]) if ent.get("signature") else None
        folder = self._store.p(folder_key, fy_folder(d.get("fy") or calc.financial_year(d.get("date") or date.today().isoformat())))
        os.makedirs(folder, exist_ok=True)
        name = safe_filename(f"{(d.get('doc_no') or 'DRAFT').replace('/', '-')} - {party}") + ".pdf"
        out = os.path.join(folder, name)
        tmp = os.path.join(folder, f".~{uuid.uuid4().hex[:8]}.pdf")
        build(self._with_fonts(copy.deepcopy(d)), ent, tmp, logo, sig)
        try:
            os.replace(tmp, out)
        except PermissionError:
            base, ext = os.path.splitext(out)
            out = f"{base} ({datetime.now().strftime('%H%M%S')}){ext}"
            os.replace(tmp, out)
        return out

    @api_method
    def export_dc_pdf(self, did, open_after=True, show_value=True):
        d = self._must(self._store.get_doc("dcs", did), "delivery challan")
        o = self._store.get_doc("orders", d["so_id"]) if d.get("so_id") else None
        d["cust_po_date"], d["_so_lines"] = (o or {}).get("cust_po_date") or "", measurement.line_numbers(o)
        out = self._v4_pdf("dc_pdf", d, "Delivery Challan", (d.get("customer") or {}).get("name", ""),
                           lambda doc, ent, p, lg, sg: logipdf.delivery_challan(doc, ent, p, lg, sg, show_value=bool(show_value)))
        self._store.touch_doc("dcs", did, pdf=os.path.relpath(out, self._store.root))
        if open_after:
            open_with_os(out)
        return {"path": out}

    # ---------------- goods received notes (Purchase > Goods Received Notes)
    def _grn_all(self):
        return [d for d in self._store.load_docs("grns", None)[0] if d.get("kind") == "goods_receipt"]

    @api_method
    def list_grns(self):
        rows = [{"id": g["id"], "doc_no": g.get("doc_no") or "", "date": g.get("date") or "", "status": g.get("status") or "Draft", "work": bool(g.get("work")),
                 "po_no": g.get("po_no") or "", "po_id": g.get("po_id") or "", "so_no": g.get("so_no") or "",
                 "vendor": (g.get("vendor") or {}).get("name") or "", "vendor_dc_no": g.get("vendor_dc_no") or "",
                 "total_qty": g.get("total_qty") or "0", "received_by": g.get("received_by") or "",
                 "entity_id": g.get("entity_id") or ""} for g in self._grn_all()]
        rows.sort(key=lambda r: (r["date"], r["doc_no"]), reverse=True)
        return rows

    @api_method
    def pos_to_receive(self):
        """Issued vendor POs with something still to receive."""
        grns = self._grn_all()
        out = []
        for po in self._store.load_docs("purchase", None)[0]:
            if po.get("kind") != "vendor_po" or po.get("status") not in ("Issued", "Accepted", "Partly delivered"):
                continue
            rows = logistics.po_lines_for_grn(po, [g for g in grns if g.get("po_id") == po["id"]])["rows"]
            left = sum((D(r["left"]) for r in rows if r["type"] == "item"), Decimal(0))
            if left > 0:
                out.append({"id": po["id"], "doc_no": po.get("doc_no") or "", "date": po.get("date") or "",
                            "vendor": (po.get("vendor") or {}).get("name") or "", "so_no": po.get("so_no") or "",
                            "status": po.get("status"), "work": bool(po.get("work_type")), "left": orders._n(left)})
        out.sort(key=lambda r: r["date"], reverse=True)
        return out

    @api_method
    def new_grn(self, po_id):
        po = self._must(self._store.get_doc("purchase", po_id), "vendor PO")
        if po.get("status") in ("Draft", "Cancelled"):
            raise StorageError(f"PO {po.get('doc_no') or ''} is {po.get('status')}: receive material only on an issued PO.")
        g = logistics.grn_from_po(po, self._entity(po.get("entity_id")), [g for g in self._grn_all() if g.get("po_id") == po_id])
        return self._measure_link(g) if g.get("work") else g

    def _measure_link(self, g):
        """The lines of the sales order on a measurement, with what was measured before it (1.2.9)"""
        so = g.get("so_id")
        o = self._store.get_doc("orders", so) if so else None
        if not o:
            return g
        before = [x for x in self._grn_all() if x.get("work") and x.get("so_id") == so and x["id"] != g.get("id") and x.get("status") == "Recorded" and (x.get("date") or "") <= (g.get("date") or "9")]
        return measurement.link(g, o, before, [p for p in self._store.load_docs("purchase", None)[0] if p.get("so_id") == so and purchase.is_work(p)])

    @api_method
    def measure_lines(self, so_id):
        """The lines of a sales order, to say which one a line of the work order belongs to"""
        return measurement.choices(self._must(self._store.get_doc("orders", so_id), "sales order"))

    @api_method
    def get_grn(self, did):
        return self._must(self._store.get_doc("grns", did), "goods received note")

    @api_method
    def save_grn(self, d, expected_version=None):
        po = self._must(self._store.get_doc("purchase", d.get("po_id")) if d.get("po_id") else None, "vendor PO")
        g = logistics.clean_grn({**d, "work": bool(po.get("work_type"))})
        g["kind"] = "goods_receipt"
        disk = self._store.get_doc("grns", g["id"]) if g.get("id") else None
        if disk and (disk.get("status") or "Draft") != "Draft":
            raise StorageError("A recorded GRN cannot be changed. Cancel it and record a new one.")
        g["status"] = "Draft"
        for k in ("doc_no", "fy", "recorded_on", "cancel_reason"):
            g.pop(k, None)
            if disk and disk.get(k):
                g[k] = disk[k]
        g.update({"po_no": po.get("doc_no") or "", "so_id": po.get("so_id") or "", "so_no": po.get("so_no") or "",
                  "entity_id": po.get("entity_id") or g.get("entity_id")})
        if g["work"]:
            g = self._measure_link(g)
        if not g.get("doc_no"):
            g["doc_no"] = self._allocate("work_measurement" if g["work"] else "goods_receipt", g.get("entity_id"), g.get("date") or date.today().isoformat())
            g["fy"] = calc.financial_year(g.get("date") or date.today().isoformat())
        return self._store.save_doc("grns", g, expected_version, False, "goods received note")

    def _po_after_grn(self, po_id):
        po = self._store.get_doc("purchase", po_id)
        if not po:
            return None
        st = logistics.po_delivery_status(po, [g for g in self._grn_all() if g.get("po_id") == po_id])
        if st and st != po.get("status"):
            hist = (po.get("status_history") or []) + [{"status": st, "from": po.get("status"), "by": self._uname(),
                                                        "at": now_iso(), "note": "From goods received notes"}]
            self._store.touch_doc("purchase", po_id, status=st, status_history=hist[-50:], status_by=self._uname(), status_at=now_iso())
        return st

    @api_method
    def record_grn(self, did):
        with self._store.lock("delivery"):                       # one at a time, so nothing is received twice
            return self._record_grn(did)

    def _record_grn(self, did):
        g = self._must(self._store.get_doc("grns", did), "goods received note")
        if (g.get("status") or "Draft") != "Draft":
            raise StorageError(f"This GRN is already {g.get('status')}.")
        po = self._must(self._store.get_doc("purchase", g.get("po_id")), "vendor PO")
        issues = logistics.grn_checks(g, po, [x for x in self._grn_all() if x.get("po_id") == po["id"] and x["id"] != did])
        issues += self._serial_check("grn", g, "goods received note")         # v4.4
        if issues:
            raise StorageError("This GRN cannot be recorded yet: " + " ".join(issues))
        day_or_fail(g.get("date"), "the date of the GRN")
        if g.get("work"):
            g = self._measure_link(g)                              # as it stands now that it is recorded
        g["status"] = "Recorded"
        g["recorded_on"] = date.today().isoformat()
        saved = self._store.save_doc("grns", g, None, True, "goods received note")
        saved["po_status"] = self._po_after_grn(po["id"])
        return saved

    def _not_billed(self, g):
        """Measured work that a subcontractor has billed stays, until its RA bill is cancelled."""
        po = self._store.get_doc("purchase", g.get("po_id")) or {}
        if not purchase.is_work(po):
            return
        grns, bills = self._grn_all(), self._all_vbills()
        worth, left = (AP.received_value(po, x)[0] for x in (grns, [n for n in grns if n["id"] != g["id"]]))
        if left < worth and AP.po_left(po, bills)[1] > left + 1:                # a rupee of rounding on the bill does not count
            nos = ", ".join(b.get("doc_no") or "" for b in bills if b.get("po_id") == po["id"] and b.get("status") in AP.BOOKED)
            raise StorageError(f"This work is already billed ({nos}). Cancel the RA bill first, then the measurement.")

    @api_method
    def cancel_grn(self, did, reason=""):
        with self._store.lock("delivery"), self._store.lock("payables"):      # nor is a bill booked on work that is being cancelled
            return self._cancel_grn(did, reason)

    def _cancel_grn(self, did, reason):
        g = self._must(self._store.get_doc("grns", did), "goods received note")
        if g.get("status") == "Cancelled":
            return g
        if g.get("status") == "Draft":
            self._store.delete_doc("grns", did)
            return {"deleted": True}
        self._may_cancel(reason, "goods received note")
        self._not_billed(g)
        g["status"] = "Cancelled"
        g["cancel_reason"] = str(reason or "")[:300]
        saved = self._store.save_doc("grns", g, g.get("version"), False, "goods received note")
        saved["po_status"] = self._po_after_grn(g.get("po_id"))
        return saved

    @api_method
    def export_grn_pdf(self, did, open_after=True):
        g = self._must(self._store.get_doc("grns", did), "goods received note")
        if g.get("work") and not g.get("customer_name"):                  # measured before 1.2.9: named from the sales order
            o = self._store.get_doc("orders", g["so_id"]) if g.get("so_id") else None
            g["customer_name"] = ((o or {}).get("customer") or {}).get("name") or ""
        out = self._v4_pdf("grn_pdf", g, "GRN", (g.get("vendor") or {}).get("name", ""),
                           lambda doc, ent, p, lg, sg: logipdf.goods_receipt(doc, ent, p, lg, sg))
        if open_after:
            open_with_os(out)
        return {"path": out}

    @api_method
    def order_progress(self, oid):
        o = self._must(self._store.get_doc("orders", oid), "sales order")
        linked = self._linked_docs().get(oid, [])
        got = Decimal(0)
        bill_ids = {b["id"] for b in linked if b.get("kind") in ("invoice", "ra_bill")}
        for r in self._all_receipts():
            if r.get("status") == "Cancelled":
                continue
            alloc = [a for a in r.get("allocations") or [] if a.get("doc_id") in bill_ids]
            got += sum((D(a.get("amount")) + D(a.get("tds")) for a in alloc), Decimal(0))
            if r.get("so_id") == oid:
                got += D(r.get("amount")) - sum((D(a.get("amount")) for a in r.get("allocations") or []), Decimal(0))
        return {"stages": logistics.order_progress(o, linked, got),
                "dcs": [{"id": d["id"], "doc_no": d.get("doc_no"), "status": d.get("status"), "date": d.get("date")}
                        for d in linked if d.get("kind") == "delivery_challan"]}

    # ---------------- PDF copies: save PDFs wherever this PC wants them (v4.0)
    @api_method
    def pdf_copy_settings(self):
        c = self._local.get("pdf_copy") or {}
        return {"mode": c.get("mode") if c.get("mode") in ("off", "folder", "ask") else "off",
                "folder": c.get("folder") or "", "by_type": bool(c.get("by_type", True))}

    @api_method
    def save_pdf_copy_settings(self, cfg):
        mode = cfg.get("mode") if cfg.get("mode") in ("off", "folder", "ask") else "off"
        folder = str(cfg.get("folder") or "").strip()
        if folder:
            folder = _full_path(folder)
        if mode == "folder":
            if not folder or not os.path.isdir(folder):
                raise StorageError("Choose a folder that exists on this PC (or a network folder you can open).")
            try:
                t = os.path.join(folder, f".compass-test-{uuid.uuid4().hex[:6]}")
                with open(t, "w", encoding="utf-8") as f:
                    f.write("x")
                os.remove(t)
            except OSError:
                raise StorageError("Apex cannot save files in that folder. Choose another one.") from None
        self._local.set(pdf_copy={"mode": mode, "folder": folder, "by_type": bool(cfg.get("by_type", True))})
        return self.pdf_copy_settings()["data"]

    @api_method
    def browse_pdf_folder(self):
        if not self._window:
            return None
        import webview
        start = (self._local.get("pdf_copy") or {}).get("folder") or os.path.expanduser("~")
        res = self._window.create_file_dialog(webview.FOLDER_DIALOG, directory=start)
        return (res[0] if isinstance(res, (list, tuple)) else res) if res else None

    def _pdf_allowed(self, path):
        p = os.path.realpath(str(path or ""))
        roots = [os.path.realpath(self._store.root), os.path.realpath(local_config_dir())]
        return p.lower().endswith(".pdf") and os.path.isfile(p) and any(p.startswith(r + os.sep) for r in roots)

    @api_method
    def save_pdf_as(self, path):
        """'Save a copy…': a Save dialog on this PC, then a copy of the PDF Apex just made."""
        if not self._pdf_allowed(path):
            raise StorageError("The PDF is not available. Create the PDF again, then save a copy.")
        if not self._window:
            raise StorageError("Saving a copy needs the Apex window.")
        import shutil
        import webview
        c = self._local.get("pdf_copy") or {}
        start = c.get("last_dir") or c.get("folder") or os.path.join(os.path.expanduser("~"), "Documents")
        res = self._window.create_file_dialog(webview.SAVE_DIALOG, directory=start if os.path.isdir(start) else "",
                                              save_filename=os.path.basename(path))
        dest = (res[0] if isinstance(res, (list, tuple)) else res) if res else None
        if not dest:
            return None
        if not dest.lower().endswith(".pdf"):
            dest += ".pdf"
        shutil.copyfile(path, dest)
        self._local.set(pdf_copy={**c, "last_dir": os.path.dirname(dest)})
        return {"path": dest}

    def _pdf_copy_after(self, res, kind_folder):
        """Run after every PDF export: copy it to this PC's chosen folder (or ask where), per Settings."""
        c = self._local.get("pdf_copy") or {}
        mode = c.get("mode") or "off"
        path = (res or {}).get("path") if isinstance(res, dict) else None
        if mode == "off" or not path or not os.path.isfile(path):
            return res
        import shutil
        try:
            if mode == "folder" and c.get("folder"):
                dest_dir = os.path.join(c["folder"], kind_folder) if c.get("by_type", True) else c["folder"]
                os.makedirs(dest_dir, exist_ok=True)
                dest = os.path.join(dest_dir, os.path.basename(path))
                shutil.copyfile(path, dest)
                res["copied_to"] = dest
            elif mode == "ask" and self._window:
                saved = self.save_pdf_as(path)
                if saved.get("ok") and saved.get("data"):
                    res["copied_to"] = saved["data"]["path"]
        except Exception as e:      # the PDF itself is made; only the copy failed
            log_error(e)
            res["copy_error"] = "The PDF was made, but the copy to your folder failed: " + str(e)[:160]
        return res

    # ---------------- price history, follow-ups, templates (quotations)
    @api_method
    def price_history(self, text, key=""):
        s = self._store
        res = v4extra.price_history(text, key, s.load_all_quotes()[0], s.load_docs("orders", None)[0],
                                    [d for d in s.load_docs("purchase", None)[0] if d.get("kind") == "vendor_po"],
                                    [d for d in s.load_docs("vendor_quotes", None)[0] if d.get("kind") == "vendor_quote"])
        if not users.has((self._me or {}).get("roles"), "see_margins"):
            res["bought"] = []
            for r in res["sold"]:
                r["cost"] = ""
        res["sold"] = [r for r in res["sold"] if users.can(self._roles(), r["doc_kind"])]
        return res

    @api_method
    def set_follow_up(self, qid, on="", note=""):
        q = self._must(self._store.get_quote(qid), "quotation")
        on = str(on or "")[:10]
        if on and not _valid_date(on):
            raise StorageError(f"'{on}' is not a valid date.")
        self._store.touch_quote(q["id"], follow_up=on, follow_note=str(note or "")[:300])
        return {"id": q["id"], "follow_up": on}

    @api_method
    def follow_up_list(self):
        rows = v4extra.follow_ups(self._store.load_all_quotes()[0])
        me = (self._me or {}).get("name")
        for r in rows:
            r["mine"] = r["owner"] == me
        today = date.today().isoformat()
        rec = []
        if users.has((self._me or {}).get("roles"), "all_reports") or any(
                users.LEVEL.get(users.role_def(x).get("perms", {}).get("receipt", ""), 0) >= 1
                for x in (self._me or {}).get("roles") or [] if users.role_def(x)):
            for r in billing.receivables(self._all_bills(), self._all_receipts(), today):
                if D(r["balance"]) > 0 and r["days_overdue"] > 0:
                    rec.append(r)
            rec.sort(key=lambda r: -r["days_overdue"])
        return {"quotes": rows, "overdue": rec}

    def _v4_file(self, name):
        os.makedirs(self._store.p("v4"), exist_ok=True)
        return self._store.p("v4", name)

    @api_method
    def list_templates(self):
        t = read_json(self._v4_file("templates.json"), default={}) or {}
        return sorted([{k: v.get(k) for k in ("id", "name", "count", "created_by", "created_at", "subject")}
                       for v in (t.get("templates") or []) if isinstance(v, dict)], key=lambda x: (x.get("name") or "").lower())

    @api_method
    def get_template(self, key):
        t = read_json(self._v4_file("templates.json"), default={}) or {}
        hit = next((x for x in t.get("templates") or [] if isinstance(x, dict) and x.get("id") == key), None)
        return self._strip_costs(self._must(hit, "template"))

    @api_method
    def save_template(self, name, d):
        name = str(name or "").strip()[:80]
        if not name:
            raise StorageError("Enter a template name.")
        items = [it for it in (d.get("items") or []) if isinstance(it, dict)]
        if not [i for i in items if i.get("type") != "section"]:
            raise StorageError("There are no lines to save as a template.")
        keep = ("type", "desc", "make", "model", "hsn", "qty", "unit", "rate", "inst_rate", "disc_pct", "gst_pct", "cost")
        items = [{k: it.get(k) for k in keep if k in it} for it in items]
        with self._store.lock("v4-templates"):
            path = self._v4_file("templates.json")
            t = read_json(path, default={}) or {}
            lst = [x for x in t.get("templates") or [] if isinstance(x, dict) and (x.get("name") or "").lower() != name.lower()]
            tpl = {"id": uuid.uuid4().hex[:10], "name": name, "items": items, "subject": str(d.get("subject") or "")[:200],
                   "terms": [str(x) for x in d.get("terms") or [] if isinstance(x, str)][:40],
                   "count": len([i for i in items if i.get("type") != "section"]), "created_by": self._uname(), "created_at": now_iso()}
            lst.append(tpl)
            atomic_write_json(path, {"templates": lst[-200:]})
        return {k: tpl[k] for k in ("id", "name", "count")}

    @api_method
    def delete_template(self, key):
        with self._store.lock("v4-templates"):
            path = self._v4_file("templates.json")
            t = read_json(path, default={}) or {}
            t["templates"] = [x for x in t.get("templates") or [] if isinstance(x, dict) and x.get("id") != key]
            atomic_write_json(path, t)
        return True

    # ---------------- customers: timeline, notes, credit, statement, reminders
    def _cust_rec(self, name):
        for c in self._store.load_docs(masters.KINDS["customer"]["folder"], None)[0]:
            if v4extra.same_customer(c.get("name"), name):
                return c
        return {}

    def _cust_data(self):
        s = self._store
        return {"quotes": s.load_all_quotes()[0], "orders": s.load_docs("orders", None)[0], "bills": self._all_bills(),
                "proformas": [d for d in s.load_docs("proforma", None)[0] if d.get("kind") == "proforma"],
                "receipts": self._all_receipts(), "dcs": self._dc_list_all()}

    @staticmethod
    def _notes_key(name):
        return v4extra._key(name) or " ".join(str(name or "").lower().split())      # a name in another script has no letters a to z

    def _notes_path(self, name):
        key = self._notes_key(name)                              # the end tells apart two long names that begin alike
        return self._v4_file(f"notes-{re.sub(r'[^a-z0-9]+', '-', key)[:60]}-{hashlib.sha256(key.encode()).hexdigest()[:12]}.json")

    def _read_notes(self, name):
        """The notes on this customer. Up to 1.4.4 the file had only the start of the name: it goes on with the customer that it names."""
        n = read_json(self._notes_path(name), default=None)
        if n is None:
            n = read_json(self._v4_file("notes-" + (re.sub(r"[^a-z0-9]+", "-", v4extra._key(name))[:60] or "x") + ".json"), default={}) or {}
            if self._notes_key(n.get("customer")) != self._notes_key(name):
                n = {}
        return n

    @api_method
    def customer_view(self, customer):
        name = str(customer or "").strip()
        if not name:
            raise StorageError("Choose a customer.")
        r, data = self._roles(), self._cust_data()
        for part, area in (("quotes", "quote"), ("orders", "so"), ("dcs", "so"), ("proformas", "proforma"), ("bills", "invoice"), ("receipts", "receipt")):
            if not users.can(r, area):                           # each kind of document shows to those who may open it
                data[part] = []
        rec = self._cust_rec(name)
        res = v4extra.customer_summary(name, data, rec.get("credit_limit") or "" if users.can(r, "receipt") else "")
        res["customer"] = {k: rec.get(k, "") for k in ("name", "contact", "phone", "email", "address", "gstin", "state_code", "payment_terms")} \
            if rec else {"name": name}
        res["in_master"] = bool(rec)
        res["notes"] = self._read_notes(name).get("notes") or []
        return res

    @api_method
    def add_note(self, customer, text):
        text = str(text or "").strip()[:2000]
        if not text or not str(customer or "").strip():
            raise StorageError("Write the note first.")
        with self._store.lock("v4-notes"):
            path, n = self._notes_path(customer), self._read_notes(customer)
            note = {"id": uuid.uuid4().hex[:10], "text": text, "by": self._uname(), "at": now_iso()}
            n["customer"] = customer
            n["notes"] = ([note] + [x for x in n.get("notes") or [] if isinstance(x, dict)])[:500]
            atomic_write_json(path, n)
        return note

    @api_method
    def delete_note(self, customer, key):
        with self._store.lock("v4-notes"):
            path, n = self._notes_path(customer), self._read_notes(customer)
            hit = next((x for x in n.get("notes") or [] if x.get("id") == key), None)
            if hit and hit.get("by") != self._uname() and not users.has((self._me or {}).get("roles"), "system"):
                raise StorageError("Only the person who wrote a note (or Admin) can delete it.")
            n["notes"] = [x for x in n.get("notes") or [] if x.get("id") != key]
            atomic_write_json(path, n)
        return True

    @api_method
    def credit_warning(self, customer, amount="0"):
        if not (users.can(self._roles(), "quote", "E") or users.can(self._roles(), "so", "E") or users.can(self._roles(), "receipt")):
            return None                                           # what a customer owes is for those who sell to them or collect from them
        rec = self._cust_rec(customer)
        if not rec.get("credit_limit"):
            return None
        return v4extra.credit_check(customer, {"bills": self._all_bills(), "receipts": self._all_receipts()},
                                    rec.get("credit_limit"), D(amount))

    @api_method
    def customer_statement(self, customer, since="", until="", open_after=True):
        name = str(customer or "").strip()
        if not name:
            raise StorageError("Choose a customer.")
        for v in (since, until):
            if v and not _valid_date(v):
                raise StorageError(f"'{v}' is not a valid date.")
        st = v4extra.statement(name, self._cust_data(), since, until)
        rec = self._cust_rec(name)
        st["customer"] = {k: rec.get(k, "") for k in ("name", "contact", "address", "gstin", "state_code")} if rec else {"name": name}
        ent = self._entity(None)
        logo = self._store.p("logos", ent["logo"]) if ent.get("logo") else None
        sig = self._store.p("logos", ent["signature"]) if ent.get("signature") else None
        folder = self._store.p("statements")
        os.makedirs(folder, exist_ok=True)
        out = os.path.join(folder, safe_filename(f"Statement - {name} - {st['to']}") + ".pdf")
        tmp = os.path.join(folder, f".~{uuid.uuid4().hex[:8]}.pdf")
        logipdf.customer_statement(st, ent, tmp, logo, sig)
        try:
            os.replace(tmp, out)
        except PermissionError:
            out = out[:-4] + f" ({datetime.now().strftime('%H%M%S')}).pdf"
            os.replace(tmp, out)
        if open_after:
            open_with_os(out)
        return {"path": out, "closing": st["closing"], "overdue": st["overdue"], "rows": len(st["rows"])}

    @api_method
    def reminder(self, customer, did="", firm=False):
        today = date.today().isoformat()
        rows = [r for r in billing.receivables(self._all_bills(), self._all_receipts(), today)
                if D(r["balance"]) > 0 and v4extra.same_customer(r["customer"], customer) and (not did or r["id"] == did)]
        if not rows:
            raise StorageError("Nothing is outstanding for this customer.")
        rows.sort(key=lambda r: (-r["days_overdue"], r["date"]))
        rec = self._cust_rec(customer)
        ent = self._entity(None)
        out = v4extra.reminder_text(rows, rec or {"name": customer}, ent.get("legal_name") or "", "firm" if firm else "polite")
        out["to"] = rec.get("email") or ""
        out["phone"] = rec.get("phone") or ""
        return out

    @api_method
    def email_draft(self, query, text, email="", attach=""):
        """A new email in the PC's mail program (Outlook / Mail): subject, body, optional PDF already made by Apex."""
        folder = os.path.join(local_config_dir(), "email")
        os.makedirs(folder, exist_ok=True)
        att = [attach] if attach and self._pdf_allowed(attach) and os.path.realpath(attach) in self._made else []      # only a PDF this person made or opened since signing in
        path = os.path.join(folder, safe_filename(str(query or "Apex")[:60]) + f" {uuid.uuid4().hex[:4]}.eml")
        v4extra.write_eml(path, str(email or ""), str(query or ""), str(text or ""), att)
        open_with_os(path)
        return {"path": path}

    EMAIL_KINDS = {"quote": ("Quotation", "customer"), "so": ("Order Acknowledgement", "customer"),
                   "po": ("Purchase Order", "vendor"), "proforma": ("Proforma Invoice", "customer"),
                   "invoice": ("Tax Invoice", "customer"), "ra_bill": ("RA Bill", "customer"),
                   "credit_note": ("Credit Note", "customer"), "receipt": ("Payment Receipt", "customer"),
                   "dc": ("Delivery Challan", "customer"), "mir": ("Material Inspection Request", "customer")}

    def _doc_pdf(self, kind, did):
        """(document, pdf path) for any kind Apex prints, made fresh."""
        if kind == "quote":
            d, r = self._store.get_quote(did), self.export_pdf(did, False)
        elif kind == "so":
            d, r = self._store.get_doc("orders", did), self.export_order_pdf(did, False)
        elif kind == "po":
            d, r = self._store.get_doc("purchase", did), self.export_vendor_po_pdf(did, False)
        elif kind == "dc":
            d, r = self._store.get_doc("dcs", did), self.export_dc_pdf(did, False)
        elif kind == "mir":
            d, r = self._store.get_doc("mirs", did), self.export_mir_pdf(did, False)
        elif kind in ("proforma", "invoice", "ra_bill", "credit_note", "receipt"):
            d, r = self._store.get_doc(self._bk(kind)["folder"], did), self.export_bill_pdf(kind, did, False)
        else:
            raise StorageError("This kind of document cannot be emailed from here.")
        if not r.get("ok"):
            raise StorageError(r.get("error") or "The PDF could not be made.")
        return self._must(d, "document"), r["data"]["path"]

    @api_method
    def email_doc(self, kind, did):
        if kind not in self.EMAIL_KINDS:
            raise StorageError("This kind of document cannot be emailed from here.")
        d, pdf = self._doc_pdf(kind, did)
        label, who = self.EMAIL_KINDS[kind]
        if kind == "po" and d.get("work_type"):
            label = "Work Order"
        party = d.get(who) or {}
        if not party.get("email"):
            rec = self._cust_rec(party.get("name")) if who == "customer" else next(
                (v for v in self._store.load_docs(masters.KINDS["vendor"]["folder"], None)[0]
                 if v4extra.same_customer(v.get("name"), party.get("name"))), {})
            party = {**(rec or {}), **{k: v for k, v in party.items() if v}}
        no = d.get("quote_no") or d.get("doc_no") or ""
        ent = self._entity(d.get("entity_id"))
        subj = f"{label} {no}" + (f" - {d.get('subject')}" if d.get("subject") else "")
        body = v4extra.email_body(label.lower() if label != "RA Bill" else "RA bill", no, party, ent.get("legal_name") or "")
        folder = os.path.join(local_config_dir(), "email")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, safe_filename(subj)[:70] + f" {uuid.uuid4().hex[:4]}.eml")
        v4extra.write_eml(path, party.get("email") or "", subj, body, [pdf])
        open_with_os(path)
        return {"path": path, "to": party.get("email") or "", "pdf": pdf}

    @api_method
    def export_table(self, name, table):
        """Ticked register rows -> a CSV that opens in Excel (8 Exports)."""
        rows = [[str(c)[:2000] for c in r] for r in (table or []) if isinstance(r, list)][:5001]
        if len(rows) < 2:
            raise StorageError("Select at least one row.")
        folder = self._store.p("exports")
        os.makedirs(folder, exist_ok=True)
        out = os.path.join(folder, safe_filename(f"{name or 'Register'} {datetime.now().strftime('%Y-%m-%d %H%M')}") + ".csv")
        with open(out, "w", newline="", encoding="utf-8-sig") as f:
            csvsafe.writer(f).writerows(rows)
        open_with_os(out)
        return {"path": out, "rows": len(rows) - 1}

    @api_method
    def bulk_pdfs(self, kind, ids):
        """PDFs of the documents ticked in a register, in one zip in 8 Exports (opened in its folder)."""
        ids = [x for x in ids if isinstance(x, str)][:300]
        if not ids:
            raise StorageError("Select at least one document.")
        if kind not in self.EMAIL_KINDS:
            raise StorageError("PDFs of this kind of document cannot be made in bulk.")
        folder = self._store.p("exports")
        os.makedirs(folder, exist_ok=True)
        out = os.path.join(folder, safe_filename(f"{self.EMAIL_KINDS[kind][0]} PDFs {datetime.now().strftime('%Y-%m-%d %H%M')}") + ".zip")
        done, failed, names = 0, [], set()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for did in ids:
                try:
                    d, pdf = self._doc_pdf(kind, did)
                    stem, ext = os.path.splitext(os.path.basename(pdf))
                    name = next(x for x in (stem + (f" ({n})" if n else "") + ext for n in range(len(ids) + 1)) if x.lower() not in names)      # two documents without a number may have the same name
                    names.add(name.lower())
                    z.write(pdf, name)
                    done += 1
                except Exception as e:
                    failed.append(f"{did[:8]}: {str(e)[:120]}")
        if not done:
            os.remove(out)
            raise StorageError("None of the PDFs could be made: " + "; ".join(failed[:3]))
        open_with_os(out)
        return {"path": out, "count": done, "failed": failed}

    @api_method
    def report_list(self):
        mine = users.reports_for(self._roles(), [x[0] for x in reports.REPORTS])
        return [{"key": k, "label": l, "hint": h} for k, l, h in reports.REPORTS if k in mine]

    def _report_ok(self, name):
        """v5.2.5: a report is refused here too, not only left out of the menu, when the person's role does not have it"""
        if name in reports.REPORT_LABEL and name not in users.reports_for(self._roles(), [x[0] for x in reports.REPORTS]):
            raise StorageError(f"Your role ({users.public(self._me)['role_label']}) cannot open the report '{reports.REPORT_LABEL[name]}'. Ask Admin if you need this.")

    @api_method
    def run_report(self, name, params=None):
        self._report_ok(name)

        def build():
            res = reports.run(name, self._report_data(), params or {})
            for r in res["rows"]:
                o = r.pop("_open", None)
                if o:
                    r["_kind"], r["_id"] = o
            return res
        if name in ("exceptions", "exceptions_month", "no_project"):      # also read the audit log and Atlas: always worked out afresh
            return build()
        self._store.notice_all()
        key = ("report", name, json.dumps(params or {}, sort_keys=True, default=str), date.today().isoformat(), tuple(self._roles()))
        return self._gen_memo(key, build, lambda v: {**v, "rows": [dict(r) for r in v["rows"]]})

    @api_method
    def export_report(self, name, params=None, fmt="xlsx"):
        self._report_ok(name)
        res = reports.run(name, self._report_data(), params or {})
        folder = self._store.p("exports")
        os.makedirs(folder, exist_ok=True)
        p = params or {}
        span = f" {p.get('from') or ''} to {p.get('to') or ''}" if p.get("from") or p.get("to") else ""
        base = safe_filename(f"{res['title']}{span} {datetime.now().strftime('%Y-%m-%d %H%M')}")
        cols = res["columns"]

        def val(r, c):
            v = r.get(c["key"], "")
            if c["type"] in ("money", "qty", "pct") and v not in ("", None):
                try:
                    return float(D(v))
                except Exception:
                    return v
            return v
        if fmt == "csv":
            out = os.path.join(folder, base + ".csv")
            with open(out, "w", newline="", encoding="utf-8-sig") as f:
                w = csvsafe.writer(f)
                w.writerow([c["label"] for c in cols])
                for r in res["rows"]:
                    w.writerow([val(r, c) for c in cols])
                if res.get("totals"):
                    w.writerow([("TOTAL" if i == 0 else res["totals"].get(c["key"], "")) for i, c in enumerate(cols)])
        else:
            from openpyxl import Workbook
            from openpyxl.styles import Font, PatternFill, Alignment
            from openpyxl.utils import get_column_letter
            wb = Workbook()
            ws = wb.active
            ws.title = (re.sub(r"[\[\]:*?/\\]", "-", str(res["title"] or "")).strip("' ")[:31]) or "Report"   # Excel forbids [ ] : * ? / \ in sheet names
            ws.append([res["title"] + span])
            ws["A1"].font = Font(bold=True, size=13, color="1E0A67")
            ws.append([])
            ws.append([c["label"] for c in cols])
            for cell in ws[3]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="1E0A67")
                cell.alignment = Alignment(wrap_text=True, vertical="center")
            for r in res["rows"]:
                ws.append([val(r, c) for c in cols])
                for cell in ws[ws.max_row]:        # text is text: openpyxl would store "=..." as a formula
                    if isinstance(cell.value, str):
                        cell.data_type = "s"
            if res.get("totals"):
                ws.append([("TOTAL" if i == 0 else (float(D(res["totals"][c["key"]])) if c["key"] in res["totals"]
                                                    else "")) for i, c in enumerate(cols)])
                for cell in ws[ws.max_row]:
                    cell.font = Font(bold=True)
            for i, c in enumerate(cols, 1):
                letter = get_column_letter(i)
                if c["type"] == "money":
                    for row in ws.iter_rows(min_row=4, min_col=i, max_col=i):
                        row[0].number_format = "#,##,##0.00"
                width = max([len(str(c["label"]))] + [len(str(r.get(c["key"], ""))) for r in res["rows"][:300]])
                ws.column_dimensions[letter].width = min(max(width + 2, 9), 48)
            ws.freeze_panes = "A4"
            if res.get("note"):
                ws.append([])
                ws.append([res["note"]])
            out = os.path.join(folder, base + ".xlsx")
            wb.save(out)
        open_with_os(out)
        return {"path": out}

    def _dash_raw(self):
        """v5.0 (C4 G6): the dashboard figures, kept until a document changes (Home, My desk and the dashboard share them).
        _gen_memo hands out a copy, so the role filter below never changes the kept figures."""
        self._store.notice_all()
        return self._gen_memo(("dashboard", date.today().isoformat()), lambda: reports.dashboard(self._report_data()))

    @api_method
    def dashboard(self):
        d = self._dash_raw()
        roles = self._me.get("roles") or []
        if users.has(roles, "all_reports"):
            return d
        show = set()                                       # tiles follow what the roles may see (works for custom roles)
        if users.can(roles, "quote"):
            show |= {"quotes_open", "win_rate"}
        if users.can(roles, "so"):
            show.add("to_bill")
        if users.can(roles, "invoice", "I"):
            show |= {"billed_fy", "billed_month", "received_month", "outstanding", "overdue", "tally"}
        d["kpis"] = [k for k in d.get("kpis", []) if k.get("key") in show]
        hide = []
        if not users.can(roles, "invoice", "I"):
            hide += ["overdue", "drafts", "pi_due"]
        if not users.can(roles, "po", "E"):
            hide += ["to_buy", "po_drafts"]
        for k in hide:                                     # hidden is not the same as none: the page leaves these lists out
            d[k] = []
        d["hidden"] = hide
        return d
