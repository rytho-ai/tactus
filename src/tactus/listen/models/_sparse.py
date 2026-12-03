"""Pinned author SAE/Slider over MuQ-MuLan vectors; no copied model or solver code.

Reads: _core · _mulan · numpy · lazy steerable_retrieval/Torch
"""

from __future__ import annotations

import hashlib
import math
from collections import OrderedDict
from importlib.metadata import version
from importlib.resources import files
from numbers import Real
from pathlib import Path

import numpy as np

from ._core import _positive_int, _unit
from ._mulan import MuQMuLan

SPARSE_PACKAGE_REVISION = "25a6c8c307764bd96a90af1ec6a1239b103db856"
SPARSE_MODEL = "Pliploop/steerable-retrieval-sae"
SPARSE_REVISION = "dfe383771afae992ee4e1f5a5fe2a1cf285136ef"
_ASSETS = {
    "L0-10/config.yaml": "9a8718bb4e2f12dc7eb07d186c704c641c0ad23bc396f8aba5b9d929ad0c32fa",
    "L0-10/last.ckpt": "fa1c550be2a87b8e95bfb33fdd14be0d6454ee7db11c2afbf0265f4395e44696",
}
_PRIOR_SHA256 = "b37230f32cbe75f380d91a7d1226a2ec59ff87bde0a8c68c9a7c3787813adb11"


def _verify(data, expected, name):
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Sparse asset SHA-256 mismatch: {name}")


def _load_sae(paths):
    import torch
    from steerable_retrieval.models.sae.decoders import SAEDecoder
    from steerable_retrieval.models.sae.encoders import BatchTopKSAEEncoder
    from steerable_retrieval.steer.loading import SteerableSAE

    # Only this hash-verified author checkpoint is unpickled: its training metadata
    # contains OmegaConf objects. Never accept an arbitrary local checkpoint here.
    blob = Path(paths["L0-10/last.ckpt"]).read_bytes()
    _verify(blob, _ASSETS["L0-10/last.ckpt"], "L0-10/last.ckpt")
    import io

    state = torch.load(io.BytesIO(blob), map_location="cpu", weights_only=False)["state_dict"]
    with torch.random.fork_rng(devices=[]):
        enc = BatchTopKSAEEncoder(
            act_size=512,
            dict_size=4096,
            top_k=10,
            threshold_momentum=0.9,
            input_unit_norm=True,
            device="cpu",
        )
        dec = SAEDecoder(
            act_size=512,
            dict_size=4096,
            input_unit_norm=True,
            output_unit_norm=True,
            device="cpu",
        )
    _restore_sae(enc, dec, state, torch)
    return SteerableSAE(enc, dec, None).to("cpu", dtype=torch.float32).eval().requires_grad_(False)


def _restore_sae(enc, dec, state, torch):
    dec.b_dec = enc.b_dec
    # None buffers are otherwise silently ignored by the upstream loader.
    enc.running_threshold = torch.empty((), dtype=torch.float32)
    expected = {f"sae_encoder.{k}" for k in enc.state_dict()} | {
        f"sae_decoder.{k}" for k in dec.state_dict()
    }
    if set(state) != expected:
        raise ValueError("Sparse checkpoint must contain the complete encoder/decoder state")
    if not torch.equal(state["sae_encoder.b_dec"], state["sae_decoder.b_dec"]):
        raise ValueError("Sparse checkpoint has conflicting shared decoder biases")
    enc.load_state_dict(
        {
            k.removeprefix("sae_encoder."): v
            for k, v in state.items()
            if k.startswith("sae_encoder.")
        },
        strict=True,
    )
    dec.load_state_dict(
        {
            k.removeprefix("sae_decoder."): v
            for k, v in state.items()
            if k.startswith("sae_decoder.")
        },
        strict=True,
    )


class SparseSteering:
    """Edit a MuQ-MuLan query toward/away from a concept, using the native Slider.

    Install tactus[muq]. CPU/FP32, L0-10 SAE, fixed Music4All prior. Positive amount
    amplifies and negative suppresses; zero returns SAE reconstruction, not the source.
    Candidate vectors stay plain MuQ-MuLan. Instances are used serially; up to
    ``concept_cache_size`` native sliders are retained until unload/eviction.
    A supplied encoder is shared and is never unloaded by this object.
    """

    def __init__(
        self,
        *,
        encoder=None,
        cache_dir=None,
        model_dir=None,
        local_files_only=False,
        method="fista",
        steps=250,
        seed=0,
        concept_cache_size=16,
    ):
        if method not in ("fista", "adam"):
            raise ValueError("method must be fista or adam")
        self.steps = _positive_int(steps, "steps")
        self.concept_cache_size = _positive_int(concept_cache_size, "concept_cache_size")
        if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed < 2**63:
            raise ValueError("seed must be an integer in [0, 2**63)")
        self.seed, self.method = seed, method
        self._owns_encoder = encoder is None
        self.encoder = (
            encoder
            if encoder is not None
            else MuQMuLan(
                cache_dir=cache_dir, model_dir=model_dir, local_files_only=local_files_only
            )
        )
        if self.encoder.space != MuQMuLan().space:
            raise ValueError("Sparse requires the pinned MuQ-MuLan embedding space")
        self.model_dir, self.local_files_only = model_dir, local_files_only
        self._model = None
        self._sliders = OrderedDict()

    @property
    def is_loaded(self):
        return self._model is not None

    @property
    def space(self):
        return self.encoder.space

    def _assets(self):
        try:
            import steerable_retrieval  # noqa: F401
            from huggingface_hub import hf_hub_download
        except ImportError as exc:
            raise ImportError('SparseSteering requires uv add "tactus[muq]"') from exc
        paths = {}
        for filename, sha in _ASSETS.items():
            path = hf_hub_download(
                SPARSE_MODEL,
                filename,
                revision=SPARSE_REVISION,
                cache_dir=self.model_dir,
                local_files_only=self.local_files_only,
            )
            _verify(Path(path).read_bytes(), sha, filename)
            paths[filename] = path
        prior = files("steerable_retrieval.assets").joinpath("muq_mulan_music4all_prior.npz")
        _verify(prior.read_bytes(), _PRIOR_SHA256, "packaged Music4All prior")
        return paths

    def download(self):
        """Fetch verified SAE assets and pinned MuQ-MuLan assets, without loading Torch."""
        self._assets()
        self.encoder.download()
        return self

    def load(self):
        """Load only the small SAE; MuQ-MuLan remains lazy until text/audio is needed."""
        if not self.is_loaded:
            self._model = _load_sae(self._assets())
        return self

    def unload(self):
        self._sliders.clear()
        self._model = None
        if self._owns_encoder:
            self.encoder.unload()
        return self

    def _slider(self, concept):
        if concept in self._sliders:
            self._sliders.move_to_end(concept)
            return self._sliders[concept]
        self.load()
        import torch
        from steerable_retrieval.steer.loading import SteerableSAE
        from steerable_retrieval.steer.slider import Slider

        # Resolve lazy text initialization before seeding the randomized solver.
        text = self.encoder.embed_text([concept])
        if text["space"] != self.space:
            raise ValueError("concept text is in a different embedding space")
        tensor = torch.from_numpy(_unit(text["embeddings"]).copy())
        if tensor.shape != (1, 512):
            raise ValueError("Sparse concept text must have shape (1, 512)")
        model = SteerableSAE(
            self._model.sae_encoder, self._model.sae_decoder, lambda texts: tensor
        ).eval()
        with torch.random.fork_rng(devices=[]):
            torch.random.default_generator.manual_seed(self.seed)
            slider = Slider(
                concept, model=model, method=self.method, device="cpu", num_steps=self.steps
            )
        self._sliders[concept] = slider
        if len(self._sliders) > self.concept_cache_size:
            self._sliders.popitem(last=False)
        return slider

    def steer(self, reference: dict, concept: str, amount: float = 1.0):
        """Return edited query rows plus source and zero-alpha reconstruction evidence."""
        if reference.get("space") != self.space:
            raise ValueError("reference must use the pinned MuQ-MuLan embedding space")
        vectors = np.asarray(reference.get("embeddings"), dtype=np.float32)
        if vectors.ndim != 2 or vectors.shape[1] != 512 or not len(vectors):
            raise ValueError("reference embeddings must have shape (N, 512)")
        if not np.all(np.isfinite(vectors)) or not np.allclose(
            np.linalg.norm(vectors, axis=1), 1, atol=1e-5
        ):
            raise ValueError("reference embeddings must be finite unit vectors")
        if not isinstance(concept, str) or not concept.strip():
            raise ValueError("concept must be a nonempty string")
        if isinstance(amount, bool) or not isinstance(amount, Real):
            raise TypeError("amount must be a finite number")
        amount = float(amount)
        if not math.isfinite(amount):
            raise ValueError("amount must be a finite number")
        slider = self._slider(concept)
        import torch

        with torch.inference_mode():
            source = torch.from_numpy(vectors.copy())
            edited = _unit(slider.steer(source, alpha=amount).cpu().numpy())
            reconstructed = _unit(slider.steer(source, alpha=0).cpu().numpy())
        return {
            "embeddings": edited,
            "space": self.space,
            "source": reference,
            "reconstruction_embeddings": reconstructed,
            "concept": concept,
            "amount": amount,
            "support": slider.support.cpu().tolist(),
            "inversion": {
                "text_cosine": slider.inversion.final_text_cosine,
                "mahalanobis_distance": slider.inversion.final_mahalanobis_distance,
            },
            "model": {
                "model_id": SPARSE_MODEL,
                "revision": SPARSE_REVISION,
                "variant": "L0-10",
                "asset_sha256": dict(_ASSETS),
                "package_revision": SPARSE_PACKAGE_REVISION,
                "prior_sha256": _PRIOR_SHA256,
                "dependencies": {
                    name: version(name)
                    for name in ("torch", "numpy", "steerable-retrieval", "omegaconf")
                },
            },
            "method": {
                "adapter": "SparseSteering",
                "method_revision": 1,
                "solver": self.method,
                "steps": self.steps,
                "seed": self.seed,
                "prior": "muq_mulan_music4all",
                "device": "cpu",
                "dtype": "float32",
                "zero_amount": "sae_reconstruction",
                "candidate_space": "plain_muq_mulan",
                "norm_bundle": "norm",
                "support_limit": None,
                "activation_threshold": 1e-6,
                "calibrated": False,
            },
        }
