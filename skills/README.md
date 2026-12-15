# Tactus plugin

**Produce music with code. Built for agents.**

Arrange, render, analyze, and refine.

Six composable skills for making music and its sound tools. Music works use the
separately installed Tactus Python runtime; native plugin projects build independently.

| Skill | Responsibility |
|---|---|
| [compose](compose/SKILL.md) | Develop, organize, version, and revise Python/Numba works with default multi-part layout (`score`/`voices`/`mix`/`song`), `@stage` reuse, custom DSP, Git baseline/adoption, and A/B auditioning. |
| [listen](listen/SKILL.md) | Audition filtered audio views, measure objective audio metrics (LUFS, true peak, spectrum, pitch, rhythm, offline loop/seam checks) and evaluate sounds semantically with audio-text models (CLAP, CLAP2, AudioSet, localization). |
| [daw](daw/SKILL.md) | Connect Tactus with REAPER, Ableton Live, and Bitwig Studio: bidirectional `.dawproject` I/O, full-project `handoff`, live API `push`, `adopt` auto-overrides, and scoped native host edits. |
| [interactive](interactive/SKILL.md) | Drive players, on-demand `tactus serve`, browser UIs, synced video/visuals (`export curves`), subtitles (`export srt`), and runtime loop/switch continuity from a work's time map. |
| [plugin](plugin/SKILL.md) | Author standalone native JUCE/C++ instruments and effects (VST3/AU/Standalone), build with CMake, validate with `pluginval`, and adopt pinned builds via `tool()`. |
| [resources](resources/SKILL.md) | Acquire external audio samples/loops and reviewed free VSTs with license checks, full decode verification, provenance records, and `tactus material add`. |

Compose owns song authoring, custom Python/Numba DSP, and Git versioning; listen owns offline audio views, signal measurement and semantic models; daw bridges REAPER/Live/Bitwig and `.dawproject`; interactive connects time maps to players and visuals; plugin builds native C++ plugins; resources acquires and verifies external audio and VSTs. All six are independently usable. Builtin functions,
Pedalboard and local Python
are ordinary options. The skills
provide working methods and adaptable examples; musical form and aesthetics remain yours.

## Install from a checkout

From a clean Tactus checkout root, with Codex:

```bash
codex plugin marketplace add .
codex plugin add tactus@tactus
```

With Claude Code:

```bash
claude plugin marketplace add "$PWD"
claude plugin install tactus@tactus
```

With Antigravity CLI (agy):

```bash
agy plugin install "$PWD"
```

The native `.antigravity-plugin/plugin.json` loads the same six skills without
converting a Claude plugin.

Start a new session after installation. The skills are under the `tactus` plugin namespace
(for example, `/tactus:compose` in Claude Code). Existing `tactus-authoring` installations
should be removed after verifying the replacement, including any old skill symlinks; keep
user-authored copies until their changes have been migrated.
Installations from the earlier `tactus-local` marketplace (`tactus@tactus-local`) are replaced
by removing that marketplace, adding this one and installing `tactus@tactus`.

The Codex and Claude marketplaces point at the repository root, following the single-product layout used
by Rytho and My-wiki. Host manifests live in `.claude-plugin/plugin.json`,
`.codex-plugin/plugin.json` and `.antigravity-plugin/plugin.json`; the shared skill content lives in `skills/`.
Keep these platform entry points at their current locations:

| Path | Responsibility |
|---|---|
| `.claude-plugin/plugin.json` | Claude plugin metadata |
| `.claude-plugin/marketplace.json` | Claude marketplace catalog, targeting `.` |
| `.codex-plugin/plugin.json` | Codex plugin metadata and the shared `./skills/` path |
| `.antigravity-plugin/plugin.json` | Antigravity plugin metadata; root `skills/` is discovered |
| `.agents/plugins/marketplace.json` | Codex marketplace catalog, targeting `.` |

The shared content has one owner. Start at a skill's `SKILL.md` and follow the
link for the job. References hold the details, scripts execute repeatable steps,
assets are files to copy into a work or delivery, and examples are editable work
or verification code.

```text
skills/
  <skill>/SKILL.md
  <skill>/references/    # task-specific detail
  <skill>/scripts/       # executable helpers where useful
  <skill>/assets/        # templates and inputs where useful
  references/           # shared runtime and integration contracts
  examples/             # shared runnable examples
```

References and small synthetic examples stay with the skills, so their relative links
work in installed copies. Installing the plugin does not install the Python runtime.
This follows the [Codex local marketplace format](https://developers.openai.com/plugins/build/plugins).
The three host manifests share the runtime's version (`0.2.0`); update all three when versioning a
release, including the Claude marketplace entry. `pyproject.toml` owns the package name,
version and description; `tests/test_plugin.py` checks their consistency across manifests
and catalogs, marketplace names and root source paths, shared skills and installed-copy
references. Run `uv run pytest tests/test_plugin.py` after editing any of these entry points.
Install plugin and runtime from the same revision where possible. A work's own lock
can still pin another version: `tactus doctor`, installed signatures and `--help` are the
authority for what that work can execute. Reinstall/update a plugin after changing its source,
then start a new session to load it; cached installations are not editable source directories.

## Install from a development checkout

Local plugin installers can copy the source tree, including Git-ignored work files.
Installing from a checkout containing pools or dogfood runs can copy large audio files
or fail on their permissions. Use a separate clean checkout, or export the committed
revision into a persistent plugin source directory:

```bash
# From the development checkout; commit the plugin changes you want to install first.
plugin_source="$(mktemp -d "$HOME/tactus-plugin-source.XXXXXX")"
git archive HEAD | tar -x -C "$plugin_source"
cd "$plugin_source"
```

Then run your host's installation commands above. Keep this directory while it
is registered as a local marketplace. The snapshot contains committed tracked files;
uncommitted changes and ignored audio pools are excluded. To adopt a newer revision,
export a new snapshot, replace the registered marketplace source using the host's
marketplace commands, then update/reinstall the plugin.

## Runtime and references

Install/select the runtime using [Creating a work](references/runtime.md#creating-a-work).
The plugin supplies guidance and work-local tools. Install the runtime with its
MCP extra separately, then run `tactus connect --host codex`,
`tactus connect --host claude` or `tactus connect --host agy` for the hosts you use.
Add `--check` for read-only inspection. These register one common server exposing
REAPER, Live and Bitwig; enable the bridge in each DAW separately. See
[MCP setup](references/reaper.md#connect-an-existing-conversation-through-mcp).

- [Runtime contract](references/runtime.md): materials, render, candidates, takes, receipts.
- [Project commands](references/project-commands.md): custom analysis/export, delivery with the map and environment selection.
- [Rendering on request](references/serve.md): `tactus serve` for works that render while they play.
- [Packages and integration notes](references/packages.md): tool selection, layouts, timing and state.
- [Native plugin authoring](references/plugin-authoring.md): official JUCE API lookup, minimal CMake starter, parameter/state compatibility, validation and fixed-release hosting.
- [Plugin design](references/plugin-design.md): audible tasks, visual identity, control behavior, accessibility and task-based iteration.
- [JUCE editors](references/plugin-ui.md): native/WebView choices, parameter-authoritative controls, optional gain/editor example and actual-host verification.
- [Builtin DSP](references/dsp.md): available functions and behavior worth considering when adapting them.
- [Synthesis building blocks](references/synth.md): oscillators, seeded noise, envelopes, resonators, plucked strings and grains.
- [Devices](references/devices.md): sampler, multisample, pads and step sequencer to import or copy.
- [Ways of making music](references/techniques.md): techniques for recorded material and your own renders.
- [Accelerating DSP and synthesis code](references/acceleration.md): measurement steps and where Numba helps or loses.
- [Creative connections](references/connections.md): connect observations, time changes and processing.
- [Source regions and audio delivery](references/production.md): loop-body/tail boundaries and channel/master relationships.
- [Runnable examples](examples/README.md): synthetic, editable starting points; no sample downloads.
- [Join and loop checks](listen/references/joins.md): map-to-signal examples for measured switches and wraps.
- [Visual workflows](interactive/SKILL.md): shared music-time guidance that routes to video, rendering-tool and playing-page references.

To verify the package in its repository, run `uv run pytest tests/test_skill.py tests/test_plugin.py`
and `claude plugin validate .claude-plugin/marketplace.json --strict` for the marketplace. Validate the plugin itself
with `claude plugin validate .claude-plugin/plugin.json`. Its warning about root `CLAUDE.md`
is expected: repository development instructions are separate from the installed skills.
Current validators also display separate directory-submission diagnostics (missing license
and Claude listing icon). Default local validation can pass with those diagnostics;
`--profile directory` adds a publication gate that this guide does not claim to pass.
Run `agy plugin validate . --json` for the Antigravity entry; its warning that
repository `AGENTS.md` is not loaded is expected.
Plugin loading and example execution
verify availability and technical behavior; they do not prove an increase in creativity.

The native starter test opts in with a pinned JUCE checkout and requires CMake and a
C++ toolchain. It compiles a copied starter and checks actual mono/stereo transparency:

```bash
TACTUS_JUCE_SOURCE=/path/to/JUCE uv run pytest tests/test_plugin_authoring.py
```

## Entry-point migration

The former `dsp` and `version` skills are covered by `compose` and its signal,
acceleration and candidate references. `measure` is now `listen`; `visual` is covered
by `interactive`. Update explicit slash-command invocations after refreshing the
plugin. Runtime `tactus.analysis` imports and the `analyze` CLI alias remain available.
