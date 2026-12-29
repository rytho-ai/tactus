---
name: resources
description: Find and verify samples, loops, free instruments and effects. Check license terms, audio and plugin behavior, then record provenance and pin inputs for Tactus.
disable-model-invocation: true
---

# Resources: Acquire & Verify Audio and VSTs

Turn a musical need into verified local audio or a tested VST bundle with explicit license and provenance records. Never trust HTTP 200, file extensions, or title tags alone.

For previously collected items, inspect `tactus library list` and `tactus library show ITEM`
before searching online. [Copy reusable inputs into the work](../tactus/references/deep-modules.md#keep-a-reusable-copy)
so it can run independently of a personal collection. Use the catalogs below as
starting points and recheck current terms for the chosen item.

## 1. Acquire & verify audio samples/loops

1. **Source & license check:** Start from [audio sources](references/audio-sources.md), then check the official item page for actual license terms (CC0, CC-BY, commercial/modification limits). For login/email/credit-gated sites, hand the exact official URL and license terms to the human to download rather than signing in on their behalf.
2. **Decode and hash locally:** Decode the entire file with SoundFile or FFmpeg, inspect the actual sample rate/channel count/duration and reject HTML or error responses. Hash the bytes with SHA-256 and retain the checks with provenance. A successful download or plausible extension is insufficient.
3. **Verify musical content:** Before building on a sample, confirm its actual pitch/root or tempo with [listen](../listen/SKILL.md) (a file titled `"A5"` may be a chord, not a single note; check CLAP similarity against the requested sound).
4. **Save provenance beside the material (`provenance.json`):**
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

## 2. Acquire & verify VST instruments/effects

1. **Choose & download:** Consult [VST sources](references/vst-sources.md) for reviewed free builds matching OS, CPU architecture, and format (VST3/AU). Keep full free editions distinct from trials; retain version, URL, SHA-256, license, and required factory data.
2. **Test in an isolated Tactus run:** Declare the bundle with `tool()` and verify actual audio output (compare MIDI note vs no-note control for instruments; wet vs dry for effects) — parameter enumeration alone does not prove it makes sound:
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
3. **Report scope honestly:** Label OS, architecture, format, and checks actually run (a Linux VST3 pass does not certify macOS AU). Keep audio and VST catalogs maintained separately in `references/audio-sources.md` and `references/vst-sources.md`.
