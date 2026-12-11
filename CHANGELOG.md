# Changelog

## 0.4.0 - 2026-12-12

- 适配已内置 Dev0164 的日文原版 Core0165，同步新版数据库 SHA-256。
- 更新 30 条战斗、结算、升级和旅店文案，保留 5 个纯占位符条目，移除 3 个在新版中清空的术语条目。
- 沿用现有地图、公共事件和图片译文。

## 0.3.0 - 2026-12-06

- 适配日文原版 `Dev0164` 增量更新（新角色「林檎」及古式忍术/装遁/追忆结晶系统）。
- 新增并合并 1,035 条译文（涵盖 `RPG_RT.ldb.po`、`RPG_RT.ldb.common.po`、`RPG_RT.lmt.po`、新增地图 `Map1443.po` / `Map1444.po` 及 50 张地图新增宝箱对话）。
- 同步生成 400 张新增物品菜单图（1901–2100）、更新 37 张物品菜单图及 33 张新增忍术技能名图（`SkillName20052–20084`），并更新 `_img_manifest.json`（5,744 项）。
- 同步更新 `compat.json` 为 `Dev0164` 及其 `RPG_RT.ldb` SHA-256。

## 0.1.0 - 2026-11-24

- 对应日文原版 Classic Japanese `core0163`（Japanese maintenance edition based on core0163）。
- 建立翻译覆盖层仓库结构。
- 导入 `language/zh_CN` 译文、图片和 `Meta.ini`。
- 加入本地 PO 编辑器、QA 检查、发布打包脚本。
- 记录游戏 LDB 兼容哈希。
