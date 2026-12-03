"""Known-answer orchestration/composition checks; never download model weights.

Fake inference only checks routing/cache/recipes. Real checkpoint observations belong
to the opt-in experiment and do not become retrieval-quality claims in these tests.
"""

import importlib.util
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from tactus.listen.models import (
    AST,
    CLAP_MODEL,
    CLAP_REVISION,
    AudioClassifier,
    AudioEncoder,
    AudioTextEncoder,
    Clap,
    _resample,
    _unit,
    require_same_space,
)
from tactus.listen.models._labels import audioset_labels


class FakeClap(Clap):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.calls = []

    def _encode_audio(self, arrays, padding):
        self.calls.append(("audio", len(arrays), padding, arrays))
        return _unit([[float(x.mean()), float(np.square(x).mean()) + 1] for x in arrays])

    def _encode_text(self, texts):
        self.calls.append(("text", len(texts)))
        return _unit([[len(t), 1] for t in texts])


class FakeAST(AST):
    def _encode_audio(self, arrays, padding):
        self._model = SimpleNamespace(config=SimpleNamespace(id2label={0: "Speech", 1: "Music"}))
        return np.tile([0.7, 0.8], (len(arrays), 1))


def test_import_and_construction_do_not_import_models_or_make_cache(tmp_path):
    code = (
        "import sys; from tactus.listen.models import Clap, AST; "
        f"Clap(cache_dir={str(tmp_path / 'absent')!r}); AST(); "
        "assert 'torch' not in sys.modules; assert 'transformers' not in sys.modules"
    )
    subprocess.run([sys.executable, "-c", code], check=True)
    assert not (tmp_path / "absent").exists()


def test_full_coverage_tail_owners_and_batch_limit():
    model = FakeClap()
    clips = [np.ones(23, np.float32), np.zeros(4, np.float32)]
    result = model.embed_windows(clips, 2, window_s=5, hop_s=3, batch_size=2)
    assert result["windows"] == [
        {"input_index": 0, "start_s": 0, "end_s": 5},
        {"input_index": 0, "start_s": 3, "end_s": 8},
        {"input_index": 0, "start_s": 6, "end_s": 11},
        {"input_index": 0, "start_s": 9, "end_s": 11.5},
        {"input_index": 1, "start_s": 0, "end_s": 2},
    ]
    assert [c[1] for c in model.calls] == [2, 2, 1]
    assert result["embeddings"].shape == (5, 2)
    assert result["embeddings"].dtype == np.float32
    np.testing.assert_allclose(np.linalg.norm(result["embeddings"], axis=1), 1)
    assert result["inputs"][0]["frames"] == 23
    assert len(result["inputs"][0]["mono_float32_sha256"]) == 64


def test_channel_mean_and_resampling_preserve_constant_and_input():
    x = np.tile([0.2, 0.6], (200, 1)).astype(np.float32)
    original = x.copy()
    model = FakeClap()
    model.embed_windows(x, 48_000)
    np.testing.assert_allclose(model.calls[0][3][0], 0.4)
    np.testing.assert_array_equal(x, original)
    resampled = _resample(np.ones(1000, np.float32), 1000, 2000)
    assert len(resampled) == 2000
    np.testing.assert_allclose(resampled[100:-100], 1, atol=1e-3)


def test_content_cache_survives_instances_and_changes_only_affected_items(tmp_path):
    x = np.ones(1000, np.float32)
    first = FakeClap(cache_dir=tmp_path)
    original = first.embed_windows([x, x * 0.5], 1000)["embeddings"]
    second = FakeClap(cache_dir=tmp_path, local_files_only=True)
    np.testing.assert_array_equal(second.embed_windows([x, x * 0.5], 1000)["embeddings"], original)
    assert second.calls == []
    second.embed_windows([x, x * 0.6], 1000)
    assert [c[1] for c in second.calls] == [1]
    second.calls.clear()
    second.embed_windows(x, 2000)  # Same bytes, different sample rate.
    second.embed_windows(x, 1000, padding="pad")
    assert len(second.calls) == 2
    third = FakeClap(cache_dir=tmp_path, revision="a" * 40)
    third.embed_windows(x, 1000)
    assert len(third.calls) == 1


def test_text_cache_literal_strings_and_order(tmp_path):
    first = FakeClap(cache_dir=tmp_path)
    a = first.embed_text(["short", "longer", "short"], batch_size=2)
    assert a["texts"] == ["short", "longer", "short"]
    second = FakeClap(cache_dir=tmp_path)
    b = second.embed_text(["longer", "short"])
    assert second.calls == []
    np.testing.assert_array_equal(b["embeddings"], a["embeddings"][[1, 0]])


def test_corrupt_cache_is_recomputed_and_inference_failure_is_not_cached(tmp_path):
    first = FakeClap(cache_dir=tmp_path)
    first.embed_text("test")
    [path] = list(tmp_path.glob("*.npy"))
    path.write_bytes(b"broken")
    second = FakeClap(cache_dir=tmp_path)
    second.embed_text("test")
    assert len(second.calls) == 1
    path.unlink()

    def fail(_):
        raise RuntimeError("model unavailable")

    second._encode_text = fail
    with pytest.raises(RuntimeError, match="model unavailable"):
        second.embed_text("test")
    assert not list(tmp_path.glob("*.npy"))


def test_ast_scores_are_not_embeddings_or_softmax():
    result = FakeAST().classify_audio(np.ones(170, np.float32), 10)
    assert "embeddings" not in result
    assert result["labels"] == ["Speech", "Music"]
    assert result["label_ids"] == ["/m/09x0r", "/m/04rlf"]
    assert result["scores"].shape == (2, 2)
    np.testing.assert_allclose(result["scores"].sum(1), 1.5)
    assert result["windows"][-1]["end_s"] == 17


@pytest.mark.parametrize(
    "audio",
    [
        [],
        np.array([]),
        np.ones(10, dtype=int),
        np.array([np.nan]),
        np.ones((5, 0)),
        np.ones((1, 2, 3)),
    ],
)
def test_invalid_audio_fails_before_model_use(audio):
    model = FakeClap()
    with pytest.raises(ValueError):
        model.embed_windows(audio, 48000)
    assert model.calls == []


@pytest.mark.parametrize(
    "kw",
    [
        {"window_s": 11},
        {"hop_s": 11},
        {"hop_s": 0},
        {"window_s": float("nan")},
        {"batch_size": 0},
        {"padding": "unknown"},
    ],
)
def test_invalid_method_fails_before_model_use(kw):
    model = FakeClap()
    with pytest.raises(ValueError):
        model.embed_windows(np.ones(10, np.float32), 48000, **kw)
    assert model.calls == []


def test_invalid_text_revision_and_zero_vectors():
    with pytest.raises(ValueError, match="revision"):
        Clap(model_id="custom/model")
    with pytest.raises(ValueError):
        Clap(revision="main")
    with pytest.raises(ValueError):
        FakeClap().embed_text([""])
    with pytest.raises(ValueError):
        _unit([[0, 0]])


@pytest.fixture
def recipes():
    path = Path(__file__).parents[1] / "examples/audio-models/recipes.py"
    spec = importlib.util.spec_from_file_location("audio_model_recipes", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_recipes_pool_rank_compare_and_describe(recipes):
    clips = [np.ones(4800, np.float32) * 0.2, np.ones(4800, np.float32) * 0.4]
    model = FakeClap()
    ranked = recipes.rank_samples(clips, 48000, ["one", "two"], encoder=model)
    expected = ranked["audio"]["embeddings"] @ ranked["text"]["embeddings"].T
    np.testing.assert_allclose(ranked["cosine"], expected)
    assert ranked["order"].shape == (2, 2)
    np.testing.assert_array_equal(ranked["order"][:, 0], [1, 0])
    compared = recipes.compare_references(clips[0], clips, 48000, encoder=model)
    assert compared["cosine"][0] == pytest.approx(1, abs=1e-6)
    assert compared["observations"][0]["decay_40db_s"] == pytest.approx(0.1)
    described = recipes.describe_sample(
        clips[0], 48000, ["one", "two"], encoder=model, classifier=FakeAST()
    )
    assert len(described["matches"]) == 2
    assert described["classes"][0]["label"] == "Music"
    assert recipes.measurements(np.zeros(4800), 48000)["decay_40db_s"] is None


def test_tail_measurement_has_known_duration(recipes):
    # 1 s exponential reaches -40 dB amplitude at 0.5 s; 10 ms block quantization.
    x = np.exp(-np.log(100) * np.arange(48000) / (0.5 * 48000))
    assert recipes.measurements(x, 48000)["decay_40db_s"] == pytest.approx(0.5, abs=0.02)


# --- Capabilities and the shared classifier contract (fake inference, no weights) ----


def _content_scores(arrays, columns):
    """Per-row scores that depend only on that row's samples (never on batch peers)."""
    rows = []
    for x in arrays:
        level = float(np.abs(x).mean()) + 0.01 * len(x) / 1000
        rows.append(1 / (1 + np.exp(-(np.linspace(-3, 3, columns) + level))))
    return np.asarray(rows, np.float32)


class ContentAST(AST):
    """AST orchestration with fake inference and a native order unlike the CSV."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.calls = []

    def _encode_audio(self, arrays, padding):
        self.calls.append([len(x) for x in arrays])
        names = audioset_labels()[0][::-1]
        self._model = SimpleNamespace(config=SimpleNamespace(id2label=dict(enumerate(names))))
        return _content_scores(arrays, 527)


class ForeignClassifier:
    """Not a Tactus class: satisfies AudioClassifier structurally, three own columns."""

    def __init__(self):
        self.calls = []

    def classify_audio(self, arrays, sample_rate, *, window_s=10.0, hop_s=None, batch_size=4):
        arrays = [arrays] if isinstance(arrays, np.ndarray) else list(arrays)
        self.calls.append(len(arrays))
        return {
            "scores": _content_scores(arrays, 3),
            "labels": ["Music", "Speech", "Cat"],
            "label_ids": ["/m/04rlf", "/m/09x0r", "/m/01yrx"],
            "windows": [
                {"input_index": i, "start_s": 0.0, "end_s": len(x) / sample_rate}
                for i, x in enumerate(arrays)
            ],
            "input_count": len(arrays),
            "inputs": [],
            "model": {"model_id": "foreign"},
            "method": {"score": "independent_sigmoid", "calibrated": False},
        }


CLASSIFIERS = {"ast": ContentAST, "foreign": ForeignClassifier}


def test_capabilities_are_structural_and_exact():
    clap = Clap()
    assert isinstance(clap, AudioEncoder) and isinstance(clap, AudioTextEncoder)
    assert not isinstance(clap, AudioClassifier)
    for model in (AST(), ForeignClassifier()):
        assert isinstance(model, AudioClassifier)
        assert not isinstance(model, AudioEncoder)


def test_ast_classifier_contract():
    model = ContentAST()
    rate = model.sample_rate
    clips = [np.ones(23 * rate // 2, np.float32) * 0.1, np.full(3, 0.5, np.float32)]
    result = model.classify_audio(clips, rate, window_s=5, hop_s=4, batch_size=2)
    assert set(result) == {
        "scores",
        "labels",
        "label_ids",
        "windows",
        "input_count",
        "inputs",
        "model",
        "method",
    }
    assert result["scores"].shape == (4, 527) and result["scores"].dtype == np.float32
    assert result["method"]["operation"] == "classify"
    assert result["method"]["score"] == "independent_sigmoid"
    assert result["method"]["calibrated"] is False
    assert result["method"]["padding"] == "zero"
    # Complete tail coverage, and a 3-sample input still gets its own window.
    assert [w["end_s"] for w in result["windows"] if w["input_index"] == 0][-1] == 11.5
    assert result["windows"][-1] == {"input_index": 1, "start_s": 0, "end_s": 3 / rate}
    assert [len(c) for c in model.calls] == [2, 2]
    # Native label order (reversed here) is kept; MIDs follow each named column.
    names, mids = audioset_labels()
    assert result["labels"] == list(names[::-1])
    assert result["label_ids"] == list(mids[::-1])


def test_ast_batch_matches_single():
    model = ContentAST()
    rate = model.sample_rate
    clips = [np.full(n, v, np.float32) for n, v in ((rate, 0.1), (rate // 3, 0.7), (7, 0.2))]
    batched = model.classify_audio(clips, rate, batch_size=3)["scores"]
    single = np.concatenate([model.classify_audio(c, rate)["scores"] for c in clips])
    np.testing.assert_allclose(batched, single, atol=1e-6)


def test_classifier_labels_must_match_columns():
    class Broken(ContentAST):
        def _encode_audio(self, arrays, padding):
            super()._encode_audio(arrays, padding)
            return _content_scores(arrays, 526)

    with pytest.raises(ValueError, match="do not match"):
        Broken().classify_audio(np.ones(100, np.float32), 16000)


def test_require_same_space_guards_cross_model_comparison():
    clap = FakeClap()
    audio = clap.embed_windows(np.ones(100, np.float32), 1000)
    text = clap.embed_text("a sound")
    assert require_same_space(audio, text) == f"{CLAP_MODEL}@{CLAP_REVISION}"
    other = FakeClap(revision="b" * 40).embed_text("a sound")
    with pytest.raises(ValueError, match="different spaces"):
        require_same_space(audio, other)
    with pytest.raises(ValueError, match="space"):
        require_same_space(audio, {"embeddings": text["embeddings"]})


@pytest.mark.parametrize("name", sorted(CLASSIFIERS))
def test_recipes_reuse_across_classifiers(recipes, name):
    classifier = CLASSIFIERS[name]()
    clips = [np.full(4800, v, np.float32) for v in (0.1, 0.9)]
    scanned = recipes.scan_samples(clips, 48000, classifier=classifier, top=3)
    assert len(scanned["samples"]) == 2 and len(scanned["samples"][0]) == 3
    assert len(classifier.calls) == 1  # One batched call, one model.
    top = scanned["samples"][1][0]
    column = scanned["classification"]["label_ids"].index(top["label_id"])
    assert scanned["classification"]["labels"][column] == top["label"]
    assert top["score"] == pytest.approx(scanned["pooled_scores"][1].max())
    described = recipes.describe_sample(
        clips[0], 48000, ["one", "two"], encoder=FakeClap(), classifier=classifier
    )
    assert described["classes"][0]["label_id"] in scanned["classification"]["label_ids"]


def test_select_labels_joins_classifiers_by_id_not_column(recipes):
    x = np.full(16000, 0.3, np.float32)
    ast = ContentAST().classify_audio(x, 16000)
    foreign = ForeignClassifier().classify_audio(x, 16000)
    speech_music = ["/m/09x0r", "/m/04rlf"]
    for result in (ast, foreign):
        picked = recipes.select_labels(result, speech_music)
        columns = [result["label_ids"].index(m) for m in speech_music]
        np.testing.assert_array_equal(picked, result["scores"][:, columns])
    assert ast["label_ids"][:2] != foreign["label_ids"][:2]
    with pytest.raises(KeyError):
        recipes.select_labels(foreign, ["/m/not-a-class"])


def test_pinned_checkpoints_are_distinct_spaces():
    from tactus.listen.models import CLAP_MUSIC_MODEL, CLAP_MUSIC_REVISION

    music = FakeClap(model_id=CLAP_MUSIC_MODEL)
    assert music.revision == CLAP_MUSIC_REVISION
    general = FakeClap()
    a = general.embed_windows(np.ones(100, np.float32), 1000)
    b = music.embed_windows(np.ones(100, np.float32), 1000)
    np.testing.assert_array_equal(a["embeddings"], b["embeddings"])  # Same fake numbers...
    with pytest.raises(ValueError, match="different spaces"):
        require_same_space(a, b)  # ...but never comparable across checkpoints.
    with pytest.raises(ValueError, match="revision"):
        Clap(model_id="laion/some-other-clap")


def test_broken_hub_clap_music_is_refused_with_the_corrected_id():
    from tactus.listen.models import CLAP_MUSIC_MODEL

    with pytest.raises(ValueError, match=CLAP_MUSIC_MODEL):
        Clap(model_id="laion/larger_clap_music")
    with pytest.raises(ValueError, match="untrained"):
        Clap(model_id="laion/larger_clap_music", revision="0" * 40)


def test_cache_identity_records_frontend_dependencies():
    # Transformers silently swaps AST's Kaldi filterbank for a numpy approximation when
    # torchaudio is absent, so its version must separate cached features.
    identity = FakeClap()._identity()
    assert {"torch", "torchaudio", "transformers"} <= set(identity["dependencies"])


def test_pinned_ast_checkpoints_resolve_revisions():
    from tactus.listen.models import PINNED_AST_REVISIONS

    for model_id, revision in PINNED_AST_REVISIONS.items():
        assert AST(model_id=model_id).revision == revision
    with pytest.raises(ValueError, match="revision"):
        AST(model_id="someone/other-ast")
