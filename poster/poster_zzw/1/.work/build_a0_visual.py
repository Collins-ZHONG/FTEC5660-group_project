from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Cm, Inches, Pt


DIR = Path(__file__).resolve().parents[1]
SOURCE = DIR / "template 1.pptx"
OUTPUT = DIR / "researchfit_poster_A0_visual_en.pptx"

NAVY = RGBColor(5, 48, 89)
DARK = RGBColor(5, 28, 49)
DEEP = RGBColor(10, 58, 86)
CYAN = RGBColor(87, 218, 237)
CYAN_PALE = RGBColor(209, 244, 248)
AMBER = RGBColor(255, 192, 91)
AMBER_PALE = RGBColor(255, 238, 204)
PURPLE = RGBColor(195, 174, 255)
PURPLE_PALE = RGBColor(237, 230, 255)
WHITE = RGBColor(255, 255, 255)
INK = RGBColor(28, 41, 53)
MUTED = RGBColor(89, 103, 115)
LINE = RGBColor(201, 213, 225)

prs = Presentation(SOURCE)
prs.slide_width = Cm(84.1)
prs.slide_height = Cm(118.9)
slide = prs.slides[0]


def clear_slide():
    for shape in list(slide.shapes):
        element = shape._element
        element.getparent().remove(element)


def text(x, y, w, h, content, *, size=24, color=INK, bold=False,
         align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.MIDDLE, margin=0):
    sh = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = sh.text_frame
    tf.clear()
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.vertical_anchor = valign
    tf.margin_left = tf.margin_right = Inches(margin)
    tf.margin_top = tf.margin_bottom = Inches(.03)
    for i, line in enumerate(content.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(0)
        p.line_spacing = 1.0
        run = p.add_run()
        run.text = line
        run.font.name = "Calibri"
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.color.rgb = color
    return sh


def shape(kind, x, y, w, h, *, fill, stroke=None, stroke_pt=1.5):
    sh = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.fill.solid()
    sh.fill.fore_color.rgb = fill
    if stroke is None:
        sh.line.fill.background()
    else:
        sh.line.color.rgb = stroke
        sh.line.width = Pt(stroke_pt)
    return sh


def line(x1, y1, x2, y2, *, color=NAVY, pt=2.5):
    sh = slide.shapes.add_connector(
        MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2)
    )
    sh.line.color.rgb = color
    sh.line.width = Pt(pt)
    return sh


def arrow(x1, y1, x2, y2, *, color=NAVY, pt=2.5):
    line(x1, y1, x2, y2, color=color, pt=pt)
    # A compact triangle leaves the connector itself visually light.
    tip = shape(MSO_SHAPE.ISOSCELES_TRIANGLE, x2-.11, y2-.10, .22, .20, fill=color)
    dx, dy = x2-x1, y2-y1
    if abs(dx) >= abs(dy):
        tip.rotation = 90 if dx > 0 else 270
    else:
        tip.rotation = 180 if dy > 0 else 0


def node(kind, x, y, w, h, title, detail="", *, stroke=CYAN,
         fill=DEEP, title_size=27, detail_size=20, dark=True):
    sh = shape(kind, x, y, w, h, fill=fill, stroke=stroke, stroke_pt=3)
    fg = WHITE if dark else NAVY
    text(x+.16, y+.20, w-.32, h*.42, title,
         size=title_size, color=fg, bold=True, align=PP_ALIGN.CENTER)
    if detail:
        text(x+.12, y+h*.57, w-.24, h*.27, detail,
             size=detail_size, color=fg, align=PP_ALIGN.CENTER)
    return sh


def section_heading(x, y, number, name, w):
    text(x, y, w, .64, f"{number}  {name}", size=35, color=NAVY, bold=True)
    line(x, y+.79, x+w, y+.79, color=CYAN, pt=3)


clear_slide()

# Adapt the supplied header and footer to the A0 portrait canvas. Keep the CUHK mark.
layout = prs.slide_layouts[0]
layout.shapes[0].width = prs.slide_width
layout.shapes[0].height = prs.slide_height
layout.shapes[1].width = Inches(32.0)
layout.shapes[3].width = Inches(32.0)
layout.shapes[5].left = Inches(.75)
layout.shapes[5].top = Inches(45.74)
layout.shapes[5].width = Inches(31.60)
footer = layout.shapes[6]
footer.left = Inches(6.2)
footer.top = Inches(45.88)
footer.width = Inches(20.7)
footer.height = Inches(.57)
footer.text = "FTEC5660 Group Project     ResearchFit"
for p in footer.text_frame.paragraphs:
    p.alignment = PP_ALIGN.CENTER
    for run in p.runs:
        run.font.name = "Calibri"
        run.font.size = Pt(26)
        run.font.bold = True
        run.font.color.rgb = INK

text(7.45, .68, 24.7, 2.78,
     "ResearchFit: Matching Logic\nand Application Architecture",
     size=66, color=WHITE, bold=True, align=PP_ALIGN.CENTER)
text(7.45, 3.64, 24.7, .78,
     "FTEC5660 Group Project, December 2026",
     size=37, color=WHITE, align=PP_ALIGN.CENTER)

# One wide dark diagram echoes the source Markdown's Figure 1 without a grid of boxes.
shape(MSO_SHAPE.RECTANGLE, .55, 6.85, 32.0, 14.72, fill=DARK)
text(1.20, 7.24, 21.4, .83, "01  APPLICATION ARCHITECTURE",
     size=38, color=WHITE, bold=True)
text(1.20, 8.12, 25.4, .55,
     "Browser and FastAPI connect student evidence, faculty text, local ranking, and outreach",
     size=24, color=CYAN_PALE)
for x, color, name in [(25.4, CYAN, "Student"), (27.9, AMBER, "Faculty"), (30.3, PURPLE, "AI")]:
    shape(MSO_SHAPE.OVAL, x, 7.64, .19, .19, fill=color)
    text(x+.27, 7.53, 1.6, .38, name, size=19, color=WHITE)
text(1.80, 9.27, 6.45, .52, "BROWSER  studio.js + gateway.js",
     size=22, color=CYAN, bold=True)
arrow(8.55, 9.53, 10.38, 9.53, color=CYAN)
text(10.72, 9.27, 10.65, .52, "FASTAPI  students / matches / drafts",
     size=22, color=WHITE, bold=True)
arrow(3.18, 9.89, 3.18, 10.48, color=CYAN)

# Architecture connectors sit behind the nodes.
arrow(4.60, 12.00, 7.05, 12.00, color=CYAN)
arrow(9.92, 12.00, 12.34, 12.00, color=CYAN)
arrow(4.60, 16.48, 7.05, 16.48, color=AMBER)
arrow(9.92, 16.48, 12.34, 16.48, color=AMBER)
arrow(15.13, 12.00, 19.10, 13.55, color=CYAN)
arrow(15.13, 16.48, 19.10, 14.90, color=AMBER)
arrow(22.92, 14.25, 25.40, 14.25, color=CYAN)
arrow(28.28, 15.75, 28.28, 17.15, color=PURPLE)

node(MSO_SHAPE.OVAL, 1.75, 10.55, 2.85, 2.85, "Student", "CV + intent", stroke=CYAN)
node(MSO_SHAPE.DIAMOND, 7.05, 10.57, 2.87, 2.87, "DeepSeek", "Extract", stroke=PURPLE,
     title_size=24, detail_size=19)
node(MSO_SHAPE.CAN, 12.34, 10.57, 2.79, 2.87, "Session", "30 min", stroke=CYAN)
node(MSO_SHAPE.CAN, 1.75, 15.04, 2.85, 2.85, "TXT", "27 profiles", stroke=AMBER)
node(MSO_SHAPE.OVAL, 7.05, 15.04, 2.87, 2.87, "Read +", "extract", stroke=AMBER)
node(MSO_SHAPE.OVAL, 12.34, 15.04, 2.79, 2.87, "Faculty", "≤6 chunks", stroke=AMBER)
node(MSO_SHAPE.OVAL, 19.10, 12.27, 3.82, 3.82, "Local", "double max", stroke=CYAN,
     title_size=31, detail_size=22)
node(MSO_SHAPE.HEXAGON, 25.40, 12.30, 5.75, 3.70, "Rank + draft", "evidence and source",
     stroke=PURPLE, title_size=29, detail_size=22)
node(MSO_SHAPE.DIAMOND, 26.91, 17.13, 2.75, 2.75, "Optional", "AI polish", stroke=PURPLE,
     title_size=21, detail_size=18)
text(1.25, 19.17, 22.8, .88,
     "No runtime crawler     No student database or vector index     Source-linked results",
     size=24, color=WHITE, bold=True)

# Left: open timeline with circular milestones. The path choice is shown as three capsules.
section_heading(.70, 22.26, "02", "STUDENT-TO-DRAFT WORKFLOW", 15.45)
text(.72, 23.22, 15.35, .72,
     "Consent and review gates stay under student control",
     size=23, color=MUTED)
line(2.02, 25.03, 2.02, 42.57, color=CYAN, pt=5)
steps = [
    (25.00, "Upload CV", "PDF, DOCX, or TXT. DeepSeek consent starts extraction."),
    (27.63, "Check the extracted JSON", "The server checks each quote and its source location."),
    (30.26, "Confirm facts and purpose", "The student edits facts and chooses PhD, MPhil, or RA."),
    (32.89, "Choose a matching path", "The choice controls which student inputs are scored."),
    (35.52, "Match and inspect evidence", "Question paths need normalization consent. Experience only bypasses it."),
    (38.15, "Recheck source and draft", "The API re-runs matching before creating the bilingual base email."),
    (40.78, "Review, translate, copy", "Polishing is optional. The student decides whether to send."),
]
for i, (y, title, detail) in enumerate(steps, 1):
    shape(MSO_SHAPE.OVAL, 1.46, y, 1.12, 1.12,
          fill=NAVY if i in (1, 4, 7) else CYAN, stroke=WHITE, stroke_pt=2)
    text(1.47, y+.08, 1.10, .91, str(i), size=30,
         color=WHITE if i in (1, 4, 7) else NAVY,
         bold=True, align=PP_ALIGN.CENTER)
    text(3.17, y-.03, 12.65, .61, title, size=28, color=NAVY, bold=True)
    text(3.17, y+.66, 12.65, 1.00, detail, size=22, color=INK,
         valign=MSO_ANCHOR.TOP)

for x, w, name, fill in [
    (3.18, 3.58, "Regular: E + I", CYAN_PALE),
    (7.01, 3.47, "Explore: I", PURPLE_PALE),
    (10.73, 4.60, "Experience only: E", AMBER_PALE),
]:
    shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, 34.35, w, .56, fill=fill)
    text(x, 34.39, w, .43, name, size=20, color=NAVY, bold=True,
         align=PP_ALIGN.CENTER)
text(.78, 43.27, 15.23, .88,
     "If consent is declined, that model step stops. The system never sends the email.",
     size=21, color=MUTED)

# Right: circular scoring diagram. The arrows expose the candidate and score flow.
section_heading(17.00, 22.26, "03", "MATCHING COMPUTATION", 15.45)
text(17.02, 23.22, 15.25, .72,
     "Check the session and candidates before comparing local vectors",
     size=23, color=MUTED)

arrow(21.02, 26.56, 23.25, 28.67, color=CYAN)
arrow(29.45, 26.56, 26.93, 28.67, color=AMBER)
arrow(25.13, 31.21, 25.13, 32.00, color=NAVY)
arrow(24.05, 34.76, 21.72, 35.65, color=CYAN)
arrow(26.25, 34.76, 28.57, 35.65, color=PURPLE)

node(MSO_SHAPE.OVAL, 18.46, 24.32, 2.56, 2.56, "Session", "confirmed CV", stroke=CYAN,
     fill=CYAN_PALE, dark=False, title_size=22, detail_size=18)
node(MSO_SHAPE.OVAL, 27.02, 24.32, 2.56, 2.56, "Faculty", "TXT chunks", stroke=AMBER,
     fill=AMBER_PALE, dark=False, title_size=22, detail_size=18)
shape(MSO_SHAPE.DIAMOND, 23.34, 28.10, 3.56, 3.56,
      fill=WHITE, stroke=NAVY, stroke_pt=3)
text(23.75, 29.36, 2.75, .77, "Gate", size=30, color=NAVY,
     bold=True, align=PP_ALIGN.CENTER)
text(17.65, 28.72, 5.10, 1.65,
     "Only explicit topic exclusions apply. Invalid student state returns an error.",
     size=21, color=MUTED)
text(27.38, 28.72, 5.03, 1.65,
     "Approved + quote_ok + a valid research chunk. Failed profiles are excluded.",
     size=21, color=MUTED)
node(MSO_SHAPE.OVAL, 23.65, 32.04, 3.00, 3.00, "Vectors", "local cosine", stroke=NAVY,
     fill=WHITE, dark=False, title_size=25, detail_size=18)
node(MSO_SHAPE.OVAL, 19.12, 35.52, 3.12, 3.12, "E", "max experience", stroke=CYAN,
     fill=CYAN_PALE, dark=False, title_size=42, detail_size=18)
node(MSO_SHAPE.OVAL, 28.05, 35.52, 3.12, 3.12, "I", "max question", stroke=PURPLE,
     fill=PURPLE_PALE, dark=False, title_size=42, detail_size=18)
arrow(22.06, 37.42, 23.31, 39.24, color=CYAN)
arrow(28.19, 37.42, 26.96, 39.24, color=PURPLE)
node(MSO_SHAPE.OVAL, 23.25, 38.85, 3.73, 3.73, "S", "rank only", stroke=NAVY,
     fill=NAVY, title_size=48, detail_size=20)
text(17.15, 39.05, 5.72, 1.55,
     "E(p) = max over selected experiences and faculty chunks",
     size=21, color=INK)
text(27.28, 39.05, 5.31, 1.55,
     "I(p) = max over the active question and faculty chunks",
     size=21, color=INK)
for x, w, name, fill in [
    (17.32, 5.17, "Regular: S = 0.7E + 0.3I", CYAN_PALE),
    (22.82, 3.82, "Explore: S = I", PURPLE_PALE),
    (26.97, 5.28, "Experience only: S = E", AMBER_PALE),
]:
    shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, 42.62, w, .67, fill=fill)
    text(x, 42.66, w, .51, name, size=19, color=NAVY,
         bold=True, align=PP_ALIGN.CENTER)
text(17.18, 43.42, 15.25, .73,
     "r = (1 + cosine) / 2. Scores rank within a request, not admission odds.",
     size=21, color=MUTED, align=PP_ALIGN.CENTER)

text(.70, 44.76, 31.73, .48,
     "Source: researchfit_matching_and_architecture_en.md, based on working-tree code as of 7 Dec 2026.",
     size=18, color=MUTED, align=PP_ALIGN.CENTER)

prs.save(OUTPUT)
print(OUTPUT)
