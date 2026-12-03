"""MuQ-MuLan audio/text features with pinned, strictly loaded composite weights.

The upstream constructors load floating base models and a lazy floating tokenizer.
Local subclasses construct those same towers from pinned configs instead. The full
composite checkpoint then supplies every parameter with strict loading. No global
patching or replacement of trained projections/attention is involved.

Reads: _core · _music · numpy · lazy muq/Transformers
"""

from __future__ import annotations

import json

import numpy as np

from ._core import _unit
from ._music import MUQ_MODEL, MUQ_REVISION, MuQ, _require_muq, _WindowEncoder

MUQ_MULAN_MODEL = "OpenMuQ/MuQ-MuLan-large"
MUQ_MULAN_REVISION = "2e01c796b71dca71b45251384c04cd7b237c9020"
MULAN_TEXT_MODEL = "FacebookAI/xlm-roberta-base"
MULAN_TEXT_REVISION = "e73636d4f797dec63c3081bb6ed5c7b0bb3f2089"


def _load_mulan(model_id, revision, local_files_only, model_dir, torch, hf):
    from huggingface_hub import hf_hub_download

    _require_muq()  # Name the tactus[muq] extra before importing its submodules.
    from muq import MuQ as NativeMuQ
    from muq.muq_mulan.models.audio import AudioSpectrogramTransformerPretrained
    from muq.muq_mulan.models.mulan import MuLanModel
    from muq.muq_mulan.models.text import TextTransformerPretrained

    def download(repo, sha, filename):
        return hf_hub_download(
            repo,
            filename,
            revision=sha,
            local_files_only=local_files_only,
            cache_dir=model_dir,
        )

    def config(repo, sha):
        with open(download(repo, sha, "config.json")) as stream:
            return json.load(stream)

    cfg = config(model_id, revision)
    # This adapter supports this architecture, not arbitrary floating submodels.
    if cfg["audio_model"]["name"] != MUQ_MODEL or cfg["text_model"]["name"] != "xlm-roberta-base":
        raise ValueError("unsupported MuLan base models")
    if cfg["mulan"]["sr"] != 24_000 or cfg["mulan"]["clip_secs"] != 10:
        raise ValueError("MuLan requires 24 kHz and a 10-second context")
    audio_config = config(MUQ_MODEL, MUQ_REVISION)
    text_config = hf.XLMRobertaConfig.from_pretrained(
        MULAN_TEXT_MODEL,
        revision=MULAN_TEXT_REVISION,
        local_files_only=local_files_only,
        cache_dir=model_dir,
    )

    class PinnedAudio(AudioSpectrogramTransformerPretrained):
        def _init_pretrained_model(self, model_name):
            self.model = NativeMuQ(audio_config)

    class PinnedText(TextTransformerPretrained):
        def _init_pretrained_model(self):
            return hf.XLMRobertaModel(text_config)

    audio = PinnedAudio(
        model_name=cfg["audio_model"]["name"],
        model_dim=cfg["audio_model"]["model_dim"],
        use_layer_idx=cfg["audio_model"]["use_layer_idx"],
        frozen_pretrained=False,
        **cfg["audio_transformer"],
    )
    text = PinnedText(
        model_name=cfg["text_model"]["name"],
        model_dim=cfg["text_model"]["model_dim"],
        frozen_pretrained=False,
        **cfg["text_transformer"],
    )
    # The wrapper preserves the exact upstream state-dict prefix.
    model = torch.nn.Module()
    model.mulan = MuLanModel(audio_transformer=audio, text_transformer=text, **cfg["mulan"])
    weights = download(model_id, revision, "pytorch_model.bin")
    model.load_state_dict(
        torch.load(weights, map_location="cpu", weights_only=True, mmap=True), strict=True
    )
    # Bypass the upstream lazy tokenizer; this is the only tokenizer in use.
    text._tokenizer = hf.AutoTokenizer.from_pretrained(
        MULAN_TEXT_MODEL,
        revision=MULAN_TEXT_REVISION,
        local_files_only=local_files_only,
        cache_dir=model_dir,
    )
    return model.to("cpu", dtype=torch.float32).eval()


class MuQMuLan(_WindowEncoder):
    """Trained 512-D shared audio/text vectors from the pinned MuQ-MuLan checkpoint.

    Short windows repeat to exactly 10 s; input spans exclude repetition. Text is
    processed one string at a time because the native text head averages padding.
    Strings are explicitly truncated to the XLM-R context (512 tokens). No prompt
    templates. CPU/float32, CC-BY-NC-4.0 weights, optional content cache.
    """

    padding = "repeat_to_context"
    _dependency_names = MuQ._dependency_names

    def __init__(
        self,
        *,
        model_id=MUQ_MULAN_MODEL,
        revision=MUQ_MULAN_REVISION,
        cache_dir=None,
        local_files_only=False,
        model_dir=None,
    ):
        super().__init__(model_id, revision, cache_dir, local_files_only, model_dir)

    def _download_specs(self):
        return [
            (self.model_id, self.revision, ("config.json", "pytorch_model.bin")),
            (MUQ_MODEL, MUQ_REVISION, ("config.json",)),
            (
                MULAN_TEXT_MODEL,
                MULAN_TEXT_REVISION,
                (
                    "config.json",
                    "tokenizer.json",
                    "tokenizer_config.json",
                ),
            ),
        ]

    @property
    def space(self):
        return (
            f"{self.model_id}@{self.revision}:audio_config={MUQ_REVISION}"
            f":text={MULAN_TEXT_MODEL}@{MULAN_TEXT_REVISION}:serial:l2"
        )

    def _identity(self):
        return {
            **super()._identity(),
            "submodels": {
                "audio_config": {"model_id": MUQ_MODEL, "revision": MUQ_REVISION},
                "text": {"model_id": MULAN_TEXT_MODEL, "revision": MULAN_TEXT_REVISION},
            },
        }

    def load(self):
        """Load all pinned configs, composite weights and tokenizer once on CPU."""
        if self._model is None:
            torch, hf = self._imports()
            self.download()
            model = _load_mulan(self.model_id, self.revision, True, self.model_dir, torch, hf)
            self._torch, self._model = torch, model
        return self

    def _audio_method(self):
        return {**super()._audio_method(), "context_samples": 240_000}

    def _encode_audio(self, arrays, padding):
        self.load()
        rows = []
        with self._torch.inference_mode():
            for array in arrays:
                # np.resize cycles even very short inputs; upstream only concatenates once.
                array = np.resize(array, 240_000)
                rows.append(
                    self._model.mulan.get_audio_latents(
                        self._torch.from_numpy(array[None]),
                    )
                    .float()
                    .numpy()[0]
                )
        return _unit(rows)

    def _encode_text(self, texts):
        self.load()
        tower = self._model.mulan.text
        rows = []
        with self._torch.inference_mode():
            for text in texts:
                inputs = tower.tokenizer(
                    text,
                    return_tensors="pt",
                    truncation=True,
                    max_length=512,
                )
                hidden = tower.pred_pretrained_model_hidden(**inputs)
                hidden, _ = tower.transformer(tower.proj(hidden), return_all_layers=True)
                value = self._model.mulan.text_to_latents(hidden.mean(dim=-2))
                rows.append(value.float().numpy()[0])
        return _unit(rows)

    def embed_text(self, texts, *, batch_size=32) -> dict:
        """Return literal texts, unit embeddings and the audio-compatible space."""
        texts = [texts] if isinstance(texts, str) else list(texts)
        if not texts or not all(isinstance(t, str) and t.strip() for t in texts):
            raise ValueError("provide at least one nonempty text string")
        method = {
            "operation": "text",
            "normalization": "l2",
            "truncation": True,
            "max_tokens": 512,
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
