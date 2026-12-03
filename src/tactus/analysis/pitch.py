"""Compatibility alias for tactus.listen.analysis.pitch."""

import sys
from importlib import import_module

sys.modules[__name__] = import_module("tactus.listen.analysis.pitch")
