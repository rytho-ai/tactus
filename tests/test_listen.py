"""Listening tools load independently of optional models."""

import json
import subprocess
import sys

import numpy as np
import pytest
import soundfile as sf

from tactus.cli import main
from tactus.listen import image, spectral


def test_listen_and_models_stay_lazy_and_independent_of_dsp_analysis():
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
import tactus
assert 'listen' in dir(tactus)
assert 'tactus.listen' not in sys.modules
assert 'tactus.listen.level' not in sys.modules
from tactus import listen
assert {'level', 'models', 'views'} <= set(dir(listen))
assert 'tactus.listen.views' not in sys.modules
assert 'tactus.listen.level' not in sys.modules
assert 'tactus.listen.models' not in sys.modules
from tactus.listen.models import Clap, FineLAP, SparseSteering
for model in (Clap(), FineLAP(), SparseSteering()):
    assert not model.is_loaded
assert 'tactus.listen.level' not in sys.modules
assert 'scipy.signal' not in sys.modules
assert listen.views.side([[1, -1]], 48000).tolist() == [[1, 1]]
assert 'tactus.listen.level' not in sys.modules
assert all(name not in sys.modules for name in ('torch', 'transformers', 'muq', 'steerable_retrieval'))
""",
        ],
        check=True,
    )


@pytest.mark.parametrize("command", ["listen", "analyze"])
def test_cli_scalar_results_and_callable_identity(command, tmp_path, capsys):
    path = tmp_path / "tone.wav"
    sf.write(path, np.full(4800, 0.25), 48000, subtype="DOUBLE")
    assert main([command, "level", "sample_peak", str(path), "--json"]) == 0
    [report] = json.loads(capsys.readouterr().out)
    assert report["analysis"] == "level.sample_peak"
    assert report["result"]["sample_peak_dbfs"] == pytest.approx(20 * np.log10(0.25))
    assert (
        report["provenance"]["callable"]["callable"] == "tactus.listen.level:sample_peak"
    )


@pytest.mark.parametrize("command", ["listen", "analyze"])
def test_cli_numerical_attachments_and_image_use_the_same_result(command, tmp_path, capsys):
    rate = 22050
    audio = 0.1 * np.sin(2 * np.pi * 440 * np.arange(2205) / rate)
    path = tmp_path / "tone.wav"
    sf.write(path, audio, rate, subtype="DOUBLE")
    out = tmp_path / command
    assert main([command, "spectral", "mel", str(path), "--out", str(out), "--image"]) == 0
    report = json.loads(capsys.readouterr().out)
    direct = spectral.mel(audio, rate)
    for name, value in direct.items():
        if isinstance(value, np.ndarray):
            ref = report["result"][name]
            with np.load(ref["file"]) as arrays:
                np.testing.assert_array_equal(value, arrays[ref["key"]])
    artifact = next(out.rglob("image.svg"))
    assert artifact.read_text() == image(direct, title="spectral.mel")
    assert json.loads(artifact.with_name("result.json").read_text()) == report


@pytest.mark.parametrize("command", ["listen", "analyze"])
def test_command_help_does_not_load_models(command):
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
from tactus.cli import main
try:
    main([sys.argv[1], '--help'])
except SystemExit as exc:
    assert exc.code == 0
assert 'tactus.listen.models' not in sys.modules
assert 'torch' not in sys.modules
""",
            command,
        ],
        check=True,
        capture_output=True,
    )


def test_model_instances_reuse_the_same_feature_cache(tmp_path, monkeypatch):
    from tactus.listen.models import Clap
    from tactus.listen.models._core import _unit

    monkeypatch.setattr(
        Clap, "_encode_audio", lambda self, arrays, padding: _unit([[1.0, 2.0]] * len(arrays))
    )
    audio = np.full(2400, 0.1, np.float32)
    before = Clap(cache_dir=tmp_path).embed_audio(audio, 24000)
    files = sorted(tmp_path.glob("*.npy"))
    assert files

    def unexpected(*args):
        pytest.fail("namespace relocation must not invalidate the feature cache")

    monkeypatch.setattr(Clap, "_encode_audio", unexpected)
    model = Clap(cache_dir=tmp_path)
    after = model.embed_audio(audio, 24000)
    np.testing.assert_array_equal(before["embeddings"], after["embeddings"])
    assert before["space"] == after["space"]
    assert before["model"] == after["model"]
    assert files == sorted(tmp_path.glob("*.npy"))
    assert not model.is_loaded
