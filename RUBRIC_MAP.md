# RUBRIC_MAP — 评分项 → 包内落点 → 证据 → 复核

> 赛题评分表：实际效果 40（任务完成度 15 / 结果正确性 15 / 结果完整性 5 / 结果可核验性 5）；使用增益 25（质量增益 15 / 效率增益 5 / 增益可验证性 5）；创新增益 15（新增能力 5 / 方法改进 5 / 创新证据 5）；可靠体验 10（调用与易用性 3 / 运行稳定性 4 / 异常处理 3）；生态贡献 10（文档完整性 3 / 资源可复用性 4 / 分享推广价值 3）；GitHub 公开链接 5。各评分项只计一次，下表逐项给出落点与自查方式；**官方分以平台评测为准，本包数字均为本地复现**。

## 实际效果（40）

| 子项 | 落点（文件/字段） | 包内证据 | 复核命令 / 边界 |
|---|---|---|---|
| 任务完成度 15 | `SKILL.md` 六步流程；`run_skill.py --prepare` + 精修 `slides_plan.json`；`draft_plan.py` 默认产出标题/路线/背景/方法/证据/讨论/结论页；`build_result.slides/notes/speaker_notes` | `examples/gold_case`（文本论文 + 本机生成模板，7 页，17/17 数字全核验）；`VERIFICATION.md` 7 例；草稿 `draft_plan` 起手即具主张式标题/要点/逐页证据/讲稿 | `python3 scripts/run_skill.py --input examples/gold_case --work /tmp/w --out /tmp/o --prepare`；评测预算内可只做轻量精修（改标题/备注），`plan_edits` 记录改动页数 |
| 结果正确性 15 | `build_deck.py` 严格引文/页码匹配；`audit_numbers` 数字+单位审计；`evidence_map.json` 的 `support_type`（direct/supporting/context）；`selfcheck.py` fail 级 `quotes_verified`/`visuals_resolve` | 引文 14/14、10/10、9/9、6/6、14/14、7/7、14/14；数字 11/11、19/19、19/19、5/5、11/11、9/9、11/11；负例伪造引文/错页 `FAIL`、编造数字 `unanchored=['S2:97.3%']` | `python3 scripts/selfcheck.py --out OUT --work WORK`；`evidence/ablation.json.gates` |
| 结果完整性 5 | 输出：`deck.pptx`、`evidence_map.json/.md`、`slides_plan.json`、`preview/`（PDF+PNG+联系表）、`result.json`（逐页 `sources`/`notes`/`visual`/`rendering`/`checks`/`limitations`） | 有渲染器时 `status=success`、`png_count=页数`；无渲染器如实 `partial` + warning；`result.files` 清单含 sha256/字节 | 打开 `OUT/result.json`、`OUT/evidence_map.md`；`preview/` 页数=页数 |
| 结果可核验性 5 | 每页 `sources[{type,ref,page,locator,quote,support_type,verified}]`；`rendering{deck_sha256,deck_bytes,slide_size_in,theme_fonts,renderer_kind,pdf_bytes,png_count,template_used,starting_deck_used,warnings}`；`changes[]`、`plan_edits`、`timestamps`、`work/build_history.json`、`work/run_ledger.jsonl`、`evidence/ablation.json` | 参考输出见 `examples/gold_case/expected_result.json`；版本/改动/渲染尝试逐项落盘 | `python3 scripts/gain_report.py metrics --out OUT --work WORK` |

## 使用增益（25）

| 子项 | 落点 | 包内证据 | 复核 / 边界 |
|---|---|---|---|
| 质量增益 15 | `BASELINE_REPORT.md` 同输入同指标对照；`gain_report.py`；`evidence/gain_summary.json` | 真实论文：证据覆盖 0→1、引文核验 0→1、讲稿覆盖 0→1、要点均长 139.5→72.4 字、长要点率 0.556→0、模板/起始 deck 保留 False→True、预览 False→True；模板例 95.6→70.9；起始 deck 例 139.5→72.4 | 平台会自行生成自己的白板对照；本包基线是**可复现脚本化朴素做法**，不冒充官方 A/B |
| 效率增益 5 | `result.plan_edits`（草稿→终稿 diff）、`timestamps.elapsed_s`、`gain_report.py` 的 `human_fix_pages`/`e2e_elapsed_s`、`changes[]` | 人工修改页数：基线 9/6/9（全部页缺证据/讲稿）→ 技能 0/0/0；脚本端到端约 7–9 秒（含本地模拟渲染器）；精修 2/7 页示例后 `plan_refined` 警告清零、`PASS (0 warnings)` | 基线也是脚本，**不等于完整人工工时**；耗时随机器与渲染器变化 |
| 增益可验证性 5 | `gain_report.py baseline / metrics / compare` 一条链；`BASELINE_REPORT.md` 复现命令；`evidence/gain_summary.json`（已脱敏相对路径）；`VERIFICATION.md` 测试矩阵 | 同输入、同模板、同页数约束、同指标代码；全部数字由脚本从磁盘产物计算 | `python3 scripts/gain_report.py baseline --input /input --out /app/work/baseline` → `metrics` → `compare`；不要求付费/联网 |

## 创新增益（15）

| 子项 | 落点 | 包内证据 | 复核 / 边界 |
|---|---|---|---|
| 新增能力 5 | 见 `INNOVATION.md` §1：逐字引文+页码双验、数字/单位审计、模板占位符样式保真、起始 deck 原位改编、渲染链发现与降级 | `evidence/ablation.json.capabilities`；`DESIGN.md` 关键方法 1–10 | 局限：不重算统计/不重绘图表/不做 OCR（扫描件明确报错，见 `VERIFICATION.md` §4） |
| 方法改进 5 | `draft_plan.py` 页内连续行重建句子/角色化页序/从句边界裁剪；`run_skill._plan_edits`；`work/build_history.json` | 草稿标题 `In this work we propose the Transformer`（无省略号截断）；精修 diff 可机读；`changes[]` 三条（plan/build/render） | `draft_plan` 是保底草稿，精修后 `draft=false` 可清 `plan_refined` 警告 |
| 创新证据 5 | `INNOVATION.md` §3 边界 + `evidence/ablation.json` 消融/反证 | 伪造引文 `FAIL`（7/8）、错页 `FAIL`、伪造数字 `unanchored=['S2:97.3%']`、坏模板回退、加密/扫描失败提示、无渲染器 `partial` | 本地消融探针，非官方评分；探针输入为合成案例 + 真实公开论文（Attention Is All You Need） |

## 可靠体验（10）

| 子项 | 落点 | 包内证据 | 复核 / 边界 |
|---|---|---|---|
| 调用与易用性 3 | `SKILL.md` 六步表（命令→产物→退出条件）；`README.md` 快速开始；`examples/gold_case/README.md` 一键复现；可选 `gain_report.py` | 冷启动从 `pg-out08` 包目录运行 `prepare → run → selfcheck → metrics` 全部 exit 0 | 依赖 `python-pptx`（必需）、`PyMuPDF`/`Pillow`（可选，缺失回退 poppler） |
| 运行稳定性 4 | 模板/起始 deck 打开失败回退（`base_error`）；预览目录每轮清理防陈旧 PNG；渲染页数≠页数写 warning；`result.json` 主异常兜底写出 | 7 正向案例全 `PASS`；`FAKE_NO_CONVERT=1` PNG-only 仍 `success`；重复运行页数 10→6 时旧 PNG 被清（`preview/` 仅 6 张） | 不保证极端定制模板的版式语义；无渲染器环境如实 `partial` |
| 异常处理 3 | `common.PaperInputError` + `run_skill` 友好失败；`extract_paper` 加密/扫描检测；`render_preview` 回退与 `limitations` | 加密 PDF：`status=failed` + 解密/另存建议，exit 1，无 traceback；扫描/图片版 PDF：`failed` + OCR 建议；损坏模板：回退内置版式 + `limitations`，不崩 | 扫描件不做 OCR，只识别并给出处置建议 |

## 生态贡献（10）

| 子项 | 落点 | 包内证据 | 复核 / 边界 |
|---|---|---|---|
| 文档完整性 3 | `README.md`、`DESIGN.md`、`SKILL.md`、`SUBMISSION.md`、`INNOVATION.md`、`VERIFICATION.md`、`DEFECT_LOG.md`、`BASELINE_REPORT.md`、`templates/`、`examples/`、`LICENSE.md` | 22+ 文件全部自包含；SKILL 引用文件存在（preflight P2 校验） | 中文为主、英文术语保留 |
| 资源可复用性 4 | 页级大纲模板 `templates/slide_plan.md`、结果 schema `templates/result_schema.md`、最小金标准案例 `examples/gold_case/`（文本输入 `paper.txt` + 模板生成脚本 `make_template.py` + 期望计划/证据映射/参考 result）、可复用脚本与度量工具 | 预检 PASS；`examples/gold_case` 7 页模板案例可一键复跑 | 示例论文为合成数据（无版权），可替换为任意输入 |
| 分享推广价值 3 | 公开仓库 `yqyc/paper-to-academic-pptx`（`GITHUB_URL.txt` 在提交包根目录）；MIT `LICENSE.md`；可复现基线报告与缺陷台账 | https://github.com/yqyc/paper-to-academic-pptx | 评审未登录可读；仓库内容与提交包同步 |

## GitHub（5）

- 公开链接：`https://github.com/yqyc/paper-to-academic-pptx`（提交包根目录 `GITHUB_URL.txt` 同址；main 分支文件与本包一致，评审无需登录可访问）。
