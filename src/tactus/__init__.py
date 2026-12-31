"""Produce music with Python. Public modules load on first use."""

from importlib import import_module as _import_module

__all__ = [
    "daw",
    "export",
    "instruments",
    "listen",
    "native",
    "plugin",
    "process",
    "runtime",
    "sources",
    "synth",
    "theory",
    "timing",
]


def __getattr__(name):
    if name in __all__:
        module = _import_module(f"{__name__}.{name}")
        globals()[name] = module
        return module
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(set(globals()) | set(__all__))
