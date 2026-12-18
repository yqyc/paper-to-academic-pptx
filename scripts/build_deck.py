#!/usr/bin/env python3
"""Step 4: build the editable .pptx deck and the page-level evidence map.

Usage: python3 scripts/build_deck.py --work /app/work --out /app/output \
          [--plan work/slides_plan.json] [--inventory work/inventory.json]

- Uses the case's template / starting deck as the base when provided (keeps its
  master, layouts and theme); otherwise builds a clean 16:9 deck.
- One claim per slide; auto font-size ladder; speaker notes; image crops with
  captions; evidence map with verbatim-quote verification.
"""
import argparse
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (ensure_dir, find_files, norm_text, now_iso, read_json,
                    sha256_file, strip_ws, write_json)

try:
    from pptx import Presentation
    from pptx.util import Inches, Pt, Emu
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.oxml.ns import qn
    PPTX_OK = True
except Exception as exc:  # pragma: no cover
    PPTX_OK = False
    PPTX_ERR = str(exc)

try:
    from PIL import Image
    PIL_OK = True
except Exception:
    PIL_OK = False

# design tokens for the no-template deck
NAVY = RGBColor(0x11, 0x28, 0x42) if PPTX_OK else None
INK = RGBColor(0x18, 0x21, 0x30) if PPTX_OK else None
MUTED = RGBColor(0x5C, 0x68, 0x7A) if PPTX_OK else None
ACCENT = RGBColor(0xD2, 0x8A, 0x1B) if PPTX_OK else None
PAPER = RGBColor(0xF7, 0xF4, 0xEE) if PPTX_OK else None
WHITE = RGBColor(0xFF, 0xFF, 0xFF) if PPTX_OK else None
RULE = RGBColor(0xD8, 0xD3, 0xC8) if PPTX_OK else None
SOFT = RGBColor(0xC9, 0xD2, 0xDE) if PPTX_OK else None


def _inches(v):
    return Inches(v)


def _font_size_for(texts, width_in, height_in, max_pt=18, min_pt=11, gap_factor=0.45):
    """Pick largest font size that fits the estimated wrapped lines."""
    if not texts:
        return max_pt
    width_pt = max(40.0, (width_in * 72.0) * 0.92)
    for size in range(int(max_pt), int(min_pt) - 1, -1):
        total = 0.0
        for t in texts:
            w = 0.0
            for ch in str(t):
                w += size * (1.0 if ord(ch) > 0x2E80 else 0.52)
            lines = max(1, math.ceil(w / width_pt))
            total += lines * size * 1.32 + size * gap_factor
        if total / 72.0 <= height_in:
            return size
    return min_pt


def _style_run(run, size, color, bold=False, font_name=None):
    run.font.size = Pt(size)
    run.font.bold = bold
    if color is not None:
        run.font.color.rgb = color
    if font_name:
        run.font.name = font_name
        try:
            rPr = run._r.get_or_add_rPr()
            ea = rPr.find(qn("a:ea"))
            if ea is None:
                ea = rPr.makeelement(qn("a:ea"), {})
                rPr.append(ea)
            ea.set("typeface", font_name)
        except Exception:
            pass


def _add_textbox(slide, x, y, w, h, text=None, size=14, color=None, bold=False,
                 align=None, anchor=None, fill=None):
    if align is None:
        align = PP_ALIGN.LEFT if PPTX_OK else None
    if anchor is None:
        anchor = MSO_ANCHOR.TOP if PPTX_OK else None
    tb = slide.shapes.add_textbox(_inches(x), _inches(y), _inches(w), _inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = Pt(2)
    tf.margin_right = Pt(2)
    tf.margin_top = Pt(1)
    tf.margin_bottom = Pt(1)
    if text is not None:
        tf.text = text
        for p in tf.paragraphs:
            p.alignment = align
            for r in p.runs:
                _style_run(r, size, color if color is not None else INK, bold)
    if fill is not None:
        tb.fill.solid()
        tb.fill.fore_color.rgb = fill
        tb.line.fill.background()
    return tb


def _capture_ph_fmt(ph):
    """Capture direct run/paragraph formatting of a template placeholder's sample text."""
    fmt = {}
    try:
        for p in ph.text_frame.paragraphs:
            if p.runs:
                r = p.runs[0]
                if r.font.size is not None:
                    fmt["size_pt"] = r.font.size.pt
                if r.font.bold is not None:
                    fmt["bold"] = r.font.bold
                if r.font.italic is not None:
                    fmt["italic"] = r.font.italic
                if r.font.name:
                    fmt["name"] = r.font.name
                try:
                    if r.font.color is not None and r.font.color.type is not None:
                        fmt["color"] = r.font.color.rgb
                except Exception:
                    pass
                if p.alignment is not None:
                    fmt["align"] = p.alignment
                if p.level:
                    fmt["level"] = p.level
                break
    except Exception:
        pass
    return fmt


def _write_bullets(tf, bullets, size, color=None, prefix=None, space_after=None, fmt=None):
    fmt = fmt or {}
    tf.word_wrap = True
    tf.clear()
    for i, b in enumerate(bullets):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = (prefix or "") + str(b)
        p.space_after = Pt(space_after if space_after is not None else max(4, size * 0.42))
        p.line_spacing = 1.08
        if fmt.get("align") is not None and i == 0:
            p.alignment = fmt["align"]
        for r in p.runs:
            if color is not None:
                _style_run(r, size, color, bool(fmt.get("bold")))
            else:
                _style_run(r, size, fmt.get("color"), bool(fmt.get("bold")), fmt.get("name"))
                if fmt.get("italic") is not None:
                    r.font.italic = fmt.get("italic")


def _remove_slides(prs):
    lst = prs.slides._sldIdLst
    for sldId in list(lst):
        rId = sldId.get(qn("r:id"))
        if rId:
            try:
                prs.part.drop_rel(rId)
            except Exception:
                pass
        lst.remove(sldId)


def _pick_layout(prs, role):
    layouts = list(prs.slide_layouts)

    def lname(l):
        try:
            return (l.name or "").lower()
        except Exception:
            return ""

    def find(pred):
        for l in layouts:
            if pred(lname(l)):
                return l
        return None

    if role == "title":
        return find(lambda n: "title slide" in n or "标题幻灯片" in n) or layouts[0]
    if role == "section":
        return (find(lambda n: "section" in n or "章节" in n)
                or find(lambda n: "title only" in n or "仅标题" in n)
                or (layouts[0] if layouts else None))
    return (find(lambda n: "title and content" in n or "标题和内容" in n)
            or find(lambda n: "content" in n or "内容" in n)
            or find(lambda n: "title only" in n or "仅标题" in n)
            or layouts[1 if len(layouts) > 1 else 0])


def _run_placeholder(slide):
    """Return (title_ph, body_ph) from a freshly added slide (may be None)."""
    title_ph, body_ph = None, None
    for ph in slide.placeholders:
        try:
            idx = ph.placeholder_format.idx
            phtype = str(ph.placeholder_format.type)
        except Exception:
            continue
        if idx == 0 or "TITLE" in phtype and "SUB" not in phtype:
            title_ph = ph
        elif idx == 1 or "BODY" in phtype or "OBJECT" in phtype:
            if body_ph is None:
                body_ph = ph
    if title_ph is None:
        try:
            title_ph = slide.shapes.title
        except Exception:
            title_ph = None
    return title_ph, body_ph


def _remove_empty_placeholders(slide, keep=()):
    for ph in list(slide.placeholders):
        try:
            if ph in keep:
                continue
            if ph.has_text_frame and not ph.text_frame.text.strip():
                el = ph._element
                el.getparent().remove(el)
        except Exception:
            pass


def _add_notes(slide, notes):
    try:
        slide.notes_slide.notes_text_frame.text = str(notes or "")
    except Exception:
        pass


def _resolve_image(work_dir, visual):
    if not visual:
        return None
    p = visual.get("image") or visual.get("path")
    if not p:
        return None
    cands = [p] if os.path.isabs(p) else [os.path.join(work_dir, p), os.path.join(work_dir, "figures", os.path.basename(p))]
    for c in cands:
        if os.path.isfile(c):
            return c
    return None


def _add_picture_fit(slide, img_path, x, y, w, h):
    """Add picture scaled to fit inside box (x,y,w,h in inches), centered."""
    iw, ih = None, None
    if PIL_OK:
        try:
            with Image.open(img_path) as im:
                iw, ih = im.size
        except Exception:
            iw, ih = None, None
    if iw and ih:
        ratio = min(w / iw, h / ih)
        pw, ph = iw * ratio, ih * ratio
        px = x + (w - pw) / 2.0
        py = y + (h - ph) / 2.0
        return slide.shapes.add_picture(img_path, _inches(px), _inches(py), _inches(pw), _inches(ph))
    return slide.shapes.add_picture(img_path, _inches(x), _inches(y), width=_inches(w))


# ---------------------------------------------------------------------------
# custom design (when no template / starting deck is given)
# ---------------------------------------------------------------------------
def _bg(slide, color):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def _rect(slide, x, y, w, h, color, line=None):
    shp = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, _inches(x), _inches(y), _inches(w), _inches(h))
    shp.fill.solid()
    shp.fill.fore_color.rgb = color
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
    shp.shadow.inherit = False
    return shp


def _custom_slide(prs, plan, s, idx, total, short_title, lang_zh):
    """Create one slide using the built-in clean theme."""
    role = s.get("role", "content")
    title = strip_ws(s.get("title", ""))
    bullets = [strip_ws(b) for b in (s.get("bullets") or []) if strip_ws(b)]
    notes = s.get("notes", "")
    visual = s.get("visual") or None
    img = _resolve_image(prs._work_dir, visual) if visual else None
    W, H = prs.slide_width / 914400.0, prs.slide_height / 914400.0
    M = 0.62
    blank = prs.slide_layouts[len(prs.slide_layouts) - 1 if len(prs.slide_layouts) > 6 else 6]

    if role == "title":
        slide = prs.slides.add_slide(blank)
        _bg(slide, NAVY)
        _rect(slide, 0, 0, 0.16, H, ACCENT)
        _add_textbox(slide, 0.85, 0.9, W - 1.7, 0.4, "ACADEMIC BRIEFING" if not lang_zh else "学 术 汇 报",
                     12, ACCENT, True)
        tsize = 34 if len(title) <= 46 else (28 if len(title) <= 80 else 22)
        _add_textbox(slide, 0.85, 1.55, W - 1.7, 2.4, title, tsize, WHITE, True, anchor=MSO_ANCHOR.TOP)
        _rect(slide, 0.87, 4.15, 1.25, 0.05, ACCENT)
        sub = strip_ws(s.get("subtitle") or plan.get("subtitle") or "")
        if sub:
            _add_textbox(slide, 0.85, 4.42, W - 1.9, 0.9, sub, 15, SOFT, False)
        foot = strip_ws(plan.get("audience") or "")
        if foot:
            _add_textbox(slide, 0.85, H - 0.72, W - 1.7, 0.32, foot, 10.5, SOFT, False)
        _add_notes(slide, notes)
        return slide

    slide = prs.slides.add_slide(blank)
    _bg(slide, PAPER)
    # top accent rule + kicker
    _rect(slide, 0, 0, W, 0.09, NAVY)
    role_label = {"outline": "ROADMAP" if not lang_zh else "主线", "background": "BACKGROUND" if not lang_zh else "背景",
                  "method": "METHODS" if not lang_zh else "方法", "result": "RESULT" if not lang_zh else "结果",
                  "discussion": "DISCUSSION" if not lang_zh else "讨论", "conclusion": "TAKEAWAYS" if not lang_zh else "结论"}.get(
        role, (role or "").upper())
    _add_textbox(slide, M, 0.3, 6.0, 0.28, role_label, 10.5, ACCENT, True)

    has_visual = bool(img)
    if has_visual:
        text_w = (W - 2 * M) * 0.43
        img_x = M + text_w + 0.32
        img_w = W - M - img_x
    else:
        text_w = W - 2 * M
        img_x, img_w = M, 0.0

    # title
    tsize = _font_size_for([title], text_w, 0.92, max_pt=28, min_pt=17, gap_factor=0.1)
    _add_textbox(slide, M, 0.62, text_w, 0.95, title, tsize, INK, True)
    _rect(slide, M, 1.62, 0.9, 0.045, ACCENT)

    # body
    body_top = 1.82
    body_h = H - body_top - 0.62
    if bullets:
        bsize = _font_size_for(bullets, text_w, body_h, max_pt=20.5, min_pt=12.0)
        tb = slide.shapes.add_textbox(_inches(M), _inches(body_top), _inches(text_w), _inches(body_h))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = Pt(2)
        tf.margin_right = Pt(4)
        tf.margin_top = Pt(2)
        tf.margin_bottom = Pt(2)
        _write_bullets(tf, bullets, bsize, INK, prefix="•  ")

    # visual
    if has_visual:
        cap = strip_ws(visual.get("caption") or "")
        cap_h = 0.62 if cap else 0.0
        box_y, box_h = 1.72, H - 1.72 - 0.72 - cap_h
        _rect(slide, img_x - 0.06, box_y - 0.06, img_w + 0.12, box_h + 0.12, WHITE, line=RULE)
        try:
            _add_picture_fit(slide, img, img_x, box_y, img_w, box_h)
        except Exception:
            pass
        if cap:
            _add_textbox(slide, img_x, box_y + box_h + 0.08, img_w, cap_h, cap, 9.5, MUTED, False)

    # footer
    _rect(slide, M, H - 0.5, W - 2 * M, 0.008, RULE)
    _add_textbox(slide, M, H - 0.43, W - 2 * M - 1.2, 0.3, strip_ws(short_title)[:88], 9, MUTED, False)
    _add_textbox(slide, W - M - 1.0, H - 0.43, 1.0, 0.3, "%d / %d" % (idx, total), 9, MUTED, False, align=PP_ALIGN.RIGHT)
    _add_notes(slide, notes)
    return slide


# ---------------------------------------------------------------------------
# template / starting-deck path
# ---------------------------------------------------------------------------
def _fill_title_placeholder(ph, text):
    fmt = _capture_ph_fmt(ph)
    tf = ph.text_frame
    tf.word_wrap = True
    tf.clear()
    p = tf.paragraphs[0]
    p.text = text
    try:
        w_in = ph.width / 914400.0
        h_in = ph.height / 914400.0
        size = _font_size_for([text], w_in, h_in, max_pt=30, min_pt=16, gap_factor=0.08)
        if fmt.get("size_pt"):
            size = min(size, fmt["size_pt"])
        if fmt.get("align") is not None:
            p.alignment = fmt["align"]
        for r in p.runs:
            r.font.size = Pt(size)
            if fmt.get("name"):
                r.font.name = fmt["name"]
            if fmt.get("bold") is not None:
                r.font.bold = fmt["bold"]
            try:
                if fmt.get("color") is not None:
                    r.font.color.rgb = fmt["color"]
            except Exception:
                pass
    except Exception:
        pass
    return len(text)


def _template_slide(prs, plan, s, idx, total, short_title, lang_zh):
    role = s.get("role", "content")
    title = strip_ws(s.get("title", ""))
    bullets = [strip_ws(b) for b in (s.get("bullets") or []) if strip_ws(b)]
    notes = s.get("notes", "")
    visual = s.get("visual") or None
    img = _resolve_image(prs._work_dir, visual) if visual else None
    W, H = prs.slide_width / 914400.0, prs.slide_height / 914400.0
    M = 0.62
    layout = _pick_layout(prs, role)
    slide = prs.slides.add_slide(layout)
    title_ph, body_ph = _run_placeholder(slide)

    # title / subtitle
    if role == "title":
        if title_ph is not None:
            _fill_title_placeholder(title_ph, title)
        else:
            _add_textbox(slide, M, H * 0.28, W - 2 * M, 1.4, title, 30, INK, True)
        sub = strip_ws(s.get("subtitle") or plan.get("subtitle") or "")
        sub_ph = None
        for ph in slide.placeholders:
            try:
                if "SUB" in str(ph.placeholder_format.type) or ph.placeholder_format.idx == 1:
                    sub_ph = ph
            except Exception:
                continue
        if sub_ph is not None and sub:
            _fill_title_placeholder(sub_ph, sub)
        elif sub:
            _add_textbox(slide, M, H * 0.58, W - 2 * M, 0.7, sub, 15, MUTED, False)
        _remove_empty_placeholders(slide, keep=[p for p in (title_ph, sub_ph) if p is not None])
        _add_notes(slide, notes)
        return slide

    has_visual = bool(img)
    if title_ph is not None:
        _fill_title_placeholder(title_ph, title)
        # keep template title geometry
    else:
        _add_textbox(slide, M, 0.42, W - 2 * M, 0.9, title, 26, INK, True)

    # body geometry: follow template placeholder, shrink left if visual
    if body_ph is not None:
        try:
            bx = body_ph.left / 914400.0
            by = body_ph.top / 914400.0
            bw = body_ph.width / 914400.0
            bh = body_ph.height / 914400.0
        except Exception:
            bx, by, bw, bh = M, 1.75, W - 2 * M, H - 2.4
    else:
        bx, by, bw, bh = M, 1.75, W - 2 * M, H - 2.4
    if bh < 0.5 or bw < 1.0:
        # inherited placeholder geometry is not explicit; set a safe box below the title
        bx, by = max(0.35, min(M, W * 0.06)), 1.75
        bw, bh = W - 2 * bx, H - by - 0.65
        if body_ph is not None:
            try:
                body_ph.left, body_ph.top = _inches(bx), _inches(by)
                body_ph.width, body_ph.height = _inches(bw), _inches(bh)
            except Exception:
                pass
    if has_visual:
        bw = min(bw, (W - 2 * M) * 0.44)
        if body_ph is not None:
            try:
                body_ph.left, body_ph.top = _inches(bx), _inches(by)
                body_ph.width, body_ph.height = _inches(bw), _inches(bh)
            except Exception:
                pass
        img_x = bx + bw + 0.28
        img_w = W - M - img_x
    else:
        img_x, img_w = M, 0.0

    if body_ph is not None and bullets:
        tf = body_ph.text_frame
        bfmt = _capture_ph_fmt(body_ph)
        bsize = _font_size_for(bullets, bw, max(0.8, bh), max_pt=17.0, min_pt=11.5)
        if bfmt.get("size_pt"):
            bsize = min(bsize, bfmt["size_pt"])
        _write_bullets(tf, bullets, bsize, None, prefix=None, fmt=bfmt)
    elif bullets:
        bsize = _font_size_for(bullets, bw, max(0.8, bh), max_pt=17.0, min_pt=11.5)
        tb = slide.shapes.add_textbox(_inches(bx), _inches(by), _inches(bw), _inches(bh))
        _write_bullets(tb.text_frame, bullets, bsize, INK, prefix="•  ")

    if has_visual:
        cap = strip_ws(visual.get("caption") or "")
        cap_h = 0.58 if cap else 0.0
        top = min(by, 1.7) if by else 1.7
        box_h = H - top - 0.55 - cap_h
        try:
            _add_picture_fit(slide, img, img_x, top, img_w, box_h)
        except Exception:
            pass
        if cap:
            _add_textbox(slide, img_x, top + box_h + 0.06, img_w, cap_h, cap, 9.5, MUTED, False)

    _remove_empty_placeholders(slide, keep=[p for p in (title_ph, body_ph) if p is not None])
    _add_notes(slide, notes)
    return slide


def _trim_slides(prs, keep):
    lst = prs.slides._sldIdLst
    for sldId in list(lst)[keep:]:
        rId = sldId.get(qn("r:id"))
        if rId:
            try:
                prs.part.drop_rel(rId)
            except Exception:
                pass
        lst.remove(sldId)


def _find_title_body_ph(slide):
    title_ph, body_ph = None, None
    for ph in slide.placeholders:
        try:
            idx = ph.placeholder_format.idx
            phtype = str(ph.placeholder_format.type)
        except Exception:
            continue
        if idx == 0 or ("TITLE" in phtype and "SUB" not in phtype):
            title_ph = ph
        elif idx == 1 or "BODY" in phtype or "OBJECT" in phtype or "CONTENT" in phtype:
            if body_ph is None or (ph.width * ph.height) > (body_ph.width * body_ph.height):
                body_ph = ph
    if title_ph is None:
        try:
            title_ph = slide.shapes.title
        except Exception:
            title_ph = None
    return title_ph, body_ph


def _shape_area(sh):
    try:
        return (sh.width / 914400.0) * (sh.height / 914400.0)
    except Exception:
        return 0.0


def _shape_top(sh):
    try:
        return sh.top / 914400.0
    except Exception:
        return 0.0


def _shape_h(sh):
    try:
        return sh.height / 914400.0
    except Exception:
        return 1.0


def _max_run_pt(sh):
    mx = 0.0
    try:
        for p in sh.text_frame.paragraphs:
            for r in p.runs:
                if r.font.size is not None:
                    mx = max(mx, r.font.size.pt)
    except Exception:
        pass
    return mx


def _replace_short_text(sh, text):
    """Replace a short label/kicker keeping its captured first-run formatting."""
    fmt = _capture_ph_fmt(sh)
    tf = sh.text_frame
    tf.clear()
    p = tf.paragraphs[0]
    p.text = text
    if fmt.get("align") is not None:
        p.alignment = fmt["align"]
    for r in p.runs:
        r.font.size = Pt(fmt.get("size_pt") or 10.5)
        if fmt.get("name"):
            r.font.name = fmt["name"]
        if fmt.get("bold") is not None:
            r.font.bold = fmt["bold"]
        try:
            if fmt.get("color") is not None:
                r.font.color.rgb = fmt["color"]
        except Exception:
            pass


def _edit_existing_slide(prs, plan, s, idx, total, short_title, lang_zh, slide):
    """Adapt a slide from the starting deck in place: keep its master/design/shapes,
    replace title/body text (placeholder or free text shape), swap in the plan's visual."""
    role = s.get("role", "content")
    title = strip_ws(s.get("title", ""))
    bullets = [strip_ws(b) for b in (s.get("bullets") or []) if strip_ws(b)]
    sub_text = strip_ws(s.get("subtitle") or plan.get("subtitle") or "")
    notes = s.get("notes", "")
    visual = s.get("visual") or None
    img = _resolve_image(prs._work_dir, visual) if visual else None
    W, H = prs.slide_width / 914400.0, prs.slide_height / 914400.0
    M = 0.62
    title_ph, body_ph = _find_title_body_ph(slide)

    # --- locate free text shapes when the slide has no text-bearing placeholders ---
    txt_shapes = [sh for sh in slide.shapes if sh.has_text_frame and strip_ws(sh.text_frame.text)]
    free_txt = [sh for sh in txt_shapes if not sh.is_placeholder]
    ph_with_text = [sh for sh in txt_shapes if sh.is_placeholder]
    if free_txt and not ph_with_text:
        # sample slide built from text boxes (empty layout placeholders are ghosts, not content)
        title_ph = body_ph = None
        txt_shapes = free_txt
    elif free_txt:
        # caption/footer text boxes only; placeholders carry the real sample title/body
        txt_shapes = free_txt
        if title_ph is not None and not strip_ws(title_ph.text_frame.text):
            if any(_shape_top(sh) < 0.42 * H and _shape_area(sh) >= 0.05 * W * H for sh in free_txt):
                title_ph = None
        if body_ph is not None and not strip_ws(body_ph.text_frame.text):
            if any(_shape_area(sh) >= 0.08 * W * H and len(strip_ws(sh.text_frame.text)) >= 30 for sh in free_txt):
                body_ph = None

    def _is_kicker(sh):
        t = strip_ws(sh.text_frame.text)
        return _shape_top(sh) < 0.3 * H and _shape_h(sh) < 0.55 and len(t) <= 40 and _max_run_pt(sh) <= 14

    def _is_marginal(sh):
        t = strip_ws(sh.text_frame.text)
        return (_shape_h(sh) < 0.75 and (_shape_top(sh) > 0.9 * H or _is_kicker(sh))) or t.isdigit()

    title_txt = body_txt = None
    if title_ph is None:
        cands = []
        for sh in txt_shapes:
            if _shape_top(sh) < 0.42 * H and _shape_h(sh) < 0.4 * H and not _is_kicker(sh):
                cands.append((_max_run_pt(sh), _shape_area(sh), sh))
        if cands:
            cands.sort(key=lambda t: (t[0], t[1]), reverse=True)
            title_txt = cands[0][2]
    if body_ph is None:
        cands = []
        for sh in txt_shapes:
            if sh is title_txt or _is_marginal(sh):
                continue
            cands.append((_shape_area(sh), len(sh.text_frame.text), sh))
        if cands:
            cands.sort(key=lambda t: (t[0], t[1]), reverse=True)
            body_txt = cands[0][2]

    title_shp = title_ph if title_ph is not None else title_txt
    body_shp = body_ph if body_ph is not None else body_txt

    if title_shp is not None:
        _fill_title_placeholder(title_shp, title)
    else:
        _add_textbox(slide, M, 0.42, W - 2 * M, 0.9, title, 26, INK, True)

    # non-placeholder mode: drop stale sample text (old bullets/summary/caption), refresh kicker
    if title_ph is None:
        for sh in txt_shapes:
            if sh is title_txt or sh is body_txt:
                continue
            if _is_marginal(sh):
                if _is_kicker(sh) and role != "title":
                    label = {"outline": "ROADMAP" if not lang_zh else "主线",
                             "background": "BACKGROUND" if not lang_zh else "背景",
                             "method": "METHODS" if not lang_zh else "方法",
                             "result": "RESULT" if not lang_zh else "结果",
                             "discussion": "DISCUSSION" if not lang_zh else "讨论",
                             "conclusion": "TAKEAWAYS" if not lang_zh else "结论"}.get(
                        role, (role or "").upper())
                    try:
                        _replace_short_text(sh, label)
                    except Exception:
                        pass
                continue
            try:
                el = sh._element
                el.getparent().remove(el)
            except Exception:
                continue

    # placeholder mode: still drop a stale sample caption text box from the old slide
    if title_ph is not None:
        for sh in list(slide.shapes):
            try:
                if not sh.has_text_frame or sh is title_ph or sh is body_ph:
                    continue
                t = strip_ws(sh.text_frame.text)
                if re.match(r"^(?:figure|fig\.?|table|图|表)\s*\d", t, re.I) and _shape_top(sh) > 0.45 * H:
                    el = sh._element
                    el.getparent().remove(el)
            except Exception:
                continue

    # --- visual slots: remember picture-placeholder / sample-picture geometry, drop stale content picture ---
    box = None
    pic_box = None
    for ph in list(slide.placeholders):
        try:
            if "PICTURE" in str(ph.placeholder_format.type):
                box = (ph.left / 914400.0, ph.top / 914400.0, ph.width / 914400.0, ph.height / 914400.0)
                el = ph._element
                el.getparent().remove(el)
                break
        except Exception:
            continue
    for sh in list(slide.shapes):
        try:
            if int(sh.shape_type) != 13:  # MSO_SHAPE_TYPE.PICTURE
                continue
            w_in = sh.width / 914400.0
            h_in = sh.height / 914400.0
            if w_in * h_in < 0.10 * W * H:
                continue  # small logo/icon: keep it
            if pic_box is None or w_in * h_in > pic_box[2] * pic_box[3]:
                pic_box = (sh.left / 914400.0, sh.top / 914400.0, w_in, h_in)
            el = sh._element
            el.getparent().remove(el)
        except Exception:
            continue

    has_visual = bool(img)
    text_w = W - 2 * M
    if body_shp is not None:
        try:
            ow = body_shp.width / 914400.0
            if has_visual:
                bw = min(ow, (W - 2 * M) * 0.43)
                body_shp.width = _inches(bw)
                text_w = bw
            elif pic_box is not None:
                # the sample visual is gone; reclaim its column for text
                bx0 = body_shp.left / 914400.0
                bw = max(ow, W - bx0 - M)
                body_shp.width = _inches(bw)
                text_w = bw
            else:
                text_w = ow
        except Exception:
            pass

    if body_shp is not None:
        if role == "title":
            if sub_text:
                try:
                    _fill_title_placeholder(body_shp, sub_text)
                except Exception:
                    pass
            else:
                try:
                    body_shp.text_frame.clear()
                except Exception:
                    pass
        elif bullets:
            try:
                bx = body_shp.left / 914400.0
                by = body_shp.top / 914400.0
                bw = body_shp.width / 914400.0
                bh = body_shp.height / 914400.0
            except Exception:
                bx, by, bw, bh = M, 1.75, text_w, H - 2.4
            bfmt = _capture_ph_fmt(body_shp)
            bsize = _font_size_for(bullets, max(1.0, bw), max(0.8, bh), max_pt=17.0, min_pt=11.5)
            if bfmt.get("size_pt"):
                bsize = min(bsize, bfmt["size_pt"])
            _write_bullets(body_shp.text_frame, bullets, bsize, None, prefix=None, fmt=bfmt)
        else:
            try:
                body_shp.text_frame.clear()
            except Exception:
                pass
    elif bullets:
        bsize = _font_size_for(bullets, text_w, max(0.8, H - 2.4), max_pt=17.0, min_pt=11.5)
        tb = slide.shapes.add_textbox(_inches(M), _inches(1.75), _inches(text_w), _inches(H - 2.4))
        _write_bullets(tb.text_frame, bullets, bsize, INK, prefix="•  ")

    if has_visual:
        if box is None and pic_box is not None:
            box = pic_box
        cap = strip_ws((visual or {}).get("caption") or "")
        cap_h = 0.58 if cap else 0.0
        if box is None:
            img_x = M + text_w + 0.28 if text_w < (W - 2 * M) else W * 0.55
            box = (img_x, 1.7, W - M - img_x, H - 1.7 - 0.55 - cap_h)
        ix, iy, iw, ih = box
        try:
            _add_picture_fit(slide, img, ix, iy, iw, max(0.5, ih - cap_h))
        except Exception:
            pass
        if cap:
            _add_textbox(slide, ix, iy + max(0.5, ih - cap_h) + 0.06, iw, cap_h, cap, 9.5, MUTED, False)

    keep = [p for p in (title_ph, body_ph) if p is not None]
    _remove_empty_placeholders(slide, keep=keep)
    _add_notes(slide, notes)
    return slide


# ---------------------------------------------------------------------------
# evidence map
# ---------------------------------------------------------------------------
def _as_page(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, str) and v.strip().isdigit():
        return int(v.strip())
    return None


UNIT_RE = re.compile(
    r"(?P<num>\d+(?:[.,]\d+)*)\s*(?P<unit>%|‰|MPa|kPa|BLEU|days?|hours?|minutes?|seconds?|GPUs?|"
    r"replicates?|layers?|heads?|million|billion|thousand|µmol|μmol|mmol|nm|mm|cm|km|kg|mg|ms|Hz|kHz|MHz|"
    r"°C|℃|TFLOPS|FLOPs|p\s*[<=>]\s*\d+(?:\.\d+)?)", re.I)
NUM_RE = re.compile(r"\d+(?:[.,]\d+)*(?:\s*%)?")


def _flat_norm(s):
    return re.sub(r"\s+", "", norm_text(s))


def audit_numbers(slide, hay_norm, hay_flat):
    """Verify that numeric tokens (and number+unit pairs) on a slide occur in the paper/captions."""
    texts = [slide.get("title", "")] + [str(b) for b in (slide.get("bullets") or [])]
    num_checked, num_ok, unanchored = 0, 0, []
    seen = set()
    for t in texts:
        for m in NUM_RE.finditer(str(t)):
            tok = strip_ws(m.group(0)).replace(" ", "")
            if len(tok) > 24 or tok in seen:
                continue
            seen.add(tok)
            num_checked += 1
            n = norm_text(tok).replace(" ", "")
            if n and (n in hay_norm or _flat_norm(n) in hay_flat):
                num_ok += 1
            else:
                unanchored.append({"token": tok, "context": strip_ws(t)[:70]})
    units_checked, units_ok, units_bad = 0, 0, []
    seen_u = set()
    for t in texts:
        for m in UNIT_RE.finditer(str(t)):
            pair = strip_ws(m.group(0))
            if pair in seen_u:
                continue
            seen_u.add(pair)
            units_checked += 1
            npair = norm_text(pair)
            cond = (npair in hay_norm) or (_flat_norm(npair) in hay_flat) or \
                   (norm_text(m.group("num")) in hay_norm and norm_text(m.group("unit")) in hay_norm)
            if cond:
                units_ok += 1
            else:
                units_bad.append({"pair": pair, "context": strip_ws(t)[:70]})
    return {"checked": num_checked, "verified": num_ok, "unanchored": unanchored[:6],
            "units_checked": units_checked, "units_verified": units_ok, "units_unanchored": units_bad[:6]}


_STOP = {"that", "this", "with", "from", "have", "been", "were", "which", "their", "there", "these",
         "those", "using", "used", "into", "than", "then", "they", "also", "more", "most", "such",
         "when", "where", "while", "over", "under", "between", "through", "both", "each", "only"}


def _support_type(slide_title, src):
    if src.get("type") in ("figure", "table"):
        return "direct"
    tw = set(w for w in re.findall(r"[a-z0-9%.]{3,}", norm_text(slide_title)) if w not in _STOP)
    qw = set(w for w in re.findall(r"[a-z0-9%]{3,}", norm_text(src.get("quote", ""))) if w not in _STOP)
    ov = len(tw & qw)
    if ov >= 3:
        return "direct"
    if ov >= 1:
        return "supporting"
    return "context"


def build_evidence_map(plan, paper, case_id=None):
    paper_norm = norm_text(paper.get("text", ""))
    cap_norm = norm_text(" ".join(c.get("text", "") for c in paper.get("captions", [])))
    hay = paper_norm + " " + cap_norm
    hay_flat = _flat_norm(hay)
    page_norm = []
    for pt in (paper.get("page_texts") or []):
        page_norm.append(norm_text(pt.get("text", "")))
    if cap_norm:
        # captions are part of their own pages in normal PDFs; keep a fallback haystack
        pass
    rows, bad = [], []
    totals = {"num_checked": 0, "num_ok": 0, "unit_checked": 0, "unit_ok": 0}
    support_counts = {"direct": 0, "supporting": 0, "context": 0}
    for i, s in enumerate(plan.get("slides", []), 1):
        srcs = []
        for e in s.get("evidence") or []:
            q = strip_ws(e.get("quote", ""))
            nq = norm_text(q)
            found_any = bool(nq) and nq in hay
            page = _as_page(e.get("page"))
            page_ok = page is not None and 1 <= page <= int(paper.get("pages", 0) or 0)
            on_page = False
            if found_any and page_ok and page_norm and page - 1 < len(page_norm):
                on_page = nq in page_norm[page - 1]
                if not on_page:
                    # caption text is guaranteed in the paper haystack; accept if on that page via captions
                    for c in paper.get("captions", []):
                        if c.get("page") == page and nq in norm_text(c.get("text", "")):
                            on_page = True
                            break
            elif found_any and page_ok and not page_norm:
                on_page = True
            verified = bool(found_any and page_ok and on_page)
            rec = {"type": e.get("type", "quote"), "ref": e.get("ref"), "locator": e.get("locator"),
                   "page": page, "quote": q, "quote_found": found_any, "page_in_range": page_ok,
                   "quote_on_page": on_page,
                   "support_type": _support_type(s.get("title", ""), e)}
            support_counts[rec["support_type"]] = support_counts.get(rec["support_type"], 0) + 1
            srcs.append(rec)
            if not verified:
                bad.append({"slide": i, "type": rec["type"], "page": page, "quote": q[:80],
                            "quote_found": found_any, "page_in_range": page_ok, "quote_on_page": on_page})
        v = s.get("visual") or {}
        num_info = audit_numbers(s, hay, hay_flat)
        totals["num_checked"] += num_info["checked"]
        totals["num_ok"] += num_info["verified"]
        totals["unit_checked"] += num_info["units_checked"]
        totals["unit_ok"] += num_info["units_verified"]
        rows.append({
            "slide_index": i, "slide_id": s.get("id") or "S%d" % i,
            "title": s.get("title", ""), "role": s.get("role", ""),
            "claim": s.get("title", ""),
            "numbers": {"checked": num_info["checked"], "verified": num_info["verified"],
                        "unanchored": num_info["unanchored"],
                        "units_checked": num_info["units_checked"],
                        "units_verified": num_info["units_verified"],
                        "units_unanchored": num_info["units_unanchored"]},
            "visual": ({"type": v.get("type"), "ref": v.get("ref"), "page": v.get("page"),
                        "image": v.get("image")} if v else None),
            "sources": srcs,
        })
    return {
        "schema": "paper2deck.evidence.v1", "generated_at": now_iso(), "case_id": case_id,
        "paper": {"file": os.path.basename(paper.get("source_pdf", "")), "sha256": paper.get("sha256"),
                  "pages": paper.get("pages"), "title": paper.get("title")},
        "slides": rows,
        "summary": {"slides": len(rows), "quotes_total": sum(len(r["sources"]) for r in rows),
                    "quotes_verified": sum(1 for r in rows for x in r["sources"] if x["quote_found"] and x["page_in_range"] and x.get("quote_on_page")),
                    "quotes_unverified": len(bad),
                    "support_types": support_counts,
                    "numbers_checked": totals["num_checked"], "numbers_verified": totals["num_ok"],
                    "units_checked": totals["unit_checked"], "units_verified": totals["unit_ok"]},
        "unverified": bad,
    }


def evidence_markdown(ev):
    lines = ["# Page-level evidence map", "",
             "- paper: %s (%s pages, sha256 %s)" % (ev["paper"].get("file"), ev["paper"].get("pages"),
                                                    (ev["paper"].get("sha256") or "")[:16]),
             "- quotes verified: %d / %d" % (ev["summary"]["quotes_verified"], ev["summary"]["quotes_total"]),
             "- numbers traced to paper: %d / %d; number+unit pairs traced: %d / %d" % (
                 ev["summary"].get("numbers_verified", 0), ev["summary"].get("numbers_checked", 0),
                 ev["summary"].get("units_verified", 0), ev["summary"].get("units_checked", 0)),
             "- support types: %s" % (ev["summary"].get("support_types") or {}), ""]
    for r in ev["slides"]:
        lines.append("## Slide %d · %s" % (r["slide_index"], r["title"]))
        if r.get("visual"):
            v = r["visual"]
            lines.append("- visual: %s (%s), p.%s" % (v.get("ref") or v.get("type"), v.get("type"), v.get("page")))
        if not r["sources"]:
            lines.append("- sources: (none)")
        for src in r["sources"]:
            lines.append("- [%s%s p.%s] %s — \"%s\" %s" % (
                src["type"], (" " + src["ref"]) if src.get("ref") else "", src.get("page"),
                src.get("locator") or "", (src.get("quote") or "")[:240],
                "✓" if src["quote_found"] and src["page_in_range"] and src.get("quote_on_page") else "✗ UNVERIFIED"))
        lines.append("")
    return "\n".join(lines)


def build(work_dir, out_dir, plan_path=None, template_path=None, starting_deck=None, case_id=None):
    if not PPTX_OK:
        raise RuntimeError("python-pptx not available: %s" % PPTX_ERR)
    ensure_dir(out_dir)
    plan = read_json(plan_path or os.path.join(work_dir, "slides_plan.json"))
    if not plan:
        raise RuntimeError("plan not found: %s" % (plan_path or "work/slides_plan.json"))
    paper = read_json(os.path.join(work_dir, "paper.json"), default={}) or {}
    slides_data = plan.get("slides") or []

    # prefer the starting deck when present (it already carries the template master), else the template
    if starting_deck and os.path.isfile(starting_deck):
        base = starting_deck
    elif template_path and os.path.isfile(template_path):
        base = template_path
    else:
        base = None
    base_error = None
    prs = None
    existing_slides = []
    if base:
        try:
            if base == starting_deck:
                prs = Presentation(base)
                base_slides = len(prs.slides)
                keep = min(len(slides_data), base_slides)
                _trim_slides(prs, keep)
                existing_slides = list(prs.slides)[:keep]
                mode = "starting_deck"
            else:
                prs = Presentation(base)
                base_slides = len(prs.slides)
                _remove_slides(prs)
                mode = "template"
        except Exception as exc:
            base_error = "%s: %s" % (os.path.basename(base), exc)
            base = None
            prs = None
            existing_slides = []
    if prs is None:
        prs = Presentation()
        prs.slide_width = Inches(13.333)
        prs.slide_height = Inches(7.5)
        base_slides = 0
        mode = "builtin"
    prs._work_dir = work_dir

    lang_zh = (plan.get("language") or "zh").lower().startswith("zh")
    short_title = plan.get("title") or paper.get("title") or ""
    total = len(slides_data)
    filled = 0
    for i, s in enumerate(slides_data, 1):
        try:
            if mode == "builtin":
                _custom_slide(prs, plan, s, i, total, short_title, lang_zh)
            elif mode == "starting_deck" and i <= len(existing_slides):
                _edit_existing_slide(prs, plan, s, i, total, short_title, lang_zh, existing_slides[i - 1])
            else:
                _template_slide(prs, plan, s, i, total, short_title, lang_zh)
            filled += 1
        except Exception as exc:
            sys.stderr.write("WARN slide %d failed: %s\n" % (i, exc))

    out_name = plan.get("output_name") or "deck.pptx"
    deck_path = os.path.join(out_dir, out_name)
    prs.save(deck_path)

    ev = build_evidence_map(plan, paper, case_id)
    ev_path = os.path.join(out_dir, "evidence_map.json")
    write_json(ev_path, ev)
    with open(os.path.join(out_dir, "evidence_map.md"), "w", encoding="utf-8") as fh:
        fh.write(evidence_markdown(ev))

    log = {"built_at": now_iso(), "mode": mode, "base": base, "base_error": base_error,
           "base_slides_removed": (base_slides - len(existing_slides)) if mode == "starting_deck" else base_slides,
           "deck": deck_path, "deck_bytes": os.path.getsize(deck_path) if os.path.isfile(deck_path) else 0,
           "slides_planned": total, "slides_rendered": filled,
           "slide_size_in": [prs.slide_width / 914400.0, prs.slide_height / 914400.0],
           "images_used": sum(1 for s in slides_data if _resolve_image(work_dir, s.get("visual") or {})),
           "quotes_unverified": ev["summary"]["quotes_unverified"], "plan_draft": bool(plan.get("draft"))}
    write_json(os.path.join(work_dir, "build_log.json"), log)
    return {"deck": deck_path, "evidence_json": ev_path, "log": log, "evidence": ev}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default=os.environ.get("PPT_SKILL_WORK", "/app/work"))
    ap.add_argument("--out", default=os.environ.get("PPT_SKILL_OUT", "/app/output"))
    ap.add_argument("--plan", default=None)
    ap.add_argument("--inventory", default=None)
    args = ap.parse_args()
    inv = read_json(args.inventory or os.path.join(args.work, "inventory.json"), default={}) or {}
    case = inv.get("case") or {}
    case_id = case.get("case_id") or case.get("id") or case.get("task_id") or case.get("challenge_id")
    res = build(args.work, args.out, args.plan, inv.get("template"), inv.get("starting_deck"), case_id)
    print("BUILT: %s | slides=%d/%d | mode=%s | images=%d | unverified_quotes=%d" % (
        res["deck"], res["log"]["slides_rendered"], res["log"]["slides_planned"], res["log"]["mode"],
        res["log"]["images_used"], res["log"]["quotes_unverified"]))


if __name__ == "__main__":
    main()
