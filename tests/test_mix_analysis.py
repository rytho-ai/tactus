"""Mix measurements checked against explicit signals and CLI attachments."""

import json

import numpy as np
import pytest
import soundfile as sf

from tactus.cli import main
from tactus.listen import mix, schema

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


def test_direct_reference_matches_weights_with_custom_edges():
    ref = tone(80) + 2 * tone(700) + 3 * tone(3000)
    audio = np.column_stack((ref, -ref))
    ref = np.tile(ref, 2)
    frozen = ref.copy()
    splits = [120, 1500]
    result = mix.tonal_balance(audio, SR, splits_hz=splits, reference_audio=ref)
    manual = mix.tonal_balance(audio, SR, splits_hz=splits, reference=[1, 4, 9])
    np.testing.assert_allclose(result["reference_shares"], manual["reference_shares"])
    np.testing.assert_allclose(result["delta_db"], 0, atol=1e-10)
    np.testing.assert_array_equal(ref, frozen)
    schema.validate(result)
    with pytest.raises(ValueError, match="reference"):
        mix.tonal_balance(audio, SR, reference=[1, 2, 3], reference_audio=ref)


@pytest.mark.parametrize("length", [8192, 16000, 48000, 48017])
def test_constant_reference_has_no_phantom_high_frequencies(length):
    ref = np.ones(length)
    assert mix.band_energy_ratio(ref, SR)["shares"] == [1.0, 0.0, 0.0]
    result = mix.tonal_balance(tone(100) + tone(700), SR, reference_audio=ref)
    assert result["delta_db"][0] == pytest.approx(10 * np.log10(0.5))
    assert result["delta_db"][1:] == [None, None]


def test_constant_channel_and_tone_keep_relative_power():
    stereo = np.column_stack((np.ones(SR), tone(700)))
    shares = mix.band_energy_ratio(stereo, SR)["shares"]
    np.testing.assert_allclose(shares, [2 / 3, 1 / 3, 0], atol=1e-12)


def test_near_zero_comparisons_keep_raw_power():
    ref = tone(100) + 1e-14 * tone(500)
    raw = mix.band_energy_ratio(ref, SR)["shares"]
    assert 0 < raw[1] < 1e-24
    for kw in ({"reference_audio": ref}, {"reference": raw}):
        result = mix.tonal_balance(tone(500), SR, **kw)
        assert result["delta_db"] == [None] * 3
        assert result["reference_shares"][1] == pytest.approx(raw[1], abs=0)
    assert mix.tonal_balance(ref, SR, reference_audio=ref, min_share=0)["delta_db"][
        1
    ] == pytest.approx(0)
    assert mix.tonal_balance(tone(500), SR, reference_audio=1e-15 * tone(500))["delta_db"][
        1
    ] == pytest.approx(0)
    silent = mix.tonal_balance(ref, SR, reference_audio=np.zeros(SR))
    assert silent["reference_shares"] == silent["delta_db"] == [None] * 3


@pytest.mark.parametrize("value", [-1, 1, True, np.nan, np.inf])
def test_invalid_min_share(value):
    with pytest.raises(ValueError, match="min_share"):
        mix.tonal_balance(tone(100), SR, min_share=value)


def test_reference_file_cli(tmp_path, capsys):
    from tactus._inputs.pool import hash_file

    source, ref = tmp_path / "source.wav", tmp_path / "ref.wav"
    sf.write(source, tone(100) + tone(500), SR, subtype="DOUBLE")
    args = [
        "listen",
        "mix",
        "tonal_balance",
        str(source),
        "--reference-audio",
        str(ref),
        "--out",
        str(tmp_path / "out"),
    ]
    for hz in [100, 500]:
        sf.write(ref, tone(hz), SR, subtype="DOUBLE")
        assert main(args) == 0
        report = json.loads(capsys.readouterr().out)
        assert report["reference_audio_sha256"] == hash_file(ref)
        assert report["params"]["reference_audio"] == str(ref)
        assert report["result"]["delta_db"][int(hz == 500)] == pytest.approx(10 * np.log10(0.5))
    assert len(list((tmp_path / "out").rglob("result.json"))) == 2
    sf.write(ref, tone(500), 48000)
    assert main(args) == 2
    assert "sample rate" in capsys.readouterr().out


def test_band_side_share_matches_panning_and_keeps_time_frequency_coordinates():
    x = tone(100)[:1600]
    y = tone(1000)[:1600]
    first = np.column_stack((x + y, x - y))
    second = np.column_stack((x, np.zeros_like(x)))
    audio = np.vstack((first, second, first[:100]))
    before = audio.copy()
    result = mix.band_side_share_curve(audio, SR, splits_hz=[500], window_s=0.1)
    schema.validate(result)
    np.testing.assert_array_equal(audio, before)
    np.testing.assert_allclose(result["side_share"], [[0, 1], [0.5, np.nan]], atol=1e-12)
    np.testing.assert_array_equal(result["starts_s"], [0, 0.1])
    np.testing.assert_array_equal(schema.ends(result, "side_share"), [0.1, 0.2])
    np.testing.assert_array_equal(schema.ends(result, "side_share", "y"), [500, SR / 2])
    overall = mix.band_side_share_curve(audio, SR, splits_hz=[])["side_share"]
    np.testing.assert_allclose(overall, [[mix.panning(audio, SR)["side_share"]]])


@pytest.mark.parametrize("floor", [-1, True, np.inf, np.nan])
def test_band_side_share_rejects_invalid_floor(floor):
    with pytest.raises(ValueError, match="floor"):
        mix.band_side_share_curve(np.ones(4), SR, floor=floor)


def test_band_side_share_mono_floor_and_empty_windows():
    mono = np.full(8, 0.25)
    for audio in (mono, mono[:, None]):
        active = mix.band_side_share_curve(audio, SR, splits_hz=[])
        np.testing.assert_array_equal(active["side_share"], [[0]])
        masked = mix.band_side_share_curve(audio, SR, splits_hz=[], floor=0.25**2)
        assert np.isnan(masked["side_share"][0, 0])
    assert mix.band_side_share_curve(mono, SR, window_s=0.1)["side_share"].shape == (0, 3)
    with pytest.raises(ValueError, match="mono or stereo"):
        mix.band_side_share_curve(np.ones((4, 3)), SR)


def test_band_side_share_cli_reloads_overlapping_windows(tmp_path, capsys):
    wav = tmp_path / "side.wav"
    x = np.r_[np.ones(4), np.zeros(4)]
    sf.write(wav, np.column_stack([x, -x]), 8000, subtype="FLOAT")
    assert (
        main(
            [
                "listen",
                "mix",
                "band_side_share_curve",
                str(wav),
                "--splits-hz",
                "[1000]",
                "--window-s",
                "0.0005",
                "--hop-s",
                "0.00025",
                "--floor",
                "1e-8",
                "--out",
                str(tmp_path / "out"),
            ]
        )
        == 0
    )
    result = json.loads(capsys.readouterr().out)["result"]
    for key in ("starts_s", "side_share"):
        ref = result[key]
        with np.load(ref["file"]) as arrays:
            result[key] = arrays[ref["key"]]
    schema.validate(result)
    assert result["floor"] == 1e-8
    np.testing.assert_array_equal(result["starts_s"], [0, 2 / 8000, 4 / 8000])
    np.testing.assert_array_equal(result["side_share"], [[1, np.nan], [1, 1], [np.nan, np.nan]])
