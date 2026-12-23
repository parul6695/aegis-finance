#!/usr/bin/env bash
# Records the feature-tour clips on made-up data, in a throwaway folder:
#   terminal.mp4 (statement import, safeguards), chat.webm, review.webm
# Usage: marketing/video/pipeline/record_features.sh
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
AEGIS="$(cd "$HERE/../../.." && pwd)"
TOUR=/tmp/aegis-tour
rm -rf "$TOUR"; mkdir -p "$TOUR/Downloads" "$TOUR/home" "$HERE/../out/clips"
cp "$AEGIS/data/sample_statement.csv" "$TOUR/Downloads/june-statement.csv"
cp "$AEGIS/data/sample_card_statement.pdf" "$TOUR/Downloads/july-statement.pdf"
printf 'name,qty\nlamp,1\nrug,2\n' > "$TOUR/Downloads/shopping-list.csv"
cp "$HERE/show_guard.py" "$TOUR/"
cat > "$TOUR/env.sh" <<ENV
cd $TOUR
export PS1='$ ' AEGIS_HOME=$TOUR/home AEGIS_STATEMENTS_DIR=$TOUR/statements AEGIS_OFFLINE=1 PUSHOVER_USER= PUSHOVER_TOKEN=
# Blank, so a .env with real bank-sync keys can never put live data in a recording.
export SOPHTRON_USER_ID= SOPHTRON_ACCESS_KEY=
export PATH="$AEGIS/.venv/bin:\$PATH"
ENV
cd "$HERE" && vhs features.tape >/dev/null
SOURCE="$(cd "$TOUR" && source ./env.sh && python -c 'from aegis import analysis; print(analysis.data_source())')"
[ "$SOURCE" = "statements" ] || { echo "Refusing to record alerts: data source is '$SOURCE', not the made-up statements."; exit 1; }
vhs alerts.tape >/dev/null
[ "${1:-}" = "--terminal-only" ] && exit 0
cd "$AEGIS"
AEGIS_HOME="$TOUR/home" uv run --no-config python scripts/run_app.py --demo > "$TOUR/app.log" 2>&1 &
trap 'pkill -f "scripts/run_app.py --demo" || true' EXIT
for _ in $(seq 60); do curl -s -o /dev/null http://127.0.0.1:7870 && break; sleep 2; done
uv run --no-config --with playwright python "$HERE/record_app.py"
