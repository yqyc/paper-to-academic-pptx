# 有无对比：无 Skill 朴素基线 vs 本 Skill（本地可复现度量）

同一输入、同一约束、同一度量脚本 `scripts/gain_report.py`；所有数字由脚本从磁盘产物计算，非手写。
**基线是可复现的朴素做法（`gain_report.py baseline`：按章节搬运段落、主题标签式标题、内置空白版式、忽略模板/起始 deck、无证据映射/讲稿/预览），不是平台基础 Agent 的实测结果；平台会自行生成白板对照。**

## 度量汇总

| 指标 | 含义 | 期望方向 | 真实论文 基线→技能 | 模板 基线→技能 | 起始 deck 基线→技能 |
|---|---|---|---|---|---|
| `evidence_coverage` | 有已核验证据的页占比 | 越高越好 | 0.0 → 1.0 | 0.0 → 1.0 | 0.0 → 1.0 |
| `quote_verified_rate` | 逐字且所在页正确的引文占比 | 越高越好 | 0.0 → 1.0 | 0.0 → 1.0 | 0.0 → 1.0 |
| `numbers_traced_rate` | 页面数字可在论文中追溯的比例 | 越高越好 | n/a → 1.0 | n/a → 1.0 | n/a → 1.0 |
| `notes_coverage` | 有实质讲稿的页占比 | 越高越好 | 0.0 → 1.0 | 0.0 → 1.0 | 0.0 → 1.0 |
| `notes_distinct_rate` | 讲稿不复读页面文字的比例 | 越高越好 | 0.0 → 1.0 | 0.0 → 1.0 | 0.0 → 1.0 |
| `mean_bullet_chars` | 平均要点字数（越短越像幻灯片） | 越低越好 | 139.5 → 72.4 | 95.6 → 70.9 | 139.5 → 72.4 |
| `long_bullet_rate` | 超过 130 字的长段占比 | 越低越好 | 0.556 → 0.0 | 0.176 → 0.0 | 0.556 → 0.0 |
| `human_fix_pages` | 仍需人工补证据/讲稿的页数 | 越低越好 | 9 → 0 | 6 → 0 | 9 → 0 |
| `selfcheck_passed` | 交付闸门一次通过 | True | n/a → True | n/a → True | n/a → True |
| `e2e_elapsed_s` | 脚本端到端耗时（prepare+构建+渲染+自检，秒） | 越低越好 | n/a → 8.97 | n/a → 7.27 | n/a → 8.75 |
| `template_or_starting_deck_preserved` | 保留模板/起始 deck | True | False → False | False → True | False → True |
| `preview_rendered` | 产出真实 PDF/PNG 预览 | True | False → True | False → True | False → True |
| `rendering_record` | 写出渲染与版本记录 | True | False → True | False → True | False → True |
| `slide_limit_ok` | 页数不超约束 | True | True → True | True → True | True → True |

## 结论

- 证据可核验与完整性：基线 0 证据映射/0 讲稿/0 数字追溯；技能三例全部 10/10、7/7、10/10 页有证据，引文 100% 逐字命中且页码正确（14/14、9/9、14/14），数字 100% 可追溯（11/11、19/19、11/11），讲稿 100% 覆盖且不复读页面。
- 模板与起始 deck：基线一律用空白版式覆盖；技能模板例走 `template`（保留母版/版式/主题与占位符样式，清理 1 页示例）、起始 deck 例走 `starting_deck`（原位改编，页序/页脚/页码保留）。
- 版面密度：基线平均要点 139.5 字、55.6% 超 130 字（整段搬运）；技能平均 72.4/70.9/72.4 字、0% 超长，标题与要点按从句边界裁剪、无悬空虚词/省略号截断。
- 效率（同口径代理量）：基线每页都缺证据与讲稿，人工修改页数 = 9/6/9（全部页）；技能首次运行即 `SELFCHECK PASS`、人工修改页数 = 0/0/0。脚本端到端耗时约 7–9 秒（含本地模拟渲染器启动）。另：精修链路可机读——自动草稿快照与终稿 diff 写入 `result.plan_edits`（示例：改 2/7 页标题/备注后 `plan_refined` 警告清零、`SELFCHECK PASS (0 warnings)`）。
- 渲染：技能调用 office 渲染链（DeepSeek LibreOffice Kit CLI `dsoffice convert/render` → `office-renderer` CLI → LibreOffice），写出 PDF/PNG/联系表与 `rendering` 版本记录；本机无 office 时如实 `partial`。

## 复现命令

```bash
python3 scripts/gain_report.py baseline --input /input --out /app/work/baseline
python3 scripts/gain_report.py metrics --out /app/work/baseline --work /app/work/baseline -o /app/work/gain_baseline.json
python3 scripts/gain_report.py metrics --out /app/output --work /app/work -o /app/work/gain_skill.json
python3 scripts/gain_report.py compare /app/work/gain_baseline.json /app/work/gain_skill.json -o /app/output/gain.json --md /app/output/gain.md
```

> 说明：基线是脚本化朴素做法，不等于人工做 PPT 的全部工时；效率列的耗时含本地模拟渲染器启动，仅作同机同脚本对照。预览相关行通过 `DSOFFICE_BIN` 指向模拟 DeepSeek LibreOffice Kit 契约（`convert --input/--output`、`render --input/--output-dir`）的本地回放脚本验证；真实运行环境提供 office 工具时同样走该路径，无渲染器时技能如实标 `partial` 并在 `limitations` 说明。
