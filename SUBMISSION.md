# SUBMISSION — 08 论文转学术 PPT（paper-to-academic-pptx）

## 好任务
科研人员每周都要把论文变成组会/答辩/评审用的学术 PPT。真正的难点不是“切页”，而是**在给定模板与页数限制下重写主线，并让每一页的主张都能回到论文里的某张图、某张表、某一句原文**。现有 Agent 常见事故：整段搬运、数字和图号错位、示意图冒充实测、模板主题被覆盖、备注缺失或复读页面、导出后崩版。本题把这个高频、可检查的任务固定成 3 个案例并要求可核验产物，适合作为 Skill 能力的真实考题。

## 好作品
`paper-to-academic-pptx` 把工作拆成**叙事（Agent）+ 机械层（脚本）**：
- 读 `/input` 自动识别论文、`template.pptx`/`starting_deck.pptx`、页数/受众/语言约束；
- `extract_paper.py` 抽章节、图/表 caption 与图区裁片（PyMuPDF，缺失时 poppler 回退），生成紧凑 `paper_brief.md`；
- 唯一事实源 `work/slides_plan.json`（一页一主张，含 `evidence.quote`/`page`/`ref`、`visual`、`notes`）；
- `build_deck.py` 继承模板母版/版式，填真实占位符、字号阶梯防溢出、等比放图 + 原图注、独立讲稿页；无模板时用内置 16:9 设计；
- `evidence_map.json/.md` 建立页级映射；`selfcheck.py` 对每条引文做原文子串 + 页码校验、检查页数/备注/图号/占位文本/契约字段；
- `render_preview.py` 调 office renderer 导 PDF/PNG 与联系表，真实缺渲染器则如实 `partial`；
- `result.json` 统一承载 status / checks / uncertainty / limitations / files，并适配 case 的 `output_contract`（含文件名别名）。

**最小调用**：
```bash
python3 scripts/run_skill.py --input /input --work /app/work --out /app/output --prepare
# 读 work/paper_brief.md，按 templates/slide_plan.md 改 work/slides_plan.json
python3 scripts/run_skill.py --input /input --work /app/work --out /app/output
python3 scripts/selfcheck.py --out /app/output --work /app/work
```

**适用条件**：输入为论文 PDF/文本 + 可选模板/起始 deck，输出为可编辑学术 PPT 与证据映射。
**限制**：不重算统计、不重绘实验数据；扫描版 PDF 无内置 OCR；图区为 PDF 裁片（三线表/带框表按规则线聚类，无规则线表格退回页区窗口，跨栏时需人工再挑）；模板版式选择依赖名称/占位符启发式，`.potx/.ppt` 由 python-pptx 无法打开时自动降级内置版并写 `limitations`；输出契约中的未知字段映射不了会写 `limitations`。

## 好效果（本地自测，非官方评分）

所有测试都在 `_qa/` 下本地执行（不进提交包），既有正向案例也有负向拦截。自动草稿本身已按“主张式标题 + 逐页证据”生成（按 PDF 页内连续行重建句子，标题/页码/图注/脚注行断句，避免跨页跨栏粘连）；Agent 仍可在此基础上精修。

- **真实论文 A（Attention Is All You Need，15 页 / 12 章节 / 5 图 / 4 表，无模板）**：自动抽章节、图注与按页连续行句子；10/10 页 `builtin` 构建，4 张原图/表裁片（Figure 1 架构图、Figure 2 注意力结构、Table 2 BLEU 对比、Figure 3 注意力可视化）全部入稿；每页为“主张句 + 支撑要点”，备注按页面角色生成（背景/方法/证据/讨论/结论）；`quotes_verified` 14/14（严格整句 + 所在页双重校验），`SELFCHECK PASS`（仅 `plan_refined`/`preview_rendered` 两个 WARN；无渲染器时 `status=partial` 并如实写明）。本机用 PowerPoint COM 导出 10 页 PDF 并生成联系表目检：标题/正文/图表不重叠，表格裁剪无正文混入。3.5s 完成。
- **合成论文 B（3 页 PDF：章节 Abstract/Introduction/Methods/Results/Discussion/Conclusion + 1 矢量图 + 1 表格，无模板，中文，目标 8 页）**：`builtin` 8/8 页，2 张裁片，引文 10/10，`PASS`；用 PowerPoint 导出 PDF 目检版式正常。
- **模板案例 C（同一论文 + `template.pptx`，目标 7 页，英文）**：`template` 7/7 页，清掉 1 页示例后继承母版/版式/主题，标题与正文写入真实占位符，引文 9/9，`PASS`。
- **Markdown 文本论文 D（`paper.md`，6 页）**：无 PDF 也可按标题层级切章节并生成 `builtin` 6 页，引文 6/6，`PASS`（无图裁片，已在 `limitations` 说明无渲染器）。
- **负测试 E（伪造引文）**：在真实引文尾部追加论文里没有的 `" plus 88.8% gains"` → `quotes_verified FAIL`（`verified=7/8`，`quote_found=false`），不会给出 success。
- **负测试 F（页码错位）**：引文真实但把 `page` 改为错误页 → `quotes_verified FAIL`（`quote_found=true`、`quote_on_page=false`）。
- **负测试 G（无论文输入）**：`--prepare` 退出码 2 + `ERROR: no paper found ...`，不生成假产物。
- **负测试 H（缺 `python-pptx` 的诚实失败）**：非 `--prepare` 运行前先检测依赖，缺失时写 `result.json`（`status=failed` + 原因）并退出 1，不伪造 pptx。

> 以上是本地自测与负测试结果，**不是**平台固定 3 个隐藏案例的官方分数；平台评测以实际运行回执为准。提交材料不含任何令牌/密钥或预制答案。

## GitHub
公开链接见根目录 `GITHUB_URL.txt`。
