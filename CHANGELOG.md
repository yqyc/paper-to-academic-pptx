# CHANGELOG

## v1.5 (2026-12-19)

- Expected input problems raise `PaperInputError` (`scripts/common.py`): encrypted PDF and
  scanned/no-text PDF fail with `status=failed`, an actionable hint in `limitations`, and no
  traceback; text/PDF shorter than the thresholds is rejected the same way.
- Plan edit tracking: `work/slides_plan.draft.json` snapshot is written before any edit;
  `result.plan_edits` reports edited pages/titles/bullets/notes (`_plan_edits` in `run_skill.py`).
- Build history and change log: `changes[]` has `plan` / `build` / `render` entries;
  `work/build_history.json` keeps the last 20 builds; `timestamps` includes
  `started_at`, `built_at`, `finished_at`, `elapsed_s`.
- Renderer robustness (`scripts/render_preview.py`): preview directory is cleaned of stale
  `slide-*.png` before rendering; a page-count mismatch adds a warning; PNG-only fallback when
  the dsoffice convert step fails.
- Draft text quality (`scripts/draft_plan.py`): clause-boundary trimming (no ellipsis,
  trailing function words stripped); speaker notes follow slide role and no longer echo the
  title.
- Gain metrics (`scripts/gain_report.py`): `human_fix_pages`, `human_fix_rate`,
  `selfcheck_passed`, `e2e_elapsed_s` in baseline/skill/compare rows; refreshed
  `BASELINE_REPORT.md`, `evidence/gain_summary.json`.
- New evidence files: `INNOVATION.md`, `RUBRIC_MAP.md`, `VERIFICATION.md`, `DEFECT_LOG.md`,
  `evidence/ablation.json`, `examples/gold_case/` (text-only one-click reproducible case:/n  `paper.txt` + `make_template.py` generates the template locally, expected outputs included),
  `LICENSE.md`, `CHANGELOG.md`.
- Package ships UTF-8 text files only (platform rule); binary sample inputs are generated locally
  by scripts instead of being bundled.

## v1.4 (2026-12-19)

- dsoffice renderer discovery (DeepSeek Harness LibreOffice Kit CLI) ahead of legacy
  office-renderer / soffice; renderer chain recorded in `rendering.attempts`.
- Extra `_map_contract_field` aliases for output-contract fields.
- `gain_report.py` (`baseline` / `metrics` / `compare`) and `BASELINE_REPORT.md`.

## v1.3 and earlier

- Initial bundle: `inventory.py`, `extract_paper.py`, `draft_plan.py`, `build_deck.py`,
  `render_preview.py`, `selfcheck.py`, `run_skill.py` + template/starting-deck modes.
