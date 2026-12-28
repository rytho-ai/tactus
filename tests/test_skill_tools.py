"""Installed analysis helper preserves map offsets, wrap positions and audio identity."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

from tactus.runtime import run

SKILLS = Path(__file__).parents[1] / "skills"


def invoke(script, *arguments):
    return subprocess.run(
        [sys.executable, str(script), *map(str, arguments)],
        capture_output=True, text=True, check=False,
    )


def test_segment_inspector_resolves_local_offsets_and_wrap(tmp_path):
    source = tmp_path / "song.py"
    source.write_text(
        """import numpy as np

def render():
    wave = np.sin(2 * np.pi * 440 * np.arange(48000) / 48000) * 0.2
    return {"sample_rate": 48000, "outputs": {"mix": wave}, "map": {
        "outputs": {"mix": {"grid": {"bars": [0, 12000, 24000, 36000]}}},
        "segments": {"part": {"output": "mix", "start": 12000, "end": 48000,
                              "loop": True, "joins": [{"at": [6000]}, {"at": "bars"}]}}
    }}
"""
    )
    saved = tmp_path / "run"
    run(source, out=saved)
    copied = tmp_path / "measure"
    shutil.copytree(SKILLS / "listen", copied)
    result = invoke(copied / "scripts" / "inspect_segment.py", saved, "part")
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["arguments"] == {
        "at_s": [0.375, 0.5, 0.75], "reference_s": [0.5, 0.75], "wrap_range_s": [0.25, 1.0],
    }
    assert [item["kind"] for item in report["result"]["joins"]] == ["join"] * 3 + ["wrap"]
    manifest = json.loads((saved / "manifest.json").read_text())
    assert report["source_sha256"] == manifest["outputs"]["mix"]["sha256"]
