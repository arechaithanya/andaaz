from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.lib.colors import HexColor
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer

def recipe_pdf(r):
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, title=r["recipe_name"].replace("\ufffd", "[unreadable]"), author="Andaaz Se")
    styles = getSampleStyleSheet()
    from pathlib import Path
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    font = Path("C:/Windows/Fonts/NIRMALA.TTF")
    if r.get("language", "").startswith("hi") and not font.is_file():
        font = next((p for p in (Path("/System/Library/Fonts/Supplemental/Devanagari Sangam MN.ttc"),
                                 Path("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf"))
                     if p.is_file()), font)
    if font.is_file() and any("\u0c00" <= c <= "\u0c7f" or "\u0900" <= c <= "\u097f" for c in str(r)):
        if font.stem not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(font.stem, str(font)))
        for style in ("Title", "Heading2", "BodyText"):
            styles[style].fontName = font.stem
            styles[style].shaping = True
            styles[style].leading = styles[style].fontSize * 1.6
    styles["Title"].textColor = HexColor("#8f482f")
    story = []
    def add(value, style="BodyText"):
        story.append(Paragraph(escape(str(value).replace("\ufffd", "[unreadable]")).replace("\n", "<br/>"), styles[style]))
        story.append(Spacer(1, 6))
    add("ANDAAZ SE · Family cookbook", "Heading3")
    add(r["recipe_name"], "Title")
    if r["mode"] == "demo":
        add("DEMONSTRATION RECIPE — not extracted from the recording.")
    add(r["description"])
    if r["mode"] != "demo":
        add("Recipe quality: " + r.get("quality", "Needs review"))
        add(r.get("cuisine", ""))
    add("Preparation: " + (r["preparation_time"] or "Unknown") + " | Cooking: " + (r["cooking_time"] or "Unknown") + " | Servings: " + (r["servings"] or "Unknown"))
    add("Ingredients", "Heading2")
    if not r["ingredients"]:
        add("No verified ingredients available.")
    for i in r["ingredients"]:
        quantity = " ".join(x for x in (i["quantity"], i["unit"]) if x) if i["quantity"] else "Quantity not specified"
        add(f"• {i['name']} — {quantity} ({i['confidence']} confidence; {i['source']})")
    for key, title in [("preparation_steps","Preparation"),("instructions","Method"),("heat","Heat"),("pressure_cooking","Pressure cooking"),("frying","Frying"),("serving_suggestions","Serving"),("validation_notes","Verification"),("tips","Tips"),("observations","Observations"),("variations","Family variations"),("uncertainties","Needs review")]:
        add(title, "Heading2")
        for n, item in enumerate(r.get(key, []), 1):
            add(f"{n}. {item}" if key == "instructions" else f"• {item}")
        if not r.get(key):
            add("No verified cooking instructions available." if key == "instructions" else "Not recorded.")
    moments = (r.get("recording") or {}).get("guide", [])
    if moments:
        add("Cooking checkpoints · verify against the recording", "Heading2")
        for moment in moments:
            add(f"{moment['start']}s - {moment['end']}s · {moment['quote']}")
            for photo in moment["photos"]:
                if photo["cues"]:
                    add(f"{photo['seconds']}s · Possible " + ", ".join(photo["cues"]))
            for caption in moment.get("captions", []):
                add(f"Caption {caption['start']}s · {caption['text']} (verify)")
            for hint in moment["hints"]:
                add(hint)
    if r.get("corrections"):
        add("Corrected transcript", "Heading2")
        add(" ".join(r["corrections"]))
    elif r.get("english_transcript") and r["language"] != "en" and (not r["language"].startswith("te") or r.get("transcript_quality") == "No obvious issues"):
        add("English transcript (machine translation; review required)", "Heading2")
        add(r["english_transcript"])
        add("Original-language transcript retained in the web app.")
    else:
        add("Original transcript", "Heading2")
        add(r["original_transcript"] or "Not available.")
    doc.build(story)
    return buffer.getvalue()
