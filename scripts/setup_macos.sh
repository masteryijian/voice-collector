#!/bin/zsh
set -euo pipefail
ROOT="${0:A:h:h}"
VENV="$ROOT/.venv"
CONFIG_DIR="$HOME/.config/voice-collector"
if command -v python3.12 >/dev/null 2>&1; then
  PYTHON="$(command -v python3.12)"
elif command -v python3.13 >/dev/null 2>&1; then
  PYTHON="$(command -v python3.13)"
else
  PYTHON="$(command -v python3)"
fi
PY_MINOR="$($PYTHON -c 'import sys; print(sys.version_info.minor)')"
if (( PY_MINOR >= 14 )); then
  echo "Python 3.14 is not supported by all audio dependencies yet."
  echo "Install Python 3.12 first: brew install python@3.12"
  exit 2
fi
mkdir -p "$CONFIG_DIR" "$HOME/Library/LaunchAgents" "$HOME/VoiceCollectorData"
[[ -f "$CONFIG_DIR/config.json" ]] || cp "$ROOT/config.example.json" "$CONFIG_DIR/config.json"
if [[ -x "$VENV/bin/python" ]]; then
  EXISTING_MINOR="$($VENV/bin/python -c 'import sys; print(sys.version_info.minor)')"
  if (( EXISTING_MINOR >= 14 )); then
    echo "Existing .venv uses Python 3.14. Remove it once with: rm -rf .venv"
    exit 2
  fi
fi
"$PYTHON" -m venv "$VENV"
"$VENV/bin/pip" install --upgrade pip
"$VENV/bin/pip" install -e "$ROOT"
sed -e "s|__ROOT__|$ROOT|g" -e "s|__HOME__|$HOME|g" "$ROOT/launchd/com.local.voice-supervisor.plist.template" > "$HOME/Library/LaunchAgents/com.local.voice-supervisor.plist"
echo "Installed. First test the microphone in Terminal:"
echo "$VENV/bin/python -m voice_collector.collector --list-devices"
echo "$VENV/bin/python -m voice_collector.collector"
