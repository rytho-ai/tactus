"""Unit tests for minimal DAWproject 1.0 exporter and `tactus export dawproject`."""

from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile

import numpy as np
import pytest

from tactus.dawproject import dawproject, read_dawproject, write_dawproject


def test_write_dawproject_bundles_audio_midi_and_markers(tmp_path):
    sr = 48000
    t = np.arange(sr, dtype=np.float32) / sr
    tone = 0.25 * np.sin(2 * np.pi * 440.0 * t)
    stereo = np.stack([tone, tone], axis=1)

    out_file = tmp_path / "song.dawproject"
    res = write_dawproject(
        out_file,
        audio_tracks=[
            {"name": "Bass", "samples": tone, "sample_rate": sr, "volume": 0.9},
            {"name": "Pad", "samples": stereo, "sample_rate": sr, "start_beats": 4.0},
        ],
        midi_tracks=[{
            "name": "Lead MIDI",
            "clips": [{
                "name": "Hook",
                "start_beats": 0.0,
                "duration_beats": 4.0,
                "notes": [
                    {"time_beats": 0.0, "duration_beats": 0.5, "key": 60, "velocity": 100},
                    {"time_beats": 1.0, "duration_beats": 0.5, "key": 64, "velocity": 0.75},
                ],
            }],
        }],
        tempo=128.0,
        meter=(3, 4),
        markers=[{"time_beats": 0.0, "name": "Intro"}, {"time_beats": 4.0, "name": "Verse"}],
        title="Test Song",
    )

    assert out_file.is_file()
    assert res["audio_tracks"] == ["Bass", "Pad"]
    assert res["midi_tracks"] == ["Lead MIDI"]
    assert res["markers"] == 2

    with zipfile.ZipFile(out_file) as zf:
        assert set(zf.namelist()) == {"metadata.xml", "project.xml", "audio/Bass.wav", "audio/Pad.wav"}
        meta = ET.fromstring(zf.read("metadata.xml"))
        assert meta.findtext("Title") == "Test Song"
        proj = ET.fromstring(zf.read("project.xml"))
        assert proj.attrib["version"] == "1.0"
        assert proj.find("./Transport/Tempo").attrib["value"] == "128.000000"
        assert proj.find("./Transport/TimeSignature").attrib["numerator"] == "3"
        tracks = proj.findall("./Structure/Track")
        assert [tr.attrib["name"] for tr in tracks] == ["Bass", "Pad", "Lead MIDI", "Master"]
        notes = proj.findall(".//Note")
        assert len(notes) == 2
        assert notes[0].attrib["key"] == "60"
        assert float(notes[0].attrib["vel"]) == pytest.approx(100 / 127.0, abs=1e-4)
        markers = proj.findall(".//Marker")
        assert [m.attrib["name"] for m in markers] == ["Intro", "Verse"]


def test_dawproject_builtin_exporter_skips_mix_by_default_and_reads_time_map(tmp_path):
    sr = 48000
    sig = np.zeros(sr // 2, dtype=np.float32)
    out_dir = tmp_path / "export"
    out_dir.mkdir()

    res = dawproject(
        {"mix": sig, "drums": sig, "keys": sig},
        sr,
        out=out_dir,
        time_map={"tempo": 96.0, "meter": [4, 4], "markers": [{"beat": 0, "name": "Start"}]},
    )
    assert res["audio_tracks"] == ["drums", "keys"]
    assert res["tempo"] == 96.0
    assert (out_dir / "project.dawproject").is_file()

    # Also accepts an explicit .dawproject file path directly
    explicit_file = tmp_path / "custom.dawproject"
    res2 = dawproject({"mix": sig, "drums": sig}, sr, out=explicit_file)
    assert res2["audio_tracks"] == ["drums"]
    assert explicit_file.is_file()


def test_read_dawproject_roundtrips_tracks_midi_markers_and_extracts_audio(tmp_path):
    sr = 48000
    tone = 0.2 * np.sin(2 * np.pi * 220.0 * np.arange(sr // 2, dtype=np.float32) / sr)
    dp_file = tmp_path / "roundtrip.dawproject"
    write_dawproject(
        dp_file,
        audio_tracks=[{"name": "Bass", "samples": tone, "sample_rate": sr, "volume": 0.85}],
        midi_tracks=[{
            "name": "Lead",
            "clips": [{
                "name": "Hook", "start_beats": 4.0, "duration_beats": 4.0,
                "notes": [{"time_beats": 0.5, "duration_beats": 0.5, "key": 64, "velocity": 0.9}],
            }],
        }],
        tempo=124.0,
        meter=(4, 4),
        markers=[{"time_beats": 4.0, "name": "Drop"}],
        title="Roundtrip",
    )

    extract_dir = tmp_path / "extracted"
    parsed = read_dawproject(dp_file, extract_audio_to=extract_dir)
    assert parsed["title"] == "Roundtrip"
    assert parsed["tempo"] == 124.0
    assert parsed["meter"] == [4, 4]
    assert parsed["markers"] == [{"time_beats": 4.0, "name": "Drop"}]
    assert len(parsed["audio_tracks"]) == 1
    assert parsed["audio_tracks"][0]["name"] == "Bass"
    assert parsed["audio_tracks"][0]["volume"] == pytest.approx(0.85, abs=1e-4)
    extracted_wav = parsed["audio_tracks"][0]["clips"][0]["extracted_path"]
    assert (extract_dir / "audio" / "Bass.wav").resolve().as_posix() == extracted_wav
    assert len(parsed["midi_tracks"]) == 1
    assert parsed["midi_tracks"][0]["clips"][0]["notes"][0]["key"] == 64
    assert parsed["midi_tracks"][0]["notes"] == [{
        "time_beats": 4.5,
        "duration_beats": 0.5,
        "key": 64,
        "velocity": pytest.approx(0.9, abs=1e-4),
        "channel": 0,
    }]


def test_write_dawproject_accepts_flat_notes_shorthand(tmp_path):
    dp_file = tmp_path / "flat.dawproject"
    write_dawproject(
        dp_file,
        midi_tracks=[
            {
                "name": "Melody",
                "notes": [
                    {"time_beats": 0.0, "duration_beats": 0.5, "key": 60, "velocity": 0.8},
                    {"time_beats": 1.0, "duration_beats": 1.0, "key": 64, "velocity": 0.9},
                ],
            },
            {
                "name": "Pad",
                "duration_beats": 8.0,
                "notes": [
                    {"time_beats": 0.0, "duration_beats": 4.0, "key": 48, "velocity": 100},
                ],
            },
        ],
        tempo=120.0,
    )

    parsed = read_dawproject(dp_file)
    assert [t["name"] for t in parsed["midi_tracks"]] == ["Melody", "Pad"]
    assert [n["key"] for n in parsed["midi_tracks"][0]["notes"]] == [60, 64]
    assert parsed["midi_tracks"][1]["clips"][0]["duration_beats"] == 8.0
    assert parsed["midi_tracks"][1]["notes"][0]["key"] == 48


def test_dawproject_accepts_slash_and_json_meter_formats(tmp_path):
    sr = 48000
    sig = np.zeros(sr // 4, dtype=np.float32)

    for idx, (meter_arg, expected) in enumerate([
        ("3/4", [3, 4]),
        (" 6 / 8 ", [6, 8]),
        ("[5,4]", [5, 4]),
        ([7, 8], [7, 8]),
        ((2, 4), [2, 4]),
    ]):
        out_file = tmp_path / f"m{idx}.dawproject"
        res = dawproject({"drums": sig}, sr, out=out_file, meter=meter_arg)
        assert res["meter"] == expected
        assert read_dawproject(out_file)["meter"] == expected

    with pytest.raises(ValueError, match="meter"):
        dawproject({"drums": sig}, sr, out=tmp_path / "bad1.dawproject", meter="0/4")
    with pytest.raises(ValueError, match="meter"):
        dawproject({"drums": sig}, sr, out=tmp_path / "bad2.dawproject", meter="not-a-meter")


def test_dawproject_infers_tempo_and_meter_from_clock_grid_time_map(tmp_path):
    sr = 48000
    sig = np.zeros(sr // 2, dtype=np.float32)

    # Real Clock.grid output shape at 85 BPM, 4/4, 48 kHz (8 bars)
    grid_85 = {
        "outputs": {
            "mix": {
                "grid": {
                    "bars": [0, 135529, 271059, 406588, 542118, 677647, 813176, 948706],
                    "beats_per_bar": 4,
                    "end": 1084235,
                    "first_bar": 1,
                }
            }
        }
    }
    res = dawproject({"mix": sig, "drums": sig}, sr, out=tmp_path / "b85.dawproject", time_map=grid_85)
    assert res["tempo"] == 85.0
    assert res["meter"] == [4, 4]

    # Single-bar grid in 3/4 at 92 BPM (bar_frames = 3 * 60 * 48000 / 92 = 93913.04)
    grid_single_3_4 = {
        "outputs": {
            "drums": {
                "grid": {
                    "bars": [0],
                    "beats_per_bar": 3,
                    "end": 93913,
                    "first_bar": 1,
                }
            }
        }
    }
    res2 = dawproject({"drums": sig}, sr, out=tmp_path / "b92.dawproject", time_map=grid_single_3_4)
    assert res2["tempo"] == 92.0
    assert res2["meter"] == [3, 4]

    # Explicit overrides win over inferred grid defaults
    res3 = dawproject(
        {"drums": sig},
        sr,
        out=tmp_path / "override.dawproject",
        tempo=110.0,
        meter="6/8",
        time_map=grid_85,
    )
    assert res3["tempo"] == 110.0
    assert res3["meter"] == [6, 8]


def test_cli_export_dawproject_accepts_slash_meter_and_infers_grid_tempo(tmp_path, capsys):
    import json

    from tactus.cli import _main

    work = tmp_path / "piece.py"
    work.write_text(
        "import numpy as np\n"
        "from tactus.timing import Clock\n"
        "def render(*, sample_rate=48000):\n"
        "    clock = Clock(sample_rate=sample_rate, tempo=88.0)\n"
        "    n = clock.frame(5)\n"
        "    sig = np.zeros((n, 2), dtype=np.float32)\n"
        "    return {'sample_rate': sample_rate, 'outputs': {'mix': sig, 'drums': sig}, 'map': {'outputs': {'mix': {'grid': clock.grid(1, 4)}}}}\n",
        encoding="utf-8",
    )
    run_dir = tmp_path / "run"
    assert _main(["run", str(work), "--out", str(run_dir)]) == 0
    capsys.readouterr()

    out_dir = tmp_path / "dp_out"
    assert _main(["export", "dawproject", str(run_dir), "--out", str(out_dir), "--meter", "3/4"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["result"]["tempo"] == 88.0
    assert payload["result"]["meter"] == [3, 4]


def _grid_map(bars, end, beats_per_bar):
    return {"outputs": {"mix": {"grid": {"bars": bars, "first_bar": 1, "end": end, "beats_per_bar": beats_per_bar}}}}


def test_dawproject_grid_inference_handles_eighth_meters_changes_and_fallbacks(tmp_path, capsys):
    sr = 48000
    sig = np.zeros((sr, 2), dtype=np.float32)
    # 7/8 at 120 quarter-BPM: 3.5 quarter beats per bar = 84000 frames.
    res = dawproject({"drums": sig}, sr, out=tmp_path / "a.dawproject",
                     time_map=_grid_map([0, 84000, 168000], 252000, 3.5))
    assert (res["tempo"], res["meter"], res["tempo_source"], res["warnings"]) == (120.0, [7, 8], "grid", [])

    # Per-bar meter list (4/4 then 3/4) at a steady 100 BPM keeps bar 1 and says so.
    bar4, bar3 = 4 * 60 * sr // 100, 3 * 60 * sr // 100
    res = dawproject({"drums": sig}, sr, out=tmp_path / "b.dawproject",
                     time_map=_grid_map([0, bar4], bar4 + bar3, [4, 3]))
    assert (res["tempo"], res["meter"], res["tempo_source"]) == (100.0, [4, 4], "grid")
    assert any("meter changes" in w for w in res["warnings"])

    # Tempo change inside the grid: first bar's tempo, with a warning.
    res = dawproject({"drums": sig}, sr, out=tmp_path / "c.dawproject",
                     time_map=_grid_map([0, 96000], 96000 + 115200, 4))
    assert res["tempo"] == 120.0
    assert any("tempo changes" in w for w in res["warnings"])

    # Grid starting after frame 0 is reported.
    res = dawproject({"drums": sig}, sr, out=tmp_path / "d.dawproject",
                     time_map=_grid_map([4800, 100800], 196800, 4))
    assert res["tempo"] == 120.0
    assert any("starts at frame 4800" in w for w in res["warnings"])

    # No map at all: 120 BPM default is no longer silent.
    capsys.readouterr()
    res = dawproject({"drums": sig}, sr, out=tmp_path / "e.dawproject")
    assert (res["tempo"], res["tempo_source"]) == (120.0, "default")
    assert "exported 120 BPM" in capsys.readouterr().err

    # An explicit tempo is reported as such.
    res = dawproject({"drums": sig}, sr, out=tmp_path / "f.dawproject", tempo=90)
    assert (res["tempo"], res["tempo_source"], res["warnings"]) == (90.0, "argument", [])


def test_cli_export_names_accepts_comma_separated_and_json(tmp_path, capsys):
    import json

    from tactus.cli import _main

    work = tmp_path / "piece.py"
    work.write_text(
        "import numpy as np\n"
        "def render():\n"
        "    sig = np.zeros((4800, 2), dtype=np.float32)\n"
        "    return {'sample_rate': 48000, 'outputs': {'mix': sig, 'drums': sig, 'bass': sig, 'keys': sig}}\n",
        encoding="utf-8",
    )
    run_dir = tmp_path / "run"
    assert _main(["run", str(work), "--out", str(run_dir)]) == 0
    for i, names in enumerate(["drums,bass", " drums , bass ", '["drums", "bass"]']):
        capsys.readouterr()
        out_dir = tmp_path / f"dp{i}"
        assert _main(["export", "dawproject", str(run_dir), "--out", str(out_dir), "--names", names, "--tempo", "85"]) == 0
        json.loads(capsys.readouterr().out)
        project = read_dawproject(out_dir / "project.dawproject")
        assert [t["name"] for t in project["audio_tracks"]] == ["drums", "bass"]
        assert project["tempo"] == 85.0
