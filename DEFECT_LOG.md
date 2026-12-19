# DEFECT_LOG — 缺陷台账（发现 → 修复 → 复测）

级别：P0 = 会导致错误结论/伪造/交付崩溃；P1 = 明显失分或评审一眼可见；P2 = 体验/一致性问题。全部为本地可复现测试，非官方评审记录。

| ID | 级别 | 现象与证据 | 修复（文件/函数） | 复测 |
|---|---|---|---|---|
| D01 | P0 | 生成/抽取异常时直接 traceback，`result.json` 缺失或没有说明（v1.1 独立评审指出） | `run_skill.main()` 兜底写 `status=failed` 的 `result.json`；缺 `python-pptx` 单独提前报错并写 `failures=["python_pptx_missing"]` | 加密/扫描/损坏输入均写出 failed result 且 exit 1 |
| D02 | P0 | 引文前缀/省略号/改字可绕过匹配；错页未被发现（v1.1） | `build_deck` 引文归一化后整句子串匹配 + `page` 所在页核对；`selfcheck.quotes_verified` fail 级 | 伪造引文 `quote_found=false`；错页 `quote_on_page=false`；均 `FAIL`（`verified=7/8`） |
| D03 | P1 | 自动草稿被当成精修稿，无痕迹 | `plan.draft` 标记 + `selfcheck.plan_refined` WARN + `result.limitations` 写入；`--prepare` 保存 `slides_plan.draft.json` 快照 | 草稿 → `plan_refined WARN`；改 2/7 页并 `draft=false` → 0 WARN、`plan_edits` 记录 2 页 |
| D04 | P1 | `output_contract` 未知字段被悄悄丢弃 | `_map_contract_field` 映射（含 `content_map`/`compliance_checks`/`exceptions`/`editable_source`/`export_artifact`/`change_log`/`deliverables`/`render_info` 等别名）；映射不了置 `null` 并写入 `limitations`；文件名型契约键复制别名文件 | 各案例 `output_contract_fields` 检查通过；未知字段出现在 `limitations` |
| D05 | P1 | 计划里 `visual` 指向不存在的图/图号 | `selfcheck.visuals_resolve` 检查图片存在且 `visual.ref` 来自论文 caption 标签 | 负例与正常案例均核验通过 |
| D06 | P1 | 模板存在却被清空重排，母版/主题/占位符样式丢失（v1.1） | `build_deck._template_slide` 继承模板母版/版式；`_capture_ph_fmt` 捕获示例 run 的字体/字号/加粗/颜色/对齐回填；清掉示例页 | C 模板案例 `deck_mode=template`、`template_used=true`、主题字体保留、`PASS` |
| D07 | P1 | 起始 deck 被清空重画，页序/页脚/原图位丢失 | `build_deck._edit_existing_slide()` 原位改编：占位符页回填；无占位符页几何识别标题/正文/眉标/页脚复用文本框，清理旧正文/旧图注，仅移除大图并复用其图框、保留小 logo，无新图回收右栏；`_trim_slides` 裁尾页 | S1 1→10 页、S2 10→6 页（`base_slides_removed=4`）、S3 10→10 页换图；三例 `starting_deck_used=true`、`PASS`；PowerPoint COM 目检无重叠（历史验证） |
| D08 | P1 | 模板/起始 deck 页数超过 `slide_count` 上限 | `_trim_slides` 裁掉多余尾页；`selfcheck.slide_limit_respected` fail 级 | S2 目标 6 页 → 6 页；全部案例 `slide_limit_ok=true` |
| D09 | P1 | 数字/单位无法回查、编造数字无提示 | `build_deck.audit_numbers()`；`evidence_map.summary` 增 `numbers/units checked/verified`；`selfcheck.numbers_traced` | 正向 11/11、19/19、5/5；注入 97.3% → `unanchored=['S2:97.3%']` |
| D10 | P1 | 评测机没有 PATH 上的 `office-renderer` 时完全不出预览（v1.3 之前） | `render_preview.find_dsoffice()` 支持 `DSOFFICE_BIN`/`DSH_LIBREOFFICE_KIT_CLI`/python runtime `resolve_office_launch_args()`/`node`+`cli.js` 探测；`render_via_dsoffice()` 走 `convert` + `render` 契约并读 `missingFonts`；`convert` 失败但 PNG 成功仍交付 PNG-only | 模拟 Kit CLI → `dsoffice/success`，PNG=页数；`FAKE_NO_CONVERT=1` → PNG-only `success`；`office-renderer` 回退仍可用 |
| D11 | P1 | 同一输出目录重跑更少页数时，`preview/` 残留旧页 PNG（评审指出） | `render()` 每轮开头清理 `slide-*.png`/`contact_sheet*`/`deck_preview.pdf`；渲染结果与 `deck.pptx` 页数不一致时写 warning | 10 页输出目录用 6 页 deck 重渲染 → `preview/` 仅 6 张，`png_count=6` |
| D12 | P1 | 加密 PDF / 扫描版 PDF 要么崩溃，要么生成无证据空稿（审查提出） | `common.PaperInputError`；`extract_paper` 检测 `needs_pass` 与文本量 `<60` 字符；`run_skill` 捕获后写 `status=failed` + 明确建议（解密 / OCR），exit 1，不打印 traceback | 加密 PDF、扫描 PDF：exit 1、`failed`、无 traceback、limitations 含处置建议 |
| D13 | P1 | 草稿标题带 `…` 或半截句（如 `…a model architecture eschewing`），备注复读标题（评审指出） | `draft_plan.shorten` 改为从句边界裁剪（逗号/分号/从属连词 + 剥悬空虚词，不加省略号）；`short_bullet` ≤110 字符整句；`stage_notes` 不再嵌入标题 | 真实论文草稿标题变为 `In this work we propose the Transformer`；要点变为完整短语；笔记不再复读标题 |
| D14 | P2 | 精修/构建历史无法机读：`changes` 只有一条 `initial build` | `build_result` 写 `changes[]`（plan/build/render 三条）、`plan_edits`（草稿→终稿 diff）、`work/build_history.json`、`timestamps{started_at,built_at,finished_at,elapsed_s}`、`method.build_count/pages_edited_from_draft` | 精修示例：`plan_edits.pages_edited=2`、`titles_edited=1`、`notes_edited=1`、`changes` 3 条、`build_count=1` |
| D15 | P1 | 使用增益没有公平对照（73 分平台期主因；v1.3 缺） | 新增 `scripts/gain_report.py`（baseline/metrics/compare）+ `BASELINE_REPORT.md` + `evidence/gain_summary.json`；指标含证据覆盖/引文/数字/备注/要点长度/人工修改页数/端到端耗时/模板保留/预览/渲染记录 | 三组对照数据见报告；`evidence/gain_summary.json` 脱敏（相对路径 `_qa/...`） |
| D16 | P2 | 包内证据 JSON 曾出现本地绝对路径（preflight 拦截） | `make_v15_materials` 统一把 `out_dir`、`result` 路径脱敏为 `_qa/...` 与 `/app/...` | `preflight.py` PASS；grep 包内无盘符/用户目录 |

**没有做的事（诚实边界）**：不做 OCR（扫描件直接失败并建议预处理）；不重算统计/不重绘数据图；不宣称本机回放渲染器代表官方环境；不把本地基线当平台官方 A/B 分数。
