"""Optional, composable CPU perception behind capability interfaces (★).

Capabilities (structural protocols; one model may satisfy several):

- ``AudioEncoder``: audio embeddings for audio-to-audio comparison/retrieval —
  ``MERT()``, ``MuQ()``, ``MuQMuLan``, ``GLAP``, ``Figma``, ``MSClap``, ``TPClap``, ``Clap2`` and ``Clap``
  (general default, or ``model_id=CLAP_MUSIC_MODEL`` for LAION's music checkpoint,
  served from a corrected conversion).
- ``AudioTextEncoder``: audio and text rows in one space — ``Clap``, ``Clap2``, ``Figma``, ``MSClap``, ``TPClap``, ``MuQMuLan`` and
  ``GLAP`` (speech/narration and many text languages via ``embed_text(language=...)``).
- ``AudioClassifier``: scores over a fixed label set — ``AST`` (MIT 10-10 default,
  ``AST_16_16_MODEL`` or ``DISTIL_AST_MODEL``), ``EfficientAT("mn04"|"mn10")``,
  ``PANNs()`` and ``BEATs()`` (installed openmirlab inference packages).

- ``ConditionedAudioEncoder``: reference audio plus a literal prompt produces query
  vectors — ``TPClap``; compare with plain candidate audio in the same profile.
- ``AudioLocalizer``: phrase-conditioned score bins/events on an input clock —
  ``FineLAP`` and ``WSTAG``. This returns temporal observations, not global vectors or fixed labels.

``SparseSteering`` is a separate query-vector edit operation (tactus[muq]),
using plain MuQMuLan candidates; zero strength reconstructs through its SAE.

Any object with the matching method satisfies a capability, so compositions written
against these names accept other models without changes here.

Install ``tactus[models]`` (``tactus[muq]`` for MuQ/MuQMuLan/SparseSteering).
Importing this module or constructing a model does not import Torch/Transformers, load weights or contact the network. ``load()`` or the
first inference loads pinned weights; keep the instance to reuse them across calls and
batch many inputs per call. All models share ``download()``, ``load()``,
``unload()`` and ``is_loaded``. ``model_dir`` selects the Hub weights cache;
``cache_dir`` separately holds derived features for encoders/classifiers; FineLAP/WSTAG
localization has no derived feature cache. Music encoders use serial model
forwards to preserve independence from batch padding. Inference is CPU/float32; callers manage Torch's
process-wide thread settings themselves.

Inputs use Tactus's float (frames,) or (frames, channels) layout. Stereo/multichannel
is averaged to mono, never peak-normalized or clipped. ``embed_audio`` returns one
unit vector per input, hiding native slicing and duration-weighted window averaging.
Advanced ``embed_windows`` exposes all windows, tails, overlap and source spans for
custom temporal analysis. Classifiers still return window-level scores. Descriptions,
ranking, calibration and verdicts belong to ordinary caller code; see examples/audio-models.

CLAP vectors are unit length in one checkpoint's ``space``; ``require_same_space``
guards comparisons. Classifier scores are independent sigmoid activations in the
checkpoint's native column order, labelled by ``labels`` and AudioSet ``label_ids``;
they are not embeddings or calibrated probabilities. No model establishes audible
quality or provenance.

MERT/MuQ default to the final transformer layer; layer overrides remain available.
Layer and within-window time-mean/L2 pooling are part of their embedding space.
MuLan uses trained projections and repeats short inputs to its 10 s context.

Reads: _figma · _session_encoders · _localization · _finelap · _wstag · _core · _capabilities · _clap · _clap2 · _ast · _music · _mulan · _glap · _session_classifiers · _labels
"""

from ._ast import (
    AST,
    AST_16_16_MODEL,
    AST_16_16_REVISION,
    AST_MODEL,
    AST_REVISION,
    DISTIL_AST_MODEL,
    DISTIL_AST_REVISION,
    PINNED_AST_REVISIONS,
)
from ._capabilities import (
    AudioClassifier,
    AudioEncoder,
    AudioLocalizer,
    AudioTextEncoder,
    ConditionedAudioEncoder,
    require_same_space,
)
from ._clap import (
    CLAP_MODEL,
    CLAP_MUSIC_MODEL,
    CLAP_MUSIC_REVISION,
    CLAP_REVISION,
    PINNED_CLAP_REVISIONS,
    Clap,
)
from ._clap2 import (
    CLAP2_LARGE_MODEL,
    CLAP2_MODEL,
    CLAP2_REVISION,
    CLAP2_SMALL_MODEL,
    CLAP2_XS_MODEL,
    CLAP2_XXS_MODEL,
    PINNED_CLAP2_REVISIONS,
    Clap2,
)
from ._core import _resample, _unit  # noqa: F401  (private helpers used by tests)
from ._figma import FIGMA_MODEL, FIGMA_PACKAGE_REVISION, FIGMA_REVISION, Figma
from ._finelap import FINELAP_PACKAGE_REVISION, FINELAP_REVISION, FineLAP
from ._glap import DEFAULT_GLAP_LANGUAGE, GLAP, GLAP_MODEL, GLAP_REVISION
from ._mulan import (
    MULAN_TEXT_MODEL,
    MULAN_TEXT_REVISION,
    MUQ_MULAN_MODEL,
    MUQ_MULAN_REVISION,
    MuQMuLan,
)
from ._music import (
    MERT,
    MERT_330M_MODEL,
    MERT_330M_REVISION,
    MERT_MODEL,
    MERT_REVISION,
    MUQ_MODEL,
    MUQ_REVISION,
    PINNED_MERT_REVISIONS,
    MuQ,
)
from ._session_classifiers import (
    BEATS_PACKAGE_REVISION,
    EFFICIENTAT_PACKAGE_REVISION,
    PANNS_PACKAGE_REVISION,
    BEATs,
    EfficientAT,
    PANNs,
)
from ._session_encoders import (
    MSCLAP_PACKAGE_REVISION,
    MSCLAP_REVISION,
    TPCLAP_PACKAGE_REVISION,
    TPCLAP_REVISION,
    MSClap,
    TPClap,
)
from ._sparse import (
    SPARSE_MODEL,
    SPARSE_PACKAGE_REVISION,
    SPARSE_REVISION,
    SparseSteering,
)
from ._wstag import WSTAG, WSTAG_MODEL, WSTAG_PACKAGE_REVISION, WSTAG_REVISION

__all__ = [
    "AST",
    "AST_16_16_MODEL",
    "AST_16_16_REVISION",
    "AST_MODEL",
    "AST_REVISION",
    "BEATS_PACKAGE_REVISION",
    "CLAP2_LARGE_MODEL",
    "CLAP2_MODEL",
    "CLAP2_REVISION",
    "CLAP2_SMALL_MODEL",
    "CLAP2_XS_MODEL",
    "CLAP2_XXS_MODEL",
    "CLAP_MODEL",
    "CLAP_MUSIC_MODEL",
    "CLAP_MUSIC_REVISION",
    "CLAP_REVISION",
    "DEFAULT_GLAP_LANGUAGE",
    "DISTIL_AST_MODEL",
    "DISTIL_AST_REVISION",
    "EFFICIENTAT_PACKAGE_REVISION",
    "FIGMA_MODEL",
    "FIGMA_PACKAGE_REVISION",
    "FIGMA_REVISION",
    "FINELAP_PACKAGE_REVISION",
    "FINELAP_REVISION",
    "GLAP",
    "GLAP_MODEL",
    "GLAP_REVISION",
    "MERT",
    "MERT_330M_MODEL",
    "MERT_330M_REVISION",
    "MERT_MODEL",
    "MERT_REVISION",
    "MSCLAP_PACKAGE_REVISION",
    "MSCLAP_REVISION",
    "MULAN_TEXT_MODEL",
    "MULAN_TEXT_REVISION",
    "MUQ_MODEL",
    "MUQ_MULAN_MODEL",
    "MUQ_MULAN_REVISION",
    "MUQ_REVISION",
    "PANNS_PACKAGE_REVISION",
    "PINNED_AST_REVISIONS",
    "PINNED_CLAP2_REVISIONS",
    "PINNED_CLAP_REVISIONS",
    "PINNED_MERT_REVISIONS",
    "SPARSE_MODEL",
    "SPARSE_PACKAGE_REVISION",
    "SPARSE_REVISION",
    "TPCLAP_PACKAGE_REVISION",
    "TPCLAP_REVISION",
    "WSTAG",
    "WSTAG_MODEL",
    "WSTAG_PACKAGE_REVISION",
    "WSTAG_REVISION",
    "AudioClassifier",
    "AudioEncoder",
    "AudioLocalizer",
    "AudioTextEncoder",
    "BEATs",
    "Clap",
    "Clap2",
    "ConditionedAudioEncoder",
    "EfficientAT",
    "Figma",
    "FineLAP",
    "MSClap",
    "MuQ",
    "MuQMuLan",
    "PANNs",
    "SparseSteering",
    "TPClap",
    "require_same_space",
]
