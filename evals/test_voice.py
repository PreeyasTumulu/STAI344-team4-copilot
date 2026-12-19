"""COP-125: voice capture in Chat. Speech to text runs on the laptop and the clip never leaves it.

No real model or microphone: faster-whisper's WhisperModel is swapped for a fake, and AppTest
uploads a few WAV bytes as the recording. Sockets are blocked while transcribing, so any network
call would fail the test. Every test gets its own data folder and egress gate (conftest.py).
"""
import io
import os
import socket
import struct
import sys
import wave
from pathlib import Path
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.components import resources  # noqa: E402
from core.privacy import egress  # noqa: E402
from core.voice import stt  # noqa: E402

CHAT_PAGE = str(ROOT / "app" / "pages" / "1_Chat.py")
SETTINGS_PAGE = str(ROOT / "app" / "pages" / "4_Settings.py")


def silent_wav(seconds: float = 0.5, rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(struct.pack("<h", 0) * int(seconds * rate))
    return buf.getvalue()


class FakeWhisper:
    """Stands in for faster_whisper.WhisperModel and keeps how it was built and called."""

    built = []
    text = " What's pending for the gala? "

    def __init__(self, path, **kwargs):
        FakeWhisper.built.append({"path": path, "env_offline": os.environ.get("HF_HUB_OFFLINE"), **kwargs})
        self.calls = []

    def transcribe(self, audio, **kwargs):
        self.calls.append(audio)
        return iter([SimpleNamespace(text=part) for part in self.text.split("|")]), {}


@pytest.fixture
def fake_engine(monkeypatch, tmp_path):
    pytest.importorskip("faster_whisper")
    monkeypatch.setattr("faster_whisper.WhisperModel", FakeWhisper)
    monkeypatch.delenv("HF_HUB_OFFLINE", raising=False)  # restored after the test
    FakeWhisper.built = []
    FakeWhisper.text = " What's pending for the gala? "
    stt.reset()
    yield FakeWhisper
    stt.reset()


@pytest.fixture
def model_on_disk(tmp_path):
    folder = stt.model_dir()
    folder.mkdir(parents=True)
    for name in stt.REQUIRED_FILES:
        (folder / name).write_text("{}")
    return folder


@pytest.fixture
def no_network(monkeypatch):
    def refuse(*_args, **_kwargs):
        raise AssertionError("voice input tried to use the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


# ------------------------------------------------------------------ speech to text


def test_model_lives_in_the_data_folder(tmp_path):
    assert stt.model_dir() == tmp_path / "models" / "whisper-base.en"
    assert not stt.model_ready()


def test_transcribe_stays_on_the_laptop(fake_engine, model_on_disk, no_network, egress_gate):
    clip = silent_wav()
    assert stt.transcribe(clip) == "What's pending for the gala?"

    built = fake_engine.built[0]
    assert built["path"] == str(model_on_disk)       # the copy in the data folder, not a download
    assert built["local_files_only"] is True
    assert built["env_offline"] == "1"               # Hugging Face's offline switch was on
    assert (built["device"], built["compute_type"]) == ("cpu", "int8")  # R9's choice
    assert egress_gate.read_log() == []              # nothing left the laptop, not even a log line
    assert not list(model_on_disk.parent.parent.glob("**/*.wav"))  # the clip was never saved


def test_model_is_loaded_once(fake_engine, model_on_disk):
    stt.transcribe(silent_wav())
    stt.transcribe(silent_wav())
    assert len(fake_engine.built) == 1


def test_missing_model_says_where_to_get_it_and_downloads_nothing(fake_engine, no_network):
    assert stt.status() == "no_model"
    with pytest.raises(stt.VoiceUnavailable, match="Settings → Voice input"):
        stt.transcribe(silent_wav())
    assert fake_engine.built == []


def test_silence_gives_empty_text(fake_engine, model_on_disk):
    fake_engine.text = ""
    assert stt.transcribe(silent_wav()) == ""
    assert stt.transcribe(b"") == ""


def test_browser_wav_reaches_the_engine_as_16khz_samples(fake_engine, model_on_disk):
    # PyAV 19 broke faster-whisper's own decoder (TypeError on every clip), so a WAV from the
    # browser is decoded here: 48 kHz stereo in, 16 kHz mono float samples out, no file object.
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(48000)
        w.writeframes(struct.pack("<hh", 16384, 16384) * 48000)
    stt.transcribe(buf.getvalue())
    samples = stt._load_model().calls[-1]
    assert samples.dtype.name == "float32" and samples.ndim == 1
    assert len(samples) == 16000
    assert abs(float(samples.mean()) - 0.5) < 1e-3


def test_unreadable_clip_is_a_readable_error(fake_engine, model_on_disk, monkeypatch):
    def broken(self, audio, **kwargs):
        raise ValueError("no audio stream")

    monkeypatch.setattr(FakeWhisper, "transcribe", broken)
    with pytest.raises(stt.VoiceUnavailable, match="Couldn't read that recording"):
        stt.transcribe(b"not a wav")


# ------------------------------------------------------------------ the one-time model download


def test_download_goes_through_the_gate_with_no_user_data(fake_engine, monkeypatch, egress_gate):
    fetched = []
    monkeypatch.setattr("huggingface_hub.snapshot_download",
                        lambda repo, local_dir: fetched.append((repo, local_dir)))
    stt.download_model()

    assert fetched == [(stt.MODEL_REPO, str(stt.model_dir()))]
    [line] = egress_gate.read_log()
    assert (line["class"], line["dest"], line["bytes_out"], line["decision"]) == \
        ("public_web", "huggingface.co", 0, "allowed")


def test_download_is_refused_in_strict_local_mode(fake_engine, monkeypatch, egress_gate):
    monkeypatch.setattr("huggingface_hub.snapshot_download",
                        lambda *a, **k: pytest.fail("downloaded in strict local mode"))
    egress_gate.set_mode("strict_local")
    with pytest.raises(egress.EgressDenied):
        stt.download_model()


# ------------------------------------------------------------------ Chat page


class RecordingGraph:
    def __init__(self):
        self.runs = []

    def run(self, query, active_event_id=None):
        self.runs.append(query)
        return {"final_response": "Two payments are due.", "pending_confirmation": None, "error": None,
                "tool_results": [], "metrics": {}, "thread_id": "t1"}


@pytest.fixture
def chat(monkeypatch, fake_engine, model_on_disk):
    graph = RecordingGraph()
    client = SimpleNamespace(model="test-model", check_health=lambda: {"status": "OFFLINE"})
    monkeypatch.setattr(resources, "get_graph", lambda: graph)
    monkeypatch.setattr(resources, "get_client", lambda: client)
    at = AppTest.from_file(CHAT_PAGE, default_timeout=30).run()
    assert not at.exception, [e.message for e in at.exception]
    return at, graph


def _record(at):
    at.audio_input[0].set_value(("clip.wav", silent_wav(), "audio/wav")).run()
    assert not at.exception, [e.message for e in at.exception]
    return at


def test_spoken_words_wait_in_a_box_until_send(chat):
    at, graph = chat
    _record(at)

    assert at.text_area[0].value == "What's pending for the gala?"
    assert graph.runs == []  # nothing goes to the planner's agent before Send

    at.button(key="voice_send").click().run()
    assert graph.runs == ["What's pending for the gala?"]
    assert not at.text_area  # the box is cleared once sent
    assert [t["content"] for t in at.session_state["chat_history"]][0] == "What's pending for the gala?"


def test_planner_can_fix_the_words_before_sending(chat):
    at, graph = chat
    _record(at)
    at.text_area[0].set_value("What's pending for the Nexus gala?")
    at.button(key="voice_send").click().run()
    assert graph.runs == ["What's pending for the Nexus gala?"]


def test_discard_sends_nothing(chat):
    at, graph = chat
    _record(at)
    at.button(key="voice_discard").click().run()
    assert graph.runs == []
    assert not at.text_area


def test_silence_asks_to_try_again(chat):
    at, graph = chat
    FakeWhisper.text = ""
    _record(at)
    assert not at.text_area
    assert any("didn't catch anything" in i.value for i in at.info)


def test_chat_without_the_model_explains_and_still_works(monkeypatch, fake_engine):
    graph = RecordingGraph()
    client = SimpleNamespace(model="test-model", check_health=lambda: {"status": "OFFLINE"})
    monkeypatch.setattr(resources, "get_graph", lambda: graph)
    monkeypatch.setattr(resources, "get_client", lambda: client)
    at = AppTest.from_file(CHAT_PAGE, default_timeout=30).run()

    assert not at.audio_input
    assert any("Voice input is off" in c.value for c in at.caption)
    at.chat_input[0].set_value("Hello").run()  # typing is untouched
    assert graph.runs == ["Hello"]


# ------------------------------------------------------------------ Settings page


def test_settings_offers_the_download_only_when_needed(fake_engine, tmp_path):
    at = AppTest.from_file(SETTINGS_PAGE, default_timeout=30).run()
    assert not at.exception, [e.message for e in at.exception]
    assert at.button(key="voice_download")

    for name in stt.REQUIRED_FILES:
        (stt.model_dir()).mkdir(parents=True, exist_ok=True)
        (stt.model_dir() / name).write_text("{}")
    at = AppTest.from_file(SETTINGS_PAGE, default_timeout=30).run()
    assert not [b for b in at.button if b.key == "voice_download"]
    assert any("speech model is on this laptop" in s.value for s in at.success)
