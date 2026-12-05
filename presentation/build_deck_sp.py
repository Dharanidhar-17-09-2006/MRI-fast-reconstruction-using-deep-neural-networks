"""Builds presentation/MA-RECON_presentation_SP.pptx: the signal-processing-focused deck (editable, native charts).

Run from the SP folder:  .venv/Scripts/python presentation/build_deck_sp.py
Needs the panels from presentation/make_figures.py and presentation/make_sp_figures.py (which also writes
fig/sp_numbers.json). Result numbers come from RESULTS.md. Also writes presentation/Slide_Guide_SP.md.
"""
import json
import os
import re

import numpy as np
from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData, XyChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import (XL_AXIS_CROSSES, XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION,
                            XL_MARKER_STYLE, XL_TICK_LABEL_POSITION, XL_TICK_MARK)
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

HERE = os.path.dirname(os.path.abspath(__file__))
FIG = os.path.join(HERE, "fig")
OUT = os.path.join(HERE, "MA-RECON_presentation_SP.pptx")
GUIDE = os.path.join(HERE, "Slide_Guide_SP.md")
TOTAL_MAIN = 17
NUM = json.load(open(os.path.join(FIG, "sp_numbers.json")))

# ---------------------------------------------------------------- style
NAVY = RGBColor(0x1B, 0x2A, 0x4A)
TEXT = RGBColor(0x2D, 0x37, 0x48)
MUTED = RGBColor(0x6B, 0x72, 0x80)
ACCENT = RGBColor(0xC8, 0x64, 0x0A)          # the one accent: our findings and fixes
ACCENT_TINT = RGBColor(0xFD, 0xF0, 0xE1)
CARD = RGBColor(0xF3, 0xF5, 0xF9)
HEAD_TINT = RGBColor(0xE4, 0xE9, 0xF2)
BORDER = RGBColor(0xD3, 0xD9, 0xE3)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
DARK = RGBColor(0x11, 0x18, 0x27)
C_ZF = RGBColor(0xBF, 0xC5, 0xCF)            # model colours, the same in every chart
C_FIX = RGBColor(0x93, 0xA6, 0xC2)
C_BASE = RGBColor(0x4A, 0x5D, 0x7E)
C_MA = RGBColor(0x1F, 0x5F, 0xBF)
HEAD_FONT, BODY_FONT, MATH = "Cambria", "Calibri", "Cambria Math"
NB = " "                                 # non-breaking space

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


_TOK = re.compile(r"_\{([^}]*)\}|\^\{([^}]*)\}|([A-Za-zα-ωΑ-Ω̂]+)|(.)", re.S)


def mt(s, **base):
    """Math text -> runs in Cambria Math. _{sub}, ^{sup}; single-letter variables italic, words upright."""
    out = []
    for sub, sup, word, ch in _TOK.findall(s):
        o = dict(base, font=MATH)
        if sub:
            t, o["sub"] = sub, True
        elif sup:
            t, o["sup"] = sup, True
        elif word:
            t = word
            if len(word.replace("̂", "")) == 1:
                o["italic"] = True
        else:
            t = ch
        if out and out[-1][1] == o:
            out[-1] = (out[-1][0] + t, o)
        else:
            out.append((t, o))
    return out


def T(s, **o):
    """Plain text run."""
    return [(s, o)]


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
         radius=0.06, line_w=1.0, dash=False, **kw):
    s = shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h, fill=fill, line=line, radius=radius, name=name,
              line_w=line_w, dash=dash)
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


def picture(slide, name, x, y, w, h=None, line=None):
    path = os.path.join(FIG, name)
    if h is None:
        p = slide.shapes.add_picture(path, Inches(x), Inches(y), Inches(w))
    else:
        p = slide.shapes.add_picture(path, Inches(x), Inches(y), Inches(w), Inches(h))
    if line is not None:
        p.line.color.rgb = line
        p.line.width = Pt(0.75)
    return p


def caption(slide, x, y, w, head, sub=None, size=13, sub_size=11.5, head_color=TEXT, sub_color=MUTED, h=0.6):
    paras = [{"runs": head if isinstance(head, list) else [(head, {})], "bold": True, "color": head_color,
              "space_after": 0}]
    if sub:
        paras.append({"runs": sub if isinstance(sub, list) else [(sub, {})], "size": sub_size, "color": sub_color})
    return tb(slide, x, y, w, h, paras, size=size, align=PP_ALIGN.CENTER, space_after=0)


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


def _new_table(slide, nr, nc, x, y, w, row_h, col_w, name=None):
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
    return tbl


def table(slide, x, y, w, rows, col_w, row_h=0.36, size=13, header_fill=NAVY, header_color=WHITE,
          align=None, bold_cells=(), fills=None, colors=None, name=None, header_h=None):
    """rows: list of lists of str or run lists (first row = header). fills/colors: {(r, c): RGBColor}."""
    nr, nc = len(rows), len(rows[0])
    tbl = _new_table(slide, nr, nc, x, y, w, row_h, col_w, name)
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


SPQ = ["What is done", "Why it is needed", "The maths", "Effect on the image", "In our code"]


def sp_view(slide, x, y, w, cells, horizontal=True, h=1.5, size=12.5, label_w=1.15, ours=False, name="SP view"):
    """The 'signal-processing view' panel used on every SP slide: what / why / maths / effect / in our code.
    cells: 5 run lists (or lists of paragraphs). Horizontal = one row of 5 columns; else 5 rows of 2 columns."""
    if horizontal:
        tbl = _new_table(slide, 2, 5, x, y, w, 0.3, [w / 5] * 5, name)
        tbl.rows[0].height = Inches(0.32)
        tbl.rows[1].height = Inches(h - 0.32)
        grid = [[(0, j, SPQ[j], True) for j in range(5)], [(1, j, cells[j], False) for j in range(5)]]
    else:
        tbl = _new_table(slide, 5, 2, x, y, w, h / 5, [label_w, w - label_w], name)
        grid = [[(i, 0, SPQ[i], True), (i, 1, cells[i], False)] for i in range(5)]
    for row in grid:
        for i, j, content, is_label in row:
            cell = tbl.cell(i, j)
            cell.margin_left = cell.margin_right = Inches(0.09)
            cell.margin_top = Inches(0.05 if is_label else 0.06)
            cell.margin_bottom = Inches(0.04)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE if (is_label and horizontal) else MSO_ANCHOR.TOP
            last = (j == 4) if horizontal else (i == 4)
            cell.fill.solid()
            if is_label:
                cell.fill.fore_color.rgb = (ACCENT_TINT if ours and last else HEAD_TINT)
            else:
                cell.fill.fore_color.rgb = (ACCENT_TINT if ours and last else WHITE)
            tf = cell.text_frame
            tf.word_wrap = True
            if is_label:
                fill_tf(tf, [content], size=12 if horizontal else 12, bold=True,
                        color=ACCENT if (ours and last) else NAVY, space_after=0)
            else:
                paras = content if (content and isinstance(content[0], (dict, list))) else [content]
                fill_tf(tf, paras, size=size, color=TEXT, space_after=3)
            if horizontal:
                if j < 4:
                    _cell_border(cell, "R", color=WHITE, w=2)
            else:
                _cell_border(cell, "B", color=WHITE, w=2)
    return tbl


# ---------------------------------------------------------------- charts
def _style_axis(ax, size=11, color=MUTED, fmt=None):
    ax.tick_labels.font.size = Pt(size)
    ax.tick_labels.font.color.rgb = color
    if fmt:
        ax.tick_labels.number_format, ax.tick_labels.number_format_is_linked = fmt, False


def bar_chart(slide, x, y, w, h, categories, series, colors, title=None, axis_title=None, fmt="+0.00;-0.00;0.00",
              axis_fmt="+0.0;-0.0;0", vmin=None, vmax=None, major=None, horizontal=False, legend=True,
              label_size=11, point_colors=None, gap=70, name=None, cat_size=12):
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
    _style_axis(va, 11, MUTED, axis_fmt)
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
    _style_axis(ca, cat_size, TEXT)
    return ch


def xy_chart(slide, x, y, w, h, series, colors, xr, yr, xfmt="0", yfmt="0.0", xtitle=None, ytitle=None,
             widths=None, marker_series=(), name=None, font=10, title=None):
    """Native XY line chart. series: [(name, [(x, y), ...])]; xr / yr: (min, max, major)."""
    cd = XyChartData()
    for nm, pts in series:
        sr = cd.add_series(nm)
        for a, b in pts:
            sr.add_data_point(a, b)
    gf = slide.shapes.add_chart(XL_CHART_TYPE.XY_SCATTER_LINES_NO_MARKERS, Inches(x), Inches(y), Inches(w),
                                Inches(h), cd)
    if name:
        gf.name = name
    ch = gf.chart
    ch.has_legend = False
    ch.font.size = Pt(font)
    ch.font.name = BODY_FONT
    ch.font.color.rgb = TEXT
    if title:
        ch.has_title = True
        tf = ch.chart_title.text_frame
        tf.text = title
        r = tf.paragraphs[0].runs[0]
        r.font.size, r.font.bold, r.font.color.rgb, r.font.name = Pt(font + 2), True, NAVY, BODY_FONT
    else:
        ch.has_title = False
    for k, (sr, col) in enumerate(zip(ch.plots[0].series, colors)):
        sr.smooth = False
        if k in marker_series:
            sr.format.line.fill.background()
            sr.marker.style = XL_MARKER_STYLE.CIRCLE
            sr.marker.size = 8
            sr.marker.format.fill.solid()
            sr.marker.format.fill.fore_color.rgb = col
            sr.marker.format.line.color.rgb = col
        else:
            sr.format.line.color.rgb = col
            sr.format.line.width = Pt((widths or {}).get(k, 1.5))
            sr.marker.style = XL_MARKER_STYLE.NONE
    xa, ya = ch.category_axis, ch.value_axis
    for ax, (mn, mx, mj), fmt, ttl in ((xa, xr, xfmt, xtitle), (ya, yr, yfmt, ytitle)):
        ax.minimum_scale, ax.maximum_scale, ax.major_unit = mn, mx, mj
        _style_axis(ax, font, MUTED, fmt)
        ax.major_tick_mark = XL_TICK_MARK.NONE
        ax.has_major_gridlines = False
        ax.format.line.color.rgb = BORDER
        if ttl:
            ax.has_title = True
            atf = ax.axis_title.text_frame
            atf.text = ttl
            rr = atf.paragraphs[0].runs[0]
            rr.font.size, rr.font.bold, rr.font.color.rgb = Pt(font), False, MUTED
    xa.crosses = XL_AXIS_CROSSES.MINIMUM
    ya.crosses = XL_AXIS_CROSSES.MINIMUM
    ya.has_major_gridlines = True
    ya.major_gridlines.format.line.color.rgb = RGBColor(0xE5, 0xE7, 0xEB)
    ya.major_gridlines.format.line.width = Pt(0.75)
    return ch


# ---------------------------------------------------------------- slide frame
TAGS = {"sp": ("SP concept", WHITE, MUTED, MUTED), "paper": ("From the paper", NAVY, None, WHITE),
        "impl": ("Our implementation", WHITE, NAVY, NAVY), "ours": ("Our contribution", ACCENT, None, WHITE)}
STAGES = [("img", "Image"), ("fft", "FFT"), ("k", "k-space"), ("mask", "Mask"), ("norm", "× s"),
          ("net", "U-Net"), ("dc", "DC"), ("ifft", "IFFT"), ("mag", "|·|")]
OURS_STAGES = {"norm", "dc"}
GUIDE_ROWS = []


def tag_chips(s, right, y, tags, size=10):
    x = right
    for key in reversed(tags):
        label, fill, line, tcol = TAGS[key]
        w = 0.2 + 0.074 * len(label)
        x -= w
        c = shape(s, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, 0.27, fill=fill, line=line, radius=0.5, line_w=1)
        tf = c.text_frame
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        fill_tf(tf, [label], size=size, bold=True, color=tcol, align=PP_ALIGN.CENTER, space_after=0)
        c.name = f"Tag: {label}"
        x -= 0.1


def locator(s, active):
    """Footer pipeline locator: which stage of the reconstruction pipeline this slide is about."""
    x, y, w, h, g = 3.75, 7.03, 0.64, 0.25, 0.06
    for key, lab in STAGES:
        on = key in active
        fill = (ACCENT if key in OURS_STAGES else NAVY) if on else WHITE
        line = None if on else BORDER
        c = shape(s, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h, fill=fill, line=line, radius=0.3, line_w=0.75)
        tf = c.text_frame
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        fill_tf(tf, [lab], size=9, bold=on, color=WHITE if on else MUTED, align=PP_ALIGN.CENTER, space_after=0)
        c.name = f"Locator: {lab}"
        x += w + g


def new_slide(title, number, notes, kick=None, tags=(), active=None, label=None, objective=None, minutes=None):
    s = prs.slides.add_slide(TITLE_ONLY)
    t = s.shapes.title
    t.left, t.top, t.width, t.height = Inches(0.6), Inches(0.5), Inches(12.13), Inches(0.72)
    tf = t.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = 0
    tf.text = title
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT
    r = p.runs[0]
    r.font.size, r.font.bold, r.font.name, r.font.color.rgb = Pt(26), True, HEAD_FONT, NAVY
    if kick:
        tb(s, 0.6, 0.2, 7.0, 0.3, [kick.upper()], size=11, bold=True, color=ACCENT, name="Section")
    if tags:
        tag_chips(s, 12.73, 0.2, tags)
    tb(s, 0.6, 7.0, 3.0, 0.3, ["AI31203 · MA-RECON"], size=10, color=MUTED, name="Footer")
    tb(s, 10.7, 7.0, 2.03, 0.3, [label or f"{number} / {TOTAL_MAIN}"], size=10, color=MUTED, align=PP_ALIGN.RIGHT,
       name="Slide number")
    if active is not None:
        locator(s, active)
    s.notes_slide.notes_text_frame.text = notes
    GUIDE_ROWS.append((label or str(number), title, objective, minutes, notes))
    return s


ALL = {k for k, _ in STAGES}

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
    "Baseline": [[25.69, 23.37, 22.32, 20.58], [26.54, 24.39, 22.76, 21.08], [28.93, 28.43, 25.52, 25.23],
                 [28.95, 28.56, 25.53, 25.28]],
    "MA-RECON": [[28.36, 25.75, 24.73, 23.59], [28.88, 27.69, 25.13, 24.55], [28.96, 28.32, 25.44, 25.18],
                 [29.07, 28.65, 25.53, 25.31]],
}
RETRAINED = {"brain": {"Baseline": [28.97, 28.81, 25.61, 25.45], "MA-RECON": [28.94, 28.77, 25.64, 25.46]},
             "knee": {"Baseline": [30.22, 29.89, 27.15, 26.98], "MA-RECON": [30.29, 29.91, 27.29, 27.06]}}
MK = NUM["masks"]
NRM = NUM["norm"]
KN = NUM["knee"]
PIPE = NUM["pipeline"]


def minus(a, b):
    return [round(x - y, 2) for x, y in zip(a, b)]


def mean(v):
    return sum(v) / len(v)


def sci(v, digits=2):
    """3.557e-4 -> '3.56 × 10⁻⁴' as runs-friendly text."""
    e = int(np.floor(np.log10(abs(v))))
    return f"{v / 10 ** e:.{digits}f} × 10", f"{e}".replace("-", "−")


# ================================================================ slide 1: title
s = prs.slides.add_slide(TITLE_ONLY)
t = s.shapes.title
t.left, t.top, t.width, t.height = Inches(0.8), Inches(1.4), Inches(7.4), Inches(1.35)
tf = t.text_frame
tf.word_wrap = True
tf.vertical_anchor = MSO_ANCHOR.TOP
tf.margin_left = tf.margin_right = 0
tf.text = "MA-RECON: Reproduction and Analysis"
tf.paragraphs[0].alignment = PP_ALIGN.LEFT
r = tf.paragraphs[0].runs[0]
r.font.size, r.font.bold, r.font.name, r.font.color.rgb = Pt(38), True, HEAD_FONT, NAVY
tb(s, 0.8, 1.0, 7.6, 0.4, ["AI31203 · Signal Processing Foundations for AI and ML · Mini-project, Paper 6"],
   size=14, color=ACCENT, bold=True)
tb(s, 0.8, 2.85, 7.3, 0.9, ["Mask-Aware Deep Learning for Fast MRI k-Space Interpolation"], size=22, color=TEXT)
tb(s, 0.8, 3.75, 7.2, 0.8, ["A signal-processing view: Fourier sampling, aliasing, signal normalisation and data "
                           "consistency around a deep network"], size=15, color=MUTED)
TEAM = [("Kamarsu Srikar Prakash", "24AI10029"), ("Putha Sai Dharanidhar Ram", "24AI10004"),
        ("Anumandla Purna Sai", "24AI10017")]
tb(s, 0.8, 4.55, 3.6, 1.05, [{"runs": n_, "space_after": 2} for n_, _ in TEAM], size=16, color=TEXT,
   name="Team names")
tb(s, 3.75, 4.55, 1.6, 1.05, [{"runs": r_, "space_after": 2} for _, r_ in TEAM], size=16, color=MUTED,
   name="Roll numbers")
tb(s, 0.8, 5.65, 7.2, 0.4, ["Indian Institute of Technology Kharagpur · November 2026"], size=15, color=MUTED)
tb(s, 0.8, 6.3, 7.4, 0.6, ["Paper reproduced: N. Avidan and M. Freiman, “MA-RECON: Mask-aware deep-neural-network "
                           "for robust fast MRI k-space interpolation”, CMPB 244 (2024) 107942"],
   size=11, color=MUTED)
picture(s, "knee_image.png", 8.6, 1.75, 2.0, 2.0)
picture(s, "knee_kspace.png", 11.0, 1.75, 2.0, 2.0)
arrow(s, 10.65, 2.5, 10.95, 2.5, color=NAVY, width=2)
arrow(s, 10.95, 3.0, 10.65, 3.0, color=NAVY, width=2)
tb(s, 10.55, 2.05, 0.5, 0.4, [mt("ℱ")], size=16, color=NAVY, bold=True, align=PP_ALIGN.CENTER)
tb(s, 10.5, 3.05, 0.6, 0.4, [mt("ℱ^{−1}")], size=16, color=NAVY, bold=True, align=PP_ALIGN.CENTER)
caption(s, 8.6, 3.82, 2.0, "Image x", "spatial domain")
caption(s, 11.0, 3.82, 2.0, "k-space k", "frequency domain")
tb(s, 8.6, 4.65, 4.4, 0.5, ["The MRI scanner measures k-space; the image is its inverse Fourier transform. "
                            "Knee slice from our fastMRI data."], size=12, color=MUTED, align=PP_ALIGN.CENTER)
s.notes_slide.notes_text_frame.text = (
    "Introduce the team and the paper. Our topic sits right on this course: an MRI scanner does not take a picture, "
    "it measures the 2-D Fourier transform of the picture, called k-space. Measuring less of k-space makes the scan "
    "faster but breaks the sampling rules, so the image aliases. The paper, MA-RECON, trains a neural network to fill "
    "in the missing k-space and tells it which lines were measured. We reproduced it (Q3), and then used signal-"
    "processing reasoning to explain where its gain really comes from and to fix a failure (Q4).")
GUIDE_ROWS.append(("1", "Title", "Introduce the team, the paper and the signal-processing angle of the project.", 0.75,
                   s.notes_slide.notes_text_frame.text))

# ================================================================ slide 2: problem
s = new_slide("MRI is slow: k-space is measured one line at a time", 2, (
    "MRI does not take a photo. The scanner measures k-space, the 2-D Fourier transform of the image, and it does so "
    "line by line: each line is read out quickly, but stepping from one line to the next is slow, so scan time grows "
    "with the number of lines. Our slices have 320 lines. Long scans mean motion, discomfort and cost. The obvious "
    "speed-up is to measure only some lines: a quarter of them is R = 4, an eighth is R = 8. The price is aliasing, "
    "which the next slides explain. The paper's idea is to give the network the sampling mask. Our project has two "
    "parts: reproduce the paper, then analyse and fix what we found."),
    kick="Background", tags=("sp", "paper"), active={"mask"},
    objective="Motivate the problem: scan time is set by the number of k-space lines, so we undersample; "
              "introduce the paper's idea and our two project questions.", minutes=1.25)
items = [
    ("1", "The scanner measures k-space, line by line",
     "Each line is read out fast; stepping between lines is slow. Our slices have 320 lines."),
    ("2", "Scan time grows with the number of lines", "Minutes per scan: patients must stay still; motion blurs the "
                                                      "image; fewer patients per scanner."),
    ("3", "Speed-up: measure only some lines", "R = 4 keeps 1 line in 4, R = 8 keeps 1 in 8. The image becomes "
                                               "aliased and blurred, so the gaps must be filled."),
]
for i, (n, head, body) in enumerate(items):
    yy = 1.45 + i * 1.22
    badge(s, 0.6, yy + 0.05, n)
    tb(s, 1.2, yy, 5.5, 1.15, [{"runs": head, "bold": True, "color": NAVY, "size": 17, "space_after": 3},
                               {"runs": body, "size": 14.5}])
labels = [("Full sampling", "320 of 320 lines", 1.0), ("R = 4", "80 of 320 lines", 0.25),
          ("R = 8", "40 of 320 lines", 0.125)]
for i, (head, sub, frac) in enumerate(labels):
    xx = 7.3 + i * 1.85
    n = 32
    m = [1] * n if frac == 1.0 else mask_cols(n, "equi", 4 if frac == 0.25 else 8, offset=1)[0]
    draw_mask(s, xx, 1.75, 1.55, 1.55, m)
    caption(s, xx - 0.15, 3.35, 1.85, head, sub, size=14, sub_size=12, head_color=NAVY)
    shape(s, MSO_SHAPE.RECTANGLE, xx, 4.05, 1.55, 0.26, fill=CARD, line=BORDER, line_w=0.5)
    shape(s, MSO_SHAPE.RECTANGLE, xx, 4.05, 1.55 * frac, 0.26, fill=NAVY)
    tb(s, xx - 0.15, 4.34, 1.85, 0.3, [f"scan time ≈ {'100' if frac == 1 else ('25' if frac == 0.25 else '12.5')}%"],
       size=12, color=MUTED, align=PP_ALIGN.CENTER)
tb(s, 7.3, 1.35, 5.4, 0.35, ["Measured k-space lines (dark), schematic"], size=12, color=MUTED)
card(s, 0.6, 5.1, 5.95, 1.65, [
    {"runs": [("The paper: MA-RECON  ", {"bold": True, "color": NAVY}), ("(Avidan & Freiman, 2024)", {"color": MUTED,
                                                                                                    "size": 12})],
     "space_after": 4},
    {"runs": "A U-Net fills in the missing k-space and also receives the sampling mask M as an input. Claim: a "
             "knee-trained model generalises to brain (29.92 vs 23.35 dB at R = 4).", "size": 14},
], fill=CARD, size=15)
card(s, 6.8, 5.1, 5.93, 1.65, [
    {"runs": "Our project", "bold": True, "color": ACCENT, "space_after": 4},
    {"runs": [("Q3: ", {"bold": True}), ("reproduce the paper on a laptop GPU.  ", {}),
              ("Q4: ", {"bold": True}), ("explain with signal processing why it works and when it fails, "
                                         "and fix the failure.", {})], "size": 14},
], fill=ACCENT_TINT, size=15)

# ================================================================ slide 3: pipeline at a glance
s = new_slide("The pipeline: signal processing frames the neural network", 3, (
    "This is the whole project on one slide, and the strip at the bottom of every later slide shows where we are in "
    "it. Left to right: the image x; the Fourier transform gives k-space; the mask keeps only the measured lines, "
    "which is what the scanner gives us. Then the network: we scale the data to a standard level, the U-Net estimates "
    "the missing lines, we undo the scaling and put the measured lines back, and the inverse FFT and magnitude give "
    "the final image. Grey boxes are classical signal processing, navy is the paper's network, orange is what we "
    "added. The three cards are the key message: signal processing gives the network its input, its constraints and "
    "its evaluation. On this knee slice the final image scores 32.07 dB against 31.00 dB for zero-filling."),
    kick="Overview", tags=("sp", "paper", "ours"), active=ALL,
    objective="Give the complete end-to-end pipeline once, and show how the SP steps provide the network's input, "
              "constraints and evaluation; introduce the colour code and the footer locator.", minutes=1.5)
TS, X0, Y0 = 1.5, 0.6, 1.95
gap = (12.13 - 6 * TS) / 5
xs = [X0 + i * (TS + gap) for i in range(6)]
thumbs = ["knee_image.png", "knee_kspace.png", "knee_kspace_offset_R4.png", None, "knee_kspace_recon_nd.png",
          "knee_recon_nd.png"]
for i, img in enumerate(thumbs):
    if img:
        picture(s, img, xs[i], Y0, TS, TS, line=BORDER)
    else:
        blk = shape(s, MSO_SHAPE.ROUNDED_RECTANGLE, xs[i], Y0, TS, TS, fill=NAVY, radius=0.08)
        bars = [0.95, 0.7, 0.45, 0.3, 0.45, 0.7, 0.95]
        for b_i, bh in enumerate(bars):
            shape(s, MSO_SHAPE.RECTANGLE, xs[i] + 0.2 + b_i * 0.16, Y0 + 0.25, 0.1, bh, fill=C_FIX)
        tb(s, xs[i], Y0 + 1.12, TS, 0.35, ["U-Net"], size=14, bold=True, color=WHITE, align=PP_ALIGN.CENTER)
ops = [("ℱ", "FFT", "sp"), ("M ⊙", "sample", "sp"), ("× s", "normalise", "ours"), ("÷ s, DC", "keep measured", "ours"),
       ("|ℱ^{−1}(·)|", "IFFT, magnitude", "sp")]
OPS_STYLE = {"sp": (WHITE, NAVY, NAVY), "ours": (ACCENT, None, WHITE)}
for i, (sym, word, kind) in enumerate(ops):
    gx = xs[i] + TS
    cx = gx + gap / 2
    arrow(s, gx + 0.04, Y0 + TS / 2, gx + gap - 0.04, Y0 + TS / 2, color=NAVY, width=2)
    fill, line, tcol = OPS_STYLE[kind]
    w = 1.12
    c = shape(s, MSO_SHAPE.ROUNDED_RECTANGLE, cx - w / 2, 1.38, w, 0.48, fill=fill, line=line, radius=0.3, line_w=1.25)
    tf = c.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    fill_tf(tf, [{"runs": mt(sym), "size": 13, "bold": True, "space_after": 0},
                 {"runs": word, "size": 9.5, "space_after": 0}], color=tcol, align=PP_ALIGN.CENTER)
heads = [("Image x", "what we want"), ("k-space", mt("k = ℱ(x)")), ("Measured", mt("k_{us} = M ⊙ k")),
         ("Network", "estimates missing lines"), ("Output k-space", "measured lines kept"),
         ("Reconstruction", mt("x̂ = |ℱ^{−1}(k̂)|"))]
for i, (h_, sub) in enumerate(heads):
    caption(s, xs[i] - 0.3, Y0 + TS + 0.06, TS + 0.6, h_, sub, size=13, sub_size=12, h=0.62)
tb(s, xs[5] - 0.3, Y0 + TS + 0.62, TS + 0.6, 0.3, [f"{PIPE['psnr_marecon_nd']:.2f} dB (zero-filled "
                                                    f"{PIPE['psnr_zf']:.2f})"], size=11, color=ACCENT, bold=True,
   align=PP_ALIGN.CENTER)
roles = [("1", "Input", "Signal processing → network",
          [T("ℱ gives the Fourier coefficients the scanner measures; M decides which ones exist. The network receives "
             "Re(k"), [("us", {"sub": True})], T("), Im(k"), [("us", {"sub": True})],
           T(") and, in MA-RECON, M.")]),
         ("2", "Constraints", "Signal processing inside the loop",
          [T("Ours: rescale every scan to one signal level (× s, ÷ s) and keep the measured lines exactly (DC). "
             "The U-Net only estimates what is missing.")]),
         ("3", "Evaluation", "Network → signal processing",
          [T("ℱ"), [("−1", {"sup": True})], T(" and the magnitude give the image; PSNR / SSIM compare it with the "
                                              "fully sampled image. Zero-filling, ℱ"), [("−1", {"sup": True})],
           T("(M ⊙ k), is the no-network reference.")])]
for i, (n, head, sub, body) in enumerate(roles):
    xx = 0.6 + i * 4.1
    runs = [r_ for part in body for r_ in part]
    card(s, xx, 4.55, 3.93, 2.2, [
        {"runs": [(head, {"bold": True, "color": ACCENT if i == 1 else NAVY, "size": 16}),
                  (f"   {sub}", {"size": 11.5, "color": MUTED})], "space_after": 5},
        {"runs": runs, "size": 13.5}], fill=ACCENT_TINT if i == 1 else CARD, size=13.5, margin=0.18)
    badge(s, xx - 0.12, 4.43, n, d=0.36, fill=ACCENT if i == 1 else NAVY, size=12)

# ================================================================ slide 4: Fourier transform
s = new_slide("Fourier transform: the scanner measures spatial frequencies", 4, (
    "Everything starts with the 2-D Fourier transform. The image x and k-space k hold exactly the same information; "
    "the FFT and inverse FFT move between them. Why does a scanner give k-space and not the image? Inside the magnet, "
    "field gradients make the protons at each position precess at a slightly different frequency, so the coil "
    "receives the sum of all positions, each with its own phase: that sum is exactly the Fourier integral at one "
    "spatial frequency, which moves through k-space as the gradients change. So the scanner literally samples the "
    "Fourier transform. Bottom left: every k-space point stands for one 2-D wave; near the centre the waves are slow, "
    "far out they are fast. Our code uses the centred, orthonormal FFT from fastMRI, so no energy is lost."),
    kick="Signal-processing foundations · A", tags=("sp",), active={"img", "fft", "k"},
    objective="Explain spatial vs frequency domain, the 2-D DFT, and why an MRI scanner measures k-space rather "
              "than the image.", minutes=1.5)
picture(s, "knee_image.png", 0.6, 1.45, 2.3, 2.3)
picture(s, "knee_kspace.png", 4.35, 1.45, 2.3, 2.3)
arrow(s, 3.0, 2.35, 4.25, 2.35, color=NAVY, width=2.25)
arrow(s, 4.25, 2.9, 3.0, 2.9, color=NAVY, width=2.25)
tb(s, 3.0, 1.88, 1.25, 0.42, [mt("ℱ")], size=17, color=NAVY, bold=True, align=PP_ALIGN.CENTER)
tb(s, 3.0, 2.96, 1.25, 0.42, [mt("ℱ^{−1}")], size=17, color=NAVY, bold=True, align=PP_ALIGN.CENTER)
tb(s, 3.0, 3.3, 1.25, 0.4, ["FFT / IFFT"], size=11, color=MUTED, align=PP_ALIGN.CENTER)
caption(s, 0.45, 3.8, 2.6, [("Spatial domain  ", {})] + mt("x[m, n]"), "pixel intensity at position (m, n)")
caption(s, 4.2, 3.8, 2.6, [("Frequency domain  ", {})] + mt("k[u, v]"), "complex; log |k| shown")
tb(s, 0.6, 4.55, 6.3, 0.32, [[("Each k-space point (u, v) is one 2-D wave ", {})] +
                             mt("e^{i2π(um + vn)/N}") + [(" across the whole image:", {})]], size=13, color=TEXT)
for i, (img, lab) in enumerate((("wave_low.png", "near the centre: slow"), ("wave_mid.png", "middle"),
                                ("wave_high.png", "far out: fast"))):
    xx = 0.6 + i * 2.15
    picture(s, img, xx + 0.3, 4.95, 1.2, 1.2, line=BORDER)
    tb(s, xx, 6.18, 1.8, 0.3, [lab], size=12, color=MUTED, align=PP_ALIGN.CENTER)
sp_view(s, 7.15, 1.45, 5.58, [
    T("2-D discrete Fourier transform between the image and k-space."),
    [T("Field gradients make each position precess at its own frequency, so the coil signal is one Fourier "
       "coefficient per instant: ")[0]] + mt("s(t) = ∬ x(r) e^{−i2π k(t)·r} dr") + T(".  k-space is the raw data."),
    [mt("k = ℱ(x),  x = ℱ^{−1}(k)"), mt("k[u, v] = (1/N) Σ_{m,n} x[m, n] e^{−i2π(um + vn)/N}"),
     T("Orthonormal (N = 320): no information or energy is lost.", size=11.5, color=MUTED)],
    T("Two views of one signal: changing a single k-space value changes every pixel of the image."),
    T("Centred orthonormal FFT, as in fastMRI: fft2c / ifft2c in cloud_make_compact.py and marecon/data.py."),
], horizontal=False, h=5.25, size=13, label_w=1.25)

# ================================================================ slide 5: low and high frequencies
e4, e8 = 100 * KN["energy_centre4"], 100 * KN["energy_centre8"]
s = new_slide("Inside k-space: the centre holds contrast, the edges hold detail", 5, (
    "Now what the positions in k-space mean. The centre holds the low spatial frequencies, the slow changes: overall "
    "brightness, contrast and shape. The very centre point is proportional to the mean intensity of the image. The "
    "outside holds high frequencies: edges, fine texture and noise. The demo uses our real knee slice: keep only the "
    "centre and inverse-transform, you get a blurry but correct image; keep only the outside, you get just the edges. "
    f"The chart shows how concentrated the energy is: the central 4% of the columns hold {e4:.0f}% of the energy of "
    f"this slice. By Parseval's theorem energy is the same in both domains (we checked: the ratio is 1.0000002), so "
    "the centre also tells us how bright the image is. Every mask therefore keeps the centre, and our normalisation "
    "later uses it."),
    kick="Signal-processing foundations · A", tags=("sp",), active={"k"},
    objective="Explain low vs high spatial frequencies and energy concentration (with Parseval), which justify "
              "the fully sampled centre and our brightness estimate.", minutes=1.5)
picture(s, "knee_kspace.png", 0.6, 1.45, 2.55, 2.55)
shape(s, MSO_SHAPE.RECTANGLE, 0.6 + 2.55 / 2 - 0.3, 1.45 + 2.55 / 2 - 0.3, 0.6, 0.6, line=ACCENT, line_w=2)
tb(s, 0.68, 1.5, 2.4, 0.3, ["high frequencies"], size=11, bold=True, color=WHITE)
tb(s, 3.35, 1.45, 3.4, 2.6, [
    {"runs": [("Centre: low frequencies", {"bold": True, "color": ACCENT})], "space_after": 2},
    {"runs": "slow changes: brightness, contrast, shape. k[0, 0] ∝ mean intensity.", "size": 13.5,
     "space_after": 10},
    {"runs": [("Outside: high frequencies", {"bold": True, "color": NAVY})], "space_after": 2},
    {"runs": "fast changes: edges, fine texture, noise.", "size": 13.5, "space_after": 10},
    {"runs": "Orange box = lowest frequencies; brightness falls by orders of magnitude towards the edge (log scale).",
     "size": 12, "color": MUTED},
], size=14.5)
tb(s, 0.6, 4.2, 6.2, 0.3, [[("Keep part of k-space, then ", {})] + mt("ℱ^{−1}") + [(" (our knee slice):", {})]],
   size=13, color=MUTED)
for k_, (xx, inner, img, head, sub) in enumerate([
        (0.6, True, "knee_lowfreq.png", "Centre only", "blurry, correct contrast"),
        (3.75, False, "knee_highfreq.png", "Outside only", "edges and detail only")]):
    yy = 4.6
    if inner:
        shape(s, MSO_SHAPE.RECTANGLE, xx, yy + 0.5, 0.8, 0.8, fill=DARK, line=BORDER)
        shape(s, MSO_SHAPE.RECTANGLE, xx + 0.3, yy + 0.8, 0.2, 0.2, fill=WHITE)
    else:
        shape(s, MSO_SHAPE.RECTANGLE, xx, yy + 0.5, 0.8, 0.8, fill=WHITE, line=BORDER)
        shape(s, MSO_SHAPE.RECTANGLE, xx + 0.3, yy + 0.8, 0.2, 0.2, fill=DARK)
    arrow(s, xx + 0.86, yy + 0.9, xx + 1.06, yy + 0.9, color=NAVY, width=1.5)
    picture(s, img, xx + 1.1, yy, 1.8, 1.8)
    caption(s, xx + 0.9, yy + 1.82, 2.2, head, sub, size=12.5, sub_size=11.5, h=0.5)
curve = [(a, b) for a, b in KN["energy_curve"] if a <= 30]
ch = xy_chart(s, 7.1, 1.45, 5.63, 3.2, [("energy", curve), ("marks", [(4.06, e4)])], [NAVY, ACCENT],
              (0, 30, 5), (0, 100, 20), xfmt='0"%"', yfmt='0"%"', xtitle="central columns kept (% of 320)",
              ytitle="share of energy", marker_series=(1,), name="Energy chart", font=11,
              title="Energy inside the central columns (one knee slice)")
tb(s, 9.2, 2.55, 3.4, 0.6, [{"runs": f"central 4% of columns: {e4:.1f}% of the energy", "bold": True,
                              "color": ACCENT}, {"runs": f"central 8% (the R = 4 centre): {e8:.1f}%", "size": 11.5,
                                                 "color": MUTED}], size=12.5, space_after=1)
arrow(s, 9.15, 2.7, 8.72, 2.15, color=ACCENT, width=1.5)
card(s, 7.1, 4.85, 5.63, 1.9, [
    {"runs": "Parseval's theorem", "bold": True, "color": NAVY, "size": 15, "space_after": 3},
    {"runs": mt("Σ_{m,n} |x[m, n]|^{2} = Σ_{u,v} |k[u, v]|^{2}"), "align": PP_ALIGN.CENTER, "size": 17,
     "color": NAVY, "space_after": 4},
    {"runs": f"Energy is the same in both domains (our slice: ratio = {KN['parseval_ratio']:.7f}). So k-space energy "
             "near the centre measures image brightness: the reason every mask keeps the centre.", "size": 13},
], fill=CARD, size=13)

# ================================================================ slide 6: sampling
s = new_slide("Sampling: the mask M chooses which k-space lines are measured", 6, (
    "Sampling in symbols. The scanner measures k-space column by column; the mask M is 1 for a measured column and 0 "
    "for a skipped one. The forward model is k_us = M times F of x plus noise, element by element. With 320 columns, "
    "R = 4 means 80 measured columns and R = 8 means 40, so the scan is 4 or 8 times shorter. Every mask keeps a fully "
    "sampled centre: 26 columns at R = 4 and 13 at R = 8. Link to Nyquist: in k-space, the line spacing sets the "
    "field of view, FOV = 1 / delta-k. Measuring every R-th line multiplies the spacing by R, so the alias-free field "
    "of view shrinks to FOV / R, smaller than the knee, and the image folds onto itself. That is the next slide. Our "
    "make_mask function reproduces the authors' mask rules exactly; we checked them line by line."),
    kick="Signal-processing foundations · B", tags=("sp", "paper"), active={"mask"},
    objective="Formalise undersampling: binary mask, forward model k_us = M ⊙ ℱ(x) + n, acceleration R, the "
              "fully sampled centre, and the Nyquist link to aliasing.", minutes=1.75)
tb(s, 0.6, 1.4, 7.0, 0.32, ["One column = one k-space line; measured columns are white in k-space and navy in M."],
   size=12.5, color=MUTED)
for i, (img, head, sub) in enumerate((("knee_kspace.png", mt("k = ℱ(x)"), "all 320 lines"),
                                      ("mask_channel.png", mt("M"), "80 of 320 lines (R = 4)"),
                                      ("knee_kspace_offset_R4.png", mt("k_{us} = M ⊙ k"), "what the scanner gives"))):
    xx = 0.6 + i * 2.5
    picture(s, img, xx, 1.8, 2.05, 2.05, line=BORDER)
    caption(s, xx - 0.2, 3.88, 2.45, head, sub, size=14, sub_size=12)
tb(s, 2.62, 2.5, 0.5, 0.6, [mt("⊙")], size=26, bold=True, color=NAVY, align=PP_ALIGN.CENTER)
tb(s, 5.12, 2.5, 0.5, 0.6, [mt("=")], size=26, bold=True, color=NAVY, align=PP_ALIGN.CENTER)
card(s, 0.6, 4.65, 3.6, 2.1, [
    {"runs": "Undersampling model", "bold": True, "color": NAVY, "size": 14.5, "space_after": 4},
    {"runs": mt("k_{us} = M ⊙ ℱ(x) + n"), "align": PP_ALIGN.CENTER, "size": 19, "color": NAVY, "space_after": 5},
    {"runs": mt("M ∈ {0, 1}") + T(": 1 = measured"), "size": 12.5, "space_after": 1},
    {"runs": mt("⊙") + T(": element-wise product"), "size": 12.5, "space_after": 1},
    {"runs": mt("n") + T(": measurement noise"), "size": 12.5, "space_after": 1},
], fill=CARD, size=13, margin=0.16)
rows = [["", "Lines", "Centre", "Time"],
        ["R = 4", "80 / 320", "26 (8%)", "25%"],
        ["R = 8", "40 / 320", "13 (4%)", "12.5%"]]
card(s, 4.4, 4.65, 3.25, 2.1, [
    {"runs": [("Acceleration  ", {"bold": True, "color": NAVY})] + mt("R = N / N_{measured}", color=NAVY),
     "size": 14.5}], fill=CARD, size=14, margin=0.16)
table(s, 4.55, 5.2, 2.95, rows, [0.65, 0.85, 0.8, 0.65], row_h=0.42, size=12.5, align="lccc",
      header_fill=HEAD_TINT, header_color=NAVY, name="Acceleration table")
sp_view(s, 7.9, 1.45, 4.83, [
    T("Measure only the k-space columns where M = 1; the rest are never acquired."),
    T("Scan time grows with the number of lines: measuring 1/R of them is about R× faster."),
    [mt("k_{us} = M ⊙ ℱ(x) + n,  M[u, v] = m[v] ∈ {0, 1}"), mt("R = 320 / Σ_{v} m[v]")],
    T("Nyquist: line spacing must be ") + mt("Δk ≤ 1/FOV") + T(". Every R-th line gives spacing ") + mt("RΔk") +
    T(", so the alias-free field of view shrinks to FOV/R and the image folds (next slide). The full centre keeps "
      "contrast."),
    T("make_mask (marecon/data.py): the authors' exact rules, checked against their apply_mask."),
], horizontal=False, h=5.3, size=12.5, label_w=1.15)

# ================================================================ slide 7: aliasing and zero-filling
s = new_slide("Aliasing: zero-filled lines make the image fold onto itself", 7, (
    "What happens if we simply put zeros in the missing lines and take the inverse FFT? That is the zero-filled "
    "image, x_zf. The convolution theorem explains the damage: multiplying k-space by the mask is the same as "
    "convolving the image with the mask's point-spread function, F-inverse of M. Second image, a pure demonstration: "
    "every 4th line and no centre. The point-spread function is four equal spikes 80 pixels apart, so we see four "
    "overlapping copies of the knee: textbook aliasing from sampling below Nyquist. With the paper's mask, the full "
    "centre keeps the copies weak: the image looks fine but the error map shows ghost edges, and at R = 8 the image "
    "is also blurred because high frequencies are missing. Zero-filling is the network's input and also our "
    "no-network reference in every result; the paper does not report it."),
    kick="Signal-processing foundations · C", tags=("sp",), active={"mask", "ifft", "mag"},
    objective="Show what undersampling does to the image: zero-filling, the convolution theorem / PSF view of "
              "aliasing, and a visual comparison with the fully sampled image.", minutes=1.75)
tb(s, 0.6, 1.35, 12.13, 0.45, [mt("x_{zf} = ℱ^{−1}(M ⊙ k)  ∝  ℱ^{−1}(M) ⊛ x") +
                               T("      zero-fill, inverse FFT: a product in k-space is a convolution in the image",
                                 font=BODY_FONT, size=13, color=MUTED)], size=20, color=NAVY,
   align=PP_ALIGN.CENTER)
imgs = [("knee_image.png", "Fully sampled", "reference x", MUTED),
        ("knee_zf_comb_R4.png", "Every 4th line, no centre", f"demo: 4 copies · {MK['comb_R4']['psnr_zf']:.1f} dB", ACCENT),
        ("knee_zf_offset_R4.png", "Zero-filled, R = 4", f"paper's mask · {MK['offset_R4']['psnr_zf']:.1f} dB", MUTED),
        ("knee_err_offset_R4.png", "Error, R = 4", mt("|x − x_{zf}|") + T(" ×3: ghost edges"), MUTED),
        ("knee_zf_offset_R8.png", "Zero-filled, R = 8", f"more blur · {MK['offset_R8']['psnr_zf']:.1f} dB", MUTED)]
for i, (img, head, sub, col) in enumerate(imgs):
    xx = 0.6 + i * 2.43
    picture(s, img, xx, 1.95, 2.1, 2.1, line=BORDER)
    caption(s, xx - 0.15, 4.08, 2.4, head, sub, size=13, sub_size=11.5, sub_color=col)
sp_view(s, 0.6, 4.85, 12.13, [
    T("Set every unmeasured k-space value to 0, then apply the inverse FFT."),
    T("The simplest reconstruction. It is the network's input and our no-network reference in every result."),
    [mt("x_{zf} = ℱ^{−1}(M ⊙ k)"), T("Convolution theorem: blur and copies come from the PSF ℱ") +
     [("−1", {"sup": True}), ("(M).", {})]],
    T("Regular gaps: shifted ghost copies (aliasing). Missing outer lines: blur. R = 8 is worse than R = 4."),
    T("The network input is exactly M ⊙ k; zero-filled PSNR is reported for every test (the paper does not)."),
], horizontal=True, h=1.9, size=12.5)

# ================================================================ slide 8: three masks
s = new_slide("Three sampling masks: regular gaps give ghosts, random gaps noise", 8, (
    "The paper uses three kinds of mask, all with the same number of lines. The Fixed model is trained with one "
    "equispaced mask that never changes. Baseline and MA-RECON are trained with equispaced masks whose offset "
    "changes from slice to slice. Random masks are only used for testing, as an unseen pattern. The charts are the "
    "point-spread functions, F-inverse of each mask, computed from the masks themselves. Equispaced masks have "
    "strong side spikes about 57 pixels away, because the outer lines are about 5.6 columns apart once the centre "
    "takes its share: these spikes are the ghost copies. The random mask spreads the error into low, noise-like side "
    "lobes. Zero-filled PSNR is almost the same for all three, so the masks change the structure of the error, not "
    "its size. Our results show why that matters: networks trained on equispaced masks gain about 1 dB on "
    "equispaced tests but only 0.3 to 0.4 dB on random ones."),
    kick="Signal-processing foundations · D", tags=("paper", "impl"), active={"mask"},
    objective="Compare the fixed equispaced, offset equispaced and random masks through their point-spread "
              "functions and zero-filled images, and link the pattern to the reconstruction results.", minutes=1.75)
cols = [("Fixed equispaced", "trains the Fixed model", "equi", [0, 0, 0], None, "fixed_R4"),
        ("Equispaced, random offset", "trains Baseline and MA-RECON; tested", "equi", [1, 3, 0], None, "offset_R4"),
        ("Random", "test only: an unseen pattern", "rand", None, [3, 5, 8], "random_R4")]
for c_i, (head, sub, kind, offs, seeds, key) in enumerate(cols):
    x0 = 0.6 + c_i * 4.15
    tb(s, x0, 1.38, 3.9, 0.55, [{"runs": head, "bold": True, "color": NAVY, "size": 16, "space_after": 0},
                                {"runs": sub, "size": 12, "color": MUTED}], size=14)
    for k_ in range(3):
        m, cen = (mask_cols(40, "equi", 4, offs[k_]) if kind == "equi" else mask_cols(40, "rand", 4, seed=seeds[k_]))
        draw_mask(s, x0, 2.02 + k_ * 0.3, 3.2, 0.22, m, centre=cen)
        tb(s, x0 + 3.27, 2.0 + k_ * 0.3, 0.7, 0.26, [f"slice {k_ + 1}"], size=10, color=MUTED)
    psf = MK[key]["psf"]
    W = len(psf)
    pts = [(j - W // 2, psf[j]) for j in range(W)]
    xy_chart(s, x0 - 0.05, 2.95, 2.4, 1.85, [("PSF", pts)], [C_MA if kind == "rand" else NAVY], (-160, 160, 80),
             (0, 1, 0.5), xfmt="0", yfmt="0.0", name=f"PSF {head}", font=10, widths={0: 1.25})
    lobe = MK[key]["psf_peak_side"]
    side = [j for j in range(W) if abs(j - W // 2) > 3]
    jmax = max(side, key=lambda j: psf[j])
    where = f"±{abs(jmax - W // 2)} px" if kind == "equi" else "noise-like"
    tb(s, x0, 4.8, 2.35, 0.5, [{"runs": mt("|ℱ^{−1}(M)|") + T("  point-spread function", size=11, color=MUTED),
                                "size": 12, "space_after": 0},
                               {"runs": (f"largest side lobe {lobe:.2f}, {where}" if kind == "equi" else
                                          f"side lobes ≤ {lobe:.2f}, {where}"), "size": 11.5,
                                "color": ACCENT if kind == "equi" else C_MA, "bold": True}],
       size=12, align=PP_ALIGN.CENTER)
    picture(s, f"knee_zf_{key}.png", x0 + 2.4, 3.02, 1.55, 1.55, line=BORDER)
    tb(s, x0 + 2.3, 4.6, 1.75, 0.5, [{"runs": "zero-filled", "size": 11.5, "color": MUTED, "space_after": 0},
                                     {"runs": f"{MK[key]['psnr_zf']:.2f} dB", "bold": True, "size": 12.5}],
       size=12, align=PP_ALIGN.CENTER)
card(s, 0.6, 5.45, 12.13, 1.3, [
    {"runs": [("Effect on reconstruction.  ", {"bold": True, "color": ACCENT}),
              ("Zero-filled PSNR is almost the same for all three (31.0–31.3 dB here): the pattern changes the ", {}),
              ("structure", {"italic": True}), (" of the error, not its size. Networks trained on equispaced masks "
                                               "learn to undo coherent ghosts: on knee at R = 4 they gain "
                                               f"+1.0 to +1.1{NB}dB over zero-filling with equispaced test masks, but "
                                               f"only +0.3 to +0.4{NB}dB with random masks (Q3, all three models).", {})]}],
    fill=ACCENT_TINT, size=14, anchor=MSO_ANCHOR.MIDDLE, margin=0.22)

# ================================================================ slide 9: complex input and network
s = new_slide("The network sees complex k-space as two real channels, plus M", 9, (
    "Each k-space sample is a complex number: a real part and an imaginary part, or equivalently a magnitude and a "
    "phase. The left images show both parts of our knee k-space: they look like noise because the phase changes "
    "quickly, but both carry the image. Ordinary convolutions work with real numbers, so the network gets the real "
    "and imaginary parts as two separate channels; nothing is lost. MA-RECON's idea is the third channel: the mask "
    "itself, so the network knows which values are real measurements. The paper's log transform, ten to the five "
    "times log of 1 plus k, is almost a plain gain of ten to the five here because our k-space values are tiny, so "
    "it does not equalise brightness: remember that for slide 13. The U-Net predicts a correction that is added to "
    "its input. Finally we undo the log, take the inverse FFT and the magnitude, and evaluate PSNR and SSIM on that "
    "magnitude image."),
    kick="The method", tags=("paper", "sp"), active={"net", "ifft", "mag"},
    objective="Explain complex-valued k-space (real/imaginary, magnitude/phase), why it is split into channels, the "
              "mask channel, the residual U-Net, and how the magnitude image is obtained for evaluation.", minutes=1.75)
tb(s, 0.6, 1.38, 4.0, 0.35, [{"runs": "k-space is complex", "bold": True, "color": NAVY, "size": 16}], size=16)
tb(s, 0.6, 1.72, 4.0, 0.42, [mt("k = a + i b = |k| e^{iφ}")], size=19, color=NAVY, align=PP_ALIGN.CENTER)
picture(s, "knee_k_real.png", 0.6, 2.22, 1.9, 1.9, line=BORDER)
picture(s, "knee_k_imag.png", 2.65, 2.22, 1.9, 1.9, line=BORDER)
caption(s, 0.5, 4.14, 2.1, [("Real part  ", {})] + mt("a"), None, size=12.5)
caption(s, 2.55, 4.14, 2.1, [("Imaginary part  ", {})] + mt("b"), None, size=12.5)
tb(s, 0.6, 4.43, 3.95, 0.3, [[("■", {"color": ACCENT}), (" negative   ", {}), ("■", {"color": NAVY}),
                              (" positive   (signed log scale)", {})]], size=11, color=MUTED, align=PP_ALIGN.CENTER)
# architecture
for k_, (img, lab, sub, col, dash) in enumerate((("knee_in_real.png", "Re(k_{us})", "channel 1", NAVY, False),
                                                 ("knee_in_imag.png", "Im(k_{us})", "channel 2", NAVY, False),
                                                 ("mask_channel.png", "M", "channel 3: MA-RECON only", ACCENT, True))):
    yy = 1.45 + k_ * 1.03
    picture(s, img, 4.95, yy, 0.92, 0.92, line=col)
    tb(s, 5.95, yy + 0.1, 1.45, 0.75, [{"runs": mt(lab), "bold": True, "color": col, "size": 14, "space_after": 0},
                                       {"runs": sub, "size": 11, "color": col if dash else MUTED}], size=13)
MIDY = 2.95
arrow(s, 7.25, MIDY, 7.48, MIDY, color=NAVY, width=2)
card(s, 7.5, MIDY - 0.45, 1.1, 0.9, [{"runs": "log", "bold": True, "align": PP_ALIGN.CENTER, "space_after": 0},
                                     {"runs": mt("10^{5}·log(1+k)"), "size": 11, "align": PP_ALIGN.CENTER}],
     fill=CARD, line=BORDER, size=13, margin=0.03, anchor=MSO_ANCHOR.MIDDLE)
tb(s, 7.25, MIDY + 0.5, 1.6, 0.55, [{"runs": mt("≈ 10^{5}·k") + T(": almost linear", size=11),
                                     "size": 11, "color": MUTED}], size=11, align=PP_ALIGN.CENTER)
arrow(s, 8.62, MIDY, 8.82, MIDY, color=NAVY, width=2)
shape(s, MSO_SHAPE.ROUNDED_RECTANGLE, 8.85, 2.0, 1.75, 1.9, fill=NAVY, radius=0.08)
for b_i, bh in enumerate([1.0, 0.75, 0.5, 0.32, 0.5, 0.75, 1.0]):
    shape(s, MSO_SHAPE.RECTANGLE, 9.05 + b_i * 0.2, 2.18, 0.12, bh, fill=C_FIX)
tb(s, 8.85, 3.22, 1.75, 0.6, [{"runs": "U-Net (fastMRI)", "bold": True, "space_after": 0},
                              {"runs": "conv → InstanceNorm → LeakyReLU", "size": 9.5}], size=12, color=WHITE,
   align=PP_ALIGN.CENTER)
arrow(s, 10.62, MIDY, 10.82, MIDY, color=NAVY, width=2)
shape(s, MSO_SHAPE.OVAL, 10.85, MIDY - 0.22, 0.44, 0.44, fill=WHITE, line=NAVY, line_w=2)
tb(s, 10.85, MIDY - 0.22, 0.44, 0.44, ["+"], size=20, bold=True, color=NAVY, align=PP_ALIGN.CENTER,
   anchor=MSO_ANCHOR.MIDDLE, space_after=0)
tb(s, 10.58, MIDY - 0.4, 0.3, 0.3, [mt("Δ")], size=13, color=NAVY, bold=True, align=PP_ALIGN.CENTER)
# residual path over the U-Net
arrow(s, 8.05, MIDY - 0.45, 8.05, 1.62, color=ACCENT, width=1.75, head=False)
arrow(s, 8.05, 1.62, 11.07, 1.62, color=ACCENT, width=1.75, head=False)
arrow(s, 11.07, 1.62, 11.07, MIDY - 0.24, color=ACCENT, width=1.75)
tb(s, 8.1, 1.32, 3.0, 0.3, ["residual: output = input + Δ"], size=11, color=ACCENT, bold=True, align=PP_ALIGN.CENTER)
arrow(s, 11.31, MIDY, 11.5, MIDY, color=NAVY, width=2)
card(s, 11.52, MIDY - 0.45, 1.21, 0.9, [{"runs": mt("k̂"), "bold": True, "align": PP_ALIGN.CENTER, "space_after": 0},
                                        {"runs": "Re, Im; undo log", "size": 10.5, "align": PP_ALIGN.CENTER,
                                         "color": MUTED}],
     fill=CARD, line=BORDER, size=15, margin=0.03, anchor=MSO_ANCHOR.MIDDLE)
arrow(s, 12.12, MIDY + 0.47, 12.12, 3.72, color=NAVY, width=2)
card(s, 10.7, 3.75, 2.03, 0.9, [{"runs": mt("x̂ = |ℱ^{−1}(k̂)|"), "bold": True, "align": PP_ALIGN.CENTER,
                                "space_after": 0, "size": 15},
                               {"runs": "magnitude → PSNR, SSIM", "size": 11, "align": PP_ALIGN.CENTER,
                                "color": MUTED}],
     fill=CARD, line=BORDER, size=14, margin=0.04, anchor=MSO_ANCHOR.MIDDLE)
sp_view(s, 0.6, 4.85, 12.13, [
    T("Split each complex sample into two real channels; MA-RECON adds the mask as a third channel."),
    T("Standard convolutions are real-valued. The mask tells the network which values are measurements (the "
      "paper's idea)."),
    [mt("input = [Re k_{us}, Im k_{us}, M] ∈ ℝ^{3×320×320}"), mt("k̂ = k_{us} + Δ,  x̂ = |ℱ^{−1}(k̂)|"),
     mt("|z| = √(Re(z)^{2} + Im(z)^{2})")],
    T("No information is lost by the split. The network edits Fourier coefficients; quality is judged on the "
      "magnitude image."),
    T("SliceDataset builds the channels; to_image() undoes the log, applies ℱ⁻¹ and the magnitude. The model file "
      "is the authors', unchanged."),
], horizontal=True, h=1.9, size=12)

# ================================================================ slide 10: data and setup
s = new_slide("Data and preprocessing: from raw scans to 320 × 320 k-space", 10, (
    "The data are fastMRI scans: single-coil knee for training and testing, and multi-coil brain only for testing. "
    "Preprocessing is itself signal processing, done once per scan with the orthonormal FFT: inverse FFT to the image, "
    "centre crop to the reconstruction size, which removes the readout oversampling, for brain combine the coils into "
    "one image with a geometric mean as the paper does, and FFT back. That gives 320 by 320 complex k-space for knee; "
    "brain sizes vary a little. The right table compares our budget with the paper's: 28% of the training scans, 10 "
    "epochs instead of 200, a 4 GB laptop GPU, and a different loss, explained next. So we compare trends with the "
    "paper, not exact numbers, and we report zero-filling for every test."),
    kick="Our implementation", tags=("impl",), active={"fft", "ifft"},
    objective="Describe the data, the SP preprocessing chain (IFFT, crop, coil combination, FFT), the splits, and "
              "how our setup differs from the paper's.", minutes=1.25)
steps = [(T("Raw fastMRI k-space"), "knee: single-coil · brain: multi-coil"),
         (mt("ℱ^{−1}") + T(": back to the image"), "orthonormal, centred inverse FFT"),
         (T("Centre-crop the image"), "320 × 320 for knee; removes the readout oversampling"),
         (T("Brain only: combine the coils"), "into one image by a geometric mean, as in the paper"),
         (mt("ℱ") + T(": back to k-space"), "stored once as compact complex64 files")]
for i, (head, sub) in enumerate(steps):
    yy = 1.42 + i * 0.68
    card(s, 0.6, yy, 5.9, 0.6, [{"runs": [(f"{i + 1}   ", {"color": ACCENT})] + head, "bold": True, "color": NAVY,
                                 "space_after": 0, "size": 14},
                                {"runs": sub, "size": 11.5, "color": MUTED}], fill=CARD, size=14, margin=0.12,
         anchor=MSO_ANCHOR.MIDDLE, space_after=0)
rows = [["Set", "Scans", "Slices", "Use"],
        ["Knee train", "275", "9,770", "training"],
        ["Knee validation", "40", "", "best epoch"],
        ["Knee test", "58", "2,054", "same anatomy"],
        ["Brain test", "86", "1,366", "never seen in training"]]
table(s, 0.6, 4.92, 5.9, rows, [1.75, 0.9, 0.95, 2.3], row_h=0.36, size=12.5, align="lccl",
      header_fill=HEAD_TINT, header_color=NAVY, fills={(4, j): ACCENT_TINT for j in range(4)},
      colors={(4, 3): ACCENT}, name="Data table")
rows = [["", "Paper", "Ours"],
        ["Training data", "973 knee scans (34,742 slices)", "275 knee scans (9,770 slices)"],
        ["Epochs", "200", "10"],
        ["Loss", "L1 on log k-space", "L1 on the magnitude image (next slide)"],
        ["Optimiser", "RMSprop, lr 0.01", "RMSprop, lr 0.001, batch 4"],
        ["Hardware", "2 × A100, about 48 h per model", "RTX 3050 Laptop (4 GB), about 65 min per model"],
        ["Test masks", "random, equispaced, radial", "equispaced and random, R = 4 (8% centre), R = 8 (4%)"],
        ["Zero-filled reference", "not reported", "reported for every test"]]
table(s, 6.85, 1.42, 5.88, rows, [1.6, 1.95, 2.33], row_h=0.55, size=12.5, align="lll",
      fills={(7, 2): ACCENT_TINT, (3, 2): ACCENT_TINT}, name="Paper vs ours")
tb(s, 6.85, 6.0, 5.88, 0.75, ["Same model file and the same masks as the authors' code. Metrics: PSNR and SSIM of the "
                              "magnitude image, per scan, averaged over scans. Data: NYU fastMRI Initiative."],
   size=11.5, color=MUTED)

# ================================================================ slide 11: loss and Parseval
s = new_slide("Choosing the loss: what Parseval's theorem tells us", 11, (
    "Our first obstacle. With the paper's loss, L1 on log k-space, validation PSNR equalled zero-filling to two "
    "decimals in every run: the network learned to copy its input. Signal processing explains it. L1 is minimised, "
    "coefficient by coefficient, by the median; for a missing high-frequency coefficient whose sign the network "
    "cannot yet predict, the median is zero, which is exactly the zero-filled value, so copying is a stable answer. "
    "Squared error behaves differently: by Parseval, the squared error in k-space equals the squared error in the "
    "image, so k-space MSE optimises image quality directly, and it gave +0.41 dB. L1 on the magnitude image goes "
    "further: it couples all coefficients through the inverse FFT and matches how we evaluate, giving +0.78 dB. We "
    "used it for all models. The paper's 200 epochs at a higher learning rate may escape the copy trap; our budget "
    "could not."),
    kick="Our implementation", tags=("impl",), active={"net", "ifft", "mag"},
    objective="Explain why the paper's k-space L1 loss collapsed to copying the input in our budget and how "
              "Parseval's theorem guided the switch to an image-domain loss.", minutes=1.5)
cats = ["k-space L1 (paper)\nlr 0.001, batch 4", "k-space L1\nlr 0.01, batch 4", "k-space L1\nlr 0.01, batch 1",
        "k-space MSE\nlr 0.001", "Image L1 (used)\nlr 0.001"]
vals = [round(28.7714 - 28.7714, 2), round(28.7736 - 28.7714, 2), round(28.7711 - 28.7714, 2),
        round(29.1846 - 28.7714, 2), round(29.5466 - 28.7714, 2)]
bar_chart(s, 0.6, 1.4, 6.9, 4.5, cats, [("PSNR gain over zero-filling", vals)], [C_ZF],
          title="Validation PSNR gain over zero-filling (dB), MA-RECON, 1–2 epochs",
          axis_fmt="0.0", fmt="+0.00;-0.00;0.00", vmin=0, vmax=1.0, major=0.2, legend=False, label_size=13,
          point_colors=[C_ZF, C_ZF, C_ZF, C_BASE, ACCENT], gap=55, name="Loss diagnostic chart", cat_size=11)
tb(s, 0.6, 6.0, 6.9, 0.75, ["Zero-filling: 28.77 dB (SSIM 0.630) on 20 validation scans. Image L1: 29.55 dB, SSIM "
                            "0.658. The k-space L1 runs differ from zero-filling by under 0.01 dB."],
   size=12, color=MUTED)
card(s, 7.8, 1.4, 4.93, 1.75, [
    {"runs": "Parseval's theorem (orthonormal ℱ)", "bold": True, "color": NAVY, "size": 15, "space_after": 4},
    {"runs": mt("‖x̂ − x‖_{2}^{2} = ‖k̂ − k‖_{2}^{2}"), "align": PP_ALIGN.CENTER, "size": 20, "color": NAVY,
     "space_after": 4},
    {"runs": "A squared error costs the same in k-space and in the image.", "size": 13, "space_after": 3},
    {"runs": f"Checked on our knee slice: energy ratio = {KN['parseval_ratio']:.7f}.", "size": 12, "color": MUTED},
], fill=CARD, size=13)
blocks = [("k-space MSE  → +0.41 dB", NAVY, CARD,
           "Equal to image MSE by Parseval (the log is ≈ a constant gain here), so it optimises PSNR directly."),
          ("k-space L1  → 0.00 dB", NAVY, CARD,
           "No Parseval identity for L1. Per coefficient it is minimised by the median, ≈ 0 for an unknown sign: "
           "exactly the zero-filled value. The network copied its input."),
          ("Image L1, used  → +0.78 dB", ACCENT, ACCENT_TINT,
           "L1 on |ℱ⁻¹(k̂)| couples all coefficients through the inverse FFT and matches the evaluation domain.")]
for i, (head, col, fillc, body) in enumerate(blocks):
    yy = 3.3 + i * 1.17
    card(s, 7.8, yy, 4.93, 1.07, [{"runs": head, "bold": True, "color": col, "size": 14.5, "space_after": 2},
                                  {"runs": body, "size": 12.5}], fill=fillc, size=12.5, margin=0.14)

# ================================================================ slide 12: Q3 results
s = new_slide("Q3: MA-RECON wins on brain, yet no model beats zero-filling", 12, (
    "The chart shows each model's PSNR minus zero-filling, so the zero line is the pure signal-processing answer, "
    "F-inverse of M times k, with no network. We use the paper's own test settings: random masks for knee, as in "
    "their Table 1, and equispaced masks for brain, as in their Table 2; all eight settings are in the backup. One: "
    "on knee the three models are close and slightly above zero-filling; the paper also has only a 0.15 dB gap. Two: "
    "on brain, MA-RECON beats Baseline and Fixed by 2.4 to 3.0 dB in all four brain settings: the paper's trend "
    "reproduces, though our gap at R = 4 is 2.7 dB against their 6.6. Three, the surprise: on brain every model is "
    "at or below zero-filling, so the networks make the image worse than doing nothing. The paper never reports "
    "zero-filling, so it could not see this."),
    kick="Reproduction (Q3)", tags=("impl",), active={"net"},
    objective="Present the reproduction: the paper's trend holds, and the zero-filled reference reveals that no "
              "model beats zero-filling on brain.", minutes=1.5)
cats = [f"Knee, R = 4\nZF {ZF_KNEE[1]:.2f} dB", f"Knee, R = 8\nZF {ZF_KNEE[3]:.2f} dB",
        f"Brain, R = 4\nZF {ZF_BRAIN[0]:.2f} dB", f"Brain, R = 8\nZF {ZF_BRAIN[2]:.2f} dB"]
ser = []
for mname in ("Fixed", "Baseline", "MA-RECON"):
    k, b = Q3["knee"][mname], Q3["brain"][mname]
    ser.append((mname, [round(k[1] - ZF_KNEE[1], 2), round(k[3] - ZF_KNEE[3], 2), round(b[0] - ZF_BRAIN[0], 2),
                        round(b[2] - ZF_BRAIN[2], 2)]))
bar_chart(s, 0.6, 1.4, 7.6, 3.6, cats, ser, [C_FIX, C_BASE, C_MA],
          title="PSNR minus zero-filling (dB): 0 = no network", vmin=-5, vmax=1, major=1, label_size=11,
          name="Q3 PSNR chart")
rows = [["SSIM", "Zero-filled", "Fixed", "Baseline", "MA-RECON"]]
for kname, v in SSIM.items():
    rows.append([kname] + [f"{x:.3f}" for x in v])
best = {}
for i, (kname, v) in enumerate(SSIM.items(), start=1):
    j = max(range(4), key=lambda q: v[q])
    best[(i, j + 1)] = True
table(s, 0.6, 5.1, 7.6, rows, [2.3, 1.3, 1.25, 1.35, 1.4], row_h=0.33, size=12, align="lcccc",
      bold_cells=set(best), name="Q3 SSIM table")
obs = [("1", "Knee: all three are close", f"Within 0.2{NB}dB of each other in every knee setting "
                                          f"(paper: MA-RECON leads Baseline by only 0.15{NB}dB)."),
       ("2", "Brain: MA-RECON beats Baseline", f"by 2.4–3.0{NB}dB in all four brain settings: the paper's trend "
                                               f"reproduces (paper's gap at R{NB}={NB}4: 6.6{NB}dB; ours: 2.7{NB}dB)."),
       ("3", "Surprise: no model beats zero-filling on brain", f"Fixed and Baseline lose 2.7–4.9{NB}dB, "
                                                               f"MA-RECON 0.0–2.5{NB}dB. The paper never "
                                                               f"reports zero-filling.")]
for i, (n, head, body) in enumerate(obs):
    yy = 1.45 + i * 1.8
    hl = (i == 2)
    card(s, 8.55, yy, 4.18, 1.63, [{"runs": head, "bold": True, "color": ACCENT if hl else NAVY, "size": 15,
                                    "space_after": 4}, {"runs": body, "size": 13}],
         fill=ACCENT_TINT if hl else CARD, size=13, margin=0.18)
    badge(s, 8.3, yy - 0.12, n, d=0.38, fill=ACCENT if hl else NAVY, size=13)

# ================================================================ slide 13: signal-strength mismatch
s = new_slide("Why brain fails: its k-space signal is 2–3× weaker than knee", 13, (
    "Why do the networks hurt brain images? We measured signal strength as the RMS of k-space; by Parseval that is "
    "also the RMS of the image, so it is literally how bright the scan is. Brain k-space is 2.0 to 3.1 times weaker "
    "than knee, depending on whether we use all of k-space, the always-measured centre, or the image peak. Second, "
    "the Baseline cannot sense that. Its first operation is a convolution followed by instance normalisation, which "
    "divides by the standard deviation, so any overall gain s cancels. Remember the log transform is almost linear "
    "here, so it does not help. Whatever the brightness, the Baseline adds the same knee-sized correction; on a "
    "signal 2 to 3 times weaker that correction is too big, which over-sharpens. MA-RECON's mask channel is 0 or 1 "
    "whatever the brightness, so the gain no longer cancels. The scale test on 12 knee slices confirms it: scaling "
    "the input changes the Baseline's correction by under half a percent, but MA-RECON's almost in proportion."),
    kick="Our analysis and fixes (Q4) · F", tags=("ours",), active={"norm"},
    objective="Define signal strength as k-space RMS, show the knee/brain amplitude mismatch, and explain with the "
              "scale test why the Baseline is blind to it while MA-RECON is not.", minutes=2.0)
card(s, 0.6, 1.4, 5.7, 1.0, [
    {"runs": [("Signal strength of a scan  ", {"bold": True, "color": NAVY, "size": 14})] +
     mt("r = √( (1/N) Σ_{u,v} |k[u, v]|^{2} )", size=17, color=NAVY), "space_after": 3},
    {"runs": "By Parseval, r is also the RMS of the image: it is how bright the scan is.", "size": 13},
], fill=CARD, size=13, margin=0.15)
bar_chart(s, 0.6, 2.5, 5.7, 2.2, ["all of k-space", "central 4% of\ncolumns", "image peak"],
          [("Knee ÷ brain", [round(3.45 / 1.69, 1), round(2.58 / 0.82, 1), round(2.73 / 1.02, 1)])], [C_BASE],
          title="Knee ÷ brain signal strength (median over scans)", fmt='0.0"×"', axis_fmt="0",
          vmin=0, vmax=4, major=1, legend=False, label_size=13, gap=90, name="Brightness ratio chart", cat_size=11)
bar_chart(s, 6.55, 1.4, 6.18, 3.25, ["s = 0.2", "s = 0.4", "s = 2.5"],
          [("Baseline", [0.2, 0.2, 0.4]), ("MA-RECON", [86, 68, 188]), ("Exact scaling |s−1|", [80, 60, 150])],
          [C_BASE, C_MA, C_ZF], title="Scale test: change in the correction when the input is × s (%)",
          fmt="General", axis_fmt="0", vmin=0, vmax=220, major=50, label_size=11, gap=60, name="Scale test chart")
lanes = [("Baseline", C_BASE, "k-space × s", "conv:  s·(W ∗ x)",
          "InstanceNorm divides by the std:  s cancels", "Same correction Δ at every brightness",
          "On weak brain data Δ is too big"),
         ("MA-RECON", C_MA, "k-space × s,  plus M (0 or 1)", "conv:  s·(W_{x} ∗ x) + W_{M} ∗ M",
          "InstanceNorm cannot remove s", "Δ follows the brightness", "Correction scales with the signal")]
for i, (name_, col, a, b, c, d, e) in enumerate(lanes):
    yy = 4.85 + i * 1.0
    tb(s, 0.6, yy + 0.05, 1.3, 0.8, [{"runs": name_, "bold": True, "color": col}], size=15, anchor=MSO_ANCHOR.MIDDLE)
    xs_ = [1.9, 4.2, 6.5, 8.8]
    for k_, (xx, txt) in enumerate(zip(xs_, [a, b, c, d])):
        runs = mt(txt) if k_ == 1 else T(txt)
        card(s, xx, yy, 2.1, 0.88, [{"runs": runs, "align": PP_ALIGN.CENTER}], fill=WHITE, line=col, size=12.5,
             margin=0.07, anchor=MSO_ANCHOR.MIDDLE)
        if k_ < 3:
            arrow(s, xx + 2.12, yy + 0.44, xs_[k_ + 1] - 0.02, yy + 0.44, color=col, width=1.5)
    card(s, 11.15, yy, 1.58, 0.88, [{"runs": e, "align": PP_ALIGN.CENTER, "bold": True,
                                     "color": ACCENT if i == 0 else C_MA}],
         fill=ACCENT_TINT if i == 0 else CARD, size=12, margin=0.06, anchor=MSO_ANCHOR.MIDDLE)
    arrow(s, 10.92, yy + 0.44, 11.13, yy + 0.44, color=col, width=1.5)

# ================================================================ slide 14: normalisation
rr, re_ = sci(NRM["r_ref"])
rb, rbe = sci(NRM["r_brain"])
rk, rke = sci(NRM["r_knee"])
rm, rme = sci(NRM["median_r_brain"])
s = new_slide("Fix 1: measure brightness in the always-sampled centre, rescale", 14, (
    "Our first fix removes the amplitude mismatch with a classical step: gain normalisation. For each scan we compute "
    "r_scan, the RMS of the central 4% of k-space columns: 13 of 320 columns, measured under every mask we use, so "
    "the estimate needs only real measurements and is fair at test time; and since the centre holds most of the "
    "energy, it tracks brightness well. We compare it with r_ref, the median of 40 knee training scans, scale the "
    f"input by s = r_ref / r_scan, run the network, and divide its output by s. Because the Fourier transform is "
    "linear, scaling k-space by s is exactly scaling the image by s. The images show it on one shared grey scale: "
    f"before, this knee is bright and this brain dim; after, both sit at the reference level. Over all 86 brain scans "
    f"the median s is {NRM['median_s_brain']:.1f}. Knee scans vary too, so every scan is normalised, not just brain."),
    kick="Our analysis and fixes (Q4) · F", tags=("ours",), active={"norm"},
    objective="Explain our brightness normalisation: RMS of the always-sampled centre, s = r_ref / r_scan, "
              "linearity of the FFT, scaling and inverse scaling, and why it fixes cross-anatomy reconstruction.",
    minutes=1.75)
tb(s, 0.6, 1.38, 3.3, 0.3, ["One shared grey scale for all four images"], size=11.5, color=MUTED,
   align=PP_ALIGN.CENTER)
tb(s, 0.5, 1.65, 1.5, 0.3, ["As measured"], size=12.5, bold=True, color=NAVY, align=PP_ALIGN.CENTER)
tb(s, 2.2, 1.65, 1.5, 0.3, [[("After × ", {})] + mt("s")], size=12.5, bold=True, color=ACCENT,
   align=PP_ALIGN.CENTER)
for r_i, (anat, before, after, rv, s_) in enumerate((("Knee", "bright_knee_before.png", "bright_knee_after.png",
                                                      (rk, rke), NRM["s_knee"]),
                                                     ("Brain", "bright_brain_before.png", "bright_brain_after.png",
                                                      (rb, rbe), NRM["s_brain"]))):
    yy = 1.95 + r_i * 1.68
    picture(s, before, 0.6, yy, 1.3, 1.3, line=BORDER)
    picture(s, after, 2.3, yy, 1.3, 1.3, line=BORDER)
    arrow(s, 1.94, yy + 0.65, 2.26, yy + 0.65, color=ACCENT, width=1.75)
    tb(s, 0.35, yy + 1.3, 1.8, 0.32, [[(f"{anat}  ", {"bold": True})] + mt("r = ") +
                                      [(rv[0], {}), (rv[1], {"sup": True})]], size=11, color=TEXT,
       align=PP_ALIGN.CENTER)
    tb(s, 2.1, yy + 1.3, 1.7, 0.32, [mt(f"s = {s_:.2f}")], size=11.5, color=ACCENT, bold=True,
       align=PP_ALIGN.CENTER)
flow = [("1  Measure", mt("r_{scan} = √(mean |k_{c}|^{2})"),
         mt("k_{c}") + T(": central 4% of columns (13 of 320), measured under every mask"),
         [("r = ", {}), (rb, {}), (rbe, {"sup": True})]),
        ("2  Compare", mt("s = r_{ref} / r_{scan}"),
         [("r", {}), ("ref", {"sub": True}), (f" = {rr}", {}), (re_, {"sup": True}),
          (": median of 40 knee training scans", {})],
         [(f"s = {NRM['r_ref'] * 1e4:.2f} / {NRM['r_brain'] * 1e4:.2f} = {NRM['s_brain']:.2f}", {})]),
        ("3  Scale, reconstruct", mt("ℱ(s·x) = s·ℱ(x)"),
         T("The FFT is linear: scaling k-space scales the image. The network sees knee-level data."),
         [(f"brain k-space × {NRM['s_brain']:.2f}", {})]),
        ("4  Undo", mt("k̂ = (1/s)·f_{θ}(s·k_{us}, M)"),
         T("Divide the output by s, then apply data consistency."),
         [(f"output ÷ {NRM['s_brain']:.2f}: back to the scan's own level", {})])]
for i, (head, eq_, sub, ex) in enumerate(flow):
    xx = 4.15 + i * 2.17
    card(s, xx, 1.45, 1.98, 3.15, [{"runs": head, "bold": True, "color": ACCENT, "size": 14, "space_after": 8},
                                   {"runs": eq_, "size": 13, "color": NAVY, "align": PP_ALIGN.CENTER,
                                    "space_after": 8},
                                   {"runs": sub, "size": 12, "color": TEXT, "space_after": 10}],
         fill=ACCENT_TINT if i in (1, 3) else CARD, size=13, margin=0.13)
    tb(s, xx + 0.13, 3.72, 1.72, 0.8, [{"runs": "Example: the brain scan", "size": 10.5, "color": MUTED,
                                        "space_after": 1}, {"runs": ex, "size": 12, "bold": True, "color": ACCENT}],
       size=12)
    if i < 3:
        arrow(s, xx + 2.0, 3.0, xx + 2.15, 3.0, color=ACCENT, width=1.75)
card(s, 4.15, 4.72, 8.58, 0.55, [{"runs": [("Brain: median ", {})] + mt("r_{scan}") +
                                  [(f" over 86 scans = {rm}", {}), (rme, {"sup": True}), (", so the median ", {})] +
                                  mt("s") + [(f" = {NRM['median_s_brain']:.1f}. Knee scans vary as well "
                                              f"(this one: s = {NRM['s_knee']:.2f}), so every scan is normalised.",
                                              {})]}],
     fill=WHITE, line=BORDER, size=12.5, margin=0.12, anchor=MSO_ANCHOR.MIDDLE)
sp_view(s, 0.6, 5.4, 12.13, [
    T("Per-scan gain normalisation of k-space, undone after the network."),
    T("The network learned knee-level amplitudes; brain is 2–3× weaker, so its corrections are the wrong size."),
    [mt("r_{scan} = √(mean|k_{c}|^{2})"), mt("s = r_{ref}/r_{scan}"), mt("ℱ(s·x) = s·ℱ(x)")],
    T("Every scan reaches the network at the same level. Alone, at test time, it lifts the Baseline on brain from "
      "−3.85 to +0.19 dB vs zero-filling (mean of 4 settings)."),
    T("centre_rms, norm_setup (data.py); reconstruct (metrics.py); flag --norm scan."),
], horizontal=True, h=1.38, size=11.5, ours=True)

# ================================================================ slide 15: data consistency
s = new_slide("Fix 2: data consistency keeps every measured k-space value", 15, (
    "Our second fix is data consistency. The scanner really measured some of the k-space values; those are the only "
    "ground truth we have, so the network should not change them. In the authors' code the line that enforces this "
    "is commented out, so their network can and does alter measured lines. The equation keeps the measured value "
    "where M is 1 and the network's prediction where M is 0. The toy example shows it with numbers: the network "
    "changed the measured 5.0 into 4.6 and 3.0 into 3.4, and data consistency puts the true values back, while the "
    "network's guesses fill the gaps. In signal-processing terms it is a projection onto the set of signals that "
    "agree with the measurements. On our knee slice we checked that after this step all 80 measured lines equal the "
    "scanner's values exactly. On its own it helps brain by 0.4 to 1.9 dB at test time."),
    kick="Our analysis and fixes (Q4) · G", tags=("sp", "ours"), active={"dc"},
    objective="Explain data consistency: measured k-space values must be preserved, the network only estimates the "
              "missing ones; give the equation with a numerical example.", minutes=1.5)
cols16 = [1, 0, 0, 0, 1, 0, 0, 1, 1, 1, 0, 0, 1, 0, 0, 0]
rows3 = [(mt("k_{us}") + T("  measured"), "meas"), (mt("k_{pred}") + T("  network"), "net"),
         (mt("k_{dc}") + T("  after DC"), "dc")]
gx0, gy0, cw, chh = 2.35, 1.5, 0.255, 0.42
for r_i, (lab, kind) in enumerate(rows3):
    yy = gy0 + r_i * 0.6
    tb(s, 0.6, yy, 1.7, chh, [lab], size=13, bold=True, color=TEXT, anchor=MSO_ANCHOR.MIDDLE)
    for c_i, m in enumerate(cols16):
        xx = gx0 + c_i * cw
        fill = (NAVY if m else WHITE) if kind == "meas" else (C_FIX if kind == "net" else (NAVY if m else C_FIX))
        shape(s, MSO_SHAPE.RECTANGLE, xx, yy, cw - 0.03, chh, fill=fill, line=BORDER, line_w=0.5)
        if kind == "net" and m:
            shape(s, MSO_SHAPE.RECTANGLE, xx, yy, cw - 0.03, chh, fill=None, line=ACCENT, line_w=1.5)
tb(s, 0.6, 3.25, 6.0, 0.3, [[("■", {"color": NAVY}), (" measured line   ", {}), ("■", {"color": C_FIX}),
                             (" filled by the network   ", {}), ("□", {"color": ACCENT}),
                             (" measured line changed by the network", {})]], size=11.5, color=MUTED)
toy = [["Line", "1", "2", "3", "4", "5", "6", "7", "8"],
       [mt("M"), "1", "0", "0", "0", "1", "0", "0", "0"],
       [mt("k_{us}"), "5.0", "0", "0", "0", "3.0", "0", "0", "0"],
       [mt("k_{pred}"), "4.6", "2.1", "1.0", "0.7", "3.4", "0.9", "0.5", "1.8"],
       [mt("k_{dc}"), "5.0", "2.1", "1.0", "0.7", "3.0", "0.9", "0.5", "1.8"]]
fills = {(i, j): ACCENT_TINT for i in range(1, 5) for j in (1, 5)}
colors = {(3, 1): ACCENT, (3, 5): ACCENT, (4, 1): NAVY, (4, 5): NAVY}
table(s, 0.6, 3.7, 6.0, toy, [1.2] + [0.6] * 8, row_h=0.32, size=12.5, align="lcccccccc", fills=fills,
      colors=colors, bold_cells={(4, 1), (4, 5)}, header_fill=HEAD_TINT, header_color=NAVY, name="Toy DC example")
tb(s, 0.6, 5.32, 6.0, 0.3, ["Toy numbers (one k-space row, 8 lines). Shaded = measured lines."], size=11,
   color=MUTED)
card(s, 6.95, 1.45, 5.78, 2.0, [
    {"runs": "Data-consistency equation", "bold": True, "color": NAVY, "size": 16, "space_after": 6},
    {"runs": mt("k_{dc} = M ⊙ k_{us} + (1 − M) ⊙ k_{pred}"), "align": PP_ALIGN.CENTER, "size": 22, "color": NAVY,
     "space_after": 6},
    {"runs": "Where M = 1 keep the measurement; where M = 0 keep the network's estimate.", "size": 14},
], fill=CARD, size=14, anchor=MSO_ANCHOR.MIDDLE)
card(s, 6.95, 3.6, 5.78, 1.7, [
    {"runs": "Checked on our data", "bold": True, "color": ACCENT, "size": 16, "space_after": 4},
    {"runs": f"After DC, all 80 measured lines of our knee slice equal the scanner's values exactly. In the authors' "
             f"code the DC call is commented out (pd_recon_models.py:178), so the network may change measured "
             f"lines.", "size": 14},
], fill=ACCENT_TINT, size=14, anchor=MSO_ANCHOR.MIDDLE)
sp_view(s, 0.6, 5.65, 12.13, [
    T("Replace the network's output at measured positions by the measured values."),
    T("Measured coefficients are the only ground truth; the network should estimate only what is missing."),
    [mt("k_{dc} = M ⊙ k_{us} + (1−M) ⊙ k_{pred}"), T("a projection onto all k-spaces that agree with the data",
                                                     size=11, color=MUTED)],
    T("The output never contradicts the scan; errors stay in unmeasured lines. Alone: +0.4 to +1.9 dB on brain."),
    T("reconstruct (metrics.py), after ÷ s; elementwise in the log domain, so exact. Flag --dc."),
], horizontal=True, h=1.12, size=11.5, ours=True)

# ================================================================ slide 16: Q4 results
s = new_slide("Q4: with both fixes, Baseline equals MA-RECON on brain", 16, (
    "First we tried the two fixes at test time on the trained Q3 models, then we retrained Baseline and MA-RECON "
    "with both fixes inside, on the same 10-epoch budget. The chart averages the four brain settings; zero is "
    "zero-filling. Data consistency alone helps a little. Normalisation is the big step: it lifts the Baseline from "
    "3.85 dB below zero-filling to slightly above it, while MA-RECON gains much less, because the mask channel had "
    "already made it partly robust to brightness, exactly the mechanism of slide 13. After retraining both models "
    "beat zero-filling in all four brain settings and are within 0.04 dB of each other. Retraining also removes the "
    "small knee cost of the test-time fixes. On knee, MA-RECON keeps a small, consistent edge. The images are one "
    "brain slice: the original Baseline over-sharpens, the retrained models do not. Each model was trained once, so "
    "we do not over-read differences near 0.1 dB."),
    kick="Our analysis and fixes (Q4)", tags=("ours",), active={"norm", "net", "dc"},
    objective="Show the effect of the fixes, first at test time and then retrained: both models beat zero-filling "
              "on brain and MA-RECON's brain advantage disappears.", minutes=1.75)
stages = ["Original\n(Q3)", "+ DC\n(test time)", "+ norm\n(test time)", "+ both\n(test time)",
          "Retrained\nwith both"]
ser = []
for mname in ("Baseline", "MA-RECON"):
    v = [round(mean(minus(TEST_TIME[mname][k], ZF_BRAIN)), 2) for k in range(4)]
    v.append(round(mean(minus(RETRAINED["brain"][mname], ZF_BRAIN)), 2))
    ser.append((mname, v))
bar_chart(s, 0.6, 1.4, 7.7, 3.4, stages, ser, [C_BASE, C_MA],
          title="Brain: PSNR minus zero-filling (dB), mean of 4 settings", vmin=-5, vmax=1, major=1, label_size=11,
          name="Q4 brain chart", cat_size=11)
stats = [("≤ 0.04 dB", "MA-RECON − Baseline on brain after retraining (was 2.4–3.0 dB)", ACCENT, ACCENT_TINT),
         ("4 / 4", "brain settings above zero-filling for both retrained models (+0.17 to +0.59 dB)", NAVY, CARD),
         ("+0.02 to +0.14", "dB: MA-RECON's small, consistent edge on knee after retraining", C_MA, CARD)]
for i, (big, small, col, fillc) in enumerate(stats):
    yy = 1.45 + i * 1.15
    card(s, 8.6, yy, 4.13, 1.03, [{"runs": big, "bold": True, "color": col, "size": 22, "space_after": 0},
                                  {"runs": small, "size": 12}], fill=fillc, size=12, margin=0.14,
         anchor=MSO_ANCHOR.MIDDLE)
brain = [("brain_full.png", "Fully sampled", "reference"), ("brain_zf.png", "Zero-filled", "26.3 dB"),
         ("brain_baseline.png", "Baseline, original", "21.5 dB"),
         ("brain_baseline_nd.png", "Baseline, retrained", "26.6 dB"),
         ("brain_marecon_nd.png", "MA-RECON, retrained", "26.5 dB")]
for i, (img, head, val) in enumerate(brain):
    xx = 0.6 + i * 1.65
    picture(s, img, xx, 4.95, 1.45, 1.45, line=BORDER)
    caption(s, xx - 0.12, 6.42, 1.7, head, val, size=11, sub_size=11,
            sub_color=ACCENT if "21.5" in val else MUTED, h=0.5)
card(s, 8.95, 4.95, 3.78, 1.95, [
    {"runs": "One brain slice (T2), equispaced R = 4", "bold": True, "size": 12.5, "color": NAVY, "space_after": 4},
    {"runs": "The original Baseline over-sharpens: its knee-sized correction is too big for the weaker brain signal. "
             "Retrained with the fixes, it does not. Single training run per model.", "size": 12},
], fill=CARD, size=12, margin=0.14)

# ================================================================ slide 17: conclusion
s = new_slide("Contributions, limitations and the main takeaway", 17, (
    "Separate clearly what came from the paper, what we implemented, and what is ours. From the paper and the signal-"
    "processing background: Fourier sampling, masks, zero-filling and the mask-aware U-Net, which we re-implemented "
    "and reproduced: close on knee, MA-RECON clearly ahead on brain. Our own contributions are signal-processing "
    "arguments: the zero-filled reference the paper omits, which shows every knee-trained model hurts brain images; "
    "the diagnosis that brain k-space is 2 to 3 times weaker and that instance normalisation makes the Baseline blind "
    "to it; and two classical fixes, gain normalisation and data consistency, after which the mask channel adds "
    "almost nothing on brain. Be honest about the limits, then end on the takeaway."),
    kick="Conclusion", tags=("paper", "impl", "ours"), active=ALL,
    objective="Summarise what was reproduced, what we contributed, the limitations, and the signal-processing "
              "takeaway.", minutes=1.25)
cols = [
    ("Reproduced (paper + Q3)", NAVY, CARD, [
        "Fourier sampling model, masks, zero-filling and the mask-aware k-space U-Net, re-implemented",
        "Fixed, Baseline and MA-RECON trained on knee; tested on knee and unseen brain",
        "Paper's trend holds: close on knee; MA-RECON +2.4 to +3.0 dB over Baseline on brain"]),
    ("Our contributions (Q4)", ACCENT, ACCENT_TINT, [
        "Zero-filled reference: on brain every original model is worse than no network",
        "Diagnosis: brain k-space RMS 2–3× lower; InstanceNorm makes Baseline blind to gain (scale test)",
        "Two SP fixes: gain normalisation from the always-sampled centre, and data consistency",
        "Retrained: both beat zero-filling on brain; MA-RECON = Baseline there (≤ 0.04 dB)"]),
    ("Limitations and future work", NAVY, CARD, [
        "One training run per model; 10 epochs on 28% of the data; image L1 instead of the paper's loss",
        "Brain set differs from the paper's; no pathology-region scores",
        "Next: 3 seeds, full-scale training, compressed-sensing baseline (wavelet / TV)"]),
]
for i, (head, col, fillc, pts) in enumerate(cols):
    xx = 0.6 + i * 4.1
    paras = [{"runs": head, "bold": True, "color": col, "size": 17, "space_after": 8}]
    paras += [{"runs": p_, "bullet": "dot", "size": 14, "space_after": 6} for p_ in pts]
    card(s, xx, 1.45, 3.93, 4.1, paras, fill=fillc, size=14, margin=0.2)
card(s, 0.6, 5.72, 12.13, 1.05, [
    {"runs": [("Takeaway.  ", {"bold": True, "color": ACCENT}),
              ("Most of MA-RECON's cross-anatomy gain is robustness to signal amplitude, not better interpolation. Two "
               "classical signal-processing steps, gain normalisation and data consistency, give a plain U-Net the "
               "same robustness.", {})]}],
    fill=WHITE, line=ACCENT, size=16, anchor=MSO_ANCHOR.MIDDLE, margin=0.25)

# ================================================================ backup 1: all Q3 settings
s = new_slide("Backup: Q3 results in all eight test settings", 18, (
    "Backup for questions. Full Q3 results: PSNR and SSIM for every model in all eight test settings, with zero-filled "
    "as reference. Bold marks the best value in each row. Knee rows: the models are within 0.2 dB. Brain rows: "
    "zero-filling is best in all four, which is the surprise on slide 12."), label="Backup", kick="Backup",
    objective="Backup: full Q3 PSNR/SSIM table.", minutes=0)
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
    table(s, 0.6 + t_i * 6.2, 1.45, 5.93, rows, [0.8, 1.15, 0.4, 0.85, 0.85, 0.9, 0.98], row_h=0.5, size=12,
          align="llccccc", bold_cells=bold, name=f"Backup {metric}")
tb(s, 0.6, 6.15, 12.1, 0.6, ["Knee test: 58 scans; brain test: 86 scans. R = 4 uses an 8% centre, R = 8 a 4% centre. "
                             "Bold = best in the row."], size=12, color=MUTED)

# ================================================================ backup 2: retrained + paired tests
s = new_slide("Backup: retrained models and per-scan paired tests", 19, (
    "Backup for questions. Left: PSNR of the retrained models in all eight settings, next to zero-filling. Right: "
    "the per-scan paired difference MA-RECON minus Baseline, before and after the fixes, with the share of scans "
    "where MA-RECON wins and a paired t-test p-value. Before the fixes MA-RECON wins on brain on 85 to 97% of scans; "
    "after, the difference is within 0.04 dB. The p-values only cover scan-to-scan variation, not training-run "
    "variation, since each model was trained once."), label="Backup", kick="Backup",
    objective="Backup: retrained PSNR table and paired per-scan tests.", minutes=0)
rows = [["Retrained PSNR", "ZF", "Baseline", "MA-RECON"]]
for anat, zf in (("brain", ZF_BRAIN), ("knee", ZF_KNEE)):
    for k, st in enumerate(SET4):
        rows.append([f"{anat.capitalize()}, {st}", f"{zf[k]:.2f}", f"{RETRAINED[anat]['Baseline'][k]:.2f}",
                     f"{RETRAINED[anat]['MA-RECON'][k]:.2f}"])
table(s, 0.6, 1.45, 5.3, rows, [2.45, 0.85, 0.95, 1.05], row_h=0.5, size=12, align="lccc", name="Backup retrained")
paired = [["MA-RECON − Baseline", "Original models", "Retrained with fixes"],
          ["Brain, eq. R4", "+2.67 ± 0.24 dB (86%)", "−0.04 ± 0.01 dB (28%)"],
          ["Brain, rnd R4", "+2.39 ± 0.20 dB (85%)", "−0.04 ± 0.01 dB (27%)"],
          ["Brain, eq. R8", "+2.41 ± 0.21 dB (86%)", "+0.03 ± 0.01 dB (71%)"],
          ["Brain, rnd R8", "+3.02 ± 0.23 dB (97%)", "+0.01 ± 0.01 dB (57%)"],
          ["Knee, eq. R4", "+0.04 ± 0.01 dB (69%)", "+0.08 ± 0.01 dB (97%)"],
          ["Knee, rnd R4", "−0.03 ± 0.03 dB (43%)", "+0.02 ± 0.01 dB (72%)"],
          ["Knee, eq. R8", "−0.08 ± 0.01 dB (12%)", "+0.14 ± 0.01 dB (97%)"],
          ["Knee, rnd R8", "+0.18 ± 0.05 dB (48%)", "+0.09 ± 0.01 dB (86%)"]]
table(s, 6.2, 1.45, 6.53, paired, [1.75, 2.39, 2.39], row_h=0.5, size=12, align="lcc", name="Backup paired")
tb(s, 6.2, 6.05, 6.53, 0.8, ["Mean ± standard error over scans; (%) = share of scans where MA-RECON wins. "
                             "Paired t-test: p ≤ 0.003 everywhere except knee rnd R4 before the fixes (p = 0.3) and "
                             "brain rnd R8 after (p = 0.05)."], size=12, color=MUTED)

# ================================================================ backup 3: notation
s = new_slide("Backup: notation used in the slides", 20, (
    "Backup for questions: one place with every symbol used in the talk."), label="Backup", kick="Backup",
    objective="Backup: notation summary.", minutes=0)
sym = [("x, x[m, n]", "image (spatial domain), pixel (m, n)"), ("k = ℱ(x), k[u, v]", "k-space (frequency domain)"),
       ("ℱ, ℱ^{−1}", "orthonormal 2-D FFT and inverse FFT"), ("M ∈ {0, 1}", "sampling mask: 1 = measured line"),
       ("⊙", "element-wise product"), ("⊛", "convolution"), ("k_{us} = M ⊙ ℱ(x) + n", "measured (undersampled) k-space"),
       ("R", "acceleration: lines in full k-space ÷ measured lines"), ("x_{zf} = ℱ^{−1}(M ⊙ k)", "zero-filled image"),
       ("k_{pred}, k̂", "network output k-space"), ("k_{dc} = M ⊙ k_{us} + (1 − M) ⊙ k_{pred}", "after data consistency"),
       ("x̂ = |ℱ^{−1}(k̂)|", "reconstructed magnitude image"), ("r = √(mean |k|^{2})", "RMS signal strength"),
       ("s = r_{ref} / r_{scan}", "brightness scale factor (our normalisation)"),
       ("PSNR = 10 log_{10}(MAX^{2} / MSE)", "peak signal-to-noise ratio of the magnitude image")]
rows = [["Symbol", "Meaning"]] + [[mt(a), b] for a, b in sym]
half = (len(rows) + 1) // 2
table(s, 0.6, 1.45, 5.95, rows[:half], [2.85, 3.1], row_h=0.6, size=13, align="ll", header_fill=HEAD_TINT,
      header_color=NAVY, name="Notation 1")
table(s, 6.78, 1.45, 5.95, [rows[0]] + rows[half:], [2.85, 3.1], row_h=0.6, size=13, align="ll",
      header_fill=HEAD_TINT, header_color=NAVY, name="Notation 2")

prs.save(OUT)
print("saved", OUT)

# ---------------------------------------------------------------- slide guide
lines = ["# MA-RECON presentation (signal-processing version): slide guide", "",
         "Deck: `MA-RECON_presentation_SP.pptx`, 17 main slides and 3 backup slides. The presenter notes below are "
         "also in PowerPoint's notes pane. Rebuild with `presentation/make_sp_figures.py` and then "
         "`presentation/build_deck_sp.py` (run from the SP folder).", "",
         "## Before presenting", "",
         "1. Read each note once and say it in your own words.",
         "2. Check whether the course asks you to declare AI help.",
         "3. Footer strip on every slide: it shows which pipeline step the slide is about (orange = our additions).",
         "4. Tags at the top right of each slide: **SP concept** (grey), **From the paper** (navy), "
         "**Our implementation** (navy outline), **Our contribution** (orange).", ""]
total = sum(m_ for _, _, _, m_, _ in GUIDE_ROWS if m_)
lines.append(f"Suggested time for slides 1–17: about {total:.0f} minutes.")
lines.append("")
for num, title, obj, mins, notes in GUIDE_ROWS:
    head = f"## Slide {num}: {title}" if num != "Backup" else f"## Backup: {title.replace('Backup: ', '')}"
    lines += [head, ""]
    if obj:
        lines += [f"**Objective.** {obj}", ""]
    if mins:
        lines += [f"**Time.** about {mins:g} min", ""]
    lines += [f"**Notes.** {notes}", ""]
with open(GUIDE, "w", encoding="utf-8") as f:
    f.write("\n".join(lines))
print("saved", GUIDE)
