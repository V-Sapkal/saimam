# saimam - the NSE intraday bot (private)

The code that runs on the VPS (`/root/sai`), how each version was built and tested, and the paste blocks that installed it.
Keys, tokens, `telegram.json`, Angel One / Kite config files, `live.json`, data and logs are never stored here (see `.gitignore`).

- `server/` - the program files as they are on the server (`live_trader.py` is the real-money / practice bot).
- `build/<version>/` - the script that made each version from the one before (every edit must match exactly once).
- `tests/` - a fake Angel One / Kite / Telegram / NSE with a simulated clock; `tests/run_all.sh` runs every scenario,
  `tests/fuzz.py <seed>` one random day with random faults.
- `deliver/<version>/` - the paste blocks sent for the server (each block prints `BLOCK n SAVED <md5>`).
- `notes/` - the plan and the test results behind each version.

Versions: v5.9 (sha 9b0f030d63a8) -> v6.0 (sha c3c1083a60ef, 13 Dec 2026: Shield 3 only at 1x, day stop 4%, stop + target
both at the exchange, brake 15% + review lines, NSE watch-list skip, special-session skip, practice followed to the exit,
morning checks).
