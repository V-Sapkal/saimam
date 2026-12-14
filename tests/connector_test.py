"""sai_connector tests: python3 tests/connector_test.py  (needs the mcp package for the client part)"""
import asyncio
import gzip
import json
import os
import shutil
import socket
import subprocess
import sys
import re
import struct
import time
import urllib.error
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(os.path.dirname(HERE), "tools")
sys.path.insert(0, HERE)
import connector_fake as CF  # noqa: E402

ROOT = "/tmp/sct"
SAI = f"{ROOT}/sai"
IST = ZoneInfo("Asia/Kolkata")
RES = []


def ok(name, cond, info=""):
    RES.append((name, bool(cond)))
    print(f"{'PASS' if cond else 'FAIL'} {name} {info}"[:600], flush=True)


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def load():
    os.environ["SAI"] = SAI
    sys.path.insert(0, TOOLS)
    import importlib
    import sai_connector
    return importlib.reload(sai_connector)


def t_units(C):
    sec = CF.SECRET
    txt = "\n".join(["10:42:15 price 801.50 at 09:15", "access_token=abc", "Bearer xyz", "host 203.0.113.7 ok",
                     "v6 2a02:4780:63:7e3f::1 and fe80::1", "mac aa:bb:cc:dd:ee:ff", "jwt eyJhbGciOi.eyJzdWIi.c2ln",
                     "tg 123456789:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", f"url https://x/{sec}/mcp",
                     "code ABCDEFGHIJKLMNOPQRSTUVWXYZ012345678"])
    out = C.clean(txt)
    ok("clean: times and prices stay", "10:42:15 price 801.50 at 09:15" in out)
    ok("clean: lines with token / bearer words are dropped", "access_token" not in out and "Bearer" not in out)
    ok("clean: IPv4, IPv6, MAC, JWT, Telegram token, long codes and the secret are hidden",
       all(x not in out for x in ("203.0.113.7", "2a02", "fe80::1", "aa:bb", "eyJ", "123456789:AAA", sec, "ABCDEFGHIJ")),
       out.replace("\n", " | "))
    j = C.clean_json({"money": "dry", "api_key": "K", "ip": "1.2.3.4", "nested": {"token": "t", "x": "9.9.9.9"}})
    ok("clean_json: secret keys and addresses go", j == {"money": "dry", "nested": {"x": "<hidden>"}}, str(j))
    T = lambda s: datetime.strptime(s, "%Y-%m-%d %H:%M:%S").replace(tzinfo=IST)
    ok("gate: 9:06 and 9:11:30 refused (the paper bot's Kite time)",
       C.gate_refusal(T("2026-12-14 09:06:00"), "quote") and C.gate_refusal(T("2026-12-14 09:11:30"), "quote")
       and not C.gate_refusal(T("2026-12-14 09:07:00"), "quote"))
    ok("gate: waits near the recorder's :x3:30 snapshot", C.clash(T("2026-12-14 10:03:29"), 2.0)
       and not C.clash(T("2026-12-14 10:03:40"), 2.0) and C.clash(T("2026-12-14 10:03:20"), 12.0))
    ok("gate: waits in the F&O bot's first 20 s of minute 1/6", C.clash(T("2026-12-14 10:06:05"), 2.0)
       and not C.clash(T("2026-12-14 10:06:25"), 2.0) and not C.clash(T("2026-12-14 10:07:05"), 2.0))
    ok("gate: free on Saturday and after 15:31", not C.clash(T("2026-12-19 10:06:05"), 2.0)
       and not C.clash(T("2026-12-14 16:03:30"), 2.0))
    ok("11 tools, all marked read-only", len(C.tool_list()) == 11 and all(t["annotations"]["readOnlyHint"]
                                                                          for t in C.tool_list()))


def start_server(port, now="2026-12-14 10:42:00", **extra):
    env = dict(os.environ, SAI=SAI, SC_PORT=str(port), SC_NOW=now + ":00"[:0], LS_NOW=now[:16], LS_OFFLINE="1",
               SC_TEST_BASE=f"http://127.0.0.1:{port}", **extra)
    env["SC_NOW"] = now
    p = subprocess.Popen([sys.executable, f"{SAI}/sai_connector.py", "serve"], env=env, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True)
    for _ in range(50):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/{CF.SECRET}/health", timeout=1)
            break
        except Exception:
            time.sleep(0.1)
    return p


def post(port, body, path=None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path or '/' + CF.SECRET + '/mcp'}",
                                 data=body if isinstance(body, bytes) else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
    try:
        r = urllib.request.urlopen(req, timeout=60)
        return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def t_http(port):
    st, b = post(port, {"jsonrpc": "2.0", "id": 1, "method": "ping"}, "/wrong/mcp")
    ok("http: a wrong secret gets 404", st == 404)
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{port}/{CF.SECRET}/mcp", timeout=5)
        st = 200
    except urllib.error.HTTPError as e:
        st = e.code
    ok("http: GET on the MCP path -> 405 (no SSE stream)", st == 405)
    st, b = post(port, {"jsonrpc": "2.0", "method": "notifications/initialized"})
    ok("http: a notification -> 202, no body", st == 202 and b == b"")
    st, b = post(port, [{"jsonrpc": "2.0", "id": 7, "method": "ping"}, {"jsonrpc": "2.0", "method": "notifications/x"}])
    ok("http: a batch -> a list of the replies", st == 200 and json.loads(b) == [{"jsonrpc": "2.0", "id": 7, "result": {}}])
    st, b = post(port, b"{not json")
    ok("http: bad JSON -> 400 parse error", st == 400 and b"-32700" in b)
    st, b = post(port, {"jsonrpc": "2.0", "id": 2, "method": "nope"})
    ok("http: unknown method -> -32601", st == 200 and json.loads(b)["error"]["code"] == -32601)


async def mcp_session(port):
    from mcp import ClientSession
    try:
        from mcp.client.streamable_http import streamable_http_client as shc
    except ImportError:
        from mcp.client.streamable_http import streamablehttp_client as shc
    out = {}
    async with shc(f"http://127.0.0.1:{port}/{CF.SECRET}/mcp") as streams:
        r, w = streams[0], streams[1]
        async with ClientSession(r, w) as s:
            init = await s.initialize()
            out["init"] = init
            out["tools"] = (await s.list_tools()).tools
            calls = [("market_now", {"symbols": "SBIN, RELIANCE"}), ("check_stock", {"symbol": "SBIN", "date": "2026-12-11",
                                                                                     "time": "10:40"}),
                     ("check_stock", {"symbol": "SBIN"}), ("big_movers", {"minutes": 15, "min_move": 0.5}),
                     ("recorder", {"symbol": "TCS", "last": 3}), ("candles", {"symbol": "SBIN", "date": "2026-12-11"}),
                     ("candles", {"symbol": "SBIN"}), ("lab_reports", {}), ("bot_today", {}),
                     ("bot_log", {"name": "live_trader", "lines": 10}), ("bot_log", {"name": "../../etc/passwd"}),
                     ("server_health", {}), ("market_now", {"symbols": "SBIN; rm -rf /"})]
            for name, args in calls:
                r = await s.call_tool(name, args)
                err = getattr(r, "is_error", getattr(r, "isError", None))
                out[(name, json.dumps(args))] = (err, "\n".join(c.text for c in r.content))
    return out


def t_mcp(port, spid):
    try:
        out = asyncio.run(mcp_session(port))
    except Exception as e:
        return ok("MCP: the official client talks to it", False, f"{type(e).__name__}: {e}")
    si = getattr(out["init"], "server_info", None) or getattr(out["init"], "serverInfo")
    pv = getattr(out["init"], "protocol_version", None) or getattr(out["init"], "protocolVersion")
    ok("MCP: the official client initializes", si.name == "sai-bot", str(pv))
    ok("MCP: 11 tools listed (data_link, ticks too)", len(out["tools"]) == 11 and "ticks" in [t.name for t in out["tools"]],
       ", ".join(t.name for t in out["tools"]))
    res = {k: v for k, v in out.items() if isinstance(k, tuple)}
    g = lambda n, a: res[(n, json.dumps(a))]
    e, t = g("market_now", {"symbols": "SBIN, RELIANCE"})
    ok("tool market_now: prices, VWAP, buyers/sellers, indices", not e and "SBIN:" in t and "NIFTY 50:" in t
       and "VWAP" in t and "1.50x" in t, t[:300])
    e, t = g("check_stock", {"symbol": "SBIN", "date": "2026-12-11", "time": "10:40"})
    ok("tool check_stock (past replay): the score", not e and "SCORE" in t, t[:400])
    e, t = g("check_stock", {"symbol": "SBIN"})
    ok("tool check_stock (live, fake Kite): the score and the order book", not e and "SCORE" in t and "Order book" in t, t[:600])
    e, t = g("big_movers", {"minutes": 15, "min_move": 0.5})
    ok("tool big_movers", not e and "recorder" in t, t[:300])
    e, t = g("recorder", {"symbol": "TCS", "last": 3})
    ok("tool recorder: 3 rows", not e and t.count("\n") == 3, t)
    e, t = g("candles", {"symbol": "SBIN", "date": "2026-12-11"})
    ok("tool candles (past, ml_data): 75 candles", not e and t.count("\n") == 75, t[:200])
    e, t = g("candles", {"symbol": "SBIN"})
    ok("tool candles (today, Kite)", not e and "Kite" in t and "09:15" in t, t[:200])
    e, t = g("lab_reports", {})
    ok("tool lab_reports: all five", not e and all(x in t for x in ("PRE-OPEN", "OPENING", "LAB REVIEW", "3-YEAR")), t[:300])
    e, t = g("bot_today", {})
    ok("tool bot_today: settings without keys/addresses, the list, the legs, today's log",
       not e and "dry" in t and "KEY123" not in t and "10.1.2.3" not in t and "SBIN" in t and "would fill" in t
       and "access_token" not in t and "203.0.113.7" not in t and "eyJ" not in t and "10.9.8.7" not in t, t[:900])
    e, t = g("bot_log", {"name": "live_trader", "lines": 10})
    ok("tool bot_log: no token line, addresses hidden", not e and "access_token" not in t and "2a02" not in t
       and "would fill" in t)
    e, t = g("bot_log", {"name": "../../etc/passwd"})
    ok("tool bot_log: no path tricks", e and "root:" not in t)
    e, t = g("server_health", {})
    ok("tool server_health", not e and "memory free" in t and "Kite: logged in" in t, t[:400])
    e, t = g("market_now", {"symbols": "SBIN; rm -rf /"})
    ok("tool market_now: odd input refused", e and "not NSE symbols" in t)
    allt = "\n".join(v[1] for v in res.values())
    ok("no tool output shows the secret, a token, the kite_auth print or an address",
       CF.SECRET not in allt and "SHOULD-NOT-LEAK" not in allt and "saved login" not in allt and "203.0.113.7" not in allt)
    calls = [ln.split() for ln in open(f"{SAI}/kite_calls.log")]
    pids = {}
    for c in calls:
        pids.setdefault(c[1], []).append(c)
    own = pids.get(str(spid), [])                                 # the server's own calls (the checks run in others)
    ts = [float(c[0]) for c in own if c[2] in ("quote", "historical")]
    gaps = [b - a for a, b in zip(ts, ts[1:])]
    ok("Kite: the connector's own calls at least 1.1 s apart", len(ts) >= 2 and all(g_ >= 1.05 for g_ in gaps),
       f"{len(ts)} calls, gaps {[round(x, 2) for x in gaps]}")


def get(u, hdr=None):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=hdr or {}), timeout=30)
        return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def dl_link(port, hours=2):
    st, b = post(port, {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "data_link",
                                                                                      "arguments": {"hours": hours}}})
    txt = json.loads(b)["result"]["content"][0]["text"]
    m = re.search(r"(http://127\.0\.0\.1:\d+/dl/[A-Za-z0-9_-]+/)", txt)
    return txt, (m.group(1) if m else "")


def t_dl(port):
    txt, link = dl_link(port)
    ok("data_link: a private link, valid 2 h, with the file counts", link and "valid 2 h" in txt and "candle files" in txt
       and CF.SECRET not in txt, txt[:300])
    st, b = get(link + "index.txt")
    paths = [ln.split("\t")[0] for ln in b.decode().splitlines()]
    ok("data link: the index lists only ml_data/*.csv and data/lab files", st == 200 and "ml_data/SBIN.csv" in paths
       and "data/lab/pre_2026-12-14.txt" in paths and all(p.startswith(("ml_data/", "data/lab/")) for p in paths), str(paths[:6]))
    raw = open(f"{SAI}/ml_data/SBIN.csv", "rb").read()
    st, b = get(link + "f/ml_data/SBIN.csv")
    ok("data link: a candle file, byte for byte", st == 200 and b == raw, f"{st} {len(b)} of {len(raw)}")
    st, b = get(link + "f/ml_data/SBIN.csv", {"Range": "bytes=-1000"})
    ok("data link: Range (the last 1000 bytes) -> 206", st == 206 and b == raw[-1000:])
    st, b = get(link + "f/ml_data/SBIN.csv", {"Range": "bytes=100-199"})
    ok("data link: Range 100-199 -> 206, 100 bytes", st == 206 and b == raw[100:200])
    st, b = get(link + "f/ml_data/SBIN.csv", {"Range": f"bytes={len(raw) + 5}-"})
    ok("data link: a range past the end -> 416", st == 416)
    st, b = get(link + "f/data/lab/pre_2026-12-14.txt")
    ok("data link: a lab report", st == 200 and b.startswith(b"PRE-OPEN"))
    bad = ["f/telegram.json", "f/data/connector/secret", "f/data/live/live.json", "f/ml_data/../telegram.json",
           "f/ml_data/%2e%2e/telegram.json", "f/data/lab/../../telegram.json", "f/data/lab/%2e%2e/%2e%2e/telegram.json",
           "f//etc/passwd", "f/ml_data//SBIN.csv", "f/kite_auth.py", "f/data/lab/../connector/secret", "f/logs/live_trader.log",
           "f/ml_data/SBIN.py", "index.json", "", "f/", "f/data/money/picks_2026-12-14.json"]
    codes = [get(link + x)[0] for x in bad]
    ok("data link: nothing else (secret, Telegram, settings, logs, path tricks) -> 404", all(c == 404 for c in codes),
       str(codes))
    os.symlink(f"{SAI}/telegram.json", f"{SAI}/data/lab/evil.txt")
    st, b = get(link + "f/data/lab/evil.txt")
    os.remove(f"{SAI}/data/lab/evil.txt")
    ok("data link: a link file pointing out of the lab folder -> 404", st == 404 and b"token" not in b)
    st, b = get(link.replace("/dl/", "/dl/x") + "index.txt")
    ok("data link: a wrong link -> 404", st == 404)
    st, b = get(f"http://127.0.0.1:{port}/dl/")
    ok("data link: no link at all -> 404", st == 404)
    for _ in range(70):
        get(link + "f/data/lab/pre_2026-12-14.txt")
    st, b = post(port, {"jsonrpc": "2.0", "id": 9, "method": "ping"})
    ok("data link: downloads do not use up the 60-a-minute MCP limit", st == 200)
    txt, l2 = dl_link(port, hours=99)
    ok("data_link: hours capped at 6", "valid 6 h" in txt, txt[:80])


def t_dl_expiry():
    port = free_port()
    p = start_server(port, SC_DL_SECONDS="1")
    try:
        txt, link = dl_link(port)
        st1 = get(link + "index.txt")[0]
        time.sleep(1.5)
        st2 = get(link + "index.txt")[0]
        ok("data link: works, then 404 once it has expired", st1 == 200 and st2 == 404, f"{st1} {st2}")
    finally:
        p.terminate()


def call(port, name, args):
    st, b = post(port, {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": name, "arguments": args}})
    r = json.loads(b)["result"]
    return r["content"][0]["text"], r.get("isError", False)


def t_ticks(port):
    txt, err = call(port, "ticks", {"symbol": "SBIN", "from": "10:30"})
    ok("ticks: says the recorder is not installed yet", err and "not installed" in txt, txt[:200])
    shutil.copy(f"{TOOLS}/tick_rec.py", f"{SAI}/tick_rec.py")
    import importlib
    os.environ["SAI"] = SAI
    sys.path.insert(0, TOOLS)
    TR = importlib.import_module("tick_rec")
    TR.TDIR = f"{SAI}/data/lab/ticks"
    W = TR.Writer("2026-12-14")
    t0 = datetime(2026, 12, 14, 10, 29, 50, tzinfo=IST).timestamp()

    def pkt(tok, ltp, vol, tbq, tsq):
        b = struct.pack(">I10I", tok, int(ltp * 100), 7, int(ltp * 100), vol, tbq, tsq, 1, 1, 1, 1)
        b += struct.pack(">II", 0, 0) + struct.pack(">III", 0, 0, int(t0))
        for k in range(10):
            b += struct.pack(">IIHH", 100 + k, int((ltp - 0.05 + 0.1 * (k >= 5)) * 100), 3, 0)
        return b
    for i in range(80):
        ps = [pkt(779521, 800 + i * 0.05, 1000 * i, 5000 + 10 * i, 4000)]
        W.add(int((t0 + i * 0.5) * 1000), struct.pack(">H", 1) + b"".join(struct.pack(">H", len(p)) + p for p in ps))
    W.close()
    json.dump({"tokens": {"779521": "NSE:SBIN"}, "events": []}, open(f"{SAI}/data/lab/ticks/2026-12-14/meta.json", "w"))
    txt, err = call(port, "ticks", {"symbol": "sbin", "from": "10:30:00", "to": "10:30:10"})
    lines = [x for x in txt.splitlines() if re.match(r"\d\d:\d\d:\d\d ", x)]
    ok("ticks: second-by-second lines with buyers/sellers and the book", not err and 9 <= len(lines) <= 11
       and "buyers" in lines[0] and "book5" in lines[0], txt[:400])
    txt, err = call(port, "ticks", {"symbol": "SBIN", "from": "10:30:00", "to": "10:30:30", "step": 10})
    ok("ticks: 10-second steps", not err and len([x for x in txt.splitlines() if re.match(r"\d\d:\d\d:\d\d ", x)]) == 3,
       txt[:300])
    bad = [call(port, "ticks", a)[1] for a in ({"symbol": "SBIN; rm -rf /", "from": "10:30"},
                                                {"symbol": "SBIN", "from": "10:30", "to": "11:30"},
                                                {"symbol": "SBIN", "from": "1030"},
                                                {"symbol": "SBIN", "from": "10:30", "date": "../../etc"})]
    ok("ticks: bad symbol / too long a window / bad time / bad date are refused", all(bad), bad)
    txt, err = call(port, "ticks", {"symbol": "TCS", "from": "10:30"})
    ok("ticks: a stock not in the recording", "not in the" in txt, txt[:200])
    txt, err = call(port, "server_health", {})
    ok("server_health: shows the tick recorder's files", "tick recorder today: 1 hour files" in txt, txt[-400:])


def t_rate(port):
    codes = [post(port, {"jsonrpc": "2.0", "id": i, "method": "ping"})[0] for i in range(62)]
    ok("http: over 60 requests a minute -> 429", 429 in codes and codes[0] == 200)


def t_install():
    """the install command with fake system tools (PATH /tmp/scfake), /etc -> /tmp/sct/etc"""
    fb = f"{ROOT}/fakebin"
    os.makedirs(fb, exist_ok=True)
    port = free_port()
    w = lambda n, body: (open(f"{fb}/{n}", "w").write("#!/bin/bash\n" + body + "\n"), os.chmod(f"{fb}/{n}", 0o755))
    w("ip", 'echo "2: eth0    inet 127.0.0.1/8 scope global eth0"')
    w("ss", 'cat /tmp/sct/ss_out.txt 2>/dev/null')
    w("apt-get", 'echo "apt $*" >> /tmp/sct/sys.log; [ -f /tmp/sct/apt_fail ] && exit 100; '
                 'printf "#!/bin/bash\\necho caddy \\$* >> /tmp/sct/sys.log\\nexit 0\\n" > ' + fb + '/caddy; chmod +x ' + fb +
                 '/caddy; exit 0')
    w("ufw", 'echo "ufw $*" >> /tmp/sct/sys.log; [ "$1" = status ] && echo "Status: active"; exit 0')
    w("systemctl", f'echo "systemctl $*" >> /tmp/sct/sys.log\n'
                   f'if [[ "$*" == *sai-connector* ]] && [[ "$*" == *restart* || "$*" == *--now* ]] && [ ! -f /tmp/sct/svc_dead ]; then\n'
                   f'  pkill -f "sai_connector.py serve" 2>/dev/null; sleep 0.3\n  cd {SAI}\n'
                   f'  SAI={SAI} SC_PORT={port} {sys.executable} {SAI}/sai_connector.py serve </dev/null >/dev/null 2>&1 &\n'
                   f'  sleep 0.8\nfi\n'
                   f'if [ "$1" = is-active ]; then if [ "$2" = caddy ] && [ -f /tmp/sct/caddy_dead ]; then echo failed; '
                   f'else echo active; fi; fi\nexit 0')
    w("journalctl", 'echo "Error: reading config file: open /etc/caddy/Caddyfile: permission denied"')
    env = dict(os.environ, SAI=SAI, SC_PORT=str(port), SC_ETC=f"{ROOT}/etc", SC_TEST_BASE=f"http://127.0.0.1:{port}",
               PATH=f"{fb}:{os.environ['PATH']}")

    def run():
        p = subprocess.run([sys.executable, f"{SAI}/sai_connector.py", "install"], env=env, capture_output=True, text=True,
                           timeout=300)
        return p.stdout + p.stderr

    def reset():
        subprocess.run(["pkill", "-f", "sai_connector.py serve"])
        shutil.rmtree(f"{ROOT}/etc", ignore_errors=True)
        for f in ("ss_out.txt", "apt_fail", "svc_dead", "caddy_dead", "sys.log"):
            if os.path.exists(f"{ROOT}/{f}"):
                os.remove(f"{ROOT}/{f}")
        if os.path.exists(f"{fb}/caddy"):
            os.remove(f"{fb}/caddy")
        open(f"{SAI}/data/connector/host", "w").write("localhost")
    reset()
    os.remove(f"{SAI}/data/connector/secret")
    out = run()
    cf = open(f"{ROOT}/etc/caddy/Caddyfile").read() if os.path.exists(f"{ROOT}/etc/caddy/Caddyfile") else ""
    sec = open(f"{SAI}/data/connector/secret").read().strip()
    unit = open(f"{ROOT}/etc/systemd/system/sai-connector.service").read() if os.path.exists(
        f"{ROOT}/etc/systemd/system/sai-connector.service") else ""
    ok("install: fresh -> ALL SET", "ALL SET" in out and "secret: made" in out and "self-test: OK" in out, out)
    ok("install: Caddy only forwards /<secret>/* and /dl/*, everything else 404", f"handle /{sec}/*" in cf
       and "respond 404" in cf and "localhost {" in cf and "handle /dl/*" in cf and "encode zstd gzip" in cf)
    ok("install: the service is capped (CPU 25%, 400 MB, nice 15, idle IO) and restarts",
       all(x in unit for x in ("CPUQuota=25%", "MemoryMax=400M", "Nice=15", "IOSchedulingClass=idle", "Restart=always")))
    import grp
    st = os.stat(f"{ROOT}/etc/caddy/Caddyfile")
    ok("install: Caddyfile is root:caddy 640 (Caddy runs as user caddy and must read it)", oct(st.st_mode)[-3:] == "640"
       and st.st_gid == grp.getgrnam("caddy").gr_gid, oct(st.st_mode))
    ok("install: the secret file is private (600) and never printed", oct(os.stat(f"{SAI}/data/connector/secret").st_mode)[-3:]
       == "600" and sec not in out)
    sl = open(f"{ROOT}/sys.log").read()
    ok("install: Caddy installed with apt, ufw 80/443 opened", "apt install" in sl.replace("-y -qq ", "") or "install" in sl
       and "ufw allow 443/tcp" in sl, sl[-300:])
    out = run()
    ok("install: again -> secret kept, ALL SET", "secret: kept" in out and "ALL SET" in out and
       open(f"{SAI}/data/connector/secret").read().strip() == sec)
    p = subprocess.run([sys.executable, f"{SAI}/sai_connector.py", "url"], env=env, capture_output=True, text=True)
    ok("url: prints the private address once, with the warning", f"https://localhost/{sec}/mcp" in p.stdout
       and "private" in p.stdout)
    reset()
    open(f"{ROOT}/ss_out.txt", "w").write('LISTEN 0 511 0.0.0.0:443 0.0.0.0:* users:(("nginx",pid=9,fd=6))\n')
    out = run()
    ok("install: port 443 used by another program -> PORT BUSY, nothing else", "PORT BUSY" in out
       and not os.path.exists(f"{ROOT}/etc/caddy/Caddyfile"), out[-200:])
    reset()
    os.makedirs(f"{ROOT}/etc/caddy")
    open(f"{ROOT}/etc/caddy/Caddyfile", "w").write("shop.example.com {\n\treverse_proxy 127.0.0.1:3000\n}\n")
    out = run()
    ok("install: Caddy serving another site -> CADDY IN USE", "CADDY IN USE" in out and "shop.example.com" in
       open(f"{ROOT}/etc/caddy/Caddyfile").read())
    reset()
    open(f"{ROOT}/apt_fail", "w").write("1")
    out = run()
    ok("install: apt fails -> STOP Caddy did not install", "Caddy did not install" in out, out[-200:])
    reset()
    os.remove(f"{SAI}/data/connector/host")
    out = run()
    ok("install: no web name pointing here -> NEED A WEB NAME", "NEED A WEB NAME" in out, out[-200:])
    reset()
    open(f"{ROOT}/caddy_dead", "w").write("1")
    out = run()
    ok("install: Caddy does not start -> PROBLEM with Caddy's own error line", "Caddy did not start" in out
       and "permission denied" in out, out[-200:])
    reset()
    open(f"{ROOT}/svc_dead", "w").write("1")
    out = run()
    ok("install: the service does not start -> PROBLEM with what to send", "PROBLEM" in out and "systemctl status" in out,
       out[-200:])
    reset()
    subprocess.run(["pkill", "-f", "sai_connector.py serve"])


def main():
    import labsim_fake  # noqa: F401
    if not os.path.exists("/tmp/lsb/sai/ml_data/S0001.csv"):
        sys.exit("make the 3-year fake first: python3 /tmp/lsb/mkbig.py /tmp/lsb/sai 40")
    shutil.rmtree(ROOT, ignore_errors=True)
    CF.make(SAI, f"{TOOLS}/lab_sim.py", "/tmp/lsb/sai/ml_data")
    shutil.copy(f"{TOOLS}/sai_connector.py", f"{SAI}/sai_connector.py")
    C = load()
    t_units(C)
    port = free_port()
    p = start_server(port)
    try:
        t_http(port)
        t_mcp(port, p.pid)
        t_dl(port)
        t_ticks(port)
        t_rate(port)
    finally:
        p.terminate()
    t_dl_expiry()
    t_install()
    bad = [n for n, g in RES if not g]
    print(f"\n{len(RES) - len(bad)} of {len(RES)} passed" + (f"; FAILED: {bad}" if bad else ""))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
