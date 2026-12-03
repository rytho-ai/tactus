"""Small, shared CLI surface for one MCP server and optional DAW targets."""

import argparse
import os
import platform
from pathlib import Path

from .bridges.ableton_support._vendor.ableton_paths import user_library_candidates

LIVE_SCRIPT_NAME = "TactusMCP"
LEGACY_LIVE_SCRIPT_NAME = "TactusBridge"
BITWIG_SCRIPT_NAME = "TactusMCP"


def bitwig_scripts_candidates() -> list[Path]:
    """Return standard per-OS Bitwig Studio Controller Scripts directories."""
    home = Path.home()
    if platform.system() == "Linux":
        return [home / "Bitwig Studio" / "Controller Scripts"]
    return [home / "Documents" / "Bitwig Studio" / "Controller Scripts"]


def add_connection_arguments(parser: argparse.ArgumentParser) -> None:
    """Default to all supported DAWs while retaining targeted and legacy launch forms."""
    parser.add_argument("daw", nargs="?", choices=("reaper", "live", "bitwig"),
                        help="Optional single-DAW target; omit to expose all supported DAWs")
    parser.add_argument("--path", type=Path,
                        help="Override the directory for a single-DAW target")
    parser.add_argument("--reaper-path", type=Path,
                        help="Override REAPER's resource directory in multi-DAW mode")
    parser.add_argument("--live-path", type=Path,
                        help="Override Live's installed TactusMCP directory in multi-DAW mode")
    parser.add_argument("--bitwig-path", type=Path,
                        help="Override Bitwig's installed TactusMCP script directory in multi-DAW mode")
    legacy = parser.add_mutually_exclusive_group()
    legacy.add_argument("--resource-path", type=Path, help=argparse.SUPPRESS)
    legacy.add_argument("--ableton-path", type=Path, help=argparse.SUPPRESS)


def _candidates(daw: str) -> list[Path]:
    if daw == "live":
        libraries = user_library_candidates()
        return ([p / "Remote Scripts" / LIVE_SCRIPT_NAME for p in libraries]
                + [p / "Remote Scripts" / LEGACY_LIVE_SCRIPT_NAME for p in libraries])
    if daw == "bitwig":
        return [p / BITWIG_SCRIPT_NAME for p in bitwig_scripts_candidates()]
    home = Path.home()
    system = platform.system()
    if system == "Darwin":
        return [home / "Library" / "Application Support" / "REAPER"]
    if system == "Windows":
        appdata = os.environ.get("APPDATA")
        return [Path(appdata) / "REAPER"] if appdata else [home / "AppData" / "Roaming" / "REAPER"]
    return [home / ".config" / "REAPER"]


def _detected_path(daw: str, *, required: bool) -> Path:
    candidates = _candidates(daw)
    if daw == "live":
        # During migration, keep a running legacy bridge reachable until Live selects
        # the newly installed Control Surface and the MCP client is restarted.
        from .bridges._instances import available

        active = next((path for path in candidates if path.is_dir()
                       and available(path / "tactus-bridge")), None)
        if active is not None:
            return active
    path = next((candidate for candidate in candidates if candidate.is_dir()), None)
    if path is not None:
        return path
    if not required:
        return candidates[0]
    checked = ", ".join(str(candidate) for candidate in candidates)
    if daw == "reaper":
        advice = "In REAPER choose Options > Show REAPER resource path"
    elif daw == "bitwig":
        advice = "Run tactus connect to install the Bitwig Controller Script"
    else:
        advice = "Run tactus connect to install the Live Remote Script"
    raise ValueError(f"Cannot find {daw} connection directory. Checked: {checked}. "
                     f"{advice}. Use --path DIR if needed.")


def connection_kwargs(*, daw: str | None = None, path: Path | None = None,
                      resource_path: Path | None = None, ableton_path: Path | None = None,
                      reaper_path: Path | None = None, live_path: Path | None = None,
                      bitwig_path: Path | None = None) -> dict:
    """Resolve supported DAWs by default, without launching or changing any host."""
    if daw is None:
        if path is not None:
            raise ValueError("Use --reaper-path, --live-path or --bitwig-path without a DAW selector")
        if resource_path is not None or ableton_path is not None:
            if reaper_path is not None or live_path is not None or bitwig_path is not None:
                raise ValueError("Do not combine legacy and multi-DAW path flags")
            return ({"resource_path": resource_path} if resource_path is not None
                    else {"ableton_path": ableton_path})
        return {"resource_path": reaper_path or _detected_path("reaper", required=False),
                "ableton_path": live_path or _detected_path("live", required=False),
                "bitwig_path": bitwig_path or _detected_path("bitwig", required=False),
                "allow_missing": True}
    if any(value is not None for value in (resource_path, ableton_path, reaper_path,
                                           live_path, bitwig_path)):
        raise ValueError("Use --path with reaper/live/bitwig; do not combine it with other path flags")
    if path is None:
        path = _detected_path(daw, required=True)
    if daw == "reaper":
        return {"resource_path": path}
    if daw == "bitwig":
        return {"bitwig_path": path}
    return {"ableton_path": path}
