#!/usr/bin/env python3
"""Step 1: inventory /input — find paper, template, starting deck, constraints.

Usage: python3 scripts/inventory.py --input /input --out /app/work
Writes work/inventory.json and prints a compact summary for the agent.
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (ensure_dir, find_files, now_iso, read_json, sha256_file,
                    strip_ws, write_json)

EXT_KIND = {
    ".pdf": "pdf", ".pptx": "pptx", ".potx": "potx", ".ppt": "ppt",
    ".docx": "docx", ".doc": "doc", ".md": "md", ".txt": "txt",
    ".json": "json", ".yaml": "yaml", ".yml": "yaml", ".csv": "csv",
    ".xlsx": "xlsx", ".xls": "xls", ".png": "image", ".jpg": "image",
    ".jpeg": "image", ".svg": "image", ".tex": "tex", ".bib": "bib",
    ".html": "html", ".htm": "html",
}


def flatten(obj, prefix=""):
    out = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            key = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, (dict, list)):
                out.update(flatten(v, key))
            else:
                out[key] = v
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            key = f"{prefix}[{i}]"
            if isinstance(v, (dict, list)):
                out.update(flatten(v, key))
            else:
                out[key] = v
    else:
        out[prefix] = obj
    return out


def _first(flat, pred):
    for k, v in flat.items():
        if pred(k.lower()):
            if isinstance(v, (str, int, float)) and str(v).strip():
                return v, k
    return None, None


def _int(v):
    try:
        return int(float(v))
    except Exception:
        return None


def extract_constraints(case, task_text):
    """Best-effort extraction of audience / duration / slide limit / language."""
    c = {"audience": None, "duration_min": None, "slide_count": None,
         "language": None, "template_required": None, "source": {}}
    flat = flatten(case or {})
    v, k = _first(flat, lambda s: "audience" in s or "听众" in s or "受众" in s)
    if v is not None:
        c["audience"], c["source"]["audience"] = str(v), k
    v, k = _first(flat, lambda s: any(x in s for x in ("duration", "minutes", "talk_len", "时长")))
    if v is not None and _int(v) is not None:
        c["duration_min"], c["source"]["duration_min"] = _int(v), k
    for k, val in flat.items():
        kl = k.lower()
        if any(x in kl for x in ("slide", "page", "页", "张")):
            if any(x in kl for x in ("count", "max", "limit", "num", "total", "target")):
                iv = _int(val)
                if iv and 2 <= iv <= 60:
                    c["slide_count"], c["source"]["slide_count"] = iv, k
                    break
    v, k = _first(flat, lambda s: "language" in s or "lang" in s or "语言" in s)
    if v is not None:
        lv = str(v).strip().lower()
        if lv in ("zh", "zh-cn", "zh_cn", "cn", "chinese", "中文", "汉语", "中文（简体）", "简体中文") or lv.startswith("zh"):
            lv = "zh"
        elif lv in ("en", "en-us", "en_us", "english", "英文", "英语") or lv.startswith("en"):
            lv = "en"
        c["language"], c["source"]["language"] = lv[:20], k
    v, k = _first(flat, lambda s: "template" in s and any(x in s for x in ("require", "must", "mandatory")))
    if v is not None:
        if isinstance(v, str):
            tv = v.strip().lower() not in ("false", "0", "no", "none", "否", "")
        else:
            tv = bool(v)
        c["template_required"], c["source"]["template_required"] = tv, k

    t = task_text or ""
    if c["slide_count"] is None:
        pats = [
            r"(?:至多|最多|不超过|上限为?|限制为?|共|总计|约)\s*(\d+)\s*(?:页|张|页幻灯片|slides?|pages?)",
            r"(?:at most|max(?:imum)?(?: of)?|no more than|up to|within)\s+(\d+)\s*(?:slides?|pages?)",
            r"(\d+)\s*(?:页|张)\s*(?:以内|之内|上限|左右|为限)",
            r"(\d+)\s*(?:slides?|pages?)\s*(?:max|maximum|limit|\()",
            r"(?:固定|恰好|正好|共需|需要|限定为?)\s*(?:为|共)?\s*(\d+)\s*(?:页|张)",
            r"(?:exactly|fixed at|a total of)\s+(\d+)\s*(?:slides?|pages?)",
            r"slides?\s*[:：=]\s*(\d+)",
        ]
        for p in pats:
            m = re.search(p, t, re.I)
            if m:
                c["slide_count"] = int(m.group(1)); c["source"]["slide_count"] = "task.md regex"; break
    if c["duration_min"] is None:
        m = re.search(r"(\d+)\s*(?:分钟|min(?:ute)?s?)\b", t, re.I)
        if m:
            c["duration_min"] = int(m.group(1)); c["source"]["duration_min"] = "task.md regex"
    if c["language"] is None:
        m = re.search(r"(?:语言|language|slides?\s+in)\s*[:：]?\s*(中文|汉语|zh|chinese|英文|英语|en|english)", t, re.I)
        if m:
            tok = m.group(1).lower()
            c["language"] = "zh" if tok in ("中文", "汉语", "zh", "chinese") else "en"
            c["source"]["language"] = "task.md explicit phrasing"
        else:
            c["language"] = None  # fall back to paper language_hint in draft_plan
    return c


def classify_input(input_dir):
    files = find_files(input_dir)
    items = []
    for p in files:
        rel = os.path.relpath(p, input_dir).replace("\\", "/")
        ext = os.path.splitext(p)[1].lower()
        st = os.stat(p)
        items.append({
            "rel": rel, "path": p, "ext": ext, "kind": EXT_KIND.get(ext, "other"),
            "bytes": st.st_size,
            "sha256": sha256_file(p) if st.st_size <= 80 * 1024 * 1024 else None,
        })

    def _score_paper(it):
        n = it["rel"].lower()
        s = it["bytes"] / 1e6
        if any(x in n for x in ("template", "模板", "theme", "deck", "slides")): s -= 20
        if any(x in n for x in ("paper", "article", "manuscript", "论文", "article")): s += 10
        if it["kind"] != "pdf": s += 0  # still allowed, compare later
        return s

    pdfs = [it for it in items if it["kind"] == "pdf"]
    paper = max(pdfs, key=_score_paper) if pdfs else None
    if paper:
        paper = paper["path"]
    if not paper:
        # allow a text paper as source
        for it in items:
            if it["kind"] in ("md", "txt", "docx", "tex") and it["rel"].lower() != "task.md":
                cat = os.path.join(input_dir, it["rel"])
                if it["kind"] in ("md", "txt", "tex"):
                    paper = cat; break

    pptxs = [it for it in items if it["kind"] == "pptx"]
    unsupported = [it["rel"] for it in items if it["kind"] in ("potx", "ppt")]
    template = starting_deck = None
    for it in pptxs:
        n = it["rel"].lower()
        if ("template" in n or "模板" in n) and template is None:
            template = it["path"]
        elif any(x in n for x in ("start", "initial", "draft", "source", "origin", "existing", "current",
                                   "working", "example", "现有", "初始", "原稿", "起点")):
            if starting_deck is None:
                starting_deck = it["path"]
    remaining = [it for it in pptxs if it["path"] not in (template, starting_deck)]
    if remaining:
        if template is None:
            template = remaining[0]["path"]
        elif starting_deck is None:
            starting_deck = remaining[-1]["path"]

    return items, paper, template, starting_deck, unsupported


def build(input_dir, work_dir):
    ensure_dir(work_dir)
    case = read_json(os.path.join(input_dir, "case.json"), default={})
    task_md = os.path.join(input_dir, "task.md")
    task_text = ""
    if os.path.isfile(task_md):
        with open(task_md, "r", encoding="utf-8", errors="replace") as fh:
            task_text = fh.read()
    items, paper, template, starting_deck, unsupported = classify_input(input_dir)
    constraints = extract_constraints(case, task_text)
    inv = {
        "created_at": now_iso(),
        "input_dir": os.path.abspath(input_dir),
        "unsupported_inputs": unsupported,
        "files": items,
        "paper": paper,
        "template": template,
        "starting_deck": starting_deck,
        "case": case,
        "task_excerpt": task_text[:1500],
        "constraints": constraints,
    }
    write_json(os.path.join(work_dir, "inventory.json"), inv)
    return inv


def summary(inv):
    lines = []
    c = inv["constraints"]
    lines.append("INVENTORY: %d files | paper=%s | template=%s | starting_deck=%s" % (
        len(inv["files"]), os.path.basename(inv["paper"] or "-"),
        os.path.basename(inv["template"] or "-"), os.path.basename(inv["starting_deck"] or "-")))
    lines.append("CONSTRAINTS: slide_count=%s duration_min=%s audience=%s language=%s" % (
        c.get("slide_count"), c.get("duration_min"), c.get("audience"), c.get("language")))
    for it in inv["files"][:20]:
        lines.append("  [%s] %s (%d KB)" % (it["kind"], it["rel"], it["bytes"] // 1024))
    if len(inv["files"]) > 20:
        lines.append("  ... %d more files (see work/inventory.json)" % (len(inv["files"]) - 20))
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=os.environ.get("PPT_SKILL_INPUT", "/input"))
    ap.add_argument("--out", default=os.environ.get("PPT_SKILL_WORK", "/app/work"))
    args = ap.parse_args()
    inv = build(args.input, args.out)
    print(summary(inv))


if __name__ == "__main__":
    main()
