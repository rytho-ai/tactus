"""Run the editable recipes on WAV/FLAC files. No model use for --help."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import soundfile as sf
from recipes import compare_references, describe_sample, rank_samples, scan_samples
from scipy.signal import resample_poly

from tactus.listen.models import AST, Clap


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recipe", choices=("rank", "compare", "describe", "scan"))
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--query", action="append", help="literal description; repeat for more")
    parser.add_argument("--cache", type=Path, help="optional content-addressed feature cache")
    parser.add_argument("--offline", action="store_true", help="never download model files")
    parser.add_argument("--out", type=Path, help="write a new JSON result (never overwrite)")
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--threads", type=int, default=4, help="Torch threads in this CLI process")
    args = parser.parse_args()
    if args.recipe in ("rank", "describe") and not args.query:
        parser.error("rank/describe needs at least one --query")
    if args.recipe == "describe" and len(args.paths) != 1:
        parser.error("describe takes one file")
    if args.recipe == "compare" and len(args.paths) < 2:
        parser.error("compare takes a candidate followed by one or more references")
    if args.threads < 1 or args.batch_size < 1:
        parser.error("--threads and --batch-size must be positive")
    if args.out is not None and args.out.exists():
        parser.error("--out must be a new file")
    import math

    import torch

    torch.set_num_threads(args.threads)
    rate = 48_000
    clips = []
    for path in args.paths:
        audio, source_rate = sf.read(path, dtype="float32", always_2d=True)
        if source_rate != rate:
            divisor = math.gcd(source_rate, rate)
            audio = resample_poly(audio, rate // divisor, source_rate // divisor, axis=0)
        clips.append(audio)
    options = {"cache_dir": args.cache, "local_files_only": args.offline}
    if args.recipe == "scan":
        classifier = AST(**options)
        result = scan_samples(clips, rate, classifier=classifier, batch_size=args.batch_size)
    elif args.recipe == "rank":
        encoder = Clap(**options)
        result = rank_samples(clips, rate, args.query, encoder=encoder, batch_size=args.batch_size)
    elif args.recipe == "compare":
        encoder = Clap(**options)
        result = compare_references(
            clips[0], clips[1:], rate, encoder=encoder, batch_size=args.batch_size
        )
    else:
        result = describe_sample(
            clips[0],
            rate,
            args.query,
            encoder=Clap(**options),
            classifier=AST(**options),
            batch_size=args.batch_size,
        )
    result["source_files"] = [
        {"path": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in args.paths
    ]
    result["example_method"] = {
        "recipe": args.recipe,
        "decoded_sample_rate": rate,
        "torch_threads": args.threads,
    }

    def encode(value):
        if isinstance(value, np.ndarray):
            return value.tolist()
        if isinstance(value, np.generic):
            return value.item()
        raise TypeError(type(value).__name__)

    serialized = json.dumps(result, default=encode, allow_nan=False, indent=2) + "\n"
    if args.out:
        with args.out.open("x") as stream:
            stream.write(serialized)
        print(args.out)
    else:
        print(serialized, end="")


if __name__ == "__main__":
    main()
