"""Editable project analyses: model features plus freely composable recipe functions.

Registrations live in this example's pyproject.toml, not in Tactus's builtin catalog.
Model instances are reused within a CLI process. Copy and change these functions,
model choices, formulas and output fields in a work. Reference audio uses pinned
material refs so the existing analyze attribution records the additional input.
"""

from functools import lru_cache

from recipes import (
    compare_references,
    describe_sample,
    rank_conditioned,
    rank_samples,
    rank_steered,
)

from tactus.listen.models import (
    AST,
    AST_16_16_MODEL,
    CLAP2_LARGE_MODEL,
    CLAP2_SMALL_MODEL,
    CLAP2_XS_MODEL,
    CLAP2_XXS_MODEL,
    CLAP_MUSIC_MODEL,
    DISTIL_AST_MODEL,
    GLAP,
    MERT,
    MERT_330M_MODEL,
    WSTAG,
    AudioLocalizer,
    AudioTextEncoder,
    BEATs,
    Clap,
    Clap2,
    ConditionedAudioEncoder,
    EfficientAT,
    Figma,
    FineLAP,
    MSClap,
    MuQ,
    MuQMuLan,
    PANNs,
    SparseSteering,
    TPClap,
)
from tactus.sources import load_audio


@lru_cache(maxsize=2)
def _encoder(name, cache_dir, model_dir, offline):
    options = {
        "cache_dir": cache_dir or None,
        "model_dir": model_dir or None,
        "local_files_only": offline,
    }
    factories = {
        "clap2": lambda: Clap2(**options),
        "clap2-xxs": lambda: Clap2(model_id=CLAP2_XXS_MODEL, **options),
        "clap2-xs": lambda: Clap2(model_id=CLAP2_XS_MODEL, **options),
        "clap2-s": lambda: Clap2(model_id=CLAP2_SMALL_MODEL, **options),
        "clap2-m": lambda: Clap2(**options),
        "clap2-l": lambda: Clap2(model_id=CLAP2_LARGE_MODEL, **options),
        "figma": lambda: Figma(**options),
        "msclap": lambda: MSClap(**options),
        "tpclap-mtt": lambda: TPClap(profile="mtt", **options),
        "tpclap-nsynth": lambda: TPClap(profile="nsynth", **options),
        "clap": lambda: Clap(**options),
        "clap-music": lambda: Clap(model_id=CLAP_MUSIC_MODEL, **options),
        "mert": lambda: MERT(**options),
        "mert-330m": lambda: MERT(model_id=MERT_330M_MODEL, **options),
        "muq": lambda: MuQ(**options),
        "muq-mulan": lambda: MuQMuLan(**options),
        "glap": lambda: GLAP(**options),
    }
    if name not in factories:
        raise ValueError(f"unknown example encoder {name!r}; choose {', '.join(factories)}")
    return factories[name]()


@lru_cache(maxsize=2)
def _classifier(name, cache_dir, model_dir, offline):
    options = {
        "cache_dir": cache_dir or None,
        "model_dir": model_dir or None,
        "local_files_only": offline,
    }
    models = {
        "ast": lambda: AST(**options),
        "ast-16-16": lambda: AST(model_id=AST_16_16_MODEL, **options),
        "distil-ast": lambda: AST(model_id=DISTIL_AST_MODEL, **options),
        "efficientat-mn04": lambda: EfficientAT("mn04", **options),
        "efficientat-mn10": lambda: EfficientAT("mn10", **options),
        "panns": lambda: PANNs(**options),
        "beats": lambda: BEATs(**options),
    }
    if name not in models:
        raise ValueError(f"unknown example classifier {name!r}; choose {', '.join(models)}")
    return models[name]()


def _text_encoder(name, cache_dir, model_dir, offline):
    model = _encoder(name, cache_dir, model_dir, offline)
    if not isinstance(model, AudioTextEncoder):
        raise TypeError(
            f"{name!r} has no shared text features; choose a text encoder such as clap, clap2, msclap, tpclap-mtt, figma or glap"
        )
    return model


def vectors(
    audio,
    sample_rate,
    *,
    encoder: str = "clap",
    cache_dir: str = "",
    model_dir: str = "",
    offline: bool = False,
):
    """Return one normalized vector for this input, with model/method metadata."""
    return _encoder(encoder, cache_dir, model_dir, offline).embed_audio(audio, sample_rate)


def compare(
    audio,
    sample_rate,
    *,
    reference: str,
    encoder: str = "clap",
    cache_dir: str = "",
    model_dir: str = "",
    offline: bool = False,
):
    """Compare with one pinned reference material (sha256 ref), using the editable recipe."""
    reference_audio = load_audio(reference, sample_rate, channels=1)
    result = compare_references(
        audio,
        [reference_audio],
        sample_rate,
        encoder=_encoder(encoder, cache_dir, model_dir, offline),
    )
    result["reference_ref"] = reference
    return result


def rank(
    audio,
    sample_rate,
    *,
    descriptions: list[str],
    encoder: str = "clap",
    cache_dir: str = "",
    model_dir: str = "",
    offline: bool = False,
):
    """Rank literal descriptions for this input; scores are similarities, not confidence."""
    return rank_samples(
        [audio],
        sample_rate,
        descriptions,
        encoder=_text_encoder(encoder, cache_dir, model_dir, offline),
    )


def describe(
    audio,
    sample_rate,
    *,
    descriptions: list[str],
    encoder: str = "clap",
    classifier: str = "ast",
    top: int = 5,
    cache_dir: str = "",
    model_dir: str = "",
    offline: bool = False,
):
    """Combine literal text matches, class scores and measurements; no generated captions."""
    return describe_sample(
        audio,
        sample_rate,
        descriptions,
        encoder=_text_encoder(encoder, cache_dir, model_dir, offline),
        classifier=_classifier(classifier, cache_dir, model_dir, offline),
        top=top,
    )


def conditioned(
    audio,
    sample_rate,
    *,
    reference: str,
    prompt: str,
    encoder: str = "tpclap-mtt",
    cache_dir: str = "",
    model_dir: str = "",
    offline: bool = False,
):
    """Compare candidate audio with a reference-plus-question query; cosine, not confidence."""
    model = _encoder(encoder, cache_dir, model_dir, offline)
    if not isinstance(model, ConditionedAudioEncoder):
        raise TypeError("choose tpclap-mtt or tpclap-nsynth for conditioned audio queries")
    reference_audio = load_audio(reference, sample_rate, channels=1)
    result = rank_conditioned(reference_audio, [audio], sample_rate, prompt, encoder=model)
    result["reference_ref"] = reference
    return result


@lru_cache(maxsize=2)
def _localizer(name, model_dir, offline):
    factories = {"finelap": FineLAP, "wstag": WSTAG}
    if name not in factories:
        raise ValueError("choose finelap or wstag for localization")
    return factories[name](model_dir=model_dir or None, local_files_only=offline)


def localize(
    audio,
    sample_rate,
    *,
    phrases: list[str],
    localizer: str = "finelap",
    threshold: float | None = None,
    model_dir: str = "",
    offline: bool = False,
):
    """Locate phrases with finelap (default) or wstag on the input clock.

    Optional caller threshold yields approximate events; native timing/coverage is retained.
    """
    model: AudioLocalizer = _localizer(localizer, model_dir, offline)
    return model.localize_audio(audio, sample_rate, phrases, threshold=threshold)


@lru_cache(maxsize=1)
def _steering(cache_dir, model_dir, offline):
    return SparseSteering(
        encoder=_encoder("muq-mulan", cache_dir, model_dir, offline),
        model_dir=model_dir or None,
        local_files_only=offline,
    )


def steer(
    audio,
    sample_rate,
    *,
    reference: str,
    concept: str,
    amount: float = 1.0,
    cache_dir: str = "",
    model_dir: str = "",
    offline: bool = False,
):
    """Compare one candidate with a concept-edited reference, retaining both baselines."""
    reference_audio = load_audio(reference, sample_rate, channels=1)
    result = rank_steered(
        reference_audio,
        [audio],
        sample_rate,
        concept,
        amount,
        encoder=_encoder("muq-mulan", cache_dir, model_dir, offline),
        steering=_steering(cache_dir, model_dir, offline),
    )
    result["reference_ref"] = reference
    return result
