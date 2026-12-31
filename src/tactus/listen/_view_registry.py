"""Project-local listening recipes. Registration inspects functions without running them.

Each registry owns its definitions. Rendering uses the same finite float64 audio
contract as the built-in views and never substitutes a stem sum for a master.
"""

import inspect
from collections.abc import Callable, Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass

import numpy as np

from .. import process as dsp


@dataclass(frozen=True)
class _View:
    fn: Callable
    stems: tuple[str, ...]
    original: bool
    options: dict


def _defaults(fn: Callable) -> dict:
    if (
        not inspect.isfunction(fn)
        or inspect.iscoroutinefunction(fn)
        or inspect.isgeneratorfunction(fn)
        or inspect.isasyncgenfunction(fn)
    ):
        raise TypeError("a view must be a synchronous Python function returning audio")
    params = list(inspect.signature(fn).parameters.values())
    if len(params) < 3 or any(
        p.kind not in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD) for p in params[:3]
    ):
        raise TypeError("a view must accept (audio, stems, sr, *, ...)")
    options = {}
    for param in params[3:]:
        if param.kind != param.KEYWORD_ONLY or param.default is param.empty:
            raise TypeError("view options must be keyword-only with defaults")
        if param.name in {"self", "name", "audio", "stems", "sr"}:
            raise TypeError(f"reserved view option: {param.name}")
        options[param.name] = param.default
    return options


class ViewRegistry:
    """Collect custom listening views in one project. No global registration or I/O.

    A recipe receives (audio, stems, sr) and optional keyword-only parameters with
    defaults. Declare the required source names for discovery before rendering.
    The original mix and stems are distinct sources, all on the same sample clock.
    """

    def __init__(self) -> None:
        self._entries: dict[str, _View] = {}

    def register(
        self, name: str, *, stems: Sequence[str] = (), original: bool = False
    ) -> Callable:
        """Decorate a function and return it unchanged. Duplicate names fail locally."""
        if not isinstance(name, str) or not name.strip():
            raise ValueError("view name must be a nonempty string")
        if isinstance(stems, str) or not isinstance(stems, Sequence):
            raise TypeError("stems must be a sequence of names, e.g. ['drums']")
        keys = tuple(stems)
        if any(not isinstance(k, str) or not k.strip() for k in keys):
            raise ValueError("stem names must be nonempty strings")
        if len(set(keys)) != len(keys):
            raise ValueError("duplicate stem names")
        if not isinstance(original, bool):
            raise TypeError("original must be a bool")

        def attach(fn):
            if name in self._entries:
                raise ValueError(f"duplicate view: {name!r}")
            self._entries[name] = _View(fn, keys, original, deepcopy(_defaults(fn)))
            return fn

        return attach

    def names(self) -> tuple[str, ...]:
        """Return just this registry's custom names in registration order."""
        return tuple(self._entries)

    def describe(self, name: str) -> dict:
        """Inspect a recipe without loading audio or calling its function.

        Return a dict with "stems" (tuple of required stem names), "original"
        (bool indicating whether the master is required) and "options"
        (a deep copy of the keyword defaults keyed by option name).
        """
        view = self._entries[name]
        return {"stems": view.stems, "original": view.original, "options": deepcopy(view.options)}

    def render(
        self,
        name: str,
        audio: np.ndarray | None,
        stems: Mapping[str, np.ndarray] | None,
        sr: int,
        **options,
    ) -> np.ndarray:
        """Run a named view on aligned audio at sr Hz. Pass None for unused sources.

        All supplied arrays are exposed read-only, including extra stems. At least one
        source is required. Return independent float64 audio of the same shape, without
        normalization. Only run trusted Python functions.
        """
        view = self._entries[name]
        dsp._rate(sr)
        if view.original and audio is None:
            raise ValueError(f"{name!r} requires the original mix")
        if stems is not None and not isinstance(stems, Mapping):
            raise TypeError("stems must map names to audio arrays")
        for key in view.stems:
            if stems is None or key not in stems:
                raise KeyError(f"{name!r} requires stem {key!r}")
        unknown = options.keys() - view.options.keys()
        if unknown:
            raise TypeError(f"unknown options for {name!r}: {sorted(unknown)}")

        shape = None

        def source(samples, label):
            nonlocal shape
            x = dsp._audio(samples).view()
            if shape is None:
                shape = x.shape
            if x.shape != shape:
                raise ValueError(f"{label} has shape {x.shape}, expected {shape}")
            x.flags.writeable = False
            return x

        mix = None if audio is None else source(audio, "original")
        tracks = None if stems is None else {k: source(v, f"stem {k!r}") for k, v in stems.items()}
        if shape is None:
            raise ValueError("supply the original mix or at least one stem")
        defaults = deepcopy(view.options)
        result = dsp._audio(view.fn(mix, tracks, sr, **(defaults | options)))
        if result.shape != shape:
            raise ValueError(f"view {name!r} returned shape {result.shape}, expected {shape}")
        return result.copy()
