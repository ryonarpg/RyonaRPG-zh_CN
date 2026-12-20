# RyonaRPG 中文翻译仓库：Agent 指南

本文件面向在本仓库工作的 Agent/维护者。开始任何修改前先读本文件、`README.md` 和 `compat.json`。

## 0. 当前状态

- 适用原版 `Core0165`（Classic Japanese，已内置 `Dev0164`）。
- 当前 `RPG_RT.ldb` SHA-256：`584e86d43a359609d37ac7e17fb44c0c625386900627d707c6c75e57f6651767`。
- 当前汉化版本 `vCore0165.1`。
- 文本：48,208 条，0 空译；图片覆盖 5,744 项。
- 当前行宽：硬上限 50 半角单元（0 行 >50）；带 `10130` 头像消息硬上限 **36 半角单元**（0 行 >36）；`items.description` / `skills.description` 严格单行禁 `\n`（0 条多行）。
- 英文 Classic 参考：`RyonaRPG-classic-en-a8d5ca191a4c.zip`（2026-09-13，Git `a8d5ca191a4c`），**不是本补丁基础版本**。

## 1. 仓库结构

```text
language/zh_CN/          译文唯一源（PO + Meta.ini + Picture 覆盖图）
tools/localizer/         Flask 本地编辑器、只读 CLI、图片预览/对比/生成（分类浏览、全文搜索、QA 面板）
tools/qa/run_all.py      提交/发布 QA
tools/build_release.py   生成 release zip
tools/deploy_to_game.py  部署到游戏目录（带备份和哈希检查）
launcher/                启动中文版.bat / 安装说明
docs/                    保留日文说明等背景资料
compat.json              原版版本与 LDB 哈希
.github/workflows/       validate / release
```

不提交：`dist/`、`backups/`、`tools/localizer/data/`、`tools/localizer/backups/`、`__pycache__/`、`.venv/`。

## 2. 修改译文的正确流程

1. 只改 `language/zh_CN/*.po` 的 `msgstr`；保留 `msgctxt`、`msgid`、注释、BOM 和文件其余结构。所有修改应新建修复/文档分支提交并走 PR，不直接向 `main` 强推。
2. 不要直接改 LDB/LMU/LMT；游戏数据不在本仓库。
3. 本地编辑：

```bash
cd tools/localizer
python -m pip install -r requirements.txt
python app.py
```

默认读取本仓库 `language/zh_CN`。需要编辑游戏目录副本时设置 `RYONA_LANG_DIR`。若通过批量脚本直接改写了 `.po` 文件，**必须运行 `po_store.rebuild_index()`** 重建 `tools/localizer/data/index.db`，否则编辑器和 CLI 仍会读取旧缓存。（消息预览 `preview.py` 默认使用 `simsun.ttc` 12px，遇到半角片假名等缺字会自动回退到 `msgothic.ttc` / `msyh.ttc`。）

4. 保存后跑：

```bash
python tools/qa/run_all.py
```

5. 查看 `git diff`，确认只有预期的 PO/图片/manifest 变化；不要提交编辑器索引、备份或 release 产物。
6. 本地实机测试可用编辑器条目的“保存并部署”或“自动部署”，接口为 `POST /api/deploy`；部署是增量的，完成后仍需重启 EasyRPG。

## 3. QA 规则

`tools/qa/run_all.py` 必须返回 `QA OK`。当前门禁：

- 0 空译；
- 0 行 >50 半角单元；
- 0 行带 `10130` 头像消息 >36 半角单元（`face_lines>36`；实机第 19 个全角字起会被右边框裁切）；
- 0 条 `items.description` / `skills.description` 含 `\n`（`multiline_desc`；商店/装备说明栏严格单行，会忽略 `\n` 并裁切超过 50 单元的末尾）；
- 0 行首标点（含续行起头的全角 `！`/`？`，仅排除 `actors.name` 源文拆分、说话人标题后独立感叹行及纯 `！？` 尖叫行）；
- 0 跨行断码（行尾 `\`、行尾 `\v`/`\c`/`\n` 后接 `[...]`、`$x` 被换行拆开）；
- 0 个 `\n`/`\N` 后不接 `[` 的裸角色名代码；
- 0 个未转义的角色编号文本（`actor_code_literal`，例如把 `\n[102]` 写成 `[102]`）；
- 0 弯引号、0 个 `。。`/`，，`；
- 地图标题统一写成 `[地点名]`，下一行保留危险度及原文星级或问号。即使原文没有方括号也要分行。
- 独立的说话人名、匿名标记、角色名代码和 `【说话人】` 标签应与台词分行。`Name/Class/Type`、`・/※` 列表及字段标签也要保留分行。使用 CLI `layout` 单独审阅 `bracket_title` 和 `control_lines`，后者保留源文 `\>` 行结构。
- 0 处选人天赋说明行超过 40 半角单元（`layout_talent_width`；角色选择界面有头像，消息窗可用宽度小于普通对话）；
- 0 个同一方向连续 3 个及以上候选的整段错位（`misalign_runs`，允许间隔 2 条；用 `tools/qa/tm_reference.json.gz` 行级 TM 检测译文是否实际对应相邻源文；2 个连续或单条候选只作警告，不阻塞）；
- `_img_manifest.json` 中 5,311 个图片全部存在。

警告项（不阻塞）：`hpmp_chinese` 表示译文把源文 `HP`/`MP` 写成了「生命值」「魔法值」等中文，应保留 `HP`/`MP`。

行宽 47–50 为允许值（CLAUDE.md 上限 50），但新增文案应优先控制在 46–48。

QA 白名单保存在 `tools/localizer/qa_whitelist.json`，应随仓库提交。编辑器或 `/api/whitelist` 加入后，问题会从扫描结果和统计中排除；条目原文或译文改变后白名单 ID 失效，新问题会重新出现。白名单可通过编辑器或 `/api/whitelist/remove` 移除。

错位检测的 TM 参考 `tools/qa/tm_reference.json.gz` 由 `tools/qa/build_tm_reference.py` 从游戏目录的 `ManualTransFile_translated.json` 生成；它只保留当前 PO 源文行需要的行级对照。更新大批源文/译文后重新生成并提交该文件。CLI 可用 `python tools/localizer/cli.py misalign --json` 查看 run / short / single 明细。

## 4. 控制符与 EasyRPG 事实

- `\n[id]` / `\N[id]`：角色名；`0` = 队伍首位，**通常保留，不要改成 `\N[1]`**。无队伍时 EasyRPG 才警告 `Invalid Actor Id 0`。
- `\v[id]` / `\V[id]`：变量值，1–5000。
- `\c[id]` / `\C[id]`：颜色 0–19；越界 EasyRPG 静默重置为 0。
- `\s[id]` / `\S[id]`：文字速度 1–20，0 为默认。
- `\$` 金钱、`\_` 半角空格、`\!` 等待按键、`\.` 短停顿、`\|` 长停顿、`\^` 自动关闭、`\>`/`\<` 瞬间显示、`\\` 字面反斜杠。
- `$A`–`$Z` / `$a`–`$z`：ExFont 图形字，每个 2 单元且不可拆开。
- `\n[\v[X]]` 这类嵌套变量合法；代码、参数和 `$x` 不能跨行拆开。
- 地图消息**没有自动换行**；每行控制在 50 单元内，EasyRPG 每 4 行自动分页。
- `\N[0]`、源文 bare `\S`、`\v[5018]`、`\,`、`\1`、`\[6]`、`\~`、行尾 `\` 等是源文历史写法，不要盲目批量改写；只有确认是断码且影响显示时才修。

- 姓名按展开后的宽度计算。队首 `\N[0]` 和变量选角 `\N[\V[n]]` 每处预留 10 半角单元（中文最长 5 个全角字），同一行重复出现时逐次累加。固定角色 1–65 按中文名实宽计算。101 及以上的临时文字槽仍需结合事件赋值检查。
- 修改角色姓名后运行 `python -m unittest discover -s tools/qa` 和全库 QA，确认最长姓名没有超过预留值。

### 4.1 头像索引

- 更新地图、公共事件或 PO 条目顺序后，用同一版本的全量 XML 运行 `python tools/localizer/build_face_map.py --maps-dir <全部emu目录> --edb <RPG_RT.edb>`，然后运行全库 QA。默认直接读取当前 PO，避免旧 SQLite 序号错位。
- 按事件页 / 公共事件追踪 10130，10110 与紧随的 20110 拼成完整原文，保留空行和缩进。选项按同层分支恢复。相同键只要有一次使用头像，译文就按 36 单元校验。索引按指令顺序静态推断，不能还原条件跳转和跨事件调用的全部运行时状态。

## 5. 图片

- 覆盖图已随仓库提交；普通对白修改不需要重新生成图片。
- 修改物品/技能/ABL/EX/ITM 名称、说明或菜单文字时，需要从原游戏 `Picture/Menu` 模板和 LDB 重新生成。
- 生成脚本在 `tools/images/`，使用 `tools/images/build.py`；仓库不包含游戏素材、`RPG_RT.edb`、字体或原版 `.exe`。详见 `tools/images/README.md`。
- 先检查是否需要更新：

```bash
python tools/images/build.py check --game-dir "D:\Games\RyonaRPG" --edb "D:\dump\RPG_RT.edb" --kind all
```

`check` 会重新渲染到临时目录并报告 `stale/missing/extra/invalid`；`build` 才会覆盖 `language/zh_CN/Picture/Menu`。`validate` 检查 P 模式、透明色键、尺寸和 manifest。

- 所有菜单 PNG 为 P 模式。透明图索引 0 为透明色键 `(255,156,0)`；全屏不透明图（如 `MN_Main_000000.png`）允许索引 0 为背景色。禁止改成 RGBA。
- `SimSun` 12px 渲染菜单标签（`gen_menu_labels.py` / `gen_mn_main.py`）需按字形 `bbox` 上边距（`y = -b[1]`）对齐以防切脚；`MN_Sub_000201.png` 需用 `sample_fill_color()` 保留原图灰字「存档」色调；`MN_Main_000001.png` 禁用双冒号与原图残余灰线底。
- 只有新增/删除图片时才需要更新 `_img_manifest.json`；同名替换不用改。
- 选人界面 `Picture/Pict_op` 由 `tools/images/charselect_overrides.py` 生成：`Type0-3` 的索引 0 是 `(255,0,0)`，`Noel_text_1/2` 的索引 0 是背景色且整图不透明，必须沿用源 PNG 的调色板。生成后用 `--check` 校验 P 模式、尺寸和索引 0；模拟图输出到 `build/charselect_mock/`。
- 技能名图 `Picture/SkillName` 由 `tools/images/skillname_overrides.py` 按 `tools/images/skillname_zh.tsv` 生成。原图 `SkillName000` 是空模板；`001-006` 对应列表的 `000-005`，列表 `006` 对应 `SkillName006b`，之后编号一致。`--check` 校验全部输出。
- 状态名与武器名 `Picture/Interface` 由 `tools/images/interface_overrides.py` 生成：`Status_02..13`、`Status_v1320`、`wep_v0947_0`、`bossbutton_text`。这些图用索引 0 作为透明色键，生成时保留源调色板。`bossbutton_heng` 是刻意保留的调试/状态界面梗图，见 `docs/PRESERVED_JAPANESE.md`。
- 结局文本 `Picture/Ending/*.xyz` 由 `tools/images/ending_overrides.py` 生成：解码 `XYZ1` + zlib + 768 字节调色板 + 索引像素，只重写 `Ending02-12` 的文字页，保留尺寸与原调色板；插画和日期页不覆盖。
- `Picture/Mini_game/Baccarat.png` 实际是 BlackJack 策略表（文件名沿用原图），由 `tools/images/minigame_overrides.py` 生成；其余 Mini_game 图是英文规则/牌面，无需覆盖。
- `_img_manifest.json` 路径必须使用 `/`。Windows 的 `Picture\Menu\...` 会让 Linux CI 找不到图片并导致 release 失败。

## 6. 发布与部署

- 按 `v<原版版本>.<汉化修订号>` 命名。`compat.json` 的 `translation_version` 省略开头的 `v`。同步更新本页、`README.md` 和 `CHANGELOG.md` 首个版本标题，详见 `docs/UPDATE_GAME.md` 第 9 节。
- 校验游戏版本：`compat.json` 的 `game_ldb_sha256` 必须与目标 `RPG_RT.ldb` 一致；不一致先警告并 QA。
- 游戏本体更新：按 `docs/UPDATE_GAME.md` 处理；先用 `python tools/update_check.py --game-dir <新> --old-game-dir <旧>` 或编辑器 `/update` 判断 LDB/LMT/地图/图片变化。
- 本地构建：

```bash
python tools/build_release.py --check-only
python -m unittest discover -s tools/qa
python tools/qa/run_all.py
python tools/build_release.py
```

- 分支推送和 PR 仅运行校验。正式发布时推送 `v*` 标签。工作流运行测试和 QA，打包时直接以 Git 标签（去掉开头 `v`）作为发布包版本号，并同步写入包内 `compat.json`，仅上传对应的 ZIP。
- tag 一旦已有 Release 资产，不要再移动；修复发新补丁版本。
- 部署到游戏：

```bash
python tools/deploy_to_game.py --game-dir "D:\Games\RyonaRPG" --with-launcher
```

脚本会备份现有 `language/zh_CN` 并检查 LDB 哈希；先跑 `--dry-run` 更安全。

## 7. 已知坑点

1. **EasyRPG `.po` 查找单位**：每条 `10110`（及其后的 `20110` 续行）各自对应一条独立的 PO `msgid`，**绝对不要跨 `10110` 合并**（跨页阅读上下文可看 LMU 连续 `10110`，但写入 `.po` 必须逐条 `10110` 拆开）；`10140` 选项在 `.emu` XML 中用 `/` 分隔，在 `.po` 中则必须用 `\n` 分隔且 `msgctxt` 为空；`10610`/`10620`（如公共事件 `2007` 把道具名写入 `\N[101]`）也会在 `RPG_RT.ldb.common.po`（空 `msgctxt`）中查找，不能只写进 `RPG_RT.ldb.po`。不要按 PO 注释里的 `ID` 跨页合并消息。
2. 不要把一条消息按行拆开翻译；先拼回完整消息再译。
3. 空 `msgid` 是文件头；构造字典时必须 `tr.pop('', None)`。
4. PO 文件头/空文本不能渲染进图片。
5. `_img_manifest.json` 反斜杠会导致 Linux CI 失败。
6. `\n`/`[62]` 拆开会出现字面 `[62]` 和 `Invalid Actor Id 0`；`$k`/`$g` 拆开也会坏。
7. `\N[0]` 不是错误，是队伍首位写法；不要固定成 `\N[1]`。
8. 源文自身存在少量异常控制符；修复前确认是译文引入还是源文遗留。
9. CRLF：PO/MD/JSON 按 LF 提交；Windows 写 JSON 时用 `newline='\n'`。
10. 旧目录 `E:\ryonarpg\RyonaRPG_Localizer` 不是主仓库；以 `tools/localizer` 为准。
11. 女主人公称呼：`\N[\V[6]]くん/さん` 不译“先生/君”；现代汉语优先省略敬称或用“你”，正式场合用“小姐/女士”。`くん` 也不是“先生”，`聖女くん` 用“圣女”。NPC 的“先生/小姐”等称呼按角色性别和关系单独判断，不做全局替换；史莱姆、猫、马、妖怪、触手、士兵、佣兵、警卫等非人类/职业角色不要默认加“先生”。
12. `○リーパー` 是对《宝可梦》スリーパー（Hypno，官方中文“引梦貘人”）的规避版权式玩梗；对话中统一译 **`○梦貘人`**，Actor 101 的无 `○` 名称译 **`梦貘人`**，不要译成“收割者/利帕/死神”。
13. 原数据本身完全乱码的书页/邪神语（`docs/PRESERVED_JAPANESE.md` 中的 53 条）不要机器翻译；译文复制原文，并加入 `qa_whitelist.json`，避免产生更差的乱码。
14. `HP`、`MP`、`EXP`、`LV`、`G` 等常见游戏缩写保留原文，不译成「生命值」「魔法值」等中文；源文本身的日语实词「魔力」「魔法」仍按原意翻译，不要把「魔力」误改成 MP。
15. 只改 PO 不会自动更新菜单图，`run_all.py` 只检查图片存在、不检查内容是否过期；发布前对受影响的 kind 运行 `python tools/images/build.py check ...`，`stale` 为 0 再打 tag。
16. **带头像消息实机上限是 36 半角单元（18 全角字）**，不要按 38/40/50 放行；否则第 19 个全角字在 EasyRPG 中会被右边框裁半。
17. **商店/物品/技能说明（`items.description`、`skills.description`）必须严格单行且 ≤50 半角单元**，禁止包含 `\n`；引擎在原版商店说明栏会忽略 `\n` 并硬裁超出 50 单元的末尾文字。
18. **保留结构性与呼吸换行，同时绝不跨页溢出**：
    - 原文 `≤ 4` 行时，译文绝对不能拆成 `> 4` 行（避免意外多出分页）；
    - 在单页（`≤ 4` 行）放得下的前提下，应保留：独立第 1 行说话人名（`人名\n「台词`）、`\!\n` 按键停顿后的换行、多行奖励/能力列表、标题/日期/错误横幅与正文的分行，以及句间舒适的呼吸换行。
19. **高频误译/残留坑**：
    - 半角片假名口癖 `ﾆﾀﾞ`（ニダ）与杂音 `ｻﾞｯ` 不要残留半角/全角浊音符 `ﾞ`/`゛`（如 `尼塔゛`、`萨゛`）；按角色语境译作「的说」或拟声词「滋/滋啦」。
    - 女性角色对少年主角使用的「ボク」是第二人称「小弟弟」，不是第一人称「我」。
    - 「窮屈」依语境译为「束手束脚/缺钱受限」或「紧绷」，不要机械直译成社交「拘束」。
20. **批量改写 `.po` 后必须执行 `po_store.rebuild_index()`**，否则本地 Web 编辑器和 CLI 仍会读取旧的 `index.db` 缓存。

## 8. 相关文档

- `README.md`：用户安装、部署、发布说明。
- `docs/UPDATE_GAME.md`：游戏本体更新后的重基线流程、自动检查器和检查清单。
- `tools/update_check.py`：比较新旧游戏目录的 LDB/LMT/地图/图片，输出更新分流建议。
- `docs/LOCALIZER_CLI.md`：CLI 与 Flask JSON API 的命令、字段和 Agent 使用建议。
- `tools/images/README.md`：菜单图片生成、check/validate、EDB/字体参数说明。
- `compat.json`：原版版本、LDB 哈希、翻译版本。
- `docs/PRESERVED_JAPANESE.md`：刻意保留日文的背景说明。
- 游戏工程侧更详细的翻译/图片流水线见游戏目录的 `AGENT.md`；本仓库以 `language/zh_CN` 和发布流程为准。
