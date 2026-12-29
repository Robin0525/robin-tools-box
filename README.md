# ROBIN 工具箱

ROBIN 工具箱是一个面向 Windows 10/11 的本地系统小工具管理器，用于统一归档、配置、启用、停用和分发个人开发的系统功能。

当前内置三个模块：

1. **剪贴板链接打开器**：复制含 HTTP/HTTPS 链接的文本时，在桌面顶端显示轻量操作坞，可选择默认浏览器、Edge、Chrome、Firefox 或关闭。
2. **路径复制右键菜单**：为文件、文件夹和 `.lnk` 快捷方式提供 4 个静默复制路径命令。
3. **定时重启与应用恢复**：周期重启 Windows，并在用户登录后恢复 Hermes 与指定数量的微信实例。

## 安全边界

- 主程序启动和“刷新”不会自动写注册表、创建计划任务或重启电脑；打包版首次启动会在 `%LOCALAPPDATA%\ROBINToolbox\modules` 初始化内置模块文件，版本升级时会更新同名内置模块。
- 启用/停用必须由用户点击；高风险模块还会二次确认。
- 不请求、不存储、不输入 Windows 密码、PIN、二维码、2FA 或其他凭据。
- 定时重启模块的“测试/预览”永远是 dry-run，不会重启。
- “取消待重启”执行 `shutdown.exe /a`，必须二次确认。
- 右键菜单只写当前用户的 `HKCU\Software\Classes`，不需要管理员权限。
- 停用只删除 ROBIN 明确拥有的注册表键和计划任务；旧版或第三方同名资源默认保留。
- 剪贴板链接打开器只在明确启用后运行；它只在本机内存中检查纯文本，不上传、不写入剪贴板内容，关闭操作坞不会打开链接。
- 剪贴板链接打开器启用成功后会注册当前用户的 Windows 登录自启；停用同时移除该自启项。关闭工具箱不影响后台监听。启动失败时可检查 `%LOCALAPPDATA%\ROBINToolbox\runtime\clipboard_link_opener.log`。

## 快速开始

新增 **样机批量生成** 独立工具：通过 Edge 当前登录的 ChatGPT 账号，逐张上传设计图和全部样机，提交提示词、等待生成并保存结果。源码运行 `python run_mockup.py`，也可从工具箱侧栏打开。首次需加载 Edge 连接器，详见 [使用说明](docs/MOCKUP_STUDIO.md)。接手开发前请阅读 [样机工具开发接管说明](README_MOCKUP_STUDIO.md) 和 [版本记录](CHANGELOG.md)。独立 EXE 构建：`python scripts/build_mockup.py`。

要求：Windows 10/11、Python 3.11+。

```bash
python run.py
```

只读检查现有模块和状态：

```bash
python run.py --check
```

运行测试：

```bash
python -m pytest -q
```

## 千月蓝牙命令行控制

工具箱附带 `bluesoleil-cli`，它直接调用千月蓝牙/BlueSoleil 安装的 `BsSDK.dll`，不依赖 Windows 蓝牙设置，也不使用桌面点击。

```bash
# 查看千月蓝牙自己的设备和服务连接状态
bluesoleil-cli status --json

# 断开全部千月蓝牙服务连接，并重新查询验证
bluesoleil-cli disconnect --json

# 只断开名称中包含“猫王”的设备
bluesoleil-cli disconnect --name "猫王" --json
```

`disconnect` 是幂等操作：如果已经断开，会返回 `already_disconnected: true` 和 `verified_disconnected: true`。该命令只释放当前连接，不删除配对、不卸载驱动，也不停止 `BlueSoleilCS` 服务。

## 界面功能

### 链接操作坞的浏览器偏好

在“剪贴板链接打开器 → 配置”中管理浏览器：

- 自动发现 Cent、Chrome、Edge 等本机浏览器；也可以添加名称并浏览选择任意浏览器 EXE，支持便携版。
- “显示 / 隐藏”控制操作坞里的备选浏览器图标。默认浏览器固定排在最前，用星标标识。
- “工具箱默认浏览器”独立于 Windows 系统默认浏览器；无需更改系统设置。
- 勾选“复制链接后自动用上述浏览器打开”后直接打开，不显示操作坞；关闭后每次由你点击选择。
- 新配置保存后约一秒被正在运行的新版监听器读取，作用于下一次复制。
- 图标直接取自浏览器 EXE；无法读取图标时使用通用图标。自动启动失败会显示操作坞供你换浏览器。

操作坞使用深色圆角、图标按钮和悬停名称，关闭或超时均不会打开网页。

### 工具箱主界面

- 左侧按“全部 / 资源管理器 / 系统自动化”分类
- 顶部关键字搜索
- 深色侧边栏、信息层级清晰的模块卡片与状态徽标
- 模块卡片显示名称、版本、描述和状态
- 启用、停用、配置、详情
- 打开模块目录
- 导出单个模块 ZIP
- 底部操作日志

## 模块目录结构

```text
src/robin_toolbox/modules/<module_id>/
├── manifest.json
├── module.py
└── assets/
```

`manifest.json` 必须包含：

```json
{
  "id": "example_tool",
  "name": "示例工具",
  "category": "其他",
  "description": "一句话说明",
  "version": "1.0.0",
  "author": "ROBIN",
  "danger_level": "low",
  "entrypoint": "module:ExampleToolModule"
}
```

模块类应提供：

- `status()`：只读状态检测
- `enable()`：显式启用
- `disable()`：显式停用
- `get_config()` / `set_config()`：配置读写
- `details()`：详情和安全说明

开发新模块时复制 `examples/module_template`，将目录名与 manifest 的 `id` 保持一致，然后放入 `src/robin_toolbox/modules` 并刷新。完整说明见 [docs/DEVELOPING_MODULES.md](docs/DEVELOPING_MODULES.md)。

打包版首次运行会把内置模块复制到：

```text
%LOCALAPPDATA%\ROBINToolbox\modules
```

该目录是可编辑、可追加的持久模块目录。用户自行添加的模块不会被更新程序删除；只有内置模块版本号变化时才会更新同名内置模块。

## 数据位置

```text
%LOCALAPPDATA%\ROBINToolbox\
├── config/       # 模块配置
├── modules/      # 打包版持久模块目录
└── modules/...   # 模块运行资源
```

源码、测试和模块模板位于本项目；运行时配置不会写入源码仓库。

## 现有功能迁移

### 路径复制右键菜单

工具箱能识别旧目录：

```text
%LOCALAPPDATA%\hermes\scripts
```

显示“检测到旧版”时，点击启用会部署 ROBIN 运行资源并迁移 4 个已知旧键。只有命令确实指向旧 Hermes 脚本目录时才会移除旧键；其他同名注册项会保留。

### 定时重启与应用恢复

工具箱兼容检测：

```text
%LOCALAPPDATA%\HermesAutomation
\Hermes Automation\Restart Every 3 Days
\Hermes Automation\Restore Apps After Logon
```

旧任务只读识别，不会在启动时覆盖。显式启用 ROBIN 版本会按当前配置重新注册两个任务。登录后恢复必须等 Windows 用户进入桌面；工具箱不负责自动登录。

## 构建 EXE

先安装开发依赖：

```bash
python -m pip install -r requirements-dev.txt
```

然后运行任一脚本：

```bat
build.bat
```

或：

```powershell
.\build.ps1
```

目标产物：

```text
dist\ROBIN工具箱.exe
release\ROBIN工具箱-1.1.0.zip
```

ZIP 包包含 EXE、README 和模块源码，便于分发与二次开发。

## 项目结构

```text
run.py
pyproject.toml
src/robin_toolbox/
├── app.py
├── core.py
├── backends.py
├── runner.py
└── modules/
tests/
docs/
examples/module_template/
```

## 分发建议

- 普通使用者：分发 `release/ROBIN工具箱-1.1.0.zip`。
- 开发者：分发完整源码仓库。
- 接收者第一次启动时不会自动启用任何模块。
- 启用系统自动化前，应先核对重启时间、应用路径和未保存文件风险。
