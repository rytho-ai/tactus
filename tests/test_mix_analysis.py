"""Mix measurements checked against explicit signals and CLI attachments."""

import json

import numpy as np
import pytest
import soundfile as sf

from tactus.cli import main
from tactus.listen.analysis import mix, schema

SR = 16000


def tone(hz):
    return np.sin(2 * np.pi * hz * np.arange(SR) / SR)


@pytest.mark.parametrize(
    "left,right,pan,corr,side",
    [
        (1, 0, -1, None, 0.5),
        (0, 1, 1, None, 0.5),
        (1, 1, 0, 1, 0),
        (1, -1, 0, -1, 1),
        (1, 3, 0.5, 1, 0.2),
        (0, 0, None, None, None),
    ],
)
def test_pan(left, right, pan, corr, side):
    x = tone(100)
    out = mix.panning(np.column_stack((left * x, right * x)), SR)
    for k, v in zip(("pan", "correlation", "side_share"), (pan, corr, side), strict=True):
        assert out[k] == pytest.approx(v) if v is not None else out[k] is None


def test_mono_and_quadrature():
    assert mix.panning(tone(500), SR)["pan"] == 0
    with pytest.raises(ValueError, match="stereo"):
        mix.panning(np.zeros((10, 3)), SR)
    x = np.eye(2)
    assert mix.panning(x, SR)["correlation"] == 0


def test_energy_antiphase_and_exact_boundary():
    x = tone(100) + 2 * tone(250) + 3 * tone(2000)
    audio = np.column_stack((x, -x))
    actual = mix.band_energy_ratio(audio, SR)
    assert actual["edges_hz"] == [0, 250, 2000, 8000]
    np.testing.assert_allclose(actual["shares"], np.array([1, 4, 9]) / 14)
    np.testing.assert_allclose(
        mix.tonal_balance(audio, SR, reference=[1, 4, 9])["delta_db"], 0, atol=1e-10
    )


def test_dc_nyquist_and_odd_lengths():
    x = 1 + (-1.0) ** np.arange(SR) + tone(500)
    np.testing.assert_allclose(mix.band_energy_ratio(x, SR)["shares"], [0.4, 0.2, 0.4])
    odd = 1 + np.cos(2 * np.pi * 3 * np.arange(7) / 7)
    np.testing.assert_allclose(
        mix.band_energy_ratio(odd, SR, splits_hz=[1000])["shares"], [2 / 3, 1 / 3]
    )


def test_flat_power_density_and_tilt():
    # Give DC and Nyquist half a bin each. Split between adjacent bins.
    spectrum = np.ones(SR // 2 + 1)
    flat = np.fft.irfft(spectrum)
    np.testing.assert_allclose(
        mix.tonal_balance(flat, SR, splits_hz=[3999.5])["delta_db"], 0, atol=1e-9
    )
    spectrum[4000:] *= 2
    tilt = mix.tonal_balance(np.fft.irfft(spectrum), SR, splits_hz=[3999.5])
    assert np.diff(tilt["delta_db"])[0] == pytest.approx(10 * np.log10(4))


def test_short_and_silent():
    for fn in mix.ANALYSES:
        with pytest.raises(ValueError):
            fn(np.empty(0), SR)
        with pytest.raises(ValueError):
            fn(np.ones(2), 0)
        schema.validate(fn(np.zeros(1), SR))
    assert mix.tonal_balance(np.zeros(1), SR)["delta_db"] == [None] * 3
    assert mix.band_energy_ratio(np.ones(1), SR)["shares"] == [1, 0, 0]
    assert mix.band_energy_ratio(np.zeros(2), SR)["shares"] == [None] * 3


@pytest.mark.parametrize(
    "kwargs",
    [
        {"splits_hz": [0]},
        {"splits_hz": [8000]},
        {"splits_hz": [400, 300]},
        {"reference": [1, 0, 1]},
        {"reference": [1]},
        {"reference": [1, 1, np.nan]},
    ],
)
def test_bad_bands(kwargs):
    with pytest.raises(ValueError):
        mix.tonal_balance(tone(500), SR, **kwargs)


@pytest.mark.parametrize(
    "kwargs", [{"bands": 1}, {"low_hz": 0}, {"high_hz": 8000}, {"window_s": 0}]
)
def test_bad_bank(kwargs):
    with pytest.raises(ValueError):
        mix.gammatone_filterbank(tone(500), SR, **kwargs)


def test_bank_response_and_actual_last_window():
    x = tone(500)[:-17]
    out = mix.gammatone_filterbank(np.column_stack((x, -x)), SR, bands=4, low_hz=500, high_hz=5000)
    assert out["rms"].shape == (4, 20)
    assert out["ends_s"][-1] == len(x) / SR
    np.testing.assert_allclose(out["rms"][0, 2:-1], 1 / np.sqrt(2), rtol=0.002)
    assert np.max(out["rms"][1:, 2:]) < 0.01


def test_cli(tmp_path, capsys):
    wav = tmp_path / "tone.wav"
    x = tone(500)
    sf.write(wav, x, SR, subtype="DOUBLE")
    assert (
        main(
            [
                "listen",
                "mix",
                "gammatone_filterbank",
                str(wav),
                "--bands",
                "4",
                "--out",
                str(tmp_path / "out"),
            ]
        )
        == 0
    )
    report = json.loads(capsys.readouterr().out)
    ref = report["result"]["rms"]
    with np.load(ref["file"]) as data:
        np.testing.assert_array_equal(
            data[ref["key"]], mix.gammatone_filterbank(x, SR, bands=4)["rms"]
        )
    assert (
        main(
            [
                "listen",
                "mix",
                "tonal_balance",
                str(wav),
                "--splits-hz",
                "[1000]",
                "--reference",
                "[1,3]",
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["result"]["reference_shares"] == pytest.approx(
        [0.25, 0.75]
    )


def test_intervals_and_partial_tail():
    # A 1 s tone and a trailing half-second of silence must preserve shares.
    x = np.r_[tone(100), np.zeros(SR // 2)]
    out = mix.tonal_balance(x, SR)
    np.testing.assert_array_equal(schema.coordinates(out, "shares"), [0, 250, 2000])
    np.testing.assert_array_equal(schema.ends(out, "delta_db"), [250, 2000, 8000])
    assert out["shares"][0] == pytest.approx(1.0)
    bank = mix.gammatone_filterbank(x[:-5], SR, bands=2)
    assert schema.ends(bank, "rms")[-1] == (len(x) - 5) / SR


def test_reference_from_another_mix_is_gain_invariant():
    x = tone(100) + tone(1000) + tone(3000)
    ref = mix.band_energy_ratio(x, SR)["shares"]
    np.testing.assert_allclose(
        mix.tonal_balance(-0.3 * x, SR, reference=ref)["delta_db"], 0, atol=1e-10
    )
