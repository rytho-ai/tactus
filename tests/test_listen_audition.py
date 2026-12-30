"""Exercise the public listening interface and decode its standalone WAV payloads."""

import io
import wave
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from tactus import export, listen, runtime


def decode(payload, rate):
    assert isinstance(payload, bytes)
    assert int.from_bytes(payload[4:8], "little") == len(payload) - 8
    with wave.open(io.BytesIO(payload)) as wav:
        assert wav.getsampwidth() == 3
        assert wav.getframerate() == rate
        frames = wav.getnframes()
        assert frames > 0
        assert len(wav.readframes(frames)) == 3 * frames * wav.getnchannels()
    return sf.read(io.BytesIO(payload))[0]


def test_audition_preserves_monitor_levels_and_both_ears():
    stereo = np.array([[0.5, 0], [0, 0.25], [0.25, 0.25]])
    monitor = listen.views.side(stereo, 48000)
    payload = listen.audition(monitor, 48000)
    np.testing.assert_array_equal(decode(payload, 48000), [[0.25, 0.25], [-0.125, -0.125], [0, 0]])


def test_audition_file_and_array_agree_at_half_frame_boundaries(tmp_path):
    audio = np.array([0.25, -0.5, 0.125, 0.0])
    path = tmp_path / "audio.wav"
    sf.write(path, audio, 8000, subtype="FLOAT")
    interval = [0.5 / 8000, 2.5 / 8000]
    payload = listen.audition(path, range=interval)
    assert payload == listen.audition(audio, 8000, range=interval)
    np.testing.assert_array_equal(decode(payload, 8000), [-0.5, 0.125])
    np.testing.assert_array_equal(decode(listen.audition(str(path)), 8000), audio)


def test_audition_run_matches_saved_excerpt_and_verifies_each_listen(tmp_path):
    song = tmp_path / "song.py"
    song.write_text(
        "import numpy as np\n"
        "def render():\n"
        "    drums = np.tile([0.25, 0.5, -0.125, 0], 2000)\n"
        "    return {'sample_rate': 8000, 'outputs': {'drums': drums, 'mix': -drums}}\n"
    )
    run = tmp_path / "run"
    runtime.run(song, out=run)
    interval = [0.5, 1.5]
    saved = export.excerpt(run, out=tmp_path / "excerpt", outputs=["drums"], range=interval)
    expected = Path(saved["outputs"]["drums"]).read_bytes()
    assert listen.audition(run, output="drums", range=interval) == expected
    assert listen.audition(run, output="drums", range=[0.5, None]) == expected
    assert listen.audition(tmp_path / "excerpt", output="drums") == expected

    with pytest.raises(ValueError, match="unknown output"):
        listen.audition(run, output="missing")

    # Alter a sample outside the requested passage after a successful listen.
    drums = next(run.glob("drums-*.wav"))
    data = bytearray(drums.read_bytes())
    data[100] ^= 1
    drums.write_bytes(data)
    with pytest.raises(runtime.RunError, match="hash mismatch"):
        listen.audition(run, output="drums", range=interval)


@pytest.mark.parametrize("rate", [None, 0, -1, 8000.5, True])
def test_arrays_require_a_sample_rate(rate):
    with pytest.raises(ValueError, match="sample_rate"):
        listen.audition(np.zeros(10), rate)


def test_reject_incompatible_source_options(tmp_path):
    path = tmp_path / "clip.wav"
    sf.write(path, np.zeros(10), 8000)
    with pytest.raises(ValueError, match="sample_rate"):
        listen.audition(path, 16000)
    with pytest.raises(ValueError, match="output"):
        listen.audition(path, output="drums")
    with pytest.raises(ValueError, match="output"):
        listen.audition(np.zeros(10), 8000, output="drums")
    with pytest.raises(ValueError, match="output"):
        listen.audition(tmp_path)


@pytest.mark.parametrize("interval", [[-1, 0.1], [0, 0], [0, np.nan], [0, 1e-8], [1, 2]])
def test_no_empty_or_invalid_passages(tmp_path, interval):
    path = tmp_path / "clip.wav"
    sf.write(path, np.zeros(10), 8000)
    for source, rate in [(path, None), (np.zeros(10), 8000)]:
        with pytest.raises(ValueError, match="range"):
            listen.audition(source, rate, range=interval)


def test_pcm24_clips_only_the_returned_audio():
    source = np.array([1.5, -1.5, 0.125])
    payload = listen.audition(source, 44100)
    np.testing.assert_array_equal(decode(payload, 44100), [1 - 2**-23, -1, 0.125])
    np.testing.assert_array_equal(source, [1.5, -1.5, 0.125])


@pytest.mark.parametrize("audio", [np.ones((3, 4)), np.array([np.nan]), np.array([1j])])
def test_reject_unrepresentable_audio(audio):
    with pytest.raises(ValueError, match="audio"):
        listen.audition(audio, 48000)
