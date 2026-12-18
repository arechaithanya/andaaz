from .base import Transcriber
from ..config import WHISPER_MODEL

def decode_for_whisper(path):
    """Decode to mono 16 kHz float32 without relying on Whisper's PyAV API."""
    import av
    import numpy as np

    resampler = av.audio.resampler.AudioResampler(format="s16", layout="mono", rate=16000)
    chunks = []
    try:
        with av.open(str(path), mode="r") as container:
            if not container.streams.audio:
                raise RuntimeError("The recording has no audio track.")
            for frame in container.decode(audio=0):
                frame.pts = None
                for output in resampler.resample(frame):
                    chunks.append(output.to_ndarray().reshape(-1))
            for output in resampler.resample(None):
                chunks.append(output.to_ndarray().reshape(-1))
    except (av.error.FFmpegError, ValueError) as exc:
        raise RuntimeError("Could not decode the audio. Try a valid WAV, MP3 or MP4 recording.") from exc
    if not chunks:
        raise RuntimeError("The audio track is empty.")
    return np.concatenate(chunks).astype(np.float32) / 32768.0

class LocalTranscriber(Transcriber):
    def _load_model(self):
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise RuntimeError("Faster-Whisper is not installed. Install requirements-media.txt or retry in demo mode.") from exc
        try:
            model = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")
        except Exception as exc:
            raise RuntimeError("Could not load the speech model. Check internet access for the initial model download and retry.") from exc
        return model

    def translate_english(self, path, language, model=None, audio=None):
        """Translate speech directly into English, preserving its own timestamps."""
        if model is None:
            model = self._load_model()
        if audio is None:
            audio = decode_for_whisper(path)
        try:
            segments, _ = model.transcribe(audio, language=None if language == "auto" else language, task="translate", vad_filter=True, beam_size=5)
            items = [{"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()} for s in segments if s.text.strip()]
        except Exception as exc:
            raise RuntimeError(f"English translation failed ({type(exc).__name__}).") from exc
        if not items:
            raise RuntimeError("No English speech translation was produced.")
        return {"english_transcript": " ".join(s["text"] for s in items), "english_segments": items}

    def transcribe(self, path, language):
        model = self._load_model()
        audio = decode_for_whisper(path)
        try:
            segments, info = model.transcribe(audio, language=None if language == "auto" else language, vad_filter=True)
            items = [{"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()} for s in segments]
        except Exception as exc:
            raise RuntimeError(f"Speech transcription failed ({type(exc).__name__}). Retry with a clearer recording.") from exc
        if not items:
            raise RuntimeError("No speech was detected. Try a clearer recording or demo mode.")
        text = " ".join(s["text"] for s in items)
        result = {"text": text, "language": info.language, "segments": items, "demo": False}
        if info.language == "en":
            result.update(english_transcript=text, english_segments=items)
        else:
            try:
                result.update(self.translate_english(path, info.language, model=model, audio=audio))
            except RuntimeError:
                result.update(english_transcript="", english_segments=[])
        return result
