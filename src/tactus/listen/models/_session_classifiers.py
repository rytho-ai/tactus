"""_session_classifiers.py — AudioClassifiers backed by openmirlab inference packages.

EfficientAT (mn04/mn10), PANNs Cnn14 and BEATs come from installed packages
(``efficientat-infer``, ``panns-infer``, ``beats-audioset-infer``) pinned to Git
commits in the ``models`` extra; no upstream code lives in Tactus. Each package owns
its checkpoint download, SHA-256 verification and model math. This module adds the
shared Tactus contract: complete windows, a fixed 10 s zero-padded context per window
(so batches cannot change results), cached scores and native label order checked
against the MIDs every inference returns.

Reads: _core (_Classifier, _Encoder) · _labels · package sessions and CheckpointStores
"""

from __future__ import annotations

import importlib
import json
from functools import cache
from importlib.resources import files

import numpy as np

from ._core import _Classifier, _Encoder
from ._labels import audioset_labels, names_for_mids

EFFICIENTAT_PACKAGE_REVISION = "f558bdee06774e3535e6ef01578646c22faf3d60"
PANNS_PACKAGE_REVISION = "733ca7cfbf36136ce016e9f97f9df92e43988b91"
BEATS_PACKAGE_REVISION = "4c7a9093425c22c1e50d3cb96f9a1dc0a89f49cd"
EFFICIENTAT_CHECKPOINTS = {
    "mn04": "899a8c6217063f6941793102a2780b3dd788ab11fce468d9cf5f0577c453321c",
    "mn10": "0bd7dc2443af498c289a2e739f02ebb515d6aa3fd3ab9db539c86123ae368a4e",
}
PANNS_CHECKPOINT = "0dc499e40e9761ef5ea061ffc77697697f277f6a960894903df3ada000e34b31"
BEATS_CHECKPOINT = "e5815275a04b6885e7b8af63d120b29bffae2cd2225cf4915e1ec6d819d3022c"


@cache
def _beats_label_ids():
    """BEATs' checkpoint label_dict order (differs from the AudioSet CSV everywhere)."""
    return tuple(json.loads(files(__package__).joinpath("beats_label_ids.json").read_text()))


class _SessionClassifier(_Classifier):
    """One package session per instance, CPU only, fixed 10 s zero-padded context."""

    maximum_s = 10.0
    padding = "zero_to_10s"
    _distribution: str
    _checkpoint_sha256: str

    def __init__(self, model_id, revision, *, cache_dir, local_files_only, model_dir):
        super().__init__(model_id, revision, cache_dir, local_files_only, model_dir)
        self._dependency_names = (*_Encoder._dependency_names, self._distribution)

    def _module(self):
        raise NotImplementedError

    def _store(self):
        raise NotImplementedError

    def _session(self):
        raise NotImplementedError

    def _native_label_ids(self):
        return audioset_labels()[1]

    def _label_columns(self):
        return audioset_labels()

    def _identity(self):
        return {
            **super()._identity(),
            "package": {"distribution": self._distribution, "revision": self.revision},
            "checkpoint_sha256": self._checkpoint_sha256,
        }

    def _session_options(self):
        return {
            "device": "cpu",
            "cache_dir": self.model_dir,
            "offline": self.local_files_only,
        }

    def download(self):
        """Fetch and verify the package's pinned checkpoint files without a model."""
        self._store().resolve()
        return self

    def load(self):
        """Create and load the package session once; the checkpoint hash must match."""
        if self._model is None:
            session = self._session().load()
            info = session.loaded_checkpoint_info()
            if self._checkpoint_sha256 not in json.dumps(info, default=str):
                session.close()
                raise ValueError(f"{self.model_id} loaded an unexpected checkpoint: {info}")
            self._model = session
        return self

    def unload(self):
        """Close the package session; disk caches remain for a later load."""
        if self._model is not None:
            self._model.close()
        return super().unload()

    def _infer(self, window):
        raise NotImplementedError

    def _encode_audio(self, arrays, padding):
        self.load()
        context = round(self.maximum_s * self.sample_rate)
        expected = list(self._native_label_ids())
        rows = []
        for array in arrays:
            result = self._infer(np.pad(array, (0, context - len(array))))
            if list(getattr(result, "mids", None) or result.label_ids) != expected:
                raise ValueError(f"{self.model_id} returned labels in an unexpected order")
            rows.append(np.asarray(result.scores, dtype=np.float32))
        return np.stack(rows)


def _require(module):
    try:
        return importlib.import_module(module)
    except ImportError as e:
        raise ImportError('Install model dependencies with uv add "tactus[models]"') from e


class EfficientAT(_SessionClassifier):
    """EfficientAT MobileNet AudioSet scores: ``"mn04"`` (~4 MB, fastest) or ``"mn10"``.

    Official author release weights (license not separately stated), 32 kHz. Native
    short inputs saturate mn10, so every window is zero-padded to 10 s.
    """

    sample_rate = 32_000
    _distribution = "efficientat-infer"

    def __init__(self, variant, *, cache_dir=None, local_files_only=False, model_dir=None):
        if variant not in EFFICIENTAT_CHECKPOINTS:
            raise ValueError(f"variant must be one of {sorted(EFFICIENTAT_CHECKPOINTS)}")
        self.variant = variant
        self._checkpoint_sha256 = EFFICIENTAT_CHECKPOINTS[variant]
        super().__init__(
            f"openmirlab/efficientat-infer:{variant}",
            EFFICIENTAT_PACKAGE_REVISION,
            cache_dir=cache_dir,
            local_files_only=local_files_only,
            model_dir=model_dir,
        )

    def _store(self):
        module = _require("efficientat_infer.checkpoints")
        return module.CheckpointStore(
            self.variant, cache_dir=self.model_dir, offline=self.local_files_only
        )

    def _session(self):
        return _require("efficientat_infer").EfficientATSession(
            self.variant, **self._session_options()
        )

    def _infer(self, window):
        return self._model.infer(window, sample_rate=self.sample_rate)


class PANNs(_SessionClassifier):
    """PANNs Cnn14 AudioSet scores from the official Zenodo weights (CC BY 4.0), 32 kHz.

    The package's 2048-D embedding is not exposed: its retrieval quality is unevaluated.
    """

    sample_rate = 32_000
    _distribution = "panns-infer"
    _checkpoint_sha256 = PANNS_CHECKPOINT

    def __init__(self, *, cache_dir=None, local_files_only=False, model_dir=None):
        super().__init__(
            "openmirlab/panns-infer:cnn14",
            PANNS_PACKAGE_REVISION,
            cache_dir=cache_dir,
            local_files_only=local_files_only,
            model_dir=model_dir,
        )

    def _store(self):
        module = _require("panns_infer.checkpoints")
        return module.CheckpointStore(cache_dir=self.model_dir, offline=self.local_files_only)

    def _session(self):
        return _require("panns_infer").PANNsSession(**self._session_options())

    def _infer(self, window):
        return self._model.infer(window, sample_rate=self.sample_rate)


class BEATs(_SessionClassifier):
    """BEATs iter3+ AS2M fine-tuned AudioSet scores, 16 kHz.

    Columns follow the checkpoint's label order, not the AudioSet CSV; ``label_ids``
    carries the MIDs. Weights come from a third-party mirror whose identity cannot be
    verified against Microsoft's file; checkpoint licensing is unspecified.
    """

    sample_rate = 16_000
    _distribution = "beats-audioset-infer"
    _checkpoint_sha256 = BEATS_CHECKPOINT

    def __init__(self, *, cache_dir=None, local_files_only=False, model_dir=None):
        super().__init__(
            "openmirlab/beats-audioset-infer:as2m-cpt2",
            BEATS_PACKAGE_REVISION,
            cache_dir=cache_dir,
            local_files_only=local_files_only,
            model_dir=model_dir,
        )

    def _native_label_ids(self):
        return _beats_label_ids()

    def _label_columns(self):
        ids = _beats_label_ids()
        return names_for_mids(ids), ids

    def _store(self):
        module = _require("beats_audioset_infer.checkpoints")
        return module.CheckpointStore(cache_dir=self.model_dir, offline=self.local_files_only)

    def _session(self):
        return _require("beats_audioset_infer").BEATsAudioSetSession(**self._session_options())

    def _infer(self, window):
        return self._model.infer(window, sample_rate=self.sample_rate)
