"""Audition audio views and observe sound through DSP analysis and optional ML models.

analysis, models and views are independent lazy namespaces. Importing listen does not
load SciPy signal, Torch, model weights or optional inference packages.
"""

from importlib import import_module

__all__ = ["analysis", "models", "views"]


def __getattr__(name):
    if name in __all__:
        value = import_module(f"{__name__}.{name}")
        globals()[name] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(set(globals()) | set(__all__))
