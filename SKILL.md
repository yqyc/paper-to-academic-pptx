---
name: paper-to-academic-pptx
description: "论文转学术 PPT Skill：读论文 PDF/文本 + 模板/起始 deck → 抽取主线与图/表证据 → 写页级 slides_plan → 生成可编辑 pptx（继承模板母版/版式）→ 真实渲染 PDF/PNG 预览 → 页级证据映射（逐字引文核对）→ result.json。用于把研究论文组织成可讲、可核验的学术汇报；支持有/无模板、有/无起始 deck、中英文论文。触发词：论文转PPT、学术幻灯片、paper to slides、journal club、汇报 PPT、证据映射。"
---

# 论文转学术 PPT（extract → plan → deck → evidence → render → result）

## When to Use
`/input` 里有研究论文（PDF/txt/md，可能有 `case.json` 指定页数/受众/输出契约）以及可选 `template.pptx` / `starting_deck.pptx`；任务要求交付**可编辑学术 PPT**及证据可追溯的页级映射时。

不适用：只要求文字摘要、不产出演示文件；没有论文/材料却要凭空做 PPT；需要重绘数据图或重算统计的任务——遇到写进 `limitations`，不硬编。

> 命令约定：下表 `scripts/...` 相对 **Skill 根目录**（平台装在 `/skills/weekly-skill`）；先 `cd /skills/weekly-skill`，或用绝对路径 `python3 /skills/weekly-skill/scripts/run_skill.py ...`。输入/输出/工作目录一律用绝对路径 `/input`、`/app/work`、`/app/output`。

## 流程（每步：命令 → 产物 → 退出条件）

| # | 做什么 | 命令 | 产物 | 退出条件 |
|---|---|---|---|---|
| 0 | 记时间 | `python3 scripts/tick.py --work /app/work --budget 900 --ratio 0.8` | `work/start_time` | 退出 0（TIME_OK） |
| 1 | 盘点 + 抽论文 | `python3 scripts/run_skill.py --input /input --work /app/work --out /app/output --prepare` | `work/inventory.json`、`paper.json`、`paper_brief.md`、`work/figures/*.png`、草稿 `slides_plan.json` | 打印 `PAPER:` 与 `PLAN_DRAFT:`；先读 `paper_brief.md` |
| 2 | 写最终计划 | 按 `templates/slide_plan.md` 编辑 `/app/work/slides_plan.json`（可从草稿改，也可自己写；`--prepare` 留下的 `work/slides_plan.draft.json` 用于计算改动页数）；改完把 `"draft": true` 改为 `false` 或删掉该键 | 最终 plan（`result.plan_edits` 记录草稿→终稿 diff） | 每页有 role/title/evidence/notes；引文逐字来自原文；图号对应 |
| 3 | 构建 + 渲染 + 结果 | `python3 scripts/run_skill.py --input /input --work /app/work --out /app/output` | `out/deck.pptx`、`evidence_map.json/.md`、`preview/*.png`+PDF、`result.json`（含 `plan_edits`/`changes`/`timestamps`/`rendering`） | `SELFCHECK: PASS` 且 `SKILL_RESULT: status=success|partial` |
| 4 | 闸门 | `python3 scripts/selfcheck.py --out /app/output --work /app/work` | `work/selfcheck.json` | 退出 0（PASS）才可交付；FAIL 按行修 plan 回第 3 步 |
| 4b |（可选）增益度量 | `python3 scripts/gain_report.py metrics --out /app/output --work /app/work -o /app/output/gain.json` | `out/gain.json` | 写出证据覆盖/引文核对率/数字核验/要点长度/备注覆盖/模板保留/预览渲染/人工修改页数/端到端耗时；公平对照见 `BASELINE_REPORT.md` |
| 5 | 排错 | 看 `work/paper_brief.md` / `work/build_log.json` / `work/render_log.json`；缺图改 plan 的 `visual`；引文不匹配改成原文原句；超页数删次要页 | — | 回第 3 步 |
| 6 | 时间不够 | `tick.py` 退出 1 时停：保证 `deck.pptx + evidence_map.json + result.json` 已存在（`status=partial` + 写清 `limitations`） | — | 交已有产物 |

`--prepare` 可重复跑；已有 plan 时不会被覆盖（除非删掉它）。`--force` 会重抽论文。

## 约束适配（受众 / 时长 / 语言 / 契约）

- **语言**：以 `case.json` 的 `language` / `task.md` 的要求为准。要求中文时，`title`、`bullets`、`notes`、`outline` 用中文；`evidence[].quote` 仍保留原文（如英文）逐字，不翻译。英文论文写中文页时，数字、单位、方法名、图号保持原样。
- **受众与时长**：`audience`/`duration_min` 决定信息量：组会/答辩可保留方法细节与局限；短讲压缩背景与方法，只留主张 + 证据；每页 bullets 2–4 条，不把段落搬上页。
- **页数**：`constraints.slide_count` 是硬上限，超了先删次要证据页/合并支撑页；模板必需页（标题/大纲/背景/方法/证据/讨论/结论）保持齐全。
- **输出契约**：`case.json` 的 `output_contract` 每个字段都要在 `result.json` 顶层有值（脚本自动映射；映射不了的显式写 `null` 并在 `limitations` 说明原因，不能悄悄省略）。
- **输入异常**：若脚本打印 `ERROR: paper PDF is password-protected/encrypted ...` 或 `no extractable text ... scanned or image-only ...`，说明输入需先解密/OCR；`result.json` 已记 `status=failed`，不要伪造内容，按提示回复用户并退出。

## 计划质量规则（对齐评分表）

1. **一页一主张**：`title` 是论断句（不是“结果”“方法”这种标签）；页序沿主线 问题→方法→关键证据→解释→限制→结论。不要把摘要/段落整段搬上页。草稿 `draft_plan.py` 已按从句边界裁剪（标题按从句裁到 ≤78 字符、要点 ≤110 字符、不加省略号；讲稿不复读标题），精修时保持短句与完整短语。
2. **证据逐字**：`evidence[].quote` 必须从论文原文/图注**原样复制**（保持原文语言，不翻译、不改写、不加省略改字）；`page` 用 PDF 页码（从 1 起）；`ref` 用原图/表编号（如 `Figure 2`、`Table 1`）。`selfcheck` 会逐条核对引文与页码；`result.json` 的 `slides[].sources` 同步带 `quote/page/ref/locator/verified`，`evidence_map` 另给 `support_type`（direct/supporting/context）。
3. **数字与单位可回查**：页内出现的数值、单位、方法名、样本量必须能在论文中找到出处；`evidence_map` 会做 `numbers_verified/numbers_checked` 与 `units_verified/units_checked` 审计并在 `numbers_traced` 报出无法回查的 token；拿不准就不写数字或改为定性表述。
4. **讲稿备注**：2–3 句，不重复页面文字/标题；写过渡、强调点、可能被追问时的补充证据（引原文页码）与保留意见。
5. **用原文图/表**：优先把 `work/figures/` 里抽到的图/表图挂到 `visual`（保留 `ref` 与原图注/关键信息）；不得用示意图冒充实测图，不得凭印象重绘数据。图抽取失败就做纯文字页并在 `risks/limitations` 写明。
6. **模板优先且不覆盖样式**：有 `template.pptx` 时继承其母版、版式、主题，并保留占位符原有字体/字号/颜色/对齐/加粗（脚本会捕获样张样式并套用）；有 `starting_deck.pptx` 时进入**原位改编**：保留其页面设计、母版、logo/页脚与已有页序，只替换标题/正文并换入本页图表（超出所需页数再删尾页），不要在空母版上重画。页数遵守 `inventory.json` 的 `constraints.slide_count`（超限删次要页）。
7. **诚实记录**：缺图、扫描页、公式为图片、模板版式不足、没有渲染器、输出契约字段无对应等，写进 `plan.risks` 与 `result.limitations`，不假装完成。

## 硬规则（脚本强制）
- `slides_plan.json` 里 `visual.image` 的路径相对 `/app/work`；只用真实存在的文件。
- `visual.ref` 必须是论文抽到的图注标签，否则 `visuals_resolve` 判 FAIL。
- 每页都必须有 `notes`（≥20 字符）与至少一条带 `quote` 的 `evidence`；`quote` 必须**整句逐字且位于所标 `page`**（不做前缀/省略匹配），`page` 用整数（从 1 起）。
- `result.json` 必含 `case_id`、`status`、`deck_path`、`evidence_map_path`、`preview`、`slides`、`sources`、`checks`、`uncertainty`、`limitations`；若 `case.json` 有 `output_contract`，字段会被映射加到顶层（映射不了的写进 `limitations`）。
- 渲染必须真实：按 `dsoffice`（LibreOffice Kit CLI：`convert --input --output` / `render --input --output-dir`；经 `DSOFFICE_BIN`/`DSH_LIBREOFFICE_KIT_CLI`/runtime 自动发现）→ `office-renderer` CLI → `soffice/libreoffice` 顺序转 PDF/PNG + 联系表；都没有就如实 `status=partial`，不许伪造预览。`result.json.rendering` 记录 renderer、PDF/PNG 数、主题字体、deck sha256 与模板/起始 deck 使用情况；每轮渲染会清掉 `preview/` 里上一轮的旧页 PNG，页数不符会写 warning。
- 若 `python3 -c "import pptx"` 失败：先尝试 `python3 -m pip install --quiet python-pptx` 再重跑；仍失败则在 `result.json` 记 `status=failed` 与 `limitations`，不要手写假 pptx。

## Common Rationalizations（别这么想）

| 说法 | 现实 |
|---|---|
| "草稿 plan 已经 8 页，直接交吧" | 草稿只是保底（`draft:true` 会进 `limitations`）；把标题改成论断句、删掉碎片、改好备注，分数差在这一步 |
| "quote 我用中文总结一下意思" | `quotes_verified` 会 FAIL；引文必须逐字原文，slide 文字才按受众语言写 |
| "图抽得不好，我自己画一张/用占位图" | 编造证据=硬伤；宁可文字页 + limitations |
| "模板版式不好看，我换默认主题重排" | 评分要求继承模板母版/主题；脚本已处理版式选择，别覆盖 |
| "备注把要点再写一遍" | 备注是讲稿（过渡/追问/补充证据），不是复制页面文字 |
| "页数超一点没事" | 约束是硬性的；`slide_limit_respected` 会 FAIL |

## Red Flags
- 直接交 `draft` plan 而不改标题/备注（`selfcheck` 会报 `plan_refined` WARN 并写入 `limitations`；草稿只是保底，交付前应确认精修）
- `evidence_map` 出现 unverified 还声明 success
- 用占位图/重绘曲线/编造数字
- 每页都是 title-and-bullets、没有图/表证据页
- 交付后没有 `rendering` 记录或 `preview` 指向不存在的 PDF/PNG（有渲染器却未用 `dsoffice`/`office-renderer` 路径）
- `result.json` 的 `preview.pdf` 指向不存在的文件
- 模板存在却以 builtin 模式生成（看 `build_log.json` 的 `mode`）

## Verification（交付前 30 秒）
1. `python3 scripts/selfcheck.py --out /app/output --work /app/work` → `PASS`（WARN 写进 limitations；含 `numbers_traced` 数字/单位审计）
2. `work/build_log.json`: `mode` 为 `template`/`starting_deck`（有模板或起始 deck 时）、`slides_rendered == slides_planned`
3. `result.json`: `status` / `preview.pdf` 或 `preview.images` 真实存在且页数=页数；`evidence_summary.quotes_unverified == 0`；`slides[].sources` 每条带 page/quote/verified；`plan_edits`/`changes`/`timestamps` 有值
4. 打开 `out/evidence_map.md` 抽查 2 页：每条 claim 都挂得到原文图/表/句 + 页码
5. 规则自测或验收参考 `VERIFICATION.md`；最小金标准一键跑 `examples/gold_case/README.md`（7 页模板案例，`SELFCHECK PASS`）
