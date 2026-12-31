"""Unified cross-DAW entry/exit workflow: handoff, live push, adopt, and auto-overrides.

Standardizes only the outer boundary (neutral MIDI/audio payloads and auto-detected
human edit protection) across REAPER, Ableton Live, and Bitwig Studio, while leaving
each DAW's native operations in its own bridge.

Reads: bridges · dawproject · numpy · soundfile
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import time
from pathlib import Path
from typing import Literal, TypedDict

import numpy as np
import soundfile as sf

from ._dawproject import (
    AudioTrackSpec,
    MarkerSpec,
    MidiNoteSpec,
    MidiTrackSpec,
    _coerce_midi_clips,
    read_dawproject,
    write_dawproject,
)
from .bridges import ableton, bitwig, reaper
from .bridges.bitwig_support import audio as bitwig_audio
from .bridges.bitwig_support import selection as bitwig_selection
from .bridges.bitwig_support._settle import wait_until
from .bridges.reaper_support import selection as reaper_selection

__all__ = [
    "AudioTrackSpec",
    "MarkerSpec",
    "MidiNoteSpec",
    "MidiTrackSpec",
    "ResolvedAudio",
    "ResolvedMidi",
    "ableton",
    "adopt",
    "bitwig",
    "clear_override",
    "handoff",
    "list_overrides",
    "normalize_notes",
    "notes_digest",
    "push",
    "reaper",
    "resolve_audio",
    "resolve_midi",
    "save_audio_override",
    "save_midi_override",
]


class ResolvedMidi(TypedDict):
    source: Literal["generated", "daw_override"]
    notes: list[dict]
    override: dict | None
    generated_changed: bool


class ResolvedAudio(TypedDict):
    source: Literal["generated", "daw_override"]
    samples: np.ndarray
    sample_rate: int
    override: dict | None
    generated_changed: bool

_OVERRIDES_SUBDIR = Path(".tactus") / "daw-overrides"


def _safe_key(track_key: str) -> str:
    if not isinstance(track_key, str) or not track_key.strip():
        raise ValueError("track_key must be a nonempty string")
    clean = re.sub(r"[^A-Za-z0-9._-]+", "_", track_key.strip()).strip("._")
    if not clean:
        raise ValueError(f"Invalid track_key: {track_key!r}")
    return clean


def normalize_notes(notes: list[dict]) -> list[dict]:
    """Normalize MIDI note dicts to the neutral cross-DAW schema.

    Neutral fields: `time_beats` (>= 0), `duration_beats` (> 0), `key` (0..127),
    `velocity` (0..1), `channel` (0..15). Accepts aliases from REAPER (`start_qn`,
    `end_qn`, `pitch`), Live (`start_time`, `duration`, `pitch`), and Bitwig (`step`,
    `key`, `duration`).
    """
    out = []
    for row in notes:
        if "time_beats" in row:
            t_beats = float(row["time_beats"])
        elif "start_qn" in row:
            t_beats = float(row["start_qn"])
        elif "start_time" in row:
            t_beats = float(row["start_time"])
        elif "time" in row:
            t_beats = float(row["time"])
        else:
            raise ValueError(f"Note missing time field: {row!r}")

        if "duration_beats" in row:
            dur = float(row["duration_beats"])
        elif "end_qn" in row and "start_qn" in row:
            dur = float(row["end_qn"]) - float(row["start_qn"])
        elif "duration" in row:
            dur = float(row["duration"])
        else:
            raise ValueError(f"Note missing duration field: {row!r}")

        raw_key = row["key"] if "key" in row else row["pitch"]
        key = int(raw_key)
        raw_vel = float(row.get("velocity", 0.8))
        vel = raw_vel / 127.0 if raw_vel > 1.0 else raw_vel
        channel = int(row.get("channel", 0))

        if not math.isfinite(t_beats) or t_beats < 0:
            raise ValueError(f"time_beats must be finite and >= 0, got {t_beats!r}")
        if not math.isfinite(dur) or dur <= 0:
            raise ValueError(f"duration_beats must be finite and > 0, got {dur!r}")
        if not 0 <= key <= 127:
            raise ValueError(f"key must be in 0..127, got {key!r}")
        if not math.isfinite(vel) or not 0.0 < vel <= 1.0:
            raise ValueError(f"velocity must be in (0, 1] or 1..127, got {raw_vel!r}")
        if not 0 <= channel <= 15:
            raise ValueError(f"channel must be in 0..15, got {channel!r}")

        out.append({
            "time_beats": round(t_beats, 6),
            "duration_beats": round(dur, 6),
            "key": key,
            "velocity": round(vel, 6),
            "channel": channel,
        })
    out.sort(key=lambda n: (n["time_beats"], n["key"], n["channel"]))
    return out


def notes_digest(notes: list[dict]) -> str:
    """Deterministic SHA-256 of normalized MIDI notes."""
    canonical = json.dumps(normalize_notes(notes), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _audio_digest(samples: np.ndarray, sample_rate: int) -> str:
    arr = np.ascontiguousarray(np.asarray(samples, dtype=np.float32))
    h = hashlib.sha256()
    h.update(f"{sample_rate}:{arr.shape}".encode())
    h.update(arr.tobytes())
    return h.hexdigest()


def _override_dir(work_dir: str | Path) -> Path:
    return Path(work_dir).expanduser().resolve() / _OVERRIDES_SUBDIR


def save_midi_override(
    work_dir: str | Path,
    track_key: str,
    notes: list[dict],
    *,
    daw: str,
    source_info: dict | None = None,
    generated_sha256: str | None = None,
) -> dict:
    """Persist an adopted DAW MIDI override so subsequent runs preserve human edits."""
    safe = _safe_key(track_key)
    norm = normalize_notes(notes)
    root = _override_dir(work_dir)
    root.mkdir(parents=True, exist_ok=True)
    record = {
        "schema_version": 1,
        "kind": "midi",
        "track_key": track_key,
        "daw": daw,
        "adopted_at": time.time(),
        "generated_sha256": generated_sha256,
        "notes_sha256": notes_digest(norm),
        "source_info": source_info or {},
        "notes": norm,
    }
    path = root / f"{safe}.midi.json"
    path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {"path": str(path), **{k: v for k, v in record.items() if k != "notes"}, "note_count": len(norm)}


def save_audio_override(
    work_dir: str | Path,
    track_key: str,
    wav_path: str | Path,
    *,
    daw: str,
    source_info: dict | None = None,
    generated_sha256: str | None = None,
) -> dict:
    """Persist an adopted DAW audio WAV override so subsequent runs preserve human sound."""
    safe = _safe_key(track_key)
    src = Path(wav_path).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Audio override source not found: {src}")
    root = _override_dir(work_dir)
    root.mkdir(parents=True, exist_ok=True)
    dest_wav = root / f"{safe}.audio.wav"
    if src != dest_wav:
        shutil.copy2(src, dest_wav)
    info = sf.info(str(dest_wav))
    meta = {
        "schema_version": 1,
        "kind": "audio",
        "track_key": track_key,
        "daw": daw,
        "adopted_at": time.time(),
        "generated_sha256": generated_sha256,
        "wav_path": str(dest_wav),
        "sample_rate": int(info.samplerate),
        "channels": int(info.channels),
        "frames": int(info.frames),
        "source_info": source_info or {},
    }
    meta_path = root / f"{safe}.audio.json"
    meta_path.write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {"path": str(meta_path), **meta}


def resolve_midi(
    work_dir: str | Path,
    track_key: str,
    generated_notes: list[MidiNoteSpec],
) -> ResolvedMidi:
    """Automatically return adopted DAW MIDI if an override exists, else generated notes."""
    safe = _safe_key(track_key)
    norm_gen = normalize_notes(generated_notes)
    gen_hash = notes_digest(norm_gen)
    override_path = _override_dir(work_dir) / f"{safe}.midi.json"
    if not override_path.is_file():
        return {
            "source": "generated",
            "notes": norm_gen,
            "override": None,
            "generated_changed": False,
        }
    record = json.loads(override_path.read_text(encoding="utf-8"))
    saved_gen_hash = record.get("generated_sha256")
    return {
        "source": "daw_override",
        "notes": normalize_notes(record["notes"]),
        "override": {k: v for k, v in record.items() if k != "notes"},
        "generated_changed": saved_gen_hash is not None and saved_gen_hash != gen_hash,
    }


def resolve_audio(
    work_dir: str | Path,
    track_key: str,
    generated_samples: np.ndarray,
    sample_rate: int,
) -> ResolvedAudio:
    """Automatically return adopted DAW audio if an override exists, else generated audio."""
    safe = _safe_key(track_key)
    gen_arr = np.asarray(generated_samples, dtype=np.float32)
    gen_hash = _audio_digest(gen_arr, sample_rate)
    meta_path = _override_dir(work_dir) / f"{safe}.audio.json"
    if not meta_path.is_file():
        return {
            "source": "generated",
            "samples": gen_arr,
            "sample_rate": sample_rate,
            "override": None,
            "generated_changed": False,
        }
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    wav_path = Path(meta["wav_path"])
    adopted, sr = sf.read(str(wav_path), dtype="float32")
    if sr != sample_rate:
        raise ValueError(
            f"Adopted audio override for {track_key!r} is {sr}Hz, expected {sample_rate}Hz"
        )
    saved_gen_hash = meta.get("generated_sha256")
    return {
        "source": "daw_override",
        "samples": adopted,
        "sample_rate": sr,
        "override": meta,
        "generated_changed": saved_gen_hash is not None and saved_gen_hash != gen_hash,
    }


def list_overrides(work_dir: str | Path) -> list[dict]:
    """List all active DAW overrides saved in a work directory."""
    root = _override_dir(work_dir)
    if not root.is_dir():
        return []
    rows = []
    for p in sorted(root.glob("*.json")):
        data = json.loads(p.read_text(encoding="utf-8"))
        rows.append({
            "file": str(p),
            "kind": data.get("kind"),
            "track_key": data.get("track_key"),
            "daw": data.get("daw"),
            "adopted_at": data.get("adopted_at"),
        })
    return rows


def clear_override(work_dir: str | Path, track_key: str, *, kind: str | None = None) -> list[str]:
    """Remove saved DAW override(s) for `track_key`, restoring generated output."""
    safe = _safe_key(track_key)
    root = _override_dir(work_dir)
    removed = []
    targets = []
    if kind in (None, "midi"):
        targets.append(root / f"{safe}.midi.json")
    if kind in (None, "audio"):
        targets.extend([root / f"{safe}.audio.json", root / f"{safe}.audio.wav"])
    for path in targets:
        if path.is_file():
            path.unlink()
            removed.append(str(path))
    return removed


def handoff(
    *,
    to: Literal["dawproject", "bitwig", "reaper", "live"],
    out: str | Path,
    audio_tracks: list[AudioTrackSpec] | None = None,
    midi_tracks: list[MidiTrackSpec] | None = None,
    tempo: float = 120.0,
    meter: tuple[int, int] = (4, 4),
    markers: list[MarkerSpec] | None = None,
    title: str = "Tactus Project",
    resource_path: str | Path | None = None,
) -> dict:
    """Create a full-project file handoff (`.dawproject` for Bitwig/peers, `.rpp` for REAPER).

    Proprietary formats like `.als` are intentionally not hand-crafted; use `push(..., to="live")`
    for Ableton Live.
    """
    target_daw = to.lower()
    out_path = Path(out).expanduser().resolve()
    if target_daw in ("dawproject", "bitwig"):
        dp_file = out_path if out_path.suffix == ".dawproject" else out_path / "project.dawproject"
        return write_dawproject(
            dp_file,
            audio_tracks=audio_tracks,
            midi_tracks=midi_tracks,
            tempo=tempo,
            meter=meter,
            markers=markers,
            title=title,
        )
    if target_daw == "reaper":
        if resource_path is None:
            raise ValueError("REAPER file handoff requires resource_path")
        audio_list = list(audio_tracks or [])
        if not audio_list:
            raise ValueError("REAPER export_project requires at least one audio_track")
        outputs = {}
        sr = None
        for row in audio_list:
            if "samples" in row:
                arr = np.asarray(row["samples"], dtype=np.float32)
                row_sr = int(row["sample_rate"])
            else:
                arr, row_sr = sf.read(str(row["wav_path"]), dtype="float32")
            sr = sr or row_sr
            outputs[str(row["name"])] = arr
        marker_pairs = [
            [float(m["time_beats"]) * 60.0 / float(tempo), str(m["name"])]
            for m in (markers or [])
        ]
        return reaper.export_project(
            outputs, sr, out=out_path, resource_path=str(resource_path),
            markers=marker_pairs, tempo=tempo,
        )
    if target_daw == "live":
        raise ValueError(
            "Tactus does not hand-craft proprietary .als files; use `push(..., to='live')` "
            "or `ableton_support.project.export_project` with a running Live instance."
        )
    raise ValueError(f"Unsupported handoff target: {to!r}")


_REAPER_PUSH_LUA = """
local p = reaper.EnumProjects(-1, '')
reaper.Undo_BeginBlock2(p)
local created = {}
local base_idx = reaper.CountTracks(p)
if args.tempo then
  reaper.SetCurrentBPM(p, args.tempo, true)
end
for i, tr in ipairs(args.audio_tracks) do
  reaper.InsertTrackAtIndex(base_idx, true)
  local track = reaper.GetTrack(p, base_idx)
  base_idx = base_idx + 1
  reaper.GetSetMediaTrackInfo_String(track, 'P_NAME', tr.name, true)
  local item = reaper.AddMediaItemToTrack(track)
  local take = reaper.AddTakeToMediaItem(item)
  local src = reaper.PCM_Source_CreateFromFile(tr.wav_path)
  reaper.SetMediaItemTake_Source(take, src)
  local len = reaper.GetMediaSourceLength(src)
  reaper.SetMediaItemInfo_Value(item, 'D_POSITION', tr.start_s)
  reaper.SetMediaItemInfo_Value(item, 'D_LENGTH', len)
  created[#created+1] = {kind='audio', name=tr.name, guid=reaper.GetTrackGUID(track)}
end
for i, tr in ipairs(args.midi_tracks) do
  reaper.InsertTrackAtIndex(base_idx, true)
  local track = reaper.GetTrack(p, base_idx)
  base_idx = base_idx + 1
  reaper.GetSetMediaTrackInfo_String(track, 'P_NAME', tr.name, true)
  for _, clip in ipairs(tr.clips) do
    local start_s = reaper.TimeMap2_QNToTime(p, clip.start_beats)
    local end_s = reaper.TimeMap2_QNToTime(p, clip.start_beats + clip.duration_beats)
    local item = reaper.CreateNewMIDIItemInProj(track, start_s, end_s, false)
    local take = reaper.GetActiveTake(item)
    for _, n in ipairs(clip.notes) do
      local ppq_s = reaper.MIDI_GetPPQPosFromProjQN(take, clip.start_beats + n.time_beats)
      local ppq_e = reaper.MIDI_GetPPQPosFromProjQN(take, clip.start_beats + n.time_beats + n.duration_beats)
      local vel = math.max(1, math.min(127, math.floor(n.velocity * 127 + 0.5)))
      reaper.MIDI_InsertNote(take, false, false, ppq_s, ppq_e, n.channel, n.key, vel, true)
    end
    reaper.MIDI_Sort(take)
  end
  created[#created+1] = {kind='midi', name=tr.name, guid=reaper.GetTrackGUID(track)}
end
reaper.UpdateArrange()
reaper.Undo_EndBlock2(p, 'Tactus DAW push', -1)
return {daw='reaper', created=created}
"""

_LIVE_PUSH_PY = """
created = []
if args.get('tempo'):
    song.tempo = float(args['tempo'])
for tr in args['midi_tracks']:
    song.create_midi_track(-1)
    track = song.tracks[-1]
    track.name = tr['name']
    for idx, clip in enumerate(tr['clips']):
        while len(track.clip_slots) <= idx:
            song.create_scene(-1)
        slot = track.clip_slots[idx]
        if slot.has_clip:
            slot.delete_clip()
        slot.create_clip(float(clip['duration_beats']))
        live_clip = slot.clip
        live_clip.name = clip.get('name', tr['name'])
        specs = []
        for n in clip['notes']:
            vel = max(1, min(127, int(round(n['velocity'] * 127))))
            specs.append(Live.Clip.MidiNoteSpecification(
                pitch=int(n['key']),
                start_time=float(n['time_beats']),
                duration=float(n['duration_beats']),
                velocity=float(vel),
            ))
        if specs:
            live_clip.add_new_notes(tuple(specs))
    created.append({'kind': 'midi', 'name': tr['name']})
result = {'daw': 'live', 'created': created}
"""


def _ensure_bitwig_slots(count: int, *, path, connection_id, project_id):
    """Create missing Launcher scenes before addressing their slots."""
    if count > 8:
        raise ValueError("Bitwig push supports at most 8 Launcher clips per track")
    connection = {"bridge_path": path, "connection_id": connection_id, "project_id": project_id}

    def read_count():
        return bitwig.execute(
            "return {count: Number(state.trackBank.getItemAt(0).clipLauncherSlotBank().itemCount().get())};",
            **connection,
        )["count"]

    current = read_count()
    while current < count:
        bitwig.execute(
            'state.application.getAction("Create Scene").invoke(); return {created: true};',
            **connection,
        )
        current = wait_until(read_count, lambda value, previous=current: value > previous,
                             description="Bitwig Launcher scene creation")


def push(
    *,
    to: Literal["reaper", "live", "bitwig"],
    path: str | Path,
    audio_tracks: list[AudioTrackSpec] | None = None,
    midi_tracks: list[MidiTrackSpec] | None = None,
    tempo: float | None = None,
    connection_id: str | None = None,
    project_id: str | None = None,
) -> dict:
    """Hot-inject audio and/or MIDI tracks directly into an already-open DAW project.

    Each DAW uses its natural landing zone: REAPER timeline, Live Session View,
    Bitwig new tracks + Launcher clips. Accepts both flat `notes` and `clips` on midi_tracks.
    """
    target_daw = to.lower()
    audio_list = list(audio_tracks or [])
    midi_list = []
    for tr in (midi_tracks or []):
        clips = [
            {
                "name": c["name"],
                "start_beats": c["start_beats"],
                "duration_beats": c["duration_beats"],
                "notes": normalize_notes(c["notes"]),
            }
            for c in _coerce_midi_clips(tr)
        ]
        midi_list.append({"name": str(tr["name"]), "clips": clips})

    if not audio_list and not midi_list:
        raise ValueError("push requires at least one audio_track or midi_track")

    if target_daw == "reaper":
        bpm = float(tempo) if tempo else 120.0
        wire_audio = [
            {
                "name": str(r["name"]),
                "wav_path": str(Path(r["wav_path"]).expanduser().resolve()),
                "start_s": float(r.get("start_beats", 0.0)) * 60.0 / bpm,
            }
            for r in audio_list
        ]
        return reaper.execute(
            _REAPER_PUSH_LUA,
            resource_path=path,
            args={"audio_tracks": wire_audio, "midi_tracks": midi_list, "tempo": tempo},
            connection_id=connection_id,
            project_id=project_id,
        )

    if target_daw == "live":
        if audio_list:
            raise ValueError(
                "Live API push currently supports MIDI Session clips; for audio stems use "
                "`ableton_support.project.export_project`."
            )
        return ableton.execute(
            _LIVE_PUSH_PY,
            bridge_path=path,
            args={"midi_tracks": midi_list, "tempo": tempo},
            undo="Tactus DAW push",
            connection_id=connection_id,
            project_id=project_id,
        )

    if target_daw == "bitwig":
        if any(len(track["clips"]) > 8 for track in midi_list):
            raise ValueError("Bitwig push supports at most 8 Launcher clips per track")
        snapshot = bitwig.read(bridge_path=path, connection_id=connection_id, project_id=project_id)
        if snapshot["track_count"] + len(audio_list) + len(midi_list) > 32:
            raise ValueError("Bitwig push would exceed the bridge's 32-track bank")
        created = []
        for r in audio_list:
            wav_abs = str(Path(r["wav_path"]).expanduser().resolve())
            bitwig.execute(
                """
                state.application.createAudioTrack(-1);
                return {ok: true};
                """,
                bridge_path=path, connection_id=connection_id, project_id=project_id,
            )
            time.sleep(0.3)
            bitwig.execute(
                """
                var last = -1;
                for (var i = 0; i < 32; i++) {
                   if (state.trackBank.getItemAt(i).exists().get()) last = i;
                }
                if (last >= 0) {
                   var t = state.trackBank.getItemAt(last);
                   t.name().set(args.name);
                   t.selectInEditor();
                }
                return {last: last};
                """,
                bridge_path=path,
                args={"name": str(r["name"]), "wav_path": wav_abs},
                connection_id=connection_id, project_id=project_id,
            )
            _ensure_bitwig_slots(1, path=path, connection_id=connection_id, project_id=project_id)
            time.sleep(0.3)
            bitwig.execute(
                "state.cursorTrack.clipLauncherSlotBank().getItemAt(0).replaceInsertionPoint().insertFile(args.wav_path); return {inserted: true};",
                bridge_path=path, args={"wav_path": wav_abs},
                connection_id=connection_id, project_id=project_id,
            )
            created.append({"kind": "audio", "name": str(r["name"]), "wav_path": wav_abs})

        for tr in midi_list:
            bitwig.execute(
                """
                state.application.createInstrumentTrack(-1);
                return {ok: true};
                """,
                bridge_path=path, connection_id=connection_id, project_id=project_id,
            )
            time.sleep(0.3)
            bitwig.execute(
                """
                var last = -1;
                for (var i = 0; i < 32; i++) {
                   if (state.trackBank.getItemAt(i).exists().get()) last = i;
                }
                if (last >= 0) {
                   var t = state.trackBank.getItemAt(last);
                   t.name().set(args.name);
                   t.selectInEditor();
                }
                return {last: last};
                """,
                bridge_path=path, args={"name": tr["name"]},
                connection_id=connection_id, project_id=project_id,
            )
            time.sleep(0.3)
            _ensure_bitwig_slots(len(tr["clips"]), path=path,
                                 connection_id=connection_id, project_id=project_id)
            for idx, clip in enumerate(tr["clips"]):
                bitwig.execute(
                    """
                    var sb = state.cursorTrack.clipLauncherSlotBank();
                    sb.createEmptyClip(args.slot, Math.max(1, Math.round(args.beats)));
                    sb.select(args.slot);
                    sb.showInEditor(args.slot);
                    return {ok: true};
                    """,
                    bridge_path=path,
                    args={"slot": idx, "beats": clip["duration_beats"]},
                    connection_id=connection_id, project_id=project_id,
                )
                time.sleep(0.35)
                if clip["notes"]:
                    step_size = 0.25
                    bw_notes = [
                        {
                            "step": round(n["time_beats"] / step_size),
                            "key": n["key"],
                            "velocity": max(1, min(127, round(n["velocity"] * 127))),
                            "duration": n["duration_beats"],
                        }
                        for n in clip["notes"]
                    ]
                    bitwig_selection.write_notes(
                        bw_notes,
                        bridge_path=path,
                        clip="launcher",
                        key_origin=0,
                        step_origin=0,
                        step_size=step_size,
                        clear=True,
                        connection_id=connection_id,
                        project_id=project_id,
                    )
            created.append({"kind": "midi", "name": tr["name"], "clips": len(tr["clips"])})
        return {"daw": "bitwig", "created": created}

    raise ValueError(f"Unsupported push target: {to!r}")


def _match_track(tracks: list[dict], target_name: str) -> dict | None:
    exact = [t for t in tracks if t["name"] == target_name]
    if exact:
        return exact[0]
    ci = [t for t in tracks if t["name"].lower() == target_name.lower()]
    if ci:
        return ci[0]
    return tracks[0] if len(tracks) == 1 else None


def adopt(
    *,
    from_daw: Literal["reaper", "live", "bitwig", "dawproject"],
    path: str | Path,
    kind: Literal["midi", "audio"],
    track_key: str,
    work_dir: str | Path,
    source_track: str | None = None,
    generated_sha256: str | None = None,
    clip: str = "launcher",
    key_origin: int = 0,
    step_size: float = 0.25,
    duration_s: float = 4.0,
    wav_path: str | Path | None = None,
    connection_id: str | None = None,
    project_id: str | None = None,
) -> dict:
    """Adopt human MIDI or audio edits from REAPER, Live, or Bitwig as an auto-override."""
    daw = from_daw.lower()
    if kind not in ("midi", "audio"):
        raise ValueError(f"kind must be 'midi' or 'audio', got {kind!r}")

    if kind == "midi":
        target = {key: value for key, value in
                  (("connection_id", connection_id), ("project_id", project_id)) if value is not None}
        if daw == "reaper":
            snap = reaper_selection.inspect_selection(resource_path=path, **target)
            raw_notes = snap.get("notes", [])
            origin = float(snap["range_qn"][0]) if snap.get("range_qn") else 0.0
            shifted = [
                {
                    "time_beats": float(n["start_qn"]) - origin,
                    "duration_beats": float(n["end_qn"]) - float(n["start_qn"]),
                    "key": int(n["pitch"]),
                    "velocity": int(n["velocity"]),
                    "channel": int(n.get("channel", 0)),
                }
                for n in raw_notes
            ]
            return save_midi_override(
                work_dir, track_key, shifted, daw="reaper",
                source_info={"range_qn": snap.get("range_qn")},
                generated_sha256=generated_sha256,
            )
        if daw == "live":
            snap = ableton.inspect_selection(bridge_path=path, **target)
            selected_ids = set(snap.get("selected", []))
            raw_notes = [n for n in snap.get("notes", []) if not selected_ids or n["note_id"] in selected_ids]
            return save_midi_override(
                work_dir, track_key, raw_notes, daw="live",
                source_info={"clip_name": snap.get("clip_name")},
                generated_sha256=generated_sha256,
            )
        if daw == "bitwig":
            readback = bitwig_selection.read_notes(
                bridge_path=path, clip=clip, key_origin=key_origin, step_size=step_size,
                connection_id=connection_id, project_id=project_id,
            )
            if not readback.get("exists"):
                raise bitwig.BridgeError(f"No selected {clip} clip in Bitwig to adopt")
            converted = [
                {
                    "time_beats": float(n["step"]) * float(step_size),
                    "duration_beats": float(n["duration"]),
                    "key": int(n["key"]),
                    "velocity": float(n["velocity"]),
                    "channel": 0,
                }
                for n in readback.get("notes", [])
            ]
            return save_midi_override(
                work_dir, track_key, converted, daw="bitwig",
                source_info={"clip": clip, "loop_length": readback.get("loop_length")},
                generated_sha256=generated_sha256,
            )
        if daw == "dawproject":
            parsed = read_dawproject(path)
            wanted = source_track or track_key
            track = _match_track(parsed["midi_tracks"], wanted)
            if track is None:
                raise ValueError(
                    f"No matching MIDI track {wanted!r} in {path}; "
                    f"available: {[t['name'] for t in parsed['midi_tracks']]}"
                )
            return save_midi_override(
                work_dir, track_key, track["notes"], daw="dawproject",
                source_info={"dawproject": str(path), "track_name": track["name"]},
                generated_sha256=generated_sha256,
            )
        raise ValueError(f"Unsupported DAW for MIDI adopt: {from_daw!r}")

    # kind == "audio"
    if wav_path is not None:
        return save_audio_override(
            work_dir, track_key, wav_path, daw=daw,
            source_info={"imported_from": str(wav_path)},
            generated_sha256=generated_sha256,
        )
    if daw == "dawproject":
        extract_dir = _override_dir(work_dir) / "_dawproject_extract"
        parsed = read_dawproject(path, extract_audio_to=extract_dir)
        wanted = source_track or track_key
        track = _match_track(parsed["audio_tracks"], wanted)
        if track is None or not track["clips"] or "extracted_path" not in track["clips"][0]:
            raise ValueError(
                f"No extractable audio track {wanted!r} in {path}; "
                f"available: {[t['name'] for t in parsed['audio_tracks']]}"
            )
        return save_audio_override(
            work_dir, track_key, track["clips"][0]["extracted_path"], daw="dawproject",
            source_info={"dawproject": str(path), "track_name": track["name"]},
            generated_sha256=generated_sha256,
        )
    if daw == "bitwig":
        cap = bitwig_audio.capture_master(
            bridge_path=path, duration_s=duration_s,
            connection_id=connection_id, project_id=project_id,
        )
        return save_audio_override(
            work_dir, track_key, cap["path"], daw="bitwig",
            source_info={"captured_duration_s": cap["duration_s"], "timing_note": cap["timing_note"]},
            generated_sha256=generated_sha256,
        )
    raise ValueError(
        f"Audio adopt from {daw!r} requires `wav_path` (render/capture in {daw} first, then adopt)."
    )
