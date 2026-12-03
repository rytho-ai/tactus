"""Editable compositions over model features; no model loading at import time.

These functions form an editable example API, not Tactus builtin analyses.
Copy into a work and change arguments, formulas, vocabulary and returned fields.
Arguments are typed by capability, so any AudioEncoder, AudioTextEncoder or
AudioClassifier works. Cosine is a similarity, not confidence or quality; classifier
scores are uncalibrated. Classifier pooling, vocabulary, reference selection and
interpretation are explicit author choices. Returned model results retain checkpoint
and method metadata.
"""

import numpy as np

from tactus.listen.analysis import level, spectral
from tactus.listen.models import (
    AudioClassifier,
    AudioEncoder,
    AudioTextEncoder,
    ConditionedAudioEncoder,
    require_same_space,
)


def rank_samples(
    clips: list[np.ndarray],
    sample_rate: int,
    descriptions: list[str],
    *,
    encoder: AudioTextEncoder,
    batch_size: int = 4,
) -> dict:
    """Map clips to features in batches, then rank each literal text query by cosine.

    Returns a (clips, descriptions) cosine matrix and (clips, descriptions) indices
    in descending order per description, plus the evidence used. Never a verdict.
    """
    audio = encoder.embed_audio(clips, sample_rate, batch_size=batch_size)
    text = encoder.embed_text(descriptions)
    require_same_space(audio, text)
    scores = audio["embeddings"] @ text["embeddings"].T
    return {
        "cosine": scores,
        "order": np.argsort(-scores, axis=0, kind="stable"),
        "audio": audio,
        "text": text,
        "pooling": audio["method"].get("aggregation", "encoder_defined"),
    }


def measurements(clip, sample_rate):
    """Example observations: RMS, spectral brightness, and envelope decay extent.

    decay_40db_s runs from the loudest 10 ms RMS block to the last block within
    40 dB of that peak. This is a threshold-based envelope extent, not RT60 or a
    perceptual tail judgment. Silence has no decay extent or brightness.
    """
    x = np.asarray(clip, dtype=np.float64)
    mono = x.mean(axis=1) if x.ndim == 2 else x
    block = max(1, round(sample_rate * 0.01))
    rms = np.array([np.sqrt(np.mean(mono[i : i + block] ** 2)) for i in range(0, len(mono), block)])
    peak = int(np.argmax(rms))
    if rms[peak] > 0:
        active = np.flatnonzero(rms >= rms[peak] * 0.01)
        decay = max(
            0.0, min(len(mono), (active[-1] + 1) * block) / sample_rate - peak * block / sample_rate
        )
    else:
        decay = None
    brightness = np.asarray(spectral.centroid(x, sample_rate)["centroid_hz"], dtype=float)
    finite = brightness[np.isfinite(brightness)]
    rms_dbfs = level.rms(x, sample_rate)["rms_dbfs"]
    return {
        "rms_dbfs": float(rms_dbfs) if np.isfinite(rms_dbfs) else None,
        "brightness_hz": float(np.median(finite)) if finite.size else None,
        "decay_40db_s": decay,
    }


def compare_references(
    candidate: np.ndarray,
    references: list[np.ndarray],
    sample_rate: int,
    *,
    encoder: AudioEncoder,
    batch_size: int = 4,
) -> dict:
    """Compare one candidate to supplied references, with independent measurements.

    Differences are candidate minus the median of the reference observations, in
    the field's units. They do not explain the encoder similarity or decide musical quality.
    """
    references = list(references)
    if not references:
        raise ValueError("provide at least one reference")
    clips = [candidate, *references]
    audio = encoder.embed_audio(clips, sample_rate, batch_size=batch_size)
    require_same_space(audio)
    vectors = audio["embeddings"]
    cosine = vectors[1:] @ vectors[0]
    observations = [measurements(x, sample_rate) for x in clips]
    differences = {}
    for field, value in observations[0].items():
        refs = [m[field] for m in observations[1:] if m[field] is not None]
        differences[field] = value - float(np.median(refs)) if value is not None and refs else None
    return {
        "cosine": cosine,
        "order": np.argsort(-cosine, kind="stable"),
        "observations": observations,
        "candidate_minus_reference_median": differences,
        "audio": audio,
        "pooling": audio["method"].get("aggregation", "encoder_defined"),
    }


def describe_sample(
    clip: np.ndarray,
    sample_rate: int,
    descriptions: list[str],
    *,
    encoder: AudioTextEncoder,
    classifier: AudioClassifier,
    top: int = 5,
    batch_size: int = 4,
) -> dict:
    """Return candidate descriptions, classifier labels and measurements side by side.

    Descriptions are caller-supplied choices, not generated captions. Class scores use
    max over windows here (explicit example policy); they remain uncalibrated.
    """
    if top < 1:
        raise ValueError("top must be positive")
    match = rank_samples([clip], sample_rate, descriptions, encoder=encoder, batch_size=batch_size)
    classes = classifier.classify_audio([clip], sample_rate, batch_size=batch_size)
    scores = pool_scores(classes)[0]
    order = np.argsort(-scores, kind="stable")[:top]
    terms = match["text"]["texts"]
    return {
        "matches": [
            {"text": terms[i], "cosine": float(match["cosine"][0, i])}
            for i in np.argsort(-match["cosine"][0], kind="stable")[:top]
        ],
        "classes": [
            {
                "label": classes["labels"][i],
                "label_id": classes["label_ids"][i],
                "score": float(scores[i]),
            }
            for i in order
        ],
        "measurements": measurements(clip, sample_rate),
        "matching": match,
        "classification": classes,
        "class_pooling": "maximum_per_class",
    }


def pool_scores(result):
    """Example policy: maximum score per input and class over its windows.

    Returns (inputs, labels) in the classifier's native column order. Max favours a
    class present anywhere in the input; use a mean or per-window view when duration
    matters. The pooled values are still uncalibrated sigmoid scores.
    """
    owners = np.array([w["input_index"] for w in result["windows"]])
    return np.stack([result["scores"][owners == i].max(0) for i in range(result["input_count"])])


def select_labels(result, label_ids):
    """Return (windows, len(label_ids)) score columns chosen by AudioSet MID.

    Classifiers may order columns differently, so cross-model comparisons must select
    by ID, never by column index.
    """
    index = {mid: i for i, mid in enumerate(result["label_ids"])}
    missing = [mid for mid in label_ids if mid not in index]
    if missing:
        raise KeyError(f"label ids absent from this classifier: {missing}")
    return result["scores"][:, [index[mid] for mid in label_ids]]


def scan_samples(
    clips: list[np.ndarray],
    sample_rate: int,
    *,
    classifier: AudioClassifier,
    top: int = 5,
    batch_size: int = 8,
) -> dict:
    """Classify many clips in one batched call with one loaded model; top labels each.

    Uses the max-over-windows pooling above. Lists scores per clip; it does not choose
    a winner or threshold, and scores from different classifiers are not comparable
    as confidences even for the same label ID.
    """
    if top < 1:
        raise ValueError("top must be positive")
    result = classifier.classify_audio(clips, sample_rate, batch_size=batch_size)
    pooled = pool_scores(result)
    return {
        "samples": [
            [
                {
                    "label": result["labels"][i],
                    "label_id": result["label_ids"][i],
                    "score": float(row[i]),
                }
                for i in np.argsort(-row, kind="stable")[:top]
            ]
            for row in pooled
        ],
        "pooled_scores": pooled,
        "classification": result,
        "class_pooling": "maximum_per_class",
    }


def rank_conditioned(
    reference: np.ndarray,
    candidates: list[np.ndarray],
    sample_rate: int,
    prompt: str,
    *,
    encoder: ConditionedAudioEncoder,
    batch_size: int = 4,
) -> dict:
    """Rank PLAIN candidates against one reference-plus-question query by cosine.

    Returns cosine (candidates,), descending order and the two model results.
    The literal prompt remains in query metadata. No unconditioned score mixing.
    """
    query = encoder.embed_conditioned(reference, sample_rate, prompt, batch_size=batch_size)
    audio = encoder.embed_audio(candidates, sample_rate, batch_size=batch_size)
    require_same_space(query, audio)
    scores = audio["embeddings"] @ query["embeddings"][0]
    return {
        "cosine": scores,
        "order": np.argsort(-scores, kind="stable"),
        "query": query,
        "audio": audio,
    }


def rank_steered(
    reference, clips, sample_rate, concept, amount, *, encoder, steering, batch_size=4
):
    """Compare original, reconstructed and concept-edited queries against plain candidates.

    Exclude the seed from clips when retrieving neighbours. Positive amount amplifies,
    negative suppresses. SAE reconstruction can change rankings even at amount zero.
    """
    source = encoder.embed_audio(reference, sample_rate, batch_size=batch_size)
    if source["embeddings"].shape[0] != 1:
        raise ValueError("provide one reference clip")
    query = steering.steer(source, concept, amount)
    audio = encoder.embed_audio(clips, sample_rate, batch_size=batch_size)
    require_same_space(source, query, audio)
    vectors = audio["embeddings"]
    before = vectors @ source["embeddings"][0]
    baseline = vectors @ query["reconstruction_embeddings"][0]
    after = vectors @ query["embeddings"][0]
    return {
        "cosine": after,
        "order": np.argsort(-after, kind="stable"),
        "source_cosine": before,
        "source_order": np.argsort(-before, kind="stable"),
        "reconstruction_cosine": baseline,
        "reconstruction_order": np.argsort(-baseline, kind="stable"),
        "audio": audio,
        "query": query,
    }
