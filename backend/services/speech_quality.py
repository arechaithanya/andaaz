"""Source-language quality checks shared by transcription, review and translation."""
import re


BOIL_WATER = frozenset({"నీళ్ళు మరిగించండి", "నీళ్లు మరిగించండి", "నీటిని మరిగించండి"})
AI_REVIEW_NOTE = "Telugu speech needs manual review. AI speech analysis skipped."


def repeated(text):
    words = re.findall(r"[^\s,.!?]+", text.casefold())
    for size in range(1, min(6, len(words) // 3) + 1):
        for i in range(len(words) - size * 3 + 1):
            if words[i:i+size] * 3 == words[i:i+size*3]:
                return True
    return False


def issue(text, language):
    if "\ufffd" in text:
        return "Unreadable character (U+FFFD). Verify the original audio"
    if re.search(r"\[(?:unclear|inaudible|verify against audio|unreadable)\]", text, re.I):
        return "Speech marked for manual verification"
    if not text.strip() or repeated(text):
        return "Empty or repetitive speech"
    if language.split("-")[0] == "te":
        # A dependent vowel cannot directly follow a Telugu vowel sign or virama.
        if re.search(r"[\u0c3e-\u0c4d][\u0c3e-\u0c44\u0c46-\u0c48\u0c4a-\u0c4c]", text):
            return "Malformed Telugu vowel sequence"
        letters = [c for c in text if c.isalpha()]
        if not letters or sum('\u0c00' <= c <= '\u0c7f' for c in letters) < len(letters) * .35:
            return "Expected Telugu script"
    return ""


def segment_issue(segment, text, language):
    # Reassess corrections without inheriting the original decoder's flags.
    reason = issue(text, language)
    if reason or text != segment.get("text"):
        return reason
    if segment.get("issue"):
        return segment["issue"]
    if language.startswith("te"):
        seconds = segment.get("end", 0) - segment.get("start", 0)
        if seconds >= 20 and len(text.split()) < seconds:
            return "Sparse speech over a long interval"
    return ""


def severe_telugu(segments, lines, bad):
    """Account for uneven decoder windows. Scores are review signals, not probabilities."""
    if not segments:
        return False
    total = unreliable = damaged = 0
    for segment, text, reason in zip(segments, lines, bad):
        seconds = max(0, segment.get("end", 0) - segment.get("start", 0))
        total += seconds
        if reason or (segment.get("review") and text == segment["text"]):
            unreliable += seconds
        if reason:
            damaged += seconds
    return total > 0 and (damaged >= .45 * total or unreliable >= .75 * total)


def cooking_cue(text):
    # Only route source text with explicit operations or measures. No word substitution.
    return bool(re.search(
        r"వేయాలి|వేయండి|వేసుకో|కలపండి|కలపాలి|ఉడికించ|మరిగించ|తరగాలి|వేయించ|"
        r"కడిగి|కడగండి|చేర్చండి|కప్పు|స్పూన్|కిలో|గ్రాము|విజిల్|విసిల్|నిమిష|"
        r"\b(?:add|boil|stir|cook|mix|cups?|spoons?|minutes?)\b", text, re.I))


def translation_risk(source, translated):
    if not translated or "\ufffd" in translated or repeated(translated) or not re.search("[a-z]", translated, re.I):
        return True
    if len(translated.split()) > 4 * len(source.split()) + 4:
        return True
    if re.search(r"\b(?:tablespoons?|teaspoons?|tbsp|tsp)\b", translated, re.I) and not re.search(
            r"టేబుల్|టీ స్పూన్|tablespoon|teaspoon", source, re.I):
        return True
    # Reject changes between incompatible cooking units even if digits are unchanged.
    for source_units, target_units in [
        (r"కప్పు", r"\bcups?\b"), (r"స్పూన్", r"\b(?:table|tea)?spoons?\b"),
        (r"నిమిష", r"\bminutes?\b"), (r"కిలో", r"\b(?:kg|kilograms?|kilos?)\b"),
    ]:
        if re.search(source_units, source) and not re.search(target_units, translated, re.I):
            return True
    # Preserve code-switched names. Do not accept reordered numeric evidence.
    if any(not re.search(r"\b" + word + r"\b", translated, re.I)
           for word in re.findall(r"[a-zA-Z]+", source)):
        return True
    # A translation may spell out a number, but it must not change the amount.
    words = {"వన్":"1", "టూ":"2", "త్రీ":"3", "ఒక":"1", "ఒకటి":"1", "రెండు":"2",
             "మూడు":"3", "అర":"0.5", "హాఫ్":"0.5", "one":"1", "two":"2", "three":"3", "half":"0.5"}
    def numeric(text):
        return " ".join(words.get(w, w) for w in text.casefold().replace(",", " ").strip(".").split())
    source, translated = numeric(source), numeric(translated)
    numbers = r"\d+(?:[./]\d+)?"
    return re.findall(numbers, source) != re.findall(numbers, translated)
