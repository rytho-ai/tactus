"""Observe sound through DSP analysis and optional ML models.

Analysis is a lazy namespace; model adapters are integrated separately. Importing listen does not
load SciPy signal, Torch, model weights or optional inference packages.
"""

from importlib import import_module

__all__ = ["analysis"]


def __getattr__(name):
    if name in __all__:
        value = import_module(f"{__name__}.{name}")
        globals()[name] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(set(globals()) | set(__all__))
