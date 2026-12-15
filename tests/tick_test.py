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
        MODE_FULL = "full"
        def __init__(self, api_key, access_token, **kw):
            self.on_connect = self.on_message = self.on_close = self.on_error = self.on_noreconnect = self.on_ticks = None
            self.subs, self.modes, self._stop = set(), {}, False
            self.at = access_token
        def _log(self, s):
            open(os.environ["FAKE_LOG"], "a").write(s + "\\n")
        def subscribe(self, toks):
            self.subs.update(toks); self._log("subscribe " + ",".join(map(str, sorted(toks))))
        def set_mode(self, mode, toks):
            for t in toks: self.modes[t] = mode
            self._log("mode %s %d" % (mode, len(toks)))
        def _pkt(self, tok, i):
            ltp = 1000 + (tok % 97) + i * 0.05
            b = struct.pack(">I10I", tok, int(ltp * 100), 5 + i % 7, int(ltp * 100), 1000 * i, 5000 + i, 4000, 1, 1, 1, 1)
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
    class K:
        api_key = "kitekey123"
        access_token = "ACCESSTOKENabcdefghijklmnopqrstuvwxyz0123"
        def profile(self): return {"user_id": "AB1234"}
        def ltp(self, keys):
            import os
            open(os.environ["FAKE_LOG"], "a").write("ltp %d\\n" % len(keys))
            out = {}
            for k in keys:
                if "27JANFUT" in k:
                    continue
                out[k] = {"instrument_token": (abs(hash(k)) % 900000) * 256 + (9 if "INDIA" in k or "NIFTY " in k else 1),
                          "last_price": 100.0}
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


def main():
    root, sai = setup()
    try:
        r = run(root, sai, ["run"], "2026-12-15 09:09:02", 14, {"FAKE_DROP": "1"})
        out = r.stdout + r.stderr
        ok("run: records, then stops by itself", r.returncode == 0 and "stopped:" in out, out[-600:])
        fl = open(f"{root}/fake.log").read()
        ok("run: Nifty 200 + indices + sectors + index and stock futures in full mode, one ltp call before the stream",
       "ltp 37" in fl.splitlines()[0]
           and "mode full" in fl, fl[:300])
        ok("run: the money AI list joins at 9:09:10 (2 new names: SBIN was already there)",
           "money AI list: 3 names, 2 added" in out and fl.count("ltp ") == 2, out[-800:])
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
    print(f"\n{R['pass']} of {R['pass'] + R['fail']} passed")
    sys.exit(1 if R["fail"] else 0)


if __name__ == "__main__":
    main()
