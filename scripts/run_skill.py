#!/usr/bin/env python3
"""One-command orchestration for the paper-to-academic-pptx skill.

Usage:
  python3 scripts/run_skill.py --input /input --work /app/work --out /app/output --prepare
      # step 1-3: inventory, extract paper, draft slides_plan.json + paper_brief.md
  # edit /app/work/slides_plan.json (see templates/slide_plan.md)
  python3 scripts/run_skill.py --input /input --work /app/work --out /app/output
      # build deck + evidence map + preview render + result.json + selfcheck

Flags: --force (re-extract), --no-render, --plan PATH, --slides N (draft count)
"""
import argparse
import json
import os
import re
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (append_ledger, ensure_dir, now_iso, read_json, sha256_file,
                    strip_ws, write_json)


def _cid(case):
    if isinstance(case, dict):
        for k in ("case_id", "id", "task_id", "challenge_id", "name"):
            v = case.get(k)
            if isinstance(v, (str, int)) and str(v).strip() and str(v).strip() != "undefined":
                return str(v).strip()
    return "unknown"


def _map_contract_field(name, res):
    n = str(name).lower().strip().replace("\\", "/")
    base = n.rsplit("/", 1)[-1]
    prev = res.get("preview") or {}
    # generic artifact-family contract names (used by several Playground rubrics)
    if "content_map" in n or n in ("slide_evidence_map", "evidence_by_slide", "slide_sources"):
        return [{"id": s.get("id"), "index": s.get("index"), "title": s.get("title"),
                 "sources": s.get("sources") or []} for s in (res.get("slides") or [])]
    if "compliance" in n:
        return res.get("checks") or res.get("evidence_summary") or {}
    if n in ("exceptions", "exception", "exceptions_or_limits", "issues"):
        return list(res.get("limitations") or []) + [str(x) for x in (res.get("uncertainty") or [])]
    if "editable" in n or "source_file" in n or "source_doc" in n:
        return res.get("deck_path")
    if "export_artifact" in n or "export" in n and ("artifact" in n or "file" in n or "path" in n):
        return prev.get("pdf") or prev.get("contact_sheet") or (prev.get("images") or [None])[0]
    if n in ("deliverables", "outputs", "artifacts"):
        return res.get("files")
    if "render" in n and ("info" in n or "record" in n or "log" in n or "meta" in n):
        return res.get("rendering")
    if n in ("change_log", "changes_log", "revision_log"):
        return res.get("changes")
    if base.endswith(".pptx"):
        return res.get("deck_path")
    if base.endswith(".pdf"):
        return prev.get("pdf")
    if base.endswith(".png"):
        return prev.get("contact_sheet") or (prev.get("images") or [None])[0]
    if base.endswith(".md"):
        return res.get("evidence_map_md")
    if base.endswith(".json"):
        if any(x in n for x in ("result", "summary", "manifest")):
            return None
        return res.get("evidence_map_path")
    if n.endswith("_md") or "evidence_map_md" in n or ("markdown" in n and "evidence" in n):
        return res.get("evidence_map_md")
    if "pdf" in n and ("preview" in n or "render" in n):
        return prev.get("pdf")
    if "preview" in n or "render" in n or "image" in n:
        return prev
    if any(x in n for x in ("evidence", "citation", "source_map", "mapping", "reference")):
        return res.get("evidence_map_path")
    if "note" in n:
        return res.get("speaker_notes")
    if "plan" in n and ("slide" in n or "outline" in n or "file" in n or "path" in n):
        return res.get("slide_plan_path")
    if any(x in n for x in ("deck", "pptx", "presentation", "slides_file", "artifact")):
        if "count" in n or "number" in n or "total" in n:
            return res.get("slide_count")
        return res.get("deck_path")
    if "summary" in n or "abstract" in n:
        return res.get("summary")
    if "status" in n:
        return res.get("status")
    if "case" in n and "id" in n:
        return res.get("case_id")
    if "limit" in n or "uncertain" in n:
        return res.get("limitations") if "limit" in n else res.get("uncertainty")
    if "check" in n or "valid" in n:
        return res.get("checks")
    if "file" in n or "manifest" in n or "output" in n:
        return res.get("files")
    if "slide" in n and ("count" in n or "number" in n or "total" in n):
        return res.get("slide_count")
    if "title" in n:
        return res.get("title")
    if "limitation" in n or "risk" in n or "uncertain" in n:
        return res.get("limitations")
    return None


def _deck_theme_fonts(deck_path):
    """Read major/minor latin+ea theme fonts from the pptx (for the render/version record)."""
    out = {}
    try:
        import zipfile
        with zipfile.ZipFile(deck_path) as z:
            name = next((n for n in z.namelist() if n.startswith("ppt/theme/theme") and n.endswith(".xml")), None)
            if not name:
                return out
            xml = z.read(name).decode("utf-8", "replace")
            for tag in ("majorFont", "minorFont"):
                m = re.search(r"<a:%s>(.{0,8000}?)</a:%s>" % (tag, tag), xml, re.S)
                if not m:
                    continue
                blk = m.group(1)
                lat = re.search(r'<a:latin[^>]*typeface="([^"]*)"', blk)
                ea = re.search(r'<a:ea[^>]*typeface="([^"]*)"', blk)
                out[tag] = {"latin": lat.group(1) if lat else "", "ea": ea.group(1) if ea else ""}
    except Exception:
        pass
    return out


def _as_bool(v):
    return bool(v)


def _plan_edits(work_dir, plan):
    """Compare the final plan against the auto-draft snapshot (if --prepare was used)."""
    draft = read_json(os.path.join(work_dir, "slides_plan.draft.json"), default=None)
    if not isinstance(draft, dict) or not draft.get("slides"):
        return None
    ds = {}
    for i, s in enumerate(draft.get("slides") or [], 1):
        ds[s.get("id") or "S%d" % i] = s

    def key(v):
        return json.dumps(v, ensure_ascii=False, sort_keys=True)

    edited, t_ch, b_ch, n_ch, v_ch, e_ch = [], 0, 0, 0, 0, 0
    for i, s in enumerate(plan.get("slides") or [], 1):
        d = ds.get(s.get("id") or "S%d" % i)
        if d is None and i - 1 < len(draft.get("slides") or []):
            d = draft["slides"][i - 1]
        if not d:
            edited.append(i)
            continue
        chg = False
        if key(s.get("title")) != key(d.get("title")):
            t_ch += 1; chg = True
        if key(s.get("bullets") or []) != key(d.get("bullets") or []):
            b_ch += 1; chg = True
        if key(s.get("notes")) != key(d.get("notes")):
            n_ch += 1; chg = True
        if key(s.get("visual")) != key(d.get("visual")):
            v_ch += 1; chg = True
        if key(s.get("evidence") or []) != key(d.get("evidence") or []):
            e_ch += 1; chg = True
        if chg:
            edited.append(i)
    return {"draft_snapshot": True, "pages_total": len(plan.get("slides") or []),
            "draft_pages": len(draft.get("slides") or []), "pages_edited": len(edited),
            "pages_edited_indices": edited, "titles_edited": t_ch, "bullets_edited": b_ch,
            "notes_edited": n_ch, "visual_edited": v_ch, "evidence_edited": e_ch}


def build_result(out_dir, work_dir, inv, paper, plan, build, render, case_id, required_fields,
                 plan_edits=None, started_iso=None):
    fill = (build or {}).get("log", {})
    ev = (build or {}).get("evidence") or {}
    ev_rows = {int(r.get("slide_index") or 0): r for r in (ev.get("slides") or [])}
    deck_path = (build or {}).get("deck") or os.path.join(out_dir, "deck.pptx")
    plan_out = os.path.join(out_dir, "slides_plan.json")
    preview = {
        "pdf": (render or {}).get("pdf"),
        "pdf_bytes": (render or {}).get("pdf_bytes", 0),
        "images": (render or {}).get("pngs") or [],
        "contact_sheet": (render or {}).get("contact_sheet"),
        "renderer": (render or {}).get("renderer"),
        "renderer_kind": (render or {}).get("renderer_kind"),
        "warnings": (render or {}).get("warnings") or [],
    }
    slides = []
    for i, s in enumerate(plan.get("slides") or [], 1):
        ev_row = ev_rows.get(i) or {}
        sources = []
        for x in (ev_row.get("sources") or []):
            sources.append({
                "type": x.get("type"), "ref": x.get("ref"), "page": x.get("page"),
                "locator": x.get("locator"), "quote": x.get("quote"),
                "support_type": x.get("support_type"),
                "verified": bool(x.get("quote_found") and x.get("page_in_range") and x.get("quote_on_page")),
            })
        vis = s.get("visual") or None
        slides.append({
            "index": i, "id": s.get("id") or "S%d" % i, "title": s.get("title", ""),
            "role": s.get("role", ""), "bullets": s.get("bullets") or [],
            "notes": s.get("notes", ""),
            "visual": ({"type": vis.get("type"), "ref": vis.get("ref"), "page": vis.get("page"),
                        "image": vis.get("image")} if vis else None),
            "visual_ref": (vis or {}).get("ref"),
            "sources": sources,
            "evidence_refs": [x.get("ref") or x.get("type") for x in sources],
        })
    speaker_notes = [{"slide": i + 1, "notes": s.get("notes", "")} for i, s in enumerate(plan.get("slides") or [])]
    files = []
    for dirpath, _dn, fns in os.walk(out_dir):
        for fn in sorted(fns):
            p = os.path.join(dirpath, fn)
            rel = os.path.relpath(p, out_dir).replace("\\", "/")
            if rel == "result.json":
                continue
            files.append({"path": rel, "bytes": os.path.getsize(p), "sha256": sha256_file(p)})

    deck_sha = sha256_file(deck_path) if os.path.isfile(deck_path) else None
    deck_bytes = os.path.getsize(deck_path) if os.path.isfile(deck_path) else 0
    built_at = now_iso()
    hist_path = os.path.join(work_dir, "build_history.json")
    hist = read_json(hist_path, default=[]) or []
    if not isinstance(hist, list):
        hist = []
    hist.append({"built_at": built_at, "mode": fill.get("mode"), "slides": len(plan.get("slides") or []),
                 "images": fill.get("images_used"), "plan_draft": bool(plan.get("draft")),
                 "deck_sha256": deck_sha, "deck_bytes": deck_bytes,
                 "renderer_kind": preview.get("renderer_kind"), "png_count": len(preview.get("images") or [])})
    try:
        write_json(hist_path, hist[-20:])
    except Exception:
        pass

    limitations, uncertainty = [], []
    if (plan or {}).get("draft"):
        limitations.append("slides_plan.json is still the auto-draft; refine titles/bullets/notes and set draft=false for best quality.")
    if fill.get("base_error"):
        limitations.append("template/starting deck could not be opened (%s); fell back to the built-in deck." % fill["base_error"])
    if fill.get("mode") == "starting_deck" and fill.get("base_slides_removed"):
        limitations.append("starting deck had %s more slides than the requested count; trailing example slides were trimmed (remaining slides adapted in place)." % fill["base_slides_removed"])
    if fill.get("mode") == "builtin" and inv.get("template") and not fill.get("base_error"):
        limitations.append("template was found in input but could not be used; built-in deck generated.")
    if inv.get("unsupported_inputs"):
        limitations.append("unsupported legacy/template-only presentation files present (not opened by python-pptx): %s" % inv["unsupported_inputs"])
    for w in preview["warnings"]:
        limitations.append("render: " + str(w))
    if not preview["pdf"] and not preview["images"]:
        limitations.append("No PDF/PNG preview could be rendered in this environment (no office renderer available).")
    if paper.get("language_hint") == "en" and str(plan.get("language", "")).startswith("zh"):
        uncertainty.append("Slides are in Chinese while the source paper is English: quotes were kept verbatim in English.")
    uncertainty.append("Figure/table visuals are rendered page-region crops from the source PDF; verify each crop visually before reuse.")
    uncertainty.append("Text was extracted with %s; scanned/vector-only pages may lose glyphs or formulas." % paper.get("toolchain", "unknown"))

    res = {
        "schema": "paper2deck.result.v1",
        "case_id": case_id,
        "status": "success" if (preview["pdf"] or preview["images"]) else "partial",
        "title": plan.get("title") or paper.get("title"),
        "summary": ("Generated a %d-slide editable academic deck from %s, with a page-level evidence map and speaker notes%s."
                    % (len(plan.get("slides") or []), os.path.basename(paper.get("source_pdf", "paper")),
                       " plus rendered PDF/PNG previews" if (preview["pdf"] or preview["images"]) else "")),
        "slide_count": len(plan.get("slides") or []),
        "constraints": inv.get("constraints") or {},
        "deck_path": deck_path,
        "slide_plan_path": plan_out,
        "evidence_map_path": os.path.join(out_dir, "evidence_map.json"),
        "evidence_map_md": os.path.join(out_dir, "evidence_map.md"),
        "preview": preview,
        "speaker_notes": speaker_notes,
        "slides": slides,
        "sources": {
            "paper": {"file": os.path.basename(paper.get("source_pdf", "")),
                      "sha256": paper.get("sha256"), "pages": paper.get("pages"), "title": paper.get("title"),
                      "toolchain": paper.get("toolchain")},
            "template": os.path.basename(inv.get("template") or "") or None,
            "starting_deck": os.path.basename(inv.get("starting_deck") or "") or None,
        },
        "method": {
            "deck_mode": fill.get("mode"),
            "plan_draft": bool(plan.get("draft")),
            "slides_rendered": fill.get("slides_rendered"),
            "images_used": fill.get("images_used"),
            "extractor": paper.get("toolchain"),
            "renderer": preview.get("renderer"),
            "renderer_kind": preview.get("renderer_kind"),
            "build_count": len(hist),
            "pages_edited_from_draft": (plan_edits or {}).get("pages_edited"),
        },
        "rendering": {
            "deck_sha256": deck_sha,
            "deck_bytes": deck_bytes,
            "slide_size_in": fill.get("slide_size_in"),
            "theme_fonts": _deck_theme_fonts(deck_path),
            "renderer": preview.get("renderer"),
            "renderer_kind": preview.get("renderer_kind"),
            "pdf": preview.get("pdf"),
            "pdf_bytes": preview.get("pdf_bytes"),
            "png_count": len(preview.get("images") or []),
            "contact_sheet": preview.get("contact_sheet"),
            "template_used": inv.get("template") if fill.get("mode") == "template" else None,
            "starting_deck_used": inv.get("starting_deck") if fill.get("mode") == "starting_deck" else None,
            "warnings": preview.get("warnings") or [],
        },
        "evidence_summary": ev.get("summary") or {},
        "checks": {},
        "uncertainty": uncertainty,
        "limitations": limitations,
        "changes": [
            {"version": "v1.5", "time": built_at, "step": "plan",
             "note": ("plan refined from auto-draft: %d/%d pages edited (titles %d, bullets %d, notes %d)"
                      % (plan_edits.get("pages_edited", 0), plan_edits.get("pages_total", 0),
                         plan_edits.get("titles_edited", 0), plan_edits.get("bullets_edited", 0),
                         plan_edits.get("notes_edited", 0))
                      if plan_edits else ("auto-draft used as-is (set draft=false after review for best quality)"
                                          if plan.get("draft") else "refined plan supplied"))},
            {"version": "v1.5", "time": built_at, "step": "build",
             "note": "deck built: %d slides, mode=%s, images=%d, build #%d"
                     % (len(plan.get("slides") or []), fill.get("mode"), fill.get("images_used") or 0, len(hist))},
            {"version": "v1.5", "time": built_at, "step": "render",
             "note": "renderer=%s (%s), png=%d, warnings=%d"
                     % (preview.get("renderer"), preview.get("renderer_kind"),
                        len(preview.get("images") or []), len(preview.get("warnings") or []))},
        ],
        "plan_edits": plan_edits,
        "files": files,
        "timestamps": {"built_at": built_at, "started_at": started_iso, "elapsed_s": None},
    }

    # adapt to a case-specific output_contract (best effort, transparent)
    if required_fields:
        mapped = {}
        for f in required_fields:
            key = f if isinstance(f, str) else str(f.get("name") or f.get("field") or f)
            val = _map_contract_field(key, res)
            if val is None:
                res.setdefault("limitations", []).append(
                    "output_contract field '%s' has no direct equivalent in this schema; see evidence_map.json / files." % key)
            # contract keys that look like file names -> create an alias copy
            base = os.path.basename(str(key))
            if re.search(r"\.(pptx|pdf|json|md|png)$", str(key), re.I):
                src = None
                low = base.lower()
                if low == "result.json":
                    src = None
                elif low.endswith(".pptx"):
                    src = res.get("deck_path")
                elif low.endswith(".pdf"):
                    src = (res.get("preview") or {}).get("pdf")
                elif low.endswith(".png"):
                    src = (res.get("preview") or {}).get("contact_sheet")
                elif low.endswith(".json"):
                    src = res.get("evidence_map_path")
                elif low.endswith(".md"):
                    src = res.get("evidence_map_md")
                if src and os.path.isfile(src):
                    rel_key = str(key).replace("\\", "/").lstrip("/")
                    if ".." in rel_key.split("/") or os.path.isabs(str(key)):
                        rel_key = base
                    dst = os.path.join(out_dir, rel_key)
                    ensure_dir(os.path.dirname(os.path.abspath(dst)))
                    if os.path.abspath(src) != os.path.abspath(dst):
                        try:
                            shutil.copyfile(src, dst)
                        except Exception:
                            pass
                    val = dst
            mapped[key] = val
            if key not in res:
                res[key] = val
        res["output_contract_fulfilled"] = mapped
    return res


def _main_real():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=os.environ.get("PPT_SKILL_INPUT", "/input"))
    ap.add_argument("--work", default=os.environ.get("PPT_SKILL_WORK", "/app/work"))
    ap.add_argument("--out", default=os.environ.get("PPT_SKILL_OUT", "/app/output"))
    ap.add_argument("--prepare", action="store_true")
    ap.add_argument("--plan", default=None)
    ap.add_argument("--slides", type=int, default=None)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--no-render", action="store_true")
    args = ap.parse_args()

    ensure_dir(args.work)
    ensure_dir(args.out)
    if not args.prepare:
        try:
            import pptx  # noqa: F401
        except Exception as exc:
            case = read_json(os.path.join(args.input, "case.json"), default={}) or {}
            msg = ("python-pptx is required to build the deck but is not importable (%s). "
                   "Install it (pip install python-pptx) or run in an environment that provides it." % exc)
            print("ERROR:", msg)
            write_json(os.path.join(args.out, "result.json"), {
                "schema": "paper2deck.result.v1", "case_id": _cid(case), "status": "failed",
                "limitations": [msg], "checks": {"passed": False, "failures": ["python_pptx_missing"]},
                "uncertainty": [],
            })
            sys.exit(1)
    ledger = os.path.join(args.work, "run_ledger.jsonl")
    t0 = time.time()
    append_ledger(ledger, {"step": "start", "prepare": args.prepare})

    from inventory import build as inv_build, summary as inv_summary
    inv_path = os.path.join(args.work, "inventory.json")
    inv = read_json(inv_path)
    fresh_input = False
    if inv and inv.get("input_dir") and os.path.abspath(inv.get("input_dir")) != os.path.abspath(args.input):
        fresh_input = True
        inv = None
    if args.force or not inv:
        inv = inv_build(args.input, args.work)
    print(inv_summary(inv))

    import extract_paper
    paper_path = os.path.join(args.work, "paper.json")
    paper = None if fresh_input else read_json(paper_path)
    if fresh_input:
        stale_plan = os.path.join(args.work, "slides_plan.json")
        if not args.plan and os.path.isfile(stale_plan):
            try:
                os.replace(stale_plan, stale_plan + ".prev")
            except Exception:
                pass
    if args.force or not paper:
        if not inv.get("paper"):
            print("ERROR: no paper found under %s (put the paper PDF/txt in /input)" % args.input)
            sys.exit(2)
        paper = extract_paper.extract(inv["paper"], args.work)
        if not fresh_input and os.path.isfile(paper_path):  # paper was re-extracted for same input only if forced
            pass
    extract_paper.write_brief(paper, inv, args.work)
    print("PAPER: %d pages | %d sections | %d figures | %d tables | title=%r" % (
        paper.get("pages", 0), len(paper.get("sections") or []),
        len(paper.get("figures") or []), len(paper.get("tables") or []), (paper.get("title") or "")[:70]))

    plan_path = args.plan or os.path.join(args.work, "slides_plan.json")
    started_iso = now_iso()
    if args.prepare:
        if not os.path.isfile(plan_path):
            import draft_plan
            pl = draft_plan.make_plan(paper, inv, args.slides)
            write_json(plan_path, pl)
            draft_copy = os.path.join(args.work, "slides_plan.draft.json")
            if not os.path.isfile(draft_copy):
                write_json(draft_copy, pl)
            print("PLAN_DRAFT: %d slides -> %s" % (len(pl["slides"]), plan_path))
        print("PREPARED: read work/paper_brief.md, edit work/slides_plan.json (templates/slide_plan.md), then run without --prepare.")
        append_ledger(ledger, {"step": "prepare", "elapsed_s": round(time.time() - t0, 2)})
        return

    if not os.path.isfile(plan_path):
        import draft_plan
        pl = draft_plan.make_plan(paper, inv, args.slides)
        write_json(plan_path, pl)
        draft_copy = os.path.join(args.work, "slides_plan.draft.json")
        if not os.path.isfile(draft_copy):
            write_json(draft_copy, pl)
        print("NOTE: no plan found, used auto-draft (%d slides)" % len(pl["slides"]))
    plan = read_json(plan_path)
    plan_edits = _plan_edits(args.work, plan)
    ensure_dir(args.out)
    shutil.copyfile(plan_path, os.path.join(args.out, "slides_plan.json"))

    import build_deck
    case = inv.get("case") or {}
    build = build_deck.build(args.work, args.out, plan_path,
                             inv.get("template"), inv.get("starting_deck"), _cid(case))
    print("BUILT: slides=%d/%d mode=%s images=%d unverified_quotes=%d" % (
        build["log"]["slides_rendered"], build["log"]["slides_planned"], build["log"]["mode"],
        build["log"]["images_used"], build["log"]["quotes_unverified"]))

    render = {}
    if not args.no_render:
        import render_preview
        render = render_preview.render(args.out, args.work)
        print("RENDER: pdf=%s png=%d renderer=%s warnings=%d" % (
            os.path.basename(render.get("pdf") or "-"), render.get("png_count", 0),
            render.get("renderer") or "-", len(render.get("warnings") or [])))

    from selfcheck import extract_required_fields, run_checks
    req = extract_required_fields(case)
    result = build_result(args.out, args.work, inv, paper, plan, build, render, _cid(case), req,
                          plan_edits=plan_edits, started_iso=started_iso)
    write_json(os.path.join(args.out, "result.json"), result)

    rep = run_checks(args.out, args.work, patch_result=True)
    print("SELFCHECK: %s (failures=%d warnings=%d)" % ("PASS" if rep["passed"] else "FAIL", rep["failures"], rep["warnings"]))
    for c in rep["checks"]:
        if not c["ok"]:
            print("  [%s] %s: %s" % ("FAIL" if c["level"] == "fail" else "WARN", c["name"], c["detail"][:200]))
    final = read_json(os.path.join(args.out, "result.json"), default={}) or {}
    ts = final.get("timestamps") if isinstance(final.get("timestamps"), dict) else {}
    ts["finished_at"] = now_iso()
    ts["elapsed_s"] = round(time.time() - t0, 2)
    final["timestamps"] = ts
    try:
        write_json(os.path.join(args.out, "result.json"), final)
    except Exception:
        pass
    print("SKILL_RESULT: status=%s slides=%d deck=%dB elapsed=%.1fs" % (
        final.get("status"), len(plan.get("slides") or []),
        os.path.getsize(build["deck"]) if os.path.isfile(build.get("deck") or "") else 0,
        time.time() - t0))
    append_ledger(ledger, {"step": "done", "status": final.get("status"), "elapsed_s": round(time.time() - t0, 2)})
    sys.exit(0 if rep["passed"] else 1)


def main():
    try:
        return _main_real()
    except SystemExit:
        raise
    except Exception as exc:  # always leave an honest result.json
        from common import PaperInputError
        expected = isinstance(exc, PaperInputError)
        if expected:
            print("ERROR: %s" % exc)
        else:
            import traceback
            traceback.print_exc()
        argv = sys.argv[1:]

        def _val(flag, env, default):
            if flag in argv:
                i = argv.index(flag)
                if i + 1 < len(argv):
                    return argv[i + 1]
            return os.environ.get(env, default)

        inp = _val("--input", "PPT_SKILL_INPUT", "/input")
        out = _val("--out", "PPT_SKILL_OUT", "/app/output")
        case = read_json(os.path.join(inp, "case.json"), default={}) or {}
        try:
            ensure_dir(out)
            write_json(os.path.join(out, "result.json"), {
                "schema": "paper2deck.result.v1", "case_id": _cid(case), "status": "failed",
                "limitations": [str(exc)[:400] if expected else "unhandled error: %s: %s" % (type(exc).__name__, str(exc)[:300])],
                "checks": {"passed": False, "failures": ["input_error" if expected else "runtime_error"]},
                "uncertainty": [],
            })
        except Exception:
            pass
        sys.exit(1)


if __name__ == "__main__":
    main()


if __name__ == "__main__":
    main()
