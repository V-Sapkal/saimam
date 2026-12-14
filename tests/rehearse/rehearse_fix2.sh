#!/bin/bash
# rehearse FIX 2 (connector 2.0.2) on a fake VPS in today's state: 2.0 kit + FIX (2.0.1) pasted, Caddyfile root:root 640,
# so the fake Caddy "fails" like the real one did (it runs as user caddy). Needs a caddy group.  rehearse_fix2.sh [out|sent]
R=$(cd "$(dirname "$0")/../.." && pwd); P=${1:-out}; D=$R/deliver/conn; M=$R/tests/rehearse/mkfake_tools.sh
export PATH=/tmp/fakebin:$PATH SC_ETC=/tmp/fakeetc SC_PORT=47999 SC_TEST_BASE=http://127.0.0.1:47999 PYTHONPATH=$R/tests/rehearse/fakepy
getent group caddy >/dev/null || groupadd -r caddy
paste_block() { (cd /root && bash -i < "$1" 2>/dev/null | grep -a -v "^root@\|^exit$\|^> "); }
say() { echo; echo "######## $*"; }
clock() { printf '#!/bin/bash\nif [ "$1" = "+%%u%%H%%M" ]; then echo %s; else /bin/date "$@"; fi\n' "$1" > /tmp/fakebin/date; chmod +x /tmp/fakebin/date; }
fakes() {
  w() { printf '#!/bin/bash\n%s\n' "$2" > /tmp/fakebin/$1; chmod +x /tmp/fakebin/$1; }
  w ip 'echo "2: eth0    inet 127.0.0.1/8 scope global eth0"'
  w ss 'true'
  w apt-get 'echo "apt $*" >> /tmp/fakesys.log; printf "#!/bin/bash\necho caddy \$* >> /tmp/fakesys.log\n" > /tmp/fakebin/caddy; chmod +x /tmp/fakebin/caddy'
  w ufw 'echo "Status: inactive"'
  w journalctl 'echo "Error: reading config file: open /etc/caddy/Caddyfile: permission denied"'
  cat > /tmp/fakebin/systemctl <<'S'
#!/bin/bash
echo "systemctl $*" >> /tmp/fakesys.log
cf=/tmp/fakeetc/caddy/Caddyfile
if [ "$1" = is-active ]; then
  if [ "$2" = caddy ]; then
    if [ -f /tmp/caddy_dead ]; then echo failed
    elif [ -f $cf ] && { [ "$(stat -c %G $cf)" = caddy ] || [ "$(stat -c %a $cf)" = 644 ]; }; then echo active
    else echo failed; fi
  else echo active; fi
fi
if [[ "$*" == *sai-connector* ]] && [[ "$*" == *restart* || "$*" == *--now* ]]; then
  pkill -f "sai_connector.py serve"; sleep 0.3; cd /root/sai
  SAI=/root/sai SC_PORT=47999 /usr/bin/python3 /root/sai/sai_connector.py serve </dev/null >/dev/null 2>&1 &
  sleep 0.8
fi
true
S
  chmod +x /tmp/fakebin/systemctl
}
vps_now() {   # today's VPS at 10:01: 2.0 kit (NOW=1), then FIX (2.0.1) -> Caddy failed (Caddyfile root:root 640)
  rm -rf /tmp/fakeetc /tmp/fakesys.log /tmp/fakebin/caddy /tmp/caddy_dead; pkill -f "sai_connector.py serve"
  $M >/dev/null; fakes; clock 10958; echo 127.0.0.1 > /tmp/fakedoh.txt
  for k in 1 2 3 4 5; do paste_block $D/sent_CN_$k.sh >/dev/null; done
  paste_block $D/sent_CN_NOW.sh >/dev/null
  paste_block $D/sent_CN_FIX.sh | grep -a -E "INSTALLED" | cut -c1-60
  echo "state: $(stat -c '%U:%G %a' /tmp/fakeetc/caddy/Caddyfile), fake Caddy: $(systemctl is-active caddy)"
}
say "A. today's VPS: FIX 2 pasted"
vps_now
paste_block $D/${P}_CN_FIX2.sh | tee /tmp/fix2_out1.txt
S=$(cat /root/sai/data/connector/secret); grep -q "$S" /tmp/fix2_out1.txt && echo "LEAK: the secret was printed" || echo "the secret was not printed"
echo "sha now: $(sha256sum /root/sai/sai_connector.py | cut -c1-12); fake Caddy: $(systemctl is-active caddy)"
say "B. FIX 2 pasted again"
paste_block $D/${P}_CN_FIX2.sh | tail -5
say "C. Caddy still fails for some other reason"
touch /tmp/caddy_dead
paste_block $D/${P}_CN_FIX2.sh | tail -4
pkill -f "sai_connector.py serve"; rm -f /tmp/fakebin/date /tmp/fakedoh.txt /tmp/caddy_dead
