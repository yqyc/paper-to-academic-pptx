#!/usr/bin/env python3
"""Step 2: extract text, sections, figure/table captions and figure crops.

Usage: python3 scripts/extract_paper.py --input /input --work /app/work
Reads work/inventory.json (run inventory.py first), writes work/paper.json,
work/paper_brief.md, work/figures/*.png. Uses PyMuPDF when available, else
poppler CLI tools (pdftotext / pdftoppm).
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (PaperInputError, ensure_dir, norm_text, now_iso, read_json, run_cmd,
                    sha256_file, strip_ws, write_json, find_files)

try:
    import pymupdf as fitz  # type: ignore
except Exception:  # pragma: no cover
    try:
        import fitz  # type: ignore
    except Exception:
        fitz = None

CAP_RE = re.compile(r"^\s*(Fig(?:ure)?\.?|Table|图|表)\s*([0-9]+[A-Za-z]?|[IVX]+)\s*[.:：|]?\s+(.{3,})", re.I)
KNOWN_HEADINGS = re.compile(
    r"^(abstract|introduction|background|related work|methods?|methodology|materials and methods|"
    r"experimental(?: section)?|experiments?|results?(?: and analysis)?|discussion|conclusions?|"
    r"limitations|future work|references|acknowledg(?:e)?ments?|funding|appendix|"
    r"摘要|引言|前言|方法|结果|讨论|结论|参考文献)\s*[:：]?\s*$", re.I)
NUM_HEADING = re.compile(r"^(\d+(?:\.\d+)*)[.)]?\s+([A-Z\u4e00-\u9fff].{1,70})$")
NOISE_LINE = re.compile(
    r"(provided proper attribution|hereby grants permission|reproduce the tables and figures|"
    r"solely for use|creative commons|all rights reserved|copyright \u00a9|^©)", re.I)


def _norm_kind(tok):
    t = tok.lower()
    if t.startswith("fig"):
        return "figure"
    if t in ("table",):
        return "table"
    return "figure" if t == "图" else "table"


def _clean_line(s):
    return strip_ws(s).replace("\u00a0", " ")


def _read_fitz(pdf, work_dir):
    doc = fitz.open(pdf)
    if getattr(doc, "needs_pass", False) or getattr(doc, "is_encrypted", False) and getattr(doc, "needs_pass", False):
        try:
            doc.close()
        except Exception:
            pass
        raise PaperInputError("paper PDF is password-protected/encrypted (cannot read text); "
                              "decrypt it first (e.g. qpdf --decrypt in.pdf out.pdf or open with the password) and rerun")
    pages, lines, drawings_by_page, rules_by_page = [], [], {}, {}
    title_meta = (doc.metadata or {}).get("title") or ""
    for i, page in enumerate(doc):
        pno = i + 1
        d = page.get_text("dict")
        plines = []
        for b in d.get("blocks", []):
            if b.get("type") != 0:
                continue
            for ln in b.get("lines", []):
                spans = ln.get("spans", [])
                txt = "".join(sp.get("text", "") for sp in spans).strip()
                if not txt:
                    continue
                size = max((sp.get("size", 0) for sp in spans), default=0)
                plines.append({"text": _clean_line(txt), "size": round(size, 1),
                               "bbox": [round(v, 1) for v in ln.get("bbox", [0, 0, 0, 0])]})
        pages.append({"page": pno, "width": round(page.rect.width, 1),
                      "height": round(page.rect.height, 1),
                      "text": "\n".join(x["text"] for x in plines)})
        lines.extend([dict(x, page=pno) for x in plines])
        # collect graphics rects for figure crops, and thin rules for table crops
        rects, rules = [], []
        for im in page.get_images(full=True):
            try:
                for r in page.get_image_rects(im[0]):
                    rects.append((r.x0, r.y0, r.x1, r.y1))
            except Exception:
                pass
        try:
            for dr in page.get_drawings():
                r = dr.get("rect")
                if not r:
                    continue
                if r.width > 3 and r.height > 3:
                    rects.append((r.x0, r.y0, r.x1, r.y1))
                elif r.width >= 12 and r.height <= 2.5:
                    rules.append((r.x0, r.y0, r.x1, r.y1))  # horizontal rule
                elif r.height >= 12 and r.width <= 2.5:
                    rules.append((r.x0, r.y0, r.x1, r.y1))  # vertical rule
        except Exception:
            pass
        drawings_by_page[pno] = rects
        rules_by_page[pno] = rules

    # body text size = most common rounded size
    freq = {}
    for ln in lines:
        if ln["size"] > 0:
            freq[ln["size"]] = freq.get(ln["size"], 0) + 1
    body = max(freq, key=freq.get) if freq else 10
    return pages, lines, body, drawings_by_page, rules_by_page, title_meta, doc


def _read_poppler(pdf, work_dir):
    rc, out, err = run_cmd(["pdftotext", "-layout", "-enc", "UTF-8", pdf, "-"], timeout=120)
    if rc != 0 or not out.strip():
        raise RuntimeError("pdftotext failed: %s" % (err or out)[:200])
    raw_pages = out.split("\f")
    if raw_pages and not raw_pages[-1].strip():
        raw_pages = raw_pages[:-1]
    pages, lines = [], []
    for i, ptxt in enumerate(raw_pages):
        pno = i + 1
        pl = []
        for ln in ptxt.splitlines():
            t = _clean_line(ln)
            if t:
                pl.append({"text": t, "size": 10.0, "bbox": None})
        pages.append({"page": pno, "width": 612.0, "height": 792.0, "text": "\n".join(x["text"] for x in pl)})
        lines.extend([dict(x, page=pno) for x in pl])
    return pages, lines, 10.0, {}, {}, "", None  # same 7-tuple shape as _read_fitz


def _is_heading(ln, body):
    t = ln["text"].strip()
    if not t or len(t) > 90 or len(t) < 3:
        return False
    if CAP_RE.match(t) or NOISE_LINE.search(t):
        return False
    if KNOWN_HEADINGS.match(t):
        return True
    low = t.lower()
    if low.startswith(("arxiv", "doi", "http", "www.", "preprint", "copyright", "©")):
        return False
    if any(ch.isalpha() for ch in t):
        first_alpha = next(ch for ch in t if ch.isalpha())
        if first_alpha.islower():
            return False
    digits = sum(1 for ch in t if ch.isdigit())
    if digits > len(t) * 0.45:
        return False
    if t.endswith((",", ";", "，", "；")):
        return False
    if len(t.split()) > 12:
        return False
    if re.match(r"^\d+(\.\d+)*[.)]?\s+", t) and not t.endswith((".", "。", ",", "，")):
        return True
    sz = ln.get("size") or 0
    if sz and body and sz >= body * 1.12 and not t.endswith((".", "。", ";", ",")):
        return True
    return False


def _build_sections(pages, lines, body, title=None):
    # index of heading lines
    hits = []
    tnorm = norm_text(title or "")
    first_seen = 0
    for idx, ln in enumerate(lines):
        if _is_heading(ln, body):
            # ignore the paper title block at the very top of page 1
            t = strip_ws(ln.get("text", ""))
            if ln.get("page") == 1 and first_seen < 4 and tnorm and len(t) >= 5 and norm_text(t) in tnorm:
                first_seen += 1
                continue
            if ln.get("page") == 1 and first_seen < 4 and (ln.get("size") or 0) >= max(body * 1.45, 1):
                first_seen += 1
                continue
            hits.append(idx)
        if ln.get("page") == 1 and first_seen < 4:
            first_seen += 1
    sections = []
    if not hits:
        full = "\n".join(p["text"] for p in pages)
        return [{"heading": "Body", "page": 1, "level": 1, "text": full[:12000], "chars": len(full)}]
    first_page = lines[0]["page"] if lines else 1
    if hits[0] > 0:
        pre = "\n".join(x["text"] for x in lines[:hits[0]])
        if len(pre) > 60:
            sections.append({"heading": "Front matter", "page": first_page, "level": 1,
                             "text": pre, "chars": len(pre)})
    for n, idx in enumerate(hits):
        end = hits[n + 1] if n + 1 < len(hits) else len(lines)
        head = re.sub(r"^\d+(\.\d+)*[.)]?\s+", "", lines[idx]["text"]).strip(" :：")
        body_txt = "\n".join(x["text"] for x in lines[idx + 1:end])
        if len(body_txt.strip()) < 60:
            continue
        sections.append({"heading": head, "page": lines[idx]["page"], "level": 1,
                         "text": body_txt, "chars": len(body_txt)})
    return sections


def _caption_scale_group(cleaned):
    groups = []
    for t in cleaned:
        m = CAP_RE.match(t)
        if not m:
            continue
        if len(t) < 18 or len(t) > 900:
            continue
        if t.rstrip().endswith("?"):
            continue
        groups.append((_norm_kind(m.group(1)), m.group(2), t))
    # prefer first occurrence and longest text per (kind, num)
    best = {}
    for kind, num, t in groups:
        key = (kind, num.upper())
        if key not in best or len(t) > len(best[key][2]):
            best[key] = (kind, num, t)
    return [best[k] for k in sorted(best, key=lambda x: (x[0], str(x[1])))]


def _fitz_caption_rect(page, caption):
    m = CAP_RE.match(caption)
    anchors = []
    for n in (55, 40, 28):
        if len(caption) >= n:
            anchors.append(caption[:n])
    if m:
        anchors += ["%s %s." % (m.group(1), m.group(2)), "%s %s:" % (m.group(1), m.group(2))]
    for a in anchors:
        try:
            hits = page.search_for(a)
            if hits:
                r = max(hits, key=lambda x: (x.width * x.height))
                return fitz.Rect(r.x0 - 2, r.y0 - 2, r.x1 + 2, r.y1 + 2)
        except Exception:
            pass
    return None


def _union_rects(rects):
    if not rects:
        return None
    return (min(r[0] for r in rects), min(r[1] for r in rects),
            max(r[2] for r in rects), max(r[3] for r in rects))


def _caption_full_rect(caption, page_lines, crect):
    """Grow the first-line search rect to cover every wrapped line of the caption."""
    if not page_lines:
        return crect
    cn = norm_text(caption)
    if not cn:
        return crect
    best = None
    for i, ln in enumerate(page_lines):
        t = norm_text(ln.get("text", ""))
        if len(t) < 6 or not ln.get("bbox"):
            continue
        probe = t[:min(len(t), 24)]
        if not cn.startswith(probe):
            continue
        if crect is not None:
            b = ln["bbox"]
            if b[1] > crect.y1 + 6 or b[3] < crect.y0 - 6:
                continue
        best = i
        break
    if best is None:
        return crect
    b = page_lines[best]["bbox"]
    x0, y0, x1, y1 = b[0], b[1], b[2], b[3]
    acc = norm_text(page_lines[best]["text"])
    for j in range(best + 1, min(len(page_lines), best + 7)):
        t = norm_text(page_lines[j].get("text", ""))
        rb = page_lines[j].get("bbox")
        if not t or not rb:
            continue
        if cn.startswith(norm_text(acc + " " + t)) or cn.startswith(acc + t) \
                or (acc.endswith("-") and cn.startswith(norm_text(acc + t))):
            x0, y0 = min(x0, rb[0]), min(y0, rb[1])
            x1, y1 = max(x1, rb[2]), max(y1, rb[3])
            acc = acc + " " + t
        else:
            break
    rect = fitz.Rect(x0, y0, x1, y1)
    if crect is not None and crect.y0 >= rect.y0 - 6 and crect.y1 <= rect.y1 + 6:
        rect = fitz.Rect(min(rect.x0, crect.x0), min(rect.y0, crect.y0),
                         max(rect.x1, crect.x1), max(rect.y1, crect.y1))
    return rect


def _table_clip_from_rules(rules, crect, W, H, frames=None):
    """Crop a rule-bounded table: booktabs rules below/above caption, optional outer frame."""
    if not rules or crect is None:
        return None
    frames = frames or []
    h_all, v_all = [], []
    for (x0, y0, x1, y1) in rules:
        if (y1 - y0) <= 2.5 and (x1 - x0) >= 15:
            h_all.append(((y0 + y1) / 2.0, x0, x1))
        elif (x1 - x0) <= 2.5 and (y1 - y0) >= 10:
            v_all.append((x0, y0, x1, y1))
    if not h_all:
        return None

    def _cluster(hr, below):
        if not hr:
            return None
        hr = sorted(hr, key=lambda t: t[0], reverse=not below)
        cluster = [hr[0]]
        for seg in hr[1:]:
            cy, x0, x1 = seg
            pcy = cluster[-1][0]
            if abs(cy - pcy) > 95:
                break
            cx0 = min(s[1] for s in cluster)
            cx1 = max(s[2] for s in cluster)
            if x1 < cx0 - 25 or x0 > cx1 + 25:
                continue
            cluster.append(seg)
        ys = [s[0] for s in cluster]
        xs0 = min(s[1] for s in cluster)
        xs1 = max(s[2] for s in cluster)
        top, bot = min(ys), max(ys)
        for (x0, y0, x1, y1) in v_all:
            if y0 >= top - 4 and y1 <= bot + 6 and xs0 - 8 <= x0 <= xs1 + 8:
                xs0, xs1 = min(xs0, x0), max(xs1, x1)
        for (fx0, fy0, fx1, fy1) in frames:
            fw, fh = fx1 - fx0, fy1 - fy0
            if fw < 40 or fh < 10 or fw > 0.96 * W or fh > 0.55 * H:
                continue
            if fx0 > xs0 + 25 or fx1 < xs1 - 25:
                continue
            if fy0 <= bot + 10 and fy1 >= top - 10 and fy0 >= crect.y0 - 4:
                top, bot = min(top, fy0), max(bot, fy1)
                xs0, xs1 = min(xs0, fx0), max(xs1, fx1)
        if below:
            y0c = max(crect.y1 + 1.0, top - 2.0)
            y1c = bot + 4.0
        else:
            y0c = top - 4.0
            y1c = min(crect.y0 - 1.0, bot + 2.0)
        clip = (max(0.0, xs0 - 3), max(0.0, y0c), min(W, xs1 + 3), min(H, y1c))
        if clip[2] - clip[0] < 60 or clip[3] - clip[1] < 15:
            return None
        return clip

    y_min = crect.y1 - 1.0
    y_max = min(H - 4.0, crect.y1 + 0.58 * H)
    below = [t for t in h_all if y_min <= t[0] <= y_max and t[2] > crect.x0 - 5 and t[1] < crect.x1 + 40]
    clip = _cluster(below, True)
    if clip is not None:
        return clip
    above = [t for t in h_all if max(4.0, crect.y0 - 0.58 * H) <= t[0] <= crect.y0 + 1.0
             and t[2] > crect.x0 - 5 and t[1] < crect.x1 + 40]
    return _cluster(above, False)


def _extract_crops_fitz(doc, captions, fig_dir, lines_by_page=None, rules_by_page=None):
    lines_by_page = lines_by_page or {}
    rules_by_page = rules_by_page or {}
    out = []
    for cap in captions:
        kind, num, text = cap["kind"], cap["num"], cap["text"]
        page = doc[cap["page"] - 1]
        W, H = page.rect.width, page.rect.height
        crect = _fitz_caption_rect(page, text)
        crect = _caption_full_rect(text, lines_by_page.get(cap["page"], []), crect)
        if crect is None:
            x0, y0 = 0.0, 0.0
        else:
            x0, y0, x1, y1 = crect.x0, crect.y0, crect.x1, crect.y1
        # column bounds
        cx = (x0 + x1) / 2.0 if crect else 0.5 * W
        if cx > 0.50 * W:
            colx0, colx1 = 0.50 * W, 0.99 * W
        else:
            colx0, colx1 = 0.01 * W, 0.99 * W
        drs = cap.get("_rects") or []
        cand = []
        cy = crect.y0 if crect else 0.5 * H
        if kind == "figure":
            for r in drs:
                if r[1] <= cy + 4 and r[0] >= colx0 - 15 and r[2] <= colx1 + 15 and r[3] >= cy - 0.55 * H:
                    cand.append(r)
        else:
            for r in drs:
                if r[1] >= (crect.y1 if crect else 0.5 * H) - 3 and r[0] >= colx0 - 15 \
                        and r[2] <= colx1 + 15 and r[3] <= (crect.y1 if crect else 0.5 * H) + 0.42 * H:
                    cand.append(r)
        clip = None
        from_rules = False
        if kind == "table":
            clip = _table_clip_from_rules(rules_by_page.get(cap["page"], []), crect, W, H, drs)
            from_rules = clip is not None
        if clip is None:
            clip = _union_rects(cand)
        if from_rules:
            good = clip and (clip[2] - clip[0]) > 60 and (clip[3] - clip[1]) > 15
        else:
            good = clip and (clip[2] - clip[0]) > 80 and (clip[3] - clip[1]) > 45
        if not good:
            if not crect:
                clip = None
            elif kind == "figure":
                clip = (colx0, max(0.04 * H, crect.y0 - 0.34 * H), colx1, max(crect.y0 - 3, 0.06 * H))
            else:
                clip = (colx0, min(crect.y1 + 2, 0.96 * H), colx1, min(0.97 * H, crect.y1 + 0.28 * H))
        img = None
        if clip:
            pad = 0.5 if from_rules else 5
            r = fitz.Rect(max(0, clip[0] - pad), max(0, clip[1] - pad),
                          min(W, clip[2] + pad), min(H, clip[3] + pad))
            if r.width > 40 and r.height > (12 if from_rules else 30):
                try:
                    pix = page.get_pixmap(clip=r, matrix=fitz.Matrix(200 / 72, 200 / 72))
                    fn = "%s_%s.png" % (kind, re.sub(r"[^0-9A-Za-z]+", "", num) or "x")
                    path = os.path.join(fig_dir, fn)
                    pix.save(path)
                    img = path
                except Exception:
                    img = None
        out.append(dict(cap, image=img))
    return out


def _extract_crops_poppler(pdf, captions, fig_dir):
    """Fallback: render captioned pages with pdftoppm and crop above the caption."""
    import xml.etree.ElementTree as ET
    by_page = {}
    for c in captions:
        by_page.setdefault(c["page"], []).append(c)
    for pno, caps in by_page.items():
        rc, bbox_xml, err = run_cmd(["pdftotext", "-bbox", "-f", str(pno), "-l", str(pno), pdf, "-"], timeout=120)
        words = []
        if rc == 0:
            try:
                root = ET.fromstring(bbox_xml)
                for el in root.iter():
                    if el.tag.endswith("word") and (el.text or "").strip():
                        words.append({"t": el.text.strip(), "x0": float(el.attrib.get("xMin", 0)),
                                      "y0": float(el.attrib.get("yMin", 0)),
                                      "x1": float(el.attrib.get("xMax", 0)),
                                      "y1": float(el.attrib.get("yMax", 0))})
            except Exception:
                words = []
        tmp_prefix = os.path.join(fig_dir, "_p%d" % pno)
        rc, out, err = run_cmd(["pdftoppm", "-f", str(pno), "-l", str(pno), "-png", "-r", "150",
                                "-singlefile", pdf, tmp_prefix], timeout=180)
        page_png = tmp_prefix + ".png"
        if rc != 0 or not os.path.isfile(page_png):
            for c in caps:
                c["image"] = None
            continue
        try:
            from PIL import Image
            im = Image.open(page_png)
            W, H = im.size
            scale = 150.0 / 72.0
            pw, ph = 612.0, 792.0
            for c in caps:
                m = CAP_RE.match(c["text"])
                anchor = (m.group(1) + " " + m.group(2)) if m else c["text"][:30]
                hit = None
                for i in range(len(words)):
                    if words[i]["t"].lower() in (anchor.split()[0].lower(), "fig.", "figure") and i + 1 < len(words):
                        if words[i + 1]["t"].strip(".:") == (m.group(2) if m else ""):
                            hit = words[i]; break
                cy = hit["y0"] if hit else (0.55 * H / scale)
                if c["kind"] == "figure":
                    box = (int(0.03 * W), int(max(0.04 * ph, cy - 0.34 * ph) * scale), int(0.97 * W), int(max(cy - 3, 20) * scale))
                else:
                    box = (int(0.03 * W), int(min(cy + 10, ph - 30) * scale), int(0.97 * W), int(min(cy + 0.30 * ph, 0.97 * ph) * scale))
                box = (max(0, box[0]), max(0, box[1]), min(W, box[2]), min(H, box[3]))
                if box[2] - box[0] > 30 and box[3] - box[1] > 25:
                    fn = "%s_%s.png" % (c["kind"], re.sub(r"[^0-9A-Za-z]+", "", c["num"]) or "x")
                    path = os.path.join(fig_dir, fn)
                    im.crop(box).save(path)
                    c["image"] = path
                else:
                    c["image"] = None
        except Exception:
            for c in caps:
                c["image"] = None
        try:
            os.remove(page_png)
        except Exception:
            pass
    for c in captions:
        c.setdefault("image", None)
    return captions


def _pick_title(pages, lines, title_meta):
    tm = strip_ws(title_meta)
    if len(tm) >= 6 and tm.lower() not in ("untitled", "microsoft word", "slide 1"):
        return tm
    if lines:
        first_page_lines = [x for x in lines if x["page"] == 1][:18]
        if first_page_lines:
            top = max((x.get("size") or 0) for x in first_page_lines)
            if top:
                cand = [x["text"].strip() for x in first_page_lines
                        if (x.get("size") or 0) >= top * 0.92 and 4 <= len(x["text"].strip()) <= 220]
                joined = strip_ws(" ".join(cand))
                if 8 <= len(joined) <= 260:
                    return joined
            for b in sorted(first_page_lines, key=lambda x: -(x.get("size") or 0)):
                t = b["text"].strip()
                if 8 <= len(t) <= 220:
                    return t
    txt = pages[0]["text"].splitlines() if pages else []
    return strip_ws(txt[0]) if txt else "Untitled"


def _extract_text_source(path, work_dir):
    """Paper given as .txt/.md: sections from markdown/numbered headings, captions by regex."""
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        raw = fh.read()
    if len(strip_ws(raw)) < 40:
        raise PaperInputError("paper text file is empty or too short to extract sections/quotes: %s" % os.path.basename(path))
    lines_text = [ln.rstrip() for ln in raw.splitlines()]
    title = os.path.splitext(os.path.basename(path))[0]
    for ln in lines_text[:10]:
        t = ln.strip()
        if not t:
            continue
        title = re.sub(r"^#+\s*", "", t).strip() or title
        break
    sections, cur, pre = [], None, []
    for ln in lines_text:
        s = ln.strip()
        m = re.match(r"^(#{1,4})\s+(.*)$", s)
        head = None
        if m:
            head = m.group(2).strip()
        else:
            nm = NUM_HEADING.match(s)
            probe = strip_ws(re.sub(r"^(?:\d+(?:\.\d+)*[.)]?|[-*])\s+", "", s))
            if KNOWN_HEADINGS.match(s) or (nm and len(probe) <= 70 and len(s.split()) <= 12
                                           and not s.endswith((".", ",", ";", "，", "；"))):
                head = probe.strip(" :：")
        if head:
            if cur is not None:
                sections.append(cur)
            elif pre and len("\n".join(pre)) > 60:
                sections.append({"heading": "Front matter", "page": 1, "level": 1,
                                 "text": "\n".join(pre), "chars": len("\n".join(pre))})
            cur = {"heading": head, "page": 1, "level": 1, "text": "", "_buf": []}
        else:
            (cur["_buf"] if cur is not None else pre).append(s)
    if cur is not None:
        sections.append(cur)
    for sec in sections:
        if "_buf" in sec:
            txt = "\n".join(x for x in sec.pop("_buf") if x is not None)
            sec["text"] = txt
            sec["chars"] = len(txt)
    sections = [s for s in sections if s.get("chars", 0) >= 20]
    if not sections and raw.strip():
        sections = [{"heading": "Body", "page": 1, "level": 1, "text": raw, "chars": len(raw)}]
    captions, seen = [], set()
    for t in lines_text:
        t = t.strip()
        m = CAP_RE.match(t)
        if not m or len(t) < 18:
            continue
        k = (_norm_kind(m.group(1)), m.group(2).upper())
        if k in seen:
            continue
        seen.add(k)
        captions.append({"kind": k[0], "num": k[1], "text": t, "page": 1, "image": None, "ref":
                         ("Figure " if k[0] == "figure" else "Table ") + k[1]})
    full_text = "\n".join(lines_text)
    paper = {
        "extracted_at": now_iso(), "toolchain": "text",
        "source_pdf": os.path.abspath(path), "sha256": sha256_file(path),
        "pages": 1, "title": title,
        "language_hint": "zh" if len(re.findall(r"[\u4e00-\u9fff]", full_text)) > len(full_text) * 0.08 else "en",
        "sections": sections, "captions": captions,
        "figures": [c for c in captions if c["kind"] == "figure"],
        "tables": [c for c in captions if c["kind"] == "table"],
        "page_texts": [{"page": 1, "text": full_text}],
        "text": full_text,
    }
    write_json(os.path.join(work_dir, "paper.json"), paper)
    return paper


def extract(pdf_path, work_dir):
    ensure_dir(work_dir)
    if os.path.splitext(pdf_path)[1].lower() in (".txt", ".md", ".markdown"):
        return _extract_text_source(pdf_path, work_dir)
    fig_dir = os.path.join(work_dir, "figures")
    ensure_dir(fig_dir)
    toolchain = "fitz" if fitz is not None else "poppler"
    if fitz is not None:
        pages, lines, body, dr_by_page, rules_by_page, title_meta, doc = _read_fitz(pdf_path, work_dir)
    else:
        pages, lines, body, dr_by_page, rules_by_page, title_meta, doc = _read_poppler(pdf_path, work_dir)

    title = _pick_title(pages, lines, title_meta)
    sections = _build_sections(pages, lines, body, title)

    # captions from page texts, grouped by page
    captions = []
    for p in pages:
        cleaned = [x for x in p["text"].splitlines() if x.strip()]
        caps = []
        for i, t in enumerate(cleaned):
            m = CAP_RE.match(t.strip())
            if not m or len(t.strip()) < 18:
                continue
            # merge continuation lines while caption is not terminal
            txt = t.strip()
            j = i + 1
            while j < len(cleaned) and not txt.rstrip().endswith((".", "。", "!", "?", "！", "？")) \
                    and len(txt) < 280 and j - i <= 3 and not CAP_RE.match(cleaned[j].strip()) \
                    and not _is_heading({"text": cleaned[j].strip(), "size": 0}, body):
                nxt = cleaned[j].strip()
                txt = (txt + nxt) if txt.endswith("-") else (txt + " " + nxt)
                j += 1
            caps.append({"kind": _norm_kind(m.group(1)), "num": m.group(2).upper(), "text": txt, "page": p["page"]})
        # dedupe within page by (kind,num)
        seen = set()
        for c in caps:
            k = (c["kind"], c["num"])
            if k in seen:
                continue
            seen.add(k)
            captions.append(c)

    # merge across pages (keep longest caption), sorted by page
    best = {}
    for c in captions:
        k = (c["kind"], c["num"])
        if k not in best or len(c["text"]) > len(best[k]["text"]):
            best[k] = c
    captions = sorted(best.values(), key=lambda c: (c["page"], c["kind"], c["num"]))

    lines_by_page = {}
    for ln in lines:
        lines_by_page.setdefault(ln["page"], []).append(ln)
    full_text_probe = "\n".join(p["text"] for p in pages)
    if len(strip_ws(full_text_probe)) < 60:
        try:
            if doc is not None:
                doc.close()
        except Exception:
            pass
        raise PaperInputError("no extractable text in paper PDF: it looks scanned or image-only "
                              "(OCR it first, e.g. ocrmypdf in.pdf out.pdf, then rerun)")
    if fitz is not None and doc is not None:
        for c in captions:
            rects = dr_by_page.get(c["page"], [])
            c["_rects"] = rects
        captions = _extract_crops_fitz(doc, captions, fig_dir, lines_by_page, rules_by_page)
        for c in captions:
            c.pop("_rects", None)
        try:
            doc.close()
        except Exception:
            pass
    else:
        captions = _extract_crops_poppler(pdf_path, captions, fig_dir)

    for c in captions:
        if c.get("image"):
            c["image"] = os.path.relpath(c["image"], work_dir).replace("\\", "/")
        c["ref"] = ("Figure " if c["kind"] == "figure" else "Table ") + c["num"]

    full_text = "\n".join(p["text"] for p in pages)
    paper = {
        "extracted_at": now_iso(), "toolchain": toolchain,
        "source_pdf": os.path.abspath(pdf_path), "sha256": sha256_file(pdf_path),
        "pages": len(pages), "title": title,
        "language_hint": "zh" if len(re.findall(r"[\u4e00-\u9fff]", full_text)) > len(full_text) * 0.08 else "en",
        "sections": sections, "captions": captions,
        "figures": [c for c in captions if c["kind"] == "figure"],
        "tables": [c for c in captions if c["kind"] == "table"],
        "page_texts": [{"page": p["page"], "text": p["text"]} for p in pages],
        "text": full_text,
    }
    write_json(os.path.join(work_dir, "paper.json"), paper)
    return paper


def key_sentences(paper, limit=16):
    """Sentences with numbers / result verbs, each with page."""
    out, seen = [], set()
    for pt in paper["page_texts"]:
        txt = re.sub(r"\s+", " ", pt["text"])
        sents = re.split(r"(?<=[.!?。！？])\s+(?=[A-Z\u4e00-\u9fff(])", txt)
        for s in sents:
            s = s.strip()
            if 40 <= len(s) <= 300 and re.search(r"\d", s) and re.search(
                    r"(significant|increase|decrease|improve|higher|lower|result|p\s*[<=>]|%|±|"
                    r"显著|提高|降低|增加|减少|提升|优于|达到|结果)", s, re.I):
                key = s[:60].lower()
                if key in seen:
                    continue
                seen.add(key)
                out.append({"page": pt["page"], "sentence": s})
                if len(out) >= limit:
                    return out
    return out


def write_brief(paper, inv, work_dir):
    c = inv.get("constraints", {})
    lines = ["# Paper brief (auto-extracted; verify before quoting)", ""]
    lines.append("- title: %s" % paper["title"])
    lines.append("- source: %s (%d pages, %s)" % (os.path.basename(paper["source_pdf"]), paper["pages"], paper["toolchain"]))
    lines.append("- constraints: %s" % {k: v for k, v in c.items() if k != "source" and v is not None})
    lines.append("- template: %s | starting_deck: %s" % (
        os.path.basename(inv.get("template") or "-"), os.path.basename(inv.get("starting_deck") or "-")))
    lines.append("")
    lines.append("## Sections")
    for s in paper["sections"]:
        lines.append("- [p%d] %s (%d chars)" % (s["page"], s["heading"], s["chars"]))
    lines.append("")
    lines.append("## Figures & tables (caption text + crop path in work/)")
    for cap in paper["captions"]:
        img = cap.get("image") or "NO_CROP"
        lines.append("- [p%d] %s: %s | img: %s" % (cap["page"], cap["ref"], cap["text"][:220], img))
    lines.append("")
    lines.append("## Result-like sentences (with numbers, keep page cites)")
    for ks in key_sentences(paper):
        lines.append("- [p%d] %s" % (ks["page"], ks["sentence"]))
    lines.append("")
    lines.append("## Evidence rules")
    lines.append("- evidence[].quote MUST be copied verbatim from the paper text/caption (same language as paper).")
    lines.append("- page = PDF page number (1-based). ref uses exact caption label, e.g. 'Figure 1', 'Table 2'.")
    lines.append("- Do NOT invent numbers, units, method names, or claim numbers that are not in the source.")
    md = "\n".join(lines) + "\n"
    with open(os.path.join(work_dir, "paper_brief.md"), "w", encoding="utf-8") as fh:
        fh.write(md)
    return md


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=os.environ.get("PPT_SKILL_INPUT", "/input"))
    ap.add_argument("--work", default=os.environ.get("PPT_SKILL_WORK", "/app/work"))
    args = ap.parse_args()
    inv = read_json(os.path.join(args.work, "inventory.json"))
    if not inv:
        from inventory import build
        inv = build(args.input, args.work)
    pdf = inv.get("paper")
    if not pdf:
        print("NO_PAPER_FOUND: put paper pdf/txt under %s" % args.input)
        sys.exit(2)
    paper = extract(pdf, args.work)
    write_brief(paper, inv, args.work)
    print("PAPER: %d pages, %d sections, %d figures, %d tables, toolchain=%s" % (
        paper["pages"], len(paper["sections"]), len(paper["figures"]),
        len(paper["tables"]), paper["toolchain"]))
    ok = sum(1 for c in paper["captions"] if c.get("image"))
    print("CROPS: %d/%d captions have images; title=%r" % (ok, len(paper["captions"]), paper["title"][:80]))
    for c in paper["captions"][:12]:
        print("  [p%d] %s -> %s" % (c["page"], c["ref"], c.get("image") or "NO_IMAGE"))


if __name__ == "__main__":
    main()
