# ---------------------------------------------------------------- v6.0: SAFE START (the outside review, 13 Dec 2026)
NSED = f"{SAI}/data/aifade_nse"                            # NSE's daily files (money_paper's band lists, REG_IND)
REG_KEYS = (("gsm", "GSM"), ("long_term_additional", "long-term ASM"), ("short_term_additional", "short-term ASM"),
            ("esm", "ESM"), ("insolvency", "insolvency"))
WATCH = {}
SPECIAL = {"2024-01-20": "a Saturday special session", "2024-03-02": "a Saturday special session",
           "2024-05-18": "a Saturday special session", "2024-11-01": "the Muhurat session",
           "2025-02-01": "the Budget-day Saturday session", "2025-10-21": "the Muhurat session",
           "2026-02-01": "the Budget-day Sunday session", "2026-11-08": "the Muhurat session"}
TRACKF = f"{OUT}/money_track.csv"
TCOLS = ["date", "mode", "leg", "stock", "pot", "rank", "forecast", "gap906", "px906", "limit", "qty", "size_rs",
         "open915", "status", "entry", "fill_vs_open_pct", "stop_trigger", "target", "exit_reason", "exit_px",
         "exit_time", "exit_vs_plan_pct", "gross_rs", "charges_rs", "net_rs", "net_pct", "notes"]


def on_off(c, key, default="on"):
    """v6.0: a setting that is "on" or "off" -> True if on"""
    return str(c.get(key, default) or default).strip().lower() == "on"


def mn_dual(c):
    """v6.0: both exit orders at the exchange ("money_dual": "on", the default; off = the v5.9 swap at +1%)"""
    return on_off(c, "money_dual")


def mn_daystop(c):
    """v6.0: the money-mode day stop in % of the morning's money (money_daystop_pct, 4; 0 / 'off' = none)"""
    v = c.get("money_daystop_pct")
    return 0.0 if str(v).strip().lower() in ("off", "none", "") else min(max(fnum(v) or 0.0, 0.0), 50.0)


def mn_min_leg(c):
    """v6.0: the smallest leg in rupees (money_min_leg, Rs10,000): a pot too small for 2 such legs trades 1"""
    v = c.get("money_min_leg")
    return 0.0 if str(v).strip().lower() in ("off", "none", "") else max(fnum(v) or 0.0, 0.0)


def f2(v, n=2):
    x = fnum(v)
    return "" if x is None else f"{round(x, n) + 0.0:.{n}f}"


def skip_txt(notes):
    """v6.0: 'AAA (NSE watch list), BBB (price band)' - the stocks passed over at 9:06 with a short why"""
    out = []
    for t in notes:
        low = str(t).lower()
        why = ("NSE watch list" if "watch list" in low else "Angel One caution list" if "blocked by angel" in low else
               "price band" if "price limit" in low else "under Rs20" if "cheap" in low else
               "price check" if "pre-open price" in low else "not in Angel One's list" if "not in angel" in low else
               "no price" if "no 9:06 price" in low else "no money left" if "money" in low else "")
        out.append(str(t).split(":")[0].split(" ")[0] + (f" ({why})" if why else ""))
    return ", ".join(out)


# ---- NSE's watch lists (the review: skip stocks on them)
def reg_fetch(ds):
    """v6.0: NSE's REG_IND file of day ds (the stocks on its watch lists) -> data/aifade_nse/reg_<yyyymmdd>.csv.gz ->
    'have' | 'saved' | why not (never stops the run; about 15 s at most)"""
    f = f"{NSED}/reg_{ds.replace('-', '')}.csv.gz"
    if os.path.exists(f):
        return "have"
    try:
        import requests
        d = datetime.strptime(ds, "%Y-%m-%d")
        r = requests.get(f"https://nsearchives.nseindia.com/content/cm/REG_IND{d:%d%m%y}.csv",
                         headers={"User-Agent": "Mozilla/5.0", "Accept": "text/csv,*/*"}, timeout=(5, 10))
        if r.status_code == 200 and "symbol" in r.text[:800].lower() and r.text.count("\n") > 100:
            os.makedirs(NSED, exist_ok=True)
            with gzip.open(f + ".tmp", "wt") as fh:
                fh.write(r.text)
            os.replace(f + ".tmp", f)
            return "saved"
        return f"not served ({r.status_code})"
    except Exception as e:
        return f"not downloaded ({type(e).__name__})"


def watch_list(ds, fetch=True):
    """v6.0: NSE's watch lists (GSM, long / short-term ASM, ESM, insolvency) -> ({stock: 'ESM 1, ...'}, the file's day
    'yyyymmdd' or None): the day's REG_IND file (downloaded first), else the newest one at most 7 days old"""
    if ds in WATCH:
        return WATCH[ds]
    import glob
    got = reg_fetch(ds) if fetch else "not fetched"
    key = ds.replace("-", "")
    fs = sorted(f for f in glob.glob(f"{NSED}/reg_*.csv.gz") if os.path.basename(f)[4:12] <= key)
    out, day = {}, None
    if fs and (datetime.strptime(ds, "%Y-%m-%d") - datetime.strptime(os.path.basename(fs[-1])[4:12], "%Y%m%d")).days <= 7:
        try:
            with gzip.open(fs[-1], "rt", newline="", errors="replace") as fh:
                rows = list(csv.DictReader(fh))
            cols = {k: nm for k in (rows[0].keys() if rows else []) for kk, nm in REG_KEYS
                    if str(k or "").strip().lower().startswith(kk)}
            for r in rows:
                fl = [f"{nm} {str(r.get(k) or '').strip()}" for k, nm in cols.items()
                      if str(r.get(k) or "100").strip() not in ("100", "")]
                sym = str(r.get("Symbol") or "").strip()
                if fl and sym:
                    out[sym] = ", ".join(fl)
            day = os.path.basename(fs[-1])[4:12]
        except Exception as e:
            out, day = {}, None
            log(f"  NSE watch list file {os.path.basename(fs[-1])}: {type(e).__name__}: {str(e)[:80]}")
    log(f"  NSE watch list: today's file {got}; " + (f"using the file of {day} - {len(out)} stocks on it" if day else
                                                    "no file within 7 days - not checked today"))
    WATCH[ds] = (out, day)
    return WATCH[ds]


# ---- special sessions (the review: skip the morning after any of them)
def prev_trading(ds):
    """v6.0: the weekday before ds that is not an NSE holiday (HOLIDAYS)"""
    d = datetime.strptime(ds, "%Y-%m-%d").date() - timedelta(days=1)
    while d.weekday() >= 5 or f"{d:%Y-%m-%d}" in HOLIDAYS:
        d -= timedelta(days=1)
    return f"{d:%Y-%m-%d}"


def special_days(ds, kite=None, back=10):
    """v6.0: {date: what} - the special sessions in the `back` days before ds: NSE's known ones (SPECIAL), the
    money_special_days setting, and from Kite's NIFTY 50 5-minute candles any session on a weekend or an NSE holiday,
    or a weekday session that began at 10:00 or later or ended before 14:00 (e.g. Muhurat)"""
    c = cfg()
    lo = f"{datetime.strptime(ds, '%Y-%m-%d') - timedelta(days=back):%Y-%m-%d}"
    out = {d: w for d, w in SPECIAL.items() if lo <= d < ds}
    for d in c.get("money_special_days") or []:
        if lo <= str(d) < ds:
            out[str(d)] = "a special session (money_special_days)"
    if kite is not None:
        try:
            d1 = datetime.strptime(ds, "%Y-%m-%d")
            rows = kite.historical_data(256265, d1 - timedelta(days=back), d1 - timedelta(seconds=1), "5minute") or []
            by = {}
            for r in rows:
                t = r.get("date")
                if isinstance(t, str):
                    t = datetime.fromisoformat(t)
                if t is not None:
                    by.setdefault(f"{t:%Y-%m-%d}", []).append(t)
            for d, ts in by.items():
                if d >= ds:
                    continue
                a, b = min(ts), max(ts)
                wk = datetime.strptime(d, "%Y-%m-%d").weekday()
                when = f"{a:%H:%M}-{b + timedelta(minutes=5):%H:%M}"
                if wk >= 5 or d in HOLIDAYS:
                    out[d] = f"a session on a {'weekend' if wk >= 5 else 'holiday'} ({when})"
                elif (a.hour, a.minute) >= (10, 0) or (b.hour, b.minute) < (14, 0):
                    out[d] = f"a short session ({when})"
        except Exception as e:
            log(f"  special sessions from Kite: {type(e).__name__}: {str(e)[:80]} - the known dates only")
    return out


def special_skip(c, ds, kite=None):
    """v6.0: '' or why money mode sits out ds: the first trading day after a special session (Muhurat, a weekend
    session ...: its 'yesterday' is not a normal day for the AI's numbers), or ds itself a known special day"""
    if not on_off(c, "money_special"):
        return ""
    extra = [str(d) for d in c.get("money_special_days") or []]
    if ds in SPECIAL or ds in extra:
        return f"today is a special session day ({SPECIAL.get(ds, 'money_special_days')})"
    pv = prev_trading(ds)
    sp = special_days(ds, kite)
    hit = sorted(d for d in sp if pv <= d < ds)
    if not hit:
        return ""
    d = hit[-1]
    return (f"the first trading day after a special session ({datetime.strptime(d, '%Y-%m-%d'):%a %d %b}: {sp[d]}) - "
            f"its 'yesterday' numbers are not a normal day's")


# ---- the morning checks (the review: never a silent morning)
def paper_ready(ds):
    """v6.0: is the paper bot's data made for ds? (data/openpaper/ready.pkl: its first bytes name its day) ->
    (True | False | None = cannot tell, its day or None)"""
    try:
        with open(f"{OPX}/ready.pkl", "rb") as fh:
            head = fh.read(800)
    except FileNotFoundError:
        return False, None
    except Exception:
        return None, None
    m = re.search(rb"\x8c\x03day\x94\x8c\x0a(\d{4}-\d\d-\d\d)", head)
    if not m:
        return None, None
    day = m.group(1).decode()
    return day == ds, day


def no_picks_why(ds, kite=None):
    """v6.0: why there is no 9:06 list -> (text, key): the paper bot's data not ready (last evening's prep), no Kite
    login, no 9:06 rows, or the money AI's own note"""
    rdy, day = paper_ready(ds)
    if rdy is False:
        return (f"the paper bot's data for today was not ready - last evening's prep made {day or 'nothing'} (was Kite "
                f"logged in yesterday?)"), "final"
    if not kite_ok(kite) and not kite_ok(get_kite()):
        return "Kite was not logged in by 9:05", "kite"
    if not os.path.exists(f"{OPX}/morning_{ds}_early.csv.gz"):
        return "the paper bot made no 9:06 prices (see logs/open_paper.log)", "rows"
    return (mn_note(ds) or "the money AI made no list"), "note"


def morning_sent(ds):
    return jread(f"{OUT}/morning_{ds}.json").get("sent") or {}


def morning_check():
    """v6.0, cron 8:30 / 8:50 / 9:00 IST Mon-Fri (read-only: no orders, no waiting): 8:30 and 8:50 - a Telegram alert
    while Kite is not logged in; 9:00 - 'no trade today' with the reason when there is one (the kill switch, an NSE
    holiday, the paper bot's data not ready, a turn-of-the-month or special-session day, no money AI models); Kite
    still not logged in at 9:00 = a last warning. Each message once a day (data/live/morning_<date>.json)"""
    D = now()
    ds = f"{D:%Y-%m-%d}"
    if D.weekday() >= 5:
        return log(f"{ds}: weekend - nothing to check")
    c = cfg()
    mm = money_mode(c)
    if mm[0] == "off":
        return log("money mode is off - no morning check")
    MF = f"{OUT}/morning_{ds}.json"
    M = jread(MF)
    sent = M.setdefault("sent", {})
    day = f"{D:%a %d %b}"

    def tell(key, text):
        if key in sent:
            return log(f"  (already sent today at {sent[key]}: {key})")
        sent[key] = f"{now():%H:%M}"
        try:
            os.makedirs(OUT, exist_ok=True)
            with open(MF + ".tmp", "w") as fh:
                json.dump(M, fh, indent=1)
            os.replace(MF + ".tmp", MF)
        except Exception as e:
            log(f"  (data/live/morning_{ds}.json not written: {type(e).__name__})")
        say(text, short=text)

    late = (D.hour, D.minute) >= (8, 55)
    if ds in HOLIDAYS:
        return tell("final", f"{EM['stop']} No trade today ({day}): NSE holiday") if late else log("NSE holiday")
    kite = get_kite()
    kok = kite_ok(kite)
    log(f"MORNING CHECK {VERSION} {ds} {D:%H:%M}: money mode {mm[0]}, Kite {'logged in' if kok else 'NOT logged in'}")
    if not late:
        if not kok:
            tell("kite1" if D.hour * 60 + D.minute < 525 else "kite2",
                 f"{EM['warn']} Kite is not logged in yet ({D:%H:%M}) - please log in now. The 9:06 picks need it, and "
                 f"so does this evening's data for tomorrow.")
        return None
    why = []
    g = gates(c)
    if g:
        why.append(g.split(" (")[0])
    rdy, rday = paper_ready(ds)
    if rdy is False:
        why.append(f"the paper bot's data is not ready - last evening's prep made {rday or 'nothing'} (Kite not logged "
                   f"in yesterday?)")
    tw = tom_day(ds) if mn_tom(c) else ""
    if tw and ((mn_pots(c) and pots_now(c, 100.0)["maxp"] <= 0) or (not mn_pots(c) and mn_sai60(c) <= 0)):
        why.append(f"turn of the month ({tw})" + (" - Shield 3 sits these days out" if mn_pots(c) else ""))
    sk = special_skip(c, ds, kite if kok else None)
    if sk:
        why.append(sk)
    if not os.path.exists(f"{MPICKS}/models.pkl"):
        why.append("the money AI's models are missing (data/money/models.pkl)")
    if why:
        M["final"] = why[0]
        return tell("final", f"{EM['stop']} No trade today ({day}): " + "; ".join(why))
    if not kok:
        return tell("kite3", f"{EM['warn']} Kite is still not logged in (9:00) - log in before 9:05, or there is no "
                             f"trade today.")
    log("  all set: no reason for no trade known at 9:00")
    return None


# ---- the signal log (the review: expected vs actual fill, refused or not, exit reason)
def track_save(ds, mode, rows):
    """v6.0: the day's signals -> data/live/money_track.csv (one line per signal; the day's lines of this mode are
    written again)"""
    try:
        try:
            with open(TRACKF) as fh:
                old = list(csv.DictReader(fh))
        except FileNotFoundError:
            old = []
        keep = [r for r in old if not (r.get("date") == ds and r.get("mode") == mode)]
        new = keep + [{k: r.get(k, "") for k in TCOLS} for r in rows]
        os.makedirs(OUT, exist_ok=True)
        with open(TRACKF + ".tmp", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=TCOLS)
            w.writeheader()
            w.writerows(sorted(new, key=lambda r: (str(r["date"]), str(r["mode"]), f"{str(r.get('leg') or ''):>3}")))
        os.replace(TRACKF + ".tmp", TRACKF)
    except Exception as e:
        log(f"  (data/live/money_track.csv not written: {type(e).__name__}: {str(e)[:80]})")


def track_row(ds, S, x, mode):
    """v6.0: one signal's line: the 9:06 price, forecast and limit, the 9:15 open (the would-be fill), the fill, the
    exit; *_vs_* in % (+ = better than the 9:15 open / the planned stop or target price)"""
    side = int(x.get("side") or -1)
    real = mode == "real"
    entry = fnum(x.get("entry_avg") if real else x.get("entry"))
    op = fnum(x.get("open915"))
    q = int(x.get("qty0") or x.get("qty") or x.get("qty_ordered") or 0) if (entry or not real) else int(
        x.get("qty_ordered") or 0)
    why = str(x.get("exit_reason") or "")
    ex = fnum(x.get("exit_avg") if real else x.get("exit_px"))
    ref = (fnum(x.get("sl_trigger")) or fnum(x.get("stop"))) if "stop" in why.lower() else fnum(
        x.get("target")) if why == "target" else None
    net = fnum(x.get("net"))
    note = str(x.get("note") or "")
    if entry:
        st = "traded"
    elif real and any(w in note.lower() for w in ("refused", "blocked", "rejected")):
        st = "refused"
    elif x.get("phase") in ("nofill",) or "not filled" in note:
        st = "not filled"
    elif x.get("phase") == "noprice":
        st = "no open price"
    else:
        st = str(x.get("phase") or "")
    gross = fnum(x.get("gross"))
    ch = fnum(x.get("ch"))
    if real and entry and ex and q:
        gross = (ex - entry) * q * side
        ch = (net - gross) * -1 if net is not None else None
    return dict(date=ds, mode=mode, leg=x.get("i", ""), stock=x.get("sym", ""),
                pot=(pots_tag(x).strip(" []") if x.get("pots") else PART_TXT.get(x.get("part"), "")),
                rank=x.get("rank", "") or "", forecast=f2(x.get("pred"), 3), gap906=f2(x.get("gap")),
                px906=f2(x.get("px")), limit=f2(x.get("limit")), qty=q or "", size_rs=f2(x.get("size_rs"), 0),
                open915=f2(op), status=st, entry=f2(entry),
                fill_vs_open_pct=f2(-side * (entry - op) / op * 100, 3) if op and entry else "",
                stop_trigger=f2(x.get("sl_trigger") or x.get("stop")), target=f2(x.get("target")),
                exit_reason=why, exit_px=f2(ex), exit_time=x.get("t_out", ""),
                exit_vs_plan_pct=f2(side * (ex - ref) / ref * 100, 3) if ex and ref else "",
                gross_rs=f2(gross, 0), charges_rs=f2(ch, 0), net_rs=f2(net, 0),
                net_pct=f2(net / (q * entry) * 100, 3) if net is not None and q and entry else "",
                notes=(note + (" | " + str(x.get("tg_bot")) if x.get("tg_bot") else ""))[:200])


def skip_row(ds, mode, t):
    return dict(date=ds, mode=mode, stock=str(t).split(":")[0].split(" ")[0], status="skipped", notes=str(t)[:200])


def track_stats(mode):
    """v6.0: (trades, won, average net % a trade or None, total Rs) of the traded lines of one mode"""
    try:
        with open(TRACKF) as fh:
            T = [r for r in csv.DictReader(fh) if r.get("mode") == mode and r.get("status") == "traded"]
    except Exception:
        T = []
    nets = [fnum(r.get("net_rs")) or 0.0 for r in T]
    pcts = [v for v in (fnum(r.get("net_pct")) for r in T) if v is not None]
    return len(T), sum(1 for v in nets if v > 0), (sum(pcts) / len(pcts) if pcts else None), sum(nets)


# ---- PRACTICE: a dry run follows each would-be trade to its exit on live prices
def mn_prac_open(ds):
    """v6.0: the day's practice state while a practice leg is still followed (None: none)"""
    S = st_load(ds, "money")
    if S.get("mode") == "dry" and S.get("phase") != "closed" and any(
            x.get("phase") == "sim" for x in S.get("legs") or []):
        return S
    return None


def mn_prac_close(S, x, p, why):
    """v6.0 practice: a would-be leg closed on paper at price p - a target fills at the target (a resting order), a
    stop at its trigger or worse, every other exit at p; 0.05% slippage except on the target; Angel One's charges"""
    side, q, a = int(x["side"]), int(x["qty"]), float(x["entry"])
    if why == "target":
        out = float(x["target"])
    else:
        if why == "stop-loss":
            stp = float(x["stop"])
            p = max(stp, p) if side < 0 else min(stp, p)
        out = p * (1 - side * EST_SLIP)
    gross = (out - a) * q * side
    ch = charges(q * out, q * a) if side < 0 else charges(q * a, q * out)
    x.update(phase="closed", exit_reason=why, exit_px=round(out, 4), t_out=f"{now():%H:%M:%S}", gross=round(gross, 2),
             ch=round(ch, 2), net=round(gross - ch, 2))
    log(f"  practice {x['sym']}: {why} at {out:.2f} -> Rs{gross - ch:+,.0f} after charges")


def mn_prac_book(S, px):
    """v6.0 practice: the day's money now (closed legs + open legs at the last price less closing costs) or None"""
    tot = 0.0
    for x in S.get("legs") or []:
        if x.get("phase") == "closed" and x.get("entry"):
            tot += float(x.get("net") or 0)
        elif x.get("phase") == "sim":
            p = px.get(x["sym"]) or 0.0
            if p <= 0:
                return None
            side, q, a = int(x["side"]), int(x["qty"]), float(x["entry"])
            out = p * (1 - side * EST_SLIP)
            tot += (out - a) * q * side - (charges(q * out, q * a) if side < 0 else charges(q * a, q * out))
    return tot


def mn_prac_start(B, ds, c, ok, cash, cap, kite, rec, head, notes, soff, pcash):
    """v6.0 PRACTICE from 9:15:03: a would-be leg is in at the 9:15 open if that is at or above its limit (a short),
    with the real legs' exits from that price; the 9:15 message as before; then followed to its exit"""
    sp, tp = float(c.get("money_stop_pct") or 5), float(c.get("money_target_pct") or 3)
    opens = {}
    for k in range(3):
        need = [x for x in ok if not opens.get(x["sym"])]
        if not need:
            break
        try:
            QO = aquote_many(B, [x["tok"] for x in need])
        except Exception:
            QO = {}
        for x in need:
            op = (QO.get(str(x["tok"])) or {}).get("open") or 0.0
            if op <= 0:
                try:
                    op = aquote(B, x["tok"]).get("open") or 0.0
                except Exception:
                    op = 0.0
            if op > 0:
                opens[x["sym"]] = op
        if len(opens) < len(ok) and k < 2:
            nap(5)
    legs, res, shres = [], [], []
    for i, x in enumerate(ok):
        op = opens.get(x["sym"]) or 0.0
        fill = op > 0 and (op >= x["limit"] if x["side"] < 0 else op <= x["limit"])
        L = dict(i=i, sym=x["sym"], tok=x["tok"], side=x["side"], px=x["px"], gap=x["gap"], limit=x["limit"],
                 qty=int(x["qty"]), size_rs=round(float(x.get("size_rs") or 0), 2), pred=x.get("pred"),
                 rank=x.get("rank"), part=x.get("part") or "", open915=op,
                 **({"pots": {p: round(float(v), 2) for p, v in x["pots"].items()}} if x.get("pots") else {}))
        if fill:                                          # the stop and the target on the price step, as real orders
            tk, rd = max(table_tick(op), 0.05), "up" if x["side"] < 0 else "down"
            L.update(phase="sim", entry=op, stop=rt(op * (1 - x["side"] * sp / 100), tk, rd),
                     target=rt(op * (1 + x["side"] * tp / 100), tk, rd), t_in=f"{now():%H:%M:%S}")
        else:
            L.update(phase="nofill" if op > 0 else "noprice",
                     note="not filled: opened beyond the limit" if op > 0 else "opening price not known")
        legs.append(L)
        res.append(f"{x['sym']} opened {op:.2f} -> " + ("would have FILLED" if fill else "would NOT have filled"
                                                         if op > 0 else "not known"))
        shres.append(f"{x['sym']} {EM['ok']} would fill (opened {op:.2f})" if fill else
                     f"{x['sym']} {EM['no']} would not fill (opened {op:.2f})" if op > 0 else
                     f"{x['sym']}: opening price not known")
    dp = mn_daystop(c)
    S = dict(date=ds, kind="money", mode="dry", phase="open", account=cash, base=cap, practice_money=pcash, sp=sp, tp=tp,
             exit_at=mn_exit_at(c), daystop_pct=dp, daystop_rs=round(dp / 100 * cap, 2), skipped=list(notes),
             shield_off=soff, legs=legs)
    st_save(ds, S)
    rec["notes"] = "; ".join(res)
    slog(rec)
    eh, em = S["exit_at"]
    sim = [x for x in legs if x.get("phase") == "sim"]
    say(f"{head}: " + "; ".join(res) + (f" | followed to the exit: stop {sp:g}% / target {tp:g}% / day stop {dp:g}% / "
                                        f"out by {eh}:{em:02d}" if sim else ""),
        short=lambda: f"{EM['prac']} Money practice at 9:15:\n" + "\n".join(shres) + (
            f"\nFollowed to the exit (stop {sp:g}% / target {tp:g}% / out {eh}:{em:02d}) - the result comes after"
            if sim else ""))
    return mn_prac_watch(B, ds, S, kite)


def mn_prac_watch(B, ds, S, kite):
    """v6.0 PRACTICE: the would-be legs on live prices every 3 s until each is out (stop / target / the day stop /
    the exit time / the kill switch), then the day's practice line"""
    seen, last_save = {"d": 0}, now()
    dsr = float(S.get("daystop_rs") or 0)
    while True:
        legs = [x for x in S["legs"] if x.get("phase") == "sim"]
        if not legs:
            break
        eh, em = S.get("exit_at") or (14, 0)
        why_all = ("kill switch" if killed() else "day stop" if S.get("daystop_hit") else
                   f"{eh}:{em:02d} exit" if now() >= at(eh, em) else None)
        px = st_prices(B, legs, kite)
        if why_all:
            for x in legs:
                p = px.get(x["sym"]) or float(x.get("last_px") or 0) or float(x["entry"])
                mn_prac_close(S, x, p, why_all)
            break
        for x in legs:
            p = px.get(x["sym"]) or 0.0
            if p <= 0:
                continue
            side = int(x["side"])
            if side * (float(x["stop"]) - p) >= 0:
                mn_prac_close(S, x, p, "stop-loss")
            elif side * (p - float(x["target"])) >= 0:
                mn_prac_close(S, x, p, "target")
        if dsr > 0 and not S.get("daystop_hit"):
            v = mn_prac_book(S, px)
            seen["d"] = seen["d"] + 1 if v is not None and v <= -dsr else 0
            if seen["d"] >= 2:
                S["daystop_hit"], S["daystop_at"] = f"{now():%H:%M:%S}", round(v)
                st_save(ds, S)
                log(f"  practice DAY STOP: the day is at Rs{v:+,.0f} (the limit -Rs{dsr:,.0f}) - every practice leg closes")
                continue
        if (now() - last_save).total_seconds() >= 30:
            st_save(ds, S)
            last_save = now()
        nap(POLL)
    st_save(ds, S)
    return mn_prac_end(ds, S)


def mn_prac_end(ds, S):
    """v6.0 practice: the day's lines -> money_track.csv and money_log.csv, one Telegram message"""
    if S.get("phase") == "closed":
        return ""
    S["phase"] = "closed"
    st_save(ds, S)
    legs = S.get("legs") or []
    tr = [x for x in legs if x.get("entry") and x.get("phase") == "closed"]
    net = sum(float(x.get("net") or 0) for x in tr)
    track_save(ds, "dry", [track_row(ds, S, x, "dry") for x in legs] + [skip_row(ds, "dry", t) for t in
                                                                         S.get("skipped") or []])
    pct = (lambda x: float(x.get("net") or 0) / max(int(x["qty"]) * float(x["entry"]), 1.0) * 100)
    slog(dict(_kind="money", date=ds, mode="dry", legs=" ".join(f"SHORT:{x['sym']}:{x.get('phase')}" if x["side"] < 0
                                                                else f"BUY:{x['sym']}:{x.get('phase')}" for x in legs),
              filled=len(tr), net_rs=f"{net:.0f}",
              notes=("practice: " + "; ".join(f"{x['sym']} {x.get('exit_reason')} {float(x.get('net') or 0):+.0f}"
                                              for x in tr) + (f"; day stop {S['daystop_hit']}" if S.get("daystop_hit")
                                                              else "")) if tr else "practice: nothing filled"))
    if not tr:
        return ""
    n, won, avg, tot = track_stats("dry")
    say(f"MONEY PRACTICE {ds}: day done - Rs{net:+,.0f} after charges (" + ", ".join(
        f"{x['sym']} {x.get('exit_reason')} at {float(x.get('exit_px') or 0):.2f} {x.get('t_out', '')} "
        f"Rs{float(x.get('net') or 0):+,.0f} ({pct(x):+.2f}%)" for x in tr) + ")" +
        (f" | day stop at {S['daystop_hit']}" if S.get("daystop_hit") else "") +
        f" | practice so far: {n} trades, {won} won" + (f", avg {avg:+.2f}% a trade" if avg is not None else "") +
        f", Rs{tot:+,.0f}",
        short=lambda: f"{EM['prac']} Practice today (no real orders): {pnl(net)}\n" + "\n".join(
            f"{x['sym']}: {why_txt(x.get('exit_reason'))} {inr(float(x.get('net') or 0), sign=True)} ({pct(x):+.2f}%)"
            for x in tr) + (f"\nDay loss limit hit at {S['daystop_hit']}" if S.get("daystop_hit") else "") +
        f"\nPractice so far: {n} trades, {won} won" + (f", avg {avg:+.2f}% a trade" if avg is not None else ""))
    return ""


# ---- REAL money: both exit orders at the exchange
def fills_known(B, oid):
    """v6.0: an order's fills from Angel One's trade book -> (shares, average, readable)"""
    try:
        r = B.call("tradeBook") or {}
        if r.get("status") is False:
            return 0, 0.0, False
        rows = r.get("data") or []
    except Exception:
        return 0, 0.0, False
    n, v = 0, 0.0
    for t in rows:
        if str(t.get("orderid")) == str(oid):
            k = int(float(t.get("fillsize") or 0))
            n, v = n + k, v + k * (fnum(t.get("fillprice")) or 0.0)
    return n, (v / n if n else 0.0), True


def kill_count(B, oid, variety):
    """v6.0: an exit order cancelled until final -> (status, shares filled, average). The order list unreadable ->
    the trade book counts its fills (V30: an unreadable list is not 'nothing filled'): status 'unread', or 'unknown'
    when the trade book cannot be read either"""
    o = B.kill(oid, variety)
    if o is not None:
        n, a = filled(o)
        if B.st(o) == "complete" and n == 0:
            n, a, _ = fills_known(B, oid)
        return B.st(o) or "unknown", n, a
    n, a, ok = fills_known(B, oid)
    return ("unread" if ok else "unknown"), n, a


def exits_kill(B, x):
    """v6.0: the leg's exit orders (the target order first, then the stop) cancelled until final -> [(kind, order id,
    status, shares filled, average)]"""
    R = []
    for kind, key, var in (("target", "tg_oid", "NORMAL"), ("stop", "sl_oid", "STOPLOSS")):
        if x.get(key):
            s, n, a = kill_count(B, x[key], var)
            R.append((kind, str(x[key]), s, n, a))
    return R


def mn_exits_fills(B, ds, S, x, inst, kite, R, why):
    """v6.0: the leg's exit orders are cancelled or final (R from exits_kill) and what they filled is counted: a full
    fill ends the leg ('target' / 'stop-loss order filled'); BOTH filled (a fast market) -> the extra shares are closed
    at once; part filled -> counted, the rest stays open with no exit order -> 'done' | 'open' | 'unknown' (neither the
    order list nor the trade book readable: nothing changed)"""
    sym, side, q = x["sym"], x["side"], int(x["qty"])
    if any(r[2] == "unknown" for r in R):
        return "unknown"
    for kind, oid, s, n, a in R:
        if s not in DONE and s != "unread":
            say(f"LIVE ALERT {sym}: the {kind} order {oid} could not be cancelled ('{s}') - the bot counts what it filled; "
                f"CHECK THE ANGEL ONE APP and cancel it if it is still open")
    n_t = sum(r[3] for r in R)
    v_t = sum(r[3] * r[4] for r in R)
    for k in ("tg_oid", "sl_oid", "tg_px"):
        x.pop(k, None)
    if n_t <= 0:
        x["phase"] = "entered"
        st_save(ds, S)
        return "open"
    full = [r[0] for r in R if r[2] == "complete" or r[3] >= q]
    reason = "target" if "target" in full else "stop-loss order filled" if "stop" in full else why
    if n_t < q:
        x.update(out_n=int(x.get("out_n") or 0) + n_t, out_v=float(x.get("out_v") or 0) + v_t, qty=q - n_t,
                 phase="entered")
        st_save(ds, S)
        log(f"  {sym}: the exit orders filled {n_t} of {q} shares - {q - n_t} still open")
        return "open"
    avg = avg_all = v_t / n_t
    if n_t > q:                                            # both filled: the extra shares the other way, closed at once
        extra = n_t - q
        say(f"LIVE ALERT {sym}: BOTH exit orders filled ({n_t} shares for a leg of {q}) - closing the {extra} extra "
            f"shares now", short=f"{EM['warn']} {sym}: both exit orders filled - closing {extra} extra shares now")
        en, ea = close_out(B, sym, x["tok"], -side, extra, tick_of(inst or {}, sym, avg_all), kite,
                           "both exit orders filled")
        avg = (v_t - en * ea - (extra - en) * avg_all) / q    # the leg's own exit price once the extra shares went back
        x["extra_net"] = -(charges(en * avg_all, en * ea) if side < 0 else charges(en * ea, en * avg_all)) if en else 0.0
        x["note"] = (str(x.get("note") or "") + f" both exit orders filled: {en} of {extra} extra shares closed").strip()
        if len(full) > 1:
            reason = "both exit orders filled"
    st_leg_done(B, ds, S, x, reason, avg, q)
    return "done"


def mn_target_gone(B, ds, S, x, inst, kite, o):
    """v6.0 dual: the target order was cancelled or rejected (by Angel One / the exchange, not the bot): what it filled
    is counted (the stop order then fitted to the shares left), and the bot closes at the target price itself from now
    on - no new target order (no loop)"""
    sym, s = x["sym"], B.st(o) or "gone"
    n, a = filled(o)
    oid = str(x.get("tg_oid") or "")
    if n > 0:
        x.pop("tg_oid", None)
        R = [("target", oid, s, n, a)] + exits_kill(B, x)
        r = mn_exits_fills(B, ds, S, x, inst, kite, R, "target")
        if r == "unknown":
            x["tg_oid"] = oid                              # asked again at the next check
            st_save(ds, S)
            return None
        if r == "done":
            return r
    x["tg_bot"] = f"target order {s}" + (f" ({str((o or {}).get('text'))[:80]})" if (o or {}).get("text") else "")
    x.pop("tg_oid", None)
    x.pop("tg_px", None)
    st_save(ds, S)
    if not x.get("sl_oid"):                                # the rest has no exit order now: a stop at once
        res, o2 = st_place_stop(B, ds, S, x, inst, then="closing the leg")
        if res == "filled":
            k, a2 = filled(o2)
            return st_leg_done(B, ds, S, x, "stop-loss order filled", a2, k)
        if res != "ok":
            return st_exit_leg(B, ds, S, x, inst, kite, "no stop order")
    say(f"LIVE MONEY {sym}: the target order is {s} ({x['tg_bot']}) - the stop-loss order stays at the exchange; the bot "
        f"closes at the target price itself", short=f"{EM['warn']} {sym}: target order {s} - the stop-loss stays, the "
                                                    f"bot closes at the target itself")
    return "bot"


def mn_add_target(B, ds, S, x, inst, kite):
    """v6.0 dual: the target order (a LIMIT at the target) goes to the exchange BESIDE the stop-loss order: both wait
    there, the first to fill wins and the other is cancelled at the next check (3 s). Not taken by Angel One -> the
    stop stays and the bot closes at the target price itself (x['tg_bot']); never two target orders"""
    sym, tok, side = x["sym"], x["tok"], x["side"]
    tgt = float(x["target"])
    lim = rt(tgt, tick_of(inst, sym, tgt), "up" if side < 0 else "down")
    x["tg_tries"] = int(x.get("tg_tries") or 0) + 1
    st_save(ds, S)
    oid, why = B.place(ticket(sym, tok, "BUY" if side < 0 else "SELL", int(x["qty"]), lim))
    o = B.wait(oid, ("open", "complete"), 10) if oid else None
    s = B.st(o)
    if oid and o is not None and s not in ("open", "complete") and s not in DONE:   # neither working nor final
        o = B.kill(oid, "NORMAL") or o
        s = B.st(o)
        if s not in DONE:
            say(f"LIVE ALERT {sym}: the target order {oid} is '{s}' and could not be cancelled - the bot watches it; "
                f"check the Angel One app")
    if oid and s in ("cancelled", "rejected"):
        x["tg_oid"] = oid
        return mn_target_gone(B, ds, S, x, inst, kite, o)
    if oid:
        x.update(tg_oid=oid, tg_px=lim)
        st_save(ds, S)
        sj_save(dict(leg_row(ds, S, x), status="OPEN", notes=f"target order {oid} at {lim:.2f} beside the stop-loss "
                                                             f"order {x.get('sl_oid', '')}"))
        log(f"  {sym}: target order {oid} ({'BUY' if side < 0 else 'SELL'} {x['qty']} at {lim:.2f}) waits beside the "
            f"stop-loss order {x.get('sl_oid')}")
        if s == "complete":
            mn_exits_fills(B, ds, S, x, inst, kite, exits_kill(B, x), "target")
        return "ok"
    x["tg_bot"] = f"target order not taken: {str(why or s)[:120]}"
    st_save(ds, S)
    say(f"LIVE MONEY {sym}: Angel One did not take the target order ({x['tg_bot']}) - the stop-loss order stays at the "
        f"exchange; the bot closes at the target price itself",
        short=f"{EM['warn']} {sym}: target order refused - the stop-loss stays, the bot closes at the target itself")
    return "bot"


def mn_dual_step(B, ds, S, x, inst, kite, book):
    """v6.0 dual: a leg with both exit orders at the exchange - one filled -> the other cancelled at once and the leg
    done; the target order gone -> mn_target_gone -> True if the leg was dealt with in this check"""
    o_t = book.get(str(x.get("tg_oid")))
    o_s = book.get(str(x.get("sl_oid"))) if x.get("sl_oid") else None
    s_t, s_s = B.st(o_t), B.st(o_s)
    if s_t == "complete" or s_s == "complete":
        mn_exits_fills(B, ds, S, x, inst, kite, exits_kill(B, x),
                       "target" if s_t == "complete" else "stop-loss order filled")
        return True
    if s_t in ("cancelled", "rejected"):
        mn_target_gone(B, ds, S, x, inst, kite, o_t)
        return True
    return False


def mn_review(c, T):
    """v6.0, the REVIEW lines (1 false alarm in 20 for a bot that works as tested): the average real trade (net % of its
    money) under -0.65% over the last 15 trades, -0.34% over 30 or -0.05% over 60 -> '' or why"""
    if not on_off(c, "money_review"):
        return ""
    pct = []
    for r in T:
        q, a, v = fnum(r.get("qty")), fnum(r.get("entry_avg")), fnum(r.get("net_rs"))
        if q and a and v is not None:
            pct.append(v / (q * a) * 100)
    try:
        lines = [(int(n), float(lim)) for n, lim in (c.get("money_review_lines") or [])]
    except (TypeError, ValueError):
        lines = []
    for n, lim in sorted(lines or [(15, -0.65), (30, -0.34), (60, -0.05)], reverse=True):
        if n > 0 and len(pct) >= n:
            avg = sum(pct[-n:]) / n
            if avg < lim:
                return (f"the last {n} real trades averaged {avg:+.2f}% a trade (the review line: under {lim:+.2f}% "
                        f"after {n} trades)")
    return ""


def track_report():
    """v6.0: 'python3 live_trader.py money track' - the practice and real signals so far (read-only)"""
    try:
        with open(TRACKF) as fh:
            rows = list(csv.DictReader(fh))
    except Exception:
        rows = []
    print(f"MONEY TRACK {VERSION} {now():%Y-%m-%d %H:%M} - data/live/money_track.csv ({len(rows)} lines)")
    for mode, name in (("dry", "PRACTICE (no real orders)"), ("real", "REAL MONEY")):
        R = [r for r in rows if r.get("mode") == mode]
        if not R:
            print(f"  {name}: nothing yet")
            continue
        T = [r for r in R if r.get("status") == "traded"]
        n, won, avg, tot = track_stats(mode)
        print(f"  {name}: {len({r['date'] for r in R})} days, {n} trades, {won} won, Rs{tot:+,.0f}" +
              (f", avg {avg:+.2f}% a trade" if avg is not None else ""))
        ex = {}
        for r in T:
            k = why_txt(r.get("exit_reason"))
            ex[k] = ex.get(k, 0) + 1
        if ex:
            print("    exits: " + ", ".join(f"{k} {v}" for k, v in sorted(ex.items(), key=lambda z: -z[1])))
        picks = [r for r in R if r.get("status") in ("traded", "not filled", "refused")]
        print(f"    in at the 9:15 open: {len(T)} of {len(picks)} orders" + (
            f" ({sum(1 for r in R if r.get('status') == 'refused')} refused by Angel One)" if mode == "real" else ""))
        fv = [v for v in (fnum(r.get("fill_vs_open_pct")) for r in T) if v is not None]
        if mode == "real" and fv:
            print(f"    fills vs the 9:15 open: average {sum(fv) / len(fv):+.3f}% (+ = better)")
        sv = [v for v in (fnum(r.get("exit_vs_plan_pct")) for r in T if "stop" in str(r.get("exit_reason")).lower())
              if v is not None]
        if sv:
            print(f"    stop exits vs the stop price: average {sum(sv) / len(sv):+.3f}% (+ = better), worst {min(sv):+.3f}%")
        sk = [r for r in R if r.get("status") == "skipped"]
        if sk:
            print(f"    passed over at 9:06: {len(sk)} (watch list "
                  f"{sum(1 for r in sk if 'watch list' in str(r.get('notes')))}, price band "
                  f"{sum(1 for r in sk if 'price limit' in str(r.get('notes')))}, other "
                  f"{sum(1 for r in sk if 'watch list' not in str(r.get('notes')) and 'price limit' not in str(r.get('notes')))})")
        for r in T[-8:]:
            print(f"    {r['date']} {r.get('stock', ''):<12} in {r.get('entry', ''):>8} (open {r.get('open915', ''):>8}) "
                  f"out {r.get('exit_px', ''):>8} {r.get('exit_time', ''):>8} {why_txt(r.get('exit_reason')):<16} "
                  f"Rs{r.get('net_rs') or '0':>6} ({r.get('net_pct') or '':>6}%)")
    print("  The 3-year test (Shield 3, 2 legs): 74% of trades won, about +0.39% a trade at Rs30k legs (about +0.3% at "
          "Rs15k legs: higher charges). 30 trading days = about 24 trades, and anything from -6% to +23% of the account "
          "is normal then - judge the fills and the exits, not the profit.")
