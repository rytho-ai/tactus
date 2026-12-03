"""MERT and MuQ: explicitly selected hidden-layer temporal means as AudioEncoders.

Uses the common window/cache pipeline. Individual forward passes avoid letting
padding from unrelated batch peers change either normalization or attention.

Reads: _core · numpy · lazy Transformers/muq
"""

from __future__ import annotations

import numpy as np

from ._core import _Encoder, _InputEncoder, _unit

MERT_MODEL = "m-a-p/MERT-v1-95M"
MERT_REVISION = "12af15fef9d0ac838c3f475bfbbf26d2060dd4f5"
MERT_330M_MODEL = "m-a-p/MERT-v1-330M"
MERT_330M_REVISION = "5240c2708a5acaee1007f43fb9735c7dcd0b78c9"
PINNED_MERT_REVISIONS = {MERT_MODEL: MERT_REVISION, MERT_330M_MODEL: MERT_330M_REVISION}
MUQ_MODEL = "OpenMuQ/MuQ-large-msd-iter"
MUQ_REVISION = "0562a57814f6f8bbd9fdea0a25921a2fce1a841a"


def _require_muq():
    """Import the optional MuQ package, naming the extra that provides it."""
    try:
        import muq
    except ImportError as e:
        raise ImportError('Install MuQ dependencies with uv add "tactus[muq]"') from e
    return muq


class _WindowEncoder(_InputEncoder):
    sample_rate, maximum_s = 24_000, 10.0

    def _audio_method(self):
        return {"inference": "serial"}

    def embed_windows(
        self,
        arrays,
        sample_rate,
        *,
        window_s=10.0,
        hop_s=None,
        batch_size=4,
    ) -> dict:
        """Return unit vectors for every <=10 s window, with actual unpadded spans.

        batch_size groups cache work; model forwards are independent per window.
        No pooling across windows or input files is performed.
        """
        result = self._audio(
            arrays,
            sample_rate,
            window_s,
            hop_s,
            batch_size,
            self.padding,
            "embed",
            method_extra=self._audio_method(),
        )
        result["space"] = self.space
        return result


class _HiddenEncoder(_WindowEncoder):
    padding = "zero_to_minimum"

    def _audio_method(self):
        return {
            **super()._audio_method(),
            "layer": self.layer,
            "pooling": "time_mean",
            "minimum_samples": self.minimum_samples,
        }

    @property
    def space(self):
        return (
            f"{self.model_id}@{self.revision}:layer={self.layer}:time_mean:l2"
            f":min_samples={self.minimum_samples}"
        )

    def _encode_audio(self, arrays, padding):
        self.load()
        rows = []
        with self._torch.inference_mode():
            for array in arrays:
                array = np.pad(array, (0, max(0, self.minimum_samples - len(array))))
                hidden = self._hidden(array)
                if self.layer >= len(hidden):
                    raise ValueError(f"layer must be in [0, {len(hidden) - 1}]")
                rows.append(hidden[self.layer].mean(dim=1).float().numpy()[0])
        return _unit(rows)

    def _set_layer(self, layer):
        if isinstance(layer, bool) or not isinstance(layer, int) or layer < 0:
            raise ValueError("layer must be a nonnegative integer (0 is the frontend)")
        self.layer = layer


class MERT(_HiddenEncoder):
    """MERT-95M (default) or MERT-330M audio-only features with a default final layer.

    layer=0 selects the frontend; 1..12 (95M) or 1..24 (330M) selects a transformer
    layer. Each window's time mean is L2-normalized. No layer is claimed best for
    retrieval. Uses the author's pinned Hub code (trust_remote_code) and weights.
    CC-BY-NC-4.0 weights; CPU float32, 24 kHz. Inputs shorter than 400 samples are
    zero-padded to the convolutional receptive field before native preprocessing.
    """

    minimum_samples = 400
    _model_files = (
        "config.json",
        "pytorch_model.bin",
        "preprocessor_config.json",
        "configuration_MERT.py",
        "modeling_MERT.py",
    )

    def __init__(
        self,
        *,
        layer=None,
        model_id=MERT_MODEL,
        revision=None,
        cache_dir=None,
        local_files_only=False,
        model_dir=None,
    ):
        super().__init__(
            model_id,
            revision or PINNED_MERT_REVISIONS.get(model_id, ""),
            cache_dir,
            local_files_only,
            model_dir,
        )
        if layer is None:
            defaults = {MERT_MODEL: 12, MERT_330M_MODEL: 24}
            if model_id not in defaults:
                raise ValueError("custom MERT checkpoints require an explicit layer")
            layer = defaults[model_id]
        self._set_layer(layer)

    def load(self):
        """Load pinned author code, processor and weights once, checking completeness."""
        if self._model is None:
            torch, hf = self._imports()
            self.download()
            kw = {"revision": self.revision, "local_files_only": True, "cache_dir": self.model_dir}
            processor = hf.Wav2Vec2FeatureExtractor.from_pretrained(self.model_id, **kw)
            model, info = hf.AutoModel.from_pretrained(
                self.model_id,
                trust_remote_code=True,
                code_revision=self.revision,
                output_loading_info=True,
                **kw,
            )
            if any(
                info.get(k)
                for k in (
                    "missing_keys",
                    "unexpected_keys",
                    "mismatched_keys",
                    "error_msgs",
                )
            ):
                raise ValueError(f"MERT checkpoint did not load completely: {info}")
            if processor.sampling_rate != self.sample_rate:
                raise ValueError("MERT processor must use 24000 Hz")
            if self.layer > model.config.num_hidden_layers:
                raise ValueError(f"layer must be in [0, {model.config.num_hidden_layers}]")
            self._torch, self._processor = torch, processor
            self._model = model.to("cpu", dtype=torch.float32).eval()
        return self

    def _hidden(self, array):
        inputs = self._processor(array, sampling_rate=self.sample_rate, return_tensors="pt")
        return self._model(**inputs, output_hidden_states=True).hidden_states


class MuQ(_HiddenEncoder):
    """MuQ audio-only features, default layer 12 (0 frontend, 1..12 transformer).

    Time mean then L2 normalization; CC-BY-NC-4.0 weights. Each window runs alone
    at 24 kHz. Inputs shorter than 2048 samples are zero-padded, allowing the native
    2048-point reflective spectrogram and convolutional frontend to process them.
    """

    minimum_samples = 2048
    _model_files = ("config.json", "model.safetensors")
    _dependency_names = (*_Encoder._dependency_names, "muq", "einops", "nnAudio", "librosa")

    def __init__(
        self,
        *,
        layer=12,
        model_id=MUQ_MODEL,
        revision=MUQ_REVISION,
        cache_dir=None,
        local_files_only=False,
        model_dir=None,
    ):
        super().__init__(model_id, revision, cache_dir, local_files_only, model_dir)
        self._set_layer(layer)

    def load(self):
        """Load the pinned MuQ checkpoint strictly on CPU once."""
        if self._model is None:
            torch, _ = self._imports()
            native_muq = _require_muq().MuQ

            self.download()
            model = native_muq.from_pretrained(
                self.model_id,
                revision=self.revision,
                local_files_only=True,
                cache_dir=self.model_dir,
                strict=True,
            )
            if self.layer > model.config.encoder_depth:
                raise ValueError(f"layer must be in [0, {model.config.encoder_depth}]")
            self._torch = torch
            self._model = model.to("cpu", dtype=torch.float32).eval()
        return self

    def _hidden(self, array):
        return self._model(
            self._torch.from_numpy(array[None]),
            output_hidden_states=True,
        ).hidden_states
