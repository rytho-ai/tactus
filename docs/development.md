# Development

Run these commands from the Tactus checkout with Python 3.12 or newer and
[uv](https://docs.astral.sh/uv/):

```bash
uv sync --group dev
uv run tactus --version
uv run tactus doctor
uv run pytest
uv run ruff check .
```

The checkout's `.python-version` defaults to 3.12. Verify Python 3.13 in a
separate environment without replacing that default:

```bash
UV_PROJECT_ENVIRONMENT=/tmp/tactus-py313 uv sync --python 3.13 --locked --group dev
UV_PROJECT_ENVIRONMENT=/tmp/tactus-py313 uv run --python 3.13 --locked pytest
```

### CLI and native build prerequisites

Use a uv version that supports `tool.uv.extra-build-dependencies`; the consolidated
workflow is verified with uv 0.13.12. Older uv versions can ignore these native-build
settings. Update a standalone uv installation with `uv self update 0.13.12` before
syncing, or update uv through the package manager that installed it.

Tactus pins the [OpenMIRLab Pedalboard fork](https://github.com/openmirlab/pedalboard)
for native automation, explicit audio buses, MIDI/transport and configuration persistence.
The pinned Git dependency builds from source; installing a PyPI wheel of the same version
number does not provide those APIs. On Ubuntu, install the build headers before syncing:

```bash
sudo apt-get install -y build-essential pkg-config libsndfile1 libx11-dev libxrandr-dev \
  libxinerama-dev libxrender-dev libxcomposite-dev libxcb-xinerama0-dev \
  libxcursor-dev libfreetype6-dev libasound2-dev
```

For an existing work that needs Python 3.13, update its `requires-python` if it
still contains `<3.13`, deliberately upgrade its Tactus source to this version,
then run `uv python pin 3.13` and `uv lock`. Existing work locks are not upgraded
automatically. If a work adds a dependency requiring Python 3.13, set the work's
own `requires-python = ">=3.13"` so its declared minimum matches its dependencies.

Default development adds pytest/Ruff; librosa is optional and pyloudnorm is removed.
Numba remains a runtime dependency for accelerated DSP and long CQT/VQT analyses.
Individual external-reference comparisons skip with an installation hint when their
reference package is absent; independent math, edge-case and CLI tests still run.
Run the reference comparisons explicitly, or include them with the full suite:

```bash
uv run --extra librosa pytest -m reference
uv run --extra librosa pytest
```

Tests marked `oracle` compare `tactus.synth` with an installed `csound` binary and skip
when it is not on `PATH` (`uv run pytest -m oracle`).

`uv sync --group dev` removes packages left by an earlier reference run; `uv run`
alone can retain extra packages. The optional references remain pinned in `uv.lock`.

## Native dependency compatibility

The checkout and generated works use isolated CMake build dependencies and temporary
CMake build directories for Pedalboard, `pyqmdsp` and `pytimestretch`. These settings are shared
across Windows, Linux and macOS; they do not hardcode arm64 or use platform-specific
binary inspection commands. CMake does not install a C/C++ compiler: Windows source
builds need Visual Studio C++ Build Tools and an appropriate Developer Command Prompt;
Linux needs a C/C++ toolchain, and macOS needs Xcode Command Line Tools.

`verify.yml` defines fresh native-build jobs on Linux x64, Windows x64, macOS arm64
and macOS Intel with Python 3.12. Each job installs dependencies without a restored
uv cache, exercises all four native engines, and creates, syncs, diagnoses and renders
a new work. Windows explicitly selects the x64 MSVC environment. The existing `verify`
check requires every native job to pass; a failure on one platform does not cancel
the other platform jobs. This is the configured verification scope, not a claim that
an unrun workflow has passed or that every OS/architecture/Python version is supported.

Run the native checks locally with:

```bash
uv run pytest -q tests/test_native_health.py
uv run tactus doctor
```

For the real work-creation integration test, set `TACTUS_SLOW=1` in the environment
and run `uv run pytest -q tests/test_init.py::test_init_then_uv_sync_then_run_uses_the_works_own_lock`.
See [native health and recovery](../skills/references/project-commands.md#native-dependency-health-and-recovery)
for old works and diagnostic output.

## Internal contract checks

Source inventories, callable identities, attribution and completed-audio readers have
typed internal records. Check these modules with the checkout's Python environment:

```bash
uv tool run --from pyright==1.1.414 pyright --pythonpath .venv/bin/python \
  src/tactus/_source.py src/tactus/commands.py \
  src/tactus/provenance.py src/tactus/render_store.py
```

This is a scoped check, not a claim that the whole codebase is type-checked. Pyright runs
as a separate development tool and adds no runtime dependency.

## Analysis contributions

Use the public `tactus.analysis.schema` helpers for coordinate declarations; the
[schema contract and builtin audit table](analysis.md#data-schema) describe the format.
Check declarations against the actual calculation: window rounding, frame position,
padding, channel policy, units and special values. `schema.validate` checks structure,
not whether a physical unit or timestamp convention is true. Keep numerical regression
tests alongside schema checks; new metadata must preserve existing result fields and
numeric revisions when the algorithm has not changed.

```bash
uv run pytest tests/test_analysis_schema.py tests/test_generic_analysis_schema.py
```

## Product and design

Read [positioning](positioning.md) for the product principles and [design](design.md) for
current approaches and undecided interfaces. Follow [AGENTS.md](../AGENTS.md) when changing
this repository. Working plans, progress and private development rationale belong to
the configured project workspace; historical blueprints are retired sources.
`experiments/` remains local and Git-ignored.
Tracked docs, examples and tests hold the usage contracts and verification needed by a clean
checkout. Keep exploratory scripts, raw benchmark reports and temporary experiments locally;
promote required regression inputs into `tests/fixtures/` and maintained examples into `examples/`.

The former `rytho-ai/tactus-daw` implementation is historical context; its old public
URL returned 404 on 2026-12-04. Use this repository's maintained bridge source and tests
for current mechanisms. This repository is the active Tactus product, formerly `tactus-code`.

## Installation choices

The README installs from public `main` without `--editable`. For a tagged release,
replace `@main` with the release tag (for example, `@v0.2.0`).
In a development checkout, `uv run` uses the current source;
`uv tool install --python 3.12 --editable .` deliberately
follows later edits. Keep development and release checkouts separate so the global CLI
does not silently move with unfinished work. For a portable work with a pinned Git
installation, follow
[Install and select a work](../skills/references/project-commands.md#install-and-select-a-work).
Use `uv tool install --force` when intentionally replacing an existing CLI installation.

## Release channel

Public `main` is the active development and release source. Develop a bounded feature
on a branch from current `main`, open a public PR with its tests and usage contract,
and merge after applicable checks pass. Release tags and announcements can happen
later; ordinary development does not require a second repository or paired branch.

The required `verify` check covers installation, lint, focused runtime/plugin tests,
CLI startup, optional CPU-model dependency imports and package build. Four cold native
jobs cover Linux, Windows, Apple Silicon and Intel macOS; source-build prerequisites
are part of acceptance. These are minimum integration gates. Include relevant full
checks and actual model/DAW/plugin-host evidence when a feature's claims require them.
A green check alone does not establish musical or recognition quality. Tag the reviewed
public commit with the package version only when intentionally releasing it.

## Building distributions

```bash
uv build
```

The source distribution has an explicit allowlist in `pyproject.toml`: runtime source,
tests, maintained examples, usage/design docs, shared skills, plugin manifests and adopted
brand assets. Local blueprints, experiments, dogfood, probes and worktrees stay outside it.
Nested example environments, input audio, run outputs and delivery directories are excluded
explicitly, independently of Git tracking. Keep selected audio and experiment evidence in
their local stores; package rebuilds do not need them.

When changing the package boundary, inspect the resulting archive and build a wheel from
the unpacked source distribution. A wheel-only build does not verify the source archive.

## Plugin verification

All three hosts use the same skills and references under `skills/`, with plugin manifests
at the repository root in `.claude-plugin/`, `.codex-plugin/` and `.antigravity-plugin/`:

```bash
uv run pytest tests/test_plugin.py tests/test_skill.py
claude plugin validate .claude-plugin/marketplace.json --strict
claude plugin validate .claude-plugin/plugin.json
agy plugin validate . --json
```

The Claude marketplace command validates the catalog. The plugin check reports that root
`CLAUDE.md` is not loaded as plugin context: that file imports repository development
instructions, while installed guidance is carried by `skills/`. This expected warning
means `--strict` is reserved for the marketplace check here.
The installed validator also reports separate plugin-directory submission diagnostics
for the missing product license and Claude listing icon. They do not fail the default
local-plugin validation profile; `--profile directory` is a different publication gate.
Do not infer directory publication readiness from this local check.

Antigravity likewise warns that repository `AGENTS.md` is not loaded as plugin rules.

For installation and updates, see the [plugin guide](../skills/README.md).

## Native hosted-plugin acceptance

Ordinary tests exercise the native builtin automation paths. For real VST3 bus/MIDI,
transport and latency fixtures, use an unmodified recursive checkout of the Pedalboard
revision pinned by `pyproject.toml`:

```bash
TACTUS_PEDALBOARD_SOURCE=/path/to/pinned/pedalboard uv run pytest -q tests/test_fx_native.py tests/test_fx_hosted.py
```

The fixture builds diagnostic plugins from that source. AU/AUv3 checks require macOS;
Linux VST3 acceptance does not establish their behavior. The Tactus helpers preserve
raw latency by default; fixed-delay compensation is explicit for instrument rendering.
