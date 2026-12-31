"""Keep letter steps and chromatic steps independent until a MIDI key is needed."""

import re
from types import MappingProxyType

_LETTERS = "CDEFGAB"
_NATURAL = (0, 2, 4, 5, 7, 9, 11)
PITCH_CLASS = re.compile(r"[A-G](?:b+|#+)?")
_NOTE = re.compile(rf"({PITCH_CLASS.pattern})(-?[0-9]+)?")
_INTERVAL = re.compile(r"(-?)([PMm]|A+|d+)([1-9][0-9]*)")
_ORDINALS = (
    "unison",
    "second",
    "third",
    "fourth",
    "fifth",
    "sixth",
    "seventh",
    "octave",
    "ninth",
    "tenth",
    "eleventh",
    "twelfth",
    "thirteenth",
    "fourteenth",
    "fifteenth",
)
_QUALITIES = {"perfect": "P", "major": "M", "minor": "m", "augmented": "A", "diminished": "d"}


def ascii_accidentals(text: str) -> str:
    return text.replace("♭", "b").replace("♯", "#")


def parse_note(name: str) -> tuple[str, int | None]:
    match = _NOTE.fullmatch(ascii_accidentals(name))
    if not match:
        raise ValueError(f"Invalid note name: {name!r}")
    pitch, octave = match.groups()
    return pitch, int(octave) if octave is not None else None


def _natural(index: int) -> int:
    octave, degree = divmod(index, 7)
    return 12 * octave + _NATURAL[degree]


def _chromatic(pitch: str) -> int:
    return _NATURAL[_LETTERS.index(pitch[0])] + pitch.count("#") - pitch.count("b")


def _perfect(steps: int) -> bool:
    return steps % 7 in (0, 3, 4)


def _offset(steps: int, quality: str) -> int:
    perfect = _perfect(steps)
    if quality.startswith("A"):
        return len(quality)
    if quality.startswith("d"):
        return -len(quality) - (0 if perfect else 1)
    if quality == ("P" if perfect else "M"):
        return 0
    if not perfect and quality == "m":
        return -1
    raise ValueError(f"Invalid interval: {quality}{steps + 1}")


def parse_interval(text: str) -> tuple[str, int, int]:
    name = text
    if " " in text:
        quality, _, ordinal = text.lower().partition(" ")
        if quality in _QUALITIES and ordinal in _ORDINALS:
            name = _QUALITIES[quality] + str(_ORDINALS.index(ordinal) + 1)
    elif match := re.fullmatch(r"([1-9][0-9]*)([PMmAd])", text):
        name = match[2] + match[1]
    match = _INTERVAL.fullmatch(name)
    if not match:
        raise ValueError(f"Invalid interval: {text!r}")
    sign, quality, number = match.groups()
    steps = int(number) - 1
    semitones = _natural(steps) + _offset(steps, quality)
    return (name, -steps, -semitones) if sign else (name, steps, semitones)


notes = MappingProxyType(
    {
        letter + sign: _chromatic(letter + sign) % 12
        for letter in _LETTERS
        for sign in ("", "b", "#", "bb", "##")
    }
)
intervals = MappingProxyType(
    {
        quality + str(steps + 1): _natural(steps) + _offset(steps, quality)
        for steps in range(15)
        for quality in ("dPA" if _perfect(steps) else "dmMA")
    }
)


def transpose(name: str, interval: str) -> str:
    """Move by a spelled interval, keeping the presence of an octave. Use -M3 to descend."""
    pitch, octave = parse_note(name)
    _, steps, semitones = parse_interval(interval)
    destination = _LETTERS.index(pitch[0]) + steps
    octaves, degree = divmod(destination, 7)
    delta = _chromatic(pitch) + semitones - _natural(destination)
    result = _LETTERS[degree] + ("b" if delta < 0 else "#") * abs(delta)
    return result if octave is None else result + str(octave + octaves)


def distance(start: str, end: str) -> str:
    """Return a signed spelled interval, or count forward by letter for two octave-free names."""
    a, x = parse_note(start)
    b, y = parse_note(end)
    steps = _LETTERS.index(b[0]) - _LETTERS.index(a[0])
    if x is None and y is None:
        octaves = int(steps < 0)
    elif x is not None and y is not None:
        octaves = y - x
    else:
        raise ValueError("Both notes must specify an octave or both must omit it")
    steps += 7 * octaves
    semitones = _chromatic(b) - _chromatic(a) + 12 * octaves
    descending = steps < 0 or (steps == 0 and semitones < 0)
    if descending:
        steps, semitones = -steps, -semitones
    delta = semitones - _natural(steps)
    if delta > 0:
        quality = "A" * delta
    elif _perfect(steps):
        quality = "P" if delta == 0 else "d" * -delta
    elif delta >= -1:
        quality = "M" if delta == 0 else "m"
    else:
        quality = "d" * (-delta - 1)
    return ("-" if descending else "") + quality + str(steps + 1)


def midi(name: str) -> int:
    """Return a MIDI key in 0..127 for a spelled pitch with octave (C4 = 60)."""
    pitch, octave = parse_note(name)
    if octave is None:
        raise ValueError(f"Missing octave in {name!r}")
    key = 12 * (octave + 1) + _chromatic(pitch)
    if not 0 <= key <= 127:
        raise ValueError(f"{name!r} is outside MIDI keys 0..127")
    return key
