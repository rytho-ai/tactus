"""Numeric and composition contracts for reusable listening operations."""

import json

import numpy as np
import pytest
import soundfile as sf

from tactus import listen
from tactus.cli import main
from tactus.listen import (
    band_power_curve,
    event_reduce,
    frequency_quantiles,
    level,
    mean_spectrum,
    mix,
    power_ratio_db,
    schema,
    spectral,
)


@pytest.mark.parametrize("window", [1, 5, 16, 33, 100])
def test_power_grid_matches_two_sided_fft(window):
    sr = 16000
    x = np.random.default_rng(7).normal(size=(221, 2))
    frozen = x.copy()
    splits = [20, 100, 1000, 2000]
    hop = max(1, window // 3)
    r = band_power_curve(x, sr, splits_hz=splits, window_s=window / sr, hop_s=hop / sr)
    starts = np.arange(0, len(x) - window + 1, hop)
    np.testing.assert_array_equal(r["starts_s"], starts / sr)
    np.testing.assert_array_equal(schema.coordinates(r, "power", "y"), [0, *splits])
    np.testing.assert_array_equal(schema.ends(r, "power", "y"), [*splits, sr / 2])
    np.testing.assert_allclose(schema.ends(r, "power"), (starts + window) / sr)
    bins = np.searchsorted(splits, abs(np.fft.fftfreq(window, 1 / sr)), side="right")
    for i, row in zip(starts, r["power"], strict=True):
        block = x[i : i + window]
        p = np.mean(abs(np.fft.fft(block, axis=0) / window) ** 2, axis=1)
        np.testing.assert_allclose(row, np.bincount(bins, weights=p, minlength=5), atol=1e-12)
        assert row.sum() == pytest.approx(np.mean(block**2))
    np.testing.assert_array_equal(x, frozen)
    schema.validate(r)


def test_power_boundaries_channels_and_short_input():
    i = np.arange(8000)
    x = 1 + np.cos(2 * np.pi * i / 4) + (-1.0) ** i
    r = mix.band_power_curve(np.column_stack([x, -x]), 8000, splits_hz=[2000, 3000])
    np.testing.assert_allclose(r["power"], [[1, 0.5, 1]])
    np.testing.assert_array_equal(band_power_curve(np.ones(1103), 8000)["power"], [[1, 0, 0]])
    r = band_power_curve(x[:3], 8000, window_s=0.01)
    assert r["power"].shape == (0, 3)
    schema.validate(r)
    for kw in [{"splits_hz": [0]}, {"hop_s": 0}, {"window_s": 0.01, "hop_s": 0.02}]:
        with pytest.raises(ValueError):
            band_power_curve(x, 8000, **kw)


def test_power_ratio_broadcast_and_extremes():
    got = power_ratio_db([1, 0, None, 1e-24], [[0.1], [1]], floor=1e-24)
    np.testing.assert_allclose(got[:, 0], [10, 0])
    assert np.isnan(got[:, 1:]).all()
    assert power_ratio_db(1e300, 1e-300) == pytest.approx(6000)
    assert np.isnan(power_ratio_db(np.inf, 1))
    for floor in [-1, True, np.inf, np.nan]:
        with pytest.raises(ValueError):
            power_ratio_db(1, 1, floor=floor)


def test_event_intervals_preserve_order_and_silence():
    x = np.repeat([0.0, 0.1, 0.01, 0.01, 1.0, 0.5], 100)
    r = level.rms_curve(x, 1000, window_s=0.1, hop_s=0.1)
    starts = np.asarray(r["times_s"]) - 0.1
    got = event_reduce(
        starts, r["rms_dbfs"], [0.4, 0.1, 0.3, 0.4, 1.0], start_s=-0.2, end_s=0, reduce=np.median
    )
    np.testing.assert_allclose(got, [-40, np.nan, -30, -40, np.nan], atol=1e-9)
    assert (
        event_reduce(
            [0.1, 0.2], [1, 3], [0.1], start_s=0, end_s=0.2, reduce=lambda a: np.percentile(a, 75)
        )[0]
        == 2.5
    )
    assert np.isnan(event_reduce([], [], [0], start_s=0, end_s=1, reduce=max)[0])
    for t, y in [([1, 0], [1, 2]), ([1], [2, 3]), ([np.nan], [1])]:
        with pytest.raises(ValueError):
            event_reduce(t, y, [0], start_s=0, end_s=1, reduce=max)


def test_linear_spectrum_gate_and_silence():
    db = np.array([[0.0, -40.0, -np.inf], [0.0, -40.0, -np.inf]])
    r = {"level_db": db}
    np.testing.assert_allclose(mean_spectrum(r, scale="magnitude"), 1.01 / 3)
    np.testing.assert_allclose(mean_spectrum(r, scale="power"), 1.0001 / 3)
    np.testing.assert_allclose(mean_spectrum(r, scale="power", min_rms_ratio=0.01), 1)
    np.testing.assert_array_equal(db, [[0.0, -40.0, -np.inf]] * 2)
    quiet = spectral.stft(np.zeros(2048), 48000)
    assert not mean_spectrum(quiet, scale="power", min_rms_ratio=0.01).any()
    for bad in [{}, {"level_db": [1, 2]}, {"level_db": [[np.nan]]}, {"level_db": [[np.inf]]}]:
        with pytest.raises(ValueError):
            mean_spectrum(bad, scale="power")
    with pytest.raises(ValueError):
        mean_spectrum(r, scale="db")
    with pytest.raises(ValueError):
        mean_spectrum(r, scale="power", min_rms_ratio=-1)


def test_frequency_quantiles_discrete_thresholds():
    f = [0, 100, 200, 300, 400]
    np.testing.assert_array_equal(
        frequency_quantiles(f, [0, 1, 2, 1, 0], [1, 0.75, 0.25, 0.3]), [300, 200, 100, 200]
    )
    assert frequency_quantiles([1, 2], [1e308, 1e308], 0.5) == 1
    assert np.isnan(frequency_quantiles(f, np.zeros(5), [0.1, 0.9])).all()
    for a, b, q in [
        ([2, 1], [1, 1], 0.5),
        ([0], [1, 2], 0.5),
        ([1], [-1], 0.5),
        ([1], [1], 0),
        ([1], [np.nan], 1),
    ]:
        with pytest.raises(ValueError):
            frequency_quantiles(a, b, q)


def test_band_power_cli(tmp_path, capsys):
    wav = tmp_path / "tone.wav"
    sf.write(wav, np.ones(800), 8000, subtype="FLOAT")
    assert (
        main(
            [
                "listen",
                "mix",
                "band_power_curve",
                str(wav),
                "--splits-hz",
                "[1000]",
                "--window-s",
                "0.05",
                "--out",
                str(tmp_path / "out"),
            ]
        )
        == 0
    )
    r = json.loads(capsys.readouterr().out)["result"]
    for key in ("starts_s", "power"):
        ref = r[key]
        with np.load(ref["file"]) as arrays:
            r[key] = arrays[ref["key"]]
    schema.validate(r)
    np.testing.assert_array_equal(r["power"], [[1, 0], [1, 0]])


def test_column_stats_keeps_zeros_and_counts_each_feature_independently():
    rows = [[0, 0.4, None], [1, np.inf, np.nan], [2, None, -np.inf]]
    result = listen.column_stats(rows)
    np.testing.assert_array_equal(result["counts"], [3, 1, 0])
    np.testing.assert_allclose(
        result["values"], [[0.2, 0.4, np.nan], [1, 0.4, np.nan], [1.8, 0.4, np.nan]]
    )
    np.testing.assert_allclose(
        listen.column_stats(rows, percentiles=[100, 0])["values"],
        [[2, 0.4, np.nan], [0, 0.4, np.nan]],
    )


def test_column_stats_custom_reducer_skips_empty_columns_and_preserves_input():
    rows = np.array([[2.0, np.nan], [-4.0, np.inf], [np.nan, np.nan]])
    before = rows.copy()

    def max_abs(column):
        column[:] = np.abs(column)
        return np.max(column)

    result = listen.column_stats(rows, reduce=max_abs)
    np.testing.assert_array_equal(rows, before)
    np.testing.assert_array_equal(result["values"], [[4, np.nan]])
    np.testing.assert_array_equal(result["counts"], [2, 0])
    empty = listen.column_stats(np.empty((0, 2)), reduce=np.max)
    np.testing.assert_array_equal(empty["values"], [[np.nan, np.nan]])
    np.testing.assert_array_equal(empty["counts"], [0, 0])


@pytest.mark.parametrize(
    "kwargs",
    [
        {"percentiles": [50], "reduce": np.mean},
        {"percentiles": []},
        {"percentiles": [101]},
        {"percentiles": [np.nan]},
        {"percentiles": [[50]]},
        {"reduce": 1},
        {"reduce": lambda v: v},
    ],
)
def test_column_stats_rejects_ambiguous_or_invalid_reductions(kwargs):
    with pytest.raises(ValueError):
        listen.column_stats([[1], [2]], **kwargs)


def test_column_stats_requires_a_matrix():
    with pytest.raises(ValueError):
        listen.column_stats([1, 2, 3])
