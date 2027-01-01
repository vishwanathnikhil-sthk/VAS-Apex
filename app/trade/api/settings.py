"""Apex API: Shared folder, settings, the window title bar, HSN.
Part of class Api (main.py); moved from main.py in v5.2.2 without changes to behaviour."""
from api.base import (gstin_or_fail, imagesafe, APP_VERSION, EDITION, GST_LINKS, LAYOUT, STATUSES, StorageError, _ASSET_RE, _b64decode,
    _full_path, _settings_shape, _storage, _tint_title_bar, _win_is_max, api_method, base64, billing, calc,
    contrast, defaults, ensure_white_text, extract_palette, hsn, hsnlist, importer, log_error, masters, now_iso,
    open_with_os, orders, os, paperparts, purchase, re, read_json, reports, series_mod, storage_valid_id, sys, textclean, tint,
    titlebar, users, uuid)  # noqa: F401
from core import modules


class SettingsMixin:

    # ------------------------------------------------------------------ bootstrap
    @api_method
    def init(self):
        return {
            "version": APP_VERSION,
            "edition": EDITION,
            "default_folder": _storage.default_data_folder(),
            "user": self._uname(),
            "shared_folder": self._store.root,
            "entities": self._entities(),
            "terms": self._store.read_setting("terms", defaults.TERMS),
            "app": self._app_settings(),
            "states": [{"code": k, "name": v} for k, v in sorted(calc.STATES.items(), key=lambda kv: kv[1])],
            "statuses": STATUSES,
            "targets": [{"key": k, "label": l} for k, l in importer.TARGETS],
            "native": self._window is not None,
            "last_entity": self._local.get("last_entity") or "VA",
            "hsn": self._store.read_setting("hsn", hsn.default_master()),
            "font_sections": self._font_sections(),
            "print_parts": paperparts.listing(self._app_settings().get("print_parts"), self._entity(None).get("show_bank", True)),
            "order_statuses": orders.STATUSES,
            "vq_statuses": purchase.VQ_STATUSES, "po_statuses": purchase.PO_STATUSES, "work_types": purchase.WORK_TYPES,
            "doc_types": [{"key": k, "label": l, "code": c, "gst": g} for k, l, c, g in series_mod.DOC_TYPES],
            "master_fields": {k: v["fields"] for k, v in masters.KINDS.items()},
            "cn_reasons": billing.CN_REASONS, "pay_modes": billing.PAY_MODES,
            "reports": [{"key": k, "label": l, "hint": h} for k, l, h in reports.REPORTS
                        if not self._me or k in users.reports_for(self._me.get("roles"), [x[0] for x in reports.REPORTS])],
            "can_cancel": self._can_cancel(),
            "auth": self._auth_info(),
            "off": {"areas": sorted(modules.off_areas()), "tabs": sorted(modules.off_tabs())},
            "v43": {"release_block": self._release_block(), "readonly": self._readonly() or {},     # v4.1
                    "period_lock": self._period_lock(), "statutory": self._statutory(),
                    "owners": {k: self._store.person_now(str((self._v43s("master_owners", {}) or {}).get(k) or "")) for k in ("customer", "vendor", "product")}},
        }

    @api_method
    def set_local(self, shared_folder, user_name):
        # Before anyone signs in this is only for setting Apex up: the folder in use has no users yet, or cannot be
        # reached (moved, the office network not ready). Otherwise only an Admin may point this PC to another shared folder.
        if not (self._me and users.has(self._roles(), "system")) and self._folder_has_users():
            raise StorageError("Only an Admin can change the main PC. Sign in as Admin first "
                               "(Settings › Shared Folder).")
        shared_folder = _full_path(shared_folder, "shared folder")
        if not shared_folder:
            raise StorageError("Please choose a folder.")
        os.makedirs(shared_folder, exist_ok=True)
        test = os.path.join(shared_folder, f".write-test-{uuid.uuid4().hex[:6]}")
        try:
            with open(test, "w", encoding="utf-8") as f:
                f.write("ok")
            os.remove(test)
        except OSError as e:
            raise StorageError(f"Cannot write to this folder: {e}") from e
        self._local.set(shared_folder=shared_folder, user_name=(user_name or "").strip() or "user")
        self._open_store()
        return True

    def _folder_has_users(self):
        try:
            return bool(self._store) and os.path.isdir(self._store.root) and bool(self._users.load())
        except Exception as e:      # noqa - an unreadable user list counts as having users (fail closed)
            log_error(e)
            return True

    @api_method
    def browse_folder(self):
        if not self._window:
            return None
        import webview
        res = self._window.create_file_dialog(webview.FOLDER_DIALOG, directory=self._store.root)
        if res:
            return res[0] if isinstance(res, (list, tuple)) else res
        return None

    @api_method
    def open_data_folder(self, sub=""):
        if sub and sub not in LAYOUT:
            raise StorageError("Unknown folder")
        p = self._store.p(sub) if sub else self._store.root
        os.makedirs(p, exist_ok=True)
        open_with_os(p)
        return True

    @api_method
    def folder_guide(self):
        s = self._store
        rows = [("Quotation PDFs", "quote_pdf"), ("Sales order PDFs", "order_pdf"), ("Delivery challan PDFs", "dc_pdf"), ("Goods received note PDFs", "grn_pdf"), ("Customer statements", "statements"),
                ("Sales order attachments (customer PO documents)", "order_files"),
                ("Vendor quotation files (from vendors)", "vq_files"), ("Vendor PO PDFs", "purchase_pdf"),
                ("Vendor PO attachments (signed acceptance)", "po_files"), ("Proforma invoice PDFs", "proforma_pdf"),
                ("Tax invoice and RA bill PDFs", "invoice_pdf"), ("Masters: customers", "masters/customers"),
                ("Masters: vendors", "masters/vendors"), ("Masters: products", "masters/products"),
                ("Exported registers (CSV)", "exports"), ("Backups (last 5 versions of every document)", "backups")]
        return {"root": s.root, "rows": [{"label": l, "key": k, "path": os.path.relpath(s.p(k), s.root)} for l, k in rows]}

    # ------------------------------------------------------------------ settings
    def _entity_used(self, eid):
        return any(d.get("entity_id") == eid for what in ("quotes", "orders", "proforma", "invoices", "payments", "purchase", "vendor_quotes", "vendor_bills", "vendor_payments", "vendor_debit_notes", "dcs", "mirs", "grns", "letters", "leads", "tenders", "guarantees") for d in self._store.load_docs(what, None)[0])

    @api_method
    def save_entities(self, entities):
        ids = [e.get("id") for e in entities]
        if not ids or not all(isinstance(i, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,20}", i) for i in ids) or len(set(ids)) < len(ids):
            raise StorageError("Keep at least one company, each with its own code. Nothing was changed.")
        gone = [e.get("short") or e.get("name") or e["id"] for e in self._entities() if e.get("id") not in ids and self._entity_used(e.get("id"))]
        if gone:
            raise StorageError(f"{gone[0]} is on saved documents, so it cannot be removed.")
        for e in entities:
            if not str(e.get("legal_name") or "").strip():
                raise StorageError("Enter the name of the company.")
            gstin_or_fail(e, "Company")
            g = calc.validate_gstin(e.get("gstin"))
            if e.get("gstin") and g["ok"]:
                e["state_code"] = g["state_code"]
            e["primary"] = ensure_white_text(e.get("primary") or "#1F3A93")
        self._store.write_setting("entities", entities)
        return entities

    # ---------------------------------------------------------------- v5.1.3: the app bar is the window's title bar
    @api_method
    def win_info(self):
        """Whether Apex draws the title bar itself (Windows draws it otherwise), and the window's state"""
        w = self._window
        return {"frameless": bool(w is not None and titlebar.own_bar()), "mode": titlebar.mode(), "maximized": _win_is_max(self),
                "native_frame": self._local.get("title_bar") == "standard", "why": titlebar.STATE.get("error", "")}

    @api_method
    def win_ctl(self, action):
        """minimize / maximize / restore / toggle / close, for the window's own buttons"""
        w = self._window
        if w is None:
            return False
        mx = _win_is_max(self)
        if action == "minimize":
            w.minimize()
        elif action in ("maximize", "toggle") and not mx:
            w.maximize()
        elif action in ("restore", "toggle") and mx:
            w.restore()
        elif action == "close":
            w.destroy()
            return True
        return {"maximized": _win_is_max(self)}

    @api_method
    def win_edge(self, edge, dx, dy):
        """resize from the top edge or a top corner (Windows itself handles the other edges). The first call of a
        drag sends edge "begin"."""
        w = self._window
        if w is None or not titlebar.own_bar() or _win_is_max(self):
            return False
        if edge == "begin":
            self._edge_start = titlebar.window_rect(w)
            return True
        if not getattr(self, "_edge_start", None) or edge not in ("n", "ne", "nw"):
            return False
        titlebar.resize_from(w, self._edge_start, float(dx), float(dy), edge)
        return True

    @api_method
    def win_move(self, x, y):
        """drag by the top bar when WebView2 cannot do it itself (older runtime): move the window's top left
        to screen x, y (page pixels)"""
        w = self._window
        if w is not None and titlebar.own_bar() and not _win_is_max(self):
            w.move(int(x), int(y))
        return True

    @api_method
    def win_frame(self, native):
        """Name menu: the standard Windows title bar instead (from the next time Apex opens)"""
        self._local.set(title_bar="standard" if native else "own")
        return {"native_frame": bool(native)}

    @api_method
    def tint_title_bar(self, colour):
        """Keep the window's edge and title bar the colour of the screen: dark on sign-in and home, light elsewhere."""
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", str(colour or "")):
            return False
        if self._window is not None and sys.platform.startswith("win"):
            _tint_title_bar(self, colour)
        return True

    @api_method
    def save_terms(self, terms):
        good = isinstance(terms, list) and all(isinstance(t, dict) and str(t.get("name") or "").strip() and isinstance(t.get("terms"), list) and all(isinstance(x, str) for x in t["terms"]) for t in terms)
        if not good:
            raise StorageError("Each set of terms needs a name and its lines. Nothing was changed.")
        self._store.write_setting("terms", terms)
        return terms

    @api_method
    def save_hsn_master(self, rows):
        rows = [r for r in rows if str(r.get("keywords") or "").strip() and str(r.get("hsn") or "").strip()]
        self._store.write_setting("hsn", rows)
        return rows

    @api_method
    def reset_hsn_master(self):
        rows = hsn.default_master()
        self._store.write_setting("hsn", rows)
        return rows

    @api_method
    def suggest_hsn(self, q, only_blank=True):
        quotes, _ = self._store.load_all_quotes()
        history = hsn.build_history([x for x in quotes if x.get("id") != q.get("id")])
        master = self._store.read_setting("hsn", hsn.default_master())
        return hsn.suggest(q.get("items") or [], master, history, only_blank)

    # ------------------------------------------------------------------ HSN tab
    def _official(self):
        path = self._store.p("settings", "hsn_official.json")
        try:
            mt = _storage.json_time(path)
        except OSError:
            return {"codes": []}
        if getattr(self, "_off_cache", None) and self._off_cache[0] == (path, mt):
            return self._off_cache[1]
        data = read_json(path, default={"codes": []}) or {"codes": []}
        self._off_cache = ((path, mt), data)
        return data

    @api_method
    def hsn_status(self):
        d = self._official()
        return {k: d.get(k) for k in ("count", "imported_at", "imported_by", "filename")} | {"links": GST_LINKS}

    @api_method
    def import_hsn_official(self, filename, b64):
        raw = _b64decode(b64.split(",")[-1])
        try:
            codes = hsnlist.parse(raw, filename)
        except ValueError as e:
            raise StorageError(str(e)) from e
        data = {"count": len(codes), "imported_at": now_iso(), "imported_by": self._uname(),
                "filename": filename, "codes": codes}
        self._store.write_setting("hsn_official", data)
        self._off_cache = None
        return {k: data[k] for k in ("count", "imported_at", "imported_by", "filename")}

    @api_method
    def hsn_search(self, query, limit=150, history=True):
        q = (query or "").strip()
        out = {"official": [], "team": [], "history": []}
        if not q:
            return out
        out["official"] = hsnlist.search(self._official().get("codes") or [], q, limit)
        words = [w for w in q.lower().split() if w]
        for r in self._store.read_setting("hsn", hsn.default_master()):
            hay = f"{r.get('keywords', '')} {r.get('label', '')} {r.get('hsn', '')}".lower()
            if all(w in hay for w in words) or str(r.get("hsn", "")).startswith(q):
                out["team"].append({"code": r.get("hsn", ""), "desc": r.get("label", ""),
                                    "keywords": r.get("keywords", "")})
        seen = set()
        for x in (sorted(self._store.load_all_quotes()[0], key=lambda z: z.get("updated_at") or "", reverse=True) if history else []):
            for it in x.get("items") or []:
                h = (it.get("hsn") or "").strip()
                if not h or it.get("type") == "section" or it.get("hsn_suggested"):
                    continue
                first = (it.get("desc") or "").strip().split("\n")[0][:120]
                hay = f"{it.get('desc', '')} {it.get('make', '')} {it.get('model', '')} {h}".lower()
                if all(w in hay for w in words) and (h, first.lower()) not in seen:
                    seen.add((h, first.lower()))
                    out["history"].append({"code": h, "desc": first, "make": it.get("make", ""),
                                           "model": it.get("model", ""), "quote_no": x.get("quote_no", "")})
                    if len(out["history"]) >= 40:
                        break
            if len(out["history"]) >= 40:
                break
        return out

    @api_method
    def open_link(self, key):
        url = GST_LINKS.get(key)
        if not url:
            raise StorageError("Unknown link")
        import webbrowser
        webbrowser.open(url)
        return url

    @api_method
    def clean_items(self, items):
        n = 0
        for it in items:
            if textclean.clean_item(it):
                n += 1
        return {"items": items, "changed": n}

    @api_method
    def save_app_settings(self, app):
        roles = list(self._me.get("roles") or [])
        if not users.has(roles, "system"):
            if not users.can(roles, "settings_tally", "I"):
                raise StorageError("Only the Owner or an Admin can change settings.")
            cur = self._app_settings()                 # Accounts: the Tally tolerance only, the rest stays as it is
            cur["tally_tolerance"] = app.get("tally_tolerance", cur.get("tally_tolerance"))
            app = cur
        cur, sent = self._app_settings(), app                 # what the screen did not send stays as it is
        app = {**cur, **_settings_shape(app if isinstance(app, dict) else {})}
        if getattr(self, "_person", {}).get("apex_role", "Owner") != "Owner":      # approval limits are the Owner's, whatever the screen sent
            app.update({k: v for k, v in cur.items() if k.startswith("appr_") or k == "min_margin_pct"})
        elif isinstance(sent, dict):                          # 0 means no limit, so a box that was cleared must not be read as 0
            for k in ("appr_quote_margin_pct", "min_margin_pct"):
                if sent.get(k) is not None and not 0 <= calc.to_dec(sent[k], calc.to_dec(-1)) <= 100:
                    raise StorageError("Enter the lowest margin as a percentage up to 100, or 0 for no limit.")
            for k, what in (("appr_so_value", "sales orders"), ("appr_po_value", "vendor POs"), ("appr_vpay_value", "payments to vendors"), ("appr_expense_value", "site expenses")):
                if sent.get(k) is not None and calc.to_dec(sent[k], calc.to_dec(-1)) < 0:
                    raise StorageError(f"Enter the approval limit for {what}, or 0 for no limit.")
        if not 0 <= calc.to_dec(app.get("tally_tolerance"), calc.to_dec(-1)) <= 1000:
            raise StorageError("The permitted difference must be from ₹ 0 to ₹ 1,000.")
        app["print_parts"], app["print_look"] = paperparts.clean_standard(app.get("print_parts")), 129
        self._store.write_setting("app", _settings_shape(app))
        return self._app_settings()

    @api_method
    def list_modules(self):
        return [{"key": k, "label": m["label"], "group": m["group"], "hint": m["hint"], "on": k not in modules.off()} for k, m in modules.MODULES.items()]

    @api_method
    def set_modules(self, off):
        """The modules that are disabled from now on, on every PC. No record is changed."""
        if not isinstance(off, list) or not all(isinstance(k, str) and k in modules.MODULES for k in off):
            raise StorageError("That module is not in the list. Nothing was changed.")
        self._store.write_setting("modules", {"off": sorted(set(off)), "by": self._uname(), "at": now_iso()})
        modules.set_off(off)
        return self.list_modules()["data"]

    @api_method
    def upload_asset(self, entity_id, kind, filename, b64):
        """kind = 'logo' | 'signature'. Returns palette when a logo is uploaded."""
        if kind not in ("logo", "signature"):
            raise StorageError("Choose whether this is the logo or the signature.")
        if not storage_valid_id(entity_id) or not re.fullmatch(r"[A-Za-z0-9_\-]{1,40}", entity_id):
            raise StorageError("Choose the company this picture is for.")
        raw = imagesafe.decode_b64(b64, filename)
        img = imagesafe.open_image(raw, filename)          # size, bomb and format checks; the file is closed
        if img.mode not in ("RGB", "RGBA"):
            img = img.convert("RGBA")
        img.thumbnail((1200, 1200))
        name = f"{entity_id}-{kind}.png"
        png = imagesafe.image_bytes(img, "PNG")
        imagesafe.write_atomic(self._store.p("logos", name), png)
        out = {"file": name}
        if kind == "logo":
            pal = extract_palette(png)                     # from the checked, already reduced picture
            out["palette"] = pal
        return out

    @api_method
    def get_asset(self, filename):
        """a company logo or signature (shown before sign-in too): only a picture file directly in _System/logos"""
        if not filename:
            return ""
        filename = str(filename)
        if os.path.basename(filename) != filename or not _ASSET_RE.match(filename):
            raise StorageError("That is not a picture Apex keeps.")
        base = os.path.realpath(self._store.p("logos"))
        p = os.path.realpath(os.path.join(base, filename))
        if os.path.normcase(os.path.dirname(p)) != os.path.normcase(base):
            raise StorageError("That is not a picture Apex keeps.")
        if not os.path.isfile(p):
            return ""
        with open(p, "rb") as f:
            data = f.read()
        mime = "image/jpeg" if filename.lower().endswith((".jpg", ".jpeg")) else "image/png"
        return f"data:{mime};base64," + base64.b64encode(data).decode()

    @api_method
    def check_color(self, hex_color):
        try:
            hex_to_rgb_ = __import__("core.colors", fromlist=["hex_to_rgb"]).hex_to_rgb
            hex_to_rgb_(hex_color)
        except ValueError as e:
            raise StorageError(str(e)) from e
        fixed = ensure_white_text(hex_color)
        return {"input": hex_color, "fixed": fixed, "contrast_in": round(contrast(hex_color, "#FFFFFF"), 2),
                "contrast_fixed": round(contrast(fixed, "#FFFFFF"), 2), "tint": tint(hex_color, 0.85)}

    @api_method
    def validate_gstin(self, g):
        return calc.validate_gstin(g)
