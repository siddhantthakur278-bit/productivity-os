#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
URL="${1:-http://127.0.0.1:3000/hud}"
BIN="$ROOT/.cache/hud_wallpaper"
mkdir -p "$ROOT/.cache"
if [ ! -x "$BIN" ] || [ "$ROOT/scripts/hud_wallpaper.swift" -nt "$BIN" ]; then
  swiftc -O "$ROOT/scripts/hud_wallpaper.swift" -framework Cocoa -framework WebKit -o "$BIN"
fi
echo "Launching Productivity OS HUD wallpaper -> $URL"
echo "Stop anytime with: pkill -f hud_wallpaper"
exec "$BIN" "$URL"
