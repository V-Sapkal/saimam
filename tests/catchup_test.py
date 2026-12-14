"""catchup.py on a fake server folder (fake data jobs, fake Kite, fake Telegram): python3 catchup_test.py -> PASS/FAIL"""
import http.server
import json
import os
import pickle
import subprocess
import sys
import threading
import time

TOOLS = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
ROOT = "/tmp/cu_sbx"
FAKE_JOB = r'''import os, sys, time, pickle
name = os.path.basename(sys.argv[0])
open("calls.txt", "a").write(name + " " + " ".join(sys.argv[1:]) + "\n")
print(name, "ran", sys.argv[1:], flush=True)
if os.path.exists(f"slow_{name}"):
    time.sleep(float(open(f"slow_{name}").read()))
if name == "open_paper.py" and sys.argv[1:] == ["evening"] and os.path.exists("make_ready"):
    pickle.dump(dict(day=open("make_ready").read().strip(), asof="x", models={}, ready={}),
                open("data/openpaper/ready.pkl", "wb"), protocol=4)
HOLIDAYS = {"2026-12-25"}
'''
KITE = r'''import os
class K:
    def profile(self):
        if not os.path.exists("/tmp/cu_sbx/kite_ok"):
            raise RuntimeError("TokenException: not logged in")
        return {"user_id": "X"}
def get_kite():
    return K()
'''


def ok(c, what):
    if not c:
        raise AssertionError(what)


def tg_server():
    got = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            got.append(self.rfile.read(int(self.headers.get("Content-Length", 0))).decode())
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"ok": true}')

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, got


def fresh(ready=None):
    os.system(f"rm -rf {ROOT}")
    os.makedirs(f"{ROOT}/data/openpaper")
    os.makedirs(f"{ROOT}/logs")
    for f in ("nse_fill.py", "kite_history.py", "open_paper.py", "money_paper.py"):
        open(f"{ROOT}/{f}", "w").write(FAKE_JOB)
    open(f"{ROOT}/live_trader.py", "w").write('HOLIDAYS = {"2026-11-10", "2026-12-25"}\n')
    open(f"{ROOT}/kite_auth.py", "w").write(KITE)
    json.dump({"bot": {"token": "1:FAKE", "chat_id": "1"}}, open(f"{ROOT}/telegram.json", "w"))
    if ready:
        pickle.dump(dict(day=ready, asof="x", models={}, ready={}), open(f"{ROOT}/data/openpaper/ready.pkl", "wb"),
                    protocol=4)


def run(when, srv, *args, env=None):
    e = dict(os.environ, SAI=ROOT, CU_NOW=when, TG_API=f"http://127.0.0.1:{srv.server_address[1]}", **(env or {}))
    r = subprocess.run([sys.executable, f"{TOOLS}/catchup.py", *(args or ["evening"])], env=e, capture_output=True,
                       text=True, timeout=120, cwd=ROOT)
    return r.returncode, r.stdout + r.stderr


def calls():
    try:
        return open(f"{ROOT}/calls.txt").read().splitlines()
    except FileNotFoundError:
        return []


def state(ds="2026-12-14"):
    return json.load(open(f"{ROOT}/data/catchup/catchup_{ds}.json"))


def main():
    srv, got = tg_server()
    # 1. already ready -> nothing
    fresh(ready="2026-12-15")
    rc, out = run("2026-12-14T18:15:00", srv)
    ok("ready for 2026-12-15 - nothing to do" in out and not calls() and not got, f"1 {out}")
    # 2. not ready, no Kite -> one alert an evening
    fresh(ready="2026-12-14")
    rc, out = run("2026-12-14T18:15:00", srv)
    rc2, out2 = run("2026-12-14T20:00:00", srv)
    ok(len(got) == 1 and "log in to Kite now" in urllib_unquote(got[0]) and not calls(), f"2 {out} {got}")
    ok("Kite is not logged in" in out2, "2b")
    # 3. Kite logged in at 20:59 -> the chain in order, ready, one success line
    got.clear()
    open(f"{ROOT}/kite_ok", "w").write("1")
    open(f"{ROOT}/make_ready", "w").write("2026-12-15")
    rc, out = run("2026-12-14T21:00:00", srv)
    ok(calls() == ["nse_fill.py --days 7", "kite_history.py --daily", "open_paper.py evening", "money_paper.py evening"],
       f"3 chain {calls()}")
    ok(len(got) == 1 and "Catch-up done" in urllib_unquote(got[0]) and "Tue 15 Dec" in urllib_unquote(got[0]), f"3 tg {got}")
    ok("--- catchup.py evening" in open(f"{ROOT}/logs/kite_history_daily.log").read(), "3 log header")
    S = state()
    ok(S["runs"][0]["after"] == "2026-12-15" and [x[0] for x in S["runs"][0]["steps"]] ==
       ["nse_fill", "kite_history", "open_paper", "money_paper"], f"3 state {S}")
    rc, out = run("2026-12-14T22:00:00", srv)
    ok("nothing to do" in out and len(calls()) == 4, "3b no second run once ready")
    # 4. the chain runs but stays not ready -> says so; at most 2 runs an evening
    fresh(ready="2026-12-14")
    open(f"{ROOT}/kite_ok", "w").write("1")
    got.clear()
    run("2026-12-14T18:15:00", srv)
    run("2026-12-14T20:00:00", srv)
    rc, out = run("2026-12-14T21:00:00", srv)
    ok(len(calls()) == 8 and "tried 2 times tonight already" in out, f"4 {calls()} {out}")
    ok(len(got) == 2 and all("still not ready" in urllib_unquote(g) for g in got), f"4 tg {got}")
    # 5. a data job still running -> waits for the next slot
    fresh(ready="2026-12-14")
    open(f"{ROOT}/kite_ok", "w").write("1")
    open(f"{ROOT}/slow_kite_history.py", "w").write("6")
    p = subprocess.Popen([sys.executable, f"{ROOT}/kite_history.py", "--daily"], cwd=ROOT)
    time.sleep(1)
    rc, out = run("2026-12-14T18:15:00", srv)
    p.wait()
    ok("kite_history.py is running" in out and calls() == ["kite_history.py --daily"], f"5 {out} {calls()}")
    # 6. a step past its time limit -> stopped, recorded, no later step
    fresh(ready="2026-12-14")
    open(f"{ROOT}/kite_ok", "w").write("1")
    open(f"{ROOT}/slow_kite_history.py", "w").write("30")
    rc, out = run("2026-12-14T18:15:00", srv, env={"CU_LIMIT": "3"})
    S = state()
    ok([x[2] for x in S["runs"][0]["steps"]] == [0, "timeout"] and len(calls()) == 2, f"6 {S}")
    # 7. guards: Friday -> Monday; holiday; weekend; before 18:00; weekday 10:00
    fresh(ready="2026-12-18")
    open(f"{ROOT}/kite_ok", "w").write("1")
    open(f"{ROOT}/make_ready", "w").write("2026-12-21")
    rc, out = run("2026-12-18T18:15:00", srv)
    ok(state("2026-12-18")["runs"][0]["after"] == "2026-12-21", f"7 Friday -> Monday {out}")
    for when, want in (("2026-12-25T18:15:00", "weekend or NSE holiday"), ("2026-12-19T20:00:00", "weekend or NSE holiday"),
                       ("2026-12-14T17:50:00", "too early"), ("2026-12-14T10:00:00", "NOT NOW")):
        rc, out = run(when, srv)
        ok(want in out, f"7 {when}: {out}")
    rc, out = run("2026-12-14T10:00:00", srv, "status")
    ok("catchup_2026-12-18" not in out and "2026-12-18:" in out, f"7 status {out}")
    print("PASS catchup (7 cases)")


def main_morning():
    srv, got = tg_server()
    # M1 already ready -> nothing
    fresh(ready="2026-12-15")
    rc, out = run("2026-12-15T08:00:00", srv, "morning")
    ok("ready for 2026-12-15 - nothing to do" in out and not calls() and not got, f"M1 {out}")
    # M2 not ready, no Kite at 8:00 -> one alert; 8:10 no second alert
    fresh(ready="2026-12-14")
    run("2026-12-15T08:00:00", srv, "morning")
    rc, out = run("2026-12-15T08:10:00", srv, "morning")
    ok(len(got) == 1 and "before 8:25" in urllib_unquote(got[0]) and not calls(), f"M2 {got} {out}")
    # M3 logged in at 8:10 -> nse_fill + open_paper only, ready, one success line; never twice a morning
    got.clear()
    open(f"{ROOT}/kite_ok", "w").write("1")
    open(f"{ROOT}/make_ready", "w").write("2026-12-15")
    os.remove(f"{ROOT}/data/openpaper/ready.pkl")
    rc, out = run("2026-12-15T08:10:00", srv, "morning")
    ok(calls() == ["nse_fill.py --days 7", "open_paper.py evening"], f"M3 chain {calls()} {out}")
    ok(len(got) == 1 and "Morning catch-up done" in urllib_unquote(got[0]), f"M3 tg {got}")
    os.remove(f"{ROOT}/data/openpaper/ready.pkl")
    rc, out = run("2026-12-15T08:20:00", srv, "morning")
    ok("ran already today" in out and len(calls()) == 2, f"M3b {out}")
    # M4 logged in only at 8:28 -> too late, says so (after the 8:00 alert)
    fresh(ready="2026-12-14")
    got.clear()
    run("2026-12-15T08:00:00", srv, "morning")
    open(f"{ROOT}/kite_ok", "w").write("1")
    rc, out = run("2026-12-15T08:28:00", srv, "morning")
    ok(not calls() and len(got) == 2 and "Too late" in urllib_unquote(got[1]), f"M4 {got} {out}")
    # M5 a step past its limit -> stopped, no open_paper, says it could not finish
    fresh(ready="2026-12-14")
    got.clear()
    open(f"{ROOT}/kite_ok", "w").write("1")
    open(f"{ROOT}/slow_nse_fill.py", "w").write("30")
    rc, out = run("2026-12-15T08:10:00", srv, "morning", env={"CU_LIMIT": "3"})
    ok(calls() == ["nse_fill.py --days 7"] and "could not finish before 9:00" in urllib_unquote(got[0]), f"M5 {calls()} {got}")
    # M6 outside 7:55-8:30, the weekend
    for when, want in (("2026-12-15T08:31:00", "starts only 7:55-8:30"), ("2026-12-19T08:10:00", "weekend")):
        rc, out = run(when, srv, "morning")
        ok(want in out, f"M6 {when} {out}")
    print("PASS catchup morning (6 cases)")


def urllib_unquote(s):
    import urllib.parse
    return urllib.parse.unquote_plus(s)


if __name__ == "__main__":
    try:
        main()
        main_morning()
    except AssertionError as e:
        print(f"FAIL catchup: {e}")
        sys.exit(1)
