"""Bounded, isolated DSP checks for dependencies whose wheel tags can hide bad binaries.

Doctor owns when these run; normal rendering and imports pay no probe cost.
Each engine runs in the selected interpreter, outside the parent process, so a
loader failure, native crash or hang still produces a diagnostic JSON response.
"""

from __future__ import annotations

import subprocess
import sys

_TIMEOUT = 30
_AUDIO = """
import numpy as np
rate = 44100
audio = (0.1 * np.sin(2 * np.pi * 440 * np.arange(88200) / rate)).astype(np.float32)
"""
_FINITE = """
assert result.size > 0, 'native engine returned no samples'
assert np.isfinite(result).all(), 'native engine returned non-finite samples'
"""
_PROBES = {
    "pedalboard": """
import numpy as np
import pedalboard
audio = np.linspace(-0.2, 0.2, 257, dtype=np.float32)
curve = np.linspace(-18.0, 0.0, len(audio))
result = pedalboard.Gain()(audio, 48000, automation={"gain_db": curve})
np.testing.assert_allclose(result, audio * 10 ** (curve / 20), atol=1e-7, rtol=2e-6)
assert hasattr(pedalboard.VST3Plugin, 'process_buses'), 'missing OpenMIRLab hosting API'
from pedalboard import configuration
assert callable(configuration.save), 'missing configuration persistence'
""",
    "pyqmdsp": _AUDIO
    + """
import pyqmdsp
result = pyqmdsp.beats(audio, rate)
assert np.isfinite(result['beats_s']).all(), 'non-finite beat positions'
""",
    **{
        f"pytimestretch.{backend}": _AUDIO
        + f"""
import pytimestretch
result = pytimestretch.time_stretch(audio, rate, duration_ratio=1.1, backend={backend!r})
assert result.shape == (97020,), 'unexpected stretched frame count'
"""
        + _FINITE
        for backend in ("rubberband", "signalsmith")
    },
    "pytimestretch.paulstretch": _AUDIO
    + """
import pytimestretch
result = pytimestretch.extreme_stretch(audio, rate, duration_ratio=1.1)
"""
    + _FINITE,
}


def _probe(script: str) -> dict[str, str]:
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-c", script],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=_TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"status": "error", "error": f"native probe timed out after {_TIMEOUT}s"}
    except OSError as exc:
        return {"status": "error", "error": str(exc)}
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()[-4000:]
        return {
            "status": "error",
            "error": f"native probe exited with code {result.returncode}: {detail}",
        }
    return {"status": "ok"}


def check_native_dependencies() -> dict[str, dict[str, str]]:
    """Exercise native plugin curves, QM-DSP and each bundled stretch engine."""
    return {name: _probe(script) for name, script in _PROBES.items()}
