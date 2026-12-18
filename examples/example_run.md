# 最小调用示例（示意，非正式案例结果）

```bash
# 假设 /input 含 paper.pdf + case.json（+ 可选 template.pptx / starting_deck.pptx）
python3 scripts/tick.py --work /app/work --budget 900 --ratio 0.8
python3 scripts/run_skill.py --input /input --work /app/work --out /app/output --prepare
#   → work/inventory.json, work/paper.json, work/paper_brief.md, work/figures/*.png, work/slides_plan.json(草稿)
# 按 templates/slide_plan.md 编辑 /app/work/slides_plan.json（最小结构见 examples/mini_plan.json）
python3 scripts/run_skill.py --input /input --work /app/work --out /app/output
#   → /app/output/{deck.pptx, evidence_map.json, evidence_map.md, slides_plan.json, result.json, preview/}
python3 scripts/selfcheck.py --out /app/output --work /app/work   # 期望 SELFCHECK: PASS
```

示意输出（节选，非正式结果）：

```json
{
  "case_id": "example-001",
  "status": "success",
  "slide_count": 4,
  "deck_path": "/app/output/deck.pptx",
  "evidence_map_path": "/app/output/evidence_map.json",
  "preview": {"pdf": "/app/output/preview/deck_preview.pdf", "images": ["/app/output/preview/slide-01.png"]},
  "checks": {"passed": true, "failures": [], "warnings": []},
  "limitations": []
}
```
