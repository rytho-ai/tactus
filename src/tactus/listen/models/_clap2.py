"""CLAP2: pinned OpenCLIP audio/text vectors, independent of the original CLAP.

Reads: _core · numpy · lazy open_clip
"""

from __future__ import annotations

import json

import numpy as np

from ._core import _Encoder, _InputEncoder, _unit

CLAP2_XXS_MODEL = "laion/clap2-xxs-audioxl-s1B"
CLAP2_XS_MODEL = "laion/clap2-xs-audioxl-s1B"
CLAP2_SMALL_MODEL = "laion/clap2-small-audioxl-s1B"
CLAP2_MODEL = "laion/clap2-medium-audioxl-s1B"
CLAP2_LARGE_MODEL = "laion/clap2-large-audioxl-s1B"
CLAP2_REVISION = "8e299e83c08a291711490105e82a345abadb5cdb"
PINNED_CLAP2_REVISIONS = {
    CLAP2_XXS_MODEL: "8ffad49f4134b11df3d80c21aceb556f3dfcc511",
    CLAP2_XS_MODEL: "4ad2cb10836cd578febbad6a304408dba081a3c6",
    CLAP2_SMALL_MODEL: "56bdd36775531b9b22ee7681437da32830bb50dd",
    CLAP2_MODEL: CLAP2_REVISION,
    CLAP2_LARGE_MODEL: "1fc47b9ed155a3da812a4976b07ae83ce0d26183",
}


class Clap2(_InputEncoder):
    """Shared audio/text embeddings, CPU float32, with no fixed class vocabulary.

    Defaults to CLAP2-M (Apache-2.0). Select another official size with model_id;
    each checkpoint has its own space and must use a separate vector index. Text
    is primarily English. Literal strings are truncated at the native 256-token
    context; prompt ensembles and calibration belong to the caller.

    Install tactus[models]. Construction/import is lazy; model_dir holds pinned
    Hub files, cache_dir derived vectors. local_files_only forbids downloads.
    """

    sample_rate, maximum_s = 32_000, 30.0
    _model_files = (
        "open_clip_config.json",
        "open_clip_model.safetensors",
        "open_clip_tiktoken/r50k_base.json",
        "open_clip_tiktoken/r50k_base.tiktoken",
    )
    _dependency_names = (*_Encoder._dependency_names, "open_clip_torch", "timm", "tiktoken")

    def __init__(
        self,
        *,
        model_id=CLAP2_MODEL,
        revision=None,
        cache_dir=None,
        local_files_only=False,
        model_dir=None,
    ):
        revision = revision or PINNED_CLAP2_REVISIONS.get(model_id, "")
        super().__init__(model_id, revision, cache_dir, local_files_only, model_dir)

    @property
    def space(self):
        """Audio/text coordinates belong to this pinned checkpoint only."""
        return f"{self.model_id}@{self.revision}:serial:l2"

    def load(self):
        """Load the pinned local OpenCLIP snapshot once; may download 109 MB–1.36 GB."""
        if self._model is None:
            try:
                import open_clip
                import torch
            except ImportError as e:
                raise ImportError('Install model dependencies with uv add "tactus[models]"') from e
            from huggingface_hub import snapshot_download

            self.download()
            snapshot = snapshot_download(
                self.model_id,
                revision=self.revision,
                cache_dir=self.model_dir,
                local_files_only=True,
                allow_patterns=list(self._model_files),
            )
            with open(f"{snapshot}/open_clip_config.json") as stream:
                cfg = json.load(stream)["model_cfg"]
            audio, text = cfg["audio_cfg"], cfg["text_cfg"]
            if (
                audio["model_type"] != "naflexvit"
                or audio["sample_rate"] != self.sample_rate
                or audio["mel_bins"] != 128
                or audio["window_size"] != 1024
                or text["context_length"] != 256
                or text.get("tokenizer_type") != "tiktoken"
                or text.get("tiktoken_bpe_path") != self._model_files[3]
                or text.get("tiktoken_config_path") != self._model_files[2]
            ):
                raise ValueError(
                    "CLAP2 requires native 32 kHz/128-mel NaFlex audio and pinned local tiktoken files"
                )
            source = f"local-dir:{snapshot}"
            # OpenCLIP strictly loads the complete safetensors state from this directory.
            model, factory = open_clip.create_model_from_pretrained(
                source, device="cpu", precision="fp32"
            )
            processor = (factory(), open_clip.get_tokenizer(source))
            self._model = model.to("cpu", dtype=torch.float32).eval()
            self._torch, self._processor = torch, processor
        return self

    def _encode_audio(self, arrays, padding):
        self.load()
        transform, _ = self._processor
        rows = []
        with self._torch.inference_mode():
            for array in arrays:
                waveform = self._torch.from_numpy(np.ascontiguousarray(array)[None])
                patches = transform((waveform, self.sample_rate))
                values = self._model.encode_audio({k: v[None] for k, v in patches.items()})
                rows.append(values.float().numpy()[0])
        return _unit(rows)

    def _encode_text(self, texts):
        self.load()
        _, tokenizer = self._processor
        with self._torch.inference_mode():
            # Serial forwards keep variable-length text independent of its batch peers.
            return _unit(
                [self._model.encode_text(tokenizer([text])).float().numpy()[0] for text in texts]
            )

    def embed_windows(
        self, arrays, sample_rate, *, window_s=30.0, hop_s=None, batch_size=4
    ) -> dict:
        """Return unit vectors per window; 0 < hop <= window <= 30 seconds.

        Includes every tail. Native preprocessing zero-pads only sub-1024-sample
        clips and completes the final mel patch; no repeat/fixed-duration padding.
        batch_size groups cache work; forwards run separately for each window.
        """
        result = self._audio(
            arrays,
            sample_rate,
            window_s,
            hop_s,
            batch_size,
            "native_minimum_and_patch",
            "clap2",
            method_extra={"inference": "serial", "mel_bins": 128, "minimum_samples": 1024},
        )
        result["space"] = self.space
        return result

    def embed_text(self, texts, *, batch_size=32) -> dict:
        """Return literal strings and unit vectors; no hidden prompts or calibration."""
        texts = [texts] if isinstance(texts, str) else list(texts)
        if not texts or not all(isinstance(t, str) and t.strip() for t in texts):
            raise ValueError("provide at least one nonempty text string")
        method = {
            "operation": "text",
            "normalization": "l2",
            "truncation": True,
            "max_tokens": 256,
            "inference": "serial",
        }
        values, identity = self._cached(texts, method, self._encode_text, batch_size)
        return {
            "embeddings": values,
            "texts": texts,
            "space": self.space,
            "model": identity,
            "method": method,
        }
