"""
HSN / SAC suggestions.

Order of preference for each item:
  1. History  - the same item (same make+model, or same description) in an earlier saved quotation.
  2. Master   - keyword rules from Catalogue > HSN Rules (pre-loaded with common ELV / IT / electrical codes,
                editable by the team; stored on the main PC so everyone uses the same list).
Suggestions only fill BLANK HSN cells and are highlighted for review. GST % is never changed.

The built-in codes are 6-digit HS sub-headings commonly used for these goods / services in India.
They are a starting point: the team should confirm codes with the accountant / supplier invoices and
correct them in the HSN Rules - corrections then apply to everyone.
"""
import re

# (keywords, hsn, label) - keyword match is case-insensitive on description + make + model.
# More specific (longer) keywords win over generic ones.
DEFAULT_RULES = [
    # --- CCTV / security
    ("ip camera, cctv camera, dome camera, bullet camera, ptz camera, ptz, network camera, fisheye camera, anpr camera", "852589", "Television / CCTV cameras"),
    ("nvr, network video recorder, dvr, digital video recorder, video recorder", "852190", "Video recording apparatus (NVR/DVR)"),
    ("video management software, vms license, vms software, software license, licence", "997331", "Software licence (SAC)"),
    ("access control, biometric, card reader, rfid reader, door controller", "847190", "Access-control readers / controllers"),
    ("electromagnetic lock, em lock, maglock, drop bolt", "850590", "Electromagnetic locks"),
    ("boom barrier, flap barrier, turnstile", "847989", "Barriers / turnstiles"),
    ("video door phone, intercom, epabx, ip phone, telephone", "851718", "Telephone / intercom sets"),
    # --- networking
    ("network switch, poe switch, managed switch, unmanaged switch, l2 switch, l3 switch, core switch, switch 24 port, "
     "switch 48 port, router, firewall, access point, wifi, wi-fi, media converter, wireless controller, sfp, transceiver", "851762",
     "Network switching / routing apparatus"),
    ("cat6 cable, cat 6 cable, cat6a, cat5e, utp cable, ftp cable, lan cable, data cable, cat-6", "854449", "Data cable (copper)"),
    ("patch cord, patch cable, line cord", "854442", "Cable with connectors (patch cords)"),
    ("optical fibre cable, optical fiber cable, ofc, fibre cable, fiber cable, armoured fibre", "854470", "Optical fibre cable"),
    ("fibre patch cord, fiber patch cord, pigtail, lc-lc, sc-sc", "854470", "Fibre patch cords / pigtails"),
    ("patch panel, i/o, information outlet, keystone, faceplate, face plate, jack, rj45, connector, liu, splice tray", "853669",
     "Plugs, sockets, patch panels, connectors"),
    ("network rack, server rack, rack 42u, rack 9u, wall mount rack, floor standing rack, rack", "940320", "Metal racks / cabinets"),
    ("cable manager, cable organiser", "392690", "Plastic cable managers"),
    # --- computing / storage / display
    ("server, workstation, desktop, computer, desktop pc, mini pc, all-in-one pc", "847150", "Computers / servers"),
    ("laptop, notebook", "847130", "Laptops"),
    ("hard disk, hdd, surveillance hdd, ssd", "847170", "Storage units (HDD/SSD)"),
    ("monitor, lcd monitor, led monitor", "852852", "Monitors"),
    ("video wall, led tv, television, display panel, interactive panel, interactive flat panel, ifp, smart board", "852872", "Display panels / TVs"),
    ("projector", "852862", "Projectors"),
    ("projection screen, motorised screen", "901090", "Projection screens"),
    ("printer", "844332", "Printers"),
    # --- AV / PA
    ("microphone, gooseneck, wireless mic, conference mic, delegate unit, chairman unit", "851810", "Microphones / delegate units"),
    ("speaker, loudspeaker, ceiling speaker, column speaker, horn speaker, soundbar", "851822", "Loudspeakers"),
    ("amplifier, mixer amplifier, power amplifier, dsp", "851840", "Amplifiers / audio processors"),
    ("headphone, headset", "851830", "Headphones"),
    ("vc camera, video conferencing camera, conference camera", "852589", "VC cameras"),
    ("video conferencing, vc codec, codec", "851762", "VC codecs"),
    ("hdmi extender, hdbaset, matrix switcher, presentation switcher, scaler, video switcher", "854370", "AV signal switching / extenders"),
    ("hdmi cable", "854442", "HDMI cables with connectors"),
    # --- fire / BMS / electrical
    ("fire alarm panel, fire alarm control panel, smoke detector, heat detector, multi sensor detector, multisensor, detector, "
     "manual call point, mcp, hooter, sounder, strobe, response indicator, fire alarm, repeater panel, monitor module, control module, "
     "isolator module", "853110", "Fire / burglar alarm apparatus"),
    ("public address, pa system, voice evacuation", "851850", "Sound amplifier sets (PA)"),
    ("ddc controller, ddc, bms controller, controller, plc", "903289", "Automatic control instruments (DDC/BMS)"),
    ("temperature sensor, humidity sensor, pressure sensor, co2 sensor, sensor", "902580", "Measuring sensors"),
    ("actuator, damper actuator", "850131", "Small motors / actuators"),
    ("valve, control valve, motorised valve", "848180", "Valves"),
    ("energy meter, power meter, meter", "902830", "Electricity meters"),
    ("ups", "850440", "UPS / static converters"),
    ("battery, batteries, smf battery", "850720", "Lead-acid batteries"),
    ("power cable, armoured cable, lt cable, xlpe cable, fr cable, frls cable, flexible cable, wire, cable", "854449",
     "Electric cables / wires (<=1000 V)"),
    ("mcb, rccb, elcb, mccb", "853620", "Circuit breakers"),
    ("distribution board, panel board, ldb, mdb, spdb", "853710", "Distribution boards"),
    ("pvc conduit, conduit pipe, pvc pipe, flexible conduit, casing capping", "391723", "Plastic conduits"),
    ("gi conduit, ms conduit, gi pipe", "730630", "Steel conduits / pipes"),
    ("cable tray, raceway, perforated tray, ladder tray", "730890", "Steel cable trays / raceways"),
    ("junction box, back box, metal box", "732690", "Metal boxes"),
    # --- services (SAC)
    ("installation, commissioning, testing and commissioning, i&c, laying, termination, erection, configuration, programming, "
     "integration", "998739", "Installation services (SAC) - check: works contract on a building may be 9954"),
    ("amc, annual maintenance, maintenance, repair, service charges, support", "998719", "Maintenance & repair services (SAC)"),
    ("design, consultancy, consulting, survey, site survey", "998331", "Technical consultancy / design (SAC)"),
    ("training", "999293", "Training services (SAC)"),
    ("transportation, freight, transport, loading, unloading", "996511", "Goods transport (SAC)"),
    ("civil work, civil works, core cutting, chasing, painting, works contract", "995469", "Construction / works contract (SAC)"),
]


def default_master():
    return [{"keywords": k, "hsn": h, "label": l} for k, h, l in DEFAULT_RULES]


def _norm(s):
    s = (s or "").lower()
    s = re.sub(r"[^a-z0-9/&.+-]+", " ", s)
    return " ".join(s.split())


def _desc_key(desc):
    """Normalised key for history matching: first meaningful line of the description, first 80 chars."""
    lines = [ln.strip() for ln in (desc or "").split("\n") if ln.strip()]
    skip = re.compile(r"^(makes?\s*[-:]|tower|block|floor|zone)", re.I)
    main = next((ln for ln in lines if not skip.match(ln)), lines[0] if lines else "")
    return _norm(main)[:80]


def _real_model(it):
    """A model that names one product. "NA", "-", "Standard" or "As approved" would give every such line the same HSN code."""
    m = _norm(it.get("model"))
    return len(re.sub(r"[^a-z0-9]", "", m)) >= 3 and m not in ("n/a", "standard", "std", "custom", "generic", "equivalent", "as approved", "approved make", "reputed", "any", "tbd", "nil", "none", "various", "local")


def build_history(quotes):
    """Index HSN codes used in saved quotations: by make+model, and by description key."""
    by_model, by_desc = {}, {}
    for q in sorted(quotes, key=lambda x: x.get("updated_at") or ""):
        for it in q.get("items") or []:
            h = (it.get("hsn") or "").strip()
            if it.get("type") == "section" or not h or it.get("hsn_suggested"):
                continue
            mm = _norm(f"{it.get('make', '')} {it.get('model', '')}")
            if _real_model(it):
                by_model[mm] = h
            k = _desc_key(it.get("desc"))
            if len(k) >= 6:
                by_desc[k] = h
    return by_model, by_desc


_AMBIGUOUS = {"db", "pc"}


def _compile(master):
    rules = []
    for r in master:
        for kw in str(r.get("keywords") or "").split(","):
            kw = kw.strip().lower()
            if kw in _AMBIGUOUS:          # old defaults: "db" matched "90 dB", "pc" matched "10 pc" (pieces)
                continue
            if kw:
                pat = re.compile(r"(?<![a-z0-9])" + re.escape(kw).replace(r"\ ", r"\s+") + r"(?![a-z0-9])")
                rules.append((len(kw), pat, r.get("hsn", "").strip(), r.get("label", ""), kw))
    rules.sort(key=lambda x: -x[0])     # longest keyword first = most specific
    return rules


def suggest(items, master, history, only_blank=True):
    """Return [{index, hsn, source, reason}] for items that should get a code."""
    by_model, by_desc = history
    rules = _compile(master)
    out = []
    for i, it in enumerate(items):
        if it.get("type") == "section":
            continue
        if only_blank and (it.get("hsn") or "").strip():
            continue
        if _real_model(it):
            mm = _norm(f"{it.get('make', '')} {it.get('model', '')}")
            if mm in by_model:
                out.append({"index": i, "hsn": by_model[mm], "source": "history",
                            "reason": "Same make/model in an earlier quotation"})
                continue
        k = _desc_key(it.get("desc"))
        if k in by_desc:
            out.append({"index": i, "hsn": by_desc[k], "source": "history",
                        "reason": "Same item in an earlier quotation"})
            continue
        lines = [ln for ln in (it.get("desc") or "").split("\n") if ln.strip()]
        skip = re.compile(r"^\s*(makes?\s*[-:]|tower|block|floor|zone)", re.I)
        main = [ln for ln in lines if not skip.match(ln)]
        tiers = [_norm(main[0] if main else ""),                       # item name line
                 _norm(" ".join(main[:3]) + f" {it.get('make', '')} {it.get('model', '')}"),
                 _norm(" ".join(lines) + f" {it.get('make', '')} {it.get('model', '')}")]
        hit = None
        for text in tiers:
            goods = [(h, label, kw) for _, pat, h, label, kw in rules if h and not h.startswith("99") and pat.search(text)]
            if goods:             # a product named in the text wins over 'installation' wording
                hit = goods[0]
                break
            services = [(h, label, kw) for _, pat, h, label, kw in rules if h and h.startswith("99") and pat.search(text)]
            if services and text is tiers[0]:
                hit = services[0]
                break
        if not hit:
            services = [(h, label, kw) for _, pat, h, label, kw in rules if h and h.startswith("99") and pat.search(tiers[2])]
            hit = services[0] if services else None
        if hit:
            out.append({"index": i, "hsn": hit[0], "source": "master",
                        "reason": f"Keyword '{hit[2]}' -> {hit[1]}"})
    return out
