# DESIGN — paper-to-academic-pptx

## 为什么这样设计
论文转学术 PPT 的真实失败不是“生成不出幻灯片”，而是**看起来像 PPT 但进不了科研流程**：段落搬运、张冠李戴、数字走样、模板被覆盖、讲稿缺失、换机渲染崩坏。
本 Skill 把问题拆成两件事：
1. **叙事**交给 Agent（一页一主张、取舍、过渡、备注）——这是模型擅长的；
2. **可核验的机械部分**交给脚本（抽原文、挂图/表、套模板、排版、引文核对、渲染、状态记录）——这是模型不可靠的。

## 流水线与单一事实源
```
/input ──inventory.py──► inventory.json（论文/模板/起始 deck/约束）
   │
   └─extract_paper.py──► paper.json（sections、captions、图区裁片 work/figures/）
                           └─► paper_brief.md（给 Agent 的紧凑事实清单）
slides_plan.json（唯一事实源，schema paper2deck.plan.v1）
   │  build_deck.py
   ├─► deck.pptx（可编辑：模板保真，或起始 deck 原位改编）
   ├─► evidence_map.json / .md（每页 claim → 原文图/表/句 + 页码 + 引文/数字/单位核对 + support_type）
   └─► build_log.json（mode/base/base_error/base_slides_removed）
   │  render_preview.py（dsoffice/LibreOffice Kit → office-renderer CLI → soffice/libreoffice → 警告）
   └─► preview/deck_preview.pdf + slide-XX.png + contact_sheet.png + render_log.json
   │  run_skill.py / selfcheck.py
   ├─► work/build_history.json + slides_plan.draft.json 快照
   └─► result.json（逐页 sources/notes/visual + rendering 版本记录 + evidence_summary + plan_edits/changes/timestamps + status / checks / uncertainty / limitations / files）
```

## 关键方法
1. **页级证据映射 + 逐字引文核对**：每条 `evidence.quote` 会做空白/连字符/引号归一化后，在论文正文+图注里做子串匹配，并校验页码范围；不匹配即 `quotes_unverified>0` → `selfcheck` 判 FAIL，不能声称 success。这把“少编造”从口号变成了脚本闸门。
2. **模板保真 / 起始 deck 原位改编**：`starting_deck` 优先于 `template.pptx`。模板模式保留 master/layouts/theme，清掉示例页后按角色选版式，标题/正文写入真实占位符，且捕获占位符样例 run 的字体/字号/加粗/颜色/对齐后回填（不强制覆盖模板样式），图片页把正文占位符收窄、右侧放原图+图注。起始 deck 模式**不清空**：保留原页序、母版、配色、页脚页码与版式，逐页原位替换标题/正文（占位符或原文本框），按原图位（图片占位符或最大样例图框）换入新图并清掉旧大图与旧图注，超出的尾页裁掉、不足的尾页按模板版式续写；封面页复用原副标题位。没有模板时用内置 16:9 设计（深蓝/琥珀、页脚页码、字号阶梯）。
3. **图/表证据来自原文 PDF**：用 caption 正则（Figure/Table/图/表 + 编号）定位图注，PyMuPDF 里优先按 caption 全文搜索定位（避免命中正文里的 “Figure 1” 引用），并把单行命中扩成多行图注块；**图**取图注上方的矢量/位图区域并集裁剪，**表**优先用细线规则（三线表横线/竖线）或外框矩形做聚类裁剪（只包含表体，支持图注在上或下、含表头分隔线/外框的表格），找不到线框才退回页区裁剪；没有 fitz 时回退 poppler（`pdftotext -bbox` 定位 + `pdftoppm` 渲染 + Pillow 裁剪）。
4. **可读性规则落地**：一页主张 ≤4 个要点、按面积估算自动在 12–20.5pt 间选最大不溢出的字号；标题 17–28pt；图片等比缩放居中并保留图注。
5. **计划草稿 + 人工式精修**：`draft_plan.py` 用启发式生成 schema 合法、引文真实的基线计划（保底不让流水线空转）；标题按从句裁到 ≤78 字符（去悬空虚词、不加省略号），要点 ≤110 字符整句，避免半句截断；`SKILL.md` 要求 Agent 改写为论断句标题、精炼要点、重写备注。草稿未改会在 `result.limitations` 留痕（`plan_draft:true`），避免“看起来完成了”。
6. **数字/单位追溯与支撑类型**：`build_evidence_map` 对每页标题/要点里的数字（含小数/百分比）做归一化检索，要求在论文正文/图注中出现，带单位数字还核对单位，输出 `numbers_checked/verified`、`units_checked/verified`、`unanchored[]`；每条 source 依与页面文字的词汇重叠及图/表类型标 `support_type`（direct/supporting/context）。`selfcheck.py` 的 `numbers_traced` 闸门把不可追溯数字标出。
7. **渲染与版本记录**：`render_preview.py` 先找 DeepSeek Harness 的 `dsoffice`（LibreOffice Kit：`convert --input X --output Y` 导 PDF；`render --input X --output-dir DIR` 导页 PNG + `manifest.json`，读 `missingFonts`；经 `DSOFFICE_BIN`/`DSH_LIBREOFFICE_KIT_CLI`/python runtime `resolve_office_launch_args()`/node+`cli.js` 有界发现），失败再找 `office-renderer` CLI（`deck --out`/`--outdir`/`--input --out`）、`soffice/libreoffice` headless；PDF 再用 PyMuPDF/poppler 栅格化 PNG 与联系表；无 PDF 但有 PNG 直接成预览（PNG-only 回退）。`result.json.rendering` 记录 deck sha256/字节数/页面尺寸/主题字体/renderer 类别/PDF 字节/PNG 数/模板与起始 deck 使用情况/警告，`method.renderer_kind` 同步。
8. **契约适配**：`case.json` 的 `output_contract` / `required_fields` 会映射到 result 顶层字段；像文件名的字段（如 `slides.pptx`）自动复制别名文件；别名覆盖 `content_map`/`slide_evidence_map`/`evidence_by_slide`、`compliance_checks`/`exceptions`、`editable_source`/`export_artifact`、`change_log`、`deliverables`/`outputs`/`artifacts`、`render_info`/`render_log` 等产物族命名；映射不了的写 `limitations`，不静默丢字段。
9. **诚实降级与异常处置**：任何阶段失败只影响对应能力 —— 无 `dsoffice`/`office-renderer`/`soffice` → `partial` + warnings；`dsoffice convert` 失败但 `render` 出 PNG → 仍交付预览（`pdf` 留空）；`preview/` 每轮清旧页 PNG，PNG 数≠页数写 warning；图注缺失 → 文字页；起始 deck/模板打不开 → 回退并记 `base_error`；加密 PDF / 扫描版 PDF（文本<60 字符）→ `PaperInputError` → `result.json.status=failed` + 解密/OCR 建议（不抛 traceback）；无 `python-pptx` → `failed` + 明确说明，绝不伪造 pptx/预览。
10. **增益可验证性与效率度量**：`gain_report.py baseline` 在**同一输入**上生成无 Skill 的朴素基线（仅主题页 + 每节标题 + 前三句、无证据/备注/模板保真/预览），`metrics` 用同一组机读指标（证据覆盖、引文/数字核验率、要点长度与长要点比例、备注覆盖率、`human_fix_pages` 人工修改页数、`selfcheck_passed`、`e2e_elapsed_s`、模板或起始 deck 保留、预览与渲染记录），`compare` 输出基线 vs Skill 的对照表；`BASELINE_REPORT.md` 与 `evidence/gain_summary.json` 留存三组对照（真实论文/模板/起始 deck）。
11. **可机读修改史/构建史**：`--prepare` 保存 `work/slides_plan.draft.json`；`_plan_edits()` 计算终稿相对草稿改了几页/标题/要点/备注/证据，写 `result.plan_edits` 与 `result.changes[]`（plan/build/render 三步）；每次构建追加 `work/build_history.json`（页数/模式/哈希/渲染器）；`result.timestamps` 记录 `started_at/built_at/finished_at/elapsed_s`。
12. **可复现证据与金标准**：`INNOVATION.md` 逐条映射创新点→实现→实测证据与边界；`evidence/ablation.json` 保存负向注入/降级/渲染链探针；`RUBRIC_MAP.md` 把评分表逐项对到文件与复核命令；`VERIFICATION.md` 与 `DEFECT_LOG.md` 记录本地验证矩阵与缺陷修复台账；`examples/gold_case/` 提供合成论文文本 + 本机生成模板（`make_template.py`）的最小金标准（输入/期望计划/期望证据映射/参考 result）；全部为 UTF-8 文本，二进制模板由脚本生成。

## 设计取舍
- 不用外部 LLM / 联网：Skill 只提供确定性机械层与规则，语义工作由加载 Skill 的 Harness Agent 完成，评测可复跑。
- 版式不追求“设计模板库”：优先模板保真与可读性；内置设计够干净但不花哨，避免为了花哨牺牲内容密度。
- 图用裁剪而不用数据重绘：防止“看起来更漂亮但数字被改写”的错误。
- 负测试优先于正向 demo：`_qa` 里包含伪造引文应被拦、缺论文应报错、有模板必须走 template 模式等检查。

## 已知限制
- 无框线/无规则线的表格只能用图注上下固定窗口裁剪，双栏论文跨栏表可能带入邻栏文字；需 Agent 看 `paper_brief.md` 里 caption 与图区路径进一步挑选。裁剪失败自动退化文字页。
- 公式、表格内容以图像呈现（不重新输入单元格），因此对“表格数字重排”类任务有限。
- 模板版式语义只能按名称/占位符启发式判断；极端定制模板可能需要接管。
- 扫描版 PDF 无 OCR 内置：检测到无可抽文本后直接失败并提示先 OCR；加密 PDF 需先解密/另存。
- 本地 `gain_report` 基线是脚本化朴素做法，不等同平台基础 Agent 或完整人工工时；预览/耗时的本地数字含模拟渲染器启动。
