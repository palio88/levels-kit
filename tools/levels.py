#!/usr/bin/env python3
"""
levels.py - build if-then reference levels for a futures contract from OHLC bars.

Standard library only (Python 3.9+). Two subcommands:

  build     read a CSV of intraday bars and write a levels JSON file
  validate  check a levels JSON file against the kit's rules

Examples:
  python3 tools/levels.py build --bars examples/bars.example.csv --symbol MNQ \
      --round-step 50 --out data.json
  python3 tools/levels.py validate data.json

CSV format (header required, any bar size of 1 hour or less):
  timestamp,open,high,low,close[,volume]
  2026-01-05T17:00:00-06:00,20512.25,20530.00,20498.50,20521.75,812

Timestamps must carry a UTC offset (or end in Z).

Everything this script writes is a reference level or a conditional scenario.
It is not a signal, a recommendation or financial advice.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

SCHEMA_VERSION = "1.0"
DISCLAIMER = "Reference levels and conditional scenarios only. Not financial advice."

# CME Globex equity-index and metals futures: the trading day opens at
# 5:00 PM Central and closes at 4:00 PM Central the next day, Sunday to Friday.
DEFAULT_TZ = "America/Chicago"
DEFAULT_SESSION_OPEN = time(17, 0)
DEFAULT_SESSION_CLOSE = time(16, 0)
DEFAULT_RTH_OPEN = time(8, 30)  # cash open for US equity-index futures, Central time


@dataclass
class Bar:
    ts: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float | None = None


# ---------------------------------------------------------------- loading


def parse_ts(raw: str) -> datetime:
    raw = raw.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    ts = datetime.fromisoformat(raw)
    if ts.tzinfo is None:
        raise ValueError(f"timestamp has no UTC offset: {raw!r}")
    return ts


def load_bars(path: Path) -> list[Bar]:
    bars: list[Bar] = []
    with path.open(newline="") as fh:
        reader = csv.DictReader(fh)
        need = {"timestamp", "open", "high", "low", "close"}
        if not reader.fieldnames or not need.issubset({f.strip().lower() for f in reader.fieldnames}):
            raise SystemExit(f"{path}: CSV needs columns {sorted(need)}")
        for n, row in enumerate(reader, start=2):
            row = {k.strip().lower(): v for k, v in row.items() if k}
            try:
                bar = Bar(
                    ts=parse_ts(row["timestamp"]),
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                    volume=float(row["volume"]) if row.get("volume") not in (None, "") else None,
                )
            except (ValueError, KeyError) as exc:
                raise SystemExit(f"{path}:{n}: {exc}")
            if not (bar.low <= min(bar.open, bar.close) and bar.high >= max(bar.open, bar.close)):
                raise SystemExit(f"{path}:{n}: high/low do not contain open/close")
            bars.append(bar)
    if not bars:
        raise SystemExit(f"{path}: no bars")
    bars.sort(key=lambda b: b.ts)
    return bars


# ---------------------------------------------------------------- sessions


def session_start_for(ts: datetime, tz: ZoneInfo, open_t: time) -> datetime:
    """The 5 PM (local) session open that the bar at `ts` belongs to."""
    local = ts.astimezone(tz)
    day = local.date()
    if local.time() < open_t:
        day = day - timedelta(days=1)
    start = datetime.combine(day, open_t, tzinfo=tz)
    # A Saturday or Sunday-morning bar belongs to Sunday's open; Friday's open
    # does not exist, so walk back to Thursday.
    while start.weekday() == 4 or start.weekday() == 5:  # Fri 5 PM, Sat 5 PM
        start -= timedelta(days=1)
    return start


def group_sessions(bars: list[Bar], tz: ZoneInfo, open_t: time) -> list[tuple[datetime, list[Bar]]]:
    groups: dict[datetime, list[Bar]] = {}
    for b in bars:
        groups.setdefault(session_start_for(b.ts, tz, open_t), []).append(b)
    return sorted(groups.items())


def hl(bars: list[Bar]) -> tuple[float, float]:
    return max(b.high for b in bars), min(b.low for b in bars)


def fmt_hour(dt: datetime) -> str:
    h = dt.hour % 12 or 12
    return f"{h} {'AM' if dt.hour < 12 else 'PM'}"


def fmt_window(start: datetime, end: datetime) -> str:
    a, b = fmt_hour(start), fmt_hour(end)
    if a[-2:] == b[-2:]:
        a = a[:-3]
    return f"{a}–{b}"


def fmt_session(start: datetime) -> str:
    end = start + timedelta(hours=23)
    return f"{start:%a} {fmt_hour(start)} → {end:%a} {fmt_hour(end)} CT"


# ---------------------------------------------------------------- levels


def fmt_price(p: float, tick: float) -> str:
    """Format with the tick's decimals, dropping them on whole numbers: 20,950 / 20,974.25."""
    decimals = len(f"{tick:g}".partition(".")[2])
    if abs(p - round(p)) < 1e-9:
        return f"{round(p):,}"
    return f"{p:,.{decimals}f}"


def round_tick(p: float, tick: float) -> float:
    return round(round(p / tick) * tick, 10)


def candidate_levels(prev: list[Bar] | None, cur: list[Bar], cur_start: datetime, tz: ZoneInfo,
                     rth_open: time, last_price: float, round_step: float | None, tick: float) -> list[dict]:
    out: list[dict] = []

    def add(price: float, label: str, kind: str, strength: str) -> None:
        out.append({"price": round_tick(price, tick), "label": label, "kind": kind, "strength": strength})

    if prev:
        ph, pl = hl(prev)
        pc = prev[-1].close
        add(ph, "Prior session high", "prior_high", "major")
        add(pl, "Prior session low", "prior_low", "major")
        add(pc, "Prior session close", "prior_close", "minor")
        pivot = (ph + pl + pc) / 3
        add(pivot, "Pivot", "pivot", "minor")
        add(2 * pivot - pl, "R1", "pivot", "minor")
        add(2 * pivot - ph, "S1", "pivot", "minor")
        add(pivot + (ph - pl), "R2", "pivot", "minor")
        add(pivot - (ph - pl), "S2", "pivot", "minor")

    rth_start = datetime.combine((cur_start + timedelta(days=1)).date(), rth_open, tzinfo=tz)
    overnight = [b for b in cur if b.ts < rth_start]
    if overnight:
        oh, ol = hl(overnight)
        add(oh, "Overnight high", "overnight_high", "major")
        add(ol, "Overnight low", "overnight_low", "major")
    if cur and cur[-1].ts >= rth_start:
        sh, sl = hl(cur)
        add(sh, "Session high", "session_high", "major")
        add(sl, "Session low", "session_low", "major")

    if round_step:
        base = math.floor(last_price / round_step) * round_step
        for k in (-1, 0, 1, 2):
            lvl = base + k * round_step
            add(lvl, f"Round number {fmt_price(lvl, tick)}", "round_number", "minor")
    return out


def merge_levels(levels: list[dict], tolerance: float) -> list[dict]:
    """Merge levels closer than `tolerance`, keeping the strongest label."""
    rank = {"major": 0, "minor": 1}
    levels = sorted(levels, key=lambda l: l["price"])
    merged: list[dict] = []
    for lvl in levels:
        if merged and abs(lvl["price"] - merged[-1]["price"]) <= tolerance:
            keep = merged[-1]
            if rank[lvl["strength"]] < rank[keep["strength"]]:
                lvl = dict(lvl, also=[keep["label"], *keep.get("also", [])])
                merged[-1] = lvl
            else:
                keep.setdefault("also", []).append(lvl["label"])
            continue
        merged.append(dict(lvl))
    return merged


def build_scenarios(levels: list[dict], last: float, timeframe: str, tick: float, per_side: int) -> list[dict]:
    above = [l for l in levels if l["price"] > last]
    below = [l for l in reversed(levels) if l["price"] < last]
    out: list[dict] = []
    for i, trig in enumerate(above[:per_side]):
        if i + 1 >= len(above):
            break
        tgt = above[i + 1]
        out.append(scenario("long", "close_above", trig, tgt, timeframe, tick))
    for i, trig in enumerate(below[:per_side]):
        if i + 1 >= len(below):
            break
        tgt = below[i + 1]
        out.append(scenario("short", "close_below", trig, tgt, timeframe, tick))
    return out


def scenario(direction: str, cond: str, trig: dict, tgt: dict, timeframe: str, tick: float) -> dict:
    word = "above" if cond == "close_above" else "below"
    text = (f"{timeframe} close {word} {fmt_price(trig['price'], tick)} → {direction}, "
            f"target {fmt_price(tgt['price'], tick)}")
    return {
        "direction": direction,
        "trigger": {"timeframe": timeframe, "condition": cond, "price": trig["price"], "label": trig["label"]},
        "target": {"price": tgt["price"], "label": tgt["label"]},
        "text": text,
    }


def bias_from(bars: list[Bar], tz: ZoneInfo) -> dict:
    """A plain, rule-based read: where price sits against its 4h and 1h ranges."""
    def bucket(hours: int) -> list[tuple[float, float, float]]:
        out: dict[datetime, list[Bar]] = {}
        for b in bars:
            local = b.ts.astimezone(tz)
            key = local.replace(minute=0, second=0, microsecond=0)
            key = key - timedelta(hours=key.hour % hours)
            out.setdefault(key, []).append(b)
        return [(g[0].open, g[-1].close, 0.0) for _, g in sorted(out.items())]

    def trend(rows: list[tuple[float, float, float]]) -> str:
        if len(rows) < 3:
            return "neutral"
        closes = [r[1] for r in rows[-3:]]
        if closes[0] < closes[1] < closes[2]:
            return "bullish"
        if closes[0] > closes[1] > closes[2]:
            return "bearish"
        return "neutral"

    t4, t1 = trend(bucket(4)), trend(bucket(1))
    direction = t4 if t4 == t1 else ("neutral" if "neutral" in (t4, t1) else "mixed")
    if direction == "mixed":
        direction = "neutral"
    words = {"bullish": "rising", "bearish": "falling", "neutral": "sideways"}
    summary = (f"The last three 4-hour closes are {words[t4]} and the last three 1-hour closes are "
               f"{words[t1]}, so the read is {direction}.")
    return {"direction": direction, "timeframes": ["4h", "1h"], "summary": summary}


# ---------------------------------------------------------------- build


def load_events(path: str | None) -> list[dict]:
    """Optional list of scheduled events: [{"time": ISO, "title": str, "impact": "high"}]."""
    if not path:
        return []
    events = json.loads(Path(path).read_text())
    if not isinstance(events, list):
        raise SystemExit(f"{path}: expected a JSON list of events")
    return events


def cmd_build(args: argparse.Namespace) -> int:
    tz = ZoneInfo(args.tz)
    bars = load_bars(Path(args.bars))
    sessions = group_sessions(bars, tz, DEFAULT_SESSION_OPEN)
    cur_start, cur = sessions[-1]
    prev = sessions[-2][1] if len(sessions) >= 2 else None

    now = datetime.now(timezone.utc) if args.now is None else parse_ts(args.now)
    now_local = now.astimezone(tz)
    win_start = now_local.replace(minute=0, second=0, microsecond=0)
    win_end = win_start + timedelta(hours=1)

    last = bars[-1]
    prev_hour = [b for b in bars if win_start - timedelta(hours=1) <= b.ts.astimezone(tz) < win_start]
    this_hour = [b for b in bars if win_start <= b.ts.astimezone(tz) < win_end]

    tick = args.tick
    tolerance = args.merge or (args.round_step / 10 if args.round_step else tick * 8)
    levels = merge_levels(
        candidate_levels(prev, cur, cur_start, tz, DEFAULT_RTH_OPEN, last.close, args.round_step, tick),
        tolerance,
    )
    if prev_hour:
        h, l = hl(prev_hour)
        levels = merge_levels(levels + [
            {"price": round_tick(h, tick), "label": "Last hour high", "kind": "last_hour_high", "strength": "minor"},
            {"price": round_tick(l, tick), "label": "Last hour low", "kind": "last_hour_low", "strength": "minor"},
        ], tolerance)

    stale = (now - last.ts) > timedelta(minutes=args.max_age)
    data = {
        "schema_version": SCHEMA_VERSION,
        "symbol": args.symbol,
        "display_name": args.name or args.symbol,
        "generated_at": now.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "timezone": args.tz,
        "session": {
            "label": fmt_session(cur_start),
            "start": cur_start.isoformat(timespec="minutes"),
            "end": (cur_start + timedelta(hours=23)).isoformat(timespec="minutes"),
        },
        "window": {
            "label": fmt_window(win_start, win_end),
            "start": win_start.isoformat(timespec="minutes"),
            "end": win_end.isoformat(timespec="minutes"),
        },
        "price": {
            "last": round_tick(last.close, tick),
            "as_of": last.ts.isoformat(timespec="minutes"),
            "confirmed": not stale,
            "source": args.source,
        },
        "last_hour": None if not prev_hour else {
            "open": prev_hour[0].open, "high": hl(prev_hour)[0], "low": hl(prev_hour)[1], "close": prev_hour[-1].close,
        },
        "this_hour_open": this_hour[0].open if this_hour else None,
        "bias": bias_from(bars, tz),
        "levels": [{k: v for k, v in l.items()} for l in levels],
        "scenarios": build_scenarios(levels, last.close, args.timeframe, tick, args.per_side),
        "events": load_events(args.events),
        "notes": [] if not stale else [f"Last bar is older than {args.max_age} minutes; price not confirmed."],
        "disclaimer": DISCLAIMER,
    }
    problems = validate(data)
    if problems:
        print("\n".join(f"error: {p}" for p in problems), file=sys.stderr)
        return 1
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    if args.out == "-":
        sys.stdout.write(text)
    else:
        Path(args.out).write_text(text)
        print(f"wrote {args.out}: {len(data['levels'])} levels, {len(data['scenarios'])} scenarios")
    return 0


# ---------------------------------------------------------------- validate

DIRECTIONS = {"long", "short"}
CONDITIONS = {"close_above", "close_below"}
BIAS = {"bullish", "bearish", "neutral"}


def validate(d: dict) -> list[str]:
    p: list[str] = []

    def need(obj: dict, key: str, typ, where: str, nullable: bool = False):
        if key not in obj:
            p.append(f"{where}.{key} is missing")
            return None
        val = obj[key]
        if val is None and nullable:
            return None
        if not isinstance(val, typ) or isinstance(val, bool) and typ in (int, float, (int, float)):
            p.append(f"{where}.{key} should be {getattr(typ, '__name__', typ)}")
            return None
        return val

    num = (int, float)
    if d.get("schema_version") != SCHEMA_VERSION:
        p.append(f"schema_version should be {SCHEMA_VERSION!r}")
    for k in ("symbol", "generated_at", "timezone", "disclaimer"):
        need(d, k, str, "$")
    try:
        ZoneInfo(d.get("timezone", ""))
    except Exception:
        p.append("$.timezone is not an IANA time zone")
    try:
        parse_ts(d.get("generated_at", ""))
    except Exception:
        p.append("$.generated_at is not an ISO time with offset")

    for block in ("session", "window"):
        obj = need(d, block, dict, "$")
        if obj:
            for k in ("label", "start", "end"):
                need(obj, k, str, f"$.{block}")

    price = need(d, "price", dict, "$")
    if price:
        need(price, "last", num, "$.price", nullable=True)
        need(price, "confirmed", bool, "$.price")
        need(price, "source", str, "$.price")

    levels = need(d, "levels", list, "$") or []
    for i, l in enumerate(levels):
        where = f"$.levels[{i}]"
        if not isinstance(l, dict):
            p.append(f"{where} should be an object")
            continue
        need(l, "price", num, where)
        need(l, "label", str, where)
        if l.get("strength") not in ("major", "minor"):
            p.append(f"{where}.strength should be major or minor")
    prices = [l.get("price") for l in levels if isinstance(l, dict)]
    if prices != sorted(prices):
        p.append("$.levels should be sorted by price, low to high")

    for i, s in enumerate(need(d, "scenarios", list, "$") or []):
        where = f"$.scenarios[{i}]"
        if not isinstance(s, dict):
            p.append(f"{where} should be an object")
            continue
        if s.get("direction") not in DIRECTIONS:
            p.append(f"{where}.direction should be long or short")
        trig = need(s, "trigger", dict, where) or {}
        tgt = need(s, "target", dict, where) or {}
        need(s, "text", str, where)
        if trig.get("condition") not in CONDITIONS:
            p.append(f"{where}.trigger.condition should be close_above or close_below")
        need(trig, "timeframe", str, f"{where}.trigger")
        tp, gp = trig.get("price"), tgt.get("price")
        if not isinstance(tp, num) or not isinstance(gp, num):
            p.append(f"{where}: trigger and target need numeric prices")
            continue
        if s.get("direction") == "long" and not (gp > tp and trig.get("condition") == "close_above"):
            p.append(f"{where}: a long scenario needs close_above and a target above the trigger")
        if s.get("direction") == "short" and not (gp < tp and trig.get("condition") == "close_below"):
            p.append(f"{where}: a short scenario needs close_below and a target below the trigger")

    bias = d.get("bias")
    if bias is not None and (not isinstance(bias, dict) or bias.get("direction") not in BIAS):
        p.append("$.bias.direction should be bullish, bearish or neutral")
    for i, e in enumerate(d.get("events") or []):
        if not isinstance(e, dict) or not isinstance(e.get("time"), str) or not isinstance(e.get("title"), str):
            p.append(f"$.events[{i}] needs time and title strings")
    if "not financial advice" not in str(d.get("disclaimer", "")).lower():
        p.append("$.disclaimer should say the data is not financial advice")
    return p


def cmd_validate(args: argparse.Namespace) -> int:
    bad = 0
    for name in args.files:
        try:
            data = json.loads(Path(name).read_text())
        except (OSError, json.JSONDecodeError) as exc:
            print(f"{name}: {exc}", file=sys.stderr)
            bad += 1
            continue
        problems = validate(data)
        if problems:
            bad += 1
            for pr in problems:
                print(f"{name}: {pr}", file=sys.stderr)
        else:
            print(f"{name}: ok")
    return 1 if bad else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", help="build levels JSON from a CSV of bars")
    b.add_argument("--bars", required=True, help="CSV with timestamp,open,high,low,close[,volume]")
    b.add_argument("--symbol", default="MNQ")
    b.add_argument("--name", help="display name, e.g. 'Micro E-mini Nasdaq-100'")
    b.add_argument("--tick", type=float, default=0.25, help="minimum price increment (MNQ 0.25, MGC 0.1)")
    b.add_argument("--round-step", type=float, default=50, help="round-number spacing; 0 to skip")
    b.add_argument("--merge", type=float, help="merge levels closer than this many points")
    b.add_argument("--timeframe", default="15m", help="candle that must close past a trigger")
    b.add_argument("--per-side", type=int, default=2, help="scenarios above and below price")
    b.add_argument("--max-age", type=int, default=30, help="minutes before the last bar counts as stale")
    b.add_argument("--tz", default=DEFAULT_TZ)
    b.add_argument("--source", default="user CSV")
    b.add_argument("--events", help="JSON list of scheduled events to include")
    b.add_argument("--now", help="override the current time (ISO with offset), for testing")
    b.add_argument("--out", default="-", help="output path, or - for stdout")
    b.set_defaults(func=cmd_build)

    v = sub.add_parser("validate", help="check levels JSON files")
    v.add_argument("files", nargs="+")
    v.set_defaults(func=cmd_validate)

    args = ap.parse_args(argv)
    if getattr(args, "round_step", None) == 0:
        args.round_step = None
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
