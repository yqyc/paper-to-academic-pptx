# SUBMISSION — 08 论文转学术 PPT（paper-to-academic-pptx）

## 好任务
科研人员每周都要把论文变成组会/答辩/评审用的学术 PPT。真正的难点不是“切页”，而是**在给定模板与页数限制下重写主线，并让每一页的主张都能回到论文里的某张图、某张表、某一句原文**。现有 Agent 常见事故：整段搬运、数字和图号错位、示意图冒充实测、模板主题被覆盖、备注缺失或复读页面、导出后崩版。本题把这个高频、可检查的任务固定成 3 个案例并要求可核验产物，适合作为 Skill 能力的真实考题。

## 好作品
`paper-to-academic-pptx` 把工作拆成**叙事（Agent）+ 机械层（脚本）**：
- 读 `/input` 自动识别论文、`template.pptx`/`starting_deck.pptx`、页数/受众/语言约束；加密 PDF / 扫描版（无可抽文本）→ `PaperInputError` → `result.json status=failed` + 解密/OCR 处理建议，不抛 traceback、不造空稿；
- `extract_paper.py` 抽章节、图/表 caption 与图区裁片（PyMuPDF，缺失时 poppler 回退），生成紧凑 `paper_brief.md`；
- 唯一事实源 `work/slides_plan.json`（一页一主张，含 `evidence.quote`/`page`/`ref`、`visual`、`notes`）；`--prepare` 保存 `slides_plan.draft.json` 草稿快照，构建时计算 `result.plan_edits`（改了几页/标题/要点/备注/证据）、`changes[]`、`work/build_history.json`、`timestamps`；
- `draft_plan.py` 按 PDF 页内连续行重建整句、角色化页序；标题/要点在逗号、分号、从属连词等从句边界裁剪（≤78 / ≤110 字符、剥悬空虚词、不加省略号），讲稿备注不复读标题；
- `build_deck.py` 模板模式继承母版/版式并捕获占位符示例样式（字体/字号/加粗/颜色/对齐）后回填；起始 deck 模式**原位改编**（保留页序/母版/页脚页码/版式，替换标题正文，按原图位换图、清理旧大图与旧图注，尾页按目标页数裁/续）；无模板时用内置 16:9 设计；
- `evidence_map.json/.md` 建立页级映射：引文逐字+页码核验、数字/单位追溯（`numbers_checked/verified`、`units_checked/verified`、`unanchored[]`）、每条证据标 `support_type`（direct/supporting/context）；`selfcheck.py` 增加 `numbers_traced` 闸门；
- `render_preview.py` 先调 DeepSeek Harness 的 `dsoffice`（LibreOffice Kit CLI：`convert --input --output`、`render --input --output-dir` 出页 PNG+manifest，读 `missingFonts`），再回退 `office-renderer` CLI（`--out`/`--outdir`/`--input --out` 契约）、`soffice/libreoffice`，再栅格化 PDF/PNG 与联系表；`convert` 失败但有 PNG 仍出预览；每轮渲染清掉 `preview/` 上一轮旧页 PNG，页数不符写 warning；都没有才如实 `partial`；
- `result.json` 增加逐页 `sources`（quote/page/ref/locator/support_type/verified）、`visual`、`notes` 与 `rendering` 版本记录（deck sha256/字节/主题字体/renderer 类别/PDF 字节/PNG 数/template_used/starting_deck_used/warnings），并适配 case 的 `output_contract`（含文件名别名与产物族字段别名：`content_map`/`compliance_checks`/`exceptions`/`editable_source`/`export_artifact`/`change_log`/`deliverables`/`render_info` 等）；
- 增益可验证与效率：`gain_report.py baseline / metrics / compare` 在同输入上生成无 Skill 朴素基线并做同指标公平对照（`BASELINE_REPORT.md`、`evidence/gain_summary.json`），指标含证据覆盖/引文/数字核验/要点长度/备注覆盖/`human_fix_pages`（人工修改页数）/`e2e_elapsed_s`/模板保留/预览/渲染记录；
- 可复现证据与复用资源：`INNOVATION.md`（创新点→实现→实测证据→边界）、`evidence/ablation.json`（负向注入消融与降级探针）、`RUBRIC_MAP.md`（评分表逐项落点/证据/复核命令）、`VERIFICATION.md`（正向/负向/异常矩阵）、`DEFECT_LOG.md`（缺陷台账）、`examples/gold_case/`（合成论文文本 + 本机生成模板的最小金标准：`paper.txt`/`case.json`/`make_template.py` + 期望计划/期望证据映射/参考 result + 一键复现 README）、MIT `LICENSE.md`。

**最小调用**：
```bash
python3 scripts/run_skill.py --input /input --work /app/work --out /app/output --prepare
# 读 work/paper_brief.md，按 templates/slide_plan.md 改 work/slides_plan.json（改完设 "draft": false）
python3 scripts/run_skill.py --input /input --work /app/work --out /app/output
python3 scripts/selfcheck.py --out /app/output --work /app/work
python3 scripts/gain_report.py metrics --out /app/output --work /app/work -o /app/output/gain.json  # 可选
```

**适用条件**：输入为论文 PDF/文本 + 可选模板/起始 deck，输出为可编辑学术 PPT 与证据映射。
**限制**：不重算统计、不重绘实验数据；扫描/图片版 PDF 无内置 OCR（检测后失败并提示先 OCR）；加密 PDF 需先解密；图区为 PDF 裁片（三线表/带框表按规则线聚类，无规则线表格退回页区窗口，跨栏时需人工再挑）；模板版式选择依赖名称/占位符启发式，`.potx/.ppt` 由 python-pptx 无法打开时自动降级内置版并写 `limitations`；输出契约中的未知字段映射不了会写 `limitations`。

## 好效果（本地自测，非官方评分）

所有测试都在 `_qa/` 下本地执行（不进提交包），既有正向案例也有负向/异常/渲染路径探针。v1.5 用**当前脚本**重跑全部 7 个正向案例 + 金标准示例 + 精修示例 + 3 个负例 + 加密/扫描/坏模板/PNG-only/无渲染器探针；完整矩阵见 `VERIFICATION.md`，机器可读消融见 `evidence/ablation.json`，缺陷修复台账见 `DEFECT_LOG.md`。本机无官方 office 渲染器，预览通过 `DSOFFICE_BIN`/`OFFICE_RENDERER_BIN` 指向按真实契约回放的模拟 CLI 验证；无渲染器环境如实 `partial` 并写入 `limitations`。

- **真实论文 A（Attention Is All You Need，15 页 / 12 章节 / 5 图 / 4 表，无模板，10 页）**：`builtin` 10/10 页，4 张原图/表裁片全部入稿；引文 **14/14**（严格整句+所在页双重校验）、数字 **11/11**、单位 **2/2**、讲稿 10/10 且不复读页面；模拟 `dsoffice` 渲染 `status=success`、`renderer_kind=dsoffice`、`png_count=10`、PDF 约 549 KB；`SELFCHECK PASS`（仅 `plan_refined` WARN）。历史版本用 PowerPoint COM 导出 PDF 目检：标题/正文/图表不重叠、表格裁剪无正文混入。
- **合成论文 B（3 页 PDF，中文任务，目标 8 页）**：`builtin` 8/8 页、2 张裁片；引文 **10/10**、数字 **19/19**、单位 **6/6**；`PASS`（无渲染器 → `partial` + 2 个 WARN，如实写入 limitations）。
- **模板案例 C（合成论文 + `template.pptx`，7 页，英文）**：`template` 7/7 页，`base_slides_removed=1`；继承母版/版式/主题并保留占位符示例样式，`template_used=true`、主题字体 `Calibri`；引文 **9/9**、数字 **19/19**、单位 **6/6**；`dsoffice` → `success`、PNG 7；`PASS`。
- **Markdown 文本论文 D（`paper.md`，6 页）**：按标题层级切章节、`builtin` 6/6 页，引文 **6/6**、数字 **5/5**、单位 **2/2**；`PASS`（无渲染器 → `partial`）。
- **起始 deck 案例 S1/S2/S3**：
  - S1（1 页占位符模板作起始 deck，目标 10 页）：`starting_deck` 10/10 页，`starting_deck_used=true`；引文 **14/14**、数字 **11/11**、单位 **2/2**；`dsoffice` → `success`；`PASS`。
  - S2（10 页成稿，目标 6 页）：原位改编 6 页、裁掉 4 页（`base_slides_removed=4`）；无占位符页复用原文本框、清旧正文/旧图注、无图页回收右栏；引文 **7/7**、数字 **9/9**、单位 **2/2**；`dsoffice` → `success`；`PASS`。
  - S3（10 页成稿含 4 图，目标 10 页）：10/10 原位改编，新图落原图位、旧大图/旧图注移除；引文 **14/14**、数字 **11/11**、单位 **2/2**；`dsoffice` → `success`；`PASS`。历史版本用 PowerPoint COM 导出 10 页 PDF 目检无重叠；v1.5 回归 PDF/PNG 页数与 deck 页数一致。
- **精修链路**：金标准案例（`examples/gold_case`，模板 7 页）自动草稿直接跑 `PASS`（只余 `plan_refined` WARN）；改写 2/7 页标题+备注并设 `draft=false` 后 → `SELFCHECK PASS (0 warnings)`，`result.plan_edits={"pages_edited":2,"titles_edited":1,"notes_edited":1}`、`changes` 3 条（plan/build/render）、`build_count=1`。
- **渲染路径**：`dsoffice` 模拟 CLI → `renderer_kind=dsoffice`、`success`、PNG=页数、PDF 约 545–549 KB；`FAKE_NO_CONVERT=1`（convert 失败）→ PNG-only 回退（`pdf_bytes=0`、10 PNG、`success`）；`office-renderer` 契约（`deck --out`）→ `renderer_kind=office-renderer`、`success`、PNG 10、PDF 543 KB；无任何渲染器 → `partial` + warning，不伪造预览。重复运行同目录 10 页→6 页后 `preview/` 仅 6 张 PNG（防陈旧）。
- **增益对照（`BASELINE_REPORT.md` / `evidence/gain_summary.json`，同输入同指标）**：
  - 真实论文：证据覆盖 0→1、引文核验 0→1、讲稿覆盖 0→1、要点均长 139.5→72.4 字、长要点率 0.556→0、人工修改页数 9→0、预览/渲染记录 False→True；
  - 模板案例：要点均长 95.6→70.9、长要点率 0.176→0、人工修改页数 6→0、模板保留 False→True；
  - 起始 deck 案例：要点均长 139.5→72.4、人工修改页数 9→0、起始 deck 保留 False→True；
  - 脚本端到端耗时约 7.3–9.0 秒/例（含本地模拟渲染器启动；基线也由脚本生成，**不代表完整人工工时**，平台会自行生成白板对照）。
- **负向拦截**：伪造引文 → `quotes_verified FAIL`（`verified=7/8`、`quote_found=false`）；页码错位 → `quotes_verified FAIL`（`quote_found=true`、`quote_on_page=false`）；编造数字 `97.3%` → `numbers_traced` 报 `unanchored=['S2:97.3%']`；无论文输入 → exit 2 + `ERROR: no paper found`；缺 `python-pptx` → `status=failed` 不伪造 pptx。
- **异常处置**：加密 PDF → exit 1、`status=failed`、limitations 提示先解密，无 traceback；扫描/图片版 PDF → exit 1、`status=failed`、limitations 提示先 OCR，无 traceback；损坏 `template.pptx` → 回退内置版式并在 limitations 记录 `fell back to the built-in deck`，不崩。
- **result.json 结构**：每页 `slides[].sources[]` 带 `quote/page/ref/locator/support_type/verified`；`rendering` 带 `deck_sha256/deck_bytes/slide_size_in/theme_fonts/renderer_kind/pdf_bytes/png_count/template_used/starting_deck_used/warnings`；另有 `plan_edits`、`changes[]`、`timestamps{started_at,built_at,finished_at,elapsed_s}`、`method.build_count/pages_edited_from_draft`。

> 以上是本地自测与负测试结果，**不是**平台隐藏案例的官方分数；平台评测以实际运行回执为准。提交材料不含任何令牌/密钥或预制答案。

## GitHub
公开链接见根目录 `GITHUB_URL.txt`（https://github.com/yqyc/paper-to-academic-pptx ，main 分支与本包同步）。
