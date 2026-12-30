"""Apex API: Quotation register, PDF, import, number series.
Part of class Api (main.py); moved from main.py in v5.2.2 without changes to behaviour."""
from api.base import (AP, LEGACY_STATUS, STATUSES, StorageError, _b64decode, api_method, approvals, base64, calc,
    copy, csvsafe, date, datetime, defaults, fy_folder, importer, local_config_dir, log_error, now_iso, paperparts, re,
    open_with_os, os, pdfimport, q_status, read_json, safe_filename, series_mod, storage_valid_id, timedelta,
    users, uuid)  # noqa: F401
from core import billing


NOT_APPROVED = "DRAFT - NOT APPROVED"


class QuotesMixin:

    # ------------------------------------------------------------------ register
    def _summary(self, q):
        t = q.get("totals") or {}
        cu = q.get("customer") or {}
        return {"id": q["id"], "quote_no": q.get("quote_no") or "", "base_no": q.get("base_no") or "",
                "approval": (q.get("approval") or {}).get("state") or "none",
                "rev": q.get("rev", 0), "fy": q.get("fy") or "", "date": q.get("date") or "",
                "valid_until": q.get("valid_until") or "", "status": q_status(q),
                "status_by": q.get("status_by") or "", "status_at": q.get("status_at") or "",
                "expired": bool(q_status(q) in ("Sent", "Under Negotiation") and q.get("valid_until") and
                                q.get("valid_until") < date.today().isoformat()),
                "entity_id": q.get("entity_id") or "", "customer": cu.get("name") or "",
                "contact": cu.get("contact") or "", "subject": q.get("subject") or "",
                "taxable": t.get("taxable") or "0", "grand_total": t.get("grand_total") or "0",
                "tax_mode": q.get("tax_mode") or "", "created_by": q.get("created_by") or "",
                "updated_by": q.get("updated_by") or "", "updated_at": q.get("updated_at") or "",
                "pdf": q.get("pdf") or "", "lost_reason": q.get("lost_reason") or "",
                "po_ref": q.get("po_ref") or "",
                "so_id": q.get("so_id") or "", "so_no": q.get("so_no") or "",
                "duplicate_no": bool(q.get("_duplicate_no")), "conflict_copy": bool(q.get("_conflict_copy"))}

    @api_method
    def list_quotes(self):
        quotes, issues = self._store.load_all_quotes()
        rows = [self._summary(q) for q in quotes]
        latest = {}
        for r in rows:
            b = r["base_no"] or r["id"]
            if b not in latest or r["rev"] > latest[b]["rev"]:
                latest[b] = r
        for r in rows:
            r["latest"] = latest.get(r["base_no"] or r["id"]) is r
        rows.sort(key=lambda r: (r["date"], r["quote_no"]), reverse=True)
        return {"rows": rows, "issues": self._store.migration_notes + issues,
                "customers": self._customer_lookup(quotes)}

    @api_method
    def get_quote(self, qid):
        q = self._store.get_quote(qid)
        if not q:
            raise StorageError("Quotation not found (it may have been deleted by a colleague).")
        q["status"] = q_status(q)
        self._link_master(q, "customer", q["status"] == "Draft")
        return self._strip_costs(q)

    def _blank(self, entity_id=None):
        app = self._app_settings()
        today = date.today()
        terms = self._store.read_setting("terms", defaults.TERMS)
        eid = entity_id or self._local.get("last_entity") or "VA"
        return {
            "id": None, "quote_no": "", "base_no": "", "rev": 0, "fy": "", "status": "Draft",
            "entity_id": eid, "date": today.isoformat(),
            "validity_days": app["validity_days"],
            "valid_until": (today + timedelta(days=int(app["validity_days"]))).isoformat(),
            "customer": {"name": "", "contact": "", "designation": "", "phone": "", "email": "",
                         "address": "", "gstin": "", "state_code": self._entity(eid).get("state_code", "36")},
            "site_address": "", "subject": "", "reference": "", "prepared_by": "",
            "intro": app.get("intro", ""),
            "items": [], **defaults.column_layout(app),
            "overall_discount_type": "none", "overall_discount_value": "",
            "round_off": app.get("round_off", True), "tax_mode_override": "auto",
            "rupee_in_cells": app.get("rupee_in_cells", False), "col_widths_mm": {}, "paper": "A4", "col_font_pt": {}, "font_sizes": {},
            "orientation": "auto", "terms_template": terms[0]["name"] if terms else "",
            "terms": list(terms[0]["terms"]) if terms else [], "notes": "", "version": 0,
        }

    @api_method
    def new_quote(self, entity_id=None):
        return self._blank(entity_id)

    def _tax_mode(self, q):
        if q.get("kind") in ("vendor_quote", "vendor_po"):
            return self._vendor_tax(q)
        ov = q.get("tax_mode_override") or "auto"
        if ov in ("INTRA", "INTER"):
            return ov
        ent = self._entity(q.get("entity_id"))
        cu = q.get("customer") or {}
        return calc.tax_type(ent.get("gstin", ""), cu.get("state_code", ""), cu.get("gstin", ""))

    def _auto_tax_mode(self, q):
        if q.get("kind") in ("vendor_quote", "vendor_po"):
            return self._vendor_tax(dict(q, tax_mode_override="auto"))
        ent = self._entity(q.get("entity_id"))
        cu = q.get("customer") or {}
        return calc.tax_type(ent.get("gstin", ""), cu.get("state_code", ""), cu.get("gstin", ""))

    def _tax_notes(self, q):
        """Plain-language checks on GST type / place of supply."""
        notes = []
        if q.get("kind") in ("vendor_quote", "vendor_po"):
            return notes
        ent = self._entity(q.get("entity_id"))
        cu = q.get("customer") or {}
        auto = self._auto_tax_mode(q)
        used = self._tax_mode(q)
        pos = cu.get("state_code") or (cu.get("gstin") or "")[:2]
        pos_name = calc.STATES.get(pos, pos or "?")
        ent_state = calc.STATES.get((ent.get("gstin") or "")[:2], "?")
        if not pos or not (ent.get("gstin") or "")[:2].isdigit():
            notes.append("The place of supply is not known (no state code on the customer"
                         + ("" if (ent.get("gstin") or "")[:2].isdigit() else ", or no GSTIN on your company")
                         + "): GST is shown as CGST + SGST. Add the state to be sure.")
        if used != auto:
            notes.append(f"Tax type is forced to {'CGST + SGST' if used == 'INTRA' else 'IGST'}, but your company is in "
                         f"{ent_state} and the place of supply is {pos_name}, which normally means "
                         f"{'CGST + SGST' if auto == 'INTRA' else 'IGST'}. Check before sending.")
        g = (cu.get("gstin") or "")[:2]
        if g.isdigit() and pos and g != pos:
            notes.append(f"Customer GSTIN is registered in {calc.STATES.get(g, g)} but place of supply is {pos_name} "
                         f"(e.g. project site). For works at a site, place of supply is usually the site's state.")
        if pos and pos != (ent.get("gstin") or "")[:2]:
            for e in self._entities():
                if (e.get("gstin") or "")[:2] == pos and e["id"] != ent.get("id"):
                    notes.append(f"Place of supply is {pos_name}: you could issue this from '{e.get('short')}' "
                                 f"(GSTIN {e.get('gstin')}) to charge CGST + SGST instead of IGST.")
                    break
        return notes

    def _font_sections(self):
        from core.pdfgen import SECTION_FONTS
        return [{"key": k, "label": l, "default": d} for k, l, d in SECTION_FONTS]

    def _with_fonts(self, q):
        """Enter the PDF engine the team's default font sizes and optional parts (Settings > Defaults)."""
        app = self._app_settings()
        q["font_defaults"] = app.get("font_sizes") or {}
        q["_parts"] = paperparts.resolve(q, app.get("print_parts"), self._entity(q.get("entity_id")).get("show_bank", True))
        return q

    @api_method
    def compute(self, q):
        self._with_fonts(q)
        billing.line_discounts(q)
        q["tax_mode"] = self._tax_mode(q)
        from core.pdfgen import suggested_orientation, visible_columns
        res = calc.compute(q)
        res["tax_mode"] = q["tax_mode"]
        res["tax_mode_auto"] = self._auto_tax_mode(q)
        res["tax_notes"] = self._tax_notes(q)
        from core.pdfgen import widths_report
        res["pdf_widths"] = widths_report(q)
        res["suggested_orientation"] = suggested_orientation(q)
        res["visible_columns"] = len(visible_columns(q))
        return res

    @api_method
    def save_quote(self, q, expected_version=None, force=False):
        return self._save(q, expected_version, force)

    def _save(self, q, expected_version=None, force=False):
        s = self._store
        q = copy.deepcopy(q)
        q["tax_mode"] = self._tax_mode(q)
        res = calc.compute(q)
        q["totals"] = {k: res[k] for k in ("subtotal", "overall_discount", "taxable", "total_tax", "round_off",
                                           "grand_total")}
        if q.get("id") and not storage_valid_id(q["id"]):
            raise StorageError("That quotation reference is not valid. Nothing was saved.")
        old0 = s.get_quote(q["id"]) if q.get("id") else None      # a read error stops the save (it is never "new")
        for f in ("quote_no", "fy", "pdf", "so_id", "so_no"):      # given by Apex and by the steps, never by the screen
            q[f] = (old0 or {}).get(f) or ""
        if old0:
            q["base_no"], q["rev"] = old0.get("base_no") or "", old0.get("rev", 0)
        want = self._status_kept("quote", q, {**old0, "status": q_status(old0)} if old0 else None, "Draft", "set_status")
        self._quote_costs(q, old0)
        if old0 and q_status(old0) != "Draft":
            self._still_the_same("quote", q, old0, "Select Revise to create the next revision of it.")
        self._pre_save("quote", q, old0)
        self._entity(q.get("entity_id"))          # the company must exist (raises a clear message if none is set up)
        if not q.get("quote_no"):
            fy = calc.financial_year(q.get("date") or date.today().isoformat())
            if q.get("base_no") and not old0:          # a revision of an existing quote
                base = q["base_no"]
                with s.lock("rev-" + base.replace("/", "_")):
                    quotes = s.load_all_quotes()[0]
                    if not any(x.get("base_no") == base for x in quotes):
                        raise StorageError(f"There is no quotation {base} to revise.")
                    rev = max([x.get("rev", 0) for x in quotes if x.get("base_no") == base] + [0]) + 1
                    q["rev"], q["fy"] = rev, fy
                    q["quote_no"] = f"{base}-R{rev}"
                    q["id"] = uuid.uuid4().hex                      # a revision is always a new document
                    self._note_status(q, {}, q.get("status") or "Draft")
                    saved = s.save_quote(q, None, True)
                    self._mark_revised(saved)
                    return self._then_status(saved, want)
            q["base_no"] = self._allocate("quotation", q.get("entity_id"), q.get("date") or date.today().isoformat())
            q["quote_no"] = q["base_no"]
            q["rev"] = 0
            q["fy"] = fy
        self._local.set(last_entity=q.get("entity_id"))
        old = s.get_quote(q["id"]) if q.get("id") else None      # a read error stops the save; it never means "new"
        self._note_status(q, old or {}, q.get("status") or "Draft")
        return self._then_status(s.save_quote(q, expected_version, force), want)

    def _then_status(self, saved, want):
        if want:
            self._then(type(self).set_status(self, saved["id"], want, {k: saved[k] for k in ("lost_reason", "po_ref") if saved.get(k)}))
            saved = self._store.get_quote(saved["id"])
        return self._strip_costs(saved)

    def _note_status(self, new, old_doc, status, note=""):
        """v2.11: every status change is kept with who made it and when (shown on the document and the register)."""
        old = (old_doc or {}).get("status")
        if old_doc is not None and old == status:
            return
        hist = list((old_doc or new).get("status_history") or [])
        hist.append({"status": status, "from": old or "", "by": self._uname(), "at": now_iso(), **({"note": note} if note else {})})
        new["status_history"] = hist[-50:]
        new["status_by"], new["status_at"] = self._uname(), hist[-1]["at"]

    def _mark_revised(self, q):
        """A newer revision now exists: the one it was made from is 'Revised' (unless already decided)."""
        pid = q.get("parent_id")
        if not pid:
            return
        try:
            p = self._store.get_quote(pid)
            if p and q_status(p) not in ("Won", "Lost", "Cancelled", "Revised"):
                self._store.touch_quote(pid, status="Revised")
        except Exception as _e:
            log_error(_e)

    @api_method
    def revise_quote(self, qid):
        src = self._store.get_quote(qid)
        if not src:
            raise StorageError("Quotation not found.")
        q = copy.deepcopy(src)
        for k in ("id", "quote_no", "version", "created_at", "created_by", "updated_at", "updated_by", "pdf",
                  "_file", "_duplicate_no", "_conflict_copy", "po_ref", "lost_reason", "so_id", "so_no"):
            q.pop(k, None)
        q["parent_id"] = qid
        q["status"] = "Draft"
        q["date"] = date.today().isoformat()
        q["valid_until"] = (date.today() + timedelta(days=min(max(int(calc.to_dec(q.get("validity_days"), 30) or 30), 0), 3650))).isoformat()
        q["version"] = 0
        q["rev"] = None
        return q

    @api_method
    def duplicate_quote(self, qid):
        src = self._store.get_quote(qid)
        if not src:
            raise StorageError("Quotation not found.")
        q = copy.deepcopy(src)
        for k in ("id", "quote_no", "base_no", "fy", "version", "created_at", "created_by", "updated_at",
                  "updated_by", "pdf", "parent_id", "_file", "_duplicate_no", "_conflict_copy", "po_ref",
                  "lost_reason", "so_id", "so_no"):
            q.pop(k, None)
        q["rev"] = 0
        q["status"] = "Draft"
        q["date"] = date.today().isoformat()
        q["valid_until"] = (date.today() + timedelta(days=min(max(int(calc.to_dec(q.get("validity_days"), 30) or 30), 0), 3650))).isoformat()
        q["version"] = 0
        return q

    @api_method
    def set_status(self, qid, status, extra=None):
        status = LEGACY_STATUS.get(status, status)
        if status not in STATUSES:
            raise StorageError("Unknown status")
        q = self._must(self._store.get_quote(qid), "quotation")
        msg = approvals.check_move("quote", q_status(q), status, users.has(self._roles(), "reopen"))
        if msg:
            raise StorageError(msg)
        if status in ("Sent", "Won") and not approvals.is_clear(q):
            raise StorageError(approvals.blocked_msg("quote", q, f"mark it {status}"))
        self._note_status(q, copy.deepcopy(q), status, (extra or {}).get("lost_reason") or (extra or {}).get("po_ref") or "")
        q["status"] = status
        for k, v in (extra or {}).items():
            if k in ("lost_reason", "po_ref"):
                q[k] = v
        return self._summary(self._store.save_quote(q, None, True))

    @api_method
    def renumber_quote(self, qid):
        q = self._must(self._store.get_quote(qid), "quotation")
        twice = sum(1 for x in self._store.load_all_quotes()[0] if x.get("quote_no") == q.get("quote_no")) > 1
        if (q_status(q) != "Draft" and not twice) or self._quote_used(q):
            raise StorageError("Only a draft with no linked documents can be renumbered.")
        self._entity(q.get("entity_id"))          # the company must exist
        fy = q.get("fy") or calc.financial_year(q.get("date"))
        q["base_no"] = self._allocate("quotation", q.get("entity_id"), q.get("date") or date.today().isoformat())
        q["fy"] = fy
        q["rev"] = 0
        q["quote_no"] = q["base_no"]
        return self._summary(self._store.save_quote(q, None, True))

    @api_method
    def delete_quote(self, qid):
        q = self._store.get_quote(qid)
        if q and (q_status(q) != "Draft" or self._quote_used(q)):
            raise StorageError("Only a draft with no linked documents can be deleted. Mark this one Lost or Cancelled instead.")
        self._store.delete_quote(qid)
        return True

    def _quote_used(self, q):
        """An order or a proforma was made from it."""
        return bool(q.get("so_id")) or any(d.get("quote_id") == q["id"] for f in ("orders", "proforma") for d in self._store.load_docs(f, None)[0])

    # ------------------------------------------------------------------ PDF
    @api_method
    def preview_pdf(self, q):
        """Render the quotation as it is on screen (saved or not) and return the PDF for the preview window."""
        return self._preview_pdf(q, None if q.get("kind") in self.BK or approvals.is_clear(q) else NOT_APPROVED)

    def _preview_pdf(self, q, stamp=None):
        import re as _re
        from core.pdfgen import generate_pdf
        if q.get("kind") in self.BK:            # billing documents have their own PDF layouts
            return self._preview_file(self._bill_preview(q))
        q = self._with_fonts(copy.deepcopy(q))
        q["tax_mode"] = self._tax_mode(q)
        if q.get("kind") == "sales_order":
            q = self._order_pdf_doc(q)
        elif q.get("kind") == "vendor_po":
            q = self._po_pdf_doc(q)
        if not q.get("quote_no"):
            q["quote_no"] = "DRAFT (number on save)"
        ent = self._entity(q.get("entity_id"))
        logo = self._store.p("logos", ent["logo"]) if ent.get("logo") else None
        sig = self._store.p("logos", ent["signature"]) if ent.get("signature") else None
        folder = os.path.join(local_config_dir(), "preview", re.sub(r"[^A-Za-z0-9_-]", "_", str((self._me or {}).get("id") or "x")))
        os.makedirs(folder, exist_ok=True)
        for f in os.listdir(folder):              # keep the folder small
            try:
                os.remove(os.path.join(folder, f))
            except OSError as _e:
                log_error(_e)
        out = os.path.join(folder, f"preview-{uuid.uuid4().hex[:8]}.pdf")
        info = generate_pdf(q, ent, out, logo_path=logo, signature_path=sig, stamp=stamp)
        res = self._preview_file(out)
        res.update({"orientation": info["orientation"], "paper": q.get("paper") or "A4", "font": info.get("font", "")})
        return res

    def _preview_file(self, out):
        import re as _re
        with open(out, "rb") as f:
            data = f.read()
        pages = len(_re.findall(rb"/Type\s*/Page[^s]", data))
        images = []
        try:     # render each page to a picture: works in every WebView/browser, no PDF plug-in needed
            import io as _io
            import pypdfium2 as pdfium
            doc = pdfium.PdfDocument(data)
            pages = len(doc)
            for i in range(pages):
                pil = doc[i].render(scale=1.7).to_pil()
                b = _io.BytesIO()
                pil.save(b, "PNG", optimize=False, compress_level=3)
                images.append("data:image/png;base64," + base64.b64encode(b.getvalue()).decode())
            doc.close()
        except Exception as e:     # no renderer: the preview window shows the PDF itself instead
            log_error(e)
        return {"b64": base64.b64encode(data).decode(), "images": images, "pages": pages, "orientation": "",
                "paper": "A4", "font": ""}

    @api_method
    def export_pdf(self, qid, open_after=True):
        q = self._store.get_quote(qid)
        if not q:
            raise StorageError("Save the quotation first.")
        return self._export_pdf(q, open_after)

    def _export_pdf(self, q, open_after=True, look=""):
        from core.pdfgen import generate_pdf
        self._with_fonts(q)
        q["tax_mode"] = self._tax_mode(q)
        ent = self._entity(q.get("entity_id"))
        logo = self._store.p("logos", ent["logo"]) if ent.get("logo") else None
        sig = self._store.p("logos", ent["signature"]) if ent.get("signature") else None
        folder = look or self._store.p("quote_pdf", fy_folder(q.get("fy") or "misc"))
        os.makedirs(folder, exist_ok=True)
        name = safe_filename(f"{(q.get('quote_no') or 'DRAFT').replace('/', '-')} - "
                             f"{(q.get('customer') or {}).get('name', '')}") + ".pdf"
        out = os.path.join(folder, name)
        tmp = os.path.join(folder, f".~{uuid.uuid4().hex[:8]}.pdf")
        info = generate_pdf(q, ent, tmp, logo_path=logo, signature_path=sig, stamp=None if approvals.is_clear(q) else NOT_APPROVED)
        try:
            os.replace(tmp, out)
        except PermissionError:
            base, ext = os.path.splitext(out)
            out = f"{base} ({datetime.now().strftime('%H%M%S')}){ext}"   # old PDF open in a viewer
            os.replace(tmp, out)
        rel = "" if look else os.path.relpath(out, self._store.root)      # a copy to look at is not recorded
        if rel and q.get("pdf") != rel:
            self._store.touch_quote(q["id"], pdf=rel)
        if open_after:
            open_with_os(out)
        return {"path": out, "orientation": info["orientation"]}

    @api_method
    def export_register_csv(self, ids):
        quotes, _ = self._store.load_all_quotes()
        byid = {q["id"]: q for q in quotes}
        rows = [self._summary(byid[i]) for i in ids if i in byid]
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        path = self._store.p("exports", f"Quotations {stamp}.csv")
        cols = [("quote_no", "Quotation No"), ("rev", "Rev"), ("date", "Date"), ("valid_until", "Valid Until"),
                ("entity_id", "Company"), ("customer", "Customer"), ("contact", "Contact"), ("subject", "Subject"),
                ("taxable", "Taxable Value"), ("grand_total", "Grand Total"), ("tax_mode", "Tax Type"),
                ("status", "Status"), ("po_ref", "PO Ref"), ("lost_reason", "Lost Reason"),
                ("created_by", "Created By"), ("updated_by", "Last Updated By"), ("updated_at", "Last Updated")]
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csvsafe.writer(f)
            w.writerow([c[1] for c in cols])
            for r in rows:
                w.writerow([r.get(k, "") for k, _ in cols])
        open_with_os(path)
        return path

    # ------------------------------------------------------------------ import
    def _preview(self, parsed):
        self._import = parsed
        rows = []
        for r in parsed["rows"][:400]:
            rows.append(["" if v is None else str(v) for v in r])
        return {"sheets": parsed["sheets"], "sheet": parsed["sheet"], "rows": rows,
                "total_rows": len(parsed["rows"]), "header_row": parsed["header_row"],
                "mapping": parsed["mapping"], "width": parsed["width"], "src": parsed.get("src", [])[:400],
                "cleaned": parsed.get("cleaned") or {}, "price_groups": parsed.get("price_groups") or []}

    @api_method
    def import_save_clean(self):
        """Save the cleaned table as an Excel file (Exports folder) and open it."""
        if not self._import:
            raise StorageError("Nothing to save: read a file first.")
        from openpyxl import Workbook
        from openpyxl.styles import Font, Alignment
        wb = Workbook()
        ws = wb.active
        ws.title = "Cleaned"
        hr = self._import.get("header_row", -1)
        for i, r in enumerate(importer.cleaned_rows(self._import)):
            ws.append(r)
            if i == hr:
                for c in ws[ws.max_row]:
                    c.font = Font(bold=True)
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and "\n" in c.value:
                    c.alignment = Alignment(wrap_text=True, vertical="top")
        name = os.path.splitext(getattr(self, "_import_name", "") or "Pasted table")[0]
        folder = self._store.p("exports")
        os.makedirs(folder, exist_ok=True)
        out = os.path.join(folder, safe_filename(f"{name} (cleaned) {datetime.now().strftime('%Y-%m-%d %H%M')}") + ".xlsx")
        wb.save(out)
        open_with_os(out)
        return out

    @api_method
    def import_file(self, filename, b64, sheet=None):
        self._import_b64 = None                                  # so choosing a sheet can never read the file before this one
        raw = _b64decode(b64.split(",")[-1])
        ext = os.path.splitext(filename.lower())[1]
        if ext in (".xlsx", ".xlsm"):
            parsed = importer.parse_xlsx(raw, sheet)
        elif ext in (".csv", ".txt", ".tsv"):
            parsed = importer.parse_csv(raw)
        elif ext == ".pdf":           # customer PO / vendor quotation / BoQ as a PDF with text in it
            try:
                rows, info = pdfimport.read_pdf_table(raw)
            except pdfimport.PdfImportError as e:
                raise StorageError(str(e)) from e
            parsed = importer._from_text_rows(rows)
            ours = {e.get("gstin") for e in self._entities()}
            info["po"]["party_gstin"] = next((g for g in info["po"]["gstins"] if g not in ours), "")
            res = self._preview(parsed)
            res["pdf"] = info
            if info.get("truncated"):
                res.setdefault("notes", []).append(f"Only the first {info['read']} of {info['pages']} pages were read. Split the PDF and import the rest after this.")
            self._import_name = filename
            return res
        elif ext == ".xls":
            raise StorageError("Old .xls format: please open it in Excel and 'Save As' .xlsx, then import.")
        else:
            raise StorageError("Please choose an .xlsx, .csv or .pdf file.")
        self._import_name = filename
        self._import_b64 = b64
        return self._preview(parsed)

    @api_method
    def import_paste(self, text):
        self._import_b64 = None
        self._import_name = "Pasted table"
        return self._preview(importer.parse_paste(text or ""))

    @api_method
    def import_header(self, header_row):
        p = self._import
        if not p:
            raise StorageError("Read a file or paste a table first.")
        hr = int(header_row)
        if hr >= len(p["rows"]):
            raise StorageError("That row is not in the table. Select the row with the headings.")
        mapping = []
        width = p["width"]
        used = set()
        for c in range(width):
            t = importer.guess_target(p["rows"][hr][c]) if hr >= 0 else "ignore"
            if t in used and t not in ("desc", "extra", "ignore", "part_amt"):
                t = "extra"
            if t == "ignore" and hr >= 0 and importer._column_has_data(p["rows"], hr, c):
                t = "extra"
            used.add(t)
            mapping.append(t)
        return mapping

    @api_method
    def import_apply(self, header_row, mapping, options):
        if not self._import:
            raise StorageError("Nothing to import.")
        return importer.build_items(self._import, int(header_row), [str(x or "ignore") if isinstance(x, str) else "ignore" for x in mapping], options or {})

    # ================================================================== v2.0 - shared document engine
    DOC_FOLDERS = {"sales_order": "orders", "vendor_po": "purchase", "proforma": "proforma", "invoice": "invoices",
                   "ra_bill": "invoices", "credit_note": "invoices", "receipt_voucher": "payments",
                   "receipt": "payments", "vendor_bill": AP.BILL_FOLDER, "vendor_payment": AP.PAY_FOLDER,
                   "delivery_challan": "dcs", "goods_receipt": "grns", "work_measurement": "grns", "mir": "mirs", "letter": "letters"}
    LINKED_FOLDERS = ["vendor_quotes", "purchase", "proforma", "invoices", "payments", "dcs", "mirs", "grns"]

    def _series(self):
        return self._store.read_setting("series", copy.deepcopy(series_mod.DEFAULT_SERIES))

    def _numbers_for(self, doc_types):
        if "quotation" in doc_types:
            return self._quote_numbers

        def gen():
            folders = {self.DOC_FOLDERS[t] for t in doc_types if t in self.DOC_FOLDERS}
            for f in folders:
                for d in self._store.load_docs(f, None)[0]:
                    kind = "work_measurement" if d.get("kind") == "goods_receipt" and d.get("work") else d.get("kind")
                    if (kind in doc_types or d.get("kind") in doc_types) and d.get("doc_no"):
                        yield d["doc_no"]
                    if "receipt_voucher" in doc_types and d.get("rv_no"):
                        yield d["rv_no"]
        return gen

    def _quote_numbers(self):
        """Every quotation number already used: saved quotations, plus the old per-prefix counters (so a
        number of a deleted quotation is never given again)."""
        for q in self._store.load_all_quotes()[0]:
            if q.get("base_no"):
                yield q["base_no"]
        folder = self._store.p("counters")
        if os.path.isdir(folder):
            for fn in os.listdir(folder):
                if fn.endswith(".json") and not fn.startswith("series_"):
                    c = read_json(os.path.join(folder, fn), default={}) or {}
                    if c.get("prefix") and c.get("fy") and c.get("last"):
                        yield f"{c['prefix']}/{c['fy']}/{int(c['last']):03d}"

    def _allocate(self, doc_type, entity_id, doc_date):
        ser = series_mod.find_series(self._series(), doc_type, entity_id)
        if not ser:
            raise StorageError(f"No number series is set up for {series_mod.DOC_LABEL.get(doc_type, doc_type)} "
                               f"({entity_id}). Add one in Settings › Document Numbering.")
        errs = series_mod.validate(ser)
        if errs:
            raise StorageError("Number series problem: " + " ".join(errs))
        return self._store.allocate_series(ser, entity_id, doc_type, doc_date,
                                           self._numbers_for(ser.get("doc_types") or [doc_type]))

    # ---------------- number series (Settings > Document Numbering)
    def _series_report(self, all_series):
        today = date.today()
        ents = self._entities()
        out = []
        for ser in all_series:
            errs = series_mod.validate(ser, all_series, [e["id"] for e in ents])
            prev = []
            ent_ids = [e["id"] for e in ents] if "*" in (ser.get("entities") or []) else (ser.get("entities") or [])
            if "{ENT}" not in (ser.get("pattern") or "") and "*" in (ser.get("entities") or []):
                ent_ids = ent_ids[:1]
            if not errs:
                for t in (ser.get("doc_types") or [])[:1]:
                    nums = list(self._numbers_for(ser.get("doc_types") or [t])())
                    for eid in ent_ids:
                        used = self._store.series_last_used(ser, eid, t, today, lambda nums=nums: nums)
                        prev.append({"entity": eid, "doc_type": t,
                                     "numbers": series_mod.preview(ser, eid, t, today, max(used or [0]), 3),
                                     "used": len(used), "gaps": series_mod.gaps(used)[:50]})
            out.append({"id": ser.get("id"), "errors": errs, "preview": prev})
        return out

    @api_method
    def get_series(self):
        all_series = series_mod.visible(self._series())
        return {"series": all_series, "report": self._series_report(all_series),
                "doc_types": [{"key": k, "label": l, "code": c, "gst": g} for k, l, c, g in series_mod.DOC_TYPES
                              if k not in series_mod.TALLY_NUMBERED],
                "resets": series_mod.RESETS, "fy_styles": series_mod.FY_STYLES}

    @api_method
    def preview_series(self, all_series):
        return self._series_report(all_series)

    @api_method
    def save_series(self, all_series):
        problems = []
        ids = set()
        for ser in all_series:
            ser["id"] = (ser.get("id") or uuid.uuid4().hex[:8]).strip()
            if ser["id"] in ids:
                ser["id"] = uuid.uuid4().hex[:8]
            ids.add(ser["id"])
            ser["width"] = series_mod._whole(ser.get("width"), 3)
            ser["start"] = series_mod._whole(ser.get("start"), 1)
            problems += series_mod.validate(ser, all_series, [e["id"] for e in self._entities()])
        if problems:
            raise StorageError("Not saved: " + " ".join(problems))
        hidden = [x for x in self._series() if x not in series_mod.visible(self._series())]   # Tally-numbered: kept
        all_series = all_series + [h for h in hidden if h.get("id") not in ids]
        self._store.write_setting("series", all_series)
        all_series = series_mod.visible(all_series)
        return {"series": all_series, "report": self._series_report(all_series)}
