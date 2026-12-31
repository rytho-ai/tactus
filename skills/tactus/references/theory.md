# Write pitches and chord symbols

Use `tactus.theory` for written music. The author chooses the octave, voicing,
timing and performance. For measurements from audio, use `tactus.listen`.

## From a symbol to playable notes

```python
from tactus import theory, timing

chord = theory.Chord.parse("Fmaj9/A")
assert (chord.root, chord.quality, chord.bass) == ("F", "maj9", "A")

# Play the written bass separately and arpeggiate the upper notes from F3.
bass_key = theory.midi(chord.bass + "2")
names = [theory.transpose(chord.root + "3", i) for i in chord.intervals]
assert names == ["F3", "A3", "C4", "E4", "G4"]
keys = [theory.midi(n) for n in names]
events = timing.steps.notes([1] * len(keys), keys, bpm=100)
assert [e[1] for e in events] == [53, 57, 60, 64, 67]

assert chord.replace(bass=None).symbol() == "Fmaj9"
assert chord.transpose("M2").symbol() == "Gmaj9/B"
assert chord.symbol() == "Fmaj9/A"
```

`Chord.parse(text, local=...)` reads an uppercase root, a known suffix and
an optional final slash pitch. In `D6/9/F♯`, the first slash belongs to the
quality. In `C/D`, D is a separate bass even though the C triad has no D.
A missing bass is `None`. A chord symbol carries no octave. You can also
write `theory.Chord("F", "maj9", "A")` directly.

`replace(root=..., quality=..., bass=...)` and `transpose(interval)` return
new values. Omit a field to keep it. Transposition moves both root and bass.
`symbol()` uses ASCII accidentals, the canonical quality and an empty suffix
for a major triad. Keep the original text alongside it to preserve typography.
Malformed symbols and unknown suffixes raise `ValueError`. The parser accepts
catalog entries and aliases, including `7b9`, `7b9#9`, `Δ7`, `ø7`, `-7` and
`69`. Arbitrary alterations, chord guesses and automatic voicing are outside
this grammar.

## Read and extend the vocabulary

The four read-only mappings allow normal indexing and iteration. Inspect
`tuple(theory.chords)` or `tuple(theory.scales)` for the supported keys.

| Table | Keys | Values |
|---|---|---|
| `notes` | Spelled pitch classes from double flats to double sharps | Pitch class, C = 0 through B = 11 |
| `intervals` | Spelled intervals from unison through fifteenth | Signed semitone offsets |
| `chords` | Chord qualities such as `major`, `m`, `maj7` and `m9` | Ordered interval tuples, including extensions |
| `scales` | Scale names such as `dorian`, `natural_minor` and `melodic_minor` | Ascending interval tuples without the repeated octave |

`canonical(kind, text)` normalizes spelling within one category. Unknown
terms raise `KeyError`. Chord and interval case matters. Keep the kind with
the name when mixing categories. Deduplicate vocabulary entries only. Order
and repeated notes in a performance or formula are meaningful.

```python
from tactus import theory

assert theory.canonical("chord", "M7") == "maj7"
assert theory.canonical("interval", "M7") == "M7"
assert theory.canonical("interval", "major third") == "M3"
assert theory.canonical("note", "D♭4") == "Db4"
assert theory.canonical("scale", "Dorian") == "dorian"

local = {"glass": (*theory.chords["m"], "A4", "M9")}
chord = theory.Chord.parse("Cglass", local=local)
assert chord.intervals == ("P1", "m3", "P5", "A4", "M9")
assert chord.transpose("M2").symbol() == "Dglass"
```

Keep custom definitions with the work. Each chord snapshots its local table,
including entries that a later edit might use. Use a nonempty list or tuple
of string labels per suffix. Custom labels can be interpreted by your own
code. Built-in pitch arithmetic expects standard interval spellings.
Local suffixes accept ASCII letters, digits and `()+#_-`. They cannot shadow
a built-in or alias, contain a slash, or start with `b` or `#` because an
accidental there belongs to the root. For example, `Cb7` means C-flat dominant
seventh. Use a different suffix or keep an arbitrary formula as Python data.

## Keep spelling until playback

`transpose(name, interval)` keeps the octave if supplied. Use `-M3` for a
descending major third. `distance(start, end)` reads the direction and compound
distance between two registered notes. For two octave-free pitch classes it
counts forward by letter, so `B` to `C` is a minor second. Mixing registered
and unregistered notes raises `ValueError`. Pitch math can spell more than
two accidentals and intervals beyond the lookup tables.

```python
from tactus import theory

assert theory.transpose("Ab3", "m3") == "Cb4"
assert theory.distance("C4", "D#4") == "A2"
assert theory.distance("C4", "Eb4") == "m3"
assert theory.midi("Cb4") == theory.midi("B3") == 59
```

`midi(name)` requires an octave, with C4 = 60. Missing octaves and results
outside 0–127 raise `ValueError`. A MIDI key alone cannot recover the intended
spelling. To use a different tuning, keep the interval labels and map them
to ratios or steps in your own Python code before playback.

## Analyze written harmony with music21

Copy the [music21 example](../examples/music21_harmony.py) into a work or run
it from the Tactus checkout with music21 available just for this command.

```bash
uv run --with music21 python skills/tactus/examples/music21_harmony.py
```

The example expands `G7/B` and asks music21 for its Roman numeral in C major.
It passes the written root explicitly and keeps flats separate from negative
octaves. The helpers belong to the example. If you already have a voicing,
pass its notes through `to_pitch` in order and set the chord's root explicitly
to preserve omitted and doubled notes.
