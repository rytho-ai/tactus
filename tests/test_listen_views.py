"""Exercise listening views through the public namespace on known signals."""

import runpy
from pathlib import Path

import numpy as np
import pytest

from tactus import listen
from tactus.listen import views

RATE = 16000


def test_band_selectivity_and_composition():
    t = np.arange(RATE) / RATE
    tones = np.column_stack((np.sin(2 * np.pi * 60 * t), np.sin(2 * np.pi * 7100 * t)))
    lows = views.lowpass(tones, RATE, cutoff_hz=150)
    highs = views.highpass(tones, RATE, cutoff_hz=6000)
    assert np.std(lows[1000:, 0]) > 0.67
    assert np.std(highs[1000:, 1]) > 0.67
    assert np.std(lows[1000:, 1]) < 0.001
    assert np.std(highs[1000:, 0]) < 0.001
    assert views.lowpass(views.mid(tones, RATE), RATE, cutoff_hz=150).shape == tones.shape


def test_side_is_dual_mono_and_cancels_center_without_integer_overflow():
    x = np.array([[120, 120], [120, -120], [-120, 120]], dtype=np.int8)
    np.testing.assert_array_equal(views.side(x, RATE), [[0, 0], [120, 120], [-120, -120]])
    for mono in (x[:, 0], x[:, :1], np.zeros((3, 3))):
        with pytest.raises(ValueError, match="stereo"):
            views.side(mono, RATE)


@pytest.fixture(scope="module")
def estimates():
    path = Path(__file__).parents[1] / "skills/listen/examples/estimated_views.py"
    return runpy.run_path(str(path))["estimates"]


def test_estimates_are_project_local(estimates):
    assert estimates.names() == ("percussive", "harmonic", "attacks")
    assert not any(hasattr(views, name) for name in estimates.names())
    assert views.ViewRegistry().names() == ()
    assert estimates.describe("attacks")["options"] == {"duration_ms": 20}


def test_harmonic_and_percussive_separate_and_reconstruct_across_blocks(estimates):
    # Place an out-of-phase hit at a block boundary and leave an uneven final block.
    tone = 0.4 * np.sin(2 * np.pi * 500 * np.arange(131073) / RATE)
    x = np.column_stack((tone, tone))
    hits = [8000, 65536, 130000]
    x[hits] += [1.0, -1.0]
    p = estimates.render("percussive", x, None, RATE)
    h = estimates.render("harmonic", x, None, RATE)
    np.testing.assert_allclose(p + h, x, atol=1e-12)
    assert np.max(np.abs(p[20000:50000])) < 0.01
    np.testing.assert_allclose(p[hits], np.tile([1, -1], (3, 1)), atol=0.08)
    np.testing.assert_allclose(h[hits, 0], tone[hits], atol=0.08)
    # Recompute the join as the interior of a hop-aligned shorter clip.
    local = estimates.render("percussive", x[57344:73728], None, RATE)
    np.testing.assert_allclose(p[64512:66560], local[7168:9216], atol=1e-12)


@pytest.mark.parametrize("sr", [8000, 44100, 48000, 96000])
def test_attacks_preserve_edges_and_off_grid_hits_in_opposite_channels(sr, estimates):
    x = np.zeros((sr, 2))
    x[[0, sr // 3 + 123, sr - 1]] = [1, -1]
    np.testing.assert_array_equal(estimates.render("attacks", x, None, sr, duration_ms=5), x)


def test_attacks_limit_sustain_and_follow_duration(estimates):
    x = np.zeros(RATE)
    x[4000:12000] = 0.5
    short = estimates.render("attacks", x, None, RATE, duration_ms=10)
    long = estimates.render("attacks", x, None, RATE)
    assert short[4000] == long[4000] == 0.5
    assert short[4200] == 0 and long[4200] == 0.5
    assert not long[4600:11500].any()


@pytest.mark.parametrize("frames", [0, 1, 333])
@pytest.mark.parametrize(
    "name", [n for n in views.__all__ if n not in {"ViewRegistry", "trim", "tempo", "speed"}]
)
def test_layout_silence_and_validation(name, frames):
    assert listen.views is views
    fn = getattr(views, name)
    kw = {}
    if name in ("lowpass", "highpass"):
        kw["cutoff_hz"] = 200
    if name in ("peak", "low_shelf", "high_shelf", "bandpass", "notch"):
        kw["frequency_hz"] = 200
    if name in ("peak", "low_shelf", "high_shelf"):
        kw["gain_db"] = -3
    changes_duration = name in ("stretch", "varispeed")
    if changes_duration:
        kw["speed"] = 0.75
    if name == "difference":
        kw["reference"] = np.zeros((frames, 2))
    for shape in (
        [(frames, 2)]
        if name in ("left", "right", "mid", "side", "difference")
        else [(frames,), (frames, 1), (frames, 2)]
    ):
        x = np.zeros(shape, dtype=np.float32)
        x.setflags(write=False)
        y = fn(x, RATE, **kw)
        expected_frames = {0: 0, 1: 2, 333: 444}[frames] if changes_duration else frames
        expected_shape = (expected_frames, *shape[1:])
        assert y.shape == expected_shape and y.dtype == np.float64
        assert not np.shares_memory(x, y) and not y.any()
    with pytest.raises(ValueError):
        fn(np.zeros((8, 2)), 0, **kw)
    with pytest.raises(ValueError):
        fn(np.array([[np.inf, 0]]), RATE, **kw)


@pytest.mark.parametrize("bad", [0, -1, np.inf, np.nan, True])
def test_invalid_parameters(bad, estimates):
    x = np.zeros(512)
    with pytest.raises(ValueError):
        estimates.render("attacks", x, None, RATE, duration_ms=bad)
    for playback in (views.stretch, views.varispeed):
        with pytest.raises(ValueError):
            playback(x, RATE, speed=bad)
    for fn in (views.lowpass, views.highpass):
        with pytest.raises(ValueError):
            fn(x, RATE, cutoff_hz=bad)
        with pytest.raises(ValueError):
            fn(x, RATE, cutoff_hz=RATE / 2)


def test_channel_monitoring_and_nulls():
    x = np.array([[1, 1], [1, -1], [1, 0], [0, 2]], dtype=float)
    mid = views.mid(x, RATE)
    side = views.side(x, RATE)
    np.testing.assert_array_equal(mid, views.mono(x, RATE))
    np.testing.assert_array_equal(mid + side, views.left(x, RATE))
    np.testing.assert_array_equal(mid - side, views.right(x, RATE))
    np.testing.assert_array_equal(views.left(x, RATE), x[:, [0, 0]])
    np.testing.assert_array_equal(views.right(x, RATE), x[:, [1, 1]])
    np.testing.assert_array_equal(views.mono([[1, 2, 6]], RATE), [[3, 3, 3]])
    for fn in (views.mid, views.side, views.left, views.right):
        with pytest.raises(ValueError, match="stereo"):
            fn(np.ones(4), RATE)


def test_subtraction_keeps_polarity_and_refuses_broadcasting():
    x = np.array([[127, -128], [12, 44]], dtype=np.int8)
    ref = x[::-1]
    np.testing.assert_array_equal(
        views.difference(x, RATE, reference=ref), [[115, -172], [-115, 172]]
    )
    np.testing.assert_array_equal(views.difference(x, RATE, reference=x), np.zeros_like(x))
    for bad in (x[0], x[:1], x[:, :1], x * np.nan):
        with pytest.raises(ValueError):
            views.difference(x, RATE, reference=bad)


def test_reverse_and_varispeed_preserve_channel_order():
    x = np.arange(10).reshape(5, 2)
    np.testing.assert_array_equal(views.reverse(x, RATE), x[::-1])
    np.testing.assert_array_equal(views.varispeed(x, RATE, speed=1), x)
    np.testing.assert_array_equal(
        views.varispeed(x, RATE, speed=0.5),
        [[0, 1], [1, 2], [2, 3], [3, 4], [4, 5], [5, 6], [6, 7], [7, 8], [8, 9], [8, 9]],
    )
    np.testing.assert_array_equal(
        views.varispeed(x, RATE, speed=2), [[0, 1], [4, 5], [8, 9]]
    )


def test_varispeed_plays_the_whole_clip_at_half_speed():
    x = np.array([1, 3, 5, 7], dtype=np.float64)
    np.testing.assert_array_equal(
        views.varispeed(x, RATE, speed=0.5), [1, 2, 3, 4, 5, 6, 7, 7]
    )


@pytest.mark.parametrize("speed", [np.nextafter(0.0, 1.0), 1e-20, 1e-18])
@pytest.mark.parametrize("playback", [views.stretch, views.varispeed])
def test_playback_rejects_nonrepresentable_output_sizes(speed, playback):
    with pytest.raises(ValueError, match="output.*large"):
        playback(np.ones((4, 2)), RATE, speed=speed)


@pytest.mark.parametrize("frames, speed, expected", [(29, 0.29, 100), (7, 0.7, 10)])
@pytest.mark.parametrize("playback", [views.stretch, views.varispeed])
def test_playback_avoids_an_extra_frame_at_integer_duration(frames, speed, expected, playback):
    assert playback(np.ones(frames), RATE, speed=speed).shape == (expected,)


@pytest.mark.parametrize(
    "speed, expected", [(0.75, [1, 2.5, 4, 5.5, 7, 7]), (1.5, [1, 4, 7]), (1e308, [1])]
)
def test_varispeed_fractional_rates_keep_channels_and_end_without_silence(speed, expected):
    x = np.column_stack(([1, 3, 5, 7], [-1, -3, -5, -7]))
    np.testing.assert_array_equal(
        views.varispeed(x, RATE, speed=speed), np.column_stack((expected, -np.array(expected)))
    )


@pytest.mark.parametrize("playback", [views.stretch, views.varispeed])
def test_playback_single_frame_holds_the_sample_for_the_whole_duration(playback):
    np.testing.assert_array_equal(
        playback([[2, -3]], RATE, speed=0.4), [[2, -3], [2, -3], [2, -3]]
    )


@pytest.mark.parametrize("playback", [views.stretch, views.varispeed])
def test_playback_unit_speed_is_an_exact_independent_copy(playback):
    x = np.array([0.123456789012345, -0.987654321098765])
    y = playback(x, RATE, speed=1)
    np.testing.assert_array_equal(y, x)
    assert not np.shares_memory(y, x)


@pytest.mark.parametrize("speed, expected_hz", [(0.5, 50), (2, 200)])
def test_varispeed_pitch_follows_playback_speed(speed, expected_hz):
    x = np.sin(2 * np.pi * 100 * np.arange(RATE) / RATE)
    y = views.varispeed(x, RATE, speed=speed)
    hz = np.fft.rfftfreq(len(y), 1 / RATE)
    assert hz[np.argmax(np.abs(np.fft.rfft(y)))].item() == expected_hz


@pytest.mark.parametrize("speed, frames", [(0.5, 96000), (2, 24000)])
def test_stretch_changes_duration_and_preserves_pitch_in_each_channel(speed, frames):
    t = np.arange(3 * RATE)[:, None] / RATE
    x = 0.5 * np.sin(2 * np.pi * t * [440, 660])
    y = listen.views.stretch(x, RATE, speed=speed)
    assert y.shape == (frames, 2)
    hz = np.fft.rfftfreq(len(y), 1 / RATE)
    peaks = np.argmax(np.abs(np.fft.rfft(y, axis=0)), axis=0)
    np.testing.assert_allclose(hz[peaks], [440, 660], atol=1)


def test_stretch_keeps_a_short_transient_audible():
    x = np.hanning(128) * 0.5
    y = views.stretch(x, 48000, speed=2)
    assert y.shape == (64,)
    assert np.max(np.abs(y)) > 0.01


def test_eq_response_on_known_tones():
    t = np.arange(RATE)[:, None] / RATE
    x = np.sin(2 * np.pi * t * [50, 1000, 7000])

    def ratio(fn, **kwargs):
        y = fn(x, RATE, frequency_hz=1000, **kwargs)
        return np.linalg.norm(y[4000:], axis=0) / np.linalg.norm(x[4000:], axis=0)

    band = ratio(views.bandpass, q=3)
    reject = ratio(views.notch, q=3)
    assert band[1] == pytest.approx(1) and max(band[0], band[2]) < 0.03
    assert reject[1] < 1e-10 and min(reject[0], reject[2]) > 0.99
    for db in [-6, 6]:
        factor = 10 ** (db / 20)
        assert ratio(views.peak, gain_db=db)[1] == pytest.approx(factor)
        np.testing.assert_allclose(
            ratio(views.low_shelf, gain_db=db), [factor, np.sqrt(factor), 1], rtol=0.001
        )
        np.testing.assert_allclose(
            ratio(views.high_shelf, gain_db=db), [1, np.sqrt(factor), factor], rtol=0.001
        )


@pytest.mark.parametrize(
    "fn", [views.bandpass, views.notch, views.peak, views.low_shelf, views.high_shelf]
)
def test_eq_limits(fn):
    x = np.zeros(100)
    opts = {} if fn in (views.bandpass, views.notch) else {"gain_db": 1}
    with pytest.raises(ValueError):
        fn(x, RATE, frequency_hz=RATE / 2, **opts)
    with pytest.raises(ValueError):
        fn(x, RATE, frequency_hz=1000, q=0, **opts)


@pytest.mark.parametrize("shape", [(120,), (120, 1), (120, 2)])
def test_trim_uses_the_same_seconds_for_end_and_duration(shape):
    audio = np.arange(np.prod(shape), dtype=np.float32).reshape(shape)
    audio.setflags(write=False)
    for cut in (views.trim(8, end=10), views.trim(8, duration=2)):
        result = views.apply(audio, 10, cut)
        np.testing.assert_array_equal(result, audio[80:100])
        assert result.dtype == np.float64
        assert not np.shares_memory(audio, result)
    # Absolute half-frame ties round later, including the exclusive end.
    cut = views.trim(0.25, duration=0.5)
    np.testing.assert_array_equal(cut(audio, 10), audio[3:8])
    np.testing.assert_array_equal(cut(audio, 20), audio[5:15])
    np.testing.assert_array_equal(views.trim(11, end=20)(audio, 10), audio[110:])


def test_trim_rejects_ambiguous_or_empty_ranges():
    with pytest.raises(TypeError):
        views.trim(8, 10)
    with pytest.raises(ValueError, match="end.*duration"):
        views.trim(8)
    with pytest.raises(ValueError, match="end.*duration"):
        views.trim(8, end=10, duration=2)
    for value in (-1, np.inf, np.nan, True):
        with pytest.raises(ValueError):
            views.trim(value, duration=1)
        with pytest.raises(ValueError):
            views.trim(0, end=value)
        with pytest.raises(ValueError):
            views.trim(0, duration=value)
    with pytest.raises(ValueError):
        views.trim(0, duration=0)
    with pytest.raises(ValueError):
        views.trim(2, end=2)
    for cut in (views.trim(0, end=0.01), views.trim(1, duration=1)):
        with pytest.raises(ValueError, match="no audio frames"):
            views.apply(np.zeros(10), 10, cut)


def test_apply_uses_the_current_timeline_and_keeps_the_source():
    x = np.arange(120, dtype=float)
    cut = views.trim(1, end=3)
    fast = views.speed(2)
    np.testing.assert_array_equal(views.apply(x, 10, cut, fast), x[10:30:2])
    np.testing.assert_array_equal(views.apply(x, 10, [fast, cut]), x[20:60:2])
    np.testing.assert_array_equal(views.apply(x, 10, views.reverse(), cut), x[::-1][10:30])
    np.testing.assert_array_equal(x, np.arange(120))


def test_apply_matches_direct_monitoring_operations():
    x = np.random.default_rng(7).normal(size=(RATE, 2))
    steps = [views.trim(0.25, duration=0.5), views.highpass(300), views.tempo(0.5)]
    part = views.highpass(x[RATE // 4 : 3 * RATE // 4], RATE, cutoff_hz=300)
    expected = views.stretch(part, RATE, speed=0.5)
    np.testing.assert_array_equal(views.apply(x, RATE, steps), expected)
    np.testing.assert_array_equal(views.apply(x, RATE, *steps), expected)
    expected = views.reverse(views.lowpass(x, RATE, cutoff_hz=2000), RATE)
    np.testing.assert_array_equal(
        views.apply(x, RATE, views.lowpass(2000), views.reverse), expected
    )


def test_apply_checks_effects_and_preserves_layout():
    x = np.ones((16, 2))
    empty = x[:0]
    assert views.apply(empty, RATE) is not empty
    for steps in ([], [lambda audio, sr: audio]):
        result = views.apply(x, RATE, steps)
        np.testing.assert_array_equal(result, x)
        assert not np.shares_memory(result, x)
    def inspect_input(audio, sr):
        assert not audio.flags.writeable
        return audio

    np.testing.assert_array_equal(views.apply(x, RATE, (inspect_input, views.reverse())), x[::-1])
    assert x.flags.writeable
    with pytest.raises(TypeError, match="callable"):
        views.apply(x, RATE, 42)
    with pytest.raises(ValueError, match="channel"):
        views.apply(x, RATE, lambda audio, sr: audio[:, 0])
    with pytest.raises(ValueError, match="finite"):
        views.apply(x, RATE, lambda audio, sr: audio * np.nan)
