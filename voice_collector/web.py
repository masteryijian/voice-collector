from __future__ import annotations

import argparse
import hmac
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

import uvicorn
from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from .config import load_config
from .database import connect, is_paused, set_paused


HTML = """<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width'>
<title>本地人声收集器</title><style>body{font:16px system-ui;max-width:920px;margin:30px auto;padding:0 16px;background:#f5f5f3;color:#222}
.card{background:white;padding:18px;border-radius:14px;margin:12px 0}button{font:inherit;padding:9px 14px;border:0;border-radius:9px;background:#222;color:white}
.danger{background:#a22}audio{width:100%;margin-top:8px}.muted{color:#666;font-size:14px}.text{line-height:1.55;margin-top:10px;white-space:pre-wrap}input{font:inherit;padding:10px;width:min(420px,70%);border:1px solid #bbb;border-radius:9px}</style></head><body>
<h1>本地人声收集器</h1><div class='card' id='status'>读取状态…</div><div class='card'><input id='q' placeholder='搜索转写文字'><button onclick='refresh()'>搜索</button></div><div id='clips'></div>
<script>async function refresh(){let s=await (await fetch('/api/status')).json();let sv=s.services||{};let line=n=>{let x=sv[n]||{};return `${n}：${x.state||'未知'}${x.pid?' · PID '+x.pid:''} · 重启 ${x.restart_count||0}次`};document.querySelector('#status').innerHTML=`<b>${s.paused?'已暂停':'正在监听'}</b> · 今日 ${s.today_count} 段 · ${(s.today_ms/60000).toFixed(1)} 分钟<br><span class=muted>监管器：${s.supervisor_alive?'正常':'未连接'} · 等待 ${s.pending_count} · 失败 ${s.failed_count} · 磁盘 ${(s.disk_bytes/1048576).toFixed(1)} MB</span><br><br><span class=muted>${line('collector')}<br>${line('web')}<br>${line('transcriber')}</span><br><br><button onclick='toggle(${!s.paused})'>${s.paused?'继续监听':'暂停监听'}</button>`;
let q=document.querySelector('#q').value;let cs=await (await fetch('/api/clips?limit=100&q='+encodeURIComponent(q))).json();document.querySelector('#clips').innerHTML=cs.map(c=>`<div class=card><b>${new Date(c.started_at).toLocaleString()}</b> · ${(c.duration_ms/1000).toFixed(1)} 秒 · <span class=muted>${c.transcription_status||'pending'}</span><button class=danger style='float:right' onclick='del(${c.id})'>删除</button><audio controls preload=none src='/api/clips/${c.id}/audio'></audio><div class=text>${esc(c.transcript||statusText(c))}</div>${c.transcription_status==='failed'?`<button onclick='retry(${c.id})'>重试转写</button>`:''}</div>`).join('')||'<div class=card>没有匹配的录音。</div>'}
function esc(v){let d=document.createElement('div');d.textContent=v;return d.innerHTML}function statusText(c){return c.transcription_status==='processing'?'正在转写…':c.transcription_status==='failed'?('转写失败：'+(c.transcription_error||'')):'等待转写…'}
async function toggle(v){await fetch('/api/pause',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({paused:v})});refresh()}
async function retry(id){await fetch('/api/clips/'+id+'/retry',{method:'POST'});refresh()}async function del(id){if(confirm('确定删除这段录音？')){await fetch('/api/clips/'+id,{method:'DELETE'});refresh()}}refresh();setInterval(refresh,10000)</script></body></html>"""


def create_app(config_path: str | None = None) -> FastAPI:
    cfg = load_config(config_path)
    db_path = cfg.data_dir / "voice.db"
    app = FastAPI(title="Local Voice Collector")

    @app.middleware("http")
    async def local_admin_only(request: Request, call_next):
        # LAN binding is needed for iPhone uploads. All administration, audio
        # playback and deletion APIs remain accessible only on this Mac.
        host = request.client.host if request.client else ""
        is_loopback = host in {"127.0.0.1", "::1", "localhost"}
        if not is_loopback and not request.url.path.startswith("/api/mobile/"):
            return JSONResponse({"detail": "Admin API is local-only"}, status_code=403)
        return await call_next(request)

    def require_mobile_token(authorization: str | None) -> None:
        if not cfg.mobile.enabled or not cfg.mobile.upload_token:
            raise HTTPException(503, "Mobile upload is disabled")
        expected = f"Bearer {cfg.mobile.upload_token}"
        if not authorization or not hmac.compare_digest(authorization, expected):
            raise HTTPException(401, "Invalid upload token")

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return HTML

    @app.get("/api/status")
    def status() -> dict:
        with connect(db_path) as db:
            today = datetime.now().astimezone().date().isoformat()
            row = db.execute("SELECT count(*) n,coalesce(sum(duration_ms),0) ms FROM clips WHERE substr(started_at,1,10)=?", (today,)).fetchone()
            beats = {r["service"]: r["updated_at"] for r in db.execute("SELECT service,updated_at FROM heartbeat")}
            def alive(service: str) -> bool:
                if service not in beats:
                    return False
                stamp = datetime.fromisoformat(beats[service]).replace(tzinfo=timezone.utc)
                return (datetime.now(timezone.utc) - stamp).total_seconds() < 30
            queue = db.execute("SELECT sum(transcription_status='pending') pending,sum(transcription_status='failed') failed FROM clips").fetchone()
            services = {r["service"]: dict(r) for r in db.execute("SELECT service,pid,state,restart_count,started_at,stopped_at,last_exit_code,last_error,updated_at FROM service_processes")}
            disk = sum(p.stat().st_size for p in (cfg.data_dir / 'audio').rglob('*') if p.is_file()) if (cfg.data_dir / 'audio').exists() else 0
            return {"paused": is_paused(db), "today_count": row["n"], "today_ms": row["ms"],
                    "collector_alive": alive("collector"), "transcriber_alive": alive("transcriber"),
                    "supervisor_alive": alive("supervisor"), "services": services,
                    "pending_count": queue["pending"] or 0, "failed_count": queue["failed"] or 0,
                    "disk_bytes": disk}

    @app.get("/api/mobile/health")
    def mobile_health(authorization: str | None = Header(default=None)) -> dict:
        require_mobile_token(authorization)
        return {"ok": True, "server_time": datetime.now().astimezone().isoformat(), "version": "0.5.0"}

    @app.post("/api/mobile/upload")
    async def mobile_upload(
        audio: UploadFile = File(...),
        recorded_at: str = Form(...),
        duration_ms: int = Form(...),
        device_id: str = Form("iphone"),
        authorization: str | None = Header(default=None),
    ) -> dict:
        require_mobile_token(authorization)
        if duration_ms < 100 or duration_ms > 24 * 60 * 60 * 1000:
            raise HTTPException(400, "Invalid duration")
        try:
            started = datetime.fromisoformat(recorded_at.replace("Z", "+00:00")).astimezone()
        except ValueError as exc:
            raise HTTPException(400, "Invalid recorded_at") from exc
        suffix = Path(audio.filename or "recording.m4a").suffix.lower()
        if suffix not in {".m4a", ".mp4", ".wav", ".opus", ".caf"}:
            raise HTTPException(400, "Unsupported audio format")
        safe_device = re.sub(r"[^A-Za-z0-9_-]", "_", device_id)[:40] or "iphone"
        folder = cfg.data_dir / "audio" / started.strftime("%Y/%m/%d")
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{started.strftime('%H-%M-%S-%f')[:-3]}-{safe_device}-{uuid.uuid4().hex[:8]}{suffix}"
        limit = cfg.mobile.maximum_upload_mb * 1024 * 1024
        written = 0
        try:
            with path.open("wb") as output:
                while chunk := await audio.read(1024 * 1024):
                    written += len(chunk)
                    if written > limit:
                        raise HTTPException(413, "Upload too large")
                    output.write(chunk)
        except Exception:
            path.unlink(missing_ok=True)
            raise
        ended = started.timestamp() + duration_ms / 1000
        ended_at = datetime.fromtimestamp(ended, tz=started.tzinfo)
        with connect(db_path) as db:
            cursor = db.execute(
                "INSERT INTO clips(started_at,ended_at,duration_ms,audio_path,format,vad_peak,device_name) "
                "VALUES(?,?,?,?,?,?,?)",
                (started.isoformat(), ended_at.isoformat(), duration_ms, str(path), suffix.lstrip("."), 1.0, safe_device),
            )
            db.commit()
            clip_id = cursor.lastrowid
        return {"ok": True, "clip_id": clip_id, "bytes": written}

    @app.post("/api/pause")
    def pause(body: dict) -> dict:
        with connect(db_path) as db:
            set_paused(db, bool(body.get("paused")))
        return {"ok": True}

    @app.get("/api/clips")
    def clips(limit: int = 100, q: str = "") -> list[dict]:
        with connect(db_path) as db:
            if q.strip():
                rows = db.execute("SELECT id,started_at,ended_at,duration_ms,format,vad_peak,transcript,transcription_status,transcription_error FROM clips WHERE transcript LIKE ? ORDER BY started_at DESC LIMIT ?", (f"%{q.strip()}%", min(limit, 500))).fetchall()
            else:
                rows = db.execute("SELECT id,started_at,ended_at,duration_ms,format,vad_peak,transcript,transcription_status,transcription_error FROM clips ORDER BY started_at DESC LIMIT ?", (min(limit, 500),)).fetchall()
            return [dict(r) for r in rows]

    @app.post("/api/clips/{clip_id}/retry")
    def retry(clip_id: int) -> dict:
        get_clip(clip_id)
        with connect(db_path) as db:
            db.execute("UPDATE clips SET transcription_status='pending',transcription_attempts=0,transcription_error=NULL WHERE id=?", (clip_id,))
            db.commit()
        return {"ok": True}

    def get_clip(clip_id: int):
        db = connect(db_path)
        row = db.execute("SELECT * FROM clips WHERE id=?", (clip_id,)).fetchone()
        db.close()
        if not row:
            raise HTTPException(404)
        return row

    @app.get("/api/clips/{clip_id}/audio")
    def audio(clip_id: int):
        row = get_clip(clip_id)
        path = Path(row["audio_path"])
        if not path.is_file() or cfg.data_dir not in path.resolve().parents:
            raise HTTPException(404)
        return FileResponse(path)

    @app.delete("/api/clips/{clip_id}")
    def delete(clip_id: int) -> dict:
        row = get_clip(clip_id)
        path = Path(row["audio_path"])
        if cfg.data_dir in path.resolve().parents:
            path.unlink(missing_ok=True)
        with connect(db_path) as db:
            db.execute("DELETE FROM clips WHERE id=?", (clip_id,))
            db.commit()
        return {"ok": True}

    return app


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config")
    args = parser.parse_args()
    cfg = load_config(args.config)
    uvicorn.run(create_app(args.config), host=cfg.web.host, port=cfg.web.port)


if __name__ == "__main__":
    main()
