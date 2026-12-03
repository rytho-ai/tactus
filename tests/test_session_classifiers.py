"""Session-backed AudioSet classifiers: contract checks with fake package sessions.

No weights or package model code run here; real inference is in test_embeddings_models.
"""

import subprocess
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from tactus.listen.models import AudioClassifier, AudioEncoder, BEATs, EfficientAT, PANNs
from tactus.listen.models._labels import audioset_labels
from tactus.listen.models._session_classifiers import _beats_label_ids


def factories():
    return {
        "mn04": lambda **k: EfficientAT("mn04", **k),
        "mn10": lambda **k: EfficientAT("mn10", **k),
        "panns": PANNs,
        "beats": BEATs,
    }


class FakeSession:
    def __init__(self, mids, sha, use_label_ids=False):
        self.mids, self.sha, self.use_label_ids = list(mids), sha, use_label_ids
        self.inputs, self.closed = [], False

    def load(self):
        return self

    def loaded_checkpoint_info(self):
        return {"files": {"model": {"sha256": self.sha}}}

    def infer(self, audio, *, sample_rate):
        self.inputs.append((len(audio), sample_rate))
        level = float(np.abs(audio).mean()) + len(audio) * 1e-9
        scores = 1 / (1 + np.exp(-(np.linspace(-2, 2, 527) + level)))
        ids = {"label_ids": tuple(self.mids)} if self.use_label_ids else {"mids": tuple(self.mids)}
        return SimpleNamespace(scores=tuple(scores), **ids)

    def close(self):
        self.closed = True


def fake(model):
    session = FakeSession(
        model._native_label_ids(), model._checkpoint_sha256, use_label_ids=isinstance(model, PANNs)
    )
    model._session = lambda: session
    return session


def test_construction_imports_no_torch_or_packages():
    code = (
        "import sys; from tactus.listen.models import EfficientAT, PANNs, BEATs; "
        "[EfficientAT('mn04'), EfficientAT('mn10'), PANNs(), BEATs()]; "
        "assert not {'torch', 'panns_infer', 'beats_audioset_infer', 'efficientat_infer'} & set(sys.modules)"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


@pytest.mark.parametrize("name", sorted(factories()))
def test_capability_and_identity(name):
    model = factories()[name]()
    assert isinstance(model, AudioClassifier) and not isinstance(model, AudioEncoder)
    identity = model._identity()
    assert identity["package"]["revision"] == model.revision and len(model.revision) == 40
    assert identity["checkpoint_sha256"] == model._checkpoint_sha256
    assert identity["package"]["distribution"] in identity["dependencies"]
    with pytest.raises(ValueError, match="variant"):
        EfficientAT("mn20")


def test_native_label_columns():
    names, mids = audioset_labels()
    for name in ("mn04", "mn10", "panns"):
        assert factories()[name]()._label_columns() == (names, mids)
    labels, ids = BEATs()._label_columns()
    assert set(ids) == set(mids) and sum(a != b for a, b in zip(ids, mids)) == 527
    assert dict(zip(ids, labels)) == dict(zip(mids, names))
    assert tuple(ids) == _beats_label_ids()


@pytest.mark.parametrize("name", sorted(factories()))
def test_windows_are_padded_to_context_and_batch_independent(name):
    model = factories()[name]()
    session = fake(model)
    rate = model.sample_rate
    clips = [np.full(3, 0.2, np.float32), np.full(round(12.5 * rate), 0.1, np.float32)]
    batched = model.classify_audio(clips, rate, batch_size=8)
    assert {n for n, _ in session.inputs} == {10 * rate}
    assert {r for _, r in session.inputs} == {rate}
    assert batched["windows"][0]["end_s"] == 3 / rate
    assert batched["windows"][-1]["end_s"] == 12.5
    assert (
        batched["method"]["padding"] == "zero_to_10s" and batched["method"]["calibrated"] is False
    )
    single = np.concatenate([model.classify_audio(c, rate)["scores"] for c in clips])
    np.testing.assert_allclose(batched["scores"], single, atol=1e-7)
    assert batched["label_ids"] == list(model._native_label_ids())
    model.unload()
    assert session.closed and not model.is_loaded


def test_label_order_mismatch_is_rejected():
    model = BEATs()
    session = fake(model)
    session.mids = list(audioset_labels()[1])  # CSV order instead of the checkpoint's.
    with pytest.raises(ValueError, match="unexpected order"):
        model.classify_audio(np.ones(16000, np.float32), 16000)


def test_unexpected_checkpoint_is_rejected_and_closed():
    model = PANNs()
    session = fake(model)
    session.sha = "0" * 64
    with pytest.raises(ValueError, match="unexpected checkpoint"):
        model.load()
    assert session.closed and not model.is_loaded


@pytest.mark.parametrize("name", sorted(factories()))
def test_download_uses_package_resolver_with_model_dir_and_offline(name, tmp_path):
    model = factories()[name](model_dir=tmp_path, local_files_only=True)
    calls = []
    model._store = lambda: SimpleNamespace(resolve=lambda: calls.append(True))
    assert model.download() is model and calls == [True] and not model.is_loaded
    options = model._session_options()
    assert options == {"device": "cpu", "cache_dir": tmp_path, "offline": True}


def test_cached_scores_reload_without_a_session(tmp_path):
    first = BEATs(cache_dir=tmp_path)
    fake(first)
    x = np.linspace(-0.5, 0.5, 16000, dtype=np.float32)
    original = first.classify_audio(x, 16000)
    second = BEATs(cache_dir=tmp_path, local_files_only=True)
    second._session = lambda: pytest.fail("cache hit must not create a session")
    again = second.classify_audio(x, 16000)
    np.testing.assert_array_equal(again["scores"], original["scores"])
    assert again["label_ids"] == original["label_ids"] and not second.is_loaded
