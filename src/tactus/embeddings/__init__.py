"""Compatibility imports; new code uses tactus.listen.models.

The implementation and public capability contracts live in listen.models.
This alias neither loads weights nor imports optional model dependencies.
"""

from ..listen.models import *
from ..listen.models import __all__ as __all__
from ..listen.models import _resample as _resample
from ..listen.models import _unit as _unit
