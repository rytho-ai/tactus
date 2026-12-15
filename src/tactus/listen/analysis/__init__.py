"""tactus.listen.analysis: measurements on Tactus audio, grouped into categories.

A category is one aspect of sound and one module here (`level`, `spectral`, ...); names
inside a category carry no prefix. `CATEGORIES` maps category name to module, and each
module's `ANALYSES` tuple lists its public analysis functions. Every analysis takes `audio` in
Tactus's `(frames,)`/`(frames, channels)` float layout and `sample_rate` (matching `render`'s
own `sample_rate`), plus keyword parameters with type hints and defaults, and returns a
dict of values and optionally NumPy feature arrays (CLI arrays require --out attachments);
none returns a pass/fail verdict — Tactus reports, not blocks (see
`docs/design.md`'s "驗證與觀察"). `tactus listen` (see `tactus.cli`) generates its three-level
`--help` and its subcommands from `CATEGORIES`/`ANALYSES`; the library mirrors the same
structure:

    from tactus.listen.analysis import spectral
    spectral.centroid(mix, rate, threshold_hz=2000.0)   # -> dict
    help(spectral)                                       # -> category summary + analyses

See `level.py`, `mix.py`, `spectral.py`, `rhythm.py`, `join.py` and `pitch.py` for the shipped categories, and each analysis's own
docstring for its parameters, result fields, units and definitions.
Every builtin result also includes a finite-JSON schema describing data shapes,
coordinates, timestamp positions, units and special-value encodings. Existing
numeric fields remain unchanged; schema versioning is independent of revisions.
The public schema module supplies the same declaration helpers to custom analyses,
checks structural consistency and resolves declared coordinates without inferring semantics.

image(result, ...) optionally renders supported matrices as a labeled SVG without
changing their arrays; CLI --image publishes it alongside the numerical attachments.

Optional pretrained encoders/classifiers live in the sibling ``tactus.listen.models``.
They are imported explicitly, not registered as builtin CATEGORIES or loaded during
ordinary analysis discovery. Editable project recipes may combine them with these
measurements and register through the existing ``tactus listen`` mechanism.

Reads: level · mix · spectral · rhythm · join · pitch · schema · _image
"""

from __future__ import annotations

from . import join, level, mix, pitch, rhythm, schema, spectral
from ._image import image
from ._operations import event_reduce, frequency_quantiles, mean_spectrum, power_ratio_db
from .mix import band_power_curve

CATEGORIES = {
    "level": level,
    "mix": mix,
    "spectral": spectral,
    "rhythm": rhythm,
    "join": join,
    "pitch": pitch,
}

__all__ = [
    "CATEGORIES",
    "band_power_curve",
    "event_reduce",
    "frequency_quantiles",
    "image",
    "join",
    "level",
    "mean_spectrum",
    "mix",
    "pitch",
    "power_ratio_db",
    "rhythm",
    "schema",
    "spectral",
]
