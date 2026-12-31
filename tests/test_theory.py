"""Theory contracts at the public Python boundary."""

import pytest

from tactus import theory


def test_vocabulary_separates_identity_from_spelling_and_formula():
    assert theory.canonical("chord", "M7") == theory.canonical("chord", "Δ7") == "maj7"
    assert theory.canonical("interval", "M7") == "M7"
    assert theory.canonical("chord", "m7") == "m7"
    assert theory.canonical("scale", "Dorian") == "dorian"
    assert theory.chords["maj7"] == ("P1", "M3", "P5", "M7")
    assert theory.scales["dorian"] == ("P1", "M2", "m3", "P4", "P5", "M6", "m7")
    assert theory.scales["major"] == theory.scales["ionian"]
    assert theory.canonical("scale", "Ionian") != theory.canonical("scale", "major")
    for kind, text in [("chord", "MAJ7"), ("scale", "Δ7"), ("unknown", "major")]:
        with pytest.raises(KeyError):
            theory.canonical(kind, text)


def test_spelled_vocabulary_preserves_enharmonics_and_register():
    assert theory.canonical("note", "D♭4") == "Db4"
    assert theory.canonical("note", "C♯4") == "C#4"
    assert theory.notes["Db"] == theory.notes["C#"] == 1
    assert theory.canonical("interval", "3M") == "M3"
    assert theory.canonical("interval", "major third") == "M3"
    assert theory.intervals["A4"] == theory.intervals["d5"] == 6
    assert theory.intervals["M9"] == 14
    for kind, name in [("interval", "P3"), ("interval", "M5"), ("note", "Gb#")]:
        with pytest.raises(KeyError):
            theory.canonical(kind, name)


@pytest.mark.parametrize(
    "root, label, target",
    [
        ("Ab3", "m3", "Cb4"),
        ("C4", "A2", "D#4"),
        ("C4", "m3", "Eb4"),
        ("C4", "M9", "D5"),
        ("B3", "A5", "F##4"),
        ("Cb4", "d5", "Gbb4"),
        ("D4", "-M3", "Bb3"),
        ("C4", "-P8", "C3"),
        ("C-1", "P8", "C0"),
        ("B#", "m2", "C#"),
        ("F#", "A4", "B#"),
        ("Bb", "P5", "F"),
    ],
)
def test_spelled_intervals_round_trip(root, label, target):
    assert theory.transpose(root, label) == target
    assert theory.distance(root, target) == label


def test_midi_uses_written_register_and_preserves_key_boundaries():
    assert theory.midi("Cb4") == theory.midi("B3") == 59
    assert theory.midi("B♯3") == 60
    assert theory.midi("C-1") == 0
    assert theory.midi("G9") == 127
    for name in ["C", "H4", "G#9", "Cb-1", "C4/E"]:
        with pytest.raises(ValueError):
            theory.midi(name)
    with pytest.raises(ValueError):
        theory.distance("Ab", "Cb4")
    with pytest.raises(ValueError):
        theory.transpose("Bb", "P3")


@pytest.mark.parametrize(
    "text, root, quality, bass, normalized",
    [
        ("C", "C", "major", None, "C"),
        ("C/E", "C", "major", "E", "C/E"),
        ("C/D", "C", "major", "D", "C/D"),
        ("Fmaj9/A", "F", "maj9", "A", "Fmaj9/A"),
        ("D6/9/F♯", "D", "6/9", "F#", "D6/9/F#"),
        ("D69", "D", "6/9", None, "D6/9"),
        ("G7♭9♯9/B", "G", "7b9#9", "B", "G7b9#9/B"),
        ("D♭Δ7/A♭", "Db", "maj7", "Ab", "Dbmaj7/Ab"),
        ("Bø7", "B", "m7b5", None, "Bm7b5"),
    ],
)
def test_chord_symbols_keep_bass_separate_from_quality(text, root, quality, bass, normalized):
    chord = theory.Chord.parse(text)
    assert (chord.root, chord.quality, chord.bass) == (root, quality, bass)
    assert chord.symbol() == normalized
    assert theory.Chord.parse(normalized) == chord
    assert chord.intervals == theory.chords[quality]


def test_editing_and_transposition_preserve_the_original():
    chord = theory.Chord.parse("D6/9/F♯")
    assert chord.transpose("m3").symbol() == "F6/9/A"
    assert chord.replace(bass=None).symbol() == "D6/9"
    assert chord.replace(quality="Δ7").symbol() == "Dmaj7/F#"
    assert chord.replace(root="E♭", bass="G").symbol() == "Eb6/9/G"
    assert chord.symbol() == "D6/9/F#"
    with pytest.raises(AttributeError):
        chord.bass = "A"
    with pytest.raises(ValueError):
        chord.replace(quality="invented")


def test_local_formulas_belong_to_the_work():
    local = {"glass": ("P1", "m3", "A4", "M9", "m3"), "q2": ("M2", "P5")}
    chord = theory.Chord.parse("D♭glass/F", local=local)
    local.clear()
    assert chord.intervals == ("P1", "m3", "A4", "M9", "m3")
    assert chord.transpose("M3").symbol() == "Fglass/A"
    assert chord.replace(quality="q2").intervals == ("M2", "P5")
    assert chord.replace(quality="m").intervals == theory.chords["m"]
    assert "glass" not in theory.chords
    with pytest.raises(ValueError):
        theory.Chord.parse("Dglass")
    for quality in ["m7", "Δ7", "b7", "#9", "bad/name", "", "two words"]:
        with pytest.raises(ValueError):
            theory.Chord.parse("C", local={quality: ("P1",)})


def test_catalog_round_trips_and_does_not_leak_edits_across_works():
    for quality, formula in theory.chords.items():
        chord = theory.Chord("C#", quality, "Eb")
        assert theory.Chord.parse(chord.symbol()) == chord
        assert all(i in theory.intervals for i in formula)
    for formula in theory.scales.values():
        assert all(i in theory.intervals for i in formula)
    for table in (theory.notes, theory.intervals, theory.chords, theory.scales):
        with pytest.raises(TypeError):
            table["new"] = ()


def test_chord_intervals_reach_timing_in_the_authored_order():
    from tactus import timing

    chord = theory.Chord.parse("G7b9#9/B")
    names = [theory.transpose(chord.root + "3", i) for i in chord.intervals]
    assert names == ["G3", "B3", "D4", "F4", "Ab4", "A#4"]
    events = timing.steps.notes([1] * len(names), [theory.midi(n) for n in names], bpm=120)
    assert [e[1] for e in events] == [55, 59, 62, 65, 68, 70]


@pytest.mark.parametrize(
    "text",
    [
        "",
        "H7",
        " C",
        "Cunknown",
        "C7/",
        "C//E",
        "D6/9/A/C",
        "C/B7",
        "CΔ7?",
        "D6/10",
    ],
)
def test_bad_symbols_never_fall_back_to_a_major_triad(text):
    with pytest.raises(ValueError):
        theory.Chord.parse(text)


def test_custom_intervals_have_a_stable_order():
    for bad in ["m3", {"P1", "P5"}, {}, ["P1", 7]]:
        with pytest.raises(ValueError):
            theory.Chord.parse("Cglass", local={"glass": bad})


def test_unicode_accidentals_mean_the_same_when_parsing_and_editing_local_symbols():
    local = {"q#": ("P1", "A4")}
    chord = theory.Chord.parse("Cq♯", local=local)
    assert chord.symbol() == "Cq#"
    assert theory.Chord.parse("C", local=local).replace(quality="q♯") == chord
