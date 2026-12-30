"""Exercise the copyable analysis recipes using known gains and aligned signals."""

import runpy
from pathlib import Path

import numpy as np
import pytest


@pytest.fixture(scope="module")
def recipes():
    path = Path(__file__).parents[1] / "skills/listen/examples/mix_measurements.py"
    return runpy.run_path(str(path))


def test_reference_profile_gives_each_non_silent_recording_one_vote(recipes):
    dc = np.ones(1000)
    nyquist = (-1.0) ** np.arange(800)
    result = recipes["reference_profile"](
        [dc, 0.01 * nyquist, dc * 0], 8000, splits_hz=[1000], percentiles=[50, 90]
    )
    np.testing.assert_array_equal(result["counts"], [2, 2])
    np.testing.assert_allclose(result["values"], [[0.5, 0.5], [0.9, 0.9]])
    assert result["edges_hz"] == [0, 1000, 4000]
    with pytest.raises(ValueError, match="reference"):
        recipes["reference_profile"]([], 8000)


def test_prominence_keeps_event_order_and_missing_background(recipes):
    x = np.repeat([0.1, 0.2], 4000)
    delta = recipes["transient_prominence"](x, 8000, [0.5, 0.0, 0.9])
    np.testing.assert_allclose(delta, [6.020599913, np.nan, 0], atol=1e-8)


def test_spectral_change_with_silent_band_and_fixed_time_grid(recipes):
    x = np.ones(1600)
    result = recipes["spectral_difference"](np.repeat([1, 2], 800), x, 8000, splits_hz=[500])
    np.testing.assert_array_equal(result["starts_s"], [0, 0.1])
    assert result["edges_hz"] == [0, 500, 4000]
    np.testing.assert_allclose(result["delta_db"], [[0, np.nan], [6.020599913, np.nan]])
    with pytest.raises(ValueError, match="length"):
        recipes["spectral_difference"](x[:-1], x, 8000)


def test_envelope_distinguishes_matching_shape_from_gain(recipes):
    x = np.repeat([0, 0.1, 0.2, 0.3], 80)
    compare = recipes["envelope_difference"]
    result = compare(x / 2, x, 8000)
    assert result["correlation"] == pytest.approx(1.0)
    np.testing.assert_allclose(result["times_s"], [0.01, 0.02, 0.03, 0.04])
    np.testing.assert_allclose(result["delta_db"], [np.nan, *([-6.020599913] * 3)])
    assert np.isnan(compare(x, x, 8000, gate_db=-15)["correlation"])
    assert np.isnan(compare(np.ones_like(x), x, 8000)["correlation"])
    with pytest.raises(ValueError, match="length"):
        compare(x, x[:-1], 8000)


def test_compare_mix_reports_whole_song_changes_without_matching_duration(recipes):
    compare_mix = recipes["compare_mix"]
    dc = np.ones((800, 2))
    high = (-1.0) ** np.arange(1600)
    antiphase = 2 * np.column_stack((high, -high))
    report = compare_mix(antiphase, dc, 8000, splits_hz=[500])
    assert report["rms_db"] == pytest.approx(6.020599913)
    assert report["side_pp"] == pytest.approx(100.0)
    assert report["edges_hz"] == [0, 500, 4000]
    np.testing.assert_allclose(report["bands_pp"], [-100, 100])
    silent = compare_mix(dc * 0, dc, 8000, splits_hz=[500])
    assert np.isnan(silent["rms_db"])
    assert np.isnan(silent["side_pp"])
    assert np.isnan(silent["bands_pp"]).all()
