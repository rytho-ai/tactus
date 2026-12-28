"""Measure declared joins and the wrap of one segment in a completed Tactus run."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from tactus.listen import join
from tactus.render_store import read_published
from tactus.runtime import RunError
from tactus.timing import timemap


def seam_arguments(time_map: dict, rate: int, segment: str) -> tuple[str, dict]:
    """Use a verified map's local join offsets and convert them to output seconds."""
    seconds = timemap.to_seconds(time_map, rate)
    segments = seconds.get("segments", {})
    if segment not in segments:
        raise ValueError(f"unknown segment {segment!r}; available: {', '.join(segments) or 'none'}")
    chosen = segments[segment]
    output = chosen["output"]
    start, end = chosen["start"], chosen["end"]
    grid = seconds.get("outputs", {}).get(output, {}).get("grid", {})
    bars = [bar for bar in grid.get("bars", []) if start < bar < end]
    at = set()
    for exit_point in chosen["joins"]:
        offsets = exit_point["at"]
        points = bars if offsets == "bars" else [start + offset for offset in offsets]
        at.update(point for point in points if start < point < end)
    arguments = {"at_s": sorted(at), "reference_s": bars}
    if chosen["loop"]:
        arguments["wrap_range_s"] = [start, end]
    return output, arguments


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("segment")
    args = parser.parse_args()
    try:
        run = read_published(args.run)
        if run.time_map is None:
            raise ValueError("run has no saved time map")
        output, arguments = seam_arguments(run.time_map, run.sample_rate, args.segment)
        if not arguments["at_s"] and "wrap_range_s" not in arguments:
            raise ValueError(f"segment {args.segment!r} declares no internal joins or loop wrap")
        measurement = join.seams(run.outputs[output], run.sample_rate, **arguments)
    except (ValueError, RunError) as exc:
        parser.exit(1, f"Could not inspect segment: {exc}\n")
    print(json.dumps({
        "segment": args.segment, "output": output, "sample_rate": run.sample_rate,
        "source_sha256": run.references[output].sha256,
        "arguments": arguments, "result": measurement,
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
