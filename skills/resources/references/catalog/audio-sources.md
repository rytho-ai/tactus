# Audio catalog

This inventory includes leads, checked downloads and exclusions. See
[curated instruments](../curated/instruments.md) for specific sounds chosen by ear
and [curated sources](../curated/sources.md) for recommended platforms.

Use this when selecting audio to acquire. The creator-pack and recording tables record
a baseline of **23 sources** with
specific zero-payment downloads checked on **2026-10-15**, without accounts, email
submission or paid trials. Every audio file in the listed downloaded packs, and each
listed individual file, passed full decoding; the scope is **6,142 audio-file entries**,
including **4,358 single-cycle synthesis waveforms**. One bundled demo was also decoded
but is not counted as usable sample material. These are file entries, not a claim of
unique sounds or thousands of ready-made music loops (AKWF includes four duplicate pairs).
Recheck
the selected item's current page and license. This is technical verification, not a
listening evaluation or a guarantee about other files on the same service. Sources that
failed or did not deliver original audio are separated below.

For Splice-like browsing by BPM, key and instrument, see
[searchable loop libraries](#searchable-loop-libraries-download-and-use-status).
For API-based sound-effect discovery, see [Openverse](#openverse-audio-search-api).
For CC0 direct electric guitar notes and string releases, see [Emilyguitar](#karoryfer-emilyguitar).
For a recorded piano with real dynamic layers and explicitly limited playback evidence,
see [Salamander Grand Piano](#salamander-grand-piano).
For CC0 multisampled piano and acoustic guitars with machine-readable manifests, see
[Meta Open Sound](#meta-open-sound-multisampled-instruments). For complete CC0 tracks
with tested anonymous downloads, see [direct-download music](#direct-download-cc0-music).
For free sources requiring human login, email checkout or API enrollment, see
[human-download sources](#free-sources-with-account-email-or-api-access), including
[verified email checkout packs](#free-sample-packs-with-email-checkout).
[Unresolved free access](#unresolved-free-access) is separate.
Later-dated additions are outside the baseline totals above.

## Sampled instruments

These additional sources are outside the baseline counts. Check each supplied
license for the planned use, including any distribution of raw samples.
The listening selections do not establish that a given sampler is installed
or that its native format loads directly in Tactus.

### Felt and Fog

Choose [Felt & Fog Free Edition by Renger Koning](https://www.decentsamples.com/product/felt-and-fog-by-renger-koning/?variant=trial)
for Decent Sampler. Select the Hoffmann Felted layer in the free edition.
Keep the preset and associated samples together. Check the download conditions
and included terms separately from those for the full collection.

### Black and Green

[Karoryfer Black & Green](https://github.com/sfzinstruments/karoryfer.black-and-green-guitars)
contains two electric guitars. Keep the instrument's relative sample paths
and license file. Use the Green program for the Gretsch Anniversary. Follow
the project's installation notes for the intended SFZ player.

### FluidR3 GM

Locate the FluidR3 GM SoundFont, available for example in Debian's
[fluid-soundfont-gm](https://packages.debian.org/stable/fluid-soundfont-gm).
Record the exact SF2 file, its terms and the player used. In the melodic GM
bank, select program 11 for Vibraphone or 10 for Music Box (zero-based).
A one-based display shows 12 and 11 respectively.

## Creator libraries and sample packs

| Source / creator | What to retrieve | Rights and access | Verified scope |
|---|---|---|---|
| [VCSL — Sam Gossner and contributors](https://github.com/sgossner/VCSL) | Original WAVs in instrument folders; open file → Raw/download | [CC0 at the tested revision](https://github.com/sgossner/VCSL/blob/c1ea7bcc3c7309650ab0da9d15c9cd1fbc4a4c7e/LICENSE) | Kalimba `MBira3_pluck_Main_B4_k23_50_100_rr2.wav`, 318,232 bytes; full decode, 48 kHz stereo, 1.105 s |
| [VSCO 2 CE — Versilian / Sam Gossner](https://github.com/sgossner/VSCO-2-CE) | Individual orchestral WAVs; preserve folder layout for a whole instrument | [CC0](https://github.com/sgossner/VSCO-2-CE/blob/440300901dfe9275fd84e0b7763af1f8443ae62e/LICENSE); also preserve [Readme.txt](https://github.com/sgossner/VSCO-2-CE/blob/440300901dfe9275fd84e0b7763af1f8443ae62e/Readme.txt), which requests credit and no direct resale of unchanged samples (author requests, not CC0 conditions) | `VlnEns_Pizz_D5_v1_rr2.wav`, 77,634 bytes, 0.440 s; independent skill trial also fetched `LLVln_ArcoVib_A4_f.wav`, 2,488,526 bytes, 14.107 s. Both fully decoded, 44.1 kHz stereo |
| [Salamander — Alexander Holm](https://github.com/sfzinstruments/SalamanderGrandPiano) | `Samples/` FLACs, or whole SFZ instrument | [CC BY 3.0 at the tested revision](https://github.com/sfzinstruments/SalamanderGrandPiano/blob/3382bf9496bba2486f5ab0de55a264d1dfc38404/LICENSE); retain attribution | Original `A4v1.flac` decode check plus a [55-recording follow-up](#salamander-grand-piano). Partial playback verified; both work-local audition treatments rejected for plasticky timbre. Not a sound-quality endorsement |
| [FreePats Upright Piano KW small](https://freepats.zenvoid.org/Piano/acoustic-grand-piano.html) | Select KW **SFZ + FLAC** small package on page | CC0 stated for this instrument on source page | 3,092,715-byte 7z; integrity and all **26 FLACs** pass full decode; all SFZ sample references resolve. WAV edition uses a compression combination some extractors cannot handle |
| [AVL Drumkits — Glen MacArthur](https://www.bandshed.net/avldrumkits/) | Blonde Bop **SFZ** ZIP containing WAVs, rather than a plugin binary | Page states CC BY-SA 3.0 with an author exception for music-use attribution; preserve the actual terms for redistribution | 18,894,875-byte ZIP, all CRCs and **135 WAVs** pass full decode; all SFZ sample references resolve. Instrument host playback not tested |
| [SampleRadar 808 weight](https://www.musicradar.com/music-tech/samples/sampleradar-105-free-808-weight-samples) | Pack pages link to downloadable ZIPs; [808 weight ZIP](https://cdn.mos.musicradar.com/audio/samples/musicradar-808-weight-samples.zip) | Pack page permits music use without credit; no redistribution as samples | 60,144,839-byte ZIP, all CRCs and **105 audio files** pass full decode; AppleDouble metadata excluded from the audio count |
| [Karoryfer Shinyguitar](https://shop.karoryfer.com/pages/free-shinyguitar) | Original guitar WAVs in [sample repository](https://github.com/sfzinstruments/karoryfer.shinyguitar/tree/57243cca85277dbcc120ce17c6178032f93c80f3) | [Author's free-sample terms](https://shop.karoryfer.com/pages/free-samples) place Shinyguitar under CC0; do not extend this to the explicitly excepted Marie Ork | `Samples/acoustic/a2_vl1_rr1_1.wav`, 930,284 bytes, full decode; only this WAV tested, not the other 845 samples |
| [Dim Cabasa — kinwie / Dimas Syah](https://github.com/sfzinstruments/kinwie.dim-cabasa/tree/016457e51a3e6558ab49676789260b54ff52ff1b) | Download the fixed-revision repository ZIP; use its FLAC recordings | [CC BY 4.0](https://github.com/sfzinstruments/kinwie.dim-cabasa/blob/016457e51a3e6558ab49676789260b54ff52ff1b/LICENSE); preserve credits, license and change notice | 10,825,373-byte ZIP; all CRCs and **250 FLACs** pass full decode |
| [Greg Sullivan E-Pianos](https://www.sullivang.net/conversions) | Author links to [CP80, Pianet T and Wurlitzer sample repository](https://github.com/sfzinstruments/GregSullivan.E-Pianos/tree/8c3e581acda3594b553948ff0222d4f84a698376); retrieve FLACs in ZIP | [CC BY 3.0](https://github.com/sfzinstruments/GregSullivan.E-Pianos/blob/8c3e581acda3594b553948ff0222d4f84a698376/LICENSE); preserve Greg Sullivan's credit and kinwie's conversion provenance | 19,263,422-byte ZIP; all CRCs and **172 FLACs** pass full decode |
| [Ethan Winer original samples](https://ethanwiner.com/ewsf2.html) | [SFZ/FLAC conversion](https://github.com/sfzinstruments/EthanWiner.Soundfonts/tree/173e3f897a922dc9fb9b96ae743f82c9d5ad1e19) exposes individual recordings | Author's custom permission allows royalty-free commercial use of his samples without attribution; **not CC0**. Separate SFZ mapping redistribution permission is not established | 15,201,317-byte ZIP; all CRCs and **141 FLACs** pass full decode |
| [TriSamples 808 Trapstep Vol 1](https://trisamples.com/808-trapstep-pack-vol-1/) | Official [ZIP](https://trisamples.com/EDC/Free/TriSamples_-_808_Trapstep_Pack_Vol_1.zip): 808 bass, drums, chants and FX | Page and bundled README allow production use; no resale or distributing samples as one's own creation | 23,940,028-byte ZIP; all CRCs and **103 samples plus 1 demo WAV** pass full decode. Demo excluded from usable-material count; AppleDouble excluded |
| [Codec_Spurt / Rekkerd C_S_02](https://rekkerd.org/free-samples-rekkerd-loops-c_s_02/) | Official [RAR](https://rekkerd.org/samples/REKKERD_Loops-%20C_S_02.rar), chiefly beat loops plus melodic loops | Page and bundled info permit commercial/noncommercial productions; no resale or inclusion in sample libraries | 74,906,088-byte RAR; every file's CRC passes; all **57 WAVs** fully decoded, 24-bit/44.1 kHz stereo |
| [Adventure Kid — Kristoffer Ekstrand, AKWF](https://www.adventurekid.se/akrt/waveforms/adventure-kid-waveforms/) | Official [AKWF.zip](https://www.adventurekid.se/AKRTfiles/AKWF/AKWF.zip); oscillator/sampler inputs | CC0 on author's page and [repository license](https://github.com/KristofferKarlAxelEkstrand/AKWF-FREE/blob/main/LICENSE.md) | 6,007,440-byte ZIP; all CRCs and **4,358 WAVs** fully decoded. Each is a 600-sample single cycle, not a complete musical loop |
| [ClipCraft free drum kit](https://clipcraft.ai/downloads/free-drum-kit) | Official [complete ZIP](https://clipcraft.ai/downloads/packs/clipcraft-free-drum-kit.zip) | [Download terms](https://clipcraft.ai/downloads) and bundled README allow commercial music/video use without attribution; no resale or repackaging the samples | 10,314,321-byte ZIP; all CRCs and **17 WAVs + 124 MP3s** fully decoded. The MP3s are original supplied deliverables, not lossless recordings |

For the newly listed SFZ/FLAC libraries, the checks cover audio and archive integrity;
SFZ reference resolution and instrument-host playback were not tested.

### Salamander Grand Piano

[Salamander Grand Piano v3](https://github.com/sfzinstruments/SalamanderGrandPiano/tree/3382bf9496bba2486f5ab0de55a264d1dfc38404),
recorded by Alexander Holm and remapped by kinwie, is a Yamaha C5 sampled in minor
thirds with 16 recorded velocity layers. Individual original FLACs are available
without an account, payment or credits. The pinned revision is
`3382bf9496bba2486f5ab0de55a264d1dfc38404`.

The [CC BY 3.0 license](https://github.com/sfzinstruments/SalamanderGrandPiano/blob/3382bf9496bba2486f5ab0de55a264d1dfc38404/LICENSE)
allows reuse and adaptation with attribution; preserve the author's credit,
license link and an indication of changes. Credit the remapping when using that
patch. Recording reuse does not grant rights to an unrelated composition.

**Acquisition.** Retrieve individual files under `Samples/` at the pinned revision,
for example [A4v7.flac](https://raw.githubusercontent.com/sfzinstruments/SalamanderGrandPiano/3382bf9496bba2486f5ab0de55a264d1dfc38404/Samples/A4v7.flac).
Names combine the sampled root and recorded layer (`v1`–`v16`); URL-encode sharp
signs as `%23`, as in `F%234v7.flac`. Import selected files with
`tactus material add FILE`. For the complete instrument, preserve its SFZ files,
includes and relative sample layout, and check the upstream compatibility notes:
the remapping uses SFZ v2 and ARIA extensions. This catalog does not establish
playback compatibility in another sampler.

**Verified subset, 2026-11-21.** The [portable sample manifest](manifests/salamander-grand-piano-20261121.json)
records 55 files: roots F#4, A4, C5, D#5 and F#5, each at layers 5–15;
76,410,142 source bytes, 24-bit / 48 kHz stereo FLAC. Every selected recording
passed full SoundFile decoding, finite/nonempty checks, source hash/size/frame
checks and a fundamental inspection. The manifest retains original download URLs,
content refs, measured roots and decoder versions. Those refs identify content
already in a machine's pool; restore missing bytes from the pinned URLs and
verify their hashes before importing them elsewhere. The full library and the
complete SFZ/ARIA patch were not tested.

**Playback and listening limits.** A work-local sampler rendered the same four-bar
phrase with actual recorded dynamic-layer selection, both natural and warmer
treatments, against identical backing with matched playback loudness. Tests
verified distinct soft/hard source recordings, attack-level differences and
clean damping. Both treatments were rejected in listening tests for a plasticky sound. This is
negative listening evidence for those renditions, not a quality recommendation.
The raw recordings, sampler, articulation and processing have not been isolated
to establish the cause. Keep the acquisition evidence separate from that verdict.

### Karoryfer Emilyguitar

[Emilyguitar by D. Smolken / Karoryfer Samples](https://github.com/sfzinstruments/karoryfer.emilyguitar/tree/b4920dc662fd9cad6dcaccdeecffdd91c8725d8c)
is a directly recorded Epiphone electric guitar under [CC0 1.0](https://github.com/sfzinstruments/karoryfer.emilyguitar/blob/b4920dc662fd9cad6dcaccdeecffdd91c8725d8c/LICENSE).
Get the pinned Git revision without an account or payment. Keep the relative paths if
using the included SFZ mappings. For a work-local sampler, `notes/` contains four
recorded dynamics and three alternate takes per sampled pitch. `release/` contains
four string-mute takes per pitch. Select the nearest sampled pitch, vary the take on
repeated strikes, and trigger the release recording at note-off. The direct signal
can be shaped with an amp or used clean.

Checked on **2026-11-18**. All **323** source WAVs fully decoded as 24-bit / 44.1 kHz mono
(216 notes, 72 releases, 35 noises). The note and release recordings were rendered
through a work-local Tactus sampler for clean accompaniment, lead and overdriven
rhythm guitar. SFZ host playback was not tested.

To reproduce the material used in that render, copy `notes/`, `release/`, `LICENSE`
and `readme.txt` into one folder at the pinned revision and run
`tactus material add PATH_TO_FOLDER`. The resulting tree ref is
`tree:sha256:8ab913bf140172cff8cfc1ac6d10c65984a85d2858a4cb9d6194f1a75da9cf1e`.

For a small, reproducible original-audio download, this [VSCO violin WAV](https://raw.githubusercontent.com/sgossner/VSCO-2-CE/440300901dfe9275fd84e0b7763af1f8443ae62e/Strings/Violin%20Section/Pizz/VlnEns_Pizz_D5_v1_rr2.wav)
is pinned to a repository revision. SHA-256:
`e9ac949d9d0e90cd98e00b6ace9e66ea42352920b6de744ae8ae1816cd0e20ee`.
Its [license at that revision](https://github.com/sgossner/VSCO-2-CE/blob/440300901dfe9275fd84e0b7763af1f8443ae62e/LICENSE)
travels with the provenance. Prefer a sample suited to the music over repeatedly choosing
this small test file.

## Meta Open Sound: multisampled instruments

[Meta Open Sound](https://github.com/facebookincubator/Meta-open-sound), recorded by
Meta's Creative Audio team, was checked **2026-10-19** at revision
`e2ff154845994fe4135becc4d5b857c19f172784`. Its
[CC0 license](https://github.com/facebookincubator/Meta-open-sound/blob/e2ff154845994fe4135becc4d5b857c19f172784/LICENSE)
covers the sounds and metadata: commercial use, modification and redistribution are
allowed; attribution is not required. Tested downloads need no account or payment.

| Collection | Published scope | Verification scope |
|---|---|---|
| [Meta Piano](https://github.com/facebookincubator/Meta-open-sound/tree/e2ff154845994fe4135becc4d5b857c19f172784/systems/instruments/meta-piano) | 352 samples; 88-key upright, A0–C8, four velocity layers | `INSPiano_Vel01_A0_01.ogg`: 134,148 bytes, 48 kHz mono, 9.218 s; full SoundFile and strict FFmpeg decoding; official SHA-256 match. Full WAV pack not tested |
| [Meta Nylon Guitar](https://github.com/facebookincubator/Meta-open-sound/tree/e2ff154845994fe4135becc4d5b857c19f172784/systems/instruments/meta-nylon-guitar) | 348 samples; E2–B5, six string zones, fingerstyle plus light/firm pick layers | Version 1.0.0 WAV ZIP: 423,127,309 bytes; archive digest/CRCs and all 350 bundled checksums pass. All **348 WAVs** fully decoded by SoundFile and strict FFmpeg, finite samples, 24-bit / 48 kHz stereo. All 960 SFZ references resolve to these 348 WAVs. One OGG preview also fully decoded and checksum-verified |
| [Meta Steel Guitar](https://github.com/facebookincubator/Meta-open-sound/tree/e2ff154845994fe4135becc4d5b857c19f172784/systems/instruments/meta-steel-guitar) | 375 samples; E2–C6, six strings, three velocity layers | `INSGuitarSteel_StringA_Vel01_A2_01.ogg`: 138,966 bytes, 48 kHz mono, 16.807 s; full SoundFile and strict FFmpeg decoding; official SHA-256 match. Full WAV pack not tested |

The tested nylon WAV ZIP's SHA-256 is
`e7fa168b97a72ecc1257917f85cb524fe7c2e1f098dfdcaf8f5c0e29cabe768e`,
matching the official release asset digest. This verifies file integrity, not performance
in an SFZ sampler or the musical quality of the collection.

- **Discover:** read the pinned [catalog.json](https://github.com/facebookincubator/Meta-open-sound/blob/e2ff154845994fe4135becc4d5b857c19f172784/catalog.json),
  then the collection's `manifest.json` for actual filenames and its `README.md` for
  note/string mappings and playback guidance. Filenames differ between instruments;
  select from the manifest rather than guessing names.
- **Acquire:** repository `ogg/` files are lossy mono previews/lightweight playback
  assets. Production **24-bit / 48 kHz WAVs** are in the matching
  [GitHub Releases](https://github.com/facebookincubator/Meta-open-sound/releases),
  with an SFZ map. A sparse repository clone does **not** retrieve those WAVs. Select
  an exact asset name; some releases contain older, similarly named WAV ZIPs. For example:

  ```bash
  gh release download meta-nylon-guitar-v1.0.0 \
    --repo facebookincubator/Meta-open-sound \
    --pattern meta-open-sound-meta-nylon-guitar-wav.zip \
    --dir downloads/meta-open-sound
  ```

- **Verify and use:** compare the archive with its GitHub release asset digest, then
  check member checksums against the matching `SHA256SUMS` where provided, and fully
  decode the selected audio. Preserve the downloaded bundle's relative paths and its
  matching SFZ; the repository SFZ targets OGG, while a WAV map must target the WAVs.
  The SFZ/spec contains authored choices such as nylon-guitar keyswitches, string
  allocation and one-shot playback. It is an optional starting point, not a Tactus
  creative default. Use a suitable SFZ host or author sample playback in the work;
  this catalog does not add a native SFZ loader. Pin chosen files/folders through
  `tactus material add` and keep source revision, release, license and hashes alongside
  the work. Full instrument-host playback and listening quality are not verified here.

## Recordings and sound effects

| Source / item | Acquisition and conditions | Verified scope |
|---|---|---|
| [Incompetech — Kevin MacLeod, The Britons](https://incompetech.com/music/royalty-free/index.html?isrc=USUAN2600004) | Use the track's MP3 download; CC BY 4.0 attribution option is free; paid license is a separate option | Complete MP3, 12,271,315 bytes, 306.730 s; full decode and finite-sample check pass |
| [Kenney Interface Sounds](https://kenney.nl/assets/interface-sounds) | Download → Continue without donating → ZIP; CC0 | 834,536-byte ZIP; all CRCs and **100 OGG files** pass full decode |
| [OpenGameArt Retro 512](https://opengameart.org/content/512-sound-effects-8-bit-style) | Download the attached collection; this item's license is CC0, not a site-wide license | 20,582,855-byte ZIP; all CRCs and **512 audio files** pass full decode |
| [SoundBible Service Bell — Daniel Simion](https://soundbible.com/2218-Service-Bell-Help.html) | Page's WAV download; Attribution 3.0, preserve creator credit | 277,060-byte WAV fully decoded, 44.1 kHz stereo, 1.570 s |
| [Mixkit rain sound effects](https://mixkit.co/free-sound-effects/rain/) | Actual download button gives WAV; [SFX license](https://mixkit.co/license/modal/sfxFree/) allows audio end products, including commercial work; no raw/stock redistribution or rights-management registration. This is not the music license | Item `2393.wav`, 2,646,730 bytes, full decode, 44.1 kHz stereo, 15 s |
| [NPS rain](https://www.nps.gov/subjects/sound/sounds-rain.htm) | Download Original MP3; this [sound gallery](https://www.nps.gov/subjects/sound/gallery.htm) states public domain and requests credit | RainDEPO.mp3, 81,986 bytes, full decode, 44.1 kHz mono; ffprobe reports 4.971 s |
| [Citizen DJ Edison collection](https://citizen-dj.labs.loc.gov/loc-edison/use/) | Collection offers samples for new music; preserve the selected recording metadata and collection use statement | “Till the boys come home” official 6.711 s WAV sample, 1,288,556 bytes; full decode and finite-sample check pass. Complete sample, not complete song |
| [Mak Camera Sounds Pack](https://makvocc.itch.io/camera-sounds-pack) | Anonymous Download button; CC0, credit optional. Camera mechanisms, switches, UI and alerts | Live 31-file version: 886,918-byte ZIP; all CRCs and **31 MP3s** fully decoded. Older cached pages describe a 20-file version |
| [SFXMint acoustic drum kit kick 01](https://sfxmint.com/sounds/acoustic-drum-kit-kick-01) | Official [WAV download](https://sfxmint.com/dl/acoustic-drum-kit-kick-01.wav); [CC0](https://sfxmint.com/license), no account. **AI-generated** existing sound, not a recorded acoustic drum; paid generation is separate | 220,578-byte WAV fully decoded, finite samples, 44.1 kHz stereo, 1.25 s |
| [Voxel Worlds Sound Kit — Cole Foster](https://colefoster.itch.io/voxel-worlds-sound-kit) | Name-your-price (zero accepted), no account → ZIP; CC0, credit optional. Retro-synth creature, world, effect and UI one-shots; the page states they are **generated by code** without recordings, and its AI disclosure includes sounds | 2026-12-25: 9.1 MB ZIP, SHA-256 `a742d8b9fc4ab0e6783ab6dc1e340c5268a70eac517b588d930b038fb2b60571`; all **180 WAVs** (48 kHz mono 16-bit, 75.3 s total) and **180 OGG** copies fully decoded, none silent. Not auditioned |

## Direct-download CC0 music

Checked **2026-10-19** through the publisher's offered download links, with no account,
email submission, API key or payment. These are complete tracks, not streaming-preview
captures. Both items are CC0; that does not establish a site-wide OpenGameArt license.
The checks establish usable audio files, not listening quality or musical suitability.

| Source / creator | Acquisition and license | Verified scope |
|---|---|---|
| [5 Chiptunes (Action) — Juhani Junkala / SubspaceAudio](https://opengameart.org/content/5-chiptunes-action) | Page's [ZIP attachment](https://opengameart.org/sites/default/files/5%20Action%20Chiptunes%20By%20Juhani%20Junkala.zip); CC0 stated on the page and in bundled `INFO.txt` | 49,639,688-byte ZIP; CRCs and extraction paths pass. All **5 WAV tracks** fully decoded by SoundFile and strict FFmpeg without errors, finite samples, 16-bit / 44.1 kHz stereo; 11.294–81.896 s each |
| [Game Over (Collection) — Holizna](https://opengameart.org/content/game-over-collection) | Author's OpenGameArt page offers [game_over.zip](https://opengameart.org/sites/default/files/game_over.zip) directly and states CC0; this is a different collection from the FMA lo-fi album | 48,828,612-byte ZIP; CRCs and extraction paths pass. Use its **4 MP3 tracks**, all fully decoded by SoundFile and strict FFmpeg without errors, finite samples, 48 kHz stereo; 145.921–195.913 s each. These are the publisher's supplied complete MP3s. The ZIP also contains four OGG versions: all decode in SoundFile, but FFmpeg reports non-monotonic DTS on tracks 2–4; those three OGGs are not verified-clean recommendations |

Observed ZIP SHA-256 fingerprints (not publisher-supplied checksum confirmations):

- Juhani: `ea189990c0fb9a700187ccc740eda72400341a082305a163867467d96346460d`.
- Holizna: `c89299453d1b9164c4cd5d5650b0b7bf674ea6e69391e46635faf4a2e78df04b`.

FMA, Freesound and 99Sounds were also checked, but their offered original downloads
require login or receipt-email checkout. See their access and verification details below.

## Free sources with account, email or API access

Checked **2026-10-19**. These remain useful discovery candidates even when anonymous
download is unavailable. **Recommend that the human handles registration, login, email
submission and downloading.** Provide the official selected item, access steps, zero-price
scope and use conditions; ask for the resulting local ZIP/folder and bundled license.
Then validate files and import selected material through the normal resources workflow.
An API is optional; do not enroll for one merely to replace a human website download.

The table records official documentation and observed gates, **not acquired/decoded
audio**. No new accounts, newsletter submissions, API applications or trials were started
for these entries. The separately documented 99Sounds pack below is an actual acquisition.
The free scope and license documents were rechecked for every row; BandLab's rendered
pricing table was also inspected in an anonymous browser. These checks establish a
documented human-download route, not successful delivery after login or email submission.
Keep previews, free subsets and paid full packs distinct; none of these custom
royalty-free licenses should be relabeled CC0.

| Source / useful material | Human access path and free scope | Rights and verification limits |
|---|---|---|
| [Looperman loops](https://www.looperman.com/loops) — instrument, drum and melodic WAV loops | [FAQ](https://www.looperman.com/help/faq/loops): free account → log in → selected loop's Download button; rate limits apply | Loops may be incorporated into original music, including commercial releases, under [site terms](https://www.looperman.com/help/terms); no standalone redistribution or sample-pack reuse. Credit is encouraged, not required. Upload ownership is not guaranteed. **[Acapellas](https://www.looperman.com/help/faq/acapellas) have different conditions**, including artist permission for commercial use. Docs checked; no WAV acquired |
| [Freesound](https://freesound.org/) — field recordings, foley, one-shots and textures | Website account/login for original files; alternatively an API application/key, with OAuth2 for [original downloads](https://freesound.org/docs/api/resources_apiv2.html#download-sound-oauth2-required). Prefer human website download | [FAQ and licenses](https://freesound.org/help/faq/): per-item CC0, CC BY, CC BY-NC or legacy licenses; select CC0 or suitable CC BY for commercial music, not CC BY-NC. **[API service](https://freesound.org/docs/api/terms_of_use.html) is free only for noncommercial use**; commercial API use needs a separate agreement, independently of the sound's license. [DVBeats kick](https://freesound.org/people/DVBeats/sounds/347166/) is CC0, but its offered WAV redirected to login HTML; original not acquired. See [Openverse](#openverse-audio-search-api) for preview/original distinction |
| [Free Music Archive](https://freemusicarchive.org/) — complete tracks, not necessarily production loops | Human login → selected track's offered download. Tested endpoints for [HoliznaCC0, Public Domain Lofi](https://freemusicarchive.org/music/holiznacc0/public-domain-lofi) and [Kimiko Ishizaka, Open Goldberg](https://freemusicarchive.org/music/Kimiko_Ishizaka/The_Open_Goldberg_Variations/) redirected to login HTML | The first tested Holizna track and Goldberg `Aria` pages state CC0; [FMA FAQ](https://freemusicarchive.org/faq) confirms licenses differ, including NC/ND and download-only restrictions; they do not all permit commercial sampling. Check the selected track rather than treating the catalog as uniformly reusable. These are candidates for human acquisition, not verified post-login downloads. Do not substitute streaming URLs for the gated download |
| [Samplephonics — Hybrid Methods Freebie](https://www.samplephonics.com/products/free/dubstep/hybrid-methods-freebie) — bass/electronic loops and samples | [FAQ](https://www.samplephonics.com/faq): Join Free → account → free product → Download adds it to the account. The freebie is a subset; the full paid pack's file count does not describe it | Product/FAQ permit royalty-free use in music productions without sharing earnings. [Terms](https://www.samplephonics.com/terms-and-conditions) prohibit original-format redistribution/resale; retain the freebie's bundled license too. Docs checked; account delivery, formats and actual contents untested |
| [Cymatics Free Download Vault](https://cymatics.fm/pages/free-download-vault) — e.g. Dope Drums, BANG hip-hop kit and Eternity Lofi | Vault displays locked packs with Unlock for Free. Human completes the offered unlock/delivery flow; [FAQ](https://cymatics.fm/pages/contact) describes email/account delivery. Its [free-pack license form](https://cymatics.fm/pages/free-sample-packs-license-agreement) requests name, artist name and email | FAQ permits royalty-free use, prohibits redistribution/repackaging and releasing unchanged project-demo songs as one's own. Obtain and retain the pack license. Select audio packs, distinguishing MIDI/presets/plugins and free teaser subsets. Docs/forms checked only; not the paid Unlimited trial |
| [Black Octopus — Free 1GB of Black Octopus Samples](https://blackoctopus-sound.com/product/free-1gb-of-black-octopus-samples/) — drums, bass, instruments, vocals and FX | Listed $0 → cart/checkout → email download. Product explicitly includes newsletter enrollment, with unsubscribe available; [support](https://blackoctopus-sound.com/support/) documents guest checkout and email delivery | Single-user, nontransferable royalty-free music-production license; no other sample packs or raw-sample redistribution. Vocal credit/name conditions can be pack-specific. Publisher's size/content claims only; checkout and files untested |
| [Ghosthack — 100 Free Cinematic Sound Effects](https://www.ghosthack.de/free_sample_packs/100-free-cinematic-sound-effects) — drones, hits, whooshes and atmospheric loops | First name + email → emailed free download; form includes promotional newsletter consent. Human decides whether to enroll; [free catalog](https://www.ghosthack.de/free_sample_packs/) offers more packs | Free catalog permits royalty-free commercial use; [FAQ](https://www.ghosthack.de/faq/) confirms music releases, no required credit, and prohibits repacking, creating new samples from theirs, or distribution outside a music/media project. Do not bundle as plugin/library source samples. Product/form and license checked; email delivery and all audio untested |
| [W. A. Production — Free Orchestral & Cinematic Sounds](https://www.waproduction.com/sounds/view/free-orchestral-and-cinematic-sounds) — drones, impacts, risers and melodic loops | Listed $0 → human checkout; [FAQ](https://www.waproduction.com/pages/page/faq) describes email download or account Downloads | Product and FAQ permit commercial/noncommercial music use and monetization without credit; FAQ also confirms demo-pack use does not require buying the full pack. Retain pack license and distinguish audio from bundled MIDI. Docs checked; checkout and publisher's 45-sound/200 MB claim not independently verified. Exclude paid cart additions |
| [BandLab Sounds](https://www.bandlab.com/sounds/browse) — loops and one-shots | Free account → login → select sound → Download. **[Rendered pricing table](https://www.bandlab.com/membership-pricing) confirms Free: 20 samples/week**, Pro: 100, Max: 500; human can use Free without starting a paid trial | [Music-use terms](https://help.bandlab.com/hc/en-us/articles/48042569114137-Can-I-sell-the-music-I-make-on-BandLab) permit personal/commercial original compositions, prohibit standalone sample resale/redistribution. The free-samples marketing page promotes a trial and the current help article omits Free; use the actual plan comparison for the documented allowance. Browser/docs checked; post-login claim/download, eligible items, formats and full decoding untested. Beats have separate terms; this row covers Sounds |

### Free sample packs with email checkout

Checked **2026-10-19**. These are verified zero-price acquisitions with an email
requirement, separate from the anonymous sources above.

| Source / pack | Acquisition and access | Verified scope and use conditions |
|---|---|---|
| [99Sounds — 99 Drum Samples I](https://99sounds.org/drum-samples/) | Official page → [Gumroad product](https://99sounds.gumroad.com/l/99s013) → $0 guest checkout → receipt email → Get → Continue without adding the optional paid upsell → content-page Download. No Gumroad account or API key required; total paid $0 | **7,250,000-byte ZIP**, all CRCs and extraction paths pass. All **99 WAVs** fully decoded by SoundFile and strict FFmpeg without errors; positive duration and finite samples. Actual files: 44.1 kHz **mono**, 92 PCM_24 and 7 PCM_16, despite the page/bundled README's broader 24-bit/stereo description. Technical checks do not establish listening quality |

The observed ZIP SHA-256 is
`561a5a958ebb9e19b3e09f9709a0c73e77eed8da4be24491ad2628659e6999e3`;
this is a local fingerprint, not a publisher-supplied checksum confirmation.

[Website terms](https://99sounds.org/license/) allow royalty-free personal/commercial
creative projects without mandatory credit, but prohibit standalone sample redistribution
and noise/white-noise/sleep apps. The downloaded `README.pdf` additionally prohibits
using these samples as part of another sample library or virtual instrument. Retain
this narrower pack-specific condition: use the pack for music production, and do not
bundle it into a Tactus factory sample library or a newly authored instrument plugin.
This is **not CC0**. Keep the original README and provenance with the local files.
Obtain fresh download links through the legitimate checkout/content flow; do not put
private receipt links, signed file URLs or the buyer's email into the shared catalog.

## Unresolved free access

Checked **2026-10-19**. These candidates have unresolved free-download entitlements,
separate from documented zero-price sources. A free account or free audition does not
establish free licensed downloads. Recommend human confirmation of an ongoing free
allowance and download of the selected item with its license. Paid-only access and
time-limited trials do not qualify as free sources. The remaining BGM candidate was not
acquired or decoded in this check.

| Source | Access and suitable scope | Conditions / unresolved points |
|---|---|---|
| [HyperFrames / HeyGen BGM route](https://github.com/heygen-com/hyperframes/blob/cea0bad7931122bd93680006978c0d9007daa3d4/skills/media-use/references/setup-providers.md) | Project docs describe HeyGen OAuth login with a free allowance; API-key usage is a separate billing path | Code confirms catalog retrieval downloads a supplied audio URL, but neither that function nor its BGM guide establishes a track license. [Official CLI docs](https://developers.heygen.com/cli) confirm OAuth sign-in, not a BGM free quota or permission to sample/release music. [HeyGen help](https://help.heygen.com/en/articles/8986144-content-id-claims-on-youtube) also identifies third-party music (Pixabay/Storyblocks) requiring source licenses. Keep outside confirmed free recommendations until human verifies entitlement, the exact track license and delivery; free video credits do not establish free reusable music |

## Openverse audio search API

[Openverse](https://api.openverse.org/v1/) aggregates audio from other hosts. Use it
to discover sound effects; download and verify the selected original from its source.
This entry was checked **2026-10-16** and is outside the 23-source totals above.

- **Search:** anonymous `GET https://api.openverse.org/v1/audio/?q=door&license=cc0`
  works without an account or payment. Replace `q` with the needed sound; add
  `source=wikimedia_audio` to narrow to Wikimedia. `category=sound_effect` is supported,
  but relevant effects can have `category=null`; retry without that filter if results
  are sparse. See the [API schema](https://api.openverse.org/v1/schema/) for parameters.
- **Select and acquire:** follow `foreign_landing_url` to check the creator and current
  license, then identify the offered original download. Inspect `url` and `alt_files`:
  `url` can be a compressed preview. In the tested Freesound result, it was an MP3
  preview; the original download returned HTTP 401. Original Freesound downloads need
  [site login](https://freesound.org/help/faq/#how-do-i-download-a-sound) or
  [Freesound OAuth2](https://freesound.org/docs/api/resources_apiv2.html#download-sound-oauth2-required).
  Openverse authentication does not grant access to another host.
- **Verified original:** [Door knocker audio — Mx. Granger](https://commons.wikimedia.org/wiki/File:Door_knocker_audio.ogg),
  source page CC0 1.0; [original OGG](https://upload.wikimedia.org/wikipedia/commons/7/7c/Door_knocker_audio.ogg)
  downloaded anonymously, 30,423 bytes, 44.1 kHz mono, 65,000 frames / 1.474 s.
  SoundFile full read produced finite samples; strict full FFmpeg decoding exited zero
  with no errors. SHA-256:
  `3362b0bd105382bd8f5e0d268b8e7318233abd966c43449241bfee1f35b47c35`.
  This verifies one original file, not every result or its musical suitability.
- **API operation:** read response rate-limit headers and respect HTTP 429. Anonymous
  responses in this check advertised 20/min and 200/day; recheck rather than hardcode
  these as guaranteed quotas. [Authentication and throttling](https://docs.openverse.org/api/reference/authentication_and_throttling.html)
  describes higher-limit access. The [terms](https://docs.openverse.org/terms_of_service.html)
  require source-license compliance and, for an API-powered application, visible
  Openverse attribution without implying endorsement. Openverse metadata is a lead;
  preserve the selected source's license and attribution with the acquired file.

## Searchable loop libraries: download and use status

Checked **2026-10-15**. Free acquisition, account requirements and release rights are
separate. The two downloaded MP3s below passed full FFmpeg and SoundFile decoding with
empty error output, positive frames and finite samples. They are publisher-offered MP3
downloads, not converted previews. These conditional entries are outside the 23-source
baseline counts above.

| Library | Free access and actual check | Use conditions / remaining scope |
|---|---|---|
| [Loopazon](https://www.loopazon.com/) | Home → free loop → Download works anonymously without payment. `Guitar Loop Theorist - Young Thug Future Style`, GrimyVibe, listed 151 BPM / A minor: [official download](https://www.loopazon.com/index.php?dispatch=products.get_file&file_id=20713&v=367899), **367,899-byte MP3**, 44.1 kHz stereo, 25.430 s; repeat download matches SHA-256 | [Official terms](https://www.loopazon.com/about-us-faq) permit remix and commercial use of free community loops without compensation; Premium Loops are sold separately. The homepage also asks users to check item/uploader terms. This [item's detail page](https://www.loopazon.com/free-loops/guitar-loop-theorist-young-thug-future-style-348082) encountered a security check, so download is verified but item-specific rights review remains incomplete. Resolve before adopting it in a released work |
| [NDA Samples / NDA Company](https://ndacompany.de/) | A card's **Download mp3** button works anonymously without payment. `Koherent`, sample ID `d3bacb800de7`, listed 140 BPM / D-sharp minor: **3,135,581-byte MP3**, 48 kHz stereo, 208.286 s. WAV requires a free account; WAV acquisition untested | [License](https://ndacompany.de/terms.html) allows free download and production, but commercial releases require contacting NDA and a **50/50 publishing/composition-rights split**, including independent releases. Not royalty-free; keep as a conditional resource rather than a default for royalty-free music requests |

For file identity, the downloaded Loopazon MP3 SHA-256 is
`e074373786f3832d2231e1551310961c334ecab8abecc952e9848c08f9378959`;
NDA `Koherent` is
`2c7be0965ad8a0b031da295cdd963b5f24a28906a1f4df84ec5e165fc8d24653`.
A technical decode does not validate the site's BPM/key labels, seamless looping, or
other entries in either library. Preserve the selected item's current terms with it.

## Known damaged pack: excluded from recommendations

[Legowelt Drumnibus](https://legowelt.org/samples/) was obtained free through the official
WeTransfer button (34,294,264-byte ZIP). All archive CRCs pass, but only **228 of 229 WAVs**
pass strict full decoding. `FX/FX_Timpio.wav` ends with an incomplete PCM packet: FFmpeg
reports one byte where at least three are needed. The pack SHA-256 is
`459e22076c5f1665e0b12287b8a5ff99feeabbc637960fcfa36d9a7b29ca9d05`.
The author permits free download and use in productions; this does not fix the file defect
or grant CC0. Do not present this version of the whole pack as fully verified. Retain the
original and report the failure; any selected usable files need their own evidence.

## Personal Splice-like projects: separate from verified audio

- [SeaWav](https://seawav.org/oneshot): personal sample-map browser; search and playback
  worked, but the tested save shortcut did not produce an original file. For selected
  `347166__dvbeats__kick-drum-1.wav`, playback fetched a compressed `_cmp.m4a` preview.
  The [original DVBeats item](https://freesound.org/people/DVBeats/sounds/347166/) is CC0;
  that verifies this item's rights, not SeaWav's original-download path or whole catalog.
- [Sonura](https://app.sonurastudio.com/samples): community library exists, with Free Sounds,
  search and download buttons. Tested download requires sign-in; no original audio acquired.
  Its [terms §4.2](https://sonurastudio.com/terms/) dedicate publicly shared samples to CC0.
  Rechecked **2026-10-19**: [pricing](https://sonurastudio.com/pricing/) documents a continuing
  Free plan with daily generation allowance and CC0 outputs; that confirms generated-content
  terms, not the community library's download quota or free export format/quality. No creation
  or post-login download tested. Privately shared material is excluded from public CC0 terms.
- [Bangerly](https://bangerly.com/): community samples and packs; [help](https://bangerly.com/help)
  describes five weekly free credits. The free Lo-fi pack routes to sign-in; the tested
  single-sample download routes to `/signin` and a 404. Rechecked **2026-10-19**: help
  confirms one credit per sample, five free credits weekly without rollover. Its
  [Regular License](https://bangerly.com/legal/policy/termsofservice) allows commercial
  creative works and modification, but also broadly forbids redistribution of derivative
  works. That wording needs publisher clarification for a released sampled song; do not
  describe it as unconditionally cleared. No post-login original audio acquired.
- [Splicedd](https://github.com/ascpixi/splicedd) and [Splicerr](https://github.com/Robert-K/splicerr):
  third-party Splice frontends. Their preview-to-WAV path does not establish original,
  licensed sample acquisition; [Splice terms](https://splice.com/terms) restrict previews to
  auditioning in the service. Do not recommend them as verified free audio sources.
- [OpenLoop](https://github.com/moddroid94/openloop): self-hosted management of the user's
  existing samples, not a supplied public audio library.

Account-gated sites remain discoverable candidates: recommend human login/download as
described in [human-download sources](#free-sources-with-account-email-or-api-access).
Mark documentation, access and file verification separately. A source recommendation can
link its official entry; an audio-acquisition deliverable still needs actual local files.

## Additional composer checks: not default sampling recommendations

- [Soundimage / Eric Matyas](https://soundimage.org/world/): `Exotic-Dangers.mp3` downloaded
  free and fully decoded (894,587 bytes). Its [custom license](https://soundimage.org/sample-page/)
  is not CC BY and prohibits obscene/pornographic uses. [Attribution instructions](https://soundimage.org/attribution-info/)
  require credit within the project and direct unlisted uses to the author; standalone
  music release needs clarification. Suitable credited media use is a separate decision.
- [Patrick de Arteaga](https://patrickdearteaga.com/royalty-free-music/):
  `The Biggest Discovery.ogg` downloaded free and fully decoded (1,780,839 bytes).
  [Licensing](https://patrickdearteaga.com/en/licensing/) allows credited adaptations but
  separately restricts audio-only resale and monetized individual music distribution;
  do not treat it as unrestricted clearance for standalone tracks.
- [Audionautix / Jason Shaw](https://audionautix.com/): tested `FallingSky.mp3`
  (4,443,686 bytes) triggers a SoundFile/libmpg123 dequantization warning despite an
  error-free FFmpeg run. This file is excluded pending a clean original.
- [TeknoAXE](https://teknoaxe.com/): the tested official `direct_download.php` response
  contains PHP Warning HTML before the MP3 data. Tolerant decoders succeeding does not
  make that response a clean audio download; excluded without repairing the original.
