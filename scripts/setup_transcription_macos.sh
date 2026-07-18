#!/bin/zsh
set -euo pipefail
ROOT="${0:A:h:h}"
MODEL_DIR="$HOME/VoiceCollectorData/models"
MODEL="$MODEL_DIR/ggml-small.bin"
mkdir -p "$MODEL_DIR"
if ! command -v whisper-cli >/dev/null 2>&1; then
  brew install whisper-cpp
fi
if [[ ! -s "$MODEL" ]]; then
  echo "Downloading multilingual Whisper small model (about 466 MB)..."
  curl -L --fail --retry 3 --progress-bar \
    -o "$MODEL.part" \
    "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.bin"
  mv "$MODEL.part" "$MODEL"
fi
"$ROOT/.venv/bin/python" -m voice_collector.transcriber
