# Claude Home Screen widget

The kit started as a widget for the Claude app on iPhone: a Home Screen widget that reads `data.json`, shows the current hour's window as the headline with its if-then scenarios, and has a **Pause / Go** button so the levels only show while you're trading.

How it behaves:

- **Hour window first.** The top line is the hour the levels are for ("7–8 AM"), then the last price, then the scenarios nearest to price.
- **Pause / Go.** One tap swaps to a calm paused view; another tap brings the levels back. Pausing only changes what the widget shows. Whatever refreshes `data.json` keeps running.
- **Honest about freshness.** When the data is old or the price wasn't confirmed, the widget says so instead of looking current.

`widget.js` and `widget.json` go in this folder. To make your own, ask Claude in the Claude app for a Home Screen widget that reads a levels JSON in this kit's schema, and point it at the prompt in `prompts/hourly-levels.md` for the refresh.

Don't commit anything from the Claude app's own widget toolkit here: only the widget code written for you.
