"""Exercise listening views through the public namespace on known signals."""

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
    assert views.lowpass(views.percussive(tones, RATE), RATE, cutoff_hz=150).shape == tones.shape


def test_side_is_dual_mono_and_cancels_center_without_integer_overflow():
    x = np.array([[120, 120], [120, -120], [-120, 120]], dtype=np.int8)
    np.testing.assert_array_equal(views.side(x, RATE), [[0, 0], [120, 120], [-120, -120]])
    for mono in (x[:, 0], x[:, :1], np.zeros((3, 3))):
        with pytest.raises(ValueError, match="stereo"):
            views.side(mono, RATE)


def test_harmonic_and_percussive_separate_and_reconstruct_across_blocks():
    # Place an out-of-phase hit at a block boundary and leave an uneven final block.
    tone = 0.4 * np.sin(2 * np.pi * 500 * np.arange(131073) / RATE)
    x = np.column_stack((tone, tone))
    hits = [8000, 65536, 130000]
    x[hits] += [1.0, -1.0]
    p = views.percussive(x, RATE)
    h = views.harmonic(x, RATE)
    np.testing.assert_allclose(p + h, x, atol=1e-12)
    assert np.max(np.abs(p[20000:50000])) < 0.01
    np.testing.assert_allclose(p[hits], np.tile([1, -1], (3, 1)), atol=0.08)
    np.testing.assert_allclose(h[hits, 0], tone[hits], atol=0.08)
    # Recompute the join as the interior of a hop-aligned shorter clip.
    local = views.percussive(x[57344:73728], RATE)
    np.testing.assert_allclose(p[64512:66560], local[7168:9216], atol=1e-12)


@pytest.mark.parametrize("sr", [8000, 44100, 48000, 96000])
def test_attacks_preserve_edges_and_off_grid_hits_in_opposite_channels(sr):
    x = np.zeros((sr, 2))
    x[[0, sr // 3 + 123, sr - 1]] = [1, -1]
    np.testing.assert_array_equal(views.attacks(x, sr, duration_ms=5), x)


def test_attacks_limit_sustain_and_follow_duration():
    x = np.zeros(RATE)
    x[4000:12000] = 0.5
    short = views.attacks(x, RATE, duration_ms=10)
    long = views.attacks(x, RATE)
    assert short[4000] == long[4000] == 0.5
    assert short[4200] == 0 and long[4200] == 0.5
    assert not long[4600:11500].any()


@pytest.mark.parametrize("frames", [0, 1, 333])
@pytest.mark.parametrize("name", ["lowpass", "highpass", "percussive", "harmonic", "attacks", "side"])
def test_layout_silence_and_validation(name, frames):
    assert listen.views is views
    fn = getattr(views, name)
    kw = {"cutoff_hz": 200} if name.endswith("pass") else {}
    for shape in ([(frames, 2)] if name == "side" else [(frames,), (frames, 1), (frames, 2)]):
        x = np.zeros(shape, dtype=np.float32)
        x.setflags(write=False)
        y = fn(x, RATE, **kw)
        assert y.shape == shape and y.dtype == np.float64
        assert not np.shares_memory(x, y) and not y.any()
    with pytest.raises(ValueError):
        fn(np.zeros((8, 2)), 0, **kw)
    with pytest.raises(ValueError):
        fn(np.array([[np.inf, 0]]), RATE, **kw)


@pytest.mark.parametrize("bad", [0, -1, np.inf, np.nan, True])
def test_invalid_parameters(bad):
    x = np.zeros(512)
    with pytest.raises(ValueError):
        views.attacks(x, RATE, duration_ms=bad)
    for fn in (views.lowpass, views.highpass):
        with pytest.raises(ValueError):
            fn(x, RATE, cutoff_hz=bad)
        with pytest.raises(ValueError):
            fn(x, RATE, cutoff_hz=RATE / 2)
