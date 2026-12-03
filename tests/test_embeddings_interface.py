"""Public input-vector contract; callers need no layer/window/pooling knowledge."""

import importlib.util
from pathlib import Path

import numpy as np
import pytest

from tactus.listen.models import (
    MERT,
    AudioEncoder,
    AudioTextEncoder,
    Clap,
    MuQ,
    require_same_space,
)
from tactus.listen.models._core import _unit


class Directions(Clap):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.audio_calls = 0

    def _encode_audio(self, arrays, padding):
        self.audio_calls += 1
        return np.array([[1, 0] if x[0] > 0 else [0, 1] for x in arrays], np.float32)

    def _encode_text(self, texts):
        return np.tile(np.array([[1, 0]], np.float32), (len(texts), 1))


def test_audio_returns_one_vector_per_input_and_weights_the_short_tail(tmp_path):
    rate = 48_000
    long = np.concatenate([np.ones(10 * rate), -np.ones(2 * rate)]).astype(np.float32)
    short = np.full(1, -1, np.float32)
    model = Directions(cache_dir=tmp_path)
    result = model.embed_audio([long, short], rate)
    expected = _unit([[10, 2], [0, 1]])  # Duration, not equal weight for the 2 s tail.
    np.testing.assert_allclose(result["embeddings"], expected)
    assert result["embeddings"].shape == (2, 2)
    assert result["embeddings"].dtype == np.float32
    assert result["input_count"] == 2 and result["inputs"][0]["frames"] == 12 * rate
    assert "windows" not in result
    assert result["method"]["granularity"] == "input"
    assert result["method"]["aggregation"] == "duration_weighted_window_mean_then_l2"
    require_same_space(result, model.embed_text(["a tone"]))
    calls = model.audio_calls
    windows = model.embed_windows([long, short], rate)
    assert model.audio_calls == calls  # Same cached native rows serve both views.
    assert windows["embeddings"].shape == (3, 2)
    assert windows["windows"][1] == {"input_index": 0, "start_s": 10, "end_s": 12}
    assert len(list(tmp_path.glob("*.npy"))) == 4  # Three audio windows plus one text.
    np.testing.assert_array_equal(
        model.embed_audio([long, short], rate)["embeddings"], result["embeddings"]
    )


def test_one_array_always_returns_one_row_and_order_is_independent_of_batching():
    model = Directions()
    a, b = np.ones(25, np.float32), -np.ones(17, np.float32)
    assert model.embed_audio(a, 48000)["embeddings"].shape == (1, 2)
    batch = model.embed_audio([b, a, b], 48000, batch_size=2)
    single = np.concatenate([model.embed_audio(x, 48000)["embeddings"] for x in [b, a, b]])
    np.testing.assert_array_equal(batch["embeddings"], single)
    assert isinstance(model, AudioEncoder) and isinstance(model, AudioTextEncoder)


def test_zero_pooled_direction_is_rejected_without_corrupting_window_results():
    class Opposites(Directions):
        def _encode_audio(self, arrays, padding):
            return np.array([[1 if x[0] > 0 else -1, 0] for x in arrays], np.float32)

    audio = np.r_[np.ones(480000), -np.ones(480000)].astype(np.float32)
    model = Opposites()
    with pytest.raises(ValueError, match="zero embeddings"):
        model.embed_audio(audio, 48000)
    np.testing.assert_array_equal(
        model.embed_windows(audio, 48000)["embeddings"], [[1, 0], [-1, 0]]
    )


def test_default_model_construction_needs_no_model_dependencies():
    import subprocess
    import sys

    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
from tactus.listen.models import MERT, MuQ, MERT_330M_MODEL
assert MERT().layer == 12
assert MERT(model_id=MERT_330M_MODEL).layer == 24
assert MuQ().layer == 12
assert 'torch' not in sys.modules
assert 'transformers' not in sys.modules
assert 'muq' not in sys.modules
""",
        ],
        check=True,
    )


def test_default_layer_uses_the_same_representation_as_the_explicit_layer():
    assert MERT().space == MERT(layer=12).space
    assert MuQ().space == MuQ(layer=12).space
    assert MERT(layer=1).space != MERT().space


def test_recipes_accept_an_encoder_without_a_window_interface():
    class ForeignEncoder:
        def embed_audio(self, clips, sample_rate, *, batch_size=4):
            return {
                "embeddings": _unit([[1, i + 1] for i in range(len(clips))]),
                "space": "foreign",
                "method": {},
            }

        def embed_text(self, texts, *, batch_size=32):
            return {
                "embeddings": _unit([[1, 1] for _ in texts]),
                "texts": texts,
                "space": "foreign",
                "method": {},
            }

    path = Path(__file__).parents[1] / "examples/audio-models/recipes.py"
    spec = importlib.util.spec_from_file_location("interface_recipes", path)
    recipes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(recipes)
    model = ForeignEncoder()
    assert isinstance(model, AudioTextEncoder)
    result = recipes.rank_samples([np.ones(10), np.ones(20)], 48000, ["tone"], encoder=model)
    np.testing.assert_allclose(result["cosine"], [[1], [3 / np.sqrt(10)]], atol=1e-6)
