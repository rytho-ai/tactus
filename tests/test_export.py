"""Original render preservation, legacy export and publication failure recovery."""

import json
import shutil
import zipfile
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from tactus.cli import main
from tactus.commands import Command
from tactus.export import deliver, wav
from tactus.render_store import prune, read, read_published
from tactus.runtime import RunError, run
from tactus.takes import save_take


@pytest.fixture
def rendered(tmp_path):
    source = tmp_path / "work" / "song.py"
    source.parent.mkdir()
    source.write_text("""import numpy as np
def render():
    raw = np.array([0.123456789123, 1.25, -1.5], dtype=np.float64)
    return {"sample_rate": 48000, "outputs": {"mix": raw, "bass": raw * 0.5}, "takes": {"raw": raw}}
""")
    output = tmp_path / "run"
    run(source, out=output)
    return source, output


def test_double_precision_and_default_wav_parity(rendered, tmp_path):
    source, output = rendered
    source.unlink()  # Export cannot depend on the generator existing.
    rate, arrays, _ = read(output)
    assert rate == 48000 and arrays["mix"].dtype == np.float64
    result = deliver(
        output,
        out=tmp_path / "double",
        command=Command("wav", "export", wav),
        params={"subtype": "DOUBLE"},
    )
    audio, _ = sf.read(result["files"]["mix.wav"])
    np.testing.assert_array_equal(audio, arrays["mix"])
    result = deliver(
        output,
        out=tmp_path / "pcm",
        command=Command("wav", "export", wav),
        params={"subtype": "PCM_24"},
    )
    original = json.loads((output / "manifest.json").read_text())
    for item in original["outputs"].values():
        assert (output / item["file"]).read_bytes() == Path(
            result["files"][item["file"]]
        ).read_bytes()


def test_published_reader_keeps_pcm_distinct_from_original_and_legacy_adapter(rendered):
    from tactus._excerpt import read_published as legacy_read

    _, output = rendered
    original = read(output)
    published = read_published(output)
    assert original.outputs["mix"].max() == 1.25
    assert published.outputs["mix"].max() < 1.0
    assert published.outputs["mix"].dtype == np.float32
    assert published.manifest_bytes == (output / "manifest.json").read_bytes()
    payload, rate, arrays, files = legacy_read(output)
    assert payload == published.manifest_bytes and rate == published.sample_rate
    for name, reference in published.references.items():
        assert files[name] == reference.file
        np.testing.assert_array_equal(arrays[name], published.outputs[name])


def test_published_reader_reports_missing_manifest_as_source_corrupt(tmp_path):
    with pytest.raises(RunError) as caught:
        read_published(tmp_path)
    assert caught.value.code == "source_corrupt"


def test_cli_stems_and_flac(rendered, tmp_path, capsys):
    _, output = rendered
    assert main(["export", "stems", str(output), "--out", str(tmp_path / "stems")]) == 0
    capsys.readouterr()
    with zipfile.ZipFile(tmp_path / "stems/stems.zip") as archive:
        assert archive.namelist() == ["bass.wav"]
    assert main(["export", "flac", str(output), "--out", str(tmp_path / "flac")]) == 0
    assert sf.info(tmp_path / "flac/mix.flac").subtype == "PCM_24"


def test_cli_wav_and_flac_select_named_outputs(rendered, tmp_path, capsys):
    _, output = rendered
    for kind, suffix in (("wav", "wav"), ("flac", "flac")):
        out = tmp_path / kind
        assert main(["export", kind, str(output), "--names", '["mix"]', "--out", str(out)]) == 0
        capsys.readouterr()
        audio = sorted(p.name for p in out.iterdir() if p.suffix == f".{suffix}")
        assert len(audio) == 1 and audio[0].startswith("mix")
    assert main(["export", "wav", str(output), "--names", '["nope"]', "--out", str(tmp_path / "x")]) != 0
    assert not (tmp_path / "x").exists()


def test_legacy_pcm_fallback_is_explicit(rendered, tmp_path):
    _, output = rendered
    (output / "render.json").unlink()
    shutil.rmtree(output / "render")
    _, arrays, origin = read(output)
    assert origin["kind"] == "published-pcm"
    assert arrays["mix"].max() < 1.0
    result = deliver(
        output,
        out=tmp_path / "float",
        command=Command("wav", "export", wav),
        params={"subtype": "FLOAT"},
    )
    assert json.loads(Path(result["manifest"]).read_text())["source"]["kind"] == "published-pcm"


@pytest.mark.parametrize("file", ["render/mix.npy", "receipt.json"])
def test_corruption_fails_without_pcm_fallback(rendered, tmp_path, file):
    _, output = rendered
    with (output / file).open("ab") as stream:
        stream.write(b"corrupt")
    with pytest.raises(RunError, match="hash mismatch"):
        deliver(output, out=tmp_path / "bad", command=Command("wav", "export", wav), params={})
    assert not (tmp_path / "bad").exists()


def test_failed_custom_export_keeps_source_and_existing_destination(rendered, tmp_path):
    _, output = rendered

    def broken(outputs, sample_rate, *, out):
        (out / "partial.txt").write_text("partial")
        raise RuntimeError("broken encoder")

    with pytest.raises(RunError, match="broken encoder"):
        deliver(
            output, out=tmp_path / "broken", command=Command("broken", "export", broken), params={}
        )
    assert not (tmp_path / "broken").exists()
    assert read(output)[1]
    existing = tmp_path / "existing"
    existing.mkdir()
    (existing / "keep").write_text("keep")
    with pytest.raises(RunError, match="already exists"):
        deliver(output, out=existing, command=Command("wav", "export", wav), params={})
    assert (existing / "keep").read_text() == "keep"


def test_run_delivery_failure_retains_completed_render_and_takes(tmp_path, monkeypatch):
    monkeypatch.setenv("TACTUS_POOL", str(tmp_path / "pool"))
    source = tmp_path / "song.py"
    source.write_text("""import numpy as np
from tactus.store import OutputStore
from pathlib import Path
def fail(*args): raise OSError("encoder failed")
OutputStore.add = fail

def render():
    Path("calls").write_text("one generation")
    x = np.random.default_rng().uniform(-0.5, 0.5, 10)
    return {"sample_rate": 8000, "outputs": {"mix": x}, "takes": {"part": x}}
""")
    output = tmp_path / "failed-run"
    with pytest.raises(RunError, match="completed render retained"):
        run(source, out=output)
    assert not (output / "manifest.json").exists()
    original = read(output)[1]["mix"]
    assert save_take(output, "part")["ref"]
    source.unlink()
    result = deliver(
        output,
        out=tmp_path / "retry",
        command=Command("wav", "export", wav),
        params={"subtype": "DOUBLE"},
    )
    np.testing.assert_array_equal(sf.read(result["files"]["mix.wav"])[0], original)
    assert (tmp_path / "calls").read_text() == "one generation"


@pytest.mark.parametrize("dtype", [np.float16, np.uint8])
@pytest.mark.parametrize("subtype", ["FLOAT", "DOUBLE"])
def test_floating_export_casts_every_supported_numeric_dtype(tmp_path, dtype, subtype):
    # render accepts real integer/float arrays beyond SoundFile's native input types.
    audio = np.array([0, 1, 2], dtype=dtype)
    wav({"mix": audio}, 8000, out=tmp_path, subtype=subtype)
    decoded, _ = sf.read(tmp_path / "mix.wav")
    np.testing.assert_array_equal(decoded, audio.astype(np.float64))


@pytest.mark.parametrize("stereo", [False, True])
def test_flac_and_stems_preserve_default_pcm24_rounding(tmp_path, stereo):
    from tactus.export import flac, stems
    from tactus.store import OutputStore

    # Exercise both sides of PCM24 rounding thresholds, plus clipping and exact values.
    fractions = np.array([-1.7, -0.51, -0.49, 0.49, 0.51, 1.7]) / 2**23
    audio = np.concatenate((fractions, [-1.5, -1, 0, 1, 1.5])).astype(np.float32)
    if stereo:
        audio = np.column_stack((audio, -audio))
    reference, levels = OutputStore(tmp_path / "wav", 48000).add("part", audio)
    expected, _ = sf.read(tmp_path / "wav" / reference.file, dtype="int32")
    delivery = tmp_path / "delivery"
    delivery.mkdir()
    result = flac({"part": audio}, 48000, out=delivery)
    decoded, _ = sf.read(delivery / "part.flac", dtype="int32")
    np.testing.assert_array_equal(decoded, expected)
    assert result["clipped_samples"]["part"] == levels["clipped_samples"]
    stems({"part": audio}, 48000, out=delivery)
    with zipfile.ZipFile(delivery / "stems.zip") as archive:
        assert archive.read("part.wav") == (tmp_path / "wav" / reference.file).read_bytes()


@pytest.mark.parametrize("subtype", ["PCM_24", "FLOAT", "DOUBLE"])
def test_wav_export_bytes_do_not_depend_on_when_they_are_written(tmp_path, subtype):
    import time

    audio = np.linspace(-0.5, 0.5, 96).reshape(48, 2)
    written = []
    for name in ("a", "b"):
        out = tmp_path / name
        out.mkdir()
        wav({"mix": audio}, 8000, out=out, subtype=subtype)
        written.append(next(iter(out.glob("*.wav"))).read_bytes())
        time.sleep(1.1)  # libsndfile stamps whole seconds into a float WAV's PEAK chunk
    assert written[0] == written[1] and b"PEAK" not in written[0][:200]


def test_prune_keeps_published_audio_and_takes_and_frees_the_checkpoint(rendered, tmp_path, capsys):
    _, output = rendered
    before = sum(f.stat().st_size for f in (output / "render").iterdir())
    marker = (output / "render.json").stat().st_size
    take = (output / "takes/raw/audio.npy").read_bytes()
    assert main(["prune", str(output)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["freed_bytes"] == before + marker
    assert report["runs"][str(output)] == {"freed_bytes": before + marker, "kind": "published-pcm"}
    assert not (output / "render.json").exists() and not (output / "render").exists()
    assert (output / "takes/raw/audio.npy").read_bytes() == take
    assert (output / "receipt.json").is_file()
    assert read(output).origin["kind"] == "published-pcm"
    assert main(["export", "wav", str(output), "--out", str(tmp_path / "pcm")]) == 0
    capsys.readouterr()
    assert main(["export", "wav", str(output), "--subtype", "DOUBLE", "--out", str(tmp_path / "f64")]) == 0
    capsys.readouterr()
    # original float64 precision is gone: the DOUBLE export now carries the PCM24 values
    assert sf.read(tmp_path / "f64/mix.wav", dtype="float64")[0][0] != pytest.approx(0.123456789123, abs=1e-9)
    assert prune(output) == {"freed_bytes": 0, "kind": "published-pcm"}


def test_prune_refuses_what_it_cannot_leave_readable(rendered, tmp_path, capsys):
    _, output = rendered
    assert main(["prune", str(tmp_path / "work")]) != 0
    assert "not a completed run" in capsys.readouterr().out
    next(output.glob("mix-*.wav")).write_bytes(b"damaged")
    assert main(["prune", str(output)]) != 0
    assert (output / "render.json").exists() and any((output / "render").iterdir())


def test_run_reports_checkpoint_size_and_can_skip_it(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("TACTUS_POOL", str(tmp_path / "pool"))
    source = tmp_path / "work" / "song.py"
    source.parent.mkdir()
    source.write_text("""import numpy as np
def render():
    raw = np.linspace(-0.5, 0.5, 4800)
    return {"sample_rate": 48000, "outputs": {"mix": raw, "bass": raw * 0.5}, "takes": {"raw": raw}}
""")
    kept = run(source, out=tmp_path / "kept")
    arrays = sum(f.stat().st_size for f in (tmp_path / "kept/render").glob("*.npy"))
    assert kept["render_bytes"] == arrays > 2 * 4800 * 8
    assert kept["render"] == str(tmp_path / "kept/render.json")

    assert main(["run", str(source), "--out", str(tmp_path / "lean"), "--no-checkpoint"]) == 0
    lean = json.loads(capsys.readouterr().out)
    assert lean["render"] is None and lean["render_bytes"] == 0
    assert not (tmp_path / "lean/render.json").exists() and not (tmp_path / "lean/render").exists()
    assert read(tmp_path / "lean").origin["kind"] == "published-pcm"
    assert save_take(tmp_path / "lean", "raw")["status"] == "ok"
    kept_mix = sf.read(next((tmp_path / "kept").glob("mix-*.wav")))[0]
    lean_mix = sf.read(next((tmp_path / "lean").glob("mix-*.wav")))[0]
    np.testing.assert_array_equal(kept_mix, lean_mix)


@pytest.mark.parametrize("names", ["mix,bass", '["mix", "bass"]'])
def test_cli_export_names_accepts_comma_separated_and_json(rendered, tmp_path, capsys, names):
    _, output = rendered
    out = tmp_path / "selected"
    assert main(["export", "wav", str(output), "--names", names, "--out", str(out)]) == 0
    capsys.readouterr()
    expected = json.loads((output / "manifest.json").read_text())["outputs"]
    assert sorted(p.name for p in out.glob("*.wav")) == sorted(
        reference["file"] for reference in expected.values()
    )


def test_cli_export_names_help_states_both_formats(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["export", "wav", "--help"])
    assert exc.value.code == 0
    text = capsys.readouterr().out
    assert "comma-separated" in text and "JSON list" in text
