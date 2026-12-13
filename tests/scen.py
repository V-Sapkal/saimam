"""v6.0 scenarios on the fake broker: python3 scen.py <name>  ->  PASS <name> | FAIL <name>: why"""
import csv
import json
import os
import sys
import traceback
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fakes as F                                    # noqa: E402
from fakes import SIM, T, path                       # noqa: E402

MON = date(2026, 12, 14)                             # a normal Monday (the Friday before: 11 Dec)
CHECKS = []


def ok(cond, what):
    CHECKS.append((bool(cond), what))
    if not cond:
        raise AssertionError(what)


def market(a_path=None, b_path=None, c_path=None, a_open=103.5, b_open=204.5, c_open=51.2):
    return {"AAA": dict(tok=11, pc=100.0, pre=103.0, open=a_open, path=a_path or path([("9:15", a_open)])),
            "BBB": dict(tok=22, pc=200.0, pre=204.0, open=b_open, path=b_path or path([("9:15", b_open)])),
            "CCC": dict(tok=33, pc=50.0, pre=51.0, open=c_open, path=c_path or path([("9:15", c_open)]))}


PICKS = [dict(sym="AAA", px906=103.0, gap906=3.0, pred=0.8, risk=0.1),
         dict(sym="BBB", px906=204.0, gap906=2.0, pred=0.6, risk=0.1),
         dict(sym="CCC", px906=51.0, gap906=2.0, pred=0.3, risk=0.1)]


def setup(name, day=MON, mk=None, money="dry", cash=0.0, kite_ok=True, candles=None, picks=True, ready=True,
          rows=True, extra_cfg=None):
    root = F.sandbox(name, day)
    ds = f"{day:%Y-%m-%d}"
    mk = mk or market()
    api = F.FakeAPI(mk)
    api.cash = cash
    kite = {"k": F.FakeKite(kite_ok, candles)}
    F.scrip(root, mk, day)
    cfgd = {"money": money, "steady": "off", "t920": "off", "money_pots": "on", "money_pots_split": 50.0,
            "money_pots_lev": 4.75, "preopen": "off"}
    cfgd.update(extra_cfg or {})
    json.dump(cfgd, open(f"{root}/data/live/live.json", "w"))
    if money == "on":
        json.dump({"passed": True, "when": "2026-12-01 09:16"}, open(f"{root}/data/live/drill_ok.json", "w"))
        json.dump({"passed": True, "when": "2026-12-01 09:02"}, open(f"{root}/data/live/preopen_drill.json", "w"))
    if picks:
        F.picks(root, ds, PICKS if picks is True else picks)
    if rows:
        F.morning_rows(root, ds, [("AAA", 0.4), ("BBB", 0.5), ("CCC", 0.3)])
    if ready:
        F.ready_pkl(root, ds if ready is True else ready)
    LT = F.load_lt(root, api, kite)
    SIM["t"] = T(20, 0, day=day - timedelta(days=1))
    LT.main(["lt", "setup60"])                       # the install step
    F.TG.clear()
    return root, ds, api, kite, LT


def run(LT, t, *argv):
    SIM["t"] = t
    return LT.main(["lt", *argv])


def track(root):
    try:
        return list(csv.DictReader(open(f"{root}/data/live/money_track.csv")))
    except FileNotFoundError:
        return []


def jrows(root):
    try:
        return list(csv.DictReader(open(f"{root}/data/live/money_journal.csv")))
    except FileNotFoundError:
        return []


def state(root, ds):
    return json.load(open(f"{root}/data/live/money_{ds}.json"))


def tgs():
    return F.tg_text()


def working(api):
    return [o for o in api.orders.values() if o["status"] in ("open", "trigger pending")]


def net_pos(api):
    return {s["tradingsymbol"]: int(s["netqty"]) for s in api.position()["data"]}


# ================================================================ PRACTICE
def p1_practice_day():
    """practice: AAA hits the target, BBB out at 14:00; track rows, money_log, one day message"""
    a = path([("9:15", 103.5), ("10:00", 101.0), ("10:30", 100.0), ("14:00", 99.0)])
    b = path([("9:15", 204.5), ("12:00", 203.0), ("14:00", 203.5)])
    root, ds, api, kite, LT = setup("p1", mk=market(a, b))
    c = LT.cfg()
    ok(c["money_pots_split"] == 0.0 and c["money_pots_lev"] == 1.0 and c["money_daystop_pct"] == 4.0, "setup60 values")
    run(LT, T(9, 1), "live")
    S = state(root, ds)
    ok(S["mode"] == "dry" and S["phase"] == "closed", f"practice state closed ({S.get('phase')})")
    L = {x["sym"]: x for x in S["legs"]}
    ok(set(L) == {"AAA", "BBB"}, f"Shield's 2 legs {set(L)}")
    ok(L["AAA"]["qty"] == 145 and L["BBB"]["qty"] == 73, f"2 x Rs15k sizes {L['AAA']['qty']} {L['BBB']['qty']}")
    ok(L["AAA"]["exit_reason"] == "target" and abs(L["AAA"]["exit_px"] - 103.5 * 0.97) < 0.01, "AAA target")
    ok(L["BBB"]["exit_reason"] == "14:00 exit" and L["BBB"]["t_out"].startswith("14:00"), "BBB 14:00")
    tr = [r for r in track(root) if r["status"] == "traded"]
    ok(len(tr) == 2 and all(r["mode"] == "dry" for r in tr), "2 practice track rows")
    ok(all(r["open915"] and r["px906"] and r["forecast"] and r["exit_time"] for r in tr), "track fields filled")
    ok(not working(api) and not api.trades, "no order ever placed in practice")
    t = tgs()
    ok("Practice today (no real orders)" in t and "AAA: target hit" in t, "the practice day message")
    ok("Money practice at 9:15" in t and "Followed to the exit" in t, "the 9:15 practice message")
    ok("2 sells of about Rs15,000" in t and "Max+" not in t.split("Money practice at 9:15")[0], "ready: Shield only")


def p2_practice_daystop():
    """practice: both legs run up 4.3% -> the day stop closes both before their 5% stops"""
    a = path([("9:15", 103.5), ("10:30", 107.9), ("14:00", 107.9)])
    b = path([("9:15", 204.5), ("10:30", 213.3), ("14:00", 213.3)])
    root, ds, api, kite, LT = setup("p2", mk=market(a, b))
    run(LT, T(9, 1), "live")
    S = state(root, ds)
    ok(S.get("daystop_hit"), "practice day stop hit")
    ok(all(x["exit_reason"] == "day stop" for x in S["legs"] if x.get("entry")), "both closed by the day stop")
    ok(S["daystop_at"] <= -1200, f"day at {S['daystop_at']}")
    ok("Day loss limit hit" in tgs(), "message says day loss limit")


def p3_practice_nofill():
    """practice: AAA opens under its limit -> not filled (track 'not filled'); BBB followed"""
    root, ds, api, kite, LT = setup("p3", mk=market(a_open=97.0))
    run(LT, T(9, 1), "live")
    S = state(root, ds)
    L = {x["sym"]: x for x in S["legs"]}
    ok(L["AAA"]["phase"] == "nofill", "AAA not filled")
    ok(L["BBB"]["exit_reason"] == "14:00 exit", "BBB to 14:00")
    st = {r["stock"]: r["status"] for r in track(root)}
    ok(st.get("AAA") == "not filled" and st.get("BBB") == "traded", f"track statuses {st}")


def p4_practice_resume():
    """practice: the run dies at 11:00, the 11:05 watchdog follows the legs on to 14:00"""
    a = path([("9:15", 103.5), ("12:00", 100.0), ("14:00", 100.0)])
    root, ds, api, kite, LT = setup("p4", mk=market(a))
    real = LT.st_prices
    boom = {"n": 0}

    def st_prices(B, legs, kite):
        if SIM["t"] >= T(11, 0) and not boom["n"]:
            boom["n"] = 1
            raise RuntimeError("test crash")
        return real(B, legs, kite)
    LT.st_prices = st_prices
    run(LT, T(9, 1), "live")
    S = state(root, ds)
    ok(S["phase"] != "closed" and any(x.get("phase") == "sim" for x in S["legs"]), "open practice after the crash")
    ok("Practice stopped on an error - picked up again within 5 minutes" in tgs(), "crash message")
    n0 = len(F.TG)
    run(LT, T(11, 5), "watchdog")
    S = state(root, ds)
    ok(S["phase"] == "closed", "practice finished after the watchdog")
    L = {x["sym"]: x for x in S["legs"]}
    ok(L["AAA"]["exit_reason"] == "target", "AAA target after the restart")
    ok(len(F.TG) - n0 == 1, f"only the day message after the restart ({len(F.TG) - n0})")


def p5_tom_shield():
    """turn of the month, Shield only: one 9:00 message, nothing more"""
    d = date(2026, 12, 31)
    root, ds, api, kite, LT = setup("p5", day=d)
    run(LT, T(9, 0, day=d), "morning")
    run(LT, T(9, 1, day=d), "live")
    t = tgs()
    ok(t.count("\n") == 0 and "No trade today (Thu 31 Dec): turn of the month" in t, f"one message: {t}")
    ok(not os.path.exists(f"{root}/data/live/money_{ds}.json"), "no money state")


def p6_special_known():
    """Mon 9 Nov 2026 after the Sunday Muhurat session: 9:00 says no trade, the run sits out quietly"""
    d = date(2026, 11, 9)
    root, ds, api, kite, LT = setup("p6", day=d)
    run(LT, T(9, 0, day=d), "morning")
    run(LT, T(9, 1, day=d), "live")
    t = tgs()
    ok("No trade today (Mon 09 Nov): the first trading day after a special session (Sun 08 Nov: the Muhurat session)"
       in t and t.count("\n") == 0, f"special message {t}")


def p6b_special_kite():
    """a Saturday session seen only in Kite's NIFTY candles -> the Monday after sits out; the Tuesday trades"""
    d = date(2026, 12, 21)
    cand = {"2026-12-17": ("09:15", "15:30"), "2026-12-18": ("09:15", "15:30"), "2026-12-19": ("09:15", "15:30")}
    root, ds, api, kite, LT = setup("p6b", day=d, candles=cand)
    run(LT, T(9, 1, day=d), "live")
    t = tgs()
    ok("first trading day after a special session (Sat 19 Dec: a session on a weekend (09:15-15:30))" in t, t[-400:])
    c = LT.cfg()
    ok(LT.special_skip(c, "2026-12-22", F.FakeKite(True, cand)) == "", "the day after that trades")
    ok(LT.special_skip(c, "2026-12-14", F.FakeKite(True, {"2026-12-11": ("09:15", "15:30")})) == "", "normal Monday")
    ok("short session" in LT.special_skip(c, "2026-12-15", F.FakeKite(True, {"2026-12-14": ("14:20", "15:30")})),
       "a short weekday session")


def p7_watch_list():
    """AAA on NSE's ESM list (today's REG_IND file) -> passed over, BBB and CCC traded"""
    root, ds, api, kite, LT = setup("p7")
    F.NSE_FILES["https://nsearchives.nseindia.com/content/cm/REG_IND141226.csv"] = F.reg_text({"AAA": {"ESM": "1"}})
    run(LT, T(9, 1), "live")
    S = state(root, ds)
    ok({x["sym"] for x in S["legs"]} == {"BBB", "CCC"}, f"legs {[x['sym'] for x in S['legs']]}")
    sk = [r for r in track(root) if r["status"] == "skipped"]
    ok(sk and sk[0]["stock"] == "AAA" and "watch list (ESM 1)" in sk[0]["notes"], f"skip row {sk}")
    ok(os.path.exists(f"{root}/data/aifade_nse/reg_20261214.csv.gz"), "REG_IND saved")


def p7b_watch_old_file():
    """today's REG_IND not served: the newest file within 7 days is used (here: GSM on BBB)"""
    root, ds, api, kite, LT = setup("p7b")
    import gzip
    with gzip.open(f"{root}/data/aifade_nse/reg_20261211.csv.gz", "wt") as fh:
        fh.write(F.reg_text({"BBB": {"GSM": "2"}}))
    with gzip.open(f"{root}/data/aifade_nse/reg_20261130.csv.gz", "wt") as fh:
        fh.write(F.reg_text({"AAA": {"GSM": "2"}}))
    run(LT, T(9, 1), "live")
    S = state(root, ds)
    ok({x["sym"] for x in S["legs"]} == {"AAA", "CCC"}, f"legs {[x['sym'] for x in S['legs']]}")


def p8_not_ready():
    """last evening's prep made nothing: 9:00 says so once; no ready message, no 9:06 message"""
    root, ds, api, kite, LT = setup("p8", picks=False, rows=False, ready="2026-12-11")
    run(LT, T(8, 30), "morning")
    ok(not F.TG, "8:30 quiet when Kite is logged in")
    run(LT, T(9, 0), "morning")
    run(LT, T(9, 1), "live")
    t = tgs()
    ok(t.count("\n") == 0 and "the paper bot's data is not ready - last evening's prep made 2026-12-11" in t, t)
    log = open(f"{root}/data/live/money_log.csv").read()
    ok("the paper bot's data for today was not ready" in log, "money_log has the precise reason")


def p8b_no_kite():
    """no Kite login: alerts at 8:30 and 8:50, a last warning at 9:00, the 9:06 reason says Kite"""
    root, ds, api, kite, LT = setup("p8b", picks=False, rows=False, kite_ok=False)
    run(LT, T(8, 30), "morning")
    run(LT, T(8, 50), "morning")
    run(LT, T(8, 50, 30), "morning")
    run(LT, T(9, 0), "morning")
    t = tgs()
    ok(t.count("Kite is not logged in yet") == 2 and "Kite is still not logged in (9:00)" in t, t)
    run(LT, T(9, 1), "live")
    t = tgs()
    ok("Log in to Kite before 9:05" in t, "ready message warns")
    ok("no picks at 9:06: Kite was not logged in by 9:05" in t, t[-300:])


def p9_minleg_sizes():
    """pot sizes: 2 legs from 2 x min leg, 1 leg below, none under one min leg; plan text"""
    root, ds, api, kite, LT = setup("p9")
    c = LT.cfg()
    k = lambda cap: LT.pot_plan(c, "shield", cap, False)["k"]
    ok((k(30000), k(20000), k(15000), k(9000)) == (2, 2, 1, 0), f"{(k(30000), k(20000), k(15000), k(9000))}")
    txt = LT.pots_plan_txt(c, 30000.0, "", False)
    ok(txt.startswith("Shield 3 pot Rs30,000: 2 sells of about Rs15,000") and "1x" in txt, txt)


# ================================================================ REAL MONEY (both exit orders)
def real(name, a=None, b=None, **kw):
    root, ds, api, kite, LT = setup(name, mk=market(a, b), money="on", cash=30000.0, **kw)
    return root, ds, api, kite, LT


def r1_dual_target_and_exit():
    """AAA: the resting target fills -> its stop cancelled at the next check; BBB out at 14:00 (both orders
    cancelled, bought back); journal, track, flat"""
    a = path([("9:15", 103.5), ("10:00", 102.0), ("10:20", 100.3), ("14:00", 100.0)])
    b = path([("9:15", 204.5), ("14:00", 203.0)])
    root, ds, api, kite, LT = real("r1", a, b)
    run(LT, T(9, 1), "live")
    S = state(root, ds)
    L = {x["sym"]: x for x in S["legs"]}
    ok(S["dual"] is True and S["swap"] is False, "dual on")
    ok(L["AAA"]["exit_reason"] == "target" and abs(L["AAA"]["exit_avg"] - 100.4) < 0.01, f"AAA {L['AAA'].get('exit_reason')}")
    ok(L["BBB"]["exit_reason"] == "14:00 exit", f"BBB {L['BBB'].get('exit_reason')}")
    ok(not working(api), f"no order left working {working(api)}")
    ok(all(v == 0 for v in net_pos(api).values()), f"flat {net_pos(api)}")
    pl = [a_[2][0] for a_ in api.calls if a_[1] == "place"]
    tg_aaa = [p for p in pl if p["tradingsymbol"] == "AAA-EQ" and p["variety"] == "NORMAL" and p["transactiontype"] == "BUY"]
    sl_aaa = [p for p in pl if p["tradingsymbol"] == "AAA-EQ" and p["variety"] == "STOPLOSS"]
    ok(len(tg_aaa) == 1 and len(sl_aaa) == 1, f"one target + one stop for AAA ({len(tg_aaa)}, {len(sl_aaa)})")
    t_tg = next(a_[0] for a_ in api.calls if a_[1] == "place" and a_[2][0]["tradingsymbol"] == "AAA-EQ"
                and a_[2][0]["variety"] == "NORMAL" and a_[2][0]["transactiontype"] == "BUY")
    ok(t_tg <= T(9, 16), f"the target order went in at {t_tg:%H:%M:%S}")
    J = {r["stock"]: r for r in jrows(root) if r["status"] == "DONE"}
    ok(set(J) == {"AAA", "BBB"}, "journal rows")
    tr = {r["stock"]: r for r in track(root) if r["mode"] == "real"}
    ok(tr["AAA"]["status"] == "traded" and tr["AAA"]["open915"] == "103.50" and tr["AAA"]["fill_vs_open_pct"] == "0.000",
       f"real track {tr['AAA']}")
    ok("Stop-loss and target both wait at the exchange" in tgs(), "open message")


def r2_dual_stop():
    """AAA's stop fills -> the target is cancelled; flat"""
    a = path([("9:15", 103.5), ("10:00", 106.0), ("10:30", 109.0), ("14:00", 109.0)])
    root, ds, api, kite, LT = real("r2", a)
    run(LT, T(9, 1), "live")
    L = {x["sym"]: x for x in state(root, ds)["legs"]}
    ok(L["AAA"]["exit_reason"] == "stop-loss order filled", f"AAA {L['AAA'].get('exit_reason')}")
    ok(not working(api) and all(v == 0 for v in net_pos(api).values()), f"flat {net_pos(api)} {working(api)}")


def r3_both_filled():
    """a fast market: AAA's target AND stop both fill -> the extra shares are closed at once"""
    a = path([("9:15", 103.5), ("14:00", 103.0)])
    root, ds, api, kite, LT = real("r3", a)

    def both(api_):
        for o in api_.orders.values():
            if o["tradingsymbol"] == "AAA-EQ" and o["transactiontype"] == "BUY" and o["status"] in ("open", "trigger pending"):
                api_.fill(o, int(o["quantity"]) - int(o["filledshares"]), 100.4 if o["variety"] == "NORMAL" else 108.8)
    api.events.append((T(10, 0), both))
    run(LT, T(9, 1), "live")
    L = {x["sym"]: x for x in state(root, ds)["legs"]}
    ok(all(v == 0 for v in net_pos(api).values()), f"flat after the extra close {net_pos(api)}")
    ok("both exit orders filled" in L["AAA"].get("note", ""), f"note {L['AAA'].get('note')}")
    ok("both exit orders filled" in tgs(), "alert sent")
    tf = [x_ for x_ in api.trades if x_["tradingsymbol"] == "AAA-EQ"]
    cash = sum((1 if x_["transactiontype"] == "SELL" else -1) * int(x_["fillsize"]) * float(x_["fillprice"]) for x_ in tf)
    ok(-120 < float(L["AAA"]["net"]) - cash < -40, f"result = cash flow less 2 round trips' charges ({L['AAA']['net']:.0f} "
                                                   f"vs {cash:.0f})")
    ok(L["AAA"]["exit_reason"] == "both exit orders filled", L["AAA"]["exit_reason"])


def r4_target_refused():
    """Angel One refuses the target order -> the stop stays, the bot closes at the target price itself"""
    a = path([("9:15", 103.5), ("10:30", 100.2), ("14:00", 100.0)])
    root, ds, api, kite, LT = real("r4", a)
    api.refuse = lambda p: ("target refused (test)" if p["tradingsymbol"] == "AAA-EQ" and p["variety"] == "NORMAL"
                            and p["transactiontype"] == "BUY" and abs(float(p["price"]) - 100.4) < 0.01 else None)
    run(LT, T(9, 1), "live")
    L = {x["sym"]: x for x in state(root, ds)["legs"]}
    ok("target refused" in str(L["AAA"].get("tg_bot")), f"tg_bot {L['AAA'].get('tg_bot')}")
    ok(L["AAA"]["exit_reason"] == "target", f"bot's own target {L['AAA'].get('exit_reason')}")
    ok(not working(api) and all(v == 0 for v in net_pos(api).values()), "flat")
    ok("target order refused" in tgs(), "message")


def r5_target_rejected_later():
    """the exchange rejects the resting target at 10:00 -> no re-add loop; the bot closes at the target itself"""
    a = path([("9:15", 103.5), ("11:00", 103.0), ("12:00", 100.2), ("14:00", 100.0)])
    root, ds, api, kite, LT = real("r5", a)

    def rej(api_):
        for o in api_.orders.values():
            if o["tradingsymbol"] == "AAA-EQ" and o["variety"] == "NORMAL" and o["transactiontype"] == "BUY" \
                    and o["status"] == "open":
                o["status"] = o["orderstatus"] = "rejected"
                o["text"] = "RMS: rejected (test)"
    api.events.append((T(10, 0), rej))
    run(LT, T(9, 1), "live")
    L = {x["sym"]: x for x in state(root, ds)["legs"]}
    tg_places = [a_ for a_ in api.calls if a_[1] == "place" and a_[2][0]["tradingsymbol"] == "AAA-EQ"
                 and a_[2][0]["variety"] == "NORMAL" and a_[2][0]["transactiontype"] == "BUY"]
    ok("rejected" in str(L["AAA"].get("tg_bot")), f"tg_bot {L['AAA'].get('tg_bot')}")
    ok(L["AAA"]["exit_reason"] == "target", f"exit {L['AAA'].get('exit_reason')}")
    ok(len(tg_places) == 2, f"the target once + the bot's own buy-back ({len(tg_places)})")
    ok(not working(api) and all(v == 0 for v in net_pos(api).values()), "flat")


def r7_daystop_real():
    """both legs run up 4.3% -> the day stop closes both (orders cancelled, bought back)"""
    a = path([("9:15", 103.5), ("10:30", 107.9), ("14:00", 107.9)])
    b = path([("9:15", 204.5), ("10:30", 213.3), ("14:00", 213.3)])
    root, ds, api, kite, LT = real("r7", a, b)
    run(LT, T(9, 1), "live")
    S = state(root, ds)
    ok(S.get("daystop_hit") and S["daystop_at"] <= -1200, f"day stop {S.get('daystop_hit')} {S.get('daystop_at')}")
    ok(all(x["exit_reason"] == "day stop" for x in S["legs"] if x.get("entry_avg")), "both by the day stop")
    ok(not working(api) and all(v == 0 for v in net_pos(api).values()), "flat")
    ok("day loss limit hit" in tgs().lower(), "alert")
    log = open(f"{root}/data/live/money_log.csv").read()
    ok("day stop" in log, "money_log notes the day stop")


def r8_v30_book_down():
    """the stop fills while the order list is down: the trade book counts it - not 'closed outside' at Rs0"""
    a = path([("9:15", 103.5), ("9:59", 104.0), ("10:00", 109.0), ("14:00", 109.0)])
    root, ds, api, kite, LT = real("r8", a)

    def down(api_):
        api_.book_down = True

    def up(api_):
        api_.book_down = False
    api.events += [(T(9, 59, 58), down), (T(10, 20), up)]
    run(LT, T(9, 1), "live")
    L = {x["sym"]: x for x in state(root, ds)["legs"]}
    ok(L["AAA"]["exit_reason"] == "stop-loss order filled", f"AAA {L['AAA'].get('exit_reason')}")
    ok(abs(float(L["AAA"]["net"])) > 100, f"a real loss counted ({L['AAA'].get('net')})")
    ok(not working(api) and all(v == 0 for v in net_pos(api).values()), f"flat {net_pos(api)} {working(api)}")


def r9_all_unreadable():
    """order list AND trade book down when the stop fills: no conclusion until they come back (10 min max)"""
    a = path([("9:15", 103.5), ("9:59", 104.0), ("10:00", 109.0), ("14:00", 109.0)])
    root, ds, api, kite, LT = real("r9", a)

    def down(api_):
        api_.book_down = api_.tb_down = True

    def up(api_):
        api_.book_down = api_.tb_down = False
    api.events += [(T(9, 59, 58), down), (T(10, 6), up)]
    run(LT, T(9, 1), "live")
    L = {x["sym"]: x for x in state(root, ds)["legs"]}
    ok(L["AAA"]["exit_reason"] == "stop-loss order filled", f"AAA {L['AAA'].get('exit_reason')}")
    ok("closed outside" not in tgs(), "no 'closed outside'")


def r10_crash_resume():
    """a crash at 10:00 -> the run picks itself up; every leg still has exactly one stop and one target"""
    a = path([("9:15", 103.5), ("11:00", 100.2), ("14:00", 100.0)])
    root, ds, api, kite, LT = real("r10", a)
    realp = LT.st_prices
    boom = {"n": 0}

    def st_prices(B, legs, kite):
        if SIM["t"] >= T(10, 0) and not boom["n"]:
            boom["n"] = 1
            raise RuntimeError("test crash")
        return realp(B, legs, kite)
    LT.st_prices = st_prices
    run(LT, T(9, 1), "live")
    S = state(root, ds)
    L = {x["sym"]: x for x in S["legs"]}
    ok(L["AAA"]["exit_reason"] == "target" and L["BBB"]["exit_reason"] == "14:00 exit", "both done after the restart")
    for s in ("AAA-EQ", "BBB-EQ"):
        n_tg = sum(1 for a_ in api.calls if a_[1] == "place" and a_[2][0]["tradingsymbol"] == s
                   and a_[2][0]["variety"] == "NORMAL" and a_[2][0]["transactiontype"] == "BUY"
                   and a_[0] < T(14, 0))
        n_sl = sum(1 for a_ in api.calls if a_[1] == "place" and a_[2][0]["tradingsymbol"] == s
                   and a_[2][0]["variety"] == "STOPLOSS")
        ok(n_tg == 1 and n_sl == 1, f"{s}: {n_tg} target / {n_sl} stop orders")
    ok(not working(api) and all(v == 0 for v in net_pos(api).values()), "flat")


def r11_kill_switch():
    """/stop at 11:00 -> every leg closed, both orders cancelled"""
    root, ds, api, kite, LT = real("r11")
    api.events.append((T(11, 0), lambda a_: open(f"{root}/data/live/STOP", "w").write("x")))
    run(LT, T(9, 1), "live")
    S = state(root, ds)
    ok(all(x["exit_reason"] == "kill switch" for x in S["legs"] if x.get("entry_avg")), "kill switch exits")
    ok(not working(api) and all(v == 0 for v in net_pos(api).values()), "flat")


def r12_close_run():
    """the main run dies at 10:00 (no restart), the 15:12 close run cancels both orders and buys back"""
    root, ds, api, kite, LT = real("r12")
    realp = LT.st_prices

    def st_prices(B, legs, kite):
        if SIM["t"] >= T(10, 0):
            raise KeyboardInterrupt("test stop")
        return realp(B, legs, kite)
    LT.st_prices = st_prices
    run(LT, T(9, 1), "live")
    ok(len(working(api)) == 4, f"2 legs x 2 exit orders working at 10:00 ({len(working(api))})")
    LT.st_prices = realp
    run(LT, T(15, 12), "close")
    S = state(root, ds)
    ok(all(x["exit_reason"] == "15:12 safety close" for x in S["legs"] if x.get("entry_avg")), "15:12 close")
    ok(not working(api) and all(v == 0 for v in net_pos(api).values()), f"flat {net_pos(api)}")


def r13_part_target_then_stop():
    """the target fills 50 of 145 shares, the price turns, the stop fills 145 -> 50 extra closed"""
    a = path([("9:15", 103.5), ("10:00", 100.3), ("10:00:30", 100.3), ("10:01", 102.0), ("11:00", 109.0),
              ("14:00", 109.0)])
    root, ds, api, kite, LT = real("r13", a)

    def part(api_):
        for o in api_.orders.values():
            if o["tradingsymbol"] == "AAA-EQ" and o["variety"] == "NORMAL" and o["transactiontype"] == "BUY" \
                    and o["status"] == "open":
                o["_part"] = 50
    api.events.append((T(9, 30), part))
    run(LT, T(9, 1), "live")
    L = {x["sym"]: x for x in state(root, ds)["legs"]}
    ok(all(v == 0 for v in net_pos(api).values()), f"flat {net_pos(api)}")
    ok(L["AAA"]["phase"] == "closed", "AAA closed")
    ok(not working(api), "no order left")
    tf = [x_ for x_ in api.trades if x_["tradingsymbol"] == "AAA-EQ"]
    ok(sum(int(x_["fillsize"]) for x_ in tf if x_["transactiontype"] == "BUY") == 195, "50 target + 145 stop bought")
    cash = sum((1 if x_["transactiontype"] == "SELL" else -1) * int(x_["fillsize"]) * float(x_["fillprice"]) for x_ in tf)
    ch = float(L["AAA"]["net"]) - cash
    ok(-90 < ch < -30, f"the leg's result = the real cash flow less charges ({L['AAA']['net']:.0f} vs {cash:.0f})")
    ok("both exit orders filled" in tgs(), "alert")


def r14_part_target_then_exit():
    """the target fills 50 of 145, the price drifts; at 14:00 both orders are cancelled and the other 95 bought back"""
    a = path([("9:15", 103.5), ("10:00", 100.3), ("10:00:30", 100.3), ("10:01", 102.0), ("14:00", 102.0)])
    root, ds, api, kite, LT = real("r14", a)

    def part(api_):
        for o in api_.orders.values():
            if o["tradingsymbol"] == "AAA-EQ" and o["variety"] == "NORMAL" and o["transactiontype"] == "BUY" \
                    and o["status"] == "open":
                o["_part"] = 50
    api.events.append((T(9, 30), part))
    run(LT, T(9, 1), "live")
    L = {x["sym"]: x for x in state(root, ds)["legs"]}
    ok(L["AAA"]["exit_reason"] == "14:00 exit" and int(L["AAA"]["out_n"]) == 50, f"{L['AAA'].get('exit_reason')}")
    ok(all(v == 0 for v in net_pos(api).values()) and not working(api), "flat, nothing working")
    tf = [x_ for x_ in api.trades if x_["tradingsymbol"] == "AAA-EQ"]
    cash = sum((1 if x_["transactiontype"] == "SELL" else -1) * int(x_["fillsize"]) * float(x_["fillprice"]) for x_ in tf)
    ok(-60 < float(L["AAA"]["net"]) - cash < -20, f"result = cash flow less charges ({L['AAA']['net']:.0f} vs {cash:.0f})")


def l1_swap_mode():
    """money dual off -> the v5.9 swap (stop out, target in at +1%) still works"""
    a = path([("9:15", 103.5), ("10:00", 102.0), ("10:30", 100.3), ("14:00", 100.0)])
    root, ds, api, kite, LT = real("l1", a)
    run(LT, T(20, 0, day=MON - timedelta(days=1)), "money", "dual", "off")
    run(LT, T(9, 1), "live")
    S = state(root, ds)
    L = {x["sym"]: x for x in S["legs"]}
    ok(S["dual"] is False and S["swap"] is True, "swap mode")
    ok(L["AAA"]["exit_reason"] == "target" and int(L["AAA"].get("swaps") or 0) >= 1, f"swapped {L['AAA'].get('swaps')}")
    ok(not working(api) and all(v == 0 for v in net_pos(api).values()), "flat")


def l2_review_and_brake():
    """the review lines fire on 15 trades averaging -0.8%; the brake on a 16% loss over 10 days"""
    root, ds, api, kite, LT = setup("l2", money="on", cash=30000.0)
    rows = []
    for i in range(15):
        d = f"2026-11-{i + 2:02d}"
        rows.append(dict(date=d, leg=0, side="SHORT", stock=f"S{i}", qty=100, leverage=1, limit=100, entry_avg=100.0,
                         exit_reason="stop", exit_avg=100.8, net_rs=-80, status="DONE"))
    with open(f"{root}/data/live/money_journal.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=LT.SJCOLS)
        w.writeheader()
        w.writerows([{k: r.get(k, "") for k in LT.SJCOLS} for r in rows])
    SIM["t"] = T(14, 30)
    ok(LT.mn_warn(ds, 30000.0) is True, "review fired")
    ok(LT.cfg()["money"] == "dry" and "Money REVIEW" in tgs(), "back to dry + message")
    LT.cfg_set(money="on", money_review="off", money_on_n=0)
    rows = rows[:5] + [dict(r, net_rs=-1000) for r in rows[5:]] + [dict(rows[0], date=f"2026-11-{20 + i}", stock=f"T{i}",
                                                                       net_rs=-100) for i in range(6)]
    with open(f"{root}/data/live/money_journal.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=LT.SJCOLS)
        w.writeheader()
        w.writerows([{k: r.get(k, "") for k in LT.SJCOLS} for r in rows])
    F.TG.clear()
    ok(LT.mn_warn(ds, 30000.0) is True and "Money WARNING" in tgs(), "brake fired at 15%")


def c1_commands():
    """the new commands change live.json and say so; status / track / check run"""
    root, ds, api, kite, LT = setup("c1")
    SIM["t"] = T(20, 0, day=MON - timedelta(days=1))
    for argv, key, val in ((["money", "lev", "1.5"], "money_pots_lev", 1.5),
                           (["money", "daystop", "off"], "money_daystop_pct", 0.0),
                           (["money", "daystop", "4"], "money_daystop_pct", 4.0),
                           (["money", "dual", "off"], "money_dual", "off"),
                           (["money", "dual", "on"], "money_dual", "on"),
                           (["money", "watch", "off"], "money_watch", "off"),
                           (["money", "special", "add", "2027-11-07"], "money_special_days", ["2027-11-07"]),
                           (["money", "minleg", "12000"], "money_min_leg", 12000.0),
                           (["money", "review", "off"], "money_review", "off")):
        LT.main(["lt", *argv])
        ok(LT.cfg().get(key) == val, f"{argv} -> {LT.cfg().get(key)}")
    for bad in (["money", "lev", "9"], ["money", "daystop", "50"], ["money", "special", "add", "x"]):
        try:
            LT.main(["lt", *bad])
            ok(False, f"{bad} should be refused")
        except SystemExit:
            pass
    LT.main(["lt", "status"])
    LT.main(["lt", "money", "track"])
    LT.main(["lt", "money", "special", "list"])
    ok("Bot v6.0 set" not in tgs() and "money mode leverage 1.5x" in tgs(), "messages")


SC = {k: v for k, v in globals().items() if k[:2] in ("p1", "p2", "p3", "p4", "p5", "p6", "p7", "p8", "p9", "r1", "r2",
                                                      "r3", "r4", "r5", "r7", "r8", "r9", "l1", "l2", "c1") and callable(v)}

if __name__ == "__main__":
    name = sys.argv[1]
    fn = next(v for k, v in SC.items() if k == name or k.split("_")[0] == name)
    out = open(f"/tmp/lt_sbx_{fn.__name__}.log", "w")
    so = sys.stdout
    sys.stdout = out
    try:
        fn()
        res = f"PASS {fn.__name__} ({len(CHECKS)} checks)"
    except AssertionError as e:
        res = f"FAIL {fn.__name__}: {e}"
    except BaseException as e:
        traceback.print_exc(file=out)
        res = f"FAIL {fn.__name__}: {type(e).__name__}: {str(e)[:200]}"
    finally:
        sys.stdout = so
        print("\n--- TELEGRAM ---\n" + F.tg_text(), file=out)
        out.close()
    print(res)
