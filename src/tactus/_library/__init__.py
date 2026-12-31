"""A filesystem-only personal Library; inspection never imports stored Python."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path, PurePosixPath

from .._contracts import RunError

_SKIP = {"__pycache__", "node_modules", "venv", "env"}
_METADATA = {"item.md", "readme", "readme.md", "readme.rst", "readme.txt"}


def _error(message: str):
    raise RunError("invalid_request", "request", message)


def root() -> Path:
    """Resolve configuration without creating the Library."""
    configured = os.environ.get("TACTUS_LIBRARY", "~/.tactus/library")
    if not configured.strip():
        _error("TACTUS_LIBRARY must not be empty")
    return Path(configured).expanduser().resolve()


def _excluded(name: str) -> bool:
    return name.startswith(".") or name in _SKIP or name.endswith(".pyc")


def _visible(path: Path) -> bool:
    return not _excluded(path.name) and not path.is_symlink()


def _children(path: Path) -> list[Path]:
    return sorted((p for p in path.iterdir() if _visible(p)), key=lambda p: p.name)


def _marked(path: Path) -> bool:
    marker = path / "ITEM.md"
    return marker.is_file() and not marker.is_symlink()


def _metadata(path: Path) -> tuple[str | None, dict]:
    marker = path / "ITEM.md"
    if not path.is_dir() or not _marked(path):
        return None, {}
    text = marker.read_text(encoding="utf-8")
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return text, {}
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip() in {"---", "..."}), None)
    if end is None:
        _error(f"Unclosed YAML frontmatter: {marker}")
    import yaml

    try:
        data = yaml.safe_load("\n".join(lines[1:end]) + "\n")
    except yaml.YAMLError as exc:
        _error(f"Invalid YAML frontmatter in {marker}: {exc}")
    if data is None:
        data = {}
    if not isinstance(data, dict):
        _error(f"ITEM.md frontmatter must be a mapping: {marker}")
    fields = {}
    for name in ("alias", "type", "description"):
        if name in data:
            if not isinstance(data[name], str):
                _error(f"ITEM.md {name} must be a string: {marker}")
            fields[name] = data[name]
    return text, fields


def _discover(base: Path) -> set[Path]:
    """Find listed items. Only explicit markers remain visible inside another item."""
    if not base.exists():
        return set()
    if not base.is_dir():
        _error(f"Library root is not a directory: {base}")

    def visit(folder: Path) -> tuple[list[Path], list[Path]]:
        found, marked = [], []
        for child in _children(folder):
            if child.is_dir():
                descendants, explicit_descendants = visit(child)
                explicit = _marked(child)
                package = any(
                    (child / name).is_file() and not (child / name).is_symlink()
                    for name in ("__init__.py", "run.py")
                )
                if explicit:
                    found.extend([child, *explicit_descendants])
                    marked.append(child)
                elif package:
                    found.extend(explicit_descendants or [child])
                else:
                    found.extend(descendants)
                marked.extend(explicit_descendants)
            elif child.is_file() and child.name.lower() not in _METADATA:
                found.append(child)
        return found, marked

    return set(visit(base)[0])


def _record(base: Path, path: Path, discovered: set[Path], *, details: bool = False) -> dict:
    text, metadata = _metadata(path)
    if details:
        metadata.update(item_md=text, members=_members(path))
    runner = path / "run.py"
    return {
        "id": path.relative_to(base).as_posix(),
        "path": str(path),
        "kind": "directory" if path.is_dir() else "file",
        "runnable": path in discovered
        and path.is_dir()
        and runner.is_file()
        and not runner.is_symlink(),
        **metadata,
    }


def listing() -> dict:
    base = root()
    paths = _discover(base)
    return {
        "status": "ok",
        "root": str(base),
        "items": [_record(base, path, paths) for path in sorted(paths)],
    }


def _relative(base: Path, identifier: str) -> Path:
    relative = PurePosixPath(identifier)
    if relative.is_absolute() or ".." in relative.parts or not relative.parts:
        _error(f"Library ID must be a relative path without '..': {identifier!r}")
    current = base
    for part in relative.parts:
        current /= part
        if current.is_symlink() or _excluded(part):
            _error(f"Library ID contains an excluded or symbolic-link path: {identifier!r}")
    if not current.resolve().is_relative_to(base):
        _error(f"Library ID escapes the root: {identifier!r}")
    return current


def _resolve(base: Path, identifier: str, discovered: set[Path]) -> Path:
    exact = _relative(base, identifier)
    exists = exact.is_file() or exact.is_dir()
    if identifier.startswith("./"):
        if exists:
            return exact
        _error(f"Library item does not exist: {identifier!r}")
    candidates = {exact} if exists else set()
    for item in discovered:
        _, metadata = _metadata(item)
        if item.name == identifier or metadata.get("alias") == identifier:
            candidates.add(item)
    if len(candidates) > 1:
        choices = ", ".join(f"./{p.relative_to(base).as_posix()}" for p in sorted(candidates))
        _error(f"Ambiguous Library ID {identifier!r}; candidates: {choices}")
    if not candidates:
        _error(f"Library item does not exist: {identifier!r}")
    return candidates.pop()


def _members(path: Path) -> list[str]:
    result = []
    if path.is_dir():

        def visit(folder):
            for child in _children(folder):
                result.append(child.relative_to(path).as_posix() + ("/" if child.is_dir() else ""))
                if child.is_dir():
                    visit(child)

        visit(path)
    return result


def show(identifier: str) -> dict:
    base = root()
    paths = _discover(base)
    path = _resolve(base, identifier, paths)
    return {
        "status": "ok",
        "root": str(base),
        "item": _record(base, path, paths, details=True),
    }


def _check_copy(path: Path) -> None:
    """Preflight every retained entry, rejecting links and special files."""
    if path.is_symlink():
        _error(f"Cannot copy symbolic links: {path}")
    if path.is_file():
        return
    if not path.is_dir():
        _error(f"Copy source is not a regular file or directory: {path}")
    # A malformed nested marker would otherwise break subsequent Library listings.
    _metadata(path)
    for child in path.iterdir():
        if not _excluded(child.name):
            _check_copy(child)


def _ignore_copy(directory, names):
    return [name for name in names if _excluded(name)]


def _copy(source: Path, directory: Path) -> Path:
    destination = directory / source.name
    if destination.exists() or destination.is_symlink():
        _error(f"Copy destination already exists: {destination}")
    if directory == source or directory.is_relative_to(source):
        _error(f"Copy destination would be inside its source: {destination}")
    _check_copy(source)
    directory.mkdir(parents=True, exist_ok=True)
    if source.is_dir():
        shutil.copytree(source, destination, ignore=_ignore_copy)
    else:
        with source.open("rb") as src, destination.open("xb") as dst:
            shutil.copyfileobj(src, dst)
        shutil.copystat(source, destination)
    return destination


def add(source: Path) -> dict:
    base = root()
    source = source.expanduser().absolute()
    if _excluded(source.name) or (source.is_file() and source.name.lower() in _METADATA):
        _error(f"Cannot add an excluded Library name: {source.name}")
    if source.is_symlink():
        _error(f"Cannot add a symbolic link: {source}")
    source = source.resolve()
    if source == base or source.is_relative_to(base):
        _error(f"Source is already inside the Library: {source}")
    destination = _copy(source, base)
    return {
        "status": "ok",
        "root": str(base),
        "id": destination.name,
        "source": str(source),
        "destination": str(destination),
    }


def copy(identifier: str, directory: Path) -> dict:
    base = root()
    paths = _discover(base)
    source = _resolve(base, identifier, paths)
    directory = directory.expanduser().resolve()
    if directory == base or directory.is_relative_to(base):
        _error(f"Copy destination must be outside the Library: {directory}")
    destination = _copy(source, directory)
    return {
        "status": "ok",
        "root": str(base),
        "id": source.relative_to(base).as_posix(),
        "source": str(source),
        "destination": str(destination),
    }


def run(identifier: str, arguments: list[str]) -> int:
    base = root()
    paths = _discover(base)
    path = _resolve(base, identifier, paths)
    if not _record(base, path, paths)["runnable"]:
        _error(
            f"Library item is not a discovered runnable folder with a regular run.py: {identifier!r}"
        )
    return subprocess.run(
        [sys.executable, str(path / "run.py"), *arguments], check=False
    ).returncode
