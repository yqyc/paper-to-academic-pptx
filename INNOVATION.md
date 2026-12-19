# INNOVATION — 创新点、方法改进与可复现证据

对照评分表「创新增益 15 分（新增能力 5 / 方法改进 5 / 创新证据 5）」与「效率增益 5 分」逐条给出落点、实现位置与实测证据。所有数字来自本包脚本在本地生成的产物；复现命令见 `VERIFICATION.md`，机读汇总见 `evidence/ablation.json` 与 `evidence/gain_summary.json`。

## 1. 新增能力（5 分）：这些能力不是通用 PPT 生成器默认具备的

| 能力 | 常见基线做法 | 本 Skill 的做法（实现位置） | 实测证据（本地） | 边界 |
|---|---|---|---|---|
| **页级证据链 + 逐字引文/页码双验** | 文本生成幻灯片，引用靠模型记忆，无从核对 | 每页 claim 必须绑定 `evidence[]`（`quote/page/ref/locator`）；`build_deck.py` 对每句做空白/引号/连字符归一化后**整句子串匹配**并校验页码；`selfcheck.py` 的 `quotes_verified` 是 fail 级闸门 | 真实论文 14/14、模板 9/9、起始 deck 14/14、Markdown 6/6、合成 10/10 全部逐字命中；伪造引文 `verified=7/8` → `FAIL`；错页引文 `quote_found=true & quote_on_page=false` → `FAIL`（`evidence/ablation.json.gates`） | 只认逐字原文，不做语义同义改述；扫描版无文本层不支持（明确报错，见 §4） |
| **数字/单位可追溯审计** | 数字由模型顺口生成，缺出处 | `build_deck.audit_numbers()` 对标题/要点中的数值与带单位数值做归一化检索，`evidence_map.json` 输出 `numbers_checked/verified`、`units_checked/verified`、`unanchored[]`；`selfcheck.py` 的 `numbers_traced` 报出无法回查的 token | 真实 11/11 数字 + 2/2 单位；模板 19/19 + 6/6；注入 `97.3%` 后 `numbers_traced` 标 `unanchored=['S2:97.3%']`（`numbers=11/12`、`units=2/3`） | 仅检索页面文字中出现的数字；不重算统计、不验证数值正确性本身 |
| **模板占位符样式保真** | 套用默认主题覆盖模板字体/字号/颜色 | `build_deck._capture_ph_fmt()` 读取模板/示例页占位符首个 run 的字号、字体、加粗、斜体、颜色、对齐并回填（`_fill_title_placeholder`/`_write_bullets`）；保留母版/版式/主题 | 模板案例 `deck_mode=template`、`template_used=true`、`base_slides_removed=1`、`theme_fonts.majorFont.latin=Calibri`、引文 9/9、数字 19/19、`SELFCHECK PASS` | 版式选择依赖占位符名称/结构启发式；极端定制模板可退安全文本框 |
| **起始 deck 原位改编（非清空重画）** | 删光示例页，在内置版式上重排 | `build_deck._edit_existing_slide()` 保留页序/母版/配色/页脚页码；占位符页直接回填；无占位符页按几何+字号识别原标题/正文/眉标/页脚，复用文本框并清理旧正文/旧图注；仅移除 ≥10% 版面大图并复用其图框，小 logo 保留；`_trim_slides()` 裁剪多余尾页 | S1：1 页占位符模板 → 10 页原位续写（引文 14/14）；S2：10 页成稿 → 6 页（`base_slides_removed=4`，引文 7/7）；S3：10 页含 4 图 → 10 页换图（引文 14/14）；三例 `starting_deck_used=true`、`PASS`；新增预览每页 PNG 数=页数 | 旧图注仅清理 `Figure/Table/图/表 + 编号` 模式；复杂艺术排版只能按几何启发式识别 |
| **渲染链自动发现与诚实降级** | 只调 `soffice`；没有就静默跳过 | `render_preview.py` 依次发现 `dsoffice`（DeepSeek Harness LibreOffice Kit CLI：`convert --input --output`、`render --input --output-dir` → 页 PNG + manifest，读 `missingFonts`；经 `DSOFFICE_BIN`/`DSH_LIBREOFFICE_KIT_CLI`/python runtime `resolve_office_launch_args()`/`node`+`cli.js` 有界探测）→ `office-renderer` CLI → `soffice`；`convert` 失败但 `render` 出 PNG 时走 PNG-only 成功路径；均无则如实 `partial` + `limitations` | 模拟 Kit CLI：`renderer_kind=dsoffice`、`status=success`、PNG 10、PDF 549 KB；`FAKE_NO_CONVERT=1`：`pdf_bytes=0`、PNG 10、`success`；模拟 `office-renderer`：`renderer_kind=office-renderer`、PNG 10、`success`；无任何渲染器：`partial` + 1 条 warning | 预览来自真实导出的 PDF/PNG 或渲染器；本机自测的渲染器为契约回放脚本，非官方评测环境 |

## 2. 方法改进（5 分）：主线抽取与版面生成不是"包装"

- **按 PDF 页内连续行重建整句**（`draft_plan.page_sentences`）：先按页/行重建连续文本再切句，标题/页码/图注/脚注单独断句，避免跨页跨栏粘连；证据引文必为单页连续整句。
- **角色化页序**（`draft_plan.make_plan`）：按 标题→路线→背景→方法→证据页（每图/表一页）→讨论→结论 分配页面与预算；结果页自动挂原图/表与引用句。
- **主张式标题与从句裁剪**（`draft_plan.shorten`）：标题/要点在逗号、分号、从属连词等自然边界截断，剥掉悬空虚词，不加省略号；v1.5 起不再出现 `…` 截断或半截形容词；讲稿备注不再复读页面标题。
- **精修链路可机读**：`--prepare` 保存 `slides_plan.draft.json` 快照；`run_skill._plan_edits()` 计算终稿相对草稿改了几页、改了什么，写入 `result.plan_edits` 与 `changes[]`；`work/build_history.json` 记录每次构建的页数/模式/哈希/渲染器；`result.timestamps` 记录起止与耗时。示例：精修 2/7 页并设 `draft=false` 后 `plan_refined` 警告清零、`SELFCHECK PASS (0 warnings)`。
- **证据闸门与产出解耦**：`selfcheck.py` 独立于生成器复核 `quotes_verified`/`numbers_traced`/`visuals_resolve`/`slide_limit_respected`/`preview_rendered`/`result_json_present`/`output_contract_fields`，防止"脚本说成功但产物不自洽"。

## 3. 创新证据（5 分）：边界与消融（可复现）

- **相对通用文本生成 PPT 工具**：通用工具输出的是"像幻灯片"的文本块；本 Skill 把证据可追溯性变成硬闸门——每页有 `sources`（`quote/page/ref/locator/support_type/verified`），`quotes_unverified>0` 直接 FAIL；数字/单位逐 token 审计；模板/起始 deck 是继承而不是重画。
- **相对纯手工排版流程**：机械层（切章、定位图表、裁剪、套模板、证据映射、PNG/PDF 预览、版本记录）全部确定性复跑，脚本端到端约 7–9 秒（含本地渲染器回放），首次产出即通过全部闸门；人工修改页数 0（基线同口径为 9/6/9 页全部需要补证据与讲稿）。
- **相对其他同类 Skill / 平台基础 Agent**：本地可复现朴素基线（`gain_report.py baseline`：整段搬运、标签式标题、空白版式、无证据/备注/模板）与同输入同指标对照见 `BASELINE_REPORT.md`；平台会自行生成自己的白板对照，本包不冒充官方 A/B。
- **消融（关闭某机制会怎样）**：三组负向注入与降级探针见 `evidence/ablation.json`，全部用本包脚本实际跑出：
  - 伪造引文 → `quotes_verified FAIL`（`verified=7/8`, `quote_found=false`）
  - 错页引文 → `quotes_verified FAIL`（`quote_found=true, quote_on_page=false`）
  - 编造数字 `97.3%` → `numbers_traced` 报 `unanchored=['S2:97.3%']`
  - 损坏 `template.pptx` → 回退内置版式并写 `limitations`（不崩）
  - 加密 PDF / 扫描件 → `status=failed` + 明确处置建议，不抛 traceback、不伪造内容
  - 无渲染器 → `partial` + warning；有 `dsoffice` → 真实 PDF/PNG 预览 + `rendering` 版本记录

## 4. 边界与不做的事

- 不重算统计、不重绘数据图：图表视觉来自论文 PDF 图区/表格裁片，防止"更漂亮但数字被改写"。
- 不做 OCR：扫描/图片版 PDF 无文本层时明确报错，提示先 OCR（如 `ocrmypdf`）再运行。
- 加密 PDF 需先解密（提示 `qpdf --decrypt` 或带密码打开另存）。
- 不虚构模板保真：打不开的模板回退内置版式并在 `limitations` 明示。
- 不伪造预览：没有渲染器时不放占位图，`status=partial` + `limitations`。
- 本地对照基线是**脚本化朴素做法**，不是平台基础 Agent 的实测分数，也不等同完整人工工时。
