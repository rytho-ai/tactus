"""Personal Library behavior uses isolated local fixtures, never the user's storage."""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

from tactus.cli import main


@pytest.fixture
def library(tmp_path, monkeypatch):
    path = tmp_path / "library"
    monkeypatch.setenv("TACTUS_LIBRARY", str(path))
    return path


def write(path, text="content"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def call(capsys, *args, code=0):
    assert main(["library", *map(str, args)]) == code
    return json.loads(capsys.readouterr().out)


def test_missing_library_inspection_does_not_create(library, capsys):
    assert call(capsys, "path") == {"status": "ok", "root": str(library)}
    assert call(capsys, "list")["items"] == []
    assert "does not exist" in call(capsys, "show", "missing", code=2)["error"]["message"]
    assert not library.exists()


def test_empty_environment_is_rejected(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TACTUS_LIBRARY", "")
    assert "empty" in call(capsys, "path", code=2)["error"]["message"]
    assert not list(tmp_path.iterdir())


def test_default_root_is_home_library(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("TACTUS_LIBRARY", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    assert call(capsys, "path")["root"] == str(tmp_path / ".tactus/library")
    assert not (tmp_path / ".tactus").exists()


def test_recursive_discovery_and_grouping(library, capsys):
    for name in (
        "ordinary/loose.py",
        "ordinary/data.wav",
        "README.md",
        "ITEM.md",
        ".hidden/a.py",
        "__pycache__/cached.py",
        "venv/lib.py",
    ):
        write(library / name)
    write(library / "package/__init__.py", "raise AssertionError('never imported')")
    write(library / "package/internal.py")
    write(library / "runnable/run.py", "raise AssertionError('never run')")
    write(library / "runnable/assets/a.txt")
    write(library / "explicit/ITEM.md", "Whole folder")
    write(library / "explicit/member.py")
    write(library / "explicit/nested/ITEM.md", "Nested folder")
    write(library / "explicit/nested/helper.py")
    (library / "linked").symlink_to(library / "ordinary", target_is_directory=True)
    items = {x["id"]: x for x in call(capsys, "list")["items"]}
    assert set(items) == {
        "ordinary/loose.py",
        "ordinary/data.wav",
        "package",
        "runnable",
        "explicit",
        "explicit/nested",
    }
    assert items["runnable"]["runnable"] is True
    assert items["package"]["runnable"] is False
    assert items["ordinary/loose.py"]["runnable"] is False


def test_explicit_children_take_precedence_over_implicit_package(library, capsys):
    write(library / "package/__init__.py")
    write(library / "package/helper.py")
    write(library / "package/nested/ITEM.md")
    assert [x["id"] for x in call(capsys, "list")["items"]] == ["package/nested"]


def test_yaml_metadata_full_text_and_members(library, capsys):
    text = '---\nalias: "warm: pad"\ntype: instrument\ndescription: |\n  First line\n  Second line\n---\n# Instructions\nRead me.\n'
    write(library / "synth/ITEM.md", text)
    write(library / "synth/code.py", "raise AssertionError('never imported')")
    write(library / "synth/assets/file.bin")
    item = call(capsys, "show", "warm: pad")["item"]
    assert item["id"] == "synth"
    assert item["type"] == "instrument"
    assert item["description"] == "First line\nSecond line\n"
    assert item["item_md"] == text
    assert item["members"] == ["ITEM.md", "assets/", "assets/file.bin", "code.py"]


@pytest.mark.parametrize(
    "frontmatter", ["alias: 12", "type: [a]", "description: null", "[a]", "alias: [", "alias: a\n"]
)
def test_invalid_metadata_is_clear(library, capsys, frontmatter):
    ending = "" if frontmatter.endswith("\n") else "\n---\n"
    write(library / "bad/ITEM.md", "---\n" + frontmatter + ending)
    assert "ITEM.md" in call(capsys, "list", code=2)["error"]["message"]


def test_alias_and_basename_ambiguity_has_explicit_candidates(library, capsys):
    write(library / "a/item/ITEM.md", "---\nalias: shared\n---\n")
    write(library / "b/item/ITEM.md", "---\nalias: shared\n---\n")
    for name in ("item", "shared"):
        message = call(capsys, "show", name, code=2)["error"]["message"]
        assert "./a/item" in message and "./b/item" in message
    assert call(capsys, "show", "./a/item")["item"]["id"] == "a/item"


def test_alias_cannot_shadow_exact_item_or_ordinary_folder(library, capsys):
    write(library / "synth/ITEM.md", "---\nalias: ordinary\n---\n")
    write(library / "ordinary/member.txt")
    assert "Ambiguous" in call(capsys, "show", "ordinary", code=2)["error"]["message"]
    assert call(capsys, "show", "./ordinary")["item"]["kind"] == "directory"
    write(library / "synth/ITEM.md", "---\nalias: member.txt\n---\n")
    assert "Ambiguous" in call(capsys, "show", "member.txt", code=2)["error"]["message"]


def test_copy_add_keep_assets_metadata_and_independence(library, tmp_path, capsys):
    source = tmp_path / "source" / "instrument"
    for name in ("ITEM.md", "run.py", "assets/data.bin"):
        write(source / name)
    for name in (
        ".git/config",
        "__pycache__/a.pyc",
        ".venv/pyvenv.cfg",
        ".cache/data",
        "venv/a",
        ".settings",
    ):
        write(source / name)
    added = call(capsys, "add", source)
    assert added["source"] == str(source)
    assert added["destination"] == str(library / "instrument")
    assert added["id"] == "instrument"
    out = tmp_path / "work"
    copied = call(capsys, "copy", "instrument", "--into", out)
    assert copied["source"] == str(library / "instrument")
    assert copied["destination"] == str(out / "instrument")
    for name in ("ITEM.md", "run.py", "assets/data.bin"):
        assert (out / "instrument" / name).read_text() == "content"
    for name in (".git", "__pycache__", ".venv", ".cache", "venv", ".settings"):
        assert not (out / "instrument" / name).exists()
    (out / "instrument/assets/data.bin").write_text("changed")
    assert (library / "instrument/assets/data.bin").read_text() == "content"


def test_loose_files_and_explicit_members_and_folders_copy(library, tmp_path, capsys):
    source = write(tmp_path / "source.py", "print('hello')")
    call(capsys, "add", source)
    call(capsys, "copy", "source.py", tmp_path / "out")
    assert (tmp_path / "out/source.py").read_text() == source.read_text()
    write(library / "folder/ITEM.md")
    write(library / "folder/member.py")
    assert call(capsys, "show", "folder/member.py")["item"]["id"] == "folder/member.py"
    call(capsys, "copy", "./folder/member.py", tmp_path / "member")
    write(library / "ordinary/deep/file")
    call(capsys, "copy", "./ordinary", tmp_path / "ordinary-copy")
    assert (tmp_path / "ordinary-copy/ordinary/deep/file").exists()


def test_no_overwrite_or_write_inside_library(library, tmp_path, capsys):
    source = write(tmp_path / "source.txt")
    call(capsys, "add", source)
    assert "already exists" in call(capsys, "add", source, code=2)["error"]["message"]
    out = tmp_path / "out"
    write(out / "source.txt", "keep")
    call(capsys, "copy", "source.txt", out, code=2)
    assert (out / "source.txt").read_text() == "keep"
    call(capsys, "copy", "source.txt", library / "new", code=2)
    assert not (library / "new").exists()
    call(capsys, "add", library / "source.txt", code=2)
    alias = tmp_path / "alias"
    alias.symlink_to(library, target_is_directory=True)
    call(capsys, "copy", "source.txt", alias / "new", code=2)
    assert not (library / "new").exists()


@pytest.mark.parametrize(
    "identifier", ["../outside", "/tmp/outside", "nested/../../outside", ".hidden/file"]
)
def test_escape_paths_rejected(library, capsys, identifier):
    call(capsys, "show", identifier, code=2)
    assert not library.exists()


def test_symlinks_are_not_followed_or_copied(library, tmp_path, capsys):
    outside = write(tmp_path / "outside.txt")
    write(library / "item/ITEM.md")
    (library / "item/link").symlink_to(outside)
    assert "item/link" not in [x["id"] for x in call(capsys, "list")["items"]]
    call(capsys, "show", "./item/link", code=2)
    out = tmp_path / "out"
    call(capsys, "copy", "item", out, code=2)
    assert not out.exists()
    source = tmp_path / "source"
    source.mkdir()
    (source / "linked").symlink_to(outside)
    call(capsys, "add", source, code=2)
    assert not (library / "source").exists()


def test_prevent_recursive_add_and_copy(library, tmp_path, capsys):
    library.mkdir()
    call(capsys, "add", tmp_path, code=2)
    write(library / "folder/ITEM.md")
    call(capsys, "copy", "folder", library / "folder/subdir", code=2)
    assert not (library / "folder/subdir").exists()


@pytest.mark.parametrize(
    "arguments",
    [["copy", "item"], ["copy", "item", "a", "--into", "b"], ["show"], ["add"], ["run"]],
)
def test_argument_errors_are_json(library, capsys, arguments):
    call(capsys, *arguments, code=2)


def test_run_forwards_arguments_cwd_environment_streams_and_exit(library, tmp_path):
    write(
        library / "tool/run.py",
        """import json, os, pathlib, sys
print(json.dumps({"args": sys.argv[1:], "cwd": os.getcwd(), "env": os.environ["LIBRARY_TEST"], "input": pathlib.Path("input.txt").read_text()}))
print("script stderr", file=sys.stderr)
sys.exit(7)
""",
    )
    cwd = tmp_path / "work"
    write(cwd / "input.txt", "local input")
    result = subprocess.run(
        [sys.executable, "-m", "tactus.cli", "library", "run", "tool", "--flag", "value", "-x"],
        cwd=cwd,
        env={**os.environ, "LIBRARY_TEST": "inherited"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 7
    assert json.loads(result.stdout) == {
        "args": ["--flag", "value", "-x"],
        "cwd": str(cwd),
        "env": "inherited",
        "input": "local input",
    }
    assert result.stderr.strip() == "script stderr"


def test_only_discovered_folders_with_regular_runner_can_run(library, capsys):
    write(library / "script.py", "raise AssertionError('must not execute')")
    write(library / "group/ITEM.md")
    write(library / "group/internal/run.py", "raise AssertionError('must not execute')")
    for identifier in ("script.py", "group", "./group/internal", "../outside"):
        call(capsys, "run", identifier, code=2)


def test_library_module_and_yaml_load_lazily(tmp_path):
    script = """import sys
from tactus.cli import main
assert "tactus._library" not in sys.modules
assert "yaml" not in sys.modules
assert main(["library", "path"]) == 0
assert "yaml" not in sys.modules
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        env={**os.environ, "TACTUS_LIBRARY": str(tmp_path / "missing")},
        check=False,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "name", [".env", ".hidden", "venv", "cached.pyc", "__pycache__", "README.md", "ITEM.md"]
)
def test_add_rejects_excluded_root_names(library, tmp_path, capsys, name):
    source = write(tmp_path / name)
    assert "excluded" in call(capsys, "add", source, code=2)["error"]["message"]
    assert not library.exists()


def test_grouped_member_basename_does_not_shadow_discovered_item(library, capsys):
    write(library / "kick.wav", "top level")
    write(library / "velvet/ITEM.md")
    write(library / "velvet/samples/kick.wav", "grouped member")
    assert call(capsys, "show", "kick.wav")["item"]["id"] == "kick.wav"
    assert (
        call(capsys, "show", "./velvet/samples/kick.wav")["item"]["id"] == "velvet/samples/kick.wav"
    )


def test_symlink_runner_cannot_execute(library, tmp_path, capsys):
    outside = write(tmp_path / "outside.py", "raise AssertionError('must not execute')")
    write(library / "tool/ITEM.md")
    (library / "tool/run.py").symlink_to(outside)
    assert call(capsys, "show", "tool")["item"]["runnable"] is False
    call(capsys, "run", "tool", code=2)


def test_safe_yaml_rejects_python_tags(library, tmp_path, capsys):
    marker = tmp_path / "must-not-exist"
    write(
        library / "bad/ITEM.md",
        '---\nalias: !!python/object/apply:os.system ["touch ' + str(marker) + '"]\n---\n',
    )
    call(capsys, "list", code=2)
    assert not marker.exists()


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="requires named pipes")
def test_copy_special_file_rejected_before_destination_creation(library, tmp_path, capsys):
    write(library / "tool/ITEM.md")
    os.mkfifo(library / "tool/pipe")
    destination = tmp_path / "out"
    call(capsys, "copy", "tool", destination, code=2)
    assert not destination.exists()


def test_add_checks_nested_metadata_before_copy(library, tmp_path, capsys):
    write(library / "good.wav")
    marker = write(tmp_path / "pack/keys/ITEM.md", "---\nalias: 42\n---\n")
    result = call(capsys, "add", tmp_path / "pack", code=2)
    assert str(marker) in result["error"]["message"]
    assert not (library / "pack").exists()
    assert [x["id"] for x in call(capsys, "list")["items"]] == ["good.wav"]


def test_yaml_block_can_contain_indented_delimiters(library, capsys):
    write(library / "pack/ITEM.md", "---\ndescription: |\n  Intro\n  ---\n  End\n---\n")
    assert call(capsys, "show", "pack")["item"]["description"] == "Intro\n---\nEnd\n"
