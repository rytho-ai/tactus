"""Copy these helpers into a work that uses music21 for score analysis.

Run from a Tactus checkout with
    uv run --with music21 python skills/tactus/examples/music21_harmony.py
"""

import re

import music21 as m21

from tactus import theory


def to_pitch(name: str) -> m21.pitch.Pitch:
    """Keep spelling and octave separate because music21 uses '-' for flats."""
    text = theory.canonical("note", name)
    match = re.fullmatch(r"([A-G])([b#]*)(-?\d+)", text)
    if not match:
        raise ValueError(f"Expected a note with an octave, got {name!r}")
    step, signs, octave = match.groups()
    alter = signs.count("#") - signs.count("b")
    return m21.pitch.Pitch(step=step, accidental=alter or None, octave=int(octave))


def from_pitch(pitch: m21.pitch.Pitch) -> str:
    """Return a Tactus note name without rounding away a microtone."""
    if pitch.octave is None or pitch.microtone.cents or pitch.alter % 1:
        raise ValueError("Expected a pitch with an octave and whole-semitone alteration")
    alter = int(pitch.alter)
    signs = ("b" if alter < 0 else "#") * abs(alter)
    return f"{pitch.step}{signs}{pitch.octave}"


def to_chord(
    chord: theory.Chord, *, root_octave: int, bass_octave: int | None = None
) -> m21.chord.Chord:
    """Expand the written formula in order, keeping any slash bass separate."""
    root = f"{chord.root}{root_octave}"
    names = [theory.transpose(root, interval) for interval in chord.intervals]
    if chord.bass is not None:
        if bass_octave is None:
            raise ValueError("Choose a bass_octave for the slash bass")
        names.insert(0, f"{chord.bass}{bass_octave}")

    result = m21.chord.Chord([to_pitch(name) for name in names])
    # C6 and Am7 share their tones. Keep the root the author wrote.
    result.root(to_pitch(root))
    return result


if __name__ == "__main__":
    assert from_pitch(to_pitch("C-1")) == "C-1"
    assert from_pitch(to_pitch("D♭4")) == "Db4"
    assert to_chord(theory.Chord.parse("C6"), root_octave=4).root().step == "C"

    written = theory.Chord.parse("G7/B")
    harmony = to_chord(written, root_octave=4, bass_octave=2)
    names = [from_pitch(p) for p in harmony.pitches]
    figure = m21.roman.romanNumeralFromChord(harmony, m21.key.Key("C")).figure
    assert names == ["B2", "G4", "B4", "D5", "F5"]
    assert figure == "V65"
    print(f"{written.symbol()} in C major: {' '.join(names)} → {figure}")
