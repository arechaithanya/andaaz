"""Tentative, timestamped translation and caption evidence."""
import re
from ..schemas import Ingredient

FOODS = {
    "chickpeas": r"chickpeas?|chh?oli|chh?ole|chana", "potato": r"potatoes|potato",
    "salt": "salt", "water": "water", "yogurt": "yogurt|curd",
    "oil": "oil", "ginger": "ginger", "green chilli": r"green chill(?:i|ies|is)",
    "onion": "onions?", "coriander powder": "coriander powder",
    "kashmiri chilli": r"kashmiri chill(?:i|ies|is)(?: powder)?",
    "red chilli": r"red chill(?:i|ies|is)(?: powder)?", "turmeric": "turmeric(?: powder)?",
    "garam masala": "garam masala", "chole masala": "chhol[ei] masala|chol[ei] masala",
    "coriander leaves": "coriander leaves|cilantro", "cumin seeds": "cumin seeds?",
    "garlic": "garlic", "ghee": "ghee", "milk": "milk", "carrots": "carrots?", "sugar": "sugar",
}
HINDI_NAMES = {
    "आलू": "potato", "आलु": "potato", "नमक": "salt", "पानी": "water",
    "तेल": "oil", "दही": "yogurt", "अदरक": "ginger", "लहसुन": "garlic",
    "हरी मिर्च": "green chilli", "प्याज": "onion", "प्याज़": "onion",
    "हल्दी": "turmeric", "हल्दी पाउडर": "turmeric", "गरम मसाला": "garam masala",
    "चोले": "chickpeas", "छोले": "chickpeas", "चोले मसाला": "chole masala",
    "धनिया पाउडर": "coriander powder", "हरा धनिया": "coriander leaves",
    "घी": "ghee", "दूध": "milk", "गाजर": "carrots", "चीनी": "sugar",
}
AMOUNT = r"(?:\d+(?:[./]\d+)?|half|one|two|three|four|five)"
UNIT = r"(?:tbsp|tsp|cups?|tablespoons?|teaspoons?|grams?|kg|ml)"


def supplement(recipe):
    if recipe.mode == "demo" or (not recipe.captions and not (recipe.language.startswith("hi") and recipe.english_segments)):
        return recipe
    existing = {}
    steps = []
    sources = [(s, "Translation") for s in recipe.english_segments] if recipe.language.startswith("hi") else []
    sources += [(s, "Caption") for s in recipe.captions]
    for row, kind in sources:
        text = row["text"]
        if kind == "Caption":
            # OCR commonly reads the numeral 1 as lowercase i/l before a unit.
            text = re.sub(r"(?<=-)[ \t]*[ilI](?=\s*(?:tsp|tbsp|cup)\b)", " 1", text)
        source = f"{kind} {row['start']}s"
        for name, pattern in FOODS.items():
            match = re.search(rf"\b(?:{pattern})\b", text, re.I)
            if not match or (name == "chickpeas" and re.match(r"\s+masala", text[match.end():], re.I)):
                continue
            after = re.match(rf"\s*[-–:]\s*({AMOUNT})\s*({UNIT})?", text[match.end():], re.I) if kind == "Caption" else None
            before = re.search(rf"({AMOUNT})\s*({UNIT})?\s*(?:of\s+)?(?:boiled\s+|cooked\s+|chopped\s+)?$", text[:match.start()], re.I)
            measure = after if kind == "Caption" else before
            quantity, unit = measure.groups() if measure else (None, None)
            key = name.casefold()
            item = Ingredient(name=name, quantity=quantity, unit=unit, source=source, confidence="low",
                              quantity_status="tentative" if quantity else "unknown")
            if key not in existing or (quantity and not existing[key].quantity):
                existing[key] = item
            elif quantity and (quantity, unit) != (existing[key].quantity, existing[key].unit):
                previous = existing[key]
                recipe.uncertainties.append(f"Check separate or conflicting {name} amounts: {previous.quantity} {previous.unit or ''} ({previous.source}); {quantity} {unit or ''} ({source}).")
                if kind == "Caption" and previous.source.startswith("Translation"):
                    existing[key] = item
        if re.search(r"\b(?:add|cook|blend|mix|stir|cover|pressure cook|garnish|serve|heat|pour|transfer|until)\b", text, re.I):
            for line in re.split(r"(?<=[.!])\s+", text):
                if (re.search(r"\b(?:add|cook|blend|mix|stir|cover|garnish|heat|pour|transfer)\b", line, re.I)
                        and not re.search(r"\b(?:a|an|the|to|into|for|and|with)$", line.strip(), re.I)):
                    steps.append((row["start"], f"{line.strip()} ({source}; verify)"))
    for name, item in existing.items():
        match = next((i for i in recipe.ingredients
                      if HINDI_NAMES.get(i.name, i.name.casefold()) == name), None)
        if match is None and len(recipe.ingredients) < 200:
            recipe.ingredients.append(item)
        elif match is not None and item.quantity and not match.quantity:
            match.quantity, match.unit = item.quantity, item.unit
            match.source = item.source
            match.confidence = "low"
            match.quantity_status = "tentative"
            match.evidence_ids = []
    if steps:
        unique = {}
        for timestamp, line in sorted(steps):
            quote = line.rsplit(" (", 1)[0].casefold()
            unique.setdefault(quote, line)
        recipe.instructions.extend(list(unique.values())[:max(0, 200-len(recipe.instructions))])
    if existing or steps:
        recipe.uncertainties.append("Translation and on-screen caption evidence is provisional. Verify against the recording.")
        if recipe.quality == "High confidence":
            recipe.quality = "Needs review"
    return recipe
