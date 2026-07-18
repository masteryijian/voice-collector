#!/bin/zsh
set -euo pipefail
LABEL="com.local.voice-supervisor"
launchctl bootout "gui/$UID" "$HOME/Library/LaunchAgents/$LABEL.plist" 2>/dev/null || true
echo "Voice Collector services stopped."
