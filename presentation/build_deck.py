"""Builds presentation/MA-RECON_presentation.pptx (editable, native charts and shapes).

Run from the SP folder:  .venv/Scripts/python presentation/build_deck.py
All numbers come from RESULTS.md (runs/*/results*.csv); image panels from presentation/make_figures.py.
"""
import os

import numpy as np
from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION, XL_TICK_LABEL_POSITION, XL_TICK_MARK
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

HERE = os.path.dirname(os.path.abspath(__file__))
FIG = os.path.join(HERE, "fig")
OUT = os.path.join(HERE, "MA-RECON_presentation.pptx")
TOTAL_MAIN = 14

# ---------------------------------------------------------------- style
NAVY = RGBColor(0x1B, 0x2A, 0x4A)
TEXT = RGBColor(0x2D, 0x37, 0x48)
MUTED = RGBColor(0x6B, 0x72, 0x80)
ACCENT = RGBColor(0xC8, 0x64, 0x0A)          # the one accent: our findings and fixes
ACCENT_TINT = RGBColor(0xFD, 0xF0, 0xE1)
CARD = RGBColor(0xF3, 0xF5, 0xF9)
BORDER = RGBColor(0xD3, 0xD9, 0xE3)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
DARK = RGBColor(0x11, 0x18, 0x27)
C_ZF = RGBColor(0xBF, 0xC5, 0xCF)            # model colours, the same in every chart
C_FIX = RGBColor(0x93, 0xA6, 0xC2)
C_BASE = RGBColor(0x4A, 0x5D, 0x7E)
C_MA = RGBColor(0x1F, 0x5F, 0xBF)
HEAD_FONT, BODY_FONT = "Cambria", "Calibri"

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
TITLE_ONLY = prs.slide_layouts[5]


def hexs(rgb):
    return str(rgb)


# ---------------------------------------------------------------- text helpers
def _apply_run(run, opts, size, color, bold, font):
    f = run.font
    f.size = Pt(opts.get("size", size))
    f.bold = opts.get("bold", bold)
    f.italic = opts.get("italic", False)
    f.name = opts.get("font", font)
    f.color.rgb = opts.get("color", color)
    if opts.get("sub"):
        run.font._rPr.set("baseline", "-25000")
    if opts.get("sup"):
        run.font._rPr.set("baseline", "30000")


def _bullet(p, kind, color, level=0):
    pPr = p._p.get_or_add_pPr()
    indent = Emu(Inches(0.22 + 0.22 * level))
    pPr.set("marL", str(int(indent)))
    pPr.set("indent", str(-int(Inches(0.22))))
    clr = etree.SubElement(pPr, qn("a:buClr"))
    etree.SubElement(clr, qn("a:srgbClr")).set("val", hexs(color))
    if kind == "num":
        etree.SubElement(pPr, qn("a:buFont")).set("typeface", "+mj-lt")
        etree.SubElement(pPr, qn("a:buAutoNum")).set("type", "arabicPeriod")
    else:
        etree.SubElement(pPr, qn("a:buFont")).set("typeface", "Arial")
        etree.SubElement(pPr, qn("a:buChar")).set("char", "•")


def fill_tf(tf, paras, size=16, color=TEXT, bold=False, font=BODY_FONT, align=PP_ALIGN.LEFT,
            space_after=6, line_spacing=None):
    """paras: list of paragraphs. A paragraph is a str, a list of (text, opts) runs, or a dict with
    'runs' (str or list), and optional 'bullet' ('dot' | 'num'), 'level', 'align', 'space_after', 'size',
    'color', 'bold'."""
    first = True
    for para in paras:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        spec = para if isinstance(para, dict) else {"runs": para}
        runs = spec["runs"]
        if isinstance(runs, str):
            runs = [(runs, {})]
        p.alignment = spec.get("align", align)
        p.space_after = Pt(spec.get("space_after", space_after))
        if line_spacing:
            p.line_spacing = line_spacing
        psize, pcolor, pbold = spec.get("size", size), spec.get("color", color), spec.get("bold", bold)
        for text, opts in runs:
            r = p.add_run()
            r.text = text
            _apply_run(r, opts, psize, pcolor, pbold, font)
        if spec.get("bullet"):
            _bullet(p, spec["bullet"], spec.get("bullet_color", MUTED), spec.get("level", 0))


def tb(slide, x, y, w, h, paras, anchor=MSO_ANCHOR.TOP, margin=0.0, name=None, **kw):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    m = Inches(margin)
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = m
    fill_tf(tf, paras, **kw)
    if name:
        box.name = name
    return box


def shape(slide, kind, x, y, w, h, fill=None, line=None, line_w=1.0, radius=None, dash=False, name=None):
    s = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    if fill is None:
        s.fill.background()
    else:
        s.fill.solid()
        s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(line_w)
        if dash:
            ln = s.line._get_or_add_ln()
            etree.SubElement(ln, qn("a:prstDash")).set("val", "dash")
    if radius is not None and kind == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = radius
    s.shadow.inherit = False
    if name:
        s.name = name
    return s


def card(slide, x, y, w, h, paras=None, fill=CARD, line=None, margin=0.15, anchor=MSO_ANCHOR.TOP, name=None,
         radius=0.06, **kw):
    s = shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h, fill=fill, line=line, radius=radius, name=name)
    if paras:
        tf = s.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = anchor
        tf.margin_left = tf.margin_right = Inches(margin)
        tf.margin_top = tf.margin_bottom = Inches(margin * 0.8)
        kw.setdefault("color", TEXT)
        fill_tf(tf, paras, **kw)
    return s


def arrow(slide, x1, y1, x2, y2, color=MUTED, width=1.5, head=True, dash=False):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = color
    c.line.width = Pt(width)
    ln = c.line._get_or_add_ln()
    if dash:
        etree.SubElement(ln, qn("a:prstDash")).set("val", "dash")
    if head:
        t = etree.SubElement(ln, qn("a:tailEnd"))
        t.set("type", "triangle")
        t.set("w", "med")
        t.set("len", "med")
    return c


def badge(slide, x, y, text, d=0.42, fill=NAVY, size=14):
    s = shape(slide, MSO_SHAPE.OVAL, x, y, d, d, fill=fill)
    tf = s.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    fill_tf(tf, [text], size=size, color=WHITE, bold=True, align=PP_ALIGN.CENTER, space_after=0)
    return s


def picture(slide, name, x, y, w, h=None):
    path = os.path.join(FIG, name)
    if h is None:
        return slide.shapes.add_picture(path, Inches(x), Inches(y), Inches(w))
    return slide.shapes.add_picture(path, Inches(x), Inches(y), Inches(w), Inches(h))


def draw_mask(slide, x, y, w, h, mask, on=NAVY, off=WHITE, frame=BORDER, centre=None, centre_color=C_MA):
    """A k-space mask as columns: measured lines dark, skipped lines empty; optional centre highlight."""
    shape(slide, MSO_SHAPE.RECTANGLE, x, y, w, h, fill=off, line=frame, line_w=0.75)
    n = len(mask)
    cw = w / n
    for i, m in enumerate(mask):
        if m:
            col = centre_color if (centre is not None and centre[i]) else on
            shape(slide, MSO_SHAPE.RECTANGLE, x + i * cw + cw * 0.12, y, cw * 0.76, h, fill=col)


def mask_cols(n, kind, R, offset=0, seed=3):
    """Small masks built with exactly the rules of the authors' apply_mask (= marecon.data.make_mask),
    with the equispaced offset given explicitly. Returns (mask, centre flags)."""
    cf = 0.08 if R == 4 else 0.04
    num_low = int(np.round(n * cf))
    pad = (n - num_low + 1) // 2
    m, centre = [0] * n, [0] * n
    for i in range(pad, pad + num_low):
        m[i] = centre[i] = 1
    side = int((n / R - num_low) // 2)
    if kind == "equi":
        left = np.linspace(offset, pad - 1, side, dtype="int")
        if side * 2 < (n / R - num_low):
            side += int(n / R - num_low) - side * 2
        right = np.linspace(offset + pad + num_low, n - 1, side, dtype="int")
        for i in list(left) + list(right):
            m[int(i)] = 1
    else:
        rng = np.random.RandomState(seed)
        for i in list(rng.choice(pad, size=side, replace=False)) + \
                list(rng.choice(np.arange(pad + num_low, n), size=side, replace=False)):
            m[int(i)] = 1
    return m, centre


# ---------------------------------------------------------------- tables
def _cell_border(cell, side, color=BORDER, w=0.75):
    tcPr = cell._tc.get_or_add_tcPr()
    ln = etree.Element(qn(f"a:ln{side}"))
    ln.set("w", str(int(Pt(w))))
    sf = etree.SubElement(ln, qn("a:solidFill"))
    etree.SubElement(sf, qn("a:srgbClr")).set("val", hexs(color))
    tcPr.insert(0, ln)


def table(slide, x, y, w, rows, col_w, row_h=0.36, size=13, header_fill=NAVY, header_color=WHITE,
          align=None, bold_cells=(), fills=None, colors=None, name=None, header_h=None):
    """rows: list of lists of str (first row = header). fills/colors: {(r, c): RGBColor}."""
    nr, nc = len(rows), len(rows[0])
    gs = slide.shapes.add_table(nr, nc, Inches(x), Inches(y), Inches(w), Inches(row_h * nr))
    if name:
        gs.name = name
    tbl = gs.table
    style = gs._element.graphic.graphicData.tbl.tblPr.find(qn("a:tableStyleId"))
    if style is not None:
        style.text = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"      # No Style, No Grid
    tbl.first_row, tbl.horz_banding = True, False
    for j, cw in enumerate(col_w):
        tbl.columns[j].width = Inches(cw)
    fills, colors = fills or {}, colors or {}
    for i in range(nr):
        tbl.rows[i].height = Inches(header_h if (i == 0 and header_h) else row_h)
        for j in range(nc):
            cell = tbl.cell(i, j)
            cell.margin_left = cell.margin_right = Inches(0.08)
            cell.margin_top = cell.margin_bottom = Inches(0.03)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            f = header_fill if i == 0 else fills.get((i, j), WHITE)
            cell.fill.solid()
            cell.fill.fore_color.rgb = f
            a = PP_ALIGN.LEFT if (align is None or align[j] == "l") else PP_ALIGN.CENTER
            col = header_color if i == 0 else colors.get((i, j), TEXT)
            tf = cell.text_frame
            tf.word_wrap = True
            fill_tf(tf, [rows[i][j]], size=size, color=col, bold=(i == 0 or (i, j) in bold_cells), align=a,
                    space_after=0)
            if i > 0:
                _cell_border(cell, "B")
    return tbl


# ---------------------------------------------------------------- charts
def bar_chart(slide, x, y, w, h, categories, series, colors, title=None, axis_title=None, fmt="+0.00;-0.00;0.00",
              axis_fmt="+0.0;-0.0;0", vmin=None, vmax=None, major=None, horizontal=False, legend=True,
              label_size=11, point_colors=None, gap=70, name=None):
    cd = CategoryChartData()
    cd.categories = categories
    for sname, vals in series:
        cd.add_series(sname, vals)
    kind = XL_CHART_TYPE.BAR_CLUSTERED if horizontal else XL_CHART_TYPE.COLUMN_CLUSTERED
    gf = slide.shapes.add_chart(kind, Inches(x), Inches(y), Inches(w), Inches(h), cd)
    if name:
        gf.name = name
    ch = gf.chart
    ch.font.size = Pt(12)
    ch.font.name = BODY_FONT
    ch.font.color.rgb = TEXT
    if title:
        ch.has_title = True
        tf = ch.chart_title.text_frame
        tf.text = title
        r = tf.paragraphs[0].runs[0]
        r.font.size, r.font.bold, r.font.color.rgb, r.font.name = Pt(14), True, NAVY, BODY_FONT
    else:
        ch.has_title = False
    ch.has_legend = legend and len(series) > 1
    if ch.has_legend:
        ch.legend.position = XL_LEGEND_POSITION.TOP
        ch.legend.include_in_layout = False
        ch.legend.font.size = Pt(12)
    plot = ch.plots[0]
    plot.gap_width = gap
    plot.overlap = -8 if len(series) > 1 else 0
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.number_format, dl.number_format_is_linked = fmt, False
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    dl.font.size = Pt(label_size)
    dl.font.color.rgb = TEXT
    for s, col in zip(plot.series, colors):
        s.format.fill.solid()
        s.format.fill.fore_color.rgb = col
        s.invert_if_negative = False
    if point_colors:
        for i, col in enumerate(point_colors):
            pt = plot.series[0].points[i]
            pt.format.fill.solid()
            pt.format.fill.fore_color.rgb = col
    va, ca = ch.value_axis, ch.category_axis
    va.has_major_gridlines = True
    va.major_gridlines.format.line.color.rgb = RGBColor(0xE5, 0xE7, 0xEB)
    va.major_gridlines.format.line.width = Pt(0.75)
    va.format.line.fill.background()
    va.tick_labels.font.size = Pt(11)
    va.tick_labels.font.color.rgb = MUTED
    va.tick_labels.number_format, va.tick_labels.number_format_is_linked = axis_fmt, False
    va.major_tick_mark = XL_TICK_MARK.NONE
    if vmin is not None:
        va.minimum_scale = vmin
    if vmax is not None:
        va.maximum_scale = vmax
    if major is not None:
        va.major_unit = major
    if axis_title:
        va.has_title = True
        atf = va.axis_title.text_frame
        atf.text = axis_title
        rr = atf.paragraphs[0].runs[0]
        rr.font.size, rr.font.bold, rr.font.color.rgb = Pt(11), False, MUTED
    ca.tick_label_position = XL_TICK_LABEL_POSITION.LOW
    ca.major_tick_mark = XL_TICK_MARK.NONE
    ca.format.line.color.rgb = RGBColor(0x6B, 0x72, 0x80)
    ca.format.line.width = Pt(1)
    ca.tick_labels.font.size = Pt(12)
    ca.tick_labels.font.color.rgb = TEXT
    return ch


# ---------------------------------------------------------------- slide frame
def new_slide(title, number, notes, label=None):
    s = prs.slides.add_slide(TITLE_ONLY)
    t = s.shapes.title
    t.left, t.top, t.width, t.height = Inches(0.6), Inches(0.3), Inches(12.1), Inches(0.8)
    tf = t.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = 0
    tf.text = title
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT
    r = p.runs[0]
    r.font.size, r.font.bold, r.font.name, r.font.color.rgb = Pt(28), True, HEAD_FONT, NAVY
    tb(s, 0.6, 7.0, 8.0, 0.3, ["AI31203 · MA-RECON: Reproduction and Analysis"], size=10, color=MUTED,
       name="Footer")
    tb(s, 10.7, 7.0, 2.03, 0.3, [label or f"{number} / {TOTAL_MAIN}"], size=10, color=MUTED, align=PP_ALIGN.RIGHT,
       name="Slide number")
    s.notes_slide.notes_text_frame.text = notes
    return s


NOTES = {}

# ================================================================ data (from RESULTS.md)
SET4 = ["equispaced R=4", "random R=4", "equispaced R=8", "random R=8"]
ZF_BRAIN = [28.38, 28.27, 25.43, 25.28]
ZF_KNEE = [29.29, 29.23, 26.71, 26.53]
Q3 = {  # PSNR, [equi R4, random R4, equi R8, random R8]
    "knee": {"Fixed": [30.26, 29.63, 27.01, 26.62], "Baseline": [30.39, 29.58, 27.10, 26.44],
             "MA-RECON": [30.42, 29.56, 27.02, 26.62]},
    "brain": {"Fixed": [24.09, 24.29, 21.54, 21.73], "Baseline": [25.69, 23.37, 22.32, 20.58],
              "MA-RECON": [28.36, 25.75, 24.73, 23.59]},
}
SSIM = {  # ZF, Fixed, Baseline, MA-RECON
    "Knee, random, R=4": [0.650, 0.660, 0.652, 0.661], "Knee, random, R=8": [0.543, 0.554, 0.543, 0.563],
    "Brain, equispaced, R=4": [0.746, 0.529, 0.607, 0.716], "Brain, equispaced, R=8": [0.694, 0.430, 0.476, 0.634],
}
TEST_TIME = {  # brain PSNR per stage: no fix, dc, norm, both
    "Fixed": [[24.09, 24.29, 21.54, 21.73], [25.01, 24.94, 21.97, 22.17], [28.53, 28.28, 25.36, 25.23],
              [28.61, 28.35, 25.39, 25.25]],
    "Baseline": [[25.69, 23.37, 22.32, 20.58], [26.54, 24.39, 22.76, 21.08], [28.93, 28.43, 25.52, 25.23],
                 [28.95, 28.56, 25.53, 25.28]],
    "MA-RECON": [[28.36, 25.75, 24.73, 23.59], [28.88, 27.69, 25.13, 24.55], [28.96, 28.32, 25.44, 25.18],
                 [29.07, 28.65, 25.53, 25.31]],
}
KNEE_BOTH = {"Fixed": [29.73, 29.37, 26.84, 26.63], "Baseline": [29.84, 29.39, 26.93, 26.65],
             "MA-RECON": [30.13, 29.64, 26.85, 26.58]}        # knee PSNR with both fixes at test time
RETRAINED = {"brain": {"Baseline": [28.97, 28.81, 25.61, 25.45], "MA-RECON": [28.94, 28.77, 25.64, 25.46]},
             "knee": {"Baseline": [30.22, 29.89, 27.15, 26.98], "MA-RECON": [30.29, 29.91, 27.29, 27.06]}}


def minus(a, b):
    return [round(x - y, 2) for x, y in zip(a, b)]


def mean(v):
    return sum(v) / len(v)


# ================================================================ slide 1: title
s = prs.slides.add_slide(TITLE_ONLY)
t = s.shapes.title
t.left, t.top, t.width, t.height = Inches(0.8), Inches(2.0), Inches(7.2), Inches(1.6)
tf = t.text_frame
tf.word_wrap = True
tf.vertical_anchor = MSO_ANCHOR.TOP
tf.margin_left = tf.margin_right = 0
tf.text = "MA-RECON: Reproduction and Analysis"
tf.paragraphs[0].alignment = PP_ALIGN.LEFT
r = tf.paragraphs[0].runs[0]
r.font.size, r.font.bold, r.font.name, r.font.color.rgb = Pt(40), True, HEAD_FONT, NAVY
tb(s, 0.8, 1.35, 7.4, 0.4, ["AI31203 · Signal Processing Foundations for AI and ML · Mini-project, Paper 6"],
   size=14, color=ACCENT, bold=True)
tb(s, 0.8, 3.65, 7.2, 0.9, ["Mask-aware deep learning for fast MRI k-space interpolation"], size=22, color=TEXT)
tb(s, 0.8, 4.75, 7.2, 1.3, [
    {"runs": [("Team: ", {"bold": True}), ("[Name 1]  ·  [Name 2]  ·  [Name 3]", {})], "space_after": 6},
    {"runs": "Indian Institute of Technology Kharagpur · November 2026", "color": MUTED},
], size=16)
tb(s, 0.8, 6.3, 7.4, 0.6, ["Paper reproduced: N. Avidan and M. Freiman, “MA-RECON: Mask-aware deep-neural-network "
                           "for robust fast MRI k-space interpolation”, CMPB 244 (2024) 107942"],
   size=11, color=MUTED)
picture(s, "knee_kspace.png", 8.55, 2.05, 2.0, 2.0)
picture(s, "knee_image.png", 11.0, 2.05, 2.0, 2.0)
arrow(s, 10.6, 3.05, 10.95, 3.05, color=NAVY, width=2)
tb(s, 8.55, 4.12, 2.0, 0.6, ["Measured k-space", {"runs": "(what the scanner records)", "size": 11, "color": MUTED}],
   size=13, color=TEXT, bold=True, align=PP_ALIGN.CENTER, space_after=0)
tb(s, 11.0, 4.12, 2.0, 0.6, ["MR image", {"runs": "(after inverse FFT)", "size": 11, "color": MUTED}],
   size=13, color=TEXT, bold=True, align=PP_ALIGN.CENTER, space_after=0)
tb(s, 8.55, 4.95, 4.45, 0.5, ["A knee slice from the fastMRI data used in this project"], size=11, color=MUTED,
   align=PP_ALIGN.CENTER)
s.notes_slide.notes_text_frame.text = (
    "Introduce the team and the paper. One sentence on the topic: MRI scanners measure the Fourier transform of the "
    "image, called k-space, and measuring less of it makes scans faster. The paper we were assigned, MA-RECON, "
    "trains a neural network to fill in the k-space that was not measured, and claims it stays robust when the "
    "sampling pattern or the body part changes. We reproduced it on a laptop GPU (Q3), then investigated why it "
    "works and proposed two simple fixes (Q4). The picture on the right is real data from our experiments.")

# ================================================================ slide 2: problem
s = new_slide("MRI is slow because k-space is measured one line at a time", 2, (
    "MRI does not take a photo. It measures k-space, the 2-D Fourier transform of the image, one line per "
    "repetition, and a slice needs hundreds of lines. Long scans mean patient motion, discomfort and cost. The "
    "obvious speed-up is to measure only some lines: every 4th line gives a 4x faster scan (R = 4), every 8th line "
    "8x (R = 8). The price is a corrupted image, which we show on slide 4. So the task is to fill in the missing "
    "lines. The paper asks one more thing: does the filler still work when the sampling pattern or the body part "
    "is different from training? That robustness question runs through the whole talk."))
items = [
    ("1", "The scanner measures k-space, not the image",
     "Each phase-encode line takes one repetition; a slice needs hundreds of lines (320 columns in our data)."),
    ("2", "Long scans are a real problem", "Patients must stay still; motion blurs the image; fewer patients per scanner."),
    ("3", "Speed-up: measure only every R-th line", "R = 4 is 4× faster and R = 8 is 8× faster, "
                                                    "but the image becomes aliased and blurred."),
]
for i, (n, head, body) in enumerate(items):
    yy = 1.4 + i * 1.4
    badge(s, 0.6, yy + 0.05, n)
    tb(s, 1.2, yy, 5.4, 1.25, [{"runs": head, "bold": True, "color": NAVY, "size": 17, "space_after": 4},
                               {"runs": body, "size": 15}])
labels = [("Full sampling", "all lines", 1.0), ("R = 4", "1 line in 4", 0.25), ("R = 8", "1 line in 8", 0.125)]
for i, (head, sub, frac) in enumerate(labels):
    xx = 7.15 + i * 1.95
    n = 32
    if frac == 1.0:
        m = [1] * n
    else:
        m, _ = mask_cols(n, "equi", 4 if frac == 0.25 else 8, offset=1)
    draw_mask(s, xx, 1.55, 1.6, 1.6, m)
    tb(s, xx - 0.1, 3.22, 1.8, 0.55, [{"runs": head, "bold": True, "color": NAVY}, {"runs": sub, "size": 12,
                                                                                     "color": MUTED}],
       size=14, align=PP_ALIGN.CENTER, space_after=0)
    shape(s, MSO_SHAPE.RECTANGLE, xx, 4.0, 1.6, 0.28, fill=CARD, line=BORDER, line_w=0.5)
    shape(s, MSO_SHAPE.RECTANGLE, xx, 4.0, 1.6 * frac, 0.28, fill=NAVY)
    tb(s, xx - 0.1, 4.32, 1.8, 0.35, [f"scan time {int(frac * 100) if frac >= 0.25 else 12.5}%"], size=12,
       color=MUTED, align=PP_ALIGN.CENTER)
tb(s, 7.15, 1.08, 5.6, 0.4, ["Measured k-space lines (dark) for one slice"], size=12, color=MUTED)
card(s, 0.6, 5.55, 12.13, 1.15, [
    {"runs": [("Our problem.  ", {"bold": True, "color": ACCENT}),
              ("Fill in the missing k-space lines with a neural network, and check whether it still works when the "
               "sampling mask or the body part differs from what it was trained on.", {})]}],
    fill=ACCENT_TINT, size=17, anchor=MSO_ANCHOR.MIDDLE, margin=0.25)

# ================================================================ slide 3: k-space
s = new_slide("k-space is the 2-D Fourier transform of the image", 3, (
    "Start from what the audience knows: the 2-D Fourier transform. The image and k-space hold exactly the same "
    "information; the FFT and inverse FFT move between them. Each point in k-space is one spatial frequency: a 2-D "
    "wave pattern spread over the whole image. The bottom row is the key intuition, made from our real knee scan: "
    "keeping only the centre of k-space, the low frequencies, gives a blurry but correctly shaped image, so the "
    "centre carries contrast and overall shape. Keeping only the outside gives just the edges. Most of the energy "
    "is at the centre, which is why every sampling mask keeps the centre fully."))
picture(s, "knee_image.png", 0.8, 1.35, 2.2, 2.2)
picture(s, "knee_kspace.png", 5.0, 1.35, 2.2, 2.2)
arrow(s, 3.15, 2.2, 4.85, 2.2, color=NAVY, width=2)
arrow(s, 4.85, 2.7, 3.15, 2.7, color=NAVY, width=2)
tb(s, 3.1, 1.75, 1.8, 0.4, ["2-D FFT"], size=13, color=NAVY, bold=True, align=PP_ALIGN.CENTER)
tb(s, 3.1, 2.78, 1.8, 0.4, ["inverse FFT"], size=13, color=NAVY, bold=True, align=PP_ALIGN.CENTER)
tb(s, 0.8, 3.6, 2.2, 0.35, ["Image x"], size=13, bold=True, align=PP_ALIGN.CENTER)
tb(s, 5.0, 3.6, 2.2, 0.35, ["k-space y (log magnitude)"], size=13, bold=True, align=PP_ALIGN.CENTER)
# bottom row: centre only / outside only
for k, (xx, inner, img, cap) in enumerate([
        (0.8, True, "knee_lowfreq.png", "Centre only → low frequencies:\ncontrast and overall shape"),
        (4.4, False, "knee_highfreq.png", "Outside only → high frequencies:\nedges and fine detail")]):
    yy = 4.3
    if inner:
        shape(s, MSO_SHAPE.RECTANGLE, xx, yy + 0.45, 0.9, 0.9, fill=DARK, line=BORDER)
        shape(s, MSO_SHAPE.RECTANGLE, xx + 0.33, yy + 0.78, 0.24, 0.24, fill=WHITE)
    else:
        shape(s, MSO_SHAPE.RECTANGLE, xx, yy + 0.45, 0.9, 0.9, fill=WHITE, line=BORDER)
        shape(s, MSO_SHAPE.RECTANGLE, xx + 0.33, yy + 0.78, 0.24, 0.24, fill=DARK)
    arrow(s, xx + 0.98, yy + 0.9, xx + 1.28, yy + 0.9, color=NAVY, width=1.5)
    picture(s, img, xx + 1.35, yy, 1.8, 1.8)
    tb(s, xx - 0.05, yy + 1.85, 3.3, 0.6, [ln for ln in cap.split("\n")], size=12, color=TEXT,
       align=PP_ALIGN.CENTER, space_after=0)
tb(s, 0.8, 4.0, 6.5, 0.3, ["Keep part of k-space, then inverse FFT (our knee scan):"], size=12, color=MUTED)
card(s, 8.0, 1.35, 4.73, 5.35, [
    {"runs": "What k-space means", "bold": True, "color": NAVY, "size": 18, "space_after": 10},
    {"runs": "Each k-space point is one spatial frequency: a 2D wave pattern across the whole image.",
     "bullet": "dot"},
    {"runs": [("Centre", {"bold": True}), (" = low frequencies: brightness, contrast, shape.", {})], "bullet": "dot"},
    {"runs": [("Outside", {"bold": True}), (" = high frequencies: edges, fine detail.", {})], "bullet": "dot"},
    {"runs": "Most of the signal energy is at the centre, so every mask keeps the centre.", "bullet": "dot",
     "space_after": 14},
    {"runs": [("y = F x,    x = F", {}), ("−1", {"sup": True}), (" y", {})], "size": 18, "color": NAVY,
     "bold": True, "align": PP_ALIGN.CENTER, "space_after": 4},
    {"runs": "F is the orthonormal 2-D DFT, so energy is preserved (Parseval): an error in k-space is the same "
             "size as the error it causes in the image.", "size": 13, "color": MUTED},
], size=15)

# ================================================================ slide 4: undersampling
s = new_slide("Skipping k-space lines causes aliasing that zero-filling cannot fix", 4, (
    "Top left: the three kinds of mask we use, drawn small. Dark columns are measured lines; the centre is always "
    "fully measured (8% of lines at R = 4, 4% at R = 8). Zero-filling is the simplest reconstruction: put zeros in "
    "the missing lines and take the inverse FFT. Bottom row, real data: zero-filling at R = 4 already blurs edges "
    "and adds faint ghost copies; at R = 8 the image is clearly smeared. Why: skipping lines is sampling below the "
    "Nyquist rate along that direction, so the image folds onto itself. Equispaced masks give shifted copies, random "
    "masks give noise-like streaks. The last image is our trained MA-RECON at R = 4: it recovers some detail "
    "(+1.5 dB on this slice). PSNR values are for this one slice."))
masks = [("R = 4, equispaced", "equi", 4, 1), ("R = 4, random", "rand", 4, 0), ("R = 8, equispaced", "equi", 8, 2)]
for i, (head, kind, R, off) in enumerate(masks):
    xx = 0.8 + i * 2.55
    m, cen = mask_cols(40, kind, R, off)
    draw_mask(s, xx, 1.45, 2.2, 1.25, m, centre=cen)
    tb(s, xx - 0.1, 2.75, 2.4, 0.55, [{"runs": head, "bold": True, "color": NAVY},
                                      {"runs": f"{sum(m)} of 40 lines measured", "size": 12, "color": MUTED}],
       size=14, align=PP_ALIGN.CENTER, space_after=0)
tb(s, 0.8, 1.08, 7.6, 0.35, ["Masks (schematic, 40 columns): dark = measured, blue = always-measured centre, "
                             "white = skipped"], size=12, color=MUTED)
card(s, 8.6, 1.1, 4.13, 2.4, [
    {"runs": "Zero-filling and why it fails", "bold": True, "color": NAVY, "size": 16, "space_after": 6},
    {"runs": [("x", {}), ("zf", {"sub": True}), (" = F", {}), ("−1", {"sup": True}),
              ("(M ⊙ y): missing lines set to 0", {})], "bullet": "dot"},
    {"runs": "Fewer lines = sampling below Nyquist, so the image folds onto itself", "bullet": "dot"},
    {"runs": "Equispaced: shifted ghost copies. Random: noise-like streaks", "bullet": "dot"},
    {"runs": "Lost high frequencies: blurred edges, worse at R = 8", "bullet": "dot"},
], size=13, space_after=3)
imgs = [("knee_image.png", "Fully sampled", "reference"), ("knee_zf_eval_R4.png", "Zero-filled, R = 4", "31.2 dB"),
        ("knee_zf_equi_R8.png", "Zero-filled, R = 8", "27.7 dB"),
        ("knee_recon_ma_R4.png", "MA-RECON (our run), R = 4", "32.7 dB")]
for i, (img, head, val) in enumerate(imgs):
    xx = 0.8 + i * 3.05
    picture(s, img, xx, 3.75, 2.55, 2.55)
    tb(s, xx - 0.2, 6.33, 2.95, 0.6, [{"runs": [(head, {"bold": True}), (f"  ·  {val}", {"color": MUTED})]}],
       size=13, align=PP_ALIGN.CENTER, space_after=0)
    if i < 3:
        pass

# ================================================================ slide 5: the paper's idea
s = new_slide("MA-RECON's idea: tell the network which lines were measured", 5, (
    "Classical compressed sensing puts the mask M inside its optimisation, so it always knows which lines are real. "
    "A standard network only sees the zero-filled k-space and has to guess the pattern. The paper compares three "
    "models with the same U-Net: Fixed is trained with one fixed mask; Baseline is trained with many shifted masks, "
    "which is just data augmentation; MA-RECON uses the same masks as Baseline and also gets the mask itself as a "
    "third input channel. So Baseline versus MA-RECON isolates the effect of mask awareness. The paper's headline "
    "result is the knee-to-brain test: about 6.6 dB in favour of MA-RECON at R = 4."))
card(s, 0.6, 1.3, 4.5, 3.0, [
    {"runs": "Why give the network the mask?", "bold": True, "color": NAVY, "size": 17, "space_after": 8},
    {"runs": "Compressed sensing uses the mask explicitly:", "bullet": "dot", "space_after": 2},
    {"runs": [("min", {}), ("x", {"sub": True}), ("  ‖M ⊙ Fx − y‖² + λ R(x)", {})],
     "align": PP_ALIGN.CENTER, "color": NAVY, "bold": True, "size": 16, "space_after": 6},
    {"runs": "A standard network never sees M; if the mask changes at test time, it cannot know.",
     "bullet": "dot"},
    {"runs": "MA-RECON feeds M in as an extra input channel.", "bullet": "dot"},
], size=15)
card(s, 0.6, 4.5, 4.5, 2.2, [
    {"runs": "Paper's headline claim (knee → brain, R = 4)", "bold": True, "color": NAVY, "size": 14}],
     fill=ACCENT_TINT, size=14)
for k, (val, lab, col) in enumerate([("29.92", "MA-RECON", ACCENT), ("23.35", "Baseline", C_BASE),
                                     ("22.23", "Fixed", C_BASE)]):
    tb(s, 0.8 + k * 1.42, 5.05, 1.35, 0.95, [{"runs": val, "bold": True, "color": col, "size": 26,
                                               "space_after": 0},
                                              {"runs": lab, "size": 13, "color": TEXT}], align=PP_ALIGN.LEFT)
tb(s, 0.8, 6.12, 4.2, 0.4, ["dB PSNR on brain; all three trained only on knee"], size=12, color=MUTED)
# mini masks above table columns
colx = [7.25, 9.1, 10.95]
offs = {"Fixed": [0, 0, 0], "Baseline": [0, 1, 3], "MA-RECON": [0, 1, 3]}
for j, (name, cx) in enumerate(zip(["Fixed", "Baseline", "MA-RECON"], colx)):
    for k, off in enumerate(offs[name]):
        m, cen = mask_cols(32, "equi", 4, off)
        draw_mask(s, cx + 0.12, 1.35 + k * 0.32, 1.6, 0.24, m)
tb(s, 5.45, 1.38, 1.7, 0.9, ["Training masks (3 examples)"], size=12, color=MUTED)
rows = [["", "Fixed", "Baseline", "MA-RECON"],
        ["Training masks", "one equispaced mask, always the same", "equispaced, offset changes per slice",
         "same as Baseline"],
        ["Input channels", "real, imaginary", "real, imaginary", "real, imaginary + mask M"],
        ["Network", "k-space U-Net", "same", "same (+1 input channel)"],
        ["What it tests", "no mask variety", "mask augmentation", "augmentation + mask awareness"]]
fills = {(i, 3): ACCENT_TINT for i in range(1, 5)}
table(s, 5.45, 2.45, 7.28, rows, [1.8, 1.85, 1.8, 1.83], row_h=0.92, size=14, align="lccc",
      fills=fills, bold_cells={(2, 3)}, colors={(2, 3): ACCENT}, name="Model comparison", header_h=0.5)

# ================================================================ slide 6: architecture
s = new_slide("The network: a residual U-Net that works directly on k-space", 6, (
    "Walk left to right. The input is undersampled k-space split into real and imaginary channels; MA-RECON adds "
    "the binary mask as a third channel. The paper applies k_t = 10^5 log(1 + k); because k-space values here are "
    "tiny, this is almost a linear gain of 10^5, a point that matters later. The U-Net is the fastMRI one: four "
    "down-sampling levels from 32 to 256 channels, a 512-channel bottleneck, and skip connections. Each block is "
    "two 3x3 convolutions with instance normalisation and LeakyReLU; remember the instance normalisation for slide "
    "10. The network outputs a correction, which is added to the input: residual learning, so it only learns what "
    "is missing. In the authors' code the data-consistency line is commented out, so measured lines can change too."))
MID = 2.72                                   # the main left-to-right line of the diagram
# input channels
for k, (lab, col, dash) in enumerate([("Real part", NAVY, False), ("Imaginary part", C_BASE, False),
                                      ("Mask M (MA-RECON only)", ACCENT, True)]):
    yy = 1.95 + k * 0.55
    b = shape(s, MSO_SHAPE.ROUNDED_RECTANGLE, 0.6, yy, 1.95, 0.45, fill=WHITE, line=col, line_w=1.75, radius=0.15,
              dash=dash)
    tb(s, 0.6, yy, 1.95, 0.45, [lab], size=12, bold=True, color=col, align=PP_ALIGN.CENTER,
       anchor=MSO_ANCHOR.MIDDLE, space_after=0)
tb(s, 0.5, 3.6, 2.15, 0.6, [{"runs": "Input: zero-filled k-space", "bold": True, "size": 12},
                            {"runs": "2 channels, or 3 with the mask", "size": 11, "color": MUTED}],
   align=PP_ALIGN.CENTER, space_after=0)
arrow(s, 2.6, MID, 2.88, MID, color=NAVY, width=2)
card(s, 2.92, MID - 0.42, 1.12, 0.84, [{"runs": "log", "bold": True, "align": PP_ALIGN.CENTER},
                                       {"runs": "10⁵ log(1+k)", "size": 11, "align": PP_ALIGN.CENTER}],
     fill=CARD, line=BORDER, size=13, margin=0.04, anchor=MSO_ANCHOR.MIDDLE)
arrow(s, 4.07, MID, 4.76, MID, color=NAVY, width=2)
# U-Net: tops step down on the encoder (left) and back up on the decoder (right)
ex = [4.8, 5.42, 6.04, 6.66]
dx = [9.42, 8.80, 8.18, 7.56]
hs = [2.0, 1.55, 1.1, 0.7]
for i, ch in enumerate([32, 64, 128, 256]):
    top_i = 1.85 + i * 0.42
    shape(s, MSO_SHAPE.RECTANGLE, ex[i], top_i, 0.32, hs[i], fill=C_FIX)
    shape(s, MSO_SHAPE.RECTANGLE, dx[i], top_i, 0.32, hs[i], fill=C_BASE)
    tb(s, ex[i] - 0.22, top_i + hs[i] + 0.03, 0.76, 0.26, [f"{ch}"], size=11, color=MUTED, align=PP_ALIGN.CENTER,
       space_after=0)
    arrow(s, ex[i] + 0.36, top_i + 0.18, dx[i] - 0.04, top_i + 0.18, color=MUTED, width=1, dash=True)
shape(s, MSO_SHAPE.RECTANGLE, 7.07, 1.85 + 4 * 0.42, 0.4, 0.45, fill=NAVY)
tb(s, 6.87, 4.01, 0.8, 0.26, ["512"], size=11, color=MUTED, align=PP_ALIGN.CENTER, space_after=0)
tb(s, 4.4, 4.35, 5.7, 0.62, [{"runs": "fastMRI U-Net: 4 levels (32 → 256 channels), skip connections dashed",
                              "size": 12, "color": MUTED},
                             {"runs": "each block: 2 × [3×3 conv → InstanceNorm → LeakyReLU]",
                              "size": 12, "color": TEXT, "bold": True}],
   align=PP_ALIGN.CENTER, space_after=2)
arrow(s, 9.78, MID, 10.12, MID, color=NAVY, width=2)
card(s, 10.15, MID - 0.42, 1.2, 0.84, [{"runs": "Correction Δ", "bold": True, "align": PP_ALIGN.CENTER},
                                       {"runs": "2 channels", "size": 11, "align": PP_ALIGN.CENTER, "color": MUTED}],
     fill=CARD, line=BORDER, size=13, margin=0.04, anchor=MSO_ANCHOR.MIDDLE)
arrow(s, 11.37, MID, 11.63, MID, color=NAVY, width=2)
shape(s, MSO_SHAPE.OVAL, 11.65, MID - 0.23, 0.46, 0.46, fill=WHITE, line=NAVY, line_w=2)
tb(s, 11.65, MID - 0.23, 0.46, 0.46, ["+"], size=20, bold=True, color=NAVY, align=PP_ALIGN.CENTER,
   anchor=MSO_ANCHOR.MIDDLE, space_after=0)
# residual path over the top: from the real/imag input to the + node
arrow(s, 1.575, 1.95, 1.575, 1.42, color=ACCENT, width=2, head=False)
arrow(s, 1.575, 1.42, 11.88, 1.42, color=ACCENT, width=2, head=False)
arrow(s, 11.88, 1.42, 11.88, MID - 0.25, color=ACCENT, width=2)
tb(s, 7.3, 1.47, 4.45, 0.3, ["residual connection: output = input + Δ"], size=12, color=ACCENT, bold=True,
   align=PP_ALIGN.RIGHT, space_after=0)
arrow(s, 11.88, MID + 0.25, 11.88, 3.33, color=NAVY, width=2)
card(s, 11.0, 3.36, 1.73, 0.84, [{"runs": "Output k-space", "bold": True, "align": PP_ALIGN.CENTER},
                                 {"runs": "→ inverse FFT → image", "size": 11, "align": PP_ALIGN.CENTER,
                                  "color": MUTED}],
     fill=CARD, line=BORDER, size=13, margin=0.04, anchor=MSO_ANCHOR.MIDDLE)
card(s, 0.6, 5.25, 6.0, 1.45, [
    {"runs": "Residual learning", "bold": True, "color": NAVY, "size": 15, "space_after": 4},
    {"runs": "The network only predicts what to add to the zero-filled k-space. If it learns nothing, the output "
             "equals the input, i.e. zero-filling.", "size": 14},
], size=14)
card(s, 6.85, 5.25, 5.88, 1.45, [
    {"runs": "Two details that matter later", "bold": True, "color": NAVY, "size": 15, "space_after": 4},
    {"runs": "Instance normalisation in every block (slide 10).", "bullet": "dot", "size": 14},
    {"runs": "The authors' data-consistency line is commented out, so measured lines can change too.",
     "bullet": "dot", "size": 14},
], size=14, space_after=2)

# ================================================================ slide 7: setup
s = new_slide("Setup: train on knee only, test on knee and on unseen brain", 7, (
    "All three models are trained only on knee scans at R = 4, with the paper's training masks. We picked the best "
    "epoch on 40 knee validation scans. Then we test twice: on 58 held-out knee scans (same anatomy), and on 86 "
    "brain scans that no model ever saw: the cross-anatomy test that is the paper's main claim. Right: our budget "
    "against the paper's. We trained on 28% of the knee scans for 10 epochs instead of 200, on a 4 GB laptop GPU, "
    "and we changed the loss, which the next slide explains. So our absolute numbers should be a little below the "
    "paper's; we compare trends. Every model is also compared with zero-filling, which the paper does not report."))
flow = [(1.25, "fastMRI single-coil knee, train split", "275 scans · 9,770 slices (training)"),
        (2.45, "Train Fixed, Baseline and MA-RECON", "R = 4 masks, 8% centre · 10 epochs each"),
        (3.65, "Keep the best epoch", "highest PSNR on 40 knee validation scans")]
for yy, head, sub in flow:
    card(s, 0.6, yy, 5.9, 0.9, [{"runs": head, "bold": True, "color": NAVY}, {"runs": sub, "size": 13}],
         fill=CARD, size=15, anchor=MSO_ANCHOR.MIDDLE, space_after=2)
for y1 in (2.15, 3.35):
    arrow(s, 3.55, y1, 3.55, y1 + 0.28, color=NAVY, width=2)
arrow(s, 2.0, 4.55, 2.0, 4.95, color=NAVY, width=2)
arrow(s, 5.1, 4.55, 5.1, 4.95, color=ACCENT, width=2)
card(s, 0.6, 5.0, 2.85, 1.25, [{"runs": "Knee test", "bold": True, "color": NAVY},
                               {"runs": "58 scans · 2,054 slices", "size": 13},
                               {"runs": "same anatomy", "size": 12, "color": MUTED}],
     fill=CARD, size=15, anchor=MSO_ANCHOR.MIDDLE, space_after=1)
card(s, 3.65, 5.0, 2.85, 1.25, [{"runs": "Brain test", "bold": True, "color": ACCENT},
                                {"runs": "86 scans · 1,366 slices", "size": 13},
                                {"runs": "never seen in training", "size": 12, "color": ACCENT}],
     fill=ACCENT_TINT, size=15, anchor=MSO_ANCHOR.MIDDLE, space_after=1)
tb(s, 0.6, 6.35, 5.9, 0.55, ["Test masks: equispaced and random, at R = 4 (8% centre) and R = 8 (4% centre). "
                             "Metrics: PSNR and SSIM per scan, averaged over scans."], size=12, color=MUTED)
rows = [["", "Paper", "Ours"],
        ["Training data", "973 knee scans (34,742 slices)", "275 knee scans (9,770 slices)"],
        ["Epochs", "200", "10"],
        ["Loss", "L1 on log k-space", "L1 on the image (slide 8)"],
        ["Optimiser", "RMSprop, lr 0.01", "RMSprop, lr 0.001, batch 4"],
        ["Hardware", "2 × A100, about 48 h per model", "RTX 3050 Laptop (4 GB), about 65 min per model"],
        ["Brain test", "1,000 slices", "1,366 slices (86 scans)"],
        ["Zero-filled reference", "not reported", "reported for every test"]]
table(s, 6.95, 1.3, 5.78, rows, [1.75, 1.9, 2.13], row_h=0.52, size=13, align="lll",
      fills={(7, 2): ACCENT_TINT, (3, 2): ACCENT_TINT}, name="Paper vs ours")
tb(s, 6.95, 5.6, 5.78, 1.2, [
    "Same model file and the same masks as the authors' code (we checked the masks match exactly).",
    {"runs": "Data: NYU fastMRI Initiative (fastmri.med.nyu.edu); pathology boxes not used.", "size": 11,
     "color": MUTED}], size=13, color=TEXT, space_after=4)

# ================================================================ slide 8: loss collapse
s = new_slide("Challenge: with the paper's loss, our network just copied its input", 8, (
    "This was our first real obstacle. With the paper's loss, L1 on log k-space, validation PSNR equalled "
    "zero-filling to two decimals in every run: two learning rates, two batch sizes. We checked the network's "
    "correction: it was about 0.002 in log units and uncorrelated with the missing data, so the model had learned "
    "the identity. Our explanation: L1 is minimised, coefficient by coefficient, by the median. For a missing "
    "high-frequency coefficient whose sign the network cannot yet predict, that median is about zero, which is "
    "exactly the zero-filled value. An image-domain L1 couples all coefficients through the inverse FFT, and k-space "
    "MSE equals image MSE by Parseval, so neither rewards empty lines. Image L1 gave the biggest gain, so we used it "
    "for every model. The paper's 200 epochs at a higher learning rate may escape this; our budget could not."))
cats = ["k-space L1 (paper)\nlr 0.001, batch 4", "k-space L1\nlr 0.01, batch 4", "k-space L1\nlr 0.01, batch 1",
        "k-space MSE\nlr 0.001", "Image L1 (used)\nlr 0.001"]
vals = [round(28.7714 - 28.7714, 2), round(28.7736 - 28.7714, 2), round(28.7711 - 28.7714, 2),
        round(29.1846 - 28.7714, 2), round(29.5466 - 28.7714, 2)]
bar_chart(s, 0.6, 1.25, 7.0, 4.6, cats, [("PSNR gain over zero-filling", vals)], [C_ZF],
          title="Validation PSNR gain over zero-filling (dB), MA-RECON, 1–2 epochs",
          axis_fmt="0.0", fmt="+0.00;-0.00;0.00", vmin=0, vmax=1.0, major=0.2, legend=False, label_size=13,
          point_colors=[C_ZF, C_ZF, C_ZF, C_BASE, ACCENT], gap=55, name="Loss diagnostic chart")
tb(s, 0.6, 5.95, 7.0, 0.85, ["Zero-filling scored 28.77 dB (SSIM 0.630) on the 20 validation scans. Image L1: "
                             "29.55 dB, SSIM 0.658."], size=12, color=MUTED)
blocks = [("What we saw", "Validation PSNR equal to zero-filling in every k-space L1 run. The correction was about "
                          "0.002 (log units) and uncorrelated with the missing data: the network copied its input."),
          ("Why (likely)", "Per coefficient, L1 is minimised by the median. If the network cannot predict a missing "
                           "coefficient's sign, the median is 0: exactly the zero-filled value."),
          ("What we did", "Switched to L1 on the magnitude image, which couples all coefficients through the inverse "
                          "FFT. MSE also helps: by Parseval, k-space MSE = image MSE.")]
for i, (head, body) in enumerate(blocks):
    yy = 1.3 + i * 1.8
    card(s, 7.95, yy, 4.78, 1.6, [{"runs": head, "bold": True, "color": ACCENT if i == 2 else NAVY, "size": 16,
                                   "space_after": 4}, {"runs": body, "size": 14}],
         fill=ACCENT_TINT if i == 2 else CARD, size=14)

# ================================================================ slide 9: Q3 results
s = new_slide("Q3: MA-RECON wins on brain, yet no model beats zero-filling", 9, (
    "The chart shows each model's PSNR minus zero-filling, so the zero line is 'no network'. We show the paper's "
    "own test settings: random masks for knee, as in their Table 1, and equispaced masks for brain, as in their "
    "Table 2; all eight settings are in the backup slide. Three observations. One: on knee the three models are "
    "almost identical, all slightly above zero-filling. The paper also has only a 0.15 dB gap there. Two: on "
    "brain, MA-RECON is far better than Baseline and Fixed, 2.4 to 3.0 dB in all four brain settings: the paper's "
    "trend reproduces, though our gap at R = 4 is 2.7 dB against their 6.6. Three, the surprise: on brain every "
    "model is below zero-filling. The networks make the image worse than doing nothing. SSIM, in the table, tells the "
    "same story. The paper never reports zero-filling, so it could not see this."))
cats = [f"Knee, R = 4\nZF {ZF_KNEE[1]:.2f} dB", f"Knee, R = 8\nZF {ZF_KNEE[3]:.2f} dB",
        f"Brain, R = 4\nZF {ZF_BRAIN[0]:.2f} dB", f"Brain, R = 8\nZF {ZF_BRAIN[2]:.2f} dB"]
ser = []
for mname in ("Fixed", "Baseline", "MA-RECON"):
    k, b = Q3["knee"][mname], Q3["brain"][mname]
    ser.append((mname, [round(k[1] - ZF_KNEE[1], 2), round(k[3] - ZF_KNEE[3], 2), round(b[0] - ZF_BRAIN[0], 2),
                        round(b[2] - ZF_BRAIN[2], 2)]))
bar_chart(s, 0.6, 1.2, 7.6, 3.75, cats, ser, [C_FIX, C_BASE, C_MA],
          title="PSNR minus zero-filling (dB): 0 = no network", vmin=-5, vmax=1, major=1, label_size=11,
          name="Q3 PSNR chart")
rows = [["SSIM", "Zero-filled", "Fixed", "Baseline", "MA-RECON"]]
for kname, v in SSIM.items():
    rows.append([kname] + [f"{x:.3f}" for x in v])
best = {}
for i, (kname, v) in enumerate(SSIM.items(), start=1):
    j = max(range(4), key=lambda q: v[q])
    best[(i, j + 1)] = True
table(s, 0.6, 5.05, 7.6, rows, [2.3, 1.3, 1.25, 1.35, 1.4], row_h=0.36, size=12, align="lcccc",
      bold_cells=set(best), name="Q3 SSIM table")
tb(s, 0.6, 6.88, 7.6, 0.2, [""], size=4)
NB = " "
obs = [("1", "Knee: all three are close", f"Within 0.2{NB}dB of each other in every knee setting "
                                          f"(paper: MA-RECON leads Baseline by only 0.15{NB}dB)."),
       ("2", "Brain: MA-RECON beats Baseline", f"by 2.4–3.0{NB}dB in all four brain settings: the paper's trend "
                                               f"reproduces (paper's gap at R{NB}={NB}4: 6.6{NB}dB; ours: 2.7{NB}dB)."),
       ("3", "Surprise: no model beats zero-filling on brain", f"Fixed and Baseline lose 2.7–4.9{NB}dB, "
                                                               f"MA-RECON 0.0–2.5{NB}dB. The paper never "
                                                               f"reports zero-filling.")]
for i, (n, head, body) in enumerate(obs):
    yy = 1.25 + i * 1.85
    hl = (i == 2)
    card(s, 8.55, yy, 4.18, 1.68, [{"runs": head, "bold": True, "color": ACCENT if hl else NAVY, "size": 15,
                                    "space_after": 4}, {"runs": body, "size": 13}],
         fill=ACCENT_TINT if hl else CARD, size=13, margin=0.18)
    badge(s, 8.3, yy - 0.12, n, d=0.38, fill=ACCENT if hl else NAVY, size=13)

# ================================================================ slide 10: diagnosis
s = new_slide("Q4: brain k-space is 2–3× weaker, and the Baseline cannot sense it", 10, (
    "Why do the networks hurt brain images? First, brain k-space is much weaker than knee: 2.0 to 3.1 times, "
    "depending on how we measure it. Second, the Baseline is blind to that. Its first operation is a convolution "
    "followed by instance normalisation, and instance normalisation divides by the standard deviation, so any overall "
    "scale s cancels. Whatever the brightness, the Baseline adds the same knee-sized correction; on a brain signal "
    "that is 2 to 3 times weaker, that correction is too large. MA-RECON is different by accident of design: its "
    "mask channel is 0 or 1 whatever the brightness, so after the first convolution the scale no longer cancels. "
    "We tested this directly on 12 knee slices (right chart): scaling the input changes the Baseline's correction "
    "by under 0.5%, while MA-RECON's changes almost exactly in proportion, close to the |s - 1| line."))
bar_chart(s, 0.6, 1.2, 5.6, 3.05, ["k-space RMS", "Central 4% of\nk-space (RMS)", "Image peak"],
          [("Knee ÷ brain", [round(3.45 / 1.69, 1), round(2.58 / 0.82, 1), round(2.73 / 1.02, 1)])], [C_BASE],
          title="Knee ÷ brain signal strength (median over scans)", fmt='0.0"×"', axis_fmt="0",
          vmin=0, vmax=4, major=1, legend=False, label_size=13, gap=90, name="Brightness ratio chart")
bar_chart(s, 6.5, 1.2, 6.23, 3.05, ["s = 0.2", "s = 0.4", "s = 2.5"],
          [("Baseline", [0.2, 0.2, 0.4]), ("MA-RECON", [86, 68, 188]), ("Exact scaling |s−1|", [80, 60, 150])],
          [C_BASE, C_MA, C_ZF], title="Scale test: change in the correction when input is × s (%)",
          fmt="General", axis_fmt="0", vmin=0, vmax=220, major=50, label_size=11, gap=60, name="Scale test chart")
lanes = [("Baseline", C_BASE, "k-space × s", "conv:  s·(W∗x)",
          "InstanceNorm divides by the std:  s cancels", "Same correction Δ at every brightness",
          "On weak brain data Δ is 2–3× too big"),
         ("MA-RECON", C_MA, "k-space × s, plus mask M (0 or 1)", "conv:  s·(Wₓ∗x) + Wₘ∗M",
          "InstanceNorm cannot remove s", "Δ follows the brightness", "Correction scales with the signal")]
for i, (name, col, a, b, c, d, e) in enumerate(lanes):
    yy = 4.45 + i * 1.22
    tb(s, 0.6, yy + 0.12, 1.35, 0.8, [{"runs": name, "bold": True, "color": col}], size=15,
       anchor=MSO_ANCHOR.MIDDLE)
    xs = [1.95, 4.3, 6.65, 9.0]
    texts = [a, b, c, d]
    for k, (xx, txt) in enumerate(zip(xs, texts)):
        card(s, xx, yy, 2.15, 1.02, [{"runs": txt, "align": PP_ALIGN.CENTER}], fill=WHITE, line=col, size=13,
             margin=0.08, anchor=MSO_ANCHOR.MIDDLE)
        if k < 3:
            arrow(s, xx + 2.17, yy + 0.51, xs[k + 1] - 0.02, yy + 0.51, color=col, width=1.5)
    card(s, 11.35, yy, 1.38, 1.02, [{"runs": e, "align": PP_ALIGN.CENTER, "bold": True,
                                     "color": ACCENT if i == 0 else C_MA}],
         fill=ACCENT_TINT if i == 0 else CARD, size=12, margin=0.06, anchor=MSO_ANCHOR.MIDDLE)
    arrow(s, 11.17, yy + 0.51, 11.33, yy + 0.51, color=col, width=1.5)

# ================================================================ slide 11: the fixes
s = new_slide("Our two fixes: normalise brightness, keep the measured lines", 11, (
    "Fix one removes the brightness mismatch explicitly. For each scan we measure r_scan, the RMS of the central "
    "4% of k-space columns. Those columns are measured at both R = 4 and R = 8, so this uses only real measured "
    "data and is fair at test time. We compare it with r_ref, the same number for typical knee training scans, "
    "scale the input by s = r_ref / r_scan so the network sees knee-level data, and divide the output by s "
    "afterwards. For a typical brain scan s is about 3. Fix two is data consistency: after the network, we put the "
    "measured lines back exactly and keep the network's values only where nothing was measured. The grid shows this "
    "line by line. The pipeline at the bottom shows where both steps sit around the unchanged network."))
card(s, 0.6, 1.25, 5.95, 3.75, [
    {"runs": "1 · Brightness normalisation (per scan)", "bold": True, "color": ACCENT, "size": 17,
     "space_after": 8},
    {"runs": [("Measure r", {}), ("scan", {"sub": True}), (": RMS of the central 4% of k-space columns, which are "
                                                          "always measured", {})], "bullet": "num"},
    {"runs": [("Reference r", {}), ("ref", {"sub": True}), (" = 3.56 × 10", {}), ("−4", {"sup": True}),
              (": the same quantity for 40 knee training scans", {})], "bullet": "num"},
    {"runs": [("Scale the input by s = r", {}), ("ref", {"sub": True}), (" / r", {}), ("scan", {"sub": True}),
              (", run the network, divide the output by s", {})], "bullet": "num", "space_after": 10},
    {"runs": [("ŷ = (1/s) · f", {}), ("θ", {"sub": True}), ("( s · (M ⊙ y),  M )", {})],
     "align": PP_ALIGN.CENTER, "size": 19, "bold": True, "color": NAVY, "space_after": 8},
    {"runs": [("Typical brain scan: r", {}), ("scan", {"sub": True}),
              (" is about ⅓ of knee, so s ≈ 3. Uses only measured data.", {})],
     "size": 13, "color": MUTED},
], fill=CARD, size=15)
card(s, 6.85, 1.25, 5.88, 3.75, [
    {"runs": "2 · Data consistency", "bold": True, "color": ACCENT, "size": 17, "space_after": 6},
    {"runs": [("ŷ", {}), ("dc", {"sub": True}), (" = M ⊙ y  +  (1 − M) ⊙ ŷ", {})],
     "align": PP_ALIGN.CENTER, "size": 19, "bold": True, "color": NAVY, "space_after": 4},
    {"runs": "Measured lines are copied back exactly; the network fills only the missing ones.", "size": 14},
], fill=CARD, size=15)
cols16 = [1, 0, 0, 0, 1, 0, 0, 1, 1, 1, 0, 0, 1, 0, 0, 0]
rows3 = [("Measured y", "meas"), ("Network ŷ", "net"), ("After DC", "dc")]
gx0, gy0, cw, chh = 8.55, 2.95, 0.235, 0.38
for r_i, (lab, kind) in enumerate(rows3):
    yy = gy0 + r_i * 0.62
    tb(s, 7.0, yy, 1.5, chh, [lab], size=12, bold=True, color=TEXT, anchor=MSO_ANCHOR.MIDDLE)
    for c_i, m in enumerate(cols16):
        xx = gx0 + c_i * cw
        if kind == "meas":
            fill = NAVY if m else WHITE
        elif kind == "net":
            fill = C_FIX
        else:
            fill = NAVY if m else C_FIX
        shape(s, MSO_SHAPE.RECTANGLE, xx, yy, cw - 0.03, chh, fill=fill, line=BORDER, line_w=0.5)
tb(s, 7.0, 4.72, 5.6, 0.28, [{"runs": [("■", {"color": NAVY}), (" measured line   ", {}),
                                       ("■", {"color": C_FIX}), (" filled by the network", {})]}],
   size=12, color=MUTED, align=PP_ALIGN.CENTER)
steps = [("Measured k-space", False), ("× s", True), ("U-Net (unchanged)", False), ("÷ s", True),
         ("Data consistency", True), ("Inverse FFT → image", False)]
ws = [2.0, 1.2, 2.2, 1.2, 2.05, 2.25]
xx = 0.6
for k, ((lab, ours), w) in enumerate(zip(steps, ws)):
    card(s, xx, 5.4, w, 0.8, [{"runs": lab, "align": PP_ALIGN.CENTER, "bold": True,
                               "color": ACCENT if ours else NAVY}],
         fill=ACCENT_TINT if ours else CARD, line=ACCENT if ours else None, size=15, margin=0.05,
         anchor=MSO_ANCHOR.MIDDLE)
    if k < len(steps) - 1:
        arrow(s, xx + w + 0.02, 5.8, xx + w + 0.22, 5.8, color=NAVY, width=1.75)
    xx += w + 0.25
tb(s, 0.6, 6.3, 12.1, 0.4, [{"runs": [("Orange = our additions. ", {"bold": True, "color": ACCENT}),
                                      ("Used first at test time on the trained models (slide 12), then inside training "
                                       "(slide 13).", {})]}], size=13, color=TEXT)

# ================================================================ slide 12: test-time fixes
s = new_slide("Fixes at test time rescue brain but cost knee, so we retrained", 12, (
    "First we applied the fixes to the Q3 models without retraining: 72 evaluations. The chart averages the four "
    "brain settings; zero is zero-filling. Data consistency alone helps a little. Normalisation is the big step: it "
    "lifts the Baseline from 3.85 dB below zero-filling to slightly above it. Notice that MA-RECON gains much less, "
    "because it was already partly robust to brightness, which is exactly slide 10's mechanism. With both fixes the "
    "two models are almost equal on brain. But knee pays a price: up to 0.55 dB, because these networks never saw "
    "normalised inputs in training. Normalisation removes brightness differences they had learned to use on knee, "
    "such as between the two knee contrasts. That is why we retrained Baseline and MA-RECON with both fixes built in, "
    "on the same 10-epoch budget."))
stages = ["No fix", "+ data\nconsistency", "+ brightness\nnormalisation", "Both fixes"]
ser = []
for mname in ("Baseline", "MA-RECON"):
    ser.append((mname, [round(mean(minus(TEST_TIME[mname][k], ZF_BRAIN)), 2) for k in range(4)]))
bar_chart(s, 0.6, 1.2, 7.3, 4.95, stages, ser, [C_BASE, C_MA],
          title="Brain: PSNR minus zero-filling (dB), mean of 4 settings", vmin=-5, vmax=1, major=1, label_size=12,
          name="Test-time fixes chart")
tb(s, 0.6, 6.2, 7.3, 0.6, ["Same trained weights as slide 9; fixes applied only at test time. 4 brain settings = "
                           "equispaced and random masks at R = 4 and R = 8."], size=12, color=MUTED)
rows = [["Knee PSNR change", "eq. R4", "rnd R4", "eq. R8", "rnd R8"]]
colors = {}
for i, mname in enumerate(("Fixed", "Baseline", "MA-RECON"), start=1):
    d = minus(KNEE_BOTH[mname], Q3["knee"][mname])
    rows.append([mname] + [f"{v:+.2f}" for v in d])
    for j, v in enumerate(d, start=1):
        if v < 0:
            colors[(i, j)] = ACCENT
card(s, 8.25, 1.25, 4.48, 2.75, [
    {"runs": "Knee pays a price", "bold": True, "color": ACCENT, "size": 16, "space_after": 2},
    {"runs": "dB, both fixes at test time vs no fix", "size": 12, "color": MUTED},
], fill=ACCENT_TINT, size=14)
table(s, 8.4, 2.05, 4.18, rows, [1.3, 0.72, 0.72, 0.72, 0.72], row_h=0.42, size=12, align="lcccc",
      colors=colors, name="Knee cost table")
card(s, 8.25, 4.2, 4.48, 1.95, [
    {"runs": "Why, and what we did next", "bold": True, "color": NAVY, "size": 16, "space_after": 4},
    {"runs": "The networks never saw normalised inputs; normalising removes brightness cues they used on knee.",
     "bullet": "dot", "size": 13},
    {"runs": [("So we ", {}), ("retrained Baseline and MA-RECON with both fixes inside the model", {"bold": True}),
              (" (same 10-epoch budget).", {})], "bullet": "dot", "size": 13},
], fill=CARD, size=13, space_after=3)

# ================================================================ slide 13: final results
s = new_slide("Retrained with the fixes, Baseline and MA-RECON are equal on brain", 13, (
    "These are the retrained models, with normalisation and data consistency inside the model during training. "
    "Brain, the left four groups: both models are now above zero-filling in all four settings, by 0.17 to 0.59 dB, "
    "and the two bars in each pair are within 0.04 dB. A per-scan paired comparison confirms that difference is "
    "tiny. Knee, the right four groups: both beat zero-filling clearly, and MA-RECON keeps a small edge, 0.02 to "
    "0.14 dB, consistent across scans, so mask awareness does help a little on the anatomy it was trained on. "
    "Compared with the original models, knee improves by up to 0.54 dB in settings the networks were not trained "
    "on, and loses only 0.13 to 0.17 dB in the training setting. The images are one brain slice: the original "
    "Baseline over-sharpens edges, the retrained one does not. Careful: each model was trained once, so we do not "
    "claim differences near 0.1 dB as final."))
cats = ["Brain\neq. R4", "Brain\nrnd R4", "Brain\neq. R8", "Brain\nrnd R8", "Knee\neq. R4", "Knee\nrnd R4",
        "Knee\neq. R8", "Knee\nrnd R8"]
ser = []
for mname in ("Baseline", "MA-RECON"):
    ser.append((f"{mname} (retrained)", minus(RETRAINED["brain"][mname], ZF_BRAIN) +
                minus(RETRAINED["knee"][mname], ZF_KNEE)))
bar_chart(s, 0.6, 1.2, 8.0, 3.35, cats, ser, [C_BASE, C_MA],
          title="Retrained models: PSNR minus zero-filling (dB)", vmin=0, vmax=1.2, major=0.2, axis_fmt="+0.0;-0.0;0",
          label_size=10, gap=55, name="Retrained chart")
stats = [("4 / 4", "brain settings above zero-filling for both models (+0.17 to +0.59 dB)", NAVY, CARD),
         ("≤ 0.04 dB", "MA-RECON − Baseline on brain (was 2.4–3.0 dB before the fixes)", ACCENT,
          ACCENT_TINT),
         ("+0.02 to +0.14", "dB: MA-RECON's small edge on knee, consistent across scans", C_MA, CARD)]
for i, (big, small, col, fillc) in enumerate(stats):
    yy = 1.25 + i * 1.12
    card(s, 8.9, yy, 3.83, 1.0, [{"runs": big, "bold": True, "color": col, "size": 22, "space_after": 0},
                                 {"runs": small, "size": 12}], fill=fillc, size=12, margin=0.14,
         anchor=MSO_ANCHOR.MIDDLE)
brain = [("brain_full.png", "Fully sampled", ""), ("brain_zf.png", "Zero-filled", "26.3 dB"),
         ("brain_baseline.png", "Baseline, original", "21.5 dB"),
         ("brain_baseline_nd.png", "Baseline, retrained", "26.6 dB"),
         ("brain_marecon_nd.png", "MA-RECON, retrained", "26.5 dB")]
for i, (img, head, val) in enumerate(brain):
    xx = 0.6 + i * 1.95
    picture(s, img, xx, 4.75, 1.7, 1.7)
    tb(s, xx - 0.12, 6.47, 1.95, 0.45, [{"runs": head, "bold": True, "size": 12},
                                        {"runs": val or "reference", "size": 11, "color": ACCENT if "21.5" in val
                                         else MUTED}], size=12, align=PP_ALIGN.CENTER, space_after=0)
card(s, 10.4, 4.75, 2.33, 1.9, [
    {"runs": "One brain slice (T2), equispaced R = 4", "bold": True, "size": 12, "color": NAVY, "space_after": 4},
    {"runs": "The original Baseline over-sharpens edges: its knee-sized correction is too big. Retrained models "
             "do not.", "size": 12},
], fill=CARD, size=12, margin=0.12)

# ================================================================ slide 14: conclusion
s = new_slide("Contributions, limitations and the main takeaway", 14, (
    "Separate clearly what we reproduced from what is ours. Reproduction: we re-implemented the paper on a laptop "
    "budget and saw its trend: close on knee, MA-RECON clearly ahead on brain. Our own work: we added the "
    "zero-filled reference the paper omits, which shows every knee-trained model hurts brain images; we traced this "
    "to brightness and proved the mechanism with the scale test; and we proposed two classical fixes that remove "
    "the failure, after which the mask channel adds almost nothing on brain. Be honest about limits: one training "
    "run per model, 10 epochs on 28% of the data, a changed loss, no pathology-region scores. End on the takeaway "
    "in the box."))
cols = [
    ("Reproduced (Q3)", NAVY, CARD, [
        "Re-implemented MA-RECON around the authors' unchanged model file",
        "Trained Fixed, Baseline and MA-RECON on knee; tested on knee and unseen brain",
        "Paper's trend holds: close on knee; MA-RECON +2.4 to +3.0 dB over Baseline on brain"]),
    ("Our analysis and contributions (Q4)", ACCENT, ACCENT_TINT, [
        "Zero-filled reference: on brain every original model is worse than no network",
        "Diagnosis: brain k-space 2–3× weaker; instance norm makes Baseline blind to it (scale test)",
        "Two fixes (brightness normalisation, data consistency); retrained models beat zero-filling on brain",
        "With the fixes, MA-RECON = Baseline on brain (≤ 0.04 dB)"]),
    ("Limitations and future work", NAVY, CARD, [
        "One training run per model; 10 epochs on 28% of the data; image L1 instead of the paper's loss",
        "Brain set differs from the paper's; no pathology-region (fastMRI+) scores",
        "Next: 3 seeds, full-scale training, brightness augmentation, compressed-sensing baseline"]),
]
for i, (head, col, fillc, pts) in enumerate(cols):
    xx = 0.6 + i * 4.1
    paras = [{"runs": head, "bold": True, "color": col, "size": 17, "space_after": 8}]
    paras += [{"runs": p_, "bullet": "dot", "size": 14, "space_after": 6} for p_ in pts]
    card(s, xx, 1.25, 3.93, 4.25, paras, fill=fillc, size=14, margin=0.2)
card(s, 0.6, 5.7, 12.13, 1.05, [
    {"runs": [("Takeaway.  ", {"bold": True, "color": ACCENT}),
              ("Most of MA-RECON's cross-anatomy gain is robustness to signal brightness, not better interpolation. "
               "An explicit normalisation gives a plain U-Net the same robustness: check signal-level normalisation "
               "before redesigning the network.", {})]}],
    fill=WHITE, line=ACCENT, size=16, anchor=MSO_ANCHOR.MIDDLE, margin=0.25)

# ================================================================ backup 1: all Q3 settings
s = new_slide("Backup: Q3 results in all eight test settings", 15, (
    "Backup for questions. Full Q3 results: PSNR and SSIM for every model in all eight test settings, with zero-filled "
    "as reference. Bold marks the best value in each row. Knee rows: the models are within 0.2 dB. Brain rows: "
    "zero-filling is best in all four, which is the surprise on slide 9."), label="Backup")
hdr = ["Test set", "Mask", "R", "ZF", "Fixed", "Baseline", "MA-RECON"]
SSIM_ALL = {"knee": {"ZF": [0.650, 0.650, 0.544, 0.543], "Fixed": [0.680, 0.660, 0.568, 0.554],
                     "Baseline": [0.683, 0.652, 0.571, 0.543], "MA-RECON": [0.684, 0.661, 0.571, 0.563]},
            "brain": {"ZF": [0.746, 0.747, 0.694, 0.690], "Fixed": [0.529, 0.535, 0.430, 0.454],
                      "Baseline": [0.607, 0.485, 0.476, 0.401], "MA-RECON": [0.716, 0.680, 0.634, 0.614]}}
for t_i, (metric, fmtv) in enumerate((("PSNR (dB)", "{:.2f}"), ("SSIM", "{:.3f}"))):
    rows = [[metric if j == 0 else h for j, h in enumerate(hdr)]]
    bold = set()
    for anat, zf in (("knee", ZF_KNEE), ("brain", ZF_BRAIN)):
        for k, st in enumerate(SET4):
            mask_name, R = st.split(" ")
            if metric.startswith("PSNR"):
                vals = [zf[k]] + [Q3[anat][m][k] for m in ("Fixed", "Baseline", "MA-RECON")]
            else:
                vals = [SSIM_ALL[anat][m][k] for m in ("ZF", "Fixed", "Baseline", "MA-RECON")]
            rows.append([anat.capitalize(), mask_name, R.replace("R=", "")] + [fmtv.format(v) for v in vals])
            for q in range(4):                                  # bold every best value (ties included)
                if fmtv.format(vals[q]) == fmtv.format(max(vals)):
                    bold.add((len(rows) - 1, 3 + q))
    table(s, 0.6 + t_i * 6.2, 1.3, 5.93, rows, [0.8, 1.15, 0.4, 0.85, 0.85, 0.9, 0.98], row_h=0.5, size=12,
          align="llccccc", bold_cells=bold, name=f"Backup {metric}")
tb(s, 0.6, 6.0, 12.1, 0.6, ["Knee test: 58 scans; brain test: 86 scans. R = 4 uses an 8% centre, R = 8 a 4% centre. "
                            "Bold = best in the row."], size=12, color=MUTED)

# ================================================================ backup 2: retrained + paired tests
s = new_slide("Backup: retrained models and per-scan paired tests", 16, (
    "Backup for questions. Left: PSNR of the retrained models in all eight settings, next to zero-filling. Right: "
    "the per-scan paired difference MA-RECON minus Baseline, before and after the fixes, with the share of scans "
    "where MA-RECON wins and a paired t-test p-value. Before the fixes MA-RECON wins on brain on 85 to 97% of scans; "
    "after, the difference is within 0.04 dB. The p-values only cover scan-to-scan variation, not training-run "
    "variation, since each model was trained once."), label="Backup")
rows = [["Retrained PSNR", "ZF", "Baseline", "MA-RECON"]]
for anat, zf in (("brain", ZF_BRAIN), ("knee", ZF_KNEE)):
    for k, st in enumerate(SET4):
        rows.append([f"{anat.capitalize()}, {st}", f"{zf[k]:.2f}", f"{RETRAINED[anat]['Baseline'][k]:.2f}",
                     f"{RETRAINED[anat]['MA-RECON'][k]:.2f}"])
table(s, 0.6, 1.3, 5.3, rows, [2.45, 0.85, 0.95, 1.05], row_h=0.5, size=12, align="lccc", name="Backup retrained")
paired = [["MA-RECON − Baseline", "Original models", "Retrained with fixes"],
          ["Brain, eq. R4", "+2.67 ± 0.24 dB (86%)", "−0.04 ± 0.01 dB (28%)"],
          ["Brain, rnd R4", "+2.39 ± 0.20 dB (85%)", "−0.04 ± 0.01 dB (27%)"],
          ["Brain, eq. R8", "+2.41 ± 0.21 dB (86%)", "+0.03 ± 0.01 dB (71%)"],
          ["Brain, rnd R8", "+3.02 ± 0.23 dB (97%)", "+0.01 ± 0.01 dB (57%)"],
          ["Knee, eq. R4", "+0.04 ± 0.01 dB (69%)", "+0.08 ± 0.01 dB (97%)"],
          ["Knee, rnd R4", "−0.03 ± 0.03 dB (43%)", "+0.02 ± 0.01 dB (72%)"],
          ["Knee, eq. R8", "−0.08 ± 0.01 dB (12%)", "+0.14 ± 0.01 dB (97%)"],
          ["Knee, rnd R8", "+0.18 ± 0.05 dB (48%)", "+0.09 ± 0.01 dB (86%)"]]
table(s, 6.2, 1.3, 6.53, paired, [1.75, 2.39, 2.39], row_h=0.5, size=12, align="lcc", name="Backup paired")
tb(s, 6.2, 5.9, 6.53, 0.9, ["Mean ± standard error over scans; (%) = share of scans where MA-RECON wins. "
                            "Paired t-test: p ≤ 0.003 everywhere except knee rnd R4 before the fixes (p = 0.3) and "
                            "brain rnd R8 after (p = 0.05)."], size=12, color=MUTED)

prs.save(OUT)
print("saved", OUT)
