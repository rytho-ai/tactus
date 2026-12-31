"""Expose an incorrect cutoff, bypass, or lost state in a block low-pass filter."""

import json

import numpy as np

from tactus.process import biquad

RATE = 48_000
CUTOFF = 1_600
FREQUENCIES = np.array([400, CUTOFF, 6_400])
BLOCK_FRAMES = 127


def process(audio, state=None):
    """Replace this adapter with the processor being checked."""
    return biquad(audio, RATE, kind="lowpass", frequency_hz=CUTOFF, state=state)


def process_blocks(audio, *, keep_state):
    state = None
    blocks = []
    for start in range(0, len(audio), BLOCK_FRAMES):
        wet, state = process(audio[start:start + BLOCK_FRAMES], state if keep_state else None)
        blocks.append(wet)
    return np.concatenate(blocks)


def response_db(audio, time):
    """Measure the three steady-state tones by projecting onto their frequencies."""
    basis = np.exp(-2j * np.pi * FREQUENCIES[:, None] * time)
    return 20 * np.log10(np.abs(basis @ audio))


def probe():
    time = np.arange(RATE + RATE // 10) / RATE
    dry = np.zeros((len(time), 2))
    dry[:, 0] = np.sin(2 * np.pi * time[:, None] * FREQUENCIES).sum(axis=1) * 0.2
    whole, _ = process(dry)
    blocked = process_blocks(dry, keep_state=True)
    restarted = process_blocks(dry, keep_state=False)
    steady = slice(-RATE, None)
    input_db = response_db(dry[steady, 0], time[steady])
    measured_db = response_db(whole[steady, 0], time[steady]) - input_db

    # Independent magnitude for a bilinear-transform second-order Butterworth low-pass.
    warped_ratio = np.tan(np.pi * FREQUENCIES / RATE) / np.tan(np.pi * CUTOFF / RATE)
    expected_db = -10 * np.log10(1 + warped_ratio ** 4)
    np.testing.assert_allclose(measured_db, expected_db, atol=0.01, rtol=0)
    np.testing.assert_allclose(blocked, whole, atol=1e-12, rtol=0)
    np.testing.assert_array_equal(blocked[:, 1], 0)

    reset_error = float(np.max(np.abs(restarted - whole)))
    bypass_error = float(np.max(np.abs(expected_db)))  # bypass has exactly zero dB gain
    assert reset_error > 0.02 and bypass_error > 10
    return {
        "frequencies_hz": FREQUENCIES.tolist(),
        "measured_db": measured_db.tolist(),
        "expected_db": expected_db.tolist(),
        "block_error_fs": float(np.max(np.abs(blocked - whole))),
        "reset_control_error_fs": reset_error,
        "bypass_control_error_db": bypass_error,
    }


if __name__ == "__main__":
    print(json.dumps(probe(), indent=2))
