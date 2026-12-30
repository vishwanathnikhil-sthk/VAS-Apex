"""Apex API: C4 Standard controls: period close, release, team backups, access review, privacy, sync conflicts, archive, statutory, master data, bank reconciliation (v4.1 - v4.3).
Part of class Api (main.py); moved from main.py in v5.2.2 without changes to behaviour."""
import logging
import shutil
from api.base import (APP_VERSION, EDITION, SharedStore, StorageError, _b64decode, _full_path, _storage,
    IN_APEX, api_method, atomic_write_json, backup_mod, csvsafe, date, datetime, json, log_error, masters, now_iso, os, re,
    read_json, threading, time, timedelta, users, uuid, v43, zipfile)  # noqa: F401


class ControlsMixin:

    # ================================================================== v4.1 - v4.3 (C4 Standard v2.1 controls)
    def _v43s(self, name, default):
        v = self._store.read_setting(name, None)
        return v if isinstance(v, type(default)) else default

    def _is_admin(self):
        return bool(self._me) and users.has(self._me.get("roles") or [], "system")

    # ---------------------------------------------------------------- E9 period close
    def _period_lock(self):
        c = getattr(self, "_plock_cache", None)
        if c and time.time() - c[0] < 15 and c[2] == self._store.root:
            return c[1]
        v = (self._v43s("period", {}) or {}).get("lock_upto") or ""
        self._plock_cache = (time.time(), v, self._store.root)
        return v

    def _store_guard(self, folder, action, new, disk):
        msg = v43.period_block(folder, action, new, disk, self._period_lock())
        if msg:
            raise StorageError(msg)

    @api_method
    def period_status(self):
        p = self._v43s("period", {})
        return {"lock_upto": self._period_lock(), "history": list(reversed(p.get("history") or []))[:20],
                "suggest": v43.suggest_lock(), "can": users.has(self._roles(), "close_period"),
                "covers": [lbl for _, lbl in v43.PERIOD_FOLDERS.values()]}

    @api_method
    def set_period_lock(self, upto, reason=""):
        if not users.has(self._roles(), "close_period"):
            raise StorageError("Only the Owner, an Admin or an Accountant can close or reopen a period.")
        try:
            new = v43.clean_lock_date(upto)
        except ValueError as e:
            raise StorageError(str(e)) from e
        p = self._v43s("period", {})
        old = p.get("lock_upto") or ""
        if new == old:
            return type(self).period_status(self)["data"]
        reopen = bool(old) and (not new or new < old)
        if reopen and len(str(reason or "").strip()) < 5:
            raise StorageError("Enter the reason for reopening a closed period (it is logged and goes to the monthly review).")
        h = list(p.get("history") or [])
        h.append({"at": now_iso(), "by": self._uname(), "from": old, "to": new, "action": "reopen" if reopen else "close",
                  "reason": str(reason or "").strip()[:300]})
        self._store.write_setting("period", {"lock_upto": new, "history": h[-100:]})
        self._plock_cache = None
        users.audit(self._store, self._me, "reopen_period" if reopen else "close_period", "settings_tally", new or "none", reason)
        return type(self).period_status(self)["data"]

    # ---------------------------------------------------------------- G1 safe release
    def _release_block(self):
        c = getattr(self, "_rel_cache", None)
        if c and time.time() - c[0] < 60 and c[2] == self._store.root:
            return c[1]
        mv = (self._v43s("release", {}) or {}).get("min_version") or ""
        msg = (f"UPDATE_NEEDED:This copy of Apex is v{APP_VERSION}. The minimum version is v{mv}, so this copy "
               "cannot change any data. Install the new version (ask Admin for it), then open Apex again.") \
            if mv and v43.older(APP_VERSION, mv) else ""
        self._rel_cache = (time.time(), msg, self._store.root)
        return msg

    def _upgrade_backup(self):
        """the first time this version opens the folder: one backup of the whole folder, in the background"""
        if IN_APEX or EDITION == "test" or os.environ.get("COMPASS_NO_UPGRADE_BACKUP"):      # Apex makes one backup of everything before an upgrade
            return
        s = self._store
        st = s.read_setting("app_versions", {}) or {}
        last = st.get("last") or ""
        if last and not v43.older(last, APP_VERSION):
            return
        has_docs = any(f.endswith(".json") for k in ("quotes", "orders", "invoices") for f in os.listdir(s.p(k)))
        if not has_docs:
            s.write_setting("app_versions", {**st, "last": APP_VERSION, "at": now_iso()})
            return
        root, cfg, pc = s.root, self._bk_cfg(), users.pc_id()

        def run():
            try:
                with s.lock("upgrade-backup", timeout=2):
                    cur = s.read_setting("app_versions", {}) or {}
                    if cur.get("last") and not v43.older(cur["last"], APP_VERSION):
                        return
                    res = backup_mod.make(root, cfg["dir"], f"Apex {APP_VERSION}", APP_VERSION, cfg["keep"], pc)
                    log = list(s.read_setting("backup_log", []) or [])
                    log.append({"at": res["made_at"], "by": f"Apex {APP_VERSION}", "pc": pc, "how": f"before v{APP_VERSION}",
                                "name": res["name"], "bytes": res["bytes"], "files": res["files"]})
                    s.write_setting("backup_log", log[-60:])
                    s.write_setting("app_versions", {**cur, "last": APP_VERSION, "prev": cur.get("last") or last or "",
                                                     "at": now_iso(), "backup": res["name"], "pc": pc})
            except Exception as e:     # noqa - tried again at the next start
                log_error(e)
        threading.Thread(target=run, daemon=True).start()

    @api_method
    def release_status(self):
        r = self._v43s("release", {})
        av = self._v43s("app_versions", {})
        return {"version": APP_VERSION, "min_version": r.get("min_version") or "", "set_by": r.get("set_by") or "",
                "set_at": r.get("set_at") or "", "blocked": bool(self._release_block()), "last_seen": av.get("last") or "",
                "upgrade_backup": av.get("backup") or "", "upgrade_at": av.get("at") or ""}

    @api_method
    def set_min_version(self, ver):
        ver = str(ver or "").strip().lstrip("vV")
        if ver and not re.fullmatch(r"\d+\.\d+\.\d+", ver):
            raise StorageError("Enter a version such as 4.3.0, or leave blank for no minimum.")
        if ver and v43.older(APP_VERSION, ver):
            raise StorageError(f"This copy is v{APP_VERSION}: the minimum cannot be newer than the version you are using.")
        self._store.write_setting("release", {"min_version": ver, "set_by": self._uname(), "set_at": now_iso()})
        self._rel_cache = None
        return type(self).release_status(self)["data"]

    @api_method
    def upgrade_check(self):
        """G1: open a copy of every data file with this version and report what it finds (the live folder is not touched)"""
        import shutil
        import tempfile
        t0 = time.time()
        tmp = tempfile.mkdtemp(prefix="compass-upgrade-check-")
        try:
            src = self._store.root
            n = 0
            for key, rel in _storage.LAYOUT.items():
                if key not in _storage.DOC_KEYS and key not in ("settings", "counters"):
                    continue
                a = os.path.join(src, *rel.split("/"))
                if not os.path.isdir(a):
                    continue
                b = os.path.join(tmp, *rel.split("/"))
                os.makedirs(b, exist_ok=True)
                for fn in os.listdir(a):
                    if fn.endswith(".json") and not fn.startswith(".~"):
                        shutil.copy2(os.path.join(a, fn), os.path.join(b, fn))
                        n += 1
            st = SharedStore(tmp, user="upgrade check")
            out, issues = [], []
            qs, qi = st.load_all_quotes()
            out.append({"what": "Quotations", "count": len(qs)})
            issues += qi
            for key in sorted(_storage.DOC_KEYS):
                docs, iss = st.load_docs(key, None)
                out.append({"what": key, "count": len(docs)})
                issues += iss
            return {"files": n, "collections": out, "issues": issues[:200], "seconds": round(time.time() - t0, 1),
                    "version": APP_VERSION, "ok": not any("Unreadable" in i or "newer Apex" in i for i in issues)}
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # ---------------------------------------------------------------- F2 team backups, second copy, restore drills
    @api_method
    def team_backup_settings(self):
        t = self._v43s("backup_team", {})
        log = self._store.read_setting("backup_log", []) or []
        drills = self._v43s("restore_drills", [])
        last_drill = drills[-1] if drills else {}
        return {"schedule": t.get("schedule") or "off", "set_by": t.get("set_by") or "", "mirror": self._local.get("backup_mirror") or "",
                "last_backup": log[-1] if log else {}, "last_drill": last_drill,
                "drill_days": v43.days_since(last_drill.get("at")) if last_drill else None,
                "drill_due": (not last_drill) or (v43.days_since(last_drill.get("at")) or 0) > v43.DRILL_DAYS,
                "drills": list(reversed(drills))[:10]}

    @api_method
    def save_team_backup(self, cfg):
        sch = cfg.get("schedule") if cfg.get("schedule") in backup_mod.SCHEDULES else "off"
        mirror = str(cfg.get("mirror") or "").strip()
        if mirror:
            mirror = _full_path(mirror)
            bad = backup_mod.check_dir(mirror, self._store.root)
            if bad:
                raise StorageError("Second copy: " + bad)
            if os.path.normcase(mirror) == os.path.normcase(os.path.abspath(self._bk_cfg()["dir"])):
                raise StorageError("The second copy must go to a different folder or drive from the first.")
        self._store.write_setting("backup_team", {"schedule": sch, "set_by": self._uname(), "set_at": now_iso()})
        self._local.set(backup_mirror=mirror)
        return type(self).team_backup_settings(self)["data"]

    def _bk_mirror(self, res):
        m = self._local.get("backup_mirror") or ""
        if not m:
            return ""
        import shutil
        try:
            os.makedirs(m, exist_ok=True)
            shutil.copy2(os.path.join(self._bk_cfg()["dir"], res["name"]), os.path.join(m, res["name"]))
            backup_mod.prune(m, self._bk_cfg()["keep"])
            return m
        except OSError as e:
            log_error(e)
            return ""

    def _team_backup_due(self):
        """any Admin or Accounts PC makes the team's scheduled backup when the newest one in the shared log is old enough"""
        t = self._v43s("backup_team", {})
        sch = t.get("schedule") or "off"
        roles = (self._me or {}).get("roles") or []
        if sch == "off" or not (users.has(roles, "system") or "accounts" in roles):
            return None
        log = self._store.read_setting("backup_log", []) or []
        last = log[-1]["at"] if log else ""
        if not backup_mod.due(sch, last):
            return None
        try:
            with self._store.lock("team-backup", timeout=2):
                log = self._store.read_setting("backup_log", []) or []
                if not backup_mod.due(sch, log[-1]["at"] if log else ""):
                    return None
                return self._bk_run("team " + sch)
        except StorageError:
            raise
        except Exception as e:      # noqa - another PC holds the lock: it is making the backup
            log_error(e)
            return None

    @api_method
    def restore_drill(self, name=""):
        """F2: unpack a backup to a scratch folder, read every document in it, time it, then delete the scratch copy"""
        import shutil
        import tempfile
        cfg = self._bk_cfg()
        lst = backup_mod.listing(cfg["dir"])
        rows = lst.get("backups") if isinstance(lst, dict) else lst
        rows = rows or []
        if not name:
            if not rows:
                raise StorageError("There is no backup on this PC to test. Create one first (Back up now).")
            name = rows[0].get("name")
        t0 = time.time()
        src = os.path.join(cfg["dir"], os.path.basename(name))
        if not os.path.exists(src):
            raise StorageError("That backup is not on this PC.")
        man = {}
        try:
            with zipfile.ZipFile(src) as z:
                man = json.loads(z.read("_backup_manifest.json").decode("utf-8"))
        except (KeyError, ValueError, OSError, zipfile.BadZipFile) as e:
            raise StorageError(f"The backup could not be opened: {e}") from e
        tmp = tempfile.mkdtemp(prefix="compass-drill-")
        res = {"at": now_iso(), "by": self._uname(), "pc": users.pc_id(), "backup": os.path.basename(name),
               "made_at": man.get("made_at") or "", "ok": False}
        try:
            out = backup_mod.restore(cfg["dir"], name, target_parent=tmp)
            n, bad, docs = 0, [], {}
            for dp, _, fns in os.walk(out):
                for fn in fns:
                    n += 1
                    if fn.endswith(".json") and not fn.startswith(".~"):
                        try:
                            with open(os.path.join(dp, fn), encoding="utf-8") as f:
                                json.load(f)
                            if os.path.basename(dp) == "_data":
                                k = os.path.relpath(os.path.dirname(dp), out).replace(os.sep, "/")
                                docs[k] = docs.get(k, 0) + 1
                        except (ValueError, OSError):
                            bad.append(os.path.relpath(os.path.join(dp, fn), out))
            want = int(man.get("files") or 0)
            res.update(files=n, expected=want, unreadable=bad[:20], documents=docs,
                       seconds=round(time.time() - t0, 1),
                       ok=not bad and (not want or n >= want))
            if not res["ok"]:
                res["problem"] = (f"{len(bad)} file(s) could not be read" if bad else f"{n} files restored, the backup lists {want}")
        except (ValueError, OSError, zipfile.BadZipFile) as e:
            res.update(problem=str(e), seconds=round(time.time() - t0, 1))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        drills = self._v43s("restore_drills", [])
        drills.append(res)
        self._store.write_setting("restore_drills", drills[-40:])
        users.audit(self._store, self._me, "restore_drill", "settings", res["backup"], "ok" if res["ok"] else res.get("problem", ""))
        return res

    # ---------------------------------------------------------------- F3 access review
    @api_method
    def access_review(self):
        team = self._users.load()
        rows, flags = v43.access_rows(team, v43.last_sign_ins(users.audit_dir(self._store)),
                                      lambda r: (users.role_def(r) or {}).get("label", r), users.sod_conflicts)
        rv = self._v43s("access_review", {})
        last = (rv.get("history") or [{}])[-1] if rv.get("history") else {}
        return {"rows": rows, "flags": flags, "last": last, "days": v43.days_since(last.get("at")) if last else None,
                "due": (not last) or (v43.days_since(last.get("at")) or 0) > v43.REVIEW_DAYS,
                "history": list(reversed(rv.get("history") or []))[:8]}

    @api_method
    def mark_access_reviewed(self, note=""):
        rv = self._v43s("access_review", {})
        h = list(rv.get("history") or [])
        team = self._users.load()
        h.append({"at": now_iso(), "by": self._uname(), "note": str(note or "").strip()[:500],
                  "active": sum(1 for u in team if u.get("active", True)), "total": len(team)})
        self._store.write_setting("access_review", {"history": h[-40:]})
        return type(self).access_review(self)["data"]

    # ---------------------------------------------------------------- F7 read-only switch, exports log
    def _readonly(self):
        c = getattr(self, "_ro_cache", None)
        if c and time.time() - c[0] < 20 and c[2] == self._store.root:
            return c[1]
        v = self._v43s("readonly", {})
        v = v if v.get("on") else {}
        self._ro_cache = (time.time(), v, self._store.root)
        return v

    @api_method
    def readonly_status(self):
        return self._readonly() or {"on": False}

    @api_method
    def set_readonly(self, enable, reason=""):
        if enable and len(str(reason or "").strip()) < 5:
            raise StorageError("Enter why Apex is being made read-only (for example: a lost laptop, a suspected virus).")
        v = {"on": bool(enable), "by": self._uname(), "at": now_iso(), "reason": str(reason or "").strip()[:300]}
        h = list(self._v43s("readonly_log", []))
        h.append(v)
        self._store.write_setting("readonly", v)
        self._store.write_setting("readonly_log", h[-50:])
        self._ro_cache = None
        users.audit(self._store, self._me, "readonly_on" if enable else "readonly_off", "admin", "", reason)
        return v

    EXPORT_ACTIONS = {"export_table", "bulk_pdfs", "export_report", "export_register_csv", "customer_statement",
                      "email_doc", "export_pdf", "export_order_pdf", "export_vendor_po_pdf", "export_bill_pdf",
                      "export_dc_pdf", "export_grn_pdf", "fy_archive", "bank_import"}

    @api_method
    def exports_log(self, since=""):
        since = since or (date.today() - timedelta(days=90)).isoformat()
        rows = [r for r in users.read_audit(self._store, since=since, limit=20000) if r.get("action") in self.EXPORT_ACTIONS]
        by = {}
        for r in rows:
            by[r.get("name") or r.get("user")] = by.get(r.get("name") or r.get("user"), 0) + 1
        return {"rows": rows[:1500], "since": since, "by_person": sorted(by.items(), key=lambda x: -x[1])}

    # ---------------------------------------------------------------- F4 privacy
    @api_method
    def privacy_info(self):
        return {"items": v43.PRIVACY, "contact_admin": [u.get("name") for u in self._users.load()
                                                        if u.get("active", True) and "admin" in (u.get("roles") or [])][:3]}

    @api_method
    def erase_contact(self, kind, rid):
        if kind not in v43.CONTACT_FIELDS:
            raise StorageError("Contacts can be erased from customers and vendors only.")
        k = masters.KINDS[kind]
        rec = self._store.get_doc(k["folder"], rid)
        if not rec:
            raise StorageError(f"That {k['label']} is not in the list.")
        gone = [f for f in v43.CONTACT_FIELDS[kind] if rec.get(f)]
        for f in v43.CONTACT_FIELDS[kind]:
            rec[f] = ""
        rec["contact_erased"] = {"at": now_iso(), "by": self._uname()}
        self._store.save_doc(k["folder"], rec, None, True, k["label"])
        users.audit(self._store, self._me, "erase_contact", "masters", rec.get("name") or rid, ", ".join(gone))
        return {"name": rec.get("name"), "erased": gone}

    # ---------------------------------------------------------------- G2 errors on the main PC
    @api_method
    def error_log(self):
        rv = self._v43s("errors_review", {})
        rows = v43.parse_error_files(self._store.p("logs"), since=(date.today() - timedelta(days=60)).isoformat())
        last = rv.get("at") or ""
        return {"rows": rows[:200], "new": sum(1 for r in rows if r.get("t", "") > last), "last_review": rv,
                "due": (not last) or (v43.days_since(last) or 0) > 7}

    @api_method
    def mark_errors_reviewed(self, note=""):
        self._store.write_setting("errors_review", {"at": now_iso(), "by": self._uname(), "note": str(note or "")[:300]})
        return type(self).error_log(self)["data"]

    # ---------------------------------------------------------------- F6 sync conflict copies
    def _conflict_folders(self):
        return ["quotes"] + sorted(_storage.DOC_KEYS)

    @api_method
    def conflicts_list(self):
        out = []
        for key in self._conflict_folders():
            for g in v43.conflict_groups(self._store.p(key)):
                out.append({"folder": key, **g})
        return {"groups": out, "folder": self._folder_status()}

    @api_method
    def resolve_conflict(self, folder, did, filename):
        import shutil
        if folder not in self._conflict_folders():
            raise StorageError("Unknown folder.")
        path = self._store.p(folder)
        groups = {g["id"]: g for g in v43.conflict_groups(path)}
        g = groups.get(did)
        files = [c["file"] for c in (g or {}).get("copies") or []]
        if filename not in files:
            raise StorageError("That copy is not available. Refresh the list.")
        park = self._store.p("conflicts", folder.replace("/", "-"), datetime.now().strftime("%Y-%m-%d %H%M%S"))
        os.makedirs(park, exist_ok=True)
        main = f"{did}.json"
        with self._store.lock(f"{folder.replace('/', '-')}-{did}"):
            for fn in files:
                if fn != filename:
                    shutil.move(os.path.join(path, fn), os.path.join(park, fn))
            if filename != main:
                os.replace(os.path.join(path, filename), os.path.join(path, main))
        self._store._dcache.clear()
        self._store._changed(folder)
        users.audit(self._store, self._me, "resolve_conflict", "admin", f"{folder}/{did}", f"kept {filename}")
        return {"kept": filename, "set_aside": [f for f in files if f != filename], "parked_in": os.path.relpath(park, self._store.root)}

    # ---------------------------------------------------------------- G3 data layout, financial-year archive
    def _write_layout(self):
        try:
            txt = v43.layout_text(_storage.LAYOUT, APP_VERSION, {})
            p = os.path.join(os.path.dirname(self._store.p("settings")), "DATA LAYOUT.txt")
            old = ""
            if os.path.exists(p):
                with open(p, encoding="utf-8") as f:
                    old = f.read()
            if old.split("\n", 3)[3:] != txt.split("\n", 3)[3:]:
                with open(p, "w", encoding="utf-8") as f:
                    f.write(txt)
            return txt
        except OSError as e:
            log_error(e)
            return ""

    @api_method
    def data_layout(self):
        return {"text": self._write_layout(), "path": "_System/DATA LAYOUT.txt"}

    ARCHIVE_SETS = [("quotes", "Quotations", "quote_no"), ("orders", "Sales Orders", "doc_no"), ("dcs", "Delivery Challans", "doc_no"),
                    ("vendor_quotes", "Vendor Quotations", "doc_no"), ("purchase", "Vendor POs", "doc_no"),
                    ("grns", "Goods Received", "doc_no"), ("vendor_bills", "Vendor Bills", "doc_no"),
                    ("vendor_payments", "Payments to Vendors", "doc_no"), ("proforma", "Proforma Invoices", "doc_no"),
                    ("invoices", "Tax Invoices RA Bills Credit Notes", "doc_no"), ("payments", "Receipts", "doc_no")]

    @api_method
    def fy_archive_list(self):
        return {"archives": list(reversed(self._v43s("archives", [])))[:20], "lock_upto": self._period_lock()}

    @api_method
    def fy_archive(self, fy):
        """G3: a read-only copy of every document of a closed financial year, with a register of each kind"""
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}", str(fy or "")) or int(fy[5:]) != (int(fy[:4]) + 1) % 100:
            raise StorageError("Choose a financial year like 2025-26.")
        with self._store.lock("fy-archive"):
            return self._fy_archive(fy)

    def _fy_archive(self, fy):
        y = int(fy[:4])
        fy_end = f"{y + 1}-03-31"
        lock = self._period_lock()
        if not lock or lock < fy_end:
            raise StorageError(f"Close the books up to 31-Mar-{y + 1} first (Accounts › Closing › Month-End Closing): "
                               "a year is archived only once it is closed.")
        base = self._store.p("archive", f"FY {fy}")
        if os.path.exists(base):
            raise StorageError(f"FY {fy} is archived already ({os.path.relpath(base, self._store.root)}).")
        tmp = base + ".part"
        shutil.rmtree(tmp, ignore_errors=True)                   # what an interrupted archive left behind is not mixed in
        os.makedirs(tmp)
        counts = {}
        for key, label, numk in self.ARCHIVE_SETS:
            docs = self._store.load_all_quotes()[0] if key == "quotes" else self._store.load_docs(key, None)[0]
            mine = [d for d in docs if v43.fy_of(d.get("date") or d.get("created_at")) == fy]
            if not mine:
                continue
            ddir = os.path.join(tmp, label)
            os.makedirs(ddir, exist_ok=True)
            with open(os.path.join(tmp, f"{label} register.csv"), "w", newline="", encoding="utf-8-sig") as f:
                w = csvsafe.writer(f)
                w.writerow(["Number", "Date", "Party", "Status", "Taxable (Rs)", "Total (Rs)", "Created by", "Last saved"])
                for d in sorted(mine, key=lambda x: (str(x.get("date") or ""), str(x.get(numk) or ""))):
                    t = d.get("totals") or {}
                    party = (d.get("customer") or d.get("vendor") or {}).get("name") or ""
                    w.writerow([d.get(numk) or "", d.get("date") or "", party, d.get("status") or "", t.get("taxable") or "",
                                t.get("grand_total") or d.get("amount") or "", d.get("created_by") or "", d.get("updated_at") or ""])
                    clean = {k: v for k, v in d.items() if not k.startswith("_")}
                    with open(os.path.join(ddir, f"{d['id']}.json"), "w", encoding="utf-8") as jf:
                        json.dump(clean, jf, ensure_ascii=False, indent=1)
            counts[label] = len(mine)
        with open(os.path.join(tmp, "README.txt"), "w", encoding="utf-8") as f:
            f.write(f"Apex archive of FY {fy}, made by {self._uname()} on {now_iso()} with Apex {APP_VERSION}.\n"
                    "A read-only copy for the records (keep 8 years). The live documents stay on the main PC.\n"
                    "Each folder holds one JSON file per document (layout: _System/DATA LAYOUT.txt); each register is a CSV.\n")
        os.replace(tmp, base)
        for dp, _, fns in os.walk(base):
            for fn in fns:
                try:
                    os.chmod(os.path.join(dp, fn), 0o444)
                except OSError as _ex:
                    logging.getLogger("compass." + __name__).debug("api/controls.py fy_archive: %s", _ex)
        a = self._v43s("archives", [])
        a.append({"fy": fy, "at": now_iso(), "by": self._uname(), "counts": counts, "folder": os.path.relpath(base, self._store.root)})
        self._store.write_setting("archives", a[-30:])
        return a[-1]

    # ---------------------------------------------------------------- P8 ageing
    @api_method
    def ageing_list(self):
        out = {"approvals": [], "late_pos": []}
        try:
            for r in type(self).approvals_pending(self)["data"] or []:
                if r.get("state") == "pending":
                    r["days"] = v43.days_since(r.get("requested_at")) or 0
                    out["approvals"].append(r)
            out["approvals"].sort(key=lambda r: -r["days"])
        except Exception as e:     # noqa
            log_error(e)
        if users.can(self._roles(), "po", "V"):
            out["late_pos"] = v43.late_pos(self._all_pos())
        return out

    # ---------------------------------------------------------------- P9 statutory settings
    def _statutory(self):
        v = self._v43s("statutory", {})
        return {"einvoice_on": bool(v.get("einvoice_on")), "eway_on": bool(v.get("eway_on")),
                "eway_limit": str(v.get("eway_limit") or "50000")}

    @api_method
    def statutory_settings(self):
        return self._statutory()

    @api_method
    def save_statutory_settings(self, cfg):
        lim = str(cfg.get("eway_limit") or "50000").replace(",", "").strip()
        if not re.fullmatch(r"\d{1,9}(\.\d{1,2})?", lim):
            raise StorageError("E-way bill limit: a rupee amount, for example 50000.")
        v = {"einvoice_on": bool(cfg.get("einvoice_on")), "eway_on": bool(cfg.get("eway_on")), "eway_limit": lim,
             "set_by": self._uname(), "set_at": now_iso()}
        self._store.write_setting("statutory", v)
        return self._statutory()

    # ---------------------------------------------------------------- E11 master data owners and duplicates
    @api_method
    def master_owners(self):
        v = {k: self._store.person_now(n) for k, n in (self._v43s("master_owners", {}) or {}).items()}
        return {k: str(v.get(k) or "") for k in ("customer", "vendor", "product")}

    @api_method
    def save_master_owners(self, cfg):
        names = {u.get("name") for u in self._users.load() if u.get("active", True)}
        v = {}
        for k in ("customer", "vendor", "product"):
            n = str(cfg.get(k) or "").strip()
            if n and n not in names:
                raise StorageError(f"'{n}' is not an active user.")
            v[k] = n
        self._store.write_setting("master_owners", v)
        return v

    @api_method
    def master_dup_check(self, kind, rec):
        k = masters.KINDS.get(kind)
        if not k:
            raise StorageError("Unknown list")
        return v43.near_duplicates(kind, rec, self._store.load_docs(k["folder"], None)[0])

    # ---------------------------------------------------------------- E10 bank reconciliation
    def _bank_path(self, did):
        if not re.fullmatch(r"[0-9a-f]{32}", str(did or "")):
            raise StorageError("Unknown statement.")
        return self._store.p("bank", f"{did}.json")

    def _bank_load(self, did):
        st = read_json(self._bank_path(did), default=None)
        if not st:
            raise StorageError("That statement is not available.")
        return st

    def _bank_save(self, st):
        st["updated_at"], st["updated_by"] = now_iso(), self._uname()
        atomic_write_json(self._bank_path(st["id"]), st)
        return st

    def _bank_view(self, st):
        rec, pays = self._all_receipts(), self._all_vpays()
        return {**st, "summary": v43.rec_summary(st, rec, pays)}

    @api_method
    def bank_list(self):
        out = []
        d = self._store.p("bank")
        for fn in os.listdir(d):
            if not fn.endswith(".json") or fn.startswith(".~"):
                continue
            st = read_json(os.path.join(d, fn), default=None)
            if not st or "id" not in st:
                continue
            ls = st.get("lines") or []
            out.append({"id": st["id"], "name": st.get("name"), "account": st.get("account") or "", "from": min((x["date"] for x in ls), default=""),
                        "to": max((x["date"] for x in ls), default=""), "lines": len(ls),
                        "matched": sum(1 for x in ls if x.get("match")), "uploaded_by": st.get("uploaded_by"), "uploaded_at": st.get("uploaded_at")})
        out.sort(key=lambda r: r["to"], reverse=True)
        return out

    @api_method
    def bank_import(self, filename, b64, name=""):
        if len(b64 or "") > 30_000_000:
            raise StorageError("That file is too large for a bank statement.")
        try:
            rows = v43.read_table(filename, _b64decode(b64.split(",")[-1]))
            lines = v43.parse_statement(rows)
        except StorageError:
            raise
        except ValueError as e:
            raise StorageError(str(e)) from e
        except Exception as e:     # noqa
            log_error(e)
            raise StorageError("The statement could not be read. Save it from your bank's site as Excel (.xlsx) or CSV and try again.") from e
        st = {"id": uuid.uuid4().hex, "name": (str(name or "").strip() or os.path.splitext(os.path.basename(filename))[0])[:120],
              "account": str(name or "")[:120], "file": os.path.basename(filename)[:120], "lines": lines,
              "uploaded_by": self._uname(), "uploaded_at": now_iso()}
        made = v43.match_lines(st["lines"], self._all_receipts(), self._all_vpays(), taken=self._bank_taken())
        self._bank_save(st)
        return {**self._bank_view(st), "auto_matched": made}

    def _bank_taken(self, skip=""):
        taken = set()
        d = self._store.p("bank")
        for fn in os.listdir(d):
            if fn.endswith(".json") and not fn.startswith(".~") and fn != f"{skip}.json":
                st = read_json(os.path.join(d, fn), default=None) or {}
                for ln in st.get("lines") or []:
                    m = ln.get("match")
                    if m and m.get("kind") != "none":
                        taken.add((m["kind"], m["id"]))
        return taken

    @api_method
    def bank_get(self, did):
        return self._bank_view(self._bank_load(did))

    def _bank_line(self, st, n):
        try:
            n = int(n)
        except (TypeError, ValueError):
            raise StorageError("Unknown line.") from None
        ln = next((x for x in st.get("lines") or [] if x.get("n") == n), None)
        if not ln:
            raise StorageError("Unknown line.")
        return ln

    @api_method
    def bank_match(self, did, n, kind, rid="", note=""):
        with self._store.lock(f"bank-{did}"):
            st = self._bank_load(did)
            ln = self._bank_line(st, n)
            if kind == "none":
                if len(str(note or "").strip()) < 3:
                    raise StorageError("Enter the nature of this line (for example: bank charges, interest, transfer between own accounts).")
                ln["match"] = {"kind": "none", "id": "", "doc_no": "", "party": str(note).strip()[:120], "how": f"no document ({self._uname()})"}
            else:
                pool = self._all_receipts() if kind == "receipt" else self._all_vpays() if kind == "vendor_payment" else None
                if pool is None:
                    raise StorageError("Match a credit to a receipt, a debit to a payment to a vendor.")
                if (kind == "receipt") != bool(ln.get("credit")):
                    raise StorageError("A credit is reconciled with a receipt; a debit with a payment to a vendor.")
                d = next((x for x in pool if x.get("id") == rid), None)
                if not d:
                    raise StorageError("That document is not available.")
                if d.get("status") in ("Cancelled", "Draft"):    # as in v43.match_lines
                    raise StorageError(f"{d.get('doc_no') or 'That document'} is {'cancelled' if d['status'] == 'Cancelled' else 'a draft'}, so no money of it is in the bank.")
                if (kind, rid) in self._bank_taken(skip=did) or any((x.get("match") or {}).get("id") == rid and x is not ln for x in st["lines"]):
                    raise StorageError(f"{d.get('doc_no') or 'That document'} is already matched to another bank line.")
                ln["match"] = {"kind": kind, "id": rid, "doc_no": d.get("doc_no") or "", "date": str(d.get("date") or "")[:10],
                               "party": (d.get("customer") or d.get("vendor") or {}).get("name") or "", "how": f"by {self._uname()}"}
                if v43.D(d.get("amount")) != v43.D(ln.get("credit") or ln.get("debit")):
                    ln["match"]["difference"] = f"{v43.D(ln.get('credit') or ln.get('debit')) - v43.D(d.get('amount')):.2f}"
            self._bank_save(st)
        return self._bank_view(st)

    @api_method
    def bank_unmatch(self, did, n):
        with self._store.lock(f"bank-{did}"):
            st = self._bank_load(did)
            self._bank_line(st, n)["match"] = None
            self._bank_save(st)
        return self._bank_view(st)

    @api_method
    def bank_automatch(self, did):
        with self._store.lock(f"bank-{did}"):
            st = self._bank_load(did)
            made = v43.match_lines(st["lines"], self._all_receipts(), self._all_vpays(), taken=self._bank_taken(skip=did))
            self._bank_save(st)
        return {**self._bank_view(st), "auto_matched": made}

    @api_method
    def bank_delete(self, did):
        with self._store.lock(f"bank-{did}"):
            p = self._bank_path(did)
            st = read_json(p, default=None) or {}
            shut = self._period_lock()
            if shut and any(str(x.get("date") or "")[:10] <= shut for x in st.get("lines") or []):
                raise StorageError("This statement has lines in a closed month, so it stays.")
            if os.path.exists(p):
                os.remove(p)
        return True
