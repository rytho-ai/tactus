"""MS-CLAP/TP-CLAP adapters and shared native-session/window machinery.

The installed packages own model math and verified assets. Tactus owns mono,
resampling, complete windows, deterministic padding, aggregation and feature cache.

Reads: _core · numpy · lazy package sessions/checkpoint stores
"""

from __future__ import annotations

import importlib
from dataclasses import asdict

import numpy as np

from ._core import _clips, _Encoder, _InputEncoder, _pool_inputs, _unit

MSCLAP_PACKAGE_REVISION = "5dc5eaf0f63b860bc4488e5fe107c1f3ed3a5b51"
TPCLAP_PACKAGE_REVISION = "73013ef8c26dbbb3c2b8599fc58382f73e2952a7"
MSCLAP_REVISION = "c47d441165daa21986ead0850660917636a81775"
TPCLAP_REVISION = "b14090f5210715958f5ab7056d3c47f5f61cb582"


def _texts(texts):
    texts = [texts] if isinstance(texts, str) else list(texts)
    if not texts or not all(isinstance(t, str) and t.strip() for t in texts):
        raise ValueError("provide at least one nonempty text string")
    return texts


class _PackageModel(_Encoder):
    """Lazy, CPU-only session ownership shared with the localization adapter."""

    _package_module: str
    _package_revision: str
    _session_class: str

    def __init__(self, model_id, revision, cache_dir, local_files_only, model_dir):
        super().__init__(model_id, revision, cache_dir, local_files_only, model_dir)
        self._dependency_names = (
            *_Encoder._dependency_names,
            self._package_module.replace("_", "-"),
        )

    def _module(self, suffix=""):
        try:
            return importlib.import_module(self._package_module + suffix)
        except ImportError as e:
            raise ImportError('Install model dependencies with uv add "tactus[models]"') from e

    def _session_options(self):
        return {
            "device": "cpu",
            "cache_dir": self.model_dir,
            "local_files_only": self.local_files_only,
        }

    def _assets(self):
        raise NotImplementedError

    def _identity(self):
        return {
            **super()._identity(),
            "package": {
                "distribution": self._package_module.replace("_", "-"),
                "revision": self._package_revision,
            },
            "assets": {key: asdict(asset) for key, asset in self._assets().items()},
        }

    def download(self):
        """Resolve and SHA-256 verify required pinned assets without loading weights."""
        module = self._module(".checkpoints")
        for asset in self._assets().values():
            module.resolve_asset(
                asset, cache_dir=self.model_dir, local_files_only=self.local_files_only
            )
        return self

    def load(self):
        """Load one native CPU session; close partial sessions if loading fails."""
        if self._model is None:
            session = getattr(self._module(), self._session_class)(**self._session_options())
            try:
                session.load()
            except BaseException:
                session.close()
                raise
            self._model = session
        return self

    def unload(self):
        """Close the native session, retaining disk caches; a later call can reload."""
        if self._model is not None:
            self._model.close()
        return super().unload()


class _SessionEncoder(_PackageModel, _InputEncoder):
    padding = "repeat_to_context"
    text_limit: int

    @property
    def space(self):
        return (
            f"{self.model_id}@{self.revision}:package={self._package_revision}"
            f":serial:l2:repeat_to_{self.maximum_s:g}s"
        )

    def _context(self, array):
        return np.resize(array, round(self.maximum_s * self.sample_rate))

    def _encode_audio(self, arrays, padding):
        self.load()
        return _unit(
            [self._model.embed_audio(self._context(x), self.sample_rate)[0] for x in arrays]
        )

    def _encode_text(self, texts):
        self.load()
        return _unit([self._model.embed_text([text])[0] for text in texts])

    def embed_windows(self, arrays, sample_rate, *, window_s=None, hop_s=None, batch_size=4):
        """Return unit vectors for all windows, including tails, before input pooling.

        0 < hop <= window <= the adapter's native context.
        Short windows repeat to context; recorded spans exclude repetition.
        """
        result = self._audio(
            arrays,
            sample_rate,
            self.maximum_s if window_s is None else window_s,
            hop_s,
            batch_size,
            self.padding,
            "embed",
            method_extra={"inference": "serial", "context_s": self.maximum_s},
        )
        result["space"] = self.space
        return result

    def embed_text(self, texts, *, batch_size=32):
        """Return literal texts and unit vectors; overlong native text raises an error.

        No prompt templates, automatic truncation or calibrated scores are added.
        """
        texts = _texts(texts)
        method = {
            "operation": "text",
            "normalization": "l2",
            "inference": "serial",
            "truncation": False,
            "max_tokens": self.text_limit,
        }
        values, identity = self._cached(texts, method, self._encode_text, batch_size)
        return {
            "embeddings": values,
            "texts": texts,
            "space": self.space,
            "model": identity,
            "method": method,
        }


class MSClap(_SessionEncoder):
    """Microsoft CLAP 2023 audio/text vectors (1024-D; MS-PL weights).

    Native context is 7 s at 44.1 kHz. Short/tail audio repeats deterministically;
    long audio is fully covered and pooled by real duration. English text is limited
    to 77 GPT-2 tokens including the native end marker; overlong prompts are rejected.
    Construction is lazy. model_dir is the Hub cache, cache_dir derived vectors.
    """

    sample_rate, maximum_s, text_limit = 44_100, 7.0, 77
    _package_module, _session_class = "msclap_infer", "MSClapSession"
    _package_revision = MSCLAP_PACKAGE_REVISION

    def __init__(self, *, cache_dir=None, local_files_only=False, model_dir=None):
        super().__init__(
            "microsoft/msclap:2023", MSCLAP_REVISION, cache_dir, local_files_only, model_dir
        )

    def _assets(self):
        checkpoints = self._module(".checkpoints").default_checkpoints()
        return {"clap": checkpoints.clap, "gpt2": checkpoints.gpt2}


class TPClap(_SessionEncoder):
    """TP-CLAP plain/text and prompt-conditioned vectors; opt-in retrieval, 1024-D.

    profile='mtt' (default) uses 10 s, 'nsynth' 4 s, both 16 kHz mono. Profiles
    define separate spaces. Conditioned queries compare with PLAIN candidate audio
    in the same profile. Text alone is also supported; native BERT context is 512
    tokens. Short/tail windows repeat to context. Loop retrieval quality is unvalidated.
    """

    sample_rate, text_limit = 16_000, 512
    _package_module, _session_class = "tpclap_infer", "TPClapSession"
    _package_revision = TPCLAP_PACKAGE_REVISION

    def __init__(self, *, profile="mtt", cache_dir=None, local_files_only=False, model_dir=None):
        if profile not in ("mtt", "nsynth"):
            raise ValueError("profile must be 'mtt' or 'nsynth'")
        self.profile = profile
        self.maximum_s = 10.0 if profile == "mtt" else 4.0
        super().__init__(
            f"mohanli/TP-CLAP:{profile}", TPCLAP_REVISION, cache_dir, local_files_only, model_dir
        )

    def _session_options(self):
        return {**super()._session_options(), "profile": self.profile}

    def _assets(self):
        checkpoints = self._module(".checkpoints").default_checkpoints()
        return {
            self.profile: getattr(checkpoints, self.profile),
            "ced": checkpoints.ced,
            "bert": checkpoints.bert,
        }

    def _encode_conditioned(self, arrays, prompt):
        self.load()
        return _unit(
            [
                self._model.embed_conditioned(self._context(x), self.sample_rate, [prompt])[0]
                for x in arrays
            ]
        )

    def embed_conditioned_windows(
        self, arrays, sample_rate, prompts, *, window_s=None, hop_s=None, batch_size=4
    ):
        """Return per-window conditioned query vectors with actual spans.

        One literal prompt string broadcasts to every input, or supply exactly one
        prompt per input. Each prompt applies to all of that input's windows.
        Prompt content participates in the window cache identity.
        """
        clips = _clips(arrays)
        prompts = [prompts] * len(clips) if isinstance(prompts, str) else list(prompts)
        _texts(prompts)
        if len(prompts) != len(clips):
            raise ValueError("provide one prompt per audio input, or one string to broadcast")
        results = []
        for clip, prompt in zip(clips, prompts):
            results.append(
                self._audio(
                    clip,
                    sample_rate,
                    self.maximum_s if window_s is None else window_s,
                    hop_s,
                    batch_size,
                    self.padding,
                    "conditioned",
                    method_extra={
                        "inference": "serial",
                        "context_s": self.maximum_s,
                        "prompt": prompt,
                    },
                    encode=lambda arrays, padding, prompt=prompt: self._encode_conditioned(
                        arrays, prompt
                    ),
                )
            )
        method = {k: v for k, v in results[0]["method"].items() if k != "prompt"}
        return {
            "embeddings": np.concatenate([r["embeddings"] for r in results]),
            "windows": [
                {**w, "input_index": i} for i, r in enumerate(results) for w in r["windows"]
            ],
            "inputs": [r["inputs"][0] for r in results],
            "input_count": len(clips),
            "prompts": prompts,
            "space": self.space,
            "model": results[0]["model"],
            "method": {**method, "conditioning": "paired_literal_prompt"},
        }

    def embed_conditioned(self, arrays, sample_rate, prompts, *, batch_size=4):
        """Return one unit conditioned query per input; compare with plain audio.

        Complete windows, duration weighting and padding match embed_audio().
        A prompt string broadcasts; a sequence pairs one prompt with each input.
        """
        return _pool_inputs(
            self.embed_conditioned_windows(arrays, sample_rate, prompts, batch_size=batch_size)
        )
