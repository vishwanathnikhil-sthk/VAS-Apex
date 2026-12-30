"""Apex API: material inspection requests (1.2.9), and what of a document is printed.
Part of class Api (host.py)."""
from api.base import ConflictError, StorageError, _valid_date, api_method, calc, date, day_or_fail, inspection, logipdf, measurement, open_with_os, os, paperparts


class InspectionMixin:

    def _mirs(self, dc_id=""):
        return [d for d in self._store.load_docs("mirs", None)[0] if d.get("kind") == "mir" and (not dc_id or d.get("dc_id") == dc_id)]

    @api_method
    def list_mirs(self):
        rows = [{"id": d["id"], "doc_no": d.get("doc_no") or "", "date": d.get("date") or "", "status": d.get("status") or "Draft", "result": d.get("result") or "", "dc_no": d.get("dc_no") or "", "so_no": d.get("so_no") or "",
                 "customer": (d.get("customer") or {}).get("name") or "", "inspect_on": d.get("inspect_on") or "", "total_items": len(d.get("items") or []), "rejected": sum(1 for i in d.get("items") or [] if i.get("result") == "Rejected")} for d in self._mirs()]
        rows.sort(key=lambda r: (r["date"], r["doc_no"]), reverse=True)
        return rows

    @api_method
    def challans_to_inspect(self):
        """Issued challans with a quantity that no inspection request covers: nothing requested yet, a part only, or material rejected"""
        live = {}
        for m in self._mirs():
            if m.get("status") != "Cancelled":
                live.setdefault(m.get("dc_id"), []).append(m)
        out = []
        for d in self._dc_list_all():
            had = live.get(d["id"], [])
            sent = [m for m in had if m.get("status") != "Draft"]
            if d.get("status") in ("Issued", "Delivered") and (not had or sent and any(q > 0 for q in inspection.left(d, sent).values())):      # a first draft is on its way already
                out.append({"id": d["id"], "doc_no": d.get("doc_no") or "", "date": d.get("date") or "", "customer": (d.get("customer") or {}).get("name") or "", "so_no": d.get("so_no") or "", "status": d.get("status"), "again": any(i.get("result") == "Rejected" for m in sent for i in m.get("items") or [])})
        out.sort(key=lambda r: (r["date"], r["doc_no"]), reverse=True)
        return out

    @api_method
    def new_mir(self, dc_id):
        dc = self._must(self._store.get_doc("dcs", dc_id), "delivery challan")
        if dc.get("status") not in ("Issued", "Delivered"):
            raise StorageError(f"Challan {dc.get('doc_no') or ''} is {dc.get('status') or 'Draft'}: issue it first, then request the inspection.")
        return inspection.from_challan(dc, self._store.get_doc("orders", dc["so_id"]) if dc.get("so_id") else None)

    @api_method
    def get_mir(self, did):
        return self._must(self._store.get_doc("mirs", did), "material inspection request")

    @api_method
    def save_mir(self, d, expected_version=None):
        m = inspection.clean(dict(d))
        disk = self._store.get_doc("mirs", m["id"]) if m.get("id") else None
        if disk and (disk.get("status") or "Draft") != "Draft":
            raise StorageError("An issued inspection request cannot be changed. Enter its result, or cancel it.")
        for k in ("doc_no", "fy", "result", "result_note", "inspected_by", "inspected_on", "cancel_reason", "pdf"):         # moved on by its own steps only
            m.pop(k, None)
            if disk and disk.get(k):
                m[k] = disk[k]
        for it in m["items"]:
            it["result"] = ""
        m["status"] = "Draft"
        dc = self._must(self._store.get_doc("dcs", m["dc_id"]) if m["dc_id"] else None, "delivery challan")
        m.update({k: dc.get(k) or "" for k in ("so_id", "so_no", "entity_id")}, dc_no=dc.get("doc_no") or "")
        day = str(m.get("date") or date.today().isoformat()).strip()
        if not _valid_date(day) or len(day) != 10:
            raise StorageError("Enter the date of the request.")
        m["date"] = day
        if m.get("id") and not disk and expected_version:        # refused here, before a number is used
            raise ConflictError("This material inspection request was deleted by another user after you opened it. Copy the required details into a new one.", other={})
        self._store_guard("mirs", "save", m, disk)
        if not m.get("doc_no"):
            m["doc_no"] = self._allocate("mir", m["entity_id"], day)
            m["fy"] = calc.financial_year(day)
        return self._store.save_doc("mirs", m, expected_version, False, "material inspection request")

    @api_method
    def set_mir_status(self, did, status, info=None):
        with self._store.lock("delivery"):                       # one at a time, so two requests cannot offer the same material
            return self._mir_status(did, status, info if isinstance(info, dict) else {})

    def _mir_status(self, did, status, info):
        m = self._must(self._store.get_doc("mirs", did), "material inspection request")
        cur = m.get("status") or "Draft"
        if status not in {"Draft": {"Issued"}, "Issued": {"Inspected", "Cancelled"}, "Inspected": {"Inspected", "Cancelled"}}.get(cur, set()):
            raise StorageError(f"An inspection request that is {cur} cannot be marked {status}.")
        if status == "Issued":
            issues = inspection.checks(m, self._store.get_doc("dcs", m.get("dc_id")), [x for x in self._mirs(m.get("dc_id")) if x["id"] != did])
            if issues:
                raise StorageError("This request cannot be issued yet: " + " ".join(issues))
            m["issued_on"] = date.today().isoformat()
        if status == "Inspected":
            issues = inspection.apply_result(m, info)
            if issues:
                raise StorageError(" ".join(issues))
            dc = self._store.get_doc("dcs", m.get("dc_id"))
            if not dc or dc.get("status") == "Cancelled":
                raise StorageError(f"Challan {m.get('dc_no') or ''} is cancelled. Cancel this request instead.")
            issues = inspection.too_much(m, dc, [x for x in self._mirs(m.get("dc_id")) if x["id"] != did])
            if issues:
                raise StorageError("This result cannot be recorded, because another request covers the same material: " + " ".join(issues))
            m["inspected_on"] = day_or_fail(info.get("inspected_on") or "", "the date of inspection", m.get("date"), "The material cannot be inspected before the date of the request.")
        if status == "Cancelled":
            m["cancel_reason"] = str(info.get("reason") or "").strip()[:300]
            self._may_cancel(m["cancel_reason"], "inspection request")
        m["status"] = status
        return self._store.save_doc("mirs", m, None, True, "material inspection request")

    @api_method
    def delete_mir(self, did):
        m = self._must(self._store.get_doc("mirs", did), "material inspection request")
        if (m.get("status") or "Draft") != "Draft":
            raise StorageError("Only a draft request can be deleted. Cancel an issued one instead (its number stays used).")
        self._store.delete_doc("mirs", did)
        return True

    @api_method
    def export_mir_pdf(self, did, open_after=True):
        m = self._must(self._store.get_doc("mirs", did), "material inspection request")
        m["_so_lines"] = measurement.line_numbers(self._store.get_doc("orders", m["so_id"]) if m.get("so_id") else None)
        out = self._v4_pdf("mir_pdf", m, "MIR", (m.get("customer") or {}).get("name", ""), logipdf.material_inspection)
        self._store.touch_doc("mirs", did, pdf=os.path.relpath(out, self._store.root))
        if open_after:
            open_with_os(out)
        return {"path": out}

    # ---------------- the parts of a document that are printed (Settings > Documents & PDF Defaults, and on each document)
    PART_FOLDERS = {"quotation": "quotes", "sales_order": "orders", "vendor_po": "purchase", "work_order": "purchase", "proforma": "proforma", "invoice": "invoices", "ra_bill": "invoices", "credit_note": "invoices",
                    "delivery_challan": "dcs", "mir": "mirs", "goods_receipt": "grns", "work_measurement": "grns", "letter": "letters"}

    def _part_folder(self, kind):
        if kind not in self.PART_FOLDERS:
            raise StorageError("This kind of document has no optional parts.")
        return self.PART_FOLDERS[kind]

    def _part_doc(self, kind, folder, did):
        return self._letter_get(did) if kind == "letter" else self._store.get_doc(folder, did)      # a letter about a person has its own right

    @api_method
    def print_parts(self, kind, did=""):
        """The switches of one kind of document: the company's standard, and what this document has"""
        folder = self._part_folder(kind)
        doc = (self._part_doc(kind, folder, did) if did else None) or {}
        std, ent = self._app_settings().get("print_parts"), self._entity(doc.get("entity_id"))
        row = next(r for r in paperparts.listing(std, ent.get("show_bank", True)) if r["kind"] == kind)
        return {**row, "own": paperparts.clean(doc.get("parts"), kind)}

    @api_method
    def set_print_parts(self, kind, did, parts):
        """A saved document prints with these parts from now on. Only what is shown changes, never a figure, so an issued document may have it too."""
        folder = self._part_folder(kind)
        doc = self._must(self._part_doc(kind, folder, did), "document")
        if paperparts.kind_of(doc) != kind:
            raise StorageError("This is another kind of document. Open it again.")
        own = paperparts.clean(parts, kind)
        self._store.touch_doc(folder, did, parts=own)
        return {"parts": own}
