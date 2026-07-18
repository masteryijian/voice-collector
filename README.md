# Voice Collector

A local-first voice capture pipeline for macOS, iPhone, iPad and Apple Watch.

Voice Collector is not designed as a simple recorder. It explores how multiple devices can capture speech, keep every completed clip safe while offline, transfer responsibility with acknowledgements, transcribe locally and expose enough health information to diagnose partial failure.

> **Status:** experimental reference implementation. It is suitable for learning and controlled personal testing, not covert recording or safety-critical use.

## Why this project is interesting

- **Local first:** source audio and transcripts stay on the operator's devices.
- **Store first, send later:** a sender keeps its local copy until the next node confirms receipt.
- **Device-aware:** Mac, iPhone/iPad and Watch use different strategies based on power and platform constraints.
- **Loosely coupled:** capture, web, transcription and supervision fail independently.
- **Observable:** heartbeats, queue depth, retries, disk usage and recent successful work are more useful than a green process light.

The full engineering retrospective is in [Practice notes](docs/PRACTICE_NOTES.md).

## Architecture

```text
Apple Watch --queued WatchConnectivity--> iPhone/iPad
                                              |
                                              | authenticated local upload
                                              v
Mac collector --> audio files + SQLite --> whisper.cpp
      |                    |                    |
      +-------------- supervisor --------------+
                           |
                       local web UI
```

## Implemented features

### Mac

- 16 kHz mono microphone capture.
- Silero VAD with sentence-level segmentation and approximately 500 ms pre-roll.
- Opus output when FFmpeg is available, safe WAV fallback otherwise.
- SQLite metadata, WAL mode and service heartbeats.
- Retention and disk-cap enforcement.
- Independent whisper.cpp worker with retry.
- Local playback, deletion, pause and retry UI.
- Single-instance supervisor and launchd templates.
- Token-authenticated mobile upload endpoint; management routes stay loopback-only.

### Apple platforms

- iPhone/iPad recording, user-started background VAD and offline upload queue.
- Native Apple Watch companion with recording and lightweight VAD.
- Background Watch-to-iPhone file delivery.
- Confirmed low-battery handoff request from Watch to iPhone.
- Upload token stored in Keychain rather than source code.

## Repository layout

```text
voice_collector/        macOS Python services
tests/                  core Python tests
scripts/                setup and service helpers
launchd/                launchd templates
apple/VoiceCollectorNative/
                        native iPhone/iPad + Watch project
docs/PRACTICE_NOTES.md  implementation retrospective
```

## macOS setup

Requirements: macOS, Python 3.11–3.13 and a working microphone.

```bash
chmod +x scripts/*.sh
./scripts/setup_macos.sh
.venv/bin/python -m voice_collector.collector --list-devices
.venv/bin/python -m voice_collector.collector
```

In a second terminal:

```bash
.venv/bin/python -m voice_collector.web
```

Open <http://127.0.0.1:8765>. After foreground testing and granting microphone permission, start the supervised services:

```bash
./scripts/start_services_macos.sh
```

The real configuration is created at `~/.config/voice-collector/config.json`. Do not commit it. The web UI binds to loopback by default; do not expose it directly to an untrusted network.

## Local transcription

```bash
./scripts/setup_transcription_macos.sh
```

The helper installs whisper.cpp and downloads its multilingual small model. Transcription is independent of collection: failed jobs can retry without stopping the microphone pipeline.

## Connect the Apple client

Generate a random upload token and enable local-network upload:

```bash
./scripts/enable_mobile_upload_macos.sh
```

Then follow [the Apple client instructions](apple/VoiceCollectorNative/README.md). Enter the Mac's local URL and generated token in the app. No real token, local address, signing identity or personal developer-team identifier is stored in this repository.

## Test

```bash
.venv/bin/pytest -q
xcodebuild -project apple/VoiceCollectorNative/VoiceCollectorNative.xcodeproj -list
xcodebuild -project apple/VoiceCollectorNative/VoiceCollectorNative.xcodeproj \
  -scheme VoiceCollectorNative \
  -destination 'generic/platform=iOS Simulator' \
  CODE_SIGNING_ALLOWED=NO build
xcodebuild -project apple/VoiceCollectorNative/VoiceCollectorNative.xcodeproj \
  -target 'VoiceCollectorWatch Watch App' \
  -sdk watchsimulator \
  CODE_SIGNING_ALLOWED=NO build
```

Hardware behavior such as background recording, WatchConnectivity delivery and low-battery handoff still requires testing on a paired iPhone and Apple Watch.

## Privacy and lawful use

- Inform people who may be recorded and obtain consent where required.
- Do not use the project for covert or unlawful surveillance.
- Protect the Mac account, mobile devices, configuration and backups.
- Keep the web management interface private.
- Define a retention period and delete audio that is no longer needed.

## 中文简介

这是一个本地优先的跨设备语音采集实验：Mac 负责长期保存、转写和状态管理，iPhone/iPad 负责移动采集与离线队列，Apple Watch 负责快速启动和补充采集。系统优先保证“先保存、确认后交接”，再考虑总结、搜索和本地 AI Assistant。

详细实践总结见 [`docs/PRACTICE_NOTES.md`](docs/PRACTICE_NOTES.md)。仓库不包含姓名、录音、转写内容、Token、Apple Team ID、真实局域网地址或个人 Xcode 状态。
