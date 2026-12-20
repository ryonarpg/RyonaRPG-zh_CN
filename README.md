# RyonaRPG 简体中文翻译

本仓库只维护中文翻译覆盖层、启动脚本和工具，不包含完整游戏本体。

## 对应原版版本

- 适用原版 `Core0165`（Classic Japanese，已内置 `Dev0164`）。
- 本补丁使用该版本的 `RPG_RT.ldb`；校验哈希见 `compat.json`。
- 英文 Classic 仅作参考：`RyonaRPG-classic-en-a8d5ca191a4c.zip`（2026-09-13，Git `a8d5ca191a4c`，SHA-256 `738919261550ac649f6367b7cac7168f68fed04d21f1d4c33426460404774b3c`），**不是本补丁的基础版本**。
- 当前汉化版本 `vCore0165.1`。
- 游戏本体更新后的重基线流程见 [docs/UPDATE_GAME.md](docs/UPDATE_GAME.md)；可先用 `python tools/update_check.py --game-dir <新目录> --old-game-dir <旧目录>` 判断变化范围。

## 目录

```text
AGENT.md             Agent/维护者工作规范
language/zh_CN/      译文源（PO + Meta.ini + Picture 覆盖图）
launcher/            启动中文版的批处理和安装说明
tools/localizer/     本地 PO 编辑器
tools/update_check.py 新游戏版本变化检查
tools/qa/            提交/发布前自动校验
tools/build_release.py
tools/deploy_to_game.py
docs/                CLI/API 文档、保留日文说明等背景资料
```

## 日常修改

1. 用本地编辑器打开 `tools/localizer`：

```bash
cd tools/localizer
python -m pip install -r requirements.txt
python app.py
```

浏览器打开 `http://127.0.0.1:5010/`。默认读取本仓库的 `language/zh_CN`，可通过 `RYONA_LANG_DIR` 指向游戏目录。搜索框为空时，左侧会按地图、角色、物品、技能、状态/术语和 PO 文件分类浏览；分组内同时显示原文与译文，也可切换到 QA 问题面板按错误、警告和问题类型筛选。

2. 只修改 `language/zh_CN/*.po` 的 `msgstr`，不要直接改 LDB/LMU/LMT。
3. 保存后运行校验：

```bash
python tools/qa/run_all.py
```

4. 提交前查看 `git diff`；图片变化单独检查 `language/zh_CN/Picture`。

## 脚本 / Agent 接口

本地工具提供只读 CLI，默认支持 `--json`：

```bash
python tools/localizer/cli.py search "门水晶" --json
python tools/localizer/cli.py browse maps --group Map0002.po --json
python tools/localizer/cli.py entry Map0002.po 0 --json
python tools/localizer/cli.py issues --severity warning --json
python tools/localizer/cli.py layout --kind danger_label --json
python tools/localizer/cli.py misalign --json
```

`python tools/qa/run_all.py` 还包含整段错位检查：同一方向连续 3 个及以上候选译文对应到相邻源文时失败；`misalign` 可查看 run / short / single 明细。

Flask 的 JSON API、字段说明和 Agent 使用建议见 [docs/LOCALIZER_CLI.md](docs/LOCALIZER_CLI.md)。CLI 不提供保存命令，写入仍通过编辑器或 `/api/save` 并经过备份与校验。

## 菜单图片生成

修改物品、技能、ABL/EX/ITM 或菜单文字后，需要重新生成对应图片并提交。脚本在 `tools/images/`，需要原版游戏目录、`lcf2xml` 导出的 `RPG_RT.edb` 和 CJK 字体；仓库不包含这些素材。

```bash
python -m pip install -r tools/images/requirements.txt
python tools/images/build.py check --game-dir "D:\Games\RyonaRPG" --edb "D:\dump\RPG_RT.edb" --kind all
python tools/images/build.py build --game-dir "D:\Games\RyonaRPG" --edb "D:\dump\RPG_RT.edb" --kind all
python tools/images/build.py validate --game-dir "D:\Games\RyonaRPG"
```

`check` 只生成到临时目录并报告 `stale`/`missing`/`extra`/`invalid`，不修改仓库；`validate` 检查 P 模式、透明色键、尺寸和 manifest。详细说明见 [tools/images/README.md](tools/images/README.md)。

## 发布

版本标签采用 `v<原版版本>.<汉化修订号>`。例如 `vCore0165.0` 适用于日文原版 `Core0165`，同一原版的下一次汉化修订为 `vCore0165.1`。切换原版后从 `.0` 起算。保留原版名称中的 `Core`、`Dev` 等前缀。

本地检查与打包均不会创建标签或发布 Release。

```bash
python tools/build_release.py --check-only
python -m unittest discover -s tools/qa
python tools/qa/run_all.py
python tools/build_release.py
```

构建产物保存在 `dist/`。压缩包名和包内根目录都省略标签开头的 `v`，例如 `RyonaRPG-zh_CN-Core0165.0.zip`。正式发布流程见[更新指南](docs/UPDATE_GAME.md)。

## 其他使用者如何配置游戏本体

仓库不包含游戏本体。使用者需要自行安装 RyonaRPG 2026 日本語版（含 `EasyRPG Player.exe`、`RPG_RT.ldb` 等），然后任选一种方式：

**方式 A：直接使用 release**

建议优先下载与已安装原版匹配的汉化包。包名标明汉化适配的原版，其他版本也可安装，但可能出现漏译或图片错位。将包内版本目录中的文件复制到游戏根目录，双击“启动中文版.bat”。

**方式 B：从仓库部署**

克隆仓库后，把整个仓库的 `language/zh_CN` 复制到游戏根目录的 `language/zh_CN`，或使用部署脚本（会先备份现有翻译）：

```bash
python tools/deploy_to_game.py --game-dir "D:\Games\RyonaRPG" --with-launcher
```

`--game-dir` 必须指向包含 `RPG_RT.ldb` 的游戏根目录。`compat.json` 记录了当前兼容的 `RPG_RT.ldb` 哈希；哈希不一致时脚本会警告。

**只做翻译/编辑**

不需要游戏本体：`tools/localizer` 默认读取仓库 `language/zh_CN`。需要实机预览时，再用上面的部署脚本或把仓库 `language/zh_CN` 复制到游戏目录。

**图片重生成**

需要游戏本体的 `Picture/Menu` 模板和 LDB。当前生成的覆盖图已经随仓库提交，常规文字修改不需要重新生成图片；修改道具/技能/ABL/EX 名称或说明时才需要。

## 注意

- 游戏本体、LDB/LMU/LMT、音频、原始图片和 EasyRPG Player 二进制不属于本仓库；用户需自备游戏。
- 本仓库的 `Picture` 是中文覆盖图，不是完整游戏素材。
- 修改道具/技能/ABL/EX 名称或说明后，仍需要对应的图片生成流程；生成图应与 PO 同步提交或在发布前生成。图片生成脚本依赖原游戏图片模板，默认不随仓库分发，避免把游戏素材纳入 Git。
