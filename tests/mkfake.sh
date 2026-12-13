#!/bin/bash
# (the install rehearsal as run in the build sandbox: W = the build folder with the v5.9 file, the blocks in deliver/)
# a fake /root/sai for rehearsing the paste blocks (this sandbox only)
set -e
rm -rf /root/sai /tmp/fakebin /tmp/fakecron.txt
mkdir -p /root/sai/logs /root/sai/data/live /root/sai/data/money /root/sai/data/openpaper /root/sai/data/paper /tmp/fakebin
W=/home/claude/work/v60b
cp $W/live_trader.py $W/money_paper.py $W/open_paper.py $W/paper_trader.py /root/sai/
echo '{"bot": {"token": "1:FAKE", "chat_id": "1"}}' > /root/sai/telegram.json
echo '{"money": "dry", "steady": "off", "t920": "off", "money_pots": "on", "money_pots_split": 50.0, "money_pots_lev": 4.75, "preopen": "off"}' > /root/sai/data/live/live.json
echo fake > /root/sai/data/money/models.pkl
cat > /root/sai/angel_session.py <<'P'
def get_api():
    raise RuntimeError("no Angel One in the rehearsal")
P
cat > /root/sai/kite_auth.py <<'P'
def get_kite():
    return None
P
cat > /root/sai/requests.py <<'P'
class R:
    status_code, text = 404, ""
def get(*a, **k):
    raise ConnectionError("no network in the rehearsal")
def post(*a, **k):
    open("/tmp/fake_tg.txt", "a").write(str(k.get("data", {}).get("text", ""))[:300] + "\n---\n")
    return R()
P
cp /home/claude/work/v60b/rehearse/fake_crontab /tmp/fakebin/crontab; : <<'P'
#!/bin/bash
if [ "$1" = "-l" ]; then cat /tmp/fakecron.txt 2>/dev/null; exit 0; fi
if [ "$1" = "-" ]; then cat > /tmp/fakecron.txt; exit 0; fi
P
chmod +x /tmp/fakebin/crontab
cp /home/claude/inbox/zip1/extracted/cron.txt /tmp/fakecron.txt
rm -f /tmp/fake_tg.txt
echo "fake server ready"
