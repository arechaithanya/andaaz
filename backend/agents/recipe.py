"""Only references to source passages cross the model boundary."""
import re
from .chunks import batches, size, LIMIT, fragments

from pydantic import BaseModel, ConfigDict, Field
from typing import Literal

from ..services import hindi
from ..services.cooking_guide import phrases
from ..services.recipe_quality import DOUBT, DURATION, MEASURE, duration, ingredient, source_issue, validate_recipe
from ..services.speech_quality import AI_REVIEW_NOTE, cooking_cue, repeated


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Analysis(Contract):
    cooking: list[int] = Field(max_length=300)
    unclear: list[int] = Field(max_length=300)


class Observation(Contract):
    frame: int
    visible: Literal["stirring", "chopping", "pouring", "bubbling", "steam",
                     "kneading", "peeling", "mixing", "slicing", "browning", "pinching", "handful",
                     "spoonful", "glossy", "thick", "reduced"]


class Vision(Contract):
    observations: list[Observation] = Field(max_length=16)


class Draft(Contract):
    ingredients: list[int] = Field(max_length=200)
    instructions: list[int] = Field(max_length=200)
    preparation: list[int] = Field(max_length=200)
    timing: list[int] = Field(max_length=200)


class MergedDraft(Contract):
    """The per-request 200-ID output cap does not apply to the union."""
    ingredients: list[int]
    instructions: list[int]
    preparation: list[int]
    timing: list[int]


def sample(frames, directory, focus=(), limit=8, max_side=768):
    import cv2

    seen = set()
    # Reserve two slots for context outside the highlighted speech.
    indices = []
    for target in focus:
        index = min(range(len(frames)), key=lambda i: abs(frames[i]["seconds"] - target))
        if index not in indices and abs(frames[index]["seconds"] - target) <= 1:
            indices.append(index)
        if len(indices) >= max(1, limit - 2):
            break
    count = min(limit, len(frames))
    for i in range(count):
        index = round(i * (len(frames) - 1) / max(1, count - 1))
        if index not in indices and len(indices) < count:
            indices.append(index)
    for index in sorted(indices):
        frame = frames[index]
        image = cv2.imread(str(directory / frame["filename"]))
        if image is None:
            continue
        scale = max_side / max(image.shape[:2])
        if scale < 1:
            image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if ok and encoded.tobytes() not in seen:
            data = encoded.tobytes()
            seen.add(data)
            yield frame["seconds"], data


EXTRA = {"instructions": r"(?:whisk|fold|drain|cover|knead|strain|toss|grill|toast)",
         "preparation": r"(?:dice|mince|grate|rinse|sift|crush)"}


class Workflow:
    def __init__(self, baseline, client, frames=()):
        self.recipe = baseline.model_copy(deep=True)
        self.client = client
        self.frames = frames
        self.lines = {}
        self.visible = []
        self.notes = []
        self.draft = None
        self.accepted = []
        self.measured = []
        self.result = None

    def transcript(self):
        recipe = self.recipe
        if recipe.language.startswith("te") and recipe.transcript_quality == "Poor transcription":
            self.notes.append(AI_REVIEW_NOTE)
            return
        segments = recipe.segments or [{"text": recipe.original_transcript}]
        if recipe.mode == "aws":
            # Keep word timestamps on the original. Never classify isolated AWS words.
            if any(s.get("review") or s.get("issue") for s in segments):
                self.notes.append("Verify tentative transcription before analysis.")
                return
            groups = list(phrases(recipe)) if self._is_hindi() else []
            segments = [dict(p, text=p["quote"]) for p in groups] or [{"text": recipe.original_transcript}]
        withheld = []
        extra_id = max(len(segments), len(recipe.segments))
        for position, s in enumerate(segments):
            i = s.get("source", position) if recipe.mode == "aws" else position
            text = s["text"].strip()
            problem = source_issue(recipe, i, text)
            low_audio = (self._is_hindi() and problem == hindi.LOW_AUDIO
                         and s.get("issue") == hindi.LOW_AUDIO)
            if (not text or s.get("review") or DOUBT.search(text) or repeated(text)
                    or ((problem or s.get("issue")) and not low_audio)
                    or (self._is_hindi() and hindi.NEGATIVE.search(text))):
                withheld.append(i)
                continue
            if recipe.language.startswith("te") and not cooking_cue(text):
                withheld.append(i)
                continue
            line = {"text": text, "start": s.get("start"), "end": s.get("end")}
            if size([dict(id=i, speech=text, start=line["start"], end=line["end"])]) <= LIMIT:
                self.lines[i] = line
                continue
            # Synthetic fragment IDs are outside the original segment ID space.
            # They can be classified, but cannot establish new standalone claims.
            for part in fragments(text):
                self.lines[extra_id] = dict(line, text=part, parent=i)
                extra_id += 1
            self.notes.append(f"Long passage ID {i} split for AI review. Verify against the full passage.")
        if withheld:
            self.notes.append("Withheld from AI for review, transcript IDs: " + ", ".join(map(str, withheld)))
        if not self.lines:
            return
        groups = list(batches(self.passages()))
        if len(groups) > 1 and hasattr(self.client, "plan"):
            self.client.plan(len(groups))
        selected, unclear = set(), set()
        for group in groups:
            ids = {row["id"] for row in group}
            try:
                analysis = self.client.ask(
                    "Return all IDs about ingredients, preparation or cooking in cooking. "
                    "Put ambiguous IDs in unclear. Never transfer quantities between passages.",
                    group, Analysis)
                if (set(analysis.cooking) | set(analysis.unclear)) - ids:
                    raise ValueError("Invalid citation")
                unclear.update(analysis.unclear)
                selected.update(analysis.cooking)
            except Exception:
                self.notes.append(f"Transcript analysis unavailable for IDs {min(ids)}–{max(ids)}. Local extraction retained.")
        for i in sorted(unclear):
            self.notes.append(f"Verify unclear transcript ID {i}.")
            for item in recipe.ingredients:
                if i in item.evidence_ids:
                    item.confidence = "low"
        self.lines = {i: s for i, s in self.lines.items() if i in selected - unclear}

    def passages(self):
        return [{"id": i, "speech": line["text"], "start": line.get("start"), "end": line.get("end"),
                 **({"segment": line["parent"]} if "parent" in line else {})}
                for i, line in self.lines.items()]

    def visual(self):
        try:
            times, images = zip(*self.frames)
            response = self.client.ask("Identify visible cooking actions, hand measurements and food appearance "
                                       "by zero-based frame index. Use pinching, handful or spoonful only "
                                       "when clearly visible. Compare frames for browning and reduction. "
                                       "Never infer ingredients, amounts or doneness.",
                                       {"seconds": times}, Vision, images)
            for observation in response.observations:
                if not 0 <= observation.frame < len(times):
                    raise ValueError("Invalid frame")
                self.recipe.visual_evidence.append(dict(seconds=times[observation.frame], visible=observation.visible))
                self.visible.append(f"Visual only at {times[observation.frame]}s "
                                    f"(unconfirmed): {observation.visible}")
        except Exception:
            self.visible.clear()
            self.recipe.visual_evidence.clear()
            self.notes.append("Visual analysis unavailable. Review frames manually.")

    def extract(self):
        merged = {field: set() for field in Draft.model_fields}
        for group in batches(self.passages()):
            ids = {row["id"] for row in group}
            try:
                draft = self.client.ask(
                    "Return only passage IDs. ingredients: foods or liquids. instructions: cooking actions. "
                    "preparation: prep. timing: durations. Include conflicting mentions. Never infer amounts.",
                    group, Draft)
                for field, values in draft.model_dump().items():
                    if set(values) - ids:
                        self.notes.append("Unsupported model reference discarded. Verify the recipe.")
                    merged[field].update(ids.intersection(values))
            except Exception:
                self.notes.append(f"Recipe analysis unavailable for IDs {min(ids)}–{max(ids)}. Local extraction retained.")
        if self.lines:
            self.draft = MergedDraft(**{k: sorted(v) for k, v in merged.items()})

    def validate(self):
        recipe = self.recipe
        if self.draft:
            for field, ids in self.draft.model_dump().items():
                for i in sorted(set(ids)):
                    line = self.lines.get(i)
                    if not line or not self.supported(field, line, i):
                        self.notes.append("Unsupported model reference discarded. Verify the recipe.")
                    elif field in EXTRA:
                        steps = recipe.instructions if field == "instructions" else recipe.preparation_steps
                        if not any(i in recipe.step_evidence.get(step, []) for step in steps):
                            self.accepted.append((field, i, line["text"]))
        validate_recipe(recipe)

    def _is_hindi(self):
        return self.recipe.language.split("-")[0] == "hi"

    def supported(self, field, line, index):
        recipe = self.recipe
        text = line["text"]
        if "parent" in line or DOUBT.search(text):
            return False
        if recipe.transcript_quality == "Poor transcription":
            if not (self._is_hindi() and source_issue(recipe, index, text) == hindi.LOW_AUDIO):
                return False
        if self._is_hindi():
            # The local parser already extracted source-backed names and quantities.
            # Model IDs alone cannot establish a new ingredient.
            if field == "ingredients":
                return any(index in item.evidence_ids for item in recipe.ingredients)
            if field in ("instructions", "preparation"):
                if recipe.mode == "aws" and line.get("start") is None:
                    return False
                return len(text) <= 300 and not hindi.NEGATIVE.search(text)
            return field == "timing" and bool(DURATION.search(text))
        if field == "ingredients":
            source = "Transcript" if line.get("start") is None else f"Transcript {line['start']}s"
            if any(item.name.casefold() in text.casefold() and index in item.evidence_ids
                   for item in recipe.ingredients):
                return True
            # The object of a cited imperative may carry a literal measured ingredient.
            # Accept only a complete measure followed by a short, plain noun phrase.
            if recipe.language.startswith("en") and recipe.transcript_quality != "Poor transcription":
                verb, _, obj = text.rstrip(".").partition(" ")
                measure = MEASURE.match(obj)
                if (re.fullmatch(r"whisk|sift|grate|knead|toast|rinse", verb, re.I)
                        and measure and measure[2] and len(recipe.ingredients) + len(self.measured) < 200):
                    name = obj[measure.end():].strip()
                    if (re.fullmatch(r"[A-Za-z]+(?: [A-Za-z]+){0,2}", name)
                            and not re.search(r"\b(not|without|or|for|with|instead|until|in|to|at|per)\b", name, re.I)):
                        item = ingredient(obj, source)
                        if item and item.name == name:
                            item.confidence = "low"
                            item.evidence_ids = [index]
                            self.measured.append(item)
                            return True
            return False
        if field == "timing":
            match = DURATION.search(text)
            return (match and duration(match) == recipe.cooking_time and any(
                index in recipe.step_evidence.get(step, []) and match[0] in step
                for step in recipe.instructions))
        steps = recipe.instructions if field == "instructions" else recipe.preparation_steps
        if any(index in recipe.step_evidence.get(step, []) for step in steps):
            return True
        # Additional imperatives can only enter as complete, tentative source quotes.
        return (recipe.transcript_quality != "Poor transcription"
                and recipe.language.startswith("en") and len(text) <= 300
                and re.fullmatch(EXTRA[field] + r" [^.!?;\n]+[.!]?", text, re.I)
                and not re.search(r"\b(not|never|unless|if|don't|instead)\b", text, re.I))

    def refine(self):
        recipe = self.recipe
        for item in self.measured:
            if any(x.name.casefold() == item.name.casefold() and x.quantity == item.quantity
                   and x.unit == item.unit for x in recipe.ingredients):
                continue
            recipe.ingredients.append(item)
            self.notes.append(f"Verify {item.name} from {item.source}.")
        for field, i, text in self.accepted:
            start = self.lines[i]["start"]
            label = f"{start}s" if start is not None else f"passage {i + 1}"
            steps = recipe.instructions if field == "instructions" else recipe.preparation_steps
            # Keep Hindi step quotes tentative.
            if self._is_hindi():
                if len(steps) < 200 and text.rstrip(".!।") not in steps and text not in steps:
                    steps.append(text)
            elif not steps and len(self.accepted) == 1:
                steps.append(text)
            else:
                # Don't guess where a candidate belongs among existing steps.
                recipe.observations.append(f"Spoken {field} candidate ({label}): {text}")
            self.notes.append(f"Verify additional {field} from {label}: {text}")
        recipe.observations.extend(dict.fromkeys(self.visible))
        recipe.uncertainties.extend(dict.fromkeys(self.notes))
        validate_recipe(recipe)
        self.result = type(recipe).model_validate(recipe.model_dump())
