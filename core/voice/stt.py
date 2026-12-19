"""Speech to text for the Chat page (COP-125, R9 follow-up F4-01).

The planner taps the mic in Chat, speaks, and the words land in a box they can edit before
sending. Decided in docs/research/R9-voice.md: faster-whisper with the `base.en` model, int8 on the
CPU (about 0.7 s for a 5 s clip on Anton's Mac, about 5% word error rate).

Privacy (R13): the recording never leaves the laptop.
- The browser sends the clip to this laptop's Streamlit server (over `tailscale serve` from the
  phone), and `transcribe()` reads it from memory. Nothing is written to disk.
- `transcribe()` only loads a model that is already in the data folder, with Hugging Face's
  offline switch on, so it cannot reach the network even if the model is missing.
- The model is fetched once with `download_model()`, which goes through the egress gate as a
  public-web call that carries no user data. It is refused in strict local mode, and logged.

Model files: `<data folder>/models/whisper-base.en/` (git-ignored; `BICHOLIA_DATA_DIR` moves it).
faster-whisper is imported only when it is needed, so the rest of the app runs without it.
"""
from __future__ import annotations

import io
import os
import threading
from pathlib import Path
from typing import Any, Optional

from core.privacy import egress

ROOT = Path(__file__).resolve().parents[2]
MODEL_NAME = "base.en"
MODEL_REPO = "Systran/faster-whisper-base.en"
MODEL_SIZE_MB = 145
DESTINATION = "huggingface"
# The files faster-whisper needs; vocabulary.txt is optional in older exports.
REQUIRED_FILES = ("model.bin", "config.json", "tokenizer.json")

_lock = threading.Lock()
_model: Any = None
_model_path: Optional[Path] = None


class VoiceUnavailable(Exception):
    """Voice input can't run right now. The message says what to do, in plain words."""


def model_dir() -> Path:
    base = Path(os.environ.get("BICHOLIA_DATA_DIR") or ROOT / "data")
    return base / "models" / f"whisper-{MODEL_NAME}"


def model_ready() -> bool:
    """True once the speech model is on this laptop."""
    folder = model_dir()
    return all((folder / name).is_file() for name in REQUIRED_FILES)


def engine_installed() -> bool:
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        return False
    return True


def status() -> str:
    """'ready', 'no_model' or 'no_engine', for the Chat and Settings pages."""
    if not engine_installed():
        return "no_engine"
    return "ready" if model_ready() else "no_model"


def download_model() -> Path:
    """Fetch the speech model once, through the egress gate. Sends no user data.

    Raises egress.EgressDenied in strict local mode; the Settings page explains how to copy the
    folder in by hand instead."""
    if not engine_installed():
        raise VoiceUnavailable("Voice input needs faster-whisper. Run `pip install -r requirements.txt`.")
    url = f"https://huggingface.co/{MODEL_REPO}"
    egress.get_gate().check(DESTINATION, url=url, purpose="downloading the speech model (once)",
                            payload_summary="no personal data", contains_user_data=False)
    from huggingface_hub import snapshot_download

    target = model_dir()
    target.mkdir(parents=True, exist_ok=True)
    snapshot_download(MODEL_REPO, local_dir=str(target))
    return target


def _load_model() -> Any:
    """The cached model, loaded from the data folder only (never from the network)."""
    global _model, _model_path
    folder = model_dir()
    with _lock:
        if _model is not None and _model_path == folder:
            return _model
        if not engine_installed():
            raise VoiceUnavailable("Voice input needs faster-whisper. Run `pip install -r requirements.txt`.")
        if not model_ready():
            raise VoiceUnavailable("The speech model isn't on this laptop yet. "
                                   "Download it once under Settings → Voice input.")
        os.environ["HF_HUB_OFFLINE"] = "1"  # belt and braces: no Hugging Face calls while loading
        from faster_whisper import WhisperModel

        _model = WhisperModel(str(folder), device="cpu", compute_type="int8", local_files_only=True)
        _model_path = folder
        return _model


def reset() -> None:
    """Forget the loaded model (tests, or after the model folder changes)."""
    global _model, _model_path
    with _lock:
        _model, _model_path = None, None


def _samples(audio: bytes) -> Any:
    """16 kHz mono float32 samples from the browser's WAV clip, decoded with the standard library.

    faster-whisper's own decoder goes through PyAV, and PyAV 19 dropped an argument it still
    passes (TypeError on every clip). Anything that isn't a plain PCM WAV goes to faster-whisper
    as before."""
    import wave

    import numpy as np

    try:
        with wave.open(io.BytesIO(audio), "rb") as clip:
            width, channels, rate = clip.getsampwidth(), clip.getnchannels(), clip.getframerate()
            frames = clip.readframes(clip.getnframes())
    except (wave.Error, EOFError):
        return io.BytesIO(audio)
    if width == 2:
        samples = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0
    elif width == 4:
        samples = np.frombuffer(frames, dtype="<i4").astype(np.float32) / 2147483648.0
    elif width == 1:
        samples = (np.frombuffer(frames, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    else:
        return io.BytesIO(audio)
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)
    if rate != 16000 and len(samples):
        target = np.arange(0, len(samples), rate / 16000)
        samples = np.interp(target, np.arange(len(samples)), samples).astype(np.float32)
    return samples


def transcribe(audio: bytes) -> str:
    """Turn a recorded clip (WAV bytes from the browser) into text, on this laptop.

    Returns "" when nothing was said. Raises VoiceUnavailable with a readable message if the
    engine or model is missing or the clip can't be read."""
    if not audio:
        return ""
    model = _load_model()
    try:
        segments, _info = model.transcribe(_samples(audio), language="en", beam_size=1,
                                           vad_filter=True)
        text = " ".join(segment.text.strip() for segment in segments)
    except VoiceUnavailable:
        raise
    except Exception as exc:  # a bad or empty clip; keep the UI free of stack traces
        raise VoiceUnavailable(f"Couldn't read that recording ({exc.__class__.__name__}). Try again.") from exc
    return " ".join(text.split())
