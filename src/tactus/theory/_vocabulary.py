"""Canonical names and ordered formulas. Aliases have meaning only within a kind."""

from types import MappingProxyType

from ._pitch import ascii_accidentals, parse_interval, parse_note


def _formulas(rows: dict[str, str]):
    return MappingProxyType({name: tuple(row.split()) for name, row in rows.items()})


chords = _formulas(
    {
        "major": "P1 M3 P5",
        "m": "P1 m3 P5",
        "5": "P1 P5",
        "dim": "P1 m3 d5",
        "aug": "P1 M3 A5",
        "sus2": "P1 M2 P5",
        "sus4": "P1 P4 P5",
        "6": "P1 M3 P5 M6",
        "m6": "P1 m3 P5 M6",
        "6/9": "P1 M3 P5 M6 M9",
        "m6/9": "P1 m3 P5 M6 M9",
        "add9": "P1 M3 P5 M9",
        "madd9": "P1 m3 P5 M9",
        "7": "P1 M3 P5 m7",
        "maj7": "P1 M3 P5 M7",
        "m7": "P1 m3 P5 m7",
        "mMaj7": "P1 m3 P5 M7",
        "dim7": "P1 m3 d5 d7",
        "m7b5": "P1 m3 d5 m7",
        "7sus4": "P1 P4 P5 m7",
        "7b5": "P1 M3 d5 m7",
        "7#5": "P1 M3 A5 m7",
        "7b9": "P1 M3 P5 m7 m9",
        "7#9": "P1 M3 P5 m7 A9",
        "7b9#9": "P1 M3 P5 m7 m9 A9",
        "7#11": "P1 M3 P5 m7 A11",
        "7b13": "P1 M3 P5 m7 m13",
        "9": "P1 M3 P5 m7 M9",
        "maj9": "P1 M3 P5 M7 M9",
        "m9": "P1 m3 P5 m7 M9",
        "11": "P1 M3 P5 m7 M9 P11",
        "m11": "P1 m3 P5 m7 M9 P11",
        "13": "P1 M3 P5 m7 M9 P11 M13",
        "maj13": "P1 M3 P5 M7 M9 P11 M13",
        "m13": "P1 m3 P5 m7 M9 P11 M13",
    }
)

_MAJOR = "P1 M2 M3 P4 P5 M6 M7"
_MINOR = "P1 M2 m3 P4 P5 m6 m7"
scales = _formulas(
    {
        "major": _MAJOR,
        "ionian": _MAJOR,
        "dorian": "P1 M2 m3 P4 P5 M6 m7",
        "phrygian": "P1 m2 m3 P4 P5 m6 m7",
        "lydian": "P1 M2 M3 A4 P5 M6 M7",
        "mixolydian": "P1 M2 M3 P4 P5 M6 m7",
        "aeolian": _MINOR,
        "natural_minor": _MINOR,
        "locrian": "P1 m2 m3 P4 d5 m6 m7",
        "harmonic_minor": "P1 M2 m3 P4 P5 m6 M7",
        "melodic_minor": "P1 M2 m3 P4 P5 M6 M7",
        "major_pentatonic": "P1 M2 M3 P5 M6",
        "minor_pentatonic": "P1 m3 P4 P5 m7",
        "minor_blues": "P1 m3 P4 d5 P5 m7",
        "whole_tone": "P1 M2 M3 A4 A5 A6",
    }
)

_CHORD_ALIASES = {
    "": "major",
    "maj": "major",
    "M": "major",
    "min": "m",
    "minor": "m",
    "-": "m",
    "o": "dim",
    "°": "dim",
    "+": "aug",
    "sus": "sus4",
    "69": "6/9",
    "m69": "m6/9",
    "M7": "maj7",
    "Δ7": "maj7",
    "Δ": "maj7",
    "min7": "m7",
    "-7": "m7",
    "mM7": "mMaj7",
    "mΔ7": "mMaj7",
    "ø": "m7b5",
    "ø7": "m7b5",
    "°7": "dim7",
    "o7": "dim7",
    "7+": "7#5",
    "aug7": "7#5",
    "7sus": "7sus4",
    "M9": "maj9",
    "Δ9": "maj9",
    "min9": "m9",
    "-9": "m9",
}


def canonical(kind: str, text: str) -> str:
    """Return a category-specific identifier. Unknown terms raise KeyError."""
    if kind == "chord":
        suffix = ascii_accidentals(text)
        key = _CHORD_ALIASES.get(suffix, suffix)
        if key in chords:
            return key
    if kind == "scale":
        key = text.lower().replace(" ", "_")
        if key in scales:
            return key
    try:
        if kind == "interval":
            return parse_interval(text)[0]
        if kind == "note":
            pitch, octave = parse_note(text)
            return pitch if octave is None else f"{pitch}{octave}"
    except ValueError:
        pass
    raise KeyError((kind, text))
