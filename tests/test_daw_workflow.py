"""Cross-DAW workflow contract tests (handoff, push, adopt, auto-overrides)."""

from __future__ import annotations

import numpy as np
import pytest
import soundfile as sf

from tactus import daw
from tactus.bridges import ableton, bitwig, reaper
from tactus.bridges.bitwig_support import audio as bitwig_audio
from tactus.bridges.bitwig_support import selection as bitwig_selection
from tactus.bridges.reaper_support import selection as reaper_selection


def test_normalize_notes_aligns_reaper_live_and_bitwig_shapes():
    reaper_note = {"start_qn": 1.0, "end_qn": 1.5, "pitch": 60, "velocity": 127, "channel": 0}
    live_note = {"start_time": 1.0, "duration": 0.5, "pitch": 60, "velocity": 127}
    bitwig_note = {"time_beats": 1.0, "duration_beats": 0.5, "key": 60, "velocity": 1.0}
    assert daw.normalize_notes([reaper_note]) == daw.normalize_notes([live_note])
    assert daw.normalize_notes([live_note]) == daw.normalize_notes([bitwig_note])
    assert daw.notes_digest([reaper_note]) == daw.notes_digest([bitwig_note])


def test_auto_detected_midi_and_audio_overrides_preserve_human_edits(tmp_path):
    gen_notes = [{"time_beats": 0.0, "duration_beats": 0.5, "key": 60, "velocity": 0.8}]
    r0 = daw.resolve_midi(tmp_path, "lead", gen_notes)
    assert r0["source"] == "generated"
    assert r0["notes"][0]["key"] == 60

    human_notes = [{"time_beats": 0.0, "duration_beats": 0.5, "key": 62, "velocity": 0.9}]
    daw.save_midi_override(
        tmp_path, "lead", human_notes, daw="bitwig",
        generated_sha256=daw.notes_digest(gen_notes),
    )
    r1 = daw.resolve_midi(tmp_path, "lead", gen_notes)
    assert r1["source"] == "daw_override"
    assert r1["notes"][0]["key"] == 62
    assert r1["generated_changed"] is False

    # Drift detection when generated code changes later
    new_gen = [{"time_beats": 0.0, "duration_beats": 0.5, "key": 65, "velocity": 0.8}]
    r2 = daw.resolve_midi(tmp_path, "lead", new_gen)
    assert r2["source"] == "daw_override"
    assert r2["notes"][0]["key"] == 62
    assert r2["generated_changed"] is True

    # Audio override auto-detection
    sr = 48000
    gen_pcm = np.zeros(480, dtype=np.float32)
    human_pcm = np.full(480, 0.25, dtype=np.float32)
    human_wav = tmp_path / "human.wav"
    sf.write(human_wav, human_pcm, sr)
    daw.save_audio_override(tmp_path, "bass", human_wav, daw="reaper")

    ra = daw.resolve_audio(tmp_path, "bass", gen_pcm, sr)
    assert ra["source"] == "daw_override"
    assert float(np.max(np.abs(ra["samples"]))) == pytest.approx(0.25, abs=1e-3)

    assert len(daw.list_overrides(tmp_path)) == 2
    removed = daw.clear_override(tmp_path, "lead")
    assert len(removed) == 1
    assert daw.resolve_midi(tmp_path, "lead", gen_notes)["source"] == "generated"


def test_handoff_routes_dawproject_reaper_and_rejects_als(tmp_path, monkeypatch):
    sr = 48000
    sig = np.zeros(480, dtype=np.float32)
    dp = daw.handoff(
        to="bitwig", out=tmp_path / "bw",
        audio_tracks=[{"name": "Kick", "samples": sig, "sample_rate": sr}],
        tempo=124.0,
    )
    assert dp["path"].endswith("project.dawproject")
    assert dp["tempo"] == 124.0

    called = {}
    monkeypatch.setattr(reaper, "export_project", lambda outputs, rate, **kw: (called.update(kw), {"rpp": "ok"})[1])
    rp = daw.handoff(
        to="reaper", out=tmp_path / "rp",
        audio_tracks=[{"name": "Kick", "samples": sig, "sample_rate": sr}],
        resource_path=tmp_path,
    )
    assert rp == {"rpp": "ok"}

    with pytest.raises(ValueError, match="proprietary .als"):
        daw.handoff(to="live", out=tmp_path / "lv", audio_tracks=[{"name": "Kick", "samples": sig, "sample_rate": sr}])


def test_push_contract_across_reaper_live_and_bitwig(tmp_path, monkeypatch):
    wav = tmp_path / "stem.wav"
    sf.write(wav, np.zeros(480, dtype=np.float32), 48000)
    midi = [{
        "name": "Lead",
        "clips": [{"name": "Hook", "start_beats": 0.0, "duration_beats": 4.0,
                   "notes": [{"time_beats": 0.0, "duration_beats": 0.5, "key": 60, "velocity": 0.8}]}],
    }]

    monkeypatch.setattr(reaper, "execute", lambda code, **kw: {"daw": "reaper", "created": [{"kind": "midi"}]})
    assert daw.push(to="reaper", path=tmp_path, audio_tracks=[{"name": "Stem", "wav_path": wav}], midi_tracks=midi)["daw"] == "reaper"

    monkeypatch.setattr(ableton, "execute", lambda code, **kw: {"daw": "live", "created": [{"kind": "midi"}]})
    assert daw.push(to="live", path=tmp_path, midi_tracks=midi)["daw"] == "live"

    monkeypatch.setattr(bitwig, "read", lambda **kw: {"track_count": 0})
    monkeypatch.setattr(bitwig, "execute", lambda code, **kw: {"count": 8} if "itemCount" in code else {"ok": True})
    monkeypatch.setattr(bitwig_selection, "write_notes", lambda notes, **kw: {"exists": True, "notes": notes})
    monkeypatch.setattr(daw.time, "sleep", lambda _: None)
    bw_res = daw.push(to="bitwig", path=tmp_path, audio_tracks=[{"name": "Stem", "wav_path": wav}], midi_tracks=midi)
    assert bw_res["daw"] == "bitwig"
    assert len(bw_res["created"]) == 2


def test_adopt_midi_and_audio_from_all_three_daws(tmp_path, monkeypatch):
    # REAPER MIDI adopt
    monkeypatch.setattr(reaper_selection, "inspect_selection", lambda *, resource_path: {
        "range_qn": [4.0, 8.0],
        "notes": [{"start_qn": 4.0, "end_qn": 4.5, "pitch": 64, "velocity": 100, "channel": 0}],
    })
    r_rp = daw.adopt(from_daw="reaper", path=tmp_path, kind="midi", track_key="melody_rp", work_dir=tmp_path)
    assert r_rp["daw"] == "reaper"
    assert daw.resolve_midi(tmp_path, "melody_rp", [])["notes"][0]["key"] == 64

    # Live MIDI adopt
    monkeypatch.setattr(ableton, "inspect_selection", lambda *, bridge_path: {
        "clip_name": "Clip 1",
        "selected": [1],
        "notes": [{"note_id": 1, "start_time": 0.0, "duration": 0.5, "pitch": 67, "velocity": 110}],
    })
    r_lv = daw.adopt(from_daw="live", path=tmp_path, kind="midi", track_key="melody_lv", work_dir=tmp_path)
    assert r_lv["daw"] == "live"
    assert daw.resolve_midi(tmp_path, "melody_lv", [])["notes"][0]["key"] == 67

    # Bitwig MIDI adopt
    monkeypatch.setattr(bitwig_selection, "read_notes", lambda **kw: {
        "exists": True, "loop_length": 4.0,
        "notes": [{"step": 4, "key": 69, "velocity": 0.85, "duration": 0.5}],
    })
    r_bw = daw.adopt(from_daw="bitwig", path=tmp_path, kind="midi", track_key="melody_bw", work_dir=tmp_path)
    assert r_bw["daw"] == "bitwig"
    resolved_bw = daw.resolve_midi(tmp_path, "melody_bw", [])
    assert resolved_bw["notes"][0]["time_beats"] == 1.0
    assert resolved_bw["notes"][0]["key"] == 69

    # Bitwig Audio adopt via capture_master
    cap_wav = tmp_path / "cap.wav"
    sf.write(cap_wav, np.full((480, 2), 0.1, dtype=np.float32), 48000)
    monkeypatch.setattr(bitwig_audio, "capture_master", lambda **kw: {
        "path": str(cap_wav), "duration_s": 0.01, "timing_note": "real-time",
    })
    r_aud = daw.adopt(from_daw="bitwig", path=tmp_path, kind="audio", track_key="synth_bw", work_dir=tmp_path)
    assert r_aud["daw"] == "bitwig"
    assert daw.resolve_audio(tmp_path, "synth_bw", np.zeros((480, 2), dtype=np.float32), 48000)["source"] == "daw_override"

    # Offline adopt directly from a saved .dawproject (MIDI + audio)
    dp_file = tmp_path / "edited.dawproject"
    daw.handoff(
        to="dawproject", out=dp_file,
        audio_tracks=[{"name": "Pad", "samples": np.full(480, 0.2, dtype=np.float32), "sample_rate": 48000}],
        midi_tracks=[{
            "name": "Chords",
            "clips": [{"name": "A", "start_beats": 2.0, "duration_beats": 4.0,
                       "notes": [{"time_beats": 0.5, "duration_beats": 1.0, "key": 62, "velocity": 0.75}]}],
        }],
        tempo=120.0,
    )
    r_dp_midi = daw.adopt(from_daw="dawproject", path=dp_file, kind="midi", track_key="Chords", work_dir=tmp_path)
    assert r_dp_midi["daw"] == "dawproject"
    assert daw.resolve_midi(tmp_path, "Chords", [])["notes"][0]["time_beats"] == 2.5
    r_dp_aud = daw.adopt(from_daw="dawproject", path=dp_file, kind="audio", track_key="Pad", work_dir=tmp_path)
    assert r_dp_aud["daw"] == "dawproject"
    assert daw.resolve_audio(tmp_path, "Pad", np.zeros(480, dtype=np.float32), 48000)["source"] == "daw_override"


def test_push_accepts_flat_notes_shorthand(tmp_path, monkeypatch):
    flat_midi = [{
        "name": "Lead",
        "notes": [{"time_beats": 0.0, "duration_beats": 0.5, "key": 60, "velocity": 0.8}],
    }]

    reaper_args = []
    monkeypatch.setattr(reaper, "execute", lambda code, **kw: (reaper_args.append(kw["args"]), {"daw": "reaper", "created": []})[1])
    daw.push(to="reaper", path=tmp_path, midi_tracks=flat_midi)
    assert reaper_args[0]["midi_tracks"][0]["clips"][0]["notes"][0]["key"] == 60

    live_args = []
    monkeypatch.setattr(ableton, "execute", lambda code, **kw: (live_args.append(kw["args"]), {"daw": "live", "created": []})[1])
    daw.push(to="live", path=tmp_path, midi_tracks=flat_midi)
    assert live_args[0]["midi_tracks"][0]["clips"][0]["notes"][0]["key"] == 60

    bw_notes = []
    monkeypatch.setattr(bitwig, "read", lambda **kw: {"track_count": 0})
    monkeypatch.setattr(bitwig, "execute", lambda code, **kw: {"count": 8} if "itemCount" in code else {"ok": True})
    monkeypatch.setattr(bitwig_selection, "write_notes", lambda notes, **kw: (bw_notes.extend(notes), {"exists": True, "notes": notes})[1])
    monkeypatch.setattr(daw.time, "sleep", lambda _: None)
    daw.push(to="bitwig", path=tmp_path, midi_tracks=flat_midi)
    assert len(bw_notes) == 1
    assert bw_notes[0]["key"] == 60


def test_adopt_dawproject_supports_case_insensitive_and_source_track(tmp_path):
    dp_file = tmp_path / "multi.dawproject"
    daw.handoff(
        to="dawproject",
        out=dp_file,
        audio_tracks=[
            {"name": "Kick", "samples": np.full(480, 0.1, dtype=np.float32), "sample_rate": 48000},
            {"name": "Pad", "samples": np.full(480, 0.3, dtype=np.float32), "sample_rate": 48000},
        ],
        midi_tracks=[
            {"name": "Bass", "notes": [{"time_beats": 0.0, "duration_beats": 1.0, "key": 36, "velocity": 0.9}]},
            {"name": "Lead", "notes": [{"time_beats": 0.0, "duration_beats": 1.0, "key": 72, "velocity": 0.8}]},
        ],
    )

    # Case-insensitive match via track_key when multiple tracks exist
    daw.adopt(from_daw="dawproject", path=dp_file, kind="audio", track_key="pad", work_dir=tmp_path)
    resolved_pad = daw.resolve_audio(tmp_path, "pad", np.zeros(480, dtype=np.float32), 48000)
    assert resolved_pad["source"] == "daw_override"
    assert float(np.max(np.abs(resolved_pad["samples"]))) == pytest.approx(0.3, abs=1e-3)

    # Explicit source_track decoupled from override track_key
    daw.adopt(
        from_daw="dawproject", path=dp_file, kind="midi",
        track_key="hero_lead", source_track="Lead", work_dir=tmp_path,
    )
    resolved_lead = daw.resolve_midi(tmp_path, "hero_lead", [])
    assert resolved_lead["source"] == "daw_override"
    assert resolved_lead["notes"][0]["key"] == 72


def test_bitwig_slots_create_only_missing_scenes_and_wait(monkeypatch, tmp_path):
    count = 0
    created = []

    def execute(code, **kwargs):
        nonlocal count
        if "itemCount" in code:
            return {"count": count}
        assert 'getAction("Create Scene")' in code
        created.append(code)
        count += 1
        return {"created": True}

    monkeypatch.setattr(bitwig, "execute", execute)
    connection = {"path": tmp_path, "connection_id": "scratch", "project_id": "scratch:project"}
    daw._ensure_bitwig_slots(2, **connection)
    assert len(created) == 2
    daw._ensure_bitwig_slots(1, **connection)
    assert len(created) == 2
    with pytest.raises(ValueError, match="8 Launcher clips"):
        daw._ensure_bitwig_slots(9, **connection)
    assert len(created) == 2


def test_bitwig_push_refuses_track_bank_overflow_before_mutation(monkeypatch, tmp_path):
    monkeypatch.setattr(bitwig, "read", lambda **kw: {"track_count": 32})
    def unexpected_write(*args, **kwargs):
        pytest.fail("overflow must be rejected before any native write")
    monkeypatch.setattr(bitwig, "execute", unexpected_write)
    with pytest.raises(ValueError, match="32-track bank"):
        daw.push(to="bitwig", path=tmp_path,
                 midi_tracks=[{"name": "overflow", "notes": [], "duration_beats": 4}])


@pytest.mark.parametrize('host,native', [('reaper', reaper), ('live', ableton)])
def test_adopt_preserves_explicit_target_guards_before_saving(tmp_path, monkeypatch, host, native):
    """Selection helpers must forward guards to the actual native execution boundary."""
    calls = []

    def reject_stale_target(code, **kwargs):
        calls.append(kwargs)
        assert kwargs.get('connection_id') == 'chosen-connection'
        assert kwargs.get('project_id') == 'stale-project'
        raise native.BridgeError('Target project changed')

    monkeypatch.setattr(native, 'execute', reject_stale_target)
    with pytest.raises(native.BridgeError, match='Target project changed'):
        daw.adopt(from_daw=host, path=tmp_path, kind='midi', track_key='lead', work_dir=tmp_path,
                  connection_id='chosen-connection', project_id='stale-project')
    assert len(calls) == 1
    assert not (tmp_path / '.tactus/daw-overrides').exists()
