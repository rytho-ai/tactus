"""Package adapters: lifecycle, complete windows, conditioned cache and localization."""

import importlib.util
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf

from tactus.listen.models import (
    AudioClassifier,
    AudioEncoder,
    AudioLocalizer,
    AudioTextEncoder,
    ConditionedAudioEncoder,
    FineLAP,
    MSClap,
    TPClap,
    require_same_space,
)
from tactus.listen.models._core import _unit


class Session:
    def __init__(self):
        self.calls = []
        self.closed = False

    def load(self):
        return self

    def close(self):
        self.closed = True

    def embed_audio(self, audio, rate):
        self.calls.append(("audio", audio.copy(), rate))
        return _unit([[float(audio.mean()), 1, float(audio[0])]])

    def embed_text(self, texts):
        self.calls.append(("text", texts))
        return _unit([[len(texts[0]), 1, 1]])

    def embed_conditioned(self, audio, rate, prompts):
        self.calls.append(("conditioned", audio.copy(), rate, prompts))
        return _unit([[float(audio.mean()), len(prompts[0]), 1]])


def fake(model, monkeypatch):
    sessions = []

    def create(**kwargs):
        assert kwargs["device"] == "cpu"
        assert kwargs["cache_dir"] == model.model_dir
        assert kwargs["local_files_only"] == model.local_files_only
        session = Session()
        sessions.append(session)
        return session

    monkeypatch.setattr(
        model, "_module", lambda suffix="": SimpleNamespace(**{model._session_class: create})
    )
    monkeypatch.setattr(model, "_assets", dict)
    return sessions


def test_construction_stays_lazy_and_capabilities_are_distinct():
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
from tactus.listen.models import MSClap, TPClap, FineLAP
for m in (MSClap(), TPClap(), TPClap(profile='nsynth'), FineLAP()):
    assert not m.is_loaded
assert not {'torch','msclap_infer','tpclap_infer','finelap_infer'} & set(sys.modules)
""",
        ],
        check=True,
    )
    for model in [MSClap(), TPClap()]:
        assert isinstance(model, AudioEncoder) and isinstance(model, AudioTextEncoder)
        assert not isinstance(model, AudioClassifier)
        assert not isinstance(model, AudioLocalizer)
    assert isinstance(TPClap(), ConditionedAudioEncoder)
    assert not isinstance(MSClap(), ConditionedAudioEncoder)
    assert isinstance(FineLAP(), AudioLocalizer)
    assert not isinstance(FineLAP(), AudioEncoder)
    with pytest.raises(ValueError, match="profile"):
        TPClap(profile="unknown")
    with pytest.raises(ValueError, match="spaces"):
        require_same_space({"space": TPClap().space}, {"space": TPClap(profile="nsynth").space})


@pytest.mark.parametrize("factory", [MSClap, TPClap, lambda **kw: TPClap(profile="nsynth", **kw)])
def test_serial_full_coverage_repeat_padding_and_cache(factory, tmp_path, monkeypatch):
    model = factory(
        cache_dir=tmp_path / "features", model_dir=tmp_path / "models", local_files_only=True
    )
    sessions = fake(model, monkeypatch)
    rate = model.sample_rate
    context = round(model.maximum_s * rate)
    audio = np.r_[np.full(context, 0.2), np.full(rate, -0.1)].astype(np.float32)
    short = np.array([0.1, 0.2, 0.3], np.float32)
    result = model.embed_audio([audio, short], rate)
    assert result["embeddings"].shape == (2, 3)
    assert "windows" not in result
    assert [len(call[1]) for call in sessions[0].calls] == [context] * 3
    np.testing.assert_array_equal(sessions[0].calls[-1][1][:8], np.resize(short, 8))
    windows = model.embed_windows([audio, short], rate)
    assert windows["windows"][1]["start_s"] == model.maximum_s
    assert windows["windows"][1]["end_s"] == model.maximum_s + 1
    expected = _unit(
        [
            model.maximum_s * windows["embeddings"][0] + windows["embeddings"][1],
            windows["embeddings"][2],
        ]
    )
    np.testing.assert_allclose(result["embeddings"], expected, atol=1e-6)
    text = model.embed_text(["a warm piano", "noise"])
    require_same_space(result, text)
    assert model.load()._model is sessions[0]
    model.unload()
    assert sessions[0].closed and not model.is_loaded
    model.embed_audio([audio, short], rate)
    model.embed_text(["a warm piano", "noise"])
    assert not model.is_loaded and len(sessions) == 1
    model.load()
    assert len(sessions) == 2


def test_resampling_downmix_and_invalid_inputs_before_loading(monkeypatch):
    model = MSClap()
    sessions = fake(model, monkeypatch)
    audio = np.tile(np.array([[0.2, 0.4]], np.float32), (48000, 1))
    model.embed_audio(audio, 48000)
    assert sessions[0].calls[0][2] == 44100
    assert abs(sessions[0].calls[0][1].mean() - 0.3) < 1e-4
    model.unload()
    with pytest.raises(ValueError):
        model.embed_audio(np.array([np.nan]), 44100)
    with pytest.raises(ValueError):
        model.embed_text([""])
    assert not model.is_loaded


def test_conditioned_pairing_prompt_cache_and_plain_candidates(tmp_path, monkeypatch):
    model = TPClap(profile="nsynth", cache_dir=tmp_path)
    sessions = fake(model, monkeypatch)
    rate = 16000
    a = np.full(5 * rate, 0.2, np.float32)
    b = np.full(17, 0.3, np.float32)
    result = model.embed_conditioned([a, b], rate, ["instrument?", "rhythm?"])
    assert result["prompts"] == ["instrument?", "rhythm?"]
    calls = sessions[0].calls
    assert [c[3] for c in calls] == [["instrument?"], ["instrument?"], ["rhythm?"]]
    assert [len(c[1]) for c in calls] == [64000] * 3
    windows = model.embed_conditioned_windows([a, b], rate, ["instrument?", "rhythm?"])
    assert [w["input_index"] for w in windows["windows"]] == [0, 0, 1]
    assert len(calls) == 3  # All cached, including each prompt/window pair.
    model.embed_conditioned([a, b], rate, "instrument?")
    assert len(calls) == 4  # Only b with the new question needs inference.
    plain = model.embed_audio([a, b], rate)
    assert len(calls) == 7  # Plain candidates have a distinct operation/cache.
    require_same_space(result, plain)
    assert result["method"]["aggregation"] == plain["method"]["aggregation"]
    before = len(calls)
    with pytest.raises(ValueError, match="one prompt"):
        model.embed_conditioned([a, b], rate, ["one"])
    assert len(calls) == before
    model.unload()
    model.embed_conditioned([a, b], rate, ["instrument?", "rhythm?"])
    assert not model.is_loaded


@pytest.mark.parametrize("factory", [MSClap, TPClap, FineLAP])
def test_partial_load_closes_native_session(factory, monkeypatch):
    model = factory()
    session = Session()

    def fail():
        raise RuntimeError("native load failed")

    session.load = fail
    monkeypatch.setattr(
        model,
        "_module",
        lambda suffix="": SimpleNamespace(**{model._session_class: lambda **kw: session}),
    )
    with pytest.raises(RuntimeError, match="native load failed"):
        model.load()
    assert session.closed and not model.is_loaded


@dataclass
class Asset:
    revision: str = "a" * 40


@pytest.mark.parametrize("factory", [MSClap, TPClap, FineLAP])
def test_download_uses_package_resolvers_without_a_session(factory, tmp_path, monkeypatch):
    model = factory(model_dir=tmp_path, local_files_only=True)
    calls = []

    def resolve(asset, **kw):
        calls.append((asset, kw))

    module = SimpleNamespace(
        resolve_asset=resolve, resolve_snapshot=resolve, resolve_text_asset=resolve
    )
    assets = (
        {"model": Asset(), "text": Asset()}
        if factory is FineLAP
        else {"main": Asset(), "text": Asset()}
    )
    monkeypatch.setattr(model, "_module", lambda suffix="": module)
    monkeypatch.setattr(model, "_assets", lambda: assets)
    assert model.download() is model and not model.is_loaded
    assert len(calls) == 2
    assert all(kw == {"cache_dir": tmp_path, "local_files_only": True} for _, kw in calls)
    identity = model._identity()
    assert identity["assets"] == {k: {"revision": "a" * 40} for k in assets}
    assert len(identity["package"]["revision"]) == 40


class LocalizationSession(Session):
    def infer(self, path, phrases, *, threshold):
        audio, rate = sf.read(path, dtype="float32")
        self.calls.append((Path(path), audio, rate, phrases, threshold))
        return SimpleNamespace(
            to_dict=lambda: {
                "duration": len(audio) / rate,
                "phrases": phrases,
                "frames": [
                    {
                        "start": 0.0,
                        "end": min(0.16, len(audio) / rate),
                        "score": 0.7,
                        "phrase": phrases[0],
                    }
                ],
                "events": []
                if threshold is None
                else [{"start": 0.0, "end": 0.16, "peak_score": 0.7, "phrase": phrases[0]}],
                "window_starts": [0.0, 8.0],
                "checkpoint_revision": "native-revision",
                "semantics_version": "finelap-localization-v1",
                "frame_anchor": "nominal_patch_start",
                "score_meaning": "uncalibrated",
                "frame_interval": "left_closed_right_open",
            }
        )


def test_localizer_preserves_native_semantics_source_clock_and_temp_cleanup(tmp_path, monkeypatch):
    model = FineLAP()
    session = LocalizationSession()
    monkeypatch.setattr(
        model, "_module", lambda suffix="": SimpleNamespace(FineLAPSession=lambda **kw: session)
    )
    monkeypatch.setattr(model, "_assets", dict)
    audio = np.tile(np.array([[0.1, 0.3]], np.float32), (12 * 22050, 1))
    result = model.localize_audio(audio, 22050, "a siren")
    path, passed, rate, phrases, threshold = session.calls[0]
    assert not path.exists()
    assert len(passed) == len(audio) and rate == 22050 and passed.ndim == 1
    np.testing.assert_allclose(passed, 0.2)
    assert phrases == ["a siren"] and threshold is None
    assert result["duration"] == 12 and result["window_starts"] == [0.0, 8.0]
    assert result["checkpoint_revision"] == "native-revision"
    assert result["frame_interval"] == "left_closed_right_open"
    assert result["events"] == [] and result["input"]["frames"] == len(audio)
    assert "path" not in result["input"]
    source = tmp_path / "source.wav"
    sf.write(source, passed, rate, subtype="FLOAT")
    direct = model.localize(source, ["a siren"], threshold=0.5)
    assert session.calls[-1][0] == source.resolve() and source.exists()
    assert direct["input"]["sha256"] and direct["events"]

    failed_paths = []

    def fail(path, *a, **kw):
        failed_paths.append(Path(path))
        raise RuntimeError("inference failed")

    session.infer = fail
    with pytest.raises(RuntimeError, match="inference failed"):
        model.localize_audio(audio, rate, ["a siren"])
    assert failed_paths and not failed_paths[0].exists()


def test_localizer_invalid_inputs_fail_without_model():
    model = FineLAP()
    for threshold in (True, float("nan"), -0.1, 1.1):
        with pytest.raises(ValueError, match="threshold"):
            model.localize_audio(np.ones(10, np.float32), 16000, ["siren"], threshold=threshold)
    with pytest.raises(ValueError):
        model.localize_audio(np.ones(10, np.float32), 16000, [""])
    with pytest.raises(ValueError):
        model.localize_audio(np.ones(10, np.float32), 0, ["siren"])
    assert not model.is_loaded


def test_conditioned_recipe_uses_plain_candidate_embeddings(monkeypatch):
    path = Path(__file__).parents[1] / "examples/audio-models/recipes.py"
    spec = importlib.util.spec_from_file_location("conditioned_recipes", path)
    recipes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(recipes)
    model = TPClap()
    sessions = fake(model, monkeypatch)
    result = recipes.rank_conditioned(
        np.ones(13, np.float32), [np.ones(20, np.float32)], 16000, "instrument?", encoder=model
    )
    assert [c[0] for c in sessions[0].calls] == ["conditioned", "audio"]
    assert result["cosine"].shape == (1,) and result["query"]["prompts"] == ["instrument?"]
