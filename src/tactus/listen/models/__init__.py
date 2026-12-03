"""Composable model contracts, shared orchestration and the initial CLAP adapter.

Model dependencies are optional. Import/construction does not import Torch or load
weights; explicit load or inference does. Downloaded weights and derived feature
caches have separate locations. Further adapters extend these same capabilities.

Reads: _capabilities · _core · _clap
"""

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
from ._core import _resample, _unit  # noqa: F401

__all__ = [
    "CLAP_MODEL",
    "CLAP_MUSIC_MODEL",
    "CLAP_MUSIC_REVISION",
    "CLAP_REVISION",
    "PINNED_CLAP_REVISIONS",
    "AudioClassifier",
    "AudioEncoder",
    "AudioLocalizer",
    "AudioTextEncoder",
    "Clap",
    "ConditionedAudioEncoder",
    "require_same_space",
]
