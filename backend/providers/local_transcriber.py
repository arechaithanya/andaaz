from itertools import chain

from .base import Transcriber
from ..config import WHISPER_MODEL

SAMPLE_RATE = 16000
CHUNK_SECONDS = 300


def audio_chunks(path):
    """Yield bounded mono float32 windows and their offsets in seconds."""
    try:
        import av
        import numpy as np
    except ImportError as exc:
        raise RuntimeError("Install requirements-media.txt for audio decoding.") from exc

    resampler = av.audio.resampler.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
    size = CHUNK_SECONDS * SAMPLE_RATE
    buffer = np.empty(size, dtype=np.float32)
    used = offset = 0
    try:
        with av.open(str(path), mode="r") as container:
            if not container.streams.audio:
                raise RuntimeError("The recording has no audio track.")
            for frame in chain(container.decode(audio=0), [None]):
                if frame is not None:
                    frame.pts = None
                for output in resampler.resample(frame):
                    samples = output.to_ndarray().reshape(-1)
                    while len(samples):
                        n = min(size - used, len(samples))
                        buffer[used:used+n] = samples[:n]
                        samples = samples[n:]
                        used += n
                        if used == size:
                            yield offset, buffer / 32768.0
                            offset += CHUNK_SECONDS
                            used = 0
    except (av.error.FFmpegError, ValueError, OSError) as exc:
        raise RuntimeError("Could not decode audio. Check for corruption or convert to WAV.") from exc
    if used:
        yield offset, buffer[:used] / 32768.0
    elif not offset:
        raise RuntimeError("The audio track is empty.")


def decode_for_whisper(path):
    import numpy as np
    return np.concatenate([audio for _, audio in audio_chunks(path)])


def timed_segments(segments, offset):
    return [{"start": round(s.start + offset, 2), "end": round(s.end + offset, 2),
             "text": s.text.strip()} for s in segments if s.text.strip()]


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
        """Translate speech directly into English with recording-relative timestamps."""
        if model is None:
            model = self._load_model()
        items = []
        windows = audio_chunks(path) if audio is None else [(0, audio)]
        for offset, samples in windows:
            try:
                segments, _ = model.transcribe(samples, language=None if language == "auto" else language,
                                               task="translate", vad_filter=True, beam_size=5)
                items.extend(timed_segments(segments, offset))
            except Exception as exc:
                raise RuntimeError(f"English translation failed ({type(exc).__name__}).") from exc
        if not items:
            raise RuntimeError("No English speech translation was produced.")
        return {"english_transcript": " ".join(s["text"] for s in items), "english_segments": items}

    @staticmethod
    def _windows(path, warnings):
        try:
            yield from audio_chunks(path)
        except RuntimeError as exc:
            warnings.append(f"{exc} Decoding stopped before the end of the recording.")

    def transcribe(self, path, language):
        model = None
        original, english, warnings = [], [], []
        detected = None if language == "auto" else language
        for offset, audio in self._windows(path, warnings):
            if model is None:
                model = self._load_model()
            try:
                segments, info = model.transcribe(audio, language=detected, vad_filter=True)
                items = timed_segments(segments, offset)
            except Exception as exc:
                warnings.append(f"Speech transcription failed at {offset}s ({type(exc).__name__}).")
                continue
            if not items:
                continue
            detected = detected or info.language
            original.extend(items)
            if detected == "en":
                english.extend(items)
                continue
            try:
                translated = self.translate_english(path, detected, model=model, audio=audio)
            except RuntimeError:
                warnings.append(f"English translation unavailable for the section starting at {offset}s.")
                continue
            for segment in translated["english_segments"]:
                for key in ("start", "end"):
                    segment[key] = round(segment[key] + offset, 2)
                english.append(segment)
        if not original:
            raise RuntimeError(warnings[0] if warnings else "No speech was detected. Try a clearer recording or demo mode.")
        return {
            "text": " ".join(s["text"] for s in original), "language": detected,
            "segments": original, "demo": False, "warnings": warnings,
            "english_transcript": " ".join(s["text"] for s in english), "english_segments": english,
        }
