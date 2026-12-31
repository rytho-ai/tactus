"""Native curves, graph lanes and explicit tails through the installed pinned fork."""

import numpy as np
import pedalboard
import pytest

from tactus import plugin as fx


@pytest.mark.parametrize("channels", [1, 2])
@pytest.mark.parametrize("buffer", [1, 31, 8192])
def test_source_curves_and_tail_match_direct_native_processing(channels, buffer):
    n, rate, tail = 257, 48000, 240
    x = np.random.default_rng(72).uniform(-0.1, 0.1, (n, channels)).astype(np.float32)
    if channels == 1:
        x = x[:, 0]
    original = x.copy()
    gain = np.linspace(-18, 0, n)
    saved = gain.copy()
    actual = fx.process(
        pedalboard.Gain(),
        x,
        rate,
        automation={"gain_db": gain},
        buffer_size=buffer,
        tail_seconds=tail / rate,
    )
    padded = np.pad(x, (0, tail) if channels == 1 else ((0, tail), (0, 0)))
    wanted = pedalboard.Gain()(
        padded,
        rate,
        buffer_size=buffer,
        automation={"gain_db": np.pad(gain, (0, tail), mode="edge")},
    )
    np.testing.assert_array_equal(actual, wanted)
    np.testing.assert_array_equal(x, original)
    np.testing.assert_array_equal(gain, saved)


@pytest.mark.parametrize("buffer", [1, 31, 8192])
def test_effect_instance_graph_curves_preserve_tail_and_candidate_isolation(buffer):
    n, rate = 257, 48000
    x = np.zeros((n, 2), np.float32)
    x[0] = [0.2, -0.1]
    curves = np.linspace(0.1, 0.8, n)
    gain = np.linspace(-12, -3, n)

    def create():
        reverb = pedalboard.Reverb(wet_level=0.5)
        level = pedalboard.Gain()
        return pedalboard.Pedalboard([reverb, level]), reverb, level

    board, reverb, level = create()
    actual = fx.process(
        board,
        x,
        rate,
        tail_seconds=0.1,
        buffer_size=buffer,
        automation={reverb: {"room_size": curves}, level: {"gain_db": gain}},
    )
    again = fx.process(
        board,
        x,
        rate,
        tail_seconds=0.1,
        buffer_size=buffer,
        automation={reverb: {"room_size": curves}, level: {"gain_db": gain}},
    )
    reference, r, g = create()
    expected = reference(
        np.pad(x, ((0, 4800), (0, 0))),
        rate,
        buffer_size=buffer,
        automation={
            r: {"room_size": np.pad(curves, (0, 4800), mode="edge")},
            g: {"gain_db": np.pad(gain, (0, 4800), mode="edge")},
        },
    )
    np.testing.assert_array_equal(actual, expected)
    np.testing.assert_array_equal(again, actual)


@pytest.mark.parametrize(
    "lane", [np.ones(4), np.ones((5, 1)), np.full(5, np.nan), np.ones(5, dtype=complex), [0] * 5]
)
def test_invalid_native_curves_fail_before_touching_plugin(lane):
    class Untouched:
        def __call__(self, *args, **kwargs):
            raise AssertionError("invalid curves must not reach DSP")

    with pytest.raises(ValueError):
        fx.process(Untouched(), np.ones(5), 48000, automation={"gain_db": lane})


def test_static_configuration_roundtrip_uses_direct_package_api(tmp_path):
    from pedalboard import configuration

    board = pedalboard.Pedalboard([pedalboard.Gain(gain_db=-6), pedalboard.Reverb(wet_level=0.1)])
    path = tmp_path / "effects.json"
    configuration.save(board, path, sample_rate=48000, num_channels=2)
    restored = configuration.load(path)
    x = np.random.default_rng(8).normal(0, 0.1, (257, 2)).astype(np.float32)
    np.testing.assert_array_equal(fx.process(board, x, 48000), fx.process(restored, x, 48000))


def test_native_minus_infinity_gain_endpoint_remains_available():
    x = np.full(257, 0.1, np.float32)
    curve = np.zeros(len(x))
    curve[:128] = -np.inf
    actual = fx.process(pedalboard.Gain(), x, 48000, automation={"gain_db": curve})
    expected = x.copy()
    expected[:128] = 0
    np.testing.assert_array_equal(actual, expected)


def test_instrument_native_preroll_preserves_transient_and_input_messages():
    import mido

    class Transient:
        calls = 0

        def __call__(
            self,
            notes,
            *,
            duration,
            sample_rate,
            num_channels,
            reset,
            compensate_latency,
            buffer_size,
            **kwargs,
        ):
            self.calls += 1
            assert reset and compensate_latency
            n = int(np.float32(duration) * np.float32(sample_rate))
            audio = np.zeros((num_channels, n), np.float32)
            audio[:, 0] = 0.9
            for data, time in notes:
                if data[0] == 0x90:
                    audio[:, round(time * sample_rate)] = 0.2
            return audio

    note = mido.Message("note_on", note=60, time=0.007)
    plugin = Transient()
    actual = fx.render_instrument(
        plugin,
        iter([note, (bytes([0x90, 61, 100]), -0.001)]),
        duration=0.1,
        sample_rate=1000,
        warmup_seconds=0.02,
        compensate_latency=True,
    )
    expected = np.zeros((100, 2), np.float32)
    expected[7] = 0.2
    np.testing.assert_array_equal(actual, expected)
    assert plugin.calls == 1 and note.time == 0.007


def test_subsample_instrument_clip_does_not_consume_midi_or_reset():
    class Untouched:
        def __call__(self, *args, **kwargs):
            raise AssertionError("zero-frame render must not reach DSP")

    def untouched_midi():
        raise AssertionError("zero-frame render must not consume MIDI")
        yield

    result = fx.render_instrument(
        Untouched(),
        untouched_midi(),
        duration=0.1 / 48000,
        sample_rate=48000,
        automation={"gain_db": np.empty(0)},
        compensate_latency=True,
    )
    assert result.shape == (0, 2)
