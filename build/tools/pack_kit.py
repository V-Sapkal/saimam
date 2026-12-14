#!/usr/bin/env python3
"""pack_kit.py - paste blocks that install whole new files on the server (not live_trader itself): the files as one
JSON, xz + base64, in data blocks of at most 3.9 KB, plus an install block that checks every block and every file's
sha, compiles, keeps a backup of any older copy, adds its cron lines safely (all old lines kept, a restore line if not)
and runs read-only checks.  python3 pack_kit.py tools | catchup  -> deliver/<kit>/out_<K>_<n>.sh + out_<K>_RUN.sh"""
import base64
import hashlib
import json
import lzma
import os
import sys

R = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
FILT = 'grep -v -i -E "smartconnect|headers|bearer|jwt|token|privatekey|internet address" | cut -c1-230'
KITS = {
    "tools": dict(
        K="TL", title="the tools: weekly backup, Angel One 9:06 recorder, 1-share test",
        files=["tools/week_backup.py", "tools/angel_pre.py", "tools/dual_test.py"],
        cron=[("angel_pre.py record", "34 3 * * 1-5 cd /root/sai && /usr/bin/python3 angel_pre.py record >> logs/angel_pre.log 2>&1",
               "the Angel One 9:06 recorder (9:04 IST Mon-Fri)"),
              ("week_backup.py", "0 5 * * 6 cd /root/sai && /usr/bin/python3 week_backup.py >> logs/week_backup.log 2>&1",
               "the weekly backup (Saturday 10:30 IST)")],
        checks=["/usr/bin/python3 angel_pre.py status",
                "/usr/bin/python3 week_backup.py nosend",
                "/usr/bin/python3 -c \"import dual_test; print('dual_test.py ready - runs only with: python3 dual_test.py "
                "yes')\""],
        done="DONE - nothing in the live bot changed."),
    "lab": dict(
        K="LB", title="the live lab recorder + the data catch-up",
        files=["tools/lab_rec.py", "tools/catchup.py"],
        cron=[("lab_rec.py run", "5,35 3-9 * * 1-5 cd /root/sai && /usr/bin/python3 lab_rec.py run >> logs/lab_rec.log 2>&1",
               "the live lab recorder (8:35-15:30 IST Mon-Fri)"),
              ("catchup.py evening", "15 13-16 * * 1-5 cd /root/sai && /usr/bin/python3 catchup.py evening >> logs/catchup.log 2>&1",
               "the evening catch-up (18:45, 19:45, 20:45, 21:45 IST)"),
              ("catchup.py morning", "30,40,50 2 * * 1-5 cd /root/sai && /usr/bin/python3 catchup.py morning >> logs/catchup.log 2>&1",
               "the morning catch-up (8:00, 8:10, 8:20 IST)")],
        checks=["/usr/bin/python3 catchup.py status",
                "/usr/bin/python3 -c \"import os, lab_rec as L; os.makedirs(L.LAB, exist_ok=True); print('Nifty 200 list:', "
                "len(L.nifty200()), 'stocks')\""],
        done="DONE - nothing in the live bot changed; the recorder starts at 8:35."),
    "sim": dict(
        K="SM", title="the lab simulator",
        files=["tools/lab_sim.py"],
        cron=[("lab_sim.py day", "20,50 11,14 * * 1-5 cd /root/sai && /usr/bin/python3 lab_sim.py day >> logs/lab_sim.log 2>&1",
               "evening review 16:50 / 17:20 / 19:50 / 20:20 IST (once a day)"),
              ("lab_sim.py history", "0 17 * * * cd /root/sai && /usr/bin/python3 lab_sim.py history >> logs/lab_sim.log 2>&1",
               "3-year test 22:30 IST until done"),
              ("lab_sim.py week", "30 5 * * 6 cd /root/sai && /usr/bin/python3 lab_sim.py week >> logs/lab_sim.log 2>&1",
               "ranking Saturday 11:00 IST")],
        checks=["/usr/bin/python3 lab_sim.py status", "/usr/bin/python3 lab_sim.py check RELIANCE 2026-12-11 10:40"],
        done="DONE - the live bot is not touched. First review 16:50 (or 19:50); the 3-year test 22:30."),
    "conn": dict(
        K="CN", title="the Sai bot connector (read-only)",
        files=["tools/sai_connector.py"],
        cron=[],
        checks=["/usr/bin/python3 -u sai_connector.py install"],
        checks_title="setting up HTTPS and the service (1-3 min)",
        done="END - ALL SET above? Then run: python3 sai_connector.py url (keep it private). Else send me the lines."),
}


def md5(t):
    return hashlib.md5(t.encode()).hexdigest()[:8]


def sha(t):
    return hashlib.sha256(t.encode()).hexdigest()[:12]


def main(kit):
    k = KITS[kit]
    K = k["K"]
    DL = f"{R}/deliver/{kit}"
    os.makedirs(DL, exist_ok=True)
    files = {os.path.basename(p): open(f"{R}/{p}", encoding="utf-8").read() for p in k["files"]}
    want = {n: sha(t) for n, t in files.items()}
    x = lzma.compress(json.dumps(files, ensure_ascii=True, sort_keys=True).encode(), preset=9 | lzma.PRESET_EXTREME)
    s64 = base64.b64encode(x).decode()
    lines = [s64[i:i + 76] for i in range(0, len(s64), 76)]
    PER = 48
    parts = [lines[i:i + PER] for i in range(0, len(lines), PER)]
    n = len(parts)
    info = dict(kit=kit, files=want, parts=n, xz=len(x), all_md5=md5("".join(l + "\n" for l in lines)))
    for j, p in enumerate(parts, 1):
        body = "".join(l + "\n" for l in p)
        info[f"md5_{j}"] = md5(body)
        blk = (f"# BLOCK {j} of {n + 1} - {kit} data\n"
               f"mkdir -p /root/sai/up/{kit} && cat > /root/sai/up/{kit}/p{j:02d}.b64 <<'{K}EOF'\n" + body + f"{K}EOF\n"
               f"echo \"BLOCK {j} SAVED $(md5sum < /root/sai/up/{kit}/p{j:02d}.b64 | cut -c1-8)\"\n")
        open(f"{DL}/out_{K}_{j}.sh", "w").write(blk)
    lst = " ".join(f"{j:02d}" for j in range(1, n + 1))
    cat = " ".join(f"up/{kit}/p{j:02d}.b64" for j in range(1, n + 1))
    cron = ""
    if k["cron"]:
        cron = (f"crontab -l > up/{kit}/cron_before.txt 2>/dev/null\n"
                f"cp up/{kit}/cron_before.txt up/{kit}/cron_new.txt\n"
                f"[ -n \"$(tail -c1 up/{kit}/cron_new.txt)\" ] && echo >> up/{kit}/cron_new.txt\nADD=0\n")
        for key, line, what in k["cron"]:
            cron += (f"grep -qF '{key}' up/{kit}/cron_before.txt || {{ echo '{line}' >> up/{kit}/cron_new.txt; "
                     f"ADD=$((ADD + 1)); }}\n")
        cron += (f"if [ $ADD -gt 0 ]; then\n  N0=$(grep -c \"\" up/{kit}/cron_before.txt); crontab up/{kit}/cron_new.txt\n"
                 f"  N1=$(crontab -l | grep -c \"\"); OK=1\n")
        for key, line, what in k["cron"]:
            cron += f"  [ \"$(crontab -l | grep -cF '{key}')\" = 1 ] || OK=0\n"
        cron += (f"  if [ $OK = 1 ] && [ \"$N1\" -ge $((N0 + ADD)) ]; then echo \"schedule: $ADD line(s) added, all $N0 old "
                 f"kept\"\n  else echo \"SCHEDULE PROBLEM ($N0 before, $N1 now) - put it back: crontab "
                 f"/root/sai/up/{kit}/cron_before.txt\"; fi\nelse echo \"schedule: already there\"; fi\n")
        cron += "echo \"schedule: " + "; ".join(w for _, _, w in k["cron"]) + "\"\n"
    checks = f"f() {{ {FILT}; }}\n" + "".join(f"{c} 2>&1 | f\n" for c in k["checks"])
    run = (f"# BLOCK {n + 1} of {n + 1} - INSTALL {k['title']} (it checks everything first)\n"
           f"bash <<'{K}RUN'\ncd /root/sai || exit 1\n"
           "H=$(TZ=Asia/Kolkata date +%u%H%M); D=${H:0:1}; M=$((10#${H:1:2}*60+10#${H:3:2}))\n"
           "if [ -z \"$NOW\" ] && [ \"$D\" -le 5 ] && { { [ $M -ge 495 ] && [ $M -lt 975 ]; } || { [ $M -ge 1045 ] && "
           "[ $M -lt 1145 ]; }; }; then\n"
           "  echo \"NOT NOW - weekday 8:15-16:15 or 17:25-19:05 IST. Nothing changed.\"; exit 1\nfi\n"
           f"for i in {lst}; do [ -s up/{kit}/p$i.b64 ] || {{ echo \"STOP: block $((10#$i)) is missing - paste it again, "
           f"then this block. Nothing changed.\"; exit 1; }}; done\n"
           f"cat {cat} > up/{kit}/all.b64\n"
           f"GOT=$(md5sum < up/{kit}/all.b64 | cut -c1-8)\n"
           f"[ \"$GOT\" = \"{info['all_md5']}\" ] || {{ echo \"STOP: the data blocks do not match ($GOT, want "
           f"{info['all_md5']}) - send me the BLOCK n SAVED lines. Nothing changed.\"; exit 1; }}\n"
           "python3 - <<'PY' || exit 1\n"
           "import base64, hashlib, json, lzma, os, py_compile, shutil, time\n"
           f"F = json.loads(lzma.decompress(base64.b64decode(open(\"up/{kit}/all.b64\").read())))\n"
           f"WANT = {json.dumps(want)}\n"
           "if not set(F) == set(WANT):\n    raise SystemExit(\"STOP: not the tested files - nothing changed\")\n"
           "for n, txt in sorted(F.items()):\n"
           "    h = hashlib.sha256(txt.encode()).hexdigest()[:12]\n"
           "    if not h == WANT[n]:\n"
           "        raise SystemExit(f\"STOP: {n} is not the tested file (sha {h}) - nothing changed\")\n"
           f"    open(f\"up/{kit}/{{n}}\", \"w\", encoding=\"utf-8\").write(txt)\n"
           f"    py_compile.compile(f\"up/{kit}/{{n}}\", doraise=True)\n"
           "os.makedirs(\"backups\", exist_ok=True)\nst = time.strftime(\"%Y%m%d_%H%M\")\n"
           "for n in sorted(F):\n"
           "    if os.path.exists(n):\n"
           "        if hashlib.sha256(open(n, \"rb\").read()).hexdigest()[:12] == WANT[n]:\n"
           "            print(f\"{n}: already this version (sha {WANT[n]})\")\n            continue\n"
           "        shutil.copy2(n, f\"backups/{n[:-3]}_{st}.py\")\n"
           f"    os.replace(f\"up/{kit}/{{n}}\", n)\n"
           "    print(f\"INSTALLED {n} (sha {WANT[n]})\")\n"
           "PY\n" + cron + f"echo \"--- {k.get('checks_title', 'checks (read-only)')} ---\"\n" + checks + f"echo \"{k['done']}\"\n{K}RUN\n")
    open(f"{DL}/out_{K}_RUN.sh", "w").write(run)
    info["run_bytes"] = len(run.encode())
    json.dump(info, open(f"{DL}/info.json", "w"), indent=1)
    for f in sorted(os.listdir(DL)):
        if f.startswith("out_"):
            b = open(f"{DL}/{f}", "rb").read()
            assert b"!" not in b, f"'!' in {f}"
            assert len(b) <= 3900, f"{f} is {len(b)} bytes"
            print(f"{f}: {len(b):,} B")
    print(json.dumps(info))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "tools")
