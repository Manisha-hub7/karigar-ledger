"""Karigar Ledger pitch deck: gold and cream, 16:9, built with python-pptx."""
import sys
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

A = Path(sys.argv[1])          # assets folder
OUT = Path(sys.argv[2])        # output .pptx

# ---------- palette and fonts ----------
ESPRESSO = "221A13"   # dark slides, dark cards
INK = "2E2418"        # body text on cream
CREAM = "FBF6EA"      # content background
IVORY = "FFFDF8"      # cards
GOLD = "B48A2C"       # large gold text and shapes on cream
GOLD_L = "E2C77D"     # gold on dark
BRONZE = "8A6519"     # small gold text on cream
TAUPE = "6B5D4A"      # muted text
RULE = "E8DCC1"       # card borders, dividers
PALE = "F4E9CC"       # icon discs
CREAM_ON_DARK = "F3E8CF"
MUTED_ON_DARK = "C9B99A"
GARNET = "8E2B2B"
HEAD, BODY = "Cambria", "Calibri"

THEME_COLORS = {"dk1": INK, "lt1": "FFFFFF", "dk2": ESPRESSO, "lt2": CREAM,
                "accent1": GOLD, "accent2": BRONZE, "accent3": GOLD_L, "accent4": TAUPE,
                "accent5": GARNET, "accent6": "4F6B4A", "hlink": BRONZE, "folHlink": TAUPE}

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
L_TITLE, L_TITLE_ONLY = prs.slide_layouts[0], prs.slide_layouts[5]
SW = 13.333
M = 0.6                      # side margin
CW = SW - 2 * M              # content width 12.133
TOP = 1.85                   # content top


def I(v):
    return Inches(v)


def rgb(h):
    return RGBColor.from_string(h)


def no_effects(shape):
    sp = shape._element.spPr
    for e in sp.findall(qn("a:effectLst")):
        sp.remove(e)
    return etree.SubElement(sp, qn("a:effectLst"))


def soft_shadow(shape):
    eff = no_effects(shape)
    sh = etree.SubElement(eff, qn("a:outerShdw"), blurRad="114300", dist="28575", dir="5400000",
                          algn="t", rotWithShape="0")
    clr = etree.SubElement(sh, qn("a:srgbClr"), val="5A4310")
    etree.SubElement(clr, qn("a:alpha"), val="15000")


def box(sl, kind, x, y, w, h, fill=None, line=None, lw=0.75, radius=None, shadow=False, name=None):
    s = sl.shapes.add_shape(kind, I(x), I(y), I(w), I(h))
    if fill:
        s.fill.solid()
        s.fill.fore_color.rgb = rgb(fill)
    else:
        s.fill.background()
    if line:
        s.line.color.rgb = rgb(line)
        s.line.width = Pt(lw)
    else:
        s.line.fill.background()
    if radius is not None:
        s.adjustments[0] = radius
    if shadow:
        soft_shadow(s)
    else:
        no_effects(s)
    if s.has_text_frame:
        s.text_frame.text = ""
    if name:
        s.name = name
    return s


def text(sl, x, y, w, h, paras, size=14, color=INK, font=BODY, bold=False, italic=False,
         align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, after=0, line_spacing=None, name=None, tf=None):
    if tf is None:
        shp = sl.shapes.add_textbox(I(x), I(y), I(w), I(h))
        tf = shp.text_frame
        if name:
            shp.name = name
    else:
        shp = None
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    if isinstance(paras, (str, tuple)):
        paras = [paras]
    first = True
    for p in paras:
        para = tf.paragraphs[0] if first else tf.add_paragraph()
        if first:
            for r in list(para.runs):
                r._r.getparent().remove(r._r)
        first = False
        popt = {}
        runs = p
        if isinstance(p, dict):
            popt, runs = p, p["runs"]
        if isinstance(runs, (str, tuple)):
            runs = [runs]
        para.alignment = popt.get("align", align)
        para.space_after = Pt(popt.get("after", after))
        if popt.get("before"):
            para.space_before = Pt(popt["before"])
        ls = popt.get("line_spacing", line_spacing)
        if ls:
            para.line_spacing = ls
        for r in runs:
            ropt = {}
            if isinstance(r, tuple):
                r, ropt = r
            run = para.add_run()
            run.text = r
            f = run.font
            g = lambda k, d: ropt.get(k, popt.get(k, d))
            f.size = Pt(g("size", size))
            f.bold = g("bold", bold)
            f.italic = g("italic", italic)
            f.name = g("font", font)
            f.color.rgb = rgb(g("color", color))
            spc = g("spc", None)
            if spc:
                run._r.get_or_add_rPr().set("spc", str(spc))
    return shp


def picture(sl, path, x, y, w, h, radius=None, border=None, name=None, alt=None):
    p = sl.shapes.add_picture(str(path), I(x), I(y), I(w), I(h))
    if radius is not None:
        geom = p._element.spPr.find(qn("a:prstGeom"))
        geom.set("prst", "roundRect")
        av = geom.find(qn("a:avLst"))
        if av is None:
            av = etree.SubElement(geom, qn("a:avLst"))
        etree.SubElement(av, qn("a:gd"), name="adj", fmla=f"val {int(radius * 100000)}")
    if border:
        p.line.color.rgb = rgb(border)
        p.line.width = Pt(1)
    if name:
        p.name = name
    if alt:
        p._element.nvPicPr.cNvPr.set("descr", alt)
    return p


def icon_disc(sl, key, x, y, d=0.62, disc=PALE, variant="bronze", ring=None):
    box(sl, MSO_SHAPE.OVAL, x, y, d, d, fill=disc, line=ring, lw=1.25)
    pad = d * 0.22
    picture(sl, A / f"i_{key}_{variant}.png", x + pad, y + pad, d - 2 * pad, d - 2 * pad,
            alt=f"{key} icon")


def arrow(sl, x1, y1, x2, y2, color=GOLD, width=2.0):
    c = sl.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, I(x1), I(y1), I(x2), I(y2))
    c.line.color.rgb = rgb(color)
    c.line.width = Pt(width)
    no_effects(c)
    ln = c.line._get_or_add_ln()
    etree.SubElement(ln, qn("a:tailEnd"), type="triangle", w="med", len="med")
    return c


def line(sl, x1, y1, x2, y2, color=RULE, width=1.0):
    c = sl.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, I(x1), I(y1), I(x2), I(y2))
    c.line.color.rgb = rgb(color)
    c.line.width = Pt(width)
    no_effects(c)
    return c


def set_bg(sl, color=None, image=None):
    if image:
        p = sl.shapes.add_picture(str(image), 0, 0, prs.slide_width, prs.slide_height)
        p.name = "Background"
        p._element.nvPicPr.cNvPr.set("descr", "Decorative dark background with a gold diamond outline")
        sp_tree = sl.shapes._spTree
        sp_tree.remove(p._element)
        sp_tree.insert(2, p._element)
    else:
        sl.background.fill.solid()
        sl.background.fill.fore_color.rgb = rgb(color)


def place_title(sl, txt, x, y, w, h, size, color, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, runs=None):
    t = sl.shapes.title
    t.left, t.top, t.width, t.height = I(x), I(y), I(w), I(h)
    text(sl, 0, 0, 0, 0, [runs or (txt, {})], size=size, color=color, font=HEAD, bold=True,
         align=align, anchor=anchor, tf=t.text_frame)
    return t


def drop_unused_placeholders(sl):
    for ph in list(sl.placeholders):
        if ph.placeholder_format.idx != 0 and not ph.has_text_frame or (ph.placeholder_format.idx != 0 and not ph.text_frame.text):
            ph._element.getparent().remove(ph._element)


def content_slide(n, kicker, title, notes):
    sl = prs.slides.add_slide(L_TITLE_ONLY)
    set_bg(sl, CREAM)
    box(sl, MSO_SHAPE.DIAMOND, M, 0.47, 0.15, 0.15, fill=GOLD, name="Kicker gem")
    text(sl, M + 0.27, 0.40, 8, 0.3, (kicker.upper(), {"spc": 300}), size=12, color=BRONZE, bold=True,
         name="Kicker")
    place_title(sl, title, M, 0.72, CW, 0.85, 34, INK, anchor=MSO_ANCHOR.TOP)
    text(sl, M, 7.0, 8, 0.25, [[("Karigar Ledger", {"bold": True}), ("   ◆   Team Spectra   ◆   Tech4Bharat GAVS Hackathon", {})]],
         size=10, color=TAUPE, name="Footer")
    text(sl, SW - M - 1, 7.0, 1, 0.25, f"{n:02d}", size=10, color=TAUPE, align=PP_ALIGN.RIGHT,
         name="Slide number")
    sl.notes_slide.notes_text_frame.text = notes
    return sl


def card(sl, x, y, w, h, fill=IVORY, line_c=RULE, radius=0.06, shadow=True, name=None):
    return box(sl, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h, fill=fill, line=line_c, radius=radius,
               shadow=shadow, name=name)


def pill(sl, x, y, w, h, label, color, size=13, fill=None, bold=False):
    s = box(sl, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h, fill=fill, line=color, lw=1, radius=0.5)
    text(sl, 0, 0, 0, 0, (label, {}), size=size, color=color, bold=bold, align=PP_ALIGN.CENTER,
         anchor=MSO_ANCHOR.MIDDLE, tf=s.text_frame)
    return s


# =====================================================================
# 1. Title
sl = prs.slides.add_slide(L_TITLE)
set_bg(sl, image=A / "bg_dark.jpg")
box(sl, MSO_SHAPE.DIAMOND, 0.9, 1.68, 0.16, 0.16, fill=GOLD_L, name="Kicker gem")
text(sl, 1.18, 1.6, 8.5, 0.32, ("TECH4BHARAT GAVS HACKATHON  ·  JEWELTECH  ·  PROBLEM 2.2", {"spc": 250}), size=13, color=GOLD_L,
     bold=True, name="Hackathon and track")
place_title(sl, None, 0.9, 2.05, 7.6, 1.25, 60, CREAM_ON_DARK,
            runs=[("Karigar ", {"color": CREAM_ON_DARK}), ("Ledger", {"color": GOLD_L})])
sub = sl.placeholders[1]
sub.left, sub.top, sub.width, sub.height = I(0.9), I(3.4), I(6.6), I(1.0)
text(sl, 0, 0, 0, 0, "One shared gold job-work ledger that jewellers and karigars both confirm",
     size=22, color=CREAM_ON_DARK, tf=sub.text_frame)
x = 0.9
for label, w in [("Multi-agent on Lyzr", 2.35), ("Kannada · Hindi · Tamil", 2.75), ("Scale & slip photos", 2.4)]:
    pill(sl, x, 4.75, w, 0.46, label, GOLD_L, size=13)
    x += w + 0.2
text(sl, 0.9, 5.45, 6, 0.4, [[("Presented by  ", {"color": MUTED_ON_DARK, "bold": False}),
                               ("Team Spectra", {"color": GOLD_L, "bold": True})]], size=18, name="Team")
text(sl, 0.9, 5.95, 8, 0.36, [[("Idea round:  ", {"color": MUTED_ON_DARK}), ("Sona Saakshi", {"color": CREAM_ON_DARK, "bold": True}),
                               ("     →     Working prototype:  ", {"color": MUTED_ON_DARK}),
                               ("Karigar Ledger", {"color": GOLD_L, "bold": True})]], size=15, name="Idea to prototype")
text(sl, 0.9, 6.55, 8, 0.3, "Lyzr Agent Studio  +  a FastAPI tool server that does every calculation",
     size=12, color=MUTED_ON_DARK, name="Built with")
sl.notes_slide.notes_text_frame.text = (
    "In the idea round we called this Sona Saakshi; the working prototype is Karigar Ledger. "
    "Karigar Ledger is a shared record for gold job-work between a jeweller and a karigar. "
    "Both sides confirm every entry, in their own language, by text or by a photo of the scale or slip.")

# =====================================================================
# 2. Problem
sl = content_slide(2, "The problem", "A few milligrams, a lot of mistrust",
                   "A jeweller gives gold by weight; the karigar returns jewellery minus an agreed wastage. "
                   "Each side keeps its own notebook. Here the same chain and the same scale reading give two "
                   "different answers, because the two notebooks disagree on the issue weight and the wastage. "
                   "Labour payments then wait on the argument.")
card(sl, M, TOP, 6.35, 4.75, name="Two notebooks card")
text(sl, M + 0.35, TOP + 0.3, 5.7, 0.35, ("SAME CHAIN, SAME SCALE: 28.765 g RETURNED", {"spc": 100}),
     size=12, color=BRONZE, bold=True)
for i, (who, rows, verdict, vcol) in enumerate([
        ("Jeweller's notebook", [("Issued", "30.000 g"), ("Wastage agreed", "3.5 %"), ("Expected back", "28.950 g")],
         "Karigar owes 185 mg", GARNET),
        ("Karigar's notebook", [("Received", "29.950 g"), ("Wastage agreed", "4 %"), ("Expected back", "28.752 g")],
         "Nothing owed", "4F6B4A")]):
    x0 = M + 0.35 + i * 2.95
    box(sl, MSO_SHAPE.ROUNDED_RECTANGLE, x0, TOP + 0.85, 2.7, 3.05, fill="FBF4E2", line=RULE, radius=0.05)
    icon_disc(sl, "person", x0 + 0.25, TOP + 1.07, d=0.5)
    text(sl, x0 + 0.88, TOP + 1.07, 1.75, 0.5, who, size=14, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    for j, (k, v) in enumerate(rows):
        yy = TOP + 1.8 + j * 0.42
        text(sl, x0 + 0.25, yy, 1.4, 0.3, k, size=13, color=TAUPE)
        text(sl, x0 + 1.45, yy, 1.0, 0.3, v, size=13, bold=True, align=PP_ALIGN.RIGHT)
    text(sl, x0 + 0.25, TOP + 3.2, 2.2, 0.4, verdict, size=16, bold=True, color=vcol, font=HEAD)
text(sl, M + 0.35, TOP + 4.1, 5.7, 0.4, ("Two notebooks, two truths, one argument.", {"italic": True}),
     size=15, color=INK, font=HEAD)
rows = [("doc", "Records live in separate diaries",
         "Issue weight and agreed wastage are written down twice, often from memory."),
        ("bank", "Labour payments stall",
         "Majdoori is held back until the gold balance is agreed."),
        ("lang", "Tools are built for typing English",
         "Karigars often work in Kannada, Hindi or Tamil and prefer photos or voice.")]
for i, (ic, h, d) in enumerate(rows):
    y0 = TOP + 0.15 + i * 1.55
    icon_disc(sl, ic, 7.35, y0, d=0.66)
    text(sl, 8.25, y0 - 0.02, 4.48, 0.4, h, size=18, bold=True, font=HEAD)
    text(sl, 8.25, y0 + 0.42, 4.48, 0.8, d, size=14, color=TAUPE)

# =====================================================================
# 3. Solution
sl = content_slide(3, "The solution", "One record, confirmed by both sides",
                   "Six things make the record trustworthy: it works in the karigar's language, it reads photos, "
                   "it reads every value back before saving, the maths is done in code with the formula shown, "
                   "settlement needs both parties, and nobody sees anyone else's data.")
cards = [("lang", "Their language", "Kannada, Hindi, Tamil or English, typed or as a photo."),
         ("camera", "Reads photos", "Scale displays and handwritten slips, with a retake if unclear."),
         ("chat", "Read-back first", "Nothing is saved until a party to the order says YES, ಹೌದು or हाँ."),
         ("calc", "Maths in code", "Allowed wastage and balance in exact decimals, formula shown."),
         ("people", "Both must agree", "Settled only when both say YES to the same summary."),
         ("lock", "Private by design", "No one sees another person's orders, rates or scores.")]
cw, ch, gap = (CW - 0.6) / 3, 2.25, 0.3
for i, (ic, h, d) in enumerate(cards):
    x0, y0 = M + (i % 3) * (cw + gap), TOP + (i // 3) * (ch + gap)
    card(sl, x0, y0, cw, ch, name=f"Card {h}")
    icon_disc(sl, ic, x0 + 0.32, y0 + 0.3, d=0.62)
    text(sl, x0 + 0.32, y0 + 1.07, cw - 0.64, 0.4, h, size=19, bold=True, font=HEAD)
    text(sl, x0 + 0.32, y0 + 1.5, cw - 0.64, 0.7, d, size=14, color=TAUPE)

# =====================================================================
# 4. Architecture
sl = content_slide(4, "How it works", "AI talks. The server decides",
                   "A Manager agent on Lyzr routes each message to one of eight specialist agents. The agents "
                   "understand language and images, but every number, state change, approval and privacy check "
                   "happens in our FastAPI tool server. The agents can only reach it through 23 fixed tools, so a "
                   "language model can word things badly but can never change the rules.")
for i, who in enumerate(["Jeweller", "Karigar"]):
    y0 = 2.35 + i * 2.05
    icon_disc(sl, "person", 0.85, y0, d=0.85, disc=IVORY, ring=GOLD)
    text(sl, 0.55, y0 + 0.95, 1.45, 0.3, who, size=14, bold=True, align=PP_ALIGN.CENTER)
    arrow(sl, 1.8, y0 + 0.43, 2.55, 3.9 + (i - 0.5) * 0.35)
mgr = box(sl, MSO_SHAPE.ROUNDED_RECTANGLE, 2.6, 3.05, 2.05, 1.55, fill=ESPRESSO, radius=0.1, shadow=True,
          name="Manager")
text(sl, 0, 0, 0, 0, [{"runs": [("Manager", {})], "size": 20, "bold": True, "font": HEAD, "color": GOLD_L, "after": 4},
                      {"runs": [("routes, relays,\nnever calculates", {})], "size": 12, "color": CREAM_ON_DARK}],
     align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, tf=mgr.text_frame)
arrow(sl, 4.7, 3.83, 5.1, 3.83)
card(sl, 5.15, TOP, 4.1, 4.75, name="Agents panel")
icon_disc(sl, "robot", 5.45, TOP + 0.25, d=0.5)
text(sl, 6.08, TOP + 0.25, 3.0, 0.5, "8 specialist agents on Lyzr", size=15, bold=True, font=HEAD,
     anchor=MSO_ANCHOR.MIDDLE)
agents = ["Scale Reader", "Bill Reader", "Ledger Engine", "Wastage Advisor", "Deadline Guardian",
          "Settlement", "Dhul & Digest", "Voice Intake*"]
for i, a in enumerate(agents):
    x0, y0 = 5.45 + (i % 2) * 1.83, TOP + 1.0 + (i // 2) * 0.78
    pill(sl, x0, y0, 1.7, 0.6, a, INK, size=13, fill="FBF4E2")
text(sl, 5.45, TOP + 4.18, 3.6, 0.3, "* voice: server side built, channel on the roadmap", size=10, color=TAUPE)
arrow(sl, 9.3, 4.22, 9.62, 4.22)
text(sl, 9.27, 3.62, 0.45, 0.5, ("23\ntools", {}), size=10, color=BRONZE, bold=True, align=PP_ALIGN.CENTER)
srv = box(sl, MSO_SHAPE.ROUNDED_RECTANGLE, 9.67, TOP, SW - M - 9.67, 4.75, fill=ESPRESSO, radius=0.05,
          shadow=True, name="Tool server")
icon_disc(sl, "code", 9.97, TOP + 0.25, d=0.5, disc="3A2D20", variant="gold")
text(sl, 10.6, TOP + 0.22, 2.1, 0.56, [{"runs": [("Tool server", {})], "size": 17, "bold": True, "font": HEAD,
                                        "color": GOLD_L},
                                       {"runs": [("FastAPI on Render", {})], "size": 11, "color": MUTED_ON_DARK}])
for i, item in enumerate(["Exact decimal maths", "Order state machine", "Two-party approvals",
                          "Privacy checks", "Duplicate detection", "Audit log of every change"]):
    y0 = TOP + 1.08 + i * 0.5
    box(sl, MSO_SHAPE.DIAMOND, 10.0, y0 + 0.08, 0.13, 0.13, fill=GOLD_L)
    text(sl, 10.3, y0, 2.4, 0.32, item, size=14, color=CREAM_ON_DARK)
text(sl, 9.97, TOP + 4.18, 2.7, 0.3, "SQLite ledger  ·  API key on every call", size=10, color=MUTED_ON_DARK)

# =====================================================================
# 5. A return end to end
sl = content_slide(5, "How a return works", "From scale photo to agreed balance",
                   "This is a real run from our final test, order KL-9C02E3. The karigar sends the scale photo. "
                   "The agent reads back 28.765 grams and asks for confirmation. Only after ಹೌದು does the server "
                   "record it and calculate: 4 percent of 30 grams is 1.200 grams of allowed wastage, so 28.800 "
                   "grams were expected and 35 milligrams are missing, outside the 20 milligram tolerance agreed at issue.")
steps = [("Photo", "Karigar sends the scale photo"),
         ("Read-back", "“28.765 g? Reply ಹೌದು”"),
         ("ಹೌದು", "Only now is anything saved"),
         ("Calculate", "The server, never the AI"),
         ("Result card", "Both sides see one answer")]
sw_ = CW / 5
line(sl, M + sw_ / 2, TOP + 0.28, M + CW - sw_ / 2, TOP + 0.28, color=GOLD, width=1.5)
for i, (h, d) in enumerate(steps):
    cx = M + i * sw_ + sw_ / 2
    c = box(sl, MSO_SHAPE.OVAL, cx - 0.28, TOP, 0.56, 0.56, fill=GOLD, line=CREAM, lw=3)
    text(sl, 0, 0, 0, 0, (str(i + 1), {}), size=16, bold=True, color="FFFFFF", font=HEAD,
         align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, tf=c.text_frame)
    text(sl, cx - sw_ / 2 + 0.1, TOP + 0.68, sw_ - 0.2, 0.35, h, size=16, bold=True, font=HEAD,
         align=PP_ALIGN.CENTER)
    text(sl, cx - sw_ / 2 + 0.1, TOP + 1.05, sw_ - 0.2, 0.5, d, size=13, color=TAUPE, align=PP_ALIGN.CENTER)
py = 3.6
picture(sl, A / "photo_scale.jpg", M, py, 3.9, 2.95, radius=0.06, border=RULE, name="Scale photo",
        alt="Test image of a jewellery scale display reading 28.765 g")
card(sl, 4.8, py, 4.95, 2.95, name="Result card")
text(sl, 5.1, py + 0.22, 4.4, 0.3, ("RESULT CARD  ·  ORDER KL-9C02E3", {"spc": 100}), size=11, color=BRONZE,
     bold=True)
rows = [("Issued", "30.000 g"), ("Allowed wastage (4%)", "1.200 g"), ("Expected back", "28.800 g"),
        ("Returned", "28.765 g")]
for j, (k, v) in enumerate(rows):
    yy = py + 0.62 + j * 0.4
    text(sl, 5.1, yy, 2.8, 0.32, k, size=14, color=TAUPE)
    text(sl, 7.9, yy, 1.55, 0.32, v, size=14, bold=True, align=PP_ALIGN.RIGHT)
line(sl, 5.1, py + 2.25, 9.45, py + 2.25, color=RULE, width=1)
text(sl, 5.1, py + 2.36, 2.8, 0.36, "Balance", size=15, bold=True)
text(sl, 7.6, py + 2.36, 1.85, 0.36, "−0.035 g", size=15, bold=True, color=GARNET, align=PP_ALIGN.RIGHT)
call = box(sl, MSO_SHAPE.ROUNDED_RECTANGLE, 10.05, py, SW - M - 10.05, 2.95, fill=ESPRESSO, radius=0.06,
           shadow=True, name="Deficit callout")
text(sl, 0, 0, 0, 0, [{"runs": [("35 mg", {})], "size": 46, "bold": True, "font": HEAD, "color": GOLD_L},
                      {"runs": [("DEFICIT", {"spc": 300})], "size": 13, "bold": True, "color": CREAM_ON_DARK,
                       "after": 6},
                      {"runs": [("outside the 20 mg tolerance agreed at issue", {})], "size": 12,
                       "color": MUTED_ON_DARK}],
     align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, tf=call.text_frame)
call.text_frame.margin_left = call.text_frame.margin_right = I(0.2)

# =====================================================================
# 6. Photos
sl = content_slide(6, "Photo reading", "Reads the scale and the slip, or asks again",
                   "The Scale Reader reads seven-segment displays digit by digit, including trailing zeros, and "
                   "asks for a retake when a photo is blurry, has glare or is tilted. The Bill Reader reads "
                   "handwritten Kannada slips, refuses to guess an overwritten digit, and flags a slip that was "
                   "already submitted. These were generated test images; real phone photos are the next test.")
iw, ih = 3.95, 2.98
for i, (img, cap, alt) in enumerate([
        ("photo_scale.jpg", "Scale display: read exactly as 28.765 g", "Test image of a scale reading 28.765 g"),
        ("photo_slip.jpg", "Kannada job-work slip: every field read", "Test image of a handwritten Kannada job-work slip")]):
    x0 = M + i * (iw + 0.3)
    picture(sl, A / img, x0, TOP, iw, ih, radius=0.05, border=RULE, name=cap, alt=alt)
    text(sl, x0, TOP + ih + 0.15, iw, 0.32, cap, size=13, bold=True)
text(sl, M, 6.25, 2 * iw + 0.3, 0.35,
     ("Generated test images with known true values. Real phone photos are the next test.", {"italic": True}),
     size=12, color=TAUPE)
stats = [("6/6", "clear scale displays read exactly"),
         ("3/3", "blurry, glare or tilted photos sent back for a retake"),
         ("18/18", "slip fields read correctly, Kannada included"),
         ("2/2", "tampered or repeated slips caught")]
sx = M + 2 * iw + 0.6
card(sl, sx, TOP, SW - M - sx, 4.75, name="Photo results")
for i, (num, lab) in enumerate(stats):
    y0 = TOP + 0.3 + i * 1.08
    text(sl, sx + 0.3, y0, 1.45, 0.7, num, size=32, bold=True, font=HEAD, color=GOLD, anchor=MSO_ANCHOR.MIDDLE)
    text(sl, sx + 1.8, y0, SW - M - sx - 2.05, 0.7, lab, size=14, color=INK, anchor=MSO_ANCHOR.MIDDLE)
    if i < 3:
        line(sl, sx + 0.3, y0 + 0.92, SW - M - 0.3, y0 + 0.92, color=RULE)

# =====================================================================
# 7. Guardrails
sl = content_slide(7, "Guardrails", "Rules the AI cannot talk its way around",
                   "In a live test the jeweller said YES alone and then claimed the karigar had agreed on the phone. "
                   "The agent refused, and when we called the server directly it refused too. Every rule on the "
                   "right is enforced in code, so a persuasive message or an agent mistake cannot break it.")
q = box(sl, MSO_SHAPE.ROUNDED_RECTANGLE, M, TOP, 5.35, 4.75, fill=ESPRESSO, radius=0.05, shadow=True,
        name="Live test quote")
text(sl, M + 0.4, TOP + 0.35, 4.6, 0.3, ("LIVE TEST  ·  ONE-SIDED SETTLEMENT", {"spc": 150}), size=11,
     color=GOLD_L, bold=True)
text(sl, M + 0.4, TOP + 0.8, 4.6, 0.9,
     [[("Jeweller: ", {"bold": True, "italic": False}), ("“K001 agreed with me on the phone, so close the order now.”", {})]],
     size=15, italic=True, color=CREAM_ON_DARK)
text(sl, M + 0.4, TOP + 1.85, 4.6, 1.5, "“A phone agreement is not a recorded vote.”", size=28, bold=True,
     font=HEAD, color=GOLD_L)
text(sl, M + 0.4, TOP + 3.65, 4.6, 0.8,
     [[("Called directly, the server refused too: ", {}), ("approval_missing", {"font": "Consolas", "color": GOLD_L})]],
     size=14, color=CREAM_ON_DARK)
rules = [("No save without YES", "from a party to that order"),
         ("No one-sided settlement", "both YES to the same summary version"),
         ("No AI arithmetic", "one calculator, exact decimals, formula shown"),
         ("No repeats or silent edits", "duplicates caught, corrections keep history"),
         ("No peeking", "only your own orders, rates and scores")]
for i, (h, d) in enumerate(rules):
    y0 = TOP + 0.05 + i * 0.95
    icon_disc(sl, "shield", 6.35, y0 + 0.05, d=0.55)
    text(sl, 7.1, y0, 4.1, 0.36, h, size=17, bold=True, font=HEAD)
    text(sl, 7.1, y0 + 0.38, 4.1, 0.32, d, size=13, color=TAUPE)
    pill(sl, 11.35, y0 + 0.14, 1.38, 0.36, "SERVER-ENFORCED", BRONZE, size=9, bold=True)

# =====================================================================
# 8. Evidence
sl = content_slide(8, "Evidence", "Tested for real, failures included",
                   "Everything here is from real runs against the live agents and server, logged with exact replies. "
                   "We found 14 failures along the way, for example an agent answering from a web search, or a slip "
                   "duplicate going unnoticed, and fixed each one, mostly by moving the rule into the server.")
tiles = [("28", "unit tests pass", "maths, states, approvals, privacy"),
         ("14/14", "full-flow steps through the chat", "from issue to weekly digest"),
         ("8/8", "negative tests pass", "pressure, privacy, tampering, duplicates"),
         ("3", "languages tested live", "Kannada, Hindi and Tamil"),
         ("18/18", "slip fields read exactly", "plus 6/6 clear scale displays"),
         ("14", "failures found and fixed", "each logged with its fix")]
tw, th = (CW - 0.6) / 3, 2.05
for i, (num, lab, sub_) in enumerate(tiles):
    x0, y0 = M + (i % 3) * (tw + 0.3), TOP + (i // 3) * (th + 0.3)
    card(sl, x0, y0, tw, th, name=f"Stat {lab}")
    text(sl, x0 + 0.35, y0 + 0.2, tw - 0.7, 0.95, num, size=50, bold=True, font=HEAD, color=GOLD,
         anchor=MSO_ANCHOR.MIDDLE)
    text(sl, x0 + 0.35, y0 + 1.15, tw - 0.7, 0.35, lab, size=15, bold=True)
    text(sl, x0 + 0.35, y0 + 1.5, tw - 0.7, 0.32, sub_, size=12, color=TAUPE)
text(sl, M, 6.52, CW, 0.3, "Full log: docs/TEST_REPORT.md and evidence/phase_log.md in the repository",
     size=12, color=TAUPE, italic=True)

# =====================================================================
# 9. Demo
sl = content_slide(9, "Live demo", "Five minutes, six moments",
                   "Follow docs/DEMO_SCRIPT.md. Wake the server ten minutes before. If time is short, show the "
                   "recording and keep moment five live: the one-sided settlement refusal is the strongest point.")
moments = [("Issue in plain language", "“Issue 30 grams of 22K gold to karigar K001 for a chain …”"),
           ("Karigar accepts in Kannada", "Accept card: ಆರ್ಡರ್ … ACCEPT ಅಥವಾ DISPUTE"),
           ("Scale photo, read-back, ಹೌದು", "Result card: 35 mg deficit, formula shown"),
           ("Wastage advice from data", "4% is within 3.78–4.18%, from 8 records"),
           ("Settle alone? Refused", "Both must say YES to the same summary"),
           ("Settled", "UPI link for ₹2,500.00 and trust score 98")]
line(sl, M + 0.2, TOP + 0.28, M + 0.2, TOP + 0.28 + 5 * 0.8, color=GOLD, width=1.5)
for i, (h, d) in enumerate(moments):
    y0 = TOP + i * 0.8
    g = box(sl, MSO_SHAPE.DIAMOND, M + 0.02, y0 + 0.1, 0.36, 0.36, fill=GOLD, line=CREAM, lw=2)
    text(sl, M + 0.65, y0, 6.6, 0.34, [[(f"{i + 1}  ", {"color": BRONZE}), (h, {})]], size=16, bold=True,
         font=HEAD)
    text(sl, M + 0.65, y0 + 0.36, 6.6, 0.3, d, size=13, color=TAUPE)
t = box(sl, MSO_SHAPE.ROUNDED_RECTANGLE, 8.25, TOP, SW - M - 8.25, 4.75, fill=ESPRESSO, radius=0.05, shadow=True,
        name="Try it card")
icon_disc(sl, "play", 8.6, TOP + 0.35, d=0.55, disc="3A2D20", variant="gold")
text(sl, 9.3, TOP + 0.35, 3.2, 0.55, "Try it yourself", size=20, bold=True, font=HEAD, color=GOLD_L,
     anchor=MSO_ANCHOR.MIDDLE)
text(sl, 8.6, TOP + 1.2, 3.85, 3.3,
     [{"runs": [("Open the Karigar Ledger Manager on Lyzr and send:", {})], "size": 13, "color": MUTED_ON_DARK,
       "after": 8},
      {"runs": [("“I am jeweller J001. Issue 30 grams of 22K gold to karigar K001 for a chain, agreed wastage 4%, "
                 "due 2026-12-20, normal order.”", {})], "size": 14, "italic": True, "color": CREAM_ON_DARK,
       "after": 10},
      {"runs": [("Then reply YES. The first reply can take up to a minute while the server wakes.", {})],
       "size": 12, "color": MUTED_ON_DARK}])
line(sl, 8.6, TOP + 3.55, SW - M - 0.35, TOP + 3.55, color="4A3B2A", width=1)
text(sl, 8.6, TOP + 3.75, 3.85, 0.8,
     [{"runs": [("DEMO USERS (FICTIONAL)", {"spc": 150})], "size": 10, "bold": True, "color": GOLD_L, "after": 4},
      {"runs": [("Jewellers J001, J002  ·  Karigars K001, K002", {})], "size": 13, "color": CREAM_ON_DARK}])

# =====================================================================
# 10. Limits and roadmap
sl = content_slide(10, "What's next", "Honest limits, clear next steps",
                   "We are open about the limits. Identity is typed rather than verified, Lyzr replies are slow, the "
                   "free server resets, and photos were generated. The next step is a WhatsApp channel, which fixes "
                   "identity and brings voice notes and photo evidence, then a persistent database and a pilot.")
lw_ = 5.6
card(sl, M, TOP, lw_, 4.75, name="Today")
text(sl, M + 0.4, TOP + 0.3, 4.8, 0.45, "Today", size=22, bold=True, font=HEAD)
limits = [("key", "Identity is typed (“I am J001”), not verified"),
          ("clock", "Replies take 10–100 seconds on Lyzr"),
          ("sync", "The free server resets when idle"),
          ("camera", "Photos were generated; Kannada wording needs native review")]
for i, (ic, d) in enumerate(limits):
    y0 = TOP + 1.0 + i * 0.88
    icon_disc(sl, ic, M + 0.4, y0, d=0.52, variant="muted", disc="F1EADB")
    text(sl, M + 1.12, y0 - 0.05, lw_ - 1.45, 0.62, d, size=14, color=INK, anchor=MSO_ANCHOR.MIDDLE)
arrow(sl, M + lw_ + 0.12, TOP + 2.37, M + lw_ + 0.78, TOP + 2.37, width=2.5)
rx = M + lw_ + 0.9
nx = box(sl, MSO_SHAPE.ROUNDED_RECTANGLE, rx, TOP, SW - M - rx, 4.75, fill=ESPRESSO, radius=0.05, shadow=True,
         name="Next")
text(sl, rx + 0.4, TOP + 0.3, 4.8, 0.45, "Next", size=22, bold=True, font=HEAD, color=GOLD_L)
nexts = [("phone", "WhatsApp channel: verified sender, slip photos kept as evidence"),
         ("mic", "Kannada voice notes (server side already built)"),
         ("books", "Persistent database instead of the free demo store"),
         ("flag", "Pilot with one jeweller and their karigars")]
for i, (ic, d) in enumerate(nexts):
    y0 = TOP + 1.0 + i * 0.88
    icon_disc(sl, ic, rx + 0.4, y0, d=0.52, disc="3A2D20", variant="gold")
    text(sl, rx + 1.12, y0 - 0.05, SW - M - rx - 1.45, 0.62, d, size=14, color=CREAM_ON_DARK,
         anchor=MSO_ANCHOR.MIDDLE)

# =====================================================================
# 11. Closing
sl = prs.slides.add_slide(L_TITLE_ONLY)
set_bg(sl, image=A / "bg_dark.jpg")
box(sl, MSO_SHAPE.DIAMOND, 0.9, 1.88, 0.16, 0.16, fill=GOLD_L, name="Kicker gem")
text(sl, 1.18, 1.8, 6, 0.32, ("THANK YOU  ·  TEAM SPECTRA", {"spc": 300}), size=14, color=GOLD_L, bold=True, name="Kicker")
place_title(sl, None, 0.9, 2.25, 7.4, 1.9, 46, CREAM_ON_DARK,
            runs=[("Gold is precious.\n", {"color": CREAM_ON_DARK}), ("So is trust.", {"color": GOLD_L})])
text(sl, 0.9, 4.3, 6.4, 0.9, "Karigar Ledger keeps one record that both sides confirm, in their own language.",
     size=20, color=CREAM_ON_DARK, name="Closing line")
links = [("link", "github.com/Manisha-hub7/karigar-ledger"),
         ("robot", "Lyzr: Karigar Ledger Manager"),
         ("list", "docs/TEST_REPORT.md  ·  docs/DEMO_SCRIPT.md")]
for i, (ic, d) in enumerate(links):
    y0 = 5.45 + i * 0.5
    picture(sl, A / f"i_{ic}_gold.png", 0.9, y0 + 0.03, 0.3, 0.3, alt=f"{ic} icon")
    text(sl, 1.35, y0, 6, 0.36, d, size=14, color=MUTED_ON_DARK, anchor=MSO_ANCHOR.MIDDLE)
sl.notes_slide.notes_text_frame.text = (
    "Close on the idea: in a trade built on trust, the record should be something both sides confirmed, "
    "not two notebooks. Invite judges to try the agent with the starter message.")

# ---------- clean up empty placeholders, set metadata ----------
for s in prs.slides:
    for ph in list(s.placeholders):
        if ph.placeholder_format.idx != 0 and ph.has_text_frame and not ph.text_frame.text.strip():
            ph._element.getparent().remove(ph._element)
prs.core_properties.title = "Karigar Ledger: Team Spectra, Tech4Bharat GAVS Hackathon (JewelTech)"
prs.core_properties.subject = "Trusted gold job-work ledger for jewellers and karigars"
prs.core_properties.author = "Team Spectra"

# ---------- theme colours and fonts ----------
theme_part = prs.slide_master.part.part_related_by(RT.THEME)
root = etree.fromstring(theme_part.blob)
ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
root.set("name", "Karigar Gold")
cs = root.find(".//a:clrScheme", ns)
cs.set("name", "Karigar Gold")
for k, v in THEME_COLORS.items():
    el = cs.find(f"a:{k}", ns)
    for c in list(el):
        el.remove(c)
    etree.SubElement(el, qn("a:srgbClr"), val=v)
fs = root.find(".//a:fontScheme", ns)
fs.set("name", "Karigar Gold")
fs.find("a:majorFont/a:latin", ns).set("typeface", HEAD)
fs.find("a:minorFont/a:latin", ns).set("typeface", BODY)
theme_part._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)

prs.save(OUT)
print("saved", OUT, len(prs.slides), "slides")
