"""Tactus: produce music with code. Built for agents.

Where things live: `timing` (musical time and placement), `synth` (sound sources),
`dsp` (array processing), `fx` (hosted plugins), `devices` (notes and samples),
`listen` (audition views, measurements and optional models), `dawproject` (project exchange) and
`daw` (handoff, live push and retained edits).

`listen.analysis` owns level, spectral, rhythm, join and pitch observations.
`analysis` remains its compatibility entry. Both analysis and music devices load on
first access, so importing Tactus does not
import SciPy's signal package until an analysis (or DSP/synthesis) needs it.

Reads: importlib · lazy analysis/devices/dsp/synth · runtime and material exports
"""

import importlib

from . import fx, timemap, timing
from .excerpt import excerpt
from .inputs import MaterialError, ToolError, load_audio, material, tool
from .render_store import LoadedRender, load_render
from .run import InvalidParameters, RenderResult, RunError, run
from .stage import stage
from .store import AudioRef
from .takes import load_take

__all__ = [
    "AudioRef",
    "InvalidParameters",
    "LoadedRender",
    "MaterialError",
    "RenderResult",
    "RunError",
    "ToolError",
    "analysis",
    "excerpt",
    "fx",
    "listen",
    "load_audio",
    "load_render",
    "load_take",
    "material",
    "run",
    "stage",
    "timemap",
    "timing",
    "tool",
]


_LAZY = ("listen", "analysis", "devices", "dsp", "synth")


def __dir__():
    return sorted(set(globals()) | set(_LAZY))


def __getattr__(name):
    if name in _LAZY:
        return importlib.import_module("." + name, __name__)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
