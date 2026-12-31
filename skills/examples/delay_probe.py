"""Probe the wet-only feedback delay with an impulse and a silent channel."""

import json

import numpy as np

from tactus import process

RATE = 48_000
SPACING = 480
FEEDBACK = 0.5
INPUT_FRAMES = 64
TAIL_FRAMES = 3 * SPACING


def probe():
    dry = np.zeros((INPUT_FRAMES, 2))
    dry[0, 0] = 1.0
    wet = process.delay(
        dry,
        RATE,
        delay_seconds=SPACING / RATE,
        feedback=FEEDBACK,
        tail_seconds=TAIL_FRAMES / RATE,
    )
    frames = np.arange(1, 4) * SPACING
    expected = np.zeros((INPUT_FRAMES + TAIL_FRAMES, 2))
    expected[frames, 0] = FEEDBACK ** np.arange(len(frames))
    np.testing.assert_allclose(wet, expected, rtol=0, atol=1e-12)
    np.testing.assert_equal(np.flatnonzero(dry[:, 0]), [0])
    return {
        "sample_rate": RATE,
        "echo_frames": frames.tolist(),
        "echo_amplitudes": wet[frames, 0].tolist(),
        "silent_channel_peak": float(np.max(np.abs(wet[:, 1]))),
        "output_frames": len(wet),
    }


if __name__ == "__main__":
    print(json.dumps(probe(), indent=2))
