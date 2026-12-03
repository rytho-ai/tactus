"""Compatibility alias for tactus.listen.analysis._analysis_kernels."""

import sys
from importlib import import_module

sys.modules[__name__] = import_module("tactus.listen.analysis._analysis_kernels")
