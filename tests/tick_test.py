"""tests for tools/tick_rec.py: a fake Kite stream + fake kite_auth on a fake server, the real recorder code.
  python3 tests/tick_test.py"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(os.path.dirname(HERE), "tools", "tick_rec.py")
R = {"pass": 0, "fail": 0}


def ok(name, cond, info=""):
    R["pass" if cond else "fail"] += 1
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  [{str(info)[:400]}]"), flush=True)


FAKE_KC = textwrap.dedent('''
    import os, struct, threading, time
    class KiteTicker:
        MODE_FULL, MODE_QUOTE, MODE_LTP = "full", "quote", "ltp"
        def __init__(self, api_key, access_token, **kw):
            self.on_connect = self.on_message = self.on_close = self.on_error = self.on_noreconnect = self.on_ticks = None
            self.subs, self.modes, self._stop = set(), {}, False
            self.at = access_token
        def _log(self, s):
            open(os.environ["FAKE_LOG"], "a").write(s + "\\n")
        def subscribe(self, toks):
            self.subs.update(toks)
            for t in toks: self.modes.setdefault(t, "quote")
            self._log("subscribe %d" % len(toks))
        def set_mode(self, mode, toks):
            for t in toks: self.modes[t] = mode
            self._log("mode %s %d %s" % (mode, len(toks), ",".join(map(str, sorted(toks)))))
        def _base(self, tok):
            return 1000 + (tok % 97)
        def _px(self, tok, i):
            if tok % 10 == 7 and i >= int(os.environ.get("FAKE_JUMP_AT", "999999")):
                return self._base(tok) * 1.05
            return self._base(tok) + i * 0.01
        def _pkt(self, tok, i):
            ltp = self._px(tok, i)
            m = self.modes.get(tok, "quote")
            if m == "ltp":
                return struct.pack(">II", tok, int(ltp * 100))
            c = self._base(tok) * (0.95 if tok % 10 == 3 else 1.0)
            b = struct.pack(">I10I", tok, int(ltp * 100), 5 + i % 7, int(ltp * 100), 1000 * i, 5000 + i, 4000,
                            int(ltp * 100), int(ltp * 100), int(ltp * 100), int(c * 100))
            if m == "quote":
                return b
            b += struct.pack(">II", int(time.time()), 0) + struct.pack(">III", 0, 0, int(time.time()))
            for k in range(10):
                b += struct.pack(">IIHH", 100 + k, int((ltp - 0.05 + 0.1 * (k >= 5)) * 100), 3, 0)
            return b
        def connect(self, threaded=False):
            def run():
                self.on_connect(self, {})
                i = 0
                while not self._stop:
                    ps = [self._pkt(t, i) for t in sorted(self.subs)]
                    frame = struct.pack(">H", len(ps)) + b"".join(struct.pack(">H", len(p)) + p for p in ps)
                    self.on_message(self, frame, True)
                    self.on_message(self, b"\\x00", True)
                    self.on_message(self, '{"type":"message"}', False)
                    i += 1
                    if i == 30 and os.environ.get("FAKE_DROP") == "1":
                        self.on_close(self, 1006, "connection lost wss://ws.kite.trade?api_key=kitekey123&access_token=" + self.at)
                        self.on_error(self, 1006, "error " + self.at)
                        self.on_connect(self, {})
                    if i == 60 and os.environ.get("FAKE_GIVEUP") == "1":
                        self.on_noreconnect(self)
                    time.sleep(0.05)
            threading.Thread(target=run, daemon=True).start()
        def close(self): self._stop = True
        def stop(self): self._stop = True
    ''')

FAKE_AUTH = textwrap.dedent('''
    import os, zlib
    def tk(k):
        return (zlib.crc32(k.encode()) % 900000) * 256 + (9 if "INDIA" in k or "NIFTY " in k else 1)
    def log(s):
        open(os.environ["FAKE_LOG"], "a").write(s + "\\n")
    _EQF = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fake_eq.txt")
    EQ = [l.strip() for l in open(_EQF) if l.strip()] if os.path.exists(_EQF) else []
    class K:
        api_key = "kitekey123"
        access_token = "ACCESSTOKENabcdefghijklmnopqrstuvwxyz0123"
        def profile(self): return {"user_id": "AB1234"}
        def ltp(self, keys):
            log("ltp %d" % len(keys))
            out = {}
            for k in keys:
                if "27JANFUT" in k:
                    continue
                out[k] = {"instrument_token": tk(k), "last_price": 100.0}
            return out
        def instruments(self, exch):
            log("instruments " + exch)
            rows = [dict(instrument_token=tk("NSE:" + s), tradingsymbol=s, segment="NSE", instrument_type="EQ") for s in EQ]
            rows.append(dict(instrument_token=256265, tradingsymbol="NIFTY 50", segment="INDICES", instrument_type="EQ"))
            rows.append(dict(instrument_token=11, tradingsymbol="GS2030", segment="NSE", instrument_type="GS"))
            return rows
        def quote(self, keys):
            log("quote %d" % len(keys))
            if os.environ.get("FAKE_QUOTE_FAIL") == "1":
                raise RuntimeError("quote down access_token=ACCESSTOKENabcdefghijklmnopqrstuvwxyz0123")
            mult = float(os.environ.get("FAKE_VOL_MULT", "1"))
            out = {}
            for k in keys:
                s = k.split(":", 1)[1]
                out[k] = {"instrument_token": tk(k), "last_price": 15.0 if s == "CHEAP" else 250.0,
                          "volume": int((20000 if s == "THIN" else 500000) * mult)}
            return out
    def get_kite():
        print("kite_auth chatter that must not reach the log: access_token=ACCESSTOKENabcdefghijklmnopqrstuvwxyz0123")
        return K()
    ''')


def setup():
    root = tempfile.mkdtemp()
    sai = f"{root}/sai"
    os.makedirs(f"{sai}/data/lab", exist_ok=True)
    os.makedirs(f"{sai}/data/money", exist_ok=True)
    os.makedirs(f"{root}/pylib/kiteconnect")
    open(f"{root}/pylib/kiteconnect/__init__.py", "w").write(FAKE_KC)
    open(f"{sai}/kite_auth.py", "w").write(FAKE_AUTH)
    shutil.copy(TOOL, f"{sai}/tick_rec.py")
    open(f"{sai}/data/lab/nifty200.csv", "w").write("Company Name,Industry,Symbol,Series,ISIN Code\n" +
                                                    "".join(f"X,Bank,{s},EQ,X\n" for s in ("SBIN", "RELIANCE", "TCS", "INFY", "M&M")))
    json.dump({"list": [{"sym": "SBIN"}, {"sym": "SUDARSHAN"}, {"sym": "SYNCOMF"}]},
              open(f"{sai}/data/money/picks_2026-12-15.json", "w"))
    return root, sai


def run(root, sai, cmd, start, secs, extra=None):
    env = dict(os.environ, SAI=sai, TR_TEST="1", TR_NOW=start, TR_SECONDS=str(secs), FAKE_LOG=f"{root}/fake.log",
               PYTHONPATH=f"{root}/pylib")
    env.update(extra or {})
    return subprocess.run([sys.executable, f"{sai}/tick_rec.py"] + cmd, cwd=sai, env=env, capture_output=True, text=True,
                          timeout=120)



def tk(k):
    import zlib
    return (zlib.crc32(k.encode()) % 900000) * 256 + (9 if "INDIA" in k or "NIFTY " in k else 1)


def frames_of(path):
    """(ms, [packets]) from a recorder hour file, with the recorder's own reader"""
    import importlib.util
    sp = importlib.util.spec_from_file_location("tr_reader", TOOL)
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return [(ms, m.packets(fr)) for ms, fr in m.records(path)]


def wide_tests():
    """v1.2: the wider list (universe.json), full mode to 9:30, price-only after, movers back to full, the list remade
    after the close"""
    root, sai = setup()
    try:
        W = [f"W{i:02d}" for i in range(30)]
        eq = W + ["SBIN", "RELIANCE", "BAJAJ-AUTO", "NIFTYBEES", "ABC-BE", "XYZ-SM", "CHEAP", "THIN", "GOLDETF"]
        open(f"{sai}/fake_eq.txt", "w").write("\n".join(eq) + "\n")
        fl = f"{root}/fake.log"
        clear = lambda: open(fl, "w").close()
        clear()
        u1 = run(root, sai, ["universe"], "2026-12-14 15:40:00", 1)
        U = json.load(open(f"{sai}/data/lab/ticks/universe.json"))
        log1 = open(fl).read().splitlines()
        ok("universe: EQ shares only (no ETF / other series / bond), Rs20+, 100,000+ shares: 33 of the 35 quoted",
           u1.returncode == 0 and "universe: 33 stocks" in u1.stdout and U["n"] == 33 and "instruments NSE" in log1
           and "quote 35" in log1 and "BAJAJ-AUTO" in U["pick"] and not {"CHEAP", "THIN", "NIFTYBEES", "ABC-BE", "XYZ-SM",
                                                                         "GOLDETF"} & set(U["pick"])
           and U["pick"]["W00"] == tk("NSE:W00") and U["ew"]["W00"] == [500000, 250.0], (u1.stdout[-300:], log1[:4]))
        u2 = run(root, sai, ["universe"], "2026-12-14 16:00:00", 1, {"FAKE_VOL_MULT": "2"})
        U2 = json.load(open(f"{sai}/data/lab/ticks/universe.json"))
        ok("universe run twice the same day: the day counts once (the second run replaces it)",
           u2.returncode == 0 and U2["ew"]["W00"][0] == 1000000 and U2["n"] == 33, U2["ew"].get("W00"))
        u3 = run(root, sai, ["universe"], "2026-12-15 11:00:00", 1)
        ok("universe refuses market hours", u3.returncode == 1 and "not in market hours" in u3.stdout, u3.stdout)
        wt = {tk(f"NSE:{s}"): s for s in W + ["BAJAJ-AUTO"]}
        money_w = next(s for s in W if tk(f"NSE:{s}") % 10 in (1, 5, 9))
        gap = {t for t, s in wt.items() if t % 10 == 3 and s != money_w}
        jump = {t for t, s in wt.items() if t % 10 == 7 and s != money_w}
        slow = set(wt) - gap - jump - {tk(f"NSE:{money_w}")}
        json.dump({"list": [{"sym": money_w}, {"sym": "SUDARSHAN"}]}, open(f"{sai}/data/money/picks_2026-12-15.json", "w"))
        clear()
        r = run(root, sai, ["run"], "2026-12-15 09:29:40", 35, {"FAKE_JUMP_AT": "500"})
        out = r.stdout + r.stderr
        lg = open(fl).read().splitlines()
        ok("8:59-9:30: Nifty 200 set + the 31 wider-list stocks, all in full mode", r.returncode == 0 and
           "stream connected (1), 61 instruments in full mode" in out, out[-900:])
        ok("money AI names: the one on the wider list needs no Kite call, the other one does",
           "money AI list: 2 names, 1 added to the stream (1 were on it already)" in out and
           sum(x.startswith("ltp ") for x in lg) == 2 and "ltp 1" in lg, (out[-600:], lg[:6]))
        Mx = json.load(open(f"{sai}/data/lab/ticks/2026-12-15/meta.json"))
        futs = {int(k) for k, v in Mx["tokens"].items() if v.startswith("NFO:") and not v.startswith(("NFO:NIFTY", "NFO:BANKNIFTY"))}
        m930 = re.search(r"9:30 wider list: (\d+) to quote mode, (\d+) kept in full mode", out)
        lt = [x for x in lg if x.startswith("mode quote")]
        sent_ltp = set(int(v) for v in lt[0].split()[3].split(",")) if lt else set()
        ok("9:30: the wider list goes to quote mode except the money AI name and the 3%+ gappers; the stock futures too",
           m930 and int(m930.group(1)) == len(slow | jump) and int(m930.group(2)) == len(gap) and len(lt) == 1
           and sent_ltp == slow | jump | futs and len(futs) == 5 and f"{len(futs)} stock futures to quote mode" in out,
           (m930 and m930.groups(), len(slow | jump), len(gap), len(futs), lt[:1]))
        up = [x for x in lg if x.startswith("mode full") and lg.index(x) > lg.index(lt[0])] if lt else []
        sent_up = set(int(v) for x in up for v in x.split()[3].split(","))
        ok("after 9:30 a quote-mode stock that moves 3%+ goes back to full mode (and only those)",
           len(jump) > 0 and sent_up == jump and "to full mode (moved 3%+ from its 9:30 price)" in out,
           (sorted(jump), up, re.findall(r"to full mode.*", out)[:2]))
        M = json.load(open(f"{sai}/data/lab/ticks/2026-12-15/meta.json"))
        ok("meta: the wider list, the money AI names and the movers are saved",
           set(M["wide"]) == set(wt) and set(M["movers"]) == gap | jump and tk(f"NSE:{money_w}") in M["money"]
           and tk("NSE:SUDARSHAN") in M["money"] and len(M["tokens"]) == 62, (len(M["wide"]), len(M["movers"]), M["money"]))
        F = frames_of(f"{sai}/data/lab/ticks/2026-12-15/ticks_09.bin.gz")
        import datetime as _dt
        t930 = _dt.datetime(2026, 12, 15, 9, 30, 2, tzinfo=_dt.timezone(_dt.timedelta(hours=5, minutes=30))).timestamp() * 1000
        s1 = next(iter(slow))
        lens = [len(p) for ms, ps in F if ms > t930 for p in ps if int.from_bytes(p[:4], "big") == s1]
        lens0 = [len(p) for ms, ps in F if ms < t930 - 3000 for p in ps if int.from_bytes(p[:4], "big") == s1]
        j1 = next(iter(jump))
        lj = [len(p) for ms, ps in F if ms > t930 for p in ps if int.from_bytes(p[:4], "big") == j1]
        ok("the files: a wider-list stock is 184-byte full updates before 9:30 and 44-byte quote updates after; a mover "
           "goes 44-byte -> 184-byte", lens0 and set(lens0) == {184} and lens and set(lens) == {44} and 44 in lj
           and lj[-1] == 184, (set(lens0), set(lens), lj[:3], lj[-3:]))
        clear()
        r2 = run(root, sai, ["run"], "2026-12-15 09:32:00", 6)
        out2 = r2.stdout + r2.stderr
        lg2 = open(fl).read().splitlines()
        ok("restart after 9:30: modes come back from the meta (movers and money AI names in full, the rest in quote mode), "
           "no extra Kite call", f"stream connected (1), {62 - len(slow) - 5} instruments in full mode, {len(slow) + 5} in quote mode"
           in out2 and sum(x.startswith("ltp ") for x in lg2) == 1, (out2[-500:], lg2[:5]))
        st = run(root, sai, ["status", "2026-12-15"], "2026-12-15 15:00:00", 1)
        ok("status: the wider list and the next list", f"wider list: 31 stocks, {len(gap | jump)} put back in full mode"
           in st.stdout and "next wider list: 33 stocks" in st.stdout, st.stdout[-500:])
        clear()
        r3 = run(root, sai, ["run"], "2026-12-15 15:30:50", 15, {"FAKE_VOL_MULT": "3"})
        U3 = json.load(open(f"{sai}/data/lab/ticks/universe.json"))
        ok("after 15:31 the recorder remakes tomorrow's list (average: 70% old days, 30% today)",
           r3.returncode == 0 and "universe: 33 stocks" in r3.stdout and U3["day"] == "2026-12-15"
           and U3["ew"]["W00"][0] == 1150000 and U3["made"].startswith("2026-12-15 15:3"), (r3.stdout[-400:], U3.get("ew", {}).get("W00")))
        u6 = run(root, sai, ["universe"], "2026-12-16 08:13:00", 1, {"FAKE_VOL_MULT": "0"})
        U6 = json.load(open(f"{sai}/data/lab/ticks/universe.json"))
        ok("a morning run (Kite shows 0 volume before the open) keeps the old list",
           u6.returncode == 1 and "Kite shows no volume yet" in u6.stdout and U6 == U3, u6.stdout[-300:])
        u5 = run(root, sai, ["universe"], "2026-12-15 16:30:00", 1, {"FAKE_QUOTE_FAIL": "1"})
        U5 = json.load(open(f"{sai}/data/lab/ticks/universe.json"))
        ok("Kite quotes failing: the old list stays, nothing secret in the log",
           u5.returncode == 1 and "the old list stays" in u5.stdout and U5 == U3 and "ACCESSTOKEN" not in u5.stdout + u5.stderr,
           u5.stdout[-400:])
        clear()
        r4 = run(root, sai, ["run"], "2026-12-30 09:20:00", 3)
        ok("a list older than 10 days is not used", "(older than 10 days) - not used" in r4.stdout and
           "stream connected (1), 30 instruments in full mode" in r4.stdout, r4.stdout[-400:])
    finally:
        shutil.rmtree(root, ignore_errors=True)

def main():
    root, sai = setup()
    try:
        r = run(root, sai, ["run"], "2026-12-15 09:09:02", 14, {"FAKE_DROP": "1"})
        out = r.stdout + r.stderr
        ok("run: records, then stops by itself", r.returncode == 0 and "stopped:" in out, out[-600:])
        fl = open(f"{root}/fake.log").read()
        ok("run: Nifty 200 + indices + sectors + index and stock futures in full mode, one ltp call before the stream",
       fl.splitlines()[0] == "ltp 37"
           and "mode full" in fl, fl[:300])
        ok("run: the money AI list joins at 9:09:10 (2 new names: SBIN was already there)",
           "money AI list: 3 names, 2 added" in out and sum(x.startswith("ltp ") for x in fl.splitlines()) == 2, out[-800:])
        ok("run: reconnects are logged, the access token and api key never are",
           "stream closed (1006" in out and "ACCESSTOKEN" not in out and "kitekey123" not in out and "kite_auth chatter" not in out,
           re.findall(r"stream.*", out)[:3])
        meta = json.load(open(f"{sai}/data/lab/ticks/2026-12-15/meta.json"))
        ok("meta: tokens + events saved, no secrets", len(meta["tokens"]) == 32 and any("connected (2)" in e for e in meta["events"])
           and "ACCESSTOKEN" not in json.dumps(meta), json.dumps(meta)[:300])
        fs = sorted(os.listdir(f"{sai}/data/lab/ticks/2026-12-15"))
        ok("files: one hour file (09) + meta", fs == ["meta.json", "ticks_09.bin.gz"], fs)
        st = run(root, sai, ["status", "2026-12-15"], "2026-12-15 15:40:00", 1)
        m = re.search(r"([\d,]+) frames, ([\d,]+) updates, (\d+) of (\d+) instruments seen", st.stdout)
        ok("status: frames and instruments seen", m and int(m.group(1).replace(",", "")) > 100 and m.group(3) == "32",
           st.stdout + st.stderr)
        sh = run(root, sai, ["show", "SBIN", "09:09:03", "09:09:08", "--date", "2026-12-15"], "2026-12-15 15:40:00", 1)
        lines = [x for x in sh.stdout.splitlines() if re.match(r"\d\d:\d\d:\d\d ", x)]
        ok("show: one line a second with price, traded, buyers/sellers, best bid/ask, book", 4 <= len(lines) <= 6 and
           "buyers" in lines[0] and "book5" in lines[0] and " / " in lines[0], sh.stdout[-600:] + sh.stderr[-300:])
        sh5 = run(root, sai, ["show", "SBIN", "09:09:03", "09:09:13", "--step", "5", "--date", "2026-12-15"],
                  "2026-12-15 15:40:00", 1)
        l5 = [x for x in sh5.stdout.splitlines() if re.match(r"\d\d:\d\d:\d\d ", x)]
        ok("show --step 5: 5-second steps", 2 <= len(l5) <= 3, sh5.stdout[-400:])
        r2 = run(root, sai, ["run"], "2026-12-15 09:20:00", 6)
        st2 = run(root, sai, ["status", "2026-12-15"], "2026-12-15 15:40:00", 1)
        m2 = re.search(r"([\d,]+) frames", st2.stdout)
        ok("restart the same day: appends a second gzip part, both read back",
           r2.returncode == 0 and m2 and int(m2.group(1).replace(",", "")) > int(m.group(1).replace(",", "")), st2.stdout)
        r3 = run(root, sai, ["run"], "2026-12-15 09:21:00", 30, {"FAKE_GIVEUP": "1"})
        ok("Kite gives up reconnecting -> the recorder exits (cron restarts it)", r3.returncode == 0 and
           "stopped reconnecting" in r3.stdout, r3.stdout[-300:])
        os.makedirs(f"{sai}/data/lab/ticks/2026-12-01")
        os.makedirs(f"{sai}/data/lab/ticks/2026-12-02")
        open(f"{root}/free", "w").write("7")
        r4 = run(root, sai, ["run"], "2026-12-15 09:30:40", 4, {"TR_FREE_GB": f"{root}/free"})
        left = sorted(os.listdir(f"{sai}/data/lab/ticks"))
        ok("disk under 8 GB: the oldest tick days are deleted (never today), recording goes on",
           left == ["2026-12-15"] and "deleted the tick day 2026-12-01" in r4.stdout and "stopped:" in r4.stdout, (left, r4.stdout[-300:]))
        open(f"{root}/free", "w").write("4")
        r5 = run(root, sai, ["run"], "2026-12-15 09:40:40", 4, {"TR_FREE_GB": f"{root}/free"})
        ok("disk under 5 GB: it does not record", "DISK LOW" in r5.stdout and "connected" not in r5.stdout, r5.stdout[-300:])
        r6 = run(root, sai, ["run"], "2026-12-15 15:31:30", 4)
        ok("after 15:31 it does nothing", r6.returncode == 0 and r6.stdout.strip() == "", r6.stdout)
        sys.path.insert(0, sai)
        os.environ["SAI"] = sai
        import importlib
        TR = importlib.import_module("tick_rec")
        from datetime import datetime
        b = lambda s: TR.busy(datetime.strptime("2026-12-15 " + s, "%Y-%m-%d %H:%M:%S").replace(tzinfo=TR.IST))
        ok("Kite gate: busy at the bots' seconds, free otherwise",
           b("09:06:00") and b("09:11:30") and b("10:01:05") and b("10:03:30") and b("09:07:30") and b("09:30:20")
           and not b("08:59:00") and not b("09:09:10") and not b("10:02:00"))
        src = open(TOOL).read()
        calls = re.findall(r"\.(place_order|modify_order|cancel_order|exit_order|place_gtt|modify_gtt|delete_gtt|"
                           r"convert_position)\s*\(", src)
        ok("no order, GTT or position call anywhere in the recorder", not calls, calls)
        sf = run(root, sai, ["selftest"], "2026-12-15 15:40:00", 1)
        ok("selftest OK", "selftest: OK" in sf.stdout, sf.stdout + sf.stderr)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    wide_tests()
    print(f"\n{R['pass']} of {R['pass'] + R['fail']} passed")
    sys.exit(1 if R["fail"] else 0)


if __name__ == "__main__":
    main()
