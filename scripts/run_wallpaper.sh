#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
URL="${1:-http://127.0.0.1:3000/hud?mode=wallpaper}"
echo "Launching Productivity OS HUD wallpaper -> $URL"
echo "Stop anytime with: pkill -f hud_wallpaper.py"
exec "$ROOT/.venv/bin/python" "$ROOT/scripts/hud_wallpaper.py" "$URL"
