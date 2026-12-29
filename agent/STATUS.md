# 当前状态

最近更新：2026-12-29 23:02 +08:00。

## 目标与范围

- 当前任务：按用户明确授权，将当前项目源码、文档、模板及协作记录完整提交并推送到 GitHub；沿用忽略规则，不强制上传构建产物、缓存或本机日志。
- 上一任务：修复剪贴板链接打开器的登录自启和启动成功判断，已完成本机部署；实际重启登录验收待完成。
- 负责人：当前会话主 Agent；没有分派并行 Agent，没有其他已声明的修改范围。

## 已完成

- 建立根 `AGENTS.md` 统一规则入口，以及状态、决策、变更、经验四类文件；建立前确认五个文件均不存在。
- 协作初始化时文档验证通过：五个文件可按 UTF-8 读取、命名合规、变更分类与经验字段完整、未被 Git 忽略；`git diff --check` 通过。初始化未改程序，未重复运行程序测试。
- 本轮重新查询：GitHub `Robin0525/robin-tools-box` 为公开仓库，`git ls-remote` 返回成功且无引用；配置本地 `origin` 指向该仓库。
- 本轮待提交文件检查：93 个文件、835,618 字节，包含 1 个 ZIP 和其中 1 个条目；常见私钥、GitHub／服务商密钥及 AWS 访问密钥特征未命中，没有超过 50 MiB 的单文件。此为特征检查，不代表对任意敏感信息的绝对保证。
- 剪贴板模块源码及本机持久模块目录版本为 `1.1.1`。启用成功后注册当前用户登录自启，停用移除；启动成功以实际进程心跳判断，失败或超时返回失败；打包后台进程使用独立运行环境并防止重复监听。
- 上一任务实际运行全部 Python 测试：`96 passed`；新版 EXE 验证了三个模块加载、默认心跳路径、心跳持续更新与重复监听阻止。
- 新版已部署到 `dist/ROBIN工具箱.exe`，旧版备份为 `dist/ROBIN工具箱.before-clipboard-fix-20261229.exe`，并恢复工具箱窗口及监听。两个文件均为本机被 Git 忽略的构建产物，不随仓库同步。
- 本轮复核：监听 PID `163856` 的心跳距检查时约 `0.24` 秒；当前用户 `Run` 中存在 `ROBINClipboardLinkOpener`，指向本工作区 `dist/ROBIN工具箱.exe` 及监听参数。此为检查时状态，不代表之后持续可用。

## 进行中

- 正在整理提交并首次推送 `master`；完成后更新本状态并核对远端提交与本地一致。没有代码改动或后台构建。

## 待完成、风险与未知

- **待验证**：实际重启 Windows 并登录后，监听是否自动恢复。本轮没有重启或注销电脑。
- **同步进行中**：已配置 `origin`，提交和推送结果待本轮执行完成后核实；当前不能按已同步交付。
- **发布历史边界**：根 `CHANGELOG.md` 是既有样机模块版本历史；保留原文和引用，新的项目变更以 `agent/changelog.md` 为准。既有 `README_MOCKUP_STUDIO.md` 含开发交接内容，构建脚本仍有将其装入发布包的历史逻辑；本轮未迁移或重新制作这些历史发布包。后续发布前需清理交接内容与正式产出的混放。
- **跨机器边界**：运行配置在本机 `%LOCALAPPDATA%/ROBINToolbox/`，自启项在本机注册表；仓库同步不会自动完成其他机器的构建、启用或配置迁移。
- 用户已明确授权本轮完整项目推送；没有当前阻塞的用户输入。本轮不修改仓库公开性，不发布二进制 Release。

## 下一步可直接执行

1. 下次实际登录后，在未手动启用的条件下运行 `rtk proxy python run.py --check`，检查剪贴板模块是否“监听中”；对照 `%LOCALAPPDATA%/ROBINToolbox/runtime/clipboard_link_opener.json` 的心跳及必要时同目录 `.log`，记录实际验收结果。日志不得包含剪贴板内容或敏感凭据。
2. 若验收失败，先检查 `HKCU/Software/Microsoft/Windows/CurrentVersion/Run` 中的 `ROBINClipboardLinkOpener`、目标 EXE 是否存在和运行日志，再提出原因假设；不要先重置配置或回滚其他修改。
3. 下一次授权发布前，检查 `README_MOCKUP_STUDIO.md`、根 `CHANGELOG.md` 及构建脚本的引用，迁移协作交接信息到 `agent/` 并整理用户文档，避免把协作过程放入正式包。
4. 完成本轮提交与推送后，核对 `HEAD`、`origin/master`、GitHub 默认分支以及工作区状态，并回写实际结果。

## 关联文件

- 规则：`AGENTS.md`；关键取舍：`agent/DECISIONS.md`；实际变更：`agent/changelog.md`；经验索引：`agent/EXPERIENCE.md`。
- 修复：`src/robin_toolbox/clipboard_startup.py`、`src/robin_toolbox/clipboard_watcher.py`、`src/robin_toolbox/modules/clipboard_link_opener/`。
- 验证：`tests/test_clipboard_startup.py`、`tests/test_clipboard_module.py`、`tests/test_clipboard_links.py`、`tests/test_app.py`。
- 发布入口：`scripts/build_release.py`、`scripts/build_mockup.py`。上轮一次性部署及 EXE 检查脚本在被忽略的 `build/`，不得作为跨机器接力的必备文件。
