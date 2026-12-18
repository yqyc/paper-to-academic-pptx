#!/usr/bin/env python3
"""Step 6: honesty gate — verify outputs against the plan / paper / contract.

Usage: python3 scripts/selfcheck.py --out /app/output --work /app/work
Prints PASS/FAIL lines; exit 0 only when no hard failure remains.
"""
import argparse
import json
import os
import re
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ensure_dir, norm_text, now_iso, read_json, strip_ws, write_json

BAD_STRINGS = ["lorem ipsum", "todo:", "[todo", "tbd", "placeholder text", "insert title here"]


def extract_required_fields(case):
    out = []
    keys = {"output_contract", "outputs_contract", "required_outputs", "required_fields", "output_fields"}

    def add_item(it):
        if isinstance(it, str):
            out.append(it)
        elif isinstance(it, dict):
            for k in ("name", "field", "key", "id", "path", "property"):
                if isinstance(it.get(k), str):
                    out.append(it[k])
                    break

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if str(k).lower() in keys:
                    if isinstance(v, dict):
                        out.extend(str(x) for x in v.keys())
                    elif isinstance(v, list):
                        for it in v:
                            add_item(it)
                    elif isinstance(v, str):
                        toks = [x.strip() for x in re.split(r"[,;\n]+", v) if x.strip()]
                        if toks and all(re.match(r"^[A-Za-z0-9_./-]+$", x) for x in toks):
                            out.extend(toks)
                if isinstance(v, (dict, list)):
                    walk(v)
        elif isinstance(o, list):
            for it in o:
                walk(it)

    walk(case)
    seen, res = set(), []
    for x in out:
        if x not in seen and x:
            seen.add(x)
            res.append(x)
    return res


def _open_deck_info(deck_path):
    info = {"zip_ok": False, "opens": False, "slides": [], "error": None}
    try:
        with zipfile.ZipFile(deck_path) as z:
            names = set(z.namelist())
            info["zip_ok"] = "[Content_Types].xml" in names and "ppt/presentation.xml" in names
            info["slide_xml_count"] = len([n for n in names if re.match(r"ppt/slides/slide\d+\.xml$", n)])
    except Exception as e:
        info["error"] = "zip: %s" % e
        return info
    try:
        from pptx import Presentation
        prs = Presentation(deck_path)
        info["opens"] = True
        for s in prs.slides:
            texts, title = [], ""
            for sh in s.shapes:
                try:
                    if sh.has_text_frame and sh.text_frame.text.strip():
                        texts.append(sh.text_frame.text.strip())
                except Exception:
                    pass
                try:
                    if sh == s.shapes.title and sh.has_text_frame:
                        title = sh.text_frame.text.strip()
                except Exception:
                    pass
            notes = ""
            try:
                if s.has_notes_slide and s.notes_slide.notes_text_frame is not None:
                    notes = s.notes_slide.notes_text_frame.text.strip()
            except Exception:
                pass
            info["slides"].append({"text": "\n".join(texts), "title": title, "notes": notes})
    except Exception as e:
        info["error"] = "open: %s" % e
    return info


def run_checks(out_dir, work_dir, patch_result=True):
    checks = []

    def add(name, ok, detail, level="fail"):
        checks.append({"name": name, "ok": bool(ok), "level": level, "detail": str(detail)[:500]})

    plan = read_json(os.path.join(work_dir, "slides_plan.json"), default={}) or {}
    paper = read_json(os.path.join(work_dir, "paper.json"), default={}) or {}
    inv = read_json(os.path.join(work_dir, "inventory.json"), default={}) or {}
    render_log = read_json(os.path.join(work_dir, "render_log.json"), default={}) or {}
    build_log = read_json(os.path.join(work_dir, "build_log.json"), default={}) or {}
    ev = read_json(os.path.join(out_dir, "evidence_map.json"), default={}) or {}
    result = read_json(os.path.join(out_dir, "result.json"), default={}) or {}

    deck_path = os.path.join(out_dir, "deck.pptx")
    add("deck_exists", os.path.isfile(deck_path) and os.path.getsize(deck_path) > 8000,
        "%s (%d bytes)" % (deck_path, os.path.getsize(deck_path) if os.path.isfile(deck_path) else 0))

    info = _open_deck_info(deck_path) if os.path.isfile(deck_path) else {"slides": [], "zip_ok": False, "opens": False}
    add("deck_opens", info.get("opens") and info.get("zip_ok"),
        "zip_ok=%s opens=%s slides=%d error=%s" % (info.get("zip_ok"), info.get("opens"), len(info.get("slides") or []), info.get("error")))

    plan_slides = plan.get("slides") or []
    add("slide_count_matches_plan", len(info.get("slides") or []) == len(plan_slides),
        "deck=%d plan=%d" % (len(info.get("slides") or []), len(plan_slides)))
    if plan.get("draft"):
        add("plan_refined", False, "slides_plan.json is still the auto-draft; rewrite claim titles/notes and set draft=false", level="warn")

    limit = (inv.get("constraints") or {}).get("slide_count")
    if limit:
        add("slide_limit_respected", len(info.get("slides") or []) <= int(limit),
            "deck=%d limit=%d" % (len(info.get("slides") or []), int(limit)))
    else:
        add("slide_limit_respected", True, "no explicit slide limit in case/task", level="warn")

    slides = info.get("slides") or []
    empty_text = [i + 1 for i, s in enumerate(slides) if not s["text"].strip()]
    add("every_slide_has_text", not empty_text, "empty slides: %s" % (empty_text or "none"))

    no_notes = [i + 1 for i, s in enumerate(slides) if len(s["notes"].strip()) < 20]
    add("every_slide_has_notes", not no_notes, "slides missing substantive notes: %s" % (no_notes or "none"))

    ev_slides = ev.get("slides") or []
    ev_missing = [r.get("slide_index") for r in ev_slides if not r.get("sources")]
    add("evidence_coverage", len(ev_slides) == len(plan_slides) and not ev_missing,
        "evidence rows=%d/%d slides_without_sources=%s" % (len(ev_slides), len(plan_slides), ev_missing or "none"))

    summ = ev.get("summary") or {}
    unver = ev.get("unverified") or []
    add("quotes_verified", summ.get("quotes_unverified", 1) == 0 and summ.get("quotes_total", 0) > 0,
        "verified=%s/%s unverified=%s sample=%s" % (
            summ.get("quotes_verified"), summ.get("quotes_total"), summ.get("quotes_unverified"),
            json.dumps(unver[:2], ensure_ascii=False)[:260]))
    n_checked = summ.get("numbers_checked", 0)
    n_ok = summ.get("numbers_verified", 0)
    u_checked = summ.get("units_checked", 0)
    u_ok = summ.get("units_verified", 0)
    unanch = []
    for r in ev.get("slides") or []:
        for x in ((r.get("numbers") or {}).get("unanchored") or []):
            unanch.append("S%s:%s" % (r.get("slide_index"), x.get("token")))
    add("numbers_traced", n_checked == n_ok,
        "numbers=%s/%s units=%s/%s unanchored=%s" % (n_ok, n_checked, u_ok, u_checked, unanch[:6] or "none"),
        level="warn")

    refs_bad = []
    cap_refs = {c.get("ref") for c in (paper.get("captions") or [])}
    for i, s in enumerate(plan_slides):
        v = s.get("visual") or {}
        if not v:
            continue
        p = v.get("image")
        if p:
            if not os.path.isfile(p if os.path.isabs(p) else os.path.join(work_dir, p)):
                refs_bad.append("S%d: image not found %s" % (i + 1, p))
        ref = v.get("ref")
        if ref:
            if not cap_refs:
                refs_bad.append("S%d: visual ref %r but paper has no caption metadata" % (i + 1, ref))
            elif ref not in cap_refs:
                refs_bad.append("S%d: visual ref %r not in paper captions" % (i + 1, ref))
    add("visuals_resolve", not refs_bad, "; ".join(refs_bad[:4]) or "ok")

    bad_hits = []
    for i, s in enumerate(slides):
        low = (s["text"] + " " + s["notes"]).lower()
        for b in BAD_STRINGS:
            if b in low:
                bad_hits.append("S%d:%s" % (i + 1, b))
    add("no_placeholder_text", not bad_hits, bad_hits[:5] or "none")

    png_n = render_log.get("png_count", 0)
    pdf_ok = bool(render_log.get("pdf")) and os.path.isfile(render_log.get("pdf") or "")
    if pdf_ok or png_n:
        add("preview_rendered", True, "pdf=%s png=%d" % (os.path.basename(render_log.get("pdf") or "-"), png_n))
    else:
        add("preview_rendered", False,
            "renderer unavailable: %s" % ("; ".join(render_log.get("warnings") or [])[:260]), level="warn")

    add("result_json_present", bool(result) and "case_id" in result and result.get("status") in ("success", "partial", "failed"),
        "status=%s case_id=%s" % (result.get("status"), result.get("case_id")))

    req = extract_required_fields((inv.get("case") or {}))
    if req:
        missing = [k for k in req if k not in result]
        add("output_contract_fields", not missing, "required=%s missing=%s" % (req, missing))
    else:
        add("output_contract_fields", True, "no explicit output_contract key; default schema used", level="warn")

    fails = [c for c in checks if not c["ok"] and c["level"] == "fail"]
    warns = [c for c in checks if not c["ok"] and c["level"] == "warn"]

    report = {"checked_at": now_iso(), "passed": not fails, "failures": len(fails), "warnings": len(warns),
              "checks": checks}
    write_json(os.path.join(work_dir, "selfcheck.json"), report)

    if patch_result and result:
        try:
            result["checks"] = {"passed": not fails, "failures": [c["name"] for c in fails],
                                "warnings": [c["name"] for c in warns],
                                "items": [{"name": c["name"], "ok": c["ok"], "level": c["level"], "detail": c["detail"]} for c in checks]}
            lim = result.setdefault("limitations", [])
            for c in warns:
                note = "selfcheck warn: %s — %s" % (c["name"], c["detail"])
                if note not in lim:
                    lim.append(note)
            if fails and result.get("status") == "success":
                result["status"] = "partial"
            result.setdefault("uncertainty", [])
            write_json(os.path.join(out_dir, "result.json"), result)
        except Exception:
            pass
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.environ.get("PPT_SKILL_OUT", "/app/output"))
    ap.add_argument("--work", default=os.environ.get("PPT_SKILL_WORK", "/app/work"))
    args = ap.parse_args()
    rep = run_checks(args.out, args.work)
    for c in rep["checks"]:
        tag = "OK  " if c["ok"] else ("FAIL" if c["level"] == "fail" else "WARN")
        print("[%s] %-26s %s" % (tag, c["name"], c["detail"]))
    print("SELFCHECK: %s (failures=%d warnings=%d)" % ("PASS" if rep["passed"] else "FAIL", rep["failures"], rep["warnings"]))
    sys.exit(0 if rep["passed"] else 1)


if __name__ == "__main__":
    main()
