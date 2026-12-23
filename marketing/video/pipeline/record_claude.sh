#!/usr/bin/env bash
# Shot 2: record Claude Code answering the demo question with the aegis-demo MCP server.
#
#   marketing/video/pipeline/record_claude.sh
#
# Needs: vhs, ffmpeg (brew install vhs ffmpeg), and a logged-in `claude`.
# Writes marketing/video/out/clips/shot2.mp4 (1920x1080).
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
AEGIS="$(cd "$HERE/../../.." && pwd)"
CLIPS="$HERE/../out/clips"
mkdir -p "$CLIPS"

# A neutral working folder, so the recording never shows a home path or repo name.
DEMO_DIR=/tmp/aegis-demo
mkdir -p "$DEMO_DIR"
cat > "$DEMO_DIR/mcp.json" <<EOF
{"mcpServers": {"aegis-demo": {
  "command": "$(command -v uv)",
  "args": ["--directory", "$AEGIS", "run", "--no-config", "aegis-finance-mcp"],
  "env": {"AEGIS_DEMO_SAMPLE": "1"}
}}}
EOF

cd "$HERE"
vhs claude.tape

# Every tool on screen must be Aegis's.
if grep -E "\(MCP\)" "$CLIPS/shot2_raw.txt" | grep -qv "aegis-demo"; then
  echo "Another tool appeared in the recording:"; grep -E "\(MCP\)" "$CLIPS/shot2_raw.txt" | sort -u | head
  exit 1
fi

# Crop the top 370 px (where the startup banner sits) -> 1920x1080.
ffmpeg -v error -y -i "$CLIPS/shot2_raw.mp4" -vf "crop=1920:1080:0:370" \
  -c:v libx264 -pix_fmt yuv420p -crf 18 "$CLIPS/shot2.mp4"
echo "Wrote $CLIPS/shot2.mp4 ($(ffprobe -v error -show_entries format=duration -of csv=p=0 "$CLIPS/shot2.mp4") s)"
