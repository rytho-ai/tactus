# Check pitch and chord content

Three analyses cover pitch: `pyin` is a blind per-frame f0 track; `note_check` and
`pitch_class_fit` take the answer the work already has (notes, pitch-class sets) and
measure whether the sound agrees. `tactus listen pitch NAME --help` gives each one's
definitions, measured ranges and limits. Prefer the given-answer checks when the work knows
what it played: `pyin` is reliable on ordinary monophonic material but reads an octave
wrong, with high `voiced_prob`, when the fundamental is weak relative to the octave above
or a sub-octave layer is louder than the fundamental. Use `note_check` on the intended notes
to see which octave actually sounds. Nothing is graded; the numbers say where to listen.

```python
from tactus import timemap
from tactus.listen.analysis import pitch
```

## From the command line

Pass the notes or spans as JSON (seconds on the input's clock, end exclusive). Choose
the steady part of each note: starting after the attack and ending before the release
also keeps a neighbouring note out of the window.

```bash
tactus listen pitch pyin bass.wav --brief --json
tactus listen pitch note_check bass.wav --brief \
  --notes '[{"start_s": 0.55, "end_s": 1.4, "midi": 33}, {"start_s": 2.05, "end_s": 2.9, "midi": 36}]'
tactus listen pitch pitch_class_fit pad.wav --brief \
  --spans '[{"start_s": 0.1, "end_s": 1.9, "pitch_classes": [7, 10, 2, 5, 9]}]'
```

`midi` may be fractional (A4 = 69); `pitch_classes` are integers 0 to 11 with C = 0. Without
`--notes` or `--spans` the result is empty.

## From a work's own note list or time map

A work knows its notes. Put them on a lane of the time map (items may carry any JSON
fields; see [the time map](../../references/runtime.md#the-time-map-optional)) with a
`midi` field for a note and a `pitch_classes` field for a chord or scale, or build the
lists directly from the score the work rendered. This turns such a lane into the arguments,
trimming each item to skip its attack and release:

```python
def pitch_arguments(time_map, rate, output, lane, trim_s=0.05):
    """notes and spans for the pitch analyses from one map lane whose items carry pitch fields:
    `midi` (a note) for note_check, `pitch_classes` (0-11, C=0) for pitch_class_fit."""
    items = timemap.to_seconds(time_map, rate)["outputs"][output]["lanes"][lane]["items"]
    notes, spans = [], []
    for item in items:
        start, end = item["start"] + trim_s, item["end"] - trim_s  # skip the attack and release
        if end <= start:
            continue
        if "midi" in item:
            notes.append({"start_s": start, "end_s": end, "midi": item["midi"]})
        if "pitch_classes" in item:
            spans.append({"start_s": start, "end_s": end, "pitch_classes": item["pitch_classes"]})
    return notes, spans
```

Read the output's samples and call the analyses on the same output the lane describes:

```python
notes, spans = pitch_arguments(time_map, rate, "mix", "notes")
checked = pitch.note_check(audio, rate, notes=notes)
for note in checked["notes"]:
    print(note["midi"], note["sub_octave_db"], note["odd_minus_even_db"], note["cents"])
fit = pitch.pitch_class_fit(audio, rate, spans=spans)
for span in fit["spans"]:
    print(span["inside_share"], span["outside"][:2])
```

## Reading the numbers

- `sub_octave_db` near 0 dB or above says the octave below also sounds (a layer, or a lower
  neighbour inside the window); clean notes read far below −40 dB.
- `odd_minus_even_db` strongly negative says the sound is an octave above the label.
  It means little for tones whose even partials are naturally strong (electric bass reads
  about 0).
- `fundamental_db` far below 0 says the first partial is missing or weak; `cents` still
  measures the pitch from the other partials.
- `cents_body − cents_start` is a scoop or drift; each needs about four periods of the note.
- `inside_share` is the share of picked pitch salience inside the given classes and
  `outside` names the classes that took the rest. A note's own partials do not count as
  outside; a partial shared with a lower note can hide the upper note.
