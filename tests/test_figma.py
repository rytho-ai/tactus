"""FIGMA adapter contracts with lightweight sessions; real parity is opt-in."""

import subprocess
import sys
from dataclasses import dataclass
from types import SimpleNamespace

import numpy as np
import pytest

from tactus.listen.models import (
    FIGMA_PACKAGE_REVISION,
    FIGMA_REVISION,
    AudioEncoder,
    AudioTextEncoder,
    Figma,
    require_same_space,
)
from tactus.listen.models._core import _resample, _unit


@dataclass(frozen=True)
class Asset:
    revision: str = FIGMA_REVISION
    sha256: str = "a" * 64


class Session:
    def __init__(self, **options):
        self.options, self.audio, self.text, self.closed = options, [], [], False
        self.loads = 0

    def load(self):
        self.loads += 1
        return self

    def close(self):
        self.closed = True

    def embed_audio(self, audio, *, sample_rate):
        assert audio.shape == (240000,) and sample_rate == 24000
        self.audio.append(audio.copy())
        return _unit([np.arange(1, 513) + float(audio.mean())])

    def embed_text(self, texts):
        assert len(texts) == 1
        self.text.extend(texts)
        return _unit([np.arange(1, 513) + len(texts[0])])


def fake(model, monkeypatch, session_class=Session):
    calls, sessions = [], []
    checkpoints = SimpleNamespace(
        assets={"checkpoint": Asset(), "tokenizer": Asset()},
        resolve=lambda name, **kw: calls.append((name, kw)),
    )

    def factory(**options):
        value = session_class(**options)
        sessions.append(value)
        return value

    module = SimpleNamespace(
        FigmaSession=factory, Checkpoints=SimpleNamespace(default=lambda: checkpoints)
    )
    monkeypatch.setattr(model, "_module", lambda suffix="": module)
    return calls, sessions


def test_construction_is_lazy_and_legacy_forwarding_matches():
    code = (
        "import sys; from tactus.listen.models import Figma; "
        "from tactus.embeddings import Figma as Old; assert Old is Figma; Figma(); "
        "assert not {'torch', 'transformers', 'figma_infer'} & set(sys.modules)"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


def test_lifecycle_verified_download_identity_and_cache_roots(monkeypatch, tmp_path):
    model = Figma(
        model_dir=tmp_path / "models", cache_dir=tmp_path / "features", local_files_only=True
    )
    calls, sessions = fake(model, monkeypatch)
    assert isinstance(model, AudioEncoder) and isinstance(model, AudioTextEncoder)
    assert model.download() is model and not model.is_loaded and not sessions
    assert calls == [
        (name, {"cache_dir": model.model_dir, "local_files_only": True})
        for name in ["checkpoint", "tokenizer"]
    ]
    identity = model._identity()
    assert identity["package"]["revision"] == FIGMA_PACKAGE_REVISION
    assert identity["revision"] == FIGMA_REVISION
    assert identity["assets"]["checkpoint"]["sha256"] == "a" * 64
    assert "figma-infer" in identity["dependencies"]
    assert model.load() is model and model.load() is model
    assert len(sessions) == 1 and sessions[0].loads == 1
    assert sessions[0].options == {
        "device": "cpu",
        "cache_dir": model.model_dir,
        "local_files_only": True,
    }
    assert model.unload() is model and sessions[0].closed and not model.is_loaded
    model.load()
    assert len(sessions) == 2
    model.unload()


def test_failed_native_load_closes_partial_session(monkeypatch):
    class Broken(Session):
        def load(self):
            raise RuntimeError("native load failed")

    model = Figma()
    _, sessions = fake(model, monkeypatch, Broken)
    with pytest.raises(RuntimeError, match="native load failed"):
        model.load()
    assert sessions[0].closed and not model.is_loaded


def test_windows_repeat_real_silence_and_pool_real_duration(monkeypatch):
    model = Figma()
    _, sessions = fake(model, monkeypatch)
    rate = 24000
    source = np.r_[np.full(10 * rate, 0.2), np.full(rate, -0.4)].astype(np.float32)
    source[rate : 2 * rate] = 0  # Genuine silence is data, not padding to remove.
    windows = model.embed_windows([np.array([0.3], np.float32), source], rate)
    assert windows["windows"] == [
        {"input_index": 0, "start_s": 0.0, "end_s": 1 / rate},
        {"input_index": 1, "start_s": 0.0, "end_s": 10.0},
        {"input_index": 1, "start_s": 10.0, "end_s": 11.0},
    ]
    assert windows["method"]["padding"] == "repeat_to_context"
    native = sessions[0]
    np.testing.assert_array_equal(native.audio[0], np.full(240000, 0.3, np.float32))
    np.testing.assert_array_equal(native.audio[1], source[:240000])
    np.testing.assert_array_equal(native.audio[2], np.resize(source[240000:], 240000))
    pooled = model.embed_audio(source, rate)
    np.testing.assert_allclose(
        pooled["embeddings"],
        _unit([np.average(windows["embeddings"][1:], axis=0, weights=[10.0, 1.0])]),
        atol=1e-7,
    )
    assert pooled["method"]["aggregation"] == "duration_weighted_window_mean_then_l2"


def test_stereo_resampling_and_batch_grouping_preserve_source(monkeypatch):
    model = Figma()
    _, sessions = fake(model, monkeypatch)
    source = np.column_stack((np.linspace(-0.3, 0.2, 44100), np.full(44100, 0.1)))
    before = source.copy()
    grouped = model.embed_audio([source, source[:3]], 44100, batch_size=8)
    expected = _resample(
        source.astype(np.float32).mean(axis=1, dtype=np.float64).astype(np.float32), 44100, 24000
    )
    np.testing.assert_array_equal(sessions[0].audio[0], np.resize(expected, 240000))
    separate = np.concatenate(
        [model.embed_audio(x, 44100)["embeddings"] for x in [source, source[:3]]]
    )
    np.testing.assert_array_equal(grouped["embeddings"], separate)
    np.testing.assert_array_equal(source, before)
    assert grouped["input_count"] == 2 and grouped["embeddings"].shape == (2, 512)


def test_text_truncation_metadata_space_and_cache_without_loading(monkeypatch, tmp_path):
    model = Figma(cache_dir=tmp_path)
    _, sessions = fake(model, monkeypatch)
    text = "piano " * 200
    words = model.embed_text([text, "A guitar."], batch_size=2)
    assert sessions[0].text == [text, "A guitar."]
    assert words["method"]["max_tokens"] == 128 and words["method"]["truncation"] is True
    audio = model.embed_audio(np.ones(24, np.float32), 24000)
    require_same_space(words, audio)
    model.unload()
    again = Figma(cache_dir=tmp_path, local_files_only=True)
    fake(again, monkeypatch)
    monkeypatch.setattr(again, "load", lambda: pytest.fail("cache hit must not load weights"))
    np.testing.assert_array_equal(
        again.embed_text([text, "A guitar."])["embeddings"], words["embeddings"]
    )
    np.testing.assert_array_equal(
        again.embed_audio(np.ones(24, np.float32), 24000)["embeddings"], audio["embeddings"]
    )
    assert not again.is_loaded
    again._package_revision = "0" * 40
    with pytest.raises(pytest.fail.Exception, match="cache hit"):
        again.embed_text(text)


@pytest.mark.parametrize(
    "audio",
    [
        np.array([], np.float32),
        np.array([1], np.int16),
        np.array([np.nan], np.float32),
        np.zeros((2, 0)),
    ],
)
def test_invalid_audio_fails_before_load(audio):
    with pytest.raises(ValueError):
        Figma().embed_audio(audio, 24000)


@pytest.mark.parametrize("text", [[], "", "  ", ["valid", 1]])
def test_invalid_text_fails_before_load(text):
    with pytest.raises(ValueError):
        Figma().embed_text(text)
