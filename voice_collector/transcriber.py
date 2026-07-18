from __future__ import annotations

import argparse
import logging
import shutil
import signal
import sqlite3
import subprocess
import tempfile
import time
from datetime import datetime
from pathlib import Path

from .config import load_config
from .database import connect


LOG = logging.getLogger("voice-transcriber")


def resolve_binary(value: str) -> str:
    found = shutil.which(value)
    if found:
        return found
    path = Path(value).expanduser()
    if path.is_file():
        return str(path)
    for prefix in (Path("/opt/homebrew/bin"), Path("/usr/local/bin")):
        candidate = prefix / value
        if candidate.is_file():
            return str(candidate)
    raise FileNotFoundError(f"Whisper binary not found: {value}")


def claim_next(db: sqlite3.Connection, maximum_attempts: int) -> sqlite3.Row | None:
    db.execute("BEGIN IMMEDIATE")
    row = db.execute(
        "SELECT * FROM clips WHERE transcription_status IN ('pending','failed') "
        "AND transcription_attempts < ? ORDER BY started_at LIMIT 1",
        (maximum_attempts,),
    ).fetchone()
    if not row:
        db.commit()
        return None
    db.execute(
        "UPDATE clips SET transcription_status='processing', "
        "transcription_attempts=transcription_attempts+1, transcription_error=NULL WHERE id=?",
        (row["id"],),
    )
    db.commit()
    return row


def transcribe(binary: str, model: Path, audio: Path, language: str, threads: int) -> str:
    if not audio.is_file():
        raise FileNotFoundError(f"Audio file missing: {audio}")
    with tempfile.TemporaryDirectory(prefix="voice-transcribe-") as tmp:
        tmp_path = Path(tmp)
        wav = tmp_path / "input.wav"
        ffmpeg = resolve_binary("ffmpeg")
        converted = subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(audio),
             "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)],
            capture_output=True, text=True, timeout=180,
        )
        if converted.returncode:
            raise RuntimeError(f"FFmpeg conversion failed: {converted.stderr.strip()}")
        output_prefix = tmp_path / "result"
        command = [binary, "-m", str(model), "-f", str(wav), "-l", language,
                   "-t", str(threads), "-otxt", "-of", str(output_prefix), "-nt", "-np"]
        result = subprocess.run(command, capture_output=True, text=True, timeout=600)
        output_file = output_prefix.with_suffix(".txt")
        if result.returncode or not output_file.exists():
            detail = (result.stderr or result.stdout).strip()[-2000:]
            raise RuntimeError(f"whisper-cli failed ({result.returncode}): {detail}")
        return " ".join(output_file.read_text(encoding="utf-8").split()).strip()


def run(config_path: str | None) -> None:
    cfg = load_config(config_path)
    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(cfg.data_dir / "transcriber.log"), logging.StreamHandler()])
    binary = resolve_binary(cfg.transcription.binary)
    model = Path(cfg.transcription.model).expanduser().resolve()
    if not model.is_file():
        raise FileNotFoundError(f"Whisper model not found: {model}")
    db = connect(cfg.data_dir / "voice.db")
    # A previous forced shutdown may leave one item processing.
    db.execute("UPDATE clips SET transcription_status='pending' WHERE transcription_status='processing'")
    db.commit()
    stopping = False

    def stop(*_: object) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    LOG.info("Starting binary=%s model=%s", binary, model)
    while not stopping:
        db.execute("INSERT INTO heartbeat(service,updated_at,detail) VALUES('transcriber',datetime('now'),'running') "
                   "ON CONFLICT(service) DO UPDATE SET updated_at=excluded.updated_at,detail=excluded.detail")
        db.commit()
        row = claim_next(db, cfg.transcription.maximum_attempts)
        if not row:
            time.sleep(cfg.transcription.poll_seconds)
            continue
        try:
            text = transcribe(binary, model, Path(row["audio_path"]), cfg.transcription.language,
                              cfg.transcription.threads)
            db.execute("UPDATE clips SET transcript=?,transcription_status='done',transcribed_at=?,"
                       "transcription_error=NULL WHERE id=?",
                       (text, datetime.now().astimezone().isoformat(), row["id"]))
            db.commit()
            LOG.info("Transcribed clip=%s text=%s", row["id"], text[:100])
        except Exception as exc:
            db.execute("UPDATE clips SET transcription_status='failed',transcription_error=? WHERE id=?",
                       (str(exc)[:2000], row["id"]))
            db.commit()
            LOG.exception("Transcription failed clip=%s", row["id"])
            time.sleep(2)
    db.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config")
    args = parser.parse_args()
    run(args.config)


if __name__ == "__main__":
    main()
