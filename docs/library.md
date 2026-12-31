# Personal Library

Keep samples, instruments and small tools you use across songs in one local folder.
Copy the files a song needs into its own repository so anyone who clones it can use
that version. Editing your collection later leaves existing songs alone.

## Save a sample and reuse it

Start in a directory containing `kick.wav`. Run the last command from the song directory.

```bash
tactus library path
tactus library add kick.wav
tactus library list
tactus library show kick.wav
tactus library copy kick.wav --into samples
```

The song now has its own `samples/kick.wav`. Use that relative path in the song and
commit the file with the code if you can redistribute it. For a sample you want to
pin by content in the local material pool, use `tactus material add` separately.

The Library lives at `~/.tactus/library` by default. Set `TACTUS_LIBRARY` to choose
another directory. You can organize it with your file manager. The CLI reads the
current files on demand. There is no database to update.

- `add PATH` copies a local file or folder into the Library under its current name.
- `copy ID DIR` and `copy ID --into DIR` copy it out under the same name.
  Both directions refuse to overwrite an existing destination. They skip hidden
  files and directories, Python caches, `node_modules`, `venv` and `env`. They reject
  symbolic links in the remaining files. Keep required assets in visible files.
- `path`, `list` and `show` inspect the collection without creating it or running
  stored Python. These commands and the copy operations return JSON. Look for
  `items` in the list, `item.members` and `item.item_md` in the details, and
  `source` and `destination` after a copy.

## Keep a folder together

A loose file is an item. Put an optional `ITEM.md` in a folder to list the folder
as one item, with its supporting files inside. For example, create this folder
before adding it with `tactus library add velvet`.

```text
velvet/
  ITEM.md
  __init__.py
  samples/
    kick.wav
    snare.wav
```

`ITEM.md` can be empty, contain plain Markdown or begin with a YAML header.
Each field below is an optional string. Quote values like `"42"` and `"yes"` to
keep YAML from interpreting them as numbers or booleans.

```markdown
---
alias: kit
type: instrument
description: Short drum hits for quiet verses.
---
Use the samples next to this module. Keep the samples directory intact.
```

Run `tactus library copy kit instruments` to get the whole folder at
`instruments/velvet`. To take just one hit, use
`tactus library copy ./velvet/samples/kick.wav samples`.

A folder with `__init__.py` or `run.py` also groups its contents automatically
unless a subfolder has its own `ITEM.md`. Mark both parent and child to list both.
Ordinary folders organize items. Hidden entries, symlinks and common environment
and cache directories are excluded from discovery.

An item's ID is its path relative to the Library, such as `drums/velvet`.
A unique basename or alias works too. If names collide, use an exact path with
a leading `./`, such as `tactus library show ./drums/velvet`.

## Run a trusted tool

Create a folder called `duration` with this `run.py` to inspect a PCM WAV file.

```python
import sys
import wave

with wave.open(sys.argv[1]) as audio:
    print(audio.getnframes() / audio.getframerate())
```

```bash
tactus library add duration
tactus library run duration samples/kick.wav
```

Only a listed folder with a regular `run.py` can run. Review the code first.
It runs with your permissions and the Python environment used by Tactus.
Arguments, standard streams and exit status pass through. Relative input paths
start in your current working directory. Use `Path(__file__).parent` in a tool
to locate files bundled beside the script. For a song render with a receipt,
use `tactus run song.py --out runs/a`.
