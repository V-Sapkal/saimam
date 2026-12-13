#!/usr/bin/env python3
"""dual_test.py v1.0 (2026-12-14) - THE 1-SHARE REAL-MONEY TEST of v6.0's two exit orders at Angel One (about Rs12 in
charges: Angel One's Rs5 minimum a fill + GST). Run it only after you have said OK in the chat, on a trading day
between 14:05 and 15:00 (after money mode's 14:00 close, so the live bot is never slowed: Angel One allows one price call a
second for the whole account):
    python3 dual_test.py           shows what it would do (no order)
    python3 dual_test.py yes       does it with 1 share of SBIN      python3 dual_test.py yes NHPC   (another stock)
What it does: short-sells 1 share at a price that fills at once -> puts the stop-loss BUY order (trigger 5% over, like
money mode) AND the target BUY order (3% under) at the exchange, side by side, as v6.0 does -> checks Angel One shows
both as working (trigger pending / open) and what margin each took -> cancels both -> buys the share back -> checks
the position is 0. If anything goes wrong it cancels its own orders and closes its own share; if even that fails it
says so on Telegram (then close it in the Angel One app). It counts its own share from its own order fills, and never
touches the live bot's stocks, orders or files. Results: data/dualtest/dual_test_<date>_<time>.json + Telegram."""
import json
import os
import sys
from datetime import timedelta

SAI = os.environ.get("SAI", "/root/sai")
sys.path.insert(0, SAI)
import live_trader as LT                                            # noqa: E402  (the bot's own broker code)

DEF_SYM = "SBIN"
DT = f"{SAI}/data/dualtest"


def rms(B):
    """Angel One's funds view, every number in it (net = the margin still free)"""
    d = (B.call("rmsLimit") or {}).get("data") or {}
    out = {}
    for k, v in d.items():
        try:
            out[k] = float(v)
        except (TypeError, ValueError):
            pass
    if "net" not in out:
        raise RuntimeError("funds not readable")
    return out


def bot_syms(ds):
    """every stock named in the live bot's day files (real legs and practice legs)"""
    out = set()

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k in ("sym", "stock") and isinstance(v, str) and v:
                    out.add(v.upper())
                else:
                    walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    for f in (f"{LT.OUT}/money_{ds}.json", f"{LT.OUT}/steady_{ds}.json", f"{LT.OUT}/state_{ds}.json"):
        walk(LT.jread(f))
    return out


def bot_open(ds):
    """the live bot's legs that are not closed yet (real or practice)"""
    out = []
    for f in (f"{LT.OUT}/money_{ds}.json", f"{LT.OUT}/steady_{ds}.json"):
        for x in LT.jread(f).get("legs") or []:
            if isinstance(x, dict) and (x.get("phase") in LT.LEG_OPEN or x.get("phase") == "sim"):
                out.append(f"{x.get('sym')} {x.get('phase')}")
    ph = LT.jread(f"{LT.OUT}/state_{ds}.json").get("phase")
    if ph in LT.OPENING:
        out.append(f"the 9:20 trade {ph}")
    return ", ".join(out)


def run(argv):
    yes = any(a.lower() == "yes" for a in argv)
    sym = next((a.upper() for a in argv if a.lower() != "yes"), DEF_SYM)
    t = LT.now()
    ds = f"{t:%Y-%m-%d}"
    if not hasattr(LT, "kill_count"):
        sys.exit("this test needs live_trader v6.0 - install v6.0 first. Nothing done.")
    c = LT.cfg()
    eh, em = LT.mn_exit_at(c)
    start = LT.at(eh, em) + timedelta(minutes=5)
    if t.weekday() >= 5 or ds in LT.HOLIDAYS or not start <= t <= LT.at(15, 0):
        sys.exit(f"Run it on a trading day between {start:%H:%M} and 15:00 (after the bot's {eh}:{em:02d} close). "
                 f"Nothing done.")
    if sym in bot_syms(ds):
        sys.exit(f"{sym} is one of the live bot's stocks today - pick another: python3 dual_test.py yes NHPC")
    busy = bot_open(ds)
    if busy:
        sys.exit(f"the live bot still has an open leg ({busy}) - try again once it is closed. Nothing done.")
    sp, tp = float(c.get("money_stop_pct") or 5), float(c.get("money_target_pct") or 3)
    R = dict(date=ds, started=f"{t:%H:%M:%S}", stock=sym, real=yes, steps=[], margin={}, passed=False, both=False)

    def step(name, good, msg):
        R["steps"].append([name, bool(good), msg])
        print(f"  {'OK  ' if good else 'FAIL'} {name}: {msg}", flush=True)
    print(f"DUAL EXIT TEST {ds} {t:%H:%M} - {'REAL ORDERS, 1 share of ' + sym if yes else 'what it would do (no order)'}")
    try:
        B = LT.Broker(LT.get_api())
        m0 = rms(B)
        cash0 = m0["net"]
    except Exception as e:
        sys.exit(f"Angel One login / funds not readable: {str(e)[:120]} - nothing done")
    inst = LT.instruments()
    if sym not in inst:
        sys.exit(f"{sym} is not in Angel One's NSE list - nothing done")
    tok = inst[sym][0]
    try:
        q = B.quote(tok)
        n0 = B.netqty(sym)
        mine = [o for o in B.book() if o.get("tradingsymbol") == f"{sym}-EQ" and B.st(o) in ("open", "trigger pending")]
    except Exception as e:
        sys.exit(f"Angel One price / positions / orders not readable: {str(e)[:120]} - nothing done")
    ltp = q["ltp"]
    if ltp <= 0 or ltp > 3000:
        sys.exit(f"{sym}'s price {ltp:.2f}: pick a stock between Rs1 and Rs3,000 - nothing done")
    if n0 != 0 or mine:
        sys.exit(f"you already have {n0} {sym} intraday or {len(mine)} working {sym} order(s) - pick another stock")
    tick = LT.tick_of(inst, sym, ltp * (1 + sp / 100))
    uc = LT.rt(q["uc"], tick, "down") if q["uc"] else 0.0
    lc = LT.rt(q["lc"], tick, "up") if q["lc"] else 0.0
    est = LT.charges(ltp, ltp)
    print(f"  {sym} {ltp:.2f} (bid {q['bid']:.2f} / ask {q['ask']:.2f}), cash Rs{cash0:,.0f}; stop {sp:g}% over, target "
          f"{tp:g}% under the fill; about Rs{max(est, 1):.0f} in charges")
    if not yes:
        print("  Not done. To run it for real (only after you said OK in the chat): python3 dual_test.py yes" +
              ("" if sym == DEF_SYM else f" {sym}"))
        return R
    os.makedirs(DT, exist_ok=True)
    pos, oids, closed_ok = 0, [], None              # pos = OUR share count from OUR fills (short = -1)
    try:
        px = LT.rt(min(q["bid"] or ltp, ltp) * 0.995, tick, "down")
        px = max(px, lc) if lc else px
        oid, why = B.place(LT.ticket(sym, tok, "SELL", 1, px))
        if not oid:
            step("1 short-sell 1 share", False, f"Angel One refused it: {why}")
            return R
        oids.append((oid, "NORMAL"))
        o = B.wait(oid, ("complete",), 15)
        if B.st(o) == "complete":
            st = "complete"
            n, avg = LT.filled(o)
            if n == 0:
                n, avg, _ = LT.fills_known(B, oid)
        else:
            st, n, avg = LT.kill_count(B, oid, "NORMAL")
        pos -= n
        if n == 0:
            if st not in LT.DONE:
                step("1 short-sell 1 share", False, f"order {oid} is '{st}' and could not be cancelled")
                LT.say(f"DUAL TEST ALERT: the 1-share {sym} short order {oid} is '{st}' and could not be cancelled - "
                       f"CHECK THE ANGEL ONE APP (cancel it, or buy the share back)")
            else:
                step("1 short-sell 1 share", False, f"not filled in 15 s (limit {px:.2f}, status '{st}') - cancelled, "
                                                    f"nothing bought or sold")
            return R
        step("1 short-sell 1 share", True, f"filled at {avg:.2f} (order {oid})")
        R["fill_in"] = avg
        m1 = rms(B)
        trig = LT.rt(avg * (1 + sp / 100), tick, "up")
        slim = LT.rt(trig * (1 + LT.STOP_ROOM), tick, "up")
        if uc:
            trig, slim = min(trig, round(uc - tick, 2)), min(slim, uc)
        oid_s, why = B.place(LT.ticket(sym, tok, "BUY", 1, slim, trigger=trig))
        o_s = B.wait(oid_s, ("trigger pending",), 10) if oid_s else None
        if oid_s:
            oids.append((oid_s, "STOPLOSS"))
        s_s = B.st(o_s)
        step("2 stop-loss BUY order", s_s == "trigger pending",
             f"order {oid_s}: '{s_s}' (trigger {trig:.2f}, limit {slim:.2f}) {(o_s or {}).get('text', '')}".strip()
             if oid_s else f"Angel One refused it: {why}")
        m2 = rms(B)
        glim = LT.rt(avg * (1 - tp / 100), LT.tick_of(inst, sym, avg), "up")
        glim = max(glim, lc) if lc else glim
        oid_g, why = B.place(LT.ticket(sym, tok, "BUY", 1, glim))
        o_g = B.wait(oid_g, ("open",), 10) if oid_g else None
        if oid_g:
            oids.append((oid_g, "NORMAL"))
        s_g = B.st(o_g)
        step("3 target BUY order beside it", s_g == "open",
             f"order {oid_g}: '{s_g}' (limit {glim:.2f}) {(o_g or {}).get('text', '')}".strip()
             if oid_g else f"Angel One refused it: {why}")
        m3 = rms(B)
        R["margin"] = dict(short=round(m0["net"] - m1["net"], 2), stop=round(m1["net"] - m2["net"], 2),
                           target=round(m2["net"] - m3["net"], 2))
        R["rms"] = [m0, m1, m2, m3]
        R["both"] = s_s == "trigger pending" and s_g == "open"
        if R["both"]:
            LT.nap(10)
            rows = {str(o.get("orderid")): o for o in B.book()}
            still = [B.st(rows.get(str(x))) for x in (oid_s, oid_g)]
            step("4 both still working after 10 s", still == ["trigger pending", "open"],
                 f"stop '{still[0]}', target '{still[1]}'")
    except Exception as e:
        step("error", False, f"{type(e).__name__}: {str(e)[:120]} - cancelling and closing")
    finally:
        if pos != 0 or len(oids) > 1:
            for oid, var in reversed(oids[1:]):
                try:
                    st, n, a = LT.kill_count(B, oid, var)
                except Exception as e:
                    st, n, a = f"error {type(e).__name__}", 0, 0.0
                pos += n
                kind = "stop" if var == "STOPLOSS" else "target"
                step(f"5 {kind} order cancelled", st == "cancelled" or (st == "complete" and n > 0),
                     f"order {oid}: '{st}'" + (f", it bought {n} at {a:.2f}" if n else ""))
                if st not in LT.DONE:
                    LT.say(f"DUAL TEST ALERT: the {kind} order {oid} ({sym}) is '{st}' and could not be cancelled - "
                           f"CHECK THE ANGEL ONE APP")
            closed_ok = close_mine(B, sym, tok, tick, uc, lc, pos, R, step, R.get("fill_in") or ltp)
    return R


def close_mine(B, sym, tok, tick, uc, lc, pos, R, step, hint):
    """close OUR share(s): a marketable limit, up to 6 tries with fresh prices (no price -> the last one +/- 2%);
    then the position is checked"""
    for k in range(6):
        if pos == 0:
            break
        side = "BUY" if pos < 0 else "SELL"
        try:
            try:
                q = B.quote(tok)
                ref, room = ((q["ask"] or q["ltp"]) if side == "BUY" else (q["bid"] or q["ltp"])), 0.005
                hint = q["ltp"] or hint
            except Exception as e:
                ref, room = hint, 0.02
                LT.log(f"  no price now ({str(e)[:60]}) - closing at the last price {hint:.2f} +/- 2%")
            px = LT.rt(ref * (1 + room if side == "BUY" else 1 - room), tick, "up" if side == "BUY" else "down")
            px = min(px, uc) if (uc and side == "BUY") else max(px, lc) if (lc and side == "SELL") else px
            oid, why = B.place(LT.ticket(sym, tok, side, abs(pos), px))
            if not oid:
                LT.log(f"  close {side} refused: {why}")
                LT.nap(2)
                continue
            o = B.wait(oid, ("complete",), 10)
            if B.st(o) != "complete":
                st, n, a = LT.kill_count(B, oid, "NORMAL")
                if st not in LT.DONE:
                    LT.say(f"DUAL TEST ALERT: the closing order {oid} ({sym}) is '{st}' and could not be cancelled - "
                           f"CHECK THE ANGEL ONE APP")
            else:
                n, a = LT.filled(o)
                if n == 0:
                    n, a, _ = LT.fills_known(B, oid)
            pos += n if side == "BUY" else -n
            if n:
                R.setdefault("fill_out", a)
        except Exception as e:
            LT.log(f"  close try {k + 1}: {type(e).__name__}: {str(e)[:80]}")
            LT.nap(2)
    net = None
    for _ in range(3):
        try:
            net = B.netqty(sym)
            if net == 0:
                break
        except Exception:
            pass
        LT.nap(2)
    good = pos == 0 and net == 0
    step("6 position after the test", good, f"net {net} {sym} (the test's own count: {pos})")
    if not good:
        LT.say(f"DUAL TEST ALERT: {sym} " + (f"is not flat after the test (net {net}, the test's own count {pos}) - "
               f"CLOSE IT IN THE ANGEL ONE APP (intraday, {sym})" if net is not None else
               f"position could not be read after the test (the test's own count: {pos}) - CHECK THE ANGEL ONE APP "
               f"(intraday, {sym}) and close anything left"))
    return good


def report(R):
    if not R.get("real"):
        return
    st = R["steps"]
    R["passed"] = bool(st) and all(s[1] for s in st)
    R["ended"] = f"{LT.now():%H:%M:%S}"
    try:
        with open(f"{DT}/dual_test_{R['date']}_{R['started'].replace(':', '')}.json", "w") as fh:
            json.dump(R, fh, indent=1)
    except Exception as e:
        print(f"  (result file not written: {type(e).__name__})")
    m = R.get("margin") or {}
    head = (f"DUAL TEST {R['stock']} (1 share, real): " +
            ("Angel One TOOK BOTH exit orders - stop-loss waiting + target waiting side by side" if R.get("both") else
             "Angel One did NOT take both exit orders") +
            (f". Margin: short Rs{m.get('short', 0):,.2f}, stop Rs{m.get('stop', 0):,.2f}, target Rs{m.get('target', 0):,.2f}"
             if m else "") +
            (f". In {R['fill_in']:.2f}, out {R['fill_out']:.2f}" if R.get("fill_in") and R.get("fill_out") else "") +
            (". All steps OK, position 0." if R["passed"] else ". Not all steps OK - see the lines."))
    print("\n" + head, flush=True)
    LT.tg(head + "\n" + "\n".join(f"{'OK' if g else 'FAIL'} {n}: {msg}" for n, g, msg in st))


if __name__ == "__main__":
    report(run(sys.argv[1:]))
