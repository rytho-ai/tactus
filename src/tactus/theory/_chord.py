"""Chord symbols keep the bass instruction independent of the interval formula."""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from types import MappingProxyType

from ._pitch import PITCH_CLASS, ascii_accidentals, transpose
from ._vocabulary import canonical, chords


def _pitch_class(name: str) -> str:
    text = ascii_accidentals(name)
    if not PITCH_CLASS.fullmatch(text):
        raise ValueError(f"Expected a pitch without octave, got {name!r}")
    return text


type _Catalog = Mapping[str, tuple[str, ...]]


def _snapshot(local: _Catalog) -> _Catalog:
    result = {}
    for suffix, formula in local.items():
        # The root consumes accidentals greedily. C + b7 would be read as Cb + 7.
        if not re.fullmatch(r"(?![b#])[A-Za-z0-9()+#_-]+", suffix):
            raise ValueError(f"Ambiguous or invalid local chord suffix: {suffix!r}")
        try:
            canonical("chord", suffix)
        except KeyError:
            pass
        else:
            raise ValueError(f"Local suffix conflicts with a built-in chord: {suffix!r}")
        if (
            not isinstance(formula, (list, tuple))
            or not formula
            or not all(isinstance(label, str) and label for label in formula)
        ):
            raise ValueError(f"Expected interval labels for local chord: {suffix!r}")
        result[suffix] = tuple(formula)
    return MappingProxyType(result)


@dataclass(frozen=True, slots=True)
class Chord:
    """A spelled chord symbol. The interval tuple leaves register and voicing to the author."""

    root: str
    quality: str = "major"
    bass: str | None = None
    local: _Catalog = field(default_factory=dict, kw_only=True, repr=False, compare=False)
    intervals: tuple[str, ...] = field(init=False)

    def __post_init__(self):
        object.__setattr__(self, "root", _pitch_class(self.root))
        if self.bass is not None:
            object.__setattr__(self, "bass", _pitch_class(self.bass))
        object.__setattr__(self, "local", _snapshot(self.local))
        key = ascii_accidentals(self.quality)
        if key in self.local:
            formula = self.local[key]
        else:
            try:
                key = canonical("chord", key)
            except KeyError:
                raise ValueError(f"Unknown chord quality: {self.quality!r}") from None
            formula = chords[key]
        object.__setattr__(self, "quality", key)
        object.__setattr__(self, "intervals", formula)

    @classmethod
    def parse(cls, text: str, *, local: _Catalog | None = None) -> "Chord":
        """Read a root, a known suffix and an optional final slash pitch."""
        symbol = ascii_accidentals(text)
        root = PITCH_CLASS.match(symbol)
        if not root:
            raise ValueError(f"Invalid chord symbol: {text!r}")
        suffix = symbol[root.end() :]
        # Only a trailing pitch names the bass. The slash in 6/9 belongs to the quality.
        quality, slash, bass = suffix.rpartition("/")
        if slash and PITCH_CLASS.fullmatch(bass):
            return cls(root.group(), quality, bass, local=local or {})
        return cls(root.group(), suffix, local=local or {})

    def symbol(self) -> str:
        """Format using the canonical suffix and ASCII accidentals."""
        suffix = "" if self.quality == "major" else self.quality
        return self.root + suffix + (f"/{self.bass}" if self.bass else "")

    def replace(self, **fields) -> "Chord":
        """Change root, quality or bass. Explicit bass=None removes the slash pitch."""
        return replace(self, **fields)

    def transpose(self, interval: str) -> "Chord":
        """Move the root and explicit bass by the same spelled interval."""
        bass = None if self.bass is None else transpose(self.bass, interval)
        return self.replace(root=transpose(self.root, interval), bass=bass)
