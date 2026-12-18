# paper-to-academic-pptx

把一篇研究论文变成**可讲解、可编辑、可核验**的学术汇报 PPT 的 Skill。
它不只生成一份 pptx：每页主张都挂回论文的图、表、章节与页码，交付前由脚本逐条核对引文。

## 适用场景
- 输入：论文 PDF（或 txt/md）+ 任务说明（`/input/case.json`、`task.md`），可选 `template.pptx` / `starting_deck.pptx` 与页数/受众/时长约束。
- 输出：继承给定模板的可编辑 `deck.pptx`、PDF/PNG 渲染预览、页级 `evidence_map.json/.md`、`slides_plan.json`、`result.json`。
- 不适用：要求重算统计/重绘实验图的课题；无源材料的凭空造稿。

## 环境要求
- Python 3.9+；`python-pptx`（必需，生成 pptx/读模板，版本 0.6.21+，平台无则先 `pip install python-pptx`；缺失时脚本给出明确报错并在 `result.json` 记 `status=failed`）；可选 `PyMuPDF`（`fitz`，抽文字/定位图注），缺失时回退 poppler `pdftotext/pdftoppm`；可选 `Pillow`（联系表/部分回退路径）。
- 可选 `soffice`/`libreoffice`（office-renderer）用于真实导出 PDF/PNG 预览；没有时如实标 `partial`。
- 仅标准库 + 上述库；不联网、无付费 API。

## 快速开始（作为 Skill 运行）
所有脚本相对 Skill 根目录（平台路径 `/skills/weekly-skill`）；若当前目录不同，先 `cd /skills/weekly-skill`。
```bash
# 0) 时间闸（可选但推荐）
python3 scripts/tick.py --work /app/work --budget 900 --ratio 0.8

# 1) 盘点 + 抽论文（生成草稿 plan 与 paper_brief.md）
python3 scripts/run_skill.py --input /input --work /app/work --out /app/output --prepare

# 2) 读 work/paper_brief.md，按 templates/slide_plan.md 改好 work/slides_plan.json
# 3) 构建 + 渲染 + 写结果 + 自动闸门
python3 scripts/run_skill.py --input /input --work /app/work --out /app/output

# 4) 独立复核（可单独跑）
python3 scripts/selfcheck.py --out /app/output --work /app/work
```
输出在 `/app/output/`：`deck.pptx`、`evidence_map.json`、`evidence_map.md`、`slides_plan.json`、`result.json`、`preview/`。

## 文件地图
| 文件 | 作用 |
|---|---|
| `SKILL.md` | 给 Agent 的运行手册：流程、评分导向规则、红线、验收 |
| `scripts/run_skill.py` | 一键编排：inventory → extract → draft plan → build → render → result → selfcheck |
| `scripts/inventory.py` | 识别论文/模板/起始 deck，抽取页数/受众/时长/语言约束 |
| `scripts/extract_paper.py` | 抽取章节、图/表 caption 与图区裁片；生成 `paper_brief.md` |
| `scripts/draft_plan.py` | 生成 schema 合法的基线 `slides_plan.json`：按页连续行重建句子（标题/页码/图注/脚注断句），自动分配标题/方法/结果/讨论/结论页并给主张式标题、支撑要点、图注与逐页证据引用（保底且可直接讲解） |
| `scripts/build_deck.py` | 按 plan 生成可编辑 pptx（继承模板）与页级证据映射（核对引文） |
| `scripts/render_preview.py` | 调用 office renderer 导出 PDF/PNG 与联系表；记录警告 |
| `scripts/selfcheck.py` | 交付闸门：产物存在、页数、备注、证据覆盖、引文与图号、占位文本、契约字段 |
| `scripts/common.py` | 共用工具（JSON、sha256、文本归一化、命令执行） |
| `templates/slide_plan.md` | slides_plan.json 字段说明与填写规则 |
| `templates/result_schema.md` | result.json 字段说明与契约适配规则 |
| `examples/` | 最小调用示例（标明为示例，非正式案例结果） |

## 异常与限制（都会写进 result.json）
- 扫描版/字形缺失 PDF：文本抽取失败或残损 → 可在 `paper.limitations` 中说明；不编造缺失内容。
- 图注识别不到/图区裁剪失败：该页自动退化为纯文字页，视觉缺失写入 `limitations`。
- 输入论文也可以是 `.md`/`.txt`（按标题层级切章节，无 PDF 图区裁片，图注只能靠 `figures/` 另行提供）。
- 无 `soffice/libreoffice`：跳过渲染，`result.status=partial`，`preview.warnings` 说明原因。
- 模板版式名不匹配：按占位符结构回退选择；若仍无法定位，用安全文本框布局，并在 `build_log.json` 记录 `mode`。
- `case.json` 的 `output_contract` 字段：能映射的写顶层（如 deck/evidence_map/slide_count/notes/status），不能映射的置 null 并列入 `limitations`。

## 已知边界
- 图表视觉来自 PDF 页区渲染（非数据重绘）；有框线/三线表的表格按线框聚类裁剪，无规则线的表格退回页区裁剪，跨栏表可能带入邻栏文字。斜体/上下标图注可能因源文件质量打折。
- 不做 OCR（若环境有 OCR 工具可由调用 Agent 预处理后再喂给本 Skill）。
- 只有真实运行与 `selfcheck.py` 都通过时才能声称 `status=success`；不能把示例或草稿冒充正式结果。

## 维护
- 所有路径读写由参数/环境变量控制：`PPT_SKILL_INPUT/WORK/OUT`，无硬编码用户目录。
- 每次构建写 `work/run_ledger.jsonl`、`work/build_log.json`、`work/render_log.json`、`work/selfcheck.json` 供审计复跑。
- 版本：v1.2（2026-12-19）；本地自测记录见 `SUBMISSION.md`（含真实论文、模板、Markdown 文本与 4 类负测试）。改版先改 `templates/slide_plan.md` 的 schema 与 `selfcheck.py` 规则，再改 builder。v1.2 重写确定性草稿：页内连续行句子重建 + 角色化选句 + 严格整句/页码校验 + 连字符换行归一。
