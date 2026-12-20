"""Offline, segment-aligned translation. Never send private transcripts to a remote API."""
import re
from functools import lru_cache
from pathlib import Path

from ..services.speech_quality import BOIL_WATER, cooking_cue, segment_issue, severe_telugu, translation_risk

MODEL = "JustFrederik/nllb-200-distilled-600M-ct2-int8"
FILES = ["model.bin", "config.json", "shared_vocabulary.txt", "sentencepiece.bpe.model"]
UNCLEAR = "[Unclear - verify original]"


@lru_cache(maxsize=1)
def load_translator():
    import ctranslate2
    import sentencepiece
    from huggingface_hub import snapshot_download
    path = Path(snapshot_download(MODEL, local_files_only=True, allow_patterns=FILES))
    tokenizer = sentencepiece.SentencePieceProcessor(model_file=str(path / "sentencepiece.bpe.model"))
    return tokenizer, ctranslate2.Translator(str(path), device="cpu", compute_type="int8")


def literal_instruction(text):
    """Translate only complete, unambiguous constructions. Copy ingredient names verbatim."""
    text = text.strip().rstrip(".।!")
    if text in BOIL_WATER:
        return "Boil the water."
    count = r"(\d+(?:[./]\d+)?|ఒక|రెండు|మూడు|వన్|టూ|త్రీ)"
    number = {"ఒక":"one", "రెండు":"two", "మూడు":"three", "వన్":"one", "టూ":"two", "త్రీ":"three"}
    cooker = re.fullmatch(r"(?:ప్రెషర్ కుక్కర్(?:లో| లో) )?" + count +
                          r" (?:విజిల్స్|విసిల్స్|విజిల్|whistles?) వచ్చే వరకు ఉడికించ(?:ాలి|ండి)", text)
    if cooker:
        n = number.get(cooker[1], cooker[1])
        return f"Pressure cook for {n} whistle{'s' if n not in ('1', 'one') else ''}."
    measured = re.fullmatch(count + r" (కప్పు|కప్పులు|స్పూన్|స్పూన్లు|స్పూన్స్) ([a-zA-Z]+(?: [a-zA-Z]+){0,2}) (వేయాలి|వేయండి|కలపండి)", text)
    if measured:
        n = number.get(measured[1], measured[1])
        unit = "cup" if measured[2].startswith("కప్పు") else "spoon"
        verb = "Mix in" if measured[4] == "కలపండి" else "Add"
        return f"{verb} {n} {unit}{'s' if n not in ('1', 'one') else ''} of {measured[3]}."
    return ""


def translate_text(text):
    literal = literal_instruction(text)
    if literal:
        return literal
    tokenizer, translator = load_translator()
    tokens = tokenizer.encode(text, out_type=str)
    if len(tokens) > 450:
        return ""
    result = translator.translate_batch(
        [["tel_Telu", *tokens, "</s>"]], target_prefix=[["eng_Latn"]],
        beam_size=4, max_decoding_length=512, no_repeat_ngram_size=4,
    )[0]
    english = tokenizer.decode(result.hypotheses[0][1:]).strip()
    if translation_risk(text, english):
        return ""
    # Reject semantic drift conservatively. A round trip is a guard, not proof of accuracy.
    from difflib import SequenceMatcher
    reverse = translator.translate_batch(
        [["eng_Latn", *tokenizer.encode(english, out_type=str), "</s>"]],
        target_prefix=[["tel_Telu"]], beam_size=3, max_decoding_length=512,
    )[0]
    back = tokenizer.decode(reverse.hypotheses[0][1:])
    return english if SequenceMatcher(None, text, back).ratio() >= .7 else ""


def literal_measures(text):
    """Offer literal unit glosses only, never attach an inferred ingredient."""
    terms = {"వన్": "one", "ఒక": "one", "రెండు": "two", "టూ": "two", "త్రీ": "three",
             "మూడు": "three", "హాఫ్": "half", "అర": "half", "స్పూన్": "spoon",
             "స్పూన్స్": "spoons", "స్పూన్లు": "spoons", "కిలో": "kilogram",
             "కప్పులు": "cups", "కప్పు": "cup", "గ్రాములు": "grams", "నిమిషాలు": "minutes"}
    words = re.findall(r"[^ ,.!?]+", text)
    matches = []
    for a, b in zip(words, words[1:]):
        if (a.isdigit() or terms.get(a) in {"one", "two", "three", "half"}) and terms.get(b) in {
                "spoon", "spoons", "kilogram", "cup", "cups", "grams", "minutes"}:
            matches.append(f"{terms.get(a, a)} {terms[b]} ({a} {b})")
    return UNCLEAR + (" Possible measures: " + ", ".join(matches) if matches else "")


def translate_telugu(segments):
    output = []
    unavailable = False
    segments = list(segments)
    lines = [item["text"] for item in segments]
    reasons = [segment_issue(item, item["text"], "te") for item in segments]
    poor = severe_telugu(segments, lines, reasons)
    for item, reason in zip(segments, reasons):
        source = item["text"]
        english = ""
        literal = literal_instruction(source) if not reason else ""
        if not reason and not item.get("review") and (literal or (not poor and cooking_cue(source))):
            try:
                english = translate_text(source)
            except Exception:
                unavailable = True
        uncertain = translation_risk(source, english)
        fallback = UNCLEAR if reason else literal_measures(source)
        output.append({"start": item["start"], "end": item["end"],
                       "text": fallback if uncertain else english, "uncertain": uncertain or not literal})
    warning = ""
    if any(s["text"].startswith(UNCLEAR) for s in output):
        warning = "Some translations were withheld. Verify the original."
    elif any(s["uncertain"] for s in output):
        warning = "Machine translation requires review against the original."
    if unavailable:
        warning = "Some Telugu translations unavailable. Check the local translation model."
    return output, warning
