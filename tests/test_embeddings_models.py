"""Opt-in real-model checks for every pinned checkpoint (TACTUS_MODELS=1).

Runs offline: pinned weights must already be in the Hugging Face cache. Uses synthetic
signals, so it checks contracts — complete loading, native label mapping, finite
scores, batch/single agreement, tiny inputs and tail coverage — not recognition.
"""

import os

import numpy as np
import pytest

from tactus.listen.models import (
    AST,
    CLAP_MODEL,
    CLAP_MUSIC_MODEL,
    PINNED_AST_REVISIONS,
    Clap,
    require_same_space,
)
from tactus.listen.models._labels import audioset_labels

pytestmark = [
    pytest.mark.models,
    pytest.mark.skipif(os.environ.get("TACTUS_MODELS") != "1", reason="set TACTUS_MODELS=1"),
]


SESSION_CLASSIFIERS = ["efficientat-mn04", "efficientat-mn10", "panns", "beats"]


def _classifier(name):
    from tactus.listen.models import BEATs, EfficientAT, PANNs

    if name not in SESSION_CLASSIFIERS:
        return AST(model_id=name, local_files_only=True)
    root = os.environ.get("TACTUS_OPENMIRLAB_MODEL_DIR")
    family = name.split("-")[0]
    kw = {"local_files_only": True, "model_dir": f"{root}/{family}" if root else None}
    if family == "efficientat":
        return EfficientAT(name.split("-")[1], **kw)
    return {"panns": PANNs, "beats": BEATs}[family](**kw)


@pytest.fixture(scope="module", params=sorted(PINNED_AST_REVISIONS) + SESSION_CLASSIFIERS)
def classifier(request):
    torch = pytest.importorskip("torch")
    torch.set_num_threads(4)
    model = _classifier(request.param)
    assert model.download() is model and not model.is_loaded
    model.load()
    loaded = model._model
    assert model.load()._model is loaded
    del loaded
    yield model
    model.unload()
    assert not model.is_loaded


def _signals(rate):
    t = np.arange(round(12.5 * rate)) / rate
    rng = np.random.default_rng(0)
    tone = (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    noise = (0.2 * rng.standard_normal(len(t))).astype(np.float32)
    stereo = np.stack([tone[: rate * 3], noise[: rate * 3]], axis=1)
    return [tone, noise, stereo, noise[:25]]  # 12.5 s, 12.5 s, 3 s stereo, 25 samples


def test_real_classifier_contract(classifier):
    rate = 44_100  # Exercise resampling to the model's native rate.
    result = classifier.classify_audio(_signals(rate), rate, window_s=5, hop_s=5, batch_size=4)
    scores = result["scores"]
    assert scores.shape[1] == 527 and np.isfinite(scores).all()
    assert scores.min() >= 0 and scores.max() <= 1
    names, mids = audioset_labels()
    assert dict(zip(result["label_ids"], result["labels"])) == dict(zip(mids, names))
    ends = {}
    for w in result["windows"]:
        ends[w["input_index"]] = w["end_s"]
    assert ends == {0: 12.5, 1: 12.5, 2: 3.0, 3: 25 / rate}
    assert len(result["windows"]) == 3 + 3 + 1 + 1


def test_real_batch_matches_single(classifier):
    rate = classifier.sample_rate
    clips = _signals(rate)
    batched = classifier.classify_audio(clips, rate, batch_size=8)["scores"]
    single = np.concatenate([classifier.classify_audio(c, rate)["scores"] for c in clips])
    np.testing.assert_allclose(batched, single, atol=5e-5)


def _check_input_view(model, long, short, rate):
    from tactus.listen.models._core import _unit

    assert 10 < len(long) / rate < 20
    clips = [long, short]
    windows = model.embed_windows(clips, rate)
    direct = model.embed_audio(clips, rate)
    tail_s = len(long) / rate - 10
    expected = _unit(
        [
            10 * windows["embeddings"][0] + tail_s * windows["embeddings"][1],
            windows["embeddings"][2],
        ]
    )
    assert direct["embeddings"].shape == (2, windows["embeddings"].shape[1])
    assert "windows" not in direct
    np.testing.assert_allclose(direct["embeddings"], expected, atol=5e-5)
    np.testing.assert_allclose(np.linalg.norm(direct["embeddings"], axis=1), 1, atol=1e-5)
    individual = np.concatenate([model.embed_audio(c, rate)["embeddings"] for c in clips])
    np.testing.assert_allclose(direct["embeddings"], individual, atol=5e-5)
    require_same_space(direct, windows)
    return direct


@pytest.mark.parametrize("model_id", [CLAP_MODEL, CLAP_MUSIC_MODEL])
def test_real_clap_checkpoint(model_id):
    pytest.importorskip("torch")
    model = Clap(model_id=model_id, local_files_only=True)
    assert model.download() is model and not model.is_loaded
    model.load()
    loaded = model._model
    assert model.load()._model is loaded
    del loaded
    rate = 48_000
    clips = _signals(rate)
    audio = model.embed_windows(clips, rate, batch_size=4)
    text = model.embed_text(["a sine tone", "white noise"])
    assert require_same_space(audio, text).startswith(model_id + "@")
    vectors = audio["embeddings"]
    assert np.isfinite(vectors).all()
    np.testing.assert_allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-5)
    single = np.concatenate([model.embed_windows(c, rate)["embeddings"] for c in clips])
    np.testing.assert_allclose(vectors, single, atol=5e-5)
    assert [w["end_s"] for w in audio["windows"]][-1] == 25 / rate
    direct = _check_input_view(model, clips[0], clips[-1], rate)
    require_same_space(direct, text)
    _check_clap_discriminates(model, rate)
    model.unload()
    assert not model.is_loaded


def _check_clap_discriminates(model, rate):
    """Different inputs must not collapse onto one vector (laion/larger_clap_music did:
    audio-audio ~0.95, text-text ~0.999, every text cosine ~0)."""
    t = np.arange(5 * rate) / rate
    sine = (0.5 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    noise = np.random.default_rng(0).normal(0, 0.3, len(t)).astype(np.float32)
    audio = model.embed_audio([sine, noise], rate)["embeddings"]
    text = model.embed_text(["a sine wave tone", "white noise"])["embeddings"]
    assert audio[0] @ audio[1] < 0.8
    assert text[0] @ text[1] < 0.9
    scores = audio @ text.T
    assert scores[0, 0] > scores[0, 1] and scores[1, 1] > scores[1, 0]


@pytest.fixture(params=["mert95", "mert330", "muq", "mulan", "glap"])
def music_encoder(request, tmp_path):
    from tactus.listen.models import GLAP, MERT, MERT_330M_MODEL, MuQ, MuQMuLan

    torch = pytest.importorskip("torch")
    torch.set_num_threads(4)
    kw = {"local_files_only": True, "cache_dir": tmp_path / "features"}
    if directory := os.environ.get("TACTUS_MUSIC_MODEL_DIR"):
        kw["model_dir"] = directory
    factories = {
        "mert95": lambda: MERT(**kw),
        "mert330": lambda: MERT(model_id=MERT_330M_MODEL, **kw),
        "muq": lambda: MuQ(**kw),
        "mulan": lambda: MuQMuLan(**kw),
        "glap": lambda: GLAP(
            **{**kw, "model_dir": os.environ.get("TACTUS_GLAP_MODEL_DIR", kw.get("model_dir"))}
        ),
    }
    model = factories[request.param]()
    assert model.download() is model and not model.is_loaded
    model.load()
    loaded = model._model
    assert model.load()._model is loaded  # No second model construction.
    del loaded
    yield model
    model.unload()


def test_real_music_encoder_lifecycle_and_batch_independence(music_encoder):
    model = music_encoder
    rate = 44_100
    rng = np.random.default_rng(42)
    clips = [
        rng.normal(0, 0.1, round(2.3 * rate)).astype(np.float32),
        np.zeros(rate // 4, np.float32),
        np.full(1, 0.1, np.float32),
    ]
    # First run deliberately avoids cache: both grouping choices must perform inference.
    cache = model.cache_dir
    model.cache_dir = None
    batched = model.embed_windows(clips, rate, window_s=2, batch_size=4)
    single = model.embed_windows(clips, rate, window_s=2, batch_size=1)
    vectors = batched["embeddings"]
    assert vectors.shape == (
        4,
        768 if "95M" in model.model_id else 512 if "MuLan" in model.model_id else 1024,
    )
    assert np.isfinite(vectors).all()
    np.testing.assert_allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-5)
    np.testing.assert_allclose(vectors, single["embeddings"], atol=5e-5)
    assert batched["windows"] == [
        {"input_index": 0, "start_s": 0, "end_s": 2},
        {"input_index": 0, "start_s": 2, "end_s": 2.3},
        {"input_index": 1, "start_s": 0, "end_s": 0.25},
        {"input_index": 2, "start_s": 0, "end_s": 1 / rate},
    ]
    if "GLAP" in model.model_id:
        texts = ["a tone", "a person speaking about drum machines", "white noise"]
        text = model.embed_text(texts, batch_size=3)
        individual = np.concatenate([model.embed_text(t)["embeddings"] for t in texts])
        require_same_space(batched, text)
        np.testing.assert_allclose(text["embeddings"], individual, atol=5e-5)
        chinese = model.embed_text("安靜的鋼琴", language="zho_Hant")
        require_same_space(text, chinese)
        assert chinese["method"]["language"] == "zho_Hant"
        assert np.isfinite(chinese["embeddings"]).all()
        with model._torch.inference_mode():
            native_text = model._model.encode_text([texts[0]]).numpy()
            silence = model._torch.from_numpy(np.zeros(4000, np.float32)[None])
            native = model._model.encode_audio(silence).numpy()
        np.testing.assert_allclose(text["embeddings"][:1], native_text, atol=5e-5)
        np.testing.assert_allclose(vectors[2:3], native, atol=5e-5)
        assert model.embed_text("piano " * 600)["embeddings"].shape == (1, 1024)
    elif "MuLan" in model.model_id:
        texts = ["a tone", "a recording of soft drums and bass with no vocals", "安靜的鋼琴"]
        text = model.embed_text(texts, batch_size=3)
        individual = np.concatenate([model.embed_text(t)["embeddings"] for t in texts])
        require_same_space(batched, text)
        np.testing.assert_allclose(text["embeddings"], individual, atol=5e-5)
        # Native tower, without a padding peer, must agree with the adapter.
        with model._torch.inference_mode():
            native = model._model.mulan.get_text_latents(raw_texts=[texts[0]]).numpy()
        np.testing.assert_allclose(text["embeddings"][:1], native, atol=5e-5)
        assert model.embed_text("piano " * 600)["embeddings"].shape == (1, 512)
    else:
        # Independent direct native forward for the 0.25 s silence window.
        from tactus.listen.models._core import _unit

        with model._torch.inference_mode():
            hidden = model._hidden(np.zeros(6000, np.float32))
            native = _unit(hidden[model.layer].mean(1).numpy())
        np.testing.assert_allclose(vectors[2:3], native, atol=5e-5)
    model.cache_dir = cache
    cached = model.embed_windows(clips, rate, window_s=2)
    before_unload = cached["embeddings"].copy()
    model.unload()
    assert not model.is_loaded
    np.testing.assert_array_equal(
        model.embed_windows(clips, rate, window_s=2)["embeddings"], before_unload
    )
    assert not model.is_loaded  # Feature-cache hits must not load weights.
    # Uncached inference after unload must reload successfully.
    model.cache_dir = None
    reloaded = model.embed_windows(clips[-1], rate)["embeddings"]
    assert model.is_loaded
    np.testing.assert_allclose(reloaded, before_unload[-1:], atol=5e-5)

    direct = _check_input_view(model, np.tile(clips[0], 5), clips[-1], rate)
    if "MuLan" in model.model_id or "GLAP" in model.model_id:
        require_same_space(direct, text)
