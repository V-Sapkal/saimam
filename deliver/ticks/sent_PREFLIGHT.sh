# PRE-FLIGHT - the 9:00 recorder, checked exactly the way cron will start it (read-only; changes nothing)
cd /root/sai && {
echo "1) the schedule line:"; crontab -l | grep -F 'tick_rec.py run' | cut -c1-200
echo "2) cron's way, with the caps:"; flock -n /tmp/tick_rec.lock systemd-run --scope --quiet -p CPUQuota=30% -p MemoryMax=400M nice -n 10 /usr/bin/python3 tick_rec.py selftest
echo "3) cron's python has Kite's stream library:"; /usr/bin/python3 -c "from kiteconnect import KiteTicker; import twisted, autobahn; print('   OK')"
echo "4) the Nifty 200 list:"; /usr/bin/python3 -c "import tick_rec as T; print('  ', len(T.n200()), 'stocks')"
echo "5) the futures it will ask for:"; /usr/bin/python3 -c "import tick_rec as T; print('  ', ' '.join(T.fut_keys(T.now())))"
echo "6) free disk:"; df -h /root | tail -1 | awk '{print "   " $4 " free"}'
echo "7) connector:"; systemctl is-active sai-connector caddy | tr '\n' ' '; echo
echo "END"
} 2>&1 | grep -v -i -E "smartconnect|headers|bearer|jwt|token|privatekey|internet address" | sed -E 's/[0-9]{1,3}([-.][0-9]{1,3}){3}/<address>/g' | cut -c1-200
