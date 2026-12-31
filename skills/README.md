# Tactus plugin

**Produce music with code. Built for agents.**

Arrange, render, analyze, and refine.

Use [tactus](tactus/SKILL.md) for ordinary music requests. It is the only skill
eligible for implicit selection. It covers Python authoring, [deep modules](tactus/references/deep-modules.md),
sound design, rendering, candidate adoption, delivery and navigation to specialist guides.

| Explicit skill | When to use it |
|---|---|
| [listen](listen/SKILL.md) | Audition filtered views, compare mixes and measure audio |
| [resources](resources/SKILL.md) | Choose curated sounds and sources, explore the catalog, and acquire verified inputs |
| [serve](serve/SKILL.md) | Expose controls and outputs to apps or agents and manage a local HTTP service |
| [daw](daw/SKILL.md) | Exchange projects or work in REAPER, Ableton Live or Bitwig Studio |

The four specialists remain directly invocable. Codex reads their
`agents/openai.yaml` policy. Claude Code and Antigravity read
`disable-model-invocation` in each specialist's frontmatter. Follow relative links
from the file that contains them. Install the whole plugin so sibling references travel together.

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

The native `.antigravity-plugin/plugin.json` loads the same five skills without
converting a Claude plugin.

Start a new session after installation. The skills are under the `tactus` plugin namespace
(for example, `/tactus:serve` in Claude Code). Existing `tactus-authoring` installations
should be removed after verifying the replacement, including any old skill symlinks; keep
user-authored copies until their changes have been migrated.
Installations from the earlier `tactus-local` marketplace (`tactus@tactus-local`) are replaced
by removing that marketplace, adding this one and installing `tactus@tactus`.

The Codex and Claude marketplaces point at the repository root. Host manifests live in `.claude-plugin/plugin.json`,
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
The three host manifests share the runtime's version (`0.3.0`); update all three when versioning a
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
[MCP setup](daw/references/reaper.md#connect-an-existing-conversation-through-mcp).

- [Runtime contract](references/runtime.md): materials, render, candidates, takes, receipts.
- [Project commands](references/project-commands.md): custom analysis/export, delivery with the map and environment selection.
- [Rendering on request](serve/references/serve.md): `tactus serve` for works that render while they play.
- [Packages and integration notes](references/packages.md): tool selection, layouts, timing and state.
- [Builtin DSP](tactus/references/dsp.md): available functions and behavior worth considering when adapting them.
- [Synthesis building blocks](tactus/references/synth.md): oscillators, seeded noise, envelopes, resonators, plucked strings and grains.
- [Devices](tactus/references/devices.md): sampler, multisample, pads and step sequencer to import or copy.
- [Ways of making music](tactus/references/techniques.md): techniques for recorded material and your own renders.
- [Accelerating DSP and synthesis code](tactus/references/acceleration.md): measurement steps and where Numba helps or loses.
- [Creative connections](tactus/references/connections.md): connect observations, time changes and processing.
- [Source regions and audio delivery](tactus/references/production.md): loop-body/tail boundaries and channel/master relationships.
- [Runnable examples](examples/README.md): synthetic, editable starting points; no sample downloads.
- [Join and loop checks](listen/references/joins.md): map-to-signal examples for measured switches and wraps.
- [Visual workflows](tactus/references/players.md): shared music-time guidance that routes to video, rendering-tool and playing-page references.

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

## Entry-point migration

Refresh the installed plugin and open a new session. Change explicit
`compose`, `dsp` and `version` requests to [tactus](tactus/SKILL.md).
Use [serve](serve/SKILL.md) for on-demand operations formerly under `interactive`,
and [players and visuals](tactus/references/players.md) for static delivery and sync.
Use [listen](listen/SKILL.md) for the former `measure` workflow. The CLI still
accepts `analyze`. The former `plugin` entry is now a standalone JUCE guide
in the source repository. Hosting built plugins and finding free instruments
remain covered by [resources](resources/SKILL.md).
