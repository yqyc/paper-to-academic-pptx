#!/usr/bin/env python3
"""Measurable gain evidence: naive no-skill baseline vs Skill output, same inputs and metric code.

Usage:
  python3 scripts/gain_report.py baseline --input /input --out /app/work/baseline
  python3 scripts/gain_report.py metrics  --out /app/output --work /app/work -o /app/work/gain_skill.json
  python3 scripts/gain_report.py metrics  --out /app/work/baseline --work /app/work/baseline -o /app/work/gain_baseline.json
  python3 scripts/gain_report.py compare  /app/work/gain_baseline.json /app/work/gain_skill.json -o /app/output/gain.json

The baseline is a reproducible *naive* no-Skill procedure (section-by-section verbatim text dump,
topic-label titles, built-in blank deck, no template, no evidence map, no speaker notes). It is a
local contrast reference, NOT the platform's base-Agent run; the platform generates its own whiteboard.
All numbers come from files on disk; nothing is hand-written.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ensure_dir, now_iso, read_json, strip_ws, write_json


def _sentences(text):
    text = re.sub(r"\s+", " ", text or "").strip()
    return [x.strip() for x in re.split(r"(?<=[.!?。！？])\s+", text) if len(x.strip()) > 20]


def cmd_baseline(args):
    """Naive no-Skill deck: section paragraphs pasted onto built-in slides, topic-label titles."""
    from pptx import Presentation
    from pptx.util import Inches, Pt
    import extract_paper
    import inventory

    inp = os.path.abspath(args.input)
    out_dir = os.path.abspath(args.out)
    work = os.path.abspath(args.work or os.path.join(out_dir, "_work"))
    ensure_dir(out_dir)
    ensure_dir(work)
    inv = inventory.build(inp, work) or {}
    cons = inv.get("constraints") or {}
    case = inv.get("case") or {}
    case_id = case.get("case_id") or case.get("id") or "unknown"
    paper_path = inv.get("paper") if isinstance(inv.get("paper"), str) else (inv.get("paper") or {}).get("path")
    paper = {}
    if paper_path:
        try:
            paper = extract_paper.extract(paper_path, work) or {}
        except Exception as exc:
            print("baseline extract failed:", exc)
    limit = cons.get("slide_count") or 10
    title = paper.get("title") or "Paper Summary"
    sections = [s for s in (paper.get("sections") or []) if len(strip_ws(s.get("text", ""))) >= 200]

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    s0 = prs.slides.add_slide(prs.slide_layouts[0])
    s0.shapes.title.text = title
    s0.placeholders[1].text = "Paper summary"
    made = 1
    made_slides = []
    for i, sec in enumerate(sections):
        if made >= limit:
            break
        s = prs.slides.add_slide(prs.slide_layouts[1])
        head = strip_ws(sec.get("heading") or "") or "Section %d" % (i + 1)
        s.shapes.title.text = head[:60]
        body = s.placeholders[1].text_frame
        body.clear()
        sents = _sentences(sec.get("text", ""))
        chunks = [x[:230] for x in sents[:3]] or [strip_ws(sec.get("text", ""))[:300]]
        for j, b in enumerate(chunks):
            p = body.paragraphs[0] if j == 0 else body.add_paragraph()
            p.text = b
            p.level = 0
            for r in p.runs:
                r.font.size = Pt(14)
        made += 1
        made_slides.append({"index": made, "role": "content", "title": head[:60],
                            "bullets": chunks, "notes": "", "sources": []})
    deck = os.path.join(out_dir, "deck.pptx")
    prs.save(deck)
    write_json(os.path.join(out_dir, "result.json"), {
        "schema": "naive.baseline.v1",
        "case_id": case_id,
        "status": "ok",
        "deck_path": deck,
        "slide_count": made,
        "slides": made_slides,
        "limitations": ["naive no-Skill baseline: verbatim section text, topic-label titles, built-in layout, "
                        "no template/starting-deck handling, no evidence map, no speaker notes, no preview"],
    })
    print("BASELINE: slides=%d deck=%s" % (made, deck))


def _find_preview_files(out_dir):
    pdir = os.path.join(out_dir, "preview")
    pdf = None
    pngs = 0
    if os.path.isdir(pdir):
        for f in os.listdir(pdir):
            low = f.lower()
            if low.endswith(".pdf") and os.path.getsize(os.path.join(pdir, f)) > 0:
                pdf = os.path.join(pdir, f)
            if low.startswith("slide") and low.endswith(".png"):
                pngs += 1
    return pdf, pngs


def compute_metrics(out_dir, work_dir):
    out_dir = os.path.abspath(out_dir)
    work_dir = os.path.abspath(work_dir or out_dir)
    res = read_json(os.path.join(out_dir, "result.json"), default={}) or {}
    work_res = read_json(os.path.join(work_dir, "result.json"), default={}) or {}
    if not res.get("slides") and work_res:
        res = work_res
    ev = read_json(os.path.join(out_dir, "evidence_map.json"), default={}) or {}
    if not ev.get("slides"):
        alt = read_json(os.path.join(work_dir, "evidence_map.json"), default={}) or {}
        if alt.get("slides"):
            ev = alt
    b = read_json(os.path.join(work_dir, "build_log.json"), default={}) or {}
    plan = read_json(os.path.join(work_dir, "slides_plan.json"), default={}) or {}
    inv = read_json(os.path.join(work_dir, "inventory.json"), default={}) or {}
    cons = inv.get("constraints") or res.get("constraints") or {}
    slides = res.get("slides") or []
    n_slides = len(slides) or int(res.get("slide_count") or 0)

    def _src_ok(x):
        if x.get("verified") is True:
            return True
        if x.get("verified") is False:
            return False
        if x.get("quote_found") is not None:
            return bool(x.get("quote_found")) and x.get("page_in_range") is not False and x.get("quote_on_page") is not False
        return bool(x.get("quote")) and not x.get("unverified")

    # evidence / quote / number audit (from evidence_map rows when present, else from result slides)
    rows = ev.get("slides") or []
    src_total = src_ok = 0
    slides_with_source = 0
    notes_ok = notes_distinct = 0
    bullet_lens = []
    bullet_counts = []
    ev_good_by_slide = [False] * n_slides
    for ri, r in enumerate(rows):
        ss = r.get("sources") or []
        good = [x for x in ss if _src_ok(x)]
        if good:
            slides_with_source += 1
            if ri < n_slides:
                ev_good_by_slide[ri] = True
        src_total += len(ss)
        src_ok += len(good)
    if not rows and slides:
        for ri, s in enumerate(slides):
            ss = s.get("sources") or []
            good = [x for x in ss if _src_ok(x)]
            if good:
                slides_with_source += 1
                if ri < n_slides:
                    ev_good_by_slide[ri] = True
            src_total += len(ss)
            src_ok += len(good)
    summ = {}
    if isinstance(ev.get("summary"), dict):
        summ = ev["summary"]
    if not summ:
        summ = res.get("evidence_summary") or {}
    q_tot = summ.get("quotes_total", src_total)
    q_ok = summ.get("quotes_verified", src_ok)
    n_checked = summ.get("numbers_checked", 0)
    n_ok = summ.get("numbers_verified", 0)
    u_checked = summ.get("units_checked", 0)
    u_ok = summ.get("units_verified", 0)

    quotes = res.get("slides") or []
    plan_slides = plan.get("slides") or []
    note_good_by_slide = [False] * n_slides
    for i in range(n_slides):
        sr = quotes[i] if i < len(quotes) else {}
        pr = plan_slides[i] if i < len(plan_slides) else {}
        title = sr.get("title") or pr.get("title") or ""
        bl = sr.get("bullets") if sr.get("bullets") is not None else (pr.get("bullets") or [])
        bl = [str(x) for x in (bl or [])]
        notes = sr.get("notes") if sr.get("notes") is not None else (pr.get("notes") or "")
        notes = str(notes or "")
        if len(strip_ws(notes)) >= 20:
            notes_ok += 1
            note_good_by_slide[i] = True
            page_txt = " ".join([title] + bl).lower()
            if strip_ws(notes).lower() not in page_txt:
                notes_distinct += 1
        if bl:
            bullet_counts.append(len(bl))
            bullet_lens += [len(x) for x in bl]
    human_fix_pages = sum(1 for i in range(n_slides) if not (ev_good_by_slide[i] and note_good_by_slide[i]))
    selfcheck = read_json(os.path.join(work_dir, "selfcheck.json"), default=None)
    if not isinstance(selfcheck, dict):
        selfcheck = read_json(os.path.join(out_dir, "selfcheck.json"), default=None)
    selfcheck_passed = selfcheck.get("passed") if isinstance(selfcheck, dict) else None
    elapsed = 0.0
    ledger = os.path.join(work_dir, "run_ledger.jsonl")
    if os.path.isfile(ledger):
        try:
            with open(ledger, "r", encoding="utf-8") as fh:
                for ln in fh:
                    if not ln.strip():
                        continue
                    e = json.loads(ln)
                    if e.get("step") in ("prepare", "done") and isinstance(e.get("elapsed_s"), (int, float)):
                        elapsed += float(e["elapsed_s"])
        except Exception:
            pass
    deck_path = os.path.join(out_dir, "deck.pptx")
    pdf, png_n = _find_preview_files(out_dir)
    mode = b.get("mode") or (res.get("method") or {}).get("deck_mode")
    has_tpl = bool(inv.get("template"))
    has_sd = bool(inv.get("starting_deck"))
    contract_keys = ["case_id", "status", "slides", "sources"]
    m = {
        "measured_at": now_iso(),
        "out_dir": out_dir,
        "slide_count": n_slides,
        "slide_limit": cons.get("slide_count"),
        "slide_limit_ok": (cons.get("slide_count") is None or n_slides <= int(cons.get("slide_count") or 10 ** 6)),
        "deck_bytes": os.path.getsize(deck_path) if os.path.isfile(deck_path) else 0,
        "evidence_coverage": round(slides_with_source / n_slides, 3) if n_slides else 0.0,
        "quotes_total": q_tot, "quotes_verified": q_ok,
        "quote_verified_rate": round((q_ok / q_tot), 3) if q_tot else 0.0,
        "numbers_checked": n_checked, "numbers_verified": n_ok,
        "numbers_traced_rate": round(n_ok / n_checked, 3) if n_checked else None,
        "units_checked": u_checked, "units_verified": u_ok,
        "notes_coverage": round(notes_ok / n_slides, 3) if n_slides else 0.0,
        "notes_distinct_rate": round(notes_distinct / notes_ok, 3) if notes_ok else 0.0,
        "mean_bullets_per_slide": round(sum(bullet_counts) / len(bullet_counts), 2) if bullet_counts else 0.0,
        "mean_bullet_chars": round(sum(bullet_lens) / len(bullet_lens), 1) if bullet_lens else 0.0,
        "long_bullet_rate": round(sum(1 for x in bullet_lens if x > 130) / len(bullet_lens), 3) if bullet_lens else 0.0,
        "template_present": has_tpl or has_sd,
        "deck_mode": mode or "naive-builtin",
        "template_or_starting_deck_preserved": bool(mode in ("template", "starting_deck")),
        "contract_keys_present": [k for k in contract_keys if k in res],
        "preview_rendered": bool(pdf or png_n),
        "preview_png_count": png_n,
        "rendering_record": bool(res.get("rendering")),
        "human_fix_pages": human_fix_pages,
        "human_fix_rate": round(human_fix_pages / n_slides, 3) if n_slides else 0.0,
        "selfcheck_passed": selfcheck_passed,
        "e2e_elapsed_s": round(elapsed, 2) if elapsed > 0 else None,
    }
    return m


def cmd_metrics(args):
    m = compute_metrics(args.out, args.work)
    if args.out_json:
        write_json(args.out_json, m)
    print(json.dumps(m, ensure_ascii=False, indent=2))


def cmd_compare(args):
    base = read_json(os.path.abspath(args.base), default={}) or {}
    skill = read_json(os.path.abspath(args.skill), default={}) or {}
    rows = [
        ("evidence_coverage", "slides with verified evidence / all slides"),
        ("quote_verified_rate", "quotes verified verbatim on the stated page"),
        ("numbers_traced_rate", "on-slide numbers traceable to the paper"),
        ("notes_coverage", "slides with substantive speaker notes"),
        ("notes_distinct_rate", "notes that add beyond page text"),
        ("mean_bullet_chars", "avg bullet length (chars, shorter is denser)"),
        ("long_bullet_rate", "share of bullets > 130 chars (paragraph pasting)"),
        ("template_or_starting_deck_preserved", "template/starting deck kept"),
        ("preview_rendered", "real PDF/PNG preview rendered"),
        ("rendering_record", "rendering/version record written"),
        ("slide_limit_ok", "slide count within constraint"),
        ("human_fix_pages", "pages still needing manual fixes (evidence+notes gate)"),
        ("human_fix_rate", "share of pages needing manual fixes"),
        ("selfcheck_passed", "independent selfcheck gate passed"),
        ("e2e_elapsed_s", "end-to-end script time incl. prepare (seconds)"),
    ]
    table = []
    for k, desc in rows:
        bv = base.get(k)
        sv = skill.get(k)
        table.append({"metric": k, "meaning": desc, "baseline": bv, "skill": sv,
                      "delta": (round(sv - bv, 3) if isinstance(sv, (int, float)) and isinstance(bv, (int, float)) else None)})
    out = {"compared_at": now_iso(), "baseline": base, "skill": skill, "table": table}
    lines = ["| metric | meaning | baseline | skill |", "|---|---|---|---|"]
    for r in table:
        lines.append("| %s | %s | %s | %s |" % (r["metric"], r["meaning"], r["baseline"], r["skill"]))
    md = "\n".join(lines) + "\n"
    if args.out:
        write_json(args.out, out)
    if args.md:
        with open(args.md, "w", encoding="utf-8") as fh:
            fh.write(md)
    print(md)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("baseline")
    b.add_argument("--input", required=True)
    b.add_argument("--out", required=True)
    b.add_argument("--work", default=None)
    m = sub.add_parser("metrics")
    m.add_argument("--out", required=True)
    m.add_argument("--work", default=None)
    m.add_argument("-o", "--out-json", default=None)
    c = sub.add_parser("compare")
    c.add_argument("base")
    c.add_argument("skill")
    c.add_argument("-o", "--out", default=None)
    c.add_argument("--md", default=None)
    args = ap.parse_args()
    if args.cmd == "baseline":
        cmd_baseline(args)
    elif args.cmd == "metrics":
        cmd_metrics(args)
    else:
        cmd_compare(args)


if __name__ == "__main__":
    main()
