"""Music feature selection/cache and shared lifecycle tests without model downloads."""

import subprocess
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from tactus.listen.models import (
    AST,
    CLAP_MUSIC_MODEL,
    GLAP,
    MERT,
    MERT_330M_MODEL,
    PINNED_AST_REVISIONS,
    AudioEncoder,
    AudioTextEncoder,
    Clap,
    MuQ,
    MuQMuLan,
    require_same_space,
)
from tactus.listen.models._core import _unit


def factories():
    return [
        Clap,
        lambda **k: Clap(model_id=CLAP_MUSIC_MODEL, **k),
        *[lambda model_id=m, **k: AST(model_id=model_id, **k) for m in PINNED_AST_REVISIONS],
        lambda **k: MERT(layer=12, **k),
        lambda **k: MERT(layer=24, model_id=MERT_330M_MODEL, **k),
        lambda **k: MuQ(layer=12, **k),
        MuQMuLan,
        GLAP,
    ]


@pytest.mark.parametrize("factory", factories())
def test_download_inventory_is_pinned_complete_and_uses_model_cache(factory, tmp_path, monkeypatch):
    huggingface_hub = pytest.importorskip("huggingface_hub")

    calls = []
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", lambda *a, **k: calls.append((a, k)))
    model = factory(
        model_dir=tmp_path / "weights", cache_dir=tmp_path / "features", local_files_only=True
    )
    assert model.download() is model and not model.is_loaded
    expected = [(r, s, f) for r, s, files in model._download_specs() for f in files]
    assert len(calls) == len(expected)
    for ((repo, filename), kw), (r, sha, f) in zip(calls, expected):
        assert (repo, filename, kw["revision"]) == (r, f, sha)
        assert len(sha) == 40 and kw["local_files_only"] is True
        assert kw["cache_dir"] == tmp_path / "weights"
    assert not (tmp_path / "features").exists()
    model._model = model._processor = model._torch = object()
    assert model.is_loaded
    assert model.load() is model  # Every adapter reuses its loaded model.
    assert model.unload() is model and not model.is_loaded
    assert model._processor is model._torch is None
    assert model.unload() is model


def test_download_does_not_import_torch_or_construct_models():
    pytest.importorskip("huggingface_hub")
    code = """
import sys
import huggingface_hub
huggingface_hub.hf_hub_download = lambda *a, **k: None
from tactus.listen.models import Clap, AST, GLAP, MERT, MuQ, MuQMuLan
for model in (Clap(), AST(), MERT(layer=1), MuQ(layer=1), MuQMuLan(), GLAP()):
    model.download()
    assert not model.is_loaded
assert 'torch' not in sys.modules
assert 'transformers' not in sys.modules
assert 'muq' not in sys.modules
"""
    subprocess.run([sys.executable, "-c", code], check=True)


@pytest.mark.parametrize("factory", factories())
def test_offline_download_rejects_missing_files(factory, tmp_path, monkeypatch):
    huggingface_hub = pytest.importorskip("huggingface_hub")

    def missing(*args, **kw):
        assert kw["local_files_only"] is True
        raise FileNotFoundError("not cached")

    monkeypatch.setattr(huggingface_hub, "hf_hub_download", missing)
    with pytest.raises(FileNotFoundError, match="not cached"):
        factory(local_files_only=True, model_dir=tmp_path).download()


@pytest.mark.parametrize("cls", [MERT, MuQ])
@pytest.mark.parametrize("layer", [-1, True, 1.5, "1"])
def test_layer_is_explicit_nonnegative_integer(cls, layer):
    with pytest.raises(ValueError, match="layer"):
        cls(layer=layer)


def test_default_layers_are_lazy_and_explicit_overrides_still_work():
    assert MERT().layer == 12
    assert MERT(model_id=MERT_330M_MODEL).layer == 24
    assert MuQ().layer == 12
    assert MERT(layer=1).layer == MuQ(layer=1).layer == 1
    assert not MERT().is_loaded and not MuQ().is_loaded
    with pytest.raises(ValueError, match="explicit layer"):
        MERT(model_id="custom/mert", revision="a" * 40)


class FakeMERT(MERT):
    def _encode_audio(self, arrays, padding):
        return _unit([[x.mean() + self.layer, np.square(x).mean() + 1] for x in arrays])


def test_layer_is_part_of_space_and_cache(tmp_path):
    x = np.ones(24000, np.float32)
    first = FakeMERT(layer=1, cache_dir=tmp_path)
    assert isinstance(first, AudioEncoder) and not isinstance(first, AudioTextEncoder)
    a = first.embed_windows(x, 24000)
    b = FakeMERT(layer=2, cache_dir=tmp_path).embed_windows(x, 24000)
    assert a["method"]["pooling"] == "time_mean" and a["method"]["layer"] == 1
    assert a["method"]["normalization"] == "l2"
    assert len(list(tmp_path.glob("*.npy"))) == 2
    with pytest.raises(ValueError, match="different spaces"):
        require_same_space(a, b)
    first.unload()
    first = FakeMERT(layer=1, cache_dir=tmp_path, local_files_only=True)
    first._encode_audio = lambda *a: pytest.fail("cache hit must not run inference")
    np.testing.assert_array_equal(first.embed_windows(x, 24000)["embeddings"], a["embeddings"])


def test_native_hidden_mean_uses_only_selected_layer_and_individual_windows():
    torch = pytest.importorskip("torch")
    model = MERT(layer=1)
    model._torch = torch
    model._model = object()
    model.load = lambda: model
    seen = []

    def hidden(x):
        seen.append(len(x))
        return (torch.zeros(1, 2, 3), torch.tensor([[[1.0, 2.0, 3.0], [3.0, 4.0, 5.0]]]))

    model._hidden = hidden
    result = model.embed_windows([np.ones(1, np.float32), np.ones(500, np.float32)], 24000)
    assert seen == [400, 500]
    np.testing.assert_allclose(result["embeddings"], _unit([[2, 3, 4], [2, 3, 4]]))
    assert result["windows"][0]["end_s"] == 1 / 24000


def test_mulan_repeats_tiny_input_to_exact_context_without_batch_padding():
    torch = pytest.importorskip("torch")
    model = MuQMuLan()
    model._torch = torch
    model.load = lambda: model
    seen = []

    def audio(x):
        seen.append(x.numpy().copy())
        return torch.tensor([[1.0, 2.0]])

    model._model = SimpleNamespace(mulan=SimpleNamespace(get_audio_latents=audio))
    a = model.embed_windows(
        [np.array([0.1, 0.2, 0.3], np.float32), np.ones(25000, np.float32)], 24000, batch_size=8
    )
    assert isinstance(model, AudioTextEncoder)
    assert [x.shape for x in seen] == [(1, 240000), (1, 240000)]
    np.testing.assert_array_equal(
        seen[0][0, :6], np.array([0.1, 0.2, 0.3, 0.1, 0.2, 0.3], np.float32)
    )
    assert a["windows"][0]["end_s"] == 3 / 24000
    assert a["model"]["submodels"]["text"]["revision"] in a["space"]


def test_glap_pads_tiny_windows_and_runs_each_window_alone():
    torch = pytest.importorskip("torch")
    model = GLAP()
    model._torch = torch
    model.load = lambda: model
    seen = []

    def encode_audio(x):
        seen.append(tuple(x.shape))
        return torch.tensor([[1.0, 2.0]])

    model._model = SimpleNamespace(encode_audio=encode_audio)
    result = model.embed_windows(
        [np.full(3, 0.1, np.float32), np.ones(20000, np.float32)], 16000, window_s=1, batch_size=8
    )
    assert isinstance(model, AudioTextEncoder)
    assert seen == [(1, 1600), (1, 16000), (1, 4000)]  # One forward per window, no peers.
    assert result["windows"][0]["end_s"] == 3 / 16000
    assert result["method"]["padding"] == "zero_to_minimum"
    assert result["method"]["minimum_samples"] == 1600


class FakeGLAP(GLAP):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.calls = []

    def _encode_text(self, texts, language):
        self.calls.append((list(texts), language))
        return _unit([[len(t), 1 + (language == "zho_Hant")] for t in texts])


def test_glap_text_language_is_explicit_and_part_of_the_cache_key(tmp_path):
    model = FakeGLAP(cache_dir=tmp_path)
    english = model.embed_text("a snare drum hit")
    chinese = model.embed_text("a snare drum hit", language="zho_Hant")
    assert english["method"]["language"] == "eng_Latn"
    assert chinese["method"]["language"] == "zho_Hant"
    assert model.calls == [(["a snare drum hit"], "eng_Latn"), (["a snare drum hit"], "zho_Hant")]
    assert english["space"] == chinese["space"]  # Languages share one space.
    assert len(list(tmp_path.glob("*.npy"))) == 2
    again = FakeGLAP(cache_dir=tmp_path, local_files_only=True)
    np.testing.assert_array_equal(
        again.embed_text("a snare drum hit", language="zho_Hant")["embeddings"],
        chinese["embeddings"],
    )
    assert again.calls == []
    for bad in ("zh", "ZHO_HANT", "", None):
        with pytest.raises(ValueError, match="language"):
            model.embed_text("x", language=bad)


def test_missing_muq_package_names_the_muq_extra(monkeypatch):
    from tactus.listen.models._music import _require_muq

    monkeypatch.setitem(sys.modules, "muq", None)  # Simulate an install without tactus[muq].
    with pytest.raises(ImportError, match=r"tactus\[muq\]"):
        _require_muq()
