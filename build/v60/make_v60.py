#!/usr/bin/env python3
"""make_v60.py - live_trader v5.9 (sha 9b0f030d63a8) -> v6.0 (the outside review's agreed list, 13 Dec 2026).
Every change must match exactly once, else nothing is written.
    python3 make_v60.py <v5.9 live_trader.py> <new_block.py> <out live_trader.py>"""
import hashlib
import sys

SRC, BLOCK, DST = sys.argv[1:4]
src = open(SRC, encoding="utf-8").read()
assert hashlib.sha256(src.encode()).hexdigest()[:12] == "9b0f030d63a8", "not the v5.9 file"
block = open(BLOCK, encoding="utf-8").read()
R = []


def rep(old, new, n=1):
    R.append((old, new, n))


# ---- the docstring
rep('"""live_trader.py v5.9 - REAL MONEY: MONEY MODE', '"""live_trader.py v6.0 - REAL MONEY: MONEY MODE')
rep("""(under Rs1,000) is sized from money_dry_cash (Rs30,000) and goes on past the drawdown guard - no order is ever placed.
v5 = v4 + STEADY""", """(under Rs1,000) is sized from money_dry_cash (Rs30,000) and goes on past the drawdown guard - no order is ever placed.
v6.0 SAFE START (2026-12-13, the outside review's agreed list; user: "do 1 and 2 in this build"): 'setup60' sets money mode
to SHIELD 3 ONLY (money_pots_split 0) at 1x (money_pots_lev 1: Rs30k -> 2 sells of Rs15k; 'money lev 1.5 | 2' only once the
practice fills match the test), legs of at least money_min_leg (Rs10,000; else 1 leg). The DAY STOP: once the day's money
(closed legs + open legs at the last price less closing costs) is down money_daystop_pct = 4% of the morning's money (2
checks in a row, every 3 s), every leg is closed. BOTH EXIT ORDERS at the exchange ("money_dual": "on"): from 9:15 the target
order rests beside the stop-loss order (no time without a stop); the first to fill wins and the other is cancelled at the
next check (3 s); both filled in a fast market -> the extra shares are closed at once; a target order Angel One refuses ->
the stop stays and the bot closes at the target itself; an unreadable order list -> the trade book counts the fills (no more
'closed outside' at Rs0), asked again for up to 10 minutes. The brake's loss limit is 15% and the REVIEW lines
(money_review): the real trades averaging under -0.65% over the last 15, -0.34% over 30 or -0.05% over 60 -> practice +
alert. NSE WATCH LIST ("money_watch"): a pick on NSE's GSM / long or short-term ASM / ESM / insolvency list (the day's
REG_IND file, downloaded before 9:06, else the newest within 7 days) is passed over. SPECIAL SESSIONS ("money_special"): no
trade on the first trading day after a special session (Muhurat, a weekend session: Kite's NIFTY 50 5-minute candles of the
last 10 days + the known dates + money_special_days). PRACTICE: a dry run follows each would-be trade to its exit on live
prices (in at the 9:15 open, stop 5% / target 3%, the day stop, out at 14:00) and every signal goes to
data/live/money_track.csv (9:06 price, forecast, limit, 9:15 open, filled or not, exit reason / price / time; real money:
the fill vs the open, refusals, the stop fill vs the trigger). MORNING CHECKS (cron 8:30 / 8:50 / 9:00): a Telegram alert
while Kite is not logged in, and at 9:00 'no trade today' with the reason (no Kite login, the paper bot's data not ready, a
skip day).
v5 = v4 + STEADY""")
rep("""    python3 live_trader.py money pots reset       v5.9: the pots start again from the split
\"\"\"""", """    python3 live_trader.py money pots reset       v5.9: the pots start again from the split
    python3 live_trader.py setup60                v6.0: the agreed settings (Shield 3 only, 1x, day stop 4%, both exit
                                                  orders, brake 15% + review lines, watch list, special days); money mode
                                                  itself (off / dry / on) is not changed
    python3 live_trader.py morning                v6.0: cron 8:30 / 8:50 / 9:00 - Kite alerts, 'no trade today' + why
    python3 live_trader.py money lev 1            v6.0: each pot's money x this (start 1; more only once practice matches)
    python3 live_trader.py money daystop 4 | off  v6.0: close every leg once the day is down 4% of the morning's money
    python3 live_trader.py money dual on | off    v6.0: stop + target both at the exchange (off = the v5.9 swap at +1%)
    python3 live_trader.py money watch on | off   v6.0: pass over stocks on NSE's watch lists (GSM / ASM / ESM / IRP)
    python3 live_trader.py money special on | off | add 2027-11-07 | list   v6.0: the special-session skip
    python3 live_trader.py money minleg 10000     v6.0: the smallest leg in rupees (a smaller pot trades 1 leg)
    python3 live_trader.py money review on | off  v6.0: the review lines (-0.65% / 15, -0.34% / 30, -0.05% / 60 trades)
    python3 live_trader.py money track            v6.0: the practice and real signals so far (read-only)
\"\"\"""")
rep('VERSION = "v5.9"', 'VERSION = "v6.0"')
rep('''"money_shield_minpred": 0.1, "money_maxp_minpred": -0.1, "money_pots_warn_loss_pct": 30.0,
       "money_dry_cash": 30000.0}''', '''"money_shield_minpred": 0.1, "money_maxp_minpred": -0.1, "money_pots_warn_loss_pct": 15.0,
       "money_dry_cash": 30000.0, "money_min_leg": 10000.0, "money_daystop_pct": 4.0, "money_dual": "on",
       "money_watch": "on", "money_special": "on", "money_special_days": [], "money_review": "on",
       "money_review_lines": [[15, -0.65], [30, -0.34], [60, -0.05]]}''')

# ---- live_day: practice resume, no alarm for practice, the ready message after a 9:00 'no trade today'
rep('''    sresume = steady_open(ds)                            # v5: a Steady leg may be open
    resume = S.get("phase") in OPENING or S.get("phase") == "pre-unsure" or sresume''',
    '''    sresume = steady_open(ds)                            # v5: a Steady leg may be open
    presume = None if sresume else mn_prac_open(ds)      # v6.0: a practice run that was following its legs
    prac = presume is not None and not (S.get("phase") in OPENING or S.get("phase") == "pre-unsure")
    resume = S.get("phase") in OPENING or S.get("phase") == "pre-unsure" or sresume or prac''')
rep('''    if B is None:
        return say(f"LIVE {ds}: Angel One not reachable''', '''    if B is None:
        if prac:                                         # v6.0: only practice legs - no alarm, the watchdog tries again
            return log(f"{ds}: Angel One not reachable ({str(err)[:100]}) - the practice legs are followed again later")
        return say(f"LIVE {ds}: Angel One not reachable''')
rep('''        if sresume:
            return steady_resume(B, ds, open_state(ds) or st_load(ds), inst, kite)
        return resume_trade(B, ds, S, row, inst, kite)''', '''        if sresume:
            return steady_resume(B, ds, open_state(ds) or st_load(ds), inst, kite)
        if prac:                                         # v6.0: the practice legs, followed again after a restart
            log(f"MONEY PRACTICE {ds}: following the practice legs again after a restart")
            return mn_prac_watch(B, ds, presume, kite)
        return resume_trade(B, ds, S, row, inst, kite)''')
rep('''    kok = kite_ok(kite)
    say(ready_text(ds, c, cash, kok, pm, sm, mm), short=lambda: ready_short(ds, c, cash, kok, pm, sm, mm))''',
    '''    kok = kite_ok(kite)
    if mm[0] != "off" and "final" in morning_sent(ds):  # v6.0: the 9:00 message already said 'no trade today'
        log(ready_text(ds, c, cash, kok, pm, sm, mm))
        log("  (the 9:00 check already sent 'no trade today' - no ready message on Telegram)")
    else:
        say(ready_text(ds, c, cash, kok, pm, sm, mm), short=lambda: ready_short(ds, c, cash, kok, pm, sm, mm))''')

rep('''            money_run(B, ds, c, cash, inst, kite, mm)
        except Exception as e:
            if steady_open(ds):
                raise                            # an order may be out: the crash handler + watchdog take over
            say(f"LIVE {ds}: the money part stopped on an error before any order''', '''            money_run(B, ds, c, cash, inst, kite, mm)
        except Exception as e:
            if steady_open(ds):
                raise                            # an order may be out: the crash handler + watchdog take over
            if mn_prac_open(ds) is not None:     # v6.0: practice legs are being followed - the watchdog goes on
                return say(f"MONEY PRACTICE {ds}: the practice run stopped on an error ({type(e).__name__}: "
                           f"{str(e)[:120]}) - the 5-minute watchdog follows the practice legs again",
                           short=f"{EM['prac']} Practice stopped on an error - picked up again within 5 minutes")
            say(f"LIVE {ds}: the money part stopped on an error before any order''')

# ---- the ready message
rep('''    if mm[0] != "off":                                   # v5.7
        L.append(("MONEY MODE ON (real money)" if mm[0] == "real" else "money mode: dry run, no order") + " - " +
                 mn_plan(c, cash, mm) + f"; stop {float(c.get('money_stop_pct') or 5):g}% at the exchange, at "
                 f"{float(c.get('money_swap_pct') or 1):g}% profit swapped for a target order at "
                 f"{float(c.get('money_target_pct') or 3):g}%, out by {'%d:%02d' % tuple(mn_exit_at(c))}; no Steady, no "
                 f"9:20 trade - {mm[1]}")''', '''    if mm[0] != "off":                                   # v5.7
        sp_, tp_ = float(c.get("money_stop_pct") or 5), float(c.get("money_target_pct") or 3)
        L.append(("MONEY MODE ON (real money)" if mm[0] == "real" else "money mode: dry run, no order") + " - " +
                 mn_plan(c, cash, mm) + (f"; stop {sp_:g}% and target {tp_:g}% both at the exchange" if mn_dual(c) else
                                         f"; stop {sp_:g}% at the exchange, at {float(c.get('money_swap_pct') or 1):g}% "
                                         f"profit swapped for a target order at {tp_:g}%") +
                 (f", day stop {mn_daystop(c):g}%" if mn_daystop(c) > 0 else "") +
                 f", out by {'%d:%02d' % tuple(mn_exit_at(c))}; no Steady, no 9:20 trade - {mm[1]}")''')
rep('''        L.append(mn_plan(c, cash, mm))
        L.append("Steady and the 9:20 trade: off (money mode)")''', '''        L.append(mn_plan(c, cash, mm))
        L.append(("Stop + target both at the exchange" if mn_dual(c) else "Stop at the exchange, swapped at +1%") +
                 (f", day stop {mn_daystop(c):g}%" if mn_daystop(c) > 0 else ""))     # v6.0
        L.append("Steady and the 9:20 trade: off (money mode)")''')

# ---- the shared leg code
rep('''        elif x.get("phase") in ("entered", "protected"):
            p, q, a = px.get(x["sym"]) or 0.0, int(x.get("qty") or 0), float(x.get("entry_avg") or 0)''',
    '''        elif x.get("phase") in ("entered", "protected", "target"):      # v6.0: money mode's target phase too
            p, q, a = px.get(x["sym"]) or 0.0, int(x.get("qty") or 0), float(x.get("entry_avg") or 0)''')
rep('''    x.update(phase="closed", exit_reason=reason, exit_avg=a_out, net=gross - ch)
    st_save(ds, S)
    sj_save(dict(leg_row(ds, S, x), status="DONE", exit_reason=reason, exit_avg=f"{a_out:.2f}", gross_rs=f"{gross:.0f}",
                 charges_rs=f"{ch:.0f}", net_rs=f"{gross - ch:.0f}"))
    say(f"LIVE {lbl(S)} {x['sym']}: closed ({reason}) - {SIDE_TXT[side]} {q0} in at {a_in:.2f}, out at {a_out:.2f} -> "
        f"Rs{gross - ch:+,.0f} after charges", short=lambda: trade_line(x["sym"], side, a_in, a_out, gross - ch, reason))''',
    '''    ex = float(x.get("extra_net") or 0.0)                 # v6.0: both exit orders filled - the extra shares' result
    x.update(phase="closed", exit_reason=reason, exit_avg=a_out, net=gross - ch + ex, t_out=f"{now():%H:%M:%S}")
    st_save(ds, S)
    sj_save(dict(leg_row(ds, S, x), status="DONE", exit_reason=reason, exit_avg=f"{a_out:.2f}", gross_rs=f"{gross:.0f}",
                 charges_rs=f"{ch:.0f}", net_rs=f"{gross - ch + ex:.0f}"))
    say(f"LIVE {lbl(S)} {x['sym']}: closed ({reason}) - {SIDE_TXT[side]} {q0} in at {a_in:.2f}, out at {a_out:.2f} -> "
        f"Rs{gross - ch + ex:+,.0f} after charges",
        short=lambda: trade_line(x["sym"], side, a_in, a_out, gross - ch + ex, reason))''')
rep('''def st_outside(B, ds, S, x):
    """the leg's position was closed outside the bot (the app, Angel One's square-off)"""
    if x.get("tg_oid"):                                     # v5.7: money mode's target order filled meanwhile?
        o = B.kill(x["tg_oid"], "NORMAL")
        if B.st(o) == "complete":
            n, avg = filled(o)
            return st_leg_done(B, ds, S, x, "target", avg, n)
    if x.get("sl_oid"):
        o = B.kill(x["sl_oid"], "STOPLOSS")
        if B.st(o) == "complete":
            n, avg = filled(o)
            return st_leg_done(B, ds, S, x, "stop-loss order filled", avg, n)
    sweep(B, x["sym"])''', '''def st_outside(B, ds, S, x, inst=None):
    """the leg's position was closed outside the bot (the app, Angel One's square-off). v6.0: or by its own exit order
    that the order list did not show - its exit orders are cancelled and their fills counted (the trade book when the
    order list cannot be read); neither readable -> asked again for up to 10 minutes before 'closed outside' (V30)"""
    if x.get("tg_oid") or x.get("sl_oid"):
        r = mn_exits_fills(B, ds, S, x, inst or {}, None, exits_kill(B, x), "closed outside the bot")
        if r == "done":
            return None
        if r == "unknown":
            t0 = x.get("outside_t")
            if not t0:
                x["outside_t"] = t0 = now().isoformat()
                st_save(ds, S)
            if (now() - datetime.fromisoformat(t0)).total_seconds() < 600:
                return log(f"  {x['sym']}: no position, and neither Angel One's order list nor its trade book can be "
                           f"read - asked again (not 'closed outside' yet)")
            say(f"LIVE ALERT {x['sym']}: no position for 10 minutes and Angel One's order list and trade book cannot be "
                f"read - counted as closed outside the bot; CHECK THE ANGEL ONE APP")
        elif int(x.get("out_n") or 0) > 0:                # part by its own exit orders, the rest closed outside
            return st_leg_done(B, ds, S, x, "closed outside the bot", 0.0, 0)
    sweep(B, x["sym"])''')
rep('''def st_exit_leg(B, ds, S, x, inst, kite, why):
    sym, tok, side, qty = x["sym"], x["tok"], x["side"], int(x["qty"])
    if x.get("tg_oid"):''', '''def st_exit_leg(B, ds, S, x, inst, kite, why):
    sym, tok, side, qty = x["sym"], x["tok"], x["side"], int(x["qty"])
    if x.get("tg_oid") and x.get("sl_oid"):                 # v6.0 dual: both exit orders out first, their fills counted
        r = mn_exits_fills(B, ds, S, x, inst, kite, exits_kill(B, x), why)
        if r == "done":
            return None
        if r == "unknown":
            return log(f"  {sym}: the exit orders' state cannot be read now - '{why}' is tried again at the next check")
        qty = int(x["qty"])
        try:
            h = held(B, x)[0]
        except Exception:
            h = qty
        left = max(0, min(qty, h))
        if left == 0:
            if int(x.get("out_n") or 0) > 0:
                return st_leg_done(B, ds, S, x, why, 0.0, 0)
            return st_outside(B, ds, S, x, inst)
        n, avg = close_out(B, sym, tok, side, left, tick_of(inst, sym, float(x["entry_avg"])), kite, why)
        if left - n > 0:
            return st_keep_open(B, ds, S, x, inst, left - n, n, n * avg, why)
        return st_leg_done(B, ds, S, x, why, avg, n)
    if x.get("tg_oid"):''')
rep('''        if x.get("phase") in ("ordering", "unsure") and x.get("oid"):
            B.kill(x["oid"], x.get("variety") or "NORMAL")
        if x.get("tg_oid"):                               # v5.7: money mode's target order''',
    '''        if x.get("phase") in ("ordering", "unsure") and x.get("oid"):
            B.kill(x["oid"], x.get("variety") or "NORMAL")
        if x.get("tg_oid") and x.get("sl_oid"):           # v6.0 dual: both exit orders out, their fills counted
            if mn_exits_fills(B, ds, S, x, inst, None, exits_kill(B, x), "15:12 safety close") == "done":
                continue
        if x.get("tg_oid"):                               # v5.7: money mode's target order''')

# ---- money mode: sizes, plan text, picks
rep('''    if cap < 2000:
        return P
    if proof:
        return dict(P, k=2, E=cap)
    E = cap * pots_lev(c)
    if E < 2 * size:
        return dict(P, k=2, E=E)''', '''    if cap < 2000:
        return P
    ml = mn_min_leg(c)                                    # v6.0: legs of at least money_min_leg (else 1 leg; none below)
    if proof:
        return dict(P, k=2 if cap >= 2 * ml else 1 if cap >= ml else 0, E=cap)
    E = cap * pots_lev(c)
    if E < 2 * size:
        return dict(P, k=2 if E >= 2 * ml else 1 if E >= ml else 0, E=E)''')
rep('''def pots_plan_txt(c, cash, tw):
    """v5.9 pots: the 9:01 line's plan - each pot's money and legs (Shield 3 checks the market at 9:06)"""
    pr = n_money() < int(c.get("money_proof_trades") or 0)
    PV, txt = pots_now(c, base_money(c, cash)), []
    for part in ("maxp", "shield"):
        P = pot_plan(c, part, PV[part], pr)
        t = f"{PART_TXT[part]} pot {inr(PV[part])}: "
        if P["k"] <= 0:
            t += "no trade (under Rs2,000)"''', '''def pots_plan_txt(c, cash, tw, real=True):
    """v5.9 pots: the 9:01 line's plan - each pot's money and legs (Shield 3 checks the market at 9:06); v6.0: an empty
    Max+ pot with the split at 0 is left out (Shield 3 only), and a dry run sizes as the plan (no proof trades)"""
    pr = real and n_money() < int(c.get("money_proof_trades") or 0)
    PV, txt = pots_now(c, base_money(c, cash)), []
    for part in ("maxp", "shield"):
        if part == "maxp" and PV[part] <= 0 and pots_split(c) <= 0:
            continue
        P = pot_plan(c, part, PV[part], pr)
        t = f"{PART_TXT[part]} pot {inr(PV[part])}: "
        if P["k"] <= 0:
            t += "no trade (under Rs2,000)" if PV[part] < 2000 else "no trade (under the smallest leg)"''')
rep('''        return head + " - " + pots_plan_txt(c, cash, tw)''',
    '''        return head + " - " + pots_plan_txt(c, cash, tw, mm[0] == "real")''')
rep('''                        uc=0.0, lc=0.0, risk=fnum(x.get("risk")), pred=fnum(x.get("pred"))))''',
    '''                        uc=0.0, lc=0.0, risk=fnum(x.get("risk")), pred=fnum(x.get("pred")), rank=x.get("rank")))''')

# ---- the brake + the review lines
rep('''    T = mn_trades()[int(c.get("money_on_n") or 0):]
    if len(T) < n:
        return False''', '''    T = mn_trades()[int(c.get("money_on_n") or 0):]
    rv = mn_review(c, T)                                 # v6.0: the review lines (15 / 30 / 60 real trades)
    if rv:
        cfg_set(money="dry")
        say(f"LIVE ALERT {ds}: MONEY REVIEW - {rv} - money mode is back to a DRY RUN (practice), no real orders from the "
            f"next trading day. Check it with me; 'python3 live_trader.py money on' trades real money again.",
            short=lambda: f"{EM['stop']} Money REVIEW: {rv}.\\nReal trading paused (practice only from tomorrow). Send me "
                          f"this message.")
        return True
    if len(T) < n:
        return False''')

# ---- after the 9:15 settle: targets beside the stops, the opens for the signal log, the message
rep('''            st_protect(B, ds, S, x, inst, kite, int(x["qty"]), float(x["entry_avg"]))
    got = [x for x in S["legs"] if x.get("entry_avg")]
    S["phase"] = "open"
    st_save(ds, S)''', '''            st_protect(B, ds, S, x, inst, kite, int(x["qty"]), float(x["entry_avg"]))
    if S.get("dual"):                                     # v6.0: each target order beside its stop (all stops first)
        for x in S["legs"]:
            if x.get("phase") == "protected" and x.get("sl_oid") and not x.get("tg_oid") and not x.get("tg_bot"):
                try:
                    mn_add_target(B, ds, S, x, inst, kite)
                except Exception as e:
                    log(f"  {x['sym']}: the target order was not placed ({type(e).__name__}: {str(e)[:80]}) - tried "
                        f"again in the watch")
    got = [x for x in S["legs"] if x.get("entry_avg")]
    try:                                                  # v6.0: each fill vs the 9:15 open (the signal log)
        QO = aquote_many(B, [x["tok"] for x in got]) if got else {}
        for x in got:
            x["open915"] = (QO.get(str(x["tok"])) or {}).get("open") or 0.0
    except Exception:
        pass
    S["phase"] = "open"
    st_save(ds, S)''')
rep('''            f" | stop {float(S.get('sp') or 5):g}% at the exchange; at {float(S.get('swap_pct') or 1):g}% profit it is "
            f"swapped for a target order at {float(S.get('tp') or 3):g}% (and back when the price returns to the entry); "
            f"out by {eh}:{em:02d}",''', '''            (f" | stop {float(S.get('sp') or 5):g}% and target {float(S.get('tp') or 3):g}% both at the exchange (the "
             f"first to fill cancels the other)" if S.get("dual") else
             f" | stop {float(S.get('sp') or 5):g}% at the exchange; at {float(S.get('swap_pct') or 1):g}% profit it is "
             f"swapped for a target order at {float(S.get('tp') or 3):g}% (and back when the price returns to the entry)")
            + (f"; day stop -{float(S.get('daystop_pct') or 0):g}% (Rs{float(S.get('daystop_rs') or 0):,.0f})"
               if float(S.get("daystop_rs") or 0) > 0 else "") + f"; out by {eh}:{em:02d}",''')
rep('''                [f"Out by {eh}:{em:02d}"]))''',
    '''                (["Stop-loss and target both wait at the exchange"] if S.get("dual") else []) +
                [f"Out by {eh}:{em:02d}"]))''')

rep('''        say(f"LIVE MONEY {ds}: " + "; ".join(
            f"{SIDE_TXT[x['side']]} {x['qty']} {x['sym']} at {float(x['entry_avg']):.2f} - stop-loss order "
            + (f"{float(x['sl_trigger']):.2f}" if x.get("sl_trigger") else "none") + f", target {float(x['target']):.2f}"''',
    '''        say(f"LIVE MONEY {ds}: " + "; ".join(
            f"{SIDE_TXT[x['side']]} {x['qty']} {x['sym']} at {float(x['entry_avg']):.2f} - stop-loss order "
            + (f"{float(x['sl_trigger']):.2f}" if x.get("sl_trigger") else "none") +
            f", target {float(x.get('tg_px') or x['target']):.2f}"''')
rep('''                + (f"{float(x['sl_trigger']):.2f}" if x.get("sl_trigger") else "NONE") + f", target {float(x['target']):.2f})"
                + part_tag(S, x) for x in live_legs]''',
    '''                + (f"{float(x['sl_trigger']):.2f}" if x.get("sl_trigger") else "NONE") +
                f", target {float(x.get('tg_px') or x['target']):.2f})"
                + part_tag(S, x) for x in live_legs]''')
rep('''            ptxt = (f"Max+ {inr(got['maxp'], sign=True)}, Shield 3 {inr(got['shield'], sign=True)} - pots now Max+ "
                    f"{inr(new['maxp'])}, Shield 3 {inr(new['shield'])}")''',
    '''            ptxt = (f"Max+ {inr(got['maxp'], sign=True)}, Shield 3 {inr(got['shield'], sign=True)} - pots now Max+ "
                    f"{inr(new['maxp'])}, Shield 3 {inr(new['shield'])}")
            if new["maxp"] <= 0 and got["maxp"] == 0:     # v6.0: Shield 3 only
                ptxt = f"the Shield 3 pot now {inr(new['shield'])}"''')

rep('''            (f"\\nSkipped: {', '.join(t.split(':')[0].split(' ')[0] for t in notes)}" if notes else "") +
            (f"\\nShield 3 sits out today: {soff}" if soff else ""))''',
    '''            (f"\\nSkipped: {skip_txt(notes)}" if notes else "") +
            (f"\\nShield 3 sits out today: {soff}" if soff else ""))''')
rep('''        + (f"\\nShield 3 sits out today: {soff}" if soff else "")
        + "".join(f"\\n{EM['no']} {x['sym']} blocked by Angel One (exchange caution list){rep(x)}" for x in blkd)
        + (f"\\nNot placed: {', '.join(x['sym'] for x in off if x not in blkd)}" if [x for x in off if x not in blkd]
           else "")
        + (f"\\nSkipped: {', '.join(t.split(':')[0].split(' ')[0] for t in notes)}" if notes else ""))''',
    '''        + (f"\\nShield 3 sits out today: {soff}" if soff else "")
        + "".join(f"\\n{EM['no']} {x['sym']} blocked by Angel One (exchange caution list){rep(x)}" for x in blkd)
        + (f"\\nNot placed: {', '.join(x['sym'] for x in off if x not in blkd)}" if [x for x in off if x not in blkd]
           else "")
        + (f"\\nSkipped: {skip_txt(notes)}" if notes else ""))''')

# ---- the day's end (real): the day stop, the signal log
rep('''              notes=S.get("note", "")))
    pp = {}                                              # v5.8 split: each part's money today''',
    '''              notes=(S.get("note", "") + (f" day stop {S['daystop_hit']}" if S.get("daystop_hit") else "")).strip()))
    track_save(ds, "real", [track_row(ds, S, x, "real") for x in legs] + [skip_row(ds, "real", t) for t in
                                                                           S.get("skipped") or []])   # v6.0
    pp = {}                                              # v5.8 split: each part's money today''')
rep('''            + (f" | {ptxt}" if ptxt else "") + f" | all money trades so far Rs{money_net():+,.0f} ({n_money()} trades)",''',
    '''            + (f" | {ptxt}" if ptxt else "") + (f" | DAY STOP at {S['daystop_hit']}" if S.get("daystop_hit") else "")
            + f" | all money trades so far Rs{money_net():+,.0f} ({n_money()} trades)",''')
rep('''            f"\\nAll money trades so far: {inr(money_net(), sign=True)}")''',
    '''            (f"\\nDay loss limit hit at {S['daystop_hit']}" if S.get("daystop_hit") else "") +
            f"\\nAll money trades so far: {inr(money_net(), sign=True)}")''')

# ---- money_run
rep('''    def none(note):
        rec["notes"] = note
        slog(rec)
        say(f"{head}: {note}",
            short=lambda: (lambda t: f"Money: no trade today - {t}" if real else
                           f"{EM['prac']} Money practice: no trade today - {t}")(
                "no picks at 9:06 (was Kite logged in before 9:05?)" if note.startswith("no 9:06 picks") else note))
        return ""''', '''    def none(note, key=None):
        rec["notes"] = note
        slog(rec)
        if key and key in morning_sent(ds):              # v6.0: the 9:00 message already said there is no trade today
            log(f"{head}: {note} (the 9:00 message already said there is no trade today)")
            return ""
        say(f"{head}: {note}",
            short=lambda: (lambda t: f"Money: no trade today - {t}" if real else
                           f"{EM['prac']} Money practice: no trade today - {t}")(
                note.replace("no 9:06 picks by 9:06:40 - ", "no picks at 9:06: ")))
        return ""''')
rep('''        return none(f"turn of the month ({tw}) - money mode does not trade on these days")
    if now() > at(*PICK_BY):
        return none(f"ready only at {now():%H:%M:%S} - too late for the pre-open")
    if not wait_until(at(9, 6, 0)):
        return ""''', '''        return none(f"turn of the month ({tw}) - money mode does not trade on these days", key="final")
    if tw and mn_pots(c) and pots_now(c, base_money(c, cash))["maxp"] <= 0:     # v6.0: Shield 3 only
        return none(f"turn of the month ({tw}) - Shield 3 does not trade on these days", key="final")
    sk = special_skip(c, ds, get_kite() or kite)          # v6.0: the first trading day after a special session
    if sk:
        return none(sk, key="final")
    if now() > at(*PICK_BY):
        return none(f"ready only at {now():%H:%M:%S} - too late for the pre-open")
    WL = watch_list(ds)[0] if on_off(c, "money_watch") else {}       # v6.0: NSE's watch lists (passed over)
    if not wait_until(at(9, 6, 0)):
        return ""''')
rep('''    if legs is None:
        return none("no 9:06 picks by 9:06:40 (Kite logged in after 9:05? money_paper.py not ready?)")
    if not legs:
        return none("no stock to trade at 9:06" + (f" ({mn_note(ds)})" if mn_note(ds) else ""))''',
    '''    if legs is None:
        why_np, kk = no_picks_why(ds, kite)              # v6.0: the real reason
        return none(f"no 9:06 picks by 9:06:40 - {why_np}", key=kk)
    if not legs:
        why_np, kk = no_picks_why(ds, kite) if "9:06 rows" in mn_note(ds) else (mn_note(ds), "")
        return none("no stock to trade at 9:06" + (f" ({why_np})" if why_np else ""), key=kk)''')
rep('''        proof0 = n_money() < int(c.get("money_proof_trades") or 0)''',
    '''        proof0 = real and n_money() < int(c.get("money_proof_trades") or 0)     # v6.0: a dry run sizes as the plan''')
rep('''    if not parts:
        return none(f"only Rs{base_money(c, cash):,.0f} for money mode")''',
    '''    if not parts:
        return none(f"Shield 3 sits out today: {soff}" if pots and soff else
                    f"only Rs{base_money(c, cash):,.0f} for money mode")''')
rep('''        if is_blocked(blk, sym, ds, bdays):
            return f"{sym}: blocked by Angel One since {blk[sym].get('first')} (the exchange's caution list)"
        tok = (inst.get(sym) or (None,))[0]
        if not tok:
            return f"{sym} not in Angel One's list"
        if x["px"] <= 0:
            return f"{sym} has no 9:06 price"
        if minpx > 0 and x["px"] < minpx:                       # v5.6: very cheap stocks jump past their stops
            return f"{sym}: price {x['px']:.2f} is under Rs{minpx:g} (cheap stock)"
        try:
            aq = QQ.get(str(tok)) or aquote(B, tok)       # v5.8: the quotes fetched together, else one by one''',
    '''        if is_blocked(blk, sym, ds, bdays):
            return f"{sym}: blocked by Angel One since {blk[sym].get('first')} (the exchange's caution list)"
        if WL.get(sym):                                    # v6.0: on NSE's watch lists - passed over (the review)
            return f"{sym}: on NSE's watch list ({WL[sym]})"
        tok = (inst.get(sym) or (None,))[0]
        if not tok:
            return f"{sym} not in Angel One's list"
        if x["px"] <= 0:
            return f"{sym} has no 9:06 price"
        if minpx > 0 and x["px"] < minpx:                       # v5.6: very cheap stocks jump past their stops
            return f"{sym}: price {x['px']:.2f} is under Rs{minpx:g} (cheap stock)"
        try:
            aq = QQ.get(str(tok)) or aquote(B, tok)       # v5.8: the quotes fetched together, else one by one''')
rep('''    lev = float(c["leverage"])
    proof = n_money() < int(c.get("money_proof_trades") or 0)
    if proof:
        lev = min(lev, 1.0)''', '''    lev = float(c["leverage"])
    proof = real and n_money() < int(c.get("money_proof_trades") or 0)     # v6.0: a dry run practises the plan's size
    if proof:
        lev = min(lev, 1.0)''')
rep('''        if wait_until(at(9, 15, 3)):
            res, shres = [], []
            for x in ok:
                try:
                    op = aquote(B, x["tok"]).get("open") or 0.0
                except Exception:
                    op = 0.0
                fill = op > 0 and (op >= x["limit"] if x["side"] < 0 else op <= x["limit"])
                res.append(f"{x['sym']} opened {op:.2f} -> " + ("would have FILLED" if fill else "would NOT have filled"
                                                                if op > 0 else "not known"))
                shres.append(f"{x['sym']} {EM['ok']} would fill (opened {op:.2f})" if fill else
                             f"{x['sym']} {EM['no']} would not fill (opened {op:.2f})" if op > 0 else
                             f"{x['sym']}: opening price not known")
            rec["notes"] = "; ".join(res)
            slog(rec)
            say(f"{head}: " + "; ".join(res), short=lambda: f"{EM['prac']} Money practice at 9:15:\\n" + "\\n".join(shres))
        return ""''', '''        if not wait_until(at(9, 15, 3)):
            return ""
        return mn_prac_start(B, ds, c, ok, cash, cap, kite, rec, head, notes, soff, pcash)   # v6.0: to each exit''')
rep('''                    risk=x.get("risk"), pred=x.get("pred"), size_rs=round(float(x.get("size_rs") or per_leg), 2),''',
    '''                    risk=x.get("risk"), pred=x.get("pred"), rank=x.get("rank"),
                    size_rs=round(float(x.get("size_rs") or per_leg), 2),''')
rep('''             tp=float(c.get("money_target_pct") or 3), swap=True, swap_pct=float(c.get("money_swap_pct") or 1),
             max_swaps=int(c.get("money_max_swaps") or 6), exit_at=mn_exit_at(c),''',
    '''             tp=float(c.get("money_target_pct") or 3), swap=not mn_dual(c), swap_pct=float(c.get("money_swap_pct") or 1),
             max_swaps=int(c.get("money_max_swaps") or 6), exit_at=mn_exit_at(c), dual=mn_dual(c),   # v6.0
             daystop_pct=mn_daystop(c), daystop_rs=round(mn_daystop(c) / 100 * cap, 2), skipped=list(notes),''')

# ---- mn_watch: the day stop, both exit orders, the position check
rep('''        eh, em = S.get("exit_at") or (14, 0)
        why_all = "kill switch" if killed() else f"{eh}:{em:02d} exit" if now() >= at(eh, em) else None''',
    '''        eh, em = S.get("exit_at") or (14, 0)
        why_all = ("kill switch" if killed() else "day stop" if S.get("daystop_hit") else      # v6.0: the day stop
                   f"{eh}:{em:02d} exit" if now() >= at(eh, em) else None)''')
rep('''        px = st_prices(B, legs, kite)
        for x in legs:
            if x.get("phase") not in ("entered", "protected", "target"):
                continue
            if x.get("phase") == "target":                   # the resting target order is the leg's exit order
                mn_target_step(B, ds, S, x, inst, kite, px.get(x["sym"]) or 0.0, book)
                continue''', '''        px = st_prices(B, legs, kite)
        dsr = float(S.get("daystop_rs") or 0)                # v6.0: the DAY STOP (2 checks in a row, every 3 s)
        if dsr > 0 and not S.get("daystop_hit"):
            v = st_book(S, px)
            seen["dstop"] = seen.get("dstop", 0) + 1 if v is not None and v <= -dsr else 0
            if seen["dstop"] >= 2:
                S["daystop_hit"], S["daystop_at"] = f"{now():%H:%M:%S}", round(v)
                st_save(ds, S)
                say(f"LIVE MONEY {ds}: DAY STOP - the day is at Rs{v:+,.0f}, past -{float(S.get('daystop_pct') or 0):g}% "
                    f"of the morning's money (-Rs{dsr:,.0f}) - closing every leg now",
                    short=f"{EM['stop']} Money: day loss limit hit ({inr(v, sign=True)}) - closing every trade now")
                continue
        for x in legs:
            if x.get("phase") not in ("entered", "protected", "target"):
                continue
            if x.get("phase") == "target":                   # the resting target order is the leg's exit order
                mn_target_step(B, ds, S, x, inst, kite, px.get(x["sym"]) or 0.0, book)
                continue
            if x.get("tg_oid") and book is not None and mn_dual_step(B, ds, S, x, inst, kite, book):    # v6.0 dual
                continue''')
rep('''            if why is None and p > 0 and s == "trigger pending" and mn_swap_ok(S, x, p):
                mn_to_target(B, ds, S, x, inst, kite, p)    # the stop order out, the resting target order in
                continue
            if why is None and tgt and p > 0 and side * (p - tgt) >= 0:
                why = "target"''', '''            if why is None and p > 0 and s == "trigger pending" and not S.get("dual") and mn_swap_ok(S, x, p):
                mn_to_target(B, ds, S, x, inst, kite, p)    # the stop order out, the resting target order in
                continue
            if (why is None and S.get("dual") and s == "trigger pending" and not x.get("tg_oid") and not x.get("tg_bot")
                    and int(x.get("tg_tries") or 0) < 3):       # v6.0 dual: the target order beside the stop
                mn_add_target(B, ds, S, x, inst, kite)
                continue
            if why is None and tgt and p > 0 and side * (p - tgt) >= 0 and not x.get("tg_oid"):
                why = "target"''')
rep('''                    elif x.get("phase") != "unsure" and h == 0:
                        st_outside(B, ds, S, x)
                except Exception as e:
                    log(f"  position check failed: {e}")
        nap(POLL)
    if not any(x.get("phase") in LEG_OPEN for x in S["legs"]):
        mn_end(B, ds, S)''', '''                    elif x.get("phase") != "unsure" and h == 0:
                        st_outside(B, ds, S, x, inst)
                except Exception as e:
                    log(f"  position check failed: {e}")
        nap(POLL)
    if not any(x.get("phase") in LEG_OPEN for x in S["legs"]):
        mn_end(B, ds, S)''')

# ---- status / check
rep('''    print(f"  MONEY MODE (v5.9): {mm[0].upper()} - {mm[1]} | " + (''',
    '''    print(f"  MONEY MODE ({VERSION}): {mm[0].upper()} - {mm[1]} | " + (''')
rep('''    for x in st_load(ds, "money").get("legs") or []:
        print(f"    today {SIDE_TXT.get(x.get('side'), '?'):<5} {x.get('sym', ''):<12} {x.get('phase', ''):<9} "
              f"{x.get('qty0') or x.get('qty_ordered', '')} in {x.get('entry_avg', '')} out {x.get('exit_avg', '')} "
              f"{x.get('exit_reason', '') or x.get('note', '')}"[:150])''',
    '''    print(f"    v6.0: legs of at least Rs{mn_min_leg(c):,.0f} | day stop " + (f"{mn_daystop(c):g}% of the morning's money"
          if mn_daystop(c) > 0 else "OFF") + " | exits: " + ("stop + target both at the exchange" if mn_dual(c) else
          "the v5.9 swap at +1%") + " | review lines " + ("ON" if on_off(c, "money_review") else "OFF") +
          " | NSE watch list skip " + ("ON" if on_off(c, "money_watch") else "OFF") + " | special-session skip " +
          ("ON" if on_off(c, "money_special") else "OFF"))
    n_, w_, a_, t_ = track_stats("dry")
    if n_:
        print(f"    practice so far: {n_} trades, {w_} won, Rs{t_:+,.0f}" + (f", avg {a_:+.2f}% a trade" if a_ is not None
              else "") + " ('python3 live_trader.py money track' for more)")
    MS = st_load(ds, "money")
    for x in MS.get("legs") or []:
        print(f"    today{' (practice)' if MS.get('mode') == 'dry' else ''} {SIDE_TXT.get(x.get('side'), '?'):<5} "
              f"{x.get('sym', ''):<12} {x.get('phase', ''):<9} {x.get('qty0') or x.get('qty_ordered') or x.get('qty', '')} "
              f"in {x.get('entry_avg') or x.get('entry', '')} out {x.get('exit_avg') or x.get('exit_px', '')} "
              f"{x.get('exit_reason', '') or x.get('note', '')}"[:170])''')
rep('''    print(f"  MONEY MODE (v5.9): {mm[0]} - {mm[1]}" + (''', '''    print(f"  MONEY MODE ({VERSION}): {mm[0]} - {mm[1]}" + (''')
rep('''                      ("money_paper.py evening", "money AI 19:20 (paper results, price bands)")):''',
    '''                      ("money_paper.py evening", "money AI 19:20 (paper results, price bands)"),
                      ("live_trader.py morning", "morning checks 8:30 / 8:50 / 9:00 (v6.0)")):''')

# ---- commands
rep('''    if mode == "money":                                     # v5.7
        v = (argv[2] if len(argv) > 2 else "").strip().lower()''', '''    if mode == "setup60":                                   # v6.0: the agreed settings (the outside review) in one go
        if os.path.exists(CFG) and not jread(CFG):
            sys.exit("data/live/live.json is not readable - nothing changed")
        if not cfg_set(money_pots="on", money_pots_split=0.0, money_pots_lev=1.0, money_pots_warn_loss_pct=15.0,
                       money_daystop_pct=4.0, money_dual="on", money_watch="on", money_special="on", money_review="on",
                       money_min_leg=10000.0, money_v60=f"{now():%Y-%m-%d %H:%M}"):
            sys.exit("data/live/live.json is not readable - nothing changed")
        pots_save(dict(done=f"{now():%Y-%m-%d}", reset=f"{now():%Y-%m-%d %H:%M}", hist=[]))
        c = cfg()
        m, why = money_mode(c)
        return say(f"LIVE: v6.0 settings - money mode {m.upper()} ({why}); Shield 3 only (Max+ 0%), {pots_lev(c):g}x, legs "
                   f"of at least Rs{mn_min_leg(c):,.0f}, day stop {mn_daystop(c):g}%, stop + target both at the exchange, "
                   f"brake {mn_lossp(c):g}% + review lines, NSE watch list skipped, no trade the first day after a special "
                   f"session - from the next trading day",
                   short=f"{EM['ok']} Bot v6.0 set: Shield 3 only, {pots_lev(c):g}x, day stop {mn_daystop(c):g}%, stop + "
                         f"target both at the exchange - money mode {m}")
    if mode == "money":                                     # v5.7
        v = (argv[2] if len(argv) > 2 else "").strip().lower()
        if v == "track":                                    # v6.0
            return track_report()
        if v == "lev":                                      # v6.0
            w = (argv[3] if len(argv) > 3 else "").strip().lower().rstrip("x")
            try:
                val = float(w)
                good = 0.5 <= val <= 5.0
            except ValueError:
                good = False
            if not good:
                sys.exit("use: python3 live_trader.py money lev 1 (each pot's money x this, 0.5-5)")
            if not cfg_set(money_pots_lev=val):
                sys.exit("data/live/live.json is not readable - nothing changed")
            return say(f"LIVE: money mode leverage {val:g}x - each pot trades its money x {val:g} (Rs30,000 -> about "
                       f"Rs{30000 * val:,.0f} a day in 2 sells)" + (" | the review: more than 1x only once the practice "
                                                                    "fills match the test" if val > 1 else "") +
                       " - from the next trading day")
        if v in ("daystop", "minleg"):                      # v6.0
            w = (argv[3] if len(argv) > 3 else "").strip().lower().rstrip("%").replace(",", "")
            try:
                val = 0.0 if w == "off" else float(w)
                good = val == 0.0 or ((0.5 <= val <= 20.0) if v == "daystop" else (1000.0 <= val <= 500000.0))
            except ValueError:
                good = False
            if not good:
                sys.exit("use: python3 live_trader.py money daystop 4 (% of the morning's money, 0.5-20) | money daystop "
                         "off" if v == "daystop" else "use: python3 live_trader.py money minleg 10000 (rupees) | money "
                                                      "minleg off")
            if not cfg_set(**({"money_daystop_pct": val} if v == "daystop" else {"money_min_leg": val})):
                sys.exit("data/live/live.json is not readable - nothing changed")
            return say((("LIVE: money mode day stop " + (f"{val:g}% - every leg closes once the day is down {val:g}% of "
                                                          f"the morning's money" if val > 0 else "OFF"))
                        if v == "daystop" else ("LIVE: money mode smallest leg " + (
                            f"Rs{val:,.0f} - a pot too small for 2 such legs trades 1" if val > 0 else "OFF")))
                       + " - from the next trading day")
        if v in ("dual", "watch", "review"):                # v6.0
            w = (argv[3] if len(argv) > 3 else "").strip().lower()
            if w not in ("on", "off"):
                sys.exit(f"use: python3 live_trader.py money {v} on | money {v} off")
            if not cfg_set(**{f"money_{v}": w}):
                sys.exit("data/live/live.json is not readable - nothing changed")
            txt = {"dual": ("stop + target BOTH at the exchange (the first to fill cancels the other)",
                            "the v5.9 way: the stop is swapped for the target at +1% profit"),
                   "watch": ("stocks on NSE's watch lists (GSM / ASM / ESM / insolvency) are passed over",
                             "NSE's watch lists are not checked"),
                   "review": ("the review lines are on (-0.65% / 15, -0.34% / 30, -0.05% / 60 real trades -> practice + "
                              "alert)", "the review lines are off")}[v]
            return say(f"LIVE: money mode {v} {w.upper()} - " + (txt[0] if w == "on" else txt[1]) +
                       " - from the next trading day")
        if v == "special":                                  # v6.0
            w = (argv[3] if len(argv) > 3 else "").strip().lower()
            c = cfg()
            if w in ("on", "off"):
                if not cfg_set(money_special=w):
                    sys.exit("data/live/live.json is not readable - nothing changed")
                return say(f"LIVE: money mode special-session skip {w.upper()}" + (
                    " - no trade on the first trading day after a special session (Muhurat, weekend sessions)"
                    if w == "on" else "") + " - from the next trading day")
            if w == "add":
                d = (argv[4] if len(argv) > 4 else "").strip()
                try:
                    datetime.strptime(d, "%Y-%m-%d")
                except ValueError:
                    sys.exit("use: python3 live_trader.py money special add 2027-11-07 (the special session's date)")
                if not cfg_set(money_special_days=sorted({str(z) for z in (c.get("money_special_days") or [])} | {d})):
                    sys.exit("data/live/live.json is not readable - nothing changed")
                return say(f"LIVE: special session {d} added - money mode sits out the first trading day after it")
            if w == "list":
                ds = f"{now():%Y-%m-%d}"
                k = get_kite()
                k = k if kite_ok(k) else None
                sp = special_days(ds, k, back=40)
                print("special sessions in the last 40 days" + (" (Kite + known dates)" if k else " (known dates only: "
                                                                 "Kite not logged in)") + ": " +
                      (", ".join(f"{d} ({w2})" for d, w2 in sorted(sp.items())) or "none"))
                print(f"known: {', '.join(sorted(SPECIAL))}; added: "
                      f"{', '.join(str(z) for z in (c.get('money_special_days') or [])) or 'none'}")
                print(f"today: {special_skip(c, ds, k) or 'no skip'}")
                return None
            sys.exit("use: python3 live_trader.py money special on | off | add 2027-11-07 | list")''')
rep('''            sys.exit("use: python3 live_trader.py money off | dry | on | grow on | grow off | smart on | smart off | "
                     "target 3 | exit 14:00 | tom on | tom off | minpred 0.1 | minpred off | sai60 30000 | sai60 off | pots on | "
                     "pots off | pots split 50 | pots reset")''',
    '''            sys.exit("use: python3 live_trader.py money off | dry | on | grow on | grow off | smart on | smart off | "
                     "target 3 | exit 14:00 | tom on | tom off | minpred 0.1 | minpred off | sai60 30000 | sai60 off | pots on | "
                     "pots off | pots split 50 | pots reset | lev 1 | daystop 4 | daystop off | dual on | dual off | track | "
                     "watch on | watch off | special on | special off | special add 2027-11-07 | special list | "
                     "minleg 10000 | review on | review off")''')
rep('''    fn = {"drill": drill, "live": live, "watchdog": lambda: live(watchdog=True), "close": close_run,
          "status": status, "check": check}.get(mode)
    if fn is None:
        sys.exit("use: live | watchdog | close | check | drill | status | stop | start | pre off|dry|auto | "
                 "steady off|dry|on | daystop <percent>|off | t920 on|off | minprice <rupees>|off | "
                 "money off|dry|on | money grow on|off")''', '''    fn = {"drill": drill, "live": live, "watchdog": lambda: live(watchdog=True), "close": close_run,
          "status": status, "check": check, "morning": morning_check}.get(mode)        # v6.0: morning
    if fn is None:
        sys.exit("use: live | watchdog | close | check | drill | status | morning | setup60 | stop | start | "
                 "pre off|dry|auto | steady off|dry|on | daystop <percent>|off | t920 on|off | minprice <rupees>|off | "
                 "money off|dry|on | money grow on|off | money lev|daystop|dual|track|watch|special|minleg|review ...")''')

# ---- the new functions, before the order drill
rep('''# ---------------------------------------------------------------- the order drill''',
    block.rstrip("\n") + "\n\n\n# ---------------------------------------------------------------- the order drill")

out = src
for old, new, n in R:
    k = out.count(old)
    if k != n:
        sys.exit(f"MISMATCH ({k} found, {n} wanted): {old[:110]!r}")
    out = out.replace(old, new)
open(DST, "w", encoding="utf-8").write(out)
print(f"{len(R)} changes OK -> {DST} ({len(out.encode()):,} bytes, sha {hashlib.sha256(out.encode()).hexdigest()[:12]})")
