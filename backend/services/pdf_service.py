from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.lib.colors import HexColor
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer

def recipe_pdf(r):
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, title=r["recipe_name"], author="Andaaz Se")
    styles = getSampleStyleSheet()
    styles["Title"].textColor = HexColor("#8f482f")
    story = []
    def add(value, style="BodyText"):
        story.append(Paragraph(escape(str(value)).replace("\n", "<br/>"), styles[style]))
        story.append(Spacer(1, 6))
    add("ANDAAZ SE · Family cookbook", "Heading3")
    add(r["recipe_name"], "Title")
    if r["mode"] == "demo":
        add("DEMONSTRATION RECIPE — not extracted from the recording.")
    add(r["description"])
    add("Preparation: " + (r["preparation_time"] or "Unknown") + " | Cooking: " + (r["cooking_time"] or "Unknown") + " | Servings: " + (r["servings"] or "Unknown"))
    add("Ingredients", "Heading2")
    for i in r["ingredients"]:
        quantity = " ".join(x for x in (i["quantity"], i["unit"]) if x) if i["quantity"] else "Unspecified"
        add(f"• {i['name']} — {quantity} ({i['confidence']} confidence; {i['source']})")
    for key, title in [("instructions","Method"),("tips","Tips"),("observations","Observations"),("variations","Family variations"),("uncertainties","Needs review")]:
        add(title, "Heading2")
        for n, item in enumerate(r[key], 1):
            add(f"{n}. {item}" if key == "instructions" else f"• {item}")
        if not r[key]:
            add("Not recorded.")
    if r.get("english_transcript"):
        add("English transcript (machine translation; review required)", "Heading2")
        add(r["english_transcript"])
        add("Original-language transcript retained in the web app.")
    else:
        add("Original transcript", "Heading2")
        add(r["original_transcript"] or "Not available.")
    doc.build(story)
    return buffer.getvalue()
