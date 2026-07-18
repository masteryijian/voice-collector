from datetime import datetime

import numpy as np

from voice_collector.database import connect, is_paused, set_paused
from voice_collector.segmenter import SpeechSegmenter
from voice_collector.transcriber import claim_next


def test_database_pause(tmp_path):
    db = connect(tmp_path / "voice.db")
    assert not is_paused(db)
    set_paused(db, True)
    assert is_paused(db)


def test_segmenter_emits_clip():
    seg = SpeechSegmenter(16000, 512, 500, 192, 1000, 500, 120, 0.55)
    now = datetime.now().astimezone()
    chunk = np.zeros(512, dtype=np.float32)
    result = None
    for _ in range(20):
        seg.feed(chunk, 0.9, now)
    for _ in range(40):
        result = seg.feed(chunk, 0.0, now) or result
    assert result is not None
    assert len(result.samples) >= 16000


def test_existing_database_migrates_and_claims(tmp_path):
    db = connect(tmp_path / "voice.db")
    db.execute("INSERT INTO clips(started_at,ended_at,duration_ms,audio_path,format,vad_peak) VALUES(?,?,?,?,?,?)",
               ("2026-01-01T00:00:00+00:00", "2026-01-01T00:00:01+00:00", 1000, "/tmp/a.opus", "opus", 0.9))
    db.commit()
    row = claim_next(db, 3)
    assert row is not None
    state = db.execute("SELECT transcription_status,transcription_attempts FROM clips WHERE id=?", (row["id"],)).fetchone()
    assert tuple(state) == ("processing", 1)
