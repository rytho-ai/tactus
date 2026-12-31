"""The stable package surface is task-oriented and independent of import order."""

import importlib
import subprocess
import sys

import pytest

import tactus


def test_public_entry_points():
    assert set(tactus.__all__) == {
        "sources", "theory", "timing", "synth", "instruments", "process",
        "plugin", "listen", "native", "runtime", "export", "daw",
    }
    for name in tactus.__all__:
        assert getattr(tactus, name) is importlib.import_module(f"tactus.{name}")
    assert callable(tactus.native.bind)
    assert callable(tactus.sources.load_audio)
    assert callable(tactus.runtime.run)
    assert not hasattr(tactus.runtime, "excerpt")
    assert "excerpt" in tactus.export.__all__
    assert callable(tactus.export.excerpt)
    assert callable(tactus.timing.steps.events)
    assert callable(tactus.instruments.piano)
    assert not hasattr(tactus.synth, "piano")
    assert callable(tactus.daw.reaper.execute)
    assert callable(tactus.daw.ableton.inspect_selection)
    assert callable(tactus.daw.bitwig.read)
    assert callable(tactus.export.dawproject)
    assert callable(tactus.export.read_dawproject)
    for name, module in tactus.listen.CATEGORIES.items():
        assert module is getattr(tactus.listen, name)


@pytest.mark.parametrize("name", [
    "analysis", "listen.analysis", "embeddings", "inputs", "devices", "dsp", "fx",
    "dawproject", "timemap", "run", "stage", "excerpt",
])
def test_retired_paths_do_not_shadow_modules(name):
    with pytest.raises(ModuleNotFoundError) as exc:
        importlib.import_module("tactus." + name)
    assert exc.value.name == "tactus." + name


def test_lightweight_imports():
    subprocess.run([sys.executable, "-c", """
import sys
from tactus import listen, native, plugin, sources, theory, timing
assert not {"scipy.signal", "torch", "numba"} & set(sys.modules)
assert callable(theory.Chord.parse)
assert callable(timing.timemap.validate)
"""], check=True)
