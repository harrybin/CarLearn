# ADR 004 – Offline TTS with sherpa-onnx/Piper and MP3 with LAME

- Status: Accepted
- Date: 2026-12-06

## Context

TTS and MP3 generation must run in our own code, without a cloud service (ADR 002). The app needs exact timestamps per segment to fade in visuals in sync.

## Options

| Option | Assessment |
|---|---|
| **sherpa-onnx + Piper `de_DE-thorsten-high`** | Offline, ONNX runtime, wheels for Windows/Linux/macOS; voice CC0; good German quality |
| Coqui XTTS | High quality, but GPU-heavy, license (CPML) not free |
| Windows SAPI | Windows only, low voice quality, license tied to the OS |
| eSpeak NG | Free, but robotic |

MP3: `lameenc` (LAME as a wheel, no ffmpeg needed) vs. ffmpeg subprocess (additional binary dependency).

## Decision

- **TTS:** sherpa-onnx with the Piper voice `de_DE-thorsten-high` (CC0). Studio synthesizes **segment by segment**; `startMs/endMs` follow exactly from the number of generated samples (plus defined pauses). No word timestamps from the engine are needed.
- **MP3:** `lameenc`, 24 kHz, mono, 64 kbit/s (CBR). ID3v2 chapters (CHAP/CTOC) via `mutagen`, so that third-party players also show chapters.
- The voice model is downloaded on Studio's first start and verified via SHA-256.

## Consequences

- No per-character costs, no network for TTS.
- Generation runs on the CPU; runtime approx. real-time factor < 0.3 on current PCs (to be measured in M2).
- The LAME encoder delay is taken into account when computing cue times (gapless header/padding), test in M2.
