# slides_plan.json schema (paper2deck.plan.v1)

One slide = one claim. Fill `/app/work/slides_plan.json`; `build_deck.py` renders it
deterministically and `selfcheck.py` verifies every quote against the paper.

```json
{
  "schema": "paper2deck.plan.v1",
  "language": "zh",
  "title": "paper title",
  "subtitle": "authors / venue / short descriptor",
  "audience": "lab meeting",
  "duration_min": 10,
  "slide_target": 10,
  "slides": [
    {
      "id": "S1",
      "role": "title|outline|background|method|result|discussion|conclusion",
      "title": "claim-style page title (<= 90 chars)",
      "bullets": ["<= 3-4 bullets, each one short sentence/clause with numbers if relevant"],
      "visual": {
        "type": "image", "image": "figures/figure_1.png",
        "ref": "Figure 1", "caption": "verbatim caption (can be shortened)",
        "page": 3, "takeaway": "what the reader should see"
      },
      "notes": "speaker notes: transition, emphasis, likely question + backup evidence (2-4 sentences, do NOT repeat bullets)",
      "evidence": [
        {"type": "figure|table|section|quote|page", "ref": "Figure 1", "page": 3,
         "locator": "Results, para 2", "quote": "VERBATIM sentence from the paper"}
      ]
    }
  ],
  "risks": ["known extraction/format weaknesses"]
}
```

Rules that `selfcheck.py` enforces:
1. every slide has `title`, `notes` (>= 20 chars), and at least one `evidence` with a `quote`
   that is a verbatim substring of the paper text/captions and a `page` in `1..N`.
2. `visual.image` (when given) must exist under `/app/work`; `visual.ref` must equal a caption
   label found in the paper (`Figure 1`, `Table 2`, ...).
3. no `TODO` / `lorem ipsum` / `TBD` text.
4. slide count should respect the task constraint (if any).

Field tips:
- `role` chooses the template layout family (title / section / content).
- `visual.type` may be `image` or `none`; omit `visual` for text-only slides.
- Quotes stay in the paper's original language even if slide text is translated.
- Keep bullets <= 4; if a claim needs more, split into two slides.
