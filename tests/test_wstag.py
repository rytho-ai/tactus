"""WSTAG adapter preserves native timing/coverage and owns only Tactus adaptation."""

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf

from tactus.listen.models import WSTAG, WSTAG_PACKAGE_REVISION, WSTAG_REVISION


@dataclass
class Asset:
    revision: str = WSTAG_REVISION


class Native:
    def __init__(self):
        self.calls = []
        self.loads = 0
        self.closed = False

    def load(self):
        self.loads += 1

    def close(self):
        self.closed = True

    def infer(self, path, phrases, *, threshold):
        audio, rate = sf.read(path, dtype="float32")
        self.calls.append((Path(path), audio, rate, phrases, threshold))
        duration = len(audio) / rate
        return SimpleNamespace(
            to_dict=lambda: {
                "duration": duration,
                "phrases": phrases,
                "frames": [{"start": 0.0, "end": 0.04, "score": 0.7, "phrase": phrases[0]}],
                "events": [] if threshold is None else [{"start": 0.0, "end": 0.04}],
                "windows": [
                    {
                        "start": 0.0,
                        "input_end": duration,
                        "scored_until": duration - 0.01,
                        "frame_count": 24,
                    }
                ],
                "analyzed_until": duration - 0.01,
                "checkpoint_revision": WSTAG_REVISION,
                "semantics_version": "wstag-localization-v1",
                "semantics": {"frame_hop_seconds": 0.04, "score": "uncalibrated"},
            }
        )


def fake(model, monkeypatch):
    sessions = []
    resolves = []

    def create(**kwargs):
        assert kwargs == {
            "device": "cpu",
            "cache_dir": model.model_dir,
            "local_files_only": model.local_files_only,
        }
        native = Native()
        sessions.append(native)
        return native

    def resolve(asset, **kwargs):
        assert kwargs == {"cache_dir": model.model_dir, "local_files_only": model.local_files_only}
        resolves.append(asset)

    module = SimpleNamespace(
        WSTAGSession=create, default_checkpoint=Asset, resolve_snapshot=resolve
    )
    monkeypatch.setattr(model, "_module", lambda suffix="": module)
    return sessions, resolves


def test_import_constructor_and_capabilities_remain_lazy():
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
from tactus.listen.models import WSTAG, AudioLocalizer, AudioEncoder, AudioClassifier
m=WSTAG()
assert isinstance(m, AudioLocalizer)
assert not isinstance(m, (AudioEncoder, AudioClassifier))
assert not m.is_loaded
assert not any(n in sys.modules for n in ('torch','transformers','wstag_infer'))
from tactus.analysis.models import WSTAG as Old
assert Old is WSTAG
""",
        ],
        check=True,
    )


def test_verified_download_and_lifecycle_ownership(tmp_path, monkeypatch):
    m = WSTAG(model_dir=tmp_path, local_files_only=True)
    sessions, resolves = fake(m, monkeypatch)
    assert m.download() is m
    assert not sessions and resolves == [Asset()]
    identity = m._identity()
    assert identity["package"]["revision"] == WSTAG_PACKAGE_REVISION
    assert identity["assets"]["model"]["revision"] == WSTAG_REVISION
    assert m.load() is m and m.is_loaded
    assert m.load() is m and sessions[0].loads == 1
    m.unload()
    assert sessions[0].closed and not m.is_loaded
    assert m.unload() is m
    m.load()
    assert len(sessions) == 2 and not sessions[1].closed
    m.unload()


def test_path_and_array_preserve_native_coverage_without_filling_tail(tmp_path, monkeypatch):
    m = WSTAG(local_files_only=True)
    sessions, _ = fake(m, monkeypatch)
    audio = np.tile(np.array([[0.1, 0.3]], np.float32), (22050, 1))
    result = m.localize_audio(audio, 22050, ["A dog is barking."])
    path, passed, rate, phrases, threshold = sessions[0].calls[0]
    assert not path.exists() and passed.ndim == 1 and len(passed) == len(audio)
    np.testing.assert_allclose(passed, 0.2)
    assert rate == 22050 and phrases == ["A dog is barking."] and threshold is None
    assert result["windows"][0]["scored_until"] == result["analyzed_until"] == 0.99
    assert result["window_starts"] == [0.0]
    assert result["frames"][0]["end"] == 0.04 and len(result["frames"]) == 1
    assert result["semantics"]["frame_hop_seconds"] == 0.04
    assert result["events"] == [] and "path" not in result["input"]
    assert result["method"]["calibrated"] is False
    assert result["model"]["assets"]["model"]["revision"] == WSTAG_REVISION
    original = tmp_path / "source.wav"
    sf.write(original, passed, rate, subtype="FLOAT")
    direct = m.localize(original, phrases, threshold=0.5)
    assert direct["input"]["sha256"] and direct["input"]["path"] == str(original.resolve())
    assert direct["events"] and original.exists()
    assert sessions[0].loads == 1

    def fail(path, *args, **kwargs):
        sessions[0].calls.append(Path(path))
        raise RuntimeError("native infer failed")

    sessions[0].infer = fail
    with pytest.raises(RuntimeError, match="native infer failed"):
        m.localize_audio(audio, 22050, phrases)
    assert not sessions[0].calls[-1].exists()


@pytest.mark.parametrize(
    "phrases,threshold",
    [
        ([""], None),
        (["dog", "dog"], None),
        ([], None),
        (["dog"], True),
        (["dog"], np.nan),
        (["dog"], -1),
        (["dog"], 1.1),
    ],
)
def test_invalid_query_never_loads(phrases, threshold):
    m = WSTAG()
    with pytest.raises(ValueError):
        m.localize_audio(np.ones(100, np.float32), 16000, phrases, threshold=threshold)
    assert not m.is_loaded


def test_offline_miss_propagates_without_loading(tmp_path, monkeypatch):
    m = WSTAG(model_dir=tmp_path, local_files_only=True)
    fake(m, monkeypatch)

    def fail(*args, **kwargs):
        raise FileNotFoundError("offline snapshot missing")

    monkeypatch.setattr(
        m,
        "_module",
        lambda suffix="": SimpleNamespace(default_checkpoint=Asset, resolve_snapshot=fail),
    )
    with pytest.raises(FileNotFoundError, match="offline snapshot missing"):
        m.download()
    assert not m.is_loaded


@pytest.mark.skipif(os.getenv("TACTUS_WSTAG") != "1", reason="opt-in pinned WSTAG weights")
@pytest.mark.parametrize("extension,rate,stereo", [("wav", 32000, False), ("flac", 22050, True)])
def test_real_package_clock_array_parity_and_no_torchcodec(
    tmp_path, monkeypatch, extension, rate, stereo
):
    import torch
    import torchaudio

    torch.set_num_threads(4)
    monkeypatch.setitem(sys.modules, "torchcodec", None)
    monkeypatch.setenv("PATH", str(tmp_path / "no-ffmpeg"))

    def blocked(*args, **kwargs):
        raise ImportError("TorchCodec is required")

    monkeypatch.setattr(torchaudio, "load", blocked)
    m = WSTAG(local_files_only=True)
    assert m.download() is m and not m.is_loaded
    m.load()
    native = m._model
    assert m.load()._model is native
    assert next(native._model.parameters()).dtype == torch.float32
    phrases = ["a dog is barking", "a sine wave tone"]
    for seconds in (0.01, 0.123, 1.0, 12.137):
        t = np.arange(round(rate * seconds)) / rate
        x = (0.1 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
        if stereo:
            x = np.column_stack([x, 0.5 * x])
        path = tmp_path / f"{seconds}.{extension}"
        sf.write(path, x, rate, subtype="FLOAT" if extension == "wav" else "PCM_24")
        result = m.localize(path, phrases)
        direct = native.infer(path, phrases).to_dict()
        for key, value in direct.items():
            assert result[key] == value, key
        assert result["checkpoint_revision"] == WSTAG_REVISION and not result["events"]
        assert result["analyzed_until"] <= result["duration"]
        assert max(f["end"] for f in result["frames"]) <= result["duration"]
        assert result["window_starts"] == [w["start"] for w in direct["windows"]]
        if seconds > 10:
            assert result["window_starts"] == [0.0, 8.0]
        decoded, _ = sf.read(path, dtype="float32", always_2d=True)
        array = m.localize_audio(decoded, rate, phrases)
        np.testing.assert_allclose(
            [f["score"] for f in array["frames"]], [f["score"] for f in result["frames"]], atol=2e-6
        )
        assert array["windows"] == result["windows"]
        assert array["analyzed_until"] == result["analyzed_until"]
    events = m.localize(path, phrases, threshold=0.0)
    assert events["events"] and events["threshold"] == 0.0
    m.unload()
    assert not m.is_loaded and native.status == "closed"
