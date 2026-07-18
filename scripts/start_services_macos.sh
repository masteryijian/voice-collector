#!/bin/zsh
set -euo pipefail
LABEL="com.local.voice-supervisor"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

if launchctl print "gui/$UID/$LABEL" >/dev/null 2>&1; then
  echo "Voice Collector supervisor is already registered. No duplicate started."
  open http://127.0.0.1:8765
  exit 0
fi

# Safely unload registrations left by v0.1/v0.2.
for legacy in collector web transcriber; do
  launchctl bootout "gui/$UID" "$HOME/Library/LaunchAgents/com.local.voice-$legacy.plist" 2>/dev/null || true
done

# Stop any unregistered legacy children. v0.3 itself is protected by a lock.
pkill -f "voice_collector.collector" 2>/dev/null || true
pkill -f "voice_collector.web" 2>/dev/null || true
pkill -f "voice_collector.transcriber" 2>/dev/null || true

launchctl bootstrap "gui/$UID" "$PLIST"
echo "Voice Collector supervisor started."
sleep 2
launchctl print "gui/$UID/$LABEL" | grep -E "state =|pid =" || true
open http://127.0.0.1:8765
