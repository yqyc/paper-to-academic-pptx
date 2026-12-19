# result.json schema (paper2deck.result.v1)

Written to `/app/output/result.json` by `run_skill.py`. All paths are absolute
(`/app/output/...`) so the evaluator can find deliverables without guessing.

Top-level keys:
- `case_id` — copied from `/input/case.json` (`case_id`/`id`/`task_id`), else `unknown`.
- `status` — `success` (deck + previews built, selfcheck passed), `partial` (usable deck,
  but e.g. no renderer / selfcheck warning), or `failed` (expected input problem such as an
  encrypted or scanned paper: `limitations[0]` carries the actionable message and
  `checks.failures` contains `input_error`, exit code 1, no traceback; see `PaperInputError`
  in `scripts/common.py`).
- `summary` — one-paragraph description of what was produced.
- `deck_path` — editable `.pptx`, built from the case template/starting deck when present.
- `slide_count` — number of rendered slides.
- `slide_plan_path` — copy of the plan used for a reproducible rebuild.
- `evidence_map_path` / `evidence_map_md` — page-level evidence map (JSON + readable MD).
- `preview` — `{pdf, pdf_bytes, images[], contact_sheet, renderer, renderer_kind, warnings[]}` real renders.
  Stale `slide-*.png`/contact sheets from earlier runs in the preview dir are removed before rendering.
- `speaker_notes` — per-slide notes (also stored as notes pages in the pptx); no title echo.
- `slides` — per-slide summary: index, id, title, role, bullets, notes, visual{type,ref,page,image},
  visual_ref, sources[{type,ref,page,locator,quote,support_type,verified}], evidence_refs.
- `rendering` — version record for the delivered deck: `deck_sha256`, `deck_bytes`,
  `slide_size_in`, `theme_fonts` (major/minor latin+ea), `renderer`, `renderer_kind`
  (dsoffice/office-renderer/libreoffice/null), `pdf`, `pdf_bytes`, `png_count`, `contact_sheet`,
  `template_used`, `starting_deck_used`, `attempts[]`, `warnings[]` (dsoffice = DeepSeek
  Harness LibreOffice Kit CLI: `convert --input --output` + `render --input --output-dir`
  PNG tiles + manifest; missingFonts surfaced in warnings when reported; PNG-only fallback when
  convert fails; page-count mismatch between PNGs and slides adds a warning).
- `changes` — human-readable change log of this build, three steps: `plan` (auto-draft as-is,
  or `plan refined from auto-draft: N/M pages edited (titles a, bullets b, notes c)`),
  `build` (`deck built: N slides, mode=?, images=?, build #K`), `render`
  (`renderer=? (kind), png=?, warnings=?`). History of the last 20 builds is appended to
  `work/build_history.json` (`{built_at,mode,slides,images,plan_draft,deck_sha256,deck_bytes,renderer_kind,png_count}`).
- `plan_edits` — diff between the auto-draft snapshot (`work/slides_plan.draft.json`, written
  every run before any edit) and the final plan: `{draft_snapshot, pages_total, draft_pages,
  pages_edited, pages_edited_indices[], titles_edited, bullets_edited, notes_edited,
  visual_edited, evidence_edited}`; null when no snapshot exists.
- `timestamps` — `{built_at, started_at, finished_at, elapsed_s}` end-to-end wall time of the run.
- Gain metrics: `scripts/gain_report.py metrics --out /app/output --work /app/work
  -o /app/output/gain.json` writes measured evidence coverage (quotes/numbers/units),
  `human_fix_pages` / `human_fix_rate` (slides needing manual evidence/notes repair),
  `selfcheck_passed`, `shots` (evidence coverage), quote/numbers verification rates, bullet
  length (`mean_bullet_chars`, `long_bullet_rate`), notes coverage, template/starting-deck
  preservation and preview status; `gain_report.py compare` puts a naive no-Skill baseline and
  this Skill side by side on identical inputs and metrics, including `e2e_elapsed_s`
  (aggregated `elapsed_s` from the work ledger) — see `BASELINE_REPORT.md` and
  `evidence/gain_summary.json`.
- `sources` — paper (file, sha256, pages, toolchain), template, starting_deck.
- `method` — extractor, deck_mode (template/starting_deck/builtin), renderer_kind, plan_draft flag,
  `build_count` (number of recorded builds of this deck), `pages_edited_from_draft`, counts.
- `evidence_summary` — totals: slides, quotes_total, quotes_verified, quotes_unverified,
  support_types{direct,supporting,context}, numbers_checked, numbers_verified, units_checked,
  units_verified (numbers/units audit of on-slide text against the paper).
- `checks` — result of `selfcheck.py` (pass/fail per check + details).
- `uncertainty`, `limitations` — honest notes (scanned pages, crop caveats, missing renderer,
  draft plan, unmapped output_contract fields, encrypted/scanned input reason).
- `files` — manifest (path, bytes, sha256).

Related package files: `VERIFICATION.md` (positive/negative matrix), `DEFECT_LOG.md`
(defect log D01–D16), `INNOVATION.md` (capability deltas + ablation, `evidence/ablation.json`),
`RUBRIC_MAP.md` (rubric → files), `examples/gold_case/` (small one-click reproducible case
with `expected_plan.json`, `expected_evidence_map.json`, `expected_result.json`).

Contract adaptation:
If `/input/case.json` declares `output_contract` / `required_fields`, every field name is
ensured at top level via `output_contract_fulfilled` (best-effort mapping to deck / evidence /
preview / notes / summary / status); unmapped fields are set to null and written to
`limitations` instead of being silently dropped.
