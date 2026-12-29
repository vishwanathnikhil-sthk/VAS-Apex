"""Apex API: Atlas link, backups, help, reports and dashboard.
Part of class Api (main.py); moved from main.py in v5.2.2 without changes to behaviour."""
from api.base import (APP_VERSION, ATL, D, Decimal, StorageError, _full_path, _storage, api_method, backup_mod,
    copy, datetime, log_error, masters, now_iso, open_with_os, os, threading, time, users, uuid, zipfile)  # noqa: F401


class SystemMixin:

    # ================================================================== v2.17 - the link with Atlas
    def _atlas_dir(self):
        return self._local.get("atlas_dir") or os.path.join(self._store.root, ATL.DEFAULT_DIR)

    def _atlas(self):
        """Atlas's file, read at most every 15 s (or when it changes)"""
        path = os.path.join(self._atlas_dir(), ATL.ATLAS_FILE)
        try:
            mt = os.path.getmtime(path)
        except OSError:
            mt = None
        c = getattr(self, "_atl_cache", None)
        if c and c["path"] == path and c["mt"] == mt and time.time() - c["t"] < 15:
            return c["data"]
        data = ATL.load_atlas(self._atlas_dir())
        data["by_code"] = {p["code"]: p for p in data["projects"]}
        data["idx"] = ATL.project_index(data["projects"])
        self._atl_cache = {"path": path, "mt": mt, "t": time.time(), "data": data}
        return data

    def _write_contract(self):
        try:
            p = os.path.join(self._store.root, *ATL.CONTRACT_FILE)
            cur, _ = ATL.read_json(p, tries=1)
            if not cur or cur.get("compass_version") != APP_VERSION or cur.get("format") != ATL.FORMAT:
                ATL.write_json(p, ATL.contract(APP_VERSION, dict(_storage.LAYOUT)))
        except (OSError, AttributeError) as _e:
            log_error(_e)

    def _stamp_project(self, d, disk):
        """C1: a document keeps the project it had once it has left draft (E2); a draft takes its sales order's
        project (lineage first), or the one picked where the chain breaks. The Atlas site request it came from stays."""
        if disk and disk.get("handoff"):
            d["handoff"] = disk["handoff"]
        issued = disk and (disk.get("status") or "Draft") not in ("Draft", "Open", "Received", "")
        if issued and disk.get("project") is not None:
            d["project"] = disk.get("project") or ""
            return
        at = self._atlas()
        if not at["ok"]:
            d["project"] = (d.get("project") or "").strip()
            return
        pick = (d.get("project") or "").strip()
        so = d.get("so_no") or (d.get("doc_no") if d.get("kind") == "sales_order" else "")
        hits = at["idx"].get(so) or []
        if pick:
            p = at["by_code"].get(pick)
            if not p:
                raise StorageError(f"Project {pick} is not in Atlas's project list. Select another, or leave it empty.")
            if hits and pick not in [h["code"] for h in hits]:
                raise StorageError(f"Sales order {so} belongs to " + ", ".join(h["code"] for h in hits) + f", not {pick}.")
            if p["entity_id"] and d.get("entity_id") and p["entity_id"] != d.get("entity_id"):
                raise StorageError(f"Project {pick} belongs to the other company ({p['entity_id']}).")
            if p["status"] == "Closed" and (disk or {}).get("project") != pick:
                raise StorageError(f"Project {pick} is closed in Atlas.")
            d["project"] = pick
        elif len(hits) == 1:
            d["project"] = hits[0]["code"]
        else:
            d["project"] = ""

    @api_method
    def atlas_projects(self):
        """for the page-header project line and the Project picker"""
        at = self._atlas()
        return {"ok": at["ok"], "found": at["found"], "written_at": at["written_at"],
                "projects": [p for p in at["projects"]], "index": {k: [p["code"] for p in v] for k, v in at["idx"].items()}}

    # ---- site request state: one file per request in Apex's own folder; compass_out.json rebuilt from them
    def _ho_get(self, rid):
        d, _ = ATL.read_json(ATL.state_path(self._store.root, rid), tries=2)
        return d or {"status": "New", "history": []}

    def _ho_put(self, rid, st):
        ATL.write_json(ATL.state_path(self._store.root, rid), st)

    def _ho_docs(self):
        """documents raised from a site request, by request id"""
        out = {}
        srcs = [("quote", q) for q in self._store.load_docs("quotes", None)[0]] + \
            [(b.get("kind"), b) for b in self._all_bills() if b.get("kind") in ("invoice", "ra_bill")] + \
            [("proforma", b) for b in self._store.load_docs("proforma", None)[0]] + \
            [("vendor_po", p) for p in self._all_pos()]
        for k, d in srcs:
            h = d.get("handoff") or {}
            if h.get("id"):
                out.setdefault(h["id"], []).append((k, d))
        return out

    def _handoff_rows(self):
        at = self._atlas()
        docs = self._ho_docs()
        rows, out_state = [], {}
        names = {(u.get("username") or "").lower(): u.get("name") for u in self._users.load()}
        for r in at["requests"]:
            if not r.get("requested_by_name") and r.get("requested_by") in names:
                r = {**r, "requested_by_name": names[r["requested_by"]]}
            st = self._ho_get(r["id"])
            changed = False
            linked = docs.get(r["id"]) or []
            live = [(k, d) for k, d in linked if d.get("status") not in ("Cancelled", "Revised")]
            if not live and st.get("doc_id"):
                # the document raised from it was cancelled: the request goes back to Taken up, and can be opened afresh
                gone = st.get("doc_no") or "the document"
                for x in ("doc_kind", "doc_id", "doc_no", "doc_status"):
                    st[x] = ""
                if st.get("status") == "Done":
                    st["status"] = "Accepted"
                st.setdefault("history", []).append({"status": st.get("status") or "Accepted", "by": "Apex", "at": now_iso(),
                                                     "note": f"{gone} cancelled"})
                self._ho_put(r["id"], st)
            if live:
                k, d = max(live, key=lambda x: x[1].get("updated_at") or "")
                st_doc = {"doc_kind": k, "doc_id": d["id"], "doc_no": d.get("doc_no") or d.get("quote_no") or "",
                          "doc_status": d.get("status") or "Draft"}
                if st_doc != {x: st.get(x) for x in st_doc}:
                    st.update(st_doc)
                    changed = True
                done = st_doc["doc_status"] in ATL.DONE_AT.get(k, ())
                if done and st.get("status") == "Accepted":
                    st["status"] = "Done"
                    st.setdefault("history", []).append({"status": "Done", "by": "Apex", "at": now_iso(),
                                                         "note": f"{st_doc['doc_no']} {st_doc['doc_status']}"})
                    changed = True
                if changed:
                    self._ho_put(r["id"], st)
            out_state[r["id"]] = {k2: st.get(k2) for k2 in ("status", "by", "at", "reason", "doc_kind", "doc_id", "doc_no",
                                                           "doc_status", "history")}
            t = ATL.TYPES[r["type"]]
            p = at["by_code"].get(r["project"]) or {}
            rows.append({**r, **{k2: st.get(k2) or "" for k2 in ("status", "by", "at", "reason", "doc_kind", "doc_id",
                                                               "doc_no", "doc_status")},
                         "status": st.get("status") or "New", "history": st.get("history") or [], "label": t["label"],
                         "goes_to": t["goes_to"], "area": t["area"], "project_name": p.get("name") or "",
                         "opens": (f"a draft {({'proforma': 'proforma', 'invoice': 'tax invoice', 'ra_bill': 'RA bill'})[r['bill_kind']]} for the milestone"
                                   if r["type"] == "bill" else t["opens"]),
                         "waiting_days": ATL.working_days_since(r["requested_at"]) if (st.get("status") or "New") == "New" else 0})
        self._ho_publish(out_state)
        rows.sort(key=lambda x: (x["status"] != "New", x["requested_at"]), reverse=False)
        return rows, at

    def _ho_publish(self, state):
        """rewrite compass_out.json when what it says has changed"""
        folder = self._atlas_dir()
        if not os.path.isdir(folder):
            return
        p = os.path.join(folder, ATL.COMPASS_FILE)
        cur, _ = ATL.read_json(p, tries=1)
        if cur and cur.get("requests") == state and cur.get("compass_version") == APP_VERSION:
            return
        try:
            ATL.write_json(p, {"format": ATL.FORMAT, "app": "Apex", "compass_version": APP_VERSION,
                               "written_at": datetime.now().astimezone().isoformat(timespec="seconds"), "requests": state})
        except OSError as _e:
            log_error(_e)

    def _ho_rows_safe(self):
        try:
            return self._handoff_rows()[0]
        except (OSError, StorageError, AttributeError):
            return []

    def _ho_can(self, row):
        return users.has(self._roles(), "system") or users.can(self._roles(), row["area"], "E")

    @api_method
    def handoffs(self):
        self._write_contract()
        rows, at = self._handoff_rows()
        mine = [r for r in rows if self._ho_can(r)]
        return {"rows": mine, "found": at["found"], "ok": at["ok"], "written_at": at["written_at"], "problems": at["problems"],
                "folder": self._atlas_dir(), "new_for_me": sum(1 for r in mine if r["status"] == "New"),
                "projects": len(at["projects"])}

    @api_method
    def handoff_decline(self, rid, reason):
        rows, _ = self._handoff_rows()
        r = next((x for x in rows if x["id"] == rid), None)
        if not r:
            raise StorageError("This request is no longer in Atlas's list.")
        if not self._ho_can(r):
            raise StorageError("Your role does not handle this kind of request.")
        if r["status"] == "Accepted" and r.get("doc_id"):
            raise StorageError(f"{r['doc_no'] or 'A document'} has already been raised for this request. Cancel it first.")
        if r["status"] not in ("New", "Accepted"):
            raise StorageError(f"This request is already {({'Done': 'done', 'Declined': 'declined'}).get(r['status'], r['status'].lower())}" +
                               (f" by {r['by']}." if r.get("by") else "."))
        if len((reason or "").strip()) < 3:
            raise StorageError("Enter why it is declined, for the site team's action.")
        st = self._ho_get(rid)
        st.update({"status": "Declined", "by": self._uname(), "at": now_iso(), "reason": reason.strip()})
        st.setdefault("history", []).append({"status": "Declined", "by": self._uname(), "at": now_iso(), "note": reason.strip()})
        self._ho_put(rid, st)
        users.audit(self._store, self._me, "handoff_decline", "handoff", f"{rid}: {reason.strip()}")
        self._handoff_rows()
        return True

    @api_method
    def handoff_accept(self, rid):
        """prepares the draft the request asks for and opens it; the request is marked Accepted. Nothing is saved
        until the person saves the draft, and normal Apex approvals apply to it."""
        rows, at = self._handoff_rows()
        r = next((x for x in rows if x["id"] == rid), None)
        if not r:
            raise StorageError("This request is no longer in Atlas's list.")
        if not self._ho_can(r):
            raise StorageError("Your role does not handle this kind of request.")
        if r["status"] not in ("New", "Accepted"):
            raise StorageError(f"This request is already {r['status'].lower()}.")
        if r["status"] == "Accepted" and r.get("doc_id"):
            return {"open": {"kind": r["doc_kind"], "id": r["doc_id"]}}
        if r["status"] == "Accepted" and r.get("by") and r["by"] != self._uname():
            try:
                fresh = (datetime.now() - datetime.fromisoformat((r.get("at") or "")[:19])).total_seconds() < 86400
            except ValueError:
                fresh = False
            if fresh:
                raise StorageError(f"{r['by']} accepted this at {(r.get('at') or '')[11:16]} and has not saved the draft yet. "
                                   "Contact the user; after one day any user can open it.")
        so = next((o for o in self._store.load_docs("orders", None)[0] if o.get("doc_no") == r["so_no"]), None) if r["so_no"] else None
        if not so and r["type"] != "variation":
            raise StorageError(f"Sales order {r['so_no'] or '(none stated)'} is not in Apex. Ask the site team to correct the request.")
        tag = {"id": rid, "type": r["type"], "project": r["project"], "requested_by": r["requested_by"],
               "requested_by_name": r["requested_by_name"], "requested_at": r["requested_at"]}
        lines = []
        for ln in r["lines"]:
            lines.append({"type": "item", "line_id": uuid.uuid4().hex[:12], "desc": ln["desc"], "make": ln["make"], "model": ln["model"],
                          "hsn": ln["hsn"], "qty": ln["qty"] or "1", "unit": ln["unit"] or "Nos", "rate": ln["rate"] or "",
                          "disc_pct": None, "disc_amt": None, "gst_pct": ln["gst_pct"] or "18", "extras": []})
        title = f"{r['label']}: {r['title']}" if r["title"] else r["label"]
        if r["type"] == "variation":
            q = self._blank(so.get("entity_id") if so else (r["entity_id"] or None))
            if so:
                q["customer"] = copy.deepcopy(so.get("customer") or q.get("customer"))
            q["subject"] = (f"Variation to {r['so_no']}: " if r["so_no"] else "Variation: ") + (r["title"] or "")
            q["items"] = lines or q.get("items") or []
            q["handoff"], q["project"], q["so_no_ref"] = tag, r["project"], r["so_no"]
            kind, doc = "quote", q
        elif r["type"] == "bill":
            bk = r["bill_kind"]
            if bk == "ra_bill":
                res = type(self).bill_from_order(self, "ra_bill", so["id"])
            else:
                pct = D(r["milestone_pct"] or "0")
                if pct < 0 or pct > 100:
                    raise StorageError(f"The milestone % in this request ({r['milestone_pct']}) is not between 0 and 100.")
                rb = type(self).order_lines_for_billing(self, so["id"])
                if not rb["ok"]:
                    raise StorageError(rb["error"])
                rows_b = rb["data"]["rows"]
                picks = []
                for x in rows_b:
                    qty = D(x["ordered"]) * pct / 100 if pct > 0 else D(x["to_bill"])
                    qty = min(qty, D(x["to_bill"])) if bk == "invoice" else qty
                    if qty > 0:
                        picks.append({"line_id": x["line_id"], "qty": str(qty.quantize(Decimal("0.001")))})
                if not picks:
                    raise StorageError(f"No unbilled balance on {r['so_no']}.")
                res = type(self).bill_from_order(self, bk, so["id"], picks)
            if not res["ok"]:
                raise StorageError(res["error"])
            doc = res["data"]
            doc["notes"] = ((doc.get("notes") or "") + f"\nMilestone: {r['milestone']} ({r['milestone_pct']}%) - asked in Atlas by "
                            f"{r['requested_by_name'] or r['requested_by']}").strip()
            doc["handoff"], doc["project"] = tag, r["project"]
            kind = bk
        else:
            res = type(self).vendor_doc_from_order(self, "vendor_po", so["id"], [])
            if not res["ok"]:
                raise StorageError(res["error"])
            doc = res["data"]
            doc["items"] = lines
            doc["handoff"], doc["project"] = tag, r["project"]
            doc["subject"] = (doc.get("subject") or "") + (f" - site material: {r['title']}" if r["title"] else " - site material")
            kind = "vendor_po"
        st = self._ho_get(rid)
        if st.get("status", "New") == "New":
            st.update({"status": "Accepted", "by": self._uname(), "at": now_iso()})
            st.setdefault("history", []).append({"status": "Accepted", "by": self._uname(), "at": now_iso(), "note": ""})
            self._ho_put(rid, st)
            users.audit(self._store, self._me, "handoff_accept", "handoff", rid)
        self._handoff_rows()
        return {"kind": kind, "doc": doc, "title": title}

    @api_method
    def atlas_settings(self):
        self._write_contract()
        at = self._atlas()
        return {"dir": self._atlas_dir(), "default_dir": os.path.join(self._store.root, ATL.DEFAULT_DIR),
                "exists": os.path.isdir(self._atlas_dir()), "found": at["found"], "ok": at["ok"], "written_at": at["written_at"],
                "problems": at["problems"], "projects": len(at["projects"]), "requests": len(at["requests"]),
                "contract": "/".join(ATL.CONTRACT_FILE), "format": ATL.FORMAT}

    @api_method
    def save_atlas_settings(self, folder):
        folder = (folder or "").strip()
        d = _full_path(folder) if folder else os.path.join(self._store.root, ATL.DEFAULT_DIR)
        try:
            os.makedirs(d, exist_ok=True)
        except OSError:
            raise StorageError(f"Apex cannot create or use {d}. Check the path, and that this PC can write there.") from None
        self._local.set(atlas_dir=d if folder else "")
        self._atl_cache = None
        return type(self).atlas_settings(self)["data"]

    @api_method
    def open_atlas_folder(self):
        os.makedirs(self._atlas_dir(), exist_ok=True)
        open_with_os(self._atlas_dir())
        return True

    # ================================================================== v2.16 - backups and help
    def _bk_cfg(self):
        return {"dir": self._local.get("backup_dir") or backup_mod.default_dir(),
                "schedule": self._local.get("backup_schedule") or "off",
                "keep": int(self._local.get("backup_keep") or 14),
                "last_at": self._local.get("backup_last_at") or "", "last_name": self._local.get("backup_last_name") or "",
                "last_error": self._local.get("backup_last_error") or ""}

    def _bk_log(self, res, how):
        log = list(self._store.read_setting("backup_log", []) or [])
        log.append({"at": res["made_at"], "by": self._uname(), "pc": users.pc_id(), "how": how, "name": res["name"],
                    "bytes": res["bytes"], "files": res["files"]})
        self._store.write_setting("backup_log", log[-60:])

    _BK_LOCK = threading.Lock()

    def _bk_run(self, how):
        with type(self)._BK_LOCK:                 # v4.3: one backup at a time from this PC
            return self._bk_run1(how)

    def _bk_run1(self, how):
        cfg = self._bk_cfg()
        try:
            res = backup_mod.make(self._store.root, cfg["dir"], self._uname(), APP_VERSION, cfg["keep"], users.pc_id())
        except (ValueError, OSError) as e:
            self._local.set(backup_last_error=f"{datetime.now().isoformat(timespec='seconds')}: {e}")
            raise StorageError(f"Backup not made: {e}") from e
        self._local.set(backup_last_at=res["made_at"], backup_last_name=res["name"], backup_last_error="")
        res["mirror"] = self._bk_mirror(res)                     # v4.1 (C4 F2): a second copy, on another drive
        self._bk_log(res, how)
        users.audit(self._store, self._me, "backup", "settings", res["name"])
        return res

    @api_method
    def backup_settings(self):
        cfg = self._bk_cfg()
        log = list(reversed(self._store.read_setting("backup_log", []) or []))[:10]
        return {**cfg, "default_dir": backup_mod.default_dir(), "problem": backup_mod.check_dir(cfg["dir"], self._store.root),
                "log": log, "pc": users.pc_id(), "due": backup_mod.due(cfg["schedule"], cfg["last_at"])}

    @api_method
    def save_backup_settings(self, cfg):
        d = _full_path(cfg.get("dir")) if (cfg.get("dir") or "").strip() else backup_mod.default_dir()
        bad = backup_mod.check_dir(d, self._store.root)
        if bad:
            raise StorageError(bad)
        sch = cfg.get("schedule") if cfg.get("schedule") in backup_mod.SCHEDULES else "off"
        try:
            keep = int(cfg.get("keep") or 14)
        except (TypeError, ValueError):
            raise StorageError("Keep: a number of backups, 1 to 365.") from None
        if not 1 <= keep <= 365:
            raise StorageError("Keep: a number of backups, 1 to 365.")
        self._local.set(backup_dir=d, backup_schedule=sch, backup_keep=keep)
        return type(self).backup_settings(self)["data"]

    @api_method
    def backup_now(self):
        return self._bk_run("by hand")

    @api_method
    def backup_due(self):
        """called at start-up and every half hour: makes the scheduled backup when one is due on this PC"""
        cfg = self._bk_cfg()
        if not self._store:
            return {"made": False}
        try:
            if backup_mod.due(cfg["schedule"], cfg["last_at"]):
                res = self._bk_run(cfg["schedule"])
            else:
                res = self._team_backup_due()                    # v4.1 (C4 F2): the team schedule, from any Admin / Accounts PC
                if not res:
                    return {"made": False}
        except StorageError as e:
            return {"made": False, "error": str(e)}
        return {"made": True, **res}

    @api_method
    def list_backups(self):
        return backup_mod.listing(self._bk_cfg()["dir"])

    @api_method
    def restore_backup(self, name):
        try:
            out = backup_mod.restore(self._bk_cfg()["dir"], name)
        except (ValueError, OSError, zipfile.BadZipFile) as e:
            raise StorageError(f"Not restored: {e}") from e
        users.audit(self._store, self._me, "restore_backup", "settings", name)
        return {"folder": out}

    @api_method
    def browse_backup_folder(self):
        if not self._window:
            return None
        import webview
        res = self._window.create_file_dialog(webview.FOLDER_DIALOG, directory=self._bk_cfg()["dir"])
        if res:
            return res[0] if isinstance(res, (list, tuple)) else res
        return None

    @api_method
    def open_backup_folder(self):
        d = self._bk_cfg()["dir"]
        os.makedirs(d, exist_ok=True)
        open_with_os(d)
        return True

    @api_method
    def help_seen(self, what="tour"):
        """the first-run tour is shown once per person (on any PC)"""
        with self._lock, self._users_lock():
            team = self._users.load()
            for u in team:
                if u["id"] == self._me["id"]:
                    u["help_seen"] = APP_VERSION
                    self._me["help_seen"] = APP_VERSION
            self._users.save(team)
        return True

    # ================================================================== v2.3 - reports & dashboard
    def _report_data(self):
        linked = self._linked_docs()
        return {"orders": self._store.load_docs("orders", None)[0], "linked": linked,
                "bills": self._all_bills(), "receipts": self._all_receipts(),
                "pos": [d for d in self._store.load_docs("purchase", None)[0] if d.get("kind") == "vendor_po"],
                "proformas": [d for d in self._store.load_docs("proforma", None)[0] if d.get("kind") == "proforma"],
                "quotes": self._store.load_all_quotes()[0],
                "vqs": [d for d in self._store.load_docs("vendor_quotes", None)[0] if d.get("kind") == "vendor_quote"],
                "vbills": self._all_vbills(), "vpays": self._all_vpays(), "vdebits": self._ap_debits(), "vdns": self._all_dns(),
                "handoffs": self._ho_rows_safe(), "atlas": {"ok": self._atlas()["ok"]},
                "settings": self._app_settings(),
                "cust_recs": self._store.load_docs(masters.KINDS["customer"]["folder"], None)[0],
                "vend_recs": self._store.load_docs(masters.KINDS["vendor"]["folder"], None)[0],
                "audit": users.read_audit(self._store, "", "", "") if
                users.has((self._me or {}).get("roles"), "system") else []}
