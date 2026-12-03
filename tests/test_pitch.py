"""pitch: blind pYIN tracking and given-answer note / pitch-class checks on synthetic signals."""

from __future__ import annotations

import inspect
import json
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from tactus import timemap
from tactus.cli import main
from tactus.listen.analysis import pitch, schema

SR = 44100


def hz(midi):
    return 440.0 * 2 ** ((np.asarray(midi, dtype=float) - 69) / 12)


def harmonic(midi, seconds=1.0, partials=(1, 2, 3, 4, 5, 6), amps=None, rate=SR, cents=0.0, phase=0):
    """Harmonic tone with 1/h amplitudes unless `amps` (by partial number) is given."""
    t = np.arange(round(seconds * rate)) / rate
    f0 = hz(midi + cents / 100)
    out = np.zeros_like(t)
    for h in partials:
        a = (amps or {}).get(h, 1.0 / h)
        out += a * np.sin(2 * np.pi * f0 * h * t + phase * h)
    return 0.3 * out


def cents_error(f0, midi):
    return 1200 * np.log2(np.asarray(f0) / hz(midi))


# --- pyin ---------------------------------------------------------------------------------


@pytest.mark.parametrize("midi", [36, 48, 69, 84])
@pytest.mark.parametrize("partials", [(1,), (1, 2, 3, 4, 5, 6)])
def test_pyin_tracks_sines_and_tones_in_four_registers(midi, partials):
    result = pitch.pyin(harmonic(midi, 1.0, partials), SR)
    voiced = np.array(result["voiced"])
    f0 = np.array(result["f0_hz"])
    assert result["voiced_share"] > 0.9
    assert abs(np.median(cents_error(f0[voiced], midi))) < 10
    assert result["median_midi"] == pytest.approx(midi, abs=0.1)
    assert np.isnan(f0[~voiced]).all()
    assert len(result["times_s"]) == len(f0) == len(result["midi"]) == len(result["voiced_prob"])
    assert result["times_s"][:2] == [0.0, 256 / SR]


def test_pyin_follows_vibrato_around_a4():
    t = np.arange(2 * SR) / SR
    vibrato = 69 + 0.30 * np.sin(2 * np.pi * 5 * t)  # +-30 cents at 5 Hz
    phase = 2 * np.pi * np.cumsum(hz(vibrato)) / SR
    audio = 0.3 * (np.sin(phase) + 0.5 * np.sin(2 * phase) + 0.33 * np.sin(3 * phase))
    result = pitch.pyin(audio, SR)
    voiced = np.array(result["voiced"])
    midi = np.array(result["midi"])
    centres = np.array(result["times_s"])
    truth = 69 + 0.30 * np.sin(2 * np.pi * 5 * centres)
    assert result["voiced_share"] > 0.9
    assert abs(np.nanmedian(midi) - 69) < 0.1
    interior = voiced & (centres > 0.2) & (centres < 1.8)
    assert np.median(np.abs(midi[interior] - truth[interior])) < 0.15
    assert np.nanmax(midi) - np.nanmin(midi) > 0.3  # the swing is visible


def test_pyin_follows_a_glide():
    t = np.arange(2 * SR) / SR
    midi_true = 48 + 12 * t / 2  # one octave in two seconds
    phase = 2 * np.pi * np.cumsum(hz(midi_true)) / SR
    audio = 0.3 * (np.sin(phase) + 0.5 * np.sin(2 * phase))
    result = pitch.pyin(audio, SR)
    voiced = np.array(result["voiced"])
    centres = np.array(result["times_s"])
    midi = np.array(result["midi"])
    interior = voiced & (centres > 0.15) & (centres < 1.85)
    assert result["voiced_share"] > 0.9
    assert np.median(np.abs(midi[interior] - (48 + 6 * centres[interior]))) < 0.2


def test_pyin_silence_is_unvoiced_with_nan_values():
    result = pitch.pyin(np.zeros(SR), SR)
    assert result["voiced_share"] == 0.0
    assert result["median_midi"] is None
    assert np.isnan(result["f0_hz"]).all() and np.isnan(result["midi"]).all()
    assert not any(result["voiced"])


def test_pyin_sums_stereo_and_leaves_input_unchanged():
    mono = harmonic(57, 0.8)
    stereo = np.column_stack([mono / 2, mono / 2])
    before = stereo.copy()
    a, b = pitch.pyin(mono, SR), pitch.pyin(stereo, SR)
    np.testing.assert_array_equal(stereo, before)
    np.testing.assert_allclose(a["f0_hz"], b["f0_hz"], equal_nan=True)


def test_pyin_reports_parameters_used_and_validates_them():
    result = pitch.pyin(harmonic(60, 0.5), SR, fmin=60.0, hop=512)
    assert result["fmin_hz"] == 60.0 and result["hop_samples"] == 512
    assert result["times_s"][1] == 512 / SR
    schema.validate(result)
    for kwargs in ({"fmin": 0}, {"fmax": SR}, {"fmin": 3000}, {"frame_length": 512}, {"hop": 0},
                   {"resolution": 0.0001}, {"switch_prob": 1.0}, {"max_transition_rate": -1}):
        with pytest.raises(ValueError):
            pitch.pyin(harmonic(60, 0.5), SR, **kwargs)


# --- note_check ---------------------------------------------------------------------------


def check(audio, midi, start=0.1, end=0.9, **kwargs):
    result = pitch.note_check(audio, SR, notes=[{"start_s": start, "end_s": end, "midi": midi}], **kwargs)
    [note] = result["notes"]
    return note


def test_clean_harmonic_tone_has_no_sub_octave_and_odd_partials_dominate():
    note = check(harmonic(45, partials=range(1, 9)), 45)
    assert note["sub_octave_db"] < -40
    assert note["odd_minus_even_db"] > 0
    assert abs(note["cents"]) < 3
    assert note["start_s"] == pytest.approx(0.1, abs=1 / SR) and note["midi"] == 45
    assert "verdict" not in note and "ok" not in note


def test_missing_fundamental_is_visible_and_pitch_stays_correct():
    audio = harmonic(45, partials=range(2, 9), amps={h: 1.0 / h for h in range(2, 9)})
    note = check(audio, 45)
    assert note["fundamental_db"] < -60
    assert abs(note["cents"]) < 3


def test_louder_sub_octave_layer_is_reported():
    audio = harmonic(45, partials=range(1, 9)) + 3 * harmonic(33, partials=range(1, 9))
    note = check(audio, 45)
    assert note["sub_octave_db"] > -6


def test_checking_an_octave_too_low_flips_odd_minus_even_negative():
    audio = harmonic(57, partials=range(1, 9))  # a real A3
    right = check(audio, 57)
    wrong = check(audio, 45)  # labelled an octave low
    assert right["odd_minus_even_db"] > 0
    assert wrong["odd_minus_even_db"] < -20


def test_a_sharp_tone_reports_its_offset_in_cents():
    note = check(harmonic(57, cents=22.0, partials=range(1, 9)), 57)
    assert note["cents"] == pytest.approx(22.0, abs=3)


def test_scoop_into_the_note_shows_as_drift():
    t = np.arange(SR) / SR
    scoop = 57 - 0.5 * np.clip(1 - t / 0.3, 0, 1)  # starts 50 cents flat, settles in 0.3 s
    phase = 2 * np.pi * np.cumsum(hz(scoop)) / SR
    audio = 0.3 * sum(np.sin(h * phase) / h for h in range(1, 7))
    note = check(audio, 57, start=0.0, end=0.9)
    assert note["cents_body"] - note["cents_start"] > 20
    assert abs(note["cents_body"]) < 10


def test_short_windows_have_no_drift_and_silence_has_no_cents():
    short = check(harmonic(45, 0.2), 45, start=0.0, end=0.04)  # under 4 periods per sub-window
    assert np.isnan(short["cents_start"]) and np.isnan(short["cents_body"])
    quiet = check(np.zeros(SR), 57)
    assert np.isnan(quiet["cents"])


def test_note_check_validates_notes_and_empty_input_gives_no_records():
    audio = harmonic(57, 0.5)
    assert pitch.note_check(audio, SR)["notes"] == []
    for notes in ([{"start_s": 0.1, "end_s": 0.1, "midi": 57}], [{"start_s": 0, "end_s": 9, "midi": 57}],
                  [{"start_s": 0, "end_s": 0.2}], [{"start_s": 0, "end_s": 0.2, "midi": float("nan")}],
                  "not a list", [3]):
        with pytest.raises(ValueError):
            pitch.note_check(audio, SR, notes=notes)
    with pytest.raises(ValueError):
        pitch.note_check(audio, SR, notes=[{"start_s": 0, "end_s": 0.2, "midi": 57}], harmonics=1)


def test_note_check_result_matches_its_schema():
    result = pitch.note_check(
        harmonic(57, 0.6), SR, notes=[{"start_s": 0.05, "end_s": 0.5, "midi": 57}]
    )
    schema.validate(json.loads(json.dumps({**result, "notes": [
        {k: (None if isinstance(v, float) and np.isnan(v) else v) for k, v in n.items()}
        for n in result["notes"]
    ]})))


# --- pitch_class_fit ----------------------------------------------------------------------

GM9 = [(43, 1.0), (65, 0.6), (69, 0.6), (70, 0.6), (74, 0.6)]  # G bass over F A Bb D
GM9_CLASSES = [7, 5, 9, 10, 2]


def voicing(notes, seconds=1.0):
    return sum(a * harmonic(m, seconds, partials=range(1, 9)) for m, a in notes)


def fit(audio, classes, **kwargs):
    result = pitch.pitch_class_fit(
        audio, SR, spans=[{"start_s": 0.1, "end_s": 0.9, "pitch_classes": classes}], **kwargs
    )
    [span] = result["spans"]
    return span


def test_chord_is_inside_its_own_pitch_classes():
    span = fit(voicing(GM9), GM9_CLASSES)
    assert span["inside_share"] > 0.9
    # The bass's 6th partial sits on D4, so D can hide behind it; the others are found.
    assert {p["pitch_class"] for p in span["pitches"]} >= {7, 5, 9, 10}


def test_an_added_outside_note_appears_in_outside():
    span = fit(voicing(GM9 + [(64, 0.6)]), GM9_CLASSES)  # E4
    outside = {o["pitch_class"]: o["share"] for o in span["outside"]}
    assert outside.get(4, 0) > 0.05
    assert span["inside_share"] < 0.95
    assert [o["share"] for o in span["outside"]] == sorted(
        (o["share"] for o in span["outside"]), reverse=True
    )


@pytest.mark.parametrize("midi", [38, 50, 62])
def test_one_harmonic_note_does_not_count_its_partials_as_outside(midi):
    span = fit(harmonic(midi, partials=range(1, 9)), [2])
    assert span["inside_share"] >= 0.9
    assert span["pitches"][0]["midi"] == midi
    assert sum(o["share"] for o in span["outside"]) < 0.1


def test_silence_has_no_pitches_and_no_share():
    span = fit(np.zeros(SR), [2])
    assert span["pitches"] == [] and span["inside_share"] is None and span["outside"] == []


def test_pitch_class_fit_validates_spans_and_empty_input_gives_no_records():
    audio = harmonic(50, 0.5)
    assert pitch.pitch_class_fit(audio, SR)["spans"] == []
    for spans in ([{"start_s": 0, "end_s": 0.3, "pitch_classes": [12]}],
                  [{"start_s": 0, "end_s": 0.3, "pitch_classes": "D"}],
                  [{"start_s": 0, "end_s": 0.3}], [{"start_s": 0.3, "end_s": 0.1, "pitch_classes": [2]}]):
        with pytest.raises(ValueError):
            pitch.pitch_class_fit(audio, SR, spans=spans)
    with pytest.raises(ValueError):
        pitch.pitch_class_fit(audio, SR, fmin=100, fmax=50)


# --- CLI ----------------------------------------------------------------------------------


def test_cli_note_check_accepts_notes_as_json(tmp_path, capsys):
    wav = tmp_path / "a.wav"
    sf.write(wav, harmonic(57, 0.6), SR, subtype="PCM_24")
    notes = json.dumps([{"start_s": 0.05, "end_s": 0.5, "midi": 57}])
    assert main(["analyze", "pitch", "note_check", str(wav), "--notes", notes, "--brief"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["analysis"] == "pitch.note_check"
    assert abs(report["result"]["notes"][0]["cents"]) < 3


def test_cli_pyin_json_nulls_unvoiced_frames(tmp_path, capsys):
    wav = tmp_path / "s.wav"
    sf.write(wav, np.zeros(SR // 2), SR, subtype="PCM_24")
    assert main(["analyze", "pitch", "pyin", str(wav), "--json", "--brief"]) == 0
    [report] = json.loads(capsys.readouterr().out)
    assert report["result"]["voiced_share"] == 0.0
    assert set(report["result"]["f0_hz"]) == {None}


# --- documented map recipe ----------------------------------------------------------------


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


def test_documented_pitch_recipe_is_the_tested_one():
    text = (Path(__file__).resolve().parents[1] / "skills/listen/references/pitch.md").read_text(encoding="utf-8")
    assert inspect.getsource(pitch_arguments) in text


def test_lane_items_become_note_check_and_pitch_class_fit_arguments():
    audio = np.concatenate([harmonic(45, 1.0, partials=range(1, 9)), voicing(GM9)])
    lane = {"kind": "spans", "items": [
        {"start": 0, "end": SR, "midi": 45, "label": "bass"},
        {"start": SR, "end": 2 * SR, "pitch_classes": GM9_CLASSES, "label": "Gm9"},
    ]}
    time_map = {"outputs": {"mix": {"lanes": {"notes": lane}}}}
    notes, spans = pitch_arguments(time_map, SR, "mix", "notes")
    assert notes == [{"start_s": 0.05, "end_s": 0.95, "midi": 45}]
    assert spans[0]["start_s"] == pytest.approx(1.05) and spans[0]["pitch_classes"] == GM9_CLASSES
    assert abs(pitch.note_check(audio, SR, notes=notes)["notes"][0]["cents"]) < 3
    assert pitch.pitch_class_fit(audio, SR, spans=spans)["spans"][0]["inside_share"] > 0.9


# --- reference ----------------------------------------------------------------------------


def _reference_signals():
    t = np.arange(2 * SR // 2) / (SR // 2)
    rate = SR // 2
    glide = 0.3 * np.sin(2 * np.pi * np.cumsum(hz(48 + 6 * t)) / rate)
    tone = harmonic(60, 1.0, partials=range(1, 7), rate=rate)
    return rate, [tone, glide + 0.15 * np.sin(2 * np.pi * np.cumsum(2 * hz(48 + 6 * t)) / rate)]


@pytest.mark.reference
def test_pyin_agrees_with_librosa(librosa):
    rate, signals = _reference_signals()
    for audio in signals:
        ours = pitch.pyin(audio, rate)
        f0, voiced, _ = librosa.pyin(
            audio.astype(np.float32), fmin=40.0, fmax=2000.0, sr=rate, frame_length=4096, hop_length=256
        )
        both = np.array(ours["voiced"]) & voiced
        assert both.sum() > 20
        difference = 1200 * np.log2(np.array(ours["f0_hz"])[both] / f0[both])
        assert np.median(np.abs(difference)) < 15
