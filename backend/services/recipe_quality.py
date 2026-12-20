"""Conservative extraction from spoken clauses. Visual notes never enter the parser."""
import re
from collections import defaultdict

from ..schemas import Ingredient, RecipeContent
from . import hindi
from .cooking_guide import phrases
from .speech_quality import AI_REVIEW_NOTE, BOIL_WATER, issue, repeated, segment_issue, severe_telugu

NUMBER = r"(?:\d+\s+\d+/\d+|\d+(?:[./]\d+)?|three[- ]quarters?|quarter|half|one|two|three|four|ఒకటి|ఒక|రెండు|మూడు|నాలుగు|అర|పావు|వన్|టూ|త్రీ|హాఫ్)"
UNIT = r"(?:cups?|spoons?|tablespoons?|teaspoons?|tbsp|tsp|ml|grams?|kg|g|కప్|కప్పు(?:లు)?|స్పూన్(?:లు|స్)?|స్పూన్లు|టేబుల్ స్పూన్|టీ స్పూన్|గ్రాములు|కిలో)"
RANGE = rf"{NUMBER}(?:\s*(?:to|[-–—])\s*{NUMBER})?"
MEASURE = re.compile(rf"(?<!\S)({RANGE})(?:\s*(?:(?:of\s+)?a\s+)?({UNIT}))?(?:\s+of)?(?=\s|$)", re.I)
TIME_UNIT = r"(?:minutes?|mins?|hours?|seconds?|నిమిషాలు|గంటలు|సెకన్లు|మినిట్స్|మినిట్)"
DURATION = re.compile(
    rf"(?<![\w./])({NUMBER})(?:\s*(?:to|[-–—]|నుంచి)\s*({NUMBER}))?\s*({TIME_UNIT})(?!\w)", re.I)
FRACTIONS = {"half": "1/2", "quarter": "1/4", "three quarters": "3/4"}


def duration(match):
    low, high, unit = match.groups()
    return f"{low}–{high} {unit}" if high else match[0]


def amount(value):
    return FRACTIONS.get(value.casefold().replace("-", " "), value)


def canonical(text):
    text = DURATION.sub(duration, text.casefold())
    return MEASURE.sub(lambda m: " ".join(filter(None, (amount(m[1]), m[2]))), text)


FLAME = re.compile(r"(?:low|high|medium)[ -](?:flame|heat)|\d+\s*°[CF]|(?:మీడియం|చిన్న|పెద్ద|తక్కువ|మందమైన)\s*(?:మంట|ఫ్లేమ్)\S*", re.I)
PRESSURE = re.compile(r"pressure cook|whistles?|విజిల్|విసిల్|ప్రెషర్ కుక్కర్|కుక్కర్|కుకర్", re.I)
FRY = re.compile(r"\bfry(?:ing)?\b|deep.fry|వేయించ|వేపు|ఫ్రై", re.I)
PREP = re.compile(r"\b(chop|slice|wash|soak|mix|peel|marinate|cut|coat)\b|తరుగు|కలప|కడిగి|ముక్కలు|కట్ చేస", re.I)
ACTION = re.compile(r"\b(cook|boil|bake|stir|heat|add|pour|steam|simmer|roast|blend)\b|వేయాలి|వేసుకో|వేసి|మ్యారినేట్ చేయాలి|ఉడిక|పెట్టాలి|మరిగి|వెయ్యాలి|కలిపి", re.I)
DOUBT = re.compile(r"\b(maybe|perhaps|unclear|inaudible|possibly|unsure|or|some time|a while|few minutes)\b|లేదా|కొంతసేపు|బహుశా|\?", re.I)
ADD = re.compile(r"^(?:(?:then|now|next|first)\s+)?(?:add|mix in|pour|use|take|ingredients?:)\s+", re.I)
TAIL = re.compile(r"\s+(?:వేసుకో|వేసి|వేయాలి|వెయ్యాలి|కలపండి|వేయండి|కలిపి|తీసుకో|వేస్కో|వేసాను|వేశా)\S*.*$")


# Accept conversational introductions only when followed by a direct object.
SPOKEN = re.compile(
    r"^(?:(?:and|so|now|then|next|first)\s+)*(?:(?:we're|i'm|you're|we are|i am) "
    r"(?:just )?going to (?:also )?|let's )?(?:add|mix in|pour|use|take|ingredients?:)\s+", re.I)
LIST = re.compile(r"^(?:i've got|we've got|we need|we're going to do equal parts of)\s+", re.I)
NONFOOD = re.compile(
    r"\b(?:fork|knife|board|pan|pot|bowl|spatula|scraper|tool|spoon|color|colour|flavor|texture|"
    r"each|other|these|those|that|then|once|you|we|have|nice|really|more|less|little|too|much|"
    r"some|right|here|there|again|at|as|with|until|from|in|if|never|without|not|don't|is|are|"
    r"cups?|teaspoons?|tablespoons?|minutes?|seconds?|hours?)\b", re.I)
NEGATED = re.compile(r"\b(?:never|not|don't|don’t|without|avoid|skip|unless|instead of|if)\b", re.I)


def english_object(clause):
    clause = re.sub(r"^and\s+(?=\d)", "", clause, flags=re.I)
    explicit = SPOKEN.match(clause) or LIST.match(clause)
    if not explicit and not MEASURE.match(clause):
        return ""
    obj = clause[explicit.end():] if explicit else clause
    obj = re.split(r"\s+(?:that we|for the|and (?:give|then|stir|cook|mix|fry|boil|simmer))\b", obj, flags=re.I)[0]
    return "Add " + obj


def food_phrase(phrase):
    return bool(re.fullmatch(r"[a-zA-Z][a-zA-Z '-]*", phrase)
                and not NONFOOD.search(phrase) and not NEGATED.search(phrase)
                and not PREP.search(phrase))


def ingredient(clause, source):
    phrase = TAIL.sub("", ADD.sub("", clause)).strip()
    phrase = re.split(r"\s+(?:into|to the|and (?:cook|fry|stir)|for \d+|on (?:low|medium|high))\s*", phrase, flags=re.I)[0]
    measures = list(MEASURE.finditer(phrase))
    if any(x in phrase for x in ("చేర్చుకో", "చేర్చాలి", "చేయాలి")):
        return
    if len(measures) > 1 or DURATION.search(phrase) or PRESSURE.search(phrase):
        return
    qty = unit = None
    if measures:
        match = measures[0]
        if match.start() and match.end() != len(phrase):
            return
        qty, unit = match.groups()
        qty = amount(qty)
        phrase = (phrase[:match.start()] + phrase[match.end():]).strip()
    elif not (ADD.match(clause) or TAIL.search(clause)):
        return
    if phrase.isascii() or not re.search(r"[\u0c00-\u0c7f]", phrase) and re.search(r"[a-z]", phrase, re.I):
        phrase = re.sub(r"^(?:some|our|the|that|a|an)\s+", "", phrase, flags=re.I)
        if not food_phrase(phrase):
            return
    if (not phrase or len(phrase.split()) > 5 or len(phrase) > 100 or
            ACTION.search(phrase) or FRY.search(phrase) or FLAME.search(phrase) or
            re.search(r"\d|\b(?:and|it|this|them|everything|well|minutes?)\b", phrase, re.I)):
        return
    return Ingredient(name=phrase, quantity=qty, unit=unit, source=source,
                      confidence="medium" if qty else "low")


def ingredients_in(phrase, source):
    # Each part owns its measurement. Never carry a quantity over a conjunction.
    if re.search(r"\band\s+(?:a\s+)?(?:half|quarter)\b", phrase, re.I) and re.search(
            rf"{NUMBER}\s+and\s+", phrase, re.I):
        return
    parts = re.split(r"\s+(?:and|మరియు|అండ్)\s+", phrase, flags=re.I)
    for index, part in enumerate(parts):
        part = re.sub(r"^(?:and|మరియు|అండ్)\s+", "", part, flags=re.I)
        if index and not MEASURE.match(part) and not ADD.match(part):
            if ACTION.match(part) or FRY.match(part) or PREP.match(part):
                continue
            if ADD.match(phrase):
                part = "Add " + part
        item = ingredient(part, source)
        if item:
            yield item


def evidence(recipe):
    if recipe.corrections:
        return recipe.corrections
    return [s["text"] for s in recipe.segments] or [recipe.original_transcript]


def source_issue(recipe, index, text):
    original = recipe.segments[index] if recipe.segments else {}
    return segment_issue(original, text, recipe.language)


def current_draft(recipe):
    """Re-parse the effective speech without writing over user-edited recipe fields."""
    return extract(RecipeContent(
        recipe_name="Untitled family recipe", mode=recipe.mode, language=recipe.language, segments=recipe.segments,
        original_transcript=recipe.original_transcript, corrections=recipe.corrections,
    ))


def refresh_review(recipe, previous):
    if recipe.mode == "demo":
        return
    old = current_draft(previous)
    fresh = current_draft(recipe)
    # Replace generated warnings only. Preserve independent user and provider notes.
    manual = [note for note in recipe.uncertainties if note not in old.uncertainties]
    if fresh.transcript_quality != "Poor transcription":
        manual = [note for note in manual if note != AI_REVIEW_NOTE]
    recipe.uncertainties = list(dict.fromkeys(manual + fresh.uncertainties))
    for item in recipe.ingredients:
        matches = [x for x in fresh.ingredients if x.name.casefold() == item.name.casefold()
                   and x.quantity == item.quantity and x.unit == item.unit]
        if len(matches) == 1:
            item.confidence = matches[0].confidence
            item.source = matches[0].source
            item.evidence_ids = matches[0].evidence_ids
        else:
            item.evidence_ids = []
            item.source = "user"
            item.confidence = "low"
    validate_recipe(recipe)


def passages(recipe, lines):
    """Join only unfinished English additions, keeping original segment indices."""
    i = 0
    while i < len(lines):
        first = i
        text = lines[i].strip()
        while (recipe.language.startswith("en") and recipe.mode != "aws" and i+1 < len(lines)
               and not re.search(r"[.!?;]$", text) and
               re.search(rf"\b(?:add|pour|and|{NUMBER}\s+{UNIT}(?:\s+of)?)$", text, re.I)):
            a, b = recipe.segments[i:i+2]
            following = lines[i+1].strip()
            if (any(s.get("review") or s.get("issue") for s in (a,b))
                    or source_issue(recipe, i, lines[i]) or source_issue(recipe, i+1, following)
                    or (b.get("start") or 0) - (a.get("end") or 0) > 2
                    or not following or DOUBT.search(following) or NEGATED.search(following)
                    or ACTION.match(following) or PREP.match(following)):
                break
            text += " " + following
            i += 1
        yield first, i, text
        i += 1


def hindi_groups(recipe):
    if recipe.mode == "aws" and recipe.language.split("-")[0] == "hi":
        return list(phrases(recipe))
    return []


def bind_evidence(recipe):
    lines = evidence(recipe)
    if recipe.mode == "aws":
        lines = [" ".join(lines) if recipe.corrections else recipe.original_transcript]
    groups = hindi_groups(recipe)
    if groups:
        lines = [p["quote"] for p in groups]
    citations = defaultdict(list)
    for first, last, text in passages(recipe, lines):
        if groups:
            first = last = groups[first]["source"]
        if source_issue(recipe, first, text) or "?" in text:
            continue
        for part in re.split(r"(?<!\d)[.,;!?।\n]+|[.,](?!\d)", text):
            if not NEGATED.search(part) and not DOUBT.search(part):
                citations[part.strip().casefold()].extend(range(first, last+1))
    recipe.step_evidence = {
        step: list(dict.fromkeys(citations[step.casefold().rstrip(".!।")]))
        for step in recipe.instructions + recipe.preparation_steps
    }


def validate_recipe(recipe):
    if recipe.mode == "demo":
        return
    lines = evidence(recipe)
    bad = [source_issue(recipe, i, text) for i, text in enumerate(lines)]
    usable = " ".join(text for text, error in zip(lines, bad) if not error).casefold()
    normalized = canonical(usable)
    tentative_count = sum(bool(s.get("review")) and s["text"] == line
                          for s, line in zip(recipe.segments, lines))
    poor = (tentative_count > len(lines) * .75) or not usable.strip() or sum(bool(x) for x in bad) * 2 >= len(lines) or repeated(" ".join(lines))
    if recipe.language.startswith("te") and recipe.mode != "aws":
        poor = poor or severe_telugu(recipe.segments, lines, bad)
    recipe.transcript_quality = "Poor transcription" if poor else ("Needs review" if any(bad) else "No obvious issues")
    bind_evidence(recipe)
    checks = [f"No direct speech match for step: {step}" for step, ids in recipe.step_evidence.items() if not ids]
    if poor:
        checks.append("Poor transcription. Do not rely on this draft without checking the recording.")
    if poor and recipe.language.startswith("te"):
        for item in recipe.ingredients:
            item.confidence = "low"
    if any(bad) or poor:
        checks.append("Verify unclear speech against the recording before using these details.")
    groups = defaultdict(list)
    for item in recipe.ingredients:
        groups[item.name.casefold().strip()].append(item)
        if not item.quantity:
            checks.append(f"{item.name}: Quantity not specified")
        if (item.name.casefold() not in usable or item.source == "user" or item.confidence == "low"
                or (item.quantity and item.quantity.casefold() not in normalized)):
            checks.append(f"Verify {item.name} against the source.")
    for items in groups.values():
        if len(items) > 1:
            conflict = len({(x.quantity, x.unit) for x in items}) > 1
            checks.append(("Conflicting quantities" if conflict else "Repeated ingredient") +
                          f" for {items[0].name}. Check whether these are separate stages.")
            for item in items:
                item.confidence = "low"
    for item in recipe.ingredients:
        item.quantity_status = ("unknown" if not item.quantity else
                                "tentative" if poor or item.confidence == "low" or not item.evidence_ids
                                else "confirmed")
    if tentative_count:
        checks.append("Tentative speech. Verify measurements and cooking steps before use.")
        if not poor:
            recipe.transcript_quality = "Needs review"
    if not recipe.ingredients:
        checks.append("No clear ingredients identified.")
    for step in (recipe.preparation_steps + recipe.instructions + recipe.pressure_cooking +
                 recipe.frying + recipe.heat + recipe.serving_suggestions + recipe.tips + recipe.variations):
        if step.casefold() not in usable or DOUBT.search(step):
            checks.append(f"Step requires verification: {step}")
    if not recipe.cooking_time and recipe.instructions:
        checks.append("No single verified cooking time. Check each stage before cooking.")
    if not recipe.cooking_time and any(re.search(r"cook|boil|fry|bake|ఉడిక", s, re.I) for s in recipe.instructions):
        checks.append("Cooking duration unclear or missing.")
    spoken_times = [duration(m) for m in DURATION.finditer(usable)]
    if recipe.cooking_time and canonical(recipe.cooking_time) not in spoken_times:
        checks.append("Verify cooking duration against the recording.")
    if not recipe.instructions:
        checks.append("Cooking instructions missing or unclear.")
    if not recipe.preparation_steps:
        checks.append("Preparation steps not identified.")
    recipe.validation_notes = list(dict.fromkeys(checks))
    recipe.quality = ("Poor transcription" if poor else "Needs review"
                      if checks or recipe.uncertainties or not recipe.cooking_time or not recipe.instructions
                      else "High confidence")


def extract(recipe):
    # AWS supplies individual words. Preserve those timestamps but parse complete sentences.
    lines = evidence(recipe)
    if recipe.mode == "aws":
        lines = [" ".join(lines)] if recipe.corrections else [recipe.original_transcript]
    groups = hindi_groups(recipe)
    if groups:
        lines = [p["quote"] for p in groups]
    times = []
    seen = {}
    english = recipe.language.startswith('en')
    is_hindi = recipe.language.split("-")[0] == "hi"
    for index, last, text in passages(recipe, lines):
        source = "Transcript"
        if groups:
            source += f" {groups[index]['start']}s"
        elif recipe.segments and recipe.mode != "aws":
            start = recipe.segments[index].get("start")
            source += f" {start}s" if start is not None else f" passage {index+1}"
        problem = issue(text, recipe.language) if recipe.mode == "aws" else source_issue(recipe, index, text)
        if problem:
            recipe.uncertainties.append(f"{source}: {problem}. Step requires verification.")
            if not (is_hindi and problem == hindi.LOW_AUDIO
                    and not recipe.segments[index].get("review")):
                continue
        tentative = bool(problem) or bool(recipe.segments and recipe.segments[index].get("review") and recipe.segments[index]["text"] == text)
        if is_hindi and hindi.NEGATIVE.search(text):
            recipe.uncertainties.append(f"{source}: verify conditional or negative speech: {text}")
            continue
        # Split enumerations only at explicit measure boundaries. Keep each mention.
        if recipe.language.startswith("te"):
            text = re.sub(rf"\s+(?:మరియు|అండ్|and)\s+(?={NUMBER}\s)", ", ", text, flags=re.I)
            text = re.sub(rf"(?<!\d)\s+(?={NUMBER}\s+{UNIT}(?:\s|$)|కొంచెం\s)", ", ", text)
        seen_clauses = set()
        for clause in re.split(r"(?<!\d)[.,;!?।\n]+|[.,](?!\d)", text):
            clause = clause.strip()
            if not clause:
                continue
            if clause.casefold() in seen_clauses:
                recipe.uncertainties.append(f"{source}: repeated passage. Verify separate stages: {clause}")
                continue
            seen_clauses.add(clause.casefold())
            if DOUBT.search(clause) or "?" in text or repeated(clause):
                recipe.uncertainties.append(f"{source}: verify instruction or duration: {clause}")
                continue
            if recipe.recipe_name == "Untitled family recipe":
                telugu_title = re.search(r"ఇంట్లో\s+(.{2,50}?)\s+చేస్త", clause)
                if telugu_title:
                    recipe.recipe_name = telugu_title[1]
                    recipe.uncertainties.append("Verify the dish name from the introduction.")
            title = re.match(r"(?:today we(?:'re| are) making|recipe:|ఈ రోజు మనం)\s+(.{1,100})$", clause, re.I)
            if title and recipe.recipe_name == "Untitled family recipe":
                recipe.recipe_name = title[1]
            cuisine = re.search(r"(?:Andhra|Telangana|Kerala|Tamil|Punjabi|ఆంధ్ర|తెలంగాణ)\s*(?:style|cuisine|స్టైల్|వంట)", clause, re.I)
            if cuisine:
                recipe.cuisine = cuisine[0]
            if re.match(r"tip\b|చిట్కా", clause, re.I):
                recipe.tips.append(clause)
                continue
            if re.match(r"variation\b|alternatively\b|ప్రత్యామ్నాయం", clause, re.I):
                recipe.variations.append(clause)
                continue
            if not tentative and re.search(r"\bserve\b|సర్వ్", clause, re.I):
                recipe.serving_suggestions.append(clause)
                continue
            phrase = re.split(r"\s+(?:దీన్ని|ఇప్పుడు|టేస్ట్|అయితే|ఉంటే)\s*", clause)[0]
            if phrase.startswith("కొంచెం "):
                phrase = "Add " + phrase.removeprefix("కొంచెం ").strip()
            if english:
                if re.search(rf"{RANGE}\s+{UNIT}\s+(?:of )?each\b", clause, re.I):
                    recipe.uncertainties.append(f"{source}: verify which ingredients share this measurement: {clause}")
                if NEGATED.search(clause):
                    if ACTION.search(clause) or PREP.search(clause):
                        recipe.uncertainties.append(f"{source}: verify conditional or negative speech: {clause}")
                    continue
                phrase = english_object(phrase)
            if is_hindi:
                items = list(hindi.ingredients(clause, source))
            else:
                items = list(ingredients_in(phrase, source)) if phrase else []
            if english and ACTION.search(clause) and re.search(r"\badd\b", clause, re.I) and not items:
                recipe.uncertainties.append(f"{source}: unclear addition: {clause}")
                continue
            if not items and ADD.match(phrase) and MEASURE.search(phrase):
                recipe.uncertainties.append(f"{source}: verify ingredient measurement: {clause}")
            for item in items:
                item.evidence_ids = [groups[index]["source"]] if groups else list(range(index, last+1))
                if item.quantity and re.search(r"\bto\b|[–—]|\d-\d", item.quantity):
                    item.confidence = "low"
                    recipe.uncertainties.append(f"{source}: verify quantity range: {clause}")
                key = (item.name.casefold(), item.quantity, item.unit)
                if key in seen and item.evidence_ids[0] not in seen[key].evidence_ids:
                    seen[key].evidence_ids.extend(item.evidence_ids)
                    seen[key].confidence = "low"
                    recipe.uncertainties.append(f"{source}: Repeated ingredient {item.name}. Check for separate stages.")
                    continue
                if len(recipe.ingredients) >= 200:
                    recipe.uncertainties.append(f"{source}: Ingredient display limit reached. Review transcript.")
                    break
                seen[key] = item
                if tentative:
                    item.confidence = "low"
                recipe.ingredients.append(item)
            descriptive = recipe.language.startswith("te") and clause not in BOIL_WATER and not re.search(
                r"చేయాలి|వేయాలి|వేసి|వేయండి|చేయండి|కలపండి|ఉడికించాలి|వేసుకో|తరగాలి|వేయించాలి", clause)
            if tentative or descriptive:
                if ACTION.search(clause) or PREP.search(clause) or PRESSURE.search(clause) or FRY.search(clause):
                    recipe.uncertainties.append(f"{source}: step requires verification: {clause}")
                continue
            if is_hindi:
                if re.search(r"कद्दूकस|काट|छील|धो लें", clause):
                    steps = recipe.preparation_steps
                elif re.search(r"डाल|मिला|पका|भून|उबाल|चलात|गरम कर|गाढ़ा होने", clause):
                    steps = recipe.instructions
                else:
                    continue
                if clause not in steps and len(steps) < 200:
                    steps.append(clause)
                continue
            if PRESSURE.search(clause):
                recipe.pressure_cooking.append(clause)
            if FRY.search(clause):
                recipe.frying.append(clause)
            recipe.heat.extend(m[0] for m in FLAME.finditer(clause))
            if english and not re.match(
                    r"^(?:(?:and|so|then|now|first|next|just)\s+)*(?:(?:we're|you're|i'm) (?:just )?going to (?:also )?|let's )?"
                    r"(?:chop|slice|wash|soak|mix|peel|marinate|cut|coat|cook|boil|bake|stir|heat|add|pour|steam|"
                    r"simmer|roast|blend|pressure cook|fry|deep.fry|give it a .*stir)\b", clause, re.I):
                continue
            if PREP.search(clause) and not (english and SPOKEN.match(clause)):
                if clause.casefold() not in {s.casefold() for s in recipe.preparation_steps}:
                    recipe.preparation_steps.append(clause)
            elif ACTION.search(clause) or FRY.search(clause) or PRESSURE.search(clause):
                if clause.casefold() in {s.casefold() for s in recipe.instructions}:
                    continue
                if len(recipe.instructions) >= 200:
                    recipe.uncertainties.append(f"{source}: Instruction display limit reached. Review transcript.")
                    continue
                recipe.instructions.append(clause)
                times.extend(duration(m) for m in DURATION.finditer(clause))
    if len(times) == 1:
        recipe.cooking_time = times[0]
    elif times:
        recipe.uncertainties.append("Multiple cooking durations. Verify each stage separately.")
    validate_recipe(recipe)
    return recipe
