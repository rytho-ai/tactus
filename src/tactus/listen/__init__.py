"""Audition audio views and observe sound through DSP analysis and optional ML models.

Measurements, models and views are independent lazy namespaces. Importing listen does not
load SciPy signal, Torch, model weights or optional inference packages.
"""

from importlib import import_module

_MODULES = ("level", "mix", "pitch", "rhythm", "join", "spectral", "schema", "models", "views")
_EXPORTS = {
    "CATEGORIES": "_catalog",
    "audition": "_audition",
    "image": "_image",
    "band_power_curve": "mix",
    "column_stats": "_operations",
    "compare": "_operations",
    "event_reduce": "_operations",
    "frequency_quantiles": "_operations",
    "mean_spectrum": "_operations",
    "power_ratio_db": "_operations",
}
__all__ = [
    "CATEGORIES", "audition", "band_power_curve", "column_stats", "compare", "event_reduce",
    "frequency_quantiles", "image", "join", "level", "mean_spectrum", "mix", "models", "pitch",
    "power_ratio_db", "rhythm", "schema", "spectral", "views",
]


def __getattr__(name):
    if name in __all__:
        module = import_module(f"{__name__}.{_EXPORTS.get(name, name)}")
        value = module if name in _MODULES else getattr(module, name)
        globals()[name] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(set(globals()) | set(__all__))
