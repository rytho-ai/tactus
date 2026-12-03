"""Async observer settle helper for Bitwig Studio's Controller API."""

from __future__ import annotations

import math
import time
from collections.abc import Callable

from ..bitwig import BridgeTimeout


def wait_until[T](
    probe: Callable[[], T],
    predicate: Callable[[T], bool],
    *,
    timeout: float = 3.0,
    interval: float = 0.08,
    description: str = "Bitwig state",
) -> T:
    """Poll `probe()` until `predicate(value)` holds or `timeout` elapses."""
    if type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be a finite positive number of seconds")
    if type(interval) not in (int, float) or not math.isfinite(interval) or interval <= 0:
        raise ValueError("interval must be a finite positive number of seconds")
    deadline = time.monotonic() + timeout
    last = probe()
    while not predicate(last):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise BridgeTimeout(
                f"Timed out after {timeout}s waiting for {description} to settle; "
                f"last observed: {last!r}"
            )
        time.sleep(min(interval, remaining))
        last = probe()
    return last
