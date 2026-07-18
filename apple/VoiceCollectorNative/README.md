# Apple client

This is the native iPhone/iPad and Apple Watch companion for Voice Collector. The project was created with Xcode's native **Watch App for Existing iOS App** template so the companion relationship remains explicit and inspectable.

## Before building

1. Open `VoiceCollectorNative.xcodeproj`.
2. Select your own Apple Developer team for both `VoiceCollectorNative` and `VoiceCollectorWatch Watch App`.
3. Replace the example bundle identifiers (`org.example.voicecollector`) if your team requires unique identifiers.
4. Build the iPhone app, allow microphone, local-network and notification permissions, then build the paired Watch app.
5. Open both apps and use the connection test before recording important audio.

The repository intentionally contains no development-team identifier, signing certificate, provisioning profile, upload token or user-specific Xcode data.

## Implemented behavior

- iPhone/iPad recording and background VAD after an explicit user start.
- Local upload queue with retry to the Mac server.
- Apple Watch recording and lightweight local VAD.
- Background Watch-to-iPhone file transfer through WatchConnectivity.
- Low-battery handoff request: the Watch asks the phone to continue the same mode and waits for confirmation.
- Keychain storage for the upload token.

## Important limitation

Apple platforms do not allow a normal app to start indefinite microphone capture silently at arbitrary times. The user starts capture, grants permission and remains responsible for lawful and consensual recording.
