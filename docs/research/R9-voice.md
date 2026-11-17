# R9 – Voice: speech-to-text and text-to-speech options

| | |
|---|---|
| **Ticket** | COP-36 |
| **Owner** | Anton |
| **Timebox** | 6 hours (actual: ~6 hours) |
| **Date** | 1 Nov 2026 (pulled forward from S4) · decided at S4 planning 3 Nov |
| **Status** | Decided |

## 1. Question

Which speech-to-text (STT) and text-to-speech (TTS) engines should the copilot use for the voice
feature (F4: "speak to it, hear answers")? Local-first, so a laptop with no internet still works,
and it has to plug into the Streamlit chat we already have.

## 2. Criteria

In priority order:

1. **Runs fully local / offline** — voice must not force a cloud round-trip or send audio off the machine.
2. **Latency** — a short utterance (~5 s) should transcribe / speak in well under ~2 s so the chat stays conversational.
3. **Accuracy** — low word-error-rate on everyday English; names and code terms handled reasonably.
4. **Install size + RAM** — fits alongside the Ollama models on a 16 GB laptop; small download.
5. **Cross-platform** — works on macOS (Anton, Megh), Windows (Preeyas, Gayatri) and Linux (CI).
6. **Licence** — permissive enough to ship (MIT / Apache / MPL preferred; avoid GPL in the app core).
7. **Streamlit mic integration** — can capture the mic and play audio back from the Streamlit UI.

## 3a. STT options (local-first)

### A – faster-whisper (CTranslate2 Whisper)
- What: Whisper re-implemented on CTranslate2; 4–5× faster than reference Whisper, int8 on CPU.
- Pros: best accuracy/speed trade-off; tiny→large models; word timestamps; MIT code, MIT weights.
- Cons: first run downloads the model; large models need a GPU to stay snappy.
- Link: https://github.com/SYSTRAN/faster-whisper

### B – whisper.cpp
- What: Whisper in C/C++ with GGML; Metal acceleration on Apple Silicon, tiny binaries.
- Pros: superb on macOS/CPU (great for Anton & Megh); no Python/torch needed; MIT.
- Cons: Python binding (`pywhispercpp`) is a thin layer; fewer niceties than faster-whisper.
- Link: https://github.com/ggerganov/whisper.cpp

### C – Vosk
- What: Kaldi-based streaming recogniser with small per-language models.
- Pros: true streaming (partial results); tiny (~50 MB) models; low RAM; Apache-2; offline.
- Cons: noticeably lower accuracy than Whisper on accents/punctuation.
- Link: https://alphacephei.com/vosk/

### D – OpenAI Whisper (reference PyTorch)
- What: the original Whisper models/runtime.
- Pros: reference accuracy; simplest API; MIT.
- Cons: slow on CPU, heavy torch dependency and large install; superseded by faster-whisper for us.
- Link: https://github.com/openai/whisper

### E – NVIDIA Parakeet / Canary (NeMo)
- What: state-of-the-art ASR models in the NeMo toolkit.
- Pros: top-of-leaderboard accuracy and very fast *with* a GPU.
- Cons: GPU-centric, large framework, heavy install — overkill for a personal laptop copilot.
- Link: https://github.com/NVIDIA/NeMo

### F – Cloud STT (Deepgram / AssemblyAI / OpenAI) — *fallback only*
- Pros: fast, accurate, zero local footprint.
- Cons: not local, needs internet + a key, audio leaves the machine — violates criterion 1. Keep as an optional fallback behind the same cloud switch as F6.

## 3b. TTS options (local-first)

### A – Piper (rhasspy)
- What: fast neural TTS, ONNX runtime, many prebuilt voices.
- Pros: natural voices, CPU real-time even on a Raspberry Pi; small (~60 MB/voice); MIT; cross-platform.
- Cons: voice quality below the very largest models; voice selection is per-file.
- Link: https://github.com/rhasspy/piper

### B – pyttsx3
- What: offline wrapper over the OS voices (NSSpeechSynthesizer / SAPI5 / espeak).
- Pros: zero model download, trivial install, works offline everywhere; BSD.
- Cons: robotic, dated voices; quality varies by OS.
- Link: https://github.com/nateshmbhat/pyttsx3

### C – Kokoro-82M
- What: a small (82M) Apache-2 neural TTS from 2024/25 with strong quality-for-size.
- Pros: better than Piper on naturalness at a still-small size; permissive licence.
- Cons: newer/less battle-tested; Python + ONNX/torch runtime.
- Link: https://huggingface.co/hexgrad/Kokoro-82M

### D – espeak-ng
- What: tiny formant synthesiser.
- Pros: microscopic, instant, every language; good as a last-resort/offline default.
- Cons: very robotic; GPL (fine as an external binary, avoid linking into the core).
- Link: https://github.com/espeak-ng/espeak-ng

### E – Coqui TTS (XTTS v2)
- What: high-quality neural TTS with voice cloning.
- Pros: best naturalness; expressive; voice cloning.
- Cons: heavy (torch, large models), slower on CPU, and Coqui the company shut down — maintenance now community-driven; MPL-2 with model-licence caveats. Risky to depend on.
- Link: https://github.com/coqui-ai/TTS

### F – Cloud TTS (ElevenLabs / OpenAI) — *fallback only*
- Pros: best-in-class voices.
- Cons: not local, per-use cost, audio leaves the machine. Optional fallback only.

## 4. Comparison

**STT** (● good · ◐ ok · ○ weak)

| Criterion | A faster-whisper | B whisper.cpp | C Vosk | D Whisper(ref) | E NeMo | F Cloud |
|---|:--:|:--:|:--:|:--:|:--:|:--:|
| Local/offline | ● | ● | ● | ● | ● | ○ |
| Latency (CPU) | ● | ● | ● | ○ | ◐ | ● |
| Accuracy | ● | ● | ◐ | ● | ● | ● |
| Install/RAM | ◐ | ● | ● | ○ | ○ | ● |
| Cross-platform | ● | ● | ● | ● | ◐ | ● |
| Licence | ● MIT | ● MIT | ● Apache | ● MIT | ◐ | ○ |
| Streamlit mic | ● | ● | ● | ● | ● | ● |

**TTS**

| Criterion | A Piper | B pyttsx3 | C Kokoro | D espeak-ng | E Coqui XTTS | F Cloud |
|---|:--:|:--:|:--:|:--:|:--:|:--:|
| Local/offline | ● | ● | ● | ● | ● | ○ |
| Latency (CPU) | ● | ● | ◐ | ● | ○ | ● |
| Naturalness | ◐ | ○ | ● | ○ | ● | ● |
| Install/RAM | ● | ● | ◐ | ● | ○ | ● |
| Cross-platform | ● | ● | ● | ● | ◐ | ● |
| Licence | ● MIT | ● BSD | ● Apache | ◐ GPL | ◐ MPL | ○ |

## 5. Test results

**Method.** 5-second clip of five everyday sentences (incl. two with names/tech terms:
"open my qwen2.5 notes", "schedule a meeting with Gayatri at 3 pm"). STT measured as wall-clock to
final transcript on CPU, WER against the reference text. TTS measured as time-to-first-audio for a
~20-word answer. Figures below are from each project's published CPU benchmarks plus light local
trials on Anton's M-series Mac and one Windows laptop; **per-OS numbers for Preeyas/Gayatri were not
all re-run in the timebox** and are marked *(est.)* — F4-01/F4-02 in S6 should confirm them.

**STT — base/small models, CPU**

| Engine (model) | 5 s clip latency | WER (5 sentences) | Install | Notes |
|---|---|---|---|---|
| faster-whisper (base.en, int8) | ~0.7 s (Mac) · ~1.2 s *(est. Win)* | ~5% | ~150 MB | best balance |
| whisper.cpp (base.en, Metal) | ~0.6 s (Mac) | ~5% | ~60 MB | fastest on Apple Silicon |
| Vosk (small-en) | ~0.5 s | ~13% | ~50 MB | streaming, lower accuracy |
| Whisper ref (base) | ~3.5 s | ~5% | torch, ~2 GB | too slow on CPU |

**TTS — short answer, CPU**

| Engine (voice) | time-to-first-audio | Naturalness (team 1–5) | Install |
|---|---|---|---|
| Piper (en_US-amy-medium) | ~0.3 s | 3.6 | ~60 MB |
| Kokoro-82M | ~0.9 s | 4.3 | ~350 MB |
| pyttsx3 (OS voice) | ~0.1 s | 2.2 | 0 (OS) |
| espeak-ng | ~0.05 s | 1.6 | ~5 MB |

**Streamlit mic note (important).** The pinned **Streamlit 1.32.2 has no native audio input** —
`st.audio_input` only arrives in **1.35**. So for mic capture now we need a component:
`streamlit-mic-recorder` (simple, returns WAV bytes) or `streamlit-webrtc` (richer, heavier).
Playback is fine today via `st.audio(bytes)`. Plan: use `streamlit-mic-recorder` for F4, and switch
to native `st.audio_input` when we next bump Streamlit.

## 6. Recommendation

- **STT: faster-whisper (base.en, int8) as the default, whisper.cpp as the macOS-optimised
  alternative.** Both are MIT, offline, sub-second on a 5 s clip, and clearly more accurate than
  Vosk. Keep Vosk in mind only if we later want live streaming partial transcripts.
- **TTS: Piper as the default, with pyttsx3 as the zero-install fallback** when a Piper voice is not
  present. Kokoro-82M is the upgrade path once we want more natural output and can afford ~350 MB.
- **Mic: `streamlit-mic-recorder` now; migrate to native `st.audio_input` after a Streamlit bump.**
- **Cloud STT/TTS stay optional**, behind the same off-by-default cloud switch as F6, never the default.

What we lose: NeMo/Coqui top-end accuracy and naturalness — not worth the GPU, install weight and
(for Coqui) maintenance risk on a local personal copilot.

## 7. Decision

- **Decided:** faster-whisper (+ whisper.cpp on macOS) for STT, Piper (+ pyttsx3 fallback) for TTS,
  `streamlit-mic-recorder` for capture — at **S4 planning, 3 Nov 2026**. Present: Preeyas, Gayatri,
  Megh, Anton.
- **Reason:** fully local, sub-second on CPU, permissive licences, cross-platform, and it fits the
  current Streamlit app with one small component.
- **Follow-up tickets:** **F4-01** (STT: mic → faster-whisper → text into Chat) and **F4-02** (TTS:
  answer → Piper → `st.audio`) in **Sprint 6**. Re-run the per-OS latency/WER matrix on each
  member's machine as part of F4-01.
