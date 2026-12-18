# Voice layer

- `stt.py`: speech to text for the Chat page (COP-125). faster-whisper `base.en`, int8, on the
  CPU, as decided in `docs/research/R9-voice.md`. The recording stays on the laptop; the model is
  downloaded once from Settings → Voice input, through the egress gate.
- Text to speech (Piper, R9) is not built yet.
