#!/usr/bin/env python3
"""Step 3 (draft): build a schema-valid baseline slide plan from paper.json.

Usage: python3 scripts/draft_plan.py --work /app/work [--slides N]
Writes work/slides_plan.json. The plan is a STARTING POINT for the agent:
improve titles/bullets/notes and verify quotes before building.
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ensure_dir, norm_text, read_json, strip_ws, write_json


def split_sentences(text):
    t = re.sub(r"\s+", " ", text or "")
    t = re.sub(r"-\s+(?=[a-z])", "", t)
    parts = re.split(r"(?<=[.!?。！？])\s+(?=[A-Z\u4e00-\u9fff(\"'])", t)
    return [p.strip() for p in parts if 20 <= len(p.strip()) <= 420]


def shorten(s, n):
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
    return cut.rstrip(" ,;:，；：") + "…"


def find_section(paper, names, any_kw=None):
    for s in paper["sections"]:
        h = s["heading"].lower()
        if h in names:
            return s
    for s in paper["sections"]:
        h = s["heading"].lower()
        if any_kw and any(k in h for k in any_kw):
            return s
    return None


def section_sentences(paper, sec, limit=12):
    if not sec:
        return []
    return split_sentences(sec["text"])[:limit]


def _quit(s):
    return s.replace("Figure ", "Figure ").replace("Fig. ", "Figure ")


def make_plan(paper, inv, target=None):
    c = inv.get("constraints", {})
    if target is None:
        target = c.get("slide_count") or 10
    target = max(2, min(18, int(target)))
    lang = (c.get("language") or paper.get("language_hint") or "en")
    zh = str(lang).lower().startswith("zh")
    if zh and paper.get("language_hint") == "zh":
        lang = "zh"

    abstract_sec = find_section(paper, {"abstract", "summary", "摘要"}, ["abstract", "摘要"])
    intro_sec = find_section(paper, {"introduction", "background"}, ["introduction", "background", "引言"])
    method_sec = find_section(paper, {"methods", "method", "methodology", "materials and methods", "methods and materials"},
                              ["method", "experimental", "方法"])
    result_sec = find_section(paper, {"results", "results and discussion", "experimental results"},
                              ["result", "结果"])
    discuss_sec = find_section(paper, {"discussion", "discussion and conclusions"}, ["discussion", "讨论"])
    concl_sec = find_section(paper, {"conclusion", "conclusions", "conclusion and future work", "结论"}, ["conclusion", "结论"])

    all_norm = norm_text(paper["text"])

    def valid_quote(q):
        return bool(q) and norm_text(q)[:80] and norm_text(q) in all_norm

    def best_quote(*cands):
        for q in cands:
            q = strip_ws(q)
            if valid_quote(q):
                return q
        # fall back to a verbatim 60-char window from page 1
        p1 = paper["page_texts"][0]["text"] if paper["page_texts"] else ""
        return strip_ws(p1[:80])

    # title slide
    p1_lines = [strip_ws(x) for x in (paper["page_texts"][0]["text"].splitlines() if paper["page_texts"] else []) if strip_ws(x)]
    title = strip_ws(paper["title"])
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

    abs_sents = section_sentences(paper, abstract_sec, 8) or split_sentences(paper["text"])[:6]
    intro_sents = section_sentences(paper, intro_sec, 8)
    method_sents = section_sentences(paper, method_sec, 10) or [s for s in abs_sents if re.search(r"method|we |approach|model|data", s, re.I)][:4]
    result_sents = section_sentences(paper, result_sec, 14) or [s for s in abs_sents if re.search(r"\d|%|increase|higher|lower", s)]
    disc_sents = section_sentences(paper, discuss_sec, 10)
    concl_sents = section_sentences(paper, concl_sec, 8) or abs_sents[-2:]

    first_abs = abs_sents[0] if abs_sents else best_quote(title)
    slides = []

    def add(role, title_, bullets, notes, evidence, visual=None):
        slides.append({
            "id": "S%d" % (len(slides) + 1),
            "role": role,
            "title": strip_ws(title_)[:110],
            "bullets": [shorten(b, 135) for b in bullets if strip_ws(b)][:4],
            "visual": visual,
            "notes": strip_ws(notes),
            "evidence": evidence,
        })

    # S1 title
    add("title", title, [],
        ("开场：说明本文要解决的问题与一句话结论；给出论文标题与出处。" if zh else
         "Open with the question and a one-sentence answer; introduce the paper title and venue."),
        [{"type": "page", "page": 1, "quote": first_abs, "locator": "Abstract"}])
    slides[-1]["subtitle"] = subtitle

    # S2 outline: list the paper's own spine (real section headings, in order)
    skip_heads = ("front matter", "references", "acknowledg", "acknowledgement", "funding",
                  "appendix", "参考文献", "致谢", "附录")
    spine = [x for x in (paper.get("sections") or [])
             if not any(k in (x.get("heading") or "").lower() for k in skip_heads)]
    outline_items = [shorten(x["heading"], 46) for x in spine[:5]]
    if not outline_items:
        outline_items = ["Background", "Methods", "Results", "Conclusion"]
    add("outline", "话路由论文主线决定：问题 → 方法 → 证据 → 结论" if zh else
        "The story: question, method, evidence, conclusion",
        outline_items[:4],
        ("本页给出页序逻辑：为什么先讲方法再讲结果；提示听众每页要抓的主张。" if zh else
         "Explain the page order and the claim each section must land."),
        [{"type": "section", "page": first_abs and 1 or 1, "quote": first_abs, "locator": "Abstract"}])

    # S3 background / question
    bg_bullets = (intro_sents[:2] + abs_sents[:1]) if intro_sents else abs_sents[:3]
    bg_bullets = [b for i, b in enumerate(bg_bullets) if b not in bg_bullets[:i]]
    add("background", "研究背景与核心问题" if zh else "Research gap and question",
        [shorten(b, 135) for b in bg_bullets[:3]],
        ("交代领域背景与未解决问题；指出本文切口。若被问“为什么重要”，引用本页原文定位。" if zh else
         "Set up the gap and this paper's angle; quote the source if asked why it matters."),
        [{"type": "quote", "page": paper["sections"][0]["page"] if paper["sections"] else 1,
          "quote": best_quote(bg_bullets[0] if bg_bullets else first_abs),
          "locator": (intro_sec or abstract_sec or {}).get("heading", "Abstract")}])

    # S4 methods
    m_bullets = method_sents[:3] or abs_sents[1:4]
    m_page = (method_sec or paper["sections"][0] if paper["sections"] else {"page": 1}).get("page", 1)
    add("method", "方法：数据、模型与验证流程" if zh else "Methods: data, model, and validation",
        [shorten(b, 135) for b in m_bullets],
        ("按“数据→方法→评价”顺序讲，只保留理解结果所必需的细节；细节留附录。" if zh else
         "Walk data → method → evaluation; keep only details needed to read the results."),
        [{"type": "quote", "page": m_page, "quote": best_quote(m_bullets[0] if m_bullets else first_abs),
          "locator": (method_sec or {}).get("heading", "Methods")}])

    # Results slides (one main figure/table per slide where possible)
    caps = list(paper["captions"])
    fig_caps = [x for x in caps if x.get("image")] or caps
    n_text_slides = max(0, target - 5 - min(len(fig_caps), 4))
    results_added = 0

    def result_evidence(cap):
        q = best_quote(cap["text"], (cap["text"] or "")[:120])
        return [{"type": "figure" if cap["kind"] == "figure" else "table", "ref": cap["ref"],
                 "page": cap["page"], "quote": q, "locator": cap["ref"]}]

    for cap in fig_caps:
        if results_added >= max(1, target - 6):
            break
        cap_clean = re.sub(r"^\s*(Fig(?:ure)?\.?|Table|图|表)\s*[0-9A-Za-z]+\s*[.:：|]?\s*", "", cap["text"]).strip()
        ttl = shorten(cap_clean.split(". ")[0] if ". " in cap_clean else cap_clean, 62)
        if not ttl or len(ttl) < 6:
            ttl = cap["ref"]
        # find sentence in results mentioning this ref
        m_sent = None
        num = cap["num"]
        tok = r"(table|表)" if cap["kind"] == "table" else r"(figure|fig\.?|图)"
        pat = re.compile(tok + r"\s*%s\b" % re.escape(num), re.I)
        for s in result_sents:
            if pat.search(s):
                m_sent = s
                break
        clean_claim = False
        if m_sent:
            ms = strip_ws(m_sent)
            mm = pat.search(ms)
            if mm and len(ms) <= 220 and mm.start() <= 100 and not re.match(r"^\d+(?:\.\d+)*\s", ms):
                tail_dot = ms.find(".", mm.end())
                if 0 <= tail_dot <= mm.end() + 6:
                    ms = ms[:tail_dot + 1]
                title_txt = shorten(ms, 82)
                clean_claim = True
        if clean_claim:
            bl = [shorten(cap_clean, 135)] if cap_clean else []
            vis_cap = shorten(cap["text"], 190)
        else:
            title_txt = ("%s｜" if zh else "%s | ") % cap["ref"] + ttl
            bl = []
            vis_cap = shorten(cap["text"], 190)
        img = cap.get("image")
        visual = ({"type": "image", "image": img, "ref": cap["ref"],
                   "caption": vis_cap, "page": cap["page"],
                   "takeaway": shorten(m_sent or cap_clean, 100)} if img else None)
        add("result", title_txt,
            bl[:3],
            ("这一页只讲一个结论：%s。读图时先指坐标轴/图例，再给关键数字；不要照读图注。" if zh else
             "One claim per slide: %s. Point to axes/legend, then the key number.") % shorten(m_sent or cap_clean, 70),
            result_evidence(cap), visual=visual)
        results_added += 1

    while results_added < max(1, target - 6) and result_sents:
        i = results_added * 2
        bl = [shorten(s, 135) for s in result_sents[i:i + 3]]
        if not bl:
            break
        rpage = (result_sec or {"page": 1})["page"]
        add("result", ("关键结果 %d" if zh else "Key result %d") % (results_added + 1), bl,
            ("报结果时先给结论再给证据数字；强调与对照/基线的差异。" if zh else
             "State the claim, then the evidence number; contrast against baseline."),
            [{"type": "quote", "page": rpage, "quote": best_quote(bl[0]), "locator": (result_sec or {}).get("heading", "Results")}])
        results_added += 1

    # Discussion / limitations
    lim_sents = [s for s in (disc_sents + concl_sents + abs_sents) if re.search(
        r"limitation|limited|future|further|however|constraint|caveat|尚未|局限|不足|未来|然而", s, re.I)][:3]
    d_bullets = (disc_sents[:3] if disc_sents else concl_sents[:3]) + (lim_sents[:1] if lim_sents else [])
    if not d_bullets:
        d_bullets = abs_sents[-2:]
    d_page = (discuss_sec or concl_sec or {"page": paper["pages"]}).get("page", paper["pages"])
    add("discussion", "讨论：结果意味着什么、边界在哪里" if zh else "Discussion: what it means and where it stops",
        [shorten(b, 135) for b in d_bullets[:3]],
        ("区分作者结论与推测；主动说出局限，并指出哪些后续证据能补齐。" if zh else
         "Separate claims from speculation; name the limitations and what evidence would settle them."),
        [{"type": "quote", "page": d_page, "quote": best_quote(d_bullets[0] if d_bullets else first_abs),
          "locator": (discuss_sec or concl_sec or {}).get("heading", "Discussion")}])

    # Conclusion
    c_bullets = concl_sents[:3] or abs_sents[-2:]
    c_page = (concl_sec or {"page": paper["pages"]}).get("page", paper["pages"])
    add("conclusion", "结论：三条带走的信息" if zh else "Conclusions: three takeaways",
        [shorten(b, 135) for b in c_bullets],
        ("用三句话收束：问题、答案、下一步；停在这一页回答问题。" if zh else
         "Close with question, answer, next step; hold this slide for questions."),
        [{"type": "quote", "page": c_page, "quote": best_quote(c_bullets[0] if c_bullets else first_abs),
          "locator": (concl_sec or {}).get("heading", "Conclusion")}])

    # normalize to target slide count: drop trailing result slides first, keep conclusion
    while len(slides) > target:
        idxs = [i for i, x in enumerate(slides) if x["role"] == "result"]
        if idxs:
            slides.pop(idxs[-1])
        else:
            slides.pop(-1)
    while len(slides) < target and len(slides) < 18:
        # add an extra evidence slide from result sentences if available
        extra = [s for s in result_sents if s]
        idx = len(slides)
        if not extra:
            break
        i = (idx * 2) % max(1, len(extra) - 1)
        bl = [shorten(s, 135) for s in extra[i:i + 2]]
        slides.insert(-1, {
            "id": "", "role": "result",
            "title": ("补充证据：%d" if zh else "Supporting evidence %d") % idx,
            "bullets": bl, "visual": None,
            "notes": ("补充一页证据支撑主结果，避免堆图；强调其与主结论的依赖关系。" if zh else
                      "One supporting evidence page; tie it back to the main claim."),
            "evidence": [{"type": "quote", "page": (result_sec or {"page": 1})["page"],
                          "quote": best_quote(bl[0]), "locator": (result_sec or {}).get("heading", "Results")}],
        })

    def _page_for(quote, fallback):
        nq = norm_text(quote)
        if nq:
            for pt in paper.get("page_texts") or []:
                if nq in norm_text(pt.get("text", "")):
                    return pt.get("page", fallback)
        return fallback

    for i, s in enumerate(slides):
        s["id"] = "S%d" % (i + 1)
        s.setdefault("visual", None)
        s["evidence"] = [e for e in s.get("evidence", []) if e.get("quote")]
        for e in s["evidence"]:
            e["page"] = _page_for(e.get("quote"), e.get("page") or 1)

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
