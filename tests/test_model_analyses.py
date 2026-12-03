"""The optional model namespace and editable project CLI use existing analysis mechanics."""

import json
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf

from tactus.cli import main
from tactus.inputs import pool
from tactus.listen import models
from tactus.listen.models._core import _unit

ROOT = Path(__file__).parents[1]
EXAMPLE = ROOT / "examples/audio-models"


class FakeClap(models.Clap):
    def _encode_audio(self, arrays, padding):
        return _unit([[float(x.mean()), 1] for x in arrays])

    def _encode_text(self, texts):
        return _unit([[len(t), 1] for t in texts])


class FakeClap2(models.Clap2):
    _encode_audio = FakeClap._encode_audio
    _encode_text = FakeClap._encode_text


class FakeMSClap(models.MSClap):
    _encode_audio = FakeClap._encode_audio
    _encode_text = FakeClap._encode_text

    def _assets(self):
        return {}


class FakeFigma(models.Figma):
    _encode_audio = FakeClap._encode_audio
    _encode_text = FakeClap._encode_text

    def _assets(self):
        return {}


class FakeTPClap(models.TPClap):
    _encode_audio = FakeClap._encode_audio
    _encode_text = FakeClap._encode_text

    def _assets(self):
        return {}

    def _encode_conditioned(self, arrays, prompt):
        return _unit([[float(x.mean()), len(prompt)] for x in arrays])


class FakeFineLAP(models.FineLAP):
    def localize_audio(self, audio, sample_rate, phrases, *, threshold=None):
        return {
            "duration": len(audio) / sample_rate,
            "frames": [{"start": 0.0, "end": 0.1, "score": 0.7, "phrase": phrases[0]}],
            "events": [],
            "phrases": phrases,
            "threshold": threshold,
            "window_starts": [0.0],
            "semantics_version": "finelap-localization-v1",
        }


class FakeWSTAG(FakeFineLAP):
    def localize_audio(self, audio, sample_rate, phrases, *, threshold=None):
        result = super().localize_audio(audio, sample_rate, phrases, threshold=threshold)
        result.update(
            {
                "semantics_version": "wstag-localization-v1",
                "windows": [
                    {
                        "start": 0.0,
                        "input_end": len(audio) / sample_rate,
                        "scored_until": 0.08,
                        "frame_count": 2,
                    }
                ],
                "analyzed_until": 0.08,
            }
        )
        result["frames"][0]["end"] = 0.04
        return result


class FakeMuQMuLan(models.MuQMuLan):
    def _encode_audio(self, arrays, padding):
        result = np.zeros((len(arrays), 512), np.float32)
        result[:, 0] = [float(x.mean()) for x in arrays]
        result[:, 1] = 1
        return _unit(result)


class FakeSparseSteering(models.SparseSteering):
    def steer(self, reference, concept, amount=1.0):
        return {
            "embeddings": np.roll(reference["embeddings"], 1, axis=1),
            "reconstruction_embeddings": reference["embeddings"].copy(),
            "source": reference,
            "space": self.space,
            "concept": concept,
            "amount": amount,
            "method": {"zero_amount": "sae_reconstruction"},
        }


class FakeAST(models.AST):
    def _encode_audio(self, arrays, padding):
        self._model = SimpleNamespace(config=SimpleNamespace(id2label={0: "Speech", 1: "Music"}))
        return np.tile([0.2, 0.8], (len(arrays), 1))


@pytest.fixture
def work(tmp_path, monkeypatch):
    for name in ("recipes.py", "model_analyses.py", "pyproject.toml"):
        shutil.copy2(EXAMPLE / name, tmp_path / name)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TACTUS_POOL", str(tmp_path / "pool"))
    monkeypatch.delenv("TACTUS_PROJECT_ROOT", raising=False)
    monkeypatch.delenv("UV_RUN_RECURSION_DEPTH", raising=False)
    monkeypatch.setattr(models, "Clap", FakeClap)
    monkeypatch.setattr(models, "AST", FakeAST)
    monkeypatch.setattr(models, "Clap2", FakeClap2)
    monkeypatch.setattr(models, "MSClap", FakeMSClap)
    monkeypatch.setattr(models, "Figma", FakeFigma)
    monkeypatch.setattr(models, "TPClap", FakeTPClap)
    monkeypatch.setattr(models, "FineLAP", FakeFineLAP)
    monkeypatch.setattr(models, "WSTAG", FakeWSTAG)
    monkeypatch.setattr(models, "MuQMuLan", FakeMuQMuLan)
    monkeypatch.setattr(models, "SparseSteering", FakeSparseSteering)
    sf.write(tmp_path / "audio.wav", np.ones(4800, np.float32) * 0.2, 48000, subtype="FLOAT")
    sf.write(tmp_path / "reference.wav", np.ones(2400, np.float32) * 0.4, 48000, subtype="FLOAT")
    saved = {name: sys.modules.pop(name, None) for name in ("recipes", "model_analyses")}
    yield tmp_path
    for name, old in saved.items():
        sys.modules.pop(name, None)
        if old is not None:
            sys.modules[name] = old


def test_old_public_imports_are_aliases_and_model_dependencies_stay_lazy():
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
from tactus.listen.models import MERT, Clap, AST, MuQ, MuQMuLan
from tactus.embeddings import MERT as OldMERT, Clap as OldClap
from tactus.listen.analysis import CATEGORIES
assert MERT is OldMERT and Clap is OldClap
assert 'models' not in CATEGORIES
for model in (MERT(), Clap(), AST(), MuQ(), MuQMuLan()):
    assert not model.is_loaded
assert 'torch' not in sys.modules
assert 'transformers' not in sys.modules
assert 'muq' not in sys.modules
""",
        ],
        check=True,
    )


def test_ordinary_analyze_help_does_not_import_models():
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
from tactus.cli import main
try:
    main(['analyze','--help'])
except SystemExit as e:
    assert e.code == 0
assert 'tactus.listen.models' not in sys.modules
assert 'torch' not in sys.modules
""",
        ],
        check=True,
        capture_output=True,
    )


def test_model_extras_layer_muq_and_retain_the_original_install_alias():
    extras = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"][
        "optional-dependencies"
    ]
    assert not any(r.startswith("muq") for r in extras["models"])
    assert extras["muq"][:2] == ["tactus[models]", "muq==0.1.0"]
    assert any(r.startswith("steerable-retrieval @ git+") for r in extras["muq"])
    assert not any(r.startswith("steerable-retrieval") for r in extras["models"])
    assert extras["embeddings"] == ["tactus[models]"]
    assert extras["finelap"] == ["tactus[models]"]
    assert not any(r.startswith("torchcodec") for group in extras.values() for r in group)
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    assert not any(p["name"] == "torchcodec" for p in lock["package"])


@pytest.mark.parametrize("command", ["listen", "analyze"])
def test_registered_vectors_use_nested_array_attachments_and_input_provenance(
    work, capsys, command
):
    assert main([command, "models", "vectors", "audio.wav", "--offline", "--out", "vectors"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["analysis"] == "models.vectors"
    assert report["params"]["offline"] is True
    result = report["result"]
    assert result["embeddings"]["shape"] == [1, 2]
    assert "windows" not in result
    assert result["method"]["granularity"] == "input"
    assert report["input_sha256"]
    assert report["provenance"]["inventory"]["source_files"]["model_analyses.py"]
    with np.load(result["embeddings"]["file"]) as arrays:
        np.testing.assert_allclose(np.linalg.norm(arrays[result["embeddings"]["key"]], axis=1), 1)


@pytest.mark.parametrize("operation", ["rank", "describe"])
def test_editable_recipes_register_without_builtin_commands(work, capsys, operation):
    assert (
        main(
            [
                "analyze",
                "models",
                operation,
                "audio.wav",
                "--descriptions",
                '["piano", "a snare drum"]',
                "--offline",
                "--out",
                operation,
            ]
        )
        == 0
    )
    report = json.loads(capsys.readouterr().out)
    assert report["params"]["descriptions"] == ["piano", "a snare drum"]
    assert report["provenance"]["callable"]["callable"] == f"model_analyses:{operation}"
    if operation == "describe":
        assert report["result"]["classes"][0]["label"] == "Music"
        assert report["result"]["matching"]["audio"]["embeddings"]["shape"] == [1, 2]
    else:
        assert report["result"]["cosine"]["shape"] == [1, 2]


def test_reference_material_is_recorded_by_existing_analyze_attribution(work, capsys):
    digest = pool.put(work / "reference.wav")
    ref = "sha256:" + digest
    assert (
        main(
            [
                "analyze",
                "models",
                "compare",
                "audio.wav",
                "--reference",
                ref,
                "--offline",
                "--out",
                "comparison",
            ]
        )
        == 0
    )
    report = json.loads(capsys.readouterr().out)
    assert report["result"]["reference_ref"] == ref
    assert {"ref": ref} in report["provenance"]["inputs"]["materials"]
    assert report["result"]["audio"]["embeddings"]["shape"] == [2, 2]
    assert report["result"]["cosine"]["shape"] == [1]


def test_reference_paths_do_not_silently_bypass_declared_materials(work, capsys):
    assert (
        main(
            [
                "analyze",
                "models",
                "compare",
                "audio.wav",
                "--reference",
                "reference.wav",
                "--offline",
                "--out",
                "bad",
            ]
        )
        != 0
    )
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "error"
    assert "sha256" in report["error"]["message"]


def test_text_recipes_reject_audio_only_models_before_loading_weights(work, capsys):
    assert (
        main(
            [
                "analyze",
                "models",
                "rank",
                "audio.wav",
                "--encoder",
                "mert",
                "--descriptions",
                '["piano"]',
                "--out",
                "bad",
            ]
        )
        != 0
    )
    report = json.loads(capsys.readouterr().out)
    assert "no shared text features" in report["error"]["message"]


@pytest.mark.parametrize(
    "encoder", ["clap2", "clap2-xxs", "clap2-xs", "clap2-s", "clap2-m", "clap2-l"]
)
def test_clap2_example_ranking_uses_selected_checkpoint(work, capsys, encoder):
    assert (
        main(
            [
                "analyze",
                "models",
                "rank",
                "audio.wav",
                "--encoder",
                encoder,
                "--descriptions",
                '["piano", "a drum loop"]',
                "--offline",
                "--out",
                "rank",
            ]
        )
        == 0
    )
    report = json.loads(capsys.readouterr().out)
    assert report["params"]["encoder"] == encoder
    result = report["result"]
    assert result["cosine"]["shape"] == [1, 2]
    assert "clap2-" in result["audio"]["model"]["model_id"]
    assert result["audio"]["space"] == result["text"]["space"]


@pytest.mark.parametrize("encoder", ["msclap", "tpclap-mtt", "tpclap-nsynth", "figma"])
def test_new_session_encoders_use_existing_rank_cli(work, capsys, encoder):
    assert (
        main(
            [
                "analyze",
                "models",
                "rank",
                "audio.wav",
                "--encoder",
                encoder,
                "--descriptions",
                '["piano", "a drum loop"]',
                "--offline",
                "--out",
                "rank",
            ]
        )
        == 0
    )
    r = json.loads(capsys.readouterr().out)
    assert r["result"]["cosine"]["shape"] == [1, 2]
    assert r["result"]["audio"]["space"] == r["result"]["text"]["space"]


def test_conditioned_cli_records_reference_prompt_and_plain_candidate(work, capsys):
    ref = "sha256:" + pool.put(work / "reference.wav")
    assert (
        main(
            [
                "analyze",
                "models",
                "conditioned",
                "audio.wav",
                "--reference",
                ref,
                "--prompt",
                "What instrument is playing?",
                "--offline",
                "--out",
                "conditioned",
            ]
        )
        == 0
    )
    r = json.loads(capsys.readouterr().out)
    assert r["result"]["reference_ref"] == ref
    assert r["result"]["query"]["prompts"] == ["What instrument is playing?"]
    assert r["result"]["cosine"]["shape"] == [1]
    assert r["result"]["audio"]["method"]["operation"] == "embed"
    assert {"ref": ref} in r["provenance"]["inputs"]["materials"]


def test_localize_cli_preserves_input_relative_results_and_no_default_threshold(work, capsys):
    assert (
        main(
            [
                "analyze",
                "models",
                "localize",
                "audio.wav",
                "--phrases",
                '["a siren"]',
                "--offline",
                "--out",
                "localize",
            ]
        )
        == 0
    )
    r = json.loads(capsys.readouterr().out)
    assert r["result"]["duration"] == 0.1
    assert r["result"]["threshold"] is None and r["result"]["events"] == []
    assert r["input_sha256"]
    assert r["provenance"]["callable"]["callable"] == "model_analyses:localize"


@pytest.mark.parametrize("amount", [-1.0, 0.0, 1.0])
def test_steer_cli_records_material_concept_amount_and_both_baselines(work, capsys, amount):
    ref = "sha256:" + pool.put(work / "reference.wav")
    assert (
        main(
            [
                "analyze",
                "models",
                "steer",
                "audio.wav",
                "--reference",
                ref,
                "--concept",
                "piano",
                "--amount",
                str(amount),
                "--offline",
                "--out",
                "steered",
            ]
        )
        == 0
    )
    report = json.loads(capsys.readouterr().out)
    assert report["analysis"] == "models.steer"
    assert {"ref": ref} in report["provenance"]["inputs"]["materials"]
    result = report["result"]
    assert result["reference_ref"] == ref
    assert result["query"]["amount"] == amount
    assert result["query"]["concept"] == "piano"
    assert result["query"]["embeddings"]["shape"] == [1, 512]
    for name in ("cosine", "source_cosine", "reconstruction_cosine"):
        assert result[name]["shape"] == [1]
    assert result["query"]["method"]["zero_amount"] == "sae_reconstruction"


def test_steer_cli_requires_declared_reference_material(work, capsys):
    assert (
        main(
            [
                "analyze",
                "models",
                "steer",
                "audio.wav",
                "--reference",
                "reference.wav",
                "--concept",
                "piano",
                "--out",
                "bad-steering",
            ]
        )
        != 0
    )
    report = json.loads(capsys.readouterr().out)
    assert "sha256" in report["error"]["message"]


@pytest.mark.parametrize("command", ["listen", "analyze"])
def test_wstag_localizer_cli_keeps_native_windows_and_scored_coverage(work, capsys, command):
    assert (
        main(
            [
                command,
                "models",
                "localize",
                "audio.wav",
                "--localizer",
                "wstag",
                "--phrases",
                '["a dog is barking"]',
                "--offline",
                "--out",
                "wstag-result",
            ]
        )
        == 0
    )
    report = json.loads(capsys.readouterr().out)
    assert report["params"]["localizer"] == "wstag"
    result = report["result"]
    assert result["semantics_version"] == "wstag-localization-v1"
    assert result["analyzed_until"] == result["windows"][0]["scored_until"] == 0.08
    assert result["frames"][0]["end"] == 0.04
    assert result["events"] == [] and result["threshold"] is None
    assert report["input_sha256"]


def test_unknown_localizer_does_not_fall_back_to_finelap(work, capsys):
    assert (
        main(
            [
                "listen",
                "models",
                "localize",
                "audio.wav",
                "--localizer",
                "unknown",
                "--phrases",
                '["dog"]',
                "--out",
                "bad-localizer",
            ]
        )
        != 0
    )
    report = json.loads(capsys.readouterr().out)
    assert "choose finelap or wstag" in report["error"]["message"]
