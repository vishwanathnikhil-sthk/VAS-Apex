"""Apex API: Sales orders, order PDF and attachments, masters.
Part of class Api (main.py); moved from main.py in v5.2.2 without changes to behaviour."""
from collections import Counter

from api.base import (D, StorageError, gstin_or_fail, _b64decode, _valid_date, api_method, approvals, billing, calc, copy, date, q_status, re,
    file_in, datetime, folder_name, fy_folder, importer, insight, masters, now_iso, open_with_os, orders, os, safe_filename,
    series_mod, users, uuid, v43)  # noqa: F401


class OrdersMixin:

    # ---------------- sales orders
    def _linked_docs(self):
        """so_id -> [documents raised from that order] (vendor POs, proformas, invoices, RA bills...)."""
        out = {}
        for f in self.LINKED_FOLDERS:
            for d in self._store.load_docs(f, None)[0]:
                if d.get("so_id"):
                    out.setdefault(d["so_id"], []).append(d)
        return out

    def _order_summary(self, o, linked):
        st = orders.line_status(o, linked)
        t = o.get("totals") or {}
        cu = o.get("customer") or {}
        return {"id": o["id"], "doc_no": o.get("doc_no") or "", "date": o.get("date") or "",
                "status": o.get("status") or "Open", "display_status": orders.display_status(o, st), "approval": (o.get("approval") or {}).get("state") or "none", "status_by": o.get("status_by") or "", "status_at": o.get("status_at") or "",
                "entity_id": o.get("entity_id") or "", "customer": cu.get("name") or "",
                "subject": o.get("subject") or "", "cust_po_no": o.get("cust_po_no") or "",
                "cust_po_date": o.get("cust_po_date") or "", "quote_no": o.get("quote_no") or "",
                "quote_id": o.get("quote_id") or "", "amendment": o.get("amendment") or 0,
                "taxable": t.get("taxable") or "0", "grand_total": t.get("grand_total") or "0",
                "billed_value": st["totals"]["billed_value"], "balance_value": st["totals"]["balance_value"],
                "delivery_date": o.get("delivery_date") or "", "linked": len(linked),
                "cust_po_file": next((a.get("name") for a in (o.get("attachments") or [])
                                      if a.get("role") == "customer_po"), ""),
                "pdf": o.get("pdf") or "",
                "created_by": o.get("created_by") or "", "updated_at": o.get("updated_at") or "",
                "fy": calc.financial_year(o.get("date") or date.today().isoformat()),
                "duplicate_no": bool(o.get("_duplicate_no")), "conflict_copy": bool(o.get("_conflict_copy"))}

    def _gen_memo(self, key, build, cp=copy.deepcopy):
        """v4.2 (C4 G6): keep a result until any document on the main PC changes (store.gen)"""
        m = self.__dict__.setdefault("_memo", {})
        g = (self._store.root, self._store.gen)
        hit = m.get(key)
        if hit and hit[0] == g:
            return cp(hit[1])
        val = build()
        if self._store.gen == g[1]:               # nothing changed while it was being built
            m[key] = (g, val)
            if len(m) > 64:
                for k in list(m)[:16]:
                    m.pop(k, None)
        return cp(val)

    @api_method
    def list_orders(self):
        def build():
            docs, issues = self._store.load_docs("orders", "doc_no", "sales order")
            linked = self._linked_docs()
            rows = [self._order_summary(o, linked.get(o["id"], [])) for o in docs]
            rows.sort(key=lambda r: (r["date"], r["doc_no"]), reverse=True)
            return {"rows": rows, "issues": issues}
        self._store.load_docs("orders", "doc_no", "sales order")      # notices a change before the memo is asked
        for f in self.LINKED_FOLDERS:
            self._store.load_docs(f, None)
        return self._gen_memo(("list_orders",), build, lambda v: {"rows": [dict(r) for r in v["rows"]], "issues": list(v["issues"])})

    @api_method
    def new_order(self, entity_id=None):
        eid = entity_id or self._local.get("last_entity") or "VA"
        return orders.blank(self._entity(eid), self._app_settings())

    @api_method
    def order_from_quote(self, qid, new_anyway=False):
        """new_anyway: the customer split the work into more than one PO - make another order from the same
        quotation (the quotation then points at the newest order; every order keeps its quote link)."""
        q = self._store.get_quote(qid)
        if not q:
            raise StorageError("Quotation not found.")
        if not approvals.is_clear(q):
            raise StorageError(approvals.blocked_msg("quote", q, "create a sales order from it"))
        if not new_anyway and q.get("so_id") and self._store.get_doc("orders", q["so_id"]):
            others = [o.get("doc_no") for o in self._store.load_docs("orders", None)[0] if o.get("quote_id") == qid]
            return {"existing": q["so_id"], "doc_no": q.get("so_no") or "", "all": [x for x in others if x]}
        return {"order": orders.from_quote(q, self._entity(q.get("entity_id")), self._app_settings())}

    @api_method
    def get_order(self, oid):
        o = self._store.get_doc("orders", oid)
        if not o:
            raise StorageError("Sales order not found (it may have been deleted by a colleague).")
        o["_entity_locked"] = any(x.get("kind") != "vendor_quote" for x in self._linked_docs().get(oid, []))
        self._link_master(o, "customer", False)
        o["_handoff"] = {"purchase": insight.handoff(o, "purchase"), "billing": insight.handoff(o, "billing")}
        return o

    @api_method
    def save_order(self, o, expected_version=None, force=False):
        s = self._store
        o = copy.deepcopy(o)
        o["kind"] = "sales_order"
        if not str((o.get("customer") or {}).get("name") or "").strip():
            raise StorageError("Enter the customer name before saving the order.")
        gstin_or_fail(o.get("customer"), "Customer")
        if wrong := billing.wrong_pct(o):
            raise StorageError(wrong)
        disk = s.get_doc("orders", o["id"]) if o.get("id") else None
        if o.get("id"):
            if disk and disk.get("entity_id") != o.get("entity_id") and \
                    any(x.get("kind") != "vendor_quote" for x in self._linked_docs().get(o["id"], [])):
                raise StorageError("The executing company is locked: documents have already been raised from this "
                                   "order with its GSTIN and number series.")
        for f in ("doc_no", "fy", "pdf"):                       # given by Apex, never by the screen
            o[f] = (disk or {}).get(f) or ""
        finished = (disk or {}).get("status") in ("Closed", "Cancelled")
        want = self._status_kept("order", o, disk, "Open", "set_order_status")
        if o.get("quote_id") and o["quote_id"] != (disk or {}).get("quote_id"):
            q = s.get_quote(o["quote_id"])
            if not q:
                raise StorageError("The quotation of this order is not available. Remove the link, or select another.")
            if q_status(q) in ("Lost", "Cancelled", "Revised"):
                raise StorageError(f"Quotation {q.get('quote_no') or ''} is {q_status(q).lower()}, so an order cannot be made from it.")
            if not approvals.is_clear(q):
                raise StorageError(approvals.blocked_msg("quote", q, "create a sales order from it"))
        if o.get("id"):
            if disk:   # attachments are managed by attach/remove only, never overwritten by an editor save
                o["attachments"] = disk.get("attachments") or []
                if disk.get("att_folder"):
                    o["att_folder"] = disk["att_folder"]
        self._stamp_project(o, disk)
        orders.ensure_line_ids(o)
        if not disk:                                            # a line belongs to one order: a new order never shares its lines with another
            used = {x.get("line_id") for d in s.load_docs("orders", "doc_no", "order")[0] if d.get("id") != o.get("id") for x in d.get("items") or []}
            for x in o.get("items") or []:
                if x.get("line_id") in used:
                    x["line_id"] = orders.new_line_id()
        o["tax_mode"] = self._tax_mode(o)
        res = calc.compute(o)
        o["totals"] = {k: res[k] for k in ("subtotal", "overall_discount", "taxable", "total_tax", "round_off",
                                           "grand_total")}
        if finished:
            self._still_the_same("order", o, disk, "Open it again first." if disk["status"] == "Closed" else "Create a new one.")
        self._pre_save("order", o, disk)
        if not o.get("doc_no"):
            o["doc_no"] = self._allocate("sales_order", o.get("entity_id"), o.get("date") or date.today().isoformat())
            o["fy"] = calc.financial_year(o.get("date") or date.today().isoformat())
        saved = s.save_doc("orders", o, expected_version, force, "sales order")
        if saved.get("quote_id"):
            q = s.get_quote(saved["quote_id"])
            if q and (q.get("so_id") != saved["id"] or q.get("status") != "Won"):
                s.touch_quote(saved["quote_id"], so_id=saved["id"], so_no=saved["doc_no"], status="Won",
                              po_ref=q.get("po_ref") or saved.get("cust_po_no") or "")
        self._local.set(last_entity=saved.get("entity_id"))
        if want:
            self._then(type(self).set_order_status(self, saved["id"], want, str(o.get("status_reason") or "")))
            saved = s.get_doc("orders", saved["id"])
        return saved

    @api_method
    def amend_order(self, oid):
        o = self._store.get_doc("orders", oid)
        if not o:
            raise StorageError("Sales order not found.")
        return orders.amend(o, self._uname())

    @api_method
    def set_order_status(self, oid, status, reason=""):
        if status not in orders.STATUSES:
            raise StorageError("Unknown status")
        with self._store.lock("issue"):                          # nothing is issued against it while it is being cancelled
            return self._set_order_status(oid, status, reason)

    def _set_order_status(self, oid, status, reason):
        o = self._must(self._store.get_doc("orders", oid), "order")
        msg = approvals.check_move("order", o.get("status"), status, users.has(self._roles(), "reopen"))
        if msg:
            raise StorageError(msg)
        if status == "Cancelled":
            self._order_free(o)
        self._note_status(o, copy.deepcopy(o), status, reason)
        o["status"] = status
        if reason:
            o["status_reason"] = reason
        return self._store.save_doc("orders", o, None, True, "sales order")

    def _order_free(self, o):
        """An order with live documents is not cancelled from under them: they are cancelled, credited or refunded first, or the order is closed."""
        live = {"invoice": ("Issued",), "ra_bill": ("Issued",), "vendor_po": ("Issued", "Accepted", "Partly delivered", "Delivered", "Closed"), "delivery_challan": ("Issued", "Delivered"), "goods_receipt": ("Recorded",)}
        notes = Counter(b.get("inv_id") for b in self._all_bills() if b.get("kind") == "credit_note" and b.get("status") == "Issued")
        credited = {i for i, n in notes.items() if D(self._credit_left({"inv_id": i})) < n}      # in full; each note may have been rounded down by less than a rupee
        names = [d.get("doc_no") or "" for d in self._linked_docs().get(o["id"], []) if d.get("status") in live.get(d.get("kind"), ()) and d["id"] not in credited]
        names += [r.get("doc_no") or "" for r in self._all_receipts() if r.get("so_id") == o["id"] and r.get("status") != "Cancelled" and D(billing.receipt_balance(r, self._all_bills())) > 0]
        if names:
            raise StorageError(f"This order has documents in use: {', '.join(names[:6])}{' and others' if len(names) > 6 else ''}. Cancel, credit or refund them first. If the remaining work is not to be executed, set the order to Closed.")

    @api_method
    def delete_order(self, oid):
        if self._linked_docs().get(oid):
            raise StorageError("Documents have been raised from this order; cancel it instead of deleting.")
        o = self._store.get_doc("orders", oid)
        if o and o.get("quote_id"):
            q = self._store.get_quote(o["quote_id"])
            if q and q.get("so_id") == oid:
                self._store.touch_quote(o["quote_id"], so_id="", so_no="")
        self._store.delete_doc("orders", oid)
        return True

    @api_method
    def compare_order(self, o, quote_id=None):
        qid = quote_id or o.get("quote_id")
        if not qid:
            raise StorageError("This order is not linked to a quotation. Select one to compare with.")
        q = self._store.get_quote(qid)
        if not q:
            raise StorageError("The linked quotation was not found.")
        o = copy.deepcopy(o)
        o["tax_mode"] = self._tax_mode(o)
        q = copy.deepcopy(q)
        q["tax_mode"] = self._tax_mode(q)
        res = orders.compare(q, o)
        res["quote_no"] = q.get("quote_no") or ""
        return res

    @api_method
    def order_view(self, oid):
        o = self._store.get_doc("orders", oid)
        if not o:
            raise StorageError("Sales order not found.")
        linked = self._linked_docs().get(oid, [])
        st = orders.line_status(o, linked)
        q = self._store.get_quote(o["quote_id"]) if o.get("quote_id") else None
        docs = [{"id": d["id"], "kind": d.get("kind"), "label": series_mod.DOC_LABEL.get(d.get("kind"), d.get("kind")),
                 "doc_no": d.get("doc_no") or "", "date": d.get("date") or "", "status": d.get("status") or "",
                 "total": (d.get("totals") or {}).get("grand_total") or "0"} for d in linked if d.get("kind") != "receipt"]
        docs.sort(key=lambda x: (x["date"], x["doc_no"]))
        bills = self._all_bills()
        rec = {r["id"]: r for r in billing.receivables(bills, self._all_receipts())}
        for x in docs:
            if x["id"] in rec:
                x["balance"], x["pay_status"] = rec[x["id"]]["balance"], rec[x["id"]]["pay_status"]
            if x["kind"] == "ra_bill":
                x["total"] = next(((b.get("abstract") or {}).get("net_payable") or x["total"] for b in bills
                                   if b["id"] == x["id"]), x["total"])
        docs += [{"id": r["id"], "kind": "receipt", "label": "Payment received", "doc_no": r.get("doc_no") or "",
                  "date": r.get("date") or "", "status": r.get("status") or "", "total": r.get("amount") or "0"}
                 for r in self._all_receipts() if r.get("so_id") == oid]
        docs.sort(key=lambda x: (x["date"], x["doc_no"]))
        return {"order": o, "summary": self._order_summary(o, linked), "lines": st, "docs": docs,
                "ra": billing.ra_ledgers(oid, bills, self._all_receipts()),
                "entity_locked": any(x.get("kind") != "vendor_quote" for x in linked),
                "quote": self._summary(q) if q else None}

    # ---------------- sales order PDF
    def _order_pdf_doc(self, o):
        """An order as it is printed: its number with the amendment, and its own terms put together."""
        q = copy.deepcopy(o)
        q["quote_no"] = (o.get("doc_no") or "DRAFT (number on save)") + (f" (Amendment {o['amendment']})" if o.get("amendment") else "")
        terms = []
        if o.get("payment_terms"):
            terms.append("Payment: " + o["payment_terms"])
        if o.get("retention_pct"):
            terms.append(f"Retention: {o['retention_pct']}% of each bill, released after completion and the defect liability period.")
        if o.get("mob_adv_pct"):
            terms.append(f"Mobilisation advance: {o['mob_adv_pct']}%, recovered proportionately from each bill.")
        if o.get("ld_clause"):
            terms.append("Liquidated damages: " + o["ld_clause"])
        terms += [t for t in (o.get("terms") or []) if str(t).strip()]
        q["terms"] = terms
        return q

    @api_method
    def export_order_pdf(self, oid, open_after=True):
        from core.pdfgen import generate_pdf
        o = self._store.get_doc("orders", oid)
        if not o:
            raise StorageError("Save the order first.")
        self._with_fonts(o)
        o["tax_mode"] = self._tax_mode(o)
        q = self._order_pdf_doc(o)
        ent = self._entity(o.get("entity_id"))
        logo = self._store.p("logos", ent["logo"]) if ent.get("logo") else None
        sig = self._store.p("logos", ent["signature"]) if ent.get("signature") else None
        folder = self._store.p("order_pdf", fy_folder(o.get("fy") or calc.financial_year(o.get("date"))))
        os.makedirs(folder, exist_ok=True)
        name = safe_filename(f"{(o.get('doc_no') or 'DRAFT').replace('/', '-')}"
                             f"{'-A' + str(o['amendment']) if o.get('amendment') else ''} - "
                             f"{(o.get('customer') or {}).get('name', '')}") + ".pdf"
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
        if o.get("pdf") != rel:
            self._store.touch_doc("orders", oid, pdf=rel)
        if open_after:
            open_with_os(out)
        return {"path": out, "orientation": info["orientation"]}

    # ---------------- order attachments (customer PO PDF, etc.)
    def _att_dir(self, oid, order=None):
        """2 Sales Orders/Attachments/UNT-SO-26-27-001/ - named after the order number, fixed once made."""
        o = order or self._store.get_doc("orders", oid) or {}
        name = o.get("att_folder") or (folder_name(o["doc_no"]) if o.get("doc_no") else oid)
        p = self._store.p("order_files", name)
        os.makedirs(p, exist_ok=True)
        if o.get("id") and not o.get("att_folder"):
            self._store.touch_doc("orders", o["id"], att_folder=name)
        return p

    @api_method
    def attach_order_file(self, oid, filename, b64, role=""):
        o = self._store.get_doc("orders", oid)
        if not o:
            raise StorageError("Save the order first, then attach files.")
        raw = _b64decode(b64.split(",")[-1])
        if len(raw) > 40 * 1024 * 1024:
            raise StorageError("File is larger than 40 MB.")
        base, ext = self._file_kind(filename)
        if role == "customer_po":     # the customer's PO itself: easy to recognise in the folder
            base = "Customer PO - " + (o.get("cust_po_no") or base)
        name = safe_filename(base, 70) + ext.lower()
        folder = self._att_dir(oid, o)
        n = 1
        while os.path.exists(os.path.join(folder, name)):
            n += 1
            name = f"{safe_filename(base, 66)} ({n}){ext.lower()}"
        tmp = os.path.join(folder, f".~{uuid.uuid4().hex[:6]}")
        with open(tmp, "wb") as f:
            f.write(raw)
        os.replace(tmp, os.path.join(folder, name))
        o = self._store.get_doc("orders", oid)
        atts = list(o.get("attachments") or [])
        if role == "customer_po":     # a revised PO replaces the reference copy; the earlier one stays as history
            for a in atts:
                if a.get("role") == "customer_po":
                    a["role"] = "customer_po_previous"
        atts.append({"name": name, "label": filename, "size": len(raw), "added_by": self._uname(),
                     "added_at": now_iso(), "role": role or "", "po_no": o.get("cust_po_no") or ""})
        self._store.touch_doc("orders", oid, attachments=atts)
        return atts

    @api_method
    def open_attachment(self, oid, name):
        p = file_in(self._att_dir(oid), name)
        if not p:
            raise StorageError("File not found on the main PC.")
        open_with_os(p)
        return True

    @api_method
    def open_order_folder(self, oid):
        open_with_os(self._att_dir(oid))
        return True

    FILE_KINDS = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp", ".heic", ".doc", ".docx", ".xls", ".xlsx", ".xlsm", ".csv", ".txt", ".rtf", ".ppt", ".pptx", ".odt", ".ods", ".dwg", ".dxf", ".zip", ".eml", ".msg"}

    def _file_kind(self, filename):
        """(name, ending) of a file a person attaches. Pages and programs are not taken, because opening one could run it."""
        base, ext = os.path.splitext(os.path.basename(str(filename or "").replace("\\", "/")))
        ext = ext.lower().strip()
        if ext not in self.FILE_KINDS:
            raise StorageError("This kind of file cannot be attached. Use a PDF, a picture, a Word or Excel file, a drawing, an email or a zip.")
        return base, ext

    def _bin(self, did):
        """Where the files taken off one document are kept. Each document has its own place, so another's file cannot come back here."""
        return self._store.p("backups", "_removed_attachments", re.sub(r"[^A-Za-z0-9_-]", "", str(did))[:64] or "x")

    def _restore_removed(self, name, dest_dir, did):
        """Undo of "remove attachment": the newest backup copy of this file goes back where it was."""
        bdir = self._bin(did)
        file_in(bdir, name)                                    # refuses anything but one plain name
        base = name
        cands = [f for f in (os.listdir(bdir) if os.path.isdir(bdir) else []) if len(f) > 7 and f[7:] == base and f[6] == "-"]
        if not cands:
            raise StorageError("The backup copy of this file was not found, so it cannot be restored.")
        newest = max(cands, key=lambda f: os.path.getmtime(os.path.join(bdir, f)))
        os.makedirs(dest_dir, exist_ok=True)
        target = os.path.join(dest_dir, base)
        if os.path.exists(target):
            raise StorageError(f"A file called {base} is already attached.")
        os.replace(os.path.join(bdir, newest), target)

    @api_method
    def restore_attachment(self, oid, entry):
        with self._lock:
            o = self._must(self._store.get_doc("orders", oid), "order")
            if not isinstance(entry, dict):
                raise StorageError("That file could not be found in the removed files.")
            self._restore_removed(entry.get("name", ""), self._att_dir(oid), oid)
            atts = [a for a in (o.get("attachments") or []) if a.get("name") != entry.get("name")] + [entry]
            self._store.touch_doc("orders", oid, attachments=atts)
            return atts

    @api_method
    def restore_vendor_file(self, kind, did, entry):
        with self._lock:
            k = self._vk(kind)
            d = self._must(self._store.get_doc(k["folder"], did))
            if not isinstance(entry, dict):
                raise StorageError("That file could not be found in the removed files.")
            self._restore_removed(entry.get("name", ""), self._vdir(kind, d), did)
            atts = [a for a in (d.get("attachments") or []) if a.get("name") != entry.get("name")] + [entry]
            self._store.touch_doc(k["folder"], did, attachments=atts)
            return atts

    @api_method
    def remove_attachment(self, oid, name):
        o = self._must(self._store.get_doc("orders", oid), "order")
        atts = [a for a in (o.get("attachments") or []) if a.get("name") != name]
        p = file_in(self._att_dir(oid), name)
        if p:
            os.makedirs(self._bin(oid), exist_ok=True)
            os.replace(p, os.path.join(self._bin(oid), f"{uuid.uuid4().hex[:6]}-{os.path.basename(p)}"))
        self._store.touch_doc("orders", oid, attachments=atts)
        return atts

    # ---------------- masters
    def _sell_docs(self, quotes=None):
        quotes = quotes if quotes is not None else self._store.load_all_quotes()[0]
        return list(quotes) + self._store.load_docs("orders", None)[0]

    def _customer_lookup(self, quotes=None):
        recs = self._store.load_docs("masters/customers", None)[0]
        rows = masters.merge_customers(recs, masters.derive_customers(self._sell_docs(quotes)))
        keep = ("name", "contact", "designation", "phone", "email", "address", "gstin", "state_code",
                "site_address", "payment_terms")
        return [{k: r.get(k, "") for k in keep} for r in rows]

    def _known_customer(self, name):
        """What the customer list knows of this customer, without the empty fields; {} for a new one."""
        key = masters.customer_key(name)
        r = next((x for x in self._customer_lookup() if key and masters.customer_key(x["name"]) == key), {})
        return {k: v for k, v in r.items() if v and k not in ("name", "site_address", "payment_terms")}

    @api_method
    def list_master(self, kind):
        k = masters.KINDS.get(kind)
        if not k:
            raise StorageError("Unknown list")
        recs, issues = self._store.load_docs(k["folder"], None, k["label"])
        if kind == "customer":
            sell = self._sell_docs()
            rows = self._gen_memo(("master", kind), lambda: masters.merge_customers(recs, masters.derive_customers(sell)),
                                  lambda v: [dict(r) for r in v])
        elif kind == "product":
            buy = self._store.load_docs("purchase", None)[0]
            sell = self._sell_docs()
            rows = self._gen_memo(("master", kind), lambda: masters.merge_products(recs, masters.derive_products(sell, buy, masters.renamed_products(recs))),
                                  lambda v: [dict(r) for r in v])
        else:
            rows = sorted(({**r, "source": "master"} for r in recs), key=lambda r: masters.norm(r.get("name")))
        if kind == "product" and not users.has(self._roles(), "see_margins"):      # v5.2.5: what things cost stays with those who may see it
            for r in rows:
                r["buy"], r["last_buy"] = [], None
        return {"rows": rows, "issues": issues}

    @staticmethod
    def _check_master(kind, rec):
        """What one entry of a list must meet, typed or imported. The state comes from the GSTIN."""
        if kind == "product":                                   # v4.2 (C4 E11): a list rate carries the date it is valid from
            if rec.get("list_rate") and v43.D(rec["list_rate"]) <= 0:
                raise StorageError("List rate: a rupee amount, for example 1250.")
            if rec.get("rate_from") and not _valid_date(rec["rate_from"]):
                raise StorageError("List rate valid from: a date (YYYY-MM-DD).")
            if rec.get("list_rate") and not rec.get("rate_from"):
                rec["rate_from"] = date.today().isoformat()
        if rec.get("gstin"):
            rec["gstin"] = rec["gstin"].upper()
            g = calc.validate_gstin(rec["gstin"])
            if g.get("state_code"):
                rec["state_code"] = g["state_code"]

    @api_method
    def save_master(self, kind, rec):
        k = masters.KINDS.get(kind)
        if not k:
            raise StorageError("Unknown list")
        rec = {f: (str(rec.get(f)) if rec.get(f) is not None else "").strip() for f, _ in k["fields"]} | \
            {"id": rec.get("id") or None, "version": rec.get("version")}
        key_field = "desc" if kind == "product" else "name"
        if not rec[key_field]:
            raise StorageError(f"Enter the {'description' if kind == 'product' else 'name'}.")
        self._check_master(kind, rec)
        mkey = masters.product_key(rec) if kind == "product" else masters.customer_key(rec["name"])
        for other in self._store.load_docs(k["folder"], None)[0]:
            okey = masters.product_key(other) if kind == "product" else masters.customer_key(other.get("name"))
            if okey == mkey and other["id"] != rec.get("id"):
                raise StorageError(f"'{rec[key_field][:60]}' is already in the {k['label']} list.")
            if kind != "product" and other["id"] != rec.get("id") and mkey in map(masters.customer_key, other.get("former") or []):
                raise StorageError(f"'{rec['name'][:60]}' is the earlier name of {other.get('name')}, and its documents carry it. Add a word that tells the two apart, such as the city.")
        if kind == "product":
            rec["key"] = mkey
        ver = rec.pop("version", None)
        was = self._store.get_doc(k["folder"], rec["id"]) if rec.get("id") else None
        if kind != "product" and was:                          # what was saved under the names it had before stays with it
            gone = [n for n in [*(was.get("former") or []), was.get("name")] if n and n != rec["name"]]
            rec["former"] = list(dict.fromkeys(gone))
        if kind == "product" and was:
            rec["former_keys"] = [k_ for k_ in dict.fromkeys([*(was.get("former_keys") or []), masters.key_of(was)]) if k_ != mkey]
        return self._store.save_doc(k["folder"], rec, ver, False, k["label"])

    @api_method
    def delete_master(self, kind, rid):
        k = masters.KINDS.get(kind)
        if not k:
            raise StorageError("Unknown list.")
        self._store.delete_doc(k["folder"], rid)
        return True

    @api_method
    def master_import_read(self, kind, filename, b64, header=None):
        raw = _b64decode(b64.split(",")[-1])
        ext = os.path.splitext(filename.lower())[1]
        if ext in (".xlsx", ".xlsm"):
            parsed = importer.parse_xlsx(raw, None)
        elif ext in (".csv", ".txt"):
            parsed = importer.parse_csv(raw)
        else:
            raise StorageError("Please choose an .xlsx or .csv file.")
        rows = [["" if v is None else str(v) for v in r] for r in parsed["rows"]]
        hr = header if isinstance(header, int) and 0 <= header < len(rows) else masters.detect_header(kind, rows)      # the row the person chose
        mapping = [masters.guess_field(kind, c) for c in rows[hr]] if rows else []
        self._mimport = rows
        opts = [{"key": f, "label": l} for f, l in masters.KINDS[kind]["fields"]]
        return {"rows": rows[:300], "total": len(rows), "header_row": hr, "mapping": mapping, "fields": opts}

    @api_method
    def master_import_apply(self, kind, header_row, mapping):
        if kind not in masters.KINDS:
            raise StorageError("Unknown list.")
        k = masters.KINDS[kind]
        recs = masters.rows_to_records(kind, getattr(self, "_mimport", []), int(header_row), mapping)
        existing = self._store.load_docs(k["folder"], None)[0]
        keyf = (lambda r: masters.product_key(r)) if kind == "product" else (lambda r: masters.customer_key(r.get("name")))
        by_key = {keyf(r): r for r in existing}
        former = {} if kind == "product" else {masters.customer_key(n): r for r in existing for n in r.get("former") or []}
        added = updated = 0
        problems = []                                            # a row that cannot be taken is named, and the others go on
        for rec in recs:
            rec.pop("rate", None)
            key = keyf(rec)
            cur = by_key.get(key)
            new = {**(cur or {}), **{f: v for f, v in rec.items() if v}}
            if new == cur:
                continue
            try:
                if not cur and key in former:
                    raise StorageError(f"This is the earlier name of {former[key].get('name')}, and its documents carry it.")
                self._check_master(kind, new)
                if kind == "product":
                    new["key"] = key
                by_key[key] = self._store.save_doc(k["folder"], new, cur.get("version") if cur else None, False, k["label"])
            except StorageError as e:
                problems.append(f"{(rec.get('name') or rec.get('desc') or '').splitlines()[0][:60]}: {e}")
                continue
            if cur:
                updated += 1
            else:
                added += 1
        return {"added": added, "updated": updated, "skipped": len(problems), "problems": problems[:50]}

    @api_method
    def product_search(self, query, limit=30):
        if not any(users.can(self._roles(), a) for a in ("masters", "quote", "so", "vq", "po", "proforma", "invoice")):
            return []
        q = masters.norm(query)
        words = [w for w in q.split() if w]
        for f in ("masters/products", "quotes", "orders", "purchase"):
            self._store.notice(f)

        def build():                   # each product with the words it is found by, kept until a document changes
            res = self.list_master("product")
            return [(masters.norm(f"{r.get('desc')} {r.get('make')} {r.get('model')} {r.get('hsn')}"), r)
                    for r in (res["data"]["rows"] if res.get("ok") else [])]
        hide = () if users.has(self._roles(), "see_margins") else ("buy", "last_buy")
        out = []
        for hay, r in self._gen_memo(("product_search", "margins" if not hide else ""), build, lambda v: v):
            if all(w in hay for w in words):
                out.append({k: copy.deepcopy(v) for k, v in r.items() if k not in hide})
            if len(out) >= limit:
                break
        return out
