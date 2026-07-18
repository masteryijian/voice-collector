# Practice notes: building a local-first voice pipeline

This document records the engineering practice behind Voice Collector. It describes what was built, what failed conceptually, and which principles are worth reusing. It intentionally contains no names, personal recordings, device identifiers, local addresses or credentials.

## 1. Start with a reliability layer, not an assistant

The project was split into two layers:

1. **Capture infrastructure:** microphone input, VAD, segmentation, local files, queues, transfer, transcription and health monitoring.
2. **Understanding:** summaries, tasks, search, diary generation and a future local assistant.

The sequence matters:

```text
reliable capture -> accurate transcription -> structured text -> AI understanding
```

An advanced language model cannot repair missing audio, clipped sentence openings or ambiguous timestamps. The first milestone was therefore a recoverable data path rather than an impressive assistant demo.

## 2. Treat devices differently

The original idea used Mac, iPhone, iPad and Apple Watch, but the devices are not interchangeable:

| Device | Role | Reason |
| --- | --- | --- |
| Mac | Long-running collector, final storage, SQLite, Whisper and web UI | Power, storage and fewer background restrictions |
| iPhone/iPad | Mobile capture, durable upload queue and Watch relay | Better battery and network access than Watch |
| Apple Watch | Fast manual entry and supplementary capture | Always available, but heavily battery- and background-constrained |

The practical rule became: **Watch starts quickly, iPhone relays, Mac stores and processes.**

## 3. Store first, send later

The most important reliability decision was to make network success optional at recording time:

```text
finish clip
-> save locally
-> enqueue
-> attempt transfer
-> wait for acknowledgement
-> delete the sender's copy
```

Responsibility moves only after acknowledgement. The Watch retains a clip until the phone accepts it; the phone retains it until the Mac accepts it; the Mac retains the source audio even when transcription fails.

This is a small store-and-forward system. It prefers eventual delivery over immediate delivery.

## 4. VAD details that changed quality

Voice Activity Detection only answers whether a window sounds like speech. It is not transcription.

Two implementation details mattered:

- A roughly **500 ms pre-roll** preserves audio from immediately before the VAD trigger, reducing clipped first syllables.
- Environment calibration can drive a dynamic energy threshold instead of assuming that a quiet room, car and street have the same noise floor.

The Mac can afford a model such as Silero VAD. The Watch uses a lighter energy-based decision to reduce battery and compute cost. Equal goals do not require equal algorithms on unequal devices.

## 5. Separate immediate communication from durable delivery

WatchConnectivity offers different semantics:

- `sendMessage` is useful for reachability tests and an immediate handoff request.
- `transferFile` and queued user info are useful when the counterpart may be suspended.

The UI must not translate a failed real-time ping into “all transfer has failed.” A useful status model distinguishes reachability, queued files, last acknowledgement and retry state.

## 6. Handoff is a state machine

When Watch battery becomes low, it asks the iPhone to start the same capture mode. The Watch should stop only after the phone confirms that it has started. Otherwise a permission, reachability or background failure can create a silent recording gap.

The reusable lesson is broader than the selected battery thresholds: **confirm the successor before releasing the current responsibility.**

## 7. Decouple failure domains on the Mac

The Mac side separates four logical responsibilities:

- **Collector:** microphone, VAD, segment files and metadata.
- **Transcriber:** claims pending jobs and invokes whisper.cpp.
- **Web:** status, playback, upload and retry controls.
- **Supervisor:** one process lock, child health and restart policy.

A slow or failed transcript must not block capture. A web error must not stop the recorder. SQLite records task state and metadata while audio remains in ordinary files.

## 8. Observe outcomes, not only processes

“The process is running” is weak evidence. The useful signals are:

- last collector heartbeat;
- last successfully saved clip;
- last successful transcription;
- pending and failed queue counts;
- disk usage;
- microphone state;
- child restart count.

This makes partial failures visible and tells the user whether the system is likely to recover automatically.

## 9. Local-first trade-offs

Local processing keeps source audio out of third-party speech APIs and removes recurring transcription charges. A bearer token limits the mobile upload endpoint on the local network; management and deletion remain loopback-only by default.

Local-first is not “security solved.” The operator still owns device encryption, backups, retention, deletion, OS updates and safe remote access. If remote access is added, a private network such as a VPN is preferable to directly exposing the service port.

## 10. What is implemented and what remains

Implemented in this repository:

- Mac audio segmentation with pre-roll and Silero VAD;
- local files plus SQLite metadata;
- retention and storage limits;
- supervisor health and restart handling;
- independent whisper.cpp transcription with retry;
- loopback web UI and token-authenticated mobile upload;
- iPhone/iPad capture, VAD and offline queue;
- Apple Watch capture, queued file transfer and confirmed low-battery handoff.

Still future work:

- end-to-end encrypted device enrolment and token revocation;
- documented backup and retention workflows;
- stronger automated coverage for mobile queue recovery and Watch handoff;
- transcript search, daily summaries and the local assistant layer;
- accessibility, localisation and long-duration battery measurement.

## 11. Privacy and consent

This repository contains code only. It excludes recordings, transcripts, runtime databases, tokens, signing identifiers and personal Xcode state. Users must understand and follow the recording and consent rules that apply where they live and work.
