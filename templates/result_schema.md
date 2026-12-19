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
- `preview` — `{pdf, pdf_bytes, images[], contact_sheet, renderer, renderer_kind, warnings[]}` real renders.
- `speaker_notes` — per-slide notes (also stored as notes pages in the pptx).
- `slides` — per-slide summary: index, id, title, role, bullets, notes, visual{type,ref,page,image},
  visual_ref, sources[{type,ref,page,locator,quote,support_type,verified}], evidence_refs.
- `rendering` — version record for the delivered deck: `deck_sha256`, `deck_bytes`,
  `slide_size_in`, `theme_fonts` (major/minor latin+ea), `renderer`, `renderer_kind`
  (dsoffice/office-renderer/libreoffice/null), `pdf`, `pdf_bytes`, `png_count`, `contact_sheet`,
  `template_used`, `starting_deck_used`, `attempts[]`, `warnings[]` (dsoffice = DeepSeek
  Harness LibreOffice Kit CLI: `convert --input --output` + `render --input --output-dir`
  PNG tiles + manifest; missingFonts surfaced in warnings when reported).
- Gain metrics (optional): `scripts/gain_report.py metrics --out /app/output --work /app/work
  -o /app/output/gain.json` writes measured evidence coverage, quote/numbers verification
  rates, bullet length, notes coverage, template/starting-deck preservation and preview
  status; `gain_report.py compare` puts a naive no-Skill baseline and this Skill side by side
  on identical inputs and metrics (see `BASELINE_REPORT.md`).
- `sources` — paper (file, sha256, pages, toolchain), template, starting_deck.
- `method` — extractor, deck_mode (template/starting_deck/builtin), renderer_kind, plan_draft flag, counts.
- `evidence_summary` — totals: slides, quotes_total, quotes_verified, quotes_unverified,
  support_types{direct,supporting,context}, numbers_checked, numbers_verified, units_checked,
  units_verified (numbers/units audit of on-slide text against the paper).
- `checks` — result of `selfcheck.py` (pass/fail per check + details).
- `uncertainty`, `limitations` — honest notes (scanned pages, crop caveats, missing renderer,
  draft plan, unmapped output_contract fields).
- `changes` — version notes; `files` — manifest (path, bytes, sha256).

Contract adaptation:
If `/input/case.json` declares `output_contract` / `required_fields`, every field name is
ensured at top level via `output_contract_fulfilled` (best-effort mapping to deck / evidence /
preview / notes / summary / status); unmapped fields are set to null and written to
`limitations` instead of being silently dropped.
