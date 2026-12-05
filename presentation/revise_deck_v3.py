"""Revise the SP deck (v2 -> v3): updated pipeline slide and footer, script-backed numbers, GitHub link.

Every number this script writes into the deck is read from the outputs of the reproducibility scripts:
  analysis/out/results_tables.json    (python -m analysis.results_tables)
  analysis/out/signal_strength.json   (python -m analysis.signal_strength)
  analysis/out/verify_dc.json         (python -m analysis.verify_dc)
  presentation/fig/sp_numbers.json    (presentation/make_sp_figures.py)
  presentation/fig/figure_numbers.json (presentation/make_figures.py)

Run from the project root (needs python-pptx; qrcode only if presentation/fig/qr_github.png is missing):
    python presentation/revise_deck_v3.py IN.pptx OUT.pptx
"""
import copy
import json
import os
import sys

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

REPO = "https://github.com/Dharanidhar-17-09-2006/MRI-fast-reconstruction-using-deep-neural-networks"
NAVY, ACCENT, MUTED, TEXT = (RGBColor(0x1B, 0x2A, 0x4A), RGBColor(0xC8, 0x64, 0x0A), RGBColor(0x6B, 0x72, 0x80),
                             RGBColor(0x2D, 0x37, 0x48))
MINUS = "−"
E = 914400

RT = json.load(open(os.path.join("analysis", "out", "results_tables.json")))
SS = json.load(open(os.path.join("analysis", "out", "signal_strength.json")))
DC = json.load(open(os.path.join("analysis", "out", "verify_dc.json")))
SP = json.load(open(os.path.join("presentation", "fig", "sp_numbers.json")))
FN = json.load(open(os.path.join("presentation", "fig", "figure_numbers.json")))


def sgn(v, d=2):
    return f"{v:+.{d}f}".replace("-", MINUS)


# ------------------------------------------------------------------ helpers
def shp(slide, name):
    found = [s for s in slide.shapes if s.name == name]
    assert len(found) == 1, (name, len(found))
    return found[0]


def cell(slide, name, i, j):
    return shp(slide, name).table.cell(i, j).text_frame


def sub(tf, old, new, count=1):
    n = 0
    for p in tf.paragraphs:
        for r in p.runs:
            if old in r.text:
                r.text = r.text.replace(old, new)
                n += 1
    assert n == count, (old, n)


def clone_run(r_el, text, baseline=None, italic=None):
    n = copy.deepcopy(r_el)
    n.find(qn("a:t")).text = text
    rpr = n.find(qn("a:rPr"))
    if baseline is not None:
        if baseline:
            rpr.set("baseline", str(baseline))
        else:
            rpr.attrib.pop("baseline", None)
    if italic is not None:
        rpr.set("i", "1" if italic else "0")
    return n


def set_runs(p, runs):
    for r in p._p.findall(qn("a:r")) + p._p.findall(qn("a:br")):
        p._p.remove(r)
    end = p._p.find(qn("a:endParaRPr"))
    for r in runs:
        if end is not None:
            end.addprevious(r)
        else:
            p._p.append(r)


def runs_of(p):
    return p._p.findall(qn("a:r"))


def new_id(slide):
    return slide.shapes._next_shape_id


def add_clone(slide, el, left=None, top=None, width=None, height=None, name=None):
    el = copy.deepcopy(el)
    el.xpath("./*[1]/p:cNvPr")[0].set("id", str(new_id(slide)))
    if name:
        el.xpath("./*[1]/p:cNvPr")[0].set("name", name)
    slide.shapes._spTree.append(el)
    sh = slide.shapes[-1]
    for attr, v in (("left", left), ("top", top), ("width", width), ("height", height)):
        if v is not None:
            setattr(sh, attr, Inches(v))
    return sh


def source_line(slide, text, x=0.6, w=12.13, y=None):
    """A small muted line just above the footer naming the script behind the slide's numbers."""
    skip = ("Footer", "Slide number", "Locator", "Source")
    bottom = 0.0
    for s in slide.shapes:
        if s.name.startswith(skip):
            continue
        l, r = s.left / E, (s.left + s.width) / E
        if r > x and l < x + w:
            bottom = max(bottom, (s.top + s.height) / E)
    y = y if y is not None else max(6.78, bottom + 0.02)
    assert y + 0.2 <= 7.04, (text[:40], y)
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(0.2))
    tb.name = "Source"
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.RIGHT
    r = p.add_run()
    r.text = text
    r.font.size, r.font.name, r.font.italic = Pt(9), "Calibri", True
    r.font.color.rgb = MUTED


def replace_chart(chart, cats, series, fmt):
    cd = CategoryChartData(number_format=fmt)
    cd.categories = cats
    for name, vals in series:
        cd.add_series(name, [round(v, 2) for v in vals], number_format=fmt)
    chart.replace_data(cd)


def notes(slide, old, new, count=1):
    tf = slide.notes_slide.notes_text_frame
    n = 0
    for p in tf.paragraphs:
        for r in p.runs:
            if old in r.text:
                r.text = r.text.replace(old, new)
                n += 1
    assert n == count, (old, n)


# ------------------------------------------------------------------ footer locator: the pipeline in code order
STAGES = ["k-space", "Mask", "× s", "U-Net", "÷ s", "DC", "IFFT", "|·|", "PSNR"]
OURS = {"× s", "÷ s", "DC"}
ACTIVE = {2: {"Mask"}, 3: set(STAGES), 4: {"k-space", "IFFT"}, 5: {"k-space"}, 6: {"Mask"},
          7: {"Mask", "IFFT", "|·|"}, 8: {"Mask"}, 9: {"U-Net", "IFFT", "|·|"}, 11: {"k-space"},
          12: {"U-Net", "IFFT", "|·|"}, 13: {"U-Net", "PSNR"}, 14: {"× s"}, 15: {"× s", "÷ s"}, 16: {"DC"},
          17: {"× s", "U-Net", "÷ s", "DC", "PSNR"}, 18: set(STAGES)}


def rebuild_locator(prs):
    s3, s4 = prs.slides[2], prs.slides[3]
    tmpl = {"navy": shp(s3, "Locator: Image")._element, "accent": shp(s3, "Locator: × s")._element,
            "off": shp(s4, "Locator: Mask")._element}
    for n, slide in enumerate(prs.slides, 1):
        chips = sorted([s for s in slide.shapes if s.name.startswith("Locator: ")], key=lambda s: s.left)
        if not chips:
            continue
        x0, y, w, h = chips[0].left, chips[0].top, chips[0].width, chips[0].height
        step = chips[1].left - chips[0].left
        for c in chips:
            c._element.getparent().remove(c._element)
        for i, lab in enumerate(STAGES):
            on = lab in ACTIVE[n]
            kind = ("accent" if lab in OURS else "navy") if on else "off"
            sh = add_clone(slide, tmpl[kind], name=f"Locator: {lab}")
            sh.left, sh.top, sh.width, sh.height = x0 + i * step, y, w, h
            ts = sh._element.findall(".//" + qn("a:t"))
            ts[0].text = lab
            for t in ts[1:]:
                t.getparent().remove(t)


# ------------------------------------------------------------------ slide edits
def slide3(s):
    """k-space is the input (what the scanner gives); the image x is only the reference (v2 layout)."""
    chip = shp(s, "Rounded Rectangle 32").text_frame
    sup = runs_of(shp(s, "Rounded Rectangle 40").text_frame.paragraphs[0])[1]           # the '−1' run
    base = runs_of(chip.paragraphs[0])[0]
    set_runs(chip.paragraphs[0], [clone_run(base, "ℱ"), clone_run(sup, MINUS + "1")])
    sub(chip, "FFT", "IFFT")
    ln = shp(s, "Connector 31")._element.spPr.find(qn("a:ln"))                       # image <- k-space, dashed
    ln.remove(ln.find(qn("a:tailEnd")))
    dash = ln.makeelement(qn("a:prstDash"), {"val": "dash"})
    ln.find(qn("a:solidFill")).addnext(dash)
    dash.addnext(ln.makeelement(qn("a:headEnd"), {"type": "triangle", "w": "med", "len": "med"}))

    img_tb, ks_tb = shp(s, "TextBox 41"), shp(s, "TextBox 42")
    desc_p = img_tb.text_frame.paragraphs[1]._p                                      # 'what we want': muted style
    math_p = ks_tb.text_frame.paragraphs[1]._p                                       # 'k = ℱ(x)': math style
    k_it, eq = math_p.findall(qn("a:r"))[0], math_p.findall(qn("a:r"))[1]

    def para_like(p_el, runs):
        n = copy.deepcopy(p_el)
        for r in n.findall(qn("a:r")):
            n.remove(r)
        end = n.find(qn("a:endParaRPr"))
        for r in runs:
            end.addprevious(r) if end is not None else n.append(r)
        return n

    desc_run = desc_p.findall(qn("a:r"))[0]
    img_math = para_like(math_p, [clone_run(k_it, "x"), clone_run(eq, " = ℱ"),
                                  clone_run(eq, MINUS + "1", baseline=30000), clone_run(eq, "("),
                                  clone_run(k_it, "k"), clone_run(eq, ")")])
    img_desc = para_like(desc_p, [clone_run(desc_run, "reference (aside)")])
    ks_desc = para_like(desc_p, [clone_run(desc_run, "what the scanner gives")])
    desc_p.getparent().replace(desc_p, img_math)                                    # Image x / x = ℱ⁻¹(k) / reference
    img_math.addnext(img_desc)
    math_p.getparent().replace(math_p, ks_desc)                                     # k-space / what the scanner gives
    img_tb.height = Inches(0.85)

    pic = shp(s, "Picture 19")                                                        # the network input
    pic.line.color.rgb = NAVY
    pic.line.width = Pt(2.5)
    badge = add_clone(s, shp(s, "Tag: From the paper")._element, name="Badge: input")
    badge.left, badge.top, badge.width, badge.height = Inches(4.97), Inches(4.13), Inches(1.26), Inches(0.25)
    badge.text_frame.paragraphs[0].runs[0].text = "INPUT to network"

    card = shp(s, "Rounded Rectangle 48").text_frame
    sub(card, "   Signal processing → network", "   k-space → network")
    p = card.paragraphs[1]
    r = runs_of(p)
    normal, subs = r[0], r[1]
    supr = clone_run(normal, MINUS + "1", baseline=30000)
    set_runs(p, [clone_run(normal, "k-space is what the scanner measures; ℱ"), supr,
                 clone_run(normal, " gives the image x, our fully sampled reference. M decides which lines exist: k"),
                 clone_run(subs, "us"), clone_run(normal, " = M ⊙ k. The network receives Re(k"), clone_run(subs, "us"),
                 clone_run(normal, "), Im(k"), clone_run(subs, "us"), clone_run(normal, ") and, in MA-RECON, M.")])
    pl = SP["pipeline"]
    sub(shp(s, "TextBox 47").text_frame, "32.07 dB (zero-filled 31.00)",
        f"{pl['psnr_marecon_nd']:.2f} dB (zero-filled {pl['psnr_zf']:.2f})")
    t47 = shp(s, "TextBox 47")                       # centred under the picture it ran 0.1 in past the right margin
    t47.left, t47.width = Inches(10.53), Inches(2.2)
    t47.text_frame.paragraphs[0].alignment = PP_ALIGN.RIGHT
    notes(s, "Left to right: the image x; the Fourier transform gives k-space; the mask keeps only the measured "
             "lines, which is what the scanner gives us.",
          "Left to right: k-space is what the scanner gives us (here, fully sampled fastMRI k-space); its inverse FFT "
          "gives the image x, which we keep aside as the reference. The mask keeps only the measured lines: that is "
          "the network's input.")


def main(src, dst):
    prs = Presentation(src)
    S = {n: prs.slides[n - 1] for n in range(1, len(prs.slides) + 1)}
    q3, ret, st = RT["q3"], RT["retrained"], RT["q4_brain_stages"]
    nrm, med = SS["normalisation"], SS["knee_over_brain"]["knee_train"]

    slide3(S[3])
    rebuild_locator(prs)

    # 5: energy and Parseval (one knee slice)
    kn = SP["knee"]
    source_line(S[5], f"Panels, numbers: presentation/make_sp_figures.py ({kn['file']}, slice {kn['slice']})",
                x=7.1, w=5.63)

    # 6: masks
    sub(cell(S[6], "SP view", 4, 1), "make_mask (marecon/data.py): the authors' exact rules, checked against their "
                                     "apply_mask.",
        "make_mask (marecon/data.py): identical to the authors' apply_mask for all 48,000 masks tested "
        "(analysis/check_against_pd_recon.py).")

    # 7, 8: aliasing, masks, PSFs
    source_line(S[7], "Panels and PSNR values: presentation/make_sp_figures.py (one knee test slice; the comb mask "
                      "is a demonstration, not used in any experiment)")
    source_line(S[8], "PSFs, side lobes and zero-filled PSNR: presentation/make_sp_figures.py · network gains over "
                      "zero-filling: analysis/results_tables.py")

    # 9: model file
    sub(cell(S[9], "SP view", 1, 4),
        "The model file is the authors', unchanged. The original network has no data-consistency step; Q4 adds it "
        "(slide 15).",
        "The model file is the authors', line for line (check_against_pd_recon.py). It has no data "
        "consistency; Q4 adds it (slide 16).")
    lab = shp(S[9], "TextBox 49")                                  # "input: 3 channels · output: residual …"
    lab.left, lab.width = Inches(7.75), Inches(3.7)                # was 3.0 wide: "+ Δ" wrapped onto the bracket

    # 11: data, budget
    sub(shp(S[11], "TextBox 22").text_frame, "Same model file and the same masks as the authors' code.",
        "Same model file and the same masks as the authors' code (checked by analysis/check_against_pd_recon.py).")
    tm = RT["training_minutes"]
    sub(shp(S[11], "Paper vs ours").table.cell(5, 2).text_frame, "about 65 min per model",
        f"{min(tm.values()):.0f}–{max(tm.values()):.0f} min per model")

    # 12: loss comparison
    source_line(S[12], "Short runs, MA-RECON, 1–2 epochs, 20 validation scans: runs_smoke/*/config.json and "
                       "history.csv · table: analysis/loss_smoke_table.py")

    # 13: Q3 chart from the per-scan CSVs (not from rounded table values)
    keys = ["knee_test_random_R4", "knee_test_random_R8", "brain_offset_equispaced_R4", "brain_offset_equispaced_R8"]
    labs = ["Knee, R = 4", "Knee, R = 8", "Brain, R = 4", "Brain, R = 8"]
    cats = [f"{l}\nZF {q3[k]['zf_psnr']:.2f} dB" for l, k in zip(labs, keys)]
    ser = [(nm, [q3[k]["psnr"][run] - q3[k]["zf_psnr"] for k in keys])
           for nm, run in (("Fixed", "fixed"), ("Baseline", "baseline"), ("MA-RECON", "marecon"))]
    replace_chart(shp(S[13], "Q3 PSNR chart").chart, cats, ser, r"\+0.00;\-0.00;0.00")
    source_line(S[13], "All PSNR / SSIM values: analysis/results_tables.py, from the per-scan CSVs that "
                       "marecon.evaluate writes to runs/")

    # 14: signal strength over all scans
    sub(shp(S[14], "Title 1").text_frame, "2–3× weaker", "about 3× weaker")
    ch = shp(S[14], "Brightness ratio chart").chart
    replace_chart(ch, ["all of k-space", "central 4% of\ncolumns", "image peak"],
                  [("Knee ÷ brain", [med["rms_all"], med["rms_centre"], med["peak"]])], '0.0"×"')
    tr = ch.chart_title.text_frame.paragraphs[0].runs
    tr[0].text = (f"Knee ÷ brain signal strength (median, {SS['median']['knee_train']['scans']} knee training vs "
                  f"{SS['median']['brain']['scans']} brain scans)")
    for r in tr[1:]:
        r.text = ""
    source_line(S[14], "Ratios: analysis/signal_strength.py · scale test: marecon/scale_check.py (12 knee test "
                       "slices from 6 scans; output in analysis/out/scale_check.txt)")
    notes(S[14], "Brain k-space is 2.0 to 3.1 times weaker than knee, depending on whether we use all of k-space, "
                 "the always-measured centre, or the image peak.",
          f"Over all {SS['median']['knee_train']['scans']} knee training scans and all "
          f"{SS['median']['brain']['scans']} brain scans, brain is {min(med.values()):.1f} to {max(med.values()):.1f} "
          "times weaker than knee, depending on whether we use all of k-space, the always-measured centre, or the "
          "image peak.")
    notes(S[14], "on a signal 2 to 3 times weaker", "on a signal about 3 times weaker")
    notes(S[14], "brain k-space is about 2 to 3 times weaker", "brain k-space is about 3 times weaker")

    # 15: normalisation, as the code computes it
    c1 = shp(S[15], "Rounded Rectangle 28").text_frame
    sub(c1, ": central 4% of columns (13 of 320), always measured. Separate from the mask centre (8% at R=4, 4% at "
            "R=8).",
        ": central 4% of columns (13 of 320), always measured. One value per slice; the scan's value is their median.")
    note = shp(S[15], "Rounded Rectangle 39").text_frame
    lo, hi = nrm["brain_s_range"]
    klo, khi = nrm["knee_train_s_range"]
    sub(note, " = 4.3. Knee scans vary as well (this one: s = 0.47), so every scan is normalised.",
        f" = {nrm['brain_median_s']:.1f} (range {lo:.1f}–{hi:.0f}). Knee training scans vary too "
        f"(s = {klo:.2f}–{khi:.1f}), so every scan is normalised.")
    nm = SP["norm"]                                  # worked example: 3.56 / 0.97 = 3.67, not 3.65, so show 4 digits
    sub(shp(S[15], "TextBox 32").text_frame, "s = 3.56 / 0.97 = 3.65",
        f"s = {nm['r_ref'] * 1e4:.3f} / {nm['r_brain'] * 1e4:.3f} = {nm['s_brain']:.2f}")
    sub(cell(S[15], "SP view", 1, 1), "brain is 2–3× weaker", "brain is about 3× weaker")
    sub(cell(S[15], "SP view", 1, 3), f"from {MINUS}3.85 to +0.19 dB",
        f"from {sgn(st['baseline']['none'])} to {sgn(st['baseline']['norm'])} dB")
    source_line(S[15], "r_ref, s and their ranges: analysis/signal_strength.py and presentation/make_sp_figures.py · "
                       "code: norm_setup (marecon/data.py), reconstruct (marecon/metrics.py)")

    # 16: data consistency, with the check that was actually run
    w = DC["with_dc"]
    q = DC["q3_no_dc_change_median"]
    knee_c = [v for k, v in q.items() if k.startswith("knee")]
    brain_c = [v for k, v in q.items() if k.startswith("brain")]
    card = shp(S[16], "Rounded Rectangle 77").text_frame
    sub(card, "Checked on our data", "Checked on our data (analysis/verify_dc.py)")
    p = card.paragraphs[1]
    r0 = runs_of(p)[0]
    set_runs(p, [clone_run(r0, f"With DC, every measured value equals the scanner's to float32 round-off "
                               f"(≤ {w['max_rel_err'] * 1e7:.1f}×10"), clone_run(r0, MINUS + "7", baseline=30000),
                 clone_run(r0, f" of max |k|; {w['slices'] // 2} test slices). Without DC, as in the authors' code "
                               f"(pd_recon_models.py:178 is commented out), the original models change the measured "
                               f"lines by {100 * min(knee_c):.0f}–{100 * max(knee_c):.0f}% on knee and "
                               f"{100 * min(brain_c):.0f}–{100 * max(brain_c):.0f}% on brain.")])
    for r in p.runs:
        r.font.size = Pt(12.5)
    notes(S[16], "In the authors' code the line that enforces this is commented out, so their network can and does "
                 "alter measured lines.",
          "In the authors' code the line that enforces this is commented out in the Baseline network, and the "
          "MA-RECON network has no such line, so their networks can and do alter measured lines.")
    notes(S[16], "On our knee slice we checked that after this step all 80 measured lines equal the scanner's values "
                 "exactly.",
          f"We checked it on {w['slices'] // 2} test slices with a script: with DC every measured value equals the "
          "scanner's value up to float32 round-off; without DC the original models change the measured lines by "
          f"about {100 * min(knee_c):.0f} to {100 * max(knee_c):.0f}% on knee and {100 * min(brain_c):.0f} to "
          f"{100 * max(brain_c):.0f}% on brain.")

    # 17: Q4 chart from the per-scan CSVs
    stages = ["none", "dc", "norm", "both", "retrained"]
    cats = ["Original\n(Q3)", "+ DC\n(test time)", "+ norm\n(test time)", "+ both\n(test time)", "Retrained\nwith both"]
    replace_chart(shp(S[17], "Q4 brain chart").chart, cats,
                  [("Baseline", [st["baseline"][x] for x in stages]), ("MA-RECON", [st["marecon"][x] for x in stages])],
                  r"\+0.00;\-0.00;0.00")
    bs = FN["brain_slice"]["psnr"]
    for name, key in (("TextBox 22", "zf"), ("TextBox 24", "baseline"), ("TextBox 26", "baseline_nd"),
                      ("TextBox 28", "marecon_nd")):
        tf = shp(S[17], name).text_frame
        runs_of(tf.paragraphs[1])[0].find(qn("a:t")).text = f"{bs[key]:.1f} dB"
    chart17 = shp(S[17], "Q4 brain chart")
    chart17.height = Inches(4.68 - 1.4)
    source_line(S[17], "Chart and cards: analysis/results_tables.py, analysis/paired_stats.py · images: "
                       "presentation/make_figures.py", x=0.6, w=7.7, y=4.71)
    notes(S[17], "from 3.85 dB below zero-filling", f"from {abs(st['baseline']['none']):.2f} dB below zero-filling")

    # 18: conclusion + GitHub
    sub(shp(S[18], "Rounded Rectangle 17").text_frame, ", masks and the mask-aware",
        ", masks, zero-filling and the mask-aware")                                  # as in the v2 PDF
    sub(shp(S[18], "Rounded Rectangle 18").text_frame, "RMS 2–3× lower", "RMS about 3× lower")
    for nm in ("Rounded Rectangle 17", "Rounded Rectangle 18", "Rounded Rectangle 19"):
        shp(S[18], nm).height = Inches(5.45 - 1.45)
    tk = shp(S[18], "Rounded Rectangle 20")
    tk.left, tk.top, tk.width, tk.height = Inches(0.6), Inches(5.6), Inches(8.6), Inches(1.2)
    tf = tk.text_frame
    tf.margin_left = tf.margin_right = Inches(0.18)
    tf.margin_top = tf.margin_bottom = Inches(0.1)
    for r in tf.paragraphs[0].runs:
        r.font.size = Pt(13.5)
    gh = add_clone(S[18], shp(S[18], "Rounded Rectangle 19")._element, name="GitHub card")
    gh.left, gh.top, gh.width, gh.height = Inches(9.38), Inches(5.6), Inches(3.35), Inches(1.2)
    gtf = gh.text_frame
    for p in list(gtf.paragraphs)[1:]:
        p._p.getparent().remove(p._p)
    gtf.margin_left, gtf.margin_right = Inches(1.27), Inches(0.1)
    gtf.margin_top = gtf.margin_bottom = Inches(0.06)
    gtf.vertical_anchor = MSO_ANCHOR.MIDDLE
    head = gtf.paragraphs[0]
    runs_of(head)[0].find(qn("a:t")).text = "Code, results, scripts"
    for r in head.runs:
        r.font.size = Pt(12)
    head.space_after = Pt(2)
    p = gtf.add_paragraph()
    r = p.add_run()
    r.text = "GitHub repository ↗"
    r.font.size, r.font.bold, r.font.name = Pt(11.5), True, "Calibri"
    r.font.color.rgb = ACCENT
    r.hyperlink.address = REPO
    p.space_after = Pt(2)
    p = gtf.add_paragraph()
    for i, t in enumerate(("github.com/Dharanidhar-17-09-2006/", "MRI-fast-reconstruction-", "using-deep-neural-networks")):
        if i:
            p.add_line_break()
        r = p.add_run()
        r.text = t
        r.font.size, r.font.name = Pt(8), "Calibri"
        r.font.color.rgb = MUTED
        r.hyperlink.address = REPO
    qr_path = os.path.join("presentation", "fig", "qr_github.png")
    if not os.path.exists(qr_path):
        import qrcode
        img = qrcode.make(REPO, border=2, box_size=12,
                          error_correction=qrcode.constants.ERROR_CORRECT_M).get_image()
        img.save(qr_path)
    pic = S[18].shapes.add_picture(qr_path, Inches(9.47), Inches(5.66), Inches(1.08), Inches(1.08))
    pic.name = "GitHub QR code"
    pic.click_action.hyperlink.address = REPO
    notes(S[18], "the diagnosis that brain k-space is 2 to 3 times weaker", "the diagnosis that brain k-space is about "
                                                                             "3 times weaker")
    tfn = S[18].notes_slide.notes_text_frame
    tfn.paragraphs[-1].runs[-1].text += (" The code, the per-scan results and the scripts that regenerate every figure "
                                         f"and number in this talk are in our repository: {REPO}")

    # 19, 20: backups
    sub(shp(S[19], "TextBox 7").text_frame, "Bold = best in the row.",
        "Bold = best in the row. Values: analysis/results_tables.py.")
    sub(shp(S[20], "TextBox 7").text_frame, "and brain rnd R8 after (p = 0.05).",
        "and brain rnd R8 after (p = 0.05). Values: analysis/results_tables.py, analysis/paired_stats.py.")

    prs.save(dst)
    print("wrote", dst)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
