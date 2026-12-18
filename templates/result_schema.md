# result.json schema (paper2deck.result.v1)

Written to `/app/output/result.json` by `run_skill.py`. All paths are absolute
(`/app/output/...`) so the evaluator can find deliverables without guessing.

Top-level keys:
- `case_id` — copied from `/input/case.json` (`case_id`/`id`/`task_id`), else `unknown`.
- `status` — `success` (deck + previews built, selfcheck passed), `partial` (usable deck,
  but e.g. no renderer / selfcheck warning), or `failed`.
- `summary` — one-paragraph description of what was produced.
- `deck_path` — editable `.pptx`, built from the case template/starting deck when present.
- `slide_count` — number of rendered slides.
- `slide_plan_path` — copy of the plan used for a reproducible rebuild.
- `evidence_map_path` / `evidence_map_md` — page-level evidence map (JSON + readable MD).
- `preview` — `{pdf, images[], contact_sheet, renderer, warnings[]}` real renders.
- `speaker_notes` — per-slide notes (also stored as notes pages in the pptx).
- `slides` — per-slide summary: index, id, title, role, visual_ref, evidence_refs.
- `sources` — paper (file, sha256, pages, toolchain), template, starting_deck.
- `method` — extractor, deck_mode (template/starting_deck/builtin), plan_draft flag, counts.
- `evidence_summary` — totals: slides, quotes_total, quotes_verified, quotes_unverified.
- `checks` — result of `selfcheck.py` (pass/fail per check + details).
- `uncertainty`, `limitations` — honest notes (scanned pages, crop caveats, missing renderer,
  draft plan, unmapped output_contract fields).
- `changes` — version notes; `files` — manifest (path, bytes, sha256).

Contract adaptation:
If `/input/case.json` declares `output_contract` / `required_fields`, every field name is
ensured at top level via `output_contract_fulfilled` (best-effort mapping to deck / evidence /
preview / notes / summary / status); unmapped fields are set to null and written to
`limitations` instead of being silently dropped.
