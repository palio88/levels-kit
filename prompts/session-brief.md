# Session brief prompt

A once-a-day prompt for a plain-language futures session brief: what happened, the bias, the key levels and the if-then zones for the next session. It pairs with the hourly prompt: run this one after the daily close (around 4:15 PM Central) and once before the cash open (around 7:45 AM Central).

---

## Settings

```
SYMBOLS:    MNQ, MGC
TIMEZONE:   America/Chicago
CONTRACTS:  1                # size used to turn points into dollars
OUTPUT:     ./brief.md       # or an HTML page, a Doc, a chat message
```

## Prompt

Write a session brief for {SYMBOLS} futures for someone who trades short-term and wants a report they can trust at a glance. Use plain words that a non-trader could follow. Nothing here is a trade call or financial advice.

For each symbol:

1. **Session.** Name the trading day as a span, for example "Sun 5 PM → Mon 4 PM CT".
2. **What happened and why.** Two or three sentences on the session: the range, where it closed, and the reason the market moved if a reliable source gives one (data release, earnings, a headline). Say "no clear reason" rather than guessing.
3. **Bias from the 4-hour and 1-hour charts.** Bullish, bearish or neutral, with the one observation that decides it.
4. **Key levels.** Prior session high, low and close; overnight high and low; pivots; obvious round numbers. One line each, sorted from high to low, with the dollar value of the distance from the last price at {CONTRACTS} contract(s) (MNQ is $2 per point, MGC is $10 per point).
5. **If-then zones.** Two above and two below price, written as "15m close above X → long, target Y" and "15m close below X → short, target Y", where the target is the next level.
6. **Typical range.** The average daily range over the last 10 sessions, in points and dollars at {CONTRACTS} contract(s).
7. **Schedule.** Every scheduled news time for the next session in {TIMEZONE}, the busiest hours to expect, and any big earnings that can move the index.

Rules:
- Every number needs a source you read today. Leave out what you can't confirm and say it's unconfirmed.
- No trade recommendations, position sizes or predictions. Levels and scenarios are references.
- End with: "Reference levels and conditional scenarios only. Not financial advice."
