"""Apex API: Letters on the letterhead (v5.2).
Part of class Api (main.py); moved from main.py in v5.2.2 without changes to behaviour."""
import logging
from api.base import (imagesafe, D, LETTER_IMG_MAX_PIXELS, StorageError, _atomic_write_bytes, api_method, base64, billing,
    calc, copy, date, letterhtml, letterpdf, letters, log_error, now_iso, open_with_os, os, paperparts, resource_dir,
    storage_check_id, users, uuid)  # noqa: F401


class LettersMixin:

    # ---------------------------------------------------------------- v5.2 letters on the letterhead
    def _hr_ok(self):
        return users.has(self._roles(), "system")

    def _letter_get(self, did):
        d = self._store.get_doc("letters", did)
        if not d or d.get("kind") != "letter":
            raise StorageError("That letter is not there any more (a colleague may have deleted the draft).")
        if d.get("hr") and not self._hr_ok():
            raise StorageError("Letters about people (experience, relieving, NOC) are open to the Owner and Admin only.")
        return d

    def _letterhead(self, ent=None):
        """v5.2.3: as printed - offices and contacts from Settings > Company unless the letterhead keeps its own.
        ent: the company the letter is from, whose address and contacts come first"""
        ents = self._entities()
        if ent:
            ents = [ent, *(e for e in ents if e.get("id") != ent.get("id"))]
        return letters.with_company(letters.clean_letterhead(self._store.read_setting("letterhead", None) or {}),
                                    ents, calc.STATES)

    def _letter_img_dir(self):
        p = self._store.p("letter_img")
        os.makedirs(os.path.join(p, "thumbs"), exist_ok=True)
        return p

    def _letter_thumbs(self, body):
        """the photos of a letter as small pictures for the editor"""
        folder, out = self._letter_img_dir(), {}
        for iid in dict.fromkeys(letterhtml.image_ids(body)):
            t = os.path.join(folder, "thumbs", iid.rsplit(".", 1)[0] + ".jpg")
            if not os.path.exists(t) and os.path.exists(os.path.join(folder, iid)):
                try:
                    self._make_thumb(os.path.join(folder, iid), t)
                except Exception as e:        # noqa
                    log_error(e)
            if os.path.exists(t):
                with open(t, "rb") as f:
                    out[iid] = "data:image/jpeg;base64," + base64.b64encode(f.read()).decode()
        return out

    @staticmethod
    def _make_thumb(src, dst):
        with open(src, "rb") as f:
            th = imagesafe.open_image(f.read(), os.path.basename(src)).convert("RGB")
        th.thumbnail((900, 900))
        imagesafe.write_atomic(dst, imagesafe.image_bytes(th, "JPEG", quality=80))

    def _money(self, v):
        try:
            return "₹ " + calc.fmt_inr(D(v or 0))
        except Exception:       # noqa
            return ""

    def _doc_value(self, d):
        t = (d.get("totals") or {}).get("grand_total")
        if t in (None, ""):
            try:
                d2 = copy.deepcopy(d)
                d2["tax_mode"] = self._tax_mode(d2)
                t = calc.compute(d2)["grand_total"]
            except Exception:       # noqa
                t = "0"
        return t

    @staticmethod
    def _to_block(party, org_name=None):
        party = party or {}
        return {"name": party.get("contact") or "", "designation": party.get("designation") or "",
                "org": org_name if org_name is not None else (party.get("name") or ""), "address": party.get("address") or ""}

    def _company_ctx(self, entity_id):
        """the company's name and bank account, for the text of a letter"""
        e = self._entity(entity_id)
        b = e.get("bank") or {}
        return {"company": e.get("legal_name") or "", "bank_holder": b.get("account_name") or e.get("legal_name") or "", "bank_place": ", ".join(x for x in (b.get("name"), b.get("branch")) if x),
                "bank_account": b.get("account") or "", "bank_ifsc": b.get("ifsc") or ""}

    def _letter_ctx(self, kind, did):
        """what a new letter can take from the document it is about: the addressee and the numbers in its text"""
        from core.pdfgen import _dfmt
        ctx = {"link": {"kind": "", "id": "", "no": ""}, **self._company_ctx(None)}
        if not kind or not did:
            return ctx
        need = {"quote": "quote", "tender": "quote", "order": "so", "dc": "so", "invoice": "invoice", "vendor_po": "po",
                "customer": "masters", "vendor": "masters"}.get(kind)
        if not need or not users.can(self._roles(), need, "V"):
            raise StorageError("You cannot start a letter from that kind of document.")
        if kind == "quote":
            q = self._store.get_quote(did)
            if not q:
                raise StorageError("That quotation is not available.")
            v = self._doc_value(q)
            ctx.update(to=self._to_block(q.get("customer")), quote_no=q.get("quote_no") or "", quote_date=_dfmt(q.get("date")),
                       quote_value=self._money(v), quote_value_words=letters.amount_words(v), project=q.get("subject") or "",
                       entity_id=q.get("entity_id") or "")
            terms = {h.strip().lower(): x.strip().rstrip(".") for h, sep, x in (str(t).partition(":") for t in q.get("terms") or []) if sep}
            ctx.update({f"quote_{k}": terms.get(k, "") for k in ("payment", "delivery", "warranty")}, quote_valid_until=_dfmt(q.get("valid_until")))
            ctx["reference_text"] = f"our quotation {ctx['quote_no']}" + (f" dated {ctx['quote_date']}" if ctx["quote_date"] else "")
            ctx["link"] = {"kind": kind, "id": did, "no": ctx["quote_no"]}
        elif kind == "order":
            o = self._must(self._store.get_doc("orders", did), "sales order")
            ctx.update(to=self._to_block(o.get("customer")), cust_po_no=o.get("cust_po_no") or "", cust_po_date=_dfmt(o.get("cust_po_date")),
                       order_no=o.get("doc_no") or "", order_value=self._money(self._doc_value(o)), project=o.get("subject") or "",
                       entity_id=o.get("entity_id") or "")
            ctx["reference_text"] = ((f"your purchase order {ctx['cust_po_no']}" + (f" dated {ctx['cust_po_date']}" if ctx["cust_po_date"] else ""))
                                     if ctx["cust_po_no"] else f"our sales order {ctx['order_no']}")
            ctx["link"] = {"kind": kind, "id": did, "no": ctx["order_no"]}
        elif kind == "tender":
            t = self._must(self._store.get_doc("tenders", did), "tender")
            ctx.update(to={"name": "", "designation": t.get("department") or "", "org": t.get("organisation") or "",
                           "address": t.get("location") or ""},
                       nit_no=t.get("nit_no") or "", tender_title=t.get("title") or "", project=t.get("title") or "",
                       emd_amount=self._money(t.get("emd_amount")) if t.get("emd_amount") else "", emd_mode=t.get("emd_mode") or "")
            ctx["reference_text"] = f"tender {ctx['nit_no']}" + (f" ({ctx['tender_title']})" if ctx["tender_title"] else "")
            ctx["link"] = {"kind": kind, "id": did, "no": ctx["nit_no"] or t.get("doc_no") or ""}
        elif kind == "invoice":
            b = self._must(self._store.get_doc("invoices", did), "invoice")
            if b.get("kind") not in ("invoice", "ra_bill"):          # a credit note is in the same folder and has its own right
                raise StorageError("You cannot start a letter from that kind of document.")
            r = next((x for x in billing.receivables(self._all_bills(), self._all_receipts()) if x["id"] == did), {})
            v = self._doc_value(b)
            ctx.update(to=self._to_block(b.get("customer")), bill_no=b.get("doc_no") or "", bill_date=_dfmt(b.get("date")),
                       bill_value=self._money(v), bill_balance=self._money(r.get("balance", v)),
                       bill_due=_dfmt(r.get("due_date") or b.get("due_date")), project=b.get("subject") or "",
                       entity_id=b.get("entity_id") or "")
            ctx["reference_text"] = f"our invoice {ctx['bill_no']}" + (f" dated {ctx['bill_date']}" if ctx["bill_date"] else "")
            ctx["link"] = {"kind": kind, "id": did, "no": ctx["bill_no"]}
        elif kind == "vendor_po":
            p = self._must(self._store.get_doc("purchase", did), "vendor PO")
            ctx.update(to=self._to_block(p.get("vendor") or p.get("customer")), po_no=p.get("doc_no") or "", po_date=_dfmt(p.get("date")),
                       po_delivery=_dfmt(p.get("delivery_date")), entity_id=p.get("entity_id") or "")
            ctx["reference_text"] = f"our purchase order {ctx['po_no']}" + (f" dated {ctx['po_date']}" if ctx["po_date"] else "")
            ctx["link"] = {"kind": kind, "id": did, "no": ctx["po_no"]}
        elif kind == "dc":
            c = self._must(self._store.get_doc("dcs", did), "delivery challan")
            ctx.update(to=self._to_block(c.get("customer")), dc_no=c.get("doc_no") or "", dc_date=_dfmt(c.get("date")),
                       entity_id=c.get("entity_id") or "")
            ctx["reference_text"] = f"our order {c.get('so_no')}" if c.get("so_no") else f"our delivery challan {ctx['dc_no']}"
            ctx["link"] = {"kind": kind, "id": did, "no": ctx["dc_no"]}
        else:
            m = self._must(self._store.get_doc("masters/customers" if kind == "customer" else "masters/vendors", did), kind)
            ctx.update(to=self._to_block(m), reference_text="")
            ctx["link"] = {"kind": kind, "id": did, "no": m.get("name") or ""}
        return ctx

    @api_method
    def list_letter_types(self):
        hr = self._hr_ok()
        std = {r["kind"]: r["parts"] for r in paperparts.listing(self._app_settings().get("print_parts"))}
        return {"groups": letters.GROUPS, "link_labels": letters.LINK_LABEL,
                "types": [{k: t.get(k) for k in ("key", "group", "label", "hint", "links", "title")} | {"parts": std.get(f"letter_{t['key']}", []), "hr": bool(t.get("hr"))}
                          for t in letters.TYPES if hr or not t.get("hr")],
                "signatories": self._letterhead()["signatories"], "can_hr": hr}

    @api_method
    def list_letter_links(self, kind, query=""):
        """documents a letter can be about, newest first (only kinds this person may open)"""
        need = {"quote": "quote", "tender": "quote", "order": "so", "dc": "so", "invoice": "invoice", "vendor_po": "po",
                "customer": "masters", "vendor": "masters"}.get(kind)
        if not need or not users.can(self._roles(), need, "V"):
            return []
        rows = []
        if kind == "quote":
            for q in self._store.load_all_quotes()[0]:
                rows.append((q.get("date") or "", q.get("id"), q.get("quote_no") or "Draft", (q.get("customer") or {}).get("name") or "", q.get("subject") or ""))
        elif kind == "tender":
            for t in self._tenders():
                rows.append((t.get("bid_due") or "", t.get("id"), t.get("nit_no") or t.get("doc_no") or "", t.get("organisation") or "", t.get("title") or ""))
        else:
            folder, kinds, party = {"order": ("orders", ("sales_order",), "customer"), "dc": ("dcs", ("delivery_challan",), "customer"),
                                    "invoice": ("invoices", ("invoice", "ra_bill"), "customer"), "vendor_po": ("purchase", ("vendor_po",), "vendor"),
                                    "customer": ("masters/customers", None, None), "vendor": ("masters/vendors", None, None)}[kind]
            for d in self._store.load_docs(folder, None)[0]:
                if kinds and d.get("kind") not in kinds:
                    continue
                if kinds is None:
                    rows.append(("", d.get("id"), d.get("name") or "", d.get("contact") or "", (d.get("address") or "").split("\n")[0]))
                else:
                    p = d.get(party) or d.get("customer") or {}
                    rows.append((d.get("date") or "", d.get("id"), d.get("doc_no") or "Draft", p.get("name") or "", d.get("subject") or d.get("so_no") or ""))
        f = str(query or "").lower().strip()
        out = [{"id": i, "no": n, "party": p, "about": a, "date": dt} for dt, i, n, p, a in rows
               if i and (not f or f in f"{n} {p} {a}".lower())]
        out.sort(key=lambda r: (r["date"], r["no"]), reverse=kind not in ("customer", "vendor"))
        if kind in ("customer", "vendor"):
            out.sort(key=lambda r: r["no"].lower())
        return out[:300]

    @api_method
    def new_letter(self, key, kind="", did="", parts=None):
        t = letters.BY_KEY.get(key)
        if not t:
            raise StorageError("Choose the kind of letter.")
        if t.get("hr") and not self._hr_ok():
            raise StorageError("Letters about people (experience, relieving, NOC) are open to the Owner and Admin only.")
        ctx = self._letter_ctx(kind, did)
        sigs = self._letterhead()["signatories"]
        on = paperparts.resolve({"kind": f"letter_{key}", "parts": parts}, self._app_settings().get("print_parts"))
        d = letters.start(key, ctx, sigs[0] if sigs else None, on)
        d["entity_id"] = d.get("entity_id") or (self._entities()[0].get("id") if self._entities() else "")
        d["_images"] = {}
        return d

    @api_method
    def copy_letter(self, did):
        """a new draft with the same content (to send a similar letter again)"""
        d = copy.deepcopy(self._letter_get(did))
        for k in ("id", "doc_no", "version", "created_by", "created_at", "issued_by", "issued_at", "cancel_reason", "pdf", "fy",
                  "updated_at", "updated_by", "cancelled_by", "cancelled_at", "cancel_request", "status_history", "status_by", "status_at"):
            d.pop(k, None)
        d.update(status="Draft", date=date.today().isoformat())
        d["_images"] = self._letter_thumbs(d.get("body"))
        return d

    @api_method
    def list_letters(self):
        hr, rows = self._hr_ok(), []
        for d in self._store.load_docs("letters", None)[0]:
            if d.get("kind") != "letter" or (d.get("hr") and not hr):
                continue
            t = letters.BY_KEY.get(d.get("type")) or {}
            to = d.get("to") or {}
            rows.append({"id": d["id"], "doc_no": d.get("doc_no") or "", "date": d.get("date") or "", "type": t.get("label") or d.get("type"),
                         "group": t.get("group") or "", "subject": d.get("subject") or d.get("title") or "",
                         "to": to.get("org") or to.get("name") or "", "status": d.get("status") or "Draft",
                         "link": (d.get("link") or {}).get("no") or "", "by": d.get("created_by") or "", "pdf": bool(d.get("pdf")),
                         "photos": len(letterhtml.image_ids(d.get("body"))), "text": letterhtml.plain(d.get("body"), 160),
                         "updated": d.get("updated_at") or d.get("created_at") or "",
                         "cancel_request": (d.get("cancel_request") or {}) if d.get("status") == "Issued" else {}})
        rows.sort(key=lambda r: (r["date"], r["updated"]), reverse=True)
        return rows

    @api_method
    def get_letter(self, did):
        d = copy.deepcopy(self._letter_get(did))
        d["_images"] = self._letter_thumbs(d.get("body"))
        return d

    def _letter_clean(self, letter):
        try:
            d = letters.clean_letter(letter)
        except ValueError as e:
            raise StorageError(str(e)) from e
        if d.get("hr") and not self._hr_ok():
            raise StorageError("Letters about people (experience, relieving, NOC) are open to the Owner and Admin only.")
        folder = self._letter_img_dir()
        gone = [i for i in letterhtml.image_ids(d["body"]) if not os.path.exists(os.path.join(folder, i))]
        if gone:
            raise StorageError(f"{len(gone)} photo(s) in this letter are missing from the main PC (10 Letters/Images). "
                               "Remove them and add them again.")
        return d

    @api_method
    def save_letter(self, letter, expected_version=None):
        d = self._letter_clean(letter)
        old = self._store.get_doc("letters", d["id"]) if letter.get("id") else None
        if old is not None:              # judged by the saved letter, never by what the screen sends
            if old.get("kind") != "letter":
                raise StorageError("That is not a letter. Nothing was saved.")
            if old.get("hr") and not self._hr_ok():
                raise StorageError("Letters about people (experience, relieving, NOC) are open to the Owner and Admin only.")
        elif letter.get("id"):
            raise StorageError("That letter is not there any more (a colleague may have deleted the draft).")
        if old and old.get("status") != "Draft":
            raise StorageError(f"This letter is {old.get('status')}: it cannot be changed. Use 'Copy as new' to send a similar one.")
        if not old:
            d["id"] = uuid.uuid4().hex
            d["created_by"], d["created_at"] = self._uname(), now_iso()
        else:
            d["created_by"], d["created_at"] = old.get("created_by"), old.get("created_at")
        d["status"], d["doc_no"] = "Draft", ""
        saved = self._store.save_doc("letters", d, expected_version if old else None, False, "letter")
        saved = copy.deepcopy(saved)
        saved["_images"] = self._letter_thumbs(saved.get("body"))
        return saved

    @api_method
    def issue_letter(self, did):
        """gives the letter its number (VA/LTR/..) and fixes it; the PDF is made at once"""
        with self._store.lock("letter-" + storage_check_id(did)):     # two clicks, or two PCs, issue it once
            return self._issue_letter_locked(did)

    def _issue_letter_locked(self, did):
        d = self._letter_get(did)
        if d.get("status") != "Draft":
            raise StorageError(f"This letter is already {d.get('status')}.")
        missing = []
        if not d.get("title") and not ((d.get("to") or {}).get("name") or (d.get("to") or {}).get("org")):
            missing.append("who it is to")
        if not d.get("title") and not d.get("subject"):
            missing.append("the subject")
        if not letterhtml.plain(d.get("body")):
            missing.append("the letter itself")
        if not (d.get("signatory") or {}).get("name"):
            missing.append("who signs it" + ("" if self._letterhead()["signatories"] else
                                              " (Admin adds letter signatories in Office › Letterhead)"))
        if missing:
            raise StorageError("Before issuing, add " + ", ".join(missing) + ".")
        to = d.get("to") or {}
        left = letters.placeholders(d.get("title"), d.get("subject"), d.get("reference"), letterhtml.plain(d.get("body"), 50000),
                                    to.get("name"), to.get("designation"), to.get("org"), to.get("address"),
                                    (d.get("signatory") or {}).get("name"), (d.get("signatory") or {}).get("designation"),
                                    d.get("enclosures"), d.get("copy_to"))
        if left:
            raise StorageError("Fill in the blanks still in [square brackets] first (or remove the brackets): " + ", ".join(left[:6]) +
                               ("…" if len(left) > 6 else "") + ".")
        d["doc_no"] = self._allocate("letter", d.get("entity_id"), d.get("date") or date.today().isoformat())
        d["fy"] = calc.financial_year(d.get("date") or date.today().isoformat())
        d["status"], d["issued_by"], d["issued_at"] = "Issued", self._uname(), now_iso()
        saved = self._store.save_doc("letters", d, None, True, "letter")
        try:
            self.export_letter_pdf(saved["id"], False)
            saved = self._store.get_doc("letters", saved["id"]) or saved
        except Exception as e:      # noqa - the number is given; the PDF can be made again from the register
            log_error(e)
        saved = copy.deepcopy(saved)
        saved["_images"] = self._letter_thumbs(saved.get("body"))
        return saved

    def _can_cancel_issued_letter(self):
        """v5.2.3 (decision #13): an ISSUED letter is cancelled by Admin or Approver only"""
        r = self._roles()
        return "admin" in r or "approver" in r or users.has(r, "system")

    @api_method
    def cancel_letter(self, did, reason=""):
        """a draft is deleted (anyone who prepares letters); an issued letter is cancelled - Admin or Approver only,
        with a reason (the number stays used)"""
        with self._store.lock("letter-" + storage_check_id(did)):     # not while it is being issued
            return self._cancel_letter(did, reason)

    def _cancel_letter(self, did, reason):
        d = self._letter_get(did)
        if d.get("status") == "Draft":
            if not users.can(self._roles(), "letter", "E"):
                raise StorageError("You can read letters but not delete drafts.")
            self._store.delete_doc("letters", did)
            return {"deleted": True}
        if d.get("status") == "Cancelled":
            return d
        if not self._can_cancel_issued_letter():
            raise StorageError("Only the Owner or an Admin can cancel an issued letter. Use 'Request cancellation' to ask them, "
                               "with the reason.")
        if len(str(reason or "").strip()) < 3:
            raise StorageError("Enter the reason for cancelling.")
        d["status"], d["cancel_reason"] = "Cancelled", str(reason).strip()[:300]
        d["cancelled_by"], d["cancelled_at"] = self._uname(), now_iso()
        d.pop("cancel_request", None)
        saved = self._store.save_doc("letters", d, d.get("version"), False, "letter")
        users.audit(self._store, self._me, "letter_cancelled", detail=f"{d.get('doc_no')}: {d['cancel_reason']}")
        return saved

    @api_method
    def request_letter_cancel(self, did, reason=""):
        """v5.2.3: someone who prepares letters asks Admin / Approver to cancel an issued one, with the reason"""
        with self._store.lock("letter-" + storage_check_id(did)):
            return self._request_letter_cancel(did, reason)

    def _request_letter_cancel(self, did, reason):
        d = self._letter_get(did)
        if d.get("status") != "Issued":
            raise StorageError("Only an issued letter needs a cancellation request (a draft can simply be deleted).")
        reason = str(reason or "").strip()
        if len(reason) < 3:
            raise StorageError("Enter the reason for cancelling.")
        d["cancel_request"] = {"by": self._uname(), "at": now_iso(), "reason": reason[:300]}
        saved = self._store.save_doc("letters", d, d.get("version"), False, "letter")
        users.audit(self._store, self._me, "letter_cancel_requested", detail=f"{d.get('doc_no')}: {reason[:300]}")
        return saved

    @api_method
    def upload_letter_image(self, b64, filename=""):
        """a photo for a letter: turned upright, made no larger than 2000 px and saved in 10 Letters/Images"""
        from PIL import Image as _Im
        im = imagesafe.open_image(b64, filename, upright=True)      # size, bomb and format checks (core/imagesafe.py)
        alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
        flat = (im.format or "").upper() == "PNG" and im.width * im.height < 1_500_000
        im = im.convert("RGBA" if alpha else "RGB")
        im.thumbnail((2000, 2000))
        if alpha:                       # transparent parts print white
            bg = _Im.new("RGB", im.size, "white")
            bg.paste(im, mask=im.split()[-1])
            im = bg
        iid = uuid.uuid4().hex[:24] + (".png" if (alpha or flat) else ".jpg")
        folder = self._letter_img_dir()
        data = imagesafe.image_bytes(im, "PNG") if iid.endswith(".png") else \
            imagesafe.image_bytes(im, "JPEG", quality=86, optimize=True)        # screenshots and drawings stay sharp as PNG
        imagesafe.write_atomic(os.path.join(folder, iid), data)
        th = im.copy()
        th.thumbnail((900, 900))
        tb = imagesafe.image_bytes(th.convert("RGB"), "JPEG", quality=80)
        imagesafe.write_atomic(os.path.join(folder, "thumbs", iid.rsplit(".", 1)[0] + ".jpg"), tb)
        return {"id": iid, "thumb": "data:image/jpeg;base64," + base64.b64encode(tb).decode(), "w": im.width, "h": im.height}

    def _letter_logo(self, ent):
        logo = self._store.p("logos", ent["logo"]) if ent.get("logo") else ""
        return logo if logo and os.path.exists(logo) else os.path.join(resource_dir(), "assets", "vijethaarc-logo.png")

    def _letter_pdf(self, d, out):
        ent = self._entity(d.get("entity_id"))
        logo = self._letter_logo(ent)
        sig = self._store.p("logos", ent["signature"]) if ent.get("signature") else None
        head = dict(self._letterhead(ent), entity=ent)
        self._with_fonts(d)
        letterpdf.build(d, head, out, logo=logo, signature=sig, images=letterhtml.resolve(self._letter_img_dir()))
        return out

    @api_method
    def preview_letter(self, letter):
        """the letter as on screen (saved or not), as page pictures"""
        d = self._letter_clean(letter)
        tmp = os.path.join(__import__("tempfile").gettempdir(), f"compass-letter-{uuid.uuid4().hex[:8]}.pdf")
        try:
            self._letter_pdf(d, tmp)
            return self._preview_file(tmp)
        finally:
            try:
                os.remove(tmp)
            except OSError as _ex:
                logging.getLogger("compass." + __name__).debug("api/letters.py preview_letter: %s", _ex)

    @api_method
    def export_letter_pdf(self, did, open_after=True):
        d = self._letter_get(did)
        to = d.get("to") or {}
        out = self._v4_pdf("letter_pdf", d, "Letter", to.get("org") or to.get("name") or d.get("title") or "",
                           lambda doc, ent, p, lg, sg: self._letter_pdf(doc, p))
        self._store.touch_doc("letters", did, pdf=os.path.relpath(out, self._store.root))
        if open_after:
            open_with_os(out)
        return {"path": out}

    @api_method
    def get_letterhead(self):
        return self._letterhead()

    @api_method
    def save_letterhead(self, head):
        h = letters.clean_letterhead(head)
        if not h["signatories"]:
            raise StorageError("Keep at least one person who signs letters. (Until it is decided who signs, the "
                               "letterhead as Apex came with it is used.)")
        self._store.write_setting("letterhead", h)
        return self._letterhead()

    @api_method
    def export_letterhead_pdf(self, open_after=True):
        """the blank letterhead, to print for handwritten letters"""
        ent = self._entity(None)
        folder = self._store.p("letter_pdf")
        os.makedirs(folder, exist_ok=True)
        out = os.path.join(folder, "Blank letterhead.pdf")
        tmp = os.path.join(folder, f".~{uuid.uuid4().hex[:8]}.pdf")
        try:
            letterpdf.build(self._with_fonts({"kind": "letter"}), dict(self._letterhead(), entity=ent), tmp, logo=self._letter_logo(ent), blank=True)
            try:
                os.replace(tmp, out)
            except PermissionError:                              # the last one is open in a viewer
                out = out[:-4] + f" ({uuid.uuid4().hex[:4]}).pdf"
                os.replace(tmp, out)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        if open_after:
            open_with_os(out)
        return {"path": out}
