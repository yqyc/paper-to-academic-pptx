# SUBMISSION — 08 论文转学术 PPT（paper-to-academic-pptx）

## 好任务
科研人员每周都要把论文变成组会/答辩/评审用的学术 PPT。真正的难点不是“切页”，而是**在给定模板与页数限制下重写主线，并让每一页的主张都能回到论文里的某张图、某张表、某一句原文**。现有 Agent 常见事故：整段搬运、数字和图号错位、示意图冒充实测、模板主题被覆盖、备注缺失或复读页面、导出后崩版。本题把这个高频、可检查的任务固定成 3 个案例并要求可核验产物，适合作为 Skill 能力的真实考题。

## 好作品
`paper-to-academic-pptx` 把工作拆成**叙事（Agent）+ 机械层（脚本）**：
- 读 `/input` 自动识别论文、`template.pptx`/`starting_deck.pptx`、页数/受众/语言约束；
- `extract_paper.py` 抽章节、图/表 caption 与图区裁片（PyMuPDF，缺失时 poppler 回退），生成紧凑 `paper_brief.md`；
- 唯一事实源 `work/slides_plan.json`（一页一主张，含 `evidence.quote`/`page`/`ref`、`visual`、`notes`）；
- `build_deck.py` 模板模式继承母版/版式并捕获占位符示例样式（字体/字号/加粗/颜色/对齐）后回填；起始 deck 模式**原位改编**（保留页序/母版/页脚页码/版式，替换标题正文，按原图位换图、清理旧大图与旧图注，尾页按目标页数裁/续）；无模板时用内置 16:9 设计；
- `evidence_map.json/.md` 建立页级映射：引文逐字+页码核验、数字/单位追溯（`numbers_checked/verified`、`units_checked/verified`、`unanchored[]`）、每条证据标 `support_type`（direct/supporting/context）；`selfcheck.py` 增加 `numbers_traced` 闸门；
- `render_preview.py` 先调 DeepSeek Harness 的 `dsoffice`（LibreOffice Kit CLI：`convert --input --output`、`render --input --output-dir` 出页 PNG+manifest），再回退 `office-renderer` CLI（`--out`/`--outdir`/`--input --out` 契约）、`soffice/libreoffice`，再栅格化 PDF/PNG 与联系表；`convert` 失败但有 PNG 仍出预览；都没有才如实 `partial`；
- `result.json` 增加逐页 `sources`（quote/page/ref/locator/support_type/verified）、`visual`、`notes` 与 `rendering` 版本记录（deck sha256/字节/主题字体/renderer 类别/PDF 字节/PNG 数/template_used/starting_deck_used/warnings），并适配 case 的 `output_contract`（含文件名别名与产物族字段别名：`content_map`/`compliance_checks`/`exceptions`/`editable_source`/`export_artifact`/`change_log`/`deliverables`/`render_info` 等）；
- 增益可验证：`gain_report.py baseline|metrics|compare` 在同一输入上生成无 Skill 朴素基线并做同指标公平对照（`BASELINE_REPORT.md`、`evidence/gain_summary.json`），可把本 Skill 输出的机读指标写到 `out/gain.json`；

**最小调用**：
```bash
python3 scripts/run_skill.py --input /input --work /app/work --out /app/output --prepare
# 读 work/paper_brief.md，按 templates/slide_plan.md 改 work/slides_plan.json
python3 scripts/run_skill.py --input /input --work /app/work --out /app/output
python3 scripts/selfcheck.py --out /app/output --work /app/work
python3 scripts/gain_report.py metrics --out /app/output --work /app/work -o /app/output/gain.json  # 可选
```

**适用条件**：输入为论文 PDF/文本 + 可选模板/起始 deck，输出为可编辑学术 PPT 与证据映射。
**限制**：不重算统计、不重绘实验数据；扫描版 PDF 无内置 OCR；图区为 PDF 裁片（三线表/带框表按规则线聚类，无规则线表格退回页区窗口，跨栏时需人工再挑）；模板版式选择依赖名称/占位符启发式，`.potx/.ppt` 由 python-pptx 无法打开时自动降级内置版并写 `limitations`；输出契约中的未知字段映射不了会写 `limitations`。

## 好效果（本地自测，非官方评分）

所有测试都在 `_qa/` 下本地执行（不进提交包），既有正向案例也有负向拦截。自动草稿本身已按“主张式标题 + 逐页证据”生成（按 PDF 页内连续行重建句子，标题/页码/图注/脚注行断句，避免跨页跨栏粘连；v1.4 起标题按从句裁到 ≤78 字符且不加省略号、要点 ≤110 字符）；Agent 仍可在此基础上精修。v1.4 起用 **v1.4 脚本**重跑全部 7 个正向案例（真实论文、合成中文、模板、Markdown、S1/S2/S3 起始 deck：全部 `SELFCHECK PASS`，引文 14/14、10/10、9/9、6/6、14/14、7/7、14/14）与 3 个负例（伪造引文/页码错位 → `quotes_verified FAIL`；编造数字 → `numbers_traced` WARN 并报 `unanchored=['S2:97.3%']`）；本机无 `dsoffice`/`office-renderer`/`soffice`，除模拟 CLI 用例外本地输出为 `partial` 且如实写入 `limitations`。

- **真实论文 A（Attention Is All You Need，15 页 / 12 章节 / 5 图 / 4 表，无模板）**：自动抽章节、图注与按页连续行句子；10/10 页 `builtin` 构建，4 张原图/表裁片（Figure 1 架构图、Figure 2 注意力结构、Table 2 BLEU 对比、Figure 3 注意力可视化）全部入稿；每页为“主张句 + 支撑要点”，备注按页面角色生成（背景/方法/证据/讨论/结论）；`quotes_verified` 14/14（严格整句 + 所在页双重校验），`SELFCHECK PASS`（仅 `plan_refined`/`preview_rendered` 两个 WARN；无渲染器时 `status=partial` 并如实写明）。本机用 PowerPoint COM 导出 10 页 PDF 并生成联系表目检：标题/正文/图表不重叠，表格裁剪无正文混入。3.5s 完成。
- **合成论文 B（3 页 PDF：章节 Abstract/Introduction/Methods/Results/Discussion/Conclusion + 1 矢量图 + 1 表格，无模板，中文，目标 8 页）**：`builtin` 8/8 页，2 张裁片，引文 10/10，`PASS`；用 PowerPoint 导出 PDF 目检版式正常。
- **模板案例 C（同一论文 + `template.pptx`，目标 7 页，英文）**：`template` 7/7 页，清掉 1 页示例后继承母版/版式/主题，标题与正文写入真实占位符并保留示例 run 样式，引文 9/9，数字 18/18、单位 6/6，`PASS`。
- **模板案例 C′（合成中文论文 + `template.pptx`，目标 8 页）**：`template` 8/8 页，引文 10/10，数字 18/18、单位 6/6，`PASS`。
- **起始 deck 案例 S1/S2/S3**：
  - S1：1 页占位符模板作 `starting_deck.pptx`，目标 10 页 → `starting_deck` 10/10，第 1 页原位改写标题+副标题进真实占位符、其余 9 页按该版式续写，引文 14/14，`PASS`；PowerPoint COM 导出目检版式正常。
  - S2：10 页成稿作起始 deck、目标 6 页 → 原位改编 6 页并裁掉 4 页（`base_slides_removed=4`），无占位符样例页复用原文本框（标题/正文/眉标/页脚/页码），旧正文与旧图注被清理、正文占满整栏，引文 7/7、数字 10/10，`PASS`。
  - S3：10 页成稿作起始 deck、目标 10 页（含 4 张图）→ 10/10 原位改编；新图落在原图位、旧图/旧图注移除，用 PowerPoint COM 导出 10 页 PDF 目检：标题、眉标、正文、图表、图注、页脚页码无重叠，引文 14/14，`PASS`。
- **渲染器 CLI 路径（模拟 `dsoffice` 与 `office-renderer`）**：`DSOFFICE_BIN` 指向按 `convert --input --output` + `render --input --output-dir` 契约的模拟 Kit CLI，真实论文案例输出 `renderer_kind=dsoffice`、PDF 542 KB、PNG 10 张、`status=success`、`PASS`；`FAKE_NO_CONVERT=1` 使 `convert` 失败时走 PNG-only 回退（`pdf=None`、PNG 10 张、联系表生成、仍 `success`）。旧 `office-renderer` 契约（`deck --out`）同样验证为 `renderer_kind=office-renderer`、PDF 543 KB、PNG 10 张、`success`、`PASS`（服务器级真实渲染器由平台提供；本机无 office 时如实 `partial`）。
- **增益对照（`BASELINE_REPORT.md` / `evidence/gain_summary.json`，同输入同指标）**：真实论文——证据覆盖 0→1、引文核验 0→1、备注覆盖 0→1、要点平均长度 139.5→72.8 字符、长要点率 0.556→0、预览渲染 False→True、渲染记录 False→True；模板案例——要点均长 95.6→69.3、长要点率 0.176→0、模板保留 False→True；起始 deck 案例——要点均长 139.5→72.8、起始 deck 保留 False→True（基线为朴素无 Skill 生成：仅主题页+每节标题+前三句，无证据/备注/模板保真/预览）。
- **result.json 结构**：每页 `slides[].sources[]` 带 `quote/page/ref/locator/support_type/verified`，`rendering` 带 `deck_sha256/theme_fonts/renderer_kind/pdf_bytes/png_count/template_used/starting_deck_used`，`evidence_summary` 带 `support_types/numbers_checked/numbers_verified/units_checked/units_verified`。
- **Markdown 文本论文 D（`paper.md`，6 页）**：无 PDF 也可按标题层级切章节并生成 `builtin` 6 页，引文 6/6，数字 5/5、单位 3/3，`PASS`（无图裁片，已在 `limitations` 说明无渲染器）。
- **负测试 E（伪造引文）**：在真实引文尾部追加论文里没有的 `" plus 88.8% gains"` → `quotes_verified FAIL`（`verified=7/8`，`quote_found=false`），不会给出 success（v1.3 回归仍 FAIL）。
- **负测试 F（页码错位）**：引文真实但把 `page` 改为错误页 → `quotes_verified FAIL`（`quote_found=true`、`quote_on_page=false`）。
- **负测试 G（无论文输入）**：`--prepare` 退出码 2 + `ERROR: no paper found ...`，不生成假产物。
- **负测试 H（缺 `python-pptx` 的诚实失败）**：非 `--prepare` 运行前先检测依赖，缺失时写 `result.json`（`status=failed` + 原因）并退出 1，不伪造 pptx。

> 以上是本地自测与负测试结果，**不是**平台隐藏案例的官方分数；平台评测以实际运行回执为准。提交材料不含任何令牌/密钥或预制答案。

## GitHub
公开链接见根目录 `GITHUB_URL.txt`。
