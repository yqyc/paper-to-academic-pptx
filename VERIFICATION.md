# VERIFICATION — 本地验证矩阵（v1.5，非官方分数）

所有测试都在仓库 `_qa/` 下本地执行（不进入提交包），使用提交包同款脚本。除标注外，输入为：
- **A 真实论文**：Attention Is All You Need（15 页 / 12 章节 / 5 图 / 4 表，无模板）；
- **B 合成论文**：3 页小麦气孔论文 + 1 矢量图 + 1 表格，中文任务；
- **C 模板**：合成论文 + `template.pptx`（7 页，模板继承）；
- **D Markdown**：`paper.md`（6 页）；
- **S1/S2/S3 起始 deck**：1 页占位符模板→10 页 / 10 页成稿→6 页 / 10 页成稿→10 页含 4 图。
- 渲染器验证：用 `DSOFFICE_BIN` / `OFFICE_RENDERER_BIN` 指向按真实契约回放的本地模拟 CLI（`convert --input --output`、`render --input --output-dir`、`deck --out`），不代表官方评测环境一定存在渲染器；无渲染器时如实 `partial`。

## 1. 正向矩阵（全部 `SELFCHECK PASS`）

| 案例 | 约束 | 页数/模式 | 图表入稿 | 引文（逐字+页码） | 数字 | 单位 | 渲染器 / 状态 | 主要 WARN |
|---|---|---|---|---|---|---|---|---|
| A 真实论文 | 10 页 | 10 / `builtin` | 4 | **14/14** | 11/11 | 2/2 | `dsoffice` / `success` | `plan_refined` |
| B 合成论文（中文） | 8 页 | 8 / `builtin` | 2 | **10/10** | 19/19 | 6/6 | 无 / `partial` | `plan_refined`、`preview_rendered` |
| C 模板 | 7 页 | 7 / `template`（清 1 页示例） | 1 | **9/9** | 19/19 | 6/6 | `dsoffice` / `success` | `plan_refined` |
| D Markdown | 6 页 | 6 / `builtin` | 0 | **6/6** | 5/5 | 2/2 | 无 / `partial` | `plan_refined`、`preview_rendered` |
| S1 起始 deck（1 页模板） | 10 页 | 10 / `starting_deck` | 4 | **14/14** | 11/11 | 2/2 | `dsoffice` / `success` | `plan_refined` |
| S2 起始 deck（10→6 页） | 6 页 | 6 / `starting_deck`（裁 4 页） | 0 | **7/7** | 9/9 | 2/2 | `dsoffice` / `success` | `plan_refined` |
| S3 起始 deck（10→10 页，换图） | 10 页 | 10 / `starting_deck` | 4 | **14/14** | 11/11 | 2/2 | `dsoffice` / `success` | `plan_refined` |
| 精修示例（C 改 2/7 页，`draft=false`） | 7 页 | 7 / `template` | 1 | 9/9 | 19/19 | 6/6 | `dsoffice` / `success` | **0 WARN**（`plan_refined` 清零） |
| 金标准示例（`examples/gold_case`，文本论文 + `make_template.py` 生成模板） | 7 页 | 7 / `template` | 1 | **9/9** | 17/17 | 6/6 | `dsoffice` / `success` | `plan_refined` |

- `dsoffice` 结果：`renderer_kind=dsoffice`、`status=success`、`preview/deck_preview.pdf`（约 543–549 KB）+ `slide-01..N.png`（N=页数）+ `contact_sheet.png`；`result.rendering` 记录 `deck_sha256/deck_bytes/slide_size_in/theme_fonts/renderer_kind/pdf_bytes/png_count/template_used/starting_deck_used/warnings`。
- 模拟 `dsoffice` 的 `convert` 失败（`FAKE_NO_CONVERT=1`）→ **PNG-only 回退**：`pdf_bytes=0`、PNG 10、`status=success`。
- 模拟 `office-renderer` CLI（`deck --out` 契约）→ `renderer_kind=office-renderer`、PNG 10、`status=success`。
- 重复运行同一输出目录、页数从 10 降到 6：`preview/` 只剩 `slide-01..06.png`（防陈旧 PNG，旧文件自动清理）。

## 2. 负向拦截矩阵（注入数据，必须被闸门抓住）

| 注入 | 期望 | 实测（v1.5） |
|---|---|---|
| 伪造引文：真实引文后追加 `" plus 88.8% gains"` | `quotes_verified FAIL` | `FAIL`：`verified=7/8`、`unverified=1`、`quote_found=false` |
| 错页：引文真实但 `page` 改错 | `quotes_verified FAIL` | `FAIL`：`quote_found=true`、`quote_on_page=false`、`verified=7/8` |
| 编造数字：要点追加 `"Accuracy rose to 97.3%..."` | `numbers_traced` 报出未锚定 token | `numbers_traced` 不 OK（WARN）：`numbers=11/12`、`units=2/3`、`unanchored=['S2:97.3%']` |
| 损坏 `template.pptx`（非 zip 字节） | 不崩溃，回退并写 limitations | `deck_mode=builtin`、`limitations` 含 `template/starting deck could not be opened (...) fell back to the built-in deck`、`SELFCHECK PASS`（无渲染器时 `partial`） |
| 加密 PDF（AES-256，需密码） | 明确失败不抛 traceback | exit 1、`status=failed`、`limitations=["paper PDF is password-protected/encrypted (cannot read text); decrypt it first ..."]`、stderr 无 traceback |
| 扫描/图片版 PDF（无文本层） | 明确失败提示 OCR | exit 1、`status=failed`、`limitations=["no extractable text in paper PDF: it looks scanned or image-only (OCR it first ...)"]`、无 traceback |
| 无渲染器环境 | 不伪造预览，如实 partial | `status=partial`、`preview.pdf=null`、`png_count=0`、`limitations` 写明 `no dsoffice / office-renderer CLI / soffice / libreoffice available` |
| 缺 `python-pptx` | 写 failed result 不弄假 pptx | 检测依赖后写 `result.json`（`status=failed`、`failures=["python_pptx_missing"]`）并 exit 1（代码路径未改） |
| 输入目录无论文 | 明确报错退出 | exit 2 + `ERROR: no paper found under ...`（`--prepare` 前检查） |

## 3. 公平对照（可复现）

`BASELINE_REPORT.md` / `evidence/gain_summary.json` 给出同输入同指标的无 Skill 朴素基线 vs 本 Skill 三组对照：
真实论文、模板案例、起始 deck 案例。核心读数：证据覆盖 0→1、引文核验 0→1、讲稿覆盖 0→1、要点均长 139.5→72.4 / 95.6→70.9 字、长要点率 0.556→0 / 0.176→0、人工修改页数 9/6/9→0/0/0、模板或起始 deck 保留 False→True、预览 False→True、渲染记录 False→True。

## 4. 复现命令

```bash
# 正向（以真实论文目录为例；把 INPUT 换成你的输入）
python3 scripts/run_skill.py --input INPUT --work /tmp/work --out /tmp/out --prepare
python3 scripts/run_skill.py --input INPUT --work /tmp/work --out /tmp/out
python3 scripts/selfcheck.py --out /tmp/out --work /tmp/work

# 增益度量
python3 scripts/gain_report.py metrics --out /tmp/out --work /tmp/work -o /tmp/gain_skill.json
python3 scripts/gain_report.py baseline --input INPUT --out /tmp/baseline
python3 scripts/gain_report.py metrics --out /tmp/baseline --work /tmp/baseline -o /tmp/gain_base.json
python3 scripts/gain_report.py compare /tmp/gain_base.json /tmp/gain_skill.json -o /tmp/gain.json --md /tmp/gain.md

# 金标准案例一键跑
mkdir -p /tmp/gold_in && python3 examples/gold_case/make_template.py --out /tmp/gold_in/template.pptx
cp examples/gold_case/paper.txt examples/gold_case/case.json /tmp/gold_in/
python3 scripts/run_skill.py --input /tmp/gold_in --work /tmp/gold_work --out /tmp/gold_out --prepare
python3 scripts/run_skill.py --input /tmp/gold_in --work /tmp/gold_work --out /tmp/gold_out
```

> 以上为本机自测结果，不是平台官方分数；官方评测由 Harbor 侧独立评分。提交材料不含令牌/密钥或预制平台答案。
