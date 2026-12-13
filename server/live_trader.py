#!/usr/bin/env python3
"""live_trader.py v6.0 - REAL MONEY: MONEY MODE (v5.7: the money AI's shorts, Rs1.3 lakh a trade) or STEADY (the 2 best
shorts + the best buy in the pre-open auction, day lock), else the main bot's 9:20 pick; real Angel One orders
v5.1 (2026-11-15): short, plain Telegram messages (user: "loss -800, profit 600, buy SBI at 500 sold at 600 - not long
text"); the full text still goes to the log. Telegram /stop is the kill switch (as before), /resume allows trading.
v5.2 (2026-11-17): on the first real Steady days Angel One refused 4 of 6 picks ("The order cannot be processed as the
token is categorised under cautionary listings by the exchange" - error AB4036, stocks under the exchange's
surveillance). Now a refused or failing pick is replaced at once by the next one of the AI's list (shorts S7, buys S9),
such stocks are skipped for 21 days (data/live/blocked.json), the pre-open limit is 5% from the 9:06 price (was 2%:
it would have missed 6 of 24 paper legs), and the SmartAPI library's failed-request lines lose their headers.
v5.3 (2026-11-18): the DAY STOP. At each 5-minute mark, beside the day lock, the same day money (closed legs + open
legs at the last price minus closing costs) is checked against steady_daystop_pct of the money traded: once the day
is down that much, every open Steady leg is closed ("day stop"). 0 = off (the default). Each leg keeps its own
stop-loss order at the exchange. 'python3 live_trader.py daystop 2.5' sets it (percent), 'daystop off' switches it off.
v5.4 (2026-11-23): the 9:20 backup trade can be switched off ('python3 live_trader.py t920 off', back with 't920 on'):
then only Steady trades real money. An open 9:20 trade from before is still looked after, and the check no longer
needs the paper bot's 8:30 schedule line.
v5.5 (2026-11-27): a stock put in for a refused one (caution list) gets its own Angel One margin check and is cut so
that all the orders together stay within 95% of the cash (that day the swapped-in buy was rejected for 'Insufficient
Funds'); a money rejection is tried once more, smaller, also when it shows only at the end of the 9:06 check.
v5.6 (2026-11-27): Steady passes over a pick priced under steady_min_price at 9:06 and takes the next one (the risk
lab: skipping picks under Rs20 kept the profit about the same and cut the worst day by a third). 0 = off (the
default); 'python3 live_trader.py minprice 20' sets it, 'minprice off' switches it off.
v5.7 (2026-12-02): MONEY MODE - the Rs1.3 lakh strategy of the 3-year real-money lab (user 1-2 Dec: "Ok", "Do it now").
At 9:06 the money AI's list (money_paper.py morning -> data/money/picks_<date>.json, best first) gives the day's
shorts; they go into the pre-open auction as Steady's do (limit 5% under the 9:06 price, refused stocks swapped for the
next ones, the margin check). Size: under Rs39k in the account 2 legs of half of min(Rs1.3 lakh, money x 5), any pick;
from Rs39k 1 leg of Rs1.3 lakh (only picks with a stop-risk of 0.25 or less), and with "money_grow" on one more Rs1.3
lakh leg for every Rs39k (Rs78k = 2 ... Rs1.95 lakh = 5, the most); the first 10 trades at 1x (the proof trades).
Exit: stop 5% as a stop-loss order at the exchange; once the price is 1% in profit that order is swapped for a resting
target order at 2% (Angel One takes one exit order at a time), swapped back when the price returns to the entry; the
bot closes at once if the price passes the stop while the target waits; out at 15:05. No day lock, no day stop, and no
Steady, old pre-open or 9:20 trade while money mode is on or dry. The warning rule: 10 or fewer winners in the last
20 trades, or less than -Rs10,000 over them, puts money mode back to a dry run with an alert. Files:
data/live/money_<date>.json, money_journal.csv, money_log.csv. 'python3 live_trader.py money off | dry | on',
'money grow on | off'. Steady and money mode are never both on (switching one on switches the other off).
v5.8 (2026-12-07): MONEY MODE sharpened by the master20 lab (6 Dec, real rules; user 7 Dec: "Do it then"): target 3%
(was 2%: better in each of the 3 months of 5-min bars), out at 14:00 (was 15:05), and SMART SIZES ("money_smart":
"on"): the day's legs share the money they would have had by the AI's order - the best quarter x2, the next x1, then
x0.75 and x0.5 (each at most twice an even share; never more money in all than before; a stock put in for a refused
one gets the refused leg's size) - and a pick whose forecast is under money_min_pred (Safe TOM: 0.1%) is passed
over (3 years:
fewer losing days). 'python3 live_trader.py money smart on | off', 'money target 3', 'money exit 14:00'.
v5.8 SAFE TOM (2026-12-07, user 15:06 "Make bot of it"; work/max research lab, 3 years + 3 months of real-rules tests):
a pick needs a forecast of at least 0.1% (money_min_pred), and on the TURN-OF-THE-MONTH days (the last trading day of a
month and the first 3 of the next; "money_tom": "on") money mode does not trade at all (those days were the weakest in
each of 2024, 2025 and 2026); growth goes on up to money_max_legs = 20 legs of Rs1.3 lakh (Rs7.8 lakh) and then the legs
get bigger: all the money x 5/1.5 shared by 20 legs (30 from Rs25 lakh, 40 from Rs35 lakh: money_big_k / money_big_at);
the stop-risk filter is for the Rs1.3 lakh legs only; the 9:06 band / pre-open quotes come in one Angel One call.
'python3 live_trader.py money tom on | off', 'money minpred 0.1 | off'.
v5.8 SPLIT (2026-12-07, user 16:53: "if account have 1 lakh then safe tom will use 70k and sai60 will use 30k"): money
mode has two parts - SAI 60 on money_sai60 = Rs30,000 of the account (2 legs of about Rs65,000, forecast >= 0%, any
stop-risk while its legs are halves) on EVERY trading day, turn-of-the-month days too, on stocks the Safe TOM part did not
take that day; SAFE TOM on the rest with its own rules (3 years from Rs30k, work/max split_fixed30.py: Rs16 lakh in 19.4
months instead of 24, smaller falls, ~6 losing days a month instead of 4). Rank sizes only once the legs are bigger
(Rs7.8 lakh): below that even legs did better (split_sai_tom.py). 'python3 live_trader.py money sai60 30000 | off'.
v5.8 BRAKE: the warning rule looks at the last money_warn_days = 10 trading days with money trades (once 20 trades are
done since 'money on'): 45% or fewer winners (money_warn_wins_pct), or a loss of more than 20% of the account
(money_warn_loss_pct) -> a dry run + alert. The v5.7 rule (the last 20 trades: 10 or fewer won, or under -Rs10,000) would
have stopped the Sai 60 + Safe TOM bot ~18 times a year in the 3-year test; this one ~0.4 times a year, and it still
stops a bot whose edge is gone within about a month (work/max brake3y.py). money_warn_days 0 = the v5.7 rule.
v5.9 POTS (2026-12-09, user 08:06: "Max + alone full 5x compounding + shield 3 alone full 5x compounding ... go god
mode"; two pots, each compounding, full 5x): "money_pots": "on" splits the money into two pots that grow on their own
(data/live/pots.json; 50/50 at the start: money_pots_split): MAX+ (forecast -0.1% or more, every trading day; bigger
legs sized by the forecast) and SHIELD 3 (Safe TOM's forecast 0.1%, not on the turn-of-the-month days; it sits out the
day after the Nifty rose over 0.302% and broad gap-up mornings over 0.381%, and passes over stocks that closed in the
top 31% of yesterday's range - the paper bot's 9:06 rows). Each pot trades its money x 4.75 (money_pots_lev; 1x for
the proof trades): 2 legs while that is under Rs2.6 lakh, then one leg per Rs1.3 lakh (stop-risk <= 0.25) up to Rs26
lakh, then 20 / 30 / 40 legs. The Shield pot picks first; both pots may short the same stock (one order, the sizes add
up, the result is shared by size). Each morning the pots follow the account (deposits and withdrawals keep their
shares). The brake's loss limit in pots mode is 30% of the account (money_pots_warn_loss_pct: 20% would stop a 4.75x
bot ~1.3 times a year in the test, 30% ~0.5). 3-year data, Rs30k start, 5 seeds x 35 starts (work/pots): 12 months
Rs8.5 lakh (bad 10%: Rs4.1 lakh), 24 months Rs44 lakh; other stocks only: Rs6.9 lakh; monthly rebalancing, a size
brake, 4.5x and lending Shield's idle money were all worse. 'python3 live_trader.py money pots on | off | split 50 |
reset'. PRACTICE MONEY (user 09:11: "first you gonna test it without money"): a money-mode dry run on an empty account
(under Rs1,000) is sized from money_dry_cash (Rs30,000) and goes on past the drawdown guard - no order is ever placed.
v6.0 SAFE START (2026-12-13, the outside review's agreed list; user: "do 1 and 2 in this build"): 'setup60' sets money mode
to SHIELD 3 ONLY (money_pots_split 0) at 1x (money_pots_lev 1: Rs30k -> 2 sells of Rs15k; 'money lev 1.5 | 2' only once the
practice fills match the test), legs of at least money_min_leg (Rs10,000; else 1 leg). The DAY STOP: once the day's money
(closed legs + open legs at the last price less closing costs) is down money_daystop_pct = 4% of the morning's money (2
checks in a row, every 3 s), every leg is closed. BOTH EXIT ORDERS at the exchange ("money_dual": "on"): from 9:15 the target
order rests beside the stop-loss order (no time without a stop); the first to fill wins and the other is cancelled at the
next check (3 s); both filled in a fast market -> the extra shares are closed at once; a target order Angel One refuses ->
the stop stays and the bot closes at the target itself; an unreadable order list -> the trade book counts the fills (no more
'closed outside' at Rs0), asked again for up to 10 minutes. The brake's loss limit is 15% and the REVIEW lines
(money_review): the real trades averaging under -0.65% over the last 15, -0.34% over 30 or -0.05% over 60 -> practice +
alert. NSE WATCH LIST ("money_watch"): a pick on NSE's GSM / long or short-term ASM / ESM / insolvency list (the day's
REG_IND file, downloaded before 9:06, else the newest within 7 days) is passed over. SPECIAL SESSIONS ("money_special"): no
trade on the first trading day after a special session (Muhurat, a weekend session: Kite's NIFTY 50 5-minute candles of the
last 10 days + the known dates + money_special_days). PRACTICE: a dry run follows each would-be trade to its exit on live
prices (in at the 9:15 open, stop 5% / target 3%, the day stop, out at 14:00) and every signal goes to
data/live/money_track.csv (9:06 price, forecast, limit, 9:15 open, filled or not, exit reason / price / time; real money:
the fill vs the open, refusals, the stop fill vs the trigger). MORNING CHECKS (cron 8:30 / 8:50 / 9:00): a Telegram alert
while Kite is not logged in, and at 9:00 'no trade today' with the reason (no Kite login, the paper bot's data not ready, a
skip day).
v5 = v4 + STEADY (the user's choice after DAILY LAB, 2026-11-08; on paper since 9 Nov: open_paper v1.4 steady.csv):
at 9:06 the 9:15 paper bot's 9:06 picks - the AI's 2 best shorts (S7) and its best buy (S4) - go in as LIMIT orders in
the pre-open, sharing all the money x 5 (the first Steady day 1x: steady_proof_days); a short fills at the 9:15 open if
that is at most pre_limit_pct = 2% under its 9:06 price, the buy if at most 2% over. 9:15:02 each leg is settled
(v4's pre-open settle, either side) -> a stop-loss order at the exchange for each filled leg (stop 5%), target 3%,
and at every 5-minute mark (9:20, 9:25 ... 15:05, as the paper counts it at the 5-min closes) the day's money (closed
legs + open legs at the last price minus closing costs) is checked: once it is up steady_lock_pct = 0.25% of the
money traded (Rs250 on Rs1 lakh) every leg is closed; out by 15:10; kill switch, watchdog and the 15:12 close cover
every leg. On a day a leg fills, the 9:20 trade sits out (and the old 1-short pre-open trade never runs while Steady
is on). "steady": "dry" (default) = a dry run at 9:06 (no order), "on" = real money (only after the 9:16 order drill
and the pre-open drill passed), "off". Files: data/live/steady_<date>.json, steady_journal.csv (a line per leg),
steady_log.csv. 'python3 live_trader.py steady off | dry | on'.
v4 (2026-11-05): the 9:06 pick in the pre-open auction, else the main bot's 9:20 pick:
v4 = v3 + THE PRE-OPEN TRADE (user 2026-11-05: "auto start it if it passed then automatically start with real money";
"9:20 bot sits out"): the 9:15 paper bot's 9:06 pick (open_paper v1.3: the day's best short from the auction's
indicative price) goes in as a LIMIT short in the pre-open (by 9:06:50; it fills at the 9:15 open price when that is at
most pre_limit_pct = 2% under the 9:06 price) -> 9:15:02: the rest is cancelled and the position decides (Angel One's
order list can miss pre-open orders around the open) -> stop-loss order at the exchange, target, 15:10, kill switch,
watchdog and 15:12 close exactly as the 9:20 trade. A day it fills, the 9:20 trade sits out; no fill -> the 9:20 trade
goes on. "preopen": "auto" (default) = a dry run (no order, Telegram shows what it would do) until the pre-open drill
and the 9:16 order drill have passed and the 9:06 pick has 5 paper days (data/openpaper/early.csv) averaging 0% or
more after costs; then real money from the next morning on (data/live/preopen_on.json). The first pre-open trade is a
1x proof (pre_proof_trades). Log: data/live/preopen_log.csv. 'python3 live_trader.py pre off | dry | auto'.
v3 (2026-11-01) = v2 + COMPOUNDING (compound_lab 2026-11-01): every trade is sized from ALL the money in the account
that morning ("capital": "all"), green 1st-candle pick x5, red pick x2 (the best plan whose deepest fall stayed under
50% with all 6 entry MLs); no new trades once the account is max_drawdown_pct (50%) below its highest morning value
(instead of v2's fixed Rs10,000 loss limit, which compounding outgrows); one trade never bigger than max_position.
Lessons from the tests, built in:
  * money by the 1st 5-min candle (CANDLE MONEY / CANDLE ROBUST / COMPOUND LAB): green-candle picks made +2.55% a trade,
    red ones +0.32% -> green pick = the account x leverage, red = x red_leverage
  * the very first real trade is a proof trade at 1x (proof_trades in live.json)
  * exit always stop 5% / target 5% from the real fill (MORE CHECK: "always 5%/5%" beat the monthly exit)
  * skip when the upper circuit is nearer than the stop (AGOL froze before its stop: -7.4%), when the buy-sell gap is
    over 1% or one side of the book is empty (SHIVCHEM: -5.9%)
  * the stop is a STOP-LOSS order at the exchange right after the fill: it works even if this server stops
Every trade (at most one a day): LIMIT sell (no market orders for API algos since 1 April 2026) -> stop-loss order ->
target / 15:10 / kill switch -> buy back -> flat check. Telegram at every step.
    python3 live_trader.py live       cron 9:01 Mon-Fri (the pre-open part at 9:06; the order drill at 9:16 if it has
                                      not passed yet; the 9:20 pick)
    python3 live_trader.py watchdog   cron every 5 min: picks up an open trade after a crash
    python3 live_trader.py close      cron 15:12: squares off anything left if the main run died
    python3 live_trader.py check      read-only (no orders): Angel One login + cash, Kite, paper bots, schedule
    python3 live_trader.py drill      market hours: 3 test orders that cannot fill (placed, checked, cancelled)
    python3 live_trader.py status | stop (kill switch: closes an open trade, no new ones) | start
    python3 live_trader.py pre off | dry | auto   the pre-open trade: never / dry run only / auto (the default)
    python3 live_trader.py steady off | dry | on  v5: Steady never / a dry run at 9:06 (the default) / real money
    python3 live_trader.py money off | dry | on   v5.7: money mode never (the default) / a dry run at 9:06 / real money
    python3 live_trader.py money grow on | off    v5.7: one more Rs1.3 lakh trade for every Rs39k (up to 5) / 1 a day
    python3 live_trader.py money smart on | off   v5.8: smart sizes + no pick with a forecast under 0% (the default) /
                                                  even sizes, any forecast
    python3 live_trader.py money target 3         v5.8: money mode's target in % (1-10; the default 3)
    python3 live_trader.py money exit 14:00       v5.8: money mode's time to close everything (9:20-15:10; default 14:00)
    python3 live_trader.py money tom on | off     v5.8 Safe TOM: no money trade on the turn-of-the-month days (default on)
    python3 live_trader.py money minpred 0.1      v5.8 Safe TOM: the lowest forecast (%) a pick needs (0.1; 'off' = any)
    python3 live_trader.py money sai60 30000      v5.8 split: Sai 60 on Rs30,000 of the account every trading day, Safe
                                                  TOM on the rest ('off' = Safe TOM on all the money)
    python3 live_trader.py money pots on | off    v5.9: two pots - Max+ and Shield 3 - each growing on its own at 4.75x
    python3 live_trader.py money pots split 50    v5.9: Max+'s % of the money (the pots start again from it)
    python3 live_trader.py money pots reset       v5.9: the pots start again from the split
    python3 live_trader.py setup60                v6.0: the agreed settings (Shield 3 only, 1x, day stop 4%, both exit
                                                  orders, brake 15% + review lines, watch list, special days); money mode
                                                  itself (off / dry / on) is not changed
    python3 live_trader.py morning                v6.0: cron 8:30 / 8:50 / 9:00 - Kite alerts, 'no trade today' + why
    python3 live_trader.py money lev 1            v6.0: each pot's money x this (start 1; more only once practice matches)
    python3 live_trader.py money daystop 4 | off  v6.0: close every leg once the day is down 4% of the morning's money
    python3 live_trader.py money dual on | off    v6.0: stop + target both at the exchange (off = the v5.9 swap at +1%)
    python3 live_trader.py money watch on | off   v6.0: pass over stocks on NSE's watch lists (GSM / ASM / ESM / IRP)
    python3 live_trader.py money special on | off | add 2027-11-07 | list   v6.0: the special-session skip
    python3 live_trader.py money minleg 10000     v6.0: the smallest leg in rupees (a smaller pot trades 1 leg)
    python3 live_trader.py money review on | off  v6.0: the review lines (-0.65% / 15, -0.34% / 30, -0.05% / 60 trades)
    python3 live_trader.py money track            v6.0: the practice and real signals so far (read-only)
"""
import os, sys, json, math, time, csv, fcntl, re, hashlib, gzip
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

VERSION = "v6.0"
SAI = os.environ.get("SAI", "/root/sai")
sys.path.insert(0, SAI)
IST = ZoneInfo("Asia/Kolkata")
OUT = f"{SAI}/data/live"
CFG, JOUR, STOPF, DRILLF = f"{OUT}/live.json", f"{OUT}/live_journal.csv", f"{OUT}/STOP", f"{OUT}/drill_ok.json"
PEAKF = f"{OUT}/peak.json"                                 # the highest morning money (the drawdown guard)
SCRIP = f"{OUT}/scrip_nse.json"
PAPER_J, PAPER_STOP = f"{SAI}/data/paper/journal.csv", f"{SAI}/data/paper/STOP"
SCRIP_URL = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
HOLIDAYS = {"2026-11-10", "2026-11-24", "2026-12-25"}           # NSE trading holidays left in 2026
DEF = {"enabled": True, "capital": "all", "leverage": 5.0, "red_leverage": 2.0, "proof_trades": 1,
       "stop_pct": 5.0, "target_pct": 5.0, "max_drawdown_pct": 50.0, "max_total_loss": 0.0, "max_position": 2500000.0,
       "max_spread_pct": 1.0, "static_ip": "", "preopen": "auto", "pre_limit_pct": 2.0, "pre_proof_trades": 1,
       "steady": "dry", "steady_proof_days": 1, "steady_stop_pct": 5.0, "steady_target_pct": 3.0, "steady_lock_pct": 0.25,
       "steady_shorts": 2, "steady_buys": 1, "steady_limit_pct": 5.0, "steady_block_days": 21,
       "steady_daystop_pct": 0.0, "t920": "on", "steady_min_price": 0.0,
       "money": "off", "money_grow": "on", "money_size": 130000.0, "money_cushion": 39000.0, "money_step": 39000.0,
       "money_max_legs": 20, "money_proof_trades": 10, "money_stop_pct": 5.0, "money_target_pct": 3.0,
       "money_swap_pct": 1.0, "money_max_swaps": 6, "money_limit_pct": 5.0, "money_risk_max": 0.25,
       "money_min_price": 20.0, "money_exit": "14:00", "money_warn_n": 20, "money_warn_wins": 10,
       "money_warn_loss": 10000.0, "money_warn_days": 10, "money_warn_wins_pct": 45.0,
       "money_warn_loss_pct": 20.0, "money_smart": "on", "money_min_pred": 0.1, "money_tom": "on",
       "money_big_k": [20, 30, 40], "money_big_at": [2500000.0, 3500000.0],
       "money_sai60": 30000.0, "money_sai60_minpred": 0.0, "money_pots": "off", "money_pots_split": 50.0,
       "money_pots_lev": 4.75, "money_shield_nifty": 0.302, "money_shield_mktgap": 0.381, "money_shield_cpos": 0.69,
       "money_shield_minpred": 0.1, "money_maxp_minpred": -0.1, "money_pots_warn_loss_pct": 15.0,
       "money_dry_cash": 30000.0, "money_min_leg": 10000.0, "money_daystop_pct": 4.0, "money_dual": "on",
       "money_watch": "on", "money_special": "on", "money_special_days": [], "money_review": "on",
       "money_review_lines": [[15, -0.65], [30, -0.34], [60, -0.05]]}
ENTRY_UNDER, EXIT_OVER, STOP_ROOM = 0.003, 0.003, 0.01     # entry limit under the bid, buy-back over the ask, stop limit
FILL_WAIT, POLL, POS_EVERY, TRIG_WAIT = 15, 3, 30, 15      # seconds
CIRCUIT_EXTRA = 0.5                                        # the upper circuit must be >= stop_pct + 0.5% away
SKIP = ("no trade", "PAUSED", "no Kite login", "market closed", "error", "started too late")
NSE_TICKS = [(250, 0.01), (1000, 0.05), (5000, 0.10), (10000, 0.50), (20000, 1.00), (1e18, 5.00)]
JCOLS = ["date", "status", "stock", "candle", "leverage", "qty", "entry_avg", "stop_trigger", "target", "exit_reason",
         "exit_avg", "gross_rs", "charges_rs", "net_rs", "entry_order", "stop_order", "notes", "account_rs"]
DONE = ("complete", "cancelled", "rejected")
OPENING = ("ordering", "entered", "protected")
AUTH = ("ag8001", "ag8002", "ag8003", "ab1010", "invalid token", "token expired", "session expired", "invalid session",
        "unauthori", "tokenexception", "please login")
RELOG = {"n": 0, "at": None}
OPX = f"{SAI}/data/openpaper"                              # v4: the 9:15 paper bot's files (the 9:06 pick, early.csv)
PRE_DRILLF, PRE_ONF, PRE_LOGF = f"{OUT}/preopen_drill.json", f"{OUT}/preopen_on.json", f"{OUT}/preopen_log.csv"
PRE_DAYS = 5                                               # paper days of the 9:06 pick before real money
PICK_BY, ORDER_BY, LATE_CANCEL, SETTLE = (9, 6, 40), (9, 6, 50), (9, 7, 55), (9, 15, 2)
PLCOLS = ["date", "mode", "stock", "price_906", "gap_906", "limit", "qty", "leverage", "order", "status", "filled", "avg",
          "open", "notes"]
LOCK = {"f": None}


def get_lock(wait_s):
    """the one-run-at-a-time lock (data/live/live.lock); waits up to wait_s real seconds -> True / False"""
    os.makedirs(OUT, exist_ok=True)
    f = open(f"{OUT}/live.lock", "w")
    end = time.time() + wait_s
    while True:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            LOCK["f"] = f
            return True
        except OSError:
            if time.time() >= end:
                f.close()
                return False
            time.sleep(0.5)


def release_lock():
    f, LOCK["f"] = LOCK["f"], None
    if f is not None:
        try:
            f.close()
        except Exception:
            pass


def now():
    return datetime.now(IST)


def nap(sec):
    time.sleep(sec)


def at(h, m, s=0):
    return now().replace(hour=h, minute=m, second=s, microsecond=0)


def log(s=""):
    print(f"{now():%H:%M:%S} {s}", flush=True)


def tg(text):
    """Telegram (telegram.json, the same as the paper trader); never stops the run"""
    try:
        import requests
        with open(f"{SAI}/telegram.json") as fh:
            d = json.load(fh)
        flat = {}

        def walk(x):
            if isinstance(x, dict):
                for k, v in x.items():
                    walk(v) if isinstance(v, (dict, list)) else flat.setdefault(str(k).lower(), v)
            elif isinstance(x, list):
                for v in x:
                    walk(v)
        walk(d)
        tok = next((str(v) for k, v in flat.items() if "token" in k and ":" in str(v)), None)
        chat = next((v for k, v in flat.items() if "chat" in k and str(v).strip()), None)
        if tok and chat is not None:
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage", data={"chat_id": chat, "text": text[:4000]},
                          timeout=15)
    except Exception:
        pass


EM = dict(green="\U0001F7E2", red="\U0001F534", ok="\u2705", no="\u274C", lock="\U0001F512", sum="\U0001F4CA",
          prac="\U0001F4CB", sent="\U0001F7E1", warn="\u26A0\uFE0F", stop="\u26D4", to="\u2192")
WHY_TXT = (("day stop", "day loss limit"), ("no stop order", "closed for safety: no stop-loss order"), ("stop order lost", "closed for safety"),
           ("target", "target hit"), ("day lock", "day profit locked"), ("15:10", "15:10 close"), ("15:05", "15:05 close"),
           ("15:12", "15:12 close"), ("kill", "stopped by you"), ("outside", "closed outside the bot"),
           ("stop", "stop-loss"))


def inr(v, sign=False):
    """rupees the Indian way: Rs1,00,000 (sign: +Rs500 / -Rs500)"""
    v = float(v)
    s = str(int(round(abs(v))))
    if len(s) > 3:
        head, parts = s[:-3], [s[-3:]]
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        s = ",".join(([head] if head else []) + parts)
    return ("-" if v < 0 and s != "0" else "+" if sign and s != "0" else "") + "Rs" + s


def why_txt(r):
    low = str(r or "").lower()
    m = re.match(r"(\d{1,2}:\d{2}) exit", low)              # v5.8: money mode's own time (14:00 exit -> 14:00 close)
    if m:
        return f"{m.group(1)} close"
    return next((t for k, t in WHY_TXT if k in low), str(r or ""))


def trade_line(sym, side, a_in, a_out, net, reason=""):
    """'SBIN: bought at 500.00, sold at 600.00 -> PROFIT Rs600 (target hit)' with a green / red mark"""
    first, then = ("sold", "bought back") if side < 0 else ("bought", "sold")
    v = float(net)
    return (f"{EM['green'] if v >= 0 else EM['red']} {sym}: {first} at {float(a_in):.2f}, {then} at {float(a_out):.2f} "
            f"{EM['to']} {'PROFIT' if v >= 0 else 'LOSS'} {inr(abs(v))}" + (f" ({why_txt(reason)})" if reason else ""))


def pnl(v):
    v = float(v)
    return f"{EM['green']} PROFIT {inr(abs(v))}" if v >= 0 else f"{EM['red']} LOSS {inr(abs(v))}"


def plain(text):
    """the Telegram form of a message that has no short form of its own"""
    t = str(text)
    low = t.lower()
    if t.startswith("LIVE ALERT "):
        return f"{EM['warn']} ALERT " + t[len("LIVE ALERT "):]
    if t.startswith("LIVE TRADER") and "crashed" in low:
        return f"{EM['warn']} " + t
    if "kill switch on" in low and "no real trade" in low:
        return f"{EM['stop']} Stopped - no real trades today"
    t = re.sub(r"^LIVE STEADY \d{4}-\d\d-\d\d: ", "Steady: ", t)
    t = re.sub(r"^LIVE STEADY ", "Steady ", t)
    t = re.sub(r"^LIVE MONEY \d{4}-\d\d-\d\d: ", "Money: ", t)
    t = re.sub(r"^LIVE MONEY ", "Money ", t)
    t = re.sub(r"^LIVE: ", "", t)
    return re.sub(r"^LIVE \d{4}-\d\d-\d\d:? ", "", t)


def hide_api_secrets():
    """v5.2: the SmartAPI library logs a failed request with its headers (API key, login token) and its request body
    (at login: the password) - those parts are cut out before the line reaches the log"""
    try:
        import logging
        import logzero

        class Hide(logging.Filter):
            def filter(self, r):
                try:
                    m = re.sub(r"(Headers|Request): \{.*?\}", r"\1: (hidden)", str(r.getMessage()))
                    r.msg, r.args = re.sub(r"Bearer [A-Za-z0-9._\-]+", "Bearer (hidden)", m), ()
                except Exception:
                    pass
                return True
        for lg in (logzero.logger, logging.getLogger("logzero_default"), logging.getLogger("SmartApi"),
                   logging.getLogger("SmartApi.smartConnect")):
            if not any(type(f).__name__ == "Hide" for f in lg.filters):
                lg.addFilter(Hide())
    except Exception:
        pass


hide_api_secrets()


def say(text, short=None):
    """v5.1: the full text to the log; Telegram gets the short form (the full text if making it fails)"""
    log(text)
    s = None
    try:
        s = (short() if callable(short) else short) or plain(text)
    except Exception as e:
        log(f"  (short Telegram text failed: {type(e).__name__}: {str(e)[:80]} - the full text is sent)")
    tg(s or text)


def cfg():
    c = dict(DEF)
    try:
        with open(CFG) as fh:
            c.update(json.load(fh))
    except Exception:
        pass
    return c


def get_api():
    from angel_session import get_api as g
    return g()


def is_auth(x):
    """a login / session error (Angel One answer dict or exception text)"""
    if isinstance(x, dict):
        if x.get("status") is not False:
            return False
        x = f"{x.get('errorcode', '')} {x.get('message', '')}"
    t = str(x).lower()
    return any(w in t for w in AUTH)


def relogin():
    """a fresh Angel One session after a login error (at most 3 a run, 60 s apart)"""
    if RELOG["n"] >= 3 or (RELOG["at"] is not None and (now() - RELOG["at"]).total_seconds() < 60):
        raise RuntimeError("Angel One login error (no more re-login tries now)")
    RELOG["n"] += 1
    RELOG["at"] = now()
    log("  Angel One login rejected - getting a fresh session")
    try:
        import importlib
        import angel_session as A
        f = getattr(A, "refresh_if_needed", None)
        if callable(f):
            f()
        importlib.reload(A)
    except Exception as e:
        log(f"  (re-login helper: {type(e).__name__}: {str(e)[:80]})")
    return get_api()


def get_kite():
    try:
        import kite_auth
        return kite_auth.get_kite()
    except BaseException:
        return None


def kite_ok(k):
    try:
        return k is not None and bool(k.profile())
    except Exception:
        return False


# ---------------------------------------------------------------- prices on the tick
def table_tick(price):
    return next(t for upto, t in NSE_TICKS if price <= upto)


def rt(x, t, mode):
    """round to the tick: 'down' or 'up'"""
    n = x / t
    k = math.floor(n + 1e-9) if mode == "down" else math.ceil(n - 1e-9)
    return round(k * t, 2)


ROW_RE = re.compile(r"\{[^{}]*\}")


def scrip_parse(text):
    """sym -> [token, tick] for the NSE '-EQ' rows of Angel One's scrip master (row by row: little memory)"""
    out = {}
    for m in ROW_RE.finditer(text):
        s = m.group(0)
        if '"NSE"' not in s or '-EQ"' not in s:
            continue
        try:
            r = json.loads(s)
        except ValueError:
            continue
        sym = str(r.get("symbol", ""))
        if r.get("exch_seg") == "NSE" and sym.endswith("-EQ"):
            try:
                t = float(r.get("tick_size") or 0) / 100.0
            except (TypeError, ValueError):
                t = 0.0
            out[sym[:-3]] = [str(r.get("token")), t if t > 0 else 0.0]
    return out


def instruments():
    """sym -> (token, tick) for NSE EQ: Angel One's scrip master, saved once a day (data/live/scrip_nse.json); the
    older copy or all_nse_tokens.json if the download fails"""
    os.makedirs(OUT, exist_ok=True)
    old, today = {}, f"{now():%Y-%m-%d}"
    try:
        with open(SCRIP) as fh:
            d = json.load(fh)
        old = d.get("map") or {}
        if d.get("date") == today and len(old) > 1000:
            return {k: tuple(v) for k, v in old.items()}
    except Exception:
        pass
    out = {}
    try:
        import requests
        out = scrip_parse(requests.get(SCRIP_URL, timeout=120).text)
        if len(out) > 1000:
            with open(SCRIP + ".tmp", "w") as fh:
                json.dump({"date": today, "map": out}, fh)
            os.replace(SCRIP + ".tmp", SCRIP)
    except Exception as e:
        log(f"(Angel One's instrument list not downloaded: {type(e).__name__})")
    if len(out) < 1000:
        out = old
    if len(out) < 1000:
        try:
            with open(f"{SAI}/all_nse_tokens.json") as fh:
                out = {s: [str(t), 0.0] for s, t in json.load(fh).items()}
        except Exception:
            pass
    return {k: tuple(v) for k, v in out.items()}


def tick_of(inst, sym, price):
    """the order price step: never below 0.05 (a multiple of 0.05 is valid whether the stock's tick is 0.01 or 0.05)"""
    t = (inst.get(sym) or (None, 0.0))[1]
    return max(t or 0.0, table_tick(price), 0.05)


def ticket(sym, tok, side, qty, price, trigger=None):
    p = {"variety": "STOPLOSS" if trigger else "NORMAL", "tradingsymbol": f"{sym}-EQ", "symboltoken": str(tok),
         "transactiontype": side, "exchange": "NSE", "ordertype": "STOPLOSS_LIMIT" if trigger else "LIMIT",
         "producttype": "INTRADAY", "duration": "DAY", "price": f"{price:.2f}", "squareoff": "0", "stoploss": "0",
         "quantity": str(int(qty))}
    if trigger:
        p["triggerprice"] = f"{trigger:.2f}"
    return p


def charges(buy_val, sell_val):
    """Angel One equity intraday"""
    brk = sum(max(5.0, min(20.0, 0.001 * v)) for v in (buy_val, sell_val))
    txn, sebi = 0.000030699 * (buy_val + sell_val), 1e-6 * (buy_val + sell_val)
    return brk + 0.00025 * sell_val + txn + sebi + 0.00003 * buy_val + 0.18 * (brk + txn + sebi)


# ---------------------------------------------------------------- Angel One
class Broker:
    def __init__(self, api):
        self.api = api
        self.n = 0

    def call(self, name, *a):
        """an Angel One read with retries; a login error gets one fresh session"""
        err = None
        for _ in range(4):
            try:
                r = getattr(self.api, name)(*a)
                if not is_auth(r):
                    return r
                err = RuntimeError(str((r or {}).get("message") or "login rejected"))
            except Exception as e:
                err = e
                if not is_auth(str(e)):
                    nap(1.0)
                    continue
            try:
                self.api = relogin()
            except Exception as e:
                err = e
                break
        raise RuntimeError(f"Angel One {name}: {type(err).__name__}: {str(err)[:120]}")

    def book(self):
        return (self.call("orderBook") or {}).get("data") or []

    def order(self, oid):
        for o in self.book():
            if str(o.get("orderid")) == str(oid):
                return o
        return None

    @staticmethod
    def st(o):
        return str((o or {}).get("status") or (o or {}).get("orderstatus") or "").lower()

    def place(self, p):
        """-> (order id, '') or (None, why). A login error is tried once more with a fresh session (that order did not
        reach the exchange); after a lost answer it looks in the order book first, so no order is ever sent twice."""
        self.n += 1
        p = dict(p, ordertag=f"lt{now():%H%M%S}{self.n}")
        r = None
        for k in range(2):
            try:
                r = self.api.placeOrderFullResponse(dict(p))
            except Exception as e:
                r = {"status": False, "message": f"{type(e).__name__}: {str(e)[:120]}"}
            oid = ((r or {}).get("data") or {}).get("orderid") if isinstance(r, dict) else None
            if oid:
                return str(oid), ""
            if k == 0 and is_auth(r):
                try:
                    self.api = relogin()
                    continue
                except Exception as e:
                    r = {"status": False, "message": str(e)}
            break
        nap(2)
        try:
            for o in self.book():
                if o.get("ordertag") == p["ordertag"] or (
                        o.get("tradingsymbol") == p["tradingsymbol"] and o.get("transactiontype") == p["transactiontype"]
                        and str(o.get("quantity")) == p["quantity"]
                        and abs(float(o.get("price") or 0) - float(p["price"])) < 1e-6
                        and self.st(o) not in ("cancelled", "rejected") and o.get("ordertag") in (None, "", p["ordertag"])):
                    return str(o.get("orderid")), ""
        except Exception:
            pass
        return None, str((r or {}).get("message") if isinstance(r, dict) else r)[:200]

    def wait(self, oid, want, secs):
        """the order row once its status is in want or final (or the last row seen after secs)"""
        end, o = now() + timedelta(seconds=secs), None
        while True:
            try:
                o = self.order(oid) or o
            except Exception:
                pass
            s = self.st(o)
            if s in want or s in DONE or now() >= end:
                return o
            nap(1)

    def cancel(self, oid, variety):
        try:
            self.api.cancelOrder(oid, variety)
        except Exception as e:
            log(f"  cancel {oid}: {type(e).__name__}: {str(e)[:80]}")
        return self.wait(oid, DONE, 10)

    def kill(self, oid, variety, tries=3):
        """cancel until the order is final (complete / cancelled / rejected) -> the last row seen"""
        o = None
        for _ in range(tries):
            o = self.cancel(oid, variety) or o
            if self.st(o) in DONE:
                return o
            nap(2)
        return o

    def netqty(self, sym):
        r = self.call("position") or {}
        if r.get("status") is False:
            raise RuntimeError(f"positions not readable: {str(r.get('message'))[:80]}")
        n = 0
        for p in r.get("data") or []:
            if p.get("tradingsymbol") == f"{sym}-EQ" and str(p.get("producttype", "")).upper() in ("INTRADAY", "MIS"):
                n += int(float(p.get("netqty") or 0))
        return n

    def cash(self):
        r = self.call("rmsLimit") or {}
        d = r.get("data") or {}
        if r.get("status") is False or not d:
            raise RuntimeError(f"funds not readable: {str(r.get('message'))[:80]}")
        return float(d.get("availablecash") or d.get("net") or 0)

    def quote(self, tok):
        r = self.call("getMarketData", "FULL", {"NSE": [str(tok)]}) or {}
        f = (((r.get("data") or {}).get("fetched") or [{}])[0]) or {}
        if not f:
            raise RuntimeError(f"no quote: {str(r.get('message'))[:80]}")
        dep = f.get("depth") or {}
        top = lambda side: float((((dep.get(side) or [{}])[0]) or {}).get("price") or 0)
        return dict(ltp=float(f.get("ltp") or 0), bid=top("buy"), ask=top("sell"), uc=float(f.get("upperCircuit") or 0),
                    lc=float(f.get("lowerCircuit") or 0))

    def margin(self, tok, qty, price, side):
        r = self.call("getMarginApi", {"positions": [{"exchange": "NSE", "qty": int(qty), "price": float(price),
                                                      "productType": "INTRADAY", "token": str(tok), "tradeType": side,
                                                      "orderType": "LIMIT"}]})
        return float(((r or {}).get("data") or {}).get("totalMarginRequired") or 0)

    def ltp(self, sym, tok):
        r = self.call("ltpData", "NSE", f"{sym}-EQ", str(tok))
        return float(((r or {}).get("data") or {}).get("ltp") or 0)


def filled(o):
    try:
        return int(float((o or {}).get("filledshares") or 0)), float((o or {}).get("averageprice") or 0)
    except (TypeError, ValueError):
        return 0, 0.0


# ---------------------------------------------------------------- journal / state
def jload():
    try:
        with open(JOUR) as fh:
            return list(csv.DictReader(fh))
    except Exception:
        return []


def jsave(row):
    os.makedirs(OUT, exist_ok=True)
    rows = [r for r in jload() if r.get("date") != row["date"]] + [{c: row.get(c, "") for c in JCOLS}]
    with open(JOUR + ".tmp", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=JCOLS)
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: r["date"]))
    os.replace(JOUR + ".tmp", JOUR)


def sload(ds):
    try:
        with open(f"{OUT}/state_{ds}.json") as fh:
            return json.load(fh)
    except Exception:
        return {}


def ssave(ds, s):
    os.makedirs(OUT, exist_ok=True)
    with open(f"{OUT}/state_{ds}.json.tmp", "w") as fh:
        json.dump(s, fh, indent=1)
    os.replace(f"{OUT}/state_{ds}.json.tmp", f"{OUT}/state_{ds}.json")


def total_net():
    t = 0.0
    for r in jload():
        try:
            t += float(r.get("net_rs") or 0)
        except ValueError:
            pass
    return t


def n_real():
    """real round trips so far (a position existed)"""
    return sum(1 for r in jload() if r.get("status") in ("DONE", "CLOSED OUTSIDE") and str(r.get("qty") or "0") != "0")


def paper_row(ds):
    try:
        with open(PAPER_J) as fh:
            for r in csv.DictReader(fh):
                if r.get("date") == ds:
                    return r
    except Exception:
        pass
    return None


def fnum(x):
    try:
        v = float(x)
        return v if v == v else None
    except (TypeError, ValueError):
        return None


def all_in(c):
    """'capital': 'all' -> every trade is sized from all the money in the account that morning (compounding)"""
    return str(c.get("capital", "all")).strip().lower() in ("all", "auto", "")


def base_money(c, cash):
    """the money a trade is sized from: the whole account (compounding) or the 'capital' number, never more than cash"""
    return max(cash, 0.0) if all_in(c) else min(float(c["capital"]), max(cash, 0.0))


def peak_seen(cash=None):
    """the highest morning money since live trading (re)started; with cash: remember it if it is a new high"""
    try:
        with open(PEAKF) as fh:
            pk = float(json.load(fh).get("peak") or 0)
    except Exception:
        pk = 0.0
    if cash is not None and cash > pk:
        pk = float(cash)
        os.makedirs(OUT, exist_ok=True)
        with open(PEAKF + ".tmp", "w") as fh:
            json.dump({"peak": pk, "when": f"{now():%Y-%m-%d %H:%M}"}, fh)
        os.replace(PEAKF + ".tmp", PEAKF)
    return pk


def dd_gate(c, cash):
    """the drawdown guard: no new trades once this morning's money is max_drawdown_pct below its high ('' = ok)"""
    lim = float(c.get("max_drawdown_pct") or 0)
    pk = peak_seen(cash)
    if lim > 0 and pk > 0 and cash < pk * (1 - lim / 100):
        return (f"NOT TRADING - the account Rs{cash:,.0f} is {(1 - cash / pk) * 100:.0f}% below its high Rs{pk:,.0f} (the "
                f"limit is a {lim:g}% fall, max_drawdown_pct in data/live/live.json) - 'python3 live_trader.py start' "
                f"restarts trading and counts the high again from the next morning's money")
    return ""


def money(c, P):
    """-> (leverage, green, proof). CANDLE MONEY / CANDLE ROBUST: full leverage only on a green 1st candle (9:15-9:20
    closed at or above its open); the first real trade(s) at 1x to prove the real order path"""
    body = fnum(P.get("candle_%"))
    green = body is not None and body >= 0
    lev = float(c["leverage"]) if green else float(c["red_leverage"])
    proof = n_real() < int(c.get("proof_trades") or 0)
    if proof and lev > 0:
        lev = min(lev, 1.0)
    return lev, green, proof


def gates(c):
    """why no new trade may start today ('' = ok)"""
    if not c.get("enabled"):
        return "live trading is OFF (data/live/live.json)"
    if os.path.exists(STOPF):
        return "kill switch is ON (python3 live_trader.py start to allow trading)"
    if os.path.exists(PAPER_STOP):
        return "the paper bot is stopped (/stop in Telegram, /resume to restart) - no 9:20 pick"
    if float(c.get("max_total_loss") or 0) > 0 and total_net() <= -float(c["max_total_loss"]):
        return (f"NOT TRADING - real losses so far Rs{total_net():,.0f} reached the limit Rs{float(c['max_total_loss']):,.0f} "
                f"(live.json max_total_loss)")
    return ""


def gate_short(g):
    g = str(g)
    if "/stop in Telegram" in g:
        return f"{EM['stop']} Stopped (you sent /stop) - no real trades today. Send /resume to start again."
    if "kill switch" in g:
        return f"{EM['stop']} Kill switch ON - no real trades today"
    m = re.search(r"(\d+)% below its high", g)
    if m:
        return (f"{EM['stop']} No real trades - the account is {m.group(1)}% below its high (the 50% safety stop). "
                f"Send me this message.")
    return f"{EM['stop']} No real trade today - {g}"


def killed():
    return os.path.exists(STOPF) or os.path.exists(PAPER_STOP)


def wait_until(t):
    """sleep until t; False if a kill switch goes on meanwhile"""
    while now() < t:
        if killed():
            return False
        nap(min(20.0, max(0.5, (t - now()).total_seconds())))
    return True


# ---------------------------------------------------------------- the trade
def price_now(B, sym, tok, kite):
    """last price: Angel One first (the broker we trade on), Kite if Angel One does not answer"""
    try:
        p = B.ltp(sym, tok)
        if p > 0:
            return p
    except Exception:
        pass
    if kite is not None:
        try:
            q = (kite.quote([f"NSE:{sym}"]) or {}).get(f"NSE:{sym}") or {}
            return float(q.get("last_price") or 0)
        except Exception:
            pass
    return 0.0


def buy_back(B, sym, tok, qty, tick, kite, why):
    """close a short of qty shares with limit buys just over the ask (re-priced up to 5 times) -> (bought, avg)"""
    got, val = 0, 0.0
    for k in range(5):
        left = qty - got
        if left <= 0:
            break
        try:
            q = B.quote(tok)
        except Exception:
            q = {}
        ref = max(q.get("ask") or 0, q.get("ltp") or 0)
        if ref <= 0:
            ref = price_now(B, sym, tok, kite)
        if ref <= 0:
            nap(2)
            continue
        t = max(tick, table_tick(ref))
        px = rt(ref * (1 + EXIT_OVER * (1 + 2 * k)), t, "up")
        if q.get("uc"):
            px = min(px, rt(q["uc"], t, "down"))
        oid, why_not = B.place(ticket(sym, tok, "BUY", left, px))
        if not oid:
            log(f"  buy-back order refused ({why_not}) - trying again")
            nap(2)
            continue
        o = B.wait(oid, ("complete",), 10)
        if B.st(o) != "complete":
            o = B.kill(oid, "NORMAL") or o
        n, avg = filled(o)
        got, val = got + n, val + n * avg
        if B.st(o) not in DONE:
            say(f"LIVE ALERT {sym}: buy-back order {oid} could not be cancelled - not sending another (no double buy)")
            break
    if got < qty:
        say(f"LIVE ALERT {sym}: could only buy back {got} of {qty} shares ({why}) - CLOSE IT IN THE ANGEL ONE APP NOW")
    return got, (val / got if got else 0.0)


def finish(ds, S, row, reason, avg_out, n_out):
    qty, avg_in = int(S.get("qty0") or S.get("qty") or n_out), float(S.get("entry_avg") or 0)
    gross = (avg_in - avg_out) * n_out
    ch = charges(n_out * avg_out, qty * avg_in)
    row.update(status="DONE", exit_reason=reason, exit_avg=f"{avg_out:.2f}", gross_rs=f"{gross:.0f}", charges_rs=f"{ch:.0f}",
               net_rs=f"{gross - ch:.0f}")
    S["phase"] = "closed"
    ssave(ds, S)
    jsave(row)
    say(f"LIVE {ds} {S['stock']}: closed ({reason}) - sold {qty} at {avg_in:.2f}, bought back {n_out} at {avg_out:.2f} -> "
        f"Rs{gross:+,.0f} before charges, Rs{gross - ch:+,.0f} after (charges ~Rs{ch:,.0f}) | all live trades so far: "
        f"Rs{total_net():+,.0f}",
        short=lambda: trade_line(S["stock"], -1, avg_in, avg_out, gross - ch, reason) +
        f"\nAll 9:20 trades so far: {inr(total_net(), sign=True)}")


def sweep(B, sym):
    """cancel any of this bot's orders still working on sym -> how many could not be cancelled"""
    try:
        rows = B.book()
    except Exception:
        return 0
    bad = 0
    for o in rows:
        tag = str(o.get("ordertag") or "")
        if o.get("tradingsymbol") != f"{sym}-EQ" or B.st(o) in DONE or (tag and not tag.startswith("lt")):
            continue
        o2 = B.kill(str(o.get("orderid")), str(o.get("variety") or "NORMAL"))
        if B.st(o2) not in DONE:
            bad += 1
    return bad


def done(B, ds, S, row, reason, avg_out, n_out):
    """the journal line (with any shares bought back earlier) + no order left working + position 0"""
    n_all = int(S.get("out_n") or 0) + n_out
    v_all = float(S.get("out_v") or 0) + n_out * avg_out
    finish(ds, S, row, reason, v_all / n_all if n_all else 0.0, n_all)
    sym = S["stock"]
    bad = sweep(B, sym)
    try:
        net = B.netqty(sym)
    except Exception as e:
        net = None
        log(f"  flat check failed: {e}")
    if bad or net:
        say(f"LIVE ALERT {sym}: after the exit " + ", ".join(x for x in (
            f"{bad} order(s) could not be cancelled" if bad else "", f"the position is {net} shares, not 0" if net else "")
            if x) + " - CHECK THE ANGEL ONE APP NOW")
    elif net == 0:
        log(f"  flat check OK: {sym} position 0, no order left open")


def outside(B, ds, S, row):
    """the position was closed outside the bot (the app, Angel One's square-off)"""
    if S.get("sl_oid"):
        o = B.kill(S["sl_oid"], "STOPLOSS")
        if B.st(o) == "complete":
            n, avg = filled(o)
            return done(B, ds, S, row, "stop-loss order filled", avg, n)
    sweep(B, S["stock"])
    row["notes"] = (row.get("notes", "") + " position closed outside the bot").strip()
    S["phase"] = "closed"
    ssave(ds, S)
    jsave(dict(row, status="CLOSED OUTSIDE"))
    say(f"LIVE {S['stock']}: the position was closed outside the bot (app / broker) - its orders are cancelled, "
        f"nothing left open")


def exit_now(B, ds, S, row, inst, kite, why):
    sym, tok, qty = S["stock"], S["tok"], int(S["qty"])
    o = B.kill(S["sl_oid"], "STOPLOSS") if S.get("sl_oid") else None
    if B.st(o) == "complete":
        n, avg = filled(o)
        return done(B, ds, S, row, "stop-loss order filled", avg, n)
    n0, a0 = filled(o)                                      # a stop that filled in part before the cancel
    try:
        net = B.netqty(sym)
    except Exception:
        net = -(qty - n0)
    if net > 0:
        say(f"LIVE ALERT {sym}: the account is LONG {net} shares (should be short or flat) - check the app")
    left = max(0, min(qty - n0, -net))
    if left == 0 and n0 == 0:
        return outside(B, ds, S, row)
    n, avg = buy_back(B, sym, tok, left, tick_of(inst, sym, float(S["entry_avg"])), kite, why) if left else (0, 0.0)
    if left - n > 0:                                         # not all bought back: protect the rest, keep trying
        return keep_open(B, ds, S, row, inst, left - n, n0 + n, n0 * a0 + n * avg, why)
    tot = n0 + n
    return done(B, ds, S, row, why, (n0 * a0 + n * avg) / tot if tot else 0.0, tot)


def keep_open(B, ds, S, row, inst, rest, got_n, got_v, why):
    """the exit could not buy back everything (Angel One not answering?): a new stop-loss order for the rest, and the
    trade stays open so the 5-minute watchdog finishes it"""
    sym = S["stock"]
    S.update(out_n=int(S.get("out_n") or 0) + got_n, out_v=float(S.get("out_v") or 0) + got_v, qty=rest, phase="entered")
    S.pop("sl_oid", None)
    ssave(ds, S)
    res, o = place_stop(B, ds, S, row, inst, then="the watchdog tries again every 5 minutes")
    if res == "filled":
        n, avg = filled(o)
        return done(B, ds, S, row, "stop-loss order filled", avg, n)
    say(f"LIVE ALERT {sym}: {rest} shares are still open after '{why}' - " +
        ("a new stop-loss order protects them; " if res == "ok" else "NO stop-loss order (Angel One not answering); ") +
        "the watchdog tries again every 5 minutes - check the Angel One app")


def watch(B, ds, S, row, inst, kite):
    """the trade is open with its stop at the exchange: target / 15:10 / kill switch / stop filled / closed outside"""
    sym, tok = S["stock"], S["tok"]
    tgt = fnum(S.get("target"))
    trig = fnum(S.get("sl_trigger")) or fnum(S.get("stop"))
    last_pos, relaid, trig_at, passed = now(), False, None, 0
    while True:
        why = None
        if killed():
            why = "kill switch"
        elif now() >= at(15, 10):
            why = "15:10 exit"
        else:
            try:
                o = B.order(S["sl_oid"])
            except Exception:
                o = None
            s = B.st(o)
            if s == "complete":
                n, avg = filled(o)
                return done(B, ds, S, row, "stop-loss order filled", avg, n)
            if s == "open":                                  # triggered: now a buy limit waiting for sellers
                trig_at = trig_at or now()
                if (now() - trig_at).total_seconds() >= TRIG_WAIT:
                    why = "stop triggered but not filled"
            if s in ("cancelled", "rejected"):
                if relaid:
                    why = "stop order lost"
                else:
                    say(f"LIVE {sym}: the stop order is {s} ({(o or {}).get('text', '')}) - placing it again")
                    relaid = True
                    res, o2 = place_stop(B, ds, S, row, inst, then="closing the trade")
                    if res == "filled":
                        n, avg = filled(o2)
                        return done(B, ds, S, row, "stop-loss order filled", avg, n)
                    if res != "ok":
                        why = "stop order lost"
                    trig = fnum(S.get("sl_trigger")) or trig
            px = price_now(B, sym, tok, kite)
            if why is None and px > 0 and trig and px >= trig * 1.003 and s not in ("open", "complete"):
                passed += 1                                  # the exchange stop did not act: the bot's own backstop
                if passed >= 2:
                    why = "price passed the stop (bot backstop)"
            else:
                passed = 0
            if why is None and tgt and 0 < px <= tgt:
                why = "target"
            if why is None and (now() - last_pos).total_seconds() >= POS_EVERY:
                last_pos = now()
                try:
                    if B.netqty(sym) == 0:
                        return outside(B, ds, S, row)
                except Exception as e:
                    log(f"  position check failed: {e}")
        if why:
            return exit_now(B, ds, S, row, inst, kite, why)
        nap(POLL)


def place_stop(B, ds, S, row, inst, then="buying back at once (no trade without a stop)"):
    """the stop-loss order at the exchange -> ('ok' | 'filled' | 'failed', order row). Never two stop orders: an order
    with no clear answer is cancelled before the next try."""
    sym, tok, qty = S["stock"], S["tok"], int(S["qty"])
    trig0 = float(S["stop"])
    tick = tick_of(inst, sym, trig0 * (1 + STOP_ROOM))
    try:
        uc = B.quote(tok).get("uc") or 0
    except Exception:
        uc = 0
    trig = rt(trig0, tick, "up")
    lim = rt(trig * (1 + STOP_ROOM), tick, "up")
    if uc:
        top = rt(uc, tick, "down")
        trig, lim = min(trig, round(top - tick, 2)), min(lim, top)

    def keep(oid, o, res):
        S.update(sl_oid=oid, sl_trigger=trig, phase="protected")
        ssave(ds, S)
        row.update(stop_trigger=f"{trig:.2f}", stop_order=oid)
        jsave(row)
        return res, o

    for attempt in range(2):
        oid, why = B.place(ticket(sym, tok, "BUY", qty, lim, trigger=trig))
        o = B.wait(oid, ("trigger pending", "open"), 10) if oid else None
        s = B.st(o)
        if oid and s in ("trigger pending", "open"):
            return keep(oid, o, "ok")
        if oid and s == "complete":
            return keep(oid, o, "filled")
        if oid and o is None and S.get("pre"):              # v4: not in Angel One's list yet (around 9:15): keep
            log(f"  stop order {oid} sent, not in Angel One's order list yet - kept (the bot also watches the price)")
            return keep(oid, o, "ok")
        if oid and s not in DONE:                            # no clear answer in 10 s: cancel before any new try
            o = B.kill(oid, "STOPLOSS") or o
            s = B.st(o)
            if s == "complete":
                return keep(oid, o, "filled")
            if s not in DONE:
                say(f"LIVE ALERT {sym}: stop order {oid} is neither confirmed nor cancellable ('{s}') - the bot also "
                    f"watches the price itself; check the Angel One app")
                return keep(oid, o, "ok")
        log(f"  stop order not accepted ({why or s}: {(o or {}).get('text', '')}) - attempt {attempt + 1}")
        nap(1)
    say(f"LIVE ALERT {sym}: Angel One did not accept the stop-loss order - {then}")
    return "failed", None


def protect(B, ds, S, row, inst, kite, n, avg):
    """after the fill: stop and target from the real fill, the stop order at once, then watch"""
    c = cfg()
    sym, tok = S["stock"], S["tok"]
    sp, tp = float(c["stop_pct"]), float(c["target_pct"])
    S.update(qty=n, qty0=n, entry_avg=avg, stop=avg * (1 + sp / 100), target=avg * (1 - tp / 100), phase="entered")
    ssave(ds, S)
    row.update(status="OPEN", qty=str(n), entry_avg=f"{avg:.2f}", target=f"{S['target']:.2f}")
    jsave(row)
    res, o = place_stop(B, ds, S, row, inst)
    if res == "filled":
        k, a = filled(o)
        return done(B, ds, S, row, "stop-loss order filled", a, k)
    if res != "ok":
        bn, bavg = buy_back(B, sym, tok, n, tick_of(inst, sym, avg), kite, "no stop order")
        return done(B, ds, S, row, "no stop order", bavg, bn)
    lev = float(S.get("lev") or 1)
    kind = "pre-open 9:06 pick, the opening auction" if S.get("pre") else f"{'green' if S.get('green') else 'red'} 1st candle"
    say(f"LIVE TRADE {ds}: SHORT {n} {sym} at {avg:.2f} (Rs{n * avg:,.0f} = {lev:g}x, "
        f"{kind}{', proof trade' if S.get('proof') else ''}) | stop-loss "
        f"order at the exchange {S['sl_trigger']:.2f} (+{sp:g}%) | target {S['target']:.2f} (-{tp:g}%) | out by 15:10",
        short=lambda: f"{EM['sent']} {'Pre-open' if S.get('pre') else '9:20'} trade (REAL money):\nSOLD {sym} - {n} shares "
        f"at {avg:.2f}\nstop-loss {S['sl_trigger']:.2f} | target {S['target']:.2f} | out by 15:10\n{inr(n * avg)} "
        f"({lev:g}x{', first trade' if S.get('proof') else ''})")
    return watch(B, ds, S, row, inst, kite)


def enter(B, ds, row, P, inst, kite):
    c = cfg()
    sym = str(P.get("stock") or "")
    row["stock"] = sym
    tok = (inst.get(sym) or (None,))[0]
    if not tok:
        return skip(ds, row, f"{sym} not in Angel One's instrument list")
    ep = fnum(P.get("entry_price"))
    if not ep:
        return skip(ds, row, "the paper pick has no price")
    if P.get("eq_series") not in ("yes", ""):
        return skip(ds, row, "not an EQ-series stock (cannot be shorted intraday)")
    lev, green, proof = money(c, P)
    row.update(candle=("green " if green else "red ") + f"{P.get('candle_%') or '?'}%", leverage=f"{lev:g}")
    if lev <= 0:
        return skip(ds, row, "red 1st candle - money only on green-candle picks (red_leverage 0 in live.json)")
    q = B.quote(tok)
    bid, ask = q["bid"], q["ask"]
    if bid <= 0 or ask <= 0:
        return skip(ds, row, "one side of the order book is empty (SHIVCHEM lesson)")
    spr = (ask - bid) / ((ask + bid) / 2) * 100
    if spr > float(c["max_spread_pct"]):
        return skip(ds, row, f"buy-sell gap {spr:.2f}% is over {float(c['max_spread_pct']):g}% (SHIVCHEM lesson)")
    if not ep * 0.985 <= bid <= ep * 1.02:
        return skip(ds, row, f"price moved from {ep:.2f} to {bid:.2f} since the pick")
    sp = float(c["stop_pct"])
    rooms = [x for x in ((q["uc"] / bid - 1) * 100 if q["uc"] > 0 else None, fnum(P.get("circuit_room_%")))
             if x is not None]
    if rooms and min(rooms) < sp + CIRCUIT_EXTRA:
        return skip(ds, row, f"upper circuit only {min(rooms):.2f}% away - nearer than the {sp:g}% stop, the stock could "
                             f"freeze before the stop fills (AGOL lesson)")
    cash = B.cash()
    row["account_rs"] = f"{cash:.0f}"
    if all_in(c):
        if cash < 1000:
            return skip(ds, row, f"only Rs{cash:,.0f} cash in Angel One - add money")
    elif cash < 0.5 * float(c["capital"]):
        return skip(ds, row, f"only Rs{cash:,.0f} cash in Angel One - the plan is Rs{float(c['capital']):,.0f} (add money or "
                             f"lower 'capital' in data/live/live.json)")
    cap = base_money(c, cash)
    mp = float(c.get("max_position") or 0)
    value = cap * lev
    if mp > 0 and value > mp:
        log(f"  trade size capped at max_position Rs{mp:,.0f} (the account x {lev:g} = Rs{value:,.0f})")
        value = mp
    qty = int(value / bid)
    if qty >= 1:
        try:
            need = B.margin(tok, qty, bid, "SELL")
        except Exception:
            need = 0.0
        if need > 0.95 * cash:
            qty = int(qty * 0.95 * cash / need)
    if qty < 1:
        return skip(ds, row, f"not enough cash for 1 share (cash Rs{cash:,.0f})")
    tick = tick_of(inst, sym, bid)
    px = rt(bid * (1 - ENTRY_UNDER), tick, "down")
    if q["lc"] > 0:
        px = max(px, rt(q["lc"], tick, "up"))
    S = dict(date=ds, stock=sym, tok=tok, phase="ordering", paper_entry=ep, lev=lev, green=green, proof=proof,
             candle=row["candle"], account=cash, base=cap)
    ssave(ds, S)
    o = None
    for attempt in range(2):
        oid, why = B.place(ticket(sym, tok, "SELL", qty, px))
        if not oid:
            S["phase"] = "closed"
            ssave(ds, S)
            return skip(ds, row, f"entry order refused: {why}", status="REFUSED")
        S["entry_oid"] = oid
        ssave(ds, S)
        row["entry_order"] = oid
        o = B.wait(oid, ("complete",), FILL_WAIT)
        if B.st(o) != "complete":
            o = B.kill(oid, "NORMAL") or o
        txt = str((o or {}).get("text") or "").lower()
        if (attempt == 0 and B.st(o) == "rejected" and filled(o)[0] == 0 and lev > 1
                and any(w in txt for w in ("margin", "fund", "insufficient"))):
            q1 = int(min(cap, mp if mp > 0 else cap) / bid)
            if 1 <= q1 < qty:
                log(f"  entry rejected for margin ({txt[:80]}) - once more at 1x ({q1} shares)")
                qty, S["lev"] = q1, 1.0
                row["leverage"] = "1"
                continue
        break
    n, avg = filled(o)
    try:
        npos = -B.netqty(sym)
    except Exception:
        npos = None
    if npos is not None and npos > n:                        # the position knows better than a slow order row
        log(f"  the order row says {n} filled, the position says {npos} short - going by the position")
        n, avg = npos, (avg if avg > 0 else px)
    if n < 1:
        S["phase"] = "closed"
        ssave(ds, S)
        return skip(ds, row, f"entry not filled ({B.st(o)} {(o or {}).get('text', '')})".strip(), status="NOT FILLED")
    return protect(B, ds, S, row, inst, kite, n, avg)


def skip_short(status, why):
    w = str(why)
    if w.startswith("paper bot: "):
        st = w[len("paper bot: "):].lower()
        w = ("no stock passed the AI check" if st.startswith("no trade") else
             "the 9:20 bot is paused after 2 losses (paper only)" if st.startswith("paused") else
             "no pick by 9:22" if st.startswith("no pick") else
             "no Kite login" if "kite" in st else
             "the 9:20 paper bot started too late" if "too late" in st else w)
    return f"9:20: no trade today - {w}" if status == "NO TRADE" else f"9:20: {status.lower()} - {w}"


def skip(ds, row, why, status="NO TRADE"):
    row.update(status=status, notes=why)
    jsave(row)
    say(f"LIVE {ds}: {status} - {why}", short=lambda: skip_short(status, why))


def ready_text(ds, c, cash, kok, pm=("off", ""), sm=("off", ""), mm=("off", "")):
    lev, red = float(c["leverage"]), float(c["red_leverage"])
    cap = base_money(c, cash)
    low = (cash < 1000) if all_in(c) else (cash < 0.5 * float(c["capital"]))
    mp = float(c.get("max_position") or 0)
    sz = (lambda v: min(v, mp) if mp > 0 else v)
    L = [f"LIVE {ds} READY - REAL MONEY (live_trader {VERSION})",
         f"Angel One login OK, cash Rs{cash:,.0f}" + (" - ADD MONEY" if low else ""),
         "Kite logged in" if kok else "Kite NOT logged in yet - log in before 9:18 (no 9:20 pick without it)" if
         pm[0] == "off" and sm[0] == "off" and mm[0] == "off" else "Kite NOT logged in yet - log in before 9:05 (the 9:06 picks) - 9:18 at the "
         "latest (the 9:20 pick)",
         ("money: ALL of it (compounding)" if all_in(c) else f"money: Rs{cap:,.0f}") +
         f" - green 1st-candle pick Rs{sz(cap * lev):,.0f} ({lev:g}x), red pick " +
         (f"Rs{sz(cap * red):,.0f} ({red:g}x)" if red > 0 else "skipped")]
    if n_real() < int(c.get("proof_trades") or 0):
        L.append(f"the first real trade is a Rs{cap:,.0f} proof trade (1x)")
    lim = float(c.get("max_drawdown_pct") or 0)
    if lim > 0:
        pk = peak_seen()
        L.append(f"safety: no new trades below Rs{pk * (1 - lim / 100):,.0f} ({lim:g}% under the high Rs{pk:,.0f})")
    L.append(f"stop {float(c['stop_pct']):g}% / target {float(c['target_pct']):g}% from the fill, out by 15:10")
    L.append("order drill passed" if drill_ok() else "order drill at 9:16 (3 test orders that cannot fill, then cancelled)")
    if pm[0] == "real":
        L.append("PRE-OPEN TRADE ON (real money): the 9:06 pick (the day's best short) goes into the opening auction "
                 "before 9:07 and fills at the 9:15 open; " + (f"the first one is a 1x proof trade (Rs{cap:,.0f}); "
                 if n_pre() < int(c.get("pre_proof_trades") or 0) else f"Rs{sz(cap * lev):,.0f} ({lev:g}x); ") +
                 "if it fills, the 9:20 trade sits out today")
    elif pm[0] == "dry":
        L.append(f"pre-open trade: dry run at 9:06, no order - {pm[1]}")
    if sm[0] == "real":
        pr = n_steady() < int(c.get("steady_proof_days") or 0)
        L.append("STEADY ON (real money): at 9:06 the 2 best shorts + the best buy go into the opening auction, sharing "
                 + (f"Rs{cap:,.0f} (1x, the proof day)" if pr else f"Rs{sz(cap * lev):,.0f} ({lev:g}x)") +
                 f"; stops {float(c.get('steady_stop_pct') or 5):g}% at the exchange, targets "
                 f"{float(c.get('steady_target_pct') or 3):g}%, everything closed once the day is up "
                 f"{float(c.get('steady_lock_pct') or 0.25):g}%" + (
                     f" or down {float(c.get('steady_daystop_pct') or 0):g}% (the day stop)"
                     if float(c.get("steady_daystop_pct") or 0) > 0 else "") +
                 " (checked every 5 min), out by 15:10; on a Steady day the "
                 "9:20 trade sits out")
    elif sm[0] == "dry":
        L.append(f"Steady: {sm[1]}")
    if sm[0] != "off" and float(c.get("steady_min_price") or 0) > 0:
        L.append(f"cheap stocks (v5.6): Steady picks under Rs{float(c.get('steady_min_price') or 0):g} at 9:06 are passed "
                 f"over, the next pick instead")
    if mm[0] != "off":                                   # v5.7
        sp_, tp_ = float(c.get("money_stop_pct") or 5), float(c.get("money_target_pct") or 3)
        L.append(("MONEY MODE ON (real money)" if mm[0] == "real" else "money mode: dry run, no order") + " - " +
                 mn_plan(c, cash, mm) + (f"; stop {sp_:g}% and target {tp_:g}% both at the exchange" if mn_dual(c) else
                                         f"; stop {sp_:g}% at the exchange, at {float(c.get('money_swap_pct') or 1):g}% "
                                         f"profit swapped for a target order at {tp_:g}%") +
                 (f", day stop {mn_daystop(c):g}%" if mn_daystop(c) > 0 else "") +
                 f", out by {'%d:%02d' % tuple(mn_exit_at(c))}; no Steady, no 9:20 trade - {mm[1]}")
    if t920_off(c):
        L.append("9:20 TRADE OFF - only Steady trades real money ('python3 live_trader.py t920 on' switches it back on)")
    return "\n".join(L)


def ready_short(ds, c, cash, kok, pm=("off", ""), sm=("off", ""), mm=("off", "")):
    """v5.1: the 9:01 message in a few plain lines"""
    lev = float(c["leverage"])
    cap = base_money(c, cash)
    mp = float(c.get("max_position") or 0)
    sz = (lambda v: min(v, mp) if mp > 0 else v)
    low = (cash < 1000) if all_in(c) else (cash < 0.5 * float(c["capital"]))
    L = [f"{EM['ok']} Bot ready - {datetime.strptime(ds, '%Y-%m-%d'):%a %d %b}", f"Money: {inr(cash)}"]
    if low:
        L.append(f"{EM['warn']} Add money in Angel One")
    if not kok:
        L.append(f"{EM['warn']} Log in to Kite " + ("before 9:05" if sm[0] != "off" or pm[0] != "off" or mm[0] != "off"
                                                    else "before 9:18"))
    if mm[0] != "off":                                   # v5.7: money mode replaces Steady and the 9:20 trade
        L.append(mn_plan(c, cash, mm))
        L.append(("Stop + target both at the exchange" if mn_dual(c) else "Stop at the exchange, swapped at +1%") +
                 (f", day stop {mn_daystop(c):g}%" if mn_daystop(c) > 0 else ""))     # v6.0
        L.append("Steady and the 9:20 trade: off (money mode)")
        return "\n".join(L)
    if sm[0] == "real":
        pr = n_steady() < int(c.get("steady_proof_days") or 0)
        L.append("Steady: REAL money - 2 sells + 1 buy at 9:15 (" + (f"{inr(cap)}, 1x first day" if pr else
                                                                    f"{inr(sz(cap * lev))}, {lev:g}x") + ")")
        dp = float(c.get("steady_daystop_pct") or 0)
        if dp > 0:
            L.append(f"Day stop: all close if the day is down about "
                     f"{inr(dp / 100 * (cap if pr else sz(cap * lev)))}")
        if float(c.get("steady_min_price") or 0) > 0:
            L.append(f"Skips stocks under {inr(float(c.get('steady_min_price') or 0))}")
        L.append("9:20 trade: off" if t920_off(c) else "9:20 trade: only if Steady gets no trade")
    else:
        if sm[0] == "dry":
            L.append("Steady: practice only (no real orders)" + (f" - {sm[1]}" if "until" in str(sm[1]) else ""))
        if pm[0] == "real":
            L.append("Pre-open trade: REAL money (the best short at 9:15)")
        elif pm[0] == "dry":
            L.append("Pre-open trade: practice only")
        L.append("9:20 trade: off" if t920_off(c) else "9:20 trade: real money if a stock passes")
    if not drill_ok():
        L.append("Order test at 9:16")
    return "\n".join(L)


# ---------------------------------------------------------------- v4: the pre-open trade (the 9:06 pick in the auction)
def jread(p):
    try:
        with open(p) as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def pre_paper():
    """the 9:06 pick on paper (open_paper's early.csv: S1 = the day's best short, traded at the 9:15 open with the
    backtest's exit, after costs) -> (days, average net %)"""
    v = {}
    try:
        with open(f"{OPX}/early.csv") as fh:
            for r in csv.DictReader(fh):
                x = fnum(r.get("net_pct"))
                if r.get("strat") == "S1" and str(r.get("rank") or "").split(".")[0] == "1" and x is not None:
                    v[str(r.get("date"))] = x
    except Exception:
        pass
    return len(v), (sum(v.values()) / len(v) if v else None)


def n_pre():
    """real pre-open trades so far (a position existed)"""
    return sum(1 for r in jload() if str(r.get("candle") or "").startswith("pre-open")
               and r.get("status") in ("DONE", "CLOSED OUTSIDE") and str(r.get("qty") or "0") != "0")


def pre_mode(c, latch=True):
    """the pre-open trade today -> ('real' | 'dry' | 'off', why). 'auto' (the default): a dry run (no order) until the
    pre-open drill and the 9:16 order drill have passed and the 9:06 pick has PRE_DAYS paper days averaging 0% or more
    after costs; then real money, kept on by data/live/preopen_on.json (latch=True writes it and says so once)."""
    m = str(c.get("preopen", "auto")).strip().lower()
    if m not in ("auto", "dry"):
        return "off", "off (python3 live_trader.py pre auto turns it on)"
    on = jread(PRE_ONF)
    if m == "auto" and on.get("on"):
        return "real", f"on since {on.get('since', '?')}"
    n, avg = pre_paper()
    pdr = jread(PRE_DRILLF)
    paper = f"9:06 pick on paper: {n} day{'' if n == 1 else 's'}" + (f", avg {avg:+.2f}% after costs" if avg is not None
                                                                     else "")
    if m == "dry":
        return "dry", f"dry run only ('pre dry'); {paper}"
    need = []
    if not pdr.get("passed"):
        need.append("the pre-open drill passes")
    if not drill_ok():
        need.append("the 9:16 order drill passes")
    if n < PRE_DAYS:
        need.append(f"{PRE_DAYS} paper days")
    if avg is not None and avg < 0:
        need.append("the paper average is 0% or more")
    if need:
        return "dry", "real money starts when " + " + ".join(need) + f" ({paper})"
    if not latch:
        return "real", f"ready: switches on at the next 9:01 run ({paper})"
    try:
        os.makedirs(OUT, exist_ok=True)
        with open(PRE_ONF + ".tmp", "w") as fh:
            json.dump({"on": True, "since": f"{now():%Y-%m-%d}", "paper_days": n, "paper_avg": avg,
                       "drill": pdr.get("when")}, fh, indent=1)
        os.replace(PRE_ONF + ".tmp", PRE_ONF)
    except Exception as e:
        log(f"  (data/live/preopen_on.json not written: {type(e).__name__})")
    say(f"PRE-OPEN TRADE ON - REAL MONEY from today ({now():%a %d %b}): the pre-open drill passed ({pdr.get('when', '?')}), "
        f"{paper}. Every trading day the 9:06 pick goes into the opening auction; the first one is a 1x proof trade; "
        f"on a day it fills, the 9:20 trade sits out. To stop it: python3 live_trader.py pre off")
    return "real", f"switched on today ({paper})"


def pre_pick(ds):
    """the 9:15 paper bot's 9:06 pick (data/openpaper/early_<date>.json, written at ~9:06:10) -> dict, or None"""
    d = jread(f"{OPX}/early_{ds}.json")
    if d.get("date") != ds:
        return None
    pk = d.get("picks") or {}
    lst = pk.get("S7") or pk.get("S1") or []
    if not lst:
        return {"none": True, "t": str(d.get("t", ""))}
    sym = str(lst[0][0])
    band = (d.get("band") or {}).get(sym) or [0, 0]
    return dict(stock=sym, px=fnum((d.get("px") or {}).get(sym)) or 0.0, gap=fnum(lst[0][1]) or 0.0,
                t=str(d.get("t", "")), uc=fnum(band[0]) or 0.0, lc=fnum(band[1]) or 0.0)


def aquote(B, tok):
    """Angel One's FULL quote: open (in the pre-open the auction's indicative price, after ~9:08 the open), the band"""
    r = B.call("getMarketData", "FULL", {"NSE": [str(tok)]}) or {}
    f = (((r.get("data") or {}).get("fetched") or [{}])[0]) or {}
    return dict(open=fnum(f.get("open")) or 0.0, uc=fnum(f.get("upperCircuit")) or 0.0,
                lc=fnum(f.get("lowerCircuit")) or 0.0)


def pos_short(B, sym):
    """the intraday short in sym from Angel One's positions -> (shares short, average sell price or 0)"""
    r = B.call("position") or {}
    if r.get("status") is False:
        raise RuntimeError(f"positions not readable: {str(r.get('message'))[:80]}")
    n, avg = 0, 0.0
    for p in r.get("data") or []:
        if p.get("tradingsymbol") == f"{sym}-EQ" and str(p.get("producttype", "")).upper() in ("INTRADAY", "MIS"):
            n += int(float(p.get("netqty") or 0))
            avg = avg or fnum(p.get("sellavgprice")) or fnum(p.get("totalsellavgprice")) or 0.0
    return -n, avg


def fills_of(B, oid):
    """the order's fills from Angel One's trade book (when the order list misses it) -> (shares, average price)"""
    try:
        rows = (B.call("tradeBook") or {}).get("data") or []
    except Exception:
        return 0, 0.0
    n, v = 0, 0.0
    for t in rows:
        if str(t.get("orderid")) == str(oid):
            k = int(float(t.get("fillsize") or 0))
            n, v = n + k, v + k * (fnum(t.get("fillprice")) or 0.0)
    return n, (v / n if n else 0.0)


def plog_rows():
    try:
        with open(PRE_LOGF) as fh:
            return list(csv.DictReader(fh))
    except Exception:
        return []


def plog(rec):
    """the day's line in data/live/preopen_log.csv (what the pre-open part did)"""
    try:
        rows = [r for r in plog_rows() if r.get("date") != rec.get("date")] + [{k: rec.get(k, "") for k in PLCOLS}]
        os.makedirs(OUT, exist_ok=True)
        with open(PRE_LOGF + ".tmp", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=PLCOLS)
            w.writeheader()
            w.writerows(sorted(rows, key=lambda r: r["date"]))
        os.replace(PRE_LOGF + ".tmp", PRE_LOGF)
    except Exception as e:
        log(f"  (pre-open log not written: {type(e).__name__})")


def preopen(B, ds, row, c, cash, inst, kite, pm):
    """v4, 9:06: the 9:06 pick as a LIMIT short in the pre-open (real money, or a dry run that places nothing) ->
    'traded' (a position was taken and its trade ran to the end: no 9:20 trade today), 'unsure' (the pre-open order may
    still be working: no 9:20 trade today) or '' (no pre-open position: the 9:20 trade goes on as before)"""
    mode, why = pm
    if mode == "off":
        return ""
    real = mode == "real"
    head = f"LIVE PRE-OPEN {ds}" if real else f"PRE-OPEN DRY RUN {ds} (no order)"
    rec = dict(date=ds, mode=mode)

    def none(note):
        rec["notes"] = note
        plog(rec)
        say(f"{head}: {note}" + (" - the 9:20 trade goes on as usual" if real else ""))
        return ""

    if now() > at(*PICK_BY):
        return none(f"ready only at {now():%H:%M:%S} - too late for the pre-open")
    if not wait_until(at(9, 6, 0)):
        return ""                                            # kill switch: the 9:20 part says so
    while True:
        pk = pre_pick(ds)
        if pk or killed() or now() >= at(*PICK_BY):
            break
        nap(1)
    if killed():
        return ""
    if not pk:
        return none("no 9:06 pick by 9:06:40 (Kite logged in after 9:05? the 9:15 paper bot not ready?)")
    if pk.get("none"):
        return none("no gap-up stock to short at 9:06")
    sym, p0, gap = pk["stock"], pk["px"], pk["gap"]
    rec.update(stock=sym, price_906=f"{p0:.2f}", gap_906=f"{gap:.2f}")
    tok = (inst.get(sym) or (None,))[0]
    if not tok:
        return none(f"the 9:06 pick {sym} is not in Angel One's instrument list")
    if p0 <= 0:
        return none(f"the 9:06 pick {sym} has no price")
    try:
        aq = aquote(B, tok)
    except Exception as e:
        aq = {}
        log(f"  Angel One quote of {sym}: {type(e).__name__}: {str(e)[:80]} - Kite's band is used")
    uc, lc, ao = aq.get("uc") or pk["uc"], aq.get("lc") or pk["lc"], aq.get("open") or 0.0
    if ao > 0 and abs(ao / p0 - 1) > 0.02:
        return none(f"Angel One's pre-open price of {sym} {ao:.2f} is more than 2% from Kite's 9:06 price {p0:.2f}")
    sp = float(c["stop_pct"])
    if uc > 0 and (uc / p0 - 1) * 100 < sp + CIRCUIT_EXTRA:
        return none(f"{sym}'s upper circuit {uc:.2f} is only {(uc / p0 - 1) * 100:.2f}% away - nearer than the {sp:g}% "
                    f"stop (AGOL lesson)")
    lev = float(c["leverage"])
    proof = n_pre() < int(c.get("pre_proof_trades") or 0)
    if proof:
        lev = min(lev, 1.0)
    if (cash < 1000) if all_in(c) else (cash < 0.5 * float(c["capital"])):
        return none(f"only Rs{cash:,.0f} cash in Angel One")
    cap = base_money(c, cash)
    value = cap * lev
    mp = float(c.get("max_position") or 0)
    if mp > 0 and value > mp:
        value = mp
    qty = int(value / p0)
    if qty >= 1:
        try:
            need = B.margin(tok, qty, p0, "SELL")
        except Exception:
            need = 0.0
        if need > 0.95 * cash:
            qty = int(qty * 0.95 * cash / need)
    if qty < 1:
        return none(f"not enough cash for 1 share of {sym} (cash Rs{cash:,.0f})")
    tick = tick_of(inst, sym, p0)
    lim = rt(p0 * (1 - float(c.get("pre_limit_pct") or 2.0) / 100), tick, "up")
    if lc > 0:
        lim = max(lim, rt(lc, tick, "up"))
    if uc > 0:
        lim = min(lim, rt(uc, tick, "down"))
    rec.update(limit=f"{lim:.2f}", qty=qty, leverage=f"{lev:g}")
    what = (f"SHORT {qty} {sym} at limit {lim:.2f} in the opening auction (9:06 price {p0:.2f}, gap {gap:+.2f}%, "
            f"Rs{qty * p0:,.0f} = {lev:g}x{', the 1x proof trade' if proof else ''}) - it fills at the 9:15 open price "
            f"if that is {lim:.2f} or higher")
    if not real:
        rec["status"] = "dry run"
        plog(rec)
        say(f"{head}: would {what} | {why}")
        if wait_until(at(9, 15, 3)):
            try:
                op = aquote(B, tok).get("open") or 0.0
            except Exception:
                op = 0.0
            res = ("is not known (no open price from Angel One)" if op <= 0 else f"would have FILLED at {op:.2f}"
                   if op >= lim else f"would NOT have filled ({op:.2f} is under the limit {lim:.2f})")
            rec.update(open=f"{op:.2f}" if op > 0 else "", notes=f"the order {res}")
            plog(rec)
            tg(f"{head}: {sym} opened at {op:.2f} - the order {res}" if op > 0 else f"{head}: {sym} - the order {res}")
        return ""
    if now() > at(*ORDER_BY):
        return none(f"ready only at {now():%H:%M:%S} - too late to place the order safely")
    row.update(stock=sym, candle="pre-open 9:06", leverage=f"{lev:g}", account_rs=f"{cash:.0f}",
               notes=f"pre-open: 9:06 price {p0:.2f}, limit {lim:.2f}")
    S = dict(date=ds, stock=sym, tok=tok, phase="ordering", pre=True, paper_entry=p0, limit=lim, qty_ordered=qty, lev=lev,
             green=True, proof=proof, candle=row["candle"], account=cash, base=cap)
    ssave(ds, S)
    oid, why_not = B.place(ticket(sym, tok, "SELL", qty, lim))
    if not oid:
        S["phase"] = "pre-none"
        ssave(ds, S)
        rec["status"] = "refused"
        return none(f"Angel One refused the {sym} order: {why_not}")
    S["entry_oid"] = oid
    ssave(ds, S)
    row["entry_order"] = oid
    rec["order"] = oid
    o = B.wait(oid, ("open", "complete"), 15)
    s = B.st(o)
    S["variety"] = var = str((o or {}).get("variety") or "NORMAL").upper()
    ssave(ds, S)
    if s in ("rejected", "cancelled") and filled(o)[0] == 0:
        S["phase"] = "pre-none"
        ssave(ds, S)
        rec["status"] = s
        return none(f"the {sym} order was {s}" + (f" ({o.get('text')})" if (o or {}).get("text") else ""))
    if s not in ("open", "complete"):                       # e.g. held as an after-market order: not in the auction
        o2 = B.kill(oid, var) or o
        if var != "NORMAL" and B.st(o2) not in DONE:
            o2 = B.kill(oid, "NORMAL") or o2
        if B.st(o2) in ("cancelled", "rejected") and filled(o2)[0] == 0:
            S["phase"] = "pre-none"
            ssave(ds, S)
            rec["status"] = f"{s or 'no answer'} -> cancelled"
            return none(f"the {sym} order was '{s or 'not shown'}', not in the opening auction - cancelled")
        say(f"LIVE ALERT {ds}: the pre-open {sym} order {oid} is '{s or 'not shown'}' and could not be cancelled - it is "
            f"settled at 9:15")
    rec["status"] = s or "not shown"
    plog(rec)
    say(f"{head}: {what} | order {oid} '{s or 'not shown'}' at the exchange; the stop-loss order goes in at 9:15")
    cut, seen = False, False
    while now() < at(*SETTLE):
        if killed() and not cut and now() < at(*LATE_CANCEL):
            o2 = B.kill(oid, var)
            cut = B.st(o2) in DONE
            log(f"  kill switch: the pre-open order {oid} -> '{B.st(o2)}'")
        if not seen and now() >= at(9, 9, 30):
            seen = True
            try:
                o2 = B.order(oid)
                log(f"  after the auction: order {oid} '{B.st(o2)}', {filled(o2)[0]} filled at {filled(o2)[1]:.2f}" if o2
                    else f"  after the auction: order {oid} is not in Angel One's order list")
            except Exception as e:
                log(f"  after the auction: order list not readable ({str(e)[:60]})")
        nap(min(5.0, max(0.5, (at(*SETTLE) - now()).total_seconds())))
    return pre_settle(B, ds, S, row, inst, kite, rec)


def pre_settle(B, ds, S, row, inst, kite, rec):
    """9:15:02, the market is open: the position first (all of it filled = nothing left to cancel), else cancel what the
    auction did not fill, then the position is the truth (Angel One's order list can come back without pre-open orders
    around the open - 5 Nov) -> 'traded' (the trade with its stop order, target, 15:10 ...), 'unsure' or '' (none)"""
    sym, oid, var = S["stock"], S.get("entry_oid"), S.get("variety") or "NORMAL"
    q0, lim = int(S.get("qty_ordered") or 0), float(S.get("limit") or S.get("paper_entry") or 0)

    def pos():
        try:
            return pos_short(B, sym)
        except Exception as e:
            log(f"  position of {sym} not readable: {str(e)[:80]}")
            return None, 0.0

    o = None
    if oid:
        try:
            o = B.order(oid)
        except Exception:
            o = None
    n_p, avg_p = pos()
    full = q0 > 0 and (n_p or 0) >= q0
    sure = full or B.st(o) in DONE
    if oid:
        for k in range(3):
            if sure:
                break
            r = None
            try:
                r = B.api.cancelOrder(oid, var if k < 2 else "NORMAL")
                log(f"  9:15 cancel of what did not fill ({oid}): {str(r)[:120]}")
            except Exception as e:
                log(f"  9:15 cancel of {oid}: {type(e).__name__}: {str(e)[:80]}")
            o2 = B.wait(oid, DONE, 4)                     # None: Angel One's order list does not show the order
            o = o2 or o
            sure = B.st(o) in DONE or (o2 is None and isinstance(r, dict) and r.get("status") is True)
    elif not full:                                          # a crash while placing: cancel whatever the bot has on it
        sure = sweep(B, sym) == 0
    n_o, avg_o = filled(o)
    n_t, avg_t = fills_of(B, oid) if oid and n_o == 0 else (0, 0.0)
    if not full:                                            # once more after the cancel (a fill in the last second)
        nap(1.0)
        n2, a2 = pos()
        if n2 is not None:
            n_p, avg_p = max(n_p or 0, n2), a2 or avg_p
    n = max(n_o, n_t, n_p or 0)
    if q0 and n >= q0:
        sure = True                                         # all of it filled: nothing left that could fill later
    known = n_p is not None or B.st(o) in DONE
    S["phase"] = "ordering"
    if n <= 0:
        rec["filled"] = 0
        try:
            op = aquote(B, S["tok"]).get("open") or 0.0
        except Exception:
            op = 0.0
        rec["open"] = f"{op:.2f}" if op > 0 else ""
        if sure and known:
            S["phase"] = "pre-none"
            ssave(ds, S)
            rec["status"] = "not filled"
            plog(rec)
            say(f"LIVE PRE-OPEN {ds}: {sym} NOT filled - " + (f"the 9:15 open {op:.2f} was under the limit {lim:.2f}"
                if op > 0 else f"the open was under the limit {lim:.2f}") + "; the order is cancelled - the 9:20 trade "
                "goes on as usual")
            return ""
        S["phase"] = "pre-unsure"
        ssave(ds, S)
        rec["status"] = "unsure"
        plog(rec)
        say(f"LIVE ALERT {ds}: the pre-open {sym} order {oid} could not be confirmed cancelled and " +
            ("there is no position" if known else "the position is not readable") + " - NO 9:20 trade today; the "
            "watchdog checks it every 5 minutes. Look in the Angel One app and cancel it if it is still open.")
        return "unsure"
    avg = (avg_o if avg_o > 0 and n_o >= n else avg_t if avg_t > 0 and n_t >= n else avg_p if avg_p > 0 else 0.0)
    if avg <= 0:
        try:
            avg = aquote(B, S["tok"]).get("open") or 0.0
        except Exception:
            avg = 0.0
    if avg <= 0:
        avg = lim
    rec.update(status="filled" if not q0 or n >= q0 else "part filled", filled=n, avg=f"{avg:.2f}")
    plog(rec)
    if not sure:
        say(f"LIVE ALERT {ds}: pre-open {sym}: {n} of {q0} shares filled and the rest of order {oid} could not be "
            f"confirmed cancelled - check the Angel One app")
    protect(B, ds, S, row, inst, kite, n, avg)
    return "traded"


def pre_resume(B, ds, S, row, inst, kite):
    """a crash while the pre-open order was out: no cancel is possible 9:07-9:15, so it is settled at 9:15:02"""
    sym = S["stock"]
    if not S.get("entry_oid"):                              # the crash came while placing: find the order
        try:
            for o in B.book():
                if (o.get("tradingsymbol") == f"{sym}-EQ" and o.get("transactiontype") == "SELL"
                        and str(o.get("quantity")) == str(S.get("qty_ordered"))
                        and str(o.get("ordertag") or "").startswith("lt")):
                    S.update(entry_oid=str(o.get("orderid")), variety=str(o.get("variety") or "NORMAL").upper())
                    ssave(ds, S)
                    break
        except Exception:
            pass
    rec = next((dict(r) for r in plog_rows() if r.get("date") == ds), None) or dict(date=ds, mode="real", stock=sym)
    say(f"LIVE {ds}: the pre-open {sym} order {S.get('entry_oid') or '(id not known)'} was out when the bot stopped - " +
        ("it is settled at 9:15 (the rest cancelled, a stop-loss order for what filled)" if now() < at(*SETTLE) else
         "settling it now"))
    while now() < at(*SETTLE):
        nap(min(20.0, max(0.5, (at(*SETTLE) - now()).total_seconds())))
    return pre_settle(B, ds, S, row, inst, kite, rec)


def pre_recheck(B, ds, S, row, inst, kite):
    """the watchdog (every 5 min): a pre-open order that could not be confirmed cancelled at 9:15"""
    sym, oid, var = S["stock"], S.get("entry_oid"), S.get("variety") or "NORMAL"
    o, gone = None, not oid
    if oid:
        try:
            o = B.order(oid)
        except Exception:
            o = None
        if B.st(o) not in DONE:
            r = None
            try:
                r = B.api.cancelOrder(oid, var)
                log(f"  cancel {oid}: {str(r)[:100]}")
            except Exception as e:
                log(f"  cancel {oid}: {type(e).__name__}: {str(e)[:80]}")
            o2 = B.wait(oid, DONE, 5)                      # None: the order list does not show it
            o = o2 or o
            gone = o2 is None and isinstance(r, dict) and r.get("status") is True
    else:
        sweep(B, sym)
    n, avg = pos_short(B, sym)
    if n > 0:
        say(f"LIVE ALERT {ds}: the pre-open {sym} order filled {n} shares after 9:15 - protecting them now")
        S["phase"] = "ordering"
        ssave(ds, S)
        protect(B, ds, S, row, inst, kite, n, avg or float(S.get("limit") or S.get("paper_entry") or 0))
        return
    if B.st(o) in DONE or gone:
        S["phase"] = "closed"
        ssave(ds, S)
        return say(f"LIVE {ds}: the pre-open {sym} order is {B.st(o) or 'cancelled'} now and there is no position - "
                   f"all clear")
    log("  the pre-open order is still not confirmed cancelled - the watchdog checks again in 5 minutes")


def resume_trade(B, ds, S, row, inst, kite):
    row.update({k: v for k, v in (next((r for r in jload() if r.get("date") == ds), {}) or {}).items() if k in JCOLS})
    sym = S["stock"]
    for k, v in (("stock", sym), ("candle", S.get("candle", "")), ("entry_order", S.get("entry_oid", "")),
                 ("leverage", f"{float(S['lev']):g}" if S.get("lev") else "")):
        if not row.get(k):
            row[k] = v
    if S["phase"] == "pre-unsure":                         # v4: a pre-open order not confirmed cancelled at 9:15
        return pre_recheck(B, ds, S, row, inst, kite)
    if S.get("pre") and S["phase"] == "ordering":           # v4: the pre-open order was out when the bot stopped
        if not row.get("account_rs") and S.get("account"):
            row["account_rs"] = f"{float(S['account']):.0f}"
        row["notes"] = row.get("notes") or "pre-open 9:06 pick"
        return pre_resume(B, ds, S, row, inst, kite)
    say(f"LIVE {ds}: picking up the open {sym} trade after a restart")
    if S["phase"] in ("ordering", "entered"):
        o = None
        if S["phase"] == "ordering" and S.get("entry_oid"):
            try:
                o = B.order(S["entry_oid"])
            except Exception:
                o = None
            if o is not None and B.st(o) not in DONE:
                o = B.kill(S["entry_oid"], "NORMAL") or o
        sweep(B, sym)                                        # a stop order sent just before the crash: never two
        try:
            still = -B.netqty(sym)
        except Exception as e:
            return say(f"LIVE ALERT {ds}: cannot read the {sym} position ({str(e)[:80]}) - check the Angel One app; "
                       f"the watchdog tries again in 5 minutes")
        if still <= 0:
            S["phase"] = "closed"
            ssave(ds, S)
            jsave(dict(row, status="CLOSED OUTSIDE" if S.get("qty") else "NOT FILLED",
                       notes=(row.get("notes", "") + " no position after a restart").strip()))
            return say(f"LIVE {ds}: no {sym} position after the restart - nothing to do")
        if S["phase"] == "ordering":
            a0 = filled(o)[1]
            return protect(B, ds, S, row, inst, kite, still, a0 if a0 > 0 else float(S.get("paper_entry") or 0))
        S["qty"] = still
        res, o = place_stop(B, ds, S, row, inst)
        if res == "filled":
            n, avg = filled(o)
            return done(B, ds, S, row, "stop-loss order filled", avg, n)
        if res != "ok":
            bn, bavg = buy_back(B, sym, S["tok"], still, tick_of(inst, sym, float(S["entry_avg"])), kite, "no stop order")
            return done(B, ds, S, row, "no stop order", bavg, bn)
    return watch(B, ds, S, row, inst, kite)


def live(watchdog=False):
    """the day's real trade; watchdog=True (cron every 5 min) only picks up an open trade after a crash"""
    if not get_lock(0 if watchdog else 30):
        if watchdog:
            return
        sys.exit("another 'live_trader.py live' is already running")
    try:
        return live_day(watchdog)
    finally:
        release_lock()


def live_day(watchdog):
    D = now()
    ds = f"{D:%Y-%m-%d}"
    if D.weekday() >= 5 or ds in HOLIDAYS:
        return None if watchdog else log(f"{ds}: weekend or NSE holiday - nothing to do")
    S, c = sload(ds), cfg()
    sresume = steady_open(ds)                            # v5: a Steady leg may be open
    presume = None if sresume else mn_prac_open(ds)      # v6.0: a practice run that was following its legs
    prac = presume is not None and not (S.get("phase") in OPENING or S.get("phase") == "pre-unsure")
    resume = S.get("phase") in OPENING or S.get("phase") == "pre-unsure" or sresume or prac
    if watchdog and not resume:
        return
    log(f"===== LIVE TRADER {VERSION} {ds} (REAL MONEY: " +
        ("all the money in the account" if all_in(c) else f"capital Rs{float(c['capital']):,.0f}") + ") =====")
    if S.get("phase") == "closed" and not sresume:
        return log("today's trade is already done")
    row = dict(date=ds, status="", notes="")
    if not resume:
        if now() > at(9, 23):
            return skip(ds, row, "started after 9:23 - the 9:20 entry is gone")
        g = gates(c)
        if g:
            return say(f"LIVE {ds}: {g} - no real trade today", short=lambda: gate_short(g))
    B, cash, err = None, 0.0, None
    while True:                                  # the main run keeps trying until 9:14 (Angel One may wake up late)
        try:
            B = Broker(get_api())
            cash = B.cash()
            break
        except Exception as e:
            B, err = None, e
            if resume or now() >= at(9, 14):
                break
            log(f"  Angel One not ready ({str(e)[:80]}) - trying again in 60 s")
            nap(60)
    if B is None:
        if prac:                                         # v6.0: only practice legs - no alarm, the watchdog tries again
            return log(f"{ds}: Angel One not reachable ({str(err)[:100]}) - the practice legs are followed again later")
        return say(f"LIVE {ds}: Angel One not reachable ({str(err)[:100]}) - no real trade" +
                   (" - YOUR OPEN TRADE KEEPS ITS STOP ORDER AT THE EXCHANGE; check the app" if resume else ""))
    inst = instruments()
    kite = get_kite()
    if resume:
        if sresume:
            return steady_resume(B, ds, open_state(ds) or st_load(ds), inst, kite)
        if prac:                                         # v6.0: the practice legs, followed again after a restart
            log(f"MONEY PRACTICE {ds}: following the practice legs again after a restart")
            return mn_prac_watch(B, ds, presume, kite)
        return resume_trade(B, ds, S, row, inst, kite)
    log(f"Angel One OK, cash Rs{cash:,.0f} | {len(inst):,} instruments")
    g = dd_gate(c, cash)
    if g and mn_practice(c, cash, money_mode(c)[0]):     # v5.9: an empty account practises (a dry run, no order)
        log(f"  {g} - money mode is a dry run: it practises with Rs{mn_practice(c, cash, 'dry'):,.0f} of practice money")
        g = ""
    if g:
        return say(f"LIVE {ds}: {g} - no real trade today", short=lambda: gate_short(g))
    try:
        mm = money_mode(c)                               # v5.7: money mode - real, dry run or off
    except Exception as e:
        mm = ("off", f"error {type(e).__name__}")
    try:
        sm = steady_mode(c) if mm[0] == "off" else ("off", "money mode replaces it")   # v5: Steady - real, dry or off
    except Exception as e:
        sm = ("off", f"error {type(e).__name__}")
    try:
        pm = (pre_mode(c) if sm[0] == "off" and mm[0] == "off" else      # v4: the old 1-short pre-open trade
              ("off", "Steady replaces it" if sm[0] != "off" else "money mode replaces it"))
    except Exception as e:
        pm = ("off", f"error {type(e).__name__}")
    kok = kite_ok(kite)
    if mm[0] != "off" and "final" in morning_sent(ds):  # v6.0: the 9:00 message already said 'no trade today'
        log(ready_text(ds, c, cash, kok, pm, sm, mm))
        log("  (the 9:00 check already sent 'no trade today' - no ready message on Telegram)")
    else:
        say(ready_text(ds, c, cash, kok, pm, sm, mm), short=lambda: ready_short(ds, c, cash, kok, pm, sm, mm))
    if mm[0] != "off":                                   # v5.7: money mode only - no Steady, no old pre-open, no 9:20
        try:
            money_run(B, ds, c, cash, inst, kite, mm)
        except Exception as e:
            if steady_open(ds):
                raise                            # an order may be out: the crash handler + watchdog take over
            if mn_prac_open(ds) is not None:     # v6.0: practice legs are being followed - the watchdog goes on
                return say(f"MONEY PRACTICE {ds}: the practice run stopped on an error ({type(e).__name__}: "
                           f"{str(e)[:120]}) - the 5-minute watchdog follows the practice legs again",
                           short=f"{EM['prac']} Practice stopped on an error - picked up again within 5 minutes")
            say(f"LIVE {ds}: the money part stopped on an error before any order ({type(e).__name__}: {str(e)[:120]}) - "
                f"no trade today")
        return None
    if sm[0] != "off":
        try:
            st = steady_run(B, ds, c, cash, inst, kite, sm)
        except Exception as e:
            if steady_open(ds):
                raise                            # an order may be out: the crash handler + watchdog take over
            st = ""
            say(f"LIVE {ds}: the Steady part stopped on an error before any order ({type(e).__name__}: {str(e)[:120]}) - "
                f"the 9:20 trade goes on as usual")
        if st:                                   # Steady traded (or an order is not confirmed cancelled): no 9:20 trade
            return None
        row = dict(date=ds, status="", notes="")
    try:
        pre = preopen(B, ds, row, c, cash, inst, kite, pm)
    except Exception as e:
        if sload(ds).get("phase") in OPENING:
            raise                                # an order may be out: the crash handler + watchdog take over
        pre = ""
        say(f"LIVE {ds}: the pre-open part stopped on an error before any order ({type(e).__name__}: {str(e)[:120]}) - "
            f"the 9:20 trade goes on as usual")
    if pre:                                      # it traded (or its order is not confirmed cancelled): no 9:20 trade
        return None
    row = dict(date=ds, status="", notes="")
    if t920_off(c):                              # v5.4: only Steady trades real money
        return skip(ds, row, "the 9:20 trade is switched off")
    if not drill_ok():
        if not wait_until(at(9, 16)):
            return say(f"LIVE {ds}: kill switch on - no order drill, no real trade")
        if not drill(B=B, inst=inst, auto=True):
            return skip(ds, row, "the order drill failed - no real trade (see the drill lines)")
    if not wait_until(at(9, 20)):
        return say(f"LIVE {ds}: kill switch on - no real trade today")
    P = None
    while now() <= at(9, 22, 30):
        P = paper_row(ds)
        if P and P.get("status") in ("TRADE",) + SKIP:
            break
        if killed():
            return say(f"LIVE {ds}: kill switch on - no real trade today")
        nap(1)
    if not P or P.get("status") != "TRADE":
        st = (P or {}).get("status") or "no pick by 9:22:30"
        return skip(ds, row, f"paper bot: {st}" + (f" ({str(P.get('notes', ''))[:120]})" if P and P.get("notes") else ""))
    t = str(P.get("entry_time") or "")
    if not t.startswith("09:2"):
        return skip(ds, row, f"the paper pick is not from 9:20 ({t})")
    if now() > at(9, 24):
        return skip(ds, row, "too late for the 9:20 entry")
    try:
        return enter(B, ds, row, P, inst, get_kite() or kite)
    except Exception as e:
        if sload(ds).get("phase") in OPENING:
            raise                                # an order may be out: the crash handler + watchdog take over
        return skip(ds, row, f"error before any order: {type(e).__name__}: {str(e)[:120]}", status="ERROR")


def close_run():
    """15:12: if the main run died with a trade open, close it (cancel the stop order, buy back)"""
    if not get_lock(0):
        return log("the live run (or the watchdog) is still working - it closes the trade itself")
    try:
        return close_day()
    finally:
        release_lock()


def close_day():
    ds = f"{now():%Y-%m-%d}"
    if steady_open(ds):                                     # v5: Steady legs left open
        try:
            steady_close(Broker(get_api()), ds, open_state(ds) or st_load(ds), instruments())
        except Exception as e:
            say(f"LIVE ALERT {ds}: the 15:12 close of the Steady legs failed ({type(e).__name__}: {str(e)[:100]}) - CLOSE "
                f"THEM IN THE ANGEL ONE APP NOW")
    S = sload(ds)
    if S.get("phase") not in OPENING and S.get("phase") != "pre-unsure":
        return log("no open live trade")
    row = dict(date=ds, status="", notes="")
    row.update({k: v for k, v in (next((r for r in jload() if r.get("date") == ds), {}) or {}).items() if k in JCOLS})
    B = Broker(get_api())
    inst = instruments()
    sym = S["stock"]
    say(f"LIVE {ds}: the main run is not running and {sym} may still be open - closing it now")
    if S["phase"] in ("ordering", "pre-unsure") and S.get("entry_oid"):
        B.kill(S["entry_oid"], S.get("variety") or "NORMAL")
    if S.get("sl_oid"):
        o = B.kill(S["sl_oid"], "STOPLOSS")
        if B.st(o) == "complete":
            n, avg = filled(o)
            return done(B, ds, S, row, "stop-loss order filled", avg, n)
    left = -B.netqty(sym)
    if left <= 0:
        S["phase"] = "closed"
        ssave(ds, S)
        sweep(B, sym)
        if S.get("qty"):
            jsave(dict(row, status="CLOSED OUTSIDE", notes=(row.get("notes", "") + " flat at 15:12").strip()))
        return say(f"LIVE {ds}: {sym} is already flat")
    S.setdefault("qty", left)
    S.setdefault("entry_avg", float(S.get("paper_entry") or 0))
    n, avg = buy_back(B, sym, S["tok"], left, tick_of(inst, sym, float(S["entry_avg"] or 1)), None, "15:12 safety close")
    return done(B, ds, S, row, "15:12 safety close", avg, n)


# ---------------------------------------------------------------- v5: STEADY (2 shorts + 1 buy at the open, day lock)
SJOUR, SLOGF = f"{OUT}/steady_journal.csv", f"{OUT}/steady_log.csv"
MJOUR, MLOGF, MPICKS = f"{OUT}/money_journal.csv", f"{OUT}/money_log.csv", f"{SAI}/data/money"   # v5.7: money mode
BLOCKF = f"{OUT}/blocked.json"                             # v5.2: stocks Angel One would not take (caution list)
BLOCK_WORDS = ("cautionary", "surveillance", "ab4036")


def blocked_load():
    try:
        with open(BLOCKF) as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def is_blocked(blk, sym, ds, days):
    """refused for the caution list on or before ds, the last time at most `days` days before ds"""
    e = blk.get(sym) or {}
    try:
        return bool(e) and str(e["first"]) <= ds and (datetime.strptime(ds, "%Y-%m-%d") -
                                                     datetime.strptime(str(e["last"]), "%Y-%m-%d")).days <= days
    except Exception:
        return False


def block_add(sym, ds, why):
    d = blocked_load()
    e = d.get(sym) or {}
    d[sym] = dict(first=min(str(e.get("first", ds)), ds), last=max(str(e.get("last", ds)), ds), why=str(why)[:160])
    try:
        os.makedirs(OUT, exist_ok=True)
        with open(BLOCKF + ".tmp", "w") as fh:
            json.dump(d, fh, indent=1)
        os.replace(BLOCKF + ".tmp", BLOCKF)
    except Exception as e:
        log(f"  (the blocked list was not saved: {type(e).__name__})")


def block_word(txt):
    t = str(txt or "").lower()
    return any(w in t for w in BLOCK_WORDS)
SJCOLS = ["date", "leg", "side", "stock", "qty", "leverage", "limit", "entry_avg", "stop_trigger", "target", "exit_reason",
          "exit_avg", "gross_rs", "charges_rs", "net_rs", "status", "entry_order", "stop_order", "notes", "account_rs"]
SLCOLS = ["date", "mode", "legs", "filled", "lock_at", "net_rs", "notes"]
LEG_OPEN = ("ordering", "entered", "protected", "unsure", "target")    # v5.7: "target" = money mode's target order
SIDE_TXT = {-1: "SHORT", 1: "BUY"}
EST_SLIP = 0.0005                                          # the day lock counts 0.05% a fill + charges, as the paper


def st_file(ds, kind=None):
    return f"{OUT}/{'money' if kind == 'money' else 'steady'}_{ds}.json"       # v5.7: money mode's own file


def st_load(ds, kind=None):
    return jread(st_file(ds, kind))


def st_save(ds, S):
    os.makedirs(OUT, exist_ok=True)
    f = st_file(ds, S.get("kind"))
    with open(f + ".tmp", "w") as fh:
        json.dump(S, fh, indent=1)
    os.replace(f + ".tmp", f)


def steady_open(ds):
    """a real Steady (v5.7: or money mode) leg of the day may still hold a position or have a working order"""
    return open_state(ds) is not None


def open_state(ds):
    """v5.7: the day's real Steady or money-mode state that still has an open leg (None: none)"""
    for kind in (None, "money"):
        S = st_load(ds, kind)
        if S.get("mode") == "real" and any(x.get("phase") in LEG_OPEN for x in S.get("legs") or []):
            return S
    return None


def sj_load(path=None):
    try:
        with open(path or SJOUR) as fh:
            return list(csv.DictReader(fh))
    except Exception:
        return []


def sj_save(row):
    os.makedirs(OUT, exist_ok=True)
    path = MJOUR if row.get("_kind") == "money" else SJOUR       # v5.7: money mode's own journal
    key = (row["date"], str(row["leg"]))
    rows = [r for r in sj_load(path) if (r.get("date"), str(r.get("leg"))) != key] + [{c: row.get(c, "") for c in SJCOLS}]
    with open(path + ".tmp", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=SJCOLS)
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: (r["date"], str(r["leg"]))))
    os.replace(path + ".tmp", path)


def slog(rec):
    """the day's line in data/live/steady_log.csv (v5.7: money mode's in money_log.csv)"""
    try:
        path = MLOGF if rec.get("_kind") == "money" else SLOGF
        try:
            with open(path) as fh:
                old = list(csv.DictReader(fh))
        except Exception:
            old = []
        rows = [r for r in old if r.get("date") != rec.get("date")] + [{k: rec.get(k, "") for k in SLCOLS}]
        os.makedirs(OUT, exist_ok=True)
        with open(path + ".tmp", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=SLCOLS)
            w.writeheader()
            w.writerows(sorted(rows, key=lambda r: r["date"]))
        os.replace(path + ".tmp", path)
    except Exception as e:
        log(f"  (steady log not written: {type(e).__name__})")


def n_steady():
    """real Steady days so far (a leg held a position)"""
    return len({r.get("date") for r in sj_load() if r.get("status") in ("DONE", "CLOSED OUTSIDE")
                and str(r.get("qty") or "0") not in ("", "0")})


def steady_net():
    t = 0.0
    for r in sj_load():
        t += fnum(r.get("net_rs")) or 0.0
    return t


def steady_mode(c):
    """-> ('real' | 'dry' | 'off', why). live.json "steady": "on" = real money (only once the 9:16 order drill and the
    pre-open drill have passed), "dry" = a dry run at 9:06 (no order), "off"."""
    m = str(c.get("steady", "dry")).strip().lower()
    if m in ("on", "real"):
        need = [x for x, ok in (("the 9:16 order drill", drill_ok()), ("the pre-open drill", bool(jread(PRE_DRILLF).get(
            "passed")))) if not ok]
        if need:
            return "dry", "dry run until " + " and ".join(need) + " passed"
        k = int(c.get("steady_proof_days") or 0) - n_steady()
        return "real", "real money" + (" - the first Steady day is a 1x proof day" if k > 0 else "")
    if m == "dry":
        return "dry", "dry run, no order ('python3 live_trader.py steady on' = real money)"
    return "off", "off ('python3 live_trader.py steady dry' or 'steady on')"


def steady_picks(ds, c):
    """the candidates from the 9:15 paper bot's 9:06 picks (early_<date>.json) in the AI's order: the shorts of S7 (its
    10 best gap-up shorts) and the buys of S9 (its 5 best gap-down buys; S4's best one from an older paper bot), no
    cut - steady_run takes the first ones that pass the checks (v5.2) -> list (may be empty), or None if the file is not
    there yet"""
    d = jread(f"{OPX}/early_{ds}.json")
    if d.get("date") != ds:
        return None
    pk, px, band = d.get("picks") or {}, d.get("px") or {}, d.get("band") or {}
    out = []
    for sids, side in ((("S7",), -1), (("S9", "S4"), 1)):
        for x in next((pk.get(s) for s in sids if pk.get(s)), None) or []:
            sym = str(x[0])
            b = band.get(sym) or [0, 0]
            out.append(dict(sym=sym, side=side, px=fnum(px.get(sym)) or 0.0, gap=fnum(x[1]) or 0.0,
                            uc=fnum(b[0]) or 0.0, lc=fnum(b[1]) or 0.0))
    return out


def pos_of(B, sym):
    """the intraday position in sym -> (net shares: + long / - short, average buy price, average sell price)"""
    r = B.call("position") or {}
    if r.get("status") is False:
        raise RuntimeError(f"positions not readable: {str(r.get('message'))[:80]}")
    n, ba, sa = 0, 0.0, 0.0
    for p in r.get("data") or []:
        if p.get("tradingsymbol") == f"{sym}-EQ" and str(p.get("producttype", "")).upper() in ("INTRADAY", "MIS"):
            n += int(float(p.get("netqty") or 0))
            ba = ba or fnum(p.get("buyavgprice")) or fnum(p.get("totalbuyavgprice")) or 0.0
            sa = sa or fnum(p.get("sellavgprice")) or fnum(p.get("totalsellavgprice")) or 0.0
    return n, ba, sa


def held(B, x):
    """the leg's shares held in its own direction and their average price; a position the wrong way is reported"""
    n, ba, sa = pos_of(B, x["sym"])
    if n * x["side"] < 0:
        say(f"LIVE ALERT {x['sym']}: the account is {'LONG' if n > 0 else 'SHORT'} {abs(n)} shares - the Steady leg is a "
            f"{SIDE_TXT[x['side']]} - check the Angel One app")
        return 0, 0.0
    return abs(n), (ba if x["side"] > 0 else sa)


def close_out(B, sym, tok, side, qty, tick, kite, why):
    """close qty shares: a short with limit buys just over the ask (buy_back), a long with limit sells just under the
    bid (re-priced up to 5 times) -> (shares, average price)"""
    if side < 0:
        return buy_back(B, sym, tok, qty, tick, kite, why)
    got, val = 0, 0.0
    for k in range(5):
        left = qty - got
        if left <= 0:
            break
        try:
            q = B.quote(tok)
        except Exception:
            q = {}
        refs = [x for x in (q.get("bid") or 0, q.get("ltp") or 0) if x > 0]
        ref = min(refs) if refs else price_now(B, sym, tok, kite)
        if ref <= 0:
            nap(2)
            continue
        t = max(tick, table_tick(ref))
        px = rt(ref * (1 - EXIT_OVER * (1 + 2 * k)), t, "down")
        if q.get("lc"):
            px = max(px, rt(q["lc"], t, "up"))
        oid, why_not = B.place(ticket(sym, tok, "SELL", left, px))
        if not oid:
            log(f"  sell order refused ({why_not}) - trying again")
            nap(2)
            continue
        o = B.wait(oid, ("complete",), 10)
        if B.st(o) != "complete":
            o = B.kill(oid, "NORMAL") or o
        n, avg = filled(o)
        got, val = got + n, val + n * avg
        if B.st(o) not in DONE:
            say(f"LIVE ALERT {sym}: sell order {oid} could not be cancelled - not sending another (no double sell)")
            break
    if got < qty:
        say(f"LIVE ALERT {sym}: could only sell {got} of {qty} shares ({why}) - CLOSE IT IN THE ANGEL ONE APP NOW")
    return got, (val / got if got else 0.0)


def leg_row(ds, S, x):
    return dict(_kind=S.get("kind", ""), date=ds, leg=x["i"], side=SIDE_TXT[x["side"]], stock=x["sym"], qty=x.get("qty0") or x.get("qty") or "",
                leverage=f"{float(S.get('lev') or 0):g}", limit=f"{float(x.get('limit') or 0):.2f}",
                entry_avg=f"{float(x['entry_avg']):.2f}" if x.get("entry_avg") else "",
                stop_trigger=f"{float(x['sl_trigger']):.2f}" if x.get("sl_trigger") else "",
                target=f"{float(x['target']):.2f}" if x.get("target") else "", entry_order=x.get("oid", ""),
                stop_order=x.get("sl_oid", ""), account_rs=f"{float(S.get('account') or 0):.0f}", notes=x.get("note", ""))


def st_place_stop(B, ds, S, x, inst, then="closing the leg at once (no position without a stop)"):
    """the leg's stop-loss order at the exchange (a short: BUY trigger over the fill; a long: SELL trigger under it) ->
    ('ok' | 'filled' | 'failed', order row); never two stop orders"""
    sym, tok, qty, side = x["sym"], x["tok"], int(x["qty"]), x["side"]
    trig0 = float(x["stop"])
    tick = tick_of(inst, sym, trig0 * (1 + STOP_ROOM))
    try:
        q = B.quote(tok)
    except Exception:
        q = {}
    uc, lc = q.get("uc") or x.get("uc") or 0, q.get("lc") or x.get("lc") or 0
    if side < 0:
        trig = rt(trig0, tick, "up")
        lim = rt(trig * (1 + STOP_ROOM), tick, "up")
        if uc:
            top = rt(uc, tick, "down")
            trig, lim = min(trig, round(top - tick, 2)), min(lim, top)
    else:
        trig = rt(trig0, tick, "down")
        lim = rt(trig * (1 - STOP_ROOM), tick, "down")
        if lc:
            bot = rt(lc, tick, "up")
            trig, lim = max(trig, round(bot + tick, 2)), max(lim, bot)

    def keep(oid, o, res):
        x.update(sl_oid=oid, sl_trigger=trig, phase="protected")
        st_save(ds, S)
        sj_save(dict(leg_row(ds, S, x), status="OPEN"))
        return res, o

    for attempt in range(2):
        oid, why = B.place(ticket(sym, tok, "BUY" if side < 0 else "SELL", qty, lim, trigger=trig))
        o = B.wait(oid, ("trigger pending", "open"), 10) if oid else None
        s = B.st(o)
        if oid and s in ("trigger pending", "open"):
            return keep(oid, o, "ok")
        if oid and s == "complete":
            return keep(oid, o, "filled")
        if oid and o is None:                               # not in Angel One's list yet (around 9:15): keep it
            log(f"  stop order {oid} sent, not in Angel One's order list yet - kept (the bot also watches the price)")
            return keep(oid, o, "ok")
        if oid and s not in DONE:
            o = B.kill(oid, "STOPLOSS") or o
            s = B.st(o)
            if s == "complete":
                return keep(oid, o, "filled")
            if s not in DONE:
                say(f"LIVE ALERT {sym}: stop order {oid} is neither confirmed nor cancellable ('{s}') - the bot also "
                    f"watches the price itself; check the Angel One app")
                return keep(oid, o, "ok")
        log(f"  {sym} stop order not accepted ({why or s}: {(o or {}).get('text', '')}) - attempt {attempt + 1}")
        nap(1)
    say(f"LIVE ALERT {sym}: Angel One did not accept the stop-loss order - {then}")
    return "failed", None


def st_leg_done(B, ds, S, x, reason, avg_out, n_out):
    """the leg is over: its journal line (with shares closed earlier), no order left working, position 0"""
    n_all = int(x.get("out_n") or 0) + n_out
    v_all = float(x.get("out_v") or 0) + n_out * avg_out
    a_out = v_all / n_all if n_all else 0.0
    q0, a_in, side = int(x.get("qty0") or x.get("qty") or n_all), float(x.get("entry_avg") or 0), x["side"]
    gross = (a_out - a_in) * n_all * side
    ch = charges(n_all * a_out, q0 * a_in) if side < 0 else charges(q0 * a_in, n_all * a_out)
    ex = float(x.get("extra_net") or 0.0)                 # v6.0: both exit orders filled - the extra shares' result
    x.update(phase="closed", exit_reason=reason, exit_avg=a_out, net=gross - ch + ex, t_out=f"{now():%H:%M:%S}")
    st_save(ds, S)
    sj_save(dict(leg_row(ds, S, x), status="DONE", exit_reason=reason, exit_avg=f"{a_out:.2f}", gross_rs=f"{gross:.0f}",
                 charges_rs=f"{ch:.0f}", net_rs=f"{gross - ch + ex:.0f}"))
    say(f"LIVE {lbl(S)} {x['sym']}: closed ({reason}) - {SIDE_TXT[side]} {q0} in at {a_in:.2f}, out at {a_out:.2f} -> "
        f"Rs{gross - ch + ex:+,.0f} after charges",
        short=lambda: trade_line(x["sym"], side, a_in, a_out, gross - ch + ex, reason))
    bad = sweep(B, x["sym"])
    try:
        net = pos_of(B, x["sym"])[0]
    except Exception as e:
        net = None
        log(f"  flat check failed: {e}")
    if bad or net:
        say(f"LIVE ALERT {x['sym']}: after the exit " + ", ".join(y for y in (
            f"{bad} order(s) could not be cancelled" if bad else "", f"the position is {net} shares, not 0" if net else "")
            if y) + " - CHECK THE ANGEL ONE APP NOW")


def st_outside(B, ds, S, x, inst=None):
    """the leg's position was closed outside the bot (the app, Angel One's square-off). v6.0: or by its own exit order
    that the order list did not show - its exit orders are cancelled and their fills counted (the trade book when the
    order list cannot be read); neither readable -> asked again for up to 10 minutes before 'closed outside' (V30)"""
    if x.get("tg_oid") or x.get("sl_oid"):
        r = mn_exits_fills(B, ds, S, x, inst or {}, None, exits_kill(B, x), "closed outside the bot")
        if r == "done":
            return None
        if r == "unknown":
            t0 = x.get("outside_t")
            if not t0:
                x["outside_t"] = t0 = now().isoformat()
                st_save(ds, S)
            if (now() - datetime.fromisoformat(t0)).total_seconds() < 600:
                return log(f"  {x['sym']}: no position, and neither Angel One's order list nor its trade book can be "
                           f"read - asked again (not 'closed outside' yet)")
            say(f"LIVE ALERT {x['sym']}: no position for 10 minutes and Angel One's order list and trade book cannot be "
                f"read - counted as closed outside the bot; CHECK THE ANGEL ONE APP")
        elif int(x.get("out_n") or 0) > 0:                # part by its own exit orders, the rest closed outside
            return st_leg_done(B, ds, S, x, "closed outside the bot", 0.0, 0)
    sweep(B, x["sym"])
    x.update(phase="closed", exit_reason="closed outside the bot", net=0.0)
    st_save(ds, S)
    sj_save(dict(leg_row(ds, S, x), status="CLOSED OUTSIDE", notes="position closed outside the bot"))
    say(f"LIVE {lbl(S)} {x['sym']}: the position was closed outside the bot (app / broker) - its orders are cancelled")


def st_keep_open(B, ds, S, x, inst, rest, got_n, got_v, why):
    """an exit that could not close everything: a new stop-loss order for the rest; the leg stays open"""
    x.update(out_n=int(x.get("out_n") or 0) + got_n, out_v=float(x.get("out_v") or 0) + got_v, qty=rest, phase="entered",
             retry_at=(now() + timedelta(seconds=60)).isoformat())
    x.pop("sl_oid", None)
    x.pop("tg_oid", None)                                  # v5.7
    st_save(ds, S)
    res, o = st_place_stop(B, ds, S, x, inst, then="the bot tries again in a minute")
    if res == "filled":
        n, avg = filled(o)
        return st_leg_done(B, ds, S, x, "stop-loss order filled", avg, n)
    say(f"LIVE ALERT {x['sym']}: {rest} shares are still open after '{why}' - " +
        ("a new stop-loss order protects them; " if res == "ok" else "NO stop-loss order (Angel One not answering); ") +
        "the bot tries again - check the Angel One app")


def st_exit_leg(B, ds, S, x, inst, kite, why):
    sym, tok, side, qty = x["sym"], x["tok"], x["side"], int(x["qty"])
    if x.get("tg_oid") and x.get("sl_oid"):                 # v6.0 dual: both exit orders out first, their fills counted
        r = mn_exits_fills(B, ds, S, x, inst, kite, exits_kill(B, x), why)
        if r == "done":
            return None
        if r == "unknown":
            return log(f"  {sym}: the exit orders' state cannot be read now - '{why}' is tried again at the next check")
        qty = int(x["qty"])
        try:
            h = held(B, x)[0]
        except Exception:
            h = qty
        left = max(0, min(qty, h))
        if left == 0:
            if int(x.get("out_n") or 0) > 0:
                return st_leg_done(B, ds, S, x, why, 0.0, 0)
            return st_outside(B, ds, S, x, inst)
        n, avg = close_out(B, sym, tok, side, left, tick_of(inst, sym, float(x["entry_avg"])), kite, why)
        if left - n > 0:
            return st_keep_open(B, ds, S, x, inst, left - n, n, n * avg, why)
        return st_leg_done(B, ds, S, x, why, avg, n)
    if x.get("tg_oid"):                                     # v5.7: money mode's resting target order is the exit order
        o = B.kill(x["tg_oid"], "NORMAL")
        if B.st(o) == "complete":
            n, avg = filled(o)
            return st_leg_done(B, ds, S, x, "target", avg, n)
    else:
        o = B.kill(x["sl_oid"], "STOPLOSS") if x.get("sl_oid") else None
    if B.st(o) == "complete":
        n, avg = filled(o)
        return st_leg_done(B, ds, S, x, "stop-loss order filled", avg, n)
    n0, a0 = filled(o)                                      # a stop that filled in part before the cancel
    try:
        h = held(B, x)[0]
    except Exception:
        h = qty - n0
    left = max(0, min(qty - n0, h))
    if left == 0 and n0 == 0:
        return st_outside(B, ds, S, x)
    n, avg = close_out(B, sym, tok, side, left, tick_of(inst, sym, float(x["entry_avg"])), kite, why) if left else (0, 0.0)
    if left - n > 0:
        return st_keep_open(B, ds, S, x, inst, left - n, n0 + n, n0 * a0 + n * avg, why)
    tot = n0 + n
    return st_leg_done(B, ds, S, x, why, (n0 * a0 + n * avg) / tot if tot else 0.0, tot)


def st_protect(B, ds, S, x, inst, kite, n, avg):
    """after the fill: stop and target from the real fill, the stop-loss order at once -> True if the leg is open"""
    c = cfg()
    sp, tp, side = (float(S.get("sp") or c.get("steady_stop_pct") or 5),    # v5.7: money mode's own (5% / 2%)
                    float(S.get("tp") or c.get("steady_target_pct") or 3), x["side"])
    x.update(qty=n, qty0=n, entry_avg=avg, stop=avg * (1 - side * sp / 100), target=avg * (1 + side * tp / 100),
             phase="entered")
    st_save(ds, S)
    sj_save(dict(leg_row(ds, S, x), status="OPEN"))
    res, o = st_place_stop(B, ds, S, x, inst)
    if res == "filled":
        k, a = filled(o)
        st_leg_done(B, ds, S, x, "stop-loss order filled", a, k)
        return False
    if res != "ok":
        bn, bavg = close_out(B, x["sym"], x["tok"], side, n, tick_of(inst, x["sym"], avg), kite, "no stop order")
        if bn < n:
            st_keep_open(B, ds, S, x, inst, n - bn, bn, bn * bavg, "no stop order")
            return x.get("phase") in ("entered", "protected")
        st_leg_done(B, ds, S, x, "no stop order", bavg, bn)
        return False
    return True


def st_settle_leg(B, ds, S, x):
    """9:15:02 (v4's pre_settle for one leg, either side): the position first, else cancel what the auction did not
    fill; the position is the truth -> (shares, average) with the leg's phase set to entered / none / unsure"""
    sym, oid, var = x["sym"], x.get("oid"), x.get("variety") or "NORMAL"
    q0, lim = int(x.get("qty_ordered") or 0), float(x.get("limit") or x.get("px") or 0)

    def pos():
        try:
            return held(B, x)
        except Exception as e:
            log(f"  position of {sym} not readable: {str(e)[:80]}")
            return None, 0.0

    o = None
    if oid:
        try:
            o = B.order(oid)
        except Exception:
            o = None
    n_p, avg_p = pos()
    full = q0 > 0 and (n_p or 0) >= q0
    sure = full or B.st(o) in DONE
    if oid:
        for k in range(3):
            if sure:
                break
            r = None
            try:
                r = B.api.cancelOrder(oid, var if k < 2 else "NORMAL")
                log(f"  9:15 cancel of what did not fill ({sym} {oid}): {str(r)[:120]}")
            except Exception as e:
                log(f"  9:15 cancel of {oid}: {type(e).__name__}: {str(e)[:80]}")
            o2 = B.wait(oid, DONE, 4)
            o = o2 or o
            sure = B.st(o) in DONE or (o2 is None and isinstance(r, dict) and r.get("status") is True)
    elif not full:
        sure = sweep(B, sym) == 0
    n_o, avg_o = filled(o)
    n_t, avg_t = fills_of(B, oid) if oid and n_o == 0 else (0, 0.0)
    if not full:
        nap(1.0)
        n2, a2 = pos()
        if n2 is not None:
            n_p, avg_p = max(n_p or 0, n2), a2 or avg_p
    n = max(n_o, n_t, n_p or 0)
    if q0 and n >= q0:
        sure = True
    known = n_p is not None or B.st(o) in DONE
    if n <= 0:
        x["phase"] = "none" if (sure and known) else "unsure"
        x["note"] = "not filled in the auction" if x["phase"] == "none" else "order not confirmed cancelled"
        st_save(ds, S)
        return 0, 0.0
    avg = (avg_o if avg_o > 0 and n_o >= n else avg_t if avg_t > 0 and n_t >= n else avg_p if avg_p > 0 else 0.0)
    if avg <= 0:
        try:
            avg = aquote(B, x["tok"]).get("open") or 0.0
        except Exception:
            avg = 0.0
    if avg <= 0:
        avg = lim
    if not sure:
        say(f"LIVE ALERT {ds}: {kname(S)} {sym}: {n} of {q0} shares filled and the rest of order {oid} could not be "
            f"confirmed cancelled - check the Angel One app")
    x.update(phase="entered", qty=n, qty0=n, entry_avg=avg)
    st_save(ds, S)
    return n, avg


def st_recheck_leg(B, ds, S, x, inst, kite):
    """an order not confirmed cancelled at 9:15 (the watch loop every 5 minutes, or the watchdog)"""
    sym, oid, var = x["sym"], x.get("oid"), x.get("variety") or "NORMAL"
    o, gone = None, not oid
    if oid:
        try:
            o = B.order(oid)
        except Exception:
            o = None
        if B.st(o) not in DONE:
            r = None
            try:
                r = B.api.cancelOrder(oid, var)
            except Exception as e:
                log(f"  cancel {oid}: {type(e).__name__}: {str(e)[:80]}")
            o2 = B.wait(oid, DONE, 5)
            o = o2 or o
            gone = o2 is None and isinstance(r, dict) and r.get("status") is True
    else:
        sweep(B, sym)
    n, avg = held(B, x)
    if n > 0:
        say(f"LIVE ALERT {ds}: the {kname(S)} {sym} order filled {n} shares after 9:15 - protecting them now")
        sweep(B, sym)
        r = st_protect(B, ds, S, x, inst, kite, n, avg or float(x.get("limit") or x.get("px") or 0))
        S["lock_rs"] = lock_rs(S)
        S["stop_rs"] = stop_rs(S)
        st_save(ds, S)
        return r
    if B.st(o) in DONE or gone:
        x.update(phase="none", note="cancelled after 9:15, no position")
        st_save(ds, S)
        return say(f"LIVE {lbl(S)} {ds}: the {sym} order is {B.st(o) or 'cancelled'} now and there is no position - all clear")
    log(f"  the {sym} order is still not confirmed cancelled - checked again in 5 minutes")


def st_prices(B, legs, kite):
    """last prices of the open legs: one Angel One call for all, then one by one (Kite as the fallback)"""
    got = {}
    try:
        r = B.call("getMarketData", "LTP", {"NSE": [str(x["tok"]) for x in legs]}) or {}
        for f in (r.get("data") or {}).get("fetched") or []:
            got[str(f.get("symbolToken") or f.get("symboltoken") or "")] = fnum(f.get("ltp")) or 0.0
    except Exception:
        pass
    out = {}
    for x in legs:
        p = got.get(str(x["tok"])) or 0.0
        if p <= 0:
            p = price_now(B, x["sym"], x["tok"], kite)
        if p > 0:
            x["last_px"], x["last_px_t"] = p, now().isoformat()
        elif x.get("last_px_t") and (now() - datetime.fromisoformat(x["last_px_t"])).total_seconds() <= 60:
            p = float(x.get("last_px") or 0)                # a price from the last minute, not older
        out[x["sym"]] = p
    return out


def st_book(S, px):
    """the day's money now, as the paper Steady counts it: closed legs' net + open legs at the last price minus the
    costs of closing them -> rupees, or None if an open leg has no price"""
    tot = 0.0
    for x in S.get("legs") or []:
        if x.get("entry_avg"):                            # the paper counts 0.05% on the entry fill too
            tot -= EST_SLIP * int(x.get("qty0") or x.get("qty") or 0) * float(x["entry_avg"])
        if x.get("phase") == "closed":
            tot += float(x.get("net") or 0)
        elif x.get("phase") in ("entered", "protected", "target"):      # v6.0: money mode's target phase too
            p, q, a = px.get(x["sym"]) or 0.0, int(x.get("qty") or 0), float(x.get("entry_avg") or 0)
            if p <= 0:
                return None
            q0 = int(x.get("qty0") or q)
            done_n, done_v = int(x.get("out_n") or 0), float(x.get("out_v") or 0)
            g = x["side"] * ((done_v + q * p) - (done_n + q) * a)
            bv, sv = ((done_v + q * p), q0 * a) if x["side"] < 0 else (q0 * a, (done_v + q * p))
            tot += g - charges(bv, sv) - EST_SLIP * q * p
    return tot


def t920_off(c):
    """v5.4: the 9:20 backup trade switched off ("t920": "off" in data/live/live.json)"""
    return str(c.get("t920") or "on").strip().lower() == "off"


def lock_rs(S):
    """the day lock in rupees: steady_lock_pct of the money the filled legs traded"""
    if S.get("kind") == "money":                          # v5.7: no day lock in money mode
        return 0.0
    v = sum(int(x.get("qty0") or x.get("qty") or 0) * float(x.get("entry_avg") or 0) for x in S.get("legs") or []
            if x.get("entry_avg"))
    return float(cfg().get("steady_lock_pct") or 0.25) / 100 * v


def stop_rs(S):
    """v5.3: the day stop in rupees: steady_daystop_pct of the money the filled legs traded (0 = off)"""
    if S.get("kind") == "money":                          # v5.7: no day stop in money mode
        return 0.0
    v = sum(int(x.get("qty0") or x.get("qty") or 0) * float(x.get("entry_avg") or 0) for x in S.get("legs") or []
            if x.get("entry_avg"))
    return max(0.0, float(cfg().get("steady_daystop_pct") or 0)) / 100 * v


def next_mark(t):
    """the next 5-minute mark of the day lock (9:20, 9:25 ... 15:05) at or after t"""
    base = t.replace(hour=9, minute=20, second=0, microsecond=0)
    if t <= base:
        return base
    k = math.ceil((t - base).total_seconds() / 300 - 1e-9)
    return base + timedelta(minutes=5 * k)


def st_end(B, ds, S):
    """all legs are over: the day's summary (once)"""
    if S.get("kind") == "money":                          # v5.7
        return mn_end(B, ds, S)
    if S.get("phase") == "closed":
        return
    legs = S.get("legs") or []
    traded = [x for x in legs if x.get("entry_avg") and x.get("phase") == "closed"]
    net = sum(float(x.get("net") or 0) for x in traded)
    S["phase"] = "closed"
    st_save(ds, S)
    slog(dict(date=ds, mode="real", legs=" ".join(f"{SIDE_TXT[x['side']]}:{x['sym']}:{x.get('phase')}" for x in legs),
              filled=len(traded), lock_at=S.get("locked_at", ""), net_rs=f"{net:.0f}",
              notes=(S.get("note", "") + (f" day stop {S['stopped_at']}" if S.get("stopped_at") else "")).strip()))
    if traded:
        say(f"LIVE STEADY {ds}: day done - Rs{net:+,.0f} after charges (" + ", ".join(
            f"{x['sym']} Rs{float(x.get('net') or 0):+,.0f}" for x in traded) + ")" +
            (f", all closed by the day lock at {S['locked_at']}" if S.get("locked_at") else "") +
            (f", all closed by the day stop at {S['stopped_at']}" if S.get("stopped_at") else "") +
            f" | all Steady days so far Rs{steady_net():+,.0f}",
            short=lambda: f"{EM['sum']} Steady today: {pnl(net)}\n" + " | ".join(
                f"{x['sym']} {inr(float(x.get('net') or 0), sign=True)}" for x in traded) +
            (f"\nall closed at {S['locked_at']} (day profit locked)" if S.get("locked_at") else "") +
            (f"\nall closed at {S['stopped_at']} (day loss limit)" if S.get("stopped_at") else "") +
            f"\nAll Steady days so far: {inr(steady_net(), sign=True)}")


def st_watch(B, ds, S, inst, kite):
    """the open legs with their stops at the exchange: per leg target / stop filled / stop not filling / backstop /
    closed outside; the day lock at each 5-minute mark; 15:10 / kill switch close everything"""
    if S.get("kind") == "money":                          # v5.7
        return mn_watch(B, ds, S, inst, kite)
    nxt = next_mark(now())
    last_pos, last_re = now(), now()
    seen = {}
    while True:
        legs = [x for x in S["legs"] if x.get("phase") in ("entered", "protected")]
        uns = [x for x in S["legs"] if x.get("phase") == "unsure"]
        if not legs and not uns:
            break
        why_all = "kill switch" if killed() else "15:10 exit" if now() >= at(15, 10) else None
        if why_all:
            for x in legs:
                st_exit_leg(B, ds, S, x, inst, kite, why_all)
            for x in uns:
                st_recheck_leg(B, ds, S, x, inst, kite)
            break
        if uns and (now() - last_re).total_seconds() >= 300:
            last_re = now()
            for x in uns:
                st_recheck_leg(B, ds, S, x, inst, kite)
            continue
        try:
            book = {str(o.get("orderid")): o for o in B.book()}
        except Exception:
            book = None
        px = st_prices(B, legs, kite)
        for x in legs:
            if x.get("phase") not in ("entered", "protected"):
                continue
            sym, side = x["sym"], x["side"]
            tgt, trig = fnum(x.get("target")), fnum(x.get("sl_trigger")) or fnum(x.get("stop"))
            if x.get("retry_at") and now() < datetime.fromisoformat(x["retry_at"]):
                continue
            why = None
            o = book.get(str(x.get("sl_oid"))) if book is not None and x.get("sl_oid") else None
            s = B.st(o)
            if not x.get("sl_oid"):
                res, o2 = st_place_stop(B, ds, S, x, inst, then="closing the leg")
                if res == "filled":
                    n, avg = filled(o2)
                    st_leg_done(B, ds, S, x, "stop-loss order filled", avg, n)
                    continue
                if res != "ok":
                    why = "no stop order"
            elif s == "complete":
                n, avg = filled(o)
                st_leg_done(B, ds, S, x, "stop-loss order filled", avg, n)
                continue
            elif s == "open":                                # triggered: now a limit waiting for the other side
                st0 = seen.setdefault(f"trig{x['i']}", now())
                if (now() - st0).total_seconds() >= TRIG_WAIT:
                    why = "stop triggered but not filled"
            elif s in ("cancelled", "rejected"):
                if x.get("relaid"):
                    why = "stop order lost"
                else:
                    say(f"LIVE STEADY {sym}: the stop order is {s} ({(o or {}).get('text', '')}) - placing it again")
                    x["relaid"] = True
                    x.pop("sl_oid", None)
                    res, o2 = st_place_stop(B, ds, S, x, inst, then="closing the leg")
                    if res == "filled":
                        n, avg = filled(o2)
                        st_leg_done(B, ds, S, x, "stop-loss order filled", avg, n)
                        continue
                    if res != "ok":
                        why = "stop order lost"
                    trig = fnum(x.get("sl_trigger")) or trig
            p = px.get(sym) or 0.0
            k = f"pass{x['i']}"
            if why is None and p > 0 and trig and side * (trig - p) >= trig * 0.003 and s not in ("open", "complete"):
                seen[k] = seen.get(k, 0) + 1                 # the exchange stop did not act: the bot's own backstop
                if seen[k] >= 2:
                    why = "price passed the stop (bot backstop)"
            else:
                seen[k] = 0
            if why is None and tgt and p > 0 and side * (p - tgt) >= 0:
                why = "target"
            if why:
                st_exit_leg(B, ds, S, x, inst, kite, why)
        if (now() - last_pos).total_seconds() >= POS_EVERY:
            last_pos = now()
            for x in [y for y in S["legs"] if y.get("phase") in ("entered", "protected", "unsure")]:
                try:
                    h = held(B, x)[0]
                    if x.get("phase") == "unsure" and h > 0:
                        st_recheck_leg(B, ds, S, x, inst, kite)       # a late fill: protect it within 30 s
                    elif x.get("phase") != "unsure" and h == 0:
                        st_outside(B, ds, S, x)
                except Exception as e:
                    log(f"  position check failed: {e}")
        if now() >= nxt:
            open_now = [y for y in S["legs"] if y.get("phase") in ("entered", "protected")]
            thr = float(S.get("lock_rs") or 0)
            dst = float(S.get("stop_rs") or 0) if "stop_rs" in S else stop_rs(S)      # v5.3: the day stop (0 = off)
            if open_now and (thr > 0 or dst > 0):
                v = st_book(S, st_prices(B, open_now, kite))
                log(f"  day lock check {nxt:%H:%M}: the day " + (f"Rs{v:+,.0f} (lock at Rs{thr:,.0f}" + (
                    f", day stop at Rs{-dst:,.0f}" if dst > 0 else "") + ")" if v is not None
                    else "not known (a price is missing)"))
                if v is not None and dst > 0 and v <= -dst:
                    S["stopped_at"] = f"{nxt:%H:%M}"
                    st_save(ds, S)
                    say(f"LIVE STEADY {ds}: DAY STOP at {nxt:%H:%M} - the day is at Rs{v:+,.0f} (the day stop is at "
                        f"Rs{-dst:+,.0f}) - closing everything",
                        short=lambda: f"{EM['stop']} Day is down {inr(-v)} - closing all Steady trades (day stop)")
                    for y in open_now:
                        if y.get("phase") in ("entered", "protected"):
                            st_exit_leg(B, ds, S, y, inst, kite, "day stop")
                elif v is not None and thr > 0 and v >= thr:
                    S["locked_at"] = f"{nxt:%H:%M}"
                    st_save(ds, S)
                    say(f"LIVE STEADY {ds}: DAY LOCK at {nxt:%H:%M} - the day is up Rs{v:+,.0f} (the lock is "
                        f"Rs{thr:,.0f}) - closing everything",
                        short=lambda: f"{EM['lock']} Day is up {inr(v)} - closing all Steady trades")
                    for y in open_now:
                        if y.get("phase") in ("entered", "protected"):
                            st_exit_leg(B, ds, S, y, inst, kite, "day lock")
            nxt = next_mark(now() + timedelta(seconds=1))
        nap(POLL)
    if not any(x.get("phase") in LEG_OPEN for x in S["legs"]):
        st_end(B, ds, S)


def st_after_settle(B, ds, S, inst, kite):
    """9:15:02: settle every leg, protect what filled, then watch -> 'traded' / 'unsure' / ''"""
    if S.get("kind") == "money":                          # v5.7
        return mn_after_settle(B, ds, S, inst, kite)
    c = cfg()
    for x in S["legs"]:                                   # each leg settled and protected at once (less time without a stop)
        if x.get("phase") == "ordering":
            st_settle_leg(B, ds, S, x)
        if x.get("phase") == "entered" and not x.get("sl_oid"):
            sweep(B, x["sym"])                            # never two stop orders (a stop sent just before a crash)
            st_protect(B, ds, S, x, inst, kite, int(x["qty"]), float(x["entry_avg"]))
    got = [x for x in S["legs"] if x.get("entry_avg")]
    S["lock_rs"] = lock_rs(S)
    S["stop_rs"] = stop_rs(S)
    S["phase"] = "open"
    st_save(ds, S)
    live_legs = [x for x in S["legs"] if x.get("phase") in ("entered", "protected")]
    nof = [x for x in S["legs"] if x.get("phase") == "none" and x.get("note") == "not filled in the auction"]
    uns = [x for x in S["legs"] if x.get("phase") == "unsure"]
    if got:
        sp, tp = float(c.get("steady_stop_pct") or 5), float(c.get("steady_target_pct") or 3)
        say(f"LIVE STEADY {ds}: " + "; ".join(
            f"{SIDE_TXT[x['side']]} {x['qty']} {x['sym']} at {float(x['entry_avg']):.2f} - stop-loss order "
            + (f"{float(x['sl_trigger']):.2f}" if x.get("sl_trigger") else "none") + f", target {float(x['target']):.2f}"
            for x in live_legs) + (f" | not filled: {', '.join(x['sym'] for x in nof)}" if nof else "") +
            (f" | NOT CONFIRMED: {', '.join(x['sym'] for x in uns)}" if uns else "") +
            f" | stops {sp:g}% / targets {tp:g}%, everything closed once the day is up Rs{S['lock_rs']:,.0f}"
            + (f" or down Rs{float(S.get('stop_rs') or 0):,.0f}" if float(S.get("stop_rs") or 0) > 0 else "") + " (checked at "
            "9:20, 9:25 ...), out by 15:10",
            short=lambda: "\n".join(["Steady trades open:"] + [
                f"{'SOLD' if x['side'] < 0 else 'BOUGHT'} {x['sym']} - {x['qty']} at {float(x['entry_avg']):.2f} (stop-loss "
                + (f"{float(x['sl_trigger']):.2f}" if x.get("sl_trigger") else "NONE") + f", target {float(x['target']):.2f})"
                for x in live_legs] + [f"{EM['no']} {x['sym']} not filled" for x in nof] +
                [f"{EM['warn']} {x['sym']} not confirmed - check the Angel One app" for x in uns] +
                [f"All close when the day is up {inr(S['lock_rs'])}" + (
                    f" or down {inr(float(S.get('stop_rs') or 0))}" if float(S.get("stop_rs") or 0) > 0 else "")
                 + ", or at 15:10"]))
        st_watch(B, ds, S, inst, kite)
        return "traded"
    if uns:
        say(f"LIVE ALERT {ds}: Steady order(s) {', '.join(x['sym'] + ' ' + str(x.get('oid')) for x in uns)} could not be "
            f"confirmed cancelled and there is no position - NO 9:20 trade today; the bot keeps checking (a fill gets its "
            f"stop-loss order within 30 seconds). Look in the Angel One app and cancel them if they are still open.")
        st_watch(B, ds, S, inst, kite)
        return "unsure"
    st_end(B, ds, S)
    say(f"LIVE STEADY {ds}: nothing filled in the opening auction (" + ", ".join(x["sym"] for x in nof) +
        ") - the orders are cancelled; the 9:20 trade goes on as usual",
        short="Steady: no order filled at 9:15 - no Steady trade today. The 9:20 trade can still run.")
    return ""


def steady_run(B, ds, c, cash, inst, kite, sm):
    """v5, 9:06: the Steady legs as LIMIT orders in the pre-open (real money, or a dry run that places nothing) ->
    'traded' (legs were taken and ran to the end: no 9:20 trade), 'unsure' (an order may still be working: no 9:20
    trade) or '' (no Steady position: the 9:20 trade goes on). v5.2: a pick that fails a check, or that Angel One will
    not take (the exchange's caution list, error AB4036), is replaced by the next one of the AI's list (shorts: S7's 10,
    buys: S9's 5); such stocks are remembered in data/live/blocked.json and skipped for steady_block_days; the limit is
    steady_limit_pct (5%) from the 9:06 price (v5.1: 2%)"""
    mode, why = sm
    if mode == "off":
        return ""
    real = mode == "real"
    head = f"LIVE STEADY {ds}" if real else f"STEADY DRY RUN {ds} (no order)"
    rec = dict(date=ds, mode=mode)

    def none(note):
        rec["notes"] = note
        slog(rec)
        say(f"{head}: {note}" + (" - the 9:20 trade goes on as usual" if real else ""),
            short=lambda: (lambda t: f"Steady: no trade today - {t}. The 9:20 trade can still run." if real else
                           f"{EM['prac']} Steady practice: no trade today - {t}")(
                "no picks at 9:06 (was Kite logged in before 9:05?)" if note.startswith("no 9:06 picks") else note))
        return ""

    if now() > at(*PICK_BY):
        return none(f"ready only at {now():%H:%M:%S} - too late for the pre-open")
    if not wait_until(at(9, 6, 0)):
        return ""
    while True:
        legs = steady_picks(ds, c)
        if legs is not None or killed() or now() >= at(*PICK_BY):
            break
        nap(1)
    if killed():
        return ""
    if legs is None:
        return none("no 9:06 picks by 9:06:40 (Kite logged in after 9:05? the 9:15 paper bot not ready?)")
    if not legs:
        return none("no stock to trade at 9:06")
    sp = float(c.get("steady_stop_pct") or 5)
    bdays = int(float(c.get("steady_block_days") or 21))
    minpx = max(0.0, float(c.get("steady_min_price") or 0))     # v5.6
    blk = blocked_load()
    want = {-1: max(int(c.get("steady_shorts", 2)), 0), 1: max(int(c.get("steady_buys", 1)), 0)}
    spare = {-1: [x for x in legs if x["side"] < 0], 1: [x for x in legs if x["side"] > 0]}
    ok, notes = [], []

    def check(x):
        """'' if the stock can be traded now, else why not"""
        sym = x["sym"]
        if is_blocked(blk, sym, ds, bdays):
            return f"{sym}: blocked by Angel One since {blk[sym].get('first')} (the exchange's caution list)"
        tok = (inst.get(sym) or (None,))[0]
        if not tok:
            return f"{sym} not in Angel One's list"
        if x["px"] <= 0:
            return f"{sym} has no 9:06 price"
        if minpx > 0 and x["px"] < minpx:                       # v5.6: very cheap stocks jump past their stops
            return f"{sym}: price {x['px']:.2f} is under Rs{minpx:g} (cheap stock)"
        try:
            aq = aquote(B, tok)
        except Exception as e:
            aq = {}
            log(f"  Angel One quote of {sym}: {type(e).__name__}: {str(e)[:80]} - Kite's band is used")
        uc, lc, ao = aq.get("uc") or x["uc"], aq.get("lc") or x["lc"], aq.get("open") or 0.0
        if ao > 0 and abs(ao / x["px"] - 1) > 0.02:
            return f"{sym}: Angel One's pre-open price {ao:.2f} is more than 2% from Kite's {x['px']:.2f}"
        if x["side"] < 0:
            room = (uc / x["px"] - 1) * 100 if uc > 0 else None
        else:
            room = (1 - lc / x["px"]) * 100 if lc > 0 else None
        if room is not None and room < sp + CIRCUIT_EXTRA:
            return (f"{sym}: its {'upper' if x['side'] < 0 else 'lower'} price limit is only {room:.2f}% away - "
                    f"nearer than the {sp:g}% stop (AGOL lesson)")
        x.update(tok=tok, uc=uc, lc=lc)
        return ""

    def take(side):
        """the next stock of this side's list that passes the checks (v5.2), or None"""
        while spare[side]:
            x = spare[side].pop(0)
            w = check(x)
            if not w:
                return x
            notes.append(w)
        return None

    for side in (-1, 1):
        for _ in range(want[side]):
            x = take(side)
            if x is None:
                break
            ok.append(x)
    if not ok:
        return none("no leg passed the checks: " + "; ".join(notes))
    lev = float(c["leverage"])
    proof = n_steady() < int(c.get("steady_proof_days") or 0)
    if proof:
        lev = min(lev, 1.0)
    if (cash < 1000) if all_in(c) else (cash < 0.5 * float(c["capital"])):
        return none(f"only Rs{cash:,.0f} cash in Angel One")
    cap = base_money(c, cash)
    per = cap * lev / len(ok)
    mp = float(c.get("max_position") or 0)
    if mp > 0:
        per = min(per, mp)
    need, f = 0.0, 1.0
    for x in ok:
        x["qty"] = int(per / x["px"])
        try:
            x["need"] = B.margin(x["tok"], x["qty"], x["px"], "SELL" if x["side"] < 0 else "BUY") if x["qty"] >= 1 else 0.0
        except Exception:
            x["need"] = 0.0
        x["mps"] = x["need"] / x["qty"] if x["qty"] >= 1 else 0.0     # v5.5: Angel One margin a share
        need += x["need"]
    if need > 0.95 * cash:
        f = 0.95 * cash / need
        log(f"  Angel One margin for all legs Rs{need:,.0f} > 95% of the cash - each leg cut to {f * 100:.0f}%")
        for x in ok:
            x["qty"] = int(x["qty"] * f)
    for x in [y for y in ok if y["qty"] < 1]:
        notes.append(f"{x['sym']}: not enough money for 1 share")
    ok = [x for x in ok if x["qty"] >= 1]
    if not ok:
        return none("not enough money for the legs: " + "; ".join(notes))
    pct = float(c.get("steady_limit_pct") or 5.0)

    def limit_of(x):
        tick = tick_of(inst, x["sym"], x["px"])
        lim = rt(x["px"] * (1 + x["side"] * pct / 100), tick, "up" if x["side"] < 0 else "down")   # short 5% under
        if x["lc"] > 0:
            lim = max(lim, rt(x["lc"], tick, "up"))
        if x["uc"] > 0:
            lim = min(lim, rt(x["uc"], tick, "down"))
        return lim

    for x in ok:
        x["limit"] = limit_of(x)
    what = "; ".join(f"{SIDE_TXT[x['side']]} {x['qty']} {x['sym']} at limit {x['limit']:.2f} (9:06 {x['px']:.2f}, gap "
                     f"{x['gap']:+.2f}%)" for x in ok)
    tot = sum(x["qty"] * x["px"] for x in ok)
    size = f"Rs{tot:,.0f} in all = {tot / max(cap, 1):.1f}x of Rs{cap:,.0f}" + (", the 1x proof day" if proof else "")
    rec.update(legs=" ".join(f"{SIDE_TXT[x['side']]}:{x['sym']}:{x['qty']}@{x['limit']:.2f}" for x in ok))
    if notes:
        rec["notes"] = "; ".join(notes)
    if not real:
        rec["filled"] = "dry run"
        slog(rec)
        say(f"{head}: would {what} ({size}) - a short fills at the 9:15 open if that is at or above its limit, the buy "
            f"if at or below" + (f" | left out: {'; '.join(notes)}" if notes else "") + f" | {why}",
            short=lambda: f"{EM['prac']} Steady practice (no real orders):\n" + "\n".join(
                f"{'SELL' if x['side'] < 0 else 'BUY'} {x['sym']} - {x['qty']} shares at ~{x['px']:.2f}" for x in ok) +
            (f"\nSkipped: {', '.join(t.split(':')[0].split(' ')[0] for t in notes)}" if notes else ""))
        if wait_until(at(9, 15, 3)):
            res, shres = [], []
            for x in ok:
                try:
                    op = aquote(B, x["tok"]).get("open") or 0.0
                except Exception:
                    op = 0.0
                fill = op > 0 and (op >= x["limit"] if x["side"] < 0 else op <= x["limit"])
                res.append(f"{x['sym']} opened {op:.2f} -> " + ("would have FILLED" if fill else "would NOT have filled"
                                                                if op > 0 else "not known"))
                shres.append(f"{x['sym']} {EM['ok']} would fill (opened {op:.2f})" if fill else
                             f"{x['sym']} {EM['no']} would not fill (opened {op:.2f})" if op > 0 else
                             f"{x['sym']}: opening price not known")
            rec["notes"] = "; ".join(res)
            slog(rec)
            say(f"{head}: " + "; ".join(res), short=lambda: f"{EM['prac']} Steady practice at 9:15:\n" + "\n".join(shres))
        return ""
    if now() > at(*ORDER_BY):
        return none(f"ready only at {now():%H:%M:%S} - too late to place the orders safely")
    per_leg = per * f

    def leg_of(x):
        return dict(i=0, sym=x["sym"], tok=x["tok"], side=x["side"], px=x["px"], gap=x["gap"], uc=x["uc"], lc=x["lc"],
                    limit=x["limit"], qty_ordered=x["qty"], phase="ordering", mps=float(x.get("mps") or 0.0))

    S = dict(date=ds, mode="real", phase="ordering", lev=lev, proof=proof, account=cash, base=cap, n_legs=len(ok),
             per_leg=round(per_leg, 2), legs=[dict(leg_of(x), i=i) for i, x in enumerate(ok)])
    st_save(ds, S)
    last = [now()]                                   # v5.5: when the last order went out

    def place(x):
        last[0] = now()
        oid, why_not = B.place(ticket(x["sym"], x["tok"], "SELL" if x["side"] < 0 else "BUY", x["qty_ordered"], x["limit"]))
        if oid:
            x["oid"] = oid
        else:
            x.update(phase="none", note=f"Angel One refused the order: {why_not}")
        st_save(ds, S)

    def in_play(but=None):
        """v5.5: the Angel One margin of the orders out and still working (margin a share x shares)"""
        return sum(float(z.get("mps") or 0) * int(z.get("qty_ordered") or 0) for z in S["legs"]
                   if z is not but and z.get("phase") == "ordering" and z.get("oid"))

    def fit(y):
        """v5.5: a stock put in for a refused one gets its own Angel One margin check and is cut so that all the orders
        together stay within 95% of the cash (2026-11-27: the swapped-in buy was rejected for 'Insufficient Funds')"""
        p = max(float(y["px"]), float(y["limit"]))
        try:
            m = B.margin(y["tok"], y["qty"], p, "SELL" if y["side"] < 0 else "BUY")
        except Exception:
            m = 0.0
        y["mps"] = m / y["qty"] if m > 0 else 0.0
        free = 0.95 * cash - in_play()
        if m > free:
            q = int(y["qty"] * max(free, 0.0) / m)
            log(f"  {y['sym']}: Angel One margin Rs{m:,.0f}, Rs{max(free, 0.0):,.0f} still free - {q} shares instead "
                f"of {y['qty']}")
            y["qty"] = q
        return y["qty"] >= 1

    def replace_blocked():
        """v5.2: a leg Angel One will not take (the exchange's caution list) -> remembered; the next stock of its side"""
        k = 0
        while k < len(S["legs"]):
            x = S["legs"][k]
            k += 1
            if x.get("phase") != "none" or x.get("replaced") or not block_word(x.get("note")):
                continue
            x["replaced"] = True
            block_add(x["sym"], ds, x.get("note"))
            st_save(ds, S)
            if now() >= at(*ORDER_BY):
                log(f"  {x['sym']} is blocked by Angel One (the exchange's caution list) - too late for another order")
                continue
            y = None
            while now() < at(*ORDER_BY):
                y = take(x["side"])
                if y is None:
                    break
                y["qty"] = int(per_leg / y["px"])
                if y["qty"] >= 1:
                    break
                notes.append(f"{y['sym']}: not enough money for 1 share")
                y = None
            if y is None:
                log(f"  {x['sym']} is blocked by Angel One (the exchange's caution list) - no other "
                    f"{SIDE_TXT[x['side']]} stock to take")
                continue
            y["limit"] = limit_of(y)
            if not fit(y):                                  # v5.5: all the orders must fit in the cash
                notes.append(f"{y['sym']}: not enough money left (Angel One margin)")
                log(f"  {x['sym']} is blocked by Angel One (the exchange's caution list) - not enough money left for "
                    f"{y['sym']}")
                continue
            if now() >= at(*ORDER_BY):
                log(f"  {x['sym']} is blocked by Angel One (the exchange's caution list) - too late for another order")
                continue
            z = dict(leg_of(y), i=len(S["legs"]), instead_of=x["sym"])
            S["legs"].append(z)
            log(f"  {x['sym']} is blocked by Angel One (the exchange's caution list) - {SIDE_TXT[z['side']]} "
                f"{z['qty_ordered']} {z['sym']} at limit {z['limit']:.2f} instead")
            place(z)

    retried = set()

    def retry_small(x, o):
        """a money rejection before 9:06:55: once more at 1x - v5.5: or what still fits beside the other orders, if
        less; also when the rejection shows only at the end of the 9:06 check. True: the smaller order is out"""
        txt = str((o or {}).get("text") or "").lower()
        if (x["i"] in retried or B.st(o) != "rejected" or filled(o)[0] != 0 or lev <= 1 or now() >= at(9, 6, 55)
                or not any(w in txt for w in ("margin", "fund", "insufficient"))):
            return False
        retried.add(x["i"])
        q1 = q1x = int(cap / max(int(S.get("n_legs") or 1), 1) / x["px"])
        mps = float(x.get("mps") or 0)
        if mps > 0:
            q1 = min(q1, int(max(0.95 * cash - in_play(but=x), 0.0) / mps))
            a = re.search(r"available funds\D{0,12}([\d,]+(?:\.\d+)?)", txt)    # Angel One's own numbers, if given
            b = re.search(r"require\D{0,12}([\d,]+(?:\.\d+)?)", txt)
            if a and b:
                av, rq = float(a.group(1).replace(",", "")), float(b.group(1).replace(",", ""))
                q1 = min(q1, int((0.95 * av - (rq - int(x["qty_ordered"]) * mps)) / mps))
        if not 1 <= q1 < int(x["qty_ordered"]):
            return False
        log(f"  {x['sym']} rejected for margin ({txt[:60]}) - once more " +
            (f"at 1x ({q1} shares)" if q1 == q1x else f"with {q1} shares (what still fits)"))
        last[0] = now()
        oid, why_not = B.place(ticket(x["sym"], x["tok"], "SELL" if x["side"] < 0 else "BUY", q1, x["limit"]))
        if oid:
            x.update(oid=oid, qty_ordered=q1)
            st_save(ds, S)
            return True
        log(f"  {x['sym']}: the smaller order was refused too ({str(why_not)[:80]})")
        return False

    def settle_906():
        """the orders' state before the auction: wait for 'open' (a margin rejection: once more at 1x), cancel what
        is not in the auction (e.g. held as an after-market order)"""
        end = min(now() + timedelta(seconds=15), at(9, 7, 0))
        while True:
            try:
                bk = {str(o.get("orderid")): o for o in B.book()}
            except Exception:
                bk = {}
            rows = {x["i"]: bk.get(str(x.get("oid"))) for x in S["legs"]
                    if x.get("phase") == "ordering" and x.get("oid") and not x.get("st906")}
            pend = [i for i, o in rows.items() if B.st(o) not in ("open", "complete", "rejected", "cancelled")]
            for x in S["legs"]:                             # a margin rejection: once more, smaller
                if retry_small(x, rows.get(x["i"])):
                    pend.append(x["i"])
            if (not pend and now() >= last[0] + timedelta(seconds=3)) or now() >= end:   # v5.5: 3 s for a late rejection
                break
            nap(1)
        try:
            bk = {str(o.get("orderid")): o for o in B.book()}
        except Exception:
            bk = {}
        again = False
        for x in S["legs"]:
            if x.get("phase") != "ordering" or not x.get("oid") or x.get("st906"):
                continue
            o = bk.get(str(x["oid"]))
            s = B.st(o)
            if retry_small(x, o):                           # v5.5: a money rejection that shows only now
                again = True
                continue
            x["variety"] = var = str((o or {}).get("variety") or "NORMAL").upper()
            if s in ("rejected", "cancelled") and filled(o)[0] == 0:
                x.update(phase="none", note=f"order {s}" + (f" ({o.get('text')})" if (o or {}).get("text") else ""))
            elif s not in ("open", "complete"):             # e.g. held as an after-market order: not in the auction
                o2 = B.kill(x["oid"], var) or o
                if var != "NORMAL" and B.st(o2) not in DONE:
                    o2 = B.kill(x["oid"], "NORMAL") or o2
                if B.st(o2) in ("cancelled", "rejected") and filled(o2)[0] == 0:
                    x.update(phase="none", note=f"order '{s or 'not shown'}', not in the opening auction - cancelled")
                else:
                    say(f"LIVE ALERT {ds}: the Steady {x['sym']} order {x['oid']} is '{s or 'not shown'}' and could not "
                        f"be cancelled - it is settled at 9:15")
            x["st906"] = s or "not shown"
        st_save(ds, S)
        if again:                                           # v5.5: the smaller order's state
            settle_906()

    for x in S["legs"]:
        place(x)
    replace_blocked()
    settle_906()
    if any(x.get("phase") == "none" and not x.get("replaced") and block_word(x.get("note")) for x in S["legs"]):
        replace_blocked()                                   # turned down after it was taken: the next stock, once more
        settle_906()
    work = [x for x in S["legs"] if x.get("phase") == "ordering"]
    off = [x for x in S["legs"] if x.get("phase") == "none"]
    blkd = [x for x in off if block_word(x.get("note"))]
    S["note"] = "; ".join(notes + [f"{x['sym']} blocked by Angel One" for x in blkd])
    st_save(ds, S)
    if not work:
        S["phase"] = "none"
        st_save(ds, S)
        rec["notes"] = "; ".join(f"{x['sym']}: {x.get('note', '')}" for x in off)
        return none("no Steady order is working - " + rec["notes"])
    what = "; ".join(f"{SIDE_TXT[x['side']]} {x['qty_ordered']} {x['sym']} at limit {x['limit']:.2f} (9:06 {x['px']:.2f}, "
                     f"gap {x['gap']:+.2f}%)" + (f" instead of {x['instead_of']}" if x.get("instead_of") else "")
                     for x in work)
    tot = sum(x["qty_ordered"] * x["px"] for x in work)
    size = f"Rs{tot:,.0f} in all = {tot / max(cap, 1):.1f}x of Rs{cap:,.0f}" + (", the 1x proof day" if proof else "")

    def rep(x):
        r = [y["sym"] for y in S["legs"] if y.get("instead_of") == x["sym"] and y.get("phase") == "ordering"]
        return f" {EM['to']} {r[0]} instead" if r else ""

    say(f"{head}: {what} ({size}) | orders at the exchange: " + ", ".join(f"{x['sym']} '{x.get('st906')}'" for x in work)
        + (f" | not placed: {'; '.join(x['sym'] + ' ' + x.get('note', '') for x in off)}" if off else "")
        + (f" | left out: {'; '.join(notes)}" if notes else "") + " | the stop-loss orders go in at 9:15",
        short=lambda: f"{EM['sent']} Steady orders sent (REAL money):\n" + "\n".join(
            f"{'SELL' if x['side'] < 0 else 'BUY'} {x['sym']} - {x['qty_ordered']} shares at ~{x['px']:.2f}" for x in work)
        + f"\nTotal {inr(tot)} ({lev:g}x" + (", first day" if proof else "") + ")"
        + "".join(f"\n{EM['no']} {x['sym']} blocked by Angel One (exchange caution list){rep(x)}" for x in blkd)
        + (f"\nNot placed: {', '.join(x['sym'] for x in off if x not in blkd)}" if [x for x in off if x not in blkd]
           else "")
        + (f"\nSkipped: {', '.join(t.split(':')[0].split(' ')[0] for t in notes)}" if notes else ""))
    cut = False
    while now() < at(*SETTLE):
        if killed() and not cut and now() < at(*LATE_CANCEL):
            for x in work:
                o2 = B.kill(x["oid"], x.get("variety") or "NORMAL")
                log(f"  kill switch: the Steady {x['sym']} order {x['oid']} -> '{B.st(o2)}'")
            cut = True
        nap(min(5.0, max(0.5, (at(*SETTLE) - now()).total_seconds())))
    return st_after_settle(B, ds, S, inst, kite)


def steady_resume(B, ds, S, inst, kite):
    """a restart (crash handler / watchdog) with Steady legs open: settle, protect, recheck, watch"""
    say(f"LIVE {lbl(S)} {ds}: picking up the day's legs after a restart")
    if any(x.get("phase") == "ordering" for x in S["legs"]):
        if S.get("phase") == "ordering":                  # the pre-open orders were out when the bot stopped
            try:
                bk = B.book()
            except Exception:
                bk = []
            for x in S["legs"]:
                if x.get("phase") == "ordering" and not x.get("oid"):
                    for o in bk:
                        if (o.get("tradingsymbol") == f"{x['sym']}-EQ" and str(o.get("quantity")) == str(x["qty_ordered"])
                                and o.get("transactiontype") == ("SELL" if x["side"] < 0 else "BUY")
                                and str(o.get("ordertag") or "").startswith("lt")):
                            x.update(oid=str(o.get("orderid")), variety=str(o.get("variety") or "NORMAL").upper())
                            break
            st_save(ds, S)
            while now() < at(*SETTLE):
                nap(min(20.0, max(0.5, (at(*SETTLE) - now()).total_seconds())))
            return st_after_settle(B, ds, S, inst, kite)
        for x in S["legs"]:                               # settled already: an entry order is not expected here
            if x.get("phase") == "ordering":
                x["phase"] = "unsure"
        st_save(ds, S)
    for x in S["legs"]:
        if x.get("phase") == "unsure":
            st_recheck_leg(B, ds, S, x, inst, kite)
        elif x.get("phase") == "entered":                 # filled, the stop order may not be in
            sweep(B, x["sym"])
            try:
                n, avg = held(B, x)
            except Exception as e:
                say(f"LIVE ALERT {ds}: cannot read the {x['sym']} position ({str(e)[:80]}) - check the Angel One app; the "
                    f"watchdog tries again in 5 minutes")
                continue
            if n <= 0:
                if int(x.get("out_n") or 0) > 0:
                    st_leg_done(B, ds, S, x, "closed before the restart", float(x.get("out_v") or 0) / int(x["out_n"]), 0)
                else:
                    st_outside(B, ds, S, x)
                continue
            if not x.get("entry_avg"):
                x["entry_avg"] = avg or float(x.get("limit") or x.get("px") or 0)
            x["qty"] = n
            x.pop("sl_oid", None)
            res, o = st_place_stop(B, ds, S, x, inst, then="closing the leg")
            if res == "filled":
                k, a = filled(o)
                st_leg_done(B, ds, S, x, "stop-loss order filled", a, k)
            elif res != "ok":
                st_exit_leg(B, ds, S, x, inst, kite, "no stop order")
    st_watch(B, ds, S, inst, kite)
    if not any(x.get("phase") in LEG_OPEN for x in S["legs"]):
        st_end(B, ds, S)
    return "traded"


def steady_close(B, ds, S, inst):
    """15:12: legs still open after the main run died - cancel their orders and close them"""
    say(f"LIVE {lbl(S)} {ds}: the main run is not running and {kname(S)} legs may still be open - closing them now")
    for x in S["legs"]:
        if x.get("phase") not in LEG_OPEN:
            continue
        if x.get("phase") in ("ordering", "unsure") and x.get("oid"):
            B.kill(x["oid"], x.get("variety") or "NORMAL")
        if x.get("tg_oid") and x.get("sl_oid"):           # v6.0 dual: both exit orders out, their fills counted
            if mn_exits_fills(B, ds, S, x, inst, None, exits_kill(B, x), "15:12 safety close") == "done":
                continue
        if x.get("tg_oid"):                               # v5.7: money mode's target order
            o = B.kill(x["tg_oid"], "NORMAL")
            n0, a0 = filled(o)
            if B.st(o) == "complete":
                st_leg_done(B, ds, S, x, "target", a0, n0)
                continue
            if n0:
                x.update(out_n=int(x.get("out_n") or 0) + n0, out_v=float(x.get("out_v") or 0) + n0 * a0,
                         qty=max(int(x.get("qty") or 0) - n0, 0))
            x.pop("tg_oid", None)
        if x.get("sl_oid"):
            o = B.kill(x["sl_oid"], "STOPLOSS")
            if B.st(o) == "complete":
                n, avg = filled(o)
                st_leg_done(B, ds, S, x, "stop-loss order filled", avg, n)
                continue
        n, avg = held(B, x)
        if n <= 0:
            sweep(B, x["sym"])
            if x.get("entry_avg"):
                if int(x.get("out_n") or 0) > 0:
                    st_leg_done(B, ds, S, x, "closed before 15:12", float(x.get("out_v") or 0) / int(x["out_n"]), 0)
                else:
                    st_outside(B, ds, S, x)
            else:
                x.update(phase="none", note=x.get("note") or "no position at 15:12")
                st_save(ds, S)
            continue
        if not x.get("entry_avg"):
            x.update(entry_avg=avg or float(x.get("limit") or x.get("px") or 0), qty0=n)
        x["qty"] = n
        k, a = close_out(B, x["sym"], x["tok"], x["side"], n, tick_of(inst, x["sym"], float(x["entry_avg"] or 1)), None,
                         "15:12 safety close")
        st_leg_done(B, ds, S, x, "15:12 safety close", a, k)
    st_end(B, ds, S)


# ---------------------------------------------------------------- v5.7: MONEY MODE (the Rs1.3 lakh strategy)
def lbl(S):
    """v5.7: the name in a leg's messages: MONEY (money mode) or STEADY"""
    return "MONEY" if (S or {}).get("kind") == "money" else "STEADY"


def kname(S):
    return "money" if (S or {}).get("kind") == "money" else "Steady"


def cfg_set(**kv):
    """v5.7: change settings in data/live/live.json (the whole file replaced at once); False if it is unreadable"""
    if os.path.exists(CFG) and not jread(CFG):
        return False
    d = jread(CFG)
    d.update(kv)
    os.makedirs(OUT, exist_ok=True)
    with open(CFG + ".tmp", "w") as fh:
        json.dump(d, fh, indent=1)
    os.replace(CFG + ".tmp", CFG)
    return True


def money_mode(c):
    """v5.7: -> ('real' | 'dry' | 'off', why). live.json "money": "on" = real money (once the 9:16 order drill and the
    pre-open drill have passed), "dry" = a dry run at 9:06 (no order), "off" (the default)"""
    m = str(c.get("money", "off")).strip().lower()
    if m in ("on", "real"):
        need = [x for x, ok in (("the 9:16 order drill", drill_ok()), ("the pre-open drill", bool(jread(PRE_DRILLF).get(
            "passed")))) if not ok]
        if need:
            return "dry", "dry run until " + " and ".join(need) + " passed"
        k = int(c.get("money_proof_trades") or 0) - n_money()
        return "real", "real money" + (f" - the next {k} trade(s) at 1x (the proof trades)" if k > 0 else "")
    if m == "dry":
        return "dry", "dry run, no order ('python3 live_trader.py money on' = real money)"
    return "off", "off ('python3 live_trader.py money dry' or 'money on')"


def mn_trades():
    """v5.7: money mode's real trades so far (legs that held a position), oldest first"""
    return [r for r in sj_load(MJOUR) if r.get("status") in ("DONE", "CLOSED OUTSIDE")
            and str(r.get("qty") or "0") not in ("", "0")]


def n_money():
    return len(mn_trades())


def money_net():
    return sum(fnum(r.get("net_rs")) or 0.0 for r in sj_load(MJOUR))


def mn_big(c, cap):
    """v5.8 Safe TOM: growth on and the money is past money_max_legs legs of money_step each (Rs7.8 lakh) -> bigger legs"""
    if str(c.get("money_grow") or "off").strip().lower() != "on":
        return False
    bk = c.get("money_big_k", [20, 30, 40])
    if not bk or str(bk).strip().lower() == "off":        # "money_big_k": [] or "off" = no bigger legs (v5.7 sizes)
        return False
    step = max(float(c.get("money_step") or 39000), 1000.0)
    return cap >= step * max(int(c.get("money_max_legs") or 20), 1)


def mn_legs(c, cap):
    """v5.7: -> (legs today, cushion). Under money_cushion (Rs39k): 2 legs of half the money, any pick (the lab's
    cushion); from it 1 leg, and with money_grow on one more for every money_step (Rs78k = 2 ... v5.8: money_max_legs =
    20); v5.8 past that: money_big_k legs (20, 30 from Rs25 lakh, 40 from Rs35 lakh: money_big_at)"""
    if cap < float(c.get("money_cushion") or 39000):
        return 2, True
    if str(c.get("money_grow") or "off").strip().lower() != "on":
        return 1, False
    step = max(float(c.get("money_step") or 39000), 1000.0)
    top = max(int(c.get("money_max_legs") or 20), 1)
    if mn_big(c, cap):
        try:
            ks = [int(v) for v in (c.get("money_big_k") or [20, 30, 40])]
            ats = [float(v) for v in (c.get("money_big_at") or [2500000.0, 3500000.0])]
        except (TypeError, ValueError):
            ks, ats = [top], []
        k = ks[0] if ks else top
        for lim, kk in zip(ats, ks[1:]):
            if cap >= lim:
                k = kk
        return max(int(k), top), False
    return int(max(1, min(top, cap // step))), False


def mn_per_leg(c, cap, lev, k, cushion):
    """v5.7: rupees a leg: money_size (Rs1.3 lakh), never more than the money x leverage shared by the legs; v5.8 with
    bigger legs: all the money x min(leverage, money_size / money_step = 5 / 1.5) shared by the k legs"""
    size = float(c.get("money_size") or 130000)
    if cushion:
        return min(size, cap * lev) / 2
    if mn_big(c, cap):
        step = max(float(c.get("money_step") or 39000), 1000.0)
        return cap * min(lev, size / step) / max(k, 1)
    return min(size, cap * lev / max(k, 1))


def mn_tom(c):
    """v5.8 Safe TOM: the turn-of-the-month rule on? ("money_tom": "on", the default)"""
    return str(c.get("money_tom") or "off").strip().lower() == "on"


PART_TXT = {"safe": "Safe TOM", "sai60": "Sai 60", "maxp": "Max+", "shield": "Shield 3"}


def mn_sai60(c):
    """v5.8 split: rupees of the account for the Sai 60 part (money_sai60, Rs30,000; 0 or 'off' = no Sai 60 part)"""
    v = c.get("money_sai60")
    try:
        return 0.0 if v is None or str(v).strip().lower() in ("", "off", "none") else max(0.0, float(v))
    except (TypeError, ValueError):
        return 0.0


def mn_parts(c, cap, tw=""):
    """v5.8 split -> the day's parts, each dict(part, cap, k, cushion, big, minpred, risk): SAFE TOM on the money less
    the Sai 60 part (its own rules; not on a turn-of-the-month day; from Rs5,000), then SAI 60 on min(money, money_sai60)
    every trading day (forecast >= money_sai60_minpred, 0%; the stop-risk rule only for Rs1.3 lakh legs). Without the
    Sai 60 part: Safe TOM on all the money (as before)"""
    sl = min(cap, mn_sai60(c))
    rest, out = cap - sl, []
    if not tw and (rest >= 5000 or sl <= 0):
        k, cu = mn_legs(c, rest)
        big = mn_big(c, rest)
        out.append(dict(part="safe", cap=rest, k=k, cushion=cu, big=big, minpred=mn_minpred(c), risk=not cu and not big))
    if sl > 0:
        k, cu = mn_legs(c, sl)
        v = c.get("money_sai60_minpred", 0.0)
        try:
            mp = None if v is None or str(v).strip().lower() in ("", "off", "none") else float(v)
        except (TypeError, ValueError):
            mp = 0.0
        out.append(dict(part="sai60", cap=sl, k=k, cushion=cu, big=False, minpred=mp, risk=not cu))
    return out


def part_tag(S, x):
    """v5.8 split: ' [Sai 60]' / ' [Safe TOM]' on a leg's line while the day's money has a Sai 60 part (v5.9 pots:
    ' [Max+]', ' [Shield 3]' or ' [Max+ & Shield 3]')"""
    if S.get("pots_mode"):
        return pots_tag(x)
    if "sai60" not in [p.get("part") for p in (S.get("parts") or [])]:
        return ""
    return f" [{PART_TXT.get(x.get('part') or 'safe', 'Safe TOM')}]"


POTF = f"{OUT}/pots.json"                                 # v5.9 pots: each pot's money after the last money day


def mn_pots(c):
    """v5.9 pots: Max+ and Shield 3, each pot growing on its own? ("money_pots": "on"; the default "off")"""
    return str(c.get("money_pots") or "off").strip().lower() == "on"


def pots_split(c):
    """v5.9 pots: Max+'s share of the money when the pots start (money_pots_split, 50%) -> 0-1"""
    v = fnum(c.get("money_pots_split"))
    return 0.5 if v is None else min(max(v, 0.0), 100.0) / 100.0


def pots_lev(c):
    """v5.9 pots: each pot trades its money x this (money_pots_lev, 4.75; never over 5)"""
    return min(max(fnum(c.get("money_pots_lev")) or 4.75, 0.1), 5.0)


def pots_now(c, total):
    """v5.9 pots: today's money of each pot, adding up to total (the account): each keeps its share from
    data/live/pots.json (what it made or lost since the pots began), else the split -> {'maxp': Rs, 'shield': Rs}"""
    d = jread(POTF)
    a, b = fnum(d.get("maxp")), fnum(d.get("shield"))
    if a is None or b is None or a < 0 or b < 0 or a + b <= 0:
        a, b = pots_split(c), 1.0 - pots_split(c)
    t = max(float(total or 0.0), 0.0)
    return {"maxp": t * a / (a + b), "shield": t * b / (a + b)}


def pots_save(d):
    os.makedirs(OUT, exist_ok=True)
    with open(POTF + ".tmp", "w") as fh:
        json.dump(d, fh, indent=1)
    os.replace(POTF + ".tmp", POTF)


def pots_tag(x):
    """v5.9 pots: ' [Max+]', ' [Shield 3]' or ' [Max+ & Shield 3]' - the pots in a leg"""
    ps = x.get("pots") or {}
    nm = [PART_TXT[p] for p in ("maxp", "shield") if (fnum(ps.get(p)) or 0) > 0]
    return f" [{' & '.join(nm or [PART_TXT.get(x.get('part'), 'Max+')])}]"


def pots_settle(ds, S, traded):
    """v5.9 pots: each pot's result today (a shared leg's result split by the pots' sizes in it) and the pots' money
    after it -> data/live/pots.json (once a day; not on a day of 'money pots reset') -> (today, new)"""
    got = {"maxp": 0.0, "shield": 0.0}
    for x in traded:
        ps = {p: float(v) for p, v in (x.get("pots") or {}).items() if p in got and (fnum(v) or 0) > 0}
        if not ps:
            ps = {x.get("part") if x.get("part") in got else "maxp": 1.0}
        for p, v in ps.items():
            got[p] += float(x.get("net") or 0) * v / sum(ps.values())
    d, p0 = jread(POTF), S.get("pots") or {}
    new = {p: round(max(float(p0.get(p) or 0.0) + got[p], 0.0), 2) for p in got}
    if d.get("done") != ds:
        pots_save(dict(new, done=ds, start=d.get("start") or ds,
                       hist=(d.get("hist") or [])[-59:] + [[ds, round(got["maxp"], 2), round(got["shield"], 2)]]))
    return got, new


def shield_facts(ds):
    """v5.9 pots: the paper bot's 9:06 rows (data/openpaper/morning_<date>_early.csv.gz, read by money_paper.py first)
    -> dict(nifty_prev, mkt_gap, cpos={stock: where it closed in yesterday's range, 0-1}) or None"""
    rows = None
    for i in range(3):
        try:
            with gzip.open(f"{OPX}/morning_{ds}_early.csv.gz", "rt", newline="") as fh:
                rows = list(csv.DictReader(fh))
            break
        except FileNotFoundError:
            return None
        except Exception as e:
            log(f"  the paper bot's 9:06 rows: {type(e).__name__}: {str(e)[:80]}" + (" - once more" if i < 2 else ""))
            nap(0.5)
    if not rows:
        return None
    F = dict(nifty_prev=fnum(rows[0].get("nifty_prev")), mkt_gap=fnum(rows[0].get("mkt_gap")), cpos={})
    for r in rows:
        v = fnum(r.get("prev_cpos"))
        if str(r.get("sym") or "").strip() and v is not None:
            F["cpos"][str(r["sym"]).strip()] = v
    return F


def shield_off(c, F, tw):
    """v5.9 pots: '' if the Shield 3 pot trades today, else why not: the turn of the month, no 9:06 rows, the day after
    the Nifty rose more than money_shield_nifty (0.302%), a broad gap-up morning (the middle gap of the stocks over
    money_shield_mktgap, 0.381%); 'off' = no such rule"""
    if tw:
        return f"turn of the month ({tw})"
    if F is None:
        return "no 9:06 rows from the paper bot"
    n, g = F.get("nifty_prev"), F.get("mkt_gap")
    tn, tgap = fnum(c.get("money_shield_nifty")), fnum(c.get("money_shield_mktgap"))
    if n is not None and tn is not None and n > tn:
        return f"the Nifty rose {n:.2f}% yesterday (over {tn:g}%)"
    if g is not None and tgap is not None and g > tgap:
        return f"a broad gap-up morning (the middle gap {g:+.2f}%, over {tgap:g}%)"
    return ""


def pot_plan(c, part, cap, proof):
    """v5.9 pots: one pot's plan today -> dict(part, cap, k, E, minpred, risk, big, cushion): the proof trades 2 legs of
    half the pot (1x); else E = the pot x money_pots_lev (4.75): under 2 x money_size (Rs2.6 lakh) 2 legs of E/2, any
    stop-risk; under money_max_legs x money_size (Rs26 lakh) one leg per money_size (stop-risk <= money_risk_max); then
    money_big_k legs (20, 30 from a Rs25 lakh pot, 40 from Rs35 lakh: money_big_at) by weights. Under Rs2,000: none"""
    size = max(fnum(c.get("money_size")) or 130000.0, 1000.0)
    top = max(int(fnum(c.get("money_max_legs")) or 20), 1)
    mp = c.get("money_maxp_minpred" if part == "maxp" else "money_shield_minpred")
    mp = None if str(mp).strip().lower() in ("off", "none") else fnum(mp)
    P = dict(part=part, cap=cap, k=0, E=0.0, minpred=mp, risk=False, big=False, cushion=False)
    if cap < 2000:
        return P
    ml = mn_min_leg(c)                                    # v6.0: legs of at least money_min_leg (else 1 leg; none below)
    if proof:
        return dict(P, k=2 if cap >= 2 * ml else 1 if cap >= ml else 0, E=cap)
    E = cap * pots_lev(c)
    if E < 2 * size:
        return dict(P, k=2 if E >= 2 * ml else 1 if E >= ml else 0, E=E)
    if E < top * size:
        return dict(P, k=int(E // size), E=E, risk=True)
    try:
        ks = [int(v) for v in (c.get("money_big_k") or [20, 30, 40])]
        ats = [float(v) for v in (c.get("money_big_at") or [2500000.0, 3500000.0])]
    except (TypeError, ValueError):
        ks, ats = [top], []
    k = ks[0] if ks else top
    for lim, kk in zip(ats, ks[1:]):
        if cap >= lim:
            k = kk
    return dict(P, k=max(int(k), 1), E=E, big=True)


def pot_sizes(P, picks):
    """v5.9 pots: rupees for each of the pot's picks (best first): E/k each; bigger legs by weights - Max+ by the
    forecast ((forecast + 0.1)^1.5), Shield 3 by its order (x2 / x1 / x0.75 / x0.5) - each at most 2E/k (Max+: what
    is over goes to the others)"""
    n, k, E = len(picks), max(int(P["k"]), 1), float(P["E"])
    if not n or not P.get("big"):
        return [E / k] * n
    cap1 = 2 * E / k
    if P["part"] == "maxp":
        w = [max((fnum(x.get("pred")) or 0.0) + 0.1, 0.0) ** 1.5 for x in picks]
        if sum(w) <= 0:
            return [min(E / n, cap1)] * n
        sz = [v / sum(w) * E for v in w]
        for _ in range(4):
            over = sum(max(v - cap1, 0.0) for v in sz)
            sz = [min(v, cap1) for v in sz]
            room = [i for i, v in enumerate(sz) if v < cap1]
            if over <= 0 or not room or sum(w[i] for i in room) <= 0:
                break
            wr = sum(w[i] for i in room)
            for i in room:
                sz[i] += over * w[i] / wr
        return [min(v, cap1) for v in sz]
    q = k // 4
    w = ([2.0] * q + [1.0] * q + [0.75] * q + [0.5] * (k - 3 * q))[:n]
    return [min(v / sum(w) * E, cap1) for v in w]


def pots_size(c, parts, ok, mp):
    """v5.9 pots: each leg -> x['pots'] = {pot: Rs}, x['size_rs'] (their sum, at most max_position), x['part'] (the pot
    with the most in it), x['base1x'] (its pots at 1x)"""
    for x in ok:
        x.update(pots={}, base1x=0.0)
    for P in parts:
        for x, r in zip(P["ok"], pot_sizes(P, P["ok"])):
            x["pots"][P["part"]] = r
            x["base1x"] += P["cap"] / max(len(P["ok"]), 1)
        P["per"] = P["E"] / max(P["k"], 1)
    for x in ok:
        tot = sum(x["pots"].values())
        if 0 < mp < tot:
            x["pots"] = {p: v * mp / tot for p, v in x["pots"].items()}
            log(f"  {x['sym']}: Rs{tot:,.0f} capped at max_position Rs{mp:,.0f}")
        x["size_rs"] = sum(x["pots"].values())
        x["part"] = max(x["pots"], key=lambda p: x["pots"][p]) if x["pots"] else "maxp"


def pots_plan_txt(c, cash, tw, real=True):
    """v5.9 pots: the 9:01 line's plan - each pot's money and legs (Shield 3 checks the market at 9:06); v6.0: an empty
    Max+ pot with the split at 0 is left out (Shield 3 only), and a dry run sizes as the plan (no proof trades)"""
    pr = real and n_money() < int(c.get("money_proof_trades") or 0)
    PV, txt = pots_now(c, base_money(c, cash)), []
    for part in ("maxp", "shield"):
        if part == "maxp" and PV[part] <= 0 and pots_split(c) <= 0:
            continue
        P = pot_plan(c, part, PV[part], pr)
        t = f"{PART_TXT[part]} pot {inr(PV[part])}: "
        if P["k"] <= 0:
            t += "no trade (under Rs2,000)" if PV[part] < 2000 else "no trade (under the smallest leg)"
        elif part == "shield" and tw:
            t += "no trade today (turn of the month)"
        else:
            t += (f"{P['k']} sell{'s' if P['k'] > 1 else ''} of about {inr(P['E'] / P['k'])}" +
                  (" (if the 9:06 market check allows)" if part == "shield" else ""))
        txt.append(t)
    return " + ".join(txt) + (" - at 9:15, 1x (proof trades)" if pr else f" - at 9:15, {pots_lev(c):g}x")


def pots_status(c):
    """v5.9 pots: the status line"""
    d = jread(POTF)
    a, b = fnum(d.get("maxp")), fnum(d.get("shield"))
    if a is not None and b is not None and a + b > 0:
        t = (f"Max+ Rs{a:,.0f} ({a / (a + b) * 100:.0f}%), Shield 3 Rs{b:,.0f} ({b / (a + b) * 100:.0f}%) after "
             f"{d.get('done')}")
    else:
        t = f"they start at the next money day: {pots_split(c) * 100:g}% Max+, {100 - pots_split(c) * 100:g}% Shield 3"
    return (f"    Pots (v5.9): ON - {t} | each pot trades its money x {pots_lev(c):g} (1x for the proof trades)\n"
            f"    Max+: every trading day, forecast {c.get('money_maxp_minpred')}% or more | Shield 3: forecast "
            f"{c.get('money_shield_minpred')}% or more; sits out the turn of the month, the day after the Nifty rose over "
            f"{c.get('money_shield_nifty')}% and gap-up mornings over {c.get('money_shield_mktgap')}%; passes over stocks "
            f"that closed over {c.get('money_shield_cpos')} of yesterday's range | the Sai 60 part is not used")


def mn_practice(c, cash, mode):
    """v5.9: practice money (money_dry_cash, Rs30,000) for a money-mode DRY RUN when the account is empty (under
    Rs1,000) - a dry run never places an order -> the rupees to practise with, or 0 (real money, money in the account,
    or money_dry_cash 0 / 'off')"""
    v = c.get("money_dry_cash")
    pc = 0.0 if str(v).strip().lower() in ("off", "none", "") else max(fnum(v) or 0.0, 0.0)
    return pc if mode == "dry" and cash < 1000 and pc >= 1000 else 0.0


def mn_lossp(c):
    """v5.9: the brake's loss limit in % of the account (pots mode: money_pots_warn_loss_pct, 30)"""
    return float(c.get("money_pots_warn_loss_pct") or 30) if mn_pots(c) else float(c.get("money_warn_loss_pct") or 20)


def tom_day(ds):
    """v5.8 Safe TOM: '' or why ds is a turn-of-the-month day - the last trading day of its month or one of the first 3
    (trading days = weekdays not in HOLIDAYS)"""
    d = datetime.strptime(ds, "%Y-%m-%d").date()
    first = d.replace(day=1)
    nxt = (first + timedelta(days=32)).replace(day=1)
    td = [first + timedelta(days=i) for i in range((nxt - first).days)]
    td = [x for x in td if x.weekday() < 5 and f"{x:%Y-%m-%d}" not in HOLIDAYS]
    if d in td[:3]:
        return f"the {('1st', '2nd', '3rd')[td.index(d)]} trading day of the month"
    if td and d == td[-1]:
        return "the last trading day of the month"
    return ""


def aquote_many(B, toks):
    """v5.8: Angel One FULL quotes of many stocks in one call (50 a call) -> {token: dict(open, uc, lc)}"""
    out, toks = {}, [str(t) for t in toks if t]
    for i in range(0, len(toks), 50):
        try:
            r = B.call("getMarketData", "FULL", {"NSE": toks[i:i + 50]}) or {}
        except Exception as e:
            log(f"  Angel One quotes ({len(toks[i:i + 50])} stocks): {type(e).__name__}: {str(e)[:80]} - one by one")
            continue
        for f in (r.get("data") or {}).get("fetched") or []:
            t = str(f.get("symbolToken") or f.get("symboltoken") or "")
            if t:
                out[t] = dict(open=fnum(f.get("open")) or 0.0, uc=fnum(f.get("upperCircuit")) or 0.0,
                              lc=fnum(f.get("lowerCircuit")) or 0.0)
    return out


def mn_exit_at(c):
    """v5.7: money mode's time to close everything (v5.8: "14:00"; 9:20-15:10) -> [hour, minute]"""
    try:
        h, m = (int(v) for v in str(c.get("money_exit") or "14:00").split(":"))
        if (9, 20) <= (h, m) <= (15, 10):
            return [h, m]
    except Exception:
        pass
    return [14, 0]


def mn_smart(c):
    """v5.8: smart sizes on? ("money_smart": "on", the default)"""
    return str(c.get("money_smart") or "off").strip().lower() == "on"


def mn_minpred(c):
    """v5.8: the lowest forecast (%) a pick needs while smart sizes are on (money_min_pred, 0); None = no such rule"""
    v = c.get("money_min_pred")
    if not mn_smart(c) or v is None or str(v).strip().lower() in ("", "off", "none"):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def mn_weights(n, k, smart=True):
    """v5.8: each of the day's n legs as a share of n even legs (the shares add up to n: never more money in all), by
    the AI's order among the k legs planned: the best quarter x2, the next x1, then x0.75 and x0.5 (the master20 lab's
    weights); no share above 2"""
    if not smart or n <= 1:
        return [1.0] * n
    k = max(int(k), n)
    w = [2.0 if i < k / 4 else 1.0 if i < k / 2 else 0.75 if i < 3 * k / 4 else 0.5 for i in range(n)]
    s = [v * n / sum(w) for v in w]
    for _ in range(n):                                    # a share over 2: cut to 2, the rest spread over the others
        over = [i for i, v in enumerate(s) if v > 2.0 + 1e-9]
        room = [i for i, v in enumerate(s) if v < 2.0 - 1e-9]
        if not over or not room:
            break
        extra = sum(s[i] - 2.0 for i in over)
        tot = sum(s[i] for i in room)
        for i in over:
            s[i] = 2.0
        for i in room:
            s[i] += extra * s[i] / tot
    return s


def money_picks(ds, c):
    """v5.7: the money AI's 9:06 list (money_paper.py morning -> data/money/picks_<date>.json "list", best first; shorts)
    -> candidates (may be empty), or None if the file is not there yet"""
    d = jread(f"{MPICKS}/picks_{ds}.json")
    if d.get("date") != ds:
        return None
    out = []
    for x in d.get("list") or []:
        if not isinstance(x, dict) or not x.get("sym"):
            continue
        out.append(dict(sym=str(x["sym"]), side=-1, px=fnum(x.get("px906")) or 0.0, gap=fnum(x.get("gap906")) or 0.0,
                        uc=0.0, lc=0.0, risk=fnum(x.get("risk")), pred=fnum(x.get("pred")), rank=x.get("rank")))
    return out


def mn_note(ds):
    return str(jread(f"{MPICKS}/picks_{ds}.json").get("note") or "")[:120]


def mn_plan(c, cash, mm):
    """v5.7: money mode's line in the 9:01 message (v5.8: the turn-of-the-month days say so)"""
    tw = tom_day(f"{now():%Y-%m-%d}") if mn_tom(c) else ""
    head = "Money AI: REAL money" if mm[0] == "real" else "Money AI: practice only (no real orders)"
    if mn_practice(c, cash, mm[0]):                      # v5.9: an empty account practises with practice money
        cash = mn_practice(c, cash, mm[0])
        head += f", practice money {inr(cash)}"
    if mn_pots(c):                                       # v5.9 pots
        return head + " - " + pots_plan_txt(c, cash, tw, mm[0] == "real")
    parts = mn_parts(c, base_money(c, cash), tw)         # v5.8 split
    if not parts:
        return head + (f" - no trade today: turn of the month ({tw})" if tw else " - no money for a trade")
    pr = n_money() < int(c.get("money_proof_trades") or 0)
    lev = min(float(c["leverage"]), 1.0) if pr else float(c["leverage"])
    txt = [f"{P['k']} sell{'s' if P['k'] > 1 else ''} of about {inr(mn_per_leg(c, P['cap'], lev, P['k'], P['cushion']))}"
           for P in parts]
    if len(parts) > 1:
        body = f"Safe TOM {txt[0]} + Sai 60 {txt[1]}"
    elif parts[0]["part"] == "safe":
        body = txt[0]
    else:
        body = (f"turn of the month ({tw}): only Sai 60 - " if tw else
                f"only Sai 60 (Safe TOM gets the money above Rs{mn_sai60(c):,.0f}) - ") + txt[0]
    return (head + f" - {body} at 9:15" + (" (1x, proof trades)" if pr else "") +
            (" - smart sizes: the best pick gets more" if mn_smart(c) and any(P["big"] and P["k"] > 1 for P in parts)
             else ""))


def mn_warn(ds, acct=None):
    """v5.7, the warning rule: of the last money_warn_n (20) trades since money mode was switched on, money_warn_wins
    (10) or fewer made money, or together they made less than -money_warn_loss (Rs10,000) -> money mode goes back to a
    dry run (no real orders from the next day) with an alert. -> True if it fired"""
    c = cfg()
    n = int(c.get("money_warn_n") or 0)
    if n <= 0 or str(c.get("money", "off")).strip().lower() not in ("on", "real"):
        return False
    T = mn_trades()[int(c.get("money_on_n") or 0):]
    rv = mn_review(c, T)                                 # v6.0: the review lines (15 / 30 / 60 real trades)
    if rv:
        cfg_set(money="dry")
        say(f"LIVE ALERT {ds}: MONEY REVIEW - {rv} - money mode is back to a DRY RUN (practice), no real orders from the "
            f"next trading day. Check it with me; 'python3 live_trader.py money on' trades real money again.",
            short=lambda: f"{EM['stop']} Money REVIEW: {rv}.\nReal trading paused (practice only from tomorrow). Send me "
                          f"this message.")
        return True
    if len(T) < n:
        return False
    days = int(float(c.get("money_warn_days") or 0))
    if days > 0:                                         # v5.8 brake: by trading days, sized to the account
        dl = sorted({str(r.get("date") or "") for r in T})
        if len(dl) < days:
            return False
        keep = set(dl[-days:])
        nets = [fnum(r.get("net_rs")) or 0.0 for r in T if str(r.get("date") or "") in keep]
        wins, tot = sum(1 for v in nets if v > 0), sum(nets)
        before = sum(fnum(r.get("net_rs")) or 0.0 for r in T if str(r.get("date") or "") in keep and str(r.get("date")) != ds)
        a0 = max(float(acct or 0.0) - before, 0.0)       # the account when the window began (today's morning money less
        wp = float(c.get("money_warn_wins_pct") or 45)   # the window's earlier days)
        lp = mn_lossp(c)                                 # v5.9 pots: 30%
        lim = lp / 100 * a0
        if wins * 100 > wp * len(nets) and (a0 <= 0 or tot >= -lim):
            return False
        cfg_set(money="dry")
        say(f"LIVE ALERT {ds}: MONEY WARNING - the last {days} trading days: {wins} of {len(nets)} trades made money, "
            f"Rs{tot:+,.0f} in all (the rule: more than {wp:g}% winners and not below -{lp:g}% of the account"
            + (f", -Rs{lim:,.0f}" if a0 > 0 else "") + ") - money mode is back to a DRY RUN, no real orders from the next "
            f"trading day. Check it with me; 'python3 live_trader.py money on' trades real money again.",
            short=lambda: f"{EM['stop']} Money WARNING: the last {days} trading days - {wins} of {len(nets)} trades won, "
                          f"{inr(tot, sign=True)} in all.\nReal trading paused (practice only from tomorrow). Send me this "
                          f"message.")
        return True
    last = T[-n:]
    wins = sum(1 for r in last if (fnum(r.get("net_rs")) or 0.0) > 0)
    tot = sum(fnum(r.get("net_rs")) or 0.0 for r in last)
    w, lim = int(c.get("money_warn_wins") or 10), float(c.get("money_warn_loss") or 10000)
    if wins > w and tot >= -lim:
        return False
    cfg_set(money="dry")
    say(f"LIVE ALERT {ds}: MONEY WARNING - the last {n} trades: {wins} made money, Rs{tot:+,.0f} in all (the rule: more "
        f"than {w} winners and not below -Rs{lim:,.0f}) - money mode is back to a DRY RUN, no real orders from the next "
        f"trading day. Check it with me; 'python3 live_trader.py money on' trades real money again.",
        short=lambda: f"{EM['stop']} Money WARNING: the last {n} trades - {wins} won, {inr(tot, sign=True)} in all.\n"
                      f"Real trading paused (practice only from tomorrow). Send me this message.")
    return True


def mn_swap_ok(S, x, p):
    """v5.7: swap the stop order for the target order now? (the price money_swap_pct in profit, swaps left today)"""
    if not S.get("swap") or x.get("noswap") or int(x.get("swaps") or 0) >= int(S.get("max_swaps") or 6):
        return False
    a = float(x.get("entry_avg") or 0)
    return a > 0 and x["side"] * (p - a) / a * 100 >= float(S.get("swap_pct") or 1)


def mn_to_target(B, ds, S, x, inst, kite, p):
    """v5.7: the price is money_swap_pct in profit -> the stop-loss order is cancelled and the target order (a LIMIT at
    the target) goes to the exchange in its place: Angel One takes one exit order at a time (a second one would need
    the margin again). A stop order that is not confirmed cancelled stays (never two exit orders); a target order that
    Angel One does not take -> the stop-loss order goes back at once and the bot closes at the target itself"""
    sym, tok, side = x["sym"], x["tok"], x["side"]
    x["swaps"] = int(x.get("swaps") or 0) + 1
    st_save(ds, S)
    o = B.kill(x["sl_oid"], "STOPLOSS")
    s = B.st(o)
    n0, a0 = filled(o)
    if s == "complete":
        return st_leg_done(B, ds, S, x, "stop-loss order filled", a0, n0)
    if s not in ("cancelled", "rejected"):
        x["noswap"] = f"the stop order is '{s or 'not shown'}' after a cancel"
        st_save(ds, S)
        return log(f"  {sym}: the stop order could not be cancelled ('{s or 'not shown'}') - it stays; the bot closes at "
                   f"the target price itself")
    if n0:                                                # part of the stop filled before the cancel (rare)
        x.update(out_n=int(x.get("out_n") or 0) + n0, out_v=float(x.get("out_v") or 0) + n0 * a0, qty=int(x["qty"]) - n0)
    x.pop("sl_oid", None)
    x["phase"] = "entered"
    st_save(ds, S)
    if int(x["qty"]) <= 0:
        return st_leg_done(B, ds, S, x, "stop-loss order filled", 0.0, 0)
    tgt = float(x["target"])
    lim = rt(tgt, tick_of(inst, sym, tgt), "up" if side < 0 else "down")
    oid, why = B.place(ticket(sym, tok, "BUY" if side < 0 else "SELL", int(x["qty"]), lim))
    o = B.wait(oid, ("open", "complete"), 10) if oid else None
    s = B.st(o)
    if oid and (s in ("open", "complete") or o is None):
        x.update(tg_oid=oid, tg_px=lim, phase="target")
        st_save(ds, S)
        sj_save(dict(leg_row(ds, S, x), status="OPEN", notes=f"target order {oid} at {lim:.2f}"))
        if s == "complete":
            n, avg = filled(o)
            return st_leg_done(B, ds, S, x, "target", avg, n)
        a = float(x.get("entry_avg") or 0)
        return log(f"  {sym}: {side * (p - a) / a * 100:.2f}% in profit - the stop order is out, the target order {oid} "
                   f"({'BUY' if side < 0 else 'SELL'} {x['qty']} at {lim:.2f}) waits at the exchange")
    if oid and s not in DONE:                             # neither working nor final: cancel it before the stop goes back
        o = B.kill(oid, "NORMAL") or o
        s = B.st(o)
        if s == "complete":
            x.update(tg_oid=oid, tg_px=lim)
            n, avg = filled(o)
            return st_leg_done(B, ds, S, x, "target", avg, n)
        if s not in DONE:
            x.update(tg_oid=oid, tg_px=lim, phase="target")
            st_save(ds, S)
            return say(f"LIVE ALERT {sym}: the target order {oid} is '{s or 'not shown'}' and could not be cancelled - "
                       f"the bot watches the price and closes at once if it passes the stop; check the Angel One app")
    x["noswap"] = f"target order not taken: {str(why or (o or {}).get('text') or s)[:120]}"
    st_save(ds, S)
    res, o2 = st_place_stop(B, ds, S, x, inst, then="closing the leg")
    if res == "filled":
        k, a = filled(o2)
        return st_leg_done(B, ds, S, x, "stop-loss order filled", a, k)
    if res != "ok":
        return st_exit_leg(B, ds, S, x, inst, kite, "no stop order")
    say(f"LIVE MONEY {sym}: Angel One did not take the target order ({x['noswap']}) - the stop-loss order is back; the "
        f"bot closes at the target price itself today",
        short=f"{EM['warn']} {sym}: target order refused - the stop-loss is back, the bot closes at the target itself")


def mn_to_stop(B, ds, S, x, inst, kite, why, o=None):
    """v5.7: the target order out (what it bought is counted), the stop-loss order back for the rest"""
    sym = x["sym"]
    if B.st(o) not in DONE:
        o = B.kill(x["tg_oid"], "NORMAL") or o
    s = B.st(o)
    n, avg = filled(o)
    if s == "complete":
        return st_leg_done(B, ds, S, x, "target", avg, n)
    if s not in DONE:
        if not x.get("tg_alert"):
            x["tg_alert"] = True
            st_save(ds, S)
            say(f"LIVE ALERT {sym}: the target order {x['tg_oid']} could not be cancelled ('{s or 'not shown'}') - no "
                f"stop-loss order can go in beside it; the bot watches the price and closes at once if it passes the "
                f"stop - check the Angel One app")
        return None
    if n:                                                 # the target order bought part of the shares
        x.update(out_n=int(x.get("out_n") or 0) + n, out_v=float(x.get("out_v") or 0) + n * avg, qty=int(x["qty"]) - n)
    x.pop("tg_oid", None)
    x.pop("tg_px", None)
    x["phase"] = "entered"
    st_save(ds, S)
    if int(x["qty"]) <= 0:
        return st_leg_done(B, ds, S, x, "target", avg, 0)
    res, o2 = st_place_stop(B, ds, S, x, inst, then="closing the leg")
    if res == "filled":
        k, a = filled(o2)
        return st_leg_done(B, ds, S, x, "stop-loss order filled", a, k)
    if res != "ok":
        return st_exit_leg(B, ds, S, x, inst, kite, "no stop order")
    log(f"  {sym}: {why} - the target order is out" + (f" ({n} shares bought at {avg:.2f})" if n else "") +
        f", the stop-loss order {x.get('sl_oid')} is back at {float(x.get('sl_trigger') or 0):.2f}")


def mn_target_step(B, ds, S, x, inst, kite, p, book):
    """v5.7: a leg whose exit order at the exchange is the resting target order: filled -> done; gone -> the stop order
    back; the price at or past the stop -> closed at once (no stop order is at the exchange now); the price back at the
    entry -> the stop order back"""
    o = book.get(str(x.get("tg_oid"))) if book is not None else None
    s = B.st(o)
    if s == "complete":
        n, avg = filled(o)
        return st_leg_done(B, ds, S, x, "target", avg, n)
    if s in ("cancelled", "rejected"):
        return mn_to_stop(B, ds, S, x, inst, kite, f"the target order is {s} ({(o or {}).get('text', '')})", o)
    a = float(x.get("entry_avg") or 0)
    trig = fnum(x.get("sl_trigger")) or fnum(x.get("stop"))
    if p <= 0 or a <= 0:
        return None
    if trig and x["side"] * (trig - p) >= 0:
        return st_exit_leg(B, ds, S, x, inst, kite, "price passed the stop (bot backstop)")
    if x["side"] * (p - a) <= 0:
        return mn_to_stop(B, ds, S, x, inst, kite, "the price is back at the entry")
    return None


def mn_after_settle(B, ds, S, inst, kite):
    """v5.7, 9:15:02: settle every money leg, protect what filled, then watch -> 'traded' / 'unsure' / ''"""
    for x in S["legs"]:                                   # each leg settled and protected at once
        if x.get("phase") == "ordering":
            st_settle_leg(B, ds, S, x)
        if x.get("phase") == "entered" and not x.get("sl_oid"):
            sweep(B, x["sym"])                            # never two stop orders (a stop sent just before a crash)
            st_protect(B, ds, S, x, inst, kite, int(x["qty"]), float(x["entry_avg"]))
    if S.get("dual"):                                     # v6.0: each target order beside its stop (all stops first)
        for x in S["legs"]:
            if x.get("phase") == "protected" and x.get("sl_oid") and not x.get("tg_oid") and not x.get("tg_bot"):
                try:
                    mn_add_target(B, ds, S, x, inst, kite)
                except Exception as e:
                    log(f"  {x['sym']}: the target order was not placed ({type(e).__name__}: {str(e)[:80]}) - tried "
                        f"again in the watch")
    got = [x for x in S["legs"] if x.get("entry_avg")]
    try:                                                  # v6.0: each fill vs the 9:15 open (the signal log)
        QO = aquote_many(B, [x["tok"] for x in got]) if got else {}
        for x in got:
            x["open915"] = (QO.get(str(x["tok"])) or {}).get("open") or 0.0
    except Exception:
        pass
    S["phase"] = "open"
    st_save(ds, S)
    live_legs = [x for x in S["legs"] if x.get("phase") in ("entered", "protected")]
    nof = [x for x in S["legs"] if x.get("phase") == "none" and x.get("note") == "not filled in the auction"]
    uns = [x for x in S["legs"] if x.get("phase") == "unsure"]
    eh, em = S.get("exit_at") or (14, 0)
    if got:
        say(f"LIVE MONEY {ds}: " + "; ".join(
            f"{SIDE_TXT[x['side']]} {x['qty']} {x['sym']} at {float(x['entry_avg']):.2f} - stop-loss order "
            + (f"{float(x['sl_trigger']):.2f}" if x.get("sl_trigger") else "none") +
            f", target {float(x.get('tg_px') or x['target']):.2f}"
            for x in live_legs) + (f" | not filled: {', '.join(x['sym'] for x in nof)}" if nof else "") +
            (f" | NOT CONFIRMED: {', '.join(x['sym'] for x in uns)}" if uns else "") +
            (f" | stop {float(S.get('sp') or 5):g}% and target {float(S.get('tp') or 3):g}% both at the exchange (the "
             f"first to fill cancels the other)" if S.get("dual") else
             f" | stop {float(S.get('sp') or 5):g}% at the exchange; at {float(S.get('swap_pct') or 1):g}% profit it is "
             f"swapped for a target order at {float(S.get('tp') or 3):g}% (and back when the price returns to the entry)")
            + (f"; day stop -{float(S.get('daystop_pct') or 0):g}% (Rs{float(S.get('daystop_rs') or 0):,.0f})"
               if float(S.get("daystop_rs") or 0) > 0 else "") + f"; out by {eh}:{em:02d}",
            short=lambda: "\n".join(["Money trades open:"] + [
                f"{'SOLD' if x['side'] < 0 else 'BOUGHT'} {x['sym']} - {x['qty']} at {float(x['entry_avg']):.2f} (stop-loss "
                + (f"{float(x['sl_trigger']):.2f}" if x.get("sl_trigger") else "NONE") +
                f", target {float(x.get('tg_px') or x['target']):.2f})"
                + part_tag(S, x) for x in live_legs] + [f"{EM['no']} {x['sym']} not filled" for x in nof] +
                [f"{EM['warn']} {x['sym']} not confirmed - check the Angel One app" for x in uns] +
                (["Stop-loss and target both wait at the exchange"] if S.get("dual") else []) +
                [f"Out by {eh}:{em:02d}"]))
        mn_watch(B, ds, S, inst, kite)
        return "traded"
    if uns:
        say(f"LIVE ALERT {ds}: money order(s) {', '.join(x['sym'] + ' ' + str(x.get('oid')) for x in uns)} could not be "
            f"confirmed cancelled and there is no position - the bot keeps checking (a fill gets its stop-loss order "
            f"within 30 seconds). Look in the Angel One app and cancel them if they are still open.")
        mn_watch(B, ds, S, inst, kite)
        return "unsure"
    mn_end(B, ds, S)
    say(f"LIVE MONEY {ds}: nothing filled in the opening auction (" + ", ".join(x["sym"] for x in nof) +
        ") - the orders are cancelled", short="Money: no order filled at 9:15 - no trade today.")
    return ""


def mn_end(B, ds, S):
    """v5.7: all money legs are over: the day's summary (once), then the warning rule"""
    if S.get("phase") == "closed":
        return
    legs = S.get("legs") or []
    traded = [x for x in legs if x.get("entry_avg") and x.get("phase") == "closed"]
    net = sum(float(x.get("net") or 0) for x in traded)
    S["phase"] = "closed"
    st_save(ds, S)
    slog(dict(_kind="money", date=ds, mode="real", legs=" ".join(f"{SIDE_TXT[x['side']]}:{x['sym']}:{x.get('phase')}"
                                                                for x in legs), filled=len(traded), net_rs=f"{net:.0f}",
              notes=(S.get("note", "") + (f" day stop {S['daystop_hit']}" if S.get("daystop_hit") else "")).strip()))
    track_save(ds, "real", [track_row(ds, S, x, "real") for x in legs] + [skip_row(ds, "real", t) for t in
                                                                           S.get("skipped") or []])   # v6.0
    pp = {}                                              # v5.8 split: each part's money today
    for x in traded:
        pp[x.get("part") or "safe"] = pp.get(x.get("part") or "safe", 0.0) + float(x.get("net") or 0)
    ptxt = (" | ".join(f"{PART_TXT.get(p, p)} {inr(v, sign=True)}" for p, v in sorted(pp.items(), key=lambda z: z[0] != "safe"))
            if "sai60" in [p.get("part") for p in (S.get("parts") or [])] else "")
    if S.get("pots_mode"):                               # v5.9 pots: each pot's share of the day, then each pot's money
        try:
            got, new = pots_settle(ds, S, traded)
            ptxt = (f"Max+ {inr(got['maxp'], sign=True)}, Shield 3 {inr(got['shield'], sign=True)} - pots now Max+ "
                    f"{inr(new['maxp'])}, Shield 3 {inr(new['shield'])}")
            if new["maxp"] <= 0 and got["maxp"] == 0:     # v6.0: Shield 3 only
                ptxt = f"the Shield 3 pot now {inr(new['shield'])}"
        except Exception as e:
            ptxt = ""
            log(f"  (the pots were not updated: {type(e).__name__}: {str(e)[:80]})")
    if traded:
        say(f"LIVE MONEY {ds}: day done - Rs{net:+,.0f} after charges (" + ", ".join(
            f"{x['sym']} Rs{float(x.get('net') or 0):+,.0f}" + part_tag(S, x) for x in traded) + ")"
            + (f" | {ptxt}" if ptxt else "") + (f" | DAY STOP at {S['daystop_hit']}" if S.get("daystop_hit") else "")
            + f" | all money trades so far Rs{money_net():+,.0f} ({n_money()} trades)",
            short=lambda: f"{EM['sum']} Money today: {pnl(net)}" + (f" ({ptxt})" if ptxt else "") + "\n" + " | ".join(
                f"{x['sym']} {inr(float(x.get('net') or 0), sign=True)}" for x in traded) +
            (f"\nDay loss limit hit at {S['daystop_hit']}" if S.get("daystop_hit") else "") +
            f"\nAll money trades so far: {inr(money_net(), sign=True)}")
    try:
        mn_warn(ds, float(S.get("account") or 0.0) or None)
    except Exception as e:
        log(f"  (the warning rule was not checked: {type(e).__name__}: {str(e)[:80]})")


def money_run(B, ds, c, cash, inst, kite, mm):
    """v5.7, 9:06: the money legs (shorts from the money AI's list) as LIMIT orders in the pre-open (real money, or a
    dry run that places nothing) -> 'traded' / 'unsure' / ''. Steady's order machinery: a pick that fails a check or
    that Angel One will not take is replaced by the next one of the list (refused ones are remembered for
    steady_block_days); the limit is money_limit_pct (5%) under the 9:06 price; all the orders together stay within 95%
    of the cash (Angel One's margin check); a money rejection is tried once more, smaller"""
    mode, why = mm
    if mode == "off":
        return ""
    real = mode == "real"
    pcash = mn_practice(c, cash, mode)                   # v5.9: an empty account practises with practice money
    if pcash:
        log(f"  practice money: the account has Rs{cash:,.0f} - this dry run is sized as if it had Rs{pcash:,.0f}")
        cash = pcash
    head = f"LIVE MONEY {ds}" if real else (f"MONEY DRY RUN {ds} (no order" +
                                            (f", practice money Rs{pcash:,.0f})" if pcash else ")"))
    rec = dict(date=ds, mode=mode, _kind="money")

    def none(note, key=None):
        rec["notes"] = note
        slog(rec)
        if key and key in morning_sent(ds):              # v6.0: the 9:00 message already said there is no trade today
            log(f"{head}: {note} (the 9:00 message already said there is no trade today)")
            return ""
        say(f"{head}: {note}",
            short=lambda: (lambda t: f"Money: no trade today - {t}" if real else
                           f"{EM['prac']} Money practice: no trade today - {t}")(
                note.replace("no 9:06 picks by 9:06:40 - ", "no picks at 9:06: ")))
        return ""

    tw = tom_day(ds) if mn_tom(c) else ""                 # v5.8 Safe TOM: the turn-of-the-month days
    if tw and mn_sai60(c) <= 0 and not mn_pots(c):        # v5.8 split: else only the Sai 60 part trades (v5.9: Max+)
        return none(f"turn of the month ({tw}) - money mode does not trade on these days", key="final")
    if tw and mn_pots(c) and pots_now(c, base_money(c, cash))["maxp"] <= 0:     # v6.0: Shield 3 only
        return none(f"turn of the month ({tw}) - Shield 3 does not trade on these days", key="final")
    sk = special_skip(c, ds, get_kite() or kite)          # v6.0: the first trading day after a special session
    if sk:
        return none(sk, key="final")
    if now() > at(*PICK_BY):
        return none(f"ready only at {now():%H:%M:%S} - too late for the pre-open")
    WL = watch_list(ds)[0] if on_off(c, "money_watch") else {}       # v6.0: NSE's watch lists (passed over)
    if not wait_until(at(9, 6, 0)):
        return ""
    while True:
        legs = money_picks(ds, c)
        if legs is not None or killed() or now() >= at(*PICK_BY):
            break
        nap(1)
    if killed():
        return ""
    if legs is None:
        why_np, kk = no_picks_why(ds, kite)              # v6.0: the real reason
        return none(f"no 9:06 picks by 9:06:40 - {why_np}", key=kk)
    if not legs:
        why_np, kk = no_picks_why(ds, kite) if "9:06 rows" in mn_note(ds) else (mn_note(ds), "")
        return none("no stock to trade at 9:06" + (f" ({why_np})" if why_np else ""), key=kk)
    sp = float(c.get("money_stop_pct") or 5)
    bdays = int(float(c.get("steady_block_days") or 21))
    minpx = max(0.0, float(c.get("money_min_price") or 0))
    blk = blocked_load()
    pots, FX, soff, PV = mn_pots(c), None, "", {}        # v5.9 pots: Max+ and Shield 3, each with its own money
    if pots:
        proof0 = real and n_money() < int(c.get("money_proof_trades") or 0)     # v6.0: a dry run sizes as the plan
        PV = pots_now(c, base_money(c, cash))
        FX = shield_facts(ds)
        soff = shield_off(c, FX, tw)
        if soff:
            log(f"  Shield 3 sits out today: {soff}")
        parts = [P for P in (pot_plan(c, "shield", PV["shield"], proof0), pot_plan(c, "maxp", PV["maxp"], proof0))
                 if P["k"] > 0 and not (P["part"] == "shield" and soff)]
    else:
        parts = mn_parts(c, base_money(c, cash), tw)     # v5.8 split: Safe TOM (the money less Sai 60's), then Sai 60
    if not parts:
        return none(f"Shield 3 sits out today: {soff}" if pots and soff else
                    f"only Rs{base_money(c, cash):,.0f} for money mode")
    k = sum(P["k"] for P in parts)                       # 2 half legs under the cushion, else 1 (+ growth) - a part
    cushion = any(P["cushion"] for P in parts)
    big = any(P["big"] for P in parts)                   # v5.8: past 20 legs of Rs1.3 lakh: bigger legs, no risk filter
    rmax = float(c.get("money_risk_max") or 0.25)
    for P in parts:
        nm = f" ({PART_TXT[P['part']]})" if len(parts) > 1 or P["part"] != "safe" else ""
        risky = [x["sym"] for x in legs if P["risk"] and (fnum(x.get("risk")) or 0.0) > rmax]
        if risky:
            log(f"  stop-risk over {rmax:g} - passed over{nm}: {', '.join(risky[:8])}")
        mpred = P["minpred"]                             # v5.8: a forecast under money_min_pred (0%): passed over
        low = [x["sym"] for x in legs if mpred is not None and x.get("pred") is not None and x["pred"] < mpred]
        if low:
            log(f"  forecast under {mpred:g}%{nm} - passed over: {', '.join(low[:8])}")
        P.update(risky=set(risky), low=set(low), ok=[])
        th = fnum(c.get("money_shield_cpos"))
        if P["part"] == "shield" and FX and th is not None:   # v5.9 pots: closed near yesterday's high - not for Shield 3
            hot = [x["sym"] for x in legs if (FX["cpos"].get(x["sym"]) or 0.0) > th]
            if hot:
                log(f"  closed in the top {100 - th * 100:.0f}% of yesterday's range - passed over (Shield 3): "
                    f"{', '.join(hot[:8])}")
            P["low"] |= set(hot)

    def fits(x, P):
        return x["sym"] not in P["risky"] and x["sym"] not in P["low"]
    spare = {-1: [x for x in legs if x["side"] < 0 and any(fits(x, P) for P in parts)], 1: []}
    if pots and not spare[-1]:
        return none("no pick fits either pot today (forecasts, stop-risk, closing place)")
    if any(P["low"] for P in parts) and not spare[-1]:
        return none(f"every pick's forecast is under {min(P['minpred'] for P in parts if P['minpred'] is not None):g}% "
                    f"(smart sizes) - no trade today")
    split = any(P["part"] == "sai60" for P in parts)
    tagx = (lambda x: f" [{PART_TXT.get(x.get('part') or 'safe', 'Safe TOM')}]") if split else (lambda x: "")
    if pots:
        tagx = pots_tag
    ok, notes = [], []
    QQ = aquote_many(B, [(inst.get(x["sym"]) or (None,))[0] for x in spare[-1][:max(3 * k, 10)]])   # v5.8: one call

    def check(x):
        """'' if the stock can be traded now, else why not"""
        sym = x["sym"]
        if is_blocked(blk, sym, ds, bdays):
            return f"{sym}: blocked by Angel One since {blk[sym].get('first')} (the exchange's caution list)"
        if WL.get(sym):                                    # v6.0: on NSE's watch lists - passed over (the review)
            return f"{sym}: on NSE's watch list ({WL[sym]})"
        tok = (inst.get(sym) or (None,))[0]
        if not tok:
            return f"{sym} not in Angel One's list"
        if x["px"] <= 0:
            return f"{sym} has no 9:06 price"
        if minpx > 0 and x["px"] < minpx:                       # v5.6: very cheap stocks jump past their stops
            return f"{sym}: price {x['px']:.2f} is under Rs{minpx:g} (cheap stock)"
        try:
            aq = QQ.get(str(tok)) or aquote(B, tok)       # v5.8: the quotes fetched together, else one by one
        except Exception as e:
            aq = {}
            log(f"  Angel One quote of {sym}: {type(e).__name__}: {str(e)[:80]} - Kite's band is used")
        uc, lc, ao = aq.get("uc") or x["uc"], aq.get("lc") or x["lc"], aq.get("open") or 0.0
        if ao > 0 and abs(ao / x["px"] - 1) > 0.02:
            return f"{sym}: Angel One's pre-open price {ao:.2f} is more than 2% from Kite's {x['px']:.2f}"
        if x["side"] < 0:
            room = (uc / x["px"] - 1) * 100 if uc > 0 else None
        else:
            room = (1 - lc / x["px"]) * 100 if lc > 0 else None
        if room is not None and room < sp + CIRCUIT_EXTRA:
            return (f"{sym}: its {'upper' if x['side'] < 0 else 'lower'} price limit is only {room:.2f}% away - "
                    f"nearer than the {sp:g}% stop (AGOL lesson)")
        x.update(tok=tok, uc=uc, lc=lc)
        return ""

    def take(side, P=None):
        """the next stock of this side's list that passes the checks (v5.2) - v5.8 split: and that the part may take
        (its forecast / stop-risk rules; a stock that fails a check is dropped for both parts) - or None"""
        P = P or parts[0]
        i = 0
        while i < len(spare[side]):
            x = spare[side][i]
            if not fits(x, P):
                i += 1
                continue
            spare[side].pop(i)
            w = check(x)
            if not w:
                x["part"] = P["part"]
                return x
            notes.append(w)
        return None

    if pots:                                             # v5.9 pots: Shield 3 first, then Max+, each down the whole list -
        seen = {}                                        # a stock may be in both pots (one order, the sizes add up)
        for P in parts:
            for x in spare[-1]:
                if len(P["ok"]) >= P["k"]:
                    break
                if not fits(x, P):
                    continue
                if x["sym"] not in seen:
                    seen[x["sym"]] = check(x)
                    if seen[x["sym"]]:
                        notes.append(seen[x["sym"]])
                if not seen[x["sym"]]:
                    P["ok"].append(x)
        ok = [x for x in spare[-1] if any(x is y for P in parts for y in P["ok"])]
        spare[-1] = [x for x in spare[-1] if x["sym"] not in seen]       # left for a stock Angel One refuses
    for P in ([] if pots else parts):                    # v5.8 split: Safe TOM's legs first, Sai 60's on other stocks
        for _ in range(P["k"]):
            x = take(-1, P)
            if x is None:
                break
            P["ok"].append(x)
            ok.append(x)
    if not ok:
        return none("no leg passed the checks: " + "; ".join(notes))
    lev = float(c["leverage"])
    proof = real and n_money() < int(c.get("money_proof_trades") or 0)     # v6.0: a dry run practises the plan's size
    if proof:
        lev = min(lev, 1.0)
    if pots:                                             # v5.9 pots: each pot's money x money_pots_lev (1x: proof)
        lev = 1.0 if proof else pots_lev(c)
    if (cash < 1000) if all_in(c) else (cash < 0.5 * float(c["capital"])):
        return none(f"only Rs{cash:,.0f} cash in Angel One")
    cap = base_money(c, cash)
    mp = float(c.get("max_position") or 0)
    need, f = 0.0, 1.0
    smart = mn_smart(c)
    for P in ([] if pots else parts):                    # v5.8 split: each part's legs share that part's money
        P["per"] = mn_per_leg(c, P["cap"], lev, P["k"], P["cushion"])
        if mp > 0:
            P["per"] = min(P["per"], mp)
        for x, w in zip(P["ok"], mn_weights(len(P["ok"]), P["k"], smart and P["big"])):   # rank sizes: bigger legs only
            x["size_rs"] = P["per"] * w
            x["base1x"] = P["cap"] / max(len(P["ok"]), 1)
    if pots:                                             # v5.9 pots: each pot's rupees in its stocks, added up per stock
        pots_size(c, parts, ok, mp)
        per = sum(x["size_rs"] for x in ok) / max(len(ok), 1)
    else:
        per = parts[0]["per"]
    for x in ok:
        x["qty"] = int(x["size_rs"] / x["px"])
        try:
            x["need"] = B.margin(x["tok"], x["qty"], x["px"], "SELL" if x["side"] < 0 else "BUY") if x["qty"] >= 1 else 0.0
        except Exception:
            x["need"] = 0.0
        x["mps"] = x["need"] / x["qty"] if x["qty"] >= 1 else 0.0     # v5.5: Angel One margin a share
        need += x["need"]
    if need > 0.95 * cash:
        f = 0.95 * cash / need
        log(f"  Angel One margin for all legs Rs{need:,.0f} > 95% of the cash - each leg cut to {f * 100:.0f}%")
        for x in ok:
            x["qty"] = int(x["qty"] * f)
    for x in ok:
        x["size_rs"] = x["size_rs"] * f                   # v5.8: each leg's rupees after the margin cut
        if x.get("pots"):                                 # v5.9 pots: and each pot's share of it
            x["pots"] = {p: v * f for p, v in x["pots"].items()}
    for x in [y for y in ok if y["qty"] < 1]:
        notes.append(f"{x['sym']}: not enough money for 1 share")
    ok = [x for x in ok if x["qty"] >= 1]
    if not ok:
        return none("not enough money for the legs: " + "; ".join(notes))
    pct = float(c.get("money_limit_pct") or 5.0)

    def limit_of(x):
        tick = tick_of(inst, x["sym"], x["px"])
        lim = rt(x["px"] * (1 + x["side"] * pct / 100), tick, "up" if x["side"] < 0 else "down")   # short 5% under
        if x["lc"] > 0:
            lim = max(lim, rt(x["lc"], tick, "up"))
        if x["uc"] > 0:
            lim = min(lim, rt(x["uc"], tick, "down"))
        return lim

    for x in ok:
        x["limit"] = limit_of(x)
    what = "; ".join(f"{SIDE_TXT[x['side']]} {x['qty']} {x['sym']} at limit {x['limit']:.2f} (9:06 {x['px']:.2f}, gap "
                     f"{x['gap']:+.2f}%)" + tagx(x) for x in ok)
    tot = sum(x["qty"] * x["px"] for x in ok)
    size = f"Rs{tot:,.0f} in all = {tot / max(cap, 1):.1f}x of Rs{cap:,.0f}" + (f", 1x: proof trades ({n_money()} of {int(c.get('money_proof_trades') or 0)} done)" if proof else "")
    rec.update(legs=" ".join(f"{SIDE_TXT[x['side']]}:{x['sym']}:{x['qty']}@{x['limit']:.2f}" for x in ok))
    if notes:
        rec["notes"] = "; ".join(notes)
    if not real:
        rec["filled"] = "dry run"
        slog(rec)
        say(f"{head}: would {what} ({size}) - a short fills at the 9:15 open if that is at or above its limit"
            + (f" | left out: {'; '.join(notes)}" if notes else "") + f" | {why}",
            short=lambda: f"{EM['prac']} Money practice (no real orders" + (f", practice money {inr(pcash)}" if
                                                                           pcash else "") + "):\n" + "\n".join(
                f"{'SELL' if x['side'] < 0 else 'BUY'} {x['sym']} - {x['qty']} shares at ~{x['px']:.2f}" + tagx(x) for x in ok) +
            (f"\nSkipped: {skip_txt(notes)}" if notes else "") +
            (f"\nShield 3 sits out today: {soff}" if soff else ""))
        if not wait_until(at(9, 15, 3)):
            return ""
        return mn_prac_start(B, ds, c, ok, cash, cap, kite, rec, head, notes, soff, pcash)   # v6.0: to each exit
    if now() > at(*ORDER_BY):
        return none(f"ready only at {now():%H:%M:%S} - too late to place the orders safely")
    per_leg = per * f

    def leg_of(x):
        return dict(i=0, sym=x["sym"], tok=x["tok"], side=x["side"], px=x["px"], gap=x["gap"], uc=x["uc"], lc=x["lc"],
                    limit=x["limit"], qty_ordered=x["qty"], phase="ordering", mps=float(x.get("mps") or 0.0),
                    risk=x.get("risk"), pred=x.get("pred"), rank=x.get("rank"),
                    size_rs=round(float(x.get("size_rs") or per_leg), 2),
                    part=x.get("part") or "safe", base1x=round(float(x.get("base1x") or 0.0), 2),
                    **({"pots": {p: round(float(v), 2) for p, v in x["pots"].items()}} if x.get("pots") else {}))

    S = dict(date=ds, kind="money", mode="real", phase="ordering", lev=lev, proof=proof, account=cash, base=cap,
             n_legs=len(ok), per_leg=round(per_leg, 2), k=k, cushion=cushion, smart=smart, sp=sp,
             parts=[dict(part=P["part"], cap=round(P["cap"], 2), k=P["k"], per=round(P["per"] * f, 2),
                         n=sum(1 for x in ok if (P["part"] in (x.get("pots") or {}) if pots else
                                                 x.get("part") == P["part"]))) for P in parts],
             **({"pots_mode": True, "pots": {p: round(v, 2) for p, v in PV.items()}, "shield_off": soff} if pots else {}),
             tp=float(c.get("money_target_pct") or 3), swap=not mn_dual(c), swap_pct=float(c.get("money_swap_pct") or 1),
             max_swaps=int(c.get("money_max_swaps") or 6), exit_at=mn_exit_at(c), dual=mn_dual(c),   # v6.0
             daystop_pct=mn_daystop(c), daystop_rs=round(mn_daystop(c) / 100 * cap, 2), skipped=list(notes),
             legs=[dict(leg_of(x), i=i) for i, x in enumerate(ok)])
    st_save(ds, S)
    last = [now()]                                   # v5.5: when the last order went out

    def place(x):
        last[0] = now()
        oid, why_not = B.place(ticket(x["sym"], x["tok"], "SELL" if x["side"] < 0 else "BUY", x["qty_ordered"], x["limit"]))
        if oid:
            x["oid"] = oid
        else:
            x.update(phase="none", note=f"Angel One refused the order: {why_not}")
        st_save(ds, S)

    def in_play(but=None):
        """v5.5: the Angel One margin of the orders out and still working (margin a share x shares)"""
        return sum(float(z.get("mps") or 0) * int(z.get("qty_ordered") or 0) for z in S["legs"]
                   if z is not but and z.get("phase") == "ordering" and z.get("oid"))

    def fit(y):
        """v5.5: a stock put in for a refused one gets its own Angel One margin check and is cut so that all the orders
        together stay within 95% of the cash (2026-11-27: the swapped-in buy was rejected for 'Insufficient Funds')"""
        p = max(float(y["px"]), float(y["limit"]))
        try:
            m = B.margin(y["tok"], y["qty"], p, "SELL" if y["side"] < 0 else "BUY")
        except Exception:
            m = 0.0
        y["mps"] = m / y["qty"] if m > 0 else 0.0
        free = 0.95 * cash - in_play()
        if m > free:
            q = int(y["qty"] * max(free, 0.0) / m)
            log(f"  {y['sym']}: Angel One margin Rs{m:,.0f}, Rs{max(free, 0.0):,.0f} still free - {q} shares instead "
                f"of {y['qty']}")
            y["qty"] = q
        return y["qty"] >= 1

    def part_of(x):
        """the part a stock put in for a refused leg is taken for (v5.9 pots: it must fit each pot of the leg)"""
        if not x.get("pots"):
            return next((P for P in parts if P["part"] == (x.get("part") or "safe")), None)
        PP = [P for P in parts if P["part"] in x["pots"]] or parts
        return dict(part=x.get("part") or PP[0]["part"], risky=set().union(*[P["risky"] for P in PP]),
                    low=set().union(*[P["low"] for P in PP]))

    def replace_blocked():
        """v5.2: a leg Angel One will not take (the exchange's caution list) -> remembered; the next stock of its side"""
        k = 0
        while k < len(S["legs"]):
            x = S["legs"][k]
            k += 1
            if x.get("phase") != "none" or x.get("replaced") or not block_word(x.get("note")):
                continue
            x["replaced"] = True
            block_add(x["sym"], ds, x.get("note"))
            st_save(ds, S)
            if now() >= at(*ORDER_BY):
                log(f"  {x['sym']} is blocked by Angel One (the exchange's caution list) - too late for another order")
                continue
            y = None
            while now() < at(*ORDER_BY):
                y = take(x["side"], part_of(x))
                if y is None:
                    break
                y["size_rs"] = float(x.get("size_rs") or per_leg)   # v5.8: the refused leg's size
                y["base1x"] = float(x.get("base1x") or 0.0)
                if x.get("pots"):                           # v5.9 pots: and the refused leg's pots
                    y["pots"] = dict(x["pots"])
                y["qty"] = int(y["size_rs"] / y["px"])
                if y["qty"] >= 1:
                    break
                notes.append(f"{y['sym']}: not enough money for 1 share")
                y = None
            if y is None:
                log(f"  {x['sym']} is blocked by Angel One (the exchange's caution list) - no other "
                    f"{SIDE_TXT[x['side']]} stock to take")
                continue
            y["limit"] = limit_of(y)
            if not fit(y):                                  # v5.5: all the orders must fit in the cash
                notes.append(f"{y['sym']}: not enough money left (Angel One margin)")
                log(f"  {x['sym']} is blocked by Angel One (the exchange's caution list) - not enough money left for "
                    f"{y['sym']}")
                continue
            if now() >= at(*ORDER_BY):
                log(f"  {x['sym']} is blocked by Angel One (the exchange's caution list) - too late for another order")
                continue
            z = dict(leg_of(y), i=len(S["legs"]), instead_of=x["sym"])
            S["legs"].append(z)
            log(f"  {x['sym']} is blocked by Angel One (the exchange's caution list) - {SIDE_TXT[z['side']]} "
                f"{z['qty_ordered']} {z['sym']} at limit {z['limit']:.2f} instead")
            place(z)

    retried = set()

    def retry_small(x, o):
        """a money rejection before 9:06:55: once more at 1x - v5.5: or what still fits beside the other orders, if
        less; also when the rejection shows only at the end of the 9:06 check. True: the smaller order is out"""
        txt = str((o or {}).get("text") or "").lower()
        if (x["i"] in retried or B.st(o) != "rejected" or filled(o)[0] != 0 or lev <= 1 or now() >= at(9, 6, 55)
                or not any(w in txt for w in ("margin", "fund", "insufficient"))):
            return False
        retried.add(x["i"])
        q1 = q1x = int((float(x.get("base1x") or 0.0) or cap / max(int(S.get("n_legs") or 1), 1)) / x["px"])
        mps = float(x.get("mps") or 0)
        if mps > 0:
            q1 = min(q1, int(max(0.95 * cash - in_play(but=x), 0.0) / mps))
            a = re.search(r"available funds\D{0,12}([\d,]+(?:\.\d+)?)", txt)    # Angel One's own numbers, if given
            b = re.search(r"require\D{0,12}([\d,]+(?:\.\d+)?)", txt)
            if a and b:
                av, rq = float(a.group(1).replace(",", "")), float(b.group(1).replace(",", ""))
                q1 = min(q1, int((0.95 * av - (rq - int(x["qty_ordered"]) * mps)) / mps))
        if not 1 <= q1 < int(x["qty_ordered"]):
            return False
        log(f"  {x['sym']} rejected for margin ({txt[:60]}) - once more " +
            (f"at 1x ({q1} shares)" if q1 == q1x else f"with {q1} shares (what still fits)"))
        last[0] = now()
        oid, why_not = B.place(ticket(x["sym"], x["tok"], "SELL" if x["side"] < 0 else "BUY", q1, x["limit"]))
        if oid:
            x.update(oid=oid, qty_ordered=q1)
            st_save(ds, S)
            return True
        log(f"  {x['sym']}: the smaller order was refused too ({str(why_not)[:80]})")
        return False

    def settle_906():
        """the orders' state before the auction: wait for 'open' (a margin rejection: once more at 1x), cancel what
        is not in the auction (e.g. held as an after-market order)"""
        end = min(now() + timedelta(seconds=15), at(9, 7, 0))
        while True:
            try:
                bk = {str(o.get("orderid")): o for o in B.book()}
            except Exception:
                bk = {}
            rows = {x["i"]: bk.get(str(x.get("oid"))) for x in S["legs"]
                    if x.get("phase") == "ordering" and x.get("oid") and not x.get("st906")}
            pend = [i for i, o in rows.items() if B.st(o) not in ("open", "complete", "rejected", "cancelled")]
            for x in S["legs"]:                             # a margin rejection: once more, smaller
                if retry_small(x, rows.get(x["i"])):
                    pend.append(x["i"])
            if (not pend and now() >= last[0] + timedelta(seconds=3)) or now() >= end:   # v5.5: 3 s for a late rejection
                break
            nap(1)
        try:
            bk = {str(o.get("orderid")): o for o in B.book()}
        except Exception:
            bk = {}
        again = False
        for x in S["legs"]:
            if x.get("phase") != "ordering" or not x.get("oid") or x.get("st906"):
                continue
            o = bk.get(str(x["oid"]))
            s = B.st(o)
            if retry_small(x, o):                           # v5.5: a money rejection that shows only now
                again = True
                continue
            x["variety"] = var = str((o or {}).get("variety") or "NORMAL").upper()
            if s in ("rejected", "cancelled") and filled(o)[0] == 0:
                x.update(phase="none", note=f"order {s}" + (f" ({o.get('text')})" if (o or {}).get("text") else ""))
            elif s not in ("open", "complete"):             # e.g. held as an after-market order: not in the auction
                o2 = B.kill(x["oid"], var) or o
                if var != "NORMAL" and B.st(o2) not in DONE:
                    o2 = B.kill(x["oid"], "NORMAL") or o2
                if B.st(o2) in ("cancelled", "rejected") and filled(o2)[0] == 0:
                    x.update(phase="none", note=f"order '{s or 'not shown'}', not in the opening auction - cancelled")
                else:
                    say(f"LIVE ALERT {ds}: the money {x['sym']} order {x['oid']} is '{s or 'not shown'}' and could not "
                        f"be cancelled - it is settled at 9:15")
            x["st906"] = s or "not shown"
        st_save(ds, S)
        if again:                                           # v5.5: the smaller order's state
            settle_906()

    for x in S["legs"]:
        place(x)
    replace_blocked()
    settle_906()
    if any(x.get("phase") == "none" and not x.get("replaced") and block_word(x.get("note")) for x in S["legs"]):
        replace_blocked()                                   # turned down after it was taken: the next stock, once more
        settle_906()
    work = [x for x in S["legs"] if x.get("phase") == "ordering"]
    off = [x for x in S["legs"] if x.get("phase") == "none"]
    blkd = [x for x in off if block_word(x.get("note"))]
    S["note"] = "; ".join(notes + [f"{x['sym']} blocked by Angel One" for x in blkd])
    st_save(ds, S)
    if not work:
        S["phase"] = "none"
        st_save(ds, S)
        rec["notes"] = "; ".join(f"{x['sym']}: {x.get('note', '')}" for x in off)
        return none("no money order is working - " + rec["notes"])
    what = "; ".join(f"{SIDE_TXT[x['side']]} {x['qty_ordered']} {x['sym']} at limit {x['limit']:.2f} (9:06 {x['px']:.2f}, "
                     f"gap {x['gap']:+.2f}%)" + (f" instead of {x['instead_of']}" if x.get("instead_of") else "") + tagx(x)
                     for x in work)
    tot = sum(x["qty_ordered"] * x["px"] for x in work)
    size = f"Rs{tot:,.0f} in all = {tot / max(cap, 1):.1f}x of Rs{cap:,.0f}" + (f", 1x: proof trades ({n_money()} of {int(c.get('money_proof_trades') or 0)} done)" if proof else "")

    def rep(x):
        r = [y["sym"] for y in S["legs"] if y.get("instead_of") == x["sym"] and y.get("phase") == "ordering"]
        return f" {EM['to']} {r[0]} instead" if r else ""

    say(f"{head}: {what} ({size}) | orders at the exchange: " + ", ".join(f"{x['sym']} '{x.get('st906')}'" for x in work)
        + (f" | not placed: {'; '.join(x['sym'] + ' ' + x.get('note', '') for x in off)}" if off else "")
        + (f" | left out: {'; '.join(notes)}" if notes else "") + " | the stop-loss orders go in at 9:15"
        + (f" | Shield 3 sits out today: {soff}" if soff else ""),
        short=lambda: f"{EM['sent']} Money orders sent (REAL money):\n" + "\n".join(
            f"{'SELL' if x['side'] < 0 else 'BUY'} {x['sym']} - {x['qty_ordered']} shares at ~{x['px']:.2f}" + tagx(x)
            for x in work)
        + f"\nTotal {inr(tot)} ({lev:g}x" + (", proof trade" if proof else "") + ")"
        + (f"\nShield 3 sits out today: {soff}" if soff else "")
        + "".join(f"\n{EM['no']} {x['sym']} blocked by Angel One (exchange caution list){rep(x)}" for x in blkd)
        + (f"\nNot placed: {', '.join(x['sym'] for x in off if x not in blkd)}" if [x for x in off if x not in blkd]
           else "")
        + (f"\nSkipped: {skip_txt(notes)}" if notes else ""))
    cut = False
    while now() < at(*SETTLE):
        if killed() and not cut and now() < at(*LATE_CANCEL):
            for x in work:
                o2 = B.kill(x["oid"], x.get("variety") or "NORMAL")
                log(f"  kill switch: the money {x['sym']} order {x['oid']} -> '{B.st(o2)}'")
            cut = True
        nap(min(5.0, max(0.5, (at(*SETTLE) - now()).total_seconds())))
    return mn_after_settle(B, ds, S, inst, kite)


def mn_watch(B, ds, S, inst, kite):
    """v5.7: the open money legs. Each leg's stop-loss order waits at the exchange (filled / triggered but not filling /
    lost / the bot's backstop, as Steady) until the price is money_swap_pct in profit; then the stop order is swapped
    for the resting target order (filled -> done; price back at the entry -> the stop order back; price past the stop
    -> closed at once). Closed outside, the exit time (v5.8: 14:00) and the kill switch close everything. No day lock,
    no day stop."""
    last_pos, last_re = now(), now()
    seen = {}
    while True:
        legs = [x for x in S["legs"] if x.get("phase") in ("entered", "protected", "target")]
        uns = [x for x in S["legs"] if x.get("phase") == "unsure"]
        if not legs and not uns:
            break
        eh, em = S.get("exit_at") or (14, 0)
        why_all = ("kill switch" if killed() else "day stop" if S.get("daystop_hit") else      # v6.0: the day stop
                   f"{eh}:{em:02d} exit" if now() >= at(eh, em) else None)
        if why_all:
            for x in legs:
                st_exit_leg(B, ds, S, x, inst, kite, why_all)
            for x in uns:
                st_recheck_leg(B, ds, S, x, inst, kite)
            break
        if uns and (now() - last_re).total_seconds() >= 300:
            last_re = now()
            for x in uns:
                st_recheck_leg(B, ds, S, x, inst, kite)
            continue
        try:
            book = {str(o.get("orderid")): o for o in B.book()}
        except Exception:
            book = None
        px = st_prices(B, legs, kite)
        dsr = float(S.get("daystop_rs") or 0)                # v6.0: the DAY STOP (2 checks in a row, every 3 s)
        if dsr > 0 and not S.get("daystop_hit"):
            v = st_book(S, px)
            seen["dstop"] = seen.get("dstop", 0) + 1 if v is not None and v <= -dsr else 0
            if seen["dstop"] >= 2:
                S["daystop_hit"], S["daystop_at"] = f"{now():%H:%M:%S}", round(v)
                st_save(ds, S)
                say(f"LIVE MONEY {ds}: DAY STOP - the day is at Rs{v:+,.0f}, past -{float(S.get('daystop_pct') or 0):g}% "
                    f"of the morning's money (-Rs{dsr:,.0f}) - closing every leg now",
                    short=f"{EM['stop']} Money: day loss limit hit ({inr(v, sign=True)}) - closing every trade now")
                continue
        for x in legs:
            if x.get("phase") not in ("entered", "protected", "target"):
                continue
            if x.get("phase") == "target":                   # the resting target order is the leg's exit order
                mn_target_step(B, ds, S, x, inst, kite, px.get(x["sym"]) or 0.0, book)
                continue
            if x.get("tg_oid") and book is not None and mn_dual_step(B, ds, S, x, inst, kite, book):    # v6.0 dual
                continue
            sym, side = x["sym"], x["side"]
            tgt, trig = fnum(x.get("target")), fnum(x.get("sl_trigger")) or fnum(x.get("stop"))
            if x.get("retry_at") and now() < datetime.fromisoformat(x["retry_at"]):
                continue
            why = None
            o = book.get(str(x.get("sl_oid"))) if book is not None and x.get("sl_oid") else None
            s = B.st(o)
            if not x.get("sl_oid"):
                res, o2 = st_place_stop(B, ds, S, x, inst, then="closing the leg")
                if res == "filled":
                    n, avg = filled(o2)
                    st_leg_done(B, ds, S, x, "stop-loss order filled", avg, n)
                    continue
                if res != "ok":
                    why = "no stop order"
            elif s == "complete":
                n, avg = filled(o)
                st_leg_done(B, ds, S, x, "stop-loss order filled", avg, n)
                continue
            elif s == "open":                                # triggered: now a limit waiting for the other side
                st0 = seen.setdefault(f"trig{x['i']}", now())
                if (now() - st0).total_seconds() >= TRIG_WAIT:
                    why = "stop triggered but not filled"
            elif s in ("cancelled", "rejected"):
                if x.get("relaid"):
                    why = "stop order lost"
                else:
                    say(f"LIVE MONEY {sym}: the stop order is {s} ({(o or {}).get('text', '')}) - placing it again")
                    x["relaid"] = True
                    x.pop("sl_oid", None)
                    res, o2 = st_place_stop(B, ds, S, x, inst, then="closing the leg")
                    if res == "filled":
                        n, avg = filled(o2)
                        st_leg_done(B, ds, S, x, "stop-loss order filled", avg, n)
                        continue
                    if res != "ok":
                        why = "stop order lost"
                    trig = fnum(x.get("sl_trigger")) or trig
            p = px.get(sym) or 0.0
            k = f"pass{x['i']}"
            if why is None and p > 0 and trig and side * (trig - p) >= trig * 0.003 and s not in ("open", "complete"):
                seen[k] = seen.get(k, 0) + 1                 # the exchange stop did not act: the bot's own backstop
                if seen[k] >= 2:
                    why = "price passed the stop (bot backstop)"
            else:
                seen[k] = 0
            if why is None and p > 0 and s == "trigger pending" and not S.get("dual") and mn_swap_ok(S, x, p):
                mn_to_target(B, ds, S, x, inst, kite, p)    # the stop order out, the resting target order in
                continue
            if (why is None and S.get("dual") and s == "trigger pending" and not x.get("tg_oid") and not x.get("tg_bot")
                    and int(x.get("tg_tries") or 0) < 3):       # v6.0 dual: the target order beside the stop
                mn_add_target(B, ds, S, x, inst, kite)
                continue
            if why is None and tgt and p > 0 and side * (p - tgt) >= 0 and not x.get("tg_oid"):
                why = "target"
            if why:
                st_exit_leg(B, ds, S, x, inst, kite, why)
        if (now() - last_pos).total_seconds() >= POS_EVERY:
            last_pos = now()
            for x in [y for y in S["legs"] if y.get("phase") in ("entered", "protected", "target", "unsure")]:
                try:
                    h = held(B, x)[0]
                    if x.get("phase") == "unsure" and h > 0:
                        st_recheck_leg(B, ds, S, x, inst, kite)       # a late fill: protect it within 30 s
                    elif x.get("phase") != "unsure" and h == 0:
                        st_outside(B, ds, S, x, inst)
                except Exception as e:
                    log(f"  position check failed: {e}")
        nap(POLL)
    if not any(x.get("phase") in LEG_OPEN for x in S["legs"]):
        mn_end(B, ds, S)


# ---------------------------------------------------------------- v6.0: SAFE START (the outside review, 13 Dec 2026)
NSED = f"{SAI}/data/aifade_nse"                            # NSE's daily files (money_paper's band lists, REG_IND)
REG_KEYS = (("gsm", "GSM"), ("long_term_additional", "long-term ASM"), ("short_term_additional", "short-term ASM"),
            ("esm", "ESM"), ("insolvency", "insolvency"))
WATCH = {}
SPECIAL = {"2024-01-20": "a Saturday special session", "2024-03-02": "a Saturday special session",
           "2024-05-18": "a Saturday special session", "2024-11-01": "the Muhurat session",
           "2025-02-01": "the Budget-day Saturday session", "2025-10-21": "the Muhurat session",
           "2026-02-01": "the Budget-day Sunday session", "2026-11-08": "the Muhurat session"}
TRACKF = f"{OUT}/money_track.csv"
TCOLS = ["date", "mode", "leg", "stock", "pot", "rank", "forecast", "gap906", "px906", "limit", "qty", "size_rs",
         "open915", "status", "entry", "fill_vs_open_pct", "stop_trigger", "target", "exit_reason", "exit_px",
         "exit_time", "exit_vs_plan_pct", "gross_rs", "charges_rs", "net_rs", "net_pct", "notes"]


def on_off(c, key, default="on"):
    """v6.0: a setting that is "on" or "off" -> True if on"""
    return str(c.get(key, default) or default).strip().lower() == "on"


def mn_dual(c):
    """v6.0: both exit orders at the exchange ("money_dual": "on", the default; off = the v5.9 swap at +1%)"""
    return on_off(c, "money_dual")


def mn_daystop(c):
    """v6.0: the money-mode day stop in % of the morning's money (money_daystop_pct, 4; 0 / 'off' = none)"""
    v = c.get("money_daystop_pct")
    return 0.0 if str(v).strip().lower() in ("off", "none", "") else min(max(fnum(v) or 0.0, 0.0), 50.0)


def mn_min_leg(c):
    """v6.0: the smallest leg in rupees (money_min_leg, Rs10,000): a pot too small for 2 such legs trades 1"""
    v = c.get("money_min_leg")
    return 0.0 if str(v).strip().lower() in ("off", "none", "") else max(fnum(v) or 0.0, 0.0)


def f2(v, n=2):
    x = fnum(v)
    return "" if x is None else f"{round(x, n) + 0.0:.{n}f}"


def skip_txt(notes):
    """v6.0: 'AAA (NSE watch list), BBB (price band)' - the stocks passed over at 9:06 with a short why"""
    out = []
    for t in notes:
        low = str(t).lower()
        why = ("NSE watch list" if "watch list" in low else "Angel One caution list" if "blocked by angel" in low else
               "price band" if "price limit" in low else "under Rs20" if "cheap" in low else
               "price check" if "pre-open price" in low else "not in Angel One's list" if "not in angel" in low else
               "no price" if "no 9:06 price" in low else "no money left" if "money" in low else "")
        out.append(str(t).split(":")[0].split(" ")[0] + (f" ({why})" if why else ""))
    return ", ".join(out)


# ---- NSE's watch lists (the review: skip stocks on them)
def reg_fetch(ds):
    """v6.0: NSE's REG_IND file of day ds (the stocks on its watch lists) -> data/aifade_nse/reg_<yyyymmdd>.csv.gz ->
    'have' | 'saved' | why not (never stops the run; about 15 s at most)"""
    f = f"{NSED}/reg_{ds.replace('-', '')}.csv.gz"
    if os.path.exists(f):
        return "have"
    try:
        import requests
        d = datetime.strptime(ds, "%Y-%m-%d")
        r = requests.get(f"https://nsearchives.nseindia.com/content/cm/REG_IND{d:%d%m%y}.csv",
                         headers={"User-Agent": "Mozilla/5.0", "Accept": "text/csv,*/*"}, timeout=(5, 10))
        if r.status_code == 200 and "symbol" in r.text[:800].lower() and r.text.count("\n") > 100:
            os.makedirs(NSED, exist_ok=True)
            with gzip.open(f + ".tmp", "wt") as fh:
                fh.write(r.text)
            os.replace(f + ".tmp", f)
            return "saved"
        return f"not served ({r.status_code})"
    except Exception as e:
        return f"not downloaded ({type(e).__name__})"


def watch_list(ds, fetch=True):
    """v6.0: NSE's watch lists (GSM, long / short-term ASM, ESM, insolvency) -> ({stock: 'ESM 1, ...'}, the file's day
    'yyyymmdd' or None): the day's REG_IND file (downloaded first), else the newest one at most 7 days old"""
    if ds in WATCH:
        return WATCH[ds]
    import glob
    got = reg_fetch(ds) if fetch else "not fetched"
    key = ds.replace("-", "")
    fs = sorted(f for f in glob.glob(f"{NSED}/reg_*.csv.gz") if os.path.basename(f)[4:12] <= key)
    out, day = {}, None
    if fs and (datetime.strptime(ds, "%Y-%m-%d") - datetime.strptime(os.path.basename(fs[-1])[4:12], "%Y%m%d")).days <= 7:
        try:
            with gzip.open(fs[-1], "rt", newline="", errors="replace") as fh:
                rows = list(csv.DictReader(fh))
            cols = {k: nm for k in (rows[0].keys() if rows else []) for kk, nm in REG_KEYS
                    if str(k or "").strip().lower().startswith(kk)}
            for r in rows:
                fl = [f"{nm} {str(r.get(k) or '').strip()}" for k, nm in cols.items()
                      if str(r.get(k) or "100").strip() not in ("100", "")]
                sym = str(r.get("Symbol") or "").strip()
                if fl and sym:
                    out[sym] = ", ".join(fl)
            day = os.path.basename(fs[-1])[4:12]
        except Exception as e:
            out, day = {}, None
            log(f"  NSE watch list file {os.path.basename(fs[-1])}: {type(e).__name__}: {str(e)[:80]}")
    log(f"  NSE watch list: today's file {got}; " + (f"using the file of {day} - {len(out)} stocks on it" if day else
                                                    "no file within 7 days - not checked today"))
    WATCH[ds] = (out, day)
    return WATCH[ds]


# ---- special sessions (the review: skip the morning after any of them)
def prev_trading(ds):
    """v6.0: the weekday before ds that is not an NSE holiday (HOLIDAYS)"""
    d = datetime.strptime(ds, "%Y-%m-%d").date() - timedelta(days=1)
    while d.weekday() >= 5 or f"{d:%Y-%m-%d}" in HOLIDAYS:
        d -= timedelta(days=1)
    return f"{d:%Y-%m-%d}"


def special_days(ds, kite=None, back=10):
    """v6.0: {date: what} - the special sessions in the `back` days before ds: NSE's known ones (SPECIAL), the
    money_special_days setting, and from Kite's NIFTY 50 5-minute candles any session on a weekend or an NSE holiday,
    or a weekday session that began at 10:00 or later or ended before 14:00 (e.g. Muhurat)"""
    c = cfg()
    lo = f"{datetime.strptime(ds, '%Y-%m-%d') - timedelta(days=back):%Y-%m-%d}"
    out = {d: w for d, w in SPECIAL.items() if lo <= d < ds}
    for d in c.get("money_special_days") or []:
        if lo <= str(d) < ds:
            out[str(d)] = "a special session (money_special_days)"
    if kite is not None:
        try:
            d1 = datetime.strptime(ds, "%Y-%m-%d")
            rows = kite.historical_data(256265, d1 - timedelta(days=back), d1 - timedelta(seconds=1), "5minute") or []
            by = {}
            for r in rows:
                t = r.get("date")
                if isinstance(t, str):
                    t = datetime.fromisoformat(t)
                if t is not None:
                    by.setdefault(f"{t:%Y-%m-%d}", []).append(t)
            for d, ts in by.items():
                if d >= ds:
                    continue
                a, b = min(ts), max(ts)
                wk = datetime.strptime(d, "%Y-%m-%d").weekday()
                when = f"{a:%H:%M}-{b + timedelta(minutes=5):%H:%M}"
                if wk >= 5 or d in HOLIDAYS:
                    out[d] = f"a session on a {'weekend' if wk >= 5 else 'holiday'} ({when})"
                elif (a.hour, a.minute) >= (10, 0) or (b.hour, b.minute) < (14, 0):
                    out[d] = f"a short session ({when})"
        except Exception as e:
            log(f"  special sessions from Kite: {type(e).__name__}: {str(e)[:80]} - the known dates only")
    return out


def special_skip(c, ds, kite=None):
    """v6.0: '' or why money mode sits out ds: the first trading day after a special session (Muhurat, a weekend
    session ...: its 'yesterday' is not a normal day for the AI's numbers), or ds itself a known special day"""
    if not on_off(c, "money_special"):
        return ""
    extra = [str(d) for d in c.get("money_special_days") or []]
    if ds in SPECIAL or ds in extra:
        return f"today is a special session day ({SPECIAL.get(ds, 'money_special_days')})"
    pv = prev_trading(ds)
    sp = special_days(ds, kite)
    hit = sorted(d for d in sp if pv <= d < ds)
    if not hit:
        return ""
    d = hit[-1]
    return (f"the first trading day after a special session ({datetime.strptime(d, '%Y-%m-%d'):%a %d %b}: {sp[d]}) - "
            f"its 'yesterday' numbers are not a normal day's")


# ---- the morning checks (the review: never a silent morning)
def paper_ready(ds):
    """v6.0: is the paper bot's data made for ds? (data/openpaper/ready.pkl: its first bytes name its day) ->
    (True | False | None = cannot tell, its day or None)"""
    try:
        with open(f"{OPX}/ready.pkl", "rb") as fh:
            head = fh.read(800)
    except FileNotFoundError:
        return False, None
    except Exception:
        return None, None
    m = re.search(rb"\x8c\x03day\x94\x8c\x0a(\d{4}-\d\d-\d\d)", head)
    if not m:
        return None, None
    day = m.group(1).decode()
    return day == ds, day


def no_picks_why(ds, kite=None):
    """v6.0: why there is no 9:06 list -> (text, key): the paper bot's data not ready (last evening's prep), no Kite
    login, no 9:06 rows, or the money AI's own note"""
    rdy, day = paper_ready(ds)
    if rdy is False:
        return (f"the paper bot's data for today was not ready - last evening's prep made {day or 'nothing'} (was Kite "
                f"logged in yesterday?)"), "final"
    if not kite_ok(kite) and not kite_ok(get_kite()):
        return "Kite was not logged in by 9:05", "kite"
    if not os.path.exists(f"{OPX}/morning_{ds}_early.csv.gz"):
        return "the paper bot made no 9:06 prices (see logs/open_paper.log)", "rows"
    return (mn_note(ds) or "the money AI made no list"), "note"


def morning_sent(ds):
    return jread(f"{OUT}/morning_{ds}.json").get("sent") or {}


def morning_check():
    """v6.0, cron 8:30 / 8:50 / 9:00 IST Mon-Fri (read-only: no orders, no waiting): 8:30 and 8:50 - a Telegram alert
    while Kite is not logged in; 9:00 - 'no trade today' with the reason when there is one (the kill switch, an NSE
    holiday, the paper bot's data not ready, a turn-of-the-month or special-session day, no money AI models); Kite
    still not logged in at 9:00 = a last warning. Each message once a day (data/live/morning_<date>.json)"""
    D = now()
    ds = f"{D:%Y-%m-%d}"
    if D.weekday() >= 5:
        return log(f"{ds}: weekend - nothing to check")
    c = cfg()
    mm = money_mode(c)
    if mm[0] == "off":
        return log("money mode is off - no morning check")
    MF = f"{OUT}/morning_{ds}.json"
    M = jread(MF)
    sent = M.setdefault("sent", {})
    day = f"{D:%a %d %b}"

    def tell(key, text):
        if key in sent:
            return log(f"  (already sent today at {sent[key]}: {key})")
        sent[key] = f"{now():%H:%M}"
        try:
            os.makedirs(OUT, exist_ok=True)
            with open(MF + ".tmp", "w") as fh:
                json.dump(M, fh, indent=1)
            os.replace(MF + ".tmp", MF)
        except Exception as e:
            log(f"  (data/live/morning_{ds}.json not written: {type(e).__name__})")
        say(text, short=text)

    late = (D.hour, D.minute) >= (8, 55)
    if ds in HOLIDAYS:
        return tell("final", f"{EM['stop']} No trade today ({day}): NSE holiday") if late else log("NSE holiday")
    kite = get_kite()
    kok = kite_ok(kite)
    log(f"MORNING CHECK {VERSION} {ds} {D:%H:%M}: money mode {mm[0]}, Kite {'logged in' if kok else 'NOT logged in'}")
    if not late:
        if not kok:
            tell("kite1" if D.hour * 60 + D.minute < 525 else "kite2",
                 f"{EM['warn']} Kite is not logged in yet ({D:%H:%M}) - please log in now. The 9:06 picks need it, and "
                 f"so does this evening's data for tomorrow.")
        return None
    why = []
    g = gates(c)
    if g:
        why.append(g.split(" (")[0])
    rdy, rday = paper_ready(ds)
    if rdy is False:
        why.append(f"the paper bot's data is not ready - last evening's prep made {rday or 'nothing'} (Kite not logged "
                   f"in yesterday?)")
    tw = tom_day(ds) if mn_tom(c) else ""
    if tw and ((mn_pots(c) and pots_now(c, 100.0)["maxp"] <= 0) or (not mn_pots(c) and mn_sai60(c) <= 0)):
        why.append(f"turn of the month ({tw})" + (" - Shield 3 sits these days out" if mn_pots(c) else ""))
    sk = special_skip(c, ds, kite if kok else None)
    if sk:
        why.append(sk)
    if not os.path.exists(f"{MPICKS}/models.pkl"):
        why.append("the money AI's models are missing (data/money/models.pkl)")
    if why:
        M["final"] = why[0]
        return tell("final", f"{EM['stop']} No trade today ({day}): " + "; ".join(why))
    if not kok:
        return tell("kite3", f"{EM['warn']} Kite is still not logged in (9:00) - log in before 9:05, or there is no "
                             f"trade today.")
    log("  all set: no reason for no trade known at 9:00")
    return None


# ---- the signal log (the review: expected vs actual fill, refused or not, exit reason)
def track_save(ds, mode, rows):
    """v6.0: the day's signals -> data/live/money_track.csv (one line per signal; the day's lines of this mode are
    written again)"""
    try:
        try:
            with open(TRACKF) as fh:
                old = list(csv.DictReader(fh))
        except FileNotFoundError:
            old = []
        keep = [r for r in old if not (r.get("date") == ds and r.get("mode") == mode)]
        new = keep + [{k: r.get(k, "") for k in TCOLS} for r in rows]
        os.makedirs(OUT, exist_ok=True)
        with open(TRACKF + ".tmp", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=TCOLS)
            w.writeheader()
            w.writerows(sorted(new, key=lambda r: (str(r["date"]), str(r["mode"]), f"{str(r.get('leg') or ''):>3}")))
        os.replace(TRACKF + ".tmp", TRACKF)
    except Exception as e:
        log(f"  (data/live/money_track.csv not written: {type(e).__name__}: {str(e)[:80]})")


def track_row(ds, S, x, mode):
    """v6.0: one signal's line: the 9:06 price, forecast and limit, the 9:15 open (the would-be fill), the fill, the
    exit; *_vs_* in % (+ = better than the 9:15 open / the planned stop or target price)"""
    side = int(x.get("side") or -1)
    real = mode == "real"
    entry = fnum(x.get("entry_avg") if real else x.get("entry"))
    op = fnum(x.get("open915"))
    q = int(x.get("qty0") or x.get("qty") or x.get("qty_ordered") or 0) if (entry or not real) else int(
        x.get("qty_ordered") or 0)
    why = str(x.get("exit_reason") or "")
    ex = fnum(x.get("exit_avg") if real else x.get("exit_px"))
    ref = (fnum(x.get("sl_trigger")) or fnum(x.get("stop"))) if "stop" in why.lower() else fnum(
        x.get("target")) if why == "target" else None
    net = fnum(x.get("net"))
    note = str(x.get("note") or "")
    if entry:
        st = "traded"
    elif real and any(w in note.lower() for w in ("refused", "blocked", "rejected")):
        st = "refused"
    elif x.get("phase") in ("nofill",) or "not filled" in note:
        st = "not filled"
    elif x.get("phase") == "noprice":
        st = "no open price"
    else:
        st = str(x.get("phase") or "")
    gross = fnum(x.get("gross"))
    ch = fnum(x.get("ch"))
    if real and entry and ex and q:
        gross = (ex - entry) * q * side
        ch = (net - gross) * -1 if net is not None else None
    return dict(date=ds, mode=mode, leg=x.get("i", ""), stock=x.get("sym", ""),
                pot=(pots_tag(x).strip(" []") if x.get("pots") else PART_TXT.get(x.get("part"), "")),
                rank=x.get("rank", "") or "", forecast=f2(x.get("pred"), 3), gap906=f2(x.get("gap")),
                px906=f2(x.get("px")), limit=f2(x.get("limit")), qty=q or "", size_rs=f2(x.get("size_rs"), 0),
                open915=f2(op), status=st, entry=f2(entry),
                fill_vs_open_pct=f2(-side * (entry - op) / op * 100, 3) if op and entry else "",
                stop_trigger=f2(x.get("sl_trigger") or x.get("stop")), target=f2(x.get("target")),
                exit_reason=why, exit_px=f2(ex), exit_time=x.get("t_out", ""),
                exit_vs_plan_pct=f2(side * (ex - ref) / ref * 100, 3) if ex and ref else "",
                gross_rs=f2(gross, 0), charges_rs=f2(ch, 0), net_rs=f2(net, 0),
                net_pct=f2(net / (q * entry) * 100, 3) if net is not None and q and entry else "",
                notes=(note + (" | " + str(x.get("tg_bot")) if x.get("tg_bot") else ""))[:200])


def skip_row(ds, mode, t):
    return dict(date=ds, mode=mode, stock=str(t).split(":")[0].split(" ")[0], status="skipped", notes=str(t)[:200])


def track_stats(mode):
    """v6.0: (trades, won, average net % a trade or None, total Rs) of the traded lines of one mode"""
    try:
        with open(TRACKF) as fh:
            T = [r for r in csv.DictReader(fh) if r.get("mode") == mode and r.get("status") == "traded"]
    except Exception:
        T = []
    nets = [fnum(r.get("net_rs")) or 0.0 for r in T]
    pcts = [v for v in (fnum(r.get("net_pct")) for r in T) if v is not None]
    return len(T), sum(1 for v in nets if v > 0), (sum(pcts) / len(pcts) if pcts else None), sum(nets)


# ---- PRACTICE: a dry run follows each would-be trade to its exit on live prices
def mn_prac_open(ds):
    """v6.0: the day's practice state while a practice leg is still followed (None: none)"""
    S = st_load(ds, "money")
    if S.get("mode") == "dry" and S.get("phase") != "closed" and any(
            x.get("phase") == "sim" for x in S.get("legs") or []):
        return S
    return None


def mn_prac_close(S, x, p, why):
    """v6.0 practice: a would-be leg closed on paper at price p - a target fills at the target (a resting order), a
    stop at its trigger or worse, every other exit at p; 0.05% slippage except on the target; Angel One's charges"""
    side, q, a = int(x["side"]), int(x["qty"]), float(x["entry"])
    if why == "target":
        out = float(x["target"])
    else:
        if why == "stop-loss":
            stp = float(x["stop"])
            p = max(stp, p) if side < 0 else min(stp, p)
        out = p * (1 - side * EST_SLIP)
    gross = (out - a) * q * side
    ch = charges(q * out, q * a) if side < 0 else charges(q * a, q * out)
    x.update(phase="closed", exit_reason=why, exit_px=round(out, 4), t_out=f"{now():%H:%M:%S}", gross=round(gross, 2),
             ch=round(ch, 2), net=round(gross - ch, 2))
    log(f"  practice {x['sym']}: {why} at {out:.2f} -> Rs{gross - ch:+,.0f} after charges")


def mn_prac_book(S, px):
    """v6.0 practice: the day's money now (closed legs + open legs at the last price less closing costs) or None"""
    tot = 0.0
    for x in S.get("legs") or []:
        if x.get("phase") == "closed" and x.get("entry"):
            tot += float(x.get("net") or 0)
        elif x.get("phase") == "sim":
            p = px.get(x["sym"]) or 0.0
            if p <= 0:
                return None
            side, q, a = int(x["side"]), int(x["qty"]), float(x["entry"])
            out = p * (1 - side * EST_SLIP)
            tot += (out - a) * q * side - (charges(q * out, q * a) if side < 0 else charges(q * a, q * out))
    return tot


def mn_prac_start(B, ds, c, ok, cash, cap, kite, rec, head, notes, soff, pcash):
    """v6.0 PRACTICE from 9:15:03: a would-be leg is in at the 9:15 open if that is at or above its limit (a short),
    with the real legs' exits from that price; the 9:15 message as before; then followed to its exit"""
    sp, tp = float(c.get("money_stop_pct") or 5), float(c.get("money_target_pct") or 3)
    opens = {}
    for k in range(3):
        need = [x for x in ok if not opens.get(x["sym"])]
        if not need:
            break
        try:
            QO = aquote_many(B, [x["tok"] for x in need])
        except Exception:
            QO = {}
        for x in need:
            op = (QO.get(str(x["tok"])) or {}).get("open") or 0.0
            if op <= 0:
                try:
                    op = aquote(B, x["tok"]).get("open") or 0.0
                except Exception:
                    op = 0.0
            if op > 0:
                opens[x["sym"]] = op
        if len(opens) < len(ok) and k < 2:
            nap(5)
    legs, res, shres = [], [], []
    for i, x in enumerate(ok):
        op = opens.get(x["sym"]) or 0.0
        fill = op > 0 and (op >= x["limit"] if x["side"] < 0 else op <= x["limit"])
        L = dict(i=i, sym=x["sym"], tok=x["tok"], side=x["side"], px=x["px"], gap=x["gap"], limit=x["limit"],
                 qty=int(x["qty"]), size_rs=round(float(x.get("size_rs") or 0), 2), pred=x.get("pred"),
                 rank=x.get("rank"), part=x.get("part") or "", open915=op,
                 **({"pots": {p: round(float(v), 2) for p, v in x["pots"].items()}} if x.get("pots") else {}))
        if fill:                                          # the stop and the target on the price step, as real orders
            tk, rd = max(table_tick(op), 0.05), "up" if x["side"] < 0 else "down"
            L.update(phase="sim", entry=op, stop=rt(op * (1 - x["side"] * sp / 100), tk, rd),
                     target=rt(op * (1 + x["side"] * tp / 100), tk, rd), t_in=f"{now():%H:%M:%S}")
        else:
            L.update(phase="nofill" if op > 0 else "noprice",
                     note="not filled: opened beyond the limit" if op > 0 else "opening price not known")
        legs.append(L)
        res.append(f"{x['sym']} opened {op:.2f} -> " + ("would have FILLED" if fill else "would NOT have filled"
                                                         if op > 0 else "not known"))
        shres.append(f"{x['sym']} {EM['ok']} would fill (opened {op:.2f})" if fill else
                     f"{x['sym']} {EM['no']} would not fill (opened {op:.2f})" if op > 0 else
                     f"{x['sym']}: opening price not known")
    dp = mn_daystop(c)
    S = dict(date=ds, kind="money", mode="dry", phase="open", account=cash, base=cap, practice_money=pcash, sp=sp, tp=tp,
             exit_at=mn_exit_at(c), daystop_pct=dp, daystop_rs=round(dp / 100 * cap, 2), skipped=list(notes),
             shield_off=soff, legs=legs)
    st_save(ds, S)
    rec["notes"] = "; ".join(res)
    slog(rec)
    eh, em = S["exit_at"]
    sim = [x for x in legs if x.get("phase") == "sim"]
    say(f"{head}: " + "; ".join(res) + (f" | followed to the exit: stop {sp:g}% / target {tp:g}% / day stop {dp:g}% / "
                                        f"out by {eh}:{em:02d}" if sim else ""),
        short=lambda: f"{EM['prac']} Money practice at 9:15:\n" + "\n".join(shres) + (
            f"\nFollowed to the exit (stop {sp:g}% / target {tp:g}% / out {eh}:{em:02d}) - the result comes after"
            if sim else ""))
    return mn_prac_watch(B, ds, S, kite)


def mn_prac_watch(B, ds, S, kite):
    """v6.0 PRACTICE: the would-be legs on live prices every 3 s until each is out (stop / target / the day stop /
    the exit time / the kill switch), then the day's practice line"""
    seen, last_save = {"d": 0}, now()
    dsr = float(S.get("daystop_rs") or 0)
    while True:
        legs = [x for x in S["legs"] if x.get("phase") == "sim"]
        if not legs:
            break
        eh, em = S.get("exit_at") or (14, 0)
        why_all = ("kill switch" if killed() else "day stop" if S.get("daystop_hit") else
                   f"{eh}:{em:02d} exit" if now() >= at(eh, em) else None)
        px = st_prices(B, legs, kite)
        if why_all:
            for x in legs:
                p = px.get(x["sym"]) or float(x.get("last_px") or 0) or float(x["entry"])
                mn_prac_close(S, x, p, why_all)
            break
        for x in legs:
            p = px.get(x["sym"]) or 0.0
            if p <= 0:
                continue
            side = int(x["side"])
            if side * (float(x["stop"]) - p) >= 0:
                mn_prac_close(S, x, p, "stop-loss")
            elif side * (p - float(x["target"])) >= 0:
                mn_prac_close(S, x, p, "target")
        if dsr > 0 and not S.get("daystop_hit"):
            v = mn_prac_book(S, px)
            seen["d"] = seen["d"] + 1 if v is not None and v <= -dsr else 0
            if seen["d"] >= 2:
                S["daystop_hit"], S["daystop_at"] = f"{now():%H:%M:%S}", round(v)
                st_save(ds, S)
                log(f"  practice DAY STOP: the day is at Rs{v:+,.0f} (the limit -Rs{dsr:,.0f}) - every practice leg closes")
                continue
        if (now() - last_save).total_seconds() >= 30:
            st_save(ds, S)
            last_save = now()
        nap(POLL)
    st_save(ds, S)
    return mn_prac_end(ds, S)


def mn_prac_end(ds, S):
    """v6.0 practice: the day's lines -> money_track.csv and money_log.csv, one Telegram message"""
    if S.get("phase") == "closed":
        return ""
    S["phase"] = "closed"
    st_save(ds, S)
    legs = S.get("legs") or []
    tr = [x for x in legs if x.get("entry") and x.get("phase") == "closed"]
    net = sum(float(x.get("net") or 0) for x in tr)
    track_save(ds, "dry", [track_row(ds, S, x, "dry") for x in legs] + [skip_row(ds, "dry", t) for t in
                                                                         S.get("skipped") or []])
    pct = (lambda x: float(x.get("net") or 0) / max(int(x["qty"]) * float(x["entry"]), 1.0) * 100)
    slog(dict(_kind="money", date=ds, mode="dry", legs=" ".join(f"SHORT:{x['sym']}:{x.get('phase')}" if x["side"] < 0
                                                                else f"BUY:{x['sym']}:{x.get('phase')}" for x in legs),
              filled=len(tr), net_rs=f"{net:.0f}",
              notes=("practice: " + "; ".join(f"{x['sym']} {x.get('exit_reason')} {float(x.get('net') or 0):+.0f}"
                                              for x in tr) + (f"; day stop {S['daystop_hit']}" if S.get("daystop_hit")
                                                              else "")) if tr else "practice: nothing filled"))
    if not tr:
        return ""
    n, won, avg, tot = track_stats("dry")
    say(f"MONEY PRACTICE {ds}: day done - Rs{net:+,.0f} after charges (" + ", ".join(
        f"{x['sym']} {x.get('exit_reason')} at {float(x.get('exit_px') or 0):.2f} {x.get('t_out', '')} "
        f"Rs{float(x.get('net') or 0):+,.0f} ({pct(x):+.2f}%)" for x in tr) + ")" +
        (f" | day stop at {S['daystop_hit']}" if S.get("daystop_hit") else "") +
        f" | practice so far: {n} trades, {won} won" + (f", avg {avg:+.2f}% a trade" if avg is not None else "") +
        f", Rs{tot:+,.0f}",
        short=lambda: f"{EM['prac']} Practice today (no real orders): {pnl(net)}\n" + "\n".join(
            f"{x['sym']}: {why_txt(x.get('exit_reason'))} {inr(float(x.get('net') or 0), sign=True)} ({pct(x):+.2f}%)"
            for x in tr) + (f"\nDay loss limit hit at {S['daystop_hit']}" if S.get("daystop_hit") else "") +
        f"\nPractice so far: {n} trades, {won} won" + (f", avg {avg:+.2f}% a trade" if avg is not None else ""))
    return ""


# ---- REAL money: both exit orders at the exchange
def fills_known(B, oid):
    """v6.0: an order's fills from Angel One's trade book -> (shares, average, readable)"""
    try:
        r = B.call("tradeBook") or {}
        if r.get("status") is False:
            return 0, 0.0, False
        rows = r.get("data") or []
    except Exception:
        return 0, 0.0, False
    n, v = 0, 0.0
    for t in rows:
        if str(t.get("orderid")) == str(oid):
            k = int(float(t.get("fillsize") or 0))
            n, v = n + k, v + k * (fnum(t.get("fillprice")) or 0.0)
    return n, (v / n if n else 0.0), True


def kill_count(B, oid, variety):
    """v6.0: an exit order cancelled until final -> (status, shares filled, average). The order list unreadable ->
    the trade book counts its fills (V30: an unreadable list is not 'nothing filled'): status 'unread', or 'unknown'
    when the trade book cannot be read either"""
    o = B.kill(oid, variety)
    if o is not None:
        n, a = filled(o)
        if B.st(o) == "complete" and n == 0:
            n, a, _ = fills_known(B, oid)
        return B.st(o) or "unknown", n, a
    n, a, ok = fills_known(B, oid)
    return ("unread" if ok else "unknown"), n, a


def exits_kill(B, x):
    """v6.0: the leg's exit orders (the target order first, then the stop) cancelled until final -> [(kind, order id,
    status, shares filled, average)]"""
    R = []
    for kind, key, var in (("target", "tg_oid", "NORMAL"), ("stop", "sl_oid", "STOPLOSS")):
        if x.get(key):
            s, n, a = kill_count(B, x[key], var)
            R.append((kind, str(x[key]), s, n, a))
    return R


def mn_exits_fills(B, ds, S, x, inst, kite, R, why):
    """v6.0: the leg's exit orders are cancelled or final (R from exits_kill) and what they filled is counted: a full
    fill ends the leg ('target' / 'stop-loss order filled'); BOTH filled (a fast market) -> the extra shares are closed
    at once; part filled -> counted, the rest stays open with no exit order -> 'done' | 'open' | 'unknown' (neither the
    order list nor the trade book readable: nothing changed)"""
    sym, side, q = x["sym"], x["side"], int(x["qty"])
    if any(r[2] == "unknown" for r in R):
        return "unknown"
    for kind, oid, s, n, a in R:
        if s not in DONE and s != "unread":
            say(f"LIVE ALERT {sym}: the {kind} order {oid} could not be cancelled ('{s}') - the bot counts what it filled; "
                f"CHECK THE ANGEL ONE APP and cancel it if it is still open")
    n_t = sum(r[3] for r in R)
    v_t = sum(r[3] * r[4] for r in R)
    for k in ("tg_oid", "sl_oid", "tg_px"):
        x.pop(k, None)
    if n_t <= 0:
        x["phase"] = "entered"
        st_save(ds, S)
        return "open"
    full = [r[0] for r in R if r[2] == "complete" or r[3] >= q]
    reason = "target" if "target" in full else "stop-loss order filled" if "stop" in full else why
    if n_t < q:
        x.update(out_n=int(x.get("out_n") or 0) + n_t, out_v=float(x.get("out_v") or 0) + v_t, qty=q - n_t,
                 phase="entered")
        st_save(ds, S)
        log(f"  {sym}: the exit orders filled {n_t} of {q} shares - {q - n_t} still open")
        return "open"
    avg = avg_all = v_t / n_t
    if n_t > q:                                            # both filled: the extra shares the other way, closed at once
        extra = n_t - q
        say(f"LIVE ALERT {sym}: BOTH exit orders filled ({n_t} shares for a leg of {q}) - closing the {extra} extra "
            f"shares now", short=f"{EM['warn']} {sym}: both exit orders filled - closing {extra} extra shares now")
        en, ea = close_out(B, sym, x["tok"], -side, extra, tick_of(inst or {}, sym, avg_all), kite,
                           "both exit orders filled")
        avg = (v_t - en * ea - (extra - en) * avg_all) / q    # the leg's own exit price once the extra shares went back
        x["extra_net"] = -(charges(en * avg_all, en * ea) if side < 0 else charges(en * ea, en * avg_all)) if en else 0.0
        x["note"] = (str(x.get("note") or "") + f" both exit orders filled: {en} of {extra} extra shares closed").strip()
        if len(full) > 1:
            reason = "both exit orders filled"
    st_leg_done(B, ds, S, x, reason, avg, q)
    return "done"


def mn_target_gone(B, ds, S, x, inst, kite, o):
    """v6.0 dual: the target order was cancelled or rejected (by Angel One / the exchange, not the bot): what it filled
    is counted (the stop order then fitted to the shares left), and the bot closes at the target price itself from now
    on - no new target order (no loop)"""
    sym, s = x["sym"], B.st(o) or "gone"
    n, a = filled(o)
    oid = str(x.get("tg_oid") or "")
    if n > 0:
        x.pop("tg_oid", None)
        R = [("target", oid, s, n, a)] + exits_kill(B, x)
        r = mn_exits_fills(B, ds, S, x, inst, kite, R, "target")
        if r == "unknown":
            x["tg_oid"] = oid                              # asked again at the next check
            st_save(ds, S)
            return None
        if r == "done":
            return r
    x["tg_bot"] = f"target order {s}" + (f" ({str((o or {}).get('text'))[:80]})" if (o or {}).get("text") else "")
    x.pop("tg_oid", None)
    x.pop("tg_px", None)
    st_save(ds, S)
    if not x.get("sl_oid"):                                # the rest has no exit order now: a stop at once
        res, o2 = st_place_stop(B, ds, S, x, inst, then="closing the leg")
        if res == "filled":
            k, a2 = filled(o2)
            return st_leg_done(B, ds, S, x, "stop-loss order filled", a2, k)
        if res != "ok":
            return st_exit_leg(B, ds, S, x, inst, kite, "no stop order")
    say(f"LIVE MONEY {sym}: the target order is {s} ({x['tg_bot']}) - the stop-loss order stays at the exchange; the bot "
        f"closes at the target price itself", short=f"{EM['warn']} {sym}: target order {s} - the stop-loss stays, the "
                                                    f"bot closes at the target itself")
    return "bot"


def mn_add_target(B, ds, S, x, inst, kite):
    """v6.0 dual: the target order (a LIMIT at the target) goes to the exchange BESIDE the stop-loss order: both wait
    there, the first to fill wins and the other is cancelled at the next check (3 s). Not taken by Angel One -> the
    stop stays and the bot closes at the target price itself (x['tg_bot']); never two target orders"""
    sym, tok, side = x["sym"], x["tok"], x["side"]
    tgt = float(x["target"])
    lim = rt(tgt, tick_of(inst, sym, tgt), "up" if side < 0 else "down")
    x["tg_tries"] = int(x.get("tg_tries") or 0) + 1
    st_save(ds, S)
    oid, why = B.place(ticket(sym, tok, "BUY" if side < 0 else "SELL", int(x["qty"]), lim))
    o = B.wait(oid, ("open", "complete"), 10) if oid else None
    s = B.st(o)
    if oid and o is not None and s not in ("open", "complete") and s not in DONE:   # neither working nor final
        o = B.kill(oid, "NORMAL") or o
        s = B.st(o)
        if s not in DONE:
            say(f"LIVE ALERT {sym}: the target order {oid} is '{s}' and could not be cancelled - the bot watches it; "
                f"check the Angel One app")
    if oid and s in ("cancelled", "rejected"):
        x["tg_oid"] = oid
        return mn_target_gone(B, ds, S, x, inst, kite, o)
    if oid:
        x.update(tg_oid=oid, tg_px=lim)
        st_save(ds, S)
        sj_save(dict(leg_row(ds, S, x), status="OPEN", notes=f"target order {oid} at {lim:.2f} beside the stop-loss "
                                                             f"order {x.get('sl_oid', '')}"))
        log(f"  {sym}: target order {oid} ({'BUY' if side < 0 else 'SELL'} {x['qty']} at {lim:.2f}) waits beside the "
            f"stop-loss order {x.get('sl_oid')}")
        if s == "complete":
            mn_exits_fills(B, ds, S, x, inst, kite, exits_kill(B, x), "target")
        return "ok"
    x["tg_bot"] = f"target order not taken: {str(why or s)[:120]}"
    st_save(ds, S)
    say(f"LIVE MONEY {sym}: Angel One did not take the target order ({x['tg_bot']}) - the stop-loss order stays at the "
        f"exchange; the bot closes at the target price itself",
        short=f"{EM['warn']} {sym}: target order refused - the stop-loss stays, the bot closes at the target itself")
    return "bot"


def mn_dual_step(B, ds, S, x, inst, kite, book):
    """v6.0 dual: a leg with both exit orders at the exchange - one filled -> the other cancelled at once and the leg
    done; the target order gone -> mn_target_gone -> True if the leg was dealt with in this check"""
    o_t = book.get(str(x.get("tg_oid")))
    o_s = book.get(str(x.get("sl_oid"))) if x.get("sl_oid") else None
    s_t, s_s = B.st(o_t), B.st(o_s)
    if s_t == "complete" or s_s == "complete":
        mn_exits_fills(B, ds, S, x, inst, kite, exits_kill(B, x),
                       "target" if s_t == "complete" else "stop-loss order filled")
        return True
    if s_t in ("cancelled", "rejected"):
        mn_target_gone(B, ds, S, x, inst, kite, o_t)
        return True
    return False


def mn_review(c, T):
    """v6.0, the REVIEW lines (1 false alarm in 20 for a bot that works as tested): the average real trade (net % of its
    money) under -0.65% over the last 15 trades, -0.34% over 30 or -0.05% over 60 -> '' or why"""
    if not on_off(c, "money_review"):
        return ""
    pct = []
    for r in T:
        q, a, v = fnum(r.get("qty")), fnum(r.get("entry_avg")), fnum(r.get("net_rs"))
        if q and a and v is not None:
            pct.append(v / (q * a) * 100)
    try:
        lines = [(int(n), float(lim)) for n, lim in (c.get("money_review_lines") or [])]
    except (TypeError, ValueError):
        lines = []
    for n, lim in sorted(lines or [(15, -0.65), (30, -0.34), (60, -0.05)], reverse=True):
        if n > 0 and len(pct) >= n:
            avg = sum(pct[-n:]) / n
            if avg < lim:
                return (f"the last {n} real trades averaged {avg:+.2f}% a trade (the review line: under {lim:+.2f}% "
                        f"after {n} trades)")
    return ""


def track_report():
    """v6.0: 'python3 live_trader.py money track' - the practice and real signals so far (read-only)"""
    try:
        with open(TRACKF) as fh:
            rows = list(csv.DictReader(fh))
    except Exception:
        rows = []
    print(f"MONEY TRACK {VERSION} {now():%Y-%m-%d %H:%M} - data/live/money_track.csv ({len(rows)} lines)")
    for mode, name in (("dry", "PRACTICE (no real orders)"), ("real", "REAL MONEY")):
        R = [r for r in rows if r.get("mode") == mode]
        if not R:
            print(f"  {name}: nothing yet")
            continue
        T = [r for r in R if r.get("status") == "traded"]
        n, won, avg, tot = track_stats(mode)
        print(f"  {name}: {len({r['date'] for r in R})} days, {n} trades, {won} won, Rs{tot:+,.0f}" +
              (f", avg {avg:+.2f}% a trade" if avg is not None else ""))
        ex = {}
        for r in T:
            k = why_txt(r.get("exit_reason"))
            ex[k] = ex.get(k, 0) + 1
        if ex:
            print("    exits: " + ", ".join(f"{k} {v}" for k, v in sorted(ex.items(), key=lambda z: -z[1])))
        picks = [r for r in R if r.get("status") in ("traded", "not filled", "refused")]
        print(f"    in at the 9:15 open: {len(T)} of {len(picks)} orders" + (
            f" ({sum(1 for r in R if r.get('status') == 'refused')} refused by Angel One)" if mode == "real" else ""))
        fv = [v for v in (fnum(r.get("fill_vs_open_pct")) for r in T) if v is not None]
        if mode == "real" and fv:
            print(f"    fills vs the 9:15 open: average {sum(fv) / len(fv):+.3f}% (+ = better)")
        sv = [v for v in (fnum(r.get("exit_vs_plan_pct")) for r in T if "stop" in str(r.get("exit_reason")).lower())
              if v is not None]
        if sv:
            print(f"    stop exits vs the stop price: average {sum(sv) / len(sv):+.3f}% (+ = better), worst {min(sv):+.3f}%")
        sk = [r for r in R if r.get("status") == "skipped"]
        if sk:
            print(f"    passed over at 9:06: {len(sk)} (watch list "
                  f"{sum(1 for r in sk if 'watch list' in str(r.get('notes')))}, price band "
                  f"{sum(1 for r in sk if 'price limit' in str(r.get('notes')))}, other "
                  f"{sum(1 for r in sk if 'watch list' not in str(r.get('notes')) and 'price limit' not in str(r.get('notes')))})")
        for r in T[-8:]:
            print(f"    {r['date']} {r.get('stock', ''):<12} in {r.get('entry', ''):>8} (open {r.get('open915', ''):>8}) "
                  f"out {r.get('exit_px', ''):>8} {r.get('exit_time', ''):>8} {why_txt(r.get('exit_reason')):<16} "
                  f"Rs{r.get('net_rs') or '0':>6} ({r.get('net_pct') or '':>6}%)")
    print("  The 3-year test (Shield 3, 2 legs): 74% of trades won, about +0.39% a trade at Rs30k legs (about +0.3% at "
          "Rs15k legs: higher charges). 30 trading days = about 24 trades, and anything from -6% to +23% of the account "
          "is normal then - judge the fills and the exits, not the profit.")


# ---------------------------------------------------------------- the order drill
def drill_ok():
    try:
        with open(DRILLF) as fh:
            return bool(json.load(fh).get("passed"))
    except Exception:
        return False


def flatten_one(B, sym, tok, side, n, tick):
    """close an accidental drill fill with a marketable limit"""
    try:
        q = B.quote(tok)
        ref = (q["bid"] if side == "SELL" else q["ask"]) or q["ltp"]
        px = rt(ref * (0.99 if side == "SELL" else 1.01), tick, "down" if side == "SELL" else "up")
        oid, _ = B.place(ticket(sym, tok, side, n, px))
        o = B.wait(oid, ("complete",), 10) if oid else None
        if B.st(o) == "complete":
            return True
        if oid:
            B.kill(oid, "NORMAL")
    except Exception:
        pass
    say(f"LIVE ALERT drill: a test order FILLED and could not be closed - close {n} {sym} in the Angel One app")
    return False


def drill(B=None, inst=None, auto=False):
    t = now()
    if not auto and not os.environ.get("DRILL_ANYTIME") and (
            t.weekday() >= 5 or f"{t:%Y-%m-%d}" in HOLIDAYS or not at(9, 16) <= t <= at(15, 0)):
        sys.exit("run the drill in market hours: 9:16-15:00 on a trading day")
    os.makedirs(OUT, exist_ok=True)
    print("=" * 100)
    print(f"ORDER DRILL {t:%Y-%m-%d %H:%M} - REAL orders that cannot fill (far from the price), each checked and cancelled")
    print("=" * 100, flush=True)
    res, ok = [], True
    try:
        B = B or Broker(get_api())
        cash = B.cash()
    except Exception as e:
        print(f"  Angel One login / funds: FAILED - {e}")
        return drill_end([("login", False, str(e)[:150])], {})
    print(f"  Angel One login OK | available cash Rs{cash:,.0f}")
    inst = inst or instruments()
    sym = os.environ.get("DRILL_SYM", "SBIN")
    if sym not in inst:
        return drill_end([("instrument", False, f"{sym} not found")], {}, cash)
    tok = inst[sym][0]
    try:
        q = B.quote(tok)
    except Exception as e:
        return drill_end([("price", False, str(e)[:150])], {}, cash)
    ltp = q["ltp"]
    if ltp <= 0:
        return drill_end([("price", False, "no price from Angel One")], {}, cash)
    tick = tick_of(inst, sym, ltp * 1.03)
    uc = rt(q["uc"], tick, "down") if q["uc"] else 1e18
    lc = rt(q["lc"], tick, "up") if q["lc"] else 0
    print(f"  test stock {sym}: price {ltp:.2f}, tick {tick:.2f}, band {lc if lc else '-'}..{uc if uc < 1e17 else '-'}")
    trig = min(rt(ltp * 1.03, tick, "up"), round(uc - tick, 2))
    tests = [("1 BUY 1 share, limit 3% under the price", ticket(sym, tok, "BUY", 1, max(rt(ltp * 0.97, tick, "down"), lc)),
              "NORMAL", ("open",)),
             ("2 SHORT-SELL 1 share, limit 3% over the price", ticket(sym, tok, "SELL", 1, min(rt(ltp * 1.03, tick, "up"), uc)),
              "NORMAL", ("open",)),
             ("3 STOP-LOSS BUY 1 share, trigger 3% over the price",
              ticket(sym, tok, "BUY", 1, min(rt(trig * 1.005, tick, "up"), uc), trigger=trig), "STOPLOSS", ("trigger pending",))]
    for name, p, variety, want in tests:
        oid, why = B.place(p)
        if not oid:
            res.append((name, False, f"Angel One refused it: {why}"))
            ok = False
            break
        o = B.wait(oid, want, 8)
        s = B.st(o)
        if s == "complete":
            n, avg = filled(o)
            flatten_one(B, sym, tok, "SELL" if p["transactiontype"] == "BUY" else "BUY", n, tick)
            res.append((name, False, f"it FILLED at {avg:.2f} (the price moved 3% in seconds) - closed again"))
            ok = False
            break
        if s not in want:
            o = B.kill(oid, variety)
            res.append((name, False, f"status '{s}' ({(o or {}).get('text', '')})"))
            ok = False
            break
        o2 = B.kill(oid, variety)
        s2 = B.st(o2)
        if s2 == "complete":
            n, avg = filled(o2)
            flatten_one(B, sym, tok, "SELL" if p["transactiontype"] == "BUY" else "BUY", n, tick)
            res.append((name, False, f"it FILLED at {avg:.2f} while cancelling - closed again"))
            ok = False
            break
        if s2 != "cancelled":
            res.append((name, False, f"placed ({s}) but cancel gave '{s2}' - CHECK THE ANGEL ONE APP"))
            ok = False
            break
        res.append((name, True, f"order {oid}: '{s}', then cancelled"))
    info = {}
    if ok:
        try:
            c = cfg()
            qty = max(1, int(max(base_money(c, cash), 1000.0) * float(c["leverage"]) / ltp))
            need = B.margin(tok, qty, ltp, "SELL")
            info["leverage"] = f"{qty * ltp / need:.2f}x" if need > 0 else "unknown"
            info["margin"] = f"Rs{need:,.0f} for a Rs{qty * ltp:,.0f} short of {sym}" if need > 0 else ""
        except Exception as e:
            info["leverage"] = f"unknown ({str(e)[:60]})"
    try:
        n = B.netqty(sym)
        res.append(("4 position after the drill", n == 0, f"net {n} shares of {sym}"))
    except Exception as e:
        res.append(("4 position after the drill", False, str(e)[:100]))
    return drill_end(res, info, cash)


def drill_end(res, info, cash=0.0):
    passed = len(res) >= 4 and all(r[1] for r in res)
    for name, good, msg in res:
        print(f"  {'OK  ' if good else 'FAIL'} {name}: {msg}")
    if info:
        c = cfg()
        print(f"  Angel One margin for a short of Rs{max(base_money(c, cash), 1000.0) * float(c['leverage']):,.0f}: "
              f"{info.get('margin', '')} -> leverage {info.get('leverage')}")
    with open(DRILLF, "w") as fh:
        json.dump({"passed": passed, "when": f"{now():%Y-%m-%d %H:%M}", "cash": cash, "results": res, **info}, fh, indent=1)
    txt = ("ORDER DRILL PASSED: Angel One accepted, showed and cancelled every test order from this server - real "
           "trading can start at the 9:20 pick." if passed else
           "ORDER DRILL FAILED - no real trading until it passes (the live run tries again next trading day at 9:16). "
           "Send me the lines above.")
    print("\n" + txt, flush=True)
    tg(txt + "\n" + "\n".join(f"{'OK' if g else 'FAIL'} {n}: {m}" for n, g, m in res))
    return passed


# ---------------------------------------------------------------- status / check
def status():
    c = cfg()
    ds = f"{now():%Y-%m-%d}"
    S = sload(ds)
    print(f"LIVE TRADER {VERSION} status {now():%Y-%m-%d %H:%M}")
    print(f"  settings: {'ON' if c.get('enabled') else 'OFF'}, " + settings_text(c))
    pk, lim = peak_seen(), float(c.get("max_drawdown_pct") or 0)
    if pk > 0 and lim > 0:
        print(f"  account high so far Rs{pk:,.0f} -> no new trades below Rs{pk * (1 - lim / 100):,.0f}")
    left = int(c.get("proof_trades") or 0) - n_real()
    if left > 0:
        print(f"  next real trade: proof trade at 1x ({left} to go)")
    try:
        with open(DRILLF) as fh:
            d = json.load(fh)
        print(f"  order drill: {'PASSED' if d.get('passed') else 'FAILED'} ({d.get('when')})")
    except Exception:
        print("  order drill: not run yet (the live run does it at 9:16 on the next trading day)")
    print(f"  kill switch: {'ON - no new trades' if os.path.exists(STOPF) else 'off'}"
          f"{' | paper bot STOPPED (/stop)' if os.path.exists(PAPER_STOP) else ''}")
    mode, why = pre_mode(c, latch=False)
    print(f"  pre-open 9:06 trade: {mode.upper()} - {why}")
    if mode != "off":
        k = int(c.get("pre_proof_trades") or 0) - n_pre()
        print(f"    real pre-open trades so far: {n_pre()}" + (" (the next one is the 1x proof trade)" if k > 0 else ""))
        for r in plog_rows()[-5:]:
            print(f"    {r.get('date')} {r.get('mode', ''):<4} {r.get('stock', ''):<12} 9:06 {r.get('price_906', ''):>9} "
                  f"limit {r.get('limit', ''):>9} x{r.get('qty', '')} {r.get('status', ''):<12} {r.get('notes', '')[:70]}")
    sm = steady_mode(c)
    print(f"  STEADY: {sm[0].upper()} - {sm[1]}")
    T = st_load(ds)
    for x in T.get("legs") or []:
        print(f"    today {SIDE_TXT.get(x.get('side'), '?'):<5} {x.get('sym', ''):<12} {x.get('phase', ''):<9} "
              f"{x.get('qty0') or x.get('qty_ordered', '')} in {x.get('entry_avg', '')} out {x.get('exit_avg', '')} "
              f"{x.get('exit_reason', '') or x.get('note', '')}"[:150])
    SJ = sj_load()
    if SJ:
        print(f"    Steady days so far: {n_steady()}, total Rs{steady_net():+,.0f} after charges")
        for r in SJ[-6:]:
            print(f"    {r['date']} {r.get('side', ''):<5} {r.get('stock', ''):<12} {r.get('qty', ''):>5} in "
                  f"{r.get('entry_avg', ''):>9} out {r.get('exit_avg', ''):>9} {r.get('exit_reason', ''):<22} "
                  f"Rs{r.get('net_rs') or '0':>7}")
    mm = money_mode(c)                                     # v5.7
    print(f"  MONEY MODE ({VERSION}): {mm[0].upper()} - {mm[1]} | " + (
          "two pots, Max+ and Shield 3 (see 'Pots' below)" if mn_pots(c) else
          f"growth {str(c.get('money_grow') or 'off').upper()}: "
          f"Rs{float(c.get('money_size') or 130000):,.0f} a trade, 2 half trades under "
          f"Rs{float(c.get('money_cushion') or 39000):,.0f}, one more for every Rs{float(c.get('money_step') or 39000):,.0f}"
          f" (up to {int(c.get('money_max_legs') or 5)})"))
    if mn_pots(c):                                       # v5.9 pots: the pots have their own sizes and forecast floors
        print(f"    exit: stop {float(c.get('money_stop_pct') or 5):g}%, target {float(c.get('money_target_pct') or 3):g}%, "
              f"out by {'%d:%02d' % tuple(mn_exit_at(c))}")
    else:
      print(f"    exit: stop {float(c.get('money_stop_pct') or 5):g}%, target {float(c.get('money_target_pct') or 3):g}%, out "
          f"by {'%d:%02d' % tuple(mn_exit_at(c))} | smart sizes {'ON' if mn_smart(c) else 'OFF'}" +
          (f" (the best pick gets more once the legs are bigger, from Rs7.8 lakh" +
           (f"; no pick with a forecast under {mn_minpred(c):g}%)" if mn_minpred(c) is not None else ")")
           if mn_smart(c) else ""))
    tw = tom_day(ds)
    print(f"    Safe TOM: turn-of-the-month rule {'ON' if mn_tom(c) else 'OFF'} (today: "
          f"{tw if tw else 'not a turn-of-the-month day'}) | up to {int(c.get('money_max_legs') or 20)} legs of "
          f"Rs{float(c.get('money_size') or 130000):,.0f}" + (", then bigger legs" if c.get("money_big_k", [20]) and
                                                                str(c.get("money_big_k")).strip().lower() != "off"
                                                                else " (bigger legs off)"))
    sl = 0.0 if mn_pots(c) else mn_sai60(c)              # v5.8 split (v5.9: not in pots mode)
    k2, cu2 = mn_legs(c, sl) if sl > 0 else (0, False)
    if mn_pots(c):                                       # v5.9 pots: the pots instead of the Sai 60 part
        print(pots_status(c))
    else:
        print("    Sai 60 part: " + (f"Rs{sl:,.0f} of the account every trading day ({k2} trade{'s' if k2 > 1 else ''} of about "
                                  f"Rs{mn_per_leg(c, sl, float(c['leverage']), k2, cu2):,.0f}, turn-of-the-month days too), on "
                                  f"stocks Safe TOM did not take; Safe TOM trades on the rest" if sl > 0 else
                                  "OFF - Safe TOM trades on all the money ('python3 live_trader.py money sai60 30000')"))
    wd = int(float(c.get("money_warn_days") or 0))       # v5.8 brake
    print("    Brake: " + (f"the last {wd} trading days - {float(c.get('money_warn_wins_pct') or 45):g}% or fewer winners, or "
                           f"a loss over {mn_lossp(c):g}% of the account -> practice mode + "
                           f"alert (from {int(c.get('money_warn_n') or 20)} trades since 'money on')" if wd > 0 else
                           f"the last {int(c.get('money_warn_n') or 20)} trades - {int(c.get('money_warn_wins') or 10)} or "
                           f"fewer winners, or under -Rs{float(c.get('money_warn_loss') or 10000):,.0f} (the v5.7 rule)"))
    print(f"    v6.0: legs of at least Rs{mn_min_leg(c):,.0f} | day stop " + (f"{mn_daystop(c):g}% of the morning's money"
          if mn_daystop(c) > 0 else "OFF") + " | exits: " + ("stop + target both at the exchange" if mn_dual(c) else
          "the v5.9 swap at +1%") + " | review lines " + ("ON" if on_off(c, "money_review") else "OFF") +
          " | NSE watch list skip " + ("ON" if on_off(c, "money_watch") else "OFF") + " | special-session skip " +
          ("ON" if on_off(c, "money_special") else "OFF"))
    n_, w_, a_, t_ = track_stats("dry")
    if n_:
        print(f"    practice so far: {n_} trades, {w_} won, Rs{t_:+,.0f}" + (f", avg {a_:+.2f}% a trade" if a_ is not None
              else "") + " ('python3 live_trader.py money track' for more)")
    MS = st_load(ds, "money")
    for x in MS.get("legs") or []:
        print(f"    today{' (practice)' if MS.get('mode') == 'dry' else ''} {SIDE_TXT.get(x.get('side'), '?'):<5} "
              f"{x.get('sym', ''):<12} {x.get('phase', ''):<9} {x.get('qty0') or x.get('qty_ordered') or x.get('qty', '')} "
              f"in {x.get('entry_avg') or x.get('entry', '')} out {x.get('exit_avg') or x.get('exit_px', '')} "
              f"{x.get('exit_reason', '') or x.get('note', '')}"[:170])
    MJ = sj_load(MJOUR)
    if MJ:
        print(f"    money trades so far: {n_money()}, total Rs{money_net():+,.0f} after charges")
        for r in MJ[-6:]:
            print(f"    {r['date']} {r.get('side', ''):<5} {r.get('stock', ''):<12} {r.get('qty', ''):>5} in "
                  f"{r.get('entry_avg', ''):>9} out {r.get('exit_avg', ''):>9} {r.get('exit_reason', ''):<22} "
                  f"Rs{r.get('net_rs') or '0':>7}")
    print(f"  today: {S.get('phase', 'no trade yet')}" + (f" - {S.get('stock')} {S.get('qty', '')} shares" if S else ""))
    J = jload()
    print(f"  live trades: {n_real()}, total Rs{total_net():+,.0f} after charges")
    for r in J[-8:]:
        print(f"    {r['date']} {r['status']:<14} {r.get('stock', ''):<12} {r.get('leverage', ''):>3}x {r.get('qty', ''):>5} "
              f"in {r.get('entry_avg', ''):>9} out {r.get('exit_avg', ''):>9} {r.get('exit_reason', ''):<22} "
              f"Rs{r.get('net_rs') or '0':>7}  {r.get('notes', '')[:60]}")


def settings_text(c):
    lev, red = float(c["leverage"]), float(c["red_leverage"])
    lim, mp, lossc = float(c.get("max_drawdown_pct") or 0), float(c.get("max_position") or 0), float(c.get("max_total_loss") or 0)
    return (("ALL the money in the account each morning (compounding)" if all_in(c) else f"capital Rs{float(c['capital']):,.0f}")
            + f": green pick {lev:g}x, red pick " + (f"{red:g}x" if red > 0 else "skipped") +
            f", first {int(c.get('proof_trades') or 0)} trade(s) at 1x, stop {float(c['stop_pct']):g}% / target "
            f"{float(c['target_pct']):g}%" + (f", no new trades after a {lim:g}% fall from the high" if lim > 0 else "") +
            (f", one trade at most Rs{mp:,.0f}" if mp > 0 else "") + (f", stops after a total loss of Rs{lossc:,.0f}" if lossc > 0 else ""))


def check():
    """read-only, no orders: is everything ready for the next trading day?"""
    c = cfg()
    ok = True
    print(f"LIVE TRADER {VERSION} check {now():%Y-%m-%d %H:%M} IST - read-only, no orders")
    print(f"  settings (data/live/live.json): {'ON' if c.get('enabled') else 'OFF'}, " + settings_text(c))
    B = None
    try:
        B = Broker(get_api())
        cash = B.cash()
        cap = base_money(c, cash)
        lev, red = float(c["leverage"]), float(c["red_leverage"])
        if all_in(c):
            print(f"  Angel One login: OK - cash Rs{cash:,.0f} -> a green pick would be Rs{cap * lev:,.0f}, a red pick "
                  f"Rs{cap * red:,.0f}" + ("   <- add money before 9:15 on the trading day" if cash < 1000 else ""))
        else:
            plan = float(c["capital"])
            print(f"  Angel One login: OK - cash Rs{cash:,.0f}" +
                  ("" if cash >= plan else f"   <- add Rs{plan - cash:,.0f} before 9:15 on the trading day (plan Rs{plan:,.0f})"))
    except Exception as e:
        ok = False
        print(f"  Angel One login: FAILED - {str(e)[:160]}")
    inst = instruments()
    real = sum(1 for v in inst.values() if v[1] > 0)
    print(f"  instrument list: {len(inst):,} NSE stocks" + (" (Angel One's list with tick sizes)" if real > 1000 else
                                                             " (fallback list)"))
    if len(inst) < 1000:
        ok = False
    if B is not None and "SBIN" in inst:
        try:
            print(f"  Angel One prices: OK (SBIN {B.quote(inst['SBIN'][0])['ltp']:.2f})")
        except Exception as e:
            ok = False
            print(f"  Angel One prices: FAILED - {str(e)[:120]}")
    print(f"  Kite: {'logged in' if kite_ok(get_kite()) else 'not logged in now (log in each trading day before 9:18)'}")
    ip, want = "", str(c.get("static_ip") or "")
    try:
        import requests
        ip = requests.get("https://api.ipify.org", timeout=10).text.strip()[:40]
    except Exception:
        pass
    if ip:
        same = ip == want
        if want and not same:
            ok = False
        print(f"  this server's internet address: {ip}" + ("" if not want else " = the static IP registered for SmartAPI"
                                                          if same else f"   <- NOT {want}, the static IP registered for "
                                                          f"SmartAPI: Angel One would refuse every order"))
    pt = f"{SAI}/paper_trader.py"
    h = hashlib.sha256(open(pt, "rb").read()).hexdigest()[:12] if os.path.exists(pt) else ""
    if not h:
        ok = False
    print("  paper bot: " + ("MISSING" if not h else "v1.5" if h == "29a302b4074d" else
                             f"installed (sha {h}; live trades use stop {float(c['stop_pct']):g}% / target "
                             f"{float(c['target_pct']):g}% whatever its version)"))
    try:
        with open(PAPER_J) as fh:
            J = list(csv.DictReader(fh))
        print(f"  paper journal: last day {J[-1].get('date')} {J[-1].get('status')} {J[-1].get('stock', '')}")
    except Exception:
        print("  paper journal: not readable")
    print(f"  order drill: {'passed' if drill_ok() else 'not passed yet - the live run does it at 9:16'}")
    mode, why = pre_mode(c, latch=False)
    print(f"  pre-open 9:06 trade: {mode} - {why}")
    sm = steady_mode(c)
    print(f"  STEADY (v5): {sm[0]} - {sm[1]}" + (" (the old 1-short pre-open trade does not run while Steady is on or dry)"
                                                  if sm[0] != "off" else ""))
    dp = float(c.get("steady_daystop_pct") or 0)
    if dp > 0:
        print(f"  day stop (v5.3): every Steady trade closes when the day is down {dp:g}% of the money traded (about "
              f"Rs{dp * 1000:,.0f} on Rs1 lakh), checked every 5 min")
    mpx = float(c.get("steady_min_price") or 0)
    print("  cheap stocks (v5.6): " + (f"Steady picks under Rs{mpx:g} at 9:06 are passed over" if mpx > 0 else
                                        "off - every pick can trade ('python3 live_trader.py minprice 20' switches it on)"))
    mm = money_mode(c)                                     # v5.7
    print(f"  MONEY MODE ({VERSION}): {mm[0]} - {mm[1]}" + (" (Steady, the old pre-open trade and the 9:20 trade do not run)"
                                                       if mm[0] != "off" else ""))
    if mn_pots(c):                                       # v5.9 pots
        print(pots_status(c).replace("    Pots (v5.9)", "  pots (v5.9)", 1))
    mp_ok = os.path.exists(f"{SAI}/money_paper.py") and os.path.exists(f"{MPICKS}/models.pkl")
    print("  money AI (money_paper.py): " + ("installed, models trained" if mp_ok else
                                             "NOT READY - money_paper.py or its models (data/money/models.pkl) missing"))
    if mm[0] != "off" and not mp_ok:
        ok = False
    try:
        has = "def early_file" in open(f"{SAI}/open_paper.py").read()
    except Exception:
        has = False
    print("  9:15 paper bot: " + ("writes the 9:06 pick at ~9:06 (open_paper v1.3+)" if has else
                                  "does NOT write the 9:06 pick yet (needs open_paper v1.3) - no pre-open trade until then"))
    print(f"  kill switch: {'ON' if os.path.exists(STOPF) else 'off'} | paper bot /stop: "
          f"{'ON - send /resume in Telegram' if os.path.exists(PAPER_STOP) else 'off'}")
    try:
        import subprocess
        cron = subprocess.run(["crontab", "-l"], capture_output=True, text=True, timeout=20).stdout
    except Exception:
        cron = ""
    act = [ln for ln in cron.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    off = t920_off(c)
    print("  9:20 trade (v5.4): " + ("OFF - only Steady trades real money" if off else
                                     "on - real money on a day Steady does not trade"))
    for key, name in (("live_trader.py live", "live run 9:01"), ("live_trader.py watchdog", "watchdog every 5 min"),
                      ("live_trader.py close", "close run 15:12"), ("angel_session.py", "Angel One login refresh"),
                      ("paper_trader.py live", "paper bot 8:30")):
        yes = any(key in ln for ln in act)
        need = not ((off or mm[0] != "off") and key == "paper_trader.py live")
        ok = ok and (yes or not need)
        print(f"  schedule - {name}: " + ("yes" if yes else "NO" if need else "off (not needed: the 9:20 trade is off)"))
    for key, name in (("open_paper.py morning", "9:15 paper bot 9:00 (the 9:06 pick)"),
                      ("preopen_drill.py", "pre-open drill 9:02 (stops once passed)")):
        print(f"  schedule - {name}: {'yes' if any(key in ln for ln in act) else 'no'}")
    for key, name in (("money_paper.py morning", "money AI 9:05 (the 9:06 list)"),        # v5.7
                      ("money_paper.py evening", "money AI 19:20 (paper results, price bands)"),
                      ("live_trader.py morning", "morning checks 8:30 / 8:50 / 9:00 (v6.0)")):
        yes = any(key in ln for ln in act)
        ok = ok and (yes or mm[0] == "off")
        print(f"  schedule - {name}: " + ("yes" if yes else "NO" if mm[0] != "off" else "no (money mode is off)"))
    print("ALL READY" if ok else "NOT READY - send me the lines above")
    return ok


def main(argv):
    mode = argv[1] if len(argv) > 1 else "status"
    if mode == "stop":
        os.makedirs(OUT, exist_ok=True)
        with open(STOPF, "w") as fh:
            fh.write(f"{now():%Y-%m-%d %H:%M}\n")
        return say("LIVE: kill switch ON - no new real trades; an open one is closed within a few seconds")
    if mode == "start":
        if os.path.exists(STOPF):
            os.remove(STOPF)
        if os.path.exists(PEAKF):
            os.remove(PEAKF)
        return say("LIVE: kill switch off - real trading allowed again (the account's high counts again from the next "
                   "morning's money)")
    if mode == "pre":
        v = (argv[2] if len(argv) > 2 else "").strip().lower()
        if v not in ("off", "dry", "auto"):
            sys.exit("use: python3 live_trader.py pre off | dry | auto")
        if os.path.exists(CFG) and not jread(CFG):
            sys.exit("data/live/live.json is not readable - nothing changed")
        d = jread(CFG)
        d["preopen"] = v
        os.makedirs(OUT, exist_ok=True)
        with open(CFG + ".tmp", "w") as fh:
            json.dump(d, fh, indent=1)
        os.replace(CFG + ".tmp", CFG)
        m, why = pre_mode(cfg(), latch=False)
        return say(f"LIVE: the pre-open trade is set to '{v}' -> {m.upper()}: {why}")
    if mode == "setup60":                                   # v6.0: the agreed settings (the outside review) in one go
        if os.path.exists(CFG) and not jread(CFG):
            sys.exit("data/live/live.json is not readable - nothing changed")
        if not cfg_set(money_pots="on", money_pots_split=0.0, money_pots_lev=1.0, money_pots_warn_loss_pct=15.0,
                       money_daystop_pct=4.0, money_dual="on", money_watch="on", money_special="on", money_review="on",
                       money_min_leg=10000.0, money_v60=f"{now():%Y-%m-%d %H:%M}"):
            sys.exit("data/live/live.json is not readable - nothing changed")
        pots_save(dict(done=f"{now():%Y-%m-%d}", reset=f"{now():%Y-%m-%d %H:%M}", hist=[]))
        c = cfg()
        m, why = money_mode(c)
        return say(f"LIVE: v6.0 settings - money mode {m.upper()} ({why}); Shield 3 only (Max+ 0%), {pots_lev(c):g}x, legs "
                   f"of at least Rs{mn_min_leg(c):,.0f}, day stop {mn_daystop(c):g}%, stop + target both at the exchange, "
                   f"brake {mn_lossp(c):g}% + review lines, NSE watch list skipped, no trade the first day after a special "
                   f"session - from the next trading day",
                   short=f"{EM['ok']} Bot v6.0 set: Shield 3 only, {pots_lev(c):g}x, day stop {mn_daystop(c):g}%, stop + "
                         f"target both at the exchange - money mode {m}")
    if mode == "money":                                     # v5.7
        v = (argv[2] if len(argv) > 2 else "").strip().lower()
        if v == "track":                                    # v6.0
            return track_report()
        if v == "lev":                                      # v6.0
            w = (argv[3] if len(argv) > 3 else "").strip().lower().rstrip("x")
            try:
                val = float(w)
                good = 0.5 <= val <= 5.0
            except ValueError:
                good = False
            if not good:
                sys.exit("use: python3 live_trader.py money lev 1 (each pot's money x this, 0.5-5)")
            if not cfg_set(money_pots_lev=val):
                sys.exit("data/live/live.json is not readable - nothing changed")
            return say(f"LIVE: money mode leverage {val:g}x - each pot trades its money x {val:g} (Rs30,000 -> about "
                       f"Rs{30000 * val:,.0f} a day in 2 sells)" + (" | the review: more than 1x only once the practice "
                                                                    "fills match the test" if val > 1 else "") +
                       " - from the next trading day")
        if v in ("daystop", "minleg"):                      # v6.0
            w = (argv[3] if len(argv) > 3 else "").strip().lower().rstrip("%").replace(",", "")
            try:
                val = 0.0 if w == "off" else float(w)
                good = val == 0.0 or ((0.5 <= val <= 20.0) if v == "daystop" else (1000.0 <= val <= 500000.0))
            except ValueError:
                good = False
            if not good:
                sys.exit("use: python3 live_trader.py money daystop 4 (% of the morning's money, 0.5-20) | money daystop "
                         "off" if v == "daystop" else "use: python3 live_trader.py money minleg 10000 (rupees) | money "
                                                      "minleg off")
            if not cfg_set(**({"money_daystop_pct": val} if v == "daystop" else {"money_min_leg": val})):
                sys.exit("data/live/live.json is not readable - nothing changed")
            return say((("LIVE: money mode day stop " + (f"{val:g}% - every leg closes once the day is down {val:g}% of "
                                                          f"the morning's money" if val > 0 else "OFF"))
                        if v == "daystop" else ("LIVE: money mode smallest leg " + (
                            f"Rs{val:,.0f} - a pot too small for 2 such legs trades 1" if val > 0 else "OFF")))
                       + " - from the next trading day")
        if v in ("dual", "watch", "review"):                # v6.0
            w = (argv[3] if len(argv) > 3 else "").strip().lower()
            if w not in ("on", "off"):
                sys.exit(f"use: python3 live_trader.py money {v} on | money {v} off")
            if not cfg_set(**{f"money_{v}": w}):
                sys.exit("data/live/live.json is not readable - nothing changed")
            txt = {"dual": ("stop + target BOTH at the exchange (the first to fill cancels the other)",
                            "the v5.9 way: the stop is swapped for the target at +1% profit"),
                   "watch": ("stocks on NSE's watch lists (GSM / ASM / ESM / insolvency) are passed over",
                             "NSE's watch lists are not checked"),
                   "review": ("the review lines are on (-0.65% / 15, -0.34% / 30, -0.05% / 60 real trades -> practice + "
                              "alert)", "the review lines are off")}[v]
            return say(f"LIVE: money mode {v} {w.upper()} - " + (txt[0] if w == "on" else txt[1]) +
                       " - from the next trading day")
        if v == "special":                                  # v6.0
            w = (argv[3] if len(argv) > 3 else "").strip().lower()
            c = cfg()
            if w in ("on", "off"):
                if not cfg_set(money_special=w):
                    sys.exit("data/live/live.json is not readable - nothing changed")
                return say(f"LIVE: money mode special-session skip {w.upper()}" + (
                    " - no trade on the first trading day after a special session (Muhurat, weekend sessions)"
                    if w == "on" else "") + " - from the next trading day")
            if w == "add":
                d = (argv[4] if len(argv) > 4 else "").strip()
                try:
                    datetime.strptime(d, "%Y-%m-%d")
                except ValueError:
                    sys.exit("use: python3 live_trader.py money special add 2027-11-07 (the special session's date)")
                if not cfg_set(money_special_days=sorted({str(z) for z in (c.get("money_special_days") or [])} | {d})):
                    sys.exit("data/live/live.json is not readable - nothing changed")
                return say(f"LIVE: special session {d} added - money mode sits out the first trading day after it")
            if w == "list":
                ds = f"{now():%Y-%m-%d}"
                k = get_kite()
                k = k if kite_ok(k) else None
                sp = special_days(ds, k, back=40)
                print("special sessions in the last 40 days" + (" (Kite + known dates)" if k else " (known dates only: "
                                                                 "Kite not logged in)") + ": " +
                      (", ".join(f"{d} ({w2})" for d, w2 in sorted(sp.items())) or "none"))
                print(f"known: {', '.join(sorted(SPECIAL))}; added: "
                      f"{', '.join(str(z) for z in (c.get('money_special_days') or [])) or 'none'}")
                print(f"today: {special_skip(c, ds, k) or 'no skip'}")
                return None
            sys.exit("use: python3 live_trader.py money special on | off | add 2027-11-07 | list")
        if v == "grow":
            w = (argv[3] if len(argv) > 3 else "").strip().lower()
            if w not in ("on", "off"):
                sys.exit("use: python3 live_trader.py money grow on | money grow off")
            if not cfg_set(money_grow=w):
                sys.exit("data/live/live.json is not readable - nothing changed")
            c = cfg()
            return say("LIVE: money mode growth " + (
                f"ON - one more Rs{float(c.get('money_size') or 130000):,.0f} trade for every "
                f"Rs{float(c.get('money_step') or 39000):,.0f} in the account (up to {int(c.get('money_max_legs') or 5)})"
                if w == "on" else f"OFF - 1 trade of Rs{float(c.get('money_size') or 130000):,.0f} a day (2 half trades "
                f"under Rs{float(c.get('money_cushion') or 39000):,.0f})") + " - from the next trading day")
        if v == "smart":                                    # v5.8
            w = (argv[3] if len(argv) > 3 else "").strip().lower()
            if w not in ("on", "off"):
                sys.exit("use: python3 live_trader.py money smart on | money smart off")
            if not cfg_set(money_smart=w):
                sys.exit("data/live/live.json is not readable - nothing changed")
            c = cfg()
            return say("LIVE: money mode smart sizes " + (
                "ON - once the legs are bigger (from Rs7.8 lakh) the best pick gets more of the same money (x2 / x1 / "
                "x0.75 / x0.5 by the AI's order), and a pick "
                + (f"with a forecast under {mn_minpred(c):g}% is passed over" if mn_minpred(c) is not None else
                   "is taken whatever its forecast") if w == "on" else "OFF - even sizes, any forecast")
                + " - from the next trading day")
        if v == "pots":                                     # v5.9 pots
            w = (argv[3] if len(argv) > 3 else "").strip().lower()
            if w in ("on", "off"):
                if not cfg_set(money_pots=w):
                    sys.exit("data/live/live.json is not readable - nothing changed")
                c = cfg()
                if w == "off":
                    return say("LIVE: money mode pots OFF - Safe TOM" + (f" + Sai 60 (Rs{mn_sai60(c):,.0f})" if
                                                                         mn_sai60(c) > 0 else "") +
                               " as before; the pots' money is kept for 'money pots on' - from the next trading day")
                PV = pots_now(c, 100.0)
                return say(f"LIVE: money mode pots ON - Max+ and Shield 3, each pot growing on its own at "
                           f"{pots_lev(c):g}x: Max+ {PV['maxp']:.0f}% / Shield 3 {PV['shield']:.0f}% of the money" +
                           (" (as the pots were after their last money day; 'money pots reset' starts them again)" if
                            fnum(jread(POTF).get("maxp")) is not None else "") + " - from the next trading day")
            if w in ("split", "reset"):
                if w == "split":
                    try:
                        val = float((argv[4] if len(argv) > 4 else "").strip().rstrip("%"))
                        good = 0.0 <= val <= 100.0
                    except (TypeError, ValueError):
                        good = False
                    if not good:
                        sys.exit("use: python3 live_trader.py money pots split 50 (Max+'s % of the money, 0-100)")
                    if not cfg_set(money_pots_split=val):
                        sys.exit("data/live/live.json is not readable - nothing changed")
                c = cfg()
                pots_save(dict(done=f"{now():%Y-%m-%d}", reset=f"{now():%Y-%m-%d %H:%M}", hist=[]))
                return say(f"LIVE: money mode pots start again: Max+ {pots_split(c) * 100:g}% / Shield 3 "
                           f"{100 - pots_split(c) * 100:g}% of the money" +
                           ("" if mn_pots(c) else " (pots are OFF: 'python3 live_trader.py money pots on')") +
                           " - from the next trading day")
            sys.exit("use: python3 live_trader.py money pots on | off | split 50 | reset")
        if v == "sai60":                                    # v5.8 split
            w = (argv[3] if len(argv) > 3 else "").strip().lower().replace(",", "")
            try:
                val = 0.0 if w == "off" else float(w)
                good = val == 0.0 or 10000.0 <= val <= 1000000.0
            except (TypeError, ValueError):
                good = False
            if not good:
                sys.exit("use: python3 live_trader.py money sai60 30000 (Rs10,000 - Rs10 lakh) | money sai60 off")
            if not cfg_set(money_sai60=("off" if val == 0.0 else val)):
                sys.exit("data/live/live.json is not readable - nothing changed")
            return say("LIVE: money mode Sai 60 part " + (
                f"Rs{val:,.0f} - Sai 60 trades on that much of the account every trading day (turn-of-the-month days "
                f"too), on stocks Safe TOM does not take; Safe TOM trades on the rest" if val > 0 else
                "OFF - Safe TOM trades on all the money") + " - from the next trading day")
        if v == "tom":                                      # v5.8 Safe TOM
            w = (argv[3] if len(argv) > 3 else "").strip().lower()
            if w not in ("on", "off"):
                sys.exit("use: python3 live_trader.py money tom on | money tom off")
            if not cfg_set(money_tom=w):
                sys.exit("data/live/live.json is not readable - nothing changed")
            return say("LIVE: money mode turn-of-the-month rule " + (
                "ON - no money trade on the last trading day of a month and the first 3 of the next" if w == "on" else
                "OFF - money mode trades on the turn-of-the-month days too") + " - from the next trading day")
        if v == "minpred":                                  # v5.8 Safe TOM
            w = (argv[3] if len(argv) > 3 else "").strip().lower()
            try:
                val = None if w == "off" else float(w)
                good = val is None or -5.0 <= val <= 5.0
            except (TypeError, ValueError):
                good = False
            if not good:
                sys.exit("use: python3 live_trader.py money minpred 0.1 (a forecast in %, -5 to 5) | money minpred off")
            if not cfg_set(money_min_pred=("off" if val is None else val)):
                sys.exit("data/live/live.json is not readable - nothing changed")
            return say("LIVE: money mode " + ("takes a pick whatever its forecast" if val is None else
                                              f"passes over a pick whose forecast is under {val:g}%") +
                       " (while smart sizes are on) - from the next trading day")
        if v in ("target", "exit"):                         # v5.8
            w = (argv[3] if len(argv) > 3 else "").strip()
            try:
                if v == "target":
                    val = float(w)
                    good = 1.0 <= val <= 10.0
                else:
                    h, m = (int(p) for p in w.split(":"))
                    val, good = f"{h}:{m:02d}", (9, 20) <= (h, m) <= (15, 10) and 0 <= m < 60
            except (TypeError, ValueError):
                good = False
            if not good:
                sys.exit("use: python3 live_trader.py money target 3 (1-10, in %) | money exit 14:00 (9:20-15:10)")
            if not cfg_set(**({"money_target_pct": val} if v == "target" else {"money_exit": val})):
                sys.exit("data/live/live.json is not readable - nothing changed")
            c = cfg()
            return say(f"LIVE: money mode {v} set to " + (f"{val:g}%" if v == "target" else val) + f" - stop "
                       f"{float(c.get('money_stop_pct') or 5):g}%, target {float(c.get('money_target_pct') or 3):g}%, out "
                       f"by {'%d:%02d' % tuple(mn_exit_at(c))} - from the next trading day")
        if v not in ("off", "dry", "on"):
            sys.exit("use: python3 live_trader.py money off | dry | on | grow on | grow off | smart on | smart off | "
                     "target 3 | exit 14:00 | tom on | tom off | minpred 0.1 | minpred off | sai60 30000 | sai60 off | pots on | "
                     "pots off | pots split 50 | pots reset | lev 1 | daystop 4 | daystop off | dual on | dual off | track | "
                     "watch on | watch off | special on | special off | special add 2027-11-07 | special list | "
                     "minleg 10000 | review on | review off")
        kv = dict(money=v)
        if v != "off":
            kv["steady"] = "off"                            # Steady and money mode are never both on
        if v == "on":
            kv["money_on_n"] = n_money()                    # the warning rule counts the trades from here
        if not cfg_set(**kv):
            sys.exit("data/live/live.json is not readable - nothing changed")
        m, why = money_mode(cfg())
        return say(f"LIVE: money mode is set to '{v}' -> {m.upper()}: {why}" +
                   (" | Steady is off (never both)" if v != "off" else "") + " - from the next trading day")
    if mode == "steady":                                    # v5
        v = (argv[2] if len(argv) > 2 else "").strip().lower()
        if v not in ("off", "dry", "on"):
            sys.exit("use: python3 live_trader.py steady off | dry | on")
        if os.path.exists(CFG) and not jread(CFG):
            sys.exit("data/live/live.json is not readable - nothing changed")
        d = jread(CFG)
        d["steady"] = v
        was = str(d.get("money") or "off").strip().lower()
        if v != "off" and was != "off":
            d["money"] = "off"                              # v5.7: Steady and money mode are never both on
        os.makedirs(OUT, exist_ok=True)
        with open(CFG + ".tmp", "w") as fh:
            json.dump(d, fh, indent=1)
        os.replace(CFG + ".tmp", CFG)
        m, why = steady_mode(cfg())
        return say(f"LIVE: Steady is set to '{v}' -> {m.upper()}: {why}" +
                   (" | money mode is off now (never both)" if v != "off" and was != "off" else ""))
    if mode == "t920":                                      # v5.4
        v = (argv[2] if len(argv) > 2 else "").strip().lower()
        if v not in ("on", "off"):
            sys.exit("use: python3 live_trader.py t920 off | t920 on")
        if os.path.exists(CFG) and not jread(CFG):
            sys.exit("data/live/live.json is not readable - nothing changed")
        d = jread(CFG)
        d["t920"] = v
        os.makedirs(OUT, exist_ok=True)
        with open(CFG + ".tmp", "w") as fh:
            json.dump(d, fh, indent=1)
        os.replace(CFG + ".tmp", CFG)
        return say("LIVE: the 9:20 trade is " + ("OFF - only Steady trades real money" if v == "off" else
                                                 "ON - it trades real money on a day Steady does not trade")
                   + " - from the next trading day")
    if mode == "daystop":                                   # v5.3
        v = (argv[2] if len(argv) > 2 else "").strip().lower().rstrip("%")
        try:
            pct = 0.0 if v == "off" else float(v)
        except ValueError:
            pct = -1.0
        if not 0 <= pct <= 10:
            sys.exit("use: python3 live_trader.py daystop 2.5 (percent of the money traded, 0.1-10) | daystop off")
        if os.path.exists(CFG) and not jread(CFG):
            sys.exit("data/live/live.json is not readable - nothing changed")
        d = jread(CFG)
        d["steady_daystop_pct"] = pct
        os.makedirs(OUT, exist_ok=True)
        with open(CFG + ".tmp", "w") as fh:
            json.dump(d, fh, indent=1)
        os.replace(CFG + ".tmp", CFG)
        return say("LIVE: day stop " + (f"{pct:g}% - every Steady trade closes when the day is down {pct:g}% of the "
                                        f"money traded (about Rs{pct * 1000:,.0f} on Rs1 lakh), checked every 5 min"
                                        if pct > 0 else "OFF") + " - from the next Steady day")
    if mode == "minprice":                                  # v5.6
        v = (argv[2] if len(argv) > 2 else "").strip().lower().replace(",", "")
        v = v[2:].strip(". ") if v.startswith("rs") else v
        try:
            mp = 0.0 if v == "off" else float(v)
        except ValueError:
            mp = -1.0
        if not (mp == 0 or 1 <= mp <= 1000):
            sys.exit("use: python3 live_trader.py minprice 20 (rupees, 1-1000) | minprice off")
        if os.path.exists(CFG) and not jread(CFG):
            sys.exit("data/live/live.json is not readable - nothing changed")
        d = jread(CFG)
        d["steady_min_price"] = mp
        os.makedirs(OUT, exist_ok=True)
        with open(CFG + ".tmp", "w") as fh:
            json.dump(d, fh, indent=1)
        os.replace(CFG + ".tmp", CFG)
        return say("LIVE: cheap stocks - " + (f"Steady picks under Rs{mp:g} at 9:06 are passed over (the next pick "
                                              f"instead)" if mp > 0 else "OFF - every pick can trade")
                   + " - from the next Steady day")
    fn = {"drill": drill, "live": live, "watchdog": lambda: live(watchdog=True), "close": close_run,
          "status": status, "check": check, "morning": morning_check}.get(mode)        # v6.0: morning
    if fn is None:
        sys.exit("use: live | watchdog | close | check | drill | status | morning | setup60 | stop | start | "
                 "pre off|dry|auto | steady off|dry|on | daystop <percent>|off | t920 on|off | minprice <rupees>|off | "
                 "money off|dry|on | money grow on|off | money lev|daystop|dual|track|watch|special|minleg|review ...")
    again = False
    try:
        return fn()
    except SystemExit:
        raise
    except BaseException as e:
        import traceback
        traceback.print_exc()
        release_lock()
        opened = sload(f"{now():%Y-%m-%d}").get("phase") in OPENING or steady_open(f"{now():%Y-%m-%d}")
        again = opened and mode in ("live", "watchdog") and not isinstance(e, KeyboardInterrupt)
        say(f"LIVE TRADER {mode} crashed: {type(e).__name__}: {str(e)[:150]} - " +
            ("picking up the open trade again now (its stop-loss order stays at the exchange; the 5-minute "
             "watchdog also tries)" if again else "the open trade keeps its stop-loss order at the exchange; the "
             "5-minute watchdog picks it up again" if opened else "no real trade was open"))
    if again:
        nap(5)
        try:
            live(watchdog=True)
        except BaseException as e:
            release_lock()
            say(f"LIVE TRADER crashed again: {type(e).__name__}: {str(e)[:150]} - the stop-loss order stays at the "
                f"exchange; the 5-minute watchdog keeps trying - CHECK THE ANGEL ONE APP")


if __name__ == "__main__":
    main(sys.argv)
