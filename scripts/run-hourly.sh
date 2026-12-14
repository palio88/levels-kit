#!/usr/bin/env bash
# Run the hourly levels refresh during the CME Globex session only.
#
# Example crontab (times in Central, five minutes past each hour):
#   CRON_TZ=America/Chicago
#   5 * * * 0-5  /path/to/levels-kit/scripts/run-hourly.sh >> /path/to/levels-kit/hourly.log 2>&1
#
# Two modes:
#   BARS=/path/to/bars.csv  build from your own bar data with tools/levels.py (no AI needed)
#   otherwise               run the hourly prompt with an agent CLI (default: Claude Code)
set -euo pipefail
cd "$(dirname "$0")/.."

# Skip outside Sun 5 PM - Fri 4 PM Central and during the 4-5 PM daily break.
in_session=$(TZ=America/Chicago date +"%u %H" | awk '{d=$1; h=$2+0;
  if (d==6) print 0;                     # Saturday
  else if (d==7 && h<17) print 0;        # Sunday before the open
  else if (d==5 && h>=16) print 0;       # Friday after the close
  else if (h==16) print 0;               # daily break
  else print 1}')
[ "$in_session" = "1" ] || { echo "$(date -Is) outside session, skipped"; exit 0; }

SYMBOL="${SYMBOL:-MNQ}"
OUT="${OUT:-data.json}"

if [ -n "${BARS:-}" ]; then
  python3 tools/levels.py build --bars "$BARS" --symbol "$SYMBOL" --out "$OUT.tmp"
else
  ${AGENT_CMD:-claude -p} "$(cat prompts/hourly-levels.md)

Write the file to $OUT.tmp instead of $OUT." >/dev/null
fi

python3 tools/levels.py validate "$OUT.tmp"
mv "$OUT.tmp" "$OUT"
echo "$(date -Is) wrote $OUT"

# Optional: publish where your widget reads it (a GitHub Gist, a bucket, your
# own server). Add that command here.
