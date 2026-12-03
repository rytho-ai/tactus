"""Sparse query editing preserves the base space and exposes reconstruction effects."""

import os
import subprocess
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from tactus.listen.models import MuQMuLan, SparseSteering
from tactus.listen.models._sparse import _verify


def reference():
    x = np.zeros((2, 512), np.float32)
    x[:, 0] = 1
    return {"embeddings": x, "space": MuQMuLan().space}


def test_sparse_import_and_constructor_are_lazy():
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
from tactus.listen.models import SparseSteering, AudioEncoder, AudioLocalizer
model = SparseSteering()
assert not model.is_loaded
assert not isinstance(model, AudioEncoder)
assert not isinstance(model, AudioLocalizer)
assert all(name not in sys.modules for name in ('torch', 'muq', 'steerable_retrieval'))
""",
        ],
        check=True,
    )


@pytest.mark.parametrize(
    "options",
    [
        {"method": "unknown"},
        {"steps": 0},
        {"steps": True},
        {"concept_cache_size": 0},
        {"seed": -1},
        {"seed": True},
        {"encoder": SimpleNamespace(space="another checkpoint")},
    ],
)
def test_bad_configuration_fails_before_loading(options):
    with pytest.raises(ValueError):
        SparseSteering(**options)


@pytest.mark.parametrize(
    "change,concept,amount",
    [
        ({"space": "clap"}, "piano", 1),
        ({"embeddings": np.ones((1, 512))}, "piano", 1),
        ({"embeddings": np.zeros((1, 1024))}, "piano", 1),
        ({"embeddings": np.full((1, 512), np.nan)}, "piano", 1),
        ({"embeddings": np.zeros((0, 512))}, "piano", 1),
        ({}, "", 1),
        ({}, "piano", np.inf),
        ({}, "piano", True),
    ],
)
def test_bad_query_fails_before_loading(change, concept, amount):
    s = SparseSteering()
    with pytest.raises((ValueError, TypeError)):
        s.steer({**reference(), **change}, concept, amount)
    assert not s.is_loaded


def test_corrupt_asset_is_rejected():
    with pytest.raises(ValueError, match="SHA-256"):
        _verify(b"corrupt", "0" * 64, "checkpoint")


def test_zero_is_explicit_reconstruction_and_reference_is_not_mutated(monkeypatch):
    torch = pytest.importorskip("torch")
    s = SparseSteering()
    calls = []

    def steer(x, alpha):
        calls.append(alpha)
        x[:, 0] = 0
        x[:, 1] = 1
        return x

    slider = SimpleNamespace(
        steer=steer,
        support=torch.tensor([3]),
        inversion=SimpleNamespace(
            final_text_cosine=0.4,
            final_mahalanobis_distance=2.0,
        ),
    )
    monkeypatch.setattr(s, "_slider", lambda concept: slider)
    monkeypatch.setattr("tactus.listen.models._sparse.version", lambda name: "test")
    source = reference()
    result = s.steer(source, "piano", 0)
    assert calls == [0, 0]
    assert result["space"] == source["space"]
    np.testing.assert_array_equal(result["embeddings"], result["reconstruction_embeddings"])
    assert source["embeddings"][0, 0] == 1
    assert result["embeddings"][0, 1] == 1
    assert result["method"]["zero_amount"] == "sae_reconstruction"


def test_shared_encoder_is_not_unloaded():
    encoder = SimpleNamespace(space=MuQMuLan().space, unload=lambda: pytest.fail("shared encoder"))
    s = SparseSteering(encoder=encoder)
    s._sliders["concept"] = object()
    s.unload()
    assert not s._sliders
    assert not s.is_loaded


@pytest.mark.skipif(os.getenv("TACTUS_SPARSE") != "1", reason="opt-in pinned SAE/MuQ weights")
def test_real_sparse_matches_native_slider_and_is_repeatable():
    import torch
    from steerable_retrieval.steer.loading import SteerableSAE
    from steerable_retrieval.steer.slider import Slider

    torch.set_num_threads(4)
    encoder = MuQMuLan(local_files_only=True)
    s = SparseSteering(encoder=encoder, local_files_only=True, concept_cache_size=1)
    tone = (0.1 * np.sin(2 * np.pi * 220 * np.arange(240_000) / 24_000)).astype(np.float32)
    source = encoder.embed_audio(tone, 24_000)
    # Direct native projection on the same complete 10-second window.
    with torch.inference_mode():
        native_audio = encoder._model.mulan.get_audio_latents(torch.from_numpy(tone[None])).numpy()
    native_audio /= np.linalg.norm(native_audio, axis=-1, keepdims=True)
    np.testing.assert_allclose(source["embeddings"], native_audio, atol=1e-6)
    positive = s.steer(source, "piano", 1)
    assert s.is_loaded
    assert float(s._model.sae_encoder.running_threshold) > 0
    text = encoder.embed_text(["piano"])
    with torch.inference_mode():
        native_text = encoder._model.mulan.get_text_latents(raw_texts=["piano"]).numpy()
    np.testing.assert_allclose(text["embeddings"], native_text, atol=1e-6)
    assert "hydra" not in sys.modules and "pytorch_lightning" not in sys.modules
    model = SteerableSAE(
        s._model.sae_encoder,
        s._model.sae_decoder,
        lambda texts: torch.from_numpy(text["embeddings"].copy()),
    ).eval()
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(0)
        native = Slider("piano", model=model, method="fista", device="cpu", num_steps=250)
    for amount in (1, 0, -1):
        result = s.steer(source, "piano", amount)
        with torch.inference_mode():
            expected = native.steer(source["embeddings"].copy(), alpha=amount).numpy()
        np.testing.assert_allclose(result["embeddings"], expected, atol=1e-6)
        assert np.isfinite(result["embeddings"]).all()
    assert positive["support"]
    assert not np.allclose(positive["embeddings"], source["embeddings"])
    # Force eviction and recompute; preserve the caller RNG during the solver.
    s.steer(source, "guitar", 1)
    assert list(s._sliders) == ["guitar"]
    rng = torch.random.get_rng_state().clone()
    repeated = s.steer(source, "piano", 1)
    assert torch.equal(torch.random.get_rng_state(), rng)
    np.testing.assert_array_equal(positive["embeddings"], repeated["embeddings"])
    assert list(s._sliders) == ["piano"]
    adam = SparseSteering(encoder=encoder, method="adam", steps=5, local_files_only=True)
    adam_result = adam.steer(source, "piano", -0.5)
    native_adam = Slider("piano", model=model, method="adam", device="cpu", num_steps=5)
    with torch.inference_mode():
        expected_adam = native_adam.steer(source["embeddings"].copy(), alpha=-0.5).numpy()
    np.testing.assert_allclose(adam_result["embeddings"], expected_adam, atol=1e-6)
    assert adam_result["method"]["solver"] == "adam"
    assert all(p.grad is None for p in adam._model.parameters())
    adam.unload()
    s.unload()
    assert encoder.is_loaded
    assert not s.is_loaded
    encoder.unload()


@pytest.mark.parametrize("corruption", ["missing", "unexpected", "bias", "none"])
def test_strict_state_loading_restores_threshold_and_rejects_incomplete_weights(corruption):
    torch = pytest.importorskip("torch")
    from tactus.listen.models._sparse import _restore_sae

    enc = torch.nn.Module()
    enc.b_dec = torch.nn.Parameter(torch.zeros(2))
    enc.register_buffer("running_threshold", None)
    dec = torch.nn.Module()
    dec.weight = torch.nn.Parameter(torch.ones(2, 2))
    state = {
        "sae_encoder.b_dec": torch.zeros(2),
        "sae_encoder.running_threshold": torch.tensor(0.029),
        "sae_decoder.b_dec": torch.zeros(2),
        "sae_decoder.weight": torch.ones(2, 2),
    }
    if corruption == "missing":
        del state["sae_encoder.running_threshold"]
    elif corruption == "unexpected":
        state["sae_encoder.extra"] = torch.tensor(0.0)
    elif corruption == "bias":
        state["sae_decoder.b_dec"] = torch.ones(2)
    if corruption == "none":
        _restore_sae(enc, dec, state, torch)
        assert float(enc.running_threshold) == pytest.approx(0.029)
        assert dec.b_dec is enc.b_dec
    else:
        with pytest.raises(ValueError):
            _restore_sae(enc, dec, state, torch)


def test_offline_assets_use_fixed_revision_and_reject_missing_files(tmp_path, monkeypatch):
    hf = pytest.importorskip("huggingface_hub")
    pytest.importorskip("steerable_retrieval")
    from tactus.listen.models import SPARSE_MODEL, SPARSE_REVISION

    def missing(repo, filename, **kwargs):
        assert repo == SPARSE_MODEL
        assert filename == "L0-10/config.yaml"
        assert kwargs == {
            "revision": SPARSE_REVISION,
            "cache_dir": tmp_path,
            "local_files_only": True,
        }
        raise FileNotFoundError("offline cache miss")

    monkeypatch.setattr(hf, "hf_hub_download", missing)
    with pytest.raises(FileNotFoundError, match="offline cache miss"):
        SparseSteering(model_dir=tmp_path, local_files_only=True).load()


def test_owned_encoder_is_unloaded_and_lifecycle_is_chainable(monkeypatch):
    s = SparseSteering()
    calls = []
    monkeypatch.setattr(s, "_assets", dict)
    monkeypatch.setattr(s.encoder, "download", lambda: calls.append("download"))
    monkeypatch.setattr(s.encoder, "unload", lambda: calls.append("unload"))
    assert s.download() is s
    assert s.unload() is s
    assert calls == ["download", "unload"]
