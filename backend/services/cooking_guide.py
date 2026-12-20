"""Join nearby pictures and speech without treating proximity as proof."""
import math
import re

from .hindi import NEGATIVE
from .speech_quality import issue

VAGUE = re.compile(r"थो(?:ड़|ड|ड़)[ाी]|चुटकी|अंदाज|thod[ai]|thori|a little|a bit|pinch|handful|some |కొంచెం", re.I)
CUE = re.compile(r"जब तक|रंग|सुनहर|गाढ़|नरम|भून|until|golden|glossy|thicken|soft|before|वरना|వరకు", re.I)
ACTION = re.compile(r"डाल|मिला|पका|भून|कद्दूकस|काट|उबाल|चलात|गरम|छील|दें|\b(?:daal|bhun|add|pour|stir|mix|grate|fry|cook|simmer|boil)|వేయ|కలప|ఉడిక", re.I)
ADD = re.compile(r"डाल|\b(?:daal|add|pour)|వేయ", re.I)


def phrases(recipe):
    yield from timed_phrases(recipe.segments, recipe.mode, recipe.corrections)


def timed_phrases(segments, mode, corrections=()):
    """Keep word indices for Transcribe and segment indices for local speech."""
    current = None
    for i, row in enumerate(segments):
        start, end = row.get("start"), row.get("end")
        if not all(isinstance(t, (int, float)) and math.isfinite(t) for t in (start, end)) or not 0 <= start <= end:
            continue
        text = corrections[i] if corrections else row["text"]
        if current and (mode != "aws" or start - current["end"] > 1.2
                        or end - current["start"] > 10 or row.get("speaker") != current["speaker"]
                        or current["quote"].endswith((".", "!", "?", "।", ";"))):
            yield current
            current = None
        if current is None:
            current = dict(start=start, end=end, quote=text, source=i, speaker=row.get("speaker"))
        else:
            current.update(end=end, quote=current["quote"] + " " + text)
    if current:
        yield current


def targets(segments, mode):
    if mode == "demo":
        return []
    priorities = [[], [], []]
    for p in timed_phrases(segments, mode):
        text = p["quote"]
        middle = round((p["start"] + p["end"]) / 2, 3)
        if VAGUE.search(text):
            priorities[0].extend([middle, p["start"], p["end"]])
        if ADD.search(text):
            priorities[1].append(max(0, round(p["start"] - 0.75, 3)))
        if CUE.search(text) or ACTION.search(text):
            priorities[2].append(middle)
    return list(dict.fromkeys(t for group in priorities for t in group))[:60]


LOOK = {
    "pinching": "Check the gap between the fingers and how much they hold.",
    "spoonful": "Check the spoon size and whether it is level or heaped.",
    "handful": "Compare the amount with the cook’s palm.",
    "pouring": "Watch where the liquid lands and how much it covers.",
    "browning": "Compare the colour at the edges with the centre.",
    "glossy": "Look for a sheen on the surface.",
    "bubbling": "Look for bubbles breaking the surface.",
    "thick": "Check how clearly a spoon leaves a trail.",
    "reduced": "Compare the level against the side of the pan.",
    "stirring": "Watch how the mixture moves around the spoon.",
}


def guide(recipe, frames):
    if recipe.mode == "demo":
        return []
    result = []
    observed = {v["seconds"] for v in recipe.visual_evidence}
    for p in phrases(recipe):
        text = p["quote"]
        vague = bool(VAGUE.search(text))
        if not (vague or ACTION.search(text) or CUE.search(text)):
            continue
        if NEGATIVE.search(text) or re.search(r"\b(?:never|not|don.t|avoid|skip)\b", text, re.I) or issue(text, recipe.language):
            continue
        before = bool(ADD.search(text))
        hints = []
        if re.search(r"कद्दूकस|grate", text, re.I):
            hints.append("Grate into even shreds so they cook at the same rate.")
        if re.search(r"भून|bhun|sauté", text, re.I):
            hints.append("As you sauté, move the mixture from the edges towards the centre and scrape the base to prevent sticking.")
        if re.search(r"गाढ़|thicken", text, re.I):
            hints.append("Drag a spoon through the mixture and watch how quickly the gap fills.")
        if vague:
            hints.append("The amount is approximate. Verify it with the cook before measuring.")
        if before:
            hints.append("Check the pan just before the addition. Compare colour and texture.")
        if CUE.search(text):
            hints.append("Use the change in appearance or texture as the checkpoint.")
        photos = []
        middle = (p["start"] + p["end"]) / 2
        for label, target in ([("Before", p["start"] - .75)] if before else []) + [("During", middle)]:
            eligible = [(abs(f["seconds"] - target), i) for i, f in enumerate(frames)
                        if (p["start"] - 2 <= f["seconds"] < p["start"] if label == "Before"
                            else p["start"] <= f["seconds"] <= p["end"])]
            if not eligible:
                continue
            _, index = min(eligible, key=lambda pair: (
                frames[pair[1]]["seconds"] not in observed, pair[0]))
            seconds = frames[index]["seconds"]
            cues = [v["visible"] for v in recipe.visual_evidence if v["seconds"] == seconds]
            photos.append(dict(index=index, seconds=seconds, label=label, cues=cues))
            hints.extend(LOOK[c] for c in cues if c in LOOK)
        captions = [c for c in recipe.captions
                    if p["start"] - .5 <= c["start"] <= p["end"] + .5]
        if not photos and not hints and not captions:
            continue
        if recipe.segments[p["source"]].get("issue") or recipe.segments[p["source"]].get("review"):
            hints.insert(0, "Unclear speech. Check this passage against the original recording.")
        result.append(dict(**p, photos=photos, captions=captions, hints=list(dict.fromkeys(hints))))
        if len(result) >= 200:
            break
    return result
