#!/bin/zsh
set -euo pipefail
ROOT="${0:A:h:h}"
CONFIG="$HOME/.config/voice-collector/config.json"
[[ -f "$CONFIG" ]] || cp "$ROOT/config.example.json" "$CONFIG"
"$ROOT/.venv/bin/python" - "$CONFIG" <<'PY'
import json, secrets, socket, sys
from pathlib import Path
p=Path(sys.argv[1]); data=json.loads(p.read_text())
data.setdefault("web", {})["host"]="0.0.0.0"
mobile=data.setdefault("mobile", {})
mobile["enabled"]=True
mobile.setdefault("maximum_upload_mb", 100)
if not mobile.get("upload_token"):
    mobile["upload_token"]=secrets.token_urlsafe(32)
p.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n")
s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
try:
    s.connect(("10.255.255.255", 1)); ip=s.getsockname()[0]
except Exception:
    ip="MAC-IP"
finally:
    s.close()
print(f"SERVER_URL=http://{ip}:8765")
print(f"UPLOAD_TOKEN={mobile['upload_token']}")
PY
"$ROOT/scripts/stop_services_macos.sh" || true
sleep 2
"$ROOT/scripts/start_services_macos.sh"
