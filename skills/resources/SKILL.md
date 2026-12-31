---
name: resources
description: Choose curated instruments and sources, explore the wider catalog, find local or online samples and plugins, and verify and pin Tactus inputs. Includes Splice files and optional Splice MCP.
disable-model-invocation: true
---

# Choose and verify sounds for Tactus

Honor a named source, sound, budget or local-only request. Inspect the work and
the user's existing files first. For personal items, use `tactus library list`
and `tactus library show ITEM`. [Keep a reusable copy](../tactus/references/deep-modules.md#keep-a-reusable-copy)
where permitted, or pin the selected material privately.

## Choose a route

For an open-ended recommendation, start with **Curated**. Open only the
relevant **Catalog** section if the picks do not fit, the user wants more
options, or you need the exact build or license evidence.

| Need | Read |
|---|---|
| A particular musical role | [Curated instruments and voicings](references/curated/instruments.md) |
| Where to look for sounds | [Curated sources](references/curated/sources.md) |
| More choices or technical evidence | [Audio and sample packs](references/catalog/audio-sources.md) · [VST instruments](references/catalog/vst-sources.md#instruments) · [effects](references/catalog/vst-sources.md#effects) |
| An original file | [Splice local files and optional MCP](references/acquisition/splice.md) · [other tools and publisher downloads](references/acquisition/external-tools.md) |

For effects and sample packs, the catalog currently offers candidates only.
A source recommendation never endorses every asset on that platform.
For a recommendation alone, explain the musical fit and limits. Stop before
acquiring anything unless the task calls for it.

## Audio files

1. **Check the item.** Confirm price, access and license for the actual use
   (music, modification, attribution, redistribution). Follow the acquisition
   guide for the chosen source. Distinguish a preview from an original.
2. **Decode and hash locally.** Decode the entire file with SoundFile or FFmpeg.
   Check the sample rate, channels and duration. Reject HTML, error responses
   and incomplete audio. Record the SHA-256 of the original file.
3. **Check musical fit.** Use [listen](../listen/SKILL.md) to audition the
   shortlist in context and verify pitch or tempo when relevant. Report
   untested qualities if you cannot hear the result.
4. **Save provenance** beside the material in `provenance.json`. Use public,
   stable URLs only. Omit a private or expiring download URL and record an
   asset ID when available. Example:
   ```json
   {
     "title": "Dry Jazz Kick 01",
     "creator": "Author Name",
     "source_page": "https://example.org/item/123",
     "download_url": "https://example.org/files/kick01.wav",
     "retrieved_date": "2026-11-27",
     "license": "CC0-1.0",
     "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
     "file": "kick01.wav",
     "sha256": "<hex>",
     "checks": {"decoded": true, "sample_rate": 48000, "channels": 1, "duration_s": 0.42}
   }
   ```
5. **Pin into the Tactus work:**
   ```bash
   tactus material add path/to/kick01.wav
   # returns sha256:<hex> — keep this ref in song.py and load via tactus.sources.load_audio(ref, sample_rate=48000)
   ```
   See [Inputs](../references/runtime.md#inputs) for file vs folder (`tree:sha256:...`) refs.

## VST instruments and effects

1. **Choose a build.** Check the [VST catalog](references/catalog/vst-sources.md)
   for the matching OS, architecture and format. Distinguish free editions
   from trials. Retain version, official URL, SHA-256, license and factory data.
2. **Test in an isolated Tactus run.** Declare the bundle with `tool()` and
   verify the audio output. Compare a MIDI note against a no-note control for
   instruments, or wet against dry for effects. For example:
   ```python
   from mido import Message
   from pedalboard import load_plugin
   from tactus import plugin
   from tactus.runtime import tool

   inst = load_plugin(str(tool("/absolute/path/to/Synth.vst3")))
   print(plugin.format_table(plugin.describe(inst)))
   messages = [Message("note_on", note=60, velocity=100, time=0.0),
               Message("note_off", note=60, velocity=0, time=1.0)]
   audio = plugin.render_instrument(inst, messages, duration=2.0, sample_rate=48_000)
   ```
   Message times are absolute seconds; this API takes MIDI messages, not sampler
   `(start_s, pitch, duration_s, velocity)` note tuples.
   See [Plugin helpers](../references/runtime.md#helpers-from-tactus-import-plugin).
3. **Report the tested scope.** Give the OS, architecture, format and checks
   actually run. A Linux VST3 pass does not certify macOS AU.

## Maintaining the lists

Keep discovery leads, checks, failures and terms in the catalog. Promote an
exact sound to Curated only after hands-on use, listening in context and an
explicit maintainer endorsement. Explain what it adds, which setting was heard
and when to avoid it. For a source, require maintainer approval
based on actual use and explain which searches it handles well.
Keep provider instructions in acquisition guides and link to the evidence.
Record unresolved rights or compatibility even for a favorite. A review,
download or successful render alone cannot promote an entry.
