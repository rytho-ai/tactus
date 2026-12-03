"""Compatibility alias for tactus.listen.models, including loaded submodules."""

import sys
from importlib import import_module

_models = import_module("tactus.listen.models")
# The public model barrel already imports every adapter/helper, without importing
# Torch. Alias those module objects as well so classes, caches and patches agree.
for _name, _module in tuple(sys.modules.items()):
    if _name.startswith("tactus.listen.models."):
        sys.modules[_name.replace("tactus.listen.models", __name__, 1)] = _module
sys.modules[__name__] = _models
