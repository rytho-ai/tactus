"""Public modal instrument and replaceable note stages."""

import numpy as np
import pytest

from tactus import instruments, synth

SR = 24000
NOTES = [(0, 40.5, 0.12, 0.76), (0.08, 65, 0.23, 0.62)]


def play(notes=NOTES, *, frames=SR, seed="take", **parts):
    return instruments.modal(notes, SR, frames=frames, seed=seed, **parts)


def test_default_voice_is_the_public_parts_and_keeps_seeded_polyphony():
    notes = NOTES.copy()
    audio = play(notes)
    assert notes == NOTES
    assert audio.shape == (SR, 2) and audio.dtype == np.float64
    assert np.isfinite(audio).all() and np.any(audio)
    assert not np.array_equal(audio, play(seed="new"))
    np.testing.assert_array_equal(audio[:1000], play(frames=1000))
    np.testing.assert_array_equal(
        audio,
        play(exciter=instruments.mallet(), resonator=instruments.plate(), body=instruments.body),
    )
    silent = (0, 40, 0.1, 0)
    np.testing.assert_allclose(audio, play([NOTES[0]]) + play([silent, NOTES[1]]))


def test_custom_stages_share_the_note_and_player_places_and_scales_once():
    seen = []

    def excite(note):
        seen.append(note)
        assert note.pitch == 69.25 and note.sample_rate == SR
        assert note.velocity == 0.5 and note.duration_s == 0.1
        assert note.tuned_hz == pytest.approx(446.4, rel=0.01)
        assert isinstance(note.rng, np.random.Generator)
        return np.ones(note.frames, dtype=np.float32)

    def ring(force, note):
        assert seen[0] is note
        return force * 3

    def stereo(mono, note):
        assert seen[0] is note
        return np.column_stack((mono, -mono))

    audio = play(
        [(1.5 / SR, 69.25, 0.1, 0.5), (0, 57, 0.1, 0), (4 / SR, 59, 0.1, 1)],
        frames=4,
        exciter=excite,
        resonator=ring,
        body=stereo,
    )
    assert len(seen) == 1
    np.testing.assert_array_equal(audio[:2], 0)
    np.testing.assert_allclose(audio[2:], np.array([[3, -3], [3, -3]]) * 0.5**1.17)


def test_same_mallet_drives_a_plate_and_a_plucked_string():
    soft = instruments.mallet(softness=0.82)

    def string(force, note):
        return synth.pluck(
            note.tuned_hz,
            note.sample_rate,
            excitation=force - force.mean(),
            frames=note.frames,
            decay_s=1.2,
        )

    plate = play(exciter=soft)
    wire = play(exciter=soft, resonator=string)
    assert np.any(wire) and not np.allclose(plate, wire)
    np.testing.assert_array_equal(plate, play(exciter=soft))
    assert not np.allclose(plate, play(exciter=soft, resonator=instruments.plate(glass=0)))


def test_soft_mallet_reduces_bright_attack_and_body_releases():
    def hit(softness):
        return play([(0, 42, 0.12, 1)], exciter=instruments.mallet(softness=softness))[:, 0]

    soft = hit(1)
    hard = hit(0)

    def bright_fraction(x):
        # Energy above 400 Hz during the first 50 ms of this low strike.
        power = np.abs(np.fft.rfft(x[:1200] * np.hanning(1200))) ** 2
        return power[20:].sum() / power.sum()

    assert bright_fraction(soft) < 0.7 * bright_fraction(hard)
    assert abs(soft[round(0.77 * SR) - 1]) < 0.0001
    assert np.max(np.abs(soft[SR // 2 :])) < 0.1 * np.max(np.abs(soft))
    assert not soft[round(0.77 * SR) :].any()


def test_plate_drops_out_of_band_modes_without_losing_the_fundamental():
    audio = instruments.modal([(0, 105, 0.1, 0.8)], 8000, frames=800, seed="high")
    power = abs(np.fft.rfft(audio[:, 0]))
    assert np.argmax(power) * 10 == pytest.approx(3520, abs=25)
    with pytest.raises(ValueError, match="Nyquist"):
        instruments.modal([(0, 110, 0.1, 1)], 8000, frames=1, seed="high")


@pytest.mark.parametrize("frames", [0, 1, 15])
def test_empty_and_short_deliveries(frames):
    assert play(frames=frames).shape == (frames, 2)
    np.testing.assert_array_equal(play([], frames=frames), np.zeros((frames, 2)))


@pytest.mark.parametrize("value", [-0.1, 1.1, True, np.inf, np.nan])
def test_invalid_parts_fail_at_configuration(value):
    with pytest.raises(ValueError, match="softness"):
        instruments.mallet(softness=value)
    with pytest.raises(ValueError, match="glass"):
        instruments.plate(glass=value)


@pytest.mark.parametrize(
    "event",
    [
        (-1, 60, 1, 1),
        (0, 128, 1, 1),
        (0, np.nan, 1, 1),
        (0, 60, 0, 1),
        (0, 60, 1, -0.1),
        (0, 60, 1, 1.1),
        (0, 60, 1),
    ],
)
def test_invalid_events(event):
    with pytest.raises(ValueError):
        play([event])


@pytest.mark.parametrize("stage", ["exciter", "resonator", "body"])
def test_reject_invalid_stages_before_mixing(stage):
    with pytest.raises(TypeError, match=stage):
        play([], **{stage: None})
    with pytest.raises(ValueError, match=stage):
        play(**{stage: lambda *args: np.zeros(1)})
    with pytest.raises(ValueError, match="finite"):
        play(**{stage: lambda *args: np.array([np.nan])})


def test_player_rejects_invalid_render_settings():
    with pytest.raises(TypeError, match="seed"):
        play(seed=0)
    with pytest.raises(ValueError, match="frames"):
        play(frames=-1)
    with pytest.raises(ValueError, match="sample_rate"):
        instruments.modal([], 0, frames=0, seed="none")


def test_soft_strike_still_drives_the_top_octave():
    # A long contact can cancel the fundamental when it spans several cycles.
    soft = instruments.mallet(softness=1)

    def energy(key):
        audio = play([(0, key, 0.15, 0.7)], frames=2400, exciter=soft)
        return np.mean(audio**2)

    assert energy(108) > 0.01 * energy(72)
