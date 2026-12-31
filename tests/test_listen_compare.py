"""Compare declared measurements through the public listening interface."""

import numpy as np
import pytest

from tactus import listen


def test_power_change_uses_matching_windows_and_band_intervals():
    def curve(gain, split):
        return listen.band_power_curve(gain * np.ones(1600), 8000, splits_hz=[split], window_s=0.1)

    current = curve(2, 500)
    reference = curve(1, 500)
    delta = listen.compare(current, reference, field="power", mode="power_db", floor=1e-12)
    np.testing.assert_allclose(delta, [[6.020599913, np.nan]] * 2)
    with pytest.raises(ValueError, match="coordinate"):
        listen.compare(current, curve(1, 501), field="power")


@pytest.mark.parametrize(
    "change", ["unit", "quantity", "window", "dimensions", "start", "last_edge", "shape"]
)
def test_grid_rejects_mismatched_fields_even_when_numpy_could_broadcast(change):
    def curve(samples):
        return listen.band_power_curve(np.ones(samples), 8000, splits_hz=[500], window_s=0.1)

    current = curve(1600)
    other = curve(800 if change == "shape" else 1600)
    desc = other["schema"]["fields"]["power"]
    if change in ("unit", "quantity"):
        desc["value"][change] = "different"
    elif change == "window":
        desc["x"]["width"] = 0.11
    elif change == "dimensions":
        desc["dimensions"].reverse()
    elif change == "start":
        other["starts_s"] += 0.001
    elif change == "last_edge":
        other["edges_hz"][-1] -= 1
    with pytest.raises(ValueError, match="power"):
        listen.compare(current, other, field="power")


def test_compare_summaries_and_series_in_native_units_ignores_unrelated_fields():
    left = np.ones(800)
    stereo = np.column_stack((left, left))
    current = listen.mix.panning(np.column_stack((left, -left)), 8000)
    reference = listen.mix.panning(stereo[:-1], 8000)
    reference["schema"]["fields"]["pan"]["value"]["unit"] = "other"
    delta = listen.compare(current, reference, field="side_share")
    assert isinstance(delta, float)
    assert delta == pytest.approx(1.0)
    silent = listen.mix.panning(stereo * 0, 8000)
    assert np.isnan(listen.compare(silent, reference, field="side_share"))

    dc, nyquist = [
        listen.mix.band_energy_ratio(x, 8000, splits_hz=[500])
        for x in (left, (-1.0) ** np.arange(1600))
    ]
    np.testing.assert_allclose(listen.compare(dc, nyquist, field="shares"), [1, -1])
    dc["shares"] = [None, np.inf]
    np.testing.assert_array_equal(listen.compare(dc, nyquist, field="shares"), [np.nan, np.nan])


def test_compare_requires_declared_numeric_fields_and_explicit_modes():
    result = listen.level.rms(np.ones(800), 8000)
    for bad in ({}, {"rms_dbfs": 0.0}, np.zeros(3)):
        with pytest.raises(ValueError, match="schema"):
            listen.compare(result, bad, field="rms_dbfs")
    with pytest.raises(ValueError, match="unknown"):
        listen.compare(result, result, field="unknown")
    with pytest.raises(ValueError, match="mode"):
        listen.compare(result, result, field="rms_dbfs", mode="db")
    with pytest.raises(ValueError, match="floor"):
        listen.compare(result, result, field="rms_dbfs", floor=1)
    events = listen.schema.attach(
        {"hits": [0.1]},
        sample_rate=8000,
        frames=8000,
        fields={"hits": listen.schema.events(listen.schema.axis("hits", "time", "s"))},
    )
    with pytest.raises(ValueError, match="hits"):
        listen.compare(events, events, field="hits")


def test_compare_checks_declared_window_widths_even_on_an_end_axis():
    def series(width):
        return listen.schema.attach(
            {"times": [1.0], "widths": [width], "energy": [0.5]},
            sample_rate=8000,
            frames=8000,
            coordinate_keys=["times", "widths"],
            fields={
                "energy": listen.schema.series(
                    listen.schema.axis("times", "time", "s", at="end", width={"key": "widths"}),
                    listen.schema.value("power", "FS^2"),
                )
            },
        )

    with pytest.raises(ValueError, match="coordinate"):
        listen.compare(series(0.1), series(0.2), field="energy")


@pytest.mark.parametrize("bad", [np.array([1 + 2j]), ["1"], [True]])
def test_compare_does_not_coerce_non_real_measurements(bad):
    curve = listen.level.rms_curve(np.ones(800), 8000, window_s=0.1, hop_s=0.1)
    with pytest.raises(ValueError, match="numeric"):
        listen.compare(curve, {**curve, "rms_dbfs": bad}, field="rms_dbfs")
