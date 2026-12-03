"""Model orchestration contracts, with real cached CLAP inference as a separate opt-in."""

import json
import os
import subprocess
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from tactus.listen.models import AudioEncoder, AudioTextEncoder, Clap, require_same_space


class Directions(Clap):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.calls = 0

    def _encode_audio(self, arrays, padding):
        self.calls += 1
        return np.asarray([[1, 0] if audio[0] > 0 else [0, 1] for audio in arrays], np.float32)


def test_complete_windows_pool_by_real_duration_and_cache_across_call_shapes(tmp_path):
    rate = 48_000
    audio = np.r_[np.ones(10 * rate), -np.ones(2 * rate)].astype(np.float32)
    model = Directions(cache_dir=tmp_path)
    result = model.embed_audio(audio, rate)
    np.testing.assert_allclose(result["embeddings"], [[10 / np.sqrt(104), 2 / np.sqrt(104)]])
    assert result["input_count"] == 1
    calls = model.calls
    windows = model.embed_windows(audio, rate)
    assert model.calls == calls
    assert windows["windows"][-1] == {"input_index": 0, "start_s": 10, "end_s": 12}
    np.testing.assert_array_equal(windows["embeddings"], [[1, 0], [0, 1]])
    assert isinstance(model, AudioEncoder) and isinstance(model, AudioTextEncoder)


def test_corrupt_derived_cache_recomputes_and_unload_preserves_disk_cache(tmp_path):
    model = Directions(cache_dir=tmp_path)
    audio = np.ones(100, np.float32)
    before = model.embed_audio(audio, 48_000)
    path, = tmp_path.glob("*.npy")
    path.write_bytes(b"not a numpy array")
    calls = model.calls
    after = model.embed_audio(audio, 48_000)
    assert model.calls == calls + 1
    np.testing.assert_array_equal(before["embeddings"], after["embeddings"])
    model._model = object()
    assert model.is_loaded
    assert model.unload() is model and not model.is_loaded and path.exists()
    calls = model.calls
    model.embed_audio(audio, 48_000)
    assert model.calls == calls


def test_checkpoint_space_is_required_even_when_vector_dimensions_agree():
    with pytest.raises(ValueError, match="different spaces"):
        require_same_space({"space": "checkpoint-a"}, {"space": "checkpoint-b"})
    with pytest.raises(ValueError, match="every result"):
        require_same_space({"scores": [[0.2, 0.8]]})


def test_download_uses_pinned_files_and_separates_weights_from_features(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setitem(sys.modules, "huggingface_hub", SimpleNamespace(
        hf_hub_download=lambda *args, **kwargs: calls.append((args, kwargs)),
    ))
    model = Clap(cache_dir=tmp_path / "features", model_dir=tmp_path / "weights", local_files_only=True)
    assert model.download() is model and not model.is_loaded
    assert len(calls) == len(model._model_files)
    for arguments, keywords in calls:
        assert arguments[0] == model.model_id
        assert keywords["revision"] == model.revision
        assert keywords["cache_dir"] == tmp_path / "weights"
        assert keywords["local_files_only"] is True
    assert not (tmp_path / "features").exists()


def test_import_and_construction_are_independent_of_optional_packages():
    subprocess.run([sys.executable, "-c", """
import sys
from tactus.listen.models import Clap
assert not Clap().is_loaded
assert 'torch' not in sys.modules
assert 'transformers' not in sys.modules
assert 'scipy.signal' not in sys.modules
"""], check=True)


@pytest.mark.models
@pytest.mark.skipif(os.environ.get("TACTUS_MODELS") != "1", reason="set TACTUS_MODELS=1 for real cached inference")
def test_real_clap_audio_text_space_and_unload(record_property):
    import torch

    torch.set_num_threads(4)
    rate = 48_000
    audio = (0.15 * np.sin(2 * np.pi * 440 * np.arange(2 * rate) / rate)).astype(np.float32)
    model = Clap(local_files_only=True)
    sound = model.embed_audio(audio, rate)
    text = model.embed_text(["a sustained musical tone", "a person speaking"])
    assert require_same_space(sound, text)
    assert sound["embeddings"].shape == (1, text["embeddings"].shape[1])
    assert np.isfinite(sound["embeddings"]).all()
    np.testing.assert_allclose(np.linalg.norm(sound["embeddings"], axis=1), 1, atol=1e-5)
    assert model.is_loaded
    record_property("checkpoint", json.dumps(sound["model"]))
    assert model.unload() is model and not model.is_loaded
