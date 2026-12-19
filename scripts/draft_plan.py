#!/usr/bin/env python3
"""Step 3 (draft): build a schema-valid slide plan from paper.json.

Usage: python3 scripts/draft_plan.py --work /app/work [--slides N]
Writes work/slides_plan.json. The plan is a complete, quote-verified starting
point: the agent may still rewrite titles / bullets / notes (and set
draft=false), but the deterministic draft is already meant to be presentable.

Design notes:
- Prose sentences are rebuilt per PDF page from raw lines: heading / page
  number / caption / footnote lines break the run, so every sentence is a
  verbatim contiguous substring of one page (strict quote verification).
- Sentences are assigned to sections by containment in the section text, then
  each slide role picks claim-style titles and non-overlapping bullets.
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import norm_text, read_json, strip_ws, write_json

CIT_RE = re.compile(r"\s*\[\s*\d{1,4}(?:\s*[-,;]\s*\d{1,4})*\s*\]")
CAP_START = re.compile(r"^\s*(?:fig(?:ure)?\.?|table|图|表)\s*[0-9A-Za-z]+\s*[.:：|]?", re.I)
JUNK_HEAD = re.compile(r"^\s*(?:abstract|摘要|keywords?|关键词|references?|参考文献)\b", re.I)
NOISE_RE = re.compile(
    r"(provided proper attribution|hereby grants permission|reproduce the tables and figures|"
    r"solely for use|arxiv:|https?://|www\.|@|corresponding author|preprint|under review|"
    r"all rights reserved|copyright|creative commons)", re.I)
TERM_RE = re.compile(r"[.!?。！？][\"'”’)\]]?$")
PURE_NUM = re.compile(r"^\d{1,4}[.)]?$")
NUM_HEAD_ONLY = re.compile(r"^\d+(?:\.\d+)+[.)]?$")
NUM_HEAD = re.compile(r"^\d+(?:\.\d+)*[.)]?\s+[A-Z\u4e00-\u9fff]")
FOOTNOTE_START = re.compile(r"^[∗*†‡§¶\d]{1,3}[A-Z][a-z]")
ABBR_END = re.compile(
    r"(?:\b(?:fig|figs|eq|eqs|sec|secs|tab|al|e\.g|i\.e|cf|vs|no|approx|dr|mr|st|inc|ltd)\.|"
    r"\b[A-Z]\.)$", re.I)


def _split_terminals(chunk):
    parts = re.split(r"(?<=[.!?。！？])\s+(?=[A-Z\u4e00-\u9fff(\"'0-9])", chunk)
    out = []
    for p in parts:
        p = strip_ws(p)
        if not p:
            continue
        if out and ABBR_END.search(out[-1]):
            out[-1] = out[-1] + " " + p
        else:
            out.append(p)
    return out


def _content_ok(s):
    if not (24 <= len(s) <= 420):
        return False
    if not re.match(r"^[\"'(]?[A-Z\u4e00-\u9fff]", s):
        return False
    if not TERM_RE.search(s):
        return False
    if CAP_START.match(s) or JUNK_HEAD.match(s) or NOISE_RE.search(s):
        return False
    if re.match(r"^\d+(?:\.\d+)+[.)]?\s", s):
        return False
    alpha = sum(1 for ch in s if ch.isalpha())
    if alpha < len(s) * 0.55:
        return False
    return True


def _line_kind(t):
    if CAP_START.match(t):
        return "caption"
    if JUNK_HEAD.match(t) or re.match(r"^#{1,6}\s+", t):
        return "break"
    if PURE_NUM.match(t) or NUM_HEAD_ONLY.match(t) or NOISE_RE.search(t):
        return "drop"
    if NUM_HEAD.match(t) and len(t) <= 80 and not TERM_RE.search(t):
        return "break"
    if (len(t) <= 55 and len(t.split()) <= 8 and t[0].isupper()
            and not TERM_RE.search(t) and not re.search(r"[,;，；]$", t)):
        return "break"  # title / author / table-cell / sub-heading line
    return "body"


def _sentences_from_lines(lines):
    """Return verbatim, page-local prose sentences from raw page lines."""
    sents, buf = [], []
    in_caption = in_footnote = False

    def flush():
        if not buf:
            return
        chunk = "\n".join(buf)
        buf.clear()
        chunk = re.sub(r"-\s*\n\s*", "-", chunk)   # same join rule as norm_text
        chunk = re.sub(r"\s+", " ", chunk)
        for s in _split_terminals(chunk):
            if _content_ok(s):
                sents.append(s)

    for raw in lines:
        t = strip_ws(raw)
        if not t:
            continue
        if in_caption:
            if TERM_RE.search(t):
                in_caption = False
            continue
        if in_footnote:
            if TERM_RE.search(t):
                in_footnote = False
            continue
        if FOOTNOTE_START.match(t):
            flush()
            in_footnote = not TERM_RE.search(t)
            continue
        kind = _line_kind(t)
        if kind == "caption":
            flush()
            in_caption = not TERM_RE.search(t)
            continue
        if kind in ("drop", "break"):
            flush()
            continue
        buf.append(t)
        if TERM_RE.search(t):
            flush()
    flush()
    return sents


def page_sentences(paper):
    out, seen = [], set()
    for pt in paper.get("page_texts") or []:
        pno = pt.get("page", 1)
        for s in _sentences_from_lines((pt.get("text") or "").splitlines()):
            nq = norm_text(s)
            if nq and nq not in seen:
                seen.add(nq)
                out.append({"page": pno, "text": s, "norm": nq})
    return out


def shorten(s, n, ell=True):
    s = strip_ws(s)
    if len(s) <= n:
        return s
    cut = s[:n]
    m = re.search(r"[,;:，；：]\s*[^,;:，；：]*$", cut)
    if m and m.start() > n * 0.55:
        cut = cut[:m.start()]
    else:
        last = None
        for cm in re.finditer(r"\s(?:and|or|but|while|whereas|which|that|although|because)\s", cut):
            last = cm
        if last is not None and last.start() > n * 0.55:
            cut = cut[:last.start()]
        else:
            cut = cut[:cut.rfind(" ") if " " in cut[-20:] else n]
    cut = cut.rstrip(" ,;:，；：")
    if ell:
        return cut + "…"
    # clause-style headline: drop dangling function words left by the cut
    prev = None
    while cut != prev:
        prev = cut
        cut = re.sub(r"(?:\s+(?:in|on|of|to|for|with|by|at|from|as|and|or|but|the|a|an|that|which|than|into|over|under|while|when|where|its|their|this|these))+\s*$",
                     "", cut, flags=re.I).rstrip(" ,;:，；：")
    return cut


def clean_sentence(s):
    """Display copy of a sentence: drop citation brackets / leading numbering."""
    s = strip_ws(s)
    s = re.sub(r"^\s*\d+(?:\.\d+)*[.)]?\s+(?=[A-Z\u4e00-\u9fff])", "", s)
    s = CIT_RE.sub("", s)
    s = re.sub(r"\bFig\.\s*(\d)", r"Figure \1", s)
    s = re.sub(r"\s+([,.;:，；：])", r"\1", s)
    return strip_ws(s)


def short_bullet(s, n=110):
    """Slide-ready bullet phrase: clause-bounded, no dangling ellipsis."""
    return shorten(clean_sentence(s), n, ell=False).rstrip(" .;")


def is_junk_sentence(s):
    return not _content_ok(strip_ws(s))


def find_section(paper, names, any_kw=None):
    for s in paper.get("sections", []):
        h = (s.get("heading") or "").lower()
        if h in names:
            return s
    for s in paper.get("sections", []):
        h = (s.get("heading") or "").lower()
        if any_kw and any(k in h for k in any_kw):
            return s
    return None


def best_by(sents, want, avoid=None, k=1, ranked=False):
    """Rank sentences by regex keyword hits; return up to k (score order, or original order)."""
    avoid = avoid or ()
    scored = []
    for i, s in enumerate(sents):
        low = s.lower()
        sc = 0.0
        for w in want:
            if re.search(w, low, re.I):
                sc += 2.2
        for w in avoid:
            if re.search(w, low, re.I):
                sc -= 2.0
        sc -= max(0, len(s) - 180) / 180.0 * 0.6
        sc += 0.35 * (1.0 - i / max(1, len(sents)))
        if re.search(r"\d", s):
            sc += 0.2
        scored.append((sc, i, s))
    scored.sort(key=lambda x: (-x[0], x[1]))
    picked = scored[:k]
    if not ranked:
        picked = sorted(picked, key=lambda x: x[1])
    return [s for _, _, s in picked]


def matched(pool, want, avoid=None):
    avoid = avoid or ()
    return [s for s in pool
            if any(re.search(w, s, re.I) for w in want)
            and not any(re.search(w, s, re.I) for w in avoid)]


def best_matched(pool, want, avoid=None, k=1, ranked=False):
    cands = matched(pool, want, avoid=avoid)
    if not cands:
        return []
    return best_by(cands, want, k=k, ranked=ranked)


def _key(s):
    return norm_text(s)[:70]


def dedupe_add(out, used, s):
    if not s:
        return False
    k = _key(s)
    if k and k not in used:
        used.add(k)
        out.append(s)
        return True
    return False


def stage_notes(s, idx, total, zh):
    role = s.get("role", "content")
    title = shorten(clean_sentence(s.get("title", "")), 66)
    if title.endswith(".") and not title.endswith("…"):
        title = title[:-1]
    ev = s.get("evidence") or []
    page = ev[0].get("page", "?") if ev else "?"
    ref = ((s.get("visual") or {}).get("ref") or (ev[0].get("ref") if ev else "") or "")
    if role == "title":
        return ("开场（约 30 秒）：先提问题、再给一句话答案，点明本文的一手证据（图/表）与结论，不要逐条念标题；为下一页路线图做铺垫。"
                if zh else
                "Open (~30 s): state the question, then the one-sentence answer, and point to the primary evidence (figure/table) and conclusion; do not read the title slide aloud — set up the roadmap.")
    if role == "outline":
        return ("先给听众地图：按“问题→方法→证据→结论”的顺序交代路线，说明每段对应页码，并提醒证据均可回查原文页码、可随时打断提问。"
                if zh else
                "Give the map first: question → method → evidence → conclusion, with page locations; tell the audience every claim is page-cited and questions can interrupt.")
    if role == "background":
        return (("先交代领域共识，再落到本文切口：%s。若被问“为什么重要”，回指第 %s 页原文；讲完过渡到下一页的方法。" % (title, page))
                if zh else
                ("Set up the field, then land on this paper's angle: %s. If asked why it matters, cite p.%s; then transition to the method." % (title, page)))
    if role == "method":
        return (("按“数据→方法→评价”的顺序讲，只保留读懂结果所必需的设定：%s。公式与超参留附录，结尾明确交接给证据页。" % title)
                if zh else
                ("Walk data → method → evaluation, keeping only settings needed to read the results: %s. Leave formulas/hyper-parameters to backup and hand off to the evidence pages." % title))
    if role == "result":
        where = (("%s, p.%s" % (ref, page)) if ref else ("p.%s" % page))
        return (("本页只讲一个结论：%s。先指图中的坐标轴/图例或表头，再给关键对比或数字；证据见 %s。若被追问，回引该页原图注，不要扩展成新结论。" % (title, where))
                if zh else
                ("One claim only: %s. Point to the axes/legend (or table header) first, then give the key contrast or number; evidence on %s. If challenged, quote that caption — do not add new claims." % (title, where)))
    if role == "discussion":
        return (("区分作者结论与推测：%s。先讲含义，再主动说局限与后续所需证据，避免把相关性说成因果。" % title)
                if zh else
                ("Separate claims from speculation: %s. Explain the meaning, then name the limitations and the evidence still needed; do not turn correlation into causation." % title))
    if role == "conclusion":
        return (("用两句话收束：问题与答案，再加一句下一步：%s。停在本页回答问题，不要再开新点。" % title)
                if zh else
                ("Close in two sentences — question, answer, one next step: %s. Hold this slide for questions and do not open new points." % title))
    return (("围绕本页主张展开：%s（证据 p.%s）。" % (title, page)) if zh else
            ("Support this page's claim: %s (evidence p.%s)." % (title, page)))


def make_plan(paper, inv, target=None):
    c = inv.get("constraints", {}) or {}
    if target is None:
        target = c.get("slide_count") or 10
    target = max(2, min(18, int(target)))
    lang = c.get("language") or paper.get("language_hint") or "en"
    zh = str(lang).lower().startswith("zh")
    if zh and paper.get("language_hint") == "zh":
        lang = "zh"

    sents = page_sentences(paper)
    sec_prose = {}

    def prose(sec):
        if not sec:
            return []
        sid = id(sec)
        if sid not in sec_prose:
            sn = norm_text(sec.get("text", ""))
            sec_prose[sid] = [x["text"] for x in sents if x["norm"] in sn]
        return sec_prose[sid]

    abstract_sec = find_section(paper, {"abstract", "summary", "摘要"}, ["abstract", "摘要"])
    intro_sec = find_section(paper, {"introduction", "background"}, ["introduction", "引言"])
    bg_sec = find_section(paper, {"background", "related work"}, ["background", "related"])
    method_sec = find_section(
        paper,
        {"methods", "method", "methodology", "materials and methods", "methods and materials",
         "model", "model architecture", "approach", "experimental setup"},
        ["method", "experimental", "方法", "model", "architecture", "approach", "framework", "design",
         "模型", "架构", "实验"],
    )
    train_sec = find_section(paper, {"training", "training details", "experimental setup"},
                             ["training", "训练"])
    result_sec = find_section(paper, {"results", "results and discussion", "experimental results"},
                              ["result", "结果"])
    discuss_sec = find_section(paper, {"discussion", "discussion and conclusions"}, ["discussion", "讨论"])
    concl_sec = find_section(paper, {"conclusion", "conclusions", "conclusion and future work", "结论"},
                             ["conclusion", "结论"])

    all_norm = norm_text(paper.get("text", ""))

    def valid_quote(q):
        return bool(q) and bool(norm_text(q)) and norm_text(q) in all_norm

    def best_quote(*cands):
        for q in cands:
            q = strip_ws(q)
            if valid_quote(q):
                return q
        p1 = paper["page_texts"][0]["text"] if paper.get("page_texts") else ""
        return strip_ws(p1[:80])

    # ---------------- title slide ----------------
    p1_lines = [strip_ws(x) for x in ((paper.get("page_texts") or [{}])[0].get("text") or "").splitlines()
                if strip_ws(x)]
    title = strip_ws(paper.get("title") or "")
    if len(title) > 110:
        title = shorten(title, 110)
    sub_bits = []
    tnorm = norm_text(title)
    noise = re.compile(
        r"(reproduce|solely for use|scholarly works?|journalistic|copyright|licen[cs]e|permission|"
        r"preprint|arxiv|proceedings|under review|all rights reserved|©|equal contribution|"
        r"correspondence|@|https?://|www\.|provided proper attribution)", re.I)
    for ln in [x for x in p1_lines if norm_text(x) != tnorm][:10]:
        ln = re.sub(r"[\s*∗†‡§¶]+$", "", ln).strip()
        lnorm = norm_text(ln)
        if (4 <= len(ln) <= 90 and lnorm != tnorm and lnorm not in tnorm and tnorm not in lnorm
                and not noise.search(ln)
                and (ln[0].isupper() or "\u4e00" <= ln[0] <= "\u9fff")
                and len(ln.split()) <= 14
                and not re.match(r"^(abstract|摘要|\d+[\.\s])", ln, re.I)):
            sub_bits.append(ln)
        if len(sub_bits) >= 2:
            break
    subtitle = " · ".join(sub_bits[:2]) if sub_bits else ("学术汇报" if zh else "Academic presentation")

    abs_prose = prose(abstract_sec)
    if not abs_prose:
        abs_prose = [x["text"] for x in sents[:6]]
    intro_prose = prose(intro_sec)
    bg_prose = prose(bg_sec)
    method_prose = prose(method_sec)
    train_prose = prose(train_sec)
    result_prose = prose(result_sec)
    disc_prose = prose(discuss_sec)
    concl_prose = prose(concl_sec)

    all_prose = []
    seen_all = set()
    for sec in paper.get("sections", []):
        h = (sec.get("heading") or "").lower()
        if any(k in h for k in ("references", "reference", "acknowledg", "appendix", "funding",
                                "visualization", "参考文献", "致谢", "附录")):
            continue
        for s in prose(sec):
            k = _key(s)
            if k and k not in seen_all:
                seen_all.add(k)
                all_prose.append(s)
    if not all_prose:
        all_prose = abs_prose[:]

    first_abs_raw = abs_prose[0] if abs_prose else best_quote(title)
    first_abs = best_quote(first_abs_raw)
    used = set()
    slides = []

    def add(role, title_, bullets, evidence, visual=None):
        clean_b = []
        seen_b = set()
        for b in bullets:
            b = strip_ws(b)
            if not b or _key(b) in seen_b:
                continue
            seen_b.add(_key(b))
            clean_b.append(b)
        slides.append({
            "id": "S%d" % (len(slides) + 1),
            "role": role,
            "title": strip_ws(title_)[:110],
            "bullets": [short_bullet(b, 110) for b in clean_b][:4],
            "visual": visual,
            "notes": "",
            "evidence": [e for e in (evidence or []) if e.get("quote")],
        })

    # ---------------- S1 title ----------------
    add("title", title, [], [{"type": "page", "page": 1, "quote": first_abs, "locator": "Abstract"}])
    slides[-1]["subtitle"] = subtitle

    # ---------------- S2 outline ----------------
    def _sec_label(sec, label_zh, label_en, default_pages=1):
        if not sec:
            return None
        h = clean_sentence(sec.get("heading") or "")
        if not h:
            return None
        lab = label_zh if zh else label_en
        return "%s: %s (p.%s)" % (lab, shorten(h, 38), sec.get("page", default_pages))

    outline_items = []
    for sec, lz, le in [(intro_sec or abstract_sec, "背景与问题", "Background & question"),
                        (method_sec, "方法", "Method"),
                        (result_sec, "关键证据", "Evidence"),
                        (concl_sec or discuss_sec, "讨论与结论", "Discussion & conclusion")]:
        it = _sec_label(sec, lz, le)
        if it and it not in outline_items:
            outline_items.append(it)
    if not outline_items:
        outline_items = ["Background", "Method", "Evidence", "Conclusion"]
    add("outline",
        "报告路线：问题 → 方法 → 证据 → 结论" if zh else "Roadmap: question → method → evidence → conclusion",
        outline_items[:4],
        [{"type": "section", "page": 1, "quote": first_abs, "locator": "Abstract"}])

    # ---------------- S3 background ----------------
    bg_pool = abs_prose + intro_prose + bg_prose
    angle_want = [r"we (?:propose|present|introduce|develop|design|study|investigate|examine|address|analy[sz]e|report|show|demonstrate|test|evaluat|quantif)",
                  r"this (?:paper|study|work|article|report)", r"here,? we", r"in this work", r"本文",
                  r"我们(?:提出|研究|报道|设计|构建|开发|测试|评估)"]
    gap_want = [r"however", r"remain(?:s|ed)?", r"challeng", r"problem", r"difficult", r"limitation",
                r"lack(?:s|ing)?", r"limit(?:s|ed|ing)?", r"open question", r"unclear", r"yet to", r"cannot",
                r"preclud", r"constrain", r"expensive", r"inefficient", r"尽管", r"然而",
                r"问题", r"挑战", r"不足", r"难以", r"尚"]
    angle = (best_matched(bg_pool, angle_want, k=1, ranked=True) or [None])[0]
    gap = None
    gap_cands = [s for s in bg_pool
                 if any(re.search(w, s, re.I) for w in gap_want)
                 and (not angle or _key(s) != _key(angle))]
    if gap_cands:
        gap = (best_by(gap_cands, gap_want, ranked=True) or [None])[0]
    if angle:
        bg_title_src = angle
    elif gap:
        bg_title_src = gap
    elif intro_prose:
        bg_title_src = intro_prose[0]
    elif bg_pool:
        bg_title_src = bg_pool[0]
    else:
        bg_title_src = title
    context = None
    for s in bg_pool + abs_prose:
        if (_key(s) != _key(bg_title_src) and (not angle or _key(s) != _key(angle))
                and (not gap or _key(s) != _key(gap))):
            context = s
            break
    bg_bullets = []
    dedupe_add(bg_bullets, used, context)
    if gap and _key(gap) != _key(bg_title_src):
        dedupe_add(bg_bullets, used, gap)
    if len(bg_bullets) < 2:
        for s in bg_pool + abs_prose:
            if len(bg_bullets) >= 2:
                break
            if _key(s) != _key(bg_title_src):
                dedupe_add(bg_bullets, used, s)
    if bg_title_src:
        used.add(_key(bg_title_src))
    bg_title = shorten(clean_sentence(bg_title_src), 78, ell=False).rstrip(" .;")
    bg_title = bg_title or ("研究背景与核心问题" if zh else "Background and research gap")
    bg_ev = []
    if gap:
        bg_ev.append({"type": "quote", "page": 1, "quote": best_quote(gap),
                      "locator": (intro_sec or abstract_sec or {}).get("heading", "Introduction")})
    if angle and (not gap or _key(angle) != _key(gap)):
        bg_ev.append({"type": "quote", "page": 1, "quote": best_quote(angle),
                      "locator": (abstract_sec or intro_sec or {}).get("heading", "Abstract")})
    if not bg_ev:
        bg_ev = [{"type": "page", "page": 1, "quote": best_quote(bg_title_src or first_abs), "locator": "Abstract"}]
    add("background", bg_title, bg_bullets[:3], bg_ev)

    # ---------------- S4 method ----------------
    m_prose = list(method_prose)
    m_pool = list(method_prose) + list(train_prose)
    if len(m_pool) < 2:
        extra = [s for s in (abs_prose + intro_prose)
                 if re.search(r"we (?:use|used|employ|measure|collect|grow|train|evaluat|apply|adopt|perform|design|build|dev)|dataset|participant|samples?", s, re.I)]
        m_pool = m_pool + [s for s in extra if _key(s) not in {_key(x) for x in m_pool}]
    cite_visual = re.compile(r"\b(?:figure|fig\.?|table)\s*\d", re.I)
    m_title_pool = [s for s in m_prose if not cite_visual.search(s)] or m_pool
    m_title_want = [r"we (?:propose|present|introduce|employ|use|design|build|compute|perform|apply)",
                    r"follows this overall", r"architecture", r"consists?", r"composed of",
                    r"encoder", r"decoder", r"attention mechanism"]
    m_title_src = (best_matched(m_title_pool, m_title_want,
                                avoid=[r"^this (?:mimics|is|means|allows)", r"\[\d"]) or [None])[0]
    if m_title_src is None:
        m_title_src = m_pool[0] if m_pool else (angle or gap or first_abs)
    m_title = shorten(clean_sentence(m_title_src), 78, ell=False).rstrip(" .;")
    if not m_title:
        m_title = "方法：数据、模型与评估" if zh else "Method: data, model, and evaluation"
    used.add(_key(m_title_src))
    data_want = [r"\bdata(?:set)?\b", r"sample", r"participant", r"subject", r"patient", r"specimen",
                 r"plants?", r"crops?", r"materials?", r"grown", r"collected", r"measured", r"survey",
                 r"train(?:ed|ing)? on", r"数据", r"样本", r"材料", r"采集", r"测量", r"对象"]
    eval_want = [r"evaluat", r"metric", r"precision", r"recall", r"\bf1\b", r"validat", r"test set",
                 r"baseline", r"compar(?:e|ed|ison)", r"statistic", r"significan", r"assess",
                 r"cross-valid", r"beam search", r"hyperparameter", r"checkpoint", r"averag(?:e|ed|ing) the last",
                 r"评价", r"评估", r"指标", r"验证", r"对照", r"显著", r"检验"]
    cfg_want = [r"composed of", r"stack of", r"identical layers", r"dimension", r"multi-head",
                r"heads?", r"hyperparameter", r"optimizer", r"dropout", r"batch", r"learning rate",
                r"residual connection", r"batch", r"参数", r"维度", r"层", r"优化器", r"正则"]
    def _pick(pool, want, exclude):
        for s in best_matched(pool, want, k=4, ranked=True):
            if _key(s) not in exclude:
                return s
        return None

    excl = {_key(m_title_src)} | used
    m_data = _pick(m_pool, data_want, excl)
    m_cfg = _pick(m_pool, cfg_want, excl)
    m_eval = _pick(m_pool + result_prose, eval_want, excl)
    m_bullets = []
    for cand in (m_data, m_cfg, m_eval):
        if cand and _key(cand) != _key(m_title_src):
            dedupe_add(m_bullets, used, cand)
    for s in m_pool:
        if len(m_bullets) >= 3:
            break
        if _key(s) != _key(m_title_src):
            dedupe_add(m_bullets, used, s)
    if not m_bullets:
        for s in (abs_prose + intro_prose):
            if len(m_bullets) >= 2:
                break
            if _key(s) != _key(m_title_src):
                dedupe_add(m_bullets, used, s)
    add("method", m_title, m_bullets[:3],
        [{"type": "quote", "page": (method_sec or {}).get("page", 1), "quote": best_quote(m_title_src),
          "locator": (method_sec or {}).get("heading", "Methods")}])

    # ---------------- Results slides (figures / tables) ----------------
    caps = [c for c in (paper.get("captions") or []) if c.get("image")] or list(paper.get("captions") or [])
    if caps:
        def _cap_score(c):
            n = (c.get("text") or "")
            sc = 2.0 if c.get("image") else 0.0
            sc += 1.0 if c.get("kind") == "figure" else 0.7
            try:
                num = int(re.sub(r"[^0-9]", "", str(c.get("num") or "")) or 0)
            except Exception:
                num = 0
            if c.get("kind") == "figure":
                sc += 0.6 if 1 <= num <= 2 else 0.0
            else:
                sc += 0.5 if num == 2 else (0.2 if num == 1 else 0.0)
            sc += 0.3 if len(n) > 60 else 0.0
            return sc
        res_budget = max(1, target - 6)
        if len(caps) > res_budget:
            chosen = sorted(caps, key=_cap_score, reverse=True)[:res_budget]
            order = {id(x): i for i, x in enumerate(caps)}
            chosen.sort(key=lambda x: order.get(id(x), 0))
            caps = chosen

        def _find_citing(cap):
            num = str(cap.get("num") or "")
            tok = r"(?:table|表)" if cap.get("kind") == "table" else r"(?:figure|fig\.?|图)"
            pat = re.compile(tok + r"\s*0*" + re.escape(num) + r"\b", re.I)
            for pool in (result_prose, all_prose):
                scored = []
                for s in pool:
                    ms = strip_ws(s)
                    if not (28 <= len(ms) <= 270) or _key(ms) in used:
                        continue
                    if CAP_START.match(ms) or is_junk_sentence(ms):
                        continue
                    mm = pat.search(ms)
                    if not mm or mm.start() > 230:
                        continue
                    sc = 0.0
                    if re.search(r"\d", ms):
                        sc += 0.5
                    if re.search(r"outperform|improv|achiev|higher|lower|increase|decrease|significant|better|reduc|提升|提高|降低|优于|显著", ms, re.I):
                        sc += 0.5
                    sc -= max(0, len(ms) - 200) / 200.0
                    scored.append((sc, ms))
                if scored:
                    scored.sort(key=lambda x: -x[0])
                    ms = scored[0][1]
                    mm = pat.search(ms)
                    tail = ms[mm.end():] if mm else ""
                    dot = tail.find(". ")
                    if 0 <= dot <= 60:
                        ms = ms[:mm.end() + dot + 1]
                    return ms
            return None

        def _neighbor_bullet(m_sent):
            """A nearby supporting sentence from the same paragraph/section."""
            vis_cite = re.compile(r"\b(?:figure|fig\.?|table|图|表)\s*\d", re.I)
            for pool in (result_prose, method_prose, all_prose):
                if m_sent not in pool:
                    continue
                i = pool.index(m_sent)
                cands = []
                for j in (i + 1, i + 2, i + 3, i - 1, i - 2):
                    if 0 <= j < len(pool):
                        s = pool[j]
                        if (28 <= len(s) <= 300 and _key(s) not in used
                                and not vis_cite.search(s) and not is_junk_sentence(s)):
                            cands.append(s)
                for s in cands:
                    if len(s) >= 55:
                        return s
                if cands:
                    return cands[0]
            return None

        for cap in caps:
            cap_clean = re.sub(r"^\s*(?:Fig(?:ure)?\.?|Table|图|表)\s*[0-9A-Za-z]+\s*[.:：|]?\s*", "",
                               cap.get("text") or "").strip()
            m_sent = _find_citing(cap)
            if m_sent:
                title_txt = shorten(clean_sentence(m_sent), 80, ell=False).rstrip(" .;")
                sup = _neighbor_bullet(m_sent)
                bl = [sup] if sup else []
            else:
                parts = _split_terminals(clean_sentence(cap_clean))
                title_txt = shorten(parts[0] if parts else "", 80, ell=False).rstrip(" .;")
                bl = [p for p in parts[1:]
                      if len(p) >= 40 and not re.search(r"best viewed|shown only|colors? represent", p, re.I)][:1]
            if not title_txt:
                title_txt = cap.get("ref") or "Result"
            img = cap.get("image")
            visual = ({"type": "image", "image": img, "ref": cap.get("ref"),
                       "caption": shorten(cap.get("text") or "", 190), "page": cap.get("page"),
                       "takeaway": shorten(clean_sentence(m_sent or cap_clean or cap.get("text") or ""), 110)}
                      if img else None)
            evs = [{"type": "figure" if cap.get("kind") == "figure" else "table",
                    "ref": cap.get("ref"), "page": cap.get("page"),
                    "quote": best_quote(cap.get("text")), "locator": "%s caption" % (cap.get("ref") or "figure")}]
            if m_sent and _key(m_sent) != _key(cap.get("text")):
                evs.append({"type": "quote", "page": cap.get("page"), "quote": best_quote(m_sent),
                            "locator": "text citing %s" % (cap.get("ref") or "figure")})
            add("result", title_txt, [short_bullet(b, 110) for b in bl[:2]], evs, visual=visual)
            if m_sent:
                used.add(_key(m_sent))
            if cap_clean:
                used.add(_key(cap_clean))

    # ---------------- extra text-only result slides to fill target ----------------
    pool = [s for s in (result_prose + all_prose) if _key(s) not in used and not is_junk_sentence(s)]
    while len(slides) + 2 < target and pool:
        group = []
        for s in pool:
            if _key(s) in used:
                continue
            group.append(s)
            used.add(_key(s))
            if len(group) >= 3:
                break
        if not group:
            break
        title_src = group[0]
        title_txt = shorten(clean_sentence(title_src), 78, ell=False).rstrip(" .;") or ("关键结果" if zh else "Key evidence")
        bl = [short_bullet(s, 110) for s in group[1:3]]
        add("result", title_txt, bl,
            [{"type": "quote", "page": 1, "quote": best_quote(title_src),
              "locator": (result_sec or {}).get("heading", "Results")}])

    # ---------------- Discussion / limitations ----------------
    d_pool = disc_prose or concl_prose or abs_prose[-2:] or all_prose[-2:]
    d_fresh = [s for s in d_pool if _key(s) not in used] or d_pool
    interp = (best_matched(d_fresh, [r"significantly faster", r"can be trained", r"we (?:presented|proposed|show|demonstrat|find|conclude)",
                               r"suggest", r"indicat", r"imply", r"demonstrat", r"show that", r"reveal",
                               r"highlight", r"support", r"consistent with", r"excited", r"future",
                               r"these (?:results|findings)", r"our (?:results|findings)",
                               r"表明", r"说明", r"提示", r"支持", r"一致"]) or [None])[0]
    limits = (best_matched(d_fresh, [r"future work", r"plan to", r"next step", r"limitation", r"limited", r"caveat",
                               r"constraint", r"cannot", r"can't", r"not (?:possible|able|address|capture)",
                               r"however", r"further", r"remain", r"extend", r"apply (?:them|it) to",
                               r"尚未", r"局限", r"不足", r"未来", r"进一步", r"然而"]) or [None])[0]
    limits2 = None
    for s in best_matched(d_fresh, [r"plan to", r"extend", r"investigate", r"future work", r"another research",
                              r"next (?:step|version)", r"apply (?:them|it) to", r"further",
                              r"进一步", r"未来", r"后续"], avoid=[r"^we are excited"], k=3, ranked=True):
        if limits is None or _key(s) != _key(limits):
            limits2 = s
            break
    d_title_src = interp or (d_fresh[0] if d_fresh else None) or first_abs
    d_title = shorten(clean_sentence(d_title_src), 78, ell=False).rstrip(" .;") or ("讨论：含义、局限与下一步" if zh else "Discussion: meaning, limits, next steps")
    used.add(_key(d_title_src))
    d_bullets = []
    for cand in (limits, limits2):
        if cand and _key(cand) != _key(d_title_src):
            dedupe_add(d_bullets, used, cand)
    for s in d_pool + abs_prose[-2:]:
        if len(d_bullets) >= 2:
            break
        if _key(s) != _key(d_title_src):
            dedupe_add(d_bullets, used, s)
    if not d_bullets and d_pool:
        d_bullets = [d_pool[-1]]
    d_ev = [{"type": "quote", "page": (discuss_sec or concl_sec or {}).get("page", paper.get("pages", 1)),
             "quote": best_quote(limits or interp or d_title_src),
             "locator": (discuss_sec or concl_sec or {}).get("heading", "Discussion")}]
    add("discussion", d_title, d_bullets[:3], d_ev)

    # ---------------- Conclusion ----------------
    c_pool = concl_prose or abs_prose[-2:] or all_prose[-2:]
    c_find_pool = [s for s in (list(c_pool) + list(abs_prose)) if _key(s) not in used]
    if not c_find_pool:
        c_find_pool = list(c_pool)
    c_main = (best_matched(c_find_pool, [r"we (?:show|demonstrat|find|found|conclude|propose|present|introduce)",
                               r"our (?:model|method|approach|framework) (?:achieves|outperforms|reaches)",
                               r"\d+\.\d+ ?bleu", r"in (?:this|our) (?:paper|study|work)", r"overall",
                               r"in summary", r"these results", r"state[- ]of[- ]the[- ]art",
                               r"本文", r"结论", r"综上", r"表明", r"发现", r"提出"]) or [None])[0]
    if c_main is None and c_pool:
        c_main = c_pool[0]
    c_title = shorten(clean_sentence(c_main or first_abs), 78, ell=False).rstrip(" .;") or ("结论" if zh else "Conclusion")
    used.add(_key(c_main or ""))
    c_bullets = []
    for s in c_pool:
        if len(c_bullets) >= 2:
            break
        if c_main and _key(s) == _key(c_main):
            continue
        dedupe_add(c_bullets, used, s)
    if len(c_bullets) < 2:
        for s in (abs_prose[-2:] + all_prose[-2:]):
            if len(c_bullets) >= 2:
                break
            if c_main and _key(s) == _key(c_main):
                continue
            dedupe_add(c_bullets, used, s)
    add("conclusion", c_title, c_bullets[:3],
        [{"type": "quote", "page": (concl_sec or {}).get("page", paper.get("pages", 1)),
          "quote": best_quote(c_main or first_abs),
          "locator": (concl_sec or {}).get("heading", "Conclusion")}])

    # trim slides beyond target: drop trailing result slides first, keep bookends
    while len(slides) > target:
        idxs = [i for i, x in enumerate(slides) if x["role"] == "result"]
        if idxs:
            slides.pop(idxs[-1])
        else:
            for role in ("discussion", "conclusion", "method", "background"):
                ridx = [i for i, x in enumerate(slides) if x["role"] == role]
                if ridx:
                    slides.pop(ridx[-1])
                    break
            else:
                slides.pop(-1)

    # ---------------- finalize: ids, pages, notes ----------------
    def _page_for(quote, fallback):
        nq = norm_text(quote)
        if nq:
            for pt in paper.get("page_texts") or []:
                if nq in norm_text(pt.get("text", "")):
                    return pt.get("page", fallback)
            for cap in paper.get("captions") or []:
                if nq in norm_text(cap.get("text", "")):
                    return cap.get("page", fallback)
        return fallback

    for i, s in enumerate(slides):
        s["id"] = "S%d" % (i + 1)
        s.setdefault("visual", None)
        s["evidence"] = [e for e in s.get("evidence", []) if e.get("quote")]
        for e in s["evidence"]:
            e["page"] = _page_for(e.get("quote"), e.get("page") or 1)

    total = len(slides)
    for i, s in enumerate(slides):
        s["notes"] = stage_notes(s, i, total, zh)
        if len(s["notes"]) < 24:
            s["notes"] = s["notes"] + (" 说明本页证据与页码。" if zh else " Point to the evidence and its page.")

    plan = {
        "schema": "paper2deck.plan.v1",
        "language": "zh" if zh else "en",
        "title": title,
        "subtitle": subtitle,
        "audience": c.get("audience") or ("科研组会 / 学术汇报" if zh else "Academic seminar"),
        "duration_min": c.get("duration_min") or max(5, len(slides) * 2),
        "slide_target": target,
        "source_pdf": paper.get("source_pdf"),
        "slides": slides,
        "risks": [],
        "draft": True,
        "auto_generated": True,
    }
    return plan


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default=os.environ.get("PPT_SKILL_WORK", "/app/work"))
    ap.add_argument("--slides", type=int, default=None)
    args = ap.parse_args()
    paper = read_json(os.path.join(args.work, "paper.json"))
    inv = read_json(os.path.join(args.work, "inventory.json"), default={})
    if not paper:
        print("NO_PAPER_JSON: run extract_paper.py first")
        sys.exit(2)
    plan = make_plan(paper, inv, args.slides)
    write_json(os.path.join(args.work, "slides_plan.json"), plan)
    print("PLAN_DRAFT: %d slides (target=%d) -> work/slides_plan.json" % (
        len(plan["slides"]), plan["slide_target"]))
    for s in plan["slides"]:
        nv = (s.get("visual") or {}).get("ref") or "-"
        print("  %-3s %-11s %-8s %s" % (s["id"], s["role"], nv, s["title"][:56]))


if __name__ == "__main__":
    main()
