#!/usr/bin/env python3
"""Shared helpers for the paper-to-academic-pptx skill (stdlib only)."""
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys


class PaperInputError(Exception):
    """Expected, user-actionable input problem (encrypted/scanned/empty paper)."""


def now_iso():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def ensure_dir(path):
    if path and not os.path.isdir(path):
        os.makedirs(path, exist_ok=True)
    return path


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path, default=None):
    if not path or not os.path.isfile(path):
        return default
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path, obj):
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
    return path


def norm_text(s):
    """Normalize for quote matching: collapse whitespace, unify quotes/dashes."""
    if not s:
        return ""
    s = str(s)
    trans = {
        "\u00a0": " ", "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
        "\u2013": "-", "\u2014": "-", "\u2212": "-", "\ufb01": "fi", "\ufb02": "fl",
    }
    for k, v in trans.items():
        s = s.replace(k, v)
    s = re.sub(r"-\s*\n\s*", "-", s)          # keep compound hyphens across line breaks
    s = re.sub(r"\s+", " ", s)
    return s.strip().lower()


def strip_ws(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def run_cmd(cmd, timeout=120, cwd=None, env=None):
    """Run command, return (rc, stdout, stderr). Never raises on nonzero."""
    try:
        p = subprocess.run(
            cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=timeout, shell=isinstance(cmd, str),
        )
        out = p.stdout.decode("utf-8", "replace")
        err = p.stderr.decode("utf-8", "replace")
        return p.returncode, out, err
    except FileNotFoundError as e:
        return 127, "", str(e)
    except subprocess.TimeoutExpired:
        return 124, "", "timeout after %ss" % timeout
    except Exception as e:  # pragma: no cover
        return 1, "", str(e)


def which(name, extra=()):
    """Locate an executable without relying on shell PATH only."""
    cands = list(extra)
    for d in os.environ.get("PATH", "").split(os.pathsep):
        if d:
            for ext in ("", ".exe", ".cmd", ".bat"):
                cands.append(os.path.join(d, name + ext))
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


def find_files(root, exts=None, skip_hidden=True):
    out = []
    if not root or not os.path.isdir(root):
        return out
    for dirpath, dirnames, filenames in os.walk(root):
        if skip_hidden:
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for fn in filenames:
            if skip_hidden and fn.startswith("."):
                continue
            p = os.path.join(dirpath, fn)
            if exts and os.path.splitext(fn)[1].lower() not in exts:
                continue
            out.append(p)
    return sorted(out)


def append_ledger(path, event):
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    event = dict(event)
    event.setdefault("time", now_iso())
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(event, ensure_ascii=False) + "\n")
