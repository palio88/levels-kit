# levels-kit

**Hourly if-then levels for futures, on your iPhone Home Screen.**

A small, dependency-free kit that turns price data into the kind of plan a short-term futures trader writes on a sticky note, refreshed every hour:

```
7–8 AM   MNQ 20,948.25
▲ 15m close above 20,950 → long, target 20,974.25
▼ 15m close below 20,943 → short, target 20,926
```

![Example widget (synthetic data)](docs/preview.svg)

> Replace `docs/preview.svg` with a real screenshot of your widget once it's running.

It works with MNQ, MES, MGC or any contract with a tick size, and it gives you three ways in:

| You have | Use |
| --- | --- |
| Bar data as a CSV (broker export, data vendor) | `tools/levels.py` — deterministic, no AI, no network |
| An AI agent with web access (Claude Code, another agent CLI) | `prompts/hourly-levels.md` on an hourly schedule |
| Just want the daily plan | `prompts/session-brief.md` once after the close and once before the open |

Whichever you pick, the output is one `data.json` in a [documented schema](schema/levels.schema.json), and the [Scriptable widget](widgets/scriptable/levels-widget.js) puts it on your Home Screen.

> **Not financial advice.** Levels are arithmetic on past prices, and the if-then lines are conditional descriptions, not signals. Nothing here places or automates orders. Read [DISCLAIMER.md](DISCLAIMER.md).

---

## How it works

```
 price data ──► levels ──► if-then scenarios ──► data.json ──► widget
 (CSV, or an     prior H/L/C,  "15m close above X     validated    Scriptable or
  agent reading  overnight H/L, → long, target Y"     against the  Claude app
  public pages)  pivots, last   two above, two below  schema
                 hour, rounds
```

1. **Levels.** Prior session high, low and close; floor-trader pivots (P, R1, S1, R2, S2); overnight high and low; last hour's high and low; round numbers near price. Levels closer together than a set distance are merged, keeping the stronger label.
2. **Scenarios.** The two levels just above price become `close above → long` lines, the two just below become `close below → short` lines. Each target is simply the next level beyond the trigger, so there's no hidden judgment in it.
3. **Bias.** A plain sentence on what the 4-hour and 1-hour candles did: bullish, bearish or neutral.
4. **Freshness.** Every file says where its price came from and whether it was confirmed. Widgets show "Old data" or "Price not confirmed" instead of pretending.

The session clock follows CME Globex: Sunday 5 PM to Friday 4 PM Central, with the daily break from 4 to 5 PM.

## Quick start

Requires Python 3.9+ and nothing else.

```bash
git clone https://github.com/palio88/levels-kit && cd levels-kit

# Build from the sample bars (synthetic data) and check the result
python3 tools/levels.py build --bars examples/bars.example.csv \
  --symbol MNQ --now 2026-01-06T07:20:00-06:00 --out data.json
python3 tools/levels.py validate data.json
```

Your own data: export intraday bars (1 hour or less) as CSV with `timestamp,open,high,low,close[,volume]`, timestamps with a UTC offset, then:

```bash
python3 tools/levels.py build --bars my-bars.csv --symbol MGC --tick 0.1 --round-step 10 --out data.json
```

Useful flags: `--timeframe 5m` for the trigger candle, `--per-side 3` for more scenarios, `--events events.json` to add scheduled news, `--max-age 30` to mark stale prices.

## Refresh every hour

`scripts/run-hourly.sh` skips anything outside the session, builds `data.json`, validates it and only then replaces the old file.

```cron
CRON_TZ=America/Chicago
5 * * * 0-5  /path/to/levels-kit/scripts/run-hourly.sh >> /path/to/levels-kit/hourly.log 2>&1
```

- With `BARS=/path/to/bars.csv` it runs `tools/levels.py` (no AI).
- Without it, it runs the hourly prompt through an agent CLI (`claude -p` by default, or set `AGENT_CMD`). Give the agent permission to read the web, write the output file and run the validator.

Then publish `data.json` wherever your phone can read it: a GitHub Gist's raw URL, a bucket, your own server or iCloud Drive.

## The widget

1. Install [Scriptable](https://scriptable.app) (free).
2. Add `widgets/scriptable/levels-widget.js` as a script.
3. Set `DATA_URL` at the top, or paste the URL into the widget's **Parameter** field, or drop `levels.json` into iCloud Drive › Scriptable.
4. Add a Scriptable widget to your Home Screen and pick the script.

Small shows the two closest scenarios, medium four, large six plus the bias and the next event. **Tap the widget to Pause or Go**: paused shows a quiet "Paused" card until you turn it back on, so the levels are there while you trade and out of the way when you don't.

There's also a version for the Claude app's Home Screen widgets in [`widgets/claude/`](widgets/claude/).

## The prompts

The prompts are the most reusable part. They're written so an agent can't quietly make numbers up:

- every number needs a source read in that run, or it's left out;
- stale or unconfirmed prices are flagged, not hidden;
- the output must pass the validator before it replaces the last good file;
- no trade calls, sizes or predictions; the disclaimer is required by the schema.

[`prompts/hourly-levels.md`](prompts/hourly-levels.md) writes the hourly `data.json`. [`prompts/session-brief.md`](prompts/session-brief.md) writes a plain-language daily brief: what happened and why, 4-hour and 1-hour bias, key levels with dollar distances, if-then zones, typical range and the news schedule.

## Data format

See [`schema/levels.schema.json`](schema/levels.schema.json) and the example in [`examples/levels.example.json`](examples/levels.example.json). The short version:

```json
{
  "symbol": "MNQ",
  "window": { "label": "7–8 AM", "start": "...", "end": "..." },
  "price": { "last": 20948.25, "confirmed": true, "source": "..." },
  "levels": [{ "price": 20926, "label": "Overnight low", "strength": "major" }],
  "scenarios": [{
    "direction": "short",
    "trigger": { "timeframe": "15m", "condition": "close_below", "price": 20943 },
    "target": { "price": 20926, "label": "Overnight low" },
    "text": "15m close below 20,943 → short, target 20,926"
  }],
  "disclaimer": "Reference levels and conditional scenarios only. Not financial advice."
}
```

`tools/levels.py validate` checks the rules the schema can't express: levels sorted, long targets above their trigger, short targets below, and the disclaimer present.

## Repository layout

```
prompts/            hourly-levels.md, session-brief.md
schema/             levels.schema.json
tools/levels.py     build and validate (stdlib only)
scripts/            run-hourly.sh (session-aware cron wrapper)
widgets/scriptable/ levels-widget.js
widgets/claude/     Claude app Home Screen widget
examples/           synthetic bars, events and the resulting levels file
docs/               preview image
```

## Contributing

Issues and pull requests are welcome, especially more contracts and session calendars (holiday hours), more level types (VWAP, opening range, volume profile), and widgets for other platforms. Please keep the core rules: no invented numbers, no trade calls, no order automation.

## License

License to be added. See [DISCLAIMER.md](DISCLAIMER.md).
