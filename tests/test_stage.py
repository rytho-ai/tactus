"""Exercise `@stage`/`--reuse`: hits, misses, and what a call not reusable does instead."""

from __future__ import annotations

import json
import stat
from pathlib import Path

import numpy as np
import pytest

from tactus._inputs import pool
from tactus.runtime import RunError, run

COUNTER_SOURCE = """\
import numpy as np
from pathlib import Path
from tactus.runtime import stage

COUNTS = Path({counts!r})

@stage
def bed(*, gain: float = 1.0):
    with COUNTS.open("a", encoding="utf-8") as handle:
        handle.write("x")
    return np.full(8, gain, dtype=np.float32)

def render(*, gain: float = 1.0):
    return {{"sample_rate": 8000, "outputs": {{"bed": bed(gain=gain)}}}}
"""

TWO_STAGE_SOURCE = """\
import numpy as np
from pathlib import Path
from tactus.runtime import stage

COUNTS_A = Path({counts_a!r})
COUNTS_B = Path({counts_b!r})

@stage
def bed_a(*, gain: float = 1.0):
    with COUNTS_A.open("a", encoding="utf-8") as handle:
        handle.write("x")
    return np.full(8, gain, dtype=np.float32)

@stage
def bed_b(*, pad: float = 1.0):
    with COUNTS_B.open("a", encoding="utf-8") as handle:
        handle.write("x")
    return np.full(8, pad, dtype=np.float32)

def render(*, gain: float = 1.0, pad: float = 1.0):
    a = bed_a(gain=gain)
    b = bed_b(pad=pad)
    return {{"sample_rate": 8000, "outputs": {{"a": a, "b": b}}}}
"""

TOOL_SOURCE = """\
import numpy as np
from pathlib import Path
from tactus.runtime import stage, tool

TOOL_PATH = {tool_path!r}
COUNTS = Path({counts!r})

@stage
def bed(*, gain: float = 1.0):
    tool(TOOL_PATH)
    with COUNTS.open("a", encoding="utf-8") as handle:
        handle.write("x")
    return np.full(8, gain, dtype=np.float32)

def render(*, gain: float = 1.0):
    return {{"sample_rate": 8000, "outputs": {{"bed": bed(gain=gain)}}}}
"""

UNSUPPORTED_SOURCE = """\
import numpy as np
from pathlib import Path
from tactus.runtime import stage

COUNTS = Path({counts!r})

@stage
def bed(*, rng):
    with COUNTS.open("a", encoding="utf-8") as handle:
        handle.write("x")
    return np.full(8, rng.random(), dtype=np.float32)

def render():
    rng = np.random.default_rng(0)
    return {{"sample_rate": 8000, "outputs": {{"bed": bed(rng=rng)}}}}
"""

MATERIAL_SOURCE = """\
import numpy as np
from tactus.sources import material
from tactus.runtime import stage

REF = {ref!r}

@stage
def bed(*, gain: float = 1.0):
    material(REF)
    return np.full(8, gain, dtype=np.float32)

def render(*, gain: float = 1.0):
    return {{"sample_rate": 8000, "outputs": {{"bed": bed(gain=gain)}}}}
"""

DETERMINISTIC_SOURCE = """\
import numpy as np
from tactus.runtime import stage

@stage
def bed(*, gain: float = 1.0):
    return np.full(8, gain, dtype=np.float32)

def render(*, gain: float = 1.0):
    return {"sample_rate": 8000, "outputs": {"bed": bed(gain=gain)}}
"""


@pytest.fixture(autouse=True)
def scratch_pool(tmp_path, monkeypatch):
    monkeypatch.setenv("TACTUS_POOL", str(tmp_path / "pool"))


def write_source(tmp_path: Path, text: str, *, subdir: str = "work") -> Path:
    root = tmp_path / subdir
    root.mkdir(parents=True, exist_ok=True)
    path = root / "song.py"
    path.write_text(text, encoding="utf-8")
    return path


def read(path: str) -> dict:
    return json.loads(Path(path).read_text())


def test_hit_returns_identical_arrays_and_skips_the_body(tmp_path):
    counts = tmp_path / "counts.txt"
    entry = write_source(tmp_path, COUNTER_SOURCE.format(counts=str(counts)))

    first = run(entry, out=tmp_path / "first", reuse=True)
    second = run(entry, out=tmp_path / "second", reuse=True)

    assert counts.read_text() == "x"  # the body ran exactly once
    first_manifest = read(first["manifest"])
    second_manifest = read(second["manifest"])
    assert first_manifest["outputs"]["bed"] == second_manifest["outputs"]["bed"]

    first_receipt = read(first["receipt"])
    second_receipt = read(second["receipt"])
    assert first_receipt["reuse"] is True
    [first_stage] = first_receipt["stages"]
    [second_stage] = second_receipt["stages"]
    assert first_stage["reused"] is False
    assert first_stage["reason"] is None
    assert second_stage["reused"] is True
    assert second_stage["key"] == first_stage["key"]
    assert second_stage["reason"] is None


def test_changed_parameter_misses_only_the_stages_that_received_it(tmp_path):
    counts_a = tmp_path / "counts_a.txt"
    counts_b = tmp_path / "counts_b.txt"
    entry = write_source(
        tmp_path,
        TWO_STAGE_SOURCE.format(counts_a=str(counts_a), counts_b=str(counts_b)),
    )

    run(entry, out=tmp_path / "first", reuse=True)
    result = run(entry, out=tmp_path / "second", params={"pad": 0.25}, reuse=True)

    assert counts_a.read_text() == "x"  # bed_a's argument did not change: reused
    assert counts_b.read_text() == "xx"  # bed_b's argument changed: recomputed

    receipt = read(result["receipt"])
    by_name = {entry["name"]: entry for entry in receipt["stages"]}
    assert by_name["bed_a"]["reused"] is True
    assert by_name["bed_b"]["reused"] is False


def test_source_edit_misses_everything(tmp_path):
    counts = tmp_path / "counts.txt"
    entry = write_source(tmp_path, COUNTER_SOURCE.format(counts=str(counts)))

    run(entry, out=tmp_path / "first", reuse=True)
    entry.write_text(entry.read_text() + "\n# a harmless edit\n", encoding="utf-8")
    result = run(entry, out=tmp_path / "second", reuse=True)

    assert counts.read_text() == "xx"  # the body ran again
    [stage_entry] = read(result["receipt"])["stages"]
    assert stage_entry["reused"] is False


def test_changed_tool_file_misses(tmp_path):
    counts = tmp_path / "counts.txt"
    tool_path = tmp_path / "declared-tool.sh"
    tool_path.write_text("#!/bin/sh\necho v1\n")
    tool_path.chmod(tool_path.stat().st_mode | stat.S_IEXEC)
    entry = write_source(tmp_path, TOOL_SOURCE.format(tool_path=str(tool_path), counts=str(counts)))

    run(entry, out=tmp_path / "first", reuse=True)
    tool_path.write_text("#!/bin/sh\necho v2\n")
    tool_path.chmod(tool_path.stat().st_mode | stat.S_IEXEC)
    result = run(entry, out=tmp_path / "second", reuse=True)

    assert counts.read_text() == "xx"  # the tool changed underneath the same key: recomputed
    [stage_entry] = read(result["receipt"])["stages"]
    assert stage_entry["reused"] is False


def test_unsupported_argument_runs_uncached_with_a_reason(tmp_path):
    counts = tmp_path / "counts.txt"
    entry = write_source(tmp_path, UNSUPPORTED_SOURCE.format(counts=str(counts)))

    first = run(entry, out=tmp_path / "first", reuse=True)
    second = run(entry, out=tmp_path / "second", reuse=True)

    assert counts.read_text() == "xx"  # never cacheable, so the body always runs
    for result in (first, second):
        [stage_entry] = read(result["receipt"])["stages"]
        assert stage_entry["reused"] is False
        assert stage_entry["key"] is None
        assert stage_entry["reason"]


def test_receipt_materials_and_tools_match_a_full_render(tmp_path):
    material_path = tmp_path / "material.bin"
    material_path.write_bytes(b"stage material bytes")
    digest = pool.put(material_path)
    ref = f"sha256:{digest}"
    entry = write_source(tmp_path, MATERIAL_SOURCE.format(ref=ref))

    full = run(entry, out=tmp_path / "full")
    reused_first = run(entry, out=tmp_path / "reused-first", reuse=True)
    reused_second = run(entry, out=tmp_path / "reused-second", reuse=True)

    full_materials = read(full["receipt"])["materials"]
    first_materials = read(reused_first["receipt"])["materials"]
    second_materials = read(reused_second["receipt"])["materials"]
    assert full_materials == first_materials == second_materials == [{"ref": ref}]
    assert read(reused_second["receipt"])["stages"][0]["reused"] is True


def test_reuse_outputs_equal_outputs_without_it_for_a_deterministic_work(tmp_path):
    entry = write_source(tmp_path, DETERMINISTIC_SOURCE)

    without = run(entry, out=tmp_path / "without", params={"gain": 0.4})
    with_reuse = run(entry, out=tmp_path / "with-reuse", params={"gain": 0.4}, reuse=True)

    assert (
        read(without["manifest"])["outputs"]["bed"]
        == read(with_reuse["manifest"])["outputs"]["bed"]
    )


def test_without_reuse_nothing_is_cached(tmp_path):
    entry = write_source(tmp_path, DETERMINISTIC_SOURCE)

    result = run(entry, out=tmp_path / "out")

    receipt = read(result["receipt"])
    assert receipt["reuse"] is False
    assert receipt["stages"] == []
    assert not (pool.default_pool_dir() / "stages").exists()


@pytest.mark.parametrize(
    "damage",
    [
        "missing-array",
        "changed-array",
        "truncated-array",
        "missing-entry",
        "invalid-json",
        "changed-metadata",
        "legacy-entry",
    ],
)
def test_damaged_cache_fails_without_regenerating_performance(tmp_path, damage):
    counts = tmp_path / "counts.txt"
    entry = write_source(tmp_path, COUNTER_SOURCE.format(counts=str(counts)))
    first = run(entry, out=tmp_path / "first", reuse=True)
    key = read(first["receipt"])["stages"][0]["key"]
    cache = pool.default_pool_dir() / "stages" / key
    metadata_path = cache / "entry.json"
    array_path = cache / "arr-0.npy"
    if damage == "missing-array":
        array_path.unlink()
    elif damage == "changed-array":
        np.save(array_path, np.full(8, 0.25, dtype=np.float32))
    elif damage == "truncated-array":
        array_path.write_bytes(array_path.read_bytes()[:20])
    elif damage == "missing-entry":
        metadata_path.unlink()
    elif damage == "invalid-json":
        metadata_path.write_text("{")
    else:
        metadata = read(str(metadata_path))
        if damage == "legacy-entry":
            metadata = {k: metadata[k] for k in ("result", "materials", "tools")}
        else:
            metadata["result"] = ["null"]
        metadata_path.write_text(json.dumps(metadata))

    out = tmp_path / "failed"
    with pytest.raises(RunError) as caught:
        run(entry, out=out, reuse=True)
    assert caught.value.code == (
        "cache_incompatible" if damage == "legacy-entry" else "cache_corrupt"
    )
    assert str(cache) in str(caught.value)
    assert "without --reuse" in str(caught.value)
    assert counts.read_text() == "x"
    assert cache.is_dir() and not out.exists()

    # Explicitly choosing not to reuse still works, without mutating the old cache.
    run(entry, out=tmp_path / "regenerated")
    assert counts.read_text() == "xx"


def test_entry_written_while_its_source_changed_is_discarded(tmp_path):
    counts = tmp_path / "counts.txt"
    text = COUNTER_SOURCE.format(counts=str(counts)).replace(
        '    return {"sample_rate"',
        '    Path(__file__).write_text(Path(__file__).read_text() + "\\n# edited\\n")\n'
        '    return {"sample_rate"',
    )
    entry = write_source(tmp_path, text)
    result = run(entry, out=tmp_path / "first", reuse=True)
    receipt = read(result["receipt"])
    [stage_entry] = receipt["stages"]
    assert receipt["source_changed"]["stage_entries_discarded"] == [stage_entry["key"]]
    assert not (tmp_path / "pool" / "stages" / stage_entry["key"]).exists()


MODULAR_FILES = {
    "song.py": """\
import numpy as np
import mix
import stretch

def render(*, level: float = 1.0):
    stretch.LEVEL = level
    return {"sample_rate": 8000, "outputs": {"mix": mix.mix(stretch.stretch(gain=0.5))}}
""",
    "stretch.py": """\
import numpy as np
from pathlib import Path
from tactus.runtime import stage
from config import FACTOR
import helpers

COUNTS = Path({counts!r})
LEVEL = 1.0

@stage
def stretch(*, gain: float):
    with COUNTS.open("a", encoding="utf-8") as handle:
        handle.write("x")
    return helpers.shape(np.full(8, gain * FACTOR * LEVEL, dtype=np.float32))
""",
    "helpers.py": "def shape(audio):\n    return audio\n",
    "config.py": "FACTOR = 1.0\n",
    "mix.py": "def mix(audio):\n    return audio * 0.5\n",
}


def write_modular(tmp_path: Path, counts: Path) -> Path:
    root = tmp_path / "work"
    root.mkdir()
    for name, text in MODULAR_FILES.items():
        (root / name).write_text(text.replace("{counts!r}", repr(str(counts))), encoding="utf-8")
    return root / "song.py"


def append(path: Path, text: str) -> None:
    path.write_text(path.read_text(encoding="utf-8") + text, encoding="utf-8")


def test_stage_key_follows_the_source_it_reaches(tmp_path):
    counts = tmp_path / "counts.txt"
    entry = write_modular(tmp_path, counts)
    root = entry.parent
    first = read(run(entry, out=tmp_path / "r1", reuse=True)["receipt"])
    [call] = first["stages"]
    assert call["source"] == ["helpers.py", "stretch.py"]
    assert call["source_reason"] is None

    # Neither the mixer, the entry, nor a comment beside an imported constant is reached.
    append(root / "mix.py", "\n# louder mixer\n")
    append(root / "song.py", "\n# arrangement note\n")
    append(root / "config.py", "# a note\n")
    second = read(run(entry, out=tmp_path / "r2", reuse=True)["receipt"])
    assert counts.read_text() == "x"
    assert second["stages"][0]["reused"] is True

    # A reached helper's edit, an imported value and a value set at runtime all miss.
    for step, change in enumerate(
        [
            lambda: append(root / "helpers.py", "\n# helper edit\n"),
            lambda: (root / "config.py").write_text("FACTOR = 2.0\n"),
        ]
    ):
        change()
        receipt = read(run(entry, out=tmp_path / f"miss-{step}", reuse=True)["receipt"])
        assert receipt["stages"][0]["reused"] is False
    receipt = read(
        run(entry, out=tmp_path / "level", params={"level": 0.5}, reuse=True)["receipt"]
    )
    assert receipt["stages"][0]["reused"] is False
    assert counts.read_text() == "xxxx"


def test_stage_that_imports_in_its_body_is_keyed_on_every_file(tmp_path):
    counts = tmp_path / "counts.txt"
    entry = write_modular(tmp_path, counts)
    stretch = entry.parent / "stretch.py"
    stretch.write_text(
        stretch.read_text().replace("    with COUNTS", "    import helpers\n    with COUNTS")
    )
    first = read(run(entry, out=tmp_path / "r1", reuse=True)["receipt"])
    [call] = first["stages"]
    assert "imports inside its body" in call["source_reason"]
    assert call["source"] == sorted(MODULAR_FILES)
    append(entry.parent / "mix.py", "\n# louder mixer\n")
    second = read(run(entry, out=tmp_path / "r2", reuse=True)["receipt"])
    assert second["stages"][0]["reused"] is False
    assert counts.read_text() == "xx"


def test_unattributable_global_is_keyed_on_every_file(tmp_path):
    counts = tmp_path / "counts.txt"
    entry = write_modular(tmp_path, counts)
    stretch = entry.parent / "stretch.py"
    stretch.write_text(
        stretch.read_text()
        .replace("LEVEL = 1.0", "LEVEL = 1.0\nRNG = np.random.default_rng(0)")
        .replace("    with COUNTS", "    RNG\n    with COUNTS")
    )
    [call] = read(run(entry, out=tmp_path / "r1", reuse=True)["receipt"])["stages"]
    assert "Generator" in call["source_reason"]
    assert call["source"] == sorted(MODULAR_FILES)


def test_object_that_breaks_the_reach_walk_falls_back_without_failing_the_run(tmp_path):
    counts = tmp_path / "counts.txt"
    entry = write_modular(tmp_path, counts)
    stretch = entry.parent / "stretch.py"
    stretch.write_text(
        stretch.read_text()
        .replace(
            "LEVEL = 1.0",
            "LEVEL = 1.0\nclass Proxy:\n    def __call__(self):\n        pass\n"
            "    def __getattr__(self, name):\n"
            "        raise RuntimeError('lazy proxy')\nPROXY = Proxy()",
        )
        .replace("    with COUNTS", "    PROXY\n    with COUNTS")
    )
    [call] = read(run(entry, out=tmp_path / "r1", reuse=True)["receipt"])["stages"]
    assert "RuntimeError" in call["source_reason"]
    assert call["source"] == sorted(MODULAR_FILES)
