# 开发 ROBIN 工具箱模块

## 1. 创建目录

复制：

```text
examples/module_template
```

到：

```text
src/robin_toolbox/modules/<module_id>
```

目录名必须与 `manifest.json` 的 `id` 完全一致。ID 建议只使用小写字母、数字和下划线。

## 2. Manifest

必填字段：`id`、`name`、`category`、`description`、`version`、`author`、`danger_level`、`entrypoint`。

风险等级建议：

- `low`：只读或用户数据无关操作
- `medium`：注册表、文件关联、Explorer 扩展
- `high`：计划任务、关机重启、进程控制

`entrypoint` 格式为 `文件名:类名`，例如 `module:ExampleToolModule`。

## 3. 模块接口

模块构造函数接收 `context`：

```python
class ExampleToolModule:
    def __init__(self, context):
        self.context = context
```

可用对象：

- `context["local_appdata"]`：当前用户的 Local AppData 根目录
- `context["config_store"]`：JSON 配置存储
- `context["runner"]`：不使用 shell 的命令执行器，支持 dry-run
- `context["registry"]`：当前用户注册表后端
- `context["tasks"]`：Windows 计划任务后端

必须实现：

```python
def status(self) -> dict: ...
def enable(self) -> dict: ...
def disable(self) -> dict: ...
def get_config(self) -> dict: ...
def set_config(self, config: dict) -> dict: ...
def details(self) -> dict: ...
```

状态字典至少包含：

```python
{"state": "enabled", "label": "已启用"}
```

建议状态：`enabled`、`disabled`、`partial`、`legacy`、`external`、`unknown`。

## 4. 安全规则

1. `status()` 必须只读，程序刷新时会调用它。
2. 不得在 import 或构造函数中修改系统。
3. 所有写操作只能放在显式 `enable()` / `disable()` 或用户确认的动作中。
4. 命令使用参数列表，不使用 `shell=True`。
5. 注册表使用唯一稳定键；卸载只删除自己拥有的键。
6. 计划任务应携带可识别的 ROBIN 描述，并只删除带所有权标记的任务。
7. 不读取或保存密码、PIN、Token、二维码及 2FA。
8. 危险动作必须提供 dry-run 和确认。
9. 文件导出必须阻止路径穿越和符号链接。

## 5. TDD 工作流

每个行为先写失败测试：

```bash
python -m pytest tests/test_your_module.py -q
```

确认失败原因是功能缺失，然后实现最小代码并再次运行。系统副作用必须使用 Fake Backend 或注入的 runner，单元测试不能修改真实注册表、计划任务或重启电脑。

最后运行：

```bash
python -m pytest -q
python run.py --check
```

## 6. 资源与运行目录

静态资源放模块自己的 `assets/`。真正启用时再复制到：

```text
%LOCALAPPDATA%\ROBINToolbox\modules\<module_id>
```

不要让注册表或计划任务指向临时目录、源码目录或 PyInstaller 的 `_MEIPASS`。

## 7. 分发单模块

在 GUI 模块卡片的“⋯”操作中选择导出 ZIP。ZIP 保留模块目录名，可发给其他 ROBIN 工具箱用户。接收者解压到持久模块目录后点击“刷新模块”。
