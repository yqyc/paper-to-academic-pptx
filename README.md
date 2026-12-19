# paper-to-academic-pptx

把一篇研究论文变成**可讲解、可编辑、可核验**的学术汇报 PPT 的 Skill。
它不只生成一份 pptx：每页主张都挂回论文的图、表、章节与页码，交付前由脚本逐条核对引文。

## 适用场景
- 输入：论文 PDF（或 txt/md）+ 任务说明（`/input/case.json`、`task.md`），可选 `template.pptx` / `starting_deck.pptx` 与页数/受众/时长约束。
- 输出：继承模板/起始 deck 版式的可编辑 `deck.pptx`（模板样式保真；起始 deck 原位改编）、PDF/PNG 渲染预览、页级 `evidence_map.json/.md`（含数字/单位核验与支撑类型）、`slides_plan.json`、`result.json`（逐页 sources 引用+notes+rendering 版本记录）。
- 不适用：要求重算统计/重绘实验图的课题；无源材料的凭空造稿。

## 环境要求
- Python 3.9+；`python-pptx`（必需，生成 pptx/读模板，版本 0.6.21+，平台无则先 `pip install python-pptx`；缺失时脚本给出明确报错并在 `result.json` 记 `status=failed`）；可选 `PyMuPDF`（`fitz`，抽文字/定位图注），缺失时回退 poppler `pdftotext/pdftoppm`；可选 `Pillow`（联系表/部分回退路径）。
- 渲染预览：按 `dsoffice`（DeepSeek Harness LibreOffice Kit CLI：`convert --input X --output Y`、`render --input X --output-dir DIR` → 页 PNG + `manifest.json`；经 `DSOFFICE_BIN`/`DSH_LIBREOFFICE_KIT_CLI`/python runtime `resolve_office_launch_args()`/node+`cli.js` 自动发现）→ `office-renderer` CLI（`deck --out` / `--outdir` / `--input --out`）→ `soffice`/`libreoffice` headless 的顺序尝试，再用 PyMuPDF（或 pdftoppm/gs）栅格化 PNG 与联系表。都没有时如实标 `partial`，`rendering.warnings` 与 `limitations` 写明原因。
- 仅标准库 + 上述库；不联网、无付费 API。

## 快速开始（作为 Skill 运行）
所有脚本相对 Skill 根目录（平台路径 `/skills/weekly-skill`）；若当前目录不同，先 `cd /skills/weekly-skill`。
```bash
# 0) 时间闸（可选但推荐）
python3 scripts/tick.py --work /app/work --budget 900 --ratio 0.8

# 1) 盘点 + 抽论文（生成草稿 plan 与 paper_brief.md）
python3 scripts/run_skill.py --input /input --work /app/work --out /app/output --prepare

# 2) 读 work/paper_brief.md，按 templates/slide_plan.md 改好 work/slides_plan.json（--prepare 会留一份 slides_plan.draft.json 快照，终稿改动会写入 result.plan_edits）
# 3) 构建 + 渲染 + 写结果 + 自动闸门
python3 scripts/run_skill.py --input /input --work /app/work --out /app/output

# 4) 独立复核（可单独跑）
python3 scripts/selfcheck.py --out /app/output --work /app/work

# 5)（可选）增益度量：写出本 Skill 输出的机读指标（证据覆盖/引文核对/要点长度/备注/模板保留/预览）
python3 scripts/gain_report.py metrics --out /app/output --work /app/work -o /app/output/gain.json
# 同输入无 Skill 朴素基线 + 公平对照（阈值/指标相同），见 BASELINE_REPORT.md 与 evidence/gain_summary.json
```
输出在 `/app/output/`：`deck.pptx`、`evidence_map.json`、`evidence_map.md`、`slides_plan.json`、`result.json`、`preview/`。

## 文件地图
| 文件 | 作用 |
|---|---|
| `SKILL.md` | 给 Agent 的运行手册：流程、评分导向规则、红线、验收 |
| `scripts/run_skill.py` | 一键编排：inventory → extract → draft plan → build → render → result → selfcheck |
| `scripts/inventory.py` | 识别论文/模板/起始 deck，抽取页数/受众/时长/语言约束 |
| `scripts/extract_paper.py` | 抽取章节、图/表 caption 与图区裁片；生成 `paper_brief.md`；加密 PDF / 扫描件（无可抽文本）抛 `PaperInputError` 并给出解密/OCR 建议 |
| `scripts/draft_plan.py` | 生成 schema 合法的基线 `slides_plan.json`：按页连续行重建句子（标题/页码/图注/脚注断句），自动分配标题/方法/结果/讨论/结论页并给主张式标题、支撑要点、图注与逐页证据引用（保底且可直接讲解）；目标页数/语言/时长约束生效 |
| `scripts/build_deck.py` | 按 plan 生成可编辑 pptx：给定模板时捕获占位符示例的字体/字号/加粗/颜色/对齐后回填；给定起始 deck 时**原位改编**（保留母版/配色/页脚/页码与原有图形版式，替换标题/正文、按原图位换图并清理旧样例）；页级证据映射含 `quotes_verified`、`numbers_traced`（数字+单位）、`support_type` |
| `scripts/render_preview.py` | 依次试 `dsoffice`（LibreOffice Kit CLI：convert → render PNG+manifest）、`office-renderer` CLI、`soffice/libreoffice`，导出 PDF/PNG 与联系表；记录 `renderer_kind`、尝试清单与警告 |
| `scripts/gain_report.py` | 增益可验证性：`baseline`（同输入生成朴素无 Skill 基线 deck+result）、`metrics`（证据覆盖/引文核对率/数字核验/要点长度/备注覆盖/模板保留/预览渲染/人工修改页数/端到端耗时）、`compare`（基线与 Skill 对照表，可写 JSON/MD） |
| `scripts/selfcheck.py` | 交付闸门：产物存在、页数、备注、证据覆盖、引文与图号/页码、数字与单位可追溯、占位文本、预览渲染、契约字段 |
| `scripts/common.py` | 共用工具（JSON、sha256、文本归一化、命令执行） |
| `templates/slide_plan.md` | slides_plan.json 字段说明与填写规则 |
| `templates/result_schema.md` | result.json 字段说明与契约适配规则 |
| `BASELINE_REPORT.md` / `evidence/gain_summary.json` | 公平对照报告与机读汇总：同输入、同指标下朴素基线与本 Skill 的量化差异（真实论文/模板/起始 deck 三组，含人工修改页数与耗时） |
| `INNOVATION.md` / `evidence/ablation.json` | 创新点→实现→实测证据；负向注入消融（伪造引文/错页/编造数字）与降级/异常探针结果 |
| `RUBRIC_MAP.md` | 评分表各子项 → 包内落点 → 证据 → 复核命令与边界 |
| `VERIFICATION.md` / `DEFECT_LOG.md` | 本地验证矩阵（正向/负向/异常/渲染路径）与缺陷台账（发现→修复→复测） |
| `examples/gold_case/` | 最小可复现金标准（纯文本）：3 页合成论文文本 `paper.txt` + `case.json` + `make_template.py`（本机生成 `template.pptx`，7 页模板案例）+ 期望计划/证据映射/参考 result；`README.md` 有一键复现命令 |
| `examples/`（其余） | 最小调用示例（标明为示例，非正式案例结果）；`LICENSE.md` 为 MIT |

## 异常与限制（都会写进 result.json）
- 加密 PDF（需密码）：`status=failed`，`limitations` 提示先解密（`qpdf --decrypt` 或带密码打开另存）；不抛 traceback。
- 扫描/图片版 PDF（文本 <60 字符）：`status=failed`，`limitations` 提示疑似扫描件、先 OCR（如 `ocrmypdf`）再运行；不生成无证据空稿。
- 字形缺失/残损 PDF：能抽到的进稿，缺失部分写 `limitations`/`uncertainty`；不编造。
- 图注识别不到/图区裁剪失败：该页自动退化为纯文字页，视觉缺失写入 `limitations`。
- 输入论文也可以是 `.md`/`.txt`（按标题层级切章节，无 PDF 图区裁片，图注只能靠 `figures/` 另行提供）；空/过短文本报 `PaperInputError`。
- 无 `dsoffice` / `office-renderer` CLI / `soffice/libreoffice`：跳过渲染，`result.status=partial`，`preview.warnings`/`rendering.warnings` 说明原因；`dsoffice convert` 失败但 `render` 出 PNG 时交付 PNG-only 预览（`pdf=null`）。
- 起始 deck：优先作为底稿原位改编并写 `rendering.starting_deck_used`；若打不开则回退内置版式并记 `build_log.base_error`。无占位符的样例页会复用其原有文本框（标题/正文/眉标/页脚）并保留小图标，仅替换大图（≥10% 版面）与旧图注。
- 模板版式名不匹配：按占位符结构回退选择；若仍无法定位，用安全文本框布局，并在 `build_log.json` 记录 `mode`。
- `case.json` 的 `output_contract` 字段：能映射的写顶层（如 deck/evidence_map/slide_count/notes/status），不能映射的置 null 并列入 `limitations`。

## 已知边界
- 图表视觉来自 PDF 页区渲染（非数据重绘）；有框线/三线表的表格按线框聚类裁剪，无规则线的表格退回页区裁剪，跨栏表可能带入邻栏文字。斜体/上下标图注可能因源文件质量打折。
- 不做 OCR（若环境有 OCR 工具可由调用 Agent 预处理后再喂给本 Skill）。
- 只有真实运行与 `selfcheck.py` 都通过时才能声称 `status=success`；不能把示例或草稿冒充正式结果。

## 维护
- 所有路径读写由参数/环境变量控制：`PPT_SKILL_INPUT/WORK/OUT`，无硬编码用户目录。
- 每次构建写 `work/run_ledger.jsonl`、`work/build_log.json`、`work/render_log.json`、`work/build_history.json`、`work/selfcheck.json`，以及 `work/slides_plan.draft.json`（`--prepare` 草稿快照）；`result.json` 带 `changes[]`、`plan_edits`、`timestamps` 供审计复跑。
- 版本：v1.5（2026-12-19）；本地验证见 `VERIFICATION.md` 与 `SUBMISSION.md`。改版先改 `templates/slide_plan.md` 的 schema 与 `selfcheck.py` 规则，再改 builder。v1.2 重写确定性草稿；v1.3：`office-renderer` CLI 渲染路径 + `result.json` 逐页 `sources`/`rendering` 版本记录 + 数字/单位追溯 + 模板占位符样式保真 + 起始 deck 原位改编；v1.4：`dsoffice`（LibreOffice Kit）渲染链优先（convert/render 契约 + PNG-only 回退）+ 草稿去省略号截断 + `gain_report.py` 公平对照 + 契约字段别名；v1.5：加密/扫描 PDF 优雅失败提示 + 预览目录防陈旧 + 草稿从句边界裁剪/备注去标题复读 + `plan_edits`/`build_history`/`timestamps` 机读 + 人工修改页数/耗时指标 + `INNOVATION.md`/`evidence/ablation.json`/`RUBRIC_MAP.md`/`VERIFICATION.md`/`DEFECT_LOG.md`/`examples/gold_case`/MIT `LICENSE.md`。
