"""CLAP2 adapter boundaries and opt-in official-weight integration."""

import json
import os
import subprocess
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from tactus.listen.models import (
    CLAP2_MODEL,
    CLAP2_XXS_MODEL,
    PINNED_CLAP2_REVISIONS,
    AudioEncoder,
    AudioTextEncoder,
    Clap,
    Clap2,
    require_same_space,
)
from tactus.listen.models._core import _unit


class Directions(Clap2):
    def _encode_audio(self, arrays, padding):
        return _unit([[len(x), float(x.mean()) + 1] for x in arrays])

    def _encode_text(self, texts):
        return _unit([[len(t), 1] for t in texts])


def test_lazy_construction_and_pinned_spaces():
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
from tactus.listen.models import Clap2, PINNED_CLAP2_REVISIONS
for name, sha in PINNED_CLAP2_REVISIONS.items():
    model = Clap2(model_id=name)
    assert model.revision == sha and not model.is_loaded
assert 'torch' not in sys.modules and 'open_clip' not in sys.modules
""",
        ],
        check=True,
    )
    model = Clap2()
    assert model.model_id == CLAP2_MODEL
    assert isinstance(model, AudioEncoder) and isinstance(model, AudioTextEncoder)
    assert len(PINNED_CLAP2_REVISIONS) == 5
    with pytest.raises(ValueError, match="immutable"):
        Clap2(model_id="unknown/model")
    with pytest.raises(ValueError, match="immutable"):
        Clap2(revision="main")
    with pytest.raises(ValueError, match="space"):
        require_same_space({"space": model.space}, {"space": Clap().space})
    with pytest.raises(ValueError, match="space"):
        require_same_space({"space": model.space}, {"space": Clap2(model_id=CLAP2_XXS_MODEL).space})


def test_full_windows_native_duration_pooling_and_cache(tmp_path):
    model = Directions(cache_dir=tmp_path)
    audio = np.r_[np.ones(30 * 32000), -np.ones(32000)].astype(np.float32)
    windows = model.embed_windows(audio, 32000)
    assert windows["windows"] == [
        {"input_index": 0, "start_s": 0, "end_s": 30},
        {"input_index": 0, "start_s": 30, "end_s": 31},
    ]
    result = model.embed_audio(audio, 32000)
    np.testing.assert_allclose(
        result["embeddings"],
        _unit([30 * windows["embeddings"][0] + windows["embeddings"][1]]),
        atol=1e-7,
    )
    assert windows["method"]["padding"] == "native_minimum_and_patch"
    short = model.embed_audio(np.ones(32000, np.float32), 32000)
    np.testing.assert_allclose(short["embeddings"], _unit([[32000, 2]]))
    text = model.embed_text("a dusty piano loop")
    require_same_space(result, text)
    model._encode_audio = model._encode_text = lambda *a: pytest.fail(
        "cache should bypass inference"
    )
    np.testing.assert_array_equal(
        model.embed_audio(audio, 32000)["embeddings"], result["embeddings"]
    )
    np.testing.assert_array_equal(
        model.embed_text("a dusty piano loop")["embeddings"], text["embeddings"]
    )
    assert not model.is_loaded
    with pytest.raises(ValueError, match="window_s"):
        model.embed_windows(audio, 32000, window_s=31)
    with pytest.raises(ValueError, match="nonempty"):
        model.embed_text([""])


def test_loader_uses_only_pinned_local_snapshot_and_releases_processors(tmp_path, monkeypatch):
    calls = []
    cfg = {
        "model_cfg": {
            "audio_cfg": {
                "model_type": "naflexvit",
                "sample_rate": 32000,
                "mel_bins": 128,
                "window_size": 1024,
            },
            "text_cfg": {
                "context_length": 256,
                "tokenizer_type": "tiktoken",
                "tiktoken_bpe_path": "open_clip_tiktoken/r50k_base.tiktoken",
                "tiktoken_config_path": "open_clip_tiktoken/r50k_base.json",
            },
        }
    }
    (tmp_path / "open_clip_config.json").write_text(json.dumps(cfg))
    native = SimpleNamespace(to=lambda *a, **k: native, eval=lambda: native)

    def snapshot(repo, **kw):
        calls.append((repo, kw))
        return str(tmp_path)

    def create(source, **kw):
        assert source == f"local-dir:{tmp_path}"
        assert kw == {"device": "cpu", "precision": "fp32"}
        return native, lambda: "transform"

    def tokenizer(source):
        assert source == f"local-dir:{tmp_path}"
        return "tokenizer"

    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(float32="float32"))
    monkeypatch.setitem(
        sys.modules,
        "open_clip",
        SimpleNamespace(create_model_from_pretrained=create, get_tokenizer=tokenizer),
    )
    monkeypatch.setitem(
        sys.modules,
        "huggingface_hub",
        SimpleNamespace(
            snapshot_download=snapshot,
            hf_hub_download=lambda repo, filename, **kw: calls.append((filename, kw)),
        ),
    )
    model = Clap2(model_dir=tmp_path, local_files_only=True)
    assert model.load() is model and model.load()._model is native
    assert len(calls) == 5
    assert all(
        kw["local_files_only"] is True
        and kw["revision"] == model.revision
        and kw["cache_dir"] == tmp_path
        for _, kw in calls
    )
    assert model._processor == ("transform", "tokenizer")
    assert model.unload() is model and not model.is_loaded and model._processor is None
    model.load()
    assert len(calls) == 10
    model.unload()
    cfg["model_cfg"]["text_cfg"]["tiktoken_bpe_path"] = "remote-or-unpinned-tokenizer"
    (tmp_path / "open_clip_config.json").write_text(json.dumps(cfg))
    with pytest.raises(ValueError, match="pinned local tiktoken"):
        model.load()
    assert not model.is_loaded


def test_native_calls_preserve_duration_and_isolate_batch_peers():
    torch = pytest.importorskip("torch")
    lengths, texts = [], []

    def transform(pair):
        waveform, rate = pair
        lengths.append(waveform.shape[-1])
        assert rate == 32000
        return {"patches": waveform, "patch_valid": torch.ones(1)}

    def tokenize(strings):
        texts.append(strings)
        return torch.tensor([[len(strings[0]), 1.0]])

    model = Clap2()
    model._torch = torch
    model._processor = transform, tokenize
    model._model = SimpleNamespace(
        encode_audio=lambda data: torch.tensor([[data["patches"].shape[-1], 1.0]]),
        encode_text=lambda data: data,
    )
    a, b = np.ones(32000, np.float32), np.ones(25, np.float32)
    model.embed_audio([a, b], 32000)
    model.embed_text(["short", "a much longer description"])
    assert lengths == [32000, 25]
    assert texts == [["short"], ["a much longer description"]]


@pytest.mark.models
@pytest.mark.skipif(
    os.environ.get("TACTUS_CLAP2") != "1" and os.environ.get("TACTUS_MODELS") != "1",
    reason="set TACTUS_CLAP2=1; cached weights required",
)
@pytest.mark.parametrize("model_id,dim", [(CLAP2_XXS_MODEL, 224), (CLAP2_MODEL, 640)])
def test_real_clap2_matches_official_inference_and_lifecycle(model_id, dim, tmp_path):
    import torch

    torch.set_num_threads(4)
    model = Clap2(model_id=model_id, local_files_only=True, cache_dir=tmp_path)
    model.load()
    loaded = model._model
    assert model.load()._model is loaded
    rate = 32000
    t = np.arange(rate) / rate
    tone = (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    noise = np.random.default_rng(0).normal(0, 0.2, 2 * rate).astype(np.float32)
    clips = [tone, noise, noise[:25], np.stack([tone, tone], axis=1)]
    audio = model.embed_audio(clips, rate)
    text = model.embed_text(["a sine wave tone", "white noise"])
    assert audio["embeddings"].shape == (4, dim)
    require_same_space(audio, text)
    assert audio["embeddings"].dtype == np.float32
    np.testing.assert_allclose(np.linalg.norm(audio["embeddings"], axis=1), 1, atol=1e-6)
    assert audio["embeddings"][0] @ audio["embeddings"][1] < 0.99
    assert text["embeddings"][0] @ text["embeddings"][1] < 0.99
    transform, tokenizer = model._processor
    with torch.inference_mode():
        patches = transform((torch.from_numpy(tone[None]), rate))
        official_audio = _unit(
            loaded.encode_audio({k: v[None] for k, v in patches.items()}).numpy()
        )
        official_text = _unit(loaded.encode_text(tokenizer(["a sine wave tone"])).numpy())
    np.testing.assert_allclose(audio["embeddings"][:1], official_audio, atol=1e-6)
    np.testing.assert_allclose(text["embeddings"][:1], official_text, atol=1e-6)
    single = np.concatenate([model.embed_audio(c, rate)["embeddings"] for c in clips])
    np.testing.assert_allclose(audio["embeddings"], single, atol=1e-6)
    long = np.tile(tone, 31)
    windows = model.embed_windows(long, rate)
    assert windows["windows"][-1]["end_s"] == 31
    expected = _unit([30 * windows["embeddings"][0] + windows["embeddings"][1]])
    np.testing.assert_allclose(model.embed_audio(long, rate)["embeddings"], expected, atol=1e-6)
    model.unload()
    assert not model.is_loaded and model._processor is None
    model.embed_audio(clips, rate)
    model.embed_text(["a sine wave tone", "white noise"])
    assert not model.is_loaded  # Derived cache works with no model in memory.
    model.load()
    assert model.is_loaded and model._model is not loaded
    model.unload()
