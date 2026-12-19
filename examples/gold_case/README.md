# gold_case — 最小可复现金标准（合成论文文本 + 本地生成模板）

同一输入跑通本 Skill 的最小示例：3 页合成英文论文的纯文本版 `paper.txt`（含 1 图表标注 + 1 表格）
+ `case.json`（7 页、thesis committee 受众），目标 7 页。全部文本/数值均为合成演示数据。
提交包只带 UTF-8 文本文件；`template.pptx` 是二进制，不入包，用 `make_template.py` 在本机生成。

## 一键复现（模板模式）

```bash
# 在 Skill 根目录（平台为 /skills/weekly-skill）执行；/tmp/gold_in 也可以换成 /input 之类任意目录：
mkdir -p /tmp/gold_in /tmp/gold_work /tmp/gold_out
python3 examples/gold_case/make_template.py --out /tmp/gold_in/template.pptx
cp examples/gold_case/paper.txt examples/gold_case/case.json /tmp/gold_in/
python3 scripts/run_skill.py --input /tmp/gold_in --work /tmp/gold_work --out /tmp/gold_out --prepare
python3 scripts/run_skill.py --input /tmp/gold_in --work /tmp/gold_work --out /tmp/gold_out
python3 scripts/selfcheck.py --out /tmp/gold_out --work /tmp/gold_work
```

- 有 office 渲染器（`dsoffice` LibreOffice Kit CLI / `office-renderer` CLI / `soffice`）时：
  `SELFCHECK: PASS (failures=0 warnings=1)`（仅 `plan_refined`：仍是自动草稿），
  `result.json.status=success`，`rendering.renderer_kind=dsoffice`（或回退值），
  `preview/` 7 张 PNG + PDF + 联系表。
- 无渲染器时如实 `status=partial`，多一条 `preview_rendered` WARN；其余闸门全部通过。
- 直接 `--input examples/gold_case` 也能跑：目录里没有 `template.pptx`，走 `builtin` 模式，同样 7 页。
- 精修：编辑 `work/slides_plan.json`（如改标题/备注）并把 `"draft": true` 改为 `false` 后重跑，
  `plan_refined` 警告清零、`result.plan_edits` 与 `changes[0]` 记录改了哪几页
  （字段示例见 `expected_plan.json`）。

## 期望结果（参考输出见 `expected_result.json` / `expected_evidence_map.*` / `expected_plan.json`）

| 项 | 期望值 |
|---|---|
| 页数 / 模式 | 7 页 / `template`（继承 `template.pptx` 母版、版式、主题与占位符样式；清掉 1 页示例） |
| 证据覆盖 | 7/7 页有已核验证据（`direct` 5 / `supporting` 3 / `context` 1） |
| 逐字引文 | 9/9 逐字命中且页码正确（`quotes_unverified=0`；文本论文统一记为第 1 页） |
| 数字 / 单位 | 17/17、6/6 可追溯到论文 |
| 讲稿 | 7/7 页有实质讲稿且不复读页面文字 |
| 预览（有渲染器） | `preview/deck_preview.pdf` + `slide-01..07.png` + `contact_sheet.png`，`rendering.png_count=7` |
| 渲染记录 | `result.rendering` 含 `deck_sha256/deck_bytes/slide_size_in/theme_fonts/renderer_kind/pdf_bytes/png_count/template_used/warnings` |
| 修改/构建史 | `result.changes` 三段（plan/build/render）、`result.timestamps`、`work/build_history.json` |

> `expected_result.json` 中的绝对路径按平台 `/app/output`、`/app/work`、`/input` 书写，`deck_sha256` 等哈希来自参考运行，
> 重新生成会因文件时间戳等差异变化；结构与指标口径不变。
