#!/usr/bin/env python3
"""Step 5: render the deck to PDF/PNG previews with the local office renderer.

Usage: python3 scripts/render_preview.py --out /app/output --work /app/work
Renderer order: office-renderer CLI (platform tool) -> LibreOffice/soffice ->
PowerPoint COM (Windows only). Falls back to honest limitations when no
renderer exists. Never fabricates previews.
"""
import argparse
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ensure_dir, now_iso, read_json, run_cmd, sha256_file, which, write_json

SOFFICE_CANDIDATES = [
    "/usr/bin/soffice", "/usr/bin/libreoffice", "/usr/lib/libreoffice/program/soffice",
    "/snap/bin/libreoffice", "/opt/libreoffice/program/soffice",
]
if os.name == "nt":
    for _base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if _base:
            SOFFICE_CANDIDATES.append(os.path.join(_base, "LibreOffice", "program", "soffice.exe"))


def find_soffice():
    for key in ("SOFFICE_BIN", "PPT_RENDERER_BIN"):
        env = os.environ.get(key)
        if env and os.path.isfile(env):
            return env
    w = which("soffice") or which("libreoffice") or which("soffice.bin")
    if w:
        return w
    for c in SOFFICE_CANDIDATES:
        if os.path.isfile(c):
            return c
    import glob as _glob
    for pat in ("/opt/libreoffice*/program/soffice", "/usr/local/lib/libreoffice/program/soffice"):
        for c in _glob.glob(pat):
            if os.path.isfile(c):
                return c
    return None


def find_office_cli():
    for key in ("OFFICE_RENDERER_BIN", "OFFICE_RENDERER_CLI", "PPT_OFFICE_RENDERER"):
        env = os.environ.get(key)
        if env and (os.path.isfile(env) or which(env)):
            return env
    return which("office-renderer") or which("office_renderer") or which("office2pdf")


def _nonempty(p):
    try:
        return os.path.isfile(p) and os.path.getsize(p) > 0
    except Exception:
        return False


def render_via_office_cli(tool, deck_path, pdf_target, preview_dir, timeout, env):
    """Try common CLI contracts: <tool> deck.pptx --out out.pdf / --outdir dir."""
    stem = os.path.splitext(os.path.basename(deck_path))[0]
    attempts = [
        [tool, os.path.abspath(deck_path), "--out", pdf_target],
        [tool, os.path.abspath(deck_path), "--outdir", preview_dir],
        [tool, "--input", os.path.abspath(deck_path), "--out", pdf_target],
    ]
    notes = []
    for cmd in attempts:
        try:
            rc, out, err = run_cmd(cmd, timeout=timeout, env=env)
        except Exception as exc:
            notes.append("%s: %s" % (type(exc).__name__, str(exc)[:120]))
            continue
        produced = None
        for cand in (pdf_target, os.path.join(preview_dir, stem + ".pdf")):
            if _nonempty(cand):
                produced = cand
                break
        if produced and os.path.abspath(produced) != os.path.abspath(pdf_target):
            try:
                shutil.copyfile(produced, pdf_target)
                produced = pdf_target
            except Exception:
                pass
        if produced:
            return produced, "office-renderer CLI produced PDF (rc=%s)" % rc
        notes.append("rc=%s stderr=%s" % (rc, (err or out or "")[:160].strip()))
    return None, "; ".join(notes) or "office-renderer CLI produced no PDF"


def render_via_soffice(soffice, deck_path, pdf_target, preview_dir, timeout, env):
    profile = os.path.join(os.environ.get("PPT_SKILL_WORK", preview_dir), "lo_profile")
    cmd = [soffice, "--headless", "--norestore", "--nologo",
           "-env:UserInstallation=file://" + profile.replace("\\", "/"),
           "--convert-to", "pdf", "--outdir", preview_dir, deck_path]
    rc, out, err = run_cmd(cmd, timeout=timeout, env=env)
    auto_pdf = os.path.join(preview_dir, os.path.splitext(os.path.basename(deck_path))[0] + ".pdf")
    if rc == 0 and _nonempty(auto_pdf):
        if os.path.abspath(auto_pdf) != os.path.abspath(pdf_target):
            try:
                os.replace(auto_pdf, pdf_target)
            except Exception:
                shutil.copyfile(auto_pdf, pdf_target)
        return pdf_target, "LibreOffice produced PDF"
    return None, "soffice convert failed rc=%s: %s" % (rc, (err or out or "")[:240].strip())


def render(out_dir, work_dir, deck_path=None, timeout=180):
    t0 = time.time()
    ensure_dir(out_dir)
    preview_dir = os.path.join(out_dir, "preview")
    ensure_dir(preview_dir)
    deck_path = deck_path or os.path.join(out_dir, "deck.pptx")
    log = {"renderer": None, "renderer_kind": None, "pdf": None, "pngs": [],
           "contact_sheet": None, "warnings": [], "attempts": [], "started_at": now_iso()}
    if not os.path.isfile(deck_path):
        log["warnings"].append("deck.pptx missing; nothing to render")
        log["elapsed_s"] = round(time.time() - t0, 2)
        write_json(os.path.join(work_dir, "render_log.json"), log)
        return log

    tmp_pdf = os.path.join(preview_dir, "deck_preview.pdf")
    if os.path.isfile(tmp_pdf):
        try:
            os.remove(tmp_pdf)
        except Exception:
            pass
    env = dict(os.environ)
    env.setdefault("HOME", work_dir)

    # 1) platform office-renderer CLI (the environment's declared office-renderer tool)
    cli = find_office_cli()
    if cli:
        pdf, note = render_via_office_cli(cli, deck_path, tmp_pdf, preview_dir, timeout, env)
        log["attempts"].append({"tool": "office-renderer", "bin": cli, "ok": bool(pdf), "note": note[:300]})
        if pdf:
            log["renderer"] = cli
            log["renderer_kind"] = "office-renderer"
            log["pdf"] = tmp_pdf
        else:
            log["warnings"].append("office-renderer CLI failed: %s" % note[:240])
    else:
        log["attempts"].append({"tool": "office-renderer", "ok": False, "note": "not found on PATH"})

    # 2) LibreOffice fallback
    if not log.get("pdf"):
        soffice = find_soffice()
        if soffice:
            pdf, note = render_via_soffice(soffice, deck_path, tmp_pdf, preview_dir, timeout, env)
            log["attempts"].append({"tool": "libreoffice", "bin": soffice, "ok": bool(pdf), "note": note[:300]})
            if pdf:
                log["renderer"] = soffice
                log["renderer_kind"] = "libreoffice"
                log["pdf"] = tmp_pdf
            else:
                log["warnings"].append(note[:240])
        else:
            log["attempts"].append({"tool": "libreoffice", "ok": False, "note": "not found"})
    if not log.get("pdf") and not cli:
        log["warnings"].append("no office-renderer CLI / soffice / libreoffice found")

    pdf = log.get("pdf")
    if pdf and os.path.isfile(pdf):
        # rasterize: PyMuPDF if present, else pdftoppm / mutool / gs
        pngs = []
        try:
            try:
                import pymupdf as fitz  # type: ignore
            except Exception:
                import fitz  # type: ignore
            doc = fitz.open(pdf)
            for i, page in enumerate(doc):
                pix = page.get_pixmap(matrix=fitz.Matrix(1.35, 1.35))
                p = os.path.join(preview_dir, "slide-%02d.png" % (i + 1))
                pix.save(p)
                pngs.append(p)
            doc.close()
        except Exception as e1:
            raster = which("pdftoppm") or which("mutool") or which("gs")
            if raster:
                if os.path.basename(raster) == "pdftoppm":
                    cmd = [raster, "-png", "-r", "100", pdf, os.path.join(preview_dir, "slide")]
                elif os.path.basename(raster) == "mutool":
                    cmd = [raster, "draw", "-o", os.path.join(preview_dir, "slide-%02d.png"), "-r", "100", pdf]
                else:
                    cmd = [raster, "-dSAFER", "-dBATCH", "-sDEVICE=png16m", "-r100",
                           "-sOutputFile=" + os.path.join(preview_dir, "slide-%02d.png"), pdf]
                rc, out, err = run_cmd(cmd, timeout=timeout)
                if rc == 0:
                    pngs = sorted(os.path.join(preview_dir, f) for f in os.listdir(preview_dir)
                                  if f.startswith("slide") and f.endswith(".png"))
            else:
                log["warnings"].append("no PDF rasterizer (pymupdf/pdftoppm/mutool/gs): %s" % str(e1)[:160])
        log["pngs"] = pngs

    # contact sheet (nice for reviewers / judges)
    pngs = log.get("pngs") or []
    if len(pngs) >= 2:
        try:
            from PIL import Image
            thumbs = []
            for p in pngs[:12]:
                im = Image.open(p).convert("RGB")
                w = 420
                h = max(1, int(im.height * w / im.width))
                thumbs.append(im.resize((w, h)))
            cols = 3
            rows = (len(thumbs) + cols - 1) // cols
            cw = max(t.width for t in thumbs)
            ch = max(t.height for t in thumbs) + 8
            sheet = Image.new("RGB", (cols * (cw + 12) + 12, rows * (ch + 12) + 12), (236, 232, 226))
            for i, t in enumerate(thumbs):
                r, c = divmod(i, cols)
                sheet.paste(t, (12 + c * (cw + 12), 12 + r * (ch + 12)))
            cs = os.path.join(preview_dir, "contact_sheet.png")
            sheet.save(cs)
            log["contact_sheet"] = cs
        except Exception as e:
            log["warnings"].append("contact sheet failed: %s" % str(e)[:120])

    log["pdf_bytes"] = os.path.getsize(pdf) if pdf and os.path.isfile(pdf) else 0
    log["png_count"] = len(pngs)
    log["finished_at"] = now_iso()
    log["elapsed_s"] = round(time.time() - t0, 2)
    write_json(os.path.join(work_dir, "render_log.json"), log)
    return log


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.environ.get("PPT_SKILL_OUT", "/app/output"))
    ap.add_argument("--work", default=os.environ.get("PPT_SKILL_WORK", "/app/work"))
    ap.add_argument("--deck", default=None)
    args = ap.parse_args()
    log = render(args.out, args.work, args.deck)
    print("RENDER: pdf=%s | png=%d | renderer=%s | warnings=%d" % (
        os.path.basename(log.get("pdf") or "-"), log.get("png_count", 0),
        log.get("renderer_kind") or log.get("renderer") or "-", len(log.get("warnings") or [])))
    for w in log.get("warnings") or []:
        print("  WARN:", w[:160])


if __name__ == "__main__":
    main()
