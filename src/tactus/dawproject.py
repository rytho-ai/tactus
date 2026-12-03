"""Minimal DAWproject 1.0 (.dawproject) exporter for Bitwig Studio, Audiorective & peers.

Uses the base Tactus dependencies and produces self-contained
ZIP archives with `metadata.xml`, `project.xml`, and `audio/*.wav`.

Reads: numpy · soundfile · store.encode_pcm24 · stdlib XML/ZIP
"""

from __future__ import annotations

import json
import math
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any, NotRequired, TypedDict

import numpy as np
import soundfile as sf

from .store import encode_pcm24

__all__ = [
    "AudioTrackSpec",
    "DawProjectData",
    "MarkerSpec",
    "MidiClipSpec",
    "MidiNoteSpec",
    "MidiTrackSpec",
    "dawproject",
    "read_dawproject",
    "write_dawproject",
]


class MidiNoteSpec(TypedDict, total=False):
    time_beats: float  # 0-based beat offset within clip (beat 1 = 0.0)
    duration_beats: float  # positive beat length
    key: int  # MIDI pitch 0..127
    velocity: float  # 0..1 (or 1..127 auto-normalized)
    channel: int  # MIDI channel 0..15, default 0


class MidiClipSpec(TypedDict):
    name: NotRequired[str]
    start_beats: NotRequired[float]
    duration_beats: NotRequired[float]
    notes: list[MidiNoteSpec]


class MidiTrackSpec(TypedDict):
    name: str
    notes: NotRequired[list[MidiNoteSpec]]  # shorthand single clip
    duration_beats: NotRequired[float]  # optional length for shorthand notes
    clips: NotRequired[list[MidiClipSpec]]  # multi-clip form
    volume: NotRequired[float]
    pan: NotRequired[float]
    mute: NotRequired[bool]


class AudioTrackSpec(TypedDict):
    name: str
    samples: NotRequired[np.ndarray]  # mono/stereo float array (requires sample_rate)
    sample_rate: NotRequired[int]
    wav_path: NotRequired[str | Path]  # alternative to samples + sample_rate
    start_beats: NotRequired[float]
    volume: NotRequired[float]
    pan: NotRequired[float]
    mute: NotRequired[bool]


class MarkerSpec(TypedDict):
    name: str
    time_beats: float  # 0-based beat position


class DawProjectData(TypedDict):
    path: str
    title: str
    application: dict[str, str]
    tempo: float
    meter: list[int]
    markers: list[MarkerSpec]
    audio_tracks: list[dict]  # each has id, name, volume, pan, mute, clips
    midi_tracks: list[dict]  # each has id, name, volume, pan, mute, notes (flat), clips


def _coerce_midi_clips(row: dict) -> list[dict]:
    """Accept either multi-clip `clips` or flat `notes` shorthand on a MIDI track."""
    if "clips" in row and row["clips"] is not None:
        clips = list(row["clips"])
    elif "notes" in row and row["notes"] is not None:
        notes = list(row["notes"])
        dur = row.get("duration_beats")
        if dur is None:
            ends = [
                float(n.get("time_beats", n.get("time", 0.0)))
                + float(n.get("duration_beats", n.get("duration", 0.25)))
                for n in notes
            ]
            dur = max(ends, default=4.0)
        clips = [{
            "name": str(row.get("name", "Clip")),
            "start_beats": float(row.get("start_beats", 0.0)),
            "duration_beats": float(dur),
            "notes": notes,
        }]
    else:
        clips = []
    out = []
    for clip in clips:
        notes = list(clip.get("notes", []))
        dur = clip.get("duration_beats")
        if dur is None:
            ends = [
                float(n.get("time_beats", n.get("time", 0.0)))
                + float(n.get("duration_beats", n.get("duration", 0.25)))
                for n in notes
            ]
            dur = max(ends, default=4.0)
        out.append({
            "name": str(clip.get("name", row.get("name", "Clip"))),
            "start_beats": float(clip.get("start_beats", 0.0)),
            "duration_beats": float(dur),
            "notes": notes,
        })
    return out


def _app_version() -> str:
    try:
        return version("tactus")
    except PackageNotFoundError:
        return "0.1.0"


def _safe_filename(name: str, used: set[str]) -> str:
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", name.strip()).strip("._") or "track"
    candidate = f"{stem}.wav"
    idx = 2
    while candidate in used:
        candidate = f"{stem}_{idx}.wav"
        idx += 1
    used.add(candidate)
    return candidate


def _parse_meter(raw: Any) -> tuple[int, int]:
    """Parse a time signature from `(num, den)`, `[num, den]`, `'4/4'`, or `'[4,4]'`."""
    if isinstance(raw, str):
        text = raw.strip()
        if "/" in text:
            parts = text.split("/")
            if len(parts) == 2 and all(p.strip().isdigit() for p in parts):
                num, den = int(parts[0].strip()), int(parts[1].strip())
                if num > 0 and den > 0:
                    return (num, den)
            raise ValueError(
                f"meter must be 'N/D' or a pair of positive integers, got {raw!r}"
            )
        try:
            raw = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"meter must be 'N/D' or a pair of positive integers, got {raw!r}"
            ) from exc
    if (
        isinstance(raw, (list, tuple))
        and len(raw) == 2
        and all(isinstance(v, int) and not isinstance(v, bool) and v > 0 for v in raw)
    ):
        return (int(raw[0]), int(raw[1]))
    raise ValueError("meter must be 'N/D' or a pair of positive integers (numerator, denominator)")


def _meter_from_quarters(quarters: float) -> tuple[int, int] | None:
    """Time signature for a bar of `quarters` quarter beats: 4 -> 4/4, 3.5 -> 7/8, 2.75 -> 11/16."""
    for den in (4, 8, 16):
        num = quarters * den / 4
        if num > 0 and float(num).is_integer():
            return (int(num), den)
    return None


def _infer_grid_tempo_and_meter(
    time_map: dict, sample_rate: int | None
) -> tuple[float | None, tuple[int, int] | None, list[str]]:
    """Infer `(tempo, meter, warnings)` from a Tactus `map.json` `outputs[*].grid` entry.

    `beats_per_bar` is quarter beats per bar (one number, or one per bar). Tempo is quarter-note
    BPM from bar lengths. A grid whose meter or bar tempo changes keeps its first bar's values
    and reports the change in `warnings`, because a DAWproject export carries one tempo/meter.
    """
    warnings: list[str] = []
    outputs = time_map.get("outputs")
    if not isinstance(outputs, dict) or not outputs:
        return None, None, warnings
    ordered = (["mix"] if "mix" in outputs else []) + [k for k in outputs if k != "mix"]
    grid = next(
        (outputs[k]["grid"] for k in ordered
         if isinstance(outputs.get(k), dict) and isinstance(outputs[k].get("grid"), dict)),
        None,
    )
    if grid is None:
        return None, None, warnings

    def positive(value: Any) -> bool:
        return type(value) in (int, float) and value > 0 and math.isfinite(value)

    raw = grid.get("beats_per_bar")
    per_bar = raw if isinstance(raw, list) else [raw]
    if not per_bar or not all(positive(q) for q in per_bar):
        return None, None, warnings
    if len(set(per_bar)) > 1:
        warnings.append(f"meter changes inside the grid; exported the first bar's {per_bar[0]} quarter beats")
    inferred_meter = _meter_from_quarters(float(per_bar[0]))

    inferred_tempo = None
    bars = grid.get("bars")
    if not isinstance(bars, list) or not bars:
        return inferred_tempo, inferred_meter, warnings
    lines = [float(b) for b in bars]
    if lines[0] != 0:
        warnings.append(
            f"bar 1 starts at frame {lines[0]:g}, not 0; audio is placed at 0, so DAW bar lines are offset"
        )
    end = grid.get("end")
    if positive(end) and float(end) > lines[-1]:
        lines.append(float(end))
    if sample_rate and sample_rate > 0:
        quarters = per_bar * (len(lines) - 1) if len(per_bar) == 1 else per_bar
        tempos = [
            float(q) * 60.0 * sample_rate / (b - a)
            for q, a, b in zip(quarters, lines, lines[1:])
            if b > a
        ]
        if tempos:
            first = tempos[0]
            if max(tempos) - min(tempos) > 0.005 * first:
                warnings.append(
                    f"tempo changes inside the grid ({min(tempos):.2f}-{max(tempos):.2f} BPM); "
                    f"exported the first bar's {first:.2f} BPM"
                )
                inferred_tempo = round(first, 2)
            else:
                inferred_tempo = round(sum(tempos) / len(tempos), 2)
    return inferred_tempo, inferred_meter, warnings


def _extract_time_map_defaults(
    time_map: dict | None, sample_rate: int | None = None
) -> tuple[float, tuple[int, int], list[dict], str, list[str]]:
    """Return `(tempo, meter, markers, tempo_source, warnings)`; `tempo_source` is map, grid or default."""
    tempo = 120.0
    meter = (4, 4)
    markers: list[dict] = []
    warnings: list[str] = []
    source = "default"
    if not isinstance(time_map, dict):
        return tempo, meter, markers, source, warnings
    has_tempo = False
    raw_tempo = time_map.get("tempo")
    if isinstance(raw_tempo, (int, float)) and not isinstance(raw_tempo, bool) and raw_tempo > 0:
        tempo = float(raw_tempo)
        has_tempo = True
        source = "map"
    has_meter = False
    raw_meter = time_map.get("meter")
    if raw_meter is not None:
        try:
            meter = _parse_meter(raw_meter)
            has_meter = True
        except ValueError:
            pass
    if not has_tempo or not has_meter:
        grid_tempo, grid_meter, warnings = _infer_grid_tempo_and_meter(time_map, sample_rate)
        if not has_tempo and grid_tempo is not None:
            tempo = grid_tempo
            source = "grid"
        if not has_meter and grid_meter is not None:
            meter = grid_meter
    for item in time_map.get("markers", []) or []:
        if not isinstance(item, dict) or not item.get("name"):
            continue
        if isinstance(item.get("beat"), (int, float)):
            beat = float(item["beat"])
        elif isinstance(item.get("seconds"), (int, float)):
            beat = float(item["seconds"]) * tempo / 60.0
        else:
            continue
        markers.append({"time_beats": beat, "name": str(item["name"])})
    return tempo, meter, markers, source, warnings


def write_dawproject(
    out_file: str | Path,
    *,
    audio_tracks: list[AudioTrackSpec] | None = None,
    midi_tracks: list[MidiTrackSpec] | None = None,
    tempo: float = 120.0,
    meter: tuple[int, int] | list[int] | str = (4, 4),
    markers: list[MarkerSpec] | None = None,
    title: str = "Tactus Project",
) -> dict:
    """Write a self-contained DAWproject 1.0 archive readable by Bitwig Studio and Audiorective."""
    if type(tempo) not in (int, float) or not math.isfinite(tempo) or tempo <= 0:
        raise ValueError("tempo must be a finite positive BPM")
    meter = _parse_meter(meter)

    audio_list = list(audio_tracks or [])
    midi_list = list(midi_tracks or [])
    marker_list = list(markers or [])
    if not audio_list and not midi_list:
        raise ValueError("At least one audio_track or midi_track is required")

    target = Path(out_file).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)

    next_id = 0

    def new_id() -> str:
        nonlocal next_id
        ident = f"id{next_id}"
        next_id += 1
        return ident

    project_el = ET.Element("Project", {"version": "1.0"})
    ET.SubElement(project_el, "Application", {"name": "Tactus", "version": _app_version()})

    transport_el = ET.SubElement(project_el, "Transport")
    ET.SubElement(transport_el, "Tempo", {
        "id": new_id(), "name": "Tempo", "unit": "bpm",
        "min": "20.000000", "max": "666.000000", "value": f"{float(tempo):.6f}",
    })
    ET.SubElement(transport_el, "TimeSignature", {
        "id": new_id(), "name": "Time Signature",
        "numerator": str(meter[0]), "denominator": str(meter[1]),
    })

    structure_el = ET.SubElement(project_el, "Structure")
    master_track_id = new_id()
    master_ch_id = new_id()

    used_wav_names: set[str] = set()
    wav_payloads: dict[str, bytes] = {}
    audio_track_defs: list[tuple[str, dict, str, int, int, float]] = []
    midi_track_defs: list[tuple[str, dict]] = []
    clipped_summary: dict[str, int] = {}

    def _add_channel(track_el: ET.Element, *, channels: int, role: str, destination: str | None,
                     volume: float, pan: float, mute: bool, ch_id: str | None = None) -> None:
        attrs = {"id": ch_id or new_id(), "audioChannels": str(channels), "role": role, "solo": "false"}
        if destination is not None:
            attrs["destination"] = destination
        ch_el = ET.SubElement(track_el, "Channel", attrs)
        ET.SubElement(ch_el, "Mute", {"id": new_id(), "name": "Mute", "value": "true" if mute else "false"})
        ET.SubElement(ch_el, "Pan", {
            "id": new_id(), "name": "Pan", "unit": "normalized",
            "min": "0.000000", "max": "1.000000", "value": f"{float(pan):.6f}",
        })
        ET.SubElement(ch_el, "Volume", {
            "id": new_id(), "name": "Volume", "unit": "linear",
            "min": "0.000000", "max": "2.000000", "value": f"{float(volume):.6f}",
        })

    for row in audio_list:
        name = str(row["name"])
        if "samples" in row:
            samples = np.asarray(row["samples"])
            sr = int(row["sample_rate"])
            wav_bytes, levels = encode_pcm24(samples, sr)
            clipped_summary[name] = int(levels["clipped_samples"])
            n_channels = 1 if samples.ndim == 1 else int(samples.shape[1])
            n_frames = int(samples.shape[0])
            dur_s = float(n_frames / sr)
        elif "wav_path" in row:
            wav_path = Path(row["wav_path"]).expanduser().resolve()
            wav_bytes = wav_path.read_bytes()
            info = sf.info(str(wav_path))
            sr = int(info.samplerate)
            n_channels = int(info.channels)
            dur_s = float(info.frames / sr)
            clipped_summary[name] = 0
        else:
            raise ValueError(f"audio track {name!r} needs 'samples' + 'sample_rate' or 'wav_path'")

        rel_wav = f"audio/{_safe_filename(name, used_wav_names)}"
        wav_payloads[rel_wav] = wav_bytes
        tid = new_id()
        track_el = ET.SubElement(structure_el, "Track", {
            "id": tid, "name": name, "contentType": "audio", "loaded": "true", "comment": "",
        })
        _add_channel(
            track_el,
            channels=2,
            role="regular",
            destination=master_ch_id,
            volume=float(row.get("volume", 1.0)),
            pan=float(row.get("pan", 0.5)),
            mute=bool(row.get("mute", False)),
        )
        audio_track_defs.append((tid, row, rel_wav, n_channels, sr, dur_s))

    for row in midi_list:
        name = str(row["name"])
        tid = new_id()
        track_el = ET.SubElement(structure_el, "Track", {
            "id": tid, "name": name, "contentType": "notes", "loaded": "true", "comment": "",
        })
        _add_channel(
            track_el,
            channels=2,
            role="regular",
            destination=master_ch_id,
            volume=float(row.get("volume", 1.0)),
            pan=float(row.get("pan", 0.5)),
            mute=bool(row.get("mute", False)),
        )
        midi_track_defs.append((tid, row))

    master_el = ET.SubElement(structure_el, "Track", {
        "id": master_track_id, "name": "Master", "contentType": "audio notes", "loaded": "true", "comment": "",
    })
    _add_channel(master_el, channels=2, role="master", destination=None,
                 volume=1.0, pan=0.5, mute=False, ch_id=master_ch_id)

    arrangement_el = ET.SubElement(project_el, "Arrangement", {"id": new_id()})
    lanes_el = ET.SubElement(arrangement_el, "Lanes", {"id": new_id(), "timeUnit": "beats"})

    for tid, row, rel_wav, n_channels, sr, dur_s in audio_track_defs:
        start_beats = float(row.get("start_beats", 0.0))
        dur_beats = dur_s * float(tempo) / 60.0
        track_lanes = ET.SubElement(lanes_el, "Lanes", {"id": new_id(), "track": tid})
        clips_el = ET.SubElement(track_lanes, "Clips", {"id": new_id()})
        outer_clip = ET.SubElement(clips_el, "Clip", {
            "time": f"{start_beats:.6f}",
            "duration": f"{dur_beats:.6f}",
            "playStart": "0.0",
            "fadeTimeUnit": "beats",
            "fadeInTime": "0.0",
            "fadeOutTime": "0.0",
            "enable": "true",
            "name": str(row["name"]),
        })
        inner_clips = ET.SubElement(outer_clip, "Clips", {"id": new_id()})
        inner_clip = ET.SubElement(inner_clips, "Clip", {
            "time": "0.0",
            "duration": f"{dur_beats:.6f}",
            "contentTimeUnit": "seconds",
            "playStart": "0.0",
            "playStop": f"{dur_s:.6f}",
            "fadeTimeUnit": "beats",
            "fadeInTime": "0.0",
            "fadeOutTime": "0.0",
        })
        audio_el = ET.SubElement(inner_clip, "Audio", {
            "id": new_id(),
            "algorithm": "raw",
            "channels": str(n_channels),
            "sampleRate": str(sr),
            "duration": f"{dur_s:.6f}",
        })
        ET.SubElement(audio_el, "File", {"path": rel_wav})

    for tid, row in midi_track_defs:
        track_lanes = ET.SubElement(lanes_el, "Lanes", {"id": new_id(), "track": tid})
        clips_el = ET.SubElement(track_lanes, "Clips", {"id": new_id()})
        for clip in _coerce_midi_clips(row):
            clip_el = ET.SubElement(clips_el, "Clip", {
                "time": f"{float(clip['start_beats']):.6f}",
                "duration": f"{float(clip['duration_beats']):.6f}",
                "playStart": "0.0",
                "enable": "true",
                "name": str(clip["name"]),
            })
            notes_el = ET.SubElement(clip_el, "Notes", {"id": new_id()})
            for note in clip.get("notes", []):
                t_val = float(note.get("time_beats", note.get("time", 0.0)))
                d_val = float(note.get("duration_beats", note.get("duration", 0.25)))
                vel = float(note.get("velocity", 0.8))
                if vel > 1.0:
                    vel = min(1.0, vel / 127.0)
                ET.SubElement(notes_el, "Note", {
                    "time": f"{t_val:.6f}",
                    "duration": f"{d_val:.6f}",
                    "key": str(int(note["key"])),
                    "vel": f"{vel:.6f}",
                    "rel": "0.0",
                    "channel": str(int(note.get("channel", 0))),
                })

    if marker_list:
        markers_el = ET.SubElement(arrangement_el, "Markers", {"id": new_id()})
        for m in marker_list:
            ET.SubElement(markers_el, "Marker", {
                "id": new_id(),
                "time": f"{float(m['time_beats']):.6f}",
                "name": str(m["name"]),
            })

    meta_el = ET.Element("MetaData")
    title_el = ET.SubElement(meta_el, "Title")
    title_el.text = title
    for tag in ("Artist", "Album", "OriginalArtist", "Songwriter", "Producer", "Year", "Genre", "Copyright", "Comment"):
        ET.SubElement(meta_el, tag)

    ET.indent(project_el, space="    ")
    ET.indent(meta_el, space="    ")
    project_xml = b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(project_el, encoding="utf-8")
    meta_xml = b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(meta_el, encoding="utf-8")

    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(zipfile.ZipInfo("metadata.xml"), meta_xml)
        zf.writestr(zipfile.ZipInfo("project.xml"), project_xml)
        for rel_wav, payload in wav_payloads.items():
            zf.writestr(zipfile.ZipInfo(rel_wav), payload)

    return {
        "path": str(target),
        "title": title,
        "tempo": float(tempo),
        "meter": [meter[0], meter[1]],
        "audio_tracks": [str(r["name"]) for r in audio_list],
        "midi_tracks": [str(r["name"]) for r in midi_list],
        "markers": len(marker_list),
        "clipped_samples": clipped_summary,
    }


def read_dawproject(
    in_file: str | Path,
    *,
    extract_audio_to: str | Path | None = None,
) -> DawProjectData:
    """Read a DAWproject 1.0 archive (from Tactus, Bitwig Studio, or Audiorective).

    Returns `{path, title, application, tempo, meter, markers, audio_tracks, midi_tracks}`.
    If `extract_audio_to` is given, bundled WAV files are extracted there and each audio
    clip includes `extracted_path`.
    """
    src = Path(in_file).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(f"DAWproject file not found: {src}")

    extract_root = Path(extract_audio_to).expanduser().resolve() if extract_audio_to is not None else None
    if extract_root is not None:
        extract_root.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(src, "r") as zf:
        names = set(zf.namelist())
        if "project.xml" not in names:
            raise ValueError(f"Invalid .dawproject archive (missing project.xml): {src}")

        title = ""
        if "metadata.xml" in names:
            meta_el = ET.fromstring(zf.read("metadata.xml"))
            title = (meta_el.findtext("Title") or "").strip()

        proj_el = ET.fromstring(zf.read("project.xml"))
        app_el = proj_el.find("./Application")
        application = {
            "name": app_el.attrib.get("name", "") if app_el is not None else "",
            "version": app_el.attrib.get("version", "") if app_el is not None else "",
        }

        tempo_el = proj_el.find("./Transport/Tempo")
        tempo = float(tempo_el.attrib["value"]) if tempo_el is not None and "value" in tempo_el.attrib else 120.0
        ts_el = proj_el.find("./Transport/TimeSignature")
        meter = [
            int(ts_el.attrib.get("numerator", 4)) if ts_el is not None else 4,
            int(ts_el.attrib.get("denominator", 4)) if ts_el is not None else 4,
        ]

        track_meta: dict[str, dict] = {}
        for tr_el in proj_el.findall("./Structure/Track"):
            tid = tr_el.attrib.get("id", "")
            ch_el = tr_el.find("./Channel")
            role = ch_el.attrib.get("role", "regular") if ch_el is not None else "regular"
            if role == "master":
                continue
            vol_el = ch_el.find("./Volume") if ch_el is not None else None
            pan_el = ch_el.find("./Pan") if ch_el is not None else None
            mute_el = ch_el.find("./Mute") if ch_el is not None else None
            track_meta[tid] = {
                "id": tid,
                "name": tr_el.attrib.get("name", ""),
                "content_type": tr_el.attrib.get("contentType", ""),
                "volume": float(vol_el.attrib["value"]) if vol_el is not None and "value" in vol_el.attrib else 1.0,
                "pan": float(pan_el.attrib["value"]) if pan_el is not None and "value" in pan_el.attrib else 0.5,
                "mute": (mute_el.attrib.get("value", "false").lower() == "true") if mute_el is not None else False,
            }

        audio_clips_by_track: dict[str, list[dict]] = {}
        midi_clips_by_track: dict[str, list[dict]] = {}

        for lane_el in proj_el.findall(".//Arrangement//Lanes[@track]"):
            tid = lane_el.attrib["track"]
            if tid not in track_meta:
                continue
            for clip_el in lane_el.findall("./Clips/Clip"):
                clip_name = clip_el.attrib.get("name", track_meta[tid]["name"])
                start_beats = float(clip_el.attrib.get("time", 0.0))
                dur_beats = float(clip_el.attrib.get("duration", 0.0))

                # Audio clip (either nested <Clips><Clip><Audio> or direct <Audio>)
                audio_el = clip_el.find(".//Audio")
                if audio_el is not None:
                    file_el = audio_el.find("./File")
                    rel_path = file_el.attrib.get("path", "") if file_el is not None else ""
                    entry: dict = {
                        "name": clip_name,
                        "start_beats": start_beats,
                        "duration_beats": dur_beats,
                        "audio_path": rel_path,
                        "channels": int(audio_el.attrib.get("channels", 2)),
                        "sample_rate": int(float(audio_el.attrib.get("sampleRate", 48000))),
                        "duration_s": float(audio_el.attrib.get("duration", 0.0)),
                    }
                    if extract_root is not None and rel_path in names:
                        dest = (extract_root / rel_path).resolve()
                        if not dest.is_relative_to(extract_root):
                            raise ValueError(f"Unsafe archive path in .dawproject: {rel_path!r}")
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        dest.write_bytes(zf.read(rel_path))
                        entry["extracted_path"] = str(dest)
                    audio_clips_by_track.setdefault(tid, []).append(entry)

                # MIDI clip (<Notes><Note .../>)
                notes_el = clip_el.find(".//Notes")
                if notes_el is not None:
                    notes = []
                    for n_el in notes_el.findall("./Note"):
                        vel = float(n_el.attrib.get("vel", 0.8))
                        if vel > 1.0:
                            vel = min(1.0, vel / 127.0)
                        notes.append({
                            "time_beats": round(float(n_el.attrib.get("time", 0.0)), 6),
                            "duration_beats": round(float(n_el.attrib.get("duration", 0.25)), 6),
                            "key": int(n_el.attrib["key"]),
                            "velocity": round(vel, 6),
                            "channel": int(n_el.attrib.get("channel", 0)),
                        })
                    notes.sort(key=lambda n: (n["time_beats"], n["key"], n["channel"]))
                    midi_clips_by_track.setdefault(tid, []).append({
                        "name": clip_name,
                        "start_beats": start_beats,
                        "duration_beats": dur_beats,
                        "notes": notes,
                    })

        audio_tracks = []
        midi_tracks = []
        for tid, meta in track_meta.items():
            ct = meta["content_type"]
            if tid in audio_clips_by_track or ("audio" in ct and tid not in midi_clips_by_track):
                audio_tracks.append({**meta, "clips": audio_clips_by_track.get(tid, [])})
            if tid in midi_clips_by_track or "notes" in ct:
                clips = midi_clips_by_track.get(tid, [])
                flat_notes = [
                    {**n, "time_beats": round(c["start_beats"] + n["time_beats"], 6)}
                    for c in clips
                    for n in c["notes"]
                ]
                flat_notes.sort(key=lambda n: (n["time_beats"], n["key"], n["channel"]))
                midi_tracks.append({**meta, "notes": flat_notes, "clips": clips})

        markers = [
            {
                "time_beats": float(m_el.attrib.get("time", 0.0)),
                "name": m_el.attrib.get("name", ""),
            }
            for m_el in proj_el.findall("./Arrangement/Markers/Marker")
        ]

    return {
        "path": str(src),
        "title": title,
        "application": application,
        "tempo": tempo,
        "meter": meter,
        "markers": markers,
        "audio_tracks": audio_tracks,
        "midi_tracks": midi_tracks,
    }


def dawproject(
    outputs,
    sample_rate,
    *,
    out: str | Path,
    names: list[str] | None = None,
    tempo: float | None = None,
    meter: str | None = None,
    title: str | None = None,
    time_map: dict | None = None,
    run_identity: dict | None = None,
) -> dict:
    """Export a completed Tactus render to a `.dawproject` file (or directory, writing `project.dawproject` inside).

    `tempo` and `meter` default to the run's `map.json` (its tempo/meter, else its grid: quarter-note
    BPM from bar lengths, meter from quarter beats per bar, so 3.5 -> 7/8), falling back to 120 BPM
    and 4/4. The result adds `tempo_source` (argument, map, grid or default) and `warnings` (also
    printed to stderr) for a 120 BPM fallback, a tempo or meter change, or a grid not starting at 0.
    Pass `--meter 4/4` (or `"[4,4]"` / `(4, 4)` in Python).
    """
    if names is None:
        non_mix = [n for n in outputs if n != "mix"]
        selected_names = non_mix if non_mix else list(outputs)
    else:
        if not isinstance(names, list) or not names or any(n not in outputs for n in names):
            raise ValueError("names must be a nonempty list of existing output names")
        if len(set(names)) != len(names):
            raise ValueError("names must be unique")
        selected_names = list(names)

    map_tempo, map_meter, map_markers, tempo_source, warnings = _extract_time_map_defaults(
        time_map, sample_rate=sample_rate
    )
    if tempo is not None:
        tempo_source = "argument"
    elif tempo_source == "default":
        warnings.append("no tempo given and none found in the run's map.json; exported 120 BPM (pass --tempo)")
    resolved_tempo = float(tempo) if tempo is not None else map_tempo
    resolved_meter = _parse_meter(meter) if meter is not None else map_meter
    resolved_title = (
        title
        or (run_identity.get("source") if isinstance(run_identity, dict) else None)
        or "Tactus Export"
    )

    tracks = [
        {"name": name, "samples": outputs[name], "sample_rate": sample_rate}
        for name in selected_names
    ]
    out_path = Path(out)
    target_file = out_path if out_path.suffix.lower() == ".dawproject" else out_path / "project.dawproject"
    result = write_dawproject(
        target_file,
        audio_tracks=tracks,
        tempo=resolved_tempo,
        meter=resolved_meter,
        markers=map_markers,
        title=str(resolved_title),
    )
    for warning in warnings:
        print(f"tactus export dawproject: warning: {warning}", file=sys.stderr)
    return {**result, "tempo_source": tempo_source, "warnings": warnings}
