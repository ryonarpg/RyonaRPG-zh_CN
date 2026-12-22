# 方案 A 校对润色提示词与执行手册

## 1. 铁律（所有批次必须遵守，违者会被 `apply_batch.py` 自动拦截）

1. **只输出需要修改的条目（Diff 模式）**：译文已经自然、准确、符合规范的条目**直接跳过**，不要原样输出。
2. **输出格式**：严格输出 JSONL（每行一个合法 JSON 对象，不要加 Markdown 代码块外的废话）：
   ```json
   {"id": "U00012", "msgstr": "修改后的完整译文", "note": "简短修改原因"}
   ```
3. **行宽与分页**：
   - 普通消息每行 **≤ 50 半角单元**（推荐 44–48；全角=2，半角=1，控制符=0，`$A`–`$z` ExFont=2，`\N[0]`/变量角色名按 10 单元预留）。
   - 带 `"max_cells": 36`（有 `10130` 头像）的消息每行 **≤ 36 半角单元**（最多 18 个全角字）。
   - 原文 `≤ 4` 行时，译文**绝不能超过 4 行**。
   - 带 `"single_line": true`（物品/技能说明）**严禁包含 `\n`**，单行 ≤ 50 单元。
4. **控制符完整性**：原样保留所有 `\n[id]` / `\N[id]` / `\v[id]` / `\c[id]` / `\s[id]` / `\N[0]` / `\.` / `\|` / `\!` / `\>` / `\<` / `\^` / `$A`–`$z`，**禁止跨行拆断**，禁止漏掉或把 `\n[102]` 改成 `[102]`。
5. **标点与排版**：
   - 正文统一全角 `，。！？；：`，引号统一用 `「」`（**严禁使用弯引号 `“”`**），禁用 `。。`/`，，`。
   - 行首禁 `，。、；：」』）】`，行尾禁 `「『（【`。
   - 保留独立第 1 行说话人名、`[地点名]` 与危险度分行、`・/※` 列表分行。
6. **核心术语与人设（与 `AGENT.md` 一致）**：
   - 保留 `HP`、`MP`、`EXP`、`LV`、`G`，不译成“生命值/魔法值”（日文实词「魔力」「魔法」按原意译）。
   - 女主人公称呼 `\N[\V[6]]くん/さん` 不译“先生/君”（省略敬称或用“你”，正式场合用“小姐/女士”）；`聖女くん` → “圣女”。
   - `ピアス` = **环**（`イヤリング` 才译“耳环”）；`慰める` 能力/道具 = **自慰**；`踊り子` = **舞娘**；`ゲートクリスタル` = **门水晶**；`タイルパック` = **装甲贴片**；`○リーパー` = **○梦貘人**。
   - 清理半角片假名浊音残留（如 `尼塔゛`、`萨゛`），以及女性对少年主角说的「ボク」误译成「我」（应为「小弟弟」）。

## 2. 断点续传防限额操作流程

首次开始校润时，先从当前 PO 生成批次清单和初始进度。续跑已有批次时跳过这一步。

```bash
python tools/proofread/prepare_batches.py
```

1. 查看进度与下一个待处理批次：
   ```bash
   python tools/proofread/status.py
   ```
2. 导出单包紧凑输入（每包约 200 条，建议**每处理 1–2 包就开新会话**，防止上下文膨胀烧额度）：
   ```bash
   python tools/proofread/status.py export --stage stage1 --batch S1-0001
   ```
3. 将模型输出的 Diff JSONL 保存到临时文件（如 `build/proofread/tmp_patch.jsonl`），先 dry-run 校验再原子落盘（**不逐包 commit，避免碎片提交**）：
   ```bash
   python tools/proofread/apply_batch.py --stage stage1 --batch S1-0001 --patch build/proofread/tmp_patch.jsonl --model "Gemini 4 Hydrogen" --dry-run
   python tools/proofread/apply_batch.py --stage stage1 --batch S1-0001 --patch build/proofread/tmp_patch.jsonl --model "Gemini 4 Hydrogen" --no-rebuild-index
   ```
   每完成一个微包，`.po`、`state/patches/stage1/S1-XXXX.jsonl` 与 `state/progress.json` 都会原子落盘；即使中途触发 5 小时限额，进度也零丢失，下次直接从 `status.py` 显示的下一个 `pending` 续跑。
4. 每完成一个 **5 小时额度批次**（约 15–25 个微包）或一个阶段里程碑后，执行一次统一的 QA + 里程碑提交（整批只产生 **1 个干净 commit**，便于审计）：
   ```bash
   python tools/proofread/status.py checkpoint --stage stage1
   ```
   该命令会自动重建本地索引、跑完 `tools/qa/run_all.py`，仅在 `QA OK` 时将本轮所有微包合并为 1 条 `proofread(stage1): S1-XXXX..S1-YYYY (...)` 提交。
