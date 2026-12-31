# Getting a sound from Splice

## Local files first

Use a supplied file or the user's configured [Splice folder](https://support.splice.com/en/articles/8652631-where-do-splice-sounds-download-to).
Browser downloads may be elsewhere. A library entry can exist without a local
file. Do not sync an entire library to resolve one missing sound.

For a request like “a dry kick from my Splice folder”, stay local. Narrow the
user-selected folder by names, pack or tags. On macOS or Linux, set
`SPLICE_DIR` to that folder first, then search for a candidate:

```sh
find "$SPLICE_DIR" -type f -iname '*kick*.wav'
```

Names can miss relevant sounds.
For large unlabeled collections, use [semantic search](../../../listen/references/semantic.md)
when available. Audition a shortlist with [listen](../../../listen/SKILL.md).
Check that the selected file is an authorized original and retain its source.
If the user requested local files only, report missing matches and stop there.

## Optional Splice MCP

Use the connected host's Splice tools when online discovery fits the request.
Splice MCP is an access method for the same source. Tactus needs no Splice
account, plugin or API key to work with a local file.

1. Browse with `describe_a_sound`. Use `find_similar_sounds` for alternatives
   or `find_compatible_sounds` for a part that fits another sound. Honor the
   connector's current result and preview rules. Stop after browsing if that
   is all the user requested.
2. Identify the exact sound, filename and asset UUID. The first download can
   spend a credit. Explain the charge and confirm with the user before calling
   `download_asset`, including for re-downloads. Do not spend credits for a
   no-cost request. If access is missing, offer the official item page or ask
   for a licensed local copy.
3. The tool returns a temporary signed URL. With local file access, save the
   original to the agreed destination and verify the resulting file. Without
   file access, hand off the filename and temporary link privately and report
   the outstanding local step. A preview cannot substitute for the original.

## Adopt the selected sound

Record the stable item page or asset UUID, pack, creator, filename and license
evidence when available. Keep [certified licenses](https://support.splice.com/en/articles/8652641-how-do-i-generate-a-certified-license-for-my-samples)
private. Check [current terms](https://splice.com/terms) for the intended use,
especially before sharing raw samples, project folders or instrument libraries.
Never commit credentials, receipts with personal data or signed URLs.
Return to [audio verification and pinning](../../SKILL.md#audio-files).
