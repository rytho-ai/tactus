"""Compatibility alias for tactus.listen.analysis.rhythm."""

import sys
from importlib import import_module

sys.modules[__name__] = import_module("tactus.listen.analysis.rhythm")
