# Project analysis and export commands

Use `uv run tactus` inside a work, or install the CLI once with uv for the shorter
`tactus` command. Inside a work, both use that work's locked Tactus version and dependencies. Register the work's Python functions by name; use the same CLI
for built-in and custom operations.

## Contents

- [Install and select a work](#install-and-select-a-work)
- [Native dependency health and recovery](#native-dependency-health-and-recovery)
- [Test and lint a work](#test-and-lint-a-work)
- [Register local functions](#register-local-functions)
- [Listen](#listen)
- [Export a completed render](#export-a-completed-render)
- [Attribution boundary](#attribution-boundary)
- Rendering on request with a loaded work: [`tactus serve`](../serve/references/serve.md)

## Install and select a work

For a fixed global installation, replace `FULL_COMMIT` with the chosen published commit SHA:

```bash
uv tool install --python 3.12 "tactus @ git+https://github.com/rytho-ai/tactus.git@FULL_COMMIT"
tactus init my-work
cd my-work
```

The tool is installed from Git, so editing or switching a development checkout cannot
change it. `init` pins the same commit in the work. Use `--force` when replacing an existing
tool installation. This fixes the Tactus source revision; the work's `uv.lock` fixes its
full dependency environment.

For a checkout-only development path, a global executable is optional:

```bash
uv run tactus init ../my-work --tactus-path .
cd ../my-work
uv run tactus doctor
```

From another directory, use `uv run --project /path/to/tactus tactus init /path/to/work
--tactus-path /path/to/tactus` on one command line. `uv run tactus ...` is the direct
alternative when no global CLI is installed. Use `uv run python script.py` for work
scripts so the selected interpreter and dependencies match the work. Runtime and
agent-plugin installation remain separate.

For a development checkout:

```bash
uv tool install --python 3.12 --editable /path/to/tactus
tactus init my-work --tactus-path /path/to/tactus
cd my-work
uv add PACKAGE  # only when the work needs another dependency
```

For a portable work, `tactus init DIR --tactus URL@REV` pins a published revision instead.
An editable path follows local source changes; it does not freeze the checkout.

From then on, use `tactus ...` directly. The launcher selects an explicit `--project`,
a work passed by its parent launcher, or a recognizable current uv work environment;
otherwise it discovers the nearest `pyproject.toml` from cwd, including parents.
An unrelated nearest Python project ends discovery. In a Tactus work it runs
`uv run --project DIR --locked -- python -m
tactus.cli ...`. This installs/syncs the locked environment as needed. Missing or outdated
locks fail with no fallback to the global installation; use `uv lock` when intentionally
changing dependencies. `tactus doctor` reports the selected project, interpreter and version.
`init` uses the launcher installation; outside a work commands use the global environment.

Use `tactus --project /path/to/work ...` to select a work from elsewhere. Put `--project`
before the subcommand. File arguments remain relative to your invoking directory. A work
pinned to an older Tactus exposes that version's commands; update its dependency deliberately
to adopt new commands. `uv run tactus ...` remains usable but is unnecessary for daily use.

### Moving a local development work

For a work created with `--tactus-path`, check that the Tactus path in
`[tool.uv.sources]` still points to the intended checkout. Run `uv sync --locked`
from the moved work. A change in directory depth can invalidate relative paths
in `uv.lock` even when the checkout itself has stayed in place.

If uv reports a stale lock, confirm the source path first, then run `uv lock`.
Review `git diff -- pyproject.toml uv.lock` for unintended dependency changes
and retry `uv sync --locked` before rendering.

## Selecting a work's environment

From another directory, choose the work explicitly and keep file paths unambiguous:

```bash
tactus --project /path/to/work doctor
tactus --project /path/to/work run /path/to/work/song.py --out /path/to/work/runs/a
```

`--project` selects dependencies and custom command registrations; it preserves the
caller's cwd. A work without its own `uv.lock` that is a member of an enclosing uv workspace
(listed by `[tool.uv.workspace]` `members` and not `exclude`d) runs with the workspace root's
`uv.lock` and `.venv`, as uv itself resolves it; plain `tactus ...` works there too. Source/input/output arguments still refer to the caller's directory.
The render entry then resolves its own relative imports/files from its source directory.

For work-local Python scratch scripts, use its locked uv environment:

```bash
uv run --project /path/to/work --locked -- python /path/to/work/check.py
```

`uv run --project WORK` selects an environment while keeping cwd. Current Tactus recognizes
uv's running context when activation matches the interpreter and its default `.venv`
belongs to a Tactus work, so `uv run --project WORK --locked tactus doctor` keeps that work.
An activated environment by itself does not override project discovery. For custom/shared
environment locations, use explicit `tactus --project WORK`; automatic uv recognition is
limited to a work's default `.venv`. Older pinned launchers may still rediscover cwd:
use explicit selection or deliberately upgrade the work before relying on this behavior.

`doctor` retains its existing project/version/environment fields and also reports
`interpreter`, `lock` (path/hash or null), `package_source` (installation provenance or null),
and `environment_matches_project` (default `.venv` match, or null without a work).
Check the project, interpreter and package source together: different revisions can share
the same package version. A false match can reveal that a directly invoked module is using
another environment; retry through the installed launcher with explicit `--project`.
This diagnostic compares the default `.venv`: the work's own, or, for a work without its own
`uv.lock` that is a member of an enclosing uv workspace, the workspace root's. Custom
environment locations are not compared.
Locks control versions; updating the global CLI does not upgrade a work's pinned Tactus.

## Native dependency health and recovery

`init` writes build settings for `pedalboard`, `pyqmdsp` and `pytimestretch`: CMake is installed in
an isolated build environment, and each build uses a temporary CMake directory.
This prevents a system Intel CMake or a previous CMake cache from producing Intel
binaries inside a wheel labeled arm64. The settings do not pin a CPU architecture;
uv selects build tools for the chosen Python/platform. `init` still only scaffolds
and locks; `uv sync` or the first work command installs dependencies.

Pedalboard uses the fixed OpenMIRLab Git source in Tactus dependency metadata,
rather than a registry wheel. First installation compiles its native extension.
On Debian/Ubuntu install its system headers before `uv sync`:

```bash
sudo apt-get update
sudo apt-get install -y pkg-config libsndfile1 libx11-dev libxrandr-dev \
  libxinerama-dev libxrender-dev libxcomposite-dev libxcb-xinerama0-dev \
  libxcursor-dev libfreetype6-dev libasound2-dev
```

macOS needs Xcode command-line tools; Windows needs a configured MSVC C++ toolchain.
These prerequisites do not establish validation on every platform. CI configures cold
native-build jobs for Linux x64, Windows x64, macOS arm64 and macOS Intel; check the
results for the exact revision you install. Preserve the Git source and full commit when updating a
work deliberately; installing Spotify's same-numbered PyPI release does not provide
the fork's curves, buses or configuration API.

On Intel macOS, current Numba/llvmlite releases no longer provide prebuilt wheels.
Source builds require LLVM 22; installing ordinary Xcode command-line tools alone
is insufficient. The Intel CI job installs `llvmdev=22.1.8` from conda-forge using
micromamba and sets `CMAKE_PREFIX_PATH` to that environment's prefix before running
uv. With micromamba installed, the equivalent setup is:

```bash
micromamba create -y -p "$HOME/.local/share/tactus-llvm" -c conda-forge llvmdev=22.1.8
export CMAKE_PREFIX_PATH="$HOME/.local/share/tactus-llvm"
uv sync
```

Keep that LLVM environment available for later installs. Python and Tactus packages
remain managed by uv. This does not lower Numba or cap NumPy for other dependencies
in the work. Apple Silicon users should select an arm64 Python rather than an Intel
Python under Rosetta.

Run `tactus doctor` inside the work (or `tactus --project WORK doctor`). In addition
to the environment fields above, it reports the running Python's `architecture`
and `native_dependencies`. It exercises Pedalboard's native gain curve and required
hosting/persistence entry points, plus small real computations with QM-DSP,
Rubber Band, Signalsmith and PaulStretch in isolated subprocesses. An import failure,
crash, invalid output or 30-second per-probe timeout gives `status: "error"` and exit
code 2, with the affected engine and diagnostic; successful checks give exit code 0.
This checks native compatibility, not musical quality or every algorithm.

Existing works retain their configuration and pinned Tactus version. To repair an
old work, first confirm that its Python architecture is intentional (normally
`arm64` on Apple Silicon, or `x86_64` for a deliberate Intel/Rosetta environment).
Merge these entries into the work's `pyproject.toml` without duplicating existing
TOML tables; for a uv workspace, configure the workspace root:

```toml
[tool.uv.extra-build-dependencies]
pedalboard = ["cmake>=3.24"]
pyqmdsp = ["cmake>=3.24"]
pytimestretch = ["cmake>=3.24"]

[tool.uv.config-settings-package]
pedalboard = { "build-dir" = "" }
pyqmdsp = { "build-dir" = "" }
pytimestretch = { "build-dir" = "" }
```

Then, from that work/environment root:

```bash
uv sync --locked --reinstall-package pedalboard --reinstall-package pyqmdsp --reinstall-package pytimestretch
tactus doctor
```

These settings change the build cache identity, avoiding wheels built under the
old configuration; do not clear the entire uv cache. They require a uv version
supporting `extra-build-dependencies` and `config-settings-package` (verified with
uv 0.13.12). A work pinned to older Tactus will still have the old metadata-only
`doctor`; upgrade that pin deliberately to use the native checks. Neither `doctor`
nor updating the global launcher changes a work's dependencies automatically.
CMake is a build tool, not a runtime dependency. Global `uv tool install` environments
are separate: these project settings cover the checkout and generated works.

## Test and lint a work

Run from the work root so both tools use its configuration:

```bash
uv run --locked --with pytest pytest
uv run --locked --with ruff ruff check .
```

`--with` supplies development tools for this invocation without adding runtime
requirements or changing the work lock. To lock tool versions for repeated checks,
use `uv add --group dev pytest ruff`, then `uv run --group dev pytest` and
`uv run --group dev ruff check .`.

New `tactus init` works include local pytest and Ruff settings. Tests can live at the
work root or under `tests/`; generated `runs/`, `pool/`, `analyses/` and `exports/`
directories are excluded from recursive checks. Pytest retains its usual excluded
build/hidden directories. Ruff uses explicit error, unused-name and import-order rules,
with work-local modules treated as first-party and Tactus as a third-party dependency.
The work does not inherit an enclosing product repository's lint policy.
These are editable defaults, not a runtime restriction.

For an older work, merge the following sections into its `pyproject.toml`, preserving
any deliberate existing tool settings. This updates tooling only; it does not upgrade
its locked Tactus or other dependencies.

```toml
[tool.pytest.ini_options]
norecursedirs = [
    "*.egg", ".*", "_darcs", "build", "CVS", "dist", "node_modules", "venv", "{arch}",
    "runs", "pool", "analyses", "exports",
]

[tool.ruff]
line-length = 100
src = ["."]
extend-exclude = ["runs", "pool", "analyses", "exports"]

[tool.ruff.lint]
select = ["E4", "E7", "E9", "F", "I"]

[tool.ruff.lint.isort]
known-third-party = ["tactus"]
```

Recovery worktrees can remain under ignored `runs/`; recursive tests and lint skip
them. To check a recovery worktree deliberately, run these commands from that worktree's
own root. Explicit paths or command-line overrides can opt into excluded content; the
exclusions are discovery defaults, not a sandbox.

## Register local functions

```toml
[tool.tactus.analysis]
"stereo.width" = "measurements:width"

[tool.tactus.export]
"my-delivery" = "delivery:bundle"
```

Modules are imported from the work root or installed dependencies. Use distinctive module
names that do not shadow Python or dependency packages. Only the selected custom function is
imported; listing commands does not import all plugins. Built-in name conflicts are errors.
Functions must be synchronous, with the first two arguments as shown below and additional
parameters keyword-only. They remain directly callable from Python.

Parameters become flags: `window_ms: float = 100` becomes `--window-ms 100`. Parameters
without defaults are required. `bool` becomes `--flag` / `--no-flag`; `str`, `int`, `float`
use those types; lists/dicts and other annotations parse JSON. An unannotated flag takes a
string. Use annotations and JSON-valued defaults. `out`, `brief`, an exporter's `replace`,
help and dispatch fields are reserved; a parameter with one of these names is an error.
Type parsing does not replace validation inside your function.

## Listen

`tactus listen` is the canonical command; `tactus analyze` remains a compatible
alias. Python uses `tactus.listen` for DSP and `tactus.listen.models` for
ML. Work registrations still use `[tool.tactus.analysis]`.

```python
import numpy as np


def width(audio, sample_rate, *, window_ms: float = 100.0):
    """Measure the first window's stereo side/mid RMS ratio (linear)."""
    if audio.ndim != 2 or audio.shape[1] != 2:
        raise ValueError("stereo required")
    frames = round(window_ms * sample_rate / 1000)
    if frames < 1:
        raise ValueError("window too short")
    audio = audio[:frames]
    mid = (audio[:, 0] + audio[:, 1]) / 2
    side = (audio[:, 0] - audio[:, 1]) / 2
    denominator = np.sqrt(np.mean(mid ** 2))
    return {"ratio": float(np.sqrt(np.mean(side ** 2)) / denominator) if denominator else None}
```

The runnable [example](https://github.com/rytho-ai/tactus/tree/main/examples/project-commands) implements windowed values
and an optional array curve.

```bash
tactus listen --help
tactus listen stereo width --help
tactus listen stereo width mix.wav --window-ms 100 --out measurements
```

The function receives decoded audio (mono `(frames,)` or frames-first channels) and its
sample rate. Standalone files decode as float64; run/excerpt directories use the published
WAV loader's float32 arrays. Choose your calculation dtype explicitly when precision matters,
for example `audio = np.asarray(audio, dtype=np.float64)` before squaring/reducing.
It returns a dict. Each input produces one JSON line with `path`, `analysis`,
`revision` (optional function attribute, otherwise null), effective `params`, `sample_rate`,
`result`, `input_sha256` and `provenance`. A run directory measures its published audition
WAVs and adds each output name. It does not substitute original arrays for the heard audio.
Non-finite scalar measurements become null.

Use `--json` for a single JSON array containing every report (including a one-item
array for a single file). Without it, output remains one JSON object per line for
compatibility. An error emits one error object and a nonzero exit code, rather than
a success array. `--brief` omits outer provenance/parameters and the top-level
`result.schema`, retaining the measured values. Combine them for downstream scripts:

```bash
uv run tactus listen level sample_peak runs/a --json --brief
```

Full stdout and `--out` result files retain their schemas. `json` is a reserved CLI
parameter name, like `brief` and `out`; custom analysis arguments must use another name.

Builtin results also include the data declarations described in
[Analysis coordinates and images](runtime.md#analysis-coordinates-and-images).
Custom functions own their returned metadata; the runtime does not infer or attach a
schema for them. If reusing a builtin result while changing its values or coordinates,
update its declarations to describe the new result.

Use `from tactus.listen import schema` to declare custom data with the same public
helpers as builtins. For example, a signed mono waveform observation (channels averaged):

```python
import numpy as np
from tactus.listen import schema

def waveform(audio, sample_rate):
    samples = audio if audio.ndim == 1 else audio.mean(axis=1)
    return schema.attach(
        {"clock": np.arange(len(samples)) / sample_rate, "samples": samples},
        sample_rate=sample_rate, frames=len(samples), coordinate_keys=["clock"],
        fields={"samples": schema.series(
            schema.axis("clock", "time", "s", "linear", origin="input_start", at="point"),
            schema.value("sample_amplitude", "FS"),
        )},
    )
```

`attach` returns a shallow result copy with fresh metadata and validates field roles,
selectors, dimensions and window support. Existing arrays stay unchanged. Use `grid`
with explicit `dimensions`, `events` for points/spans, or `summary` for a scalar;
constructors return plain dictionaries. Classify other existing keys using
`coordinate_keys`, `parameter_keys` or `auxiliary_keys`. Unknown semantics can be omitted
in handwritten descriptors. `schema.validate(result)` also checks handwritten schemas;
it does not verify algorithmic correctness, units or estimator accuracy. Legacy custom
results without schema remain supported. This example needs `--out` for arrays and
does not add waveform image support.

`--out DIR` saves each result under its own input/command identity directory, along with
`result.json`. Nested NumPy arrays become attachments in `arrays.npz`; their JSON references
include `file`, `key`, `shape` and `dtype`. Arrays require `--out`; object arrays are rejected.
Existing result directories are preserved and rejected on repeat; choose a new destination
for a fresh execution. A callable may reserve keyword-only `out` to receive a runtime-owned
NPZ file path (or None); returning arrays is simpler for new code, including current STFT.
Logs go to stderr. Freeze accepted analysis results as materials or constants before using
them for creative decisions in `render`.

## Export a completed render

To hand a saved run to a native REAPER project, register the
[REAPER bridge exporter](../daw/references/reaper.md#hand-completed-audio-to-reaper).

```bash
tactus export wav runs/a --out delivery/pcm
tactus export wav runs/a --subtype DOUBLE --out delivery/original
tactus export flac runs/a --out delivery/flac
tactus export stems runs/a --names '["drums", "bass"]' --out delivery/stems
tactus export my-delivery runs/a --out delivery/label --title "Chosen candidate"
tactus export web runs/a --codec aac --bitrate 224k --out delivery/web
tactus export web runs/b --codec aac --bitrate 224k --out delivery/web --replace --brief   # deliver again
tactus export srt runs/a --output mix --lane lyrics --out delivery/subs
tactus export curves runs/a --fps 30 --measures '["rms", "peak"]' --events '["kick"]' --out delivery/curves
```

`run` saves original returned arrays plus their receipt in `render/` and `render.json` before
writing the default PCM24 audition WAVs. It still renders and delivers in one command. If
that delivery fails after the checkpoint, the original arrays and candidate takes survive;
retry with `tactus export`, without rerunning instruments. Failures before completion remove
the new run directory. Keep `render.json`, `render/` and `receipt.json` together.

This adds storage: float32 arrays use about 4 bytes per sample value, float64 about 8, in
addition to 3 bytes for PCM24 audition audio (plus headers and provenance). There is no
automatic cleanup. Saved takes separately preserve selected intermediate performances as
reusable materials; `take export` transfers one of those bundles.

Export verifies the checkpoint's array and receipt hashes. `wav` defaults to the identical
PCM24 conversion and filenames used by `run`; FLOAT casts to float32 and DOUBLE to float64,
preserving headroom. `flac` and `stems` encode PCM24 with clipping counts. `stems` defaults to
every named output except literal `mix`; explicit `--names` selects a JSON list. `wav` and
`flac` default to every output and accept the same `--names`. No exporter
resamples, aligns, normalizes or assumes stems sum to the master. Older runs/excerpts without
`render.json` use verified saved WAVs; the record labels this `published-pcm`, whose lost
precision/headroom cannot be recovered. A corrupt checkpoint fails instead of using PCM.

A custom exporter receives verified, read-only named arrays and the sample rate:

```python
import soundfile as sf


def bundle(outputs, sample_rate, *, out, title: str = "Demo"):
    """Deliver the chosen mix as FLOAT WAV."""
    sf.write(out / "mix.wav", outputs["mix"], sample_rate, subtype="FLOAT")
    return {"title": title, "mix": "mix.wav"}
```

`out` is a newly created `pathlib.Path` directory, outside the source run. Write artifacts
there and return a finite JSON dict, using relative paths for your files. The runtime hashes
all files and writes `export.json` last, with source identity, callable, effective parameters,
result and provenance. This filename is reserved; symlinks and special files are rejected.
On failure only the newly created delivery directory is removed. Existing output locations
are rejected before calling your exporter, unless `--replace` names a directory an earlier
`tactus export` wrote: the exporter then writes a new directory beside it (that is its `out`,
so return relative paths), which replaces the earlier one only after it succeeds. `--brief`
prints the status, directory, record, file count and a short result instead of every file
path. Exporting never invokes the original render code.

An exporter that also declares keyword-only `time_map=None` and/or `run_identity=None`
receives the run's verified map (the dict from `map.json`, or `None` when the run has none)
and `{run, manifest_sha256, receipt_sha256, map_sha256, origin}`. They are never CLI flags.
Exporters without them are called as before. `export.json` records `source.map` as
`{sha256}` or `null`; a `map.json` that no longer matches its recorded hash fails the export
(`source_corrupt`).

### Delivering with the map: `web`, `srt`, `curves`

None of these resamples, normalizes, mixes or trims; `web --bit-depth 16` rounds samples only when asked.

- **`web --codec wav|flac|aac|opus [--bitrate 224k] [--bit-depth 16] [--names JSON] [--peaks 2000 | 0]`** writes
  `audio/<name>-<sha8>.<ext>` (`sha8` from the PCM24 WAV's sha256, the run's own WAV name) and
  `bundle.json` (`kind` `tactus.web-bundle`): `source` (`run`: the run directory's name only,
  since bundles get published; `export.json` keeps the path; `manifest_sha256`,
  `receipt_sha256`, `map_sha256`), `sample_rate`, per output `file` (relative to the bundle
  directory), `codec`, `bitrate`,
  `frames`, `seconds`, `channels`, `source_sha256`, `peak_dbfs`, `clipped_samples`,
  `integrated_lufs` (`null` when too short), `peaks` (largest absolute sample per bucket; null with `--peaks 0`) and
  `decoded` (`frames`, `offset_frames`, `decoder`; AAC adds `padding_frames`), plus `map` (frames) and `map_seconds`
  (every position divided by the rate). The codec is required; `aac` (.m4a) and `opus` need
  `--bitrate` and run `ffmpeg`, recorded as a tool. Each file is decoded again and differences
  are reported in the result's `decoded_mismatch` (printed by the CLI and kept in
  `export.json`), not refused. `offset_frames` is a cross-correlation estimate over the first
  seconds: quiet or strictly periodic material can make it pick a neighbouring lag, so compare
  the samples before treating a few frames as a real shift. ffmpeg decodes AAC's last
  packet whole (One Tape: 838656 frames for 837818), so the decoded AAC is first trimmed (for the check; the delivered file is unchanged) to the length the
  MP4 declares (sample table minus the edit list's priming), which is what browsers play; the
  surplus is `padding_frames`. `wav` writes the
  run's PCM24 bytes; `flac` decodes to the same samples, or with `--bit-depth 16` to them rounded
  to 16 bits (half to even, no dither; 《門》: 26 MB instead of 65 MB). Each entry records
  `bit_depth` (null for lossy codecs).
- **`srt --output NAME --lane NAME [--text-field text]`** writes `<lane>.srt` from a spans lane;
  frames become the nearest millisecond (an exact half goes later). Items without text are
  skipped; items whose `status` is not `checked` are written and counted as `unsure`.
- **`curves --fps N [--names] [--measures '["rms","peak"]'] [--events '["kick"]'] [--map-output NAME]`**
  writes `curves.json` (`kind` `tactus.curves`). Frame `i` is time `i / fps`. Measures are
  `level.rms_curve` / `level.peak_curve` (dBFS, `null` for silence or past an output's end)
  with a `1/fps` window on a 1 ms hop, each frame taking the window whose centre is nearest
  its time, so no value is interpolated and 32 kHz at 30 fps does not drift; `max_offset_s`
  reports the largest distance. `events` counts a points lane's items per frame interval,
  per output. `grid` (`bar`, `bar_phase`, `beat_phase`) and `spans` (`index`, `labels`) come
  from `--map-output` (default: the only output the map describes). Decay, normalization and
  smoothing are the picture's choice.

## Attribution boundary

Records include input hashes, callable source identity, local Python source inventory,
pyproject hash, dependency lock, actual environment/packages, and declared materials/tools.
Changes to observed input or project source during analysis/export fail the operation.
The source inventory covers local `.py` files, not every external file Python might read.
These are trusted Python functions: external I/O, network, randomness and side effects are
not sandboxed or exhaustively traced. Commit custom code, registration and the work's lock
with the work; pin any additional inputs with `material()` / `tool()`.

### Repeated lossless web delivery

For repeated revisions, `tactus export web RUN --codec flac --cache .tactus/web-cache --out DIR` reuses verified encodings, loudness and waveform measurements for content-identical outputs. Changed outputs/options/implementation recompute. WAV and FLAC only; omit the flag for an uncached export. The cache lives outside `DIR`, is disposable, and each export receives independent files and its own current run identity/map.

For a player that does not use integrated LUFS, add `--no-loudness` to web export. It omits that measurement and its analysis imports; audio encoding, sample peaks, waveform and decoder verification stay enabled. `bundle.measurements.integrated_lufs` records false and each output has `integrated_lufs: null`. Default exports continue measuring LUFS.
