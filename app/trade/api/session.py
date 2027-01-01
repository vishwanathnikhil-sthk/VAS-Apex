"""Apex API: Set-up, sign-in, users, roles, approvals and "being edited by".
Part of class Api (main.py); moved from main.py in v5.2.2 without changes to behaviour."""
import logging
from api.base import (AP, APP_VERSION, AREA_NAME, EDITION, LEVEL_VERB, LocalConfig, NEED, SharedStore,
    StorageError, _SHARED_LOG, _settings_shape, _storage, api_method, approvals, copy, defaults, hsn, insight,
    json, log_error, masters, now_iso, os, q_status, re, reports, resource_dir, series_mod, threading, time, users,
    uuid, v43)  # noqa: F401
from core import modules


class SessionMixin:
    def __init__(self):
        self._window = None
        self._import = None
        self._lock = threading.RLock()
        self._local = LocalConfig()
        self._store = None
        self._me = None                     # the signed-in user (dict from users.json) - None until sign-in
        self._no_auto = False               # after "Switch User": do not sign the remembered person in again
        self._throttle = users.Throttle(os.path.join(_storage.local_config_dir(), "signin-throttle.json"))
        self._open_store()

    # ------------------------------------------------------------------ setup
    def _open_store(self):
        folder = self._local.get("shared_folder")
        os.makedirs(folder, exist_ok=True)
        self._store = SharedStore(folder, user=self._local.get("user_name"))
        self._store.guard = self._store_guard                  # v4.1 (C4 E9): closed periods cannot change
        _SHARED_LOG["dir"] = self._store.p("logs")
        self._plock_cache = self._rel_cache = self._ro_cache = None
        self._users = users.UserStore(self._store)
        self._load_roles()
        self._me = None
        self._auto_sign_in()
        s = self._store
        if s.read_setting("entities", None) is None:
            s.write_setting("entities", copy.deepcopy(defaults.ENTITIES))
        if s.read_setting("terms", None) is None:
            s.write_setting("terms", copy.deepcopy(defaults.TERMS))
        if s.read_setting("app", None) is None:
            s.write_setting("app", copy.deepcopy(defaults.APP))
        if s.read_setting("hsn", None) is None:
            s.write_setting("hsn", hsn.default_master())
        ser = s.read_setting("series", None)
        changed = ser is None
        if ser is None:                                     # v2.0: number series for the new documents
            ser = copy.deepcopy(series_mod.DEFAULT_SERIES)
        elif series_mod.add_missing_defaults(ser):          # newer versions add series for new document types
            changed = True
        if not any("quotation" in (x.get("doc_types") or []) for x in ser):
            # v2.4: quotation numbers move into Number Series (were the entity's "prefix")
            ents = s.read_setting("entities", None) or defaults.ENTITIES
            ser[:0] = series_mod.quote_series(ents, (s.read_setting("app", None) or {}).get("number_width", 3))
            changed = True
        if changed:
            s.write_setting("series", ser)
        self._seed_logo()
        try:                                                    # v4.1 (C4 G1, G3)
            self._write_layout()
            self._upgrade_backup()
        except Exception as e:     # noqa - never stops the app
            log_error(e)

    def _seed_logo(self):
        """Give every entity the VijethaArc logo once (a logo removed later is not re-added)."""
        src = os.path.join(resource_dir(), "assets", "vijethaarc-logo.png")
        if not os.path.exists(src):
            return
        ents = self._entities()
        changed = False
        for e in ents:
            if e.get("logo_seeded"):
                continue
            e["logo_seeded"] = True
            changed = True
            if not e.get("logo"):
                name = f"{e['id']}-logo.png"
                dst = self._store.p("logos", name)
                if not os.path.exists(dst):
                    import shutil
                    shutil.copyfile(src, dst)
                e["logo"] = name
                if (e.get("primary") or "").upper() in ("", "#1F3A93"):
                    e["primary"], e["accent"] = "#191919", "#D9551F"
        if changed:
            self._store.write_setting("entities", ents)

    def _entities(self):
        return self._store.read_setting("entities", copy.deepcopy(defaults.ENTITIES))

    def _entity(self, eid):
        ents = self._entities()
        for e in ents:
            if e.get("id") == eid:
                return e
        if not ents:
            raise StorageError("No company is set up yet. An Admin adds it in Settings › Company & Branding.")
        return ents[0]

    def _app_settings(self):
        a = copy.deepcopy(defaults.APP)
        saved = self._store.read_setting("app", {}) or {}
        a.update(_settings_shape(saved if isinstance(saved, dict) else {}))   # a damaged value never stops the app
        if a["print_look"] < 129:                     # saved for the old layouts, where other sizes were needed
            a["font_sizes"], a["rupee_in_cells"] = {}, False
        titles = dict(defaults.COL_TITLES)
        titles.update(a.get("col_titles") if isinstance(a.get("col_titles"), dict) else {})
        if titles.get("make") == "Make / Model":      # v1.1 -> Make and Model are separate columns now
            titles["make"] = "Make"
        a["col_titles"] = titles
        if "appr_quote_margin_pct" not in (self._store.read_setting("app", {}) or {}) and \
                float(a.get("min_margin_pct") or 0) < 15:
            a["min_margin_pct"] = 15        # v2.14: one minimum margin, 15%, for approvals, PO warnings and exceptions
        if not a.get("appbar_line"):              # v2.11: one line colour for the whole app (it was set per company)
            ents = self._store.read_setting("entities", []) or []
            first = ents[0] if ents and isinstance(ents[0], dict) else {}
            a["appbar_line"] = {"accent": "red", "primary": "navy"}.get(first.get("appbar_line") or "accent", first.get("appbar_line") or "red")
            a["appbar_line_custom"] = first.get("appbar_line_custom") or "#D92B22"
        return a

    # ------------------------------------------------------------------ users, sign-in, roles (v2.9)
    def _uname(self):
        """The name stamped on documents: the signed-in person; the typed PC name only before anyone signs in."""
        return (self._me or {}).get("name") or self._local.get("user_name") or "user"

    def _users_lock(self):
        """users.json is changed under a lock on the main PC, so two PCs never overwrite each other's change"""
        return self._store.lock("users")

    def _set_me(self, u):
        self._me = u
        if self._store is not None:
            self._store.user = self._uname()

    def _auto_sign_in(self):
        """"Remember me on this PC": a user whose list of PCs holds this Windows login is signed in straight away."""
        if self._no_auto:
            return
        try:
            pc = users.pc_id()
            for u in self._users.load():
                if u.get("active", True) and pc in (u.get("pcs") or []) and users.can_use_compass(u):
                    self._set_me(u)
                    users.audit(self._store, u, "sign_in", detail="remembered on this PC")
                    return
        except Exception as e:   # noqa  - an unreadable users.json must not stop the app; the sign-in screen says why
            log_error(e)

    def _gate(self, name, args):
        if name not in NEED:                      # v5.2.1: fail closed - every API function must say who may call it
            raise StorageError("Apex received a request it does not allow.")
        need = NEED[name]
        if need is None:
            return ""
        if not self._me:
            raise StorageError("Please sign in first.")
        # a person made inactive (or whose roles changed) by Admin: checked against the shared user list once a minute
        if time.time() - getattr(self, "_me_checked", 0) > 60:
            self._me_checked = time.time()
            try:
                cur = next((x for x in self._users.load() if x.get("id") == self._me["id"]), None)
            except Exception:
                cur = self._me                   # user list unreadable: keep working, the folder check reports it
            if cur is not None and not cur.get("active", True):
                self._me = None
                raise StorageError("SIGNED_OUT:Admin has made your account inactive, so you are signed out. Ask Admin if this is a mistake.")
            if cur is not None and not users.can_use_compass(cur):
                self._me = None
                raise StorageError("SIGNED_OUT:Admin has set your account to Atlas only, so you are signed out of Apex.")
            if cur is not None:
                self._me = {**self._me, "roles": cur.get("roles", self._me.get("roles")), "name": cur.get("name", self._me.get("name"))}
            self._load_roles()
        self._module_on(name, need, args)
        roles = self._me.get("roles") or []
        if v43.is_write(name, need):                            # v4.1: G1 version lock, F7 read-only switch
            blk = self._release_block()
            if blk:
                raise StorageError(blk)
            ro = self._readonly()
            if ro and not users.has(roles, "system"):
                raise StorageError(f"READ_ONLY:Apex is read-only for now ({ro.get('reason') or 'Admin turned this on'}; "
                                   f"{ro.get('by', 'Admin')}, {str(ro.get('at', ''))[:16].replace('T', ' ')}). You can open, "
                                   "print and search; saving is disabled until the Owner or an Admin turns this off.")
        if need == "auth":
            return ""
        if need == "admin":
            if not users.has(roles, "system"):
                raise StorageError("Only the Owner or an Admin can do this.")
            return "admin"
        area, level = need
        if callable(area):
            area = area(args)
        if not users.can(roles, area, level):
            if area == "cancel":
                raise StorageError("Only the Owner, an Admin or an Accountant can cancel an issued document.")
            raise StorageError(f"Your role ({users.public(self._me)['role_label']}) cannot {LEVEL_VERB[level]} "
                               f"{AREA_NAME.get(area, area)}. Ask Admin if you need this.")
        return area

    def _folder_status(self):
        """green: the main PC can be read and written; amber: readable but read-only, or the office network made a copy of
        the user list (not up to date); red: it cannot be reached."""
        folder = self._local.get("shared_folder") or ""
        if not folder or not os.path.isdir(folder):
            return {"state": "red", "message": "The shared folder cannot be reached. Check that the office network is running, or choose the folder again."}
        try:
            probe = os.path.join(os.path.dirname(self._store.p("settings")), f".probe-{uuid.uuid4().hex[:6]}")
            with open(probe, "w", encoding="utf-8") as f:
                f.write("ok")
            os.remove(probe)
        except OSError:
            return {"state": "amber", "message": "The shared folder can be read but not written. Saving will fail until it is fixed."}
        sysdir = os.path.dirname(self._store.p("settings"))
        copies = [f for f in os.listdir(sysdir) if f.startswith("users") and f.endswith(".json") and f != "users.json"] if os.path.isdir(sysdir) else []
        if copies:
            return {"state": "amber", "message": "the office network made a copy of the user list (" + copies[0] + "). Retain the latest one."}
        return {"state": "green", "message": "Connected"}

    def _auth_info(self):
        """What the screen may know. Before sign-in: no names, no roles, nobody's details - only whether this is the
        first start, the username last used on this PC, and the state of the main PC."""
        try:
            team = self._users.ensure_usernames()
            err = ""
        except (RuntimeError, OSError) as e:
            team, err = [], str(e)
        info = {"signed_in": bool(self._me), "error": err, "setup": not team and not err,
                "last_username": self._local.get("last_username") or "", "pc": users.pc_id(),
                "folder": {"path": self._local.get("shared_folder") or "", **self._folder_status()},
                "version": APP_VERSION, "edition": EDITION, "suggest_name": self._local.get("user_name") or ""}
        if self._me:
            info.update({"me": users.public(self._me), "perms": users.perms_for(self._me.get("roles")),
                         "margins": users.has(self._me.get("roles"), "see_margins"),
                         "funcs": sorted(users.funcs_for(self._me.get("roles"))),
                         "roles": [{"key": r["key"], "label": r["label"], "hint": r["hint"]} for r in users.all_roles()],
                         "remembered": users.pc_id() in (self._me.get("pcs") or [])})
        else:
            info.update({"me": None, "perms": {}, "margins": False, "funcs": [], "roles": [], "remembered": False})
        return info

    @api_method
    def auth_state(self):
        return self._auth_info()

    @api_method
    def setup_admin(self, name, email, pin, remember=True, username=""):
        """First start after the update: the person installing becomes Admin and adds the others."""
        with self._lock, self._users_lock():
            if self._users.load():
                raise StorageError("Users already exist. Select your name and sign in.")
            name = (name or "").strip()
            if not name:
                raise StorageError("Enter your name.")
            bad = users.valid_pin(pin)
            if bad:
                raise StorageError(bad)
            un = users.norm_username(username) or users.username_for(name, set())
            bad = users.valid_username(un)
            if bad:
                raise StorageError(bad)
            u = {"id": "u-" + uuid.uuid4().hex[:8], "username": un, "name": name, "initials": users.initials_of(name),
                 "email": (email or "").strip(), "roles": ["admin"], "limit": 0, "active": True,
                 "pin": users.hash_pin(pin), "pcs": [users.pc_id()] if remember else [],
                 "created_at": now_iso(), "created_by": name}
            self._users.save([u])
            self._set_me(u)
            self._no_auto = False
            self._local.set(last_username=un)
            users.audit(self._store, u, "setup_admin", "users", name)
            users.audit(self._store, u, "sign_in")
            return self._auth_info()

    @api_method
    def sign_in(self, username, pin, remember=False):
        """Username + PIN. A wrong attempt never says which of the two was wrong."""
        key = users.norm_username(username)
        unl = next((x.get("unlocked_at") for x in self._users.load() if users.norm_username(x.get("username")) == key), None)
        if unl:
            self._throttle.clear_if_before(key, unl)
        wait = self._throttle.wait_left(key)
        if wait:
            raise StorageError(f"Too many unsuccessful attempts. Try again in {wait} seconds.")
        # The PIN check (deliberately slow, PBKDF2) runs with no lock held: a sign-in never holds up other PCs.
        # The shared user list is locked only to write it - for "Remember me" or the one-time username set-up.
        team = self._users.load()
        if any(not x.get("username") for x in team):
            with self._users_lock():
                team = self._users.ensure_usernames()
        u = next((x for x in team if users.norm_username(x.get("username")) == key and x.get("active", True)), None)
        ok = users.check_pin(u, pin) if u else users.check_pin(users.DUMMY_USER, pin) and False   # same work either way
        with self._lock:
            if not ok:
                n = self._throttle.bad(key)
                if u:
                    users.audit(self._store, u, "sign_in_failed", detail=f"attempt {n}")
                raise StorageError("Username or PIN is not right." + (" Ask an Admin to set a new PIN if you have forgotten it." if n >= 3 else ""))
            self._throttle.good(key)
            if not users.can_use_compass(u):
                users.audit(self._store, u, "sign_in_refused", detail="Atlas only")
                raise StorageError("This account is set up for Atlas only. Ask Admin if you need Apex too.")
            if remember:
                u = self._remember_on_this_pc(u["id"]) or u
            self._set_me(u)
            self._no_auto = False
            self._local.set(last_username=u["username"])
            users.audit(self._store, u, "sign_in", detail="remembered on this PC" if remember else "")
            return self._auth_info()

    def _remember_on_this_pc(self, uid):
        """"Remember me": this PC is noted on the person (and taken off anyone else - one person per Windows login).
        The list is read again under the shared lock, so a change another PC made meanwhile is kept."""
        pc = users.pc_id()
        with self._users_lock():
            team = self._users.load()
            me = next((x for x in team if x.get("id") == uid), None)
            if not me:
                return None
            for x in team:
                x["pcs"] = [p for p in (x.get("pcs") or []) if p != pc]
            me["pcs"] = (me.get("pcs") or []) + [pc]
            self._users.save(team)
            return me

    @api_method
    def lock(self):
        """Idle lock: back to the sign-in screen with the username filled in (only PCs not marked "Remember me")."""
        if self._me:
            self._local.set(last_username=self._me.get("username", ""))
            users.audit(self._store, self._me, "locked", detail="idle")
        self._set_me(None)
        self._no_auto = True
        return self._auth_info()

    @api_method
    def sign_out(self):
        """Switch User: back to the sign-in screen; the remembered person is not signed in again until then."""
        if self._me:
            users.audit(self._store, self._me, "sign_out")
        self._set_me(None)
        self._no_auto = True
        return self._auth_info()

    @api_method
    def forget_this_pc(self):
        with self._lock, self._users_lock():
            team = self._users.load()
            pc = users.pc_id()
            for x in team:
                x["pcs"] = [p for p in (x.get("pcs") or []) if p != pc]
            self._users.save(team)
            self._me = next((x for x in team if x["id"] == self._me["id"]), self._me)
            return self._auth_info()

    @api_method
    def change_my_pin(self, old, new):
        with self._lock, self._users_lock():
            team = self._users.load()
            u = next((x for x in team if x["id"] == self._me["id"]), None)
            if not u or not users.check_pin(u, old):
                raise StorageError("Your current PIN is incorrect.")
            bad = users.valid_pin(new)
            if bad:
                raise StorageError(bad)
            u["pin"] = users.hash_pin(new)
            self._users.save(team)
            return True

    @api_method
    def list_users(self):
        return {"users": [users.public(u) for u in self._users.ensure_usernames()],
                "roles": [{"key": r["key"], "label": r["label"], "hint": r["hint"]} for r in users.all_roles()],
                "entities": [{"id": e["id"], "short": e.get("short") or e["id"]} for e in self._entities()]}

    @api_method
    def save_user(self, u, pin=""):
        """Add or change a user (Admin). A person who leaves is made inactive, never deleted: their name stays on old
        documents. At least one active Admin must remain."""
        with self._lock, self._users_lock():
            team = self._users.load()
            name = (u.get("name") or "").strip()
            if not name:
                raise StorageError("Enter the person's name.")
            roles = [r for r in (u.get("roles") or []) if r in users.ROLE_LABEL]
            apps = [a for a in (u.get("apps") or ["compass"]) if a in users.APPS] or ["compass"]
            if "compass" not in apps:
                roles = []                    # Atlas-only: Atlas roles are given in Atlas, against the same username
            elif not roles:
                raise StorageError("Assign at least one role.")
            if any(x["name"].strip().lower() == name.lower() and x["id"] != u.get("id") for x in team):
                raise StorageError(f"There is already a user called {name}.")
            cur = next((x for x in team if x["id"] == u.get("id")), None) if u.get("id") else None
            if pin or not cur:
                bad = users.valid_pin(pin)
                if bad:
                    raise StorageError(("Enter an initial PIN for the new user. " if not pin else "") + bad)
            if cur is None:
                cur = {"id": "u-" + uuid.uuid4().hex[:8], "created_at": now_iso(), "created_by": self._uname(), "pcs": []}
                team.append(cur)
            taken = {x.get("username") for x in team if x is not cur and x.get("username")}
            un = users.norm_username(u.get("username")) or cur.get("username") or users.username_for(name, taken)
            bad = users.valid_username(un)
            if bad:
                raise StorageError(bad)
            if un in taken:
                raise StorageError(f"The username {un} is already in use.")
            before_apps = users.apps_of(cur) if cur.get("username") else []
            cur.update({"apps": apps})
            cur.update({"username": un, "name": name, "initials": (u.get("initials") or "").strip().upper()[:3] or users.initials_of(name),
                        "email": (u.get("email") or "").strip(), "roles": roles,
                        "limit": max(0, float(u.get("limit") or 0)), "active": bool(u.get("active", True))})
            if pin:
                cur["pin"] = users.hash_pin(pin)
            if not any(x.get("active", True) and "admin" in (x.get("roles") or []) for x in team):
                raise StorageError("At least one active Admin must remain, to manage users.")
            if cur["id"] == self._me["id"] and "compass" not in apps:
                raise StorageError("You cannot remove your own access to Apex.")
            self._users.save(team)
            if before_apps and before_apps != apps:
                users.audit(self._store, self._me, "save_user", "users",
                            f"{name}: app access {'+'.join(before_apps)} -> {'+'.join(apps)}")
            if cur["id"] == self._me["id"]:
                self._set_me(cur)
            return users.public(cur)

    @api_method
    def reset_user_pin(self, uid, pin):
        return self._reset_pin(uid, pin)

    def _reset_pin(self, uid, pin):
        with self._lock, self._users_lock():
            team = self._users.load()
            u = next((x for x in team if x["id"] == uid), None)
            if not u:
                raise StorageError("No such user.")
            bad = users.valid_pin(pin)
            if bad:
                raise StorageError(bad)
            u["pin"] = users.hash_pin(pin)
            self._users.save(team)
            return users.public(u)

    @api_method
    def unlock_user(self, uid, pin=""):
        """v5.2.3 (decision #15): Admin's one click for a person locked out by incorrect PINs - the lockout is lifted on
        every PC (at its next sign-in attempt) and, if a new PIN is given, the PIN is reset too"""
        pin = str(pin or "")
        if pin:
            bad = users.valid_pin(pin)
            if bad:
                raise StorageError(bad)
        with self._lock, self._users_lock():
            team = self._users.load()
            u = next((x for x in team if x["id"] == uid), None)
            if not u:
                raise StorageError("No such user.")
            u["unlocked_at"] = time.time()
            u["unlocked_by"] = self._uname()
            if pin:
                u["pin"] = users.hash_pin(pin)
            self._users.save(team)
        self._throttle.good(users.norm_username(u.get("username")))
        users.audit(self._store, self._me, "user_unlocked", ref=u.get("username") or "", detail="new PIN set" if pin else "")
        return users.public(u)

    @api_method
    def forget_user_pc(self, uid, pc):
        with self._lock, self._users_lock():
            team = self._users.load()
            u = next((x for x in team if x["id"] == uid), None)
            if not u:
                raise StorageError("No such user.")
            u["pcs"] = [p for p in (u.get("pcs") or []) if p != pc]
            self._users.save(team)
            return users.public(u)

    @api_method
    def read_audit(self, since="", until="", uid=""):
        names = {u["id"]: u.get("name") for u in self._users.load()}
        rows = users.read_audit(self._store, since, until, uid)
        for r in rows:
            r["name"] = names.get(r.get("user"), r.get("name"))
        return rows

    @api_method
    def search_all(self, query, limit=12):
        """Ctrl+K: documents and parties whose number, party or subject contain every word typed. Only what the
        signed-in role may open is searched."""
        words = [w for w in (query or "").lower().split() if w]
        if not words:
            return []
        roles = self._me.get("roles") or []
        out = []
        def add(kind, label, rec, no, party, sub, extra=None):
            out.append({"kind": kind, "label": label, "id": rec.get("id"), "no": no or "", "party": party or "",
                        "sub": sub or "", "date": rec.get("date") or "", "status": rec.get("status") or "", **(extra or {})})
        self._store.notice_all()           # v4.2 (C4 G6): notice any change first ...
        rkey = tuple(sorted(roles))

        def rows(fn, fields, *a):          # ... then each list, with the words it is found by, is kept until something changes
            def build():
                r = fn(*a)
                return [(" ".join(str(x.get(f) or "") for f in fields).lower(), x)
                        for x in ((r["data"] if isinstance(r.get("data"), list) else (r.get("data") or {}).get("rows", [])) if r.get("ok") else [])]
            return [x for hay, x in self._gen_memo(("search", fn.__name__, a, rkey), build, lambda v: v) if all(w in hay for w in words)]
        if users.can(roles, "quote"):
            for r in rows(self.list_quotes, ("quote_no", "customer", "subject")):
                if r.get("latest"):
                    add("quote", "Quotation", r, r.get("quote_no"), r.get("customer"), r.get("subject"))
            for r in rows(self.list_leads, ("doc_no", "company", "contact", "requirement")):
                add("lead", "Lead", r, r.get("doc_no"), r.get("company"), r.get("requirement"), {"date": r.get("next_date") or "", "status": r.get("stage") or ""})
            for r in rows(self.list_tenders, ("doc_no", "nit_no", "title", "organisation")):
                add("tender", "Tender", r, r.get("doc_no") or r.get("nit_no"), r.get("organisation"), r.get("title"), {"date": r.get("bid_due") or ""})
        if users.can(roles, "so"):
            for r in rows(self.list_orders, ("doc_no", "customer", "cust_po_no", "subject")):
                add("order", "Sales Order", r, r.get("doc_no"), r.get("customer"), r.get("cust_po_no") and "Customer PO " + r["cust_po_no"])
            for r in rows(self.list_dcs, ("doc_no", "customer", "so_no", "vehicle_no")):
                add("delivery_challan", "Delivery Challan", r, r.get("doc_no") or "Draft", r.get("customer"), r.get("so_no") and "Order " + r["so_no"])
            for r in rows(self.list_mirs, ("doc_no", "customer", "so_no", "dc_no")):
                add("mir", "Material Inspection Request", r, r.get("doc_no") or "Draft", r.get("customer"), r.get("dc_no") and "Challan " + r["dc_no"])
        if users.can(roles, "po"):
            for r in rows(self.list_grns, ("doc_no", "vendor", "po_no", "vendor_dc_no")):
                add("goods_receipt", "Goods Received Note", r, r.get("doc_no") or "Draft", r.get("vendor"), r.get("po_no") and "PO " + r["po_no"])
        if users.can(roles, "vbill"):
            for r in rows(self.list_debit_notes, ("doc_no", "vendor", "bill_no", "inv_no")):
                add("vendor_debit_note", "Debit Note to Vendor", r, r.get("doc_no") or "Draft", r.get("vendor"), r.get("inv_no") and "Invoice " + r["inv_no"])
        if users.can(roles, "letter"):
            for r in rows(self.list_letters, ("doc_no", "subject", "to")):
                add("letter", "Letter", r, r.get("doc_no") or "Draft", r.get("to"), r.get("subject"))
        for kind, area, label in (("vendor_quote", "vq", "Vendor RFQ / Quote"), ("vendor_po", "po", "Vendor PO")):
            if users.can(roles, area):
                for r in rows(self.list_vendor_docs, ("doc_no", "vendor", "so_no"), kind):
                    add(kind, label, r, r.get("doc_no"), r.get("vendor"), r.get("so_no") and "For " + r["so_no"])
        for kind, area, label in (("proforma", "proforma", "Proforma"), ("invoice", "invoice", "Tax Invoice"), ("ra_bill", "invoice", "RA Bill"),
                                  ("credit_note", "cn", "Credit Note"), ("receipt", "receipt", "Payment")):
            if users.can(roles, area):
                for r in rows(self.list_bills, ("doc_no", "customer", "so_no", "ref"), kind):
                    add(kind, label, r, r.get("doc_no") or "Draft", r.get("customer"), r.get("so_no") and "Order " + r["so_no"])
        if users.can(roles, "vbill"):                 # v2.16 payables: our ref., the vendor's invoice number, vendor, PO
            for r in rows(self.list_vendor_bills, ("doc_no", "inv_no", "vendor", "po_no")):
                add("vendor_bill", "Vendor Bill", r, r.get("doc_no") or "Draft", r.get("vendor"), "Invoice " + (r.get("inv_no") or "") + (f" · PO {r['po_no']}" if r.get("po_no") else ""))
        if users.can(roles, "vpay"):
            for r in rows(self.list_vendor_payments, ("doc_no", "vendor", "ref", "against")):
                add("vendor_payment", "Payment to Vendor", r, r.get("doc_no") or "Draft", r.get("vendor"), r.get("ref"))
        if users.can(roles, "masters"):
            for kind, label in (("customer", "Customer"), ("vendor", "Vendor")):
                for r in rows(self.list_master, ("name", "gstin", "city"), kind):
                    add("m_" + kind, label, r, "", r.get("name"), r.get("gstin"))
        out.sort(key=lambda x: (not x["no"].lower().startswith(words[0]), x["date"]), reverse=False)
        out.sort(key=lambda x: x["date"], reverse=True)
        out.sort(key=lambda x: not any(x["no"].lower().startswith(w) for w in words))
        return out[:limit]

    # ------------------------------------------------------------------ roles, approvals, allowed moves (v2.14)
    @staticmethod
    def _module_on(name, need, args):
        """Refuses a step of a module that is disabled, whoever asks."""
        area = need[0] if isinstance(need, tuple) else ""
        label = modules.of_step(name, area(args) if callable(area) else area)
        if label:
            raise StorageError(modules.refusal(label))

    def _load_roles(self):
        try:
            users.set_custom_roles(self._store.read_setting("roles", []) or [])
            modules.set_off((self._store.read_setting("modules", {}) or {}).get("off"))
        except Exception as _e:
            log_error(_e)

    def _roles(self):
        return (self._me or {}).get("roles") or []

    def _appr(self):
        return {**approvals.DEFAULTS, **{k: v for k, v in self._app_settings().items() if k.startswith("appr_")}}

    def _pre_save(self, kind, d, old, extra=None):
        """E3: only allowed status moves; E5: work out whether the document needs approval."""
        if kind == "quote" and d.get("status") == "Expired":
            d["status"] = (old or {}).get("status") or "Sent"
        if old:
            msg = approvals.check_move(kind, q_status(old) if kind == "quote" else old.get("status"),
                                       d.get("status"), users.has(self._roles(), "reopen"))
            if msg:
                raise StorageError(msg)
        d["created_uid"] = (old or {}).get("created_uid") or ("" if old else self._me["id"])
        approvals.apply(kind, d, old, self._appr(), self._uname(), now_iso(), extra, self._me["id"])
        if kind == "quote" and d.get("status") in ("Sent", "Won") and (old or {}).get("status") != d.get("status") \
                and not approvals.is_clear(d):
            raise StorageError(approvals.blocked_msg("quote", d, f"mark it {d['status']}") + " Save it as Draft for now.")

    def _quote_costs(self, q, old):
        """Each line's cost (internal, never printed): kept from the last save for people who cannot see costs,
        otherwise as typed; empty costs come from the product list's last purchase rate."""
        see = users.has(self._roles(), "see_margins")
        prev = {}                                                # by product, in the order of the lines: the same product may stand twice at two costs
        for it in (old or {}).get("items") or []:
            prev.setdefault(masters.product_key(it), []).append(it.get("cost"))
        buy = {}
        try:
            for r in self.list_master("product")["data"]["rows"]:
                lb = r.get("last_buy") or {}
                if lb.get("rate"):
                    buy[r["key"]] = lb["rate"]
        except Exception as _e:
            log_error(_e)
        for it in q.get("items") or []:
            if it.get("type") == "section":
                continue
            k = masters.product_key(it)
            was = prev.get(k) or [""]
            cost = was.pop(0) if len(was) > 1 else was[0]
            if not see or "cost" not in it:
                it["cost"] = cost or ""
            if not str(it.get("cost") or "").strip() and buy.get(k):
                it["cost"], it["cost_src"] = str(buy[k]), "last purchase"

    def _strip_costs(self, d):
        if not users.has(self._roles(), "see_margins"):
            for it in d.get("items") or []:
                it.pop("cost", None)
                it.pop("cost_src", None)
            if d.get("approval"):
                d["approval"] = {**d["approval"], "reasons": [("Margin is below the minimum" if r.startswith("Margin") else
                                                               "Sold below cost on some lines" if r.startswith("Sold below") else r)
                                                              for r in d["approval"].get("reasons") or []]}
        return d

    APPROVE_AREA = {"quote": "quote", "order": "so", "vendor_po": "po", "credit_note": "cn", "vendor_bill": "vbill", "vendor_payment": "vpay"}

    def _can_approve(self, kind):
        return users.has(self._roles(), approvals.APPROVE_FUNC[kind]) and self.APPROVE_AREA[kind] not in modules.off_areas()

    DOC_GET = {"quote": ("q", None), "order": ("doc", "orders"), "vendor_po": ("doc", "purchase"), "credit_note": ("doc", "invoices"),
               "vendor_bill": ("doc", AP.BILL_FOLDER), "vendor_payment": ("doc", AP.PAY_FOLDER)}

    def _get_any(self, kind, did):
        if kind == "quote":
            return self._store.get_quote(did)
        return self._store.get_doc(self.DOC_GET[kind][1], did)

    def _put_any(self, kind, d):
        """Saved only if nobody changed it since it was read: what is approved is what was looked at."""
        if kind == "quote":
            return self._store.save_quote(d, d.get("version", 0), False)
        return self._store.save_doc(self.DOC_GET[kind][1], d, d.get("version", 0), False, approvals.LABEL[kind])

    def _is_mine(self, d, a):
        """Prepared or sent for approval by this person. Names can be alike or change, so the account counts; documents from before 0.4.2 have only names."""
        ids = {x for x in (d.get("created_uid"), a.get("requested_uid")) if x}
        old_names = {n for n, i in ((d.get("created_by"), d.get("created_uid")), (a.get("requested_by"), a.get("requested_uid"))) if n and not i}
        return self._me["id"] in ids or self._uname() in old_names

    def _status_kept(self, kind, d, disk, first, setter):
        """Saving never moves a document on: its status stays as it is on the main PC. When the screen asks for another status, the step made for it
        is taken after the save, with its own right and checks. Returns that status, or None."""
        from api.base import NEED
        cur = (disk or {}).get("status") or first
        want, d["status"] = d.get("status") or cur, cur
        if want == cur:
            return None
        area, level = NEED[setter]
        if not users.can(self._roles(), area([kind]) if callable(area) else area, level):
            raise StorageError(f"Your role can prepare this document, but not mark it {want}. Save it as {cur}, and request an authorised user to do so.")
        return want

    def _still_the_same(self, kind, d, disk, way):
        """A document that has gone out, or is finished, keeps its lines, prices, party and date. Its notes may still change."""
        if approvals.facts(kind, d) != approvals.facts(kind, disk):
            raise StorageError(f"This {approvals.LABEL[kind]} is {disk.get('status')}, so its lines, prices, party and date stay as they are. {way}")

    def _then(self, r):
        if not r["ok"]:
            raise StorageError("Saved, but its status did not change. " + r["error"])

    @api_method
    def approve_doc(self, kind, did, note=""):
        if kind not in approvals.APPROVE_FUNC:
            raise StorageError("This document does not take approval.")
        if not self._can_approve(kind):
            raise StorageError(f"Your role is not authorised to approve {approvals.LABEL[kind]}s. Ask Admin if you need this.")
        with self._store.lock(f"approve-{did}"):
            return self._approve(kind, did, note)

    def _approve(self, kind, did, note):
        d = self._get_any(kind, did)
        if not d:
            raise StorageError("Not found.")
        a = dict(d.get("approval") or {})
        if a.get("state") != "pending":
            raise StorageError("This document is not pending approval.")
        me = self._uname()
        asker = ((d.get("handoff") or {}).get("requested_by") or "").lower()
        if asker and asker == (self._me.get("username") or "").lower():
            raise StorageError("You raised this request in Atlas, so a second person must approve it in Apex.")
        own = self._is_mine(d, a)
        self_ok = False
        if own:
            others = [u for u in self._users.load() if u.get("active", True) and u.get("id") != self._me["id"] and
                      users.has(u.get("roles"), approvals.APPROVE_FUNC[kind])]
            if others:
                raise StorageError("You prepared this document, so a second person must approve it: " +
                                   ", ".join(u.get("name") for u in others[:4]) + ".")
            if not users.has(self._roles(), "system"):
                raise StorageError("You prepared this document and no other user can approve it. Ask Admin.")
            if len((note or "").strip()) < 5:
                raise StorageError("You are approving your own document as no other approver is available: enter the reason.")
            self_ok = True
        d["approval"] = {**a, "state": "approved", "by": me, "at": now_iso(), "note": (note or "").strip(),
                         "by_uid": self._me["id"],
                         "self": self_ok, "fp": approvals.fingerprint(kind, d)}
        hist = list(d.get("approval_log") or [])
        hist.append({"action": "self-approved" if self_ok else "approved", "by": me, "at": now_iso(), "note": (note or "").strip(),
                     "reasons": a.get("reasons") or []})
        d["approval_log"] = hist[-30:]
        users.audit(self._store, self._me, "approve_doc", kind, d.get("doc_no") or d.get("quote_no") or did)
        return self._strip_costs(self._put_any(kind, d))

    @api_method
    def reject_doc(self, kind, did, note=""):
        if kind not in approvals.APPROVE_FUNC or not self._can_approve(kind):
            raise StorageError("Your role is not authorised to approve or reject this document.")
        if len((note or "").strip()) < 3:
            raise StorageError("Enter why it is not approved, so it can be changed.")
        with self._store.lock(f"approve-{did}"):
            return self._reject(kind, did, note)

    def _reject(self, kind, did, note):
        d = self._get_any(kind, did)
        if not d:
            raise StorageError("Not found.")
        a = dict(d.get("approval") or {})
        if a.get("state") != "pending":
            raise StorageError("This document is not pending approval.")
        d["approval"] = {**a, "state": "rejected", "by": self._uname(), "at": now_iso(), "note": note.strip(),
                         "fp": approvals.fingerprint(kind, d)}
        hist = list(d.get("approval_log") or [])
        hist.append({"action": "not approved", "by": self._uname(), "at": now_iso(), "note": note.strip()})
        d["approval_log"] = hist[-30:]
        users.audit(self._store, self._me, "reject_doc", kind, d.get("doc_no") or d.get("quote_no") or did)
        return self._strip_costs(self._put_any(kind, d))

    @api_method
    def approvals_pending(self):
        """Documents pending approval: the ones I can approve, and the ones I am waiting on."""
        out = []
        team = self._users.load()
        data = [("quote", q) for q in self._store.load_all_quotes()[0]] + \
               [("order", o) for o in self._store.load_docs("orders", None)[0]] + \
               [("vendor_po", p) for p in self._store.load_docs("purchase", None)[0] if p.get("kind") == "vendor_po"] + \
               [("credit_note", c) for c in self._all_bills() if c.get("kind") == "credit_note"] + \
               [("vendor_bill", b) for b in self._all_vbills()] + [("vendor_payment", p) for p in self._all_vpays()]
        for k, d in data:
            a = d.get("approval") or {}
            if a.get("state") not in ("pending", "rejected") or d.get("status") in ("Cancelled", "Revised") or self.APPROVE_AREA[k] in modules.off_areas():
                continue
            mine = self._is_mine(d, a)
            if not (self._can_approve(k) or mine):
                continue
            others = [u for u in team if u.get("active", True) and u.get("id") != self._me["id"] and users.has(u.get("roles"), approvals.APPROVE_FUNC[k])]
            can_ap = self._can_approve(k) and a["state"] == "pending" and (not mine or (not others and users.has(self._roles(), "system")))
            out.append({"kind": k, "id": d["id"], "doc_no": d.get("doc_no") or d.get("quote_no") or "(draft)",
                        "party": ((d.get("customer") or d.get("vendor") or {}).get("name")) or "",
                        "value": str(d.get("amount") or "0") if k == "vendor_payment" else str((d.get("totals") or {}).get("taxable") or "0"), "state": a["state"],
                        "reasons": self._strip_costs({"approval": a})["approval"]["reasons"] if not users.has(self._roles(), "see_margins") else a.get("reasons"),
                        "requested_by": a.get("requested_by") or d.get("created_by") or "", "requested_at": a.get("requested_at") or "",
                        "by": a.get("by") or "", "note": a.get("note") or "",
                        "can_approve": can_ap, "self_approve": bool(mine and can_ap), "mine": mine,
                        "approvers": [u.get("name") for u in others][:4]})
        boss = users.has(self._roles(), "approve_cancel")
        for d in self._all_bills() if "invoice" not in modules.off_areas() else []:
            r = self._cancel_ask(d)
            mine = r.get("uid") == self._me["id"]
            if r.get("state") not in ("pending", "rejected") or not (boss or mine):
                continue
            out.append({"kind": d["kind"], "id": d["id"], "doc_no": d.get("doc_no") or "", "party": (d.get("customer") or {}).get("name") or "", "cancel": True,
                        "value": str((d.get("totals") or {}).get("taxable") or "0"), "state": r["state"], "reasons": [f"Cancel this {'RA bill' if d['kind'] == 'ra_bill' else 'tax invoice'}: {r.get('reason')}"],
                        "requested_by": r.get("by") or "", "requested_at": r.get("at") or "", "by": r.get("returned_by") or "", "note": r.get("note") or "",
                        "can_approve": boss and not mine and r["state"] == "pending", "self_approve": False, "mine": mine,
                        "approvers": [u.get("name") for u in team if u.get("active", True) and u.get("id") != self._me["id"] and users.has(u.get("roles"), "approve_cancel")][:4]})
        out.sort(key=lambda r: r["requested_at"], reverse=True)
        return out

    @api_method
    def allowed_moves(self, kind, status):
        return approvals.allowed_moves(kind, status, users.has(self._roles(), "reopen"))

    @api_method
    def list_roles(self):
        return {"roles": users.all_roles(), "areas": [{"key": a, "label": users.AREA_LABEL[a]} for a in users.DOC_AREAS],
                "levels": [{"key": k, "label": v} for k, v in users.LEVEL_LABEL.items()],
                "funcs": [{"key": k, "label": l, "hint": h} for k, l, h in users.FUNCS],
                "reports": [{"key": k, "label": l} for k, l, _ in reports.REPORTS],
                "in_use": {r["key"]: sum(1 for u in self._users.load() if r["key"] in (u.get("roles") or []))
                           for r in users.all_roles()}}

    @api_method
    def save_role(self, role):
        role = {k: v if isinstance(v, (dict, list)) else str(v or "") for k, v in role.items()}
        role.update({k: "" for k in ("key", "label", "hint") if not isinstance(role.get(k), str)}, perms=role.get("perms") if isinstance(role.get("perms"), dict) else {})
        for k in ("funcs", "reports"):
            role[k] = [x for x in role[k] if isinstance(x, str)] if isinstance(role.get(k), list) else []
        key = re.sub(r"[^a-z0-9_]", "", (role.get("key") or "").lower()) or \
            "r_" + re.sub(r"[^a-z0-9]+", "_", (role.get("label") or "").lower()).strip("_")[:24]
        if key in users.BUILTIN:
            raise StorageError("Built-in roles cannot be changed. Duplicate it to make your own.")
        if not (role.get("label") or "").strip():
            raise StorageError("Enter a role name.")
        rows = [r for r in (self._store.read_setting("roles", []) or []) if r.get("key") != key]
        if any((r.get("label") or "").strip().lower() == role["label"].strip().lower() for r in rows) or \
                any(v["label"].lower() == role["label"].strip().lower() for v in users.BUILTIN.values()):
            raise StorageError(f"There is already a role called {role['label'].strip()}.")
        rec = {"key": key, "label": role["label"].strip()[:40], "hint": (role.get("hint") or "").strip()[:160],
               "perms": {a: l for a, l in (role.get("perms") or {}).items() if a in users.DOC_AREAS and l in users.LEVEL and l},
               "funcs": [f for f in role.get("funcs") or [] if f in users.FUNC_KEYS],
               "reports": [r for r in role.get("reports") or [] if r in reports.REPORT_LABEL],
               "updated_by": self._uname(), "updated_at": now_iso()}
        rows.append(rec)
        self._store.write_setting("roles", rows)
        self._load_roles()
        users.audit(self._store, self._me, "save_role", "users", rec["label"])
        return {"role": rec, "conflicts": users.sod_conflicts([key])}

    @api_method
    def delete_role(self, key):
        if key in users.BUILTIN:
            raise StorageError("Built-in roles cannot be deleted.")
        n = sum(1 for u in self._users.load() if key in (u.get("roles") or []))
        if n:
            raise StorageError(f"{n} people have this role. Assign them another role first.")
        rows = [r for r in (self._store.read_setting("roles", []) or []) if r.get("key") != key]
        self._store.write_setting("roles", rows)
        self._load_roles()
        return True

    # ------------------------------------------------------------------ ERP / process principles (v2.13)
    def _link_master(self, d, key, is_draft):
        """E1: point the document at its customer / vendor record; a draft takes changed details from it."""
        try:
            kind = "vendor" if key == "vendor" else "customer"
            recs = self._store.load_docs(masters.KINDS[kind]["folder"], None)[0]
            ch = insight.link_party(d, key, recs, is_draft)
            if ch:
                d["_master_refreshed"] = ch
        except Exception as _e:           # never stop a document opening over this
            log_error(_e)

    def _handoff_or_fail(self, o, stage):
        miss = insight.handoff(o, stage)
        if miss:
            who = "Purchase" if stage == "purchase" else "Billing"
            raise StorageError(f"Before {who} can work from sales order {o.get('doc_no') or ''}, it needs " +
                               ", ".join(miss) + ". Open the order, fill these in and save.")

    @api_method
    def order_handoff(self, oid):
        o = self._store.get_doc("orders", oid) or {}
        return {"purchase": insight.handoff(o, "purchase"), "billing": insight.handoff(o, "billing")}

    @api_method
    def doc_lineage(self, kind, did):
        # v5.2.5: only the linked documents this person may open (a vendor PO's amount is not for everyone who sees the order)
        area = {"quote": "quote", "order": "so", "vendor_quote": "vq", "vendor_po": "po", "proforma": "proforma", "invoice": "invoice",
                "ra_bill": "invoice", "credit_note": "cn", "receipt": "receipt", "vendor_bill": "vbill", "vendor_payment": "vpay"}
        res = insight.lineage(self._report_data(), kind, did)
        res["nodes"] = [n for n in res["nodes"] if n["kind"] in area and users.can(self._roles(), area[n["kind"]])]
        return res

    @api_method
    def exceptions_now(self):
        res = insight.exceptions(self._report_data(), self._app_settings())
        roles = self._me.get("roles") or []
        keep = set()
        if users.has(roles, "see_margins"):
            keep.add("margin")
        if users.can(roles, "invoice"):
            keep |= {"overdue", "tally"}
        if users.can(roles, "so"):
            keep.add("unbilled")
        if users.can(roles, "vbill"):
            keep.add("ap_overdue")
        keep.add("handoff")
        areas = {"variation": "quote", "bill": "invoice", "material": "po"}
        res["rows"] = [r for r in res["rows"] if r["type"] in keep and
                       (r["type"] != "handoff" or users.has(roles, "system") or users.can(roles, areas.get(r.get("ho_type")), "E"))]
        res["counts"] = {}
        for r in res["rows"]:
            res["counts"][r["type"]] = res["counts"].get(r["type"], 0) + 1
        res["counts"] = {t: n for t, n in res["counts"].items() if t in keep}
        a = self._app_settings()
        names = {u["id"]: u.get("name") for u in self._users.load()}
        first_admin = next((u.get("name") for u in self._users.load() if "admin" in (u.get("roles") or [])), "")
        res["owners"] = {"o2c": names.get(a.get("owner_o2c")) or first_admin, "p2p": names.get(a.get("owner_p2p")) or first_admin}
        return res

    @api_method
    def analytics(self, fy="", entity=""):
        from core import analytics as AN
        res = AN.build(self._report_data(), fy or None, entity or "")
        roles = self._roles()
        if not users.can(roles, "quote"):
            res.pop("sales")
        if not users.can(roles, "invoice"):
            res.pop("collections")
        if not (users.can(roles, "po") and users.has(roles, "see_margins")):
            res.pop("procurement")
        elif not users.can(roles, "vbill"):
            pr = res["procurement"]
            pr["kpis"] = [k for k in pr["kpis"] if k["key"] != "to_pay"]
            pr.pop("ap_ageing", None)
            pr.pop("ap_top", None)
        return res

    @api_method
    def p2p_overview(self):
        res, r = insight.p2p(self._report_data()), self._roles()
        need = {"to_buy": ("so",), "quotes": ("so", "vq"), "to_pay": ("vbill",)}      # the other steps are purchase orders
        res["stages"] = [s for s in res["stages"] if all(users.can(r, a) for a in need.get(s["key"], ()))]
        return res

    @api_method
    def measures(self):
        res, r = insight.measures(self._report_data()), self._roles()
        need = {"q2o": ("quote", "so"), "conv": ("quote",), "o2b": ("so", "invoice")}              # the others are about bills
        res["rows"] = [x for x in res["rows"] if all(users.can(r, a) for a in need.get(x["key"], ("invoice", "receipt") if x["key"] in ("dso", "b2p") else ("invoice",)))]
        return res

    @api_method
    def status_glossary(self):
        return [{"status": s, "means": m} for s, m in insight.GLOSSARY]

    # ------------------------------------------------------------------ "being edited by" (v2.11)
    # A document open for editing is marked in _System/locks; the mark is refreshed every minute while it stays open and
    # counts as stale after 10 minutes (Apex closed without saying goodbye). Someone else opening it gets it read-only.
    LOCK_STALE = 600

    def _lock_path(self, kind, did):
        safe = ".".join(re.sub(r"[^A-Za-z0-9_-]", "", str(x))[:60] for x in (kind, did))      # a dot is in neither, so two papers never share a mark
        return os.path.join(os.path.dirname(self._store.p("settings")), "locks", safe + ".json")

    def _read_lock(self, p):
        try:
            with open(p, encoding="utf-8") as f:
                L = json.load(f)
            age = time.time() - float(L.get("beat") or 0)
            return L if age < self.LOCK_STALE else None
        except (OSError, ValueError):
            return None

    @api_method
    def open_lock(self, kind, did):
        """Take the edit mark for this document, unless someone else holds a fresh one (then say who)."""
        if not did:
            return {"mine": True}
        p = self._lock_path(kind, did)
        with self._store.lock("mark-" + os.path.basename(p)):          # looked at and taken in one go
            return self._open_lock(p, kind, did)

    def _open_lock(self, p, kind, did):
        L = self._read_lock(p)
        me = {"uid": self._me["id"], "name": self._me.get("name", ""), "pc": users.pc_id()}
        if L and (L.get("uid") != me["uid"] or L.get("pc") != me["pc"]):
            same = L.get("uid") == me["uid"]
            return {"mine": False, "by": "you on another PC (" + L.get("pc", "") + ")" if same else L.get("name", "someone"),
                    "since": L.get("since", ""), "pc": L.get("pc", "")}
        os.makedirs(os.path.dirname(p), exist_ok=True)
        rec = {**me, "kind": kind, "id": did, "since": (L or {}).get("since") or now_iso(), "beat": time.time()}
        tmp = p + f".{uuid.uuid4().hex[:6]}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(rec, f)
        os.replace(tmp, p)
        return {"mine": True}

    @api_method
    def release_lock(self, kind, did):
        p = self._lock_path(kind, did)
        with self._store.lock("mark-" + os.path.basename(p)):
            return self._release_lock(p)

    def _release_lock(self, p):
        L = self._read_lock(p)
        if L and L.get("uid") == self._me["id"] and L.get("pc") == users.pc_id():
            try:
                os.remove(p)
            except OSError as _ex:
                logging.getLogger("compass." + __name__).debug("api/session.py release_lock: %s", _ex)
        return True
