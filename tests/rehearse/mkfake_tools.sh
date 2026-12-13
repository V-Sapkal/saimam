#!/bin/bash
# a fake /root/sai for rehearsing the tools paste blocks (build sandbox only): v6.0 live_trader, the server's cron
set -e
R=$(cd "$(dirname "$0")/../.." && pwd)
rm -rf /root/sai /tmp/fakebin /tmp/fakecron.txt
mkdir -p /root/sai/logs /root/sai/data/live /root/sai/data/money /root/sai/data/openpaper /tmp/fakebin
cp $R/server/live_trader.py /root/sai/
echo '{"bot": {"token": "1:FAKE", "chat_id": "1"}}' > /root/sai/telegram.json
echo '{"money": "dry"}' > /root/sai/data/live/live.json
printf 'def get_api():\n    raise RuntimeError("no Angel One in the rehearsal")\n' > /root/sai/angel_session.py
printf 'def get_kite():\n    return None\n' > /root/sai/kite_auth.py
cp $R/tests/rehearse/fake_crontab /tmp/fakebin/crontab && chmod +x /tmp/fakebin/crontab
{ cat $R/server/cron.txt; echo '0,20,30 3 * * 1-5 cd /root/sai && /usr/bin/python3 live_trader.py morning >> logs/live_morning.log 2>&1'; } > /tmp/fakecron.txt
echo "fake server ready"
