# CHECK - is the Telegram bot running, and how is it started? (read-only: it changes nothing)
cd /root/sai && {
echo "1) running now:"; ps -eo pid,etime,comm,args | awk '$3 ~ /^python/ && /tg_bot[.]py/ {print "   pid " $1 ", running " $2 ": " $4 " " $5 " " $6; n++} END {if (n == 0) print "   no tg_bot.py process"}'
echo "2) how it is started:"; crontab -l 2>/dev/null | grep -n "tg_bot" || echo "   not in the crontab"
systemctl list-units --all --no-legend 2>/dev/null | grep -i -E "tg_bot|telegram" || echo "   no systemd service"
echo "3) last log lines:"; tail -n 4 logs/tg_bot.log
echo "4) out-of-memory kills in the last 8 h:"; journalctl -k --since=-8h --no-pager 2>/dev/null | grep -i -E "killed process|out of memory" | tail -3
echo "END"
} 2>&1 | grep -v -i -E "smartconnect|headers|bearer|jwt|token|privatekey|internet address" | sed -E 's/[0-9]{1,3}([-.][0-9]{1,3}){3}/<address>/g' | cut -c1-200
