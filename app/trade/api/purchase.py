"""Apex API: Vendor RFQs, quotes and POs, vendor documents.
Part of class Api (main.py); moved from main.py in v5.2.2 without changes to behaviour."""
from api.base import (D, StorageError, gstin_or_fail, _b64decode, _pdf_date, _valid_date, api_method, approvals, calc, copy, date, datetime,
    file_in, folder_name, fy_folder, masters, now_iso, open_with_os, orders, os, purchase, re, safe_filename, users, uuid)  # noqa: F401
from core import formchecks


class PurchaseMixin:

    # ================================================================== v2.2 - purchase (vendor quotations, vendor POs)
    VKIND = {"vendor_quote": {"folder": "vendor_quotes", "files": "vq_files", "label": "vendor quote",
                              "statuses": purchase.VQ_STATUSES},
             "vendor_po": {"folder": "purchase", "files": "po_files", "label": "vendor PO",
                           "statuses": purchase.PO_STATUSES}}

    def _vk(self, kind):
        k = self.VKIND.get(kind)
        if not k:
            raise StorageError("Unknown document type")
        return k

    @staticmethod
    def _as_vendor_doc(d):
        """The shared editor shows the vendor in its party card ('customer'); stored documents use 'vendor'."""
        d = copy.deepcopy(d)
        if "customer" in d:
            if not (d.get("vendor") or {}).get("name") or (d["customer"] or {}).get("name"):
                d["vendor"] = d.pop("customer")
            else:
                d.pop("customer")
        return d

    def _min_margin(self):
        """one limit: what the screen warns about is what will need approval"""
        return float(D(self._appr()["appr_quote_margin_pct"]))

    def _vendor_summary(self, d, so_by_id, today):
        t = d.get("totals") or {}
        v = d.get("vendor") or {}
        att = next((a for a in d.get("attachments") or [] if a.get("role") in ("vendor_quote", "po_acceptance")), None)
        out = {"id": d["id"], "kind": d.get("kind"), "doc_no": d.get("doc_no") or "", "date": d.get("date") or "",
               "vendor": v.get("name") or "", "vendor_gstin": v.get("gstin") or "",
               "vendor_ref_no": d.get("vendor_ref_no") or "", "vendor_ref_date": d.get("vendor_ref_date") or "",
               "so_id": d.get("so_id") or "", "so_no": d.get("so_no") or "",
               "customer": ((so_by_id.get(d.get("so_id")) or {}).get("customer") or {}).get("name") or "",
               "entity_id": d.get("entity_id") or "", "subject": d.get("subject") or "",
               "taxable": t.get("taxable") or "0", "grand_total": t.get("grand_total") or "0",
               "status": d.get("status") or "", "approval": (d.get("approval") or {}).get("state") or "none", "file": att.get("name") if att else "",
               "fy": calc.financial_year(d.get("date") or today), "created_by": d.get("created_by") or "",
               "duplicate_no": bool(d.get("_duplicate_no")), "conflict_copy": bool(d.get("_conflict_copy"))}
        if d.get("kind") == "vendor_quote":
            out["valid_until"] = d.get("valid_until") or ""
            out["display_status"] = purchase.vq_display_status(d, today)
            out["lines"] = sum(1 for i in d.get("items") or [] if i.get("type") != "section")
        else:
            out.update({"vq_id": d.get("vq_id") or "", "vq_no": d.get("vq_no") or "",
                        "delivery_date": d.get("delivery_date") or "", "acceptance_date": d.get("acceptance_date") or "",
                        "amendment": d.get("amendment") or 0, "work_type": d.get("work_type") or "", "pdf": d.get("pdf") or "",
                        "display_status": d.get("status") or "Draft",
                        "overdue": bool(d.get("delivery_date") and d["delivery_date"] < today and
                                        d.get("status") in ("Issued", "Accepted", "Partly delivered"))})
        return out

    @api_method
    def list_vendor_docs(self, kind):
        k = self._vk(kind)
        docs, issues = self._store.load_docs(k["folder"], "doc_no", k["label"])
        so_by_id = {o["id"]: o for o in self._store.load_docs("orders", None)[0]}
        today = date.today().isoformat()
        rows = [self._vendor_summary(d, so_by_id, today) for d in docs]
        if kind == "vendor_quote":          # which quotations already became POs
            pos = self._store.load_docs("purchase", None)[0]
            used = {}
            for p in pos:
                if p.get("vq_id") and p.get("status") != "Cancelled":
                    used.setdefault(p["vq_id"], []).append(p.get("doc_no") or "")
            for r in rows:
                r["po_nos"] = used.get(r["id"], [])
        rows.sort(key=lambda r: (r["date"], r["doc_no"]), reverse=True)
        return {"rows": rows, "issues": issues}

    @api_method
    def new_vendor_doc(self, kind, entity_id=None):
        self._vk(kind)
        ent = self._entity(entity_id or self._local.get("last_entity") or "VA")
        return (purchase.blank_vq if kind == "vendor_quote" else purchase.blank_po)(ent, self._app_settings())

    @api_method
    def new_work_order(self, so_id=""):
        """A work order for a subcontractor, for a sales order or for a project without one."""
        o = self._store.get_doc("orders", so_id) if so_id else None
        r = type(self).vendor_doc_from_order(self, "vendor_po", so_id, []) if so_id else type(self).new_vendor_doc(self, "vendor_po")
        if not r["ok"]:
            raise StorageError(r["error"])
        d = purchase.work_from_order(r["data"], o, [x for x in self._store.load_docs("purchase", None)[0] if x.get("so_id") == so_id]) if o else r["data"]
        d.update(work_type=purchase.WORK_TYPES[0], retention_pct="5", terms=list(purchase.WO_TERMS), payment_terms="30 days from the date of a correct tax invoice with signed measurement")
        return d

    @api_method
    def vendor_doc_from_order(self, kind, so_id, picks):
        o = self._store.get_doc("orders", so_id)
        if not o:
            raise StorageError("Sales order not found.")
        if kind == "vendor_po":
            if not approvals.is_clear(o):
                raise StorageError(approvals.blocked_msg("order", o, "raise vendor POs against it"))
            self._handoff_or_fail(o, "purchase")
        ent = self._entity(o.get("entity_id"))
        d = (purchase.blank_vq if kind == "vendor_quote" else purchase.blank_po)(ent, self._app_settings())
        return purchase.from_order(d, o, picks)

    @api_method
    def po_from_vendor_quote(self, vq_id):
        vq = self._store.get_doc("vendor_quotes", vq_id)
        if not vq:
            raise StorageError("Vendor quotation not found.")
        ent = self._entity(vq.get("entity_id"))
        po = purchase.blank_po(ent, self._app_settings())
        so = self._store.get_doc("orders", vq["so_id"]) if vq.get("so_id") else None
        if so:
            po = purchase.from_order(po, so, [])
        po = purchase.po_from_vq(po, vq)
        warn = ""
        if vq.get("valid_until") and vq["valid_until"] < date.today().isoformat():
            warn = f"Vendor quotation validity ended on {vq['valid_until']}: confirm the rates with the vendor."
        return {"po": po, "warning": warn}

    @api_method
    def order_lines_for_purchase(self, so_id):
        """Order lines with what is still to be purchased, for the 'pick lines' dialog."""
        o = self._store.get_doc("orders", so_id)
        if not o:
            raise StorageError("Sales order not found.")
        st = orders.line_status(o, self._linked_docs().get(so_id, []))
        return {"order": {"id": o["id"], "doc_no": o.get("doc_no"), "customer": (o.get("customer") or {}).get("name")},
                "rows": [r for r in st["rows"] if r["type"] == "item"]}

    @api_method
    def get_vendor_doc(self, kind, did):
        k = self._vk(kind)
        d = self._store.get_doc(k["folder"], did)
        if not d:
            raise StorageError(f"{k['label'].capitalize()} not found (it may have been deleted by a colleague).")
        self._link_master(d, "vendor", (d.get("status") or "Draft") == "Draft")
        return d

    def _vendor_tax(self, d):
        ov = d.get("tax_mode_override") or "auto"
        if ov in ("INTRA", "INTER"):
            return ov
        ent = self._entity(d.get("entity_id"))
        v = d.get("vendor") if (d.get("vendor") or {}).get("name") else (d.get("customer") or {})
        return purchase.po_tax_mode({"vendor": v, "deliver_state": d.get("deliver_state")},
                                    ent.get("state_code") or (ent.get("gstin") or "")[:2])

    @api_method
    def save_vendor_doc(self, kind, d, expected_version=None, force=False):
        k = self._vk(kind)
        s = self._store
        d = self._as_vendor_doc(d)
        d["kind"] = kind
        if not str((d.get("vendor") or {}).get("name") or "").strip():
            raise StorageError("Enter the vendor name before saving.")
        gstin_or_fail(d.get("vendor"), "Vendor")
        if kind == "vendor_po" and (wrong := purchase.clean_work(d)):
            raise StorageError(wrong)
        disk = s.get_doc(k["folder"], d["id"]) if d.get("id") else None
        if disk and disk.get("kind", kind) != kind:
            raise StorageError("That is another kind of document. Nothing was changed.")
        if purchase.is_work(disk) and not purchase.is_work(d) and (disk.get("issued_on") or (disk.get("status") or "Draft") != "Draft"):
            raise StorageError("An issued work order cannot become a purchase order: its RA bills hold retention. Cancel it, and create a purchase order.")
        for f in ("doc_no", "fy", "issued_on", "pdf", "att_folder"):      # given by Apex and by the steps, never by the screen
            d.pop(f, None)
            if disk and disk.get(f):
                d[f] = disk[f]
        d["attachments"] = (disk or {}).get("attachments") or []
        n, was = int(D(d.get("amendment"))), int(D((disk or {}).get("amendment")))
        amending = kind == "vendor_po" and disk is not None and n == was + 1 and disk.get("status") not in (None, "", "Draft", "Cancelled")
        if not amending:
            d["amendment"] = was
        base_ = {**disk, "status": "Draft"} if amending else disk     # the next amendment of an issued PO is prepared and approved again, like a new one
        if amending:
            d["status"], d["acceptance_date"] = "Draft", ""
        first = "Draft" if kind == "vendor_po" else "Received"
        want = self._status_kept(kind, d, base_, first, "set_vendor_status")
        if d.get("so_id"):                  # bill-to entity comes from the sales order and cannot differ
            so = s.get_doc("orders", d["so_id"])
            if so:
                d["entity_id"] = so.get("entity_id") or d.get("entity_id")
                d["so_no"] = so.get("doc_no") or d.get("so_no")
        self._stamp_project(d, disk)
        purchase.ensure_line_ids(d)
        d["tax_mode"] = self._vendor_tax(d)
        res = calc.compute(d)
        d["totals"] = {x: res[x] for x in ("subtotal", "overall_discount", "taxable", "total_tax", "round_off",
                                           "grand_total")}
        if kind == "vendor_po":
            so = s.get_doc("orders", d["so_id"]) if d.get("so_id") else None
            others = [x for x in s.load_docs("purchase", None)[0] if x.get("so_id") == d.get("so_id")] if so else []
            chk = purchase.po_checks(d, so, others, self._min_margin())
            if disk and not amending and (disk.get("status") or "Draft") != "Draft":
                self._still_the_same("vendor_po", d, disk, "Create a new one." if disk["status"] == "Cancelled" else "Select Amend to change it.")
            self._pre_save("vendor_po", d, base_, chk)
        if not d.get("doc_no"):
            d["doc_no"] = self._allocate(kind, d.get("entity_id"), d.get("date") or date.today().isoformat())
            d["fy"] = calc.financial_year(d.get("date") or date.today().isoformat())
        if amending:
            base = re.sub(r"-A\d+$", "", d["doc_no"])
            d["doc_no"] = f"{base}-A{d['amendment']}"
        saved = s.save_doc(k["folder"], d, expected_version, force, k["label"])
        self._local.set(last_entity=saved.get("entity_id"))
        if want:
            self._then(type(self).set_vendor_status(self, kind, saved["id"], want, {}))
            saved = s.get_doc(k["folder"], saved["id"])
        return saved

    @api_method
    def set_vendor_status(self, kind, did, status, extra=None):
        k = self._vk(kind)
        if status not in k["statuses"]:
            raise StorageError("Unknown status")
        d = self._store.get_doc(k["folder"], did)
        if not d:
            raise StorageError("Not found.")
        if kind == "vendor_po" and status == "Draft" and d.get("status") not in (None, "Draft"):
            raise StorageError("An issued PO cannot go back to Draft. Use Amend to change it.")
        if kind == "vendor_po":
            msg = approvals.check_move("vendor_po", d.get("status") or "Draft", status, users.has(self._roles(), "reopen"))
            if msg:
                raise StorageError(msg)
            if status == "Issued" and not approvals.is_clear(d):
                raise StorageError(approvals.blocked_msg("vendor_po", d, "issue it to the vendor"))
        d["status"] = status
        for f in ("acceptance_date", "status_reason", "delivered_on"):
            if (extra or {}).get(f) is not None:
                v = str(extra[f]).strip()
                if f != "status_reason" and v and not _valid_date(v):
                    raise StorageError("That is not a date.")
                d[f] = v[:300]
        if kind == "vendor_po" and status == "Issued" and not d.get("issued_on"):
            d["issued_on"] = date.today().isoformat()
        saved = self._store.save_doc(k["folder"], d, None, True, k["label"])
        if kind == "vendor_po" and status == "Issued" and saved.get("vq_id"):      # the choice is made when the order goes out, not while it is a draft
            vq = self._store.get_doc("vendor_quotes", saved["vq_id"])
            if vq and vq.get("status") != "Selected":
                self._store.touch_doc("vendor_quotes", vq["id"], status="Selected")
        return self._vendor_summary(saved, {}, date.today().isoformat())

    @api_method
    def delete_vendor_doc(self, kind, did):
        k = self._vk(kind)
        d = self._store.get_doc(k["folder"], did) or {}
        if kind == "vendor_po" and (d.get("status") not in (None, "Draft") or d.get("issued_on")):
            raise StorageError("This PO was issued to the vendor: cancel it instead of deleting (the number stays used).")
        if kind == "vendor_quote":
            used = [p.get("doc_no") for p in self._store.load_docs("purchase", None)[0]
                    if p.get("vq_id") == did and p.get("status") != "Cancelled"]
            if used:
                raise StorageError("POs were raised from this quotation (" + ", ".join(used) + "); mark it "
                                   "Rejected instead of deleting.")
        self._store.delete_doc(k["folder"], did)
        return True

    @api_method
    def amend_vendor_po(self, did):
        d = self._store.get_doc("purchase", did)
        if not d:
            raise StorageError("PO not found.")
        if d.get("status") == "Cancelled":
            raise StorageError("A cancelled PO cannot be amended.")
        if (d.get("status") or "Draft") == "Draft":
            raise StorageError("This PO is still a draft, so change it directly. An amendment applies only to a PO issued to the vendor.")
        return purchase.amend(d, self._uname())

    @api_method
    def compare_vendor_quotes(self, ids):
        vqs = [self._store.get_doc("vendor_quotes", i) for i in ids]
        vqs = [v for v in vqs if v]
        if len(vqs) < 1:
            raise StorageError("Select the vendor quotes to compare.")
        so_ids = {v.get("so_id") for v in vqs if v.get("so_id")}
        so = self._store.get_doc("orders", so_ids.pop()) if len(so_ids) == 1 else None
        res = purchase.compare(vqs, so)
        res["so_no"] = so.get("doc_no") if so else ""
        res["min_margin"] = self._min_margin()
        return res

    @api_method
    def create_pos_from_award(self, ids, awards):
        """One Draft PO per vendor quotation that was awarded at least one line."""
        vqs = [self._store.get_doc("vendor_quotes", i) for i in ids]
        if not all(vqs):
            raise StorageError("One of these vendor quotations is not available. Open the comparison again, so that each line is assigned to the correct vendor.")
        groups = purchase.awarded_pos(vqs, awards)
        made = []
        for col, line_ids in sorted(groups.items()):
            vq = vqs[col]
            ent = self._entity(vq.get("entity_id"))
            po = purchase.blank_po(ent, self._app_settings())
            so = self._store.get_doc("orders", vq["so_id"]) if vq.get("so_id") else None
            if so:
                po = purchase.from_order(po, so, [])
            po = purchase.po_from_vq(po, vq, line_ids)
            r = type(self).save_vendor_doc(self, "vendor_po", po)
            if not r["ok"]:
                raise StorageError(r["error"])
            made.append({"id": r["data"]["id"], "doc_no": r["data"]["doc_no"], "vendor": (vq.get("vendor") or {}).get("name"),
                         "lines": len(line_ids)})
        return made

    @api_method
    def vendor_po_checks(self, d):
        d = self._as_vendor_doc(d)
        so = self._store.get_doc("orders", d["so_id"]) if d.get("so_id") else None
        others = [p for p in self._store.load_docs("purchase", None)[0] if p.get("so_id") == d.get("so_id")] if so else []
        res = purchase.po_checks(d, so, others, self._min_margin())
        if d.get("vq_id"):
            vq = self._store.get_doc("vendor_quotes", d["vq_id"])
            if vq and vq.get("valid_until") and vq["valid_until"] < (d.get("date") or date.today().isoformat()):
                res["warnings"].append({"level": "warn", "msg": f"Vendor quotation {vq.get('doc_no')} expired on "
                                                                f"{vq['valid_until']}: confirm the rates."})
        return res

    @api_method
    def document_checks(self, kind, d):
        """The Checks box of the editor: what is needed before saving, before issue, and what to look at. kind: as on screen (ui, S.kind)."""
        d = copy.deepcopy(d)
        if kind in ("vq", "po"):
            d = self._as_vendor_doc(d)
            out, lines = formchecks.needed(kind, d), {}
            if wrong := purchase.clean_work(d) if kind == "po" else "":
                out.append({"level": "error", "msg": wrong, "field": "retention_pct"})
            if kind == "po":
                r = type(self).vendor_po_checks(self, d)
                if not r["ok"]:
                    raise StorageError(r["error"])
                out += [w for w in r["data"]["warnings"] if not w.get("party")]
                lines = r["data"]["lines"]
            return {"warnings": out, "lines": lines}
        if kind not in ("quote", "so", "pi", "inv", "cn"):
            raise StorageError("Unknown document type")
        out = formchecks.needed(kind, d)
        if kind in ("inv", "cn"):
            what = {"inv": "invoice", "cn": "credit_note"}[kind]
            d["kind"] = what
            self._bill_totals(d)
            try:
                if kind == "inv":
                    self._check_advances(d)
                elif d.get("inv_id"):
                    self._check_credit(d)
            except StorageError as e:
                out.append({"level": "error", "msg": str(e), "field": ""})
            r = type(self).bill_checks(self, what, d)
            if not r["ok"]:
                raise StorageError(r["error"])
            out += [{"level": "issue", "msg": m, "field": ""} for m in r["data"]["errors"] if m != "Customer name is missing."]
            out += [{"level": "warn", "msg": m, "field": ""} for m in r["data"]["warnings"]]
        return {"warnings": out, "lines": {}}

    # ---------------- purchase order / work order PDF
    def _po_pdf_doc(self, d):
        """A vendor PO as it is printed: its number, the customer's PO it is for, and its own terms put together."""
        q = copy.deepcopy(d)
        if (q.get("vendor") or {}).get("name"):
            q["customer"] = q["vendor"]
        q["quote_no"] = d.get("doc_no") or "DRAFT (number on save)"
        work = purchase.is_work(d)
        so = self._store.get_doc("orders", d["so_id"]) if d.get("so_id") else None
        if so and so.get("cust_po_no"):
            q["_customer_po"] = so["cust_po_no"] + (f", {_pdf_date(so['cust_po_date'])}" if so.get("cust_po_date") else "")
        terms = []
        said = r"\s*(payment|late delivery|delay)\s*:" if work and d.get("penalty") else r"\s*(payment|late delivery)\s*:"      # printed above from their own boxes
        if d.get("payment_terms"):
            terms.append("Payment: " + d["payment_terms"])
        if work:
            terms.append(f"Type of work: {d['work_type']}. Retention: {d.get('retention_pct') or 0}% of the value of each bill, without GST.")
        if d.get("penalty"):
            terms.append(f"{'Delay' if work else 'Late delivery'}: " + d["penalty"])
        for t in d.get("terms") or []:
            if str(t).strip() and not re.match(said, str(t), re.I):
                terms.append(t)
        q["terms"] = terms
        q["tax_mode"] = self._vendor_tax(d)
        return q

    @api_method
    def export_vendor_po_pdf(self, did, open_after=True):
        from core.pdfgen import generate_pdf
        d = self._store.get_doc("purchase", did)
        if not d:
            raise StorageError("Save the PO first.")
        if not approvals.is_clear(d):
            raise StorageError(approvals.blocked_msg("vendor_po", d, "save its PDF or send it"))
        self._with_fonts(d)
        q = self._po_pdf_doc(d)
        ent = self._entity(d.get("entity_id"))
        logo = self._store.p("logos", ent["logo"]) if ent.get("logo") else None
        sig = self._store.p("logos", ent["signature"]) if ent.get("signature") else None
        folder = self._store.p("purchase_pdf", fy_folder(d.get("fy") or calc.financial_year(d.get("date"))))
        os.makedirs(folder, exist_ok=True)
        name = safe_filename(f"{(d.get('doc_no') or 'DRAFT').replace('/', '-')} - "
                             f"{(d.get('vendor') or {}).get('name', '')}") + ".pdf"
        out = os.path.join(folder, name)
        tmp = os.path.join(folder, f".~{uuid.uuid4().hex[:8]}.pdf")
        info = generate_pdf(q, ent, tmp, logo_path=logo, signature_path=sig)
        try:
            os.replace(tmp, out)
        except PermissionError:
            base, ext = os.path.splitext(out)
            out = f"{base} ({datetime.now().strftime('%H%M%S')}){ext}"
            os.replace(tmp, out)
        rel = os.path.relpath(out, self._store.root)
        if d.get("pdf") != rel:
            self._store.touch_doc("purchase", did, pdf=rel)
        if open_after:
            open_with_os(out)
        return {"path": out, "orientation": info["orientation"]}

    # ---------------- vendor document files (vendor's quotation, signed PO acceptance...)
    @staticmethod
    def _must(d, what="document"):
        """A document the person is acting on must still exist (it may have been deleted on another PC)."""
        if not d:
            raise StorageError(f"This {what} no longer exists: it may have been deleted on another PC. Refresh the page and try again.")
        return d

    def _vdir(self, kind, d):
        self._must(d)
        k = self._vk(kind)
        name = d.get("att_folder") or (folder_name(d["doc_no"]) if d.get("doc_no") else d["id"])
        p = self._store.p(k["files"], name)
        os.makedirs(p, exist_ok=True)
        if not d.get("att_folder"):
            self._store.touch_doc(k["folder"], d["id"], att_folder=name)
        return p

    @api_method
    def attach_vendor_file(self, kind, did, filename, b64, role=""):
        k = self._vk(kind)
        d = self._store.get_doc(k["folder"], did)
        if not d:
            raise StorageError("Save first, then attach files.")
        raw = _b64decode(b64.split(",")[-1])
        if len(raw) > 40 * 1024 * 1024:
            raise StorageError("File is larger than 40 MB.")
        base, ext = self._file_kind(filename)
        prefix = {"vendor_quote": "Vendor quotation - ", "po_acceptance": "Signed PO acceptance - "}.get(role, "")
        if prefix:
            base = prefix + (d.get("vendor_ref_no") or (d.get("vendor") or {}).get("name") or base)
        folder = self._vdir(kind, d)
        name = safe_filename(base, 70) + ext.lower()
        n = 1
        while os.path.exists(os.path.join(folder, name)):
            n += 1
            name = f"{safe_filename(base, 66)} ({n}){ext.lower()}"
        tmp = os.path.join(folder, f".~{uuid.uuid4().hex[:6]}")
        with open(tmp, "wb") as f:
            f.write(raw)
        os.replace(tmp, os.path.join(folder, name))
        d = self._store.get_doc(k["folder"], did)
        atts = list(d.get("attachments") or [])
        if role:
            for a in atts:
                if a.get("role") == role:
                    a["role"] = role + "_previous"
        atts.append({"name": name, "label": filename, "size": len(raw), "added_by": self._uname(),
                     "added_at": now_iso(), "role": role or ""})
        self._store.touch_doc(k["folder"], did, attachments=atts)
        return atts

    @api_method
    def open_vendor_file(self, kind, did, name):
        d = self._store.get_doc(self._vk(kind)["folder"], did)
        p = file_in(self._vdir(kind, d), name)
        if not p:
            raise StorageError("File not found on the main PC.")
        open_with_os(p)
        return True

    @api_method
    def remove_vendor_file(self, kind, did, name):
        k = self._vk(kind)
        d = self._store.get_doc(k["folder"], did)
        p = file_in(self._vdir(kind, d), name)
        if p:
            os.makedirs(self._bin(did), exist_ok=True)
            os.replace(p, os.path.join(self._bin(did), f"{uuid.uuid4().hex[:6]}-{os.path.basename(p)}"))
        atts = [a for a in (d.get("attachments") or []) if a.get("name") != name]
        self._store.touch_doc(k["folder"], did, attachments=atts)
        return atts

    @api_method
    def open_vendor_folder(self, kind, did):
        d = self._store.get_doc(self._vk(kind)["folder"], did)
        open_with_os(self._vdir(kind, d))
        return True

    @api_method
    def vendor_lookup(self):
        if not any(users.can(self._roles(), k) for k in ("masters", "vq", "po", "vbill", "vpay")):
            return []
        recs = self._store.load_docs("masters/vendors", None)[0]
        seen, out = set(), []
        for r in sorted(recs, key=lambda x: masters.norm(x.get("name"))):
            out.append({k: r.get(k, "") for k in ("name", "contact", "phone", "email", "address", "gstin", "state_code",
                                                   "payment_terms")})
            seen.add(masters.customer_key(r.get("name")))
        for kind in ("vendor_quotes", "purchase"):        # vendors typed on documents but not saved to the list
            for d in sorted(self._store.load_docs(kind, None)[0], key=lambda x: x.get("updated_at") or "", reverse=True):
                v = d.get("vendor") or {}
                if v.get("name") and masters.customer_key(v["name"]) not in seen:
                    seen.add(masters.customer_key(v["name"]))
                    out.append({k: v.get(k, "") for k in ("name", "contact", "phone", "email", "address", "gstin",
                                                          "state_code")})
        return out
