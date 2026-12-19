# gold_case — 最小可复现金标准（合成论文 + 模板）

同一输入跑通本 Skill 的最小示例：3 页合成英文论文（含 1 向量图 + 1 表格）+ `template.pptx`，目标 7 页。
全部文本/数值均为合成的演示数据，不含任何真实论文版权内容。

## 一键复现

```bash
# 在 Skill 根目录（平台为 /skills/weekly-skill）执行：
python3 scripts/run_skill.py --input examples/gold_case --work /tmp/gold_work --out /tmp/gold_out --prepare
python3 scripts/run_skill.py --input examples/gold_case --work /tmp/gold_work --out /tmp/gold_out
python3 scripts/selfcheck.py --out /tmp/gold_out --work /tmp/gold_work
```

- 有 office 渲染器（`dsoffice` LibreOffice Kit CLI / `office-renderer` CLI / `soffice`）时：`SELFCHECK: PASS`，`result.json.status=success`，`rendering.renderer_kind=dsoffice`（或回退值），`preview/` 7 张 PNG + PDF + 联系表。
- 无渲染器时如实 `status=partial`，仅 `plan_refined`（自动草稿）与 `preview_rendered`（无渲染器）两类 WARN；其余闸门全部通过。
- 自动草稿直接跑也能过闸门；把 `work/slides_plan.json` 精修后设 `"draft": false`，`plan_refined` 警告即清零（见 `expected_plan.json` 的字段）。

## 期望结果（参考输出见 `expected_result.json` / `expected_evidence_map.*` / `expected_plan.json`）

| 项 | 期望值 |
|---|---|
| 页数 / 模式 | 7 页 / `template`（继承 `template.pptx` 母版、版式、主题与占位符样式；清掉 1 页示例） |
| 证据覆盖 | 7/7 页有已核验证据（`direct` 5 / `supporting` 3 / `context` 1） |
| 逐字引文 | 9/9 逐字命中且页码正确（`quotes_unverified=0`） |
| 数字 / 单位 | 19/19、6/6 可追溯到论文 |
| 讲稿 | 7/7 页有实质讲稿且不复读页面文字 |
| 预览（有渲染器） | `preview/deck_preview.pdf` + `slide-01..07.png` + `contact_sheet.png`，`rendering.png_count=7` |
| 渲染记录 | `result.rendering` 含 `deck_sha256/deck_bytes/slide_size_in/theme_fonts/renderer_kind/pdf_bytes/png_count/template_used/warnings` |

> `expected_result.json` 中的绝对路径按平台 `/app/output`、`/app/work`、`/input` 书写，`deck_sha256` 等哈希来自参考运行，重新生成会因时间戳等差异变化；结构与指标口径不变。
