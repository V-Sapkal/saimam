"""Fake Angel One / Kite / Telegram / NSE + a simulated clock for live_trader tests (no network, no real orders).
Each scenario runs in its own process and its own sandbox folder (SAI)."""
import csv
import gzip
import io
import json
import os
import pickle
import sys
import types
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
SIM = {"t": None}
TG = []                     # Telegram messages sent: (sim time, text)
NSE_GET = []                # NSE downloads asked for: url
NSE_FILES = {}              # url -> text (200) ; missing -> 404


def T(h, m, s=0, day=None):
    d = day or SIM["day"]
    return datetime(d.year, d.month, d.day, h, m, s, tzinfo=IST)


def path(points):
    """[(\"9:15\", 100.0), (\"10:00\", 97.0), ...] -> price(t): linear between the points, flat outside"""
    pts = []
    for hm, p in points:
        hh, mm, *ss = [int(v) for v in hm.split(":")]
        pts.append((hh * 3600 + mm * 60 + (ss[0] if ss else 0), float(p)))

    def f(t):
        x = t.hour * 3600 + t.minute * 60 + t.second
        if x <= pts[0][0]:
            return pts[0][1]
        for (a, pa), (b, pb) in zip(pts, pts[1:]):
            if a <= x <= b:
                return pa + (pb - pa) * (x - a) / max(b - a, 1)
        return pts[-1][1]
    return f


class FakeAPI:
    """Angel One SmartAPI as live_trader uses it. Orders fill against the price path at each call."""

    def __init__(self, mk):
        self.mk = mk                     # dict sym -> dict(tok, pc, open, pre (9:06 price), path)
        self.orders, self.trades, self.n = {}, [], 1000
        self.cash = 0.0
        self.book_down = False           # the order list unreadable
        self.tb_down = False             # the trade book unreadable
        self.pos_down = False
        self.refuse = None               # callable(params) -> error message or None
        self.events = []                 # [(time, callable(api))]
        self.calls = []
        self.opened = False

    # ---- the market
    def sym_of(self, tok):
        return next((s for s, d in self.mk.items() if str(d["tok"]) == str(tok)), None)

    def px(self, sym):
        d = self.mk[sym]
        t = SIM["t"]
        if t < T(9, 15):
            return d["pre"] if t >= T(9, 0) else d["pc"]
        return d["path"](t)

    def fill(self, o, n, price):
        o["filledshares"] = str(int(o["filledshares"]) + n)
        k = int(o["filledshares"])
        a0 = float(o["averageprice"] or 0)
        o["averageprice"] = round((a0 * (k - n) + price * n) / k, 4)
        if k >= int(o["quantity"]):
            o["status"] = o["orderstatus"] = "complete"
        self.trades.append(dict(orderid=o["orderid"], tradingsymbol=o["tradingsymbol"], fillsize=str(n),
                                fillprice=str(price), transactiontype=o["transactiontype"]))

    def tick(self):
        t = SIM["t"]
        for when, fn in list(self.events):
            if t >= when:
                self.events.remove((when, fn))
                fn(self)
        if t >= T(9, 15) and not self.opened:          # the auction at the open
            self.opened = True
            for o in self.orders.values():
                if o["status"] == "open" and o.get("_pre"):
                    sym = o["tradingsymbol"][:-3]
                    op, lim = self.mk[sym]["open"], float(o["price"])
                    if (o["transactiontype"] == "SELL" and op >= lim) or (o["transactiontype"] == "BUY" and op <= lim):
                        self.fill(o, int(o["quantity"]) - int(o["filledshares"]), op)
        if t < T(9, 15):
            return
        for o in list(self.orders.values()):
            if o["status"] not in ("open", "trigger pending") or o.get("_frozen"):
                continue
            sym = o["tradingsymbol"][:-3]
            p = self.px(sym)
            buy = o["transactiontype"] == "BUY"
            left = int(o["quantity"]) - int(o["filledshares"])
            if o["status"] == "trigger pending":
                trig = float(o["triggerprice"])
                if (buy and p >= trig) or (not buy and p <= trig):
                    o["status"] = o["orderstatus"] = "open"
                else:
                    continue
            lim = float(o["price"])
            if (buy and p <= lim) or (not buy and p >= lim):
                if o.get("_part"):                       # a part fill only, then no more (test hook)
                    k = min(left, int(o.pop("_part")))
                    o["_frozen"] = True
                else:
                    k = left
                at_px = p if o["ordertype"] == "STOPLOSS_LIMIT" or o.get("_mkt") else lim
                self.fill(o, k, at_px)

    # ---- SmartAPI calls
    def _log(self, name, *a):
        self.calls.append((SIM["t"], name, a))

    def orderBook(self):
        self._log("orderBook")
        self.tick()
        if self.book_down:
            raise ConnectionError("order book down (test)")
        return {"status": True, "data": [dict(o) for o in self.orders.values()]}

    def tradeBook(self):
        self._log("tradeBook")
        self.tick()
        if self.tb_down:
            raise ConnectionError("trade book down (test)")
        return {"status": True, "data": [dict(x) for x in self.trades]}

    def placeOrderFullResponse(self, p):
        self._log("place", dict(p))
        self.tick()
        why = self.refuse(p) if self.refuse else None
        if why:
            return {"status": False, "message": why, "errorcode": "AB4036" if "caution" in why else "AB1000", "data": None}
        self.n += 1
        oid = f"OID{self.n}"
        sym = p["tradingsymbol"][:-3]
        o = dict(orderid=oid, tradingsymbol=p["tradingsymbol"], symboltoken=p["symboltoken"],
                 transactiontype=p["transactiontype"], variety=p["variety"], ordertype=p["ordertype"],
                 producttype=p["producttype"], price=p["price"], triggerprice=p.get("triggerprice", "0"),
                 quantity=p["quantity"], status="open", orderstatus="open", filledshares="0", averageprice=0,
                 text="", ordertag=p.get("ordertag", ""))
        t = SIM["t"]
        if p["variety"] == "STOPLOSS":
            o["status"] = o["orderstatus"] = "trigger pending"
        elif t < T(9, 15):
            o["_pre"] = True
        else:
            lim, px = float(p["price"]), self.px(sym)
            if (p["transactiontype"] == "BUY" and px <= lim) or (p["transactiontype"] == "SELL" and px >= lim):
                o["_mkt"] = True                         # marketable: fills at the market now
        self.orders[oid] = o
        self.tick()
        return {"status": True, "data": {"orderid": oid}}

    def cancelOrder(self, oid, variety):
        self._log("cancel", oid, variety)
        self.tick()
        o = self.orders.get(str(oid))
        if o is None:
            return {"status": False, "message": "no such order"}
        if o["status"] in ("open", "trigger pending") and not o.get("_stuck"):
            o["status"] = o["orderstatus"] = "cancelled"
            return {"status": True, "data": {"orderid": oid}}
        return {"status": False, "message": f"order is {o['status']}"}

    def position(self):
        self._log("position")
        self.tick()
        if self.pos_down:
            return {"status": False, "message": "positions down (test)"}
        agg = {}
        for x in self.trades:
            a = agg.setdefault(x["tradingsymbol"], dict(n=0, bq=0, bv=0.0, sq=0, sv=0.0))
            k, p = int(x["fillsize"]), float(x["fillprice"])
            if x["transactiontype"] == "BUY":
                a["n"] += k
                a["bq"] += k
                a["bv"] += k * p
            else:
                a["n"] -= k
                a["sq"] += k
                a["sv"] += k * p
        return {"status": True, "data": [dict(tradingsymbol=s, producttype="INTRADAY", netqty=str(a["n"]),
                                              buyavgprice=str(a["bv"] / a["bq"] if a["bq"] else 0),
                                              sellavgprice=str(a["sv"] / a["sq"] if a["sq"] else 0))
                                         for s, a in agg.items()]}

    def rmsLimit(self):
        return {"status": True, "data": {"availablecash": str(self.cash), "net": str(self.cash)}}

    def getMarketData(self, mode, toks):
        self._log("getMarketData", mode)
        self.tick()
        out = []
        for tok in toks.get("NSE", []):
            sym = self.sym_of(tok)
            if sym is None:
                continue
            d, p = self.mk[sym], self.px(sym)
            op = d["open"] if SIM["t"] >= T(9, 15) else d["pre"] if SIM["t"] >= T(9, 0) else 0.0
            out.append(dict(symbolToken=str(tok), ltp=p, open=op, upperCircuit=round(d["pc"] * 1.2, 2),
                            lowerCircuit=round(d["pc"] * 0.8, 2),
                            depth={"buy": [{"price": p * 0.999}], "sell": [{"price": p * 1.001}]}))
        return {"status": True, "data": {"fetched": out}}

    def getMarginApi(self, req):
        q = req["positions"][0]
        return {"status": True, "data": {"totalMarginRequired": q["qty"] * q["price"] * 0.2}}

    def ltpData(self, exch, tsym, tok):
        sym = tsym[:-3]
        return {"status": True, "data": {"ltp": self.px(sym) if sym in self.mk else 0}}


class FakeKite:
    def __init__(self, ok=True, candles=None):
        self.ok = ok
        self.candles = candles or {}     # date 'yyyy-mm-dd' -> (start 'HH:MM', end 'HH:MM') NIFTY sessions

    def profile(self):
        if not self.ok:
            raise RuntimeError("TokenException: not logged in (test)")
        return {"user_id": "TEST"}

    def quote(self, keys):
        return {}

    def historical_data(self, tok, frm, to, interval):
        if not self.ok:
            raise RuntimeError("TokenException (test)")
        out = []
        for d, (a, b) in self.candles.items():
            day = datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=IST)
            t = day.replace(hour=int(a[:2]), minute=int(a[3:]))
            end = day.replace(hour=int(b[:2]), minute=int(b[3:]))
            fr = frm if frm.tzinfo else frm.replace(tzinfo=IST)
            tt = to if to.tzinfo else to.replace(tzinfo=IST)
            while t < end:
                if fr <= t <= tt:
                    out.append(dict(date=t, open=1, high=1, low=1, close=1, volume=0))
                t += timedelta(minutes=5)
        return sorted(out, key=lambda r: r["date"])


class Resp:
    def __init__(self, code, text):
        self.status_code, self.text = code, text

    def json(self):
        return json.loads(self.text)


def install_fakes(api, kite):
    """the fake modules live_trader imports: angel_session, kite_auth, requests"""
    A = types.ModuleType("angel_session")
    A.get_api = lambda: api
    A.refresh_if_needed = lambda: None
    sys.modules["angel_session"] = A
    K = types.ModuleType("kite_auth")
    K.get_kite = lambda: kite["k"]
    sys.modules["kite_auth"] = K
    R = types.ModuleType("requests")

    def post(url, data=None, timeout=None, **kw):
        if "api.telegram.org" in url:
            TG.append((SIM["t"], (data or {}).get("text", "")))
        return Resp(200, "{}")

    def get(url, headers=None, timeout=None, **kw):
        if "nseindia" in url:
            NSE_GET.append(url)
            if url in NSE_FILES:
                return Resp(200, NSE_FILES[url])
            return Resp(404, "not found")
        if "ipify" in url:
            return Resp(200, "10.0.0.1")
        raise ConnectionError("no network in tests")
    R.post, R.get = post, get
    sys.modules["requests"] = R


def sandbox(name, day):
    root = f"/tmp/lt_sbx/{name}"
    os.system(f"rm -rf {root}")
    for d in ("data/live", "data/money", "data/openpaper", "data/aifade_nse", "data/paper", "logs"):
        os.makedirs(f"{root}/{d}", exist_ok=True)
    json.dump({"bot": {"token": "123456:FAKE-TOKEN-FOR-TESTS", "chat_id": "42"}}, open(f"{root}/telegram.json", "w"))
    open(f"{root}/data/money/models.pkl", "wb").write(b"fake")
    os.environ["SAI"] = root
    SIM["day"] = day
    return root


def scrip(root, mk, day):
    m = {f"DUMMY{i}": [str(900000 + i), 0.05] for i in range(1001)}
    for s, d in mk.items():
        m[s] = [str(d["tok"]), 0.05]
    json.dump({"date": f"{day:%Y-%m-%d}", "map": m}, open(f"{root}/data/live/scrip_nse.json", "w"))


def picks(root, ds, lst, note=None):
    d = {"date": ds, "made": "09:05:40", "list": [dict(rank=i + 1, **x) for i, x in enumerate(lst)]}
    if note:
        d["note"] = note
    json.dump(d, open(f"{root}/data/money/picks_{ds}.json", "w"))


def morning_rows(root, ds, rows, nifty_prev=0.1, mkt_gap=0.2):
    with gzip.open(f"{root}/data/openpaper/morning_{ds}_early.csv.gz", "wt", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["sym", "prev_cpos", "nifty_prev", "mkt_gap"])
        w.writeheader()
        for s, cp in rows:
            w.writerow(dict(sym=s, prev_cpos=cp, nifty_prev=nifty_prev, mkt_gap=mkt_gap))


def ready_pkl(root, day_for):
    pickle.dump(dict(day=day_for, asof="x", models={"a": 1}, ready={}), open(f"{root}/data/openpaper/ready.pkl", "wb"),
                protocol=4)


def reg_text(flags):
    """a REG_IND-like file: flags = {sym: {'ESM': '1', ...}}"""
    cols = ["ScripCode", "Symbol", "Nse Exclusive", "Status", "Series", "GSM",
            "Long_Term_Additional_Surveillance_Measure (Long Term ASM)", "Unsolicited_SMS",
            "Insolvency_Resolution_Process(IRP)", "Short_Term_Additional_Surveillance_Measure (Short Term ASM)", "Default",
            "ESM", "Filler4"]
    b = io.StringIO()
    w = csv.writer(b)
    w.writerow(cols)
    for i in range(150):
        w.writerow(["NA", f"FILL{i}", "N", "A", "EQ"] + ["100"] * 7 + [""])
    for s, f in flags.items():
        row = ["NA", s, "N", "A", "EQ", f.get("GSM", "100"), f.get("LTASM", "100"), "100", f.get("IRP", "100"),
               f.get("STASM", "100"), "100", f.get("ESM", "100"), ""]
        w.writerow(row)
    return b.getvalue()


def load_lt(root, api, kite):
    """import the v6.0 file under test with the fakes and the simulated clock"""
    install_fakes(api, kite)
    sys.path.insert(0, os.environ.get("LT_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server")))
    import live_trader as LT
    LT.now = lambda: SIM["t"]

    def nap(sec):
        SIM["t"] = SIM["t"] + timedelta(seconds=max(float(sec), 0.01))
    LT.nap = nap
    return LT


def tg_text():
    return "\n".join(f"[{t:%H:%M:%S}] {m}" for t, m in TG)
