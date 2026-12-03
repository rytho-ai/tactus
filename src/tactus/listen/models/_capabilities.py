"""_capabilities.py — the capability interfaces callers compose against.

Structural `typing.Protocol`s: any object with the method works, no registration or
base class. A model may satisfy several (CLAP: AudioEncoder + AudioTextEncoder). Each
method returns a plain dict whose keys are the contract documented below.

Reads: typing · numpy
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

import numpy as np


@runtime_checkable
class AudioEncoder(Protocol):
    """Audio embeddings for audio-to-audio comparison, retrieval and clustering.

    ``embed_audio`` returns ``embeddings`` (inputs, dimensions) float32 unit rows,
    ``space``, ``input_count``, ``inputs``, ``model`` and ``method``. Native slicing,
    duration-weighted aggregation and normalization are handled by the encoder.
    Compare rows only within one ``space``. Concrete Tactus encoders additionally
    expose ``embed_windows`` for advanced temporal inspection.
    """

    def embed_audio(
        self,
        arrays: np.ndarray | Sequence[np.ndarray],
        sample_rate: int,
        *,
        batch_size: int = ...,
    ) -> dict: ...


@runtime_checkable
class AudioTextEncoder(AudioEncoder, Protocol):
    """An AudioEncoder whose ``embed_text`` rows share the audio ``space``.

    ``embed_text`` returns ``embeddings`` (texts, dimensions), ``texts`` (literal,
    no prompt templates), ``space``, ``model`` and ``method``.
    """

    def embed_text(self, texts: str | Sequence[str], *, batch_size: int = ...) -> dict: ...


@runtime_checkable
class AudioClassifier(Protocol):
    """Scores over a model's fixed label set.

    ``classify_audio`` returns ``scores`` (windows, labels) float32 independent
    sigmoid values in native column order, ``labels``, ``label_ids`` (AudioSet MIDs;
    join across classifiers by these), ``windows``, ``input_count``, ``inputs``,
    ``model`` and ``method`` (``score``, ``calibrated=False``, ``padding``, ...).
    Scores are uncalibrated observations, not probabilities or confidence.
    """

    def classify_audio(
        self,
        arrays: np.ndarray | Sequence[np.ndarray],
        sample_rate: int,
        *,
        window_s: float = ...,
        hop_s: float | None = ...,
        batch_size: int = ...,
    ) -> dict: ...


@runtime_checkable
class ConditionedAudioEncoder(AudioEncoder, Protocol):
    """Audio-plus-prompt queries compared with plain audio in the same space.

    Returns the AudioEncoder keys plus literal ``prompts``, one per input. A
    string broadcasts; a sequence pairs one prompt with each input. Native
    windows are pooled by real duration. There is no implicit Cartesian product.
    """

    def embed_conditioned(
        self, arrays, sample_rate: int, prompts, *, batch_size: int = ...
    ) -> dict: ...


@runtime_checkable
class AudioLocalizer(Protocol):
    """Locate literal descriptions on one input's time axis, without global vectors.

    Returns ``frames``, ``events``, ``phrases``, ``duration``, ``window_starts``,
    checkpoint/time/score semantics, ``input``, ``model`` and ``method``.
    WSTAG also preserves native ``windows`` and ``analyzed_until`` coverage; its
    ``window_starts`` convenience list is read from those windows. Events
    require an explicit threshold; bounds are nominal bins, not exact onsets.
    """

    def localize_audio(
        self, audio: np.ndarray, sample_rate: int, phrases, *, threshold=None
    ) -> dict: ...


def require_same_space(*results: dict) -> str:
    """Return the shared embedding ``space`` of results, or raise ValueError.

    Equal dimensions do not imply a shared space: vectors from different checkpoints,
    revisions or model families must never be compared directly.
    """
    spaces = {r.get("space") for r in results}
    if not results or None in spaces:
        raise ValueError("every result must carry an embedding 'space'")
    if len(spaces) != 1:
        raise ValueError(f"embeddings come from different spaces: {sorted(spaces)}")
    return spaces.pop()
