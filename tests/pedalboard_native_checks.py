"""Bounded native Tactus acceptance using the pinned fork's diagnostic binaries."""

import importlib.util
import json
import os
import sys
from pathlib import Path

import numpy as np
import pedalboard

from tactus import plugin as fx


def load_tool(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check(fmt, bundle, rate, buffer):
    registration = None
    if fmt == "au":
        source = Path(os.environ["TACTUS_PEDALBOARD_SOURCE"])
        registration = load_tool(source / "tests/au_automation_plugin/register.py", "au_register")
        registration.register_bundle(bundle)
    cls = pedalboard.VST3Plugin if fmt == "vst3" else pedalboard.AudioUnitPlugin
    prefix = {"vst3": "Automation Probe ", "au": "Automation AU ", "auv3": "AUv3 Automation "}[fmt]

    def create(label):
        return cls(str(bundle), plugin_name=prefix + label)

    n = 257
    consumed = []

    def pending_notes():
        consumed.append(True)
        yield bytes([0x90, 60, 100]), 0.0

    try:
        fx.render_instrument(
            create("Delayed Instrument"),
            pending_notes(),
            duration=n / rate,
            sample_rate=rate,
            automation={"missing_parameter": np.zeros(n)},
            compensate_latency=True,
        )
    except (ValueError, KeyError, AttributeError):
        assert consumed == [], "invalid native parameter must not consume caller MIDI"
    else:
        raise AssertionError("unknown native parameter unexpectedly accepted")
    notes = [
        (bytes([0x90, 60, 100]), 7 / rate),
        (bytes([0x80, 60, 0]), 45 / rate),
        (bytes([0x90, 60, 100]), (n - 2) / rate),
    ]
    gate = np.zeros(n)
    gate[7:45] = 1
    gate[n - 2 :] = 1
    p = create("Delayed Instrument")
    p._get_parameter("Pass Through" if fmt == "auv3" else "Bypass").raw_value = 1.0
    aligned = fx.render_instrument(
        p,
        notes,
        duration=n / rate,
        sample_rate=rate,
        warmup_seconds=144 / rate,
        buffer_size=buffer,
        compensate_latency=True,
    )
    np.testing.assert_allclose(aligned, np.repeat(gate[:, None], 2, axis=1), atol=1e-7, rtol=0)
    gain = np.linspace(-18.0, 0.0, n)
    controlled = fx.render_instrument(
        create("Delayed Instrument"),
        iter(notes),
        duration=n / rate,
        sample_rate=rate,
        warmup_seconds=144 / rate,
        buffer_size=buffer,
        compensate_latency=True,
        automation={"gain_db": gain, "frequency_hz": np.full(n, 20000.0)},
    )
    expected = gate * 10 ** (gain / 20)
    np.testing.assert_allclose(
        controlled, np.repeat(expected[:, None], 2, axis=1), atol=3e-7, rtol=3e-7
    )

    main = np.column_stack([np.full(n, 0.2, np.float32), np.full(n, -0.1, np.float32)])
    key = np.zeros(n, np.float32)
    key[31:129] = 1
    before = main.copy()
    bus = create("Audio MIDI")
    outputs, midi = fx.process_buses(
        bus,
        {0: main, 1: key},
        rate,
        output_buses={0: 2, 1: 1},
        buffer_size=buffer,
        midi_messages=notes,
        automation={"gain_db": np.zeros(n), "frequency_hz": np.full(n, 20000.0)},
        transport={"bpm": 90.0, "sample_position": -99, "ppq_position": -2.0},
        return_midi=True,
    )
    wanted = main * (gate * np.where(key > 0.5, 0.25, 1))[:, None]
    np.testing.assert_allclose(outputs[0], wanted, atol=3e-7, rtol=3e-7)
    np.testing.assert_array_equal(outputs[1], main[:, :1] * 0.5)
    np.testing.assert_array_equal(main, before)
    if fmt == "vst3":
        returned = [(round(t * rate), data[0], data[1]) for data, t in midi if data[1] == 72]
        assert returned == [(7, 0x90, 72), (45, 0x80, 72), (n - 2, 0x90, 72)]
    else:
        assert midi == []

    clock = create("Clock")
    observed = fx.process_buses(
        clock,
        {0: main},
        rate,
        output_buses={0: 2, 1: 2},
        buffer_size=buffer,
        transport={"bpm": 90.0, "sample_position": -99, "ppq_position": -2.0, "recording": True},
    )
    beat = -2 + np.arange(n) * 90 / (60 * rate)
    np.testing.assert_array_equal(observed[0][:, 0], np.full(n, np.float32(0.09)))
    np.testing.assert_allclose(observed[0][:, 1], beat / 1000, atol=1e-9, rtol=2e-7)
    pid = None
    if fmt == "auv3":
        pid = int(float(clock._get_parameter("Render PID").string_value))
        assert pid > 0 and pid != os.getpid()
    return {
        "format": fmt,
        "sample_rate": rate,
        "buffer_size": buffer,
        "native_latency": p.reported_latency_samples,
        "render_pid": pid,
        "host_pid": os.getpid(),
        "registered_au": registration is not None,
    }


if __name__ == "__main__":
    print(json.dumps(check(sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))))
