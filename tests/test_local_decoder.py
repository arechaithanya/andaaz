import wave

import pytest

def test_decode_mono_wave(tmp_path):
    pytest.importorskip("av")
    np = pytest.importorskip("numpy")
    from backend.providers.local_transcriber import decode_for_whisper

    path = tmp_path / "speech.wav"
    source = np.full(16000, 8192, dtype="<i2")
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(16000)
        f.writeframes(source.tobytes())

    audio = decode_for_whisper(path)
    assert audio.dtype == np.float32
    assert audio.shape == (16000,)
    assert np.allclose(audio, 0.25)

def test_english_translation_payload():
    from types import SimpleNamespace
    from backend.providers.local_transcriber import LocalTranscriber

    class FakeModel:
        def transcribe(self, audio, **kwargs):
            assert kwargs["task"] == "translate"
            assert kwargs["language"] == "hi"
            return iter([SimpleNamespace(start=0, end=2, text=" Add chickpeas. ")]), None

    result = LocalTranscriber().translate_english("unused", "hi", model=FakeModel(), audio=[0])
    assert result["english_transcript"] == "Add chickpeas."
    assert result["english_segments"][0]["end"] == 2
