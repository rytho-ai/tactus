"""_core.py — shared window/batch/cache machinery behind every audio-model adapter.

Validates float audio, reduces channels, cuts complete windows with input-relative
spans, resamples, and runs batched inference through a per-item content cache whose
key includes model identity, method and dependency versions. Model adapters subclass
`_Encoder` and supply `_encode_audio` (and `load`).

Reads: numpy · scipy.signal (lazy) · importlib.metadata
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import tempfile
from collections.abc import Sequence
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import numpy as np

_METHOD_REVISION = 1


def _positive_int(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value < 1:
        raise ValueError(f"{name} must be a positive integer")
    return int(value)


def _unit(values):
    values = np.asarray(values, dtype=np.float32)
    norm = np.linalg.norm(values, axis=-1, keepdims=True)
    if not np.all(np.isfinite(values)) or not np.all(np.isfinite(norm)) or np.any(norm <= 0):
        raise ValueError("encoder returned non-finite or zero embeddings")
    return values / norm


def _clips(arrays):
    arrays = [arrays] if isinstance(arrays, np.ndarray) else list(arrays)
    if not arrays:
        raise ValueError("provide at least one audio array")
    clips = []
    for x in arrays:
        x = np.asarray(x)
        if x.ndim not in (1, 2) or not x.shape[0] or (x.ndim == 2 and not x.shape[1]):
            raise ValueError("audio must be nonempty (frames,) or (frames, channels)")
        if x.dtype.kind != "f" or not np.all(np.isfinite(x)):
            raise ValueError("audio must contain finite floating-point samples")
        x = x.astype(np.float32)
        if not np.all(np.isfinite(x)):
            raise ValueError("audio must be representable as float32")
        clips.append(x.mean(axis=1, dtype=np.float64).astype(np.float32) if x.ndim == 2 else x)
    return clips


def _windows(clips, sample_rate, window_s, hop_s, maximum):
    sample_rate = _positive_int(sample_rate, "sample_rate")
    hop_s = window_s if hop_s is None else hop_s
    if not (math.isfinite(window_s) and 0 < window_s <= maximum):
        raise ValueError(f"window_s must be finite and in (0, {maximum}]")
    if not (math.isfinite(hop_s) and 0 < hop_s <= window_s):
        raise ValueError("hop_s must be finite and in (0, window_s]")
    width, hop = round(window_s * sample_rate), round(hop_s * sample_rate)
    if width < 1 or hop < 1:
        raise ValueError("window_s and hop_s must span at least one input frame")
    spans, segments = [], []
    for i, x in enumerate(clips):
        start = 0
        while True:
            end = min(start + width, len(x))
            spans.append(
                {"input_index": i, "start_s": start / sample_rate, "end_s": end / sample_rate}
            )
            segments.append(x[start:end])
            if end == len(x):
                break
            start += hop
    return spans, segments


def _resample(x, source_rate, target_rate):
    if source_rate == target_rate:
        return x
    from scipy.signal import resample_poly

    divisor = math.gcd(source_rate, target_rate)
    return resample_poly(x, target_rate // divisor, source_rate // divisor).astype(np.float32)


class _Encoder:
    # Package versions recorded in model identity (and therefore in cache keys).
    _dependency_names = ("torch", "torchaudio", "transformers", "numpy", "scipy", "tokenizers")

    def __init__(self, model_id, revision, cache_dir, local_files_only, model_dir=None):
        if not re.fullmatch(r"[0-9a-f]{40}", revision):
            raise ValueError("revision must be a full immutable Hub commit SHA")
        self.model_id, self.revision = model_id, revision
        self.cache_dir = Path(cache_dir) if cache_dir is not None else None
        self.local_files_only = local_files_only
        self.model_dir = Path(model_dir) if model_dir is not None else None
        self._model = self._processor = self._torch = None

    @property
    def is_loaded(self):
        """Whether this instance currently holds an in-memory model."""
        return self._model is not None

    def _download_specs(self):
        return [(self.model_id, self.revision, self._model_files)]

    def download(self):
        """Fetch pinned required files into the Hub cache without constructing a model.

        model_dir selects that cache; cache_dir holds derived features separately.
        Existing files are reused. local_files_only=True checks every required file
        locally and fails if any is absent. Returns this instance for chaining.
        """
        from huggingface_hub import hf_hub_download

        for repo, revision, filenames in self._download_specs():
            for filename in filenames:
                hf_hub_download(
                    repo,
                    filename,
                    revision=revision,
                    cache_dir=self.model_dir,
                    local_files_only=self.local_files_only,
                )
        return self

    def unload(self):
        """Release this instance's model/processor references, retaining disk caches.

        A later load() or inference reloads them. References held by other code and
        the process's Torch allocator are outside this instance's ownership.
        """
        self._model = self._processor = self._torch = None
        return self

    def _identity(self):
        dependencies = {}
        for name in self._dependency_names:
            try:
                dependencies[name] = version(name)
            except PackageNotFoundError:
                dependencies[name] = None
        return {
            "model_id": self.model_id,
            "revision": self.revision,
            "adapter": type(self).__name__,
            "method_revision": _METHOD_REVISION,
            "device": "cpu",
            "dtype": "float32",
            "dependencies": dependencies,
        }

    def _imports(self):
        try:
            import torch
            import transformers
        except ImportError as e:
            raise ImportError('Install model dependencies with uv add "tactus[models]"') from e
        return torch, transformers

    def _cached(self, items, method, encode, batch_size):
        """Per-item content cache; grouping into calls/batches does not affect the key."""
        batch_size = _positive_int(batch_size, "batch_size")
        identity = self._identity()
        prefix = json.dumps({"model": identity, "method": method}, sort_keys=True).encode()
        rows, paths, missing = [None] * len(items), [], []
        for i, item in enumerate(items):
            content = item.encode() if isinstance(item, str) else np.asarray(item, "<f4").tobytes()
            key = hashlib.sha256(prefix + b"\0" + content).hexdigest()
            path = self.cache_dir / (key + ".npy") if self.cache_dir is not None else None
            paths.append(path)
            if path is not None and path.exists():
                try:
                    value = np.load(path, allow_pickle=False)
                    if value.ndim == 1 and value.size and np.isfinite(value).all():
                        valid = (
                            np.all((value >= 0) & (value <= 1))
                            if method["normalization"] == "sigmoid"
                            else np.isclose(np.linalg.norm(value), 1)
                        )
                        if valid:
                            rows[i] = value.astype(np.float32)
                except (ValueError, OSError):
                    pass  # A derived cache may be recomputed; never fabricate a model result.
            if rows[i] is None:
                missing.append(i)
        for offset in range(0, len(missing), batch_size):
            indices = missing[offset : offset + batch_size]
            values = np.asarray(encode([items[i] for i in indices]), np.float32)
            if values.ndim != 2 or values.shape[0] != len(indices) or not values.shape[1]:
                raise ValueError("encoder returned an invalid batch shape")
            if not np.all(np.isfinite(values)):
                raise ValueError("encoder returned non-finite values")
            for i, value in zip(indices, values):
                rows[i] = value
                if paths[i] is not None:
                    self.cache_dir.mkdir(parents=True, exist_ok=True)
                    fd, temporary = tempfile.mkstemp(dir=self.cache_dir, suffix=".npy")
                    try:
                        with os.fdopen(fd, "wb") as stream:
                            np.save(stream, value, allow_pickle=False)
                        os.replace(temporary, paths[i])
                    finally:
                        Path(temporary).unlink(missing_ok=True)
        return np.stack(rows), identity

    def _audio(
        self,
        arrays,
        sample_rate,
        window_s,
        hop_s,
        batch_size,
        padding,
        operation,
        *,
        method_extra=None,
        encode=None,
    ):
        clips = _clips(arrays)
        spans, segments = _windows(clips, sample_rate, window_s, hop_s, self.maximum_s)
        method = {
            "operation": operation,
            "sample_rate": int(sample_rate),
            "target_sample_rate": self.sample_rate,
            "mono": "channel_mean",
            "padding": padding,
            "normalization": "sigmoid" if operation == "classify" else "l2",
            **(method_extra or {}),
        }
        values, identity = self._cached(
            segments,
            method,
            lambda batch: (encode or self._encode_audio)(
                [_resample(x, sample_rate, self.sample_rate) for x in batch], padding
            ),
            batch_size,
        )
        return {
            "scores" if operation == "classify" else "embeddings": values,
            "windows": spans,
            "model": identity,
            "method": {
                **method,
                "window_s": window_s,
                "hop_s": window_s if hop_s is None else hop_s,
            },
            "input_count": len(clips),
            "inputs": [
                {
                    "frames": len(x),
                    "sample_rate": int(sample_rate),
                    "mono_float32_sha256": hashlib.sha256(
                        np.asarray(x, "<f4").tobytes()
                    ).hexdigest(),
                }
                for x in clips
            ],
        }


def _pool_inputs(result):
    """Pool complete window results by real source duration, retaining metadata."""
    rows = []
    for i in range(result["input_count"]):
        indices = [j for j, w in enumerate(result["windows"]) if w["input_index"] == i]
        weights = np.array(
            [result["windows"][j]["end_s"] - result["windows"][j]["start_s"] for j in indices],
            dtype=np.float64,
        )
        rows.append(np.average(result["embeddings"][indices], axis=0, weights=weights))
    return {
        **{k: v for k, v in result.items() if k not in ("embeddings", "windows")},
        "embeddings": _unit(rows),
        "method": {
            **result["method"],
            "granularity": "input",
            "aggregation": "duration_weighted_window_mean_then_l2",
        },
    }


class _InputEncoder(_Encoder):
    """One normalized vector per input, hiding native windows from ordinary callers.

    Concrete adapters expose ``embed_windows`` for advanced temporal inspection.
    Window inference/cache identities stay unchanged; pooling happens afterwards.
    """

    def embed_audio(
        self,
        arrays: np.ndarray | Sequence[np.ndarray],
        sample_rate: int,
        *,
        batch_size: int = 4,
    ) -> dict:
        """Return `{"embeddings": ndarray(inputs, dimensions), "space": str, ...}` in input order.

        Native windows cover the complete audio, including short tails. Each input's
        vectors are averaged by actual source duration and normalized. One array
        returns one row; window settings and observations live in embed_windows().
        A zero pooled direction raises ValueError instead of returning NaNs.
        """
        result = self.embed_windows(arrays, sample_rate, batch_size=batch_size)
        return _pool_inputs(result)


class _Classifier(_Encoder):
    """Shared AudioClassifier contract over one checkpoint's fixed label set.

    Subclasses set ``sample_rate``, ``maximum_s`` and ``padding`` and implement
    ``load``, ``_encode_audio`` (sigmoid scores in native column order) and
    ``_label_columns`` (display names and AudioSet MIDs in that same order, readable
    without loading weights so cached results can still be labelled).
    """

    padding: str  # How short windows reach the model context; reported in method.

    def _label_columns(self):
        raise NotImplementedError

    def classify_audio(
        self,
        arrays: np.ndarray | Sequence[np.ndarray],
        sample_rate: int,
        *,
        window_s: float = 10.0,
        hop_s: float | None = None,
        batch_size: int = 4,
    ) -> dict:
        """Return scores (windows, labels), labels, label_ids, windows and model/method.

        0 < hop <= window <= the model's maximum window. No reduction across windows.
        Each column is an independent sigmoid score in the checkpoint's native label
        order: scores need not sum to one and are not calibrated probabilities. Join
        columns across classifiers by ``label_ids`` (AudioSet MIDs), never by index.
        """
        result = self._audio(
            arrays, sample_rate, window_s, hop_s, batch_size, self.padding, "classify"
        )
        labels, label_ids = self._label_columns()
        if not (result["scores"].shape[1] == len(labels) == len(label_ids)):
            raise ValueError(f"{type(self).__name__} score columns do not match its labels")
        if len(set(label_ids)) != len(label_ids):
            raise ValueError(f"{type(self).__name__} label ids are not unique")
        result["labels"], result["label_ids"] = list(labels), list(label_ids)
        result["method"].update(
            {"score": "independent_sigmoid", "calibrated": False, "max_window_s": self.maximum_s}
        )
        return result
