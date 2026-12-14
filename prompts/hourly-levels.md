# Hourly levels prompt

A prompt for a scheduled AI agent run (Claude Code, a cron job calling an LLM CLI, or any agent with web access and a shell) that writes a fresh `data.json` once an hour during the futures session.

Fill in the settings block, then run it on a schedule. `scripts/run-hourly.sh` shows one way to do that with cron.

---

## Settings

```
SYMBOL:        MNQ                     # front-month contract root
DISPLAY_NAME:  Micro E-mini Nasdaq-100
TICK:          0.25                    # MGC 0.1, MES 0.25, MCL 0.01
ROUND_STEP:    50                      # round-number spacing in points
TIMEFRAME:     15m                     # candle that must close past a trigger
TIMEZONE:      America/Chicago
OUTPUT:        ./data.json
SCHEMA:        ./schema/levels.schema.json
VALIDATOR:     python3 tools/levels.py validate ./data.json
```

## Prompt

You are refreshing an hourly levels file for {SYMBOL} futures. The file feeds a phone widget that shows reference levels and conditional if-then scenarios for the current hour. Nothing you write is a trade call, a recommendation or financial advice, and you never place, change or automate an order.

1. **Check the session.** CME Globex trades Sunday 5:00 PM to Friday 4:00 PM Central, with a daily break from 4:00 to 5:00 PM. If the current time in {TIMEZONE} is outside the session, stop without writing anything.

2. **Get prices.** Find, from public sources you can read now:
   - the last traded price and its time,
   - the previous full hour's open, high, low and close,
   - the current hour's open,
   - the prior session's high, low and close (the 5 PM to 4 PM trading day before this one),
   - the overnight high and low (5 PM to 8:30 AM Central), once the cash session has opened.

   If you have bar data as a CSV (from a broker export, a data vendor or a local feed), prefer running `python3 tools/levels.py build --bars <file> ...` and skip to step 5.

   Write down every number with its source and time. If a number can't be confirmed from a fresh source, leave it out. Never estimate, interpolate or reuse an old number as if it were current. Set `price.confirmed` to false when the last price is more than 30 minutes old or unconfirmed.

3. **Build levels.** From the numbers you confirmed, list the reference levels: prior session high, low and close; floor-trader pivot (P = (H+L+C)/3), R1 = 2P - L, S1 = 2P - H, R2 = P + (H - L), S2 = P - (H - L); overnight high and low; last hour high and low; and round numbers every {ROUND_STEP} points near price. Round each to the tick ({TICK}). Merge levels that sit within a tenth of {ROUND_STEP} of each other, keeping the stronger label (session and overnight extremes are major; the rest are minor). Sort low to high.

4. **Write scenarios.** Take the two levels just above the last price and the two just below.
   - For a level above price: `"{TIMEFRAME} close above <level> → long, target <next level above>"`.
   - For a level below price: `"{TIMEFRAME} close below <level> → short, target <next level below>"`.
   - The target is always the next reference level beyond the trigger. Skip a scenario if there is no level beyond it.

5. **Bias.** In one or two plain sentences a non-trader could follow, say what the 4-hour and 1-hour candles did and why it matters, for example "Price made lower highs on the 4-hour and 1-hour charts after failing at yesterday's high, so the read is bearish." Use `bullish`, `bearish` or `neutral`.

6. **Events.** List scheduled market-moving events for the rest of the session (economic data, central-bank speakers, auctions, big earnings) with their times in {TIMEZONE}. Only include events you found on an official or well-known calendar today.

7. **Write the file.** Write {OUTPUT} so it matches {SCHEMA} exactly, with `disclaimer` set to "Reference levels and conditional scenarios only. Not financial advice." Then run `{VALIDATOR}`. If it reports a problem, fix the file and run it again. Do not leave an invalid file in place: if you can't fix it, keep the previous file.

8. **Publish (optional).** If a publish step is configured (for example, updating a GitHub Gist or copying to a bucket the widget reads), run it. Report in one line: the window, the last price and whether it was confirmed, and the number of scenarios.

Rules: reference levels only; no trade calls; no account data; no invented numbers.
