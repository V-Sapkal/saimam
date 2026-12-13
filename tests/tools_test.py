"""Tests of the tools (week_backup, angel_pre, dual_test) on the fakes: python3 tools_test.py <name> -> PASS / FAIL.
Each test runs in its own process (the runner: tools_run.sh)."""
import contextlib
import csv
import gzip
import http.server
import io
import json
import os
import random
import subprocess
import sys
import threading
import traceback
import zipfile
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fakes as F                                    # noqa: E402
from fakes import SIM, T, path                       # noqa: E402

TOOLS = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
MON = date(2026, 12, 14)
BOT_TOKEN = "123456789:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"


def ok(cond, what):
    if not cond:
        raise AssertionError(what)


def tg_server():
    got = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            got.append((self.path, self.rfile.read(n)))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"ok": true}')

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, got


def gz(p, text):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with gzip.open(p, "wt") as fh:
        fh.write(text)


def put(p, text):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w").write(text)


# ================================================================ week_backup
def wb_root(name, hol=("2026-12-25",)):
    root = f"/tmp/tt_sbx/{name}"
    os.system(f"rm -rf {root}")
    os.makedirs(root)
    json.dump({"bot": {"token": BOT_TOKEN, "chat_id": "42"}}, open(f"{root}/telegram.json", "w"))
    put(f"{root}/live_trader.py", "x = 1\nHOLIDAYS = {" + ", ".join(f'"{h}"' for h in hol) + "}\n")
    for ds in ("2026-12-14", "2026-12-15", "2026-12-16", "2026-12-18"):
        gz(f"{root}/data/openpaper/morning_{ds}_early.csv.gz", "sym,entry\nAAA,10\n")
        gz(f"{root}/data/openpaper/morning_{ds}_main.csv.gz", "sym,entry\nAAA,10.1\n")
        put(f"{root}/data/openpaper/morning_{ds}.json", '{"early": {}}')
        put(f"{root}/data/money/picks_{ds}.json", '{"list": []}')
    gz(f"{root}/data/openpaper/morning_2026-12-11_early.csv.gz", "sym,entry\nOLD,1\n")       # before the window
    gz(f"{root}/data/angelpre/angel_2026-12-15_0906.csv.gz", "t,sym\n09:06:00,AAA\n")
    put(f"{root}/data/angelpre/angel_2026-12-15.json", "{}")
    gz(f"{root}/data/aifade_nse/reg_20261216.csv.gz", "Symbol,GSM\nAAA,100\n")
    gz(f"{root}/data/aifade_nse/band_20261210.csv.gz", "x\n")                             # before the window
    put(f"{root}/data/live/state_2026-12-18.json", '{"phase": "closed"}')
    put(f"{root}/data/live/money_2026-12-18.json", '{"legs": [{"sym": "AAA", "symboltoken": "3045"}]}')
    put(f"{root}/data/live/money_track.csv", "date,stock\n2026-12-18,AAA\n")
    put(f"{root}/data/live/live.json", '{"money": "dry"}')
    put(f"{root}/data/live/session_2026-12-18.json", '{"x": 1}')                           # not a backed-up name
    put(f"{root}/data/angelpre/angel_session_2026-12-15.json", '{"x": 1}')                 # name says session
    put(f"{root}/data/live/morning_2026-12-17.json", '{"bot_token": "' + BOT_TOKEN + '"}')  # text has a token
    put(f"{root}/data/money/picks_2026-12-17.json", '{"jwt": "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjMifQ"}')
    os.makedirs(f"{root}/data/backups")
    for k in range(9):
        put(f"{root}/data/backups/week_2026-10-{k + 10:02d}.zip", "old")
    return root


def wb_run(root, when, *args, tg=None):
    env = dict(os.environ, SAI=root, WB_NOW=when)
    if tg:
        env["TG_API"] = f"http://127.0.0.1:{tg.server_address[1]}"
    return subprocess.run([sys.executable, f"{TOOLS}/week_backup.py", *args], env=env, capture_output=True, text=True,
                          timeout=60)


def wb1_week():
    """a normal Saturday: the week's files in, decoys out, a check of every day, sent, 8 zips kept"""
    root = wb_root("wb1")
    srv, got = tg_server()
    r = wb_run(root, "2026-12-19T10:30:00", tg=srv)
    out = r.stdout + r.stderr
    ok(r.returncode == 0, f"exit {r.returncode}: {out[-300:]}")
    zp = f"{root}/data/backups/week_2026-12-19.zip"
    ok(os.path.exists(zp), "zip made")
    names = zipfile.ZipFile(zp).namelist()
    for want in ("data/openpaper/morning_2026-12-14_early.csv.gz", "data/openpaper/morning_2026-12-18_main.csv.gz",
                 "data/money/picks_2026-12-15.json", "data/angelpre/angel_2026-12-15_0906.csv.gz",
                 "data/aifade_nse/reg_20261216.csv.gz", "data/live/money_2026-12-18.json",
                 "data/live/money_track.csv", "manifest.txt"):
        ok(want in names, f"{want} in the zip")
    for bad in ("data/live/live.json", "data/live/session_2026-12-18.json", "data/live/morning_2026-12-17.json",
                "data/angelpre/angel_session_2026-12-15.json",
                "data/money/picks_2026-12-17.json", "data/openpaper/morning_2026-12-11_early.csv.gz",
                "data/aifade_nse/band_20261210.csv.gz", "telegram.json"):
        ok(bad not in names, f"{bad} NOT in the zip")
    man = zipfile.ZipFile(zp).read("manifest.txt").decode()
    ok("Thu 17 Dec: 9:06 file MISSING" in man and "Tue 15 Dec: 9:06 file yes, money picks yes, Angel One record yes"
       in man, "manifest day check")
    ok(len(got) == 1 and got[0][0].endswith("/sendDocument"), f"one Telegram upload {[g[0] for g in got]}")
    body = got[0][1]
    ok(b"9:06 files: 4 of 5 trading days (missing 17 Dec)" in body and b"Left out 3 file(s)" in body, "caption")
    ok(b"PK\x03\x04" in body, "the zip is in the upload")
    ok(BOT_TOKEN not in out and "AAAAAAAAAA" not in out, "the bot token is never printed")
    left = sorted(os.listdir(f"{root}/data/backups"))
    ok(len([x for x in left if x.endswith(".zip")]) == 8 and "week_2026-10-10.zip" not in left
       and "week_2026-12-19.zip" in left, f"8 zips kept {left}")
    ok("SENT to your Telegram" in out, "says sent")


def wb2_guards():
    """nosend makes the zip only; the bot's busiest minutes refused; a holiday is not a trading day"""
    root = wb_root("wb2", hol=("2026-12-25", "2026-12-16"))
    srv, got = tg_server()
    r = wb_run(root, "2026-12-19T10:30:00", "nosend", tg=srv)
    ok(r.returncode == 0 and "not sent (nosend)" in r.stdout and not got, "nosend")
    man = zipfile.ZipFile(f"{root}/data/backups/week_2026-12-19.zip").read("manifest.txt").decode()
    ok("Wed 16 Dec" not in man and "Mon 14 Dec" in man, "the holiday is left out of the day check")
    r = wb_run(root, "2026-12-14T09:00:00", tg=srv)
    ok(r.returncode != 0 and "NOT NOW" in (r.stdout + r.stderr) and not got, "8:45-9:30 refused")
    os.remove(f"{root}/telegram.json")
    r = wb_run(root, "2026-12-19T11:00:00", tg=srv)
    ok(r.returncode == 0 and "NOT SENT (telegram.json not readable)" in r.stdout, "no telegram.json: kept on the server")


# ================================================================ angel_pre
def ap_setup(name, n=120, money="dry", day=MON, kite_ok=True):
    root = F.sandbox(name, day)
    mk = {f"S{i:03d}": dict(tok=1000 + i, pc=100.0 + i, pre=101.0 + i, open=101.5 + i, path=path([("9:15", 101.5 + i)]))
          for i in range(n)}
    api = F.FakeAPI(mk)
    kite = {"k": F.FakeKite(kite_ok)}
    F.scrip(root, mk, day)
    for k, ds in enumerate(("2026-12-09", "2026-12-10", "2026-12-11")):
        syms = [f"S{i:03d}" for i in range(k * 10, min(n, 100 + k * 5))] + ["NOTINSCRIP"]
        gz(f"{root}/data/openpaper/morning_{ds}_early.csv.gz", "sym,entry\n" + "".join(f"{s},1\n" for s in syms))
    cfgd = {"money": money}
    json.dump(cfgd, open(f"{root}/data/live/live.json", "w"))
    if money == "on":
        json.dump({"passed": True}, open(f"{root}/data/live/drill_ok.json", "w"))
        json.dump({"passed": True}, open(f"{root}/data/live/preopen_drill.json", "w"))
    LT = F.load_lt(root, api, kite)
    sys.path.insert(0, TOOLS)
    import angel_pre as AP
    return root, api, LT, AP


def md_calls(api):
    return [t for t, name, a in api.calls if name == "getMarketData"]


def read_gz(p):
    with gzip.open(p, "rt", newline="") as fh:
        return list(csv.DictReader(fh))


def ap1_record():
    """9:04 start: 2 rounds at 9:05:56 / 9:10:30, 3 calls each (50 a call), 1.1 s apart, done by 9:05:59, no order"""
    root, api, LT, AP = ap_setup("ap1")
    SIM["t"] = T(9, 4)
    AP.record()
    ds = "2026-12-14"
    want = {f"S{i:03d}" for i in range(0, 110)}
    for tag in ("0906", "0911"):
        rows = read_gz(f"{root}/data/angelpre/angel_{ds}_{tag}.csv.gz")
        ok({r["sym"] for r in rows} == want, f"{tag}: the 110 stocks of the 9:06 rows ({len(rows)})")
    ok(not os.path.exists(f"{root}/data/angelpre/angel_{ds}_0915.csv.gz"), "no 9:15 round (the practice watch)")
    r6 = {r["sym"]: r for r in read_gz(f"{root}/data/angelpre/angel_{ds}_0906.csv.gz")}
    ok(float(r6["S005"]["open"]) == 106.0, "the pre-open price")
    ok(r6["S005"]["bid1"] and r6["S005"]["upperCircuit"], "depth + band saved")
    c = md_calls(api)
    ok(len(c) == 6, f"6 quote calls ({len(c)})")
    ok(T(9, 5, 56) <= c[0] and c[2] < T(9, 5, 59) and T(9, 10, 30) <= c[3] and c[5] < T(9, 10, 33), f"times {[f'{x:%H:%M:%S.%f}' for x in c]}")
    gaps = [(b - a).total_seconds() for a, b in zip(c, c[1:])]
    ok(min(gaps) >= 1.099, f"1.1 s apart {gaps}")
    S = json.load(open(f"{root}/data/angelpre/angel_{ds}.json"))
    ok(S["0906"]["got"] == 110 and S["0911"]["open_set"] == 110 and S["tokens"] == 110, f"summary {S}")
    ok(not api.orders and not F.TG, "no order, no Telegram")
    ok(not any(n in ("place", "cancel", "orderBook", "position") for _, n, _ in api.calls), "quotes only")


def ap2_skips():
    """real money mode, a holiday and a late start record nothing"""
    root, api, LT, AP = ap_setup("ap2", money="on")
    SIM["t"] = T(9, 4)
    AP.record()
    ok(not md_calls(api) and not os.path.exists(f"{root}/data/angelpre/angel_2026-12-14.json"), "real money: nothing")
    json.dump({"money": "dry"}, open(f"{root}/data/live/live.json", "w"))
    SIM["t"] = T(9, 4, day=date(2026, 12, 25))
    AP.record()
    ok(not md_calls(api), "holiday: nothing")
    SIM["t"] = T(9, 11, 31)
    AP.record()
    ok(not md_calls(api), "after 9:11:30: nothing")
    SIM["t"] = T(9, 11)
    AP.record()
    S = json.load(open(f"{root}/data/angelpre/angel_2026-12-14.json"))
    ok(S["0906"] == {"skipped": "too late"} and S["0911"]["got"] == 110, f"9:11 start {S}")


def ap3_login_error():
    """a login error ends the record at once - no new login (the bot's session is left alone)"""
    root, api, LT, AP = ap_setup("ap3")
    n = {"get": 0, "refresh": 0}
    A = sys.modules["angel_session"]
    g0 = A.get_api
    A.get_api = lambda: (n.__setitem__("get", n["get"] + 1), g0())[1]
    A.refresh_if_needed = lambda: n.__setitem__("refresh", n["refresh"] + 1)

    def bad(mode, toks):
        api._log("getMarketData", mode)
        return {"status": False, "message": "Invalid Token", "errorcode": "AG8001", "data": None}
    api.getMarketData = bad
    SIM["t"] = T(9, 4)
    AP.record()
    S = json.load(open(f"{root}/data/angelpre/angel_2026-12-14.json"))
    ok(len(md_calls(api)) == 1 and "0911" not in S and "login error" in S["0906"]["errors"][0], f"stopped {S}")
    ok(n["get"] == 1 and n["refresh"] == 0, f"no new login {n}")


def ap4_rate_error():
    """one refused call (rate limit) is asked again 1 s later; nothing lost"""
    root, api, LT, AP = ap_setup("ap4")
    real, k = api.getMarketData, {"n": 0}

    def flaky(mode, toks):
        k["n"] += 1
        if k["n"] == 2:
            api._log("getMarketData", mode)
            return {"status": False, "message": "Access denied because of exceeding access rate", "errorcode": "AB1019"}
        return real(mode, toks)
    api.getMarketData = flaky
    SIM["t"] = T(9, 4)
    AP.record()
    S = json.load(open(f"{root}/data/angelpre/angel_2026-12-14.json"))
    ok(S["0906"]["got"] == 110 and S["0906"]["n_errors"] == 1 and S["0906"]["calls"] == 4, f"retried {S['0906']}")
    ok(S["0911"]["got"] == 110, "the next round fine")


def ap6_cap():
    """400 stocks in the 9:06 rows: only the 150 seen most often are asked for (3 calls a round)"""
    root, api, LT, AP = ap_setup("ap6", n=400)
    for k, ds in enumerate(("2026-12-09", "2026-12-10", "2026-12-11")):
        syms = [f"S{i:03d}" for i in range(400)] if k == 0 else [f"S{i:03d}" for i in range(200, 400)]
        gz(f"{root}/data/openpaper/morning_{ds}_early.csv.gz", "sym,entry\n" + "".join(f"{s},1\n" for s in syms))
    SIM["t"] = T(9, 4)
    AP.record()
    rows = read_gz(f"{root}/data/angelpre/angel_2026-12-14_0906.csv.gz")
    ok({r["sym"] for r in rows} == {f"S{i:03d}" for i in range(200, 350)}, f"the 150 most frequent ({len(rows)})")
    ok(len(md_calls(api)) == 6, "3 calls a round")


def ap5_compare():
    """compare: Angel One's open = Kite's price -> 100% within 0.05%, the same top 10; its last price is off"""
    root, api, LT, AP = ap_setup("ap5")
    rnd = random.Random(5)
    for ds in ("2026-12-14", "2026-12-15"):
        K, A6, A11 = [], [], []
        for i in range(60):
            pc = 50.0 + i
            px = round(pc * (1 + rnd.uniform(-0.04, 0.05)), 2)
            K.append(f"S{i:03d},{px},{pc},{(px / pc - 1) * 100}\n")
            A6.append(f"09:06:00,S{i:03d},{1000 + i},{pc},{px},{pc}\n")
            A11.append(f"09:11:15,S{i:03d},{1000 + i},{px},{px},{pc}\n")
        for tag in ("early", "main"):
            gz(f"{root}/data/openpaper/morning_{ds}_{tag}.csv.gz", "sym,entry,pc_real,gap_real\n" + "".join(K))
        gz(f"{root}/data/angelpre/angel_{ds}_0906.csv.gz", "t,sym,tok,ltp,open,close\n" + "".join(A6))
        gz(f"{root}/data/angelpre/angel_{ds}_0911.csv.gz", "t,sym,tok,ltp,open,close\n" + "".join(A11))
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        AP.compare()
    out = buf.getvalue()
    ok("9:06 pre-open, Angel One open vs Kite: 60 stocks: within 0.05% 100%" in out, out[:600])
    ok("previous close, Angel One vs Kite: 60 of 60 equal" in out, "previous close")
    ok("(Angel One's open): 10 of 10 the same" in out, "top 10")
    ok("ALL DAYS" in out and "9:11 after the auction, Angel One open: 120 stocks: within 0.05% 100%" in out, "totals")
    ok("9:06 pre-open, Angel One ltp vs Kite: 60 stocks: within 0.05% 1" not in out, "last price at 9:06 differs")


# ================================================================ dual_test
def dual_setup(name, sb=None, t=None, legs=(), refuse=None, money="dry"):
    root = F.sandbox(name, MON)
    mk = {"SBIN": dict(tok=3045, pc=880.0, pre=885.0, open=890.0, path=sb or path([("9:15", 900.0)])),
          "AAA": dict(tok=11, pc=100.0, pre=103.0, open=103.5, path=path([("9:15", 103.5)]))}
    api = F.FakeAPI(mk)
    api.cash = 50000.0

    def rms():
        api.tick()
        net = api.cash
        for p in api.position()["data"]:
            net -= 0.2 * abs(int(p["netqty"])) * api.px(p["tradingsymbol"][:-3])
        for o in api.orders.values():
            if o["status"] in ("open", "trigger pending"):
                net -= 0.2 * int(o["quantity"]) * float(o["price"])
        return {"status": True, "data": {"net": f"{net:.2f}", "availablecash": f"{api.cash:.2f}", "utiliseddebits": "0"}}
    api.rmsLimit = rms
    api.refuse = refuse
    kite = {"k": F.FakeKite(True)}
    F.scrip(root, mk, MON)
    json.dump({"money": money}, open(f"{root}/data/live/live.json", "w"))
    if legs:
        json.dump({"legs": [{"sym": s} for s in legs]}, open(f"{root}/data/live/money_2026-12-14.json", "w"))
    LT = F.load_lt(root, api, kite)
    sys.path.insert(0, TOOLS)
    import dual_test as D
    SIM["t"] = t or T(14, 10)
    return root, api, LT, D


def sb_net(api):
    return sum(int(p["netqty"]) for p in api.position()["data"] if p["tradingsymbol"] == "SBIN-EQ")


def working(api):
    return [o for o in api.orders.values() if o["status"] in ("open", "trigger pending")]


def max_abs_pos(api):
    n, worst = 0, 0
    for x in api.trades:
        n += int(x["fillsize"]) * (1 if x["transactiontype"] == "BUY" else -1)
        worst = max(worst, abs(n))
    return worst


def dual_run(D, *argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            R = D.run(list(argv))
            D.report(R)
        except SystemExit as e:
            return None, buf.getvalue() + f"\nEXIT {e}"
    return R, buf.getvalue()


def d1_happy():
    """both exit orders taken: stop 'trigger pending' + target 'open', margins, cancelled, bought back, flat"""
    root, api, LT, D = dual_setup("d1")
    R, out = dual_run(D, "yes")
    ok(R and R["passed"] and R["both"], out)
    o = list(api.orders.values())
    ok([x["transactiontype"] + "/" + x["variety"] + "/" + x["status"] for x in o] ==
       ["SELL/NORMAL/complete", "BUY/STOPLOSS/cancelled", "BUY/NORMAL/cancelled", "BUY/NORMAL/complete"],
       f"orders {[(x['transactiontype'], x['variety'], x['status']) for x in o]}")
    ok(all(x["quantity"] == "1" for x in o), "1 share every order")
    sl = o[1]
    ok(abs(float(sl["triggerprice"]) - LT.rt(float(o[0]["averageprice"]) * 1.05, 0.05, "up")) < 1e-9, "stop trigger 5%")
    ok(abs(float(o[2]["price"]) - LT.rt(float(o[0]["averageprice"]) * 0.97, 0.05, "up")) < 1e-9, "target 3%")
    ok(sb_net(api) == 0 and not working(api), "flat, nothing working")
    m = R["margin"]
    ok(m["short"] > 150 and m["stop"] > 150 and m["target"] > 150, f"margins {m}")
    t = F.tg_text()
    ok("Angel One TOOK BOTH exit orders" in t and "All steps OK, position 0" in t, t)
    fs = os.listdir(f"{root}/data/dualtest")
    ok(len(fs) == 1 and json.load(open(f"{root}/data/dualtest/{fs[0]}"))["passed"], "result file")


def d2_target_refused():
    """Angel One refuses the target order: says so, cancels the stop, buys back, flat"""
    def refuse(p):
        if p["transactiontype"] == "BUY" and p["variety"] == "NORMAL" and float(p["price"]) < 880:
            return "RMS: insufficient funds for the order"
    root, api, LT, D = dual_setup("d2", refuse=refuse)
    R, out = dual_run(D, "yes")
    ok(R and not R["passed"] and not R["both"], out)
    ok("FAIL 3 target BUY order beside it: Angel One refused it: RMS: insufficient funds" in out, out)
    ok(sb_net(api) == 0 and not working(api), "flat, nothing working")
    ok("did NOT take both exit orders" in F.tg_text(), F.tg_text())


def d3_short_refused():
    """the short itself is refused: nothing else is sent"""
    root, api, LT, D = dual_setup("d3", refuse=lambda p: "not allowed to short" if p["transactiontype"] == "SELL" else None)
    R, out = dual_run(D, "yes")
    ok(R and not R["passed"] and not api.orders and sb_net(api) == 0, out)


def d4_stop_fills():
    """the price jumps 5.5% during the 10 s wait: the stop fills, the target is cancelled, no extra buy, flat"""
    sb = path([("9:15", 900.0), ("14:10:03", 900.0), ("14:10:04", 950.0)])
    root, api, LT, D = dual_setup("d4", sb=sb)
    R, out = dual_run(D, "yes")
    ok(R is not None and sb_net(api) == 0 and not working(api), out)
    o = list(api.orders.values())
    ok(o[1]["status"] == "complete" and o[2]["status"] == "cancelled" and len(o) == 3, f"orders {o}")
    ok(max_abs_pos(api) == 1, "never more than 1 share")
    ok("OK   5 stop order cancelled: order" in out and "it bought 1" in out, out)


def d5_both_fill():
    """target and then stop fill (a whipsaw): long 1 -> sold, flat"""
    sb = path([("9:15", 900.0), ("14:10:10", 900.0), ("14:10:11", 870.0), ("14:10:12", 870.0), ("14:10:13", 950.0)])
    root, api, LT, D = dual_setup("d5", sb=sb)
    api.events.append((T(14, 10, 10), lambda a: [o.__setitem__("_stuck", True) for o in a.orders.values()
                                                if o["status"] in ("open", "trigger pending")]))
    R, out = dual_run(D, "yes")
    ok(R is not None and sb_net(api) == 0 and not working(api), out)
    sides = [(x["transactiontype"], x["status"]) for x in api.orders.values()]
    ok(sides[-1] == ("SELL", "complete"), f"the extra share sold {sides}")
    ok(max_abs_pos(api) == 1, "never more than 1 share")


def d6_crash():
    """an error after both orders: cancels both, buys back, flat"""
    root, api, LT, D = dual_setup("d6")
    real, k = api.rmsLimit, {"n": 0}

    def rms():
        k["n"] += 1
        if k["n"] >= 4:
            raise ConnectionError("funds down (test)")
        return real()
    api.rmsLimit = rms
    R, out = dual_run(D, "yes")
    ok(R and not R["passed"] and "FAIL error: RuntimeError" in out, out)
    ok(sb_net(api) == 0 and not working(api), "flat, nothing working")


def d7_guards():
    """no 'yes' = no order; outside 14:05-15:00, a bot stock, an open bot leg, an own position or order = refused"""
    root, api, LT, D = dual_setup("d7")
    R, out = dual_run(D)
    ok(R is not None and not api.orders and "Not done" in out, out)
    for t in (T(10, 0), T(14, 4), T(15, 1)):
        SIM["t"] = t
        R, out = dual_run(D, "yes")
        ok(R is None and "between 14:05 and 15:00" in out and not api.orders, out)
    json.dump({"money_exit": "14:30"}, open(f"{root}/data/live/live.json", "w"))
    SIM["t"] = T(14, 20)
    R, out = dual_run(D, "yes")
    ok(R is None and "between 14:35 and 15:00" in out, out)
    json.dump({"money": "dry"}, open(f"{root}/data/live/live.json", "w"))
    json.dump({"mode": "dry", "legs": [{"sym": "AAA", "phase": "sim"}]}, open(f"{root}/data/live/money_2026-12-14.json", "w"))
    R, out = dual_run(D, "yes")
    ok(R is None and "still has an open leg (AAA sim)" in out and not api.orders, out)
    json.dump({"legs": [{"sym": "SBIN", "qty": 5}]}, open(f"{root}/data/live/money_2026-12-14.json", "w"))
    R, out = dual_run(D, "yes")
    ok(R is None and "one of the live bot's stocks" in out and not api.orders, out)
    os.remove(f"{root}/data/live/money_2026-12-14.json")
    api.placeOrderFullResponse(dict(LT.ticket("SBIN", 3045, "BUY", 2, 800.0)))
    R, out = dual_run(D, "yes")
    ok(R is None and "working SBIN order" in out and len(api.orders) == 1, out)


def d8_book_down():
    """the order list is down while cancelling: the trade book counts, it still ends flat (and warns)"""
    root, api, LT, D = dual_setup("d8")
    api.events.append((T(14, 10, 5), lambda a: setattr(a, "book_down", True)))
    R, out = dual_run(D, "yes")
    ok(R is not None and sb_net(api) == 0, out)
    ok(max_abs_pos(api) == 1, "never more than 1 share")
    ok("DUAL TEST ALERT" in F.tg_text() or not working(api), "warned or clean")


def d9_fuzz():
    """80 random days of faults (refusals; the order list, trade book, positions or prices down for a while; price
    jumps through the stop or the target): it never holds more than 1 share, and it ends flat with nothing working -
    or it says so loudly on Telegram"""
    bad, st = [], {"runs": 0, "passed": 0, "both": 0, "alert": 0, "refused": 0, "exit": 0}
    for seed in range(80):
        rnd = random.Random(seed)
        pts, t0 = [("9:15", 900.0)], 14 * 3600 + 600
        for k in range(rnd.randint(0, 4)):
            t0 += rnd.randint(2, 15)
            pts.append((f"{t0 // 3600}:{t0 % 3600 // 60:02d}:{t0 % 60:02d}", 900.0 * (1 + rnd.choice([-0.04, 0.055, 0.0]))))
        root, api, LT, D = dual_setup(f"d9_{seed}", sb=path(pts))
        nref = {"n": 0}

        def refuse(p, r=rnd):
            if r.random() < 0.15:
                nref["n"] += 1
                return "RMS: refused (test)"
        api.refuse = refuse
        down = {"md": False}
        for what in ("book_down", "tb_down", "pos_down", "md"):
            if rnd.random() < 0.35:
                a = T(14, 10, rnd.randint(0, 40))
                b = a + timedelta(seconds=rnd.randint(3, 40))
                if what == "md":
                    api.events += [(a, lambda x: down.__setitem__("md", True)), (b, lambda x: down.__setitem__("md", False))]
                else:
                    api.events += [(a, lambda x, w=what: setattr(x, w, True)), (b, lambda x, w=what: setattr(x, w, False))]
        gm = api.getMarketData

        def md(mode, toks, g=gm):
            api.tick()
            if down["md"]:
                raise ConnectionError("prices down (test)")
            return g(mode, toks)
        api.getMarketData = md
        F.TG.clear()
        try:
            R, out = dual_run(D, "yes")
        except Exception as e:
            bad.append(f"seed {seed}: crashed {type(e).__name__}: {e}")
            continue
        api.book_down = api.tb_down = api.pos_down = False
        down["md"] = False
        alert = "DUAL TEST ALERT" in F.tg_text()
        st["runs"] += 1
        st["passed"] += bool(R and R.get("passed"))
        st["both"] += bool(R and R.get("both"))
        st["alert"] += alert
        st["refused"] += nref["n"] > 0
        st["exit"] += R is None
        if max_abs_pos(api) > 1:
            bad.append(f"seed {seed}: held {max_abs_pos(api)} shares")
        if (sb_net(api) != 0 or working(api)) and not alert:
            bad.append(f"seed {seed}: net {sb_net(api)}, working {len(working(api))}, no alert\n{out}")
        if R and R.get("passed") and (sb_net(api) != 0 or working(api) or alert):
            bad.append(f"seed {seed}: passed but not clean")
        del sys.modules["dual_test"], sys.modules["live_trader"]
    print(f"  fuzz: {st}")
    ok(not bad, "\n".join(bad[:5]))
    ok(st["passed"] >= 15 and st["alert"] >= 3 and st["refused"] >= 10 and st["runs"] - st["passed"] >= 20, f"mix {st}")


def main(name):
    fn = globals().get(name) or next((v for k, v in globals().items() if k.startswith(name + "_") and callable(v)), None)
    if fn is None:
        print(f"FAIL {name}: no such test")
        return 1
    try:
        fn()
        print(f"PASS {name}")
        return 0
    except Exception as e:
        print(f"FAIL {name}: {type(e).__name__}: {e}")
        if not isinstance(e, AssertionError):
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
