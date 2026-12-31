"""Call trusted offline audio processors that implement the Tactus C ABI.

Compile separately against HEADER. Loading a library executes code inside the
Python process. Only load trusted binaries built for this ABI and architecture.

Reads: tactus_audio.h · ctypes · NumPy · process and synth validation
"""

from __future__ import annotations

import ctypes as ct
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock

import numpy as np

__all__ = ["HEADER", "bind"]

HEADER = Path(__file__).with_name("tactus_audio.h")
_Samples = ct.POINTER(ct.c_double)
_IDENTIFIER = re.compile(r"[a-zA-Z_][a-zA-Z_0-9]*")


class _Info(ct.Structure):
    _fields_ = [
        ("inputs", ct.c_uint32),
        ("outputs", ct.c_uint32),
        ("state_count", ct.c_uint32),
        ("param_count", ct.c_uint32),
        ("names", ct.POINTER(ct.c_char_p)),
    ]


class _Block(ct.Structure):
    _fields_ = [
        ("input", _Samples),
        ("output", _Samples),
        ("frames", ct.c_uint64),
        ("sample_rate", ct.c_double),
        ("inputs", ct.c_uint32),
        ("outputs", ct.c_uint32),
        ("params", _Samples),
        ("state", _Samples),
    ]


def _names(info: _Info) -> tuple[str, ...]:
    if info.param_count and not info.names:
        raise ValueError("missing native parameter names")
    names = []
    for index in range(info.param_count):
        raw = info.names[index]
        name = raw.decode("ascii") if raw and raw.isascii() else ""
        if not _IDENTIFIER.fullmatch(name):
            raise ValueError(f"invalid native parameter name at index {index}")
        names.append(name)
    if len(set(names)) != len(names):
        raise ValueError("duplicate native parameter names")
    return tuple(names)


def _pointer(array):
    return array.ctypes.data_as(_Samples) if array is not None and array.size else None


@dataclass(frozen=True, eq=False)
class _Processor:
    symbol: str
    inputs: int
    outputs: int
    parameters: tuple[str, ...]
    _render: Callable[..., int] = field(repr=False)
    _state: np.ndarray = field(repr=False)
    _lock: Lock = field(default_factory=Lock, repr=False)

    def reset(self) -> None:
        """Clear this instance's state before another independent take."""
        with self._lock:
            self._state.fill(0)

    def __call__(self, audio_or_frames, sample_rate: int, /, **controls: float) -> np.ndarray:
        """Process an audio block or generate a frame count using named scalar controls."""
        from .process import _audio, _rate, _scalar
        from .synth import _frames

        _rate(sample_rate)
        expected = set(self.parameters)
        if expected != controls.keys():
            missing = sorted(expected - controls.keys())
            extra = sorted(controls.keys() - expected)
            raise TypeError(f"{self.symbol}: missing {missing}, unexpected {extra}")
        params = np.array([_scalar(controls[key], key) for key in self.parameters])
        audio = None
        if self.inputs:
            audio = np.require(_audio(audio_or_frames), requirements=["C", "A"])
            frames = len(audio)
            layout = (frames,) if self.inputs == 1 else (frames, self.inputs)
            if audio.shape != layout:
                raise ValueError(f"{self.symbol} expects input shape {layout}, got {audio.shape}")
        else:
            frames = _frames(audio_or_frames)
        shape = (frames,) if self.outputs == 1 else (frames, self.outputs)
        # A partial write must fail instead of leaking uninitialized samples.
        output = np.full(shape, np.nan)
        if not frames:
            return output

        with self._lock:
            # ctypes releases the GIL. Serialize this instance and only commit
            # a block's state after checking both the status and the samples.
            state = self._state.copy()
            block = _Block(
                _pointer(audio),
                _pointer(output),
                frames,
                sample_rate,
                self.inputs,
                self.outputs,
                _pointer(params),
                _pointer(state),
            )
            status = self._render(ct.byref(block))
            if status:
                raise RuntimeError(f"{self.symbol} returned native status {status}")
            if not np.isfinite(output).all() or not np.isfinite(state).all():
                raise ValueError(f"{self.symbol} produced nonfinite output or state")
            self._state[:] = state
        return output


def bind(path: str | Path, *, symbol: str) -> _Processor:
    """Bind a trusted library's <symbol>_info_v1 and <symbol>_v1 exports.

    The result exposes inputs, outputs and ordered parameters from the library.
    Call processor(audio, sample_rate, **controls) or pass a frame count instead
    of audio for zero-input generators. Mono is (frames,), other layouts are
    (frames, channels). Each call returns fresh float64 audio. Each bind owns
    independent state across blocks. Call processor.reset() to clear it.
    """
    if not isinstance(symbol, str) or not _IDENTIFIER.fullmatch(symbol):
        raise ValueError("symbol must be a base C identifier")
    library = ct.CDLL(str(Path(path).expanduser().resolve(strict=True)))
    try:
        describe = library[f"{symbol}_info_v1"]
        render = library[f"{symbol}_v1"]
    except AttributeError as exc:
        raise ValueError(f"missing Tactus audio v1 exports for {symbol!r}") from exc
    describe.argtypes = []
    describe.restype = ct.POINTER(_Info)
    pointer = describe()
    if not pointer:
        raise ValueError(f"{symbol} returned null audio metadata")
    info = pointer.contents
    if not info.outputs:
        raise ValueError("native processor needs at least one output channel")
    names = _names(info)
    render.argtypes = [ct.POINTER(_Block)]
    render.restype = ct.c_int32
    return _Processor(symbol, info.inputs, info.outputs, names, render, np.zeros(info.state_count))
