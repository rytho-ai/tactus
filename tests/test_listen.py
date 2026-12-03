"""Canonical listening namespaces and the legacy entry points share one implementation."""

import json
import subprocess
import sys

import numpy as np
import pytest
import soundfile as sf

from tactus.cli import main
from tactus.listen.analysis import image, spectral


@pytest.mark.parametrize("command", ["listen", "analyze"])
def test_cli_scalar_results_and_callable_identity(command, tmp_path, capsys):
    path = tmp_path / "tone.wav"
    sf.write(path, np.full(4800, 0.25), 48000, subtype="DOUBLE")
    assert main([command, "level", "sample_peak", str(path), "--json"]) == 0
    [report] = json.loads(capsys.readouterr().out)
    assert report["analysis"] == "level.sample_peak"
    assert report["result"]["sample_peak_dbfs"] == pytest.approx(20 * np.log10(0.25))
    assert (
        report["provenance"]["callable"]["callable"] == "tactus.listen.analysis.level:sample_peak"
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




@pytest.mark.parametrize("legacy_first", [True, False])
def test_analysis_import_orders_share_the_canonical_modules(legacy_first):
    subprocess.run(
        [sys.executable, "-c", """
import importlib, sys
for suffix in ('level', 'schema', '_features', '_analysis_kernels', 'pitch'):
    old = 'tactus.analysis.' + suffix
    new = 'tactus.listen.analysis.' + suffix
    first, second = (old, new) if sys.argv[1] == 'True' else (new, old)
    assert importlib.import_module(first) is importlib.import_module(second)
from tactus import analysis
from tactus.listen import analysis as canonical
assert analysis.CATEGORIES is canonical.CATEGORIES
assert analysis.image is canonical.image
assert 'torch' not in sys.modules
""", str(legacy_first)], check=True,
    )
