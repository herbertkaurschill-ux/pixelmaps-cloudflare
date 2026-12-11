#!/bin/zsh
# Story-Routine: plant jeden Tag um 14:00 (Europe/Berlin) ein Story-Video
# in Buffer ein. Wird von com.pixelmaps.story-daily um 13:50 gestartet.
export PATH="/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export TZ="Europe/Berlin"
PROJ="$HOME/Desktop/pixelmaps-cloudflare"
LOG="$HOME/.n8n/content/review/story-daily.log"
mkdir -p "$(dirname "$LOG")"
exec >>"$LOG" 2>&1
echo "=== $(date '+%Y-%m-%d %H:%M:%S %Z') story-daily ==="
node "$PROJ/scripts/campaign/story-daily.mjs" "$@"
