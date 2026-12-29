"""Keep the plugin reference in step with the actual run contract."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tactus.export import excerpt
from tactus.runtime import RunError, run

PLUGIN_DIR = Path(__file__).parents[1] / "skills"


def _skill_text() -> str:
    """One maintained execution contract shared by the plugin skills."""
    return (PLUGIN_DIR / "references" / "runtime.md").read_text(encoding="utf-8")


SOURCE = """\
import numpy as np

def render(*, gain: float = 0.5):
    return {"sample_rate": 8000, "outputs": {"tone": np.full(8, gain)}}
"""


def _missing_keys(document: dict, text: str) -> list[str]:
    return [key for key in document if f"`{key}`" not in text and f'"{key}"' not in text]


def test_skill_names_every_manifest_and_receipt_field(tmp_path, monkeypatch):
    monkeypatch.setenv("TACTUS_POOL", str(tmp_path / "pool"))
    entry = tmp_path / "work" / "song.py"
    entry.parent.mkdir()
    entry.write_text(SOURCE, encoding="utf-8")
    result = run(entry, out=tmp_path / "out")
    text = _skill_text()
    manifest = json.loads(Path(result["manifest"]).read_text())
    receipt = json.loads(Path(result["receipt"]).read_text())
    missing = [
        key for document in (manifest, receipt, result) for key in _missing_keys(document, text)
    ]
    assert not missing, f"The skill does not document: {missing}"
    assert f"`format_version` {manifest['format_version']}" in text
    assert "`peak_dbfs`" in text
    assert "`clipped_samples`" in text
    assert "`levels`" in text
    assert f"`format_version` {receipt['format_version']}" in text


@pytest.mark.parametrize(
    "selection", [{"range": [0.0, 0.0005]}, {"beat_grid": [0.0, 0.0005], "beats": [1, 2]}]
)
def test_skill_names_every_excerpt_manifest_field(tmp_path, monkeypatch, selection):
    monkeypatch.setenv("TACTUS_POOL", str(tmp_path / "pool"))
    entry = tmp_path / "work" / "song.py"
    entry.parent.mkdir()
    entry.write_text(SOURCE, encoding="utf-8")
    run(entry, out=tmp_path / "full")
    result = excerpt(tmp_path / "full", out=tmp_path / "cut", outputs=["tone"], **selection)
    text = _skill_text()
    manifest = json.loads(Path(result["manifest"]).read_text())
    missing = _missing_keys(manifest, text)
    assert not missing, f"The skill does not document: {missing}"
    # Nested keys an excerpt manifest adds beyond the plain-run fields already checked above.
    missing_range = _missing_keys(manifest["range"], text)
    assert not missing_range, f"The skill does not document range fields: {missing_range}"
    missing_source = _missing_keys(manifest["source"], text)
    assert not missing_source, f"The skill does not document source fields: {missing_source}"
    assert "`source_frames`" in text
    assert "`tactus excerpt" in text


STAGE_SOURCE = """\
import numpy as np
from tactus.runtime import stage

@stage
def tone(*, gain: float = 0.5):
    return np.full(8, gain)

def render(*, gain: float = 0.5):
    return {"sample_rate": 8000, "outputs": {"tone": tone(gain=gain)}}
"""


def test_skill_names_every_stage_field(tmp_path, monkeypatch):
    monkeypatch.setenv("TACTUS_POOL", str(tmp_path / "pool"))
    entry = tmp_path / "work" / "song.py"
    entry.parent.mkdir()
    entry.write_text(STAGE_SOURCE, encoding="utf-8")
    result = run(entry, out=tmp_path / "out", reuse=True)
    text = _skill_text()
    receipt = json.loads(Path(result["receipt"]).read_text())
    [stage_entry] = receipt["stages"]
    missing_stage = _missing_keys(stage_entry, text)
    assert not missing_stage, f"The skill does not document stage fields: {missing_stage}"
    assert "`--reuse`" in text
    assert "@stage" in text


def test_skill_names_every_error_phase():
    text = _skill_text()
    phases = {"request", "load", "bind", "execute", "validate", "publish"}
    assert all(f"`{phase}`" in text for phase in phases)
    assert RunError("x", "request", "").exit_code == 2
    assert RunError("x", "execute", "").exit_code == 1
    assert RunError("cancelled", "execute", "").exit_code == 130
