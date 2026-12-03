"""Unit tests for tactus.bridges.bitwig_support helpers (settle, selection, devices, audio)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from tactus.bridges import bitwig
from tactus.bridges.bitwig_support import audio, devices, selection
from tactus.bridges.bitwig_support._settle import wait_until


def test_wait_until_polls_until_settled_or_raises_timeout():
    calls = iter([{"ready": False}, {"ready": False}, {"ready": True, "v": 42}])
    result = wait_until(lambda: next(calls), lambda d: d["ready"], timeout=1.0, interval=0.01)
    assert result == {"ready": True, "v": 42}

    with pytest.raises(bitwig.BridgeTimeout, match="Timed out"):
        wait_until(lambda: {"ready": False}, lambda d: d["ready"], timeout=0.05, interval=0.01)


def test_selection_write_notes_validates_and_waits_for_readback(monkeypatch, tmp_path):
    state = {"reads": 0}

    def fake_execute(code, *, bridge_path, args=None, **kwargs):
        if "setStep" in code:
            assert args["notes"] == [{"x": 0, "y": 0, "velocity": 100, "duration": 0.5}]
            return {"written": 1}
        state["reads"] += 1
        if state["reads"] == 1:
            return {"exists": True, "clip": "launcher", "notes": []}
        return {
            "exists": True,
            "clip": "launcher",
            "notes": [{"step": 0, "key": 60, "velocity": 0.787, "duration": 0.5, "chance": 1.0}],
        }

    monkeypatch.setattr(bitwig, "execute", fake_execute)
    out = selection.write_notes(
        [{"step": 0, "key": 60, "velocity": 100, "duration": 0.5}],
        bridge_path=tmp_path,
        key_origin=60,
        settle_timeout=1.0,
    )
    assert state["reads"] == 2
    assert out["notes"][0]["key"] == 60

    with pytest.raises(ValueError, match="velocity"):
        selection.write_notes(
            [{"step": 0, "key": 60, "velocity": 0, "duration": 0.5}],
            bridge_path=tmp_path,
        )


def test_devices_insert_and_set_parameters_wait_for_readback(monkeypatch, tmp_path):
    dev_state = {
        "exists": False,
        "name": None,
        "remote_controls": [],
        "direct_parameters": [],
    }

    def fake_read(*, bridge_path, scope="summary", **kwargs):
        return dict(dev_state)

    def fake_execute(code, *, bridge_path, args=None, **kwargs):
        if "insertBitwigDevice" in code:
            dev_state["exists"] = True
            dev_state["name"] = "EQ+"
            dev_state["remote_controls"] = [{"index": 0, "name": "1 Gain", "value": 0.5, "displayed_value": "0.0 dB"}]
            dev_state["direct_parameters"] = [{"id": "CONTENTS/GAIN1", "name": "Band 1 Gain", "value": 0.5}]
            return {"inserted": True}
        if "setImmediately" in code:
            dev_state["remote_controls"][0]["value"] = args["updates"][0]["value"]
            return {"updated": 1}
        if "setDirectParameterValueNormalized" in code:
            dev_state["direct_parameters"][0]["value"] = args["updates"][0]["value"]
            return {"updated": 1}
        raise AssertionError(code)

    monkeypatch.setattr(bitwig, "read", fake_read)
    monkeypatch.setattr(bitwig, "execute", fake_execute)

    inserted = devices.insert_device("bitwig", "e4815188-ba6f-4d14-bcfc-2dcb8f778ccb", bridge_path=tmp_path)
    assert inserted["name"] == "EQ+"

    remote_res = devices.set_parameters({0: 0.75}, bridge_path=tmp_path, mode="remote")
    assert remote_res["after"]["remote_controls"][0]["value"] == pytest.approx(0.75)

    direct_res = devices.set_parameters({"CONTENTS/GAIN1": 0.25}, bridge_path=tmp_path, mode="direct")
    assert direct_res["after"]["direct_parameters"][0]["value"] == pytest.approx(0.25)


def test_capture_master_records_and_copies_wav(monkeypatch, tmp_path):
    rec_dir = tmp_path / "temp-projects" / "proj1" / "master-recordings"
    rec_dir.mkdir(parents=True)
    calls = []

    def fake_execute(code, *, bridge_path, args=None, **kwargs):
        calls.append(code)
        if "masterRecorder.stop()" in code:
            wav = rec_dir / "2026-11-27 15.00.00.wav"
            sf.write(wav, np.zeros((4800, 2), dtype=np.float32), 48000)
            return {"was_active": True, "recorder_duration_ms": "100", "stop_position_beats": 0.5}
        return {"started": True}

    monkeypatch.setattr(bitwig, "execute", fake_execute)
    dest = tmp_path / "captured.wav"
    res = audio.capture_master(
        bridge_path=tmp_path,
        duration_s=0.02,
        search_roots=[tmp_path / "temp-projects"],
        out_path=dest,
        settle_timeout=1.0,
    )
    assert len(calls) == 2
    assert Path(res["path"]) == dest.resolve()
    assert dest.is_file()
    assert res["sample_rate"] == 48000
    assert res["channels"] == 2
    assert res["frames"] == 4800
