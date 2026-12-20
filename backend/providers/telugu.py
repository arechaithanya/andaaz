import json
from pathlib import Path
from ..services.speech_quality import issue


# Group quantities with their units and the following word, without rewriting ASR tokens.
MEASURE_BOUNDARY = frozenset("""
ఒక ఒకటి రెండు మూడు నాలుగు వన్ టూ త్రీ అర పావు హాఫ్ కిలో గ్రాములు కప్పు కప్పులు కప్
స్పూన్ స్పూన్లు స్పూన్స్ టేబుల్ టీ ప్రెషర్ మీడియం one two three half cup cups spoon spoons pressure
""".split())


def load_ctc():
    from huggingface_hub import snapshot_download
    import onnxruntime as ort
    folder = Path(snapshot_download("sulabhkatiyar/indicconformer-120m-onnx", local_files_only=True,
                                    allow_patterns=["te/model.onnx", "te/vocab.json"])) / "te"
    return (ort.InferenceSession(str(folder / "model.onnx"), providers=["CPUExecutionProvider"]),
            json.loads((folder / "vocab.json").read_text(encoding="utf8")))


def review_parts(item, group, offset, tick):
    """Split tentative speech before a clear measure, retaining the parent review flag.

    Use CTC word times only. Keep damaged words isolated from a following measurement.
    """
    if (not item.get("review") or item["token_score"] < .4
            or item.get("issue") not in (None, "Malformed Telugu vowel sequence")):
        return [item]
    words = [word for _, word, _ in group]
    for i in range(4, len(words) - 2):
        if not (words[i].isdigit() or words[i] in {"ఒక", "రెండు", "మూడు", "వన్", "టూ", "త్రీ", "హాఫ్", "అర", "పావు"}):
            continue
        if words[i+1] not in {"కిలో", "గ్రాములు", "కప్పు", "కప్పులు", "కప్", "స్పూన్", "స్పూన్లు", "స్పూన్స్"}:
            continue
        if words[i-1] in MEASURE_BOUNDARY or words[i-1].isdigit() or words[i-1] in {
                "నుంచి", "వరకు", "లేదా", "నుండి", "to", "-", "–"}:
            continue
        boundary = round(offset + group[i][0] * tick, 2)
        if min(boundary - item["start"], item["end"] - boundary) < .8:
            continue
        before, after = " ".join(words[:i]), " ".join(words[i:])
        if issue(after, "te") or issue(before, "te") != item.get("issue", ""):
            continue
        measured = dict(item, text=after, start=boundary)
        measured.pop("issue", None)
        return [dict(item, text=before, end=boundary), measured]
    return [item]


def recognize(model, samples, offset):
    import numpy as np
    from faster_whisper.feature_extractor import FeatureExtractor

    session, vocab = model
    # NeMo's 16 kHz, 25 ms log-mel frontend with a 10 ms hop.
    audio = samples.copy()
    audio[1:] -= 0.97 * samples[:-1]
    windows = np.lib.stride_tricks.sliding_window_view(np.pad(audio, 256), 512)[::160]
    spectrum = np.fft.rfft(windows * np.pad(np.hanning(401)[:-1], 56))
    mel = FeatureExtractor.get_mel_filters(16000, 512, 80) @ (np.abs(spectrum).T ** 2)
    features = np.log(mel + 2**-24)
    features = (features - features.mean(1, keepdims=True)) / (features.std(1, ddof=1, keepdims=True) + 1e-5)
    logits = session.run(None, {"audio_signal": features[None].astype("float32"),
                                "length": np.array([features.shape[1]], dtype="int64")})[0][0]
    # CTC emits repeated tokens and blanks. Keep the original frame coordinates.
    ids = logits.argmax(-1)
    probs = np.exp(logits - logits.max(axis=1, keepdims=True))
    scores = 1 / probs.sum(axis=1)
    tick = len(samples) / 16000 / len(ids)
    words = []
    for frame, token in enumerate(ids):
        if token >= len(vocab) or (frame and token == ids[frame-1]):
            continue
        piece = vocab[token]
        if piece.startswith("\u2581") or not words:
            words.append([frame, "", []])
        words[-1][1] += piece.lstrip("\u2581")
        words[-1][2].append(scores[frame])
    words = [word for word in words if word[1]]
    segments = []
    first = 0
    for i, (frame, _, _) in enumerate(words):
        last = i == len(words)-1
        if not last and (words[i][1].casefold() in MEASURE_BOUNDARY or words[i][1].isdigit()):
            continue
        if not last and (frame - words[first][0]) * tick < 4 and (words[i+1][0] - frame) * tick < .8:
            continue
        group = words[first:i+1]
        text = " ".join(w[1] for w in group)
        score = float(np.mean([p for w in group for p in w[2]]))
        item = {"text": text, "start": round(offset + group[0][0]*tick, 2),
                "end": round(offset + (len(ids) if last else words[i+1][0])*tick, 2),
                "token_score": round(score, 3)}
        reason = issue(text, "te")
        # Relative token scores are uncalibrated. Mark tentative passages for review.
        if score < .65:
            item["review"] = True
        if reason or score < .4:
            item["issue"] = reason or "Low token score"
        segments.extend(review_parts(item, group, offset, tick))
        first = i + 1
    return segments


def speech_segments(model, audio, offset):
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    spans = get_speech_timestamps(audio, VadOptions(min_silence_duration_ms=550,
                                   speech_pad_ms=200, max_speech_duration_s=24))
    return [item for span in spans
            for item in recognize(model, audio[span["start"]:span["end"]], offset + span["start"]/16000)]
