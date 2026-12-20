from itertools import chain
import logging

from .base import Transcriber
from ..config import WHISPER_MODEL, TELUGU_MODEL
from ..services.speech_quality import issue
from .text_translation import translate_telugu
from .telugu import load_ctc, speech_segments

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
        ctc = None
        attempted_ctc = False
        windows = self._windows(path, warnings)
        if detected == "hi":
            windows = ((offset + i / SAMPLE_RATE, audio[i:i + 15 * SAMPLE_RATE])
                       for offset, audio in windows for i in range(0, len(audio), 15 * SAMPLE_RATE))
        for offset, audio in windows:
            if model is None and (detected != "te" or TELUGU_MODEL != "indicconformer"):
                model = self._load_model()
            try:
                if detected is None and hasattr(model, "detect_language"):
                    code, probability, _ = model.detect_language(audio=audio, vad_filter=True)
                    if code == "te" and probability >= .5:
                        detected = code
                if detected == "te" and not attempted_ctc and TELUGU_MODEL == "indicconformer":
                    attempted_ctc = True
                    try:
                        ctc = load_ctc()
                        logging.getLogger("andaaz.speech").info("IndicConformer loaded")
                    except Exception:
                        warnings.append("IndicConformer unavailable. Verify the fallback Telugu transcript.")
                if ctc is not None:
                    try:
                        items = speech_segments(ctc, audio, offset)
                    except Exception:
                        ctc = None
                        warnings.append("Telugu decoder failed. Using Faster-Whisper.")
                if ctc is None:
                    if model is None:
                        model = self._load_model()
                    if detected == "te" and "te" not in getattr(model, "supported_languages", ["te"]):
                        raise RuntimeError("Select a multilingual Whisper model for Telugu.")
                    options = {"vad_filter": True, "beam_size": 5}
                    if detected in {"te", "hi"}:
                        options.update(task="transcribe", temperature=0, condition_on_previous_text=False,
                                       no_repeat_ngram_size=6,
                                       vad_parameters={"min_silence_duration_ms": 500, "speech_pad_ms": 240})
                    segments, info = model.transcribe(audio, language=detected, **options)
                    logging.getLogger("andaaz.speech").info("Faster-Whisper transcription")
                    items = []
                    for segment in segments:
                        if not segment.text.strip():
                            continue
                        item = timed_segments([segment], offset)[0]
                        reason = issue(item["text"], detected or info.language)
                        if getattr(segment, "avg_logprob", 0) < -1 or getattr(segment, "no_speech_prob", 0) > .7:
                            reason = "Low acoustic confidence"
                        if reason:
                            item["issue"] = reason
                        items.append(item)
            except Exception as exc:
                warnings.append(f"Speech transcription failed at {offset}s ({type(exc).__name__}).")
                continue
            if not items:
                continue
            if not detected:
                detected = info.language
            original.extend(items)
            if detected == "te":
                continue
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
        if detected == "te":
            # Assess the whole recording, including when speech spans several windows.
            english, warning = translate_telugu(original)
            if warning:
                warnings.append(warning)
        return {
            "text": " ".join(s["text"] for s in original), "language": detected,
            "segments": original, "demo": False, "warnings": warnings,
            "english_transcript": " ".join(s["text"] for s in english), "english_segments": english,
        }
