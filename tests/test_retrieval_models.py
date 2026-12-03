"""Opt-in package parity on real cached weights; no retrieval-accuracy claims."""

import os

import numpy as np
import pytest
import soundfile as sf

from tactus.listen.models import FineLAP, MSClap, TPClap, require_same_space
from tactus.listen.models._core import _unit

pytestmark = [
    pytest.mark.models,
    pytest.mark.skipif(
        os.environ.get("TACTUS_OPENMIRLAB") != "1" and os.environ.get("TACTUS_MODELS") != "1",
        reason="set TACTUS_OPENMIRLAB=1; verified assets must be cached",
    ),
]


@pytest.mark.parametrize("name", ["msclap", "tpclap-mtt", "tpclap-nsynth"])
def test_real_encoder_and_conditioning_match_direct_package(name, tmp_path):
    import torch

    torch.set_num_threads(4)
    model = (
        MSClap(cache_dir=tmp_path, local_files_only=True)
        if name == "msclap"
        else TPClap(profile=name.split("-")[1], cache_dir=tmp_path, local_files_only=True)
    )
    assert model.download() is model and not model.is_loaded
    model.load()
    native = model._model
    assert model.load()._model is native
    rate, context = model.sample_rate, round(model.maximum_s * model.sample_rate)
    t = np.arange(rate) / rate
    tone = (0.2 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    noise = np.random.default_rng(0).normal(0, 0.2, rate).astype(np.float32)
    clips = [tone, noise, tone[:3]]
    audio = model.embed_audio(clips, rate)
    text = model.embed_text(["A sine wave tone.", "White noise."])
    assert audio["embeddings"].shape == (3, 1024)
    require_same_space(audio, text)
    assert np.isfinite(audio["embeddings"]).all()
    np.testing.assert_allclose(np.linalg.norm(audio["embeddings"], axis=1), 1, atol=1e-6)
    assert audio["embeddings"][0] @ audio["embeddings"][1] < 0.999
    direct = native.embed_audio(np.resize(tone, context), rate)
    np.testing.assert_allclose(audio["embeddings"][:1], direct, atol=2e-6)
    np.testing.assert_allclose(
        text["embeddings"][:1], native.embed_text(["A sine wave tone."]), atol=2e-6
    )
    long = np.r_[np.resize(tone, context), tone]
    windows = model.embed_windows(long, rate)
    assert windows["windows"][-1]["end_s"] == model.maximum_s + 1
    expected = _unit([model.maximum_s * windows["embeddings"][0] + windows["embeddings"][1]])
    np.testing.assert_allclose(model.embed_audio(long, rate)["embeddings"], expected, atol=2e-6)
    if isinstance(model, TPClap):
        prompt = "What instrument is playing?"
        query = model.embed_conditioned(clips, rate, prompt)
        require_same_space(query, audio)
        np.testing.assert_allclose(
            query["embeddings"][:1],
            native.embed_conditioned(np.resize(tone, context), rate, [prompt]),
            atol=2e-6,
        )
        assert query["prompts"] == [prompt] * 3
        model.unload()
        model.embed_conditioned(clips, rate, prompt)
        assert not model.is_loaded
    model.unload()
    model.embed_audio(clips, rate)
    model.embed_text(["A sine wave tone.", "White noise."])
    assert not model.is_loaded
    model.load()
    assert model.is_loaded and model._model is not native
    model.unload()


@pytest.mark.parametrize("extension,rate,stereo", [("wav", 16000, False), ("flac", 22050, True)])
def test_real_finelap_short_long_and_array_match_package_clock(
    tmp_path, monkeypatch, extension, rate, stereo
):
    import sys

    import torch
    import torchaudio

    # The public Tactus path must work even when the former decoder cannot run.
    def blocked_decoder(*args, **kwargs):
        raise ImportError("TorchCodec is required for load_with_torchcodec")

    monkeypatch.setattr(torchaudio, "load", blocked_decoder)
    monkeypatch.setitem(sys.modules, "torchcodec", None)
    monkeypatch.setitem(sys.modules, "torchcodec.decoders", None)
    monkeypatch.setenv("PATH", str(tmp_path / "no-executables"))

    torch.set_num_threads(4)
    model = FineLAP(local_files_only=True)
    assert model.download() is model and not model.is_loaded
    model.load()
    native = model._model
    t = np.arange(round(12.5 * rate)) / rate
    audio = (0.1 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    if stereo:
        audio = np.column_stack([audio, -0.5 * audio])
    phrases = ["A sine wave tone.", "A siren sounds."]
    for count in [2 * rate, len(audio)]:
        path = tmp_path / f"{count}.{extension}"
        sf.write(path, audio[:count], rate, subtype="FLOAT" if extension == "wav" else "PCM_16")
        direct = native.infer(path, phrases).to_dict()
        result = model.localize(path, phrases)
        assert "torchcodec" not in result["model"]["dependencies"]
        assert result["model"]["dependencies"]["soundfile"]
        for key, value in direct.items():
            assert result[key] == value
        assert result["events"] == () and result["threshold"] is None
        assert all(0 <= f["start"] < f["end"] <= count / rate for f in result["frames"])
        assert result["window_starts"] == ((0.0,) if count <= 10 * rate else (0.0, 8.0))
        decoded, _ = sf.read(path, dtype="float32")
        adapted = model.localize_audio(decoded, rate, phrases)
        assert adapted["frames"] == result["frames"]
        assert adapted["duration"] == count / rate
        assert "path" not in adapted["input"]
    thresholded = model.localize(path, phrases, threshold=0.5)
    assert thresholded["threshold"] == 0.5
    assert thresholded["score_meaning"] == direct["score_meaning"]
    model.unload()
    assert not model.is_loaded
    model.load()
    assert model.is_loaded and model._model is not native
    model.unload()
