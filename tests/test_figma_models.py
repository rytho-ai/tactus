"""Opt-in FIGMA CPU parity and lifecycle with real hash-verified cached assets."""

import os

import numpy as np
import pytest

from tactus.listen.models import Figma, require_same_space
from tactus.listen.models._core import _resample, _unit

pytestmark = [
    pytest.mark.models,
    pytest.mark.skipif(
        os.environ.get("TACTUS_FIGMA") != "1" and os.environ.get("TACTUS_MODELS") != "1",
        reason="set TACTUS_FIGMA=1 with pinned FIGMA assets cached",
    ),
]


def test_real_figma_matches_native_windows_text_and_offline_cache(tmp_path):
    import torch

    previous = torch.get_num_threads()
    torch.set_num_threads(4)
    model = Figma(cache_dir=tmp_path, local_files_only=True)
    try:
        assert model.download() is model and not model.is_loaded
        model.load()
        native = model._model
        assert model.load()._model is native
        rate = 44100
        t = np.arange(round(11.25 * rate)) / rate
        tone = (0.15 * np.sin(2 * np.pi * 330 * t)).astype(np.float32)
        stereo = np.column_stack([tone, -0.5 * tone])
        clips = [stereo, np.array([0.01], np.float32)]
        before = stereo.copy()
        windows = model.embed_windows(clips, rate)
        direct = []
        for span in windows["windows"]:
            clip = clips[span["input_index"]]
            cut = clip[round(span["start_s"] * rate) : round(span["end_s"] * rate)]
            if cut.ndim == 2:
                cut = cut.mean(axis=1, dtype=np.float64).astype(np.float32)
            prepared = np.resize(_resample(cut, rate, 24000), 240000)
            direct.append(native.embed_audio(prepared, sample_rate=24000)[0])
        np.testing.assert_allclose(windows["embeddings"], direct, atol=2e-6, rtol=1e-5)
        np.testing.assert_array_equal(stereo, before)
        assert windows["windows"][1]["end_s"] == 11.25
        texts = ["A sustained musical tone.", "A piano plays softly. " * 200]
        words = model.embed_text(texts)
        direct_words = np.concatenate([native.embed_text([text]) for text in texts])
        np.testing.assert_allclose(words["embeddings"], direct_words, atol=2e-6, rtol=1e-5)
        audio = model.embed_audio(clips, rate)
        expected = _unit(
            [
                10 * windows["embeddings"][0] + 1.25 * windows["embeddings"][1],
                windows["embeddings"][2],
            ]
        )
        np.testing.assert_allclose(audio["embeddings"], expected, atol=2e-6)
        require_same_space(audio, words)
        np.testing.assert_allclose(
            windows["embeddings"] @ words["embeddings"].T,
            np.asarray(direct) @ direct_words.T,
            atol=2e-6,
        )
        model.unload()
        again = Figma(cache_dir=tmp_path, local_files_only=True)
        np.testing.assert_array_equal(
            again.embed_audio(clips, rate)["embeddings"], audio["embeddings"]
        )
        np.testing.assert_array_equal(again.embed_text(texts)["embeddings"], words["embeddings"])
        assert not again.is_loaded
        model.load()
        assert model.is_loaded and model._model is not native
    finally:
        model.unload()
        torch.set_num_threads(previous)
