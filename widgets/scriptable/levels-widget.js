// levels-widget.js - an iOS Home Screen widget for the levels kit.
// Runs in Scriptable (free on the App Store): https://scriptable.app
//
// Setup
//   1. Put your levels JSON somewhere the phone can read it:
//        - a URL (a raw GitHub Gist, S3, your own server), set in DATA_URL below
//          or in the widget's Parameter field, or
//        - a file named levels.json in iCloud Drive > Scriptable.
//   2. Add a Scriptable widget, pick this script, choose small, medium or large.
//   3. Tap the widget to Pause or Go. Paused hides the levels until you tap Go.
//
// Reference levels and conditional scenarios only. Not financial advice.

const DATA_URL = "";                // e.g. "https://gist.githubusercontent.com/<you>/<id>/raw/levels.json"
const LOCAL_FILE = "levels.json";   // used when no URL is set
const STALE_MINUTES = 90;           // older data is shown dimmed with a warning
const PAUSE_KEY = "levels-kit.paused";

const C = {
  bg: Color.dynamic(new Color("#FFFFFF"), new Color("#111317")),
  text: Color.dynamic(new Color("#14161A"), new Color("#F2F3F5")),
  muted: Color.dynamic(new Color("#6B7280"), new Color("#9AA0AA")),
  long: Color.dynamic(new Color("#0F7B4A"), new Color("#3DD68C")),
  short: Color.dynamic(new Color("#B42318"), new Color("#FF6B6B")),
  warn: Color.dynamic(new Color("#9A6700"), new Color("#F5C451")),
};

// ------------------------------------------------------------------ data

async function loadData() {
  const url = (args.widgetParameter || DATA_URL || "").trim();
  if (url) {
    const req = new Request(url);
    req.timeoutInterval = 15;
    return await req.loadJSON();
  }
  const fm = FileManager.iCloud();
  const path = fm.joinPath(fm.documentsDirectory(), LOCAL_FILE);
  if (!fm.fileExists(path)) throw new Error(`No DATA_URL and no ${LOCAL_FILE} in iCloud Drive > Scriptable`);
  await fm.downloadFileFromiCloud(path);
  return JSON.parse(fm.readString(path));
}

function isPaused() {
  return Keychain.contains(PAUSE_KEY) && Keychain.get(PAUSE_KEY) === "1";
}

function setPaused(on) {
  Keychain.set(PAUSE_KEY, on ? "1" : "0");
}

function minutesOld(iso) {
  const t = new Date(iso).getTime();
  return isNaN(t) ? Infinity : (Date.now() - t) / 60000;
}

function fmt(n) {
  if (n === null || n === undefined) return "—";
  return Number(n).toLocaleString("en-US", { maximumFractionDigits: 2 });
}

// ------------------------------------------------------------------ views

function text(stack, value, size, color, weight = "regular") {
  const t = stack.addText(String(value));
  t.font = weight === "bold" ? Font.boldSystemFont(size)
    : weight === "semibold" ? Font.semiboldSystemFont(size)
    : Font.systemFont(size);
  t.textColor = color;
  t.lineLimit = 1;
  t.minimumScaleFactor = 0.7;
  return t;
}

function header(w, d, family) {
  const row = w.addStack();
  row.centerAlignContent();
  text(row, d.symbol || "Levels", family === "small" ? 13 : 15, C.text, "bold");
  row.addSpacer(6);
  text(row, d.window?.label || "", family === "small" ? 12 : 13, C.muted, "semibold");
  row.addSpacer();
  if (family !== "small" && d.price?.last != null) {
    text(row, fmt(d.price.last), 13, d.price.confirmed ? C.text : C.warn, "semibold");
  }
}

function scenarioRow(w, s, size) {
  const row = w.addStack();
  row.centerAlignContent();
  const dot = row.addText(s.direction === "long" ? "▲" : "▼");
  dot.font = Font.systemFont(size - 2);
  dot.textColor = s.direction === "long" ? C.long : C.short;
  row.addSpacer(5);
  const t = text(row, s.text, size, C.text);
  t.lineLimit = 2;
}

function pausedView(w, family) {
  w.addSpacer();
  text(w, "Paused", family === "small" ? 18 : 22, C.text, "bold");
  w.addSpacer(4);
  text(w, "Tap to Go", 13, C.muted);
  w.addSpacer();
}

function errorView(w, err) {
  text(w, "Levels unavailable", 15, C.text, "bold");
  w.addSpacer(4);
  const t = text(w, String(err.message || err), 11, C.muted);
  t.lineLimit = 4;
}

function levelsView(w, d, family) {
  const age = minutesOld(d.generated_at);
  const stale = age > STALE_MINUTES;
  header(w, d, family);
  w.addSpacer(family === "small" ? 6 : 8);

  const maxRows = family === "small" ? 2 : family === "medium" ? 4 : 6;
  const ordered = [...(d.scenarios || [])].sort((a, b) =>
    Math.abs(a.trigger.price - (d.price?.last ?? a.trigger.price)) -
    Math.abs(b.trigger.price - (d.price?.last ?? b.trigger.price)));
  const rows = ordered.slice(0, maxRows);
  if (!rows.length) text(w, "No scenarios this hour", 13, C.muted);
  for (const s of rows) {
    scenarioRow(w, s, family === "small" ? 11 : 13);
    w.addSpacer(family === "small" ? 3 : 5);
  }

  if (family === "large") {
    if (d.bias?.summary) {
      w.addSpacer(4);
      const b = text(w, d.bias.summary, 12, C.muted);
      b.lineLimit = 3;
    }
    const next = (d.events || []).find(e => new Date(e.time).getTime() > Date.now());
    if (next) {
      w.addSpacer(4);
      const when = new Date(next.time).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });
      text(w, `Next: ${when} ${next.title}`, 12, next.impact === "high" ? C.warn : C.muted, "semibold");
    }
  }

  w.addSpacer();
  const foot = w.addStack();
  if (stale || d.price?.confirmed === false) {
    text(foot, stale ? `Old data (${Math.round(age)} min)` : "Price not confirmed", 10, C.warn, "semibold");
  } else {
    const t = foot.addDate(new Date(d.generated_at));
    t.applyRelativeStyle();
    t.font = Font.systemFont(10);
    t.textColor = C.muted;
  }
  foot.addSpacer();
  text(foot, "Not advice", 10, C.muted);
}

async function build(family) {
  const w = new ListWidget();
  w.backgroundColor = C.bg;
  w.setPadding(12, 14, 12, 14);
  w.refreshAfterDate = new Date(Date.now() + 15 * 60000);
  if (isPaused()) {
    pausedView(w, family);
    return w;
  }
  try {
    levelsView(w, await loadData(), family);
  } catch (err) {
    errorView(w, err);
  }
  return w;
}

// ------------------------------------------------------------------ entry

if (config.runsInWidget) {
  Script.setWidget(await build(config.widgetFamily || "medium"));
} else {
  const a = new Alert();
  a.title = isPaused() ? "Levels are paused" : "Levels are on";
  a.message = "Pause hides the levels on your Home Screen until you tap Go.";
  a.addAction(isPaused() ? "Go" : "Pause");
  a.addAction("Preview");
  a.addCancelAction("Close");
  const pick = await a.presentSheet();
  if (pick === 0) setPaused(!isPaused());
  if (pick === 1) (await build("large")).presentLarge();
}
Script.complete();
